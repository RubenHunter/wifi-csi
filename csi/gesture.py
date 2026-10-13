"""Calibrated motion classifier. Labels are still, wave, or bend."""
import time
from collections import deque

import numpy as np

from csi.phase import sanitize

BANDS = [(0.1, 0.6), (0.6, 2.0), (2.0, 8.0), (8.0, 30.0)]


class GestureEngine:
    def __init__(self, thr=None, win_s=3.0, fs_hint=1100, hold=3,
                 repeat_ticks=6, calib_s=8.0, enable_zone=False):
        self.n = int(win_s * fs_hint)
        self.res = deque(maxlen=self.n)
        self.xs = deque(maxlen=self.n)
        self.amp = deque(maxlen=self.n)
        self.aoa = None
        self._last_csi = None
        self.enable_zone = bool(enable_zone)
        self.zone = None
        self.zone_cal = None
        self.zone_cal_progress = 0.0
        self._zone_cal_n = 0
        self._zone_cal_need = 40
        self.zone_name = None
        self.zone_conf = 0.0
        self.times = deque(maxlen=self.n)
        self.hold = hold
        self.repeat_ticks = repeat_ticks
        self.calib_s = calib_s
        self.t = thr or dict(
            act_floor=3e-4,
            act_mult=4.0,
            act_max=3.0e-3,
            calib_act=2.0e-3,
            wave_act=3.0e-2)
        self._state = "still"
        self._count = 0
        self._last_event = ""
        self._last_fire_count = -1
        self._zpos = None
        self._zbase = None
        self._t_block = None
        self._side_raw = 0.0
        self._acc = 0j
        self._acc_f = 0
        self.calibrating = True
        self.calib_progress = 0.0
        self._calib_t0 = None
        self._calib = []
        self.base = dict(s1=1e-6, s2=2e-6, s3=1e-5, s4=5e-5, act=7e-5)
        self.noise = 2e-5

    def start_calibration(self):
        self.calibrating = True
        self.calib_progress = 0.0
        self._calib_t0 = None
        self._calib = []
        self._state = "still"
        self._count = 0
        self._last_event = ""
        print("[*] calibration started — stand still", flush=True)

    def add(self, csi, t=None):
        """Feed one parsed CSI frame (nr, nc, tones)."""
        csi = np.asarray(csi)
        if hasattr(self, "shape"):
            if csi.shape != self.shape:
                self.res.clear()
                self.xs.clear()
                self.amp.clear()
                self.times.clear()
                self.shape = csi.shape
        else:
            self.shape = csi.shape
        self._last_csi = csi
        if self.aoa is None and csi.shape[0] >= 3:
            try:
                from csi.aoa import AoA
            except ImportError:
                pass
            else:
                self.aoa = AoA(n_ant=csi.shape[0], d_lambda=0.5,
                               smooth=0.25, fs_hint=10.0)
        if self.enable_zone and self.zone is None and csi.shape[0] >= 2:
            try:
                from csi.zone import Zone
            except ImportError:
                pass
            else:
                self.zone = Zone(n_ant=csi.shape[0], n_tones=csi.shape[2],
                                 smooth=0.5, fs_hint=10.0)
        self.res.append(sanitize(csi))
        self._acc += (csi[1] * np.conj(csi[0])).sum()
        self._acc_f += 1
        if self._acc_f >= 220:
            z = self._acc / self._acc_f
            self._acc = 0j
            self._acc_f = 0
            now = t if t is not None else time.time()
            if self._zpos is None:
                self._zpos = z
                self._zbase = z
                self._t_block = now
            else:
                dt = max(now - self._t_block, 1e-3)
                self._t_block = now
                fsx = 1.0 / dt
                a = 1.0 / (fsx * 0.9)
                b = 1.0 / (fsx * 4.0)
                self._zpos += a * (z - self._zpos)
                self._zbase += b * (z - self._zbase)
                self._side_raw = float(np.angle(
                    self._zpos * np.conj(self._zbase)))
                self.xs.append(self._side_raw)
        self.amp.append(np.abs(csi).mean(axis=2).ravel())
        self.times.append(t if t is not None else time.time())

    def _fs(self):
        if len(self.times) < 2:
            return 0.0
        dt = self.times[-1] - self.times[0]
        return (len(self.times) - 1) / max(dt, 1e-6)

    @staticmethod
    def _spectrum(R, fs, win_s):
        """Band powers and peak of the residual spectrum."""
        T = R.shape[0]
        w = min(T, int(win_s * fs))
        X = R[T - w:]
        U = np.unwrap(X, axis=0)
        xc = np.arange(w, dtype=np.float64)
        xc -= xc.mean()
        den = float(np.dot(xc, xc))
        Uc = U - U.mean(axis=0)
        if den > 0:
            slope = np.tensordot(xc, Uc, axes=([0], [0])) / den
            Uc = Uc - xc[:, None] * slope[None, :]
        nfft = 1 << int(np.ceil(np.log2(w)))
        F = np.abs(np.fft.rfft(Uc * np.hanning(w)[:, None], nfft, axis=0)) / w
        f = np.fft.rfftfreq(nfft, d=1.0 / max(fs, 1e-6))
        P = (F ** 2).mean(axis=1)
        bands = [float(P[(f >= lo) & (f < hi)].sum()) for lo, hi in BANDS]
        pm = P.copy()
        pm[(f < 0.1) | (f > 30.0)] = 0.0
        pk = int(np.argmax(pm))
        return bands, float(f[pk]), float(pm[pk]), Uc

    def features(self):
        """Per-window features, or None if the window is not warm."""
        n = len(self.res)
        if n < 256:
            return None
        fs = self._fs()
        if fs < 10:
            return None
        nr, nc, nt = self.shape
        R = np.asarray(self.res, dtype=np.float64).reshape(n, nr * nc, nt)
        Rf = R.reshape(n, -1)
        b, peak_f, peak_p, Uc = self._spectrum(Rf, fs, 3.0)
        s, s_peak_f, s_peak_p, _ = self._spectrum(Rf, fs, 1.0)
        motion = float(Uc.std(axis=0).mean())
        angle = 0.0
        if self.aoa is not None and self._last_csi is not None:
            angle = self.aoa.update(self._last_csi)
        side_raw = angle if self.aoa is not None else self._side_raw
        zname = zconf = None
        if self.zone is not None and self._last_csi is not None:
            zname, zconf = self.zone.update(self._last_csi)
        act = s[0] + s[1] + s[2] + s[3]
        act_thr = max(self.t["act_floor"],
                      min(self.base["act"] * self.t["act_mult"],
                          self.t["act_max"]))
        moving = act >= act_thr
        thr = self.t.get("side_ang", np.deg2rad(8.0))
        side = 0
        if moving:
            if zname is not None:
                side = {"LEFT": -1, "RIGHT": 1}.get(zname, 0)
            else:
                side = 1 if side_raw > thr else (-1 if side_raw < -thr else 0)
        xs = np.asarray(self.xs, dtype=np.float64)
        drift = float(np.ptp(xs)) if xs.size else 0.0
        tones = Uc.var(axis=0).reshape(nr * nc, nt).mean(axis=0)
        return dict(
            b1=b[0], b2=b[1], b3=b[2], b4=b[3],
            s1=s[0], s2=s[1], s3=s[2], s4=s[3],
            total=sum(b) + 1e-12,
            motion_std=motion, drift=drift, side=side, side_raw=side_raw,
            angle=round(angle, 4),
            zone=zname, zone_conf=round(zconf or 0.0, 3),
            peak_f=peak_f, peak_p=peak_p,
            s_peak_f=s_peak_f, s_peak_p=s_peak_p,
            tones=tones.astype(np.float32).tolist(),
            fs=fs)

    def start_zone_cal(self, label):
        """Collect a spatial template for pose label (LEFT/CENTER/RIGHT)."""
        self.zone_cal = label
        self.zone_cal_progress = 0.0
        self._zone_cal_n = 0

    def _finalize_calibration(self):
        if not self._calib:
            return
        med = lambda k: float(np.median([f[k] for f in self._calib]))
        self.base = dict(s1=med("s1"), s2=med("s2"), s3=med("s3"),
                         s4=med("s4"))
        self.base["act"] = (self.base["s1"] + self.base["s2"]
                            + self.base["s3"] + self.base["s4"])
        peaks = [f["peak_p"] for f in self._calib]
        self.noise = max(1e-5, min(1e-4,
                         float(np.percentile(peaks, 95)) * 2.0))
        if self._zpos is not None:
            self._zbase = self._zpos
            self._side_raw = 0.0
        if self.aoa is not None:
            self.aoa.finish_calibration()
        print(f"[+] calibrated: base s1..s4="
              f"{self.base['s1']:.1e} {self.base['s2']:.1e} "
              f"{self.base['s3']:.1e} {self.base['s4']:.1e} "
              f"noise={self.noise:.1e}", flush=True)

    def classify(self, feats):
        """Activity / jump_motion split. Never returns crouch or jump."""
        b = self.base
        act = feats["s1"] + feats["s2"] + feats["s3"] + feats["s4"]
        act_thr = max(self.t["act_floor"],
                      min(b["act"] * self.t["act_mult"], self.t["act_max"]))
        if act < act_thr:
            return "still", 0.9
        if act >= self.t["wave_act"] and \
                feats["motion_std"] < self.t.get("jump_motion", 0.85):
            return "wave", min(1.0, 0.5 + 0.5 * act / self.t["wave_act"])
        return "bend", min(1.0, 0.4 + 0.6 * act / self.t["wave_act"])

    def tick(self):
        """One classification step. Returns (state_dict, event_dict|None)."""
        feats = self.features()
        if feats is None:
            return None, None
        if (self.zone_cal is not None and self.zone is not None
                and self._last_csi is not None):
            self.zone.calibrate(self.zone_cal, self._last_csi)
            self._zone_cal_n += 1
            self.zone_cal_progress = min(
                1.0, self._zone_cal_n / self._zone_cal_need)
            if self._zone_cal_n >= self._zone_cal_need:
                self.zone.finish_calibration(self.zone_cal)
                print(f"[+] zone template '{self.zone_cal}' saved "
                      f"({len(self.zone.templates)}/3)", flush=True)
                self.zone_cal = None
                self.zone_cal_progress = 0.0
        if self.calibrating:
            now = time.time()
            if self._calib_t0 is None:
                self._calib_t0 = now
            act = feats["s1"] + feats["s2"] + feats["s3"] + feats["s4"]
            if act < self.t["calib_act"]:
                self._calib.append(feats)
                if self.aoa is not None and self._last_csi is not None:
                    self.aoa.calibrate(self._last_csi)
            need = max(1, int(self.calib_s * 10))
            self.calib_progress = min(1.0, len(self._calib) / need)
            timeout = (now - self._calib_t0) > self.calib_s * 4
            if len(self._calib) >= need or timeout:
                self._finalize_calibration()
                self.calibrating = False
                self.calib_progress = 1.0
            state = dict(class_="calibrating", conf=1.0,
                         calib=round(self.calib_progress, 3),
                         b1=round(feats["s1"], 7), b2=round(feats["s2"], 7),
                         b3=round(feats["s3"], 7),
                         motion=round(feats["motion_std"], 4),
                         side=0, side_raw=0.0, drift=0.0, angle=0.0,
                         zone=None, zone_conf=0.0,
                         zone_cal=self.zone_cal,
                         zone_prog=round(self.zone_cal_progress, 3),
                         peak_f=0.0, peak_p=0.0, noise=self.noise,
                         fs=round(feats["fs"]))
            return state, None
        label, conf = self.classify(feats)
        state = dict(class_=label, conf=round(conf, 3), calib=1.0,
                     b1=round(feats["s1"], 7), b2=round(feats["s2"], 7),
                     b3=round(feats["s3"], 7),
                     motion=round(feats["motion_std"], 4),
                     drift=round(feats["drift"], 4),
                     side=feats["side"],
                     side_raw=round(feats["side_raw"], 3),
                     angle=round(feats["angle"], 4),
                     zone=feats["zone"],
                     zone_conf=round(feats["zone_conf"], 3),
                     zone_cal=None, zone_prog=0.0,
                     peak_f=round(feats["peak_f"], 3),
                     peak_p=round(feats["peak_p"], 7),
                     noise=round(self.noise, 7),
                     fs=round(feats["fs"]))
        ev = None
        if label == self._state:
            self._count += 1
        else:
            self._count = 1
            self._state = label
        if self._count >= self.hold:
            if label != self._last_event:
                self._last_event = label
                self._last_fire_count = self._count
                ev = dict(gesture=label, conf=round(conf, 3))
            elif label != "still" and \
                    self._count - self._last_fire_count >= self.repeat_ticks:
                self._last_fire_count = self._count
                ev = dict(gesture=label, conf=round(conf, 3))
        return state, ev
