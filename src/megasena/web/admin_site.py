"""Aba Administrador do site no PC: leva os pedidos do painel ao app publicado.

O navegador fala com `/contas/admin/*` deste servidor, e ele repassa ao app na Cloudflare, onde estão
os jogos e a conferência dos códigos. Este servidor não guarda nem registra o CODIGO_ADMIN, o código
do autenticador ou a sessão: ela fica num cookie do navegador que nem as telas conseguem ler.

Só funciona aberto no próprio PC (127.0.0.1 ou localhost). Pela rede de casa o código viajaria sem
HTTPS, e num servidor público a tela de entrada ficaria à vista de todos.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response

LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})
MAX_CORPO = 10_000
# Quem passa por um proxy ou túnel (Caddy, ngrok) não está no próprio PC.
CABECALHOS_DE_PROXY = ("x-forwarded-for", "x-forwarded-host", "forwarded")
_COOKIE = re.compile(r"(?:^|;\s*)(ms_painel=[0-9a-f]{64})(?:;|$)")

CABECALHOS_PAGINA = {
    "Cache-Control": "no-cache",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    # frame-ancestors: nenhum outro site consegue pôr o painel dentro dele.
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'"
    ),
}


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    """Um redirecionamento levaria o CODIGO_ADMIN para outro endereço."""

    def redirect_request(self, *args, **kwargs):
        return None


_abrir = urllib.request.build_opener(_SemRedirecionar).open


def endereco_valido(url: str) -> str:
    """Origem do app publicado: HTTPS, ou HTTP só no próprio PC (`npx wrangler dev`)."""
    u = urlsplit(url)
    if not u.hostname or not (u.scheme == "https" or (u.scheme == "http" and u.hostname in LOOPBACK)):
        raise ValueError("MEGASENA_APP_URL precisa começar com https://")
    return f"{u.scheme}://{u.netloc}"


def no_proprio_pc(request: Request) -> bool:
    if any(c in request.headers for c in CABECALHOS_DE_PROXY):
        return False
    try:
        return urlsplit(f"//{request.headers.get('host', '')}").hostname in LOOPBACK
    except ValueError:
        return False


def _json(status: int, corpo: bytes, biscoitos: list[str] | None = None) -> Response:
    r = Response(corpo, status, media_type="application/json",
                 headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
    for b in biscoitos or []:
        r.headers.append("Set-Cookie", b)
    return r


def _erro(status: int, texto: str) -> Response:
    return _json(status, json.dumps({"erro": texto}).encode())


def _repassar(origem: str, metodo: str, caminho: str, cookie: str, corpo: bytes | None) -> Response:
    cabecalhos = {"Accept": "application/json", "User-Agent": "megasena-site/1"}
    if cookie:
        cabecalhos["Cookie"] = cookie
    if corpo is not None:
        cabecalhos |= {"Content-Type": "application/json", "Origin": origem}
    pedido = urllib.request.Request(origem + caminho, data=corpo, headers=cabecalhos, method=metodo)
    try:
        try:
            r = _abrir(pedido, timeout=20)
        except urllib.error.HTTPError as exc:   # 401, 403, 424...: a resposta também é do painel
            r = exc
        with r:
            status, texto, tipo = r.status, r.read(), r.headers.get_content_type()
            biscoitos = [c for c in r.headers.get_all("Set-Cookie") or [] if c.startswith("ms_painel=")]
    except OSError:
        return _erro(502, "Não consegui falar com o app na Cloudflare. Confira a internet e tente de novo.")
    if tipo != "application/json" or 300 <= status < 400:
        return _erro(502, "O app na Cloudflare deu uma resposta inesperada. Tente de novo em alguns minutos.")
    return _json(status, texto, biscoitos)


def criar_rotas(pagina, app_url: str) -> APIRouter:
    """`pagina()` devolve o HTML da tela, com a versão dos arquivos."""
    origem = endereco_valido(app_url)
    rotas = APIRouter(include_in_schema=False)

    @rotas.get("/administrador")
    def administrador(request: Request) -> Response:
        if not no_proprio_pc(request):
            raise HTTPException(404, "abra o site no próprio computador, em http://127.0.0.1:8000")
        return HTMLResponse(pagina(), headers=CABECALHOS_PAGINA)

    @rotas.api_route("/contas/admin/{acao}", methods=["GET", "POST"])
    async def painel(acao: str, request: Request) -> Response:
        if not no_proprio_pc(request) or not re.fullmatch(r"[a-z]+", acao):
            return _erro(404, "Não encontrado.")
        corpo = None
        if request.method == "POST":
            # O app confere a origem, mas daqui em diante ela é a deste servidor: a conferência é aqui.
            if request.headers.get("origin") != f"{request.url.scheme}://{request.headers['host']}":
                return _erro(403, "Pedido recusado.")
            corpo = b""
            async for parte in request.stream():
                corpo += parte
                if len(corpo) > MAX_CORPO:
                    return _erro(413, "Pedido grande demais.")
        m = _COOKIE.search(request.headers.get("cookie", ""))
        consulta = f"?{request.url.query}" if request.url.query else ""
        return await run_in_threadpool(_repassar, origem, request.method, f"/contas/admin/{acao}{consulta}",
                                       m.group(1) if m else "", corpo)

    return rotas
