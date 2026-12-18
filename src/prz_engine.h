// prz_engine.h - Prismz: the chain of four modules, the MIX, CAPTURE, bypass and the BENT layer.
//
// SPDX-License-Identifier: MIT
//
// Signal flow (per 32-frame sub-block):
//
//   in ──┬──────────────────────────────────────────────────────────────── dry ──┐
//        │  (CAPTURE pre-FX: the loop is added here)                              │
//        └─► module 1 ─► module 2 ─► module 3 ─► module 4 ─► wet ─► MIX ◄────────┘
//            (the order is FX SETUP's routing; CHARACTER, MOVEMENT, DIFFUSION, TEXTURE by default)
//                                                         │
//                         (CAPTURE post-FX: recorded here, the loop is added here)
//                                                         ▼
//                                OUTPUT LEVEL ─► soft clip near full scale ─► out
//
// Each module crossfades between its input and its effect (8 ms), so switching an effect or a module never clicks.
// BYPASS (engage off) switches the modules DUAL BYPASS names (all four by default, then the output is the input,
// bit for bit, once the fade is done; with TRAILS the DIFFUSION tail rings out). EFFECT VOL scales a module's
// output (the DIFFUSION wet only); OUTPUT LEVEL the whole pedal.
//
// BENT (inert while Bend is off): LOOP feeds the output back into the input, CLOCK wobbles the console's clock,
// BITS starves the converters, STUTTER makes the buffer skip, BUS overdrives the summing bus between modules, XTALK
// bleeds the channels into each other with a radio whine, ROUTE rewires the modules (reversed, or in parallel).

#pragma once

#include "prz_modules.h"

namespace prz {

enum Mod { kChar = 0, kMove, kDiff, kTex };

struct Settings
{
    bool engaged = true;
    float knob[4] = { 0.5f, 0.5f, 0.5f, 1.0f };     // TILT, RATE, TIME, MIX
    float amt[4] = { 0.5f, 0.5f, 0.5f, 0.5f };
    int fx[4] = { 0, 0, 0, 0 };
    bool on[4] = { true, true, true, true };
    bool dualBypass[4] = { true, true, true, true };
    float vol[4] = { 1.0f, 1.0f, 1.0f, 1.0f };       // EFFECT VOL as gains
    float sens = 1.0f;                                 // headroom x SENSITIVITY as a gain
    float driftMove = 0.0f, driftDiff = 0.0f;
    float output = 1.0f;
    int order = 0;
    int filterStyle = 1;
    bool trails = false;
    int capture = 0;          // 0 stop, 1 rec, 2 play
    bool capturePre = false;
    bool synced = false;
    float bpm = 120.0f;
    // BENT
    bool bend = false;
    float bLoop = 0, bClock = 0, bBits = 0, bStutter = 0, bBus = 0, bXtalk = 0;
    int bRoute = 0;
};

// the 24 module orders, in lexicographic order of (C, M, D, T): order 0 = C M D T
inline void orderOf(int idx, int out[4])
{
    int pool[4] = { 0, 1, 2, 3 };
    int n = 4;
    static const int fact[4] = { 6, 2, 1, 1 };
    idx = std::clamp(idx, 0, 23);
    for (int i = 0; i < 4; ++i)
    {
        const int f = fact[i];
        const int k = idx / f;
        idx %= f;
        out[i] = pool[k];
        for (int j = k; j < n - 1; ++j) pool[j] = pool[j + 1];
        --n;
    }
}

class Engine
{
public:
    static constexpr float kMaxFs = 96000.0f;
    static constexpr float kCaptureSec = 30.0f;

    void alloc()
    {
        move_.alloc(kMaxFs);
        diff_.alloc(kMaxFs);
        tex_.alloc(kMaxFs);
        capFrames_ = (int)(kCaptureSec * 48000.0f);
        cap_.assign((size_t)capFrames_ * 2, 0);
        stut_[0].alloc((uint32_t)(0.5f * kMaxFs));
        stut_[1].alloc((uint32_t)(0.5f * kMaxFs));
        clk_[0].alloc((uint32_t)(0.03f * kMaxFs));
        clk_[1].alloc((uint32_t)(0.03f * kMaxFs));
    }

