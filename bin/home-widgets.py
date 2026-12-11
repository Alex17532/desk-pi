#!/usr/bin/env python3
import gi, subprocess, threading, time, json, cairo, math, datetime, os, sys, signal
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, GLib, GtkLayerShell, Pango, PangoCairo

try:
    os.nice(5)  # keep the compositor and audio ahead of the dashboard
except OSError:
    pass


CFG = "/home/alarm/.config/home-widgets"
TIMETABLE_PATH = CFG + "/timetable.json"
SETTINGS_PATH = CFG + "/settings.json"  # local only: place, coordinates, per-day extras (see config/home-widgets/*.example.json)
FONT = '"Inter", "Noto Sans", "DejaVu Sans", "Cantarell", "JetBrainsMono Nerd Font", sans-serif'

CSS = """
* { font-family: @FONT@; }
window { background-color: transparent; }
label { text-shadow: 0 1px 3px rgba(0, 0, 0, 0.55); }
.card { background-color: rgba(10, 14, 28, 0.14); border: 1px solid rgba(232, 237, 245, 0.06); border-radius: 22px; padding: 10px 16px; }
.accent-cap { color: rgba(138, 180, 248, 0.95); font-size: 11px; font-weight: 700; }
.clock { color: #e8edf5; font-size: 64px; font-weight: 500; }
.dim { color: rgba(232, 237, 245, 0.62); font-size: 13px; }
.day { color: #e8edf5; font-size: 20px; font-weight: 300; }
.lrow { padding: 3px 10px; border-radius: 12px; }
.lrow-now { background-color: rgba(138, 180, 248, 0.13); }
.l-time { color: rgba(232, 237, 245, 0.52); font-size: 12px; }
.lrow-now .l-time { color: #8ab4f8; }
.l-subj { color: rgba(232, 237, 245, 0.94); font-size: 14px; font-weight: 600; }
.l-room { color: rgba(232, 237, 245, 0.52); font-size: 12px; }
""".replace("@FONT@", FONT)



def log(*a):
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


DEFAULT_SETTINGS = {"place": "London", "latitude": 51.5072, "longitude": -0.1276, "timezone": "Europe/London", "extras": {}}


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except Exception as e:
        log("load_json", path, e)
        return default














def rrect(cr, x, y, w, h, r):
    r = min(r, w / 2.0, h / 2.0)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def spaced(label, px=1.6):
    try:
        al = Pango.AttrList()
        al.insert(Pango.attr_letter_spacing_new(int(px * Pango.SCALE)))
        label.set_attributes(al)
    except Exception:
        pass
    return label


def cls(widget, *names):
    for n in names:
        widget.get_style_context().add_class(n)
    return widget


FONT_FAMILY = "Inter, Noto Sans, DejaVu Sans, Cantarell, JetBrainsMono Nerd Font Propo, sans-serif"
_FONT_CACHE = {}
TEXT_SHADOW = 0.45  # alpha of the soft shadow under Cairo text (0 = off)
_PANGO_WEIGHTS = {"light": Pango.Weight.LIGHT, "regular": Pango.Weight.NORMAL, "semibold": Pango.Weight.SEMIBOLD, "bold": Pango.Weight.BOLD}


def _font(px, weight):
    key = (px, weight)
    fd = _FONT_CACHE.get(key)
    if fd is None:
        fd = Pango.FontDescription()
        fd.set_family(FONT_FAMILY)
        fd.set_weight(_PANGO_WEIGHTS.get(weight, Pango.Weight.NORMAL))
        fd.set_absolute_size(px * Pango.SCALE)
        _FONT_CACHE[key] = fd
    return fd


def ptext(cr, text, x, y, px, weight="regular", rgba=(1, 1, 1, 1), anchor="l", spacing=0.0):
    """Draw text with its BASELINE at y. anchor: l / c / r. Returns the text width."""
    layout = PangoCairo.create_layout(cr)
    layout.set_font_description(_font(px, weight))
    layout.set_text(text, -1)
    if spacing:
        al = Pango.AttrList()
        al.insert(Pango.attr_letter_spacing_new(int(spacing * Pango.SCALE)))
        layout.set_attributes(al)
    w, _h = layout.get_pixel_size()
    base = layout.get_baseline() / float(Pango.SCALE)
    if anchor == "c":
        x -= w / 2.0
    elif anchor == "r":
        x -= w
    a = rgba[3] if len(rgba) > 3 else 1.0
    if TEXT_SHADOW > 0:
        # soft 1px drop shadow keeps text legible on the lighter, more transparent cards
        cr.move_to(x, y - base + 1.0)
        cr.set_source_rgba(0, 0, 0, TEXT_SHADOW * a)
        PangoCairo.show_layout(cr, layout)
    cr.move_to(x, y - base)
    cr.set_source_rgba(*rgba)
    PangoCairo.show_layout(cr, layout)
    cr.new_path()
    return w


