"""Build the Kaddi's granular engine sound (1.9 TDI) for GTA V / FiveM from a CC0 recording.

GTA's granular engines play one engine cycle (720 deg crank, 4 firings) per grain. Each .awc stream holds an RPM
sweep plus a grain table, and each grain row is:
  - the sample offset;
  - the cycle frequency in Hz (rpm/120);
  - the grain's peak |sample|;
  - a 21-grain moving average of that peak.
The table format was read off vanilla van_1_eur_4cyl (rumpo) with CodeWalker.
Loops are runs of grains the game can cycle through while the RPM holds steady.

usage: python audio/make_engine.py [--preview]  (needs numpy scipy soundfile imageio-ffmpeg; CodeWalker build: see
       tools/audiobuild). Writes resource/bfkaddi/audioconfig/*.rel and resource/bfkaddi/sfx/dlc_bfkaddi/bfkaddi.awc
"""
import os, subprocess, sys
import numpy as np, soundfile as sf
from scipy.signal import stft, butter, sosfiltfilt, filtfilt, iirnotch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "audio", "src", "vw_19tdi_cc0.mp3")  # Evilmikie, freesound.org/s/448217 (CC0)
OUT = os.path.join(ROOT, "build", "audio")
RES = os.path.join(ROOT, "resource", "bfkaddi")
SR = 48000

# Pieces of the recording, joined in order into each stream: (start s, end s, is_hold). Times come from the RPM
# track (audio/README.md); consecutive pieces meet at matching RPM.
ACCEL = [(76.40, 77.44, False),   # idle 830 -> 1770 rpm
         (30.60, 31.60, True),    # hold 1770
         (77.44, 77.95, False),   # 1770 -> 2400
         (77.95, 79.20, True),    # hold 2400
         (48.30, 48.84, False),   # 2450 -> 3000
         (36.20, 36.90, True),    # hold ~3000
         (48.84, 49.20, False)]   # 3000 -> 3980
DECEL = [(49.20, 49.30, False),   # 3980 -> 3830
         (89.02, 90.28, False)]   # 3770 -> 950
TRACK = (14.0, 100.0)            # the part of the take with the engine running
IDLE = [(70.00, 71.20, False)]    # 880 rpm (vanilla idle streams have no loops)


def load():
    import imageio_ffmpeg
    raw = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", SRC, "-ac", "1", "-ar",
                          str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64)


def track(x, lo=24, hi=150, hop=0.005):
    """Firing frequency (Hz) per hop: harmonic sum over an STFT, Viterbi-smoothed so it can't jump octaves."""
    f, t, Z = stft(x, SR, nperseg=8192, noverlap=8192 - int(SR * hop))
    M = np.log(np.abs(Z) + 1e-7); df = f[1]
    C = np.exp(np.linspace(np.log(lo), np.log(hi), 300))
    S = np.zeros((len(t), len(C)))
    for i, c in enumerate(C):
        for k in range(1, 7):
            b = min(int(round(k * c / df)), len(f) - 2); S[:, i] += np.maximum(M[b], M[b + 1])
        for k in range(1, 5):
            S[:, i] -= 0.5 * M[int(round((k - 0.5) * c / df))]
    pen = 60.0 * np.abs(np.log(C)[:, None] - np.log(C)[None, :])
    D = S[0].copy(); B = np.zeros(S.shape, int)
    for j in range(1, len(t)):
        tot = D[None, :] - pen; B[j] = tot.argmax(1); D = tot.max(1) + S[j]
    p = [int(D.argmax())]
    for j in range(len(t) - 1, 0, -1): p.append(B[j, p[-1]])
    return t, C[np.array(p[::-1])]


def knock_env(x):
    sos = butter(4, [1200, 6000], "bandpass", fs=SR, output="sos")
    e = np.abs(sosfiltfilt(sos, x))
    k = np.ones(48) / 48
    return np.convolve(e, k, "same")


