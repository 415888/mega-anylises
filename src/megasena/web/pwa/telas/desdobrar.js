// Desdobrar: de 7 a 20 dezenas da cartela para todas as apostas de 6, com custo e chance.
// A conta é do motor (/api/desdobrar); aqui só se desenha.
import { motor } from '../motor.js';
import { salvos } from '../local.js';
import { podeSalvar } from '../perfil.js';
import { e, pad, fmt, reais, bola, avisar, carregando, lerDezenas } from '../util.js';

export const titulo = 'Desdobrar';

const MIN = 7, MAX = 20;
let ctx, main;
let resultado = null;   // resposta do motor, com `jogos` crescendo a cada "Mostrar mais"
let pedido = 0;

export async function render(el, app) {
  ctx = app; main = el;
  main.innerHTML = `
    <section class="card" aria-label="Dezenas">
      <div><h2 class="h2">Desdobramento</h2>
        <p class="sub">Todas as apostas de 6 que as suas dezenas formam, quanto custam e a chance de sena.</p></div>
      <div><label class="l" for="desd-txt">Dezenas (7 a 20), separadas por espaço</label>
        <input id="desd-txt" inputmode="numeric" autocomplete="off" value="${e(ctx.sel.map(pad).join(' '))}"></div>
      <div id="desd-bolas"></div>
      <a class="btn o largo" href="#/jogar">Marcar na cartela</a>
    </section>
    <section class="card" aria-label="Apostas" id="desd-res" aria-live="polite" hidden></section>`;
  main.onclick = clique;
  main.onchange = (ev) => {
    if (ev.target.id !== 'desd-txt') return;
    ctx.definirSel(lerDezenas(ev.target.value).slice(0, MAX));
    ev.target.value = ctx.sel.map(pad).join(' ');
    calcular();
  };
  await calcular();
}

async function calcular() {
  const meu = ++pedido;
  const sel = ctx.sel;
  resultado = null;
  document.getElementById('desd-bolas').innerHTML = `
    ${sel.length ? `<div class="bolas esq">${sel.map((n) => bola(n, 'p')).join('')}</div>` : ''}
    ${sel.length < MIN ? `<p class="sub">${sel.length === 1 ? '1 dezena marcada' : `${sel.length} dezenas marcadas`}. Marque pelo menos ${MIN}.</p>` : ''}`;
  const el = document.getElementById('desd-res');
  el.hidden = sel.length < MIN;
  if (el.hidden) return;
  el.innerHTML = carregando('Montando as apostas…');
  try {
    const r = await motor.post('/api/desdobrar', { dezenas: sel });
    if (meu !== pedido || !el.isConnected) return;   // mudou as dezenas ou saiu da tela
    resultado = r;
    desenhar(el);
  } catch (err) {
    if (meu === pedido && el.isConnected) el.innerHTML = `<div class="alerta erro">${e(err.message)}</div>`;
  }
}

const linha = (nums) => {
  const salvo = salvos.contem(nums);
  return `<div class="jogo"><div class="bolas esq">${nums.map((n) => bola(n, 'pp')).join('')}</div>
    <button type="button" class="ic" data-salvar="${nums.join(',')}" aria-pressed="${salvo}" ${salvo ? 'style="background:var(--lima)"' : ''} aria-label="Salvar jogo ${nums.join(' ')}">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z"/></svg></button></div>`;
};

function desenhar(el) {
  const r = resultado;
  el.innerHTML = `
    <div class="lv"><span>Apostas de 6</span><b>${fmt(r.apostas)}</b></div>
    <div class="lv"><span>Custo${r.preco === null ? '' : ` (${reais(r.preco)} cada)`}</span><b>${r.custo === null ? 'sem o preço no banco' : reais(r.custo)}</b></div>
    <div class="lv"><span>Chance de sena</span><b>1 em ${fmt(Math.round(r.um_em))}</b></div>
    <p class="sub">São ${fmt(r.apostas)} chances em ${fmt(r.combinacoes)}. Mais dezenas dão mais chance só porque são mais apostas pagas: custo e chance crescem na mesma proporção. Marcar as ${r.dezenas.length} num bilhete só custa e vale o mesmo que fazer as apostas uma a uma.</p>
    <h2 class="h2">Lista de apostas</h2>
    <div class="lista" id="desd-lista">${r.jogos.map(linha).join('')}</div>
    <p class="sub" id="desd-conta"></p>
    <button type="button" class="btn o largo" data-acao="mais">Mostrar mais</button>
    <p class="sub">18+. Loteria é gasto com diversão, não investimento.</p>`;
  contar(el);
}

function contar(el) {
  const vistos = resultado.jogos.length;
  el.querySelector('#desd-conta').textContent = `Mostrando ${fmt(vistos)} de ${fmt(resultado.apostas)}.`;
  el.querySelector('[data-acao=mais]').hidden = vistos >= resultado.apostas;
}

async function mais(botao) {
  const r = resultado;
  botao.disabled = true;
  try {
    const { jogos } = await motor.post('/api/desdobrar', { dezenas: r.dezenas, inicio: r.jogos.length, quantos: 100 });
    if (r !== resultado || !botao.isConnected) return;
    r.jogos.push(...jogos);
    document.getElementById('desd-lista').insertAdjacentHTML('beforeend', jogos.map(linha).join(''));
    contar(document.getElementById('desd-res'));
  } catch (err) { avisar(err.message); }
  botao.disabled = false;
}

async function clique(ev) {
  const sv = ev.target.closest('[data-salvar]');
  if (sv) {
    const dezenas = sv.dataset.salvar.split(',').map(Number);
    if (!(await podeSalvar(dezenas))) return;
    try {
      const col = salvos.salvar(dezenas, undefined, 'desdobrar');
      avisar(`Salvo em ${col.nome}.`);
      sv.setAttribute('aria-pressed', 'true');
      sv.style.background = 'var(--lima)';
    } catch (err) { avisar(err.message); }
    return;
  }
  const botao = ev.target.closest('[data-acao=mais]');
  if (botao && resultado) await mais(botao);
}
