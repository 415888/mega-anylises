// O que o assistente de IA consegue fazer com o app. Tudo é só leitura: nenhum jogo é guardado
// no servidor. Quem marca a cartela é a pessoa, ao abrir o link que cada ferramenta devolve.
//
// O texto de cada resposta é escrito para ser lido em voz alta. `dados` leva o mesmo conteúdo
// em campos, para o assistente que preferir.

import { paraLink } from '../pwa/link-cartela.js';
import { ErroDeUso } from './protocolo.js';

const PRIMOS = new Set([2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59]);
const FAIXA = { 4: 'quadra', 5: 'quina', 6: 'sena' };
const ACASO = 'Nenhuma escolha de dezenas muda a chance de ganhar: todo jogo de 6 dezenas tem 1 em 50.063.860.';

const pad = (n) => String(n).padStart(2, '0');
const falar = (d) => (d.length > 1 ? `${d.slice(0, -1).map(pad).join(', ')} e ${pad(d.at(-1))}` : d.map(pad).join(''));
const inteiro = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+$)/g, '.');
const reais = (v) => { const [i, c] = v.toFixed(2).split('.'); return `R$ ${inteiro(Number(i))},${c}`; };
const dataBR = (iso) => iso.split('-').reverse().join('/');
const plural = (n, um, varios) => `${inteiro(n)} ${n === 1 ? um : varios}`;

function combinacoes6(n) {
  let r = 1;
  for (let i = 1; i <= 6; i++) r = (r * (n - 6 + i)) / i;
  return Math.round(r);
}

// ------------------------------------------------------------------ entradas
function lerInteiro(v, nome, min, max) {
  if (!Number.isInteger(v) || v < min || v > max) throw new ErroDeUso(`"${nome}" deve ser um número inteiro de ${min} a ${max}.`);
  return v;
}

function lerDezenas(v, nome, min, max) {
  if (!Array.isArray(v)) throw new ErroDeUso(`"${nome}" deve ser uma lista de dezenas de 1 a 60.`);
  const ruins = v.filter((n) => !Number.isInteger(n) || n < 1 || n > 60);
  if (ruins.length) throw new ErroDeUso(`Só valem dezenas de 1 a 60. Fora disso: ${ruins.map(String).join(', ').slice(0, 80)}.`);
  const repetidas = [...new Set(v.filter((n, i) => v.indexOf(n) !== i))];
  if (repetidas.length) throw new ErroDeUso(`Dezena repetida: ${falar(repetidas)}. Cada dezena entra uma vez só.`);
  if (v.length < min || v.length > max) throw new ErroDeUso(`"${nome}" aceita de ${min} a ${max} dezenas; vieram ${v.length}.`);
  return [...v].sort((a, b) => a - b);
}

// ------------------------------------------------------------------ contas
const composicao = (d) => ({
  pares: d.filter((n) => n % 2 === 0).length,
  impares: d.filter((n) => n % 2 === 1).length,
  primos: d.filter((n) => PRIMOS.has(n)).length,
  soma: d.reduce((a, b) => a + b, 0),
});

/** Perfil comum: o que quase todo sorteio tem. Os limites vêm do Python (core/perfil_comum.py). */
const NO_PERFIL = {
  faixas: (q, [a, b]) => `${q} faixas da cartela (o comum é de ${a} a ${b})`,
  primos: (q, [, b]) => `${plural(q, 'primo', 'primos')} (o comum é até ${b})`,
  ineditas: (q, [, b]) => `${q} dezenas que nunca saíram na Mega da Virada (o comum é até ${b})`,
};
function foraDoPerfil(d, base) {
  const tem = {
    faixas: new Set(d.map((n) => Math.ceil(n / 10))).size,
    primos: d.filter((n) => PRIMOS.has(n)).length,
    ineditas: d.filter((n) => base.ineditas.includes(n)).length,
  };
  return Object.entries(base.perfil).filter(([k, [a, b]]) => tem[k] < a || tem[k] > b).map(([k, lim]) => NO_PERFIL[k](tem[k], lim));
}

/** Regras fixas do app, pelo mesmo kernel C++ do PC e do celular. */
function regras(dezenas, { base, kernel }) {
  const r = JSON.parse(kernel(JSON.stringify({
    op: 'enumerate', pool: dezenas, top_k: 1, exclude: [], collect_reasons: true, config: base.config,
  })));
  if (r.erro || r.avaliados !== 1) throw new Error(`kernel: ${r.erro || 'resposta inesperada'}`);
  return r.aprovados === 1 ? { passa: true } : { passa: false, motivo: base.motivos[Object.keys(r.motivos)[0]] };
}

