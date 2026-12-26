// Link que abre a aba Jogar com a cartela marcada: #/jogar?d=05-12-28-33-41-57
// Puro: usado pelo app e pelo servidor MCP (web/mcp/), que devolve este link ao assistente.
// As dezenas ficam depois do '#', parte que o navegador não envia ao servidor do app.

const MAX = 20;

/** Dezenas -> a parte do endereço depois da raiz do app. */
export const paraLink = (dezenas) => `#/jogar?d=${[...dezenas].sort((a, b) => a - b)
  .map((n) => String(n).padStart(2, '0')).join('-')}`;

/** O que vem depois do '?' -> dezenas em ordem, ou null se o link não vale. */
export function doLink(consulta) {
  const m = /^d=(\d{2}(?:-\d{2})*)(?:&.*)?$/.exec(consulta);
  if (!m) return null;
  const d = m[1].split('-').map(Number);
  if (d.length > MAX || new Set(d).size !== d.length || d.some((n) => n < 1 || n > 60)) return null;
  return d.sort((a, b) => a - b);
}
