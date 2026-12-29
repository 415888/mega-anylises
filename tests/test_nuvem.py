"""Banco de jogos do app publicado (web/contas/): sem login; só o administrador lê os jogos."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).parents[1] / "src/megasena/web"

# Faz o papel do banco.js, que só roda na Cloudflare: o mesmo SQL, no SQLite do Node.
ARNES = """
import { DatabaseSync } from 'node:sqlite';
import { criarContas } from './contas/nucleo.js';
import * as D from './pwa/dados-envio.js';
const SEGREDO = 'segredo-do-dono-com-32-caracteres';
let agora = 1_800_000_000_000;
const db = new DatabaseSync(':memory:');
const sql = (q, ...v) => { const s = db.prepare(q); return /^\\s*SELECT/i.test(q) ? s.all(...v).map((x) => ({ ...x })) : (s.run(...v), []); };
const { atender, limparTentativas } = criarContas({ sql, agora: () => agora, codigoAdmin: SEGREDO });
const TOKEN = (n) => String(n).padStart(64, '0');
function navegador(ip = '1.1.1.1', aparelho = '') {
  let cookie = '';
  const pedir = async (metodo, rota, corpo, extra = {}) => {
    const r = await atender(new Request(`https://app/contas/${rota}`, {
      method: metodo, headers: { origin: 'https://app', 'content-type': 'application/json', 'cf-connecting-ip': ip, cookie, 'x-aparelho': aparelho, ...extra },
      body: metodo === 'GET' ? undefined : JSON.stringify(corpo || {}) }));
    const c = r.headers.get('set-cookie');
    if (c) { pedir.set = c; cookie = c.split(';')[0]; }
    return { status: r.status, ...(await r.json()) };
  };
  return pedir;
}
const aparelho = (n, ip) => navegador(ip, TOKEN(n));
const { codigoDoPasso } = await import('./contas/totp.js');
let segredo;
const cod = (d = 0) => codigoDoPasso(segredo, Math.floor(agora / 30000) + d);
const abrirPainel = async (p) => {
  segredo = (await p('POST', 'admin/autenticador', { codigo: SEGREDO })).segredo;
  return p('POST', 'admin/abrir', { codigo: SEGREDO, seis: await cod() });
};
const aceitaTodos = () => sql('INSERT INTO aceite (numero, aceito) SELECT numero, 1 FROM aparelho WHERE numero NOT IN (SELECT numero FROM aceite)');
const jogo = (id, dezenas) => ({ id, dezenas, origem: 'app', criado: '2026-12-26T00:00:00.000Z' });
const anotado = (id, dezenas, observacao = null) => ({ id, ano: 2026, mes: 12, tipo: 'comum', concurso: null, dezenas,
  valor_pago: null, premio: null, observacao, cota: null });
const dados = (jogos, caderno = []) => D.limpar({ caderno, salvos: { colecoes: [{ id: 'favoritos', nome: 'Favoritos', jogos }] } });
const A = [1, 2, 13, 24, 35, 46], B = [5, 12, 28, 33, 41, 57], C = [7, 8, 19, 30, 51, 60];
const s = {};
"""


@pytest.fixture(scope="module")
def js(tmp_path_factory):
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('node:sqlite')"], capture_output=True).returncode:
        pytest.skip("node com node:sqlite não instalado")
    pasta = tmp_path_factory.mktemp("nuvem")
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


PAINEL = "[['GET', 'admin/usuarios'], ['GET', 'admin/cruzado'], ['GET', 'admin/dados?numero=1']]"


def test_ninguem_le_jogos_sem_o_painel_e_um_aparelho_so_mexe_no_proprio(js):
    s = js("""