    void prepare(float fs)
    {
        fs_ = std::clamp(fs, 8000.0f, kMaxFs);
        chr_.prepare(fs_); move_.prepare(fs_); diff_.prepare(fs_); tex_.prepare(fs_);
        for (auto& f : fade_) f.set(fs_);
        eng_.set(fs_);
        for (auto& f : loopHp_) f.setHz(40.0f, fs_);
        smoothA_ = 1.0f - std::exp(-(float)kSub / (0.025f * fs_));
        reset();
    }

    void reset()
    {
        chr_.reset(); move_.reset(); diff_.reset(); tex_.reset();
        for (int m = 0; m < 4; ++m) { fade_[m].g = 0.0f; cur_[m] = -1; }
        eng_.g = 0.0f;
        smoothFirst_ = true;
        capRec_ = capPlay_ = false; capLen_ = capW_ = 0; capPos_ = 0.0; capWant_ = 0; capFade_ = 0.0f; capAuto_ = false;
        for (auto& r : stut_) r.clear();
        for (auto& r : clk_) r.clear();
        stutLeft_ = 0; stutPos_ = 0.0f; stutLen_ = 0.0f;
        for (auto& f : loopHp_) f.reset();
        for (auto& b : loopBuf_) for (float& x : b) x = 0.0f;
        loopPrev_[0] = loopPrev_[1] = 0.0f;
        bitHold_[0] = bitHold_[1] = 0.0f; bitCnt_ = 0;
        clkW_.reset(); clkW_.seed(0x1234u); xtW_.reset(); xtW_.seed(0x777u); clkPh_ = 0.0; xtPh_ = 0.0;
        rng_.seed(0xACEu);
        xtEnv_.reset(); loopEnv_.reset();
        busy_ = 0;
    }

    void set(const Settings& s) { s_ = s; }

    // display: 0 empty, 1 recording, 2 sustain pad, 3 loop
    int captureLamp() const { return capRec_ ? 1 : (capPlay_ ? (capSustain_ ? 2 : 3) : 0); }
    // true once: the recording hit 30 s and turned to playback by itself (the plugin moves CAPTURE to Play)
    bool takeAutoPlay() { const bool b = capAuto_; capAuto_ = false; return b; }

    void render(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        int done = 0;
        while (done < n)
        {
            const int m = std::min(kSub, n - done);
            sub(inL + done, inR + done, outL + done, outR + done, m);
            done += m;
        }
    }

private:
    void smooth()
    {
        const float a = smoothFirst_ ? 1.0f : smoothA_;
        for (int m = 0; m < 4; ++m)
        {
            kn_[m] += a * (s_.knob[m] - kn_[m]);
            am_[m] += a * (s_.amt[m] - am_[m]);
            vol_[m] += a * (s_.vol[m] - vol_[m]);
        }
        sens_ += a * (s_.sens - sens_);
        out_ += a * (s_.output - out_);
        dm_ += a * (s_.driftMove - dm_);
        dd_ += a * (s_.driftDiff - dd_);
        smoothFirst_ = false;
    }

    Ctl ctlFor(int m) const
    {
        Ctl c;
        c.fs = fs_;
        c.knob = kn_[m];
        c.amt = am_[m];
        c.sens = sens_;
        c.synced = s_.synced;
        c.bpm = std::clamp(s_.bpm, 30.0f, 300.0f);
        c.style = s_.filterStyle;
        if (m == kMove) c.drift = dm_;
        if (m == kDiff) { c.drift = dd_; c.wetVol = vol_[kDiff]; }
        return c;
    }

    void runModule(int m, int fx, float* L, float* R, int n, const Ctl& c)
    {
        switch (m)
        {
            case kChar: chr_.run(fx, L, R, n, c); break;
            case kMove: move_.run(fx, L, R, n, c); break;
            case kDiff: diff_.run(fx, L, R, n, c); break;
            default: tex_.run(fx, L, R, n, c); break;
        }
    }
    void resetModule(int m)
    {
        switch (m)
        {
            case kChar: chr_.reset(); break;
            case kMove: move_.reset(); break;
            case kDiff: diff_.reset(); break;
            default: tex_.reset(); break;
        }
    }

