"""As 3 molduras e os 12 quadrantes: geometria, contagem, acaso exato e visões SQL."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from megasena.core.geometry import MOLDURA, QUADRANTE_12, QUADRANTES_12
from megasena.inferencia import carregar_amostra
from megasena.inferencia.dados import AmostraSorteios
from megasena.inferencia.molduras import (
    LIMITES_ANOS,
    TAMANHOS,
    TAMANHOS_MOLDURA,
    chance_ocupados,
    chance_padroes,
    contagem_por_ano,
    contar_quadrantes,
    desvio,
    molduras_por_ano,
    resumo_molduras,
    somar_molduras,
)

BANCO = Path(__file__).resolve().parents[1] / "data" / "megasena.db"


def _sorteios(n: int, seed: int = 0) -> np.ndarray:
    return np.random.default_rng(seed).random((n, 60)).argsort(axis=1)[:, :6] + 1


@pytest.fixture(scope="module")
def amostra():
    return carregar_amostra(BANCO, ate=3099)


def test_geometria_das_molduras_e_quadrantes():
    assert Counter(MOLDURA.values()) == {0: 28, 1: 20, 2: 12}
    assert Counter(QUADRANTE_12.values()) == {q: {"E": 7, "I": 5, "M": 3}[q[0]] for q in QUADRANTES_12}
    por_quadrante = {q: [n for n in range(1, 61) if QUADRANTE_12[n] == q] for q in QUADRANTES_12}
    assert por_quadrante["E1"] == [1, 2, 3, 4, 5, 11, 21]
    assert por_quadrante["E4"] == [40, 50, 56, 57, 58, 59, 60]
    assert por_quadrante["I2"] == [16, 17, 18, 19, 29]
    assert por_quadrante["M3"] == [33, 34, 35]


def test_chances_exatas():
    assert len(chance_padroes()) == 28
    assert sum(chance_padroes().values()) == pytest.approx(1)
    assert sum(chance_ocupados().values()) == pytest.approx(1)
    ocupados = (contar_quadrantes(_sorteios(100_000)) > 0).sum(axis=1)
    for k, chance in chance_ocupados().items():
        assert np.mean(ocupados == k) == pytest.approx(chance, abs=0.006)


def test_historico_ate_o_concurso_3099(amostra):
    r = resumo_molduras(amostra.dezenas)
    assert r["concursos"] == 3099
    assert [m["saiu"] for m in r["molduras"]] == [8627, 6148, 3819]
    assert [q["saiu"] for q in r["quadrantes"]] == [
        2149, 2205, 2160, 2113, 1466, 1552, 1610, 1520, 942, 907, 986, 984]
    assert next(p["qtd"] for p in r["padroes"] if p["padrao"] == [3, 2, 1]) == 464
    assert {o["k"]: o["qtd"] for o in r["ocupados"]} == {1: 0, 2: 3, 3: 81, 4: 713, 5: 1520, 6: 782}
    assert r["teste_padroes"]["p_valor"] > 0.05


@pytest.mark.parametrize("n", [5, 43, 145])
def test_somas_batem_em_qualquer_recorte(n):
    r = resumo_molduras(_sorteios(n))
    for parte in ("molduras", "quadrantes"):
        assert sum(x["saiu"] for x in r[parte]) == 6 * n
        assert sum(x["esperado"] for x in r[parte]) == pytest.approx(6 * n)
    for m in r["molduras"]:
        assert sum(x["qtd"] for x in m["por_concurso"]) == n
        assert sum(x["k"] * x["qtd"] for x in m["por_concurso"]) == m["saiu"]
    for lista in (r["padroes"], r["ocupados"]):
        assert sum(x["qtd"] for x in lista) == n
        assert sum(x["esperado"] for x in lista) == pytest.approx(n)


def test_padroes_raros_nao_sao_comparaveis():
    def comparaveis(n):
        return sum(p["comparavel"] for p in resumo_molduras(_sorteios(n))["padroes"])

    assert [comparaveis(n) for n in (43, 110, 145)] == [1, 7, 10]
    assert resumo_molduras(_sorteios(5))["teste_padroes"]["p_valor"] is None
    assert resumo_molduras([]) is None


def test_limites_e_qui2_calibrados_no_acaso():
    """Em sorteios honestos, cada limite e o teste dos padrões erram perto de 5%."""
    vezes = 600
    resumos = [resumo_molduras(_sorteios(110, seed=s)) for s in range(vezes)]
    for parte in ("molduras", "quadrantes"):
        falsos = np.mean([any(x["fora"] for x in r[parte]) for r in resumos])
        assert 0.02 < falsos < 0.085
    assert 0.02 < np.mean([r["teste_padroes"]["p_valor"] < 0.05 for r in resumos]) < 0.085


def test_visoes_sql_batem_com_o_python(tmp_path, amostra):
    from megasena.db.store import BancoSorteios, RegistroConcurso

    recorte = [i for i, d in enumerate(amostra.datas) if d[:4] in ("1996", "2025")]
    with BancoSorteios(tmp_path / "t.db") as banco:
        banco.gravar([RegistroConcurso(numero=int(amostra.concursos[i]), data=amostra.datas[i],
                                       dezenas=[int(x) for x in amostra.dezenas[i]], fonte="teste")
                      for i in recorte])
        for ano in ("1996", "2025"):
            r = resumo_molduras(amostra.dezenas[[i for i in recorte if amostra.datas[i][:4] == ano]])
            for visao, coluna, parte in (("v_moldura_ano", "moldura", "molduras"),
                                         ("v_quadrante_ano", "quadrante", "quadrantes")):
                _, linhas = banco.consultar(
                    f"SELECT {coluna}, saiu, esperado, desvio FROM {visao} WHERE ano = '{ano}'")
                assert {l[0] for l in linhas} == {x["id"] for x in r[parte]}
                for nome, saiu, esperado, desvio in linhas:
                    x = next(x for x in r[parte] if x["id"] == nome)
                    assert saiu == x["saiu"]
                    assert esperado == pytest.approx(x["esperado"], abs=0.06)
                    assert desvio == pytest.approx(x["desvio"], abs=0.006)
            _, linhas = banco.consultar(
                f"SELECT padrao, COUNT(*) FROM v_moldura_concurso WHERE ano = '{ano}' GROUP BY 1")
            assert dict(linhas) == {"-".join(map(str, p["padrao"])): p["qtd"]
                                    for p in r["padroes"] if p["qtd"]}
            _, linhas = banco.consultar("SELECT quadrantes_ocupados, COUNT(*) FROM v_moldura_concurso"
                                        f" WHERE ano = '{ano}' GROUP BY 1")
            assert dict(linhas) == {o["k"]: o["qtd"] for o in r["ocupados"] if o["qtd"]}


def test_soma_dos_anos_bate_com_o_historico(amostra):
    r = molduras_por_ano(amostra)
    historico = resumo_molduras(amostra.dezenas)
    assert [a["ano"] for a in r["anos"]] == list(range(1996, 2027))
    assert sum(a["concursos"] for a in r["anos"]) == r["total"]["concursos"] == 3099
    for parte in ("molduras", "quadrantes"):
        somas = np.sum([a[parte]["saiu"] for a in r["anos"]], axis=0).tolist()
        assert somas == r["total"][parte]["saiu"] == [x["saiu"] for x in historico[parte]]
        assert r["total"][parte]["desvio"] == pytest.approx([x["desvio"] for x in historico[parte]])
    por_ano = {a["ano"]: a for a in r["anos"]}
    assert por_ano[2011]["molduras"]["saiu"][0] == 332
    assert [a["ano"] for a in r["anos"] if not a["completo"]] == [2026]


def test_ano_corrente_atualiza_e_fecha_em_dezembro(amostra):
    def com(data: str) -> AmostraSorteios:
        return AmostraSorteios(np.append(amostra.concursos, 3100), (*amostra.datas, data),
                               np.vstack([amostra.dezenas, [1, 2, 3, 4, 5, 6]]))

    antes = molduras_por_ano(amostra)["anos"][-1]
    natal = molduras_por_ano(com("2026-12-24"))["anos"][-1]
    assert natal["concursos"] == antes["concursos"] + 1 and not natal["completo"]
    assert natal["molduras"]["saiu"][0] == antes["molduras"]["saiu"][0] + 6
    assert molduras_por_ano(com("2026-12-31"))["anos"][-1]["completo"]
    virou = molduras_por_ano(com("2027-01-02"))["anos"]
    assert [a["completo"] for a in virou[-2:]] == [True, False]


def test_limites_da_grade_calibrados(amostra):
    """Na grade inteira, o puro acaso passa do limite em cerca de 5% das vezes."""
    _, concursos, _ = contagem_por_ano(amostra)
    vezes, dono = 400, np.repeat(np.arange(len(concursos)), concursos)
    passou = {"molduras": 0, "quadrantes": 0}
    for s in range(vezes):
        saiu = np.zeros((len(concursos), 12), dtype=int)
        np.add.at(saiu, dono, contar_quadrantes(_sorteios(len(dono), seed=s)))
        for parte, contagem, tamanhos in (("quadrantes", saiu, TAMANHOS),
                                          ("molduras", somar_molduras(saiu), TAMANHOS_MOLDURA)):
            z = desvio(contagem, concursos[:, None], tamanhos)
            passou[parte] += np.abs(z).max() > LIMITES_ANOS[parte]
    for falsos in passou.values():
        assert 0.02 < falsos / vezes < 0.09


def test_api_e_csv_por_ano(amostra):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from megasena.web.api import criar_app

    cliente = TestClient(criar_app(frequencia_do_banco=False))
    r = cliente.get("/api/molduras/anos").json()
    assert r["anos"][0]["ano"] == 1996
    csv = cliente.get("/api/molduras/anos.csv")
    assert "molduras_por_ano.csv" in csv.headers["content-disposition"]
    linhas = csv.content.decode("utf-8-sig").splitlines()
    assert len(linhas) == 1 + 15 * len(r["anos"])
    assert "2011;105;sim;moldura;externa;28;332;294,0;3,17" in linhas


# ---------------------------------------------------------------------------
# Site: src/megasena/web/static/molduras.js
# ---------------------------------------------------------------------------
JS = Path(__file__).resolve().parents[1] / "src/megasena/web/static/molduras.js"


def _rodar_js(expressao: str):
    if not shutil.which("node"):
        pytest.skip("node não instalado")
    codigo = f"{JS.read_text(encoding='utf-8')}\nconsole.log(JSON.stringify({expressao}));"
    saida = subprocess.run(["node", "-e", codigo], capture_output=True, text=True, check=True,
                           encoding="utf-8")
    return json.loads(saida.stdout)


def test_partes_do_site_iguais_as_do_motor():
    partes = _rodar_js("Array.from({ length: 60 }, (_, i) => parteDaDezena(i + 1))")
    assert [p["id"] for p in partes] == [QUADRANTE_12[n] for n in range(1, 61)]
    assert [p["nivel"] for p in partes] == [MOLDURA[n] for n in range(1, 61)]


def test_aneis_do_grafo_tem_as_60_dezenas_na_moldura_certa():
    aneis = _rodar_js("ANEIS.map(a => a.ordem)")
    for nivel, ordem in enumerate(aneis):
        assert sorted(ordem) == [n for n in range(1, 61) if MOLDURA[n] == nivel]
    fatias = _rodar_js("fatiasDosAneis().map(f => f.id)")
    assert sorted(fatias) == sorted(QUADRANTES_12)
    # dezenas vizinhas no anel são vizinhas na cartela: a moldura dá a volta sem pular
    for ordem in aneis:
        for a, b in zip(ordem, ordem[1:] + ordem[:1]):
            assert abs(a - b) in (1, 10)


def test_grafo_mostra_o_mesmo_que_pesquisar_concurso():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from megasena.web.api import criar_app

    cliente = TestClient(criar_app(frequencia_do_banco=False))
    r = cliente.get("/api/molduras/concursos?numero=1140").json()
    assert r["ano"] == 2009 and len(r["concursos"]) == 105
    for c in r["concursos"][::10] + r["concursos"][-1:]:
        pesquisa = cliente.get(f"/api/resultado?numero={c['numero']}").json()
        assert c["dezenas"] == sorted(pesquisa["dezenas"]) and c["data"] == pesquisa["data"]
    ultimo = cliente.get("/api/molduras/concursos").json()["concursos"][-1]
    assert ultimo["numero"] == cliente.get("/api/resultado").json()["numero"]
    assert cliente.get("/api/molduras/concursos?numero=99999").status_code == 404
    assert cliente.get("/api/molduras/concursos?ano=1990").status_code == 404
