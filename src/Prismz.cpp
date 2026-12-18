// Prismz.cpp - Prismz: a four-module colour console for standalone MPCs. CHARACTER (drives, compression, swells),
// MOVEMENT (doubling, vibrato, phaser, tremolo, pitch), DIFFUSION (bucket-brigade and tape echoes, reverb, a looping
// delay, reverse) and TEXTURE (filter, squash, cassette, a broken motor, interference), five effects each, in any of
// 24 orders, with GESTURE (knob moves recorded and looped), CAPTURE (a 30 s looper / sustainer), tap or MPC tempo and
// a BENT page. Modelled on the Chroma Console; all DSP and artwork is our own.
//
// SPDX-License-Identifier: MIT
//
// Files: src/prz_engine.h (the chain; signal flow at its top), src/prz_modules.h (the twenty effects),
// src/prz_dsp.h (building blocks), src/prz_params.h (the parameter list), src/prz_programs.h (defaults + programs).
//
// This file reads the parameters every block and hands them to the engine, turns the TAP footswitch into a tempo,
// records and plays GESTURES (they move the sound, not the MPC's knobs: moving a recorded knob outside GESTURE
// erases its recording, as on the pedal), moves CAPTURE to Play when a recording reaches 30 s, and lights the module
// lamps, the capture lamp and the beat lamp (display-only parameters, reported at most 12 times a second and never
// in the 2 s after a load). No threads, no allocation, no locks or I/O in process(); prepare() / reset() only raise
// flags. Gestures are saved with the project (saveExtraState), handed to the audio thread through a staging copy.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "prz_engine.h"
#include "prz_params.h"
#include "prz_programs.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using namespace prz;

namespace {
const char* const kCharNames[5] = { "Drive", "Sweeten", "Fuzz", "Howl", "Swell" };
const char* const kMoveNames[5] = { "Doubler", "Vibrato", "Phaser", "Tremolo", "Pitch" };
const char* const kDiffNames[5] = { "Cascade", "Reels", "Space", "Collage", "Reverse" };
const char* const kTexNames[5] = { "Filter", "Squash", "Cassette", "Broken", "Interfere" };
const float kHeadroomGain[4] = { 2.0f, 1.41f, 1.0f, 0.62f };
constexpr int kGTick = 100;          // gesture samples a second
constexpr int kGMax = 6000;          // up to 60 s a gesture
constexpr uint32_t kGMagic = 0x47535431u;   // "GST1"
}  // namespace

