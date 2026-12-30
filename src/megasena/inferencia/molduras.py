"""As 3 molduras da cartela e os 12 quadrantes contra o acaso.

A cartela 10x6 tem três molduras concêntricas: externa (28 dezenas),
intermediária (20) e miolo (12). Os eixos entre as colunas 5|6 e entre as
dezenas 30|31 cortam cada uma em 4 cantos: E1..E4, I1..I4 e M1..M4 (1 alto
esquerdo, 2 alto direito, 3 baixo esquerdo, 4 baixo direito).

Num sorteio honesto, quantas das 6 bolas caem numa parte com K dezenas é
Hipergeométrica(60, K, 6): média 6K/60 e variância 6·p·(1−p)·54/59, p = K/60.
Em N concursos a soma tem N vezes isso, e o **desvio** é
(saiu − esperado) / desvio padrão. Comparar o desvio, e nunca a contagem
crua, é o que permite pôr lado a lado anos com 43 e com 145 concursos.

O limite do desvio depende de quantas comparações a tela mostra: olhando 12
quadrantes, o maior passa de 2 quase sempre, mesmo no puro acaso.
"""

from __future__ import annotations

from functools import lru_cache
from math import comb
from typing import Any, Sequence

import numpy as np
from scipy import stats

from ..core.constants import DEZENAS_POR_JOGO as K
from ..core.geometry import MOLDURA, MOLDURAS, QUADRANTE_12, QUADRANTES_12
from .dados import AmostraSorteios

N = 60
ESPERADO_MINIMO = 5  # padrões que o acaso daria menos vezes que isso não são comparáveis

# Maior |desvio| que o acaso produz em 95% das vezes (simulação de sorteios
# honestos), conforme o que está sendo comparado ao mesmo tempo.
LIMITES = {"molduras": 2.3, "quadrantes": 2.9}

DEZENAS_MOLDURA = tuple(tuple(n for n in MOLDURA if MOLDURA[n] == m) for m in range(3))
DEZENAS_QUADRANTE = tuple(tuple(n for n in QUADRANTE_12 if QUADRANTE_12[n] == q)
                          for q in QUADRANTES_12)
TAMANHOS = np.array([len(d) for d in DEZENAS_QUADRANTE])
TAMANHOS_MOLDURA = np.array([len(d) for d in DEZENAS_MOLDURA])

# índice do quadrante de cada dezena; a posição 0 não é usada
_INDICE = np.array([0] + [QUADRANTES_12.index(QUADRANTE_12[n]) for n in range(1, N + 1)])


def contar_quadrantes(dezenas: Sequence[Sequence[int]] | np.ndarray) -> np.ndarray:
    """(n, 12) quantas das 6 dezenas de cada concurso caem em cada quadrante."""
    d = np.asarray(dezenas, dtype=int).reshape(-1, K)
    contagem = np.zeros((len(d), 12), dtype=int)
    np.add.at(contagem, (np.arange(len(d))[:, None], _INDICE[d]), 1)
    return contagem


def somar_molduras(quadrantes: np.ndarray) -> np.ndarray:
    """(..., 12) -> (..., 3): os 4 cantos de cada moldura somados."""
    return quadrantes.reshape(*quadrantes.shape[:-1], 3, 4).sum(axis=-1)


def esperado(concursos: Any, tamanho: Any) -> Any:
    return np.asarray(concursos) * K * np.asarray(tamanho) / N


def desvio(saiu: Any, concursos: Any, tamanho: Any) -> Any:
    """(saiu − esperado) em desvios padrão do sorteio honesto."""
    p = np.asarray(tamanho) / N
    variancia = np.asarray(concursos) * K * p * (1 - p) * (N - K) / (N - 1)
    return (np.asarray(saiu) - esperado(concursos, tamanho)) / np.sqrt(variancia)


@lru_cache(maxsize=1)
def chance_padroes() -> dict[tuple[int, int, int], float]:
    """Os 28 padrões (externa, intermediária, miolo) e a chance exata de cada um."""
    e, i, m = (int(t) for t in TAMANHOS_MOLDURA)
    return {(a, b, K - a - b): comb(e, a) * comb(i, b) * comb(m, K - a - b) / comb(N, K)
            for a in range(K + 1) for b in range(K + 1 - a)}


