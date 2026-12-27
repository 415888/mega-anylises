# Roadmap — inferência estatística com Monte Carlo

Objetivo: testar, com estatística inferencial, se o histórico da Mega-Sena se
comporta como o acaso e se alguma estratégia supera jogos aleatórios. A
Mega-Sena é aleatória: o resultado esperado de cada teste é **não rejeitar H0**.
Um p-valor pequeno é um sinal para investigar (dado errado, teste mal feito,
múltiplas comparações), não uma previsão.

Cada etapa é entregue e testada antes da próxima, com a versão em Python
(`python run.py inferencia ...`) e a equivalente em R (`native/r/inferencia/`).

## Hipótese nula geral (H0)

Cada concurso sorteia 6 dezenas distintas de 1..60, com todas as
C(60,6) = 50.063.860 combinações igualmente prováveis, e não depende dos
concursos anteriores. A lista completa de hipóteses (H0, H1, estatística e
distribuição sob H0) está em `src/megasena/inferencia/hipoteses.py` e é
impressa por `python run.py inferencia hipoteses`.

## Etapas

| # | Etapa | Entrega | Situação |
|---|-------|---------|----------|
| 1 | **Dados e hipóteses** | `inferencia dados` (lacunas, resultados inválidos, datas, tamanho mínimo) e `inferencia hipoteses` (H0 e o que o acaso prevê); `01_dados.R` | **feito** |
| 2 | **Testes de aleatoriedade** | `inferencia testes`: frequências, pares, primos, soma, intervalos (geométrica), repetição do concurso anterior, sequências (runs), dezenas seguidas, com correção de Holm; `02_testes.R` | **feito** |
| 3 | **Monte Carlo como H0** | `inferencia montecarlo`: p-valores simulados ao lado dos aproximados; IC de Wilson e Clopper-Pearson por dezena (Bonferroni); bootstrap; `03_montecarlo.R` | **feito** |
| 4 | **Estratégia × acaso** | `inferencia estrategias`: backtest sem olhar o futuro (quentes, frias, atrasadas, quentes recentes, repetir o anterior) contra carteiras aleatórias, com p exato, p MC e Holm; `04_estrategias.R` | **feito** |
| 5 | **Qmaternion** | `inferencia qmaternion`: cartões X1–X6 (contagem e paridade de Walsh) contra a hipergeométrica, p exato + p MC + Holm; adivinhador dos cartões; `05_qmaternion.R` | **feito** |
| 6 | **Simulador e interface** | IC de Wilson (e exato) no lugar do Wald em todos os motores; `/api/inferencia`; painel "Contra o acaso" na aba Análise | **feito** |
| 7 | **Bayes com MCMC** | `inferencia bayes` e `/api/bayes`: posteriori Dirichlet de cada dezena (priori fixa exata + hierárquica por MCMC), fator de Bayes honesto × viciado, MCMC de jogos sob as regras com R̂ e tamanho efetivo; bloco "Bayes com MCMC" no cartão "Contra o acaso" | **feito** |
| 8 | **Fórmula média de Markov** | `inferencia markov` e `/api/markov`: estimativa do concurso n+1 a partir do n (por posição e por matriz 60×60), teste de memória por embaralhamento e validação concurso a concurso; bloco "Fórmula média de Markov" no cartão "Contra o acaso" | **feito** |
| 9 | **Padrões para decidir** | `inferencia padroes`: 15 características contra o acaso com um p corrigido para todas, e o efeito de cada regra (candidata ou atual) no prêmio; agente `analista-padroes` do Claude Code | **feito** |

## Etapa 1 — como rodar

```bash
python run.py inferencia dados                 # banco padrão: data/megasena.db
python run.py inferencia dados --de 2441 --json
python run.py inferencia hipoteses             # H0 + valores esperados para o banco
Rscript native/r/inferencia/01_dados.R data/megasena.db   # mesma checagem em R
```

O banco é aberto **somente para leitura**. A amostra está pronta quando tem ao
menos 50 concursos (5 ocorrências esperadas por dezena, exigência do
qui-quadrado) e nenhum resultado inválido. Lacunas na numeração geram aviso,
mas não impedem os testes.

### O que o acaso prevê (referência)

