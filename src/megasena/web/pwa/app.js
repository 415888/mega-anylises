// Casca do app: rotas por #hash, barra de baixo, folha "Mais" e service worker.
import { motor } from './motor.js';
import { caderno, cartela, sairDaConta } from './local.js';
import { envio, painel } from './envio.js';
import { conferirNovos, iniciarAvisos } from './avisos.js';
import { vigiarNome } from './nome.js';
import { vigiar } from './atualizacao.js';
import { e, avisar, compartilhar } from './util.js';

const TELAS = {
  jogar: () => import('./telas/jogar.js'),
  buscar: () => import('./telas/buscar.js'),
  analise: () => import('./telas/analise.js'),
  caderno: () => import('./telas/caderno.js'),
  roleta: () => import('./telas/roleta.js'),
  salvos: () => import('./telas/salvos.js'),
  desdobrar: () => import('./telas/desdobrar.js'),
  bolao: () => import('./telas/bolao.js'),
  dados: () => import('./telas/dados.js'),
  privacidade: () => import('./telas/privacidade.js'),
  admin: () => import('./telas/admin.js'),
};
const DA_FOLHA = new Set(['roleta', 'salvos', 'desdobrar', 'bolao', 'dados', 'privacidade', 'admin']);

sairDaConta();

/** Estado compartilhado entre telas: a seleção da cartela vira o conjunto do Buscar. */
export const app = {
  sel: cartela.ler(),
  regraBonus: false,   // caixa "Regra bônus", a mesma em Jogar e em Buscar
  definirSel(lista) {
    this.sel = [...new Set(lista)].sort((a, b) => a - b);
    cartela.gravar(this.sel);
  },
  ir(aba) { location.hash = `#/${aba}`; },
};

const main = document.getElementById('tela');
let atual = null;
let geracao = 0;

async function mostrar() {
  const aba = (location.hash.replace(/^#\/?/, '').split('?')[0] || 'jogar');
  const nome = TELAS[aba] ? aba : 'jogar';
  fecharMais();
  if (nome !== 'bolao') motor.ligar();   // o bolão confere sem o motor
  document.querySelectorAll('.nav [data-aba]').forEach((el) => {
    const on = el.dataset.aba === nome || (el.dataset.aba === 'mais' && DA_FOLHA.has(nome));
    el.classList.toggle('on', on);
    if (el.tagName === 'A') el.toggleAttribute('aria-current', on);
  });
  const minha = ++geracao;
  atual?.sair?.();
  main.onclick = main.oninput = main.onchange = main.onsubmit = null;
  let mod;
  try {
    mod = await TELAS[nome]();
  } catch (err) {
    main.innerHTML = `<section class="card"><p class="sub">Não consegui abrir esta tela: ${e(err.message)}</p></section>`;
    return;
  }
  if (minha !== geracao) return;
  atual = mod;
  document.title = `${mod.titulo} · Mega-Sena`;
  window.scrollTo(0, 0);
  try {
    await mod.render(main, app);
  } catch (err) {
    if (minha !== geracao) return;   // a pessoa já foi para outra tela: não escreve por cima dela
    main.innerHTML = `<section class="card"><p class="sub">Erro: ${e(err.message)}</p></section>`;
  }
}

// -- folha "Mais" ----------------------------------------------------------
const veu = document.getElementById('mais');
function abrirMais() {
  // Só no aparelho em que o painel já foi aberto. Isto esconde o botão; quem protege os dados é o servidor.
  document.getElementById('atalho-admin').hidden = !painel.jaAbriu();
  veu.hidden = false;
  document.getElementById('fechar-mais').focus();
}
function fecharMais() { veu.hidden = true; }
document.getElementById('abrir-mais').addEventListener('click', abrirMais);
document.getElementById('fechar-mais').addEventListener('click', fecharMais);
veu.addEventListener('click', (ev) => { if (ev.target === veu) fecharMais(); });
document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') fecharMais(); });

document.getElementById('compartilhar').addEventListener('click', () => compartilhar(
  'Anote seus jogos da Mega-Sena, confira o resultado e veja quanto gastou, ganhou e o que o acaso daria. Grátis e sem cadastro.'));

// -- etiqueta do motor -----------------------------------------------------
const tag = document.getElementById('motor-tag');
const preparo = document.getElementById('preparo');
const JA_BAIXOU = 'ms.motor.baixado';
const primeiraVez = (() => { try { return !localStorage.getItem(JA_BAIXOU); } catch { return true; } })();
preparo.querySelector('p').textContent = primeiraVez
  ? 'Baixando o motor de cálculo: cerca de 33 MB, só na primeira vez. Você já pode marcar e anotar seus jogos.'
  : 'Iniciando o motor de cálculo. Você já pode marcar e anotar seus jogos.';
motor.ouvir((s) => {
  if (s.erro) tag.textContent = 'motor: com erro';
  else if (!s.pronto) tag.textContent = `motor: ${Math.round((s.frac || 0) * 100)}%`;
  else tag.textContent = s.modo === 'servidor' ? 'motor: servidor' : 'motor: aparelho';
  tag.hidden = !s.modo;
  tag.title = s.erro || s.texto || '';
  preparo.hidden = s.pronto || !!s.erro || s.modo !== 'aparelho';
  preparo.querySelector('i').style.width = `${Math.round((s.frac || 0) * 100)}%`;
  if (s.pronto && s.modo === 'aparelho') {
    try { localStorage.setItem(JA_BAIXOU, '1'); } catch { /* sem armazenamento: o aviso só se repete */ }
  }
});
tag.addEventListener('click', () => app.ir('dados'));

window.addEventListener('hashchange', mostrar);
mostrar();

// -- resultados novos ------------------------------------------------------
const avisados = new Set();
window.addEventListener('ms:resultados', async (ev) => {
  const novos = ev.detail.numeros.filter((n) => !avisados.has(n));
  novos.forEach((n) => avisados.add(n));
  atual?.atualizar?.();
  if (novos.length && !(await conferirNovos())) {   // sem jogo da pessoa nele, basta a mensagem curta
    const meus = caderno.todos().filter((j) => novos.includes(j.concurso)).length;
    const oque = novos.length === 1 ? `Chegou o resultado do concurso ${novos[0]}.` : `Chegaram ${novos.length} resultados novos.`;
    avisar(meus ? `${oque} Veja no Caderno ${meus === 1 ? 'o seu jogo' : `os seus ${meus} jogos`}.` : oque, 5000);
  }
});
iniciarAvisos().catch(() => { /* sem o pop-up, o app segue */ }).finally(vigiar);

vigiarNome();
envio.ligar();   // cópia dos jogos para o banco do app

// -- service worker (instalar e abrir sem internet) -------------------------
if ('serviceWorker' in navigator && location.protocol !== 'file:') {
  navigator.serviceWorker.register('sw.js').catch(() => { /* sem SW o app segue funcionando online */ });
}
