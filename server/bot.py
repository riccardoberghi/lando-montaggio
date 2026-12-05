#!/usr/bin/env python3
"""Bot Telegram "Lando Montaggio".

- Mandi le clip (anche da Foto → Condividi → Telegram; senza segnale Telegram le tiene in coda)
- Scegli durata / musica / colore coi pulsanti, "titolo: …" per il titolo, poi ▶ Monta
- Ti arriva il video. Rispondi al video con una frase per modificarlo, "annulla" per tornare indietro,
  "scaletta" per vedere i pezzi.

Variabili d'ambiente:
  TELEGRAM_TOKEN        token di @BotFather
  TELEGRAM_API          https://api.telegram.org (default) o il server Bot API locale
                        (http://telegram-bot-api:8081) per file fino a 2 GB
  CHAT_AUTORIZZATI      id delle chat che possono usare il bot, separati da virgola
  ANTHROPIC_API_KEY     chiave per il regista
  LANDO_LAVORI          cartella dei lavori (default /dati/lavori)
"""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import sys
import threading
import time
import traceback
from datetime import datetime

import requests

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "pipeline"))
import lando  # noqa: E402
import musica as mu  # noqa: E402

TOKEN = os.environ["TELEGRAM_TOKEN"]
API = os.environ.get("TELEGRAM_API", "https://api.telegram.org").rstrip("/")
LOCALE = not API.startswith("https://api.telegram.org")
# su Railway i due servizi non condividono il disco: il server Bot API espone i file sulla rete privata
FILE_SERVER = os.environ.get("TELEGRAM_FILE_SERVER", "").rstrip("/")
BOTAPI_DIR = "/var/lib/telegram-bot-api"
AUTORIZZATI = {int(x) for x in os.environ.get("CHAT_AUTORIZZATI", "").replace(" ", "").split(",") if x}
LAVORI = os.environ.get("LANDO_LAVORI", "/dati/lavori")
STATO = os.path.join(LAVORI, "stato_bot.json")
DURATE = [15, 30, 60]
LOOK = {"naturale": "Naturale", "vivace": "Vivace"}

os.makedirs(LAVORI, exist_ok=True)
coda: "queue.Queue[dict]" = queue.Queue()
blocco = threading.Lock()


# ---------------------------------------------------------------- Telegram

def tg(metodo: str, files=None, **dati):
    for tentativo in range(4):
        try:
            r = requests.post(f"{API}/bot{TOKEN}/{metodo}", data=dati if files else None,
                              json=None if files else dati, files=files, timeout=600 if files else 70)
            j = r.json()
            if j.get("ok"):
                return j["result"]
            if j.get("error_code") == 429:
                time.sleep(j.get("parameters", {}).get("retry_after", 3))
                continue
            if "message is not modified" in j.get("description", ""):
                return None
            print("telegram:", metodo, j, flush=True)
            return None
        except requests.RequestException as e:
            print("telegram rete:", e, flush=True)
            time.sleep(2 + tentativo * 3)
    return None


def scrivi(chat: int, testo: str, **extra):
    return tg("sendMessage", chat_id=chat, text=testo, parse_mode="HTML", **extra)


def scarica(file_id: str, dest: str) -> None:
    info = tg("getFile", file_id=file_id)
    if info is None:
        raise RuntimeError("file troppo grande per il Bot API standard (max 20 MB): serve il server Bot API locale")
    percorso = info["file_path"]
    if LOCALE and os.path.isabs(percorso):
        if os.path.exists(percorso):  # disco condiviso (docker compose)
            shutil.copy(percorso, dest)
            return
        if not FILE_SERVER:
            raise RuntimeError("file non raggiungibile: imposta TELEGRAM_FILE_SERVER")
        url = f"{FILE_SERVER}/{os.path.relpath(percorso, BOTAPI_DIR)}"
    else:
        url = f"{API}/file/bot{TOKEN}/{percorso}"
    with requests.get(url, stream=True, timeout=600) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for pezzo in r.iter_content(1 << 20):
                f.write(pezzo)


# ---------------------------------------------------------------- stato per chat

def carica_stato() -> dict:
    if os.path.exists(STATO):
        return json.load(open(STATO))
    return {}


stato = carica_stato()


def salva_stato() -> None:
    tmp = STATO + ".tmp"
    json.dump(stato, open(tmp, "w"), ensure_ascii=False, indent=1)
    os.replace(tmp, STATO)


def chat_stato(chat: int) -> dict:
    s = stato.setdefault(str(chat), {})
    s.setdefault("clip", [])
    s.setdefault("opzioni", {"durata": 15, "musica": "phonk", "look": "naturale", "titolo": None})
    s.setdefault("video", {})  # message_id del video mandato -> cartella lavoro
    s.setdefault("ultimo", None)
    s.setdefault("pannello", None)
    return s


