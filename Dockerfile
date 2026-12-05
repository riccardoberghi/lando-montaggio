# Lando Montaggio: bot Telegram + analisi (Python) + render (Remotion/Node) in un'immagine sola
FROM node:22-bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive PIP_BREAK_SYSTEM_PACKAGES=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg python3 python3-pip ca-certificates fonts-dejavu-core \
      libnss3 libdbus-1-3 libatk1.0-0 libatk-bridge2.0-0 libgbm1 libasound2 libxrandr2 libxkbcommon0 \
      libxfixes3 libxcomposite1 libxdamage1 libpango-1.0-0 libcairo2 libcups2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt
# modello per la trascrizione del parlato (sottotitoli e tagli sulle frasi), scaricato una volta sola
RUN python3 -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')"

COPY render/package.json render/package-lock.json render/
RUN cd render && npm ci && npx remotion browser ensure

COPY . .
ENV LANDO_LAVORI=/dati/lavori LANDO_MUSICA=/app/musica
VOLUME ["/dati"]
CMD ["python3", "server/bot.py"]
