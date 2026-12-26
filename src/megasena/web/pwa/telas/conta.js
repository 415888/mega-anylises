// Conta: criar, entrar, sair e excluir. Opcional: sem conta o app segue como sempre.
import { conta, sincronizar } from '../conta.js';
import { contar } from '../dados-conta.js';
import { caderno, salvos } from '../local.js';
import { e, fmt, avisar } from '../util.js';

export const titulo = 'Conta';
const TERMO = 1;          // muda junto com o TERMO de web/contas/nucleo.js quando este texto mudar
const MIN_SENHA = 10;

let main, modo = 'entrar', pedindo = null;   // pedindo: 'excluir' | 'sair'

export async function render(el) {
  main = el; pedindo = null;
  main.onclick = clique;
  main.onsubmit = enviar;
  window.addEventListener('ms:situacao-conta', situar);
  desenhar();
}
export function sair() { window.removeEventListener('ms:situacao-conta', situar); }
export function aoSincronizar() { desenhar(); }

const plural = (n, um, varios) => `${fmt(n)} ${n === 1 ? um : varios}`;
const campo = (id, rotulo, extra) => `<div><label class="l" for="${id}">${rotulo}</label><input id="${id}" name="${id}" required ${extra}></div>`;
const usuario = (v = '') => campo('usuario', 'Usuário', `autocomplete="username" autocapitalize="none" spellcheck="false" minlength="3" maxlength="30" value="${e(v)}"`);
const senhaNova = `${campo('senha', `Senha (${MIN_SENHA} letras ou mais)`, `type="password" autocomplete="new-password" minlength="${MIN_SENHA}" maxlength="200"`)}
  ${campo('senha2', 'Repita a senha', 'type="password" autocomplete="new-password" maxlength="200"')}`;
const FORM = 'style="display:flex;flex-direction:column;gap:12px"';

let desenhado = '';
/** A situação muda a cada sincronização: só redesenha se trocar de tela, para não apagar o que a pessoa digita. */
function situar() {
  if (chaveDaTela() !== desenhado) { desenhar(); return; }
  const el = document.getElementById('situacao');
  if (el) el.textContent = textoDaSituacao();
}
const chaveDaTela = () => { const s = conta.situacao(); return JSON.stringify([conta.atual(), s.ligado === false, s.expirou, s.adminLivre]); };

function textoDaSituacao() {
  const s = conta.situacao();
  if (s.enviando) return 'Sincronizando…';
  if (s.erro) return `Ainda não sincronizado: ${s.erro}`;
  return s.em ? `Sincronizado às ${s.em.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}.` : '';
}

function desenhar() {
  desenhado = chaveDaTela();
  const c = conta.atual(), s = conta.situacao();
  if (s.ligado === false) {
    main.innerHTML = `<section class="card"><h2 class="h2">Conta</h2>
      <p class="sub">As contas só funcionam no app publicado na internet. Aqui, Caderno e Salvos ficam neste aparelho.</p></section>`;
    return;
  }
  main.innerHTML = c && !s.expirou ? dentro(c, s) : fora(c);
}

function fora(c) {
  const abas = { entrar: 'Entrar', criar: 'Criar conta', codigo: 'Esqueci a senha' };
  const forms = {
    entrar: `${usuario(c?.usuario)}${campo('senha', 'Senha', 'type="password" autocomplete="current-password" maxlength="200"')}
      <button type="submit" class="btn largo">Entrar</button>`,
    criar: `${usuario()}${senhaNova}
      <p class="sub">Não pedimos e-mail. Se esquecer a senha, peça um código ao administrador do app.</p>
      <div class="alerta parcial"><b>O administrador vê os seus jogos</b>
        <p class="sub">Ao criar a conta, seus Salvos e seu Caderno (com valores, prêmios e anotações) vão para o servidor do app. O administrador,
          uma só pessoa, vê esses dados e os compara com os dos outros usuários. Os outros usuários não veem nada seu.
          O app também soma, sem nome, quais dezenas são mais escolhidas, para sugerir jogos menos repetidos.
          Você pode excluir a conta e os dados quando quiser. <a href="#/privacidade">Privacidade</a></p>
        <label class="check"><input type="checkbox" name="termo" required>Tenho 18 anos ou mais e concordo.</label></div>
      <button type="submit" class="btn largo">Criar conta</button>`,
    codigo: `<p class="sub">Peça um código ao administrador do app. Ele vale por 24 horas.</p>${usuario(c?.usuario)}
      ${campo('codigo', 'Código', 'autocomplete="one-time-code" autocapitalize="none" spellcheck="false"')}${senhaNova}
      <button type="submit" class="btn largo">Trocar a senha</button>`,
  };
  return `<section class="card"><div><h2 class="h2">${c ? 'Entre de novo' : 'Sua conta'}</h2>
      <p class="sub">${c ? `A sessão de ${e(c.usuario)} terminou. O que você anotou aqui sobe quando entrar.`
    : 'Opcional. Com uma conta, Caderno e Salvos ficam guardados no servidor e aparecem em todos os seus aparelhos.'}</p></div>
    <div class="fila">${Object.entries(abas).map(([k, v]) => `<button type="button" class="chip" data-modo="${k}" aria-pressed="${modo === k}">${v}</button>`).join('')}</div>
    <form data-form="${modo}" ${FORM}>${forms[modo]}</form></section>`;
}

