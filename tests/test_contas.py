"""Contas do app publicado (web/contas/): cada pessoa só vê os próprios jogos; o administrador vê todos."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).parents[1] / "src/megasena/web"

# Faz o papel do banco.js, que só roda na Cloudflare: o mesmo SQL, no SQLite do Node.
ARNES = """
import { DatabaseSync } from 'node:sqlite';
import { criarContas, TERMO } from './contas/nucleo.js';
import * as D from './pwa/dados-conta.js';
const SEGREDO = 'segredo-do-dono-com-32-caracteres';
let agora = 1_800_000_000_000;
const db = new DatabaseSync(':memory:');
const sql = (q, ...v) => { const s = db.prepare(q); return /^\\s*SELECT/i.test(q) ? s.all(...v).map((x) => ({ ...x })) : (s.run(...v), []); };
const { atender, limparTentativas } = criarContas({ sql, agora: () => agora, codigoAdmin: SEGREDO });
const chave = (s) => Buffer.from(s.padEnd(32, '.')).toString('hex').slice(0, 64);
function navegador(ip = '1.1.1.1') {
  let cookie = '';
  const pedir = async (metodo, rota, corpo, extra = {}) => {
    const r = await atender(new Request(`https://app/contas/${rota}`, {
      method: metodo, headers: { origin: 'https://app', 'content-type': 'application/json', 'cf-connecting-ip': ip, cookie, ...extra },
      body: corpo ? JSON.stringify(corpo) : undefined }));
    const c = r.headers.get('set-cookie');
    if (c) { pedir.set = c; cookie = c.split(';')[0]; }
    return { status: r.status, ...(await r.json()) };
  };
  return pedir;
}
const nova = async (usuario, ip) => {
  const p = navegador(ip);
  const r = await p('POST', 'criar', { usuario, chave: chave(usuario), termo: TERMO });
  if (r.status !== 201) throw new Error(JSON.stringify(r));
  p.id = r.conta.id;
  return p;
};
const jogo = (id, dezenas) => ({ id, dezenas, origem: 'app', criado: '2026-12-26T00:00:00.000Z' });
const anotado = (id, dezenas, observacao = null) => ({ id, ano: 2026, mes: 12, tipo: 'comum', concurso: null, dezenas,
  valor_pago: null, premio: null, observacao, cota: null });
const dados = (jogos, caderno = []) => D.limpar({ caderno, salvos: { colecoes: [{ id: 'favoritos', nome: 'Favoritos', jogos }] } });
const A = [1, 2, 13, 24, 35, 46], B = [5, 12, 28, 33, 41, 57], C = [7, 8, 19, 30, 51, 60];
const { codigoDoPasso } = await import('./contas/totp.js');
const virarAdmin = async (p) => {
  const r = await p('POST', 'ser-admin', { codigo: SEGREDO });
  const { segredo } = await p('POST', 'admin/autenticador', { codigo: SEGREDO });
  p.segredo = segredo;
  p.codigo = (d = 0) => codigoDoPasso(segredo, Math.floor(agora / 30000) + d);
  p.abriu = await p('POST', 'admin/abrir', { codigo: await p.codigo() });
  return r;
};
const s = {};
"""


@pytest.fixture(scope="module")
def js(tmp_path_factory):
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('node:sqlite')"], capture_output=True).returncode:
        pytest.skip("node com node:sqlite não instalado")
    pasta = tmp_path_factory.mktemp("contas")
    for sub in ("contas", "pwa"):
        (pasta / sub).mkdir()
        for arq in (WEB / sub).glob("*.js"):
            shutil.copy(arq, pasta / sub)
    (pasta / "package.json").write_text('{"type": "module"}', encoding="utf-8")

    def rodar(codigo: str):
        (pasta / "t.mjs").write_text(ARNES + codigo + "\nconsole.log(JSON.stringify(s));", encoding="utf-8")
        r = subprocess.run(["node", "--no-warnings", str(pasta / "t.mjs")], capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)

    return rodar


def test_um_usuario_nao_ve_nem_altera_os_jogos_de_outro(js):
    s = js("""
