# Mega-Sena — análise combinatória e estatística aplicada

Projeto poliglota (Python + C++ + Julia + R) com **um único ponto de entrada**.

> **Aviso.** Material educacional. A Mega-Sena tem sorteios independentes: nenhuma
> análise do passado altera a probabilidade de um sorteio futuro. A chance de sena
> é 1 em 50.063.860 por bilhete, qualquer que seja a estratégia de escolha.

---

## Rodar

```bash
pip install -r requirements.txt
python run.py
```

Abre o **front-end web** em `http://127.0.0.1:8000`. No VSCode: abra a pasta e
pressione **F5** → `▶ Run — Front-end web`.

O `run.py` insere `src/` no `sys.path`, então não é preciso configurar `PYTHONPATH`
nem instalar o pacote.

### Windows + PyCharm

1. Instale o [Python 3.10+](https://www.python.org/downloads/) marcando *Add python.exe to PATH*.
2. Na pasta do projeto, no PowerShell:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\instalar_windows.ps1
   ```
   Cria o `.venv`, instala as dependências, monta o banco SQL e roda o `doctor`.
3. No PyCharm: *File > Open* na pasta, depois *Settings > Project > Python Interpreter >
   Add Interpreter > Add Local Interpreter > Select existing* e aponte para
   `.venv\Scripts\python.exe`.
4. As configurações de execução já vêm prontas no seletor ao lado do botão ▶:
   **1 - App web (8 abas)**, **2 - Atualizar sorteios (Caixa)**, **3 - Importar planilhas**,
   **4 - Status do banco**, **5 - Doctor**, **6 - Simular 1 milhão de jogos** e
   **7 - Benchmark dos motores**.

Os motores além do Python são opcionais. O app escolhe o mais rápido disponível:

| Motor | Como ativar no Windows |
|---|---|
| C++ | instale o [MSYS2](https://www.msys2.org/) e, no terminal *UCRT64*, `pacman -S mingw-w64-ucrt-x86_64-gcc`. O `run.py build` acha `C:\msys64\ucrt64\bin\g++.exe` sozinho |
| Julia | instale o [Julia](https://julialang.org/downloads/), abra o `julia` e digite `]add JSON` |
| R | instale o [R](https://cran.r-project.org/bin/windows/base/) e rode `Rscript -e "install.packages(c('jsonlite','nortest'), repos='https://cloud.r-project.org')"` |

Depois rode **5 - Doctor** para conferir.

### O front-end

Oito abas, todas ligadas ao mesmo motor:

| Aba | O que faz |
|---|---|
| **Jogar** | matriz 6×10 clicável, pesquisa de concurso pelo número com as dezenas plotadas na cartela, validação de um jogo com o motivo exato da reprovação, probabilidades exatas e alerta de jogo já sorteado (a sequência pisca na cartela e mostra concurso, data e ano; numa quadra já sorteada só uma das duas dezenas que faltam pode entrar, com a frequência delas no mês e no ano). O **perfil do jogo** mostra quantas faixas de dez, primos e inéditas da Virada ele tem e em quantos sorteios isso acontece; **Sortear 6** só tira jogos que passam nas regras marcadas e no perfil comum (3 a 5 faixas, até 3 primos, até 2 inéditas: 90 em cada 100 sorteios), e salvar um jogo fora dele pede confirmação. O perfil não muda a chance de ganhar |
| **Buscar** | enumeração de combinações, Monte Carlo e diagnóstico de conjunto travado; com a caixa **Regra bônus**, só vale jogo com exatamente uma dezena inédita da Mega da Virada; **Só jogos do perfil comum**, já marcada, fica com os de 3 a 5 faixas, até 3 primos e até 2 inéditas (na linha de comando, `--perfil-comum`) |
| **Desdobrar** | de 7 a 20 dezenas para todas as apostas de 6 que elas formam: quantas são, o custo (pelo preço em `preco_aposta`), a chance de sena e a lista, com botão de salvar em cada uma. Custo e chance crescem na mesma proporção |
| **Análise** | dezenas que nunca saíram na Mega da Virada, testes de hipótese, gráfico de frequências, extremos (com **Plotar** em cada lista, para vê-los juntos na cartela) e padrões |
| **Roleta** | Roleta Qmaternion: os cartões X1..X6 como polígonos sobrepostos na ordem que você escolher, girando como roleta (a soma dos pesos sob o ponteiro é a dezena), adivinhador do número pensado, sorteio de jogo e Monte Carlo que mostra quando a roleta é honesta |
| **Salvos** | seus jogos gravados; clique numa linha para recarregá-la na matriz, ou marque vários para excluir de uma vez |
| **Caderno** | os jogos que você realmente fez e pagou, por mês e ano, concurso comum ou Mega da Virada; confere cada jogo com o resultado, mostra gasto, prêmios e saldo por mês e ano, e compara as quadras/quinas/senas com o que o acaso previa |
| **Dados & motores** | importação da planilha e estado de cada linguagem |

O seletor de motor no topo troca entre Python, C++ e Julia em tempo real —
útil para ver na prática a diferença de desempenho no mesmo problema.

### Subcomandos

```bash
python run.py                     # front-end web (padrão)
python run.py gui                 # interface Tkinter (desktop)
python run.py importar            # lê data/planilhas/*.xlsx -> histórico JSON
python run.py doctor              # o que está instalado da toolchain
python run.py build               # compila o kernel C++
python run.py validate 4 15 26 33 37 54
python run.py combine 4 7 8 9 15 19 26 28 33 37 44 48 54 56 60 --impares 2 --top 15
python run.py diagnose 1 3 5 11 17 21 25 31 35 41
python run.py simulate -n 1000000 --top 10
python run.py analyze --arquivo data/historico_oficial.json --graficos
python run.py benchmark           # compara os backends no mesmo problema
python run.py probs               # tabela de probabilidades exatas
python run.py roleta --jogo       # Roleta Qmaternion: gira os cartões e sorteia um jogo
```

Opções globais: `--backend {auto,python,cpp,julia}` e `--dados CAMINHO`.
Para o web: `--porta`, `--host`, `--sem-navegador`.

A API fica documentada em `http://127.0.0.1:8000/api/docs`.

