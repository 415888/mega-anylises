"""Perfil comum contra os sorteios novos, em blocos de 100 concursos."""

from __future__ import annotations

import random
import shutil
import sqlite3

import pytest

from megasena import config
from megasena.core.constants import UNIVERSO
from megasena.core.perfil_comum import chance_do_perfil
from megasena.db import ler_viradas
from megasena.inferencia.acompanhar_perfil import acompanhar, faixa_esperada


@pytest.fixture
def banco(tmp_path):
    """Cópia do banco parada no 3099, para o teste não mudar quando chegarem sorteios."""
    destino = tmp_path / "m.db"
    shutil.copy(config.ARQUIVO_DB, destino)
    with sqlite3.connect(destino) as con:
        con.execute("DELETE FROM concurso WHERE numero > 3099")
    con.close()
    return destino


def _gravar(banco, sorteios):
    with sqlite3.connect(banco) as con:
        con.executemany(
            "INSERT INTO concurso (numero, data_sorteio, d1, d2, d3, d4, d5, d6, fonte)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'teste')",
            [(n, data, *sorted(d)) for n, data, d in sorteios])
    con.close()


def test_faixa_do_roadmap():
    assert faixa_esperada([0.89595] * 100) == (83, 95)
    assert faixa_esperada([1.0] * 10) == (10, 10)


def test_sem_sorteio_novo(banco):
    r = acompanhar(banco)
    assert r["blocos"] == [] and r["proximo_fecha_em"] == 3199 and r["teste_honesto"]


def test_bloco_so_fecha_com_os_cem(banco):
    rng = random.Random(7)
    novos = [(n, "2027-03-01", rng.sample(UNIVERSO, 6)) for n in range(3100, 3200)]
    _gravar(banco, [(3100, "2026-12-31", novos[0][2]), *novos[1:50], *novos[51:]])
    b, = acompanhar(banco)["blocos"]
    assert not b["completo"] and b["faltando"] == [3150]
    _gravar(banco, [novos[50]])
    r = acompanhar(banco)
    b, = r["blocos"]
    assert b["completo"] and b["na_faixa"] and r["completos"] == 1 and r["proximo_fecha_em"] == 3299


def test_acusa_bloco_fora_da_faixa(banco):
    _gravar(banco, [(n, "2026-12-20", [1, 11, 21, 31, 41, 51]) for n in range(3100, 3200)])   # 6 faixas
    r = acompanhar(banco)
    assert r["fora"] == 1 and r["blocos"][0]["dentro"] == 0
    assert r["blocos"][0]["regras"]["faixas"]["dentro"] == 0


def test_virada_vale_so_para_os_sorteios_depois_dela(banco):
    antes = frozenset(UNIVERSO) - {d for v in ler_viradas(banco) for d in v["dezenas"]}
    virada = [*sorted(antes)[:2], *sorted(set(UNIVERSO) - antes)[:4]]
    depois = antes - set(virada)
    _gravar(banco, [(3100, "2026-12-31", virada), (3101, "2027-01-05", [5, 15, 16, 28, 40, 50])])
    b, = acompanhar(banco)["blocos"]
    assert b["esperado"] == pytest.approx(chance_do_perfil(antes) + chance_do_perfil(depois))


def test_banco_real_ate_o_3099_fica_perto_do_esperado(banco):
    """Conferência da conta, não evidência: os limites saíram destes sorteios."""
    r = acompanhar(banco, desde=1199)
    assert not r["teste_honesto"] and r["completos"] == 19
    assert r["fora"] <= 3
    with pytest.raises(ValueError, match="primeira Mega da Virada"):
        acompanhar(banco, desde=100)