@lru_cache(maxsize=1)
def chance_ocupados() -> dict[int, float]:
    """Chance exata de um sorteio ocupar 1..6 dos 12 quadrantes."""
    # vias[usadas][ocupados]: jogos parciais, um quadrante de cada vez
    vias = [[0] * (K + 1) for _ in range(K + 1)]
    vias[0][0] = 1
    for t in (int(t) for t in TAMANHOS):
        novas = [linha[:] for linha in vias]
        for usadas in range(K):
            for ocupados in range(K):
                for k in range(1, min(t, K - usadas) + 1):
                    novas[usadas + k][ocupados + 1] += vias[usadas][ocupados] * comb(t, k)
        vias = novas
    return {o: vias[K][o] / comb(N, K) for o in range(1, K + 1)}


def _qui2_padroes(padroes: list[dict[str, Any]]) -> dict[str, Any]:
    """Qui-quadrado dos padrões; os de esperado < 5 entram somados numa casa só."""
    casas = [(p["qtd"], p["esperado"]) for p in padroes if p["comparavel"]]
    raros = [(p["qtd"], p["esperado"]) for p in padroes if not p["comparavel"]]
    if raros:
        soma = (sum(q for q, _ in raros), sum(e for _, e in raros))
        if soma[1] < ESPERADO_MINIMO and casas:
            menor = min(range(len(casas)), key=lambda i: casas[i][1])
            soma = (soma[0] + casas[menor][0], soma[1] + casas.pop(menor)[1])
        casas.append(soma)
    if len(casas) < 2:
        return {"qui2": None, "gl": 0, "p_valor": None}
    estat = sum((q - e) ** 2 / e for q, e in casas)
    return {"qui2": estat, "gl": len(casas) - 1,
            "p_valor": float(stats.chi2.sf(estat, len(casas) - 1))}


def resumo_molduras(sorteios: Sequence[Sequence[int]] | np.ndarray) -> dict[str, Any] | None:
    """Molduras, quadrantes, 28 padrões e quadrantes ocupados de um conjunto de sorteios.

    Serve para qualquer recorte (um ano, um período, o histórico inteiro):
    quem chama já filtrou. Devolve None sem nenhum sorteio.
    """
    if len(sorteios) == 0:
        return None
    por_concurso = contar_quadrantes(sorteios)
    n = len(por_concurso)
    por_moldura = somar_molduras(por_concurso)

    def partes(contagem: np.ndarray, nomes, dezenas, limite: float) -> list[dict[str, Any]]:
        saiu = contagem.sum(axis=0)
        itens = []
        for j, nome in enumerate(nomes):
            tamanho = len(dezenas[j])
            z = float(desvio(saiu[j], n, tamanho))
            itens.append({"id": nome, "dezenas": list(dezenas[j]), "saiu": int(saiu[j]),
                          "esperado": float(esperado(n, tamanho)), "desvio": z,
                          "fora": abs(z) > limite})
        return itens

    molduras = partes(por_moldura, MOLDURAS, DEZENAS_MOLDURA, LIMITES["molduras"])
    for j, item in enumerate(molduras):
        qtd = np.bincount(por_moldura[:, j], minlength=K + 1)
        chance = stats.hypergeom(N, len(DEZENAS_MOLDURA[j]), K).pmf(range(K + 1))
        item["por_concurso"] = [{"k": k, "qtd": int(qtd[k]), "esperado": float(chance[k] * n)}
                                for k in range(K + 1)]

    vistos, vezes = np.unique(por_moldura, axis=0, return_counts=True)
    conta = {tuple(int(x) for x in v): int(q) for v, q in zip(vistos, vezes)}
    padroes = [{"padrao": list(p), "qtd": conta.get(p, 0), "pct": conta.get(p, 0) / n,
                "pct_acaso": chance, "esperado": chance * n,
                "comparavel": chance * n >= ESPERADO_MINIMO}
               for p, chance in chance_padroes().items()]
    padroes.sort(key=lambda p: (-p["qtd"], -p["esperado"]))

    ocupados = np.bincount((por_concurso > 0).sum(axis=1), minlength=K + 1)
    return {
        "concursos": n,
        "molduras": molduras,
        "quadrantes": partes(por_concurso, QUADRANTES_12, DEZENAS_QUADRANTE, LIMITES["quadrantes"]),
        "padroes": padroes,
        "teste_padroes": _qui2_padroes(padroes),
        "ocupados": [{"k": k, "qtd": int(ocupados[k]), "esperado": c * n}
                     for k, c in chance_ocupados().items()],
        "limites": dict(LIMITES),
    }


