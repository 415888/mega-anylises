"""Backend C++ — enumeração combinatória de alta performance.

Compila `native/cpp/megasena_kernel.cpp` sob demanda com g++/clang++ (C++17,
-O3). Se nenhum compilador estiver disponível, o backend simplesmente se
declara indisponível e o seletor cai para Python.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Sequence

from .. import config
from ..core.models import ResultadoBusca
from ..core.rules import RULESET_PADRAO, RuleSet
from ..core.scoring import SCORE_PADRAO, ScoreConfig, payload_nativo
from .base import Backend, BackendIndisponivel
from .process import executar, para_resultado

# Compiladores tentados, em ordem de preferência. Cada entrada define como
# montar a linha de comando, porque MSVC usa uma sintaxe de flags própria.
#
# O kernel exige C++17: `std::array`, structured bindings e `if constexpr`.
# GCC só suporta a flag a partir da versão 7; MSVC a partir do Visual Studio
# 2017. Compiladores mais antigos falham com "unrecognized command line
# option", e é justamente esse caso que o diagnóstico abaixo explica.
COMPILADORES: tuple[tuple[str, str], ...] = (
    ("g++", "gnu"),
    ("clang++", "gnu"),
    ("c++", "gnu"),
    ("cl", "msvc"),
)

VERSAO_MINIMA = {
    "g++": 7,
    "clang++": 5,
    "c++": 7,
}


def _linha_de_comando(cc: str, estilo: str, origem: Path, destino: Path) -> list[str]:
    if estilo == "msvc":
        return [
            cc, "/nologo", "/O2", "/EHsc", "/std:c++17",
            str(origem), f"/Fe:{destino}",
        ]
    return [cc, "-O3", "-std=c++17", "-o", str(destino), str(origem)]


def versao_compilador(cc: str) -> str | None:
    """Primeira linha de `--version`, ou None se não executar."""
    for flag in ("--version", "/?"):
        try:
            proc = subprocess.run(
                [cc, flag], capture_output=True, text=True, timeout=20
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        saida = (proc.stdout or proc.stderr or "").strip()
        if saida:
            return saida.splitlines()[0].strip()
    return None


def _versao_major(cc: str, texto: str | None = None) -> int | None:
    """Versão maior do compilador.

    Usa `-dumpversion`, que devolve só o número. Fazer regex sobre
    `--version` é frágil: em "g++ (MinGW.org GCC-6.3.0-1) 4.9.2" o primeiro
    número da linha é o do pacote, não o do compilador.
    """
    try:
        proc = subprocess.run(
            [cc, "-dumpversion"], capture_output=True, text=True, timeout=20
        )
        if proc.returncode == 0:
            achado = re.match(r"\s*(\d+)", proc.stdout)
            if achado:
                return int(achado.group(1))
    except (OSError, subprocess.TimeoutExpired):
        pass

    # MSVC e compiladores sem -dumpversion: último número da linha de versão
    if texto:
        numeros = re.findall(r"\b(\d+)\.\d+(?:\.\d+)?", texto)
        if numeros:
            return int(numeros[-1])
    return None


def _estilo_de(caminho: str) -> str:
    return "msvc" if Path(caminho).stem.lower() == "cl" else "gnu"


def compiladores_encontrados() -> list[tuple[str, str, str | None]]:
    """(executável, estilo, versão) dos compiladores utilizáveis, em ordem.

    A ordem importa: MEGASENA_CXX, depois instalações conhecidas, e só então o
    PATH. Vários programas de engenharia (Amesim, MATLAB, Strawberry Perl)
    embutem um MinGW antigo e o colocam no PATH — sem essa precedência, o
    projeto tentaria usar justamente o compilador que não serve.
    """
    candidatos: list[str] = []

    if config.CXX:
        candidatos.append(config.CXX)

    candidatos.extend(p for p in config.CXX_LOCAIS_CONHECIDOS if Path(p).is_file())

    for cc, _estilo in COMPILADORES:
        resolvido = shutil.which(cc)
        if resolvido:
            candidatos.append(resolvido)

    vistos: set[str] = set()
    saida: list[tuple[str, str, str | None]] = []
    for caminho in candidatos:
        chave = str(Path(caminho)).lower()
        if chave in vistos:
            continue
        vistos.add(chave)
        if config.CXX and caminho == config.CXX and not Path(caminho).is_file():
            if not shutil.which(caminho):
                continue
        saida.append((caminho, _estilo_de(caminho), versao_compilador(caminho)))
    return saida


def compilador_disponivel() -> str | None:
    encontrados = compiladores_encontrados()
    return encontrados[0][0] if encontrados else None


def compilar(forcar: bool = False, verbose: bool = False) -> Path:
    """Compila o kernel se necessário. Retorna o caminho do binário.

    Tenta cada compilador do PATH até um funcionar. Se todos falharem, a
    exceção reúne o motivo de cada tentativa — o caso comum no Windows é ter
    um MinGW antigo que não conhece `-std=c++17`.
    """
    origem = config.CPP_SOURCE
    destino = config.CPP_BINARY

    if not origem.exists():
        raise BackendIndisponivel(f"fonte C++ ausente: {origem}")

    atualizado = destino.exists() and destino.stat().st_mtime >= origem.stat().st_mtime
    if atualizado and not forcar:
        return destino

    encontrados = compiladores_encontrados()
    if not encontrados:
        raise BackendIndisponivel(
            "nenhum compilador C++ no PATH.\n"
            "  Windows: instale o MSYS2 (https://www.msys2.org) e rode\n"
            "           pacman -S mingw-w64-ucrt-x86_64-gcc\n"
            "  Linux:   sudo apt install g++\n"
            "  macOS:   xcode-select --install\n"
            "  Sem ele o app funciona normalmente — só usa o motor Python."
        )

    destino.parent.mkdir(parents=True, exist_ok=True)
    falhas: list[str] = []

    for cc, estilo, versao in encontrados:
        nome = Path(cc).stem.lower()
        major = _versao_major(cc, versao)
        minimo = VERSAO_MINIMA.get(nome)
        if minimo and major and major < minimo:
            falhas.append(
                f"{cc}\n      versão {major} é antiga demais para C++17 "
                f"(precisa de {minimo}+) — {versao}"
            )
            continue

        cmd = _linha_de_comando(cc, estilo, origem, destino)
        if verbose:
            print("  $", " ".join(cmd))

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired) as exc:
            falhas.append(f"{cc}: não executou ({exc})")
            continue

        if proc.returncode == 0 and destino.exists():
            return destino

        erro = (proc.stderr or proc.stdout or "").strip().splitlines()
        detalhe = erro[0] if erro else f"código {proc.returncode}"
        if "unrecognized command line option" in detalhe or "std=c++17" in detalhe:
            detalhe += f"  -> {cc} não suporta C++17 ({versao or 'versão desconhecida'})"
        falhas.append(f"{cc}: {detalhe}")

    raise BackendIndisponivel(
        "nenhum compilador disponível conseguiu compilar o kernel:\n  "
        + "\n  ".join(falhas)
        + "\n\n  É preciso um compilador com C++17 (GCC 7+, Clang 5+ ou MSVC 2017+)."
        "\n  Se você já tem um, aponte para ele sem mexer no PATH do sistema:"
        '\n      Windows:  $env:MEGASENA_CXX = "C:\\msys64\\ucrt64\\bin\\g++.exe"'
        "\n      Linux/macOS:  export MEGASENA_CXX=/usr/bin/g++"
        "\n  Sem ele o app funciona normalmente — só usa o motor Python."
    )


class CppBackend(Backend):
    nome = "cpp"
    linguagem = "C++"
    prioridade = 100

    def __init__(self, autocompilar: bool = True):
        self.autocompilar = autocompilar
        self._erro: str | None = None

    # ------------------------------------------------------------------
    def _binario(self) -> Path:
        if config.CPP_BINARY.exists() and not self.autocompilar:
            return config.CPP_BINARY
        return compilar()

    def disponivel(self) -> bool:
        try:
            self._binario()
        except BackendIndisponivel as exc:
            self._erro = str(exc)
            return False
        self._erro = None
        return True

    def diagnostico(self) -> str:
        if self.disponivel():
            cc = compilador_disponivel()
            return f"compilado com {versao_compilador(cc) or cc}"
        return self._erro or "indisponível"

    # ------------------------------------------------------------------
    def _chamar(self, requisicao: dict) -> ResultadoBusca:
        binario = self._binario()
        payload = executar([str(binario)], requisicao)
        return para_resultado(payload, self.nome)

    def enumerar(
        self,
        pool: Sequence[int],
        top_k: int = 15,
        rs: RuleSet = RULESET_PADRAO,
        cfg: ScoreConfig = SCORE_PADRAO,
        excluir: set[tuple[int, ...]] | None = None,
        coletar_motivos: bool = False,
    ) -> ResultadoBusca:
        return self._chamar(
            {
                "op": "enumerate",
                "pool": sorted(set(pool)),
                "top_k": top_k,
                "exclude": [list(e) for e in (excluir or set())],
                "collect_reasons": coletar_motivos,
                "config": payload_nativo(rs, cfg),
            }
        )

    def simular(
        self,
        n: int,
        top_k: int = 10,
        rs: RuleSet = RULESET_PADRAO,
        cfg: ScoreConfig = SCORE_PADRAO,
        seed: int | None = None,
    ) -> ResultadoBusca:
        return self._chamar(
            {
                "op": "simulate",
                "n": n,
                "top_k": top_k,
                "seed": seed or 0,
                "config": payload_nativo(rs, cfg),
            }
        )
