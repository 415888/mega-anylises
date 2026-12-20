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

# Padrões (impares_sem_primos, pares_sem_primos, primos) aceitos
PADROES_VALIDOS = frozenset(
    {
        (2, 1, 3),
        (1, 2, 3),
        (0, 3, 3),
        (1, 3, 2),
        (2, 3, 1),
        (0, 4, 2),
        (3, 1, 2),
    }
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
