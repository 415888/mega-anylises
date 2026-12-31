"""Sugestões de quadrantes: quais dos 12 quadrantes acender na cartela.

A pessoa diz quantos quadrantes quer ocupar (3 a 6, os que a regra 14 aceita).
O sorteio imita o acaso: cada conjunto de quadrantes sai na proporção dos jogos
que cabem nele, então nenhum jogo é favorecido. As dezenas já marcadas contam,
e as excluídas pela pessoa ficam de fora.
"""

from __future__ import annotations

import random
from collections.abc import Collection, Iterator
from functools import lru_cache
from itertools import combinations
from math import comb

from .constants import DEZENAS_POR_JOGO, UNIVERSO
from .geometry import QUADRANTE_12, QUADRANTES_12

MIN_QUADRANTES, MAX_QUADRANTES = 3, 6
DEZENAS_DO_QUADRANTE = {
    q: tuple(n for n in UNIVERSO if QUADRANTE_12[n] == q) for q in QUADRANTES_12
}


def _divisoes(vagas: list[tuple[int, int]], faltam: int) -> Iterator[tuple[tuple[int, ...], int]]:
    """Como repartir `faltam` dezenas: (quantas em cada quadrante, número de jogos).

    `vagas` traz, por quadrante, (mínimo, dezenas livres).
    """
    if not vagas:
        if faltam == 0:
            yield (), 1
        return
    (minimo, livres), resto = vagas[0], vagas[1:]
    for k in range(minimo, min(livres, faltam) + 1):
        for divisao, jogos in _divisoes(resto, faltam - k):
            yield (k, *divisao), comb(livres, k) * jogos


def _livres(quadrante: str, marcadas: Collection[int], excluidas: Collection[int]) -> list[int]:
    return [n for n in DEZENAS_DO_QUADRANTE[quadrante] if n not in marcadas and n not in excluidas]


def _repartir(quadrantes: Collection[str], marcadas: Collection[int], excluidas: Collection[int] = ()):
    ocupados = {QUADRANTE_12[n] for n in marcadas}
    vagas = [
        (int(q not in ocupados), len(_livres(q, marcadas, excluidas)))
        for q in quadrantes
    ]
    return list(_divisoes(vagas, DEZENAS_POR_JOGO - len(marcadas)))


def contar_jogos(
    quadrantes: Collection[str], marcadas: Collection[int] = (), excluidas: Collection[int] = (),
) -> int:
    """Quantos jogos de 6 têm as marcadas, nenhuma excluída, e ocupam exatamente estes quadrantes."""
    if not {QUADRANTE_12[n] for n in marcadas} <= set(quadrantes):
        return 0
    return sum(jogos for _, jogos in _repartir(quadrantes, marcadas, excluidas))


def conjuntos(
    quantos: int, marcadas: Collection[int] = (), excluidas: Collection[int] = (),
) -> dict[tuple[str, ...], int]:
    """Cada conjunto possível de quadrantes e quantos jogos cabem nele.

    Levanta ValueError, com a explicação, se as marcadas ou as excluídas não permitem nenhum.
    """
    if not MIN_QUADRANTES <= quantos <= MAX_QUADRANTES:
        raise ValueError(f"escolha de {MIN_QUADRANTES} a {MAX_QUADRANTES} quadrantes")
    faltam = DEZENAS_POR_JOGO - len(marcadas)
    if faltam < 1:
        raise ValueError("o jogo já tem 6 dezenas: tire alguma para receber sugestões")
    ocupados = {QUADRANTE_12[n] for n in marcadas}
    if len(ocupados) > quantos:
        raise ValueError(f"suas dezenas já ocupam {len(ocupados)} quadrantes: escolha {len(ocupados)} "
                         "ou mais, ou tire alguma")
    if quantos - len(ocupados) > faltam:
        raise ValueError(f"não dá para ocupar {quantos} quadrantes: {'falta' if faltam == 1 else 'faltam'} "
                         f"só {faltam} {'dezena' if faltam == 1 else 'dezenas'}, e as marcadas estão em "
                         f"{len(ocupados)}")
    saida = dict(_conjuntos(quantos, tuple(sorted(marcadas)), tuple(sorted(excluidas))))
    if not saida:
        raise ValueError(f"com as dezenas excluídas não dá para ocupar {quantos} quadrantes: devolva "
                         "algumas ou escolha outro número de quadrantes")
    return saida


@lru_cache(maxsize=64)
def _conjuntos(
    quantos: int, marcadas: tuple[int, ...], excluidas: tuple[int, ...],
) -> dict[tuple[str, ...], int]:
    ocupados = {QUADRANTE_12[n] for n in marcadas}
    livres = [q for q in QUADRANTES_12 if q not in ocupados]
    saida = {}
    for novos in combinations(livres, quantos - len(ocupados)):
        conjunto = tuple(q for q in QUADRANTES_12 if q in ocupados or q in novos)
        if jogos := contar_jogos(conjunto, marcadas, excluidas):
            saida[conjunto] = jogos
    return saida


def completar(
    quadrantes: Collection[str], marcadas: Collection[int], rng: random.Random,
    excluidas: Collection[int] = (),
) -> list[int]:
    """Completa o jogo ao acaso, ocupando exatamente estes quadrantes (sem olhar as regras)."""
    divisoes = _repartir(quadrantes, marcadas, excluidas)
    if not divisoes and excluidas and _repartir(quadrantes, marcadas):
        raise ValueError("as dezenas excluídas não deixam ocupar os quadrantes acesos: devolva algumas "
                         "ou troque a sugestão")
    if not divisoes or not {QUADRANTE_12[n] for n in marcadas} <= set(quadrantes):
        raise ValueError("as dezenas marcadas não cabem nos quadrantes acesos: tire alguma")
    divisao = rng.choices([d for d, _ in divisoes], [jogos for _, jogos in divisoes])[0]
    jogo = list(marcadas)
    for q, k in zip(quadrantes, divisao):
        jogo += rng.sample(_livres(q, marcadas, excluidas), k)
    return sorted(jogo)
