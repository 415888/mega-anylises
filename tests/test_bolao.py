"""Bolão por link: o JavaScript tem de dar o mesmo que o Python, e o Caderno conta só a sua parte."""

from __future__ import annotations

import json
import random
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

from megasena.db import BancoSorteios, Premio, RegistroConcurso
from megasena.db.caderno import Caderno, JogoFeito, conferir_jogos, faixas, ler_cota

PWA = Path(__file__).parents[1] / "src/megasena/web/pwa"
SORTEADAS = [7, 15, 22, 33, 41, 58]


def _node(tmp_path, codigo: str, entrada=None):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    (tmp_path / "bolao-calculo.mjs").write_text(
        (PWA / "bolao-calculo.js").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "t.mjs").write_text(
        "import * as B from './bolao-calculo.mjs';\nimport { readFileSync } from 'node:fs';\n"
        "const entrada = JSON.parse(readFileSync(0, 'utf8') || 'null');\n" + codigo, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.mjs")], input=json.dumps(entrada),
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


@pytest.fixture
def banco(tmp_path):
    caminho = tmp_path / "m.db"
    with BancoSorteios(caminho) as b:
        b.gravar([RegistroConcurso(numero=3100, data="2027-01-01", dezenas=SORTEADAS, fonte="caixa-api", rateio=[
            Premio(1, "6", 3, 333333333.37), Premio(2, "5", 900, 41234.57), Premio(3, "4", 60000, 1003.99)])])
    return caminho


def test_faixas_em_js_iguais_as_do_python(tmp_path):
    casos = [[n, k] for n in range(6, 21) for k in range(0, 7)]
    assert _node(tmp_path, "console.log(JSON.stringify(entrada.map(([n, k]) => B.faixas(n, k))));", casos) \
        == [faixas(n, k) for n, k in casos]


def test_parte_do_bolao_em_js_igual_a_do_caderno(tmp_path, banco):
    rng = random.Random(1)
    casos = []
    for _ in range(300):
        n = rng.randint(6, 20)
        k = rng.choice([0, 3, 4, 4, 5, 6])
        fora = [d for d in range(1, 61) if d not in SORTEADAS]
        total = rng.randint(2, 100)
        casos.append({"dezenas": sorted(rng.sample(SORTEADAS, k) + rng.sample(fora, n - k)),
                      "total": total, "minhas": rng.randint(1, total)})
    rateio = [{"faixa": 1, "premio": 333333333.37}, {"faixa": "quina", "premio": 41234.57},
              {"faixa": 3, "premio": 1003.99}]
    js = _node(tmp_path, """
const { casos, dezenas, rateio } = entrada;
console.log(JSON.stringify(casos.map((c) => B.conferir({ jogos: [c.dezenas], cotas: c.total }, { dezenas, rateio }, c.minhas).parte)));
""", {"casos": casos, "dezenas": SORTEADAS, "rateio": rateio})
    py = conferir_jogos([JogoFeito(ano=2026, mes=12, concurso=3100, dezenas=c["dezenas"],
                                   cota=f"{c['minhas']}/{c['total']}") for c in casos], banco)
    assert js == [j["premio_estimado"] for j in py["jogos"]]
    assert any(js)


def test_link_vai_e_volta_e_acusa_alteracao(tmp_path):
    r = _node(tmp_path, """
const falha = (t) => { try { B.doLink(t); return null; } catch (err) { return err.message; } };
const b = { concurso: 3100, virada: true, cotas: 20, valorCota: 4200, jogos: [[58, 7, 15, 22, 33, 41], [1, 2, 3, 4, 5, 6, 60]] };
const link = B.paraLink(b), q = link.split('?')[1];
console.log(JSON.stringify({ link, volta: B.doLink(q), rastreio: B.doLink(q + '&fbclid=x').cotas,
  cortado: falha(q.slice(0, -12)), trocado: falha(q.replace('0715', '0815')), nova: falha(q.replace('v=1', 'v=2')), vazio: falha('oi'),
  invalidos: [{ cotas: 1 }, { cotas: 101 }, { jogos: [] }, { jogos: [[1, 2, 3, 4, 5]] }, { jogos: [[1, 2, 3, 4, 5, 61]] },
    { jogos: [[1, 2, 3, 4, 5, 6], [6, 5, 4, 3, 2, 1]] }, { concurso: null }]
    .map((x) => { try { B.paraLink({ ...b, ...x }); return false; } catch { return true; } }) }));
""")
    assert r["link"].startswith("#/bolao?v=1&c=3100&t=v&q=20&p=4200&j=071522334158-01020304050660&k=")
    assert r["volta"]["jogos"] == [SORTEADAS, [1, 2, 3, 4, 5, 6, 60]]
    assert r["volta"]["virada"] is True and r["volta"]["valorCota"] == 4200
    assert r["rastreio"] == 20
    assert "incompleto" in r["cortado"] and "alterado" in r["trocado"]
    assert "mais nova" in r["nova"]
    assert r["vazio"] and all(r["invalidos"])


def test_js_pendente_valor_da_cota_e_reparte(tmp_path):
    r = _node(tmp_path, """
const j = [[7, 15, 22, 33, 1, 2], [1, 2, 3, 4, 5, 6, 8]];
const c = B.conferir({ jogos: j, cotas: 10 }, { dezenas: [7, 15, 22, 33, 41, 58], rateio: [] }, 1);
console.log(JSON.stringify([c.pendente, c.parte, B.apostas(j), B.valorSugerido(j, 7, 6), B.repartir(1001, j)]));
""")
    assert r == [True, 0, 8, 686, [1.26, 8.75]]   # 48,00 / 7 = 6,857…


def test_cota_no_caderno(tmp_path, banco):
    with Caderno(tmp_path / "c.db", banco) as cad:
        cad.adicionar(JogoFeito(ano=2026, mes=12, concurso=3100, dezenas=[7, 15, 22, 33, 59, 60], cota=" 3 / 20 "))
        j = cad.conferir()["jogos"][0]
        assert (j["cota"], j["premio_estimado"]) == ("3/20", 150.59)   # 1003,99 × 3 ÷ 20 = 150,5985
        texto = cad.exportar_csv()
        assert texto.splitlines()[0].endswith(";cota") and texto.splitlines()[1].endswith(";3/20")
    with Caderno(tmp_path / "d.db", banco) as outro:
        outro.importar_csv(texto)
        assert outro.jogos()[0]["cota"] == "3/20"
    for ruim in ("0/20", "21/20", "3", "a/b", "1/1"):
        with pytest.raises(ValueError):
            ler_cota(ruim)


def test_caderno_antigo_ganha_a_coluna_sem_perder_jogos(tmp_path):
    arq = tmp_path / "velho.db"
    con = sqlite3.connect(arq)
    con.execute("CREATE TABLE jogo_feito (id INTEGER PRIMARY KEY AUTOINCREMENT, ano INTEGER, mes INTEGER, tipo TEXT,"
                " concurso INTEGER, dezenas TEXT, qtd_dezenas INTEGER, valor_pago REAL, premio REAL, observacao TEXT,"
                " criado_em TEXT, atualizado_em TEXT)")
    con.execute("INSERT INTO jogo_feito (ano, mes, tipo, concurso, dezenas, qtd_dezenas, valor_pago)"
                " VALUES (2025, 12, 'comum', 3000, '01 02 03 04 05 06', 6, 6.0)")
    con.commit()
    con.close()
    with Caderno(arq) as cad:
        cad.adicionar(JogoFeito(ano=2026, mes=12, dezenas=[1, 2, 3, 4, 5, 7], cota="1/2"))
        assert [j["cota"] for j in cad.jogos()] == ["1/2", None]


def test_endereco_para_outros_e_o_publicado():
    from megasena.pwa_construir import URL_PUBLICA

    raiz = PWA.parents[3]
    assert f"'{URL_PUBLICA}'" in (PWA / "util.js").read_text(encoding="utf-8")
    # Ao trocar o endereço, nenhum lugar pode ficar com o antigo: a aba Administrador manda o CODIGO_ADMIN para ele.
    assert f'"{URL_PUBLICA.rstrip("/")}"' in (raiz / "src/megasena/config.py").read_text(encoding="utf-8")
    assert f"{URL_PUBLICA}mcp\n" in (raiz / "docs/MCP.md").read_text(encoding="utf-8")


def test_tela_do_bolao_nao_liga_o_motor():
    assert "if (nome !== 'bolao') motor.ligar()" in (PWA / "app.js").read_text(encoding="utf-8")
