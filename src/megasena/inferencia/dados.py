"""Etapa 1 — dados: carregar os concursos e conferir se servem para inferência.

Um teste de hipótese só vale tanto quanto a amostra. Antes de qualquer
p-valor, este módulo responde: quantos concursos há, se falta algum na
sequência, se algum resultado é inválido (dezena fora de 1..60 ou repetida)
e se as datas acompanham a numeração.

O banco é aberto somente para leitura: a checagem nunca altera nada.
"""

from __future__ import annotations

import math
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ..core.constants import DEZENAS_POR_JOGO

UNIVERSO_MAX = 60

# O qui-quadrado de frequências pede ao menos 5 ocorrências esperadas por
# dezena: 6n/60 >= 5  =>  n >= 50 concursos.
FREQUENCIA_ESPERADA_MINIMA = 5
MINIMO_CONCURSOS = math.ceil(FREQUENCIA_ESPERADA_MINIMA * UNIVERSO_MAX / DEZENAS_POR_JOGO)


@dataclass(frozen=True)
class AmostraSorteios:
    """Concursos em ordem, prontos para os testes (uma linha por concurso)."""

    concursos: np.ndarray  # (n,) números dos concursos
    datas: tuple[str, ...]  # (n,) AAAA-MM-DD
    dezenas: np.ndarray  # (n, 6) dezenas em ordem crescente

    def __len__(self) -> int:
        return int(self.concursos.size)

    @classmethod
    def de_listas(
        cls,
        sorteios: list[list[int]],
        concursos: list[int] | None = None,
        datas: list[str] | None = None,
    ) -> "AmostraSorteios":
        """Monta uma amostra a partir de listas (útil em testes e simulações)."""
        n = len(sorteios)
        nums = concursos if concursos is not None else list(range(1, n + 1))
        dts = datas if datas is not None else [""] * n
        matriz = np.array([sorted(s) for s in sorteios], dtype=int).reshape(n, DEZENAS_POR_JOGO)
        return cls(np.array(nums, dtype=int), tuple(dts), matriz)


@dataclass
class RelatorioDados:
    total: int
    primeiro_concurso: int | None
    ultimo_concurso: int | None
    primeira_data: str | None
    ultima_data: str | None
    lacunas: list[tuple[int, int]]
    invalidos: list[int]
    datas_fora_de_ordem: list[int]
    resultados_repetidos: list[list[int]]
    por_ano: dict[str, int]
    minimo_necessario: int = MINIMO_CONCURSOS
    avisos: list[str] = field(default_factory=list)

    @property
    def concursos_faltando(self) -> int:
        return sum(ate - de + 1 for de, ate in self.lacunas)

    @property
    def pronto(self) -> bool:
        """A amostra serve para os testes: tamanho mínimo e nenhum resultado inválido."""
        return self.total >= self.minimo_necessario and not self.invalidos

    def como_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "primeiro_concurso": self.primeiro_concurso,
            "ultimo_concurso": self.ultimo_concurso,
            "primeira_data": self.primeira_data,
            "ultima_data": self.ultima_data,
            "lacunas": [list(t) for t in self.lacunas],
            "concursos_faltando": self.concursos_faltando,
            "invalidos": self.invalidos,
            "datas_fora_de_ordem": self.datas_fora_de_ordem,
            "resultados_repetidos": self.resultados_repetidos,
            "por_ano": self.por_ano,
            "minimo_necessario": self.minimo_necessario,
            "pronto": self.pronto,
            "avisos": self.avisos,
        }


# ---------------------------------------------------------------------------
def _conectar_leitura(caminho: str | Path) -> sqlite3.Connection:
    caminho = Path(caminho)
    if not caminho.exists():
        raise FileNotFoundError(
            f"banco não encontrado: {caminho} — rode `python run.py db atualizar` "
            "ou `python run.py db importar`."
        )
    return sqlite3.connect(caminho.resolve().as_uri() + "?mode=ro", uri=True)


