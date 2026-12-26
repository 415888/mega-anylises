// O que cada aparelho manda para o banco do app: Caderno e Salvos, sem as anotações. Puro: não usa
// a tela, a rede nem o localStorage. O servidor (web/contas/) faz a mesma limpeza antes de gravar.
import { validarJogoFeito } from './local.js';

export const MAX_CADERNO = 3000;
export const MAX_SALVOS = 5000;
const MAX_COLECOES = 100;
export const MAX_NOME = 40;

const FAVORITOS = () => ({ id: 'favoritos', nome: 'Favoritos', jogos: [] });
export const vazio = () => ({ caderno: [], salvos: { colecoes: [FAVORITOS()] } });
const idBom = (v) => typeof v === 'string' && /^[\w-]{1,40}$/.test(v);
const chave = (d) => d.join('-');

/** Só os campos conhecidos e sem repetidos. A anotação é texto livre e pode ter nomes: não sai do aparelho. */
export function limpar(dados) {
  const caderno = [], vistos = new Set();
  for (const j of Array.isArray(dados?.caderno) ? dados.caderno : []) {
    if (!idBom(j?.id) || vistos.has(j.id)) continue;
    try { caderno.push({ id: j.id, ...validarJogoFeito(j), observacao: null }); vistos.add(j.id); } catch { /* jogo inválido fica de fora */ }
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

/** O nome que a pessoa digitou, numa linha só e sem caracteres invisíveis. */
export const limparNome = (v) => [...String(v ?? '').replace(/\s/g, ' ').replace(/\p{C}/gu, '').replace(/ +/g, ' ').trim()].slice(0, MAX_NOME).join('').trim();

/** Código curto para o administrador reconhecer o aparelho: o começo do resumo que fica no banco. */
export const codigoCurto = (resumo) => `${resumo.slice(0, 3)}-${resumo.slice(3, 6)}`.toUpperCase();
