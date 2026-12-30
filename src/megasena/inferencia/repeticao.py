"""Uma moldura ou quadrante forte num ano continua forte no seguinte?

Se o desvio de um ano dissesse algo sobre o próximo, anos vizinhos teriam
desvios parecidos. Cada teste resume isso num número e o compara com
históricos honestos simulados do mesmo tamanho (os mesmos concursos por ano).
São cinco testes, então o p-valor é corrigido por Holm: em dados aleatórios,
a chance de **qualquer** alarme falso fica em 5%.

O par E2 + M3 é outro caso. Ele chamou atenção olhando os concursos 1 a 3099
(saíram juntos 482 vezes contra 415 do acaso), e os mesmos dados que levantam
uma suspeita não servem para confirmá-la. Por isso ele é contado do zero, só a
partir do concurso 3100, por um teste sequencial: a razão entre a chance dos
resultados novos se o excesso for real e se for acaso. Ela pode ser
olhada a cada sorteio; no acaso, passar de 20 alguma vez tem chance menor que 5%.
"""

from __future__ import annotations

from math import comb, exp, log
from typing import Any

import numpy as np

from ..core.constants import DEZENAS_POR_JOGO as K
from ..core.geometry import QUADRANTES_12
from .dados import AmostraSorteios
from .molduras import (
    N,
    TAMANHOS,
    TAMANHOS_MOLDURA,
    chance_padroes,
    contar_quadrantes,
    desvio,
    somar_molduras,
)

ALFA = 0.05
PAR = ("E2", "M3")
PAR_DESDE = 3100          # primeiro concurso que não ajudou a levantar a suspeita
PAR_DESCOBERTA = (482, 3099)
RAZAO_ALARME = 20.0       # 1 / 5%

_IDS_PADRAO = {p: i for i, p in enumerate(chance_padroes())}
_CHANCES = np.array(list(chance_padroes().values()))
_PADRAO = np.zeros((K + 1, K + 1), dtype=int)
for (_e, _i, _m), _id in _IDS_PADRAO.items():
    _PADRAO[_e, _i] = _id

TESTES_REPETICAO = {
    "molduras": "O desvio das 3 molduras se repete no ano seguinte",
    "quadrantes": "O desvio dos 12 quadrantes se repete no ano seguinte",
    "campea_moldura": "A moldura mais forte de um ano segue acima do esperado no outro",
    "campeao_quadrante": "O quadrante mais forte de um ano segue acima do esperado no outro",
    "padroes": "Os 28 padrões externa-intermediária-miolo se repetem no ano seguinte",
}


def _estatisticas(por_concurso: np.ndarray, ano: np.ndarray, concursos: np.ndarray,
                  vizinhos: np.ndarray) -> np.ndarray:
    """Os cinco números, na ordem de `TESTES_REPETICAO`. Maior = mais repetição.

    `ano` é o índice do ano de cada concurso; `vizinhos`, os índices i em que o
    ano i+1 da lista é mesmo o seguinte.
    """
    a = len(concursos)
    quadrantes = np.stack([np.bincount(ano, weights=por_concurso[:, j], minlength=a)
                           for j in range(12)], axis=1)
    n = concursos[:, None]
    z_q = desvio(quadrantes, n, TAMANHOS)
    z_m = desvio(somar_molduras(quadrantes), n, TAMANHOS_MOLDURA)
    molduras = somar_molduras(por_concurso)
    padrao = _PADRAO[molduras[:, 0], molduras[:, 1]]
    qtd = np.bincount(ano * len(_CHANCES) + padrao, minlength=a * len(_CHANCES)).reshape(a, -1)
    # padrões raros pesam pouco: sem dividir pela raiz do esperado, um caso não domina a soma
    z_p = (qtd - n * _CHANCES) / np.sqrt(n)

    def seguinte(z: np.ndarray) -> float:
        return float((z[vizinhos] * z[vizinhos + 1]).mean())

    def campea(z: np.ndarray) -> float:
        return float(z[vizinhos + 1, z[vizinhos].argmax(axis=1)].mean())

    return np.array([seguinte(z_m), seguinte(z_q), campea(z_m), campea(z_q), seguinte(z_p)])


def _sorteios_honestos(n: int, rng: np.random.Generator) -> np.ndarray:
    """(n, 6) dezenas sem repetição: sorteia com reposição e descarta as repetidas."""
    prontos: list[np.ndarray] = []
    faltam = n
    while faltam > 0:
        d = np.sort(rng.integers(1, N + 1, size=(int(faltam * 1.4) + 20, K)), axis=1)
        bons = d[(np.diff(d, axis=1) > 0).all(axis=1)][:faltam]
        prontos.append(bons)
        faltam -= len(bons)
    return np.concatenate(prontos)


