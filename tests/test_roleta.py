"""Roleta Qmaternion: distribuição exata, giros e a aba do app web."""

from __future__ import annotations

import random
from collections import Counter
from fractions import Fraction

import pytest

from megasena import roleta


def test_pesos_iguais_ao_estudo_qmaternion():
    from megasena.inferencia import qmaternion as qm

    assert roleta.PESOS == qm.PESOS


@pytest.mark.parametrize("lados", roleta.LADOS)
def test_metade_das_faces_com_giro_repetido_e_uniforme(lados):
    dist = roleta.distribuicao(lados, "metade", "girar")
    assert set(dist) == set(range(1, 61))
    assert all(p == Fraction(1, 60) for p in dist.values())
    assert roleta.uniforme(lados, "metade", "girar")


def test_troca_dobra_a_chance_de_1_a_4():
    dist = roleta.distribuicao(6, "metade", "trocar")
    assert sum(dist.values()) == 1
    for n in (1, 2, 3, 4):
        assert dist[n] == Fraction(2, 64)
    assert all(dist[n] == Fraction(1, 64) for n in range(5, 61))
    assert not roleta.uniforme(6, "metade", "trocar")


def test_regra_de_troca():
    assert [roleta.resolver(t, "trocar") for t in (0, 61, 62, 63)] == [1, 2, 3, 4]
    assert [roleta.resolver(t, "girar") for t in (0, 61, 62, 63)] == [None] * 4
    assert roleta.resolver(23, "girar") == 23


def test_uma_face_so_favorece_poucos_bits():
    dist = roleta.distribuicao(6, "uma", "girar")
    assert dist[1] > dist[3] > dist[7] > dist[15]
    assert not roleta.uniforme(6, "uma", "girar")


def test_toda_dezena_e_alcancavel():
    for faces in roleta.FACES:
        assert all(p > 0 for p in roleta.distribuicao(6, faces, "girar").values())


def test_giro_soma_os_pesos_visiveis():
    rng = random.Random(1)
    for _ in range(200):
        g = roleta.girar(rng)
        assert 0 <= g["total"] <= 63
        assert g["total"] == sum(g["visiveis"].values())
        for w, face in g["faces"].items():
            assert g["visiveis"][w] == (w if face % 2 == 0 else 0)


def test_sortear_jogo_tem_6_dezenas_distintas():
    jogo = roleta.sortear_jogo(random.Random(3))
    assert len(jogo) == 6 == len(set(jogo))
    assert all(1 <= d <= 60 for d in jogo)


def test_monte_carlo_honesto_e_compativel_com_uniforme():
    stats = pytest.importorskip("scipy.stats")
    rng = random.Random(42)
    c = Counter(roleta.sortear_dezena(rng)[0] for _ in range(30_000))
    assert stats.chisquare([c[n] for n in range(1, 61)]).pvalue > 0.001


def test_parametros_invalidos():
    with pytest.raises(ValueError):
        roleta.distribuicao(5)
    with pytest.raises(ValueError):
        roleta.distribuicao(6, "todas")
    with pytest.raises(ValueError):
        roleta.distribuicao(6, "metade", "ignorar")


# ---------------------------------------------------------------------------
# API e front-end
# ---------------------------------------------------------------------------
@pytest.fixture
def cliente(tmp_path):
    pytest.importorskip("fastapi", reason="fastapi não instalado")
    from fastapi.testclient import TestClient

    from megasena.engine import MegaSenaEngine
    from megasena.web.api import criar_app

    engine = MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")
    return TestClient(criar_app(engine, frequencia_do_banco=False))


def test_api_roleta_cartoes_e_distribuicao(cliente):
    r = cliente.get("/api/roleta").json()
    assert r["pesos"] == [32, 1, 16, 2, 8, 4]
    assert [c["nome"] for c in r["cartoes"]] == ["X1", "X2", "X3", "X4", "X5", "X6"]
    x2 = next(c for c in r["cartoes"] if c["peso"] == 1)
    assert x2["dezenas"] == list(range(1, 61, 2))   # X2 = ímpares
    assert r["uniforme"] is True
    assert r["distribuicao"] == pytest.approx([1 / 60] * 60)
    assert r["troca"] == {"0": 1, "61": 2, "62": 3, "63": 4}


def test_api_roleta_troca_e_viciada(cliente):
    r = cliente.get("/api/roleta", params={"fora": "trocar"}).json()
    assert r["uniforme"] is False
    assert r["distribuicao"][:5] == pytest.approx([2 / 64] * 4 + [1 / 64])


