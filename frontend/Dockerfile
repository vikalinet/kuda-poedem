# Фронтенд: Next.js, multi-stage (build → standalone runtime)
FROM node:22-alpine AS builder
WORKDIR /app

# BACKEND_URL нужен на этапе next build: rewrites из next.config.ts попадают
# в routes-manifest, поэтому переменная должна быть задана при сборке.
ARG BACKEND_URL=http://backend:8000
ENV BACKEND_URL=$BACKEND_URL

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit

COPY frontend ./
RUN npm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production \
    HOSTNAME=0.0.0.0

# standalone-выход next build
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/public ./public

EXPOSE 3000
# прокси на бэкенд через BACKEND_URL (rewrites в next.config.ts)
ENV BACKEND_URL=http://backend:8000
CMD ["node", "server.js"]