function dentro(c, s) {
  const n = contar(conta.doAparelho());
  const soltos = n.caderno + n.salvos;
  return `<section class="card"><div><h2 class="h2">${e(c.usuario)}</h2>
      <p class="sub" id="situacao" role="status">${e(textoDaSituacao())}</p></div>
      <div class="lv"><span>Jogos no caderno</span><b>${fmt(caderno.todos().length)}</b></div>
      <div class="lv"><span>Jogos salvos</span><b>${fmt(salvos.total())}</b></div>
      ${c.admin ? '<a class="btn largo" href="#/admin">Abrir o painel do administrador</a>' : '<p class="sub">Só você e o administrador do app veem estes jogos.</p>'}
      <div class="grade2"><button type="button" class="btn o" data-acao="sincronizar">Sincronizar</button>
        <button type="button" class="btn o" data-acao="sair">${pedindo === 'sair' ? 'Sair e perder o que falta' : 'Sair'}</button></div></section>
    ${soltos ? `<section class="card"><div><h2 class="h2">Jogos anotados antes de entrar</h2>
      <p class="sub">Este aparelho tem ${plural(soltos, 'jogo', 'jogos')} fora da conta. Se forem seus, passe para a conta. Eles saem da lista sem conta deste aparelho.</p></div>
      <button type="button" class="btn largo" data-acao="trazer">Passar para a minha conta</button></section>` : ''}
    ${s.adminLivre ? `<section class="card"><div><h2 class="h2">Sou o administrador</h2>
      <p class="sub">Digite o valor de CODIGO_ADMIN, criado no painel da Cloudflare. Só funciona uma vez.</p></div>
      <form data-form="admin" ${FORM}>${campo('codigo', 'Código do administrador', 'type="password" autocomplete="off"')}
        <button type="submit" class="btn largo">Virar administrador</button></form></section>` : ''}
    <section class="card"><div><h2 class="h2">Excluir minha conta</h2>
      <p class="sub">Apaga do servidor e deste aparelho o usuário, o Caderno e os Salvos da conta. Não dá para desfazer.</p></div>
      ${pedindo === 'excluir' ? `<form data-form="excluir" ${FORM}>${campo('senha', 'Confirme a senha', 'type="password" autocomplete="current-password"')}
        <div class="grade2"><button type="button" class="btn o" data-acao="desistir">Cancelar</button><button type="submit" class="btn perigo">Excluir</button></div></form>`
    : '<button type="button" class="btn perigo" data-acao="excluir">Excluir minha conta</button>'}</section>`;
}

async function enviar(ev) {
  ev.preventDefault();
  const qual = ev.target.dataset.form;
  const f = Object.fromEntries(new FormData(ev.target));
  const nova = qual === 'criar' || qual === 'codigo';
  if (nova && f.senha.length < MIN_SENHA) { avisar(`A senha precisa de ${MIN_SENHA} letras ou mais.`); return; }
  if (nova && f.senha !== f.senha2) { avisar('As duas senhas não são iguais.'); return; }
  const b = ev.target.querySelector('[type="submit"]');
  b.disabled = true;
  try {
    if (qual === 'entrar') { await conta.entrar(f.usuario, f.senha); avisar('Você entrou.'); }
    if (qual === 'criar') { await conta.criar(f.usuario, f.senha, TERMO); avisar('Conta criada.'); }
    if (qual === 'codigo') { await conta.novaSenha(f.usuario, f.codigo, f.senha); avisar('Senha trocada.'); }
    if (qual === 'admin') { await conta.serAdmin(f.codigo); avisar('Você é o administrador.'); }
    if (qual === 'excluir') { pedindo = null; modo = 'entrar'; await conta.excluir(f.senha); avisar('Conta excluída.'); }
  } catch (err) { avisar(err.message, 5000); } finally { b.disabled = false; }
}

async function clique(ev) {
  const m = ev.target.closest('[data-modo]');
  if (m) { modo = m.dataset.modo; desenhar(); return; }
  const b = ev.target.closest('[data-acao]');
  if (!b) return;
  const acao = b.dataset.acao;
  if (acao === 'excluir' || acao === 'desistir') { pedindo = acao === 'excluir' ? 'excluir' : null; desenhar(); return; }
  b.disabled = true;
  try {
    if (acao === 'sincronizar') { await sincronizar(); avisar(conta.situacao().erro || 'Tudo sincronizado.'); }
    if (acao === 'trazer') { await conta.trazer(); avisar('Jogos guardados na conta.'); desenhar(); }
    if (acao === 'sair') {
      if (pedindo !== 'sair') {
        await sincronizar();
        if (conta.pendente()) { pedindo = 'sair'; desenhar(); avisar('Há jogos que ainda não subiram para a conta.', 5000); return; }
      }
      pedindo = null; modo = 'entrar';
      await conta.sair();
      avisar('Você saiu. Seus jogos continuam na conta.');
    }
  } catch (err) { avisar(err.message, 5000); } finally { b.disabled = false; }
}
