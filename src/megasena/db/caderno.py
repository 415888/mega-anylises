"""Caderno dos jogos feitos: as apostas que você realmente pagou.

Fica num arquivo SQLite próprio (`data/caderno.db`), separado do banco de
concursos (`data/megasena.db`). Assim:

* os concursos oficiais nunca são alterados pelo caderno;
* o `megasena.db` pode ser atualizado (Caixa, planilha, nova versão do
  projeto) sem apagar os seus jogos — o `caderno.db` não vai para o Git.

A conferência lê o `megasena.db` só para leitura: para cada jogo com número
de concurso, cruza as dezenas com o resultado e conta quantas apostas
simples (combinações de 6) deram sena, quina e quadra. Uma aposta com n
dezenas e k acertos cobre C(n, 6) combinações, das quais

    senas   = C(k, 6)
    quinas  = C(k, 5) · C(n − k, 1)
    quadras = C(k, 4) · C(n − k, 2)

O resumo também traz quantas quadras/quinas/senas o acaso prevê para o
mesmo volume de apostas (soma de C(n, 6) · p_faixa), para você comparar o
que aconteceu com o que era de esperar.
"""

from __future__ import annotations

import csv
import io
import sqlite3
from dataclasses import dataclass
from math import comb
from pathlib import Path
from typing import Any, Iterable

from ..core.constants import N_MAX, N_MIN

MIN_DEZENAS = 6
MAX_DEZENAS = 20
TIPOS = ("comum", "virada")
ANO_MIN = 1996  # primeiro concurso da Mega-Sena: 11/03/1996

TOTAL_COMBINACOES = comb(60, 6)  # 50.063.860
# Probabilidade de uma aposta simples (6 dezenas) cair em cada faixa.
P_FAIXA = {
    "sena": 1 / TOTAL_COMBINACOES,
    "quina": comb(6, 5) * comb(54, 1) / TOTAL_COMBINACOES,
    "quadra": comb(6, 4) * comb(54, 2) / TOTAL_COMBINACOES,
}
_FAIXA_RATEIO = {"sena": 1, "quina": 2, "quadra": 3}

SCHEMA = """
CREATE TABLE IF NOT EXISTS jogo_feito (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ano           INTEGER NOT NULL CHECK (ano BETWEEN 1996 AND 2100),
    mes           INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    tipo          TEXT    NOT NULL DEFAULT 'comum' CHECK (tipo IN ('comum', 'virada')),
    concurso      INTEGER CHECK (concurso IS NULL OR concurso > 0),
    dezenas       TEXT    NOT NULL,      -- '04 15 23 31 42 58' (crescente)
    qtd_dezenas   INTEGER NOT NULL CHECK (qtd_dezenas BETWEEN 6 AND 20),
    valor_pago    REAL    CHECK (valor_pago IS NULL OR valor_pago >= 0),
    premio        REAL    CHECK (premio IS NULL OR premio >= 0),
    observacao    TEXT,
    cota          TEXT,                  -- '3/20': 3 de 20 cotas de um bolão; vazio = jogo só seu
    criado_em     TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    atualizado_em TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_jogo_feito_periodo ON jogo_feito (ano, mes);
CREATE INDEX IF NOT EXISTS idx_jogo_feito_concurso ON jogo_feito (concurso);
"""

COLUNAS_CSV = ("ano", "mes", "tipo", "concurso", "dezenas", "valor_pago", "premio", "observacao",
               "cota")


# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------
@dataclass
class JogoFeito:
    ano: int
    mes: int
    dezenas: list[int]
    tipo: str = "comum"
    concurso: int | None = None
    valor_pago: float | None = None
    premio: float | None = None
    observacao: str | None = None
    cota: str | None = None   # '3/20' = 3 de 20 cotas de um bolão

    def __post_init__(self) -> None:
        self.dezenas = sorted({int(d) for d in self.dezenas})
        if not MIN_DEZENAS <= len(self.dezenas) <= MAX_DEZENAS:
            raise ValueError(
                f"um jogo tem de {MIN_DEZENAS} a {MAX_DEZENAS} dezenas diferentes "
                f"(recebi {len(self.dezenas)})"
            )
        if not all(N_MIN <= d <= N_MAX for d in self.dezenas):
            raise ValueError(f"dezenas fora de {N_MIN}..{N_MAX}")
        self.ano, self.mes = int(self.ano), int(self.mes)
        if not ANO_MIN <= self.ano <= 2100:
            raise ValueError(f"ano inválido: {self.ano}")
        if not 1 <= self.mes <= 12:
            raise ValueError(f"mês inválido: {self.mes}")
        self.tipo = normalizar_tipo(self.tipo)
        if self.concurso is not None:
            self.concurso = int(self.concurso)
            if self.concurso <= 0:
                raise ValueError("concurso deve ser positivo")
        for nome in ("valor_pago", "premio"):
            valor = getattr(self, nome)
            if valor is not None and float(valor) < 0:
                raise ValueError(f"{nome} não pode ser negativo")
        self.observacao = (self.observacao or "").strip() or None
        fracao = ler_cota(self.cota)
        self.cota = f"{fracao[0]}/{fracao[1]}" if fracao else None