    // one module, crossfaded with its own input. Returns false when it did nothing (faded out and idle).
    void module(int m, float* L, float* R, int n, bool want)
    {
        const int fx = std::clamp(s_.fx[m], 0, 4);
        if (cur_[m] < 0) { cur_[m] = fx; resetModule(m); }
        const bool switching = fx != cur_[m];
        const bool on = want && !switching;
        Fade& f = fade_[m];
        const float g0 = f.g;
        f.g = u01(f.g + (on ? 1.0f : -1.0f) * f.step * (float)n);
        if (switching && f.g <= 0.0f) { cur_[m] = fx; resetModule(m); }
        const bool trailDiff = m == kDiff && s_.trails && !want;
        if (g0 <= 0.0f && f.g <= 0.0f && !trailDiff) return;
        const Ctl c = ctlFor(m);
        float yl[kSub], yr[kSub];
        if (trailDiff && g0 <= 0.0f && f.g <= 0.0f)
        {
            // TRAILS: the delay / reverb keeps ringing with no new input
            for (int i = 0; i < n; ++i) yl[i] = yr[i] = 0.0f;
            runModule(m, cur_[m], yl, yr, n, c);
            for (int i = 0; i < n; ++i) { L[i] += yl[i]; R[i] += yr[i]; }
            return;
        }
        for (int i = 0; i < n; ++i) { yl[i] = L[i]; yr[i] = R[i]; }
        runModule(m, cur_[m], yl, yr, n, c);
        const float v = m == kDiff ? 1.0f : vol_[m];
        const float dg = (f.g - g0) / (float)n;
        float g = g0;
        for (int i = 0; i < n; ++i)
        {
            g += dg;
            L[i] += g * (yl[i] * v - L[i]);
            R[i] += g * (yr[i] * v - R[i]);
        }
    }