# ---------------------------------------------------------------- pannello opzioni

def generi() -> list[str]:
    return mu.generi(lando.MUSICA) + ["nessuna"]


def tastiera(s: dict) -> dict:
    o = s["opzioni"]
    if o["musica"] not in generi():  # genere senza tracce in libreria
        o["musica"] = "nessuna"
    spunta = lambda cond, t: f"✅ {t}" if cond else t  # noqa: E731
    righe = [[{"text": spunta(o["durata"] == d, f"{d}s"), "callback_data": f"durata:{d}"} for d in DURATE]]
    g = generi()
    for i in range(0, len(g), 3):
        righe.append([{"text": spunta(o["musica"] == x, "solo audio" if x == "nessuna" else x),
                       "callback_data": f"musica:{x}"} for x in g[i:i + 3]])
    righe.append([{"text": spunta(o["look"] == k, v), "callback_data": f"look:{k}"} for k, v in LOOK.items()])
    righe.append([{"text": f"▶ Monta ({len(s['clip'])} clip)", "callback_data": "monta"},
                  {"text": "✖ Svuota", "callback_data": "svuota"}])
    return {"inline_keyboard": righe}


def testo_pannello(s: dict) -> str:
    t = s["opzioni"].get("titolo")
    return (f"<b>{len(s['clip'])} clip pronte</b>\n"
            f"Titolo: {('<b>' + t + '</b>') if t else '— (scrivi <i>titolo: …</i>)'}\n"
            f"Scegli e premi ▶ Monta. Puoi mandare altre clip intanto.")


def aggiorna_pannello(chat: int, s: dict, nuovo: bool = False) -> None:
    if s["pannello"] and not nuovo:
        tg("editMessageText", chat_id=chat, message_id=s["pannello"], text=testo_pannello(s),
           parse_mode="HTML", reply_markup=tastiera(s))
    else:
        m = scrivi(chat, testo_pannello(s), reply_markup=tastiera(s))
        if m:
            s["pannello"] = m["message_id"]
    salva_stato()


def leggi_opzioni(testo: str, o: dict) -> None:
    """Opzioni scritte nella didascalia: '30s trap titolo: Gara 3'."""
    t = testo.lower()
    if m := re.search(r"\b(\d{1,2})\s*(s|sec|secondi)\b", t) or re.search(r"\b(15|30|60)\b", t):
        o["durata"] = max(8, min(90, int(m.group(1))))
    for g in generi():
        if re.search(rf"\b{re.escape(g)}\b", t):
            o["musica"] = g
    if "senza musica" in t or "solo audio" in t:
        o["musica"] = "nessuna"
    if m := re.search(r"titolo\s*[:=]\s*(.+)", testo, re.I):
        o["titolo"] = m.group(1).strip()[:40]


# ---------------------------------------------------------------- lavori (in un thread solo)

class Stato:
    """Messaggio di avanzamento che si aggiorna (al massimo ogni 3 s)."""

    def __init__(self, chat: int, testo: str):
        self.chat, self.righe, self.t = chat, [testo], 0.0
        m = scrivi(chat, testo)
        self.id = m["message_id"] if m else None

    def log(self, riga: str) -> None:
        print(riga, flush=True)
        if riga.startswith("  "):
            return  # dettagli tecnici solo nel log del server
        self.righe.append(riga)
        self._aggiorna()

    def percento(self, p: int) -> None:
        if self.righe and self.righe[-1].startswith("Render"):
            self.righe[-1] = f"Render… {p}%"
        self._aggiorna()

    def _aggiorna(self, forza: bool = False) -> None:
        if self.id and (forza or time.time() - self.t > 3):
            self.t = time.time()
            tg("editMessageText", chat_id=self.chat, message_id=self.id, text="\n".join(self.righe[-6:]))

    def chiudi(self) -> None:
        if self.id:
            tg("deleteMessage", chat_id=self.chat, message_id=self.id)


def manda_video(chat: int, path: str, lavoro: str, didascalia: str, rispondi: int | None = None) -> None:
    with open(path, "rb") as f:
        m = tg("sendVideo", files={"video": (os.path.basename(path), f, "video/mp4")}, chat_id=chat,
               caption=didascalia, parse_mode="HTML", supports_streaming="true", width="1080", height="1920",
               **({"reply_to_message_id": str(rispondi)} if rispondi else {}))
    if m is None:  # troppo grande come video: come file
        with open(path, "rb") as f:
            m = tg("sendDocument", files={"document": (os.path.basename(path), f, "video/mp4")}, chat_id=chat,
                   caption=didascalia, parse_mode="HTML")
    if m:
        with blocco:
            s = chat_stato(chat)
            s["video"][str(m["message_id"])] = lavoro
            s["ultimo"] = lavoro
            salva_stato()


