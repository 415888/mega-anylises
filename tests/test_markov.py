"""Etapa 8 do roadmap: fórmula média de Markov (inferencia/markov.py)."""

from __future__ import annotations

import numpy as np
import pytest

from megasena.inferencia import AmostraSorteios
from megasena.inferencia import markov as mk
from megasena.inferencia.montecarlo import simular_amostra, simular_matriz


def _cadeia_com_memoria(n: int, seed: int = 0) -> np.ndarray:
    """Cada concurso repete 3 dezenas do anterior: dependência de verdade."""
    rng = np.random.default_rng(seed)
    atual = rng.choice(60, 6, replace=False) + 1
    linhas = []
    for _ in range(n):
        ficam = rng.choice(atual, 3, replace=False)
        novas = rng.choice(np.setdiff1d(np.arange(1, 61), ficam), 3, replace=False)
        atual = np.sort(np.concatenate([ficam, novas]))
        linhas.append(atual)
    return np.array(linhas)


def test_memoria_recupera_o_phi_de_um_ar1():
    rng = np.random.default_rng(1)
    x = np.zeros((20_000, 6))
    for t in range(1, len(x)):
        x[t] = 0.4 * x[t - 1] + rng.standard_normal(6)
    assert mk.memoria(x) == pytest.approx(np.full(6, 0.4), abs=0.03)


def test_passo_a_passo_usa_so_o_passado_e_bate_com_o_ajuste_direto():
    x = simular_matriz(300, np.random.default_rng(2))
    est = mk.estimativas_passo_a_passo(x, 50)
    for t in (50, 123, 299):
        direto = mk.estimar(x[t - 1], x[:t].mean(axis=0), mk.memoria(x[:t]))
        assert est[t - 50] == pytest.approx(direto)
    # mudar o futuro não muda as estimativas anteriores
    y = x.copy()
    y[200:] = simular_matriz(100, np.random.default_rng(9))
    assert np.array_equal(mk.estimativas_passo_a_passo(y, 50)[:151], est[:151])
    assert np.array_equal(mk.jogos_da_matriz(y, 50)[:151], mk.jogos_da_matriz(x, 50)[:151])


def test_transicoes_conta_os_pares_de_concursos_seguidos():
    t = mk.transicoes(np.array([[1, 2, 3, 4, 5, 6], [6, 7, 8, 9, 10, 11], [1, 7, 20, 30, 40, 50]]))
    assert t.sum() == 2 * 36
    assert t[0, 6] == 1 and t[5, 6] == 2  # 01→07 uma vez; 06→07 duas
    assert t[6, 5] == 0


@pytest.mark.parametrize("estimativa,jogo", [
    (mk.MEDIA_TEORICA, [9, 17, 26, 35, 44, 52]),
    ([-3, 0, 0.2, 59.9, 61, 70], [1, 2, 3, 58, 59, 60]),
    ([10, 10, 10, 10, 10, 10], [10, 11, 12, 13, 14, 15]),
])
def test_para_jogo_da_sempre_seis_dezenas_validas(estimativa, jogo):
    assert mk.para_jogo(np.array(estimativa, dtype=float)).tolist() == jogo


def test_distribuicao_das_posicoes_e_exata():
    p = mk.distribuicao_posicoes()
    assert p.sum(axis=1) == pytest.approx(np.ones(6))
    assert p @ np.arange(1, 61) == pytest.approx(mk.MEDIA_TEORICA)


def test_distancia_do_acaso_bate_com_simulacao():
    rng = np.random.default_rng(3)
    reais, jogos = simular_matriz(40_000, rng), simular_matriz(40_000, rng)
    dist, perto = mk.distancia_do_acaso(reais)
    dif = np.abs(reais - jogos)
    assert dist == pytest.approx(dif.mean(), abs=0.06)
    assert perto == pytest.approx((dif <= mk.PERTO).sum(axis=1).mean(), abs=0.03)


def test_acusa_memoria_quando_ela_existe_e_a_matriz_passa_a_acertar_mais():
    dez = _cadeia_com_memoria(1500)
    r = mk.resumo_markov(AmostraSorteios.de_listas(dez.tolist()), b=99)
    assert r["dependencia"]["memoria"]["p_holm"] < 0.05
    assert r["dependencia"]["matriz"]["p_holm"] < 0.05
    assert r["validacao"]["ganho_memoria"]["ic95"][1] < 0
    modelos = {m["codigo"]: m for m in r["validacao"]["modelos"]}
    assert modelos["matriz"]["p_holm"] < 0.05


def test_dezena_quente_nao_e_confundida_com_memoria():
    # A dezena 10 sai em metade dos concursos, mas cada concurso é independente.
    rng = np.random.default_rng(4)
    pesos = np.ones(60)
    pesos[9] = 8
    dez = np.array([np.sort(rng.choice(60, 6, replace=False, p=pesos / pesos.sum()) + 1)
                    for _ in range(1500)])
    assert mk.testar_dependencia(dez, 199, 1)["matriz"]["p_mc"] > 0.05


def test_resumo_num_historico_honesto():
    r = mk.resumo_markov(simular_amostra(1200, np.random.default_rng(5)), b=50)
    v = r["validacao"]
    modelos = {m["codigo"]: m for m in v["modelos"]}
    assert set(modelos) == set(mk.MODELOS) and v["jogos"] == 1100
    assert modelos["markov"]["distancia"] < v["acaso"]["distancia"] - 2  # efeito de ficar no centro
    assert all(sum(m["distribuicao"].values()) == 1100 for m in v["modelos"])
    assert r["proximo"]["concurso"] == 1201
    for chave in ("jogo", "jogo_fixo", "jogo_matriz"):
        jogo = r["proximo"][chave]
        assert jogo == sorted(set(jogo)) and len(jogo) == 6 and 1 <= jogo[0] and jogo[-1] <= 60


def test_recusa_amostra_pequena_e_sequencia_com_buraco():
    with pytest.raises(ValueError, match="ao menos"):
        mk.resumo_markov(simular_amostra(20, np.random.default_rng(6)))
    dez = simular_matriz(200, np.random.default_rng(7)).tolist()
    concursos = list(range(1, 100)) + list(range(101, 202))
    with pytest.raises(ValueError, match="faltando"):
        mk.resumo_markov(AmostraSorteios.de_listas(dez, concursos))