| Quantidade | Sob H0 |
|------------|--------|
| Frequência de cada dezena | 6n/60, desvio √(n·0,1·0,9) |
| Soma das 6 dezenas | média 183, desvio 40,58 |
| Pares por concurso | Hipergeométrica(60, 30, 6): 1,2% · 8,5% · 23,8% · 32,9% · 23,8% · 8,5% · 1,2% |
| Primos por concurso (17 primos) | Hipergeométrica(60, 17, 6) |
| Intervalo entre aparições de uma dezena | Geométrica(p = 0,1), média 10 concursos |
| Dezenas repetidas do concurso anterior | média 0,6 |
| Acertos de um jogo de 6 | média 0,6 |
| Concursos com dezenas seguidas | 42,1% |

## Etapa 2 — como rodar

```bash
python run.py inferencia testes                       # os 8 testes, com Holm
python run.py inferencia testes --de 2001 --json      # um período, em JSON
python run.py inferencia testes --teste frequencia    # um teste só
Rscript native/r/inferencia/02_testes.R data/megasena.db [de] [ate]
```

Python e R dão os mesmos números (conferido no banco completo e em recortes).

**Correção do qui-quadrado de frequências.** As 6 dezenas de um concurso saem
sem reposição, então as 60 contagens não são multinomiais: cada uma tem
variância n·p·(1−p), e o qui-quadrado de Pearson fica com média 54 em vez de 59
(o teste quase nunca rejeitaria). Multiplicamos por (N−1)/(N−K) = 59/54, o que
devolve a calibração de um qui-quadrado com 59 graus de liberdade. Os testes
automatizados conferem por simulação que, com sorteios honestos, cada teste
rejeita cerca de 5% das vezes, e que dados viciados de propósito são pegos.

### Resultado no histórico (3.099 concursos, 1996–2026)

| Teste | p | p Holm | Decisão (α = 5%) |
|-------|---|--------|------------------|
| Frequência das dezenas | 0,0028 | 0,022 | rejeita H0 |
| Pares por concurso | 0,22 | 1 | não rejeita |
| Primos por concurso | 0,73 | 1 | não rejeita |
| Soma das 6 dezenas | 0,62 | 1 | não rejeita |
| Intervalo entre aparições | 0,27 | 1 | não rejeita |
| Repetidas do concurso anterior | 0,067 | 0,47 | não rejeita |
| Sequências acima/abaixo de 183 | 0,23 | 1 | não rejeita |
| Concursos com dezenas seguidas | 0,94 | 1 | não rejeita |

A frequência das dezenas é mais desigual do que o acaso costuma produzir (a 10
saiu 365 vezes e a 26 saiu 250, contra 310 ± 17 esperados). O desvio aparece no
período de 2018 em diante e não em 1996–2017. Os dados conferem com a planilha
independente nos concursos 2441–2954. Isso é um sinal para investigar, não uma
previsão: a Etapa 3 confirma o p-valor por Monte Carlo, e a Etapa 4 mede se
apostar nas dezenas "quentes" rende mais acertos do que jogos aleatórios.

## Etapa 3 — como rodar

```bash
python run.py inferencia montecarlo                  # 2000 históricos simulados (~20 s)
python run.py inferencia montecarlo -b 20000 --teste frequencia
python run.py inferencia montecarlo --json --seed 7
Rscript native/r/inferencia/03_montecarlo.R data/megasena.db 2000 42
```

**P-valor por Monte Carlo.** Simula B históricos honestos com o mesmo número de
concursos e conta em quantos a estatística foi tão extrema quanto a real:
p_MC = (1 + k) / (B + 1). O "+1" conta o histórico real como uma das amostras e
impede p = 0. O próprio p_MC tem erro de simulação, então mostramos o IC de
Clopper-Pearson dele. Quando p aproximado e p_MC concordam, a fórmula clássica
é confiável para aquele teste.

**Intervalos por dezena.** Sob H0 cada dezena sai em 10% dos concursos. O IC de
Wald cobre menos do que promete com p pequeno (com n = 30 e p = 0,1, cobre menos
de 90% quando promete 95%); Wilson e Clopper-Pearson corrigem isso (os testes
calculam a cobertura exata). Usamos Bonferroni para que os 60 intervalos juntos
tenham 95%.

**Bootstrap.** Reamostra os concursos com reposição para dar o IC da soma média,
da média de pares e da taxa de concursos com dezenas seguidas.

O gerador aleatório do R é diferente do Python: os p-valores batem dentro do
erro de Monte Carlo, não casa por casa.

### Resultado no histórico (3.099 concursos, 2000 simulações, seed 42)

