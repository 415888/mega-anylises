"""Quanto vale, em média, a aposta do próximo concurso.

Para uma aposta de preço p, com A reais apostados no concurso:

    λ       = A / (p · 50.063.860)         senas esperadas entre todas as apostas
    retorno = [S · (1 − e^−λ) + Q] / A     centavos que voltam por real apostado

S é o prêmio estimado da sena e Q o que vai para quina e quadra. O termo
(1 − e^−λ) é a chance de alguém acertar: com muita gente jogando, o prêmio
quase sempre sai, mas é dividido. Os prêmios da Caixa já vêm sem o imposto.

A venda A só é conhecida depois do sorteio, então entra como faixa:

* concurso comum: regressão de log(apostas) sobre log(prêmio estimado) e
  log(apostas do concurso anterior) nos 60 comuns mais recentes. A faixa sai
  dos erros que essa mesma conta cometeu ao prever os 60 últimos;
* Mega da Virada: a última Virada vezes o crescimento observado de uma Virada
  para a outra nos dez anos mais recentes;
* outro concurso especial: proporção venda/prêmio do último, com folga.

O prêmio estimado pela Caixa também erra, então a faixa do retorno não sai só
da venda: ela vem de quanto o retorno que de fato aconteceu se afastou do
previsto nos concursos anteriores (`historico` mede se isso funciona).

A parte da quina e da quadra é medida nos concursos recentes, porque a regra
muda: já foi 14% da venda, depois 10,5%, e hoje é perto de 7%.

É uma média sobre milhões de apostas. Não diz nada sobre quais dezenas saem.
"""

from __future__ import annotations

import math
import sqlite3
from bisect import bisect_left
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any

from .db.caderno import P_FAIXA, TOTAL_COMBINACOES

JANELA = 60           # concursos comuns usados no ajuste
MEMORIA = 60          # previsões passadas que dão a faixa
CONFIANCA = 0.80
VIRADAS = 10          # variações de Virada para Virada
FOLGA_ESPECIAL = 1.4
FOLGA_VIRADA = 1.25   # são poucas: a faixa nunca é mais estreita que isto
RAZAO_ESPECIAL, MINIMO_ESPECIAL = 1.5, 1e8


@dataclass(slots=True)
class _Concurso:
    numero: int
    data: str
    venda: float | None
    acumulado: float | None      # para o concurso seguinte
    estimativa: float | None     # do concurso seguinte
    preco: float | None
    sena: tuple[int, float]      # ganhadores, prêmio de cada um
    menores: float               # total pago em quina e quadra


def _ler(caminho: str | Path) -> tuple[dict[int, _Concurso], list[tuple[int, float]]]:
    con = sqlite3.connect(f"{Path(caminho).resolve().as_uri()}?mode=ro", uri=True)
    try:
        precos = con.execute("SELECT a_partir_de, valor FROM preco_aposta ORDER BY a_partir_de").fetchall()
        rateio: dict[int, dict[int, tuple[int, float]]] = {}
        for n, f, g, v in con.execute("SELECT concurso, faixa, ganhadores, valor_premio FROM rateio"):
            rateio.setdefault(n, {})[f] = (g, v)
        saida = {}
        for n, d, venda, acum, est in con.execute(
                "SELECT numero, data_sorteio, valor_arrecadado, valor_acumulado_proximo,"
                " valor_estimado_proximo FROM concurso ORDER BY numero"):
            r = rateio.get(n, {})
            saida[n] = _Concurso(n, d, venda or None, acum, est or None, _preco(precos, n),
                                 r.get(1, (0, 0.0)), sum(g * v for f, (g, v) in r.items() if f != 1))
        return saida, precos
    finally:
        con.close()


def _preco(precos, numero: int) -> float | None:
    vale = [v for a, v in precos if a <= numero]
    return vale[-1] if vale else None


def tipo_do_proximo(c: _Concurso) -> str:
    """'comum', 'virada' ou 'especial', pelo salto entre o acumulado e a estimativa."""
    if not c.estimativa or c.estimativa < MINIMO_ESPECIAL:
        return "comum"
    if c.acumulado and c.estimativa / c.acumulado <= RAZAO_ESPECIAL:
        return "comum"
    if not c.acumulado:
        return "comum"
    return "virada" if c.data[5:7] == "12" else "especial"


def _e_virada(c: _Concurso) -> bool:
    return c.data[5:] in ("12-31", "01-01")


