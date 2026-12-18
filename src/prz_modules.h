// prz_modules.h - the four Prismz modules, five effects each. Every module processes one sub-block (at most kSub
// frames) in place. Controls arrive already smoothed (prz_engine.h).
//
// SPDX-License-Identifier: MIT
//
//   CHARACTER  Drive / Sweeten / Fuzz / Howl / Swell        TILT (tone + drive shape), AMOUNT, SENSITIVITY
//   MOVEMENT   Doubler / Vibrato / Phaser / Tremolo / Pitch RATE, AMOUNT, DRIFT
//   DIFFUSION  Cascade / Reels / Space / Collage / Reverse  TIME, AMOUNT, DRIFT   (EFFECT VOL scales the wet only)
//   TEXTURE    Filter / Squash / Cassette / Broken / Interference   AMOUNT (+ the FILTER style)
//
// Every algorithm here is our own reading of the pedal's manual; no code or data from the pedal is used.

#pragma once

#include "prz_dsp.h"

namespace prz {

constexpr int kSub = 32;            // control rate: coefficients and LFOs update every 32 frames
constexpr float kRef = 0.3f;        // the level (peak) the drives are normalised to: a typical MPC track peak

struct Ctl
{
    float fs = 48000.0f;
    float knob = 0.5f;              // TILT / RATE / TIME / (unused for Texture)
    float amt = 0.5f;               // AMOUNT
    float drift = 0.0f;             // DRIFT (Movement, Diffusion)
    float sens = 1.0f;              // Character: input gain into the drives (calibration x SENSITIVITY)
    float wetVol = 1.0f;            // Diffusion: EFFECT VOL scales the wet only
    int style = 1;                  // Texture FILTER style: 0 LPF, 1 Tilt, 2 HPF
    bool synced = false;            // tap or MPC tempo: rates and times pick beat divisions
    float bpm = 120.0f;
};

// beat divisions for synced modulation (beats per LFO cycle) and synced delays (beats)
constexpr float kLfoBeats[13] = { 8.0f, 4.0f, 3.0f, 2.0f, 1.5f, 1.0f, 0.75f, 0.5f, 1.0f / 3.0f, 0.25f, 1.0f / 6.0f, 0.125f, 0.0625f };
constexpr float kDelayBeats[8] = { 0.0625f, 1.0f / 12.0f, 0.125f, 1.0f / 6.0f, 0.1875f, 0.25f, 1.0f / 3.0f, 0.375f };
inline float syncLfoHz(float knob, float bpm) { const int i = std::clamp((int)(u01(knob) * 12.999f), 0, 12); return bpm / 60.0f / kLfoBeats[i]; }

// =====================================================================================================================
// CHARACTER
// =====================================================================================================================
struct Character
{
    float fs = 48000.0f;
    Tilt tilt[2];
    OnePole post[2], fuzzHp[2];
    DcBlock dc[2];
    Svf howl[2];
    Env env, fast, slow, howlEnv;
    float swellG = 0.0f, swellTarget = 0.0f;
    int cool = 0;
    bool held = false;

    void prepare(float sr) { fs = sr; for (auto& d : dc) d.set(fs); reset(); }
    void reset()
    {
        for (int c = 0; c < 2; ++c) { tilt[c].reset(); post[c].reset(); fuzzHp[c].reset(); dc[c].reset(); howl[c].reset(); }
        env.reset(); fast.reset(); slow.reset(); howlEnv.reset();
        swellG = swellTarget = 0.0f; cool = 0; held = false;
    }

