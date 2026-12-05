"""La scaletta del montaggio: modello dati, controlli e aggancio al beat.

È lo stesso formato che legge Remotion (render/src/tipi.ts). Tutto quello che arriva dal
regista (Claude) passa da `sistema()` prima del render: niente pezzi fuori dalla clip,
niente inquadrature ripetute, tagli a tempo di musica, durata giusta.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

FPS = 30
CHIUSURA = 54 / FPS  # deve combaciare con CHIUSURA_FRAME in render/src/brand.ts


class Inquadratura(BaseModel):
    x: float = Field(0.5, ge=0, le=1, description="centro orizzontale dell'inquadratura 0-1 (per clip orizzontali: dove sta l'azione)")
    y: float = Field(0.5, ge=0, le=1)
    zoom: float = Field(1.0, ge=1, le=1.6, description="zoom all'inizio del pezzo")
    zoom_fine: float = Field(1.0, ge=1, le=1.6, description="zoom alla fine: 1.0→1.05 è un movimento lento e pulito")


class Testo(BaseModel):
    testo: str = Field(..., max_length=40)
    stile: Literal["titolo", "etichetta"] = "etichetta"


class Pezzo(BaseModel):
    id: str = ""
    clip: str = Field(..., description="id della clip, es. C2")
    da: float = Field(..., ge=0, description="inizio nella clip, in secondi")
    a: float = Field(..., gt=0, description="fine nella clip, in secondi")
    velocita: float = Field(1.0, ge=0.25, le=2, description="1 normale, 0.5 rallenty (solo clip a 60 fps)")
    audio: Literal["musica", "originale", "entrambi"] = "musica"
    volume_originale: float = Field(1.0, ge=0, le=1.5)
    inquadratura: Inquadratura = Inquadratura()
    entrata: Literal["taglio", "flash", "spinta", "zoom", "sfocatura"] = "taglio"
    testo: Optional[Testo] = None
    motivo: str = Field("", description="perché questo pezzo, in poche parole (serve per le modifiche)")


class Musica(BaseModel):
    file: Optional[str] = None
    volume: float = Field(0.85, ge=0, le=1.2)
    inizio: float = Field(0.0, ge=0, description="da che secondo della traccia partire")
    bpm: Optional[float] = None
    genere: Optional[str] = None


class Scaletta(BaseModel):
    versione: int = 1
    titolo: Optional[str] = Field(None, max_length=40)
    sottotitolo: Optional[str] = Field(None, max_length=60)
    musica: Musica = Musica()
    look: Literal["naturale", "vivace", "contrasto"] = "naturale"
    logo_angolo: bool = True
    sottotitoli: bool = True
    chiusura: bool = True
    pezzi: list[Pezzo]


def durata_pezzo(p: Pezzo) -> float:
    return max(1, round((p.a - p.da) / p.velocita * FPS)) / FPS


def durata_totale(s: Scaletta) -> float:
    return sum(durata_pezzo(p) for p in s.pezzi) + (CHIUSURA if s.chiusura else 0)


def sistema(s: Scaletta, analisi: dict, durata_target: Optional[float] = None, log=print) -> Scaletta:
    clip = {c["id"]: c for c in analisi["clip"]}
    usati: dict[str, list[tuple[float, float]]] = {}
    pezzi: list[Pezzo] = []

    for p in s.pezzi:
        c = clip.get(p.clip)
        if c is None:
            log(f"  ! pezzo su clip inesistente {p.clip}: tolto")
            continue
        if p.velocita < 1 and c.get("fps_sorgente", c["fps"]) < 50:
            p.velocita = 1.0  # rallenty solo se la clip è a 60 fps, se no scatta
        p.da = max(0.0, min(p.da, c["durata"] - 0.3))
        p.a = max(p.da + 0.3, min(p.a, c["durata"] - 0.02))
        # niente pezzi che si sovrappongono nella stessa clip: si accorcia il nuovo
        for u0, u1 in usati.get(p.clip, []):
            if p.da < u1 and p.a > u0:
                if p.da >= u0:
                    p.da = u1
                else:
                    p.a = u0
        if p.a - p.da < 0.3:
            log(f"  ! pezzo {p.clip} {p.da:.1f}s già usato: tolto")
            continue
        if p.audio != "musica" and p.velocita != 1:
            p.audio = "musica"
        usati.setdefault(p.clip, []).append((p.da, p.a))
        pezzi.append(p)

    s.pezzi = pezzi
    if s.musica.file and s.musica.bpm:
        aggancia_al_beat(s, clip)
    if durata_target:
        rispetta_durata(s, durata_target)
    for i, p in enumerate(s.pezzi, start=1):
        p.id = f"P{i}"
    return s


def aggancia_al_beat(s: Scaletta, clip: dict) -> None:
    """I tagli cadono sul mezzo battito più vicino. I pezzi parlati restano interi
    (una frase non si taglia per stare a tempo) e i successivi si riallineano."""
    passo = 60 / s.musica.bpm / 2
    t = 0.0
    for p in s.pezzi:
        # limite: allungando non si deve entrare in un altro pezzo della stessa clip
        dopo = [q.da for q in s.pezzi if q is not p and q.clip == p.clip and q.da >= p.a - 1e-6]
        limite = min(dopo) if dopo else clip[p.clip]["durata"] - 0.02
        d = durata_pezzo(p)
        if p.audio == "originale":
            t += d
            continue
        fine = round((t + d) / passo) * passo
        if fine - t < passo:
            fine = t + passo
        nuovo_a = p.da + (fine - t) * p.velocita
        massimo = limite
        while nuovo_a > massimo and fine - t > passo:
            fine -= passo
            nuovo_a = p.da + (fine - t) * p.velocita
        p.a = round(min(nuovo_a, massimo), 3)
        t += durata_pezzo(p)


def rispetta_durata(s: Scaletta, target: float, tolleranza: float = 0.6) -> None:
    """Se il regista ha sforato, si tolgono/accorciano i pezzi d'azione più deboli in coda."""
    while durata_totale(s) > target + tolleranza and len(s.pezzi) > 2:
        eccesso = durata_totale(s) - target
        # il pezzo da accorciare: l'ultimo non parlato prima della fine
        candidati = [p for p in s.pezzi[1:] if p.audio != "originale"]
        if not candidati:
            break
        p = candidati[-1]
        d = durata_pezzo(p)
        if d - eccesso >= 0.5:
            p.a = p.da + (d - eccesso) * p.velocita
        else:
            s.pezzi.remove(p)


def riassunto(s: Scaletta) -> str:
    righe = []
    for p in s.pezzi:
        extra = []
        if p.velocita != 1:
            extra.append("rallenty")
        if p.audio != "musica":
            extra.append(f"audio {p.audio}")
        if p.entrata != "taglio":
            extra.append(p.entrata)
        if p.testo:
            extra.append(f"testo «{p.testo.testo}»")
        righe.append(f"{p.id} {p.clip} {p.da:.1f}–{p.a:.1f}s ({durata_pezzo(p):.1f}s) "
                     f"{', '.join(extra)}  — {p.motivo}")
    return "\n".join(righe)
