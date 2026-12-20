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
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

from .constants import DEZENAS_POR_JOGO, N_MAX, N_MIN

CABECALHO = "concurso"
MAX_LINHAS_CABECALHO = 30   # o cabeçalho nunca aparece abaixo disso
MAX_COLUNAS_CABECALHO = 80   # planilhas com um bloco por ano lado a lado

# Extensões aceitas. .xls (Excel 97-2003) precisa ser salvo de novo como .xlsx.
EXTENSOES_PLANILHA = (".xlsx", ".xlsm", ".csv")

# Rótulos que marcam a coluna da data e a primeira dezena no cabeçalho.
# Cobrem a planilha de acompanhamento ("Datas do Sorteio", "JAN") e o arquivo
# oficial que a Caixa disponibiliza ("Data do Sorteio", "Bola1".."Bola6").
_ROTULO_DATA = re.compile(r"^data")
_ROTULO_DEZENA = re.compile(r"^(bola|dezena|d)\s*0?1$|^1[ªa°o]?\s*(bola|dezena)")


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
    """Devolve a data como DD/MM/AAAA, ou "" se a célula não for uma data."""
    if isinstance(valor, (datetime, date)):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        # Data gravada como número serial do Excel (dias desde 30/12/1899).
        if 20000 < valor < 80000:
            return (datetime(1899, 12, 30) + timedelta(days=int(valor))).strftime("%d/%m/%Y")
        return ""
    texto = str(valor or "").strip().split(" ")[0].split("T")[0]
    for formato in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(texto, formato).strftime("%d/%m/%Y")
        except ValueError:
            continue
    return ""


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


def _candidatos_cabecalho(matriz: list[tuple]) -> list[tuple[int, int]]:
    """Todas as células 'Concurso' no topo da aba, (linha, coluna) 0-based."""
    achados = []
    for linha in range(min(len(matriz), MAX_LINHAS_CABECALHO)):
        for coluna in range(MAX_COLUNAS_CABECALHO):
            valor = _celula(matriz, linha, coluna)
            if isinstance(valor, str) and valor.strip().lower() == CABECALHO:
                achados.append((linha, coluna))
    return achados


def _achar_cabecalho(matriz: list[tuple]) -> tuple[int, int] | None:
    """Devolve (linha, coluna) do cabeçalho 'Concurso' que rende mais sorteios.

    Abas de análise às vezes têm outra célula 'Concurso' (num quadro de
    resumo, por exemplo); por isso cada candidata é testada e fica a que
    produz mais linhas válidas.
    """
    blocos = _achar_blocos(matriz)
    return blocos[0] if blocos else None


def _achar_blocos(matriz: list[tuple]) -> list[tuple[int, int]]:
    """Cabeçalhos 'Concurso' a ler: o que rende mais sorteios e seus vizinhos de linha.

    Planilhas como a SQL-MEGASENA.xlsx têm um bloco por ano lado a lado
    (Concurso | Data | 6 dezenas, repetido a cada 9 colunas), todos na
    mesma linha de cabeçalho. Lê-se o melhor bloco e os demais da mesma
    linha que tragam sorteios válidos; um 'Concurso' solto em outra linha
    (quadro de resumo) continua ignorado.
    """
    candidatos = _candidatos_cabecalho(matriz)
    contagem = {}
    for linha, coluna in candidatos:
        limite = _limite(candidatos, linha, coluna)
        contagem[(linha, coluna)] = sum(
            1 for s, _ in _ler_desde(matriz, linha, coluna, limite=limite) if s is not None)
    if not contagem:
        return []
    melhor = max(contagem, key=lambda c: (contagem[c], -c[0], -c[1]))
    if contagem[melhor] == 0:
        return [melhor]
    outros = [c for c in candidatos
              if c != melhor and c[0] == melhor[0] and contagem[c] > 0]
    return [melhor] + sorted(outros, key=lambda c: c[1])


def _limite(candidatos: list[tuple[int, int]], linha: int, coluna: int) -> int | None:
    """Coluna onde começa o próximo bloco da mesma linha (None se for o último)."""
    seguintes = [c for l, c in candidatos if l == linha and c > coluna]
    return min(seguintes) if seguintes else None


