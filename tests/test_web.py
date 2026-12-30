"""API HTTP e importação de planilha.

Pulados automaticamente se FastAPI/openpyxl não estiverem instalados —
o núcleo do projeto não depende deles.
"""

from __future__ import annotations

import json

import pytest

fastapi = pytest.importorskip("fastapi", reason="fastapi não instalado")
from fastapi.testclient import TestClient  # noqa: E402

from megasena.engine import MegaSenaEngine  # noqa: E402
from megasena.web.api import criar_app  # noqa: E402

POOL = [4, 7, 8, 9, 15, 19, 26, 28, 33, 37, 44, 48, 54, 56, 60]
JOGO_VALIDO = [4, 15, 26, 33, 37, 54]


@pytest.fixture
def cliente(tmp_path):
    engine = MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")
    # tabela fixa de 2025: os scores esperados abaixo não mudam com o banco
    return TestClient(criar_app(engine, frequencia_do_banco=False))


# ---------------------------------------------------------------------------
# Metadados
# ---------------------------------------------------------------------------
def test_status_lista_backends(cliente):
    r = cliente.get("/api/status")
    assert r.status_code == 200
    dados = r.json()
    assert dados["backend_atual"] == "python"
    assert any(b["nome"] == "python" and b["disponivel"] for b in dados["backends"])


def test_matriz_tem_60_dezenas_coerentes(cliente):
    dezenas = cliente.get("/api/matriz").json()["dezenas"]
    assert len(dezenas) == 60
    assert [d["n"] for d in dezenas] == list(range(1, 61))

    d7 = next(d for d in dezenas if d["n"] == 7)
    assert d7["primo"] is True
    assert d7["par"] is False
    assert d7["virada"] is True     # 7 pertence ao conjunto Virada

    for d in dezenas:
        assert 1 <= d["x"] <= 10
        assert 1 <= d["y"] <= 6
        assert d["quadrante"] in (1, 2, 3, 4)


def test_ultimo_concurso_vem_do_banco(cliente, tmp_path, monkeypatch):
    from megasena import config
    from megasena.db import BancoSorteios, RegistroConcurso

    caminho = tmp_path / "banco.db"
    with BancoSorteios(caminho) as banco:
        banco.gravar([
            RegistroConcurso(numero=10, data="01/02/2020", dezenas=[1, 2, 3, 4, 5, 6], fonte="teste"),
            RegistroConcurso(numero=11, data="05/02/2020", dezenas=[44, 9, 37, 1, 42, 39], fonte="teste"),
        ])
    monkeypatch.setattr(config, "ARQUIVO_DB", caminho)

    concurso = cliente.get("/api/ultimo-concurso").json()["concurso"]
    assert concurso == {"numero": 11, "data": "2020-02-05", "dezenas": [1, 9, 37, 39, 42, 44]}


def test_ultimo_concurso_sem_banco(cliente, tmp_path, monkeypatch):
    from megasena import config

    ausente = tmp_path / "nao-existe.db"
    monkeypatch.setattr(config, "ARQUIVO_DB", ausente)
    assert cliente.get("/api/ultimo-concurso").json() == {"concurso": None}
    assert not ausente.exists()


def test_index_e_estaticos_servidos(cliente):
    assert cliente.get("/").status_code == 200
    css = cliente.get("/static/app.css")
    assert css.status_code == 200
    assert "--verde" in css.text


def test_index_versiona_estaticos_e_nao_fica_em_cache(cliente):
    import re

    from megasena.web.api import ESTATICOS, versao_estatico

    r = cliente.get("/")
    assert r.headers["cache-control"] == "no-cache"
    for nome in ("app.css", "app.js"):
        versao = versao_estatico(ESTATICOS / nome)
        assert re.fullmatch(r"[0-9a-f]{12}", versao)
        assert f"/static/{nome}?v={versao}" in r.text
    assert 'href="/static/app.css"' not in r.text
    assert 'src="/static/app.js"' not in r.text


