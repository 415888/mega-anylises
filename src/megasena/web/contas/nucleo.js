// Banco de jogos do app publicado: cada aparelho manda os seus, sem login, e o administrador vê todos.
// Não depende da Cloudflare: recebe o SQL, o relógio e o código do administrador (ver banco.js).
//
// Quem lê o quê: um aparelho só grava e apaga o próprio registro, achado por um código secreto que ele
// mesmo sorteou. Ler jogos, só pelo painel do administrador.
import { escolhidos } from '../pwa/gosto.js';
import { cifrar, conferirCodigo, decifrar, novoSegredo } from './totp.js';
import { cabe, contar, limpar, vazio } from '../pwa/dados-envio.js';

const DIA = 86_400_000;
const PAINEL = 30 * 60_000;            // o painel do administrador fecha sozinho
const MAX_CORPO = 1_500_000;           // o SQLite do Durable Object aceita até 2 MB por linha
export const MIN_CODIGO_ADMIN = 24;
export const MIN_PESSOAS = 20;         // com menos gente, um total poderia apontar para alguém

// As tabelas "conta" e "sessao", da versão com login, podem existir no banco publicado. Nada as lê.
const ESQUEMA = `
CREATE TABLE IF NOT EXISTS aparelho (
  numero INTEGER PRIMARY KEY AUTOINCREMENT, chave TEXT NOT NULL UNIQUE,
  criado INTEGER NOT NULL, visto INTEGER NOT NULL,
  dados TEXT NOT NULL, n_caderno INTEGER NOT NULL, n_salvos INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS dono (um INTEGER PRIMARY KEY CHECK (um = 1), totp TEXT NOT NULL, passo INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS painel (token TEXT PRIMARY KEY, ate INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS tentativa (chave TEXT PRIMARY KEY, n INTEGER NOT NULL, ate INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS total (dia INTEGER PRIMARY KEY, faixas TEXT);`;

class Erro extends Error {
  constructor(status, texto) { super(texto); this.status = status; }
}

const hex = (b) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join('');
const sorteio = (n) => hex(crypto.getRandomValues(new Uint8Array(n)));
const resumo = async (t) => hex(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(t)));
/** Compara os resumos, para o tempo de resposta não dizer nada sobre o segredo. */
async function mesmo(a, b) { return (await resumo(`c:${a}`)) === (await resumo(`c:${b}`)); }

const responder = (corpo, status = 200, extra = {}) => new Response(JSON.stringify(corpo), {
  status,
  headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', ...extra },
});
const biscoito = (token, segundos) => ({ 'Set-Cookie': `ms_painel=${token}; Path=/contas; HttpOnly; Secure; SameSite=Strict; Max-Age=${segundos}` });

