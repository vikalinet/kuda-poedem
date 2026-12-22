# Прод на Beget

- Приложение: **https://poidem-poedem.kalinet.tech**
- Langfuse UI: **https://langfuse.kalinet.tech** (basic-auth + вход Langfuse)
- Сервер: Beget VPS `141.133.207.79` (8 vCPU / 16 GiB RAM / 130 GiB),
  код в `/opt/poidem-poedem`, общий nginx в `/opt/proxy/nginx.conf`.

## Что где

| Сервис | Назначение | Доступ |
|---|---|---|
| `poidem-poedem-web-1` | Next.js, алиас `poidem-poedem-web` в `proxy-net` | `https://poidem-poedem.kalinet.tech` |
| `poidem-poedem-backend-1` | FastAPI + агент, 4g limit | только внутри compose |
| `poidem-poedem-qdrant-1` | векторная БД, том `qdrant_data` | только внутри |
| `poidem-poedem-langfuse-web-1` | Langfuse UI, алиас `poidem-poedem-langfuse` | `https://langfuse.kalinet.tech` (basic-auth) |
| `postgres` / `clickhouse` / `minio` / `redis` / `langfuse-worker` | Langfuse v4 | только внутри |

Секреты и ключи — только в `/opt/poidem-poedem/beget/.env` (chmod 600, вне git).
Логин Langfuse и basic-auth: пользователь `admin`;
логин Langfuse — значение `LANGFUSE_ADMIN_EMAIL` из `.env`,
пароль — `LANGFUSE_ADMIN_PASSWORD` в этом `.env`; хэш basic-auth лежит в
`/opt/proxy/certs/htpasswd-langfuse` (chmod 644, иначе nginx не прочитает).

## Обновление кода

```bash
# локально: собрать архив из git и загрузить
git archive --format=tar.gz -o /tmp/deploy.tar.gz HEAD
scp /tmp/deploy.tar.gz adventure-vps:/tmp/
ssh adventure-vps "tar -xzf /tmp/deploy.tar.gz -C /opt/poidem-poedem && cd /opt/poidem-poedem/beget && docker compose up -d --build"
```

## Прокси и сертификаты

```bash
# DNS: A poidem-poedem.kalinet.tech / langfuse.kalinet.tech -> 141.133.207.79
bash /opt/poidem-poedem/beget/bootstrap-proxy.sh poidem-poedem.kalinet.tech
bash /opt/poidem-poedem/beget/bootstrap-proxy.sh langfuse.kalinet.tech
# скрипт выпускает сертификат (если его ещё нет), делает бэкап nginx.conf,
# вставляет/обновляет блок по маркерам, проверяет nginx -t и перезагружает proxy-nginx
```

## Диагностика

```bash
cd /opt/poidem-poedem/beget
docker compose ps
docker logs --tail=100 poidem-poedem-backend-1
curl -fsS https://poidem-poedem.kalinet.tech/api/health
docker exec proxy-nginx-1 nginx -t
```
