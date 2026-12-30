"""Paridade entre linguagens.

O ponto frágil de uma arquitetura poliglota é a lógica reimplementada. Estes
testes existem para que qualquer divergência entre C++/Julia e a referência
Python quebre o build — e não passe despercebida num resultado de busca.

Backends ausentes na máquina são pulados, não falham.
"""

from __future__ import annotations

import pytest

from megasena.backends import obter_backend
from megasena.backends.base import BackendIndisponivel
from megasena.backends.wasm_backend import CppWasmBackend
from megasena.core.rules import RULESET_PADRAO

# "cpp-wasm" é o mesmo kernel C++ compilado para WebAssembly (o motor C++ do
# celular), executado aqui pelo wasmtime.
NATIVOS = ["cpp", "cpp-wasm", "julia"]
TOLERANCIA = 1e-9


def carregar(nome):
    if nome == "cpp-wasm":
        backend = CppWasmBackend()
        if not backend.disponivel():
            pytest.skip(f"kernel WebAssembly indisponível: {backend.diagnostico()}")
        return backend
    try:
        return obter_backend(nome)
    except BackendIndisponivel as exc:
        pytest.skip(f"backend {nome} indisponível: {exc}")


@pytest.fixture(scope="module")
def referencia():
    return obter_backend("python")


@pytest.mark.parametrize("nome", NATIVOS)
@pytest.mark.parametrize("impares", [None, 2, 3, (None, 2), (3, 1)])
def test_enumeracao_identica(referencia, pool, nome, impares):
    nativo = carregar(nome)
    rs = (RULESET_PADRAO.com_impares(*impares) if isinstance(impares, tuple)
          else RULESET_PADRAO.com_impares(impares))

    esperado = referencia.enumerar(pool, top_k=12, rs=rs, coletar_motivos=True)
    obtido = nativo.enumerar(pool, top_k=12, rs=rs, coletar_motivos=True)

    assert obtido.avaliados == esperado.avaliados
    assert obtido.aprovados == esperado.aprovados
    assert obtido.numeros_vistos == esperado.numeros_vistos
    assert obtido.motivos_reprovacao == esperado.motivos_reprovacao

    assert [j.numeros for j in obtido.top] == [j.numeros for j in esperado.top]
    for a, b in zip(esperado.top, obtido.top):
        assert a.score_analise == pytest.approx(b.score_analise, abs=TOLERANCIA)
        assert a.score_regional == pytest.approx(b.score_regional, abs=TOLERANCIA)


@pytest.mark.parametrize("nome", NATIVOS)
def test_exclusao_de_jogos_salvos(referencia, pool, nome):
    nativo = carregar(nome)
    completo = referencia.enumerar(pool, top_k=5)
    excluir = {completo.top[0].numeros}

    esperado = referencia.enumerar(pool, top_k=5, excluir=excluir)
    obtido = nativo.enumerar(pool, top_k=5, excluir=excluir)

    assert excluir.isdisjoint({j.numeros for j in obtido.top})
    assert [j.numeros for j in obtido.top] == [j.numeros for j in esperado.top]
    assert obtido.aprovados == esperado.aprovados


@pytest.mark.parametrize("nome", NATIVOS)
def test_simulacao_tem_taxa_compativel(referencia, nome):
    """RNGs diferem entre linguagens; o que deve bater é a taxa de aprovação."""
    nativo = carregar(nome)
    n = 50_000

    esperado = referencia.simular(n, top_k=5, seed=123)
    obtido = nativo.simular(n, top_k=5, seed=123)

    assert obtido.avaliados == n
    # duas proporções com n=50k: diferença > 1pp indicaria regra divergente
    assert abs(obtido.taxa_aprovacao - esperado.taxa_aprovacao) < 0.01


