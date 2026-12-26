// Sugestões que aprendem: o gosto vem só dos jogos da própria pessoa; a popularidade, de totais
// sem nome (GET /contas/gosto). Puro: não usa a tela nem o motor.
// Não muda a chance de ganhar. Um jogo menos escolhido só tende a dividir o prêmio com menos gente.

export const MIN_JOGOS = 3;
export const SUGESTAO = 'sugestão';   // origem dos jogos sugeridos: não ensinam o app a repetir a si mesmo

/** Os jogos que a pessoa escolheu, sem as sugestões do próprio app e sem repetir. */
export function escolhidos({ caderno, salvos }) {
  const deSugestao = new Set(salvos.colecoes.flatMap((c) => c.jogos).filter((j) => j.origem === SUGESTAO).map((j) => j.dezenas.join('-')));
  const todos = [...salvos.colecoes.flatMap((c) => c.jogos), ...caderno].map((j) => j.dezenas.join('-'));
  return [...new Set(todos)].filter((k) => !deSugestao.has(k)).map((k) => k.split('-').map(Number));
}

/** Peso de cada dezena (1 a 60). O +1 deixa as nunca escolhidas com alguma vez. */
export function pesos(jogos) {
  const p = Array(60).fill(1);
  for (const j of jogos) for (const n of j) p[n - 1] += 6 / j.length;   // um jogo de 20 não pesa mais que um de 6
  return p;
}

function sortear(p, acaso) {
  const resta = [...p], jogo = [];
  while (jogo.length < 6) {
    let x = acaso() * resta.reduce((a, b) => a + b, 0);
    let i = resta.findIndex((w) => (x -= w) < 0);
    if (i < 0) i = resta.findLastIndex((w) => w > 0);
    jogo.push(i + 1);
    resta[i] = 0;
  }
  return jogo.sort((a, b) => a - b);
}

/** Jogos no gosto da pessoa, do menos para o mais parecido com o que os outros escolhem.
 *  `faixas`: 0 (pouco escolhida), 1 ou 2 (muito escolhida) por dezena; null = ainda sem totais. */
export function candidatos(jogos, faixas = null, acaso = Math.random, quantos = 300) {
  const p = pesos(jogos), ja = new Set(jogos.map((j) => j.join('-'))), novos = new Map();
  for (let i = 0; i < quantos; i++) {
    const j = sortear(p, acaso);
    if (!ja.has(j.join('-'))) novos.set(j.join('-'), j);
  }
  const lista = [...novos.values()];
  if (!faixas) return lista;
  const nota = (j) => j.reduce((s, n) => s + faixas[n - 1], 0);
  return lista.sort((a, b) => nota(a) - nota(b));
}
