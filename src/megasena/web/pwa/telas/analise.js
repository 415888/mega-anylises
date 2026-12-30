// Aba Análise: frequência, atrasos, testes contra o acaso e Bayes.
// Regra do projeto: a Mega-Sena é aleatória; tudo aqui é comparado com o acaso.
import { motor, getMemo } from '../motor.js';
import { e, pad, fmt, pct, bola, bolas, carregando } from '../util.js';

export const titulo = 'Análise';

const ANO = new Date().getFullYear();
const opc = { periodo: String(ANO), sims: 300 };
let main;
const cache = new Map();

export async function render(el) {
  main = el;
  main.innerHTML = `
    <section class="card" aria-label="Fonte dos dados" id="fonte"></section>
    <section class="card" aria-label="Nunca saíram na Mega da Virada" id="virada">${carregando('Lendo as edições da Virada…')}</section>
    <section class="card" aria-label="Frequência das dezenas" id="freq">${carregando('Contando as dezenas…')}</section>
    <section class="card" aria-label="Mais atrasadas" id="atraso" hidden></section>
    <section class="card" aria-label="Conferir com o R" id="conf-r" hidden></section>
    <section class="card" aria-label="Contra o acaso" id="acaso"></section>`;
  main.onclick = clique;
  desenharFonte();
  desenharAcaso();
  carregarVirada();
  carregar();
}

/** Chegou resultado novo: refaz a frequência e a lista da Virada. */
export function atualizar() {
  cache.clear();
  if (!document.getElementById('virada')) return;
  carregarVirada();
  carregar();
}

/** Dezenas que nunca saíram na Mega da Virada, lidas das edições do banco. */
async function carregarVirada() {
  let html;
  try {
    const r = await getMemo('/api/virada');
    const eds = r.edicoes;
    const q = r.ineditas.length;
    html = `<p class="sub">${eds.length} edições, de ${eds[0].ano} a ${eds.at(-1).ano} (concursos ${fmt(eds[0].concurso)} a ${fmt(eds.at(-1).concurso)}).</p>
      ${q ? bolas(r.ineditas) : '<p class="sub">Todas as 60 dezenas já saíram na Virada.</p>'}
      <p class="sub">${q} dezenas inéditas; em ${eds.length} sorteios honestos o acaso deixaria cerca de ${fmt(r.ineditas_esperadas)} de fora.${q
        ? ` Elas não estão "devendo": a chance de sair ao menos uma na próxima Virada é ${pct(r.chance_sair_alguma, 0)}, a mesma de quaisquer outras ${q} dezenas.` : ''}</p>
      <details><summary class="sub" style="cursor:pointer">Ver as ${eds.length} edições</summary>
        ${[...eds].reverse().map((d) => `<div class="lv"><span>${d.ano}</span>${bolas(d.dezenas, 'pp')}</div>`).join('')}</details>`;
  } catch (err) {
    html = `<p class="sub">${e(err.message)}</p>`;
  }
  const el = document.getElementById('virada');
  if (el) el.innerHTML = `<h2 class="h2">Nunca saíram na Mega da Virada</h2>${html}`;
}

function desenharFonte() {
  const per = [[String(ANO), String(ANO)], [String(ANO - 1), String(ANO - 1)], ['tudo', 'Todos os concursos']];
  document.getElementById('fonte').innerHTML = `
    <h2 class="h2">Fonte dos dados</h2>
    <div class="fila" role="group" aria-label="Período">${per.map(([v, t]) => `<button type="button" class="chip" data-periodo="${v}" aria-pressed="${opc.periodo === v}">${e(t)}</button>`).join('')}</div>
    <p class="sub" id="txt-fonte">Histórico oficial da Caixa, guardado no banco do app.</p>`;
}

async function carregar() {
  const q = opc.periodo === 'tudo' ? '' : `?ano=${opc.periodo}`;
  const chave = `/api/analyze${q}`;
  try {
    if (!cache.has(chave)) cache.set(chave, await motor.get(chave));
    if (!main.isConnected) return;
    desenharFreq(cache.get(chave));
  } catch (err) {
    const el = document.getElementById('freq');
    if (el) el.innerHTML = `<h2 class="h2">Frequência</h2><p class="sub">${e(err.message)}</p>`;
  }
}

