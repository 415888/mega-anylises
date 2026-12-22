"""Resultados novos no banco, sem depender do `db atualizar` manual.

Duas portas de entrada, com a mesma gravação (`aplicar`):

* servidor (Docker ou PC): `buscar_novos` consulta a API da Caixa e, se ela
  falhar, a do projeto guto-alves/loterias-api, que serve de reserva;
* celular: o navegador já buscou os resultados e só os entrega para gravar no
  banco do aparelho (`registro_do_app`).

Regras:
* a Caixa sempre vale mais que a reserva;
* logo após o sorteio a Caixa publica as dezenas antes do rateio. Um rateio
  todo zerado não é prêmio de R$ 0,00: fica sem rateio (pendente) e é buscado
  de novo depois;
* um resultado sem rateio nunca apaga o rateio que já está no banco.
"""

from __future__ import annotations

import json
import os
import sqlite3
import ssl
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from .caixa import ClienteCaixa, ErroCaixa, concursos_a_buscar, converter
from .store import FONTE_CAIXA, BancoSorteios, Premio, RegistroConcurso

FONTE_RESERVA = "guto-alves"
FONTES_DO_APP = (FONTE_CAIXA, FONTE_RESERVA)
URL_RESERVA = os.environ.get("MEGASENA_RESERVA_URL",
                             "https://loteriascaixa-api.herokuapp.com/api/megasena")
MAX_POR_VEZ = 100   # concursos baixados numa consulta
RECENTES = 10       # dos últimos concursos, quantos podem ser buscados de novo


def rateio_publicado(rateio: Iterable[Premio]) -> bool:
    return any(p.valor_premio > 0 for p in rateio)


def _sem_rateio_zerado(r: RegistroConcurso) -> RegistroConcurso:
    if not rateio_publicado(r.rateio):
        r.rateio = []
    return r


def converter_reserva(payload: dict[str, Any]) -> RegistroConcurso:
    """Resposta da guto-alves/loterias-api -> registro do banco."""
    try:
        return converter({
            "numero": payload["concurso"],
            "dataApuracao": payload["data"],
            "listaDezenas": payload["dezenas"],
            "dezenasSorteadasOrdemSorteio": payload.get("dezenasOrdemSorteio"),
            "acumulado": payload.get("acumulou", False),
            "valorArrecadado": payload.get("valorArrecadado"),
            "valorAcumuladoProximoConcurso": payload.get("valorAcumuladoProximoConcurso"),
            "valorEstimadoProximoConcurso": payload.get("valorEstimadoProximoConcurso"),
            "localSorteio": payload.get("local"),
            "listaRateioPremio": [
                {"faixa": p["faixa"], "descricaoFaixa": p.get("descricao"),
                 "numeroDeGanhadores": p.get("ganhadores"), "valorPremio": p.get("valorPremio")}
                for p in payload.get("premiacoes") or []
            ],
        }, fonte=FONTE_RESERVA)
    except (KeyError, TypeError, ValueError) as exc:
        raise ErroCaixa(f"resposta da reserva em formato inesperado: {exc}") from exc


class ClienteReserva:
    """Mesma interface do ClienteCaixa (`ultimo`, `concurso`)."""

    def __init__(self, url_base: str = URL_RESERVA, timeout: float = 15.0):
        self.url_base = url_base.rstrip("/")
        self.timeout = timeout
        self._ssl = ssl.create_default_context()

    def _get(self, caminho: str) -> RegistroConcurso:
        req = urllib.request.Request(f"{self.url_base}/{caminho}",
                                     headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ssl) as resp:
                return converter_reserva(json.loads(resp.read().decode("utf-8")))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise ErroCaixa(f"falha ao consultar a reserva: {exc}") from exc

    def ultimo(self) -> RegistroConcurso:
        return self._get("latest")

    def concurso(self, numero: int) -> RegistroConcurso:
        r = self._get(str(numero))
        if r.numero != numero:
            raise ErroCaixa(f"pedi o concurso {numero} e a reserva devolveu o {r.numero}")
        return r


