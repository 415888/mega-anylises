"""Regras de validação — a especificação executável do domínio."""

from __future__ import annotations

import itertools

import pytest

from megasena.core import validar
from megasena.core.constants import PADROES_HISTORICO, PADROES_VALIDOS, PARES_PUROS, PRIMOS, UNIVERSO
from megasena.core.geometry import COLUNA, LINHA, QUADRANTE, REGIAO, coordenada
from megasena.core.reasons import Motivo
from megasena.core.rules import RULESET_PADRAO, contar_grupos, score_regional


# ---------------------------------------------------------------------------
# Geometria
# ---------------------------------------------------------------------------
def test_coordenadas_dos_cantos():
    assert coordenada(1) == (1, 6)      # topo-esquerda
    assert coordenada(10) == (10, 6)    # topo-direita
    assert coordenada(51) == (1, 1)     # base-esquerda
    assert coordenada(60) == (10, 1)    # base-direita


def test_toda_dezena_tem_regiao_com_peso():
    for n in UNIVERSO:
        assert REGIAO[n] in RULESET_PADRAO.peso_regiao


def test_quadrantes_cobrem_o_universo():
    assert set(QUADRANTE.values()) == {1, 2, 3, 4}


# ---------------------------------------------------------------------------
# Entradas malformadas
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "nums, codigo",
    [
        ([1, 2, 3], Motivo.QUANTIDADE),
        ([1, 2, 3, 4, 5, 6, 7], Motivo.QUANTIDADE),
        ([0, 2, 3, 4, 5, 7], Motivo.INTERVALO),
        ([1, 2, 3, 4, 5, 61], Motivo.INTERVALO),
        ([1, 1, 3, 4, 5, 7], Motivo.REPETIDO),
    ],
)
def test_entradas_invalidas(nums, codigo):
    v = validar(nums)
    assert not v.ok
    assert v.codigo == codigo


def test_ordem_de_entrada_nao_importa():
    a = [4, 15, 26, 33, 37, 54]
    assert validar(a).codigo == validar(list(reversed(a))).codigo


# ---------------------------------------------------------------------------
# Regras geométricas
# ---------------------------------------------------------------------------
def test_pa_de_tres_consecutivos_reprova():
    v = validar([1, 2, 3, 20, 40, 55])
    assert not v.ok
    assert v.codigo == Motivo.PA_CONSECUTIVA


def test_dois_consecutivos_nao_reprovam_por_pa():
    v = validar([1, 2, 20, 33, 45, 58])
    assert v.codigo != Motivo.PA_CONSECUTIVA


def test_cinco_na_mesma_linha_reprova(ruleset_geometrico):
    # 1, 3, 5, 7 e 9 estão todos na linha do topo
    v = validar([1, 3, 5, 7, 9, 55], ruleset_geometrico)
    assert not v.ok
    assert v.codigo == Motivo.LINHA_EXCEDIDA


def test_tres_na_mesma_coluna_reprova(ruleset_geometrico):
    # 1, 11 e 21 compartilham a coluna 1
    v = validar([1, 11, 21, 35, 47, 58], ruleset_geometrico)
    assert not v.ok
    assert v.codigo == Motivo.COLUNA_EXCEDIDA


def test_quatro_na_mesma_linha_e_aceito(ruleset_geometrico):
    """O limite é 4 por linha — 4 não pode reprovar."""
    v = validar([1, 3, 5, 9, 34, 57], ruleset_geometrico)
    assert v.codigo != Motivo.LINHA_EXCEDIDA


def test_tres_quadrantes_vazios_reprova(ruleset_geometrico):
    # todas as dezenas no quadrante superior esquerdo
    v = validar([1, 3, 12, 14, 25, 23], ruleset_geometrico)
    assert not v.ok
    assert v.codigo in {Motivo.QUADRANTE_EXCEDIDO, Motivo.QUADRANTES_VAZIOS}


# ---------------------------------------------------------------------------
# Grupos e padrões
# ---------------------------------------------------------------------------
def test_contar_grupos_soma_seis():
    for jogo in [[4, 15, 26, 33, 37, 54], [2, 3, 5, 7, 11, 13], [1, 9, 21, 25, 27, 33]]:
        assert sum(contar_grupos(jogo)) == 6


def test_grupos_sao_disjuntos():
    assert not (PRIMOS & PARES_PUROS)
    assert len(PRIMOS) + len(PARES_PUROS) + len(
        {n for n in UNIVERSO if n % 2 == 1 and n not in PRIMOS}
    ) == 60


def test_padroes_validos_somam_seis():
    for padrao in PADROES_VALIDOS:
        assert sum(padrao) == 6


def test_padroes_validos_sao_os_acima_de_1_por_cento():
    todas = {(a, b, 6 - a - b) for a in range(7) for b in range(7 - a)}
    assert set(PADROES_HISTORICO) == todas          # as 28 já saíram
    total = sum(PADROES_HISTORICO.values())
    acima = {p for p, v in PADROES_HISTORICO.items() if v / total > 0.01}
    assert PADROES_VALIDOS == acima
    assert len(PADROES_VALIDOS) == 16
    assert (1, 4, 1) in PADROES_VALIDOS and (2, 2, 2) in PADROES_VALIDOS
    assert (0, 6, 0) not in PADROES_VALIDOS          # 0,97%: fica de fora


