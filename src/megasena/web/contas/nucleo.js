// Contas do app publicado: cadastro, sessão, jogos de cada pessoa e a visão do administrador.
// Não depende da Cloudflare: recebe o SQL, o relógio e o código do administrador (ver worker.js).
//
// Quem lê o quê: toda rota descobre a conta pela sessão, nunca por um id vindo do pedido. A única
// que aceita id é a do administrador, e o banco só admite um administrador.
import { cabe, contar, limpar, vazio } from '../pwa/dados-conta.js';

const DIA = 86_400_000;
const SESSAO = 60 * DIA;
const CODIGO = DIA;                    // validade do código de nova senha
const MAX_CORPO = 1_500_000;           // o SQLite do Durable Object aceita até 2 MB por linha
export const TERMO = 1;                // versão do texto aceito no cadastro (telas/conta.js)
export const MIN_CODIGO_ADMIN = 16;

const ESQUEMA = `
CREATE TABLE IF NOT EXISTS conta (
  id TEXT PRIMARY KEY, usuario TEXT NOT NULL UNIQUE, sal TEXT NOT NULL, senha TEXT NOT NULL,
  admin INTEGER NOT NULL DEFAULT 0, termo INTEGER NOT NULL, aceito_em INTEGER NOT NULL,
  criado INTEGER NOT NULL, visto INTEGER NOT NULL,
  rev INTEGER NOT NULL DEFAULT 0, dados TEXT, n_caderno INTEGER NOT NULL DEFAULT 0, n_salvos INTEGER NOT NULL DEFAULT 0,
  codigo TEXT, codigo_ate INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS um_admin ON conta (admin) WHERE admin = 1;
CREATE TABLE IF NOT EXISTS sessao (token TEXT PRIMARY KEY, conta TEXT NOT NULL, ate INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS sessao_conta ON sessao (conta);
CREATE TABLE IF NOT EXISTS tentativa (chave TEXT PRIMARY KEY, n INTEGER NOT NULL, ate INTEGER NOT NULL);`;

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
const biscoito = (token, segundos) => ({ 'Set-Cookie': `ms_sessao=${token}; Path=/contas; HttpOnly; Secure; SameSite=Strict; Max-Age=${segundos}` });

