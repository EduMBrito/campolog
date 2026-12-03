# Ambiente de produção do campus — contexto para o deploy do CampoLog

Documento de contexto para quem for preparar o deploy do CampoLog no servidor
do campus (IFSertãoPE, Campus Petrolina Zona Rural).

**Este ambiente já existe e está em produção.** O Portal de Agronomia foi
implantado nele e está no ar. O CampoLog é a segunda aplicação a entrar, e
reutiliza a estrutura inteira — nada de infraestrutura precisa ser criado.

Escrito em **3 de dezembro de 2026**. Os valores marcados como **verificado**
foram conferidos em execução real durante a implantação do Portal. Os marcados
como **confirmar** são expectativa e devem ser checados antes de usar.

---

## 1. O que já existe

Cinco instâncias no Proxmox (host `docentes`), na rede `172.16.172.0/24`:

| ID | Nome | Tipo | IP | Papel | Estado |
|---|---|---|---|---|---|
| 100 | `pve-proxy` | LXC | 172.16.172.10 | Caddy — entrada única e TLS | **verificado** |
| 101 | `pve-apps` | VM | 172.16.172.11 | Docker — todas as aplicações | **verificado** |
| 102 | `pve-db` | LXC | 172.16.172.12 | PostgreSQL 16 compartilhado | **verificado** |
| 103 | `pve-cache` | LXC | 172.16.172.13 | Redis compartilhado | **verificado** |
| 104 | `pve-backup` | VM | 172.16.172.14 | Proxmox Backup Server | **confirmar** |

Todas em Ubuntu 24.04 LTS, exceto a `pve-backup` (appliance Debian do PBS).

O fluxo de uma requisição:

```
navegador → DNS interno (FortiGate) → pve-proxy:443 (Caddy, TLS)
          → pve-apps:800X (Nginx do container) → Gunicorn
          → pve-db:5432 / pve-cache:6379
```

---

## 2. Duas divergências em relação aos padrões do projeto

Importante, porque `padroes/infra.md` e `padroes/deploy.md` descrevem outra
coisa e induzem ao erro se lidos isoladamente.

### 2.1 O proxy é Caddy, não Nginx

`padroes/infra.md` diz Nginx. A implementação usa **Caddy**, escolhido por
gerenciar TLS sozinho e exigir menos manutenção de um mantenedor único.

Consequência prática: **o Caddy padrão não tem rate limiting.** O plugin é de
terceiros e exigiria recompilar o binário com `xcaddy` a cada atualização. Por
isso o limite de tentativas de login fica **no Nginx de cada aplicação**, não
centralizado no proxy. O CampoLog deve seguir esse mesmo desenho.

Cada aplicação traz o próprio Nginx como serviço do Compose. O Caddy fala com
esse Nginx, nunca direto com o Gunicorn.

### 2.2 O deploy não é disparado pelo GitHub Actions

`padroes/deploy.md` descreve o runner conectando por SSH na VM. **Isso não
funciona aqui:** `172.16.172.11` é rede privada atrás do firewall
institucional, e o runner hospedado pelo GitHub não tem rota até lá.

O modelo em uso:

```
push na main → CI constrói e publica as imagens no ghcr.io
             → (manual, pelo mantenedor, por SSH na pve-apps)
             → docker compose pull && migrate && up -d
```

O CI faz todo o trabalho pesado — lint, testes, build, publicação. O passo
final é um comando do mantenedor. Como todo deploy é feito por uma pessoa só,
automatizar o gatilho resolveria um problema que não existe.

Nada é construído no servidor. A CPU é de 2010.

---

## 3. Recursos já reservados para o CampoLog

