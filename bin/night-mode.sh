#!/usr/bin/env bash
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export WAYLAND_DISPLAY="$(ls -t "$XDG_RUNTIME_DIR"/wayland-* 2>/dev/null | grep -v '\.lock$' | head -n 1 | xargs -r basename)"
export HYPRLAND_INSTANCE_SIGNATURE="$(ls -t "$XDG_RUNTIME_DIR"/hypr/ 2>/dev/null | head -n 1)"

pgrep -f '[n]ight-clock.py' >/dev/null && exit 0

python3 "$HOME/.local/bin/night-clock.py" &
NC_PID=$!
sleep 0.95

# stop the supervisors first, otherwise keepalive.sh relaunches everything within 2s
pkill -f '[k]eepalive.sh' 2>/dev/null || true
pkill -f '[h]ome-widgets.py' 2>/dev/null || true
pkill -f '[u]i-overlays.py' 2>/dev/null || true
pkill -x waybar 2>/dev/null || true

wait "$NC_PID"