const a = aparelho(1), b = aparelho(2);
s.gravou = (await a('PUT', 'jogos', { dados: dados([jogo('a1', A)]) })).status;
await b('PUT', 'jogos', { numero: 1, chave: TOKEN(1), dados: dados([jogo('b1', B)]) });
s.leitura = [];
for (const [m, r] of PAINEL) s.leitura.push((await a(m, r)).status, (await navegador()(m, r)).status);
s.lerDireto = (await a('GET', 'jogos')).status;
s.semCodigo = (await navegador()('PUT', 'jogos', { dados: dados([]) })).status;
s.antes = sql('SELECT dados FROM aparelho ORDER BY numero').map((x) => JSON.parse(x.dados).salvos.colecoes[0].jogos[0].id);
await b('DELETE', 'jogos');
s.depois = sql('SELECT numero FROM aparelho').map((x) => x.numero);
s.banco = JSON.stringify(sql('SELECT * FROM aparelho'));
s.token = TOKEN(1);
""".replace("PAINEL", PAINEL))
    assert s["gravou"] == 200 and s["leitura"] == [401] * 6
    assert (s["lerDireto"], s["semCodigo"]) == (404, 400)
    assert s["antes"] == ["a1", "b1"] and s["depois"] == [1]
    assert s["token"] not in s["banco"]


def test_painel_mostra_todos_cruzados_e_a_anotacao_nao_sai_do_aparelho(js):
    s = js("""
const a = aparelho(1), b = aparelho(2);
await a('PUT', 'jogos', { dados: dados([jogo('a0', C)]) });
await a('PUT', 'jogos', { dados: { ...dados([jogo('a1', A), jogo('a2', B)]), caderno: [anotado('a3', A, 'Nome da Tia')] } });
await b('PUT', 'jogos', { dados: dados([jogo('b1', A)]) });
aceitaTodos();
const dono = navegador();
s.abriu = (await abrirPainel(dono)).status;
s.usuarios = (await dono('GET', 'admin/usuarios')).usuarios;
s.cruzado = await dono('GET', 'admin/cruzado');
s.um = await dono('GET', 'admin/dados?numero=1');
s.banco = JSON.stringify(sql('SELECT * FROM aparelho'));
s.noAparelho = JSON.stringify(D.limpar({ caderno: [anotado('a3', A, 'Nome da Tia')] }));
""")
    assert s["abriu"] == 200
    assert {u["numero"]: (u["salvos"], u["caderno"]) for u in s["usuarios"]} == {1: (2, 1), 2: (1, 0)}
    assert set(s["usuarios"][0]) == {"numero", "criado", "visto", "salvos", "caderno", "apelido", "nome", "codigo", "estado"}
    x = s["cruzado"]
    assert (x["jogos"], x["diferentes"]) == (3, 2)   # o jogo salvo e anotado no mesmo aparelho conta uma vez
    assert x["repetidos"] == [{"dezenas": [1, 2, 13, 24, 35, 46], "aparelhos": [1, 2]}]
    assert x["dezenas"][0] == 2 and x["dezenas"][4] == 1 and x["dezenas"][59] == 0
    assert len(s["um"]["dados"]["caderno"]) == 1
    assert "Tia" not in s["banco"] and "Tia" not in s["noAparelho"]


def test_so_entra_no_painel_o_aparelho_que_o_administrador_aceita(js):
    s = js("""
const a = aparelho(1), b = aparelho(2);
const envia = (p, d) => p('PUT', 'jogos', { dados: dados([jogo('x', d)]) });
await envia(a, A); await envia(b, B);
const dono = navegador();
s.semPainel = (await a('POST', 'admin/aceite', { numero: 1, aceito: true })).status;
await abrirPainel(dono);
const decide = (numero, aceito) => dono('POST', 'admin/aceite', { numero, aceito });
const ve = async () => [(await dono('GET', 'admin/cruzado')).jogos, (await dono('GET', 'admin/competicao?concurso=3100')).ranking.map((x) => x.numero),
  (await dono('GET', 'admin/dados?numero=1')).status, (await dono('GET', 'admin/dados?numero=2')).status];
