# Prismz: design notes

GreasyCratez recreation of the **Hologram Electronics Chroma Console** (firmware 1.04 manual). Started 2026-12-18 from
the user's ask: "research it, understand it, document it, plan it, execute it ... make this thing look beautiful as
the original pedal". Brief: `briefs/Prismz-brief.md`. Name unconfirmed by the user.

## Sources

- `briefs/Prismz-ref/manual.pdf` (+ `manual.txt`, extracted): the official manual, firmware V1.04. Every control,
  the 20 effects, SECONDARY / GESTURE / CAPTURE / FX SETUP / GLOBAL menus, the MIDI chart.
- `briefs/Prismz-ref/photo_front.jpg`: the manual's straight-on panel drawing (the photo gate);
  `photo_cover.png`: the manual's product photo (materials, colours). Neither is copied into the plugin.
- Tone3000, 2026-12-18: nothing under "chroma console" or "hologram" (checked in the browser; a time-varying
  multi-effect cannot be captured anyway). The DSP is voiced from the manual's descriptions.

## What the pedal does, and what we did with each part

| Pedal | Prismz | Notes |
|---|---|---|
| 4 modules × 5 effects, in series | same, `src/prz_modules.h` | every effect is our own algorithm from the manual's description |
| TILT / RATE / TIME / MIX + 4 AMOUNT knobs | same, params 1, 2, 5, 6, 9, 10, 13, 14 | values 0..1 = the pedal's CC 0..127 (docs/CC-MAP.md) |
| Module button: tap = next effect, hold = bypass module | an effect choice + an On switch per module | a touch screen has no "hold"; the face's effect list is tappable |
| SECONDARY (A + B): SENSITIVITY, DRIFT ×2, EFFECT VOL ×4, OUTPUT LEVEL | same, params 19-25 and 0 | OUTPUT LEVEL is param 0 (the host nudges it on load: harmless) |
| Calibration (4 headroom levels, automatic or manual) | Headroom choice, manual only | the MPC's levels are line level: default High |
| GESTURE (C + D): record primary knob moves, loop them, tempo scales them | same (`Prismz.cpp` `gestures()`) | 100 values a second, up to 60 s a knob; saved with the project; moving a recorded knob erases it (manual p. 25) |
| CAPTURE (hold TAP): sustainer / looper up to 30 s, pre or post FX | Capture Stop / Rec / Play + Cap Route | short takes (< 1.6 s, our reading) = two Hann-windowed heads (pad), longer = loop with a 20 ms seam crossfade; 16-bit stereo buffer, 30 s at 48 kHz |
| TAP footswitch, MIDI clock sync | TAP key + Sync Free / Tap / MPC | synced RATE / TIME pick note divisions (our table: `kLfoBeats`, `kDelayBeats`) |
| BYPASS footswitch, DUAL BYPASS per module | Bypass + four DB switches | all four on (default) = whole pedal; bypass is the input bit for bit |
| Bypass mode: buffered / buffered with trails / true | Trails switch | true bypass has no meaning in software |
| FX SETUP module routing (tap buttons in order) | Order: 24 choices "C-M-D-T" ... | |
| FILTER style TILT / LPF / HPF | Filter Style | |
| 80 user presets in 4 banks | the MPC's programs / presets | 21 factory programs (`src/prz_programs.h`) |
| Expression pedal, MIDI in/out/thru, USB | none | the MPC owns MIDI; Q-Links and MIDI Learn reach every parameter |
| Gentle soft clip near headroom | soft knee from 0.85, ceiling 0.97 | |

## DSP, effect by effect (our readings)

All levels are set so a typical track at defaults comes out within about ±2 dB of the input (level_check, wet_check).

**CHARACTER** (TILT = ±12 dB tilt EQ around 800 Hz before every effect; SENSITIVITY × Headroom = the drive into the
effect, ±12 dB × {+6, +3, 0, −4 dB}):
Drive: asymmetric rational tanh, up to +34 dB, make-up referenced to a 0.2 peak, a top-cut that closes with AMOUNT.
Sweeten: feed-forward compressor (1:1 → 4:1) with a little saturation and up to +2.5 dB make-up.
Fuzz: TILT moves the input coupling (50-700 Hz high pass: the transients), the bias (sputter at both ends) and the
top cut (2.2-7.5 kHz). Howl: a resonant SVF (Q 1.5-10.5) whose cutoff jumps with each note's envelope, TILT from the
low pass (smooth) to the band pass (stabs), into a tanh fuzz. Swell: onset detector (fast vs slow envelope) ducks and
re-swells each new note; AMOUNT = attack 40 ms-2.2 s and decay 0.15-3.5 s; SENSITIVITY = the trigger threshold.

