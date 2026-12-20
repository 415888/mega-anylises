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


# =============================================================================
# Etapa 2 — testes de aleatoriedade
# =============================================================================
from megasena.inferencia import bateria  # noqa: E402
# Importa o módulo, não as funções: nomes começando com "teste_" seriam
# coletados pelo pytest como se fossem testes.
from megasena.inferencia import testes as mt  # noqa: E402
from megasena.inferencia.testes import agrupar_celulas, distribuicao_soma, holm  # noqa: E402


def _matriz_aleatoria(n: int, rng) -> np.ndarray:
    return np.sort(rng.random((n, 60)).argsort(axis=1)[:, :6] + 1, axis=1)


def _amostra(matriz: np.ndarray) -> AmostraSorteios:
    return AmostraSorteios(np.arange(1, len(matriz) + 1), ("",) * len(matriz), matriz)


def test_distribuicao_exata_da_soma():
    somas, probs = distribuicao_soma()
    assert probs.sum() == pytest.approx(1.0)
    assert (somas * probs).sum() == pytest.approx(183.0)
    assert ((somas - 183) ** 2 * probs).sum() == pytest.approx(6 * 3599 / 12 * 54 / 59)
    assert probs[21] == pytest.approx(1 / comb(60, 6))  # só {1..6} soma 21


def test_holm_confere_com_exemplo_classico():
    assert holm([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.03, 0.06, 0.06, 0.02])


def test_agrupar_celulas_garante_minimo_esperado():
    rot, obs, esp = agrupar_celulas(
        ["0", "1", "2", "3", "4"], np.array([1, 9, 20, 8, 2]), np.array([1.0, 9, 20, 8, 2]))
    assert rot == ["0–1", "2", "3–4"]
    assert obs.tolist() == [10, 20, 10]
    assert (esp >= 5).all()


def test_frequencia_corrigida_tem_media_de_59_sob_h0():
    """Sem o fator 59/54 a média seria 54 e o teste quase nunca rejeitaria."""
    rng = np.random.default_rng(11)
    estat = [mt.teste_frequencia(_amostra(_matriz_aleatoria(200, rng))).estatistica
             for _ in range(300)]
    assert np.mean(estat) == pytest.approx(59, abs=1.5)


def test_bateria_bem_calibrada_em_sorteios_honestos():
    """Com H0 verdadeira, cada teste rejeita por volta de 5% das vezes."""
    rng = np.random.default_rng(3)
    reps = 200
    rejeicoes: dict[str, int] = {}
    for _ in range(reps):
        for r in bateria(_amostra(_matriz_aleatoria(300, rng))):
            rejeicoes[r.codigo] = rejeicoes.get(r.codigo, 0) + (r.p_valor < 0.05)
    assert len(rejeicoes) == 8
    for codigo, k in rejeicoes.items():
        assert 0 <= k / reps <= 0.12, codigo


def test_detecta_dezena_viciada():
    rng = np.random.default_rng(5)
    m = _matriz_aleatoria(600, rng)
    viciados = rng.random(600) < 0.15  # dezena 1 forçada em 15% dos concursos
    for i in np.flatnonzero(viciados & ~np.any(m == 1, axis=1)):
        m[i, 0] = 1
    m = np.sort(m, axis=1)
    m = m[[len(set(l)) == 6 for l in m]]
    assert mt.teste_frequencia(_amostra(m)).p_valor < 0.001


def test_detecta_dependencia_no_tempo():
    rng = np.random.default_rng(8)
    m = _matriz_aleatoria(400, rng)
    ordenada = m[np.argsort(m.sum(axis=1))]  # somas em ordem: poucas sequências
    assert mt.teste_sequencias(_amostra(ordenada)).p_valor < 1e-6

    repetida = m.copy()
    repetida[1::2] = repetida[0::2]  # cada concurso par repete o anterior
    assert mt.teste_repeticao(_amostra(repetida)).p_valor < 1e-6


def test_detecta_falta_de_dezenas_seguidas():
    rng = np.random.default_rng(9)
    m = _matriz_aleatoria(2000, rng)
    sem_seguidas = m[~np.any(np.diff(m, axis=1) == 1, axis=1)][:300]
    assert mt.teste_consecutivos(_amostra(sem_seguidas)).p_valor < 1e-6


def test_bateria_aplica_holm():
    rng = np.random.default_rng(1)
    resultados = bateria(_amostra(_matriz_aleatoria(300, rng)))
    for r in resultados:
        assert r.p_holm is not None and r.p_holm >= r.p_valor


def test_cli_inferencia_testes_json(banco_com_lacuna, capsys):
    assert main(["inferencia", "testes", "--banco", str(banco_com_lacuna), "--json"]) == 0
    saida = json.loads(capsys.readouterr().out)
    assert saida["amostra"]["total"] == 80
    assert {t["codigo"] for t in saida["testes"]} == {
        "frequencia", "pares", "primos", "soma", "atrasos",
        "repeticao", "sequencias", "consecutivos"}


def test_cli_inferencia_testes_recusa_amostra_pequena(banco_com_lacuna, capsys):
    assert main(["inferencia", "testes", "--banco", str(banco_com_lacuna),
                 "--de", "1", "--ate", "20"]) == 1
