"""Monta o app do celular como site estático (para a Cloudflare Pages).

    python run.py pwa construir              # gera dist-pwa/
    python run.py pwa construir --saida X    # outra pasta

O site sai com tudo de que o celular precisa para calcular sozinho:

    index.html, app.js, telas/ ...   as telas (src/megasena/web/pwa)
    motor/megasena.zip               este pacote Python, sem a GUI nem o site antigo
    motor/dados/                     megasena.db e historico_oficial.json
    motor/megasena_kernel.wasm       o kernel C++ em WebAssembly (python run.py pwa wasm)
    motor/mcp.json                   sorteios e regras para o servidor MCP (web/mcp/)
    pyodide/                         Python para WebAssembly e só os pacotes usados
    r/                               o R para WebAssembly (webR), os pacotes jsonlite e
                                     nortest e native/r/stats_tests.R. Só é baixado
                                     no celular quando a pessoa toca "Conferir com o R"
    _headers                         cabeçalhos para a Cloudflare Pages

O Pyodide vem do npm (núcleo) e do CDN jsDelivr (pacotes), conferidos pelo
sha256 do pyodide-lock.json e guardados em ~/.cache/megasena-pwa para a
próxima vez. Use --pyodide-de PASTA para apontar uma cópia já baixada.

Só usa a biblioteca padrão: roda no build da Cloudflare sem instalar nada.
"""

from __future__ import annotations

import hashlib
import html
import io
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
import urllib.request
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from . import __version__, wasm_construir

PACOTE = Path(__file__).resolve().parent
PWA = PACOTE / "web" / "pwa"
RAIZ = PACOTE.parent.parent

PYODIDE_VERSAO = "314.0.8"
NPM_PYODIDE = "https://registry.npmjs.org/pyodide/-/pyodide-{v}.tgz"
CDN_PYODIDE = "https://cdn.jsdelivr.net/pyodide/v{v}/full/{arquivo}"
NUCLEO_PYODIDE = ("pyodide.js", "pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm",
                  "python_stdlib.zip", "pyodide-lock.json")
# Endereço público, usado na prévia do link (WhatsApp e redes pedem URL completa).
URL_PUBLICA = "https://mega-anylises-app.nossamega.workers.dev/"
PACOTES_INICIO = ("numpy", "fastapi", "pydantic")
PACOTES_DEPOIS = ("scipy",)

# R no navegador (webR), baixado do GitHub e conferido pelo sha256. Os pacotes R vêm
# do repositório oficial do webR, já compilados para WebAssembly.
WEBR_VERSAO = "0.6.1"
URL_WEBR = "https://github.com/r-wasm/webr/releases/download/v{v}/webr-{v}.tar.gz"
SHA_WEBR = "4835b6fe8b7955774a20b97313bb2e64bec28bc2c15ef15a63502be25b9def70"
URL_PACOTE_R = "https://repo.r-wasm.org/bin/emscripten/contrib/4.6/{arquivo}"
PACOTES_R = {   # arquivo -> sha256
    "jsonlite_2.0.0.tgz": "35df0622339690661adc69521caab76a7b54e3a2f39b4b0d53832d2be3ccd5ea",
    "nortest_1.0-4.tgz": "12499387c15e0ff0774e990a5bbcb510a00545c67a60c6481fbd18aae8c65c36",
}
# Do webR só vai o que roda testes de hipótese: sem a página de exemplo, os mapas de
# depuração, as fontes e dados de mapas (gráficos e GIS) nem a ajuda e a documentação.
FORA_DO_WEBR = ("index.html", "repl.", "assets/", ".map", "vfs/usr/share/",
                "/help.", "/html.", "/demo.", "/doc.")

# Partes do pacote que o celular não usa.
FORA_DO_ZIP = ("ui", "web/static", "web/pwa", "web/mcp", "web/contas", "__pycache__")
LIMITE_ARQUIVO = 25 * 1024 * 1024   # limite por arquivo da Cloudflare Pages