const estados = async () => Object.fromEntries((await dono('GET', 'admin/usuarios')).usuarios.map((u) => [u.numero, u.estado]));
s.antes = [await ve(), await estados()];
const lista = (await dono('GET', 'admin/usuarios')).usuarios;
s.codigo = lista.find((u) => u.numero === 1).codigo;
const h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(TOKEN(1)));
s.noApp = D.codigoCurto(Buffer.from(h).toString('hex'));
s.ruins = [(await decide(9, true)).status, (await decide(1, 'sim')).status];
const chegou = sql('SELECT jogos FROM chegada WHERE numero = 1')[0].jogos;
agora += 60e3; await decide(1, true); await envia(a, A);
s.hora = chegou === sql('SELECT jogos FROM chegada WHERE numero = 1')[0].jogos;
await decide(2, false); await envia(b, B);
s.depois = [await ve(), await estados()];
s.guardado = sql('SELECT dados FROM aparelho WHERE numero = 2')[0].dados.includes('"x"');
s.avisa = [(await b('GET', 'estado')).reenviar];
await decide(2, true); s.avisa.push((await b('GET', 'estado')).reenviar);
await envia(b, B); s.avisa.push((await b('GET', 'estado')).reenviar);
s.voltou = await ve();
await a('DELETE', 'jogos'); await envia(a, A);
s.novo = await estados();
""")
    assert s["semPainel"] == 401 and s["ruins"] == [404, 400]
    assert s["antes"] == [[0, [], 403, 403], {"1": "pendente", "2": "pendente"}]
    assert s["codigo"] == s["noApp"] and len(s["codigo"]) == 7
    assert s["hora"]   # esperar pela aceitação não tira o jogo do prazo da competição
    assert s["depois"] == [[1, [1], 200, 403], {"1": "aceito", "2": "recusado"}] and s["guardado"] is False
    assert s["avisa"] == [False, True, False] and s["voltou"] == [2, [1, 2], 200, 200]
    assert s["novo"] == {"2": "aceito", "3": "pendente"}   # quem apagou e voltou a enviar espera de novo


def test_nome_digitado_aparece_no_painel_e_some_ao_recusar_ou_apagar(js):
    s = js("""
const a = aparelho(1), b = aparelho(2), dono = navegador();
const envia = (p, nome) => p('PUT', 'jogos', { dados: dados([jogo('x', A)]), nome });
await envia(a, '  Ana\\n\\u202e  <b>Souza ' + 'x'.repeat(60)); await envia(b, 'Beto');
await abrirPainel(dono);
const nomes = async () => Object.fromEntries((await dono('GET', 'admin/usuarios')).usuarios.map((u) => [u.numero, u.nome]));
s.pendentes = await nomes();
await dono('POST', 'admin/aceite', { numero: 1, aceito: true });
await envia(a, undefined); s.versaoVelha = (await dono('GET', 'admin/dados?numero=1')).nome;
s.competicao = (await dono('GET', 'admin/competicao?concurso=3100')).ranking[0].nome;
await envia(a, ''); s.apagou = (await nomes())[1];
await dono('POST', 'admin/aceite', { numero: 2, aceito: false });
await envia(b, 'Beto'); s.recusado = sql('SELECT * FROM nome').length;
await envia(a, 'Ana'); await a('DELETE', 'jogos'); s.sobrou = sql('SELECT * FROM nome').length;
""")
    ana = s["pendentes"]["1"]
    assert ana.startswith("Ana <b>Souza xx") and len(ana) == 40 and s["pendentes"]["2"] == "Beto"
    assert s["versaoVelha"] == ana and s["competicao"] == ana
    assert (s["apagou"], s["recusado"], s["sobrou"]) == (None, 0, 0)


def test_painel_pede_os_dois_codigos_e_fecha_sozinho(js):
    s = js("""
