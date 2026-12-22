"""Valor da aposta: a fórmula, a validação no histórico e a ausência de espiada no futuro."""

from __future__ import annotations

import math
import shutil
import sqlite3

import pytest

from megasena import config
from megasena.db.caderno import TOTAL_COMBINACOES
from megasena.valor_aposta import ValorAposta, retorno, valor_do_proximo

BANCO = config.PROJECT_ROOT / "data" / "megasena.db"


@pytest.fixture(scope="module")
def valor():
    return ValorAposta(BANCO)


def _cortado(tmp_path, ate: int):
    """Cópia do banco como estava logo após o concurso `ate`."""
    copia = tmp_path / f"{ate}.db"
    shutil.copy(BANCO, copia)
    con = sqlite3.connect(copia)
    con.execute("DELETE FROM rateio WHERE concurso > ?", (ate,))
    con.execute("DELETE FROM concurso WHERE numero > ?", (ate,))
    con.commit()
    con.close()
    return copia


def test_formula_do_retorno():
    preco = 6.0
    venda = preco * TOTAL_COMBINACOES   # λ = 1
    assert retorno(1e8, venda, preco, 0.07) == pytest.approx(1e8 * (1 - math.exp(-1)) / venda + 0.07)
    # com pouca gente ninguém divide: S / combinações por aposta
    assert retorno(6e7, 6.0, preco, 0.0) * preco == pytest.approx(6e7 / TOTAL_COMBINACOES, rel=1e-6)
    # mais vendas, menos retorno por real
    assert retorno(1e8, 2e8, preco, 0.07) > retorno(1e8, 4e8, preco, 0.07)


def test_faixa_acerta_perto_de_oito_em_dez_concursos(valor):
    h = valor.historico(700)
    assert h["concursos"] > 600
    assert 0.72 <= h["retorno_na_faixa"] <= 0.88
    assert 0.72 <= h["venda_na_faixa"] <= 0.88
    assert h["retorno_mediano"] < 0.5


def test_viradas_recentes_caem_na_faixa(valor):
    for n in (2440, 2550, 2670, 2810, 2955):
        p = valor.concurso(n)
        assert p["tipo"] == "virada"
        assert p["retorno"]["min"] <= valor._realizado(n) <= p["retorno"]["max"], n


@pytest.mark.parametrize("n", [2670, 3010, 3050, 3077, 3095])
def test_previsao_nao_usa_o_futuro(tmp_path, valor, n):
    """Refazer a conta com o banco cortado antes do concurso dá a mesma resposta."""
    antes = valor_do_proximo(_cortado(tmp_path, n - 1))
    depois = valor.concurso(n)
    if depois is None:
        assert antes is None
        return
    assert antes["tipo"] == depois["tipo"]
    for chave in ("venda", "retorno"):
        assert antes[chave] == pytest.approx(depois[chave])


def test_proximo_apos_3099_e_a_virada(tmp_path):
    r = valor_do_proximo(_cortado(tmp_path, 3099))
    assert (r["concurso"], r["tipo"], r["preco"]) == (3100, "virada", 6.0)
    assert 0 < r["retorno"]["min"] < r["retorno"]["central"] < r["retorno"]["max"] < 1


def test_sem_dado_devolve_nada(tmp_path):
    assert valor_do_proximo(tmp_path / "nao-existe.db") is None
    copia = _cortado(tmp_path, 3098)
    con = sqlite3.connect(copia)
    con.execute("UPDATE concurso SET valor_estimado_proximo = NULL WHERE numero = 3098")
    con.commit()
    con.close()
    assert valor_do_proximo(copia) is None


def test_rota(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from megasena.engine import MegaSenaEngine
    from megasena.web.api import criar_app
    from megasena.web.producao import ConfigServidor

    monkeypatch.setattr(config, "ARQUIVO_DB", _cortado(tmp_path, 3099))
    c = TestClient(criar_app(MegaSenaEngine(caminho_dados=tmp_path / "j.json", backend="python"),
                             frequencia_do_banco=False, servidor=ConfigServidor(publico=True)))
    assert c.get("/api/valor-aposta").json()["valor"]["concurso"] == 3100
