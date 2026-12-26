"""Jogos aprovados com o "score da análise" acima de um mínimo (painel do administrador).

É o mesmo score de Jogar e de Buscar (core/scoring.py). Fora o desconto de quem leva
3 ou mais das 4 mais frequentes, ele é a soma de uma nota por dezena. Isso dá um teto
para qualquer jogo e permite achar os maiores sem percorrer as 50 milhões de combinações.
"""

from __future__ import annotations

from math import erfc, sqrt
from typing import Any

import numpy as np

from .core.constants import PESO_REGIAO, UNIVERSO
from .core.geometry import REGIAO
from .core.models import JogoPontuado
from .engine import MegaSenaEngine
from .inferencia.dados import AmostraSorteios
from .inferencia.hipoteses import K, N
from .inferencia.montecarlo import simular_matriz

TOTAL_JOGOS = 50_063_860            # C(60, 6)
AMOSTRA = 20_000                    # jogos ao acaso para estimar quantos passam do mínimo
MAX_SORTEIOS = 300_000              # limite ao procurar jogos variados
LOTE = 20_000
# As tabelas do score usam sorteios de 2025 em diante: só os anteriores servem de teste.
FIM_DO_TESTE = "2025-01-01"


def notas(motor: MegaSenaEngine) -> np.ndarray:
    """Quanto cada dezena soma ao score (índice 0 = dezena 01)."""
    return np.array([motor.pontuar([n], PESO_REGIAO[REGIAO[n]]) for n in UNIVERSO])


def _avaliar(motor: MegaSenaEngine, jogo: np.ndarray, minimo: float) -> JogoPontuado | None:
    nums = tuple(int(n) for n in jogo)
    v = motor.validar(nums)
    if not v.ok:
        return None
    score = motor.pontuar(nums, v.score_regional)
    return JogoPontuado(nums, score, v.score_regional) if score > minimo else None


def _acima(motor: MegaSenaEngine, jogos: np.ndarray, minimo: float, nota: np.ndarray) -> list[JogoPontuado]:
    """Os jogos aprovados e acima do mínimo; o teto descarta os outros sem validar um a um."""
    teto = nota[jogos - 1].sum(axis=1)
    achados = (_avaliar(motor, j, minimo) for j in jogos[teto > minimo - 1e-9])
    return [j for j in achados if j]


def maiores(motor: MegaSenaEngine, quantos: int, minimo: float) -> list[JogoPontuado]:
    """Os `quantos` maiores scores entre todas as combinações, em ordem."""
    nota = notas(motor)
    ordem = np.argsort(-nota, kind="stable")
    cinco = nota[ordem[:K - 1]].sum()
    tam = 16
    while True:
        top = motor.combinacoes([int(i) + 1 for i in ordem[:tam]], top_k=quantos, excluir_salvos=False).top
        # Um jogo com dezena de fora soma no máximo as 5 maiores notas mais a primeira de fora.
        if tam >= N or (len(top) == quantos and cinco + nota[ordem[tam]] < top[-1].score_analise - 1e-6) \
                or cinco + nota[ordem[tam]] <= minimo:
            return [j for j in top if j.score_analise > minimo]
        tam += 2


def variados(motor: MegaSenaEngine, quantos: int, minimo: float, rng: np.random.Generator) -> list[JogoPontuado]:
    """Jogos ao acaso entre os que passam do mínimo. Com mínimo muito alto pode achar menos."""
    nota, achados = notas(motor), {}
    for _ in range(MAX_SORTEIOS // LOTE):
        for j in _acima(motor, simular_matriz(LOTE, rng), minimo, nota):
            achados.setdefault(j.numeros, j)
            if len(achados) == quantos:
                break
        if len(achados) >= quantos:
            break
    return sorted(achados.values(), key=lambda j: (-j.score_analise, j.numeros))


def contra_o_acaso(motor: MegaSenaEngine, amostra: AmostraSorteios | None, minimo: float,
                   seed: int = 42) -> dict[str, Any]:
    """Que parte das combinações passa do filtro, e se os sorteios reais passam mais que ela."""
    nota = notas(motor)
    acaso = len(_acima(motor, simular_matriz(AMOSTRA, np.random.default_rng(seed)), minimo, nota))
    saida: dict[str, Any] = {"parcela": acaso / AMOSTRA, "combinacoes": round(acaso / AMOSTRA * TOTAL_JOGOS),
                             "historico": None}
    if amostra is None:
        return saida
    reais = amostra.dezenas[np.array(amostra.datas) < FIM_DO_TESTE]
    n = len(reais)
    if n:
        passaram = len(_acima(motor, reais, minimo, nota))
        juntos = (acaso + passaram) / (AMOSTRA + n)
        # Com poucos casos esperados a aproximação normal não vale: fica sem p.
        vale = n * min(juntos, 1 - juntos) >= 5
        erro = sqrt(juntos * (1 - juntos) * (1 / AMOSTRA + 1 / n))
        z = abs(passaram / n - acaso / AMOSTRA) / erro if vale else 0.0
        saida["historico"] = {"sorteios": n, "passaram": passaram, "parcela": passaram / n,
                              "p": erfc(z / sqrt(2)) if vale else None}
    return saida