    void sub(const float* inL, const float* inR, float* oL, float* oR, int n)
    {
        smooth();
        const bool bend = s_.bend;
        // which modules run: the module's button, and BYPASS takes the modules DUAL BYPASS names
        bool want[4];
        bool allBypassed = true;
        for (int m = 0; m < 4; ++m)
        {
            const bool hit = !s_.engaged && s_.dualBypass[m];
            want[m] = s_.on[m] && !hit;
            if (!hit) allBypassed = false;
        }
        const float e0 = eng_.g;
        eng_.g = u01(e0 + (allBypassed ? -1.0f : 1.0f) * eng_.step * (float)(n - 1));
        const float e1 = eng_.g;

        // a fully bypassed pedal with no tail and no capture playing: the input, bit for bit
        if (e0 <= 0.0f && e1 <= 0.0f && !s_.trails && !capPlay_ && !capRec_)
        {
            for (int i = 0; i < n; ++i) { oL[i] = inL[i]; oR[i] = inR[i]; }
            for (int m = 0; m < 4; ++m) fade_[m].g = 0.0f;
            capture(nullptr, nullptr, n);
            return;
        }

        float L[kSub], R[kSub], dL[kSub], dR[kSub];
        for (int i = 0; i < n; ++i) { dL[i] = L[i] = inL[i]; dR[i] = R[i] = inR[i]; }

        // CAPTURE pre-FX: the loop plays into the chain, the recording takes the input
        if (s_.capturePre) capture(L, R, n);

        // BENT LOOP: the output comes back into the input (one sub-block late, high passed, soft)
        if (bend && s_.bLoop > 0.0f)
        {
            // the feedback only blooms while you play: it is gated by the input's envelope
            loopEnv_.set(5.0f, 400.0f, fs_);
            for (int i = 0; i < n; ++i)
            {
                const float e = std::min(1.0f, loopEnv_.run(0.5f * (L[i] + R[i])) * 5.0f);
                const float g = s_.bLoop * 0.45f * e;
                L[i] += g * tanhF(loopHp_[0].hp(loopBuf_[0][i < loopN_ ? i : loopN_ - 1]));
                R[i] += g * tanhF(loopHp_[1].hp(loopBuf_[1][i < loopN_ ? i : loopN_ - 1]));
            }
        }

        int ord[4];
        orderOf(s_.order, ord);
        int route = bend ? s_.bRoute : 0;
        if (route == 1) std::swap(ord[0], ord[3]), std::swap(ord[1], ord[2]);
        const float busG = bend ? dbg(s_.bBus * 22.0f) : 1.0f;
        const float busN = bend ? kRef / tanhF(busG * kRef) * dbg(-1.5f * s_.bBus) : 1.0f;
        if (route == 2)
        {
            // PARALLEL: every module hears the same input, their outputs are averaged
            float sl[kSub] = {}, sr[kSub] = {};
            for (int k = 0; k < 4; ++k)
            {
                float pl[kSub], pr[kSub];
                for (int i = 0; i < n; ++i) { pl[i] = L[i]; pr[i] = R[i]; }
                module(ord[k], pl, pr, n, want[ord[k]]);
                for (int i = 0; i < n; ++i) { sl[i] += 0.5f * pl[i]; sr[i] += 0.5f * pr[i]; }
            }
            for (int i = 0; i < n; ++i) { L[i] = sl[i]; R[i] = sr[i]; }
        }
        else
        {
            for (int k = 0; k < 4; ++k)
            {
                module(ord[k], L, R, n, want[ord[k]]);
                if (bend && s_.bBus > 0.0f && k < 3)
                    for (int i = 0; i < n; ++i) { L[i] = tanhF(busG * L[i]) * busN; R[i] = tanhF(busG * R[i]) * busN; }
            }
        }

        if (bend) bent(L, R, n);

        // MIX: dry .. wet
        const float mx = u01(kn_[3]);
        for (int i = 0; i < n; ++i) { L[i] = dL[i] + mx * (L[i] - dL[i]); R[i] = dR[i] + mx * (R[i] - dR[i]); }

        // CAPTURE post-FX: recorded after the mix, the loop is laid on top
        if (!s_.capturePre) capture(L, R, n);

        if (bend && s_.bLoop > 0.0f)
        {
            for (int i = 0; i < n; ++i) { loopBuf_[0][i] = L[i]; loopBuf_[1][i] = R[i]; }
            loopN_ = n;
        }

        // OUTPUT LEVEL, the soft clip near full scale, then the engage fade against the dry input
        const float og = out_;
        const float de = (e1 - e0) / (float)n;
        float e = e0;
        for (int i = 0; i < n; ++i)
        {
            e += de;
            const float yl = softKnee(L[i] * og, 0.85f, 0.97f), yr = softKnee(R[i] * og, 0.85f, 0.97f);
            oL[i] = flush(inL[i] + e * (yl - inL[i]));
            oR[i] = flush(inR[i] + e * (yr - inR[i]));
            if (!std::isfinite(oL[i])) oL[i] = 0.0f;
            if (!std::isfinite(oR[i])) oR[i] = 0.0f;
        }
        if (e1 <= 0.0f && s_.trails)   // bypassed with trails: the tail still comes through
        {
            for (int i = 0; i < n; ++i) { oL[i] = inL[i] + (L[i] - dL[i]) * og; oR[i] = inR[i] + (R[i] - dR[i]) * og; }
        }
    }

