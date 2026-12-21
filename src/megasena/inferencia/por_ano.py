"""Monte Carlo por ano: sortear jogos com o peso das frequências de um ano.

Ideia: em cada ano (janeiro a dezembro) as 60 frequências formam uma curva
parecida com uma Gaussiana. Usamos essas frequências como peso para sortear
jogos e, para não confiar no olho, **validamos contra o acaso**: os pesos do
ano Y acertam mais dezenas no ano Y+1 do que um sorteio uniforme?

Por que a Gaussiana aparece. Sob H0 a frequência de cada dezena em n
concursos é Binomial(n, 0,1), que para n ~ 100 já é quase Normal com média
0,1n e desvio √(0,09n). Ou seja, a forma de sino é exatamente o que o acaso
produz; o que interessaria seria um desvio dela (σ maior que o do acaso, ou
as mesmas dezenas altas ano após ano). `ajuste_gaussiano` compara o σ
observado com o σ do acaso, e `validar_anos` mede se o peso de um ano ajuda
no seguinte.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import stats

from .dados import AmostraSorteios
from .hipoteses import K, N, P_DEZENA

SUAVIZACAO = 1.0  # +1 em cada dezena: nenhuma fica com peso zero


def anos_disponiveis(a: AmostraSorteios) -> list[int]:
    return sorted({int(d[:4]) for d in a.datas if d})


def amostra_do_ano(a: AmostraSorteios, ano: int) -> AmostraSorteios:
    idx = np.array([d.startswith(f"{ano:04d}") for d in a.datas], dtype=bool)
    return AmostraSorteios(a.concursos[idx], tuple(np.array(a.datas)[idx]), a.dezenas[idx])


def frequencias(a: AmostraSorteios) -> np.ndarray:
    """(60,) vezes que cada dezena saiu na amostra (índice 0 = dezena 1)."""
    return np.bincount(a.dezenas.ravel(), minlength=N + 1)[1:]


def pesos_do_ano(a: AmostraSorteios, ano: int) -> dict[int, float]:
    f = frequencias(amostra_do_ano(a, ano)).astype(float) + SUAVIZACAO
    return {d: float(w) for d, w in zip(range(1, N + 1), f)}


@dataclass
class AjusteGaussiano:
    ano: int
    concursos: int
    media: float
    desvio: float
    desvio_acaso: float
    shapiro_p: float
    p_dispersao: float  # o σ observado é maior/menor do que o acaso produz?

    def como_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def ajuste_gaussiano(a: AmostraSorteios, ano: int) -> AjusteGaussiano:
    am = amostra_do_ano(a, ano)
    n = len(am)
    f = frequencias(am).astype(float)
    # dispersão: Σ(f − média)² / (n·p·(1−p)) ~ χ²(59) sob H0 (mesma correção da Etapa 2)
    esperado = n * P_DEZENA
    var_acaso = n * P_DEZENA * (1 - P_DEZENA)
    estat = float(((f - esperado) ** 2).sum() / var_acaso) if n else float("nan")
    p_disp = float(2 * min(stats.chi2.sf(estat, N - 1), stats.chi2.cdf(estat, N - 1))) if n else float("nan")
    return AjusteGaussiano(
        ano=ano, concursos=n, media=float(f.mean()), desvio=float(f.std(ddof=1)),
        desvio_acaso=float(np.sqrt(var_acaso)),
        shapiro_p=float(stats.shapiro(f).pvalue) if n else float("nan"),
        p_dispersao=min(1.0, p_disp),
    )


def probabilidades_inclusao(pesos: dict[int, float], jogos: int = 20_000,
                            seed: int | None = 0) -> np.ndarray:
    """(60,) chance de cada dezena entrar num jogo ponderado (estimada por simulação)."""
    w = np.array([pesos[d] for d in range(1, N + 1)], dtype=float)
    rng = np.random.default_rng(seed)
    chaves = rng.random((jogos, N)) ** (1.0 / w)  # Efraimidis-Spirakis
    escolhidas = np.argpartition(-chaves, K, axis=1)[:, :K]
    return np.bincount(escolhidas.ravel(), minlength=N) / jogos


@dataclass
class ValidacaoAno:
    ano_pesos: int
    ano_teste: int
    concursos: int
    acertos_esperados: float  # média de acertos por jogo ponderado no ano seguinte
    uniforme: float = K * K / N  # 0,6

    @property
    def ganho(self) -> float:
        return self.acertos_esperados - self.uniforme


def validar_anos(a: AmostraSorteios, b: int = 2000, seed: int | None = 42) -> dict[str, Any]:
    """Os pesos do ano Y acertam mais no ano Y+1 que o sorteio uniforme?

    Para cada par (Y, Y+1): acertos esperados de um jogo ponderado por Y em cada
    concurso de Y+1 = Σ das chances de inclusão das 6 dezenas sorteadas. Somamos
    o ganho sobre 0,6 em todos os pares. A distribuição nula vem de B réplicas
    em que os concursos de Y+1 são trocados por sorteios uniformes.
    """
    anos = anos_disponiveis(a)
    rng = np.random.default_rng(seed)
    pares: list[ValidacaoAno] = []
    ganho_total = 0.0
    nulos = np.zeros(b)
    total_concursos = 0
    for y, y1 in zip(anos[:-1], anos[1:]):
        if y1 != y + 1:
            continue
        seguinte = amostra_do_ano(a, y1)
        if not len(seguinte):
            continue
        q = probabilidades_inclusao(pesos_do_ano(a, y), seed=int(rng.integers(1 << 31)))
        acertos = q[seguinte.dezenas - 1].sum(axis=1)  # por concurso de Y+1
        pares.append(ValidacaoAno(y, y1, len(seguinte), float(acertos.mean())))
        ganho_total += float((acertos - K * K / N).sum())
        total_concursos += len(seguinte)
        # nulo: concursos uniformes no lugar de Y+1
        sim = rng.random((b, len(seguinte), N)).argpartition(K, axis=2)[:, :, :K]
        nulos += (q[sim].sum(axis=2) - K * K / N).sum(axis=1)
    k = int((nulos >= ganho_total).sum())
    return {
        "pares": [p.__dict__ | {"ganho": p.ganho} for p in pares],
        "concursos_testados": total_concursos,
        "ganho_por_jogo": ganho_total / total_concursos if total_concursos else float("nan"),
        "p_valor": (k + 1) / (b + 1),
        "simulacoes": b,
    }


# ---------------------------------------------------------------------------
# As linhas da cartela 10x6 (01–10, 11–20, …, 51–60) num ano
# ---------------------------------------------------------------------------
LINHAS = 6
POR_LINHA = N // LINHAS  # 10 dezenas por linha
# variância de quantas dezenas de uma linha saem num concurso: hipergeométrica(60, 10, 6)
_VAR_LINHA = K * (POR_LINHA / N) * (1 - POR_LINHA / N) * (N - K) / (N - 1)


def linhas_do_ano(a: AmostraSorteios, ano: int, top: int = 5) -> dict[str, Any]:
    """Quantas dezenas de cada linha da cartela saíram no ano, as `top` maiores.

    Sob H0 cada linha recebe em média 1 dezena por concurso (10 de 60, 6 bolas).
    O qui-quadrado entre as 6 linhas usa a variância hipergeométrica, então já
    leva em conta que as 6 bolas de um concurso saem sem reposição.
    """
    am = amostra_do_ano(a, ano)
    n = len(am)
    f = frequencias(am)
    esperado = n * K * POR_LINHA / N  # = n
    var = n * _VAR_LINHA
    itens = []
    for i in range(LINHAS):
        dezenas = list(range(i * POR_LINHA + 1, (i + 1) * POR_LINHA + 1))
        vezes = int(f[i * POR_LINHA:(i + 1) * POR_LINHA].sum())
        ordem = sorted(dezenas, key=lambda d: (-int(f[d - 1]), d))
        itens.append({
            "linha": i + 1,
            "faixa": f"{dezenas[0]:02d}–{dezenas[-1]:02d}",
            "vezes": vezes,
            "esperado": esperado,
            "z": (vezes - esperado) / np.sqrt(var) if var else float("nan"),
            "dezenas": [{"dezena": d, "vezes": int(f[d - 1])} for d in ordem],
        })
    # as 6 contagens somam 6n; graus de liberdade = 5. A covariância entre linhas
    # dentro do concurso é a da multinomial sem reposição, por isso o fator (N−1)/(N−K).
    estat = (sum((it["vezes"] - esperado) ** 2 for it in itens) / esperado
             * (N - 1) / (N - K)) if n else float("nan")
    p = float(stats.chi2.sf(estat, LINHAS - 1)) if n else float("nan")
    ranking = sorted(itens, key=lambda it: (-it["vezes"], it["linha"]))
    return {"ano": ano, "concursos": n, "linhas": ranking[:top], "todas": itens,
            "qui2": estat, "p_valor": p}


def resumo_ano(a: AmostraSorteios, ano: int) -> dict[str, Any]:
    """Tudo que a aba Buscar mostra de um ano: curva, linhas e dezenas mais altas."""
    am = amostra_do_ano(a, ano)
    f = frequencias(am)
    ordem = sorted(range(1, N + 1), key=lambda d: (-int(f[d - 1]), d))
    return {
        "ano": ano,
        "concursos": len(am),
        "frequencias": [int(x) for x in f],
        "ajuste": ajuste_gaussiano(a, ano).como_dict(),
        "linhas": linhas_do_ano(a, ano),
        "mais_sorteadas": [{"dezena": d, "vezes": int(f[d - 1])} for d in ordem[:10]],
    }
