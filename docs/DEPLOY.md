# Deploy do CampoLog em produção

Fluxo de implantação no servidor do campus. O contexto completo do ambiente
(instâncias, rede, armadilhas já conhecidas) está em
[`AMBIENTE-SERVIDOR.md`](AMBIENTE-SERVIDOR.md). Leia esse documento antes.

```
push na main → CI (testes + build linux/amd64) → ghcr.io
             → (manual, por SSH na pve-apps) → pull → migrate → up -d
```

Nada é construído no servidor nem no Mac. O desenvolvimento é em Mac ARM e o
servidor é x86_64: as imagens de produção saem **só** do CI.

---

## 1. O que está no repositório

| Arquivo | Papel |
|---|---|
| `docker-compose.prod.yml` | Compose de **produção**. No servidor vira `/opt/stacks/campolog/docker-compose.yml` |
| `docker-compose.yml` | Compose de **desenvolvimento**: sobe PostgreSQL próprio. **Nunca copiar para o servidor** |
| `docker/backend.Dockerfile` | Imagem `campolog-web`: Django + Gunicorn, usuário UID 1000 |
| `docker/nginx.Dockerfile` | Imagem `campolog-nginx`: build do React + estáticos do Django + `nginx.prod.conf` |
| `docker/nginx.prod.conf` | IP real vindo do Caddy, limite de login, `/health/`, SPA |
| `docker/campolog.caddy` | Site do CampoLog no Caddy da `pve-proxy` |
| `backend/config/settings/production.py` | Settings de produção (lê o `.env`) |
| `.github/workflows/ci.yml` | Testes e publicação das imagens |

## 2. Imagens e tags

| Imagem | Plataforma |
|---|---|
| `ghcr.io/edumbrito/campolog-web:<tag>` | `linux/amd64` |
| `ghcr.io/edumbrito/campolog-nginx:<tag>` | `linux/amd64` |

O CI publica a cada push na `main`, com duas formas de tag:

- **SHA completo do commit** (40 caracteres), em todo push na `main`.
- **`vX.Y.Z`**, quando uma tag de versão é enviada (`git push origin v1.0.0`).

Não existe `latest`, de propósito: rollback é trocar a tag pela anterior.

Para descobrir a tag a usar, no Mac:

```bash
git fetch origin && git rev-parse origin/main
```

Antes de ir ao servidor, confirme que o CI terminou e que a imagem existe e é
amd64:

```bash
docker buildx imagetools inspect ghcr.io/edumbrito/campolog-web:<sha>
docker buildx imagetools inspect ghcr.io/edumbrito/campolog-nginx:<sha>
# deve listar "Platform: linux/amd64"
```

Pacotes novos no GHCR nascem **privados**. O servidor já está autenticado no
`ghcr.io` com o usuário `brito`, então o `pull` funciona mesmo assim.

## 3. O `.env` de produção

Ele existe **só** em `/opt/stacks/campolog/.env`, com `chmod 600`, e nunca vai
para o Git. Nomes exatos das variáveis que o projeto lê:

```
DJANGO_SETTINGS_MODULE=config.settings.production
SECRET_KEY=<gerar>
ALLOWED_HOSTS=campolog.zonarural.ifsertao-pe.edu.br,localhost

DB_NAME=campolog
DB_USER=campolog
DB_PASSWORD=<do gerenciador de senhas>
DB_HOST=172.16.172.12
DB_PORT=5432

IMAGE_TAG=<sha ou vX.Y.Z>

SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True

EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
```

- `SECRET_KEY`: gerar com
  `python3 -c 'import secrets; print(secrets.token_urlsafe(50))'` e guardar no
  gerenciador de senhas.
- `localhost` em `ALLOWED_HOSTS` é exigência do healthcheck, que chama
  `http://localhost/health/` de dentro do container.
- `IMAGE_TAG` **precisa existir como linha própria**: o script
  `/usr/local/bin/deploy` faz `sed` nela.
- Para validar em HTTP antes do TLS, as três `SECURE_*`/`*_COOKIE_SECURE` vão
  para `False` **juntas**.
- Sem Redis: o CampoLog não usa cache nem Celery. Os databases 2 e 3
  reservados no Redis continuam sem uso.
- `SECRET_KEY`, `ALLOWED_HOSTS` e `DB_PASSWORD` não têm valor padrão em
  produção: se faltarem, o container não sobe, em vez de subir inseguro.

---

## 4. Primeiro deploy

Siga o checklist da seção 12 de `AMBIENTE-SERVIDOR.md`. Os comandos abaixo
cobrem esse checklist na ordem.

### 4.1 `pve-db`: database e usuário

Gere a senha antes (`openssl rand -base64 24`) e guarde-a no gerenciador.

```bash
ssh brito@172.16.172.12
sudo -u postgres psql
```

Um comando por vez. O `\c` **sozinho**, nunca colado junto com outra linha:

```sql
CREATE USER campolog WITH ENCRYPTED PASSWORD 'senha-gerada';
```
```sql
CREATE DATABASE campolog WITH OWNER campolog ENCODING 'UTF8';
```
```sql
\c campolog
```
```sql
REVOKE ALL ON SCHEMA public FROM PUBLIC;
```

Saia com `\q` e depois:

```bash
sudo rm -f /var/lib/postgresql/.psql_history
sudo grep campolog /etc/postgresql/16/main/pg_hba.conf
```