| Teste | p aproximado | p MC | p MC Holm |
|-------|--------------|------|-----------|
| Frequência das dezenas | 0,0028 | 0,0050 | 0,040 |
| Pares | 0,22 | 0,22 | 1 |
| Primos | 0,73 | 0,72 | 1 |
| Soma | 0,62 | 0,60 | 1 |
| Intervalos | 0,27 | 0,24 | 1 |
| Repetidas do anterior | 0,067 | 0,073 | 0,51 |
| Sequências | 0,23 | 0,23 | 1 |
| Dezenas seguidas | 0,94 | 0,92 | 1 |

Com 50.000 simulações só do teste de frequência, p_MC = 0,0026 (IC 0,0021 a
0,0030), o que confirma o p aproximado (0,0028) e a correção ×59/54. No recorte
1–2000 o p_MC é 0,22. Por dezena, só a 26 (250 vezes, 8,07%) tem um IC que não
contém 10%: [6,52%, 9,82%]. O bootstrap da soma, dos pares e das dezenas
seguidas contém o valor do acaso.

Conclusão da etapa: o desvio de frequência é real no sentido estatístico (não é
artefato da aproximação), concentrado no período recente e puxado sobretudo pela
dezena 26 "fria" e pela 10 "quente". Se isso rende acertos é a pergunta da Etapa 4.

## Etapa 4 — como rodar

```bash
python run.py inferencia estrategias                         # 5 estratégias, concursos 101 em diante
python run.py inferencia estrategias --estrategia quentes --inicio 2000
python run.py inferencia estrategias --janela 100 --json
Rscript native/r/inferencia/04_estrategias.R data/megasena.db 100 100 2000 42
```

**Regras do backtest.** O jogo do concurso i usa só os concursos anteriores
(um teste automatizado troca o "futuro" e confere que os jogos passados não
mudam). Empates vão para a menor dezena. Os primeiros `--inicio` concursos
servem só de histórico.

**Distribuição nula exata.** Se os concursos não dependem do passado, os
acertos de qualquer jogo feito antes do sorteio seguem a hipergeométrica
(média 0,6). O total de acertos de uma carteira aleatória com M jogos é a
convolução dessa distribuição M vezes, calculada exatamente. O p exato é a
chance de uma carteira aleatória acertar tanto ou mais. O p de Monte Carlo
(B carteiras sorteadas) deve concordar, e concorda. Holm corrige por testar
cinco estratégias.

Python e R dão os mesmos acertos e o mesmo p exato.

### Resultado (concursos 101 a 3.099, 2.999 jogos por estratégia; acaso: 1.799 acertos)

| Estratégia | Acertos | Média | p exato | p Holm | Supera o acaso? |
|------------|---------|-------|---------|--------|-----------------|
| 6 mais sorteadas no histórico | 1.808 | 0,603 | 0,42 | 1 | não |
| 6 menos sorteadas | 1.709 | 0,570 | 0,99 | 1 | não (acertou menos) |
| 6 há mais tempo sem sair | 1.740 | 0,580 | 0,94 | 1 | não |
| 6 mais sorteadas nos últimos 100 | 1.883 | 0,628 | 0,016 | 0,079 | não |
| As 6 do concurso anterior | 1.743 | 0,581 | 0,93 | 1 | não |

Nenhuma estratégia supera o acaso depois da correção por múltiplos testes.
"Quentes recentes" chega perto sem correção, mas o resultado é instável: com a
janela de 30, 50, 100, 200, 300, 500 ou 1.000 concursos (começando no concurso
1.001) o p vai de 0,02 a 0,90 sem padrão. É o comportamento esperado de ruído, e
procurar a janela "boa" seria p-hacking. A janela de 100 foi fixada antes de
olhar o resultado.

"Frias" acertou menos que o acaso (p inferior 0,009 sem correção), coerente com
o desvio de frequência das Etapas 2 e 3 (a 26 segue "fria"). Mesmo assim, o
ganho de "quentes" sobre o acaso é de 0,003 acerto por jogo, sem nenhuma quadra
a mais: o desvio é estatisticamente detectável, mas não vira vantagem prática.

## Etapa 5 — como rodar

```bash
python run.py inferencia qmaternion                 # 12 testes (6 cartões x contagem/paridade)
python run.py inferencia qmaternion --cartoes       # mostra os cartões X1..X6
python run.py inferencia qmaternion --adivinhar 1 2 5   # "adivinhador": cartões -> dezena 41
Rscript native/r/inferencia/05_qmaternion.R data/megasena.db
```

