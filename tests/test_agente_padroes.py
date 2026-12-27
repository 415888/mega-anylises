"""Ferramenta do agente analista-padroes (agente/padroes.py)."""

from __future__ import annotations

import io
import json
import shutil
import zipfile
from pathlib import Path

import numpy as np
import pytest

from megasena import config
from megasena.cli import construir_parser
from megasena.db.caderno import P_FAIXA
from megasena.inferencia import AmostraSorteios, carregar_amostra
from megasena.inferencia.montecarlo import simular_amostra, simular_matriz
from megasena.pwa_construir import zip_do_pacote

# a imagem Docker leva os testes, mas não a pasta do agente
pd = pytest.importorskip("padroes")


def _procura(m: np.ndarray, pesos: np.ndarray, seed: int = 0) -> pd.Procura:
    """Concursos em que as pessoas procuram as dezenas com `pesos`."""
    rng = np.random.default_rng(seed)
    nota = pd._nota(m, pesos)
    return pd.Procura(
        concursos=np.arange(2, len(m) + 1), dezenas=m[1:], anteriores=m[:-1],
        quadra=nota[1:] + rng.normal(0, 0.1, len(m) - 1),
        quina=nota[1:] + rng.normal(0, 0.2, len(m) - 1), parte_quina=0.035, parte_quadra=0.056)


def test_contagens_de_um_concurso_conhecido():
    m = np.array([[1, 2, 11, 30, 41, 60], [2, 3, 4, 30, 50, 59]])
    valor = {c.codigo: c.fn(m) for c in pd.CARACTERISTICAS}
    assert valor["linhas"].tolist() == [5, 4]
    assert valor["finais"].tolist() == [3, 5]
    assert valor["seguidas"].tolist() == [1, 2]
    assert valor["datas"].tolist() == [4, 4]
    assert valor["repetidas"].tolist() == [2]
    assert valor["amplitude"].tolist() == [59 // 5, 57 // 5]
    dupla = next(c for c in pd.CARACTERISTICAS if c.codigo == "duplas")
    assert [dupla.rotulo(int(i)) for i in valor["duplas"][:2]] == ["01+02", "01+11"]


def test_sorteio_honesto_fica_no_acaso():
    rng = np.random.default_rng(5)
    falsos = sum(
        any(r["p_familia"] < 0.05 for r in pd.varrer_sorteios(simular_amostra(200, rng), b=99, seed=i)["padroes"])
        for i in range(40)
    )
    assert falsos <= 6  # 5% da família inteira: 2 esperados em 40


def test_vicio_de_verdade_e_consistente():
    rng = np.random.default_rng(1)
    m = simular_matriz(1500, rng)
    baixas = np.sort(rng.random((1500, 30)).argpartition(6, axis=1)[:, :6] + 1, axis=1)
    m[::4] = baixas[::4]  # um concurso em cada quatro só com dezenas de 1 a 30
    r = pd.varrer_sorteios(AmostraSorteios(np.arange(1, 1501), ("",) * 1500, m), b=199)
    vereditos = {x["codigo"]: x["veredito"] for x in r["padroes"]}
    assert vereditos["datas"] == vereditos["frequencia"] == "consistente"


def test_aprende_as_dezenas_procuradas_e_so_usa_o_passado():
    m = simular_matriz(900, np.random.default_rng(2))
    pesos = np.where(np.arange(1, 61) <= 31, 0.1, -0.1)
    a = AmostraSorteios(np.arange(1, 901), ("",) * 900, m)
    p = _procura(m, pesos)
    r = pd.avaliar_regras(a, p)
    por_codigo = {x["codigo"]: x for x in r["candidatas"]}
    assert por_codigo["pouco_procuradas"]["veredito"] == "aumenta o prêmio"
    assert por_codigo["datas"]["veredito"] == "aumenta o prêmio"
    assert por_codigo["datas"]["efeito"]["centavos_por_real"] > 0
    assert set(r["menos_procuradas"]) <= set(range(32, 61))

    jogos = simular_matriz(500, np.random.default_rng(3))
    antes, _ = pd.notas_so_com_passado(p, jogos)
    p.quadra[400:] = p.quadra[400:][::-1]  # trocar o futuro não pode mudar as notas do passado
    depois, _ = pd.notas_so_com_passado(p, jogos)
    assert np.isnan(antes[:pd.APRENDER_ANTES]).all()
    np.testing.assert_array_equal(antes[:400], depois[:400])


def test_premio_sem_relacao_com_as_dezenas_nao_cria_regra():
    m = simular_matriz(900, np.random.default_rng(4))
    a = AmostraSorteios(np.arange(1, 901), ("",) * 900, m)
    r = pd.avaliar_regras(a, _procura(m, np.zeros(60)))
    assert not [x["codigo"] for x in r["candidatas"] + r["atuais"] if "prêmio" in x["veredito"]]


def test_procura_vem_do_rateio_e_do_preco():
    a = carregar_amostra(config.ARQUIVO_DB)
    p = pd.ler_procura(config.ARQUIVO_DB, a)
    assert p.concursos.min() == 2209  # o primeiro com preço da aposta conhecido
    i = int(np.flatnonzero(p.concursos == 3099)[0])
    apostas = 35925480.0 / 6
    assert np.exp(p.quadra[i]) == pytest.approx(1883.5 / (apostas * P_FAIXA["quadra"] + 0.5))
    assert p.anteriores[i].tolist() == [14, 16, 25, 33, 34, 35]


def test_comando_le_o_banco_e_nao_altera_nada(tmp_path, capsys):
    banco = shutil.copy(config.ARQUIVO_DB, tmp_path / "megasena.db")
    antes = Path(banco).read_bytes()
    assert pd.main(["--banco", str(banco), "-b", "99", "--json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert set(r["decisoes"]) == {"decidir", "observar", "descartar"}
    assert len(r["sorteios"]["padroes"]) == len(pd.CARACTERISTICAS)
    assert Path(banco).read_bytes() == antes


def test_sem_premios_so_varre_os_sorteios(capsys):
    assert pd.main(["--ate", "300", "-b", "99"]) == 0
    assert "Sem dados" in capsys.readouterr().out


def test_nada_do_agente_vai_para_o_app():
    with zipfile.ZipFile(io.BytesIO(zip_do_pacote())) as z:
        assert not [n for n in z.namelist() if "padroes" in n]
    with pytest.raises(SystemExit):
        construir_parser().parse_args(["inferencia", "padroes"])