s.rfc = await codigoDoPasso('GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ', 1);   // RFC 6238, T = 59 s
const dono = navegador('3.3.3.3'), abre = (p, codigo, seis) => p('POST', 'admin/abrir', { codigo, seis });
s.semLigar = (await abre(dono, SEGREDO, '000000')).status;
s.ligarSemSegredo = (await dono('POST', 'admin/autenticador', { codigo: 'x' })).status;
segredo = (await dono('POST', 'admin/autenticador', { codigo: SEGREDO })).segredo;
s.vazou = JSON.stringify(sql('SELECT * FROM dono')).includes(segredo);
s.soAutenticador = (await abre(dono, 'x', await cod())).status;
s.soSegredo = (await abre(dono, SEGREDO, '')).status;
s.velho = (await abre(dono, SEGREDO, await cod(-5))).status;
s.abre = (await abre(dono, SEGREDO, await cod())).status;
s.cookie = dono.set;
s.aberto = (await dono('GET', 'admin/usuarios')).status;
s.repetido = (await abre(navegador(), SEGREDO, await cod())).status;
s.outroNavegador = (await navegador()('GET', 'admin/usuarios')).status;
s.outroSite = (await dono('POST', 'admin/fechar', {}, { origin: 'https://mal' })).status;
s.formulario = (await dono('POST', 'admin/fechar', {}, { 'content-type': 'text/plain' })).status;
agora += 31 * 60e3;
s.fechou = (await dono('GET', 'admin/usuarios')).status;
await abre(dono, SEGREDO, await cod());
await dono('POST', 'admin/fechar');
s.fechado = [(await dono('GET', 'admin/usuarios')).status, sql('SELECT * FROM painel').length];
agora += 3600e3;
const ladrao = navegador('6.6.6.6');
s.chutes = [];
for (let i = 0; i < 12; i++) s.chutes.push((await abre(ladrao, 'chute' + i, '123456')).status);
s.donoEntra = (await abre(dono, SEGREDO, await cod())).status;
agora += 3600e3; s.tentativas = limparTentativas();
""")
    assert s["rfc"] == "287082"
    assert (s["semLigar"], s["ligarSemSegredo"]) == (424, 403) and s["vazou"] is False
    assert (s["soAutenticador"], s["soSegredo"], s["velho"]) == (403, 403, 403)
    assert (s["abre"], s["aberto"], s["repetido"], s["outroNavegador"]) == (200, 200, 403, 401)
    for parte in ("HttpOnly", "Secure", "SameSite=Strict", "Path=/contas"):
        assert parte in s["cookie"]
    assert (s["outroSite"], s["formulario"]) == (403, 415)
    assert s["fechou"] == 401 and s["fechado"] == [401, 0]
    assert s["chutes"] == [403] * 10 + [429] * 2 and s["donoEntra"] == 200   # quem chuta não tranca o dono
    assert s["tentativas"] == 0   # o IP não fica guardado


def test_dados_estranhos_ficam_de_fora(js):
    s = js("""
s.lixo = D.limpar({ caderno: [{ id: '<b>', dezenas: A }, { id: 'ok', ano: 2026, mes: 1, dezenas: [1, 2] }], salvos: { colecoes: [
  { id: 'favoritos', nome: 'F', jogos: [jogo('"x', A), jogo('b', [0, 1, 2, 3, 4, 5]), jogo('c', B)] }] } });
s.nada = (await aparelho(1)('PUT', 'jogos', {})).status;
""")
    assert s["lixo"]["caderno"] == [] and [j["id"] for j in s["lixo"]["salvos"]["colecoes"][0]["jogos"]] == ["c"]
    assert s["nada"] == 200


def test_totais_anonimos_so_com_gente_suficiente_e_uma_vez_por_dia(js):
    s = js("""
const { MIN_PESSOAS } = await import('./contas/nucleo.js');
const gente = [];
const entra = async (i) => { const p = aparelho(i, `9.9.9.${i}`); await p('PUT', 'jogos', { dados: dados([jogo('j', A)]) }); aceitaTodos(); gente.push(p); };
for (let i = 1; i < MIN_PESSOAS; i++) await entra(i);
s.naoEnvia = (await aparelho(99)('GET', 'gosto')).status;
agora += 2 * 86400e3;
s.pouca = await gente[0]('GET', 'gosto');
await entra(MIN_PESSOAS);
s.mesmoDia = await gente[0]('GET', 'gosto');
agora += 86400e3 / 2;
s.novo = await gente[0]('GET', 'gosto');
agora += 2 * 86400e3;
s.cheio = await gente[0]('GET', 'gosto');
s.repete = await gente[1]('GET', 'gosto');
""")
    assert s["naoEnvia"] == 403
    assert s["pouca"]["faixas"] is None and s["mesmoDia"]["faixas"] is None and s["novo"]["faixas"] is None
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


def test_competicao_so_conta_o_que_chegou_antes_do_prazo(js):
    s = js("""
