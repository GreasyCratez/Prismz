#!/usr/bin/env python3
"""Prismz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The pedal is a 3D object (handbook references/pedal-3d-process.md, the route of Isotopez / Rexz / Tidez / Junkz 0.2.0):
tools/chassis/pedal.png (and pedal_second.png, the same box with the SECOND page's print) is a path-traced plate of our
own model (tools/render_pedal.py, Blender; the print is tools/face_paint.py) and anchors.json says where every part
landed on the screen. Live on the pedal:
- the eight knob pointers (film strips in the plate's own perspective): the primaries on CONSOLE, the secondaries on
  SECOND (TILT -> Sensitivity, RATE -> Move Drift, TIME -> Diff Drift, MIX -> Output, each AMOUNT -> its Effect Vol);
- each module button: touch = that module's On; its light ring = the module lamp (dark when off, the selected effect's
  colour when on, a white rim when a gesture is recorded);
- each effect list: the selected effect's square lit and its row tinted; tap = that column's Q-Links, drag = pick;
- the four LED bars = the capture lamp (red recording, blue sustain pad, green loop), the TAP lamp = the beat, the
  BYPASS lamp = engaged; the TAP footswitch taps the tempo, the BYPASS footswitch is Engage (parameter 17).
The CONTROL DECK on the right holds the Q-Link columns (vertical, the house rule), per page:
  CONSOLE (F1)  CHARACTER Tilt / Char Amount / Character / Char On, MOVEMENT Rate / Move Amount / Movement / Move On,
                DIFFUSION Time / Diff Amount / Diffusion / Diff On, TEXTURE Mix / Tex Amount / Texture / Tex On
  SECOND (F2)   CHARACTER Sensitivity / Char Vol / Headroom, MOVEMENT Move Drift / Move Vol, DIFFUSION Diff Drift /
                Diff Vol, TEXTURE Output / Tex Vol / Filter Style
  SETUP (F3)    full width: CAPTURE Capture / Cap Route / Gesture / Erase, TEMPO Sync / Tempo / Tap, ROUTING Order /
                Trails / Engage, DUAL BYPASS DB Char / DB Move / DB Diff / DB Tex
  BENT (F4)     tools/bent_board.py + tools/bent_spec.py (the family's shared board)
No maker name, logo, product name or copied artwork anywhere. The Greasy.wtf mark sits under the LED bars.

Room to breathe (0.1.1, the user's ask): everything lies on an oiled butcher-block desk (tools/desk_wood.py draws the
wood, render_pedal.py --desk lights it: tools/chassis/desk.png) with a margin of wood all round: MARGIN px round the deck
and the SETUP panel, about the same round the pedal, GAP px between the pedal and the deck. The pedal's own shadow falls
on the desk and across the deck's edge. A caption that only repeated what stands beside it is gone (the module switches
on CONSOLE, CAPTURE and TAP on SETUP).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>]
"""

import argparse
import json
import math
import os
import re
import shutil
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402  (registers Prismz's mascot and two-column layout)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")


def _font_shim():
    """bent_board.py draws its board text in Windows' Bahnschrift and Consolas. Away from Windows those are missing, so
    point the board at stand-ins from tools/fonts and the system; on Windows nothing changes."""
    if os.path.isfile(os.path.join(bent_board.SYS_FONTS, "bahnschrift.ttf")):
        return
    mono = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
    monob = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
    sub = {"bahnschrift.ttf": FONT_SEMI, "consola.ttf": mono if os.path.isfile(mono) else FONT_MED,
           "consolab.ttf": monob if os.path.isfile(monob) else FONT_SEMI}
    d = tempfile.mkdtemp(prefix="prismz_fonts_")
    for name, src in sub.items():
        shutil.copyfile(src, os.path.join(d, name))
    bent_board.SYS_FONTS = d


_font_shim()

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/prz_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Output", "Tilt", "Char Amount", "Character", "Char On", "Rate", "Move Amount", "Movement", "Move On", "Time",
          "Diff Amount", "Diffusion", "Diff On", "Mix", "Tex Amount", "Texture", "Tex On", "Engage", "Tap", "Sensitivity",
          "Move Drift", "Diff Drift", "Char Vol", "Move Vol", "Diff Vol", "Tex Vol", "Capture", "Cap Route", "Gesture",
          "Erase", "Order", "Filter Style", "DB Char", "DB Move", "DB Diff", "DB Tex", "Headroom", "Trails", "Sync", "Tempo",
          "Char Lamp", "Move Lamp", "Diff Lamp", "Tex Lamp", "Capture Lamp", "Beat Lamp", "Loop", "Clock", "Bits", "Stutter",
          "Bus", "Xtalk", "Route", "Bend"]
LAMP_PARAMS = {40, 41, 42, 43}      # display-only lamps: the plugin's own names for these four are checked loosely
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {}
BOOLS = ["Char On", "Move On", "Diff On", "Tex On", "Engage", "Gesture", "DB Char", "DB Move", "DB Diff", "DB Tex", "Trails",
         "Bend"]
KEYS = ["Tap", "Erase"]
DEFAULTS = {}                  # normalised defaults from params.json (the previews)
DISPLAYS = {}
MAXIMA = {}


def H(name):
    return "Parameter %d" % P[name]


_fonts = {}


def font(path, size, weight=None):
    key = (path, int(round(size)), weight)
    if key not in _fonts:
        f = ImageFont.truetype(path, key[1])
        if weight and path == FONT_MONT:
            f.set_variation_by_name(weight)
        _fonts[key] = f
    return _fonts[key]


def rgba(rgb, a=255):
    return tuple(int(v) for v in rgb[:3]) + (int(a),)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    for ch, w_ in zip(text, widths):
        d.text((x, xy[1]), ch, font=fnt, fill=fill, anchor="l" + anchor[1])
        x += w_ + track
    return total


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def to_img(rgb, alpha=None):
    a = np.clip(rgb, 0, 255).astype(np.uint8)
    if alpha is None:
        return Image.fromarray(a, "RGB")
    return Image.fromarray(np.dstack([a, (np.clip(alpha, 0, 1) * 255).astype(np.uint8)]), "RGBA")


