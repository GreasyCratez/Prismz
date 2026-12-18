"""The Prismz face print: the flat artwork tools/render_pedal.py lays on the 3D box.

    python tools/face_paint.py     writes tools/chassis/face.png (the CONSOLE page's print), face_second.png (the SECOND
                                   page's: secondary labels lit teal, primary labels dimmed), face_gloss.png (where the
                                   print is glossy: the black band) and face_look.png (a quick look)

Laid out like the four-module console it recreates (positions in face_geom.py), drawn by us from code:
- a warm off-white powder coat, dark grey print;
- four outlined column cards: printed tick rings round the knobs (TILT with its DARK / BRIGHT arc), bold knob names with
  grey secondary names under them, a notch for each round module button, then a card with the module name and its five
  effects, each behind a coloured square (red, amber, green, cyan, purple);
- the black band: our emblem (a prism splits a white beam into the five effect colours, which become the grooves of a
  record), the wordmark PRISMZ in our own chunky outlined letters, the subtitle FOUR-MODULE CONSOLE, and our page legend
  (SECONDARY / SETUP / GESTURE / BENT, a dot on the function key of each);
- "o TAP" and "BYPASS o" by the footswitches (the circles are the lamps), four LED bar windows, and the Greasy.wtf mark
  under them where the maker's name sits on the real pedal.
Everything is drawn from code with fixed seeds. Nothing is traced or copied. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 5                                                # texture pixels per face unit
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")

POWDER = (226, 222, 212)                             # the powder coat (the 3D box's walls use the same colour)
INK = (58, 56, 54)                                   # the dark grey print
INK_SOFT = (104, 101, 97)                            # secondary names, tick rings
LINE = (92, 90, 87)                                  # card outlines
BAND = (24, 22, 22)                                  # the black band
BAND_INK = (240, 238, 232)
TEAL = (0, 132, 140)                                 # SECOND page: the lit secondary names
DIMMED = (174, 170, 162)                             # SECOND page: the primary names, dimmed

_fonts = {}


def font(path, size, weight=None):
    key = (path, int(round(size * K)), weight)
    if key not in _fonts:
        f = ImageFont.truetype(path, key[1])
        if weight:
            f.set_variation_by_name(weight)
        _fonts[key] = f
    return _fonts[key]


def value_noise(w, h, cell, rng):
    small = rng.random((h // cell + 3, w // cell + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cell, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cell, cell, cell + w, cell + h)), np.float32) / 255.0


def P(pts):
    return [(x * K, y * K) for x, y in pts]


class Canvas:
    def __init__(self, base):
        self.im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
        self.base = self.im.copy()
        self.d = ImageDraw.Draw(self.im, "RGBA")

    def refresh(self):
        self.d = ImageDraw.Draw(self.im, "RGBA")

    def text(self, xy, s, size, fill=INK, path=FONT_MONT, weight="Bold", track=0.0, anchor="mm", alpha=255):
        f = font(path, size, weight if path == FONT_MONT else None)
        ws = [self.d.textlength(ch, font=f) for ch in s]
        total = sum(ws) + track * K * (len(s) - 1)
        x = xy[0] * K - (total / 2 if anchor[0] == "m" else (total if anchor[0] == "r" else 0))
        for ch, w_ in zip(s, ws):
            self.d.text((x, xy[1] * K), ch, font=f, fill=tuple(fill) + (alpha,), anchor="l" + anchor[1])
            x += w_ + track * K
        return total / K

    def wipe(self, cx, cy, r):
        """Paint the bare powder coat (with its grain) back over a disc."""
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], fill=255)
        self.im.paste(self.base, (0, 0), m)
        self.refresh()

    def line(self, pts, w=1.0, fill=INK, alpha=255):
        self.d.line(P(pts), fill=tuple(fill) + (alpha,), width=max(1, int(round(w * K))), joint="curve")

    def disc(self, cx, cy, r, fill, alpha=255):
        self.d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], fill=tuple(fill) + (alpha,))

    def ring(self, cx, cy, r, w, fill, alpha=255):
        self.d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], outline=tuple(fill) + (alpha,),
                       width=max(1, int(round(w * K))))

    def arc(self, cx, cy, r, a0, a1, w, fill):
        """PIL angles: degrees clockwise from 3 o'clock."""
        self.d.arc([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], a0, a1, fill=tuple(fill) + (255,),
                   width=max(1, int(round(w * K))))

    def rect(self, box, fill=None, outline=None, w=1.0, r=0.0):
        self.d.rounded_rectangle([v * K for v in box], radius=r * K, fill=None if fill is None else tuple(fill) + (255,),
                                 outline=None if outline is None else tuple(outline) + (255,), width=max(1, int(round(w * K))))

    def poly(self, pts, fill, alpha=255):
        self.d.polygon(P(pts), fill=tuple(fill) + (alpha,))


