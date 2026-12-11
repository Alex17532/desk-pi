#!/usr/bin/env python3
import gi, cairo, subprocess, os, glob, configparser, signal, shlex, stat, sys, time
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("Pango", "1.0")
from gi.repository import Gtk, Gdk, GLib, GtkLayerShell, GdkPixbuf, Pango

try:
    os.nice(3)
except OSError:
    pass

RUN_DIR = os.environ.get("XDG_RUNTIME_DIR", "/run/user/1000")
UI_FIFO = os.path.join(RUN_DIR, "ui_cmd")
APP_DIRS = (os.path.expanduser("~/.local/share/applications"), "/usr/share/applications")
TERMINAL = "foot"
COLS = 6
FONT = '"Inter", "Noto Sans", "DejaVu Sans", "Cantarell", "JetBrainsMono Nerd Font", sans-serif'

CSS = """
* { font-family: @FONT@; }
window.overlay { background-color: transparent; }
.heading { color: #e8edf5; font-size: 26px; font-weight: 300; }
.p-title { color: rgba(232, 237, 245, 0.5); font-size: 11px; font-weight: 700; }
.close-btn { background-image: none; background-color: rgba(232, 237, 245, 0.08); border: none; border-radius: 999px; padding: 10px 26px; color: rgba(232, 237, 245, 0.85); font-size: 13px; font-weight: 600; box-shadow: none; text-shadow: none; min-height: 0; }
.close-btn:active { background-color: rgba(138, 180, 248, 0.30); }
.app-btn { background-image: none; background-color: transparent; border: none; border-radius: 20px; padding: 10px 6px; color: rgba(232, 237, 245, 0.9); font-size: 12px; font-weight: 600; box-shadow: none; text-shadow: none; }
.app-btn:active { background-color: rgba(232, 237, 245, 0.10); }
.p-card { background-color: rgba(12, 16, 30, 0.74); border: 1px solid rgba(232, 237, 245, 0.08); border-radius: 30px; padding: 26px 28px; }
.p-btn { background-image: none; background-color: rgba(232, 237, 245, 0.06); border: none; border-radius: 22px; padding: 0; color: rgba(232, 237, 245, 0.9); font-size: 13px; font-weight: 600; box-shadow: none; text-shadow: none; }
.p-btn:active { background-color: rgba(138, 180, 248, 0.30); }
.p-danger:active { background-color: rgba(230, 126, 128, 0.35); }
.p-icon { font-family: "JetBrainsMono Nerd Font", sans-serif; font-size: 26px; color: rgba(232, 237, 245, 0.9); }
.p-icon-danger { font-family: "JetBrainsMono Nerd Font", sans-serif; font-size: 26px; color: #e67e80; }
""".replace("@FONT@", FONT)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


def apps_signature():
    sig = []
    for d in APP_DIRS:
        try:
            sig.append(os.stat(d).st_mtime_ns)
        except OSError:
            sig.append(0)
    return tuple(sig)


def load_apps():
    apps, seen = [], set()
    for d in APP_DIRS:
        for path in sorted(glob.glob(os.path.join(d, "*.desktop"))):
            cp = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                cp.read(path, encoding="utf-8")
                if "Desktop Entry" not in cp:
                    continue
                ent = cp["Desktop Entry"]
                if ent.get("NoDisplay", "").lower() == "true" or ent.get("Hidden", "").lower() == "true":
                    continue
                name = ent.get("Name", "").strip()
                exec_cmd = ent.get("Exec", "").strip()
                icon = ent.get("Icon", "application-x-executable").strip()
                if not name or not exec_cmd or name in seen:
                    continue
                try:
                    parts = shlex.split(exec_cmd)
                except ValueError:
                    parts = exec_cmd.split()
                parts = [p for p in parts if not (p.startswith("%") and len(p) == 2)]
                if not parts:
                    continue
                if ent.get("Terminal", "").lower() == "true":
                    parts = [TERMINAL, "-e"] + parts
                seen.add(name)
                apps.append((name, icon, shlex.join(parts)))
            except Exception as e:
                log("desktop entry", path, e)
    apps.sort(key=lambda a: a[0].lower())
    return apps


def make_icon(icon):
    try:
        if os.path.isabs(icon) and os.path.exists(icon):
            return Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(icon, 44, 44))
    except Exception:
        pass
    img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DIALOG)
    img.set_pixel_size(44)
    return img


def add_cls(widget, *names):
    for n in names:
        widget.get_style_context().add_class(n)
    return widget


def paint_bg(widget, cr):
    cr.set_source_rgba(0.05, 0.08, 0.07, 0.68)
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.paint()
    cr.set_operator(cairo.OPERATOR_OVER)
    return False


