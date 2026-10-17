# Firmware

The images were built with `~/atheros-csi/build/build-docker.sh` for the WNDR4300 (target `ar71xx/nand`).

They are not in this repo. Do not copy them in. Do not vendor `~/atheros-csi/src`.

They live under `~/atheros-csi/src/bin/targets/ar71xx/nand/`:

- `openwrt-ar71xx-nand-wndr4300-squashfs-sysupgrade.tar`
- `openwrt-ar71xx-nand-wndr4300-ubi-factory.img`

`sha256sums` is in that same directory. This folder is a pointer. It is not a release.
