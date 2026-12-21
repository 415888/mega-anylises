"""Caderno dos jogos feitos (aba Caderno): banco próprio, conferência e API."""

from __future__ import annotations

import sqlite3
from math import comb

import pytest
from fastapi.testclient import TestClient

from megasena.db import BancoSorteios, Premio, RegistroConcurso
from megasena.db.caderno import Caderno, JogoFeito, esperado_acaso, faixas
from megasena.engine import MegaSenaEngine
from megasena.web.api import criar_app

RESULTADO_2810 = [1, 17, 19, 29, 50, 57]


@pytest.fixture
def banco(tmp_path):
    """megasena.db de teste: dois concursos de dezembro/2024, um deles a Virada."""
    caminho = tmp_path / "megasena.db"
    with BancoSorteios(caminho) as b:
        b.gravar([
            RegistroConcurso(numero=2809, data="2024-12-17", dezenas=[3, 8, 14, 22, 41, 60],
                             fonte="caixa-api"),
            RegistroConcurso(
                numero=2810, data="2024-12-31", dezenas=RESULTADO_2810, fonte="caixa-api",
                rateio=[Premio(1, "6 acertos", 8, 79435770.67),
                        Premio(2, "5 acertos", 2201, 65895.79),
                        Premio(3, "4 acertos", 190779, 1086.04)],
            ),
            RegistroConcurso(numero=2955, data="2026-01-01", dezenas=[9, 13, 21, 32, 33, 59],
                             fonte="caixa-api"),
        ])
    return caminho


@pytest.fixture
def cliente(tmp_path, banco, monkeypatch):
    from megasena import config

    monkeypatch.setattr(config, "ARQUIVO_DB", banco)
    monkeypatch.setattr(config, "ARQUIVO_CADERNO", tmp_path / "caderno.db")
    engine = MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")
    return TestClient(criar_app(engine, frequencia_do_banco=False))


# ---------------------------------------------------------------------------
# Matemática
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("n", range(6, 13))
def test_faixas_somam_as_combinacoes_premiadas(n):
    """Contagem direta: todas as C(n,6) apostas simples, classificadas por acertos."""
    from itertools import combinations

    jogo = list(range(1, n + 1))
    for k in range(0, 7):
        sorteio = set(jogo[:k]) | set(range(61 - (6 - k), 61))
        conta = {"sena": 0, "quina": 0, "quadra": 0}
        for c in combinations(jogo, 6):
            acertos = len(sorteio.intersection(c))
            if acertos >= 4:
                conta[{6: "sena", 5: "quina", 4: "quadra"}[acertos]] += 1
        assert faixas(n, k) == conta


def test_esperado_acaso_aposta_simples():
    e = esperado_acaso(6)
    assert e["sena"] == pytest.approx(1 / 50_063_860)
    assert e["quadra"] == pytest.approx(21_465 / 50_063_860)  # 1 em 2.332
    assert esperado_acaso(8)["sena"] == pytest.approx(28 / 50_063_860)


@pytest.mark.parametrize("kwargs", [
    {"dezenas": [1, 2, 3, 4, 5]},                         # poucas
    {"dezenas": list(range(1, 22))},                      # muitas
    {"dezenas": [0, 2, 3, 4, 5, 6]},                      # fora de 1..60
    {"dezenas": [1, 2, 3, 4, 5, 6], "mes": 13},
    {"dezenas": [1, 2, 3, 4, 5, 6], "tipo": "especial"},
])
def test_jogo_feito_rejeita_entrada_invalida(kwargs):
    base = {"ano": 2024, "mes": 5} | kwargs
    with pytest.raises(ValueError):
        JogoFeito(**base)


# ---------------------------------------------------------------------------
# Banco do caderno
# ---------------------------------------------------------------------------
def test_caderno_confere_e_nao_altera_os_concursos(tmp_path, banco):
    antes = banco.read_bytes()
    with Caderno(tmp_path / "caderno.db", banco) as cad:
        cad.adicionar(JogoFeito(ano=2024, mes=12, tipo="virada", concurso=2810,
                                dezenas=[1, 17, 19, 29, 50, 2, 3, 4]))
        dados = cad.conferir()
    assert banco.read_bytes() == antes  # megasena.db só é lido

    jogo = dados["jogos"][0]
    assert jogo["situacao"] == "conferido"
    assert jogo["acertos"] == [1, 17, 19, 29, 50]
    assert jogo["faixas"] == {"sena": 0, "quina": 3, "quadra": 15}
    assert jogo["apostas_simples"] == comb(8, 6)
    assert jogo["valor_estimado"] == 28 * 5.00       # preço de 2024
    assert jogo["premio_estimado"] == pytest.approx(3 * 65895.79 + 15 * 1086.04)
    assert dados["total"]["saldo"] == pytest.approx(jogo["premio_estimado"] - 140.0)

    # a tabela do caderno não existe no banco de concursos
    con = sqlite3.connect(banco)
    tabelas = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    con.close()
    assert "jogo_feito" not in tabelas


