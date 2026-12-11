#!/bin/sh
export XDG_RUNTIME_DIR=/run/user/1000
export HYPRLAND_INSTANCE_SIGNATURE=$(ls /run/user/1000/hypr/ | head -n 1)
PID=$(hyprctl clients -j | python3 -c "import sys,json; c=json.load(sys.stdin); print(c[-1]['pid'] if c else '')")
[ -n "$PID" ] && kill "$PID"
