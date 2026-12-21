"""Backend de referência em Python puro.

Sempre disponível. É a especificação executável das regras: os backends
nativos são validados contra ele em tests/test_parity.py.
"""

from __future__ import annotations

import heapq
import itertools
import random
import time
from collections import Counter
from typing import Sequence

from ..core.models import JogoPontuado, ResultadoBusca
from ..core.reasons import descrever
from ..core.rules import RULESET_PADRAO, RuleSet, validar
from ..core.scoring import SCORE_PADRAO, ScoreConfig, score_heuristico
from .base import Backend


def _push(heap: list[JogoPontuado], item: JogoPontuado, k: int) -> None:
    """Min-heap de tamanho k, ordenado por (score, dezenas)."""
    if len(heap) < k:
        heapq.heappush(heap, item)
    elif item.chave_ordem > heap[0].chave_ordem:
        heapq.heapreplace(heap, item)


def _ordenar(heap: list[JogoPontuado]) -> list[JogoPontuado]:
    """Score decrescente; empate resolvido pelas dezenas em ordem crescente."""
    return sorted(heap, key=lambda j: (-j.chave_ordem[0], j.numeros))


class PythonBackend(Backend):
    nome = "python"
    linguagem = "Python"
    prioridade = 10

    def disponivel(self) -> bool:
        return True

    def diagnostico(self) -> str:
        return "sempre disponível (implementação de referência)"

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
        t0 = time.perf_counter()
        excluir = excluir or set()
        heap: list[JogoPontuado] = []
        motivos: Counter[str] = Counter()
        vistos: set[int] = set()
        avaliados = aprovados = 0

        for comb in itertools.combinations(sorted(set(pool)), 6):
            avaliados += 1
            if comb in excluir:
                continue
            v = validar(comb, rs)
            if not v.ok:
                if coletar_motivos:
                    # chaveado pelo rótulo do código: idêntico ao dos backends nativos
                    motivos[descrever(v.codigo)] += 1
                continue
            aprovados += 1
            vistos.update(comb)
            sc = score_heuristico(comb, v.score_regional, rs, cfg)
            _push(heap, JogoPontuado(comb, sc, v.score_regional), top_k)

        return ResultadoBusca(
            backend=self.nome,
            avaliados=avaliados,
            aprovados=aprovados,
            top=_ordenar(heap),
            motivos_reprovacao=dict(motivos),
            numeros_vistos=vistos,
            segundos=time.perf_counter() - t0,
        )

    # ------------------------------------------------------------------
    def simular(
        self,
        n: int,
        top_k: int = 10,
        rs: RuleSet = RULESET_PADRAO,
        cfg: ScoreConfig = SCORE_PADRAO,
        seed: int | None = None,
        pesos: dict[int, float] | None = None,
    ) -> ResultadoBusca:
        """`pesos` (dezena -> peso > 0) sorteia cada jogo sem reposição com
        chance proporcional ao peso (Efraimidis-Spirakis); sem pesos, uniforme."""
        t0 = time.perf_counter()
        rng = random.Random(seed)
        heap: list[JogoPontuado] = []
        aprovados = 0
        if pesos is not None:
            inversos = [(d, 1.0 / max(float(pesos.get(d, 0.0)), 1e-12)) for d in range(1, 61)]

        for _ in range(n):
            if pesos is None:
                nums = tuple(sorted(rng.sample(range(1, 61), 6)))
            else:  # chave u^(1/w): as 6 maiores formam o jogo ponderado
                chaves = sorted(inversos, key=lambda t: rng.random() ** t[1], reverse=True)
                nums = tuple(sorted(d for d, _ in chaves[:6]))
            v = validar(nums, rs)
            if not v.ok:
                continue
            aprovados += 1
            sc = score_heuristico(nums, v.score_regional, rs, cfg)
            _push(heap, JogoPontuado(nums, sc, v.score_regional), top_k)

        return ResultadoBusca(
            backend=self.nome,
            avaliados=n,
            aprovados=aprovados,
            top=_ordenar(heap),
            segundos=time.perf_counter() - t0,
        )
