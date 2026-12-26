// O que uma conta guarda (Caderno e Salvos) e como juntar duas cópias. Puro: não usa a tela,
// a rede nem o localStorage. O servidor (web/contas/) usa a mesma limpeza antes de gravar.
import { validarJogoFeito } from './local.js';

export const MAX_CADERNO = 3000;
export const MAX_SALVOS = 5000;
const MAX_COLECOES = 100;

const FAVORITOS = () => ({ id: 'favoritos', nome: 'Favoritos', jogos: [] });
export const vazio = () => ({ caderno: [], salvos: { colecoes: [FAVORITOS()] } });
const idBom = (v) => typeof v === 'string' && /^[\w-]{1,40}$/.test(v);
const chave = (d) => d.join('-');

/** Só os campos conhecidos, na mesma ordem e sem repetidos: duas cópias iguais dão o mesmo JSON. */
export function limpar(dados) {
  const caderno = [], vistos = new Set();
  for (const j of Array.isArray(dados?.caderno) ? dados.caderno : []) {
    if (!idBom(j?.id) || vistos.has(j.id)) continue;
    try { caderno.push({ id: j.id, ...validarJogoFeito(j) }); vistos.add(j.id); } catch { /* jogo inválido fica de fora */ }
  }
  const colecoes = [], ids = new Set(), jogos = new Set();
  for (const c of Array.isArray(dados?.salvos?.colecoes) ? dados.salvos.colecoes : []) {
    if (!idBom(c?.id) || ids.has(`c:${c.id}`)) continue;
    ids.add(`c:${c.id}`);
    const nova = { id: c.id, nome: String(c.nome ?? '').trim().slice(0, 40) || 'Coleção', jogos: [] };
    for (const j of Array.isArray(c.jogos) ? c.jogos : []) {
      const d = [...new Set((Array.isArray(j?.dezenas) ? j.dezenas : []).map(Number))].sort((a, b) => a - b);
      if (!idBom(j?.id) || ids.has(j.id) || jogos.has(chave(d))) continue;
      if (d.length !== 6 || d.some((n) => !Number.isInteger(n) || n < 1 || n > 60)) continue;
      ids.add(j.id); jogos.add(chave(d));
      nova.jogos.push({ id: j.id, dezenas: d, origem: String(j.origem ?? 'app').slice(0, 40), criado: String(j.criado ?? '').slice(0, 30) });
    }
    colecoes.push(nova);
  }
  if (!colecoes.length) colecoes.push(FAVORITOS());
  return { caderno, salvos: { colecoes } };
}

export const contar = (d) => ({ caderno: d.caderno.length, salvos: d.salvos.colecoes.reduce((s, c) => s + c.jogos.length, 0) });
export function cabe(d) {
  const n = contar(d);
  return n.caderno <= MAX_CADERNO && n.salvos <= MAX_SALVOS && d.salvos.colecoes.length <= MAX_COLECOES;
}
export const iguais = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/** Junta listas de itens com id a partir da última cópia comum. Editar ganha de excluir;
 *  se os dois lados editaram o mesmo item, vale o deste aparelho. */
function juntar(base, aqui, la) {
  const m = (l) => new Map(l.map((x) => [x.id, x]));
  const b = m(base), a = m(aqui), r = m(la);
  const saida = [];
  for (const id of new Set([...r.keys(), ...a.keys()])) {
    const x = a.get(id), y = r.get(id), z = b.get(id);
    const mudouAqui = !iguais(x, z);
    const fica = mudouAqui ? (x ?? (iguais(y, z) ? null : y)) : y;
    if (fica) saida.push(fica);
  }
  return saida;
}

const soltar = (d) => d.salvos.colecoes.flatMap((c) => c.jogos.map((j) => ({ ...j, col: c.id })));
const cabecas = (d) => d.salvos.colecoes.map(({ id, nome }) => ({ id, nome }));

/** base = última cópia que os dois lados tinham; aqui = este aparelho; la = servidor. */
export function fundir(base, aqui, la) {
  if (iguais(aqui, la) || iguais(aqui, base)) return la;
  if (iguais(la, base)) return aqui;
  const colecoes = [], destino = new Map();
  for (const c of juntar(cabecas(base), cabecas(aqui), cabecas(la))) {
    const mesma = colecoes.find((x) => x.nome.toLowerCase() === c.nome.toLowerCase());
    if (!mesma) colecoes.push({ ...c, jogos: [] });
    destino.set(c.id, mesma || colecoes.at(-1));
  }
  if (!colecoes.length) colecoes.push(FAVORITOS());
  const jogos = juntar(soltar(base), soltar(aqui), soltar(la)).sort((x, y) => y.criado.localeCompare(x.criado));
  for (const { col, ...j } of jogos) (destino.get(col) || colecoes[0]).jogos.push(j);
  return limpar({ caderno: juntar(base.caderno, aqui.caderno, la.caderno), salvos: { colecoes } });
}