# ---------------------------------------------------------------- premium weather card
# Needs globals: math, cairo, rrect(), ptext(cr, text, x, baseline_y, px, weight, rgba, anchor, spacing)
W_LIGHT, W_REG, W_SEMI, W_BOLD = "light", "regular", "semibold", "bold"

WMO_LABELS = {
    0: "Clear", 1: "Mostly Clear", 2: "Partly Cloudy", 3: "Cloudy", 45: "Fog", 48: "Rime Fog",
    51: "Light Drizzle", 53: "Drizzle", 55: "Heavy Drizzle", 56: "Freezing Drizzle", 57: "Freezing Drizzle",
    61: "Light Rain", 63: "Rain", 65: "Heavy Rain", 66: "Freezing Rain", 67: "Freezing Rain",
    71: "Light Snow", 73: "Snow", 75: "Heavy Snow", 77: "Snow Grains",
    80: "Light Showers", 81: "Showers", 82: "Heavy Showers", 85: "Snow Showers", 86: "Heavy Snow Showers",
    95: "Thunderstorm", 96: "Thunderstorm", 99: "Thunderstorm",
}


def wmo_label(code):
    try:
        return WMO_LABELS.get(int(code), "Cloudy")
    except (TypeError, ValueError):
        return "Cloudy"


def wmo_to_sym(code, is_day=1):
    c = int(code)
    sfx = "_day" if is_day else "_night"
    if c in (0, 1):
        return "clearsky" + sfx
    if c == 2:
        return "partlycloudy" + sfx
    if c == 3:
        return "cloudy"
    if c in (45, 48):
        return "fog"
    if c in (95, 96, 99):
        return "thunder"
    if c in (71, 73, 75, 77, 85, 86):
        return "snow"
    if c in (56, 57, 66, 67):
        return "sleet"
    return "rain"


def _cloud_path(cr, cx, cy, s):
    cr.new_path()
    for ox, oy, rr in ((-0.55, 0.10, 0.36), (-0.02, -0.16, 0.52), (0.52, 0.06, 0.40)):
        cr.new_sub_path()
        cr.arc(cx + ox * s, cy + oy * s, rr * s, 0, 2 * math.pi)
    rrect(cr, cx - 0.88 * s, cy + 0.02 * s, 1.80 * s, 0.50 * s, 0.25 * s)


def draw_cloud(cr, cx, cy, s, dark=False):
    _cloud_path(cr, cx, cy, s)
    g = cairo.LinearGradient(0, cy - 0.7 * s, 0, cy + 0.55 * s)
    if dark:
        g.add_color_stop_rgba(0, 0.82, 0.86, 0.91, 0.98)
        g.add_color_stop_rgba(1, 0.58, 0.64, 0.72, 0.98)
    else:
        g.add_color_stop_rgba(0, 1.0, 1.0, 1.0, 0.98)
        g.add_color_stop_rgba(1, 0.80, 0.85, 0.90, 0.98)
    cr.set_source(g)
    cr.fill()


def draw_sun(cr, cx, cy, rad):
    cr.new_path()
    glow = cairo.RadialGradient(cx, cy, rad * 0.6, cx, cy, rad * 1.9)
    glow.add_color_stop_rgba(0, 1.0, 0.82, 0.30, 0.34)
    glow.add_color_stop_rgba(1, 1.0, 0.82, 0.30, 0.0)
    cr.arc(cx, cy, rad * 1.9, 0, 2 * math.pi)
    cr.set_source(glow)
    cr.fill()
    g = cairo.RadialGradient(cx - rad * 0.3, cy - rad * 0.3, rad * 0.1, cx, cy, rad)
    g.add_color_stop_rgba(0, 1.0, 0.92, 0.52, 1.0)
    g.add_color_stop_rgba(1, 0.99, 0.70, 0.16, 1.0)
    cr.arc(cx, cy, rad, 0, 2 * math.pi)
    cr.set_source(g)
    cr.fill()


def draw_moon(cr, cx, cy, rad):
    cr.save()
    cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    cr.rectangle(cx - 3 * rad, cy - 3 * rad, 6 * rad, 6 * rad)
    cr.new_sub_path()
    cr.arc(cx + rad * 0.52, cy - rad * 0.30, rad * 0.88, 0, 2 * math.pi)
    cr.clip()
    g = cairo.LinearGradient(cx - rad, cy - rad, cx + rad, cy + rad)
    g.add_color_stop_rgba(0, 1.0, 0.98, 0.88, 1.0)
    g.add_color_stop_rgba(1, 0.84, 0.85, 0.80, 1.0)
    cr.arc(cx, cy, rad, 0, 2 * math.pi)
    cr.set_source(g)
    cr.fill()
    cr.restore()


def _drops(cr, cx, cy, s, snow=False):
    xs = (-0.45, -0.02, 0.41)
    if snow:
        cr.set_source_rgba(0.96, 0.98, 1.0, 0.98)
        for dx in xs:
            cr.arc(cx + dx * s, cy + 0.82 * s, 0.085 * s, 0, 2 * math.pi)
            cr.fill()
        return
    cr.set_source_rgba(0.42, 0.80, 0.98, 0.98)
    cr.set_line_width(max(1.5, s * 0.12))
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for dx in xs:
        cr.move_to(cx + dx * s, cy + 0.64 * s)
        cr.line_to(cx + (dx - 0.12) * s, cy + 0.98 * s)
        cr.stroke()


