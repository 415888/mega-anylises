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
| 2 | Testes de aleatoriedade | frequências, pares, primos, soma, intervalos (geométrica), repetição do concurso anterior, sequências (runs) | a fazer |
| 3 | Monte Carlo como H0 | p-valores simulados no lugar dos aproximados; IC de Wilson e Clopper-Pearson no lugar do de Wald; bootstrap | a fazer |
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
