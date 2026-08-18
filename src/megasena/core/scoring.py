"""Score heurístico de um jogo aprovado.

score = w_reg * score_regional
      + w_hist * Σ peso_frequencia(n)
      + bônus/penalidades por pertencimento a conjuntos históricos
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Iterable

from . import historical as hist
from .rules import RULESET_PADRAO, RuleSet


@dataclass(frozen=True)
class ScoreConfig:
    """Coeficientes da heurística. Alterar aqui muda o ranking em todo o app."""

    w_reg: float = 1.0
    w_hist: float = 0.8
    b_dez: float = 0.35
    b_virada: float = 0.55
    b_menos12: float = 0.25
    p_mais12: float = 0.20
    b_top4: float = 0.30
    b_bot4: float = 0.30
    b_top10: float = 0.10
    b_bot10: float = 0.10
    p_top4_excesso: float = 0.10
    top4_limite: int = 3

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


SCORE_PADRAO = ScoreConfig()


def score_heuristico(
    nums: Iterable[int],
    score_regional: float,
    rs: RuleSet = RULESET_PADRAO,
    cfg: ScoreConfig = SCORE_PADRAO,
    pesos: dict[int, float] | None = None,
) -> float:
    nums = list(nums)
    pesos = pesos if pesos is not None else hist.PESOS_FREQ

    s = cfg.w_reg * float(score_regional)
    s += cfg.w_hist * sum(pesos.get(n, 0.0) for n in nums)

    if rs.dez_nao_caiu:
        s += cfg.b_dez * sum(1 for n in nums if n in rs.dez_nao_caiu)
    if rs.virada:
        s += cfg.b_virada * sum(1 for n in nums if n in rs.virada)
    if rs.menos12:
        s += cfg.b_menos12 * sum(1 for n in nums if n in rs.menos12)
    if rs.mais12:
        s -= cfg.p_mais12 * sum(1 for n in nums if n in rs.mais12)

    c_top4 = sum(1 for n in nums if n in rs.top4)
    c_bot4 = sum(1 for n in nums if n in rs.bot4)
    c_top10 = sum(1 for n in nums if n in rs.top10)
    c_bot10 = sum(1 for n in nums if n in rs.bot10)

    s += cfg.b_top4 * c_top4 + cfg.b_bot4 * c_bot4
    s += cfg.b_top10 * c_top10 + cfg.b_bot10 * c_bot10

    if c_top4 >= cfg.top4_limite:
        s -= cfg.p_top4_excesso * (c_top4 - 2)

    return s


def perfil(nums: Iterable[int], rs: RuleSet = RULESET_PADRAO) -> dict[str, int]:
    """Contagens usadas nas listagens (t4/b4/t10/b10)."""
    nums = list(nums)
    return {
        "t4": sum(1 for n in nums if n in rs.top4),
        "b4": sum(1 for n in nums if n in rs.bot4),
        "t10": sum(1 for n in nums if n in rs.top10),
        "b10": sum(1 for n in nums if n in rs.bot10),
    }


def payload_nativo(
    rs: RuleSet = RULESET_PADRAO,
    cfg: ScoreConfig = SCORE_PADRAO,
    pesos: dict[int, float] | None = None,
) -> dict[str, Any]:
    """Bloco JSON completo enviado a backends C++/Julia."""
    pesos = pesos if pesos is not None else hist.PESOS_FREQ
    return {
        "rules": rs.to_dict(),
        "score": cfg.to_dict(),
        "pesos_frequencia": [pesos.get(n, 0.0) for n in range(1, 61)],
    }
