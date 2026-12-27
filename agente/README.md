# Agente analista-padroes

Ajuda a decidir as regras do projeto. É uma ferramenta de trabalho do projeto Mega-Sena no Claude: não
aparece no app publicado, no site do PC nem na imagem Docker.

**Como chamar:** numa conversa do projeto, "use o analista-padroes e me diga o que decidir", ou leve uma
ideia de regra para ele medir. As instruções dele estão em `.claude/agents/analista-padroes.md` e os números
vêm de `agente/padroes.py`. Ele só lê: não muda regras, código nem banco.

**Os sorteios têm padrão?** Quinze características contra históricos simulados. O p corrigido usa o menor
p de cada simulação (Westfall-Young). Abaixo de 0,05 é "consistente" se cada metade do histórico também
mostra o desvio e "investigar" se não; entre 0,05 e 0,10 é "limítrofe".

**A regra muda o prêmio?** Quina e quadra dividem um valor fixo entre os ganhadores. Com a arrecadação e o
preço da aposta (conhecido desde o concurso 2209), dá para comparar os ganhadores de cada concurso com o
que haveria se todos jogassem ao acaso. A regra "metade menos procurada" aprende o peso de cada dezena
pelos ganhadores da quadra e é testada só em concursos posteriores aos do aprendizado.

## Primeira rodada (3.099 concursos; prêmio em 891, do 2209 ao 3099)

* **Sorteios:** nenhuma das 15 características passa da correção. A frequência das dezenas fica no limite
  (p corrigido 0,06 com 5.000 simulações). Na etapa 2 do
  [roadmap de inferência](../docs/ROADMAP-INFERENCIA.md) ela era rejeitada (Holm 0,022) porque a família tinha 8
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
