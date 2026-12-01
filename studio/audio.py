"""Soundtrack engine: TTS narration, procedural score, and cue-driven SFX.

Narration uses libespeak-ng via ctypes when the optional ``espeakng-loader``
package is installed; the score and SFX are synthesized deterministically
with numpy so every production ships with sound. Output is 16-bit mono WAV
at the espeak-native sample rate.
"""

import ctypes
import math
import wave

import numpy as np

SAMPLE_RATE = 22050

_ESPEAK = None
_ESPEAK_CB = None


def espeak_available():
    _load_espeak()
    return _ESPEAK is not None


def _load_espeak():
    global _ESPEAK, _ESPEAK_CB
    if _ESPEAK is not None:
        return _ESPEAK
    try:
        import espeakng_loader
        lib = ctypes.CDLL(espeakng_loader.get_library_path())
        cb_type = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.c_void_p)
        sr = lib.espeak_Initialize(2, 0, espeakng_loader.get_data_path().encode("utf-8"), 0)
        if sr <= 0:
            return None
        lib.espeak_SetParameter(1, 178, 0)
        lib.espeak_SetParameter(3, 40, 0)
        lib.espeak_SetVoiceByName(b"en-us")
        _ESPEAK = (lib, cb_type, sr)
    except Exception:
        _ESPEAK = None
    return _ESPEAK


def synthesize_speech(text, rate=178, pitch=40):
    loaded = _load_espeak()
    if loaded is None:
        return None
    lib, cb_type, default_sr = loaded
    lib.espeak_SetParameter(1, int(rate), 0)
    lib.espeak_SetParameter(3, int(pitch), 0)
    chunks = []

    def cb(wav, numsamples, _events):
        if wav and numsamples > 0:
            chunks.append(np.array(wav[:numsamples], dtype=np.int16))
        return 0

    _ESPEAK_CB = cb_type(cb)
    lib.espeak_SetSynthCallback(_ESPEAK_CB)
    encoded = text.encode("utf-8")
    buf = ctypes.create_string_buffer(encoded, len(encoded) + 1)
    lib.espeak_Synth(buf, len(encoded), 0, 0, 0, 0, None, None)
    lib.espeak_Synchronize()
    lib.espeak_SetSynthCallback(None)
    if not chunks:
        return None
    return np.concatenate(chunks).astype(np.float64) / 32768.0


