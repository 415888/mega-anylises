"""Ferramenta do agente `analista-padroes`: o que os sorteios e os prêmios dizem sobre as regras.

    python agente/padroes.py            # cerca de 25 s
    python agente/padroes.py --json     # o que o agente lê

Fica fora de `src/` de propósito: serve para decidir dentro do projeto e não vai para o
app publicado, o site do PC nem a imagem Docker.

Duas perguntas diferentes, cada uma com o seu acaso:

**1. Os sorteios têm padrão?** Quinze características de cada concurso (soma,
linhas ocupadas, finais, duplas...) são comparadas com históricos honestos
simulados. Quem olha quinze coisas acha alguma "estranha" por sorte, então o
p-valor é corrigido para a família inteira pelo menor p de cada simulação
(Westfall-Young), que leva em conta que as características se parecem. Um desvio
só é chamado de consistente se aparece também em cada metade do histórico.

**2. A regra muda o prêmio?** Nenhuma regra muda a chance de acertar. Mas quina e
quadra dividem um valor fixo entre os ganhadores, e as pessoas não escolhem as
dezenas ao acaso. O banco tem ganhadores e arrecadação, então dá para medir

    procura = ganhadores / ganhadores esperados se todos jogassem ao acaso

em cada concurso, e ver se os sorteios que passam numa regra têm menos gente
dividindo. A regra "pouco procuradas" aprende o peso de cada dezena e é testada só
em concursos posteriores aos usados para aprender.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from math import exp
from pathlib import Path
from typing import Any

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from megasena import config
from megasena.core.constants import PRIMOS, UNIVERSO
from megasena.core.geometry import QUADRANTE, REGIAO
from megasena.core.rules import RULESET_PETREAS, RuleSet, validar
from megasena.db.caderno import P_FAIXA
from megasena.engine import MegaSenaEngine
from megasena.inferencia.dados import (
    AmostraSorteios,
    _conectar_leitura,
    carregar_amostra,
    checar_dados,
)
from megasena.inferencia.hipoteses import K, N
from megasena.inferencia.montecarlo import simular_matriz
from megasena.inferencia.testes import agrupar_celulas, holm

ALFA = 0.05
LIMITROFE = 0.10           # entre ALFA e isto, fica em observação até haver mais concursos
B_PADRAO = 2000
AMOSTRA_JOGOS = 20_000     # jogos ao acaso para medir quanto cada regra corta
MINIMO_PREMIOS = 300       # concursos com preço e rateio para medir a procura
APRENDER_ANTES = 200       # concursos só de aprendizado antes do primeiro teste
BLOCO = 50                 # a cada bloco, os pesos são reaprendidos com o passado
RIDGE = 5.0
DATAS = 31                 # dezenas que cabem num dia do mês
CORTE_MINIMO = 0.05        # regra que corta menos que isto não faz diferença
RECENTES = 100             # concursos que dizem quanto da arrecadação vai hoje para quina e quadra


# ---------------------------------------------------------------------------
# características de um concurso (matriz n x 6, em ordem crescente -> códigos)
# ---------------------------------------------------------------------------
_REGIOES = sorted(set(REGIAO.values()))
_QUAD = np.array([0] + [QUADRANTE[n] - 1 for n in UNIVERSO])
_REG = np.array([0] + [_REGIOES.index(REGIAO[n]) for n in UNIVERSO])
_PRIMO = np.array([n in PRIMOS for n in range(N + 1)])


def _por_grupo(grupo: np.ndarray, k: int) -> np.ndarray:
    """Quantas das 6 dezenas caem em cada um dos k grupos."""
    return (grupo[:, :, None] == np.arange(k)).sum(axis=1)


def _linhas(m: np.ndarray) -> np.ndarray:
    return (_por_grupo((m - 1) // 10, 6) > 0).sum(axis=1)


def _finais(m: np.ndarray) -> np.ndarray:
    return (_por_grupo((m - 1) % 10, 10) > 0).sum(axis=1)


def _seguidas(m: np.ndarray) -> np.ndarray:
    return (np.diff(m, axis=1) == 1).sum(axis=1)


def _repetidas(m: np.ndarray) -> np.ndarray:
    return (m[1:, :, None] == m[:-1, None, :]).any(axis=2).sum(axis=1)


def _duplas(m: np.ndarray) -> np.ndarray:
    i, j = np.triu_indices(K, 1)
    return ((m[:, i] - 1) * N + m[:, j] - 1).ravel()


@dataclass(frozen=True)
class Caracteristica:
    codigo: str
    nome: str
    fn: Callable[[np.ndarray], np.ndarray]
    celulas: int
    rotulo: Callable[[int], str] = str


def _faixa(inicio: int, largura: int) -> Callable[[int], str]:
    return lambda i: f"{inicio + i * largura}–{inicio + (i + 1) * largura - 1}"


CARACTERISTICAS: tuple[Caracteristica, ...] = (
    Caracteristica("frequencia", "Frequência das dezenas", lambda m: m.ravel() - 1, N,
                   lambda i: f"{i + 1:02d}"),
    Caracteristica("duplas", "Duplas que saem juntas", _duplas, N * N,
                   lambda i: f"{i // N + 1:02d}+{i % N + 1:02d}"),
    Caracteristica("soma", "Soma das dezenas", lambda m: (m.sum(axis=1) - 21) // 20, 17, _faixa(21, 20)),
    Caracteristica("pares", "Quantidade de pares", lambda m: (m % 2 == 0).sum(axis=1), 7),
    Caracteristica("primos", "Quantidade de primos", lambda m: _PRIMO[m].sum(axis=1), 7),
    Caracteristica("datas", f"Dezenas de 1 a {DATAS}", lambda m: (m <= DATAS).sum(axis=1), 7),
    Caracteristica("multiplos3", "Múltiplos de 3", lambda m: (m % 3 == 0).sum(axis=1), 7),
    Caracteristica("linhas", "Linhas da cartela ocupadas", _linhas, 7),
    Caracteristica("finais", "Finais (colunas) diferentes", _finais, 7),
    Caracteristica("quadrante", "Maior quantidade num quadrante",
                   lambda m: _por_grupo(_QUAD[m], 4).max(axis=1), 7),
    Caracteristica("regiao", "Maior quantidade numa região",
                   lambda m: _por_grupo(_REG[m], 9).max(axis=1), 7),
    Caracteristica("seguidas", "Pares de dezenas seguidas", _seguidas, 6),
    Caracteristica("amplitude", "Distância da menor à maior",
                   lambda m: (m[:, -1] - m[:, 0]) // 5, 12, _faixa(0, 5)),
    Caracteristica("salto", "Maior salto entre vizinhas",
                   lambda m: np.diff(m, axis=1).max(axis=1) // 4, 14, _faixa(0, 4)),
    Caracteristica("repetidas", "Repetidas do concurso anterior", _repetidas, 7),
)


# ---------------------------------------------------------------------------
# 1. os sorteios têm padrão?
# ---------------------------------------------------------------------------
def _contar(m: np.ndarray, corte: int) -> list[np.ndarray]:
    """Contagens de cada característica em cada metade do histórico: (2, células)."""
    metades = (m[:corte], m[corte:])
    return [np.stack([np.bincount(c.fn(x), minlength=c.celulas) for x in metades])
            for c in CARACTERISTICAS]


def _p_por_posto(s: np.ndarray) -> np.ndarray:
    """p de cada linha contra todas as linhas (a linha 0 é o histórico real)."""
    # arredondar faz valores iguais a menos de erro numérico contarem como empate
    return stats.rankdata(-np.round(s, 9), method="max", axis=0) / len(s)


def _grupos(rotulos: list[str], esperado: np.ndarray) -> tuple[list[str], np.ndarray]:
    """Junta células vizinhas raras; devolve os rótulos e a célula final de cada uma."""
    nomes, _, esp = agrupar_celulas(rotulos, esperado, esperado)
    limites = np.cumsum(esp)[:-1]
    meio = np.cumsum(esperado) - esperado / 2
    return nomes, np.searchsorted(limites, meio)


def varrer_sorteios(a: AmostraSorteios, b: int = B_PADRAO, seed: int = 42) -> dict[str, Any]:
    """Compara cada característica com `b` históricos honestos do mesmo tamanho."""
    rng = np.random.default_rng(seed)
    n = len(a)
    corte = n // 2
    historicos = [_contar(a.dezenas, corte)]
    historicos += [_contar(simular_matriz(n, rng), corte) for _ in range(b)]

    total, metades, achados = [], [], []
    for i, c in enumerate(CARACTERISTICAS):
        cont = np.stack([h[i] for h in historicos])                      # (b+1, 2, células)
        usadas = np.flatnonzero(cont.sum(axis=(0, 1)))
        cont = cont[:, :, usadas].astype(float)
        nomes, grupo = _grupos([c.rotulo(int(u)) for u in usadas], cont[1:].sum(axis=1).mean(axis=0))
        junto = np.stack([cont[:, :, grupo == g].sum(axis=2) for g in range(len(nomes))], axis=2)
        esp = junto[1:].mean(axis=0)                                     # (2, grupos)
        tudo, esp_tudo = junto.sum(axis=1), esp.sum(axis=0)
        total.append(((tudo - esp_tudo) ** 2 / esp_tudo).sum(axis=1))
        metades.append(((junto - esp) ** 2 / esp).sum(axis=2))
        residuo = (tudo[0] - esp_tudo) / junto[1:].sum(axis=1).std(axis=0)
        achados.append([
            {"valor": nomes[g], "vezes": int(tudo[0, g]), "esperado": float(esp_tudo[g]),
             "desvios": float(residuo[g])}
            for g in np.argsort(-np.abs(residuo))[:3]
        ])

    p = _p_por_posto(np.stack(total, axis=1))
    menor = p.min(axis=1)
    p_metades = np.stack([_p_por_posto(s)[0] for s in metades])          # (características, 2)
    padroes = []
    for i, c in enumerate(CARACTERISTICAS):
        familia = float((menor <= p[0, i] + 1e-12).mean())
        if familia >= ALFA:
            veredito = "limítrofe" if familia < LIMITROFE else "acaso"
        else:
            veredito = "consistente" if (p_metades[i] < ALFA).all() else "investigar"
        padroes.append({
            "codigo": c.codigo, "nome": c.nome, "p": float(p[0, i]), "p_familia": familia,
            "p_metades": [float(x) for x in p_metades[i]], "veredito": veredito,
            "maiores_desvios": achados[i],
        })
    padroes.sort(key=lambda r: r["p"])
    return {"concursos": n, "simulacoes": b, "divisa": int(a.concursos[corte]), "padroes": padroes}


# ---------------------------------------------------------------------------
# 2. a regra muda o prêmio?
# ---------------------------------------------------------------------------
@dataclass
class Procura:
    """Concursos com preço da aposta conhecido e quanta gente acertou em cada um."""

    concursos: np.ndarray
    dezenas: np.ndarray
    anteriores: np.ndarray   # dezenas do concurso anterior a cada um
    quadra: np.ndarray       # log(ganhadores / esperados se todos jogassem ao acaso)
    quina: np.ndarray
    parte_quina: float       # parte da arrecadação paga na quina, nos concursos recentes
    parte_quadra: float

    def __len__(self) -> int:
        return len(self.concursos)


def ler_procura(caminho: str | Path, a: AmostraSorteios) -> Procura:
    con = _conectar_leitura(caminho)
    try:
        linhas = con.execute(
            "SELECT c.numero, c.valor_arrecadado,"
            " (SELECT valor FROM preco_aposta WHERE a_partir_de <= c.numero"
            "  ORDER BY a_partir_de DESC LIMIT 1) AS preco,"
            " q.ganhadores, q.valor_premio, d.ganhadores, d.valor_premio"
            " FROM concurso c JOIN rateio q ON q.concurso = c.numero AND q.faixa = 2"
            " JOIN rateio d ON d.concurso = c.numero AND d.faixa = 3"
            " WHERE c.valor_arrecadado > 0 AND preco IS NOT NULL ORDER BY c.numero").fetchall()
    finally:
        con.close()
    onde = {int(c): i for i, c in enumerate(a.concursos)}
    linhas = [r for r in linhas if onde.get(r[0], 0) > 0]   # o 1º da amostra não tem anterior
    v = np.array(linhas, dtype=float).reshape(len(linhas), 7)
    pos = np.array([onde[int(c)] for c in v[:, 0]], dtype=int)
    apostas = v[:, 1] / v[:, 2] if len(v) else np.zeros(0)

    def razao(ganhadores: np.ndarray, faixa: str) -> np.ndarray:
        # +0,5 evita log de zero quando ninguém acerta
        return np.log((ganhadores + 0.5) / (apostas * P_FAIXA[faixa] + 0.5))

    hoje = v[-RECENTES:]
    venda = hoje[:, 1].sum() or 1.0
    return Procura(
        concursos=v[:, 0].astype(int), dezenas=a.dezenas[pos], anteriores=a.dezenas[pos - 1],
        quadra=razao(v[:, 5], "quadra"), quina=razao(v[:, 3], "quina"),
        parte_quina=float((hoje[:, 3] * hoje[:, 4]).sum() / venda),
        parte_quadra=float((hoje[:, 5] * hoje[:, 6]).sum() / venda),
    )


def pesos_procura(dezenas: np.ndarray, quadra: np.ndarray) -> np.ndarray:
    """Peso de cada dezena na procura (regressão ridge); positivo = mais jogada."""
    x = np.zeros((len(dezenas), N))
    np.put_along_axis(x, dezenas - 1, 1.0, axis=1)
    x -= K / N
    w = np.linalg.solve(x.T @ x + RIDGE * np.eye(N), x.T @ (quadra - quadra.mean()))
    return w - w.mean()


def _nota(dezenas: np.ndarray, pesos: np.ndarray) -> np.ndarray:
    return pesos[dezenas - 1].sum(axis=1)


def notas_so_com_passado(p: Procura, jogos: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Nota de procura de cada concurso e a mediana dos jogos, com pesos só do passado."""
    nota, mediana = np.full(len(p), np.nan), np.full(len(p), np.nan)
    for ini in range(APRENDER_ANTES, len(p), BLOCO):
        w = pesos_procura(p.dezenas[:ini], p.quadra[:ini])
        fim = ini + BLOCO
        nota[ini:fim] = _nota(p.dezenas[ini:fim], w)
        mediana[ini:fim] = np.median(_nota(jogos, w))
    return nota, mediana