CABECALHOS = """\
/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=()
  Cross-Origin-Opener-Policy: same-origin
  Content-Security-Policy: default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self' https://servicebus2.caixa.gov.br https://loteriascaixa-api.herokuapp.com; object-src 'none'; base-uri 'self'; frame-ancestors 'none'

/sw.js
  Cache-Control: no-cache

/index.html
  Cache-Control: no-cache

/motor/versao.json
  Cache-Control: no-cache

/motor/inicio.json
  Cache-Control: no-cache

/pyodide/*
  Cache-Control: public, max-age=31536000, immutable

/r/webr/*
  Cache-Control: public, max-age=31536000, immutable

# O worker do webR (o R em WebAssembly) chama JavaScript por eval: troca a política só
# nele. A página e o resto do site continuam sem 'unsafe-eval'.
/r/webr/webr-worker.js
  ! Content-Security-Policy
  Content-Security-Policy: default-src 'self'; script-src 'self' 'wasm-unsafe-eval' 'unsafe-eval'; connect-src 'self'; object-src 'none'
"""


class ErroConstrucao(RuntimeError):
    pass


def _cache_dir() -> Path:
    base = Path(os.environ.get("MEGASENA_PWA_CACHE", Path.home() / ".cache" / "megasena-pwa"))
    destino = base / PYODIDE_VERSAO
    destino.mkdir(parents=True, exist_ok=True)
    return destino


def _baixar(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "megasena-pwa-build"})
    with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310 (URLs fixas acima)
        return resp.read()