def test_estatico_com_versao_atual_e_imutavel(cliente):
    from megasena.web.api import ESTATICOS, versao_estatico

    versao = versao_estatico(ESTATICOS / "app.js")
    r = cliente.get(f"/static/app.js?v={versao}")
    assert r.status_code == 200
    assert "immutable" in r.headers["cache-control"]
    assert "max-age=31536000" in r.headers["cache-control"]


@pytest.mark.parametrize("url", ["/static/app.css", "/static/app.css?v=000000000000"])
def test_estatico_sem_versao_ou_velho_sempre_revalida(cliente, url):
    r = cliente.get(url)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-cache"
    assert "etag" in r.headers
    r2 = cliente.get(url, headers={"If-None-Match": r.headers["etag"]})
    assert r2.status_code == 304


def test_versao_muda_quando_o_arquivo_muda(tmp_path):
    from megasena.web.api import html_versionado, versao_estatico

    css = tmp_path / "app.css"
    css.write_text("a{}")
    v1 = versao_estatico(css)
    css.write_text("a{color:red}")
    v2 = versao_estatico(css)
    assert v1 != v2
    html = html_versionado('<link href="/static/app.css"><script src="/static/x.js">', tmp_path)
    assert f'href="/static/app.css?v={v2}"' in html
    assert 'src="/static/x.js"' in html  # arquivo inexistente fica como está


def test_html_versionado_nao_sai_da_pasta_static(tmp_path):
    from megasena.web.api import html_versionado

    (tmp_path / "static").mkdir()
    (tmp_path / "segredo.txt").write_text("x")
    html = '<link href="/static/../segredo.txt">'
    assert html_versionado(html, tmp_path / "static") == html


def test_rede_de_seguranca_da_cartela():
    """Sem o app.css certo, a cartela continua em 10 colunas e sem traços soltos."""
    from megasena.web.api import ESTATICOS

    html = (ESTATICOS / "index.html").read_text(encoding="utf-8")
    css = (ESTATICOS / "app.css").read_text(encoding="utf-8")
    antes_do_css = html.split('href="/static/app.css"')[0]
    assert "repeat(10" in antes_do_css
    assert ":where(.cartela .traco) { display: none; }" in antes_do_css
    # o app.css precisa reexibir os traços; o app.js usa isso para detectar CSS velho
    bloco_traco = css.split(".traco {", 1)[1].split("}", 1)[0]
    assert "display: block" in bloco_traco


# ---------------------------------------------------------------------------
# Validação
# ---------------------------------------------------------------------------
def test_validate_aprovado(cliente):
    r = cliente.post("/api/validate", json={"dezenas": JOGO_VALIDO})
    assert r.status_code == 200
    dados = r.json()
    assert dados["ok"] is True
    assert dados["codigo"] == 0
    assert dados["score_analise"] == pytest.approx(13.092, abs=1e-3)
    assert sum(dados["padrao"]) == 6


def test_validate_reprovado_traz_codigo(cliente):
    dados = cliente.post("/api/validate", json={"dezenas": [1, 2, 3, 4, 5, 6]}).json()
    assert dados["ok"] is False
    assert dados["codigo"] == 4          # Motivo.PA_CONSECUTIVA
    assert "PA" in dados["motivo"]


@pytest.mark.parametrize(
    "dezenas",
    [
        [1, 1, 3, 4, 5, 6],      # repetida
        [0, 2, 3, 4, 5, 7],      # fora do intervalo
        [1, 2, 3, 4, 5],         # faltando uma
        [1, 2, 3, 4, 5, 6, 7],   # sobrando
    ],
)
def test_validate_rejeita_entrada_malformada(cliente, dezenas):
    assert cliente.post("/api/validate", json={"dezenas": dezenas}).status_code == 422


# ---------------------------------------------------------------------------
# Buscas
# ---------------------------------------------------------------------------
def test_combine_retorna_top_ordenado(cliente):
    dados = cliente.post(
        "/api/combine",
        json={"pool": POOL, "top_k": 10, "impares": 2, "excluir_salvos": False},
    ).json()

    assert dados["avaliados"] == 5005      # C(15,6)
    assert dados["aprovados"] == 1816      # pétreas (com diagonal) + "ímpares = 2"
    scores = [j["score_analise"] for j in dados["top"]]
    assert scores == sorted(scores, reverse=True)
    assert all("perfil" in j and "salvo" in j for j in dados["top"])