    void bent(float* L, float* R, int n)
    {
        const float dt = (float)n / fs_;
        if (s_.bClock > 0.0f)
        {
            const float wob = clkW_.step(0.7f + 2.0f * s_.bClock, dt);
            const float base = 0.004f * fs_;
            const float depth = s_.bClock * 0.0032f * fs_;
            const double inc = 5.5 / (double)fs_;
            for (int i = 0; i < n; ++i)
            {
                const float fl = s_.bClock * 0.0004f * fs_ * sinP((float)clkPh_);
                clkPh_ += inc; if (clkPh_ >= 1.0) clkPh_ -= 1.0;
                clk_[0].write(L[i]); clk_[1].write(R[i]);
                L[i] = clk_[0].readLin(base + depth * wob + fl);
                R[i] = clk_[1].readLin(base + depth * wob - fl);
            }
        }
        if (s_.bStutter > 0.0f)
        {
            if (stutLeft_ <= 0 && rng_.uni() < s_.bStutter * 0.045f)
            {
                static const float ms[4] = { 60.0f, 90.0f, 125.0f, 180.0f };
                stutLen_ = ms[rng_.next() & 3] * 0.001f * fs_;
                stutLeft_ = (int)(stutLen_ * (float)(2 + (rng_.next() % 5)));
                stutPos_ = 0.0f;
                stutBase_ = stutLen_ + 4.0f;
            }
            for (int i = 0; i < n; ++i)
            {
                stut_[0].write(L[i]); stut_[1].write(R[i]);
                if (stutLeft_ > 0)
                {
                    const float t = stutPos_ / stutLen_;
                    const float edge = std::min(1.0f, std::min(t, 1.0f - t) * stutLen_ / (0.003f * fs_));
                    const float d = stutBase_ - stutPos_ + 1.0f;
                    L[i] = lerp(L[i], stut_[0].readLin(std::max(2.0f, d)), edge);
                    R[i] = lerp(R[i], stut_[1].readLin(std::max(2.0f, d)), edge);
                    stutPos_ += 1.0f;
                    stutBase_ += 1.0f;
                    if (stutPos_ >= stutLen_) stutPos_ = 0.0f, stutBase_ = stutLen_ + 4.0f;
                    --stutLeft_;
                }
            }
        }
        if (s_.bBits > 0.0f)
        {
            const float q = std::pow(2.0f, 15.0f - 12.0f * s_.bBits);
            const int holdN = 1 + (int)(s_.bBits * s_.bBits * 7.0f);
            for (int i = 0; i < n; ++i)
            {
                if (++bitCnt_ >= holdN) { bitCnt_ = 0; bitHold_[0] = std::round(L[i] * q) / q; bitHold_[1] = std::round(R[i] * q) / q; }
                L[i] = bitHold_[0]; R[i] = bitHold_[1];
            }
        }
        if (s_.bXtalk > 0.0f)
        {
            const float x = s_.bXtalk * 0.45f, nrm = 1.0f / (1.0f + x);
            const float hz = 1200.0f + 1900.0f * (0.5f + 0.5f * xtW_.step(0.4f, dt));
            const double inc = (double)hz / (double)fs_;
            xtEnv_.set(4.0f, 180.0f, fs_);
            for (int i = 0; i < n; ++i)
            {
                const float e = xtEnv_.run(0.5f * (L[i] + R[i]));
                const float wh = std::sin(kTwoPi * (float)xtPh_) * s_.bXtalk * 0.09f * std::min(e * 3.0f, 0.4f);
                xtPh_ += inc; if (xtPh_ >= 1.0) xtPh_ -= 1.0;
                const float l = L[i], r = R[i];
                L[i] = (l + x * r) * nrm + wh;
                R[i] = (r + x * l) * nrm - wh;
            }
        }
    }

