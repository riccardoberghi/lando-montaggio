"""Analisi delle clip: prepara i file e raccoglie tutto quello che serve al regista.

Per ogni clip:
  - copia leggera ("proxy", 540p 30 fps, SDR) per analizzare in fretta e per i provini
  - la copia buona (1080p, fps originali per i rallenty, HDR→SDR) si fa DOPO, solo dei tratti
    che il regista ha scelto: `conforma()`. Così l'HDR dell'iPhone (lento da convertire)
    si converte per 15 s di video e non per tutti i minuti girati.
  - inquadrature (PySceneDetect), campioni ogni 0,5 s: movimento, nitidezza, luce, dove sta l'azione
  - parlato: VAD (webrtcvad) + trascrizione con faster-whisper se installato
  - provino: foglio di fotogrammi con il tempo stampato sopra, per gli occhi del regista
"""
from __future__ import annotations

import json
import os
import subprocess
import wave
from dataclasses import asdict, dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PASSO = 0.5  # secondi tra un campione e l'altro
QUI = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(QUI, "..", "brand", "fonts", "dmsans-variabile.ttf")


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True)


@dataclass
class Clip:
    id: str
    originale: str
    sorgente: str
    pronta: str
    durata: float
    larghezza: int
    altezza: int
    fps: float
    orientamento: str  # verticale | orizzontale
    hdr: bool
    audio: bool
    inquadrature: list[dict] = field(default_factory=list)
    campioni: list[dict] = field(default_factory=list)
    parlato: list[dict] = field(default_factory=list)
    provino: str = ""
    fps_sorgente: float = 30
    hd: list = field(default_factory=list)  # [{"file", "da", "a"}]: tratti in alta qualità


# ---------------------------------------------------------------- probe

def probe(path: str) -> dict:
    out = _run(["ffprobe", "-v", "error", "-show_entries",
                "stream=codec_type,width,height,r_frame_rate,color_transfer:stream_side_data=rotation:format=duration",
                "-of", "json", path]).stdout
    d = json.loads(out)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    w, h = v["width"], v["height"]
    rot = 0
    for sd in v.get("side_data_list") or []:
        rot = int(sd.get("rotation", 0) or 0)
    if abs(rot) == 90:
        w, h = h, w
    num, den = v["r_frame_rate"].split("/")
    return dict(
        w=w, h=h, fps=float(num) / float(den or 1), durata=float(d["format"]["duration"]),
        hdr=v.get("color_transfer") in ("arib-std-b67", "smpte2084"),
        audio=any(s["codec_type"] == "audio" for s in d["streams"]),
    )


# ---------------------------------------------------------------- copia di lavoro

# HDR (HLG/PQ) -> SDR Rec.709: hable è il più naturale sui video iPhone; dither contro le bande
TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
           "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv:d=error_diffusion,format=yuv420p")


def _vf(info: dict, lato: int, fps: float) -> str:
    scala = (f"scale={lato}:-2:flags=lanczos," if info["w"] < info["h"] else f"scale=-2:{lato}:flags=lanczos,") \
        if min(info["w"], info["h"]) > lato else ""
    return (TONEMAP + "," if info["hdr"] else "") + scala + f"fps={fps},format=yuv420p"