def draw_wx_icon(cr, cx, cy, r, sym):
    night = "night" in sym
    cr.new_path()
    cr.save()
    if "thunder" in sym:
        s = r * 0.95
        draw_cloud(cr, cx, cy - r * 0.26, s, dark=True)
        cr.set_source_rgba(1.0, 0.85, 0.25, 1.0)
        cr.move_to(cx + 0.10 * s, cy + 0.20 * s)
        cr.line_to(cx - 0.22 * s, cy + 0.66 * s)
        cr.line_to(cx - 0.01 * s, cy + 0.66 * s)
        cr.line_to(cx - 0.14 * s, cy + 1.00 * s)
        cr.line_to(cx + 0.30 * s, cy + 0.50 * s)
        cr.line_to(cx + 0.08 * s, cy + 0.50 * s)
        cr.close_path()
        cr.fill()
    elif "snow" in sym:
        draw_cloud(cr, cx, cy - r * 0.24, r * 0.95, dark=True)
        _drops(cr, cx, cy - r * 0.24, r * 0.95, snow=True)
    elif "rain" in sym or "sleet" in sym:
        draw_cloud(cr, cx, cy - r * 0.24, r * 0.95, dark=True)
        _drops(cr, cx, cy - r * 0.24, r * 0.95)
    elif "fog" in sym:
        draw_cloud(cr, cx, cy - r * 0.26, r * 0.95)
        cr.set_source_rgba(0.90, 0.93, 0.96, 0.85)
        cr.set_line_width(max(1.5, r * 0.12))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for dy, hw in ((0.60, 0.62), (0.88, 0.46)):
            cr.move_to(cx - hw * r, cy + (dy - 0.20) * r)
            cr.line_to(cx + hw * r, cy + (dy - 0.20) * r)
            cr.stroke()
    elif "partlycloudy" in sym:
        if night:
            draw_moon(cr, cx - r * 0.34, cy - r * 0.30, r * 0.52)
        else:
            draw_sun(cr, cx - r * 0.34, cy - r * 0.30, r * 0.50)
        draw_cloud(cr, cx + r * 0.10, cy + r * 0.16, r * 0.80)
    elif "cloud" in sym:
        draw_cloud(cr, cx, cy, r * 1.0)
    elif night:
        draw_moon(cr, cx, cy, r * 0.70)
    else:
        draw_sun(cr, cx, cy, r * 0.62)
    cr.restore()


def _sun_arrow(cr, x, y, up, col):
    cr.save()
    cr.set_source_rgba(col[0], col[1], col[2], 0.95)
    cr.set_line_width(1.6)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.move_to(x + 3.5, y - 8)
    cr.line_to(x + 3.5, y - 1)
    if up:
        cr.move_to(x + 0.8, y - 5.2)
        cr.line_to(x + 3.5, y - 8)
        cr.line_to(x + 6.2, y - 5.2)
    else:
        cr.move_to(x + 0.8, y - 3.8)
        cr.line_to(x + 3.5, y - 1)
        cr.line_to(x + 6.2, y - 3.8)
    cr.stroke()
    cr.restore()


