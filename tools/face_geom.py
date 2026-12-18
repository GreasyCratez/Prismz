"""Prismz face geometry, shared by the print (face_paint.py), the 3D bake (render_pedal.py) and the skin (make_skin.py).
No dependencies.

Face units = pixels of the flat print at K = 1: 600 wide x 700 tall (a portrait die-cast box, 5.2 x 6.07 in), origin top
left. Positions were measured off the straight-on panel drawing (briefs/Prismz-ref/photo_front.jpg, 755 x 872, scale
0.795 face units per photo pixel) and then nudged so the lettering reaches the MPC screen's 15 px minimum: four outlined
column cards (a knob over an AMOUNT knob, the round module button in a notch between the cards, the module's card of
five coloured effects), the black logo band, then the TAP footswitch, four LED bars and the BYPASS footswitch.
The drawing is ours.
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 600, 700
PED_W = 5.2                           # inches across
PED_L = PED_W * FH / FW               # 6.07 deep
PED_H = 1.55                          # box height
UNIT = PED_W / FW                     # inches per face unit
CX = FW / 2.0

MODULES = ["CHARACTER", "MOVEMENT", "DIFFUSION", "TEXTURE"]
COLX = (84.0, 228.0, 372.0, 516.0)    # column centres
CARD_HW = 67.0                        # half a card's width
CARD_R = 11.0                         # card corner radius
CARD_W = 2.2                          # card outline width
UP_Y0 = (16.0, 16.0, 16.0, 162.0)     # upper cards' tops (TEXTURE's card holds only its AMOUNT: MIX stands on the bare face)
UP_Y1 = 306.0
LO_Y0, LO_Y1 = 322.0, 488.0           # lower (effect list) cards
BTN_Y = 314.0                         # module buttons, in the notch between the two cards
BTN_R = 15.5                          # the grey button
RING_R = 20.5                         # its light ring (outer radius)
NOTCH_R = 27.0                        # the cards' cut-outs round the button

ROW1, ROW2 = 82.0, 214.0              # knob centre lines
KNOB_R = 30.0                         # knurled skirt radius
CAP_R = 26.5                          # the glossy coloured cap
TICK_R0, TICK_R1 = 36.0, 42.0         # printed tick ring
LABEL_DY, SUB_DY = 51.0, 70.0         # bold label and grey secondary label, below the knob centre

# knob name -> (u, v, cap colour name, bold label, secondary label)
KNOBS = {
    "Tilt": (COLX[0], ROW1, "char", "TILT", "SENSITIVITY"),
    "CharAmt": (COLX[0], ROW2, "char", "AMOUNT", "EFFECT VOL"),
    "Rate": (COLX[1], ROW1, "move", "RATE", "DRIFT"),
    "MoveAmt": (COLX[1], ROW2, "move", "AMOUNT", "EFFECT VOL"),
    "Time": (COLX[2], ROW1, "diff", "TIME", "DRIFT"),
    "DiffAmt": (COLX[2], ROW2, "diff", "AMOUNT", "EFFECT VOL"),
    "Mix": (COLX[3], ROW1, "mix", "MIX", "OUTPUT LEVEL"),
    "TexAmt": (COLX[3], ROW2, "tex", "AMOUNT", "EFFECT VOL"),
}
# cap colours (sRGB), sampled from the product photo and calmed a little
CAPS = {"char": (238, 84, 44), "move": (246, 196, 40), "diff": (56, 182, 72), "mix": (226, 228, 230), "tex": (84, 200, 236)}
MOD_CAP = ["char", "move", "diff", "tex"]

# the five effect colours (squares, module rings, our record's grooves)
FX_COLS = [(220, 48, 44), (240, 168, 32), (46, 160, 70), (50, 176, 226), (126, 72, 186)]
EFFECTS = [["DRIVE", "SWEETEN", "FUZZ", "HOWL", "SWELL"],
           ["DOUBLER", "VIBRATO", "PHASER", "TREMOLO", "PITCH"],
           ["CASCADE", "REELS", "SPACE", "COLLAGE", "REVERSE"],
           ["FILTER", "SQUASH", "CASSETTE", "BROKEN", "INTERFERE"]]
TITLE_Y = 347.0                       # module name in the lower card
RULE_Y = 364.0                        # the line under it
LIST_Y0, LIST_DY = 383.0, 21.0        # effect rows
SQ = 11.0                             # coloured square side
SQ_DX = -57.0                         # square's left edge from the column centre
NAME_DX = -41.0                       # name's left edge

# the black logo band
BAND = (18.0, 498.0, 582.0, 584.0)
BAND_R = 9.0
EMBLEM_C, EMBLEM_R = (64.0, 541.0), 35.0
WORD_X, WORD_Y = 112.0, 530.0         # wordmark: left edge, centre line
SUB_Y = 566.0
LEGEND_X = 488.0                      # right edge of the legend words
LEGEND_Y0, LEGEND_DY = 513.0, 19.0
DOTS_X0, DOTS_DX = 509.0, 18.0        # four dots per row
LEGEND = [("SECONDARY", (0, 1, 0, 0)), ("SETUP", (0, 0, 1, 0)), ("GESTURE", (0, 0, 1, 0)), ("BENT", (0, 0, 0, 1))]   # dot = the function key

# footswitches (TAP, BYPASS), their lamps and the LED bars
FS = {"Tap": (84.0, 638.0), "Bypass": (516.0, 638.0)}
FS_ROT = {"Tap": 4.0, "Bypass": 12.0}
LAMPS = {"tap": (142.0, 627.0), "bypass": (458.0, 638.0)}     # the printed circles of "o TAP" and "BYPASS o"
LAMP_R = 5.6
BAR_W, BAR_GAP = 23.0, 6.5
BAR_Y0, BAR_Y1 = 606.0, 654.0
BARS = [(300.0 - 2 * BAR_W - 1.5 * BAR_GAP + i * (BAR_W + BAR_GAP), BAR_Y0) for i in range(4)]   # (left, top)
MARK_C, MARK_W = (300.0, 677.0), 92.0  # the Greasy.wtf mark, where the maker's name sits under the bars


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
