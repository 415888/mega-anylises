"""Motor de aplicação, persistência e análise."""

from __future__ import annotations

import json

import pytest

from megasena.analysis import (
    MegaSenaAnalyzer,
    ler_texto,
    probabilidade_com_jogos,
    tabela_probabilidades,
)
from megasena.core.constants import TOTAL_COMBINACOES
from megasena.core.models import CASAS_ORDENACAO, Jogo


# ---------------------------------------------------------------------------
# Repositório
# ---------------------------------------------------------------------------
def test_repositorio_grava_e_recarrega(repo_temporario):
    repo_temporario.adicionar(Jogo(id=1, numeros=[4, 15, 26, 33, 37, 54]))
    assert len(repo_temporario) == 1

    repo_temporario.carregar()
    assert len(repo_temporario) == 1
    assert repo_temporario.jogos[0].numeros == [4, 15, 26, 33, 37, 54]


def test_repositorio_recusa_duplicado(repo_temporario):
    jogo = Jogo(id=1, numeros=[4, 15, 26, 33, 37, 54])
    assert repo_temporario.adicionar(jogo) is True
    assert repo_temporario.adicionar(Jogo(id=2, numeros=[54, 37, 33, 26, 15, 4])) is False
    assert len(repo_temporario) == 1


def test_repositorio_le_formatos_legados(tmp_path):
    from megasena.core.repository import JogoRepository

    caminho = tmp_path / "legado.json"
    caminho.write_text(
        json.dumps(
            {
                "jogos": [
                    {"numeros": [1, 2, 3, 4, 5, 6]},
                    {"dezenas": [7, 8, 9, 10, 11, 12]},
                    {"nums": [13, 14, 15, 16, 17, 18]},
                    {"numeros": [1, 1, 2, 3, 4, 5]},   # inválido: repetido
                    {"numeros": [1, 2, 3]},            # inválido: curto
                    "lixo",
                ]
            }
        ),
        encoding="utf-8",
    )
    repo = JogoRepository(caminho)
    assert len(repo) == 3


def test_repositorio_tolera_arquivo_corrompido(tmp_path):
    from megasena.core.repository import JogoRepository

    caminho = tmp_path / "quebrado.json"
    caminho.write_text("{ isso não é json", encoding="utf-8")
    assert len(JogoRepository(caminho)) == 0


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
def test_engine_so_salva_jogo_aprovado(engine_temporario):
    ok, msg = engine_temporario.salvar([1, 2, 3, 4, 5, 6])
    assert not ok
    assert "não aprovado" in msg.lower()
    assert len(engine_temporario.repo) == 0


def test_engine_salva_e_recusa_repetido(engine_temporario, pool):
    resultado = engine_temporario.combinacoes(pool, top_k=1)
    assert resultado.top

    nums = resultado.top[0].numeros
    ok, _ = engine_temporario.salvar(nums)
    assert ok
    ok2, msg = engine_temporario.salvar(nums)
    assert not ok2 and "já existe" in msg


def test_engine_exclui_salvos_da_busca(engine_temporario, pool):
    primeiro = engine_temporario.combinacoes(pool, top_k=1).top[0]
    engine_temporario.salvar(primeiro.numeros)

    depois = engine_temporario.combinacoes(pool, top_k=5, excluir_salvos=True)
    assert primeiro.numeros not in {j.numeros for j in depois.top}


def test_diagnostico_explica_pool_travado(engine_temporario):
    # 1..10 numa linha só: todo jogo cai em PA (3+ consecutivos) ou linha cheia
    pool = list(range(1, 11))
    diag = engine_temporario.auxiliar(pool)

    assert diag.resultado.avaliados == 210          # C(10,6)
    assert diag.resultado.aprovados == 0
    # todo padrão (impNP, parNP, primos) já saiu num sorteio: ele não trava o pool
    assert not any("PADRÃO" in s for s in diag.sugestoes)
    # sem a regra Virada ligada, o conjunto Virada não é cobrado
    assert not any("VIRADA" in s for s in diag.sugestoes)


def test_sugestao_de_conjunto_so_para_a_opcional_ligada(engine_temporario):
    pool = [1, 3, 5, 11, 17, 21, 25, 31, 35, 41]    # nenhuma dezena da Virada
    com_virada = engine_temporario.sugestoes(pool, regra_opcional="virada")
    assert any("VIRADA" in s for s in com_virada)


def test_sugestao_avisa_impares_inalcancaveis(engine_temporario):
    pool = [2, 3, 5, 7, 11, 13, 17, 19]            # só primos
    sugestoes = engine_temporario.sugestoes(pool, impares_puros=2)
    assert any("impossível" in s for s in sugestoes)


