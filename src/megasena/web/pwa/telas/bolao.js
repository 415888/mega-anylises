// Bolão: monta os jogos, gera um link e confere quem o recebeu, sem cadastro.
// Quem abre o link não baixa o motor (33 MB): a conta é de bolao-calculo.js e o resultado
// vem do aparelho, da Caixa ou da reserva.
import { motor, ultimoResultado } from '../motor.js';
import { caderno, salvos, rascunhoBolao } from '../local.js';
import { CAIXA, RESERVA, buscar, guardados } from '../resultados.js';
import { paraLink, doLink, conferir, valorSugerido, apostas, repartir, MAX_JOGOS, MIN_COTAS, MAX_COTAS } from '../bolao-calculo.js';
import { e, pad, fmt, reais, dataBR, bola, bolas, avisar, lerDezenas, compartilhar, enderecoParaOutros } from '../util.js';

export const titulo = 'Bolão';

const PRECO = 6;            // aposta de 6 dezenas, desde o concurso 2887 (07/2025)
let ctx, main;
let r;                      // rascunho de quem monta
let aberto = null;          // bolão recebido por link
let resultado = null;
let minhas = 1;
let pedido = 0;

export async function render(el, app) {
  ctx = app; main = el;
  main.onclick = clique;
  main.oninput = digitou;
  main.onchange = mudou;
  main.onsubmit = (ev) => { ev.preventDefault(); adicionarDigitado(); };
  aberto = null; resultado = null;
  const consulta = location.hash.split('?').slice(1).join('?');
  if (consulta) await abrirLink(consulta); else await montar();
}

/** Chegou resultado novo. */
export async function atualizar() { if (aberto) await procurarResultado(); }

// ---------------------------------------------------------------- montar
async function montar() {
  r = rascunhoBolao.ler() || { concurso: null, virada: false, cotas: 10, valorCota: null, jogos: [] };
  desenharMontar();
  if (!r.concurso) {
    const u = await ultimoResultado().catch(() => null);
    if (u && !r.concurso && document.getElementById('b-conc')) {
      r.concurso = u.numero + 1;
      document.getElementById('b-conc').value = r.concurso;
      situacaoDoLink();
    }
  }
}

function desenharMontar() {
  const cols = salvos.colecoes().filter((c) => c.jogos.length);
  main.innerHTML = `
    <section class="card" aria-label="Montar bolão">
      <div><h2 class="h2">Montar bolão</h2><p class="sub">Junte os jogos, diga em quantas cotas o bolão foi dividido e mande o link ao grupo.
        Cada pessoa confere e vê a própria parte, sem cadastro.</p></div>
      <div class="grade2">
        <div><label class="l" for="b-conc">Concurso</label><input id="b-conc" type="number" inputmode="numeric" min="1" value="${e(r.concurso ?? '')}"></div>
        <div><label class="l" for="b-cotas">Total de cotas</label><input id="b-cotas" type="number" inputmode="numeric" min="${MIN_COTAS}" max="${MAX_COTAS}" value="${e(r.cotas ?? '')}"></div>
      </div>
      <label class="check"><input type="checkbox" id="b-virada" ${r.virada ? 'checked' : ''}> É a Mega da Virada</label>
    </section>
    <section class="card" aria-label="Jogos do bolão">
      <div class="linha"><h2 class="h2">Jogos</h2><span class="tag">${r.jogos.length} de ${MAX_JOGOS}</span></div>
      <div class="lista">${r.jogos.length ? r.jogos.map((j, i) => `
        <div class="jogo">${bolas(j, 'pp')}<button type="button" class="ic" data-tirar="${i}" aria-label="Tirar o jogo ${i + 1}">✕</button></div>`).join('')
    : '<p class="sub">Nenhum jogo ainda.</p>'}</div>
      <form><label class="l" for="b-dz">Digitar um jogo (6 a 20 dezenas)</label>
        <div class="linha"><input id="b-dz" inputmode="numeric" autocomplete="off" placeholder="05 12 28 33 41 57"><button type="submit" class="btn">Pôr</button></div></form>
      <div class="fila"><button type="button" class="chip" data-acao="cartela">Da cartela</button>
        ${cols.map((c) => `<button type="button" class="chip" data-col="${e(c.id)}">${e(c.nome)} · ${c.jogos.length}</button>`).join('')}</div>
    </section>
    <section class="card" aria-label="Link do bolão">
      <div class="lv"><span>Custo dos jogos</span><b id="b-custo"></b></div>
      <div><label class="l" for="b-valor">Valor de cada cota (R$)</label><input id="b-valor" inputmode="decimal" value="${r.valorCota == null ? '' : e(fmt(r.valorCota / 100, 2))}"></div>
      <p class="sub" id="b-situacao" role="status"></p>
      <button type="button" class="btn largo" data-acao="enviar">Mandar o link ao grupo</button>
      <button type="button" class="btn o largo" data-acao="ver">Ver como o grupo vai ver</button>
      <p class="sub">O link leva só o concurso, os jogos e as cotas, sem nomes. Ele <b>não é comprovante</b>: vale o recibo da Caixa.
        Nos bolões oficiais, a lotérica registra as cotas e cada pessoa recebe o próprio recibo.</p>
    </section>`;
  situacaoDoLink();
}