# ---------------------------------------------------------------------------
# Gravação
# ---------------------------------------------------------------------------
@dataclass
class Aplicacao:
    gravados: list[int] = field(default_factory=list)
    dispensados: list[int] = field(default_factory=list)   # o banco já tinha igual ou melhor
    ultimo: int | None = None

    @property
    def mudou(self) -> bool:
        return bool(self.gravados)


def _situacao(con: sqlite3.Connection, numeros: Iterable[int] | None = None) -> dict[int, tuple[str, bool]]:
    """{concurso: (fonte, tem rateio)}."""
    sql = ("SELECT c.numero, c.fonte, EXISTS(SELECT 1 FROM rateio r WHERE r.concurso = c.numero)"
           " FROM concurso c")
    linhas = con.execute(sql).fetchall()
    quero = None if numeros is None else set(numeros)
    return {n: (f, bool(t)) for n, f, t in linhas if quero is None or n in quero}


def _vale_gravar(novo: RegistroConcurso, atual: tuple[str, bool] | None) -> bool:
    if atual is None:
        return True
    fonte, tem_rateio = atual
    if not novo.rateio:
        # Sem rateio só entra para confirmar com a Caixa o que ainda não tem rateio.
        return not tem_rateio and novo.fonte == FONTE_CAIXA and fonte != FONTE_CAIXA
    if not tem_rateio:
        return True
    return novo.fonte == FONTE_CAIXA and fonte != FONTE_CAIXA


def aplicar(banco_db: str | Path, registros: Iterable[RegistroConcurso],
            historico: str | Path | None = None) -> Aplicacao:
    """Grava os resultados que acrescentam algo e atualiza o histórico em JSON."""
    registros = [_sem_rateio_zerado(r) for r in registros]
    saida = Aplicacao()
    with BancoSorteios(banco_db) as banco:
        situacao = _situacao(banco.con, (r.numero for r in registros))
        novos = []
        for r in registros:
            if _vale_gravar(r, situacao.get(r.numero)):
                novos.append(r)
            else:
                saida.dispensados.append(r.numero)
        if novos:
            for r in novos:
                atual = situacao.get(r.numero)
                # O banco protege o que veio da Caixa. A reserva só passa por cima
                # quando traz o rateio que faltava e concorda com as dezenas.
                if atual and atual[0] == FONTE_CAIXA and r.fonte != FONTE_CAIXA:
                    if _completar_rateio(banco, r):
                        saida.gravados.append(r.numero)
                else:
                    banco.gravar([r])
                    saida.gravados.append(r.numero)
            if historico is not None and saida.gravados:
                banco.exportar_historico_json(historico)
        saida.ultimo = banco.ultimo_concurso()
    return saida


def _completar_rateio(banco: BancoSorteios, r: RegistroConcurso) -> bool:
    atual = banco.con.execute("SELECT d1, d2, d3, d4, d5, d6 FROM concurso WHERE numero = ?",
                              (r.numero,)).fetchone()
    if list(atual) != r.dezenas:
        return False
    with banco.con:
        banco.con.executemany(
            "INSERT INTO rateio (concurso, faixa, descricao, ganhadores, valor_premio) VALUES (?, ?, ?, ?, ?)",
            [(r.numero, p.faixa, p.descricao, p.ganhadores, p.valor_premio) for p in r.rateio])
        # Volta a ser "a confirmar": a Caixa é consultada de novo e substitui tudo.
        banco.con.execute(
            "UPDATE concurso SET fonte = ?, acumulado = COALESCE(?, acumulado),"
            " valor_arrecadado = COALESCE(?, valor_arrecadado),"
            " valor_acumulado_proximo = COALESCE(?, valor_acumulado_proximo),"
            " valor_estimado_proximo = COALESCE(?, valor_estimado_proximo) WHERE numero = ?",
            (r.fonte, None if r.acumulado is None else int(r.acumulado), r.valor_arrecadado,
             r.valor_acumulado_proximo, r.valor_estimado_proximo, r.numero))
    return True