    void run(int fx, float* L, float* R, int n, const Ctl& c)
    {
        float* ch[2] = { L, R };
        const float tiltDb = (c.knob - 0.5f) * 24.0f;
        const float a = u01(c.amt);
        for (int k = 0; k < 2; ++k) tilt[k].set(tiltDb, 800.0f, fs);
        switch (fx)
        {
            case 0:   // DRIVE: tube-ish, asymmetric, warm preamp .. full overdrive
            {
                const float g = dbg(a * 34.0f) * c.sens;
                const float mk = 0.2f / tanhF(g * 0.2f);
                for (int k = 0; k < 2; ++k) post[k].setHz(lerp(11000.0f, 5500.0f, a), fs);
                for (int k = 0; k < 2; ++k)
                    for (int i = 0; i < n; ++i)
                    {
                        const float u = g * tilt[k].run(ch[k][i]);
                        const float t = tanhF(u + 0.15f * u / (1.0f + std::fabs(u)));
                        ch[k][i] = post[k].lp(dc[k].run(t * mk));
                    }
                break;
            }
            case 1:   // SWEETEN: EQ, a gentle compressor and a little saturation as AMOUNT rises
            {
                env.set(8.0f, 160.0f, fs);
                const float thr = 0.16f / c.sens;
                const float ratio = 1.0f + 3.0f * a;
                const float ex = 1.0f / ratio - 1.0f;
                const float s = 1.0f + 2.2f * a;
                const float mk = kRef / tanhF(s * kRef) * dbg(2.5f * a);
                for (int i = 0; i < n; ++i)
                {
                    const float e = env.run(0.5f * (L[i] + R[i]));
                    const float gr = e > thr ? std::pow(e / thr, ex) : 1.0f;
                    for (int k = 0; k < 2; ++k) ch[k][i] = tanhF(s * gr * tilt[k].run(ch[k][i])) * mk;
                }
                break;
            }
            case 2:   // FUZZ: TILT moves the tone, the input coupling (transients) and the bias (sputter at the ends)
            {
                const float g = dbg(16.0f + a * 30.0f) * c.sens;
                const float bias = (c.knob - 0.5f) * 0.9f;
                for (int k = 0; k < 2; ++k)
                {
                    fuzzHp[k].setHz(expMap(c.knob, 50.0f, 700.0f), fs);
                    post[k].setHz(expMap(c.knob, 2200.0f, 7500.0f), fs);
                }
                const float out = 0.33f * kRef;
                for (int k = 0; k < 2; ++k)
                    for (int i = 0; i < n; ++i)
                    {
                        const float u = g * fuzzHp[k].hp(ch[k][i]) + bias * std::fabs(bias);
                        float y = u / (1.0f + std::fabs(u));            // silicon-ish knee
                        y = std::clamp(1.6f * y, -1.0f, 1.0f);          // then hard
                        ch[k][i] = post[k].lp(dc[k].run(y)) * out;
                    }
                break;
            }
            case 3:   // HOWL: a resonant filter whose cutoff jumps with each note, into a fuzz
            {
                howlEnv.set(2.0f, 220.0f, fs);
                const float base = expMap(c.knob, 160.0f, 2400.0f);
                const float q = 1.5f + a * 9.0f;
                const float g = dbg(6.0f + a * 22.0f) * c.sens;
                float e = howlEnv.z;
                for (int i = 0; i < n; ++i) e = howlEnv.run(0.5f * (L[i] + R[i]));
                const float sweep = std::min(e * 3.0f * c.sens / kRef, 3.0f);
                for (int k = 0; k < 2; ++k) howl[k].set(base * (1.0f + 1.4f * sweep), q, fs);
                const float mk = 0.62f * kRef;
                for (int k = 0; k < 2; ++k)
                    for (int i = 0; i < n; ++i)
                    {
                        float lp, bp, hp;
                        howl[k].run(ch[k][i], lp, bp, hp);
                        const float y = lerp(lp, bp * 1.6f, c.knob);
                        ch[k][i] = tanhF(g * y) * mk;
                    }
                break;
            }
            default:  // SWELL: each new note fades in; AMOUNT = attack and decay, SENSITIVITY = trigger threshold
            {
                fast.set(0.5f, 25.0f, fs);
                slow.set(30.0f, 120.0f, fs);
                const float thr = 0.012f / c.sens;
                const float att = 1.0f / (expMap(a, 0.04f, 2.2f) * fs);
                const float dec = 1.0f - std::exp(-1.0f / (expMap(a, 0.15f, 3.5f) * fs));
                const float duck = 1.0f / (0.006f * fs);
                for (int i = 0; i < n; ++i)
                {
                    const float m = 0.5f * (std::fabs(L[i]) + std::fabs(R[i]));
                    const float f = fast.run(m), s = slow.run(m);
                    if (cool > 0) --cool;
                    if (f > thr && f > 2.2f * s + 0.25f * thr && cool == 0) { held = true; swellTarget = 0.0f; cool = (int)(0.06f * fs); }
                    if (held)
                    {
                        if (swellTarget == 0.0f) { swellG -= duck; if (swellG <= 0.0f) { swellG = 0.0f; swellTarget = 1.0f; } }
                        else swellG = std::min(1.0f, swellG + att);
                        if (f < 0.5f * thr) held = false;
                    }
                    else swellG += dec * (0.0f - swellG);
                    const float gg = swellG * swellG * (3.0f - 2.0f * swellG);
                    L[i] = tilt[0].run(L[i]) * gg;
                    R[i] = tilt[1].run(R[i]) * gg;
                }
                break;
            }
        }
    }
};

// =====================================================================================================================
// MOVEMENT
// =====================================================================================================================
struct Movement
{
    float fs = 48000.0f;
    Ring ring[2];
    Wander w[4];
    Ap1 ap[2][12];
    DcBlock phDc[2];
    float fbState[2] = { 0, 0 };
    double ph = 0.0;
    float pPh = 0.0f;               // pitch shifter grain phase
    float hold[2] = { 0, 0 };
    int holdCnt = 0;
    float trMod = 1.0f;
    Rng rng;

    void alloc(float maxFs) { for (auto& r : ring) r.alloc((uint32_t)(0.17f * maxFs)); }
    void prepare(float sr) { fs = sr; for (auto& d : phDc) d.set(fs); reset(); }
    void reset()
    {
        for (auto& r : ring) r.clear();
        for (auto& d : phDc) d.reset();
        for (int i = 0; i < 4; ++i) { w[i].reset(); w[i].seed(0x51u + 977u * (uint32_t)i); }
        for (auto& c : ap) for (auto& s : c) s.reset();
        fbState[0] = fbState[1] = 0.0f;
        ph = 0.0; pPh = 0.0f; hold[0] = hold[1] = 0.0f; holdCnt = 0; trMod = 1.0f;
        rng.seed(0xC0FFEEu);
    }

