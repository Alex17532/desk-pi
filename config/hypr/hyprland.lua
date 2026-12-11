hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })
hl.env("XCURSOR_SIZE", "20")
hl.env("LANG", "en_GB.UTF-8")
hl.env("GSK_RENDERER", "cairo")
hl.env("MESA_GL_VERSION_OVERRIDE", "3.3")
hl.env("MESA_GLSL_VERSION_OVERRIDE", "330")
hl.config({
    general = { gaps_in = 5, gaps_out = 10, border_size = 2, col = { active_border = { colors = { "rgba(138, 180, 248, 0.9)", "rgba(110, 140, 230, 0.9)" }, angle = 45 }, inactive_border = "rgba(30, 40, 66, 0.5)" }, layout = "dwindle" }, dwindle = { precise_mouse_move = true },
    decoration = { rounding = 16, rounding_power = 2.5, active_opacity = 0.96, inactive_opacity = 0.90, shadow = { enabled = false, range = 14, render_power = 3, color = 0x66000000 }, blur = { enabled = true, size = 6, passes = 1, vibrancy = 0.2 } },
    animations = { enabled = true },
    input = { kb_layout = "gb", touchdevice = { enabled = true } },
    gestures = { workspace_swipe_touch = true, workspace_swipe_distance = 220, workspace_swipe_cancel_ratio = 0.25 },
    cursor = { no_hardware_cursors = 1, inactive_timeout = 3 },
    misc = { disable_hyprland_logo = true, background_color = 0x0a0e1a },
})
hl.curve("fluid", { type = "bezier", points = { { 0.16, 1 }, { 0.3, 1 } } })
hl.animation({ leaf = "global", enabled = true, speed = 3.5, bezier = "fluid" })
hl.animation({ leaf = "windows", enabled = true, speed = 3.2, bezier = "fluid", style = "popin 85%" })
hl.animation({ leaf = "layers", enabled = true, speed = 2.8, bezier = "fluid", style = "fade" })
hl.animation({ leaf = "workspaces", enabled = true, speed = 3.0, bezier = "fluid", style = "slidefade 20%" })
hl.layer_rule({ name = "blur-waybar", match = { namespace = "waybar" }, blur = true, ignore_alpha = 0.1 })
hl.layer_rule({ name = "blur-drawer", match = { namespace = "nwg-drawer" }, blur = true, ignore_alpha = 0.1 })
hl.layer_rule({ name = "blur-nwgbar", match = { namespace = "nwg-bar" }, blur = true, ignore_alpha = 0.1 })
hl.layer_rule({ name = "blur-overlays", match = { namespace = "ui-overlays" }, blur = true, ignore_alpha = 0.05 })
hl.layer_rule({ name = "blur-widgets", match = { namespace = "home-widgets" }, blur = true, ignore_alpha = 0.08 })
hl.on("hyprland.start", function() hl.exec_cmd("/home/alarm/.local/bin/keepalive.sh waybar & swaybg -i /home/alarm/.local/share/wallpapers/qat.png -m fill & squeekboard & /home/alarm/.local/bin/keepalive.sh /home/alarm/.local/bin/ui-overlays.py & /home/alarm/.local/bin/keepalive.sh /home/alarm/.local/bin/home-widgets.py") end)
hl.bind("SUPER + Return", hl.dsp.exec_cmd("foot"))
hl.bind("SUPER + Q", hl.dsp.exec_cmd("foot"))
hl.bind("SUPER + A", hl.dsp.exec_cmd("nwg-drawer -nocats -closebtn right -c 5 -is 56 -mb 0 -mt 0 -ml 0 -mr 0 -ovl"))
hl.bind("SUPER + C", hl.dsp.window.close())
hl.bind("SUPER + F", hl.dsp.window.fullscreen(0))
hl.bind("SUPER + M", hl.dsp.exit())