function lerUsuario(v) {
  const u = String(v ?? '').trim().toLowerCase();
  if (!/^[a-z0-9][a-z0-9._-]{2,29}$/.test(u)) throw new Erro(400, 'O usuário tem de 3 a 30 letras sem acento, números, ponto, hífen ou _.');
  return u;
}
/** O aparelho manda a senha já esticada (PBKDF2, 600 mil voltas), nunca a senha em si. */
function lerChave(v) {
  if (typeof v !== 'string' || !/^[0-9a-f]{64}$/.test(v)) throw new Erro(400, 'Senha em formato inválido.');
  return v;
}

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
  function limitarSenha(ip, usuario) {
    limitar(`ip:${ip}`, 60, 900_000);
    limitar(`iu:${ip}:${usuario}`, 10, 900_000);
    limitar(`u:${usuario}`, 100, 900_000);
  }

  async function abrirSessao(id) {
    const token = sorteio(32);
    const guardado = await resumo(token);
    sql('DELETE FROM sessao WHERE ate <= ?', agora());
    sql('INSERT INTO sessao (token, conta, ate) VALUES (?, ?, ?)', guardado, id, agora() + SESSAO);
    return biscoito(token, SESSAO / 1000);
  }
  async function tokenDe(req) {
    const m = /(?:^|;\s*)ms_sessao=([0-9a-f]{64})(?:;|$)/.exec(req.headers.get('cookie') || '');
    return m ? resumo(m[1]) : null;
  }
  async function contaDe(req) {
    const token = await tokenDe(req);
    return token && um('SELECT c.* FROM sessao s JOIN conta c ON c.id = s.conta WHERE s.token = ? AND s.ate > ?', token, agora());
  }
  async function exigir(req) {
    const c = await contaDe(req);
    if (!c) throw new Erro(401, 'Entre na sua conta.');
    return c;
  }
  async function exigirAdmin(req) {
    const c = await exigir(req);
    if (c.admin !== 1) throw new Erro(403, 'Só o administrador vê esta página.');
    return c;
  }
  const publica = (c) => ({ id: c.id, usuario: c.usuario, admin: c.admin === 1 });
  const temAdmin = () => !!um('SELECT 1 AS x FROM conta WHERE admin = 1');
  const dadosDe = (c) => (c.dados ? JSON.parse(c.dados) : vazio());

  const ROTAS = {
    'GET /contas/eu': async ({ req }) => {
      const c = await contaDe(req);
      if (c) sql('UPDATE conta SET visto = ? WHERE id = ?', agora(), c.id);
      return responder({ conta: c && publica(c), admin_livre: !!c && codigoValido && !temAdmin() });
    },

    'POST /contas/criar': async ({ corpo, ip }) => {
      const usuario = lerUsuario(corpo.usuario), chave = lerChave(corpo.chave);
      if (corpo.termo !== TERMO) throw new Erro(400, 'É preciso aceitar o aviso para criar a conta.');
      limitar(`criar:${ip}`, 20, 3_600_000);
      const id = sorteio(8), sal = sorteio(16), senha = await resumo(sal + chave), t = agora();
      if (um('SELECT 1 AS x FROM conta WHERE usuario = ?', usuario)) throw new Erro(409, 'Este usuário já existe. Escolha outro.');
      sql('INSERT INTO conta (id, usuario, sal, senha, termo, aceito_em, criado, visto) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        id, usuario, sal, senha, TERMO, t, t, t);
      return responder({ conta: { id, usuario, admin: false } }, 201, await abrirSessao(id));
    },

    'POST /contas/entrar': async ({ corpo, ip }) => {
      const usuario = lerUsuario(corpo.usuario), chave = lerChave(corpo.chave);
      limitarSenha(ip, usuario);
      const c = um('SELECT * FROM conta WHERE usuario = ?', usuario);
      const certo = await mesmo(await resumo((c?.sal ?? '') + chave), c?.senha ?? '');
      if (!c || !certo) throw new Erro(401, 'Usuário ou senha incorretos.');
      sql('DELETE FROM tentativa WHERE chave = ?', `iu:${ip}:${usuario}`);
      return responder({ conta: publica(c) }, 200, await abrirSessao(c.id));
    },

    'POST /contas/sair': async ({ req }) => {
      const token = await tokenDe(req);
      if (token) sql('DELETE FROM sessao WHERE token = ?', token);
      return responder({ ok: true }, 200, biscoito('', 0));
    },

    /** Com o código que o administrador gerou; a conta dele usa o CODIGO_ADMIN. */
    'POST /contas/nova-senha': async ({ corpo, ip }) => {
      const usuario = lerUsuario(corpo.usuario), chave = lerChave(corpo.chave);
      limitarSenha(ip, usuario);
      const codigo = String(corpo.codigo ?? '').trim();
      const c = um('SELECT * FROM conta WHERE usuario = ?', usuario);
      const peloCodigo = !!c?.codigo && c.codigo_ate > agora() && await mesmo(await resumo(codigo.toLowerCase()), c.codigo);
      const peloAdmin = c?.admin === 1 && codigoValido && await mesmo(codigo, codigoAdmin);
      if (!peloCodigo && !peloAdmin) throw new Erro(401, 'Código inválido ou vencido.');
      const sal = sorteio(16), senha = await resumo(sal + chave);
      sql('UPDATE conta SET sal = ?, senha = ?, codigo = NULL, codigo_ate = NULL WHERE id = ?', sal, senha, c.id);
      sql('DELETE FROM sessao WHERE conta = ?', c.id);
      return responder({ conta: publica(c) }, 200, await abrirSessao(c.id));
    },

    'GET /contas/dados': async ({ req, url }) => {
      const c = await exigir(req);
      if (url.searchParams.get('rev') === String(c.rev)) return responder({ rev: c.rev, igual: true });
      return responder({ rev: c.rev, dados: dadosDe(c) });
    },

    /** Só grava em cima da revisão que o aparelho conhece; senão devolve a atual para ele juntar. */
    'PUT /contas/dados': async ({ req, corpo }) => {
      const c = await exigir(req);
      const dados = limpar(corpo.dados);
      if (!cabe(dados)) throw new Erro(413, 'A conta passou do limite de jogos guardados.');
      if (corpo.rev !== c.rev) return responder({ rev: c.rev, dados: dadosDe(c) }, 409);
      const n = contar(dados);
      sql('UPDATE conta SET rev = rev + 1, dados = ?, n_caderno = ?, n_salvos = ?, visto = ? WHERE id = ?',
        JSON.stringify(dados), n.caderno, n.salvos, agora(), c.id);
      return responder({ rev: c.rev + 1 });
    },

    'POST /contas/excluir': async ({ req, corpo, ip }) => {
      const c = await exigir(req);
      const chave = lerChave(corpo.chave);
      limitarSenha(ip, c.usuario);
      if (!await mesmo(await resumo(c.sal + chave), c.senha)) throw new Erro(401, 'Senha incorreta.');
      sql('DELETE FROM sessao WHERE conta = ?', c.id);
      sql('DELETE FROM conta WHERE id = ?', c.id);
      return responder({ ok: true }, 200, biscoito('', 0));
    },

    /** Uma vez só: quem tem o segredo do painel da Cloudflare vira o administrador. */
    'POST /contas/ser-admin': async ({ req, corpo, ip }) => {
      const c = await exigir(req);
      limitar(`admin:${ip}`, 5, 900_000);
      limitar('admin', 50, 900_000);
      const certo = codigoValido && await mesmo(String(corpo.codigo ?? '').trim(), codigoAdmin);
      if (!certo) throw new Erro(403, 'Código incorreto.');
      if (temAdmin()) throw new Erro(409, 'O app já tem um administrador.');
      sql('UPDATE conta SET admin = 1 WHERE id = ?', c.id);
      return responder({ conta: { ...publica(c), admin: true } });
    },

    'GET /contas/admin/usuarios': async ({ req }) => {
      await exigirAdmin(req);
      return responder({ usuarios: sql(`SELECT id, usuario, admin, criado, visto, n_caderno AS caderno, n_salvos AS salvos
        FROM conta ORDER BY visto DESC`) });
    },
    'GET /contas/admin/dados': async ({ req, url }) => {
      await exigirAdmin(req);
      const c = um('SELECT * FROM conta WHERE id = ?', url.searchParams.get('id') || '');
      if (!c) throw new Erro(404, 'Conta não encontrada.');
      return responder({ usuario: c.usuario, dados: dadosDe(c) });
    },
    /** Os jogos de todos juntos: dezenas mais escolhidas e jogos iguais entre pessoas. */
    'GET /contas/admin/cruzado': async ({ req }) => {
      await exigirAdmin(req);
      const dezenas = Array(60).fill(0), porJogo = new Map();
      let total = 0, marcadas = 0;
      for (const { id } of sql('SELECT id FROM conta ORDER BY usuario')) {
        const c = um('SELECT usuario, dados FROM conta WHERE id = ?', id);
        const d = dadosDe(c);
        // O mesmo jogo salvo e anotado pela mesma pessoa conta uma vez.
        const dela = new Set([...d.salvos.colecoes.flatMap((x) => x.jogos), ...d.caderno].map((j) => j.dezenas.join('-')));
        for (const k of dela) {
          total++;
          for (const n of k.split('-')) { dezenas[n - 1]++; marcadas++; }
          porJogo.set(k, [...(porJogo.get(k) || []), c.usuario]);
        }
      }
      const repetidos = [...porJogo].filter(([, quem]) => quem.length > 1).sort((a, b) => b[1].length - a[1].length)
        .slice(0, 100).map(([k, usuarios]) => ({ dezenas: k.split('-').map(Number), usuarios }));
      return responder({ jogos: total, diferentes: porJogo.size, media: marcadas / 60, dezenas, repetidos });
    },
    'POST /contas/admin/codigo': async ({ req, corpo }) => {
      await exigirAdmin(req);
      const codigo = sorteio(6), guardado = await resumo(codigo);
      const c = um('SELECT id, usuario FROM conta WHERE id = ?', String(corpo.id ?? ''));
      if (!c) throw new Erro(404, 'Conta não encontrada.');
      sql('UPDATE conta SET codigo = ?, codigo_ate = ? WHERE id = ?', guardado, agora() + CODIGO, c.id);
      return responder({ usuario: c.usuario, codigo });
    },
  };

  return async function atender(req) {
    const url = new URL(req.url);
    try {
      const rota = ROTAS[`${req.method} ${url.pathname}`];
      if (!rota) throw new Erro(404, 'Não encontrado.');
      let corpo = {};
      if (req.method !== 'GET') {
        // Outro site não consegue agir em nome de quem está com a sessão aberta.
        if (req.headers.get('origin') !== url.origin) throw new Erro(403, 'Pedido recusado.');
        if (!(req.headers.get('content-type') || '').startsWith('application/json')) throw new Erro(415, 'Envie JSON.');
        const texto = await req.text();
        if (texto.length > MAX_CORPO) throw new Erro(413, 'A conta passou do limite de jogos guardados.');
        try { corpo = JSON.parse(texto); } catch { throw new Erro(400, 'JSON inválido.'); }
        if (!corpo || typeof corpo !== 'object') throw new Erro(400, 'JSON inválido.');
      }
      return await rota({ req, url, corpo, ip: req.headers.get('cf-connecting-ip') || 'local' });
    } catch (err) {
      if (err instanceof Erro) return responder({ erro: err.message }, err.status);
      console.error('contas', err?.stack || err);
      return responder({ erro: 'O servidor falhou. Tente de novo.' }, 500);
    }
  };
}