def _rotulo(valor: Any) -> str:
    return re.sub(r"\s+", " ", str(valor or "")).strip().lower()


def _colunas(matriz: list[tuple], linha_hdr: int, col_concurso: int,
             limite: int | None = None) -> tuple[int, int]:
    """Acha as colunas da data e da primeira dezena pelo rótulo do cabeçalho.

    Sem rótulo reconhecível, cai no layout clássico: data logo após o
    concurso e as seis dezenas em seguida.
    """
    cabecalho = matriz[linha_hdr] if linha_hdr < len(matriz) else ()
    if limite is not None:
        cabecalho = cabecalho[:limite]
    col_data = col_concurso + 1
    col_dezenas = col_concurso + 2
    for coluna in range(col_concurso + 1, len(cabecalho)):
        rotulo = _rotulo(cabecalho[coluna])
        if _ROTULO_DATA.match(rotulo):
            col_data = coluna
            col_dezenas = coluna + 1
            break
    for coluna in range(col_concurso + 1, len(cabecalho)):
        if _ROTULO_DEZENA.search(_rotulo(cabecalho[coluna])):
            col_dezenas = coluna
            break
    return col_data, col_dezenas


def _ler_matriz(matriz: list[tuple], fonte: str) -> Iterator[tuple[Sorteio | None, bool]]:
    """Gera (sorteio, descartada) para cada linha após o cabeçalho."""
    blocos = _achar_blocos(matriz)
    for linha, coluna in blocos:
        yield from _ler_desde(matriz, linha, coluna, fonte=fonte,
                              limite=_limite(blocos, linha, coluna))


def _ler_desde(matriz: list[tuple], linha_hdr: int, col_concurso: int,
               fonte: str = "", limite: int | None = None
               ) -> Iterator[tuple[Sorteio | None, bool]]:
    col_data, col_dezenas = _colunas(matriz, linha_hdr, col_concurso, limite)

    for linha in range(linha_hdr + 1, len(matriz)):
        concurso = _para_concurso(_celula(matriz, linha, col_concurso))
        if concurso is None:
            continue

        dezenas = [
            _para_dezena(_celula(matriz, linha, col_dezenas + k))
            for k in range(DEZENAS_POR_JOGO)
        ]
        data = _normalizar_data(_celula(matriz, linha, col_data))
        if (any(d is None for d in dezenas) or len(set(dezenas)) != DEZENAS_POR_JOGO
                or not data):
            yield None, True
            continue

        yield (
            Sorteio(
                concurso=concurso,
                data=data,
                dezenas=sorted(dezenas),  # type: ignore[arg-type]
                fonte=fonte,
            ),
            False,
        )


def _ler_aba(ws, nome_arquivo: str) -> Iterator[tuple[Sorteio | None, bool]]:
    yield from _ler_matriz(_valores(ws), f"{nome_arquivo}!{ws.title}")


def _ler_csv(caminho: Path) -> list[tuple]:
    """Lê um CSV exportado do Excel (separador ; ou , e acentos em UTF-8 ou Latin-1)."""
    import csv

    bruto = caminho.read_bytes()
    for codificacao in ("utf-8-sig", "cp1252"):
        try:
            texto = bruto.decode(codificacao)
            break
        except UnicodeDecodeError:
            continue
    amostra = texto[:4096]
    try:
        dialeto = csv.Sniffer().sniff(amostra, delimiters=";,\t")
    except csv.Error:
        separador = ";" if amostra.count(";") > amostra.count(",") else ","

        class dialeto(csv.excel):  # type: ignore[no-redef]
            delimiter = separador
    return [tuple(c.strip() for c in linha) for linha in csv.reader(texto.splitlines(), dialeto)]


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------
def listar_planilhas(*caminhos: str | Path) -> list[Path]:
    """Expande arquivos e pastas na lista de planilhas importáveis, sem temporários do Excel."""
    saida: list[Path] = []
    for item in caminhos:
        item = Path(item)
        candidatos = sorted(item.iterdir()) if item.is_dir() else [item]
        for c in candidatos:
            if c.name.startswith("~$"):
                continue
            if c.suffix.lower() in EXTENSOES_PLANILHA or (not item.is_dir()):
                saida.append(c)
    return saida


