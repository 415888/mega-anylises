// Dados & motores: tamanho do banco, de onde vêm os cálculos e o espaço usado no aparelho.
import { motor } from '../motor.js';
import { atualizar as buscarResultados } from '../atualizacao.js';
import { caderno, salvos } from '../local.js';
import { envio } from '../envio.js';
import { e, fmt, dataBR, carregando, avisar } from '../util.js';

export const titulo = 'Dados';

let main, parar;

export async function render(el) {
  main = el;
  main.innerHTML = `
    <section class="card" aria-label="Banco de concursos" id="banco">${carregando('Lendo o banco…')}</section>
    <section class="card" aria-label="Motor de cálculo" id="motor"></section>
    <section class="card" aria-label="Motores de cálculo" id="motores" hidden></section>
    <section class="card" aria-label="No aparelho" id="aparelho"></section>
    <section class="card"><p class="sub">Sorteios independentes: nenhuma análise prevê o próximo resultado. Chance de sena: 1 em 50.063.860 por bilhete.</p></section>`;
  parar = motor.ouvir(desenharMotor);
  desenharAparelho();
  main.onclick = clique;
  await desenharBanco();
  await desenharMotores();
}

export async function atualizar() { if (document.getElementById('banco')) await desenharBanco(); }

async function clique(ev) {
  if (ev.target.closest('[data-acao="envio"]')) {
    document.getElementById('aviso-envio').hidden = true;
    await (envio.estado().desligado ? envio.religar() : envio.desligar());
    await desenharAparelho();
    return;
  }
  const botao = ev.target.closest('[data-acao="atualizar"]');
  if (!botao) return;
  botao.textContent = 'Buscando…';
  const s = await buscarResultados(true);
  botao.textContent = 'Atualizar agora';
  avisar(s.erro ? `Não consegui buscar: ${s.erro}` : 'Resultados em dia.');
}

async function desenharBanco() {
  try {
    const { banco: b } = await motor.get('/api/banco');
    if (!main.isConnected) return;
    document.getElementById('banco').innerHTML = b ? `
      <div><h2 class="h2">Banco de concursos</h2><p class="sub">Resultados oficiais da Caixa. Os sorteios novos chegam sozinhos quando você abre o app com internet.</p></div>
      <div class="lv"><span>Sorteios no banco</span><b>${fmt(b.total)}</b></div>
      <div class="lv"><span>Último concurso</span><b>${fmt(b.ultimo)} · ${dataBR(b.data_ultimo)}</b></div>
      <div class="lv"><span>Sorteios em ${b.ano}</span><b>${fmt(b.sorteios_no_ano)}</b></div>
      <div class="lv"><span>Conferidos com a Caixa</span><b>${b.total ? fmt((b.da_caixa / b.total) * 100, 0) : 0}%</b></div>
      ${b.faltando ? `<div class="lv"><span>Concursos faltando</span><b>${fmt(b.faltando)}</b></div>` : ''}
      <button type="button" class="btn o" data-acao="atualizar">Atualizar agora</button>`
      : '<h2 class="h2">Banco de concursos</h2><p class="sub">Banco vazio.</p>';
  } catch (err) {
    document.getElementById('banco').innerHTML = `<h2 class="h2">Banco de concursos</h2><p class="sub">${e(err.message)}</p>`;
  }
}

async function desenharMotores() {
  try {
    const s = await motor.get('/api/status');
    if (!main.isConnected) return;
    const el2 = document.getElementById('motores');
    el2.hidden = false;
    // No celular o C++ roda em WebAssembly e o R (webR) é baixado quando a pessoa toca
    // "Conferir com o R" na Análise; a Julia ainda não tem versão para o navegador.
    const noAparelho = motor.estado().modo === 'aparelho';
    const rotulo = (m) => m.nome === s.backend_atual ? 'em uso' : m.disponivel ? 'pronto'
      : noAparelho ? (m.nome === 'r' ? 'sob demanda' : 'só no PC') : 'ausente';
    const papel = (m) => noAparelho && m.nome === 'cpp' && m.disponivel ? `${m.papel} · WebAssembly` : m.papel;
    el2.innerHTML = `<div><h2 class="h2">Motores de cálculo</h2><p class="sub">Mesmas regras em cada linguagem; os testes de paridade garantem resultados iguais.</p></div>
      ${s.backends.map((m) => `<div class="lv"><span><b>${e(m.linguagem)}</b> · ${e(papel(m))}</span>
        <span class="tag" style="background:${m.disponivel ? 'var(--verde)' : '#9AA8A1'}">${rotulo(m)}</span></div>`).join('')}`;
  } catch { /* opcional */ }
}

export function sair() { parar?.(); }

function desenharMotor(s) {
  const el = document.getElementById('motor');
  if (!el) return;
  const onde = s.modo === 'servidor'
    ? 'Os cálculos rodam no servidor local (python run.py web).'
    : 'Os cálculos rodam neste aparelho, com o mesmo código do app no PC: o Python pelo Pyodide e o kernel C++ em WebAssembly. O R vem sob demanda, pelo botão "Conferir com o R" na Análise. Depois da primeira vez, funciona sem internet.';
  el.innerHTML = `<div><h2 class="h2">Motor de cálculo</h2><p class="sub">${e(onde)}</p></div>
    ${s.pronto ? `<div class="lv"><span>Situação</span><b>pronto${s.versao ? ` · versão ${e(s.versao)}` : ''}</b></div>`
      : s.erro ? `<div class="alerta erro"><b>O motor não iniciou</b><p style="margin:0;font-size:13px">${e(s.erro)}</p></div>`
        : `<p class="carregando">${e(s.texto)}</p><div class="barra"><i style="width:${Math.round((s.frac || 0) * 100)}%"></i></div>`}`;
}

function textoDoEnvio() {
  const s = envio.estado();
  if (!s.ligado) return 'Caderno e Salvos ficam neste navegador; use os backups em Caderno e Salvos.';
  if (s.desligado) return envio.apagado() ? 'Caderno e Salvos ficam só neste navegador. O envio para o banco do app está desligado.'
    : 'O envio está desligado. O que já foi enviado será apagado quando houver internet.';
  return 'Caderno e Salvos ficam neste navegador, e uma cópia sem o seu nome vai para o banco do app, que o administrador vê. As anotações não vão.';
}

async function desenharAparelho() {
  let espaco = '';
  try {
    const est = await navigator.storage?.estimate?.();
    if (est?.usage != null) espaco = `<div class="lv"><span>Espaço usado pelo app</span><b>${fmt(est.usage / 1048576, 1)} MB</b></div>`;
  } catch { /* nem todo navegador informa */ }
  const el = document.getElementById('aparelho');
  if (!el) return;
  el.innerHTML = `<div><h2 class="h2">No aparelho</h2><p class="sub">${textoDoEnvio()}</p></div>
    <div class="lv"><span>Jogos no caderno</span><b>${fmt(caderno.todos().length)}</b></div>
    <div class="lv"><span>Jogos salvos</span><b>${fmt(salvos.total())}</b></div>
    ${espaco}
    ${envio.estado().ligado ? `<button type="button" class="btn o" data-acao="envio">${envio.estado().desligado ? 'Voltar a enviar meus jogos' : 'Parar de enviar e apagar do banco'}</button>` : ''}`;
}
