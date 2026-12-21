# Estudo Qmaternion

Material do estudo dos cartões X1..X6 (Q = 32·X1 + 1·X2 + 16·X3 + 2·X4 + 8·X5 + 4·X6),
inspirado nos vídeos do Prof. Aguinaldo Prandini Ricieri (Museu da Matemática Prandiano):
"Computação Analógica" e "Explicando o Aprendizado de Máquina".

| Arquivo | O que é |
|---|---|
| [`proposta-qmaternion-ml.pdf`](proposta-qmaternion-ml.pdf) | Proposta com ideias (máquina visual, placas, algoritmo genético, ML contra o acaso, teoria da informação, classes por faixas) e roadmap em fases |
| [`gera_proposta.py`](gera_proposta.py) | Script (reportlab) que gera o PDF |
| [`roleta-qmaternion.html`](roleta-qmaternion.html) | Protótipo da roleta em um arquivo só: abra no navegador. Polígonos sobrepostos, BIN sob o ponteiro, tabela BIN, adivinhador e Monte Carlo |
| [`telas/`](telas) | Telas da aba Roleta do app: regra de troca, girar de novo, jogo reprovado com dezenas marcadas e jogo aprovado |

A versão integrada ao app está na aba **Roleta** (`python run.py web`) e na CLI
(`python run.py roleta --help`). As notas da versão 2.1.0 estão em
[`../release-2.1.0.md`](../release-2.1.0.md) e o histórico completo em
[`CHANGELOG.md`](../../CHANGELOG.md).

## Como funciona, em uma linha

Os 6 bits do BIN são X1..X6; cada bit 1 soma o peso do seu cartão. Ex.: 23 = `011101` →
1 + 16 + 2 + 4 = 23. Valores 0, 61, 62 e 63 são "fantasmas": a roleta gira de novo
(honesta, 1/60 por dezena) ou troca para 1, 2, 3 e 4 (viciada, 2/64 para essas).
