// Camada única de cálculo do app.
//
// As telas só chamam motor.get('/api/...') e motor.post('/api/...', corpo).
// Por trás há dois caminhos, com as MESMAS rotas e respostas:
//   * "servidor": o app aberto pelo `python run.py web` (PC) fala com a API FastAPI.
//   * "aparelho": o site estático (Cloudflare Pages) roda o mesmo código Python
//     dentro do celular, com o Pyodide num Web Worker (motor-worker.js).
// Para forçar o modo do aparelho num PC: acrescente ?motor=aparelho ao endereço.

const ouvintes = new Set();
let worker = null;
let seq = 0;
const pendentes = new Map();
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

const iniciar = (async () => {
  if (await temServidor()) {
    avisarOuvintes({ modo: 'servidor', pronto: true, texto: 'Servidor local', frac: 1 });
    return;
  }
  avisarOuvintes({ modo: 'aparelho', texto: 'Preparando o motor no aparelho…', frac: 0.02 });
  await esperarServiceWorker();
  await iniciarWorker();
})();
iniciar.catch(() => { /* o erro fica em estado.erro e aparece nas telas */ });

function erroDaResposta(status, corpo) {
  let msg = `erro ${status}`;
  const d = corpo?.detail;
  if (typeof d === 'string') msg = d;
  else if (Array.isArray(d)) msg = d.map((x) => x.msg || JSON.stringify(x)).join('; ');
  const err = new Error(msg);
  err.status = status;
  return err;
}

async function chamar(metodo, caminho, corpo) {
  await iniciar;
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
    const id = ++seq;
    ({ status, texto } = await new Promise((resolve, reject) => {
      pendentes.set(id, { resolve, reject });
      worker.postMessage({ tipo: 'chamar', id, metodo, caminho,
        corpo: corpo === undefined ? null : JSON.stringify(corpo) });
    }));
  }
  let dados = null;
  try { dados = texto ? JSON.parse(texto) : null; } catch { dados = { detail: texto }; }
  if (status >= 400) throw erroDaResposta(status, dados);
  return dados;
}

export const motor = {
  get: (caminho) => chamar('GET', caminho),
  post: (caminho, corpo) => chamar('POST', caminho, corpo ?? {}),
  pronto: iniciar,
  estado: () => estado,
  /** Recebe o estado (modo, pronto, texto, frac, erro) a cada mudança. */
  ouvir(f) { ouvintes.add(f); f(estado); return () => ouvintes.delete(f); },
};

/** Último concurso sem esperar o motor: o site publicado traz motor/inicio.json pronto. */
let rapido = null;
export function ultimoResultado() {
  rapido ??= (async () => {
    if (!estado.pronto) {
      try {
        const r = await fetch(new URL('motor/inicio.json', import.meta.url));
        const j = r.ok ? await r.json() : null;
        if (j?.resultado?.numero) return j.resultado;
      } catch { /* sem o arquivo (servidor local): pergunta ao motor */ }
    }
    return getMemo('/api/resultado');
  })();
  rapido.catch(() => { rapido = null; });
  return rapido;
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
