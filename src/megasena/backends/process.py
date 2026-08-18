"""Ponte genérica Python -> processo externo via JSON em stdin/stdout.

Usada pelos backends C++, Julia e R. Mantém um único ponto de tratamento de
erro/timeout e de conversão para `ResultadoBusca`.
"""

from __future__ import annotations

import json
import subprocess
from typing import Any, Sequence

from ..config import TIMEOUT_NATIVO
from ..core.models import JogoPontuado, ResultadoBusca
from ..core.reasons import descrever


class ErroProcessoNativo(RuntimeError):
    pass


def executar(
    comando: Sequence[str],
    requisicao: dict[str, Any],
    timeout: int = TIMEOUT_NATIVO,
    cwd: str | None = None,
) -> dict[str, Any]:
    """Envia `requisicao` como JSON e devolve o JSON de resposta."""
    try:
        proc = subprocess.run(
            list(comando),
            input=json.dumps(requisicao),
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
        )
    except FileNotFoundError as exc:
        raise ErroProcessoNativo(f"executável não encontrado: {comando[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ErroProcessoNativo(f"timeout de {timeout}s excedido em {comando[0]}") from exc

    if proc.returncode != 0:
        detalhe = (proc.stderr or proc.stdout or "").strip()[:500]
        raise ErroProcessoNativo(f"{comando[0]} retornou {proc.returncode}: {detalhe}")

    saida = _ultima_linha_json(proc.stdout)
    if saida is None:
        raise ErroProcessoNativo(f"{comando[0]} não devolveu JSON válido")
    if "erro" in saida:
        raise ErroProcessoNativo(str(saida["erro"]))
    return saida


def _ultima_linha_json(texto: str) -> dict[str, Any] | None:
    """Ignora avisos impressos antes da resposta (comum em Julia/R)."""
    for linha in reversed([ln for ln in texto.splitlines() if ln.strip()]):
        try:
            valor = json.loads(linha)
        except json.JSONDecodeError:
            continue
        if isinstance(valor, dict):
            return valor
    return None


def para_resultado(payload: dict[str, Any], backend: str) -> ResultadoBusca:
    """Converte a resposta JSON nativa no dataclass do domínio."""
    top = [
        JogoPontuado(
            numeros=tuple(int(n) for n in item["numeros"]),
            score_analise=float(item["score_analise"]),
            score_regional=float(item["score_regional"]),
        )
        for item in payload.get("top", [])
    ]

    motivos_raw = payload.get("motivos", {}) or {}
    motivos = {descrever(int(codigo)): int(qtd) for codigo, qtd in motivos_raw.items()}

    return ResultadoBusca(
        backend=backend,
        avaliados=int(payload.get("avaliados", 0)),
        aprovados=int(payload.get("aprovados", 0)),
        top=top,
        motivos_reprovacao=motivos,
        numeros_vistos={int(n) for n in payload.get("numeros_vistos", [])},
        segundos=float(payload.get("segundos", 0.0)),
    )