---

## App no celular (PWA)

Uma versão nova, feita para o celular, com as telas do design v1 (Jogar, Buscar, Análise,
Caderno, Roleta de 6 a 12 lados, Salvos, Desdobrar e Dados). O site antigo continua igual.

- **No PC**: `python run.py web` e abra `http://127.0.0.1:8000/app/`.
- **Na internet, sem custo**: `python run.py pwa construir` monta um site estático em
  `dist-pwa/` para a Cloudflare Pages. O celular roda o mesmo código Python com o Pyodide,
  funciona sem internet depois da primeira vez, e Caderno e Salvos ficam no aparelho.
  Uma cópia, com o nome que a pessoa quiser dar, vai para o banco do app, que só o administrador vê ([docs/BANCO-NUVEM.md](docs/BANCO-NUVEM.md)).

Passo a passo em [docs/PWA.md](docs/PWA.md). Para escolher os números por voz no Claude, ChatGPT ou Gemini,
veja [docs/MCP.md](docs/MCP.md). Para rodar a API num servidor próprio
(Docker, HTTPS), veja [docs/SERVIDOR.md](docs/SERVIDOR.md).

---

## Banco SQL dos sorteios

Todos os concursos oficiais ficam num SQLite versionado em `data/megasena.db`
(schema em `src/megasena/db/schema.sql`). Abre em qualquer cliente SQL: DB Browser
for SQLite, DBeaver, a extensão SQLite do VSCode ou `sqlite3 data/megasena.db`.

```bash
python run.py db importar     # todas as planilhas de data/planilhas/ -> banco
python run.py db importar "C:/Downloads/Mega-Sena.xlsx" outra.csv   # arquivos avulsos
python run.py db atualizar    # baixa da API da Caixa tudo que falta até o último concurso
python run.py db atualizar --conferir   # também confere os concursos da planilha com a Caixa
python run.py db status       # contagem por ano, lacunas e divergências
python run.py db sql "SELECT * FROM v_frequencia ORDER BY vezes DESC LIMIT 10"
```