def grains(x, env, t0, t1, tr):
    """Cycle boundaries (sample indices) covering [t0, t1]; each step is one engine cycle refined by correlation."""
    tt, ff = tr
    fc = lambda s: np.interp(s / SR, tt, ff) / 4.0            # cycle Hz at sample s
    P = SR / fc(t0 * SR)
    s0 = int(t0 * SR); w = slice(int(s0 - P / 2), int(s0 + P / 2))
    s = w.start + int(np.argmax(env[w])) - int(0.002 * SR)  # just before a combustion knock
    out = [s]
    while s < t1 * SR:
        P = SR / fc(s); n = int(0.9 * P)
        ref = x[s:s + n]; best, bl = -2, int(P)
        for L in range(int(0.9 * P), int(1.1 * P)):
            seg = x[s + L:s + L + n]
            c = np.dot(ref, seg) / (np.linalg.norm(ref) * np.linalg.norm(seg) + 1e-12)
            if c > best: best, bl = c, L
        s += bl; out.append(s)
    return out


def build_stream(x, env, pieces, tr, xf=96):
    """Join pieces at grain boundaries with a short crossfade; return audio, grain offsets, loops."""
    y = np.zeros(0); offs = []; loops = []; gain = 1.0; last_rms = None
    for (t0, t1, hold) in pieces:
        bnd = grains(x, env, t0, t1, tr)
        seg = x[bnd[0]:bnd[-1] + xf].copy()
        r_first = np.sqrt(np.mean(x[bnd[0]:bnd[1]] ** 2))
        if last_rms is not None:  # level-match the join, within +-6 dB
            gain = float(np.clip(last_rms / r_first, 0.5, 2.0))
        seg *= gain
        base = len(y) - (xf if len(y) else 0)
        if len(y):
            fade = np.linspace(0, 1, xf)
            y[-xf:] = y[-xf:] * (1 - fade) + seg[:xf] * fade
            y = np.concatenate([y, seg[xf:]])
        else:
            y = seg
        first = len(offs)
        offs += [base + (q - bnd[0]) for q in bnd[:-1]]
        if hold and len(bnd) > 4:
            loops.append(list(range(first + 1, len(offs) - 1)))
        last_rms = gain * np.sqrt(np.mean(x[bnd[-2]:bnd[-1]] ** 2))
    return y, np.array(offs), loops


def flatten(y, offs, rise_db=4.0):
    """Even out grain loudness: a smoothed per-grain gain so RMS rises only rise_db from first to last grain."""
    ends = np.r_[offs[1:], len(y)]
    r = np.array([np.sqrt(np.mean(y[o:e] ** 2)) + 1e-9 for o, e in zip(offs, ends)])
    rs = np.exp(np.convolve(np.pad(np.log(r), 2, mode="edge"), np.ones(5) / 5, "valid"))
    target = rs.mean() * 10 ** (np.linspace(-rise_db / 2, rise_db / 2, len(r)) / 20)
    g = target / rs
    gs = np.interp(np.arange(len(y)), (offs + ends) / 2, g)
    return y * gs


def table(y16, offs):
    ends = np.r_[offs[1:], len(y16)]
    f = SR / (ends - offs).astype(float)
    f[-1] = f[-2]
    fs = np.convolve(np.pad(f, 1, mode="edge"), np.ones(3) / 3, "valid")  # vanilla's f column is smooth
    pk = np.array([np.abs(y16[o:e].astype(int)).max() for o, e in zip(offs, ends)])
    ma = np.convolve(np.pad(pk.astype(float), 10, mode="edge"), np.ones(21) / 21, "valid")
    return fs, pk, ma.round().astype(int)


def eq(y, which):
    if which == "engine":  # bring the injector clatter forward
        hi = sosfiltfilt(butter(2, 1500, "highpass", fs=SR, output="sos"), y)
        return y + 0.6 * hi
    lo = sosfiltfilt(butter(4, 1200, "lowpass", fs=SR, output="sos"), y)  # exhaust: rumble, no clatter
    bass = sosfiltfilt(butter(2, 180, "lowpass", fs=SR, output="sos"), y)
    return lo + 0.5 * bass


