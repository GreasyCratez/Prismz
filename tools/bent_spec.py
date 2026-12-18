"""bent_spec.py - Prismz's BENT page: the four-module console's DSP board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Prismz's board).

The board is a small 32-bit floating-point DSP box: the DSP chip (crystal Y1) runs the four modules, an SDRAM holds the
delay, loop and capture memory, a stereo codec turns the audio to numbers and back, an MCU scans the knobs, the four
module buttons and the LED bars, a dual op-amp buffers the output. The bends:
  LOOP     a wire from the output buffer back to the input    -> the console feeds itself (only while you play)
  CLOCK    a cap pulled on the codec's word clock              -> the sample clock wanders: the whole console warbles
  BITS     two codec data lines lifted                         -> the converter drops bits: grit on everything
  STUTTER  an SDRAM address line tapped                        -> the memory repeats little slices
  BUS      the MCU's knob bus shorted into the DSP's           -> knob reads leak into the audio: zipper steps
  XTALK    the left and right lanes bridged with a resistor    -> the two channels bleed into each other
  ROUTE    three taped jumpers on the module bus               -> Stock, Reverse (modules run backwards), Parallel
  BEND     the toggle that switches all of it in (down = the stock pedal)
Black solder mask, our prism-and-record emblem in the copper, REV GC-93.

Q-Links in COLUMNS (the house direction): left column (bank 1) Loop, Clock, Bits, Stutter; right column (bank 2) Bus,
Xtalk, Route, BEND. The two-column layout and the prism mascot are registered here at import, so bent_board.py stays
identical to the master.
"""

import math

import bent_board as bb

# ---- Isotopez's own mascot (added to the shared board's tables at import)
_mascot_mask = bb.mascot_mask


def _prism_mask(kind, x, y, s=1.0):
    """A record inside a ring, a small prism at its left sending five rays into the grooves."""
    if kind != "prism":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    K = bb.K
    cx, cy = x + 170 * s, y + 100 * s

    def ell(r, fill, ox=0.0):
        d.ellipse([(cx + ox - r * s) * K, (cy - r * s) * K, (cx + ox + r * s) * K, (cy + r * s) * K], fill=fill)

    ell(66, 255)
    ell(60, 0)
    for r in (54, 46, 38, 30):
        ell(r, 255)
        ell(r - 4, 0)
    ell(14, 255)
    ell(4, 0)
    px, py = cx - 128 * s, cy + 20 * s
    tri = [(px, py - 34 * s), (px + 30 * s, py + 20 * s), (px - 30 * s, py + 20 * s)]
    d.polygon([(a * K, b * K) for a, b in tri], fill=255)
    for k in range(5):
        d.line([((px + 16 * s) * K, (py - 2 * s + k * 3 * s) * K), ((cx - 50 * s) * K, (cy - 26 * s + k * 13 * s) * K)],
               fill=255, width=int(3 * s * K))
    return m, [], [(cx, cy, 3.0 * s)]


bb.mascot_mask = _prism_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


_control_layout = bb.control_layout


def _layout_48(ctl, row, col):
    """The CORE segments at 50 px tall (the shared board draws them 40 px, under the 48 px touch minimum)."""
    out = _control_layout(ctl, row, col)
    for wd in out:
        if wd["kind"] == "bseg":
            wd["y"] -= 3
            wd["h"] = 50
    return out


bb.control_layout = _layout_48


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
DSP = (520, 120)         # the floating-point DSP: the four modules
XTAL = (680, 120)        # its crystal
SDRAM = (520, 240)       # delay / loop / capture memory (STUTTER on an address line)
CODEC = (760, 230)       # the stereo codec (CLOCK on its word clock, BITS on its data lines)
MCU = (420, 350)         # knobs, module buttons, LED bars (BUS shorts its bus into the DSP's)
AMP = (640, 350)         # the dual output op-amp (LOOP takes its output back to the input)
REG = (780, 350)         # the regulator
WCAP = (840, 150)        # the word-clock cap (CLOCK): pulled
XRES = (420, 470)        # the bridging resistor (XTALK)


def parts(d, lyr):
    _ = lyr
    bb.dip(d, DSP[0], DSP[1], 14, 150, 52, ["FP DSP", "4 MODULES"], print_size=14)
    bb.silk_text(d, (DSP[0] - 98, DSP[1] - 14), "U1", 14)
    bb.crystal(d, XTAL[0], XTAL[1], "24.576")
    bb.silk_text(d, (XTAL[0] - 30, XTAL[1] - 34), "Y1", 13)
    bb.dip(d, SDRAM[0], SDRAM[1], 14, 150, 44, ["SDRAM", "64M"], print_size=13)
    bb.silk_text(d, (SDRAM[0] - 98, SDRAM[1] - 14), "U2", 14)
    bb.dip(d, CODEC[0], CODEC[1], 8, 96, 40, ["CODEC", "STEREO"], print_size=12)
    bb.silk_text(d, (CODEC[0] + 56, CODEC[1] - 14), "U3", 14)
    bb.dip(d, MCU[0], MCU[1], 8, 110, 40, ["MCU", "KNOBS"], print_size=12)
    bb.silk_text(d, (MCU[0] - 74, MCU[1] - 8), "U4", 13)
    bb.dip(d, AMP[0], AMP[1], 8, 80, 36, ["OP AMP"], print_size=12)
    bb.silk_text(d, (AMP[0] + 48, AMP[1] - 6), "U5", 13)
    bb.electrolytic(d, REG[0], REG[1], 20, "220u", col=(30, 30, 34))
    bb.silk_text(d, (REG[0] + 26, REG[1] - 18), "3V3", 12)
    bb.ceramic(d, WCAP[0], WCAP[1], 8, "222")
    bb.silk_text(d, (WCAP[0] - 18, WCAP[1] + 16), "WCLK", 12)
    bb.resistor(d, XRES[0], XRES[0] + 70, XRES[1])
    bb.silk_text(d, (XRES[0] + 4, XRES[1] + 16), "L-R", 12)


