"""Monte Carlo por ano: pesos do ano, Gaussiana, linhas da cartela e validação."""

from __future__ import annotations

import numpy as np
import pytest

from megasena.backends.python_backend import PythonBackend
from megasena.inferencia.dados import AmostraSorteios
from megasena.inferencia.por_ano import (
    ajuste_gaussiano,
    anos_disponiveis,
    linhas_do_ano,
    pesos_do_ano,
    probabilidades_inclusao,
    resumo_ano,
    validar_anos,
)


def _amostra_uniforme(anos=(2020, 2021, 2022), por_ano=100, seed=0) -> AmostraSorteios:
    rng = np.random.default_rng(seed)
    datas, dezenas = [], []
    for ano in anos:
        for i in range(por_ano):
            datas.append(f"{ano}-{1 + i % 12:02d}-10")
            dezenas.append(np.sort(rng.permutation(60)[:6] + 1))
    return AmostraSorteios(np.arange(1, len(datas) + 1), tuple(datas), np.array(dezenas))


def test_anos_e_pesos():
    a = _amostra_uniforme()
    assert anos_disponiveis(a) == [2020, 2021, 2022]
    w = pesos_do_ano(a, 2021)
    assert set(w) == set(range(1, 61))
    assert min(w.values()) >= 1.0  # suavização: nenhuma dezena com peso zero
    assert sum(w.values()) == pytest.approx(100 * 6 + 60)


def test_ajuste_gaussiano_do_acaso():
    aj = ajuste_gaussiano(_amostra_uniforme(), 2020)
    assert aj.concursos == 100
    assert aj.media == pytest.approx(10.0)
    assert aj.desvio_acaso == pytest.approx(3.0)
    assert 0 <= aj.p_dispersao <= 1


def test_linhas_da_cartela():
    r = linhas_do_ano(_amostra_uniforme(), 2020)
    assert len(r["linhas"]) == 5 and len(r["todas"]) == 6
    assert sum(l["vezes"] for l in r["todas"]) == 600
    assert [l["vezes"] for l in r["linhas"]] == sorted((l["vezes"] for l in r["linhas"]), reverse=True)
    assert r["todas"][0]["faixa"] == "01–10" and r["todas"][5]["faixa"] == "51–60"
    assert all(l["esperado"] == 100 for l in r["todas"])


def test_linhas_qui2_calibrado():
    """Sob H0 o teste entre linhas rejeita perto de 5% a 5%."""
    rej = sum(linhas_do_ano(_amostra_uniforme((2030,), seed=s), 2030)["p_valor"] < 0.05
              for s in range(400))
    assert 0.02 <= rej / 400 <= 0.09


def test_resumo_ano():
    r = resumo_ano(_amostra_uniforme(), 2022)
    assert len(r["frequencias"]) == 60 and sum(r["frequencias"]) == 600
    assert len(r["mais_sorteadas"]) == 10


def test_probabilidades_inclusao_somam_6():
    q = probabilidades_inclusao({d: 1.0 for d in range(1, 61)}, jogos=4000, seed=1)
    assert q.sum() == pytest.approx(6.0)
    assert np.allclose(q, 0.1, atol=0.02)


def test_validar_anos_no_acaso():
    v = validar_anos(_amostra_uniforme(), b=200, seed=3)
    assert [(p["ano_pesos"], p["ano_teste"]) for p in v["pares"]] == [(2020, 2021), (2021, 2022)]
    assert v["concursos_testados"] == 200
    assert 0 < v["p_valor"] <= 1
    assert abs(v["ganho_por_jogo"]) < 0.05


def test_backend_ponderado_favorece_peso_alto():
    pesos = {d: (50.0 if d <= 6 else 1.0) for d in range(1, 61)}
    r = PythonBackend().simular(2000, top_k=50, seed=7, pesos=pesos)
    assert r.avaliados == 2000
    altos = sum(sum(1 for d in j.numeros if d <= 6) for j in r.top) / len(r.top)
    assert altos > 3  # uniforme daria 0,6


# -- API e CLI ---------------------------------------------------------------
@pytest.fixture
def cliente_dois_anos(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from megasena import config
    from megasena.db import BancoSorteios, RegistroConcurso
    from megasena.engine import MegaSenaEngine
    from megasena.web.api import criar_app

    a = _amostra_uniforme((2023, 2024), por_ano=60, seed=5)
    caminho = tmp_path / "megasena.db"
    with BancoSorteios(caminho) as banco:
        banco.gravar([
            RegistroConcurso(numero=int(n), data=f"{d[:8]}{1 + i % 28:02d}",
                             dezenas=[int(x) for x in s], fonte="teste")
            for i, (n, d, s) in enumerate(zip(a.concursos, a.datas, a.dezenas))
        ])
    monkeypatch.setattr(config, "ARQUIVO_DB", caminho)
    engine = MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")
    return TestClient(criar_app(engine, frequencia_do_banco=False))


def test_api_por_ano(cliente_dois_anos):
    r = cliente_dois_anos.get("/api/por-ano?ano=2023&simulacoes=100")
    assert r.status_code == 200
    j = r.json()
    assert j["anos"] == [2023, 2024] and j["ano"] == 2023 and j["concursos"] == 60
    assert len(j["linhas"]["linhas"]) == 5
    assert [(p["ano_pesos"], p["ano_teste"]) for p in j["validacao"]["pares"]] == [(2023, 2024)]
    assert cliente_dois_anos.get("/api/por-ano?simulacoes=100").json()["ano"] == 2024
    assert cliente_dois_anos.get("/api/por-ano?ano=2010").status_code == 422
    assert cliente_dois_anos.get("/api/por-ano?simulacoes=5").status_code == 422


def test_api_simulate_com_ano(cliente_dois_anos):
    r = cliente_dois_anos.post("/api/simulate", json={"n": 500, "top_k": 3, "seed": 1, "ano": 2024})
    assert r.status_code == 200
    assert r.json()["ano"] == 2024 and r.json()["avaliados"] == 500
    assert cliente_dois_anos.post("/api/simulate", json={"n": 50}).json()["ano"] is None
    assert cliente_dois_anos.post("/api/simulate", json={"n": 50, "ano": 2020}).status_code == 422


def test_api_por_ano_sem_banco(tmp_path, monkeypatch, cliente_dois_anos):
    from megasena import config

    monkeypatch.setattr(config, "ARQUIVO_DB", tmp_path / "nao_existe.db")
    assert cliente_dois_anos.get("/api/por-ano").status_code == 404
