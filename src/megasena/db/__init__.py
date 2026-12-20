"""Banco SQL (SQLite) dos sorteios oficiais da Mega-Sena.

    python run.py db importar     # planilha .xlsx -> banco
    python run.py db atualizar    # API da Caixa  -> banco (até o último concurso)
    python run.py db status
    python run.py db sql "SELECT * FROM v_frequencia ORDER BY vezes DESC"
"""

from .store import BancoSorteios, Premio, RegistroConcurso, ResultadoGravacao, registros_da_planilha

__all__ = [
    "BancoSorteios",
    "Premio",
    "RegistroConcurso",
    "ResultadoGravacao",
    "registros_da_planilha",
]
