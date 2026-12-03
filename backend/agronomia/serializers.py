from rest_framework import serializers

from core.tenancy import obter_unidade_ativa
from .models import Cultura, Talhao, CicloCultivo


class CulturaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cultura
        fields = '__all__'


class TalhaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Talhao
        fields = '__all__'
        read_only_fields = ['unidade']


class CicloCultivoSerializer(serializers.ModelSerializer):
    cultura_nome = serializers.CharField(source='cultura.nome', read_only=True)
    cultura_variedade = serializers.CharField(source='cultura.variedade', read_only=True, default='')
    talhao_nome = serializers.CharField(source='talhao.nome', read_only=True)
    unidade_nome = serializers.CharField(source='unidade.nome', read_only=True)

    class Meta:
        model = CicloCultivo
        fields = '__all__'
        read_only_fields = ['unidade']

    def validate_talhao(self, talhao: Talhao) -> Talhao:
        """O talhão do ciclo precisa pertencer à unidade ativa do usuário."""
        unidade = obter_unidade_ativa(self.context["request"])
        if unidade is None or talhao.unidade_id != unidade.id:
            raise serializers.ValidationError("Talhão não pertence à unidade produtiva ativa.")
        return talhao