def stream_xml(name, n, fs, pk, ma, loops):
    rows = "\n".join(f"      {o} {f:.6f} {p} {m}" for o, f, p, m in zip(n, fs, pk, ma))
    lp = "".join(f"\n      <Item>\n       <Grains>{' '.join(map(str, l))}</Grains>\n      </Item>" for l in loops)
    lp = f"<GranularLoops>{lp}\n     </GranularLoops>" if loops else "<GranularLoops />"
    return f"""  <Item>
   <Name>{name}</Name>
   <FileName>{name}.wav</FileName>
   <Chunks>
    <Item>
     <Type>peak</Type>
    </Item>
    <Item>
     <Type>data</Type>
    </Item>
    <Item>
     <Type>granulargrains</Type>
     <UnkFloat1 value="1" />
     <GranularGrains>
{rows}
     </GranularGrains>
    </Item>
    <Item>
     <Type>granularloops</Type>
     {lp}
    </Item>
    <Item>
     <Type>format</Type>
     <Codec>PCM</Codec>
     <Samples value="{SAMPLES[name]}" />
     <SampleRate value="{SR}" />
     <Headroom value="0" />
     <PlayBegin value="0" />
     <PlayEnd value="0" />
     <LoopBegin value="0" />
     <LoopEnd value="0" />
     <LoopPoint value="-1" />
     <Peak unk="0" />
    </Item>
   </Chunks>
  </Item>
"""


SAMPLES = {}
STREAMS = {}  # name -> (float audio, grain offsets, grain Hz), for the preview


def preview(path):
    """Rough stand-in for the game's granular player, to listen to offline: idle, two pulls, lift off, idle."""
    keys = [(0, 900, 0), (2, 900, 1), (5, 3900, 1), (5.3, 2500, 1), (8.5, 3950, 1), (8.6, 3950, 0),
            (11, 1100, 0), (11.6, 900, 0), (14, 900, 0)]
    kt, kr, kth = (np.array(v, float) for v in zip(*keys))
    out = np.zeros(int(kt[-1] * SR) + SR); pos = 0; xf = 0.25; idx = {}; step = 1
    while pos < kt[-1] * SR:
        t = pos / SR; rpm = np.interp(t, kt, kr); thr = kth[np.searchsorted(kt, t, "right") - 1]
        kind = "idle" if rpm < 1000 else ("accel" if thr else "decel")
        fs0 = STREAMS[f"engine_{kind}"][2]
        tgt = int(np.argmin(np.abs(fs0[:-1] - rpm / 120))); k = idx.get(kind, tgt)
        if abs(tgt - k) > 3: k = tgt                       # big jump: go straight there
        elif k == tgt or abs(k + step - tgt) > 3: step = -step  # steady: wander around the target
        k = int(np.clip(k + (np.sign(tgt - k) if k != tgt else step), 0, len(fs0) - 2)); idx[kind] = k
        mix = 0
        for part in ("engine", "exhaust"):
            y, offs, fs = STREAMS[f"{part}_{kind}"]
            g = y[offs[k]:offs[k + 1]]; n = int(len(g) * fs[k] / (rpm / 120))
            mix = mix + np.interp(np.linspace(0, len(g) - 1, n), np.arange(len(g)), g)
        n = len(mix); f = int(n * xf); w = np.ones(n); w[:f] = np.linspace(0, 1, f); w[n - f:] = np.linspace(1, 0, f)
        out[pos:pos + n] += 0.5 * mix * w; pos += n - f
    sf.write(path, (out / np.abs(out).max() * 0.8 * 32767).astype(np.int16), SR, subtype="PCM_16")
    print("[audio] preview", path)


