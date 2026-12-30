"""Servidor MCP (web/mcp/): o assistente de IA recebe o mesmo que o app calcula em Python."""

from __future__ import annotations

import json
import random
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from megasena import config
from megasena import pwa_construir as pc
from megasena.core.perfil_comum import avaliar
from megasena.core.rules import RULESET_PETREAS, validar
from megasena.db import buscar_ja_sorteados

RAIZ = Path(__file__).parents[1]
WEB = RAIZ / "src/megasena/web"

pytestmark = [
    pytest.mark.skipif(not shutil.which("node"), reason="node não instalado"),
    pytest.mark.skipif(not Path(config.ARQUIVO_DB).exists(), reason="sem data/megasena.db"),
]

# Faz o papel do worker.js, que só roda na Cloudflare (importa o .wasm e lê env.ASSETS).
ARNES = """
import { readFileSync } from 'node:fs';
import { criarKernelCpp } from './pwa/kernel-wasi.js';
import * as link from './pwa/link-cartela.js';
import { FERRAMENTAS, INSTRUCOES } from './mcp/ferramentas.js';
import { atender } from './mcp/protocolo.js';
const { base, wasm, entrada } = JSON.parse(readFileSync(0, 'utf8'));
base.sorteios = base.sorteios.map(([numero, data, d]) => ({ numero, data, dezenas: d.match(/../g).map(Number) }));
const contexto = { base, app: 'https://app/', kernel: criarKernelCpp(new WebAssembly.Module(readFileSync(wasm))) };
const servidor = { info: { name: 'mega-sena', version: '1' }, instrucoes: INSTRUCOES, ferramentas: FERRAMENTAS };
const pedir = async (corpo, headers = {}, method = 'POST') => {
  const body = method === 'POST' ? (typeof corpo === 'string' ? corpo : JSON.stringify(corpo)) : undefined;
  const r = await atender(new Request('https://app/mcp', { method, headers, body }), servidor, contexto);
  const texto = await r.text();
  return { status: r.status, corpo: texto.startsWith('{') ? JSON.parse(texto) : texto };
};
const chamar = async (name, args) =>
  (await pedir({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name, arguments: args } })).corpo.result;
"""


