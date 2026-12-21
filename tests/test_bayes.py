"""Etapa 7 do roadmap: inferência bayesiana com MCMC (inferencia/bayes.py)."""

from __future__ import annotations

from math import comb, lgamma
from pathlib import Path

import numpy as np
import pytest

from megasena.core.rules import validar
from megasena.inferencia import AmostraSorteios, carregar_amostra
from megasena.inferencia import bayes
from megasena.inferencia.montecarlo import simular_matriz

BANCO = Path(__file__).resolve().parent.parent / "data" / "megasena.db"


def _amostra_honesta(n: int = 1500, seed: int = 3) -> AmostraSorteios:
    rng = np.random.default_rng(seed)
    return AmostraSorteios(np.arange(1, n + 1), ("",) * n, simular_matriz(n, rng))


# -- diagnósticos ------------------------------------------------------------
def test_r_hat_perto_de_1_para_cadeias_iid_e_alto_quando_discordam():
    rng = np.random.default_rng(0)
    iid = rng.standard_normal((4, 2000))
    assert bayes.r_hat(iid) < 1.01
    deslocadas = iid + np.array([[0], [0], [3], [3]])
    assert bayes.r_hat(deslocadas) > 1.5


def test_tamanho_efetivo_de_um_ar1_bate_com_a_teoria():
    # AR(1) com rho: ESS ≈ N (1 − rho) / (1 + rho)
    rng = np.random.default_rng(1)
    rho, m, n = 0.9, 4, 20_000
    x = np.zeros((m, n))
    for t in range(1, n):
        x[:, t] = rho * x[:, t - 1] + rng.standard_normal(m)
    teoria = m * n * (1 - rho) / (1 + rho)
    assert bayes.tamanho_efetivo(x) == pytest.approx(teoria, rel=0.25)
    assert bayes.tamanho_efetivo(rng.standard_normal((m, 2000))) == pytest.approx(8000, rel=0.15)


def test_quantidade_constante_conta_como_fixa():
    d = bayes.diagnosticar("ímpares", np.full((4, 100), 3.0))
    assert d.constante and d.convergiu


# -- verossimilhanças --------------------------------------------------------
def test_dirichlet_multinomial_bate_com_a_beta_binomial():
    c = np.array([7, 3])
    alfa = 1.5
    # sequência com 7 de um tipo e 3 do outro: B(α+7, α+3) / B(α, α)
    lbeta = lambda a, b: lgamma(a) + lgamma(b) - lgamma(a + b)  # noqa: E731
    esperado = lbeta(alfa + 7, alfa + 3) - lbeta(alfa, alfa)
    assert float(bayes.log_dirichlet_multinomial(c, alfa)) == pytest.approx(esperado)


def test_kappa_infinito_vira_o_modelo_honesto():
    c = bayes.contagens(_amostra_honesta(200))
    assert float(bayes.log_dirichlet_multinomial(c, 1e9)) == pytest.approx(
        bayes.log_honesto(c), abs=1e-3)


def test_theta_amostrado_bate_com_a_beta_exata():
    """Com κ = 60 (α = 1) o amostrador de θ tem de reproduzir a posteriori exata."""
    c = bayes.contagens(_amostra_honesta(400))
    rng = np.random.default_rng(5)
    theta = bayes.amostrar_theta(c, np.full(40_000, np.log10(60)), rng)
    media, lo, hi = bayes.intervalo_beta_fixa(c, 1.0)
    assert theta.mean(axis=0) == pytest.approx(media, rel=0.01)
    assert np.quantile(theta, 0.025, axis=0) == pytest.approx(lo, rel=0.03)
    assert np.quantile(theta, 0.975, axis=0) == pytest.approx(hi, rel=0.03)


# -- fator de Bayes ----------------------------------------------------------
def test_fator_de_bayes_favorece_o_honesto_em_sorteios_honestos():
    bf = bayes.fator_bayes(bayes.contagens(_amostra_honesta()))
    alfa1 = next(b for b in bf["fixos"] if b["alfa"] == 1.0)
    assert alfa1["log10_bf01"] > 2
    assert bf["hierarquico"]["log10_bf01"] > 0


