// Painel do administrador: os jogos de todos juntos e os de cada aparelho.
// O administrador aceita ou recusa cada aparelho; antes disso os jogos dele não aparecem.
// Quem barra os outros é o servidor (web/contas/nucleo.js); aqui só se desenha.
import { painel } from '../envio.js';
import { abrirCompeticao, atualizarCompeticao, nomeDe } from './admin-competicao.js';
import { abrirScore } from './admin-score.js';
import { abrirResetar } from './admin-resetar.js';
import { qrSvg } from '../qr.js';
import { e, pad, fmt, reais, dataBR, bolas, avisar, carregando, MESES } from '../util.js';

export const titulo = 'Administrador';
let main, aberto = null;
let destino;   // onde guardar as combinações por score; sem ele, nos Salvos do aparelho

/** O site do PC mostra este mesmo painel e manda o `destino` dele (static/admin.js). */
export async function render(el, opcoes = {}) {
  main = el; aberto = null; destino = opcoes.destino;
  main.onclick = clique;
  main.onchange = null;
  main.onsubmit = enviar;
  await lista();
}

/** Chegou resultado novo: o ranking aberto se refaz sozinho. */
export async function atualizar() { if (aberto === 'competicao') await atualizarCompeticao(); }

const dia = (ms) => dataBR(new Date(ms - new Date(ms).getTimezoneOffset() * 60_000).toISOString());
/** Painel fechado (401): pede as senhas. */
function falhou(err) { if (err.status === 401) pedirCodigo(false); else main.innerHTML = recado(err.message); }

const FORM = 'style="display:flex;flex-direction:column;gap:12px"';
const SENHA = `<input type="text" name="username" value="administrador" autocomplete="username" hidden>
  <div><label class="l" for="codigo">CODIGO_ADMIN</label><input id="codigo" name="codigo" type="password" autocomplete="current-password" required></div>`;
function pedirCodigo(ligar) {
  aberto = null;
  main.innerHTML = ligar ? `<section class="card"><div><h2 class="h2">Ligar o autenticador</h2>
      <p class="sub">O painel pede também um código que muda a cada 30 segundos num aplicativo como o Google Authenticator ou o Microsoft Authenticator.
        Ligar de novo desliga o anterior.</p></div>
      <form data-form="ligar" ${FORM}>${SENHA}<button type="submit" class="btn largo">Continuar</button></form>
      <button type="button" class="btn o" data-acao="ligado">Voltar</button></section>`
    : `<section class="card"><div><h2 class="h2">Painel do administrador</h2><p class="sub">Só para quem cuida do app. O painel fecha sozinho em 30 minutos.</p></div>
      <form data-form="abrir" ${FORM}>${SENHA}<div><label class="l" for="seis">Código de 6 dígitos do autenticador</label>
        <input id="seis" name="seis" inputmode="numeric" autocomplete="one-time-code" maxlength="7" required></div><button type="submit" class="btn largo">Abrir o painel</button></form>
      <button type="button" class="btn o" data-acao="ligar">Ligar ou trocar o autenticador</button></section>`;
}
async function enviar(ev) {
  ev.preventDefault();
  const f = Object.fromEntries(new FormData(ev.target));
  const b = ev.target.querySelector('[type="submit"]');
  b.disabled = true;
  try {
    if (ev.target.dataset.form === 'apelido') { await painel.apelido(aberto, f.nome); avisar('Apelido salvo.'); await aparelho(aberto); return; }
    if (ev.target.dataset.form === 'abrir') { await painel.abrir(f.codigo, f.seis); await lista(); return; }
    const r = await painel.autenticador(f.codigo);
    main.innerHTML = `<section class="card"><div><h2 class="h2">Adicione ao autenticador</h2>
        <p class="sub">No aplicativo autenticador do celular, toque em + e em “Ler código QR” e aponte a câmera para cá. O código e a chave não aparecem de novo.</p></div>
        ${qrSvg(r.link, 'QR code para o aplicativo autenticador')}
        <a class="btn o" href="${e(r.link)}">Estou no celular: abrir no autenticador</a>
        <p class="sub">Se a câmera não ler, escolha “Inserir chave de configuração” no aplicativo e digite:</p>
        <div class="alerta ok"><b style="overflow-wrap:anywhere">${e(r.segredo.match(/.{4}/g).join(' '))}</b></div>
        <button type="button" class="btn o" data-acao="ligado">Já adicionei</button></section>`;
  } catch (err) {
    avisar(err.message, 5000);
    if (err.status === 424) pedirCodigo(true);
    if (err.status === 401) pedirCodigo(false);
  } finally { b.disabled = false; }
}
const recado = (t) => `<section class="card"><h2 class="h2">Administrador</h2><p class="sub">${e(t)}</p></section>`;

