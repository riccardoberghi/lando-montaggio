# Lando Montaggio

Montaggio automatico di storie e reel 9:16 in stile **Lando Racing**, comandato da Telegram.

Mandi le clip al bot dall'iPhone → **Claude fa da regista** (guarda le clip, sceglie i pezzi, decide
audio e ritmo) → **Remotion** monta con le grafiche del brand → il video torna su Telegram.
Per cambiare qualcosa rispondi al video con una frase. "annulla" torna alla versione prima.

```
iPhone ──Telegram──▶ bot ──▶ analisi ──▶ regista (Claude) ──▶ scaletta.json ──▶ Remotion ──▶ video
                     ▲        proxy 540p,    provini + dati       il "progetto"      grafiche Lando
                     │        scene, voce    → scaletta           modificabile       HD solo dei tratti usati
                     └──────── "togli il meccanico" → il regista corregge la scaletta → nuovo render
```

## Come si usa (Telegram)

1. Da **Foto**: seleziona le clip → Condividi → Telegram → *Lando Montaggio*. Senza segnale Telegram
   le tiene in coda e le manda da solo appena c'è rete. Per la qualità piena: nell'invio scegli la
   qualità più alta (o allega come *File*).
2. Il bot mostra i pulsanti: **durata** (15/30/60 s), **musica** (i generi in `musica/`, o *solo audio*),
   **colore** (naturale/vivace). Per il titolo scrivi `titolo: Gara 3 Franciacorta`.
   Si può scrivere tutto anche nella didascalia: `30s trap titolo: Gara 3`.
3. **▶ Monta**. Il messaggio di stato si aggiorna (analisi → regista → render).
4. **Modifiche**: rispondi al video, es.
   - `togli la scena del meccanico` · `più veloce` · `fallo da 30 secondi`
   - `apri con il drift col fumo` · `rallenty sul passaggio vicino`
   - `audio originale sul drift` · `musica trap` · `niente musica`
   - `titolo: Gara 3` · `togli il titolo` · `etichetta BOX 7 sul meccanico`
5. `annulla` = versione prima (senza rifare il render) · `scaletta` = elenco dei pezzi · `/id` = id della chat.

## Cosa fa, nel dettaglio

| Fase | File | Cosa |
|---|---|---|
| Analisi | `pipeline/analisi.py` | proxy 540p (HDR iPhone → SDR), inquadrature (PySceneDetect), movimento/nitidezza/luce ogni 0,5 s, parlato (Whisper; webrtcvad se Whisper manca), provini con i tempi |
| Regista | `pipeline/regista.py` | Claude vede i provini + i dati e scrive la scaletta via tool con schema JSON. Regole da montatore: gancio, niente doppioni, frasi intere, rallenty solo a 60 fps… |
| Controlli | `pipeline/scaletta.py` | pezzi dentro la clip, niente sovrapposizioni, rallenty solo se possibile, **tagli agganciati al beat**, durata rispettata |
| Alta qualità | `analisi.conforma()` | converte in 1080p (e 60 fps per i rallenty) **solo i tratti usati** |
| Render | `render/` (Remotion) | 9:16, titolo su pannello giallo inclinato, etichette, logo, sottotitoli parola per parola, chiusura col logo, musica che si abbassa sotto la voce |
| Bot | `server/bot.py` | clip in entrata, pulsanti, coda lavori, modifiche rispondendo al video, versioni |

La **scaletta** (`lavori/<data>/scaletta_vN.json`) è il progetto del montaggio: ogni modifica crea una
versione nuova, niente si perde.

## Mettere online (una volta)

Serve un server Linux sempre acceso, consigliato **4 vCPU / 8 GB RAM** (es. Hetzner Cloud),
con Docker. Costo indicativo: server 8–15 €/mese + API Claude pochi centesimi a video.

1. **Bot**: su Telegram apri @BotFather → `/newbot` → copia il token.
2. **Bot API locale** (file fino a 2 GB invece di 20 MB): su https://my.telegram.org →
   *API development tools* → copia `api_id` e `api_hash`.
   (lo scollegamento dal server pubblico, logOut, lo fa il bot da solo al primo avvio)
3. Sul server:
   ```bash
   git clone <questo repo> lando-montaggio && cd lando-montaggio
   cp .env.example .env && nano .env        # token, api_id/hash, ANTHROPIC_API_KEY
   # metti le tracce in musica/<genere>/  (vedi musica/LEGGIMI.md)
   docker compose up -d --build
   docker compose logs -f lando
   ```
4. Scrivi `/id` al bot, metti il numero in `CHAT_AUTORIZZATI` nel `.env`
   (anche quello di Lando, separati da virgola) e `docker compose up -d`.

Aggiornare: `git pull && docker compose up -d --build`.

## Online su Railway (a consumo, senza server da gestire)

Due servizi nello stesso progetto Railway, collegati allo stesso repo GitHub:

| Servizio | Dockerfile | Variabili |
|---|---|---|
| `telegram-bot-api` | `deploy/telegram-bot-api/Dockerfile` (variabile `RAILWAY_DOCKERFILE_PATH`) | `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `TELEGRAM_LOCAL=1` · volume su `/var/lib/telegram-bot-api` |
| `lando` | `Dockerfile` | quelle di `.env.example` + `TELEGRAM_API=http://telegram-bot-api.railway.internal:8081` e `TELEGRAM_FILE_SERVER=http://telegram-bot-api.railway.internal:8082` · volume su `/dati` |

Le tracce musicali: nel repo in `musica/<genere>/` (repo privato) oppure nel volume.
Costo: piano Hobby 5 $/mese con 5 $ di consumo inclusi; il bot fermo consuma pochissimo, il
render solo mentre lavora.

## Usarlo dal terminale (senza bot)

```bash
pip install -r requirements.txt && (cd render && npm ci)
export ANTHROPIC_API_KEY=...
python3 pipeline/lando.py monta --clip clip/*.mov --durata 15 --musica phonk --titolo "Gara 3" --lavoro lavori/gara3
python3 pipeline/lando.py modifica lavori/gara3 "togli il meccanico"
python3 pipeline/lando.py annulla lavori/gara3
python3 pipeline/lando.py scaletta lavori/gara3
cd render && npm run studio     # anteprima e ritocco delle grafiche in Remotion Studio
```

## Grafiche e brand

Colori, caratteri e zone sicure in `render/src/brand.ts` (stessi valori del sito: nero `#0B0C0C`,
giallo `#FFE000`, Poppins 700 corsivo, DM Sans). Componenti in `render/src/grafica/`.

## Licenze

- Remotion: gratis per singoli e realtà fino a 3 persone o non profit (www.remotion.dev/license).
- Musica: solo tracce royalty-free o con licenza.