def draw_weather_card(cr, W, H, wf):
    """Right card: current conditions + rain-chance graph on top, 2-hourly strip below. No boxes, just hairlines."""
    cream, accent, sky, gold = (0.910, 0.929, 0.961), (0.541, 0.706, 0.973), (0.42, 0.80, 0.98), (0.96, 0.80, 0.36)
    P = 6.0
    split = max(132.0, min(160.0, H * 0.56))
    hz = H - split
    vx = W * 0.50
    days = wf.get("days") or []
    hi0, lo0 = (days[0][2], days[0][3]) if days else ("--", "--")
    slots = wf.get("hourly") or []

    # ---- left block: place, temperature + icon, condition, H/L, details, sun times
    top = max(14.0, split * 0.11)
    ptext(cr, str(SETTINGS["place"]).upper(), P, top, 10.5, W_SEMI, cream + (0.55,), "l", 1.3)
    t_base = split * 0.55
    tw = ptext(cr, "%s°" % wf.get("temp", "--"), P - 3, t_base, 62, W_LIGHT, cream + (0.98,))
    icx = P + tw + 34
    draw_wx_icon(cr, icx, t_base - 22, 22, wf.get("sym", "cloudy"))
    ptext(cr, wf.get("cond", "Updating..."), icx + 34, t_base - 26, 15, W_SEMI, cream + (0.96,))
    ptext(cr, "H %s°   L %s°" % (hi0, lo0), icx + 34, t_base - 7, 13, W_REG, cream + (0.66,))
    det = []
    if wf.get("feels") not in (None, "--"):
        det.append("Feels %s°" % wf["feels"])
    if wf.get("wind") not in (None, "--"):
        det.append("%s mph" % wf["wind"])
    if wf.get("humid") not in (None, "--"):
        det.append("%s%% humidity" % wf["humid"])
    ptext(cr, "  ·  ".join(det), P, split * 0.76, 13, W_REG, cream + (0.74,))
    base = split * 0.93
    w1 = ptext(cr, wf.get("sunrise", "--:--"), P + 11, base, 12.5, W_SEMI, cream + (0.86,))
    _sun_arrow(cr, P, base, True, gold)
    x2 = P + 11 + w1 + 16
    _sun_arrow(cr, x2, base, False, accent)
    ptext(cr, wf.get("sunset", "--:--"), x2 + 11, base, 12.5, W_SEMI, cream + (0.86,))
    if wf.get("uv"):
        ptext(cr, "UV %s" % wf["uv"], vx - 18, base, 12.5, W_SEMI, cream + (0.66,), "r")

    # ---- right block: chance of rain over the next hours
    gx0, gx1 = vx + 14, W - P
    ptext(cr, "CHANCE OF RAIN", gx0, top, 10.5, W_SEMI, accent + (0.95,), "l", 1.3)
    if wf.get("rain24"):
        ptext(cr, "%s mm today" % wf["rain24"], gx1, top, 11.5, W_SEMI, sky + (0.95,), "r")
    pts = [(s[0], s[2]) for s in slots] or [("Now", 0)] * 2
    gy_top, gy_bot = split * 0.30, split * 0.80
    gh = gy_bot - gy_top
    n = len(pts)
    step = (gx1 - gx0 - 12) / float(max(1, n - 1))
    coords = [(gx0 + 6 + i * step, gy_bot - (max(0.0, min(100.0, float(pop))) / 100.0) * gh, lbl, pop) for i, (lbl, pop) in enumerate(pts)]
    peak = max(c[3] for c in coords)
    if peak < 10:
        peak = 0  # a few % is noise; show the calm "no rain" state
    if peak <= 0:
        # dry: one calm line instead of an empty chart
        ptext(cr, "No rain expected", (gx0 + gx1) / 2.0, gy_top + gh * 0.50, 14, W_SEMI, cream + (0.80,), "c")
        ptext(cr, "for the next %d hours" % (2 * (n - 1) if slots else 12), (gx0 + gx1) / 2.0, gy_top + gh * 0.50 + 19, 12, W_REG, cream + (0.52,), "c")
    else:
        cr.set_source_rgba(cream[0], cream[1], cream[2], 0.12)
        cr.rectangle(gx0, gy_bot, gx1 - gx0, 1)
        cr.fill()
        def curve(first_move):
            px, py = coords[0][0], coords[0][1]
            (cr.move_to if first_move else cr.line_to)(px, py)
            for cx2, cy2, _l, _p in coords[1:]:
                mx = (px + cx2) * 0.5
                cr.curve_to(mx, py, mx, cy2, cx2, cy2)
                px, py = cx2, cy2
        cr.move_to(coords[0][0], gy_bot)
        curve(False)
        cr.line_to(coords[-1][0], gy_bot)
        cr.close_path()
        g = cairo.LinearGradient(0, gy_top, 0, gy_bot)
        g.add_color_stop_rgba(0.0, sky[0], sky[1], sky[2], 0.36)
        g.add_color_stop_rgba(1.0, sky[0], sky[1], sky[2], 0.02)
        cr.set_source(g)
        cr.fill()
        curve(True)
        cr.set_source_rgba(sky[0], sky[1], sky[2], 0.95)
        cr.set_line_width(2.2)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.stroke()
        pk = max(coords, key=lambda c: c[3])
        cr.arc(pk[0], pk[1], 3.0, 0, 2 * math.pi)
        cr.set_source_rgba(0.98, 0.99, 1.0, 0.98)
        cr.fill()
        ptext(cr, "%d%%" % pk[3], max(gx0 + 12, min(gx1 - 12, pk[0])), max(gy_top - 3, pk[1] - 8), 11, W_SEMI, sky + (0.98,), "c")
    for i, (cx2, _cy, lbl, _p) in enumerate(coords):
        if peak > 0 and (i % 2 == 0 or n <= 6):
            ptext(cr, lbl, max(gx0 + 8, min(gx1 - 8, cx2)), split * 0.95, 11, W_SEMI if i == 0 else W_REG, cream + (0.90 if i == 0 else 0.55,), "c")

    # ---- hairline, then the hourly strip (every 2 h)
    cr.set_source_rgba(cream[0], cream[1], cream[2], 0.09)
    cr.rectangle(P, split + 2, W - 2 * P, 1)
    cr.fill()
    if not slots:
        ptext(cr, "Loading forecast...", W / 2.0, split + hz * 0.55, 13, W_REG, cream + (0.5,), "c")
        return
    eff = min(hz, 118.0)
    y0 = split + (hz - eff) / 2.0
    cw = (W - 2 * P) / float(len(slots))
    for i, (htm, htmp, hpop, hsym) in enumerate(slots):
        cx = P + i * cw + cw / 2.0
        ptext(cr, htm, cx, y0 + eff * 0.27, 13, W_SEMI if i == 0 else W_REG, cream + (0.98 if i == 0 else 0.62,), "c")
        draw_wx_icon(cr, cx, y0 + eff * 0.52, 13, hsym)
        if hpop >= 20:
            ptext(cr, "%d%%" % hpop, cx, y0 + eff * 0.76, 10.5, W_SEMI, sky + (0.95,), "c")
        ptext(cr, "%s°" % htmp, cx, y0 + eff * 0.95, 16.5, W_SEMI, cream + (0.98,), "c")






