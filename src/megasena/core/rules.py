"""Regras de validação de um jogo — funções puras.

O `RuleSet` concentra *todos* os parâmetros numéricos e conjuntos usados pelas
regras. Ele é serializável (`to_dict`) e é essa serialização que alimenta os
backends C++ e Julia: os três idiomas reimplementam apenas o *algoritmo*, nunca
os *dados*. Isso mantém a paridade verificável (ver tests/test_parity.py).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

from . import historical as hist
from .constants import (
    DEZENAS_POR_JOGO,
    N_MAX,
    N_MIN,
    PADROES_VALIDOS,
    PESO_REGIAO,
    PRIMOS,
    SCORE_REGIONAL_MINIMO,
    TOLERANCIA_SCORE,
)
from .geometry import COLUNA, LINHA, QUADRANTE, REGIAO, quadrante12, quadrantes12_vazios
from .models import Validacao
from .perfil_comum import LIMITES as LIMITES_PERFIL
from .reasons import Motivo


@dataclass(frozen=True)
class RuleSet:
    """Configuração completa das regras. Imutável e serializável."""

    # --- conjuntos de referência
    primos: frozenset[int] = PRIMOS
    virada: frozenset[int] = hist.VIRADA_NAO_CAIU
    dez_nao_caiu: frozenset[int] = hist.DEZ_NAO_CAIU
    mais12: frozenset[int] = hist.SET_MAIS12
    menos12: frozenset[int] = hist.SET_MENOS12
    top4: frozenset[int] = hist.TOP4
    top10: frozenset[int] = hist.TOP10
    bot4: frozenset[int] = hist.BOT4
    bot10: frozenset[int] = hist.BOT10

    # --- limiares geométricos
    max_por_linha: int = 4
    max_por_quadrante: int = 4
    max_quadrantes_vazios: int = 2
    max_por_coluna: int = 2
    colunas_com_par_permitidas: tuple[int, ...] = (1, 2)
    max_consecutivos: int = 3          # 3+ consecutivos reprova
    max_por_regiao: int = 4            # 4+ na mesma região reprova
    min_regioes_distintas: int = 2
    max_por_diagonal: int = 4          # 5+ na mesma diagonal (passo 9 ou 11) reprova

    # 12 quadrantes (3 molduras x 4 cantos): 6 dezenas deixam de 6 a 11 vazios.
    # Aceita 6, 7, 8 e 9; o 9 é raro (3% dos jogos, só a Virada de 2024).
    max_quadrantes12_vazios: int = 9

    # --- perfil comum (ver com_perfil); os valores daqui nunca reprovam
    min_faixas: int = 1                # faixas = linhas da cartela com alguma dezena
    max_faixas: int = 6
    max_primos: int = 6

    # --- limiares de conjuntos
    virada_min: int = 0                # aceita as Viradas 2022–2024 (nenhuma dezena do conjunto)
    virada_max: int = 2
    min_mais12: int = 1
    min_menos12: int = 1
    min_top10: int = 1

    score_regional_minimo: float = SCORE_REGIONAL_MINIMO
    padroes_validos: frozenset[tuple[int, int, int]] = PADROES_VALIDOS
    peso_regiao: dict[str, float] = field(default_factory=lambda: dict(PESO_REGIAO))

    # --- filtro opcional (usado por Combinações / Auxílio)
    impares_exato: int | None = None
    primos_exato: int | None = None

    def com_impares(self, valor: int | None, primos: int | None = None) -> "RuleSet":
        """Cópia do ruleset com o filtro exato de ímpares (todas, primos incluídos)."""
        from dataclasses import replace

        return replace(self, impares_exato=valor, primos_exato=primos)

    def com_opcional(
        self, regra: str | None, impares: int | None = None, primos: int | None = None
    ) -> "RuleSet":
        """Regras pétreas + no máximo UMA regra opcional.

        As pétreas (REGRAS_PETREAS) ficam como estão. Cada opcional que não for `regra` é neutralizada com valores que
        nunca reprovam, de modo que C++ e Julia seguem o mesmo algoritmo sem
        precisar saber quais regras estão ligadas.
        """
        from dataclasses import replace

        if regra is not None and regra not in REGRAS_OPCIONAIS:
            raise ValueError(
                f"regra opcional desconhecida: {regra!r} "
                f"(use uma de: {', '.join(REGRAS_OPCIONAIS)})"
            )
        if regra == "impares" and impares is None and primos is None:
            raise ValueError(
                "a regra 'impares' precisa do número de ímpares e/ou de primos (0 a 3)"
            )
        mudancas: dict[str, Any] = {}
        if regra != "virada":
            mudancas.update(virada_min=0, virada_max=DEZENAS_POR_JOGO)
        if regra != "12m":
            mudancas.update(min_mais12=0, min_menos12=0)
        if regra != "freq":
            mudancas.update(min_top10=0)
        if regra != "colunas":
            mudancas.update(
                max_por_coluna=DEZENAS_POR_JOGO,
                colunas_com_par_permitidas=tuple(range(DEZENAS_POR_JOGO // 2 + 1)),
            )
        if regra != "score":
            mudancas.update(score_regional_minimo=0.0)
        mudancas["impares_exato"] = impares if regra == "impares" else None
        mudancas["primos_exato"] = primos if regra == "impares" else None
        return replace(self, **mudancas)

    def com_bonus(self) -> "RuleSet":
        """Regra bônus: exatamente 1 dezena inédita da Virada; as outras 5 seguem as demais regras.

        Soma-se à regra opcional escolhida. Usa os limites da regra Virada, que os
        motores C++ e Julia já conhecem.
        """
        from dataclasses import replace

        return replace(self, virada_min=1, virada_max=1)

    def com_perfil(self) -> "RuleSet":
        """Só jogos do perfil comum: 3 a 5 faixas, até 3 primos e até 2 inéditas da Virada.

        Soma-se à opcional e à regra bônus: das inéditas, vale o limite mais apertado.
        """
        from dataclasses import replace

        min_faixas, max_faixas = LIMITES_PERFIL["faixas"]
        return replace(
            self,
            min_faixas=min_faixas,
            max_faixas=max_faixas,
            max_primos=LIMITES_PERFIL["primos"][1],
            virada_max=min(self.virada_max, LIMITES_PERFIL["ineditas"][1]),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialização consumida pelos backends nativos (C++, Julia)."""
        return {
            "primos": sorted(self.primos),
            "virada": sorted(self.virada),
            "dez_nao_caiu": sorted(self.dez_nao_caiu),
            "mais12": sorted(self.mais12),
            "menos12": sorted(self.menos12),
            "top4": sorted(self.top4),
            "top10": sorted(self.top10),
            "bot4": sorted(self.bot4),
            "bot10": sorted(self.bot10),
            "max_por_linha": self.max_por_linha,
            "max_por_quadrante": self.max_por_quadrante,
            "max_quadrantes_vazios": self.max_quadrantes_vazios,
            "max_por_coluna": self.max_por_coluna,
            "colunas_com_par_permitidas": list(self.colunas_com_par_permitidas),
            "max_consecutivos": self.max_consecutivos,
            "max_por_regiao": self.max_por_regiao,
            "min_regioes_distintas": self.min_regioes_distintas,
            "max_por_diagonal": self.max_por_diagonal,
            "max_quadrantes12_vazios": self.max_quadrantes12_vazios,
            "min_faixas": self.min_faixas,
            "max_faixas": self.max_faixas,
            "max_primos": self.max_primos,
            "virada_min": self.virada_min,
            "virada_max": self.virada_max,
            "min_mais12": self.min_mais12,
            "min_menos12": self.min_menos12,
            "min_top10": self.min_top10,
            "score_regional_minimo": self.score_regional_minimo,
            "padroes_validos": [list(p) for p in sorted(self.padroes_validos)],
            "peso_regiao": self.peso_regiao,
            "impares_exato": self.impares_exato,
            "primos_exato": self.primos_exato,
            # tabelas geométricas + pesos: evitam reimplementação de fórmulas
            "linha": [LINHA[n] for n in range(N_MIN, N_MAX + 1)],
            "coluna": [COLUNA[n] for n in range(N_MIN, N_MAX + 1)],
            "quadrante": [QUADRANTE[n] for n in range(N_MIN, N_MAX + 1)],
            "quadrante12": [quadrante12(n) for n in range(N_MIN, N_MAX + 1)],
            "peso_regiao_por_numero": [
                self.peso_regiao[REGIAO[n]] for n in range(N_MIN, N_MAX + 1)
            ],
            "regiao_id": _regiao_ids(),
        }


