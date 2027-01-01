// Aba Caderno: jogos feitos, guardados no aparelho e conferidos com o banco de concursos.
import { motor, ultimoResultado } from '../motor.js';
import { atualizar as buscarResultados, situacaoBusca } from '../atualizacao.js';
import { avisos, cartaoAvisos, verAcertos } from '../avisos.js';
import { caderno } from '../local.js';
import { e, pad, fmt, reais, dataBR, bola, avisar, carregando, lerDezenas, baixar, escolherArquivo, MESES } from '../util.js';

export const titulo = 'Caderno';

const hoje = new Date();
let ctx, main;
let filtroAno = 'todos';
let editandoId = null;
let pedidoConcursos = 0;
let cotaEditada = null;   // o bolão de um jogo em edição, que o formulário não mostra
const form = { ano: hoje.getFullYear(), mes: hoje.getMonth() + 1, tipo: 'comum' };

export async function render(el, app) {
  ctx = app; main = el;
  main.innerHTML = `
    <section class="card" aria-label="Resumo" id="resumo">${carregando('Conferindo seus jogos…')}</section>
    <section class="card" aria-label="Acertos do sorteio" id="avisos">${cartaoAvisos()}</section>
    <section class="card" aria-label="Anotar jogo feito" id="anotar"></section>
    <section class="card" aria-label="Backup">
      <div><h2 class="h2">Backup e planilha</h2><p class="sub">Se você limpar o navegador ou trocar de celular, só o backup traz os jogos de volta. Exporte de vez em quando;
        o CSV é o mesmo do app no PC.</p></div>
      <div class="grade2"><button type="button" class="btn o" data-acao="exportar">Exportar CSV</button>
        <button type="button" class="btn o" data-acao="importar">Importar CSV</button></div></section>`;
  main.onclick = clique;
  main.onchange = mudanca;
  main.onsubmit = salvar;
  window.addEventListener('ms:busca', mostrarBusca);
  window.addEventListener('ms:avisos', desenharAvisos);
  const daCartela = app.anotar && app.sel.length >= 6;
  app.anotar = false;
  desenharForm();
  if (daCartela) {
    document.getElementById('dz').value = app.sel.map(pad).join(' ');
    document.getElementById('anotar').scrollIntoView();
  }
  await conferir();
}

/** Chegou resultado novo: confere de novo sem mexer no formulário. */
export async function atualizar() {
  if (!document.getElementById('resumo')) return;
  await conferir();
  await carregarConcursos(document.getElementById('conc')?.value);
}

/** Texto do prêmio de um jogo conferido. */
function premioDoJogo(j) {
  if (j.situacao !== 'conferido') return '';
  if (j.premio != null) return `prêmio ${reais(j.premio)} (anotado por você)`;
  if (j.premio_pendente) return 'prêmio ainda não divulgado';
  return j.premio_estimado ? `${j.cota ? 'sua parte' : 'prêmio'} ${reais(j.premio_estimado)}` : '';
}

/** Um prêmio de milhões não cabe no quadro com a letra normal. */
const longo = (v) => (Math.abs(v ?? 0) >= 1e6 ? 'longo' : '');

function linhaDaBusca() {
  const s = situacaoBusca();
  if (s.buscando) return 'Buscando resultados…';
  if (s.erro) return 'Não consegui buscar resultados agora. Vale o que já está no app.';
  if (!s.fonte) return '';
  const hora = s.em?.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
  return `Resultados conferidos às ${hora} ${s.fonte === 'caixa-api' ? 'com a Caixa' : 'com a fonte reserva; a Caixa não respondeu'}.`;
}
function mostrarBusca() {
  const el = document.getElementById('busca');
  if (el) el.textContent = linhaDaBusca();
}

async function conferir() {
  const todos = caderno.todos();
  const el = document.getElementById('resumo');
  if (!todos.length) {
    el.innerHTML = `<div><h2 class="h2">Seus jogos</h2><p class="sub">Nenhum jogo anotado ainda. Use o formulário abaixo:
      com o número do concurso, o caderno confere sozinho com o resultado do banco.</p></div>`;
    return;
  }
  if (!motor.estado().pronto) {
    el.innerHTML = `<div><h2 class="h2">Seus jogos</h2><p class="sub">${todos.length} ${todos.length === 1 ? 'jogo anotado' : 'jogos anotados'} neste aparelho.</p></div>
      ${carregando('A conferência aparece quando o motor terminar de carregar.')}`;
  }
  try {
    const r = await motor.post('/api/conferir', { jogos: caderno.paraConferir(todos) });
    if (!document.getElementById('resumo')) return;
    r.jogos.forEach((j, i) => { j.idLocal = todos[i].id; });
    desenharResumo(r);
  } catch (err) {
    el.innerHTML = `<h2 class="h2">Seus jogos</h2><p class="sub">Não consegui conferir: ${e(err.message)}</p>`;
  }
}

