"""Análise estatística de sorteios/jogos.

Testes de hipótese vão para o R quando disponível (implementações de
referência); caso contrário usa SciPy. As demais métricas (entropia, Gini,
atrasos, pares/ternos) são calculadas em NumPy.
"""

from __future__ import annotations

import itertools
import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from .backends import obter_stats_backend
from .core.constants import DEZENAS_POR_JOGO, TOTAL_COMBINACOES, UNIVERSO
from .core.repository import JogoRepository
from .core.rules import RULESET_PADRAO, RuleSet, contar_grupos


@dataclass
class ResultadoAnalise:
    total_sorteios: int
    frequencias: dict[int, int]
    estatisticas: dict[str, Any]
    atrasos: dict[int, int]
    quentes: list[tuple[int, int]]
    frios: list[tuple[int, int]]
    medios: list[tuple[int, int]]
    atrasados: list[int]
    top_pares: list[tuple[tuple[int, int], int]]
    top_ternos: list[tuple[tuple[int, int, int], int]]
    padroes: dict[str, int]
    padroes_grupos: list[dict[str, Any]]
    matriz_pares: np.ndarray  # 60x60 de co-ocorrências
    fonte_testes: str = "scipy"
    limite_quente: float = 0.0
    limite_frio: float = 0.0
    avisos: list[str] = field(default_factory=list)


