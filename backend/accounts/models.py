from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.db import models

class UserManager(DjangoUserManager):
    """Gerenciador que dá papel de Administrador a quem é superusuário."""

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        """Cria superusuário já com role=ADMIN (o padrão do campo é DISCENTE)."""
        extra_fields.setdefault("role", "ADMIN")
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    objects = UserManager()

    # Definindo as opções do campo 'role' (Papel)
    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'Administrador'
        DOCENTE = 'DOCENTE', 'Docente'
        DISCENTE = 'DISCENTE', 'Discente'
        AUDITOR = 'AUDITOR', 'Auditor'

    # Adicionando o campo customizado
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.DISCENTE, # Discente como padrão por segurança
        verbose_name='Papel do Usuário'
    )

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"