| Recurso | Valor | Estado |
|---|---|---|
| Subdomínio | `campolog.zonarural.ifsertao-pe.edu.br` | **verificado** — já no DNS interno do FortiGate, apontando para 172.16.172.10 |
| Porta na `pve-apps` | **8002** | reservada no mapa de portas (Portal usa 8001) |
| Redis — cache | database lógico **2** | reservado |
| Redis — broker Celery | database lógico **3** | reservado |
| Linha no `pg_hba.conf` | `host campolog campolog 172.16.172.11/32 scram-sha-256` | **confirmar** — foi escrita, mas o cluster foi recriado depois |
| Database e usuário `campolog` | — | **não existem ainda**, precisam ser criados |
| Diretório `/opt/stacks/campolog/` | — | **não existe ainda** |

O certificado TLS é curinga (`*.zonarural.ifsertao-pe.edu.br`), emitido pela
RNP/ICPEdu, e **já cobre o CampoLog** — não é preciso pedir outro. Renovado em
3 de dezembro de 2026, válido até **8 de junho de 2027**.

---

## 4. Como cada camada funciona

### 4.1 `pve-proxy` — Caddy (172.16.172.10)

Configuração modular: `/etc/caddy/Caddyfile` contém apenas
`import sites/*.caddy`, e cada aplicação tem um arquivo próprio em
`/etc/caddy/sites/`.

O arquivo do CampoLog será algo como:

```
campolog.zonarural.ifsertao-pe.edu.br {
    tls /etc/caddy/certs/zonarural.crt /etc/caddy/certs/zonarural.key
    reverse_proxy 172.16.172.11:8002
    encode gzip
    request_body {
        max_size 20MB
    }
    header {
        X-Content-Type-Options "nosniff"
        X-Frame-Options "SAMEORIGIN"
    }
}
```

Depois: `sudo caddy validate --config /etc/caddy/Caddyfile`,
`sudo systemctl reload caddy`, e confirmar com `systemctl is-active caddy`.

**O Caddy envia `Host`, `X-Forwarded-For` e `X-Forwarded-Proto` por padrão** —
não é preciso declará-los. Os três importam:

| Cabeçalho | Se faltar |
|---|---|
| `X-Forwarded-Proto` | O Django responde 301 para `https://`, o proxy reencaminha em HTTP, e o resultado é **laço infinito de redirecionamento** |
| `X-Forwarded-For` | O limitador de login enxerga o IP do proxy; todos compartilham o mesmo balde e um atacante tranca os usuários legítimos |
| `Host` | URLs geradas saem erradas |

**O proxy não serve `/static/` nem `/media/`.** Isso é do Nginx da aplicação.

**Certificado:** `/etc/caddy/certs/zonarural.crt` (fullchain: folha +
intermediário) e `zonarural.key`, dono `caddy:caddy`, modo 644 e 600, diretório
700.

Emissão manual pela RNP/ICPEdu, solicitada pela reitoria, com validade de 6
meses. **Vigente até 8 de junho de 2027.** O SAN cobre
`*.zonarural.ifsertao-pe.edu.br` e `zonarural.ifsertao-pe.edu.br`, mais as
mesmas duas grafadas sem o hífen em `ifsertaope` — o `CN` usa a forma sem
hífen, o que não importa, porque navegador moderno só lê o SAN.

Conferir a qualquer momento:

```bash
openssl x509 -in /etc/caddy/certs/zonarural.crt -noout -enddate -ext subjectAltName
```

**Não há renovação automática, e não há alerta automático** — sem SMTP
configurado, cron não notifica ninguém. O mecanismo real é lembrete no
calendário, 30 dias antes. Na renovação anterior o certificado ficou 11 dias
vencido em produção: a emissão saiu a tempo, a entrega é que atrasou.

**Não ativar HSTS.** `Strict-Transport-Security` transforma certificado vencido
em bloqueio total, sem opção de prosseguir, por toda a duração do `max-age`.
Com ciclo manual de 6 meses dependendo de terceiros, aqueles 11 dias teriam
sido 11 dias de portal inacessível. O HSTS só passa a fazer sentido se a
emissão virar automática (ACME).