Filtro = Callable[[np.ndarray, np.ndarray], np.ndarray]  # (dezenas, anteriores) -> passa?


@dataclass(frozen=True)
class Candidata:
    codigo: str
    nome: str
    filtro: Filtro


CANDIDATAS: tuple[Candidata, ...] = (
    Candidata("datas", f"No máximo 3 dezenas de 1 a {DATAS}", lambda m, _: (m <= DATAS).sum(axis=1) <= 3),
    Candidata("soma", "Soma de 116 a 250", lambda m, _: (abs(m.sum(axis=1) - 183) <= 67)),
    Candidata("amplitude", "Pelo menos 35 entre a menor e a maior", lambda m, _: m[:, -1] - m[:, 0] >= 35),
    Candidata("linhas", "Dezenas em 4 ou mais linhas", lambda m, _: _linhas(m) >= 4),
    Candidata("seguidas", "Nenhuma dezena seguida", lambda m, _: _seguidas(m) == 0),
    Candidata("repetidas", "No máximo 1 repetida do concurso anterior",
              lambda m, ant: (m[:, :, None] == ant[:, None, :]).any(axis=2).sum(axis=1) <= 1),
)

# As regras que o app já tem, medidas pela mesma régua do prêmio.
ATUAIS: tuple[tuple[str, str, Callable[[RuleSet], RuleSet]], ...] = (
    ("petreas", "Regras fixas", lambda rs: rs.com_opcional(None)),
    ("impares3", "Fixas + 3 ímpares (padrão do site)", lambda rs: rs.com_opcional("impares", 3)),
    ("bonus", "Fixas + regra bônus", lambda rs: rs.com_opcional(None).com_bonus()),
    ("virada", "Fixas + Virada", lambda rs: rs.com_opcional("virada")),
    ("12m", "Fixas + 12 meses", lambda rs: rs.com_opcional("12m")),
    ("freq", "Fixas + FREQ", lambda rs: rs.com_opcional("freq")),
    ("colunas", "Fixas + Colunas", lambda rs: rs.com_opcional("colunas")),
    ("score", "Fixas + Score regional", lambda rs: rs.com_opcional("score")),
)


