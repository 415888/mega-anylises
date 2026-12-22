"""Monta o app do celular como site estático (para a Cloudflare Pages).

    python run.py pwa construir              # gera dist-pwa/
    python run.py pwa construir --saida X    # outra pasta

O site sai com tudo de que o celular precisa para calcular sozinho:

    index.html, app.js, telas/ ...   as telas (src/megasena/web/pwa)
    motor/megasena.zip               este pacote Python, sem a GUI nem o site antigo
    motor/dados/                     megasena.db e historico_oficial.json
    motor/megasena_kernel.wasm       o kernel C++ em WebAssembly (python run.py pwa wasm)
    pyodide/                         Python para WebAssembly e só os pacotes usados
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
URL_PUBLICA = "https://mega-anylises-app.wendler-engineer.workers.dev/"
PACOTES_INICIO = ("numpy", "fastapi", "pydantic")
PACOTES_DEPOIS = ("scipy",)

# Partes do pacote que o celular não usa.
FORA_DO_ZIP = ("ui", "web/static", "web/pwa", "__pycache__")
LIMITE_ARQUIVO = 25 * 1024 * 1024   # limite por arquivo da Cloudflare Pages

CABECALHOS = """\
/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=()
  Cross-Origin-Opener-Policy: same-origin
  Content-Security-Policy: default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'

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
        with sqlite3.connect(banco) as origem, sqlite3.connect(copia) as dest:
            origem.backup(dest)
        with sqlite3.connect(copia) as con:
            con.execute("VACUUM")
        with BancoSorteios(copia) as b:
            if not b.total():
                raise ErroConstrucao("o banco de concursos está vazio")
            b.exportar_historico_json(destino / "historico_oficial.json")
        shutil.copyfile(copia, alvo)
    return ["megasena.db", "historico_oficial.json"]


def construir(saida: Path, banco: Path, pyodide_de: Path | None = None,
              sem_pyodide: bool = False, log=print) -> dict:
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

    # Versão = hash do que muda o comportamento do app.
    h = hashlib.sha256(codigo)
    h.update((motor / "dados" / "megasena.db").read_bytes())
    if kernel_cpp:
        h.update((saida / kernel_cpp).read_bytes())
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
        "criado": datetime.now().isoformat(timespec="seconds"),
    }
    (motor / "versao.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

    sw = saida / "sw.js"
    sw.write_text(sw.read_text(encoding="utf-8")
                  .replace("__VERSAO__", versao).replace("__PYODIDE__", PYODIDE_VERSAO), encoding="utf-8")
    (saida / "_headers").write_text(CABECALHOS, encoding="utf-8")

    grandes = [p for p in saida.rglob("*") if p.is_file() and p.stat().st_size > LIMITE_ARQUIVO]
    if grandes:
        raise ErroConstrucao("arquivos acima de 25 MB (limite da Cloudflare Pages): "
                             + ", ".join(str(p.relative_to(saida)) for p in grandes))
    arquivos = [p for p in saida.rglob("*") if p.is_file()]
    info["arquivos"] = len(arquivos)
    info["megabytes"] = round(sum(p.stat().st_size for p in arquivos) / 1048576, 1)
    info["megabytes_pyodide"] = round(total_pyodide / 1048576, 1)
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
    a = p.parse_args(argv)
    try:
        info = construir(Path(a.saida), Path(a.banco), Path(a.pyodide_de) if a.pyodide_de else None,
                         a.sem_pyodide)
    except (ErroConstrucao, OSError) as exc:
        print(f"erro: {exc}")
        return 1
    print(f"pronto: {info['saida']}")
    print(f"  versão {info['versao']} · {info['arquivos']} arquivos · {info['megabytes']} MB"
          f" (Pyodide {info['pyodide']}: {info['megabytes_pyodide']} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
