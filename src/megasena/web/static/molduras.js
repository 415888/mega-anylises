/* =====================================================================
   Mega-Sena — molduras e 12 quadrantes (aba Análise)

   Carregado antes do app.js e usa os utilitários dele ($, fmt, escapar…)
   só na hora de desenhar. "Quadrante" sozinho, no resto do site, são os 4
   cantos da regra 4; aqui são sempre "12 quadrantes", com códigos E1 a M4.
   ===================================================================== */

'use strict';

const NIVEIS = ['E', 'I', 'M'];
const NOME_MOLDURA = { externa: 'Externa', 'intermediária': 'Intermediária', miolo: 'Miolo' };
const modoMolduras = { visao: 'molduras', marcada: null };

/* 0 = externa, 1 = intermediária, 2 = miolo; canto: 1 alto esquerdo, 2 alto
   direito, 3 baixo esquerdo, 4 baixo direito. Igual a core/geometry.py. */
function parteDaDezena(n) {
  const linha = Math.floor((n - 1) / 10), coluna = (n - 1) % 10;
  const nivel = Math.min(linha, 5 - linha, coluna, 9 - coluna);
  return { nivel, id: `${NIVEIS[nivel]}${1 + (coluna >= 5) + 2 * (linha >= 3)}` };
}

const classeParte = (id, visao) => visao === 'molduras'
  ? `parte-nivel-${Object.keys(NOME_MOLDURA).indexOf(id)}` : `parte-${id}`;