def _aprova(m: np.ndarray, rs: RuleSet) -> np.ndarray:
    return np.array([validar([int(x) for x in j], rs).ok for j in m], dtype=bool)


def _efeito(p: Procura, passa: np.ndarray, usar: np.ndarray | None = None) -> dict[str, Any] | None:
    """Prêmio da quina nos concursos que passam ÷ nos que não passam (média geométrica).

    `centavos_por_real` traduz isso para quem aposta: quanto a mais volta, em média,
    por real, em quina e quadra, contra um jogo ao acaso. Um jogo que faz quina tem 5
    das 6 dezenas sorteadas (na quadra, 4), então só essa parte do efeito é dele.
    """
    usar = np.ones(len(p), dtype=bool) if usar is None else usar
    quina, quadra = p.quina[usar], p.quadra[usar]
    passa = passa[usar]
    sim, nao = quina[passa], quina[~passa]
    if min(len(sim), len(nao)) < 10:
        return None
    t = stats.ttest_ind(sim, nao, equal_var=False)
    ic = t.confidence_interval(0.95)
    ganho = p.parte_quina * (exp(-5 / 6 * (sim.mean() - quina.mean())) - 1)
    ganho += p.parte_quadra * (exp(-4 / 6 * (quadra[passa].mean() - quadra.mean())) - 1)
    return {"premio_quina": exp(-(sim.mean() - nao.mean())),
            "ic95": [exp(-ic.high), exp(-ic.low)], "p": float(t.pvalue),
            "centavos_por_real": 100 * ganho, "passam": len(sim), "nao_passam": len(nao)}


