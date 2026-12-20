"""Banco SQL dos sorteios: schema, prioridade de fontes, API da Caixa e exportação."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from megasena.core.importers import carregar_historico
from megasena.db import BancoSorteios, RegistroConcurso, registros_da_planilha
from megasena.db.caixa import concursos_a_buscar, converter

RAIZ = Path(__file__).resolve().parent.parent
PLANILHA = RAIZ / "data" / "planilhas" / "MEGA SENA 2022.xlsx"

# Mesmo formato que a API da Caixa devolve (campos que o conversor usa).
PAYLOAD_CAIXA = {
    "numero": 2954,
    "dataApuracao": "20/12/2025",
    "listaDezenas": ["01", "09", "37", "39", "42", "44"],
    "dezenasSorteadasOrdemSorteio": ["42", "01", "39", "09", "44", "37"],
    "acumulado": True,
    "valorArrecadado": 123456789.5,
    "valorAcumuladoProximoConcurso": 1000.0,
    "valorEstimadoProximoConcurso": 850000000.0,
    "localSorteio": "ESPAÇO DA SORTE",
    "nomeMunicipioUFSorteio": "SÃO PAULO, SP",
    "listaRateioPremio": [
        {"faixa": 1, "descricaoFaixa": "6 acertos", "numeroDeGanhadores": 0, "valorPremio": 0.0},
        {"faixa": 2, "descricaoFaixa": "5 acertos", "numeroDeGanhadores": 40,
         "valorPremio": 52000.1},
        {"faixa": 3, "descricaoFaixa": "4 acertos", "numeroDeGanhadores": 3000,
         "valorPremio": 1100.0},
    ],
}


@pytest.fixture
def banco():
    b = BancoSorteios(":memory:")
    yield b
    b.fechar()


def _reg(numero, dezenas, fonte="planilha:x.xlsx!2025", data="20/12/2025"):
    return RegistroConcurso(numero=numero, data=data, dezenas=dezenas, fonte=fonte)


def test_schema_rejeita_dezena_fora_do_universo(banco):
    with pytest.raises(sqlite3.IntegrityError):
        with banco.con:
            banco.con.execute(
                "INSERT INTO concurso (numero, data_sorteio, d1, d2, d3, d4, d5, d6, fonte)"
                " VALUES (1, '2025-01-01', 1, 2, 3, 4, 5, 61, 't')"
            )


def test_registro_ordena_e_valida_dezenas():
    r = _reg(10, [44, 1, 9, 37, 42, 39])
    assert r.dezenas == [1, 9, 37, 39, 42, 44]
    assert r.data == "2025-12-20"
    with pytest.raises(ValueError):
        _reg(10, [1, 1, 2, 3, 4, 5])


def test_conversor_da_caixa():
    r = converter(PAYLOAD_CAIXA)
    assert r.numero == 2954 and r.fonte == "caixa-api"
    assert r.dezenas == [1, 9, 37, 39, 42, 44]
    assert r.ordem_sorteio == [42, 1, 39, 9, 44, 37]
    assert r.acumulado is True
    assert [p.ganhadores for p in r.rateio] == [0, 40, 3000]


def test_caixa_prevalece_e_divergencia_fica_registrada(banco):
    banco.gravar([_reg(2954, [1, 9, 37, 39, 42, 45])])  # planilha com erro de digitação
    res = banco.gravar([converter(PAYLOAD_CAIXA)])
    assert res.atualizados == [2954]
    assert res.divergencias == [(2954, "dezenas", "01 09 37 39 42 45", "01 09 37 39 42 44")]

    linha = banco.con.execute("SELECT d6, fonte FROM concurso WHERE numero = 2954").fetchone()
    assert tuple(linha) == (44, "caixa-api")
    assert banco.con.execute("SELECT COUNT(*) FROM rateio").fetchone()[0] == 3

    # Reimportar a planilha não desfaz a conferência.
    res = banco.gravar([_reg(2954, [1, 9, 37, 39, 42, 45])])
    assert res.mantidos == [2954]
    assert banco.con.execute("SELECT d6 FROM concurso WHERE numero = 2954").fetchone()[0] == 44


def test_regravar_caixa_nao_duplica_rateio(banco):
    banco.gravar([converter(PAYLOAD_CAIXA)])
    banco.gravar([converter(PAYLOAD_CAIXA)])
    assert banco.con.execute("SELECT COUNT(*) FROM rateio").fetchone()[0] == 3


def test_concursos_a_buscar():
    existentes = {2441, 2442, 2444, 2445}
    assert concursos_a_buscar(existentes, 2447) == [2443, 2446, 2447]
    assert concursos_a_buscar(existentes, 2447, desde=2446) == [2446, 2447]
    assert concursos_a_buscar(existentes, 2445, conferir=True,
                              sem_conferencia=[2441, 2442]) == [2441, 2442, 2443]


def test_consulta_e_somente_leitura(banco):
    banco.gravar([_reg(1, [1, 2, 3, 4, 5, 6])])
    with pytest.raises(sqlite3.OperationalError):
        banco.consultar("DELETE FROM concurso")
    assert banco.total() == 1
    colunas, linhas = banco.consultar("SELECT dezena, vezes FROM v_frequencia ORDER BY dezena")
    assert colunas == ["dezena", "vezes"] and linhas[0] == (1, 1)


def test_visoes_de_lacuna_e_frequencia(banco):
    banco.gravar([_reg(1, [1, 2, 3, 4, 5, 6]), _reg(4, [1, 7, 8, 9, 10, 11])])
    assert [tuple(r) for r in banco.con.execute("SELECT de, ate FROM v_lacuna")] == [(2, 3)]
    vezes, atraso = banco.con.execute(
        "SELECT vezes, atraso FROM v_frequencia WHERE dezena = 2").fetchone()
    assert (vezes, atraso) == (1, 3)


def test_importa_planilha_versionada_e_exporta_json(tmp_path):
    registros = registros_da_planilha(PLANILHA)
    with BancoSorteios(tmp_path / "m.db") as banco:
        res = banco.gravar(registros)
        assert len(res.inseridos) == 513
        assert banco.ultimo_concurso() == 2954
        destino = banco.exportar_historico_json(tmp_path / "historico.json")

    sorteios = carregar_historico(destino)
    assert len(sorteios) == 513
    assert sorteios[-1] == [1, 9, 37, 39, 42, 44]