    float lfoHz(const Ctl& c, float lo, float hi) const { return c.synced ? syncLfoHz(c.knob, c.bpm) : expMap(c.knob, lo, hi); }

    void run(int fx, float* L, float* R, int n, const Ctl& c)
    {
        const float a = u01(c.amt), d = u01(c.drift);
        const float dt = (float)n / fs;
        switch (fx)
        {
            case 0:   // DOUBLER: two re-takes, one per side, tight doubling .. slapback
            {
                const float base = expMap(c.knob, 0.011f, 0.115f) * fs;
                const float m1 = w[0].step(0.7f, dt), m2 = w[1].step(0.55f, dt);
                const float b1 = w[2].step(2.7f, dt), b2 = w[3].step(3.1f, dt);
                const float burst = d * d * 0.0045f * fs;
                const float dL0 = base + 0.0007f * fs * m1 + burst * b1;
                const float dR0 = base * 1.31f + 0.0007f * fs * m2 + burst * b2;
                const float g = 0.92f * a, norm = 1.0f / (1.0f + 0.42f * a);
                for (int i = 0; i < n; ++i)
                {
                    const float mono = 0.5f * (L[i] + R[i]);
                    ring[0].write(mono);
                    const float yl = ring[0].readCubic(dL0);
                    const float yr = ring[0].readCubic(dR0);
                    L[i] = (L[i] + g * yl) * norm;
                    R[i] = (R[i] + g * yr) * norm;
                }
                break;
            }
            case 1:   // VIBRATO: sine .. random tape warble (DRIFT), DRIFT also widens it
            {
                const float hz = lfoHz(c, 0.1f, 12.0f);
                const float depth = a * 0.0042f * fs, centre = 0.0062f * fs;
                const double inc = (double)hz / (double)fs;
                for (int i = 0; i < n; ++i)
                {
                    const float s0 = sinP((float)ph), s1 = sinP((float)ph + 0.25f * d);
                    ph += inc; if (ph >= 1.0) ph -= 1.0;
                    if ((i & 7) == 0) { w[0].step(hz * 1.4f, 8.0f / fs); w[1].step(hz * 1.2f, 8.0f / fs); }
                    const float mL = lerp(s0, w[0].cur, d), mR = lerp(s1, w[1].cur, d);
                    ring[0].write(L[i]); ring[1].write(R[i]);
                    L[i] = ring[0].readCubic(centre + depth * mL);
                    R[i] = ring[1].readCubic(centre + depth * mR);
                }
                break;
            }
            case 2:   // PHASER: 2 .. 12 stages as AMOUNT rises, DRIFT roughens the sweep
            {
                const float hz = lfoHz(c, 0.04f, 8.0f);
                const int stages = 2 * (1 + (int)std::lround(a * 5.0f));
                const float fb = 0.12f + 0.5f * a;
                const float depth = 0.45f + 0.55f * a;
                const double inc = (double)hz / (double)fs;
                const float wr = w[0].step(hz * 2.3f + 0.3f, dt);
                float co[2];
                for (int k = 0; k < 2; ++k)
                {
                    float m = 0.5f + 0.5f * sinP((float)ph + (k ? 0.18f : 0.0f));
                    m = u01(lerp(m, 0.5f + 0.5f * wr, 0.6f * d));
                    const float fc = expMap(0.5f + depth * (m - 0.5f), 160.0f, 3800.0f);
                    const float t = std::tan(kPi * fc / fs);
                    co[k] = (t - 1.0f) / (t + 1.0f);
                }
                ph += inc * n; ph -= std::floor(ph);
                float* chn[2] = { L, R };
                for (int k = 0; k < 2; ++k)
                    for (int i = 0; i < n; ++i)
                    {
                        float y = chn[k][i] + fb * fbState[k];
                        for (int s = 0; s < stages; ++s) y = ap[k][s].run(y, co[k]);
                        fbState[k] = flush(tanhF(y));
                        chn[k][i] = phDc[k].run(0.68f * (chn[k][i] + y));
                    }
                break;
            }
            case 3:   // TREMOLO: soft flutter .. square chop; DRIFT varies rate and depth
            {
                const float wr = w[0].step(0.8f, dt), wd = w[1].step(1.3f, dt);
                const float hz = lfoHz(c, 0.6f, 14.0f) * (1.0f + 0.35f * d * wr);
                const float depth = u01(a * (1.0f - 0.45f * d * (0.5f + 0.5f * wd)));
                const float k = 1.0f + 14.0f * a * a;
                const float nk = 1.0f / tanhF(k);
                const double inc = (double)hz / (double)fs;
                for (int i = 0; i < n; ++i)
                {
                    const float s = tanhF(k * sinP((float)ph)) * nk;
                    ph += inc; if (ph >= 1.0) ph -= 1.0;
                    const float g = 1.0f - depth * (0.5f - 0.5f * s);
                    L[i] *= g; R[i] *= g;
                }
                break;
            }
            default:  // PITCH: -1 .. +1 octave (RATE, centre = none), AMOUNT = wet mix, DRIFT = lo-fi + unsteady
            {
                float semis = (c.knob - 0.5f) * 24.0f;
                if (std::fabs(semis) < 0.35f) semis = 0.0f;
                semis += d * 0.45f * w[0].step(1.7f, dt);
                const float ratio = std::pow(2.0f, semis / 12.0f);
                const float win = 0.055f * fs;
                const float inc = (1.0f - ratio) / win;
                const float wg = std::sin(a * 0.5f * kPi), dg = std::cos(a * 0.5f * kPi);
                const int holdN = 1 + (int)(d * d * 7.0f);
                const float q = d > 0.02f ? std::pow(2.0f, 15.0f - 11.0f * d) : 0.0f;
                for (int i = 0; i < n; ++i)
                {
                    ring[0].write(L[i]); ring[1].write(R[i]);
                    pPh += inc; pPh -= std::floor(pPh);
                    const float p2 = pPh + 0.5f - std::floor(pPh + 0.5f);
                    const float g1 = 0.5f - 0.5f * std::cos(kTwoPi * pPh), g2 = 1.0f - g1;
                    float y[2];
                    for (int k = 0; k < 2; ++k)
                        y[k] = ring[k].readLin(3.0f + pPh * win) * g1 + ring[k].readLin(3.0f + p2 * win) * g2;
                    if (d > 0.02f)
                    {
                        if (++holdCnt >= holdN) { holdCnt = 0; hold[0] = std::round(y[0] * q) / q; hold[1] = std::round(y[1] * q) / q; }
                        y[0] = hold[0]; y[1] = hold[1];
                    }
                    L[i] = dg * L[i] + wg * y[0];
                    R[i] = dg * R[i] + wg * y[1];
                }
                break;
            }
        }
    }
};

// =====================================================================================================================
// DIFFUSION
// =====================================================================================================================
struct Diffusion
{
    float fs = 48000.0f;
    Ring ring[2];
    float curD = 0.0f, curD2 = 0.0f;
    bool first = true;
    OnePole lp[2], hp[2];
    Wander w[4];
    double ph = 0.0, ph2 = 0.0;
    Rng rng;
    // SPACE: an 8-line feedback delay network behind four diffusers a side
    Ring line[8];
    OnePole damp[8], inHp[2];
    ApRing diff[2][4];
    // COLLAGE: an extra double-speed head that DRIFT throws in
    float gPos = 0.0f, gLen = 0.0f, gD0 = 0.0f;
    bool gOn = false;
    // REVERSE: two backwards heads
    float rPh = 0.0f;

