"""Inferência estatística com Monte Carlo — testar o sorteio contra o acaso.

Organizado pelas etapas do roadmap (docs/ROADMAP-INFERENCIA.md):

1. ``dados``      — carrega os concursos do banco e confere se estão prontos.
   ``hipoteses``  — as hipóteses nulas (H0) de cada teste e o que o acaso prevê.
2. ``testes``     — bateria de testes de aleatoriedade com correção de Holm.
3. ``montecarlo`` — p-valores por simulação, IC de Wilson/Clopper-Pearson, bootstrap.
4. ``estrategias`` — backtest de estratégias contra carteiras aleatórias.
5. ``qmaternion`` — cartões X1..X6 do estudo Qmaternion contra o acaso.
7. ``bayes``      — posteriori Dirichlet por dezena (MCMC), fator de Bayes
   honesto × viciado e jogos amostrados por MCMC sob as regras.
8. ``markov``     — fórmula média do concurso n para o n+1, validada passo a passo.
9. ``padroes``    — varredura de padrões e regras candidatas, para decidir.

As etapas seguintes (testes de aleatoriedade, p-valores por Monte Carlo,
validação de estratégias) entram como módulos novos deste pacote.
"""

from .dados import AmostraSorteios, RelatorioDados, carregar_amostra, checar_dados
from .hipoteses import HIPOTESES, Hipotese, valores_esperados
from .estrategias import ESTRATEGIAS, backtest
from .qmaternion import TESTES_QMATERNION, bateria_qmaternion
from .montecarlo import bootstrap_padrao, intervalos_por_dezena, monte_carlo
from .testes import TESTES, ResultadoTeste, bateria

__all__ = [
    "AmostraSorteios",
    "RelatorioDados",
    "carregar_amostra",
    "checar_dados",
    "HIPOTESES",
    "Hipotese",
    "valores_esperados",
    "TESTES",
    "ResultadoTeste",
    "bateria",
    "monte_carlo",
    "intervalos_por_dezena",
    "bootstrap_padrao",
    "ESTRATEGIAS",
    "backtest",
    "TESTES_QMATERNION",
    "bateria_qmaternion",
]
