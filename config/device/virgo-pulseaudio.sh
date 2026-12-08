#!/bin/sh
# virgo PulseAudio bluetooth autostart (independent script, backgrounded by ml-wlan.sh).
# Root cause fix 2026-11-22: avrcp_absolute_volume=1 breaks volume sync with the
# speaker (silent output despite healthy stream). Must be false.
PATH=/bin:/sbin:/usr/bin:/usr/sbin
export PATH
LOG=/var/log/virgo-pulseaudio.log
CONF=/etc/pa-bt.pa

echo "$(date '+%F %T') virgo-pulseaudio start" >> "$LOG"

if pidof pulseaudio >/dev/null 2>&1; then
    echo "$(date '+%F %T') already running pid=$(pidof pulseaudio), exit" >> "$LOG"
    exit 0
fi

# Bounded wait (max 60s) for dbus + bluetoothd. pidof only - NO dbus-send/btmgmt here.
i=0
while [ $i -lt 60 ]; do
    pidof dbus-daemon >/dev/null 2>&1 && pidof bluetoothd >/dev/null 2>&1 && break
    sleep 1
    i=$((i + 1))
done
echo "$(date '+%F %T') wait done ${i}s (dbus=$(pidof dbus-daemon) bt=$(pidof bluetoothd))" >> "$LOG"

pulseaudio --system -n --file="$CONF" --daemonize=yes --log-target=file:/var/log/pa-bt.log --log-level=info --exit-idle-time=-1 >> "$LOG" 2>&1
sleep 2
echo "$(date '+%F %T') PA_PID=$(pidof pulseaudio) rc_done" >> "$LOG"