const faltaAcertar = (err) => 'Falta acertar: '.concat(err.message, '.');
const sugerido = () => (r.jogos.length && r.cotas >= MIN_COTAS ? valorSugerido(r.jogos, r.cotas, PRECO) : 0);
const linkDoRascunho = () => paraLink({ ...r, valorCota: r.valorCota ?? sugerido() });

function situacaoDoLink() {
  rascunhoBolao.gravar(r);
  const el = document.getElementById('b-situacao');
  if (!el) return;
  document.getElementById('b-custo').textContent = r.jogos.length
    ? `${reais(apostas(r.jogos) * PRECO)} · ${fmt(apostas(r.jogos))} ${apostas(r.jogos) === 1 ? 'aposta' : 'apostas'}` : '—';
  document.getElementById('b-valor').placeholder = sugerido() ? fmt(sugerido() / 100, 2) : '';
  try { linkDoRascunho(); el.textContent = 'Pronto para mandar.'; } catch (err) { el.textContent = faltaAcertar(err); }
}

function porJogo(dezenas) {
  if (dezenas.length < 6 || dezenas.length > 20) throw new Error('um jogo tem de 6 a 20 dezenas diferentes');
  if (r.jogos.length >= MAX_JOGOS) throw new Error(`o bolão aceita até ${MAX_JOGOS} jogos`);
  if (r.jogos.some((j) => j.join() === dezenas.join())) throw new Error('este jogo já está no bolão');
  r.jogos.push(dezenas);
}

function adicionarDigitado() {
  try { porJogo(lerDezenas(document.getElementById('b-dz').value)); } catch (err) { avisar(err.message); return; }
  desenharMontar();
  document.getElementById('b-dz').focus();
}

// ---------------------------------------------------------------- abrir o link
async function abrirLink(consulta) {
  try {
    aberto = doLink(consulta);
  } catch (err) {
    main.innerHTML = `<section class="card"><h2 class="h2">Não deu para abrir o bolão</h2>
      <div class="alerta erro">${e(err.message)}</div>
      <p class="sub">Peça o link de novo a quem montou o bolão. Às vezes a conversa corta endereços longos.</p>
      <a class="btn o largo" href="#/bolao">Montar um bolão</a></section>`;
    return;
  }
  minhas = 1;
  desenharAberto('Procurando o resultado…');
  await procurarResultado();
}

/** Resultado do concurso, sem ligar o motor: aparelho, versão publicada, servidor, Caixa e reserva. */
async function resultadoDo(n) {
  if (await motor.modo === 'servidor') {
    try { return await motor.get(`/api/resultado?numero=${n}`); } catch (err) { if (err.status === 404) return null; throw err; }
  }
  const guardado = guardados().find((x) => x.numero === n);
  if (guardado?.rateio.length) return guardado;
  const u = await ultimoResultado().catch(() => null);
  if (u?.numero === n && u.rateio?.length) return u;
  if (u && n > u.numero + 1) return null;
  for (const fonte of [CAIXA, RESERVA]) {
    try {
      const topo = await buscar(fonte);
      if (topo.numero < n) return null;
      return topo.numero === n ? topo : await buscar(fonte, n);
    } catch { /* tenta a próxima */ }
  }
  if (guardado) return guardado;
  if (u && u.numero < n) return null;
  throw new Error('sem resultado');
}

async function procurarResultado() {
  const meu = ++pedido;
  const alvo = aberto;
  let aviso = '';
  try { resultado = await resultadoDo(alvo.concurso); } catch { resultado = null; aviso = 'Não consegui buscar o resultado agora. Confira a internet e tente de novo.'; }
  if (meu === pedido && aberto === alvo && main.isConnected && document.getElementById('b-aberto')) desenharAberto(aviso);
}

