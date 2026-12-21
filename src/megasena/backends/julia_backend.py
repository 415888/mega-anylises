"""Backend Julia — Monte Carlo e enumeração.

Julia devolve, além do Top-K, a estimativa da taxa de aprovação com intervalo
de confiança de Wilson 95% — informação que a GUI exibe no rodapé da simulação.

Requisitos: `julia` no PATH e o pacote JSON:
    julia -e 'using Pkg; Pkg.add("JSON")'
"""

from __future__ import annotations

import shutil
from typing import Sequence

from .. import config
from ..core.models import ResultadoBusca
from ..core.rules import RULESET_PADRAO, RuleSet
from ..core.scoring import SCORE_PADRAO, ScoreConfig, payload_nativo
from .base import Backend
from .process import ErroProcessoNativo, executar, para_resultado


class JuliaBackend(Backend):
    nome = "julia"
    linguagem = "Julia"
    prioridade = 60

    def __init__(self) -> None:
        self._erro: str | None = None
        self._ok: bool | None = None

    # ------------------------------------------------------------------
    def disponivel(self) -> bool:
        if self._ok is not None:
            return self._ok

        if shutil.which("julia") is None:
            self._erro = "executável 'julia' não encontrado no PATH"
            self._ok = False
            return False
        if not config.JULIA_SCRIPT.exists():
            self._erro = f"script ausente: {config.JULIA_SCRIPT}"
            self._ok = False
            return False

        try:
            executar(self._comando(), {"op": "ping"}, timeout=120)
        except ErroProcessoNativo as exc:
            self._erro = f"{exc} (falta o pacote JSON? julia -e 'using Pkg; Pkg.add(\"JSON\")')"
            self._ok = False
            return False

        self._erro = None
        self._ok = True
        return True

    def diagnostico(self) -> str:
        return f"julia + {config.JULIA_SCRIPT.name}" if self.disponivel() else (self._erro or "indisponível")

    def _comando(self) -> list[str]:
        return ["julia", "--startup-file=no", "-O3", str(config.JULIA_SCRIPT)]

    # ------------------------------------------------------------------
    def enumerar(
        self,
        pool: Sequence[int],
        top_k: int = 15,
        rs: RuleSet = RULESET_PADRAO,
        cfg: ScoreConfig = SCORE_PADRAO,
        excluir: set[tuple[int, ...]] | None = None,
        coletar_motivos: bool = False,
    ) -> ResultadoBusca:
        payload = executar(
            self._comando(),
            {
                "op": "enumerate",
                "pool": sorted(set(pool)),
                "top_k": top_k,
                "exclude": [list(e) for e in (excluir or set())],
                "collect_reasons": coletar_motivos,
                "config": payload_nativo(rs, cfg),
            },
        )
        return para_resultado(payload, self.nome)

    def simular(
        self,
        n: int,
        top_k: int = 10,
        rs: RuleSet = RULESET_PADRAO,
        cfg: ScoreConfig = SCORE_PADRAO,
        seed: int | None = None,
    ) -> ResultadoBusca:
        payload = executar(
            self._comando(),
            {
                "op": "simulate",
                "n": n,
                "top_k": top_k,
                "seed": seed or 0,
                "config": payload_nativo(rs, cfg),
            },
        )
        resultado = para_resultado(payload, self.nome)
        # anexa a estimativa intervalar produzida pelo Julia. `taxa_aprovacao`
        # já é uma propriedade calculada de ResultadoBusca (sem setter): tentar
        # gravá-la derrubava a simulação com o motor Julia.
        for chave in ("ic95_inferior", "ic95_superior"):
            if chave in payload:
                setattr(resultado, chave, float(payload[chave]))
        return resultado