**O que o Qmaternion testa de fato.** Q = 32·X1 + X2 + 16·X3 + 2·X4 + 8·X5 + 4·X6
reconstrói a própria dezena (Q = n, nas bases binária e de Walsh-Hadamard, sem
erro nas 60). Por ser uma troca de nome, a distribuição dos bits de uma dezena é
a própria frequência das dezenas (Etapa 2), e "Q do concurso" é a soma (Etapa 2).
O que é novo é olhar cada cartão como um grupo de ~30 dezenas:

* **Contagem**: quantas das 6 dezenas caem no cartão Xi. Sob H0 segue a
  Hipergeométrica(60, |Xi|, 6), testada com qui-quadrado.
* **Paridade de Walsh**: o produto Y1·…·Y6 das 6 dezenas no cartão é +1 quando a
  contagem é par. Sob H0 isso acontece em ~50% dos concursos (o valor exato vem da
  hipergeométrica), testado com binomial exato.

X2 (peso 1) é o cartão dos ímpares, então a contagem dele repete o teste de pares.

**Adivinhador.** Quem diz em quais cartões a dezena aparece entrega a soma dos
menores números desses cartões, que é a própria dezena. É o truque dos cartões
mágicos e uma demonstração de Q, não uma previsão.

### Resultado (3.099 concursos)

Os 12 testes ficam dentro do acaso: p exato de 0,12 a 0,97, p Holm = 1 em todos,
e p de Monte Carlo concordando. As médias por cartão vão de 2,85 a 2,98 dezenas
(acaso: 2,9 ou 3,0) e a paridade fica entre 49,3% e 51,4%. Python e R dão os
mesmos números.

## Etapa 6 — simulador e interface

**Simulador.** A taxa de aprovação do `simulate` agora vem com o IC 95% de
**Wilson** em qualquer motor (antes só o Julia trazia um IC, e era o de Wald). Na
API e no app web aparece também o IC exato de Clopper-Pearson. A enumeração
(`combine`) conta todas as combinações do pool, então a taxa dela é exata e não
ganha intervalo. O kernel Julia passou a calcular Wilson também.

Correção de um erro antigo: o backend Julia tentava gravar `taxa_aprovacao` no
resultado, mas esse campo é uma propriedade calculada sem setter, o que derrubava
a simulação com o motor Julia.

**API.** `GET /api/inferencia?simulacoes=500&seed=42[&de=N&ate=N]` roda as etapas
1 a 5 de uma vez (dados, testes com p de Monte Carlo, IC por dezena, bootstrap,
estratégias e Qmaternion). O resultado fica em cache até o banco mudar.

**Aba Análise.** No fim da aba há o cartão **"Contra o acaso — inferência
estatística"**: escolha 200, 500 ou 2.000 históricos simulados e clique em
"Rodar contra o acaso" (cerca de 5 s, 10 s e 40 s no banco completo). O cartão
mostra o resumo, a tabela de testes (p aproximado, p MC, p Holm), as dezenas fora
do intervalo, o bootstrap, as estratégias e os cartões do Qmaternion.

## Etapa 7 — Bayes com MCMC

```bash
python run.py inferencia bayes                       # pétreas
python run.py inferencia bayes --impares 3 --primos 2 # + regra 10
python run.py inferencia bayes --json
```

Na interface: aba **Análise**, cartão "Contra o acaso", bloco **Bayes com MCMC**.

1. **Probabilidade de cada dezena.** As 6·n dezenas sorteadas viram contagens
   c₁..c₆₀ com verossimilhança multinomial. Duas prioris Dirichlet:
   * *fixa* Dir(1): posteriori exata Dir(1 + c); a marginal de cada dezena é
     Beta(1 + cᵢ, 59 + N). Serve de conferência.
   * *hierárquica*: θ ~ Dir(κ/60), com log₁₀ κ uniforme em [1, 7]. O MCMC
     (Metropolis em log κ, 4 cadeias, θ integrado pela Dirichlet-multinomial)
     amostra κ; para cada κ, θ | κ, c ~ Dir(κ/60 + c) é sorteado exatamente.
     A posteriori "aprende" o quanto as dezenas podem diferir e encolhe as
     estimativas na direção de 1/60.

   A dezena 26 (a menos sorteada) é destacada: com a priori fixa o intervalo
   de 95% **não** inclui 1/60; com a hierárquica, inclui. Como são 60
   intervalos, umas 3 dezenas ficam fora só por acaso — a verificação
   preditiva simula Mega-Senas honestas e diz se 6 fora (ou uma dezena com
   só 250 saídas) é raro. Leitura: sinal fraco para investigar, não previsão.