function desenharAberto(aviso = '') {
  const c = conferir(aberto, resultado, minhas);
  const nome = (j) => (j.faixas.sena ? 'SENA!' : j.faixas.quina ? 'quina' : j.faixas.quadra ? 'quadra' : 'sem prêmio');
  main.innerHTML = `
    <section class="card escuro" id="b-aberto" aria-label="Bolão">
      <div class="linha"><div><p class="sub" style="color:var(--lima)">${aberto.virada ? 'BOLÃO DA MEGA DA VIRADA' : 'BOLÃO'}</p><h2 class="h2">Concurso ${fmt(aberto.concurso)}</h2></div>
        <div style="text-align:right"><p class="sub" style="color:#CFE3DA">${aberto.jogos.length} ${aberto.jogos.length === 1 ? 'jogo' : 'jogos'}</p><b>${aberto.cotas} cotas</b></div></div>
      ${resultado ? `<div class="bolas">${resultado.dezenas.map((d) => bola(d, 'p')).join('')}</div><p class="sub" style="color:#CFE3DA">Sorteado em ${dataBR(resultado.data)}</p>`
    : `<p role="status" class="sub" style="color:#CFE3DA">${e(aviso || 'Ainda não saiu o resultado deste concurso. Abra o link de novo depois do sorteio.')}</p>`}
      ${resultado ? '' : '<button type="button" class="chip" data-acao="procurar" style="align-self:flex-start">Procurar de novo</button>'}
    </section>
    <section class="card" aria-label="Sua parte">
      <div class="linha"><div><h2 class="h2">Sua parte</h2><p class="sub">Quantas cotas são suas?</p></div>
        <input id="b-minhas" type="number" inputmode="numeric" min="1" max="${aberto.cotas}" value="${minhas}" aria-label="Suas cotas" style="width:92px"></div>
      <div id="b-parte">${textoDaParte(c)}</div>
      <button type="button" class="btn largo" data-acao="guardar">Guardar no meu Caderno</button>
      <p class="sub">Este link <b>não é comprovante</b> e qualquer pessoa pode criar um. Para receber prêmio vale o recibo da Caixa: peça uma foto a quem fez a aposta.</p>
    </section>
    <section class="card" aria-label="Jogos do bolão"><h2 class="h2">Jogos</h2>
      <div class="lista">${c.jogos.map((j) => `
        <div class="jogo" style="flex-direction:column;align-items:stretch">
          <div class="bolas esq" style="flex-wrap:wrap">${j.dezenas.map((d) => (!c.sorteado || j.acertos.includes(d) ? bola(d, 'pp') : `<span class="bola pp vazia">${pad(d)}</span>`)).join('')}</div>
          ${c.sorteado ? `<div class="linha"><span class="sub">${j.acertos.length} ${j.acertos.length === 1 ? 'acerto' : 'acertos'} · ${nome(j)}</span>
            <b style="font-size:13px">${j.premio == null ? 'prêmio não divulgado' : j.premio ? reais(j.premio) : ''}</b></div>` : ''}</div>`).join('')}</div>
      <button type="button" class="btn o largo" data-acao="repassar">Mandar este link</button>
      <a class="btn o largo" href="#/bolao">Montar outro bolão</a></section>`;
}

function textoDaParte(c) {
  const paguei = aberto.valorCota ? `<div class="lv"><span>${minhas} ${minhas === 1 ? 'cota' : 'cotas'} de ${aberto.cotas}</span><b>${reais((aberto.valorCota * minhas) / 100)}</b></div>` : '';
  if (!c.sorteado) return paguei;
  if (c.pendente) return `${paguei}<div class="alerta parcial"><b>O bolão tem jogo premiado!</b> A Caixa ainda não divulgou o valor. Volte mais tarde.</div>`;
  if (!c.premio) return `${paguei}<p class="sub">Desta vez nenhum jogo do bolão foi premiado.</p>`;
  return `${paguei}<div class="lv"><span>Prêmio do bolão</span><b>${reais(c.premio)}</b></div>
    <div class="alerta ok"><b>Sua parte: ${reais(c.parte)}</b> Prêmio líquido, já com o imposto descontado.</div>`;
}

