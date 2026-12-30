"""Ajustes do modo servidor (app na nuvem, acessado pelo celular).

Tudo fica desligado no app local: com as variáveis de ambiente ausentes, a
API se comporta exatamente como antes. No servidor:

* `MEGASENA_PRODUCAO=1` esconde a documentação interativa (`/api/docs`);
* `MEGASENA_PUBLICO=1` bloqueia as rotas que gravam no servidor (Caderno,
  Salvos, importar planilha, trocar o motor), para o app ficar aberto a quem
  tiver o endereço;
* `MEGASENA_MAX_SIMULACAO=N` limita o tamanho de uma simulação;
* `MEGASENA_PESADAS_SIMULTANEAS=N` põe as rotas pesadas (simular, combinar,
  diagnosticar, inferência, Bayes) numa fila com N vagas, para uma chamada
  longa não deixar o app sem resposta para as outras pessoas.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import AsyncIterator

from .. import config


# Rotas que podem ocupar um núcleo por segundos ou minutos.
ROTAS_PESADAS = frozenset({
    "/api/simulate", "/api/combine", "/api/diagnose",
    "/api/analyze", "/api/inferencia", "/api/bayes", "/api/score", "/api/por-ano",
    "/api/molduras/repeticao",
})


# Rotas que gravam (ou leem dados pessoais) no próprio servidor. No modo
# público (`MEGASENA_PUBLICO=1`) elas respondem 403: um Caderno ou uma lista
# de Salvos única no servidor seria vista e alterada por todo mundo.
PREFIXOS_PRIVADOS = ("/api/caderno", "/api/jogos")
ROTAS_ESCRITA_BLOQUEADAS = frozenset({
    ("POST", "/api/importar"),
    ("POST", "/api/backend"),
})


def bloqueada_no_publico(metodo: str, caminho: str) -> bool:
    if (metodo.upper(), caminho) in ROTAS_ESCRITA_BLOQUEADAS:
        return True
    return any(caminho == p or caminho.startswith(p + "/") for p in PREFIXOS_PRIVADOS)


class ServidorOcupado(RuntimeError):
    """Todas as vagas de cálculo pesado continuaram ocupadas durante a espera."""


class FilaPesada:
    """Até `vagas` cálculos pesados ao mesmo tempo (0 = sem limite).

    Usada no middleware HTTP: a espera é assíncrona, então quem está na fila
    não prende o event loop, e a vaga só é devolvida quando a rota termina.
    """

    def __init__(self, vagas: int = 0, espera: float = 60.0) -> None:
        self.vagas = vagas
        self.espera = espera
        self._sem = asyncio.Semaphore(vagas) if vagas > 0 else None

    @asynccontextmanager
    async def vaga(self) -> AsyncIterator[None]:
        if self._sem is None:
            yield
            return
        try:
            await asyncio.wait_for(self._sem.acquire(), timeout=self.espera)
        except asyncio.TimeoutError:
            raise ServidorOcupado(
                "o servidor está ocupado com outro cálculo pesado; tente de novo em instantes"
            ) from None
        try:
            yield
        finally:
            self._sem.release()


@dataclass(frozen=True)
class ConfigServidor:
    producao: bool = False
    publico: bool = False           # bloqueia as rotas que gravam no servidor
    max_simulacao: int = 0          # 0 = sem limite
    pesadas_simultaneas: int = 0    # 0 = sem fila
    espera_fila: float = 60.0       # segundos esperando uma vaga antes do 503
    atualizar_sozinho: bool = False  # busca resultados novos quando alguém abre o app
    aparelho: bool = False          # roda dentro do celular: aceita resultados do navegador

    @classmethod
    def do_ambiente(cls) -> "ConfigServidor":
        return cls(
            producao=config.PRODUCAO,
            publico=config.PUBLICO,
            max_simulacao=config.MAX_SIMULACAO,
            pesadas_simultaneas=config.PESADAS_SIMULTANEAS,
            atualizar_sozinho=config.ATUALIZAR_SOZINHO,
        )
