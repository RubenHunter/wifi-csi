"""Calibrated motion classifier. Labels are still, wave, or bend."""
import time
from collections import deque

import numpy as np

from csi.aoa import AoA
from csi.phase import sanitize
from csi.zone import Zone

# Spectral bands of the phase residual, Hz. Activity is their sum.
BANDS = ((0.1, 0.6), (0.6, 2.0), (2.0, 8.0), (8.0, 30.0))
ACT_KEYS = ("s1", "s2", "s3", "s4")

DEFAULT_THRESHOLDS = dict(
    act_floor=3e-4,
    act_mult=4.0,
    act_max=3.0e-3,
    calib_act=2.0e-3,
    wave_act=3.0e-2,
    jump_motion=0.85,
    side_ang_deg=8.0,
)

LONG_WIN_S = 3.0
SHORT_WIN_S = 1.0
MIN_FRAMES = 256
MIN_FS = 10.0
TICKS_PER_S = 10

SIDE_BLOCK = 220
SIDE_FAST_S = 0.9
SIDE_SLOW_S = 4.0

ZONE_CAL_TICKS = 40


def activity(feats):
    """Short-window spectral power, summed over BANDS."""
    return feats["s1"] + feats["s2"] + feats["s3"] + feats["s4"]


def spectrum(residuals, fs, win_s):
    """Spectrum of the last win_s seconds of (frames, features) residuals.

    Returns the power per band, the peak frequency, the peak power, and the
    detrended residuals the spectrum was taken from.
    """
    n = min(len(residuals), int(win_s * fs))
    x = np.unwrap(residuals[-n:], axis=0)
    x = x - x.mean(axis=0)
    t = np.arange(n, dtype=np.float64)
    t -= t.mean()
    t_power = float(np.dot(t, t))
    if t_power > 0:
        slope = np.tensordot(t, x, axes=([0], [0])) / t_power
        x = x - t[:, None] * slope[None, :]
    nfft = 1 << int(np.ceil(np.log2(n)))
    mag = np.abs(np.fft.rfft(x * np.hanning(n)[:, None], nfft, axis=0)) / n
    freqs = np.fft.rfftfreq(nfft, d=1.0 / max(fs, 1e-6))
    power = (mag ** 2).mean(axis=1)
    bands = [float(power[(freqs >= lo) & (freqs < hi)].sum()) for lo, hi in BANDS]
    in_range = np.where((freqs < BANDS[0][0]) | (freqs > BANDS[-1][1]), 0.0, power)
    peak = int(np.argmax(in_range))
    return bands, float(freqs[peak]), float(in_range[peak]), x


class SideTracker:
    """Left/right hint from the phase between receive antennas 0 and 1.

    A fast average is compared with a slow one, so a sustained offset shows
    and an oscillation cancels. Used when there is no AoA.
    """

    def __init__(self):
        self.angle = 0.0
        self._fast = None
        self._slow = None
        self._updated = None
        self._sum = 0j
        self._n = 0

    def add(self, csi, now):
        self._sum += (csi[1] * np.conj(csi[0])).sum()
        self._n += 1
        if self._n < SIDE_BLOCK:
            return
        z = self._sum / self._n
        self._sum = 0j
        self._n = 0
        if self._fast is None:
            self._fast = self._slow = z
        else:
            block_fs = 1.0 / max(now - self._updated, 1e-3)
            self._fast += (1.0 / (block_fs * SIDE_FAST_S)) * (z - self._fast)
            self._slow += (1.0 / (block_fs * SIDE_SLOW_S)) * (z - self._slow)
            self.angle = float(np.angle(self._fast * np.conj(self._slow)))
        self._updated = now

    def rezero(self):
        if self._fast is not None:
            self._slow = self._fast
            self.angle = 0.0