def test_fator_de_bayes_acusa_um_sorteio_viciado():
    rng = np.random.default_rng(9)
    pesos = np.ones(60)
    pesos[:10] = 2.0  # dezenas 1..10 com o dobro do peso
    pesos /= pesos.sum()
    sorteios = [sorted(rng.choice(60, 6, replace=False, p=pesos) + 1) for _ in range(1500)]
    c = bayes.contagens(AmostraSorteios.de_listas(sorteios))
    bf = bayes.fator_bayes(c)
    assert bf["hierarquico"]["log10_bf01"] < -2
    assert "viciado" in bf["hierarquico"]["leitura"]


# -- posteriori no banco real ------------------------------------------------
@pytest.mark.skipif(not BANCO.exists(), reason="banco data/megasena.db ausente")
def test_posteriori_do_banco_real_dezena_26():
    amostra = carregar_amostra(BANCO)
    r = bayes.posteriori_dezenas(amostra, preditiva=50)
    d26 = r["destaque"]
    assert d26["dezena"] == 26
    assert d26["vezes"] == int((amostra.dezenas == 26).sum())
    lo, hi = d26["ic_fixa"]
    assert lo < d26["media_fixa"] < hi
    assert d26["contem_fixa"] == (lo <= 1 / 60 <= hi)
    # a priori hierárquica encolhe em direção a 1/60: intervalo mais perto do acaso
    assert abs(d26["media_hier"] - 1 / 60) < abs(d26["media_fixa"] - 1 / 60)
    assert all(g["convergiu"] for g in r["diagnosticos"])
    assert len(r["dezenas"]) == 60


def test_verificacao_preditiva_em_dados_honestos_nao_acusa():
    amostra = _amostra_honesta(800, seed=11)
    r = bayes.posteriori_dezenas(amostra, iteracoes=600, aquecimento=200, preditiva=150)
    p = r["preditiva"]
    assert 1 <= p["fora_media_acaso"] <= 5  # ~5% de 60
    assert p["p_fora"] > 0.01 and p["p_menor"] > 0.01


# -- jogos sob restrições ----------------------------------------------------
def test_mcmc_de_jogos_so_visita_jogos_validos():
    rs = bayes.regras_para()
    r = bayes.mcmc_jogos(rs, iteracoes=400, aquecimento=50, seed=2)
    assert all(validar(j, rs).ok for j in r["jogos_finais"])
    assert 0 < r["aceitacao"] <= 1
    assert abs(sum(r["padroes"].values()) - 1) < 1e-9


def test_regra_10_mcmc_concorda_com_rejeicao_e_alcanca_o_primo_2():
    """3 ímpares e 2 primos: o padrão 2-2-2 exige o primo 2 e só se alcança trocando
    duas dezenas de uma vez. O MCMC tem de achar os dois padrões, como a rejeição."""
    r = bayes.jogos_sob_regras(impares=3, primos=2, seed=4)
    mc, rej = r["mcmc"], r["rejeicao"]
    assert set(mc["padroes"]) == set(rej["padroes"]) == {"1-3-2", "2-2-2"}
    assert r["distancia_padroes"] < 0.05
    for jogo in mc["jogos_finais"]:
        assert sum(n % 2 for n in jogo) == 3
    assert 0 < rej["jogos_validos_estimados"] < comb(60, 6)
    assert all(d["convergiu"] for d in mc["diagnosticos"])


def test_regra_impossivel_avisa():
    with pytest.raises(ValueError, match="nenhum jogo válido"):
        bayes.jogos_sob_regras(impares=0, primos=3, iteracoes=10)


def test_jeffreys():
    assert bayes.escala_jeffreys(0.2) == "inconclusivo"
    assert bayes.escala_jeffreys(2.5) == "decisivo a favor do honesto"
    assert bayes.escala_jeffreys(-0.7) == "substancial a favor do viciado"
