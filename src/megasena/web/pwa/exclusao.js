// Excluir dezenas: a pessoa risca na cartela as que acha que não vão sair, e os
// sorteios da aba Jogar passam longe delas. Usado pelo app e pelo site do PC.

const CHAVE = 'ms.excluidas.v1';
export const MAX_EXCLUIDAS = 54;   // sobram ao menos 6 para formar um jogo
const pad = (n) => String(n).padStart(2, '0');

/** Chance de pelo menos uma das `k` excluídas sair num sorteio: 1 - C(60-k,6)/C(60,6). */
export function chanceDeSair(k) {
  let nenhuma = 1;
  for (let i = 0; i < 6; i++) nenhuma *= Math.max(0, 60 - k - i) / (60 - i);
  return 1 - nenhuma;
}

/** `quantas` dezenas ao acaso, sem as excluídas (menos, se não sobrar o bastante). */
export function sortearSem(excluidas, quantas) {
  const urna = Array.from({ length: 60 }, (_, i) => i + 1).filter((n) => !excluidas.includes(n));
  const saida = [];
  while (saida.length < quantas && urna.length) saida.push(urna.splice(Math.floor(Math.random() * urna.length), 1)[0]);
  return saida.sort((a, b) => a - b);
}

function ler() {
  try {
    const v = JSON.parse(localStorage.getItem(CHAVE));
    return Array.isArray(v) ? [...new Set(v)].filter((n) => Number.isInteger(n) && n >= 1 && n <= 60).slice(0, MAX_EXCLUIDAS) : [];
  } catch { return []; }
}

/**
 * Liga o painel a uma cartela.
 * raiz: onde desenhar · selecao(): dezenas marcadas · marcar(dezenas) · pintar(): repinta a cartela
 * sortear(botao): sorteia 6 das que sobraram · avisar(texto) · botao: classes dos botões
 */
export function criarExclusao({ raiz, selecao, marcar, pintar, sortear, avisar, botao }) {
  const fora = new Set(ler());
  let ativo = false;

  raiz.innerHTML = `<div class="exc">
    <h3>Excluir dezenas</h3>
    <p class="exc-ajuda" role="status"></p>
    <div class="exc-botoes">
      <button type="button" data-exc="modo"></button>
      <button type="button" class="${botao.principal}" data-exc="sortear">Sortear 6 das que sobraram</button>
      <button type="button" class="${botao.neutro}" data-exc="limpar">Devolver todas</button>
    </div>
    <div class="exc-lista" role="group" aria-label="Dezenas excluídas: toque para devolver"></div>
    <p class="exc-conta"></p>
    <p class="exc-nota">A chance de cada jogo não muda: 1 em 50.063.860.</p></div>`;
  const $ = (s) => raiz.querySelector(s);
  const lista = () => [...fora].sort((a, b) => a - b);

  function atualizar() {
    const k = fora.size;
    const modo = $('[data-exc="modo"]');
    modo.className = botao.neutro;
    modo.setAttribute('aria-pressed', String(ativo));
    modo.textContent = ativo ? 'Concluir' : k ? 'Excluir mais' : 'Escolher dezenas para excluir';
    $('.exc-ajuda').textContent = ativo
      ? 'Toque na cartela para riscar uma dezena, ou de novo para devolver.'
      : 'Risque as dezenas que você acha que não vão sair. Os sorteios desta aba não usam nenhuma delas.';
    $('[data-exc="sortear"]').hidden = $('[data-exc="limpar"]').hidden = $('.exc-lista').hidden = $('.exc-conta').hidden = $('.exc-nota').hidden = !k;
    $('.exc-lista').innerHTML = lista().map((n) =>
      `<button type="button" data-devolver="${n}" aria-label="Devolver a dezena ${n}"><s>${pad(n)}</s>×</button>`).join('');
    const chance = (chanceDeSair(k) * 100).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    $('.exc-conta').textContent = k === 1
      ? `1 excluída, sobram 59. Ela sai em ${chance}% dos sorteios.`
      : `${k} excluídas, sobram ${60 - k}. Pelo menos uma delas sai em ${chance}% dos sorteios.`;
  }

  function mudou() {
    try { localStorage.setItem(CHAVE, JSON.stringify(lista())); } catch { /* sem armazenamento: vale até fechar a página */ }
    atualizar();
    pintar();
  }

  raiz.onclick = (ev) => {
    const n = Number(ev.target.closest('[data-devolver]')?.dataset.devolver);
    const acao = ev.target.closest('[data-exc]')?.dataset.exc;
    if (n) { fora.delete(n); mudou(); } else if (acao === 'limpar') { fora.clear(); mudou(); } else if (acao === 'sortear') sortear(ev.target.closest('button')); else if (acao === 'modo') {
      ativo = !ativo;
      atualizar();
      pintar();
    }
  };
  atualizar();

  return {
    lista,
    tem: (n) => fora.has(n),
    ativo: () => ativo,
    /** Toque na cartela. Devolve true se o toque era da exclusão, e não da seleção. */
    tocar(n) {
      if (!ativo) {
        if (!fora.has(n)) return false;
        avisar(`A dezena ${pad(n)} está excluída. Para usar, devolva em "Excluir dezenas".`);
        return true;
      }
      if (fora.has(n)) fora.delete(n);
      else if (fora.size >= MAX_EXCLUIDAS) {
        avisar(`No máximo ${MAX_EXCLUIDAS} excluídas: precisam sobrar 6 para um jogo.`);
        return true;
      } else fora.add(n);
      if (fora.has(n) && selecao().includes(n)) marcar(selecao().filter((x) => x !== n));
      mudou();
      return true;
    },
    /** Jogo que veio de outra tela com dezena excluída: ela volta, para a cartela não se contradizer. */
    conferir() {
      const voltam = selecao().filter((n) => fora.has(n));
      if (!voltam.length) return;
      voltam.forEach((n) => fora.delete(n));
      mudou();
      avisar(`${voltam.length === 1 ? 'Dezena devolvida, porque está' : 'Dezenas devolvidas, porque estão'} no jogo: ${voltam.map(pad).join(' ')}.`);
    },
  };
}