def test_todo_top_k_e_valido(engine_temporario, pool):
    resultado = engine_temporario.combinacoes(pool, top_k=15, impares_puros=2)
    for jogo in resultado.top:
        assert engine_temporario.validar(jogo.numeros, impares_puros=2).ok


def test_top_k_ordenado_por_score(engine_temporario, pool):
    top = engine_temporario.combinacoes(pool, top_k=15).top
    # a ordenação usa o score arredondado (CASAS_ORDENACAO): empates por ruído
    # de ponto flutuante são resolvidos pelas dezenas
    scores = [round(j.score_analise, CASAS_ORDENACAO) for j in top]
    assert scores == sorted(scores, reverse=True)


# ---------------------------------------------------------------------------
# Análise
# ---------------------------------------------------------------------------
def test_analise_de_sorteios_simulados():
    r = MegaSenaAnalyzer.simulado(400, seed=7, preferir_r=False).executar()

    assert r.total_sorteios == 400
    assert sum(r.frequencias.values()) == 400 * 6
    assert len(r.quentes) + len(r.medios) + len(r.frios) == 60
    assert 0 <= r.estatisticas["entropia"] <= r.estatisticas["entropia_maxima"]
    assert 0 <= r.estatisticas["indice_gini"] <= 1
    assert 0 <= r.estatisticas["chi2_p"] <= 1


def test_padroes_grupos_contam_cada_sorteio():
    sorteios = [[4, 15, 26, 33, 37, 54], [1, 2, 3, 4, 5, 6], [2, 3, 5, 7, 11, 13]]
    r = MegaSenaAnalyzer(sorteios, preferir_r=False).executar()
    por_padrao = {tuple(g["padrao"]): g for g in r.padroes_grupos}
    assert por_padrao[(2, 3, 1)]["qtd"] == 1       # 15 33 | 4 26 54 | 37
    assert por_padrao[(0, 0, 6)]["qtd"] == 1
    assert por_padrao[(1, 2, 3)]["qtd"] == 1       # 1 | 4 6 | 2 3 5
    assert por_padrao[(1, 2, 3)]["aceito"] is True
    assert por_padrao[(0, 0, 6)]["aceito"] is False
    assert sum(g["qtd"] for g in r.padroes_grupos) == 3


def test_sorteio_uniforme_nao_e_rejeitado():
    """Dados verdadeiramente uniformes não devem acusar viés a 5%."""
    r = MegaSenaAnalyzer.simulado(3000, seed=2024, preferir_r=False).executar()
    assert r.estatisticas["chi2_p"] > 0.01
    assert r.estatisticas["aleatoriedade_relativa"] > 0.99


def test_atraso_zero_para_dezena_do_ultimo_sorteio():
    sorteios = [[1, 2, 3, 4, 5, 6], [10, 20, 30, 40, 50, 60]]
    r = MegaSenaAnalyzer(sorteios, preferir_r=False).executar()
    assert r.atrasos[60] == 0
    assert r.atrasos[1] == 1


def test_leitura_de_texto(tmp_path):
    arquivo = tmp_path / "hist.txt"
    arquivo.write_text(
        "# comentário\n"
        "1 2 3 4 5 6\n"
        "2023-01-01 10 20 30 40 50 60\n"
        "7,8,9,10,11,12\n"
        "linha invalida\n"
        "1 1 2 3 4 5\n",
        encoding="utf-8",
    )
    sorteios = ler_texto(arquivo)
    assert sorteios == [[1, 2, 3, 4, 5, 6], [10, 20, 30, 40, 50, 60], [7, 8, 9, 10, 11, 12]]


# ---------------------------------------------------------------------------
# Probabilidades
# ---------------------------------------------------------------------------
def test_probabilidades_somam_um():
    tabela = tabela_probabilidades()
    assert sum(d["probabilidade"] for d in tabela.values()) == pytest.approx(1.0)
    assert sum(d["combinacoes"] for d in tabela.values()) == TOTAL_COMBINACOES


def test_probabilidade_da_sena():
    assert tabela_probabilidades()["6 acertos"]["um_em"] == pytest.approx(TOTAL_COMBINACOES)


def test_probabilidade_cresce_com_mais_jogos():
    valores = [probabilidade_com_jogos(n) for n in (1, 10, 100, 1000)]
    assert valores == sorted(valores)
    assert valores[0] == pytest.approx(1 / TOTAL_COMBINACOES)
