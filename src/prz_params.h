// prz_params.h - Prismz parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// The face is four columns, one per module, read top to bottom as on the pedal: the top knob (TILT / RATE / TIME /
// MIX), the module's AMOUNT knob, the module's effect (the five coloured names under its button) and the module's
// button (on / off). The CC numbers are the pedal's own MIDI chart (docs/CC-MAP.md).

#pragma once

namespace prz {

enum P
{
    kOutput,                        // OUTPUT LEVEL (CC 78), 50 % = unity. Param 0: nudged by the host on load, harmless
    // --- CHARACTER column ------------------------------------------------------------------------------------------
    kTilt,                          // TILT (CC 64): dark .. bright, also shapes the drives
    kCharAmt,                       // AMOUNT (CC 65)
    kCharFx,                        // Drive / Sweeten / Fuzz / Howl / Swell (CC 16)
    kCharOn,                        // the module button (hold = bypass on the pedal)
    // --- MOVEMENT column -------------------------------------------------------------------------------------------
    kRate,                          // RATE (CC 66)
    kMoveAmt,                       // AMOUNT (CC 67)
    kMoveFx,                        // Doubler / Vibrato / Phaser / Tremolo / Pitch (CC 17)
    kMoveOn,
    // --- DIFFUSION column ------------------------------------------------------------------------------------------
    kTime,                          // TIME (CC 68)
    kDiffAmt,                       // AMOUNT (CC 69)
    kDiffFx,                        // Cascade / Reels / Space / Collage / Reverse (CC 18)
    kDiffOn,
    // --- TEXTURE column --------------------------------------------------------------------------------------------
    kMix,                           // MIX (CC 70): dry .. wet, the whole chain
    kTexAmt,                        // AMOUNT (CC 71)
    kTexFx,                         // Filter / Squash / Cassette / Broken / Interference (CC 19)
    kTexOn,
    // --- footswitches ----------------------------------------------------------------------------------------------
    kEngage,                        // BYPASS footswitch (on = engaged; CC 91)
    kTap,                           // TAP footswitch: a key, every flip is one tap (CC 93)
    // --- the SECONDARY layer (grey print under each knob) ----------------------------------------------------------
    kSens,                          // SENSITIVITY (CC 72): Character breakup point, Swell threshold
    kMoveDrift,                     // DRIFT, Movement (CC 74)
    kDiffDrift,                     // DRIFT, Diffusion (CC 76)
    kCharVol, kMoveVol, kDiffVol, kTexVol,   // EFFECT VOL (CC 73 / 75 / 77 / 79), 50 % = unity
    // --- CAPTURE and GESTURE ---------------------------------------------------------------------------------------
    kCapture,                       // Stop / Rec / Play (CC 82)
    kCapRoute,                      // Post FX / Pre FX (CC 83)
    kGesture,                       // GESTURE record: on = moving a primary knob records it (C + D on the pedal)
    kGErase,                        // key: erase every gesture (hold C + D)
    // --- FX SETUP and globals --------------------------------------------------------------------------------------
    kOrder,                         // module routing: 24 orders, "C M D T" by default
    kFiltStyle,                     // FILTER style: LPF / Tilt / HPF (CC 84)
    kDbChar, kDbMove, kDbDiff, kDbTex,       // DUAL BYPASS: the BYPASS footswitch switches this module (all on = whole pedal)
    kHeadroom,                      // calibration: Low / Medium / High / Very High (CC 94)
    kTrails,                        // bypass with trails: the Diffusion tail rings out
    kSync,                          // tempo: Free / Tap / MPC
    kTempo,                         // the tapped tempo, 40 .. 240 BPM (saved with the program, as on the pedal)
    // --- display only (written by the plugin; a host write is ignored) ---------------------------------------------
    kDMod1, kDMod2, kDMod3, kDMod4, // each module's lamp: 0 off, 1..5 the effect's colour, 6..10 the same + a gesture
    kDCap,                          // capture lamp: 0 empty, 1 recording, 2 sustain pad, 3 loop
    kDBeat,                         // the TAP lamp: 1 on the beat
    // --- BENT page: the console's board after a circuit bender; inert while Bend is off ----------------------------
    kBLoop, kBClock, kBBits, kBStutter, kBBus, kBXtalk, kBRoute, kBend,
    kNumParams
};

inline bool isDisplay(int i) { return (i >= kDMod1 && i <= kDBeat); }
inline bool isKey(int i) { return i == kTap || i == kGErase; }

// the eight primary knobs a GESTURE can record, column by column
constexpr int kGestureParams[8] = { kTilt, kCharAmt, kRate, kMoveAmt, kTime, kDiffAmt, kMix, kTexAmt };

}  // namespace prz