    void alloc(float maxFs)
    {
        for (auto& r : ring) r.alloc((uint32_t)(2.6f * maxFs));
        for (auto& l : line) l.alloc((uint32_t)(0.17f * maxFs));
        for (auto& s : diff) for (auto& a : s) a.r.alloc((uint32_t)(0.03f * maxFs));
    }
    void prepare(float sr)
    {
        fs = sr;
        static const float dms[2][4] = { { 4.77f, 3.59f, 12.73f, 9.31f }, { 5.21f, 3.27f, 11.87f, 8.63f } };
        for (int s = 0; s < 2; ++s) for (int i = 0; i < 4; ++i) diff[s][i].d = dms[s][i] * 0.001f * fs;
        reset();
    }
    void reset()
    {
        for (auto& r : ring) r.clear();
        for (auto& l : line) l.clear();
        for (auto& s : diff) for (auto& a : s) a.r.clear();
        for (auto& f : lp) f.reset();
        for (auto& f : hp) f.reset();
        for (auto& f : damp) f.reset();
        for (auto& f : inHp) f.reset();
        for (int i = 0; i < 4; ++i) { w[i].reset(); w[i].seed(0x77u + 131u * (uint32_t)i); }
        first = true; ph = ph2 = 0.0; rng.seed(0xD1FFu); gOn = false; rPh = 0.0f;
    }

    // a delay time in samples: free (exponential TIME) or a beat division (tap / MPC tempo)
    float delaySamples(const Ctl& c, float lo, float hi) const
    {
        float s;
        if (c.synced) { const int i = std::clamp((int)(u01(c.knob) * 7.999f), 0, 7); s = kDelayBeats[i] * 4.0f * 60.0f / c.bpm; }
        else s = expMap(c.knob, lo, hi);
        return std::min(s * fs, ring[0].maxDelay() - 64.0f);
    }