class Prismz : public mpc::Plugin
{
public:
    Prismz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        const float* d = defaults().v;
        auto knob = [&](const char* id, const char* name, int i) { addParam(floatParam(id, name, 0.0f, 1.0f, d[i], "", 3)); };
        auto sw = [&](const char* id, const char* name, int i) { addParam(boolParam(id, name, d[i] >= 0.5f)); };
        auto pick = [&](const char* id, const char* name, const char* const* names, int i) {
            addParam(choiceParam(id, name, { names[0], names[1], names[2], names[3], names[4] }, (int)d[i]));
        };
        knob("output", "Output", kOutput);
        knob("tilt", "Tilt", kTilt);
        knob("char_amt", "Char Amount", kCharAmt);
        pick("char_fx", "Character", kCharNames, kCharFx);
        sw("char_on", "Char On", kCharOn);
        knob("rate", "Rate", kRate);
        knob("move_amt", "Move Amount", kMoveAmt);
        pick("move_fx", "Movement", kMoveNames, kMoveFx);
        sw("move_on", "Move On", kMoveOn);
        knob("time", "Time", kTime);
        knob("diff_amt", "Diff Amount", kDiffAmt);
        pick("diff_fx", "Diffusion", kDiffNames, kDiffFx);
        sw("diff_on", "Diff On", kDiffOn);
        knob("mix", "Mix", kMix);
        knob("tex_amt", "Tex Amount", kTexAmt);
        pick("tex_fx", "Texture", kTexNames, kTexFx);
        sw("tex_on", "Tex On", kTexOn);
        sw("engage", "Engage", kEngage);
        addParam(boolParam("tap", "Tap", false));
        knob("sens", "Sensitivity", kSens);
        knob("move_drift", "Move Drift", kMoveDrift);
        knob("diff_drift", "Diff Drift", kDiffDrift);
        knob("char_vol", "Char Vol", kCharVol);
        knob("move_vol", "Move Vol", kMoveVol);
        knob("diff_vol", "Diff Vol", kDiffVol);
        knob("tex_vol", "Tex Vol", kTexVol);
        addParam(choiceParam("capture", "Capture", { "Stop", "Rec", "Play" }, 0));
        addParam(choiceParam("cap_route", "Cap Route", { "Post FX", "Pre FX" }, 0));
        addParam(boolParam("gesture", "Gesture", false));
        addParam(boolParam("g_erase", "Erase", false));
        {
            std::vector<std::string> orders;
            const char* letters = "CMDT";
            for (int i = 0; i < 24; ++i)
            {
                int o[4];
                orderOf(i, o);
                std::string s;
                for (int k = 0; k < 4; ++k) { if (k) s += '-'; s += letters[o[k]]; }
                orders.push_back(s);
            }
            addParam(choiceParam("order", "Order", orders, 0));
        }
        addParam(choiceParam("filt_style", "Filter Style", { "LPF", "Tilt", "HPF" }, (int)d[kFiltStyle]));
        sw("db_char", "DB Char", kDbChar);
        sw("db_move", "DB Move", kDbMove);
        sw("db_diff", "DB Diff", kDbDiff);
        sw("db_tex", "DB Tex", kDbTex);
        addParam(choiceParam("headroom", "Headroom", { "Low", "Medium", "High", "Very High" }, (int)d[kHeadroom]));
        sw("trails", "Trails", kTrails);
        addParam(choiceParam("sync", "Sync", { "Free", "Tap", "MPC" }, 0));
        addParam(floatParam("tempo", "Tempo", 40.0f, 240.0f, d[kTempo], "", 1));
        for (const char* id : { "d_mod1", "d_mod2", "d_mod3", "d_mod4" })
        {
            Param p = intParam(id, id[5] == '1' ? "Char Lamp" : id[5] == '2' ? "Move Lamp" : id[5] == '3' ? "Diff Lamp" : "Tex Lamp", 0, 10, 0);
            p.automatable = false;
            addParam(p);
        }
        { Param p = intParam("d_cap", "Capture Lamp", 0, 3, 0); p.automatable = false; addParam(p); }
        { Param p = intParam("d_beat", "Beat Lamp", 0, 1, 0); p.automatable = false; addParam(p); }
        // BENT page: the console's board after a circuit bender got to it. Plugin-only; inert while Bend is off.
        knob("b_loop", "Loop", kBLoop);         // the output jumpered back to the input
        knob("b_clock", "Clock", kBClock);      // the DSP clock's crystal swapped for a drifting RC
        knob("b_bits", "Bits", kBBits);         // converter data lines cut: fewer bits, a slower clock
        knob("b_stutter", "Stutter", kBStutter);// the RAM's address counter skips back
        knob("b_bus", "Bus", kBBus);            // the summing bus between modules driven into its rails
        knob("b_xtalk", "Xtalk", kBXtalk);      // left and right traces bridged, with a radio whine
        addParam(choiceParam("b_route", "Route", { "Stock", "Reverse", "Parallel" }, 0));
        addParam(boolParam("b_bend", "Bend", false));   // the master toggle: off = stock, bit for bit
        if (numParams() != kNumParams) mpc::log("Prismz: parameter count mismatch");
        engine_.alloc();
        addPrograms();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }
    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = (float)newFs; engine_.prepare(fs_); }
        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = get(i);
        if (resetPending_.exchange(false, std::memory_order_acq_rel) || first_) { resync(); for (int i = 0; i < kNumParams; ++i) v[i] = get(i); }
        const int n = ctx.numFrames;

        // gestures handed over by a state load
        if (gStaged_.load(std::memory_order_acquire))
        {
            for (int k = 0; k < 8; ++k)
            {
                std::memcpy(gBuf_[k], gStage_[k], sizeof(float) * (size_t)gStageLen_[k]);
                gLen_[k] = gStageLen_[k]; gPos_[k] = 0.0; gRec_[k] = false; gBpm_[k] = gStageBpm_[k];
            }
            gStaged_.store(false, std::memory_order_release);
            loadClock_ = clock_;
        }
        // a program picked from the MPC's preset menu: its own knob positions, no gestures (the pedal's presets
        // carry their own gestures; our programs have none)
        const int prog = currentProgram();
        if (prog != lastProg_) { lastProg_ = prog; if (clock_ > loadClock_ + (uint64_t)(2.0f * fs_)) eraseGestures(); }

        // ---- the beat ----
        const auto& t = ctx.transport;
        const int sync = std::clamp((int)std::lround(v[kSync]), 0, 2);
        float bpm = std::clamp(v[kTempo], 40.0f, 240.0f);
        if (sync == 2 && t.valid && t.tempoValid && t.bpm > 1.0) bpm = (float)std::clamp(t.bpm, 30.0, 300.0);

        // TAP footswitch: every flip is a tap; two taps set the tempo and switch the console to Tap sync
        if (std::fabs(v[kTap] - last_[kTap]) > 0.25f)
        {
            const double now = (double)clock_ / (double)fs_;
            const double gap = now - lastTap_;
            if (gap > 0.15 && gap < 2.0)
            {
                tapAvg_ = tapAvg_ > 0.0 && std::fabs(gap - tapAvg_) < 0.25 * tapAvg_ ? 0.5 * (tapAvg_ + gap) : gap;
                const float b = (float)std::clamp(60.0 / tapAvg_, 40.0, 240.0);
                set(kTempo, b); v[kTempo] = b; report(kTempo);
                if (sync != 2) { bpm = b; if (sync == 0) { set(kSync, 1.0f); v[kSync] = 1.0f; report(kSync); } }
                beat_ = 0.0;
            }
            lastTap_ = now;
        }
        // ERASE key: every gesture goes
        if (std::fabs(v[kGErase] - last_[kGErase]) > 0.25f) eraseGestures();

        gestures(v, bpm, sync != 0, n);
        for (int i = 0; i < kNumParams; ++i) last_[i] = v[i];
        flushReports();

        // ---- settings: the knobs a gesture is playing take the gesture's value ----
        auto on = [&](int i) { return v[i] >= 0.5f; };
        auto pick = [&](int i, int nn) { return std::clamp((int)std::lround(v[i]), 0, nn - 1); };
        float g[8];
        for (int k = 0; k < 8; ++k) g[k] = gLen_[k] > 1 && !gRec_[k] ? gVal_[k] : v[kGestureParams[k]];
        Settings s;
        s.engaged = on(kEngage);
        s.knob[0] = g[0]; s.amt[0] = g[1]; s.knob[1] = g[2]; s.amt[1] = g[3];
        s.knob[2] = g[4]; s.amt[2] = g[5]; s.knob[3] = g[6]; s.amt[3] = g[7];
        s.fx[0] = pick(kCharFx, 5); s.fx[1] = pick(kMoveFx, 5); s.fx[2] = pick(kDiffFx, 5); s.fx[3] = pick(kTexFx, 5);
        s.on[0] = on(kCharOn); s.on[1] = on(kMoveOn); s.on[2] = on(kDiffOn); s.on[3] = on(kTexOn);
        s.dualBypass[0] = on(kDbChar); s.dualBypass[1] = on(kDbMove); s.dualBypass[2] = on(kDbDiff); s.dualBypass[3] = on(kDbTex);
        s.vol[0] = volGain(v[kCharVol]); s.vol[1] = volGain(v[kMoveVol]); s.vol[2] = volGain(v[kDiffVol]); s.vol[3] = volGain(v[kTexVol]);
        s.sens = kHeadroomGain[pick(kHeadroom, 4)] * dbg((u01(v[kSens]) - 0.5f) * 24.0f);
        s.driftMove = u01(v[kMoveDrift]); s.driftDiff = u01(v[kDiffDrift]);
        s.output = volGain(v[kOutput]);
        s.order = pick(kOrder, 24);
        s.filterStyle = pick(kFiltStyle, 3);
        s.trails = on(kTrails);
        s.capture = pick(kCapture, 3);
        s.capturePre = pick(kCapRoute, 2) == 1;
        s.synced = sync != 0;
        s.bpm = bpm;
        s.bend = on(kBend);
        s.bLoop = u01(v[kBLoop]); s.bClock = u01(v[kBClock]); s.bBits = u01(v[kBBits]);
        s.bStutter = u01(v[kBStutter]); s.bBus = u01(v[kBBus]); s.bXtalk = u01(v[kBXtalk]);
        s.bRoute = pick(kBRoute, 3);
        engine_.set(s);

        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.render(inL, inR, outL, outR, n);
        if (engine_.takeAutoPlay()) { set(kCapture, 2.0f); report(kCapture); }

        beat_ += (double)bpm / 60.0 * (double)n / (double)fs_;
        beat_ -= std::floor(beat_);
        clock_ += (uint64_t)n;
        lamps(s, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[48];
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(u01(x) * 100.0f)); return std::string(buf); };
        auto db = [&](float gg) {
            const float d = 20.0f * std::log10(std::max(gg, 1.0e-6f));
            if (std::fabs(d) < 0.05f) return std::string("Unity");
            std::snprintf(buf, sizeof buf, "%+.1f dB", (double)d); return std::string(buf);
        };
        const bool synced = get(kSync) >= 0.5f;
        switch (index)
        {
            case kOutput: case kCharVol: case kMoveVol: case kDiffVol: case kTexVol: out = db(volGain(v)); return true;
            case kTilt:
            {
                const int tt = (int)std::lround((2.0f * u01(v) - 1.0f) * 100.0f);
                if (tt == 0) { out = "Flat"; return true; }
                std::snprintf(buf, sizeof buf, tt < 0 ? "Dark %d" : "Bright %d", std::abs(tt)); out = buf; return true;
            }
            case kSens:
            {
                const int tt = (int)std::lround((2.0f * u01(v) - 1.0f) * 12.0f);
                if (tt == 0) { out = "Neutral"; return true; }
                std::snprintf(buf, sizeof buf, "%+d dB", tt); out = buf; return true;
            }
            case kRate:
            {
                const int fx = getInt(kMoveFx);
                if (fx == 4)
                {
                    float semis = (u01(v) - 0.5f) * 24.0f;
                    if (std::fabs(semis) < 0.35f) { out = "Unison"; return true; }
                    std::snprintf(buf, sizeof buf, "%+.1f st", (double)semis); out = buf; return true;
                }
                if (fx == 0) { std::snprintf(buf, sizeof buf, "%d ms", (int)std::lround(expMap(v, 11.0f, 115.0f))); out = buf; return true; }
                if (synced) { out = beatName(kLfoBeats[std::clamp((int)(u01(v) * 12.999f), 0, 12)]); return true; }
                const float hz = fx == 1 ? expMap(v, 0.1f, 12.0f) : fx == 2 ? expMap(v, 0.04f, 8.0f) : expMap(v, 0.6f, 14.0f);
                std::snprintf(buf, sizeof buf, hz < 1.0f ? "%.2f Hz" : "%.1f Hz", (double)hz); out = buf; return true;
            }
            case kTime:
            {
                const int fx = getInt(kDiffFx);
                if (fx == 2) { std::snprintf(buf, sizeof buf, "%.1f s", (double)expMap(v, 0.35f, 18.0f)); out = buf; return true; }
                if (fx == 4)
                {
                    const float sp = std::pow(2.0f, (u01(v) - 0.5f) * 2.0f);
                    if (std::fabs(v - 0.5f) < 0.02f) { out = "1x"; return true; }
                    std::snprintf(buf, sizeof buf, "%.2fx", (double)sp); out = buf; return true;
                }
                if (synced)
                {
                    if (fx == 3) { static const float bt[8] = { 0.125f, 0.25f, 1.0f / 3.0f, 0.5f, 0.75f, 1.0f, 1.5f, 2.0f };
                                   out = beatName(bt[std::clamp((int)(u01(v) * 7.999f), 0, 7)]); return true; }
                    out = beatName(kDelayBeats[std::clamp((int)(u01(v) * 7.999f), 0, 7)] * 4.0f); return true;
                }
                const float sec = fx == 3 ? expMap(v, 0.03f, 2.0f) : fx == 1 ? expMap(v, 0.055f, 0.65f) : expMap(v, 0.045f, 0.6f);
                std::snprintf(buf, sizeof buf, "%d ms", (int)std::lround(sec * 1000.0f)); out = buf; return true;
            }
            case kTexAmt:
            {
                if (getInt(kTexFx) != 0) { out = pct(v); return true; }
                const int st = getInt(kFiltStyle);
                const float a = u01(v);
                if (st == 1)
                {
                    if (a >= 0.48f && a <= 0.52f) { out = "Open"; return true; }
                    const float f = a < 0.48f ? expMap(a / 0.48f, 260.0f, 20000.0f) : expMap((a - 0.52f) / 0.48f, 20.0f, 2600.0f);
                    out = hz(f, a < 0.48f ? "LP " : "HP ", buf, sizeof buf); return true;
                }
                if (st == 0) { if (a >= 0.985f) { out = "Open"; return true; } out = hz(expMap(a, 180.0f, 20000.0f), "LP ", buf, sizeof buf); return true; }
                if (a <= 0.015f) { out = "Open"; return true; }
                out = hz(expMap(a, 20.0f, 4200.0f), "HP ", buf, sizeof buf); return true;
            }
            case kTempo: std::snprintf(buf, sizeof buf, "%.1f BPM", (double)v); out = buf; return true;
            case kBLoop: case kBClock: case kBBits: case kBStutter: case kBBus: case kBXtalk:
                out = v <= 0.004f ? "Off" : pct(v); return true;
            default: break;
        }
        if (isKey(index)) { out = "Press"; return true; }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float) { out = pct(v); return true; }
        return false;
    }

    // gestures travel with the project
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        auto put = [&](const void* p, size_t sz) { const uint8_t* b = (const uint8_t*)p; out.insert(out.end(), b, b + sz); };
        put(&kGMagic, 4);
        for (int k = 0; k < 8; ++k)
        {
            const int32_t len = gRec_[k] ? 0 : (int32_t)std::clamp(gLen_[k], 0, kGMax);
            const float b = gBpm_[k];
            put(&len, 4); put(&b, 4);
            if (len > 0) put(gBuf_[k], sizeof(float) * (size_t)len);
        }
    }
    void loadExtraState(const uint8_t* data, size_t size) override
    {
        if (!data || size < 4) return;
        uint32_t magic;
        std::memcpy(&magic, data, 4);
        if (magic != kGMagic) return;
        if (gStaged_.load(std::memory_order_acquire)) return;   // the previous load has not been taken yet
        size_t p = 4;
        for (int k = 0; k < 8; ++k)
        {
            int32_t len = 0; float b = 120.0f;
            if (p + 8 > size) { gStageLen_[k] = 0; continue; }
            std::memcpy(&len, data + p, 4); std::memcpy(&b, data + p + 4, 4); p += 8;
            len = std::clamp(len, 0, kGMax);
            if (p + sizeof(float) * (size_t)len > size) len = 0;
            if (len > 0) std::memcpy(gStage_[k], data + p, sizeof(float) * (size_t)len);
            for (int i = 0; i < len; ++i) gStage_[k][i] = std::isfinite(gStage_[k][i]) ? u01(gStage_[k][i]) : 0.5f;
            p += sizeof(float) * (size_t)len;
            gStageLen_[k] = len;
            gStageBpm_[k] = std::isfinite(b) ? std::clamp(b, 30.0f, 300.0f) : 120.0f;
        }
        gStaged_.store(true, std::memory_order_release);
    }