function desenharFreq(a) {
  const f = a.frequencias;
  const max = Math.max(...f.map((x) => x.qtd));
  const media = a.estatisticas.freq_media;
  const per = a.periodo;
  document.getElementById('txt-fonte').textContent = per
    ? `Concursos ${fmt(per.concurso_inicial)} a ${fmt(per.concurso_final)} (${per.primeiro_sorteio} a ${per.ultimo_sorteio}).`
    : `${fmt(a.total_sorteios)} concursos do histórico oficial.`;
  const ord = [...f].sort((x, y) => y.qtd - x.qtd);
  const barra = (x) => {
    const cls = x.qtd >= a.limite_quente ? 'q' : x.qtd <= a.limite_frio ? 'f' : '';
    return `<i class="${cls}" style="height:${Math.max(3, (x.qtd / max) * 100)}%" title="${pad(x.n)}: ${x.qtd}"></i>`;
  };
  const linhaTop = (lista) => lista.map((x) => `<div class="lv"><span style="display:flex;align-items:center;gap:8px">${bola(x.n, 'pp')}</span>
    <div class="barra" style="flex:1"><i style="width:${(x.qtd / max) * 100}%"></i></div><b style="min-width:32px;text-align:right">${x.qtd}</b></div>`).join('');
  const shap = a.estatisticas.shapiro_p;
  document.getElementById('freq').innerHTML = `
    <div><h2 class="h2">Frequência</h2><p class="sub">${fmt(a.total_sorteios)} sorteios · esperado ≈ ${fmt(media, 1)} por dezena</p></div>
    <div class="mini-graf" role="img" aria-label="Frequência de cada dezena, de 1 a 60">${f.slice(0, 30).map(barra).join('')}</div>
    <div class="mini-graf" role="img" aria-hidden="true">${f.slice(30).map(barra).join('')}</div>
    <div class="legenda"><span><i style="background:var(--impar)"></i>acima de 1 desvio</span><span><i style="background:var(--par)"></i>abaixo de 1 desvio</span></div>
    <div class="grade2"><div><p class="l">Mais sorteadas</p>${linhaTop(ord.slice(0, 5))}</div>
      <div><p class="l">Menos sorteadas</p>${linhaTop(ord.slice(-5).reverse())}</div></div>
    <p class="sub">Desvio padrão ${fmt(a.estatisticas.freq_desvio_padrao, 1)}.${shap != null ? ` Shapiro-Wilk p = ${fmt(shap, 3)}.` : ''}
      Diferenças desse tamanho são normais no acaso; o teste abaixo mede isso.</p>`;
  const at = [...a.atrasos].sort((x, y) => y.qtd - x.qtd).slice(0, 8);
  const el = document.getElementById('atraso');
  el.hidden = false;
  el.innerHTML = `<div><h2 class="h2">Mais atrasadas</h2><p class="sub">Concursos desde a última vez que saíram, no período</p></div>
    <div class="grade4">${at.map((x) => `<div class="estat" style="display:flex;flex-direction:column;align-items:center;gap:4px">${bola(x.n, 'pp')}<small>${x.qtd}</small></div>`).join('')}</div>
    <p class="sub">Atraso não aumenta a chance: cada sorteio é independente.</p>`;
  desenharR(a);
}

// ---- Conferir com o R -------------------------------------------------------------
// No aparelho os testes saem do SciPy (Python). O botão roda o mesmo stats_tests.R do
// PC dentro do navegador (webR) e põe os dois lado a lado: dois motores, mesma resposta.
let ultimaAnalise = null;

function desenharR(a, conteudo = '') {
  ultimaAnalise = a;
  const el = document.getElementById('conf-r');
  if (a.fonte_testes === 'R') { el.hidden = true; return; }   // no PC com R, já veio do R
  el.hidden = false;
  el.innerHTML = `<div><h2 class="h2">Conferir com o R</h2>
      <p class="sub">Roda os mesmos testes de hipótese no R, dentro do navegador, e compara com o Python.
      Na primeira vez baixa uns 20 MB; depois funciona sem internet.</p></div>
    <button type="button" class="btn o largo" data-acao="r">Conferir com o R</button>
    <div id="res-r">${conteudo}</div>`;
}