# ----------------------------------------------------------------------------------------------------------------
# Ground: satin powder coat (a fine grain and a faint cloud)
# ----------------------------------------------------------------------------------------------------------------
def ground():
    w, h = G.FW * K, G.FH * K
    rng = np.random.default_rng(93)
    grain = (value_noise(w, h, 2, rng) - 0.5) * 0.030 + (value_noise(w, h, 50, rng) - 0.5) * 0.020
    return np.array(POWDER, np.float32)[None, None, :] * (1.0 + grain)[..., None]


# ----------------------------------------------------------------------------------------------------------------
# Masks (blur + threshold: grow / shrink a shape with round corners)
# ----------------------------------------------------------------------------------------------------------------
def grow(mask, r_px):
    if r_px <= 0:
        return mask
    b = mask.filter(ImageFilter.GaussianBlur(r_px * 0.5))
    return b.point(lambda v: 0 if v < 26 else (255 if v > 42 else int((v - 26) * 255 / 16)))


def shrink(mask, r_px):
    b = mask.filter(ImageFilter.GaussianBlur(r_px * 0.62))
    return b.point(lambda v: 255 if v > 236 else max(0, int((v - 218) * 255 / 18)))


def fill_mask(c, mask, col, alpha=1.0):
    ink = Image.new("RGBA", mask.size, tuple(col) + (255,))
    ink.putalpha(mask if alpha >= 1.0 else mask.point(lambda v: int(v * alpha)))
    c.im.alpha_composite(ink)
    c.refresh()


# ----------------------------------------------------------------------------------------------------------------
# The cards
# ----------------------------------------------------------------------------------------------------------------
def cards(c):
    for i, cx in enumerate(G.COLX):
        x0, x1 = cx - G.CARD_HW, cx + G.CARD_HW
        for (y0, y1, upper) in ((G.UP_Y0[i], G.UP_Y1, True), (G.LO_Y0, G.LO_Y1, False)):
            c.rect((x0, y0, x1, y1), outline=LINE, w=G.CARD_W, r=G.CARD_R)
            # the notch: wipe the edge round the button, then bend it round as an arc
            ey = y1 if upper else y0
            c.wipe(cx, G.BTN_Y, G.NOTCH_R + G.CARD_W * 0.5)
            dy = ey - G.BTN_Y
            if upper:           # the edge sits above the button's centre: the arc bends up round the button's top
                half = math.degrees(math.acos(max(-1.0, min(1.0, -dy / G.NOTCH_R))))
                c.arc(cx, G.BTN_Y, G.NOTCH_R, 270 - half, 270 + half, G.CARD_W, LINE)
            else:
                half = math.degrees(math.acos(max(-1.0, min(1.0, dy / G.NOTCH_R))))
                c.arc(cx, G.BTN_Y, G.NOTCH_R, 90 - half, 90 + half, G.CARD_W, LINE)
    # the button's dark well
    for cx in G.COLX:
        c.disc(cx, G.BTN_Y, G.RING_R + 2.2, (196, 192, 184))
        c.disc(cx, G.BTN_Y, G.RING_R + 0.8, (70, 68, 66))


