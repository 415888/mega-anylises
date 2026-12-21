"""Roleta Qmaternion — os cartões do estudo como polígonos sobrepostos.

Cada cartão Xi vira uma camada: um polígono regular de L lados, todos
concêntricos e empilhados na ordem que o usuário escolher. Cada face da
camada mostra o peso ci do cartão ou é um furo. O ponteiro lê uma face de
cada camada, e a soma dos pesos visíveis é

    Q = 32·X1 + 1·X2 + 16·X3 + 2·X4 + 8·X5 + 4·X6

ou seja, um número de 0 a 63. A Mega-Sena vai de 1 a 60, então sobram
quatro resultados "fantasmas" (0, 61, 62 e 63). Há duas regras para eles:

* ``"girar"`` — gira de novo. Com o peso em metade das faces de cada camada,
  cada bit sai com chance 1/2, as 64 combinações são equiprováveis e cada
  dezena fica com chance exata de 1/60 (roleta honesta).
* ``"trocar"`` — 0→1, 61→2, 62→3, 63→4. Nenhum giro se perde, mas as dezenas
  1 a 4 passam a ter duas combinações cada: saem com chance 2/64, o dobro
  das outras (1/64). A roleta fica viciada, e o Monte Carlo mostra isso.

Com o peso em só uma face (como as placas do vídeo do Museu da Matemática),
cada bit sai com chance 1/L e dezenas com poucos bits (1, 2, 4, 8...)
dominam. A distribuição exata de cada configuração está em
:func:`distribuicao`.
"""

from __future__ import annotations

import random
from fractions import Fraction
from itertools import product

PESOS = (32, 1, 16, 2, 8, 4)  # c1..c6, na ordem do estudo Qmaternion
NOMES = {32: "X1", 1: "X2", 16: "X3", 2: "X4", 8: "X5", 4: "X6"}
TROCA = {0: 1, 61: 2, 62: 3, 63: 4}
LADOS = (4, 6, 8, 10, 12)
FACES = ("metade", "uma")
FORA = ("girar", "trocar")
N = 60


def _checar(lados: int, faces: str, fora: str) -> None:
    if lados not in LADOS:
        raise ValueError(f"lados deve ser um de {LADOS}")
    if faces not in FACES:
        raise ValueError(f"faces deve ser um de {FACES}")
    if fora not in FORA:
        raise ValueError(f"fora deve ser um de {FORA}")


