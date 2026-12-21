/* Service worker: guarda o app no aparelho para abrir sem internet.
 * `python run.py pwa construir` troca __VERSAO__ e __PYODIDE__ ao montar o site;
 * sem a troca (app servido pelo `run.py web`), vale "rede primeiro". */
'use strict';

const VERSAO = '__VERSAO__';
const PYODIDE = '__PYODIDE__';
const DEV = VERSAO.startsWith('__');
const CASCA = `ms-casca-${VERSAO}`;
const PESADOS = `ms-pyodide-${PYODIDE}`;   // não muda a cada publicação

const ARQUIVOS_CASCA = [
  './', 'index.html', 'app.css', 'app.js', 'util.js', 'local.js', 'motor.js', 'motor-worker.js',
  'manifest.webmanifest', 'fontes/inter.woff2', 'fontes/space-grotesk.woff2',
  'icones/icone-192.png', 'icones/icone-512.png', 'icones/apple-touch-icon.png',
  'telas/jogar.js', 'telas/buscar.js', 'telas/analise.js', 'telas/caderno.js',
  'telas/roleta.js', 'telas/salvos.js', 'telas/dados.js',
];

self.addEventListener('install', (ev) => {
  if (DEV) { self.skipWaiting(); return; }
  ev.waitUntil(caches.open(CASCA).then((c) => c.addAll(ARQUIVOS_CASCA)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (ev) => {
  ev.waitUntil((async () => {
    const manter = new Set([CASCA, PESADOS]);
    for (const nome of await caches.keys()) {
      if (nome.startsWith('ms-') && !manter.has(nome)) await caches.delete(nome);
    }
    await self.clients.claim();
  })());
});

async function primeiroCache(req, nomeCache) {
  const c = await caches.open(nomeCache);
  const achou = await c.match(req);
  if (achou) return achou;
  const resp = await fetch(req);
  if (resp.ok) c.put(req, resp.clone());
  return resp;
}

async function primeiroRede(req, nomeCache) {
  const c = await caches.open(nomeCache);
  try {
    const resp = await fetch(req);
    if (resp.ok) c.put(req, resp.clone());
    return resp;
  } catch (err) {
    const achou = await c.match(req, { ignoreSearch: req.mode === 'navigate' });
    if (achou) return achou;
    if (req.mode === 'navigate') {
      const idx = await c.match('index.html');
      if (idx) return idx;
    }
    throw err;
  }
}

self.addEventListener('fetch', (ev) => {
  const req = ev.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api/')) return;            // respostas do servidor local: sempre ao vivo
  const escopo = new URL(self.registration.scope).pathname;
  const rel = url.pathname.slice(escopo.length);
  if (DEV) { ev.respondWith(primeiroRede(req, 'ms-dev')); return; }
  if (rel.startsWith('pyodide/')) { ev.respondWith(primeiroCache(req, PESADOS)); return; }
  if (rel === 'motor/versao.json') { ev.respondWith(primeiroRede(req, CASCA)); return; }
  if (req.mode === 'navigate') {
    ev.respondWith(caches.open(CASCA).then((c) => c.match('index.html')).then((r) => r || fetch(req)));
    return;
  }
  ev.respondWith(primeiroCache(req, CASCA));
});