class OverlayManager:
    def __init__(self):
        screen = Gdk.Screen.get_default()
        try:
            Gtk.Settings.get_default().set_property("gtk-enable-animations", False)
        except Exception:
            pass
        provider = Gtk.CssProvider()
        provider.connect("parsing-error", lambda p, sec, err: log("css:", err.message))
        try:
            provider.load_from_data(CSS.encode())
        except Exception as e:
            log("css load failed:", e)
        Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.visual = screen.get_rgba_visual()
        self.apps_sig = apps_signature()
        self.apps_win = self._build_apps()
        self.power_win = self._build_power()

    def _make_layer_win(self, title):
        w = Gtk.Window(title=title)
        add_cls(w, "overlay")
        w.set_decorated(False)
        w.set_app_paintable(True)
        if self.visual:
            w.set_visual(self.visual)
        GtkLayerShell.init_for_window(w)
        GtkLayerShell.set_layer(w, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_keyboard_mode(w, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_namespace(w, "ui-overlays")
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM, GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(w, edge, True)
        w.connect("draw", paint_bg)
        return w

    def _launch(self, win, cmd):
        win.hide()
        try:
            subprocess.Popen(cmd, shell=True, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            log("launch", cmd, e)

    def _build_apps(self):
        w = self._make_layer_win("AppDrawer")
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        outer.set_margin_top(40)
        outer.set_margin_bottom(24)
        outer.set_margin_start(44)
        outer.set_margin_end(44)
        w.add(outer)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        hdr = add_cls(Gtk.Label(label="Apps", xalign=0), "heading")
        close = add_cls(Gtk.Button(label="Close"), "close-btn")
        close.set_can_focus(False)
        close.connect("clicked", lambda *_: w.hide())
        top.pack_start(hdr, True, True, 0)
        top.pack_end(close, False, False, 0)
        outer.pack_start(top, False, False, 0)
        grid = Gtk.Grid(column_spacing=14, row_spacing=10)
        grid.set_halign(Gtk.Align.CENTER)
        for idx, (name, icon, cmd) in enumerate(load_apps()):
            btn = add_cls(Gtk.Button(), "app-btn")
            btn.set_can_focus(False)
            btn.set_size_request(140, 104)
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            vb.set_valign(Gtk.Align.CENTER)
            lbl = Gtk.Label(label=name)
            lbl.set_max_width_chars(14)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            vb.pack_start(make_icon(icon), False, False, 0)
            vb.pack_start(lbl, False, False, 0)
            btn.add(vb)
            btn.connect("clicked", lambda _, c=cmd: self._launch(w, c))
            grid.attach(btn, idx % COLS, idx // COLS, 1, 1)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_kinetic_scrolling(True)
        sw.add(grid)
        outer.pack_start(sw, True, True, 0)
        return w

    def _build_power(self):
        w = self._make_layer_win("PowerMenu")
        card = add_cls(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18), "p-card")
        card.set_halign(Gtk.Align.CENTER)
        card.set_valign(Gtk.Align.CENTER)
        self.power_card = card
        w.add(card)
        card.pack_start(add_cls(Gtk.Label(label="POWER"), "p-title"), False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        items = (("\uf08b", "Log out", "logout", False), ("\uf021", "Reboot", "reboot", False), ("\uf011", "Shut down", "poweroff", True), ("\uf00d", "Cancel", "cancel", False))
        for glyph, label, act, danger in items:
            btn = add_cls(Gtk.Button(), "p-btn")
            btn.set_can_focus(False)
            btn.set_size_request(124, 112)
            if danger:
                add_cls(btn, "p-danger")
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            vb.set_valign(Gtk.Align.CENTER)
            vb.pack_start(add_cls(Gtk.Label(label=glyph), "p-icon-danger" if danger else "p-icon"), False, False, 0)
            vb.pack_start(Gtk.Label(label=label), False, False, 0)
            btn.add(vb)
            btn.connect("clicked", self.on_power, act)
            row.pack_start(btn, False, False, 0)
        card.pack_start(row, False, False, 0)
        w.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        w.connect("button-press-event", self.on_power_bg)
        return w

    def on_power_bg(self, win, ev):
        a = self.power_card.get_allocation()
        if not (a.x <= ev.x <= a.x + a.width and a.y <= ev.y <= a.y + a.height):
            win.hide()
        return False

    def on_power(self, _, act):
        self.power_win.hide()
        if act == "logout":
            subprocess.Popen("export HYPRLAND_INSTANCE_SIGNATURE=${HYPRLAND_INSTANCE_SIGNATURE:-$(ls -t /run/user/1000/hypr/ | head -n 1)}; hyprctl dispatch 'hl.dsp.exit()'", shell=True)
        elif act == "reboot":
            subprocess.Popen(["sudo", "systemctl", "reboot"])
        elif act == "poweroff":
            subprocess.Popen(["sudo", "systemctl", "poweroff"])

    def toggle_apps(self):
        self.power_win.hide()
        if self.apps_win.get_visible():
            self.apps_win.hide()
            return
        sig = apps_signature()
        if sig != self.apps_sig:
            old = self.apps_win
            self.apps_win = self._build_apps()
            self.apps_sig = sig
            old.destroy()
        self.apps_win.show_all()

    def toggle_power(self):
        self.apps_win.hide()
        if self.power_win.get_visible():
            self.power_win.hide()
        else:
            self.power_win.show_all()

    def dispatch(self, cmd):
        if cmd == "apps":
            self.toggle_apps()
        elif cmd == "power":
            self.toggle_power()
        else:
            log("unknown command", repr(cmd))


def setup_fifo(mgr):
    try:
        if os.path.exists(UI_FIFO) and not stat.S_ISFIFO(os.stat(UI_FIFO).st_mode):
            os.remove(UI_FIFO)
        if not os.path.exists(UI_FIFO):
            os.mkfifo(UI_FIFO, 0o600)
        fd = os.open(UI_FIFO, os.O_RDWR | os.O_NONBLOCK)
    except OSError as e:
        log("cannot set up fifo:", e)
        sys.exit(1)

    def on_ready(source, cond):
        try:
            chunk = os.read(source, 4096)
        except OSError:
            return True
        for line in chunk.decode(errors="replace").split():
            try:
                mgr.dispatch(line.strip())
            except Exception as e:
                log("dispatch error:", e)
        return True

    GLib.io_add_watch(fd, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, on_ready)
    return fd


mgr = OverlayManager()
_fd = setup_fifo(mgr)
try:
    from gi.repository import GLibUnix
    GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit)
except Exception:
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit)
Gtk.main()
