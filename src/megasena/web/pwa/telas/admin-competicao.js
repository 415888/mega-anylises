// Dentro do painel do administrador: quem acertou mais dezenas num concurso.
// O ranking é do servidor (competicao.js); o resultado vem da busca do próprio app.
import { painel } from '../envio.js';
import { resultadoDo, ultimoResultado } from '../motor.js';
import { atualizar as buscarResultados } from '../atualizacao.js';
import { deBrasilia, prazo } from '../competicao.js';
import { e, pad, fmt, pct, dataBR, bola, bolas, carregando } from '../util.js';

/** O apelido dado pelo administrador vale mais que o nome digitado pela pessoa. */
export const nomeDe = (a) => a.apelido || a.nome || `Aparelho ${a.numero}`;
const FONTES = [['todos', 'Caderno e Salvos'], ['caderno', 'Só Caderno']];
let main, voltar, ultimo, concurso, fonte = 'todos', pedido = 0;
let seguir = true;            // mostra sempre o concurso mais novo, até o administrador escolher outro
const prazos = new Map();     // prazo corrigido à mão, por concurso

export async function abrirCompeticao(el, aoVoltar) {
  main = el; voltar = aoVoltar; seguir = true; concurso = null;
  main.onclick = clique;
  main.onchange = mudanca;
  main.onsubmit = (ev) => { ev.preventDefault(); escolher(Number(document.getElementById('outro').value)); };
  main.innerHTML = `
    <section class="card"><div class="linha"><h2 class="h2">Competição</h2><button type="button" class="chip" data-acao="voltar">Voltar</button></div>
      <p class="sub">Quem acertou mais dezenas, entre os jogos que chegaram ao banco antes do prazo. O ranking se refaz quando o resultado entra no app.</p>
      <div class="fila" id="concursos" role="group" aria-label="Concurso"></div>
      <form class="fila"><label class="sub" for="outro">Outro concurso</label>
        <input id="outro" type="number" inputmode="numeric" min="1" style="width:110px" required><button type="submit" class="chip">Ver</button></form>
      <div class="fila" role="group" aria-label="Quais jogos contam">${FONTES.map(([v, t]) => `<button type="button" class="chip" data-fonte="${v}">${t}</button>`).join('')}</div>
      <p class="sub">Os do Caderno valem no concurso anotado. Os Salvos não têm concurso, então valem em todos.</p></section>
    <div id="ranking" aria-live="polite" style="display:contents"></div>`;
  window.scrollTo(0, 0);
  buscarResultados();
  await atualizarCompeticao();
}

export async function atualizarCompeticao() {
  const meu = ++pedido, alvo = document.getElementById('ranking');
  if (!alvo) return;
  if (!alvo.innerHTML) alvo.innerHTML = `<section class="card">${carregando('Montando o ranking…')}</section>`;
  try {
    ultimo = await ultimoResultado().catch(() => null);
    if (seguir && ultimo) concurso = ultimo.numero;
    if (!concurso) throw new Error('Não encontrei o último concurso. Digite o número.');
    const r = await resultadoDo(concurso).catch(() => null);
    const limite = r ? prazos.get(concurso) ?? prazo(r.data) : null;
    const x = await painel.competicao({ concurso, fonte, ...(r ? { dezenas: r.dezenas.join('-'), limite: deBrasilia(limite) } : {}) });
    if (meu !== pedido || !alvo.isConnected) return;
    desenharEscolhas();
    alvo.innerHTML = r ? apurado(r, limite, x.ranking) : aguardando(x.ranking);
  } catch (err) {
    if (meu !== pedido || !alvo.isConnected) return;
    if (err.status === 401) { voltar(); return; }
    desenharEscolhas();
    alvo.innerHTML = `<section class="card"><div class="alerta erro">${e(err.message)}</div></section>`;
  }
}