def bin_de(valor: int) -> str:
    """Notação BIN de 0..63 na ordem X1..X6 (ex.: 1 → '010000', 2 → '000100')."""
    if not 0 <= valor <= 63:
        raise ValueError("o valor vai de 0 a 63")
    return "".join(str((valor // w) % 2) for w in PESOS)


def valor_de(bits: str) -> int:
    """Inverso de :func:`bin_de`: '011101' → 23."""
    if len(bits) != len(PESOS) or set(bits) - {"0", "1"}:
        raise ValueError("o BIN tem 6 dígitos 0/1, na ordem X1..X6")
    return sum(w for w, b in zip(PESOS, bits) if b == "1")


def tabela_bin() -> list[dict]:
    """A mesma tabela que o banco guarda em `qmaternion_bin`, calculada aqui."""
    linhas = []
    for v in range(64):
        b = bin_de(v)
        linhas.append({
            "valor": v, "bin": b, **{f"x{i + 1}": int(c) for i, c in enumerate(b)},
            "cartoes": b.count("1"), "valida": int(1 <= v <= N), "troca_para": TROCA.get(v),
        })
    return linhas


def faces_com_peso(lados: int = 6, faces: str = "metade") -> list[bool]:
    """Quais faces de uma camada mostram o peso (as outras são furos).

    "metade" alterna peso e furo, começando pela face 0; "uma" põe o peso só
    na face 0, como as placas do vídeo.
    """
    _checar(lados, faces, "girar")
    return [k % 2 == 0 if faces == "metade" else k == 0 for k in range(lados)]


def resolver(total: int, fora: str = "girar") -> int | None:
    """Dezena final de um giro; None quando a regra manda girar de novo."""
    if 1 <= total <= N:
        return total
    if fora == "trocar" and total in TROCA:
        return TROCA[total]
    return None


def chance_bit(lados: int = 6, faces: str = "metade") -> Fraction:
    """Chance de uma camada parar com o peso sob o ponteiro."""
    f = faces_com_peso(lados, faces)
    return Fraction(sum(f), len(f))


def distribuicao(lados: int = 6, faces: str = "metade", fora: str = "girar") -> dict[int, Fraction]:
    """Probabilidade exata de cada dezena 1..60, já descontados os giros repetidos."""
    _checar(lados, faces, fora)
    p = chance_bit(lados, faces)
    massa: dict[int, Fraction] = {n: Fraction(0) for n in range(1, N + 1)}
    for bits in product((0, 1), repeat=len(PESOS)):
        total = sum(w * b for w, b in zip(PESOS, bits))
        uns = sum(bits)
        pr = p**uns * (1 - p) ** (len(PESOS) - uns)
        d = resolver(total, fora)
        if d is not None:
            massa[d] += pr
    soma = sum(massa.values())
    return {n: m / soma for n, m in massa.items()}


def uniforme(lados: int = 6, faces: str = "metade", fora: str = "girar") -> bool:
    """True se todas as dezenas saem com chance exata de 1/60."""
    return all(v == Fraction(1, N) for v in distribuicao(lados, faces, fora).values())


def girar(rng: random.Random, lados: int = 6, faces: str = "metade") -> dict:
    """Um giro: a face sob o ponteiro em cada camada e a soma Q (0..63)."""
    f = faces_com_peso(lados, faces)
    paradas = {w: rng.randrange(lados) for w in PESOS}
    visiveis = {w: (w if f[k] else 0) for w, k in paradas.items()}
    return {"faces": paradas, "visiveis": visiveis, "total": sum(visiveis.values())}


def sortear_dezena(rng: random.Random, lados: int = 6, faces: str = "metade",
                   fora: str = "girar") -> tuple[int, int]:
    """Gira até sair uma dezena; devolve (dezena, giros usados)."""
    _checar(lados, faces, fora)
    giros = 0
    while True:
        giros += 1
        d = resolver(girar(rng, lados, faces)["total"], fora)
        if d is not None:
            return d, giros


def sortear_jogo(rng: random.Random, k: int = 6, lados: int = 6, faces: str = "metade",
                 fora: str = "girar") -> list[int]:
    """k dezenas diferentes, giradas uma a uma (repetidas são descartadas)."""
    jogo: set[int] = set()
    while len(jogo) < k:
        jogo.add(sortear_dezena(rng, lados, faces, fora)[0])
    return sorted(jogo)


# ---------------------------------------------------------------------------
# Regras da cartela sobre o jogo da roleta
# ---------------------------------------------------------------------------
def interferem(jogo, validar) -> list[int]:
    """Dezenas do jogo que causam a reprovação pelas regras da cartela.

    ``validar`` recebe 6 dezenas e devolve uma ``Validacao`` (as mesmas regras
    da aba Jogar). Uma dezena interfere quando trocá-la por alguma outra tira o
    jogo da regra que o reprovou sem cair numa regra anterior: o novo jogo é
    aprovado ou só reprova numa regra avaliada depois (os códigos de
    ``core.reasons.Motivo`` seguem a ordem de avaliação). Se nenhuma troca de
    uma dezena só resolve, todas interferem.
    """
    jogo = sorted(jogo)
    v = validar(jogo)
    if v.ok:
        return []
    culpadas = []
    for n in jogo:
        resto = [m for m in jogo if m != n]
        for x in range(1, N + 1):
            if x in jogo:
                continue
            w = validar(sorted(resto + [x]))
            if w.ok or int(w.codigo) > int(v.codigo):
                culpadas.append(n)
                break
    return culpadas or jogo


def sortear_jogo_valido(rng: random.Random, validar, lados: int = 6, faces: str = "metade",
                        fora: str = "girar", max_rodadas: int = 200) -> dict:
    """Gira 6 dezenas, aplica as regras e gira de novo só as que interferem.

    Repete até o jogo ser aprovado (ou até ``max_rodadas``). Devolve o jogo
    final e cada rodada com o motivo da reprovação e as dezenas trocadas.
    """
    jogo = sortear_jogo(rng, 6, lados, faces, fora)
    rodadas = []
    for _ in range(max_rodadas):
        v = validar(jogo)
        fora_do_jogo = [] if v.ok else interferem(jogo, validar)
        rodadas.append({"jogo": list(jogo), "ok": v.ok, "motivo": v.motivo,
                        "codigo": int(v.codigo), "interferem": fora_do_jogo})
        if v.ok:
            break
        novo = set(jogo) - set(fora_do_jogo)
        while len(novo) < 6:
            novo.add(sortear_dezena(rng, lados, faces, fora)[0])
        jogo = sorted(novo)
    return {"jogo": rodadas[-1]["jogo"], "ok": rodadas[-1]["ok"], "rodadas": rodadas}
