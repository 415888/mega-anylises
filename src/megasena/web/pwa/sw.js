/* Service worker: guarda o app no aparelho para abrir sem internet.
 * `python run.py pwa construir` troca __VERSAO__, __PYODIDE__ e __WEBR__ ao montar o site;
 * sem a troca (app servido pelo `run.py web`), vale "rede primeiro". */
'use strict';

const VERSAO = '__VERSAO__';
const PYODIDE = '__PYODIDE__';
const DEV = VERSAO.startsWith('__');
const CASCA = `ms-casca-${VERSAO}`;
const PESADOS = `ms-pyodide-${PYODIDE}`;   // não muda a cada publicação
const WEBR = '__WEBR__';
const CACHE_R = `ms-r-${WEBR}`;            // o R (webR): só entra quando a pessoa usa
const AVISOS = 'ms-avisos';                // cópia dos jogos para a notificação (avisos.js)

const ARQUIVOS_CASCA = [
  './', 'app.css', 'app.js', 'util.js', 'local.js', 'envio.js', 'dados-envio.js', 'gosto.js', 'nome.js', 'qr.js', 'motor.js', 'motor-worker.js',
  'resultados.js', 'atualizacao.js',
  'manifest.webmanifest', 'fontes/inter.woff2', 'fontes/space-grotesk.woff2',
  'icones/icone-192.png', 'icones/icone-512.png', 'icones/apple-touch-icon.png',
  'telas/jogar.js', 'telas/buscar.js', 'telas/analise.js', 'telas/caderno.js',
  'telas/roleta.js', 'telas/salvos.js', 'telas/dados.js', 'telas/bolao.js', 'bolao-calculo.js', 'telas/privacidade.js',
  'telas/admin.js', 'telas/admin-score.js', 'telas/admin-competicao.js', 'telas/admin-resetar.js', 'competicao.js', 'copia-ano.js',
  'r-aparelho.js', 'kernel-wasi.js', 'link-cartela.js', 'perfil.js', 'sugestao.js', 'sugestao.css', 'exclusao.js', 'exclusao.css', 'telas/desdobrar.js',
  'acertos.js', 'acertos.css', 'avisos.js',
];