async function lista() {
  main.innerHTML = `<section class="card">${carregando('Lendo o banco…')}</section>`;
  try {
    const [{ usuarios: todos }, x] = await Promise.all([painel.usuarios(), painel.cruzado()]);
    if (aberto) return;
    const [usuarios, pendentes, recusados] = ['aceito', 'pendente', 'recusado'].map((q) => todos.filter((u) => u.estado === q));
    const nomes = new Map(usuarios.map((u) => [u.numero, nomeDe(u)]));
    const maior = Math.max(1, ...x.dezenas);
    const ordem = x.dezenas.map((n, i) => [i + 1, n]).filter(([, n]) => n).sort((a, b) => b[1] - a[1] || a[0] - b[0]);
    main.innerHTML = `
      ${pendentes.length ? `<section class="card"><div><h2 class="h2">Aparelhos esperando você (${fmt(pendentes.length)})</h2>
        <p class="sub">Os jogos só entram no painel depois que você aceita. O nome é o que a pessoa digitou. Na dúvida, peça o código que ela vê em Mais → Privacidade.</p></div>
        <div class="lista">${pendentes.map((u) => `<div class="jogo" style="flex-direction:column;align-items:stretch"><div><b>${e(u.nome || 'Sem nome')}</b>
          <p class="sub" style="font-size:12px">Código <b>${e(u.codigo)}</b> · aparelho ${e(u.numero)}<br> ${fmt(u.salvos)} salvos · ${fmt(u.caderno)} no caderno<br>chegou em ${dia(u.criado)}</p></div>
          <div class="fila"><button type="button" class="btn" data-aceitar="${e(u.numero)}" aria-label="Aceitar ${e(u.nome || 'o aparelho')} ${e(u.codigo)}">Aceitar</button>
            <button type="button" class="btn o" data-recusar="${e(u.numero)}" aria-label="Recusar ${e(u.nome || 'o aparelho')} ${e(u.codigo)}">Recusar</button></div></div>`).join('')}</div></section>` : ''}
      <section class="card"><div><h2 class="h2">Todos os usuários juntos</h2><p class="sub">Só você vê esta página.</p></div>
        <button type="button" class="btn" data-acao="competicao">Competição: quem acertou mais</button>
        <button type="button" class="btn o" data-acao="score">Escolher combinações por score</button>
        <button type="button" class="btn o" data-acao="resetar">Resetar para um novo ano</button>
        <button type="button" class="btn o" data-acao="fechar">Fechar o painel</button>
        <div class="grade3"><div class="estat"><p>${fmt(usuarios.length)}</p><small>aparelhos</small></div>
          <div class="estat"><p>${fmt(x.jogos)}</p><small>jogos</small></div>
          <div class="estat"><p>${fmt(x.repetidos.length)}</p><small>jogos repetidos</small></div></div>
        ${x.jogos ? `<div><p class="l">Mais escolhidas</p>${bolas(ordem.slice(0, 6).map(([n]) => n), 'p')}</div>
        <div class="mapa60" role="img" aria-label="Vezes que cada dezena foi escolhida">${x.dezenas.map((n, i) => `<span style="background:rgba(15,79,62,${(0.06 + 0.84 * n / maior).toFixed(2)});color:${n / maior > 0.5 ? '#fff' : 'var(--texto)'}">${pad(i + 1)}<small>${fmt(n)}</small></span>`).join('')}</div>
        <p class="sub">Vezes que cada dezena aparece nos jogos. Se todos escolhessem ao acaso, a média seria ${fmt(x.media, 1)}. Isto mostra o gosto das pessoas, não o próximo sorteio.</p>`
    : '<p class="sub">Nenhum jogo de aparelho aceito ainda.</p>'}</section>
      ${x.repetidos.length ? `<section class="card"><div><h2 class="h2">Jogos iguais entre aparelhos</h2><p class="sub">Se um deles sair, o prêmio é dividido entre elas.</p></div>
        <div class="lista">${x.repetidos.map((r) => `<div class="jogo" style="flex-direction:column;align-items:stretch">${bolas(r.dezenas, 'pp')}
          <span class="sub">${r.aparelhos.map((n) => e(nomes.get(n) ?? `Aparelho ${n}`)).join(', ')}</span></div>`).join('')}</div></section>` : ''}
      <section class="card"><h2 class="h2">Aparelhos</h2>
        <div class="lista">${usuarios.map((u) => `<div class="jogo"><div><b>${e(nomeDe(u))}</b>
          <p class="sub" style="font-size:12px">${u.apelido || u.nome ? `Aparelho ${e(u.numero)} · ` : ''}${u.apelido && u.nome ? `disse ser ${e(u.nome)} · ` : ''}${fmt(u.salvos)} salvos · ${fmt(u.caderno)} no caderno<br>último envio ${dia(u.visto)}</p></div>
          <button type="button" class="chip" data-abrir="${e(u.numero)}" aria-label="Ver os jogos de ${e(nomeDe(u))}">Ver jogos</button></div>`).join('') || '<p class="sub">Nenhum aceito ainda.</p>'}</div></section>
      ${recusados.length ? `<section class="card"><div><h2 class="h2">Recusados</h2><p class="sub">Os jogos foram apagados e os novos não são guardados.</p></div>
        <div class="lista">${recusados.map((u) => `<div class="jogo"><div><b>${e(u.apelido || u.codigo)}</b><p class="sub" style="font-size:12px">Aparelho ${e(u.numero)}</p></div>
          <button type="button" class="chip" data-aceitar="${e(u.numero)}" aria-label="Aceitar o aparelho ${e(u.codigo)}">Aceitar</button></div>`).join('')}</div></section>` : ''}`;
  } catch (err) { falhou(err); }
}

