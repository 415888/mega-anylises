"""Etapa 3 — Monte Carlo como hipótese nula, intervalos de confiança e bootstrap.

**P-valor por Monte Carlo.** Em vez de confiar numa aproximação (qui-quadrado,
normal), simulamos B históricos inteiros sob H0, com o mesmo número de
concursos do real, e contamos em quantos a estatística foi tão extrema quanto
a observada:

    p_MC = (1 + #{simulações com estatística >= observada}) / (B + 1)

O "+1" conta o próprio histórico real como uma das amostras possíveis e
garante que o p-valor nunca seja zero (Davison & Hinkley, 1997). O p-valor de
Monte Carlo também tem erro; devolvemos o intervalo de Clopper-Pearson dele.

**Intervalos para proporções.** O de Wald (p ± z·√(p(1−p)/n)) cobre menos do
que promete quando p é pequeno, e p = 0,1 por dezena é pequeno. Wilson e
Clopper-Pearson (exato) mantêm a cobertura; os testes conferem por simulação.

**Bootstrap.** Reamostra os concursos com reposição para medir a incerteza de
uma estatística (ex.: a soma média) sem supor uma distribuição.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import sqrt
from typing import Any, Callable

import numpy as np
from scipy import stats

from .dados import AmostraSorteios
from .hipoteses import K, N, P_DEZENA
from .testes import TESTES, ResultadoTeste, holm

B_PADRAO = 2000
CONFIANCA_PADRAO = 0.95


# ---------------------------------------------------------------------------
# simulação sob H0
# ---------------------------------------------------------------------------
def simular_matriz(n: int, rng: np.random.Generator) -> np.ndarray:
    """n concursos honestos: 6 dezenas distintas de 1..60, em ordem crescente."""
    escolhidas = rng.random((n, N)).argpartition(K, axis=1)[:, :K] + 1
    return np.sort(escolhidas, axis=1)


def simular_amostra(n: int, rng: np.random.Generator) -> AmostraSorteios:
    return AmostraSorteios(np.arange(1, n + 1), ("",) * n, simular_matriz(n, rng))


# ---------------------------------------------------------------------------
# intervalos de confiança para uma proporção
# ---------------------------------------------------------------------------
def _z(confianca: float) -> float:
    return float(stats.norm.ppf(0.5 + confianca / 2))


def intervalo_wald(x: int, n: int, confianca: float = CONFIANCA_PADRAO) -> tuple[float, float]:
    p = x / n
    m = _z(confianca) * sqrt(p * (1 - p) / n)
    return max(0.0, p - m), min(1.0, p + m)


def intervalo_wilson(x: int, n: int, confianca: float = CONFIANCA_PADRAO) -> tuple[float, float]:
    z = _z(confianca)
    p = x / n
    centro = (p + z * z / (2 * n)) / (1 + z * z / n)
    meia = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centro - meia), min(1.0, centro + meia)


def intervalo_clopper_pearson(
    x: int, n: int, confianca: float = CONFIANCA_PADRAO
) -> tuple[float, float]:
    a = 1 - confianca
    lo = 0.0 if x == 0 else float(stats.beta.ppf(a / 2, x, n - x + 1))
    hi = 1.0 if x == n else float(stats.beta.ppf(1 - a / 2, x + 1, n - x))
    return lo, hi


INTERVALOS: dict[str, Callable[[int, int, float], tuple[float, float]]] = {
    "wald": intervalo_wald,
    "wilson": intervalo_wilson,
    "clopper-pearson": intervalo_clopper_pearson,
}


@dataclass
class IntervaloDezena:
    dezena: int
    vezes: int
    taxa: float
    wilson: tuple[float, float]
    clopper_pearson: tuple[float, float]

    @property
    def contem_acaso(self) -> bool:
        lo, hi = self.clopper_pearson
        return lo <= P_DEZENA <= hi

    def como_dict(self) -> dict[str, Any]:
        return {
            "dezena": self.dezena, "vezes": self.vezes, "taxa": self.taxa,
            "wilson": list(self.wilson), "clopper_pearson": list(self.clopper_pearson),
            "contem_acaso": self.contem_acaso,
        }


def intervalos_por_dezena(
    a: AmostraSorteios, confianca: float = CONFIANCA_PADRAO, bonferroni: bool = True
) -> list[IntervaloDezena]:
    """IC da taxa de cada dezena (vezes / concursos), que sob H0 é 0,1.

    Com `bonferroni`, cada intervalo usa confiança 1 − (1 − c)/60, para que a
    chance de ALGUM dos 60 excluir 0,1 por acaso fique em (1 − c).
    """
    n = len(a)
    c = 1 - (1 - confianca) / N if bonferroni else confianca
    freq = np.bincount(a.dezenas.ravel(), minlength=N + 1)[1:]
    return [
        IntervaloDezena(d, int(x), x / n, intervalo_wilson(int(x), n, c),
                        intervalo_clopper_pearson(int(x), n, c))
        for d, x in zip(range(1, N + 1), freq)
    ]


# ---------------------------------------------------------------------------
# p-valores por Monte Carlo
# ---------------------------------------------------------------------------
def desvio(r: ResultadoTeste) -> float:
    """Quão longe de H0 está o resultado (maior = mais extremo), para comparar simulações."""
    if r.codigo == "sequencias":
        return abs(r.estatistica)
    if r.codigo == "consecutivos" or r.codigo.startswith("paridade_"):
        return abs(r.estatistica - r.esperado["proporcao"])
    return r.estatistica  # qui-quadrados: já crescem com o desvio


@dataclass
class ResultadoMonteCarlo:
    teste: ResultadoTeste
    simulacoes: int
    extremos: int  # simulações tão extremas quanto o real
    p_mc: float
    ic_p_mc: tuple[float, float]
    p_mc_holm: float | None = None
    distribuicao: np.ndarray = field(default_factory=lambda: np.zeros(0), repr=False)

    def rejeita(self, alfa: float = 0.05) -> bool:
        p = self.p_mc_holm if self.p_mc_holm is not None else self.p_mc
        return p < alfa

    def como_dict(self) -> dict[str, Any]:
        return {
            "codigo": self.teste.codigo,
            "nome": self.teste.nome,
            "estatistica": self.teste.estatistica,
            "p_aproximado": self.teste.p_valor,
            "p_mc": self.p_mc,
            "ic95_p_mc": list(self.ic_p_mc),
            "p_mc_holm": self.p_mc_holm,
            "simulacoes": self.simulacoes,
            "extremos": self.extremos,
            "resumo": self.teste.resumo,
        }


def monte_carlo(
    a: AmostraSorteios,
    testes: list[str] | None = None,
    b: int = B_PADRAO,
    seed: int | None = 42,
    progresso: Callable[[int, int], None] | None = None,
    catalogo: dict[str, Callable[[AmostraSorteios], ResultadoTeste]] | None = None,
) -> list[ResultadoMonteCarlo]:
    """p-valor de Monte Carlo de cada teste, com B históricos simulados sob H0.

    `catalogo` troca a bateria padrão (Etapa 2) por outra, ex.: a do Qmaternion.
    """
    catalogo = catalogo or TESTES
    codigos = testes or list(catalogo)
    observados = {c: catalogo[c](a) for c in codigos}
    alvo = {c: desvio(r) for c, r in observados.items()}
    sims = {c: np.empty(b) for c in codigos}

    rng = np.random.default_rng(seed)
    n = len(a)
    for i in range(b):
        amostra = simular_amostra(n, rng)
        for c in codigos:
            sims[c][i] = desvio(catalogo[c](amostra))
        if progresso and (i + 1) % max(1, b // 20) == 0:
            progresso(i + 1, b)

    resultados = []
    for c in codigos:
        # tolerância relativa: empates numéricos contam como "tão extremo quanto"
        k = int(np.sum(sims[c] >= alvo[c] - 1e-12 * max(1.0, abs(alvo[c]))))
        resultados.append(ResultadoMonteCarlo(
            teste=observados[c], simulacoes=b, extremos=k, p_mc=(k + 1) / (b + 1),
            ic_p_mc=intervalo_clopper_pearson(k, b), distribuicao=sims[c],
        ))
    for r, p in zip(resultados, holm([r.p_mc for r in resultados])):
        r.p_mc_holm = p
    return resultados


# ---------------------------------------------------------------------------
# bootstrap
# ---------------------------------------------------------------------------
@dataclass
class ResultadoBootstrap:
    nome: str
    observado: float
    ic: tuple[float, float]
    valor_h0: float
    erro_padrao: float

    @property
    def contem_h0(self) -> bool:
        return self.ic[0] <= self.valor_h0 <= self.ic[1]

    def como_dict(self) -> dict[str, Any]:
        return {"nome": self.nome, "observado": self.observado, "ic": list(self.ic),
                "valor_h0": self.valor_h0, "erro_padrao": self.erro_padrao,
                "contem_h0": self.contem_h0}


def bootstrap(
    a: AmostraSorteios,
    estatistica: Callable[[np.ndarray], float],
    b: int = B_PADRAO,
    confianca: float = CONFIANCA_PADRAO,
    seed: int | None = 42,
) -> tuple[float, tuple[float, float], float]:
    """Bootstrap percentil: reamostra os concursos (linhas) com reposição."""
    rng = np.random.default_rng(seed)
    m = a.dezenas
    n = len(m)
    valores = np.array([estatistica(m[rng.integers(0, n, n)]) for _ in range(b)])
    alfa = (1 - confianca) / 2
    lo, hi = np.quantile(valores, [alfa, 1 - alfa])
    return float(estatistica(m)), (float(lo), float(hi)), float(valores.std(ddof=1))


def _media_soma(m: np.ndarray) -> float:
    return float(m.sum(axis=1).mean())


def _media_pares(m: np.ndarray) -> float:
    return float((m % 2 == 0).sum(axis=1).mean())


def _taxa_seguidas(m: np.ndarray) -> float:
    return float(np.any(np.diff(m, axis=1) == 1, axis=1).mean())


def bootstrap_padrao(
    a: AmostraSorteios, b: int = B_PADRAO, seed: int | None = 42,
    confianca: float = CONFIANCA_PADRAO,
) -> list[ResultadoBootstrap]:
    """Bootstrap das estatísticas-resumo, comparadas ao valor que o acaso prevê."""
    from math import comb

    p_seguidas = 1 - comb(N - K + 1, K) / comb(N, K)
    itens = [
        ("Soma média", _media_soma, K * (N + 1) / 2),
        ("Pares por concurso (média)", _media_pares, K / 2),
        ("Concursos com dezenas seguidas", _taxa_seguidas, p_seguidas),
    ]
    saida = []
    for nome, fn, h0 in itens:
        obs, ic, ep = bootstrap(a, fn, b=b, confianca=confianca, seed=seed)
        saida.append(ResultadoBootstrap(nome, obs, ic, h0, ep))
    return saida
