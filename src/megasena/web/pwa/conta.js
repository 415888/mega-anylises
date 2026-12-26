// A conta da pessoa: entrar, sair e manter Caderno e Salvos iguais no aparelho e no servidor.
// O app continua funcionando sem internet e sem conta; a sincronização corre por trás.
import { contaAtual, guardado } from './local.js';
import { fundir, iguais, limpar, vazio } from './dados-conta.js';

const VOLTAS = 600_000;
let situacao = { ligado: null, expirou: false, adminLivre: false, erro: null, em: null, enviando: false };

export class ErroConta extends Error {
  constructor(status, texto) { super(texto); this.status = status; }
}

async function pedir(metodo, rota, corpo) {
  let r;
  try {
    r = await fetch(new URL(`contas/${rota}`, location.href.split(/[?#]/)[0]), {
      method: metodo, credentials: 'same-origin', cache: 'no-store',
      ...(corpo ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) } : {}),
    });
  } catch { throw new ErroConta(0, 'Sem conexão com o servidor.'); }
  const json = (r.headers.get('content-type') || '').includes('application/json') ? await r.json().catch(() => null) : null;
  // O app no PC (run.py web) não tem /contas/: só o publicado na Cloudflare tem.
  if (!json || (r.status === 404 && !json.erro)) throw new ErroConta(404, 'As contas só funcionam no app publicado na internet.');
  if (!r.ok && r.status !== 409) throw new ErroConta(r.status, json.erro || 'O servidor recusou o pedido.');
  if (r.status === 409 && json.erro) throw new ErroConta(409, json.erro);
  return { status: r.status, ...json };
}

