"""Acesso ao banco SQLite de sorteios oficiais.

Só usa a biblioteca padrão (`sqlite3`), como o resto do núcleo. O banco é um
arquivo único (`data/megasena.db`) que pode ser aberto em qualquer cliente
SQL — DB Browser for SQLite, DBeaver, a extensão SQLite do VSCode ou o
próprio `sqlite3` da linha de comando.
"""

from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime
from importlib import resources
from pathlib import Path
from typing import Any, Iterable, Iterator

from ..core.constants import DEZENAS_POR_JOGO, N_MAX, N_MIN

SCHEMA_VERSAO = "4"
FONTE_CAIXA = "caixa-api"


# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------
@dataclass
class Premio:
    faixa: int
    descricao: str
    ganhadores: int
    valor_premio: float


@dataclass
class RegistroConcurso:
    """Um concurso pronto para gravar. `data` em ISO (AAAA-MM-DD)."""

    numero: int
    data: str
    dezenas: list[int]
    fonte: str
    ordem_sorteio: list[int] | None = None
    acumulado: bool | None = None
    valor_arrecadado: float | None = None
    valor_acumulado_proximo: float | None = None
    valor_estimado_proximo: float | None = None
    local_sorteio: str | None = None
    rateio: list[Premio] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.dezenas = sorted(int(d) for d in self.dezenas)
        if (
            len(self.dezenas) != DEZENAS_POR_JOGO
            or len(set(self.dezenas)) != DEZENAS_POR_JOGO
            or not all(N_MIN <= d <= N_MAX for d in self.dezenas)
        ):
            raise ValueError(f"concurso {self.numero}: dezenas inválidas {self.dezenas}")
        self.data = data_iso(self.data)


@dataclass
class ResultadoGravacao:
    inseridos: list[int] = field(default_factory=list)
    atualizados: list[int] = field(default_factory=list)
    mantidos: list[int] = field(default_factory=list)
    divergencias: list[tuple[int, str, str, str]] = field(default_factory=list)


def data_iso(valor: Any) -> str:
    """Aceita date/datetime, 'DD/MM/AAAA' ou 'AAAA-MM-DD' e devolve ISO."""
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    texto = str(valor or "").strip().split(" ")[0]
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, formato).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"data inválida: {valor!r}")


def _fmt(dezenas: Iterable[int]) -> str:
    return " ".join(f"{d:02d}" for d in dezenas)


_SQL_ULTIMO = (
    "SELECT numero, data_sorteio, d1, d2, d3, d4, d5, d6"
    " FROM concurso ORDER BY numero DESC LIMIT 1"
)


ANO_PRIMEIRA_VIRADA = 2009


def ler_viradas(caminho: str | Path) -> list[dict[str, Any]] | None:
    """Os concursos da Mega da Virada no banco, um por ano desde 2009.

    A Virada é sorteada em 31/12; a de 2025 saiu em 01/01/2026, então 1º de
    janeiro conta para o ano anterior. Sorteios de 31/12 antes de 2009 eram
    concursos comuns. Devolve None se faltar alguma edição (banco parcial),
    porque aí não dá para dizer quais dezenas nunca saíram.
    """
    from datetime import date

    caminho = Path(caminho)
    if not caminho.exists():
        return None
    con = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
    try:
        linhas = con.execute(
            "SELECT numero, data_sorteio, d1, d2, d3, d4, d5, d6 FROM concurso"
            " WHERE substr(data_sorteio, 6) IN ('12-31', '01-01') ORDER BY numero"
        ).fetchall()
        ultima = con.execute("SELECT MAX(data_sorteio) FROM concurso").fetchone()[0]
    except sqlite3.OperationalError:  # arquivo sem a tabela `concurso`
        return None
    finally:
        con.close()
    edicoes: dict[int, dict[str, Any]] = {}
    for numero, data, *dezenas in linhas:
        ano = int(data[:4]) - (data[5:] == "01-01")
        if ano >= ANO_PRIMEIRA_VIRADA:
            edicoes[ano] = {"ano": ano, "concurso": numero, "data": data, "dezenas": dezenas}
    if not edicoes:
        return None
    # a edição de um ano só pode faltar enquanto não há concurso depois dela
    fim = date.fromisoformat(ultima)
    completas = range(ANO_PRIMEIRA_VIRADA, max(max(edicoes) + 1, fim.year))
    if any(ano not in edicoes for ano in completas):
        return None
    return [edicoes[ano] for ano in sorted(edicoes)]


