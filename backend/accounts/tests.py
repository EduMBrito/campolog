from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework import status
from rest_framework.test import APITestCase

from agronomia.models import CicloCultivo, Cultura, Talhao
from caderno.models import UnidadeProdutiva

User = get_user_model()

USUARIOS_URL = "/api/accounts/usuarios-unidade/"


class GestaoUsuariosTestCase(APITestCase):
    """A API de usuários é exclusiva de ADMIN membro da unidade ativa."""

    def setUp(self):
        self.unidade = UnidadeProdutiva.objects.create(nome="Campus Teste")
        self.outra = UnidadeProdutiva.objects.create(nome="Outro Campus")

        self.admin = User.objects.create_user(username="chefe", password="x", role="ADMIN")
        self.discente = User.objects.create_user(username="aluno", password="x", role="DISCENTE")
        self.unidade.usuarios.add(self.admin, self.discente)

        self.headers = {"HTTP_X_UNIDADE_ID": str(self.unidade.id)}

    def test_discente_nao_lista_nem_cria_usuarios(self):
        self.client.force_authenticate(self.discente)
        self.assertEqual(
            self.client.get(USUARIOS_URL, **self.headers).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        resp = self.client.post(
            USUARIOS_URL,
            {"username": "intruso", "password": "x", "role": "ADMIN"},
            **self.headers,
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(User.objects.filter(username="intruso").exists())

    def test_discente_nao_se_promove(self):
        self.client.force_authenticate(self.discente)
        resp = self.client.patch(
            f"{USUARIOS_URL}{self.discente.id}/",
            {"role": "ADMIN", "is_superuser": True},
            **self.headers,
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.discente.refresh_from_db()
        self.assertEqual(self.discente.role, "DISCENTE")
        self.assertFalse(self.discente.is_superuser)

    def test_admin_nao_concede_superusuario_pela_api(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.patch(
            f"{USUARIOS_URL}{self.discente.id}/",
            {"is_superuser": True},
            **self.headers,
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.content)
        self.discente.refresh_from_db()
        self.assertFalse(self.discente.is_superuser)

    def test_admin_cria_usuario_vinculado_a_unidade(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.post(
            USUARIOS_URL,
            {"username": "novo", "password": "x", "role": "DOCENTE"},
            **self.headers,
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.content)
        self.assertTrue(self.unidade.usuarios.filter(username="novo").exists())

    def test_admin_nao_opera_em_unidade_sem_vinculo(self):
        self.client.force_authenticate(self.admin)
        alheio = {"HTTP_X_UNIDADE_ID": str(self.outra.id)}
        resp = self.client.post(
            USUARIOS_URL, {"username": "novo", "password": "x"}, **alheio
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(USUARIOS_URL, **alheio).data, [])


class IsolamentoPorUnidadeTestCase(APITestCase):
    """O cabeçalho X-Unidade-ID só vale para unidades das quais o usuário é membro."""

    def setUp(self):
        self.minha = UnidadeProdutiva.objects.create(nome="Minha")
        self.alheia = UnidadeProdutiva.objects.create(nome="Alheia")

        self.docente = User.objects.create_user(username="prof", password="x", role="DOCENTE")
        self.minha.usuarios.add(self.docente)

        cultura = Cultura.objects.create(nome="Coentro")
        self.talhao_alheio = Talhao.objects.create(nome="Alheio", area_m2=10, unidade=self.alheia)
        self.ciclo_alheio = CicloCultivo.objects.create(
            unidade=self.alheia,
            talhao=self.talhao_alheio,
            cultura=cultura,
            data_inicio="2026-01-01",
            data_fim_prevista="2026-03-01",
        )
        self.talhao_meu = Talhao.objects.create(nome="Meu", area_m2=10, unidade=self.minha)
        self.cultura = cultura

        self.client.force_authenticate(self.docente)
        self.meu = {"HTTP_X_UNIDADE_ID": str(self.minha.id)}
        self.alheio = {"HTTP_X_UNIDADE_ID": str(self.alheia.id)}

    def test_nao_le_dados_de_unidade_alheia(self):
        resp = self.client.get("/api/agronomia/talhoes/", **self.alheio)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        results = resp.data["results"] if isinstance(resp.data, dict) else resp.data
        self.assertEqual(len(results), 0)

    def test_nao_escreve_em_unidade_alheia(self):
        resp = self.client.post(
            "/api/agronomia/talhoes/", {"nome": "Invasor", "area_m2": 1}, **self.alheio
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Talhao.objects.filter(nome="Invasor").exists())

    def test_dashboard_de_unidade_alheia_negado(self):
        resp = self.client.get("/api/agronomia/dashboard-stats/", **self.alheio)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_registro_nao_aponta_para_ciclo_alheio(self):
        resp = self.client.post(
            "/api/caderno/diario/",
            {"ciclo": self.ciclo_alheio.id, "tipo": "OBSERVACAO", "descricao": "x"},
            **self.meu,
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ciclo", resp.data)

    def test_ciclo_nao_aponta_para_talhao_alheio(self):
        resp = self.client.post(
            "/api/agronomia/ciclos/",
            {
                "talhao": self.talhao_alheio.id,
                "cultura": self.cultura.id,
                "data_inicio": "2026-01-01",
                "data_fim_prevista": "2026-03-01",
            },
            **self.meu,
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("talhao", resp.data)


class CreateSuperuserTestCase(APITestCase):
    def test_superusuario_nasce_admin(self):
        call_command(
            "createsuperuser", username="raiz", email="raiz@example.com", interactive=False, verbosity=0
        )
        self.assertEqual(User.objects.get(username="raiz").role, "ADMIN")

    def test_usuario_comum_continua_discente(self):
        self.assertEqual(User.objects.create_user(username="comum", password="x").role, "DISCENTE")
