"""Mega-Sena — análise combinatória e estatística aplicada.

Arquitetura em camadas:

    core/       domínio puro (regras, geometria, score, persistência)
    backends/   estratégias de cálculo (Python, C++, Julia) + testes em R
    engine      casos de uso, consumidos pela GUI e pela CLI
    analysis    estatística descritiva e inferencial
    reporting   relatórios, gráficos e exportação
    ui/         interface Tkinter

AVISO: material educacional. A Mega-Sena tem sorteios independentes; nenhuma
análise do passado altera a probabilidade de um sorteio futuro.
"""

__version__ = "2.1.0"

__all__ = ["__version__"]
