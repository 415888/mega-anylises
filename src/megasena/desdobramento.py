"""Desdobramento: de 7 a 20 dezenas marcadas para todas as apostas de 6 que elas formam.

São C(n,6) apostas diferentes, então o custo é C(n,6) vezes o preço da aposta simples e a
chance de sena é exatamente C(n,6) em C(60,6): custo e chance crescem na mesma proporção.
Marcar as n dezenas num bilhete só custa e vale o mesmo que fazer as apostas uma a uma.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from itertools import combinations, islice
from math import comb
from pathlib import Path
from typing import Any

from .core.constants import N_MAX, N_MIN

MIN_DEZENAS, MAX_DEZENAS = 7, 20


def preco_atual(banco: str | Path) -> float | None:
    """Preço da aposta de 6 dezenas mais recente do banco; None se não houver."""
    if not Path(banco).exists():
        return None
    con = sqlite3.connect(f"{Path(banco).resolve().as_uri()}?mode=ro", uri=True)
    try:
        linha = con.execute("SELECT valor FROM preco_aposta ORDER BY a_partir_de DESC LIMIT 1").fetchone()
    except sqlite3.OperationalError:   # banco sem a tabela
        return None
    finally:
        con.close()
    return linha[0] if linha else None


def desdobrar(dezenas: Sequence[int], preco: float | None, inicio: int = 0, quantos: int = 50) -> dict[str, Any]:
    """Contas do desdobramento e um trecho da lista de apostas, em ordem crescente."""
    nums = sorted(set(dezenas))
    if len(nums) != len(dezenas):
        raise ValueError("dezenas repetidas")
    if not MIN_DEZENAS <= len(nums) <= MAX_DEZENAS:
        raise ValueError(f"marque de {MIN_DEZENAS} a {MAX_DEZENAS} dezenas")
    if nums[0] < N_MIN or nums[-1] > N_MAX:
        raise ValueError(f"dezenas fora de {N_MIN}..{N_MAX}")
    apostas, total = comb(len(nums), 6), comb(N_MAX, 6)
    return {
        "dezenas": nums,
        "apostas": apostas,
        "preco": preco,
        "custo": None if preco is None else round(apostas * preco, 2),
        "combinacoes": total,
        "chance": apostas / total,
        "um_em": total / apostas,
        "inicio": inicio,
        "jogos": [list(c) for c in islice(combinations(nums, 6), inicio, inicio + quantos)],
    }
