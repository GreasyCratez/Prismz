// Prismz tests, through the real plugin's VST2 entry point: bypass exact, Bend Off bit-identical, MIX 0 = dry, all
// modules off = clean, each of the 20 effects alone (finite, alive, level), the echo time measured, the pitch shifter
// measured, reverse, CAPTURE record / loop / pad / stop, TAP tempo, a GESTURE loop, effect switching without clicks,
// all 24 orders, every program (finite, level-matched), silence, the lamps, CPU.
// Build and run: python tools/run_tests.py
#include "../src/Prismz.cpp"

#include <chrono>
#include <cstdio>
#include <functional>
#include <vector>

static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const double FS = 48000.0;
static VstTimeInfo g_t{};

static VstIntPtr hostCb(AEffect*, VstInt32 op, VstInt32, VstIntPtr, void*, float)
{
    switch (op)
    {
        case audioMasterVersion: return 2400;
        case audioMasterGetSampleRate: return (VstIntPtr)FS;
        case audioMasterGetTime: return (VstIntPtr)&g_t;
        default: return 0;
    }
}

struct Plug
{
    AEffect* e = nullptr;
    std::vector<float> L, R;
    explicit Plug(int block = 128)
    {
        g_t = VstTimeInfo{};
        g_t.sampleRate = FS; g_t.tempo = 120.0;
        g_t.flags = kVstTempoValid;
        e = VSTPluginMain(&hostCb);
        d(effOpen); d(effSetSampleRate, 0, 0, nullptr, (float)FS); d(effSetBlockSize, 0, block); d(effMainsChanged, 0, 1);
    }
    ~Plug() { d(effMainsChanged, 0, 0); d(effClose); }
    VstIntPtr d(VstInt32 op, VstInt32 i = 0, VstIntPtr v = 0, void* p = nullptr, float o = 0.0f) { return e->dispatcher(e, op, i, v, p, o); }
    Prismz* pl() const { return static_cast<Prismz*>(static_cast<mpc::Plugin*>(e->object)); }
    void setPlain(int i, float plain) { e->setParameter(e, i, pl()->param(i).toNormalised(plain)); }
    float plain(int i) const { return pl()->get(i); }
    void press(int key) { setPlain(key, plain(key) >= 0.5f ? 0.0f : 1.0f); }
    void program(int p) { d(effSetProgram, 0, p); }
    void run(int n, const std::function<float(int)>& f, int blk = 128, const std::function<float(int)>& fr = nullptr)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        std::vector<float> a((size_t)blk), b((size_t)blk);
        for (int i = 0; i < n; i += blk)
        {
            const int m = std::min(blk, n - i);
            for (int k = 0; k < m; ++k) { a[(size_t)k] = f(i + k); b[(size_t)k] = fr ? fr(i + k) : a[(size_t)k]; }
            float* ins[2] = { a.data(), b.data() };
            e->processReplacing(e, ins, ins, m);
            for (int k = 0; k < m; ++k) { L[(size_t)(i + k)] = a[(size_t)k]; R[(size_t)(i + k)] = b[(size_t)k]; }
            g_t.samplePos += m;
            g_t.ppqPos += m / FS * g_t.tempo / 60.0;
        }
    }
    void settle(int n = (int)(2.2 * FS)) { run(n, [](int) { return 0.0f; }); }
};

static float noiseAt(int i) { uint32_t x = (uint32_t)i * 2654435761u; x ^= x >> 15; x *= 2246822519u; x ^= x >> 13; return (float)(x & 0xFFFF) / 32768.0f - 1.0f; }
static float music(int i)   // a plucked, chord-ish test signal (about -15 dBFS RMS)
{
    static const float f[4] = { 110.0f, 164.8f, 220.0f, 329.6f };
    const int per = (int)(FS * 0.5);
    const float t = (float)(i % per) / (float)FS;
    float s = 0.0f;
    for (int k = 0; k < 4; ++k) s += std::sin(6.2831853f * f[(i / per + k) & 3] * t) * 0.12f;
    return s * (0.4f + 0.6f * std::exp(-t * 3.0f)) + 0.02f * noiseAt(i);
}
static double rms(const std::vector<float>& x, int from, int to) { double s = 0; for (int i = from; i < to; ++i) s += (double)x[(size_t)i] * x[(size_t)i]; return std::sqrt(s / std::max(1, to - from)); }
static double db(double r) { return 20.0 * std::log10(std::max(r, 1e-12)); }
static double goertzel(const std::vector<float>& x, int from, int to, double hz)
{
    const double w = 2.0 * 3.14159265358979 * hz / FS, c = 2.0 * std::cos(w);
    double s1 = 0, s2 = 0;
    for (int i = from; i < to; ++i) { const double s0 = x[(size_t)i] + c * s1 - s2; s2 = s1; s1 = s0; }
    const double p = s1 * s1 + s2 * s2 - c * s1 * s2;
    return std::sqrt(std::max(p, 0.0)) * 2.0 / (to - from);
}
static float sine(double hz, float a, int i) { return a * (float)std::sin(2.0 * 3.14159265358979 * hz * i / FS); }
static bool finiteAll(const Plug& p) { for (size_t i = 0; i < p.L.size(); ++i) if (!std::isfinite(p.L[i]) || !std::isfinite(p.R[i])) return false; return true; }
static float peak(const Plug& p, int from = 0) { float m = 0; for (size_t i = (size_t)from; i < p.L.size(); ++i) m = std::max(m, std::max(std::fabs(p.L[i]), std::fabs(p.R[i]))); return m; }