def ler_cota(valor: Any) -> tuple[int, int] | None:
    """'3/20' -> (3, 20): cotas suas e total do bolão. Vazio -> None."""
    texto = str(valor or "").replace(" ", "")
    if not texto:
        return None
    try:
        minhas, total = (int(p) for p in texto.split("/"))
    except ValueError as exc:
        raise ValueError(f"cota inválida: {valor!r} (use, por exemplo, 3/20)") from exc
    if not (1 <= minhas <= total and 2 <= total <= 999):
        raise ValueError(f"cota inválida: {valor!r} (use, por exemplo, 3/20)")
    return minhas, total


def normalizar_tipo(valor: Any) -> str:
    texto = str(valor or "comum").strip().lower()
    if texto in ("virada", "mega da virada", "mega-virada", "v"):
        return "virada"
    if texto in ("comum", "normal", "regular", "c", ""):
        return "comum"
    raise ValueError(f"tipo de concurso inválido: {valor!r} (use comum ou virada)")


def ler_dezenas(texto: Any) -> list[int]:
    """'04 15, 23-31;42 58' -> [4, 15, 23, 31, 42, 58]."""
    if isinstance(texto, (list, tuple, set)):
        return [int(d) for d in texto]
    partes = str(texto or "").replace(",", " ").replace(";", " ").replace("-", " ").split()
    try:
        return [int(p) for p in partes]
    except ValueError as exc:
        raise ValueError(f"dezenas inválidas: {texto!r}") from exc


def _fmt(dezenas: Iterable[int]) -> str:
    return " ".join(f"{d:02d}" for d in dezenas)


# ---------------------------------------------------------------------------
# Matemática da conferência
# ---------------------------------------------------------------------------
def faixas(qtd_dezenas: int, acertos: int) -> dict[str, int]:
    """Apostas simples premiadas numa aposta de n dezenas com k acertos."""
    n, k = qtd_dezenas, acertos
    return {
        "sena": comb(k, 6),
        "quina": comb(k, 5) * comb(n - k, 1),
        "quadra": comb(k, 4) * comb(n - k, 2),
    }


def esperado_acaso(qtd_dezenas: int) -> dict[str, float]:
    """Quadras/quinas/senas que o acaso prevê para uma aposta de n dezenas."""
    apostas = comb(qtd_dezenas, 6)
    return {faixa: apostas * p for faixa, p in P_FAIXA.items()}


# ---------------------------------------------------------------------------
# Leitura do banco de concursos (somente leitura)
# ---------------------------------------------------------------------------
class _Concursos:
    """Resultados, rateio e preço lidos do megasena.db, sem alterá-lo."""

    def __init__(self, caminho: str | Path | None):
        self.resultados: dict[int, tuple[str, list[int]]] = {}
        self.rateio: dict[tuple[int, int], float] = {}
        self.precos: list[tuple[int, float]] = []
        self.ultimo_por_mes: dict[str, int] = {}
        if caminho is None or not Path(caminho).exists():
            return
        con = sqlite3.connect(f"{Path(caminho).resolve().as_uri()}?mode=ro", uri=True)
        try:
            for numero, data, *bolas in con.execute(
                "SELECT numero, data_sorteio, d1, d2, d3, d4, d5, d6 FROM concurso ORDER BY numero"
            ):
                self.resultados[numero] = (data, list(bolas))
                self.ultimo_por_mes[data[:7]] = numero
            try:
                self.rateio = {(c, f): v for c, f, v in con.execute(
                    "SELECT concurso, faixa, valor_premio FROM rateio")}
                self.precos = [tuple(r) for r in con.execute(
                    "SELECT a_partir_de, valor FROM preco_aposta ORDER BY a_partir_de")]
            except sqlite3.OperationalError:
                pass
        except sqlite3.OperationalError:  # arquivo sem a tabela `concurso`
            pass
        finally:
            con.close()

    def concurso_de_referencia(self, ano: int, mes: int) -> int | None:
        """Último concurso do banco até o fim do mês (para achar o preço)."""
        chave = f"{ano:04d}-{mes:02d}"
        meses = [m for m in self.ultimo_por_mes if m <= chave]
        return self.ultimo_por_mes[max(meses)] if meses else None

    def preco(self, concurso: int | None) -> float | None:
        if concurso is None:
            return None
        valor = None
        for a_partir_de, preco in self.precos:
            if a_partir_de <= concurso:
                valor = preco
        return valor