    void echo(float* L, float* R, int n, const Ctl& c, bool tape)
    {
        const float a = u01(c.amt), d = u01(c.drift);
        const float target = delaySamples(c, tape ? 0.055f : 0.045f, tape ? 0.65f : 0.6f);
        if (first) { curD = target; first = false; }
        const float slew = 1.0f - std::exp(-1.0f / ((tape ? 0.20f : 0.12f) * fs));
        const float fb = a * (tape ? 1.08f : 1.12f);
        const float dt = (float)n / fs;
        for (int k = 0; k < 2; ++k)
        {
            lp[k].setHz(tape ? lerp(6000.0f, 2400.0f, d) : lerp(2300.0f, 1100.0f, d), fs);
            hp[k].setHz(tape ? 130.0f : 90.0f, fs);
        }
        float modS;
        if (tape)
        {
            const float wow = w[0].step(0.55f, dt) * (0.0005f + 0.0018f * d);
            modS = wow * fs;
        }
        else modS = w[0].step(0.45f, dt) * (0.00025f + 0.0016f * d) * fs;
        const float drop = tape ? 1.0f - d * 0.85f * std::max(0.0f, w[1].step(1.1f, dt)) : 1.0f;
        const double inc = 6.3 / (double)fs;
        const float wetG = (tape ? 0.62f : 0.55f) * c.wetVol / (1.0f + (tape ? 0.9f : 1.3f) * std::min(fb, 1.0f));
        for (int i = 0; i < n; ++i)
        {
            curD += slew * (target - curD);
            float m = modS;
            if (tape) { m += 0.00009f * fs * sinP((float)ph); ph += inc; if (ph >= 1.0) ph -= 1.0; }
            float y[2];
            y[0] = ring[0].readCubic(curD + m);
            y[1] = ring[1].readCubic(curD * 1.013f + m);
            for (int k = 0; k < 2; ++k)
            {
                float f = hp[k].hp(lp[k].lp(y[k])) * drop;
                if (tape) f = tanhF(1.5f * f) * (1.0f / 1.5f) + 0.04f * f * f;
                else f = tanhF(f * 1.2f) * (1.0f / 1.2f);
                if (d > 0.0f) f += d * 0.0012f * rng.bi();
                const float* src = k ? R : L;
                ring[k].write(flush(src[i] + fb * f));
            }
            L[i] += wetG * y[0];
            R[i] += wetG * y[1];
        }
    }

    void space(float* L, float* R, int n, const Ctl& c)
    {
        static const float base[8] = { 29.7f, 37.1f, 41.1f, 43.7f, 53.3f, 59.9f, 67.3f, 79.1f };
        const float t = u01(c.knob), a = u01(c.amt), d = u01(c.drift);
        const float size = lerp(0.32f, 1.5f, std::pow(t, 0.8f));
        const float rt = expMap(t, 0.35f, 18.0f);
        const float dampHz = expMap(t, 2600.0f, 8800.0f);
        float len[8], g[8];
        for (int i = 0; i < 8; ++i)
        {
            len[i] = std::min(base[i] * size * 0.001f * fs, line[i].maxDelay() - 8.0f);
            g[i] = std::pow(10.0f, -3.0f * len[i] / (rt * fs));
            damp[i].setHz(dampHz * (1.0f - 0.04f * (float)i), fs);
        }
        const float dt = (float)n / fs;
        float mod[4];
        for (int i = 0; i < 4; ++i) mod[i] = w[i].step(0.3f + 0.21f * (float)i, dt) * (0.00008f + 0.0011f * d) * fs;
        const float wet = std::sin(a * 0.5f * kPi) * c.wetVol * 1.15f / std::sqrt(1.0f + 0.12f * rt);
        const float dry = std::cos(a * 0.5f * kPi);
        const float dg = 0.62f;
        inHp[0].setHz(35.0f, fs); inHp[1].setHz(35.0f, fs);
        for (int i = 0; i < n; ++i)
        {
            float in[2] = { inHp[0].hp(L[i]), inHp[1].hp(R[i]) };
            for (int s = 0; s < 2; ++s) for (int j = 0; j < 4; ++j) in[s] = diff[s][j].run(in[s], dg);
            float x[8];
            for (int j = 0; j < 8; ++j)
                x[j] = damp[j].lp(j < 4 ? line[j].readLin(len[j] + mod[j]) : line[j].readLin(len[j])) * g[j];
            // the outputs are tapped before the mixing matrix, with alternating signs: balanced, decorrelated, no DC
            const float yl = 0.5f * (x[0] - x[2] + x[4] - x[6] + 0.5f * (x[1] - x[7]));
            const float yr = 0.5f * (x[1] - x[3] + x[5] - x[7] + 0.5f * (x[0] - x[6]));
            // Hadamard 8 (unnormalised butterflies, then x 1/sqrt(8))
            for (int h = 1; h < 8; h <<= 1)
                for (int j = 0; j < 8; j += 2 * h)
                    for (int q = j; q < j + h; ++q) { const float u = x[q], v = x[q + h]; x[q] = u + v; x[q + h] = u - v; }
            const float nrm = 0.35355339f;
            for (int j = 0; j < 8; ++j) line[j].write(flush(x[j] * nrm + ((j & 1) ? in[1] : in[0]) * 0.5f));
            L[i] = dry * L[i] + wet * yl;
            R[i] = dry * R[i] + wet * yr;
        }
    }

