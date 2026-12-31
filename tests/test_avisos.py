"""Aviso de resultado: cruzamento dos jogos (pwa/acertos.js), a mesma conta no sw.js e o envio (contas/avisos.js)."""

from __future__ import annotations

import json

from test_nuvem import WEB, js  # noqa: F401  (a mesma Cloudflare de mentira)

CAIXA = """
const caixa = (n, dezenas = ['04','15','23','31','42','58'], data = DATA) => ({ numero: n, dataApuracao: data, listaDezenas: dezenas, listaRateioPremio: [] });
const reserva = (n, data = DATA) => ({ concurso: n, data, dezenas: ['04','15','23','31','42','58'], premiacoes: [] });
let DATA = '15/01/2027';   // o relógio do teste
const fontes = { caixa: null, reserva: null }, envios = [];
let resposta = () => 201;
const { criarContas: criar } = await import('./contas/nucleo.js');
const db2 = new DatabaseSync(':memory:');
const sql2 = (q, ...v) => { const x = db2.prepare(q); return /^\\s*SELECT/i.test(q) ? x.all(...v).map((y) => ({ ...y })) : (x.run(...v), []); };
const contas = criar({ sql: sql2, agora: () => agora, buscar: async (u, o) => {
  const f = u.includes('caixa.gov.br') ? 'caixa' : u.includes('herokuapp') ? 'reserva' : null;
  if (f) { if (!fontes[f]) throw new Error('fora do ar'); return Response.json(fontes[f]); }
  envios.push({ u, ...o });
  return new Response(null, { status: resposta(u) });
} });
const chamar = async (metodo, rota, corpo, origin = 'https://app') => {
  const r = await contas.atender(new Request(`https://app/contas/${rota}`, { method: metodo, headers: { origin, 'content-type': 'application/json' },
    body: metodo === 'GET' ? undefined : JSON.stringify(corpo) }));
  return { status: r.status, ...(await r.json()) };
};
const F = 'https://fcm.googleapis.com/fcm/send/';
"""


def test_avisa_uma_vez_por_sorteio_com_assinatura_valida_e_sem_jogos(js):  # noqa: F811
    s = js(CAIXA + """
fontes.reserva = reserva(3099);
await contas.verificarSorteio();
await chamar('POST', 'avisos', { endpoint: F + 'a' });
await contas.verificarSorteio();
s.antes = envios.length;                       // quem entra agora não recebe o sorteio passado
fontes.reserva = reserva(3100);                // a Caixa fora do ar não impede o aviso
s.primeiro = await contas.verificarSorteio();
fontes.caixa = caixa(3100);
s.segundo = await contas.verificarSorteio();
s.envios = envios.length;
s.fonte = (await chamar('GET', 'resultado')).resultado.fonte;
const { u, headers, body } = envios[0];
const [, t, k] = /^vapid t=(.+), k=(.+)$/.exec(headers.Authorization), [c, p, a] = t.split('.');
const bin = (x) => Uint8Array.from(atob(x.replace(/-/g, '+').replace(/_/g, '/')), (y) => y.charCodeAt(0));
const pub = await crypto.subtle.importKey('raw', bin(k), { name: 'ECDSA', namedCurve: 'P-256' }, false, ['verify']);
s.assinado = await crypto.subtle.verify({ name: 'ECDSA', hash: 'SHA-256' }, pub, bin(a), new TextEncoder().encode(`${c}.${p}`));
s.mesmaChave = k === (await chamar('GET', 'avisos')).chave;
s.aud = JSON.parse(new TextDecoder().decode(bin(p))).aud;
s.vazio = body === undefined;
""")
    assert s["antes"] == 0 and s["primeiro"] == {"numero": 3100, "avisados": 1}
    assert s["segundo"]["avisados"] == 0 and s["envios"] == 1 and s["fonte"] == "caixa-api"
    assert s["assinado"] and s["mesmaChave"] and s["vazio"] and s["aud"] == "https://fcm.googleapis.com"


def test_inscricao_so_para_servicos_de_aviso_e_cancelada_some(js):  # noqa: F811
    s = js(CAIXA + """
s.ruins = [];
for (const e of ['http://fcm.googleapis.com/x', 'https://127.0.0.1/x', 'https://fcm.googleapis.com.mau.com/x', 'https://mau.com/fcm.googleapis.com',
  'https://fcm.googleapis.com:8443/x', 'https://a@fcm.googleapis.com/x', 'https://xpush.apple.com/x', null]) s.ruins.push((await chamar('POST', 'avisos', { endpoint: e })).status);
s.outroSite = (await chamar('POST', 'avisos', { endpoint: F + 'a' }, 'https://mau.com')).status;
s.bons = [];
for (const e of [F + 'a', F + 'b', F + 'c', 'https://web.push.apple.com/x', 'https://updates.push.services.mozilla.com/wpush/v2/x']) s.bons.push((await chamar('POST', 'avisos', { endpoint: e })).status);
await chamar('DELETE', 'avisos', { endpoint: F + 'c' });
fontes.caixa = caixa(3100);
resposta = (u) => (u.endsWith('/a') ? 410 : u.endsWith('/b') ? 500 : 201);
await contas.verificarSorteio();
s.restam = sql2('SELECT endpoint, falhas FROM aviso ORDER BY endpoint').map((x) => [x.endpoint.slice(-2), x.falhas]);
for (let i = 0; i < 4; i++) await contas.verificarSorteio();
s.fim = sql2('SELECT endpoint FROM aviso').length;
""")
    assert s["ruins"] == [400] * 8 and s["outroSite"] == 403 and s["bons"] == [200] * 5
    assert s["restam"] == [["/b", 1], ["/x", 0], ["/x", 0]] and s["fim"] == 2