def esegui(job: dict) -> None:
    chat = job["chat"]
    if job["tipo"] == "monta":
        st = Stato(chat, "📥 Scarico le clip…")
        lavoro = job["lavoro"]
        os.makedirs(os.path.join(lavoro, "originali"), exist_ok=True)
        clip = []
        for i, c in enumerate(job["clip"], start=1):
            dest = os.path.join(lavoro, "originali", f"{i:02d}_{c['nome']}")
            scarica(c["file_id"], dest)
            clip.append(dest)
        o = job["opzioni"]
        out = lando.monta(clip, lavoro, durata=o["durata"], musica=o["musica"], titolo=o.get("titolo"),
                          look=o["look"], log=st.log, avanzamento=st.percento)
        st.chiudi()
        manda_video(chat, out, lavoro, f"🎬 <b>v1</b> · {o['durata']}s · {o['musica']}\n"
                                       f"Rispondi a questo video per cambiare qualcosa.")
    elif job["tipo"] == "modifica":
        st = Stato(chat, f"✏️ «{job['frase']}»")
        out, cosa = lando.modifica(job["lavoro"], job["frase"], log=st.log, avanzamento=st.percento)
        st.chiudi()
        v = re.search(r"video_v(\d+)", out).group(1)
        manda_video(chat, out, job["lavoro"], f"🎬 <b>v{v}</b> · {cosa}\nRispondi per altre modifiche, "
                                               f"<i>annulla</i> per tornare indietro.", rispondi=job.get("msg"))
    elif job["tipo"] == "annulla":
        out = lando.annulla(job["lavoro"])
        v = re.search(r"video_v(\d+)", out).group(1)
        manda_video(chat, out, job["lavoro"], f"↩️ Tornato alla <b>v{v}</b>")


def lavoratore() -> None:
    while True:
        job = coda.get()
        with blocco:
            chat_stato(job["chat"])["in_corso"] = job
            salva_stato()
        try:
            esegui(job)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            with blocco:
                chat_stato(job["chat"])["fallito"] = job
                salva_stato()
            scrivi(job["chat"], f"⚠️ Qualcosa è andato storto: <code>{str(e)[:300]}</code>\n"
                                f"Scrivi <i>riprova</i> per rifarlo con le stesse clip.")
        finally:
            with blocco:
                chat_stato(job["chat"])["in_corso"] = None
                salva_stato()
            coda.task_done()


def recupera_interrotti() -> None:
    """Se il server si è riavviato a metà lavoro (es. memoria finita), lo dice e permette 'riprova'."""
    for chat, s in stato.items():
        job = s.get("in_corso")
        if job:
            s["fallito"], s["in_corso"] = job, None
            scrivi(int(chat), "⚠️ Il server si è riavviato a metà montaggio. Scrivi <i>riprova</i> per rifarlo.")
    salva_stato()


# ---------------------------------------------------------------- messaggi in arrivo

AIUTO = """<b>Lando Montaggio</b> 🎬
1. Mandami le clip (anche più insieme, da Foto → Condividi → Telegram)
2. Scegli durata e musica coi pulsanti, scrivi <i>titolo: …</i> se lo vuoi
3. ▶ Monta e aspetta qualche minuto

Per modificare: <b>rispondi al video</b> con una frase (es. <i>togli la scena del meccanico</i>,
<i>più veloce</i>, <i>titolo: Gara 3</i>, <i>audio originale sul drift</i>, <i>musica trap</i>).
<i>annulla</i> torna alla versione prima, <i>scaletta</i> mostra i pezzi."""