const noCaderno = (id, dezenas, concurso) => ({ ...anotado(id, dezenas), concurso });
const a = aparelho(1), b = aparelho(2), c = aparelho(3);
const S = [1, 2, 13, 24, 50, 60], q = (x = '') => `admin/competicao?concurso=3100&dezenas=${S.join('-')}&limite=${prazo}${x}`;
// a: 4 acertos nos Salvos (e o mesmo jogo no Caderno), 1 jogo de outro concurso com 6 acertos.
await a('PUT', 'jogos', { dados: dados([jogo('a1', A)], [noCaderno('a2', A, 3100), noCaderno('a3', S, 3099)]) });
await b('PUT', 'jogos', { dados: dados([], [noCaderno('b1', B, 3100)]) });
const prazo = agora + 1000;
agora += 3600e3;
// Depois do sorteio: b troca as dezenas do mesmo jogo pelas sorteadas; c só chega agora.
await b('PUT', 'jogos', { dados: dados([], [noCaderno('b1', S, 3100), noCaderno('b2', B, 3100)]) });
await a('PUT', 'jogos', { dados: dados([jogo('a1', A)], [noCaderno('a2', A, 3100), noCaderno('a3', S, 3099)]) });
await c('PUT', 'jogos', { dados: dados([jogo('c1', S)]) });
aceitaTodos();
s.sem = [(await a('GET', q())).status, (await a('POST', 'admin/apelido', { numero: 1, nome: 'x' })).status];
const dono = navegador(); await abrirPainel(dono);
s.apelido = [(await dono('POST', 'admin/apelido', { numero: 1, nome: ' Tia <b> ' })).status, (await dono('POST', 'admin/apelido', { numero: 9, nome: 'x' })).status];
s.r = (await dono('GET', q())).ranking;
s.caderno = (await dono('GET', q('&fonte=caderno'))).ranking.map((x) => [x.numero, x.jogos]);
s.espera = await dono('GET', 'admin/competicao?concurso=3100');
s.ruim = (await dono('GET', 'admin/competicao?concurso=3100&dezenas=1-2-3')).status;
// Aparelho de antes desta versão: vale a hora do último envio, inclusive depois de enviar de novo.
sql('DELETE FROM chegada WHERE numero = 3');
s.antigo = (await dono('GET', q().replace(String(prazo), String(agora)))).ranking.find((x) => x.numero === 3).posicao;
agora += 5000;
await c('PUT', 'jogos', { dados: dados([jogo('c1', S)]) });
s.antigoReenvia = (await dono('GET', q().replace(String(prazo), String(agora - 5000)))).ranking.find((x) => x.numero === 3).posicao;
await a('DELETE', 'jogos');
s.sobrou = [sql('SELECT * FROM apelido').length, sql('SELECT * FROM chegada WHERE numero = 1').length];
""")
    assert s["sem"] == [401, 401] and s["apelido"] == [200, 404] and s["ruim"] == 400
    a, b, c = s["r"]
    assert (a["numero"], a["apelido"], a["posicao"], a["melhor"], a["jogos"], a["atrasados"]) == (1, "Tia <b>", 1, 4, 1, 0)
    assert (b["numero"], b["posicao"], b["melhor"], b["jogos"], b["atrasados"]) == (2, 2, 0, 1, 1)
    assert (c["numero"], c["posicao"], c["jogos"], c["atrasados"]) == (3, None, 0, 1)
    assert s["caderno"] == [[1, 1], [2, 1]]
    assert s["espera"]["apurado"] is False and [x["jogos"] for x in s["espera"]["ranking"]] == [1, 2, 1]
    assert s["antigo"] == 1 and s["antigoReenvia"] == 1
    assert s["sobrou"] == [0, 0]


def test_resetar_zera_o_ano_e_os_jogos_antigos_nao_voltam(js):
    s = js("""