const comSinal = (z, casas = 2) => {
  const v = Number(z.toFixed(casas));   // arredonda antes: −0,04 vira 0,0, sem sinal
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${fmtDec(Math.abs(v), casas)}`;
};
const nomeParte = id => NOME_MOLDURA[id] || id;
const amostraCor = (id, visao) => `<i class="amostra-parte ${classeParte(id, visao)}" aria-hidden="true"></i>`;

/* Quantas vezes saíram 0, 1, 2… por concurso (barras) contra o acaso: a curva
   é a Gaussiana de mesma média e desvio, e os pontos, a conta exata. */
function svgPorConcurso(itens, classe, titulo, nota) {
  const L = 300, A = 150, m = 16, base = A - 22, topoY = 20;
  const total = itens.reduce((s, i) => s + i.esperado, 0);
  const media = itens.reduce((s, i) => s + i.k * i.esperado, 0) / total;
  const dp = Math.sqrt(itens.reduce((s, i) => s + i.esperado * (i.k - media) ** 2, 0) / total);
  const normal = x => total * Math.exp(-0.5 * ((x - media) / dp) ** 2) / (dp * Math.sqrt(2 * Math.PI));
  const k0 = itens[0].k, passo = (L - 2 * m) / itens.length;
  const max = Math.max(...itens.map(i => Math.max(i.qtd, i.esperado)), normal(media)) * 1.04;
  const X = k => m + (k - k0 + 0.5) * passo, Y = v => base - v / max * (base - topoY);
  const barras = itens.map(i => `<g><title>${i.k}: ${fmt(i.qtd)} concursos, o acaso espera ${fmtDec(i.esperado, 1)}</title>
      <rect class="${classe}" x="${(X(i.k) - passo * .36).toFixed(1)}" y="${Y(i.qtd).toFixed(1)}" width="${(passo * .72).toFixed(1)}"
        height="${(base - Y(i.qtd)).toFixed(1)}" rx="2"/>
      <rect x="${(X(i.k) - passo / 2).toFixed(1)}" y="0" width="${passo.toFixed(1)}" height="${A}" fill="transparent"/>
      <text x="${X(i.k).toFixed(1)}" y="${A - 7}" text-anchor="middle">${i.k}</text></g>`).join('');
  let curva = '';
  for (let x = k0 - .5; x <= k0 + itens.length - .5 + 1e-9; x += .1)
    curva += `${curva ? 'L' : 'M'}${X(x).toFixed(1)},${Y(normal(x)).toFixed(1)}`;
  const pontos = itens.map(i => `<circle cx="${X(i.k).toFixed(1)}" cy="${Y(i.esperado).toFixed(1)}" r="3"/>`).join('');
  return `<figure class="grafico-parte"><figcaption>${titulo}<span>${nota}</span></figcaption>
    <svg viewBox="0 0 ${L} ${A}" role="img" aria-label="${titulo}: ${itens.map(i =>
      `${i.k}, ${fmt(i.qtd)} concursos`).join('; ')}">${barras}
      <line class="base" x1="${m}" x2="${L - m}" y1="${base}" y2="${base}"/>
      <path class="acaso" d="${curva}"/><g class="acaso-exato">${pontos}</g></svg></figure>`;
}

function corpoPartes(r) {
  const visao = modoMolduras.visao;
  const itens = r.molduras[visao];
  return `<table class="tabela-partes"><thead><tr><th>${visao === 'molduras' ? 'Moldura' : 'Quadrante'}</th>
      <th class="num">Saiu</th><th class="num">Esperado</th><th class="num">Desvio</th><th>Leitura</th></tr></thead>
    <tbody>${itens.map(i => `<tr data-parte="${i.id}">
      <td>${amostraCor(i.id, visao)}<strong>${nomeParte(i.id)}</strong></td>
      <td class="num">${fmt(i.saiu)}</td><td class="num">${fmtDec(i.esperado, 1)}</td>
      <td class="num">${comSinal(i.desvio)}</td>
      <td>${seloDecisao(i.fora)}</td></tr>`).join('')}</tbody></table>
    <p class="dica">Desvio é a distância do esperado, em desvios padrão. Comparando
      ${visao === 'molduras' ? '3 molduras' : '12 quadrantes'} de uma vez, só passa do acaso acima de
      ${fmtDec(r.molduras.limites[visao], 1)} para mais ou para menos.</p>`;
}

function detalheParte(r) {
  const item = r.molduras[modoMolduras.visao].find(i => i.id === modoMolduras.marcada);
  if (!item) return 'Clique numa dezena para ver os números da parte dela.';
  return `<b>${nomeParte(item.id)}</b> (${item.dezenas.length} dezenas): saiu ${fmt(item.saiu)} vezes em
    ${fmt(r.molduras.concursos)} concursos; o acaso espera ${fmtDec(item.esperado, 1)} (desvio ${comSinal(item.desvio)}).`;
}

function tabelaPadroesMoldura(m, umAno) {
  const nome = p => p.padrao.join('-');
  const linha = (rotulo, qtd, esperado, classe = '') => `<tr class="${classe}"><td>${rotulo}</td>
      <td class="num">${fmt(qtd)}</td><td class="num">${fmtPct(qtd / m.concursos, 1)}</td>
      <td class="num">${fmtPct(esperado / m.concursos, 1)}</td><td class="num">${comSinal(qtd - esperado, 1)}</td></tr>`;
  const cabeca = `<thead><tr><th>Padrão</th><th class="num">Sorteios</th><th class="num">% real</th>
      <th class="num">% acaso</th><th class="num">Real − esperado</th></tr></thead>`;
  const comuns = m.padroes.filter(p => p.comparavel), raros = m.padroes.filter(p => !p.comparavel);
  const soma = campo => raros.reduce((s, p) => s + p[campo], 0);
  const p = m.teste_padroes.p_valor;
  return `<div class="rolavel-x tabela-padroes"><table>${cabeca}<tbody>${comuns.map(p => linha(`<strong>${nome(p)}</strong>`, p.qtd, p.esperado)).join('')}
      ${raros.length ? linha(`Demais ${raros.length} padrões`, soma('qtd'), soma('esperado'), 'demais') : ''}</tbody></table></div>
    ${raros.length ? `<details><summary class="dica">Ver os ${raros.length} padrões raros, que o acaso daria menos de 5 vezes</summary>
      <div class="rolavel-x tabela-padroes"><table>${cabeca}<tbody>${raros.map(p => linha(nome(p), p.qtd, p.esperado)).join('')}</tbody></table></div></details>` : ''}
    <p class="dica">${p === null ? 'São poucos concursos para testar os padrões.'
      : `Todos os padrões juntos: p = ${fmtP(p)} ${seloDecisao(p < 0.05)}${umAno
        ? ' No puro acaso, cerca de 1 ano em cada 20 fica abaixo de 0,05.' : ''}`}</p>`;
}

function cartaoMolduras(r) {
  const m = r.molduras;
  if (!m) return '';
  const fichas = estado.matriz.map(d => `<button class="dezena" type="button" data-n="${d.n}"
    style="grid-row:${7 - d.y};grid-column:${d.x}">${dd(d.n)}</button>`).join('');
  const dezenas = i => `${fmtDec(i.esperado / m.concursos, 1)} por concurso no acaso`;
  return `
    <div class="cartao" id="cartao-molduras" style="margin-bottom:22px">
      <h2 class="cartao-titulo">Molduras e quadrantes</h2>
      <p class="cartao-sub">${fmt(m.concursos)} concursos de ${escapar(r.fonte)}. A cartela tem 3 molduras: externa,
        intermediária e miolo. Os eixos cortam cada uma em 4 cantos e formam os 12 quadrantes, de E1 a M4.</p>
      <div class="segmentado" role="group" aria-label="O que pintar na cartela">
        <button type="button" data-visao="molduras">3 molduras</button>
        <button type="button" data-visao="quadrantes">12 quadrantes</button>
      </div>
      <div class="partes-lado">
        <div class="matriz-envolucro">
          <div class="cartela" id="cartela-molduras" role="group" aria-label="Cartela das molduras e quadrantes">${fichas}${TRACOS}</div>
          <p class="dica" id="detalhe-parte" aria-live="polite"></p>
        </div>
        <div id="tabela-partes" class="rolavel-x"></div>
      </div>
      <h3 class="secao-titulo">Quantas dezenas por concurso</h3>
      <p class="dica legenda-acaso"><i class="traco-acaso" aria-hidden="true"></i> Gaussiana do acaso
        <i class="ponto-acaso" aria-hidden="true"></i> conta exata. As barras são os concursos reais.</p>
      <div class="graficos-partes">
        ${m.molduras.map((i, j) => svgPorConcurso(i.por_concurso, `parte-nivel-${j}`, nomeParte(i.id), dezenas(i))).join('')}
        ${svgPorConcurso(m.ocupados, 'parte-neutra', 'Quadrantes ocupados', 'quantos dos 12 têm ao menos uma dezena')}
      </div>
      <h3 class="secao-titulo">Os 28 padrões externa-intermediária-miolo</h3>
      ${tabelaPadroesMoldura(m, Boolean(r.periodo?.ano))}
      <div class="aviso info">Descreve o que já saiu e não prevê o próximo sorteio.${r.fonte === 'jogos salvos'
        ? ' Jogos salvos são escolhidos, não sorteados: aqui o desvio mostra as suas preferências, não um viés do sorteio.' : ''}</div>
    </div>`;
}

/* Pinta a cartela e a tabela na visão escolhida, que segue ligada ao trocar o ano. */
function pintarMolduras() {
  const r = estado.ultimaAnalise;
  if (!r?.molduras || !$('#cartao-molduras')) return;
  const { visao, marcada } = modoMolduras;
  $$('#cartao-molduras [data-visao]').forEach(b =>
    b.setAttribute('aria-pressed', String(b.dataset.visao === visao)));
  $$('#cartela-molduras .dezena').forEach(botao => {
    const id = parteVista(Number(botao.dataset.n));
    botao.className = `dezena ${classeParte(id, visao)}`;
    botao.classList.toggle('parte-marcada', id === marcada);
    botao.setAttribute('aria-label', `Dezena ${botao.dataset.n}, ${nomeParte(id)}`);
  });
  $('#tabela-partes').innerHTML = corpoPartes(r);
  $$('#tabela-partes [data-parte]').forEach(l => l.classList.toggle('marcada', l.dataset.parte === marcada));
  $('#detalhe-parte').innerHTML = detalheParte(r);
}

function parteVista(n) {
  const parte = parteDaDezena(n);
  return modoMolduras.visao === 'molduras' ? Object.keys(NOME_MOLDURA)[parte.nivel] : parte.id;
}

function clicarMolduras(evento) {
  const visao = evento.target.closest('#cartao-molduras [data-visao]')?.dataset.visao;
  const ficha = evento.target.closest('#cartela-molduras .dezena');
  if (visao) Object.assign(modoMolduras, { visao, marcada: null });
  else if (ficha) {
    const id = parteVista(Number(ficha.dataset.n));
    modoMolduras.marcada = modoMolduras.marcada === id ? null : id;
  } else return;
  pintarMolduras();
}

/* ============================================================= ano a ano */
const anosMolduras = { dados: null, visao: 'molduras', comparar: [null, null] };

async function carregarAnosMolduras() {
  try {
    const r = await api('/molduras/anos');
    if (!r.anos.length) throw new Error('o banco não tem sorteios');
    anosMolduras.dados = r;
    const anos = r.anos.map(a => a.ano);
    anosMolduras.comparar = anosMolduras.comparar.map((a, i) =>
      anos.includes(a) ? a : anos[Math.max(0, anos.length - 2 + i)]);
    renderAnosMolduras();
    await iniciarGrafo();
  } catch (erro) {
    $('#res-anos').innerHTML = `<div class="aviso">${escapar(erro.message)}</div>`;
  }
}

/* Azul abaixo do esperado, vermelho acima; a cor cheia é o limite do acaso. */
function corDesvio(z, limite) {
  const forca = Math.min(Math.abs(z) / limite, 1) * .6;
  return `rgba(${z < 0 ? '0,112,192' : '208,32,32'},${forca.toFixed(3)})`;
}

function renderAnosMolduras() {
  const { dados: r, visao } = anosMolduras;
  const partes = r.partes[visao], limite = r.limites_anos[visao];
  const celulas = (linha, lim) => partes.map((id, j) => {
    const v = linha[visao], z = v.desvio[j];
    return `<td class="cel${Math.abs(z) > lim ? ' fora' : ''}" style="background:${corDesvio(z, lim)}"
      title="${nomeParte(id)}: saiu ${fmt(v.saiu[j])}, esperado ${fmtDec(v.esperado[j], 1)}">${comSinal(z, 1)}</td>`;
  }).join('');
  const linhas = [...r.anos].reverse().map(a => `<tr>
      <th scope="row"><button type="button" class="ano-link" data-ano="${a.ano}"
        title="Abrir ${a.ano} no cartão Molduras e quadrantes">${a.ano}</button></th>
      <td class="num">${fmt(a.concursos)}${a.completo ? '' : '<span class="parcial">em andamento</span>'}</td>
      ${celulas(a, limite)}</tr>`).join('');
  const fora = r.anos.reduce((s, a) => s + a[visao].desvio.filter(z => Math.abs(z) > limite).length, 0);

  $('#res-anos').innerHTML = `
    <p class="cartao-sub">De ${r.anos[0].ano} a ${r.anos[r.anos.length - 1].ano}, até o concurso ${fmt(r.ultimo_concurso)}.
      Cada número é o desvio daquele ano: quanto saiu a mais ou a menos do que o acaso espera, em desvios padrão.
      Clique num ano para abrir os detalhes dele.</p>
    <div class="linha-anos">
      <div class="segmentado" role="group" aria-label="Colunas da grade">
        <button type="button" data-visao-ano="molduras" aria-pressed="${visao === 'molduras'}">3 molduras</button>
        <button type="button" data-visao-ano="quadrantes" aria-pressed="${visao === 'quadrantes'}">12 quadrantes</button>
      </div>
      <a class="botao botao-neutro" href="/api/molduras/anos.csv" download>Baixar CSV</a>
      <span class="escala-desvio">saiu menos <i aria-hidden="true"></i> saiu mais</span>
    </div>
    <div class="rolavel-x"><table class="grade-anos">
      <thead><tr><th>Ano</th><th class="num">Concursos</th>${partes.map(p => `<th>${nomeParte(p)}</th>`).join('')}</tr></thead>
      <tbody>${linhas}</tbody>
      <tfoot><tr><th scope="row">Todos</th><td class="num">${fmt(r.total.concursos)}</td>${celulas(r.total, r.limites[visao])}</tr></tfoot>
    </table></div>
    <p class="dica">São ${fmt(partes.length * r.anos.length)} comparações na grade, então só passa do acaso um desvio acima de
      ${fmtDec(limite, 1)}. ${fora ? `${fora} ${fora === 1 ? 'casa passa' : 'casas passam'} disso, com contorno.` : 'Nenhuma casa passa disso.'}
      Na linha "Todos" o limite é ${fmtDec(r.limites[visao], 1)}.</p>
    <h3 class="secao-titulo">Dois anos lado a lado</h3>
    <div id="comparar-anos"></div>`;
  renderComparacao();
}

function renderComparacao() {
  const { dados: r, visao, comparar } = anosMolduras;
  const escolhidos = comparar.map(ano => r.anos.find(a => a.ano === ano));
  const escolha = i => `<label>${i ? 'com' : 'Comparar'} <select data-comparar="${i}">${[...r.anos].reverse().map(a =>
    `<option value="${a.ano}" ${a.ano === comparar[i] ? 'selected' : ''}>${a.ano}</option>`).join('')}</select></label>`;
  const limite = r.limites[visao];
  $('#comparar-anos').innerHTML = `
    <div class="linha-anos">${escolha(0)}${escolha(1)}</div>
    <div class="rolavel-x"><table class="tabela-comparar">
      <thead><tr><th rowspan="2">${visao === 'molduras' ? 'Moldura' : 'Quadrante'}</th>${escolhidos.map(a =>
        `<th colspan="3" class="grupo">${a.ano} · ${fmt(a.concursos)} concursos${a.completo ? '' : ' até agora'}</th>`).join('')}</tr>
        <tr>${escolhidos.map(() => '<th class="num grupo">Saiu</th><th class="num">Esperado</th><th class="num">Desvio</th>').join('')}</tr></thead>
      <tbody>${r.partes[visao].map((id, j) => `<tr><td>${amostraCor(id, visao)}<strong>${nomeParte(id)}</strong></td>${escolhidos.map(a => {
        const v = a[visao], z = v.desvio[j];
        return `<td class="num grupo">${fmt(v.saiu[j])}</td><td class="num">${fmtDec(v.esperado[j], 1)}</td>
          <td class="num cel${Math.abs(z) > limite ? ' fora' : ''}" style="background:${corDesvio(z, limite)}">${comSinal(z)}</td>`;
      }).join('')}</tr>`).join('')}</tbody></table></div>
    <p class="dica">Compare pelo desvio: os anos têm quantidades diferentes de concursos. Dentro de um ano, o acaso
      chega a ${fmtDec(limite, 1)}.</p>`;
}

function clicarAnos(evento) {
  const visao = evento.target.closest('[data-visao-ano]')?.dataset.visaoAno;
  if (visao) { anosMolduras.visao = visao; renderAnosMolduras(); return; }
  const ano = evento.target.closest('[data-ano]')?.dataset.ano;
  if (ano) abrirAno(ano);
}

async function abrirAno(ano) {
  const sel = $('#sel-ano-analise');
  if (![...sel.options].some(o => o.value === ano)) {
    torrada(`O histórico da Análise ainda não tem ${ano}. Use Dados & motores para atualizar.`, 'aviso');
    return;
  }
  sel.value = ano;
  Object.assign(modoMolduras, { visao: anosMolduras.visao, marcada: null });
  await trocarAnoAnalise();
  $('#cartao-molduras')?.scrollIntoView({ block: 'start' });
}

function mudarComparacao(evento) {
  const i = evento.target.dataset.comparar;
  if (i === undefined) return;
  anosMolduras.comparar[Number(i)] = Number(evento.target.value);
  renderComparacao();
  $(`#comparar-anos [data-comparar="${i}"]`).focus();
}

