#!/bin/bash
# Link this repo into place on the Pi (safe to re-run). Existing real files are moved aside to *.pre-desk-pi.
set -e
R="$(cd "$(dirname "$0")" && pwd)"
link() {  # link <repo path> <live path>
  mkdir -p "$(dirname "$2")"
  if [ -e "$2" ] && [ ! -L "$2" ]; then mv "$2" "$2.pre-desk-pi"; fi
  ln -sfn "$R/$1" "$2"
}
for f in "$R"/bin/*; do chmod +x "$f"; link "bin/$(basename "$f")" "$HOME/.local/bin/$(basename "$f")"; done
link config/hypr/hyprland.lua           "$HOME/.config/hypr/hyprland.lua"
link config/waybar/config.jsonc         "$HOME/.config/waybar/config.jsonc"
link config/waybar/style.css            "$HOME/.config/waybar/style.css"
# personal config is never in the repo: start from the examples, then edit them
mkdir -p "$HOME/.config/home-widgets"
for f in timetable settings; do
  [ -e "$HOME/.config/home-widgets/$f.json" ] || cp "$R/config/home-widgets/$f.example.json" "$HOME/.config/home-widgets/$f.json"
done
link wallpaper/qat.png                  "$HOME/.local/share/wallpapers/qat.png"
echo "Linked. /boot/config.txt is NOT touched; see config/boot-config.txt (copy it by hand with sudo if needed)."
echo "Edit ~/.config/home-widgets/timetable.json and settings.json, then restart the UI with: bash ~/.local/bin/restart-ui.sh"
