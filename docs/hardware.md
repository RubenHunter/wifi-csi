# Hardware

Both units are Netgear WNDR4300TN v1. Custom OpenWrt. Userspace tools are `ar9003_csi`, `recvCSI`, and `sendData`.

| | TX | RX |
|---|---|---|
| MAC | `dc:ef:09:d5:b1:fa` | `b0:7f:b9:35:ad:94` |
| Hostname | `csi-tx` | `csi-rx` |
| PSU | 12 V 1 A spare | official PSU |

TX sits in the other room, about 0.5–1 m from the wall. The line of sight crosses that wall. The PC cables into the RX LAN port. The PSU and the distance are from the lab notes. Those notes did not record a date.

Lab addresses, both bands: PC `192.168.1.100`, RX LAN `192.168.1.1`, TX management `10.66.1.1`, PSK `csi-demo-123`. The PSK is already on the flashed routers. This repo does not rotate it. Management stays on `10.66.1.1` so TX is reachable even if the CSI radio is not the 2.4 link.

## 2.4 GHz

This is the working link.

- SSID `CSI-LINK`
- channel 6, HT20
- TX `10.66.1.1`, RX `10.66.1.2`
- MCS pin `ht-mcs-2.4` 8
- 2×2, 56 tones
- AoA off. Only two receive chains.

## 5 GHz

The 5 GHz radio is the AR9580. It is not a working demo. Only 2.4 GHz has worked live. 5 GHz false-triggers. The extra channel, the third antenna, HT40, and 114 tones are theoretical. Possible causes, not proven, are neighbors above or below, the laptop fan, and other nearby motion. It needs more research and testing.

The experimental file, not a setup to demo:

- SSID `CSI-LINK-5G`
- channel 36, HT40
- TX `10.66.5.1`, RX `10.66.5.2`
- MCS pin `ht-mcs-5` 8
- 3×2, 114 tones, on paper

Auto rate on 5 GHz yields zero CSI. Do not remove the pin.

`rmmod ar9003_csi` fails because `ath9k_hw` holds a ref. That is normal. Do not force it.
