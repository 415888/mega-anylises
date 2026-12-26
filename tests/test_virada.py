"""Dezenas inéditas da Mega da Virada: lista vinda do banco e regra bônus nos jogos."""

import pytest
from fastapi.testclient import TestClient

from megasena import config
from megasena.backends.python_backend import PythonBackend
from megasena.core.historical import VIRADA_NAO_CAIU
from megasena.db import BancoSorteios, RegistroConcurso, ler_viradas
from megasena.web.api import criar_app

INEDITAS_2025 = [7, 8, 26, 28, 39, 44, 54, 60]
POOL_MISTO = [4, 7, 8, 9, 15, 19, 26, 28, 33, 37, 44, 48, 54, 56, 60]


def _qtd(numeros, virada=VIRADA_NAO_CAIU):
    return sum(n in virada for n in numeros)


def _banco(tmp_path, sorteios):
    caminho = tmp_path / "v.db"
    with BancoSorteios(caminho) as b:
        b.gravar([RegistroConcurso(numero=i, data=d, dezenas=dz, fonte="caixa-api")
                  for i, (d, dz) in enumerate(sorteios, 1)])
    return caminho


def _viradas_ate(ano):
    return [(f"{a}-12-31", [1, 2, 3, 4, 5, 6]) for a in range(2009, ano + 1)]


def test_banco_oficial_confere_com_a_reserva():
    edicoes = [e for e in ler_viradas(config.ARQUIVO_DB) if e["ano"] <= 2025]
    assert [e["ano"] for e in edicoes] == list(range(2009, 2026))
    assert edicoes[-1]["concurso"] == 2955 and edicoes[-1]["data"] == "2026-01-01"
    saiu = {n for e in edicoes for n in e["dezenas"]}
    assert sorted(set(range(1, 61)) - saiu) == INEDITAS_2025 == sorted(VIRADA_NAO_CAIU)


def test_31_de_dezembro_antes_de_2009_nao_e_virada(tmp_path):
    caminho = _banco(tmp_path, [("2008-12-31", [50, 51, 52, 53, 54, 55]), *_viradas_ate(2010)])
    assert [e["ano"] for e in ler_viradas(caminho)] == [2009, 2010]


def test_banco_sem_uma_edicao_nao_responde(tmp_path):
    assert ler_viradas(_banco(tmp_path, _viradas_ate(2012)[1:])) is None
    faltando_a_ultima = [*_viradas_ate(2012), ("2014-02-01", [1, 2, 3, 4, 5, 6])]
    assert ler_viradas(_banco(tmp_path, faltando_a_ultima)) is None


def test_motor_atualiza_a_lista_depois_de_uma_virada(tmp_path, engine_temporario):
    caminho = _banco(tmp_path, _viradas_ate(2025))
    assert 7 in engine_temporario.sincronizar_virada(caminho)
    with BancoSorteios(caminho) as b:
        b.gravar([RegistroConcurso(numero=99, data="2026-12-31",
                                   dezenas=[7, 8, 9, 10, 11, 12], fonte="caixa-api")])
    assert 7 not in engine_temporario.sincronizar_virada(caminho)


def test_bonus_aprova_exatamente_os_jogos_com_uma_inedita(engine_temporario):
    livres = engine_temporario.combinacoes(POOL_MISTO, top_k=5005)
    bonus = engine_temporario.combinacoes(POOL_MISTO, top_k=5005, regra_bonus=True)
    esperado = [j.numeros for j in livres.top if _qtd(j.numeros) == 1]
    assert esperado and [j.numeros for j in bonus.top] == esperado
    assert bonus.aprovados == len(esperado) < livres.aprovados


def test_bonus_soma_com_a_regra_opcional(engine_temporario):
    r = engine_temporario.combinacoes(POOL_MISTO, top_k=100, impares=2, regra_bonus=True)
    assert r.top and all(_qtd(j.numeros) == 1 and sum(n % 2 for n in j.numeros) == 2 for j in r.top)


def test_conjunto_sem_inedita_nao_gera_e_explica(engine_temporario):
    pool = [n for n in range(1, 61) if n not in VIRADA_NAO_CAIU][::4]
    assert engine_temporario.auxiliar(pool).resultado.aprovados
    diag = engine_temporario.auxiliar(pool, regra_bonus=True)
    assert diag.resultado.aprovados == 0
    assert any("Regra bônus" in s for s in diag.sugestoes)


def test_sem_a_regra_bonus_nada_muda(engine_temporario):
    livre = engine_temporario.combinacoes(POOL_MISTO, top_k=15)
    puro = PythonBackend().enumerar(POOL_MISTO, top_k=15, rs=engine_temporario.regras(),
                                    cfg=engine_temporario.score_cfg)
    assert [j.numeros for j in livre.top] == [j.numeros for j in puro.top]
    assert max(_qtd(j.numeros) for j in livre.top) > 1


@pytest.mark.parametrize("regra", [None, "virada", "freq", "score"])
def test_simulacao_com_bonus(engine_temporario, regra):
    r = engine_temporario.simular(3000, top_k=20, regra_opcional=regra,
                                  regra_bonus=True)
    assert len(r.top) == 20 and all(_qtd(j.numeros) == 1 for j in r.top)


def test_api_virada_e_busca(tmp_path, engine_temporario):
    cliente = TestClient(criar_app(engine_temporario))
    r = cliente.get("/api/virada").json()
    vezes = {v["n"]: v["qtd"] for v in r["vezes"]}
    assert r["ineditas"] == [n for n, q in vezes.items() if q == 0]
    assert sum(vezes.values()) == 6 * len(r["edicoes"])
    assert r["ineditas_esperadas"] == pytest.approx(60 * 0.9 ** len(r["edicoes"]))
    marcadas = [d["n"] for d in cliente.get("/api/matriz").json()["dezenas"] if d["virada"]]
    assert marcadas == r["ineditas"]
    top = cliente.post("/api/combine", json={"pool": POOL_MISTO, "top_k": 5,
                                             "regra_bonus": True}).json()["top"]
    assert top and all(len(j["ineditas_virada"]) == 1 for j in top)


def test_api_virada_sem_banco(tmp_path, monkeypatch, engine_temporario):
    monkeypatch.setattr(config, "ARQUIVO_DB", tmp_path / "nao-existe.db")
    assert TestClient(criar_app(engine_temporario)).get("/api/virada").status_code == 404


def test_validar_um_jogo_com_a_regra_bonus(engine_temporario):
    cliente = TestClient(criar_app(engine_temporario))

    def validar(dezenas, bonus):
        return cliente.post("/api/validate", json={"dezenas": dezenas, "regra_bonus": bonus}).json()

    quantas = {}
    for j in engine_temporario.combinacoes(POOL_MISTO, top_k=5005).top:
        quantas.setdefault(_qtd(j.numeros), list(j.numeros))
    assert {0, 1, 2} <= set(quantas)
    for q, dezenas in quantas.items():
        assert validar(dezenas, False)["ok"]
        r = validar(dezenas, True)
        assert r["ok"] == (q == 1)
        assert r["ok"] or f"(tem {q})" in r["motivo"]