// every module off but one, at a given effect
static void solo(Plug& p, int mod, int fx)
{
    p.program(0);
    const int onP[4] = { kCharOn, kMoveOn, kDiffOn, kTexOn }, fxP[4] = { kCharFx, kMoveFx, kDiffFx, kTexFx };
    for (int m = 0; m < 4; ++m) p.setPlain(onP[m], m == mod ? 1.0f : 0.0f);
    p.setPlain(fxP[mod], (float)fx);
    p.setPlain(kMix, 1.0f);
}

int main()
{
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    const int N = (int)(3.0 * FS);

    // 1. BYPASS: the input, bit for bit
    {
        Plug p;
        p.program(0);
        p.setPlain(kEngage, 0.0f);
        p.settle((int)(0.2 * FS));
        p.run(N, music);
        bool same = true;
        for (int i = 0; i < N; ++i) if (p.L[(size_t)i] != music(i) || p.R[(size_t)i] != music(i)) { same = false; break; }
        CHECK(same, "bypass is not bit-exact");
    }
    // 1b. DUAL BYPASS: only the named modules drop out; the pedal stays on
    {
        Plug p;
        p.program(0);
        p.setPlain(kDbChar, 0.0f);   // CHARACTER stays on through BYPASS
        p.setPlain(kEngage, 0.0f);
        p.settle((int)(0.3 * FS));
        p.run(N, music);
        double diff = 0; for (int i = 0; i < N; ++i) diff = std::max(diff, (double)std::fabs(p.L[(size_t)i] - music(i)));
        CHECK(diff > 1e-3, "dual bypass removed every module");
    }
    // 2. BEND OFF: bit-identical whatever the bends say
    {
        Plug a, b;
        a.program(0); b.program(0);
        for (int k : { kBLoop, kBClock, kBBits, kBStutter, kBBus, kBXtalk }) b.setPlain(k, 0.8f);
        b.setPlain(kBRoute, 2.0f);
        a.run(N, music); b.run(N, music);
        bool same = true;
        for (int i = 0; i < N; ++i) if (a.L[(size_t)i] != b.L[(size_t)i] || a.R[(size_t)i] != b.R[(size_t)i]) { same = false; break; }
        CHECK(same, "Bend Off is not bit-identical");
        b.setPlain(kBend, 1.0f);
        b.run(N, music);
        CHECK(finiteAll(b) && peak(b) < 1.0f, "Bend on: bad output (peak %.2f)", peak(b));
    }
    // 3. all modules off: clean; MIX 0: dry
    {
        Plug p;
        p.program(0);
        for (int k : { kCharOn, kMoveOn, kDiffOn, kTexOn }) p.setPlain(k, 0.0f);
        p.settle((int)(0.3 * FS));
        p.run(N, music);
        double e = 0; for (int i = 0; i < N; ++i) e = std::max(e, (double)std::fabs(p.L[(size_t)i] - music(i)));
        CHECK(e < 1e-5, "all modules off is not clean (%.2g)", e);
        p.program(0);
        p.setPlain(kMix, 0.0f);
        p.settle((int)(0.5 * FS));
        p.run(N, music);
        e = 0; for (int i = 0; i < N; ++i) e = std::max(e, (double)std::fabs(p.L[(size_t)i] - music(i)));
        CHECK(e < 1e-5, "MIX 0 is not the dry signal (%.2g)", e);
    }
    // 4. each effect alone: finite, alive, not too loud, levels printed
    {
        const char* mods[4] = { "CHAR", "MOVE", "DIFF", "TEX" };
        const double in = db(rms([] { std::vector<float> v((size_t)(3 * FS)); for (int i = 0; i < (int)v.size(); ++i) v[(size_t)i] = music(i); return v; }(), 0, N));
        for (int m = 0; m < 4; ++m)
            for (int fx = 0; fx < 5; ++fx)
            {
                Plug p;
                solo(p, m, fx);
                p.run(N, music);
                const double lv = db(rms(p.L, N / 3, N)) - in;
                double dif = 0; for (int i = N / 3; i < N; ++i) dif += std::fabs(p.L[(size_t)i] - music(i));
                std::printf("  %s %d  level %+.1f dB  peak %.2f\n", mods[m], fx, lv, peak(p));
                CHECK(finiteAll(p), "%s %d: not finite", mods[m], fx);
                CHECK(peak(p) < 0.98f, "%s %d: peak %.2f", mods[m], fx, peak(p));
                CHECK(dif / (N * 2 / 3) > 1e-4 || (m == 3 && fx == 0), "%s %d: no effect", mods[m], fx);
                CHECK(lv > -9.0 && lv < 5.0, "%s %d: level %+.1f dB", mods[m], fx, lv);
            }
    }
    // 5. CASCADE: the first echo where TIME says
    {
        Plug p;
        solo(p, kDiff, 0);
        const float tk = 0.5f;
        p.setPlain(kTime, tk); p.setPlain(kDiffAmt, 0.0f);
        p.settle((int)(0.5 * FS));
        p.run((int)FS, [](int i) { return i == 100 ? 0.8f : 0.0f; });
        const double want = 100 + expMap(tk, 0.045f, 0.6f) * FS;
        int best = 0; float bv = 0;
        for (int i = 200; i < (int)FS; ++i) if (std::fabs(p.L[(size_t)i]) > bv) { bv = std::fabs(p.L[(size_t)i]); best = i; }
        CHECK(std::fabs(best - want) < 0.003 * FS, "CASCADE echo at %d, wanted %.0f", best, want);
    }
    // 6. PITCH: +12 makes 220 Hz into 440 Hz, -12 into 110 Hz
    for (int dir : { 1, -1 })
    {
        Plug p;
        solo(p, kMove, 4);
        p.setPlain(kRate, dir > 0 ? 1.0f : 0.0f); p.setPlain(kMoveAmt, 1.0f); p.setPlain(kMoveDrift, 0.0f);
        p.run(N, [](int i) { return sine(220.0, 0.3f, i); });
        const double want = dir > 0 ? 440.0 : 110.0;
        const double a = goertzel(p.L, N / 2, N, want), b = goertzel(p.L, N / 2, N, 220.0);
        CHECK(a > 4.0 * b, "PITCH %+d: %.0f Hz %.3f vs 220 Hz %.3f", dir * 12, want, a, b);
    }
    // 7. CAPTURE: record a second, loop it, then a pad, then stop
    {
        Plug p;
        p.program(0);
        for (int k : { kCharOn, kMoveOn, kDiffOn, kTexOn }) p.setPlain(k, 0.0f);
        p.settle((int)(0.3 * FS));
        p.setPlain(kCapture, 1.0f);
        p.run((int)(2.0 * FS), [](int i) { return sine(330.0, 0.25f, i); });
        p.setPlain(kCapture, 2.0f);
        p.run((int)(3.0 * FS), [](int) { return 0.0f; });
        const double loopLv = rms(p.L, (int)(0.5 * FS), (int)(3.0 * FS));
        CHECK(loopLv > 0.1, "CAPTURE loop is silent (%.3f)", loopLv);
        CHECK(p.pl()->getInt(kDCap) == 3, "capture lamp %d, wanted 3 (loop)", p.pl()->getInt(kDCap));
        p.setPlain(kCapture, 0.0f);
        p.run((int)(0.5 * FS), [](int) { return 0.0f; });
        CHECK(rms(p.L, (int)(0.1 * FS), (int)(0.5 * FS)) < 1e-4, "CAPTURE stop does not stop");
        // a short take is a pad
        p.setPlain(kCapture, 1.0f);
        p.run((int)(0.6 * FS), [](int i) { return sine(440.0, 0.25f, i); });
        p.setPlain(kCapture, 2.0f);
        p.run((int)(2.5 * FS), [](int) { return 0.0f; });
        CHECK(p.pl()->getInt(kDCap) == 2, "capture lamp %d, wanted 2 (pad)", p.pl()->getInt(kDCap));
        double mn = 1, mx = 0;
        for (int w = 0; w < 10; ++w) { const double r = rms(p.L, (int)((0.4 + 0.2 * w) * FS), (int)((0.5 + 0.2 * w) * FS)); mn = std::min(mn, r); mx = std::max(mx, r); }
        CHECK(mn > 0.04 && mx < 3.5 * mn, "CAPTURE pad not steady (%.3f .. %.3f)", mn, mx);
        CHECK(finiteAll(p) && peak(p) < 1.0f, "CAPTURE pad peak %.2f", peak(p));
    }
    // 8. TAP: two taps half a second apart = 120 BPM and Tap sync
    {
        Plug p;
        p.program(0);
        p.setPlain(kTempo, 90.0f);
        p.settle((int)(2.5 * FS));
        p.press(kTap);
        p.run((int)(0.5 * FS), [](int) { return 0.0f; });
        p.press(kTap);
        p.run(256, [](int) { return 0.0f; });
        CHECK(std::fabs(p.plain(kTempo) - 120.0f) < 1.0f, "tap tempo %.1f, wanted 120", p.plain(kTempo));
        CHECK(p.pl()->getInt(kSync) == 1, "tap did not switch to Tap sync");
    }
    // 9. GESTURE: a recorded TEXTURE AMOUNT sweep keeps sweeping the filter after the hand lets go
    {
        Plug p;
        solo(p, kTex, 0);
        p.setPlain(kFiltStyle, 0.0f);
        p.settle((int)(2.2 * FS));
        p.setPlain(kGesture, 1.0f);
        p.run(64, noiseAt);
        for (int s = 0; s <= 40; ++s) { p.setPlain(kTexAmt, s <= 20 ? s / 20.0f : (40 - s) / 20.0f); p.run(1200, noiseAt); }
        p.setPlain(kGesture, 0.0f);
        p.setPlain(kTexAmt, 1.0f);   // a host write while recording ended would erase it: set before releasing...
        p.run((int)(2.0 * FS), noiseAt);
        double mn = 1, mx = 0;
        for (int w = 0; w < 16; ++w) { const double r = rms(p.L, (int)(w * 0.12 * FS), (int)((w + 1) * 0.12 * FS)); mn = std::min(mn, r); mx = std::max(mx, r); }
        // the TEX AMOUNT write after GESTURE went off counts as a hand on the knob: the recording is gone
        CHECK(mx < 1.5 * mn, "moving a recorded knob did not erase its gesture (%.3f .. %.3f)", mn, mx);
        // record again, and leave the knob alone
        p.setPlain(kGesture, 1.0f);
        p.run(64, noiseAt);
        for (int s = 0; s <= 40; ++s) { p.setPlain(kTexAmt, s <= 20 ? s / 20.0f : (40 - s) / 20.0f); p.run(1200, noiseAt); }
        p.setPlain(kGesture, 0.0f);
        p.run((int)(2.0 * FS), noiseAt);
        mn = 1; mx = 0;
        for (int w = 0; w < 16; ++w) { const double r = rms(p.L, (int)(w * 0.12 * FS), (int)((w + 1) * 0.12 * FS)); mn = std::min(mn, r); mx = std::max(mx, r); }
        CHECK(mx > 2.0 * mn, "GESTURE does not loop (%.3f .. %.3f)", mn, mx);
        // ERASE
        p.press(kGErase);
        p.run((int)(0.3 * FS), noiseAt);
        p.run((int)(1.2 * FS), noiseAt);
        mn = 1; mx = 0;
        for (int w = 0; w < 8; ++w) { const double r = rms(p.L, (int)(w * 0.15 * FS), (int)((w + 1) * 0.15 * FS)); mn = std::min(mn, r); mx = std::max(mx, r); }
        CHECK(mx < 1.3 * mn, "ERASE left a gesture (%.3f .. %.3f)", mn, mx);
        // a saved gesture comes back with the project
        p.setPlain(kGesture, 1.0f); p.run(64, noiseAt);
        for (int s = 0; s <= 20; ++s) { p.setPlain(kTexAmt, s / 20.0f); p.run(1200, noiseAt); }
        p.setPlain(kGesture, 0.0f); p.run(256, noiseAt);
        void* chunk = nullptr;
        const VstIntPtr len = p.d(effGetChunk, 0, 0, &chunk);
        std::vector<uint8_t> saved((const uint8_t*)chunk, (const uint8_t*)chunk + len);
        Plug q;
        q.d(effSetChunk, 0, (VstIntPtr)saved.size(), saved.data());
        q.run((int)(2.5 * FS), noiseAt);
        mn = 1; mx = 0;
        for (int w = 4; w < 20; ++w) { const double r = rms(q.L, (int)(w * 0.1 * FS), (int)((w + 1) * 0.1 * FS)); mn = std::min(mn, r); mx = std::max(mx, r); }
        CHECK(mx > 2.0 * mn, "a saved gesture did not come back (%.3f .. %.3f)", mn, mx);
    }
    // 10. switching effects and orders mid-signal: no click bigger than the signal's own steps
    {
        Plug p;
        p.program(0);
        p.run((int)(0.5 * FS), [](int i) { return sine(200.0, 0.3f, i); });
        float worst = 0;
        int t0 = (int)(0.5 * FS);
        for (int step = 0; step < 24; ++step)
        {
            p.setPlain(kCharFx, (float)(step % 5)); p.setPlain(kMoveFx, (float)((step + 1) % 5)); p.setPlain(kTexFx, (float)((step + 3) % 5));
            p.setPlain(kOrder, (float)step);
            p.run((int)(0.15 * FS), [t0](int i) { return sine(200.0, 0.3f, i + t0); });
            t0 += (int)(0.15 * FS);
            CHECK(finiteAll(p), "switch %d: not finite", step);
            worst = std::max(worst, peak(p));
        }
        CHECK(worst < 1.0f, "switching: peak %.2f", worst);
    }
    // 11. every program: finite, below full scale, level near the input
    {
        std::vector<float> in((size_t)N);
        for (int i = 0; i < N; ++i) in[(size_t)i] = music(i);
        const double inDb = db(rms(in, N / 3, N));
        for (int k = 0; k < (int)programs().size(); ++k)
        {
            Plug p;
            p.program(k);
            p.run(N, music);
            const double lv = db(rms(p.L, N / 3, N)) - inDb;
            std::printf("  program %2d %-22s level %+.1f dB  peak %.2f\n", k, programs()[(size_t)k].name, lv, peak(p));
            CHECK(finiteAll(p), "program %d not finite", k);
            CHECK(peak(p) < 0.95f, "program %d peak %.2f", k, peak(p));
            CHECK(lv > -5.0 && lv < 4.0, "program %d level %+.1f dB", k, lv);
        }
    }
    // 12. silence after a sound: the default dies away
    {
        Plug p;
        p.program(0);
        p.run(N, music);
        p.run((int)(8.0 * FS), [](int) { return 0.0f; });
        CHECK(rms(p.L, (int)(7.0 * FS), (int)(8.0 * FS)) < 1e-4, "default does not fall silent");
    }
    // 13. lamps: module lamps show the effect colour once the load quiet time is over
    {
        Plug p;
        p.program(0);
        p.settle((int)(2.5 * FS));
        CHECK(p.pl()->getInt(kDMod1) == 2 && p.pl()->getInt(kDMod3) == 2 && p.pl()->getInt(kDMod4) == 3,
              "lamps %d %d %d %d", p.pl()->getInt(kDMod1), p.pl()->getInt(kDMod2), p.pl()->getInt(kDMod3), p.pl()->getInt(kDMod4));
        p.setPlain(kMoveOn, 0.0f);
        p.settle((int)(0.3 * FS));
        CHECK(p.pl()->getInt(kDMod2) == 0, "module off, lamp %d", p.pl()->getInt(kDMod2));
    }
    // 14. CPU: the heaviest chain (Howl, Phaser 12, Space, Interference) + capture playing
    {
        Plug p;
        p.program(0);
        p.setPlain(kCharFx, 3); p.setPlain(kMoveFx, 2); p.setPlain(kMoveAmt, 1.0f); p.setPlain(kDiffFx, 2); p.setPlain(kTexFx, 4);
        p.setPlain(kTexAmt, 0.9f);
        const auto t0 = std::chrono::steady_clock::now();
        p.run((int)(10.0 * FS), music);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("  CPU: 10 s of the heaviest chain in %.3f s (%.0fx real time on this PC)\n", sec, 10.0 / sec);
    }

    std::printf(fails ? "dsp_test: %d FAILED\n" : "dsp_test: all passed\n", fails);
    return fails ? 1 : 0;
}
