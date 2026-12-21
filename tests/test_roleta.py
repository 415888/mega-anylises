"""Roleta Qmaternion: distribuição exata, giros e a aba do app web."""

from __future__ import annotations

import random
from collections import Counter
from fractions import Fraction

import pytest

from megasena import roleta


def test_pesos_iguais_ao_estudo_qmaternion():
    from megasena.inferencia import qmaternion as qm

    assert roleta.PESOS == qm.PESOS


@pytest.mark.parametrize("lados", roleta.LADOS)
def test_metade_das_faces_com_giro_repetido_e_uniforme(lados):
    dist = roleta.distribuicao(lados, "metade", "girar")
    assert set(dist) == set(range(1, 61))
    assert all(p == Fraction(1, 60) for p in dist.values())
    assert roleta.uniforme(lados, "metade", "girar")


def test_troca_dobra_a_chance_de_1_a_4():
    dist = roleta.distribuicao(6, "metade", "trocar")
    assert sum(dist.values()) == 1
    for n in (1, 2, 3, 4):
        assert dist[n] == Fraction(2, 64)
    assert all(dist[n] == Fraction(1, 64) for n in range(5, 61))
    assert not roleta.uniforme(6, "metade", "trocar")


def test_regra_de_troca():
    assert [roleta.resolver(t, "trocar") for t in (0, 61, 62, 63)] == [1, 2, 3, 4]
    assert [roleta.resolver(t, "girar") for t in (0, 61, 62, 63)] == [None] * 4
    assert roleta.resolver(23, "girar") == 23


def test_uma_face_so_favorece_poucos_bits():
    dist = roleta.distribuicao(6, "uma", "girar")
    assert dist[1] > dist[3] > dist[7] > dist[15]
    assert not roleta.uniforme(6, "uma", "girar")


def test_toda_dezena_e_alcancavel():
    for faces in roleta.FACES:
        assert all(p > 0 for p in roleta.distribuicao(6, faces, "girar").values())


def test_giro_soma_os_pesos_visiveis():
    rng = random.Random(1)
    for _ in range(200):
        g = roleta.girar(rng)
        assert 0 <= g["total"] <= 63
        assert g["total"] == sum(g["visiveis"].values())
        for w, face in g["faces"].items():
            assert g["visiveis"][w] == (w if face % 2 == 0 else 0)


def test_sortear_jogo_tem_6_dezenas_distintas():
    jogo = roleta.sortear_jogo(random.Random(3))
    assert len(jogo) == 6 == len(set(jogo))
    assert all(1 <= d <= 60 for d in jogo)


def test_monte_carlo_honesto_e_compativel_com_uniforme():
    stats = pytest.importorskip("scipy.stats")
    rng = random.Random(42)
    c = Counter(roleta.sortear_dezena(rng)[0] for _ in range(30_000))
    assert stats.chisquare([c[n] for n in range(1, 61)]).pvalue > 0.001


def test_parametros_invalidos():
    with pytest.raises(ValueError):
        roleta.distribuicao(5)
    with pytest.raises(ValueError):
        roleta.distribuicao(6, "todas")
    with pytest.raises(ValueError):
        roleta.distribuicao(6, "metade", "ignorar")


# ---------------------------------------------------------------------------
# API e front-end
# ---------------------------------------------------------------------------
@pytest.fixture
def cliente(tmp_path):
    pytest.importorskip("fastapi", reason="fastapi não instalado")
    from fastapi.testclient import TestClient

    from megasena.engine import MegaSenaEngine
    from megasena.web.api import criar_app

    engine = MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")
    return TestClient(criar_app(engine, frequencia_do_banco=False))


def test_api_roleta_cartoes_e_distribuicao(cliente):
    r = cliente.get("/api/roleta").json()
    assert r["pesos"] == [32, 1, 16, 2, 8, 4]
    assert [c["nome"] for c in r["cartoes"]] == ["X1", "X2", "X3", "X4", "X5", "X6"]
    x2 = next(c for c in r["cartoes"] if c["peso"] == 1)
    assert x2["dezenas"] == list(range(1, 61, 2))   # X2 = ímpares
    assert r["uniforme"] is True
    assert r["distribuicao"] == pytest.approx([1 / 60] * 60)
    assert r["troca"] == {"0": 1, "61": 2, "62": 3, "63": 4}


def test_api_roleta_troca_e_viciada(cliente):
    r = cliente.get("/api/roleta", params={"fora": "trocar"}).json()
    assert r["uniforme"] is False
    assert r["distribuicao"][:5] == pytest.approx([2 / 64] * 4 + [1 / 64])


def test_api_roleta_rejeita_lados_invalidos(cliente):
    assert cliente.get("/api/roleta", params={"lados": 5}).status_code == 422


def test_aba_roleta_no_html(cliente):
    html = cliente.get("/").text
    assert 'data-painel="p-roleta"' in html
    assert 'id="p-roleta"' in html
    assert "/static/roleta.js" in html
    assert cliente.get("/static/roleta.js").status_code == 200
