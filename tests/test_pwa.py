"""App do celular (PWA): rotas de leitura, arquivos servidos em /app e o site estático."""

from __future__ import annotations

import json
import sqlite3
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("fastapi", reason="fastapi não instalado")
from fastapi.testclient import TestClient  # noqa: E402

from megasena import config  # noqa: E402
from megasena.engine import MegaSenaEngine  # noqa: E402
from megasena.web.api import criar_app  # noqa: E402
from megasena.web.producao import ConfigServidor  # noqa: E402
from megasena import pwa_construir as pc  # noqa: E402

PWA = Path(pc.PWA)
tem_banco = pytest.mark.skipif(not Path(config.ARQUIVO_DB).exists(), reason="sem data/megasena.db")


def _cliente(tmp_path, publico: bool = False) -> TestClient:
    engine = MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")
    return TestClient(criar_app(engine, frequencia_do_banco=False,
                                servidor=ConfigServidor(publico=publico)))


# -- rotas de leitura -----------------------------------------------------------
@tem_banco
def test_resultado_mais_recente_e_por_numero(tmp_path):
    c = _cliente(tmp_path)
    r = c.get("/api/resultado").json()
    assert len(r["dezenas"]) == 6 and r["numero"] >= 1
    assert {x["faixa"] for x in r["rateio"]} <= {"sena", "quina", "quadra"}
    primeiro = c.get("/api/resultado?numero=1").json()
    assert primeiro["numero"] == 1
    assert c.get("/api/resultado?numero=999999").status_code == 404


@tem_banco
def test_banco_resumo(tmp_path):
    b = _cliente(tmp_path).get("/api/banco").json()["banco"]
    assert b["total"] >= b["sorteios_no_ano"] > 0
    assert b["ultimo"] >= b["primeiro"]


@tem_banco
def test_concursos_do_mes_aberto_no_modo_publico(tmp_path):
    c = _cliente(tmp_path, publico=True)
    ultimo = c.get("/api/resultado").json()
    ano, mes = int(ultimo["data"][:4]), int(ultimo["data"][5:7])
    lista = c.get(f"/api/concursos-do-mes?ano={ano}&mes={mes}").json()["concursos"]
    assert ultimo["numero"] in [x["numero"] for x in lista]


@tem_banco
def test_conferir_nao_grava_nada(tmp_path):
    c = _cliente(tmp_path, publico=True)
    ultimo = c.get("/api/resultado").json()
    jogo = {"ano": int(ultimo["data"][:4]), "mes": int(ultimo["data"][5:7]),
            "concurso": ultimo["numero"], "dezenas": ultimo["dezenas"], "valor_pago": 6}
    r = c.post("/api/conferir", json={"jogos": [jogo, {**jogo, "concurso": None}]})
    assert r.status_code == 200
    d = r.json()
    assert d["jogos"][0]["faixas"]["sena"] == 1
    assert d["jogos"][1]["situacao"] != "conferido"
    assert d["total"]["jogos"] == 2
    assert not list(tmp_path.glob("*.db"))


def test_conferir_recusa_jogo_invalido(tmp_path):
    r = _cliente(tmp_path).post("/api/conferir", json={"jogos": [{"ano": 2026, "mes": 1, "dezenas": [1, 2, 3]}]})
    assert r.status_code == 422


def test_validar_no_publico_nao_olha_os_salvos_do_servidor(tmp_path):
    jogo = {"dezenas": [5, 12, 28, 33, 41, 57]}
    assert "salvo" in _cliente(tmp_path).post("/api/validate", json=jogo).json()
    assert "salvo" not in _cliente(tmp_path, publico=True).post("/api/validate", json=jogo).json()


# -- arquivos em /app ------------------------------------------------------------
def test_app_redireciona_e_serve_o_index(tmp_path):
    c = _cliente(tmp_path)
    r = c.get("/app", follow_redirects=False)
    assert r.status_code == 308 and r.headers["location"].endswith("/app/")
    r = c.get("/app/")
    assert r.status_code == 200 and "manifest.webmanifest" in r.text
    assert r.headers["cache-control"] == "no-cache"


def test_manifest_tem_tipo_e_campos_do_pwa(tmp_path):
    r = _cliente(tmp_path).get("/app/manifest.webmanifest")
    assert r.headers["content-type"].startswith("application/manifest+json")
    m = r.json()
    assert m["display"] == "standalone" and m["lang"] == "pt-BR"
    tamanhos = {(i["sizes"], i.get("purpose", "any")) for i in m["icons"]}
    assert ("512x512", "maskable") in tamanhos and ("192x192", "any") in tamanhos
    for icone in m["icons"]:
        assert (PWA / icone["src"]).exists()


