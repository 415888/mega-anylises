"""Desdobramento: lista completa, custo e chance de 7 a 20 dezenas."""

from __future__ import annotations

import sqlite3
from itertools import combinations

import pytest
from fastapi.testclient import TestClient

from megasena import config
from megasena.desdobramento import desdobrar, preco_atual
from megasena.web.api import criar_app


def test_sete_dezenas_sao_sete_apostas():
    r = desdobrar([7, 1, 2, 3, 4, 5, 6], 6.0)
    assert (r["apostas"], r["custo"], r["combinacoes"]) == (7, 42.0, 50_063_860)
    assert r["chance"] == 7 / 50_063_860
    assert r["um_em"] == pytest.approx(7_151_980)
    assert r["jogos"][0] == [1, 2, 3, 4, 5, 6] and r["jogos"][-1] == [2, 3, 4, 5, 6, 7]


@pytest.mark.parametrize("n,apostas", [(8, 28), (10, 210), (15, 5_005), (20, 38_760)])
def test_custo_e_chance_crescem_juntos(n, apostas):
    r = desdobrar(range(1, n + 1), 6.0)
    assert r["apostas"] == apostas
    assert r["custo"] / r["chance"] == pytest.approx(6.0 * 50_063_860)


def test_paginas_juntas_formam_a_lista_inteira():
    nums = [3, 9, 14, 22, 31, 38, 45, 52, 57, 60]
    lista = [tuple(j) for i in range(0, 250, 50) for j in desdobrar(nums, 6.0, i, 50)["jogos"]]
    assert lista == list(combinations(nums, 6))


@pytest.mark.parametrize("nums", [range(1, 7), range(1, 22), [1, 1, 2, 3, 4, 5, 6], [0, 1, 2, 3, 4, 5, 6],
                                  [55, 56, 57, 58, 59, 60, 61]])
def test_recusa_dezenas_invalidas(nums):
    with pytest.raises(ValueError):
        desdobrar(list(nums), 6.0)


def test_preco_vem_do_banco(tmp_path):
    assert preco_atual(tmp_path / "nao-existe.db") is None
    banco = tmp_path / "b.db"
    con = sqlite3.connect(banco)
    con.execute("CREATE TABLE preco_aposta (a_partir_de INTEGER, valor REAL)")
    assert preco_atual(banco) is None
    con.executemany("INSERT INTO preco_aposta VALUES (?, ?)", [(2887, 6.0), (2588, 5.0)])
    con.commit()
    con.close()
    assert preco_atual(banco) == 6.0
    assert desdobrar(range(1, 8), None)["custo"] is None


def test_rota():
    api = TestClient(criar_app())
    r = api.post("/api/desdobrar", json={"dezenas": [1, 2, 3, 4, 5, 6, 7], "inicio": 5, "quantos": 50})
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["custo"] == 7 * preco_atual(config.ARQUIVO_DB)
    assert len(corpo["jogos"]) == 2
    for ruim in ({"dezenas": [1, 2, 3, 4, 5, 6]}, {"dezenas": [1, 1, 2, 3, 4, 5, 6]},
                 {"dezenas": [1, 2, 3, 4, 5, 6, 61]}, {"dezenas": [1, 2, 3, 4, 5, 6, 7], "quantos": 101},
                 {"dezenas": [1, 2, 3, 4, 5, 6, 7], "inicio": -1}):
        assert api.post("/api/desdobrar", json=ruim).status_code == 422
