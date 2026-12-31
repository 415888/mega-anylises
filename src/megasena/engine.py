"""Motor de aplicação: orquestra núcleo, backends e repositório.

Camada única de casos de uso, consumida tanto pela GUI quanto pela CLI. É aqui
que "gerar combinações", "simular" e "diagnosticar um pool" existem — as
interfaces só apresentam o resultado.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace
from datetime import date
from itertools import combinations
from math import comb
from pathlib import Path
from typing import Sequence

from . import config
from .backends import obter_backend
from .backends.base import Backend
from .core import sugestao
from .core.constants import DEZENAS_POR_JOGO, UNIVERSO
from .core.historical import SET_MAIS12, SET_MENOS12, build_rank_sets
from .core.models import Jogo, JogoPontuado, ResultadoBusca, Validacao
from .core.repository import JogoRepository
from .core.rules import RULESET_PADRAO, RuleSet, validar
from .core.scoring import SCORE_PADRAO, ScoreConfig, perfil, score_heuristico


# Sorteios até desistir de gerar um jogo. Os pedidos possíveis acham em bem menos;
# chega ao fim só o que nenhum jogo atende, como 0 ímpares e 0 primos juntos.
TENTATIVAS_GERAR = 20_000
TENTATIVAS_COMPLETAR = 3_000   # por etapa: com o perfil comum e, se não der, sem ele


@dataclass
class Diagnostico:
    """Saída do modo Auxílio: o que impede o pool de gerar jogos válidos."""

    pool: list[int]
    resultado: ResultadoBusca
    numeros_inuteis: list[int] = field(default_factory=list)
    sugestoes: list[str] = field(default_factory=list)

    @property
    def total_combinacoes(self) -> int:
        return self.resultado.avaliados


class MegaSenaEngine:
    """Fachada da aplicação."""

    def __init__(
        self,
        caminho_dados: str | None = None,
        backend: str = config.BACKEND_PADRAO,
        ruleset: RuleSet = RULESET_PADRAO,
        score_cfg: ScoreConfig = SCORE_PADRAO,
    ):
        config.garantir_diretorios()
        self.repo = JogoRepository(caminho_dados or config.ARQUIVO_JOGOS)
        self.ruleset = ruleset
        # Regra opcional ligada por padrão (None = só as pétreas). Cada chamada
        # pode trocar via `regra_opcional`; ver core.rules.REGRAS_OPCIONAIS.
        self.regra_opcional: str | None = None
        self.score_cfg = score_cfg
        self._nome_backend = backend
        self._backend: Backend | None = None
        # Ano das frequências (top/bottom 10 e 4). Começa na tabela fixa de 2025
        # e passa a vir do banco quando `sincronizar_frequencia` é chamado.
        self.frequencia: dict | None = None
        self._chave_frequencia: tuple | None = None
        self._chave_virada: tuple | None = None

    # -- backend -----------------------------------------------------------
    @property
    def backend(self) -> Backend:
        if self._backend is None:
            self._backend = obter_backend(self._nome_backend)
        return self._backend

    def usar_backend(self, nome: str) -> Backend:
        self._nome_backend = nome
        self._backend = None
        return self.backend

    # -- frequências do ano corrente ---------------------------------------
    def sincronizar_frequencia(self, caminho_db: str | Path | None = None) -> dict | None:
        """Troca top/bottom 4 e 10 pelas frequências do ano corrente no banco.

        Usa o ano do relógio; se ele ainda não tem sorteio, o ano do último
        concurso. Só relê o banco quando o arquivo muda ou o ano vira, então
        pode ser chamado a cada requisição. Sem banco, mantém o que já havia.
        """
        from .db import ler_frequencia_ano

        caminho = Path(caminho_db or config.ARQUIVO_DB)
        try:
            mtime = caminho.stat().st_mtime_ns
        except OSError:
            return self.frequencia
        chave = (str(caminho), mtime, date.today().year)
        if chave == self._chave_frequencia:
            return self.frequencia
        info = ler_frequencia_ano(caminho)
        self._chave_frequencia = chave
        if info is None:
            return self.frequencia
        top4, top10, bot4, bot10 = build_rank_sets(info["freq"])
        self.ruleset = replace(self.ruleset, top4=top4, top10=top10, bot4=bot4, bot10=bot10)
        self.frequencia = {k: v for k, v in info.items() if k != "freq"}
        self.frequencia["freq"] = [info["freq"][n] for n in UNIVERSO]
        return self.frequencia

    def sincronizar_virada(self, caminho_db: str | Path | None = None) -> frozenset[int]:
        """Recalcula as dezenas inéditas na Virada com as edições do banco.

        Sem banco, ou com um banco em que falta alguma edição, mantém o
        conjunto que já havia. Só relê quando o arquivo muda.
        """
        from .db import ler_viradas

        caminho = Path(caminho_db or config.ARQUIVO_DB)
        try:
            chave = (str(caminho), caminho.stat().st_mtime_ns)
        except OSError:
            return self.ruleset.virada
        if chave != self._chave_virada:
            self._chave_virada = chave
            edicoes = ler_viradas(caminho)
            if edicoes:
                saiu = {n for ed in edicoes for n in ed["dezenas"]}
                self.ruleset = replace(self.ruleset, virada=frozenset(UNIVERSO) - saiu)
        return self.ruleset.virada

    @property
    def ano_frequencia(self) -> int:
        return self.frequencia["ano"] if self.frequencia else 2025

    # -- configuração das regras -------------------------------------------
    def regras(
        self,
        impares: int | None = None,
        regra_opcional: str | None = None,
        primos: int | None = None,
        regra_bonus: bool = False,
        perfil_comum: bool = False,
    ) -> RuleSet:
        """Pétreas + no máximo uma opcional.

        `impares` sozinho equivale a escolher a opcional "impares" (mantém
        a API antiga). Pedir outra opcional junto com `impares` é erro,
        porque só uma opcional pode valer por vez. `regra_bonus` soma-se a
        qualquer uma delas (ver RuleSet.com_bonus), e `perfil_comum` também
        (ver RuleSet.com_perfil).
        """
        regra = regra_opcional if regra_opcional is not None else self.regra_opcional
        if impares is not None or primos is not None:
            if regra not in (None, "impares"):
                raise ValueError(
                    "só uma regra opcional por vez: escolha 'impares' ou "
                    f"'{regra}', não as duas"
                )
            regra = "impares"
        rs = self.ruleset.com_opcional(regra, impares, primos)
        if regra_bonus:
            rs = rs.com_bonus()
        return rs.com_perfil() if perfil_comum else rs

    # -- validação de um jogo isolado --------------------------------------
    def validar(
        self,
        nums: Sequence[int],
        impares: int | None = None,
        regra_opcional: str | None = None,
        primos: int | None = None,
        regra_bonus: bool = False,
    ) -> Validacao:
        return validar(nums, self.regras(impares, regra_opcional, primos, regra_bonus))

    def gerar(
        self,
        impares: int | None = None,
        regra_opcional: str | None = None,
        primos: int | None = None,
        regra_bonus: bool = False,
        rng: random.Random | None = None,
        excluir: Sequence[int] = (),
    ) -> list[int]:
        """Seis dezenas ao acaso entre os jogos que passam nas regras e no perfil comum.

        Sorteia como a Caixa e descarta o que não serve, então todos os jogos
        aceitos têm a mesma chance de sair. Pelas pétreas e pelo perfil passam
        cerca de 8 em cada 10 sorteios.

        `excluir` tira dezenas da urna. Se as que sobram não formam nenhum jogo
        do perfil comum (sem os primos, por exemplo), valem só as regras.
        """
        rng = rng or random.SystemRandom()
        if regra_bonus and not self.ruleset.virada:
            raise ValueError("todas as dezenas já saíram na Virada: a regra bônus não se aplica")
        urna = [n for n in UNIVERSO if n not in set(excluir)]
        if len(urna) < DEZENAS_POR_JOGO:
            raise ValueError("sobraram menos de 6 dezenas: devolva algumas das excluídas")
        if regra_bonus and not self.ruleset.virada & set(urna):
            raise ValueError("a regra bônus pede 1 dezena inédita da Virada (★), e você excluiu todas: "
                             "devolva uma ou desligue a regra")
        # com poucas dezenas, olha todos os jogos: assim o "não existe" é certeza
        poucos = comb(len(urna), DEZENAS_POR_JOGO) <= TENTATIVAS_GERAR
        for perfil_comum in (True, False) if excluir else (True,):
            rs = self.regras(impares, regra_opcional, primos, regra_bonus, perfil_comum=perfil_comum)
            if poucos:
                jogos = list(combinations(urna, DEZENAS_POR_JOGO))
                rng.shuffle(jogos)
            else:
                jogos = (sorted(rng.sample(urna, DEZENAS_POR_JOGO)) for _ in range(TENTATIVAS_GERAR))
            for nums in jogos:
                if validar(nums, rs).ok:
                    return list(nums)
        if poucos:
            raise ValueError("nenhum jogo com as dezenas que sobraram passa nas regras: devolva algumas das excluídas")
        if excluir:
            raise ValueError("não achei um jogo que passe nas regras sem as dezenas excluídas: devolva algumas")
        raise ValueError("não achei um jogo que passe nas regras; tente de novo ou mude a regra opcional")

    def sugerir_quadrantes(
        self, quantos: int, marcadas: Sequence[int] = (), rng: random.Random | None = None,
        excluir: Sequence[int] = (), **regras,
    ) -> list[str]:
        """Quadrantes para acender na cartela (ver core/sugestao.py).

        Sorteia um jogo válido com aquele número de quadrantes e devolve só os
        quadrantes dele: assim a sugestão sempre tem ao menos um jogo que passa.
        """
        rng = rng or random.SystemRandom()
        opcoes = sugestao.conjuntos(quantos, marcadas, excluir)
        lista, pesos = list(opcoes), list(opcoes.values())
        return list(self._completar(lambda: rng.choices(lista, pesos)[0], marcadas, rng, regras, excluir)[0])

    def completar_quadrantes(
        self, quadrantes: Sequence[str], marcadas: Sequence[int] = (),
        rng: random.Random | None = None, excluir: Sequence[int] = (), **regras,
    ) -> list[int]:
        """Completa o jogo dentro dos quadrantes acesos, respeitando as regras."""
        return self._completar(lambda: quadrantes, marcadas, rng or random.SystemRandom(), regras, excluir)[1]

    def _completar(self, escolher, marcadas, rng, regras, excluir):
        if set(marcadas) & set(excluir):
            raise ValueError("há dezena marcada e excluída ao mesmo tempo: escolha uma das duas")
        # prefere o perfil comum, como `gerar`; as marcadas podem já ter saído dele
        for perfil_comum in (True, False):
            rs = self.regras(**regras, perfil_comum=perfil_comum)
            for _ in range(TENTATIVAS_COMPLETAR):
                quadrantes = escolher()
                jogo = sugestao.completar(quadrantes, marcadas, rng, excluir)
                if validar(jogo, rs).ok:
                    return quadrantes, jogo
        raise ValueError("não achei um jogo com essas dezenas que passe nas regras; tire alguma ou mude as regras"
                         + (", ou devolva excluídas" if excluir else ""))

    def pontuar(self, nums: Sequence[int], score_regional: float) -> float:
        return score_heuristico(nums, score_regional, self.ruleset, self.score_cfg)

    def perfil(self, nums: Sequence[int]) -> dict[str, int]:
        return perfil(nums, self.ruleset)

    def descrever(self, nums: Sequence[int]) -> str:
        """Linha de status pronta para a GUI/CLI."""
        v = self.validar(nums)
        if not v.ok:
            return v.motivo
        sc = self.pontuar(nums, v.score_regional)
        i, p, r = v.padrao
        return (
            f"Aprovado! reg={v.score_regional:.2f} | anal={sc:.2f} | "
            f"(impNP={i}, parNP={p}, prim={r})"
        )

    # -- casos de uso ------------------------------------------------------
    def combinacoes(
        self,
        pool: Sequence[int],
        top_k: int = 15,
        impares: int | None = None,
        excluir_salvos: bool = True,
        regra_opcional: str | None = None,
        primos: int | None = None,
        regra_bonus: bool = False,
        perfil_comum: bool = False,
    ) -> ResultadoBusca:
        """Enumera C(len(pool), 6) e devolve o Top-K aprovado."""
        rs = self.regras(impares, regra_opcional, primos, regra_bonus, perfil_comum)
        return self.backend.enumerar(
            pool,
            top_k=top_k,
            rs=rs,
            cfg=self.score_cfg,
            excluir=self.repo.chaves() if excluir_salvos else set(),
        )

    def simular(
        self,
        n: int,
        top_k: int = 10,
        seed: int | None = None,
        regra_opcional: str | None = None,
        impares: int | None = None,
        primos: int | None = None,
        pesos: dict[int, float] | None = None,
        regra_bonus: bool = False,
        perfil_comum: bool = False,
    ) -> ResultadoBusca:
        """`pesos` (dezena -> peso) faz o sorteio ponderado; só o motor Python
        implementa, então com pesos ele é usado qualquer que seja o motor atual."""
        rs = self.regras(impares, regra_opcional, primos, regra_bonus, perfil_comum)
        if pesos is not None:
            from .backends.python_backend import PythonBackend

            return PythonBackend().simular(
                n, top_k=top_k, rs=rs, cfg=self.score_cfg, seed=seed, pesos=pesos,
            )
        return self.backend.simular(
            n, top_k=top_k, rs=rs, cfg=self.score_cfg, seed=seed,
        )

    def auxiliar(
        self,
        pool: Sequence[int],
        top_k: int = 10,
        impares: int | None = None,
        regra_opcional: str | None = None,
        primos: int | None = None,
        regra_bonus: bool = False,
        perfil_comum: bool = False,
    ) -> Diagnostico:
        """Enumera coletando motivos e explica por que o pool trava."""
        pool = sorted(set(pool))
        rs = self.regras(impares, regra_opcional, primos, regra_bonus, perfil_comum)
        resultado = self.backend.enumerar(
            pool, top_k=top_k, rs=rs, cfg=self.score_cfg, coletar_motivos=True
        )
        inuteis = sorted(set(pool) - resultado.numeros_vistos)
        return Diagnostico(
            pool=list(pool),
            resultado=resultado,
            numeros_inuteis=inuteis,
            sugestoes=self.sugestoes(
                pool, impares, regra_opcional, primos, regra_bonus
            ),
        )

    # -- sugestões ---------------------------------------------------------
    def sugestoes(
        self,
        pool: Sequence[int],
        impares: int | None = None,
        regra_opcional: str | None = None,
        primos: int | None = None,
        regra_bonus: bool = False,
    ) -> list[str]:
        rs = self.ruleset
        ativa = "impares" if (impares is not None or primos is not None) else (
            regra_opcional if regra_opcional is not None else self.regra_opcional
        )
        conj = set(pool)
        out: list[str] = []

        def faltando(nome: str, alvo: frozenset[int], limite: int = 20) -> None:
            if alvo and not (conj & alvo):
                amostra = sorted(alvo)[:limite]
                reticencias = " ..." if len(alvo) > limite else "."
                out.append(
                    f"• Nenhum número do conjunto {nome}. Adicione 1 entre: "
                    + ", ".join(f"{n:02d}" for n in amostra)
                    + reticencias
                )

        if regra_bonus and rs.virada:
            if not conj & rs.virada:
                out.append(
                    "• Regra bônus: falta uma dezena que nunca saiu na Virada. Adicione 1 entre: "
                    + ", ".join(f"{n:02d}" for n in sorted(rs.virada)) + "."
                )
            elif len(conj - rs.virada) < 5:
                out.append(
                    "• Regra bônus: cada jogo leva só 1 inédita da Virada, então o conjunto "
                    "precisa de pelo menos 5 dezenas que já saíram nela."
                )

        # só a regra opcional ligada pode travar o pool por falta de conjunto
        if ativa == "virada":
            faltando("VIRADA", rs.virada)
        if ativa == "12m":
            faltando("MAIS12", SET_MAIS12)
            faltando("MENOS12", SET_MENOS12)
        if ativa == "freq":
            faltando(f"FREQ {self.ano_frequencia} (mais/menos frequentes)", rs.top10 | rs.bot10)

        n_imp = sum(1 for n in pool if n % 2 == 1 and n not in rs.primos)
        n_par = sum(1 for n in pool if n % 2 == 0 and n not in rs.primos)
        n_pri = sum(1 for n in pool if n in rs.primos)

        viavel = any(
            n_imp >= i and n_par >= p and n_pri >= r for (i, p, r) in rs.padroes_validos
        )
        if not viavel:
            out.append(
                "• Nenhum PADRÃO (impNP, parNP, primos) é alcançável com este pool.\n"
                f"  Disponível: impNP={n_imp}, parNP={n_par}, primos={n_pri}."
            )

        if impares is not None:
            n_impares = sum(1 for n in pool if n % 2 == 1)
            n_pares = len(conj) - n_impares
            out.append(
                f"• Filtro ativo: o jogo deve ter EXATAMENTE {impares} "
                "dezenas ímpares (os primos ímpares contam como ímpares)."
            )
            if n_impares < impares:
                out.append(
                    f"  ⚠ O pool só tem {n_impares} ímpares — impossível atingir "
                    f"{impares}."
                )
            elif n_pares < 6 - impares:
                out.append(
                    f"  ⚠ O pool só tem {n_pares} pares — impossível completar "
                    f"{6 - impares} pares."
                )
        if primos is not None:
            n_primos = sum(1 for n in pool if n in rs.primos)
            out.append(f"• Filtro ativo: o jogo deve ter EXATAMENTE {primos} primos.")
            if n_primos < primos:
                out.append(
                    f"  ⚠ O pool só tem {n_primos} primos — impossível atingir {primos}."
                )

        if not out:
            out.append(
                "• Pool viável nos conjuntos. Se ainda não aparecerem jogos válidos, "
                "o bloqueio tende a ser colunas/quadrantes/PA/linhas."
            )
        return out

    # -- persistência ------------------------------------------------------
    def salvar(self, nums: Sequence[int], origem: str = "megasena") -> tuple[bool, str]:
        v = self.validar(nums)
        if not v.ok:
            return False, f"Jogo não aprovado: {v.motivo}"

        jogo = Jogo(
            id=self.repo.proximo_id(),
            numeros=sorted(nums),
            score_regional=round(v.score_regional, 4),
            score_analise=round(self.pontuar(nums, v.score_regional), 4),
            origem=origem,
        )
        if not self.repo.adicionar(jogo):
            return False, "Esse jogo já existe no arquivo. Não salvei duplicado."
        return True, f"Jogo #{jogo.id} salvo em {self.repo.caminho.name}."

    def salvar_lote(self, jogos: Sequence[JogoPontuado], origem: str = "lote") -> int:
        salvos = 0
        for j in jogos:
            ok, _ = self.salvar(j.numeros, origem=origem)
            salvos += int(ok)
        return salvos

    # -- estatísticas rápidas dos salvos -----------------------------------
    def frequencias_salvas(self) -> dict[int, int]:
        freq = {n: 0 for n in UNIVERSO}
        for jogo in self.repo:
            for n in jogo.numeros:
                if n in freq:
                    freq[n] += 1
        return freq