**Procedimento de troca**, com o par novo já conferido (SAN, datas, e o hash de
`openssl x509 -noout -pubkey` igual ao de `openssl pkey -pubout` da chave):

```bash
# guardar o atual, para rollback
sudo cp /etc/caddy/certs/zonarural.crt ~/zonarural.crt.anterior
sudo cp /etc/caddy/certs/zonarural.key ~/zonarural.key.anterior

# instalar o novo (fullchain = folha + intermediário, nessa ordem)
sudo install -o caddy -g caddy -m 644 ~/fullchain.crt /etc/caddy/certs/zonarural.crt
sudo install -o caddy -g caddy -m 600 ~/<nova>.key /etc/caddy/certs/zonarural.key
sudo systemctl reload caddy
systemctl is-active caddy
```

`reload` recarrega sem derrubar conexões. Se ficar `failed`, copie os
`.anterior` de volta e recarregue.

**Não logar em arquivo.** O usuário `caddy` não consegue escrever em
`/var/log/caddy` mesmo com `chown` aplicado, e o serviço entra em loop de
falha. Os logs ficam no journal: `sudo journalctl -u caddy -f`.

### 4.2 `pve-apps` — Docker (172.16.172.11)

Docker CE do repositório oficial. O usuário `brito` está no grupo `docker` e
autenticado no `ghcr.io`.

`/etc/docker/daemon.json` já define rotação de log (10 MB, 3 arquivos) e
`live-restore`. Sem isso, um container falante enche o disco e a escrita
compete por I/O com o banco no RAID-6.

Estrutura de diretórios:

```
/opt/stacks/
├── portal-agronomia/
│   ├── docker-compose.yml     ← versionado no repositório
│   ├── .env                   ← só no servidor, chmod 600
│   └── media/                 ← uploads, dono UID 1000
└── campolog/                  ← a criar, mesmo formato
```

```bash
sudo mkdir -p /opt/stacks/campolog/media
sudo chown -R brito:brito /opt/stacks/campolog
sudo chown -R 1000:1000 /opt/stacks/campolog/media
```

O UID 1000 precisa casar com o usuário não-root de dentro do container, senão
upload falha com permissão negada.

**O UFW já libera as portas 8000–8099 vindas apenas de 172.16.172.10**, então a
8002 não exige mudança de firewall.

### 4.3 `pve-db` — PostgreSQL 16 (172.16.172.12)

Instalado do repositório PGDG. Cluster em **UTF8 / pt_BR.UTF-8**.
`listen_addresses = 'localhost,172.16.172.12'`, `shared_buffers = 12GB`,
`max_connections = 100`.

Provisionar o CampoLog (gerar a senha antes com `openssl rand -base64 24` e
guardá-la no gerenciador):

```sql
CREATE USER campolog WITH ENCRYPTED PASSWORD 'senha-gerada';
CREATE DATABASE campolog WITH OWNER campolog ENCODING 'UTF8';
```

```sql
\c campolog
```

```sql
REVOKE ALL ON SCHEMA public FROM PUBLIC;
```

Depois: `sudo rm -f /var/lib/postgresql/.psql_history` (a senha fica em texto
claro ali).

Conferir que a linha do `campolog` existe no
`/etc/postgresql/16/main/pg_hba.conf` e, se não existir, acrescentá-la ao fim
do arquivo seguida de `sudo systemctl reload postgresql@16-main`.

Validar a partir da `pve-apps` antes de seguir:

```bash
psql -h 172.16.172.12 -U campolog -d campolog -c "SELECT 1;"
```

Esse teste exercita `listen_addresses`, `pg_hba.conf` e UFW de uma vez. Travar
sem resposta é firewall; recusa rápida citando `pg_hba` é regra de
autenticação.

### 4.4 `pve-cache` — Redis (172.16.172.13)

