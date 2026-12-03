from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied
from rest_framework.views import APIView
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.views import TokenObtainPairView
from .serializers import UserSerializer, CustomTokenObtainPairSerializer
from core.tenancy import exigir_unidade_ativa, obter_unidade_ativa
from .permissions import IsAdmin

User = get_user_model()

class CustomTokenObtainPairView(TokenObtainPairView):
    """
    View customizada que intercepta o login do JWT e força
    o uso do nosso serializer para injetar o ID e o Papel (role).
    """
    serializer_class = CustomTokenObtainPairSerializer


class UserViewSet(viewsets.ModelViewSet):
    """
    API para gerir os usuários vinculados à Unidade Produtiva ativa.

    Exclusiva para ADMIN, e só dentro de uma unidade da qual ele é membro.
    """
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated, IsAdmin]

    def get_queryset(self):
        unidade = obter_unidade_ativa(self.request)
        if unidade is None:
            return User.objects.none()
        return unidade.usuarios.all()

    def perform_create(self, serializer):
        unidade = exigir_unidade_ativa(self.request)
        # Salva o usuário (senha criptografada no serializer) e o vincula
        # à unidade ativa.
        novo_usuario = serializer.save()
        unidade.usuarios.add(novo_usuario)


class TodosUsuariosView(APIView):
    """Lista todos os usuários do sistema — exclusivo para ADMIN."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if getattr(request.user, 'role', None) != 'ADMIN':
            raise PermissionDenied("Acesso restrito a administradores.")
        users = User.objects.all().values('id', 'username', 'email', 'role')
        return Response(list(users))