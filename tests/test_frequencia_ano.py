"""Frequências do ano corrente lidas do banco (▲ top 10 / ▼ bottom 10 da cartela)."""

from datetime import date

from megasena.db import BancoSorteios, RegistroConcurso, ler_frequencia_ano
from megasena.engine import MegaSenaEngine

ANO = date.today().year


def _banco(tmp_path, sorteios):
    caminho = tmp_path / "f.db"
    with BancoSorteios(caminho) as b:
        b.gravar([RegistroConcurso(numero=i, data=d, dezenas=dz, fonte="caixa-api")
                  for i, (d, dz) in enumerate(sorteios, 1)])
    return caminho


def test_conta_so_o_ano_corrente(tmp_path):
    caminho = _banco(tmp_path, [
        (f"{ANO - 1}-12-30", [1, 2, 3, 4, 5, 6]),
        (f"{ANO}-01-03", [1, 2, 3, 4, 5, 7]),
        (f"{ANO}-01-06", [1, 2, 8, 9, 10, 11]),
    ])
    r = ler_frequencia_ano(caminho)
    assert r["ano"] == ANO and r["sorteios"] == 2
    assert r["freq"][1] == 2 and r["freq"][6] == 0 and r["freq"][7] == 1
    assert len(r["freq"]) == 60


def test_ano_sem_sorteio_cai_para_o_ultimo(tmp_path):
    caminho = _banco(tmp_path, [(f"{ANO - 1}-12-30", [1, 2, 3, 4, 5, 6])])
    r = ler_frequencia_ano(caminho)
    assert r["ano"] == ANO - 1 and r["sorteios"] == 1


def test_engine_troca_top10_e_segue_o_banco(tmp_path):
    caminho = _banco(tmp_path, [(f"{ANO}-01-03", [11, 22, 33, 44, 55, 60])] * 1)
    motor = MegaSenaEngine(caminho_dados=str(tmp_path / "jogos.json"))
    info = motor.sincronizar_frequencia(caminho)
    assert info["ano"] == ANO and motor.ano_frequencia == ANO
    assert {11, 22, 33, 44, 55, 60} <= motor.ruleset.top10
    assert not ({11, 22, 33, 44, 55, 60} & motor.ruleset.bot10)

    with BancoSorteios(caminho) as b:   # novo concurso: relê sem reiniciar
        b.gravar([RegistroConcurso(numero=2, data=f"{ANO}-01-06",
                                   dezenas=[1, 2, 3, 4, 5, 6], fonte="caixa-api")])
    assert motor.sincronizar_frequencia(caminho)["sorteios"] == 2


def test_matriz_da_api_usa_o_ano_do_banco(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from megasena import config
    from megasena.web.api import criar_app

    caminho = _banco(tmp_path, [(f"{ANO}-01-03", [11, 22, 33, 44, 55, 60])])
    monkeypatch.setattr(config, "ARQUIVO_DB", caminho)
    motor = MegaSenaEngine(caminho_dados=str(tmp_path / "jogos.json"), backend="python")
    dados = TestClient(criar_app(motor)).get("/api/matriz").json()
    assert dados["frequencia"]["ano"] == ANO
    assert dados["frequencia"]["sorteios"] == 1
    top = {d["n"] for d in dados["dezenas"] if d["top10"]}
    assert {11, 22, 33, 44, 55, 60} <= top