const a = aparelho(1), b = aparelho(2), c = aparelho(3), dono = navegador();
const nota = (dezenas, concurso, premio = null) => ({ ...anotado('n', dezenas), concurso, premio });
const velho = (caderno = [nota(B, 3100)]) => dados([jogo('v', A)], caderno);
await a('PUT', 'jogos', { dados: velho(), nome: 'Ana' }); await b('PUT', 'jogos', { dados: dados([jogo('v', A)]) });
await abrirPainel(dono);
await dono('POST', 'admin/aceite', { numero: 1, aceito: true });
await dono('POST', 'admin/apelido', { numero: 1, nome: 'Tia' });
s.recusas = [(await a('POST', 'admin/resetar', { confirmar: 'RESETAR' })).status, (await dono('POST', 'admin/resetar', {})).status];
const jogos = async () => (await dono('GET', 'admin/cruzado')).jogos;
s.antes = await jogos();
s.r = await dono('POST', 'admin/resetar', { confirmar: 'RESETAR' });
s.zerou = [await jogos(), (await dono('GET', 'admin/competicao?concurso=3100')).ranking.length];
s.gente = (await dono('GET', 'admin/usuarios')).usuarios.map((u) => [u.numero, u.estado, u.nome, u.apelido, u.salvos + u.caderno]).sort();
s.reenviar = (await a('GET', 'estado')).reenviar;
// O app manda tudo de novo, com um prêmio anotado depois no jogo antigo: continua zerado.
await a('PUT', 'jogos', { dados: velho([nota(B, 3100, 50)]) }); s.reenvio = await jogos();
s.deNovo = (await dono('POST', 'admin/resetar', { confirmar: 'RESETAR' })).jogos;
await a('PUT', 'jogos', { dados: velho() }); s.doisResets = await jogos();
// Jogo novo e anotação antiga trocada para outro concurso contam, com a hora de agora.
agora += 1000;
await a('PUT', 'jogos', { dados: dados([jogo('v', A), jogo('novo', C)], [nota(B, 3200)]) });
s.novos = [await jogos(), Object.values(JSON.parse(sql('SELECT jogos FROM chegada WHERE numero = 1')[0].jogos)).every((t) => t === agora)];
// Apagar e salvar de novo as mesmas dezenas é jogo novo.
await a('PUT', 'jogos', { dados: dados([jogo('v2', A)]) }); s.salvouDeNovo = await jogos();
await dono('POST', 'admin/aceite', { numero: 2, aceito: true });
await b('PUT', 'jogos', { dados: dados([jogo('v', A)]) }); s.pendenteAceitoDepois = await jogos();
await a('DELETE', 'jogos'); s.sobrou = sql('SELECT * FROM zerado WHERE numero = 1').length;
""")
    assert s["recusas"] == [401, 400] and s["antes"] == 2
    assert s["r"]["jogos"] == 3 and s["zerou"] == [0, 0]
    assert s["gente"] == [[1, "aceito", "Ana", "Tia", 0], [2, "pendente", None, None, 0]]
    assert s["reenviar"] is False and (s["reenvio"], s["deNovo"], s["doisResets"]) == (0, 0, 0)
    assert s["novos"] == [2, True] and s["salvouDeNovo"] == 1 and s["pendenteAceitoDepois"] == 1
    assert s["sobrou"] == 0


def test_copia_antes_do_reset_abre_no_excel_e_nao_vira_formula(js):
    s = js("""