class GestureEngine:
    """Feed frames with add(). Call tick() about TICKS_PER_S times a second.

    residual turns one CSI frame into a phase residual, or None to drop it.
    decimate averages that many residuals into one, which cuts the cost of
    tick(). Activity stops at 30 Hz, far below the frame rate.
    """

    def __init__(self, thr=None, win_s=3.0, fs_hint=1100, hold=3,
                 repeat_ticks=6, calib_s=8.0, enable_zone=False,
                 enable_aoa=True, residual=sanitize, decimate=1):
        self.t = DEFAULT_THRESHOLDS | (thr or {})
        self.hold = hold
        self.repeat_ticks = repeat_ticks
        self.calib_s = calib_s
        self.enable_zone = bool(enable_zone)
        self.enable_aoa = bool(enable_aoa)

        self.residual = residual
        self.decimate = decimate
        self._block = []

        maxlen = int(win_s * fs_hint / decimate)
        self.res = deque(maxlen=maxlen)
        self.times = deque(maxlen=maxlen)
        self.shape = None
        self._last_csi = None

        self.aoa = None
        self.side = SideTracker()
        self.zone = None
        self.zone_cal = None
        self._zone_cal_n = 0

        self.base_act = 7e-5
        self._reset_events()
        self._reset_calibration()

    def _reset_events(self):
        self._state = "still"
        self._count = 0
        self._last_event = ""
        self._last_fire_count = -1

    def _reset_calibration(self):
        self.calibrating = True
        self.calib_progress = 0.0
        self._calib_t0 = None
        self._calib = []

    def start_calibration(self):
        self._reset_calibration()
        self._reset_events()
        print("[*] calibration started — stand still", flush=True)

    def start_zone_cal(self, label):
        """Collect a spatial template for pose label (LEFT/CENTER/RIGHT)."""
        self.zone_cal = label
        self._zone_cal_n = 0

    def add(self, csi, t=None):
        """Feed one parsed CSI frame (nr, nc, tones)."""
        csi = np.asarray(csi)
        now = time.time() if t is None else t
        residual = self.residual(csi)
        if residual is None:
            return
        if csi.shape != self.shape:
            self._block.clear()
            self.res.clear()
            self.times.clear()
            self.shape = csi.shape
        n_ant = csi.shape[0]
        if self.enable_aoa and self.aoa is None and n_ant >= 3:
            self.aoa = AoA(n_ant=n_ant)
        if self.enable_zone and self.zone is None and n_ant >= 2:
            self.zone = Zone(n_ant=n_ant)
        self._last_csi = csi
        self.side.add(csi, now)
        self._block.append(residual)
        if len(self._block) == self.decimate:
            self.res.append(np.mean(self._block, axis=0))
            self.times.append(now)
            self._block.clear()

    def _fs(self):
        if len(self.times) < 2:
            return 0.0
        dt = self.times[-1] - self.times[0]
        return (len(self.times) - 1) / max(dt, 1e-6)

    def _act_threshold(self):
        return max(self.t["act_floor"],
                   min(self.base_act * self.t["act_mult"], self.t["act_max"]))

    def features(self):
        """Per-window features, or None if the window is not warm."""
        fs = self._fs()
        if len(self.res) < MIN_FRAMES or fs < MIN_FS:
            return None
        residuals = np.asarray(self.res, dtype=np.float64)
        _, peak_f, peak_p, detrended = spectrum(residuals, fs, LONG_WIN_S)
        short, _, _, _ = spectrum(residuals, fs, SHORT_WIN_S)
        feats = dict(zip(ACT_KEYS, short))
        feats.update(
            motion_std=float(detrended.std(axis=0).mean()),
            peak_f=peak_f, peak_p=peak_p, fs=fs)
        feats.update(self._position(activity(feats) >= self._act_threshold()))
        return feats

    def _position(self, moving):
        """Angle, side, and zone. Side is only claimed while moving."""
        angle = self.aoa.update(self._last_csi) if self.aoa is not None else 0.0
        side_raw = angle if self.aoa is not None else self.side.angle
        zone, zone_conf = None, 0.0
        if self.zone is not None:
            zone, zone_conf = self.zone.update(self._last_csi)
        side = 0
        if moving and zone is not None:
            side = {"LEFT": -1, "RIGHT": 1}.get(zone, 0)
        elif moving and abs(side_raw) > np.deg2rad(self.t["side_ang_deg"]):
            side = 1 if side_raw > 0 else -1
        return dict(angle=angle, side=side, side_raw=side_raw,
                    zone=zone, zone_conf=zone_conf)

    def classify(self, feats):
        """Label and confidence. Crouch and jump are both bend."""
        act = activity(feats)
        if act < self._act_threshold():
            return "still", 0.9
        level = act / self.t["wave_act"]
        if level >= 1.0 and feats["motion_std"] < self.t["jump_motion"]:
            return "wave", min(1.0, 0.5 + 0.5 * level)
        return "bend", min(1.0, 0.4 + 0.6 * level)

    def _zone_cal_step(self):
        if self.zone_cal is None or self.zone is None:
            return
        self.zone.calibrate(self.zone_cal, self._last_csi)
        self._zone_cal_n += 1
        if self._zone_cal_n >= ZONE_CAL_TICKS:
            self.zone.finish_calibration(self.zone_cal)
            print(f"[+] zone template '{self.zone_cal}' saved "
                  f"({len(self.zone.templates)}/3)", flush=True)
            self.zone_cal = None

    def _calibration_step(self, feats):
        """Learn the idle floor from quiet ticks only."""
        now = time.time()
        if self._calib_t0 is None:
            self._calib_t0 = now
        if activity(feats) < self.t["calib_act"]:
            self._calib.append(feats)
            if self.aoa is not None:
                self.aoa.calibrate(self._last_csi)
        need = max(1, int(self.calib_s * TICKS_PER_S))
        self.calib_progress = min(1.0, len(self._calib) / need)
        timed_out = now - self._calib_t0 > self.calib_s * 4
        if len(self._calib) >= need or timed_out:
            self._finish_calibration()

    def _finish_calibration(self):
        self.calibrating = False
        self.calib_progress = 1.0
        if not self._calib:
            return
        base = {k: float(np.median([f[k] for f in self._calib])) for k in ACT_KEYS}
        self.base_act = activity(base)
        self.side.rezero()
        if self.aoa is not None:
            self.aoa.finish_calibration()
        print("[+] calibrated: base s1..s4="
              + " ".join(f"{base[k]:.1e}" for k in ACT_KEYS), flush=True)

    def _event(self, label, conf):
        """Fire once a label has held, then repeat while it is not still."""
        if label == self._state:
            self._count += 1
        else:
            self._count = 1
            self._state = label
        if self._count < self.hold:
            return None
        is_new = label != self._last_event
        is_repeat = (label != "still"
                     and self._count - self._last_fire_count >= self.repeat_ticks)
        if not is_new and not is_repeat:
            return None
        self._last_event = label
        self._last_fire_count = self._count
        return dict(gesture=label, conf=round(conf, 3))

    def tick(self):
        """One classification step. Returns (state_dict, event_dict|None)."""
        feats = self.features()
        if feats is None:
            return None, None
        self._zone_cal_step()
        if self.calibrating:
            self._calibration_step(feats)
            return dict(feats, class_="calibrating", conf=1.0,
                        calib=self.calib_progress), None
        label, conf = self.classify(feats)
        state = dict(feats, class_=label, conf=round(conf, 3), calib=1.0)
        return state, self._event(label, conf)