const LINHAS_R = [
  ['Qui-quadrado (uniforme), p', 'chi2_p'],
  ['Shapiro-Wilk, p', 'shapiro_p'],
  ['Kolmogorov-Smirnov, p', 'ks_p'],
  ['Anderson-Darling, estatística', 'anderson_stat'],
];

function num(v, casas = 4) {
  return typeof v === 'number' && Number.isFinite(v) ? fmt(v, casas) : '—';
}

function htmlR(r, py, segundos) {
  const linhas = LINHAS_R.map(([nome, pv]) => `<tr><td>${e(nome)}</td>
    <td class="n">${num(r[pv])}</td><td class="n">${num(py[pv])}</td></tr>`).join('');
  const sig = r.dezenas_significativas ?? [];
  return `<table class="tabela"><thead><tr><th>Teste</th><th class="n">R</th><th class="n">Python</th></tr></thead>
      <tbody>${linhas}</tbody></table>
    <p class="sub">Estatística do qui-quadrado: R ${num(r.chi2_stat, 2)} · Python ${num(py.chi2_stat, 2)}.
      Entropia ${num(r.entropia, 4)} de ${num(r.entropia_maxima, 4)} bits · Gini ${num(r.indice_gini, 4)}.</p>
    <div class="alerta ${sig.length ? 'parcial' : 'ok'}"><b>${sig.length
      ? `${sig.length} ${sig.length === 1 ? 'dezena saiu' : 'dezenas saíram'} fora do esperado (binomial, Holm)`
      : 'Nenhuma dezena fora do acaso (binomial com correção de Holm)'}</b></div>
    <p class="sub">O Kolmogorov-Smirnov pode diferir um pouco: cada motor estima a normal de um jeito.
      R ${e(r.versao_r ?? '')} no navegador, ${fmt(segundos, 1)} s.</p>`;
}

async function conferirComR() {
  const alvo = document.getElementById('res-r');
  const a = ultimaAnalise;
  if (!alvo || !a) return;
  const t0 = performance.now();
  const aviso = (texto) => { const el = document.getElementById('res-r'); if (el) el.innerHTML = carregando(texto); };
  aviso('Preparando o R…');
  try {
    const { testesNoR } = await import('../r-aparelho.js');
    const freq = [...a.frequencias].sort((x, y) => x.n - y.n).map((x) => x.qtd);
    const r = await testesNoR(freq, a.total_sorteios, aviso);
    if (!main.isConnected || ultimaAnalise !== a) return;
    document.getElementById('res-r').innerHTML = htmlR(r, a.estatisticas, (performance.now() - t0) / 1000);
  } catch (err) {
    const el = document.getElementById('res-r');
    if (el) el.innerHTML = `<div class="alerta erro">${e(err.message)}</div>`;
  }
}

function desenharAcaso(conteudo = '', bayes = '') {
  document.getElementById('acaso').innerHTML = `
    <div><h2 class="h2">Contra o acaso</h2><p class="sub">Compara o histórico inteiro com milhares de Mega-Senas honestas simuladas.
      O esperado é não encontrar nada: p pequeno é sinal para investigar, não previsão.</p></div>
    <div><p class="l">Históricos simulados</p><div class="fila">${[100, 300, 1000].map((n) => `<button type="button" class="chip peq" data-sims="${n}" aria-pressed="${opc.sims === n}">${fmt(n)}</button>`).join('')}</div></div>
    <button type="button" class="btn largo" data-acao="inferencia">Rodar contra o acaso</button>
    <div id="res-inf">${conteudo}</div>
    <div style="border-top:1px solid #E1EAE5;padding-top:12px;display:flex;flex-direction:column;gap:10px">
      <h3 class="h2" style="font-size:15px">Bayes com MCMC</h3>
      <p class="sub">Priori Dirichlet por dezena, fator de Bayes honesto × viciado e jogos amostrados dentro das regras.</p>
      <button type="button" class="btn o largo" data-acao="bayes">Rodar análise bayesiana</button>
      <div id="res-bayes">${bayes}</div></div>`;
}