/** Um jogo do Caderno por jogo do bolão, com a cota e só o que a pessoa pagou. */
function guardar() {
  const [ano, mes] = periodo();
  const cota = `${minhas}/${aberto.cotas}`;
  const jaTem = caderno.todos().filter((j) => j.cota && j.concurso === aberto.concurso);
  if (aberto.jogos.some((d) => jaTem.some((j) => j.dezenas.join() === d.join()))) {
    avisar('Este bolão já está no seu Caderno. Para mudar as cotas, exclua os jogos de lá antes.', 5000);
    return;
  }
  const pago = repartir(aberto.valorCota * minhas, aberto.jogos);
  aberto.jogos.forEach((dezenas, i) => caderno.adicionar({
    ano, mes, tipo: aberto.virada ? 'virada' : 'comum', concurso: aberto.concurso, dezenas,
    valor_pago: aberto.valorCota ? pago[i] : null, premio: null, cota,
  }));
  avisar(`Guardado no Caderno: ${aberto.jogos.length} ${aberto.jogos.length === 1 ? 'jogo' : 'jogos'}, com ${minhas} de ${aberto.cotas} cotas.`, 4500);
}

function periodo() {
  const d = resultado ? new Date(`${resultado.data}T12:00:00`) : new Date();
  // A Virada pertence a dezembro, mesmo sorteada em 1º de janeiro.
  if (aberto.virada) return [d.getMonth() === 0 ? d.getFullYear() - 1 : d.getFullYear(), 12];
  return [d.getFullYear(), d.getMonth() + 1];
}

// ---------------------------------------------------------------- eventos
const convite = (b) => `Bolão da Mega-Sena, concurso ${b.concurso}: ${b.jogos.length} ${b.jogos.length === 1 ? 'jogo' : 'jogos'} em ${b.cotas} cotas. Abra para conferir a sua parte.`;

async function clique(ev) {
  const tirar = ev.target.closest('[data-tirar]');
  if (tirar) { r.jogos.splice(Number(tirar.dataset.tirar), 1); desenharMontar(); return; }
  const col = ev.target.closest('[data-col]');
  if (col) {
    const jogos = salvos.colecoes().find((c) => c.id === col.dataset.col)?.jogos || [];
    let n = 0;
    for (const j of jogos) { try { porJogo(j.dezenas); n++; } catch { /* repetido ou cheio */ } }
    desenharMontar();
    avisar(n ? `${n} ${n === 1 ? 'jogo entrou' : 'jogos entraram'} no bolão.` : 'Esses jogos já estão no bolão, ou ele está cheio.');
    return;
  }
  const acao = ev.target.closest('[data-acao]')?.dataset.acao;
  if (acao === 'cartela') {
    try { porJogo([...ctx.sel]); desenharMontar(); } catch (err) { avisar(ctx.sel.length < 6 ? 'Marque de 6 a 20 dezenas na cartela, em Jogar.' : err.message); }
  } else if (acao === 'enviar' || acao === 'ver') {
    let link;
    try { link = linkDoRascunho(); } catch (err) { avisar(faltaAcertar(err)); return; }
    if (acao === 'ver') location.hash = link; else await compartilhar(convite(r), enderecoParaOutros() + link);
  } else if (acao === 'repassar') await compartilhar(convite(aberto), enderecoParaOutros() + location.hash);
  else if (acao === 'procurar') { desenharAberto('Procurando o resultado…'); await procurarResultado(); }
  else if (acao === 'guardar') {
    if (!cotasValidas()) return;
    guardar();
  }
}

function cotasValidas() {
  const n = Number(document.getElementById('b-minhas').value);
  if (Number.isInteger(n) && n >= 1 && n <= aberto.cotas) return true;
  avisar(`Suas cotas vão de 1 a ${aberto.cotas}.`);
  return false;
}

function digitou(ev) {
  const t = ev.target;
  if (t.id === 'b-minhas') {
    const n = Number(t.value);
    if (!Number.isInteger(n) || n < 1 || n > aberto.cotas) { document.getElementById('b-parte').innerHTML = `<p class="sub">De 1 a ${aberto.cotas} cotas.</p>`; return; }
    minhas = n;
    document.getElementById('b-parte').innerHTML = textoDaParte(conferir(aberto, resultado, minhas));
  } else if (t.id === 'b-conc') { r.concurso = Number(t.value) || null; situacaoDoLink(); }
  else if (t.id === 'b-cotas') { r.cotas = Number(t.value) || null; situacaoDoLink(); }
  else if (t.id === 'b-valor') {
    const txt = t.value.replace('R$', '').trim();
    const v = Number(txt.includes(',') ? txt.replace(/\./g, '').replace(',', '.') : txt);
    r.valorCota = txt && v >= 0 ? Math.round(v * 100) : null;
    situacaoDoLink();
  }
}

function mudou(ev) {
  if (ev.target.id === 'b-virada') { r.virada = ev.target.checked; situacaoDoLink(); }
}
