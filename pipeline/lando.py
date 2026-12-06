#!/usr/bin/env python3
"""Lando Montaggio — dall'insieme di clip al video finito, e le modifiche a parole.

  python3 lando.py monta   --clip a.mov b.mov --durata 15 --musica phonk --titolo "Gara 3" --lavoro lavori/gara3
  python3 lando.py modifica lavori/gara3 "togli la scena del meccanico e metti più fumo"
  python3 lando.py annulla  lavori/gara3
  python3 lando.py scaletta lavori/gara3
  python3 lando.py libreria          # rianalizza la cartella musica (BPM, inizio)

Ogni lavoro tiene la storia: scaletta_v1.json, video_v1.mp4, scaletta_v2.json, …
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)

import analisi as an  # noqa: E402
import musica as mu  # noqa: E402
import regista  # noqa: E402
from scaletta import Scaletta, durata_totale, riassunto  # noqa: E402

RADICE = os.path.dirname(QUI)
MUSICA = os.environ.get("LANDO_MUSICA", os.path.join(RADICE, "musica"))
RENDER = os.path.join(RADICE, "render", "render.mjs")


# ---------------------------------------------------------------- storia delle versioni

def _versioni(lavoro: str) -> list[int]:
    return sorted(int(f[10:-5]) for f in os.listdir(lavoro) if f.startswith("scaletta_v") and f.endswith(".json"))


def _salva(lavoro: str, s: Scaletta) -> str:
    path = os.path.join(lavoro, f"scaletta_v{s.versione}.json")
    with open(path, "w") as f:
        f.write(s.model_dump_json(indent=1))
    shutil.copy(path, os.path.join(lavoro, "scaletta.json"))
    return path


def _carica(lavoro: str) -> tuple[Scaletta, dict]:
    s = Scaletta.model_validate_json(open(os.path.join(lavoro, "scaletta.json")).read())
    return s, json.load(open(os.path.join(lavoro, "analisi.json")))


def _render(lavoro: str, s: Scaletta, dati: dict, log=print, avanzamento=None) -> str:
    an.conforma(dati, s, lavoro, log=log)
    if s.musica.file:  # la traccia va nella cartella del lavoro (la serve il render)
        dest = os.path.join(lavoro, "musica", s.musica.file)
        if not os.path.exists(dest):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy(os.path.join(MUSICA, s.musica.file), dest)
        file_render = s.musica.model_copy(update={"file": f"musica/{s.musica.file}"})
        s_render = s.model_copy(update={"musica": file_render})
    else:
        s_render = s
    tmp = os.path.join(lavoro, "_render.json")
    with open(tmp, "w") as f:
        f.write(s_render.model_dump_json())
    out = os.path.join(lavoro, f"video_v{s.versione}.mp4")
    p = subprocess.Popen(["node", RENDER, "--lavoro", lavoro, "--scaletta", tmp, "--out", out],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    coda, errori = [], []
    registro = open(os.path.join(lavoro, "render.log"), "w")
    for riga in p.stdout:
        registro.write(riga)
        riga = riga.strip()
        coda = (coda + [riga])[-30:]
        if riga.startswith(("ERRORE", "browser:")) or "Error:" in riga:
            errori.append(riga)
            log(riga[:400])
        if riga.startswith("render ") and avanzamento:
            avanzamento(int(riga.split()[1].rstrip("%")))
    registro.close()
    if p.wait() != 0:
        motivo = errori[:3] or coda[-8:]
        raise RuntimeError("render fallito: " + "\n".join(r[:300] for r in motivo))
    return out


# ---------------------------------------------------------------- comandi

def monta(clip: list[str], lavoro: str, durata: float = 15, musica: str = "phonk",
          titolo: str | None = None, look: str = "naturale", log=print, avanzamento=None) -> str:
    t0 = time.time()
    os.makedirs(lavoro, exist_ok=True)
    log("Analizzo le clip…")
    dati = an.analizza(clip, lavoro, log=log)
    traccia = mu.scegli(MUSICA, musica) if os.path.isdir(MUSICA) else None
    if musica not in ("nessuna", "") and traccia is None:
        log(f"  ! nessuna traccia «{musica}» nella libreria: monto senza musica")
    log("Il regista guarda le clip e scrive la scaletta…")
    s = regista.crea(dati, durata=durata, titolo=titolo, musica=traccia, look=look, log=log)
    _salva(lavoro, s)
    log("Render…")
    out = _render(lavoro, s, dati, log=log, avanzamento=avanzamento)
    log(f"Fatto in {time.time() - t0:.0f} s: {out}")
    return out


def modifica(lavoro: str, frase: str, log=print, avanzamento=None) -> tuple[str, str]:
    s, dati = _carica(lavoro)
    libreria = mu.aggiorna(MUSICA) if os.path.isdir(MUSICA) else []
    log("Il regista applica la modifica…")
    nuova, cosa = regista.modifica(s, frase, dati, libreria=libreria, log=log)
    nuova.versione = max(_versioni(lavoro)) + 1
    _salva(lavoro, nuova)
    log(f"  {cosa}")
    out = _render(lavoro, nuova, dati, log=log, avanzamento=avanzamento)
    return out, cosa


def annulla(lavoro: str, log=print) -> str:
    """Torna alla versione prima di quella attuale (il video c'è già: niente render)."""
    s, _ = _carica(lavoro)
    precedenti = [v for v in _versioni(lavoro) if v < s.versione]
    if not precedenti:
        raise ValueError("è già la prima versione")
    v = precedenti[-1]
    shutil.copy(os.path.join(lavoro, f"scaletta_v{v}.json"), os.path.join(lavoro, "scaletta.json"))
    out = os.path.join(lavoro, f"video_v{v}.mp4")
    log(f"Tornato alla versione {v}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("monta")
    m.add_argument("--clip", nargs="+", required=True)
    m.add_argument("--lavoro", required=True)
    m.add_argument("--durata", type=float, default=15)
    m.add_argument("--musica", default="phonk")
    m.add_argument("--titolo")
    m.add_argument("--look", default="naturale", choices=["naturale", "vivace", "contrasto"])
    e = sub.add_parser("modifica")
    e.add_argument("lavoro")
    e.add_argument("frase")
    for nome in ("annulla", "scaletta"):
        sub.add_parser(nome).add_argument("lavoro")
    sub.add_parser("libreria")
    sub.add_parser("render").add_argument("lavoro")
    a = ap.parse_args()

    if a.cmd == "monta":
        clip = [p for g in a.clip for p in glob.glob(g)]
        monta(clip, a.lavoro, a.durata, a.musica, a.titolo, a.look)
    elif a.cmd == "modifica":
        out, cosa = modifica(a.lavoro, a.frase)
        print(cosa, "→", out)
    elif a.cmd == "annulla":
        print(annulla(a.lavoro))
    elif a.cmd == "scaletta":
        s, _ = _carica(a.lavoro)
        print(f"v{s.versione} · {durata_totale(s):.1f} s · titolo: {s.titolo}\n{riassunto(s)}")
    elif a.cmd == "libreria":
        for t in mu.aggiorna(MUSICA):
            print(f"{t['file']:40s} {t['bpm']:6.1f} bpm  parte da {t['inizio']:.1f}s")
    elif a.cmd == "render":
        s, dati = _carica(a.lavoro)
        print(_render(a.lavoro, s, dati))


if __name__ == "__main__":
    main()
