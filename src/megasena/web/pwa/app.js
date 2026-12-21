// Casca do app: rotas por #hash, barra de baixo, folha "Mais" e service worker.
import { motor } from './motor.js';
import { cartela } from './local.js';
import { e } from './util.js';

const TELAS = {
  jogar: () => import('./telas/jogar.js'),
  buscar: () => import('./telas/buscar.js'),
  analise: () => import('./telas/analise.js'),
  caderno: () => import('./telas/caderno.js'),
  roleta: () => import('./telas/roleta.js'),
  salvos: () => import('./telas/salvos.js'),
  dados: () => import('./telas/dados.js'),
};
const DA_FOLHA = new Set(['roleta', 'salvos', 'dados']);

/** Estado compartilhado entre telas: a seleção da cartela vira o conjunto do Buscar. */
export const app = {
  sel: cartela.ler(),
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
    main.innerHTML = `<section class="card"><p class="sub">Erro: ${e(err.message)}</p></section>`;
  }
}

// -- folha "Mais" ----------------------------------------------------------
const veu = document.getElementById('mais');
function abrirMais() { veu.hidden = false; document.getElementById('fechar-mais').focus(); }
function fecharMais() { veu.hidden = true; }
document.getElementById('abrir-mais').addEventListener('click', abrirMais);
document.getElementById('fechar-mais').addEventListener('click', fecharMais);
veu.addEventListener('click', (ev) => { if (ev.target === veu) fecharMais(); });
document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') fecharMais(); });

// -- etiqueta do motor -----------------------------------------------------
const tag = document.getElementById('motor-tag');
motor.ouvir((s) => {
  if (s.erro) tag.textContent = 'motor: com erro';
  else if (!s.pronto) tag.textContent = `motor: ${Math.round((s.frac || 0) * 100)}%`;
  else tag.textContent = s.modo === 'servidor' ? 'motor: servidor' : 'motor: aparelho';
  tag.title = s.erro || s.texto || '';
});
tag.addEventListener('click', () => app.ir('dados'));

window.addEventListener('hashchange', mostrar);
mostrar();

// -- service worker (instalar e abrir sem internet) -------------------------
if ('serviceWorker' in navigator && location.protocol !== 'file:') {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('sw.js').catch(() => { /* sem SW o app segue funcionando online */ });
  });
}
