// Camada única de cálculo do app.
//
// As telas só chamam motor.get('/api/...') e motor.post('/api/...', corpo).
// Por trás há dois caminhos, com as MESMAS rotas e respostas:
//   * "servidor": o app aberto pelo `python run.py web` (PC) fala com a API FastAPI.
//   * "aparelho": o site estático (Cloudflare Pages) roda o mesmo código Python
//     dentro do celular, com o Pyodide num Web Worker (motor-worker.js).
// Para forçar o modo do aparelho num PC: acrescente ?motor=aparelho ao endereço.

import { CAIXA, RESERVA, buscar, guardados, dispensar, paraTela } from './resultados.js';

const ouvintes = new Set();
let resolverModo;
const modoDefinido = new Promise((r) => { resolverModo = r; });
let worker = null;
let seq = 0;
const pendentes = new Map();
let ligado = false;
let estado = { modo: null, pronto: false, texto: 'Iniciando…', frac: 0, erro: null };

function avisarOuvintes(parcial) {
  estado = { ...estado, ...parcial };
  ouvintes.forEach((f) => f(estado));
}

async function temServidor() {
  if (new URLSearchParams(location.search).get('motor') === 'aparelho') return false;
  const ctrl = new AbortController();
  const tm = setTimeout(() => ctrl.abort(), 2500);
  try {
    const r = await fetch('/api/saude', { cache: 'no-store', signal: ctrl.signal });
    if (!r.ok) return false;
    const j = await r.json();
    return j?.ok === true;
  } catch {
    return false;
  } finally {
    clearTimeout(tm);
  }
}

/** Na primeira visita, espera o service worker assumir a página: só assim o download
 *  do motor fica guardado e o app abre sem internet já na segunda vez. */
async function esperarServiceWorker(limite = 6000) {
  const sw = navigator.serviceWorker;
  if (!sw || sw.controller) return;
  await new Promise((resolve) => {
    const tm = setTimeout(resolve, limite);
    sw.addEventListener('controllerchange', () => { clearTimeout(tm); resolve(); }, { once: true });
  });
}

function iniciarWorker() {
  return new Promise((resolve, reject) => {
    worker = new Worker(new URL('motor-worker.js', import.meta.url), { type: 'module' });
    worker.addEventListener('message', (ev) => {
      const m = ev.data || {};
      if (m.tipo === 'progresso') avisarOuvintes({ texto: m.texto, frac: m.frac ?? estado.frac });
      else if (m.tipo === 'pronto') { avisarOuvintes({ pronto: true, texto: 'Pronto', frac: 1, versao: m.versao }); resolve(); }
      else if (m.tipo === 'falhou') { avisarOuvintes({ erro: m.erro, texto: 'O motor não iniciou' }); reject(new Error(m.erro)); }
      else if (m.tipo === 'resposta') {
        const p = pendentes.get(m.id);
        if (p) { pendentes.delete(m.id); p.resolve({ status: m.status, texto: m.texto }); }
      }
    });
    worker.addEventListener('error', (ev) => {
      const erro = ev.message || 'erro no motor do aparelho';
      avisarOuvintes({ erro });
      pendentes.forEach((p) => p.reject(new Error(erro)));
      pendentes.clear();
      reject(new Error(erro));
    });
  });
}

/** Descobre o modo já; não baixa nada. */
(async () => {
  if (await temServidor()) {
    avisarOuvintes({ modo: 'servidor', pronto: true, texto: 'Servidor local', frac: 1 });
    resolverModo('servidor');
  } else resolverModo('aparelho');
})();

/** Liga o motor na primeira vez que alguém precisa dele. Quem só abre o link de um bolão
 *  não baixa os 33 MB. */
let iniciar = null;
function ligar() {
  if (!iniciar) {
    iniciar = subir();
    iniciar.catch(() => { /* o erro fica em estado.erro e aparece nas telas */ });
  }
  return iniciar;
}

async function subir() {
  if (await modoDefinido === 'servidor') return;
  ligado = true;
  avisarOuvintes({ modo: 'aparelho', texto: 'Preparando o motor no aparelho…', frac: 0.02 });
  await esperarServiceWorker();
  await iniciarWorker();
  // O banco vem da versão publicada: recoloca o que o aparelho já tinha buscado.
  const lista = guardados();
  if (lista.length) await aplicar(lista).catch(() => { /* segue com o banco da versão */ });
}

function erroDaResposta(status, corpo) {
  let msg = `erro ${status}`;
  const d = corpo?.detail;
  if (typeof d === 'string') msg = d;
  else if (Array.isArray(d)) msg = d.map((x) => x.msg || JSON.stringify(x)).join('; ');
  const err = new Error(msg);
  err.status = status;
  return err;
}