@pytest.fixture(scope="module")
def js(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("mcp")
    for sub in ("mcp", "pwa"):
        (pasta / sub).mkdir()
        for arq in (WEB / sub).glob("*.js"):
            shutil.copy(arq, pasta / sub)
    (pasta / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    base = pc.dados_do_mcp(Path(config.ARQUIVO_DB))

    def rodar(codigo: str, entrada=None):
        (pasta / "t.js").write_text(ARNES + codigo, encoding="utf-8")
        r = subprocess.run(["node", str(pasta / "t.js")], capture_output=True, text=True, encoding="utf-8",
                           input=json.dumps({"base": base, "wasm": str(RAIZ / "native/wasm/megasena_kernel.wasm"),
                                             "entrada": entrada}))
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)

    rodar.base = base
    return rodar


CHAMAR_CADA = "const s = []; for (const [n, a] of entrada) s.push(await chamar(n, a)); console.log(JSON.stringify(s));"


def test_regras_e_ja_sorteado_iguais_aos_do_python(js):
    rng = random.Random(7)
    jogos = [sorted(rng.sample(range(1, 61), 6)) for _ in range(250)]
    jogos += [[1, 2, 3, 20, 35, 50], [2, 4, 6, 8, 10, 60], [4, 5, 30, 33, 41, 52]]   # PA, linha e a sena do 1
    saida = js(CHAMAR_CADA, [["montar_cartela", {"dezenas": j}] for j in jogos])
    reprovados = 0
    for jogo, r in zip(jogos, saida):
        d = r["structuredContent"]
        v = validar(jogo, RULESET_PETREAS)
        assert d["regras"]["passa"] == v.ok, jogo
        if not v.ok:
            reprovados += 1
            assert d["regras"]["motivo"] == js.base["motivos"][str(int(v.codigo))]
        py = buscar_ja_sorteados(config.ARQUIVO_DB, jogo)
        esperado = [c["numero"] for c in py["completos"] + py["parciais"]][:5]
        assert [c["concurso"] for c in d["ja_sairam"]] == esperado
    assert reprovados >= 2
    assert "já foi a sena do concurso 1," in saida[-1]["content"][0]["text"]


def test_link_da_cartela_vai_e_volta(js):
    r = js("""
      const l = link.paraLink([57, 5, 12]);
      console.log(JSON.stringify([l, link.doLink(l.split('?')[1]), ...entrada.map(link.doLink)]));""",
           ["d=05-05", "d=61", "d=00", "d=5", "d=", "x=1", "d=05-<b>", "d=" + "-".join(f"{n:02d}" for n in range(1, 22))])
    assert r[0] == "#/jogar?d=05-12-57" and r[1] == [5, 12, 57]
    assert r[2:] == [None] * 8


def test_custo_e_jogo_incompleto(js):
    oito, dois = js(CHAMAR_CADA, [["montar_cartela", {"dezenas": list(range(1, 60, 8))}],
                                  ["montar_cartela", {"dezenas": [5, 12]}]])
    assert oito["structuredContent"]["apostas_simples"] == 28
    assert oito["structuredContent"]["custo"] == 28 * js.base["preco"]
    assert dois["structuredContent"]["faltam"] == 4 and "custo" not in dois["structuredContent"]


def test_gerar_jogos_respeita_o_pedido_e_as_regras(js):
    r = js(CHAMAR_CADA, [["gerar_jogos", {"quantidade": 8, "incluir": [7], "excluir": [13, 26], "impares": 3}]] * 5)
    for resposta in r:
        jogos = [j["dezenas"] for j in resposta["structuredContent"]["jogos"]]
        assert jogos and len({tuple(j) for j in jogos}) == len(jogos)
        for j in jogos:
            assert 7 in j and not {13, 26} & set(j) and sum(n % 2 for n in j) == 3
            assert validar(j, RULESET_PETREAS).ok
            assert not buscar_ja_sorteados(config.ARQUIVO_DB, j, minimo=5)["contagem"]["quina"]


def test_gerar_nao_favorece_dezenas(js):
    """Qui-quadrado das 60 dezenas em 3.000 jogos. Ao acaso puro daria perto de 59; as regras do
    app pesam um pouco, então o limite tem folga e só pega um sorteio torto."""
    vezes = js("""
      const v = Array(61).fill(0);
      for (let i = 0; i < 300; i++)
        for (const j of (await chamar('gerar_jogos', { quantidade: 10 })).structuredContent.jogos) j.dezenas.forEach((n) => { v[n]++; });
      console.log(JSON.stringify(v.slice(1)));""")
    esperado = sum(vezes) / 60
    assert sum((v - esperado) ** 2 / esperado for v in vezes) < 150


def test_regra_bonus_poe_exatamente_uma_inedita_e_so_quando_pedida(js):
    ineditas = js.base["ineditas"]
    livre, pedida, *desligada = js(CHAMAR_CADA, [
        ["gerar_jogos", {"quantidade": 10, "regra_bonus": True}],
        ["gerar_jogos", {"quantidade": 5, "regra_bonus": True, "incluir": ineditas[:1]}],
        *[["gerar_jogos", {"quantidade": 10}]] * 5])

    def quantas(r):
        jogos = r["structuredContent"]["jogos"]
        assert jogos and all(j["ineditas_virada"] == [n for n in j["dezenas"] if n in ineditas] for j in jogos)
        return {len(j["ineditas_virada"]) for j in jogos}

    assert quantas(livre) == {1} and quantas(pedida) == {1}
    assert len(set().union(*map(quantas, desligada))) > 1

    erros = js(CHAMAR_CADA, [["gerar_jogos", {"regra_bonus": True, "incluir": ineditas[:2]}],
                             ["gerar_jogos", {"regra_bonus": True, "excluir": ineditas}]])
    assert all(r["isError"] for r in erros)
    assert "só uma" in erros[0]["content"][0]["text"] and "excluídas" in erros[1]["content"][0]["text"]


def test_perfil_comum_igual_ao_do_python(js):
    rng = random.Random(11)
    jogos = [sorted(rng.sample(range(1, 61), 6)) for _ in range(200)] + [[2, 3, 7, 26, 41, 54], [7, 8, 26, 35, 44, 52]]
    virada = frozenset(js.base["ineditas"])
    vistos = set()
    for jogo, r in zip(jogos, js(CHAMAR_CADA, [["montar_cartela", {"dezenas": j}] for j in jogos])):
        py = avaliar(jogo, virada)
        assert r["structuredContent"]["perfil_comum"] == py["dentro"], jogo
        assert ("perfil comum" in r["content"][0]["text"]) != py["dentro"]
        vistos |= {i["id"] for i in py["itens"] if not i["dentro"]}
    assert vistos == {"faixas", "primos", "ineditas"}


def test_gerar_fica_no_perfil_mas_obedece_a_pessoa(js):
    virada = frozenset(js.base["ineditas"])
    dentro = lambda r: [avaliar(j["dezenas"], virada)["dentro"] for j in r["structuredContent"]["jogos"]]  # noqa: E731
    *padrao, a, b, sem = js(CHAMAR_CADA, [
        *[["gerar_jogos", {"quantidade": 10}]] * 10,
        *[["gerar_jogos", {"quantidade": 10, "regra_bonus": True, "perfil_comum": True}]] * 2,
        ["gerar_jogos", {"perfil_comum": False}]])
    assert all(all(dentro(r)) for r in [*padrao, a, b])
    assert padrao[0]["structuredContent"]["perfil_comum"] and "no perfil comum" in padrao[0]["content"][0]["text"]
    assert not sem["structuredContent"]["perfil_comum"] and "perfil comum" not in sem["content"][0]["text"]
    # Várias vezes: a busca dentro do perfil gastava os sorteios, e cerca de 1 em 8 pedidos voltava "Não achei".
    for quatro in js(CHAMAR_CADA, [["gerar_jogos", {"primos": 4}]] * 50):
        assert dentro(quatro) == [False] and "Fora do perfil comum" in quatro["content"][0]["text"]

    recusa = js(CHAMAR_CADA, [["gerar_jogos", {"primos": 4, "perfil_comum": True}]])[0]
    assert recusa["isError"] and "Não achei" in recusa["content"][0]["text"]


@pytest.mark.parametrize("nome, args, trecho", [
    ("montar_cartela", {}, "lista de dezenas"),
    ("montar_cartela", {"dezenas": [5, 61]}, "61"),
    ("montar_cartela", {"dezenas": [5, 5]}, "repetida"),
    ("montar_cartela", {"dezenas": ["5"]}, "1 a 60"),
    ("gerar_jogos", {"incluir": [7], "excluir": [7]}, "ao mesmo tempo"),
    ("gerar_jogos", {"incluir": [1, 2, 3]}, "Não achei"),
    ("gerar_jogos", {"quantidade": 11}, "1 a 10"),
    ("gerar_jogos", {"regra_bonus": "sim"}, "true ou false"),
    ("gerar_jogos", {"perfil_comum": 1}, "true ou false"),
    ("consultar_resultado", {"concurso": 99999}, "não está na base"),
    ("conferir_jogo", {"dezenas": [1, 2, 3]}, "6 a 20"),
    ("estatisticas_dezenas", {"ano": 2099}, "2099"),
])
def test_erro_de_uso_vira_texto_que_a_ia_consegue_corrigir(js, nome, args, trecho):
    r = js(CHAMAR_CADA, [[nome, args]])[0]
    assert r["isError"] is True and trecho in r["content"][0]["text"]


def test_resultado_e_conferencia(js):
    ultimo = js.base["ultimo"]
    res, conf, zero = js(CHAMAR_CADA, [
        ["consultar_resultado", {}],
        ["conferir_jogo", {"dezenas": ultimo["dezenas"]}],
        ["conferir_jogo", {"dezenas": [n for n in range(1, 61) if n not in ultimo["dezenas"]][:6]}]])
    assert res["structuredContent"]["concurso"] == ultimo["numero"]
    assert conf["structuredContent"]["faixa"] == "sena"
    assert zero["structuredContent"]["faixa"] is None and "Sem prêmio" in zero["content"][0]["text"]


def test_ferramentas_so_leem_e_seguem_os_limites_dos_diretorios(js):
    r = js("""console.log(JSON.stringify((await pedir({ jsonrpc: '2.0', id: 1, method: 'tools/list' })).corpo.result.tools));""")
    assert len(r) == 5
    for f in r:
        assert f["title"] and f["description"] and re.fullmatch(r"[a-z_]{1,64}", f["name"])
        assert f["annotations"]["readOnlyHint"] is True and f["annotations"]["destructiveHint"] is False
        assert f["inputSchema"]["type"] == "object"


def test_protocolo_com_initialize(js):
    r = js("""
      const i = (v) => pedir({ jsonrpc: '2.0', id: 0, method: 'initialize', params: { protocolVersion: v } });
      console.log(JSON.stringify([await i('2025-06-18'), await i('1999-01-01'),
        await pedir({ jsonrpc: '2.0', method: 'notifications/initialized' }),
        await pedir({ jsonrpc: '2.0', id: 2, method: 'nada' }),
        await pedir('{'), await pedir([]), await pedir('"' + 'x'.repeat(70000) + '"'), await pedir('', {}, 'GET')]));""")
    assert r[0]["corpo"]["id"] == 0 and r[0]["corpo"]["result"]["protocolVersion"] == "2025-06-18"
    assert r[1]["corpo"]["result"]["protocolVersion"] == "2025-11-25"
    assert r[2] == {"status": 202, "corpo": ""}
    assert r[3]["corpo"]["error"]["code"] == -32601
    assert [x["status"] for x in r[4:]] == [400, 400, 413, 405]


def test_protocolo_2026_sem_initialize(js):
    r = js("""
      const V = '2026-07-28';
      const p = (method, params = {}, h = {}, versao = V) => pedir(
        { jsonrpc: '2.0', id: 1, method, params: { ...params, _meta: { 'io.modelcontextprotocol/protocolVersion': versao } } },
        { 'MCP-Protocol-Version': versao, 'Mcp-Method': method, ...h });
      const args = { name: 'consultar_resultado', arguments: {} };
      console.log(JSON.stringify([await p('server/discover'), await p('tools/list'),
        await p('tools/call', args, { 'Mcp-Name': 'consultar_resultado' }),
        await p('tools/call', args, { 'Mcp-Name': '=?base64?' + btoa('consultar_resultado') + '?=' }),
        await p('tools/call', args, { 'Mcp-Name': 'outra' }), await p('tools/call', args),
        await p('nada'), await p('tools/list', {}, {}, '2099-01-01')]));""")
    descoberta, lista, chamada, base64 = (x["corpo"]["result"] for x in r[:4])
    assert "2026-07-28" in descoberta["supportedVersions"] and descoberta["capabilities"] == {"tools": {}}
    assert lista["cacheScope"] == "public" and lista["ttlMs"] > 0
    assert chamada["resultType"] == "complete" and base64["structuredContent"] == chamada["structuredContent"]
    assert [(x["status"], x["corpo"]["error"]["code"]) for x in r[4:]] == [
        (400, -32020), (400, -32020), (404, -32601), (400, -32022)]


def test_publicacao_so_passa_mcp_e_contas_pelo_servidor():
    """O app continua sendo arquivo estático: não gasta a cota de execuções da Cloudflare."""
    texto = re.sub(r"^\s*//.*$", "", (RAIZ / "wrangler.jsonc").read_text(encoding="utf-8"), flags=re.M)
    cfg = json.loads(texto)
    assert (RAIZ / cfg["main"]).exists()
    assert cfg["assets"]["run_worker_first"] == ["/mcp", "/contas/*"] and cfg["assets"]["binding"] == "ASSETS"


def test_celular_nao_baixa_o_servidor_mcp():
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(pc.zip_do_pacote())) as z:
        assert not any(n.startswith(("megasena/web/mcp/", "megasena/web/contas/")) for n in z.namelist())
