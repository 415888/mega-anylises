"""Sugestões de quadrantes: contagem exata, sorteio proporcional, regras e rotas."""

import random
from collections import Counter

import pytest

from megasena.core import sugestao as sg
from megasena.core.constants import TOTAL_COMBINACOES
from megasena.core.geometry import QUADRANTE_12, quadrantes12_vazios


def test_contagens_somam_todos_os_jogos_que_a_regra_14_aceita():
    totais = {n: sum(sg.conjuntos(n).values()) for n in range(3, 7)}
    # números achados listando as 50.063.860 combinações uma a uma (C++)
    assert totais == {3: 1_519_184, 4: 11_747_868, 5: 24_354_768, 6: 12_404_444}
    assert TOTAL_COMBINACOES - sum(totais.values()) == 37_596   # 10 ou 11 vazios


def test_contagem_com_dezenas_marcadas_bate_com_a_lista():
    from itertools import combinations

    marcadas, quadrantes = [4, 17, 21], ("E1", "I2", "M3", "M4")
    pool = [n for q in quadrantes for n in sg.DEZENAS_DO_QUADRANTE[q] if n not in marcadas]
    lista = sum({QUADRANTE_12[n] for n in (*c, *marcadas)} == set(quadrantes) for c in combinations(pool, 3))
    assert sg.contar_jogos(quadrantes, marcadas) == lista > 0


def test_completar_e_uniforme_entre_os_jogos():
    rng = random.Random(1)
    marcadas, quadrantes = [1, 23, 33], ("E1", "M1", "M3")
    total = sg.contar_jogos(quadrantes, marcadas)
    n = 40 * total
    vezes = Counter(tuple(sg.completar(quadrantes, marcadas, rng)) for _ in range(n))
    assert len(vezes) == total
    qui2 = sum((v - 40) ** 2 / 40 for v in vezes.values())
    assert qui2 < total + 5 * (2 * total) ** 0.5


@pytest.mark.parametrize(
    "quantos, marcadas, trecho",
    [
        (2, [], "de 3 a 6"),
        (3, [1, 6, 12, 16], "já ocupam 4"),
        (6, [1, 2, 3], "faltam só 3"),
        (5, [1, 6, 12, 16, 23, 26], "já tem 6"),
    ],
)
def test_pedidos_impossiveis_explicam_o_motivo(quantos, marcadas, trecho):
    with pytest.raises(ValueError, match=trecho):
        sg.conjuntos(quantos, marcadas)


@pytest.mark.parametrize("quantos", [3, 4, 5, 6])
@pytest.mark.parametrize("marcadas", [[], [4], [4, 17]])
def test_sugestao_completada_passa_nas_regras(engine_temporario, quantos, marcadas):
    rng = random.Random(quantos)
    for _ in range(25):
        q = engine_temporario.sugerir_quadrantes(quantos, marcadas, rng)
        assert len(q) == quantos and {QUADRANTE_12[n] for n in marcadas} <= set(q)
        jogo = engine_temporario.completar_quadrantes(q, marcadas, rng)
        assert set(marcadas) <= set(jogo) and {QUADRANTE_12[n] for n in jogo} == set(q)
        assert quadrantes12_vazios(jogo) == 12 - quantos
        assert engine_temporario.validar(jogo).ok


def test_sorteio_segue_a_proporcao_dos_jogos_validos(engine_temporario):
    """Sem favorecer: as molduras saem na proporção dos jogos válidos com 5 quadrantes."""
    from megasena.core.rules import validar

    rng, rs = random.Random(5), engine_temporario.regras(perfil_comum=True)
    esperado, n = Counter(), 0
    while n < 6000:
        jogo = rng.sample(range(1, 61), 6)
        if quadrantes12_vazios(jogo) == 7 and validar(jogo, rs).ok:
            esperado.update({QUADRANTE_12[x] for x in jogo})
            n += 1
    obtido = Counter()
    for _ in range(6000):
        obtido.update(engine_temporario.sugerir_quadrantes(5, (), rng))
    for q in sg.QUADRANTES_12:
        assert obtido[q] / 6000 == pytest.approx(esperado[q] / 6000, abs=0.045)