def _veredito(r: dict[str, Any]) -> str:
    e = r["efeito"]
    if r["corta"] < CORTE_MINIMO:
        return "quase não corta"
    if e is None:
        return "sem dados"
    if e["p_holm"] >= ALFA:
        return "neutra"
    return "aumenta o prêmio" if e["premio_quina"] > 1 else "diminui o prêmio"


def avaliar_regras(a: AmostraSorteios, p: Procura, ruleset: RuleSet = RULESET_PETREAS,
                   seed: int = 42) -> dict[str, Any]:
    """Quanto cada regra corta, se os sorteios passam como o acaso, e o efeito no prêmio."""
    rng = np.random.default_rng(seed)
    jogos = simular_matriz(AMOSTRA_JOGOS, rng)
    ant_jogos = np.broadcast_to(a.dezenas[-1], jogos.shape)
    fixas = _aprova(jogos, ruleset.com_opcional(None))

    candidatas = []
    for c in CANDIDATAS:
        no_acaso = c.filtro(jogos, ant_jogos)
        no_hist = c.filtro(a.dezenas[1:], a.dezenas[:-1])
        x, n = int(no_hist.sum()), len(no_hist)
        teste = stats.fisher_exact([[x, n - x], [int(no_acaso.sum()), int((~no_acaso).sum())]])
        candidatas.append({
            "codigo": c.codigo, "nome": c.nome,
            "corta": float(1 - no_acaso[fixas].mean()),
            "sorteios": x / n, "acaso": float(no_acaso.mean()), "p_sorteios": float(teste.pvalue),
            "efeito": _efeito(p, c.filtro(p.dezenas, p.anteriores)),
        })

    # A única regra aprendida: vale só o teste em concursos posteriores ao aprendizado.
    nota, mediana = notas_so_com_passado(p, jogos)
    fora = ~np.isnan(nota)
    w = pesos_procura(p.dezenas, p.quadra)
    nota_jogos = _nota(jogos, w)
    limite = float(np.median(nota_jogos))
    passa = nota[fora] <= mediana[fora]
    x, n = int(passa.sum()), int(fora.sum())
    candidatas.insert(0, {
        "codigo": "pouco_procuradas", "nome": "Só a metade menos procurada dos jogos",
        "corta": float(1 - (nota_jogos[fixas] <= limite).mean()),
        "sorteios": x / n, "acaso": 0.5, "p_sorteios": float(stats.binomtest(x, n, 0.5).pvalue),
        "efeito": _efeito(p, nota <= mediana, fora),
    })
    for r, ph in zip(candidatas, holm([r["p_sorteios"] for r in candidatas])):
        r["p_sorteios_holm"] = ph

    atuais = []
    for codigo, nome, montar in ATUAIS:
        rs = montar(ruleset)
        passa_jogos = _aprova(jogos, rs)
        # o corte das opcionais é o que elas tiram além das regras fixas
        corta = 1 - (passa_jogos if codigo == "petreas" else passa_jogos[fixas]).mean()
        atuais.append({"codigo": codigo, "nome": nome, "corta": float(corta),
                       "efeito": _efeito(p, _aprova(p.dezenas, rs))})

    com_efeito = [r["efeito"] for r in candidatas + atuais if r["efeito"]]
    for e, ph in zip(com_efeito, holm([e["p"] for e in com_efeito])):
        e["p_holm"] = ph
    for r in candidatas + atuais:
        r["veredito"] = _veredito(r)

    ordem = np.argsort(w)
    return {
        "concursos": len(p), "primeiro": int(p.concursos[0]), "ultimo": int(p.concursos[-1]),
        "testados_fora": n,
        "correlacao_fora": float(np.corrcoef(nota[fora], p.quadra[fora])[0, 1]),
        "parte_quina": p.parte_quina, "parte_quadra": p.parte_quadra,
        "menos_procuradas": [int(i) + 1 for i in ordem[:10]],
        "mais_procuradas": [int(i) + 1 for i in ordem[::-1][:10]],
        "candidatas": candidatas, "atuais": atuais,
    }