class MegaSenaAnalyzer:
    """Analisa uma coleção de sorteios (histórico real ou jogos salvos)."""

    def __init__(
        self,
        sorteios: Sequence[Sequence[int]] | None = None,
        ruleset: RuleSet = RULESET_PADRAO,
        preferir_r: bool = True,
    ):
        self.ruleset = ruleset
        self.sorteios: list[list[int]] = [sorted(s) for s in (sorteios or [])]
        self.stats_backend = obter_stats_backend(preferir_r)
        self.resultado: ResultadoAnalise | None = None

    # -- construtores ------------------------------------------------------
    @classmethod
    def de_repositorio(cls, repo: JogoRepository, **kw) -> "MegaSenaAnalyzer":
        return cls(repo.sorteios(), **kw)

    @classmethod
    def de_arquivo(cls, caminho: str | Path, **kw) -> "MegaSenaAnalyzer":
        """Aceita .xlsx, histórico importado, jogos salvos ou texto simples."""
        caminho = Path(caminho)
        sufixo = caminho.suffix.lower()

        if sufixo in (".xlsx", ".xlsm"):
            from .core.importers import importar_planilha

            return cls(importar_planilha(caminho).como_listas(), **kw)

        if sufixo == ".json":
            from .core.importers import carregar_historico

            historico = carregar_historico(caminho)
            if historico:
                return cls(historico, **kw)
            return cls.de_repositorio(JogoRepository(caminho), **kw)

        return cls(ler_texto(caminho), **kw)

    @classmethod
    def simulado(cls, n: int = 1000, seed: int = 42, **kw) -> "MegaSenaAnalyzer":
        rng = np.random.default_rng(seed)
        sorteios = [
            sorted(rng.choice(np.arange(1, 61), size=DEZENAS_POR_JOGO, replace=False).tolist())
            for _ in range(n)
        ]
        return cls(sorteios, **kw)

    # -- pipeline ----------------------------------------------------------
    def executar(self) -> ResultadoAnalise:
        if not self.sorteios:
            raise ValueError("Nenhum sorteio carregado para analisar.")

        freq = self._frequencias()
        arr = np.array([freq[n] for n in UNIVERSO], dtype=float)

        est: dict[str, Any] = {
            "total_sorteios": len(self.sorteios),
            "freq_media": float(arr.mean()),
            "freq_mediana": float(np.median(arr)),
            "freq_desvio_padrao": float(arr.std()),
            "freq_variancia": float(arr.var()),
            "freq_min": int(arr.min()),
            "freq_max": int(arr.max()),
            "numero_mais_sorteado": int(np.argmax(arr) + 1),
            "numero_menos_sorteado": int(np.argmin(arr) + 1),
        }

        fonte, testes, avisos = self._testes(arr)
        est.update(testes)
        est.update(self._metricas_aleatoriedade(arr))

        atrasos = self._atrasos()
        est.update(
            {
                "atraso_medio": float(np.mean(list(atrasos.values()))),
                "atraso_max": int(max(atrasos.values())),
                "atraso_min": int(min(atrasos.values())),
            }
        )

        limite_q = est["freq_media"] + est["freq_desvio_padrao"]
        limite_f = est["freq_media"] - est["freq_desvio_padrao"]
        quentes, frios, medios = self._classificar(freq, limite_q, limite_f)

        limiar_atraso = est["atraso_medio"] + est["freq_desvio_padrao"]
        atrasados = sorted(n for n, a in atrasos.items() if a > limiar_atraso)

        pares, ternos, matriz = self._combinacoes()

        self.resultado = ResultadoAnalise(
            total_sorteios=len(self.sorteios),
            frequencias=freq,
            estatisticas=est,
            atrasos=atrasos,
            quentes=quentes,
            frios=frios,
            medios=medios,
            atrasados=atrasados,
            top_pares=pares,
            top_ternos=ternos,
            padroes=self._padroes(),
            padroes_grupos=self._padroes_grupos(),
            matriz_pares=matriz,
            fonte_testes=fonte,
            limite_quente=limite_q,
            limite_frio=limite_f,
            avisos=avisos,
        )
        return self.resultado

    # -- blocos ------------------------------------------------------------
    def _frequencias(self) -> dict[int, int]:
        freq = {n: 0 for n in UNIVERSO}
        for sorteio in self.sorteios:
            for n in sorteio:
                if n in freq:
                    freq[n] += 1
        return freq

    def _testes(self, arr: np.ndarray) -> tuple[str, dict[str, Any], list[str]]:
        """Testes de hipótese: R quando disponível, SciPy como alternativa."""
        if self.stats_backend is not None:
            try:
                bruto = self.stats_backend.testes(arr.tolist(), len(self.sorteios))
                avisos = [bruto["anderson_aviso"]] if "anderson_aviso" in bruto else []
                bruto.pop("backend", None)
                bruto.pop("segundos", None)
                return "R", bruto, avisos
            except Exception as exc:  # noqa: BLE001 - degradação controlada
                return self._testes_scipy(arr, [f"R indisponível ({exc}); usando SciPy."])
        return self._testes_scipy(arr, [])

    def _testes_scipy(
        self, arr: np.ndarray, avisos: list[str]
    ) -> tuple[str, dict[str, Any], list[str]]:
        from scipy import stats

        out: dict[str, Any] = {}
        media, desvio = float(arr.mean()), float(arr.std())

        if 3 <= arr.size <= 5000:
            s = stats.shapiro(arr)
            out["shapiro_stat"], out["shapiro_p"] = float(s[0]), float(s[1])
            out["shapiro_normal"] = out["shapiro_p"] > 0.05

        if desvio > 0:
            # Passa a CDF já parametrizada: a forma kstest(arr, "norm", args=...)
            # quebra no SciPy >= 1.15 (ndtr recebe loc/scale como posicionais).
            ks = stats.kstest(arr, stats.norm(loc=media, scale=desvio).cdf)
            out["ks_stat"], out["ks_p"] = float(ks[0]), float(ks[1])
            out["ks_normal"] = out["ks_p"] > 0.05

        out["anderson_stat"], out["anderson_normal"] = _anderson_normal(stats, arr)

        chi2, p = stats.chisquare(arr)
        out["chi2_stat"], out["chi2_p"] = float(chi2), float(p)
        out["uniforme"] = bool(p > 0.05)

        out["skewness"] = float(stats.skew(arr))
        out["kurtosis"] = float(stats.kurtosis(arr))
        out["media"], out["desvio_padrao"] = media, desvio
        out["coef_variacao"] = 100 * desvio / media if media else float("nan")
        out["indice_dispersao"] = float(arr.var() / media) if media else float("nan")
        return "scipy", out, avisos

    @staticmethod
    def _metricas_aleatoriedade(arr: np.ndarray) -> dict[str, float]:
        total = arr.sum()
        p = arr / total if total else arr
        p_pos = p[p > 0]
        entropia = float(-(p_pos * np.log2(p_pos)).sum())

        ordenado = np.sort(arr)
        n = len(ordenado)
        acum = np.cumsum(ordenado)
        gini = float((n + 1 - 2 * acum.sum() / acum[-1]) / n) if acum[-1] else 0.0

        return {
            "entropia": entropia,
            "entropia_maxima": float(np.log2(len(arr))),
            "aleatoriedade_relativa": entropia / float(np.log2(len(arr))),
            "indice_gini": gini,
        }

    def _atrasos(self) -> dict[int, int]:
        """Quantos sorteios se passaram desde a última aparição de cada dezena."""
        atrasos = {n: len(self.sorteios) for n in UNIVERSO}
        for offset, sorteio in enumerate(reversed(self.sorteios)):
            for n in sorteio:
                if atrasos[n] == len(self.sorteios):
                    atrasos[n] = offset
        return atrasos

    @staticmethod
    def _classificar(freq: dict[int, int], limite_q: float, limite_f: float):
        quentes, frios, medios = [], [], []
        for n in UNIVERSO:
            f = freq[n]
            if f > limite_q:
                quentes.append((n, f))
            elif f < limite_f:
                frios.append((n, f))
            else:
                medios.append((n, f))
        quentes.sort(key=lambda t: t[1], reverse=True)
        frios.sort(key=lambda t: t[1])
        medios.sort(key=lambda t: t[1], reverse=True)
        return quentes, frios, medios

    def _combinacoes(self, topo: int = 10):
        """Co-ocorrência de pares e ternos.

        Devolve também a matriz 60x60 completa — o heatmap precisa dela inteira,
        não só do topo, senão sai praticamente vazio.
        """
        pares: Counter = Counter()
        ternos: Counter = Counter()
        matriz = np.zeros((60, 60), dtype=int)

        for sorteio in self.sorteios:
            s = sorted(sorteio)
            for a, b in itertools.combinations(s, 2):
                pares[(a, b)] += 1
                matriz[a - 1, b - 1] += 1
                matriz[b - 1, a - 1] += 1
            ternos.update(itertools.combinations(s, 3))

        return pares.most_common(topo), ternos.most_common(topo), matriz

    def _padroes_grupos(self) -> list[dict[str, Any]]:
        """Frequência de cada padrão (ímpares sem primo, pares sem primo, primos).

        Lista as 28 combinações que somam 6, da mais à menos frequente, com a
        probabilidade exata ao acaso (hipergeométrica) e se a regra aceita.
        """
        rs = self.ruleset
        n_imp = sum(1 for n in UNIVERSO if n % 2 == 1 and n not in rs.primos)
        n_pri = sum(1 for n in UNIVERSO if n in rs.primos)
        n_par = len(UNIVERSO) - n_imp - n_pri
        contagem = Counter(contar_grupos(s, rs) for s in self.sorteios)
        total = len(self.sorteios)

        linhas = []
        for a in range(DEZENAS_POR_JOGO + 1):
            for b in range(DEZENAS_POR_JOGO + 1 - a):
                padrao = (a, b, DEZENAS_POR_JOGO - a - b)
                p_acaso = (
                    math.comb(n_imp, padrao[0])
                    * math.comb(n_par, padrao[1])
                    * math.comb(n_pri, padrao[2])
                    / TOTAL_COMBINACOES
                )
                qtd = contagem.get(padrao, 0)
                linhas.append(
                    {
                        "padrao": list(padrao),
                        "qtd": qtd,
                        "pct": qtd / total if total else 0.0,
                        "pct_acaso": p_acaso,
                        "esperado": p_acaso * total,
                        "aceito": padrao in rs.padroes_validos,
                    }
                )
        linhas.sort(key=lambda l: (-l["qtd"], -l["pct_acaso"]))
        return linhas

    def _padroes(self) -> dict[str, int]:
        p = {
            "todos_pares": 0,
            "todos_impares": 0,
            "todos_baixos": 0,
            "todos_altos": 0,
            "com_consecutivos": 0,
        }
        for sorteio in self.sorteios:
            s = sorted(sorteio)
            n_par = sum(1 for n in s if n % 2 == 0)
            if n_par == len(s):
                p["todos_pares"] += 1
            elif n_par == 0:
                p["todos_impares"] += 1

            n_baixo = sum(1 for n in s if n <= 30)
            if n_baixo == len(s):
                p["todos_baixos"] += 1
            elif n_baixo == 0:
                p["todos_altos"] += 1

            if any(s[i + 2] - s[i] == 2 for i in range(len(s) - 2)):
                p["com_consecutivos"] += 1
        return p


