"""Séries históricas e conjuntos derivados.

Isolado das regras para que atualizar dados (ex.: frequências de um novo ano)
não exija tocar na lógica de validação.
"""

from __future__ import annotations

from .constants import UNIVERSO

# ---------------------------------------------------------------------------
# Conjuntos "internos"
# ---------------------------------------------------------------------------
DEZ_NAO_CAIU = frozenset(
    {
        2, 3, 7, 12, 14, 16, 18, 19, 22, 26, 27, 28, 29, 32, 33, 34, 35, 36,
        40, 41, 43, 46, 55, 56, 57, 59,
    }
)

# Dezenas que nunca saíram na Mega da Virada, edições 2009 a 2025. É só a
# reserva para quando não há banco: com ele, o motor recalcula a cada edição
# (ver MegaSenaEngine.sincronizar_virada).
VIRADA_NAO_CAIU = frozenset({7, 8, 26, 28, 39, 44, 54, 60})

MAIS_12M_POR_MES = {
    "JAN": {15, 19, 39, 46},
    "FEV": {1, 2, 13, 15, 21, 38, 54, 58, 59},
    "MAR": {1, 4, 36, 40},
    "ABR": {2, 5, 31, 43, 53, 56},
    "MAI": {2, 5, 15, 17, 51},
    "JUN1": {4, 5, 15, 34},
    "JUN2": {15, 19, 24, 36, 40, 54, 56},
    "AGO": {20, 28, 33, 37, 38, 42, 44, 46, 52},
    "SET": {11, 16, 27, 31, 41},
    "OUT": {4, 12, 14, 23, 27, 36, 40, 48},
    "NOV": {7, 8, 9, 15, 30, 33},
    "DEZ": {4, 37, 49, 54},
}

MENOS_12M_POR_MES = {
    "JAN": {1, 2, 3, 9, 16, 23, 34, 35, 41, 52, 57, 59},
    "FEV": {14, 17, 19, 23, 26, 29, 30, 31, 33, 35, 40, 41, 42, 49, 53},
    "MAR": {2, 11, 13, 15, 18, 19, 21, 22, 23, 26, 28, 38, 41, 44, 45},
    "ABR": {7, 8, 9, 11, 20, 21, 32, 33, 34, 36, 39, 40, 42, 45, 46, 47, 52,
            57, 58, 59, 60},
    "MAI": {3, 11, 16, 29, 33, 35, 37, 42, 43, 45, 49, 50, 54, 55, 58, 59},
    "JUN1": {1, 2, 7, 10, 12, 18, 21, 22, 24, 25, 26, 28, 30, 36, 41, 42, 44,
             50, 58, 59, 60},
    "JUN2": {4, 6, 7, 8, 12, 17, 22, 33, 38, 42, 47, 58},
    "AGO": {3, 5, 7, 11, 13, 15, 19, 25, 29, 31, 34, 39, 40, 58},
    "SET": {1, 2, 7, 13, 20, 22, 24, 30, 33, 39, 43, 44, 49, 50},
    "OUT": {2, 5, 6, 15, 16, 20, 21, 28, 31, 37, 38, 43, 44, 47, 60},
    "NOV": {5, 6, 11, 16, 19, 20, 21, 24, 25, 41, 43, 45, 47, 50, 55, 58},
    "DEZ": {2, 3, 7, 12, 14, 16, 18, 19, 22, 26, 27, 28, 29, 32, 33, 34, 35,
            36, 40, 41, 43, 46, 55, 56, 57, 59},
}

SET_MAIS12 = frozenset().union(*MAIS_12M_POR_MES.values())
SET_MENOS12 = frozenset().union(*MENOS_12M_POR_MES.values())

# ---------------------------------------------------------------------------
# Frequências observadas
# ---------------------------------------------------------------------------
FREQ_2025 = {
    15: 24, 54: 23, 4: 20,
    5: 19, 27: 19, 37: 19, 38: 19, 56: 19,
    39: 17, 40: 17, 51: 17, 53: 17,
    1: 16, 8: 16, 9: 16, 10: 16, 17: 16, 19: 16, 24: 16, 36: 16, 48: 16,
    52: 16, 55: 16,
    2: 15, 11: 15, 13: 15, 30: 15, 31: 15, 34: 15, 46: 15,
    14: 14, 32: 14, 49: 14, 50: 14, 60: 14,
    12: 13, 16: 13, 25: 13, 43: 13,
    6: 12, 18: 12, 35: 12, 42: 12, 44: 12, 47: 12, 57: 12,
    3: 11, 20: 11, 21: 11, 22: 11, 23: 11, 28: 11, 29: 11, 45: 11, 59: 11,
    7: 10, 33: 10, 58: 10,
    26: 9, 41: 9,
}


def build_rank_sets(freq: dict[int, int]):
    """Retorna (top4, top10, bottom4, bottom10) ordenados por frequência."""
    ordenado = sorted(freq.items(), key=lambda kv: kv[1], reverse=True)
    nums = [n for n, _ in ordenado]
    return (
        frozenset(nums[:4]),
        frozenset(nums[:10]),
        frozenset(nums[-4:]),
        frozenset(nums[-10:]),
    )


def pesos_por_frequencia(freq: dict[int, int]) -> dict[int, float]:
    """Normaliza frequências em pesos centrados na média, escala min-max."""
    vals = list(freq.values())
    fmin, fmax = min(vals), max(vals)
    media = sum(vals) / len(vals)
    denom = (fmax - fmin) or 1.0
    return {n: (freq.get(n, fmin) - media) / denom for n in UNIVERSO}


TOP4, TOP10, BOT4, BOT10 = build_rank_sets(FREQ_2025)
PESOS_FREQ = pesos_por_frequencia(FREQ_2025)