def ticks(c, u, v, n_major=11, minor=True, colour=INK_SOFT):
    for i in range(n_major + (n_major - 1 if minor else 0)):
        frac = i / ((n_major - 1) * (2 if minor else 1))
        a = math.radians(-150 + 300 * frac)
        major = (i % 2 == 0) if minor else True
        r0 = G.TICK_R0 + (0 if major else 1.5)
        r1 = G.TICK_R1 + (1.5 if (i == 0 or frac == 1.0) else 0) - (0 if major else 1.5)
        c.line([(u + r0 * math.sin(a), v - r0 * math.cos(a)), (u + r1 * math.sin(a), v - r1 * math.cos(a))],
               1.6 if major else 1.1, colour)


def tilt_arc(c, u, v, colour=INK_SOFT):
    """TILT's DARK / BRIGHT arc: a line from each end to the top, arrowheads at the ends, the words on the arc."""
    R = G.TICK_R1 + 6.0
    for side in (-1, 1):
        pts = []
        for k in range(33):
            a = math.radians(side * (12 + 110 * k / 32))
            pts.append((u + R * math.sin(a), v - R * math.cos(a)))
        c.line(pts, 1.4, colour)
        ae = math.radians(side * 122)
        tip = (u + R * math.sin(ae), v - R * math.cos(ae))
        tan = (math.cos(ae) * side, math.sin(ae) * side)          # along the arc, away from the top
        nrm = (math.sin(ae), -math.cos(ae))
        s = 4.2
        c.poly([(tip[0] + tan[0] * s * 1.3, tip[1] + tan[1] * s * 1.3),
                (tip[0] + nrm[0] * s * 0.8, tip[1] + nrm[1] * s * 0.8),
                (tip[0] - nrm[0] * s * 0.8, tip[1] - nrm[1] * s * 0.8)], colour)
    c.line([(u, v - G.TICK_R0 - 2), (u, v - R - 5)], 1.6, colour)
    # the words, letter by letter along the arc (outside it)
    f = font(FONT_MONT, 13.0, "Bold")
    for word, centre, side in (("DARK", -66, -1), ("BRIGHT", 66, 1)):
        widths = [c.d.textlength(ch, font=f) / K + 0.9 for ch in word]
        span = sum(widths)
        Rt = R + 7.0
        a = centre - math.degrees(span / 2 / Rt)
        for ch, wch in zip(word, widths):
            am = a + math.degrees(wch / 2 / Rt)
            t = math.radians(am)
            x, y = u + Rt * math.sin(t), v - Rt * math.cos(t)
            tile = Image.new("RGBA", (int(f.size * 1.6), int(f.size * 1.6)), (0, 0, 0, 0))
            ImageDraw.Draw(tile).text((tile.width / 2, tile.height / 2), ch, font=f, fill=tuple(colour) + (255,), anchor="mm")
            tile = tile.rotate(-am, resample=Image.BICUBIC)
            c.im.alpha_composite(tile, (int(x * K - tile.width / 2), int(y * K - tile.height / 2)))
            a += math.degrees(wch / Rt)
        c.refresh()


