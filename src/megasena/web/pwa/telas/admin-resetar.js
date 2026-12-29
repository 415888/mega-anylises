// Dentro do painel do administrador: zerar os jogos de todos para começar um ano novo.
// Quem zera é o servidor (web/contas/nucleo.js). Não tem volta: antes, a tela pede a cópia e a palavra.
import { painel } from '../envio.js';
import { planilha } from '../copia-ano.js';
import { nomeDe } from './admin-competicao.js';
import { fmt, avisar, baixar, carregando } from '../util.js';

const PALAVRA = 'RESETAR';
let main, voltar, usuarios;

export async function abrirResetar(el, aoVoltar) {
  main = el; voltar = aoVoltar;
  main.onclick = clique;
  main.onchange = null;
  main.onsubmit = resetar;
  main.innerHTML = `<section class="card">${carregando('Lendo o banco…')}</section>`;
  try { ({ usuarios } = await painel.usuarios()); } catch (err) { falhou(err); if (err.status !== 401) voltar(); return; }
  const soma = (estado) => usuarios.filter((u) => u.estado === estado).reduce((s, u) => s + u.salvos + u.caderno, 0);
  const aceitos = soma('aceito'), esperando = soma('pendente');
  main.innerHTML = `<section class="card"><div class="linha"><h2 class="h2">Resetar para um novo ano</h2><button type="button" class="chip" data-acao="voltar">Voltar</button></div>
      <p class="sub">Zera os jogos de todos no painel: mais escolhidas, jogos repetidos e competição recomeçam vazios. Não tem volta.
        Faça depois de conferir a Mega da Virada.</p>
      <p class="sub"><b>Continuam:</b> os aparelhos aceitos, os nomes, os apelidos e os sorteios da Caixa. No celular de cada pessoa nada é apagado.</p>
      ${esperando ? `<div class="alerta erro">${fmt(esperando)} ${esperando === 1 ? 'jogo' : 'jogos'} de aparelhos que esperam você também ${esperando === 1 ? 'será zerado' : 'serão zerados'} e não ${esperando === 1 ? 'vai' : 'vão'} na cópia. Para guardar, volte e aceite antes.</div>` : ''}
      <div><p class="l">1. Guarde uma cópia</p>
        <button type="button" class="btn largo" data-acao="copia">Baixar planilha com ${fmt(aceitos)} ${aceitos === 1 ? 'registro' : 'registros'}</button></div>
      <form style="display:flex;flex-direction:column;gap:12px"><div><label class="l" for="palavra">2. Digite ${PALAVRA} para confirmar</label>
        <input id="palavra" name="palavra" autocomplete="off" autocapitalize="characters" spellcheck="false" required disabled></div>
        <button type="submit" class="btn largo" disabled>Resetar os jogos de todos</button></form></section>`;
  window.scrollTo(0, 0);
}

/** 401: o painel fechou sozinho; voltar mostra a tela de entrada. */
function falhou(err) { avisar(err.message, 5000); if (err.status === 401) voltar(); }

async function clique(ev) {
  const b = ev.target.closest('[data-acao]');
  if (b?.dataset.acao === 'voltar') { voltar(); return; }
  if (b?.dataset.acao !== 'copia') return;
  b.disabled = true;
  try {
    const lista = [];
    for (const u of usuarios.filter((x) => x.estado === 'aceito')) {
      const d = await painel.dadosDe(u.numero);
      lista.push({ numero: d.numero, nome: nomeDe(d), dados: d.dados });
    }
    baixar(`mega-sena-jogos-ate-${new Date().toLocaleDateString('sv')}.csv`, planilha(lista), 'text/csv');
    avisar('Cópia baixada. Confira o arquivo antes de resetar.', 5000);
    main.querySelectorAll('form [disabled]').forEach((x) => { x.disabled = false; });
  } catch (err) { falhou(err); } finally { b.disabled = false; }
}

async function resetar(ev) {
  ev.preventDefault();
  const palavra = document.getElementById('palavra').value.trim().toUpperCase();
  if (palavra !== PALAVRA) { avisar(`Digite ${PALAVRA} para confirmar.`); return; }
  const b = ev.target.querySelector('[type="submit"]');
  b.disabled = true;
  try {
    const { jogos } = await painel.resetar(palavra);
    avisar(`Pronto: ${fmt(jogos)} ${jogos === 1 ? 'registro zerado' : 'registros zerados'}.`, 5000);
    voltar();
  } catch (err) { b.disabled = false; falhou(err); }
}