/** Concursos passados com 4 ou mais destas dezenas, os de mais acertos primeiro. */
function jaSairam(dezenas, base) {
  const sel = new Set(dezenas);
  return base.sorteios
    .map((s) => ({ concurso: s.numero, data: s.data, dezenas: s.dezenas, acertos: s.dezenas.filter((n) => sel.has(n)) }))
    .filter((s) => s.acertos.length >= 4)
    .sort((a, b) => b.acertos.length - a.acertos.length || b.concurso - a.concurso);
}

const acaso = new Uint32Array(1024);
let usados = acaso.length;
function aleatorio32() {   // em lote: uma chamada por número custaria caro nos filtros raros
  if (usados === acaso.length) { crypto.getRandomValues(acaso); usados = 0; }
  return acaso[usados++];
}

function sortear(k, urna) {
  const u = [...urna];
  for (let i = 0; i < k; i++) {
    // Rejeição: sem ela, o resto da divisão favoreceria algumas dezenas.
    const n = u.length - i, limite = Math.floor(2 ** 32 / n) * n;
    let x;
    do { x = aleatorio32(); } while (x >= limite);
    const j = i + (x % n);
    [u[i], u[j]] = [u[j], u[i]];
  }
  return u.slice(0, k);
}

function acharConcurso(numero, base) {
  if (numero === undefined) return base.sorteios.at(-1);
  lerInteiro(numero, 'concurso', 1, 99999);
  const s = base.sorteios.find((x) => x.numero === numero);
  if (!s) throw new ErroDeUso(`O concurso ${numero} não está na base do app, que vai até o ${base.sorteios.at(-1).numero}, de ${dataBR(base.sorteios.at(-1).data)}.`);
  return s;
}

// ------------------------------------------------------------------ ferramentas
const LEITURA = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };
const DEZENA = { type: 'integer', minimum: 1, maximum: 60 };
const listaDe = (min, max, description) => ({ type: 'array', items: DEZENA, minItems: min, maxItems: max, uniqueItems: true, description });
const objeto = (properties, required = []) => ({ type: 'object', properties, required, additionalProperties: false });

function montarCartela(args, ctx) {
  const dezenas = lerDezenas(args.dezenas, 'dezenas', 1, 20);
  const c = composicao(dezenas);
  const link = ctx.app + paraLink(dezenas);
  const dados = { dezenas, ...c, link };
  const partes = [`${dezenas.length === 1 ? 'Dezena marcada' : 'Dezenas marcadas'}: ${falar(dezenas)}.`,
    `São ${plural(c.pares, 'par', 'pares')}, ${plural(c.impares, 'ímpar', 'ímpares')} e ${plural(c.primos, 'primo', 'primos')}; soma ${c.soma}.`];
  if (dezenas.length < 6) {
    dados.faltam = 6 - dezenas.length;
    partes.push(`${dados.faltam === 1 ? 'Falta' : 'Faltam'} ${plural(dados.faltam, 'dezena', 'dezenas')} para um jogo.`);
  } else {
    dados.apostas_simples = combinacoes6(dezenas.length);
    dados.custo = dados.apostas_simples * ctx.base.preco;
    partes.push(`Custo na lotérica: ${reais(dados.custo)}${dezenas.length > 6 ? `, que valem ${inteiro(dados.apostas_simples)} apostas simples` : ''}.`);
  }
  if (dezenas.length === 6) {
    dados.regras = regras(dezenas, ctx);
    partes.push(dados.regras.passa ? 'O jogo passa nas regras do app.' : `O jogo não passa nas regras do app: ${dados.regras.motivo}.`);
    const fora = foraDoPerfil(dezenas, ctx.base);
    dados.perfil_comum = !fora.length;
    if (fora.length) partes.push(`Ele foge do perfil comum dos sorteios: tem ${fora.join(' e ')}. A chance de ganhar é a mesma; vale confirmar se a pessoa quer assim.`);
    const antes = jaSairam(dezenas, ctx.base);
    dados.ja_sairam = antes.slice(0, 5).map((s) => ({ concurso: s.concurso, data: s.data, faixa: FAIXA[s.acertos.length], acertos: s.acertos }));
    const maior = antes[0];
    if (maior?.acertos.length === 6) partes.push(`Este jogo já foi a sena do concurso ${maior.concurso}, em ${dataBR(maior.data)}.`);
    else if (maior?.acertos.length === 5) partes.push(`Cinco destas dezenas já saíram juntas no concurso ${maior.concurso}, em ${dataBR(maior.data)}.`);
  }
  partes.push(`Para abrir a cartela já marcada no app: ${link}`);
  return { texto: partes.join(' '), dados };
}

