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

Those numbers, and both diagrams, come from `phase.sanitize`. That is not what 5 GHz runs now.

### What the false triggers were

Replaying the 11 Sep captures showed two faults in the signal path. Neither is a neighbour or the fan.

- 802.11n rotates the upper half of an HT40 channel by 90 degrees. Tones 56 and 57 sit 1.5–2 rad apart on a still link. Noise takes that past pi, `np.unwrap` slips by 2 pi, and half the link jumps. In `still.npz` one link did this on half its frames.
- About 1 % of frames do not match the frames around them, on every link at once. The driver records any HT frame it hears, including failed decodes. Whose frames they are was not established.

`csi/coherent.py` handles both. It undoes the rotation, compares each frame with a slow reference instead of unwrapping, and drops frames that jump. 2.4 GHz still runs `phase.sanitize`.

### Replay, same captures, before and after

Offline only. **Not yet run on a live link.** The cuts were chosen on these same captures, so expect live numbers to be worse.

| | Before | After |
|---|---|---|
| Motion index, still, highest | 0.351 | 0.052 |
| Motion index, moving, lowest | 0.243 | 0.078 |
| False gestures in `still`, `still2`, `still2b` | 34 | 0 |

| Cut | Value | Why |
|---|---|---|
| `act_floor` | 3e-4 | still peaks at 2.5e-4, crouch starts at 3.2e-4 |
| `act_max` | 6e-4 | a noisy calibration cannot hide a gesture |
| `calib_act` | 3e-4 | calibration learns quiet ticks only |
| `wave_act` | 6e-4 | any clear motion |
| `jump_motion` | 0.15 | wave tops out at 0.13, jump starts at 0.15 |
| `presence` | 0.085 | same as the radar `state_high` |

The radar cuts did not move. They are still 0.06 / 0.085. Still now sits under them.

Crouch still reads as `wave`. Its spread, 0.07–0.15, covers the same range as wave. Only jump lands in `bend`. The margin between still and a slow crouch is thin.

### Check it yourself

```
python -m apps.replay --band 5g --idle still2_strict.npz still.npz still2.npz wave.npz jump.npz
```

A still capture should print `still=100%` and no events. If live idle motion sits above 0.06, record a still capture and replay it before moving a cut.
