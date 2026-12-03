"""
Configurações de produção do CampoLog (servidor do campus).

Cadeia de requisição: navegador → Caddy (TLS, pve-proxy) → Nginx do container
→ Gunicorn. Ver docs/AMBIENTE-SERVIDOR.md e docs/DEPLOY.md.

Sem valor padrão para segredos: se faltar no .env, o container não sobe.
"""
from decouple import Csv, config

from .base import *  # noqa: F401,F403
from .base import DATABASES

DEBUG = False

SECRET_KEY = config("SECRET_KEY")
ALLOWED_HOSTS = config("ALLOWED_HOSTS", cast=Csv())

DATABASES["default"]["PASSWORD"] = config("DB_PASSWORD")

# Frontend e API são servidos pelo mesmo domínio (Nginx encaminha /api/),
# então não há requisição entre origens a liberar.
CORS_ALLOWED_ORIGINS = config("CORS_ALLOWED_ORIGINS", default="", cast=Csv())

# O TLS termina no Caddy. O Django só sabe que a requisição original era HTTPS
# pelo cabeçalho X-Forwarded-Proto; sem esta linha, SECURE_SSL_REDIRECT gera
# laço infinito de redirecionamento.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", default=True, cast=bool)
SESSION_COOKIE_SECURE = config("SESSION_COOKIE_SECURE", default=True, cast=bool)
CSRF_COOKIE_SECURE = config("CSRF_COOKIE_SECURE", default=True, cast=bool)

# O healthcheck do Nginx chama http://localhost/health/ de dentro do
# container, sem X-Forwarded-Proto. Sem a isenção ele receberia 301 e não
# chegaria a consultar o banco.
SECURE_REDIRECT_EXEMPT = [r"^health/$"]

# HSTS desativado de propósito: o certificado é renovado à mão e já ficou
# vencido em produção. Ver docs/AMBIENTE-SERVIDOR.md, seção 4.1.
SECURE_HSTS_SECONDS = 0
SILENCED_SYSTEM_CHECKS = ["security.W004"]

# O Django confere a assinatura do anexo; o Nginx lê o arquivo do disco.
MIDIA_SERVIR_VIA_NGINX = True

EMAIL_BACKEND = config(
    "EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend"
)

# Logs no stdout do container (rotacionados pelo daemon.json do Docker).
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