function desenharResumo(r) {
  const anos = r.anos;
  if (filtroAno !== 'todos' && !anos.includes(Number(filtroAno))) filtroAno = 'todos';
  const jogos = r.jogos.filter((j) => filtroAno === 'todos' || j.ano === Number(filtroAno))
    .sort((a, b) => (b.ano - a.ano) || (b.mes - a.mes) || ((b.concurso || 0) - (a.concurso || 0)));
  const tot = filtroAno === 'todos' ? r.total : r.por_ano.find((x) => x.ano === Number(filtroAno));
  const saldo = tot?.saldo ?? 0;
  const situacao = (j) => {
    if (j.situacao === 'conferido') {
      const n = j.acertos.length;
      const faixa = j.faixas.sena ? 'SENA!' : j.faixas.quina ? 'quina' : j.faixas.quadra ? 'quadra' : 'sem prêmio';
      return `${n} ${n === 1 ? 'acerto' : 'acertos'} · ${faixa}`;
    }
    if (j.situacao === 'aguardando') return 'aguardando o sorteio';
    return 'sem concurso: anote o número para conferir';
  };
  document.getElementById('resumo').innerHTML = `
    <div class="linha"><div><h2 class="h2">${filtroAno === 'todos' ? 'Todos os anos' : e(filtroAno)}</h2>
      <p class="sub" id="busca" role="status">${e(linhaDaBusca())}</p></div>
      <button type="button" class="chip peq" data-acao="atualizar">Atualizar agora</button></div>
    <div class="fila" role="group" aria-label="Filtrar por ano">
      ${[...anos.map(String), 'todos'].map((a) => `<button type="button" class="chip peq" data-ano="${a}" aria-pressed="${filtroAno === a}">${a === 'todos' ? 'Todos' : a}</button>`).join('')}</div>
    <div class="grade3">
      <div class="estat"><p>${reais(tot?.gasto)}</p><small>gasto</small></div>
      <div class="estat"><p class="${longo(tot?.premios)}">${reais(tot?.premios)}</p><small>prêmios</small></div>
      <div class="estat"><p class="${longo(saldo)}" style="color:${saldo < 0 ? '#9A2A1B' : 'var(--verde)'}">${saldo < 0 ? '−' : ''}${reais(Math.abs(saldo))}</p><small>saldo</small></div>
    </div>
    ${tot ? `<p class="sub">${fmt(tot.apostas_simples)} ${tot.apostas_simples === 1 ? 'aposta simples' : 'apostas simples'}. O acaso esperava ${fmt(tot.esperado.quadra, 4)} quadras e ${fmt(tot.esperado.quina, 6)} quinas; vieram ${tot.faixas.quadra} e ${tot.faixas.quina}.</p>` : ''}
    ${tot?.premio_pendente ? `<p class="sub"><b>${tot.premio_pendente === 1 ? '1 jogo premiado espera' : `${tot.premio_pendente} jogos premiados esperam`} o valor do prêmio.</b> A Caixa ainda não divulgou, por isso ele não entrou no saldo.</p>` : ''}
    <div class="lista">${jogos.map((j) => `
      <div class="jogo" style="flex-direction:column;align-items:stretch">
        <div class="linha"><b style="font-size:13px">${j.concurso ? `Concurso ${fmt(j.concurso)}` : 'Sem concurso'}${j.data_sorteio ? ` · ${dataBR(j.data_sorteio).slice(0, 5)}` : ''} · ${j.tipo === 'virada' ? 'Virada' : 'Comum'}${j.cota ? ` · bolão ${e(j.cota)}` : ''}</b>
          <span class="sub" style="font-size:12px">${MESES[j.mes - 1].slice(0, 3)}/${j.ano}</span></div>
        <div class="bolas esq">${(Array.isArray(j.dezenas) ? j.dezenas : String(j.dezenas).split(' ').map(Number)).map((n) => (j.acertos?.includes(n) ? bola(n, 'pp') : `<span class="bola pp vazia">${pad(n)}</span>`)).join('')}</div>
        <div class="linha"><span class="sub" style="font-size:12px">${e(situacao(j))}</span><b style="font-size:13px">${reais(j.valor)}</b></div>
        ${premioDoJogo(j) ? `<p class="premio">${e(premioDoJogo(j))}</p>` : ''}
        ${j.observacao ? `<p class="sub" style="font-size:12px">${e(j.observacao)}</p>` : ''}
        <div class="fila"><button type="button" class="chip peq" data-editar="${e(j.idLocal)}">Editar</button>
          <button type="button" class="chip peq" data-excluir="${e(j.idLocal)}">Excluir</button></div>
      </div>`).join('')}</div>`;
}

