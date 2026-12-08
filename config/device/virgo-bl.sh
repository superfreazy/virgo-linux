#!/bin/sh
# virgo-bl.sh -- panel backlight control for the 24x7 command-line box
#
# The mainline qcom-wled driver exposes /sys/class/backlight/backlight with a
# 0..4095 range.  virgo keeps LK's static frame on the panel (mainline does not
# take over MDSS), so this is the only knob that changes what you see:
#   brightness 0    -> backlight off (screen dark, board keeps running)
#   brightness 2048 -> comfortable default
#   brightness 4095 -> full
#
# Usage: virgo-bl.sh on|off|dim|set <0-4095>|get

BL=/sys/class/backlight/backlight
DEFAULT=${DEFAULT:-2048}

if [ ! -d "$BL" ]; then
	echo "no $BL" >&2
	exit 1
fi

max=$(cat "$BL/max_brightness" 2>/dev/null || echo 4095)
cur=$(cat "$BL/brightness" 2>/dev/null || echo 0)

set_bl() {
	v="$1"
	[ "$v" -gt "$max" ] && v="$max"
	[ "$v" -lt 0 ] && v=0
	echo "$v" >"$BL/brightness" 2>/dev/null || {
		echo "write failed" >&2
		exit 1
	}
	echo "$v"
}

case "${1:-get}" in
on)   set_bl "$DEFAULT" ;;
off)  echo 0 >$BL/bl_power 2>/dev/null; set_bl $max >/dev/null; sleep 0.3; set_bl 0 >/dev/null; echo 4 >$BL/bl_power 2>/dev/null; echo off ;;
dim)  set_bl $((max / 8)) ;;
set)  set_bl "${2:-$DEFAULT}" ;;
get)  echo "brightness=$cur max=$max" ;;
*)    echo "usage: $0 on|off|dim|set <n>|get" >&2; exit 2 ;;
esac
