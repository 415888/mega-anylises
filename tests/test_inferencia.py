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


# =============================================================================
# Etapa 3 — Monte Carlo, intervalos e bootstrap
# =============================================================================
from scipy import stats as _st  # noqa: E402

from megasena.inferencia import montecarlo as mc  # noqa: E402


@pytest.mark.parametrize("x,n", [(0, 20), (3, 30), (10, 100), (250, 3099), (50, 50)])
def test_intervalos_conferem_com_scipy(x, n):
    ref = _st.binomtest(x, n)
    w = ref.proportion_ci(0.95, method="wilson")
    e = ref.proportion_ci(0.95, method="exact")
    assert mc.intervalo_wilson(x, n) == pytest.approx((w.low, w.high), abs=1e-9)
    assert mc.intervalo_clopper_pearson(x, n) == pytest.approx((e.low, e.high), abs=1e-9)


def _cobertura(metodo, n: int, p: float) -> float:
    """Cobertura exata: soma P(X = x) para os x cujo intervalo contém p."""
    xs = np.arange(n + 1)
    pmf = _st.binom.pmf(xs, n, p)
    contem = [lo <= p <= hi for lo, hi in (metodo(int(x), n) for x in xs)]
    return float(pmf[contem].sum())


def test_wald_cobre_menos_que_o_prometido_e_wilson_corrige():
    """Com p = 0,1 (a taxa de uma dezena) e n pequeno, o Wald falha."""
    wald = _cobertura(mc.intervalo_wald, 30, 0.1)
    wilson = _cobertura(mc.intervalo_wilson, 30, 0.1)
    exato = _cobertura(mc.intervalo_clopper_pearson, 30, 0.1)
    assert wald < 0.90
    assert wilson > 0.93
    assert exato >= 0.95


def test_p_valor_mc_bate_com_o_aproximado_sob_h0():
    rng = np.random.default_rng(21)
    a = _amostra(_matriz_aleatoria(400, rng))
    r = mc.monte_carlo(a, ["frequencia", "pares"], b=400, seed=3)
    for x in r:
        assert abs(x.p_mc - x.teste.p_valor) < 0.08, x.teste.codigo
        assert x.ic_p_mc[0] <= x.p_mc <= x.ic_p_mc[1] + 1 / 401


def test_p_valor_mc_nunca_e_zero_e_pega_vicio():
    rng = np.random.default_rng(5)
    m = _matriz_aleatoria(300, rng)
    ordenada = m[np.argsort(m.sum(axis=1))]
    r = mc.monte_carlo(_amostra(ordenada), ["sequencias"], b=99, seed=1)[0]
    assert r.extremos == 0
    assert r.p_mc == pytest.approx(1 / 100)


def test_monte_carlo_reprodutivel_com_seed():
    rng = np.random.default_rng(2)
    a = _amostra(_matriz_aleatoria(200, rng))
    p1 = [r.p_mc for r in mc.monte_carlo(a, b=60, seed=9)]
    p2 = [r.p_mc for r in mc.monte_carlo(a, b=60, seed=9)]
    assert p1 == p2
    assert all(r.p_mc_holm is not None for r in mc.monte_carlo(a, b=20, seed=1))


def test_simulacao_respeita_h0():
    m = mc.simular_matriz(20_000, np.random.default_rng(0))
    assert all(len(set(l)) == 6 for l in m[:2000])
    assert (np.diff(m, axis=1) > 0).all()
    assert m.min() == 1 and m.max() == 60
    assert m.sum(axis=1).mean() == pytest.approx(183, abs=1.0)


def test_intervalo_por_dezena_aponta_dezena_viciada():
    rng = np.random.default_rng(4)
    m = _matriz_aleatoria(1500, rng)
    alvo = np.flatnonzero(~np.any(m == 7, axis=1))[:150]  # +150 aparições da 7
    m[alvo, 0] = 7
    m = np.sort(m, axis=1)
    m = m[[len(set(l)) == 6 for l in m]]
    fora = [i.dezena for i in mc.intervalos_por_dezena(_amostra(m)) if not i.contem_acaso]
    assert 7 in fora


def test_bootstrap_contem_o_valor_do_acaso_em_dados_honestos():
    rng = np.random.default_rng(6)
    res = mc.bootstrap_padrao(_amostra(_matriz_aleatoria(800, rng)), b=300, seed=1)
    assert len(res) == 3
    assert all(r.ic[0] < r.observado < r.ic[1] for r in res)
    assert sum(r.contem_h0 for r in res) >= 2