def _regiao_ids() -> list[int]:
    rotulos = sorted(PESO_REGIAO)
    idx = {r: i for i, r in enumerate(rotulos)}
    return [idx[REGIAO[n]] for n in range(N_MIN, N_MAX + 1)]


RULESET_PADRAO = RuleSet()
"""Todas as regras ligadas (referência histórica e testes de paridade)."""

# Numeração usada na conversa com o usuário (tabela de regras do README).
REGRAS_PETREAS: dict[int, str] = {
    1: "Básico (6 dezenas de 1 a 60, sem repetir)",
    2: "PA (sem 3 ou mais seguidos)",
    3: "Linha (até 4 na mesma linha)",
    4: "Quadrantes (até 4 por quadrante, até 2 vazios)",
    9: "Padrão ímpar/par/primo",
    11: "Regiões (2+ regiões, menos de 4 na mesma)",
    13: "Diagonal (até 4 na mesma diagonal)",
    14: "12 quadrantes (de 6 a 9 vazios)",
}

# Regras opcionais: a configuração liga no máximo UMA delas.
REGRAS_OPCIONAIS: dict[str, str] = {
    "virada": "5 · Virada (até 2 do conjunto 'não caiu')",
    "12m": "6 · 12 meses (1+ de 'Mais 12m' e 1+ de 'Menos 12m')",
    "freq": "7 · FREQ (1+ das mais/menos frequentes do ano corrente)",
    "colunas": "8 · Colunas (até 2 por coluna, 1 ou 2 colunas com par)",
    "impares": "10 · Ímpares e primos (quantidade exata)",
    "score": "12 · Score regional mínimo",
}

