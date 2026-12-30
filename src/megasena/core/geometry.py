"""Geometria da matriz cartesiana 6x10 (funções puras, sem UI).

Convenção herdada do app original:
    x = ((n - 1) % 10) + 1        coluna, 1..10 (esquerda -> direita)
    y = ROWS - ((n - 1) // COLS)  linha,  6..1  (topo -> base)
"""

from __future__ import annotations

from collections.abc import Iterable

from .constants import COLS, ROWS, UNIVERSO


def coordenada(n: int) -> tuple[int, int]:
    """(x, y) cartesiano da dezena n."""
    return ((n - 1) % COLS) + 1, ROWS - ((n - 1) // COLS)


def regiao(x: int, y: int) -> str:
    """Rótulo de região: <S|M|I>-<E|C|D>."""
    col = "E" if x <= 3 else "C" if x <= 7 else "D"
    lin = "I" if y <= 2 else "M" if y <= 4 else "S"
    return f"{lin}-{col}"


def quadrante(x: int, y: int) -> int:
    """Quadrante 1..4 (horário a partir do superior direito)."""
    direita = x >= 6
    topo = y >= 4
    if direita and topo:
        return 1
    if not direita and topo:
        return 2
    if not direita and not topo:
        return 3
    return 4


# Tabelas pré-computadas: lookup O(1) nos laços quentes.
COORD = {n: coordenada(n) for n in UNIVERSO}
REGIAO = {n: regiao(*COORD[n]) for n in UNIVERSO}
QUADRANTE = {n: quadrante(*COORD[n]) for n in UNIVERSO}
COLUNA = {n: COORD[n][0] for n in UNIVERSO}
LINHA = {n: COORD[n][1] for n in UNIVERSO}

# As 3 molduras concêntricas da cartela, cada uma cortada em 4 cantos pelos
# eixos da grade (colunas 5|6 e dezenas 30|31): os 12 quadrantes. O nome
# "quadrante" sozinho, acima, continua sendo o dos 4 cantos da regra 4.
MOLDURAS = ("externa", "intermediária", "miolo")
QUADRANTES_12 = tuple(f"{letra}{canto}" for letra in "EIM" for canto in range(1, 5))


def moldura(n: int) -> int:
    """0 = externa (28 dezenas), 1 = intermediária (20), 2 = miolo (12)."""
    linha, coluna = divmod(n - 1, COLS)
    return min(linha, ROWS - 1 - linha, coluna, COLS - 1 - coluna)


def quadrante12(n: int) -> int:
    """Índice 0..11 em `QUADRANTES_12`: moldura e canto (1 = alto esquerdo,
    2 = alto direito, 3 = baixo esquerdo, 4 = baixo direito)."""
    linha, coluna = divmod(n - 1, COLS)
    return moldura(n) * 4 + (linha >= ROWS // 2) * 2 + (coluna >= COLS // 2)


MOLDURA = {n: moldura(n) for n in UNIVERSO}
QUADRANTE_12 = {n: QUADRANTES_12[quadrante12(n)] for n in UNIVERSO}


def quadrantes12_vazios(nums: Iterable[int]) -> int:
    """Quantos dos 12 quadrantes ficam sem nenhuma dezena do jogo."""
    return len(QUADRANTES_12) - len({QUADRANTE_12[n] for n in nums})


def indice_grid(n: int) -> tuple[int, int]:
    """(i, j) da matriz de widgets — linha 0 no topo."""
    x, y = COORD[n]
    return ROWS - y, x - 1
