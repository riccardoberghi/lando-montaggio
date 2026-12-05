"""Il regista: Claude guarda le clip e scrive (o corregge) la scaletta.

Due funzioni:
  crea(analisi, opzioni)            -> prima scaletta
  modifica(scaletta, frase, analisi) -> scaletta corretta da una richiesta a parole
                                       ("togli il meccanico", "più veloce", "titolo: Gara 3")
La risposta arriva come chiamata a uno strumento con schema JSON (pydantic), quindi è
sempre una scaletta valida; poi passa da scaletta.sistema() per i controlli.
"""
from __future__ import annotations

import base64
import json
import os
from typing import Optional

import anthropic

from scaletta import CHIUSURA, Scaletta, durata_totale, riassunto, sistema

MODELLO = os.environ.get("LANDO_MODELLO", "claude-sonnet-5-5")

STILE = """Sei il montatore video di LandoRacing a.s.d., scuola e team di drifting in Trentino.
Monti storie e reel verticali 9:16 per Instagram e TikTok con le clip girate col telefono in pista.

Identità: nero #0B0C0C e giallo livrea #FFE000, tutto "di traverso" come una macchina in derapata.
Le grafiche (titolo, etichette, logo, chiusura) le aggiunge il motore di render: tu decidi solo
cosa mostrare, quanto, con che audio e con che entrata.

Regole da montatore professionista:
1. GANCIO: il primo pezzo (0-1,5 s) è il momento più spettacolare (drift, fumo, macchina vicina).
   Mai aprire su un'immagine ferma, vuota o su qualcuno che si prepara.
2. Ogni inquadratura una volta sola. Mai due pezzi quasi uguali di fila (stessa clip, stesso
   punto di vista, pochi secondi di distanza): o li unisci o cambi clip.
3. Scarta i tratti morti: camera ferma sul vuoto, movimento basso, poca nitidezza, buio,
   panoramiche lente senza soggetto, mosso del telefono.
4. Pezzi d'azione corti: 0,4-2 s. Varia il ritmo: raffiche di tagli brevi e qualche respiro più lungo.
5. Parlato: se qualcuno parla in camera, il pezzo ha audio "originale", inizia e finisce sui confini
   delle frasi (segmenti di parlato) e non si taglia a metà parola. Musica sotto la voce la abbassa il render.
6. Audio "entrambi" sull'azione quando il rombo del motore aggiunge (sgommate, passaggi vicini),
   "musica" su tutto il resto. Se non c'è musica, usa "originale" ovunque.
7. Rallenty (velocita 0.5) solo su clip a 60 fps e solo sul momento di picco: massimo 1-2 per video.
8. Entrate: quasi sempre "taglio". "flash" per un colpo d'energia (max 2), "spinta" o "zoom" ai
   cambi di sezione (pista → box → pista), mai la stessa entrata due volte di fila.
9. Testi: il titolo è a parte. Etichette brevi solo se aggiungono informazione vera e visibile
   (numero del box, nome della curva) — massimo 2, e solo se il pezzo dura almeno 0,8 s.
10. Struttura: gancio → contesto (box, pilota, preparazione) → azione che sale → chiusura sul pezzo
    migliore rimasto. La chiusura con logo (1,8 s) la aggiunge il render: non metterla nei pezzi.
11. Inquadratura: per le clip orizzontali metti x dove sta l'azione (campo azione_x).
    Movimento lento: zoom 1.0 → zoom_fine 1.03-1.08 sull'azione; 1.0 → 1.0 sul parlato.
12. Durata: rispetta la durata richiesta (pezzi + 1,8 s di chiusura), tolleranza ±0,5 s.
13. In "motivo" scrivi in 3-8 parole cosa si vede: serve per le modifiche successive."""


def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic()  # legge ANTHROPIC_API_KEY


def _strumento() -> dict:
    schema = Scaletta.model_json_schema()
    return {
        "name": "scrivi_scaletta",
        "description": "Consegna la scaletta completa del montaggio.",
        "input_schema": schema,
    }


