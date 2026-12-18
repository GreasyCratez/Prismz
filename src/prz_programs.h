// prz_programs.h - Prismz defaults and factory programs.
//
// SPDX-License-Identifier: MIT
//
// Values are plain parameter values: knobs 0..1, choices their index, switches 0 / 1. Program 0 is the plugin's
// default and must work, engaged, with only the six MPC Sample Knob FX knobs (CHAR AMOUNT, TIME, MIX; shift RATE,
// DIFF AMOUNT, TEXTURE AMOUNT).

#pragma once

#include "prz_params.h"

#include <vector>

namespace prz {

struct Defaults { float v[kNumParams]; };

inline const Defaults& defaults()
{
    static const Defaults d = [] {
        Defaults x {};
        for (float& f : x.v) f = 0.0f;
        x.v[kOutput] = 0.5f;
        x.v[kTilt] = 0.52f; x.v[kCharAmt] = 0.32f; x.v[kCharFx] = 1; x.v[kCharOn] = 1;      // Sweeten
        x.v[kRate] = 0.32f; x.v[kMoveAmt] = 0.22f; x.v[kMoveFx] = 1; x.v[kMoveOn] = 1;      // Vibrato
        x.v[kTime] = 0.42f; x.v[kDiffAmt] = 0.34f; x.v[kDiffFx] = 1; x.v[kDiffOn] = 1;      // Reels
        x.v[kMix] = 1.0f; x.v[kTexAmt] = 0.3f; x.v[kTexFx] = 2; x.v[kTexOn] = 1;            // Cassette
        x.v[kEngage] = 1;
        x.v[kSens] = 0.5f; x.v[kMoveDrift] = 0.35f; x.v[kDiffDrift] = 0.2f;
        x.v[kCharVol] = x.v[kMoveVol] = x.v[kDiffVol] = x.v[kTexVol] = 0.5f;
        x.v[kFiltStyle] = 1;
        x.v[kDbChar] = x.v[kDbMove] = x.v[kDbDiff] = x.v[kDbTex] = 1;
        x.v[kHeadroom] = 2;
        x.v[kTempo] = 120.0f;
        return x;
    }();
    return d;
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::vector<KV> kv; };

// the 24 orders are lexicographic over C, M, D, T: 0 C-M-D-T, 2 C-D-M-T, 6 M-C-D-T, 9 M-D-C-T, 12 D-C-M-T, 18 T-C-M-D
inline const std::vector<ProgDef>& programs()
{
    static const std::vector<ProgDef> p = {
        { "Prism", {} },
        { "Tape Dreams", { { kCharAmt, 0.22f }, { kRate, 0.24f }, { kMoveAmt, 0.3f }, { kMoveDrift, 0.65f },
                           { kTime, 0.55f }, { kDiffAmt, 0.5f }, { kDiffDrift, 0.45f }, { kTexAmt, 0.55f } } },
        { "Bucket Brigade", { { kCharFx, 0 }, { kCharAmt, 0.2f }, { kTilt, 0.5f }, { kMoveOn, 0 },
                              { kDiffFx, 0 }, { kTime, 0.5f }, { kDiffAmt, 0.34f }, { kDiffDrift, 0.25f },
                              { kTexFx, 0 }, { kTexAmt, 0.42f } } },
        { "Hall Of Mirrors", { { kCharOn, 0 }, { kMoveFx, 0 }, { kRate, 0.3f }, { kMoveAmt, 0.45f },
                               { kDiffFx, 2 }, { kTime, 0.72f }, { kDiffAmt, 0.5f }, { kDiffDrift, 0.3f },
                               { kTexFx, 0 }, { kTexAmt, 0.5f } } },
        { "Cloud Swell", { { kCharFx, 4 }, { kCharAmt, 0.26f }, { kMoveFx, 1 }, { kRate, 0.2f }, { kMoveAmt, 0.18f },
                           { kDiffFx, 2 }, { kTime, 0.95f }, { kDiffAmt, 0.62f }, { kDiffDrift, 0.5f },
                           { kTexFx, 0 }, { kTexAmt, 0.4f } } },
        { "Blown Speaker", { { kCharFx, 2 }, { kCharAmt, 0.55f }, { kTilt, 0.36f }, { kMoveOn, 0 },
                             { kDiffFx, 0 }, { kTime, 0.3f }, { kDiffAmt, 0.25f }, { kTexFx, 1 }, { kTexAmt, 0.4f } } },
        { "Howl Stabs", { { kCharFx, 3 }, { kCharAmt, 0.5f }, { kTilt, 0.62f }, { kMoveFx, 2 }, { kRate, 0.35f },
                          { kMoveAmt, 0.45f }, { kDiffFx, 1 }, { kTime, 0.28f }, { kDiffAmt, 0.3f },
                          { kTexFx, 0 }, { kTexAmt, 0.5f } } },
        { "Backwards Tape", { { kCharAmt, 0.25f }, { kMoveOn, 0 }, { kDiffFx, 4 }, { kTime, 0.5f }, { kDiffAmt, 0.62f },
                              { kDiffDrift, 0.25f }, { kTexAmt, 0.42f } } },
        { "Sub Drone", { { kCharFx, 1 }, { kCharAmt, 0.4f }, { kMoveFx, 4 }, { kRate, 0.0f }, { kMoveAmt, 0.5f },
                         { kMoveDrift, 0.15f }, { kDiffFx, 2 }, { kTime, 0.6f }, { kDiffAmt, 0.35f },
                         { kTexFx, 0 }, { kTexAmt, 0.4f } } },
        { "Octave Halo", { { kOrder, 2 }, { kCharAmt, 0.2f }, { kMoveFx, 4 }, { kRate, 1.0f }, { kMoveAmt, 0.22f },
                           { kDiffFx, 2 }, { kTime, 0.85f }, { kDiffAmt, 0.55f }, { kDiffDrift, 0.35f },
                           { kTexFx, 0 }, { kTexAmt, 0.42f } } },
        { "Collage Loops", { { kCharAmt, 0.25f }, { kMoveOn, 0 }, { kDiffFx, 3 }, { kTime, 0.45f }, { kDiffAmt, 0.6f },
                             { kDiffDrift, 0.35f }, { kTexFx, 0 }, { kTexAmt, 0.5f } } },
        { "Broken Walkman", { { kCharAmt, 0.3f }, { kMoveFx, 1 }, { kRate, 0.2f }, { kMoveAmt, 0.2f }, { kMoveDrift, 0.7f },
                              { kDiffOn, 0 }, { kTexFx, 3 }, { kTexAmt, 0.5f } } },
        { "Radio Ghosts", { { kCharOn, 0 }, { kMoveFx, 1 }, { kRate, 0.18f }, { kMoveAmt, 0.25f }, { kMoveDrift, 0.6f },
                            { kDiffFx, 2 }, { kTime, 0.62f }, { kDiffAmt, 0.42f }, { kTexFx, 4 }, { kTexAmt, 0.42f } } },
        { "Chop Shop", { { kCharFx, 0 }, { kCharAmt, 0.22f }, { kMoveFx, 3 }, { kRate, 0.55f }, { kMoveAmt, 0.8f },
                         { kDiffFx, 0 }, { kTime, 0.35f }, { kDiffAmt, 0.3f }, { kTexFx, 0 }, { kTexAmt, 0.5f } } },
        { "Phase Swirl", { { kCharAmt, 0.2f }, { kMoveFx, 2 }, { kRate, 0.28f }, { kMoveAmt, 0.7f }, { kMoveDrift, 0.2f },
                           { kDiffFx, 1 }, { kTime, 0.48f }, { kDiffAmt, 0.32f }, { kTexFx, 0 }, { kTexAmt, 0.5f } } },
        { "Crate Drums", { { kCharFx, 0 }, { kCharAmt, 0.25f }, { kTilt, 0.55f }, { kMoveFx, 0 }, { kRate, 0.05f },
                           { kMoveAmt, 0.3f }, { kDiffOn, 0 }, { kTexFx, 1 }, { kTexAmt, 0.55f } } },
        { "Telephone", { { kCharFx, 1 }, { kCharAmt, 0.5f }, { kMoveOn, 0 }, { kDiffFx, 0 }, { kTime, 0.2f },
                         { kDiffAmt, 0.2f }, { kTexFx, 4 }, { kTexAmt, 0.62f } } },
        { "Bent: Feedback Bloom", { { kCharAmt, 0.2f }, { kMoveFx, 1 }, { kDiffFx, 2 }, { kTime, 0.7f }, { kDiffAmt, 0.45f },
                                    { kTexFx, 0 }, { kTexAmt, 0.42f }, { kBend, 1 }, { kBLoop, 0.3f }, { kBXtalk, 0.2f } } },
        { "Bent: Crushed Clock", { { kCharFx, 0 }, { kCharAmt, 0.3f }, { kMoveOn, 0 }, { kDiffFx, 0 }, { kTime, 0.4f },
                                   { kDiffAmt, 0.4f }, { kTexFx, 0 }, { kTexAmt, 0.5f }, { kBend, 1 }, { kBClock, 0.5f },
                                   { kBBits, 0.35f } } },
        { "Bent: Stutter Loops", { { kCharAmt, 0.25f }, { kMoveOn, 0 }, { kDiffFx, 3 }, { kTime, 0.35f }, { kDiffAmt, 0.45f },
                                   { kTexFx, 0 }, { kTexAmt, 0.5f }, { kBend, 1 }, { kBStutter, 0.6f } } },
        { "Bent: Backwards Bus", { { kCharFx, 0 }, { kCharAmt, 0.45f }, { kMoveFx, 2 }, { kRate, 0.3f }, { kMoveAmt, 0.5f },
                                   { kDiffFx, 1 }, { kTime, 0.4f }, { kDiffAmt, 0.35f }, { kTexFx, 1 }, { kTexAmt, 0.4f },
                                   { kBend, 1 }, { kBRoute, 1 }, { kBBus, 0.3f } } },
    };
    return p;
}

}  // namespace prz
