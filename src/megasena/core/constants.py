"""Constantes estruturais do domínio Mega-Sena.

Nenhuma dependência de UI ou de bibliotecas científicas: este módulo é
importável por qualquer camada (GUI, CLI, testes, backends nativos).
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Universo
# ---------------------------------------------------------------------------
N_MIN = 1
N_MAX = 60
UNIVERSO = tuple(range(N_MIN, N_MAX + 1))
DEZENAS_POR_JOGO = 6

# Matriz cartesiana usada pela interface e pelas regras geométricas
ROWS = 6
COLS = 10

# ---------------------------------------------------------------------------
# Classificação numérica
# ---------------------------------------------------------------------------
PRIMOS = frozenset(
    {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59}
)

IMPARES_PUROS = frozenset(n for n in UNIVERSO if n % 2 == 1 and n not in PRIMOS)
PARES_PUROS = frozenset(n for n in UNIVERSO if n % 2 == 0 and n not in PRIMOS)

# Quantas vezes cada padrão (impares_sem_primos, pares_sem_primos, primos)
# saiu nos sorteios reais, do concurso 1 (11/03/1996) ao 3099 (15/12/2026).
# As 28 combinações que somam 6 já saíram; o acaso explica a distribuição
# (qui-quadrado = 24,6 com 24 g.l., p = 0,43).
PADROES_HISTORICO = {
    (1, 3, 2): 401, (1, 4, 1): 362, (2, 3, 1): 349, (2, 2, 2): 315,
    (1, 2, 3): 236, (0, 4, 2): 230, (0, 3, 3): 144, (3, 2, 1): 138,
    (0, 5, 1): 138, (2, 4, 0): 126, (2, 1, 3): 118, (1, 5, 0): 106,
    (3, 1, 2): 85, (3, 3, 0): 70, (0, 2, 4): 68, (1, 1, 4): 66,
    (0, 6, 0): 30, (4, 1, 1): 28, (3, 0, 3): 23, (4, 2, 0): 21,
    (0, 1, 5): 13, (2, 0, 4): 8, (4, 0, 2): 8, (1, 0, 5): 8,
    (5, 1, 0): 5, (5, 0, 1): 1, (0, 0, 6): 1, (6, 0, 0): 1,
}

TOTAL_SORTEIOS_HISTORICO = sum(PADROES_HISTORICO.values())  # 3099

# Padrões aceitos: os que saíram em mais de 1% dos sorteios reais.
# São 16 padrões, que cobrem 95,3% dos concursos (2.952 de 3.099).
PERCENTUAL_MINIMO_PADRAO = 1.0
PADROES_VALIDOS = frozenset(
    p
    for p, vezes in PADROES_HISTORICO.items()
    if 100 * vezes / TOTAL_SORTEIOS_HISTORICO > PERCENTUAL_MINIMO_PADRAO
)

# ---------------------------------------------------------------------------
# Pesos regionais (linha S/M/I x coluna E/C/D)
# ---------------------------------------------------------------------------
PESO_REGIAO = {
    "S-E": 1.0, "S-C": 1.3, "S-D": 1.0,
    "M-E": 1.2, "M-C": 1.5, "M-D": 1.1,
    "I-E": 0.9, "I-C": 1.0, "I-D": 0.8,
}

SCORE_REGIONAL_MINIMO = 6.20  # Virada 2024 (01 17 19 29 50 57) soma 6,20

# Folga na comparação do score (igual em Python, C++ e Julia): evita que a
# ordem da soma em ponto flutuante decida um jogo que cai exatamente no limite.
TOLERANCIA_SCORE = 1e-9

# ---------------------------------------------------------------------------
# Probabilidades exatas (C(60,6))
# ---------------------------------------------------------------------------
TOTAL_COMBINACOES = 50_063_860
