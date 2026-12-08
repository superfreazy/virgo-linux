#!/bin/sh
# 从 lk2nd 环境彻底回退到原厂 boot。
#
# 背景：lk2nd 运行时把 boot 分区前 512KiB 拆成虚拟 "lk2nd" 分区，
# `fastboot flash boot` 在 lk2nd 环境下写到物理 +512KiB，覆盖不到 lk2nd 本体。
# 因此在 lk2nd 的 fastboot 里必须分两段刷：
#   fastboot flash boot   stock-rest.img   (= 原厂 boot 去掉前 512KiB)
#   fastboot flash lk2nd  stock-512k.img    (= 原厂 boot 的前 512KiB，覆盖 lk2nd 本体)
#
# 若你当前在【原厂 fastboot】(getvar product = MSM8974)，直接一条命令即可：
#   fastboot flash boot virgo_boot.img
# 本脚本用于 lk2nd 环境下的两段回退。

set -e
STOCK=${1:-releases/virgo_boot.img}
TMP=${TMPDIR:-/tmp}/virgo-restore
mkdir -p "$TMP"

head -c 524288 "$STOCK" > "$TMP/stock-512k.img"
tail -c +524289 "$STOCK" > "$TMP/stock-rest.img"

echo "== 重组校验（应还原为原厂 boot md5 890f3785ca45d8116792bcf94e8a5640）=="
cat "$TMP/stock-512k.img" "$TMP/stock-rest.img" | md5sum

echo "== 确认当前在 lk2nd fastboot =="
echo "请在手机上进入 fastboot，然后确认: fastboot getvar product"
echo "  - 若返回 lk2nd-msm8974 -> 继续本脚本的两段刷写"
echo "  - 若返回 MSM8974（原厂）-> 直接: fastboot flash boot $STOCK 即可，不用本脚本"

read -r -p "确认在 lk2nd fastboot 且设备已连接? [y/N] " ans
[ "$ans" = "y" ] || { echo "已取消"; exit 1; }

fastboot devices
fastboot flash boot "$TMP/stock-rest.img"
fastboot flash lk2nd "$TMP/stock-512k.img"
fastboot reboot

echo "完成。重启后应为原厂 MIUI：adb devices 见 d4a3338，getprop sys.boot_completed=1"
