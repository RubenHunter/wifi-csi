#!/bin/sh
set -e
[ -n "$SSID" ] && [ -n "$CHANNEL" ] && [ -n "$HTMODE" ] && [ -n "$LINK_IP" ] && [ -n "$PSK" ] && [ -n "$ROLE" ] || exit 1

if [ "$CHANNEL" = "36" ] || [ "$HTMODE" = "HT40" ]; then
  HWMODE=11a
else
  HWMODE=11g
fi

[ "$ROLE" = "tx" ] || [ "$ROLE" = "rx" ] || exit 1

[ -s /etc/config/wireless ] || wifi detect > /etc/config/wireless

RADIO=""
for i in 0 1 2; do
  hw=$(uci -q get wireless.radio$i.hwmode || true)
  [ "$hw" = "$HWMODE" ] && RADIO=radio$i && break
done
[ -n "$RADIO" ] || exit 1

IFACE=""
for i in 0 1 2; do
  d=$(uci -q get "wireless.@wifi-iface[$i].device" || true)
  [ "$d" = "$RADIO" ] && IFACE="@wifi-iface[$i]" && break
done
if [ -z "$IFACE" ]; then
  uci add wireless wifi-iface >/dev/null
  uci set "wireless.@wifi-iface[-1].device=$RADIO"
  IFACE="@wifi-iface[-1]"
fi

uci set wireless.$RADIO.disabled=0
uci set wireless.$RADIO.hwmode=$HWMODE
uci set wireless.$RADIO.channel="$CHANNEL"
uci set wireless.$RADIO.htmode="$HTMODE"
uci set "wireless.$IFACE.ssid=$SSID"
uci set "wireless.$IFACE.encryption=psk2"
uci set "wireless.$IFACE.key=$PSK"

if [ "$ROLE" = "tx" ]; then
  uci set "wireless.$IFACE.mode=ap"
  uci set "wireless.$IFACE.network=wifi_link"
  uci set network.wifi_link=interface
  uci set network.wifi_link.proto=static
  uci set network.wifi_link.ipaddr="$LINK_IP"
  uci set network.wifi_link.netmask=255.255.255.0
  uci set "system.@system[0].hostname=csi-tx"
else
  uci set "wireless.$IFACE.mode=sta"
  uci set "wireless.$IFACE.network=wwan_txlink"
  uci set network.wwan_txlink=interface
  uci set network.wwan_txlink.proto=static
  uci set network.wwan_txlink.ipaddr="$LINK_IP"
  uci set network.wwan_txlink.netmask=255.255.255.0
  grep -q ar9003_csi /etc/modules.d/* 2>/dev/null || echo ar9003_csi > /etc/modules.d/zz-csi
  uci set "system.@system[0].hostname=csi-rx"
fi

uci commit
/etc/init.d/network reload
wifi up
if [ "$ROLE" = "tx" ]; then
  ifup wifi_link
else
  ifup wwan_txlink
fi
