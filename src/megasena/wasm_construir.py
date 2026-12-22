"""Compila o kernel C++ para WebAssembly (o motor C++ do app no celular).

    python run.py pwa wasm                      # baixa o wasi-sdk se preciso
    python run.py pwa wasm --wasi-sdk PASTA     # usa um wasi-sdk já instalado

Gera `native/wasm/megasena_kernel.wasm` a partir de
`native/cpp/megasena_kernel.cpp`, mais `megasena_kernel.json` com o sha256 da
fonte. O .wasm vai no repositório: o build da Cloudflare só copia o arquivo,
sem precisar de compilador. O `pwa construir` recusa um .wasm velho (fonte
mudou e ninguém recompilou), e os testes de paridade conferem o .wasm contra
a referência Python.

O wasi-sdk (clang + libc++ para WASI) vem das versões oficiais no GitHub e
fica em ~/.cache/megasena-pwa/wasi-sdk-<versão>. Também vale WASI_SDK_PATH.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import platform
import subprocess
import tarfile
from pathlib import Path

PACOTE = Path(__file__).resolve().parent
RAIZ = PACOTE.parent.parent
FONTE = RAIZ / "native" / "cpp" / "megasena_kernel.cpp"
PASTA_WASM = RAIZ / "native" / "wasm"
WASM = PASTA_WASM / "megasena_kernel.wasm"
INFO = PASTA_WASM / "megasena_kernel.json"

WASI_SDK = "27"
URL_WASI_SDK = ("https://github.com/WebAssembly/wasi-sdk/releases/download/"
                "wasi-sdk-{v}/wasi-sdk-{v}.0-{arq}-{so}.tar.gz")
OPCOES = ["--target=wasm32-wasip1", "-std=c++17", "-O3", "-fno-exceptions", "-flto",
          "-Wl,--lto-O3", "-Wl,--strip-all"]


class ErroWasm(RuntimeError):
    pass


def sha_fonte() -> str:
    # Fim de linha normalizado: no Windows o Git entrega o .cpp com CRLF, e o
    # hash dos bytes crus marcaria o .wasm como velho sem a fonte ter mudado.
    return hashlib.sha256(FONTE.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def situacao() -> str:
    """'ok', 'ausente' ou 'velho' (a fonte C++ mudou depois da compilação)."""
    if not WASM.exists() or not INFO.exists():
        return "ausente"
    info = json.loads(INFO.read_text(encoding="utf-8"))
    return "ok" if info.get("fonte_sha256") == sha_fonte() else "velho"


def _pasta_cache() -> Path:
    base = Path(os.environ.get("MEGASENA_PWA_CACHE", Path.home() / ".cache" / "megasena-pwa"))
    base.mkdir(parents=True, exist_ok=True)
    return base


def _baixar_wasi_sdk(log) -> Path:
    so = {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}.get(platform.system())
    arq = {"x86_64": "x86_64", "amd64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}.get(
        platform.machine().lower())
    if not so or not arq:
        raise ErroWasm(f"sem wasi-sdk pronto para {platform.system()} {platform.machine()}: "
                       "instale e passe --wasi-sdk PASTA")
    destino = _pasta_cache() / f"wasi-sdk-{WASI_SDK}.0-{arq}-{so}"
    if (destino / "bin").exists():
        return destino
    import urllib.request

    url = URL_WASI_SDK.format(v=WASI_SDK, arq=arq, so=so)
    log(f"baixando o wasi-sdk {WASI_SDK} (~120 MB, só na primeira vez)…")
    req = urllib.request.Request(url, headers={"User-Agent": "megasena-pwa-build"})
    with urllib.request.urlopen(req, timeout=600) as resp:  # noqa: S310 (URL fixa acima)
        dados = resp.read()
    with tarfile.open(fileobj=io.BytesIO(dados), mode="r:gz") as tar:
        try:
            tar.extractall(destino.parent, filter="data")
        except TypeError:  # Python sem o filtro de extração (antes de 3.11.4)
            tar.extractall(destino.parent)  # noqa: S202 (pacote oficial, URL fixa)
    if not (destino / "bin").exists():
        raise ErroWasm(f"o pacote do wasi-sdk não tem a pasta esperada: {destino}")
    return destino


def compilar(wasi_sdk: Path | None = None, log=print) -> dict:
    pasta = Path(wasi_sdk or os.environ.get("WASI_SDK_PATH") or _baixar_wasi_sdk(log))
    clang = pasta / "bin" / ("clang++.exe" if os.name == "nt" else "clang++")
    if not clang.exists():
        raise ErroWasm(f"não achei {clang}")
    PASTA_WASM.mkdir(parents=True, exist_ok=True)
    log("compilando o kernel C++ para WebAssembly…")
    proc = subprocess.run([str(clang), *OPCOES, "-o", str(WASM), str(FONTE)],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise ErroWasm(f"a compilação falhou:\n{proc.stderr.strip()}")
    versao = subprocess.run([str(clang), "--version"], capture_output=True, text=True).stdout
    info = {
        "fonte": FONTE.relative_to(RAIZ).as_posix(),
        "fonte_sha256": sha_fonte(),
        "wasm_sha256": hashlib.sha256(WASM.read_bytes()).hexdigest(),
        "bytes": WASM.stat().st_size,
        "compilador": versao.splitlines()[0] if versao else str(clang),
        "opcoes": OPCOES,
    }
    INFO.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return info


def main(argv: list[str] | None = None) -> int:
    import argparse

    p = argparse.ArgumentParser(prog="pwa wasm", description=__doc__.splitlines()[0])
    p.add_argument("--wasi-sdk", help="pasta de um wasi-sdk já instalado (padrão: baixa)")
    a = p.parse_args(argv)
    try:
        info = compilar(Path(a.wasi_sdk) if a.wasi_sdk else None)
    except (ErroWasm, OSError) as exc:
        print(f"erro: {exc}")
        return 1
    print(f"pronto: {WASM.relative_to(RAIZ)} ({info['bytes'] / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
