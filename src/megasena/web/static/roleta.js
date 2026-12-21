/* =====================================================================
   Roleta Qmaternion — aba "Roleta"

   Cada cartão do estudo Qmaternion (pesos 32, 1, 16, 2, 8, 4) é uma camada:
   um polígono regular de L lados, concêntrico, na ordem escolhida pelo
   usuário. As faces alternam peso e furo (ou só uma face tem peso, como as
   placas do vídeo). O ponteiro lê uma face de cada camada; a soma é Q.

   Os cartões e a chance exata de cada dezena vêm de /api/roleta (módulo
   megasena.roleta); o giro e o Monte Carlo rodam aqui no navegador.
   Usa $, $$, dd, fmt, escapar, api, estado, renderSelecao e trocarAba do
   app.js, que é carregado antes.
   ===================================================================== */

'use strict';

(() => {
  const COR  = { 32: '#d64545', 1: '#3aa865', 16: '#8a5cd6', 2: '#3b82d6', 8: '#e88a2d', 4: '#2bb3b3' };
  const NOME = { 32: 'X1', 1: 'X2', 16: 'X3', 2: 'X4', 8: 'X5', 4: 'X6' };
  const ORDENS = {
    qmaternion:  [32, 1, 16, 2, 8, 4],
    crescente:   [1, 2, 4, 8, 16, 32],
    decrescente: [32, 16, 8, 4, 2, 1],
  };
  const TROCA = { 0: 1, 61: 2, 62: 3, 63: 4 };
  const calmo = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // rot[w] = passos girados pela camada de peso w (horário); 23 = 1+16+2+4, como no vídeo
  const R = {
    ordem: ORDENS.qmaternion.slice(), lados: 6, faces: 'metade', fora: 'trocar',
    rot: { 32: 1, 1: 0, 16: 0, 2: 0, 8: 1, 4: 0 },
    angulo: {}, ocupado: false, info: null, jogo: [], porBin: null, interferem: [], rodada: 0,
  };

  const mod = (a, n) => ((a % n) + n) % n;
  const temPeso = k => R.faces === 'metade' ? k % 2 === 0 : k === 0;
  const faceSob = w => mod(-(R.rot[w] || 0), R.lados);
  const visivel = w => temPeso(faceSob(w)) ? w : 0;
  const total = () => R.ordem.reduce((s, w) => s + visivel(w), 0);
  const PESOS = [32, 1, 16, 2, 8, 4];             // X1..X6: a ordem das colunas do BIN
  const binDe = t => PESOS.map(w => (Math.floor(t / w) % 2)).join('');
  // a dezena sai da tabela qmaternion_bin do banco (via /api/roleta); sem ela, da conta
  const linhaDo = t => R.porBin ? R.porBin.get(binDe(t)) : null;
  const final = t => {
    const l = linhaDo(t);
    if (l) return l.valida ? l.valor : (R.fora === 'trocar' ? l.troca_para : null);
    return (t >= 1 && t <= 60) ? t : (R.fora === 'trocar' && t in TROCA ? TROCA[t] : null);
  };
  const dezenasDo = w => Array.from({ length: 60 }, (_, i) => i + 1).filter(n => n & w);

  function poligono(r, n, a0) {
    return Array.from({ length: n }, (_, k) => {
      const a = (a0 + k * 360 / n) * Math.PI / 180;
      return [+(r * Math.cos(a)).toFixed(2), +(r * Math.sin(a)).toFixed(2)];
    });
  }

  /* ---------------------------------------------------------- desenho */
  function desenhar() {
    const n = R.lados, L = R.ordem.length, passo = 360 / n, R0 = 198, faixa = Math.min(26, 150 / L);
    let h = '';
    R.ordem.forEach((w, i) => {
      const ro = R0 - i * faixa, ri = ro - faixa + 2;
      const vo = poligono(ro, n, -90 - passo / 2), vi = poligono(ri, n, -90 - passo / 2);
      let g = '';
      for (let k = 0; k < n; k++) {
        const a = vo[k], b = vo[(k + 1) % n], c = vi[(k + 1) % n], d = vi[k];
        const cheio = temPeso(k);
        g += `<path d="M${a}L${b}L${c}L${d}Z" fill="${cheio ? COR[w] : '#062219'}" stroke="#0b3a2c" stroke-width="1.5"/>`;
        if (cheio) {
          const ca = (-90 + k * passo) * Math.PI / 180, rr = (ro + ri) / 2 * Math.cos(Math.PI / n);
          const x = (rr * Math.cos(ca)).toFixed(1), y = (rr * Math.sin(ca)).toFixed(1);
          g += `<text x="${x}" y="${y}" fill="#fff" font-weight="800" font-size="${Math.min(15, faixa * .6)}" text-anchor="middle" dominant-baseline="central" transform="rotate(${k * passo} ${x} ${y})">${w}</text>`;
        }
      }
      const ang = R.angulo[w] ?? (R.rot[w] || 0) * passo;
      h += `<g class="camada" tabindex="0" role="button" aria-label="Cartão ${NOME[w]}, peso ${w}: girar um passo" data-w="${w}" transform="rotate(${ang})">${g}</g>`;
    });
    const rc = Math.max(R0 - L * faixa - 4, 24);
    const vo = poligono(R0 + 3, n, -90 - passo / 2), vi = poligono(rc, n, -90 - passo / 2);
    h += `<circle r="${rc}" fill="#0b3a2c" stroke="#d99800" stroke-width="2"/>`;
    h += `<text id="roleta-centro" y="2" fill="#ffc000" font-weight="800" font-size="${rc * .7}" text-anchor="middle" dominant-baseline="central">–</text>`;
    h += `<path d="M${vo[0]}L${vo[1]}L${vi[1]}L${vi[0]}Z" fill="none" stroke="#ffc000" stroke-width="3" stroke-linejoin="round"/>`;
    h += `<path d="M-11,-218 L11,-218 L0,-200 Z" fill="#ffc000"/>`;
    const svg = $('#roleta-svg');
    svg.innerHTML = h;
    $$('.camada', svg).forEach(el => {
      const girarUm = () => girarCamada(+el.dataset.w, 1);
      el.addEventListener('click', girarUm);
      el.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); girarUm(); } });
    });
    leitura();
  }

  function leitura() {
    const t = total(), f = final(t), mostrado = f ?? t;
    $('#roleta-numero').textContent = mostrado;
    const c = $('#roleta-centro'); if (c) c.textContent = mostrado;
    const partes = R.ordem.map(visivel);
    $('#roleta-conta').textContent =
      R.ordem.map((w, i) => `${NOME[w]}=${partes[i] ? 1 : 0}`).join(' ') + '  →  ' +
      (partes.filter(Boolean).join(' + ') || '0') + ' = ' + t;
    const b = binDe(t), l = linhaDo(t);
    $('#roleta-bin').textContent = b;
    $('#roleta-bin-fonte').textContent = l
      ? `linha ${l.valor} da tabela BIN ${R.info?.fonte_tabela === 'banco' ? 'do banco' : '(calculada)'}`
      : 'tabela BIN ainda não carregada';
    marcarLinha(t);
    $('#roleta-aviso').textContent = (t >= 1 && t <= 60) ? 'Dezena válida.'
      : f != null ? `Caiu em ${t}, fora da Mega-Sena: pela regra de troca, ${t} vira ${f}.`
      : `Fora da Mega-Sena (${t}): gire de novo.`;
  }

  function fixarAngulos() { R.ordem.forEach(w => { R.angulo[w] = (R.rot[w] || 0) * 360 / R.lados; }); }

  function animar(alvos, duracao, fim) {
    if (calmo) { fixarAngulos(); desenhar(); fim && fim(); return; }
    const inicio = {}, t0 = performance.now();
    R.ordem.forEach(w => { inicio[w] = R.angulo[w] ?? 0; });
    const passo = agora => {
      let pronto = true;
      R.ordem.forEach((w, i) => {
        const d = duracao + i * 180, p = Math.min(1, (agora - t0) / d), e = 1 - (1 - p) ** 3;
        R.angulo[w] = inicio[w] + (alvos[w] - inicio[w]) * e;
        if (p < 1) pronto = false;
        const el = $(`#roleta-svg .camada[data-w="${w}"]`);
        if (el) el.setAttribute('transform', `rotate(${R.angulo[w]})`);
      });
      if (!pronto) requestAnimationFrame(passo); else { leitura(); fim && fim(); }
    };
    requestAnimationFrame(passo);
  }

  const alvosAtuais = () => Object.fromEntries(R.ordem.map(w => [w, (R.rot[w] || 0) * 360 / R.lados]));

  function girarCamada(w, k) {
    R.rot[w] = (R.rot[w] || 0) + k;
    animar(alvosAtuais(), 350);
    leitura();
  }

  function girar(fim) {
    if (R.ocupado) return;
    R.ocupado = true;
    const n = R.lados;
    R.ordem.forEach(w => {
      const atual = R.rot[w] || 0;
      let delta = Math.floor(Math.random() * n) - mod(atual, n);
      if (delta <= 0) delta += n;
      R.rot[w] = atual + delta + n * (2 + Math.floor(Math.random() * 2));
    });
    $('#roleta-numero').textContent = '…';
    $('#roleta-conta').textContent = 'girando…';
    $('#roleta-aviso').textContent = '';
    animar(alvosAtuais(), 1600, () => { R.ocupado = false; fim && fim(final(total())); });
  }

  function mostrarJogo() {
    const marcadas = new Set(R.interferem);
    $('#roleta-bolas').innerHTML = R.jogo.slice().sort((a, b) => a - b)
      .map(n => `<span class="bola ${typeof classeDezena === 'function' ? classeDezena(n) : ''}${marcadas.has(n) ? ' interfere' : ''}"
        ${marcadas.has(n) ? 'title="interfere nas regras da cartela"' : ''}>${dd(n)}</span>`).join('');
    $('#roleta-levar').style.display = R.jogo.length === 6 ? '' : 'none';
  }

  function limparRegras() {
    R.interferem = []; R.rodada = 0;
    $('#roleta-regras').innerHTML = '';
    $('#roleta-refazer').style.display = 'none';
  }

  // completa o jogo até 6 dezenas diferentes, girando a roleta uma vez por dezena
  function completar(fim) {
    const proximo = () => girar(d => {
      if (d != null && !R.jogo.includes(d)) R.jogo.push(d);
      mostrarJogo();
      if (R.jogo.length < 6) setTimeout(proximo, calmo ? 0 : 250);
      else fim();
    });
    proximo();
  }

  function sortearJogo() {
    if (R.ocupado) return;
    R.jogo = []; limparRegras(); mostrarJogo();
    completar(() => aplicarRegras());
  }

  // Regras da cartela (as mesmas da aba Jogar): aprova ou aponta as dezenas que interferem
  async function aplicarRegras(automatico = false) {
    R.rodada += 1;
    const params = typeof paramsRegras === 'function' ? paramsRegras() : {};
    let r;
    try {
      r = await api('/roleta/validar', { method: 'POST', body: JSON.stringify({ dezenas: R.jogo, ...params }) });
    } catch (e) { $('#roleta-regras').textContent = 'Não consegui aplicar as regras.'; return; }
    R.interferem = r.ok ? [] : r.interferem;
    mostrarJogo();
    const rodada = `Rodada ${R.rodada}`;
    if (r.ok) {
      $('#roleta-aviso').textContent = 'Jogo completo: 6 dezenas diferentes.';
      $('#roleta-regras').innerHTML = `<div class="aviso ok"><strong>${rodada}: aprovado pelas regras da cartela.</strong></div>`;
      $('#roleta-refazer').style.display = 'none';
      return;
    }
    const lista = R.interferem.slice().sort((a, b) => a - b).map(dd).join(', ');
    const n = R.interferem.length;
    $('#roleta-regras').innerHTML = `<div class="aviso erro"><strong>${rodada}: reprovado.</strong> ${escapar(r.motivo)}<br>
      ${n === 1 ? 'A dezena que interfere é' : 'As dezenas que interferem são'} <strong>${lista}</strong>
      (marcada${n === 1 ? '' : 's'} em vermelho). Gire a roleta de novo para trocá-la${n === 1 ? '' : 's'}.</div>`;
    $('#roleta-regirar').textContent = n === 1 ? 'Girar de novo a dezena marcada' : `Girar de novo as ${n} marcadas`;
    $('#roleta-refazer').style.display = '';
    if (automatico && R.rodada < 50) setTimeout(() => regirar(true), calmo ? 0 : 500);
  }

  function regirar(automatico = false) {
    if (R.ocupado || !R.interferem.length) return;
    const sair = new Set(R.interferem);
    R.jogo = R.jogo.filter(n => !sair.has(n));
    R.interferem = []; mostrarJogo();
    $('#roleta-refazer').style.display = 'none';
    completar(() => aplicarRegras(automatico));
  }

  /* ------------------------------------------------------------ ordem */
  function renderOrdem() {
    $('#roleta-ordem').innerHTML = R.ordem.map((w, i) => `
      <li><span class="roleta-ponto" style="background:${COR[w]}"></span>
        <span class="nome">${i + 1}. Cartão ${NOME[w]} (peso ${w})</span>
        <button class="botao botao-neutro" data-sobe="${i}" aria-label="Subir ${NOME[w]}">↑</button>
        <button class="botao botao-neutro" data-desce="${i}" aria-label="Descer ${NOME[w]}">↓</button></li>`).join('');
  }

  /* ------------------------------------------------------ honestidade */
  async function carregarInfo() {
    try {
      R.info = await api(`/roleta?lados=${R.lados}&faces=${R.faces}&fora=${R.fora}`);
    } catch (e) {
      R.info = null;
    }
    R.porBin = R.info ? new Map(R.info.tabela.map(l => [l.bin, l])) : null;
    renderTabela();
    leitura();
    textoHonestidade();
  }

  function renderTabela() {
    const i = R.info;
    if (!i) { $('#roleta-tabela').innerHTML = ''; return; }
    $('#roleta-tabela-fonte').textContent = i.fonte_tabela === 'banco'
      ? 'Lida da tabela qmaternion_bin do banco data/megasena.db.'
      : 'O banco ainda não tem a tabela; rode python run.py db status para criá-la. Por ora ela é calculada.';
    $('#roleta-tabela').innerHTML = i.tabela.map(l => `
      <div class="bin-linha${l.valida ? '' : ' fantasma'}" data-valor="${l.valor}">
        <b>${dd(l.valor)}</b><code>${escapar(l.bin)}</code>
        <span>${l.valida ? '' : `→ ${dd(l.troca_para)}`}</span></div>`).join('');
    marcarLinha(total());
  }

  function marcarLinha(t) {
    $$('#roleta-tabela .bin-linha').forEach(el => el.classList.toggle('atual', +el.dataset.valor === t));
  }

  function textoHonestidade() {
    const i = R.info;
    if (!i) { $('#roleta-honestidade').textContent = ''; return; }
    const pct = x => `${(x * 100).toLocaleString('pt-BR', { maximumFractionDigits: 2 })}%`;
    const d = i.distribuicao, mx = Math.max(...d), mn = Math.min(...d);
    const base = `Cada camada para com o peso sob o ponteiro em ${pct(i.chance_bit)} dos giros. `;
    $('#roleta-honestidade').textContent = base + (i.uniforme
      ? 'Todas as dezenas de 1 a 60 saem com a mesma chance exata, 1/60.'
      : `Roleta viciada: a dezena mais provável tem ${pct(mx)} e a menos provável ${pct(mn)} (honesta seria ${pct(1 / 60)}).` +
        (R.fora === 'trocar' && R.faces === 'metade' ? ' Com a troca, 1, 2, 3 e 4 têm duas combinações cada e saem o dobro.' : ''));
  }

  /* ------------------------------------------------------ Monte Carlo */
  function cdfNormal(z) {
    const t = 1 / (1 + .2316419 * Math.abs(z)), d = .3989423 * Math.exp(-z * z / 2);
    const p = d * t * (.3193815 + t * (-.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
    return z > 0 ? 1 - p : p;
  }

  function monteCarlo() {
    const N = +$('#roleta-n').value, n = R.lados, cont = new Array(61).fill(0);
    const faces = Array.from({ length: n }, (_, k) => temPeso(k));
    let repetidos = 0, trocados = 0;
    for (let s = 0; s < N;) {
      let t = 0;
      for (const w of R.ordem) if (faces[Math.floor(Math.random() * n)]) t += w;
      const d = final(t);
      if (d == null) { repetidos++; continue; }
      if (t < 1 || t > 60) trocados++;
      cont[d]++; s++;
    }
    const esp = N / 60;
    let qui = 0;
    for (let i = 1; i <= 60; i++) qui += (cont[i] - esp) ** 2 / esp;
    const k = 59, z = (Math.cbrt(qui / k) - (1 - 2 / (9 * k))) / Math.sqrt(2 / (9 * k)), p = 1 - cdfNormal(z);
    const exata = R.info ? R.info.distribuicao.map(x => x * N) : null;
    const topo = Math.max(...cont.slice(1), ...(exata || [0]));
    $('#roleta-barras').innerHTML = cont.slice(1).map((v, i) => {
      const e = exata ? exata[i] : esp, longe = Math.abs(v - e) > 3 * Math.sqrt(e);
      const linha = exata ? `<i class="exata" style="bottom:${(exata[i] / topo * 100).toFixed(1)}%"></i>` : '';
      return `<div class="coluna" title="${i + 1}: ${v}"><div class="barra${longe ? ' fora' : ''}" style="height:${(v / topo * 100).toFixed(1)}%"></div>${linha}</div>`;
    }).join('');
    const ord = cont.map((v, i) => [i, v]).slice(1).sort((a, b) => b[1] - a[1]);
    $('#roleta-mc-saida').textContent =
      `${fmt(N)} dezenas, ${fmt(repetidos)} giros repetidos` +
      (R.fora === 'trocar' ? `, ${fmt(trocados)} trocados (0→1, 61→2, 62→3, 63→4)` : '') +
      `. Qui-quadrado contra a uniforme = ${qui.toFixed(1).replace('.', ',')}, p ≈ ${p < 1e-4 ? '< 0,0001' : p.toFixed(3).replace('.', ',')}. ` +
      (p < 0.01
        ? `Não é uniforme: a mais frequente foi ${dd(ord[0][0])} (${fmt(ord[0][1])}) e a menos frequente ${dd(ord[59][0])} (${fmt(ord[59][1])}).`
        : 'Compatível com uma roleta honesta.');
  }

  /* -------------------------------------------------------- adivinhar */
  function perguntar(i) {
    const caixa = $('#roleta-pergunta');
    if (i >= R.ordem.length) {
      const t = total();
      caixa.innerHTML = `<div class="roleta-pergunta"><div class="dica">Seu número é</div>
        <div class="roleta-numero">${final(t) ?? t}</div>
        <div class="roleta-conta">${R.ordem.filter(visivel).join(' + ') || '0'} = ${t}</div></div>`;
      return;
    }
    const w = R.ordem[i];
    caixa.innerHTML = `<div class="roleta-pergunta"><b>${i + 1}/${R.ordem.length} · Cartão ${NOME[w]}</b>
      <span class="roleta-ponto" style="background:${COR[w]}"></span>
      <div class="roleta-dezenas">${dezenasDo(w).map(n => `<span>${dd(n)}</span>`).join('')}</div>
      <div class="linha-botoes"><button class="botao botao-primario" id="roleta-sim">Sim, está</button>
      <button class="botao botao-neutro" id="roleta-nao">Não está</button></div></div>`;
    const ajustar = quer => {
      let k = 0;
      while (k < R.lados && temPeso(mod(-((R.rot[w] || 0) + k), R.lados)) !== quer) k++;
      girarCamada(w, k);
      setTimeout(() => perguntar(i + 1), calmo ? 0 : 380);
    };
    $('#roleta-sim').addEventListener('click', () => ajustar(true));
    $('#roleta-nao').addEventListener('click', () => ajustar(false));
  }

  /* ---------------------------------------------------------- eventos */
  function ligar() {
    if (!$('#p-roleta')) return;
    $('#roleta-girar').addEventListener('click', () => { R.jogo = []; limparRegras(); mostrarJogo(); girar(); });
    $('#roleta-regirar').addEventListener('click', () => regirar(false));
    $('#roleta-ate-aprovar').addEventListener('click', () => regirar(true));
    $('#roleta-jogo').addEventListener('click', sortearJogo);
    $('#roleta-para-jogar').addEventListener('click', () => {
      estado.selecionadas = new Set(R.jogo);
      renderSelecao();
      trocarAba('p-jogar');
    });
    $('#roleta-ordem').addEventListener('click', e => {
      const b = e.target.closest('button'); if (!b) return;
      const i = +(b.dataset.sobe ?? b.dataset.desce), j = b.dataset.sobe != null ? i - 1 : i + 1;
      if (j < 0 || j >= R.ordem.length) return;
      [R.ordem[i], R.ordem[j]] = [R.ordem[j], R.ordem[i]];
      renderOrdem(); desenhar();
    });
    $$('[data-roleta-ordem]').forEach(b => b.addEventListener('click', () => {
      const o = b.dataset.roletaOrdem;
      R.ordem = o === 'embaralhar' ? R.ordem.slice().sort(() => Math.random() - .5) : ORDENS[o].slice();
      renderOrdem(); desenhar();
    }));
    $('#roleta-lados').addEventListener('change', e => {
      R.lados = +e.target.value; R.rot = {}; R.angulo = {}; desenhar(); carregarInfo();
    });
    $('#roleta-faces').addEventListener('change', e => { R.faces = e.target.value; desenhar(); carregarInfo(); });
    $('#roleta-fora').addEventListener('change', e => { R.fora = e.target.value; leitura(); carregarInfo(); });
    $('#roleta-mc').addEventListener('click', monteCarlo);
    $('#roleta-adivinhar').addEventListener('click', () => perguntar(0));
    fixarAngulos(); renderOrdem(); desenhar(); carregarInfo();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ligar);
  else ligar();
})();
