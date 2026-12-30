"""Códigos estáveis das regras de reprovação.

Contrato entre linguagens: C++ e Julia devolvem apenas o número; a mensagem
em português é montada aqui. Assim nenhuma string precisa ser mantida em
sincronia entre os três idiomas.

A ordem dos códigos é também a ordem de avaliação em `rules.validar`.
"""

from __future__ import annotations

from enum import IntEnum


class Motivo(IntEnum):
    OK = 0
    QUANTIDADE = 1
    INTERVALO = 2
    REPETIDO = 3
    PA_CONSECUTIVA = 4
    LINHA_EXCEDIDA = 5
    QUADRANTE_EXCEDIDO = 6
    QUADRANTES_VAZIOS = 7
    VIRADA = 8
    MAIS_12M = 9
    MENOS_12M = 10
    TOP10 = 11
    BOTTOM10 = 12
    COLUNA_EXCEDIDA = 13
    COLUNAS_COM_PAR = 14
    PADRAO_INVALIDO = 15
    IMPARES_EXATO = 16
    REGIAO_UNICA = 17
    REGIAO_CONCENTRADA = 18
    SCORE_REGIONAL_BAIXO = 19
    DIAGONAL_EXCEDIDA = 20
    FAIXAS = 21
    PRIMOS_EXCEDIDOS = 22
    QUADRANTES_12_VAZIOS = 23


ROTULO_CURTO: dict[int, str] = {
    Motivo.OK: "aprovado",
    Motivo.QUANTIDADE: "quantidade de dezenas",
    Motivo.INTERVALO: "fora do intervalo 1..60",
    Motivo.REPETIDO: "dezena repetida",
    Motivo.PA_CONSECUTIVA: "PA (3+ consecutivos)",
    Motivo.LINHA_EXCEDIDA: "linha excedida",
    Motivo.QUADRANTE_EXCEDIDO: "quadrante excedido",
    Motivo.QUADRANTES_VAZIOS: "quadrantes vazios",
    Motivo.VIRADA: "conjunto Virada",
    Motivo.MAIS_12M: "grupo Mais 12 meses",
    Motivo.MENOS_12M: "grupo Menos 12 meses",
    Motivo.TOP10: "FREQ (mais/menos frequentes)",
    Motivo.BOTTOM10: "BOTTOM10 frequência",  # não usado desde a fusão em FREQ (código preservado p/ paridade)
    Motivo.COLUNA_EXCEDIDA: "coluna excedida",
    Motivo.COLUNAS_COM_PAR: "colunas com 2 dezenas",
    Motivo.PADRAO_INVALIDO: "padrão ímpar/par/primo",
    Motivo.IMPARES_EXATO: "ímpares/primos (exato)",
    Motivo.REGIAO_UNICA: "região única",
    Motivo.REGIAO_CONCENTRADA: "região concentrada",
    Motivo.SCORE_REGIONAL_BAIXO: "score regional baixo",
    Motivo.DIAGONAL_EXCEDIDA: "diagonal (5+ na mesma diagonal)",
    Motivo.FAIXAS: "faixas ocupadas (perfil comum)",
    Motivo.PRIMOS_EXCEDIDOS: "primos demais (perfil comum)",
    Motivo.QUADRANTES_12_VAZIOS: "12 quadrantes (10+ vazios)",
}


def descrever(codigo: int) -> str:
    return ROTULO_CURTO.get(codigo, f"motivo desconhecido ({codigo})")