def value_noise(w, h, cell, rng):
    small = rng.random((h // cell + 3, w // cell + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cell, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cell, cell, cell + w, cell + h)), np.float32) / 255.0


# ------------------------------------------------------------------------------------------------------------------
# Palette: the pedal's own (off-white powder coat, dark grey print, the five effect colours)
# ------------------------------------------------------------------------------------------------------------------
W, HT = 1280, 628
SS = 4
PS = 3
POWDER = (226, 222, 212)
DECK = (230, 226, 217)
INK = (52, 50, 48)
INK_SOFT = (96, 93, 89)
LINE = (98, 96, 92)
WINDOW = (38, 36, 36)
VALUE = (246, 244, 236)
TEAL = (0, 128, 136)
FX = [tuple(c) for c in G.FX_COLS]
LIT_FX = [(255, 70, 58), (255, 186, 40), (70, 220, 96), (70, 200, 255), (176, 110, 255)]
LIT = {"red": (255, 56, 40), "amber": (255, 170, 40)}
CAP_RGB = {k: tuple(v) for k, v in G.CAPS.items()}
MOD_LIT = [LIT_FX[0], LIT_FX[1], LIT_FX[2], LIT_FX[3]]

CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)

MARGIN = 26                                  # wood showing round the deck and the SETUP panel
GAP = 22                                     # wood between the pedal and the deck


def _pedal_right():
    """The pedal's right-most solid pixel on the screen (its side jacks), read off the plate."""
    a = np.asarray(Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA"))[..., 3]
    return int(np.where((a > 200).any(axis=0))[0].max())


PX = _pedal_right() + GAP                    # the deck beside the pedal
PY = MARGIN
PW, PH = W - MARGIN - PX, HT - 2 * MARGIN
QPAD = 6
VAL_H = 30


class Print:
    """Everything printed on the deck, drawn at 3x and reduced."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
        self.d = ImageDraw.Draw(self.im)

    def text(self, xy, s, size, fill=INK, track=1.0, anchor="mm", path=FONT_MONT, weight="Bold"):
        return tracked(self.d, (xy[0] * PS, xy[1] * PS), s, font(path, size * PS, weight), rgba(fill), track * PS, anchor) / PS

    def rect(self, box, outline=None, fill=None, w=2.0, r=10):
        self.d.rounded_rectangle([v * PS for v in box], radius=r * PS, outline=None if outline is None else rgba(outline),
                                 fill=None if fill is None else rgba(fill), width=int(w * PS))

    def flat(self):
        return downsample(self.im, self.w, self.h)


def panel(w, h, seed=9, col=DECK):
    """The deck: the pedal's off-white powder coat, a faint grain, a soft edge."""
    rng = np.random.default_rng(seed)
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    lum = 1.0 + 0.025 * (value_noise(w, h, 2, rng) - 0.5) + 0.02 * (value_noise(w, h, 60, rng) - 0.5) - 0.05 * v
    im = to_img(np.array(col, np.float32)[None, None, :] * lum[..., None]).convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=18, fill=255)
    im.putalpha(m)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=18, outline=(255, 255, 255, 96), width=2)
    # a sheet with some thickness: the edge away from the key light (right, bottom) is in shade
    lip = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(lip).rounded_rectangle([0, 0, w - 1, h - 1], radius=18, outline=(58, 44, 34, 255), width=3)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    side = np.clip(np.maximum((xx - (w - 60)) / 60.0, (yy - (h - 60)) / 60.0), 0.0, 1.0)
    la = np.asarray(lip, np.float32)
    la[..., 3] *= side * 0.62
    lip = Image.fromarray(la.astype(np.uint8), "RGBA").filter(ImageFilter.GaussianBlur(0.8))
    out = Image.alpha_composite(im, lip)
    out.putalpha(m)
    return out


def value_slot(w, h):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=7 * SS, fill=(255, 255, 255, 150))
    d.rounded_rectangle([0, SS, w * SS - 1, h * SS - 1 - SS], radius=7 * SS, fill=rgba(WINDOW))
    d.line([(7 * SS, 3 * SS), (w * SS - 7 * SS, 3 * SS)], fill=(0, 0, 0, 200), width=SS * 2)
    return downsample(big, w, h)


# ------------------------------------------------------------------------------------------------------------------
# Deck knob: the pedal's knob from render_deck.py, a white pointer turned on it
# ------------------------------------------------------------------------------------------------------------------
DECK_RES = 300
_R_IN = 30 * G.UNIT
_SCALE = _R_IN * 2 * 1.45
DECK_PPI = DECK_RES / _SCALE
DECK_CAP_R = _R_IN * G.CAP_R / G.KNOB_R * 0.97 * DECK_PPI
DECK_SKIRT_R = _R_IN * DECK_PPI
_ZTOP = 0.36 - 0.01 + 0.05 * 0.9 + 0.012
DECK_CAP_CY = DECK_RES / 2 - _ZTOP * math.sin(math.radians(12)) * DECK_PPI
DECK_SKIRT_CY = DECK_RES / 2 - 0.36 * math.sin(math.radians(12)) * DECK_PPI
POINTER = (250, 250, 246)


def clean_render(path):
    """A Blender part on a transparent film: its soft shadow fades out before the frame's edge, so no square shows."""
    im = np.asarray(Image.open(path).convert("RGBA"), dtype=np.float32)
    al = im[..., 3:4]
    h, w = al.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ramp = lambda d, k: np.clip(d / k, 0.0, 1.0)  # noqa: E731
    win = ramp(xx, w * 0.12) * ramp(yy, h * 0.12) * ramp(w - 1 - xx, w * 0.16) * ramp(h - 1 - yy, h * 0.18)
    win = (win * win * (3 - 2 * win))[..., None]
    solid = np.clip((al - 150.0) / 80.0, 0.0, 1.0)
    al = np.maximum(al - 6.0, 0.0) * (1.0 - (1.0 - win) * (1.0 - solid))
    return Image.fromarray(np.clip(np.concatenate([im[..., :3], al], axis=2), 0, 255).astype(np.uint8), "RGBA")


def deck_pointer(d, cx, cy, R, Rs, a, sy, w_, dark):
    """The white pointer: across the cap's edge and on over the knurled skirt, with a thin dark edge."""
    ux, uy = math.sin(a), -math.cos(a) * sy
    p0 = (cx + ux * R * 0.48, cy + uy * R * 0.48)
    p1 = (cx + ux * Rs * 0.97, cy + uy * Rs * 0.97)
    if dark:
        d.line([p0, p1], fill=(30, 30, 30, 230), width=int(w_ * 1.9))
    d.line([p0, p1], fill=rgba(POINTER), width=w_)
    for q in (p0, p1):
        d.ellipse([q[0] - w_ / 2, q[1] - w_ / 2, q[0] + w_ / 2, q[1] + w_ / 2], fill=rgba(POINTER))


def deck_knob_strip(cap, size, frames=127, sweep=300.0):
    base = clean_render(os.path.join(CHASSIS, "deck_knob_%s.png" % cap))
    k = SS * size / DECK_RES
    big = base.resize((size * SS, size * SS), Image.LANCZOS)
    cx, cy, R = DECK_RES / 2 * k, DECK_CAP_CY * k, DECK_CAP_R * k
    Rs = DECK_SKIRT_R * k
    sy = math.cos(math.radians(12))
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        a = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        im = big.copy()
        deck_pointer(ImageDraw.Draw(im), cx, cy, R, Rs, a, sy, max(2, int(R * 0.12)), cap in ("mix", "move"))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


SEL_W, SEL_H = 150, 84