Se o `grep` não mostrar nada:

```bash
echo 'host campolog campolog 172.16.172.11/32 scram-sha-256' | sudo tee -a /etc/postgresql/16/main/pg_hba.conf
sudo systemctl reload postgresql@16-main
```

### 4.2 `pve-apps`: diretórios e conexão ao banco

```bash
ssh brito@172.16.172.11
sudo mkdir -p /opt/stacks/campolog/media
sudo chown -R brito:brito /opt/stacks/campolog
sudo chown -R 1000:1000 /opt/stacks/campolog/media
psql -h 172.16.172.12 -U campolog -d campolog -c "SELECT 1;"
```

Se o `psql` travar sem resposta, o problema é firewall. Recusa rápida citando
`pg_hba` é regra de autenticação.

### 4.3 Mac: copiar o Compose de produção e o site do Caddy

Da raiz do repositório, já na `main` atualizada:

```bash
scp docker-compose.prod.yml brito@172.16.172.11:/opt/stacks/campolog/docker-compose.yml
scp docker/campolog.caddy brito@172.16.172.10:~/campolog.caddy
```

Note que o **origem** é `docker-compose.prod.yml`, e não `docker-compose.yml`.

### 4.4 `pve-apps`: `.env`, conferência e subida

```bash
cd /opt/stacks/campolog
nano .env          # colar o bloco da seção 3 e preencher os marcadores
chmod 600 .env
docker compose config | grep -E "image:|8002|media|postgres"
```

O resultado certo:

- duas imagens `ghcr.io/edumbrito/campolog-...:<sha>`;
- `host_ip: 172.16.172.11` com `published: "8002"`;
- `media` montado nos dois serviços, com `read_only: true` no nginx;
- **nenhuma** linha com `postgres`.

Se aparecer `postgres`, o arquivo copiado foi o de desenvolvimento. Pare.

```bash
docker compose pull
docker compose run --rm web python manage.py migrate --noinput
docker compose run --rm web python manage.py createsuperuser
```

O `createsuperuser` cria o usuário com papel `DISCENTE`, porque o campo `role`
tem esse valor padrão e o comando não pergunta. Sem o passo abaixo, o
administrador não vê o cadastro de usuários:

```bash
docker compose run --rm web python manage.py shell -c "from accounts.models import User; print(User.objects.filter(username='SEU_USUARIO').update(role='ADMIN'))"
```

Deve imprimir `1`. Depois:

```bash
docker compose up -d
docker compose ps        # nginx leva ~30 s para ir de starting a healthy
```

### 4.5 `pve-proxy`: site no Caddy

```bash
ssh brito@172.16.172.10
sudo install -o root -g root -m 644 ~/campolog.caddy /etc/caddy/sites/campolog.caddy
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
systemctl is-active caddy
```

`validate` só confere a sintaxe: o que vale é o `is-active` responder `active`.
Se responder `failed`, use `restart`, não `reload`.

Teste de dentro da `pve-proxy` (ela não resolve o DNS interno):

```bash
curl -I --resolve campolog.zonarural.ifsertao-pe.edu.br:443:127.0.0.1 https://campolog.zonarural.ifsertao-pe.edu.br
```

### 4.6 Verificação final

De uma máquina na rede do campus:

```bash
curl -I https://campolog.zonarural.ifsertao-pe.edu.br
```

A tabela de diagnóstico está na seção 6 de `AMBIENTE-SERVIDOR.md`.

Na `pve-apps`, confira que o Nginx enxerga o IP real do cliente:

```bash
docker compose logs nginx | tail
```

Deve aparecer o IP da máquina de teste. Se aparecer o gateway da bridge do
Docker, acrescente **essa faixa específica** em `set_real_ip_from` no
`docker/nginx.prod.conf` (nova imagem pelo CI). Nunca use uma faixa ampla.

No navegador, em `https://campolog.zonarural.ifsertao-pe.edu.br`, abra
DevTools → Application e confirme:

- **Manifest:** carregado, com ícones sem erro;
- **Service Workers:** `sw.js` ativo, escopo `/`.

---

## 5. Deploys seguintes

Depois do merge na `main` e do CI verde, na `pve-apps`:

```bash
deploy campolog <sha>
```

Ou, à mão:

```bash
cd /opt/stacks/campolog
sed -i 's/^IMAGE_TAG=.*/IMAGE_TAG=<sha>/' .env
grep ^IMAGE_TAG= .env
docker compose pull
docker compose run --rm web python manage.py migrate --noinput
docker compose up -d
docker compose ps
```

## 6. Rollback

Mesmo procedimento, com o SHA anterior:

```bash
deploy campolog <sha-anterior>
```

Se a versão nova aplicou migration que altera dados, voltar só a imagem pode
não bastar. Nesse caso, restaure banco e `media/` **do mesmo momento**, pela
rotina centralizada (seção 9 de `AMBIENTE-SERVIDOR.md`).

## 7. Operação

| Tarefa | Comando (em `/opt/stacks/campolog`) |
|---|---|
| Logs | `docker compose logs -f web` / `nginx` |
| Redefinir senha (sem SMTP) | `docker compose run --rm web python manage.py changepassword <usuario>` |
| Estado | `docker compose ps` |

Backup: o banco é salvo pela rotina centralizada da `pve-db`. O CampoLog
**não** tem `pg_dump` próprio. O `media/` precisa entrar no backup da
`pve-apps`.
