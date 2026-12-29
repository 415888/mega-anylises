// Aba Buscar: conjunto vindo da cartela, regras, enumeração, diagnóstico e Monte Carlo.
import { motor, getMemo } from '../motor.js';
import { salvos, soltos } from '../local.js';
import { podeSalvar } from '../perfil.js';
import { e, pad, fmt, pct, bola, avisar, carregando, lerDezenas } from '../util.js';

export const titulo = 'Buscar';

let ctx, main;
const opc = { regra: null, impares: null, primos: null, topk: 15, excluir: true, nmc: 100000, peso: 'uniforme', perfil: true };
let resultado = null;  // { tipo, dados }
let editando = false;

export async function render(el, app) {
  ctx = app; main = el;
  main.innerHTML = `
    <section class="card" aria-label="Conjunto de dezenas" id="conjunto"></section>
    <section class="card" aria-label="Filtros e regras" id="filtros">${carregando('Lendo as regras…')}</section>
    <section class="card" aria-label="Resultados" id="resultados" ${resultado ? '' : 'hidden'}></section>
    <section class="card" aria-label="Monte Carlo" id="monte"></section>`;
  main.onclick = clique;
  main.onchange = mudanca;
  desenharConjunto();
  desenharMonte();
  if (resultado) desenharResultado();
  try {
    desenharFiltros(await getMemo('/api/regras'));
  } catch (err) {
    document.getElementById('filtros').innerHTML = `<p class="sub">Não consegui ler as regras: ${e(err.message)}</p>`;
  }
}

function desenharConjunto() {
  const el = document.getElementById('conjunto');
  const pool = ctx.sel;
  el.innerHTML = `
    <div class="linha"><div><h2 class="h2">Conjunto</h2><p class="sub">${pool.length} dezenas · vem da cartela em Jogar</p></div>
      <button type="button" class="chip" data-acao="editar">${editando ? 'Pronto' : 'Editar'}</button></div>
    ${editando ? `<div><label class="l" for="pool-txt">Dezenas (6 a 20), separadas por espaço</label>
      <input id="pool-txt" inputmode="numeric" value="${e(pool.map(pad).join(' '))}"></div>` : ''}
    ${pool.length ? `<div class="bolas esq">${pool.map((n) => bola(n, 'p')).join('')}</div>`
      : '<p class="sub">Marque de 6 a 20 dezenas na cartela, ou toque em Editar.</p>'}
    ${pool.length && (pool.length < 6 || pool.length > 20) ? '<p class="sub" style="color:#9A2A1B">O conjunto precisa ter de 6 a 20 dezenas.</p>' : ''}`;
}

function chips(campo, valores) {
  return valores.map(([v, t]) => `<button type="button" class="chip peq" data-campo="${campo}" data-valor="${v ?? ''}" aria-pressed="${opc[campo] === v}">${e(t)}</button>`).join('');
}

function desenharFiltros(regras) {
  const el = document.getElementById('filtros');
  el.innerHTML = `
    <div><h2 class="h2">Filtros e regras</h2><p class="sub">Sempre ativas (pétreas):</p></div>
    <div class="fila">${regras.petreas.map((r) => `<span class="chip peq" style="cursor:default">${e(r.nome)}</span>`).join('')}</div>
    <div><p class="l">Regra opcional (uma por vez)</p>
      <div class="fila" role="group" aria-label="Regra opcional">${chips('regra', [[null, 'Nenhuma'], ...regras.opcionais.map((r) => [r.id, r.nome])])}</div></div>
    <div class="grade2">
      <div><p class="l">Ímpares no jogo (primos ímpares contam)</p><div class="fila">${chips('impares', [[null, 'livre'], [0, '0'], [1, '1'], [2, '2'], [3, '3']])}</div></div>
      <div><p class="l">Primos no jogo</p><div class="fila">${chips('primos', [[null, 'livre'], [0, '0'], [1, '1'], [2, '2'], [3, '3']])}</div></div>
    </div>
    <div class="grade2" style="align-items:end">
      <div><label class="l" for="topk">Quantos jogos</label>
        <select id="topk">${[5, 10, 15, 30, 50, 100].map((k) => `<option ${opc.topk === k ? 'selected' : ''}>${k}</option>`).join('')}</select></div>
      <label class="check"><input type="checkbox" id="excluir" ${opc.excluir ? 'checked' : ''}>Excluir jogos já salvos</label>
    </div>
    <div><label class="check"><input type="checkbox" id="bonus" ${ctx.regraBonus ? 'checked' : ''}>Regra bônus</label>
      <p class="sub">Marcada, só vale jogo com exatamente uma dezena que nunca saiu na Mega da Virada (★); as outras 5 seguem as demais regras. Não muda a chance de cada jogo.</p></div>
    <div><label class="check"><input type="checkbox" id="perfil" ${opc.perfil ? 'checked' : ''}>Só jogos do perfil comum</label>
      <p class="sub">De 3 a 5 faixas (linhas da cartela), até 3 primos e até 2 inéditas da Virada (★): 90 em cada 100 sorteios são assim. Não muda a chance de cada jogo.</p></div>
    <div class="grade2"><button type="button" class="btn" data-acao="enumerar">Enumerar</button>
      <button type="button" class="btn o" data-acao="diagnosticar">Diagnosticar</button></div>`;
}