**Planilhas aceitas:** `.xlsx`, `.xlsm` e `.csv` (separador `;` ou `,`). O leitor procura
a coluna `Concurso` em qualquer aba e acha a data e as seis dezenas pelo cabeçalho,
então funciona tanto com as planilhas de acompanhamento (`Datas do Sorteio`, `JAN`…)
quanto com o arquivo oficial baixado do site da Caixa (`Data do Sorteio`, `Bola1`…`Bola6`).
Planilhas com um bloco por ano lado a lado na mesma linha (como a `SQL-MEGASENA.xlsx`)
são lidas bloco a bloco. Datas podem vir como data do Excel, número serial, `DD/MM/AAAA` ou `AAAA-MM-DD`. Linhas
de análise, totais e quadros de resumo são ignorados. Arquivos `.xls` antigos precisam
ser salvos de novo como `.xlsx`. O botão **Importar planilha** da aba *Dados & motores*
faz o mesmo que `db importar`.

| Tabela / visão | Conteúdo |
|---|---|
| `concurso` | um concurso por linha: data, dezenas `d1..d6` em ordem crescente, ordem do sorteio, valores e fonte |
| `rateio` | ganhadores e prêmio por faixa (sena, quina, quadra), vindos da Caixa |
| `divergencia` | concursos em que a planilha e a Caixa discordam |
| `v_dezena` | uma linha por dezena sorteada (formato longo) |
| `v_frequencia` | frequência, taxa e atraso de cada dezena |
| `v_ano` | sorteios por ano e quantos já foram conferidos com a Caixa |
| `v_lacuna` | concursos que faltam na sequência |
| `preco_aposta` | preço da aposta simples a partir de cada concurso (R$ 4,50 / 5,00 / 6,00) |
| `v_premiacao` | por concurso: arrecadação, apostas equivalentes (arrecadação ÷ preço), ganhadores da sena, ganhadores esperados pelo acaso e chance de sair ao menos um |
| `v_padrao_concurso` | padrão (ímpares sem primo, pares sem primo, primos) de cada concurso |
| `v_padrao_ano` | as 28 combinações em cada ano: sorteios, % real, % acaso, esperado e posição no ano |
| `v_padrao_historico` | as 28 combinações no histórico inteiro e se passam de 1% (critério da regra 9) |
| `v_quadrante12` | moldura (externa, intermediária, miolo) e quadrante (E1 a M4) de cada dezena |
| `v_moldura_concurso` | padrão externa-intermediária-miolo e quadrantes ocupados de cada concurso |
| `v_moldura_ano` | as 3 molduras em cada ano: saiu, esperado e desvio |
| `v_quadrante_ano` | os 12 quadrantes em cada ano: saiu, esperado e desvio |

A Caixa é a fonte oficial: quando ela e a planilha têm o mesmo concurso, vale a
Caixa e a diferença fica em `divergencia`. Depois de `importar` ou `atualizar`, o
`historico_oficial.json` é regerado a partir do banco, então a aba **Análise** e o
`analyze` passam a usar todos os concursos.

> A API da Caixa costuma recusar acessos de fora do Brasil (servidores em nuvem e CI
> recebem HTTP 403). Rode `db atualizar` no seu computador.

---

## Caderno dos jogos feitos

A aba **Caderno** é o bloco de notas das apostas pagas. Cada jogo leva ano, mês,
tipo (comum ou Mega da Virada), o número do concurso (opcional), as dezenas
(6 a 20), o valor pago, o prêmio recebido e uma anotação livre.

- **Onde fica.** Em `data/caderno.db`, um SQLite separado do `megasena.db` e fora do
  Git (`MEGASENA_CADERNO` troca o caminho). O banco de concursos só é lido: atualizar
  a Caixa, reimportar a planilha ou baixar uma versão nova do projeto não apaga o
  caderno. Faça backup pelo botão **Exportar CSV**.
- **Conferência.** Com o número do concurso, o caderno cruza as dezenas com o
  resultado. Uma aposta de n dezenas com k acertos cobre C(n,6) apostas simples, das
  quais C(k,6) são senas, C(k,5)·(n−k) quinas e C(k,4)·C(n−k,2) quadras. Sem o
  concurso no banco ainda, o jogo fica "aguardando resultado".
