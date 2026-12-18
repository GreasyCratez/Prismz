# Prismz: the pedal's MIDI chart and our parameters

Prismz keeps the Chroma Console's controls and value ranges, so the pedal's MIDI chart reads straight across. The MPC
maps MIDI to plugin parameters itself (MIDI Learn / Q-Links); these are the parameters to learn to each CC. Knobs are
0..100 % for CC 0..127.

| Pedal CC | Pedal control | Prismz parameter (index) | Notes |
|---|---|---|---|
| 64 | TILT | Tilt (1) | centre = flat |
| 65 | AMOUNT (Character) | Char Amount (2) | |
| 66 | RATE | Rate (5) | PITCH: centre = unison, left -1 oct, right +1 oct |
| 67 | AMOUNT (Movement) | Move Amount (6) | |
| 68 | TIME | Time (9) | REVERSE: centre = normal speed |
| 69 | AMOUNT (Diffusion) | Diff Amount (10) | |
| 70 | MIX | Mix (13) | |
| 71 | AMOUNT (Texture) | Tex Amount (14) | FILTER: what it does depends on Filter Style |
| 72 | SENSITIVITY | Sensitivity (19) | centre = neutral (±12 dB into the drives) |
| 73 / 75 / 77 / 79 | EFFECT VOL C / M / D / T | Char / Move / Diff / Tex Vol (22-25) | centre = unity, ±12 dB |
| 74 | DRIFT (Movement) | Move Drift (20) | |
| 76 | DRIFT (Diffusion) | Diff Drift (21) | |
| 78 | OUTPUT LEVEL | Output (0) | centre = unity, ±12 dB |
| 16 | Character effect | Character (3) | the pedal's 0-21 / 22-43 / ... bands = our choices 0..4; its OFF band = Char On (4) off |
| 17 | Movement effect | Movement (7) / Move On (8) | as above |
| 18 | Diffusion effect | Diffusion (11) / Diff On (12) | as above |
| 19 | Texture effect | Texture (15) / Tex On (16) | as above |
| 91 | standard bypass | Engage (17) | on = engaged (the BYPASS footswitch) |
| 92 | dual bypass | DB Char .. DB Tex (32-35) | the pedal sends one CC; ours is four switches |
| 103-106 | module bypass C / M / D / T | Char / Move / Diff / Tex On | |
| 80 / 81 | gesture play-rec / stop-erase | Gesture (28) / Erase (29) | Erase is a key: any change = erase |
| 82 | CAPTURE stop / play / record | Capture (26) | ours: 0 Stop, 1 Rec, 2 Play |
| 83 | CAPTURE routing | Cap Route (27) | 0 Post FX, 1 Pre FX |
| 93 | TAP TEMPO | Tap (18) | a key: every change is a tap |
| 84 | FILTER mode | Filter Style (31) | LPF / Tilt / HPF |
| 94 | calibration level | Headroom (36) | Low / Medium / High / Very High |
| 95 | calibration menu | none | no automatic calibration: pick Headroom by hand |
| PC 0-79 | user presets | the MPC's programs | 21 factory programs; save your own as MPC presets |

Ours only (not on the pedal): Order (30, the FX SETUP module routing as 24 choices), Trails (37), Sync (38: Free /
Tap / MPC tempo), Tempo (39), and the BENT page (46-53).
