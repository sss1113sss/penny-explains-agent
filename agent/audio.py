"""Voice (edge-tts, free), word timings, sound effects and final audio mix."""
import asyncio
import glob
import json
import math
import os
import random
import subprocess
import wave

import numpy as np

SR = 44100
ENGINE = os.environ.get("TTS_ENGINE", "kokoro")          # kokoro (human-like, free, local) | edge
KOKORO_VOICE = os.environ.get("KOKORO_VOICE", "am_michael")
KOKORO_SPEED = float(os.environ.get("KOKORO_SPEED", "1.12"))
VOICE = os.environ.get("TTS_VOICE", "en-US-AndrewMultilingualNeural")   # edge-tts fallback
LEAD_IN = 0.05      # voice starts right away (0.4s of silence caused Shorts swipe-aways)
GAP = 0.22          # pause between scenes, seconds (Shorts pass an even shorter gap)


def _ffmpeg_to_pcm(path):
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.int16).astype(np.float32) / 32768.0


async def _speak(text, path, rate):
    import edge_tts
    words = []
    com = edge_tts.Communicate(text, VOICE, rate=rate, boundary="WordBoundary")
    with open(path, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                st = ch["offset"] / 1e7
                words.append([ch["text"], st, st + ch["duration"] / 1e7])
    return words


def speak(text, path, rate="+6%"):
    last = None
    for attempt in range(4):
        try:
            return asyncio.run(_speak(text, path, rate))
        except Exception as e:  # network hiccups happen
            last = e
            print("edge-tts повтор:", repr(e)[:120])
    raise RuntimeError(f"edge-tts не сработал: {last}")


_kpipe = None


def speak_kokoro(text, path, voice=None, speed=None):
    """Kokoro-82M: open model, runs on the CPU, sounds close to a human narrator. Returns word timings."""
    global _kpipe
    import soundfile as sf
    from kokoro import KPipeline
    if _kpipe is None:
        _kpipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    chunks, words, off = [], [], 0.0
    for r in _kpipe(text, voice=voice or KOKORO_VOICE, speed=speed or KOKORO_SPEED):
        a = r.audio.numpy() if hasattr(r.audio, "numpy") else np.asarray(r.audio)
        for tk in (r.tokens or []):
            txt = (tk.text or "").strip()
            if not txt:
                continue
            if not any(ch.isalnum() for ch in txt) and words:     # punctuation -> glue to the previous word
                words[-1][0] += txt
                continue
            if tk.start_ts is None:
                continue
            words.append([txt, off + tk.start_ts, off + (tk.end_ts or tk.start_ts + 0.2)])
        chunks.append(a)
        off += len(a) / 24000
    sf.write(path, np.concatenate(chunks), 24000)
    return words


def _fake_voice(text):
    """Silent stand-in for local tests without internet: 2.6 words/sec."""
    ws = text.split()
    words, t = [], 0.15
    for w in ws:
        dur = 0.18 + 0.045 * len(w)
        words.append([w, t, t + dur])
        t += dur + 0.05
    return np.zeros(int((t + 0.2) * SR), dtype=np.float32), words


def _attach_punct(narr, words):
    """edge-tts drops punctuation from word timings; put it back so subtitles break nicely."""
    toks = narr.split()
    out, j = [], 0
    for w in words:
        txt = w[0]
        while j < len(toks):
            tok = toks[j]
            j += 1
            core = "".join(ch for ch in tok if ch.isalnum()).lower()
            if core and core.startswith("".join(ch for ch in txt if ch.isalnum()).lower()[:3]):
                txt = tok
                break
        out.append((txt, w[1], w[2]))
    return out


def voice_scenes(scenes, workdir, rate="+6%", fake=False, gap=None, speed=None):
    """Voices every scene, sets start/dur/words on each scene, returns the voice track (numpy).
    One voice per video: if Kokoro fails on any scene, the whole video is re-voiced with edge-tts,
    so a video never mixes two different narrators."""
    gap = GAP if gap is None else gap
    engine = ENGINE
    if engine == "kokoro" and not fake:
        try:
            return _voice_all(scenes, workdir, rate, fake, "kokoro", gap, speed)
        except KokoroFailed as e:
            if os.environ.get("REQUIRE_KOKORO") == "1":
                raise RuntimeError(f"Kokoro не сработал ({repr(e.__cause__)[:150]}), REQUIRE_KOKORO=1 — видео не публикуем") from e
            print("Kokoro не сработал, вся озвучка этого видео пойдёт запасным голосом edge-tts:", repr(e.__cause__)[:150])
        engine = "edge"
    return _voice_all(scenes, workdir, rate, fake, engine, gap, speed)


TRIM = os.environ.get("TRIM_SILENCE", "1") == "1"


def _trim(pcm, words, keep=0.04, thr=0.012):
    """Cuts the silence the TTS leaves before and after each sentence (it added ~10 s to every Short).
    Word timings move with the cut."""
    if len(pcm) < SR // 4:
        return pcm, words
    win = int(0.01 * SR)
    n = len(pcm) // win
    if n < 3:
        return pcm, words
    env = np.abs(pcm[:n * win]).reshape(n, win).max(axis=1)
    loud = np.nonzero(env > thr)[0]
    if not len(loud):
        return pcm, words
    a = max(0, loud[0] * win - int(keep * SR))
    b = min(len(pcm), (loud[-1] + 1) * win + int(keep * SR))
    cut = a / SR
    out = pcm[a:b]
    end = len(out) / SR
    words = [[w, max(0.0, s - cut), min(end, max(0.0, e - cut))] for w, s, e in words]
    return out, words


class KokoroFailed(Exception):
    pass


def _voice_all(scenes, workdir, rate, fake, engine, gap, speed):
    os.makedirs(workdir, exist_ok=True)
    parts, t = [], LEAD_IN
    for i, sc in enumerate(scenes):
        text = sc["narration"].strip()
        if fake:
            pcm, words = _fake_voice(text)
        else:
            if engine == "kokoro":
                path = os.path.join(workdir, f"s{i:03d}.wav")
                try:
                    words = speak_kokoro(text, path, speed=speed)
                except Exception as e:
                    raise KokoroFailed() from e
            else:
                path = os.path.join(workdir, f"s{i:03d}.mp3")
                words = speak(text, path, rate)
            pcm = _ffmpeg_to_pcm(path)
            if TRIM:
                pcm, words = _trim(pcm, words)
        dur = len(pcm) / SR
        sc["start"] = 0.0 if i == 0 else t - gap * 0.5
        sc["words"] = [(w, t + a, t + b) for w, a, b in _attach_punct(text, words)]
        parts.append((t, pcm))
        t += dur + gap
        sc["dur"] = t - sc["start"] - gap * 0.5
    tail = 0.25 if gap < 0.2 else 0.5
    total = t + tail
    scenes[-1]["dur"] = total - scenes[-1]["start"]
    track = np.zeros(int(total * SR) + SR, dtype=np.float32)
    for st, pcm in parts:
        a = int(st * SR)
        track[a:a + len(pcm)] += pcm
    return track[:int(total * SR)]


# ------------------------------------------------------------------ synthesized sound effects

def _pop(rng):
    n = int(0.09 * SR)
    t = np.arange(n) / SR
    f = rng.uniform(520, 760)
    s = np.sin(2 * np.pi * (f + 900 * np.exp(-t * 40)) * t) * np.exp(-t * 45)
    return (s * 0.5).astype(np.float32)


def _whoosh(rng):
    n = int(0.35 * SR)
    noise = np.random.default_rng(rng.randint(0, 9999)).standard_normal(n).astype(np.float32)
    k = 60
    sm = np.convolve(noise, np.ones(k) / k, mode="same")
    env = np.sin(np.linspace(0, np.pi, n)) ** 2
    return (sm * env * 0.9).astype(np.float32)


def _ding(rng):
    """Bell like a cash register: the money Shorts that work put one iconic sound on the payoff."""
    n = int(0.9 * SR)
    t = np.arange(n) / SR
    s = sum(a * np.sin(2 * np.pi * f * t) for f, a in ((1568, 0.6), (2349, 0.3), (3136, 0.15)))
    return (s * np.exp(-t * 5) * 0.45).astype(np.float32)


def sfx_track(total, events, seed=1):
    """events: list of (time, 'pop'|'whoosh')."""
    rng = random.Random(seed)
    tr = np.zeros(int(total * SR) + SR, dtype=np.float32)
    for t, kind in events:
        s = _pop(rng) if kind == "pop" else _ding(rng) if kind == "ding" else _whoosh(rng)
        a = int(max(0, t) * SR)
        tr[a:a + len(s)] += s[:len(tr) - a]
    return tr[:int(total * SR)]


def music_track(total, music_dir):
    files = sorted(glob.glob(os.path.join(music_dir, "*.mp3")) + glob.glob(os.path.join(music_dir, "*.m4a")))
    if not files:
        return None
    random.shuffle(files)
    pcm, chosen = None, None
    for path in files:
        try:
            cand = _ffmpeg_to_pcm(path)
            if len(cand) > 0:
                pcm, chosen = cand, path
                break
        except Exception as e:
            print("Музыка не прочиталась, пропускаю:", os.path.basename(path), repr(e)[:120])
    if pcm is None:
        return None
    print("Музыка:", os.path.basename(chosen))
    target = int(total * SR)
    if target <= 0:
        return np.zeros(0, dtype=np.float32)
    nz = np.flatnonzero(np.abs(pcm) > 0.002)     # trim dead digital silence at start/end
    if len(nz) > SR:
        pcm = pcm[nz[0]:nz[-1] + 1]
    rms = float(np.sqrt(np.mean(pcm * pcm)))
    peak = float(np.max(np.abs(pcm)))
    if rms > 1e-4 and peak > 1e-4:               # keep all tracks at a consistent level under the voice
        pcm = (pcm * min(0.20 / rms, 0.98 / peak)).astype(np.float32)
    if len(pcm) >= target:
        m = pcm[:target].copy()
    else:
        cf = min(int(2 * SR), len(pcm) // 4)
        step = len(pcm) - cf
        fade_in = np.linspace(0.0, 1.0, cf, dtype=np.float32)
        fade_out = 1.0 - fade_in
        m = np.zeros(target, dtype=np.float32)
        pos = 0
        while pos < target:
            chunk = pcm[:min(len(pcm), target - pos)]
            clen = len(chunk)
            if pos > 0 and cf > 0:
                ov = min(cf, clen)
                m[pos:pos + ov] = m[pos:pos + ov] * fade_out[:ov] + chunk[:ov] * fade_in[:ov]
                if clen > ov:
                    m[pos + ov:pos + clen] = chunk[ov:]
            else:
                m[pos:pos + clen] = chunk
            pos += step
    fi = min(int(0.05 * SR), len(m))
    if fi:
        m[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    fo = min(int(2 * SR), len(m))
    if fo:
        m[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
    return m


def mix(voice, sfx, music, path):
    n = len(voice)
    out = voice.copy()
    if sfx is not None:
        out[:len(sfx)] += sfx[:n] * 0.16
    if music is not None:
        out[:len(music)] += music[:n] * 0.07
    peak = float(np.max(np.abs(out))) or 1.0
    out = out / max(1.0, peak / 0.95)
    pcm = (out * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path