def test_padroes_historico_bate_com_o_banco():
    """Os números de PADROES_HISTORICO conferem com os sorteios do banco."""
    import sqlite3
    from collections import Counter
    from pathlib import Path

    db = Path(__file__).resolve().parents[1] / "data" / "megasena.db"
    if not db.exists():
        pytest.skip("banco data/megasena.db ausente")
    con = sqlite3.connect(db)
    try:
        linhas = con.execute(
            "SELECT d1, d2, d3, d4, d5, d6 FROM concurso WHERE numero <= 3099"
        ).fetchall()
    finally:
        con.close()
    if len(linhas) < 3099:
        pytest.skip("banco sem o histórico completo até o concurso 3099")
    contagem = Counter(contar_grupos(l) for l in linhas)
    assert dict(contagem) == PADROES_HISTORICO


def test_jogo_aprovado_tem_padrao_permitido():
    """Varre um pool até achar um jogo válido e confere o invariante."""
    pool = [4, 7, 8, 9, 15, 19, 26, 28, 33, 37, 44, 48, 54, 56, 60]
    for comb in itertools.combinations(pool, 6):
        v = validar(comb)
        if v.ok:
            assert v.padrao in PADROES_VALIDOS
            assert v.score_regional >= RULESET_PADRAO.score_regional_minimo
            return
    pytest.fail("nenhum jogo válido no pool de referência")


# ---------------------------------------------------------------------------
# Regra 10: quantidade exata de ímpares (primos ímpares contam)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("alvo", [2, 3])
def test_filtro_impares_e_respeitado(pool, alvo):
    rs = RULESET_PADRAO.com_impares(alvo)
    encontrou = False
    for comb in itertools.combinations(pool, 6):
        v = validar(comb, rs)
        if v.ok:
            encontrou = True
            assert sum(1 for n in comb if n % 2 == 1) == alvo
    assert encontrou, f"nenhum jogo com {alvo} ímpares"


def test_impares_contam_os_primos(pool):
    """Primos ímpares (3, 5, 7, 11...) contam como ímpares na regra 10."""
    from megasena.core.reasons import Motivo
    for comb in itertools.combinations(pool, 6):
        if validar(comb).ok and any(n in PRIMOS and n % 2 == 1 for n in comb):
            break
    else:
        pytest.fail("pool sem jogo válido com primo ímpar")
    total = sum(1 for n in comb if n % 2 == 1)
    assert total > contar_grupos(comb)[0]          # mais que só os ímpares puros
    assert validar(comb, RULESET_PADRAO.com_impares(total)).ok
    v = validar(comb, RULESET_PADRAO.com_impares(contar_grupos(comb)[0]))
    assert v.codigo == Motivo.IMPARES_EXATO


@pytest.mark.parametrize("alvo", [1, 2, 3])
def test_filtro_primos_e_respeitado(pool, alvo):
    rs = RULESET_PADRAO.com_impares(None, primos=alvo)
    aprovados = [c for c in itertools.combinations(pool, 6) if validar(c, rs).ok]
    assert aprovados, f"nenhum jogo com {alvo} primos"
    assert all(sum(1 for n in c if n in PRIMOS) == alvo for c in aprovados)


def test_filtro_impares_e_primos_juntos(pool):
    rs = RULESET_PADRAO.com_impares(3, primos=2)
    for c in itertools.combinations(pool, 6):
        if validar(c, rs).ok:
            assert sum(1 for n in c if n % 2 == 1) == 3
            assert sum(1 for n in c if n in PRIMOS) == 2


def test_filtro_impares_e_subconjunto_do_livre(pool):
    livre = {c for c in itertools.combinations(pool, 6) if validar(c).ok}
    uniao = set()
    for alvo in range(4):
        rs = RULESET_PADRAO.com_impares(alvo)
        uniao |= {c for c in itertools.combinations(pool, 6) if validar(c, rs).ok}
    assert uniao <= livre


# ---------------------------------------------------------------------------
# Score regional
# ---------------------------------------------------------------------------
def test_score_regional_e_soma_dos_pesos():
    jogo = [4, 15, 26, 33, 37, 54]
    esperado = sum(RULESET_PADRAO.peso_regiao[REGIAO[n]] for n in jogo)
    assert score_regional(jogo) == pytest.approx(esperado)


def test_ruleset_serializa_tabelas_completas():
    d = RULESET_PADRAO.to_dict()
    for chave in ("linha", "coluna", "quadrante", "regiao_id", "peso_regiao_por_numero"):
        assert len(d[chave]) == 60, chave
    assert d["linha"] == [LINHA[n] for n in UNIVERSO]
    assert d["coluna"] == [COLUNA[n] for n in UNIVERSO]


