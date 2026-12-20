# =====================================================================
# Instalação no Windows (PowerShell), a partir da pasta do projeto:
#
#     powershell -ExecutionPolicy Bypass -File .\instalar_windows.ps1
#
# Cria o ambiente virtual .venv, instala as dependências, prepara o banco
# SQL e mostra quais motores (C++, Julia, R) estão disponíveis.
# Depois, no PyCharm: Settings > Project > Python Interpreter >
# Add Interpreter > Existing > .venv\Scripts\python.exe
# =====================================================================
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# Python 3.10+ (o lançador "py" vem com o instalador do python.org)
$pyExe = $null; $pyArgs = @()
if (Get-Command py -ErrorAction SilentlyContinue) { $pyExe = "py"; $pyArgs = @("-3") }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $pyExe = "python" }
if ($pyExe) {
    $ok = & $pyExe @pyArgs -c "import sys; print(sys.version_info[:2] >= (3, 10))"
    if ($ok -ne "True") { $pyExe = $null }
}
if (-not $pyExe) {
    Write-Host "[erro] Python 3.10 ou mais novo não encontrado. Instale em https://www.python.org/downloads/ (marque 'Add python.exe to PATH')." -ForegroundColor Red
    exit 1
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Criando ambiente virtual .venv..."
    & $pyExe @pyArgs -m venv .venv
}
$venv = ".\.venv\Scripts\python.exe"

Write-Host "Instalando dependências..."
& $venv -m pip install --upgrade pip --quiet
& $venv -m pip install -r requirements.txt --quiet
if ($LASTEXITCODE -ne 0) { Write-Host "[erro] falha no pip install" -ForegroundColor Red; exit 1 }

Write-Host "`nPreparando o banco SQL a partir das planilhas..."
& $venv run.py db importar

Write-Host "`nMotores disponíveis:"
& $venv run.py doctor

Write-Host "`n[ok] Pronto. Para abrir o app:  .\.venv\Scripts\python.exe run.py" -ForegroundColor Green
Write-Host "     Para baixar os sorteios novos da Caixa:  .\.venv\Scripts\python.exe run.py db atualizar"
