#!/bin/sh
# usage: keepalive.sh command [args...]  - restarts command if it exits, stops when Wayland is gone
: "${XDG_RUNTIME_DIR:=/run/user/1000}"
export XDG_RUNTIME_DIR
LOG="$XDG_RUNTIME_DIR/$(basename "$1").log"
while true; do
  [ -n "$WAYLAND_DISPLAY" ] && [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ] || exit 0
  [ "$(stat -c %s "$LOG" 2>/dev/null || echo 0)" -gt 1000000 ] && : > "$LOG"
  "$@" >> "$LOG" 2>&1
  sleep 2
done