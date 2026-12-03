"""
Acesso aos anexos do diário de campo por URL assinada (LGPD).

Os arquivos em MEDIA_ROOT não são públicos. A API só entrega o link de um
anexo a quem já pode ver o registro (usuário da unidade, ou o visitante da
página pública do QR Code), e o link leva uma assinatura HMAC com validade.

O link expira, a página não: cada vez que a API é consultada, links novos
são gerados. Um link copiado e repassado para de funcionar após o prazo.

Em produção o Django só confere a assinatura e devolve X-Accel-Redirect;
quem lê o arquivo do disco é o Nginx (location interna /media-protegida/).
"""
from __future__ import annotations

import mimetypes
import time
from urllib.parse import quote, urlencode

from django.conf import settings
from django.http import FileResponse, Http404, HttpRequest, HttpResponse, HttpResponseForbidden
from django.utils._os import safe_join
from django.utils.crypto import constant_time_compare, salted_hmac

_SAL = "campolog.caderno.midia"


def _assinatura(nome: str, expira_em: int) -> str:
    return salted_hmac(_SAL, f"{nome}:{expira_em}").hexdigest()


def url_assinada(nome: str, request: HttpRequest | None = None) -> str:
    """
    URL do arquivo `nome` (caminho relativo a MEDIA_ROOT) com assinatura
    válida por MIDIA_URL_VALIDADE_SEGUNDOS. Absoluta se houver `request`.
    """
    expira_em = int(time.time()) + settings.MIDIA_URL_VALIDADE_SEGUNDOS
    consulta = urlencode({"exp": expira_em, "sig": _assinatura(nome, expira_em)})
    caminho = f"{settings.MEDIA_URL}{quote(nome)}?{consulta}"
    return request.build_absolute_uri(caminho) if request is not None else caminho


def servir_midia(request: HttpRequest, nome: str) -> HttpResponse:
    """Entrega o arquivo se a assinatura confere e não expirou; senão 403."""
    exp = request.GET.get("exp", "")
    sig = request.GET.get("sig", "")
    if not exp.isdigit() or not constant_time_compare(sig, _assinatura(nome, int(exp))):
        return HttpResponseForbidden("Link de anexo inválido.")
    restante = int(exp) - int(time.time())
    if restante <= 0:
        return HttpResponseForbidden("Link de anexo expirado. Recarregue a página.")

    try:
        caminho = safe_join(str(settings.MEDIA_ROOT), nome)
    except Exception:  # SuspiciousFileOperation: tentativa de sair de MEDIA_ROOT
        return HttpResponseForbidden("Caminho inválido.")

    tipo, _ = mimetypes.guess_type(nome)
    cache = f"private, max-age={restante}"

    if settings.MIDIA_SERVIR_VIA_NGINX:
        # O Nginx confere a existência e lê o arquivo; o Django não toca o disco.
        resposta = HttpResponse(content_type=tipo or "application/octet-stream")
        resposta["X-Accel-Redirect"] = f"/media-protegida/{quote(nome)}"
        resposta["Cache-Control"] = cache
        return resposta

    try:
        resposta = FileResponse(open(caminho, "rb"), content_type=tipo)
    except (FileNotFoundError, IsADirectoryError):
        raise Http404("Anexo não encontrado.")
    resposta["Cache-Control"] = cache
    return resposta
