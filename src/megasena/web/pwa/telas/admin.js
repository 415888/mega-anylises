// Painel do administrador: os jogos de todos juntos e os de cada pessoa. Só leitura.
// Quem barra os outros é o servidor (web/contas/nucleo.js); aqui só se desenha.
import { conta } from '../conta.js';
import { abrirScore } from './admin-score.js';
import { e, pad, fmt, reais, dataBR, bolas, avisar, carregando, MESES } from '../util.js';

export const titulo = 'Administrador';
let main, aberto = null;

export async function render(el) {
  main = el; aberto = null;
  main.onclick = clique;
  main.onchange = null;
  main.onsubmit = enviar;
  await lista();
}

const dia = (ms) => dataBR(new Date(ms - new Date(ms).getTimezoneOffset() * 60_000).toISOString());
/** Painel fechado (428) ou autenticador ainda não ligado (424): pede o que falta. */
function falhou(err) {
  if (err.status === 428 || err.status === 424) pedirCodigo(err.status === 424); else main.innerHTML = recado(err.message);
}
function pedirCodigo(ligar) {
  aberto = null;
  main.innerHTML = ligar ? `<section class="card"><div><h2 class="h2">Ligar o autenticador</h2>
      <p class="sub">O painel pede um segundo código, que muda a cada 30 segundos num aplicativo como o Google Authenticator ou o Microsoft Authenticator.
        Para ligar ou trocar o autenticador, digite o CODIGO_ADMIN.</p></div>
      <form data-form="ligar" style="display:flex;flex-direction:column;gap:12px"><div><label class="l" for="codigo">CODIGO_ADMIN</label>
        <input id="codigo" name="codigo" type="password" autocomplete="off" required></div><button type="submit" class="btn largo">Continuar</button></form></section>`
    : `<section class="card"><div><h2 class="h2">Painel fechado</h2><p class="sub">Digite o código de 6 dígitos do autenticador. O painel fecha sozinho em 30 minutos.</p></div>
      <form data-form="abrir" style="display:flex;flex-direction:column;gap:12px"><div><label class="l" for="codigo">Código do autenticador</label>
        <input id="codigo" name="codigo" inputmode="numeric" autocomplete="one-time-code" maxlength="7" required></div><button type="submit" class="btn largo">Abrir o painel</button></form>
      <button type="button" class="btn o" data-acao="ligar">Ligar ou trocar o autenticador</button></section>`;
}
async function enviar(ev) {
  ev.preventDefault();
  const codigo = new FormData(ev.target).get('codigo');
  const b = ev.target.querySelector('[type="submit"]');
  b.disabled = true;
  try {
    if (ev.target.dataset.form === 'abrir') { await conta.abrirPainel(codigo); await lista(); return; }
    const r = await conta.autenticador(codigo);
    main.innerHTML = `<section class="card"><div><h2 class="h2">Adicione ao autenticador</h2>
        <p class="sub">No celular, toque no botão. Em outro aparelho, escolha “inserir chave” no aplicativo e digite a chave. Ela não aparece de novo.</p></div>
        <a class="btn largo" href="${e(r.link)}">Abrir no autenticador</a>
        <div class="alerta ok"><b style="overflow-wrap:anywhere">${e(r.segredo.match(/.{4}/g).join(' '))}</b></div>
        <button type="button" class="btn o" data-acao="ligado">Já adicionei</button></section>`;
  } catch (err) {
    if (err.status === 424) { avisar(err.message, 5000); pedirCodigo(true); } else avisar(err.message, 5000);
  } finally { b.disabled = false; }
}
const recado = (t) => `<section class="card"><h2 class="h2">Administrador</h2><p class="sub">${e(t)}</p><a class="btn o" href="#/conta">Ir para Conta</a></section>`;

