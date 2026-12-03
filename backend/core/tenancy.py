"""
Resolução da unidade produtiva ativa (multi-tenant).

O frontend informa a unidade ativa no cabeçalho X-Unidade-ID. O cabeçalho é
controlado pelo cliente, então nunca pode ser usado sem conferir que o usuário
logado está vinculado àquela unidade.
"""
from __future__ import annotations

from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request

from caderno.models import UnidadeProdutiva


def _id_do_cabecalho(request: Request) -> str:
    """Lê o X-Unidade-ID tolerando aspas que o frontend às vezes envia."""
    bruto = request.META.get("HTTP_X_UNIDADE_ID", "")
    return str(bruto).strip().strip('"').strip("'")


def obter_unidade_ativa(request: Request) -> UnidadeProdutiva | None:
    """
    Devolve a unidade do cabeçalho X-Unidade-ID somente se o usuário logado
    for membro dela. Cabeçalho ausente, inválido ou sem vínculo → None.
    """
    unidade_id = _id_do_cabecalho(request)
    if not unidade_id.isdigit() or not request.user.is_authenticated:
        return None
    return UnidadeProdutiva.objects.filter(
        id=int(unidade_id), usuarios=request.user
    ).first()


def exigir_unidade_ativa(request: Request) -> UnidadeProdutiva:
    """
    Como obter_unidade_ativa, mas para operações de escrita: cabeçalho
    ausente gera 400 e unidade sem vínculo gera 403.
    """
    if not _id_do_cabecalho(request):
        raise ValidationError({"detail": "Nenhuma unidade produtiva ativa informada."})
    unidade = obter_unidade_ativa(request)
    if unidade is None:
        raise PermissionDenied("Você não tem vínculo com a unidade produtiva informada.")
    return unidade
