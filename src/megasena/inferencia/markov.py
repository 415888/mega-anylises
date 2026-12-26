"""Etapa 8 — fórmula média de Markov: do concurso n para o n+1.

Uma cadeia de Markov supõe que o próximo resultado depende só do atual. Aqui
essa ideia vira duas fórmulas, ajustadas nos concursos reais:

1. **Fórmula média (por posição).** Com as dezenas em ordem crescente,
   x_{n,1} < … < x_{n,6}, a estimativa do próximo concurso é

       x̂_{n+1,i} = m_i + φ_i · (x_{n,i} − m_i)

   m_i é a média da i-ésima dezena e φ_i a "memória" da cadeia (AR(1), mínimos
   quadrados): 0 = o concurso anterior não informa nada; 1 = repete o anterior.
   Num sorteio honesto φ_i = 0 e m_i = i·61/7, então a fórmula se reduz ao
   padrão médio fixo 8,7 – 17,4 – 26,1 – 34,9 – 43,6 – 52,3.

2. **Matriz de transição 60×60.** P̂(j | i) = chance de a dezena j sair no
   concurso seguinte a um em que saiu a i, suavizada em direção ao acaso (6/60).
   A nota de j é a média de P̂(j | i) nas 6 dezenas do concurso atual; o jogo
   são as 6 maiores notas.

Validação concurso a concurso, sem olhar o futuro: para estimar o concurso
n+1, tudo é ajustado só com os concursos 1..n. Duas medidas separadas:

* **distância**: |x̂_i − x_i| média nas 6 posições. Ficar no centro reduz a
  distância por construção, com ou sem memória; por isso a comparação justa da
  cadeia é com o padrão fixo, não só com um jogo aleatório.
* **acertos**: dezenas certas do jogo. No acaso, 0,6 por jogo para QUALQUER
  escolha feita antes do sorteio.
"""

from __future__ import annotations

from math import comb
from typing import Any

import numpy as np

from .dados import AmostraSorteios
from .estrategias import (MEDIA_ACERTOS, VAR_ACERTOS, contar_acertos, p_exato_superior)
from .hipoteses import K, N, P_DEZENA
from .testes import holm

MEDIA_TEORICA = np.arange(1, K + 1) * (N + 1) / (K + 1)  # i·61/7
PESO_SUAVIZACAO = 60.0  # "concursos honestos" somados a cada linha da matriz
PERTO = 5  # a dezena estimada está "perto" se errar por até 5
INICIO_PADRAO = 100  # concursos usados só como histórico (igual às estratégias)
MINIMO_CONCURSOS = 50
MODELOS = {
    "markov": "Fórmula média de Markov",
    "fixo": "Padrão médio fixo (sem memória)",
    "matriz": "Matriz de transição 60×60",
    "repetir": "Repetir o concurso anterior",
}


# ---------------------------------------------------------------------------
# 1. fórmula média por posição
# ---------------------------------------------------------------------------
def memoria(x: np.ndarray) -> np.ndarray:
    """φ_i por mínimos quadrados entre cada concurso e o seguinte (6 valores)."""
    x = np.asarray(x, dtype=float)
    a, b = x[:-1] - x[:-1].mean(axis=0), x[1:] - x[1:].mean(axis=0)
    var = (a * a).sum(axis=0)
    return np.divide((a * b).sum(axis=0), var, out=np.zeros(x.shape[1]), where=var > 0)


def estimar(anterior: np.ndarray, media: np.ndarray, phi: np.ndarray) -> np.ndarray:
    """A fórmula: m + φ · (x_n − m)."""
    return media + phi * (np.asarray(anterior, dtype=float) - media)


def estimativas_passo_a_passo(x: np.ndarray, inicio: int) -> np.ndarray:
    """Estimativa de cada concurso de índice t >= inicio, ajustada só em 0..t-1."""
    x = np.asarray(x, dtype=float)
    t = np.arange(inicio, len(x))
    # Somas acumuladas: S[t] cobre os índices 0..t-1.
    zero = np.zeros((1, x.shape[1]))
    s1 = np.vstack([zero, np.cumsum(x, axis=0)])
    s2 = np.vstack([zero, np.cumsum(x * x, axis=0)])
    sab = np.vstack([zero, zero, np.cumsum(x[:-1] * x[1:], axis=0)])  # pares até t-1
    pares = (t - 1)[:, None]
    soma_a, soma_b = s1[t - 1], s1[t] - x[0]
    cov = sab[t] - soma_a * soma_b / pares
    var = s2[t - 1] - soma_a**2 / pares
    phi = np.divide(cov, var, out=np.zeros_like(cov), where=var > 1e-9)
    media = s1[t] / t[:, None]
    return estimar(x[t - 1], media, phi)