/** `sql(consulta, ...valores)` devolve uma lista de linhas. */
export function criarContas({ sql, agora = Date.now, codigoAdmin = '' }) {
  ESQUEMA.split(';\n').forEach((c) => sql(c));
  const codigoValido = codigoAdmin.length >= MIN_CODIGO_ADMIN;
  const um = (q, ...v) => sql(q, ...v)[0] || null;

  /** Conta uma tentativa e recusa se passou do limite na janela. */
  function limitar(chave, max, janela) {
    const t = agora();
    sql('DELETE FROM tentativa WHERE ate <= ?', t);
    sql('INSERT INTO tentativa (chave, n, ate) VALUES (?, 1, ?) ON CONFLICT (chave) DO UPDATE SET n = n + 1', chave, t + janela);
    if (um('SELECT n FROM tentativa WHERE chave = ?', chave).n > max) throw new Erro(429, 'Muitas tentativas. Espere alguns minutos.');
  }
  /** O código do aparelho fica no banco só como resumo: nem quem lê o banco se passa por ele. */
  async function aparelhoDe(req) {
    const t = req.headers.get('x-aparelho') || '';
    if (!/^[0-9a-f]{64}$/.test(t)) throw new Erro(400, 'Aparelho não identificado.');
    return resumo(t);
  }
  async function tokenDoPainel(req) {
    const m = /(?:^|;\s*)ms_painel=([0-9a-f]{64})(?:;|$)/.exec(req.headers.get('cookie') || '');
    return m ? resumo(m[1]) : '';
  }
  async function exigirAdmin(req) {
    if (!um('SELECT 1 AS x FROM painel WHERE token = ? AND ate > ?', await tokenDoPainel(req), agora())) {
      throw new Erro(401, 'Abra o painel do administrador.');
    }
  }
  /** O limite é por IP: ninguém de fora consegue trancar o administrador. O código é longo e sorteado. */
  async function exigirCodigoAdmin(codigo, ip) {
    if (!codigoValido) throw new Erro(503, 'Crie o segredo CODIGO_ADMIN na Cloudflare, com 24 caracteres ou mais.');
    limitar(`admin:${ip}`, 10, 900_000);
    if (!await mesmo(String(codigo ?? '').trim(), codigoAdmin)) throw new Erro(403, 'CODIGO_ADMIN incorreto.');
  }
  const dadosDe = (x) => (x?.dados ? JSON.parse(x.dados) : vazio());

  /** Ruído de Laplace: a presença de uma pessoa não dá para deduzir do resultado. */
  function ruido(escala) {
    const u = (crypto.getRandomValues(new Uint32Array(1))[0] + 0.5) / 2 ** 32 - 0.5;
    return -escala * Math.sign(u) * Math.log(1 - 2 * Math.abs(u));
  }
  /** Para as sugestões: se cada dezena é pouco (0), médio (1) ou muito (2) escolhida. Sai uma vez por
   *  dia, com ruído, sem nome nem contagem, e só com MIN_PESSOAS aparelhos de mais de um dia. */
  function faixasDoDia() {
    const dia = Math.floor(agora() / DIA);
    const pronto = um('SELECT faixas FROM total WHERE dia = ?', dia);
    if (pronto) return JSON.parse(pronto.faixas);
    const n = Array(60).fill(0);
    let pessoas = 0;
    for (const { numero } of sql('SELECT numero FROM aparelho WHERE n_caderno + n_salvos > 0 AND criado < ?', agora() - DIA)) {
      const jogos = escolhidos(dadosDe(um('SELECT dados FROM aparelho WHERE numero = ?', numero)));
      if (!jogos.length) continue;
      pessoas++;
      // Cada pessoa soma 1 no total, dividido entre as dezenas dela: ninguém pesa mais que ninguém.
      const dela = jogos.flat();
      for (const d of dela) n[d - 1] += 1 / dela.length;
    }
    let faixas = null;
    if (pessoas >= MIN_PESSOAS) {
      const ordem = n.map((v, i) => [v + ruido(1), i]).sort((a, b) => a[0] - b[0]);
      faixas = Array(60);
      ordem.forEach(([, i], pos) => { faixas[i] = Math.floor(pos / 20); });
    }
    sql('DELETE FROM total');
    sql('INSERT INTO total (dia, faixas) VALUES (?, ?)', dia, JSON.stringify(faixas));
    return faixas;
  }

  const ROTAS = {
    'GET /contas/estado': async () => responder({ ligado: true }),

    /** O aparelho manda tudo o que tem; o registro anterior dele é trocado. */
    'PUT /contas/jogos': async ({ req, corpo, ip }) => {
      const chave = await aparelhoDe(req);
      const dados = limpar(corpo.dados), n = contar(dados), t = agora();
      if (!cabe(dados)) throw new Erro(413, 'Jogos demais para guardar.');
      limitar(`envio:${ip}`, 600, 3_600_000);
      const v = [t, JSON.stringify(dados), n.caderno, n.salvos, chave];
      if (um('SELECT 1 AS x FROM aparelho WHERE chave = ?', chave)) {
        sql('UPDATE aparelho SET visto = ?, dados = ?, n_caderno = ?, n_salvos = ? WHERE chave = ?', ...v);
      } else {
        limitar(`novo:${ip}`, 20, 3_600_000);
        sql('INSERT INTO aparelho (criado, visto, dados, n_caderno, n_salvos, chave) VALUES (?, ?, ?, ?, ?, ?)', t, ...v);
      }
      return responder({ ok: true });
    },
    /** A pessoa desligou o envio: o que ela mandou some do banco. */
    'DELETE /contas/jogos': async ({ req }) => {
      sql('DELETE FROM aparelho WHERE chave = ?', await aparelhoDe(req));
      return responder({ ok: true });
    },
    'GET /contas/gosto': async ({ req }) => {
      if (!um('SELECT 1 AS x FROM aparelho WHERE chave = ?', await aparelhoDe(req))) throw new Erro(403, 'Só para quem envia os jogos.');
      return responder({ faixas: faixasDoDia() });
    },

    /** Liga (ou troca) o autenticador. O segredo aparece só nesta resposta e fecha os painéis abertos. */
    'POST /contas/admin/autenticador': async ({ corpo, ip }) => {
      await exigirCodigoAdmin(corpo.codigo, ip);
      const segredo = novoSegredo(), cifrado = await cifrar(segredo, codigoAdmin);
      sql('INSERT INTO dono (um, totp) VALUES (1, ?) ON CONFLICT (um) DO UPDATE SET totp = excluded.totp, passo = 0', cifrado);
      sql('DELETE FROM painel');
      return responder({ segredo, link: `otpauth://totp/Mega-Sena:administrador?secret=${segredo}&issuer=Mega-Sena` });
    },
    'POST /contas/admin/abrir': async ({ corpo, ip }) => {
      await exigirCodigoAdmin(corpo.codigo, ip);
      const dono = um('SELECT totp, passo FROM dono');
      const segredo = dono && await decifrar(dono.totp, codigoAdmin);
      if (!segredo) throw new Erro(424, 'Ligue o autenticador primeiro.');
      limitar('totp', 10, 900_000);   // só chega aqui quem acertou o CODIGO_ADMIN
      const passo = await conferirCodigo(segredo, String(corpo.seis ?? '').replace(/\s/g, ''), agora(), dono.passo);
      const token = sorteio(32), guardado = await resumo(token);
      // Lê o passo de novo: dois pedidos ao mesmo tempo não usam o mesmo código.
      if (passo === null || um('SELECT passo FROM dono').passo >= passo) throw new Erro(403, 'Código do autenticador errado ou já usado. Espere o próximo.');
      sql('UPDATE dono SET passo = ?', passo);
      sql("DELETE FROM tentativa WHERE chave = 'totp' OR chave = ?", `admin:${ip}`);
      sql('DELETE FROM painel WHERE ate <= ?', agora());
      sql('INSERT INTO painel (token, ate) VALUES (?, ?)', guardado, agora() + PAINEL);
      return responder({ ok: true }, 200, biscoito(token, PAINEL / 1000));
    },
    'POST /contas/admin/fechar': async ({ req }) => {
      sql('DELETE FROM painel WHERE token = ?', await tokenDoPainel(req));
      return responder({ ok: true }, 200, biscoito('', 0));
    },

    'GET /contas/admin/usuarios': async ({ req }) => {
      await exigirAdmin(req);
      return responder({ usuarios: sql(`SELECT numero, criado, visto, n_caderno AS caderno, n_salvos AS salvos
        FROM aparelho ORDER BY visto DESC`) });
    },
    'GET /contas/admin/dados': async ({ req, url }) => {
      await exigirAdmin(req);
      const a = um('SELECT numero, dados FROM aparelho WHERE numero = ?', Number(url.searchParams.get('numero')) || 0);
      if (!a) throw new Erro(404, 'Aparelho não encontrado.');
      return responder({ numero: a.numero, dados: dadosDe(a) });
    },
    /** Os jogos de todos juntos: dezenas mais escolhidas e jogos iguais entre aparelhos. */
    'GET /contas/admin/cruzado': async ({ req }) => {
      await exigirAdmin(req);
      const dezenas = Array(60).fill(0), porJogo = new Map();
      let total = 0, marcadas = 0;
      for (const { numero } of sql('SELECT numero FROM aparelho ORDER BY numero')) {
        const d = dadosDe(um('SELECT dados FROM aparelho WHERE numero = ?', numero));
        // O mesmo jogo salvo e anotado no mesmo aparelho conta uma vez.
        const dela = new Set([...d.salvos.colecoes.flatMap((x) => x.jogos), ...d.caderno].map((j) => j.dezenas.join('-')));
        for (const k of dela) {
          total++;
          for (const n of k.split('-')) { dezenas[n - 1]++; marcadas++; }
          porJogo.set(k, [...(porJogo.get(k) || []), numero]);
        }
      }
      const repetidos = [...porJogo].filter(([, quem]) => quem.length > 1).sort((a, b) => b[1].length - a[1].length)
        .slice(0, 100).map(([k, aparelhos]) => ({ dezenas: k.split('-').map(Number), aparelhos }));
      return responder({ jogos: total, diferentes: porJogo.size, media: marcadas / 60, dezenas, repetidos });
    },
  };

  async function atender(req) {
    const url = new URL(req.url);
    try {
      const rota = ROTAS[`${req.method} ${url.pathname}`];
      if (!rota) throw new Erro(404, 'Não encontrado.');
      let corpo = {};
      if (req.method !== 'GET') {
        // Outro site não consegue agir em nome de quem está com o painel aberto.
        if (req.headers.get('origin') !== url.origin) throw new Erro(403, 'Pedido recusado.');
        if (!(req.headers.get('content-type') || '').startsWith('application/json')) throw new Erro(415, 'Envie JSON.');
        const texto = await req.text();
        if (texto.length > MAX_CORPO) throw new Erro(413, 'Jogos demais para guardar.');
        try { corpo = JSON.parse(texto); } catch { throw new Erro(400, 'JSON inválido.'); }
        if (!corpo || typeof corpo !== 'object') throw new Erro(400, 'JSON inválido.');
      }
      return await rota({ req, url, corpo, ip: req.headers.get('cf-connecting-ip') || 'local' });
    } catch (err) {
      if (err instanceof Erro) return responder({ erro: err.message }, err.status);
      console.error('contas', err?.stack || err);
      return responder({ erro: 'O servidor falhou. Tente de novo.' }, 500);
    }
  }
  /** Apaga as tentativas vencidas (guardam o IP). Devolve quantas ainda valem. */
  function limparTentativas() {
    sql('DELETE FROM tentativa WHERE ate <= ?', agora());
    return um('SELECT COUNT(*) AS n FROM tentativa').n;
  }
  return { atender, limparTentativas };
}