def selector_strip(cap, frames=5):
    """A five-station selector: the module's knob in the middle, the five effect squares on an arc round it; the pointer
    points at the selected station and that square is lit."""
    knob = clean_render(os.path.join(CHASSIS, "deck_knob_%s.png" % cap))
    ks = 70
    k = SS * ks / DECK_RES
    kb = knob.resize((ks * SS, ks * SS), Image.LANCZOS)
    cx, cy = SEL_W * SS / 2, 46 * SS
    kx, ky = cx - ks * SS / 2, cy - DECK_CAP_CY * k
    R, Rs = DECK_CAP_R * k, DECK_SKIRT_R * k
    angles = [-100, -50, 0, 50, 100]
    strip = Image.new("RGBA", (SEL_W, SEL_H * frames), (0, 0, 0, 0))
    for fi in range(frames):
        im = Image.new("RGBA", (SEL_W * SS, SEL_H * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for j, ang in enumerate(angles):
            t = math.radians(ang)
            sx, sy_ = cx + math.sin(t) * 50 * SS, cy - math.cos(t) * 40 * SS
            s = 6.0 * SS
            if j == fi:
                for g in range(5, 0, -1):
                    gg = s * (1 + 0.45 * g)
                    d.rounded_rectangle([sx - gg, sy_ - gg, sx + gg, sy_ + gg], radius=gg * 0.5, fill=rgba(LIT_FX[j], 22))
                d.rounded_rectangle([sx - s * 1.15, sy_ - s * 1.15, sx + s * 1.15, sy_ + s * 1.15], radius=2 * SS, fill=rgba(LIT_FX[j]))
                d.rounded_rectangle([sx - s * 0.5, sy_ - s * 0.5, sx + s * 0.5, sy_ + s * 0.5], radius=SS, fill=rgba(mix(LIT_FX[j], (255, 255, 255), 0.6)))
            else:
                d.rounded_rectangle([sx - s, sy_ - s, sx + s, sy_ + s], radius=1.5 * SS, fill=rgba(mix(FX[j], DECK, 0.35)))
        im.alpha_composite(kb, (int(kx), int(ky)))
        deck_pointer(ImageDraw.Draw(im), cx, cy, R, Rs, math.radians(angles[fi]), math.cos(math.radians(12)),
                     max(2, int(R * 0.12)), cap in ("mix", "move"))
        strip.paste(downsample(im, SEL_W, SEL_H), (0, fi * SEL_H))
    return strip


def module_button(size, col, on, gesture=False, dark=False):
    """The module button as the deck draws it: a dark well, a milky ring (lit in `col` when on), a grey dome."""
    big = size * SS
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = big / 2
    r_ring, r_btn = big * 0.40, big * 0.29
    if on:
        for g in range(7, 0, -1):
            rr = r_ring * (1 + 0.06 * g)
            d.ellipse([c - rr, c - rr, c + rr, c + rr], fill=rgba(col, 16))
    d.ellipse([c - r_ring - 3 * SS, c - r_ring - 3 * SS, c + r_ring + 3 * SS, c + r_ring + 3 * SS], fill=(60, 58, 56, 255))
    ring_col = col if on else (206, 204, 198)
    d.ellipse([c - r_ring, c - r_ring, c + r_ring, c + r_ring], fill=rgba(ring_col))
    if on:
        d.ellipse([c - r_ring * 0.93, c - r_ring * 0.93, c + r_ring * 0.93, c + r_ring * 0.93], fill=rgba(mix(col, (255, 255, 255), 0.45)))
        if gesture:
            d.ellipse([c - r_ring, c - r_ring, c + r_ring, c + r_ring], outline=(255, 255, 255, 255), width=int(2.2 * SS))
    # the dome: a grey radial gradient, lit top left
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = (xx - c) / r_btn, (yy - c) / r_btn
    rr = np.sqrt(dx * dx + dy * dy)
    shade = 150 + 60 * np.clip(1 - np.sqrt((dx + 0.35) ** 2 + (dy + 0.4) ** 2), 0, 1) - 30 * np.clip(rr - 0.6, 0, 1)
    dome = to_img(np.dstack([shade, shade + 2, shade + 5]), np.clip((1 - rr) * r_btn * 0.8, 0, 1))
    shadow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse([c - r_btn * 1.05, c - r_btn * 0.95, c + r_btn * 1.05, c + r_btn * 1.15], fill=(0, 0, 0, 110))
    im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(SS * 1.5)))
    im.alpha_composite(dome)
    return downsample(im, size, size)


SW_W, SW_H = 148, 76


def part_y(ch, caption):
    """Centre line of a switch or key in its cell: near the top over a caption, in the middle without one."""
    return 38 if caption else ch // 2


def switch_img(cw, ch, col, on, caption=True):
    """A deck switch: the module button (ring lit in the column's colour) and ON / OFF beside it."""
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    btn = module_button(64, col, on)
    x0 = (cw - SW_W) // 2
    cy = part_y(ch, caption)
    im.alpha_composite(btn, (x0 + 4, cy - 32))
    p = Print(cw, ch)
    p.text((x0 + 106, cy), "ON" if on else "OFF", 22, INK if on else INK_SOFT, track=1.5, weight="ExtraBold")
    im.alpha_composite(p.flat())
    return im


def key_img(cw, ch, word, caption=True):
    """A deck key (any press = the action): a small chrome push button and the word."""
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    big = Image.new("RGBA", (cw * SS, ch * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    x0 = (cw - SW_W) // 2
    ky = part_y(ch, caption)
    cx, cy, r = (x0 + 36) * SS, ky * SS, 24 * SS
    d.ellipse([cx - r * 1.15, cy - r * 1.1, cx + r * 1.15, cy + r * 1.25], fill=(0, 0, 0, 70))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(70, 68, 66, 255))
    yy, xx = np.mgrid[0:ch * SS, 0:cw * SS].astype(np.float32)
    rr = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (r * 0.84)
    ang = np.arctan2(yy - cy, xx - cx)
    b = 170 + 60 * np.cos(2 * (ang + 0.6)) + 20 * np.cos(ang + 2.3)
    chrome = to_img(np.dstack([b, b, b * 1.02]), np.clip((1 - rr) * r * 0.8, 0, 1))
    big.alpha_composite(chrome)
    im.alpha_composite(downsample(big, cw, ch))
    p = Print(cw, ch)
    p.text((x0 + 104, ky), word, 21 if len(word) < 6 else 18, INK, track=1.2, weight="ExtraBold")
    im.alpha_composite(p.flat())
    return im


def seg_img(w, h, text, on, col=(232, 66, 52)):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=10 * SS, fill=rgba(WINDOW if on else (214, 210, 201)),
                        outline=rgba(LINE), width=int(1.5 * SS))
    if on:
        d.ellipse([8 * SS, h * SS / 2 - 5 * SS, 18 * SS, h * SS / 2 + 5 * SS], fill=rgba(col))
    im = downsample(big, w, h)
    p = Print(w, h)
    p.text((w / 2 + (8 if on else 0), h / 2), text, 18, VALUE if on else INK, track=1.2, weight="ExtraBold")
    im.alpha_composite(p.flat())
    return im


# ------------------------------------------------------------------------------------------------------------------
# Live parts on the rendered pedal (positions from tools/chassis/anchors.json)
# ------------------------------------------------------------------------------------------------------------------
FACE_S = 62
FACE_KNOBS = list(G.KNOBS)          # Tilt, CharAmt, Rate, MoveAmt, Time, DiffAmt, Mix, TexAmt
FACE_PRIMARY = {"Tilt": "Tilt", "CharAmt": "Char Amount", "Rate": "Rate", "MoveAmt": "Move Amount", "Time": "Time",
                "DiffAmt": "Diff Amount", "Mix": "Mix", "TexAmt": "Tex Amount"}
FACE_SECOND = {"Tilt": "Sensitivity", "CharAmt": "Char Vol", "Rate": "Move Drift", "MoveAmt": "Move Vol", "Time": "Diff Drift",
               "DiffAmt": "Diff Vol", "Mix": "Output", "TexAmt": "Tex Vol"}
MOD_ON = ["Char On", "Move On", "Diff On", "Tex On"]
MOD_FX = ["Character", "Movement", "Diffusion", "Texture"]
MOD_LAMP = ["Char Lamp", "Move Lamp", "Diff Lamp", "Tex Lamp"]


def face_origin(name):
    c = ANCH["knobs"][name]["c"]
    return int(round(c[0] - FACE_S / 2.0)), int(round(c[1] - FACE_S * 0.40))