def test_combine_rejeita_pool_pequeno(cliente):
    assert cliente.post("/api/combine", json={"pool": [1, 2, 3]}).status_code == 422


def test_diagnose_explica_pool_travado(cliente):
    dados = cliente.post(
        "/api/diagnose", json={"pool": list(range(1, 11))}
    ).json()

    assert dados["aprovados"] == 0
    assert len(dados["numeros_inuteis"]) == 10
    assert dados["motivos"], "deveria listar os motivos de reprovação"
    assert not any("PADRÃO" in s for s in dados["sugestoes"])


def test_simulate(cliente):
    dados = cliente.post("/api/simulate", json={"n": 5000, "top_k": 3, "seed": 1}).json()
    assert dados["avaliados"] == 5000
    assert 0 <= dados["aprovados"] <= 5000
    assert len(dados["top"]) <= 3


def test_troca_de_backend_invalido(cliente):
    assert cliente.post("/api/backend", json={"nome": "cobol"}).status_code == 400


# ---------------------------------------------------------------------------
# Jogos salvos
# ---------------------------------------------------------------------------
def test_ciclo_salvar_listar(cliente):
    assert cliente.get("/api/jogos").json()["total"] == 0

    r = cliente.post("/api/jogos", json={"jogos": [JOGO_VALIDO], "origem": "teste"})
    assert r.json()["salvos"] == 1

    listagem = cliente.get("/api/jogos").json()
    assert listagem["total"] == 1
    assert listagem["jogos"][0]["numeros"] == JOGO_VALIDO

    # duplicado não entra
    repetido = cliente.post("/api/jogos", json={"jogos": [JOGO_VALIDO]}).json()
    assert repetido["salvos"] == 0
    assert repetido["recusados"]


def test_ciclo_salvar_remover(cliente):
    r = cliente.post("/api/jogos", json={"jogos": [JOGO_VALIDO], "origem": "teste"})
    assert r.json()["salvos"] == 1

    jogo_id = cliente.get("/api/jogos").json()["jogos"][0]["id"]

    removido = cliente.delete(f"/api/jogos/{jogo_id}")
    assert removido.status_code == 200
    assert removido.json()["removido"] == jogo_id

    assert cliente.get("/api/jogos").json()["total"] == 0


def test_remover_jogo_inexistente(cliente):
    assert cliente.delete("/api/jogos/999").status_code == 404


def test_excluir_varios_jogos(cliente):
    top = cliente.post("/api/combine", json={"pool": POOL, "top_k": 4}).json()["top"]
    cliente.post("/api/jogos", json={"jogos": [j["numeros"] for j in top]})
    antes = cliente.get("/api/jogos").json()["jogos"]
    assert len(antes) >= 3
    fica, *saem = [j["id"] for j in antes]

    r = cliente.post("/api/jogos/excluir", json={"ids": [*saem, saem[0], 999]}).json()
    assert r == {"removidos": sorted(saem), "nao_encontrados": [999], "total": 1}
    assert [j["id"] for j in cliente.get("/api/jogos").json()["jogos"]] == [fica]


def test_excluir_varios_sem_ids_nao_apaga_nada(cliente):
    cliente.post("/api/jogos", json={"jogos": [JOGO_VALIDO]})
    assert cliente.post("/api/jogos/excluir", json={"ids": []}).status_code == 422
    assert cliente.get("/api/jogos").json()["total"] == 1


def test_nao_salva_jogo_reprovado(cliente):
    r = cliente.post("/api/jogos", json={"jogos": [[1, 2, 3, 4, 5, 6]]}).json()
    assert r["salvos"] == 0
    assert "não aprovado" in r["recusados"][0]["motivo"].lower()


