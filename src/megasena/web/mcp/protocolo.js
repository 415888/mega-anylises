// Protocolo MCP por HTTP (Streamable HTTP), sem estado e sem dependências.
//
// Atende as duas gerações do protocolo no mesmo endereço, porque cada assistente migra no
// seu ritmo:
//   * até 2025-11-25: o cliente abre com `initialize`;
//   * 2026-07-28: sem abertura; cada pedido traz a versão no cabeçalho e em `_meta`.
// Especificação: https://modelcontextprotocol.io/specification/latest

const MODERNA = '2026-07-28';
const LEGADAS = ['2025-11-25', '2025-06-18', '2025-03-26'];
const META = 'io.modelcontextprotocol/';
const MAX_CORPO = 64 * 1024;
const UMA_HORA = 3600_000;

/** Erro que a pessoa (ou a IA) consegue corrigir: vai como resultado da ferramenta. */
export class ErroDeUso extends Error {}

class ErroRpc extends Error {
  constructor(codigo, mensagem, { http = 400, dados } = {}) {
    super(mensagem);
    Object.assign(this, { codigo, http, dados });
  }
}

const responder = (corpo, status = 200) => new Response(JSON.stringify(corpo), {
  status, headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' },
});

function decodificarCabecalho(valor) {
  const m = /^=\?base64\?(.*)\?=$/.exec(valor ?? '');
  if (!m) return valor;
  try {
    return new TextDecoder().decode(Uint8Array.from(atob(m[1]), (c) => c.charCodeAt(0)));
  } catch {
    return null;
  }
}

/** Confere a versão do pedido. Devolve true se for da geração sem `initialize`. */
function conferirVersao(cabecalhos, msg) {
  const cab = cabecalhos.get('mcp-protocol-version');
  const meta = msg.params?._meta?.[`${META}protocolVersion`];
  if (!meta && (!cab || LEGADAS.includes(cab))) return false;
  const pedida = meta ?? cab;
  if (pedida !== MODERNA) {
    throw new ErroRpc(-32022, 'Unsupported protocol version',
      { dados: { supported: [MODERNA, ...LEGADAS], requested: pedida } });
  }
  const nome = msg.method === 'tools/call' ? msg.params?.name : undefined;
  const esperados = [['MCP-Protocol-Version', cab, meta], ['Mcp-Method', cabecalhos.get('mcp-method'), msg.method]];
  if (nome !== undefined) esperados.push(['Mcp-Name', decodificarCabecalho(cabecalhos.get('mcp-name')), nome]);
  for (const [qual, veio, corpo] of esperados) {
    if (veio !== corpo) throw new ErroRpc(-32020, `Header mismatch: ${qual}`);
  }
  return true;
}

async function chamarFerramenta(servidor, params, contexto) {
  const f = servidor.ferramentas.find((x) => x.name === params?.name);
  if (!f) throw new ErroRpc(-32602, `Unknown tool: ${params?.name}`, { http: 200 });
  const args = params.arguments ?? {};
  if (typeof args !== 'object' || Array.isArray(args)) throw new ErroRpc(-32602, 'arguments must be an object', { http: 200 });
  try {
    const { texto, dados } = await f.executar(args, contexto);
    return { content: [{ type: 'text', text: texto }], structuredContent: dados, isError: false };
  } catch (err) {
    if (!(err instanceof ErroDeUso)) throw err;
    return { content: [{ type: 'text', text: err.message }], isError: true };
  }
}

async function executar(servidor, msg, moderna, contexto) {
  const { instrucoes, info } = servidor;
  const capabilities = { tools: {} };
  switch (msg.method) {
    case 'initialize': {
      if (moderna) break;
      const pedida = msg.params?.protocolVersion;
      return { protocolVersion: LEGADAS.includes(pedida) ? pedida : LEGADAS[0], capabilities, serverInfo: info, instructions: instrucoes };
    }
    case 'ping':
      if (moderna) break;
      return {};
    case 'server/discover':
      if (!moderna) break;
      return { supportedVersions: [MODERNA, ...LEGADAS], capabilities, instructions: instrucoes, ttlMs: UMA_HORA, cacheScope: 'public' };
    case 'tools/list': {
      const tools = servidor.ferramentas.map(({ executar: _, ...definicao }) => definicao);
      return moderna ? { tools, ttlMs: UMA_HORA, cacheScope: 'public' } : { tools };
    }
    case 'tools/call':
      return chamarFerramenta(servidor, msg.params, contexto);
  }
  throw new ErroRpc(-32601, `Method not found: ${msg.method}`, { http: moderna ? 404 : 200 });
}

async function lerCorpo(request) {
  const grande = () => new ErroRpc(-32600, 'Request too large', { http: 413 });
  if (Number(request.headers.get('content-length')) > MAX_CORPO) throw grande();
  const texto = await request.text();
  if (texto.length > MAX_CORPO) throw grande();
  try {
    return JSON.parse(texto);
  } catch {
    throw new ErroRpc(-32700, 'Parse error');
  }
}

/**
 * Atende um pedido HTTP. `servidor` = { info, instrucoes, ferramentas }.
 *
 * O cabeçalho Origin não é filtrado: a regra existe contra ataques a servidores locais ou com
 * login. Este é público, não tem sessão nem cookie, e só devolve dados abertos.
 */
export async function atender(request, servidor, contexto) {
  if (request.method !== 'POST') {
    return new Response('Endereço MCP do app Mega-Sena. Cole este endereço nos conectores do seu assistente de IA.\n',
      { status: 405, headers: { Allow: 'POST', 'Content-Type': 'text/plain; charset=utf-8' } });
  }
  let id = null;
  try {
    const msg = await lerCorpo(request);
    if (!msg || Array.isArray(msg) || msg.jsonrpc !== '2.0' || typeof msg.method !== 'string') {
      throw new ErroRpc(-32600, 'Invalid Request');
    }
    if (msg.id === undefined) return new Response(null, { status: 202 });   // notificação
    id = msg.id;
    const moderna = conferirVersao(request.headers, msg);
    const result = await executar(servidor, msg, moderna, contexto);
    if (moderna) Object.assign(result, { resultType: 'complete', _meta: { [`${META}serverInfo`]: servidor.info } });
    return responder({ jsonrpc: '2.0', id, result });
  } catch (err) {
    if (err instanceof ErroRpc) {
      return responder({ jsonrpc: '2.0', id, error: { code: err.codigo, message: err.message, data: err.dados } }, err.http);
    }
    console.error('mcp', err?.stack || err);   // só o erro: nunca os jogos de quem pediu
    return responder({ jsonrpc: '2.0', id, error: { code: -32603, message: 'Internal error' } }, 500);
  }
}