function chamarWorker(metodo, caminho, corpo) {
  const id = ++seq;
  return new Promise((resolve, reject) => {
    pendentes.set(id, { resolve, reject });
    worker.postMessage({ tipo: 'chamar', id, metodo, caminho,
      corpo: corpo === undefined ? null : JSON.stringify(corpo) });
  });
}

/** Grava no banco do aparelho os resultados que o navegador buscou. */
async function aplicar(resultados) {
  const { status, texto } = await chamarWorker('POST', '/api/resultados/aplicar', { resultados });
  const r = JSON.parse(texto);
  if (status >= 400) throw erroDaResposta(status, r);
  dispensar(r.dispensados);
  return r;
}

async function chamar(metodo, caminho, corpo) {
  await ligar();
  let status, texto;
  if (estado.modo === 'servidor') {
    const r = await fetch(caminho, {
      method: metodo,
      headers: corpo === undefined ? {} : { 'Content-Type': 'application/json' },
      body: corpo === undefined ? undefined : JSON.stringify(corpo),
    });
    status = r.status;
    texto = await r.text();
  } else {
    ({ status, texto } = await chamarWorker(metodo, caminho, corpo));
  }
  let dados = null;
  try { dados = texto ? JSON.parse(texto) : null; } catch { dados = { detail: texto }; }
  if (status >= 400) throw erroDaResposta(status, dados);
  return dados;
}

export const motor = {
  get: (caminho) => chamar('GET', caminho),
  post: (caminho, corpo) => chamar('POST', caminho, corpo ?? {}),
  ligar,
  modo: modoDefinido,
  ultimoDaVersao: async () => (await daVersao())?.numero ?? null,
  /** Com o motor desligado não faz nada: ele lê os guardados quando ligar. */
  aplicarResultados: async (lista) => { if (!ligado) return null; await ligar(); return aplicar(lista); },
  estado: () => estado,
  /** Recebe o estado (modo, pronto, texto, frac, erro) a cada mudança. */
  ouvir(f) { ouvintes.add(f); f(estado); return () => ouvintes.delete(f); },
};

/** Último concurso que veio com a versão publicada (motor/inicio.json); null no servidor. */
let versao = null;
function daVersao() {
  versao ??= (async () => {
    if (await modoDefinido === 'servidor') return null;
    try {
      const r = await fetch(new URL('motor/inicio.json', import.meta.url));
      const j = r.ok ? await r.json() : null;
      return j?.resultado?.numero ? j.resultado : null;
    } catch { return null; }
  })();
  return versao;
}

/** Último concurso sem esperar o motor: o da versão publicada ou um mais novo que o
 *  aparelho já buscou. */
let rapido = null;
export function ultimoResultado() {
  rapido ??= (async () => {
    const base = await daVersao();
    if (!base) return getMemo('/api/resultado');
    const meu = guardados().at(-1);
    return meu && meu.numero >= base.numero ? paraTela(meu) : base;
  })();
  rapido.catch(() => { rapido = null; });
  return rapido;
}

/** Resultado do concurso, sem ligar o motor: aparelho, versão publicada, servidor, Caixa e reserva. */
export async function resultadoDo(n) {
  if (await motor.modo === 'servidor') {
    try { return await motor.get(`/api/resultado?numero=${n}`); } catch (err) { if (err.status === 404) return null; throw err; }
  }
  const guardado = guardados().find((x) => x.numero === n);
  if (guardado?.rateio.length) return guardado;
  const u = await ultimoResultado().catch(() => null);
  if (u?.numero === n && u.rateio?.length) return u;
  if (u && n > u.numero + 1) return null;
  for (const fonte of [CAIXA, RESERVA]) {
    try {
      const topo = await buscar(fonte);
      if (topo.numero < n) return null;
      return topo.numero === n ? topo : await buscar(fonte, n);
    } catch { /* tenta a próxima */ }
  }
  if (guardado) return guardado;
  if (u && u.numero < n) return null;
  throw new Error('sem resultado');
}

/** Chegou resultado novo: o que dependia do banco precisa ser pedido de novo. */
export function esquecerRespostas() {
  rapido = null;
  memo.clear();
}

// Respostas que só dependem do banco: guardadas enquanto o app está aberto.
const memo = new Map();
export function getMemo(caminho) {
  if (!memo.has(caminho)) {
    const p = motor.get(caminho);
    memo.set(caminho, p);
    p.catch(() => memo.delete(caminho));
  }
  return memo.get(caminho);
}
