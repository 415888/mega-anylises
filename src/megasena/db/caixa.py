"""Cliente da API pública de resultados da Caixa (Portal de Loterias).

    GET https://servicebus2.caixa.gov.br/portaldeloterias/api/megasena/        -> último
    GET https://servicebus2.caixa.gov.br/portaldeloterias/api/megasena/{n}     -> concurso n

É a mesma API que o site loterias.caixa.gov.br usa. Não exige chave, mas às
vezes recusa clientes sem User-Agent de navegador ou responde 5xx por alguns
segundos — por isso há retentativas com espera crescente.
"""

from __future__ import annotations

import json
import os
import ssl
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Iterable

from .store import FONTE_CAIXA, Premio, RegistroConcurso

URL_BASE = os.environ.get(
    "MEGASENA_CAIXA_URL",
    "https://servicebus2.caixa.gov.br/portaldeloterias/api/megasena",
)
CABECALHOS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json",
}


class ErroCaixa(RuntimeError):
    pass


def _numero(valor: Any) -> float | None:
    if valor is None or valor == "":
        return None
    return float(valor)


def converter(payload: dict[str, Any], fonte: str = FONTE_CAIXA) -> RegistroConcurso:
    """Converte a resposta JSON da Caixa num registro do banco."""
    try:
        numero = int(payload["numero"])
        dezenas = [int(d) for d in payload["listaDezenas"]]
        data = payload["dataApuracao"]
    except (KeyError, TypeError, ValueError) as exc:
        raise ErroCaixa(f"resposta da Caixa em formato inesperado: {exc}") from exc

    ordem = payload.get("dezenasSorteadasOrdemSorteio") or None
    local = ", ".join(
        p for p in (payload.get("localSorteio"), payload.get("nomeMunicipioUFSorteio")) if p
    ) or None

    rateio = [
        Premio(
            faixa=int(item["faixa"]),
            descricao=str(item.get("descricaoFaixa") or ""),
            ganhadores=int(item.get("numeroDeGanhadores") or 0),
            valor_premio=float(item.get("valorPremio") or 0.0),
        )
        for item in payload.get("listaRateioPremio") or []
    ]
    # Logo após o sorteio a Caixa publica as dezenas com o rateio zerado: é prêmio
    # ainda não divulgado, não prêmio de R$ 0,00.
    if not any(p.valor_premio > 0 for p in rateio):
        rateio = []

    return RegistroConcurso(
        numero=numero,
        data=data,
        dezenas=dezenas,
        fonte=fonte,
        ordem_sorteio=[int(d) for d in ordem] if ordem else None,
        acumulado=bool(payload["acumulado"]) if "acumulado" in payload else None,
        valor_arrecadado=_numero(payload.get("valorArrecadado")),
        valor_acumulado_proximo=_numero(payload.get("valorAcumuladoProximoConcurso")),
        valor_estimado_proximo=_numero(payload.get("valorEstimadoProximoConcurso")),
        local_sorteio=local,
        rateio=rateio,
    )


class ClienteCaixa:
    def __init__(self, url_base: str = URL_BASE, timeout: float = 20.0,
                 tentativas: int = 4, pausa: float = 0.3):
        self.url_base = url_base.rstrip("/")
        self.timeout = timeout
        self.tentativas = tentativas
        self.pausa = pausa
        self._ssl = ssl.create_default_context()

    def _get(self, caminho: str) -> dict[str, Any]:
        url = f"{self.url_base}/{caminho}"
        ultimo_erro: Exception | None = None
        for tentativa in range(self.tentativas):
            try:
                req = urllib.request.Request(url, headers=CABECALHOS)
                with urllib.request.urlopen(req, timeout=self.timeout, context=self._ssl) as resp:
                    corpo = resp.read().decode("utf-8", errors="replace")
                if corpo.lstrip().startswith("<"):
                    # O CDN da Caixa devolve uma página HTML quando recusa a origem
                    # (comum em servidores fora do Brasil e em nuvens/CI).
                    raise ErroCaixa(
                        "a Caixa respondeu com uma página HTML em vez de JSON: o acesso foi "
                        "recusado pelo CDN. Rode de uma conexão no Brasil (ex.: seu computador)."
                    )
                return json.loads(corpo)
            except urllib.error.HTTPError as exc:
                ultimo_erro = exc
                if exc.code == 404:
                    raise ErroCaixa(f"concurso não encontrado: {url}") from exc
                if exc.code in (401, 403):
                    raise ErroCaixa(
                        f"a Caixa recusou o acesso (HTTP {exc.code}). O CDN deles costuma "
                        "bloquear servidores fora do Brasil; rode de uma conexão no Brasil."
                    ) from exc
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                ultimo_erro = exc
            time.sleep(1.5 * (2 ** tentativa))
        raise ErroCaixa(f"falha ao consultar {url}: {ultimo_erro}")

    def ultimo(self) -> RegistroConcurso:
        return converter(self._get(""))

    def concurso(self, numero: int) -> RegistroConcurso:
        registro = converter(self._get(str(numero)))
        if registro.numero != numero:
            raise ErroCaixa(f"pedi o concurso {numero} e a Caixa devolveu o {registro.numero}")
        return registro

    def varios(self, numeros: Iterable[int],
               progresso: Callable[[int, int], None] | None = None) -> list[RegistroConcurso]:
        numeros = list(numeros)
        saida = []
        for i, n in enumerate(numeros, 1):
            saida.append(self.concurso(n))
            if progresso:
                progresso(i, len(numeros))
            time.sleep(self.pausa)
        return saida


def concursos_a_buscar(existentes: set[int], ultimo_oficial: int,
                       desde: int | None = None, conferir: bool = False,
                       sem_conferencia: Iterable[int] = ()) -> list[int]:
    """Decide quais concursos baixar.

    - tudo que falta entre o menor concurso do banco (ou `desde`) e o último oficial;
    - com `conferir`, também os que vieram só da planilha, para auditá-los.
    """
    inicio = desde if desde is not None else (min(existentes) if existentes else ultimo_oficial)
    faltando = {n for n in range(inicio, ultimo_oficial + 1) if n not in existentes}
    if conferir:
        faltando |= {n for n in sem_conferencia if n >= inicio}
    return sorted(faltando)
