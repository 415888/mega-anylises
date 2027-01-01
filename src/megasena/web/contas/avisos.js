// Aviso de resultado novo (Web Push). De tempos em tempos a Cloudflare chama `verificar`, que consulta a
// Caixa e a reserva e, se saiu sorteio, acorda os aparelhos inscritos.
//
// A notificação vai vazia: o aparelho busca o resultado em /contas/resultado e cruza com os próprios jogos.
// Aqui fica só o endereço que o navegador criou para receber avisos, sem ligação com o registro de jogos.
import { CAIXA, RESERVA, URLS, daCaixa, daReserva } from '../pwa/resultados.js';

const DIA = 86_400_000;
const POR_VEZ = 40;                    // o plano grátis da Cloudflare limita os pedidos de cada execução
const MAX_FALHAS = 5;
const MAX_SALTO = 20;                  // um número muito à frente é erro da fonte
const CONTATO = 'https://github.com/415888/mega-anylises';

// O servidor só chama os serviços de aviso dos navegadores: ninguém o usa para acessar outro endereço.
const SERVICOS = ['fcm.googleapis.com', 'jmt17.google.com', '.push.services.mozilla.com', '.push.apple.com', '.notify.windows.com'];

export const ESQUEMA_AVISOS = `
CREATE TABLE IF NOT EXISTS aviso (endpoint TEXT PRIMARY KEY, avisado INTEGER NOT NULL, falhas INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS vapid (um INTEGER PRIMARY KEY CHECK (um = 1), publica TEXT NOT NULL, privada TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sorteio (um INTEGER PRIMARY KEY CHECK (um = 1), numero INTEGER NOT NULL, resultado TEXT NOT NULL);`;

const b64 = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const texto64 = (t) => b64(new TextEncoder().encode(t));
const CURVA = { name: 'ECDSA', namedCurve: 'P-256' };

export function enderecoValido(endpoint) {
  if (typeof endpoint !== 'string' || endpoint.length > 1000) return false;
  let u;
  try { u = new URL(endpoint); } catch { return false; }
  return u.protocol === 'https:' && !u.port && !u.username
    && SERVICOS.some((s) => (s.startsWith('.') ? u.hostname.endsWith(s) : u.hostname === s));
}