- **Valores.** Em branco, o valor pago sai do preço da aposta na época
  (`preco_aposta`) × C(n,6) e o prêmio sai do rateio oficial do concurso.
- **Contra o acaso.** O resumo compara as faixas que você acertou com as esperadas
  para o mesmo número de apostas simples (p_quadra = 1/2.332, p_quina = 1/154.518,
  p_sena = 1/50.063.860).
- **Histórico em lote.** Importe um CSV (`;` ou `,`) com as colunas
  `ano;mes;tipo;concurso;dezenas;valor_pago;premio;observacao`. Só `ano`, `mes` e
  `dezenas` são obrigatórias; se uma linha tiver erro, nada é importado.

---

## Roleta Qmaternion

Os seis cartões do estudo Qmaternion (Q = 32·X1 + 1·X2 + 16·X3 + 2·X4 + 8·X5 + 4·X6)
viram camadas de uma roleta: polígonos concêntricos, na ordem escolhida, com o peso do
cartão em algumas faces e furos nas outras. Inspirada na máquina "Hekságonos" do Museu
da Matemática Prandiano. O ponteiro lê uma face de cada camada e a soma vai de 0 a 63.

| Configuração | Resultado |
|---|---|
| peso em **metade** das faces + **girar de novo** em 0 e 61–63 | honesta: cada dezena tem chance exata de 1/60 |
| peso em metade das faces + **trocar** (0→1, 61→2, 62→3, 63→4) | nenhum giro perdido, mas 1, 2, 3 e 4 saem com 2/64, o dobro das outras |
| peso em **uma** face só (como as placas do vídeo) | muito viciada: dezenas com poucos bits dominam |

A roleta lê o **BIN** sob o ponteiro (bits na ordem X1..X6: 1 = `010000`, 2 = `000100`,
23 = `011101`) e busca a dezena na tabela `qmaternion_bin` do banco, que guarda os valores de
0 a 63, marca os fantasmas (0, 61, 62, 63) e para onde cada um vai na regra de troca. As
visões `v_qmaternion_cartao` (os seis cartões) e `v_dezena_bin` (cada dezena sorteada com o
seu BIN) saem da mesma tabela:

```bash
python run.py roleta --tabela
python run.py db sql "SELECT bin, COUNT(*) FROM v_dezena_bin GROUP BY bin ORDER BY 2 DESC LIMIT 5"
```

A chance exata de cada configuração vem de `megasena.roleta.distribuicao` e da rota
`GET /api/roleta?lados=6&faces=metade&fora=girar`; a aba compara com um Monte Carlo.

```bash
python run.py roleta --giros 5                 # cinco giros, com a soma de cada um
python run.py roleta --jogo --fora trocar      # sorteia um jogo usando a regra de troca
python run.py roleta --faces uma --giros 0     # só a chance exata: mostra o vício
```