function desenharMonte() {
  const el = document.getElementById('monte');
  const ano = new Date().getFullYear();
  el.innerHTML = `
    <div><h2 class="h2">Monte Carlo</h2><p class="sub">Sorteia jogos no espaço inteiro C(60,6) em vez de um conjunto fixo, com as mesmas regras acima.</p></div>
    <div class="grade2">
      <div><label class="l" for="nmc">Jogos aleatórios</label>
        <select id="nmc">${[10000, 50000, 100000, 300000, 500000].map((n) => `<option value="${n}" ${opc.nmc === n ? 'selected' : ''}>${fmt(n)}</option>`).join('')}</select></div>
      <div><label class="l" for="peso">Peso das dezenas</label>
        <select id="peso"><option value="uniforme">Uniforme (como no sorteio)</option>
          <option value="${ano}" ${opc.peso === String(ano) ? 'selected' : ''}>Frequência de ${ano}</option>
          <option value="${ano - 1}" ${opc.peso === String(ano - 1) ? 'selected' : ''}>Frequência de ${ano - 1}</option></select></div>
    </div>
    <button type="button" class="btn largo" data-acao="simular">Simular</button>
    <p class="sub">Peso por frequência é só um experimento: o sorteio real é uniforme.</p>`;
}

function desenharResultado() {
  const el = document.getElementById('resultados');
  el.hidden = false;
  if (!resultado) return;
  if (resultado.carregando) { el.innerHTML = `<h2 class="h2">Resultados</h2>${carregando(resultado.carregando)}`; return; }
  if (resultado.erro) { el.innerHTML = `<h2 class="h2">Resultados</h2><div class="alerta erro">${e(resultado.erro)}</div>`; return; }
  const d = resultado.dados;
  let top = d.top;
  let tirados = 0;
  if (opc.excluir) {
    const antes = top.length;
    top = top.filter((j) => !salvos.contem(j.numeros));
    tirados = antes - top.length;
  }
  const taxa = `${fmt(d.aprovados)} de ${fmt(d.avaliados)} passam nas regras (${pct(d.taxa_aprovacao)})`;
  let extra = '';
  if (resultado.tipo === 'simular' && d.ic95_inferior != null) {
    extra = `<p class="sub">IC 95% (${e(d.ic95_metodo)}): ${pct(d.ic95_inferior, 2)} a ${pct(d.ic95_superior, 2)}${d.ano ? ` · pesos de ${d.ano}` : ''}.</p>`;
  }
  if (resultado.tipo === 'diagnosticar') {
    extra = `${d.numeros_inuteis?.length ? `<p class="sub"><b>Dezenas que não entram em nenhum jogo válido:</b> ${d.numeros_inuteis.map(pad).join(' ')}</p>` : ''}
      ${(d.sugestoes || []).map((s) => `<p class="sub">${e(s.replace(/^•\s*/, ''))}</p>`).join('')}`;
  }
  const motivos = (d.motivos || []).slice(0, 4).map((m) => `<div class="lv"><span>${e(m.motivo)}</span><b>${fmt(m.quantidade)}</b></div>`).join('');
  el.innerHTML = `
    <div><h2 class="h2">Resultados</h2><p class="sub">${taxa} · motor ${e(d.backend)} · ${fmt(d.segundos, 2)} s</p></div>
    ${extra}
    ${motivos ? `<details><summary class="sub" style="cursor:pointer">Por que foram recusados</summary>${motivos}</details>` : ''}
    ${tirados ? `<p class="sub">${tirados} já ${tirados === 1 ? 'estava salvo e saiu' : 'estavam salvos e saíram'} da lista.</p>` : ''}
    <div class="lista">${top.length ? top.map((j) => `
      <div class="jogo"><div style="display:flex;flex-direction:column;gap:4px">
        <div class="bolas esq">${j.numeros.map((n) => bola(n, 'pp')).join('')}</div>
        <span class="sub" style="font-size:12px">score ${fmt(j.score_analise, 2)} · regional ${fmt(j.score_regional, 1)}${j.ineditas_virada.length ? ` · ★ ${j.ineditas_virada.map(pad).join(' ')}` : ''}</span></div>
        <button type="button" class="ic" data-salvar="${j.numeros.join(',')}" aria-label="Salvar jogo ${j.numeros.join(' ')}">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z"/></svg></button></div>`).join('')
      : '<p class="sub">Nenhum jogo passou nas regras. Tente Diagnosticar ou mude o conjunto.</p>'}</div>`;
}

function filtrosDoPedido() {
  return { regra_opcional: opc.regra, impares: opc.impares, primos: opc.primos, regra_bonus: ctx.regraBonus, perfil_comum: opc.perfil };
}

async function rodar(tipoRes, caminho, corpo, texto) {
  resultado = { tipo: tipoRes, carregando: texto };
  desenharResultado();
  document.getElementById('resultados').scrollIntoView({ behavior: 'smooth', block: 'start' });
  try {
    const dados = await motor.post(caminho, corpo);
    resultado = { tipo: tipoRes, dados };
    dados.top?.forEach((j) => soltos.adicionar(j.numeros, tipoRes));
  } catch (err) {
    resultado = { tipo: tipoRes, erro: err.message };
  }
  if (main.isConnected) desenharResultado();
}

function poolValido() {
  const pool = ctx.sel;
  if (pool.length < 6 || pool.length > 20) { avisar('O conjunto precisa ter de 6 a 20 dezenas.'); return null; }
  return pool;
}

async function clique(ev) {
  const chip = ev.target.closest('[data-campo]');
  if (chip) {
    const v = chip.dataset.valor;
    opc[chip.dataset.campo] = v === '' ? null : (Number.isNaN(Number(v)) ? v : Number(v));
    chip.parentElement.querySelectorAll('[data-campo]').forEach((c) => c.setAttribute('aria-pressed', String(c === chip)));
    return;
  }
  const sv = ev.target.closest('[data-salvar]');
  if (sv) {
    const dezenas = sv.dataset.salvar.split(',').map(Number);
    if (!(await podeSalvar(dezenas))) return;
    try {
      const col = salvos.salvar(dezenas, undefined, 'buscar');
      avisar(`Salvo em ${col.nome}.`);
      sv.setAttribute('aria-pressed', 'true');
      sv.style.background = 'var(--lima)';
    } catch (err) { avisar(err.message); }
    return;
  }
  const acao = ev.target.closest('[data-acao]')?.dataset.acao;
  if (acao === 'editar') {
    if (editando) {
      const txt = document.getElementById('pool-txt');
      if (txt) ctx.definirSel(lerDezenas(txt.value).slice(0, 20));
    }
    editando = !editando;
    desenharConjunto();
    if (editando) document.getElementById('pool-txt')?.focus();
  } else if (acao === 'enumerar') {
    const pool = poolValido();
    if (pool) await rodar('enumerar', '/api/combine', { pool, top_k: opc.topk, excluir_salvos: false, ...filtrosDoPedido() }, 'Enumerando as combinações do conjunto…');
  } else if (acao === 'diagnosticar') {
    const pool = poolValido();
    if (pool) await rodar('diagnosticar', '/api/diagnose', { pool, top_k: opc.topk, ...filtrosDoPedido() }, 'Procurando o que trava o conjunto…');
  } else if (acao === 'simular') {
    const ano = opc.peso === 'uniforme' ? null : Number(opc.peso);
    await rodar('simular', '/api/simulate', { n: opc.nmc, top_k: opc.topk, ano, ...filtrosDoPedido() },
      `Sorteando ${fmt(opc.nmc)} jogos… no celular pode levar até um minuto.`);
  }
}

function mudanca(ev) {
  const t = ev.target;
  if (t.id === 'topk') opc.topk = Number(t.value);
  else if (t.id === 'excluir') { opc.excluir = t.checked; if (resultado?.dados) desenharResultado(); }
  else if (t.id === 'bonus') ctx.regraBonus = t.checked;
  else if (t.id === 'perfil') opc.perfil = t.checked;
  else if (t.id === 'nmc') opc.nmc = Number(t.value);
  else if (t.id === 'peso') opc.peso = t.value;
  else if (t.id === 'pool-txt') { ctx.definirSel(lerDezenas(t.value).slice(0, 20)); }
}