export function criarAvisos({ sql, um, agora, limitar, responder, Erro, buscar = (...a) => fetch(...a) }) {
  ESQUEMA_AVISOS.split(';\n').forEach((c) => sql(c));

  /** O par de chaves nasce no primeiro uso e fica só neste banco: não há segredo para configurar. */
  async function chaves() {
    const tem = () => um('SELECT publica, privada FROM vapid');
    if (tem()) return tem();
    const par = await crypto.subtle.generateKey(CURVA, true, ['sign', 'verify']);
    const publica = b64(await crypto.subtle.exportKey('raw', par.publicKey));
    const privada = JSON.stringify(await crypto.subtle.exportKey('jwk', par.privateKey));
    sql('INSERT OR IGNORE INTO vapid (um, publica, privada) VALUES (1, ?, ?)', publica, privada);
    return tem();
  }
  const guardado = () => { const s = um('SELECT resultado FROM sorteio'); return s ? JSON.parse(s.resultado) : null; };

  async function ultimoDe(fonte) {
    const r = await buscar(URLS[fonte](), { headers: { Accept: 'application/json', 'User-Agent': 'Mozilla/5.0' }, signal: AbortSignal.timeout(12_000) });
    if (!r.ok) throw new Error(`resposta ${r.status}`);
    return (fonte === CAIXA ? daCaixa : daReserva)(await r.json());
  }
  /** O sorteio mais novo entre as duas fontes; no empate, o da Caixa. */
  async function maisNovo() {
    const vieram = (await Promise.allSettled([ultimoDe(CAIXA), ultimoDe(RESERVA)])).filter((x) => x.status === 'fulfilled').map((x) => x.value);
    return vieram.sort((a, b) => b.numero - a.numero || (a.fonte === CAIXA ? -1 : 1))[0] || null;
  }

  /** 'ok', 'sumiu' (a pessoa cancelou) ou 'falhou'. */
  async function acordar(endpoint, k, assinar) {
    const corpo = `${texto64('{"typ":"JWT","alg":"ES256"}')}.${texto64(JSON.stringify({
      aud: new URL(endpoint).origin, exp: Math.floor(agora() / 1000) + 43_200, sub: CONTATO }))}`;
    const assinatura = await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, assinar, new TextEncoder().encode(corpo));
    try {
      const r = await buscar(endpoint, { method: 'POST', redirect: 'manual', signal: AbortSignal.timeout(10_000),
        headers: { TTL: '43200', Urgency: 'high', Topic: 'resultado', Authorization: `vapid t=${corpo}.${b64(assinatura)}, k=${k.publica}` } });
      return r.ok ? 'ok' : r.status === 404 || r.status === 410 ? 'sumiu' : 'falhou';
    } catch { return 'falhou'; }
  }

  async function verificar() {
    const antes = guardado(), novo = await maisNovo();
    const vale = novo && Date.parse(novo.data) < agora() + DIA && (!antes || novo.numero - antes.numero <= MAX_SALTO);
    if (vale && (!antes || novo.numero > antes.numero || (novo.numero === antes.numero && novo.fonte === CAIXA))) {
      sql('INSERT INTO sorteio (um, numero, resultado) VALUES (1, ?, ?) ON CONFLICT (um) DO UPDATE SET numero = excluded.numero, resultado = excluded.resultado',
        novo.numero, JSON.stringify(novo));
    }
    const s = guardado();
    if (!s || agora() - Date.parse(s.data) > 3 * DIA) return { numero: s?.numero ?? null, avisados: 0 };   // sorteio velho não vira aviso
    const fila = sql('SELECT endpoint FROM aviso WHERE avisado < ? ORDER BY falhas LIMIT ?', s.numero, POR_VEZ);
    if (!fila.length) return { numero: s.numero, avisados: 0 };
    const k = await chaves();
    const assinar = await crypto.subtle.importKey('jwk', JSON.parse(k.privada), CURVA, false, ['sign']);
    let avisados = 0;
    await Promise.all(fila.map(async ({ endpoint }) => {
      const r = await acordar(endpoint, k, assinar);
      if (r === 'ok') { avisados++; sql('UPDATE aviso SET avisado = ?, falhas = 0 WHERE endpoint = ?', s.numero, endpoint); }
      else if (r === 'sumiu') sql('DELETE FROM aviso WHERE endpoint = ?', endpoint);
      else sql('UPDATE aviso SET falhas = falhas + 1 WHERE endpoint = ?', endpoint);
    }));
    sql('DELETE FROM aviso WHERE falhas >= ?', MAX_FALHAS);   // o app se inscreve de novo quando abrir
    return { numero: s.numero, avisados };
  }

  const rotas = {
    'GET /contas/avisos': async () => responder({ chave: (await chaves()).publica }),
    'GET /contas/resultado': async () => responder({ resultado: guardado() }),
    /** Quem se inscreve agora só é avisado do próximo sorteio. */
    'POST /contas/avisos': async ({ corpo, ip }) => {
      if (!enderecoValido(corpo.endpoint)) throw new Erro(400, 'Endereço de aviso inválido.');
      limitar(`aviso:${ip}`, 60, 3_600_000);
      sql('INSERT INTO aviso (endpoint, avisado) VALUES (?, ?) ON CONFLICT (endpoint) DO NOTHING', corpo.endpoint, guardado()?.numero ?? 0);
      return responder({ ok: true });
    },
    'DELETE /contas/avisos': async ({ corpo }) => {
      sql('DELETE FROM aviso WHERE endpoint = ?', String(corpo.endpoint ?? ''));
      return responder({ ok: true });
    },
  };
  return { rotas, verificar };
}