# ---------------------------------------------------------------------------
# Leitura de histórico em texto
# ---------------------------------------------------------------------------
def ler_texto(caminho: str | Path) -> list[list[int]]:
    """Lê .txt/.csv nos formatos '1 2 3 4 5 6' ou '2023-01-01 1 2 3 4 5 6'."""
    caminho = Path(caminho)
    sorteios: list[list[int]] = []

    for linha in caminho.read_text(encoding="utf-8", errors="ignore").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        partes = linha.replace(",", " ").replace(";", " ").split()
        if len(partes) >= DEZENAS_POR_JOGO + 1 and "-" in partes[0]:
            partes = partes[1 : DEZENAS_POR_JOGO + 1]
        else:
            partes = partes[:DEZENAS_POR_JOGO]

        try:
            nums = [int(p) for p in partes]
        except ValueError:
            continue
        if len(nums) == DEZENAS_POR_JOGO and len(set(nums)) == DEZENAS_POR_JOGO:
            if all(1 <= n <= 60 for n in nums):
                sorteios.append(sorted(nums))
    return sorteios


# ---------------------------------------------------------------------------
# Probabilidades exatas
# ---------------------------------------------------------------------------
def tabela_probabilidades() -> dict[str, dict[str, float]]:
    """Probabilidade por faixa de acerto em um jogo simples de 6 dezenas."""
    total = math.comb(60, 6)
    assert total == TOTAL_COMBINACOES
    out: dict[str, dict[str, float]] = {}
    for acertos in range(6, -1, -1):
        combos = math.comb(6, acertos) * math.comb(54, 6 - acertos)
        prob = combos / total
        out[f"{acertos} acertos"] = {
            "combinacoes": combos,
            "probabilidade": prob,
            "um_em": 1 / prob if prob else float("inf"),
        }
    return out


def probabilidade_com_jogos(n_jogos: int) -> float:
    """P(pelo menos um acerto de 6) jogando n bilhetes distintos."""
    return 1 - (1 - 1 / TOTAL_COMBINACOES) ** n_jogos


def _anderson_normal(stats, arr) -> tuple[float, bool]:
    """Anderson-Darling a 5%, compatível com SciPy antigo e >= 1.17.

    A partir do 1.17 o SciPy pede `method` e devolve `pvalue`; as tabelas de
    valores críticos deixam de existir no 1.19.
    """
    try:
        ad = stats.anderson(arr, dist="norm", method="interpolate")
        return float(ad.statistic), bool(ad.pvalue > 0.05)
    except TypeError:  # SciPy < 1.17: ainda não aceita `method`
        ad = stats.anderson(arr, dist="norm")
        idx = list(ad.significance_level).index(5.0)
        return float(ad.statistic), bool(ad.statistic < ad.critical_values[idx])