function desenharEscolhas() {
  const lista = ultimo ? [[ultimo.numero, `${ultimo.numero} · último`], [ultimo.numero + 1, `${ultimo.numero + 1} · próximo`]] : [];
  if (concurso && !lista.some(([n]) => n === concurso)) lista.push([concurso, String(concurso)]);
  document.getElementById('concursos').innerHTML = lista.map(([n, t]) => `<button type="button" class="chip" data-concurso="${n}" aria-pressed="${n === concurso}">${t}</button>`).join('');
  main.querySelectorAll('[data-fonte]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.fonte === fonte)));
}

const quantosJogos = (n) => `${fmt(n)} ${n === 1 ? 'jogo' : 'jogos'}`;
const foraDoPrazo = (n) => (n ? ` · ${fmt(n)} fora do prazo` : '');

function aguardando(lista) {
  const total = lista.reduce((s, a) => s + a.jogos, 0);
  return `<section class="card"><div><h2 class="h2">Concurso ${fmt(concurso)}: aguardando o resultado</h2>
      <p class="sub">${lista.length ? `${quantosJogos(total)} de ${fmt(lista.length)} ${lista.length === 1 ? 'aparelho' : 'aparelhos'} no banco até agora.` : 'Nenhum jogo para este concurso ainda.'}</p></div>
    <button type="button" class="btn o" data-acao="buscar">Buscar o resultado agora</button>
    <div class="lista">${lista.map((a) => `<div class="jogo"><b>${e(nomeDe(a))}</b><span class="sub">${quantosJogos(a.jogos)}</span></div>`).join('')}</div></section>`;
}

function apurado(r, limite, ranking) {
  const dentro = ranking.filter((a) => a.posicao), fora = ranking.filter((a) => !a.posicao);
  const topo = dentro.filter((a) => a.posicao === 1);
  const sorteadas = new Set(r.dezenas);
  const titulo = topo.length ? `${topo.map((a) => e(nomeDe(a))).join(', ')}: ${topo[0].melhor} ${topo[0].melhor === 1 ? 'acerto' : 'acertos'}` : 'Ninguém no ranking';
  return `<section class="card"><div><p class="l">Concurso ${fmt(r.numero)} · ${dataBR(r.data)}</p>${bolas(r.dezenas)}</div>
      <div><h2 class="h2">${titulo}</h2>
      <p class="sub">${topo.length > 1 ? 'Empate no primeiro lugar.' : topo.length ? 'Primeiro lugar.' : 'Nenhum jogo chegou ao banco antes do prazo deste concurso.'}</p></div>
      <div><label class="l" for="prazo">Valem os jogos que chegaram até (Brasília)</label>
        <input id="prazo" type="datetime-local" value="${e(limite)}" required></div></section>
    ${dentro.length ? `<section class="card"><h2 class="h2">Ranking</h2><div class="lista">${dentro.map((a) => `
      <div class="jogo" style="flex-direction:column;align-items:stretch">
        <div class="linha"><b>${a.posicao}º ${e(nomeDe(a))}</b><b>${a.melhor} ${a.melhor === 1 ? 'acerto' : 'acertos'}</b></div>
        ${a.melhores.map((j) => `<div class="bolas esq">${j.dezenas.map((n) => (sorteadas.has(n) ? bola(n, 'pp') : `<span class="bola pp vazia">${pad(n)}</span>`)).join('')}</div>`).join('')}
        <span class="sub" style="font-size:12px">${a.quantos > a.melhores.length ? `e mais ${quantosJogos(a.quantos - a.melhores.length)} com o mesmo acerto · ` : ''}${quantosJogos(a.jogos)}${foraDoPrazo(a.atrasados)}${a.melhor ? ` · chance ao acaso de chegar a ${a.melhor}: ${a.chance < 0.001 ? 'menos de 0,1%' : pct(a.chance)}` : ''}</span>
      </div>`).join('')}</div>
      <p class="sub">Mesmo acerto, mesma posição. Quem tem mais jogos, ou jogos com mais dezenas, tende a acertar mais: a chance ao acaso mostra quanto disso já era esperado. O ranking mede sorte e não prevê o próximo sorteio.</p></section>` : ''}
    ${fora.length ? `<section class="card"><div><h2 class="h2">Fora do ranking</h2><p class="sub">Os jogos chegaram ao banco depois do prazo.</p></div>
      <div class="lista">${fora.map((a) => `<div class="jogo"><b>${e(nomeDe(a))}</b><span class="sub">${quantosJogos(a.atrasados)}</span></div>`).join('')}</div></section>` : ''}`;
}

function escolher(n) {
  if (!Number.isInteger(n) || n < 1) return;
  concurso = n; seguir = n === ultimo?.numero;
  atualizarCompeticao();
}

function mudanca(ev) {
  if (ev.target.id !== 'prazo' || !ev.target.value) return;
  prazos.set(concurso, ev.target.value.slice(0, 16));
  atualizarCompeticao();
}

async function clique(ev) {
  const b = ev.target.closest('button');
  if (!b) return;
  if (b.dataset.concurso) escolher(Number(b.dataset.concurso));
  else if (b.dataset.fonte) { fonte = b.dataset.fonte; await atualizarCompeticao(); }
  else if (b.dataset.acao === 'voltar') { pedido++; voltar(); }
  else if (b.dataset.acao === 'buscar') { b.disabled = true; await buscarResultados(true); await atualizarCompeticao(); }
}
