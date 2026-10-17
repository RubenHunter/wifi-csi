# Running

Install once:

```
cd ~/Projects/csi-wifi
python -m venv .venv
.venv/bin/pip install -e .
```

The console script is `csi`. Units rewrite `ExecStart` to the Python that ran `csi up`, so use the venv that has the package.

## Sim

```
csi up --sim
```

No SSH. The hub unit is skipped. Radar, gestures, and vital start with `--sim`.

Open <http://127.0.0.1:8080>. The page should say `CSI radar`, not a HUD wordmark. Status becomes `live` when frames arrive.

## Live 2.4 GHz

`csi up` never SSHs. It writes `~/.config/csi-wifi/env`, installs user units under `~/.config/systemd/user/`, daemon-reloads, and starts:

- `csi-hub`
- `csi-radar`
- `csi-gestures`
- `csi-vital`

```
csi up
csi router stream
csi router flood
```

Start the listener before `nc`. `csi router stream` opens a 1-second TCP connection to `127.0.0.1:8090` first. Connection refused exits. It does not start `nc`.

`csi router setup --band 24g` applies `config/bands/24g.toml` over SSH. The routers may already be on that link. Setup is not part of `csi up`.

`csi router stream` uses PC `192.168.1.100` from `config/lab.toml`, unless you pass `--pc-ip`. A missing address is an error. It does not fall back to `192.168.1.10`.

`csi router flood` starts `sendData` on TX, hopped through RX.

```
csi down
csi status
```

`csi down` stops the four units. The hub writes `~/.config/csi-wifi/hub.status` with the last frame timestamp. `csi status` prints unit state and that file.

The LED app is not a unit. `python -m apps.led` when you want it. Router address comes from the lab file (`192.168.1.1`).

## Ports

| Port | Role |
|---|---|
| 8090 | hub listen, router `nc` target |
| 8095 | hub tee |
| 8080 / 8081 | radar HTTP / websocket |
| 8082 / 8083 | gestures HTTP / websocket |
| 8084 / 8085 | vital HTTP / websocket |

If UFW is on, allow the hub and the web ports:

```
sudo ufw allow 8090/tcp
sudo ufw allow 8080:8085/tcp
```

8095 stays on localhost. Do not open it.

## SSH

User `root`. The routers offer `ssh-rsa`, so the client needs `HostKeyAlgorithms +ssh-rsa`. The nested hop from RX to TX is `ssh -y`. Copying a file wants `scp -O`. The router has no `pkill`.

## 5 GHz

Not a start procedure. Only 2.4 GHz has worked live. 5 GHz false-triggers. The extra channel, the third antenna, HT40, and 114 tones are theoretical. Possible causes, not proven, are neighbors above or below, the laptop fan, and other nearby motion. It needs more research and testing.

`csi up --band 5g` prints this before starting anything:

> 5 GHz is not a working demo. It false-triggers. Only 2.4 GHz has run sensibly in real time. The extra channel, the third antenna, and the wider channel are theoretical. Continuing because you passed --band 5g.

`csi router setup --band 5g` prints the same warning. It is not the happy path. Do not treat it as a working demo.
