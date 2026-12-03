# Imagem do backend (Django + Gunicorn): ghcr.io/edumbrito/campolog-web
# Contexto de build: ./backend
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Sem "|| true": se o collectstatic falhar, o build deve falhar junto.
RUN python manage.py collectstatic --noinput

# Usuário não-root com UID 1000: precisa casar com o dono de
# /opt/stacks/campolog/media no servidor, senão o upload falha.
RUN useradd --uid 1000 --create-home --shell /usr/sbin/nologin campolog && \
    mkdir -p /app/media && chown -R campolog:campolog /app/media
USER campolog

EXPOSE 8000

CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
