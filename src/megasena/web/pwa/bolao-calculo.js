// Contas e link do bolão. Puro: não usa a tela, o motor nem o localStorage.
//
// O link leva tudo depois do '#', que o navegador nunca manda ao servidor:
//   #/bolao?v=1&c=3100&t=v&q=20&p=4200&j=070c16…-0102…&k=1a2b3c4d
//   c concurso · t tipo (v = Virada, c = comum) · q total de cotas · p valor da cota em centavos
//   j jogos (dois dígitos por dezena, separados por '-') · k conferência contra link cortado
// Nomes de participantes não entram. O `k` pega link cortado ou alterado sem querer; não é
// assinatura, e por isso o app avisa que o link não vale como comprovante.

export const MAX_JOGOS = 30;
export const MIN_COTAS = 2;
export const MAX_COTAS = 100;
const FAIXA_NUM = { sena: 1, quina: 2, quadra: 3 };

export function comb(n, k) {
  if (k < 0 || k > n) return 0;
  let r = 1;
  for (let i = 1; i <= k; i++) r = (r * (n - k + i)) / i;
  return Math.round(r);
}

/** Apostas simples premiadas num jogo de n dezenas com k acertos (igual a caderno.py). */
export const faixas = (n, k) => ({
  sena: comb(k, 6),
  quina: comb(k, 5) * comb(n - k, 1),
  quadra: comb(k, 4) * comb(n - k, 2),
});

const centavos = (v) => Math.round(v * 100);

/** Parte de quem tem `minhas` de `total` cotas, sem passar do centavo. */
export const parte = (valor, minhas, total) => Math.floor((centavos(valor) * minhas) / total) / 100;

function validar(b) {
  const inteiro = (v, a, z, nome) => {
    if (!Number.isInteger(v) || v < a || v > z) throw new Error(`${nome} deve ser de ${a} a ${z}`);
  };
  inteiro(b.concurso, 1, 99999, 'o número do concurso');
  inteiro(b.cotas, MIN_COTAS, MAX_COTAS, 'o total de cotas');
  inteiro(b.valorCota, 0, 1e9, 'o valor da cota');
  if (!b.jogos.length) throw new Error('o bolão precisa de pelo menos um jogo');
  if (b.jogos.length > MAX_JOGOS) throw new Error(`o bolão aceita até ${MAX_JOGOS} jogos`);
  const vistos = new Set();
  for (const j of b.jogos) {
    if (j.length < 6 || j.length > 20 || new Set(j).size !== j.length
      || j.some((d) => !Number.isInteger(d) || d < 1 || d > 60)) throw new Error('cada jogo tem de 6 a 20 dezenas diferentes, de 1 a 60');
    const chave = j.join('-');
    if (vistos.has(chave)) throw new Error('há um jogo repetido no bolão');
    vistos.add(chave);
  }
  return b;
}

/** FNV-1a de 32 bits, só para notar um link cortado ou digitado errado. */
function marca(texto) {
  let h = 0x811c9dc5;
  for (let i = 0; i < texto.length; i++) h = Math.imul(h ^ texto.charCodeAt(i), 0x01000193);
  return (h >>> 0).toString(16).padStart(8, '0');
}

/** Bolão -> a parte do endereço depois do '#'. */
export function paraLink({ concurso, virada, cotas, valorCota, jogos }) {
  const b = validar({ concurso, cotas, valorCota, jogos: jogos.map((j) => [...j].sort((x, y) => x - y)) });
  const corpo = `v=1&c=${b.concurso}&t=${virada ? 'v' : 'c'}&q=${b.cotas}&p=${b.valorCota}`
    + `&j=${b.jogos.map((j) => j.map((d) => String(d).padStart(2, '0')).join('')).join('-')}`;
  return `#/bolao?${corpo}&k=${marca(corpo)}`;
}

/** O que vem depois do '?' -> bolão. Lança erro com texto para mostrar à pessoa. */
export function doLink(consulta) {
  const m = /^(v=(\d+)&c=(\d{1,5})&t=([vc])&q=(\d{1,3})&p=(\d{1,10})&j=([\d-]+))&k=([0-9a-f]{8})(?:&.*)?$/.exec(consulta);
  if (!m) {
    if (/^v=(?!1&)\d+&/.test(consulta)) throw new Error('Este link foi feito numa versão mais nova do app. Atualize a página.');
    throw new Error('O link está incompleto ou foi alterado.');
  }
  if (m[2] !== '1') throw new Error('Este link foi feito numa versão mais nova do app. Atualize a página.');
  if (marca(m[1]) !== m[8]) throw new Error('O link está incompleto ou foi alterado.');
  const jogos = m[7].split('-').map((t) => {
    if (t.length % 2) throw new Error('O link está incompleto ou foi alterado.');
    return (t.match(/../g) || []).map(Number);
  });
  return {
    ...validar({ concurso: Number(m[3]), cotas: Number(m[5]), valorCota: Number(m[6]), jogos }),
    virada: m[4] === 'v', marca: m[8],
  };
}

export const apostas = (jogos) => jogos.reduce((s, j) => s + comb(j.length, 6), 0);

/** Valor da cota em centavos, arredondado para cima para o bolão fechar. */
export const valorSugerido = (jogos, cotas, preco) => Math.ceil((apostas(jogos) * centavos(preco)) / cotas);

/**
 * Confere os jogos. `resultado` é {dezenas, rateio: [{faixa, premio}]} (faixa 1..3 ou o nome),
 * ou null antes do sorteio. Com acerto premiado e rateio vazio, `pendente` fica verdadeiro.
 * A parte é calculada jogo a jogo, como no Caderno, para os dois mostrarem o mesmo valor.
 */
export function conferir(bolao, resultado, minhas = 0) {
  if (!resultado) return { jogos: bolao.jogos.map((dezenas) => ({ dezenas, acertos: [] })), sorteado: false };
  const sorteadas = new Set(resultado.dezenas);
  const premio = {};
  for (const r of resultado.rateio || []) premio[FAIXA_NUM[r.faixa] ?? r.faixa] = r.premio;
  let pendente = false, totalCent = 0, parteCent = 0;
  const jogos = bolao.jogos.map((dezenas) => {
    const acertos = dezenas.filter((d) => sorteadas.has(d));
    const fx = faixas(dezenas.length, acertos.length);
    let valor = 0;
    for (const [nome, qtd] of Object.entries(fx)) {
      if (!qtd) continue;
      const p = premio[FAIXA_NUM[nome]];
      if (p == null) { valor = null; break; }
      valor += qtd * centavos(p);
    }
    if (valor == null) pendente = true;
    else {
      totalCent += valor;
      parteCent += Math.floor((valor * minhas) / bolao.cotas);
    }
    return { dezenas, acertos, faixas: fx, premio: valor == null ? null : valor / 100 };
  });
  return { jogos, sorteado: true, pendente, premio: totalCent / 100, parte: parteCent / 100 };
}

/** Reparte o que a pessoa pagou entre os jogos, na proporção do custo; a soma fecha no centavo. */
export function repartir(pagoCent, jogos) {
  const total = apostas(jogos);
  const partes = jogos.map((j) => Math.floor((pagoCent * comb(j.length, 6)) / total));
  partes[0] += pagoCent - partes.reduce((s, v) => s + v, 0);
  return partes.map((v) => v / 100);
}