/* ================================================= repetição entre os anos */
async function testarRepeticao(botao) {
  const r = await comCarregamento(botao, () => api('/molduras/repeticao'));
  if (r) renderRepeticao(r);
}

function renderRepeticao(r) {
  const algum = r.testes.some(t => t.repete);
  const par = r.par, nome = par.par.join(' + '), d = par.descoberta;
  const situacao = {
    aguardando: ['info', `aguardando o concurso ${fmt(par.desde)}`],
    acompanhando: ['info', 'ainda sem resposta'],
    confirmado: ['aviso', 'o excesso continuou'],
    descartado: ['ok', 'era só acaso'],
  }[par.situacao];
  $('#res-repeticao').innerHTML = `
    <div class="aviso ${algum ? '' : 'ok'}"><strong>${algum ? 'Algo se repetiu mais do que o acaso explica.' : 'Nada se repete além do acaso.'}</strong>
      ${algum ? 'Vale investigar os dados antes de concluir qualquer coisa.'
        : 'Saber qual moldura ou quadrante foi forte num ano não ajudou a prever o ano seguinte.'}</div>
    <div class="rolavel-x"><table class="tabela-repeticao"><thead><tr><th>Teste, de ${r.de} a ${r.ate}</th><th class="num">Valor</th>
      <th class="num">Acaso chega a</th><th class="num">p corrigido</th><th>Leitura</th></tr></thead>
    <tbody>${r.testes.map(t => {
      const casas = t.id === 'padroes' ? 4 : 2;
      return `<tr><td>${escapar(t.pergunta)}</td><td class="num">${comSinal(t.valor, casas)}</td>
        <td class="num">${comSinal(t.acaso_95, casas)}</td><td class="num">${fmtP(t.p_ajustado)}</td>
        <td>${seloDecisao(t.repete, 'repete', 'não repete')}</td></tr>`;
    }).join('')}</tbody></table></div>
    <p class="dica">"Acaso chega a" é o valor que só 5% dos ${fmt(r.simulacoes)} históricos honestos passam. Com 5 testes, um deles pode passar
      disso por sorte; o p corrigido já desconta isso, e só abaixo de 0,05 conta como repetição.</p>
    <h3 class="secao-titulo">O par ${nome}, do concurso ${fmt(par.desde)} em diante</h3>
    <p class="par-situacao"><span class="selo ${situacao[0]}">${situacao[1]}</span>${par.concursos
      ? ` Em ${fmt(par.concursos)} concursos, saíram juntos ${fmt(par.juntos)} vezes; o acaso espera ${fmtDec(par.esperado, 1)}.
         Indício a favor do excesso: ${fmtDec(par.razao, 2)} (confirma em ${fmt(par.razao_alarme)}, descarta em ${fmtDec(1 / par.razao_alarme, 2)}).` : ''}</p>
    <p class="dica">Até o concurso ${fmt(d.concursos)}, dezenas de ${par.par[0]} e de ${par.par[1]} saíram no mesmo sorteio ${fmt(d.juntos)} vezes,
      contra ${fmtDec(d.esperado, 0)} do acaso. Como foi esse excesso que chamou atenção, ele não serve de prova: a conta recomeçou do zero.
      Se for só acaso, leva em média uns ${fmt(Math.round(par.concursos_para_decidir / 100) * 100)} concursos para descartar.</p>`;
}

