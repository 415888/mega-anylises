"""Configuração comum da suíte."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from megasena.core.rules import RULESET_PADRAO  # noqa: E402

POOL_REFERENCIA = [4, 7, 8, 9, 15, 19, 26, 28, 33, 37, 44, 48, 54, 56, 60]


@pytest.fixture
def pool() -> list[int]:
    return list(POOL_REFERENCIA)


@pytest.fixture
def ruleset():
    return RULESET_PADRAO


@pytest.fixture
def ruleset_geometrico():
    """Só as regras de posição (PA, linha, coluna, quadrante, região).

    As regras de conjunto (Virada, 12m, frequência) são avaliadas antes das de
    coluna em `validar`, então testá-las isoladamente exige desligá-las — do
    contrário o teste de coluna acaba medindo a regra errada.
    """
    from dataclasses import replace

    vazio = frozenset()
    return replace(
        RULESET_PADRAO,
        virada=vazio,
        mais12=vazio,
        menos12=vazio,
        top10=vazio,
        bot10=vazio,
        score_regional_minimo=0.0,
    )


@pytest.fixture
def repo_temporario(tmp_path):
    from megasena.core.repository import JogoRepository

    return JogoRepository(tmp_path / "jogos.json")


@pytest.fixture
def engine_temporario(tmp_path):
    from megasena.engine import MegaSenaEngine

    return MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")