# ----------------------------------------------------------------------------------------------------------------
# The band: emblem, wordmark, legend
# ----------------------------------------------------------------------------------------------------------------
def emblem(c):
    """Our emblem on a rounded white tile (where the maker's swirl sits): a white beam enters a small prism and fans out
    into the five effect colours, which run on as the grooves of a record."""
    ex, ey = G.EMBLEM_C
    R = G.EMBLEM_R
    big = int(2 * R * K)
    tile = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    s = K
    d.rounded_rectangle([0, 0, big - 1, big - 1], radius=11 * s, fill=(244, 240, 230, 255))
    # the record (up and right of the tile's centre)
    rx, ry, rr = big * 0.635, big * 0.385, R * 0.56 * s
    cols = G.FX_COLS
    # the prism, bottom left, and the white beam into it (drawn grey: the tile is white)
    px, py, ps = big * 0.22, big * 0.76, R * 0.46 * s
    tri = [(px, py - ps * 0.62), (px + ps * 0.60, py + ps * 0.42), (px - ps * 0.60, py + ps * 0.42)]
    d.line([(big * 0.02, py + ps * 0.20), (px - ps * 0.26, py + ps * 0.02)], fill=(150, 146, 140, 255), width=int(2.4 * s))
    # rays: from the prism's right face, fanning out into the record's rim
    for k, col in enumerate(cols):
        t = (k - 2) / 2.0
        a0 = (px + ps * 0.30, py - ps * 0.04 + t * ps * 0.12)
        ang = math.radians(226 - 22 * t)
        tgt = (rx + rr * 0.96 * math.cos(ang), ry - rr * 0.96 * math.sin(ang))
        d.line([a0, tgt], fill=tuple(col) + (255,), width=int(2.6 * s))
    d.ellipse([rx - rr, ry - rr, rx + rr, ry + rr], fill=(20, 19, 20, 255))
    # grooves: five coloured bands, each a few fine rings, the rays run on into them
    for k, col in enumerate(cols):
        r_out = rr * (0.94 - k * 0.125)
        for j in range(3):
            r_ = r_out - j * rr * 0.036
            d.ellipse([rx - r_, ry - r_, rx + r_, ry + r_], outline=tuple(col) + (255,), width=max(1, int(0.75 * s)))
    d.ellipse([rx - rr * 0.24, ry - rr * 0.24, rx + rr * 0.24, ry + rr * 0.24], fill=(244, 240, 230, 255))
    d.ellipse([rx - rr * 0.05, ry - rr * 0.05, rx + rr * 0.05, ry + rr * 0.05], fill=(20, 19, 20, 255))
    d.polygon(tri, fill=(226, 232, 240, 255), outline=(70, 74, 82, 255), width=int(1.2 * s))
    d.line([tri[0], ((tri[1][0] + tri[2][0]) / 2, tri[1][1])], fill=(170, 178, 192, 255), width=int(1.0 * s))
    c.im.alpha_composite(tile, (int((ex - R) * K), int((ey - R) * K)))
    c.refresh()


def wordmark(c, word, x0, cy, size, track):
    """PRISMZ in our own chunky outlined letters: heavy rounded strokes, a white rim, a thin black inline, a white core."""
    w, h = G.FW * K, G.FH * K
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    f = font(FONT_MONT, size, "Black")
    x = x0 * K
    for ch in word:
        d.text((x, cy * K), ch, font=f, fill=255, anchor="lm")
        x += d.textlength(ch, font=f) + track * K
    core = grow(m, 0.9 * K)            # round the corners off
    rim = grow(m, 3.4 * K)
    inline = grow(m, 2.1 * K)
    fill_mask(c, rim, BAND_INK)
    fill_mask(c, inline, BAND)
    fill_mask(c, core, BAND_INK)
    return (x / K) - track


def band(c):
    x0, y0, x1, y1 = G.BAND
    c.rect((x0, y0, x1, y1), fill=BAND, r=G.BAND_R)
    emblem(c)
    right = wordmark(c, "PRISMZ", G.WORD_X + 3.0, G.WORD_Y - 2.0, 44.0, 0.6)
    sub_w = right - G.WORD_X
    c.text((G.WORD_X, G.SUB_Y), "FOUR-MODULE CONSOLE", 18.0, BAND_INK, FONT_MED, track=1.4, anchor="lm")
    _ = sub_w
    # the legend: words right-aligned, a hairline, four dots (filled = the function key)
    for i, (word, dots) in enumerate(G.LEGEND):
        y = G.LEGEND_Y0 + i * G.LEGEND_DY
        c.text((G.LEGEND_X, y), word, 17.5, BAND_INK, FONT_MONT, "Bold", track=0.3, anchor="rm")
        for k, on in enumerate(dots):
            dx = G.DOTS_X0 + k * G.DOTS_DX
            if on:
                c.disc(dx, y, 5.0, BAND_INK)
            else:
                c.ring(dx, y, 4.4, 1.5, BAND_INK)
    lx = (G.LEGEND_X + G.DOTS_X0) / 2.0 + 2.0
    c.line([(lx, G.LEGEND_Y0 - 9), (lx, G.LEGEND_Y0 + 3 * G.LEGEND_DY + 9)], 1.2, (150, 148, 144))