/* ======================================================= grafo dos 3 anéis */
/* As dezenas de cada anel no sentido do relógio, a partir do alto, na ordem em
   que a moldura dá a volta na cartela. `r` é onde fica o número. */
const faixa = (de, ate, passo = 1) =>
  Array.from({ length: Math.round((ate - de) / passo) + 1 }, (_, i) => de + i * passo);
const ANEIS = [
  { r: 260, fora: 306, dentro: 214, ordem: [...faixa(1, 10), 20, 30, 40, 50, ...faixa(60, 51, -1), 41, 31, 21, 11] },
  { r: 168, fora: 214, dentro: 122, ordem: [...faixa(12, 19), 29, 39, ...faixa(49, 42, -1), 32, 22] },
  { r: 75, fora: 122, dentro: 30, ordem: [...faixa(23, 28), ...faixa(38, 33, -1)] },
];
const noAnel = (anel, i, r) => {
  const t = 2 * Math.PI * i / anel.ordem.length;
  return [Math.sin(t) * r, -Math.cos(t) * r];
};
const LUGAR_ANEL = {};
ANEIS.forEach(anel => anel.ordem.forEach((n, i) => { LUGAR_ANEL[n] = noAnel(anel, i, anel.r); }));
const lugarCartela = n => [((n - 1) % 10) * 100 + 50, Math.floor((n - 1) / 10) * 100 + 50];

