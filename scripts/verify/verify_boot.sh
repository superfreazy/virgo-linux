#!/bin/sh
# 开机验收：从主机侧检查主线是否真正起来了。
# 用法: sh scripts/verify/verify_boot.sh [设备IP，默认192.168.31.128]
# 判据只看终态证据，不看枚举/返回码。

HOST=${1:-192.168.31.128}
PASS=0
FAIL=0
ck() {
  if [ "$1" = "0" ]; then echo "  [OK]   $2"; PASS=$((PASS+1));
  else echo "  [FAIL] $2"; FAIL=$((FAIL+1)); fi
}

echo "== 1. 网络可达 =="
ping -c 3 -W 2 "$HOST" >/dev/null 2>&1
ck $? "ping $HOST"

echo "== 2. SSH + 内核版本 =="
KVER=$(ssh -o ConnectTimeout=8 -o StrictHostKeyChecking=no root@"$HOST" 'uname -r' 2>/dev/null)
[ "$KVER" = "6.16.12" ]
ck $? "uname -r = 6.16.12 (实际: ${KVER:-无响应})"

echo "== 3. 默认路由走 WiFi =="
ssh -o ConnectTimeout=8 root@"$HOST" 'ip route 2>/dev/null | grep -q "default via 192.168.31.1 dev wlan0"' 2>/dev/null
ck $? "default via 192.168.31.1 dev wlan0"

echo "== 4. 关键守护进程 =="
N=$(ssh -o ConnectTimeout=8 root@"$HOST" 'ps | grep -cE "[d]ockerd|[b]luetoothd|[w]pa_supplicant"' 2>/dev/null)
[ "${N:-0}" -ge 2 ]
ck $? "dockerd/bluetoothd/wpa_supplicant 中至少 2 个在跑 (实际: ${N:-?})"

echo "== 5. 息屏状态 =="
BL=$(ssh -o ConnectTimeout=8 root@"$HOST" 'cat /sys/class/backlight/backlight/brightness 2>/dev/null' 2>/dev/null)
[ "$BL" = "0" ]
ck $? "背光 brightness=0 (实际: ${BL:-?})"

echo ""
echo "结果: PASS=$PASS FAIL=$FAIL"
if [ "$FAIL" -eq 0 ]; then echo "✅ 主线启动验收通过"; else echo "❌ 有 $FAIL 项未通过，按 docs/05-verify.md 逐项排查"; fi
exit $FAIL