# ---------------------------------------------------------------------------
# Ano a ano
# ---------------------------------------------------------------------------
# Com a grade inteira na tela o limite sobe: são 3 × 31 e 12 × 31 comparações.
LIMITES_ANOS = {"molduras": 3.4, "quadrantes": 3.9}


def contagem_por_ano(amostra: AmostraSorteios) -> tuple[list[int], np.ndarray, np.ndarray]:
    """(anos, concursos de cada ano, (anos, 12) quanto saiu em cada quadrante)."""
    ano_de_cada = np.array([int(d[:4]) for d in amostra.datas], dtype=int)
    anos, indice = np.unique(ano_de_cada, return_inverse=True)
    saiu = np.zeros((len(anos), 12), dtype=int)
    np.add.at(saiu, indice, contar_quadrantes(amostra.dezenas))
    return [int(a) for a in anos], np.bincount(indice, minlength=len(anos)), saiu


def molduras_por_ano(amostra: AmostraSorteios) -> dict[str, Any]:
    """Quanto saiu, o esperado e o desvio de cada parte em cada ano, e no total.

    O último ano fica incompleto até sair o sorteio de 31 de dezembro (ou o
    primeiro do ano seguinte).
    """
    anos, concursos, quadrantes = contagem_por_ano(amostra)
    if not anos:
        return {"anos": [], "total": None}

    def linha(n: int, saiu: np.ndarray) -> dict[str, Any]:
        partes = {"molduras": (somar_molduras(saiu), TAMANHOS_MOLDURA), "quadrantes": (saiu, TAMANHOS)}
        return {"concursos": int(n), **{
            nome: {"saiu": contagem.tolist(), "esperado": esperado(n, tamanhos).tolist(),
                   "desvio": desvio(contagem, n, tamanhos).tolist()}
            for nome, (contagem, tamanhos) in partes.items()}}

    ultima = max(amostra.datas)
    return {
        "partes": {"molduras": list(MOLDURAS), "quadrantes": list(QUADRANTES_12)},
        "dezenas": {"molduras": TAMANHOS_MOLDURA.tolist(), "quadrantes": TAMANHOS.tolist()},
        "anos": [{"ano": ano, "completo": ano < anos[-1] or ultima[5:] == "12-31",
                  **linha(concursos[i], quadrantes[i])} for i, ano in enumerate(anos)],
        "total": linha(len(amostra), quadrantes.sum(axis=0)),
        "ultimo_concurso": int(amostra.concursos.max()),
        "limites": dict(LIMITES),
        "limites_anos": dict(LIMITES_ANOS),
    }


def csv_por_ano(por_ano: dict[str, Any]) -> str:
    """Uma linha por ano e parte, com `;` e vírgula decimal, para abrir direto no Excel."""
    def numero(x: float, casas: int) -> str:
        return f"{x:.{casas}f}".replace(".", ",")

    linhas = ["ano;concursos;ano_completo;tipo;parte;dezenas;saiu;esperado;desvio"]
    for a in por_ano["anos"]:
        for tipo, nome_tipo in (("molduras", "moldura"), ("quadrantes", "quadrante")):
            for j, parte in enumerate(por_ano["partes"][tipo]):
                v = a[tipo]
                linhas.append(";".join(map(str, (
                    a["ano"], a["concursos"], "sim" if a["completo"] else "não", nome_tipo, parte,
                    por_ano["dezenas"][tipo][j], v["saiu"][j], numero(v["esperado"][j], 1),
                    numero(v["desvio"][j], 2)))))
    return "\r\n".join(linhas) + "\r\n"
