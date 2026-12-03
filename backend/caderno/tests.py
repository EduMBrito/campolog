import tempfile
import time
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from agronomia.models import CicloCultivo, Cultura, Talhao
from caderno.midia import url_assinada
from caderno.models import RegistoCampo, UnidadeProdutiva

User = get_user_model()

MEDIA_TEMP = tempfile.mkdtemp(prefix="campolog-testes-media-")


@override_settings(MEDIA_ROOT=MEDIA_TEMP, MIDIA_SERVIR_VIA_NGINX=False)
class ComAnexoTestCase(APITestCase):
    """Base: uma unidade, um ciclo e um registro com foto anexada."""

    def setUp(self):
        self.unidade = UnidadeProdutiva.objects.create(nome="Campus")
        self.autor = User.objects.create_user(username="aluno", password="x", role="DISCENTE")
        self.unidade.usuarios.add(self.autor)
        talhao = Talhao.objects.create(nome="A", area_m2=10, unidade=self.unidade)
        self.ciclo = CicloCultivo.objects.create(
            unidade=self.unidade,
            talhao=talhao,
            cultura=Cultura.objects.create(nome="Coentro"),
            data_inicio="2026-01-01",
            data_fim_prevista="2026-03-01",
        )
        self.registo = RegistoCampo.objects.create(
            unidade=self.unidade,
            ciclo=self.ciclo,
            autor=self.autor,
            tipo="OBSERVACAO",
            descricao="Folhas amarelas",
            anexo=SimpleUploadedFile("foto.jpg", b"conteudo-da-foto", content_type="image/jpeg"),
        )
        self.nome = self.registo.anexo.name

    def _caminho(self, url: str) -> str:
        partes = urlparse(url)
        return f"{partes.path}?{partes.query}"


class MidiaAssinadaTestCase(ComAnexoTestCase):
    """Anexos só com link assinado e dentro da validade."""

    def test_link_assinado_entrega_o_arquivo(self):
        resp = self.client.get(self._caminho(url_assinada(self.nome)))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(b"".join(resp.streaming_content), b"conteudo-da-foto")
        self.assertTrue(resp["Cache-Control"].startswith("private"))

    def test_sem_assinatura_e_negado(self):
        resp = self.client.get(f"/media/{self.nome}")
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_assinatura_adulterada_e_negada(self):
        url = url_assinada(self.nome)
        resp = self.client.get(self._caminho(url).replace("sig=", "sig=0"))
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_assinatura_de_outro_arquivo_e_negada(self):
        consulta = urlparse(url_assinada(self.nome)).query
        resp = self.client.get(f"/media/diario/outro.jpg?{consulta}")
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    @override_settings(MIDIA_URL_VALIDADE_SEGUNDOS=-1)
    def test_link_expirado_e_negado(self):
        resp = self.client.get(self._caminho(url_assinada(self.nome)))
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_api_do_diario_devolve_link_assinado(self):
        self.client.force_authenticate(self.autor)
        resp = self.client.get(
            "/api/caderno/diario/", HTTP_X_UNIDADE_ID=str(self.unidade.id)
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        anexo = resp.data[0]["anexo"]
        consulta = parse_qs(urlparse(anexo).query)
        self.assertIn("sig", consulta)
        self.assertGreater(int(consulta["exp"][0]), time.time())
        self.assertEqual(self.client.get(self._caminho(anexo)).status_code, 200)

    @override_settings(MIDIA_SERVIR_VIA_NGINX=True)
    def test_producao_delega_ao_nginx(self):
        resp = self.client.get(self._caminho(url_assinada(self.nome)))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp["X-Accel-Redirect"], f"/media-protegida/{self.nome}")
        self.assertEqual(resp["Content-Type"], "image/jpeg")


class RelatorioPublicoTestCase(ComAnexoTestCase):
    """Página pública do QR Code: código aleatório, sem autor, com fotos."""

    def _url(self, codigo) -> str:
        return f"/api/caderno/relatorios/ciclo/{codigo}/"

    def test_acesso_publico_pelo_codigo(self):
        resp = self.client.get(self._url(self.ciclo.codigo_publico))
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.content)
        self.assertEqual(len(resp.data["registos"]), 1)

    def test_registro_publico_nao_identifica_o_autor(self):
        registo = self.client.get(self._url(self.ciclo.codigo_publico)).data["registos"][0]
        self.assertNotIn("autor", registo)
        self.assertNotIn("autor_nome", registo)
        self.assertEqual(registo["descricao"], "Folhas amarelas")

    def test_registro_publico_mostra_a_foto(self):
        registo = self.client.get(self._url(self.ciclo.codigo_publico)).data["registos"][0]
        resp = self.client.get(self._caminho(registo["anexo"]))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_id_sequencial_nao_abre_o_relatorio(self):
        resp = self.client.get(self._url(self.ciclo.id))
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_nao_ha_listagem_publica(self):
        resp = self.client.get("/api/caderno/relatorios/ciclo/")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_codigos_sao_unicos(self):
        outro = CicloCultivo.objects.create(
            unidade=self.unidade,
            talhao=self.ciclo.talhao,
            cultura=self.ciclo.cultura,
            data_inicio="2026-04-01",
            data_fim_prevista="2026-06-01",
        )
        self.assertNotEqual(outro.codigo_publico, self.ciclo.codigo_publico)
