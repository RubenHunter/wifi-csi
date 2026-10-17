#!/bin/sh
# auto rate on 5 GHz yields zero CSI; do not remove the pin.
[ -z "$SSID" ] && exit 1
[ -z "$MCS_FAMILY" ] && exit 1
[ -z "$MCS" ] && exit 1

IFACE=""
for w in wlan0 wlan1; do
  iwinfo $w info 2>/dev/null | grep -q "ESSID: \"$SSID\"" && IFACE=$w && break
done
[ -z "$IFACE" ] && exit 1

iw dev $IFACE set bitrates $MCS_FAMILY $MCS || exit 1

DST=""
while [ -z "$DST" ]; do
  DST=$(iwinfo $IFACE assoclist 2>/dev/null | grep -oE '([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}' | head -1)
  [ -z "$DST" ] && sleep 2
done

while true; do
  sendData $IFACE $DST 1000
done