def carregar_amostra(
    caminho: str | Path,
    de: int | None = None,
    ate: int | None = None,
) -> AmostraSorteios:
    """Lê os concursos do banco SQLite (somente leitura), opcionalmente num intervalo."""
    sql = "SELECT numero, data_sorteio, d1, d2, d3, d4, d5, d6 FROM concurso"
    filtros, params = [], []
    if de is not None:
        filtros.append("numero >= ?")
        params.append(de)
    if ate is not None:
        filtros.append("numero <= ?")
        params.append(ate)
    if filtros:
        sql += " WHERE " + " AND ".join(filtros)
    sql += " ORDER BY numero"

    con = _conectar_leitura(caminho)
    try:
        linhas = con.execute(sql, params).fetchall()
    finally:
        con.close()

    if not linhas:
        return AmostraSorteios(np.zeros(0, dtype=int), (), np.zeros((0, DEZENAS_POR_JOGO), dtype=int))
    return AmostraSorteios(
        concursos=np.array([r[0] for r in linhas], dtype=int),
        datas=tuple(str(r[1]) for r in linhas),
        dezenas=np.array([r[2:8] for r in linhas], dtype=int),
    )


def checar_dados(amostra: AmostraSorteios) -> RelatorioDados:
    """Confere a amostra antes de qualquer teste estatístico."""
    n = len(amostra)
    if n == 0:
        return RelatorioDados(
            total=0, primeiro_concurso=None, ultimo_concurso=None,
            primeira_data=None, ultima_data=None, lacunas=[], invalidos=[],
            datas_fora_de_ordem=[], resultados_repetidos=[], por_ano={},
            avisos=["nenhum concurso na amostra"],
        )

    concursos = amostra.concursos
    dez = amostra.dezenas

    # Lacunas na numeração (concursos que deveriam existir entre o 1º e o último).
    lacunas: list[tuple[int, int]] = []
    for a, b in zip(concursos[:-1], concursos[1:]):
        if b - a > 1:
            lacunas.append((int(a) + 1, int(b) - 1))

    # Resultado inválido: fora de 1..60, dezena repetida ou fora de ordem.
    fora = (dez < 1) | (dez > UNIVERSO_MAX)
    repetida = np.array([len(set(linha)) != DEZENAS_POR_JOGO for linha in dez])
    desordenada = np.any(np.diff(dez, axis=1) <= 0, axis=1)
    invalidos = [int(c) for c in concursos[fora.any(axis=1) | repetida | desordenada]]

    # Datas devem crescer com o número do concurso.
    datas = amostra.datas
    fora_de_ordem = [
        int(concursos[i]) for i in range(1, n)
        if datas[i] and datas[i - 1] and datas[i] < datas[i - 1]
    ]

    # Mesmo resultado em mais de um concurso (raro, mas não é erro: só registrar).
    grupos: dict[tuple[int, ...], list[int]] = defaultdict(list)
    for c, linha in zip(concursos, dez):
        grupos[tuple(int(x) for x in linha)].append(int(c))
    repetidos = sorted(v for v in grupos.values() if len(v) > 1)

    por_ano = dict(sorted(Counter(d[:4] for d in datas if d).items()))

    avisos: list[str] = []
    if lacunas:
        faltam = sum(b - a + 1 for a, b in lacunas)
        avisos.append(
            f"{faltam} concurso(s) faltando na sequência — os testes rodam, mas "
            "complete com `python run.py db atualizar` para usar a amostra inteira."
        )
    if invalidos:
        avisos.append(f"{len(invalidos)} resultado(s) inválido(s): corrija antes dos testes.")
    if fora_de_ordem:
        avisos.append(f"{len(fora_de_ordem)} concurso(s) com data anterior ao concurso anterior.")
    if repetidos:
        avisos.append(f"{len(repetidos)} resultado(s) idêntico(s) em concursos diferentes.")
    if n < MINIMO_CONCURSOS:
        avisos.append(
            f"amostra pequena: {n} concursos (mínimo {MINIMO_CONCURSOS} para "
            f"{FREQUENCIA_ESPERADA_MINIMA} ocorrências esperadas por dezena)."
        )

    return RelatorioDados(
        total=n,
        primeiro_concurso=int(concursos[0]),
        ultimo_concurso=int(concursos[-1]),
        primeira_data=datas[0] or None,
        ultima_data=datas[-1] or None,
        lacunas=lacunas,
        invalidos=invalidos,
        datas_fora_de_ordem=fora_de_ordem,
        resultados_repetidos=repetidos,
        por_ano=por_ano,
        avisos=avisos,
    )
