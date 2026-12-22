# App no servidor (PWA no celular)

Passo a passo para colocar o app web numa VM na nuvem, aberto a quem tiver o
endereço, com HTTPS. É a fase 1 do roadmap do PWA (arquitetura "tudo no
servidor"). O site local (`python run.py web`) não muda: tudo abaixo só vale
quando as variáveis de ambiente do servidor estão definidas.

## O que vai para o servidor

| Peça | Arquivo | Para quê |
|---|---|---|
| Imagem do app | `Dockerfile` | Python 3.12, dependências, kernel C++ compilado; roda como usuário sem privilégios |
| Primeira subida | `docker/entrypoint.sh` | copia `megasena.db`, planilhas e jogos para o volume `/dados` só na primeira vez |
| Orquestração | `docker-compose.yml` | app + Caddy (HTTPS); perfis opcionais `atualizacao` e `backup` |
| HTTPS | `docker/Caddyfile` | certificado Let's Encrypt automático, cabeçalhos de segurança, tempo longo para cálculos |
| Backup | `docker/litestream.yml` | replica o `megasena.db` para um storage S3 (Oracle, R2...) |
| Configuração | `.env.exemplo` → `.env` | domínio, modo público, limites e chaves do backup (o `.env` não vai para o Git) |

## Variáveis do modo servidor

Todas desligadas por padrão. Sem elas o app se comporta como sempre.

| Variável | Valor no servidor | Efeito |
|---|---|---|
| `MEGASENA_PRODUCAO` | `1` | esconde `/api/docs`, `/redoc` e `/api/openapi.json` |
| `MEGASENA_PUBLICO` | `1` | app aberto sem login: `/api/caderno*`, `/api/jogos*`, `POST /api/importar` e `POST /api/backend` respondem 403. Caderno e Salvos ficam no aparelho de cada pessoa |
| `MEGASENA_MAX_SIMULACAO` | `2000000` | maior `n` aceito em `POST /api/simulate` |
| `MEGASENA_PESADAS_SIMULTANEAS` | `1` | fila para simular, combinar, diagnosticar, analisar, inferência, Bayes e por ano; quem espera mais de 60 s recebe 503 com `Retry-After` |
| `MEGASENA_DATA_DIR` | `/dados` (já na imagem) | onde ficam os bancos |

`GET /api/saude` é o health check (não grava nada) e é usado pelo `HEALTHCHECK` da imagem.

## Medições (fase 0, contêiner amd64 de 4 núcleos, só o motor Python)

| Rota | Tempo | RAM do contêiner depois |
|---|---|---|
| validar um jogo | 0,01 s | 45 MB |
| simular 1 milhão | 33,5 s | 87 MB |
| combinar 15 dezenas | 0,2 s | 87 MB |
| analisar | 0,1 s | 91 MB |
| inferência | 8,7 s | 93 MB |
| Bayes (MCMC) | 2,4 s | 109 MB |
| por ano | 2,6 s | 166 MB |

Uma VM com 1 GB de RAM já sobra. O kernel C++ (compilado na imagem) deixa a
simulação bem mais rápida que os 33 s do motor Python.

## O que só você pode fazer

1. **Conta na Oracle Cloud** (plano Always Free) em <https://www.oracle.com/br/cloud/free/>,
   escolhendo **Brazil East (São Paulo)** como região de casa. Ela não muda depois, e é ela que
   dá a chance de a API da Caixa responder ao servidor. O cadastro pede cartão, mas o
   Always Free não cobra.
2. **Criar a VM**: Compute → Instances → Create. Imagem Ubuntu 24.04, forma
   `VM.Standard.A1.Flex` (ARM) com 1 OCPU e 6 GB. Se aparecer "out of host capacity",
   tente de novo mais tarde ou use a `VM.Standard.E2.1.Micro`. Guarde a chave SSH.
3. **Liberar as portas 80 e 443** na Security List da VCN (Ingress, origem `0.0.0.0/0`).
4. **Domínio**: registre um (ex.: no registro.br) e crie um registro **A** apontando para o
   IP público da VM.

## Subir o app na VM

```bash
# na VM (Ubuntu)
sudo apt update && sudo apt install -y docker.io docker-compose-v2 git
sudo usermod -aG docker $USER && newgrp docker
# o firewall interno do Ubuntu da Oracle bloqueia 80/443 por padrão:
sudo iptables -I INPUT 6 -p tcp -m multiport --dports 80,443 -j ACCEPT
sudo netfilter-persistent save

git clone https://github.com/415888/mega-anylises.git && cd mega-anylises
cp .env.exemplo .env && nano .env        # MEGASENA_DOMINIO=seu.dominio
docker compose up -d --build
docker compose ps                         # app "healthy" e caddy "running"
```

Abra `https://seu.dominio` no celular. Os resultados novos chegam sozinhos: quando alguém
abre o site, o servidor consulta a Caixa e, se ela recusar o IP da VM, a reserva
[guto-alves/loterias-api](https://github.com/guto-alves/loterias-api), no máximo uma vez a cada
3 minutos. O que veio da reserva é confirmado com a Caixa assim que ela responder. Para desligar,
use `MEGASENA_ATUALIZAR=0` no `.env`; o botão **Atualizar agora** continua valendo.

Para buscar também sem ninguém abrir o site, a cada 6 h:

```bash
docker compose --profile atualizacao up -d
docker compose logs -f atualizador        # 403 = a Caixa recusou o IP da VM
```

Se as duas fontes falharem, atualize no PC (`python run.py db atualizar`) e copie o banco:
`scp data/megasena.db ubuntu@IP:/tmp/` e
`docker compose cp /tmp/megasena.db app:/dados/megasena.db`.

## Backup

Crie um bucket (Oracle Object Storage, 20 GB no Always Free, ou Cloudflare R2), gere
chaves compatíveis com S3, preencha `LITESTREAM_*` no `.env` e rode
`docker compose --profile backup up -d`.

## Atualizar o app depois de um merge

```bash
cd mega-anylises && git pull && docker compose up -d --build
```

O deploy automático pelo GitHub Actions entra na fase 3, quando a VM existir.

## Testar no PC (Windows com Docker Desktop)

```powershell
copy .env.exemplo .env
docker compose up --build app      # abre em http://localhost:8000
docker compose run --rm app python -m pytest -o addopts="" -q
```
