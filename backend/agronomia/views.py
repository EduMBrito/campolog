from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from .models import Cultura, Talhao, CicloCultivo
from .serializers import CulturaSerializer, TalhaoSerializer, CicloCultivoSerializer
from caderno.models import RegistoCampo
from caderno.serializers import RegistoCampoSerializer
from core.views import BaseTenantViewSet
from core.tenancy import exigir_unidade_ativa
from core.permissions import RoleBasedPermission
from core.audit import AuditMixin


class CulturaViewSet(AuditMixin, viewsets.ModelViewSet):
    queryset = Cultura.objects.all()
    serializer_class = CulturaSerializer
    permission_classes = [IsAuthenticated, RoleBasedPermission]


class TalhaoViewSet(AuditMixin, BaseTenantViewSet):
    queryset = Talhao.objects.all()
    serializer_class = TalhaoSerializer
    permission_classes = [IsAuthenticated, RoleBasedPermission]


class CicloCultivoViewSet(AuditMixin, BaseTenantViewSet):
    queryset = CicloCultivo.objects.all()
    serializer_class = CicloCultivoSerializer
    permission_classes = [IsAuthenticated, RoleBasedPermission]


class DashboardStatsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        unidade = exigir_unidade_ativa(request)

        ultimos_registros = RegistoCampo.objects.filter(unidade=unidade).order_by('-id')[:5]

        return Response({
            'unidade_nome': unidade.nome,
            'total_talhoes': Talhao.objects.filter(unidade=unidade).count(),
            'culturas_cadastradas': Cultura.objects.count(),
            'ciclos_ativos': CicloCultivo.objects.filter(unidade=unidade, status='ATIVO').count(),
            'total_diario': RegistoCampo.objects.filter(unidade=unidade).count(),
            'ultimas_atividades': RegistoCampoSerializer(
                ultimos_registros, many=True, context={'request': request}
            ).data,
        })