const grafo = { modo: '', lista: [], i: 0, todas: false, viradas: [], pedido: 0 };

/* As fatias dos anéis: trechos seguidos de dezenas do mesmo quadrante. */
function fatiasDosAneis() {
  const xy = p => p.map(v => v.toFixed(1)).join(' ');
  return ANEIS.flatMap(anel => {
    const total = anel.ordem.length, ids = anel.ordem.map(n => parteDaDezena(n).id);
    return [...new Set(ids)].map(id => {
      const inicio = ids.findIndex((x, i) => x === id && ids[(i + total - 1) % total] !== id);
      const tamanho = ids.filter(x => x === id).length;
      const de = inicio - .5, ate = inicio + tamanho - .5;
      const p = (i, r) => xy(noAnel(anel, i, r));
      const [x, y] = noAnel(anel, inicio + Math.floor(tamanho / 2) - .5, anel.fora - 15);
      return { id, x, y, d: `M${p(de, anel.fora)}A${anel.fora} ${anel.fora} 0 0 1 ${p(ate, anel.fora)}`
        + `L${p(ate, anel.dentro)}A${anel.dentro} ${anel.dentro} 0 0 0 ${p(de, anel.dentro)}Z` };
    });
  });
}

function desenhoGrafo(dezenas, lugar, raio, todas) {
  const linhas = dezenas.flatMap((a, i) => dezenas.slice(i + 1, todas ? undefined : i + 2).map(b => {
    const [x1, y1] = lugar(a), [x2, y2] = lugar(b);
    return `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}"/>`;
  })).join('');
  const marcada = new Set(dezenas);
  const ponto = n => {
    const [x, y] = lugar(n).map(v => Number(v.toFixed(1)));
    return `${marcada.has(n) ? `<circle cx="${x}" cy="${y}" r="${raio}"/>` : ''}<text class="num-grafo" x="${x}" y="${y}">${dd(n)}</text>`;
  };
  return `<g class="linhas-grafo">${linhas}</g>${faixa(1, 60).map(ponto).join('')}`;
}

