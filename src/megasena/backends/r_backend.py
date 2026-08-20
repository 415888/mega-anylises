"""Backend R — testes de hipótese.

Diferente dos backends de busca: R não enumera jogos, ele responde pela
inferência estatística (qui-quadrado, Shapiro-Wilk, KS, Anderson-Darling,
binomial exato com correção de Holm). O analisador usa R quando disponível e
cai para SciPy caso contrário.
"""

from __future__ import annotations

import shutil
from typing import Any, Sequence

from .. import config
from .process import ErroProcessoNativo, executar


class RStatsBackend:
    nome = "r"
    linguagem = "R"

    def __init__(self) -> None:
        self._erro: str | None = None
        self._ok: bool | None = None

    def disponivel(self) -> bool:
        if self._ok is not None:
            return self._ok

        if self._executavel() is None:
            self._erro = "executável 'Rscript' não encontrado no PATH nem nos locais conhecidos"
            self._ok = False
            return False
        if not config.R_SCRIPT.exists():
            self._erro = f"script ausente: {config.R_SCRIPT}"
            self._ok = False
            return False

        try:
            executar(self._comando(), {"op": "ping"}, timeout=120)
        except ErroProcessoNativo as exc:
            self._erro = f'{exc} (instale: install.packages(c("jsonlite","nortest")))'
            self._ok = False
            return False

        self._erro = None
        self._ok = True
        return True

    def diagnostico(self) -> str:
        return "Rscript + stats_tests.R" if self.disponivel() else (self._erro or "indisponível")

    def _comando(self) -> list[str]:
        executavel = self._executavel()
        if executavel is None:
            raise RuntimeError("Rscript indisponível")
        return [executavel, "--vanilla", str(config.R_SCRIPT)]

    @staticmethod
    def _executavel() -> str | None:
        if config.RSCRIPT:
            return config.RSCRIPT
        encontrado = shutil.which("Rscript")
        if encontrado:
            return encontrado
        for caminho in config.RSCRIPT_LOCAIS_CONHECIDOS:
            if config.Path(caminho).exists():
                return caminho
        return None

    # ------------------------------------------------------------------
    def testes(self, frequencias: Sequence[float], n_sorteios: int) -> dict[str, Any]:
        """Executa a bateria de testes sobre as frequências por dezena."""
        return executar(
            self._comando(),
            {
                "op": "tests",
                "frequencias": [float(f) for f in frequencias],
                "n_sorteios": int(n_sorteios),
            },
        )