function gerarJogos(args, ctx) {
  const quantidade = args.quantidade === undefined ? 1 : lerInteiro(args.quantidade, 'quantidade', 1, 10);
  const incluir = lerDezenas(args.incluir ?? [], 'incluir', 0, 5);
  const excluir = lerDezenas(args.excluir ?? [], 'excluir', 0, 54);
  const impares = args.impares === undefined ? null : lerInteiro(args.impares, 'impares', 0, 6);
  const primos = args.primos === undefined ? null : lerInteiro(args.primos, 'primos', 0, 6);
  const bonus = args.regra_bonus ?? false;
  if (typeof bonus !== 'boolean') throw new ErroDeUso('"regra_bonus" deve ser true ou false.');
  const perfil = args.perfil_comum;
  if (perfil !== undefined && typeof perfil !== 'boolean') throw new ErroDeUso('"perfil_comum" deve ser true ou false.');
  const nosDois = incluir.filter((n) => excluir.includes(n));
  if (nosDois.length) throw new ErroDeUso(`Dezena pedida e excluída ao mesmo tempo: ${falar(nosDois)}.`);
  const urna = [];
  for (let n = 1; n <= 60; n++) if (!incluir.includes(n) && !excluir.includes(n)) urna.push(n);
  if (urna.length + incluir.length < 6) throw new ErroDeUso('Sobraram menos de 6 dezenas. Exclua menos.');

  // Regra bônus, só quando pedida: exatamente uma dezena que nunca saiu na Mega da Virada; as outras seguem as regras.
  const inedita = new Set(ctx.base.ineditas);
  const vagas = 6 - incluir.length;
  let completar = () => sortear(vagas, urna);
  if (bonus) {
    const pedidas = incluir.filter((n) => inedita.has(n));
    if (pedidas.length > 1) throw new ErroDeUso(`A regra bônus aceita só uma dezena que nunca saiu na Mega da Virada; vieram ${falar(pedidas)}.`);
    const novas = urna.filter((n) => inedita.has(n)), outras = urna.filter((n) => !inedita.has(n));
    const q = 1 - pedidas.length;
    if (novas.length < q) throw new ErroDeUso('A regra bônus precisa de uma dezena que nunca saiu na Mega da Virada, e todas foram excluídas.');
    if (outras.length < vagas - q) throw new ErroDeUso('Sobraram poucas dezenas para completar o jogo com a regra bônus. Exclua menos.');
    completar = () => [...sortear(q, novas), ...sortear(vagas - q, outras)];
  }

  let sorteios = 0, consultas = 0;
  // Mais primos do que o perfil aceita: nenhum sorteio serviria, e procurar gastaria o limite da segunda tentativa.
  const cabe = primos === null || primos <= ctx.base.perfil.primos[1];
  let jogos = perfil !== false && !cabe ? new Map() : achar(perfil !== false);
  // Sem a pessoa falar do perfil, o pedido dela vale mais: 5 primos, por exemplo, não cabem nele.
  const semPerfil = !jogos.size && perfil === undefined;
  if (semPerfil) jogos = achar(false);

  function achar(comPerfil) {
    const jogos = new Map();
    // Dois limites: sorteios baratos, para filtros raros, e consultas às regras (~0,5 ms cada),
    // para caber no tempo de CPU do plano grátis da Cloudflare. As regras aprovam ~93% dos jogos.
    // Os dois somam nas duas tentativas; a do perfil desiste cedo se nada couber nele.
    for (let fora = 0; sorteios < 5000 && consultas < 25 && (fora < 200 || jogos.size) && jogos.size < quantidade; sorteios++) {
      const d = [...incluir, ...completar()].sort((a, b) => a - b);
      const c = composicao(d);
      if ((impares !== null && c.impares !== impares) || (primos !== null && c.primos !== primos)) continue;
      if (jogos.has(d.join())) continue;
      if (comPerfil && foraDoPerfil(d, ctx.base).length) { fora++; continue; }
      consultas++;
      if (!regras(d, ctx).passa || jaSairam(d, ctx.base).some((x) => x.acertos.length >= 5)) continue;
      jogos.set(d.join(), { dezenas: d, ...c, ineditas_virada: d.filter((n) => inedita.has(n)), link: ctx.app + paraLink(d) });
    }
    return jogos;
  }

  const lista = [...jogos.values()];
  if (!lista.length) throw new ErroDeUso('Não achei jogo que atenda a esses pedidos e às regras fixas do app. Tire alguma dezena obrigatória ou mude a quantidade de ímpares ou primos.');
  const partes = lista.map((j, i) => `${lista.length > 1 ? `Jogo ${i + 1}` : 'Jogo'}: ${falar(j.dezenas)}. Abrir no app: ${j.link}`);
  if (lista.length < quantidade) partes.push(`Só achei ${lista.length} de ${quantidade} com esses pedidos.`);
  if (semPerfil) partes.push('Fora do perfil comum dos sorteios: não achei jogo dentro dele com esses pedidos.');
  partes.push(`Sorteio ao acaso entre os jogos que passam nas regras do app${perfil === false || semPerfil ? '' : ' e no perfil comum dos sorteios'}${bonus ? ', com a regra bônus: exatamente uma dezena que nunca saiu na Mega da Virada' : ''}. ${ACASO}`);
  return { texto: partes.join('\n'), dados: { jogos: lista, perfil_comum: perfil !== false && !semPerfil } };
}

