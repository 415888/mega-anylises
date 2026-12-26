// Dentro do painel do administrador: escolher jogos com o score da análise acima de um mínimo.
// O score é o mesmo de Jogar e de Buscar; a conta é do motor (score_minimo.py).
import { motor } from '../motor.js';
import { salvos } from '../local.js';
import { SUGESTAO } from '../gosto.js';
import { e, fmt, pct, bolas, avisar, carregando } from '../util.js';

const COLECAO = 'Score';
const opc = { minimo: 9, quantos: 20, ordem: 'maiores' };
const ORDENS = [['maiores', 'Maiores scores'], ['variados', 'Variados']];
let main, voltar, dados, marcados, pedido = 0, destino;

/** Onde os escolhidos ficam. O site do PC troca por outro, com as mesmas funções (static/admin.js). */
const noAparelho = {
  preparar: async () => {},
  contem: (dezenas) => salvos.contem(dezenas),
  async guardar(jogos) {
    const col = salvos.colecoes().find((c) => c.nome.toLowerCase() === COLECAO.toLowerCase()) || salvos.criarColecao(COLECAO);
    // Como as sugestões: jogo escolhido pelo app não ensina o gosto de ninguém.
    for (const j of jogos) salvos.salvar(j, col.id, SUGESTAO);
    return `${jogos.length} ${jogos.length === 1 ? 'jogo salvo' : 'jogos salvos'} em ${col.nome}.`;
  },
};

export function abrirScore(el, aoVoltar, onde = noAparelho) {
  main = el; voltar = aoVoltar; destino = onde; dados = null; marcados = new Set();
  main.onclick = clique;
  main.onsubmit = (ev) => { ev.preventDefault(); buscar(); };
  main.onchange = mudanca;
  main.innerHTML = `
    <section class="card"><div class="linha"><h2 class="h2">Combinações por score</h2><button type="button" class="chip" data-acao="voltar">Voltar</button></div>
      <p class="sub">Jogos aprovados pelas regras com o score da análise, o mesmo de Jogar e de Buscar, acima do mínimo.</p>
      <form style="display:flex;flex-direction:column;gap:12px">
        <div class="grade2"><div><label class="l" for="minimo">Score acima de</label>
            <input id="minimo" type="number" inputmode="decimal" min="0" max="20" step="0.1" value="${opc.minimo}" required></div>
          <div><label class="l" for="quantos">Quantos jogos</label>
            <select id="quantos">${[10, 20, 50, 100].map((n) => `<option ${n === opc.quantos ? 'selected' : ''}>${n}</option>`).join('')}</select></div></div>
        <div class="fila" role="group" aria-label="Quais jogos">${ORDENS.map(([v, t]) => `<button type="button" class="chip" data-ordem="${v}" aria-pressed="${opc.ordem === v}">${t}</button>`).join('')}</div>
        <button type="submit" class="btn largo">Buscar</button></form></section>
    <section class="card" id="res-score" aria-label="Combinações encontradas"></section>`;
  window.scrollTo(0, 0);
  buscar();
}

async function buscar() {
  const meu = ++pedido;
  opc.minimo = Number(document.getElementById('minimo').value);
  opc.quantos = Number(document.getElementById('quantos').value);
  const alvo = document.getElementById('res-score');
  alvo.innerHTML = carregando('Procurando as combinações…');
  dados = null; marcados.clear();
  try {
    const [r] = await Promise.all([motor.get(`/api/score?minimo=${opc.minimo}&quantos=${opc.quantos}&ordem=${opc.ordem}`), destino.preparar()]);
    if (meu !== pedido || !alvo.isConnected) return;
    dados = r;
    desenhar(alvo);
  } catch (err) {
    if (meu === pedido && alvo.isConnected) alvo.innerHTML = `<div class="alerta erro">${e(err.message)}</div>`;
  }
}