def _descrivi_clip(c: dict) -> str:
    # campioni compressi: un valore per secondo, abbastanza per capire dove c'è azione
    righe = []
    camp = c["campioni"]
    for i in range(0, len(camp), 2):
        g = camp[i:i + 2]
        righe.append(f"{g[0]['t']:.0f}s mov {max(x['movimento'] for x in g):.0f} "
                     f"nit {min(x['nitidezza'] for x in g):.0f} luce {g[0]['luce']:.0f} az_x {g[0]['azione_x']:.2f}")
    parlato = "; ".join(
        f"{p['da']:.1f}-{p['a']:.1f}s" + (f" «{p['testo']}»" if p.get("testo") else "") for p in c["parlato"]
    ) or "nessuno"
    inq = ", ".join(f"{s['da']:.1f}-{s['a']:.1f}" for s in c["inquadrature"])
    return (f"## {c['id']} — {c['durata']:.1f} s, {c['orientamento']}, {c.get('fps_sorgente', c['fps']):.0f} fps, audio {'sì' if c['audio'] else 'no'}\n"
            f"inquadrature (stacchi già presenti): {inq}\n"
            f"parlato rilevato: {parlato}\n"
            f"campioni indicativi (movimento: >10 molto movimento, di soggetto o di camera; <3 fermo. nitidezza: <40 mosso/sfocato). Decidi guardando soprattutto il provino:\n" + "\n".join(righe))


def _contenuto(analisi: dict, testo: str) -> list[dict]:
    blocchi: list[dict] = []
    for c in analisi["clip"]:
        with open(c["provino"], "rb") as f:
            dati = base64.standard_b64encode(f.read()).decode()
        blocchi.append({"type": "text", "text": f"Provino di {c['id']} (un fotogramma ogni mezzo secondo, tempo in alto a sinistra):"})
        blocchi.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": dati}})
        blocchi.append({"type": "text", "text": _descrivi_clip(c)})
    blocchi.append({"type": "text", "text": testo})
    return blocchi


def _chiama(contenuto: list[dict], log=print) -> Scaletta:
    """Chiede la scaletta. Alcuni modelli non accettano tool_choice forzato: si usa "auto"
    e, se il modello risponde a parole senza chiamare lo strumento, si richiede una volta."""
    messaggi = [{"role": "user", "content": contenuto}]
    for tentativo in range(2):
        r = _client().messages.create(
            model=MODELLO,
            max_tokens=8000,
            system=STILE + "\n\nRispondi SEMPRE chiamando lo strumento scrivi_scaletta, senza testo prima.",
            tools=[_strumento()],
            tool_choice={"type": "auto"},
            messages=messaggi,
        )
        uso = r.usage
        log(f"  regista: {uso.input_tokens} token in, {uso.output_tokens} out")
        blocco = next((b for b in r.content if b.type == "tool_use"), None)
        if blocco is not None:
            return Scaletta.model_validate(blocco.input)
        messaggi += [{"role": "assistant", "content": r.content},
                     {"role": "user", "content": "Ora chiama scrivi_scaletta con la scaletta completa."}]
    raise RuntimeError("il regista non ha restituito una scaletta")


