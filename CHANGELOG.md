# Changelog

Todas as mudanças relevantes do projeto. O formato segue o
[Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e as versões seguem o
[Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado]

### Aviso e animação dos acertos
- Quando chega um resultado novo, o app do celular e o site do PC abrem um pop-up animado: as dezenas caem na ordem
  do sorteio e acendem nos jogos do **Caderno** e dos **Salvos**. Ele mostra os acertos, a faixa e, nas apostas
  anotadas, o prêmio. No **Caderno**, dá para ver de novo os acertos do último sorteio.
- No app do celular, **Avisar quando sair o resultado** liga uma notificação que chega mesmo com o app fechado. No
  iPhone, é preciso instalar o app na Tela de Início. No site do PC, o aviso funciona com a página aberta em outra aba.
- Os acertos da notificação são contados no próprio aparelho: os jogos não vão para o servidor por causa do aviso.

### Excluir dezenas
- Na aba **Jogar**, no site e no app do celular, dá para riscar na cartela as dezenas que a pessoa acha que não vão
  sair. **Sortear 6 das que sobraram** sorteia ao acaso entre as outras, dentro das regras e do perfil comum.
- **Gerar**, **Sortear 6**, **Sugerir conjunto de 15** e as sugestões de quadrantes também não usam as excluídas. A
  escolha fica guardada no aparelho. A Roleta continua com as 60 dezenas.
- A tela mostra em quantos sorteios sai pelo menos uma das excluídas: com 10, em 68,3%. Excluir não aumenta a chance
  de ganhar. Se as que sobram não formam nenhum jogo, um aviso pede para devolver algumas.

### Sugestões de quadrantes
- Na aba **Jogar**, no site e no app do celular, quatro miniaturas animadas mostram como é ocupar 3, 4, 5 ou 6 dos
  12 quadrantes. **Acionar sugestões** acende os quadrantes na cartela, contando as dezenas já marcadas.
- A tela mostra quais quadrantes acesos ainda estão sem dezena e quantas faltam. **Completar** sorteia o resto dentro
  deles, respeitando as regras. **Apagar luzes** mantém as dezenas marcadas.
- Os quadrantes saem na proporção dos jogos que cabem neles. A sugestão espalha o jogo, mas não aumenta a chance
  de ganhar.

### Regra 14: os 12 quadrantes
- Regra fixa nova, no site, no app do celular, na roleta e no assistente de IA: um jogo de 6 dezenas só vale se
  deixar de 6 a 9 dos 12 quadrantes (3 molduras x 4 cantos) vazios. O 9 passa, mas aparece como raro. Com 10 ou 11
  vazios, o jogo é reprovado.
- A aba **Jogar** mostra ao vivo quantos quadrantes têm dezenas e quantos estão vazios.
- Ela corta 17.717 jogos que as outras regras fixas aceitavam (0,04%). Não muda a chance de ganhar.

### App do celular voltou a abrir o motor
- O app publicado mostrava "motor: com erro" e **Gerar**, **Buscar**, **Análise**, **Caderno** e **Dados** falhavam,
  porque o servidor passou a exigir o SciPy logo na abertura. Agora ele só é carregado quando uma análise precisa.

### Grafo dos 3 anéis no site
- Na aba **Análise** do site no PC, o cartão "Grafo dos 3 anéis" liga as 6 dezenas de um concurso na cartela e nos
  três anéis, com os 12 quadrantes pintados. Dá para ir de um concurso ao outro dentro do ano escolhido, passar só
  pelas Megas da Virada ou digitar um número.

### Teste de repetição entre os anos
- Na aba **Análise** do site no PC, o cartão "Algum padrão se repete?" testa se uma moldura ou um quadrante forte
  num ano continua forte no seguinte. São 5 testes corrigidos por Holm: em dados aleatórios, qualquer alarme falso
  aparece em no máximo 5% das vezes.
- O par E2 + M3, que chamou atenção até o concurso 3099, passa a ser contado do zero a partir do 3100.

### Molduras e quadrantes ano a ano
- Na aba **Análise** do site no PC, uma grade com todos os anos do banco, pintada pelo desvio de cada moldura ou de
  cada um dos 12 quadrantes. Clicar num ano o abre no cartão "Molduras e quadrantes".
- Dá para comparar dois anos lado a lado e baixar tudo em CSV, pronto para o Excel. O ano corrente aparece como
  "em andamento" até o último sorteio de dezembro e se refaz quando chega um resultado novo.

### Cartão "Molduras e quadrantes" na Análise
- Na aba **Análise** do site no PC, um cartão novo pinta a cartela por moldura ou pelos 12 quadrantes e mostra quanto
  cada parte saiu, o esperado e o desvio, com o limite que separa do acaso.
- Traz as gaussianas por moldura e por quadrantes ocupados e os 28 padrões externa-intermediária-miolo. Os
  padrões que o acaso daria menos de 5 vezes vão somados.
- Escolher um ano no filtro já refaz a análise, sem precisar clicar no botão.

### Molduras e quadrantes no motor
- A análise passa a contar quanto saiu em cada uma das 3 molduras da cartela (externa, intermediária e miolo) e
  nos 12 quadrantes (E1 a M4), num ano, num período ou no histórico inteiro, com o esperado pelo acaso e o desvio.
- Também conta os 28 padrões externa-intermediária-miolo e quantos quadrantes cada concurso ocupa.
- Visões novas no banco: `v_quadrante12`, `v_moldura_concurso`, `v_moldura_ano` e `v_quadrante_ano`.

### Roleta que não parava
- Tocar em **Girar a roleta** enquanto ela desacelerava, no meio de **Sortear jogo**, apagava as dezenas e o
  sorteio nunca chegava a 6. Agora os botões esperam a roleta parar, no site e no app do celular.
- As regras da aba Jogar só entram depois das 6 dezenas, e o aviso delas também só aparece aí.
- **Repetir até aprovar** faz no máximo 10 rodadas por clique (eram 50).
- Às vezes a aba Roleta abria antes de o site terminar de carregar e ficava sem as regras da aba Jogar e sem o
  botão de levar o jogo. Agora ela sempre reconhece que está dentro do site.

### Resultados automáticos com o app aberto
- Com o app ou o site aberto na tela, os resultados novos chegam sozinhos: a busca se repete a cada 5
  minutos. Antes, só ao abrir, ao voltar para o app ou no botão **Atualizar agora**.
- Quando o resultado chega, a aba **Análise** do celular refaz a frequência e as dezenas inéditas da Virada, e
  o site do PC refaz a cartela (★ ▲ ▼) e as inéditas. Antes, ficavam com os dados velhos até recarregar.
- No site do PC, a página também percebe o que outra aba ou o próprio servidor gravou.

### Pesquisar concurso e plotar na cartela
- Na aba **Jogar** do site no PC: digite o número de um concurso para ver a data e as dezenas, e clique em
  **Plotar na cartela** para desenhá-las com um anel roxo. O jogo marcado não muda, e o app conta quantas
  dezenas dele saíram naquele concurso. Número fora do banco avisa até onde o banco vai.

### Extremos da Análise plotados na cartela
- Na aba **Análise** do site no PC, cada lista de **Extremos observados** (mais sorteadas, menos sorteadas e
  maiores atrasos) ganhou o botão **Plotar**, que a desenha numa cartela no próprio cartão. Dá para ligar as
  três juntas, e elas seguem ligadas ao trocar o período. Clicar numa dezena mostra quantas vezes ela saiu e
  há quantos sorteios não sai.

### Endereço novo do app
- O app publicado passa para `https://mega-anylises-app.nossamega.workers.dev`: prévia do link, aba
  Administrador do PC, link para outras pessoas e MCP. Como mudar de endereço sem perder jogos: `docs/PWA.md`.

### Banco de jogos e painel do administrador
- No app publicado, sem login: uma cópia do Caderno e dos Salvos de cada aparelho vai para o banco na
  Cloudflare, sem as anotações. A tela de Privacidade diz quem vê os jogos e tem o
  botão para parar o envio e apagar a cópia.
- Só o administrador vê os jogos, juntos e por aparelho, com o `CODIGO_ADMIN` e o código de um
  aplicativo autenticador. O botão Administrador só aparece no aparelho em que ele já entrou. O painel fecha em 30 minutos. Como abrir: `docs/BANCO-NUVEM.md`.
- Para ligar o autenticador pelo computador, a tela mostra um QR code, desenhado no próprio navegador.
- As contas com usuário e senha saíram. Os jogos de quem tinha entrado voltam para o aparelho.
- **Sugestão no seu gosto**, em Salvos: aprende com as dezenas que a própria pessoa escolhe e evita as que
  mais gente escolhe, com totais diários sem nome e só com 20 aparelhos ou mais. Não muda a chance de ganhar.
- **Escolher combinações por score**, no painel do administrador: lista os jogos aprovados com score da
  análise acima de 9 (ou de outro mínimo), do maior para o menor ou variados, para marcar e salvar. Mostra
  quantas combinações passam e se os sorteios reais passam mais que o acaso (`GET /api/score`).
- **Competição: quem acertou mais**, no painel do administrador: ranking dos aparelhos por acertos em cada
  concurso, refeito quando o resultado chega. Só valem jogos que chegaram ao banco antes do fim das apostas.
  O administrador pode dar um apelido a cada aparelho.
- **Reset**, no painel: zera os jogos de todos no banco, depois de baixar uma cópia em planilha e
  digitar `Reset`. Os aparelhos aceitos e os nomes continuam, e nada é apagado no celular das pessoas.
- **Aceitar aparelhos**, no painel: os jogos de um aparelho só entram no painel, na competição e nos totais
  depois que o administrador o aceita. Recusar apaga os jogos dele do banco. A pessoa vê o código do
  aparelho em Privacidade, para o administrador reconhecer quem é.
- **Aba Administrador no site do PC**: o mesmo painel em tela de computador, sobre os mesmos dados do app.
  Só abre no próprio computador, e o servidor local não guarda os códigos nem a sessão.
- **Nome da pessoa no painel**: ao salvar o primeiro jogo, o app pergunta "Qual é o seu nome?" uma vez, com opção
  de pular. O administrador vê o nome ao aceitar o aparelho. Dá para mudar ou apagar em Privacidade.

### Dezenas inéditas da Mega da Virada
- A aba **Análise** (site e celular) mostra as dezenas que nunca saíram na Virada, as edições e o que o
  acaso prevê. A lista vem do banco e se atualiza sozinha depois de cada Virada (`/api/virada`).
- Caixa **Regra bônus**, em Jogar e em Buscar, desmarcada no início: marcada, só vale jogo com
  exatamente uma inédita, e as outras 5 dezenas seguem as demais regras. Vale para buscar, sortear e
  validar. Na linha de comando, `--regra-bonus`; no `gerar_jogos` do MCP, `regra_bonus`, se a pessoa pedir.
- Corrigido: a lista fixa ainda trazia 09 e 13, que saíram na Virada de 2025 (concurso 2955).

### Escolher números por voz com IA (MCP)
- O app ganhou um endereço MCP (`/mcp`) para o Claude, o ChatGPT e o Gemini: a pessoa fala as dezenas no
  modo de voz do assistente e recebe a conferência das regras, o custo e um link que abre a cartela
  marcada. Também gera jogos, consulta resultados, confere jogos e mostra estatísticas. Só leitura,
  sem login. Como conectar: `docs/MCP.md`.
- O link `#/jogar?d=05-12-28-33-41-57` abre a aba Jogar com as dezenas marcadas.

### Fórmula média de Markov
- Aba Análise, cartão "Contra o acaso": estima cada concurso a partir do anterior e mostra, em toda a
  sequência, a distância até o resultado e os acertos, contra um padrão fixo e jogos aleatórios.
  Também em `python run.py inferencia markov` e `GET /api/markov`.

### Retângulo central na cartela
- A cartela ganha mais um retângulo, em volta das dezenas 23 a 28 e 33 a 38, dentro do 4x8. Vale para o site,
  o app do celular e a janela do computador. É só desenho: nenhuma regra ou contagem muda.

### App no celular: troca de versão
- Quando chega uma versão nova, a página aberta recarrega sozinha. Antes, abrir outra tela logo
  depois da troca podia mostrar "Não consegui abrir esta tela".
- Sair de Dados ou Buscar com o motor ainda baixando não cobre mais a tela seguinte com um erro.

### Conferência automática
- O app do celular busca os resultados novos sozinho (Caixa e, se ela falhar, a reserva
  guto-alves/loterias-api), guarda no aparelho e confere o Caderno. Botão **Atualizar agora**.
- No site do Docker, quem busca é o servidor (`MEGASENA_ATUALIZAR=1`, padrão da imagem).
- O Caderno mostra o prêmio de cada jogo e avisa "prêmio ainda não divulgado" enquanto a Caixa
  não publica o rateio, em vez de R$ 0,00.
- `db atualizar` usa a reserva quando a Caixa não responde.

### Bolão por link
- Tela **Bolão** (em Mais): junta jogos da cartela, dos Salvos ou digitados, divide em cotas e gera um
  link. Quem recebe confere e vê a própria parte sem cadastro e sem baixar o motor de cálculo.
- **Guardar no meu Caderno** anota só a sua parte: o Caderno (celular, PC e CSV) ganhou a coluna
  `cota`, por exemplo `3/20`. Cadernos antigos são atualizados ao abrir.
- O motor do celular só é baixado quando uma tela precisa dele.

### Excluir vários jogos salvos
- Salvos ganhou caixas de marcação para excluir muitos jogos de uma vez, com uma confirmação só.
  No site: marcar todos e Shift+clique para um intervalo. No celular: botão **Excluir vários**.

### Quanto vale a aposta hoje?
- Cartão em Jogar (celular e site): quanto volta, em média, a cada aposta no próximo concurso, com a
  chance de não ganhar nada ao lado. A venda e o retorno aparecem como faixa, medida nos erros da
  própria conta em concursos passados (`src/megasena/valor_aposta.py`).

### Interface web
- Nova aba **Caderno**: anota os jogos feitos e pagos por mês e ano, com tipo de concurso
  (comum ou Mega da Virada), confere cada jogo com o resultado (inclusive apostas de 7 a 20
  dezenas), soma gasto, prêmios e saldo por mês e ano e compara as faixas com o acaso.
  Exporta e importa CSV.

### Dados
- Caderno em `data/caderno.db`, separado do banco de concursos e fora do Git.

## [Não lançado]

### App no celular: preparo para divulgação
- O último concurso aparece antes de o motor carregar (`motor/inicio.json`), e uma faixa mostra o
  tamanho e o andamento do primeiro download. Dá para marcar e anotar jogos enquanto isso.
- Caderno: opção **próximo sorteio**, para anotar o concurso antes de ele acontecer.
- Botões Compartilhar (app e jogo) e Anotar no Caderno; prévia do link com imagem.
- Tela Privacidade e avisos (18+, sem vínculo com a Caixa).

### App no celular (PWA)
- R no celular, sob demanda: o botão **Conferir com o R** na Análise roda o mesmo
  `native/r/stats_tests.R` no navegador (webR 0.6.1, R 4.6) e compara com o Python. Só baixa
  (~23 MB) quando a pessoa toca; depois funciona sem internet. `pwa construir --sem-r` deixa de fora.
- Motor C++ no celular: o kernel C++ compilado para WebAssembly (`python run.py pwa wasm`,
  arquivo em `native/wasm/`) faz a enumeração e o Monte Carlo no aparelho. Simular
  500.000 jogos caiu de ~34 s (Python) para ~0,15 s. Os testes de paridade conferem o
  .wasm contra o Python. Julia e R aparecem como "só no PC".
- Nova versão do app para celular em `src/megasena/web/pwa/`, com as telas do design v1:
  Jogar (cartela com alertas de sena, quina e quadra já sorteadas), Buscar, Análise,
  Caderno, Roleta Qmaternion de 6 a 12 lados, Salvos e Dados. O site antigo não mudou.
- `python run.py pwa construir` monta `dist-pwa/` para a Cloudflare Pages: o celular roda
  o mesmo `criar_app()` no Pyodide, sem servidor. Funciona sem internet depois da
  primeira vez (service worker). Guia em `docs/PWA.md`.
- Caderno e Salvos ficam no aparelho (localStorage), com CSV do caderno no mesmo formato
  do app no PC e backup JSON.
- Rotas novas, só de leitura: `GET /api/resultado`, `GET /api/banco`,
  `GET /api/concursos-do-mes` e `POST /api/conferir` (confere jogos sem gravar nada).
- `run.py web` também serve o app novo em `/app/`.

### Servidor (fase 1 do roadmap do PWA)
- `Dockerfile` (amd64 e arm64, kernel C++ compilado, usuário sem privilégios, health check)
  e `docker/entrypoint.sh`, que semeia o volume `/dados` só na primeira vez.
- `docker-compose.yml` com Caddy (HTTPS automático) e perfis opcionais `atualizacao`
  (busca a Caixa a cada 6 h) e `backup` (Litestream); `.env.exemplo`.
- Modo servidor desligado por padrão: `MEGASENA_PRODUCAO` esconde a documentação da API,
  `MEGASENA_PUBLICO` bloqueia Caderno, Salvos, importação e troca de motor no servidor,
  `MEGASENA_MAX_SIMULACAO` e `MEGASENA_PESADAS_SIMULTANEAS` limitam as rotas pesadas.
- `GET /api/saude` para o health check.
- Guia em `docs/SERVIDOR.md`, com as medições da fase 0.

## [2.1.0] — 2026-12-21

Primeira versão fechada depois da base 2.0.0. Junta os PRs #1 a #29.

### Dados
- Banco SQLite `data/megasena.db` com concursos, prêmios por faixa e divergências
  planilha × Caixa; importa `.xlsx`, `.xlsm`, `.csv` e o arquivo oficial da Caixa (#1).
- Planilha SQL-MEGASENA como base principal; banco até o concurso 3099 (#10).
- Padrões ímpar/par/primo guardados no banco e por ano (#17, #18).
- Tabela `qmaternion_bin` (0 a 63 em BIN, ordem X1..X6) e visões
  `v_qmaternion_cartao` e `v_dezena_bin` (#29).

### Interface web
- Aba **Jogar** com cartela 10×6 e estatísticas ao vivo (#3); alerta de jogo já sorteado (#11)
  e de quadra já sorteada (#14); frequência do ano corrente lida do banco (#12).
- Aba **Análise** filtrada por ano ou período (#8), com padrões por ano (#17).
- Painel **Contra o acaso**: IC de Wilson no simulador (#23), Monte Carlo por ano (#24) e
  análise bayesiana com MCMC (#27).
- Nova aba **Roleta Qmaternion**: os cartões X1..X6 como polígonos sobrepostos, adivinhador do
  número pensado, sorteio de jogo e Monte Carlo de honestidade (#28). A roleta lê o BIN da
  tabela do banco (#29) e aplica as regras da cartela ao jogo, girando de novo só as dezenas
  que interferem (#29).
- CSS e JS versionados para evitar cartela quebrada por cache (#4, #9).

### Regras de aceitação
- Regras pétreas sempre ativas e no máximo uma opcional por vez (#7).
- Aceita as Mega da Virada de 2022 a 2025 (#6); regra pétrea 13 da diagonal (#13).
- Padrões ímpar/par/primo com mais de 1% dos sorteios (#15).
- Regra 10: ímpares (com primos) e primos de 0 a 3, com seletor (#25, #26).
- Teste de combinações atualizado para 130 aprovados (#5).

### Inferência estatística
- Etapas 1 a 6: checagem dos dados e H0 (#16), testes de aleatoriedade com Holm (#19),
  Monte Carlo como H0 com IC por dezena e bootstrap (#20), estratégias contra carteiras
  aleatórias (#21), cartões do Qmaternion contra o acaso (#22) e interface (#23).

### Linha de comando
- `db importar | atualizar | status | sql`, `inferencia ...` e
  `roleta [--giros N] [--jogo] [--regras] [--tabela] [--fora girar|trocar] [--faces metade|uma]`.

### Windows / PyCharm
- `instalar_windows.ps1` cria a `.venv`, instala as dependências e monta o banco;
  configurações prontas do PyCharm; compatibilidade com SciPy novo (#2).

### Correções
- Lint: f-string sem placeholder no relatório de inferência da CLI.

## [2.0.0]

Base reestruturada: motores Python (referência), C++, Julia e R; app web, GUI Tkinter e CLI.
