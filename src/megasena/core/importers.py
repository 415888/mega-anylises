"""Importação de histórico a partir das planilhas de acompanhamento.

O layout das abas anuais varia (o cabeçalho "Concurso" aparece em linhas e
colunas diferentes conforme o ano, e há abas de trabalho sem sorteio nenhum).
Em vez de fixar posições, o leitor *procura* o cabeçalho e valida cada linha
contra as regras do domínio — linhas de análise, totais e células mescladas
simplesmente não passam na validação e são ignoradas.

Nada aqui altera o comportamento do resto do projeto: a importação só acontece
quando explicitamente chamada (`run.py importar`).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from .constants import DEZENAS_POR_JOGO, N_MAX, N_MIN

CABECALHO = "concurso"
MAX_LINHAS_CABECALHO = 15   # o cabeçalho nunca aparece abaixo disso
MAX_COLUNAS_CABECALHO = 6


@dataclass
class Sorteio:
    """Um concurso oficial já validado."""

    concurso: int
    data: str
    dezenas: list[int]
    fonte: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "concurso": self.concurso,
            "data": self.data,
            "dezenas": self.dezenas,
            "fonte": self.fonte,
        }


@dataclass
class ResultadoImportacao:
    sorteios: list[Sorteio] = field(default_factory=list)
    por_aba: dict[str, int] = field(default_factory=dict)
    abas_ignoradas: list[str] = field(default_factory=list)
    duplicados: int = 0
    linhas_descartadas: int = 0

    @property
    def total(self) -> int:
        return len(self.sorteios)

    @property
    def intervalo(self) -> tuple[int, int] | None:
        if not self.sorteios:
            return None
        concursos = [s.concurso for s in self.sorteios]
        return min(concursos), max(concursos)

    def como_listas(self) -> list[list[int]]:
        """Formato consumido pelo analisador."""
        return [s.dezenas for s in self.sorteios]


# ---------------------------------------------------------------------------
# Normalização de células
# ---------------------------------------------------------------------------
def _normalizar_data(valor: Any) -> str:
    if isinstance(valor, (datetime, date)):
        return valor.strftime("%d/%m/%Y")
    texto = str(valor or "").strip()
    return texto.split(" ")[0] if texto else ""


def _para_dezena(valor: Any) -> int | None:
    """Converte a célula em dezena válida, ou None se não for uma."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        n = int(valor)
        return n if n == valor and N_MIN <= n <= N_MAX else None
    texto = str(valor).strip()
    if not re.fullmatch(r"\d{1,2}", texto):
        return None
    n = int(texto)
    return n if N_MIN <= n <= N_MAX else None


def _para_concurso(valor: Any) -> int | None:
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        n = int(valor)
        return n if n == valor and n > 0 else None
    texto = str(valor or "").strip()
    return int(texto) if re.fullmatch(r"\d{3,6}", texto) else None


# ---------------------------------------------------------------------------
# Leitura da aba
# ---------------------------------------------------------------------------
def _valores(ws) -> list[tuple]:
    """Materializa a aba inteira numa lista de tuplas (índices 0-based).

    Importante: NÃO usar `ws.cell(linha, coluna)` aqui. Com o workbook aberto
    em `read_only`, o openpyxl expõe a planilha como fluxo — cada acesso
    aleatório reprocessa o XML desde o começo, o que torna a leitura
    quadrática no número de linhas. `iter_rows` percorre esse fluxo uma única
    vez, e depois indexamos a lista em memória (a planilha toda cabe nela).
    """
    return list(ws.iter_rows(values_only=True))


def _celula(matriz: list[tuple], linha: int, coluna: int):
    """Acesso tolerante: linhas curtas devolvem None em vez de estourar."""
    if 0 <= linha < len(matriz):
        fila = matriz[linha]
        if 0 <= coluna < len(fila):
            return fila[coluna]
    return None


def _achar_cabecalho(matriz: list[tuple]) -> tuple[int, int] | None:
    """Devolve (linha, coluna) 0-based da célula 'Concurso', ou None."""
    for linha in range(min(len(matriz), MAX_LINHAS_CABECALHO)):
        for coluna in range(MAX_COLUNAS_CABECALHO):
            valor = _celula(matriz, linha, coluna)
            if isinstance(valor, str) and valor.strip().lower() == CABECALHO:
                return linha, coluna
    return None