def test_sorteio_velho_ou_numero_absurdo_nao_vira_aviso(js):  # noqa: F811
    s = js(CAIXA + """
fontes.caixa = caixa(3099);
await contas.verificarSorteio();
await chamar('POST', 'avisos', { endpoint: F + 'a' });
fontes.reserva = reserva(9999);
s.absurdo = await contas.verificarSorteio();
fontes.reserva = null; fontes.caixa = caixa(3100, undefined, '01/01/2027');
s.velho = await contas.verificarSorteio();
s.envios = envios.length;
""")
    assert s["absurdo"]["numero"] == 3099 and s["velho"] == {"numero": 3100, "avisados": 0} and s["envios"] == 0


def test_cruza_caderno_e_salvos_e_a_notificacao_conta_igual(js):  # noqa: F811
    s = js("""
import { readFileSync } from 'node:fs';
const { cruzar, desenhar } = await import('./pwa/acertos.js');
const R = { numero: 3100, data: '2027-01-01', dezenas: [4, 15, 23, 31, 42, 58], ordem: [58, 4, 42, 15, 31, 23],
  rateio: [{ faixa: 'quina', premio: 50000 }, { faixa: 'quadra', premio: 1000.01 }] };
const jogos = [
  { dezenas: [4, 15, 23, 31, 1, 2], concurso: 3100, cota: '1/2', origem: 'Caderno' },
  { dezenas: [4, 15, 23, 31, 42, 58], concurso: 3099, origem: 'outro concurso' },
  { dezenas: [4, 15, 23, 31, 42, 58], criado: '2027-01-02', origem: 'salvo depois do sorteio' },
  { dezenas: [1, 2, 4, 15, 23, 31].sort((a, b) => a - b), concurso: 3100, origem: 'Caderno' },
  { dezenas: [1, 2, 4, 15, 23, 31], criado: '2026-12-31', origem: 'repetido' },
  { dezenas: [4, 15, 23, 31, 42, 60], criado: '2026-12-31', origem: '<b>x</b>' }];
const l = cruzar(R, jogos);
s.l = l.map((j) => [j.origem, j.acertos.length, j.faixa, j.premio]);
s.numerico = cruzar({ ...R, rateio: [{ faixa: 3, premio: 1000 }] }, jogos)[1].premio;
s.sem = cruzar({ ...R, rateio: [] }, jogos)[1].premio;
s.html = desenhar(R, jogos);
s.vazio = desenhar(R, []);
const sw = readFileSync(SW, 'utf-8');
const melhorJogo = new Function(`${/function melhorJogo[\\s\\S]*?\\n}/.exec(sw)[0]}; return melhorJogo;`)();
s.sw = melhorJogo(R, jogos).length;
""".replace("SW,", json.dumps(str(WEB / "pwa/sw.js")) + ","))
    assert s["l"] == [["<b>x</b>", 5, "quina", None], ["Caderno", 4, "quadra", 500.0], ["Caderno", 4, "quadra", 1000.01]]
    assert s["numerico"] == 500 and s["sem"] is None and s["sw"] == 5
    assert "&lt;b&gt;" in s["html"] and "<b>x</b>" not in s["html"]
    assert '--i:0">58' in s["html"]     # a primeira sorteada cai primeiro
    assert "não tinha jogo" in s["vazio"]


def test_agendamento_e_copia_dos_jogos_sobrevivem():
    raiz = WEB.parents[2]
    assert '"crons"' in (raiz / "wrangler.jsonc").read_text(encoding="utf-8")
    assert "scheduled(" in (WEB / "mcp/worker.js").read_text(encoding="utf-8")
    sw = (WEB / "pwa/sw.js").read_text(encoding="utf-8")
    assert "CACHE_R, AVISOS]" in sw     # a versão nova do app não apaga a cópia que a notificação lê
    assert "const AVISOS = 'ms-avisos'" in sw and "COPIA = 'ms-avisos'" in (WEB / "pwa/avisos.js").read_text(encoding="utf-8")