def _codifica(path: str, out: str, info: dict, vf: str, crf: int, da: float | None = None,
              durata: float | None = None) -> None:
    cmd = ["ffmpeg", "-v", "error", "-y"]
    if da is not None:
        cmd += ["-ss", f"{da:.3f}"]
    cmd += ["-i", path]
    if durata is not None:
        cmd += ["-t", f"{durata:.3f}"]
    cmd += ["-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-g", "30",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-movflags", "+faststart"]
    cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"] if info["audio"] else ["-an"]
    _run(cmd + [out])


def prepara(path: str, out: str, info: dict) -> None:
    """Proxy leggero per l'analisi."""
    # per il proxy basta un tonemap veloce a bassa risoluzione: si scala PRIMA di convertire
    vf = _vf(info, 540, 30)
    if info["hdr"]:
        piccolo = "scale=540:-2," if info["w"] < info["h"] else "scale=-2:540,"
        vf = piccolo + TONEMAP + ",fps=30,format=yuv420p"
    _codifica(path, out, info, vf, crf=23)


def conforma(dati: dict, scaletta, lavoro: str, margine: float = 0.6, log=print) -> bool:
    """Copia buona (1080p) dei soli tratti usati, un file per gruppo di pezzi vicini.
    Restituisce True se ha dovuto convertire qualcosa (le modifiche spesso riusano tutto)."""
    os.makedirs(os.path.join(lavoro, "hd"), exist_ok=True)
    cambiato = False
    for c in dati["clip"]:
        tratti = sorted((max(0.0, p.da - margine), min(c["durata"], p.a + margine))
                        for p in scaletta.pezzi if p.clip == c["id"])
        gruppi: list[list[float]] = []
        for da, a in tratti:  # pezzi a meno di 2,5 s l'uno dall'altro: un file solo
            if gruppi and da - gruppi[-1][1] < 2.5:
                gruppi[-1][1] = max(gruppi[-1][1], a)
            else:
                gruppi.append([da, a])
        esistenti = c.get("hd") or []
        if isinstance(esistenti, dict):
            esistenti = [esistenti]
        for da, a in gruppi:
            if any(h["da"] <= da + 0.01 and h["a"] >= a - 0.01 and os.path.exists(h["file"]) for h in esistenti):
                continue
            info = probe(c["sorgente"])
            out = os.path.join(lavoro, "hd", f"{c['id']}_{da:07.2f}.mp4")
            log(f"  {c['id']}: alta qualità {da:.1f}–{a:.1f}s")
            _codifica(c["sorgente"], out, info, _vf(info, 1080, min(60.0, round(info["fps"]))), crf=17,
                      da=da, durata=a - da)
            esistenti.append({"file": out, "da": round(da, 3), "a": round(a, 3)})
            cambiato = True
        c["hd"] = esistenti
    if cambiato:
        with open(os.path.join(lavoro, "analisi.json"), "w") as f:
            json.dump(dati, f, ensure_ascii=False, indent=1)
    return cambiato


# ---------------------------------------------------------------- immagine

def inquadrature(path: str) -> list[dict]:
    from scenedetect import ContentDetector, detect
    scene = detect(path, ContentDetector(threshold=27, min_scene_len=12))
    if not scene:
        return []
    return [{"da": round(a.get_seconds(), 2), "a": round(b.get_seconds(), 2)} for a, b in scene]


def _fotogrammi(path: str, w: int, h: int, fps: float, larghezza: int = 240, colore: bool = False):
    """Decodifica una volta sola, in sequenza (molto più veloce dei salti di cv2)."""
    ah = int(round(larghezza * h / w / 2)) * 2
    fmt, ch = ("rgb24", 3) if colore else ("gray", 1)
    raw = _run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={fps},scale={larghezza}:{ah}",
                "-f", "rawvideo", "-pix_fmt", fmt, "-"]).stdout
    shape = (-1, ah, larghezza, ch) if colore else (-1, ah, larghezza)
    return np.frombuffer(raw, np.uint8).reshape(shape)


def campioni(path: str, w: int, h: int, durata: float) -> list[dict]:
    fps = 15
    fr = _fotogrammi(path, w, h, fps).astype(np.float32)
    out = []
    t = 0.0
    while t < durata - 0.05:
        i = int(round(t * fps))
        if i + 1 >= len(fr):
            break
        g, g2 = fr[i], fr[i + 1]
        d = np.abs(g2 - g)
        col = d.sum(axis=0)
        cx = float((col * np.arange(len(col))).sum() / col.sum() / len(col)) if col.sum() > 0 else 0.5
        out.append({
            "t": round(t, 2),
            "movimento": round(float(d.mean()), 2),
            "nitidezza": round(float(cv2.Laplacian(g, cv2.CV_32F).var()), 1),
            "luce": round(float(g.mean()), 1),
            "azione_x": round(cx, 2),
        })
        t += PASSO
    return out


# ---------------------------------------------------------------- audio