def test_cli_inferencia_montecarlo_json(banco_com_lacuna, capsys):
    assert main(["inferencia", "montecarlo", "--banco", str(banco_com_lacuna),
                 "-b", "30", "--teste", "frequencia", "--json"]) == 0
    saida = json.loads(capsys.readouterr().out)
    assert saida["simulacoes"] == 30
    t = saida["testes"][0]
    assert t["codigo"] == "frequencia" and 1 / 31 <= t["p_mc"] <= 1
    assert len(saida["intervalos_por_dezena"]) == 60
    assert len(saida["bootstrap"]) == 3


# =============================================================================
# Etapa 4 — estratégia contra o acaso
# =============================================================================
from megasena.inferencia import estrategias as est  # noqa: E402


def test_top6_desempata_pela_menor_dezena():
    v = np.zeros(61)
    v[[10, 20, 30]] = 5
    assert est._top6(v, maior=True).tolist() == [1, 2, 3, 10, 20, 30]
    assert est._top6(v, maior=False).tolist() == [1, 2, 3, 4, 5, 6]


def test_estrategia_nao_olha_o_futuro():
    rng = np.random.default_rng(12)
    m = _matriz_aleatoria(200, rng)
    alterada = m.copy()
    alterada[150:] = _matriz_aleatoria(50, rng)  # muda só o "futuro"
    for c in est.ESTRATEGIAS:
        j1 = est.jogos_da_estrategia(_amostra(m), c, inicio=50)
        j2 = est.jogos_da_estrategia(_amostra(alterada), c, inicio=50)
        assert (j1[:101] == j2[:101]).all(), c  # jogos até o concurso 150 inclusive


def test_regras_das_estrategias_em_historico_conhecido():
    hist = [[1, 2, 3, 4, 5, 6], [1, 2, 3, 4, 5, 7], [1, 2, 3, 4, 8, 9], [50, 51, 52, 53, 54, 55]]
    a = AmostraSorteios.de_listas(hist + [[10, 20, 30, 40, 50, 60]])
    jogo = lambda c, **kw: est.jogos_da_estrategia(a, c, inicio=4, **kw)[0].tolist()
    assert jogo("quentes") == [1, 2, 3, 4, 5, 6]  # 1..4 três vezes, 5 duas, empate -> 6
    assert jogo("repetir_anterior") == [50, 51, 52, 53, 54, 55]
    assert jogo("atrasadas") == [10, 11, 12, 13, 14, 15]   # nunca saíram: atraso máximo
    assert jogo("quentes_recentes", janela=1) == [50, 51, 52, 53, 54, 55]
    assert jogo("frias") == [10, 11, 12, 13, 14, 15]


def test_contar_acertos():
    jogos = np.array([[1, 2, 3, 4, 5, 6], [7, 8, 9, 10, 11, 12]])
    sorteios = np.array([[1, 2, 3, 40, 50, 60], [7, 8, 9, 10, 11, 12]])
    assert est.contar_acertos(jogos, sorteios).tolist() == [3, 6]


def test_distribuicao_exata_do_total_de_acertos():
    d = est.distribuicao_total_acertos(2999)
    assert d.sum() == pytest.approx(1.0)
    assert (np.arange(d.size) * d).sum() == pytest.approx(0.6 * 2999)
    # 3 jogos: confere com a convolução direta
    p = est.PMF_ACERTOS
    assert est.distribuicao_total_acertos(3) == pytest.approx(np.convolve(np.convolve(p, p), p))
    assert est.p_exato_superior(0, 10) == pytest.approx(1.0)


def test_backtest_bem_calibrado_sob_h0():
    """Em históricos honestos a estratégia 'quentes' supera o acaso ~5% das vezes."""
    rng = np.random.default_rng(31)
    reps, rej = 150, 0
    for _ in range(reps):
        r = est.backtest(_amostra(_matriz_aleatoria(250, rng)), ["quentes"], inicio=50, b=10)[0]
        rej += r.p_exato < 0.05
    assert rej / reps <= 0.11