def ler_frequencia_ano(
    caminho: str | Path, ano: int | None = None
) -> dict[str, Any] | None:
    """Quantas vezes cada dezena saiu num ano, lido do banco. Somente leitura.

    Sem `ano`, usa o ano corrente (relógio da máquina). Se o ano corrente ainda
    não tem sorteio no banco (ex.: começo de janeiro), cai para o ano do
    concurso mais recente. Devolve None se o banco não existir ou estiver vazio.
    O dicionário `freq` traz as 60 dezenas, com 0 para as que não saíram.
    """
    from datetime import date

    caminho = Path(caminho)
    if not caminho.exists():
        return None
    con = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
    try:
        def ler(a: int) -> list[tuple]:
            return con.execute(
                "SELECT numero, d1, d2, d3, d4, d5, d6 FROM concurso"
                " WHERE substr(data_sorteio, 1, 4) = ? ORDER BY numero",
                (f"{a:04d}",),
            ).fetchall()

        alvo = ano if ano is not None else date.today().year
        linhas = ler(alvo)
        if not linhas and ano is None:
            ultimo = con.execute("SELECT MAX(data_sorteio) FROM concurso").fetchone()[0]
            if ultimo:
                alvo = int(ultimo[:4])
                linhas = ler(alvo)
    except sqlite3.OperationalError:  # arquivo sem a tabela `concurso`
        return None
    finally:
        con.close()
    if not linhas:
        return None
    freq = {n: 0 for n in range(1, 61)}
    for linha in linhas:
        for n in linha[1:]:
            freq[n] += 1
    return {
        "ano": alvo,
        "sorteios": len(linhas),
        "concurso_inicial": linhas[0][0],
        "concurso_final": linhas[-1][0],
        "freq": freq,
    }


def ler_ultimo_sorteio(caminho: str | Path) -> dict[str, Any] | None:
    """Concurso mais recente: número, data ISO e dezenas. Somente leitura.

    Abre o arquivo em modo `ro` em vez de usar `BancoSorteios`, que aplica o
    schema ao abrir e por isso grava no arquivo: assim a interface pode
    consultar o banco a cada carregamento sem alterá-lo. Devolve None se o
    arquivo não existir ou não tiver concursos.
    """
    caminho = Path(caminho)
    if not caminho.exists():
        return None
    con = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
    try:
        row = con.execute(_SQL_ULTIMO).fetchone()
    except sqlite3.OperationalError:  # arquivo sem a tabela `concurso`
        return None
    finally:
        con.close()
    if row is None:
        return None
    return {"numero": row[0], "data": row[1], "dezenas": list(row[2:8])}



def ler_resultado(caminho: str | Path, numero: int | None = None) -> dict[str, Any] | None:
    """Um concurso com o rateio por faixa (o mais recente, sem `numero`). Só leitura.

    Usado pelo cartão "Último resultado" e pelo "Próximo sorteio" do app no
    celular: ganhadores e prêmio de sena, quina e quadra, se acumulou e a
    estimativa do concurso seguinte, quando a Caixa informou.
    """
    caminho = Path(caminho)
    if not caminho.exists():
        return None
    con = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
    try:
        sql = ("SELECT numero, data_sorteio, d1, d2, d3, d4, d5, d6, acumulado,"
               " valor_estimado_proximo, valor_acumulado_proximo, local_sorteio, fonte FROM concurso")
        if numero is None:
            row = con.execute(sql + " ORDER BY numero DESC LIMIT 1").fetchone()
        else:
            row = con.execute(sql + " WHERE numero = ?", (int(numero),)).fetchone()
        if row is None:
            return None
        rateio = con.execute(
            "SELECT faixa, ganhadores, valor_premio FROM rateio WHERE concurso = ? ORDER BY faixa",
            (row[0],)).fetchall()
    except sqlite3.OperationalError:
        return None
    finally:
        con.close()
    nomes = {1: "sena", 2: "quina", 3: "quadra"}
    return {
        "numero": row[0],
        "data": row[1],
        "dezenas": list(row[2:8]),
        "acumulado": None if row[8] is None else bool(row[8]),
        "estimativa_proximo": row[9],
        "acumulado_proximo": row[10],
        "local": row[11],
        "fonte": row[12],
        "rateio": [{"faixa": nomes.get(f, str(f)), "ganhadores": g, "premio": v}
                   for f, g, v in rateio],
    }