def _ajustar(pontos: list[tuple[float, float, float]]) -> tuple[float, float, float]:
    """Mínimos quadrados de y em (1, x1, x2), pelas variáveis centradas."""
    n = len(pontos)
    m1, m2, my = (sum(p[i] for p in pontos) / n for i in range(3))
    s11 = sum((a - m1) ** 2 for a, _, _ in pontos)
    s22 = sum((b - m2) ** 2 for _, b, _ in pontos)
    s12 = sum((a - m1) * (b - m2) for a, b, _ in pontos)
    s1y = sum((a - m1) * (y - my) for a, _, y in pontos)
    s2y = sum((b - m2) * (y - my) for _, b, y in pontos)
    det = s11 * s22 - s12 * s12
    if det <= 1e-9 * max(s11 * s22, 1e-12):   # as duas variáveis dizem o mesmo: usa só a primeira
        b1, b2 = (s1y / s11 if s11 else 0.0), 0.0
    else:
        b1, b2 = (s1y * s22 - s2y * s12) / det, (s2y * s11 - s1y * s12) / det
    return my - b1 * m1 - b2 * m2, b1, b2


def _quantil(valores: list[float], q: float) -> float:
    v = sorted(valores)
    pos = q * (len(v) - 1)
    i = int(pos)
    return v[i] + (v[min(i + 1, len(v) - 1)] - v[i]) * (pos - i)


def retorno(premio_sena: float, venda: float, preco: float, fatia_menores: float) -> float:
    """Centavos por real que voltam, em média, a cada real apostado."""
    lam = venda / (preco * TOTAL_COMBINACOES)
    return premio_sena * -math.expm1(-lam) / venda + fatia_menores


