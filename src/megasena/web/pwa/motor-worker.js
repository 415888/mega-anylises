/* Motor do aparelho (worker de módulo): o pacote Python `megasena` rodando no Pyodide.
 *
 * Recebe {tipo:'chamar', id, metodo, caminho, corpo} e responde
 * {tipo:'resposta', id, status, texto}, como se fosse a API HTTP.
 * Por dentro chama o mesmo app FastAPI (criar_app) direto pela interface ASGI,
 * sem rede: assim o celular e o PC calculam com o mesmo código.
 *
 * Os arquivos vêm do próprio site (montado por `python run.py pwa construir`):
 *   pyodide/        Python 3 para WebAssembly e os pacotes (numpy, scipy, fastapi…)
 *   motor/          megasena.zip (o código), dados/ (banco de concursos), versao.json
 *                   e megasena_kernel.wasm (o kernel C++ compilado para WebAssembly)
 *
 * O kernel C++ é o mesmo programa do PC (JSON em stdin, JSON em stdout), compilado
 * para WASI. Aqui ele roda com uma WASI mínima em memória: `rodarKernelCpp(texto)`
 * fica em globalThis e o Python chama direto pelo módulo `js` (wasm_backend.py).
 */

import { criarKernelCpp } from './kernel-wasi.js';

const BASE = new URL('./', self.location.href);
const progresso = (texto, frac) => self.postMessage({ tipo: 'progresso', texto, frac });

// Rotas que usam o SciPy: esperam o pacote terminar de carregar.
const PRECISA_SCIPY = ['/api/inferencia', '/api/bayes', '/api/markov', '/api/score', '/api/por-ano', '/api/analyze', '/api/simulate', '/api/molduras'];

const PYTHON_INICIO = `
import os, sys, json, asyncio
os.environ.update({
    "MEGASENA_DATA_DIR": "/dados",
    "MEGASENA_DB": "/dados/megasena.db",
    "MEGASENA_CADERNO": "/tmp/caderno.db",
    "MEGASENA_OUTPUT_DIR": "/tmp/saida",
    "MEGASENA_PUBLICO": "1",
    "MEGASENA_BACKEND": "auto",
    "MEGASENA_MAX_SIMULACAO": os.environ.get("MEGASENA_MAX_SIMULACAO", "500000"),
    "MPLBACKEND": "Agg",
})
sys.path.insert(0, "/motor")

# No navegador não há threads: as rotas síncronas do FastAPI rodam direto.
import starlette.concurrency as _sc
async def _direto(func, *args, **kwargs):
    return func(*args, **kwargs)
_sc.run_in_threadpool = _direto
import fastapi.routing as _fr, fastapi.dependencies.utils as _fdu
_fr.run_in_threadpool = _direto
_fdu.run_in_threadpool = _direto

from megasena.web.api import criar_app
from megasena.web.producao import ConfigServidor
APP = criar_app(servidor=ConfigServidor(
    producao=True, publico=True, aparelho=True,
    max_simulacao=int(os.environ["MEGASENA_MAX_SIMULACAO"]), pesadas_simultaneas=0))

async def chamar(metodo, caminho, corpo):
    from urllib.parse import urlsplit
    u = urlsplit(caminho)
    corpo = (corpo or "").encode()
    escopo = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": metodo, "scheme": "http", "path": u.path, "raw_path": u.path.encode(),
        "query_string": u.query.encode(), "root_path": "",
        "headers": [(b"host", b"aparelho"), (b"content-type", b"application/json"),
                    (b"content-length", str(len(corpo)).encode())],
        "client": ("aparelho", 0), "server": ("aparelho", 80),
    }
    lido = False
    async def receber():
        nonlocal lido
        if not lido:
            lido = True
            return {"type": "http.request", "body": corpo, "more_body": False}
        await asyncio.Event().wait()
    resp = {"status": 500, "partes": []}
    async def enviar(msg):
        if msg["type"] == "http.response.start":
            resp["status"] = msg["status"]
        elif msg["type"] == "http.response.body":
            resp["partes"].append(msg.get("body", b""))
    await APP(escopo, receber, enviar)
    return json.dumps([resp["status"], b"".join(resp["partes"]).decode("utf-8", "replace")])
`;