const ana = await nova('ana'), bia = await nova('bia');
s.gravou = await ana('PUT', 'dados', { rev: 0, dados: dados([jogo('a1', A)], [anotado('a2', B, 'da ana')]) });
s.bia = await bia('GET', `dados?id=${ana.id}`);
s.biaGrava = await bia('PUT', 'dados', { rev: 0, id: ana.id, conta: ana.id, dados: dados([jogo('b1', C)]) });
s.ana = await ana('GET', 'dados');
s.barrados = [];
for (const [m, r, c] of [['GET', 'admin/usuarios'], ['GET', 'admin/cruzado'], ['GET', `admin/dados?id=${ana.id}`], ['POST', 'admin/codigo', { id: ana.id }]]) {
  s.barrados.push((await bia(m, r, c)).status, (await navegador()(m, r, c)).status);
}
s.semSessao = (await navegador()('GET', 'dados')).status;
""")
    assert s["gravou"]["rev"] == 1
    assert "da ana" not in json.dumps(s["bia"]) and s["bia"]["dados"]["caderno"] == []
    assert s["biaGrava"]["status"] == 200
    assert s["ana"]["dados"]["salvos"]["colecoes"][0]["jogos"][0]["id"] == "a1"
    assert s["barrados"] == [403, 401] * 4
    assert s["semSessao"] == 401


def test_so_o_dono_do_codigo_vira_administrador_e_ve_todos_cruzados(js):
    s = js("""
const dono = await nova('dono'), ana = await nova('ana'), bia = await nova('bia');
await ana('PUT', 'dados', { rev: 0, dados: dados([jogo('a1', A), jogo('a2', B)], [anotado('a3', A)]) });
await bia('PUT', 'dados', { rev: 0, dados: dados([jogo('b1', A)]) });
s.errado = (await ana('POST', 'ser-admin', { codigo: 'chute' })).status;
s.livre = (await dono('GET', 'eu')).admin_livre;
s.certo = await virarAdmin(dono);
s.segundo = (await ana('POST', 'ser-admin', { codigo: SEGREDO })).status;
s.livreDepois = (await ana('GET', 'eu')).admin_livre;
s.usuarios = (await dono('GET', 'admin/usuarios')).usuarios;
s.cruzado = await dono('GET', 'admin/cruzado');
s.daAna = await dono('GET', `admin/dados?id=${ana.id}`);
try { sql("UPDATE conta SET admin = 1 WHERE usuario = 'ana'"); s.dois = true; } catch { s.dois = false; }
""")
    assert s["errado"] == 403 and s["segundo"] == 409
    assert s["livre"] is True and s["livreDepois"] is False
    assert s["certo"]["conta"]["admin"] is True and s["dois"] is False
    assert {u["usuario"]: (u["salvos"], u["caderno"]) for u in s["usuarios"]} == {"dono": (0, 0), "ana": (2, 1), "bia": (1, 0)}
    assert not {"senha", "sal", "codigo"} & set(s["usuarios"][0])
    x = s["cruzado"]
    assert (x["jogos"], x["diferentes"]) == (3, 2)   # o jogo salvo e anotado pela Ana conta uma vez
    assert x["repetidos"] == [{"dezenas": [1, 2, 13, 24, 35, 46], "usuarios": ["ana", "bia"]}]
    assert x["dezenas"][0] == 2 and x["dezenas"][4] == 1 and x["dezenas"][59] == 0
    assert len(s["daAna"]["dados"]["caderno"]) == 1


def test_senha_codigo_de_troca_e_limite_de_tentativas(js):
    s = js("""
