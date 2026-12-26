"""Banco SQL (SQLite) dos sorteios oficiais da Mega-Sena.

    python run.py db importar     # planilhas .xlsx/.xlsm/.csv -> banco
    python run.py db atualizar    # API da Caixa  -> banco (até o último concurso)
    python run.py db status
    python run.py db sql "SELECT * FROM v_frequencia ORDER BY vezes DESC"
"""

from .store import (BancoSorteios, Premio, RegistroConcurso, ResultadoGravacao,
                    buscar_ja_sorteados, ler_frequencia_ano, ler_resultado, ler_resumo_banco, ler_tabela_bin, ler_ultimo_sorteio, ler_viradas, registros_da_planilha, registros_do_resultado)

__all__ = [
    "BancoSorteios",
    "Premio",
    "RegistroConcurso",
    "ResultadoGravacao",
    "buscar_ja_sorteados",
    "ler_frequencia_ano",
    "ler_resultado",
    "ler_resumo_banco",
    "ler_tabela_bin",
    "ler_ultimo_sorteio",
    "ler_viradas",
    "registros_da_planilha",
    "registros_do_resultado",
]