def test_combine_exclui_salvos(cliente):
    cliente.post("/api/jogos", json={"jogos": [JOGO_VALIDO]})
    dados = cliente.post(
        "/api/combine",
        json={"pool": POOL, "top_k": 5, "impares_puros": 2, "excluir_salvos": True},  # nome antigo ainda aceito
    ).json()
    assert JOGO_VALIDO not in [j["numeros"] for j in dados["top"]]


# ---------------------------------------------------------------------------
# Análise e probabilidades
# ---------------------------------------------------------------------------
def test_analyze_simulado(cliente):
    dados = cliente.get("/api/analyze?fonte=simulado&n_simulado=300&usar_r=false").json()
    assert dados["total_sorteios"] == 300
    assert len(dados["frequencias"]) == 60
    assert len(dados["matriz_pares"]) == 60
    assert 0 <= dados["estatisticas"]["chi2_p"] <= 1


def test_analyze_salvos_insuficientes(cliente):
    assert cliente.get("/api/analyze?fonte=salvos").status_code == 400


def test_probabilidades_somam_um(cliente):
    faixas = cliente.get("/api/probabilidades").json()["faixas"]
    assert sum(f["probabilidade"] for f in faixas) == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Importação de planilha
# ---------------------------------------------------------------------------
openpyxl = pytest.importorskip("openpyxl", reason="openpyxl não instalado")