def a_confirmar(banco_db: str | Path) -> list[int]:
    """Concursos recentes sem rateio, ou que vieram da reserva."""
    caminho = Path(banco_db)
    if not caminho.exists():
        return []
    con = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
    try:
        situacao = _situacao(con)
    finally:
        con.close()
    recentes = sorted(situacao)[-RECENTES:]
    return [n for n in recentes if situacao[n][0] == FONTE_RESERVA or not situacao[n][1]]


# ---------------------------------------------------------------------------
# Busca pelo servidor
# ---------------------------------------------------------------------------
def buscar_novos(banco_db: str | Path, cliente: Any = None, reserva: Any = None,
                 maximo: int = MAX_POR_VEZ) -> tuple[list[RegistroConcurso], str]:
    """Baixa o que falta no banco. Devolve (registros, fonte usada).

    Levanta ErroCaixa só se as duas fontes falharem. Se a busca parar no meio,
    devolve o que já veio; o resto fica para a próxima vez.
    """
    cliente = cliente or ClienteCaixa(timeout=8.0, tentativas=2)
    reserva = reserva or ClienteReserva()
    with BancoSorteios(banco_db) as banco:
        existentes = banco.numeros()
    erros = []
    for api, fonte in ((cliente, FONTE_CAIXA), (reserva, FONTE_RESERVA)):
        try:
            ultimo = api.ultimo()
        except (ErroCaixa, ValueError) as exc:
            erros.append(f"{fonte}: {exc}")
            continue
        faltam = concursos_a_buscar(existentes, ultimo.numero) if existentes else [ultimo.numero]
        faltam = faltam[-maximo:]
        confirmar = [n for n in a_confirmar(banco_db) if n not in faltam]
        registros = []
        for n in [*faltam, *confirmar]:
            try:
                registros.append(ultimo if n == ultimo.numero else api.concurso(n))
            except (ErroCaixa, ValueError):
                break
        return registros, fonte
    raise ErroCaixa("; ".join(erros))


class AtualizadorResultados:
    """Consulta as fontes no máximo de tempos em tempos, uma consulta por vez.

    A rota que o chama é pública: por isso o intervalo vale para todos os
    visitantes juntos, e não há parâmetro que mude o endereço consultado.
    """

    def __init__(self, banco_db: str | Path, historico: str | Path | None = None,
                 intervalo: float = 180.0, intervalo_manual: float = 30.0,
                 buscar: Callable[..., tuple[list[RegistroConcurso], str]] = buscar_novos,
                 relogio: Callable[[], float] = time.monotonic):
        self.banco_db, self.historico = banco_db, historico
        self.intervalo, self.intervalo_manual = intervalo, intervalo_manual
        self._buscar, self._relogio = buscar, relogio
        self._trava = threading.Lock()
        self._quando: float | None = None
        self._ultima: dict[str, Any] = {"fonte": None, "erro": None}

    def atualizar(self, manual: bool = False) -> dict[str, Any]:
        with self._trava:
            agora = self._relogio()
            espera = self.intervalo_manual if manual else self.intervalo
            gravados: list[int] = []
            consultou = self._quando is None or agora - self._quando >= espera
            if consultou:
                try:
                    registros, fonte = self._buscar(self.banco_db)
                    gravados = aplicar(self.banco_db, registros, self.historico).gravados
                    self._ultima = {"fonte": fonte, "erro": None}
                except (ErroCaixa, OSError, sqlite3.Error) as exc:
                    self._ultima = {"fonte": None, "erro": str(exc)}
                self._quando = self._relogio()
            return {"consultou": consultou, "gravados": gravados, **self._ultima}