RULESET_PETREAS = RULESET_PADRAO.com_opcional(None)
"""Só as regras pétreas, nenhuma opcional."""


# ---------------------------------------------------------------------------
# Classificação em grupos
# ---------------------------------------------------------------------------
def contar_grupos(nums: Iterable[int], rs: RuleSet = RULESET_PADRAO) -> tuple[int, int, int]:
    """(ímpares sem primos, pares sem primos, primos)."""
    nums = list(nums)
    primos = sum(1 for n in nums if n in rs.primos)
    pares_np = sum(1 for n in nums if n % 2 == 0 and n not in rs.primos)
    return len(nums) - primos - pares_np, pares_np, primos


def max_na_diagonal(nums: Iterable[int]) -> int:
    """Maior quantidade de dezenas sobre uma mesma diagonal da cartela.

    Na cartela, ↘ mantém coluna+linha constante (passo 11: 05 16 27 38 49 60)
    e ↙ mantém coluna−linha constante (passo 9: 10 19 28 37 46 55).
    """
    nums = list(nums)
    d1 = Counter(COLUNA[n] + LINHA[n] for n in nums)
    d2 = Counter(COLUNA[n] - LINHA[n] for n in nums)
    return max(max(d1.values()), max(d2.values()))


def score_regional(nums: Iterable[int], rs: RuleSet = RULESET_PADRAO) -> float:
    return sum(rs.peso_regiao[REGIAO[n]] for n in nums)