`bind 127.0.0.1 172.16.172.13`, `requirepass` ativo, `maxmemory 3gb`,
`maxmemory-policy noeviction`.

**O `noeviction` é deliberado.** Se o Redis servir de broker do Celery,
`allkeys-lru` descartaria tarefas silenciosamente. Com `noeviction` a operação
falha de forma visível quando a memória acaba — falha alta é melhor que perda
silenciosa para um mantenedor único.

Os 16 bancos lógicos já existem; a escolha é feita na URL de conexão:

```
REDIS_CACHE_URL=redis://:senha@172.16.172.13:6379/2
REDIS_BROKER_URL=redis://:senha@172.16.172.13:6379/3
```

O Portal não usa Redis — o CampoLog é a primeira aplicação a usá-lo, então
vale validar a conexão a partir da `pve-apps`:

```bash
redis-cli -h 172.16.172.13 -a 'senha' -n 2 PING
```

---

## 5. Anatomia do Compose — o padrão que o Portal fixou

O Portal foi ajustado até chegar neste desenho, validado em execução. O
CampoLog deve seguir o mesmo formato:

```yaml
services:
  web:
    image: ghcr.io/edumbrito/campolog-web:${IMAGE_TAG}
    restart: unless-stopped
    mem_limit: <medido + folga>
    volumes:
      - ./media:/app/media
    env_file: .env

  nginx:
    image: ghcr.io/edumbrito/campolog-nginx:${IMAGE_TAG}
    restart: unless-stopped
    mem_limit: 128m
    ports:
      - "172.16.172.11:8002:80"
    volumes:
      - ./media:/app/media:ro
    depends_on:
      - web
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost/health/"]
      interval: 30s
      timeout: 5s
      retries: 3
```

| Decisão | Por quê |
|---|---|
| Porta publicada como `172.16.172.11:8002:80` | **O Docker escreve direto no iptables e passa por cima do UFW.** Publicar como `8002:80` expõe em todas as interfaces apesar do firewall, e o `ufw status` não dá nenhum indício disso |
| Porta interna 80, não 8000 | Quem conversa com o Caddy é o Nginx do container; o Gunicorn não publica porta. Dentro de container a 80 não é privilegiada |
| `IMAGE_TAG` com SHA ou `vX.Y.Z`, nunca `latest` | É o que torna o rollback trivial: troca a tag pela anterior e sobe. Com `latest` não há para onde voltar |
| `mem_limit` por serviço | Impede que um vazamento numa aplicação derrube as outras da VM |
| `media` nos dois, `:ro` no Nginx | O Nginx lê imagens públicas; o Gunicorn escreve. O `:ro` impede o Nginx de servir documento restrito por engano |
| Healthcheck no **nginx**, não no web | Atravessa Nginx → Gunicorn → banco. Apontado para o Gunicorn, diria "saudável" com o site devolvendo 502 |
| Healthcheck em `localhost` | Dispensa forjar `Host`; basta `localhost` no `ALLOWED_HOSTS`, o que não expõe nada externamente |
| Sem serviço `postgres` nem `redis` | Estão nos LXC dedicados. Benefício concreto: `docker compose down -v` nunca pode apagar o banco de produção |
| Sem volume de `staticfiles` | O `collectstatic` roda **no build da imagem**. Montar volume ali sombrearia o diretório pronto e quebraria o manifesto do `ManifestStaticFilesStorage` |
| `restart: unless-stopped` | Com `always`, um container parado à mão volta sozinho no reboot |

No `nginx.conf` da aplicação: `set_real_ip_from 172.16.172.10;` e
`real_ip_header X-Forwarded-For;`, para o limitador de login enxergar o cliente
e não o proxy.

Confira depois do primeiro acesso: `docker compose logs nginx | tail`. Se
aparecer o gateway da bridge do Docker em vez de `172.16.172.10`, acrescente
**essa faixa específica** — nunca uma faixa ampla, que equivaleria a confiar em
toda a rede do campus para forjar o cabeçalho.