def _sha256(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def _normalizar(nome: str) -> str:
    return nome.lower().replace("_", "-")


def fechamento(lock: dict, nomes: tuple[str, ...]) -> list[str]:
    """Os pacotes pedidos e todas as dependências deles, pelo pyodide-lock.json."""
    pacotes = {_normalizar(k): v for k, v in lock["packages"].items()}
    vistos: list[str] = []

    def visitar(nome: str) -> None:
        nome = _normalizar(nome)
        if nome in vistos:
            return
        if nome not in pacotes:
            raise ErroConstrucao(f"pacote {nome!r} não está no Pyodide {PYODIDE_VERSAO}")
        vistos.append(nome)
        for dep in pacotes[nome].get("depends", []):
            visitar(dep)

    for n in nomes:
        visitar(n)
    return vistos


def _nucleo_pyodide(origem: Path | None, log) -> dict[str, bytes]:
    if origem:
        faltam = [n for n in NUCLEO_PYODIDE if not (origem / n).exists()]
        if faltam:
            raise ErroConstrucao(f"faltam em {origem}: {', '.join(faltam)}")
        return {n: (origem / n).read_bytes() for n in NUCLEO_PYODIDE}
    cache = _cache_dir() / f"pyodide-{PYODIDE_VERSAO}.tgz"
    if not cache.exists():
        log(f"baixando o núcleo do Pyodide {PYODIDE_VERSAO} (npm)…")
        cache.write_bytes(_baixar(NPM_PYODIDE.format(v=PYODIDE_VERSAO)))
    arquivos: dict[str, bytes] = {}
    with tarfile.open(cache, "r:gz") as tar:
        for membro in tar.getmembers():
            nome = membro.name.removeprefix("package/")
            if nome in NUCLEO_PYODIDE and membro.isfile():
                arquivos[nome] = tar.extractfile(membro).read()
    faltam = set(NUCLEO_PYODIDE) - set(arquivos)
    if faltam:
        raise ErroConstrucao(f"o pacote npm do Pyodide veio sem {', '.join(sorted(faltam))}")
    return arquivos


def _conferido(dados: bytes, sha: str, nome: str) -> bytes:
    if _sha256(dados) != sha:
        raise ErroConstrucao(f"sha256 não confere: {nome}")
    return dados


def _arquivo_em_cache(nome: str, url: str, sha: str, log) -> bytes:
    pasta = _cache_dir().parent / f"webr-{WEBR_VERSAO}"
    pasta.mkdir(parents=True, exist_ok=True)
    cache = pasta / nome
    if cache.exists() and _sha256(cache.read_bytes()) == sha:
        return cache.read_bytes()
    log(f"baixando {nome}…")
    dados = _conferido(_baixar(url), sha, nome)
    cache.write_bytes(dados)
    return dados


def copiar_r(destino: Path, log) -> int:
    """webR + pacotes + stats_tests.R em destino/ (a pasta r/ do site). Devolve os bytes."""
    tgz = _arquivo_em_cache(f"webr-{WEBR_VERSAO}.tar.gz", URL_WEBR.format(v=WEBR_VERSAO), SHA_WEBR, log)
    total = 0
    prefixo = f"webr-{WEBR_VERSAO}/"
    with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as tar:
        for membro in tar.getmembers():
            nome = membro.name.removeprefix(prefixo)
            if not membro.isfile() or nome == membro.name or any(x in nome for x in FORA_DO_WEBR):
                continue
            if nome.startswith("/") or ".." in Path(nome).parts:
                raise ErroConstrucao(f"caminho suspeito no pacote do webR: {membro.name}")
            alvo = destino / "webr" / nome
            alvo.parent.mkdir(parents=True, exist_ok=True)
            dados = tar.extractfile(membro).read()
            alvo.write_bytes(dados)
            total += len(dados)
    (destino / "pacotes").mkdir(parents=True, exist_ok=True)
    for arquivo, sha in PACOTES_R.items():
        dados = _arquivo_em_cache(arquivo, URL_PACOTE_R.format(arquivo=arquivo), sha, log)
        (destino / "pacotes" / arquivo).write_bytes(dados)
        total += len(dados)
    script = RAIZ / "native" / "r" / "stats_tests.R"
    shutil.copyfile(script, destino / "stats_tests.R")
    return total + script.stat().st_size


def _roda(lock_pkg: dict, origem: Path | None, log) -> bytes:
    arquivo = lock_pkg["file_name"]
    if origem and (origem / arquivo).exists():
        dados = (origem / arquivo).read_bytes()
    else:
        cache = _cache_dir() / arquivo
        if cache.exists() and _sha256(cache.read_bytes()) == lock_pkg["sha256"]:
            dados = cache.read_bytes()
        else:
            log(f"baixando {arquivo}…")
            dados = _baixar(CDN_PYODIDE.format(v=PYODIDE_VERSAO, arquivo=arquivo))
            cache.write_bytes(dados)
    if _sha256(dados) != lock_pkg["sha256"]:
        raise ErroConstrucao(f"{arquivo}: sha256 não confere com o pyodide-lock.json")
    return dados


def zip_do_pacote() -> bytes:
    """O pacote `megasena` como zip (data fixa: o mesmo código dá o mesmo zip)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for caminho in sorted(PACOTE.rglob("*")):
            rel = caminho.relative_to(PACOTE).as_posix()
            if caminho.is_dir() or caminho.suffix in {".pyc", ".pyo"}:
                continue
            if any(rel == f or rel.startswith(f + "/") or f"/{f}/" in f"/{rel}" for f in FORA_DO_ZIP):
                continue
            info = zipfile.ZipInfo(f"megasena/{rel}", date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, caminho.read_bytes())
    return buf.getvalue()


def dados_do_banco(banco: Path, destino: Path) -> list[str]:
    """Copia o banco de concursos e gera o historico_oficial.json a partir dele.

    Só os concursos vão para o site: jogos salvos e caderno de quem publica, não.
    """
    from .db.store import BancoSorteios

    if not banco.exists():
        raise ErroConstrucao(f"banco não encontrado: {banco}")
    destino.mkdir(parents=True, exist_ok=True)
    alvo = destino / "megasena.db"
    with tempfile.TemporaryDirectory() as tmp:
        copia = Path(tmp) / "megasena.db"
        # backup() lê um banco consistente mesmo com o app aberto.
        # closing(): o "with" do sqlite3 só faz commit, não fecha; no Windows um
        # arquivo aberto impede o TemporaryDirectory de apagar a pasta.
        with closing(sqlite3.connect(banco)) as origem, closing(sqlite3.connect(copia)) as dest:
            origem.backup(dest)
        with closing(sqlite3.connect(copia)) as con:
            con.execute("VACUUM")
        with BancoSorteios(copia) as b:
            if not b.total():
                raise ErroConstrucao("o banco de concursos está vazio")
            b.exportar_historico_json(destino / "historico_oficial.json")
        shutil.copyfile(copia, alvo)
    return ["megasena.db", "historico_oficial.json"]


def dados_do_mcp(banco: Path) -> dict:
    """O que o servidor MCP (web/mcp/) precisa: sorteios, preço e as regras fixas.

    As regras vão no formato do kernel C++, então o assistente de IA, o celular e o PC
    aprovam os mesmos jogos.
    """
    from .core.constants import UNIVERSO
    from .core.historical import VIRADA_NAO_CAIU
    from .core.perfil_comum import LIMITES
    from .core.reasons import ROTULO_CURTO
    from .core.rules import RULESET_PETREAS
    from .core.scoring import payload_nativo
    from .db import ler_resultado, ler_viradas

    edicoes = ler_viradas(banco)
    ineditas = (set(UNIVERSO) - {n for ed in edicoes for n in ed["dezenas"]}
                if edicoes else VIRADA_NAO_CAIU)
    with closing(sqlite3.connect(banco)) as con:
        linhas = con.execute("SELECT numero, data_sorteio, d1, d2, d3, d4, d5, d6"
                             " FROM concurso ORDER BY numero").fetchall()
        preco = con.execute("SELECT valor FROM preco_aposta ORDER BY a_partir_de DESC LIMIT 1").fetchone()[0]
    return {
        "sorteios": [[n, data, "".join(f"{d:02d}" for d in sorted(ds))] for n, data, *ds in linhas],
        "ultimo": ler_resultado(banco),
        "preco": preco,
        "ineditas": sorted(ineditas),
        "perfil": {k: list(v) for k, v in LIMITES.items()},   # core/perfil_comum.py
        "config": payload_nativo(RULESET_PETREAS),
        "motivos": {str(int(k)): v for k, v in ROTULO_CURTO.items()},
    }


def construir(saida: Path, banco: Path, pyodide_de: Path | None = None,
              sem_pyodide: bool = False, log=print, sem_r: bool = False) -> dict:
    saida = Path(saida).resolve()
    if saida == RAIZ or saida in RAIZ.parents or saida == PACOTE:
        raise ErroConstrucao(f"pasta de saída perigosa: {saida}")
    if saida.exists():
        shutil.rmtree(saida)
    saida.mkdir(parents=True)

    log("copiando as telas…")
    shutil.copytree(PWA, saida, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))

    log("empacotando o código Python…")
    motor = saida / "motor"
    motor.mkdir()
    codigo = zip_do_pacote()
    (motor / "megasena.zip").write_bytes(codigo)

    log("copiando o banco de concursos…")
    nomes_dados = dados_do_banco(Path(banco), motor / "dados")
    from .db import ler_resultado

    # O último concurso pronto: a primeira tela não espera o Python carregar.
    (motor / "inicio.json").write_text(json.dumps(
        {"resultado": ler_resultado(motor / "dados" / "megasena.db")}, ensure_ascii=False), encoding="utf-8")

    (motor / "mcp.json").write_text(json.dumps(
        dados_do_mcp(motor / "dados" / "megasena.db"), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    index = saida / "index.html"
    url = os.environ.get("MEGASENA_PWA_URL", URL_PUBLICA).rstrip("/") + "/"
    index.write_text(index.read_text(encoding="utf-8").replace("__URL__", html.escape(url)), encoding="utf-8")

    kernel_cpp = None
    estado = wasm_construir.situacao()
    if estado == "velho":
        raise ErroConstrucao("o kernel C++ mudou e o WebAssembly está velho: rode "
                             "`python run.py pwa wasm` e faça commit de native/wasm/")
    if estado == "ok":
        log("copiando o kernel C++ (WebAssembly)…")
        shutil.copyfile(wasm_construir.WASM, motor / "megasena_kernel.wasm")
        kernel_cpp = "motor/megasena_kernel.wasm"
    else:
        log("aviso: sem native/wasm/megasena_kernel.wasm, o celular calcula só em Python")

    inicio: list[str] = list(PACOTES_INICIO)
    depois: list[str] = list(PACOTES_DEPOIS)
    total_pyodide = 0
    if not sem_pyodide:
        nucleo = _nucleo_pyodide(pyodide_de, log)
        lock = json.loads(nucleo["pyodide-lock.json"])
        pacotes = {_normalizar(k): v for k, v in lock["packages"].items()}
        inicio = fechamento(lock, PACOTES_INICIO)
        depois = [p for p in fechamento(lock, PACOTES_DEPOIS) if p not in inicio]
        pasta = saida / "pyodide"
        pasta.mkdir()
        for nome, dados in nucleo.items():
            (pasta / nome).write_bytes(dados)
            total_pyodide += len(dados)
        for nome in inicio + depois:
            dados = _roda(pacotes[nome], pyodide_de, log)
            (pasta / pacotes[nome]["file_name"]).write_bytes(dados)
            total_pyodide += len(dados)

    total_r = 0
    if not sem_pyodide and not sem_r:
        log(f"copiando o R para o navegador (webR {WEBR_VERSAO})…")
        total_r = copiar_r(saida / "r", log)

    # Versão = hash do que muda o comportamento do app.
    h = hashlib.sha256(codigo)
    h.update((motor / "dados" / "megasena.db").read_bytes())
    if kernel_cpp:
        h.update((saida / kernel_cpp).read_bytes())
    if total_r:
        h.update((saida / "r" / "stats_tests.R").read_bytes())
    for arq in sorted(PWA.rglob("*")):
        if arq.is_file():
            h.update(arq.read_bytes())
    versao = f"{__version__}-{h.hexdigest()[:10]}"

    info = {
        "versao": versao,
        "app": __version__,
        "pyodide": PYODIDE_VERSAO,
        "pacotes_inicio": inicio,
        "pacotes_depois": depois,
        "dados": nomes_dados,
        "kernel_cpp": kernel_cpp,
        "r": ({"webr": WEBR_VERSAO, "pacotes": sorted(PACOTES_R)} if total_r else None),
        "criado": datetime.now().isoformat(timespec="seconds"),
    }
    (motor / "versao.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

    sw = saida / "sw.js"
    sw.write_text(sw.read_text(encoding="utf-8")
                  .replace("__VERSAO__", versao).replace("__PYODIDE__", PYODIDE_VERSAO)
                  .replace("__WEBR__", WEBR_VERSAO), encoding="utf-8")
    (saida / "_headers").write_text(CABECALHOS, encoding="utf-8")

    grandes = [p for p in saida.rglob("*") if p.is_file() and p.stat().st_size > LIMITE_ARQUIVO]
    if grandes:
        raise ErroConstrucao("arquivos acima de 25 MB (limite da Cloudflare Pages): "
                             + ", ".join(str(p.relative_to(saida)) for p in grandes))
    arquivos = [p for p in saida.rglob("*") if p.is_file()]
    info["arquivos"] = len(arquivos)
    info["megabytes"] = round(sum(p.stat().st_size for p in arquivos) / 1048576, 1)
    info["megabytes_pyodide"] = round(total_pyodide / 1048576, 1)
    info["megabytes_r"] = round(total_r / 1048576, 1)
    info["saida"] = str(saida)
    return info


def main(argv: list[str] | None = None) -> int:
    """Também roda sem o resto do app: `PYTHONPATH=src python -m megasena.pwa_construir`."""
    import argparse

    from . import config

    p = argparse.ArgumentParser(prog="pwa construir", description=__doc__.splitlines()[0])
    p.add_argument("--saida", default=str(RAIZ / "dist-pwa"), help="pasta do site (padrão: dist-pwa/)")
    p.add_argument("--banco", default=str(config.ARQUIVO_DB), help="banco de concursos (padrão: data/megasena.db)")
    p.add_argument("--pyodide-de", help="pasta com o Pyodide já baixado (núcleo e .whl)")
    p.add_argument("--sem-pyodide", action="store_true", help="não copia o Pyodide (só para testar as telas)")
    p.add_argument("--sem-r", action="store_true", help="não copia o R (webR) para o navegador")
    a = p.parse_args(argv)
    try:
        info = construir(Path(a.saida), Path(a.banco), Path(a.pyodide_de) if a.pyodide_de else None,
                         a.sem_pyodide, sem_r=a.sem_r)
    except (ErroConstrucao, OSError) as exc:
        print(f"erro: {exc}")
        return 1
    print(f"pronto: {info['saida']}")
    print(f"  versão {info['versao']} · {info['arquivos']} arquivos · {info['megabytes']} MB"
          f" (Pyodide {info['pyodide']}: {info['megabytes_pyodide']} MB;"
          f" R, baixado só sob demanda: {info['megabytes_r']} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