def test_backtest_detecta_vicio_que_rende_acertos():
    rng = np.random.default_rng(13)
    m = _matriz_aleatoria(600, rng)
    viciados = np.flatnonzero(rng.random(600) < 0.3)
    m[viciados, :3] = [1, 2, 3]  # 1, 2 e 3 saem juntas em 30% dos concursos
    m = np.sort(m, axis=1)
    m = m[[len(set(l)) == 6 for l in m]]
    r = est.backtest(_amostra(m), ["quentes"], inicio=100, b=500, seed=1)[0]
    assert r.p_exato < 1e-6 and r.supera_acaso()
    assert r.p_mc == pytest.approx(1 / 501)


def test_p_mc_concorda_com_p_exato():
    rng = np.random.default_rng(14)
    res = est.backtest(_amostra(_matriz_aleatoria(500, rng)), inicio=100, b=3000, seed=2)
    for r in res:
        assert abs(r.p_mc - r.p_exato) < 0.04, r.codigo
        assert r.p_holm >= r.p_exato


def test_backtest_valida_inicio():
    with pytest.raises(ValueError):
        est.backtest(_amostra(_matriz_aleatoria(60, np.random.default_rng(0))), inicio=60)


def test_cli_inferencia_estrategias_json(banco_com_lacuna, capsys):
    assert main(["inferencia", "estrategias", "--banco", str(banco_com_lacuna),
                 "--inicio", "30", "-b", "50", "--json"]) == 0
    saida = json.loads(capsys.readouterr().out)
    assert len(saida["estrategias"]) == 5
    assert all(e["jogos"] == 50 for e in saida["estrategias"])


# =============================================================================
# Etapa 5 — Qmaternion
# =============================================================================
from megasena.inferencia import qmaternion as qm  # noqa: E402


def test_q_reconstroi_cada_dezena_nas_duas_bases():
    assert qm.verificar_reconstrucao() == 0
    assert qm.bits(41) == (1, 1, 0, 0, 1, 0)  # 32 + 1 + 8
    assert qm.q(qm.bits(41)) == 41
    assert qm.q_walsh([1 - 2 * x for x in qm.bits(41)]) == pytest.approx(41)


def test_cartoes_conferem_com_o_estudo():
    c = qm.cartoes()
    assert qm.tamanho_cartoes() == {1: 29, 2: 30, 3: 29, 4: 30, 5: 29, 6: 29}
    assert c[2] == tuple(range(1, 60, 2))  # X2 (peso 1) = ímpares
    assert all(c[i][0] == qm.PESOS[i - 1] for i in c)  # menor número = peso do cartão


def test_adivinhador():
    for n in range(1, 61):
        marcados = [i for i, b in enumerate(qm.bits(n), start=1) if b]
        assert qm.adivinhar(marcados) == n
    with pytest.raises(ValueError):
        qm.adivinhar([1, 2, 3, 4, 5, 6])  # 63 > 60
    with pytest.raises(ValueError):
        qm.adivinhar([7])


def test_contagem_do_cartao_x2_e_o_teste_de_pares():
    rng = np.random.default_rng(15)
    a = _amostra(_matriz_aleatoria(400, rng))
    assert qm.TESTES_QMATERNION["cartao_X2"](a).estatistica == pytest.approx(
        mt.teste_pares(a).estatistica)


def test_bateria_qmaternion_calibrada_sob_h0():
    rng = np.random.default_rng(16)
    reps = 150
    rej: dict[str, int] = {}
    for _ in range(reps):
        for r in qm.bateria_qmaternion(_amostra(_matriz_aleatoria(300, rng))):
            rej[r.codigo] = rej.get(r.codigo, 0) + (r.p_valor < 0.05)
    assert len(rej) == 12
    for codigo, k in rej.items():
        assert k / reps <= 0.12, codigo


def test_qmaternion_detecta_cartao_viciado():
    """Concursos que evitam o cartão X1 (dezenas 32+) devem ser pegos."""
    rng = np.random.default_rng(17)
    m = _matriz_aleatoria(5000, rng)
    poucos_altos = m[(m >= 32).sum(axis=1) <= 2][:400]
    res = {r.codigo: r for r in qm.bateria_qmaternion(_amostra(poucos_altos))}
    assert res["cartao_X1"].p_valor < 1e-6


def test_monte_carlo_aceita_o_catalogo_do_qmaternion():
    rng = np.random.default_rng(18)
    res = mc.monte_carlo(_amostra(_matriz_aleatoria(200, rng)), b=40, seed=1,
                         catalogo=qm.TESTES_QMATERNION)
    assert len(res) == 12 and all(1 / 41 <= r.p_mc <= 1 for r in res)