def face_pointer_strip(name, frames=127, sweep=300.0):
    """A pedal knob's pointer in the plate's own perspective: a white line across the cap's edge and over the skirt's
    lip, then down the knurled skirt's side when that side faces the camera."""
    a_ = ANCH["knobs"][name]
    c = np.array(a_["c"])
    ex, ey, ez = np.array(a_["ex"]) - c, np.array(a_["ey"]) - c, np.array(a_["ez"]) - c
    ox, oy = face_origin(name)
    S = FACE_S
    rs, dt, db = a_["skirt_r"], -a_["skirt_top"], -a_["skirt_bot"]
    dark = G.KNOBS[name][2] in ("mix", "move")
    strip = Image.new("RGBA", (S, S * frames), (0, 0, 0, 0))

    def px(rho, ang, drop=0.0):
        v = c + ex * (rho * math.sin(ang)) + ey * (rho * math.cos(ang)) + ez * drop
        return ((v[0] - ox) * SS, (v[1] - oy) * SS)

    for fi in range(frames):
        ang = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        im = Image.new("RGBA", (S * SS, S * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        wd = 2.4 * SS
        top = [px(0.50, ang), px(rs * 0.98, ang, dt * 0.5)]
        if dark:
            d.line(top, fill=(24, 24, 24, 200), width=int(wd * 1.8))
        d.line(top, fill=rgba(POINTER), width=int(wd))
        for q in top:
            d.ellipse([q[0] - wd / 2, q[1] - wd / 2, q[0] + wd / 2, q[1] + wd / 2], fill=rgba(POINTER))
        facing = -math.cos(ang)
        if facing > 0.05:
            al = int(240 * min(1.0, facing / 0.35))
            side = [px(rs, ang, dt + 0.05), px(rs * 1.01, ang, db * 0.92)]
            lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(lay).line(side, fill=rgba(POINTER, al), width=int(wd * 0.95))
            im.alpha_composite(lay)
        strip.paste(downsample(im, S, S), (0, fi * S))
    return strip


def ell(name, kind):
    L = ANCH[kind][name]
    r = math.hypot(L["ex"][0] - L["c"][0], L["ex"][1] - L["c"][1])
    ry = math.hypot(L["ey"][0] - L["c"][0], L["ey"][1] - L["c"][1])
    return L["c"][0], L["c"][1], r, ry


def draw_lit(d, x, y, r, ry, col, level=1.0, halo=True):
    """A lit LED dome (drawn at SS): a coloured lens, a hot centre, a highlight, a soft halo round it."""
    a = int(255 * min(1.0, level))
    if halo:
        for k in range(6, 0, -1):
            rr = r * (1.0 + 0.32 * k)
            d.ellipse([x - rr, y - rr * ry / r, x + rr, y + rr * ry / r], fill=rgba(col, int(a * 0.05)))
    d.ellipse([x - r * 1.03, y - ry * 1.03, x + r * 1.03, y + ry * 1.03], fill=rgba(col, a))
    hot = mix(col, (255, 255, 255), 0.55)
    d.ellipse([x - r * 0.58, y - ry * 0.58, x + r * 0.58, y + ry * 0.58], fill=rgba(hot, a))
    d.ellipse([x - r * 0.55, y - ry * 0.75, x - r * 0.05, y - ry * 0.28], fill=(255, 255, 255, int(170 * min(1.0, level))))


def lamp_strip(name, col):
    """A single lamp (TAP, BYPASS) for led_glow.py: frame 0 dark (the plate's own dome shows), frame 1 lit."""
    x, y, r, ry = ell(name, "lamps")
    n = int(math.ceil(r * 2.0)) + 6
    x0, y0 = int(round(x - n / 2.0)), int(round(y - n / 2.0))
    big = Image.new("RGBA", (n * SS, n * SS), (0, 0, 0, 0))
    draw_lit(ImageDraw.Draw(big), (x - x0) * SS, (y - y0) * SS, r * SS, ry * SS, col, 1.0, halo=False)
    strip = Image.new("RGBA", (n, n * 2), (0, 0, 0, 0))
    strip.paste(downsample(big, n, n), (0, n))
    return strip, (x0, y0, n, n)


def ring_box(i, pad=16):
    x, y, r, ry = ell(str(i), "rings")
    x0, y0 = int(math.floor(x - r - pad)), int(math.floor(y - ry - pad))
    return x0, y0, int(math.ceil(x + r + pad)) - x0, int(math.ceil(y + ry + pad)) - y0


def ring_strip(i):
    """Module i's light ring: frame 0 dark, 1..5 lit in the effect's colour, 6..10 the same with a white gesture rim."""
    x, y, r, ry = ell(str(i), "rings")
    inner = ANCH["rings"][str(i)]["inner"]
    bx, by, w, h = ring_box(i)
    strip = Image.new("RGBA", (w, h * 11), (0, 0, 0, 0))
    for f in range(1, 11):
        col = LIT_FX[(f - 1) % 5]
        big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(big)
        cx, cy = (x - bx) * SS, (y - by) * SS
        R, Ry = r * SS, ry * SS
        for k in range(7, 0, -1):
            g = 1.0 + 0.11 * k
            d.ellipse([cx - R * g, cy - Ry * g, cx + R * g, cy + Ry * g], fill=rgba(col, 30))
        d.ellipse([cx - R, cy - Ry, cx + R, cy + Ry], fill=rgba(col))
        d.ellipse([cx - R * 0.9, cy - Ry * 0.9, cx + R * 0.9, cy + Ry * 0.9], fill=rgba(mix(col, (255, 255, 255), 0.42)))
        if f > 5:
            d.ellipse([cx - R, cy - Ry, cx + R, cy + Ry], outline=(255, 255, 255, 255), width=int(1.6 * SS))
        # cut the button out (the plate's grey dome stays visible)
        hole = Image.new("L", big.size, 0)
        ImageDraw.Draw(hole).ellipse([cx - R * inner, cy - Ry * inner - 1.2 * SS, cx + R * inner, cy + Ry * inner - 0.6 * SS], fill=255)
        a = np.asarray(big, np.float32).copy()
        a[..., 3] *= 1.0 - np.asarray(hole.filter(ImageFilter.GaussianBlur(SS * 0.5)), np.float32) / 255.0
        lit = Image.fromarray(a.clip(0, 255).astype(np.uint8), "RGBA")
        # a soft spill of the colour over the grey dome's rim
        spill = Image.new("RGBA", big.size, (0, 0, 0, 0))
        ImageDraw.Draw(spill).ellipse([cx - R * inner, cy - Ry * inner - 1.2 * SS, cx + R * inner, cy + Ry * inner - 0.6 * SS],
                                      outline=rgba(col, 120), width=int(1.4 * SS))
        lit.alpha_composite(spill.filter(ImageFilter.GaussianBlur(SS * 0.8)))
        strip.paste(downsample(lit, w, h), (0, f * h))
    return strip, (bx, by, w, h)


def quad_box(quad, pad=2):
    xs = [p[0] for p in quad]
    ys = [p[1] for p in quad]
    x0, y0 = int(math.floor(min(xs))) - pad, int(math.floor(min(ys))) - pad
    return x0, y0, int(math.ceil(max(xs))) + pad - x0, int(math.ceil(max(ys))) + pad - y0


BAR_COLS = [None, (255, 52, 40), (64, 150, 255), (60, 230, 110)]


def bars_box():
    q = [p for b in ANCH["bars"] for p in b]
    return quad_box(q, pad=8)


def bars_strip():
    """The four LED bars lit together in the capture lamp's colour: frame 0 dark, 1 red, 2 blue, 3 green."""
    bx, by, w, h = bars_box()
    strip = Image.new("RGBA", (w, h * 4), (0, 0, 0, 0))
    for f in range(1, 4):
        col = BAR_COLS[f]
        big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        glow = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        d, dg = ImageDraw.Draw(big), ImageDraw.Draw(glow)
        for q in ANCH["bars"]:
            pts = [((x - bx) * SS, (y - by) * SS) for x, y in q]
            dg.polygon(pts, fill=rgba(col, 170))
            d.polygon(pts, fill=rgba(mix(col, (255, 255, 255), 0.25)))
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            cxq, cyq = sum(xs) / 4, sum(ys) / 4
            hw, hh = (max(xs) - min(xs)) * 0.30, (max(ys) - min(ys)) * 0.40
            d.rounded_rectangle([cxq - hw, cyq - hh, cxq + hw, cyq + hh], radius=hw, fill=rgba(mix(col, (255, 255, 255), 0.62)))
        out = glow.filter(ImageFilter.GaussianBlur(SS * 3.5))
        out.alpha_composite(big.filter(ImageFilter.GaussianBlur(SS * 0.6)))
        strip.paste(downsample(out, w, h), (0, f * h))
    return strip, (bx, by, w, h)


def list_box(i):
    return quad_box(ANCH["lists"][i], pad=3)


def list_strip(i):
    """Module i's effect list: frame k lights effect k's square and tints its row."""
    bx, by, w, h = list_box(i)
    side = ANCH["sq_unit"][1][0] - ANCH["sq_unit"][0][0]
    q = ANCH["lists"][i]
    right = max(q[1][0], q[2][0])
    strip = Image.new("RGBA", (w, h * 5), (0, 0, 0, 0))
    for f in range(5):
        col = LIT_FX[f]
        sx, sy = ANCH["squares"][i][f]
        big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(big)
        x, y = (sx - bx) * SS, (sy - by) * SS
        rowh = (ANCH["squares"][i][1][1] - ANCH["squares"][i][0][1]) * SS
        d.rounded_rectangle([x - side * 0.75 * SS, y - rowh * 0.46, (right - bx - 1) * SS, y + rowh * 0.46], radius=rowh * 0.3,
                            fill=rgba(col, 46))
        for k in range(3, 0, -1):
            g = side * (0.62 + 0.18 * k) * SS
            d.rounded_rectangle([x - g, y - g, x + g, y + g], radius=g * 0.45, fill=rgba(col, 40))
        s = side * 0.66 * SS
        d.rounded_rectangle([x - s, y - s, x + s, y + s], radius=1.2 * SS, fill=rgba(col))
        s2 = side * 0.32 * SS
        d.rounded_rectangle([x - s2, y - s2, x + s2, y + s2], radius=SS, fill=rgba(mix(col, (255, 255, 255), 0.35)))
        strip.paste(downsample(big, w, h), (0, f * h))
    return strip, (bx, by, w, h)


def fs_box(name):
    f = ANCH["footswitch"][name]
    x0, x1 = int(f["left"][0]) - 2, int(f["right"][0]) + 3
    y0, y1 = int(f["top"][1]) - 2, int(f["bottom"][1]) + 3
    return x0, y0, x1 - x0, y1 - y0


def touch_box(cx, cy, w=48, h=48):
    return int(round(cx - w / 2)), int(round(cy - h / 2)), w, h


def face_widgets(page):
    """The live parts on the rendered pedal, in drawing order (images first, touch areas last)."""
    names = FACE_SECOND if page == "SECOND" else FACE_PRIMARY
    wg = []
    for i in range(4):
        _, box = list_strip(i)
        wg.append(dict(kind="row", param=MOD_FX[i], x=box[0], y=box[1], cw=box[2], ch=box[3], strip="list_%d.png" % i, frames=5,
                       tag="list"))
    for i in range(4):
        box = ring_box(i)
        wg.append(dict(kind="lamp", param=MOD_LAMP[i], x=box[0], y=box[1], cw=box[2], ch=box[3], strip="ring_mod_%d.png" % i, frames=11))
    box = bars_box()
    wg.append(dict(kind="lamp", param="Capture Lamp", x=box[0], y=box[1], cw=box[2], ch=box[3], strip="bars_capture.png", frames=4))
    for nm, p in (("tap", "Beat Lamp"), ("bypass", "Engage")):
        _, box = lamp_strip(nm, LIT["red"])
        wg.append(dict(kind="lamp", param=p, x=box[0], y=box[1], cw=box[2], ch=box[3], strip="led_%s.png" % nm, frames=2))
    for k in FACE_KNOBS:
        x, y = face_origin(k)
        wg.append(dict(kind="face", param=names[k], x=x, y=y, cw=FACE_S, ch=FACE_S, strip="face_%s.png" % k.lower(), frames=127))
    for i in range(4):
        L = ANCH["rings"][str(i)]
        bx, by, bw, bh = touch_box(L["c"][0], L["c"][1] - 2, 50, 50)
        wg.append(dict(kind="button", param=MOD_ON[i], x=bx, y=by, cw=bw, ch=bh, on="clear_%dx%d.png" % (bw, bh),
                       off="clear_%dx%d.png" % (bw, bh), tag="module button"))
    for k, p in (("Tap", "Tap"), ("Bypass", "Engage")):
        x, y, w, h = fs_box(k)
        wg.append(dict(kind="button", param=p, x=x, y=y, cw=w, ch=h, on="clear_%dx%d.png" % (w, h), off="clear_%dx%d.png" % (w, h),
                       tag="footswitch"))
    return wg


# ------------------------------------------------------------------------------------------------------------------
# The deck: Q-Link columns per page
# ------------------------------------------------------------------------------------------------------------------
NAMES = {"Tilt": "TILT", "Char Amount": "AMOUNT", "Character": "EFFECT", "Char On": "CHAR ON",
         "Rate": "RATE", "Move Amount": "AMOUNT", "Movement": "EFFECT", "Move On": "MOVE ON",
         "Time": "TIME", "Diff Amount": "AMOUNT", "Diffusion": "EFFECT", "Diff On": "DIFF ON",
         "Mix": "MIX", "Tex Amount": "AMOUNT", "Texture": "EFFECT", "Tex On": "TEX ON",
         "Sensitivity": "SENSITIVITY", "Char Vol": "EFFECT VOL", "Headroom": "HEADROOM", "Move Drift": "DRIFT",
         "Move Vol": "EFFECT VOL", "Diff Drift": "DRIFT", "Diff Vol": "EFFECT VOL", "Output": "OUTPUT LEVEL",
         "Tex Vol": "EFFECT VOL", "Filter Style": "FILTER STYLE",
         "Capture": "CAPTURE", "Cap Route": "CAPTURE ROUTE", "Gesture": "GESTURE", "Erase": "ERASE GESTURE",
         "Sync": "SYNC", "Tempo": "TEMPO", "Tap": "TAP", "Order": "ORDER", "Trails": "TRAILS", "Engage": "BYPASS",
         "DB Char": "CHARACTER", "DB Move": "MOVEMENT", "DB Diff": "DIFFUSION", "DB Tex": "TEXTURE"}
CAPS_OF = ["char", "move", "diff", "tex"]
PAGE_COLS = {
    "CONSOLE": [("CHARACTER", 0, ["Tilt", "Char Amount", "Character", "Char On"]),
                ("MOVEMENT", 1, ["Rate", "Move Amount", "Movement", "Move On"]),
                ("DIFFUSION", 2, ["Time", "Diff Amount", "Diffusion", "Diff On"]),
                ("TEXTURE", 3, ["Mix", "Tex Amount", "Texture", "Tex On"])],
    "SECOND": [("CHARACTER", 0, ["Sensitivity", "Char Vol", "Headroom"]),
               ("MOVEMENT", 1, ["Move Drift", "Move Vol"]),
               ("DIFFUSION", 2, ["Diff Drift", "Diff Vol"]),
               ("TEXTURE", 3, ["Output", "Tex Vol", "Filter Style"])],
    "SETUP": [("CAPTURE", 0, ["Capture", "Cap Route", "Gesture", "Erase"]),
              ("TEMPO", 1, ["Sync", "Tempo", "Tap"]),
              ("ROUTING", 2, ["Order", "Trails", "Engage"]),
              ("DUAL BYPASS", 3, ["DB Char", "DB Move", "DB Diff", "DB Tex"])],
}
PAGES = [("CONSOLE", 0, 0, "CONSOLE"), ("SECOND", 1, 0, "SECOND"), ("SETUP", 2, 0, "SETUP")]
CAP_FOR = {"Mix": "mix", "Output": "mix", "Mix ": "mix"}
DB_COL = {"DB Char": 0, "DB Move": 1, "DB Diff": 2, "DB Tex": 3}
SELECTORS = ["Character", "Movement", "Diffusion", "Texture"]


NO_CAPTION = {"Char On", "Move On", "Diff On", "Tex On",     # CONSOLE: the card is headed CHARACTER, the switch says ON
              "Capture", "Tap"}                               # SETUP: the card / the key already says it


def geometry(key):
    """Cell width, column x list, row tops, row heights. Everything hangs off the panel's top edge (MARGIN)."""
    n = len(PAGE_COLS[key])
    if key == "SETUP":
        cw, pitch = 276, 298
        x0 = (W - (pitch * (n - 1) + cw)) // 2
        return cw, [x0 + i * pitch for i in range(n)], tuple(MARGIN + 54 + 116 * i for i in range(4)), (112, 112, 112, 112)
    cw, pitch = 152, 170
    x0 = PX + (PW - (pitch * (n - 1) + cw)) // 2
    # three knob rows, then the module switch in a shorter row (it carries no caption)
    return cw, [x0 + i * pitch for i in range(n)], tuple(MARGIN + 54 + 134 * i for i in range(4)), (130, 130, 130, 96)


def card_box(key, c):
    cw, xs, rows, hs = geometry(key)
    return xs[c] - 6, MARGIN + 10, xs[c] + cw + 6, rows[3] + hs[3] + QPAD + 6


def deck_widgets(key):
    cw, xs, rows, hs = geometry(key)
    name_y, val_y, ks, ky = (84, 98, 76, 2) if key != "SETUP" else (70, 82, 66, 0)
    wg = []
    for c, (_, mod, params) in enumerate(PAGE_COLS[key]):
        for r, p in enumerate(params):
            x, y, ch = xs[c], rows[r], hs[r]
            base = dict(param=p, x=x, y=y, cw=cw, ch=ch, col=c, name_y=name_y, val_y=val_y, page=key,
                        caption=p not in NO_CAPTION)
            cap = CAP_FOR.get(p, CAPS_OF[mod] if key != "SETUP" else "mix")
            if p in BOOLS:
                col = MOD_LIT[DB_COL[p]] if p in DB_COL else (MOD_LIT[mod] if key != "SETUP" else (255, 186, 40))
                if p == "Engage":
                    col = LIT["red"]
                tag = "sw_%s" % ("%d_%d_%d" % col)
                wg.append(dict(base, kind="button", tag="deck switch", on="%s_on_%d.png" % (tag, cw), off="%s_off_%d.png" % (tag, cw),
                               colour=col))
            elif p in KEYS:
                wg.append(dict(base, kind="button", tag="deck key", on="key_%s_%d.png" % (p.lower(), cw), off="key_%s_%d.png" % (p.lower(), cw),
                               word=p.upper()))
            elif p == "Capture":
                n = 3
                sw = (cw - 20 - 2 * 8) // 3
                for k, t in enumerate(CHOICES.get(p, ["Stop", "Rec", "Play"])):
                    wg.append(dict(base, kind="radio", idx=k, n=n, x=x + 10 + k * (sw + 8), y=y + 12, w=sw, h=ch - 28,
                                   text=t.upper(), img="seg_capture_%d" % k))
            elif p in SELECTORS:
                wg.append(dict(base, kind="knob", size=SEL_W, sh=SEL_H, kx=(cw - SEL_W) // 2, ky=-4, strip="sel_%s.png" % cap, frames=5))
            else:
                wg.append(dict(base, kind="knob", size=ks, sh=ks, kx=(cw - ks) // 2, ky=ky, strip="knob_%s_%d.png" % (cap, ks), frames=127))
    return wg


def page_extras(key):
    """Display-only parts on the deck: the TAP key's beat lamp."""
    out = []
    for wd in deck_widgets(key):
        if wd["param"] == "Tap" and wd.get("tag") == "deck key":
            x0 = wd["x"] + (wd["cw"] - SW_W) // 2
            cx, cy = x0 + 36 + 46, wd["y"] + part_y(wd["ch"], wd["caption"]) - 24
            out.append(dict(kind="lamp", param="Beat Lamp", x=int(cx - 9), y=int(cy - 9), cw=18, ch=18, strip="led_beat.png", frames=2, col=-1))
    return out


def beat_lamp():
    n = 18
    big = Image.new("RGBA", (n * SS, n * SS), (0, 0, 0, 0))
    draw_lit(ImageDraw.Draw(big), n * SS / 2, n * SS / 2, 6 * SS, 6 * SS, LIT["red"], 1.0, halo=False)
    off = Image.new("RGBA", (n * SS, n * SS), (0, 0, 0, 0))
    do = ImageDraw.Draw(off)
    do.ellipse([n * SS / 2 - 7.5 * SS, n * SS / 2 - 7.5 * SS, n * SS / 2 + 7.5 * SS, n * SS / 2 + 7.5 * SS], fill=(70, 68, 66, 255))
    do.ellipse([n * SS / 2 - 6 * SS, n * SS / 2 - 6 * SS, n * SS / 2 + 6 * SS, n * SS / 2 + 6 * SS], fill=(92, 34, 28, 255))
    on = off.copy()
    on.alpha_composite(big)
    strip = Image.new("RGBA", (n, n * 2), (0, 0, 0, 0))
    strip.paste(downsample(off, n, n), (0, 0))
    strip.paste(downsample(on, n, n), (0, n))
    return strip


NOTES = {
    "SECOND": [(1, ["THE PEDAL'S TEAL", "NAMES: WHAT ITS", "KNOBS TURN HERE"]), (2, ["DRIFT: A SLOW", "RANDOM WANDER", "ON THE MODULE"])],
    "SETUP": [(0, ["REC, THEN PLAY. UNDER 1.6 S", "IT BECOMES A SUSTAIN PAD"]),
              (1, ["GESTURE ON: MOVE A TOP OR", "AMOUNT KNOB. OFF: IT LOOPS.", "TAP: THE TEMPO, OR SYNC TO THE MPC"]),
              (2, ["ORDER: C M D T = CHARACTER,", "MOVEMENT, DIFFUSION, TEXTURE"]),
              (3, ["LIT = THE BYPASS FOOTSWITCH", "SWITCHES THIS MODULE"])],
}


def desk():
    """Behind everything: the butcher-block desk, lit like the pedal (tools/chassis/desk.png, render_pedal.py --desk)."""
    im = Image.open(os.path.join(CHASSIS, "desk.png")).convert("RGBA")
    if im.size != (W, HT):
        raise ValueError("tools/chassis/desk.png must be %dx%d" % (W, HT))
    return im


def lay_panel(im, pan, x, y):
    """Lay a deck panel on the desk: a tight contact shadow and a wider soft one, thrown right and down like the
    pedal's (the key light is up and to the left)."""
    a = pan.getchannel("A")
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 115)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, alpha), (x + dx, y + dy), a)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(pan, (x, y))


def fit_text(p, xy, s, size, room, **kw):
    """Print s centred at xy, one size smaller for every time it would not fit in `room` pixels."""
    while size > 13 and p.d.textlength(s, font=font(kw.get("path", FONT_MONT), size * PS, kw.get("weight", "Bold"))) / PS \
            + kw.get("track", 1.0) * (len(s) - 1) > room:
        size -= 1
    return p.text(xy, s, size, **kw)


def draw_page(key):
    im = desk()
    plate = None
    if key == "SETUP":
        lay_panel(im, panel(W - 2 * MARGIN, HT - 2 * MARGIN, seed=19), MARGIN, MARGIN)
    else:
        plate = Image.open(os.path.join(CHASSIS, "pedal_second.png" if key == "SECOND" else "pedal.png")).convert("RGBA")
        if plate.size != (W, HT):
            raise ValueError("tools/chassis/pedal.png must be %dx%d" % (W, HT))
        lay_panel(im, panel(PW, PH), PX, PY)
    deck = deck_widgets(key)
    cw, xs, rows, hs = geometry(key)
    ty = MARGIN + 29
    p = Print(W, HT)
    # the column cards, like the pedal's: an outline, the module name at the top, a colour bar under it
    for c, (title, mod, _) in enumerate(PAGE_COLS[key]):
        x0, y0, x1, y1 = card_box(key, c)
        p.rect((x0, y0, x1, y1), outline=LINE, w=2.0, r=12)
        tw = fit_text(p, ((x0 + x1) / 2 + 9, ty), title, 19, x1 - x0 - 38, fill=INK, track=0.8, weight="ExtraBold")
        col = FX[mod] if key != "SETUP" else (FX[[1, 4, 2, 0][c]])
        sx = (x0 + x1) / 2 - tw / 2 - 6
        p.rect((sx - 11, ty - 6, sx + 1, ty + 6), fill=col, r=2)
    im.alpha_composite(p.flat())
    p = Print(W, HT)
    for wd in deck:
        if wd["kind"] == "knob":
            vw = wd["cw"] - 16
            im.alpha_composite(value_slot(vw, VAL_H), (wd["x"] + 8, wd["y"] + wd["val_y"]))
        if wd["kind"] == "radio" or not wd["caption"]:
            continue
        nm = NAMES[wd["param"]]
        ny = wd["y"] + (wd["name_y"] if wd["kind"] != "button" else wd["ch"] - 24)
        fit_text(p, (wd["x"] + wd["cw"] / 2, ny), nm, 17, wd["cw"] - 4, fill=INK, track=1.0, weight="Bold")
    for c, lines in NOTES.get(key, []):
        if key == "SETUP" and len(PAGE_COLS[key][c][2]) == 4:
            x0, y0, x1, y1 = card_box(key, c)
            for k, ln in enumerate(lines):
                p.text(((x0 + x1) / 2, y1 + 12 + k * 18), ln, 15, INK_SOFT, track=0.4, path=FONT_SEMI)
        elif key == "SETUP":
            y = rows[3] + 22
            for k, ln in enumerate(lines):
                p.text((xs[c] + cw / 2, y + k * 21), ln, 16, INK_SOFT, track=0.5, path=FONT_SEMI)
        else:
            y = rows[len(PAGE_COLS[key][c][2])] + 30
            for k, ln in enumerate(lines):
                p.text((xs[c] + cw / 2, y + k * 21), ln, 16, TEAL, track=0.6, path=FONT_SEMI)
    if key == "SECOND":
        fit_text(p, (xs[0] + cw / 2, rows[3] + 60), "SECOND LAYER", 17, cw - 10, fill=TEAL, track=1.2, weight="ExtraBold")
        p.text((xs[0] + cw / 2, rows[3] + 82), "OF EVERY PEDAL KNOB", 15, INK_SOFT, track=0.6, path=FONT_SEMI)
    if key == "SETUP":
        mw = 104
        gc_mark.stamp(p.im, (xs[2] + cw / 2 - mw / 2) * PS, (rows[3] + 70) * PS, mw * PS, INK)
    im.alpha_composite(p.flat())
    if plate is not None:
        im.alpha_composite(plate)          # last: the pedal's shadow lies on the desk and on the deck's near edge
    return im


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay="knob overlay"):
    return [action("Mouse Down", "Q-Link", "Data", ""), action("Double Click", "Show Overlay", "Data", overlay),
            action("Enter Pressed", "Show Overlay", "Data", overlay)]


def cell_name(wd):
    k = wd["kind"]
    if k in ("face", "row"):
        return "%s_%s" % (k, wd["strip"].split(".")[0])
    return "deck_%s_%d_%d_%d" % (wd["strip"].split(".")[0], wd["cw"], wd["ch"], wd["val_y"])


def cell_def(wd):
    w, h = wd["cw"], wd["ch"]
    k = wd["kind"]
    if k in ("face", "row"):
        children = [focus_child(w, h), entry("knob", "Knob", knob_filmstrip_data(wd["strip"], wd["frames"]), "0 0 %d %d" % (w, h),
                                             "No", "Show", "Always")]
    else:
        vw = w - 16
        children = [focus_child(w, h),
                    entry("knob", "Knob", knob_filmstrip_data(wd["strip"], wd["frames"]),
                          "%d %d %d %d" % (wd["kx"], max(0, wd["ky"]), wd["size"], wd["sh"]), "No", "Show", "Always"),
                    entry("value", "Label", label("Value", argb(VALUE), 22.0), "8 %d %d %d" % (wd["val_y"], vw, VAL_H),
                          "No", "Show", "Always")]
    return component_definition(acts(), children, "00000000")


def lamp_data(wd):
    return obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
               ("numFrames", wd["frames"]), ("handleName", "Data"))


def children_for(widgets, cell_defs):
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        bounds = "%d %d %d %d" % (wd["x"], wd["y"], wd["cw"], wd["ch"])
        k = wd["kind"]
        if k == "button":
            ch.append(entry("%s %s" % (p, wd["tag"]), "Button", button_data(wd["on"], wd["off"], 1, 1), bounds, "No", "Hide", "Always",
                            remap=remap))
        elif k == "radio":
            ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", wd["idx"], wd["n"]),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "lamp":
            ch.append(entry("%s %s" % (p, wd["strip"].split(".")[0]), "Image", lamp_data(wd), bounds, "No", "Hide", "Always", remap=remap))
        else:
            name = cell_name(wd)
            if name not in cell_defs:
                cell_defs[name] = cell_def(wd)
            nm = p + (" pedal" if k == "face" else (" " + wd["tag"] if k == "row" else ""))
            ch.append(entry(nm, name, obj(("version", 1), ("handleName", "Data")), bounds, "Yes", "Hide", "Always", remap=remap))
    return ch


def column_rects(key):
    rects = []
    cw, xs, rows, hs = geometry(key)
    for c, (_, _, params) in enumerate(PAGE_COLS[key]):
        l, t = xs[c] - QPAD, rows[0] - QPAD
        r, b = xs[c] + cw + QPAD, rows[len(params) - 1] + hs[len(params) - 1] + QPAD
        rects.append("%d %d %d %d" % (l, t, r - l, b - t))
    return rects


def tab_widgets(key):
    if key == "SETUP":
        return deck_widgets(key) + page_extras(key)
    return face_widgets(key) + deck_widgets(key)


def build_tui():
    cell_defs = {}
    bgc = "ff5e4330"                     # behind the background image: the desk's own brown
    tabs = []
    for name, fk, sub, key in PAGES:
        wg = tab_widgets(key)
        # images first, then the rest: a lamp drawn after a control would take its taps
        wg = [w for w in wg if w["kind"] == "lamp" and w.get("col", -1) < 0 and key != "SETUP"] + \
             [w for w in wg if not (w["kind"] == "lamp" and key != "SETUP")]
        ch = children_for(wg, cell_defs)
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", sub),
                        ("componentDefinition", component_definition([], ch, bgc, bg_image="bg_%s.png" % key.lower())),
                        ("qlinkBoundsData", column_rects(key))))
    defs = list(cell_defs.items())
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 3), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, chs in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(chs))))
    for n in BOOLS:
        if n not in CHOICES:
            replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def build_qlinks():
    def qmap_cols(cols):
        """Column c of the 4 x 4 grid, read top to bottom (Q-Links 13, 9, 5, 1 for the first)."""
        m = {}
        for c, params in enumerate(cols):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    entries = []
    for _, fk, sub, key in PAGES:
        entries.append(obj(("Tab", fk + 1), ("SubTab", sub + 1), ("Bank Direction", "Column"),
                           ("Q-Links", qmap_cols([c for _, _, c in PAGE_COLS[key]]))))
    entries.append(obj(("Tab", 4), ("SubTab", 1), ("Bank Direction", "Column"),
                       ("Q-Links", qmap_cols(bent_spec.qlink_columns(bent_spec.SPEC)))))
    prog = qmap_cols([c for _, _, c in PAGE_COLS["CONSOLE"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if len(names) != len(PARAMS):
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for i, (a, b) in enumerate(zip(names, PARAMS)):
        if a != b and not (i in LAMP_PARAMS and re.match(r".* Lamp$", a)):
            sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
    for p in params:
        n = PARAMS[p["index"]]
        DEFAULTS[n] = float(p.get("default") or 0.0)
        DISPLAYS[n] = p.get("display", "")
        if p.get("kind") == "int":
            MAXIMA[n] = int(p.get("max", 1))
        if p.get("kind") == "choice" and p.get("choices"):
            CHOICES[n] = list(p["choices"])


# ------------------------------------------------------------------------------------------------------------------
# Previews: the defaults the plugin reports (plus lit demo lamps)
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Char Lamp": 2, "Move Lamp": 2, "Diff Lamp": 7, "Tex Lamp": 3, "Capture Lamp": 3, "Beat Lamp": 1}


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def norm_of(p, demo=True):
    if demo and p in DEMO:
        return DEMO[p] / float(MAXIMA.get(p, 1))
    return DEFAULTS.get(p, 0.0)


def frame_of(p, frames, demo=True):
    return int(round(norm_of(p, demo) * (frames - 1)))


def render_preview(bg, widgets, assets, qrects=(), demo=True):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = ImageFont.truetype(FONT_SEMI, 22)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k in ("face", "row", "lamp"):
            im.alpha_composite(frame(assets[wd["strip"]], frame_of(p, wd["frames"], demo), wd["frames"]), (wd["x"], wd["y"]))
        elif k == "knob":
            im.alpha_composite(frame(assets[wd["strip"]], frame_of(p, wd["frames"]), wd["frames"]), (wd["x"] + wd["kx"], wd["y"] + max(0, wd["ky"])))
            cx, cy = wd["x"] + wd["cw"] / 2.0, wd["y"] + wd["val_y"] + VAL_H / 2.0
            tracked(d, (cx, cy), DISPLAYS.get(p, ""), vf, rgba(VALUE), track=0.3)
        elif k == "radio":
            n = wd["n"]
            on = int(round(norm_of(p, demo) * (n - 1))) == wd["idx"]
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        else:
            im.alpha_composite(assets[wd["on"] if norm_of(p, demo) >= 0.5 else wd["off"]], (wd["x"], wd["y"]))
    for qr in qrects:
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    a = ap.parse_args()
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    # the pedal
    for k in FACE_KNOBS:
        save("face_%s.png" % k.lower(), face_pointer_strip(k))
    for i in range(4):
        save("list_%d.png" % i, list_strip(i)[0])
        save("ring_mod_%d.png" % i, ring_strip(i)[0])
    save("bars_capture.png", bars_strip()[0])
    for nm in ("tap", "bypass"):
        save("led_%s.png" % nm, lamp_strip(nm, LIT["red"])[0])
    for key in ("CONSOLE",):
        for wd in face_widgets(key):
            if wd["kind"] == "button" and wd["on"] not in assets:
                save(wd["on"], Image.new("RGBA", (wd["cw"], wd["ch"]), (0, 0, 0, 0)))
    # the deck
    for _, _, _, key in PAGES:
        for wd in deck_widgets(key):
            if wd["kind"] == "knob" and wd["strip"] not in assets:
                cap = wd["strip"].split("_")[1].split(".")[0]
                save(wd["strip"], selector_strip(cap) if wd["strip"].startswith("sel_") else deck_knob_strip(cap, wd["size"]))
            elif wd.get("tag") == "deck switch" and wd["on"] not in assets:
                save(wd["on"], switch_img(wd["cw"], wd["ch"], wd["colour"], True, wd["caption"]))
                save(wd["off"], switch_img(wd["cw"], wd["ch"], wd["colour"], False, wd["caption"]))
            elif wd.get("tag") == "deck key" and wd["on"] not in assets:
                save(wd["on"], key_img(wd["cw"], wd["ch"], wd["word"], wd["caption"]))
            elif wd["kind"] == "radio" and wd["img"] + "_on.png" not in assets:
                save(wd["img"] + "_on.png", seg_img(wd["w"], wd["h"], wd["text"], True, [(150, 150, 150), (255, 56, 40), (60, 210, 100)][wd["idx"]]))
                save(wd["img"] + "_off.png", seg_img(wd["w"], wd["h"], wd["text"], False))
    save("led_beat.png", beat_lamp())
    bgs = {}
    for name, fk, sub, key in PAGES:
        bgs[key] = draw_page(key)
        bgs[key].convert("RGB").save(os.path.join(a.out, "bg_%s.png" % key.lower()), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui()) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, fk, sub, key in PAGES:
            wg = tab_widgets(key)
            render_preview(bgs[key], wg, assets, column_rects(key)).convert("RGB").save(
                os.path.join(a.preview, "Prismz - %s.png" % name))
            render_preview(bgs[key], wg, assets, demo=False).convert("RGB").save(
                os.path.join(a.preview, "Prismz - %s (clean).png" % name))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Prismz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
