#!/usr/bin/env python3
import os, subprocess, time, gi
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gtk, Gdk, GLib, GtkLayerShell

class NightFadeScreen(Gtk.Window):
    def __init__(self):
        super().__init__()
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_namespace(self, "night-clock")
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM, GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self, edge, True)
        GtkLayerShell.set_exclusive_zone(self, -1)

        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)

        self.bg_alpha = 0.0
        self.txt_alpha = 0.0
        self.phase = "sleep_in"
        self.t0 = time.monotonic()

        self.area = Gtk.DrawingArea()
        self.area.connect("draw", self.on_draw)
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.TOUCH_MASK)
        self.area.connect("button-press-event", self.on_wake)
        self.area.connect("touch-event", self.on_wake)
        self.add(self.area)
        self.show_all()
        self._ticking = True
        GLib.timeout_add(16, self.tick)

    def hypr_dpms(self, state):
        env = os.environ.copy()
        rt = f"/run/user/{os.getuid()}"
        env["XDG_RUNTIME_DIR"] = rt
        try:
            sigs = sorted(os.listdir(f"{rt}/hypr"), key=lambda d: os.path.getmtime(f"{rt}/hypr/{d}"))
            if sigs:
                env["HYPRLAND_INSTANCE_SIGNATURE"] = sigs[-1]
            subprocess.Popen(["hyprctl", "dispatch", f'hl.dsp.dpms("{state}")'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def on_wake(self, *_):
        if self.phase not in ("sleep_in", "asleep"):
            return True
        self.phase = "waking"
        self.t0 = time.monotonic()
        self.bg_alpha = 1.0
        self.txt_alpha = 0.0
        self.hypr_dpms("on")
        if not self._ticking:
            self._ticking = True
            GLib.timeout_add(16, self.tick)
        subprocess.Popen(["bash", os.path.expanduser("~/.local/bin/restart-ui.sh")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True

    def tick(self):
        dt = time.monotonic() - self.t0
        if self.phase == "sleep_in":
            p = min(1.0, dt / 0.85)
            self.bg_alpha = p * p * (3.0 - 2.0 * p)
            self.area.queue_draw()
            if p >= 1.0:
                self.phase = "asleep"
                self.hypr_dpms("off")
                self._ticking = False
                return False  # stop the 60fps timer while the screen is off
        elif self.phase == "waking":
            # 0.0-1.2s: fade in "Welcome back"; 1.2-3.5s: hold opaque while all widgets finish loading; 3.5-6.5s: blur & dissolve out
            if dt < 1.2:
                p = dt / 1.2
                self.txt_alpha = p * p * (3.0 - 2.0 * p)
                self.bg_alpha = 1.0
            elif dt < 3.5:
                self.txt_alpha = 1.0
                self.bg_alpha = 1.0
            else:
                p = min(1.0, (dt - 3.5) / 3.0)
                ease = 1.0 - (p * p * (3.0 - 2.0 * p))
                self.bg_alpha = ease
                self.txt_alpha = max(0.0, 1.0 - min(1.0, (dt - 3.5) / 1.6))
            self.area.queue_draw()
            if dt >= 6.5:
                self._ticking = False
                Gtk.main_quit()
                return False
        return True

    def on_draw(self, widget, cr):
        w, h = widget.get_allocated_width(), widget.get_allocated_height()
        cr.set_operator(1)  # SOURCE
        cr.set_source_rgba(0.02, 0.025, 0.045, self.bg_alpha)
        cr.paint()
        if self.txt_alpha > 0.01:
            cr.set_operator(2)  # OVER
            cr.select_font_face("Sans", 0, 1)
            cr.set_font_size(40)
            txt = "Welcome back"
            ext = cr.text_extents(txt)
            cr.set_source_rgba(0.910, 0.929, 0.961, self.txt_alpha * 0.96)
            cr.move_to((w - ext.width) / 2.0 - ext.x_bearing, (h + ext.height) / 2.0 - 4)
            cr.show_text(txt)

if __name__ == "__main__":
    NightFadeScreen()
    Gtk.main()