async function aparelho(id) {
  aberto = id;
  main.innerHTML = `<section class="card">${carregando('Lendo os jogos…')}</section>`;
  try {
    const { numero, apelido, nome, dados } = await painel.dadosDe(id);
    if (aberto !== id) return;
    const vale = (v, rot) => (v == null ? '' : ` · ${rot} ${reais(v)}`);
    main.innerHTML = `<section class="card"><div class="linha"><h2 class="h2">${e(nomeDe({ numero, apelido, nome }))}</h2><button type="button" class="chip" data-acao="voltar">Voltar</button></div>
      <form data-form="apelido"><label class="l" for="nome">Apelido, só para você${nome ? `. A pessoa disse ser ${e(nome)}` : ''}</label>
        <div class="linha"><input id="nome" name="nome" maxlength="30" autocomplete="off" value="${e(apelido ?? '')}" placeholder="${e(nome || `Aparelho ${numero}`)}"><button type="submit" class="btn">Salvar</button></div></form></section>
      ${dados.salvos.colecoes.map((c) => `<section class="card"><h2 class="h2">Salvos: ${e(c.nome)}</h2><div class="lista">${c.jogos.map((j) => `
        <div class="jogo">${bolas(j.dezenas, 'pp')}<span class="sub" style="font-size:12px">${e(dataBR(j.criado))}</span></div>`).join('') || '<p class="sub">Vazia.</p>'}</div></section>`).join('')}
      <section class="card"><h2 class="h2">Caderno</h2><div class="lista">${dados.caderno.map((j) => `
        <div class="jogo" style="flex-direction:column;align-items:stretch"><b style="font-size:13px">${j.concurso ? `Concurso ${fmt(j.concurso)}` : 'Sem concurso'} · ${MESES[j.mes - 1]} de ${e(j.ano)}</b>
          ${bolas(j.dezenas, 'pp')}<span class="sub" style="font-size:12px">${j.tipo === 'virada' ? 'Virada' : 'Comum'}${j.cota ? ` · bolão ${e(j.cota)}` : ''}${vale(j.valor_pago, 'pagou')}${vale(j.premio, 'prêmio')}</span></div>`).join('') || '<p class="sub">Vazio.</p>'}</div></section>
      <button type="button" class="btn o" data-recusar="${e(numero)}" data-confirmar>Recusar este aparelho</button>`;
    window.scrollTo(0, 0);
  } catch (err) { falhou(err); }
}

/** Aceita ou recusa. Dentro do aparelho já aceito, recusar pede um segundo toque. */
async function decidir(b) {
  if ('confirmar' in b.dataset) {
    delete b.dataset.confirmar;
    b.textContent = 'Toque de novo para recusar e apagar os jogos do banco';
    return;
  }
  const aceito = 'aceitar' in b.dataset;
  b.disabled = true;
  try {
    await painel.aceitar(Number(aceito ? b.dataset.aceitar : b.dataset.recusar), aceito);
    avisar(aceito ? 'Aparelho aceito.' : 'Aparelho recusado. Os jogos dele saíram do banco.');
    aberto = null;
    await lista();
  } catch (err) {
    avisar(err.message, 5000);
    if (err.status === 401) pedirCodigo(false); else b.disabled = false;
  }
}

async function clique(ev) {
  const a = ev.target.closest('[data-abrir]');
  if (a) { await aparelho(a.dataset.abrir); return; }
  const d = ev.target.closest('[data-aceitar],[data-recusar]');
  if (d) { await decidir(d); return; }
  const acao = ev.target.closest('[data-acao]')?.dataset.acao;
  if (acao === 'voltar') { aberto = null; await lista(); return; }
  if (acao === 'competicao') { aberto = 'competicao'; abrirCompeticao(main, () => render(main, { destino })); return; }
  if (acao === 'score') { aberto = 'score'; abrirScore(main, () => render(main, { destino }), destino); return; }
  if (acao === 'resetar') { aberto = 'resetar'; abrirResetar(main, () => render(main, { destino })); return; }
  if (acao === 'ligar') { pedirCodigo(true); return; }
  if (acao === 'ligado') { pedirCodigo(false); return; }
  if (acao === 'fechar') { await painel.fechar().catch((err) => avisar(err.message)); pedirCodigo(false); return; }
}
