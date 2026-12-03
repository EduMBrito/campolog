from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.exceptions import PermissionDenied
from core.permissions import RoleBasedPermission
from django.contrib.auth import get_user_model
from .models import RegistoCampo, UnidadeProdutiva
from agronomia.models import CicloCultivo
from .serializers import RegistoCampoSerializer, RelatorioCicloSerializer, UnidadeSerializer
from core.views import BaseTenantViewSet
from core.tenancy import exigir_unidade_ativa
from core.audit import AuditMixin
from core.models import LogAuditoria

User = get_user_model()

class RegistoCampoViewSet(AuditMixin, BaseTenantViewSet):
    """API para gerir os registos diários do Caderno de Campo"""
    queryset = RegistoCampo.objects.all()
    serializer_class = RegistoCampoSerializer
    permission_classes = [IsAuthenticated, RoleBasedPermission]

    def perform_create(self, serializer):
        # Salva injetando o AUTOR e a UNIDADE ativa (vínculo conferido).
        serializer.save(autor=self.request.user, unidade=exigir_unidade_ativa(self.request))
        # perform_update/destroy são auditados pelo AuditMixin; o create é
        # registado aqui por causa da injeção de autor/unidade.
        self.registrar_log(
            LogAuditoria.Acao.CRIAR,
            serializer.instance,
            dados_novos=self.snapshot(serializer.instance),
        )

class UnidadeViewSet(AuditMixin, viewsets.ModelViewSet):
    """CRUD de Unidades Produtivas com gestão de usuários vinculados."""
    serializer_class = UnidadeSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self.request.user, 'role', None) == 'ADMIN':
            return UnidadeProdutiva.objects.all()
        return UnidadeProdutiva.objects.filter(usuarios=self.request.user)

    def check_admin(self):
        if getattr(self.request.user, 'role', None) != 'ADMIN':
            raise PermissionDenied("Apenas administradores podem gerir unidades produtivas.")

    def perform_create(self, serializer):
        self.check_admin()
        serializer.save()
        self.registrar_log(
            LogAuditoria.Acao.CRIAR,
            serializer.instance,
            dados_novos=self.snapshot(serializer.instance),
        )

    def perform_update(self, serializer):
        self.check_admin()
        anteriores = self.snapshot(serializer.instance)
        serializer.save()
        self.registrar_log(
            LogAuditoria.Acao.ATUALIZAR,
            serializer.instance,
            dados_anteriores=anteriores,
            dados_novos=self.snapshot(serializer.instance),
        )

    def perform_destroy(self, instance):
        self.check_admin()
        anteriores = self.snapshot(instance)
        self.registrar_log(
            LogAuditoria.Acao.EXCLUIR,
            instance,
            dados_anteriores=anteriores,
        )
        instance.delete()

    @action(detail=True, methods=['post'], url_path='adicionar-usuario')
    def adicionar_usuario(self, request, pk=None):
        self.check_admin()
        unidade = self.get_object()
        usuario_id = request.data.get('usuario_id')
        try:
            user = User.objects.get(id=usuario_id)
            unidade.usuarios.add(user)
            self.registrar_log(
                LogAuditoria.Acao.ATUALIZAR,
                unidade,
                dados_novos={'evento': 'adicionar_usuario', 'usuario_id': user.id, 'usuario': user.username},
            )
            return Response({'detail': f'Usuário {user.username} adicionado com sucesso.'})
        except User.DoesNotExist:
            return Response({'detail': 'Usuário não encontrado.'}, status=404)

    @action(detail=True, methods=['post'], url_path='remover-usuario')
    def remover_usuario(self, request, pk=None):
        self.check_admin()
        unidade = self.get_object()
        usuario_id = request.data.get('usuario_id')
        try:
            user = User.objects.get(id=usuario_id)
            unidade.usuarios.remove(user)
            self.registrar_log(
                LogAuditoria.Acao.ATUALIZAR,
                unidade,
                dados_anteriores={'evento': 'remover_usuario', 'usuario_id': user.id, 'usuario': user.username},
            )
            return Response({'detail': f'Usuário {user.username} removido com sucesso.'})
        except User.DoesNotExist:
            return Response({'detail': 'Usuário não encontrado.'}, status=404)


class RelatorioViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """
    Dossiê de rastreabilidade de um ciclo: página pública do QR Code.

    Só consulta individual, pelo código aleatório do ciclo. Não há listagem:
    antes, GET /relatorios/ciclo/ devolvia todos os ciclos de todas as
    unidades a qualquer visitante.
    """
    queryset = CicloCultivo.objects.select_related('cultura', 'talhao').prefetch_related(
        'registos_campo__ciclo__talhao', 'registos_campo__ciclo__cultura'
    )
    serializer_class = RelatorioCicloSerializer
    permission_classes = [AllowAny]
    authentication_classes = []
    lookup_field = 'codigo_publico'
    lookup_value_regex = '[0-9a-f-]{36}'
