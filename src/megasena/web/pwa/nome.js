// "Qual é o seu nome?": pergunta uma vez, para o administrador saber de quem são os jogos.
// Dá para pular, e para mudar depois em Privacidade.
import { envio } from './envio.js';
import { MAX_NOME } from './dados-envio.js';
import { e } from './util.js';

let aberta = false;

/** Abre a folha com o campo. Resolve quando a pessoa salva ou pula. */
export function perguntarNome() {
  if (aberta) return Promise.resolve();
  aberta = true;
  const atual = envio.nome() || '';
  const antes = document.activeElement;
  const veu = document.createElement('div');
  veu.className = 'veu';
  veu.innerHTML = `<form class="folha" id="folha-nome" role="dialog" aria-modal="true" aria-labelledby="nome-titulo">
    <h2 class="h2" id="nome-titulo">Qual é o seu nome?</h2>
    <p class="sub">O administrador do app vê o nome junto dos seus jogos.</p>
    <input name="nome" maxlength="${MAX_NOME}" autocomplete="name" autocapitalize="words" enterkeyhint="done" aria-labelledby="nome-titulo" value="${e(atual)}">
    <button type="submit" class="btn largo">Salvar</button>
    <button type="button" class="btn o largo">${atual ? 'Apagar o nome' : 'Pular'}</button></form>`;
  document.body.appendChild(veu);
  const campo = veu.querySelector('input');
  campo.focus();
  return new Promise((pronto) => {
    const fechar = (nome) => {
      envio.definirNome(nome);
      veu.remove();
      document.removeEventListener('keydown', tecla, true);
      aberta = false;
      antes?.focus?.();
      pronto();
    };
    const tecla = (ev) => {
      if (ev.key === 'Escape') { ev.stopPropagation(); fechar(atual); return; }
      if (ev.key !== 'Tab') return;   // o foco não sai da folha
      const itens = [...veu.querySelectorAll('input,button')], fim = ev.shiftKey ? itens[0] : itens.at(-1);
      if (document.activeElement === fim) { ev.preventDefault(); (ev.shiftKey ? itens.at(-1) : itens[0]).focus(); }
    };
    document.addEventListener('keydown', tecla, true);
    veu.querySelector('form').addEventListener('submit', (ev) => { ev.preventDefault(); fechar(campo.value); });
    veu.querySelector('.btn.o').addEventListener('click', () => fechar(''));
  });
}

/** Pergunta quando já há jogo salvo e a pessoa ainda não respondeu. Fora do painel do administrador. */
export function vigiarNome() {
  let relogio;
  const ver = () => {
    clearTimeout(relogio);
    relogio = setTimeout(() => { if (envio.faltaNome() && !location.hash.startsWith('#/admin')) perguntarNome(); }, 700);
  };
  window.addEventListener('ms:mudou', ver);
  window.addEventListener('ms:envio', ver);
}
