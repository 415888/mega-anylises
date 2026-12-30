"""Repetição de um ano para o outro e o par E2 + M3 contado dali em diante."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from megasena.inferencia import carregar_amostra
from megasena.inferencia.dados import AmostraSorteios
from megasena.inferencia.repeticao import (
    _sorteios_honestos,
    acompanhar_par,
    chance_do_par,
    holm,
    simular_acaso,
    testar_repeticao,
)

testar_repeticao.__test__ = False  # é função do motor, não teste do pytest
BANCO = Path(__file__).resolve().parents[1] / "data" / "megasena.db"


def _amostra(por_ano=(100,) * 10, seed=0, dezenas=None) -> AmostraSorteios:
    datas = tuple(f"{2000 + i}-06-10" for i, n in enumerate(por_ano) for _ in range(n))
    if dezenas is None:
        dezenas = _sorteios_honestos(len(datas), np.random.default_rng(seed))
    return AmostraSorteios(np.arange(1, len(datas) + 1), datas, dezenas)


def _depois(dezenas) -> AmostraSorteios:
    d = np.asarray(dezenas).reshape(-1, 6)
    return AmostraSorteios(np.arange(3100, 3100 + len(d)), ("2027-01-01",) * len(d), d)


def test_sorteios_honestos_e_holm():
    d = _sorteios_honestos(20_000, np.random.default_rng(1))
    assert d.shape == (20_000, 6) and (np.diff(d, axis=1) > 0).all()
    freq = np.bincount(d.ravel(), minlength=61)[1:]
    assert abs(freq - 2000).max() < 5 * np.sqrt(20_000 * 0.09)
    assert holm(np.array([0.01, 0.04, 0.03])) == pytest.approx([0.03, 0.06, 0.06])


def test_dados_aleatorios_nao_dao_alarme_demais():
    """Com 5 testes, o acaso puro dá algum alarme em no máximo ~5% dos históricos."""
    acaso = simular_acaso(_amostra(), b=1000)
    vezes = 400
    alarmes = sum(any(t["repete"] for t in testar_repeticao(_amostra(seed=s), acaso=acaso)["testes"])
                  for s in range(1000, 1000 + vezes))
    assert alarmes / vezes < 0.08


def test_repeticao_de_verdade_e_encontrada():
    """Um viés que dura todos os anos (miolo mais provável) tem de acender os testes."""
    rng = np.random.default_rng(3)
    peso = np.ones(60)
    peso[[22, 23, 24, 25, 26, 27, 32, 33, 34, 35, 36, 37]] = 1.8
    dezenas = np.argsort(-(rng.random((1000, 60)) ** (1 / peso)), axis=1)[:, :6] + 1
    r = {t["id"]: t["repete"] for t in testar_repeticao(_amostra(dezenas=dezenas), b=500)["testes"]}
    assert r["molduras"] and r["quadrantes"] and r["campea_moldura"]


def test_historico_nao_se_repete():
    r = testar_repeticao(carregar_amostra(BANCO, ate=3099), b=500)
    assert (r["de"], r["ate"], r["pares_de_anos"]) == (1996, 2026, 30)
    assert not any(t["repete"] for t in r["testes"])


def test_poucos_anos():
    with pytest.raises(ValueError):
        testar_repeticao(_amostra((50, 50)), b=10)


def test_par_so_conta_do_3100_em_diante():
    amostra = carregar_amostra(BANCO, ate=3099)
    r = acompanhar_par(amostra)
    assert r["concursos"] == r["juntos"] == 0 and r["situacao"] == "aguardando"
    assert r["descoberta"]["esperado"] == pytest.approx(415.3, abs=0.1)
    # a contagem que levantou a suspeita, conferida no banco
    todos = acompanhar_par(amostra, desde=1)
    assert todos["juntos"] == 482

    r = acompanhar_par(_depois([[6, 33, 1, 2, 3, 4], [1, 2, 3, 4, 5, 6]]))
    assert (r["concursos"], r["juntos"], r["situacao"]) == (2, 1, "acompanhando")
    assert acompanhar_par(_depois([[6, 33, 1, 2, 3, 4]] * 40))["situacao"] == "confirmado"
    assert acompanhar_par(_depois([[1, 2, 3, 4, 5, 11]] * 200))["situacao"] == "descartado"


def test_par_no_acaso_raramente_confirma():
    rng = np.random.default_rng(5)
    d = _sorteios_honestos(50_000, rng)
    assert np.mean([(np.isin(x, (6, 7, 8, 9, 10, 20, 30)).any() and np.isin(x, (33, 34, 35)).any())
                    for x in d[:20_000]]) == pytest.approx(chance_do_par(), abs=0.01)
    confirmados = sum(
        acompanhar_par(_depois(_sorteios_honestos(3000, rng)))["situacao"] == "confirmado"
        for _ in range(300))
    assert confirmados / 300 < 0.08


def test_api_repeticao():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from megasena.web.api import criar_app

    cliente = TestClient(criar_app(frequencia_do_banco=False))
    r = cliente.get("/api/molduras/repeticao?simulacoes=100").json()
    assert len(r["testes"]) == 5 and r["par"]["desde"] == 3100
    assert cliente.get("/api/molduras/repeticao?simulacoes=5").status_code == 422
