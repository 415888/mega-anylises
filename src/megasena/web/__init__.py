"""Front-end web local (FastAPI + página única)."""

from __future__ import annotations

import webbrowser
from threading import Timer

from .. import config
from ..engine import MegaSenaEngine


# Pacotes exigidos pelo front-end, na ordem em que são importados.
# `web/api.py` puxa o analisador, que por sua vez usa numpy/scipy — por isso
# eles entram na lista mesmo não sendo do servidor em si.
DEPENDENCIAS = [
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("numpy", "numpy"),
    ("scipy", "scipy"),
]


def dependencias_faltando() -> list[str]:
    """Nomes de pacote que precisam ser instalados, na ordem do requirements."""
    from importlib.util import find_spec

    faltando = []
    for modulo, pacote in DEPENDENCIAS:
        try:
            if find_spec(modulo) is None:
                faltando.append(pacote)
        except (ImportError, ValueError):
            faltando.append(pacote)
    return faltando


def porta_ocupada(host: str, porta: int) -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex((host if host != "0.0.0.0" else "127.0.0.1", porta)) == 0


def servir(
    host: str = config.WEB_HOST,
    porta: int = config.WEB_PORT,
    abrir_navegador: bool = True,
    recarregar: bool = False,
    engine: MegaSenaEngine | None = None,
) -> None:
    """Sobe o servidor local e (opcionalmente) abre o navegador."""
    faltando = dependencias_faltando()
    if faltando:
        raise ImportError(
            "O front-end web precisa de pacotes que não estão instalados: "
            + ", ".join(faltando)
            + "\n\n  Instale tudo de uma vez:\n"
            "      pip install -r requirements.txt\n\n"
            "  Ou apenas o que falta:\n"
            f"      pip install {' '.join(faltando)}\n\n"
            "  Se você usa mais de uma versão do Python, garanta que é a mesma:\n"
            "      python -m pip install -r requirements.txt"
        )

    if porta_ocupada(host, porta):
        raise OSError(
            f"A porta {porta} já está em uso — provavelmente o app já está aberto "
            f"em http://{host}:{porta}\n"
            f"  Feche a outra instância ou use outra porta:\n"
            f"      python run.py web --porta {porta + 1}"
        )

    import uvicorn

    from .api import criar_app

    url = f"http://{host}:{porta}"
    print(f"\n  Mega-Sena — front-end em {url}")
    print(f"  Documentação da API em {url}/api/docs")
    print("  Ctrl+C para encerrar.\n")

    if abrir_navegador:
        Timer(1.0, lambda: webbrowser.open(url)).start()

    uvicorn.run(criar_app(engine), host=host, port=porta, log_level="warning")


__all__ = ["servir"]