self.addEventListener('install', (ev) => {
  if (DEV) { self.skipWaiting(); return; }
  ev.waitUntil(caches.open(CASCA).then((c) => c.addAll([...ARQUIVOS_CASCA, 'motor/inicio.json'])).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (ev) => {
  ev.waitUntil((async () => {
    const manter = new Set([CASCA, PESADOS, CACHE_R, AVISOS]);
    let trocou = false;   // havia uma versão anterior neste aparelho
    for (const nome of await caches.keys()) {
      if (nome.startsWith('ms-') && !manter.has(nome)) {
        trocou ||= nome.startsWith('ms-casca-');
        await caches.delete(nome);
      }
    }
    await self.clients.claim();
    // Sem await: a página que recarrega espera a ativação terminar, e uma travaria a outra.
    if (trocou) reabrirPaginas();
  })());
});

// A página aberta ainda tem os módulos da versão anterior na memória. Se ela abrisse uma tela
// nova agora, misturaria as duas versões e a tela daria erro. Reabrir resolve; acontece logo
// depois de abrir o app, e cartela, Caderno e Salvos já estão gravados no aparelho.
async function reabrirPaginas() {
  const paginas = await self.clients.matchAll({ type: 'window' });
  await Promise.all(paginas.map((p) => {
    const url = new URL(p.url);
    url.searchParams.set('v', VERSAO);   // sem mudar o endereço, o '#' faria o navegador não recarregar
    return p.navigate(url.href).catch(() => { /* a página fechou */ });
  }));
}

// A página do app fica no cache como './'. Pedir 'index.html' na Cloudflare devolve um
// redirecionamento para '/', e o navegador recusa servir uma resposta redirecionada a uma
// navegação (a aba mostra "não é possível acessar este site"). Por isso a navegação usa
// './' e, por garantia, qualquer resposta redirecionada é copiada numa resposta limpa.
async function limpa(resp) {
  if (!resp || !resp.redirected) return resp;
  const corpo = await resp.blob();
  return new Response(corpo, { status: 200, statusText: 'OK', headers: resp.headers });
}

async function paginaDoApp(nomeCache) {
  const c = await caches.open(nomeCache);
  return limpa((await c.match('./')) || (await c.match('index.html')));
}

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
    if (achou) return limpa(achou);
    if (req.mode === 'navigate') {
      const pagina = await paginaDoApp(nomeCache);
      if (pagina) return pagina;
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
  if (rel.startsWith('contas/')) return;                   // jogos e painel: nunca ficam no cache
  if (DEV) { ev.respondWith(primeiroRede(req, 'ms-dev')); return; }
  if (rel.startsWith('pyodide/')) { ev.respondWith(primeiroCache(req, PESADOS)); return; }
  if (rel.startsWith('r/')) { ev.respondWith(primeiroCache(req, CACHE_R)); return; }
  if (rel === 'motor/versao.json') { ev.respondWith(primeiroRede(req, CASCA)); return; }
  if (req.mode === 'navigate') {
    ev.respondWith(paginaDoApp(CASCA).then((r) => r || fetch(req)));
    return;
  }
  ev.respondWith(primeiroCache(req, CASCA));
});

// -- aviso de resultado novo -------------------------------------------------
// O aviso chega vazio. O resultado vem do servidor e os jogos, da cópia que está no aparelho.
/** Os jogos que concorrem ao concurso: o mesmo filtro de cruzar(), em acertos.js. */
function melhorJogo(r, jogos) {
  return jogos.filter((j) => (j.concurso ? j.concurso === r.numero : j.criado && j.criado <= r.data))
    .map((j) => j.dezenas.filter((n) => r.dezenas.includes(n)))
    .sort((a, b) => b.length - a.length)[0] || null;
}

async function avisarResultado() {
  const dois = (lista) => lista.map((n) => String(n).padStart(2, '0')).join(' ');
  let titulo = 'Saiu o resultado da Mega-Sena', corpo = 'Toque para ver os seus acertos.', numero = null;
  try {
    const { resultado: r } = await (await fetch('contas/resultado', { cache: 'no-store' })).json();
    titulo = `Mega-Sena ${r.numero}: ${dois(r.dezenas)}`;
    numero = r.numero;
    const copia = await (await caches.open(AVISOS)).match('avisos-jogos.json');
    const melhor = copia ? melhorJogo(r, await copia.json()) : null;
    if (melhor) {
      const n = melhor.length, faixa = { 4: ' (quadra)', 5: ' (quina)', 6: ' (SENA!)' }[n] || '';
      corpo = n ? `Seu melhor jogo fez ${n} ${n === 1 ? 'acerto' : 'acertos'}${faixa}: ${dois(melhor)}. Toque para ver.` : 'Nenhum acerto desta vez. Toque para ver.';
    }
  } catch { /* sem o resultado, o aviso curto já serve; o navegador exige mostrar alguma coisa */ }
  await self.registration.showNotification(titulo, {
    body: corpo, tag: 'resultado', renotify: true, lang: 'pt-BR', data: { numero },
    icon: 'icones/icone-192.png', badge: 'icones/icone-192.png', vibrate: [120, 60, 120],
  });
}
self.addEventListener('push', (ev) => ev.waitUntil(avisarResultado()));

self.addEventListener('notificationclick', (ev) => {
  ev.notification.close();
  const { numero } = ev.notification.data || {};
  ev.waitUntil((async () => {
    const [aberta] = await self.clients.matchAll({ type: 'window' });
    if (!aberta) { await self.clients.openWindow(`./#/caderno${numero ? `?resultado=${numero}` : ''}`); return; }
    await aberta.focus();
    if (numero) aberta.postMessage({ tipo: 'acertos', numero });
  })());
});