const dono = await nova('dono'), ana = await nova('Ana.Silva');
await virarAdmin(dono);
s.cookie = ana.set;
s.repetido = (await navegador()('POST', 'criar', { usuario: 'ana.silva', chave: chave('x'), termo: TERMO })).status;
s.semTermo = (await navegador()('POST', 'criar', { usuario: 'caio', chave: chave('x') })).status;
s.senhaCrua = (await navegador()('POST', 'criar', { usuario: 'caio', chave: 'minha senha', termo: TERMO })).status;
s.entra = (await navegador()('POST', 'entrar', { usuario: 'ana.silva', chave: chave('Ana.Silva') })).status;
const { codigo } = await dono('POST', 'admin/codigo', { id: ana.id });
s.codigoErrado = (await navegador()('POST', 'nova-senha', { usuario: 'ana.silva', codigo: 'x', chave: chave('n') })).status;
s.segredoNaoServeParaOutros = (await navegador()('POST', 'nova-senha', { usuario: 'ana.silva', codigo: SEGREDO, chave: chave('n') })).status;
s.troca = (await navegador()('POST', 'nova-senha', { usuario: 'ana.silva', codigo, chave: chave('n') })).status;
s.sessaoAntiga = (await ana('GET', 'dados')).status;
s.deNovo = (await navegador()('POST', 'nova-senha', { usuario: 'ana.silva', codigo, chave: chave('n') })).status;
const { codigo: velho } = await dono('POST', 'admin/codigo', { id: ana.id });
agora += 25 * 3600e3;
s.vencido = (await navegador()('POST', 'nova-senha', { usuario: 'ana.silva', codigo: velho, chave: chave('n') })).status;
s.adminPeloSegredo = (await navegador()('POST', 'nova-senha', { usuario: 'dono', codigo: SEGREDO, chave: chave('n') })).status;
agora += 3600e3;
s.chutes = [];
const ladrao = navegador('6.6.6.6');
for (let i = 0; i < 12; i++) s.chutes.push((await ladrao('POST', 'entrar', { usuario: 'ana.silva', chave: chave('chute' + i) })).status);
s.certaBloqueada = (await ladrao('POST', 'entrar', { usuario: 'ana.silva', chave: chave('n') })).status;
s.outroIp = (await navegador('2.2.2.2')('POST', 'entrar', { usuario: 'ana.silva', chave: chave('n') })).status;
agora += 3600e3; s.tentativas = limparTentativas();
s.guardado = JSON.stringify(sql('SELECT * FROM conta')) + JSON.stringify(sql('SELECT * FROM sessao'));
s.chave = chave('n'); s.token = ana.set.split(/[=;]/)[1];
""")
    for parte in ("HttpOnly", "Secure", "SameSite=Strict", "Path=/contas"):
        assert parte in s["cookie"]
    assert (s["repetido"], s["semTermo"], s["senhaCrua"], s["entra"]) == (409, 400, 400, 200)
    assert (s["codigoErrado"], s["segredoNaoServeParaOutros"], s["troca"]) == (401, 401, 200)
    assert (s["sessaoAntiga"], s["deNovo"], s["vencido"], s["adminPeloSegredo"]) == (401, 401, 401, 200)
    assert s["chutes"] == [401] * 10 + [429] * 2 and s["certaBloqueada"] == 429 and s["outroIp"] == 200
    assert s["tentativas"] == 0   # o IP não fica guardado
    assert s["chave"] not in s["guardado"] and s["token"] not in s["guardado"]


def test_painel_pede_o_autenticador_e_fecha_sozinho(js):
    s = js("""