def test_cli_qmaternion(banco_com_lacuna, capsys):
    assert main(["inferencia", "qmaternion", "--adivinhar", "1", "2", "5"]) == 0
    assert "41" in capsys.readouterr().out
    assert main(["inferencia", "qmaternion", "--cartoes"]) == 0
    assert "0 erro" in capsys.readouterr().out
    assert main(["inferencia", "qmaternion", "--banco", str(banco_com_lacuna),
                 "-b", "20", "--json"]) == 0
    saida = json.loads(capsys.readouterr().out)
    assert len(saida["testes"]) == 12


# =============================================================================
# Etapa 6 — simulador (IC de Wilson) e API /api/inferencia
# =============================================================================
from fastapi.testclient import TestClient  # noqa: E402

from megasena.core.models import ResultadoBusca  # noqa: E402
from megasena.engine import MegaSenaEngine  # noqa: E402
from megasena.web.api import criar_app  # noqa: E402


@pytest.fixture
def cliente_api(tmp_path, banco_com_lacuna, monkeypatch):
    from megasena import config

    monkeypatch.setattr(config, "ARQUIVO_DB", banco_com_lacuna)
    engine = MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")
    return TestClient(criar_app(engine, frequencia_do_banco=False))


@pytest.mark.parametrize("x,n", [(0, 10), (3, 1000), (907, 1000), (10, 10)])
def test_resultado_busca_usa_wilson(x, n):
    assert ResultadoBusca("python", n, x).ic95_wilson == pytest.approx(mc.intervalo_wilson(x, n))
    assert ResultadoBusca("python", 0, 0).ic95_wilson == (0.0, 0.0)


def test_backend_julia_nao_tenta_gravar_taxa_de_aprovacao():
    """O Julia devolve `taxa_aprovacao`, que é propriedade sem setter: gravá-la quebrava."""
    import inspect

    from megasena.backends import julia_backend

    fonte = inspect.getsource(julia_backend.JuliaBackend.simular)
    assert '"taxa_aprovacao", "ic95_inferior"' not in fonte
    r = ResultadoBusca("julia", 100, 10)
    for chave in ("ic95_inferior", "ic95_superior"):
        setattr(r, chave, 0.1)  # o que o backend faz hoje: não pode levantar erro


def test_api_simulate_traz_wilson_e_exato_e_combine_nao(cliente_api):
    r = cliente_api.post("/api/simulate", json={"n": 3000, "top_k": 2, "seed": 1}).json()
    assert r["ic95_metodo"] == "Wilson"
    lo, hi = r["ic95_inferior"], r["ic95_superior"]
    assert lo <= r["taxa_aprovacao"] <= hi
    cp = r["ic95_clopper_pearson"]
    assert cp[0] <= r["taxa_aprovacao"] <= cp[1]
    pool = [4, 7, 8, 9, 15, 19, 26, 28, 33, 37, 44, 48, 54, 56, 60]
    c = cliente_api.post("/api/combine", json={"pool": pool, "top_k": 2}).json()
    assert "ic95_inferior" not in c  # enumeração é exata: sem intervalo


def test_api_inferencia_traz_as_cinco_etapas(cliente_api):
    r = cliente_api.get("/api/inferencia?simulacoes=50").json()
    assert r["dados"]["total"] == 80 and r["dados"]["pronto"]
    assert len(r["testes"]) == 8 and all("p_mc" in t for t in r["testes"])
    assert len(r["bootstrap"]) == 3
    assert len(r["estrategias"]["itens"]) == 5
    assert len(r["qmaternion"]) == 12
    # segunda chamada vem do cache (mesmo banco, mesmos parâmetros)
    assert cliente_api.get("/api/inferencia?simulacoes=50").json() == r


def test_api_inferencia_valida_parametros_e_banco(cliente_api, tmp_path, monkeypatch):
    from megasena import config

    assert cliente_api.get("/api/inferencia?simulacoes=10").status_code == 422
    monkeypatch.setattr(config, "ARQUIVO_DB", tmp_path / "nao_existe.db")
    assert cliente_api.get("/api/inferencia").status_code == 404


def test_api_inferencia_amostra_pequena_so_traz_dados(cliente_api):
    r = cliente_api.get("/api/inferencia?simulacoes=50&de=1&ate=20").json()
    assert not r["dados"]["pronto"] and "testes" not in r
