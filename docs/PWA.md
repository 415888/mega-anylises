# App no celular (PWA) na Cloudflare Pages

O app do celular é um **site estático**: não há servidor rodando (as exceções são o `/mcp`, usado só
por assistentes de IA, ver [MCP.md](MCP.md), e o `/contas/`, ver [BANCO-NUVEM.md](BANCO-NUVEM.md)). As telas, o banco de
concursos e o próprio código Python do projeto vão juntos para a Cloudflare Pages, e o
celular calcula sozinho com o [Pyodide](https://pyodide.org) (Python para WebAssembly).

- Quem recebe o link abre, instala e usa, sem login.
- Caderno e Salvos ficam no navegador de cada pessoa, com backup em CSV e JSON. Uma cópia, com o nome que a pessoa quiser dar, vai
  para o banco do app, com aviso e opção de recusar: ver [BANCO-NUVEM.md](BANCO-NUVEM.md).
- Depois da primeira abertura, funciona **sem internet** (service worker).
- O site antigo (`python run.py web`, em `/`) continua igual. Ele também serve o app novo
  em `http://127.0.0.1:8000/app/`, usando o servidor local em vez do Pyodide.

## Como funciona

```
telas (src/megasena/web/pwa)            motor.js
  Jogar, Buscar, Análise, Caderno,  ──▶   motor.get('/api/...')
  Roleta, Salvos, Desdobrar, Dados        motor.post('/api/...')
                                             │
                     ┌───────────────────────┴───────────────────────┐
           servidor local (run.py web)                  aparelho (Cloudflare Pages)
           fetch('/api/...')                            motor-worker.js: Pyodide roda
                                                        criar_app() e chama a rota pela
                                                        interface ASGI, sem rede
```

As duas pontas usam o **mesmo** `criar_app()` de `src/megasena/web/api.py`, então as regras,
a simulação e os testes estatísticos dão o mesmo resultado no PC e no celular. Para forçar
o motor do aparelho num PC, abra o endereço com `?motor=aparelho`.

O worker roda o app em modo público (`ConfigServidor(publico=True)`): as rotas de Caderno
e Salvos do servidor ficam fechadas, porque esses dados ficam no aparelho, e a simulação
vai até 500.000 jogos.

### Tamanho e tempo

| O quê | Tamanho |
|---|---|
| Telas, fontes, ícones | ~0,3 MB |
| Código Python (`motor/megasena.zip`) | ~0,14 MB |
| Banco de concursos + histórico | ~1,5 MB |
| Kernel C++ em WebAssembly (`motor/megasena_kernel.wasm`) | ~0,34 MB |
| Pyodide 314.0.8 + NumPy, FastAPI, Pydantic, SciPy | ~31 MB |
| R (webR 0.6.1, pasta `r/`), só se a pessoa tocar "Conferir com o R" | ~23 MB |

Medido no Chromium de um PC (4 núcleos): o motor fica pronto em ~5 s na primeira vez,
simular 100.000 jogos leva ~11 s, o teste contra o acaso com 300 históricos ~17 s e o
Bayes ~5 s. Num celular espere de 2 a 4 vezes mais. O SciPy carrega por trás: só as
análises esperam por ele.

### Motor C++ em WebAssembly

O kernel C++ do PC (`native/cpp/megasena_kernel.cpp`) também roda no celular, compilado
para WebAssembly (WASI). Ele faz a enumeração e o Monte Carlo; o resto continua no
Python. O protocolo é o mesmo do binário nativo (JSON em stdin e stdout): o worker
carrega `motor/megasena_kernel.wasm`, responde a um `ping` e expõe `rodarKernelCpp`,
que o Python chama pelo módulo `js` (`backends/wasm_backend.py`). Se o .wasm não
carregar, o app segue em Python, sem erro.

Medido no Chromium (perfil Pixel 7, 4 núcleos):

| Cálculo | Python (Pyodide) | C++ (WebAssembly) |
|---|---|---|
| Simular 500.000 jogos | ~34 s | ~0,15 s |
| Combinar 14 dezenas (3.003 jogos) | ~0,26 s | ~0,02 s |

A Julia ainda não tem versão estável para o navegador: no celular aparece como "só no PC".

### R sob demanda (webR)

Na aba Análise, o botão **Conferir com o R** roda o mesmo `native/r/stats_tests.R` do PC
dentro do navegador, com o [webR](https://docs.r-wasm.org/webr/) 0.6.1 (R 4.6), e mostra o
resultado ao lado do Python (SciPy): qui-quadrado, Shapiro-Wilk, Kolmogorov-Smirnov,
Anderson-Darling (pacote `nortest`), entropia, Gini e binomial por dezena com correção de
Holm. Nada do R é baixado na instalação; na primeira vez que a pessoa toca o botão vêm
uns 23 MB (o `R.wasm` tem 18,6 MB), que ficam no cache `ms-r-0.6.1` e depois funcionam
sem internet. Medido no Chromium (perfil Pixel 7): ~4 s na primeira vez, ~0,1 s depois.

- O `pwa construir` baixa o webR do GitHub (release v0.6.1) e os pacotes `jsonlite` e
  `nortest` do repositório oficial do webR, todos conferidos pelo sha256, e copia só o
  que os testes usam (sem fontes, mapas, ajuda nem documentação). `--sem-r` deixa o R de fora.
- O script lê o pedido de stdin e chama `quit()`; no navegador, `r-aparelho.js` troca
  `file("stdin")` por um arquivo em memória e `quit` por nada, sem mudar o script.
- O webR chama JavaScript por `eval`, então só `/r/webr/webr-worker.js` recebe uma política
  de segurança com `'unsafe-eval'` (no `_headers`). A página continua sem ela.
- O KS pode diferir um pouco: o R estima o desvio padrão com n−1 e o SciPy com n.

**Quem mexe no kernel C++ recompila o .wasm** e faz commit de `native/wasm/`:

```bash
python run.py pwa wasm                    # baixa o wasi-sdk 27 na primeira vez (~120 MB)
python run.py pwa wasm --wasi-sdk PASTA   # ou use um wasi-sdk já instalado
```

O `pwa construir` recusa um .wasm velho (o sha256 da fonte fica em
`native/wasm/megasena_kernel.json`), e `tests/test_parity.py` confere o .wasm contra a
referência Python pelo pacote `wasmtime` (`pip install wasmtime`).

## Montar o site

```bash
python run.py pwa construir          # gera dist-pwa/
python -m http.server -d dist-pwa 8080   # testar: http://localhost:8080
```

O comando só usa a biblioteca padrão do Python. Ele:

1. copia as telas de `src/megasena/web/pwa/`;
2. empacota `src/megasena` (sem a GUI e o site antigo) em `motor/megasena.zip`;
3. copia `data/megasena.db` e gera `historico_oficial.json` a partir dele. **Os seus
   jogos salvos (`jogos_megasena.json`) e o caderno (`caderno.db`) não vão para o site**;
4. baixa o núcleo do Pyodide do npm e os pacotes do CDN jsDelivr, confere cada um pelo
   sha256 do `pyodide-lock.json` e guarda em `~/.cache/megasena-pwa/` para a próxima vez;
5. escreve `motor/versao.json`, a versão no `sw.js` e o `_headers` da Cloudflare
   (cache longo no Pyodide, `no-cache` no `sw.js` e no `index.html`, CSP sem nada de fora).

## Publicar na Cloudflare Pages (uma vez)

Feito pelo painel, sem chave nem token no repositório:

1. Crie uma conta grátis em <https://dash.cloudflare.com/sign-up> (não pede cartão).
2. No painel: **Workers & Pages → Create → Pages → Connect to Git**. Autorize o GitHub e
   escolha o repositório `mega-anylises`.
3. Configure o build:
   - **Production branch**: `main`
   - **Framework preset**: None
   - **Build command**: `python run.py pwa construir`
   - **Build output directory**: `dist-pwa`
4. **Save and Deploy**. O endereço fica `https://<nome-do-projeto>.pages.dev`.

Cada push na `main` publica de novo sozinho. Pull requests ganham um endereço de prévia.

### Se o projeto foi criado como Worker (Workers Builds)

O painel novo da Cloudflare às vezes cria um **Worker** em vez de um projeto Pages. Funciona
igual, com o `wrangler.jsonc` da raiz do repositório (pasta `dist-pwa`, nome
`mega-anylises-app`). Em **Settings → Builds** do Worker:

- **Git repository**: `415888/mega-anylises` (não uma cópia criada pelo assistente da Cloudflare)
- **Build command**: `python run.py pwa construir`
- **Deploy command**: `npx wrangler deploy`
- **Root directory**: `/`

O endereço fica `https://mega-anylises-app.<sua-conta>.workers.dev`. Sem o build, o
`wrangler deploy` para com "Could not detect a directory containing static files".
Um domínio próprio é opcional (**Custom domains** no projeto).

### Trocar o endereço

O `<sua-conta>` do endereço é o subdomínio da conta: **Workers & Pages → Change**, ao lado de **Your
subdomain**. A troca vale para todos os Workers da conta. A Cloudflare não documenta o que acontece com o
endereço antigo; conte que ele para de funcionar.

1. **Antes da troca**, em cada aparelho com jogos: **Salvos → Backup (JSON)**. O arquivo leva os Salvos e o
   Caderno. Os dados ficam presos ao endereço, e o app no endereço novo abre vazio.
2. Troque o subdomínio e confira se o endereço novo abre.
3. Troque o endereço no código (`config.py`, `pwa_construir.py`, `pwa/util.js` e `docs/MCP.md`) e faça o merge.
   No PC, atualize o código antes de usar a aba Administrador, que manda o `CODIGO_ADMIN` para esse endereço.
4. Em cada aparelho: abra o endereço novo, instale o app de novo e use **Salvos → Restaurar backup** uma vez
   só (restaurar de novo repete os jogos do Caderno).
5. No painel, aceite os aparelhos, que chegam com código novo, e depois recuse os antigos, para os jogos não
   contarem em dobro. Recusar apaga do banco os jogos do aparelho antigo, com a hora em que chegaram: ele sai
   da competição dos concursos passados.

O banco, o `CODIGO_ADMIN` e o autenticador continuam os mesmos. Links de bolão já enviados e conectores MCP
usam o endereço antigo: mande e conecte de novo.

### Instalar no celular

- **Android (Chrome)**: abrir o link → menu ⋮ → **Instalar app**.
- **iPhone (Safari)**: abrir o link → Compartilhar → **Adicionar à Tela de Início**.
- Loja de apps (opcional): o [PWABuilder](https://www.pwabuilder.com) lê o endereço
  `.pages.dev` e gera o pacote para a Play Store.

## Sorteios novos

**O app busca sozinho.** Ao abrir, a cada 5 minutos com ele na tela, ao voltar para o app e no botão **Atualizar agora** (Caderno e
Dados), o celular consulta a API da Caixa e, se ela falhar, a reserva
[guto-alves/loterias-api](https://github.com/guto-alves/loterias-api). O resultado é validado,
guardado no aparelho (vale sem internet) e gravado no banco do motor. Se a Caixa já publicou as
dezenas mas não os prêmios, o Caderno mostra "prêmio ainda não divulgado" e busca de novo depois.
A CSP (`pwa_construir.py`) só libera essas duas conexões externas.

**O banco publicado** continua valendo a pena atualizar de vez em quando, para quem instala o app
começar com tudo. A API da Caixa só responde a acessos do Brasil, e o build da Cloudflare roda
fora dele. Então o banco é atualizado no PC e vai pelo Git:

```bash
python run.py db atualizar
git add data/megasena.db && git commit -m "Sorteios até o concurso N" && git push
```

O push publica o site com o banco novo. Quem já tem o app recebe a versão nova na próxima
vez que abrir com internet.

## Arquivos

| Arquivo | Papel |
|---|---|
| `src/megasena/web/pwa/index.html`, `app.css`, `app.js` | casca, barra de baixo e folha "Mais" |
| `src/megasena/web/pwa/telas/*.js` | uma tela por arquivo |
| `src/megasena/web/pwa/resultados.js`, `atualizacao.js` | buscam, validam e guardam os resultados novos |
| `src/megasena/web/pwa/bolao-calculo.js` | formato do link e contas do bolão, iguais às de `db/caderno.py` |
| `src/megasena/web/pwa/motor.js` | escolhe servidor ou aparelho; as telas só falam com ele |
| `src/megasena/web/pwa/motor-worker.js` | Pyodide + ponte ASGI para o `criar_app()` |
| `src/megasena/web/pwa/kernel-wasi.js` | executa o kernel C++ em WebAssembly, no celular e no `/mcp` |
| `src/megasena/web/pwa/perfil.js` | perfil do jogo (faixas, primos, inéditas) e a pergunta antes de salvar um fora do comum |
| `src/megasena/web/pwa/link-cartela.js` | link que abre a cartela marcada (`#/jogar?d=…`) |
| `src/megasena/web/pwa/local.js` | Caderno, Salvos e backups no aparelho |
| `src/megasena/web/pwa/sw.js` | cache para abrir sem internet e notificação do resultado |
| `src/megasena/web/pwa/acertos.js` | pop-up animado dos acertos, usado também pelo site do PC |
| `src/megasena/web/pwa/avisos.js` | quando abrir o pop-up e ligar a notificação |
| `src/megasena/pwa_construir.py` | `run.py pwa construir` |
