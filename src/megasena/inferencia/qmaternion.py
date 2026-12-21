"""Etapa 5 — o estudo Qmaternion contra o acaso.

O estudo escreve cada dezena n (1..60) como

    Q = 32·X1 + 1·X2 + 16·X3 + 2·X4 + 8·X5 + 4·X6,   Xi ∈ {0, 1}

onde Xi é o bit de peso ci de n. Cada "cartão" Xi é o conjunto das dezenas
com Xi = 1 (o truque dos cartões mágicos: quem diz em quais cartões o número
está entrega a soma dos menores números desses cartões, que é o próprio n).
Na base de Walsh-Hadamard, Yi = (−1)^Xi = 1 − 2·Xi.

Duas consequências importantes antes de testar:

* **Q é uma troca de nome.** Q(X1..X6) = n é uma bijeção: a distribuição
  conjunta dos bits de uma dezena é a própria frequência das dezenas (Etapa 2),
  e "Q do concurso" (somando as 6 dezenas) é a soma (Etapa 2). Testar isso de
  novo não traz informação.
* **O que é novo** é olhar cada cartão como um grupo: quantas das 6 dezenas
  caem no cartão Xi (contagem) e se essa contagem é par ou ímpar (o produto
  de Walsh Y1·...·Y6 do cartão). Sob H0 as duas têm distribuição exata
  (hipergeométrica). X2 = ímpares, então a contagem dele repete o teste de
  pares; ele fica na tabela para completar os seis cartões.
"""

from __future__ import annotations

from math import comb
from typing import Callable

import numpy as np
from scipy import stats

from .dados import AmostraSorteios
from .hipoteses import K, N, hipergeometrica
from .testes import ResultadoTeste, _teste_marcadas, holm

PESOS = (32, 1, 16, 2, 8, 4)  # c1..c6, na ordem do estudo original


def bits(n: int) -> tuple[int, ...]:
    """(X1..X6) da dezena n."""
    return tuple((n // w) % 2 for w in PESOS)


def q(x: tuple[int, ...] | list[int], b0: int = 0) -> int:
    """Q = b0 + Σ ci·Xi."""
    return b0 + sum(c * xi for c, xi in zip(PESOS, x))


def q_walsh(y: tuple[int, ...] | list[int]) -> float:
    """A mesma Q na base de Walsh-Hadamard: a0 + Σ ai·Yi, a0 = Σci/2, ai = −ci/2."""
    return sum(PESOS) / 2 + sum(-c / 2 * yi for c, yi in zip(PESOS, y))


def cartoes() -> dict[int, tuple[int, ...]]:
    """Cartão Xi: as dezenas de 1..60 com o bit Xi ligado."""
    return {i + 1: tuple(n for n in range(1, N + 1) if bits(n)[i]) for i in range(len(PESOS))}


def adivinhar(cartoes_marcados: list[int]) -> int:
    """O "adivinhador": a dezena é a soma dos menores números dos cartões marcados."""
    tab = cartoes()
    if not cartoes_marcados:
        raise ValueError("marque ao menos um cartão (1 a 6)")
    if any(c not in tab for c in cartoes_marcados):
        raise ValueError("os cartões vão de 1 a 6")
    n = sum(tab[c][0] for c in set(cartoes_marcados))
    if not 1 <= n <= N:
        raise ValueError(f"nenhuma dezena de 1 a 60 está exatamente nesses cartões (daria {n})")
    return n


# ---------------------------------------------------------------------------
# testes por cartão
# ---------------------------------------------------------------------------
def _p_par(tamanho: int) -> float:
    pmf = hipergeometrica(tamanho)
    return float(sum(pmf[0::2]))


def teste_contagem_cartao(i: int) -> Callable[[AmostraSorteios], ResultadoTeste]:
    cartao = set(cartoes()[i])

    def teste(a: AmostraSorteios) -> ResultadoTeste:
        r = _teste_marcadas(a, f"cartao_X{i}", f"Contagem no cartão X{i} (peso {PESOS[i - 1]})",
                            cartao)
        return r

    return teste


def teste_paridade_cartao(i: int) -> Callable[[AmostraSorteios], ResultadoTeste]:
    cartao = np.array(cartoes()[i])
    p0 = _p_par(len(cartao))

    def teste(a: AmostraSorteios) -> ResultadoTeste:
        n = len(a)
        pares = int((np.isin(a.dezenas, cartao).sum(axis=1) % 2 == 0).sum())
        r = stats.binomtest(pares, n, p0)
        return ResultadoTeste(
            f"paridade_X{i}", f"Paridade de Walsh no cartão X{i}",
            pares / n if n else float("nan"), float(r.pvalue), "binomial exato",
            observado={"concursos_pares": pares, "proporcao": pares / n if n else float("nan")},
            esperado={"proporcao": p0, "concursos_pares": p0 * n},
            resumo=f"{100 * pares / n:.1f}% dos concursos com Y1·…·Y6 = +1 (acaso: {100 * p0:.1f}%)",
        )

    return teste


TESTES_QMATERNION: dict[str, Callable[[AmostraSorteios], ResultadoTeste]] = {
    **{f"cartao_X{i}": teste_contagem_cartao(i) for i in range(1, 7)},
    **{f"paridade_X{i}": teste_paridade_cartao(i) for i in range(1, 7)},
}


def bateria_qmaternion(a: AmostraSorteios) -> list[ResultadoTeste]:
    resultados = [f(a) for f in TESTES_QMATERNION.values()]
    for r, p in zip(resultados, holm([r.p_valor for r in resultados])):
        r.p_holm = p
    return resultados


def verificar_reconstrucao() -> int:
    """Quantas dezenas a fórmula NÃO reconstrói (deve ser 0) nas duas bases."""
    erros = 0
    for n in range(1, N + 1):
        x = bits(n)
        y = tuple(1 - 2 * xi for xi in x)
        erros += (q(x) != n) + (abs(q_walsh(y) - n) > 1e-12)
    return erros


def tamanho_cartoes() -> dict[int, int]:
    return {i: len(c) for i, c in cartoes().items()}


def p_pelo_menos_um_no_cartao(i: int) -> float:
    t = len(cartoes()[i])
    return 1 - comb(N - t, K) / comb(N, K)
