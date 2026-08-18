"""Contrato dos backends de cálculo.

Um backend responde por dois laços quentes:

    enumerar(pool, ...)  -> varre C(len(pool), 6) combinações
    simular(n, ...)      -> Monte Carlo de n jogos aleatórios

Todos recebem os MESMOS parâmetros serializados (`payload_nativo`), de modo que
Python, C++ e Julia leiam a mesma configuração de regras e pesos. Só o
algoritmo é reimplementado — nunca os dados.
"""

from __future__ import annotations

import abc
from typing import Sequence

from ..core.models import ResultadoBusca
from ..core.rules import RULESET_PADRAO, RuleSet
from ..core.scoring import SCORE_PADRAO, ScoreConfig


class BackendIndisponivel(RuntimeError):
    """Toolchain ausente ou binário não compilado."""


class Backend(abc.ABC):
    nome: str = "abstract"
    linguagem: str = "-"
    # Peso relativo de velocidade, usado pelo seletor "auto" (maior = melhor).
    prioridade: int = 0

    # -- disponibilidade ---------------------------------------------------
    @abc.abstractmethod
    def disponivel(self) -> bool:
        """True se o backend pode ser executado agora nesta máquina."""

    def diagnostico(self) -> str:
        """Mensagem curta explicando por que está (in)disponível."""
        return "disponível" if self.disponivel() else "indisponível"

    # -- operações ---------------------------------------------------------
    @abc.abstractmethod
    def enumerar(
        self,
        pool: Sequence[int],
        top_k: int = 15,
        rs: RuleSet = RULESET_PADRAO,
        cfg: ScoreConfig = SCORE_PADRAO,
        excluir: set[tuple[int, ...]] | None = None,
        coletar_motivos: bool = False,
    ) -> ResultadoBusca:
        """Enumera todas as combinações de 6 dezenas do pool."""

    @abc.abstractmethod
    def simular(
        self,
        n: int,
        top_k: int = 10,
        rs: RuleSet = RULESET_PADRAO,
        cfg: ScoreConfig = SCORE_PADRAO,
        seed: int | None = None,
    ) -> ResultadoBusca:
        """Monte Carlo: sorteia n jogos e retorna os melhores aprovados."""

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Backend {self.nome} ({self.linguagem})>"
