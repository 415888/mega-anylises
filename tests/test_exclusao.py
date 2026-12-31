"""Excluir dezenas: o sorteio passa longe delas, segue as regras e explica o impossível."""

import json
import random
import shutil
import subprocess
from collections import Counter
from itertools import combinations
from math import comb
from pathlib import Path

import pytest

from megasena.core import sugestao as sg
from megasena.core.constants import PRIMOS, UNIVERSO
from megasena.core.geometry import QUADRANTE_12
from megasena.core.rules import validar


@pytest.mark.parametrize("excluir", [[13], list(range(1, 31)), sorted(PRIMOS)])
@pytest.mark.parametrize("bonus", [False, True])
def test_gerar_sem_as_excluidas_passa_nas_regras(engine_temporario, excluir, bonus):
    rng = random.Random(1)
    for _ in range(20):
        jogo = engine_temporario.gerar(regra_bonus=bonus, rng=rng, excluir=excluir)
        assert not set(jogo) & set(excluir)
        assert engine_temporario.validar(jogo, regra_bonus=bonus).ok


def test_poucas_dezenas_saem_por_igual_entre_os_jogos_validos(engine_temporario):
    sobram = [4, 17, 21, 28, 36, 43, 50, 55]
    excluir = [n for n in UNIVERSO if n not in sobram]
    rs = engine_temporario.regras(perfil_comum=True)
    validos = {c for c in combinations(sobram, 6) if validar(c, rs).ok}
    rng = random.Random(2)
    vezes = Counter(tuple(engine_temporario.gerar(rng=rng, excluir=excluir)) for _ in range(100 * len(validos)))
    assert set(vezes) == validos and len(validos) > 1
    assert sum((v - 100) ** 2 / 100 for v in vezes.values()) < len(validos) + 5 * (2 * len(validos)) ** 0.5


def test_impossiveis_explicam_o_motivo(engine_temporario):
    e = engine_temporario
    with pytest.raises(ValueError, match="nenhum jogo"):
        e.gerar(excluir=range(7, 61))          # sobra só 1 a 6, que a regra da linha reprova
    with pytest.raises(ValueError, match="menos de 6"):
        e.gerar(excluir=range(6, 61))
    with pytest.raises(ValueError, match="inédita"):
        e.gerar(regra_bonus=True, excluir=sorted(e.ruleset.virada))
    with pytest.raises(ValueError, match="não dá para ocupar 6"):
        e.sugerir_quadrantes(6, excluir=[n for n in UNIVERSO if QUADRANTE_12[n][0] != "E"])
    with pytest.raises(ValueError, match="não deixam ocupar"):
        e.completar_quadrantes(["E1", "I2", "M3"], excluir=sg.DEZENAS_DO_QUADRANTE["M3"])
    with pytest.raises(ValueError, match="marcada e excluída"):
        e.completar_quadrantes(["E1", "I2", "M3"], [1], excluir=[1])


def test_quadrantes_sem_as_excluidas(engine_temporario):
    rng, excluir = random.Random(3), [n for n in UNIVERSO if n % 3 == 0]
    for _ in range(20):
        q = engine_temporario.sugerir_quadrantes(5, [4], rng, excluir=excluir)
        jogo = engine_temporario.completar_quadrantes(q, [4], rng, excluir=excluir)
        assert 4 in jogo and not set(jogo) & set(excluir) and {QUADRANTE_12[n] for n in jogo} == set(q)


def test_rotas(tmp_path):
    from fastapi.testclient import TestClient

    from megasena.engine import MegaSenaEngine
    from megasena.web.api import criar_app

    c = TestClient(criar_app(MegaSenaEngine(caminho_dados=tmp_path / "j.json", backend="python")))
    excluir = list(range(1, 21))
    assert min(c.post("/api/gerar", json={"excluir": excluir}).json()["dezenas"]) > 20
    r = c.post("/api/quadrantes/sugerir", json={"quantos": 4, "excluir": excluir})
    ids = [q["id"] for q in r.json()["quadrantes"]]
    r = c.post("/api/quadrantes/completar", json={"quadrantes": ids, "excluir": excluir})
    assert min(r.json()["dezenas"]) > 20
    for ruim in ([0], [61], [5, 5], list(range(1, 56))):
        assert c.post("/api/gerar", json={"excluir": ruim}).status_code == 422
    r = c.post("/api/gerar", json={"excluir": list(range(7, 61))})
    assert r.status_code == 422 and "nenhum jogo" in r.json()["detail"]


def test_chance_e_sorteio_da_tela(tmp_path):
    if not shutil.which("node"):
        pytest.skip("node não instalado")
    modulo = tmp_path / "exclusao.mjs"
    shutil.copy(Path(__file__).parents[1] / "src/megasena/web/pwa/exclusao.js", modulo)
    codigo = (f"import {{ chanceDeSair, sortearSem }} from {json.dumps(modulo.as_uri())};"
              "const f = Array.from({ length: 50 }, (_, i) => i + 1);"
              "console.log(JSON.stringify([[0, 1, 10, 54].map(chanceDeSair), sortearSem(f, 15), sortearSem([], 15)]))")
    saida = subprocess.run(["node", "--input-type=module", "-e", codigo], capture_output=True, text=True, check=True)
    chances, poucas, quinze = json.loads(saida.stdout)
    assert chances == pytest.approx([1 - comb(60 - k, 6) / comb(60, 6) for k in (0, 1, 10, 54)])
    assert poucas == list(range(51, 61)) and len(set(quinze)) == 15