function svgCartelaGrafo(dezenas, todas) {
  const casas = faixa(1, 60).map(n => {
    const [x, y] = lugarCartela(n);
    return `<rect class="casa parte-${parteDaDezena(n).id}" x="${x - 50}" y="${y - 50}" width="100" height="100"/>`;
  }).join('');
  return `<svg class="svg-grafo cartela-grafo" viewBox="-4 -4 1008 608" role="img" aria-label="Cartela com ${dezenas.map(dd).join(', ')} ligadas">
    ${casas}<path class="molduras-grafo" d="M0 0H1000V600H0ZM100 100H900V500H100ZM200 200H800V400H200ZM500 0V600M0 300H1000"/>
    ${desenhoGrafo(dezenas, lugarCartela, 34, todas)}</svg>`;
}

function svgAneis(dezenas, todas) {
  const fatias = fatiasDosAneis();
  return `<svg class="svg-grafo aneis-grafo" viewBox="-310 -310 620 620" role="img" aria-label="Três anéis com ${dezenas.map(dd).join(', ')} ligadas">
    ${fatias.map(f => `<path class="fatia parte-${f.id}" d="${f.d}"/>`).join('')}
    ${fatias.map(f => `<text class="tag-grafo" x="${f.x.toFixed(1)}" y="${f.y.toFixed(1)}">${f.id}</text>`).join('')}
    ${desenhoGrafo(dezenas, n => LUGAR_ANEL[n], 20, todas)}</svg>`;
}

