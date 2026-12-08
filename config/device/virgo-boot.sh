#!/bin/sh
# virgo-boot.sh -- per-boot bring-up of backlight, LED modules and the charge guard.
#
# Hooked from /usr/local/sbin/ml-wlan.sh (line 2), which ml-stage2.sh starts on
# every boot, so this runs even when the panel/WiFi path fails.
#
# Sequence matters:
#   1. modprobe the LED / VADC stack (all built as modules in this kernel)
#   2. give the LPG + WLED probes a moment, then turn the panel backlight on
#   3. start virgo-charge.sh once (it owns the charge gate and the status LED)

S=/usr/local/sbin
LOG=/var/log/virgo-boot.log
# The initramfs init exports PATH=/bin:/sbin, so anything in /usr/bin
# (setsid, for one) is invisible here even though it exists.  Pin the path.
PATH=/bin:/sbin:/usr/bin:/usr/sbin
export PATH
mkdir -p /var/log /run

echo "=== virgo-boot $(date -u '+%F %T') ===" >>"$LOG"

for m in led-class-multicolor leds-qcom-lpg qcom-vadc-common qcom-spmi-vadc; do
modprobe "$m" 2>>"$LOG"
done

# LPG/WLED bind asynchronously; one second is enough on this board.
sleep 1


if [ -x "$S/virgo-bl.sh" ]; then
"$S/virgo-bl.sh" off >>"$LOG" 2>&1
echo "backlight: $(cat /sys/class/backlight/backlight/brightness 2>/dev/null)" >>"$LOG"
else
echo "missing $S/virgo-bl.sh" >>"$LOG"
fi

echo "leds: $(ls /sys/class/leds 2>/dev/null | tr '\n' ' ')" >>"$LOG"
echo "vadc: $(ls /sys/bus/iio/devices/iio:device0/ 2>/dev/null | grep -c in_voltage) channels" >>"$LOG"

# USB net watchdog.
# Raising smbb-usbin/charge_control_limit makes the gadget re-enumerate once,
# which can wipe usb0's address on either side of the bridge and leave the box
# unreachable until someone plugs a keyboard in.  Keep re-asserting it.
# (chroot does not change the network namespace, so usb0 is visible here.)
if ip link show usb0 >/dev/null 2>&1; then
(
while :; do
if ! ip -4 addr show dev usb0 2>/dev/null | grep -q '192.168.127.2'; then
ip link set usb0 up 2>/dev/null
ip addr add 192.168.127.2/24 dev usb0 2>/dev/null && \
echo "$(date -u '+%F %T') usb0 address re-asserted" >>"$LOG"
fi
sleep 30
done
) >/dev/null 2>&1 &
echo "usb net watchdog started" >>"$LOG"
else
echo "no usb0 yet - watchdog not started" >>"$LOG"
fi

# Per-boot helpers: USB network watchdog, then the single charge guard.
# Charge policy + status LED: exactly one resident guard.
if ps | grep -q '[v]irgo-charge'; then
echo "virgo-charge already running" >>"$LOG"
else
rm -f /run/virgo-charge/pid
if [ -x "$S/virgo-charge.sh" ]; then
"$S/virgo-charge.sh" >>"$LOG" 2>&1 &
echo "virgo-charge started (pid $!)" >>"$LOG"
else
echo "missing virgo-charge.sh - charge policy NOT running" >>"$LOG"
fi
fi

# 7x24 server: load netfilter modules (needed for docker bridge+NAT), then start
# the container engine once per boot. No /etc/init.d/docker in this rootfs, so we
# launch dockerd directly. Kernel modules were copied from the build tree into
# /lib/modules/6.16.12/kernel/; depmod + modprobe makes bridge/NAT work.
# Portainer uses --network host and --restart=always, so it comes back by itself.
depmod -a 6.16.12 2>/dev/null
for m in nf_tables nfnetlink nft_compat nft_chain_nat nft_masq nft_ct nft_nat nft_redir nft_reject nft_limit nft_conncount nft_log nft_fib nf_nat nf_conntrack nf_defrag_ipv4 nf_defrag_ipv6 iptable_nat iptable_filter iptable_mangle iptable_raw xt_nat xt_MASQUERADE xt_REDIRECT xt_conntrack xt_addrtype xt_mark xt_multiport xt_tcpudp xt_CHECKSUM xt_comment xt_tcpmss xt_TCPMSS xt_statistic xt_l2tp xt_ipvs xt_cgroup; do
	modprobe "$m" 2>>"$LOG"
done
echo "netfilter modules loaded: $(lsmod | grep -cE 'nf_|nft|iptable|xt_')" >>"$LOG"
if ps | grep -q '[d]ockerd'; then
	echo "dockerd already running" >>"$LOG"
else
	setsid /usr/bin/dockerd --host=unix:///var/run/docker.sock --storage-driver=overlay2 --max-concurrent-downloads=1 >>"$LOG" 2>&1 < /dev/null &
	echo "dockerd started (pid $!)" >>"$LOG"
fi


# --- Bluetooth (WCN3680 / btqcomsmd) bring-up, added 2026-11-21 ---
# The stock btqcomsmd.ko sets HCI_QUIRK_USE_BDADDR_PROPERTY but virgo's DTB has
# no local-bd-address, so hci0 comes up UNCONFIGURED (up => EOPNOTSUPP).  We use
# a 5-byte-patched copy (btqcomsmd-nop.ko, only that set_bit + its relocation
# NOPed; CRC/symbols/ftrace untouched) so hci0 uses the firmware-reported addr.
BT_KO=/lib/modules/6.16.12/kernel/drivers/bluetooth/btqcomsmd-nop.ko
if [ -f "$BT_KO" ]; then
	if ! lsmod | grep -q '^btqcomsmd'; then
		# btqca must load first: it exports qca_set_bdaddr_rome.
		modprobe btqca 2>>"$LOG"
		insmod "$BT_KO" 2>>"$LOG"
	fi
	if [ -e /sys/class/bluetooth/hci0 ]; then
		hciconfig hci0 up 2>>"$LOG"
	fi
fi
echo "bt: hci0=$(hciconfig hci0 2>/dev/null | grep -c 'UP RUNNING')" >>"$LOG"
# BlueZ user space (bluetoothd is not on the init PATH; use absolute path).
if ! ps | grep -q '[b]luetoothd'; then
	mkdir -p /run/dbus
	dbus-daemon --system --fork 2>>"$LOG"
	setsid /usr/lib/bluetooth/bluetoothd >>"$LOG" 2>&1 < /dev/null &
fi
# Wait for bluetoothd to register on D-Bus before sending mgmt commands.
_i=0
while [ $_i -lt 15 ]; do
	if btmgmt info >/dev/null 2>&1; then break; fi
	_i=$((_i+1))
	sleep 1
done
# Correct btmgmt syntax: "discov yes" (not "discoverable on") and "pairable on".
btmgmt discov yes >>"$LOG" 2>&1
btmgmt pairable on >>"$LOG" 2>&1
echo "bt: daemon=$(ps | grep -c '[b]luetoothd') wait=$_i settings=$(btmgmt info 2>/dev/null | grep 'current settings')" >>"$LOG"
# --- end Bluetooth ---

exit 0