def test_marcadas_fora_do_perfil_ainda_recebem_sugestao(engine_temporario):
    marcadas = [2, 17, 23, 41]   # 4 primos: fora do perfil comum, dentro das regras
    q = engine_temporario.sugerir_quadrantes(5, marcadas, random.Random(3))
    assert engine_temporario.validar(engine_temporario.completar_quadrantes(q, marcadas)).ok


def test_rotas(engine_temporario):
    pytest.importorskip("fastapi", reason="fastapi não instalado")
    from fastapi.testclient import TestClient

    from megasena.web.api import criar_app

    c = TestClient(criar_app(engine_temporario, frequencia_do_banco=False))
    r = c.post("/api/quadrantes/sugerir", json={"quantos": 5, "dezenas": [4], "regra_bonus": True}).json()
    ids = [q["id"] for q in r["quadrantes"]]
    assert len(ids) == 5 and "E1" in ids
    assert next(q for q in r["quadrantes"] if q["id"] == "E1")["dezenas"] == [1, 2, 3, 4, 5, 11, 21]
    jogo = c.post("/api/quadrantes/completar", json={"quadrantes": ids, "dezenas": [4], "regra_bonus": True}).json()["dezenas"]
    assert c.post("/api/validate", json={"dezenas": jogo, "regra_bonus": True}).json()["ok"]

    assert c.post("/api/quadrantes/sugerir", json={"quantos": 7}).status_code == 422
    r = c.post("/api/quadrantes/sugerir", json={"quantos": 3, "dezenas": [1, 6, 12, 16]})
    assert r.status_code == 422 and "já ocupam 4" in r.json()["detail"]
    fora = {"quadrantes": ["E1", "E2", "E3"], "dezenas": [23]}
    assert c.post("/api/quadrantes/completar", json=fora).status_code == 422
    assert c.post("/api/quadrantes/completar", json={"quadrantes": ["E1", "X9", "E3"]}).status_code == 422


def test_guia_da_tela_e_miniaturas(tmp_path):
    """A frase do guia, e as miniaturas com o mesmo mapa de quadrantes do motor."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    if not shutil.which("node"):
        pytest.skip("node não instalado")
    fonte = Path(__file__).parents[1] / "src/megasena/web/pwa/sugestao.js"
    modulo = tmp_path / "sugestao.mjs"
    modulo.write_text(fonte.read_text(encoding="utf-8") + "\nexport { quadrante, EXEMPLOS };\n", encoding="utf-8")
    acesos = [{"id": q, "dezenas": sg.DEZENAS_DO_QUADRANTE[q]} for q in ("E1", "I2", "M3")]
    casos = [[], [1, 2, 3, 4, 5], [1, 2, 3, 4, 17], [60], [1, 2, 3, 4, 17, 33], [1, 2, 3, 4, 5, 17]]
    codigo = (f"import {{ situacao, quadrante, EXEMPLOS }} from {json.dumps(modulo.as_uri())};"
              f"const a = {json.dumps(acesos)};"
              f"console.log(JSON.stringify([{json.dumps(casos)}.map((s) => situacao(a, s)),"
              "Array.from({ length: 60 }, (_, i) => quadrante(i + 1)), EXEMPLOS]))")
    saida = subprocess.run(["node", "--input-type=module", "-e", codigo], capture_output=True, text=True,
                           check=True, encoding="utf-8")
    situacoes, mapa, exemplos = json.loads(saida.stdout)
    assert mapa == [QUADRANTE_12[n] for n in range(1, 61)]
    assert all(len(set(e.split())) == int(n) for n, lista in exemplos.items() for e in lista)
    assert [s["completa"] for s in situacoes] == [True, False, True, False, False, False]
    trechos = ["Faltam 6 dezenas. 3 quadrantes", "só falta 1", "Falta 1 dezena. 1 quadrante",
               "1 dezena está fora", "Pronto: 3 quadrantes com dezenas e 9 vazios", "já tem 6"]
    assert all(t in s["texto"] for t, s in zip(trechos, situacoes)), [s["texto"] for s in situacoes]