private:
    static float volGain(float v) { return dbg((u01(v) - 0.5f) * 24.0f); }

    static std::string beatName(float beats)
    {
        struct B { float b; const char* s; };
        static const B t[] = { { 8.0f, "2 bars" }, { 4.0f, "1 bar" }, { 3.0f, "3/4" }, { 2.0f, "1/2" }, { 1.5f, "1/4 dot" },
                               { 1.0f, "1/4" }, { 0.75f, "1/8 dot" }, { 0.5f, "1/8" }, { 1.0f / 3.0f, "1/8 T" },
                               { 0.25f, "1/16" }, { 1.0f / 6.0f, "1/16 T" }, { 0.125f, "1/32" }, { 0.0625f, "1/64" },
                               { 2.0f / 3.0f, "1/4 T" } };
        for (const B& x : t) if (std::fabs(x.b - beats) < 0.002f) return x.s;
        char buf[24];
        std::snprintf(buf, sizeof buf, "%.2f beat", (double)beats);
        return buf;
    }
    static std::string hz(float f, const char* pre, char* buf, size_t sz)
    {
        if (f >= 1000.0f) std::snprintf(buf, sz, "%s%.1f kHz", pre, (double)f / 1000.0);
        else std::snprintf(buf, sz, "%s%d Hz", pre, (int)std::lround(f));
        return buf;
    }

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Prismz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('P', 'r', 's', 'm');   // == "uid" in plugin.json
        i.version = 1001;                               // 0.1.1
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    void addPrograms()
    {
        for (const ProgDef& pd : programs())
        {
            std::vector<float> pv((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) pv[(size_t)i] = param(i).def;
            for (const KV& x : pd.kv) pv[(size_t)x.p] = x.v;
            addProgram(pd.name, pv);
        }
    }

    // after a resume, a state load or a program pick: every value is the new baseline (no key is pressed by a load)
    void resync()
    {
        for (int i = 0; i < kNumParams; ++i) last_[i] = get(i);
        if (first_) engine_.prepare(fs_);
        engine_.reset();
        quietUntil_ = clock_ + (uint64_t)(2.0f * fs_);
        dispWait_ = 0;
        for (int& x : shown_) x = -1;
        nReports_ = 0;
        lastProg_ = currentProgram();
        loadClock_ = clock_;
        first_ = false;
    }

    void eraseGestures()
    {
        for (int k = 0; k < 8; ++k) { gLen_[k] = 0; gRec_[k] = false; gPos_[k] = 0.0; }
    }

    // GESTURE: while it is on, a primary knob that moves is recorded (100 values a second) until GESTURE goes off;
    // then it loops, at tempo / recorded tempo speed when synced. Outside GESTURE, moving a recorded knob erases it.
    void gestures(const float* v, float bpm, bool synced, int n)
    {
        const bool rec = v[kGesture] >= 0.5f;
        const bool wasRec = last_[kGesture] >= 0.5f;
        const float tickLen = fs_ / (float)kGTick;
        if (!rec && wasRec)
            for (int k = 0; k < 8; ++k)
                if (gRec_[k]) { gRec_[k] = false; if (gLen_[k] < 2) gLen_[k] = 0; gPos_[k] = 0.0; gBpm_[k] = bpm; }
        gAcc_ += (float)n;
        int ticks = 0;
        while (gAcc_ >= tickLen) { gAcc_ -= tickLen; ++ticks; }
        for (int k = 0; k < 8; ++k)
        {
            const int p = kGestureParams[k];
            const bool moved = std::fabs(v[p] - last_[p]) > 0.0015f;
            if (rec)
            {
                if (moved && !gRec_[k]) { gRec_[k] = true; gLen_[k] = 0; }
                if (gRec_[k]) for (int t = 0; t < ticks && gLen_[k] < kGMax; ++t) gBuf_[k][gLen_[k]++] = u01(v[p]);
            }
            else if (moved && gLen_[k] > 0 && clock_ >= quietUntil_) gLen_[k] = 0;   // a hand on a recorded knob erases it
            if (!gRec_[k] && gLen_[k] > 1)
            {
                const double speed = synced ? (double)bpm / (double)std::max(gBpm_[k], 1.0f) : 1.0;
                gPos_[k] += speed * (double)n / (double)tickLen;
                gPos_[k] = std::fmod(gPos_[k], (double)gLen_[k]);
                const int i0 = (int)gPos_[k];
                const int i1 = (i0 + 1) % gLen_[k];
                const float f = (float)(gPos_[k] - (double)i0);
                gVal_[k] = gBuf_[k][i0] + (gBuf_[k][i1] - gBuf_[k][i0]) * f;
            }
        }
    }

    // reports of values the plugin itself changed (tempo, sync, capture): sent at most every 1/12 s, not after a load
    void report(int p) { if (nReports_ < 8) pend_[nReports_++] = p; }
    void flushReports()
    {
        if (nReports_ == 0 || clock_ < quietUntil_) { if (clock_ < quietUntil_) nReports_ = 0; return; }
        for (int i = 0; i < nReports_; ++i) notifyHostParameterChanged(pend_[i]);
        nReports_ = 0;
        requestDisplayUpdate();
    }

    void lamps(const Settings& s, int n)
    {
        int want[6];
        const int gcol[4] = { 0, 2, 4, 6 };
        for (int m = 0; m < 4; ++m)
        {
            const bool g = (gLen_[gcol[m]] > 1 || gLen_[gcol[m] + 1] > 1 || gRec_[gcol[m]] || gRec_[gcol[m] + 1]);
            want[m] = s.on[m] ? s.fx[m] + 1 + (g ? 5 : 0) : 0;
        }
        want[4] = engine_.captureLamp();
        want[5] = beat_ < 0.18 ? 1 : 0;
        dispWait_ -= n;
        if (clock_ < quietUntil_) return;
        if (dispWait_ > 0) return;
        bool any = false;
        for (int i = 0; i < 6; ++i)
        {
            const int p = kDMod1 + i;
            if (want[i] == shown_[i] && want[i] == getInt(p)) continue;
            shown_[i] = want[i];
            set(p, (float)want[i]);
            notifyHostParameterChanged(p);
            any = true;
        }
        if (any) dispWait_ = (int)(fs_ / 12.0f);
    }

    Engine engine_;
    float fs_ = 48000.0f;
    uint64_t clock_ = 0, quietUntil_ = 0, loadClock_ = 0;
    int dispWait_ = 0;
    int shown_[6] = { -1, -1, -1, -1, -1, -1 };
    bool first_ = true;
    float last_[kNumParams] = {};
    int lastProg_ = 0;
    double lastTap_ = -10.0, tapAvg_ = 0.0, beat_ = 0.0;
    int pend_[8] = {};
    int nReports_ = 0;
    // gestures
    float gBuf_[8][kGMax] = {};
    int gLen_[8] = {};
    bool gRec_[8] = {};
    double gPos_[8] = {};
    float gVal_[8] = {}, gBpm_[8] = { 120, 120, 120, 120, 120, 120, 120, 120 };
    float gAcc_ = 0.0f;
    float gStage_[8][kGMax] = {};
    int gStageLen_[8] = {};
    float gStageBpm_[8] = {};
    std::atomic<bool> gStaged_{ false };
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Prismz)
