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


# ---------------------------------------------------------------------------
# Leitura de Excel em layouts diferentes
# ---------------------------------------------------------------------------
openpyxl = pytest.importorskip("openpyxl")


def test_le_o_arquivo_oficial_da_caixa(tmp_path):
    """Layout do download da Caixa: Bola1..Bola6 e colunas de premiação depois."""
    from megasena.core.importers import importar_planilha

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "MEGA SENA"
    ws.append(["Concurso", "Data do Sorteio", "Bola1", "Bola2", "Bola3", "Bola4", "Bola5",
               "Bola6", "Ganhadores 6 acertos", "Cidade / UF", "Rateio 6 acertos"])
    ws.append([2955, "31/12/2025", 9, 13, 21, 32, 33, 59, 6, "", "R$171.000.000,00"])
    ws.append([2956, "03/01/2026", 1, 2, 3, 4, 5, 6, 0, "", "R$0,00"])
    wb.save(tmp_path / "Mega-Sena.xlsx")

    r = importar_planilha(tmp_path / "Mega-Sena.xlsx")
    assert [s.concurso for s in r.sorteios] == [2955, 2956]
    assert r.sorteios[0].dezenas == [9, 13, 21, 32, 33, 59]
    assert r.sorteios[1].data == "03/01/2026"


def test_ignora_celula_concurso_de_quadro_de_resumo(tmp_path):
    """Uma aba de análise com outra célula 'Concurso' acima da tabela real."""
    from megasena.core.importers import importar_planilha

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.cell(1, 12, "Concurso")      # quadro de resumo, sem sorteios embaixo
    ws.cell(2, 12, 14)
    ws.cell(4, 1, "Concurso")
    ws.cell(4, 2, "Data")
    ws.append([3000, "10/06/2026", 10, 20, 30, 40, 50, 60])
    wb.save(tmp_path / "p.xlsx")

    r = importar_planilha(tmp_path / "p.xlsx")
    assert r.total == 1 and r.sorteios[0].concurso == 3000


def test_data_como_numero_serial_do_excel_e_linha_sem_data(tmp_path):
    from megasena.core.importers import importar_planilha

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Concurso", "Data", "D1", "D2", "D3", "D4", "D5", "D6"])
    ws.append([2956, 46025, 1, 2, 3, 4, 5, 6])          # 03/01/2026 sem formatação
    ws.append([2957, None, 1, 2, 3, 4, 5, 7])           # sem data: descartada
    wb.save(tmp_path / "p.xlsx")

    r = importar_planilha(tmp_path / "p.xlsx")
    assert [(s.concurso, s.data) for s in r.sorteios] == [(2956, "03/01/2026")]
    assert r.linhas_descartadas == 1


def test_le_csv_exportado_do_excel(tmp_path):
    from megasena.core.importers import importar_planilha

    caminho = tmp_path / "mega 2026.csv"
    caminho.write_bytes(
        "Concurso;Data do Sorteio;Bola1;Bola2;Bola3;Bola4;Bola5;Bola6\n"
        "2956;03/01/2026;01;02;03;04;05;06\n"
        "2957;2026-01-06;07;08;09;10;11;12\n".encode("cp1252")
    )
    r = importar_planilha(caminho)
    assert [s.concurso for s in r.sorteios] == [2956, 2957]
    assert r.sorteios[1].data == "06/01/2026"


def test_xls_antigo_da_mensagem_clara(tmp_path):
    from megasena.core.importers import importar_planilha

    (tmp_path / "velha.xls").write_bytes(b"\xd0\xcf\x11\xe0")
    with pytest.raises(ValueError, match="Salvar como"):
        importar_planilha(tmp_path / "velha.xls")


def test_listar_planilhas_ignora_temporarios(tmp_path):
    from megasena.core.importers import listar_planilhas

    for nome in ("a.xlsx", "b.csv", "~$a.xlsx", "notas.txt"):
        (tmp_path / nome).write_text("x")
    assert [p.name for p in listar_planilhas(tmp_path)] == ["a.xlsx", "b.csv"]


def test_cli_db_importa_varias_planilhas(tmp_path, monkeypatch):
    from megasena import cli, config

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Concurso", "Data do Sorteio", "Bola1", "Bola2", "Bola3", "Bola4", "Bola5",
               "Bola6"])
    ws.append([2956, "03/01/2026", 1, 2, 3, 4, 5, 6])
    wb.save(tmp_path / "2026.xlsx")

    monkeypatch.setattr(config, "ARQUIVO_HISTORICO", tmp_path / "hist.json")
    banco = tmp_path / "m.db"
    assert cli.main(["db", "--banco", str(banco), "importar", str(PLANILHA),
                     str(tmp_path / "2026.xlsx")]) == 0
    with BancoSorteios(banco) as b:
        assert b.total() == 514 and b.ultimo_concurso() == 2956
    assert len(carregar_historico(tmp_path / "hist.json")) == 514


PLANILHA_PRINCIPAL = RAIZ / "data" / "planilhas" / "SQL-MEGASENA.xlsx"