def para_jogo(estimativa: np.ndarray) -> np.ndarray:
    """Arredonda para 6 dezenas distintas em 1..60 (mantém a ordem crescente)."""
    e = np.atleast_2d(np.floor(np.asarray(estimativa, dtype=float) + 0.5).astype(int))
    e = np.clip(np.sort(e, axis=1), 1, N)
    for i in range(1, K):
        e[:, i] = np.maximum(e[:, i], e[:, i - 1] + 1)
    for i in range(K - 1, -1, -1):
        e[:, i] = np.minimum(e[:, i], N - (K - 1 - i))
    return e if np.ndim(estimativa) == 2 else e[0]


# ---------------------------------------------------------------------------
# 2. matriz de transição entre dezenas
# ---------------------------------------------------------------------------
def _presenca(dezenas: np.ndarray) -> np.ndarray:
    m = np.zeros((len(dezenas), N))
    m[np.arange(len(dezenas))[:, None], dezenas - 1] = 1
    return m


def transicoes(dezenas: np.ndarray) -> np.ndarray:
    """T[i, j] = vezes em que j+1 saiu no concurso seguinte a um com i+1."""
    m = _presenca(dezenas)
    return m[:-1].T @ m[1:]


def _notas(t: np.ndarray, saidas: np.ndarray, anterior: np.ndarray) -> np.ndarray:
    linhas = anterior - 1
    p = (t[linhas] + PESO_SUAVIZACAO * P_DEZENA) / (saidas[linhas, None] + PESO_SUAVIZACAO)
    return p.mean(axis=0)


def _seis_maiores(notas: np.ndarray) -> np.ndarray:
    """6 maiores notas; empate vai para a menor dezena."""
    return np.sort(np.argsort(-np.round(notas, 12), kind="stable")[:K] + 1)


def jogos_da_matriz(dezenas: np.ndarray, inicio: int) -> np.ndarray:
    """Jogo da matriz em cada concurso de índice t >= inicio, usando só 0..t-1."""
    t = np.zeros((N, N))
    saidas = np.zeros(N)
    jogos = np.zeros((len(dezenas) - inicio, K), dtype=int)
    for i in range(1, len(dezenas)):
        if i >= inicio:
            jogos[i - inicio] = _seis_maiores(_notas(t, saidas, dezenas[i - 1]))
        t[np.ix_(dezenas[i - 1] - 1, dezenas[i] - 1)] += 1
        saidas[dezenas[i - 1] - 1] += 1
    return jogos


# ---------------------------------------------------------------------------
# 3. o que o acaso faria
# ---------------------------------------------------------------------------
def distribuicao_posicoes() -> np.ndarray:
    """p[i, r-1] = P(i-ésima menor dezena = r) num sorteio honesto (exata)."""
    return np.array([[comb(r - 1, i - 1) * comb(N - r, K - i) / comb(N, K)
                      for r in range(1, N + 1)] for i in range(1, K + 1)])


def distancia_do_acaso(dezenas: np.ndarray) -> tuple[float, float]:
    """Distância média e dezenas perto (por jogo) esperadas de um jogo aleatório."""
    p = distribuicao_posicoes()
    r = np.arange(1, N + 1)
    dif = np.abs(r[:, None] - r[None, :])
    esperada, perto = p @ dif, p @ (dif <= PERTO)  # (posição, dezena sorteada)
    pos = np.arange(K)
    return (float(esperada[pos, dezenas - 1].mean()),
            float(perto[pos, dezenas - 1].sum(axis=1).mean()))


def _estatisticas_dependencia(dezenas: np.ndarray) -> tuple[float, float]:
    """(maior |φ|, afastamento da matriz 60×60 em relação a 'sem memória').

    O esperado sem memória usa a frequência que cada dezena teve no período, e
    não 10%: assim uma dezena quente ou fria não é confundida com dependência
    entre um concurso e o seguinte.
    """
    t = transicoes(dezenas)
    vezes = np.bincount(dezenas.ravel(), minlength=N + 1)[1:]
    esperado = np.outer(vezes, vezes) / len(dezenas)
    desvio = ((t - esperado) ** 2 / np.maximum(esperado, 1e-9)).sum()
    return float(np.abs(memoria(dezenas)).max()), float(desvio)


def testar_dependencia(dezenas: np.ndarray, b: int, seed: int) -> dict[str, Any]:
    """Existe memória? Compara a ordem real com `b` embaralhamentos dos concursos.

    Embaralhar mantém os mesmos resultados (e as mesmas frequências) e destrói
    só a sequência, que é exatamente o que a cadeia de Markov tenta usar.
    """
    obs = _estatisticas_dependencia(dezenas)
    rng = np.random.default_rng(seed)
    sim = np.array([_estatisticas_dependencia(rng.permutation(dezenas)) for _ in range(b)])
    p = [(1 + int((sim[:, k] >= obs[k]).sum())) / (b + 1) for k in range(2)]
    ajustados = holm(p)
    return {
        "embaralhamentos": b,
        "memoria": {"maior_phi": obs[0], "media_acaso": float(sim[:, 0].mean()),
                    "p_mc": p[0], "p_holm": ajustados[0]},
        "matriz": {"estatistica": obs[1], "media_acaso": float(sim[:, 1].mean()),
                   "p_mc": p[1], "p_holm": ajustados[1]},
    }


