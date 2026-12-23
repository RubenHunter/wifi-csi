"""Phase residual that rejects bad frames and never unwraps. Used on 5 GHz.

phase.sanitize unwraps each frame across tones. On HT40 that breaks: 802.11n
rotates the upper 20 MHz by 90 degrees, so tones 56 and 57 sit 1.5 to 2 rad
apart before any noise. A little noise takes the step past pi, the unwrap
slips by 2*pi, and half the link jumps. A still room then reads as motion.

This compares each frame with a slow reference of the same room instead:

1. Undo the HT40 rotation and scale each link to unit mean amplitude, which
   cancels gain steps.
2. Fit the per-packet slope (timing) and offset (carrier) against the
   reference, on true subcarrier numbers, weighted by amplitude.
3. Drop the frame if it is far from the previous good ones. Neighbouring
   packets and failed decodes look like this. They last one or two frames.
4. Return the part at right angles to the reference. For small changes that
   is the phase change in radians. It is bounded, and a tone in a deep fade
   counts for little because its amplitude is small.
"""
import numpy as np

from csi.phase import sanitize

HT40_TONES = 114
HT20_TONES = 56

REFERENCE_FRAMES = 2000
RECENT_FRAMES = 5
MAX_STEP = 0.25
RESYNC_AFTER = 20


def subcarriers(nt):
    """Subcarrier numbers of the reported tones. The DC gap is not reported."""
    if nt == HT40_TONES:
        half = np.arange(2, 59)
    elif nt == HT20_TONES:
        half = np.arange(1, 29)
    else:
        return np.arange(nt) - (nt - 1) / 2
    return np.concatenate([-half[::-1], half]).astype(np.float64)


def _unit(z):
    return z / np.maximum(np.abs(z), 1e-9)


class CoherentResidual:
    """Call with one CSI frame. Returns the raveled residual, or None.

    None means the frame was an outlier. After RESYNC_AFTER outliers in a row
    the channel itself has changed, so the next frame is accepted.
    """

    def __init__(self, max_step=MAX_STEP):
        self.max_step = max_step
        self.accepted = 0
        self.rejected = 0
        self._shape = None

    def _start(self, csi):
        nt = csi.shape[-1]
        self._shape = csi.shape
        self._k = subcarriers(nt)
        self._rotation = np.where((nt == HT40_TONES) & (self._k > 0), -1j, 1)
        self._adjacent = np.diff(self._k) == 1
        self._reference = self._recent = self._normalize(csi)
        self._run = 0

    def _normalize(self, csi):
        """Undo the HT40 rotation. Scale every link to unit mean amplitude."""
        mean = np.abs(csi).mean(axis=-1, keepdims=True)
        return csi * self._rotation / np.maximum(mean, 1e-9)

    def _align(self, h):
        """Remove the slope and offset of h relative to the reference."""
        k = self._k
        diff = h * np.conj(self._reference)
        steps = (diff[..., 1:] * np.conj(diff[..., :-1]))[..., self._adjacent]
        ramp = np.exp(-1j * np.angle(steps.sum(axis=-1, keepdims=True)) * k)
        ramp = ramp * np.conj(_unit((diff * ramp).sum(axis=-1, keepdims=True)))

        # What is left is small, so a weighted line fit needs no unwrap.
        diff = diff * ramp
        weight = np.maximum(np.abs(diff), 1e-9)
        centred = k - (weight * k).sum(-1, keepdims=True) / weight.sum(-1, keepdims=True)
        slope = ((weight * centred * np.angle(diff)).sum(-1, keepdims=True)
                 / (weight * centred ** 2).sum(-1, keepdims=True))
        fine = np.exp(-1j * slope * centred)
        fine = fine * np.conj(_unit((diff * fine).sum(axis=-1, keepdims=True)))
        return h * ramp * fine

    def _is_outlier(self, h):
        """True if the median link moved more than max_step in one frame."""
        step = np.sqrt((np.abs(h - self._recent) ** 2).mean(axis=-1))
        return float(np.median(step)) > self.max_step

    def __call__(self, csi):
        csi = np.asarray(csi)
        if csi.shape != self._shape:
            self._start(csi)
        h = self._align(self._normalize(csi))
        if self._is_outlier(h):
            self._run += 1
            if self._run <= RESYNC_AFTER:
                self.rejected += 1
                return None
            self._recent = h
        self._run = 0
        self.accepted += 1
        residual = (h * np.conj(_unit(self._reference))).imag
        self._recent = self._recent + (h - self._recent) / RECENT_FRAMES
        self._reference = self._reference + (h - self._reference) / REFERENCE_FRAMES
        return residual.ravel()


def residual_for(band):
    """The per-frame residual function the band file asks for."""
    if band["phase"] == "coherent":
        return CoherentResidual()
    return sanitize