def test_situacoes_e_resumo_por_mes_e_ano(tmp_path, banco):
    with Caderno(tmp_path / "caderno.db", banco) as cad:
        cad.adicionar(JogoFeito(ano=2024, mes=12, concurso=2809, dezenas=[3, 8, 10, 11, 12, 13]))
        cad.adicionar(JogoFeito(ano=2024, mes=12, concurso=9999, dezenas=[1, 2, 3, 4, 5, 6],
                                valor_pago=6))
        cad.adicionar(JogoFeito(ano=2023, mes=3, dezenas=[1, 2, 3, 4, 5, 6], premio=10))
        dados = cad.conferir()

    situacoes = sorted(j["situacao"] for j in dados["jogos"])
    assert situacoes == ["aguardando", "conferido", "sem_concurso"]
    assert [g["ano"] for g in dados["por_ano"]] == [2024, 2023]
    dez = dados["por_mes"][0]
    assert (dez["ano"], dez["mes"], dez["jogos"]) == (2024, 12, 2)
    assert dez["gasto"] == pytest.approx(5.0 + 6.0)
    assert dez["max_acertos"] == 2
    assert dados["por_ano"][1]["premios"] == 10  # prêmio informado vale mais que o rateio
    assert dados["anos"] == [2024, 2023]


def test_csv_ida_e_volta(tmp_path, banco):
    with Caderno(tmp_path / "a.db", banco) as cad:
        cad.adicionar(JogoFeito(ano=2022, mes=12, tipo="virada", concurso=2550,
                                dezenas=[4, 10, 29, 33, 41, 52], valor_pago=4.5,
                                observacao="Virada; com a família"))
        texto = cad.exportar_csv()
    with Caderno(tmp_path / "b.db", banco) as cad:
        assert cad.importar_csv(texto) == {"importados": 1}
        jogo = cad.jogos()[0]
    assert (jogo["tipo"], jogo["concurso"], jogo["dezenas"], jogo["valor_pago"]) == (
        "virada", 2550, "04 10 29 33 41 52", 4.5)
    assert jogo["observacao"] == "Virada; com a família"


def test_importar_csv_e_tudo_ou_nada(tmp_path, banco):
    csv = "ano;mes;dezenas\n2023;5;01 02 03 04 05 06\n2023;13;01 02 03 04 05 06\n"
    with Caderno(tmp_path / "c.db", banco) as cad:
        with pytest.raises(ValueError, match="linha 3"):
            cad.importar_csv(csv)
        assert cad.jogos() == []


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
def test_api_ciclo_completo(cliente):
    r = cliente.post("/api/caderno", json={
        "ano": 2024, "mes": 12, "tipo": "virada", "concurso": 2810,
        "dezenas": RESULTADO_2810, "observacao": "sonho",
    })
    assert r.status_code == 200
    jogo_id = r.json()["id"]

    dados = cliente.get("/api/caderno").json()
    assert dados["jogos"][0]["faixas"]["sena"] == 1
    assert dados["total"]["virada"] == 1

    r = cliente.put(f"/api/caderno/{jogo_id}", json={
        "ano": 2024, "mes": 12, "tipo": "comum", "concurso": 2809,
        "dezenas": [3, 8, 14, 22, 41, 59], "valor_pago": 5,
    })
    assert r.status_code == 200
    jogo = cliente.get("/api/caderno", params={"ano": 2024}).json()["jogos"][0]
    assert (jogo["tipo"], len(jogo["acertos"]), jogo["faixas"]["quina"]) == ("comum", 5, 1)

    assert cliente.delete(f"/api/caderno/{jogo_id}").status_code == 200
    assert cliente.delete(f"/api/caderno/{jogo_id}").status_code == 404
    assert cliente.get("/api/caderno").json()["jogos"] == []


@pytest.mark.parametrize("dezenas", [[1, 1, 2, 3, 4, 5], [1, 2, 3, 4, 5], [0, 1, 2, 3, 4, 5]])
def test_api_rejeita_dezenas_invalidas(cliente, dezenas):
    r = cliente.post("/api/caderno", json={"ano": 2024, "mes": 1, "dezenas": dezenas})
    assert r.status_code == 422


def test_api_concursos_do_mes_inclui_a_virada(cliente):
    dez24 = cliente.get("/api/caderno/concursos", params={"ano": 2024, "mes": 12}).json()
    assert [(c["numero"], c["virada"]) for c in dez24["concursos"]] == [(2809, False), (2810, True)]
    # Virada de 2025 com resultado em 01/01/2026 aparece em dezembro/2025
    dez25 = cliente.get("/api/caderno/concursos", params={"ano": 2025, "mes": 12}).json()
    assert [(c["numero"], c["virada"]) for c in dez25["concursos"]] == [(2955, True)]


def test_api_exporta_e_importa_csv(cliente):
    r = cliente.post("/api/caderno/importar", json={
        "csv": "ano,mes,tipo,concurso,dezenas,valor_pago\n2024,12,virada,2810,01 02 03 04 05 06 07,\"35,00\"\n"})
    assert r.json() == {"importados": 1}
    r = cliente.get("/api/caderno/exportar.csv")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    assert "2024;12;virada;2810;01 02 03 04 05 06 07;35,00" in r.text

    r = cliente.post("/api/caderno/importar", json={"csv": "x;y\n1;2\n"})
    assert r.status_code == 422


def test_aba_caderno_no_index(cliente):
    html = cliente.get("/").text
    assert 'data-painel="p-caderno"' in html
    assert 'id="p-caderno"' in html
