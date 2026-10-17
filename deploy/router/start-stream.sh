#!/bin/sh
PC_IP=$1
PORT=$2
[ -z "$PC_IP" ] && exit 1
[ -z "$PORT" ] && exit 1
FIFO=/tmp/csi.fifo

lsmod | grep -q ar9003_csi || insmod /lib/modules/$(uname -r)/ar9003_csi.ko 2>/dev/null || true
lsmod | grep -q ar9003_csi || echo "WARNING: ar9003_csi not loaded"

while true; do
  rm -f $FIFO
  mkfifo $FIFO
  recvCSI $FIFO >/dev/null 2>&1 &
  PID=$!
  cat $FIFO | nc $PC_IP $PORT
  kill $PID 2>/dev/null
  sleep 2
done
