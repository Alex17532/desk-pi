#!/bin/bash
export XDG_RUNTIME_DIR=/run/user/1000
export WAYLAND_DISPLAY=$(ls -t /run/user/1000/wayland-* 2>/dev/null | grep -v lock | head -n 1 | xargs -r basename)
export HYPRLAND_INSTANCE_SIGNATURE=$(ls -t /run/user/1000/hypr/ 2>/dev/null | head -n 1)
echo "===== DIAG $(date) ====="
echo "--- load / temp / governor / uptime"
uptime
echo "temp: $(( $(cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo 0) / 1000 )) C   governor: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)   freq: $(( $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq 2>/dev/null || echo 0) / 1000 )) MHz"
echo "--- UI processes"
pgrep -af 'waybar|ui-overlays|home-widgets|night-clock' | grep -v keepalive | cut -c1-100
echo "--- memory"
free -m | sed -n 1,2p
ps -eo rss,comm --sort=-rss | head -8 | awk '{printf "%6.1f MB  %s\n", $1/1024, $2}'
echo "--- context switches per second over 5s (wakeup proxy, lower is better)"
snap() { for p in $(pgrep -f 'python3.*(home-widgets|ui-overlays)') $(pgrep -x waybar) $(pgrep -x Hyprland); do echo "$p $(awk '/ctxt_switches/{s+=$2} END{print s+0}' /proc/$p/status 2>/dev/null)"; done; }
snap > /tmp/ctx1; sleep 5; snap > /tmp/ctx2
while read -r p a; do b=$(awk -v p="$p" '$1==p{print $2}' /tmp/ctx2); echo "$(( (b - a) / 5 ))/s  $(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | cut -c1-45)"; done < /tmp/ctx1
echo "--- logs: errors / weather"
grep -hE 'Traceback|Error|CRITICAL|css:|weather:|calendar:' /run/user/1000/home-widgets.py.log /run/user/1000/ui-overlays.py.log /run/user/1000/waybar.log 2>/dev/null | sort | uniq -c | head -8
echo "--- boot time"
systemd-analyze 2>/dev/null | head -2
echo "--- running services"
systemctl list-units --type=service --state=running --no-legend 2>/dev/null | awk '{print $1}' | tr '\n' ' '; echo
echo "--- hyprland config errors"
hyprctl configerrors 2>&1 | head -4
echo "===== END DIAG ====="
