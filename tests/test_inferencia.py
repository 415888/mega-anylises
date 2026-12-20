"""Etapa 1 do roadmap de inferência: dados e hipóteses."""

from __future__ import annotations

import json
import shutil
from math import comb

import numpy as np
import pytest

from megasena.cli import main
from megasena.db import BancoSorteios, RegistroConcurso
from megasena.inferencia import (
    HIPOTESES,
    AmostraSorteios,
    carregar_amostra,
    checar_dados,
    valores_esperados,
)
from megasena.inferencia.dados import MINIMO_CONCURSOS
from megasena.inferencia.hipoteses import hipergeometrica


def _sorteios_aleatorios(n: int, seed: int = 1) -> list[list[int]]:
    rng = np.random.default_rng(seed)
    return [sorted(rng.choice(np.arange(1, 61), 6, replace=False).tolist()) for _ in range(n)]


@pytest.fixture
def banco_com_lacuna(tmp_path):
    """Banco com 80 concursos, faltando o 40 e o 41."""
    caminho = tmp_path / "megasena.db"
    registros = [
        RegistroConcurso(numero=i, data=f"2024-{1 + i // 28:02d}-{1 + i % 28:02d}",
                         dezenas=list(s), fonte="teste")
        for i, s in enumerate(_sorteios_aleatorios(82), start=1)
        if i not in (40, 41)
    ]
    with BancoSorteios(caminho) as banco:
        banco.gravar(registros)
    return caminho


# -- dados -------------------------------------------------------------------
def test_carrega_do_banco_e_acha_a_lacuna(banco_com_lacuna):
    amostra = carregar_amostra(banco_com_lacuna)
    rel = checar_dados(amostra)
    assert len(amostra) == rel.total == 80
    assert amostra.dezenas.shape == (80, 6)
    assert rel.lacunas == [(40, 41)]
    assert rel.concursos_faltando == 2
    assert rel.invalidos == []
    assert rel.pronto  # lacuna gera aviso, mas não impede os testes
    assert any("faltando" in a for a in rel.avisos)


def test_filtra_intervalo_de_concursos(banco_com_lacuna):
    amostra = carregar_amostra(banco_com_lacuna, de=10, ate=19)
    assert amostra.concursos.tolist() == list(range(10, 20))


def test_abre_o_banco_sem_alterar_o_arquivo(banco_com_lacuna, tmp_path):
    copia = tmp_path / "copia.db"
    shutil.copy(banco_com_lacuna, copia)
    antes = copia.read_bytes()
    carregar_amostra(copia)
    assert copia.read_bytes() == antes


def test_banco_inexistente_explica_o_que_fazer(tmp_path):
    with pytest.raises(FileNotFoundError, match="db atualizar"):
        carregar_amostra(tmp_path / "nao_existe.db")


def test_detecta_invalidos_datas_e_resultados_iguais():
    amostra = AmostraSorteios(
        concursos=np.array([1, 2, 3, 4]),
        datas=("2024-01-03", "2024-01-02", "2024-01-05", "2024-01-06"),
        dezenas=np.array([
            [1, 2, 3, 4, 5, 6],
            [1, 2, 3, 4, 5, 61],   # fora de 1..60
            [1, 1, 3, 4, 5, 6],    # dezena repetida
            [1, 2, 3, 4, 5, 6],    # igual ao concurso 1
        ]),
    )
    rel = checar_dados(amostra)
    assert rel.invalidos == [2, 3]
    assert rel.datas_fora_de_ordem == [2]
    assert rel.resultados_repetidos == [[1, 4]]
    assert not rel.pronto


def test_amostra_pequena_nao_esta_pronta():
    rel = checar_dados(AmostraSorteios.de_listas(_sorteios_aleatorios(MINIMO_CONCURSOS - 1)))
    assert not rel.pronto
    assert MINIMO_CONCURSOS == 50
    assert checar_dados(AmostraSorteios.de_listas(_sorteios_aleatorios(50))).pronto


def test_amostra_vazia():
    rel = checar_dados(AmostraSorteios.de_listas([]))
    assert rel.total == 0 and not rel.pronto


# -- hipóteses ---------------------------------------------------------------
def test_hipergeometrica_soma_um_e_bate_com_a_contagem():
    pares = hipergeometrica(30)
    assert sum(pares) == pytest.approx(1.0)
    assert pares[3] == pytest.approx(comb(30, 3) ** 2 / comb(60, 6))


def test_valores_esperados_conferem_com_simulacao():
    esp = valores_esperados(1000)
    assert esp["frequencia_por_dezena"] == pytest.approx(100.0)
    assert esp["soma_media"] == 183
    assert esp["acertos_por_jogo"] == pytest.approx(0.6)

    rng = np.random.default_rng(7)
    sorteios = np.array([rng.choice(np.arange(1, 61), 6, replace=False) for _ in range(40_000)])
    somas = sorteios.sum(axis=1)
    assert somas.mean() == pytest.approx(esp["soma_media"], abs=1.0)
    assert somas.std() == pytest.approx(esp["soma_desvio"], rel=0.02)
    ordenados = np.sort(sorteios, axis=1)
    consecutivos = np.any(np.diff(ordenados, axis=1) == 1, axis=1).mean()
    assert consecutivos == pytest.approx(esp["prob_consecutivos"], abs=0.01)


def test_registro_de_hipoteses_cobre_as_etapas():
    codigos = {h.codigo for h in HIPOTESES}
    assert {"frequencia", "pares", "soma", "estrategia", "qmaternion"} <= codigos
    assert len(codigos) == len(HIPOTESES)
    assert all(h.h0 and h.h1 for h in HIPOTESES)


# -- CLI ---------------------------------------------------------------------
def test_cli_inferencia_dados_json(banco_com_lacuna, capsys):
    assert main(["inferencia", "dados", "--banco", str(banco_com_lacuna), "--json"]) == 0
    saida = json.loads(capsys.readouterr().out)
    assert saida["total"] == 80 and saida["lacunas"] == [[40, 41]]


def test_cli_inferencia_hipoteses(capsys):
    assert main(["inferencia", "hipoteses", "-n", "1000"]) == 0
    saida = capsys.readouterr().out
    assert "H0" in saida and "100.0" in saida
