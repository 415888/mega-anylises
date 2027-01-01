// Worker da Cloudflare: atende /mcp e /contas/ no mesmo endereço do app. O resto do site continua sendo
// só arquivos estáticos e não passa por aqui (ver run_worker_first no wrangler.jsonc).

import modulo from '../../../../native/wasm/megasena_kernel.wasm';
import { criarKernelCpp } from '../pwa/kernel-wasi.js';
import { FERRAMENTAS, INSTRUCOES } from './ferramentas.js';
import { atender } from './protocolo.js';

export { Contas } from '../contas/banco.js';

const SERVIDOR = {
  info: { name: 'mega-sena', title: 'Mega-Sena: análise e simulação', version: '1.0.0' },
  instrucoes: INSTRUCOES,
  ferramentas: FERRAMENTAS,
};

const kernel = criarKernelCpp(modulo);
let base = null;   // vale enquanto esta versão publicada estiver no ar

/** motor/mcp.json, gerado por `python run.py pwa construir` (pwa_construir.dados_do_mcp). */
async function lerBase(env, origem) {
  if (base) return base;
  const r = await env.ASSETS.fetch(new URL('/motor/mcp.json', origem));
  if (!r.ok) throw new Error(`motor/mcp.json: ${r.status}`);
  const b = await r.json();
  b.sorteios = b.sorteios.map(([numero, data, d]) => ({ numero, data, dezenas: d.match(/../g).map(Number) }));
  base = b;
  return base;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname.startsWith('/contas/')) return env.CONTAS.getByName('contas').fetch(request);
    if (url.pathname !== '/mcp') return new Response('Não encontrado\n', { status: 404 });
    const contexto = { app: `${url.origin}/`, kernel, get base() { return base; } };
    if (request.method === 'POST') {
      try {
        await lerBase(env, url.origin);
      } catch (err) {
        console.error('mcp', err?.stack || err);
        return new Response('Serviço indisponível\n', { status: 503 });
      }
    }
    return atender(request, SERVIDOR, contexto);
  },
  /** De 10 em 10 minutos: saiu sorteio? Avisa os aparelhos que pediram (contas/avisos.js). */
  async scheduled(_evento, env) { await env.CONTAS.getByName('contas').verificarSorteio(); },
};