def test_api_roleta_rejeita_lados_invalidos(cliente):
    assert cliente.get("/api/roleta", params={"lados": 5}).status_code == 422


def test_aba_roleta_no_html(cliente):
    html = cliente.get("/").text
    assert 'data-painel="p-roleta"' in html
    assert 'id="p-roleta"' in html
    assert 'src="/roleta"' in html
    pagina = cliente.get("/roleta")
    assert pagina.status_code == 200
    for trecho in ('id="wheel"', "/api/roleta/validar", "/api/roleta", 'id="regirar"', 'id="tab"'):
        assert trecho in pagina.text


# ---------------------------------------------------------------------------
# Tabela BIN no banco
# ---------------------------------------------------------------------------
def test_bin_na_ordem_x1_a_x6():
    assert roleta.bin_de(1) == "010000"
    assert roleta.bin_de(2) == "000100"
    assert roleta.bin_de(23) == "011101"
    assert roleta.bin_de(60) == "101011"
    assert all(roleta.valor_de(roleta.bin_de(v)) == v for v in range(64))
    with pytest.raises(ValueError):
        roleta.valor_de("0102")


def test_tabela_bin_do_banco_igual_a_calculada(tmp_path):
    from megasena.db import BancoSorteios, ler_tabela_bin

    caminho = tmp_path / "s.db"
    with BancoSorteios(caminho) as banco:
        _, cartoes = banco.consultar(
            "SELECT cartao, group_concat(dezena) FROM "
            "(SELECT * FROM v_qmaternion_cartao ORDER BY cartao, dezena) GROUP BY cartao")
    tabela = ler_tabela_bin(caminho)
    assert tabela == roleta.tabela_bin()
    assert [l["valor"] for l in tabela if not l["valida"]] == [0, 61, 62, 63]
    assert {l["valor"]: l["troca_para"] for l in tabela if not l["valida"]} == roleta.TROCA
    from megasena.inferencia import qmaternion as qm

    por_peso = {32: 1, 1: 2, 16: 3, 2: 4, 8: 5, 4: 6}
    for nome, dezenas in cartoes:
        peso = roleta.PESOS[int(nome[1]) - 1]
        assert [int(d) for d in dezenas.split(",")] == list(qm.cartoes()[por_peso[peso]])


def test_tabela_bin_sem_banco(tmp_path):
    from megasena.db import ler_tabela_bin

    assert ler_tabela_bin(tmp_path / "nao-existe.db") is None


def test_api_roleta_traz_a_tabela_bin(cliente):
    r = cliente.get("/api/roleta").json()
    assert len(r["tabela"]) == 64
    assert r["fonte_tabela"] in {"banco", "calculada"}
    por_bin = {l["bin"]: l for l in r["tabela"]}
    assert por_bin["010000"]["valor"] == 1
    assert por_bin["000100"]["valor"] == 2
    assert por_bin["111111"]["troca_para"] == 4


# ---------------------------------------------------------------------------
# Regras da cartela sobre o jogo da roleta
# ---------------------------------------------------------------------------
def _petreas(jogo):
    from megasena.core.rules import RULESET_PETREAS, validar

    return validar(jogo, RULESET_PETREAS)


def test_interferem_aponta_a_sequencia():
    # 10 11 12 quebram a regra PA; 30, 45 e 58 não têm culpa
    assert roleta.interferem([10, 11, 12, 30, 45, 58], _petreas) == [10, 11, 12]


def test_interferem_vazio_quando_aprovado():
    jogo = [5, 12, 14, 23, 53, 55]
    assert _petreas(jogo).ok
    assert roleta.interferem(jogo, _petreas) == []


def test_interferem_todas_quando_uma_troca_nao_basta():
    # 1..6: tirar uma dezena ainda deixa 3+ seguidas
    assert roleta.interferem([1, 2, 3, 4, 5, 6], _petreas) == [1, 2, 3, 4, 5, 6]


def test_sortear_jogo_valido_termina_aprovado_e_so_troca_as_marcadas():
    import random

    for seed in range(30):
        r = roleta.sortear_jogo_valido(random.Random(seed), _petreas)
        assert r["ok"] and _petreas(r["jogo"]).ok
        for antes, depois in zip(r["rodadas"], r["rodadas"][1:]):
            mantidas = set(antes["jogo"]) - set(antes["interferem"])
            assert mantidas <= set(depois["jogo"])