# ---------------------------------------------------------------------------
def resumo_markov(a: AmostraSorteios, inicio: int = INICIO_PADRAO, b: int = 500,
                  seed: int = 42) -> dict[str, Any]:
    """Ajusta as duas fórmulas, valida concurso a concurso e estima o próximo."""
    n = len(a)
    if n < MINIMO_CONCURSOS:
        raise ValueError(f"são necessários ao menos {MINIMO_CONCURSOS} concursos (há {n})")
    if np.any(np.diff(a.concursos) != 1):
        raise ValueError("há concursos faltando na sequência: a cadeia precisa de "
                         "concursos seguidos (rode `python run.py db atualizar`)")
    if not 10 <= inicio < n:
        raise ValueError(f"inicio deve estar entre 10 e {n - 1}")

    dez = a.dezenas
    reais = dez[inicio:]
    total = len(reais)

    # -- validação passo a passo
    est = estimativas_passo_a_passo(dez, inicio)
    pontos = {
        "markov": est,
        "fixo": np.tile(MEDIA_TEORICA, (total, 1)),
        "matriz": jogos_da_matriz(dez, inicio),
        "repetir": dez[inicio - 1:-1],
    }
    dist = {c: np.abs(p - reais).mean(axis=1) for c, p in pontos.items()}
    ep = float((VAR_ACERTOS / total) ** 0.5)
    modelos = []
    for codigo, nome in MODELOS.items():
        jogos = para_jogo(pontos[codigo])
        acertos = contar_acertos(jogos, reais)
        soma = int(acertos.sum())
        modelos.append({
            "codigo": codigo, "nome": nome,
            "distancia": float(dist[codigo].mean()),
            "perto": float((np.abs(pontos[codigo] - reais) <= PERTO).sum(axis=1).mean()),
            "acertos": soma, "media_acertos": soma / total,
            "ic95_acertos": [soma / total - 1.96 * ep, soma / total + 1.96 * ep],
            "distribuicao": {str(k): int((acertos == k).sum()) for k in range(K + 1)},
            "p_exato": p_exato_superior(soma, total),
        })
    for m, p in zip(modelos, holm([m["p_exato"] for m in modelos])):
        m["p_holm"] = p

    # Ganho da memória: distância da cadeia menos a do padrão fixo (negativo = ajuda).
    dif = dist["markov"] - dist["fixo"]
    ep_dif = float(dif.std(ddof=1) / np.sqrt(total))
    acaso_dist, acaso_perto = distancia_do_acaso(reais)

    # -- fórmula com o histórico todo e estimativa do próximo concurso
    media, phi = dez.mean(axis=0), memoria(dez)
    ic_phi = 1.96 / np.sqrt(n - 1)
    proximo = estimar(dez[-1], media, phi)
    matriz = _seis_maiores(_notas(transicoes(dez),
                                  np.bincount(dez[:-1].ravel(), minlength=N + 1)[1:], dez[-1]))
    return {
        "concursos": n,
        "primeiro_concurso": int(a.concursos[0]),
        "ultimo_concurso": int(a.concursos[-1]),
        "seed": seed,
        "formula": [{
            "posicao": i + 1, "media": float(media[i]), "media_teorica": float(MEDIA_TEORICA[i]),
            "phi": float(phi[i]), "ic95_phi": [float(phi[i] - ic_phi), float(phi[i] + ic_phi)],
        } for i in range(K)],
        "dependencia": testar_dependencia(dez, b, seed),
        "validacao": {
            "primeiro_concurso": int(a.concursos[inicio]), "jogos": total, "perto": PERTO,
            "modelos": modelos,
            "acaso": {"distancia": acaso_dist, "perto": acaso_perto,
                      "acertos": MEDIA_ACERTOS * total, "media_acertos": MEDIA_ACERTOS},
            "ganho_memoria": {"distancia": float(dif.mean()),
                              "ic95": [float(dif.mean() - 1.96 * ep_dif),
                                       float(dif.mean() + 1.96 * ep_dif)]},
        },
        "proximo": {
            "concurso": int(a.concursos[-1]) + 1,
            "anterior": dez[-1].tolist(),
            "estimativa": proximo.tolist(),
            "jogo": para_jogo(proximo).tolist(),
            "jogo_fixo": para_jogo(MEDIA_TEORICA).tolist(),
            "jogo_matriz": matriz.tolist(),
        },
    }