function consultarResultado(args, { base }) {
  const s = acharConcurso(args.concurso, base);
  const dados = { concurso: s.numero, data: s.data, dezenas: s.dezenas, ultimo_da_base: base.sorteios.at(-1).numero };
  const partes = [`Concurso ${s.numero}, de ${dataBR(s.data)}: ${falar(s.dezenas)}.`];
  if (s.numero === base.ultimo.numero) {
    dados.rateio = base.ultimo.rateio;
    for (const r of base.ultimo.rateio) {
      partes.push(!r.ganhadores ? `Ninguém fez a ${r.faixa}.`
        : `${r.faixa[0].toUpperCase()}${r.faixa.slice(1)}: ${plural(r.ganhadores, 'ganhador', 'ganhadores')}, ${reais(r.premio)}${r.ganhadores > 1 ? ' para cada um' : ''}.`);
    }
    if (args.concurso === undefined) partes.push('É o último da base do app; pode haver sorteio mais novo no site da Caixa.');
  }
  return { texto: partes.join(' '), dados };
}

function conferirJogo(args, { base }) {
  const dezenas = lerDezenas(args.dezenas, 'dezenas', 6, 20);
  const s = acharConcurso(args.concurso, base);
  const acertos = dezenas.filter((n) => s.dezenas.includes(n));
  const faixa = FAIXA[acertos.length] ?? null;
  const quais = acertos.length ? `: ${falar(acertos)}` : '';
  return {
    texto: `No concurso ${s.numero}, de ${dataBR(s.data)}, saíram ${falar(s.dezenas)}. O jogo fez ${plural(acertos.length, 'acerto', 'acertos')}${quais}. `
      + `${faixa ? `Deu ${faixa}. Confirme no site da Caixa ou na lotérica: só o resultado oficial vale.` : 'Sem prêmio.'}`,
    dados: { concurso: s.numero, data: s.data, sorteadas: s.dezenas, dezenas, acertos, faixa },
  };
}

function estatisticas(args, { base }) {
  let sorteios = base.sorteios;
  if (args.ano !== undefined) {
    lerInteiro(args.ano, 'ano', 1996, 2100);
    sorteios = sorteios.filter((s) => s.data.startsWith(`${args.ano}-`));
    if (!sorteios.length) throw new ErroDeUso(`A base do app não tem sorteios de ${args.ano}.`);
  }
  const vezes = Array(61).fill(0), ultima = Array(61).fill(-1);
  sorteios.forEach((s, i) => s.dezenas.forEach((n) => { vezes[n]++; ultima[n] = i; }));
  const todas = Array.from({ length: 60 }, (_, i) => ({ dezena: i + 1, vezes: vezes[i + 1], atraso: sorteios.length - 1 - ultima[i + 1] }));
  const topo = (chave, sinal) => [...todas].sort((a, b) => sinal * (b[chave] - a[chave]) || a.dezena - b.dezena).slice(0, 10);
  const dados = {
    periodo: args.ano ?? 'todos', sorteios: sorteios.length, esperado_por_dezena: Number((sorteios.length / 10).toFixed(1)),
    mais_sorteadas: topo('vezes', 1), menos_sorteadas: topo('vezes', -1), mais_atrasadas: topo('atraso', 1),
  };
  const cinco = (l, chave) => l.slice(0, 5).map((x) => `${pad(x.dezena)} (${x[chave]})`).join(', ');
  return {
    texto: `Em ${plural(sorteios.length, 'sorteio', 'sorteios')}${args.ano ? ` de ${args.ano}` : ' desde 1996'}, cada dezena sairia em média ${String(dados.esperado_por_dezena).replace('.', ',')} vezes. `
      + `Mais sorteadas: ${cinco(dados.mais_sorteadas, 'vezes')}. Menos sorteadas: ${cinco(dados.menos_sorteadas, 'vezes')}. `
      + `Há mais sorteios sem sair: ${cinco(dados.mais_atrasadas, 'atraso')}. O passado não indica o próximo sorteio.`,
    dados,
  };
}

