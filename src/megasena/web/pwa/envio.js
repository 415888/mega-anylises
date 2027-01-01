// Manda uma cópia do Caderno e dos Salvos para o banco do app na Cloudflare, sem login.
// Cada aparelho se identifica por um código sorteado aqui, que não diz quem é a pessoa. A tela
// de Privacidade diz quem vê os jogos, e o botão dela para o envio e apaga o que já foi.
import { tudo } from './local.js';
import { codigoCurto, limpar, limparNome } from './dados-envio.js';

const K = 'ms.envio.v1', K_ADMIN = 'ms.admin.v1';
// { chave, nome ('' = pulou; sem o campo = falta perguntar), desligado, apagar: falta apagar no banco, pendente }
const ler = () => { try { return JSON.parse(localStorage.getItem(K)) || {}; } catch { return {}; } };
const gravar = (parte) => { localStorage.setItem(K, JSON.stringify({ ...ler(), ...parte })); };

let ligado = false;      // só o app publicado tem o banco; o do PC (run.py web) não
let mudancas = 0, relogio = null, emCurso = null;

export class ErroEnvio extends Error {
  constructor(status, texto) { super(texto); this.status = status; }
}

export async function pedir(metodo, rota, corpo, chave) {
  let r;
  try {
    r = await fetch(new URL(`contas/${rota}`, location.href.split(/[?#]/)[0]), {
      method: metodo, credentials: 'same-origin', cache: 'no-store',
      headers: { ...(chave ? { 'X-Aparelho': chave } : {}), ...(metodo !== 'GET' ? { 'Content-Type': 'application/json' } : {}) },
      ...(metodo !== 'GET' ? { body: JSON.stringify(corpo || {}) } : {}),
    });
  } catch { throw new ErroEnvio(0, 'Sem conexão com o servidor.'); }
  const json = (r.headers.get('content-type') || '').includes('application/json') ? await r.json().catch(() => null) : null;
  if (!json) throw new ErroEnvio(404, 'O banco só funciona no app publicado na internet.');
  if (!r.ok) throw new ErroEnvio(r.status, json.erro || 'O servidor recusou o pedido.');
  return json;
}

function chaveDoAparelho() {
  const s = ler();
  if (s.chave) return s.chave;
  const chave = [...crypto.getRandomValues(new Uint8Array(32))].map((b) => b.toString(16).padStart(2, '0')).join('');
  gravar({ chave });
  return chave;
}

/** Leva o que mudou. Sem internet, fica pendente e tenta de novo depois. */
function enviar() {
  clearTimeout(relogio);
  if (emCurso) return emCurso.then(enviar);
  const s = ler();
  if (!ligado || (!s.apagar && (s.desligado || !s.pendente))) return Promise.resolve();
  const n = mudancas;
  emCurso = (async () => {
    try {
      if (s.apagar) {
        await pedir('DELETE', 'jogos', null, chaveDoAparelho());
        gravar({ apagar: false, chave: null });   // se religar, começa como um aparelho novo
      } else {
        await pedir('PUT', 'jogos', { dados: limpar(tudo()), ...(s.nome === undefined ? {} : { nome: s.nome }) }, chaveDoAparelho());
        if (n === mudancas) gravar({ pendente: false });
      }
    } catch { /* fica para a próxima vez que abrir, voltar ao app ou a internet voltar */ }
  })().finally(() => { emCurso = null; });
  return emCurso;
}

const temJogos = () => { const t = tudo(); return t.caderno.length > 0 || t.salvos.colecoes.some((c) => c.jogos.length); };

export const envio = {
  estado: () => { const s = ler(); return { ligado, desligado: !!s.desligado }; },

  async ligar() {
    window.addEventListener('ms:mudou', () => {
      mudancas++;
      gravar({ pendente: true });
      clearTimeout(relogio);
      relogio = setTimeout(enviar, 1500);
    });
    window.addEventListener('online', enviar);
    document.addEventListener('visibilitychange', enviar);
    const s = ler();
    try {
      const r = await pedir('GET', 'estado', null, s.desligado ? null : s.chave);
      ligado = r.ligado === true;
      if (r.reenviar) gravar({ pendente: true });
    } catch { return; }
    if (ler().pendente === undefined && temJogos()) gravar({ pendente: true });
    window.dispatchEvent(new CustomEvent('ms:envio'));   // a tela aberta pode mostrar o botão
    await enviar();
  },
  desligar() { gravar({ desligado: true, apagar: true, pendente: false }); return enviar(); },
  religar() { gravar({ desligado: false, apagar: false, pendente: true }); return enviar(); },
  /** Texto do botão que liga e desliga, em Privacidade. */
  botao() {
    const s = this.estado();
    return s.ligado ? `<button type="button" class="chip" data-acao="envio">${s.desligado ? 'Mostrar meus jogos ao administrador' : 'Não mostrar meus jogos ao administrador'}</button>` : '';
  },
  /** Já há jogo para o administrador ver e a pessoa ainda não disse o nome nem pulou? */
  faltaNome() { const s = ler(); return ligado && !s.desligado && s.nome === undefined && temJogos(); },
  nome: () => ler().nome,
  definirNome(v) {
    const nome = limparNome(v), s = ler();
    if (nome === s.nome) return;
    mudancas++;
    gravar({ nome, ...(s.desligado || !(s.chave || temJogos()) ? {} : { pendente: true }) });
    enviar();
  },
  /** O código que o administrador vê ao aceitar este aparelho, ou '' se ele não envia nada. */
  async codigo() {
    const s = ler();
    if (!ligado || s.desligado || !(s.chave || temJogos())) return '';
    const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(chaveDoAparelho()));
    return codigoCurto([...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join(''));
  },
  trocar() { return this.estado().desligado ? this.religar() : this.desligar(); },
  /** O pedido de apagar já chegou ao banco? */
  apagado: () => !ler().apagar,

  /** Faixa de popularidade de cada dezena, ou null (sem envio, sem internet ou com pouca gente). */
  async popularidade() {
    const s = ler();
    if (!ligado || s.desligado || !s.chave) return null;
    return pedir('GET', 'gosto', null, s.chave).then((r) => r.faixas, () => null);
  },
};

/** Painel do administrador. */
export const painel = {
  autenticador: (codigo) => pedir('POST', 'admin/autenticador', { codigo }),
  async abrir(codigo, seis) {
    await pedir('POST', 'admin/abrir', { codigo, seis });
    try { localStorage.setItem(K_ADMIN, '1'); } catch { /* sem armazenamento, o atalho não aparece */ }
  },
  /** O painel já foi aberto neste aparelho? Só decide se o atalho aparece no menu. */
  jaAbriu() { try { return localStorage.getItem(K_ADMIN) === '1'; } catch { return false; } },
  fechar: () => pedir('POST', 'admin/fechar'),
  usuarios: () => pedir('GET', 'admin/usuarios'),
  cruzado: () => pedir('GET', 'admin/cruzado'),
  aceitar: (numero, aceito) => pedir('POST', 'admin/aceite', { numero, aceito }),
  resetar: (confirmar) => pedir('POST', 'admin/resetar', { confirmar }),
  apelido: (numero, nome) => pedir('POST', 'admin/apelido', { numero, nome }),
  competicao: (filtros) => pedir('GET', `admin/competicao?${new URLSearchParams(filtros)}`),
  dadosDe: (numero) => pedir('GET', `admin/dados?numero=${numero}`),
};
