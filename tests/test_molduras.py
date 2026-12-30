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
from megasena.inferencia.molduras import (
    chance_ocupados,
    chance_padroes,
    contar_quadrantes,
    resumo_molduras,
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