async function lista() {
  main.innerHTML = `<section class="card">${carregando('Lendo as contas…')}</section>`;
  try {
    const [{ usuarios }, x] = await Promise.all([conta.usuarios(), conta.cruzado()]);
    if (aberto) return;
    const maior = Math.max(1, ...x.dezenas);
    const ordem = x.dezenas.map((n, i) => [i + 1, n]).filter(([, n]) => n).sort((a, b) => b[1] - a[1] || a[0] - b[0]);
    main.innerHTML = `
      <section class="card"><div><h2 class="h2">Todos os usuários juntos</h2><p class="sub">Só você vê esta página.</p></div>
        <button type="button" class="btn" data-acao="score">Escolher combinações por score</button>
        <button type="button" class="btn o" data-acao="fechar">Fechar o painel</button>
        <div class="grade3"><div class="estat"><p>${fmt(usuarios.length)}</p><small>contas</small></div>
          <div class="estat"><p>${fmt(x.jogos)}</p><small>jogos</small></div>
          <div class="estat"><p>${fmt(x.repetidos.length)}</p><small>jogos repetidos</small></div></div>
        ${x.jogos ? `<div><p class="l">Mais escolhidas</p>${bolas(ordem.slice(0, 6).map(([n]) => n), 'p')}</div>
        <div class="mapa60" role="img" aria-label="Vezes que cada dezena foi escolhida">${x.dezenas.map((n, i) => `<span style="background:rgba(15,79,62,${(0.06 + 0.84 * n / maior).toFixed(2)});color:${n / maior > 0.5 ? '#fff' : 'var(--texto)'}">${pad(i + 1)}<small>${fmt(n)}</small></span>`).join('')}</div>
        <p class="sub">Vezes que cada dezena aparece nos jogos. Se todos escolhessem ao acaso, a média seria ${fmt(x.media, 1)}. Isto mostra o gosto das pessoas, não o próximo sorteio.</p>`
    : '<p class="sub">Ninguém guardou jogos ainda.</p>'}</section>
      ${x.repetidos.length ? `<section class="card"><div><h2 class="h2">Jogos iguais entre pessoas</h2><p class="sub">Se um deles sair, o prêmio é dividido entre elas.</p></div>
        <div class="lista">${x.repetidos.map((r) => `<div class="jogo" style="flex-direction:column;align-items:stretch">${bolas(r.dezenas, 'pp')}
          <span class="sub">${r.usuarios.map(e).join(', ')}</span></div>`).join('')}</div></section>` : ''}
      <section class="card"><h2 class="h2">Contas</h2>
        <div class="lista">${usuarios.map((u) => `<div class="jogo"><div><b>${e(u.usuario)}</b>${u.admin ? ' <span class="tag">você</span>' : ''}
          <p class="sub" style="font-size:12px">${fmt(u.salvos)} salvos · ${fmt(u.caderno)} no caderno<br>último acesso ${dia(u.visto)}</p></div>
          <button type="button" class="chip" data-abrir="${e(u.id)}" aria-label="Ver os jogos de ${e(u.usuario)}">Ver jogos</button></div>`).join('')}</div></section>`;
  } catch (err) { falhou(err); }
}

async function pessoa(id) {
  aberto = id;
  main.innerHTML = `<section class="card">${carregando('Lendo os jogos…')}</section>`;
  try {
    const { usuario, dados } = await conta.dadosDe(id);
    if (aberto !== id) return;
    const vale = (v, rot) => (v == null ? '' : ` · ${rot} ${reais(v)}`);
    main.innerHTML = `<section class="card"><div class="linha"><h2 class="h2">${e(usuario)}</h2><button type="button" class="chip" data-acao="voltar">Voltar</button></div>
        <button type="button" class="btn o" data-codigo="${e(id)}">Gerar código de nova senha</button><div id="codigo"></div></section>
      ${dados.salvos.colecoes.map((c) => `<section class="card"><h2 class="h2">Salvos: ${e(c.nome)}</h2><div class="lista">${c.jogos.map((j) => `
        <div class="jogo">${bolas(j.dezenas, 'pp')}<span class="sub" style="font-size:12px">${e(dataBR(j.criado))}</span></div>`).join('') || '<p class="sub">Vazia.</p>'}</div></section>`).join('')}
      <section class="card"><h2 class="h2">Caderno</h2><div class="lista">${dados.caderno.map((j) => `
        <div class="jogo" style="flex-direction:column;align-items:stretch"><b style="font-size:13px">${j.concurso ? `Concurso ${fmt(j.concurso)}` : 'Sem concurso'} · ${MESES[j.mes - 1]} de ${e(j.ano)}</b>
          ${bolas(j.dezenas, 'pp')}<span class="sub" style="font-size:12px">${j.tipo === 'virada' ? 'Virada' : 'Comum'}${j.cota ? ` · bolão ${e(j.cota)}` : ''}${vale(j.valor_pago, 'pagou')}${vale(j.premio, 'prêmio')}</span>
          ${j.observacao ? `<p class="sub" style="font-size:12px">${e(j.observacao)}</p>` : ''}</div>`).join('') || '<p class="sub">Vazio.</p>'}</div></section>`;
    window.scrollTo(0, 0);
  } catch (err) { falhou(err); }
}

async function clique(ev) {
  const a = ev.target.closest('[data-abrir]');
  if (a) { await pessoa(a.dataset.abrir); return; }
  const acao = ev.target.closest('[data-acao]')?.dataset.acao;
  if (acao === 'voltar') { aberto = null; await lista(); return; }
  if (acao === 'score') { aberto = 'score'; abrirScore(main, () => render(main)); return; }
  if (acao === 'ligar') { pedirCodigo(true); return; }
  if (acao === 'ligado') { pedirCodigo(false); return; }
  if (acao === 'fechar') { await conta.fecharPainel().catch((err) => avisar(err.message)); pedirCodigo(false); return; }
  const c = ev.target.closest('[data-codigo]');
  if (!c) return;
  c.disabled = true;
  try {
    const r = await conta.gerarCodigo(c.dataset.codigo);
    document.getElementById('codigo').innerHTML = `<div class="alerta ok"><b>${e(r.codigo)}</b>
      <p class="sub">Mande este código só para ${e(r.usuario)}. Vale por 24 horas, em Conta, “Esqueci a senha”. Ele não aparece de novo.</p></div>`;
  } catch (err) { if (err.status === 428) falhou(err); else avisar(err.message, 5000); } finally { c.disabled = false; }
}