# ---------------------------------------------------------------------------
# Mega da Virada 2022–2025 (período coberto pela planilha): todas aceitas
# ---------------------------------------------------------------------------
VIRADAS_2022_2025 = {
    2550: (4, 5, 10, 34, 58, 59),     # 31/12/2022
    2670: (21, 24, 33, 41, 48, 56),   # 31/12/2023
    2810: (1, 17, 19, 29, 50, 57),    # 31/12/2024 — score regional exatamente 6,20
    2955: (9, 13, 21, 32, 33, 59),    # 31/12/2025 (sorteado em 01/01/2026)
}


@pytest.mark.parametrize("concurso", sorted(VIRADAS_2022_2025))
def test_viradas_2022_2025_sao_aceitas(concurso):
    v = validar(VIRADAS_2022_2025[concurso])
    assert v.ok, f"concurso {concurso}: {v.motivo}"


# ---------------------------------------------------------------------------
# Pétreas + uma opcional
# ---------------------------------------------------------------------------
from megasena.core.rules import REGRAS_OPCIONAIS, RULESET_PETREAS  # noqa: E402


def test_petreas_aceitam_as_viradas_2022_2025():
    for dezenas in VIRADAS_2022_2025.values():
        assert validar(dezenas, RULESET_PETREAS).ok


def test_petreas_nao_aplicam_regras_opcionais():
    # 3 dezenas na coluna 1 (01, 11, 21) reprova só pela regra de colunas
    jogo = (1, 11, 21, 36, 48, 54)
    assert validar(jogo, RULESET_PADRAO.com_opcional("colunas")).codigo == Motivo.COLUNA_EXCEDIDA
    assert validar(jogo, RULESET_PETREAS).codigo != Motivo.COLUNA_EXCEDIDA


def test_petreas_continuam_valendo_com_qualquer_opcional():
    pa = (1, 2, 3, 30, 45, 58)                     # 3 seguidos
    for regra in REGRAS_OPCIONAIS:
        rs = RULESET_PADRAO.com_opcional(regra, 2 if regra == "impares" else None)
        assert validar(pa, rs).codigo == Motivo.PA_CONSECUTIVA


def test_opcional_desconhecida_ou_impares_sem_valor():
    with pytest.raises(ValueError):
        RULESET_PADRAO.com_opcional("inventada")
    with pytest.raises(ValueError):
        RULESET_PADRAO.com_opcional("impares")


# ---------------------------------------------------------------------------
# Regra 13 · Diagonal (pétrea): no máximo 4 dezenas na mesma diagonal
# ---------------------------------------------------------------------------
from megasena.core.rules import max_na_diagonal  # noqa: E402


@pytest.mark.parametrize(
    "jogo, esperado",
    [
        ((5, 16, 27, 38, 49, 60), 6),     # ↘ passo 11, a diagonal inteira
        ((10, 19, 28, 37, 46, 55), 6),    # ↙ passo 9
        ((1, 12, 23, 34, 50, 58), 4),     # 4 em ↘
        ((10, 11, 30, 31, 50, 51), 1),    # 10→11 e 30→31 não são diagonal (não dá a volta)
    ],
)
def test_max_na_diagonal(jogo, esperado):
    assert max_na_diagonal(jogo) == esperado


@pytest.mark.parametrize("jogo", [(5, 16, 27, 38, 49, 60), (6, 17, 28, 39, 50, 53)])
def test_diagonal_e_petrea_e_reprova_5_ou_mais(jogo):
    v = validar(jogo, RULESET_PETREAS)
    assert not v.ok and v.codigo == Motivo.DIAGONAL_EXCEDIDA


# ---------------------------------------------------------------------------
# Regra 14 · 12 quadrantes (pétrea): de 6 a 9 vazios
# ---------------------------------------------------------------------------
from megasena.core.geometry import quadrantes12_vazios  # noqa: E402


@pytest.mark.parametrize(
    "jogo, vazios",
    [
        ((8, 26, 31, 43, 45, 56), 7),     # a divisão mais comum: 49% dos jogos
        ((1, 17, 19, 29, 50, 57), 9),     # Virada 2024, a única com 9
        ((1, 2, 4, 6, 8, 9), 10),
        ((1, 2, 3, 4, 5, 11), 11),
    ],
)
def test_quadrantes12_vazios(jogo, vazios):
    assert quadrantes12_vazios(jogo) == vazios


def test_doze_quadrantes_reprova_10_vazios_e_aceita_9():
    v = validar([1, 2, 4, 5, 20, 30], RULESET_PETREAS)
    assert not v.ok and v.codigo == Motivo.QUADRANTES_12_VAZIOS
    assert "deixa 10" in v.motivo
    assert validar([1, 17, 19, 29, 50, 57], RULESET_PETREAS).ok


def test_as_17_viradas_passam_na_regra_dos_12_quadrantes():
    from collections import Counter
    from pathlib import Path

    from megasena.db import ler_viradas

    edicoes = ler_viradas(Path(__file__).resolve().parents[1] / "data" / "megasena.db")
    if len(edicoes) < 17:
        pytest.skip("banco sem as 17 Viradas")
    contagem = Counter(quadrantes12_vazios(ed["dezenas"]) for ed in edicoes if ed["ano"] <= 2025)
    assert contagem == {6: 5, 7: 5, 8: 6, 9: 1}
