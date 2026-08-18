#!/usr/bin/env python3
"""Ponto de entrada único do projeto.

    python run.py                  # abre a GUI (hub)
    python run.py doctor           # status da toolchain poliglota
    python run.py combine 4 7 ...  # enumera combinações
    python run.py analyze --simulado 2000 --graficos

Existe para que o botão "Run" do VSCode funcione sem configurar PYTHONPATH:
o diretório src/ é inserido em sys.path aqui.
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from megasena.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