def _planilha_falsa(caminho, linhas, linha_hdr=1, col=1, titulo="2022"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = titulo
    ws.cell(linha_hdr, col, "Concurso")
    ws.cell(linha_hdr, col + 1, "Datas do Sorteio")
    for i, (concurso, data, dezenas) in enumerate(linhas, start=linha_hdr + 1):
        ws.cell(i, col, concurso)
        ws.cell(i, col + 1, data)
        for k, d in enumerate(dezenas):
            ws.cell(i, col + 2 + k, d)
    wb.save(caminho)
    return caminho


def test_importa_planilha_simples(tmp_path):
    from megasena.core.importers import importar_planilha

    caminho = _planilha_falsa(
        tmp_path / "p.xlsx",
        [
            (2441, "05/01/2022", [9, 41, 42, 46, 47, 54]),
            (2442, "08/01/2022", [2, 7, 9, 25, 41, 49]),
        ],
    )
    r = importar_planilha(caminho)
    assert r.total == 2
    assert r.intervalo == (2441, 2442)
    assert r.sorteios[0].dezenas == [9, 41, 42, 46, 47, 54]   # já ordenado


def test_importa_com_cabecalho_deslocado(tmp_path):
    """O cabeçalho aparece em posições diferentes conforme o ano."""
    from megasena.core.importers import importar_planilha

    caminho = _planilha_falsa(
        tmp_path / "p.xlsx",
        [(2671, "04/01/2024", [16, 19, 43, 53, 57, 58])],
        linha_hdr=6,
        col=2,
    )
    assert importar_planilha(caminho).total == 1


def test_importa_descarta_linhas_invalidas(tmp_path):
    from megasena.core.importers import importar_planilha

    caminho = _planilha_falsa(
        tmp_path / "p.xlsx",
        [
            (2441, "05/01/2022", [9, 41, 42, 46, 47, 54]),   # válida
            (2442, "08/01/2022", [9, 9, 42, 46, 47, 54]),    # repetida
            (2443, "12/01/2022", [9, 41, 42, 46, 47, 99]),   # fora do intervalo
            (2444, "15/01/2022", [9, 41, 42, None, 47, 54]), # vazia
        ],
    )
    r = importar_planilha(caminho)
    assert r.total == 1
    assert r.linhas_descartadas == 3


def test_aba_sem_cabecalho_e_ignorada(tmp_path):
    from megasena.core.importers import importar_planilha

    wb = openpyxl.Workbook()
    wb.active.title = "Análise"
    wb.active["B4"] = "Mais frequentes"
    wb.save(tmp_path / "p.xlsx")

    r = importar_planilha(tmp_path / "p.xlsx")
    assert r.total == 0
    assert "Análise" in r.abas_ignoradas


def test_historico_salva_e_recarrega(tmp_path):
    from megasena.core.importers import (
        carregar_historico,
        historico_disponivel,
        importar_planilha,
        salvar_historico,
    )

    caminho = _planilha_falsa(
        tmp_path / "p.xlsx",
        [(2441, "05/01/2022", [9, 41, 42, 46, 47, 54])],
    )
    r = importar_planilha(caminho)
    destino = salvar_historico(r, tmp_path / "hist.json")

    assert carregar_historico(destino) == [[9, 41, 42, 46, 47, 54]]
    meta = historico_disponivel(destino)
    assert meta["total"] == 1
    assert meta["concurso_inicial"] == 2441


def test_carregar_historico_ignora_json_de_jogos(tmp_path):
    """Um jogos_megasena.json não deve ser confundido com histórico oficial."""
    from megasena.core.importers import carregar_historico

    caminho = tmp_path / "jogos.json"
    caminho.write_text(json.dumps([{"id": 1, "numeros": [1, 2, 3, 4, 5, 6]}]))
    assert carregar_historico(caminho) == []


def test_importacao_nao_e_quadratica(tmp_path):
    """Regressão: `ws.cell()` em workbook read_only reprocessa o XML a cada
    acesso, tornando a leitura quadrática — 200 linhas passavam de 90s.
    O leitor deve percorrer cada aba uma única vez."""
    import time

    linhas = [
        (2400 + i, f"{(i % 28) + 1:02d}/01/2022", sorted(((i * 7 + k * 11) % 60) + 1 for k in range(6)))
        for i in range(220)
    ]
    # remove as que dariam dezenas repetidas pela aritmética modular
    linhas = [ln for ln in linhas if len(set(ln[2])) == 6]

    caminho = _planilha_falsa(tmp_path / "grande.xlsx", linhas)

    from megasena.core.importers import importar_planilha

    inicio = time.perf_counter()
    r = importar_planilha(caminho)
    decorrido = time.perf_counter() - inicio

    assert r.total == len(linhas)
    assert decorrido < 10, f"importação levou {decorrido:.1f}s — leitura voltou a ser quadrática?"


def test_analyzer_le_planilha_direto(tmp_path):
    from megasena.analysis import MegaSenaAnalyzer

    caminho = _planilha_falsa(
        tmp_path / "p.xlsx",
        [
            (2441, "05/01/2022", [9, 41, 42, 46, 47, 54]),
            (2442, "08/01/2022", [2, 7, 9, 25, 41, 49]),
        ],
    )
    assert len(MegaSenaAnalyzer.de_arquivo(caminho).sorteios) == 2


def test_api_importar_grava_no_banco_sql(tmp_path, monkeypatch, cliente):
    from megasena import config

    pasta = tmp_path / "planilhas"
    pasta.mkdir()
    _planilha_falsa(pasta / "a.xlsx", [(2441, "05/01/2022", [9, 41, 42, 46, 47, 54])])
    _planilha_falsa(pasta / "b.xlsx", [(2956, "03/01/2026", [1, 2, 3, 4, 5, 6])], titulo="2026")
    monkeypatch.setattr(config, "PLANILHAS_DIR", pasta)
    monkeypatch.setattr(config, "ARQUIVO_DB", tmp_path / "m.db")
    monkeypatch.setattr(config, "ARQUIVO_HISTORICO", tmp_path / "hist.json")

    r = cliente.post("/api/importar", json={})
    assert r.status_code == 200, r.text
    dados = r.json()
    assert dados["total"] == 2 and dados["concurso_final"] == 2956
    assert (tmp_path / "m.db").exists()


# -- filtro de período na análise --------------------------------------------
def _historico_por_ano(caminho):
    """Histórico falso: 10 sorteios em 2024 e 8 em 2025, um por semana."""
    import json
    import random
    from datetime import date, timedelta

    rng = random.Random(7)
    sorteios = []
    concurso = 2700
    for ano, qtd in ((2024, 10), (2025, 8)):
        dia = date(ano, 1, 1)
        for _ in range(qtd):
            sorteios.append({
                "concurso": concurso,
                "data": dia.strftime("%d/%m/%Y"),
                "dezenas": sorted(rng.sample(range(1, 61), 6)),
                "fonte": "teste",
            })
            concurso += 1
            dia += timedelta(days=7)
    # um sorteio em 31/12 confirma que o último dia do ano entra
    sorteios.append({"concurso": concurso, "data": "31/12/2025",
                     "dezenas": [1, 2, 3, 4, 5, 6], "fonte": "teste"})
    caminho.write_text(json.dumps({
        "tipo": "historico_oficial", "total": len(sorteios),
        "concurso_inicial": 2700, "concurso_final": concurso,
        "importado_em": "hoje", "por_aba": {}, "sorteios": sorteios,
    }), encoding="utf-8")


@pytest.fixture
def historico_anos(tmp_path, monkeypatch):
    from megasena import config

    caminho = tmp_path / "hist.json"
    _historico_por_ano(caminho)
    monkeypatch.setattr(config, "ARQUIVO_HISTORICO", caminho)
    return caminho


def test_status_lista_anos_do_historico(cliente, historico_anos):
    anos = cliente.get("/api/status").json()["historico"]["anos"]
    assert anos == [{"ano": 2024, "sorteios": 10}, {"ano": 2025, "sorteios": 9}]


def test_analyze_sem_filtro_usa_tudo(cliente, historico_anos):
    r = cliente.get("/api/analyze?fonte=historico&usar_r=false").json()
    assert r["total_sorteios"] == 19 and r["periodo"] is None


def test_analyze_filtra_ano_de_janeiro_a_dezembro(cliente, historico_anos):
    r = cliente.get("/api/analyze?fonte=historico&usar_r=false&ano=2025")
    assert r.status_code == 200, r.text
    dados = r.json()
    assert dados["total_sorteios"] == 9
    assert dados["periodo"]["data_inicial"] == "2025-01-01"
    assert dados["periodo"]["data_final"] == "2025-12-31"
    assert dados["periodo"]["ultimo_sorteio"] == "31/12/2025"
    assert dados["periodo"]["concurso_inicial"] == 2710
    assert "2025" in dados["fonte"]


def test_analyze_traz_molduras_do_recorte(cliente, historico_anos):
    tudo = cliente.get("/api/analyze?fonte=historico&usar_r=false").json()
    ano = cliente.get("/api/analyze?fonte=historico&usar_r=false&ano=2025").json()
    for r in (tudo, ano):
        m = r["molduras"]
        assert m["concursos"] == r["total_sorteios"]
        assert sum(x["saiu"] for x in m["quadrantes"]) == 6 * r["total_sorteios"]
        assert len(m["padroes"]) == 28
    assert ano["molduras"]["concursos"] < tudo["molduras"]["concursos"]


def test_analyze_traz_padroes_do_ano(cliente, historico_anos):
    dados = cliente.get("/api/analyze?fonte=historico&usar_r=false&ano=2025").json()
    grupos = dados["padroes_grupos"]
    assert len(grupos) == 28
    assert sum(g["qtd"] for g in grupos) == 9
    assert all(sum(g["padrao"]) == 6 for g in grupos)
    qtds = [g["qtd"] for g in grupos]
    assert qtds == sorted(qtds, reverse=True)
    assert abs(sum(g["pct_acaso"] for g in grupos) - 1) < 1e-12


def test_analyze_periodo_personalizado(cliente, historico_anos):
    r = cliente.get(
        "/api/analyze?fonte=historico&usar_r=false"
        "&data_inicial=2024-01-01&data_final=2024-02-05"
    ).json()
    # 01/01 a 05/02/2024: semanas 0..5 → 6 sorteios
    assert r["total_sorteios"] == 6


def test_analyze_periodo_com_poucos_sorteios(cliente, historico_anos):
    r = cliente.get("/api/analyze?fonte=historico&ano=2019")
    assert r.status_code == 400 and "0 sorteio" in r.json()["detail"]


def test_analyze_periodo_invertido(cliente, historico_anos):
    r = cliente.get(
        "/api/analyze?fonte=historico&data_inicial=2025-05-01&data_final=2025-01-01"
    )
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# Alerta de jogo já sorteado
# ---------------------------------------------------------------------------
def _banco_teste(tmp_path):
    from megasena.db import BancoSorteios, RegistroConcurso

    caminho = tmp_path / "banco.db"
    with BancoSorteios(caminho) as banco:
        banco.gravar([
            RegistroConcurso(numero=2550, data="31/12/2022", dezenas=[4, 5, 10, 34, 58, 59], fonte="teste"),
            RegistroConcurso(numero=2600, data="10/05/2023", dezenas=[4, 5, 10, 34, 58, 1], fonte="teste"),
            RegistroConcurso(numero=2700, data="02/03/2024", dezenas=[4, 5, 10, 34, 20, 21], fonte="teste"),
            RegistroConcurso(numero=2800, data="07/09/2024", dezenas=[4, 5, 40, 41, 42, 43], fonte="teste"),
        ])
    return caminho


def test_ja_sorteado_sequencia_completa_com_ano(cliente, tmp_path, monkeypatch):
    from megasena import config

    monkeypatch.setattr(config, "ARQUIVO_DB", _banco_teste(tmp_path))
    r = cliente.post("/api/ja-sorteado", json={"dezenas": [59, 58, 34, 10, 5, 4]}).json()

    assert r["total_concursos"] == 4
    assert r["completos"] == [{
        "numero": 2550, "data": "2022-12-31", "ano": 2022,
        "dezenas": [4, 5, 10, 34, 58, 59], "acertos": [4, 5, 10, 34, 58, 59],
    }]
    assert r["contagem"] == {"sena": 1, "quina": 1, "quadra": 1}
    assert [c["numero"] for c in r["parciais"]] == [2600, 2700]   # quina antes da quadra
    assert r["parciais"][0]["ano"] == 2023


def test_ja_sorteado_selecao_maior_contem_concurso(cliente, tmp_path, monkeypatch):
    from megasena import config

    monkeypatch.setattr(config, "ARQUIVO_DB", _banco_teste(tmp_path))
    r = cliente.post("/api/ja-sorteado",
                     json={"dezenas": [4, 5, 10, 34, 58, 59, 1, 30]}).json()
    assert {c["numero"] for c in r["completos"]} == {2550, 2600}


def test_ja_sorteado_sem_coincidencia_e_sem_banco(cliente, tmp_path, monkeypatch):
    from megasena import config

    monkeypatch.setattr(config, "ARQUIVO_DB", _banco_teste(tmp_path))
    r = cliente.post("/api/ja-sorteado", json={"dezenas": [11, 12, 13, 14, 15, 16]}).json()
    assert r["completos"] == [] and r["parciais"] == []

    ausente = tmp_path / "nao-existe.db"
    monkeypatch.setattr(config, "ARQUIVO_DB", ausente)
    r = cliente.post("/api/ja-sorteado", json={"dezenas": [4, 5, 10, 34, 58, 59]}).json()
    assert r["total_concursos"] == 0 and r["completos"] == []
    assert not ausente.exists()


def test_ja_sorteado_rejeita_dezena_invalida(cliente):
    assert cliente.post("/api/ja-sorteado", json={"dezenas": [0, 5, 10, 34, 58, 59]}).status_code == 422


def test_regras_lista_petreas_e_opcionais(cliente):
    dados = cliente.get("/api/regras").json()
    assert [r["numero"] for r in dados["petreas"]] == [1, 2, 3, 4, 9, 11, 13, 14]
    assert {r["id"] for r in dados["opcionais"]} == {
        "virada", "12m", "freq", "colunas", "impares", "score"
    }


def test_duas_opcionais_ao_mesmo_tempo_da_422(cliente):
    r = cliente.post(
        "/api/validate",
        json={"dezenas": JOGO_VALIDO, "regra_opcional": "virada", "impares": 2},
    )
    assert r.status_code == 422


def test_quadra_antiga_deixa_no_maximo_uma_das_que_faltam(cliente, tmp_path, monkeypatch):
    from megasena import config

    monkeypatch.setattr(config, "ARQUIVO_DB", _banco_teste(tmp_path))
    # 4 dezenas da quadra do 2700 (faltam 20 e 21): nenhuma bloqueada ainda
    r = cliente.post("/api/ja-sorteado", json={"dezenas": [4, 5, 10, 34]}).json()
    quadra = next(c for c in r["restritas"] if c["numero"] == 2700)
    assert quadra == {"numero": 2700, "ano": 2024, "faltam": [20, 21], "faixa": "quadra"}
    assert 20 not in r["bloqueadas"] and 21 not in r["bloqueadas"]

    # escolheu a 20: agora a 21 fecharia o 2700 inteiro e fica bloqueada
    r = cliente.post("/api/ja-sorteado", json={"dezenas": [4, 5, 10, 34, 20]}).json()
    assert 21 in r["bloqueadas"]


def test_frequencia_das_que_faltam_no_mes_e_no_ano(cliente, tmp_path, monkeypatch):
    from megasena import config

    monkeypatch.setattr(config, "ARQUIVO_DB", _banco_teste(tmp_path))
    r = cliente.post("/api/ja-sorteado", json={"dezenas": [4, 5, 40, 41]}).json()
    freq = r["frequencia"]
    # referência = mês e ano do último concurso do banco (2800, 07/09/2024)
    assert freq["referencia"] == {"mes": "2024-09", "ano": 2024,
                                  "sorteios_mes": 1, "sorteios_ano": 2}
    por_dezena = {d["dezena"]: d for d in freq["dezenas"]}
    assert por_dezena[42] == {"dezena": 42, "mes": 1, "ano": 1, "total": 1}
    assert por_dezena[43] == {"dezena": 43, "mes": 1, "ano": 1, "total": 1}


# ---------------------------------------------------------------------------
# Bayes com MCMC (etapa 7)
# ---------------------------------------------------------------------------
@pytest.fixture
def banco_honesto(tmp_path, monkeypatch):
    import numpy as np

    from megasena import config
    from megasena.db import BancoSorteios, RegistroConcurso

    rng = np.random.default_rng(8)
    caminho = tmp_path / "bayes.db"
    with BancoSorteios(caminho) as banco:
        banco.gravar([
            RegistroConcurso(numero=i, data=f"20{10 + i // 300:02d}-01-01",
                             dezenas=sorted((rng.choice(60, 6, replace=False) + 1).tolist()),
                             fonte="teste")
            for i in range(1, 401)
        ])
    monkeypatch.setattr(config, "ARQUIVO_DB", caminho)
    return caminho


def test_bayes_responde_com_as_tres_analises(cliente, banco_honesto):
    r = cliente.get("/api/bayes?preditiva=20&impares=3&primos=2")
    assert r.status_code == 200
    dados = r.json()
    post = dados["posteriori"]
    assert post["concursos"] == 400 and len(post["dezenas"]) == 60
    assert post["destaque"]["dezena"] == 26
    assert {d["nome"] for d in post["diagnosticos"]} >= {"θ da dezena 26"}
    assert dados["fator_bayes"]["hierarquico"]["leitura"]
    assert dados["jogos"]["regra_impares"] == 3
    assert set(dados["jogos"]["mcmc"]["padroes"]) <= {"1-3-2", "2-2-2"}


@pytest.mark.parametrize("consulta", ["impares=7", "primos=4", "impares=0&primos=3"])
def test_bayes_recusa_regras_invalidas(cliente, banco_honesto, consulta):
    assert cliente.get(f"/api/bayes?preditiva=0&{consulta}").status_code == 422


def test_markov_responde_com_formula_validacao_e_proximo(cliente, banco_honesto):
    r = cliente.get("/api/markov?simulacoes=50")
    assert r.status_code == 200
    dados = r.json()
    assert len(dados["formula"]) == 6 and dados["validacao"]["jogos"] == 300
    assert dados["proximo"]["concurso"] == 401
    assert cliente.get("/api/markov?simulacoes=1").status_code == 422