**MOVEMENT**: Doubler: two re-takes of the mono sum (11-115 ms, the right 1.31× longer), slow random drift; DRIFT
adds momentary pitch bursts. Vibrato: a modulated delay, 0.1-12 Hz, ±4.2 ms; DRIFT morphs the sine into a random
warble and phase-offsets the right side. Phaser: 2 to 12 one-pole all-pass stages as AMOUNT rises, feedback, 0.04-8 Hz;
DRIFT roughens the sweep. Tremolo: a sine pushed towards a square by AMOUNT (depth and shape together), 0.6-14 Hz;
DRIFT varies rate and depth. Pitch: a two-head crossfading delay-line shifter (55 ms grains), −12 .. +12 semitones,
unison in the centre; AMOUNT = wet (equal power); DRIFT = sample-and-hold and bit loss on the wet plus unsteadiness.

**DIFFUSION** (EFFECT VOL scales the wet only): Cascade: 45-600 ms, dark loop (2.3 → 1.1 kHz), feedback to 1.12
through a soft clip (it runs away pleasingly at the top), TIME glides like a BBD. Reels: 55-650 ms, bright loop,
tape saturation, wow and flutter; DRIFT adds dropouts and darkens the repeats. Space: an 8-line feedback delay network
behind four all-pass diffusers a side; TIME blends size 0.32-1.5×, decay 0.35-18 s and damping 2.6-8.8 kHz (chamber to
cloud); AMOUNT = wet/dry; DRIFT modulates four lines; outputs tapped before the mixing matrix with alternating signs
(balanced, no DC). Collage: a looping delay (30 ms-2 s) whose read head chases TIME at half to double speed, so knob
moves bend the pitch and the bends go round in the feedback; DRIFT throws in double-speed replays. Reverse: two
backwards heads under Hann windows, 0.55 s grains (one beat when synced), speed 0.5-2× from TIME, AMOUNT = wet/dry.

**TEXTURE**: Filter: TPT state-variable, LPF 180 Hz-open, Tilt (LP left, open centre, HP right), HPF open-4.2 kHz.
Squash: 2:1 → 14:1 compressor, threshold falling with AMOUNT, auto make-up (capped +12 dB), overdrive in the top
quarter. Cassette: wow, flutter, saturation, low pass 16 → 3.6 kHz, hiss that follows the signal; past 70 % tape slips
and level dips. Broken: a motor that sags (a delay that stretches then snaps back: pitch drops), amplitude and
frequency wobble; AMOUNT = how deep and how often. Interference: static and crackle that follow the signal, then
dropouts, then a telephone band with 8 kHz sample-and-hold, then a heterodyne whistle and ring-mod.

**Engine** (`src/prz_engine.h`): 32-frame control blocks; every module crossfades 8 ms between its input and its
effect, so an effect switch, a module button or a reorder never clicks (an effect change fades out, resets, fades in).

## BENT (GC-93)