function htmlInferencia(r) {
  const testes = r.testes.map((t) => `<tr><td>${e(t.nome)}<br><span class="sub" style="font-size:11px">${e(t.resumo)}</span></td>
    <td class="n">${fmt(t.p_mc_holm ?? t.p_mc, 3)}</td><td class="n">${t.rejeita_h0 ? '⚠️' : '✓'}</td></tr>`).join('');
  const fora = r.dezenas_fora_do_ic || [];
  const nRej = r.testes.filter((t) => t.rejeita_h0).length;
  return `<p class="sub">${fmt(r.simulacoes)} históricos simulados · α = ${r.alfa} · p corrigido por Holm.</p>
    <table class="tabela"><thead><tr><th>Teste</th><th class="n">p</th><th class="n"></th></tr></thead><tbody>${testes}</tbody></table>
    ${fora.length ? `<p class="sub">Dezenas fora do IC 95%: ${fora.map((d) => `${pad(d.dezena)} (${d.vezes}×)`).join(', ')}. Em 60 dezenas, espera-se umas 3 fora só por acaso.</p>` : ''}
    <div class="alerta ${nRej ? 'parcial' : 'ok'}"><b>${nRej ? `${nRej} ${nRej === 1 ? 'teste ficou' : 'testes ficaram'} abaixo de α` : 'Nada fora do acaso'}</b>
      <p style="margin:0;font-size:13px">${nRej ? 'Vale investigar, mas não prevê o próximo sorteio. Com mais simulações o p fica mais preciso.' : 'O histórico se comporta como um sorteio honesto.'}</p></div>`;
}

function htmlBayes(r) {
  const fb = r.fator_bayes;
  const mc = r.jogos?.mcmc;
  return `${(fb.fixos || []).slice(0, 3).map((f) => `<div class="lv"><span>κ = ${fmt(f.kappa)}</span><b>${e(f.leitura)}</b></div>`).join('')}
    ${fb.hierarquico ? `<div class="lv"><span>Hierárquico</span><b>${e(fb.hierarquico.leitura)}</b></div>` : ''}
    ${mc ? `<p class="sub">${mc.cadeias} cadeias × ${fmt(mc.iteracoes)} iterações, aceitação ${fmt(mc.aceitacao * 100, 1)}%,
      ${mc.diagnosticos.every((d) => d.convergiu) ? 'convergiu (R̂ ≈ 1)' : 'sem convergência em algum diagnóstico'}.</p>
      <p class="l">Jogos finais das cadeias</p>${mc.jogos_finais.map((j) => `<div class="bolas esq">${j.map((n) => bola(n, 'pp')).join('')}</div>`).join('')}
      <p class="sub">São jogos sorteados dentro das regras, não palpites melhores que outros.</p>` : ''}`;
}

async function clique(ev) {
  const p = ev.target.closest('[data-periodo]');
  if (p) {
    opc.periodo = p.dataset.periodo;
    desenharFonte();
    document.getElementById('freq').innerHTML = carregando('Contando as dezenas…');
    carregar();
    return;
  }
  const s = ev.target.closest('[data-sims]');
  if (s) {
    opc.sims = Number(s.dataset.sims);
    s.parentElement.querySelectorAll('[data-sims]').forEach((c) => c.setAttribute('aria-pressed', String(c === s)));
    return;
  }
  const acao = ev.target.closest('[data-acao]')?.dataset.acao;
  if (acao === 'r') {
    conferirComR();
  } else if (acao === 'inferencia') {
    const alvo = document.getElementById('res-inf');
    alvo.innerHTML = carregando(`Simulando ${fmt(opc.sims)} históricos… no celular leva de 10 s a 1 min.`);
    try {
      const r = await motor.get(`/api/inferencia?simulacoes=${opc.sims}`);
      if (main.isConnected) document.getElementById('res-inf').innerHTML = htmlInferencia(r);
    } catch (err) { alvo.innerHTML = `<div class="alerta erro">${e(err.message)}</div>`; }
  } else if (acao === 'bayes') {
    const alvo = document.getElementById('res-bayes');
    alvo.innerHTML = carregando('Rodando as cadeias MCMC…');
    try {
      const r = await motor.get('/api/bayes?preditiva=200');
      if (main.isConnected) document.getElementById('res-bayes').innerHTML = htmlBayes(r);
    } catch (err) { alvo.innerHTML = `<div class="alerta erro">${e(err.message)}</div>`; }
  }
}
