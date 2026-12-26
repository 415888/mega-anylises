// Competição interna: quem acertou mais dezenas num concurso, entre os jogos que chegaram ao banco
// antes do prazo. Puro: o servidor (web/contas/nucleo.js) faz o ranking e o painel usa o prazo.
// Mede sorte, não habilidade: quem tem mais jogos tende a acertar mais, por isso vai junto a chance.

const chave = (d) => d.join('-');
const doCaderno = (j) => `${j.concurso}:${chave(j.dezenas)}`;
const doSalvo = (j) => `s:${chave(j.dezenas)}`;

/** Quando cada jogo chegou ao banco pela primeira vez. Quem já estava em `antes` mantém a hora; trocar
 *  as dezenas ou o concurso conta como jogo novo. A hora é do servidor: o aparelho não a escolhe. */
export function chegadas(dados, antes, agora) {
  const novo = {};
  const por = (k) => { novo[k] = antes[k] ?? agora; };
  dados.caderno.filter((j) => j.concurso).forEach((j) => por(doCaderno(j)));
  dados.salvos.colecoes.forEach((c) => c.jogos.forEach((j) => por(doSalvo(j))));
  return novo;
}

/** Prazo padrão, em ISO local de Brasília: 22h da véspera nos sorteios das 11h (domingo e 1º de janeiro)
 *  e 20h do dia nos das 21h. O resultado da Caixa não traz a hora; o painel deixa corrigir. */
export function prazo(data) {
  const d = new Date(`${data}T12:00:00Z`);
  const virada = data.endsWith('-01-01');
  if (data.endsWith('-12-31')) return `${data}T22:00`;
  if (!virada && d.getUTCDay() !== 0) return `${data}T20:00`;
  d.setUTCDate(d.getUTCDate() - 1);
  return `${d.toISOString().slice(0, 10)}T22:00`;
}
/** '2026-12-31T22:00' em Brasília (UTC−3, sem horário de verão) -> milissegundos. */
export const deBrasilia = (local) => Date.parse(`${local}:00-03:00`);

function combinar(n, k) {
  if (k < 0 || k > n) return 0;
  let r = 1;
  for (let i = 1; i <= k; i++) r = (r * (n - k + i)) / i;
  return r;
}
/** Chance de um jogo de `m` dezenas ter `k` acertos ou mais. */
export function chanceDeUm(m, k) {
  let p = 0;
  for (let i = k; i <= 6; i++) p += combinar(m, i) * combinar(60 - m, 6 - i);
  return Math.min(1, p / combinar(60, 6));
}
/** Chance de o melhor de vários jogos ao acaso chegar a `k`. Aproximada: trata os jogos como independentes. */
export const chanceDoMelhor = (tamanhos, k) => 1 - tamanhos.reduce((q, m) => q * (1 - chanceDeUm(m, k)), 1);

/** Os jogos de um aparelho que valem no concurso e quantos chegaram depois do prazo.
 *  Os do Caderno valem no concurso anotado; os Salvos, em qualquer um. O mesmo jogo conta uma vez. */
export function inscritos({ dados, chegou, concurso, limite, soCaderno }) {
  const vistos = new Map();
  const ver = (j, k) => {
    const c = chave(j.dezenas);
    vistos.set(c, Math.min(vistos.get(c) ?? Infinity, chegou(k)));
  };
  dados.caderno.filter((j) => j.concurso === concurso).forEach((j) => ver(j, doCaderno(j)));
  if (!soCaderno) dados.salvos.colecoes.forEach((c) => c.jogos.forEach((j) => ver(j, doSalvo(j))));
  const valem = [...vistos].filter(([, t]) => t <= limite).map(([c]) => c.split('-').map(Number));
  return { jogos: valem, atrasados: vistos.size - valem.length };
}

/** Ordena pelo maior acerto. Mesmo acerto, mesma posição: não há desempate. */
export function classificar(lista, sorteadas) {
  const s = new Set(sorteadas);
  const linhas = lista.map(({ jogos, ...quem }) => {
    const com = jogos.map((d) => ({ dezenas: d, acertos: d.filter((n) => s.has(n)).length }));
    const melhor = com.length ? Math.max(...com.map((j) => j.acertos)) : null;
    const melhores = com.filter((j) => j.acertos === melhor);
    return { ...quem, jogos: jogos.length, melhor, quantos: melhores.length, melhores: melhores.slice(0, 3),
      chance: melhor === null ? null : chanceDoMelhor(jogos.map((d) => d.length), melhor) };
  }).sort((a, b) => (b.melhor ?? -1) - (a.melhor ?? -1) || a.numero - b.numero);
  linhas.forEach((l) => { l.posicao = l.melhor === null ? null : 1 + linhas.filter((x) => x.melhor > l.melhor).length; });
  return linhas;
}