2. **Fator de Bayes.** BF₀₁ = p(c | honesto) / p(c | viciado), exato
   (conjugado) para vários α e por quadratura em κ para o hierárquico. Vício
   grosseiro é descartado com folga; vício sutil fica inconclusivo.

3. **Jogos sob as regras.** Metropolis uniforme no conjunto de jogos válidos
   (pétreas, incluindo o padrão ímpar/par/primo, e opcionalmente a regra 10),
   com proposta "troca 1 ou 2 dezenas". Trocar 2 é necessário: com 3 ímpares e
   2 primos, chegar a um jogo com o primo 2 exige mudar duas dezenas juntas.
   A amostragem por rejeição confere os padrões e estima quantos jogos são
   válidos, sem enumerar os 50.063.860.

Diagnósticos: split-R̂ (< 1,01) e tamanho efetivo multicadeia com a sequência
inicial positiva de Geyer (≥ 400), para κ, θ₂₆, θ máximo/mínimo, soma,
ímpares e primos.

## Extra — Monte Carlo por ano (aba Buscar)

Na seção Monte Carlo da aba Buscar, o campo **Peso das dezenas** troca o
sorteio uniforme pelo peso das frequências de um ano (jan a dez). Cada jogo é
sorteado sem reposição com chance proporcional a `vezes no ano + 1`
(Efraimidis-Spirakis). Ao escolher o ano, o painel mostra:

- o histograma das 60 frequências com a Normal que o acaso produz,
  Binomial(n; 0,1) ≈ Normal(0,1·n; √(0,09·n)), e o teste de dispersão
  (χ² com 59 graus de liberdade) do desvio observado contra o do acaso;
- as **5 linhas da cartela 10×6** (01–10, 11–20, …, 51–60) que mais saíram no
  ano, com as 3 dezenas mais sorteadas de cada uma, e um χ² entre as 6 linhas
  com a variância hipergeométrica (calibrado: rejeita 4,3% a 5% sob H0);
- a **validação**: os pesos do ano Y acertam mais nos concursos de Y+1 do que o
  sorteio uniforme? O nulo vem de concursos uniformes simulados no lugar de Y+1.

```bash
python run.py simulate -n 100000 --ano 2025   # Monte Carlo com o peso de 2025
curl "http://127.0.0.1:8000/api/por-ano?ano=2025"
```

Resultado nos 3.099 concursos: em 3.056 concursos testados (todos os pares
Y→Y+1 de 1996 a 2026) o ganho foi de +0,0015 dezena por jogo sobre os 0,6 do
acaso, p = 0,109 (1.000 simulações). Os pesos de um ano **não** ajudam no
seguinte. A forma de sino das frequências é exatamente o que o acaso gera: em
2024, 2025 e 2026 o desvio observado (3,96; 3,27; 3,76) fica dentro do que o
acaso produz (p 0,20; 0,34; 0,61).

## Etapa 8 — fórmula média de Markov

Pergunta: existe uma fórmula que, a partir do concurso n, chegue perto do n+1?
Com as dezenas em ordem crescente, para cada posição i:

    x̂(n+1, i) = m_i + φ_i · (x(n, i) − m_i)

`m_i` é a média da posição e `φ_i` a memória da cadeia (AR(1), mínimos
quadrados). Num sorteio honesto φ = 0 e m_i = i·61/7. A segunda fórmula é a
matriz de transição 60×60, P(j sai em n+1 | i saiu em n), suavizada para 10%.

```bash
python run.py inferencia markov
curl "http://127.0.0.1:8000/api/markov"
```

**Memória.** O teste embaralha a ordem dos concursos: mantém os resultados e as
frequências e destrói só a sequência. Comparar a matriz com 10% em todas as
células seria enganoso (p ≈ 0,02), porque o desvio de frequência da Etapa 2 (26
fria, 10 quente) apareceria como se fosse dependência entre concursos.

**Validação.** Cada concurso do 101 ao 3.099 é estimado só com os anteriores.

| Modelo | distância por dezena | acertos por jogo |
|---|---|---|
| Fórmula média de Markov | 6,964 | 0,603 |
| Padrão fixo 09-17-26-35-44-52 | 6,966 | 0,596 |
| Matriz de transição 60×60 | 9,278 | 0,595 |
| Repetir o concurso anterior | 9,688 | 0,581 |
| Jogo aleatório (esperado) | 9,703 | 0,600 |

