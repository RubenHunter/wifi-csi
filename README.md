# CSI WiFi

Two Netgear WNDR4300TN v1 routers, custom OpenWrt, `ar9003_csi`. One floods packets. The other records channel state and ships the bytes to a PC. Python turns that into a motion number, a coarse gesture, and three browser pages.

The path that has run live is 2.4 GHz. Channel 6, HT20, 2×2, 56 tones.

## Sim

No radios. No SSH.

```
cd ~/Projects/csi-wifi
python -m venv .venv && .venv/bin/pip install -e .
csi up --sim
```

Radar: <http://127.0.0.1:8080>. Gestures: <http://127.0.0.1:8082>. Vital: <http://127.0.0.1:8084>.

## Live 2.4 GHz

`csi up` starts the hub and the three pages. It does not SSH. It does not run router setup.

```
csi up
csi router stream
csi router flood
```

`csi router stream` checks that something is listening on `127.0.0.1:8090` first. `csi up` starts that listener. If the link is not already `CSI-LINK` on channel 6, run `csi router setup --band 24g` before the stream.

`csi down` stops the units. `csi status` prints which units are active and the last hub timestamp.

The LED demo is not a unit. Run `python -m apps.led` when you want it.

## 5 GHz

Not a quick-start. Only 2.4 GHz has worked live. 5 GHz false-triggers. The extra channel, the third antenna, HT40, and 114 tones are theoretical. Possible causes, not proven, are neighbors above or below, the laptop fan, and other nearby motion. It needs more research and testing.

`csi up --band 5g` prints a warning before it starts anything. That flag is not a working demo.

Notes: [signal path](docs/signal-path.md), [hardware](docs/hardware.md), [running](docs/running.md), [tuning](docs/tuning.md), [gotchas](docs/gotchas.md).