def test_service_worker_lista_arquivos_que_existem():
    sw = (PWA / "sw.js").read_text(encoding="utf-8")
    inicio = sw.index("ARQUIVOS_CASCA = [")
    lista = sw[inicio:sw.index("];", inicio)]
    nomes = [n for n in lista.split("'")[1::2] if n != "./"]
    assert nomes
    for nome in nomes:
        assert (PWA / nome).exists(), nome
    for tela in (PWA / "telas").glob("*.js"):
        assert f"telas/{tela.name}" in nomes, f"{tela.name} fora do cache do service worker"


def test_telas_nao_usam_innerhtml_com_texto_cru_de_erro():
    """Mensagens de erro passam por e() antes de ir para o HTML."""
    for arq in (PWA / "telas").glob("*.js"):
        texto = arq.read_text(encoding="utf-8")
        assert "${err.message}" not in texto, arq.name


# -- site estático ---------------------------------------------------------------
def test_fechamento_de_dependencias():
    lock = {"packages": {
        "a": {"depends": ["b_c"]}, "b-c": {"depends": ["d"]}, "d": {"depends": []}, "x": {"depends": []},
    }}
    assert pc.fechamento(lock, ("a",)) == ["a", "b-c", "d"]
    with pytest.raises(pc.ErroConstrucao):
        pc.fechamento(lock, ("nao-existe",))


def test_zip_do_pacote_leva_so_o_que_o_celular_usa():
    with zipfile.ZipFile(__import__("io").BytesIO(pc.zip_do_pacote())) as z:
        nomes = set(z.namelist())
    assert "megasena/web/api.py" in nomes and "megasena/core/rules.py" in nomes
    assert not any(n.startswith(("megasena/ui/", "megasena/web/static/", "megasena/web/pwa/")) for n in nomes)
    assert not any("__pycache__" in n or n.endswith(".pyc") for n in nomes)
    assert pc.zip_do_pacote() == pc.zip_do_pacote()   # mesmo código, mesmo zip


@tem_banco
def test_construir_sem_pyodide(tmp_path):
    saida = tmp_path / "site"
    info = pc.construir(saida, Path(config.ARQUIVO_DB), sem_pyodide=True, log=lambda *_: None)
    assert (saida / "index.html").exists() and (saida / "_headers").exists()
    sw = (saida / "sw.js").read_text(encoding="utf-8")
    assert "__VERSAO__" not in sw and info["versao"] in sw
    versao = json.loads((saida / "motor" / "versao.json").read_text(encoding="utf-8"))
    assert versao["dados"] == ["megasena.db", "historico_oficial.json"]
    assert versao["kernel_cpp"] == "motor/megasena_kernel.wasm"
    assert (saida / versao["kernel_cpp"]).read_bytes()[:4] == b"\0asm"
    hist = json.loads((saida / "motor" / "dados" / "historico_oficial.json").read_text(encoding="utf-8"))
    with sqlite3.connect(saida / "motor" / "dados" / "megasena.db") as con:
        assert con.execute("SELECT COUNT(*) FROM concurso").fetchone()[0] == hist["total"] > 0
    inicio = json.loads((saida / "motor" / "inicio.json").read_text(encoding="utf-8"))["resultado"]
    assert len(inicio["dezenas"]) == 6
    with sqlite3.connect(saida / "motor" / "dados" / "megasena.db") as con:
        assert inicio["numero"] == con.execute("SELECT MAX(numero) FROM concurso").fetchone()[0]
    index = (saida / "index.html").read_text(encoding="utf-8")
    assert "__URL__" not in index
    assert f'content="{pc.URL_PUBLICA}icones/previa.png"' in index
    assert (saida / "icones" / "previa.png").exists()
    # Os jogos salvos e o caderno de quem publica não vão para o site.
    assert not list(saida.rglob("jogos_megasena.json")) and not list(saida.rglob("caderno.db"))


def test_construir_recusa_pasta_perigosa(tmp_path):
    with pytest.raises(pc.ErroConstrucao):
        pc.construir(pc.RAIZ, tmp_path / "x.db", sem_pyodide=True, log=lambda *_: None)


def test_kernel_wasm_esta_em_dia_com_a_fonte_cpp():
    """Quem muda o kernel C++ recompila o WebAssembly: `python run.py pwa wasm`."""
    from megasena import wasm_construir

    assert wasm_construir.situacao() == "ok", (
        "native/wasm/megasena_kernel.wasm está velho ou ausente: rode `python run.py pwa wasm`")


def test_worker_expoe_o_kernel_cpp_e_usa_backend_auto():
    js = (PWA / "motor-worker.js").read_text(encoding="utf-8")
    assert "self.rodarKernelCpp = rodar" in js
    assert '"MEGASENA_BACKEND": "auto"' in js
    py = (PWA.parent.parent / "backends" / "wasm_backend.py").read_text(encoding="utf-8")
    assert '"rodarKernelCpp"' in py   # o nome que o worker expõe é o que o Python procura
