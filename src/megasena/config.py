"""Caminhos e configuração global do projeto."""

from __future__ import annotations

import os
from pathlib import Path

# .../src/megasena/config.py -> raiz do projeto
PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent.parent

DATA_DIR = Path(os.environ.get("MEGASENA_DATA_DIR", PROJECT_ROOT / "data"))
NATIVE_DIR = PROJECT_ROOT / "native"
BUILD_DIR = PROJECT_ROOT / "build"
OUTPUT_DIR = Path(os.environ.get("MEGASENA_OUTPUT_DIR", PROJECT_ROOT / "output"))

ARQUIVO_JOGOS = DATA_DIR / "jogos_megasena.json"

# Planilhas de acompanhamento (entrada) e histórico importado (saída).
# A importação é sempre explícita — nada aqui muda o comportamento padrão.
PLANILHAS_DIR = DATA_DIR / "planilhas"
ARQUIVO_HISTORICO = DATA_DIR / "historico_oficial.json"
# Planilha principal de acompanhamento (um bloco por ano, 2022 em diante).
# Na importação ela é lida por último, para ser a fonte registrada dos
# concursos que ainda não foram conferidos com a Caixa.
PLANILHA_PRINCIPAL = "SQL-MEGASENA.xlsx"

# Banco SQL (SQLite) com todos os concursos oficiais — planilha + API da Caixa.
ARQUIVO_DB = Path(os.environ.get("MEGASENA_DB", DATA_DIR / "megasena.db"))

# Caderno dos jogos que você fez e pagou. Arquivo próprio e fora do Git:
# atualizar o megasena.db (ou baixar uma versão nova do projeto) não o apaga.
ARQUIVO_CADERNO = Path(os.environ.get("MEGASENA_CADERNO", DATA_DIR / "caderno.db"))

CPP_SOURCE = NATIVE_DIR / "cpp" / "megasena_kernel.cpp"
CPP_BINARY = BUILD_DIR / ("megasena_kernel.exe" if os.name == "nt" else "megasena_kernel")

# Compilador C++ explícito. Útil quando o PATH já tem um g++ antigo embutido
# em outro software (Amesim, MATLAB, Strawberry Perl...) e você não quer — nem
# deve — mexer no PATH do sistema por causa deste projeto.
#     Windows: $env:MEGASENA_CXX = "C:\msys64\ucrt64\bin\g++.exe"
CXX = os.environ.get("MEGASENA_CXX")

# Locais onde compiladores modernos costumam ficar no Windows. São tentados
# antes do PATH, justamente para não esbarrar num MinGW antigo de terceiros.
CXX_LOCAIS_CONHECIDOS = (
    r"C:\msys64\ucrt64\bin\g++.exe",
    r"C:\msys64\mingw64\bin\g++.exe",
    r"C:\msys64\clang64\bin\clang++.exe",
    r"C:\ProgramData\mingw64\mingw64\bin\g++.exe",
    r"C:\mingw64\bin\g++.exe",
    r"C:\TDM-GCC-64\bin\g++.exe",
    r"C:\Program Files\LLVM\bin\clang++.exe",
    r"C:\ProgramData\chocolatey\bin\g++.exe",
)
JULIA_SCRIPT = NATIVE_DIR / "julia" / "kernel.jl"
R_SCRIPT = NATIVE_DIR / "r" / "stats_tests.R"
RSCRIPT = os.environ.get("MEGASENA_RSCRIPT")
RSCRIPT_LOCAIS_CONHECIDOS = (
    r"C:\Program Files\R\R-4.6.1\bin\Rscript.exe",
    r"C:\Program Files\R\R-4.5.0\bin\Rscript.exe",
    r"C:\Program Files\R\R-4.4.0\bin\Rscript.exe",
)

# Backend preferido; "auto" escolhe o mais rápido disponível.
BACKEND_PADRAO = os.environ.get("MEGASENA_BACKEND", "auto")

# Timeout (s) para chamadas a processos externos (C++/Julia/R)
TIMEOUT_NATIVO = int(os.environ.get("MEGASENA_TIMEOUT", "600"))


# Servidor web local
WEB_HOST = os.environ.get("MEGASENA_HOST", "127.0.0.1")
WEB_PORT = int(os.environ.get("MEGASENA_PORT", "8000"))

# App publicado na Cloudflare, que a aba Administrador do site opera. Não é segredo.
APP_URL = os.environ.get("MEGASENA_APP_URL") or "https://mega-anylises-app.mega-anylises-appworkersdev.workers.dev"

# ---------------------------------------------------------------------------
# Modo servidor (app na nuvem para o celular). Tudo desligado por padrão:
# sem estas variáveis o app local continua exatamente como antes.
# ---------------------------------------------------------------------------
# 1 = produção: esconde /api/docs e /api/openapi.json.
PRODUCAO = os.environ.get("MEGASENA_PRODUCAO", "0") == "1"
# 1 = app aberto a quem tiver o endereço: bloqueia as rotas que gravam no
# servidor (Caderno, Salvos, importar planilha, trocar o motor). No app
# público, o Caderno e os Salvos ficam guardados no aparelho de cada pessoa.
PUBLICO = os.environ.get("MEGASENA_PUBLICO", "0") == "1"
# 1 = o servidor busca sozinho os resultados novos (Caixa e, se ela falhar, a
# reserva) quando alguém abre o app. Ligado na imagem Docker, onde o banco fica
# num volume. No PC fica desligado, porque lá o megasena.db é versionado no Git
# e mudaria sozinho; o botão "Atualizar agora" continua funcionando.
ATUALIZAR_SOZINHO = os.environ.get("MEGASENA_ATUALIZAR", "0") == "1"
# Limites das rotas pesadas. 0 = sem limite (padrão do app local).
MAX_SIMULACAO = int(os.environ.get("MEGASENA_MAX_SIMULACAO", "0"))
PESADAS_SIMULTANEAS = int(os.environ.get("MEGASENA_PESADAS_SIMULTANEAS", "0"))


def garantir_diretorios() -> None:
    for d in (DATA_DIR, PLANILHAS_DIR, BUILD_DIR, OUTPUT_DIR):
        d.mkdir(parents=True, exist_ok=True)
