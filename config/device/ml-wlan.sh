#!/bin/sh
# virgo MAINLINE WiFi: associate CMCC_A329 and hold a static 192.168.31.128.
# Runs inside the Alpine rootfs via chroot, launched DETACHED by ml-stage2.sh.
#
# 2026-11-14 fix (evidence-based):
#   The static IP used to be set ONLY inside the "wpa_state=COMPLETED" branch.
#   On the 03:25 boot association stayed in SCANNING for the whole 80s wait,
#   ml-wlan.sh took the "association failed" branch and wlan0 was left with
#   NO IPv4 -> 192.168.31.128 unreachable from the host after a reboot.
#   wpa_supplicant(-B) is resident and later reaches COMPLETED by itself
#   (observed SCANNING -> COMPLETED), so the L3 address must exist BEFORE that.
#   Fix: configure the address right after the interface is up, then keep a
#   small idempotent watchdog loop in THIS (already detached, resident) script
#   so a link flap cannot silently drop it again.  No new daemon, no stage2
#   edit, no orphan subshell.
[ -x /usr/local/sbin/virgo-boot.sh ] && { /bin/sh /usr/local/sbin/virgo-boot.sh >/dev/null 2>&1 & }
[ -x /usr/local/sbin/virgo-pulseaudio.sh ] && { /bin/sh /usr/local/sbin/virgo-pulseaudio.sh >/dev/null 2>&1 < /dev/null & }
IF=wlan0
CONF=/etc/wpa_supplicant/wpa_supplicant.conf
LOG=/var/log/ml-wlan.log
STATE=/var/run/ml-wlan.state
IPADDR=192.168.31.128
GW=192.168.31.1
WPA=/sbin/wpa_supplicant
CLI=/sbin/wpa_cli
AWK=/usr/bin/awk
HEAD=/usr/bin/head
BB=/bin/busybox
WLAN_MAC=00:0a:f5:89:89:ff
PSK=15209b7289df9936e1f906f25724de21c878881873e631e0b5b23e867a0633b9
PATH=/bin:/sbin:/usr/bin:/usr/sbin
export PATH

exec >>"$LOG" 2>&1
echo "=== ml-wlan $(date) ==="

mkdir -p /etc/wpa_supplicant /var/run/wpa_supplicant /var/log /run
cat > "$CONF" <<EOF
ctrl_interface=/var/run/wpa_supplicant
country=CN
ap_scan=1
update_config=0
network={
	ssid="CMCC_A329"
	psk=$PSK
	key_mgmt=WPA-PSK
	priority=1
}
EOF

echo '--- waiting for wlan0 ---'
n=0
while [ ! -d /sys/class/net/$IF ] && [ $n -lt 90 ]; do
	sleep 1
	n=$((n + 1))
done
if [ ! -d /sys/class/net/$IF ]; then
	echo '!! wlan0 never appeared (check pronto DT + wcnss.mdt + modules)'
else
	CUR=$(cat /sys/class/net/$IF/address 2>/dev/null)
	echo "wlan0 ready after ${n}s, MAC=$CUR"

	# clear any stale control socket / process first: the interface must be down
	# before its MAC can be changed.
	for p in $($BB ps 2>/dev/null | $AWK '/[w]pa_supplicant/{print $1}'); do
		kill "$p" 2>/dev/null
	done
	rm -f /var/run/wpa_supplicant/$IF
	sleep 1

	if [ "$CUR" != "$WLAN_MAC" ]; then
		/sbin/ip link set $IF down 2>/dev/null
		/sbin/ip link set $IF address $WLAN_MAC 2>&1
		echo "set MAC -> $WLAN_MAC rc=$? now=$(cat /sys/class/net/$IF/address)"
	fi

	/sbin/ifconfig $IF up 2>/dev/null

	# >>> THE FIX: L3 address does NOT depend on WPA association. <<<
	/sbin/ifconfig $IF $IPADDR netmask 255.255.255.0 up 2>/dev/null
	echo "static IP $IPADDR configured BEFORE association (rc=$?)"

	$WPA -B -Dnl80211 -i$IF -c$CONF -t 2>&1
	echo "wpa_supplicant start rc=$?"

# wcn36xx BMPS powersave bug -> periodic association timeout (dmesg).
# /etc/network/if-up.d/ hook never fires: ml-wlan uses ifconfig, not ifup.
/usr/sbin/iw dev $IF set power_save off 2>/dev/null
echo "power_save=$(/usr/sbin/iw dev $IF get power_save 2>/dev/null)"
	sleep 3

	echo '--- waiting for WPA association (informational only) ---'
	n=0
	while [ $n -lt 40 ]; do
		$CLI -i$IF status 2>/dev/null | grep -q 'wpa_state=COMPLETED' && break
		sleep 2
		n=$((n + 1))
	done

	if $CLI -i$IF status 2>/dev/null | grep -q 'wpa_state=COMPLETED'; then
		echo "CMCC_A329 $IPADDR gw=$GW ssh:22" > "$STATE"
		echo "associated: $IPADDR/24 on $IF"
		/sbin/ifconfig $IF 2>&1 | $HEAD -3
	else
		echo '!! association not completed yet (wpa_supplicant keeps retrying); IP already set'
		$CLI -i$IF status 2>&1 | $HEAD -12
	fi
fi
echo '--- ml-wlan setup done; entering resident IP watchdog ---'

# Resident, idempotent L3 keeper.  This script is already detached by stage2,
# so staying alive here avoids an orphan subshell whose lifetime was uncertain.
# Only the ONE thing the logs showed to be lost is maintained: the wlan0 IPv4.
while :; do
	if [ -d /sys/class/net/$IF ]; then
		if ! /sbin/ip -4 addr show dev $IF 2>/dev/null | grep -q "$IPADDR"; then
			/sbin/ifconfig $IF $IPADDR netmask 255.255.255.0 up 2>/dev/null
			echo "$(date) WATCHDOG: wlan0 $IPADDR re-asserted"
		fi
	fi

	# WiFi owns the default route on this 7x24 box (USB is charge-only).
	# Idempotent: only touch the routing table when the WiFi default is gone.
	if ! /sbin/ip route 2>/dev/null | grep -q "default via $GW dev $IF"; then
		/sbin/ip route del default dev usb0 2>/dev/null
		/sbin/ip route add default via $GW dev $IF
		echo "$(date) WATCHDOG: default -> $GW dev $IF rc=$?"
	fi

	sleep 20
done
