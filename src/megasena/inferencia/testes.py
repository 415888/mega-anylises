"""Etapa 2 — testes de aleatoriedade do histórico contra H0.

Cada teste compara uma característica dos concursos com a distribuição que o
acaso prevê (ver ``hipoteses.py``). Aqui os p-valores são os clássicos
(qui-quadrado, normal, binomial); a Etapa 3 troca os aproximados por p-valores
de Monte Carlo.

Detalhe importante no teste de frequência: as 6 dezenas de um concurso são
tiradas SEM reposição, então as 60 contagens não são multinomiais. A
variância de cada contagem é n·p·(1-p) e não n·p, e o qui-quadrado de Pearson
fica pequeno demais (média 54 em vez de 59). Corrigimos multiplicando por
(N-1)/(N-K) = 59/54, o que devolve a média e a calibração de um qui-quadrado
com 59 graus de liberdade (conferido por simulação nos testes).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from math import comb
from typing import Any, Callable

import numpy as np
from scipy import stats

from .dados import AmostraSorteios
from .hipoteses import K, N, P_DEZENA, PRIMOS, hipergeometrica

ALFA_PADRAO = 0.05
FREQUENCIA_MINIMA_CELULA = 5.0
FATOR_SEM_REPOSICAO = (N - 1) / (N - K)  # 59/54


@dataclass
class ResultadoTeste:
    codigo: str
    nome: str
    estatistica: float
    p_valor: float
    metodo: str
    graus_liberdade: int | None = None
    observado: dict[str, float] = field(default_factory=dict)
    esperado: dict[str, float] = field(default_factory=dict)
    resumo: str = ""
    p_holm: float | None = None

    def rejeita(self, alfa: float = ALFA_PADRAO, ajustado: bool = True) -> bool:
        p = self.p_holm if ajustado and self.p_holm is not None else self.p_valor
        return p < alfa

    def como_dict(self) -> dict[str, Any]:
        return {
            "codigo": self.codigo,
            "nome": self.nome,
            "estatistica": self.estatistica,
            "graus_liberdade": self.graus_liberdade,
            "p_valor": self.p_valor,
            "p_holm": self.p_holm,
            "metodo": self.metodo,
            "observado": self.observado,
            "esperado": self.esperado,
            "resumo": self.resumo,
        }


# ---------------------------------------------------------------------------
# utilitários
# ---------------------------------------------------------------------------
def agrupar_celulas(
    rotulos: list[str], observado: np.ndarray, esperado: np.ndarray,
    minimo: float = FREQUENCIA_MINIMA_CELULA,
) -> tuple[list[str], np.ndarray, np.ndarray]:
    """Junta células vizinhas até cada uma ter ao menos `minimo` esperado.

    Varre da esquerda para a direita; o que sobrar no fim com esperado baixo
    é somado à última célula aceita. Mantém a regra clássica do qui-quadrado.
    """
    rot_out: list[str] = []
    obs_out: list[float] = []
    esp_out: list[float] = []
    ini, acc_o, acc_e = None, 0.0, 0.0
    for r, o, e in zip(rotulos, observado, esperado):
        ini = r if ini is None else ini
        acc_o += float(o)
        acc_e += float(e)
        if acc_e >= minimo:
            rot_out.append(ini if ini == r else f"{ini}–{r}")
            obs_out.append(acc_o)
            esp_out.append(acc_e)
            ini, acc_o, acc_e = None, 0.0, 0.0
    if ini is not None:  # sobra no fim
        if rot_out:
            primeiro = rot_out[-1].split("–")[0]
            rot_out[-1] = f"{primeiro}–{rotulos[-1]}"
            obs_out[-1] += acc_o
            esp_out[-1] += acc_e
        else:
            rot_out.append(f"{ini}–{rotulos[-1]}")
            obs_out.append(acc_o)
            esp_out.append(acc_e)
    return rot_out, np.array(obs_out), np.array(esp_out)


def _qui_quadrado(
    codigo: str, nome: str, rotulos: list[str], observado: np.ndarray,
    probabilidades: np.ndarray, resumo_fmt: Callable[[float], str] | None = None,
) -> ResultadoTeste:
    total = observado.sum()
    esperado = probabilidades * total
    rot, obs, esp = agrupar_celulas(rotulos, observado, esperado)
    if len(obs) < 2:
        return ResultadoTeste(codigo, nome, float("nan"), float("nan"),
                              "qui-quadrado (amostra insuficiente)")
    estat = float(((obs - esp) ** 2 / esp).sum())
    gl = len(obs) - 1
    p = float(stats.chi2.sf(estat, gl))
    return ResultadoTeste(
        codigo, nome, estat, p, "qui-quadrado", gl,
        observado=dict(zip(rot, obs.tolist())),
        esperado=dict(zip(rot, esp.tolist())),
        resumo=resumo_fmt(estat) if resumo_fmt else "",
    )


@lru_cache(maxsize=1)
def _distribuicao_soma_cache() -> tuple[tuple[int, ...], tuple[float, ...]]:
    somas, probs = _calcular_distribuicao_soma()
    return tuple(somas.tolist()), tuple(probs.tolist())


def distribuicao_soma() -> tuple[np.ndarray, np.ndarray]:
    """Distribuição exata da soma de 6 dezenas distintas de 1..60 (calculada uma vez)."""
    somas, probs = _distribuicao_soma_cache()
    return np.array(somas), np.array(probs)


def _calcular_distribuicao_soma() -> tuple[np.ndarray, np.ndarray]:
    """Programação dinâmica: dp[k, s] = nº de conjuntos de k dezenas com soma s."""
    smax = sum(range(N - K + 1, N + 1))
    dp = np.zeros((K + 1, smax + 1), dtype=object)  # inteiros exatos
    dp[0, 0] = 1
    for x in range(1, N + 1):
        for k in range(min(K, x), 0, -1):
            dp[k, x:] = dp[k, x:] + dp[k - 1, : smax + 1 - x]
    contagem = np.array(dp[K], dtype=float)
    somas = np.arange(smax + 1)
    total = comb(N, K)
    return somas, contagem / total


def holm(p_valores: list[float]) -> list[float]:
    """Correção de Holm-Bonferroni (controla o erro de família)."""
    m = len(p_valores)
    ordem = np.argsort(p_valores)
    ajustados = np.empty(m)
    corrente = 0.0
    for posicao, i in enumerate(ordem):
        corrente = max(corrente, min(1.0, (m - posicao) * p_valores[i]))
        ajustados[i] = corrente
    return ajustados.tolist()


# ---------------------------------------------------------------------------
# os testes
# ---------------------------------------------------------------------------
def teste_frequencia(a: AmostraSorteios) -> ResultadoTeste:
    n = len(a)
    freq = np.bincount(a.dezenas.ravel(), minlength=N + 1)[1:].astype(float)
    esperado = n * P_DEZENA
    pearson = float(((freq - esperado) ** 2 / esperado).sum())
    estat = pearson * FATOR_SEM_REPOSICAO
    gl = N - 1
    mais, menos = int(np.argmax(freq) + 1), int(np.argmin(freq) + 1)
    return ResultadoTeste(
        "frequencia", "Frequência das dezenas", estat, float(stats.chi2.sf(estat, gl)),
        "qui-quadrado corrigido p/ sorteio sem reposição (×59/54)", gl,
        observado={"min": float(freq.min()), "max": float(freq.max()),
                   "mais_sorteada": mais, "menos_sorteada": menos},
        esperado={"por_dezena": esperado,
                  "desvio": float(np.sqrt(n * P_DEZENA * (1 - P_DEZENA)))},
        resumo=f"dezena {mais:02d} saiu {freq.max():.0f}x, {menos:02d} saiu {freq.min():.0f}x; "
               f"o acaso prevê {esperado:.1f} ± {np.sqrt(n * P_DEZENA * (1 - P_DEZENA)):.1f}",
    )


def _teste_marcadas(a: AmostraSorteios, codigo: str, nome: str, marcadas: set[int]) -> ResultadoTeste:
    mascara = np.isin(a.dezenas, list(marcadas))
    contagem = np.bincount(mascara.sum(axis=1), minlength=K + 1).astype(float)
    probs = np.array(hipergeometrica(len(marcadas)))
    media = float((np.arange(K + 1) * contagem).sum() / max(len(a), 1))
    return _qui_quadrado(
        codigo, nome, [str(k) for k in range(K + 1)], contagem, probs,
        lambda _e: f"média {media:.3f} por concurso (acaso: {K * len(marcadas) / N:.3f})",
    )


def teste_pares(a: AmostraSorteios) -> ResultadoTeste:
    return _teste_marcadas(a, "pares", "Pares por concurso", set(range(2, N + 1, 2)))


def teste_primos(a: AmostraSorteios) -> ResultadoTeste:
    return _teste_marcadas(a, "primos", "Primos por concurso", set(PRIMOS))


def teste_soma(a: AmostraSorteios, faixas: int = 10) -> ResultadoTeste:
    """Qui-quadrado das somas em `faixas` de probabilidade parecida (distribuição exata)."""
    somas_possiveis, probs = distribuicao_soma()
    acumulada = np.cumsum(probs)
    cortes = [int(np.searchsorted(acumulada, q)) for q in np.linspace(0, 1, faixas + 1)[1:-1]]
    limites = [int(somas_possiveis[0])] + [c + 1 for c in cortes] + [int(somas_possiveis[-1]) + 1]

    somas = a.dezenas.sum(axis=1)
    obs, pr, rot = [], [], []
    for lo, hi in zip(limites[:-1], limites[1:]):
        obs.append(float(((somas >= lo) & (somas < hi)).sum()))
        pr.append(float(probs[lo:hi].sum()))
        rot.append(f"{lo}-{hi - 1}")
    media = float(somas.mean()) if len(a) else float("nan")
    desvio_media = float(np.sqrt((probs * (somas_possiveis - 183.0) ** 2).sum()) / np.sqrt(max(len(a), 1)))
    return _qui_quadrado(
        "soma", "Soma das 6 dezenas", rot, np.array(obs), np.array(pr),
        lambda _e: f"média {media:.2f} (acaso: 183 ± {desvio_media:.2f} para esta amostra)",
    )


def _presenca(a: AmostraSorteios) -> np.ndarray:
    """Matriz booleana (n, 61): presente[i, d] = a dezena d saiu no concurso i."""
    n = len(a)
    presente = np.zeros((n, N + 1), dtype=bool)
    presente[np.arange(n)[:, None], a.dezenas] = True
    return presente


def intervalos_entre_aparicoes(a: AmostraSorteios) -> np.ndarray:
    """Intervalos (em concursos) entre aparições consecutivas de cada dezena."""
    presente = _presenca(a)
    saida = []
    for d in range(1, N + 1):
        idx = np.flatnonzero(presente[:, d])
        if idx.size > 1:
            saida.append(np.diff(idx))
    return np.concatenate(saida) if saida else np.zeros(0, dtype=int)


def teste_intervalos(a: AmostraSorteios, maximo: int = 40) -> ResultadoTeste:
    gaps = intervalos_entre_aparicoes(a)
    ks = np.arange(1, maximo + 1)
    probs = P_DEZENA * (1 - P_DEZENA) ** (ks - 1)
    probs = np.append(probs, (1 - P_DEZENA) ** maximo)  # cauda: > maximo
    obs = np.array([float((gaps == k).sum()) for k in ks] + [float((gaps > maximo).sum())])
    rot = [str(k) for k in ks] + [f">{maximo}"]
    media = float(gaps.mean()) if gaps.size else float("nan")
    return _qui_quadrado(
        "atrasos", "Intervalo entre aparições", rot, obs, probs,
        lambda _e: f"intervalo médio {media:.2f} concursos (acaso: 10); maior {int(gaps.max()) if gaps.size else 0}",
    )


def teste_repeticao(a: AmostraSorteios) -> ResultadoTeste:
    if len(a) < 2:
        return ResultadoTeste("repeticao", "Repetidas do concurso anterior", float("nan"),
                              float("nan"), "qui-quadrado (amostra insuficiente)")
    presente = _presenca(a)
    iguais = (presente[1:] & presente[:-1]).sum(axis=1)
    contagem = np.bincount(iguais, minlength=K + 1).astype(float)
    media = float(iguais.mean())
    return _qui_quadrado(
        "repeticao", "Repetidas do concurso anterior", [str(k) for k in range(K + 1)],
        contagem, np.array(hipergeometrica(K)),
        lambda _e: f"média {media:.3f} repetidas por concurso (acaso: 0,600)",
    )


def teste_sequencias(a: AmostraSorteios) -> ResultadoTeste:
    """Wald-Wolfowitz: sequências da soma acima/abaixo de 183 ao longo do tempo."""
    somas = a.dezenas.sum(axis=1)
    sinais = somas[somas != 183] > 183
    n1, n2 = int(sinais.sum()), int((~sinais).sum())
    if n1 == 0 or n2 == 0:
        return ResultadoTeste("sequencias", "Sequências acima/abaixo de 183", float("nan"),
                              float("nan"), "runs (amostra insuficiente)")
    runs = int(1 + np.count_nonzero(sinais[1:] != sinais[:-1]))
    n = n1 + n2
    media = 2 * n1 * n2 / n + 1
    var = 2 * n1 * n2 * (2 * n1 * n2 - n) / (n**2 * (n - 1))
    z = (runs - media) / np.sqrt(var)
    return ResultadoTeste(
        "sequencias", "Sequências acima/abaixo de 183", float(z),
        float(2 * stats.norm.sf(abs(z))), "Wald-Wolfowitz (normal)",
        observado={"sequencias": runs, "acima": n1, "abaixo": n2},
        esperado={"sequencias": media, "desvio": float(np.sqrt(var))},
        resumo=f"{runs} sequências (acaso: {media:.1f} ± {np.sqrt(var):.1f})",
    )


def teste_consecutivos(a: AmostraSorteios) -> ResultadoTeste:
    p0 = 1 - comb(N - K + 1, K) / comb(N, K)
    tem = int(np.any(np.diff(a.dezenas, axis=1) == 1, axis=1).sum())
    n = len(a)
    r = stats.binomtest(tem, n, p0)
    return ResultadoTeste(
        "consecutivos", "Concursos com dezenas seguidas", tem / n if n else float("nan"),
        float(r.pvalue), "binomial exato",
        observado={"concursos": tem, "proporcao": tem / n if n else float("nan")},
        esperado={"proporcao": p0, "concursos": p0 * n},
        resumo=f"{tem} de {n} ({100 * tem / n:.1f}%) têm dezenas seguidas (acaso: {100 * p0:.1f}%)",
    )


TESTES: dict[str, Callable[[AmostraSorteios], ResultadoTeste]] = {
    "frequencia": teste_frequencia,
    "pares": teste_pares,
    "primos": teste_primos,
    "soma": teste_soma,
    "atrasos": teste_intervalos,
    "repeticao": teste_repeticao,
    "sequencias": teste_sequencias,
    "consecutivos": teste_consecutivos,
}


def bateria(a: AmostraSorteios, testes: list[str] | None = None) -> list[ResultadoTeste]:
    """Roda os testes escolhidos (todos por padrão) e aplica a correção de Holm."""
    escolhidos = testes or list(TESTES)
    resultados = [TESTES[c](a) for c in escolhidos]
    validos = [r for r in resultados if np.isfinite(r.p_valor)]
    for r, p in zip(validos, holm([r.p_valor for r in validos])):
        r.p_holm = p
    return resultados
