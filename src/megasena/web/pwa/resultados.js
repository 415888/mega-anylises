// Resultados oficiais que o próprio aparelho buscou, guardados para valer sem internet.
// Fontes: a API da Caixa e, se ela falhar, a do projeto guto-alves/loterias-api.
// Este módulo não depende do motor nem da tela: só lê, valida e guarda.

const CHAVE = 'ms.resultados.v1';
const LIMITE = 120;                 // concursos guardados no aparelho
const FAIXAS = { 1: 'sena', 2: 'quina', 3: 'quadra' };
export const CAIXA = 'caixa-api';
export const RESERVA = 'guto-alves';

export const URLS = {
  [CAIXA]: (n) => `https://servicebus2.caixa.gov.br/portaldeloterias/api/megasena/${n ?? ''}`,
  [RESERVA]: (n) => `https://loteriascaixa-api.herokuapp.com/api/megasena/${n ?? 'latest'}`,
};

const numero = (v) => (v == null || v === '' || !Number.isFinite(Number(v)) ? null : Number(v));
const naoNegativo = (v) => { const n = numero(v); return n == null || n < 0 ? null : n; };

function dataISO(br) {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(String(br ?? ''));
  if (!m) throw new Error('data inválida no resultado');
  const iso = `${m[3]}-${m[2]}-${m[1]}`;
  const d = new Date(`${iso}T12:00:00Z`);
  if (Number.isNaN(d.getTime()) || d.toISOString().slice(0, 10) !== iso) throw new Error('data inválida no resultado');
  return iso;
}

function montar({ n, data, dezenas, ordem, rateio, ...resto }) {
  const lista = (dezenas || []).map(Number).sort((a, b) => a - b);
  if (!Number.isInteger(Number(n)) || Number(n) <= 0) throw new Error('número de concurso inválido');
  if (lista.length !== 6 || new Set(lista).size !== 6 || lista.some((d) => !(Number.isInteger(d) && d >= 1 && d <= 60))) {
    throw new Error('dezenas inválidas no resultado');
  }
  const faixas = (rateio || []).filter((r) => FAIXAS[r.faixa])
    .map((r) => ({ faixa: Number(r.faixa), ganhadores: naoNegativo(r.ganhadores) ?? 0, premio: naoNegativo(r.premio) ?? 0 }));
  return {
    numero: Number(n), data: dataISO(data), dezenas: lista,
    ordem: Array.isArray(ordem) && ordem.length === 6 ? ordem.map(Number) : null,
    // Rateio todo zerado = a Caixa ainda não publicou os prêmios.
    rateio: faixas.some((r) => r.premio > 0) ? faixas : [],
    ...resto,
  };
}

/** Resposta da Caixa no formato do app. Lança erro se algo não fizer sentido. */
export function daCaixa(j) {
  return montar({
    n: j.numero, data: j.dataApuracao, dezenas: j.listaDezenas, ordem: j.dezenasSorteadasOrdemSorteio,
    rateio: (j.listaRateioPremio || []).map((r) => ({ faixa: r.faixa, ganhadores: r.numeroDeGanhadores, premio: r.valorPremio })),
    acumulado: typeof j.acumulado === 'boolean' ? j.acumulado : null,
    arrecadado: naoNegativo(j.valorArrecadado),
    acumulado_proximo: naoNegativo(j.valorAcumuladoProximoConcurso),
    estimativa_proximo: naoNegativo(j.valorEstimadoProximoConcurso),
    local: [j.localSorteio, j.nomeMunicipioUFSorteio].filter(Boolean).join(', ').slice(0, 200) || null,
    fonte: CAIXA,
  });
}

/** Resposta da reserva (guto-alves/loterias-api) no formato do app. */
export function daReserva(j) {
  return montar({
    n: j.concurso, data: j.data, dezenas: j.dezenas, ordem: j.dezenasOrdemSorteio,
    rateio: (j.premiacoes || []).map((r) => ({ faixa: r.faixa, ganhadores: r.ganhadores, premio: r.valorPremio })),
    acumulado: typeof j.acumulou === 'boolean' ? j.acumulou : null,
    arrecadado: naoNegativo(j.valorArrecadado),
    acumulado_proximo: naoNegativo(j.valorAcumuladoProximoConcurso),
    estimativa_proximo: naoNegativo(j.valorEstimadoProximoConcurso),
    local: j.local ? String(j.local).slice(0, 200) : null,
    fonte: RESERVA,
  });
}

/** Busca um concurso (ou o último, sem número) numa das fontes. */
export async function buscar(fonte, n, limite = 9000) {
  const ctrl = new AbortController();
  const tm = setTimeout(() => ctrl.abort(), limite);
  try {
    const r = await fetch(URLS[fonte](n), {
      signal: ctrl.signal, credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store',
    });
    if (!r.ok) throw new Error(`resposta ${r.status}`);
    const res = (fonte === CAIXA ? daCaixa : daReserva)(await r.json());
    if (n != null && res.numero !== Number(n)) throw new Error('a fonte devolveu outro concurso');
    return res;
  } finally {
    clearTimeout(tm);
  }
}

// ---------------------------------------------------------------- guardados
export function guardados() {
  try {
    const v = JSON.parse(localStorage.getItem(CHAVE) || '[]');
    return Array.isArray(v) ? v.filter((r) => r && r.numero && Array.isArray(r.dezenas)) : [];
  } catch {
    return [];
  }
}

function gravar(lista) {
  try {
    localStorage.setItem(CHAVE, JSON.stringify(lista.sort((a, b) => a.numero - b.numero).slice(-LIMITE)));
  } catch { /* sem espaço: vale só até fechar o app */ }
}

/** `novo` acrescenta algo ao que já temos? A Caixa vale mais; rateio nunca é perdido. */
export function acrescenta(novo, atual) {
  if (!atual) return true;
  const mais = novo.fonte === CAIXA && atual.fonte !== CAIXA;
  if (!novo.rateio.length) return mais && !atual.rateio.length;
  return !atual.rateio.length || mais;
}

/** Guarda os que acrescentam algo e devolve só eles. */
export function guardar(novos) {
  const porNumero = new Map(guardados().map((r) => [r.numero, r]));
  const entrou = novos.filter((r) => acrescenta(r, porNumero.get(r.numero)));
  entrou.forEach((r) => porNumero.set(r.numero, r));
  if (entrou.length) gravar([...porNumero.values()]);
  return entrou;
}

/** Tira os que já vieram no banco do app, numa versão nova. */
export function dispensar(numeros) {
  const fora = new Set(numeros);
  if (fora.size) gravar(guardados().filter((r) => !fora.has(r.numero)));
}

/** Mesmo formato de /api/resultado, para as telas. */
export const paraTela = (r) => ({ ...r, rateio: r.rateio.map((x) => ({ ...x, faixa: FAIXAS[x.faixa] })) });
