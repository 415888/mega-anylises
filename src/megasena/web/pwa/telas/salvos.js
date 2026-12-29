// Salvos: coleções de jogos guardadas no aparelho, e os jogos gerados nesta sessão.
import { motor } from '../motor.js';
import { envio } from '../envio.js';
import { MIN_JOGOS, SUGESTAO, candidatos, escolhidos } from '../gosto.js';
import { tudo, salvos, soltos, exportarTudo, importarTudo } from '../local.js';
import { lerPerfil, podeSalvar } from '../perfil.js';
import { e, bola, avisar, baixar, escolherArquivo, dataBR, fmt } from '../util.js';

export const titulo = 'Salvos';

let ctx, main;
let colAtual = null;
let criando = false;
let sugestao = null;   // { dezenas, comTotais }
let marcados = null;   // Set de ids enquanto a pessoa escolhe vários jogos; null = lista normal

export async function render(el, app) {
  ctx = app; main = el;
  marcados = null; sugestao = null;
  main.onclick = clique;
  main.onchange = marcar;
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
      ${col.jogos.length && !marcados ? '<button type="button" class="btn o largo" data-acao="marcar">Excluir vários</button>' : ''}
      ${marcados ? '<label class="check"><input type="checkbox" id="marcar-todos">Marcar todos desta coleção</label>' : ''}
      <div class="lista">${col.jogos.length ? col.jogos.map((j) => marcados ? `
        <label class="jogo marcavel"><input type="checkbox" data-marcar="${e(j.id)}">
          <span class="bolas esq">${j.dezenas.map((n) => bola(n, 'pp')).join('')}</span></label>` : `
        <div class="jogo"><div style="display:flex;flex-direction:column;gap:4px">
          <div class="bolas esq">${j.dezenas.map((n) => bola(n, 'pp')).join('')}</div>
          <span class="sub" style="font-size:12px">${e(j.origem)} · ${dataBR(j.criado)}</span></div>
          <div class="fila" style="flex-wrap:nowrap">
            <button type="button" class="ic" data-usar="${j.dezenas.join(',')}" aria-label="Pôr na cartela"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg></button>
            <button type="button" class="ic" data-excluir="${e(j.id)}" aria-label="Excluir jogo"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg></button>
          </div></div>`).join('') : '<p class="sub">Nenhum jogo nesta coleção. Valide um jogo em Jogar ou salve resultados do Buscar e da Roleta.</p>'}</div>
      ${marcados ? `<div class="barra-marcados"><button type="button" class="btn o" data-acao="desistir">Cancelar</button>
        <button type="button" class="btn perigo" data-acao="excluir-marcados"></button></div>` : ''}
      ${cols.length > 1 && !col.jogos.length ? `<button type="button" class="btn perigo" data-apagar-col="${e(col.id)}">Apagar a coleção ${e(col.nome)}</button>` : ''}
    </section>
    <section class="card" aria-label="Sugestão">
      <div><h2 class="h2">Sugestão no seu gosto</h2><p class="sub">O app aprende com as dezenas que você salva e anota, e evita as que mais gente escolhe.
        A chance de ganhar é a mesma de qualquer jogo; só tende a dividir o prêmio com menos gente.</p></div>
      ${sugestao ? `<div class="bolas">${sugestao.dezenas.map((n) => bola(n, 'p')).join('')}</div>
        <p class="sub">${sugestao.comTotais ? 'Feita com o seu gosto e com os totais sem nome dos usuários.' : 'Feita só com o seu gosto: os totais entram quando 20 pessoas ou mais enviarem jogos.'}</p>
        <div class="grade2"><button type="button" class="btn o" data-acao="sugerir">Outra</button><button type="button" class="btn" data-acao="salvar-sugestao">Salvar</button></div>`
    : '<button type="button" class="btn largo" data-acao="sugerir">Sugerir um jogo</button>'}</section>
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
  if (marcados) mostrarMarcados();
}

