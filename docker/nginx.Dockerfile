# Imagem do Nginx da aplicação: ghcr.io/edumbrito/campolog-nginx
# Contexto de build: raiz do repositório
#
# Leva dentro dela tudo o que o Nginx serve sem passar pelo Django:
# o build do React (PWA) e os estáticos do Django (admin, DRF).
# Não há volume de staticfiles no Compose de produção.

# --- 1. Build do frontend ----------------------------------------------------
FROM node:20-alpine AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Mesmo domínio do Nginx: a API é chamada por caminho relativo.
ENV VITE_API_URL=/api/
RUN npm run build

# --- 2. collectstatic do Django -----------------------------------------------
FROM python:3.12-slim AS static
ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
RUN python manage.py collectstatic --noinput

# --- 3. Imagem final ------------------------------------------------------------
FROM nginx:1.27
COPY docker/nginx.prod.conf /etc/nginx/conf.d/default.conf
COPY docker/proxy_django.inc /etc/nginx/conf.d/proxy_django.inc
COPY --from=frontend /src/dist /usr/share/nginx/html
COPY --from=static /app/staticfiles /app/staticfiles