def parlato(path: str, lavoro: str) -> list[dict]:
    import webrtcvad
    wav = os.path.join(lavoro, os.path.basename(path) + ".16k.wav")
    _run(["ffmpeg", "-v", "error", "-y", "-i", path, "-ac", "1", "-ar", "16000", "-f", "wav", wav])
    with wave.open(wav) as w:
        pcm = w.readframes(w.getnframes())
    vad = webrtcvad.Vad(3)
    n = int(16000 * 0.03) * 2
    voce = []
    for i in range(0, len(pcm) - n, n):
        voce.append(vad.is_speech(pcm[i:i + n], 16000))
    # finestre di 0,03 s -> segmenti, unendo pause brevi
    seg, inizio, ultimo = [], None, None
    for i, v in enumerate(voce):
        t = i * 0.03
        if v:
            if inizio is None:
                inizio = t
            ultimo = t
        elif inizio is not None and t - ultimo > 0.45:
            if ultimo - inizio >= 0.6:
                seg.append({"da": round(inizio, 2), "a": round(ultimo + 0.03, 2)})
            inizio = None
    if inizio is not None and ultimo - inizio >= 0.6:
        seg.append({"da": round(inizio, 2), "a": round(ultimo + 0.03, 2)})

    try:  # trascrizione vera, se sul server c'è faster-whisper
        from faster_whisper import WhisperModel
        modello = WhisperModel(os.environ.get("WHISPER_MODELLO", "small"), device="cpu", compute_type="int8")
        pezzi, _ = modello.transcribe(wav, language="it", vad_filter=True)
        trascritti = [{"da": round(p.start, 2), "a": round(p.end, 2), "testo": p.text.strip()} for p in pezzi]
        if trascritti:
            seg = trascritti
    except ImportError:
        pass
    os.remove(wav)
    return seg


# ---------------------------------------------------------------- provino

def provino(path: str, clip_id: str, w: int, h: int, durata: float, out: str) -> None:
    ogni = 0.5 if durata <= 30 else durata / 60  # al massimo ~60 fotogrammi
    lato = 200
    larg = lato if w >= h else int(lato * w / h) // 2 * 2
    fr = _fotogrammi(path, w, h, 1 / ogni, larghezza=larg, colore=True)
    miniature = [(i * ogni, Image.fromarray(f)) for i, f in enumerate(fr)]
    if not miniature:
        return
    cols = 10
    tw, th = miniature[0][1].size
    rows = (len(miniature) + cols - 1) // cols
    foglio = Image.new("RGB", (cols * tw, rows * th + 40), (20, 20, 20))
    d = ImageDraw.Draw(foglio)
    f = ImageFont.truetype(FONT, 22) if os.path.exists(FONT) else ImageFont.load_default()
    d.text((8, 8), f"{clip_id}  ({durata:.1f} s)", fill=(255, 224, 0), font=f)
    for i, (t, m) in enumerate(miniature):
        x, y = (i % cols) * tw, 40 + (i // cols) * th
        foglio.paste(m, (x, y))
        d.rectangle([x, y, x + 62, y + 26], fill=(0, 0, 0))
        d.text((x + 4, y + 2), f"{t:.1f}", fill=(255, 255, 255), font=f)
    foglio.save(out, quality=82)


# ---------------------------------------------------------------- tutto insieme

def analizza(clip: list[str], lavoro: str, log=print) -> dict:
    os.makedirs(os.path.join(lavoro, "pronte"), exist_ok=True)
    os.makedirs(os.path.join(lavoro, "provini"), exist_ok=True)
    risultato = []
    for i, path in enumerate(sorted(clip), start=1):  # nell'ordine dei nomi = ordine di ripresa iPhone
        cid = f"C{i}"
        info = probe(path)
        pronta = os.path.join(lavoro, "pronte", f"{cid}.mp4")
        log(f"  {cid} ← {os.path.basename(path)}  {info['durata']:.1f}s  "
            f"{info['w']}x{info['h']} {info['fps']:.0f}fps{' HDR' if info['hdr'] else ''}")
        prepara(path, pronta, info)
        pinfo = probe(pronta)
        c = Clip(
            id=cid, originale=os.path.basename(path), sorgente=os.path.abspath(path), pronta=pronta, durata=round(pinfo["durata"], 2),
            larghezza=pinfo["w"], altezza=pinfo["h"], fps=round(pinfo["fps"], 2),
            orientamento="verticale" if pinfo["h"] >= pinfo["w"] else "orizzontale",
            hdr=info["hdr"], audio=pinfo["audio"], fps_sorgente=round(info["fps"], 2),
        )
        c.inquadrature = inquadrature(pronta) or [{"da": 0.0, "a": c.durata}]
        c.campioni = campioni(pronta, c.larghezza, c.altezza, c.durata)
        c.parlato = parlato(pronta, lavoro) if c.audio else []
        c.provino = os.path.join(lavoro, "provini", f"{cid}.jpg")
        provino(pronta, cid, c.larghezza, c.altezza, c.durata, c.provino)
        risultato.append(asdict(c))
    dati = {"clip": risultato}
    with open(os.path.join(lavoro, "analisi.json"), "w") as f:
        json.dump(dati, f, ensure_ascii=False, indent=1)
    return dati