def main():
    os.makedirs(OUT, exist_ok=True)
    x = load()
    x = sosfiltfilt(butter(2, 25, "highpass", fs=SR, output="sos"), x)
    x = filtfilt(*iirnotch(254.0, 30, SR), x)  # a background tone in the take, there with the engine off too
    env = knock_env(x)
    # one track over the whole usable take: tracking short windows lets the Viterbi lock onto a harmonic
    tt, ff = track(x[int(TRACK[0] * SR):int(TRACK[1] * SR)], hop=0.01)
    tr = (tt + TRACK[0], ff)
    streams, clocks = [], {}
    for kind, pieces in (("accel", ACCEL), ("decel", DECEL), ("idle", IDLE)):
        y, offs, loops = build_stream(x, env, pieces, tr)
        y = flatten(y, offs, rise_db={"accel": 4.0, "decel": -3.0, "idle": 0.0}[kind])
        for part in ("engine", "exhaust"):
            z = eq(y, part); z = z / np.abs(z).max() * 0.8
            z16 = (z * 32767).astype(np.int16)
            name = f"{part}_{kind}"
            sf.write(os.path.join(OUT, name + ".wav"), z16, SR, subtype="PCM_16")
            SAMPLES[name] = len(z16)
            fs, pk, ma = table(z16, offs)
            STREAMS[name] = (z16.astype(float), np.r_[offs, len(z16)], np.r_[fs, fs[-1]])
            if kind == "decel":
                fs = np.minimum.accumulate(fs)  # the game expects a falling clock on decel
            elif kind == "accel":
                fs = np.maximum.accumulate(fs)
            streams.append(stream_xml(name, offs, fs, pk, ma, loops))
            clocks[kind] = (fs[0], fs[-1])
            print(f"[audio] {name}: {len(offs)} grains {fs[0]:.2f}->{fs[-1]:.2f} Hz "
                  f"({fs[0]*120:.0f}->{fs[-1]*120:.0f} rpm) loops {[len(l) for l in loops]}")
    awc = ('<?xml version="1.0" encoding="UTF-8"?>\n<AudioWaveContainer>\n <Version value="1" />\n'
           ' <ChunkIndices value="True" />\n <MultiChannelEncrypt value="False" />\n'
           ' <WholeFileEncrypt value="False" />\n <Streams>\n' + "".join(streams) + " </Streams>\n</AudioWaveContainer>\n")
    open(os.path.join(OUT, "bfkaddi.awc.xml"), "w").write(awc)
    lo, hi = clocks["accel"]; idle = clocks["idle"][0]
    rel = os.path.join(ROOT, "audio")
    for n in ("bfkaddi_game.dat151", "bfkaddi_sounds.dat54"):
        t = open(os.path.join(rel, n + ".xml")).read()
        t = t.replace("@ACCEL_MIN@", f"{lo:.4f}").replace("@ACCEL_MAX@", f"{hi:.4f}").replace("@IDLE@", f"{idle:.4f}")
        open(os.path.join(OUT, n + ".xml"), "w").write(t)
    if "--preview" in sys.argv:
        preview(os.path.join(OUT, "preview_drive.wav"))
    tool = os.environ.get("AUDIOBUILD", os.path.join(ROOT, "tools", "audiobuild", "bin", "audiobuild.exe"))
    os.makedirs(os.path.join(RES, "audioconfig"), exist_ok=True)
    os.makedirs(os.path.join(RES, "sfx", "dlc_bfkaddi"), exist_ok=True)
    subprocess.run([tool, "awc", os.path.join(OUT, "bfkaddi.awc.xml"), OUT,
                    os.path.join(RES, "sfx", "dlc_bfkaddi", "bfkaddi.awc")], check=True)
    for n in ("bfkaddi_game.dat151", "bfkaddi_sounds.dat54"):
        subprocess.run([tool, "rel", os.path.join(OUT, n + ".xml"), os.path.join(RES, "audioconfig", n + ".rel")],
                       check=True)


if __name__ == "__main__":
    main()
