#!/bin/sh
# virgo-wifi-keeper.sh -- recover wlan0 from radio-level disassociation.
# Background: resident IP watchdog in ml-wlan.sh only maintains IPv4 + default
# route; it never recovers from wpa_supplicant stuck in SCANNING after auth
# timeouts (weak signal -80dBm, channel-1 congestion + BT coex).
# Logic: ping gateway; on 2 consecutive failures force wpa_cli reconnect.
# Non-blocking, bounded, idempotent. Safe to run alongside ml-wlan watchdog.

LOG=/var/log/virgo-wifi-keeper.log
IF=wlan0
GW=192.168.31.1
WPACLI=/sbin/wpa_cli
PING=/bin/ping

[ -x "$WPACLI" ] || WPACLI=$(command -v wpa_cli)
[ -x "$PING" ] || PING=$(command -v ping)

echo "$(date '+%F %T') keeper start pid=$$" >> "$LOG"

FAIL=0
while :; do
	if "$PING" -c 2 -W 2 "$GW" >/dev/null 2>&1; then
		FAIL=0
	else
		FAIL=$((FAIL + 1))
		ST=$("$WPACLI" -i"$IF" status 2>/dev/null | grep wpa_state | cut -d= -f2)
		echo "$(date '+%F %T') PING_FAIL #$FAIL state=${ST:-unknown}" >> "$LOG"
		if [ "$FAIL" -ge 2 ]; then
			echo "$(date '+%F %T') ACTION: wpa_cli reconnect" >> "$LOG"
			"$WPACLI" -i"$IF" reconnect >> "$LOG" 2>&1
			sleep 10
			if "$PING" -c 2 -W 2 "$GW" >/dev/null 2>&1; then
				echo "$(date '+%F %T') RECOVERED after reconnect" >> "$LOG"
			else
				echo "$(date '+%F %T') still down after reconnect" >> "$LOG"
			fi
			FAIL=0
		fi
	fi
	sleep 30
done
