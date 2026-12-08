#!/bin/sh
# virgo-charge.sh -- SINGLE owner of the charge gate and the status LED.
#
# Policy (user, 2026-11-14):
#   * capacity <= 85 %  -> MUST be charging, temperature is NEVER consulted
#   * capacity >= 95 %  -> stop charging
#   * 85 < cap < 95     -> keep the previous state (hysteresis)
#   * LED: <20 red, 20..80 yellow, >80 green, always breathing
#
# capacity is the REAL PM8941 BMS hardware fuel gauge (OCV + coulomb counter)
# exposed by the patched qcom_smbb driver -- not a VADC voltage guess.
# The gate is re-asserted every tick, so runtime drift cannot stick.
set -u
PATH=/bin:/sbin:/usr/bin:/usr/sbin
export PATH

BIF=/sys/class/power_supply/smbb-bif
CAP=$BIF/capacity
OCV=$BIF/voltage_ocv
VBAT=$BIF/voltage_now
VMAX=$BIF/voltage_max
GATE=$BIF/charge_behaviour
CCET=$BIF/charge_control_end_threshold
USBIN=/sys/class/power_supply/smbb-usbin
LED=/sys/class/leds/rgb:status
BRIGHT=255                  # LPG global brightness (max 511)
LOG=/var/log/virgo-charge.log
RUN=/run/virgo-charge

STOP=95
START=85
CCET_PCT=95          # hardware CV ceiling 4.28 V, safety net only
USB_LIMIT=1500000
TICK=1

mkdir -p "$RUN" /var/log
log() { echo "$(date -u '+%F %T') $*" >>"$LOG"; }

if exec 9>"$RUN/lock"; then
	if ! flock -n 9; then
		log "another instance holds the lock, exiting"
		exit 0
	fi
fi
echo $$ >"$RUN/pid"

on_exit() {
	printf '0 0 0' >"$LED/multi_intensity" 2>/dev/null
	printf 'auto' >"$GATE" 2>/dev/null
	rm -f "$RUN/pid"
	log "exit: lamp off, gate=auto"
	exit 0
}
trap on_exit INT TERM HUP QUIT

gate_now() { cat "$GATE" 2>/dev/null || echo unknown; }

want=auto
prev=-1
step=0
old_b=$(cat "$LED/brightness" 2>/dev/null || echo 0)
printf '%s' "$BRIGHT" >"$LED/brightness" 2>/dev/null
log "start: STOP=$STOP START=$START CCET=$CCET_PCT TICK=${TICK}s brightness $old_b -> $(cat "$LED/brightness")"

while :; do
	# hardware CV ceiling (idempotent)
	if [ -f "$CCET" ]; then
		c=$(cat "$CCET" 2>/dev/null || echo -1)
		if [ "$c" != "$CCET_PCT" ]; then
			printf '%s' "$CCET_PCT" >"$CCET" 2>/dev/null
			log "CCET $c -> wrote $CCET_PCT (read back $(cat "$CCET"))"
		fi
	else
		log "WARN: no charge_control_end_threshold node (kernel without patch?)"
	fi

	# keep USB input current usable (default 100 mA otherwise)
	cur=$(cat "$USBIN/charge_control_limit" 2>/dev/null || echo 0)
	if [ "${cur:-0}" -lt "$USB_LIMIT" ] 2>/dev/null; then
		printf '%s' "$USB_LIMIT" >"$USBIN/charge_control_limit" 2>/dev/null
	fi

	cap=$(cat "$CAP" 2>/dev/null || echo -1)
	if [ "${cap:-0}" -lt 0 ] 2>/dev/null; then
		log "WARN: capacity unavailable (old kernel / BMS absent) - gate untouched"
	else
		[ "$cap" -ge "$STOP" ] && want=inhibit-charge
		[ "$cap" -le "$START" ] && want=auto

		g=$(gate_now)
		case "$g" in
		*"[inhibit-charge]"*) now=inhibit-charge ;;
		*"[auto]"*)           now=auto ;;
		*)                    now=unknown ;;
		esac
		if [ "$now" != "$want" ]; then
			printf '%s' "$want" >"$GATE" 2>/dev/null
			log "cap=$cap gate $now -> $want (read back $(gate_now))"
		fi
		if [ "$cap" != "$prev" ]; then
			log "cap=$cap ocv=$(cat "$OCV" 2>/dev/null) vbat=$(cat "$VBAT" 2>/dev/null) state=$want vmax=$(cat "$VMAX" 2>/dev/null)"
			prev=$cap
		fi

		# colour strictly by capacity
		if [ "$cap" -lt 20 ]; then
			r=255; gn=0; bl=0
		elif [ "$cap" -le 80 ]; then
			r=255; gn=170; bl=0
		else
			r=0; gn=255; bl=0
		fi
		case $((step % 10)) in
		0) k=8 ;; 1) k=20 ;; 2) k=48 ;; 3) k=96 ;; 4) k=160 ;;
		5) k=224 ;; 6) k=160 ;; 7) k=96 ;; 8) k=48 ;; 9) k=20 ;;
		esac
		# brightness must stay non-zero: the kernel leaves it at 0 on a
		# fresh boot, which makes even a correct colour completely dark.
		bn=$(cat "$LED/brightness" 2>/dev/null || echo 0)
		[ "$bn" = "$BRIGHT" ] || printf '%s' "$BRIGHT" >"$LED/brightness" 2>/dev/null
		printf '%d %d %d' $((r * k / 255)) $((gn * k / 255)) $((bl * k / 255)) \
			>"$LED/multi_intensity" 2>/dev/null
		step=$((step + 1))
	fi
	sleep "$TICK"
done
