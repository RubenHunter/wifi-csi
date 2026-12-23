# Gotchas

## One recvCSI

One `recvCSI` per router. A second one fights the first for the CSI hardware. `csi router stream` runs `killall recvCSI nc cat` before it starts. Do not start a second stream by hand.

## pkill eats the shell

The router has no `pkill`. On the PC, `pkill -f recvCSI` matches the shell command line that contains `recvCSI` and can kill the shell you typed it in. Use `killall` on the router, the way the CLI does.

## scp -O

OpenWrt's dropbear does not speak the new SFTP-based scp. Use `scp -O`. Without `-O` the copy fails and looks like an auth problem.

## dropbear -y

The hop from the PC to TX goes through RX: `ssh -y root@10.66.1.1`. `-y` is dropbear's "accept the host key" flag. Without it the nested hop sits on a prompt you cannot see. The CLI already passes `-y`. A hand-rolled `ssh root@10.66.1.1` from RX will hang the same way.

SSH from the PC also needs `HostKeyAlgorithms +ssh-rsa`. User is `root`. The routers do not offer a newer host key.

## Listener before nc

`nc` on the router dials the PC. If nothing is listening, the dial fails, the stream loop sleeps 2 seconds, and it tries again. `csi router stream` refuses to SSH if `127.0.0.1:8090` is refused. Start `csi up` first. Do not point `nc` at a closed port and then wonder why the hub is quiet.

## UFW

8090 has to accept the router. 8080–8085 are the pages and their websockets. If UFW is on and those are denied, the hub never sees a frame and the browser never loads. See `docs/running.md`. 8095 is localhost. Leave it closed.

## 5 GHz MCS pin

Only 2.4 GHz has worked live. 5 GHz false-triggers. The extra channel, the third antenna, HT40, and 114 tones are theoretical. Possible causes, not proven, are neighbors above or below, the laptop fan, and other nearby motion. It needs more research and testing. It is not a working demo.

If you are still poking at it: auto rate yields zero CSI. The pin is `ht-mcs-5` 8. Do not remove it. Radar cuts stay at 0.06 / 0.085. Idle used to sit inside them because the phase unwrap slipped. `csi/coherent.py` brings replayed idle under 0.06. That has not been confirmed live. See `docs/tuning.md`.
