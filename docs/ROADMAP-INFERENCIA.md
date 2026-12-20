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
| 4 | Estratégia × acaso | backtest (atrasados, quentes, frios...) contra milhares de carteiras aleatórias; correção de Holm/Benjamini-Hochberg | a fazer |
| 5 | Qmaternion | distribuição de Q = 32X1 + X2 + 16X3 + 2X4 + 8X5 + 4X6 no histórico contra o acaso | a fazer |
| 6 | Simulador e interface | melhorias no `simulate` (IC, gráficos, desempenho) e painel na aba Análise | a fazer |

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