def on_tape(d, lyr):
    _ = lyr
    # ROUTE: three taped jumpers on the module bus (Stock, Reverse, Parallel)
    for x, label, col in ((640, "STK", (30, 60, 140)), (724, "REV", (220, 110, 40)), (808, "PAR", (200, 60, 50))):
        bb.film_box(d, x, 540, 46, 24, label, col)
        bb.leads(d, (x - 12, 552), (x - 16, 564), 2)
        bb.leads(d, (x + 12, 552), (x + 16, 564), 2)


PRODUCT = "Prismz"
TABS = ["CONSOLE", "SECOND", "SETUP", "BENT"]
ACTIVE = 3
DEMO = {"Loop": (0.2, "20 %"), "Clock": (0.3, "30 %"), "Bits": (0.0, "Off"), "Stutter": (0.25, "25 %"),
        "Bus": (0.0, "Off"), "Xtalk": (0.4, "40 %"), "Route": (0, ""), "Bend": (1, "")}

SPEC = dict(
    mask="black",
    title="PRISMZ",
    rev="REV GC-93",
    mascot=("prism", 600, 380, 0.62),
    seed=93,
    top=[
        dict(kind="knob", param="Loop", name="Loop", pad_dx=LPAD, to=(AMP[0] - 40, AMP[1] + 12),
             path=bb.route_hv(lpad(0), (AMP[0] - 40, AMP[1] + 12))),
        dict(kind="knob", param="Clock", name="Clock", pad_dx=LPAD, to=(WCAP[0] - 10, WCAP[1] + 6),
             path=bb.route_hv(lpad(1), (WCAP[0] - 10, WCAP[1] + 6))),
        dict(kind="knob", param="Bits", name="Bits", pad_dx=LPAD, to=(CODEC[0] - 44, CODEC[1] + 14),
             path=bb.route_hv(lpad(2), (CODEC[0] - 44, CODEC[1] + 14))),
        dict(kind="knob", param="Stutter", name="Stutter", pad_dx=LPAD, to=(SDRAM[0] - 70, SDRAM[1] + 14),
             path=bb.route_hv(lpad(3), (SDRAM[0] - 70, SDRAM[1] + 14))),
    ],
    bottom=[
        dict(kind="knob", param="Bus", name="Bus", pad_dx=RPAD, to=(MCU[0] + 50, MCU[1] + 8),
             path=bb.route_hv(rpad(0), (MCU[0] + 50, MCU[1] + 8))),
        dict(kind="knob", param="Xtalk", name="Xtalk", pad_dx=RPAD, to=(XRES[0] + 70, XRES[1]),
             path=bb.route_hv(rpad(1), (XRES[0] + 70, XRES[1]))),
        dict(kind="seg", param="Route", name="Route", options=["Stock", "Reverse", "Parallel"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(DSP[0] + 82, DSP[1]), (XTAL[0] - 30, XTAL[1])],
        [(DSP[0] + 40, DSP[1] + 28), (DSP[0] + 40, SDRAM[1] - 24)],
        [(CODEC[0] - 50, CODEC[1] - 8), (640, CODEC[1] - 8), (640, DSP[1] + 14), (DSP[0] + 82, DSP[1] + 14)],
        [(MCU[0] + 58, MCU[1]), (560, MCU[1]), (560, SDRAM[1] + 24)],
        [(AMP[0] + 42, AMP[1]), (REG[0] - 22, AMP[1])],
        [(CODEC[0], CODEC[1] + 22), (CODEC[0], AMP[1] - 30), (AMP[0], AMP[1] - 30), (AMP[0], AMP[1] - 20)],
    ],
    parts=parts,
    tape=[(724, 544, 262, 46, 0.8, 90), (REG[0] + 10, REG[1] + 30, 84, 24, -4.0, 18)],
    on_tape=on_tape,
    wires=[
        ((AMP[0] + 30, AMP[1] + 16), (600, 430), (440, 430), (MCU[0] - 40, MCU[1] + 20), (240, 200, 40)),        # LOOP: output to input
        ((CODEC[0] - 30, CODEC[1] + 22), (700, 300), (600, 300), (SDRAM[0] + 60, SDRAM[1] + 22), (226, 60, 60)),  # BITS / STUTTER
        ((MCU[0] + 40, MCU[1] - 20), (470, 290), (430, 180), (DSP[0] - 70, DSP[1] + 20), (236, 236, 236)),        # BUS
    ],
    leads=[],
    glue=[(WCAP[0], WCAP[1], 24, 20), (XRES[0] + 35, XRES[1], 44, 20)],
    kapton=[(SDRAM[0] + 30, SDRAM[1] + 34, 56, 14, 6, 21)],
    notes=[
        (828, 182, "clock cap pulled", 18, -3),
        (820, 262, "bits lifted", 19, 3),
        (606, 292, "ram address tapped", 19, 2),
        (336, 282, "knob bus shorted", 19, -2),
        (500, 378, "output into input", 19, -3),
        (470, 490, "left meets right", 19, -2),
        (430, 536, "module bus jumpers", 19, -3, bb.PAINT_RED),
        (866, 566, "all colours at once", 20, -5),
    ],
    arrows=[],
    skulls=[(1150, 120, 10)],
    stars=[(372, 52), (944, 440)],
    tag=(856, 330),
    legend=(360, 570),
)