def gestisci_messaggio(m: dict) -> None:
    chat = m["chat"]["id"]
    testo = (m.get("text") or m.get("caption") or "").strip()
    if testo.startswith("/id"):
        scrivi(chat, f"id di questa chat: <code>{chat}</code>")
        return
    if AUTORIZZATI and chat not in AUTORIZZATI:
        scrivi(chat, "Questo bot è privato.")
        return
    with blocco:
        s = chat_stato(chat)
    media = m.get("video") or (m.get("document") if (m.get("document") or {}).get("mime_type", "").startswith("video") else None)

    if media:
        nome = media.get("file_name") or f"clip_{m['message_id']}.mp4"
        with blocco:
            s["clip"].append({"file_id": media["file_id"], "nome": re.sub(r"[^\w.\-]", "_", nome)})
            if testo:
                leggi_opzioni(testo, s["opzioni"])
        # gli album arrivano a raffica: il pannello si manda una volta e poi si aggiorna
        aggiorna_pannello(chat, s, nuovo=s["pannello"] is None)
        return

    if not testo:
        return
    basso = testo.lower()
    if basso in ("/start", "/aiuto", "aiuto", "/help"):
        scrivi(chat, AIUTO)
        return
    if basso in ("riprova", "/riprova"):
        job = s.get("fallito")
        if not job:
            scrivi(chat, "Non c'è niente da riprovare.")
            return
        s["fallito"] = None
        salva_stato()
        coda.put(job)
        scrivi(chat, "🔁 Riprovo…")
        return

    rif = m.get("reply_to_message")
    lavoro = s["video"].get(str(rif["message_id"])) if rif else None

    if basso.startswith("titolo") and s["clip"] and not lavoro:
        leggi_opzioni(testo, s["opzioni"])
        aggiorna_pannello(chat, s)
        return

    lavoro = lavoro or s["ultimo"]
    if not lavoro:
        scrivi(chat, "Mandami prima le clip da montare 🙂")
        return
    if basso in ("annulla", "/annulla", "indietro"):
        coda.put({"tipo": "annulla", "chat": chat, "lavoro": lavoro})
    elif basso in ("scaletta", "/scaletta"):
        sc, _ = lando._carica(lavoro)
        scrivi(chat, f"<b>v{sc.versione}</b> · {lando.durata_totale(sc):.1f}s\n<pre>{lando.riassunto(sc)}</pre>")
    else:
        attesa = coda.qsize()
        coda.put({"tipo": "modifica", "chat": chat, "lavoro": lavoro, "frase": testo, "msg": m["message_id"]})
        if attesa:
            scrivi(chat, f"In coda ({attesa} prima di questa).")


def gestisci_pulsante(q: dict) -> None:
    chat = q["message"]["chat"]["id"]
    tg("answerCallbackQuery", callback_query_id=q["id"])
    if AUTORIZZATI and chat not in AUTORIZZATI:
        return
    with blocco:
        s = chat_stato(chat)
        o = s["opzioni"]
        cosa, _, valore = q["data"].partition(":")
        if cosa == "durata":
            o["durata"] = int(valore)
        elif cosa == "musica":
            o["musica"] = valore
        elif cosa == "look":
            o["look"] = valore
        elif cosa == "svuota":
            s["clip"], s["pannello"] = [], None
            tg("editMessageText", chat_id=chat, message_id=q["message"]["message_id"], text="Clip tolte.")
            salva_stato()
            return
        elif cosa == "monta":
            if not s["clip"]:
                return
            nome = datetime.now().strftime("%Y-%m-%d_%H%M%S")
            job = {"tipo": "monta", "chat": chat, "clip": s["clip"], "opzioni": dict(o),
                   "lavoro": os.path.join(LAVORI, nome)}
            s["clip"], s["pannello"] = [], None
            o["titolo"] = None
            tg("editMessageText", chat_id=chat, message_id=q["message"]["message_id"],
               text=f"▶ Monto {len(job['clip'])} clip · {job['opzioni']['durata']}s · {job['opzioni']['musica']}"
                    + (f" · «{job['opzioni']['titolo']}»" if job["opzioni"].get("titolo") else ""))
            salva_stato()
            coda.put(job)
            return
    aggiorna_pannello(chat, s)


def scollega_dal_cloud() -> None:
    """Col server Bot API locale il bot va prima scollegato da quello pubblico (una volta sola)."""
    segno = os.path.join(LAVORI, ".scollegato_dal_cloud")
    if not LOCALE or os.path.exists(segno):
        return
    try:
        r = requests.post(f"https://api.telegram.org/bot{TOKEN}/logOut", timeout=30).json()
        print("logOut dal server pubblico:", r.get("ok"), r.get("description", ""), flush=True)
        if r.get("ok") or r.get("error_code") in (400, 401):  # fatto, o già scollegato
            open(segno, "w").write("ok")
    except requests.RequestException as e:
        print("logOut non riuscito, riprovo al prossimo avvio:", e, flush=True)


def main() -> None:
    scollega_dal_cloud()
    recupera_interrotti()
    threading.Thread(target=lavoratore, daemon=True).start()
    print(f"bot avviato · api {API} · chat autorizzate {sorted(AUTORIZZATI) or 'TUTTE (imposta CHAT_AUTORIZZATI!)'}",
          flush=True)
    offset = 0
    while True:
        agg = tg("getUpdates", offset=offset, timeout=50, allowed_updates=["message", "callback_query"])
        for u in agg or []:
            offset = u["update_id"] + 1
            try:
                if "message" in u:
                    gestisci_messaggio(u["message"])
                elif "callback_query" in u:
                    gestisci_pulsante(u["callback_query"])
            except Exception:  # noqa: BLE001
                traceback.print_exc()
        if agg is None:
            time.sleep(3)


if __name__ == "__main__":
    main()