def ler_resumo_banco(caminho: str | Path) -> dict[str, Any] | None:
    """Tamanho do banco para a tela de Dados: total, último, sorteios no ano do
    último concurso e quantos vieram (ou foram conferidos) com a Caixa."""
    caminho = Path(caminho)
    if not caminho.exists():
        return None
    con = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
    try:
        total, primeiro, ultimo, data = con.execute(
            "SELECT COUNT(*), MIN(numero), MAX(numero), MAX(data_sorteio) FROM concurso"
        ).fetchone()
        if not total:
            return None
        ano = int(data[:4])
        no_ano = con.execute("SELECT COUNT(*) FROM concurso WHERE substr(data_sorteio, 1, 4) = ?",
                             (f"{ano:04d}",)).fetchone()[0]
        caixa = con.execute("SELECT COUNT(*) FROM concurso WHERE fonte = 'caixa-api'").fetchone()[0]
    except sqlite3.OperationalError:
        return None
    finally:
        con.close()
    return {
        "total": total, "primeiro": primeiro, "ultimo": ultimo, "data_ultimo": data,
        "ano": ano, "sorteios_no_ano": no_ano, "da_caixa": caixa,
        "faltando": (ultimo - primeiro + 1) - total,
    }

_SQL_BIN = ("SELECT valor, bin, x1, x2, x3, x4, x5, x6, cartoes, valida, troca_para "
            "FROM qmaternion_bin ORDER BY valor")


def ler_tabela_bin(caminho: str | Path) -> list[dict[str, Any]] | None:
    """Tabela `qmaternion_bin` (0..63 em notação BIN), somente leitura.

    Devolve None se o arquivo não existir ou ainda não tiver a tabela (banco
    criado antes da versão 4 do schema: qualquer `python run.py db ...` a cria).
    """
    caminho = Path(caminho)
    if not caminho.exists():
        return None
    con = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
    try:
        linhas = con.execute(_SQL_BIN).fetchall()
    except sqlite3.OperationalError:
        return None
    finally:
        con.close()
    campos = ("valor", "bin", "x1", "x2", "x3", "x4", "x5", "x6", "cartoes", "valida", "troca_para")
    return [dict(zip(campos, linha)) for linha in linhas] or None


_SQL_TODOS = "SELECT numero, data_sorteio, d1, d2, d3, d4, d5, d6 FROM concurso ORDER BY numero"
_FAIXAS = {6: "sena", 5: "quina", 4: "quadra"}