@pytest.mark.parametrize("nome", NATIVOS)
def test_jogos_retornados_passam_na_validacao_python(pool, nome):
    """Todo jogo aprovado por um backend nativo tem de passar na referência."""
    from megasena.core import validar

    nativo = carregar(nome)
    rs = RULESET_PADRAO.com_impares(2)
    resultado = nativo.enumerar(pool, top_k=20, rs=rs)

    assert resultado.top, "backend nativo não devolveu nenhum jogo"
    for jogo in resultado.top:
        v = validar(jogo.numeros, rs)
        assert v.ok, f"{nome} aprovou jogo reprovado pelo Python: {jogo.numeros} ({v.motivo})"
        assert v.score_regional == pytest.approx(jogo.score_regional, abs=TOLERANCIA)


class TestDeteccaoDeCompilador:
    """O caso real no Windows é um MinGW antigo no PATH: ele existe, mas não
    conhece `-std=c++17`. O diagnóstico precisa dizer isso, não só 'falhou'."""

    def test_versao_vem_de_dumpversion_nao_do_nome_do_pacote(self, monkeypatch):
        from megasena.backends import cpp_backend

        # "GCC-6.3.0-1" no nome do pacote, compilador de fato é 4.9.2
        linha = "g++ (MinGW.org GCC-6.3.0-1) 4.9.2"

        class Proc:
            returncode = 0
            stdout = "4.9.2\n"
            stderr = ""

        monkeypatch.setattr(cpp_backend.subprocess, "run", lambda *a, **k: Proc())
        assert cpp_backend._versao_major("g++", linha) == 4

    def test_versao_cai_para_texto_quando_dumpversion_falha(self, monkeypatch):
        from megasena.backends import cpp_backend

        def explode(*a, **k):
            raise OSError("sem -dumpversion")

        monkeypatch.setattr(cpp_backend.subprocess, "run", explode)
        assert cpp_backend._versao_major("cl", "Compiler Version 19.29.30154") == 19

    def test_compilador_antigo_gera_mensagem_explicita(self, monkeypatch, tmp_path):
        from megasena.backends import cpp_backend
        from megasena.backends.base import BackendIndisponivel

        monkeypatch.setattr(cpp_backend.config, "CPP_BINARY", tmp_path / "kernel")
        monkeypatch.setattr(
            cpp_backend, "compiladores_encontrados",
            lambda: [("g++", "gnu", "g++ (MinGW) 4.9.2")],
        )
        monkeypatch.setattr(cpp_backend, "_versao_major", lambda cc, txt=None: 4)

        with pytest.raises(BackendIndisponivel) as erro:
            cpp_backend.compilar(forcar=True)

        msg = str(erro.value)
        assert "antiga demais" in msg
        assert "C++17" in msg
        assert "motor Python" in msg, "deve tranquilizar: o app funciona sem C++"

    def test_sem_compilador_sugere_instalacao_por_sistema(self, monkeypatch, tmp_path):
        from megasena.backends import cpp_backend
        from megasena.backends.base import BackendIndisponivel

        monkeypatch.setattr(cpp_backend.config, "CPP_BINARY", tmp_path / "kernel")
        monkeypatch.setattr(cpp_backend, "compiladores_encontrados", lambda: [])

        with pytest.raises(BackendIndisponivel) as erro:
            cpp_backend.compilar(forcar=True)

        msg = str(erro.value)
        assert "MSYS2" in msg and "apt install" in msg and "xcode-select" in msg

    def test_megasena_cxx_tem_precedencia_sobre_o_path(self, monkeypatch, tmp_path):
        """Caso real: o PATH tem o MinGW antigo do Amesim. O usuário não deve
        precisar mexer no PATH do sistema — MEGASENA_CXX resolve."""
        from megasena.backends import cpp_backend

        escolhido = tmp_path / "meu-gcc"
        escolhido.write_text("")

        monkeypatch.setattr(cpp_backend.config, "CXX", str(escolhido))
        monkeypatch.setattr(cpp_backend.config, "CXX_LOCAIS_CONHECIDOS", ())
        monkeypatch.setattr(
            cpp_backend.shutil, "which",
            lambda cc: r"C:\Siemens\Amesim\sys\mingw32\bin\g++.exe" if cc == "g++" else None,
        )
        monkeypatch.setattr(cpp_backend, "versao_compilador", lambda cc: "x")

        ordem = [c for c, _, _ in cpp_backend.compiladores_encontrados()]
        assert ordem[0] == str(escolhido), "MEGASENA_CXX precisa vir primeiro"
        assert any("Amesim" in c for c in ordem), "o do PATH continua como alternativa"

    def test_locais_conhecidos_vem_antes_do_path(self, monkeypatch, tmp_path):
        from megasena.backends import cpp_backend

        msys = tmp_path / "g++.exe"
        msys.write_text("")

        monkeypatch.setattr(cpp_backend.config, "CXX", None)
        monkeypatch.setattr(cpp_backend.config, "CXX_LOCAIS_CONHECIDOS", (str(msys),))
        monkeypatch.setattr(
            cpp_backend.shutil, "which",
            lambda cc: r"C:\Siemens\Amesim\sys\mingw32\bin\g++.exe" if cc == "g++" else None,
        )
        monkeypatch.setattr(cpp_backend, "versao_compilador", lambda cc: "x")

        ordem = [c for c, _, _ in cpp_backend.compiladores_encontrados()]
        assert ordem[0] == str(msys)

    def test_nao_repete_o_mesmo_compilador(self, monkeypatch):
        from megasena.backends import cpp_backend

        monkeypatch.setattr(cpp_backend.config, "CXX", None)
        monkeypatch.setattr(cpp_backend.config, "CXX_LOCAIS_CONHECIDOS", ())
        # g++ e c++ costumam ser o mesmo binário
        monkeypatch.setattr(cpp_backend.shutil, "which", lambda cc: "/usr/bin/g++")
        monkeypatch.setattr(cpp_backend, "versao_compilador", lambda cc: "x")

        assert len(cpp_backend.compiladores_encontrados()) == 1

    def test_tenta_o_proximo_compilador_quando_o_primeiro_falha(self, monkeypatch, tmp_path):
        from megasena.backends import cpp_backend

        destino = tmp_path / "kernel"
        monkeypatch.setattr(cpp_backend.config, "CPP_BINARY", destino)
        monkeypatch.setattr(
            cpp_backend, "compiladores_encontrados",
            lambda: [("g++", "gnu", "4.9.2"), ("clang++", "gnu", "15.0.0")],
        )
        monkeypatch.setattr(
            cpp_backend, "_versao_major", lambda cc, txt=None: 4 if cc == "g++" else 15
        )

        chamados = []

        def fake_run(cmd, **kwargs):
            chamados.append(cmd[0])
            destino.write_text("binário")

            class P:
                returncode = 0
                stdout = stderr = ""

            return P()

        monkeypatch.setattr(cpp_backend.subprocess, "run", fake_run)
        assert cpp_backend.compilar(forcar=True) == destino
        assert chamados == ["clang++"], "g++ 4.9 deveria ter sido pulado por versão"