class ValorAposta:
    def __init__(self, caminho: str | Path):
        self.concursos, self.precos = _ler(caminho)
        c = self.concursos
        self.tipos = {n: tipo_do_proximo(c[n - 1]) if n - 1 in c else "comum" for n in c}
        for n in c:
            if _e_virada(c[n]):
                self.tipos[n] = "virada"
        self._do_tipo: dict[str, list[int]] = {"comum": [], "virada": [], "especial": []}
        for n in c:
            if c[n].venda:
                self._do_tipo[self.tipos[n]].append(n)
        # (concurso, log prêmio estimado, log apostas anteriores, log apostas)
        self.pontos: list[tuple[int, float, float, float]] = []
        for n, x in c.items():
            a = c.get(n - 1)
            if (self.tipos[n] == "comum" and a and a.estimativa and a.venda and x.venda
                    and a.preco and x.preco):
                self.pontos.append((n, math.log(a.estimativa), math.log(a.venda / a.preco),
                                    math.log(x.venda / x.preco)))
        self._numeros = [p[0] for p in self.pontos]
        self._erros: dict[int, float] = {}
        for i in range(JANELA, len(self.pontos)):
            n, x1, x2, y = self.pontos[i]
            self._erros[n] = y - self._centro(i, x1, x2)
        # Quanto o retorno que aconteceu foi maior ou menor que o previsto, concurso a concurso.
        self._desvios: dict[int, float] = {}
        for n in c:
            if self.tipos[n] == "comum" and n not in self._erros:
                continue
            central, real = self._central(n), self._realizado(n)
            if central and real:
                self._desvios[n] = real / central["retorno"]

    def _centro(self, i: int, x1: float, x2: float) -> float:
        a, b1, b2 = _ajustar([p[1:] for p in self.pontos[i - JANELA:i]])
        return a + b1 * x1 + b2 * x2

    # -- peças -------------------------------------------------------------
    def _anteriores(self, n: int, tipo: str, quantos: int) -> list[_Concurso]:
        """Os últimos concursos do mesmo tipo antes de n, com venda conhecida."""
        lista = self._do_tipo[tipo]
        i = bisect_left(lista, n)
        return [self.concursos[m] for m in lista[max(0, i - quantos):i]]

    def _venda(self, n: int, tipo: str, preco: float) -> tuple[float, float, float] | None:
        """(mínima, central, máxima) em reais, só com o que se sabia antes do concurso n."""
        antes = self.concursos[n - 1]
        if tipo == "comum":
            if not (antes.venda and antes.preco):
                return None
            i = bisect_left(self._numeros, n)
            erros = [self._erros[p[0]] for p in self.pontos[max(0, i - MEMORIA):i] if p[0] in self._erros]
            if len(erros) < MEMORIA:
                return None
            centro = self._centro(i, math.log(antes.estimativa), math.log(antes.venda / antes.preco))
            sobra = (1 - CONFIANCA) / 2
            return tuple(preco * math.exp(centro + d) for d in (
                _quantil(erros, sobra), 0.0, _quantil(erros, 1 - sobra)))
        iguais = self._anteriores(n, tipo, VIRADAS + 1)
        if tipo == "virada":
            razoes = [b.venda / a.venda for a, b in zip(iguais, iguais[1:])]
            if len(razoes) < 3:
                return None
            return tuple(iguais[-1].venda * f for f in (min(razoes), median(razoes), max(razoes)))
        if not iguais:
            return None
        u = iguais[-1]
        centro = u.venda / self.concursos[u.numero - 1].estimativa * antes.estimativa
        return centro / FOLGA_ESPECIAL, centro, centro * FOLGA_ESPECIAL

    def _fatia_menores(self, n: int, tipo: str) -> float | None:
        fatias = [c.menores / c.venda for c in self._anteriores(n, tipo, 3) if c.menores]
        if not fatias:
            return None
        return median(fatias[-3:]) if tipo == "comum" else fatias[-1]

    def _faixa_do_retorno(self, n: int, tipo: str, central: float) -> tuple[float, float] | None:
        quantos = MEMORIA if tipo == "comum" else VIRADAS
        desvios = [self._desvios[c.numero] for c in self._anteriores(n, tipo, quantos + 5)
                   if c.numero in self._desvios][-quantos:]
        if tipo == "comum":
            if len(desvios) < MEMORIA:
                return None
            sobra = (1 - CONFIANCA) / 2
            return (central * _quantil(desvios, sobra),
                    central * _quantil(desvios, 1 - sobra))
        folga = FOLGA_VIRADA if tipo == "virada" else FOLGA_ESPECIAL
        return central * min([1 / folga, *desvios]), central * max([folga, *desvios])

    def _central(self, n: int) -> dict[str, Any] | None:
        antes = self.concursos.get(n - 1)
        preco = _preco(self.precos, n)
        if not antes or not antes.estimativa or not preco:
            return None
        tipo = self.tipos.get(n) or tipo_do_proximo(antes)
        if tipo == "comum" and bisect_left(self._numeros, n) < JANELA:
            return None
        venda, fatia = self._venda(n, tipo, preco), self._fatia_menores(n, tipo)
        if venda is None or fatia is None:
            return None
        return {"tipo": tipo, "preco": preco, "premio": antes.estimativa, "venda": venda, "fatia": fatia,
                "retorno": retorno(antes.estimativa, venda[1], preco, fatia)}

    # -- respostas ----------------------------------------------------------
    def concurso(self, n: int) -> dict[str, Any] | None:
        """Valor da aposta do concurso n, com o que se sabia antes dele."""
        c = self._central(n)
        faixa = c and self._faixa_do_retorno(n, c["tipo"], c["retorno"])
        if not faixa:
            return None
        nomes = ("min", "central", "max")
        return {
            "concurso": n, "tipo": c["tipo"], "preco": c["preco"], "premio_estimado": c["premio"],
            "venda": dict(zip(nomes, c["venda"])),
            "retorno": dict(zip(nomes, (faixa[0], c["retorno"], faixa[1]))),
            "fatia_quina_quadra": c["fatia"],
            "ganhadores_sena": {k: v / (c["preco"] * TOTAL_COMBINACOES) for k, v in zip(nomes, c["venda"])},
        }

    def _realizado(self, n: int) -> float | None:
        """Retorno com a venda e os prêmios que de fato aconteceram."""
        c = self.concursos[n]
        premio = c.sena[0] * c.sena[1] or c.acumulado
        if not (c.venda and c.preco and premio and c.menores):
            return None
        return retorno(premio, c.venda, c.preco, c.menores / c.venda)

    def historico(self, ultimos: int = 200) -> dict[str, Any]:
        """Refaz a conta para concursos comuns passados e mede quantas faixas acertaram."""
        venda_ok = ret_ok = total = 0
        reais = []
        for n, *_ in self.pontos[-ultimos:]:
            p, r = self.concurso(n), self._realizado(n)
            if p is None or r is None:
                continue
            total += 1
            reais.append(r)
            venda_ok += p["venda"]["min"] <= self.concursos[n].venda <= p["venda"]["max"]
            ret_ok += p["retorno"]["min"] <= r <= p["retorno"]["max"]
        if not total:
            return {"concursos": 0}
        return {"concursos": total, "venda_na_faixa": venda_ok / total,
                "retorno_na_faixa": ret_ok / total, "retorno_mediano": median(reais),
                "retorno_maximo": max(reais)}


def valor_do_proximo(caminho: str | Path) -> dict[str, Any] | None:
    """O próximo concurso + como essa conta se saiu no passado. None se faltar dado."""
    if not Path(caminho).exists():
        return None
    v = ValorAposta(caminho)
    if not v.concursos:
        return None
    r = v.concurso(max(v.concursos) + 1)
    if r is None:
        return None
    return {**r, "chance_sena": 1 / TOTAL_COMBINACOES, "chance_premio": sum(P_FAIXA.values()),
            "confianca": CONFIANCA, "historico": v.historico()}