s.rfc = await codigoDoPasso('GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ', 1);   // RFC 6238, T = 59 s
const dono = await nova('dono'), ana = await nova('ana');
await dono('POST', 'ser-admin', { codigo: SEGREDO });
s.semCodigo = (await dono('GET', 'admin/usuarios')).status;
s.semLigar = (await dono('POST', 'admin/abrir', { codigo: '000000' })).status;
s.ligarSemSegredo = (await dono('POST', 'admin/autenticador', { codigo: 'x' })).status;
s.anaLiga = (await ana('POST', 'admin/autenticador', { codigo: SEGREDO })).status;
const { segredo } = await dono('POST', 'admin/autenticador', { codigo: SEGREDO });
s.vazou = JSON.stringify(sql('SELECT * FROM conta')).includes(segredo);
const cod = (d = 0) => codigoDoPasso(segredo, Math.floor(agora / 30000) + d);
s.velho = (await dono('POST', 'admin/abrir', { codigo: await cod(-5) })).status;
s.abre = (await dono('POST', 'admin/abrir', { codigo: await cod() })).status;
s.aberto = (await dono('GET', 'admin/usuarios')).status;
s.repetido = (await dono('POST', 'admin/abrir', { codigo: await cod() })).status;
const outro = navegador();
await outro('POST', 'entrar', { usuario: 'dono', chave: chave('dono') });
s.outroAparelho = (await outro('GET', 'admin/usuarios')).status;
agora += 31 * 60e3;
s.fechou = (await dono('GET', 'admin/usuarios')).status;
s.chutes = [];
for (let i = 0; i < 12; i++) s.chutes.push((await dono('POST', 'admin/abrir', { codigo: 'errado' })).status);
s.certoBloqueado = (await dono('POST', 'admin/abrir', { codigo: await cod() })).status;
""")
    assert s["rfc"] == "287082"
    assert (s["semCodigo"], s["semLigar"], s["ligarSemSegredo"], s["anaLiga"]) == (428, 424, 403, 403)
    assert s["vazou"] is False and s["velho"] == 401
    assert (s["abre"], s["aberto"], s["repetido"]) == (200, 200, 401)
    assert s["outroAparelho"] == 428 and s["fechou"] == 428
    assert s["chutes"] == [401] * 10 + [429] * 2 and s["certoBloqueado"] == 429


def test_outro_site_nao_age_pela_pessoa_e_excluir_apaga_tudo(js):
    s = js("""
const ana = await nova('ana');
s.outroSite = (await ana('PUT', 'dados', { rev: 0, dados: dados([]) }, { origin: 'https://mal' })).status;
s.formulario = (await ana('POST', 'sair', { a: 1 }, { 'content-type': 'text/plain' })).status;
await ana('PUT', 'dados', { rev: 0, dados: dados([jogo('a1', A)]) });
s.senhaErrada = (await ana('POST', 'excluir', { chave: chave('x') })).status;
s.excluir = (await ana('POST', 'excluir', { chave: chave('ana') })).status;
s.sobrou = [sql('SELECT * FROM conta').length, sql('SELECT * FROM sessao').length];
const bia = await nova('bia');
agora += 61 * 86400e3;
s.sessaoVencida = (await bia('GET', 'dados')).status;
""")
    assert (s["outroSite"], s["formulario"], s["senhaErrada"], s["excluir"]) == (403, 415, 401, 200)
    assert s["sobrou"] == [0, 0] and s["sessaoVencida"] == 401


def test_dois_aparelhos_nao_perdem_jogos(js):
    s = js("""
const ana = await nova('ana');
await ana('PUT', 'dados', { rev: 0, dados: dados([jogo('a1', A)]) });
s.atrasado = await ana('PUT', 'dados', { rev: 0, dados: dados([jogo('a2', B)]) });
const base = dados([jogo('a1', A), jogo('a2', B)], [anotado('c1', A)]);
// aqui: excluiu a1, salvou C e editou c1; lá: excluiu a2, criou coleção e excluiu c1
const aqui = dados([jogo('a2', B), jogo('n1', C)], [anotado('c1', A, 'editado')]);
const la = dados([jogo('a1', A)]);
la.salvos.colecoes.push({ id: 'virada', nome: 'Virada', jogos: [jogo('v1', [3, 14, 25, 36, 47, 58])] });
const f = D.fundir(base, aqui, la);
s.ids = f.salvos.colecoes.map((c) => [c.nome, c.jogos.map((j) => j.id)]);
s.obs = f.caderno.map((j) => j.observacao);
s.mesmoJogo = D.contar(D.fundir(D.vazio(), dados([jogo('x', A)]), dados([jogo('y', A)]))).salvos;
s.lixo = D.limpar({ caderno: [{ id: '<b>', dezenas: A }, { id: 'ok', ano: 2026, mes: 1, dezenas: [1, 2] }], salvos: { colecoes: [
  { id: 'favoritos', nome: 'F', jogos: [jogo('"x', A), jogo('b', [0, 1, 2, 3, 4, 5]), jogo('c', B)] }] } });