---

## 6. Sequência do primeiro deploy

Conferir **antes** de subir qualquer coisa:

```bash
cd /opt/stacks/campolog
docker compose config | grep -E "image:|8002|media|postgres"
```

O resultado certo tem duas imagens `ghcr.io/...`, `host_ip: 172.16.172.11` com
`published: "8002"`, `media` montado nos dois serviços (com `read_only: true`
no do Nginx) e **nenhum serviço postgres ou redis**.

> Esse `grep` existe por uma razão: no Portal, o arquivo copiado primeiro foi o
> `docker-compose.yml` de **desenvolvimento**, que sobe `postgres:16-alpine`,
> usa volume nomeado e não publica a porta. Teria gravado num banco local
> vazio, fora do backup. Confirme qual é o Compose de produção do repositório
> antes de copiar.

Depois:

```bash
docker compose pull
docker compose run --rm web python manage.py migrate --noinput
# comandos de instalação inicial, se o projeto tiver
docker compose run --rm web python manage.py createsuperuser
docker compose up -d
docker compose ps
```

O `nginx` leva uns 30 segundos para passar de `starting` a `healthy`.

Teste final, de uma máquina na rede do campus:

```bash
curl -I https://campolog.zonarural.ifsertao-pe.edu.br
```

Diagnóstico pelo que vier:

| Resposta | Causa |
|---|---|
| `200` | Funcionou |
| `502` com `connection refused` no journal do Caddy | Container não está de pé ou porta não publicada |
| `502` com `i/o timeout` | UFW da `pve-apps` descartando o pacote |
| Laço de redirecionamento | `X-Forwarded-Proto` não chegou ao Django |
| Erro de CSRF no login | Cookies `Secure` com acesso em HTTP |

Script de deploy já instalado em `/usr/local/bin/deploy`, usado como
`deploy campolog <sha>`. Ele faz `sed` na linha `IMAGE_TAG=` do `.env`, então
**essa linha precisa existir** — se não existir, o `sed` não faz nada,
silenciosamente, e o `pull` traz a tag antiga.

---

## 7. Variáveis de ambiente

O `.env` vive apenas em `/opt/stacks/campolog/.env`, com `chmod 600`, nunca no
Git. O `.env.example` fica versionado.

Valores deste ambiente:

```
DJANGO_SETTINGS_MODULE=config.settings.production
SECRET_KEY=<gerar>
ALLOWED_HOSTS=campolog.zonarural.ifsertao-pe.edu.br,localhost
DB_NAME=campolog
DB_USER=campolog
DB_PASSWORD=<do gerenciador de senhas>
DB_HOST=172.16.172.12
DB_PORT=5432
REDIS_CACHE_URL=redis://:<senha>@172.16.172.13:6379/2
REDIS_BROKER_URL=redis://:<senha>@172.16.172.13:6379/3
IMAGE_TAG=<sha ou vX.Y.Z>
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
```

**Sobre e-mail:** não há SMTP institucional configurado. O backend de console
escreve a mensagem no log do container em vez de enviá-la. Consequência:
recuperação de senha e notificações não chegam. Para redefinir senha de
usuário, use `docker compose run --rm web python manage.py changepassword`.
Se o CampoLog depender de e-mail para algo essencial, isso é um pedido à TI,
não um detalhe de configuração.

**Se precisar validar em HTTP antes do TLS**, as três variáveis de segurança
vão para `False` **juntas**. Só `SECURE_SSL_REDIRECT=False` não basta: com os
cookies marcados `Secure`, o de CSRF não é enviado em HTTP puro e o login falha
com erro de verificação CSRF. Como o certificado já existe e cobre o CampoLog,
provavelmente não será necessário.

---

## 8. Pontos específicos do CampoLog a resolver