def test_pool_pequeno_nao_quebra(referencia):
    """Pool com exatamente 6 dezenas: uma única combinação."""
    for nome in ["python"] + NATIVOS:
        try:
            backend = obter_backend(nome)
        except BackendIndisponivel:
            continue
        r = backend.enumerar([4, 15, 26, 33, 37, 54], top_k=5)
        assert r.avaliados == 1


@pytest.mark.parametrize("nome", NATIVOS)
@pytest.mark.parametrize("regra", [None, "virada", "12m", "freq", "colunas", "impares", "score"])
def test_paridade_com_uma_opcional(referencia, pool, nome, regra):
    nativo = carregar(nome)
    rs = RULESET_PADRAO.com_opcional(regra, 2 if regra == "impares" else None)

    esperado = referencia.enumerar(pool, top_k=12, rs=rs, coletar_motivos=True)
    obtido = nativo.enumerar(pool, top_k=12, rs=rs, coletar_motivos=True)

    assert obtido.aprovados == esperado.aprovados
    assert obtido.motivos_reprovacao == esperado.motivos_reprovacao
    assert [j.numeros for j in obtido.top] == [j.numeros for j in esperado.top]


@pytest.mark.parametrize("nome", NATIVOS)
def test_paridade_regra_diagonal(referencia, nome):
    nativo = carregar(nome)
    # duas diagonais inteiras (↘ passo 11 e ↙ passo 9) + extras
    pool = [5, 16, 27, 38, 49, 60, 10, 19, 28, 37, 46, 55, 2, 33]
    from megasena.core.rules import RULESET_PETREAS

    esperado = referencia.enumerar(pool, top_k=12, rs=RULESET_PETREAS, coletar_motivos=True)
    obtido = nativo.enumerar(pool, top_k=12, rs=RULESET_PETREAS, coletar_motivos=True)

    assert "diagonal (5+ na mesma diagonal)" in esperado.motivos_reprovacao
    assert obtido.aprovados == esperado.aprovados
    assert obtido.motivos_reprovacao == esperado.motivos_reprovacao


