"""Persistência única de jogos (jogos_megasena.json).

Antes, GUI e analisador liam o mesmo arquivo com parsers diferentes. Agora há
um só ponto de verdade, tolerante aos formatos legados:
  - lista de objetos            [{"numeros": [...]}, ...]
  - objeto com chave "jogos"    {"jogos": [...]}
  - chaves alternativas         numeros | dezenas | nums
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Iterator

from .constants import DEZENAS_POR_JOGO, N_MAX, N_MIN
from .models import Jogo


class JogoRepository:
    def __init__(self, caminho: str | Path):
        self.caminho = Path(caminho)
        self._jogos: list[Jogo] = []
        self.carregar()

    # -- leitura -----------------------------------------------------------
    def carregar(self) -> list[Jogo]:
        self._jogos = []
        if not self.caminho.exists():
            return self._jogos

        try:
            raw = json.loads(self.caminho.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return self._jogos

        if isinstance(raw, dict):
            itens = raw.get("jogos") or raw.get("jogos_gerados") or []
        elif isinstance(raw, list):
            itens = raw
        else:
            itens = []

        for item in itens:
            if not isinstance(item, dict):
                continue
            try:
                jogo = Jogo.from_dict(item)
            except (TypeError, ValueError):
                continue
            if self._dezenas_validas(jogo.numeros):
                self._jogos.append(jogo)

        return self._jogos

    @staticmethod
    def _dezenas_validas(nums: list[int], minimo: int = DEZENAS_POR_JOGO) -> bool:
        return (
            len(nums) >= minimo
            and len(set(nums)) == len(nums)
            and all(N_MIN <= n <= N_MAX for n in nums)
        )

    # -- consultas ---------------------------------------------------------
    def __iter__(self) -> Iterator[Jogo]:
        return iter(self._jogos)

    def __len__(self) -> int:
        return len(self._jogos)

    @property
    def jogos(self) -> list[Jogo]:
        return list(self._jogos)

    def chaves(self) -> set[tuple[int, ...]]:
        """Conjunto de jogos já salvos, para deduplicação nas buscas."""
        return {j.chave for j in self._jogos if len(j.numeros) == DEZENAS_POR_JOGO}

    def sorteios(self) -> list[list[int]]:
        """Formato consumido pelo analisador estatístico."""
        return [sorted(j.numeros) for j in self._jogos]

    def proximo_id(self) -> int:
        return max((j.id for j in self._jogos), default=0) + 1

    def contem(self, nums: Iterable[int]) -> bool:
        return tuple(sorted(nums)) in self.chaves()

    # -- escrita -----------------------------------------------------------
    def adicionar(self, jogo: Jogo) -> bool:
        """Retorna False se já existia (não grava duplicado)."""
        if self.contem(jogo.numeros):
            return False
        self._jogos.append(jogo)
        self.salvar()
        return True

    def remover(self, jogo_id: int) -> bool:
        """Retorna False se nenhum jogo com esse id existia."""
        restante = [j for j in self._jogos if j.id != jogo_id]
        if len(restante) == len(self._jogos):
            return False
        self._jogos = restante
        self.salvar()
        return True

    def remover_varios(self, ids: Iterable[int]) -> set[int]:
        """Remove de uma vez (uma só gravação) e devolve os ids que existiam."""
        removidos = set(ids) & {j.id for j in self._jogos}
        if removidos:
            self._jogos = [j for j in self._jogos if j.id not in removidos]
            self.salvar()
        return removidos

    def salvar(self) -> None:
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        payload = [j.as_dict() for j in self._jogos]
        self.caminho.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