Loop: the output back into the input, high passed, soft clipped and gated by the input's envelope (so it blooms while
you play, then dies). Clock: a drifting delay on the whole chain (the DSP clock's crystal swapped for an RC). Bits:
bit loss and sample-and-hold. Stutter: the last moment repeats in 60-180 ms slices. Bus: tanh drive between modules.
Xtalk: left and right bridged with a radio whine following the signal. Route: Stock / Reverse (the modules run
backwards) / Parallel (every module hears the input; outputs averaged). Bend off = bit-identical (tested).

## Verification (2026-12-18, on the PC only)

`tests/dsp_test.cpp`: bypass bit-exact, dual bypass, Bend Off bit-identical, modules off / MIX 0 clean, all 20 effects
alone (finite, alive, level), Cascade echo time, Pitch ±12 measured with Goertzel, Capture loop / pad / stop and its
lamp, Tap = 120 BPM and Tap sync, Gesture loops / erased by a hand / ERASE / saved and restored, switching effects and
all 24 orders mid-note, every program's level and peak, silence, lamps, CPU. `tests/stress_test.cpp` (gc_stress.h):
0 failures, 0 warnings. level_check: programs −4.7 .. +2.1 dB. wet_check: 0 FAIL; WARNs are the drive / compressor
programs lifting a −24 dB input (expected) and the swell's bloom. Not heard, not seen on an MPC.

## Pages

CONSOLE (the pedal + deck), SECOND (the A + B layer on the same pedal), SETUP (Capture, Gesture, Tempo, Routing, Dual
Bypass), BENT. Q-Links in vertical columns of four, one per module, as the pedal's own columns.

## Face

3D pedal route (handbook `pedal-3d-process.md`), built 2026-12-18: `tools/face_geom.py` (positions, measured off
`briefs/Prismz-ref/photo_front.jpg` at 0.795 face units per photo pixel), `face_paint.py` (the flat print, plus the
SECOND page's print and the band's gloss mask), `render_pedal.py` / `render_deck.py` (Blender 5.1 bakes, checked in to
`tools/chassis/`), `make_skin.py` (plate, live parts, deck pages). Everything drawn from code; nothing of the maker's
photo or artwork is in the plugin. Four look-and-fix rounds against the photo (`face_compare.py`).

| Part | Real pedal | Ours |
|---|---|---|
| Enclosure | portrait die-cast box, warm off-white powder coat | same: 5.2 x 6.07 in box, (226, 222, 212) satin powder, rounded die-cast edges, jacks in the side walls |
| Column cards | four outlined rounded cards, a notch round each module button | same layout; outline dark grey; the notch is an arc of the card edge round the button |
| Knobs | black knurled skirt, glossy coloured cap (orange-red, yellow, green, white, cyan), white pointer | real geometry: 44-flute black skirt, glossy cap in the same five colours; the pointer is a white line across the cap edge and down the skirt (a dark edge on the white and yellow caps) |
| Tick rings / TILT arc | printed ticks, DARK / BRIGHT arc with arrows | same, drawn by us |
| Labels | bold name + grey secondary name, small | same order and inks, set larger (Montserrat Bold / Barlow SemiCondensed) so they reach 15 px on the MPC screen |
| Module buttons | round grey button, a ring lit in the effect's colour | grey dome in a milky ring; the ring is the module lamp (off, effect colour, + white rim for a gesture) |
| Effect lists | module name, rule, five names behind red / amber / green / cyan / purple squares | same; the selected effect's square is lit and its row tinted (live) |
| Black band | maker's swirl emblem, CHROMA CONSOLE wordmark, MULTI-EFFECTOR, legend of button combos | **spin**: a prism splitting a white beam into the five effect colours, which become the grooves of a record (on a white tile like theirs); PRISMZ in our own chunky outlined letters; FOUR-MODULE CONSOLE; our page legend SECONDARY / SETUP / GESTURE / BENT with a dot on each page's function key. Glossy in the render |
| Footswitches | chrome hex-nut footswitches, red arrows, TAP / CAPTURE, BYPASS / PRESETS | chrome hex nut + plunger; "o TAP / TEMPO" and "BYPASS o", the circles are live lamps; no arrows, no PRESETS (MPC programs replace presets) |
| LED bars | four tall windows between the footswitches, maker's name under them | four frosted windows, lit together by the capture lamp (red rec, blue sustain, green loop); the Greasy.wtf mark (`gc_mark`) under them in the dark ink |

The spin, one idea: a prism splits light into a record (the five effect colours as grooves).

What still differs, and why:
- Lettering is bigger and a little heavier than the real print, and INTERFERENCE is printed INTERFERE (the plugin's own
  choice name): at the real size the list and secondary names would be 9 to 11 px on the screen. DARK / BRIGHT stay
  small (about 11 px), as a printed scale.
- The wordmark is one line (PRISMZ) where theirs is two (CHROMA / CONSOLE).
- The pedal is seen from slightly in front and to the left, so the knobs stand up and cover a little of the tick ring
  above them; the right wall shows.
- On the pedal, the effect list is one touch area (tap = that module's Q-Link column, drag = pick, double tap = the
  value overlay), not five buttons: the rows are 18 px apart, under the 48 px touch minimum. The deck's EFFECT
  selector (a five-station knob) picks too.
- Behind everything (0.1.1): an oiled butcher-block desk, ours, drawn from code (see "Desk and margins" below).
  0.1.0 had soft out-of-focus colour blobs there, after the product photo's backdrop.

Pages: CONSOLE (pedal + deck, Q-Link columns CHARACTER / MOVEMENT / DIFFUSION / TEXTURE), SECOND (the same pedal with
the teal secondary names lit and the primary names dimmed, pointers on the secondaries; deck Sensitivity / Char Vol /
Headroom, Move Drift / Move Vol, Diff Drift / Diff Vol, Output / Tex Vol / Filter Style), SETUP (full-width deck:
CAPTURE, TEMPO, ROUTING, DUAL BYPASS, notes under or inside short columns, the Greasy.wtf mark), BENT (GC-93, the DSP
board: Loop, Clock, Bits, Stutter / Bus, Xtalk, Route, Bend).

## Desk and margins (0.1.1, 2026-12-18)

The user's note on 0.1.0: he likes it, but everything was tight to the screen's edges and to the deck beside the pedal,
and he asked for "a bit more room to breathe" with a "solid high detail textured wood butcher block desk behind it",
subtle. What changed (art and layout only; parameters, Q-Link order and DSP untouched):

- **The desk**: `tools/desk_wood.py` draws an edge-grain butcher block at 192 px per inch (0.72 in staves running left
  to right, pieces 3 to 9 in long butted end to end, each with its own tone, straight grain, wandering growth lines,
  the odd cathedral piece, open pores, dark glue lines) as `chassis/desk_albedo.png` + `desk_height.png`.
  `render_pedal.py` puts it on the table under the pedal's own lights (matt oil finish: roughness 0.50 to 0.68, a 0.10
  coat, the relief as bump) and `--desk` bakes `chassis/desk.png`, the background of CONSOLE, SECOND and SETUP. Under
  the pedal the same wood is the shadow catcher, so the plate carries the pedal's real shadow and the wood's bounce.