def test_api_roleta_validar(cliente):
    r = cliente.post("/api/roleta/validar", json={"dezenas": [10, 11, 12, 30, 45, 58]}).json()
    assert r["ok"] is False and r["interferem"] == [10, 11, 12]
    r = cliente.post("/api/roleta/validar", json={"dezenas": [5, 12, 14, 23, 53, 55]}).json()
    assert r["ok"] is True and r["interferem"] == []
    assert cliente.post("/api/roleta/validar", json={"dezenas": [1, 1, 2, 3, 4, 5]}).status_code == 422


# ---------------------------------------------------------------------------
# A roleta sempre para: a página roda no node com um relógio de mentira
# ---------------------------------------------------------------------------
_RELOGIO_JS = r"""
const fs = require('fs'), vm = require('vm');
const html = fs.readFileSync(process.argv[2], 'utf8');
const quadros = process.argv[3] === 'com-quadros';
let agora = 0, id = 0, validacoes = [], regra = null;
const fila = new Map();
const agendar = (f, ms) => { fila.set(++id, { t: agora + ms, f }); return id; };
const els = {};
const novo = () => { const cls = new Set(), on = {}; return {
  textContent: '', innerHTML: '', hidden: false, value: '', style: {}, dataset: {}, attrs: {},
  classList: { add: c => cls.add(c), remove: c => cls.delete(c), toggle: (c, v) => v ? cls.add(c) : cls.delete(c) },
  setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(t, f) { on[t] = f; }, clicar() { on.click({ target: this }); },
  insertAdjacentHTML() {}, getBoundingClientRect() {}, querySelector: s => el(s), querySelectorAll: () => [] }; };
const el = i => (els[i] ??= novo());
const ctx = { console, Math, performance: { now: () => agora }, matchMedia: () => ({ matches: false }),
  document: { getElementById: el, querySelectorAll: () => [], body: { offsetHeight: 0, classList: { add() {} } } },
  localStorage: { getItem: () => null, setItem() {} }, ResizeObserver: class { observe() {} },
  setTimeout: agendar, clearTimeout: i => fila.delete(i), cancelAnimationFrame: i => fila.delete(i),
  requestAnimationFrame: f => quadros ? agendar(() => f(agora), 16) : ++id,
  fetch: async (u, o) => { if (u !== '/api/roleta/validar') throw new Error('sem servidor');
    const pedido = JSON.parse(o.body); regra = pedido.regra_opcional; validacoes.push(pedido.dezenas);
    return { ok: true, json: async () => ({ ok: true, interferem: [] }) }; } };
ctx.window = ctx; ctx.parent = {}; ctx.frameElement = { id: 'roleta-quadro', style: {} };
vm.runInNewContext(html.match(/<script>([\s\S]*)<\/script>/)[1], ctx);
// o app.js do site só termina de carregar depois da roleta
ctx.parent.paramsRegras = () => ({ regra_opcional: 'virada' });
ctx.parent.levarJogoParaJogar = () => {};
const passar = async ate => { while (fila.size) {
  const [k, x] = [...fila].reduce((a, b) => (b[1].t < a[1].t ? b : a));
  if (x.t > ate) break;
  fila.delete(k); agora = x.t; x.f(); await null; } agora = ate; };
(async () => {
  el('spin').clicar(); await passar(20000);
  const giro = { calc: el('calc').textContent, botao: el('spin').textContent };
  el('game').clicar();
  for (let t = 20000; t < 200000 && !validacoes.length; t += 100) {
    await passar(t);
    if (el('spin').textContent !== 'STOP') el('spin').clicar();   // toca em Girar durante a freada
  }
  await new Promise(setImmediate);   // deixa a resposta das regras chegar
  console.log(JSON.stringify({ giro, validacoes, regra, levar: !el('levar').hidden }));
})();
"""


@pytest.mark.parametrize("quadros", ["com-quadros", "sem-quadros"])
def test_roleta_para_e_so_valida_com_6_dezenas(tmp_path, quadros):
    import json
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    pagina = Path(roleta.__file__).parent / "web" / "static" / "roleta.html"
    (tmp_path / "r.js").write_text(_RELOGIO_JS, encoding="utf-8")
    p = subprocess.run([node, str(tmp_path / "r.js"), str(pagina), quadros],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    r = json.loads(p.stdout)
    assert r["giro"]["botao"] == "Girar a roleta"
    assert " = " in r["giro"]["calc"]              # parou e leu a soma
    assert len(r["validacoes"]) == 1               # as regras entram uma vez, no fim
    assert len(set(r["validacoes"][0])) == 6
    # mesmo aberta antes do app.js, usa as regras da aba Jogar e oferece levar o jogo
    assert r["regra"] == "virada"
    assert r["levar"] is True
