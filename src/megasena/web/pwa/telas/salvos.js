// Salvos: coleções de jogos guardadas no aparelho, e os jogos gerados nesta sessão.
import { motor } from '../motor.js';
import { salvos, soltos, exportarTudo, importarTudo } from '../local.js';
import { e, bola, avisar, baixar, escolherArquivo, dataBR, fmt } from '../util.js';

export const titulo = 'Salvos';

let ctx, main;
let colAtual = null;
let criando = false;

export async function render(el, app) {
  ctx = app; main = el;
  main.onclick = clique;
  main.onsubmit = criar;
  desenhar();
}

function desenhar() {
  const cols = salvos.colecoes();
  if (!cols.some((c) => c.id === colAtual)) colAtual = cols[0].id;
  const col = cols.find((c) => c.id === colAtual);
  const sol = soltos.todos();
  main.innerHTML = `
    <section class="card" aria-label="Minhas coleções">
      <div class="linha"><h2 class="h2">Minhas coleções</h2><button type="button" class="chip" data-acao="nova">+ Nova</button></div>
      ${criando ? `<form id="f-col" class="card" style="background:var(--fundo);box-shadow:none;padding:12px">
        <div><label class="l" for="nomecol">Nome da coleção</label><input id="nomecol" name="nome" maxlength="40" required></div>
        <div class="grade2"><button type="button" class="btn o" data-acao="cancelar">Cancelar</button><button type="submit" class="btn">Criar</button></div></form>` : ''}
      <div class="fila" role="tablist">${cols.map((c) => `<button type="button" class="chip" role="tab" data-col="${e(c.id)}" aria-pressed="${c.id === colAtual}" aria-selected="${c.id === colAtual}">${e(c.nome)} · ${c.jogos.length}</button>`).join('')}</div>
      <div class="lista">${col.jogos.length ? col.jogos.map((j) => `
        <div class="jogo"><div style="display:flex;flex-direction:column;gap:4px">
          <div class="bolas esq">${j.dezenas.map((n) => bola(n, 'pp')).join('')}</div>
          <span class="sub" style="font-size:12px">${e(j.origem)} · ${dataBR(j.criado)}</span></div>
          <div class="fila" style="flex-wrap:nowrap">
            <button type="button" class="ic" data-usar="${j.dezenas.join(',')}" aria-label="Pôr na cartela"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg></button>
            <button type="button" class="ic" data-excluir="${e(j.id)}" aria-label="Excluir jogo"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg></button>
          </div></div>`).join('') : '<p class="sub">Nenhum jogo nesta coleção. Valide um jogo em Jogar ou salve resultados do Buscar e da Roleta.</p>'}</div>
      ${cols.length > 1 && !col.jogos.length ? `<button type="button" class="btn perigo" data-apagar-col="${e(col.id)}">Apagar a coleção ${e(col.nome)}</button>` : ''}
    </section>
    <section class="card" aria-label="Jogos não salvos">
      <div><h2 class="h2">Não salvos</h2><p class="sub">Gerados nesta sessão. Toque no marcador para guardar em ${e(col.nome)}.</p></div>
      <div class="lista">${sol.length ? sol.slice(0, 20).map((j) => `
        <div class="jogo"><div class="bolas esq">${j.dezenas.map((n) => bola(n, 'pp')).join('')}</div>
          <button type="button" class="ic" data-guardar="${j.dezenas.join(',')}" aria-label="Salvar na coleção"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z"/></svg></button></div>`).join('')
        : '<p class="sub">Nada por aqui ainda.</p>'}</div>
      <p class="sub">Coleções salvas: ${fmt(salvos.total())} jogos · Não salvos: ${fmt(sol.length)}</p>
    </section>
    <section class="card" aria-label="Usar os salvos">
      <div><h2 class="h2">Usar os salvos</h2><p class="sub">Compare seus jogos com o histórico, ou guarde um backup com o Caderno junto.</p></div>
      <button type="button" class="btn largo" data-acao="analisar">Quantos acertos teriam feito?</button>
      <div id="res-salvos"></div>
      <div class="grade2"><button type="button" class="btn o" data-acao="backup">Backup (JSON)</button>
        <button type="button" class="btn o" data-acao="restaurar">Restaurar backup</button></div>
    </section>`;
}

function criar(ev) {
  ev.preventDefault();
  try {
    const c = salvos.criarColecao(new FormData(ev.target).get('nome'));
    colAtual = c.id;
    criando = false;
    desenhar();
  } catch (err) { avisar(err.message); }
}

/** Para cada jogo salvo, o melhor resultado no histórico (só para comparar com o acaso). */
async function analisarSalvos() {
  const alvo = document.getElementById('res-salvos');
  const jogos = salvos.todosJogos();
  if (!jogos.length) { avisar('Nenhum jogo salvo ainda.'); return; }
  alvo.innerHTML = '<p class="carregando">Comparando com todos os concursos…</p>';
  try {
    const cont = { 6: 0, 5: 0, 4: 0 };
    let total = 0;
    for (const d of jogos.slice(0, 200)) {
      const res = await motor.post('/api/ja-sorteado', { dezenas: d });
      total = res.total_concursos;
      cont[6] += res.contagem.sena;
      cont[5] += res.contagem.quina;
      cont[4] += res.contagem.quadra;
    }
    const n = Math.min(jogos.length, 200);
    const esp = (p) => fmt(n * total * p, 2);
    alvo.innerHTML = `<p class="sub">${n} jogos × ${fmt(total)} concursos:</p>
      <div class="lv"><span>Senas</span><b>${cont[6]} <span class="sub">(acaso: ${esp(1 / 50063860)})</span></b></div>
      <div class="lv"><span>Quinas</span><b>${cont[5]} <span class="sub">(acaso: ${esp(324 / 50063860)})</span></b></div>
      <div class="lv"><span>Quadras</span><b>${cont[4]} <span class="sub">(acaso: ${esp(21465 / 50063860)})</span></b></div>
      <p class="sub">Se os números ficam perto do acaso, seus jogos não são melhores nem piores que quaisquer outros.</p>`;
  } catch (err) {
    alvo.innerHTML = `<div class="alerta erro">${e(err.message)}</div>`;
  }
}

async function clique(ev) {
  const t = ev.target;
  const col = t.closest('[data-col]');
  if (col) { colAtual = col.dataset.col; desenhar(); return; }
  const g = t.closest('[data-guardar]');
  if (g) {
    try { avisar(`Salvo em ${salvos.salvar(g.dataset.guardar.split(',').map(Number), colAtual, 'sessão').nome}.`); } catch (err) { avisar(err.message); }
    desenhar();
    return;
  }
  const u = t.closest('[data-usar]');
  if (u) { ctx.definirSel(u.dataset.usar.split(',').map(Number)); ctx.ir('jogar'); return; }
  const x = t.closest('[data-excluir]');
  if (x) {
    if (x.dataset.confirmar !== '1') { x.dataset.confirmar = '1'; x.style.background = '#FDEAEA'; avisar('Toque de novo para excluir.'); return; }
    salvos.remover(x.dataset.excluir);
    desenhar();
    return;
  }
  const ac = t.closest('[data-apagar-col]');
  if (ac) { salvos.removerColecao(ac.dataset.apagarCol); desenhar(); return; }
  const acao = t.closest('[data-acao]')?.dataset.acao;
  if (acao === 'nova') { criando = true; desenhar(); document.getElementById('nomecol')?.focus(); }
  else if (acao === 'cancelar') { criando = false; desenhar(); }
  else if (acao === 'analisar') await analisarSalvos();
  else if (acao === 'backup') baixar(`mega-sena-backup-${new Date().toISOString().slice(0, 10)}.json`, exportarTudo(), 'application/json');
  else if (acao === 'restaurar') {
    const texto = await escolherArquivo('.json,application/json');
    if (texto == null) return;
    try {
      const r = importarTudo(texto);
      avisar(`Backup restaurado: ${r.jogos} jogos salvos e ${r.feitos} do caderno.`);
      desenhar();
    } catch (err) { avisar(err.message, 6000); }
  }
}
