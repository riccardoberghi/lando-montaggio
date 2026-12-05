"""Libreria musicale per genere.

Struttura:  musica/<genere>/<traccia>.mp3   (+ musica/libreria.json generato da `aggiorna`)
Generi previsti: phonk, trap, edm, rock, techno. Solo tracce royalty-free o con licenza
(Pixabay Music, Epidemic Sound, Artlist…), altrimenti Instagram silenzia il video.

Il BPM si calcola da solo alla prima scansione (si può correggere a mano nel JSON),
insieme al punto in cui la traccia "parte" davvero, così il video non inizia sull'intro lenta.
"""
from __future__ import annotations

import json
import os
import random
import subprocess

import numpy as np

SR = 22050


def _carica(path: str, secondi: float = 90) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-t", str(secondi), "-i", path, "-ac", "1", "-ar", str(SR),
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def analizza_traccia(path: str) -> dict:
    x = _carica(path)
    hop, n = 512, 2048
    finestre = np.lib.stride_tricks.sliding_window_view(x, n)[::hop] * np.hanning(n)
    spettro = np.abs(np.fft.rfft(finestre, axis=1))
    flusso = np.maximum(0, np.diff(np.log1p(spettro), axis=0)).sum(axis=1)
    flusso -= flusso.mean()
    # BPM: autocorrelazione dell'energia degli attacchi; ogni tempo candidato si valuta anche
    # sui suoi multipli (1-4 battiti), così non si confonde con 2/3 o 3/2 del tempo vero
    ac = np.correlate(flusso, flusso, "full")[len(flusso) - 1:]
    ac /= ac[0] + 1e-9
    fps = SR / hop

    def valore(lag_s: float) -> float:
        return sum(np.interp(k * lag_s * fps, np.arange(len(ac)), ac) / k for k in (1, 2, 3, 4))

    candidati = np.arange(70, 181, 0.25)
    punteggi = [valore(60 / b) for b in candidati]
    bpm = float(candidati[int(np.argmax(punteggi))])
    if bpm < 90:
        bpm *= 2  # per video veloci si conta il doppio tempo
    # dove parte la parte piena: primo secondo in cui l'energia supera il 70% del massimo
    energia = np.convolve(np.abs(x), np.ones(SR) / SR, "same")
    sopra = np.where(energia > 0.7 * energia.max())[0]
    inizio = float(sopra[0] / SR) if len(sopra) else 0.0
    battito = 60 / bpm
    inizio = round(round(inizio / battito) * battito, 3)
    return {"bpm": round(float(bpm), 1), "inizio": max(0.0, inizio - 4 * battito)}


def aggiorna(cartella: str) -> list[dict]:
    path_lib = os.path.join(cartella, "libreria.json")
    vecchia = {}
    if os.path.exists(path_lib):
        vecchia = {t["file"]: t for t in json.load(open(path_lib))}
    tracce = []
    for genere in sorted(os.listdir(cartella)):
        d = os.path.join(cartella, genere)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if not f.lower().endswith((".mp3", ".wav", ".m4a")):
                continue
            rel = f"{genere}/{f}"
            if rel in vecchia:
                tracce.append(vecchia[rel])
                continue
            info = analizza_traccia(os.path.join(d, f))
            tracce.append({"file": rel, "genere": genere, **info})
    json.dump(tracce, open(path_lib, "w"), indent=1)
    return tracce


def scegli(cartella: str, genere: str, evita: list[str] | None = None) -> dict | None:
    if genere in ("nessuna", "", None):
        return None
    path_lib = os.path.join(cartella, "libreria.json")
    tracce = json.load(open(path_lib)) if os.path.exists(path_lib) else aggiorna(cartella)
    adatte = [t for t in tracce if t["genere"] == genere]
    if not adatte:
        return None
    nuove = [t for t in adatte if t["file"] not in (evita or [])] or adatte
    return random.choice(nuove)


def generi(cartella: str) -> list[str]:
    if not os.path.isdir(cartella):
        return []
    audio = (".mp3", ".wav", ".m4a")
    return sorted(d for d in os.listdir(cartella) if os.path.isdir(os.path.join(cartella, d))
                  and any(f.lower().endswith(audio) for f in os.listdir(os.path.join(cartella, d))))