# ----------------------------------------------------------------------------------------------------------------
def paint(mode="primary"):
    """mode "primary": the CONSOLE print; "second": secondary names lit teal, primary names dimmed."""
    c = Canvas(ground())
    cards(c)
    second = mode == "second"
    bold_col = DIMMED if second else INK
    sub_col = TEAL if second else INK_SOFT
    for k, (u, v, cap, name, sub) in G.KNOBS.items():
        ticks(c, u, v)
        if k == "Tilt":
            tilt_arc(c, u, v)
        c.text((u, v + G.LABEL_DY), name, 20.0, bold_col, FONT_MONT, "Bold", track=0.6)
        c.text((u, v + G.SUB_DY), sub, 18.0, sub_col, FONT_SEMI, track=0.7)
    # the lower cards: module name, a rule, five coloured squares and names
    for i, cx in enumerate(G.COLX):
        c.text((cx, G.TITLE_Y), G.MODULES[i], 17.6, INK, FONT_MONT, "ExtraBold", track=0.5)
        c.line([(cx - G.CARD_HW, G.RULE_Y), (cx + G.CARD_HW, G.RULE_Y)], 1.3, LINE)
        for j, (word, col) in enumerate(zip(G.EFFECTS[i], G.FX_COLS)):
            y = G.LIST_Y0 + j * G.LIST_DY
            sx = cx + G.SQ_DX
            c.rect((sx, y - G.SQ / 2, sx + G.SQ, y + G.SQ / 2), fill=tuple(int(v * 0.92 + 8) for v in col), r=1.2)
            c.text((cx + G.NAME_DX, y + 0.6), word, 18.0, INK, FONT_SEMI, track=0.4, anchor="lm")
    band(c)
    # footswitch names; the circles are the lamps (the 3D bake sets a lamp dome in each)
    lu, lv = G.LAMPS["tap"]
    c.ring(lu, lv, G.LAMP_R + 1.0, 1.4, INK)
    c.text((lu + 11, lv + 0.6), "TAP", 19.0, INK, FONT_MONT, "ExtraBold", track=0.6, anchor="lm")
    c.text((lu + 11, lv + 21), "TEMPO", 18.0, INK_SOFT, FONT_SEMI, track=1.0, anchor="lm")
    bu, bv = G.LAMPS["bypass"]
    c.ring(bu, bv, G.LAMP_R + 1.0, 1.4, INK)
    c.text((bu - 11, bv + 0.6), "BYPASS", 19.0, INK, FONT_MONT, "ExtraBold", track=0.6, anchor="rm")
    # the LED bar windows: a dark frame round each (the frosted window stands in it)
    for bx, by in G.BARS:
        c.rect((bx - 2.2, by - 2.2, bx + G.BAR_W + 2.2, G.BAR_Y1 + 2.2), fill=(70, 68, 66), r=3.2)
    # the Greasy.wtf mark, printed in the dark ink, under the bars
    mw = G.MARK_W * K
    gc_mark.stamp(c.im, G.MARK_C[0] * K - mw / 2, G.MARK_C[1] * K - mw / gc_mark.ASPECT / 2, mw, INK)
    c.refresh()
    return c.im.convert("RGB")


def gloss_mask():
    """White where the print is glossy (the black band), black elsewhere."""
    m = Image.new("L", (G.FW * K, G.FH * K), 0)
    x0, y0, x1, y1 = G.BAND
    ImageDraw.Draw(m).rounded_rectangle([x0 * K, y0 * K, x1 * K, y1 * K], radius=G.BAND_R * K, fill=255)
    return m


if __name__ == "__main__":
    out_dir = os.path.join(HERE, "chassis")
    os.makedirs(out_dir, exist_ok=True)
    im = paint()
    im.save(os.path.join(out_dir, "face.png"), optimize=True)
    paint("second").save(os.path.join(out_dir, "face_second.png"), optimize=True)
    gloss_mask().resize((G.FW, G.FH), Image.LANCZOS).save(os.path.join(out_dir, "face_gloss.png"), optimize=True)
    im.resize((G.FW * 2, G.FH * 2), Image.LANCZOS).save(os.path.join(out_dir, "face_look.png"))
    print("face_paint: %dx%d -> %s" % (im.width, im.height, os.path.join(out_dir, "face.png")))
