"""O perfil comum continua valendo? Cobertura real contra a esperada, em blocos de 100 concursos.

Os limites (core/perfil_comum.py) foram escolhidos olhando os concursos até o 3099, então só os
sorteios depois dele servem de teste. A lista de inéditas muda a cada Mega da Virada: cada sorteio
é medido com a lista que valia **antes** dele, e a chance esperada muda junto. O número de sorteios
dentro do perfil num bloco é uma soma de moedas com chances conhecidas (Poisson-binomial), e daí
sai a faixa de 95%.

Um bloco fora da faixa pede conferir os dados primeiro: até 1 em cada 20 blocos honestos cai fora.
Nada disso muda a chance de um jogo ganhar.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..core.constants import UNIVERSO
from ..core.perfil_comum import LIMITES, chance_do_perfil, chances, contar
from ..db import ler_viradas

ULTIMO_VISTO = 3099   # os limites foram escolhidos com os sorteios até aqui
BLOCO = 100
CONFIANCA = 0.95


def faixa_esperada(probs: Sequence[float], confianca: float = CONFIANCA) -> tuple[int, int]:
    """Menor e maior total de sucessos que deixam até (1 - confianca)/2 de cada lado."""
    dist = [1.0]
    for p in probs:
        dist = [a * (1 - p) + b * p for a, b in zip([*dist, 0.0], [0.0, *dist])]
    cauda = (1 - confianca) / 2

    def corte(pesos: Sequence[float]) -> int:
        soma = 0.0
        for k, peso in enumerate(pesos):
            soma += peso
            if soma > cauda:
                return k
        return len(pesos) - 1

    return corte(dist), len(dist) - 1 - corte(dist[::-1])


def acompanhar(banco: str | Path, desde: int = ULTIMO_VISTO, bloco: int = BLOCO) -> dict[str, Any]:
    """Blocos de `bloco` concursos depois do `desde`; o último pode estar incompleto."""
    if bloco < 1:
        raise ValueError("o bloco precisa ter pelo menos 1 concurso")
    viradas = ler_viradas(banco)
    if viradas is None:
        raise ValueError("banco sem alguma Mega da Virada: não dá para saber quais dezenas são inéditas")
    if desde < viradas[0]["concurso"]:
        raise ValueError(f"comece do concurso {viradas[0]['concurso']}, a primeira Mega da Virada, em diante")

    con = sqlite3.connect(f"{Path(banco).resolve().as_uri()}?mode=ro", uri=True)
    try:
        sorteios = con.execute("SELECT numero, d1, d2, d3, d4, d5, d6 FROM concurso"
                               " WHERE numero > ? ORDER BY numero", (desde,)).fetchall()
    finally:
        con.close()

    grupos: dict[int, list[tuple[int, dict[str, bool], dict[str, float]]]] = {}
    for numero, *dezenas in sorteios:
        saiu = {d for v in viradas if v["concurso"] < numero for d in v["dezenas"]}
        ineditas = frozenset(UNIVERSO) - saiu
        contagem = contar(dezenas, ineditas)
        passou = {r: a <= contagem[r] <= b for r, (a, b) in LIMITES.items()}
        chance = {r: sum(chances(ineditas)[r][a:b + 1]) for r, (a, b) in LIMITES.items()}
        passou["perfil"] = all(passou.values())
        chance["perfil"] = chance_do_perfil(ineditas)
        grupos.setdefault((numero - desde - 1) // bloco, []).append((numero, passou, chance))

    blocos = []
    ultimo = sorteios[-1][0] if sorteios else desde
    for i, itens in sorted(grupos.items()):
        de, ate = desde + i * bloco + 1, desde + (i + 1) * bloco
        tem = {n for n, _, _ in itens}
        minimo, maximo = faixa_esperada([c["perfil"] for _, _, c in itens])
        dentro = sum(p["perfil"] for _, p, _ in itens)
        blocos.append({
            "de": de, "ate": ate, "sorteios": len(itens), "completo": len(itens) == bloco,
            "faltando": [n for n in range(de, min(ate, ultimo) + 1) if n not in tem],
            "dentro": dentro,
            "esperado": sum(c["perfil"] for _, _, c in itens),
            "minimo": minimo, "maximo": maximo,
            "na_faixa": minimo <= dentro <= maximo,
            "regras": {r: {"dentro": sum(p[r] for _, p, _ in itens),
                           "esperado": sum(c[r] for _, _, c in itens)} for r in LIMITES},
        })
    completos = sum(b["completo"] for b in blocos)
    return {"desde": desde, "bloco": bloco, "ultimo_concurso": ultimo, "blocos": blocos,
            "completos": completos,
            "fora": sum(b["completo"] and not b["na_faixa"] for b in blocos),
            "proximo_fecha_em": desde + (len(blocos) + (not blocos or blocos[-1]["ate"] <= ultimo)) * bloco,
            "teste_honesto": desde >= ULTIMO_VISTO}
