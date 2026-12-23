# Signal path

The working setup is 2.4 GHz. TX floods. The link crosses a wall. A person stands near that link. RX records.

![Working 2.4 GHz link: TX, wall, RX, person near the link](diagrams/link.svg)

## Packets

```mermaid
sequenceDiagram
    participant TX as TX flood
    participant RX as RX recvCSI
    participant NC as nc
    participant Hub as hub :8090
    participant Tee as tee :8095
    participant Apps as apps
    TX->>RX: sendData
    RX->>NC: FIFO
    NC->>Hub: TCP
    Hub->>Tee: copy
    Tee->>Apps: clients on 127.0.0.1:8095
```

One `recvCSI` on the RX router. The CLI kills an old `recvCSI`, `nc`, and `cat` before starting another stream. Demos do not open their own listen port when the hub is up. A single demo can still listen on 8090 for debugging. The normal path is the hub.

Sim mode skips the hub and the routers. `csi up --sim` does not start `csi-hub`.

## Frames

```mermaid
flowchart LR
    parse --> lock[shape lock]
    lock -->|2.4 GHz| sanitize
    lock -->|5 GHz| coherent
    sanitize --> motion
    sanitize --> gesture
    coherent --> motion
    coherent --> gesture
```

1. `rx.parse_frame` unpacks the 25-byte header and the 10-bit imag/real pairs.
2. Shape lock keeps the dominant `(channel, nr, nc, tones)` after 300 warmup frames. A shape change resets every window. It does not crash.
3. The band file picks the phase residual with `phase`.
   - `sanitize`, 2.4 GHz: unwraps across tones and removes the slope and the mean, per link, per frame.
   - `coherent`, 5 GHz: undoes the HT40 rotation, compares with a slow reference of the room, and drops outlier frames. It never unwraps. See `docs/tuning.md`.
4. `motion.index` is the mean temporal standard deviation over a rolling window.
5. `gesture.tick` returns `still`, `wave`, or `bend`. Crouch and jump are both `bend`. `peak_f` is not a decision input.

AoA runs only when `nr >= 3` and the band enables it. The page may show an angle. Left/right was not shown. Multipath is the standing explanation. Zone is experimental. Breath rate was not validated on a live person.

Shape lock exists because 2.4 GHz beacons and a 5 GHz flood can land in the same capture. Only 2.4 GHz has worked live. 5 GHz false-triggers. The extra channel, the third antenna, HT40, and 114 tones are theoretical. Possible causes, not proven, are neighbors above or below, the laptop fan, and other nearby motion. It needs more research and testing. 5 GHz is not a working demo.

If no frame arrives for 1 second, the page says "no signal". It does not keep the last motion number looking live.