# ---------------------------------------------------------------------------
# resumo para decidir
# ---------------------------------------------------------------------------
def _decisoes(sorteios: dict[str, Any], regras: dict[str, Any] | None) -> dict[str, list[str]]:
    decidir, observar, descartar = [], [], []
    for r in sorteios["padroes"]:
        if r["veredito"] != "acaso":
            d = r["maiores_desvios"][0]
            observar.append(
                f"{r['nome']}: {r['veredito']} (p corrigido {r['p_familia']:.3f}; p nas metades "
                f"{r['p_metades'][0]:.4f} e {r['p_metades'][1]:.4f}). O maior desvio é {d['valor']}, "
                f"{d['vezes']} vezes contra {d['esperado']:.0f}. Não é previsão.")
    if regras:
        for r in regras["candidatas"]:
            if r["veredito"] == "aumenta o prêmio":
                decidir.append(f"Criar a regra \"{r['nome']}\"? Quina {_pct(r)} nos sorteios que passam;"
                               f" corta {r['corta']:.0%} dos jogos aceitos hoje.")
            elif r["veredito"] == "diminui o prêmio":
                descartar.append(f"\"{r['nome']}\": quina {_pct(r)} nos sorteios que passam.")
            else:
                descartar.append(f"\"{r['nome']}\": {r['veredito']}, não muda chance nem prêmio de forma mensurável.")
        for r in regras["atuais"]:
            if r["veredito"] == "diminui o prêmio":
                decidir.append(f"Rever \"{r['nome']}\"? Quina {_pct(r)} nos sorteios que passam.")
            elif r["codigo"] != "petreas" and r["corta"] < CORTE_MINIMO:
                decidir.append(f"Rever \"{r['nome']}\"? Só corta {r['corta']:.1%} além das regras fixas.")
    return {"decidir": decidir, "observar": observar, "descartar": descartar}