function comparacao({ parcela, historico: h }) {
  if (!h || h.p == null) return 'O score organiza a escolha; não aumenta a chance de ganhar.';
  const igual = h.p >= 0.05;
  return `Nos ${fmt(h.sorteios)} sorteios reais até 2024, ${pct(h.parcela)} passariam neste filtro, contra ${pct(parcela)} de jogos ao acaso (p = ${fmt(h.p, 2)}). ${igual
    ? 'A diferença cabe no acaso: score alto não sai mais.'
    : 'A diferença foi além do comum, mas testar vários mínimos produz isso por sorte; não é previsão.'}`;
}

function desenhar(alvo) {
  const { jogos, combinacoes, parcela } = dados;
  const total = combinacoes ? `Cerca de ${fmt(combinacoes / 1e6, combinacoes < 1e7 ? 1 : 0)} milhões de combinações passam, ${pct(parcela)} de todas.`
    : 'Combinações assim são muito raras.';
  alvo.innerHTML = `<div><h2 class="h2">Score acima de ${fmt(dados.minimo, dados.minimo % 1 ? 1 : 0)}</h2><p class="sub">${total}</p></div>
    <p class="sub">${comparacao(dados)}</p>
    ${jogos.length ? `<label class="check"><input type="checkbox" id="marcar-todos">Marcar todas</label>
    <div class="lista">${jogos.map((j, i) => {
    const ja = destino.contem(j.numeros);
    return `<label class="jogo marcavel bom"><input type="checkbox" data-jogo="${i}" ${ja ? 'disabled' : ''} aria-label="Escolher ${j.numeros.join(' ')}">
        <span style="display:flex;flex-direction:column;gap:4px">${bolas(j.numeros, 'pp')}
        <span class="sub" style="font-size:12px">score ${fmt(j.score_analise, 2)} · regional ${fmt(j.score_regional, 1)}${ja ? ' · já salvo' : ''}</span></span></label>`;
  }).join('')}</div>
    <div class="barra-marcados" style="grid-template-columns:minmax(0,1fr)"><button type="button" class="btn largo" data-acao="salvar" disabled></button></div>`
    : `<p class="sub">Nenhum jogo ${opc.ordem === 'variados' ? 'apareceu nos sorteios ao acaso. Tente “Maiores scores” ou um mínimo menor.' : 'chega a esse score. Tente um mínimo menor.'}</p>`}`;
  contar();
}

function contar() {
  const b = main.querySelector('[data-acao="salvar"]');
  if (!b) return;
  b.disabled = !marcados.size;
  b.textContent = marcados.size ? `Salvar ${marcados.size} ${marcados.size === 1 ? 'escolhida' : 'escolhidas'}` : 'Marque as que quiser salvar';
  const livres = main.querySelectorAll('[data-jogo]:not(:disabled)').length;
  const todos = document.getElementById('marcar-todos');
  todos.disabled = !livres;
  todos.checked = livres > 0 && marcados.size === livres;
}

function mudanca(ev) {
  const t = ev.target;
  if (t.id === 'marcar-todos') {
    main.querySelectorAll('[data-jogo]:not(:disabled)').forEach((c) => { c.checked = t.checked; marcar(c); });
  } else if (t.dataset.jogo) marcar(t); else return;
  contar();
}
function marcar(c) { if (c.checked) marcados.add(Number(c.dataset.jogo)); else marcados.delete(Number(c.dataset.jogo)); }

async function salvar() {
  const alvo = document.getElementById('res-score'), estes = dados;
  main.querySelector('[data-acao="salvar"]').disabled = true;
  try {
    avisar(await destino.guardar([...marcados].map((i) => estes.jogos[i].numeros)), 5000);
  } catch (err) { avisar(err.message, 5000); }
  if (dados !== estes || !alvo.isConnected) return;   // já buscou outra lista ou saiu daqui
  marcados.clear();
  desenhar(alvo);
}

function clique(ev) {
  const o = ev.target.closest('[data-ordem]');
  if (o) {
    opc.ordem = o.dataset.ordem;
    main.querySelectorAll('[data-ordem]').forEach((c) => c.setAttribute('aria-pressed', String(c === o)));
    buscar();
    return;
  }
  const acao = ev.target.closest('[data-acao]')?.dataset.acao;
  if (acao === 'voltar') { pedido++; voltar(); } else if (acao === 'salvar') salvar();
}