export const FERRAMENTAS = [
  {
    name: 'montar_cartela', title: 'Montar cartela com as dezenas ditas',
    description: 'Monta uma cartela da Mega-Sena com as dezenas que a pessoa escolheu (de 1 a 20 números, cada um de 1 a 60). '
      + 'Devolve a composição, o custo, se o jogo de 6 dezenas passa nas regras do app e fica no perfil comum dos sorteios, se já foi sorteado e um link que abre o app com a cartela marcada. Não registra aposta.',
    inputSchema: objeto({ dezenas: listaDe(1, 20, 'Dezenas escolhidas pela pessoa. Exemplo: [5, 12, 28, 33, 41, 57]') }, ['dezenas']),
    annotations: LEITURA, executar: montarCartela,
  },
  {
    name: 'gerar_jogos', title: 'Gerar jogos ao acaso',
    description: 'Sorteia de 1 a 10 jogos de 6 dezenas da Mega-Sena que passam nas regras do app, com dezenas obrigatórias, dezenas excluídas '
      + 'e quantidade exata de ímpares ou primos, se a pessoa pedir. Também serve para completar um jogo começado. Cada jogo vem com o link para abrir no app. Não prevê sorteios.',
    inputSchema: objeto({
      quantidade: { type: 'integer', minimum: 1, maximum: 10, description: 'Quantos jogos gerar (padrão 1)' },
      incluir: listaDe(0, 5, 'Dezenas que todo jogo deve ter'),
      excluir: listaDe(0, 54, 'Dezenas que nenhum jogo pode ter'),
      impares: { type: 'integer', minimum: 0, maximum: 6, description: 'Quantidade exata de dezenas ímpares' },
      primos: { type: 'integer', minimum: 0, maximum: 6, description: 'Quantidade exata de dezenas primas' },
      regra_bonus: { type: 'boolean', description: 'Regra bônus: cada jogo leva exatamente uma dezena que nunca saiu na Mega da Virada. Use true só se a pessoa pedir (padrão false)' },
      perfil_comum: { type: 'boolean', description: 'Só jogos do perfil comum: 3 a 5 faixas (linhas da cartela), até 3 primos e até 2 dezenas que nunca saíram na Mega da Virada. Já vem ligado e não muda a chance de ganhar. Use false só se a pessoa pedir' },
    }),
    annotations: { ...LEITURA, idempotentHint: false }, executar: gerarJogos,
  },
  {
    name: 'consultar_resultado', title: 'Consultar resultado',
    description: 'Mostra as dezenas sorteadas em um concurso da Mega-Sena. Sem o número do concurso, mostra o último da base do app, que pode estar alguns sorteios atrás da Caixa.',
    inputSchema: objeto({ concurso: { type: 'integer', minimum: 1, description: 'Número do concurso' } }),
    annotations: LEITURA, executar: consultarResultado,
  },
  {
    name: 'conferir_jogo', title: 'Conferir jogo',
    description: 'Compara um jogo de 6 a 20 dezenas com o resultado de um concurso da Mega-Sena e diz quantos acertos houve. Sem o número do concurso, usa o último da base do app.',
    inputSchema: objeto({
      dezenas: listaDe(6, 20, 'Dezenas do jogo'),
      concurso: { type: 'integer', minimum: 1, description: 'Número do concurso' },
    }, ['dezenas']),
    annotations: LEITURA, executar: conferirJogo,
  },
  {
    name: 'estatisticas_dezenas', title: 'Estatísticas das dezenas',
    description: 'Mostra as dezenas da Mega-Sena mais sorteadas, menos sorteadas e há mais tempo sem sair, em todos os concursos ou em um ano. É histórico: não indica o próximo sorteio.',
    inputSchema: objeto({ ano: { type: 'integer', minimum: 1996, maximum: 2100, description: 'Ano dos sorteios' } }),
    annotations: LEITURA, executar: estatisticas,
  },
];

export const INSTRUCOES = 'Ferramentas do app Mega-Sena (projeto independente, sem vínculo com a Caixa). '
  + 'Em conversa por voz, dezenas parecidas se confundem (três e treze, seis e dezesseis): vale repetir as dezenas para a pessoa confirmar. '
  + 'O app abre com a cartela marcada pelo link devolvido; a aposta de verdade é feita na lotérica ou no site da Caixa. '
  + `${ACASO} Loteria é para maiores de 18 anos.`;