@pytest.mark.parametrize("nome", NATIVOS)
@pytest.mark.parametrize("bonus", [False, True])
def test_paridade_perfil_comum(referencia, nome, bonus):
    from megasena.core.rules import RULESET_PETREAS

    nativo = carregar(nome)
    rs = (RULESET_PETREAS.com_bonus() if bonus else RULESET_PETREAS).com_perfil()
    # 1 a 4 por linha, 7 primos e 4 inéditas: todo limite do perfil reprova algum jogo
    pool = [2, 7, 8, 13, 19, 26, 28, 31, 35, 43, 48, 52, 59, 40]

    esperado = referencia.enumerar(pool, top_k=12, rs=rs, coletar_motivos=True)
    obtido = nativo.enumerar(pool, top_k=12, rs=rs, coletar_motivos=True)

    assert {"faixas ocupadas (perfil comum)", "primos demais (perfil comum)",
            "conjunto Virada"} <= set(esperado.motivos_reprovacao)
    assert obtido.aprovados == esperado.aprovados > 0
    assert obtido.motivos_reprovacao == esperado.motivos_reprovacao
    assert [j.numeros for j in obtido.top] == [j.numeros for j in esperado.top]


@pytest.mark.parametrize("nome", ["python", *NATIVOS])
def test_perfil_neutro_por_padrao(pool, nome):
    """Sem com_perfil, os limites novos não reprovam ninguém."""
    from megasena.core.rules import RULESET_PETREAS

    r = carregar(nome).enumerar([6, 11, 27, 35, 48, 56], rs=RULESET_PETREAS)
    assert r.aprovados == 1   # 6 faixas: fora do perfil comum, dentro das regras


@pytest.mark.parametrize("nome", NATIVOS)
def test_paridade_doze_quadrantes(referencia, nome):
    from megasena.core.rules import RULESET_PETREAS

    nativo = carregar(nome)
    # 1 2 4 5 20 30 cabem em 2 quadrantes (E1 e E2) e passam nas outras regras
    pool = [1, 2, 4, 5, 12, 18, 20, 27, 30, 33, 38, 44, 55, 60]

    esperado = referencia.enumerar(pool, top_k=12, rs=RULESET_PETREAS, coletar_motivos=True)
    obtido = nativo.enumerar(pool, top_k=12, rs=RULESET_PETREAS, coletar_motivos=True)

    assert "12 quadrantes (10+ vazios)" in esperado.motivos_reprovacao
    assert obtido.aprovados == esperado.aprovados > 0
    assert obtido.motivos_reprovacao == esperado.motivos_reprovacao
