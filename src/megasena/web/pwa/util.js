// Utilidades de tela: escapar texto, formatar números e montar bolas.

export const PRIMOS = new Set([2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59]);
export const MESES = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho',
  'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'];

const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
/** Escapa qualquer texto antes de ir para o HTML. */
export const e = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ESC[c]);

export const pad = (n) => String(n).padStart(2, '0');
export const fmt = (n, casas = 0) => Number(n ?? 0).toLocaleString('pt-BR',
  { minimumFractionDigits: casas, maximumFractionDigits: casas });
export const reais = (v) => Number(v ?? 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
export const pct = (v, casas = 1) => `${fmt(v * 100, casas)}%`;
export const dataBR = (iso) => {
  if (!iso) return '';
  const [a, m, d] = String(iso).slice(0, 10).split('-');
  return `${d}/${m}/${a}`;
};

/** Classe de cor da dezena: primo âmbar, par azul, ímpar vermelho. */
export const tipo = (n) => (PRIMOS.has(n) ? 't-pr' : n % 2 ? 't-im' : 't-pa');
export const nomeTipo = (n) => (PRIMOS.has(n) ? 'primo' : n % 2 ? 'ímpar' : 'par');

export function bola(n, tam = '', extra = '') {
  return `<span class="bola ${tam} ${tipo(n)} ${extra}" aria-label="${n}">${pad(n)}</span>`;
}
export function bolas(lista, tam = 'p', classe = 'esq') {
  return `<div class="bolas ${classe}">${lista.map((n) => bola(n, tam)).join('')}</div>`;
}

/** Valor estimado de prêmio por extenso curto (R$ 1 bilhão, R$ 45 milhões). */
export function reaisCurto(v) {
  if (!v) return '—';
  if (v >= 1e9) return `R$ ${fmt(v / 1e9, v % 1e9 ? 1 : 0)} ${v >= 2e9 ? 'bilhões' : 'bilhão'}`;
  if (v >= 1e6) return `R$ ${fmt(v / 1e6, v % 1e6 && v < 1e7 ? 1 : 0)} milhões`;
  return reais(v);
}

export function carregando(texto = 'Calculando…') {
  return `<p class="carregando" role="status">${e(texto)}</p>`;
}

let avisoTm;
/** Mensagem curta no rodapé (substitui alert()). */
export function avisar(texto, ms = 3200) {
  let el = document.getElementById('aviso');
  if (!el) {
    el = document.createElement('div');
    el.id = 'aviso';
    el.className = 'aviso';
    el.setAttribute('role', 'status');
    document.body.appendChild(el);
  }
  el.textContent = texto;
  el.hidden = false;
  el.style.animation = 'none';
  void el.offsetWidth;
  el.style.animation = '';
  clearTimeout(avisoTm);
  avisoTm = setTimeout(() => { el.hidden = true; }, ms);
}

/** Lê uma lista de dezenas de um texto ("4 12 25-34, 35"). */
export function lerDezenas(texto) {
  const nums = String(texto).split(/[^0-9]+/).filter(Boolean).map(Number);
  return [...new Set(nums.filter((n) => n >= 1 && n <= 60))].sort((a, b) => a - b);
}

export function baixar(nome, conteudo, tipoMime = 'text/plain') {
  const url = URL.createObjectURL(new Blob([conteudo], { type: `${tipoMime};charset=utf-8` }));
  const a = Object.assign(document.createElement('a'), { href: url, download: nome });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Endereço do app sem a tela atual, para mandar a outra pessoa. */
export const enderecoDoApp = () => new URL('./', location.href.split('#')[0].split('?')[0]).href;

const ENDERECO_PUBLICO = 'https://mega-anylises-app.mega-anylises-appworkersdev.workers.dev/';
/** Como enderecoDoApp, mas serve para outra pessoa: o endereço do PC (localhost ou da rede
 *  de casa) só abre ali, então vai o do app publicado. */
export const enderecoParaOutros = () => (location.protocol === 'https:' ? enderecoDoApp() : ENDERECO_PUBLICO);

/** Abre o menu de compartilhar do celular; sem ele, copia o texto com o link. */
export async function compartilhar(texto, url = enderecoDoApp()) {
  if (navigator.share) {
    try { await navigator.share({ title: 'Mega-Sena: análise e simulação', text: texto, url }); return; } catch (err) {
      if (err.name === 'AbortError') return;
    }
  }
  try {
    await navigator.clipboard.writeText(`${texto}\n${url}`);
    avisar('Copiado. Cole na conversa.');
  } catch {
    avisar(`Copie o endereço: ${url}`, 8000);
  }
}

export function escolherArquivo(aceita = '.csv,.json,text/csv,application/json') {
  return new Promise((resolve) => {
    const inp = Object.assign(document.createElement('input'), { type: 'file', accept: aceita });
    inp.addEventListener('change', async () => {
      const f = inp.files?.[0];
      resolve(f ? await f.text() : null);
    });
    inp.click();
  });
}

export const reduzMovimento = () => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