async function desenharForm(j = null) {
  const el = document.getElementById('anotar');
  const v = j || { ano: form.ano, mes: form.mes, tipo: form.tipo, concurso: '', dezenas: [], valor_pago: '', premio: '', observacao: '' };
  cotaEditada = j?.cota ?? null;
  form.ano = v.ano; form.mes = v.mes; form.tipo = v.tipo;
  el.innerHTML = `
    <div><h2 class="h2">${j ? 'Editar jogo' : 'Anotar jogo feito'}</h2><p class="sub">Com o número do concurso, o caderno confere sozinho com o resultado do banco.</p></div>
    <form id="f-caderno" style="display:flex;flex-direction:column;gap:12px">
      <div class="grade2">
        <div><label class="l" for="ano">Ano</label><input id="ano" name="ano" type="number" inputmode="numeric" min="1996" max="2100" value="${e(v.ano)}"></div>
        <div><label class="l" for="mes">Mês</label><select id="mes" name="mes">${MESES.map((m, i) => `<option value="${i + 1}" ${v.mes === i + 1 ? 'selected' : ''}>${m}</option>`).join('')}</select></div>
      </div>
      <div><p class="l">Tipo de concurso</p><div class="fila">
        <button type="button" class="chip" data-tipo="comum" aria-pressed="${v.tipo === 'comum'}">Comum</button>
        <button type="button" class="chip" data-tipo="virada" aria-pressed="${v.tipo === 'virada'}">Mega da Virada</button></div></div>
      <div><label class="l" for="conc">Concurso</label><select id="conc" name="concurso"><option value="">Ainda não sei</option></select></div>
      <div><label class="l" for="dz">Dezenas apostadas (6 a 20)</label>
        <input id="dz" name="dezenas" inputmode="numeric" placeholder="05 12 28 33 41 57" value="${e((v.dezenas || []).map(pad).join(' '))}">
        <button type="button" class="chip peq" style="margin-top:6px" data-acao="da-cartela">Usar as dezenas da cartela</button></div>
      <div class="grade2">
        <div><label class="l" for="vp">Valor pago (R$)</label><input id="vp" name="valor_pago" inputmode="decimal" value="${e(v.valor_pago ?? '')}"></div>
        <div><label class="l" for="pr">Prêmio (R$)</label><input id="pr" name="premio" inputmode="decimal" value="${e(v.premio ?? '')}"></div>
      </div>
      <div><label class="l" for="obs">Anotação</label><input id="obs" name="observacao" maxlength="500" value="${e(v.observacao ?? '')}"></div>
      <div class="grade2">${j ? '<button type="button" class="btn o" data-acao="cancelar">Cancelar</button>' : ''}
        <button type="submit" class="btn" ${j ? '' : 'style="grid-column:1/-1"'}>${j ? 'Salvar alterações' : 'Salvar no caderno'}</button></div>
    </form>`;
  await carregarConcursos(v.concurso);
}

async function carregarConcursos(escolhido) {
  let sel = document.getElementById('conc');
  if (!sel) return;
  const pedido = ++pedidoConcursos;
  // O próximo concurso ainda não está no banco, mas é o que se anota antes do sorteio.
  let proximo = '';
  try {
    const u = await ultimoResultado();
    const noFuturo = form.ano * 12 + form.mes >= Number(u.data.slice(0, 4)) * 12 + Number(u.data.slice(5, 7));
    if (noFuturo) {
      const n = u.numero + 1;
      proximo = `<option value="${n}" ${Number(escolhido) === n ? 'selected' : ''}>${n} · próximo sorteio</option>`;
    }
  } catch { /* sem o último concurso, segue sem a opção */ }
  sel = document.getElementById('conc');
  if (!sel || pedido !== pedidoConcursos) return;
  const vazio = '<option value="">Ainda não sei</option>';
  if (!motor.estado().pronto) sel.innerHTML = vazio + proximo;
  try {
    const r = await motor.get(`/api/concursos-do-mes?ano=${form.ano}&mes=${form.mes}`);
    if (pedido !== pedidoConcursos || !sel.isConnected) return;
    escolhido = sel.value || escolhido;   // escolha feita enquanto o motor carregava
    const lista = r.concursos.filter((c) => (form.tipo === 'virada' ? c.virada : true)).reverse();
    sel.innerHTML = `${vazio}${proximo.replace(' selected', '')}${lista.map((c) => `<option value="${c.numero}" ${Number(escolhido) === c.numero ? 'selected' : ''}>${c.numero} · ${dataBR(c.data).slice(0, 5)}${c.virada ? ' · Virada' : ''}</option>`).join('')}`;
    if (escolhido) sel.value = String(Number(escolhido));
    if (escolhido && !sel.value) {
      sel.insertAdjacentHTML('beforeend', `<option value="${Number(escolhido)}" selected>${Number(escolhido)}</option>`);
    }
  } catch { /* fica só "ainda não sei" */ }
}