    void collage(float* L, float* R, int n, const Ctl& c)
    {
        const float a = u01(c.amt), d = u01(c.drift);
        float target;
        if (c.synced) { static const float bt[8] = { 0.125f, 0.25f, 1.0f / 3.0f, 0.5f, 0.75f, 1.0f, 1.5f, 2.0f };
                        target = bt[std::clamp((int)(u01(c.knob) * 7.999f), 0, 7)] * 60.0f / c.bpm * fs; }
        else target = expMap(c.knob, 0.03f, 2.0f) * fs;
        target = std::min(target, ring[0].maxDelay() - 64.0f);
        if (first) { curD = target; first = false; }
        const float fb = a * 1.04f;
        const float glide = 1.0f / (0.09f * fs);
        const float dt = (float)n / fs;
        const float pm = w[0].step(0.9f, dt) * d * 0.0015f * fs;
        for (int k = 0; k < 2; ++k) { lp[k].setHz(9500.0f, fs); hp[k].setHz(60.0f, fs); }
        // DRIFT: now and then a double-speed replay of the last loop joins in
        if (!gOn && d > 0.0f && rng.uni() < d * 1.6f * dt)
        {
            gLen = std::min(0.5f * curD, 0.9f * fs);
            if (gLen > 0.02f * fs) { gOn = true; gPos = 0.0f; gD0 = std::min(curD, ring[0].maxDelay() - 8.0f); }
        }
        const float wetG = 0.75f * c.wetVol / (1.0f + 0.6f * std::min(fb, 1.0f));
        for (int i = 0; i < n; ++i)
        {
            // the read head chases TIME at half .. double speed: knob moves bend the pitch, and the bends go round
            curD += std::clamp((target - curD) * glide, -1.0f, 1.0f);
            float y[2] = { ring[0].readCubic(curD + pm), ring[1].readCubic(curD + pm) };
            if (gOn)
            {
                const float t = gPos / gLen;
                const float wnd = 0.5f - 0.5f * std::cos(kTwoPi * t);
                const float dd = std::max(4.0f, gD0 - gPos);
                y[0] += 0.7f * wnd * ring[0].readLin(dd);
                y[1] += 0.7f * wnd * ring[1].readLin(dd);
                gPos += 1.0f;
                if (gPos >= gLen) gOn = false;
            }
            for (int k = 0; k < 2; ++k)
            {
                const float f = tanhF(hp[k].hp(lp[k].lp(y[k])));
                const float* src = k ? R : L;
                ring[k].write(flush(src[i] + fb * f));
            }
            L[i] += wetG * y[0];
            R[i] += wetG * y[1];
        }
    }

    void reverse(float* L, float* R, int n, const Ctl& c)
    {
        const float a = u01(c.amt), d = u01(c.drift);
        float sp = std::pow(2.0f, (u01(c.knob) - 0.5f) * 2.0f);
        if (std::fabs(c.knob - 0.5f) < 0.02f) sp = 1.0f;
        sp *= 1.0f + d * 0.03f * w[0].step(1.3f, (float)n / fs);
        float grain = c.synced ? 60.0f / c.bpm * fs : 0.55f * fs;
        grain = std::clamp(grain, 0.12f * fs, (ring[0].maxDelay() - 16.0f) / (1.0f + sp));
        const float inc = 1.0f / grain;
        const float wg = std::sin(a * 0.5f * kPi) * c.wetVol, dg = std::cos(a * 0.5f * kPi);
        const float fb = 0.3f;
        for (int i = 0; i < n; ++i)
        {
            rPh += inc; if (rPh >= 1.0f) rPh -= 1.0f;
            const float p2 = rPh + 0.5f - std::floor(rPh + 0.5f);
            const float g1 = 0.5f - 0.5f * std::cos(kTwoPi * rPh), g2 = 1.0f - g1;
            const float d1 = 3.0f + rPh * grain * (1.0f + sp), d2 = 3.0f + p2 * grain * (1.0f + sp);
            float y[2];
            for (int k = 0; k < 2; ++k) y[k] = ring[k].readLin(d1) * g1 + ring[k].readLin(d2) * g2;
            ring[0].write(flush(L[i] + fb * y[0]));
            ring[1].write(flush(R[i] + fb * y[1]));
            L[i] = dg * L[i] + wg * y[0];
            R[i] = dg * R[i] + wg * y[1];
        }
    }

    void run(int fx, float* L, float* R, int n, const Ctl& c)
    {
        switch (fx)
        {
            case 0: echo(L, R, n, c, false); break;   // CASCADE: dark bucket-brigade echo that explodes at the top
            case 1: echo(L, R, n, c, true); break;    // REELS: bright, gritty, wonky tape echo
            case 2: space(L, R, n, c); break;         // SPACE: chamber .. cloud
            case 3: collage(L, R, n, c); break;       // COLLAGE: destructive looping delay
            default: reverse(L, R, n, c); break;      // REVERSE: backwards repeats at half .. double speed
        }
    }
};

// =====================================================================================================================
// TEXTURE
// =====================================================================================================================
struct Texture
{
    float fs = 48000.0f;
    Svf svf[2], band[2], band2[2];
    OnePole lp[2], hp[2], hiss;
    Env env, cmp;
    Ring ring[2];
    Wander w[4];
    Rng rng;
    double ph = 0.0, ph2 = 0.0;
    float sag = 0.0f, sagT = 0.0f, sagTimer = 0.0f;
    int sagPhase = 0;
    float gate = 1.0f, gateTarget = 1.0f;
    int gateCnt = 0, holdCnt = 0;
    float hold[2] = { 0, 0 };
    float pink = 0.0f;

