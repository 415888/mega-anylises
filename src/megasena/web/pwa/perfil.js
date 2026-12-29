// Perfil comum do jogo: mostra em que ele se parece com um sorteio qualquer e pergunta
// antes de guardar um que foge disso. A conta é do motor (/api/perfil); aqui só se desenha.
import { motor } from './motor.js';
import { salvos } from './local.js';
import { e, pad, fmt, pct } from './util.js';

const frequencia = (p) => (p < 0.0001 ? 'menos de 0,01%' : pct(p, p < 0.01 ? 2 : 1));

/** `{ chance, jogos: [{ dentro, itens }] }` */
export const lerPerfil = (jogos) => motor.post('/api/perfil', { jogos: jogos.map((dezenas) => ({ dezenas })) });

export function blocoPerfil(perfil) {
  const [j] = perfil.jogos;
  return `<div class="perfil ${j.dentro ? '' : 'fora'}" role="group" aria-label="Perfil do jogo">
    <p class="linha"><b>Perfil do jogo</b><span class="tag">${j.dentro ? 'comum' : 'fora do comum'}</span></p>
    ${j.itens.map((i) => `<div class="lv"><span>${e(i.nome)}<small>${i.dentro ? '' : '⚠ '}o comum é ${e(i.comum)}</small></span>
      <b>${i.qtd}<small>${frequencia(i.chance)} dos sorteios</small></b></div>`).join('')}
    <p class="sub">${fmt(perfil.chance * 100)} em cada 100 sorteios ficam no perfil comum. Estar nele não aumenta a chance de ganhar.</p></div>`;
}

/** Pergunta "Tem certeza?" se o jogo foge do perfil comum. Devolve true para guardar. */
export async function podeSalvar(dezenas) {
  if (salvos.contem(dezenas)) return true;   // quem salva avisa que já está lá
  let jogo;
  try {
    [jogo] = (await lerPerfil([dezenas])).jogos;
  } catch { return true; }   // sem motor não há o que avisar, e guardar funciona sem ele
  return jogo.dentro || perguntar(dezenas, jogo);
}

function perguntar(dezenas, jogo) {
  const caixa = document.createElement('dialog');
  caixa.className = 'pergunta';
  caixa.setAttribute('aria-labelledby', 'pergunta-t');
  caixa.innerHTML = `<form method="dialog">
    <h2 class="h2" id="pergunta-t">Tem certeza em salvar o jogo?</h2>
    <p class="sub"><b>${dezenas.map(pad).join(' ')}</b> foge do perfil comum dos sorteios:</p>
    <ul>${jogo.itens.filter((i) => !i.dentro).map((i) => `<li><b>${e(i.nome)}: ${i.qtd}.</b> O comum é ${e(i.comum)}; ${i.qtd} sai em ${frequencia(i.chance)} dos sorteios.</li>`).join('')}</ul>
    <p class="sub">A chance de ganhar é a mesma de qualquer outro jogo.</p>
    <div class="grade2"><button class="btn o" value="nao">Voltar</button><button class="btn" value="sim">Salvar assim</button></div></form>`;
  document.body.appendChild(caixa);
  return new Promise((resolve) => {
    caixa.addEventListener('close', () => { caixa.remove(); resolve(caixa.returnValue === 'sim'); }, { once: true });
    caixa.showModal();
  });
}
