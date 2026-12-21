"""Tipos de dados compartilhados entre camadas."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class Validacao:
    """Resultado da checagem de um jogo contra o conjunto de regras.

    `codigo` é o identificador estável da regra violada (ver core.reasons).
    Backends nativos devolvem apenas o código; a mensagem legível é montada
    em Python, evitando que strings precisem ser duplicadas em C++/Julia.
    """

    ok: bool
    motivo: str
    score_regional: float | None = None
    padrao: tuple[int, int, int] | None = None
    codigo: int = 0

    def __bool__(self) -> bool:  # permite `if validar(...):`
        return self.ok


# Casas decimais da chave de ordenação. Python, C++ e Julia somam os termos
# do score em ordens de associação distintas, o que produz diferenças de ~1e-15
# (ULP). Quantizar em 9 casas elimina esse ruído sem colapsar scores
# genuinamente distintos — a heurística tem granularidade da ordem de 1e-3.
CASAS_ORDENACAO = 9


@dataclass(frozen=True)
class JogoPontuado:
    """Um jogo válido com seus scores.

    A ordenação usa (score quantizado, dezenas). O desempate lexicográfico é o
    que garante que os três backends devolvam exatamente o mesmo Top-K quando
    há scores empatados na fronteira do heap.
    """

    numeros: tuple[int, ...]
    score_analise: float
    score_regional: float

    @property
    def chave_ordem(self) -> tuple[float, tuple[int, ...]]:
        return round(self.score_analise, CASAS_ORDENACAO), self.numeros

    def __lt__(self, other: "JogoPontuado") -> bool:
        return self.chave_ordem < other.chave_ordem

    def as_dict(self) -> dict[str, Any]:
        return {
            "numeros": list(self.numeros),
            "score_analise": round(self.score_analise, 4),
            "score_regional": round(self.score_regional, 4),
        }


@dataclass
class Jogo:
    """Registro persistido em jogos_megasena.json."""

    id: int
    numeros: list[int]
    data: str = field(default_factory=lambda: datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
    score_regional: float | None = None
    score_analise: float | None = None
    origem: str = "megasena"

    @property
    def chave(self) -> tuple[int, ...]:
        return tuple(sorted(self.numeros))

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Jogo":
        nums = raw.get("numeros") or raw.get("dezenas") or raw.get("nums") or []
        return cls(
            id=int(raw.get("id", 0)),
            numeros=sorted(int(n) for n in nums),
            data=str(raw.get("data", "")),
            score_regional=raw.get("score_regional"),
            score_analise=raw.get("score_analise"),
            origem=str(raw.get("origem", "desconhecida")),
        )


@dataclass
class ResultadoBusca:
    """Saída padronizada de qualquer backend de enumeração/simulação."""

    backend: str
    avaliados: int
    aprovados: int
    top: list[JogoPontuado] = field(default_factory=list)
    motivos_reprovacao: dict[str, int] = field(default_factory=dict)
    numeros_vistos: set[int] = field(default_factory=set)
    segundos: float = 0.0

    @property
    def taxa_aprovacao(self) -> float:
        return self.aprovados / self.avaliados if self.avaliados else 0.0

    @property
    def ic95_wilson(self) -> tuple[float, float]:
        """IC 95% de Wilson da taxa de aprovação (vale para qualquer motor).

        Substitui o de Wald, que cobre menos do que promete quando a taxa é
        pequena ou o número de jogos é baixo (ver docs/ROADMAP-INFERENCIA.md).
        """
        n, x, z = self.avaliados, self.aprovados, 1.959963984540054
        if not n:
            return 0.0, 0.0
        p = x / n
        centro = (p + z * z / (2 * n)) / (1 + z * z / n)
        meia = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (1 + z * z / n)
        return max(0.0, centro - meia), min(1.0, centro + meia)
