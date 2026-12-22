"""Registro e seleção de backends.

    obter_backend("auto")   -> mais rápido disponível (C++ > Julia > Python)
    obter_backend("cpp")    -> exige C++; erro claro se indisponível
    listar_status()         -> diagnóstico de toda a toolchain

No celular (Pyodide) o C++ é o mesmo kernel compilado para WebAssembly
(wasm_backend.py), registrado com o mesmo nome "cpp".

O backend Python é a rede de segurança: nunca falha, e é contra ele que os
demais são verificados em tests/test_parity.py.
"""

from __future__ import annotations

from .base import Backend, BackendIndisponivel
from .cpp_backend import CppBackend
from .julia_backend import JuliaBackend
from .python_backend import PythonBackend
from .r_backend import RStatsBackend
from .wasm_backend import CppWasmBackend, no_navegador

_REGISTRO: dict[str, Backend] = {}


def _registro() -> dict[str, Backend]:
    if not _REGISTRO:
        cpp = CppWasmBackend() if no_navegador() else CppBackend()
        for backend in (PythonBackend(), cpp, JuliaBackend()):
            _REGISTRO[backend.nome] = backend
    return _REGISTRO


def nomes_disponiveis() -> list[str]:
    return [n for n, b in _registro().items() if b.disponivel()]


def obter_backend(nome: str = "auto") -> Backend:
    reg = _registro()
    nome = (nome or "auto").lower()

    if nome == "auto":
        candidatos = [b for b in reg.values() if b.disponivel()]
        return max(candidatos, key=lambda b: b.prioridade)

    if nome not in reg:
        raise BackendIndisponivel(
            f"backend '{nome}' desconhecido. Opções: auto, {', '.join(reg)}"
        )

    backend = reg[nome]
    if not backend.disponivel():
        raise BackendIndisponivel(f"backend '{nome}' indisponível: {backend.diagnostico()}")
    return backend


def obter_stats_backend(preferir_r: bool = True) -> RStatsBackend | None:
    """Retorna o backend R se utilizável, senão None (o analisador usa SciPy)."""
    if not preferir_r:
        return None
    r = RStatsBackend()
    return r if r.disponivel() else None


def listar_status() -> list[dict[str, object]]:
    """Linhas do relatório `megasena doctor`."""
    linhas: list[dict[str, object]] = []
    for backend in _registro().values():
        linhas.append(
            {
                "nome": backend.nome,
                "linguagem": backend.linguagem,
                "papel": "enumeração + Monte Carlo",
                "disponivel": backend.disponivel(),
                "detalhe": backend.diagnostico(),
            }
        )
    r = RStatsBackend()
    linhas.append(
        {
            "nome": r.nome,
            "linguagem": r.linguagem,
            "papel": "testes de hipótese",
            "disponivel": r.disponivel(),
            "detalhe": r.diagnostico(),
        }
    )
    return linhas


__all__ = [
    "Backend",
    "BackendIndisponivel",
    "CppBackend",
    "CppWasmBackend",
    "JuliaBackend",
    "PythonBackend",
    "RStatsBackend",
    "listar_status",
    "nomes_disponiveis",
    "obter_backend",
    "obter_stats_backend",
]