/** Atualiza só as caixas e o botão: redesenhar tudo repetiria a animação e perderia a rolagem. */
function mostrarMarcados() {
  const caixas = [...main.querySelectorAll('[data-marcar]')];
  caixas.forEach((c) => { c.checked = marcados.has(c.dataset.marcar); });
  const n = marcados.size;
  const todos = document.getElementById('marcar-todos');
  todos.checked = n > 0 && n === caixas.length;
  todos.indeterminate = n > 0 && n < caixas.length;
  const b = main.querySelector('[data-acao="excluir-marcados"]');
  b.disabled = !n;
  b.dataset.confirmar = '';   // mudou a escolha: pede a confirmação de novo
  b.textContent = n ? `Excluir ${n} ${n === 1 ? 'jogo' : 'jogos'}` : 'Marque os jogos';
}

function marcar(ev) {
  if (!marcados) return;
  const c = ev.target;
  if (c.id === 'marcar-todos') {
    marcados = new Set(c.checked ? [...main.querySelectorAll('[data-marcar]')].map((x) => x.dataset.marcar) : []);
  } else if (c.dataset.marcar) {
    marcados[c.checked ? 'add' : 'delete'](c.dataset.marcar);
  } else return;
  mostrarMarcados();
}

function excluirMarcados(b) {
  const n = marcados.size;
  if (!n) return;
  if (b.dataset.confirmar !== '1') { b.dataset.confirmar = '1'; b.textContent = `Toque de novo: excluir ${n}`; return; }
  salvos.removerVarios(marcados);
  marcados = null;
  desenhar();
  avisar(`${n} ${n === 1 ? 'jogo excluído' : 'jogos excluídos'}.`);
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

/** O primeiro candidato que passa nas regras do app e fica no perfil comum. */
async function sugerir(b) {
  const meus = escolhidos(tudo());
  if (meus.length < MIN_JOGOS) { avisar(`Salve ou anote pelo menos ${MIN_JOGOS} jogos seus para o app aprender o seu gosto.`, 5000); return; }
  b.disabled = true; b.textContent = 'Escolhendo…';
  try {
    const faixas = await envio.popularidade();
    let achou = null;
    const lista = candidatos(meus, faixas).slice(0, 100);
    const perfis = lista.length ? (await lerPerfil(lista)).jogos : [];
    for (const d of lista.filter((_, i) => perfis[i].dentro)) {
      if (!salvos.contem(d) && (await motor.post('/api/validate', { dezenas: d })).ok) { achou = d; break; }
    }
    if (achou) sugestao = { dezenas: achou, comTotais: !!faixas }; else avisar('Não achei um jogo que passe nas regras. Tente de novo.');
  } catch (err) { avisar(err.message); }
  if (main.contains(b)) desenhar();   // a pessoa pode ter ido para outra tela
}

async function clique(ev) {
  const t = ev.target;
  const col = t.closest('[data-col]');
  if (col) { colAtual = col.dataset.col; marcados = null; desenhar(); return; }
  const g = t.closest('[data-guardar]');
  if (g) {
    const dezenas = g.dataset.guardar.split(',').map(Number);
    if (!(await podeSalvar(dezenas))) return;
    try { avisar(`Salvo em ${salvos.salvar(dezenas, colAtual, 'sessão').nome}.`); } catch (err) { avisar(err.message); }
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
  else if (acao === 'marcar') { marcados = new Set(); desenhar(); }
  else if (acao === 'desistir') { marcados = null; desenhar(); }
  else if (acao === 'excluir-marcados') excluirMarcados(t.closest('[data-acao]'));
  else if (acao === 'sugerir') await sugerir(t.closest('[data-acao]'));
  else if (acao === 'salvar-sugestao') {
    try { avisar(`Salvo em ${salvos.salvar(sugestao.dezenas, colAtual, SUGESTAO).nome}.`); sugestao = null; } catch (err) { avisar(err.message); }
    desenhar();
  }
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
