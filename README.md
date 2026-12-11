# desk-pi

Always-on desk dashboard for a Raspberry Pi 4 with a 1024x600 touchscreen.
It runs on Arch Linux ARM with Hyprland (Lua config), Waybar, and Python GTK3 layer-shell widgets.

It shows a clock, a school timetable with notebook icons, current weather with a rain-chance graph and an hourly strip,
and a 7-day forecast. The weather comes from Open-Meteo. The ☾ button in the bar puts the screen to sleep; tap it to wake.

## Layout
| Path | What it is |
|---|---|
| `bin/home-widgets.py` | The dashboard |
| `bin/ui-overlays.py` | App grid and power menu (opened from the bar) |
| `bin/night-mode.sh`, `bin/night-clock.py` | Sleep / wake |
| `bin/restart-ui.sh`, `bin/keepalive.sh`, `bin/ui-diag.sh`, `bin/close-win.sh` | Helpers |
| `config/hypr/hyprland.lua` | Hyprland config (autostarts everything) |
| `config/waybar/` | Top bar |
| `config/home-widgets/*.example.json` | Example timetable (keyed 0–4 for Mon–Fri) and settings (place, coordinates, per-day extras). The real ones live only in `~/.config/home-widgets/` |
| `config/boot-config.txt` | Copy of `/boot/config.txt` (for reference only; not linked) |
| `wallpaper/qat.png` | Wallpaper |

## Setup
```bash
git clone <this repo> ~/desk-pi && ~/desk-pi/install.sh && bash ~/.local/bin/restart-ui.sh
```
The live files in `~/.local/bin` and `~/.config` are symlinks into this repo, so edits on the Pi show up in `git status` straight away.