# ---------------------------------------------------------------------------
# Caderno
# ---------------------------------------------------------------------------
class Caderno:
    def __init__(self, caminho: str | Path, banco_concursos: str | Path | None = None):
        self.caminho = Path(caminho)
        self.banco_concursos = banco_concursos
        if str(caminho) != ":memory:":
            self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(str(caminho))
        self.con.row_factory = sqlite3.Row
        with self.con:
            self.con.executescript(SCHEMA)
            # Cadernos criados antes do bolão não têm a coluna.
            if "cota" not in {r[1] for r in self.con.execute("PRAGMA table_info(jogo_feito)")}:
                self.con.execute("ALTER TABLE jogo_feito ADD COLUMN cota TEXT")

    def fechar(self) -> None:
        self.con.close()

    def __enter__(self) -> "Caderno":
        return self

    def __exit__(self, *_exc) -> None:
        self.fechar()

    # -- escrita ------------------------------------------------------------
    def _valores(self, j: JogoFeito) -> tuple:
        return (j.ano, j.mes, j.tipo, j.concurso, _fmt(j.dezenas), len(j.dezenas),
                j.valor_pago, j.premio, j.observacao, j.cota)

    def adicionar(self, jogo: JogoFeito) -> int:
        with self.con:
            cur = self.con.execute(
                "INSERT INTO jogo_feito (ano, mes, tipo, concurso, dezenas, qtd_dezenas,"
                " valor_pago, premio, observacao, cota) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                self._valores(jogo),
            )
        return int(cur.lastrowid)

    def atualizar(self, jogo_id: int, jogo: JogoFeito) -> bool:
        with self.con:
            cur = self.con.execute(
                "UPDATE jogo_feito SET ano = ?, mes = ?, tipo = ?, concurso = ?, dezenas = ?,"
                " qtd_dezenas = ?, valor_pago = ?, premio = ?, observacao = ?, cota = ?,"
                " atualizado_em = datetime('now', 'localtime') WHERE id = ?",
                (*self._valores(jogo), jogo_id),
            )
        return cur.rowcount > 0

    def remover(self, jogo_id: int) -> bool:
        with self.con:
            cur = self.con.execute("DELETE FROM jogo_feito WHERE id = ?", (jogo_id,))
        return cur.rowcount > 0

    # -- leitura ------------------------------------------------------------
    def jogos(self, ano: int | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM jogo_feito"
        params: tuple = ()
        if ano is not None:
            sql += " WHERE ano = ?"
            params = (ano,)
        sql += " ORDER BY ano DESC, mes DESC, concurso DESC, id DESC"
        return [dict(r) for r in self.con.execute(sql, params)]

    def anos(self) -> list[int]:
        return [r[0] for r in self.con.execute(
            "SELECT DISTINCT ano FROM jogo_feito ORDER BY ano DESC")]

    def conferir(self, ano: int | None = None) -> dict[str, Any]:
        """Jogos conferidos contra os concursos + resumo por ano e por mês."""
        base = _Concursos(self.banco_concursos)
        jogos = [_conferir_jogo(j, base) for j in self.jogos(ano)]
        return {
            "jogos": jogos,
            "anos": self.anos(),
            "por_ano": _resumir(jogos, lambda j: (j["ano"],)),
            "por_mes": _resumir(jogos, lambda j: (j["ano"], j["mes"])),
            "total": _resumir(jogos, lambda j: ())[0] if jogos else None,
        }

    # -- CSV ----------------------------------------------------------------
    def exportar_csv(self) -> str:
        saida = io.StringIO()
        escritor = csv.writer(saida, delimiter=";", lineterminator="\n")
        escritor.writerow(COLUNAS_CSV)
        for j in reversed(self.jogos()):
            escritor.writerow([
                j["ano"], j["mes"], j["tipo"], j["concurso"] or "", j["dezenas"],
                _num_csv(j["valor_pago"]), _num_csv(j["premio"]), j["observacao"] or "", j["cota"] or "",
            ])
        return saida.getvalue()

    def importar_csv(self, texto: str) -> dict[str, Any]:
        """Lê um CSV (; ou ,) com as colunas de `COLUNAS_CSV`. Tudo ou nada."""
        texto = texto.lstrip("\ufeff")
        amostra = texto.splitlines()[0] if texto.strip() else ""
        delim = ";" if amostra.count(";") >= amostra.count(",") else ","
        leitor = csv.DictReader(io.StringIO(texto), delimiter=delim)
        campos = {(c or "").strip().lower() for c in (leitor.fieldnames or [])}
        faltando = {"ano", "mes", "dezenas"} - campos
        if faltando:
            raise ValueError("o CSV precisa das colunas ano, mes e dezenas "
                             f"(faltam: {', '.join(sorted(faltando))})")
        jogos: list[JogoFeito] = []
        erros: list[str] = []
        for i, linha in enumerate(leitor, start=2):
            linha = {(k or "").strip().lower(): (v or "").strip() for k, v in linha.items()}
            if not any(linha.values()):
                continue
            try:
                jogos.append(JogoFeito(
                    ano=int(linha["ano"]), mes=int(linha["mes"]),
                    tipo=linha.get("tipo") or "comum",
                    concurso=int(linha["concurso"]) if linha.get("concurso") else None,
                    dezenas=ler_dezenas(linha["dezenas"]),
                    valor_pago=_ler_num(linha.get("valor_pago")),
                    premio=_ler_num(linha.get("premio")),
                    observacao=linha.get("observacao"),
                    cota=linha.get("cota"),
                ))
            except (ValueError, KeyError) as exc:
                erros.append(f"linha {i}: {exc}")
        if erros:
            raise ValueError("; ".join(erros[:10]))
        with self.con:
            for j in jogos:
                self.con.execute(
                    "INSERT INTO jogo_feito (ano, mes, tipo, concurso, dezenas, qtd_dezenas,"
                    " valor_pago, premio, observacao, cota) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    self._valores(j),
                )
        return {"importados": len(jogos)}


def _num_csv(valor: float | None) -> str:
    return "" if valor is None else f"{valor:.2f}".replace(".", ",")


def _ler_num(texto: str | None) -> float | None:
    """Aceita '6,00', '6.00', 'R$ 1.234,56'."""
    texto = (texto or "").replace("R$", "").strip()
    if not texto:
        return None
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    return float(texto)


def _conferir_jogo(j: dict[str, Any], base: _Concursos) -> dict[str, Any]:
    dezenas = [int(d) for d in j["dezenas"].split()]
    n = len(dezenas)
    concurso = j["concurso"]
    ref = concurso or base.concurso_de_referencia(j["ano"], j["mes"])
    preco = base.preco(ref)
    # Num bolão, só a sua parte do custo e do prêmio conta.
    minhas, total = ler_cota(j.get("cota")) or (1, 1)
    valor_estimado = round(comb(n, 6) * preco * minhas / total, 2) if preco is not None else None
    item: dict[str, Any] = {
        **j,
        "dezenas": dezenas,
        "apostas_simples": comb(n, 6),
        "valor_estimado": valor_estimado,
        "valor": j["valor_pago"] if j["valor_pago"] is not None else valor_estimado,
        "situacao": "sem_concurso",
        "resultado": None,
        "data_sorteio": None,
        "acertos": [],
        "faixas": {"sena": 0, "quina": 0, "quadra": 0},
        "premio_estimado": None,
        "premio_pendente": False,   # acertou, mas a Caixa ainda não publicou o rateio
        "esperado": esperado_acaso(n),
    }
    if concurso is not None:
        if concurso in base.resultados:
            data, bolas = base.resultados[concurso]
            acertos = sorted(set(dezenas) & set(bolas))
            fx = faixas(n, len(acertos))
            premio = None
            if any(fx.values()):
                valores = [base.rateio.get((concurso, _FAIXA_RATEIO[f])) for f in fx if fx[f]]
                if all(v is not None for v in valores):
                    centavos = sum(fx[f] * round(base.rateio[(concurso, _FAIXA_RATEIO[f])] * 100)
                                   for f in fx if fx[f])
                    premio = centavos * minhas // total / 100   # a parte não passa do centavo
            else:
                premio = 0.0
            item.update(situacao="conferido", resultado=bolas, data_sorteio=data,
                        acertos=acertos, faixas=fx, premio_estimado=premio,
                        premio_pendente=premio is None and j["premio"] is None)
        else:
            item["situacao"] = "aguardando"
    item["premio_considerado"] = (j["premio"] if j["premio"] is not None
                                  else item["premio_estimado"] or 0.0)
    return item


def _resumir(jogos: list[dict[str, Any]], chave) -> list[dict[str, Any]]:
    grupos: dict[tuple, dict[str, Any]] = {}
    for j in jogos:
        k = chave(j)
        g = grupos.setdefault(k, {
            "jogos": 0, "virada": 0, "apostas_simples": 0, "gasto": 0.0,
            "sem_valor": 0, "premios": 0.0, "premio_pendente": 0, "conferido": 0, "aguardando": 0,
            "sem_concurso": 0, "max_acertos": None,
            "faixas": {"sena": 0, "quina": 0, "quadra": 0},
            "esperado": {"sena": 0.0, "quina": 0.0, "quadra": 0.0},
        })
        if len(k) >= 1:
            g["ano"] = k[0]
        if len(k) == 2:
            g["mes"] = k[1]
        g["jogos"] += 1
        g["virada"] += j["tipo"] == "virada"
        g["apostas_simples"] += j["apostas_simples"]
        if j["valor"] is None:
            g["sem_valor"] += 1
        else:
            g["gasto"] += j["valor"]
        g["premios"] += j["premio_considerado"] or 0.0
        g["premio_pendente"] += j["premio_pendente"]
        g[j["situacao"]] += 1
        if j["situacao"] == "conferido":
            qtd = len(j["acertos"])
            g["max_acertos"] = qtd if g["max_acertos"] is None else max(g["max_acertos"], qtd)
            for f in g["faixas"]:
                g["faixas"][f] += j["faixas"][f]
                g["esperado"][f] += j["esperado"][f]
    saida = []
    for k in sorted(grupos, reverse=True):
        g = grupos[k]
        g["gasto"] = round(g["gasto"], 2)
        g["premios"] = round(g["premios"], 2)
        g["saldo"] = round(g["premios"] - g["gasto"], 2)
        g["esperado"] = {f: round(v, 12) for f, v in g["esperado"].items()}
        saida.append(g)
    return saida



def conferir_jogos(jogos: Iterable[JogoFeito], banco_concursos: str | Path | None) -> dict[str, Any]:
    """Confere jogos que não estão num caderno.db: os do app no celular, que
    guarda o Caderno no próprio aparelho e só manda os jogos para conferir.
    Devolve o mesmo formato de `Caderno.conferir`, e nada é gravado."""
    base = _Concursos(banco_concursos)
    linhas = []
    for i, j in enumerate(jogos, 1):
        linhas.append({
            "id": i, "ano": j.ano, "mes": j.mes, "tipo": j.tipo, "concurso": j.concurso,
            "dezenas": _fmt(j.dezenas), "qtd_dezenas": len(j.dezenas),
            "valor_pago": j.valor_pago, "premio": j.premio, "observacao": j.observacao, "cota": j.cota,
        })
    conferidos = [_conferir_jogo(j, base) for j in linhas]
    return {
        "jogos": conferidos,
        "anos": sorted({j["ano"] for j in conferidos}, reverse=True),
        "por_ano": _resumir(conferidos, lambda j: (j["ano"],)),
        "por_mes": _resumir(conferidos, lambda j: (j["ano"], j["mes"])),
        "total": _resumir(conferidos, lambda j: ())[0] if conferidos else None,
    }

def concursos_do_mes(caminho: str | Path, ano: int, mes: int) -> list[dict[str, Any]]:
    """Concursos do banco num mês (para escolher no formulário). Somente leitura."""
    caminho = Path(caminho)
    if not caminho.exists():
        return []
    con = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
    # A Mega da Virada é sorteada na noite de 31/12; quando o resultado sai
    # já em 1º de janeiro, ele entra junto com os concursos de dezembro.
    virada_atrasada = f"{ano + 1:04d}-01-01" if mes == 12 else ""
    try:
        linhas = con.execute(
            "SELECT numero, data_sorteio FROM concurso WHERE substr(data_sorteio, 1, 7) = ?"
            " OR data_sorteio = ? ORDER BY numero",
            (f"{ano:04d}-{mes:02d}", virada_atrasada)).fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        con.close()
    return [{"numero": n, "data": d, "virada": d.endswith(("-12-31", "-01-01"))}
            for n, d in linhas]
