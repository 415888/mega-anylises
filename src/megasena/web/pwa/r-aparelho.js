// R no aparelho (webR): roda o mesmo native/r/stats_tests.R do PC dentro do navegador.
//
// Nada é baixado até a pessoa pedir ("Conferir com o R" na Análise). Na primeira vez
// vêm o R para WebAssembly (~20 MB) e os pacotes jsonlite e nortest; depois ficam
// guardados no aparelho e funcionam sem internet (service worker, cache ms-r-*).
//
// O script lê a requisição de stdin e chama quit(): aqui `file("stdin")` aponta para
// um arquivo em memória e `quit` não faz nada, para o mesmo arquivo servir aos dois.

const BASE = new URL('./r/', document.baseURI);
let webR = null;
let iniciando = null;
let versaoR = '';

async function bytes(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`não consegui baixar ${url.pathname} (${r.status})`);
  return new Uint8Array(await r.arrayBuffer());
}

async function iniciar(progresso) {
  const info = await (await fetch(new URL('../motor/versao.json', BASE), { cache: 'no-cache' })).json();
  if (!info.r) throw new Error('esta publicação do app saiu sem o R');
  progresso('Baixando o R (só na primeira vez, ~20 MB)…');
  const { WebR, ChannelType } = await import(new URL('webr/webr.mjs', BASE).href);
  const r = new WebR({ baseUrl: new URL('webr/', BASE).href, channelType: ChannelType.PostMessage,
    interactive: false });
  await r.init();
  progresso('Instalando os pacotes do R…');
  await r.evalRVoid('dir.create("/tmp/rlib", showWarnings = FALSE)');
  for (const arquivo of info.r.pacotes) {
    await r.FS.writeFile(`/tmp/${arquivo}`, await bytes(new URL(`pacotes/${arquivo}`, BASE)));
    await r.evalRVoid(`untar("/tmp/${arquivo}", exdir = "/tmp/rlib", tar = "internal")`);
  }
  await r.evalRVoid('.libPaths(c("/tmp/rlib", .libPaths()))');
  const script = await bytes(new URL(`stats_tests.R?v=${encodeURIComponent(info.versao)}`, BASE));
  await r.FS.writeFile('/tmp/stats_tests.R', script);
  versaoR = await r.evalRString('paste(R.version$major, R.version$minor, sep = ".")');
  webR = r;
  return r;
}

/** Roda os testes de hipótese do R. Devolve o JSON do stats_tests.R. */
export async function testesNoR(frequencias, nSorteios, progresso = () => {}) {
  if (!webR) {
    iniciando ??= iniciar(progresso).catch((err) => { iniciando = null; throw err; });
    await iniciando;
  }
  progresso('Rodando os testes no R…');
  const pedido = JSON.stringify({ op: 'tests', frequencias, n_sorteios: nSorteios });
  await webR.FS.writeFile('/tmp/pedido.json', new TextEncoder().encode(pedido));
  const abrigo = await new webR.Shelter();
  try {
    const saida = await abrigo.captureR(`local({
      file <- function(description = "", ...) {
        if (identical(description, "stdin")) base::file("/tmp/pedido.json") else base::file(description, ...)
      }
      quit <- function(...) invisible(NULL)
      source("/tmp/stats_tests.R", local = TRUE)
    })`, { withAutoprint: false, captureStreams: true, captureConditions: false });
    const linhas = saida.output.filter((x) => x.type === 'stdout').map((x) => x.data).join('\n')
      .split('\n').filter((l) => l.trim().startsWith('{'));
    if (!linhas.length) throw new Error('o R não devolveu resultado');
    const res = JSON.parse(linhas[linhas.length - 1]);
    if (res.erro) throw new Error(res.erro);
    return { ...res, versao_r: versaoR };
  } finally {
    abrigo.purge();
  }
}

/** true se o R já está carregado nesta aba. */
export const rPronto = () => webR !== null;
