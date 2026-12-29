// A cópia dos jogos de todos em planilha, para guardar antes de resetar o painel. Puro: não usa a tela nem a rede.
import { dataBR, pad } from './util.js';

const CABECALHO = ['Aparelho', 'Nome', 'Onde', 'Coleção ou tipo', 'Concurso', 'Data', 'Dezenas', 'Valor pago', 'Prêmio'];
const dinheiro = (v) => (v == null ? '' : Number(v).toFixed(2).replace('.', ','));

/** O nome vem de outra pessoa: começando com "=" e afins, a planilha o executaria como fórmula. */
function campo(v) {
  let t = String(v ?? '');
  if (/^[=+\-@\t\r]/.test(t)) t = `'${t}`;
  return /[;"\r\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
}

/** `lista`: { numero, nome, dados } de cada aparelho. Sai em CSV com ";", que o Excel em português abre direto. */
export function planilha(lista) {
  const linhas = [CABECALHO];
  for (const { numero, nome, dados } of lista) {
    const por = (onde, tipo, concurso, data, j) => linhas.push([numero, nome, onde, tipo, concurso, data,
      j.dezenas.map(pad).join(' '), dinheiro(j.valor_pago), dinheiro(j.premio)]);
    dados.salvos.colecoes.forEach((c) => c.jogos.forEach((j) => por('Salvos', c.nome, '', dataBR(j.criado), j)));
    dados.caderno.forEach((j) => por('Caderno', j.tipo === 'virada' ? 'Virada' : 'Comum', j.concurso, `${pad(j.mes)}/${j.ano}`, j));
  }
  return `\ufeff${linhas.map((l) => l.map(campo).join(';')).join('\r\n')}`;
}
