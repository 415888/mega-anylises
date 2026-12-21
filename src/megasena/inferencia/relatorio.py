"""Etapa 6 — relatório único das etapas 1 a 5 (usado pela API e pela aba Análise)."""

from __future__ import annotations

from typing import Any

from .dados import AmostraSorteios, checar_dados
from .estrategias import backtest
from .hipoteses import valores_esperados
from .montecarlo import bootstrap_padrao, intervalos_por_dezena, monte_carlo
from .qmaternion import TESTES_QMATERNION, bateria_qmaternion


def resumo_inferencia(
    amostra: AmostraSorteios, b: int = 500, seed: int = 42, alfa: float = 0.05,
    inicio_estrategias: int = 100,
) -> dict[str, Any]:
    """Roda as cinco etapas numa amostra e devolve tudo serializável em JSON."""
    rel = checar_dados(amostra)
    saida: dict[str, Any] = {"dados": rel.como_dict(), "alfa": alfa, "simulacoes": b, "seed": seed}
    if not rel.pronto:
        return saida

    saida["esperado"] = valores_esperados(rel.total)

    mc = monte_carlo(amostra, b=b, seed=seed)
    saida["testes"] = [
        r.como_dict() | {"rejeita_h0": r.rejeita(alfa)} for r in mc
    ]
    saida["dezenas_fora_do_ic"] = [i.como_dict() for i in intervalos_por_dezena(amostra)
                                   if not i.contem_acaso]
    saida["bootstrap"] = [r.como_dict() for r in bootstrap_padrao(amostra, b=b, seed=seed)]

    inicio = min(inicio_estrategias, max(1, len(amostra) // 2))
    saida["estrategias"] = {
        "inicio": inicio,
        "primeiro_concurso": int(amostra.concursos[inicio]),
        "itens": [r.como_dict() | {"supera_acaso": r.supera_acaso(alfa)}
                  for r in backtest(amostra, inicio=inicio, b=b, seed=seed)],
    }

    exatos = bateria_qmaternion(amostra)
    mc_q = {r.teste.codigo: r for r in monte_carlo(amostra, b=b, seed=seed,
                                                   catalogo=TESTES_QMATERNION)}
    saida["qmaternion"] = [
        r.como_dict() | {"p_mc": mc_q[r.codigo].p_mc, "rejeita_h0": r.rejeita(alfa)}
        for r in exatos
    ]
    return saida