def _pct(r: dict[str, Any]) -> str:
    e = r["efeito"]
    return (f"{e['premio_quina'] - 1:+.0%} (IC 95% {e['ic95'][0] - 1:+.0%} a {e['ic95'][1] - 1:+.0%})")


def resumo_padroes(a: AmostraSorteios, caminho: str | Path, ruleset: RuleSet = RULESET_PETREAS,
                   b: int = B_PADRAO, seed: int = 42) -> dict[str, Any]:
    """A varredura completa, com as decisões separadas em decidir, observar e descartar."""
    sorteios = varrer_sorteios(a, b=b, seed=seed)
    procura = ler_procura(caminho, a)
    regras = avaliar_regras(a, procura, ruleset, seed) if len(procura) >= MINIMO_PREMIOS else None
    return {"sorteios": sorteios, "regras": regras, "concursos_com_premio": len(procura),
            "decisoes": _decisoes(sorteios, regras)}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Varredura de padrões e regras candidatas, para decidir.")
    p.add_argument("--banco", help=f"arquivo SQLite (padrão: {config.ARQUIVO_DB})")
    p.add_argument("--de", type=int, help="primeiro concurso da amostra")
    p.add_argument("--ate", type=int, help="último concurso da amostra")
    p.add_argument("-b", "--simulacoes", dest="b", type=int, default=B_PADRAO,
                   help=f"históricos honestos simulados (padrão {B_PADRAO}, cerca de 25 s)")
    p.add_argument("--seed", type=int, default=42, help="semente (reprodutível)")
    p.add_argument("--json", action="store_true", help="saída em JSON")
    args = p.parse_args(argv)

    if args.b < 99:
        print("[erro] simulacoes deve ser pelo menos 99", file=sys.stderr)
        return 1
    banco = args.banco or config.ARQUIVO_DB
    amostra = carregar_amostra(banco, de=args.de, ate=args.ate)
    if not checar_dados(amostra).pronto:
        print("[erro] a amostra não está pronta; rode `python run.py inferencia dados`.",
              file=sys.stderr)
        return 1
    engine = MegaSenaEngine(backend="python")
    engine.sincronizar_frequencia(banco)
    engine.sincronizar_virada(banco)
    r = resumo_padroes(amostra, banco, engine.ruleset, b=args.b, seed=args.seed)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0

    s = r["sorteios"]
    print(f"\n1. OS SORTEIOS TÊM PADRÃO?  ({s['concursos']} concursos, {s['simulacoes']} históricos simulados)")
    print(f"  {'característica':<34}{'p':>8}{'p corrigido':>13}   {'veredito':<13}maior desvio")
    for x in s["padroes"]:
        d = x["maiores_desvios"][0]
        print(f"  {x['nome']:<34}{x['p']:>8.4f}{x['p_familia']:>13.4f}   {x['veredito']:<13}"
              f"{d['valor']}: {d['vezes']} (acaso {d['esperado']:.0f})")

    g = r["regras"]
    if g is None:
        print(f"\n2. A REGRA MUDA O PRÊMIO?  Sem dados: só {r['concursos_com_premio']} concursos com preço e rateio.")
    else:
        dezenas = lambda ns: " ".join(f"{n:02d}" for n in ns)
        print(f"\n2. A REGRA MUDA O PRÊMIO?  ({g['concursos']} concursos, {g['primeiro']} a {g['ultimo']})")
        print(f"  mais procuradas pelos apostadores:  {dezenas(g['mais_procuradas'])}")
        print(f"  menos procuradas:                   {dezenas(g['menos_procuradas'])}")
        for titulo, chave in (("regras candidatas", "candidatas"), ("regras atuais", "atuais")):
            print(f"\n  {titulo:<42}{'corta':>7}{'quina':>8}   {'IC 95%':<16}{'p Holm':>8}{'cent./R$':>10}  veredito")
            for x in g[chave]:
                e = x["efeito"]
                faixa = "" if e is None else f"{e['ic95'][0] - 1:+.0%} a {e['ic95'][1] - 1:+.0%}"
                medida = " " * 45 if e is None else (
                    f"{e['premio_quina'] - 1:>+8.0%}   {faixa:<16}"
                    f"{e['p_holm']:>8.4f}{e['centavos_por_real']:>+10.2f}")
                print(f"  {x['nome']:<42}{x['corta']:>7.1%}{medida}  {x['veredito']}")
        print("  quina: prêmio nos sorteios que passam na regra contra os que não passam")
        print("  cent./R$: centavos a mais por real, em quina e quadra, contra um jogo ao acaso")

    print("\n3. PARA DECIDIR")
    for titulo, chave in (("Decidir", "decidir"), ("Observar", "observar"), ("Descartar", "descartar")):
        print(f"  {titulo}:")
        for linha in r["decisoes"][chave] or ["nada"]:
            print(f"    - {linha}")
    print("\n  Nenhuma regra muda a chance de acertar: todo jogo tem 1 em 50.063.860.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