async function carregarKernelCpp(caminho, versao) {
  try {
    const modulo = await WebAssembly.compile(await baixar(caminho, versao));
    const rodar = criarKernelCpp(modulo);
    const teste = JSON.parse(rodar('{"op":"ping"}'));      // confere antes de oferecer ao Python
    if (!teste || teste.erro) throw new Error('o kernel não respondeu ao ping');
    self.rodarKernelCpp = rodar;
    return true;
  } catch (err) {
    progresso(`Kernel C++ indisponível (${err.message}); calculando em Python.`, 0.78);
    return false;
  }
}

let py = null;
let chamarPy = null;
let scipyPronto = null;
const fila = [];

async function baixar(caminho, versao) {
  const r = await fetch(new URL(`${caminho}?v=${versao}`, BASE));
  if (!r.ok) throw new Error(`não consegui baixar ${caminho} (${r.status})`);
  return new Uint8Array(await r.arrayBuffer());
}

async function iniciar() {
  progresso('Lendo a versão do motor…', 0.03);
  const info = await (await fetch(new URL('motor/versao.json', BASE), { cache: 'no-cache' })).json();
  const v = info.versao;

  progresso('Carregando o Python (só na primeira vez demora)…', 0.08);
  const { loadPyodide } = await import(new URL('pyodide/pyodide.mjs', BASE).href);
  py = await loadPyodide({ indexURL: new URL('pyodide/', BASE).href });

  progresso('Carregando NumPy e FastAPI…', 0.35);
  await py.loadPackage(info.pacotes_inicio || ['numpy', 'fastapi', 'pydantic']);

  progresso('Copiando o banco de concursos…', 0.6);
  const [codigo, ...dados] = await Promise.all([
    baixar('motor/megasena.zip', v),
    ...info.dados.map((nome) => baixar(`motor/dados/${nome}`, v)),
  ]);
  py.FS.mkdirTree('/motor');
  py.FS.mkdirTree('/dados');
  py.unpackArchive(codigo, 'zip', { extractDir: '/motor' });
  info.dados.forEach((nome, i) => py.FS.writeFile(`/dados/${nome}`, dados[i]));
  if (info.kernel_cpp) {
    progresso('Carregando o kernel C++ (WebAssembly)…', 0.75);
    await carregarKernelCpp(info.kernel_cpp, v);
  }

  progresso('Iniciando as regras e a API…', 0.8);
  await py.runPythonAsync(PYTHON_INICIO);
  chamarPy = py.globals.get('chamar');

  // O SciPy é grande: carrega por trás, e só as análises esperam por ele.
  scipyPronto = py.loadPackage(info.pacotes_depois || ['scipy']).catch((err) => {
    progresso(`SciPy indisponível: ${err.message}`, 1);
  });

  self.postMessage({ tipo: 'pronto', versao: v });
}

async function atender(m) {
  try {
    if (PRECISA_SCIPY.some((p) => m.caminho.startsWith(p))) await scipyPronto;
    const saida = await chamarPy(m.metodo, m.caminho, m.corpo);
    const [status, texto] = JSON.parse(saida);
    self.postMessage({ tipo: 'resposta', id: m.id, status, texto });
  } catch (err) {
    self.postMessage({ tipo: 'resposta', id: m.id, status: 500,
      texto: JSON.stringify({ detail: `erro no motor do aparelho: ${err.message}` }) });
  }
}

// Uma chamada por vez: o Python do worker é um só.
let ocupado = Promise.resolve();
const inicio = iniciar().catch((err) => {
  self.postMessage({ tipo: 'falhou', erro: String(err && err.message || err) });
  throw err;
});

self.addEventListener('message', (ev) => {
  const m = ev.data || {};
  if (m.tipo !== 'chamar') return;
  fila.push(m);
  ocupado = ocupado.then(() => inicio).then(() => atender(fila.shift()), () => {
    const x = fila.shift();
    self.postMessage({ tipo: 'resposta', id: x.id, status: 503,
      texto: JSON.stringify({ detail: 'o motor do aparelho não iniciou' }) });
  });
});
