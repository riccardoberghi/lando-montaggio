# Server Bot API di Telegram (file fino a 2 GB) + piccolo server di file sulla rete privata,
# così il servizio "lando" scarica le clip senza disco condiviso (serve su Railway).
FROM aiogram/telegram-bot-api:latest
RUN apk add --no-cache busybox-extras
EXPOSE 8081 8082
ENTRYPOINT ["/bin/sh", "-c", "busybox-extras httpd -p 8082 -h /var/lib/telegram-bot-api && exec /docker-entrypoint.sh \"$@\"", "--"]