O CampoLog é um diário de campo Django/React/**PWA** para as áreas de cultivo,
usado pelo Núcleo de Extensão em Agroecologia. Isso levanta questões que o
Portal não teve:

1. **Service worker exige HTTPS.** Já está resolvido pelo certificado curinga,
   mas o `manifest.json` e o escopo do service worker precisam apontar para o
   domínio definitivo, não para IP.
2. **Uso offline.** Se há sincronização de registros feitos em campo sem rede,
   confirmar como o conflito de escrita é resolvido e se há fila. Isso afeta o
   dimensionamento do Redis e a necessidade de Celery.
3. **Celery.** Se houver worker, ele é um terceiro serviço no Compose, com
   `mem_limit` próprio, usando o database lógico 3 do Redis. O healthcheck do
   Nginx não cobre o worker — vale um healthcheck próprio.
4. **Upload de fotos de campo.** Se o volume for maior que o do Portal, o
   `media/` cresce mais rápido. Há pendência aberta com a TI para um disco
   dedicado em `/srv/media` — hoje `/opt/stacks/` e `/var/lib/docker/` dividem
   o mesmo sistema de arquivos.
5. **Dados pessoais.** Instituição pública sob LGPD. Se o CampoLog registra
   dados de estudantes, confirmar finalidade e retenção antes de publicar.
6. **Imagem base.** Padronizar `python:3.12-slim` e `nginx:1.27`, como o
   Portal. A camada base é compartilhada entre aplicações: cada aplicação que
   reutiliza custa ~280 MB em vez de ~770 MB.

---

## 9. Backup

**Uma rotina só, não duas.** O backup do banco é feito pela rotina centralizada
na `pve-db`, que varre todos os databases. O CampoLog **não** deve manter
`pg_dump` próprio — a pior situação é achar que existe backup em dois lugares e
não haver em nenhum.

O que precisa ser salvo: o database e o volume `media/`. O que não precisa, por
ser reconstruível: imagens Docker (vêm do GHCR), `staticfiles/` (assado na
imagem) e o código (está no GitHub).

**Banco e mídia precisam ser restaurados do mesmo momento.** O banco guarda a
referência ao arquivo, não o arquivo. Restaurar um sem o outro deixa o sistema
num estado ruim e silencioso: as páginas carregam e cada download dá erro.

**Limitação conhecida e aceita:** não há destino externo ao servidor. O PBS
local cobre erro humano e falha lógica, não perda do equipamento. Os discos têm
~15 anos. A solicitação de destino externo está aberta com a TI.

---

## 10. Armadilhas já pagas na implantação do Portal

Lista de coisas que custaram tempo e não se repetem se forem lidas antes.

**LXC sem `nesting=1`.** Serviços cujo unit usa `PrivateUsers=true` falham com
`Failed to set up user namespacing: Permission denied` e `status=217/USER` —
antes de ler qualquer arquivo de configuração. Foi o que aconteceu com o Redis.
Resolve-se no host Proxmox com `pct set <id> -features nesting=1` seguido de
`pct reboot <id>`. Atenção: `pct set` **sobrescreve a linha `features`
inteira**. Containers entregues pela TI podem vir com configurações diferentes
entre si.

**`pct exec <id> -- <comando>`** executa dentro do container a partir do host,
sem SSH. É a rede de segurança quando uma regra de firewall derruba o acesso.

**Locale antes de instalar o PostgreSQL.** Templates de LXC sobem com `LANG=C`,
o `initdb` herda isso e cria o cluster inteiro em `SQL_ASCII` — inclusive o
`template1`, de onde todo banco futuro é copiado. Em português isso significa
acentuação corrompida. Já está corrigido na `pve-db`, mas vale saber se algum
container novo entrar.

**`sudo` vale por comando, não por sessão.** Colar um bloco em que só a
primeira linha tem `sudo` faz as demais falharem com `Permission denied`. E
`sudo echo ... > /etc/arquivo` falha mesmo com sudo, porque quem escreve é o
shell sem privilégio — use `| sudo tee`.

**Aspas simples em valores de texto do `postgresql.conf`.** `listen_addresses`
sem aspas impede o serviço de subir. Números e booleanos vão soltos.

**Dois serviços do PostgreSQL, um deles enganoso.** `postgresql.service` é um
invólucro com `ExecStart=/bin/true`; aparece como `active (exited)` mesmo com o
banco fora do ar. O serviço real é `postgresql@16-main`.

**Comandos `\` do psql sempre sozinhos.** Colar um bloco faz o psql juntar o
`\c banco` com a linha seguinte e interpretar o texto como parâmetros de
conexão. A conexão anterior é mantida e os comandos seguintes rodam no banco
errado, sem erro evidente.

**`caddy validate` confere sintaxe, não o sistema de arquivos.** "Valid
configuration" seguido de `systemctl is-active caddy` retornando `failed` é
situação comum. Sempre confirme com `is-active`. E use `restart`, não `reload`,
quando o serviço estiver em `failed`.

**O `pve-proxy` não resolve os nomes do DNS interno.** Ele usa outro resolvedor,
então `curl https://campolog...` falha nele com "Could not resolve host" mesmo
com tudo certo. Teste de dentro dele com
`curl --resolve campolog.zonarural.ifsertao-pe.edu.br:443:127.0.0.1`, e faça o
teste real de uma máquina da rede do campus.

**Bind do Redis usa espaço; `listen_addresses` do PostgreSQL usa vírgula.**
Trocar um pelo outro impede o serviço de subir. Em ambos, incluir o localhost
evita que scripts e ferramentas que assumem `127.0.0.1` falhem sem motivo
aparente.

---

## 11. Acesso administrativo

Usuário `brito`, autenticação por chave SSH, `PermitRootLogin no` e
`PasswordAuthentication no` em todas as instâncias.

O UFW de cada instância libera a porta 22 para **duas faixas**:
`172.16.172.0/24` (salto entre instâncias) e `10.102.6.0/24` (estação de
administração). Liberar apenas a primeira trancaria o acesso no instante do
`ufw enable`.

Ao mexer em firewall, use a rede de segurança:

```bash
sudo sh -c 'echo "ufw disable" | at now + 10 minutes'
sudo ufw enable
# testar em outra janela; se entrou:  sudo atq  &&  sudo atrm <numero>
```

---

## 12. Checklist do deploy

- [ ] Confirmar que o certificado TLS vigente ainda não venceu (seção 4.1)
- [ ] `CREATE DATABASE` + `CREATE USER` na `pve-db`, com `REVOKE` no schema
- [ ] Linha do `campolog` presente no `pg_hba.conf` + `reload`
- [ ] Conexão ao banco validada a partir da `pve-apps`
- [ ] Conexão ao Redis validada, nos databases 2 e 3
- [ ] `/opt/stacks/campolog/media` criado, dono UID 1000
- [ ] `docker-compose.yml` **de produção** copiado do repositório
- [ ] `.env` montado, `chmod 600`, com `IMAGE_TAG` preenchido
- [ ] `docker compose config` conferido (imagens, porta com host_ip, sem postgres)
- [ ] `migrate` + comandos de inicialização + `createsuperuser`
- [ ] `up -d` e `nginx` em `healthy`
- [ ] Arquivo em `/etc/caddy/sites/campolog.caddy` + `validate` + `reload`
- [ ] `curl -I https://campolog...` devolvendo 200 de uma máquina do campus
- [ ] IP real do cliente conferido no log do Nginx
- [ ] Service worker e manifest do PWA validados no domínio definitivo
- [ ] Rollback testado uma vez (`deploy campolog <sha-anterior>`)
- [ ] Mapa de portas e mapa de bancos Redis atualizados
- [ ] Restauração de backup testada ao menos uma vez