const lerValor = (t) => {
  t = String(t || '').replace('R$', '').trim();
  if (!t) return null;
  if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.');
  const n = Number(t);
  return Number.isNaN(n) ? null : n;
};

function desenharAvisos() { const el = document.getElementById('avisos'); if (el) el.innerHTML = cartaoAvisos(); }

export function sair() {
  window.removeEventListener('ms:busca', mostrarBusca);
  window.removeEventListener('ms:avisos', desenharAvisos);
}

async function salvar(ev) {
  ev.preventDefault();
  const f = new FormData(ev.target);
  const jogo = {
    ano: f.get('ano'), mes: f.get('mes'), tipo: form.tipo, concurso: f.get('concurso') || null,
    dezenas: lerDezenas(f.get('dezenas')), valor_pago: lerValor(f.get('valor_pago')),
    premio: lerValor(f.get('premio')), observacao: f.get('observacao') || null, cota: cotaEditada,
  };
  try {
    if (editandoId) { caderno.atualizar(editandoId, jogo); avisar('Jogo atualizado.'); } else { caderno.adicionar(jogo); avisar('Anotado no caderno.'); }
    editandoId = null;
    desenharForm();
    const conferencia = conferir();   // mostra o jogo já, mesmo com o motor carregando
    document.getElementById('resumo').scrollIntoView({ behavior: 'smooth' });
    await conferencia;
  } catch (err) {
    avisar(err.message);
  }
}

async function clique(ev) {
  const a = ev.target.closest('[data-ano]');
  if (a) { filtroAno = a.dataset.ano; await conferir(); return; }
  const t = ev.target.closest('[data-tipo]');
  if (t) {
    form.tipo = t.dataset.tipo;
    t.parentElement.querySelectorAll('[data-tipo]').forEach((c) => c.setAttribute('aria-pressed', String(c === t)));
    await carregarConcursos(document.getElementById('conc')?.value);
    return;
  }
  const ed = ev.target.closest('[data-editar]');
  if (ed) {
    const j = caderno.todos().find((x) => x.id === ed.dataset.editar);
    if (j) { editandoId = j.id; await desenharForm(j); document.getElementById('anotar').scrollIntoView({ behavior: 'smooth' }); }
    return;
  }
  const ex = ev.target.closest('[data-excluir]');
  if (ex) {
    if (ex.dataset.confirmar !== '1') { ex.dataset.confirmar = '1'; ex.textContent = 'Toque de novo para excluir'; return; }
    caderno.remover(ex.dataset.excluir);
    avisar('Jogo excluído.');
    await conferir();
    return;
  }
  const acao = ev.target.closest('[data-acao]')?.dataset.acao;
  if (acao === 'atualizar') {
    const s = await buscarResultados(true);
    mostrarBusca();
    avisar(s.erro ? linhaDaBusca() : 'Resultados em dia.');
  } else if (acao === 'ver-acertos') await verAcertos();
  else if (acao === 'avisos') {
    ev.target.closest('[data-acao]').disabled = true;
    await (avisos.estado() === 'ligado' ? avisos.desligar() : avisos.ligar());
  } else if (acao === 'da-cartela') {
    const sel = ctx.sel;
    if (sel.length < 6) avisar('Marque de 6 a 20 dezenas na cartela, em Jogar.');
    else document.getElementById('dz').value = sel.map(pad).join(' ');
  } else if (acao === 'cancelar') { editandoId = null; await desenharForm(); }
  else if (acao === 'exportar') {
    if (!caderno.todos().length) { avisar('O caderno está vazio.'); return; }
    baixar(`caderno-mega-sena-${new Date().toISOString().slice(0, 10)}.csv`, `\uFEFF${caderno.exportarCSV()}`, 'text/csv');
  } else if (acao === 'importar') {
    const texto = await escolherArquivo('.csv,text/csv');
    if (texto == null) return;
    try { avisar(`${caderno.importarCSV(texto)} jogos importados.`); await conferir(); } catch (err) { avisar(err.message, 6000); }
  }
}

async function mudanca(ev) {
  const t = ev.target;
  if (t.id === 'ano' || t.id === 'mes') {
    form.ano = Number(document.getElementById('ano').value) || form.ano;
    form.mes = Number(document.getElementById('mes').value) || form.mes;
    await carregarConcursos();
  }
}