def _ler_aba(ws, nome_arquivo: str) -> Iterator[tuple[Sorteio | None, bool]]:
    """Gera (sorteio, descartada) para cada linha após o cabeçalho."""
    matriz = _valores(ws)
    achado = _achar_cabecalho(matriz)
    if achado is None:
        return

    linha_hdr, col_concurso = achado
    col_data = col_concurso + 1
    col_dezenas = col_concurso + 2

    for linha in range(linha_hdr + 1, len(matriz)):
        concurso = _para_concurso(_celula(matriz, linha, col_concurso))
        if concurso is None:
            continue

        dezenas = [
            _para_dezena(_celula(matriz, linha, col_dezenas + k))
            for k in range(DEZENAS_POR_JOGO)
        ]
        if any(d is None for d in dezenas) or len(set(dezenas)) != DEZENAS_POR_JOGO:
            yield None, True
            continue

        yield (
            Sorteio(
                concurso=concurso,
                data=_normalizar_data(_celula(matriz, linha, col_data)),
                dezenas=sorted(dezenas),  # type: ignore[arg-type]
                fonte=f"{nome_arquivo}!{ws.title}",
            ),
            False,
        )


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------
def importar_planilha(caminho: str | Path, abas: list[str] | None = None) -> ResultadoImportacao:
    """Lê uma planilha .xlsx e devolve os sorteios oficiais encontrados.

    Args:
        caminho: arquivo .xlsx.
        abas: nomes das abas a ler. Se None, tenta todas — as que não têm
            cabeçalho "Concurso" são registradas como ignoradas.
    """
    try:
        import openpyxl
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "openpyxl é necessário para importar planilhas: pip install openpyxl"
        ) from exc

    caminho = Path(caminho)
    if not caminho.exists():
        raise FileNotFoundError(f"planilha não encontrada: {caminho}")

    wb = openpyxl.load_workbook(caminho, data_only=True, read_only=True)
    resultado = ResultadoImportacao()
    vistos: set[int] = set()

    for ws in wb.worksheets:
        if abas is not None and ws.title not in abas:
            continue

        encontrados = 0
        for sorteio, descartada in _ler_aba(ws, caminho.name):
            if descartada:
                resultado.linhas_descartadas += 1
                continue
            assert sorteio is not None
            if sorteio.concurso in vistos:
                resultado.duplicados += 1
                continue
            vistos.add(sorteio.concurso)
            resultado.sorteios.append(sorteio)
            encontrados += 1

        if encontrados:
            resultado.por_aba[ws.title] = encontrados
        else:
            resultado.abas_ignoradas.append(ws.title)

    wb.close()
    resultado.sorteios.sort(key=lambda s: s.concurso)
    return resultado


def salvar_historico(resultado: ResultadoImportacao, destino: str | Path) -> Path:
    """Grava o histórico importado em JSON (formato próprio, não é jogos salvos)."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    intervalo = resultado.intervalo
    destino.write_text(
        json.dumps(
            {
                "tipo": "historico_oficial",
                "total": resultado.total,
                "concurso_inicial": intervalo[0] if intervalo else None,
                "concurso_final": intervalo[1] if intervalo else None,
                "importado_em": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                "por_aba": resultado.por_aba,
                "sorteios": [s.as_dict() for s in resultado.sorteios],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return destino


def carregar_historico(caminho: str | Path) -> list[list[int]]:
    """Lê o JSON gerado por `salvar_historico` e devolve listas de dezenas."""
    caminho = Path(caminho)
    if not caminho.exists():
        return []
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    if isinstance(dados, dict) and dados.get("tipo") == "historico_oficial":
        return [list(s["dezenas"]) for s in dados.get("sorteios", [])]
    return []


def historico_disponivel(caminho: str | Path) -> dict[str, Any] | None:
    """Metadados do histórico importado, sem carregar todos os sorteios."""
    caminho = Path(caminho)
    if not caminho.exists():
        return None
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(dados, dict) or dados.get("tipo") != "historico_oficial":
        return None
    return {
        "total": dados.get("total", 0),
        "concurso_inicial": dados.get("concurso_inicial"),
        "concurso_final": dados.get("concurso_final"),
        "importado_em": dados.get("importado_em"),
        "por_aba": dados.get("por_aba", {}),
    }
