# Tuning

Cuts, not a trained classifier. Code labels are `still`, `wave`, and `bend`. Crouch and jump are both `bend`. Left/right was not shown. Breath rate was not validated on a live person. `peak_f` is not a decision input. Do not document a peak-frequency split.

A sklearn classifier is future work. There is no code for it here.

## 2.4 GHz

These are the cuts the games were built on. The lab notes did not date them.

| Cut | Value |
|---|---|
| `act_floor` | 3e-4 |
| `act_mult` | 4.0 |
| `act_max` | 3e-3 |
| `calib_act` | 2e-3 |
| `wave_act` | 3e-2 |
| `state_low` | 0.06 |
| `state_high` | 0.085 |
| `event_thr` | 0.085 |

Activity below `act_floor` (and below `base * act_mult`, capped at `act_max`) is `still`. At or above `wave_act`, with motion spread under `jump_motion` (code default 0.85 when the band file omits it), the label is `wave`. Otherwise `bend`.

Idle motion in the 2.4 notes is about 0.04 rad. Jump and walk about 0.11–0.25. Those notes did not record a date.

## 5 GHz, 11 Sep 2026

Only 2.4 GHz has worked live. 5 GHz false-triggers. The extra channel, the third antenna, HT40, and 114 tones are theoretical. Possible causes, not proven, are neighbors above or below, the laptop fan, and other nearby motion. It needs more research and testing. This is not a working demo.

Activity medians that day: still 0.00012, crouch 0.130, wave 0.177, jump 0.229.

![Activity medians, 11 Sep 2026](diagrams/activity-5g.svg)

Motion spread medians that day: still 0.07, crouch 0.65, wave 0.76, jump 0.96.

![Motion spread medians, 11 Sep 2026](diagrams/motion-5g.svg)

Caption: this overlap is why 5 GHz never became a gesture demo. These medians are why 5 GHz never became a gesture demo. Crouch, wave, and jump sit on top of each other. The code still calls crouch and jump `bend`.

Radar cuts stay at 0.06 / 0.085 on purpose. Measured idle on 11 Sep 2026 was 0.069–0.08, so a still person reads as motion. Do not move those cuts to hide that.

Gesture numbers stored from that day, not a fix: `act_floor` 1e-3, `act_max` 5e-2, `calib_act` 1e-2, `wave_act` 1e-1, `jump_motion` 0.85. `side_ang_deg` 8 is in the file. It did not show a stable left/right split.