- **The pedal** is rendered a little further away (camera distance 26 -> 27.4, 95 % of its old size) and moved in:
  about 22 px of wood on its left, 31 to 34 px above and below. Its print is 5 % smaller for it (the list and
  secondary names are about 14 px).
- **The deck** has `MARGIN` = 26 px of wood above, below and to its right and `GAP` = 22 px between it and the
  pedal's jacks; its cards stand 10 to 12 px inside its edge (they were 6). It is drawn as a sheet with thickness (lit
  top-left edge, shaded bottom-right edge, a tight contact shadow and a wide soft one, thrown right and down like the
  pedal's). The pedal plate is laid on last, so its shadow crosses the deck's near edge. Cells: 152 px wide (were 160).
- **SETUP**: the same 26 px margin round the full-width panel; cells 276 x 112 (were 284 x 120), knobs 66 px (were 76).
- **Captions that only repeated their neighbour are gone**: CHAR ON / MOVE ON / DIFF ON / TEX ON under the CONSOLE
  switches (the card is headed CHARACTER and the switch says ON), CAPTURE under STOP / REC / PLAY, TAP under the TAP
  key. The transport keys grew to fill the freed space (80 x 84 px).
- BENT is the family's full-bleed board and is unchanged.

Open question for the user: what he meant by "the redundant front menu" (the deck repeating the pedal's eight knobs,
or the SECONDARY / SETUP / GESTURE / BENT legend on the pedal's black band). Neither was removed.

Status: built and checked offline only (validator 0 errors / 0 warnings, host_sim 20/0/0, logo_check PASS, preview_ui
0 problems); 0.1.1 is on the Key 61 (drive 4, 2026-12-18, 78 files verified, app not restarted), not yet seen on its screen. Rebuild the art:
`python tools/face_paint.py`, `python tools/desk_wood.py`, then `blender -b -P tools/render_pedal.py`,
`blender -b -P tools/render_pedal.py -- --face=face_second.png --out=pedal_second.png`,
`blender -b -P tools/render_pedal.py -- --desk` and `blender -b -P tools/render_deck.py`.
`render_pedal.py -- --dry` prints where the box lands on the screen without rendering.
The 0.1.0 plates, anchors, scripts and previews are kept in `build/backup-skin-0.1.0/`.
