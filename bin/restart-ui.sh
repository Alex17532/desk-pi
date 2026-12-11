#!/bin/bash
export XDG_RUNTIME_DIR=/run/user/1000
export WAYLAND_DISPLAY=$(ls -t /run/user/1000/wayland-* 2>/dev/null | grep -v lock | head -n 1 | xargs -r basename)
export HYPRLAND_INSTANCE_SIGNATURE=$(ls -t /run/user/1000/hypr/ 2>/dev/null | head -n 1)
B=/home/alarm/.local/bin
if [ -z "$WAYLAND_DISPLAY" ]; then echo "No Wayland session found - is Hyprland running?"; exit 1; fi
pkill -f '[k]eepalive.sh'
pkill -f '[h]ome-widgets.py'
pkill -f '[u]i-overlays.py'
pkill -x waybar
sleep 1
rm -f /run/user/1000/*.log
setsid nohup $B/keepalive.sh waybar >/dev/null 2>&1 &
setsid nohup $B/keepalive.sh $B/ui-overlays.py >/dev/null 2>&1 &
setsid nohup $B/keepalive.sh $B/home-widgets.py >/dev/null 2>&1 &
sleep 1
echo "UI restarted"