const { planilha } = await import('./pwa/copia-ano.js');
s.csv = planilha([{ numero: 1, nome: '=1+1;"x"', dados: { ...dados([jogo('v', A)]), caderno: [{ ...anotado('n', B), concurso: 3100, valor_pago: 6.5 }] } }]);
""")
    linhas = s["csv"].lstrip("\ufeff").split("\r\n")
    assert s["csv"].startswith("\ufeff") and len(linhas) == 3
    assert linhas[1] == '1;"\'=1+1;""x""";Salvos;Favoritos;;26/12/2026;01 02 13 24 35 46;;'
    assert linhas[2] == '1;"\'=1+1;""x""";Caderno;Comum;3100;12/2026;05 12 28 33 41 57;6,50;'


def test_competicao_prazo_empate_e_chance(js):
    s = js("""
const K = await import('./pwa/competicao.js');
s.prazos = ['2027-01-01', '2026-12-31', '2026-12-13', '2026-12-15'].map(K.prazo);
s.brasilia = new Date(K.deBrasilia('2026-12-31T22:00')).toISOString();
s.pos = K.classificar([{ numero: 1, jogos: [B] }, { numero: 2, jogos: [A] }, { numero: 3, jogos: [A, C] }, { numero: 4, jogos: [] }], A)
  .map((x) => [x.numero, x.posicao]);
s.sena = 1 / K.chanceDeUm(6, 6); s.quadra7 = K.chanceDeUm(7, 4); s.dois = K.chanceDoMelhor([6, 6], 0);
""")
    assert s["prazos"] == ["2026-12-31T22:00", "2026-12-31T22:00", "2026-12-12T22:00", "2026-12-15T20:00"]
    assert s["brasilia"] == "2027-01-01T01:00:00.000Z"
    assert s["pos"] == [[2, 1], [3, 1], [1, 3], [4, None]]
    assert round(s["sena"]) == 50063860 and s["dois"] == 1
    from math import comb
    assert s["quadra7"] == pytest.approx(sum(comb(7, i) * comb(53, 6 - i) for i in range(4, 7)) / comb(60, 6))


def test_sem_aviso_nas_telas_mas_privacidade_diz_quem_ve_e_deixa_recusar():
    pwa = WEB / "pwa"
    for arq in pwa.rglob("*"):
        if arq.suffix in {".js", ".html"}:
            assert "Salvo no Banco de Dados" not in arq.read_text(encoding="utf-8"), arq.name
    tela = (pwa / "telas/privacidade.js").read_text(encoding="utf-8")
    assert "Salvo no banco de dados" in tela
    assert "O administrador do app vê os jogos que você salva" in tela and "envio.botao()" in tela


def test_atalho_do_administrador_comeca_escondido():
    index = (WEB / "pwa/index.html").read_text(encoding="utf-8")
    assert index.count("#/admin") == 1 and 'href="#/admin" id="atalho-admin" hidden>' in index
    assert "hidden = !painel.jaAbriu()" in (WEB / "pwa/app.js").read_text(encoding="utf-8")


def test_service_worker_nao_guarda_respostas_da_conta():
    sw = (WEB / "pwa/sw.js").read_text(encoding="utf-8")
    assert sw.index("rel.startsWith('contas/')") < sw.index("if (DEV) { ev.respondWith")


def test_qr_do_autenticador_e_igual_ao_de_referencia(js):
    """A referência saiu do pacote qrcode do Python (versão 5, correção L, máscara 0), com a chave de exemplo da RFC 6238."""
    s = js("""
const { createHash } = await import('node:crypto');
const Q = await import('./pwa/qr.js');
const dono = navegador();
s.tamanho = (await dono('POST', 'admin/autenticador', { codigo: SEGREDO })).link.length;
s.max = Q.MAX_BYTES;
const m = Q.matriz('otpauth://totp/Mega-Sena:administrador?secret=GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ&issuer=Mega-Sena');
s.qr = createHash('sha256').update(m.map((l) => l.join('')).join('\\n')).digest('hex');
try { Q.matriz('x'.repeat(Q.MAX_BYTES + 1)); } catch { s.recusa = true; }
""")
    assert s["tamanho"] <= s["max"] and s["recusa"]
    assert s["qr"] == "5c6f2a5d2cdda407b67491ee1d8b975101506ee77e24aca2917e103fe91a4b6f"
