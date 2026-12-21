"""Etapa 4 — estratégia contra o acaso (backtest).

Pergunta: escolher as 6 dezenas por uma regra que olha o passado (as mais
sorteadas, as mais atrasadas...) acerta mais do que um jogo aleatório?

Regras do backtest, para não trapacear:

* **Sem olhar o futuro.** O jogo do concurso i usa só os concursos 1..i-1.
* **Empate determinístico.** Empates na regra são desfeitos pela menor dezena.
* **Mesmo número de jogos.** A estratégia e as carteiras aleatórias jogam um
  bilhete de 6 dezenas em cada concurso testado.

Sob H0 (concursos independentes do passado), os acertos de QUALQUER jogo
escolhido antes do sorteio seguem a hipergeométrica(60, 6, 6): média 0,6. Por
isso a distribuição do total de acertos de uma carteira aleatória é conhecida
EXATAMENTE (convolução da hipergeométrica). Mostramos esse p exato e, ao lado,
o p de Monte Carlo com B carteiras aleatórias, que devem concordar.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from .dados import AmostraSorteios
from .hipoteses import K, N, hipergeometrica
from .montecarlo import B_PADRAO, intervalo_clopper_pearson
from .testes import holm

PMF_ACERTOS = np.array(hipergeometrica(K))  # P(0..6 acertos) num jogo de 6
MEDIA_ACERTOS = K * K / N  # 0,6
VAR_ACERTOS = K * (K / N) * (1 - K / N) * (N - K) / (N - 1)
FAIXAS = {4: "quadra", 5: "quina", 6: "sena"}


# ---------------------------------------------------------------------------
# estratégias: recebem o "estado" do passado e devolvem 6 dezenas
# ---------------------------------------------------------------------------
@dataclass
class Passado:
    """O que se sabe antes do concurso i (nada do concurso i em diante)."""

    frequencia: np.ndarray  # (61,) vezes que cada dezena saiu até i-1
    frequencia_janela: np.ndarray  # (61,) vezes nos últimos `janela` concursos
    atraso: np.ndarray  # (61,) concursos desde a última aparição
    anterior: np.ndarray  # (6,) dezenas do concurso i-1


def _top6(valores: np.ndarray, maior: bool) -> np.ndarray:
    """6 dezenas com maior (ou menor) valor; empate vai para a menor dezena."""
    dezenas = np.arange(1, N + 1)
    v = valores[1:]
    chave = -v if maior else v
    ordem = np.lexsort((dezenas, chave))  # chave principal por último
    return np.sort(dezenas[ordem[:K]])


ESTRATEGIAS: dict[str, tuple[str, Callable[[Passado], np.ndarray]]] = {
    "quentes": ("6 mais sorteadas no histórico", lambda p: _top6(p.frequencia, True)),
    "frias": ("6 menos sorteadas no histórico", lambda p: _top6(p.frequencia, False)),
    "atrasadas": ("6 há mais tempo sem sair", lambda p: _top6(p.atraso, True)),
    "quentes_recentes": ("6 mais sorteadas na janela recente",
                         lambda p: _top6(p.frequencia_janela, True)),
    "repetir_anterior": ("as 6 do concurso anterior", lambda p: np.sort(p.anterior)),
}


def jogos_da_estrategia(
    a: AmostraSorteios, estrategia: str, inicio: int, janela: int = 100
) -> np.ndarray:
    """Jogo (6 dezenas) que a estratégia faria em cada concurso de índice >= inicio."""
    _, regra = ESTRATEGIAS[estrategia]
    m = a.dezenas
    n = len(m)
    freq = np.zeros(N + 1, dtype=int)
    freq_j = np.zeros(N + 1, dtype=int)
    ultimo = np.full(N + 1, -1, dtype=int)
    jogos = np.zeros((n - inicio, K), dtype=int)
    for i in range(n):
        if i >= inicio:
            atraso = np.where(ultimo >= 0, i - ultimo, i + 1)  # nunca saiu: atraso máximo
            jogos[i - inicio] = regra(Passado(freq, freq_j, atraso, m[i - 1]))
        freq[m[i]] += 1
        freq_j[m[i]] += 1
        if i - janela >= 0:
            freq_j[m[i - janela]] -= 1
        ultimo[m[i]] = i
    return jogos


def contar_acertos(jogos: np.ndarray, sorteios: np.ndarray) -> np.ndarray:
    """Acertos de cada jogo no sorteio correspondente (linha a linha)."""
    return (jogos[:, :, None] == sorteios[:, None, :]).any(axis=2).sum(axis=1)


# ---------------------------------------------------------------------------
# distribuição nula do total de acertos
# ---------------------------------------------------------------------------
def distribuicao_total_acertos(jogos: int) -> np.ndarray:
    """P(total = t) para `jogos` bilhetes aleatórios: convolução da hipergeométrica."""
    dist = np.array([1.0])
    base, expo = PMF_ACERTOS.copy(), jogos
    while expo:  # exponenciação por quadrados: O(log jogos) convoluções
        if expo & 1:
            dist = np.convolve(dist, base)
        expo >>= 1
        if expo:
            base = np.convolve(base, base)
    return dist


def p_exato_superior(total: int, jogos: int) -> float:
    """P(total de acertos aleatórios >= total observado)."""
    dist = distribuicao_total_acertos(jogos)
    return float(min(1.0, dist[total:].sum()))


def p_exato_inferior(total: int, jogos: int) -> float:
    """P(total de acertos aleatórios <= total observado) — a estratégia foi PIOR que o acaso?"""
    dist = distribuicao_total_acertos(jogos)
    return float(min(1.0, dist[: total + 1].sum()))


# ---------------------------------------------------------------------------
@dataclass
class ResultadoEstrategia:
    codigo: str
    descricao: str
    jogos: int
    acertos: int
    distribuicao: dict[int, int]
    p_exato: float
    p_mc: float
    ic_p_mc: tuple[float, float]
    simulacoes: int
    p_inferior: float = float("nan")
    p_holm: float | None = None

    @property
    def media(self) -> float:
        return self.acertos / self.jogos

    @property
    def esperado(self) -> float:
        return MEDIA_ACERTOS * self.jogos

    @property
    def ic_media(self) -> tuple[float, float]:
        """IC 95% da média de acertos (TLC; a variância por jogo é a da H0)."""
        ep = (VAR_ACERTOS / self.jogos) ** 0.5
        return self.media - 1.96 * ep, self.media + 1.96 * ep

    def supera_acaso(self, alfa: float = 0.05) -> bool:
        p = self.p_holm if self.p_holm is not None else self.p_exato
        return p < alfa

    def como_dict(self) -> dict[str, Any]:
        return {
            "codigo": self.codigo, "descricao": self.descricao, "jogos": self.jogos,
            "acertos": self.acertos, "media": self.media, "esperado": self.esperado,
            "ic95_media": list(self.ic_media),
            "distribuicao": {str(k): v for k, v in self.distribuicao.items()},
            "esperado_por_faixa": {str(k): float(PMF_ACERTOS[k] * self.jogos)
                                   for k in range(K + 1)},
            "p_exato": self.p_exato, "p_mc": self.p_mc, "ic95_p_mc": list(self.ic_p_mc),
            "p_holm": self.p_holm, "p_inferior": self.p_inferior,
            "simulacoes": self.simulacoes,
        }


def backtest(
    a: AmostraSorteios,
    estrategias: list[str] | None = None,
    inicio: int = 100,
    janela: int = 100,
    b: int = B_PADRAO,
    seed: int | None = 42,
) -> list[ResultadoEstrategia]:
    """Testa cada estratégia nos concursos de índice >= `inicio` contra o acaso."""
    if inicio < 1 or inicio >= len(a):
        raise ValueError(f"inicio deve estar entre 1 e {len(a) - 1}")
    codigos = estrategias or list(ESTRATEGIAS)
    sorteios = a.dezenas[inicio:]
    jogos = len(sorteios)

    # B carteiras aleatórias: um bilhete aleatório por concurso. Os acertos de
    # cada bilhete são hipergeométricos, então sortear o total direto é exato.
    rng = np.random.default_rng(seed)
    totais_aleatorios = rng.hypergeometric(K, N - K, K, size=(b, jogos)).sum(axis=1)

    resultados = []
    for c in codigos:
        descricao, _ = ESTRATEGIAS[c]
        meus = jogos_da_estrategia(a, c, inicio, janela)
        acertos = contar_acertos(meus, sorteios)
        total = int(acertos.sum())
        k = int((totais_aleatorios >= total).sum())
        resultados.append(ResultadoEstrategia(
            codigo=c, descricao=descricao, jogos=jogos, acertos=total,
            distribuicao={i: int((acertos == i).sum()) for i in range(K + 1)},
            p_exato=p_exato_superior(total, jogos),
            p_mc=(k + 1) / (b + 1), ic_p_mc=intervalo_clopper_pearson(k, b), simulacoes=b,
            p_inferior=p_exato_inferior(total, jogos),
        ))
    for r, p in zip(resultados, holm([r.p_exato for r in resultados])):
        r.p_holm = p
    return resultados

