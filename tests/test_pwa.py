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


def test_versao_nova_recarrega_a_pagina_sem_travar_a_ativacao():
    """Sem recarregar, uma tela nova importaria módulos da versão antiga e daria erro. Com
    `await`, a página esperaria a ativação e a ativação esperaria a página."""
    sw = (PWA / "sw.js").read_text(encoding="utf-8")
    assert "if (trocou) reabrirPaginas();" in sw
    assert "await reabrirPaginas" not in sw


def test_erro_de_tela_abandonada_nao_cobre_a_tela_atual():
    """Trocar de tela com o motor ainda baixando fazia o erro da anterior apagar a nova."""
    app = (PWA / "app.js").read_text(encoding="utf-8")
    trecho = app.split("await mod.render(main, app);")[1].split("main.innerHTML")[0]
    assert "if (minha !== geracao) return;" in trecho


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
    assert versao["r"] is None and not (saida / "r").exists()   # sem Pyodide, sem R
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


def _tgz(arquivos: dict[str, bytes]) -> bytes:
    import io
    import tarfile

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for nome, dados in arquivos.items():
            info = tarfile.TarInfo(nome)
            info.size = len(dados)
            tar.addfile(info, io.BytesIO(dados))
    return buf.getvalue()


def test_copiar_r_leva_so_o_que_roda_os_testes(tmp_path, monkeypatch):
    v = f"webr-{pc.WEBR_VERSAO}/"
    falso = _tgz({v + "webr.mjs": b"m", v + "webr-worker.js": b"w", v + "R.wasm": b"\0asm",
                  v + "R.js.map": b"x", v + "repl.html": b"x", v + "index.html": b"x",
                  v + "vfs/usr/share/proj/proj.db": b"x", v + "vfs/usr/lib/R/doc.data.gz": b"x",
                  v + "vfs/usr/lib/R/library/stats/help.data.gz": b"x",
                  v + "vfs/usr/lib/R/share.data.gz": b"s"})
    monkeypatch.setattr(pc, "_arquivo_em_cache",
                        lambda nome, url, sha, log: falso if nome.startswith("webr-") else b"pacote")
    destino = tmp_path / "r"
    pc.copiar_r(destino, log=lambda *_: None)
    tem = sorted(str(p.relative_to(destino)).replace("\\", "/") for p in destino.rglob("*") if p.is_file())
    assert tem == sorted(["stats_tests.R", "pacotes/jsonlite_2.0.0.tgz", "pacotes/nortest_1.0-4.tgz",
                          "webr/R.wasm", "webr/webr-worker.js", "webr/webr.mjs",
                          "webr/vfs/usr/lib/R/share.data.gz"])
    # O script do celular é o mesmo do PC.
    assert (destino / "stats_tests.R").read_bytes() == (pc.RAIZ / "native" / "r" / "stats_tests.R").read_bytes()


def test_copiar_r_recusa_caminho_suspeito(tmp_path, monkeypatch):
    falso = _tgz({f"webr-{pc.WEBR_VERSAO}/../../fora.js": b"x"})
    monkeypatch.setattr(pc, "_arquivo_em_cache", lambda *a: falso)
    with pytest.raises(pc.ErroConstrucao):
        pc.copiar_r(tmp_path / "r", log=lambda *_: None)


def test_r_baixado_conferido_pelo_sha256(tmp_path, monkeypatch):
    monkeypatch.setenv("MEGASENA_PWA_CACHE", str(tmp_path))
    monkeypatch.setattr(pc, "_baixar", lambda url: b"adulterado")
    with pytest.raises(pc.ErroConstrucao, match="sha256"):
        pc._arquivo_em_cache("jsonlite_2.0.0.tgz", "https://x", pc.PACOTES_R["jsonlite_2.0.0.tgz"],
                             log=lambda *_: None)