A roleta oficial é a página **`/roleta`** (http://127.0.0.1:8000/roleta), com a mesa de feltro
verde; a aba **Roleta** mostra a mesma página e o botão "Levar o jogo para a aba Jogar" manda
o jogo aprovado para a cartela.

Depois de gerar as 6 dezenas, a aba aplica as **mesmas regras da aba Jogar** (pétreas e a
opcional escolhida) pela rota `POST /api/roleta/validar`. Se o jogo for reprovado, ela marca
em vermelho as dezenas que interferem: as que, trocadas por outra, tiram o jogo da regra que
o reprovou. Os botões "Girar de novo as marcadas" e "Repetir até aprovar" giram a roleta só
para essas dezenas (até 10 rodadas por clique). As regras filtram quais jogos você aceita, mas não mudam a chance de
acerto: cada combinação continua com 1 em 50.063.860.

```bash
python run.py roleta --jogo --regras --seed 9  # mostra cada rodada e as dezenas trocadas
```

---

## Inferência estatística (Monte Carlo)

Roadmap em etapas para testar o histórico contra o acaso e validar estratégias:
[docs/ROADMAP-INFERENCIA.md](docs/ROADMAP-INFERENCIA.md). Etapas 1 (dados e hipóteses), 2 (testes), 3 (Monte Carlo), 4 (estratégias), 5 (Qmaternion) e 6 (simulador e painel "Contra o acaso" na aba Análise, via `GET /api/inferencia`):

```bash
python run.py inferencia dados        # o banco está pronto para os testes?
python run.py inferencia perfil       # o perfil comum contra os sorteios novos, a cada 100 concursos
python run.py inferencia hipoteses    # H0 de cada teste e o que o acaso prevê
python run.py inferencia testes       # etapa 2: 8 testes de aleatoriedade com Holm
python run.py inferencia montecarlo   # etapa 3: p-valores por simulação, IC por dezena, bootstrap
python run.py inferencia estrategias  # etapa 4: estratégias contra carteiras aleatórias
python run.py inferencia qmaternion   # etapa 5: cartões X1..X6 do Qmaternion contra o acaso
python run.py inferencia markov       # etapa 8: fórmula média de Markov, do concurso n ao n+1
python run.py simulate --ano 2025     # Monte Carlo com o peso das frequências de 2025 (não supera o acaso)
Rscript native/r/inferencia/01_dados.R data/megasena.db
Rscript native/r/inferencia/02_testes.R data/megasena.db
Rscript native/r/inferencia/03_montecarlo.R data/megasena.db
Rscript native/r/inferencia/04_estrategias.R data/megasena.db
Rscript native/r/inferencia/05_qmaternion.R data/megasena.db
```

## Arquitetura

```
run.py                    entrada única (GUI ou CLI)
src/megasena/
├── config.py             caminhos e variáveis de ambiente
├── cli.py                subcomandos
├── engine.py             casos de uso (combinar, simular, diagnosticar, salvar)
├── analysis.py           estatística descritiva e inferencial
├── reporting.py          relatório em texto, painel de gráficos, exportação
├── core/                 ← domínio puro, sem UI e sem numpy
│   ├── constants.py      universo, primos, padrões válidos, pesos regionais
│   ├── historical.py     séries históricas (Virada, 12 meses, FREQ 2025)
│   ├── geometry.py       matriz 6x10: coordenada, região, quadrante
│   ├── rules.py          RuleSet + validar()  ← especificação executável
│   ├── scoring.py        score heurístico
│   ├── reasons.py        códigos de reprovação (contrato entre linguagens)
│   ├── models.py         Jogo, JogoPontuado, Validacao, ResultadoBusca
│   ├── importers.py      leitura das planilhas .xlsx de acompanhamento
│   └── repository.py     persistência única do jogos_megasena.json
├── web/                  ← front-end
│   ├── api.py            rotas FastAPI sobre o engine
│   └── static/           index.html, app.css, app.js (sem build, sem framework)
├── backends/             ← estratégias de cálculo intercambiáveis
│   ├── base.py           contrato
│   ├── python_backend.py referência (sempre disponível)
│   ├── cpp_backend.py    compila e conversa com o kernel C++
│   ├── julia_backend.py  conversa com o kernel Julia
│   ├── r_backend.py      testes de hipótese em R
│   └── process.py        ponte JSON via stdin/stdout
└── ui/tk_app.py          GUI Tkinter (hub)

native/
├── cpp/megasena_kernel.cpp   enumeração + Monte Carlo (C++17, sem dependências)
├── julia/kernel.jl           Monte Carlo + estimativa intervalar
└── r/stats_tests.R           qui-quadrado, Shapiro, KS, Anderson, binomial+Holm

tests/                    pytest, incluindo paridade entre linguagens
```

### Por que cada linguagem

| Linguagem | Papel | Motivo |
|---|---|---|
| **Python** | núcleo, GUI, orquestração, referência | expressividade; é a especificação executável das regras |
| **C++** | enumeração combinatória e Monte Carlo | laço quente puro — ~300x mais rápido que o Python |
| **Julia** | Monte Carlo + estimativa intervalar | código numérico legível e rápido; devolve IC de Wilson 95% |
| **R** | testes de hipótese | implementações canônicas de `chisq.test`, `shapiro.test`, `binom.test` + Holm |

**Nenhuma delas é obrigatória.** O backend Python está sempre disponível; os
demais são detectados em tempo de execução e, se faltarem, o app segue
funcionando. `python run.py doctor` mostra o estado de cada um.

### Como a duplicação de lógica é controlada

O risco real de um projeto poliglota é a mesma regra divergir entre linguagens.
Três mecanismos evitam isso:

1. **Só o algoritmo é reimplementado, nunca os dados.** `RuleSet.to_dict()`
   serializa todos os conjuntos, limiares, pesos e tabelas geométricas; C++ e
   Julia recebem esse JSON e apenas executam o laço. Mudar um limiar em
   `core/rules.py` muda os três backends de uma vez.
2. **Códigos de motivo em vez de strings.** `core/reasons.py` define o contrato;
   os kernels devolvem um inteiro e a mensagem em português é montada em Python.
3. **Testes de paridade** (`tests/test_parity.py`) comparam contagens, Top-K,
   scores e motivos de cada backend nativo contra o Python. Divergência quebra a
   suíte. Backends ausentes são pulados, não falham.

Detalhe de precisão: as somas do score associam em ordem diferente em cada
linguagem, produzindo ruído de ~1e-15. Por isso a chave de ordenação é
`(score arredondado em 9 casas, dezenas)` — o desempate lexicográfico garante
Top-K idêntico nos três.

---

## Toolchain opcional

| | Instalação | Verificar |
|---|---|---|
| C++ | `g++` ou `clang++` no PATH | `python run.py build` |
| Julia | [julialang.org](https://julialang.org) + `julia -e 'using Pkg; Pkg.add("JSON")'` | `python run.py doctor` |
| R | [r-project.org](https://www.r-project.org) + `install.packages(c("jsonlite","nortest"))` | `python run.py doctor` |

No VSCode as tarefas de instalação estão em **Terminal → Run Task**.

---

## O que mudou em relação ao código original

| Antes | Agora |
|---|---|
| Dois scripts isolados, cada um com seu parser do JSON | `JogoRepository` único, tolerante aos formatos legados |
| Regras e score dentro da classe da GUI | `core/` puro, testável e reutilizável |
| Busca no laço do Tk (`root.after`), UI congelando | thread separada + barra de progresso |
| `plt.show()` bloqueando dentro da lógica | `reporting.plotar()` com `salvar_em` / `mostrar` |
| Sem testes | 85 testes, incluindo paridade entre linguagens |
| Sem ponto de entrada | `run.py` / `python -m megasena` |
| Só interface desktop | front-end web + GUI Tkinter, sobre o mesmo motor |
| Planilha usada à mão | importador que valida linha a linha |

Comportamento de domínio preservado: as regras, os pesos regionais, os padrões
válidos e a heurística de score são exatamente os mesmos do app original.

---

## Testes

```bash
python -m pytest tests -v
```

Ou pelo painel **Testing** do VSCode (já configurado em `.vscode/settings.json`).

---

## GitLab

Na criação do projeto, deixe **"Nenhuma implantação planejada"** — o campo só
serve para o GitLab sugerir templates, e este projeto roda localmente.

```bash
git init
git add .
git commit -m "Projeto Mega-Sena: núcleo poliglota, front-end web e análise"
git remote add origin git@gitlab.com:SEU_USUARIO/megasena.git
git push -u origin main
```

### O pipeline

`.gitlab-ci.yml` roda a cada push, em três estágios:

| Estágio | Job | O que faz |
|---|---|---|
| qualidade | `lint` | pyflakes: falha em segundos se houver nome indefinido |
| testes | `testes:python` | suíte completa, publicada como relatório JUnit na interface |
| testes | `testes:paridade-cpp` | compila o kernel C++ e **exige resultado idêntico ao Python** |
| testes | `testes:versoes` | mesma suíte em Python 3.10, 3.11 e 3.12, em paralelo |
| relatório | `relatorio:analise` | importa a planilha e publica gráficos e CSVs como artefatos |

O job de paridade é o que justifica ter CI aqui: ele é a rede de proteção da
arquitetura poliglota. Se uma alteração nas regras em `core/rules.py` não for
refletida no kernel C++, os dois backends divergem e o pipeline quebra — em vez
de a divergência aparecer silenciosamente num resultado de busca.

`relatorio:analise` roda no branch padrão e em merge requests; nos demais
branches fica disponível como job manual.

### O que vai (e o que não vai) para o repositório

Versionado: código, testes, configuração, e a **planilha original** em
`data/planilhas/` — ela é a fonte da verdade.

Ignorado, por serem derivados regeráveis: `build/` (kernel compilado),
`output/` (gráficos e CSVs) e `data/historico_oficial.json` (gerado por
`run.py importar`, tanto pelo botão na interface quanto pelo pipeline).

Total: 52 arquivos, cerca de 600 KB.

---

## Planilha de acompanhamento

A base principal é `data/planilhas/SQL-MEGASENA.xlsx` (aba `SQL`, um bloco por ano,
concursos 2441 a 3099 — só falta o 2670, Virada 2023, que vem da Caixa). Na
`db importar` ela é lida por último, e `run.py importar` sem argumento usa ela.
Conferida com a Caixa: os 658 concursos batem em data e dezenas.

`data/planilhas/MEGA SENA 2022.xlsx` também fica intacto no projeto. A importação é
sempre explícita — pelo botão na aba **Dados & motores** ou por `run.py importar` —
e grava um arquivo separado (`data/historico_oficial.json`), sem tocar nos seus
jogos salvos.

O leitor não assume posições fixas: ele *procura* a coluna `Concurso` em cada aba
e valida linha a linha contra as regras do domínio. Por isso lida com o cabeçalho
em linhas e colunas diferentes a cada ano, e ignora sozinho as abas de análise,
as linhas de resumo e as células mescladas.

Resultado com a planilha atual:

| Aba | Sorteios |
|---|---|
| 2022 | 110 |
| 2023 | 119 |
| 2024 | 140 |
| 2025 | 144 |
| **total** | **513** (concursos 2441–2954) |

Abas ignoradas por não terem coluna `Concurso`: `2026` (ainda vazia), `JOGOS`,
`J_2025`, `Planilha3`, `Planilha1`.

### O que os 513 sorteios reais mostram

Rodando `analyze` sobre eles: χ² p = 0,735 → **não se rejeita a hipótese de
uniformidade**. A entropia observada é 5,8947 de 5,9069 bits possíveis (99,79%
do máximo) e o índice de Gini fica em 0,072.

Ou seja: as diferenças de frequência entre dezenas ao longo de quatro anos são
exatamente do tamanho que o acaso produz. As classificações de "quente" e "frio"
descrevem o passado — não indicam probabilidade futura.

---

## Design

A paleta veio da própria planilha, por contagem de células:

| Cor | Uso no .xlsx | Papel na interface |
|---|---|---|
| `#92D050` verde | 1321 células | identidade, estados positivos |
| `#FF0000` vermelho | 918 | dezenas ímpares, reprovações |
| `#FFC000` âmbar | 617 | dezenas primas, alertas |
| `#0070C0` azul | 88 | dezenas pares |
| `#002060` navy | 37 | reserva de contraste |

A moldura (fundo, texto, cartões) usa neutros quentes de baixo contraste
cromático, para que as cores fortes fiquem reservadas aos dados — que é como
elas funcionam na planilha original. Os tons de fundo de texto foram rebaixados
o suficiente para passar em WCAG 2.1 AA: todos os pares verificados ficam entre
4,01:1 e 16,70:1.

---

## Formatos de dados

`data/jogos_megasena.json` — lista de objetos:

```json
[{"id": 1, "numeros": [4,15,26,33,37,54], "data": "08/08/2026 02:00:09",
  "score_regional": 7.8, "score_analise": 13.092, "origem": "cli-combine"}]
```

Histórico em texto (`analyze --arquivo`), um sorteio por linha:

```
04 15 26 33 37 54
2023-01-01 10 20 30 40 50 60
7,8,9,10,11,12
```