""")
    assert s["atrasado"]["status"] == 409 and s["atrasado"]["dados"]["salvos"]["colecoes"][0]["jogos"][0]["id"] == "a1"
    assert s["ids"] == [["Favoritos", ["n1"]], ["Virada", ["v1"]]]
    assert s["obs"] == ["editado"] and s["mesmoJogo"] == 1
    assert s["lixo"]["caderno"] == [] and [j["id"] for j in s["lixo"]["salvos"]["colecoes"][0]["jogos"]] == ["c"]


def test_totais_anonimos_so_com_gente_suficiente_e_uma_vez_por_dia(js):
    s = js("""
const { MIN_PESSOAS } = await import('./contas/nucleo.js');
const gente = [];
const entra = async (i) => {
  const p = await nova(`pessoa${i}`, `9.9.9.${i}`);
  await p('PUT', 'dados', { rev: 0, dados: dados([jogo('j', A)]) });
  gente.push(p);
};
for (let i = 1; i < MIN_PESSOAS; i++) await entra(i);
s.semConta = (await navegador()('GET', 'gosto')).status;
agora += 2 * 86400e3;
s.pouca = await gente[0]('GET', 'gosto');
await entra(MIN_PESSOAS);
s.mesmoDia = await gente[0]('GET', 'gosto');
agora += 86400e3 / 2;
s.contaNova = await gente[0]('GET', 'gosto');
agora += 2 * 86400e3;
s.cheio = await gente[0]('GET', 'gosto');
s.repete = await gente[1]('GET', 'gosto');
""")
    assert s["semConta"] == 401
    assert s["pouca"]["faixas"] is None and s["mesmoDia"]["faixas"] is None and s["contaNova"]["faixas"] is None
    assert set(s["cheio"]) == {"status", "faixas"} and sorted(s["cheio"]["faixas"]) == [0] * 20 + [1] * 20 + [2] * 20
    assert s["repete"]["faixas"] == s["cheio"]["faixas"]   # sem sortear o ruído de novo


def test_sugestao_segue_o_gosto_e_evita_as_populares(js):
    s = js("""
const G = await import('./pwa/gosto.js');
let x = 7; const acaso = () => (x = (x * 48271) % 2147483647) / 2147483647;
const d = dados([jogo('a', A), { ...jogo('b', B), origem: G.SUGESTAO }], [anotado('c', A), anotado('d', C), anotado('e', B)]);
s.meus = G.escolhidos(d);
const meus = Array.from({ length: 10 }, () => A);
const conta = (l) => l.flat().filter((n) => A.includes(n)).length / l.length;
s.gosto = conta(G.candidatos(meus, null, acaso));
s.semGosto = conta(G.candidatos([], null, acaso));
const faixas = Array.from({ length: 60 }, (_, i) => (i < 20 ? 2 : i < 40 ? 1 : 0));
const l = G.candidatos([], faixas, acaso);
const nota = (j) => j.reduce((t, n) => t + faixas[n - 1], 0);
s.notas = [nota(l[0]), nota(l.at(-1))];
s.validos = l.every((j) => j.length === 6 && new Set(j).size === 6 && j.every((n) => n >= 1 && n <= 60));
s.naoRepete = G.candidatos([A], null, acaso).every((j) => j.join() !== A.join());
""")
    assert s["meus"] == [[1, 2, 13, 24, 35, 46], [7, 8, 19, 30, 51, 60]]
    assert s["gosto"] > 2 * s["semGosto"]
    assert s["notas"][0] < s["notas"][1] and s["validos"] and s["naoRepete"]


def test_termo_do_aviso_e_o_mesmo_no_app_e_no_servidor():
    n = [re.search(r"const TERMO = (\d+)", (WEB / arq).read_text(encoding="utf-8")).group(1)
         for arq in ("contas/nucleo.js", "pwa/telas/conta.js")]
    assert n[0] == n[1]


def test_service_worker_nao_guarda_respostas_da_conta():
    sw = (WEB / "pwa/sw.js").read_text(encoding="utf-8")
    assert sw.index("rel.startsWith('contas/')") < sw.index("if (DEV) { ev.respondWith")