def _anos(amostra: AmostraSorteios) -> tuple[list[int], np.ndarray, np.ndarray, np.ndarray]:
    anos, ano = np.unique([int(d[:4]) for d in amostra.datas], return_inverse=True)
    return ([int(x) for x in anos], ano, np.bincount(ano), np.flatnonzero(np.diff(anos) == 1))


def simular_acaso(amostra: AmostraSorteios, b: int = 1000, seed: int | None = 42) -> np.ndarray:
    """(b, 5) os cinco números em `b` históricos honestos com os mesmos anos."""
    _, ano, concursos, vizinhos = _anos(amostra)
    rng = np.random.default_rng(seed)
    return np.array([_estatisticas(contar_quadrantes(_sorteios_honestos(len(ano), rng)),
                                   ano, concursos, vizinhos) for _ in range(b)])


def holm(p: np.ndarray) -> np.ndarray:
    ordem = np.argsort(p)
    ajustado = np.empty(len(p))
    ajustado[ordem] = np.minimum(1, np.maximum.accumulate((len(p) - np.arange(len(p))) * p[ordem]))
    return ajustado


def testar_repeticao(amostra: AmostraSorteios, b: int = 1000, seed: int | None = 42,
                     acaso: np.ndarray | None = None) -> dict[str, Any]:
    """Os cinco testes de um ano para o outro, com p de Monte Carlo e correção de Holm.

    `acaso` reaproveita uma simulação já feita com os mesmos anos.
    """
    anos, ano, concursos, vizinhos = _anos(amostra)
    if len(vizinhos) < 2:
        raise ValueError("são precisos ao menos 3 anos seguidos para testar a repetição")
    nulos = simular_acaso(amostra, b, seed) if acaso is None else acaso
    obs = _estatisticas(contar_quadrantes(amostra.dezenas), ano, concursos, vizinhos)
    p = ((nulos >= obs - 1e-12).sum(axis=0) + 1) / (len(nulos) + 1)
    ajustado = holm(p)
    return {
        "de": anos[0], "ate": anos[-1], "pares_de_anos": int(len(vizinhos)),
        "simulacoes": int(len(nulos)), "alfa": ALFA,
        "testes": [{"id": nome, "pergunta": texto, "valor": float(obs[i]),
                    "acaso_medio": float(nulos[:, i].mean()),
                    "acaso_95": float(np.quantile(nulos[:, i], 0.95)),
                    "p_valor": float(p[i]), "p_ajustado": float(ajustado[i]),
                    "repete": bool(ajustado[i] < ALFA)}
                   for i, (nome, texto) in enumerate(TESTES_REPETICAO.items())],
    }


def chance_do_par(par: tuple[str, str] = PAR) -> float:
    """Chance exata de um sorteio ter dezenas nos dois quadrantes ao mesmo tempo."""
    a, b = (int(TAMANHOS[QUADRANTES_12.index(q)]) for q in par)
    fora = [comb(N - t, K) / comb(N, K) for t in (a, b, a + b)]
    return 1 - fora[0] - fora[1] + fora[2]


def acompanhar_par(amostra: AmostraSorteios, desde: int = PAR_DESDE) -> dict[str, Any]:
    """O par E2 + M3 contado só nos concursos que vieram depois da suspeita."""
    p0, p1 = chance_do_par(), PAR_DESCOBERTA[0] / PAR_DESCOBERTA[1]
    novos = np.asarray(amostra.concursos) >= desde
    q = contar_quadrantes(amostra.dezenas[novos])
    juntos = (q[:, [QUADRANTES_12.index(x) for x in PAR]] > 0).all(axis=1)
    n, vezes = len(juntos), int(juntos.sum())
    ganho, perda = log(p1 / p0), log((1 - p1) / (1 - p0))
    caminho = np.cumsum(np.where(juntos, ganho, perda))
    # vale o primeiro limite cruzado; depois disso a conta não muda de ideia
    cruzou = np.flatnonzero(np.abs(caminho) >= log(RAZAO_ALARME))
    if n == 0:
        situacao = "aguardando"
    elif not len(cruzou):
        situacao = "acompanhando"
    else:
        situacao = "confirmado" if caminho[cruzou[0]] > 0 else "descartado"
    return {
        "par": list(PAR), "desde": desde, "concursos": n, "juntos": vezes,
        "esperado": n * p0, "chance": p0, "situacao": situacao,
        "razao": exp(float(caminho[-1])) if n else 1.0, "razao_alarme": RAZAO_ALARME,
        "descoberta": {"juntos": PAR_DESCOBERTA[0], "concursos": PAR_DESCOBERTA[1],
                       "esperado": PAR_DESCOBERTA[1] * p0},
        # em média, quantos concursos até descartar se for só acaso
        "concursos_para_decidir": -log(RAZAO_ALARME) / (p0 * ganho + (1 - p0) * perda),
    }