    // CAPTURE: hold-to-record looper / sustainer, up to 30 s (16-bit, stereo)
    void capture(float* L, float* R, int n)
    {
        const int want = s_.capture;
        if (want != capWant_)
        {
            if (want == 1) { capRec_ = true; capPlay_ = false; capW_ = 0; }
            else if (want == 2 && capRec_) startPlay();
            else if (want == 0) { capRec_ = false; capPlay_ = false; capLen_ = 0; }
            capWant_ = want;
        }
        if (!L) { if (capRec_) capW_ = std::min(capW_ + n, capLimit()); return; }
        const float k = 32767.0f;
        if (capRec_)
        {
            const int lim = capLimit();
            for (int i = 0; i < n && capW_ < lim; ++i, ++capW_)
            {
                cap_[(size_t)capW_ * 2] = (int16_t)std::lround(std::clamp(L[i], -1.0f, 1.0f) * k);
                cap_[(size_t)capW_ * 2 + 1] = (int16_t)std::lround(std::clamp(R[i], -1.0f, 1.0f) * k);
            }
            if (capW_ >= lim) { startPlay(); capAuto_ = true; capWant_ = 2; }
        }
        else if (capPlay_ && capLen_ > 0)
        {
            const float inv = 1.0f / k;
            for (int i = 0; i < n; ++i)
            {
                float yl, yr;
                if (capSustain_)
                {
                    // two heads half a loop apart, each under a Hann window: a seamless pad
                    const double p1 = capPos_, p2 = std::fmod(capPos_ + 0.5 * capLen_, (double)capLen_);
                    const float w1 = 0.5f - 0.5f * std::cos(kTwoPi * (float)(p1 / capLen_)), w2 = 1.0f - w1;
                    const int i1 = (int)p1, i2 = (int)p2;
                    yl = (cap_[(size_t)i1 * 2] * w1 + cap_[(size_t)i2 * 2] * w2) * inv;
                    yr = (cap_[(size_t)i1 * 2 + 1] * w1 + cap_[(size_t)i2 * 2 + 1] * w2) * inv;
                    capPos_ += 1.0; if (capPos_ >= capLen_) capPos_ -= capLen_;
                }
                else
                {
                    // a loop with a 20 ms crossfade over the seam
                    const int X = capXf_;
                    int p = (int)capPos_;
                    yl = cap_[(size_t)p * 2] * inv;
                    yr = cap_[(size_t)p * 2 + 1] * inv;
                    if (p >= capLen_ - X)
                    {
                        const float t = (float)(capLen_ - p) / (float)X;
                        const int q = p - (capLen_ - X);
                        yl = yl * t + cap_[(size_t)q * 2] * inv * (1.0f - t);
                        yr = yr * t + cap_[(size_t)q * 2 + 1] * inv * (1.0f - t);
                    }
                    capPos_ += 1.0;
                    if ((int)capPos_ >= capLen_) capPos_ = (double)X;
                }
                capFade_ = std::min(1.0f, capFade_ + 1.0f / (0.01f * fs_));
                L[i] += yl * capFade_;
                R[i] += yr * capFade_;
            }
        }
    }
    int capLimit() const { return std::min(capFrames_, (int)(kCaptureSec * fs_)); }
    void startPlay()
    {
        capRec_ = false;
        capLen_ = capW_;
        if (capLen_ < (int)(0.05f * fs_)) { capPlay_ = false; capLen_ = 0; return; }
        capSustain_ = capLen_ < (int)(1.6f * fs_);
        capXf_ = std::min((int)(0.02f * fs_), capLen_ / 4);
        capPos_ = capSustain_ ? 0.0 : (double)capXf_;
        capPlay_ = true;
        capFade_ = 0.0f;
    }

    Settings s_;
    float fs_ = 48000.0f;
    Character chr_;
    Movement move_;
    Diffusion diff_;
    Texture tex_;
    Fade fade_[4], eng_;
    int cur_[4] = { -1, -1, -1, -1 };
    float kn_[4] = {}, am_[4] = {}, vol_[4] = {}, sens_ = 1.0f, out_ = 1.0f, dm_ = 0.0f, dd_ = 0.0f;
    float smoothA_ = 0.1f;
    bool smoothFirst_ = true;
    // capture
    std::vector<int16_t> cap_;
    int capFrames_ = 0, capW_ = 0, capLen_ = 0, capXf_ = 1, capWant_ = 0;
    double capPos_ = 0.0;
    float capFade_ = 0.0f;
    bool capRec_ = false, capPlay_ = false, capSustain_ = false, capAuto_ = false;
    // bent
    Ring stut_[2], clk_[2];
    int stutLeft_ = 0;
    float stutPos_ = 0.0f, stutLen_ = 0.0f, stutBase_ = 0.0f;
    OnePole loopHp_[2];
    float loopBuf_[2][kSub] = {};
    int loopN_ = 1;
    float loopPrev_[2] = {};
    float bitHold_[2] = {};
    int bitCnt_ = 0, busy_ = 0;
    Wander clkW_, xtW_;
    double clkPh_ = 0.0, xtPh_ = 0.0;
    Env xtEnv_, loopEnv_;
    Rng rng_;
};

}  // namespace prz
