"""Perfil comum: contagens, chances exatas, sorteio do app e rotas."""

import random
from itertools import product
from math import comb

import pytest

pytest.importorskip("fastapi", reason="fastapi não instalado")
from fastapi.testclient import TestClient

from megasena.core import perfil_comum as pc
from megasena.core.constants import PRIMOS, TOTAL_COMBINACOES, UNIVERSO
from megasena.core.historical import VIRADA_NAO_CAIU
from megasena.web.api import criar_app

COMUM = [4, 15, 26, 33, 37, 54]
SEIS_FAIXAS = [4, 15, 26, 33, 48, 52]


@pytest.fixture
def cliente(engine_temporario):
    return TestClient(criar_app(engine_temporario, frequencia_do_banco=False))


def test_contagens_nas_bordas_das_faixas():
    assert pc.contar([10, 11, 20, 21, 30, 31], VIRADA_NAO_CAIU) == {
        "faixas": 4, "primos": 2, "ineditas": 0}
    assert pc.contar([7, 8, 26, 28, 39, 60], VIRADA_NAO_CAIU) == {
        "faixas": 4, "primos": 1, "ineditas": 6}


def test_chances_batem_com_a_hipergeometrica_e_com_a_contagem_completa():
    ch = pc.chances(VIRADA_NAO_CAIU)
    for chave, k in (("primos", len(PRIMOS)), ("ineditas", len(VIRADA_NAO_CAIU))):
        for q in range(7):
            assert ch[chave][q] == pytest.approx(comb(k, q) * comb(60 - k, 6 - q) / comb(60, 6))
    assert ch["faixas"][6] == pytest.approx(10**6 / comb(60, 6))
    assert all(sum(v) == pytest.approx(1) for v in ch.values())
    # número achado listando as 50.063.860 combinações uma a uma
    assert round(pc.chance_do_perfil(VIRADA_NAO_CAIU) * TOTAL_COMBINACOES) == 44_854_678


def test_perfil_acompanha_a_lista_de_ineditas():
    assert pc.chances(frozenset())["ineditas"][0] == 1
    assert not pc.avaliar([7, 8, 26, 33, 37, 54], VIRADA_NAO_CAIU)["dentro"]
    assert pc.avaliar([7, 8, 26, 33, 37, 54], VIRADA_NAO_CAIU - {7, 54})["dentro"]


@pytest.mark.parametrize("impares,bonus", list(product([None, 0, 3], [False, True])))
def test_gerar_respeita_regras_e_perfil(engine_temporario, impares, bonus):
    rng = random.Random(7)
    for _ in range(30):
        j = engine_temporario.gerar(impares, regra_bonus=bonus, rng=rng)
        assert engine_temporario.validar(j, impares, regra_bonus=bonus).ok
        assert pc.avaliar(j, engine_temporario.ruleset.virada)["dentro"]


def test_gerar_usa_todas_as_dezenas(engine_temporario):
    rng = random.Random(1)
    assert {n for _ in range(400) for n in engine_temporario.gerar(rng=rng)} == set(UNIVERSO)


def test_rota_gerar(cliente):
    assert len(cliente.post("/api/gerar", json={}).json()["dezenas"]) == 6
    r = cliente.post("/api/gerar", json={"impares": 0, "primos": 0})   # nenhum jogo atende
    assert r.status_code == 422 and "não achei" in r.json()["detail"]


def test_rota_perfil_informa_sem_reprovar(cliente):
    d = cliente.post("/api/perfil", json={"jogos": [{"dezenas": COMUM}, {"dezenas": SEIS_FAIXAS}]}).json()
    assert d["chance"] == pytest.approx(0.89595, abs=1e-5)
    comum, fora = d["jogos"]
    assert comum["dentro"] and not fora["dentro"]
    assert [(i["id"], i["qtd"], i["comum"]) for i in fora["itens"] if not i["dentro"]] == [
        ("faixas", 6, "3 a 5")]
    # o aviso é da tela: a validação e o salvamento seguem só as regras
    assert cliente.post("/api/validate", json={"dezenas": SEIS_FAIXAS}).json()["ok"]
    assert cliente.post("/api/jogos", json={"jogos": [SEIS_FAIXAS]}).json()["salvos"] == 1


def test_busca_filtra_pelo_perfil_so_quando_pedido(cliente):
    pool = [4, 7, 8, 13, 15, 26, 28, 33, 37, 48, 52, 59]
    ler = lambda d: cliente.post("/api/perfil", json={
        "jogos": [{"dezenas": j["numeros"]} for j in d["top"]]}).json()["jogos"]
    livre = cliente.post("/api/combine", json={"pool": pool, "top_k": 100}).json()
    perfil = cliente.post("/api/combine", json={"pool": pool, "top_k": 100, "perfil_comum": True}).json()
    assert 0 < perfil["aprovados"] < livre["aprovados"]
    assert all(p["dentro"] for p in ler(perfil)) and not all(p["dentro"] for p in ler(livre))

    mc = cliente.post("/api/simulate", json={"n": 5000, "seed": 1, "top_k": 50, "perfil_comum": True}).json()
    assert mc["top"] and all(p["dentro"] for p in ler(mc))
    assert mc["aprovados"] / 5000 == pytest.approx(0.8215, abs=0.03)