class HomeWidgets(Gtk.Window):
    def __init__(self):
        super().__init__(title="HomeWidgets")
        self.set_decorated(False)
        self.set_app_paintable(True)
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.set_visual(visual)
        try:
            Gtk.Settings.get_default().set_property("gtk-enable-animations", False)
        except Exception:
            pass
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_namespace(self, "home-widgets")  # hyprland.lua blurs behind the cards via this name
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.BOTTOM)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM, GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self, edge, True)
        provider = Gtk.CssProvider()
        provider.connect("parsing-error", lambda p, sec, err: log("css:", err.message))
        try:
            provider.load_from_data(CSS.encode())
        except Exception as e:
            log("css load failed:", e)
        Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self._clock_txt, self._date_txt = "", ""
        self._cal_sig = None

        cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        cols.set_margin_top(38)
        cols.set_margin_bottom(12)
        cols.set_margin_start(16)
        cols.set_margin_end(16)
        self.add(cols)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        left.set_size_request(330, -1)
        left.pack_start(self.build_hero(), False, False, 0)
        left.pack_start(self.build_week_forecast(), True, True, 0)
        cols.pack_start(left, False, False, 0)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        right.pack_start(self.build_schedule(), False, False, 0)
        right.pack_start(self.build_weather_card(), True, True, 0)
        cols.pack_end(right, True, True, 0)

        self.show_all()
        self.update_clock()
        self.schedule_clock_tick()
        for target in (self.weather_loop, self.calendar_loop):
            threading.Thread(target=target, daemon=True).start()

    # ------------------------------------------------------------ builders
    def build_hero(self):
        card = cls(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4), "card")
        self.clock_lbl = cls(Gtk.Label(label="--:--", xalign=0.5), "clock")
        self.date_lbl = cls(Gtk.Label(label="", xalign=0.5), "dim")
        card.pack_start(self.clock_lbl, False, False, 0)
        card.pack_start(self.date_lbl, False, False, 0)
        return card




    def build_schedule(self):
        card = cls(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10), "card")
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        hl = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.c_cap = spaced(cls(Gtk.Label(label="SCHEDULE", xalign=0), "accent-cap"))
        self.c_day = cls(Gtk.Label(label="", xalign=0), "day")
        hl.pack_start(self.c_cap, False, False, 0)
        hl.pack_start(self.c_day, False, False, 0)
        self.book_subjects = []
        self.books_area = Gtk.DrawingArea()
        self.books_area.set_size_request(260, 34)
        self.books_area.set_valign(Gtk.Align.CENTER)
        self.books_area.connect("draw", self.on_draw_books)
        head.pack_start(hl, True, True, 0)
        head.pack_end(self.books_area, False, False, 0)
        card.pack_start(head, False, False, 0)
        self.rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.rows.set_valign(Gtk.Align.START)
        card.pack_start(self.rows, False, False, 0)
        return card







    def build_week_forecast(self):
        self.weather_full = getattr(self, "weather_full", {"temp": "--", "feels": "--", "humid": "--", "wind": "--", "rain24": 0, "uv": 0, "sym": "cloudy", "days": [], "hourly": []})
        card = cls(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), "card")
        self.week_area = Gtk.DrawingArea()
        self.week_area.set_size_request(-1, 260)
        self.week_area.connect("draw", self.on_draw_week)
        card.pack_start(self.week_area, True, True, 0)
        return card

    def on_draw_week(self, widget, cr):
        """Left card: 7-day forecast. Day, icon, rain chance, low, range bar, high."""
        w, h = widget.get_allocated_width(), widget.get_allocated_height()
        if w <= 0 or h <= 0:
            return
        wf = self.weather_full
        cream, accent, sky = (0.910, 0.929, 0.961), (0.541, 0.706, 0.973), (0.42, 0.80, 0.98)
        days = wf.get("days") or []
        ptext(cr, "7-DAY FORECAST", 2, 14, 10.5, W_SEMI, accent + (0.95,), "l", 1.3)
        if not days:
            ptext(cr, "Loading forecast...", w / 2.0, h / 2.0, 13, W_REG, cream + (0.55,), "c")
            return
        all_lo = min(d[3] for d in days)
        all_hi = max(d[2] for d in days)
        rng = max(1.0, float(all_hi - all_lo))
        top_y = 26.0
        row_h = (h - top_y) / float(len(days))
        bx, bx1 = 150.0, w - 38.0
        bw, bh = bx1 - bx, 5.0
        for i, d in enumerate(days):
            dlbl, dsym, hi, lo = d[0], d[1], d[2], d[3]
            dpop = d[4] if len(d) > 4 else 0
            ry = top_y + i * row_h + row_h * 0.5
            if i > 0:
                cr.set_source_rgba(cream[0], cream[1], cream[2], 0.06)
                cr.rectangle(2, top_y + i * row_h, w - 4, 1)
                cr.fill()
            ptext(cr, dlbl, 2, ry + 5, 14, W_SEMI if i == 0 else W_REG, cream + (0.98 if i == 0 else 0.84,))
            draw_wx_icon(cr, 70, ry - 1, 11.5, dsym)
            if dpop >= 20:
                ptext(cr, "%d%%" % dpop, 92, ry + 4.5, 11, W_SEMI, sky + (0.95,))
            ptext(cr, "%d°" % lo, bx - 8, ry + 5, 13.5, W_REG, cream + (0.58,), "r")
            rrect(cr, bx, ry - bh / 2.0, bw, bh, bh / 2.0)
            cr.set_source_rgba(cream[0], cream[1], cream[2], 0.10)
            cr.fill()
            x0 = bx + ((lo - all_lo) / rng) * bw
            x1 = max(x0 + 8, bx + ((hi - all_lo) / rng) * bw)
            rrect(cr, x0, ry - bh / 2.0, x1 - x0, bh, bh / 2.0)
            g = cairo.LinearGradient(bx, 0, bx1, 0)
            g.add_color_stop_rgba(0, 0.45, 0.74, 0.90, 0.95)
            g.add_color_stop_rgba(0.5, 0.80, 0.85, 0.97, 0.95)
            g.add_color_stop_rgba(1, 0.96, 0.76, 0.40, 0.95)
            cr.set_source(g)
            cr.fill()
            if i == 0 and isinstance(wf.get("temp"), int):
                cx_dot = max(x0 + 3, min(x1 - 3, bx + ((wf["temp"] - all_lo) / rng) * bw))
                cr.arc(cx_dot, ry, 4.2, 0, 2 * math.pi)
                cr.set_source_rgba(0, 0, 0, 0.35)
                cr.fill()
                cr.arc(cx_dot, ry, 3.2, 0, 2 * math.pi)
                cr.set_source_rgba(1, 1, 1, 0.98)
                cr.fill()
            ptext(cr, "%d°" % hi, w - 2, ry + 5, 14, W_SEMI, cream + (0.98,), "r")

    def build_weather_card(self):
        self.weather_full = getattr(self, "weather_full", {"temp": "--", "rain24": 0, "sunrise": "07:31", "sunset": "16:04", "sym": "cloudy", "days": [], "hourly": []})
        card = cls(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), "card")
        self.now_area = Gtk.DrawingArea()
        self.now_area.set_size_request(-1, 226)
        self.now_area.connect("draw", self.on_draw_weather_card)
        card.pack_start(self.now_area, True, True, 0)
        return card

    def on_draw_weather_card(self, widget, cr):
        W, H = widget.get_allocated_width(), widget.get_allocated_height()
        if W <= 0 or H <= 0:
            return
        try:
            draw_weather_card(cr, W, H, self.weather_full)
        except Exception as e:
            log("weather draw:", e)

    def refresh_weather(self):
        if hasattr(self, "now_area"):
            self.now_area.queue_draw()
        return False

    def schedule_clock_tick(self):
        now = datetime.datetime.now()
        ms = int((60 - now.second) * 1000 - now.microsecond / 1000.0) + 250
        GLib.timeout_add(max(500, ms), self.clock_tick)

    def clock_tick(self):
        self.update_clock()
        self.schedule_clock_tick()
        return False

    def update_clock(self):
        now = datetime.datetime.now()
        t = now.strftime("%H:%M")
        if t != self._clock_txt:
            self._clock_txt = t
            self.clock_lbl.set_text(t)
        d = now.strftime("%A %d %B").replace(" 0", " ")
        if d != self._date_txt:
            self._date_txt = d
            self.date_lbl.set_text(d)











    # ------------------------------------------------------------ art / visualiser






    # ------------------------------------------------------------ schedule
    def on_draw_books(self, widget, cr):
        w, h = widget.get_allocated_width(), widget.get_allocated_height()
        def hx(code):
            c = code.lstrip("#")
            return (int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0)
        bcolors = {
            "physics": hx("#20426B"),
            "mathematics": hx("#236FAD"),
            "biology": hx("#1F5E2B"),
            "geography": hx("#74C144"),
            "spanish": hx("#F2DF1D"),
            "english": hx("#D9322C"),
            "chemistry": hx("#D9322C"),
        }
        items = []
        for sub in list(getattr(self, "book_subjects", [])):
            key = sub.strip().lower()
            if key in bcolors:          # PE / Sports, Computer Science etc. have no book
                items.append(("book", key, 24, 32))
        day = getattr(self, "books_day", "")
        extras = SETTINGS.get("extras", {}).get(day, [])  # e.g. {"tuesday": ["sparx"], "monday": ["past_paper"]}
        if "sparx" in extras:
            items.append(("a5_orange", "", 17, 24))
        if "past_paper" in extras:
            items.append(("a5_paper", "", 22, 30))
        if not items: return
        gap = 7
        x = w - (sum(it[2] for it in items) + (len(items) - 1) * gap)
        for kind, key, bw, bh in items:
            y = max(0.0, (h - bh) / 2.0)
            cr.new_path()
            if kind == "book":
                rrect(cr, x, y, bw, bh, 3.5); cr.set_source_rgba(*bcolors[key], 0.96); cr.fill()
                cr.set_source_rgba(0, 0, 0, 0.24); cr.rectangle(x + 3.0, y, 1.8, bh); cr.fill()
                cr.set_source_rgba(0.95, 0.92, 0.83, 0.88); cr.rectangle(x + bw - 3.0, y + 2.0, 1.8, bh - 4.0); cr.fill()
                if "english" in key or "chemistry" in key:
                    cr.set_source_rgba(1, 1, 1, 0.98); cr.select_font_face("Sans", 0, 1); cr.set_font_size(14)
                    lbl = "E" if "english" in key else "C"
                    ext = cr.text_extents(lbl)
                    cr.move_to(x + (bw - ext.width) / 2.0 - ext.x_bearing, y + (bh + ext.height) / 2.0)
                    cr.show_text(lbl)
                    cr.new_path()
            elif kind == "a5_orange":
                rrect(cr, x, y, bw, bh, 3.0); cr.set_source_rgba(0.95, 0.55, 0.16, 0.98); cr.fill()
                cr.set_source_rgba(0, 0, 0, 0.22); cr.rectangle(x + 2.6, y, 1.5, bh); cr.fill()
                cr.set_source_rgba(0.95, 0.92, 0.83, 0.88); cr.rectangle(x + bw - 2.4, y + 1.8, 1.4, bh - 3.6); cr.fill()
                cr.select_font_face("Sans", 0, 1)
                fs = 7.0
                while fs > 3.5:
                    cr.set_font_size(fs)
                    if cr.text_extents("SPARX").x_advance <= bh - 5.0: break
                    fs -= 0.25
                adv = cr.text_extents("SPARX").x_advance
                cr.set_source_rgba(1, 1, 1, 0.97)
                cr.save()
                cr.translate(x + (bw + 1.7) / 2.0 + fs * 0.365, y + bh / 2.0)
                cr.rotate(-math.pi / 2.0)
                cr.move_to(-adv / 2.0, 0)
                cr.show_text("SPARX")
                cr.restore()
                cr.new_path()
            else:  # white A5 "PAST PAPER"
                rrect(cr, x, y, bw, bh, 3.0); cr.set_source_rgba(0.97, 0.97, 0.95, 0.98); cr.fill()
                cr.set_source_rgba(0, 0, 0, 0.13); cr.rectangle(x + 2.6, y, 1.5, bh); cr.fill()
                cr.select_font_face("Sans", 0, 1)
                fs = 7.0
                while fs > 3.5:
                    cr.set_font_size(fs)
                    if cr.text_extents("PAPER").x_advance <= bw - 8.5: break
                    fs -= 0.25
                cr.set_source_rgba(0.16, 0.18, 0.18, 0.98)
                for i, word in enumerate(("PAST", "PAPER")):
                    ext = cr.text_extents(word)
                    cr.move_to(x + 4.4 + (bw - 5.6 - ext.x_advance) / 2.0, y + bh * 0.46 + i * fs * 1.3)
                    cr.show_text(word)
                cr.new_path()
            x += bw + gap

    def apply_cal(self, prefix, day, lessons, active):
        self.c_cap.set_text(prefix)
        self.c_day.set_text(day)
        seen = [it['subject'] for it in lessons if 'computer' not in it['subject'].lower()]
        self.book_subjects = list(dict.fromkeys(seen))
        self.books_day = str(day).strip().lower()
        if hasattr(self, 'books_area'): self.books_area.queue_draw()
        pass
        for child in self.rows.get_children():
            child.destroy()
        for i, item in enumerate(lessons):
            row = cls(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12), "lrow")
            if i == active:
                cls(row, "lrow-now")
            tl = cls(Gtk.Label(label="%s\u2013%s" % (item["start"], item["end"]), xalign=0), "l-time")
            tl.set_size_request(104, -1)
            sl = cls(Gtk.Label(label=item["subject"], xalign=0), "l-subj")
            row.pack_start(tl, False, False, 0)
            row.pack_start(sl, True, True, 0)
            if item.get("room"):
                row.pack_end(cls(Gtk.Label(label=item["room"]), "l-room"), False, False, 0)
            self.rows.pack_start(row, False, False, 0)
        self.rows.show_all()
        return False

    def calendar_loop(self):
        day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        while True:
            try:
                tt = load_json(TIMETABLE_PATH, {})
                now = datetime.datetime.now()
                target, prefix = now, "TODAY"
                if now.weekday() >= 5 or (now.hour > 15 or (now.hour == 15 and now.minute >= 5)):
                    target, prefix = now + datetime.timedelta(days=1), "TOMORROW"
                    while target.weekday() >= 5:
                        target += datetime.timedelta(days=1)
                        prefix = "NEXT"
                lessons = tt.get(str(target.weekday()), [])
                active, now_t = -1, now.strftime("%H:%M")
                if prefix == "TODAY":
                    for i, it in enumerate(lessons):
                        if it["start"] <= now_t < it["end"]:
                            active = i
                sig = (prefix, target.weekday(), json.dumps(lessons), active)
                if sig != self._cal_sig:
                    self._cal_sig = sig
                    GLib.idle_add(self.apply_cal, prefix, day_names[target.weekday()], lessons, active)
            except Exception as e:
                log("calendar:", e)
            time.sleep(max(1.0, 60.5 - datetime.datetime.now().second))








    # ------------------------------------------------------------ weather
    def weather_loop(self):
        u1 = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s" % (SETTINGS["latitude"], SETTINGS["longitude"]) +
              "&current=temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m,is_day"
              "&hourly=temperature_2m,precipitation_probability,weather_code,is_day"
              "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,uv_index_max,sunrise,sunset"
              "&wind_speed_unit=mph&forecast_days=7&timezone=" + str(SETTINGS["timezone"]).replace("/", "%2F"))
        fails = 0
        while True:
            try:
                raw = subprocess.check_output(["curl", "-fsSL", "--compressed", "--max-time", "12", u1])
                data = json.loads(raw.decode("utf-8"))
                cur, dly, hrly = data["current"], data["daily"], data["hourly"]
                daily_list = []
                d_pop = dly.get("precipitation_probability_max") or [0] * len(dly["time"])
                for idx, (t_s, c_i, hi_f, lo_f, dp) in enumerate(list(zip(dly["time"], dly["weather_code"], dly["temperature_2m_max"], dly["temperature_2m_min"], d_pop))[:7]):
                    lbl = "Today" if idx == 0 else datetime.date.fromisoformat(t_s).strftime("%a")
                    daily_list.append((lbl, wmo_to_sym(c_i, 1), round(hi_f), round(lo_f), int(dp or 0)))
                now_str = str(cur.get("time", ""))[:13] + ":00"
                if len(now_str) < 16:
                    now_str = datetime.datetime.now().strftime("%Y-%m-%dT%H:00")
                day_flags = hrly.get("is_day") or [1] * len(hrly["time"])
                all_h = list(zip(hrly["time"], hrly["temperature_2m"], hrly["precipitation_probability"], hrly["weather_code"], day_flags))
                start_i = 0
                for idx, row in enumerate(all_h):
                    if row[0] >= now_str:
                        start_i = idx
                        break
                hourly_slots = [("Now" if j == 0 else ht[11:13], round(htmp), int(hpop or 0), wmo_to_sym(hcd, dfl))
                                for j, (ht, htmp, hpop, hcd, dfl) in enumerate(all_h[start_i:start_i + 16:2][:8])]
                rain_24 = round(float((dly.get("precipitation_sum") or [0])[0] or 0), 1)
                uv_max = round(float((dly.get("uv_index_max") or [0])[0] or 0))
                new_wf = {
                    "temp": round(float(cur["temperature_2m"])),
                    "feels": round(float(cur.get("apparent_temperature", cur["temperature_2m"]))),
                    "humid": round(float(cur.get("relative_humidity_2m", 0))),
                    "wind": round(float(cur.get("wind_speed_10m", 0))),
                    "rain24": rain_24,
                    "uv": uv_max,
                    "cond": wmo_label(cur["weather_code"]),
                    "sym": wmo_to_sym(cur["weather_code"], cur.get("is_day", 1)),
                    "sunrise": str(dly["sunrise"][0])[11:16],
                    "sunset": str(dly["sunset"][0])[11:16],
                    "days": daily_list,
                    "hourly": hourly_slots,
                }
                fails = 0
                if new_wf != self.weather_full:
                    self.weather_full = new_wf
                    GLib.idle_add(self.refresh_weather)
                    if hasattr(self, "week_area"): GLib.idle_add(self.week_area.queue_draw)
                time.sleep(1800)
            except Exception as e:
                fails += 1
                log("weather:", e)
                time.sleep(min(300, 20 * 2 ** min(fails - 1, 4)))






SETTINGS = dict(DEFAULT_SETTINGS, **load_json(SETTINGS_PATH, {}))
app = HomeWidgets()
try:
    from gi.repository import GLibUnix
    GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit)
except Exception:
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit)
Gtk.main()