A fórmula fica 28% mais perto que um jogo aleatório, mas o padrão fixo também:
o ganho vem de ficar no centro de cada posição, não do concurso anterior
(diferença −0,002, IC 95% −0,008 a +0,005). Os seis φ têm IC 95% que inclui 0, o
teste de memória não rejeita o acaso em nenhuma das duas fórmulas (p = 0,35 e
0,49) e nenhuma acerta mais dezenas que um jogo aleatório.

## Etapa 9 — padrões para decidir

```bash
python run.py inferencia padroes            # cerca de 25 s
python run.py inferencia padroes --json     # o que o agente lê
```

O agente `analista-padroes` (`.claude/agents/analista-padroes.md`) roda esse comando, confere o banco e
responde com o que decidir, observar e descartar. No Claude Code aberto na pasta do projeto:
"use o analista-padroes e me diga o que decidir". Ele só lê.

**Os sorteios têm padrão?** Quinze características contra históricos simulados. O p corrigido usa o menor
p de cada simulação (Westfall-Young). Abaixo de 0,05 é "consistente" se cada metade do histórico também
mostra o desvio e "investigar" se não; entre 0,05 e 0,10 é "limítrofe".

**A regra muda o prêmio?** Quina e quadra dividem um valor fixo entre os ganhadores. Com a arrecadação e o
preço da aposta (conhecido desde o concurso 2209), dá para comparar os ganhadores de cada concurso com o
que haveria se todos jogassem ao acaso. A regra "metade menos procurada" aprende o peso de cada dezena
pelos ganhadores da quadra e é testada só em concursos posteriores aos do aprendizado.

### Resultado (3.099 concursos; prêmio em 891, do 2209 ao 3099)

* **Sorteios:** nenhuma das 15 características passa da correção. A frequência das dezenas fica no limite
  (p corrigido 0,06 com 5.000 simulações). Na etapa 2 ela era rejeitada (Holm 0,022) porque a família tinha 8
  testes; aqui tem 15. O desvio está só na segunda metade do histórico.
* **Prêmio:** as pessoas procuram as mesmas dezenas (13, 07, 05, 17, 03...) e isso se repete: a nota aprendida
  no passado tem correlação de 0,83 com a quadra dos concursos seguintes.

| Regra | Corta | Quina, passa ÷ não passa | p Holm | Centavos por real |
|---|---|---|---|---|
| Metade menos procurada | 50% | +58% (IC 95% +49% a +67%) | < 0,0001 | +1,5 |
| No máximo 3 dezenas de 1 a 31 | 37% | +41% (+33% a +50%) | < 0,0001 | +0,7 |
| Nenhuma dezena seguida | 41% | −9% (−15% a −4%) | 0,018 | −0,2 |
| Score regional (já existe) | 17% | −11% (−16% a −4%) | 0,015 | −0,2 |

As outras não mostram efeito mensurável. A regra de 12 meses quase nunca reprova um jogo: as duas listas
juntas cobrem as 60 dezenas e repetem 42 delas.

**Alarme falso.** Trocando os prêmios de concurso ao acaso 200 vezes, alguma regra pareceu mudar o prêmio em
5 delas (2,5%; o limite é 5%).

**Limites.** A chance de acertar não muda. Os centavos são uma estimativa para quina e quadra; na sena há
poucos ganhadores para medir. Quina e quadra devolvem hoje cerca de 9 centavos por real, então nem a melhor
regra torna a aposta lucrativa.

## Resumo do roadmap

Nos 3.099 concursos (1996–2026), 7 dos 8 testes de aleatoriedade e os 12 testes
do Qmaternion estão dentro do acaso. A exceção é a frequência das dezenas
(p ≈ 0,003, confirmado por Monte Carlo), concentrada a partir de 2018 e puxada
pela 26 (fria) e pela 10 (quente). Nenhuma estratégia baseada no passado acertou
mais que carteiras aleatórias depois da correção por múltiplos testes. O desvio é
estatisticamente detectável, mas não vira vantagem para quem joga.

A análise bayesiana (etapa 7) conta a mesma história por outro caminho: com a
priori fixa, o intervalo de 95% da 26 (1,19%–1,52%) não inclui 1/60 = 1,67%, e 6
dezenas ficam fora contra ~2,5 esperadas (p ≈ 0,05); com a priori hierárquica, que
aprende a dispersão, todas incluem 1/60. O fator de Bayes descarta com folga
qualquer vício grosseiro (α ≤ 100: BF₀₁ > 10³,⁹) e fica inconclusivo contra o
vício sutil com κ desconhecido (log₁₀ BF₀₁ ≈ −0,2).
