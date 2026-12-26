"""Combinações por score, no painel do administrador (score_minimo.py e /api/score)."""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pytest

from megasena import score_minimo as sm
from megasena.core.scoring import SCORE_PADRAO
from megasena.engine import MegaSenaEngine
from megasena.inferencia.dados import AmostraSorteios
from megasena.inferencia.montecarlo import simular_matriz


@pytest.fixture
def motor(tmp_path):
    return MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")


def test_soma_das_notas_e_o_score_e_nunca_fica_abaixo_dele(motor):
    nota = sm.notas(motor)
    for jogo in simular_matriz(3000, np.random.default_rng(1)):
        v = motor.validar([int(n) for n in jogo])
        if v.ok:
            top4 = len(motor.ruleset.top4 & set(jogo.tolist()))
            desconto = SCORE_PADRAO.p_top4_excesso * (top4 - 2) if top4 >= 3 else 0
            assert nota[jogo - 1].sum() - desconto == pytest.approx(motor.pontuar(jogo.tolist(), v.score_regional))


def test_maiores_sao_mesmo_os_maiores(motor):
    achados = sm.maiores(motor, 5, 9)
    # Conferência à parte, com folga: as 26 dezenas de maior nota, uma a uma.
    nota = sm.notas(motor)
    pool = sorted(int(i) + 1 for i in np.argsort(-nota)[:26])
    corte = achados[-1].score_analise
    acima = set()
    for c in combinations(pool, 6):
        if sum(nota[n - 1] for n in c) > corte + 1e-6:
            v = motor.validar(c)
            if v.ok and motor.pontuar(c, v.score_regional) > corte + 1e-6:
                acima.add(c)
    assert acima <= {j.numeros for j in achados}
    assert len(acima) <= 4 and len(achados) == 5
    assert [j.score_analise for j in achados] == sorted((j.score_analise for j in achados), reverse=True)


@pytest.mark.parametrize("ordem", ["maiores", "variados"])
def test_todos_aprovados_diferentes_e_acima_do_minimo(motor, ordem):
    rng = np.random.default_rng(2)
    jogos = sm.maiores(motor, 20, 10) if ordem == "maiores" else sm.variados(motor, 20, 10, rng)
    assert len({j.numeros for j in jogos}) == 20
    for j in jogos:
        v = motor.validar(j.numeros)
        assert v.ok and motor.pontuar(j.numeros, v.score_regional) > 10


def test_minimo_impossivel_nao_acha_nada(motor):
    assert sm.maiores(motor, 10, 20) == []


def test_historico_honesto_so_usa_sorteios_anteriores_as_tabelas(motor):
    dez = simular_matriz(1500, np.random.default_rng(3))
    amostra = AmostraSorteios(np.arange(1, 1501), ("2020-01-01",) * 1200 + ("2025-01-01",) * 300, dez)
    r = sm.contra_o_acaso(motor, amostra, 9)
    assert r["historico"]["sorteios"] == 1200
    assert 0.2 < r["parcela"] < 0.7 and r["historico"]["p"] > 0.01
    # Raro demais para a aproximação: não inventa um p.
    assert sm.contra_o_acaso(motor, amostra, 13.5)["historico"]["p"] is None


def test_api(tmp_path, motor, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from megasena import config
    from megasena.web.api import criar_app

    monkeypatch.setattr(config, "ARQUIVO_DB", tmp_path / "nao-existe.db")
    c = TestClient(criar_app(motor, frequencia_do_banco=False))
    r = c.get("/api/score?quantos=5").json()
    assert r["minimo"] == 9 and len(r["jogos"]) == 5 and r["historico"] is None
    assert all(j["score_analise"] > 9 for j in r["jogos"])
    for ruim in ("quantos=0", "quantos=101", "minimo=-1", "minimo=nan", "ordem=x"):
        assert c.get(f"/api/score?{ruim}").status_code == 422
