"""Traccia segnaposto stile phonk generata al volo (solo per le prove).
In produzione si useranno tracce royalty-free vere, divise per genere."""
import numpy as np, wave, sys

SR = 44100


def env(n, decay):
    t = np.arange(n) / SR
    return np.exp(-t / decay)


def kick(dur=0.45):
    n = int(SR * dur); t = np.arange(n) / SR
    f = 45 + 110 * np.exp(-t / 0.04)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.tanh(2.5 * np.sin(ph) * env(n, 0.18))


def clap(dur=0.25):
    n = int(SR * dur); rng = np.random.default_rng(1)
    x = rng.standard_normal(n) * env(n, 0.06)
    b = np.convolve(x, np.ones(8) / 8, "same")
    return (x - b) * 0.6


def hat(dur=0.05):
    n = int(SR * dur); rng = np.random.default_rng(2)
    x = rng.standard_normal(n)
    return (x - np.convolve(x, np.ones(4) / 4, "same")) * env(n, 0.015) * 0.25


def cowbell(freq, dur=0.22):
    n = int(SR * dur); t = np.arange(n) / SR
    sq = np.sign(np.sin(2 * np.pi * freq * t)) + np.sign(np.sin(2 * np.pi * freq * 1.48 * t))
    return sq * env(n, 0.07) * 0.12


def bass(freq, dur):
    n = int(SR * dur); t = np.arange(n) / SR
    f = freq * (1 + 0.5 * np.exp(-t / 0.03))
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.tanh(1.8 * np.sin(ph)) * env(n, dur * 0.6) * 0.55


def genera(path, secondi, bpm=140):
    beat = 60 / bpm; s16 = beat / 4
    n = int(SR * (secondi + 1)); out = np.zeros(n)

    def put(x, t):
        i = int(t * SR); j = min(n, i + len(x)); out[i:j] += x[: j - i]

    melodia = [0, 0, 3, 0, 5, 0, 3, 0, 7, 0, 5, 3, 0, 0, 10, 7]  # semitoni, 1 battuta di 16esimi
    radice = 277.0  # C#4 circa
    k_pattern = [0, 6, 8, 11]  # 16esimi con cassa (sincopato)
    t = 0.0; step = 0
    while t < secondi:
        pos = step % 16
        if pos in k_pattern:
            put(kick(), t); put(bass(34.6 if (step // 16) % 2 == 0 else 41.2, s16 * 2.5), t)
        if pos in (4, 12):
            put(clap(), t)
        if pos % 2 == 0:
            put(hat(), t)
        put(cowbell(radice * 2 ** (melodia[pos] / 12)), t)
        t += s16; step += 1
    out = np.tanh(out * 1.3)
    out = out[: int(SR * secondi)]
    fade = int(SR * 0.4); out[-fade:] *= np.linspace(1, 0, fade)
    pcm = (out / max(1e-6, np.abs(out).max()) * 0.89 * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


if __name__ == "__main__":
    genera(sys.argv[1], float(sys.argv[2]), float(sys.argv[3]) if len(sys.argv) > 3 else 140)
