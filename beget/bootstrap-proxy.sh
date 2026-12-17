#!/usr/bin/env bash
# Добавляет server-блок проекта в общий /opt/proxy/nginx.conf (с бэкапом,
# проверкой nginx -t и откатом при ошибке) и при необходимости выпускает
# сертификат Let's Encrypt через webroot общего certbot.
#
# Использование (root на Beget, DNS A-запись домена уже указывает на сервер):
#   bash /opt/poidem-poedem/beget/bootstrap-proxy.sh poidem-poedem.kalinet.tech
#   bash /opt/poidem-poedem/beget/bootstrap-proxy.sh langfuse.kalinet.tech
set -euo pipefail

DOMAIN="${1:?usage: bootstrap-proxy.sh <domain>}"
ROOT="${POIDEM_ROOT:-/opt/poidem-poedem}"
PROXY="${PROXY_ROOT:-/opt/proxy}"
LE_EMAIL="${LE_EMAIL:-admin@kalinet.tech}"
SNIPPET="$ROOT/beget/nginx/${DOMAIN%%.kalinet.tech}.conf"
# poidem-poedem.kalinet.tech -> poidem-poedem.conf; langfuse.kalinet.tech -> langfuse.conf
CONFIG="$PROXY/nginx.conf"
STAMP="$(date +%Y%m%d-%H%M%S)"

if [ "$(id -u)" -ne 0 ]; then
  echo "bootstrap-proxy.sh must run as root" >&2
  exit 1
fi
if [ ! -f "$CONFIG" ] || [ ! -f "$SNIPPET" ]; then
  echo "missing $CONFIG or $SNIPPET" >&2
  exit 1
fi

if [ ! -f "$PROXY/certs/live/$DOMAIN/fullchain.pem" ]; then
  echo "issuing certificate for $DOMAIN"
  (
    cd "$PROXY"
    docker compose run --rm --entrypoint certbot certbot certonly \
      --webroot -w /var/www/certbot \
      -d "$DOMAIN" \
      --email "$LE_EMAIL" \
      --agree-tos --no-eff-email --non-interactive
  )
fi

cp -p "$CONFIG" "$CONFIG.bak.$STAMP"

python3 - "$CONFIG" "$SNIPPET" "$DOMAIN" <<'PY'
from pathlib import Path
import sys

config_path = Path(sys.argv[1])
snippet = Path(sys.argv[2]).read_text(encoding="utf-8").strip()
domain = sys.argv[3]
config = config_path.read_text(encoding="utf-8")

begin = f"# BEGIN {domain}"
end = f"# END {domain}"
if begin in config and end in config:
    before = config[: config.index(begin)]
    after = config[config.index(end) + len(end):]
    config = before + snippet + after
else:
    close = config.rfind("}")
    if close < 0:
        raise SystemExit("closing http brace not found")
    config = config[:close] + "\n    " + snippet.replace("\n", "\n    ") + "\n" + config[close:]

config_path.write_text(config, encoding="utf-8")
PY

if ! docker exec proxy-nginx-1 nginx -t; then
  cp -p "$CONFIG.bak.$STAMP" "$CONFIG"
  docker exec proxy-nginx-1 nginx -t || true
  echo "proxy config rejected, previous config restored" >&2
  exit 1
fi

docker exec proxy-nginx-1 nginx -s reload

for _ in $(seq 1 20); do
  if curl -fsS --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/health" >/dev/null 2>&1 \
     || curl -fsS --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/api/health" >/dev/null 2>&1 \
     || curl -fsS -o /dev/null --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/"; then
    echo "PROXY_OK $DOMAIN"
    exit 0
  fi
  sleep 1
done

echo "proxy smoke check failed after reload (site may still be starting)" >&2
exit 1
