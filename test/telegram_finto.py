"""Telegram finto per provare il bot senza rete: simula una chat che manda 3 clip,
preme ▶ Monta, risponde al video con una modifica e poi scrive "annulla".
Il regista è finto (scaletta scritta a mano), così il test non spende API.

uso: python3 test/telegram_finto.py <cartella clip> <scaletta.json>
"""
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CLIP_DIR, SCALETTA = sys.argv[1], sys.argv[2]
CHAT = 4242
eventi: list[str] = []
uscita: list[dict] = []  # messaggi mandati dal bot
aggiornamenti: list[dict] = []
uid = [0]
mid = [1000]


def nuovo_update(**k):
    uid[0] += 1
    aggiornamenti.append({"update_id": uid[0], **k})


def msg(**k):
    mid[0] += 1
    return {"message_id": mid[0], "chat": {"id": CHAT}, **k}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        metodo = self.path.rsplit("/", 1)[-1]
        n = int(self.headers.get("Content-Length", 0))
        corpo = self.rfile.read(n)
        dati = {}
        if self.headers.get("Content-Type", "").startswith("application/json"):
            dati = json.loads(corpo or b"{}")
        else:
            for nome in re.findall(rb'name="([^"]+)"', corpo):
                dati[nome.decode()] = True
        risultato: object = True
        if metodo == "getUpdates":
            t0 = time.time()
            while not aggiornamenti and time.time() - t0 < 2:
                time.sleep(0.1)
            risultato = [aggiornamenti.pop(0)] if aggiornamenti else []
        elif metodo == "getFile":
            risultato = {"file_id": dati["file_id"], "file_path": os.path.join(CLIP_DIR, dati["file_id"])}
        elif metodo in ("sendMessage", "sendVideo", "sendDocument"):
            m = msg(text=dati.get("text", ""))
            uscita.append({"metodo": metodo, **m, "dati": {k: v for k, v in dati.items() if k != "reply_markup"}})
            eventi.append(f"{metodo}: {str(dati.get('text', ''))[:90]!r}")
            risultato = m
        elif metodo == "editMessageText":
            eventi.append(f"edit: {dati.get('text', '')[:90]!r}")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"ok": True, "result": risultato}).encode())


def copione():
    clip = sorted(f for f in os.listdir(CLIP_DIR) if f.lower().endswith((".mov", ".mp4")))
    for i, f in enumerate(clip):
        nuovo_update(message=msg(video={"file_id": f, "file_name": f},
                                 caption="16s phonk titolo: Sessione in pista" if i == 0 else None))
    time.sleep(3)
    pannello = next(m for m in uscita if "clip pronte" in m.get("text", ""))
    nuovo_update(callback_query={"id": "q1", "data": "monta", "message": pannello})
    while not any(m["metodo"] == "sendVideo" for m in uscita):
        time.sleep(2)
    video = [m for m in uscita if m["metodo"] == "sendVideo"][-1]
    nuovo_update(message=msg(text="togli il meccanico che si rialza e metti il titolo GARA 3",
                             reply_to_message={"message_id": video["message_id"]}))
    while sum(m["metodo"] == "sendVideo" for m in uscita) < 2:
        time.sleep(2)
    nuovo_update(message=msg(text="scaletta"))
    nuovo_update(message=msg(text="annulla"))
    while sum(m["metodo"] == "sendVideo" for m in uscita) < 3:
        time.sleep(1)
    time.sleep(1)
    print("\n".join(eventi))
    os._exit(0)


srv = ThreadingHTTPServer(("127.0.0.1", 8999), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

os.environ.update(TELEGRAM_TOKEN="finto", TELEGRAM_API="http://127.0.0.1:8999", CHAT_AUTORIZZATI=str(CHAT),
                  LANDO_LAVORI="/tmp/lavori_test")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import regista  # noqa: E402
from scaletta import Scaletta  # noqa: E402

mano = json.load(open(SCALETTA))


def finto(contenuto, log=print):
    testo = contenuto[-1]["text"]
    d = json.loads(json.dumps(mano))
    if "Richiesta di modifica" in testo:
        d["pezzi"] = [p for p in d["pezzi"] if "rialza" not in p["motivo"]]
        d["titolo"] = "Gara 3"
    d["musica"] = {"file": "phonk/prova-sintetica.wav", "volume": 0.85, "inizio": 0}
    return Scaletta.model_validate(d)


regista._chiama = finto
threading.Thread(target=copione, daemon=True).start()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import bot  # noqa: E402

bot.main()