def ordenar_planilhas(planilhas: list[Path], principal: str | None) -> list[Path]:
    """Mantém a ordem, mas coloca a planilha principal por último (ela prevalece)."""
    if not principal:
        return list(planilhas)
    alvo = principal.lower()
    return sorted(planilhas, key=lambda p: p.name.lower() == alvo)


def importar_planilha(caminho: str | Path, abas: list[str] | None = None) -> ResultadoImportacao:
    """Lê uma planilha .xlsx e devolve os sorteios oficiais encontrados.

    Args:
        caminho: arquivo .xlsx, .xlsm ou .csv.
        abas: nomes das abas a ler. Se None, tenta todas — as que não têm
            cabeçalho "Concurso" são registradas como ignoradas.
    """
    caminho = Path(caminho)
    if not caminho.exists():
        raise FileNotFoundError(f"planilha não encontrada: {caminho}")

    extensao = caminho.suffix.lower()
    if extensao == ".xls":
        raise ValueError(
            f"{caminho.name}: formato .xls (Excel 97-2003) não é suportado. "
            "Abra no Excel e use Salvar como > Pasta de Trabalho do Excel (.xlsx)."
        )
    if extensao not in EXTENSOES_PLANILHA:
        raise ValueError(f"{caminho.name}: use .xlsx, .xlsm ou .csv")

    if extensao == ".csv":
        folhas = [(caminho.stem, _ler_csv(caminho))]
        wb = None
    else:
        try:
            import openpyxl
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                "openpyxl é necessário para importar planilhas: pip install openpyxl"
            ) from exc
        wb = openpyxl.load_workbook(caminho, data_only=True, read_only=True)
        folhas = ((ws.title, ws) for ws in wb.worksheets)

    resultado = ResultadoImportacao()
    vistos: set[int] = set()

    for titulo, folha in folhas:
        if abas is not None and titulo not in abas:
            continue

        matriz = folha if isinstance(folha, list) else _valores(folha)
        encontrados = 0
        for sorteio, descartada in _ler_matriz(matriz, f"{caminho.name}!{titulo}"):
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
            resultado.por_aba[titulo] = encontrados
        else:
            resultado.abas_ignoradas.append(titulo)

    if wb is not None:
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


def carregar_historico_datado(caminho: str | Path) -> list[dict[str, Any]]:
    """Como `carregar_historico`, mas mantém concurso e data de cada sorteio."""
    caminho = Path(caminho)
    if not caminho.exists():
        return []
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    if not (isinstance(dados, dict) and dados.get("tipo") == "historico_oficial"):
        return []
    return [
        {
            "concurso": s.get("concurso"),
            "data": s.get("data", ""),
            "dezenas": list(s["dezenas"]),
        }
        for s in dados.get("sorteios", [])
    ]


def data_do_sorteio(texto: str) -> date | None:
    """Converte a data do histórico (DD/MM/AAAA ou AAAA-MM-DD) em `date`."""
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(texto).strip(), formato).date()
        except ValueError:
            continue
    return None


def filtrar_por_periodo(
    sorteios: list[dict[str, Any]],
    inicio: date | None = None,
    fim: date | None = None,
) -> list[dict[str, Any]]:
    """Mantém os sorteios com data em [inicio, fim], os dois extremos inclusos.

    Sem limites, devolve tudo. Com algum limite, um sorteio sem data legível
    fica de fora, já que não dá para saber se pertence ao período.
    """
    if inicio is None and fim is None:
        return list(sorteios)
    saida = []
    for s in sorteios:
        d = data_do_sorteio(s.get("data", ""))
        if d is None:
            continue
        if inicio is not None and d < inicio:
            continue
        if fim is not None and d > fim:
            continue
        saida.append(s)
    return saida


def anos_do_historico(sorteios: list[dict[str, Any]]) -> dict[int, int]:
    """Quantidade de sorteios por ano civil, em ordem crescente de ano."""
    contagem: dict[int, int] = {}
    for s in sorteios:
        d = data_do_sorteio(s.get("data", ""))
        if d is not None:
            contagem[d.year] = contagem.get(d.year, 0) + 1
    return dict(sorted(contagem.items()))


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
        "anos": [
            {"ano": ano, "sorteios": qtd}
            for ano, qtd in anos_do_historico(dados.get("sorteios", [])).items()
        ],
    }