# ---------------------------------------------------------------------------
# Validação
# ---------------------------------------------------------------------------
def validar(nums: Sequence[int], rs: RuleSet = RULESET_PADRAO) -> Validacao:
    """Aplica todas as regras na ordem original do app.

    A ordem importa: a primeira regra violada é a mensagem devolvida, e o
    diagnóstico do modo Auxílio agrega essas mensagens.
    """
    nums = list(nums)

    if len(nums) != DEZENAS_POR_JOGO:
        return Validacao(
            False,
            f"Você precisa digitar exatamente {DEZENAS_POR_JOGO} números.",
            codigo=Motivo.QUANTIDADE,
        )
    if any(n < N_MIN or n > N_MAX for n in nums):
        return Validacao(
            False, f"Os números devem estar entre {N_MIN} e {N_MAX}.", codigo=Motivo.INTERVALO
        )
    if len(set(nums)) != DEZENAS_POR_JOGO:
        return Validacao(False, "Não pode repetir número.", codigo=Motivo.REPETIDO)

    # --- progressão aritmética de razão 1
    s = sorted(nums)
    run = 1
    for i in range(1, len(s)):
        if s[i] == s[i - 1] + 1:
            run += 1
            if run >= rs.max_consecutivos:
                return Validacao(
                    False,
                    "Regra PA: não pode ter sequência consecutiva (razão=1) com "
                    f"{rs.max_consecutivos}+ números.",
                    codigo=Motivo.PA_CONSECUTIVA,
                )
        else:
            run = 1

    # --- linhas
    if max(Counter(LINHA[n] for n in nums).values()) > rs.max_por_linha:
        return Validacao(
            False,
            f"Regra de linha: no máximo {rs.max_por_linha} números na mesma linha.",
            codigo=Motivo.LINHA_EXCEDIDA,
        )

    # --- quadrantes
    contq = Counter(QUADRANTE[n] for n in nums)
    if max(contq.values()) > rs.max_por_quadrante:
        return Validacao(
            False,
            f"Regra Quadrantes: no máximo {rs.max_por_quadrante} números em um único quadrante.",
            codigo=Motivo.QUADRANTE_EXCEDIDO,
        )
    vazios = sum(1 for q in (1, 2, 3, 4) if contq.get(q, 0) == 0)
    if vazios > rs.max_quadrantes_vazios:
        return Validacao(
            False,
            f"Regra Quadrantes: não aceitar mais de {rs.max_quadrantes_vazios} quadrantes vazios.",
            codigo=Motivo.QUADRANTES_VAZIOS,
        )

    # --- conjunto Virada
    if rs.virada:
        c = sum(1 for n in nums if n in rs.virada)
        if c < rs.virada_min or c > rs.virada_max:
            if rs.virada_min == rs.virada_max == 1:
                return Validacao(
                    False,
                    f"Regra bônus: precisa ter exatamente 1 dezena que nunca saiu na Virada (tem {c}).",
                    codigo=Motivo.VIRADA,
                )
            return Validacao(
                False,
                f"Regra Virada: precisa ter de {rs.virada_min} a {rs.virada_max} números "
                "do conjunto 'Virada (não caiu)'.",
                codigo=Motivo.VIRADA,
            )

    # --- janelas de 12 meses
    if rs.mais12 and sum(1 for n in nums if n in rs.mais12) < rs.min_mais12:
        return Validacao(
            False,
            "Regra 12m: precisa ter pelo menos 1 número do grupo 'Mais 12 meses'.",
            codigo=Motivo.MAIS_12M,
        )
    if rs.menos12 and sum(1 for n in nums if n in rs.menos12) < rs.min_menos12:
        return Validacao(
            False,
            "Regra 12m: precisa ter pelo menos 1 número do grupo 'Menos 12 meses'.",
            codigo=Motivo.MENOS_12M,
        )

    # --- frequência do ano corrente (extremos: mais ou menos frequentes)
    freq_extremos = rs.top10 | rs.bot10
    if freq_extremos and sum(1 for n in nums if n in freq_extremos) < rs.min_top10:
        return Validacao(
            False,
            "Regra FREQ: precisa ter pelo menos 1 número do TOP10 (mais/menos frequentes do ano corrente).",
            codigo=Motivo.TOP10,
        )

    # --- colunas
    ccols = Counter(COLUNA[n] for n in nums)
    if max(ccols.values()) > rs.max_por_coluna:
        return Validacao(
            False,
            f"Regra de colunas: não pode ter {rs.max_por_coluna + 1}+ números na mesma coluna.",
            codigo=Motivo.COLUNA_EXCEDIDA,
        )
    colunas_com_2 = sum(1 for v in ccols.values() if v == 2)
    if colunas_com_2 not in rs.colunas_com_par_permitidas:
        return Validacao(
            False,
            "Regra de colunas: precisa ter exatamente 1 coluna com 2 números OU "
            "2 colunas com 2 números.",
            codigo=Motivo.COLUNAS_COM_PAR,
        )

    # --- padrão (ímpares puros, pares puros, primos)
    padrao = contar_grupos(nums, rs)
    if padrao not in rs.padroes_validos:
        return Validacao(
            False,
            f"Padrão (impares_sem_primos, pares_sem_primos, primos)={padrao} não permitido.",
            padrao=padrao,
            codigo=Motivo.PADRAO_INVALIDO,
        )

    n_impares = sum(1 for n in nums if n % 2 == 1)  # primos ímpares contam
    if rs.impares_exato is not None and n_impares != rs.impares_exato:
        return Validacao(
            False,
            f"Regra 10: precisa ter EXATAMENTE {rs.impares_exato} dezenas ímpares "
            f"(tem {n_impares}; primos ímpares contam).",
            padrao=padrao,
            codigo=Motivo.IMPARES_EXATO,
        )
    if rs.primos_exato is not None and padrao[2] != rs.primos_exato:
        return Validacao(
            False,
            f"Regra 10: precisa ter EXATAMENTE {rs.primos_exato} primos (tem {padrao[2]}).",
            padrao=padrao,
            codigo=Motivo.IMPARES_EXATO,
        )

    # --- dispersão regional
    cr = Counter(REGIAO[n] for n in nums)
    if len(cr) < rs.min_regioes_distintas:
        return Validacao(
            False,
            "Concentrado demais: caiu em apenas 1 região.",
            padrao=padrao,
            codigo=Motivo.REGIAO_UNICA,
        )
    if max(cr.values()) >= rs.max_por_regiao:
        return Validacao(
            False,
            f"Concentrado demais: {rs.max_por_regiao} ou mais números na mesma região.",
            padrao=padrao,
            codigo=Motivo.REGIAO_CONCENTRADA,
        )

    reg = score_regional(nums, rs)
    # tolerância: a soma em ponto flutuante de pesos 0,1 pode dar 6.1999… em vez de 6.2
    if reg < rs.score_regional_minimo - TOLERANCIA_SCORE:
        return Validacao(
            False,
            f"Score regional baixo: {reg:.2f} < {rs.score_regional_minimo:.2f}.",
            score_regional=reg,
            padrao=padrao,
            codigo=Motivo.SCORE_REGIONAL_BAIXO,
        )

    # --- diagonais da cartela 10x6 (↘ passo 11 e ↙ passo 9), sem dar a volta
    if max_na_diagonal(nums) > rs.max_por_diagonal:
        return Validacao(
            False,
            f"Regra Diagonal: no máximo {rs.max_por_diagonal} números na mesma diagonal.",
            score_regional=reg,
            padrao=padrao,
            codigo=Motivo.DIAGONAL_EXCEDIDA,
        )

    # --- perfil comum
    faixas = len({LINHA[n] for n in nums})
    if not rs.min_faixas <= faixas <= rs.max_faixas:
        return Validacao(
            False,
            f"Perfil comum: precisa ocupar de {rs.min_faixas} a {rs.max_faixas} faixas "
            f"(linhas da cartela); ocupa {faixas}.",
            score_regional=reg,
            padrao=padrao,
            codigo=Motivo.FAIXAS,
        )
    if padrao[2] > rs.max_primos:
        return Validacao(
            False,
            f"Perfil comum: no máximo {rs.max_primos} primos (tem {padrao[2]}).",
            score_regional=reg,
            padrao=padrao,
            codigo=Motivo.PRIMOS_EXCEDIDOS,
        )

    # --- 12 quadrantes (3 molduras x 4 cantos)
    vazios12 = quadrantes12_vazios(nums)
    if vazios12 > rs.max_quadrantes12_vazios:
        return Validacao(
            False,
            f"Regra dos 12 quadrantes: precisa deixar de 6 a {rs.max_quadrantes12_vazios} vazios "
            f"(deixa {vazios12}: as dezenas estão concentradas em {12 - vazios12}).",
            score_regional=reg,
            padrao=padrao,
            codigo=Motivo.QUADRANTES_12_VAZIOS,
        )

    return Validacao(
        True, f"Aprovado! reg={reg:.2f}", score_regional=reg, padrao=padrao, codigo=Motivo.OK
    )