def _envelope(n, sr, attack, release):
    env = np.ones(n)
    a = min(int(attack * sr), n // 2)
    r = min(int(release * sr), n // 2)
    if a > 0:
        env[:a] = np.linspace(0, 1, a)
    if r > 0:
        env[-r:] *= np.linspace(1, 0, r)
    return env


def _thump(n, sr, rng):
    t = np.arange(n) / sr
    freq = 62.0 * np.exp(-t * 3.0) + 38.0
    phase = 2 * np.pi * np.cumsum(freq) / sr
    body = np.sin(phase) * np.exp(-t * 6.0)
    burst = rng.normal(0, 0.25, n) * np.exp(-t * 28.0)
    return (body + burst) * _envelope(n, sr, 0.002, n / sr * 0.5)


def _sub_drop(n, sr, rng):
    t = np.arange(n) / sr
    freq = 90.0 * np.exp(-t * 1.8) + 26.0
    phase = 2 * np.pi * np.cumsum(freq) / sr
    return np.sin(phase) * np.exp(-t * 1.4) * _envelope(n, sr, 0.01, n / sr * 0.4)


def _whoosh(n, sr, rng):
    noise = rng.normal(0, 1, n)
    sweep = np.sin(2 * np.pi * np.linspace(6, 2, n) * 0.001 * np.arange(n))
    return noise * sweep * _envelope(n, sr, n / sr * 0.4, n / sr * 0.3)


def _shimmer(n, sr, rng):
    t = np.arange(n) / sr
    freqs = [1244.0, 1568.0, 1976.0, 2637.0]
    out = sum(np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) for f in freqs)
    return out / len(freqs) * np.exp(-t * 2.2) * _envelope(n, sr, 0.01, n / sr * 0.4)


_SFX = {"impact": _thump, "sub-drop": _sub_drop, "whoosh": _whoosh, "shimmer": _shimmer}


def build_soundtrack(shots, vo_lines=None, end_card_s=0.0, seed=0, sfx_names=None):
    rng = np.random.default_rng(seed + 777)
    sr = SAMPLE_RATE
    durations = [float(s.get("duration_s", 2.0)) for s in shots]
    total = sum(durations) + end_card_s
    n_total = int(round(total * sr))
    track = np.zeros(n_total)

    roots = [110.0, 110.0, 87.31, 87.31, 98.0, 130.81]
    t_cursor = 0.0
    for i, dur in enumerate(durations):
        n = int(round(dur * sr))
        t = np.arange(n) / sr + t_cursor
        root = roots[i % len(roots)]
        partials = np.zeros(n)
        for mult, amp in ((1.0, 0.5), (1.5, 0.22), (2.0, 0.16), (2.997, 0.07)):
            detune = 1.0 + 0.0012 * np.sin(2 * np.pi * 0.13 * t + i)
            partials += amp * np.sin(2 * np.pi * root * mult * detune * t + i)
        lfo = 0.75 + 0.25 * np.sin(2 * np.pi * 0.09 * t + i * 1.7)
        start = int(round(t_cursor * sr))
        track[start:start + n] += partials * lfo * 0.32
        t_cursor += dur

    t_cursor = 0.0
    for i, dur in enumerate(durations):
        start = int(round(t_cursor * sr))
        name = (sfx_names or [s.get("sfx", "impact") for s in shots])[i]
        n_fx = min(int(1.4 * sr), n_total - start)
        if n_fx > 0:
            fn = _SFX.get(name, _thump)
            track[start:start + n_fx] += fn(n_fx, sr, rng) * 0.55
        if i == len(durations) - 1 and end_card_s > 0:
            n_rise = int(min(1.6 * sr, dur * sr))
            t_r = np.arange(n_rise) / sr
            riser = rng.normal(0, 1, n_rise) * (t_r / t_r[-1]) ** 2 * 0.4
            rise_sine = np.sin(2 * np.pi * np.linspace(180, 640, n_rise) * t_r / 2) * (t_r / t_r[-1]) * 0.3
            hit_start = int(round((t_cursor + dur) * sr))
            n_hit = min(int(1.8 * sr), n_total - hit_start)
            track[hit_start - n_rise:hit_start] += riser + rise_sine
            if n_hit > 0:
                track[hit_start:hit_start + n_hit] += _thump(n_hit, sr, rng) * 0.8
        t_cursor += dur

    if vo_lines:
        t_cursor = 0.0
        for i, dur in enumerate(durations):
            line = vo_lines[i % len(vo_lines)] if i < len(vo_lines) else None
            if line:
                speech = synthesize_speech(line)
                if speech is not None:
                    start = int(round((t_cursor + 0.12) * sr))
                    end = min(start + len(speech), n_total)
                    track[start:end] += speech[: end - start] * 1.6
            t_cursor += dur

    end_n = int(round(end_card_s * sr))
    if end_n > 0:
        t_e = np.arange(end_n) / sr
        chord = sum(np.sin(2 * np.pi * f * t_e) for f in (220.0, 261.63, 329.63))
        track[n_total - end_n:] += chord / 3.0 * 0.3 * _envelope(end_n, sr, 0.4, end_card_s * 0.7)

    fade = int(1.2 * sr)
    track[:fade] *= np.linspace(0, 1, fade)
    track[-fade:] *= np.linspace(1, 0, fade)
    peak = np.max(np.abs(track)) or 1.0
    track = track / peak * 0.88
    return (track * 32767.0).astype(np.int16), SAMPLE_RATE


def write_wav(path, samples, sr=SAMPLE_RATE):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(samples.tobytes())
    return path