def crea(analisi: dict, durata: float = 15, titolo: Optional[str] = None,
         musica: Optional[dict] = None, look: str = "naturale", log=print) -> Scaletta:
    corpo = durata - CHIUSURA
    musica_txt = (f"Musica: traccia {musica['genere']} a {musica['bpm']:.0f} BPM: un battito ogni "
                  f"{60 / musica['bpm']:.3f} s. Fai durare i pezzi d'azione multipli di mezzo battito "
                  f"({30 / musica['bpm']:.3f} s); il programma li aggancia comunque al beat."
                  if musica else "Nessuna musica: audio originale su tutto.")
    richiesta = f"""Monta un video di {durata:.0f} s in totale: {corpo:.1f} s di pezzi + 1,8 s di chiusura col logo.
Titolo: {f'«{titolo}»' if titolo else 'nessuno (lascia titolo vuoto)'}.
{musica_txt}
Look colore: {look}.
Guarda bene i provini prima di scegliere, poi chiama scrivi_scaletta."""
    s = _chiama(_contenuto(analisi, richiesta), log)
    s.titolo = titolo or None
    s.look = look  # type: ignore[assignment]
    if musica:
        s.musica.file, s.musica.bpm, s.musica.genere = musica["file"], musica["bpm"], musica["genere"]
        s.musica.inizio = musica.get("inizio", 0.0)
    else:
        s.musica.file = None
    s = sistema(s, analisi, durata_target=durata, log=log)
    log(f"  scaletta: {len(s.pezzi)} pezzi, {durata_totale(s):.1f} s")
    return s


def modifica(s: Scaletta, frase: str, analisi: dict, libreria: list[dict] | None = None,
             log=print) -> tuple[Scaletta, str]:
    """Applica una richiesta scritta. Restituisce la nuova scaletta e cosa è cambiato."""
    richiesta = f"""Questa è la scaletta attuale del video (già montato e mandato):
```json
{s.model_dump_json(indent=1)}
```
Riepilogo leggibile:
{riassunto(s)}

Richiesta di modifica: «{frase}»

Tracce musicali disponibili (se chiede di cambiare musica o genere, scegline una e copia file e inizio;
per togliere la musica metti file null): {json.dumps([{k: t[k] for k in ('file', 'genere', 'inizio')} for t in (libreria or [])], ensure_ascii=False)}

Cambia SOLO quello che la richiesta chiede e lascia tutto il resto identico (stessi pezzi,
stessi tempi, stesse scelte). Se la richiesta riguarda la durata o il ritmo, puoi riorganizzare.
Se nomina "la scena del meccanico", "il pilota" ecc., riconoscila dal campo motivo e dai provini.
Chiama scrivi_scaletta con la scaletta completa aggiornata. Nel campo sottotitolo NON scrivere
spiegazioni: lascialo com'era."""
    durata = durata_totale(s)
    nuova = _chiama(_contenuto(analisi, richiesta), log)
    nuova.versione = s.versione + 1
    if nuova.musica.file == s.musica.file:
        nuova.musica.bpm, nuova.musica.genere = s.musica.bpm, s.musica.genere
    elif nuova.musica.file:
        traccia = next((t for t in (libreria or []) if t["file"] == nuova.musica.file), None)
        if traccia is None:  # file inventato: si tiene la musica di prima
            nuova.musica = s.musica
        else:
            nuova.musica.bpm, nuova.musica.genere = traccia["bpm"], traccia["genere"]
    nuova = sistema(nuova, analisi, durata_target=None, log=log)
    return nuova, _differenze(s, nuova, durata)


def _differenze(a: Scaletta, b: Scaletta, durata_prima: float) -> str:
    cambi = []
    if a.titolo != b.titolo:
        cambi.append(f"titolo: {a.titolo or '—'} → {b.titolo or '—'}")
    if a.look != b.look:
        cambi.append(f"colore: {a.look} → {b.look}")
    if (a.musica.file or "") != (b.musica.file or ""):
        cambi.append("musica cambiata" if b.musica.file else "musica tolta")
    va = {(p.clip, round(p.da, 1)) for p in a.pezzi}
    vb = {(p.clip, round(p.da, 1)) for p in b.pezzi}
    if va != vb:
        cambi.append(f"pezzi: {len(a.pezzi)} → {len(b.pezzi)} ({len(vb - va)} nuovi, {len(va - vb)} tolti)")
    d = durata_totale(b)
    if abs(d - durata_prima) > 0.2:
        cambi.append(f"durata: {durata_prima:.1f} → {d:.1f} s")
    return "; ".join(cambi) or "piccoli ritocchi"
