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
const comSinal = (z, casas = 2) => `${z > 0 ? '+' : z < 0 ? '−' : ''}${fmtDec(Math.abs(z), casas)}`;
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