def test_r_so_baixa_sob_demanda_e_eval_so_no_worker_do_webr():
    sw = (PWA / "sw.js").read_text(encoding="utf-8")
    assert "rel.startsWith('r/')" in sw and "CACHE_R" in sw
    casca = sw.split("const ARQUIVOS_CASCA")[1].split("];")[0]
    assert "r/" not in casca.replace("r-aparelho.js", "")   # o R não entra na instalação
    blocos = pc.CABECALHOS.split("\n\n")
    geral = next(b for b in blocos if b.startswith("/*"))
    worker = next(b for b in blocos if "/r/webr/webr-worker.js" in b)
    assert "'unsafe-eval'" not in geral
    assert "! Content-Security-Policy" in worker and "'unsafe-eval'" in worker
    js = (PWA / "telas" / "analise.js").read_text(encoding="utf-8")
    assert "import('../r-aparelho.js')" in js   # carregado só quando a pessoa toca o botão


@tem_banco
def test_motor_do_celular_abre_e_gera_jogo_sem_scipy(tmp_path):
    """O app abre só com os PACOTES_INICIO; o SciPy chega depois, por trás.

    Roda o Python do próprio worker com o zip publicado e recusa as
    dependências do projeto que o Pyodide ainda não tem nessa hora. Um `import` de SciPy no
    topo do api.py já tirou o app do ar.
    """
    import re
    import subprocess
    import sys

    worker = (pc.PWA / "motor-worker.js").read_text(encoding="utf-8")
    inicio = re.search(r"const PYTHON_INICIO = `(.*?)`;", worker, re.S).group(1)
    adiadas = json.loads(re.search(r"PRECISA_SCIPY = (\[.*?\]);", worker, re.S).group(1).replace("'", '"'))
    motor, dados = tmp_path / "motor", tmp_path / "dados"
    dados.mkdir()
    with zipfile.ZipFile(__import__("io").BytesIO(pc.zip_do_pacote())) as z:
        z.extractall(motor)
    for nome in ("megasena.db", "historico_oficial.json"):
        (dados / nome).write_bytes((config.ARQUIVO_DB.parent / nome).read_bytes())
    inicio = (inicio.replace('"/dados/megasena.db"', repr(str(dados / "megasena.db")))
              .replace('"/dados"', repr(str(dados))).replace('"/motor"', repr(str(motor)))
              .replace('"/tmp/', f'"{tmp_path.as_posix()}/'))
    codigo = f"""
import sys
FORA = {{"scipy", "pandas", "matplotlib", "openpyxl", "uvicorn", "httpx", "wasmtime"}}
class SoOQueOCelularTem:
    def find_spec(self, nome, caminho=None, alvo=None):
        if nome.split(".")[0] in FORA:
            raise ModuleNotFoundError(f"No module named {{nome!r}}", name=nome)
sys.meta_path.insert(0, SoOQueOCelularTem())
{inicio}
async def conferir():
    jogo = json.dumps({{"dezenas": [4, 15, 26, 33, 37, 54]}})
    pedidos = [("GET", r, "") for r in {[
        "/api/saude", "/api/status", "/api/regras", "/api/matriz", "/api/virada", "/api/probabilidades",
        "/api/roleta", "/api/resultado", "/api/ultimo-concurso", "/api/valor-aposta", "/api/banco"]!r}]
    pedidos += [("POST", "/api/gerar", "{{}}"), ("POST", "/api/validate", jogo),
                ("POST", "/api/quadrantes/sugerir", '{{"quantos": 5}}'), ("POST", "/api/ja-sorteado", jogo)]
    return {{caminho: json.loads(await chamar(m, caminho, corpo)) for m, caminho, corpo in pedidos}}
print("SAIDA" + json.dumps(asyncio.run(conferir())))
"""
    assert not [r for r in adiadas if r in ("/api/gerar", "/api/validate")]
    p = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, cwd=tmp_path)
    assert p.returncode == 0, p.stderr[-1500:]
    respostas = json.loads(p.stdout.split("SAIDA", 1)[1])
    assert {r: s for r, (s, _) in respostas.items() if s != 200} == {}, respostas