/** Estica a senha no aparelho: o servidor nunca a recebe, e adivinhar a partir do banco fica caro. */
async function esticar(usuario, senha) {
  const t = new TextEncoder();
  const base = await crypto.subtle.importKey('raw', t.encode(senha.normalize('NFKC')), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits(
    { name: 'PBKDF2', hash: 'SHA-256', salt: t.encode(`mega-sena/contas/v1/${usuario.trim().toLowerCase()}`), iterations: VOLTAS }, base, 256);
  return [...new Uint8Array(bits)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

const avisarTelas = (nome) => window.dispatchEvent(new CustomEvent(nome));
function mudar(parcial) { situacao = { ...situacao, ...parcial }; avisarTelas('ms:situacao-conta'); }

function abrir(c) {
  const antes = contaAtual();
  if (antes && antes.id !== c.id && !pendente(antes.id)) guardado.apagar(antes.id);
  guardado.trocarConta(c);
  mudar({ expirou: false, erro: null });
  avisarTelas('ms:conta');
}

const local = (id) => limpar(guardado.ler(id));
const pendente = (id) => !iguais(local(id), guardado.sync(id)?.base ?? vazio());

// ---------------------------------------------------------------- sincronização
let emCurso = null, deNovo = false, relogio = null;

/** Leva e traz o que mudou. Nunca lança erro: ele fica em `situacao.erro`. */
export function sincronizar() {
  clearTimeout(relogio);
  if (emCurso) { deNovo = true; return emCurso; }
  emCurso = (async () => {
    do { deNovo = false; await umaVolta(); } while (deNovo);
  })().finally(() => { emCurso = null; });
  return emCurso;
}

async function umaVolta() {
  const c = contaAtual();
  if (!c) return;
  const mesma = () => contaAtual()?.id === c.id;   // a pessoa pode sair no meio do caminho
  mudar({ enviando: true });
  try {
    for (let i = 0; i < 5; i++) {
      const s = guardado.sync(c.id) || { rev: -1, base: vazio() };
      const r = await pedir('GET', `dados?rev=${s.rev}`);
      if (!mesma()) return;
      const la = r.igual ? s.base : r.dados;
      const aqui = local(c.id);
      const final = fundir(s.base, aqui, la);
      if (!iguais(final, aqui)) { guardado.gravar(c.id, final); avisarTelas('ms:dados'); }
      guardado.gravarSync(c.id, { rev: r.rev, base: la });
      if (iguais(final, la)) { mudar({ enviando: false, erro: null, expirou: false, em: new Date() }); return; }
      const p = await pedir('PUT', 'dados', { rev: r.rev, dados: final });
      if (!mesma()) return;
      if (p.status === 409) continue;               // outro aparelho gravou antes: junta de novo
      guardado.gravarSync(c.id, { rev: p.rev, base: final });
      mudar({ enviando: false, erro: null, expirou: false, em: new Date() });
      return;
    }
    throw new ErroConta(409, 'Outro aparelho está gravando ao mesmo tempo. Tente de novo.');
  } catch (err) {
    mudar({ enviando: false, erro: err.message, ...(err.status === 401 ? { expirou: true } : {}) });
  }
}

// ---------------------------------------------------------------- ações das telas
export const conta = {
  atual: contaAtual,
  situacao: () => situacao,
  pendente: () => { const c = contaAtual(); return !!c && pendente(c.id); },

  ligar() {
    this.conferir();
    window.addEventListener('ms:mudou', () => { clearTimeout(relogio); relogio = setTimeout(sincronizar, 1200); });
    window.addEventListener('online', sincronizar);
    document.addEventListener('visibilitychange', () => { if (contaAtual()) sincronizar(); });
    // Entrou ou saiu em outra aba: esta não pode continuar mostrando a conta anterior.
    window.addEventListener('storage', (ev) => { if (ev.key === 'ms.conta.v1') location.reload(); });
  },
  async conferir() {
    try {
      const r = await pedir('GET', 'eu');
      const c = contaAtual();
      mudar({ ligado: true, adminLivre: r.admin_livre, expirou: !!c && r.conta?.id !== c.id });
      if (c && r.conta?.id === c.id) {
        if (!iguais(c, r.conta)) abrir(r.conta);
        await sincronizar();
      }
    } catch (err) { mudar({ ligado: err.status === 404 ? false : null }); }
  },
  async entrar(usuario, senha) {
    abrir((await pedir('POST', 'entrar', { usuario, chave: await esticar(usuario, senha) })).conta);
    await this.conferir();
  },
  async criar(usuario, senha, termo) {
    abrir((await pedir('POST', 'criar', { usuario, chave: await esticar(usuario, senha), termo })).conta);
    await this.conferir();
  },
  async novaSenha(usuario, codigo, senha) {
    abrir((await pedir('POST', 'nova-senha', { usuario, codigo, chave: await esticar(usuario, senha) })).conta);
    await this.conferir();
  },
  async serAdmin(codigo) { abrir((await pedir('POST', 'ser-admin', { codigo })).conta); mudar({ adminLivre: false }); },

  /** Tira os jogos da conta deste aparelho; eles continuam no servidor. */
  async sair() {
    const c = contaAtual();
    await pedir('POST', 'sair', {}).catch((err) => { if (err.status !== 401) throw err; });
    fechar(c.id);
  },
  async excluir(senha) {
    const c = contaAtual();
    await pedir('POST', 'excluir', { chave: await esticar(c.usuario, senha) });
    fechar(c.id);
  },

  /** Jogos anotados neste aparelho antes de entrar. */
  doAparelho: () => limpar(guardado.ler(null)),
  /** Passa esses jogos para a conta. Só os tira do aparelho depois que o servidor gravou. */
  async trazer() {
    const c = contaAtual();
    guardado.gravar(c.id, fundir(vazio(), this.doAparelho(), local(c.id)));
    avisarTelas('ms:dados');
    await sincronizar();
    if (contaAtual()?.id !== c.id || pendente(c.id)) throw new ErroConta(0, situacao.erro || 'Não consegui gravar na conta.');
    guardado.apagar(null);
  },

  /** Faixa de popularidade de cada dezena, ou null (sem conta, sem internet ou com pouca gente). */
  async popularidade() {
    if (!contaAtual()) return null;
    return pedir('GET', 'gosto').then((r) => r.faixas, () => null);
  },

  autenticador: (codigo) => pedir('POST', 'admin/autenticador', { codigo }),
  abrirPainel: (codigo) => pedir('POST', 'admin/abrir', { codigo }),
  fecharPainel: () => pedir('POST', 'admin/fechar', {}),
  usuarios: () => pedir('GET', 'admin/usuarios'),
  cruzado: () => pedir('GET', 'admin/cruzado'),
  dadosDe: (id) => pedir('GET', `admin/dados?id=${encodeURIComponent(id)}`),
  gerarCodigo: (id) => pedir('POST', 'admin/codigo', { id }),
};

function fechar(id) {
  guardado.trocarConta(null);
  guardado.apagar(id);
  mudar({ expirou: false, erro: null, adminLivre: false });
  avisarTelas('ms:conta');
}
