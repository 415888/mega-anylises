"""Etapa 1 — hipóteses: o que cada teste pergunta e o que o acaso prevê.

Todos os testes do roadmap partem da mesma hipótese nula:

    H0: cada concurso sorteia 6 dezenas distintas de 1..60, todas as
        C(60,6) = 50.063.860 combinações com a mesma chance, e um concurso
        não depende dos anteriores.

Sob H0 várias quantidades têm distribuição EXATA conhecida (hipergeométrica,
geométrica, soma sem reposição). Elas ficam aqui como referência: as etapas
seguintes comparam o histórico real com estes números — por fórmula quando
existe, por Monte Carlo quando não existe.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import comb
from typing import Any

from ..core.constants import DEZENAS_POR_JOGO, PRIMOS

N = 60  # universo
K = DEZENAS_POR_JOGO  # dezenas por concurso
P_DEZENA = K / N  # chance de uma dezena sair num concurso

def hipergeometrica(sucessos: int, total: int = N, sorteadas: int = K) -> list[float]:
    """P(k marcadas entre as `sorteadas`), k = 0..sorteadas, sem reposição."""
    base = comb(total, sorteadas)
    return [
        comb(sucessos, k) * comb(total - sucessos, sorteadas - k) / base
        for k in range(sorteadas + 1)
    ]


@dataclass(frozen=True)
class Hipotese:
    codigo: str
    etapa: int
    nome: str
    h0: str
    h1: str
    estatistica: str
    distribuicao_nula: str
    metodo: str  # "exato", "monte carlo" ou "exato + monte carlo"


HIPOTESES: tuple[Hipotese, ...] = (
    Hipotese(
        "frequencia", 2, "Frequência das dezenas",
        "todas as dezenas saem com a mesma chance (6/60 por concurso)",
        "alguma dezena sai mais ou menos que o acaso explica",
        "qui-quadrado das 60 frequências contra 6n/60",
        "qui-quadrado com 59 g.l. (aproximado); sob H0 exato só por simulação, "
        "porque as 6 dezenas de um concurso não são independentes",
        "monte carlo",
    ),
    Hipotese(
        "pares", 2, "Quantidade de pares por concurso",
        "o número de pares segue a hipergeométrica (30 pares em 60, 6 sorteadas)",
        "há excesso ou falta de concursos com certa quantidade de pares",
        "qui-quadrado das contagens 0..6 pares",
        "Hipergeométrica(N=60, K=30, n=6)",
        "exato + monte carlo",
    ),
    Hipotese(
        "primos", 2, "Quantidade de primos por concurso",
        "o número de primos segue a hipergeométrica (17 primos em 60)",
        "primos saem mais ou menos do que o acaso prevê",
        "qui-quadrado das contagens 0..6 primos",
        "Hipergeométrica(N=60, K=17, n=6)",
        "exato + monte carlo",
    ),
    Hipotese(
        "soma", 2, "Soma das 6 dezenas",
        "a soma tem média 183 e desvio-padrão 40,58",
        "a soma está deslocada ou mais/menos espalhada",
        "média e variância das somas observadas",
        "soma de amostra sem reposição de 1..60 (aprox. normal pelo TLC)",
        "exato + monte carlo",
    ),
    Hipotese(
        "atrasos", 2, "Intervalo entre aparições de uma dezena",
        "o intervalo segue a geométrica com p = 0,1 (média de 10 concursos)",
        "dezenas 'voltam' mais cedo ou mais tarde que o acaso",
        "qui-quadrado dos intervalos agrupados",
        "Geométrica(p=0,1)",
        "exato + monte carlo",
    ),
    Hipotese(
        "repeticao", 2, "Dezenas repetidas do concurso anterior",
        "o concurso não depende do anterior: repetições seguem a hipergeométrica (6 em 60)",
        "há memória entre concursos",
        "média de dezenas repetidas do concurso anterior",
        "Hipergeométrica(N=60, K=6, n=6), média 0,6",
        "exato + monte carlo",
    ),
    Hipotese(
        "sequencias", 2, "Sequências acima/abaixo da mediana (runs)",
        "a ordem dos concursos é aleatória",
        "há tendência ou alternância (dependência no tempo)",
        "número de sequências da soma acima/abaixo de 183",
        "teste de Wald-Wolfowitz",
        "exato + monte carlo",
    ),
    Hipotese(
        "consecutivos", 2, "Concursos com dezenas seguidas",
        "a proporção de concursos com ao menos um par seguido (ex.: 14-15) é 42,1%",
        "dezenas seguidas saem mais ou menos que o acaso",
        "número de concursos com dezenas seguidas",
        "Binomial(n, 0,421)",
        "exato",
    ),
    Hipotese(
        "estrategia", 4, "Estratégia contra o acaso (backtest)",
        "a estratégia acerta, em média, o mesmo que jogos aleatórios (0,6 por jogo)",
        "a estratégia acerta mais do que o acaso",
        "total de acertos nos concursos testados",
        "distribuição dos acertos de carteiras aleatórias simuladas",
        "monte carlo",
    ),
    Hipotese(
        "qmaternion", 5, "Cartões X1..X6 do estudo Qmaternion",
        "a quantidade de dezenas sorteadas em cada cartão Xi (Q = 32X1 + X2 + 16X3 + "
        "2X4 + 8X5 + 4X6) e a paridade dessa quantidade seguem a hipergeométrica",
        "algum cartão recebe mais/menos dezenas, ou paridade diferente, do que o acaso",
        "qui-quadrado da contagem por cartão; binomial da paridade (produto de Walsh)",
        "Hipergeométrica(N=60, K=|Xi|, n=6)",
        "exato + monte carlo",
    ),
)


def valores_esperados(n_concursos: int) -> dict[str, Any]:
    """O que o acaso prevê (sob H0) para uma amostra de `n_concursos`."""
    var_soma = K * (N**2 - 1) / 12 * (N - K) / (N - 1)
    p_consecutivo = 1 - comb(N - K + 1, K) / comb(N, K)
    return {
        "n_concursos": n_concursos,
        "frequencia_por_dezena": n_concursos * P_DEZENA,
        "desvio_frequencia": (n_concursos * P_DEZENA * (1 - P_DEZENA)) ** 0.5,
        "pares": hipergeometrica(30),
        "primos": hipergeometrica(len(PRIMOS)),
        "soma_media": K * (N + 1) / 2,
        "soma_desvio": var_soma**0.5,
        "intervalo_medio": 1 / P_DEZENA,
        "repeticao_media": K * K / N,
        "acertos_por_jogo": K * K / N,
        "prob_consecutivos": p_consecutivo,
    }