/* Viradas e anos vêm do banco. Sem todas as Viradas, a lista fica só com os anos. */
async function iniciarGrafo() {
  grafo.viradas = await api('/virada').then(r => r.edicoes.map(e => ({
    numero: e.concurso, data: e.data, dezenas: e.dezenas, virada: e.ano }))).catch(() => []);
  const anos = anosMolduras.dados.anos.map(a => a.ano).reverse();
  $('#sel-grafo').innerHTML = (grafo.viradas.length
    ? `<option value="viradas">as ${grafo.viradas.length} Megas da Virada</option>` : '')
    + anos.map(a => `<option value="${a}">concursos de ${a}</option>`).join('');
  // resultado novo: quem está no último concurso avança, quem está num antigo fica nele
  const noFim = grafo.i === grafo.lista.length - 1;
  await passarPor(grafo.modo || String(anos[0]), noFim ? null : grafo.lista[grafo.i]?.numero);
}

/* Troca a sequência: um ano ou as Viradas. Abre no concurso pedido ou no último. */
async function passarPor(modo, numero = null) {
  const pedido = ++grafo.pedido;
  let lista = grafo.viradas;
  if (modo !== 'viradas') {
    try {
      const r = await api(`/molduras/concursos?${numero ? `numero=${numero}` : `ano=${modo}`}`);
      lista = r.concursos;
      modo = String(r.ano);
    } catch (erro) {
      torrada(erro.message, 'aviso');
      return;
    }
    if (pedido !== grafo.pedido) return;   // já escolheram outro
  }
  const i = numero ? lista.findIndex(c => c.numero === numero) : lista.length - 1;
  Object.assign(grafo, { modo, lista, i });
  $('#sel-grafo').value = modo;
  renderGrafo();
}