def buscar_ja_sorteados(
    caminho: str | Path, dezenas: Iterable[int], minimo: int = 4, limite: int = 30
) -> dict[str, Any]:
    """Concursos do banco que coincidem com a seleção da cartela. Somente leitura.

    - `completos`: concursos cujas 6 dezenas estão todas na seleção — com 6
      dezenas marcadas, é o jogo inteiro que já saiu.
    - `parciais`: concursos com `minimo`..5 acertos (quina/quadra), os de mais
      acertos primeiro, até `limite`; `contagem` traz o total por faixa.
    Cada concurso vem com número, data ISO, ano, dezenas e `acertos` (as
    dezenas da seleção que saíram nele). Banco ausente ou vazio: listas vazias.
    """
    selecao = {int(d) for d in dezenas}
    vazio: dict[str, Any] = {
        "total_concursos": 0, "completos": [], "parciais": [],
        "contagem": {"sena": 0, "quina": 0, "quadra": 0},
        "restritas": [], "bloqueadas": [],
        "frequencia": {"referencia": None, "dezenas": []},
    }
    caminho = Path(caminho)
    if not caminho.exists() or len(selecao) < minimo:
        return vazio
    con = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
    try:
        linhas = con.execute(_SQL_TODOS).fetchall()
    except sqlite3.OperationalError:
        return vazio
    finally:
        con.close()

    completos: list[dict[str, Any]] = []
    parciais: list[dict[str, Any]] = []
    contagem = {"sena": 0, "quina": 0, "quadra": 0}
    for numero, data, *bolas in linhas:
        acertos = sorted(selecao.intersection(bolas))
        if len(acertos) < minimo:
            continue
        item = {
            "numero": numero, "data": data, "ano": int(str(data)[:4]),
            "dezenas": sorted(bolas), "acertos": acertos,
        }
        contagem[_FAIXAS[len(acertos)]] += 1
        (completos if len(acertos) == DEZENAS_POR_JOGO else parciais).append(item)
    parciais.sort(key=lambda c: (-len(c["acertos"]), -c["numero"]))

    # Dezenas que fecham um concurso antigo: numa quadra sobram 2 e só uma
    # pode entrar; numa quina sobra 1 e ela fica bloqueada (seria a sena).
    restritas: list[dict[str, Any]] = []
    bloqueadas: set[int] = set()
    for c in parciais:
        faltam = [d for d in c["dezenas"] if d not in selecao]
        c["faltam"] = faltam
        if len(c["acertos"]) == DEZENAS_POR_JOGO - 1:
            bloqueadas.update(faltam)
        restritas.append({"numero": c["numero"], "ano": c["ano"],
                          "faltam": faltam, "faixa": _FAIXAS[len(c["acertos"])]})
    candidatas = sorted({d for r in restritas for d in r["faltam"]})

    return {
        "total_concursos": len(linhas),
        "completos": completos,
        "parciais": parciais[:limite],
        "contagem": contagem,
        "restritas": restritas[:limite],
        "bloqueadas": sorted(bloqueadas),
        "frequencia": _frequencia_mes_ano(linhas, candidatas),
    }


def _frequencia_mes_ano(linhas: list[tuple], dezenas: list[int]) -> dict[str, Any]:
    """Quantas vezes cada dezena saiu no mês e no ano do último concurso do banco."""
    if not linhas or not dezenas:
        return {"referencia": None, "dezenas": []}
    ultima = str(linhas[-1][1])
    ano, mes = ultima[:4], ultima[:7]
    alvo = set(dezenas)
    conta = {d: {"mes": 0, "ano": 0, "total": 0} for d in dezenas}
    for _numero, data, *bolas in linhas:
        data = str(data)
        for d in alvo.intersection(bolas):
            conta[d]["total"] += 1
            if data.startswith(ano):
                conta[d]["ano"] += 1
                if data.startswith(mes):
                    conta[d]["mes"] += 1
    sorteios_mes = sum(1 for _n, data, *_ in linhas if str(data).startswith(mes))
    sorteios_ano = sum(1 for _n, data, *_ in linhas if str(data).startswith(ano))
    return {
        "referencia": {"mes": mes, "ano": int(ano),
                       "sorteios_mes": sorteios_mes, "sorteios_ano": sorteios_ano},
        "dezenas": [{"dezena": d, **conta[d]} for d in dezenas],
    }


# ---------------------------------------------------------------------------
# Banco
# ---------------------------------------------------------------------------
def _registrar_funcoes_matematicas(con: sqlite3.Connection) -> None:
    """Garante exp() e ln() no SQL (a visão v_premiacao usa as duas).

    Nem todo SQLite embutido no Python vem com as funções matemáticas
    ligadas (depende da compilação, sobretudo no Windows).
    """
    try:
        con.execute("SELECT exp(1), ln(2)")
    except sqlite3.OperationalError:
        con.create_function("exp", 1, math.exp, deterministic=True)
        con.create_function("ln", 1, math.log, deterministic=True)


