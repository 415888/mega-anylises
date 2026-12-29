"""Perfil comum: como costuma ser um jogo de 6 dezenas tirado ao acaso.

Três contagens do jogo e os limites que quase todo sorteio respeita:

* **faixas**: em quantas faixas de dez (01-10, 11-20 … 51-60) ele cai, 3 a 5;
* **primos**: até 3;
* **ineditas**: dezenas que nunca saíram na Mega da Virada, até 2.

As porcentagens são exatas, contadas sobre as 50.063.860 combinações. Estar no
perfil não muda a chance de ganhar: todo jogo tem 1 em 50.063.860.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from functools import lru_cache
from math import comb
from typing import Any

from .constants import COLS, DEZENAS_POR_JOGO, PRIMOS, TOTAL_COMBINACOES, UNIVERSO

LIMITES: dict[str, tuple[int, int]] = {"faixas": (3, 5), "primos": (0, 3), "ineditas": (0, 2)}
NOMES: dict[str, str] = {
    "faixas": "Faixas (linhas da cartela)",
    "primos": "Números primos",
    "ineditas": "Inéditas da Virada (★)",
}


def contar(nums: Iterable[int], virada: frozenset[int]) -> dict[str, int]:
    nums = list(nums)
    return {
        "faixas": len({(n - 1) // COLS for n in nums}),
        "primos": sum(n in PRIMOS for n in nums),
        "ineditas": sum(n in virada for n in nums),
    }


def no_perfil(nums: Iterable[int], virada: frozenset[int]) -> bool:
    c = contar(nums, virada)
    return all(a <= c[k] <= b for k, (a, b) in LIMITES.items())


@lru_cache(maxsize=8)
def _combinacoes(virada: frozenset[int]) -> Counter[tuple[int, int, int]]:
    """Quantas combinações há para cada (faixas, primos, inéditas), uma faixa de dez por vez."""
    estados: Counter[tuple[int, int, int, int]] = Counter({(0, 0, 0, 0): 1})
    for inicio in range(0, len(UNIVERSO), COLS):
        faixa = UNIVERSO[inicio:inicio + COLS]
        grupos = Counter((n in PRIMOS, n in virada) for n in faixa)
        # maneiras de tirar k dezenas desta faixa, com p primos e v inéditas
        tiradas: Counter[tuple[int, int, int]] = Counter({(0, 0, 0): 1})
        for (primo, inedita), tamanho in grupos.items():
            novo: Counter[tuple[int, int, int]] = Counter()
            for (k, p, v), vezes in tiradas.items():
                for q in range(min(tamanho, DEZENAS_POR_JOGO - k) + 1):
                    novo[k + q, p + q * primo, v + q * inedita] += vezes * comb(tamanho, q)
            tiradas = novo
        proximo: Counter[tuple[int, int, int, int]] = Counter()
        for (t, f, p, v), vezes in estados.items():
            for (k, dp, dv), maneiras in tiradas.items():
                if t + k <= DEZENAS_POR_JOGO:
                    proximo[t + k, f + (k > 0), p + dp, v + dv] += vezes * maneiras
        estados = proximo
    return Counter({(f, p, v): n for (t, f, p, v), n in estados.items() if t == DEZENAS_POR_JOGO})


@lru_cache(maxsize=8)
def chances(virada: frozenset[int]) -> dict[str, tuple[float, ...]]:
    """Chance exata (0 a 1) de um sorteio ter 0, 1 … 6 em cada contagem."""
    saida = {}
    for i, chave in enumerate(LIMITES):
        vezes = [0] * (DEZENAS_POR_JOGO + 1)
        for contagem, n in _combinacoes(virada).items():
            vezes[contagem[i]] += n
        saida[chave] = tuple(n / TOTAL_COMBINACOES for n in vezes)
    return saida


@lru_cache(maxsize=8)
def chance_do_perfil(virada: frozenset[int]) -> float:
    """Chance exata (0 a 1) de um sorteio respeitar os três limites juntos."""
    limites = tuple(LIMITES.values())
    dentro = sum(
        n for contagem, n in _combinacoes(virada).items()
        if all(a <= c <= b for c, (a, b) in zip(contagem, limites))
    )
    return dentro / TOTAL_COMBINACOES


def avaliar(nums: Iterable[int], virada: frozenset[int]) -> dict[str, Any]:
    """O perfil de um jogo, pronto para as telas mostrarem."""
    contagens = contar(nums, virada)
    itens = []
    for chave, (minimo, maximo) in LIMITES.items():
        qtd = contagens[chave]
        itens.append({
            "id": chave,
            "nome": NOMES[chave],
            "qtd": qtd,
            "comum": f"{minimo} a {maximo}" if minimo else f"até {maximo}",
            "chance": chances(virada)[chave][qtd],
            "dentro": minimo <= qtd <= maximo,
        })
    return {"dentro": all(i["dentro"] for i in itens), "itens": itens}
