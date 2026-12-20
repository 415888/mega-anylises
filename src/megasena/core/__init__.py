"""Núcleo de domínio — puro, sem UI e sem dependências científicas."""

from .constants import (
    DEZENAS_POR_JOGO,
    N_MAX,
    N_MIN,
    PADROES_HISTORICO,
    PADROES_VALIDOS,
    PRIMOS,
    TOTAL_COMBINACOES,
    UNIVERSO,
)
from .models import Jogo, JogoPontuado, ResultadoBusca, Validacao
from .repository import JogoRepository
from .rules import RULESET_PADRAO, RuleSet, contar_grupos, score_regional, validar
from .scoring import SCORE_PADRAO, ScoreConfig, perfil, score_heuristico

__all__ = [
    "DEZENAS_POR_JOGO",
    "N_MAX",
    "N_MIN",
    "PADROES_HISTORICO",
    "PADROES_VALIDOS",
    "PRIMOS",
    "TOTAL_COMBINACOES",
    "UNIVERSO",
    "Jogo",
    "JogoPontuado",
    "ResultadoBusca",
    "Validacao",
    "JogoRepository",
    "RULESET_PADRAO",
    "RuleSet",
    "contar_grupos",
    "score_regional",
    "validar",
    "SCORE_PADRAO",
    "ScoreConfig",
    "perfil",
    "score_heuristico",
]
