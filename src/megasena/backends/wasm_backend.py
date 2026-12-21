"""Backend C++ em WebAssembly — o mesmo kernel do PC, compilado para WASI.

`native/cpp/megasena_kernel.cpp` vira `native/wasm/megasena_kernel.wasm`
(`python run.py pwa wasm`). O protocolo é o mesmo do binário nativo: JSON em
stdin, JSON em stdout. Só muda quem executa o módulo:

    no celular (Pyodide)   o worker do app expõe `rodarKernelCpp(texto)`
                           (motor-worker.js), chamado direto pelo módulo `js`
    no PC / nos testes     o pacote `wasmtime`, se estiver instalado

Assim os testes de paridade conferem, contra a referência Python, exatamente
o arquivo .wasm que vai para o celular.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Sequence

from .. import config
from ..core.models import ResultadoBusca
from ..core.rules import RULESET_PADRAO, RuleSet
from ..core.scoring import SCORE_PADRAO, ScoreConfig, payload_nativo
from .base import Backend, BackendIndisponivel
from .process import ErroProcessoNativo, _ultima_linha_json, para_resultado

WASM = config.NATIVE_DIR / "wasm" / "megasena_kernel.wasm"


def no_navegador() -> bool:
    return sys.platform == "emscripten"


def _funcao_js():
    """`rodarKernelCpp` do worker, ou None se o .wasm não carregou."""
    try:
        import js  # type: ignore[import-not-found]  # só existe no Pyodide
    except ImportError:
        return None
    return getattr(js, "rodarKernelCpp", None)


class _Wasmtime:
    """Executa o .wasm fora do navegador (PC e testes)."""

    def __init__(self, arquivo: Path):
        import wasmtime  # opcional: pip install wasmtime

        self._wt = wasmtime
        self._engine = wasmtime.Engine()
        self._modulo = wasmtime.Module.from_file(self._engine, str(arquivo))

    def __call__(self, texto: str) -> str:
        wt = self._wt
        with tempfile.TemporaryDirectory() as pasta:
            entrada, saida = Path(pasta) / "in.json", Path(pasta) / "out.json"
            entrada.write_text(texto, encoding="utf-8")
            wasi = wt.WasiConfig()
            wasi.stdin_file = str(entrada)
            wasi.stdout_file = str(saida)
            loja = wt.Store(self._engine)
            loja.set_wasi(wasi)
            linker = wt.Linker(self._engine)
            linker.define_wasi()
            instancia = linker.instantiate(loja, self._modulo)
            try:
                instancia.exports(loja)["_start"](loja)
            except wt.ExitTrap as exc:
                if exc.code != 0:
                    raise ErroProcessoNativo(f"kernel WebAssembly saiu com código {exc.code}") from exc
            return saida.read_text(encoding="utf-8")


class CppWasmBackend(Backend):
    """Aparece como "cpp" no app: é o mesmo C++, só que em WebAssembly."""

    nome = "cpp"
    linguagem = "C++"
    prioridade = 100

    def __init__(self, arquivo: Path | None = None):
        self.arquivo = Path(arquivo or WASM)
        self._rodar = None
        self._erro: str | None = None

    def _executor(self):
        if self._rodar is not None:
            return self._rodar
        if no_navegador():
            funcao = _funcao_js()
            if funcao is None:
                raise BackendIndisponivel("o kernel WebAssembly não carregou neste aparelho")
            self._rodar = lambda texto: str(funcao(texto))
        else:
            if not self.arquivo.exists():
                raise BackendIndisponivel(
                    f"{self.arquivo} não existe: rode `python run.py pwa wasm`")
            try:
                self._rodar = _Wasmtime(self.arquivo)
            except ImportError as exc:
                raise BackendIndisponivel("instale o pacote wasmtime (pip install wasmtime)") from exc
        return self._rodar

    def disponivel(self) -> bool:
        try:
            self._executor()
        except BackendIndisponivel as exc:
            self._erro = str(exc)
            return False
        self._erro = None
        return True

    def diagnostico(self) -> str:
        if self.disponivel():
            return "WebAssembly neste aparelho" if no_navegador() else f"WebAssembly ({self.arquivo.name})"
        return self._erro or "indisponível"

    # ------------------------------------------------------------------
    def _chamar(self, requisicao: dict[str, Any]) -> ResultadoBusca:
        texto = self._executor()(json.dumps(requisicao))
        payload = _ultima_linha_json(texto)
        if payload is None:
            raise ErroProcessoNativo(f"kernel WebAssembly não devolveu JSON: {texto[:200]!r}")
        if "erro" in payload or "error" in payload:
            raise ErroProcessoNativo(str(payload.get("erro") or payload.get("error")))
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