    void alloc(float maxFs) { for (auto& r : ring) r.alloc((uint32_t)(0.3f * maxFs)); }
    void prepare(float sr) { fs = sr; reset(); }
    void reset()
    {
        for (int k = 0; k < 2; ++k) { svf[k].reset(); band[k].reset(); band2[k].reset(); lp[k].reset(); hp[k].reset(); ring[k].clear(); }
        hiss.reset(); env.reset(); cmp.reset();
        for (int i = 0; i < 4; ++i) { w[i].reset(); w[i].seed(0x3Au + 409u * (uint32_t)i); }
        rng.seed(0xBEEFu); ph = ph2 = 0.0; sag = sagT = sagTimer = 0.0f; sagPhase = 0;
        gate = gateTarget = 1.0f; gateCnt = holdCnt = 0; hold[0] = hold[1] = 0.0f; pink = 0.0f;
    }

    void run(int fx, float* L, float* R, int n, const Ctl& c)
    {
        const float a = u01(c.amt);
        const float dt = (float)n / fs;
        float* ch[2] = { L, R };
        switch (fx)
        {
            case 0:   // FILTER: LPF (open fully right), Tilt (open at centre) or HPF (open fully left)
            {
                int mode = -1;    // -1 none, 0 lp, 1 hp
                float fc = 1000.0f;
                if (c.style == 0) { if (a < 0.985f) { mode = 0; fc = expMap(a, 180.0f, 20000.0f); } }
                else if (c.style == 2) { if (a > 0.015f) { mode = 1; fc = expMap(a, 20.0f, 4200.0f); } }
                else
                {
                    if (a < 0.48f) { mode = 0; fc = expMap(a / 0.48f, 260.0f, 20000.0f); }
                    else if (a > 0.52f) { mode = 1; fc = expMap((a - 0.52f) / 0.48f, 20.0f, 2600.0f); }
                }
                if (mode < 0) break;
                for (int k = 0; k < 2; ++k)
                {
                    svf[k].set(fc, 0.9f, fs);
                    for (int i = 0; i < n; ++i) ch[k][i] = mode == 0 ? svf[k].lp(ch[k][i]) : svf[k].hp(ch[k][i]);
                }
                break;
            }
            case 1:   // SQUASH: a heavy compressor that starts to overdrive near the top
            {
                cmp.set(1.5f, 140.0f, fs);
                const float thr = dbg(-6.0f - 30.0f * a) * kRef * 2.0f;
                const float ratio = 2.0f + 12.0f * a;
                const float ex = 1.0f / ratio - 1.0f;
                const float mk = std::min(1.0f / std::pow(std::max(kRef / thr, 1.0f), ex), dbg(12.0f));
                const float od = a > 0.72f ? (a - 0.72f) / 0.28f : 0.0f;
                const float og = 1.0f + 5.0f * od, on = kRef / tanhF(og * kRef);
                for (int i = 0; i < n; ++i)
                {
                    const float e = cmp.run(std::max(std::fabs(L[i]), std::fabs(R[i])));
                    const float g = (e > thr ? std::pow(e / thr, ex) : 1.0f) * mk;
                    for (int k = 0; k < 2; ++k)
                    {
                        float y = ch[k][i] * g;
                        if (od > 0.0f) y = tanhF(og * y) * on;
                        ch[k][i] = softKnee(y, 0.9f);
                    }
                }
                break;
            }
            case 2:   // CASSETTE: saturation, compression, filtering, wow, flutter, hiss; worn out at the top
            {
                env.set(5.0f, 200.0f, fs);
                const float s = 1.0f + 3.2f * a, sn = kRef / tanhF(s * kRef);
                const float wowD = (0.00025f + 0.0024f * a * a) * fs;
                const float flD = (0.00004f + 0.00014f * a) * fs;
                const float wv = w[0].step(0.45f + 0.5f * a, dt);
                const float worn = a > 0.7f ? (a - 0.7f) / 0.3f : 0.0f;
                const float slip = worn * std::max(0.0f, w[1].step(0.7f, dt)) * 0.004f * fs;
                const float dip = 1.0f - worn * 0.75f * std::max(0.0f, w[2].step(1.4f, dt) - 0.3f);
                for (int k = 0; k < 2; ++k) { lp[k].setHz(expMap(1.0f - a, 3600.0f, 16000.0f), fs); hp[k].setHz(40.0f + 110.0f * a, fs); }
                hiss.setHz(3000.0f, fs);
                const double inc = (9.0 + 2.0 * a) / (double)fs;
                const float centre = 0.004f * fs + wowD + slip;
                for (int i = 0; i < n; ++i)
                {
                    const float e = env.run(0.5f * (L[i] + R[i]));
                    const float fl = flD * sinP((float)ph);
                    ph += inc; if (ph >= 1.0) ph -= 1.0;
                    const float nz = hiss.hp(rng.bi()) * a * a * 0.05f * std::min(e * 3.0f + 0.004f, 0.4f);
                    for (int k = 0; k < 2; ++k)
                    {
                        ring[k].write(ch[k][i]);
                        float y = ring[k].readCubic(centre + wowD * wv + fl);
                        y = tanhF(s * hp[k].hp(y)) * sn;
                        ch[k][i] = lp[k].lp(y) * dip + nz;
                    }
                }
                break;
            }
            case 3:   // BROKEN: a motor that sags (pitch drops), with amplitude and frequency wobble
            {
                const float period = lerp(2.6f, 0.55f, a);
                sagTimer -= dt;
                if (sagTimer <= 0.0f && sagPhase == 0)
                {
                    sagPhase = 1;
                    sagT = (0.004f + 0.065f * a * (0.6f + 0.4f * rng.uni())) * fs;
                    sagTimer = period * (0.7f + 0.6f * rng.uni());
                }
                const float riseRate = sagT / (0.32f * period * fs);
                const float fallRate = sagT / (0.07f * fs);
                const double amInc = (4.6 + 2.0 * a) / (double)fs, fmInc = 3.9 / (double)fs;
                const float amD = 0.55f * a, fmD = (0.0002f + 0.0009f * a) * fs;
                for (int i = 0; i < n; ++i)
                {
                    if (sagPhase == 1) { sag += riseRate; if (sag >= sagT) { sag = sagT; sagPhase = 2; } }
                    else if (sagPhase == 2) { sag -= fallRate; if (sag <= 0.0f) { sag = 0.0f; sagPhase = 0; } }
                    const float am = 1.0f - amD * (0.5f + 0.5f * sinP((float)ph));
                    const float fm = fmD * sinP((float)ph2);
                    ph += amInc; if (ph >= 1.0) ph -= 1.0;
                    ph2 += fmInc; if (ph2 >= 1.0) ph2 -= 1.0;
                    for (int k = 0; k < 2; ++k)
                    {
                        ring[k].write(ch[k][i]);
                        ch[k][i] = ring[k].readCubic(0.003f * fs + fmD + fm + sag) * am;
                    }
                }
                break;
            }
            default:  // INTERFERENCE: static, dropouts, a telephone line and a heterodyne whistle, deeper as you turn
            {
                env.set(3.0f, 150.0f, fs);
                const float st = std::min(a / 0.3f, 1.0f);
                const float dr = u01((a - 0.25f) / 0.4f);
                const float tel = u01((a - 0.45f) / 0.3f);
                const float wh = u01((a - 0.7f) / 0.3f);
                for (int k = 0; k < 2; ++k) { band[k].set(1900.0f, 0.8f, fs); band2[k].set(1100.0f, 0.7f, fs); }
                const float whHz = 900.0f + 1500.0f * (0.5f + 0.5f * w[0].step(0.35f, dt));
                const double whInc = (double)whHz / (double)fs;
                const int holdN = std::max(1, (int)(fs / 8000.0f));
                const float q = 128.0f;
                for (int i = 0; i < n; ++i)
                {
                    const float e = env.run(0.5f * (L[i] + R[i]));
                    // dropouts: short mutes, more often as AMOUNT rises
                    if (--gateCnt <= 0)
                    {
                        const bool mute = rng.uni() < dr * 0.35f;
                        gateTarget = mute ? 0.05f : 1.0f;
                        gateCnt = (int)((mute ? 0.012f + 0.05f * rng.uni() : 0.04f + 0.25f * rng.uni()) * fs);
                    }
                    gate += (gateTarget - gate) * 0.01f;
                    const float crackle = (rng.uni() < st * 0.0009f) ? rng.bi() * 0.6f : 0.0f;
                    const float s0 = std::sin(kTwoPi * (float)ph);
                    ph += whInc; if (ph >= 1.0) ph -= 1.0;
                    if (++holdCnt >= holdN) holdCnt = 0;
                    for (int k = 0; k < 2; ++k)
                    {
                        float x = ch[k][i];
                        const float nz = band[k].bp(rng.bi()) * 0.25f * st + crackle;
                        float y = x + nz * std::min(e * 2.5f, 0.35f);
                        if (tel > 0.0f)
                        {
                            float t = band2[k].bp(y) * 3.2f;
                            if (holdCnt == 0) hold[k] = std::round(t * q) / q;
                            y = lerp(y, hold[k], tel);
                        }
                        if (wh > 0.0f) y = lerp(y, y * s0, 0.45f * wh) + s0 * 0.06f * wh * std::min(e * 3.0f, 0.4f);
                        ch[k][i] = softKnee(y * gate, 0.9f);
                    }
                }
                break;
            }
        }
    }
};

}  // namespace prz