function renderGrafo() {
  const c = grafo.lista[grafo.i];
  if (!c) return;
  const virada = grafo.viradas.find(v => v.numero === c.numero)?.virada;
  const partes = c.dezenas.map(parteDaDezena);
  const padrao = [0, 1, 2].map(k => partes.filter(p => p.nivel === k).length);
  $('#i-grafo').value = c.numero;
  $('#b-grafo-todas').setAttribute('aria-pressed', String(grafo.todas));
  $$('#cartao-grafo [data-passo]').forEach(b => {
    b.disabled = !grafo.lista[grafo.i + Number(b.dataset.passo)];
  });
  $('#res-grafo').innerHTML = `
    <p class="titulo-grafo"><strong>Concurso ${fmt(c.numero)}</strong> · ${dataBR(c.data)}${virada
      ? ` <span class="selo virada">Virada de ${virada}</span>` : ''}
      <span class="jogo">${c.dezenas.map(n => `<span class="bola sm ${classeDezena(n)}">${dd(n)}</span>`).join('')}</span></p>
    <div class="lado-grafo">${svgCartelaGrafo(c.dezenas, grafo.todas)}${svgAneis(c.dezenas, grafo.todas)}</div>
    <p class="dica">Padrão externa-intermediária-miolo: <b>${padrao.join('-')}</b>. Ocupa <b>${new Set(partes.map(p => p.id)).size}
      dos 12 quadrantes</b>: ${[...new Set(partes.map(p => p.id))].sort((a, b) =>
        NIVEIS.indexOf(a[0]) - NIVEIS.indexOf(b[0]) || a[1] - b[1]).join(', ')}.
      ${grafo.modo === 'viradas' ? 'Virada' : 'Concurso'} ${grafo.i + 1} de ${grafo.lista.length}${grafo.modo === 'viradas' ? '' : ` em ${grafo.modo}`}.</p>`;
}

function clicarGrafo(evento) {
  const passo = Number(evento.target.closest('[data-passo]')?.dataset.passo || 0);
  if (passo && grafo.lista[grafo.i + passo]) grafo.i += passo;
  else if (evento.target.closest('#b-grafo-todas')) grafo.todas = !grafo.todas;
  else return;
  renderGrafo();
}

function abrirNoGrafo(evento) {
  evento.preventDefault();
  const numero = Number($('#i-grafo').value.replace(/[.\s]/g, ''));
  if (!Number.isInteger(numero) || numero < 1) { torrada('Digite o número do concurso, por exemplo 2954.', 'aviso'); return; }
  const naLista = grafo.lista.findIndex(c => c.numero === numero);
  if (naLista >= 0) { grafo.i = naLista; renderGrafo(); } else passarPor('', numero);
}