class BancoSorteios:
    def __init__(self, caminho: str | Path):
        self.caminho = Path(caminho)
        if str(caminho) != ":memory:":
            self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(str(caminho))
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        _registrar_funcoes_matematicas(self.con)
        self.criar_schema()

    # -- ciclo de vida ------------------------------------------------------
    def criar_schema(self) -> None:
        sql = resources.files("megasena.db").joinpath("schema.sql").read_text(encoding="utf-8")
        with self.con:
            self.con.executescript(sql)
            self.con.execute(
                "INSERT OR REPLACE INTO meta (chave, valor) VALUES ('schema_versao', ?)",
                (SCHEMA_VERSAO,),
            )

    def fechar(self) -> None:
        self.con.close()

    def __enter__(self) -> "BancoSorteios":
        return self

    def __exit__(self, *_exc) -> None:
        self.fechar()

    # -- escrita ------------------------------------------------------------
    def gravar(self, registros: Iterable[RegistroConcurso]) -> ResultadoGravacao:
        """Insere ou atualiza concursos numa única transação.

        Regra de prioridade: a API da Caixa é oficial e sobrescreve o que veio
        da planilha. A planilha nunca sobrescreve um concurso já conferido com
        a Caixa — só preenche o que falta ou relê a si mesma.
        """
        res = ResultadoGravacao()
        with self.con:
            for r in registros:
                atual = self.con.execute(
                    "SELECT * FROM concurso WHERE numero = ?", (r.numero,)
                ).fetchone()

                if atual is None:
                    self._inserir(r)
                    res.inseridos.append(r.numero)
                    continue

                if atual["fonte"] == FONTE_CAIXA and r.fonte != FONTE_CAIXA:
                    self._registrar_divergencias(atual, r, res, nova_prevalece=False)
                    res.mantidos.append(r.numero)
                    continue

                self._registrar_divergencias(atual, r, res, nova_prevalece=True)
                self.con.execute("DELETE FROM rateio WHERE concurso = ?", (r.numero,))
                self.con.execute("DELETE FROM concurso WHERE numero = ?", (r.numero,))
                self._inserir(r)
                res.atualizados.append(r.numero)
        return res

    def _inserir(self, r: RegistroConcurso) -> None:
        self.con.execute(
            """
            INSERT INTO concurso (
                numero, data_sorteio, d1, d2, d3, d4, d5, d6, ordem_sorteio,
                acumulado, valor_arrecadado, valor_acumulado_proximo,
                valor_estimado_proximo, local_sorteio, fonte
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                r.numero, r.data, *r.dezenas,
                _fmt(r.ordem_sorteio) if r.ordem_sorteio else None,
                None if r.acumulado is None else int(r.acumulado),
                r.valor_arrecadado, r.valor_acumulado_proximo,
                r.valor_estimado_proximo, r.local_sorteio, r.fonte,
            ),
        )
        self.con.executemany(
            "INSERT INTO rateio (concurso, faixa, descricao, ganhadores, valor_premio)"
            " VALUES (?, ?, ?, ?, ?)",
            [(r.numero, p.faixa, p.descricao, p.ganhadores, p.valor_premio) for p in r.rateio],
        )

    def _registrar_divergencias(
        self, atual: sqlite3.Row, novo: RegistroConcurso, res: ResultadoGravacao,
        *, nova_prevalece: bool,
    ) -> None:
        antes = {
            "dezenas": _fmt(atual[f"d{i}"] for i in range(1, 7)),
            "data_sorteio": atual["data_sorteio"],
        }
        depois = {"dezenas": _fmt(novo.dezenas), "data_sorteio": novo.data}
        for campo in antes:
            if antes[campo] == depois[campo]:
                continue
            if nova_prevalece:
                registro = (novo.numero, campo, antes[campo], atual["fonte"],
                            depois[campo], novo.fonte)
            else:
                registro = (novo.numero, campo, depois[campo], novo.fonte,
                            antes[campo], atual["fonte"])
            self.con.execute(
                "INSERT OR IGNORE INTO divergencia (concurso, campo, valor_anterior,"
                " fonte_anterior, valor_novo, fonte_nova) VALUES (?, ?, ?, ?, ?, ?)",
                registro,
            )
            res.divergencias.append((novo.numero, campo, registro[2], registro[4]))

    # -- consultas ----------------------------------------------------------
    def total(self) -> int:
        return self.con.execute("SELECT COUNT(*) FROM concurso").fetchone()[0]

    def ultimo_concurso(self) -> int | None:
        return self.con.execute("SELECT MAX(numero) FROM concurso").fetchone()[0]

    def numeros(self) -> set[int]:
        return {row[0] for row in self.con.execute("SELECT numero FROM concurso")}

    def concursos_sem_conferencia(self) -> list[int]:
        return [row[0] for row in self.con.execute(
            "SELECT numero FROM concurso WHERE fonte <> ? ORDER BY numero", (FONTE_CAIXA,)
        )]

    def sorteios(self) -> Iterator[sqlite3.Row]:
        yield from self.con.execute(
            "SELECT numero, data_sorteio, d1, d2, d3, d4, d5, d6, fonte"
            " FROM concurso ORDER BY numero"
        )

    def consultar(self, sql: str, params: Iterable[Any] = ()) -> tuple[list[str], list[tuple]]:
        """Executa uma consulta somente-leitura e devolve (colunas, linhas)."""
        self.con.execute("PRAGMA query_only = ON")
        try:
            cur = self.con.execute(sql, tuple(params))
            colunas = [d[0] for d in (cur.description or [])]
            return colunas, [tuple(row) for row in cur.fetchall()]
        finally:
            self.con.execute("PRAGMA query_only = OFF")

    def resumo(self) -> dict[str, Any]:
        primeiro, ultimo, data_ini, data_fim = self.con.execute(
            "SELECT MIN(numero), MAX(numero), MIN(data_sorteio), MAX(data_sorteio) FROM concurso"
        ).fetchone()
        return {
            "arquivo": str(self.caminho),
            "total": self.total(),
            "concurso_inicial": primeiro,
            "concurso_final": ultimo,
            "data_inicial": data_ini,
            "data_final": data_fim,
            "por_ano": [dict(r) for r in self.con.execute("SELECT * FROM v_ano ORDER BY ano")],
            "lacunas": [dict(r) for r in self.con.execute("SELECT * FROM v_lacuna ORDER BY de")],
            "divergencias": self.con.execute("SELECT COUNT(*) FROM divergencia").fetchone()[0],
        }

    # -- integração com o resto do app --------------------------------------
    def exportar_historico_json(self, destino: str | Path) -> Path:
        """Grava `historico_oficial.json` no formato que o analisador e a API já leem."""
        destino = Path(destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        sorteios = []
        por_ano: dict[str, int] = {}
        for row in self.sorteios():
            ano = row["data_sorteio"][:4]
            por_ano[ano] = por_ano.get(ano, 0) + 1
            sorteios.append({
                "concurso": row["numero"],
                "data": datetime.strptime(row["data_sorteio"], "%Y-%m-%d").strftime("%d/%m/%Y"),
                "dezenas": [row[f"d{i}"] for i in range(1, 7)],
                "fonte": row["fonte"],
            })
        destino.write_text(
            json.dumps(
                {
                    "tipo": "historico_oficial",
                    "total": len(sorteios),
                    "concurso_inicial": sorteios[0]["concurso"] if sorteios else None,
                    "concurso_final": sorteios[-1]["concurso"] if sorteios else None,
                    "importado_em": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                    "por_aba": por_ano,
                    "sorteios": sorteios,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return destino


def registros_da_planilha(caminho: str | Path) -> list[RegistroConcurso]:
    """Lê uma planilha (.xlsx, .xlsm ou .csv) e converte para registros do banco."""
    from ..core.importers import importar_planilha

    resultado = importar_planilha(caminho)
    return registros_do_resultado(resultado)


def registros_do_resultado(resultado) -> list[RegistroConcurso]:
    """Converte um `ResultadoImportacao` em registros do banco."""
    return [
        RegistroConcurso(
            numero=s.concurso,
            data=s.data,
            dezenas=s.dezenas,
            fonte=f"planilha:{s.fonte}",
        )
        for s in resultado.sorteios
    ]