def test_le_blocos_por_ano_lado_a_lado(tmp_path):
    """Layout da SQL-MEGASENA.xlsx: um bloco Concurso|Data|6 dezenas por ano, na mesma linha."""
    from megasena.core.importers import importar_planilha

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.cell(2, 2, "BANCO DE DADOS MEGASENA")
    for i, (concurso, data, dezenas) in enumerate([
        (2441, "05/01/2022", [9, 41, 42, 46, 47, 54]),
        (2551, "04/01/2023", [6, 9, 19, 35, 49, 56]),
        (2955, "01/01/2026", [17, 9, 6, 42, 47, 18]),   # fora de ordem, como em 2026
    ]):
        col = 2 + 9 * i
        ws.cell(6, col, "Concurso")
        ws.cell(6, col + 1, "Datas do Sorteio")
        for k in range(6):
            ws.cell(6, col + 2 + k, "JAN")
            ws.cell(7, col + 2 + k, dezenas[k])
        ws.cell(7, col, concurso)
        ws.cell(7, col + 1, data)
    wb.save(tmp_path / "p.xlsx")

    r = importar_planilha(tmp_path / "p.xlsx")
    assert [s.concurso for s in r.sorteios] == [2441, 2551, 2955]
    assert r.sorteios[2].dezenas == [6, 9, 17, 18, 42, 47]


@pytest.mark.skipif(not PLANILHA_PRINCIPAL.exists(), reason="planilha principal ausente")
def test_planilha_principal_completa_e_igual_a_caixa():
    from megasena.core.importers import importar_planilha

    r = importar_planilha(PLANILHA_PRINCIPAL)
    numeros = [s.concurso for s in r.sorteios]
    assert (numeros[0], numeros[-1], len(numeros)) == (2441, 3099, 658)
    assert set(range(2441, 3100)) - set(numeros) == {2670}   # Virada 2023 não está nela

    with BancoSorteios(RAIZ / "data" / "megasena.db") as b:
        oficiais = {row["numero"]: row for row in b.sorteios()}
    for s in r.sorteios:
        o = oficiais[s.concurso]
        assert s.dezenas == [o[f"d{i}"] for i in range(1, 7)], s.concurso


def test_planilha_principal_e_importada_por_ultimo():
    from megasena.core.importers import ordenar_planilhas

    ps = [Path("SQL-MEGASENA.xlsx"), Path("MEGA SENA 2022.xlsx"), Path("z.csv")]
    assert [p.name for p in ordenar_planilhas(ps, "SQL-MEGASENA.xlsx")] == [
        "MEGA SENA 2022.xlsx", "z.csv", "SQL-MEGASENA.xlsx"]


def test_visao_premiacao_estima_apostas_e_ganhadores(banco):
    r = RegistroConcurso(numero=3099, data="15/12/2026", dezenas=[28, 30, 33, 43, 51, 57],
                         fonte="caixa-api", valor_arrecadado=35925480.0)
    banco.gravar([r])
    banco.con.execute("INSERT INTO rateio VALUES (3099, 1, '6 acertos', 1, 15317036.35)")
    _, linhas = banco.consultar(
        "SELECT preco_aposta, apostas_equivalentes, ganhadores_sena, ganhadores_esperados,"
        " chance_algum_ganhador FROM v_premiacao")
    preco, apostas, ganhadores, esperado, chance = linhas[0]
    assert preco == 6.0 and apostas == 5987580 and ganhadores == 1
    assert esperado == pytest.approx(5987580 / 50063860, abs=1e-4)
    assert chance == pytest.approx(1 - (1 - 1 / 50063860) ** 5987580, abs=1e-4)


def test_visoes_de_padroes_impar_par_primo(banco):
    from megasena.core.rules import contar_grupos

    jogos = {
        3097: ("10/12/2026", [4, 15, 26, 33, 37, 54]),   # (2,3,1)
        3098: ("13/12/2026", [1, 2, 3, 4, 5, 6]),        # (1,2,3)
        3099: ("15/12/2026", [28, 30, 33, 43, 51, 57]),
        2954: ("20/12/2025", [2, 3, 5, 7, 11, 13]),      # (0,0,6)
    }
    banco.gravar([RegistroConcurso(numero=n, data=d, dezenas=z, fonte="caixa-api")
                  for n, (d, z) in jogos.items()])

    _, linhas = banco.consultar(
        "SELECT concurso, impares_sem_primo, pares_sem_primo, primos FROM v_padrao_concurso")
    for concurso, i, p, r in linhas:
        assert (i, p, r) == contar_grupos(jogos[concurso][1])

    _, linhas = banco.consultar("SELECT ano, COUNT(*), SUM(sorteios) FROM v_padrao_ano GROUP BY ano")
    assert sorted(linhas) == [("2025", 28, 1), ("2026", 28, 3)]

    _, linhas = banco.consultar(
        "SELECT COUNT(*), SUM(sorteios), ROUND(SUM(pct_acaso), 4) FROM v_padrao_historico")
    assert linhas[0] == (28, 4, 1.0)
