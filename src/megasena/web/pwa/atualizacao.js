// Busca automática de resultados: ao abrir, com o app aberto na tela, ao voltar para ele e no
// botão "Atualizar agora".
//   * no celular, o navegador consulta a Caixa (ou a reserva) e entrega ao motor;
//   * no servidor (Docker ou PC), quem consulta é o próprio servidor.
// Quando chega algo novo, dispara o evento 'ms:resultados' na janela.
import { motor, ultimoResultado, esquecerRespostas } from './motor.js';
import { CAIXA, RESERVA, buscar, guardar, guardados } from './resultados.js';

const INTERVALO = 3 * 60_000;         // entre consultas automáticas
const ABERTO = 5 * 60_000;           // com o app parado na tela, consulta de novo a cada tanto
const MAXIMO = 60;                    // concursos numa busca
let quando = 0;
let emCurso = null;
let marca = null;                     // o que o banco do servidor tinha na última consulta
let situacao = { buscando: false, em: null, fonte: null, erro: null };

const publicar = (parcial) => {
  situacao = { ...situacao, ...parcial };
  window.dispatchEvent(new CustomEvent('ms:busca', { detail: situacao }));
};
const avisarTelas = (numeros) => window.dispatchEvent(new CustomEvent('ms:resultados', { detail: { numeros } }));

export const situacaoBusca = () => situacao;

/** Consulta as fontes. `manual` ignora o intervalo. Nunca lança erro: ele fica em `erro`. */
export function atualizar(manual = false) {
  if (emCurso) return emCurso;
  if (!manual && Date.now() - quando < INTERVALO) return Promise.resolve(situacao);
  quando = Date.now();
  publicar({ buscando: true });
  emCurso = (async () => {
    try {
      const modo = await motor.modo;
      const r = modo === 'servidor' ? await peloServidor(manual) : await peloAparelho();
      publicar({ buscando: false, em: r.consultou === false ? situacao.em : new Date(), fonte: r.fonte, erro: r.erro || null });
    } catch (err) {
      publicar({ buscando: false, em: new Date(), fonte: null, erro: err.message });
    } finally {
      emCurso = null;
    }
    return situacao;
  })();
  return emCurso;
}

async function peloServidor(manual) {
  const r = await motor.post('/api/resultados/atualizar', { manual });
  // Outra aba, ou o próprio servidor, pode ter gravado antes: a marca conta que o banco mudou.
  const mudou = marca !== null && r.marca !== marca;
  marca = r.marca;
  if (r.gravados.length || mudou) {
    esquecerRespostas();
    avisarTelas(r.gravados.length ? r.gravados : [r.ultimo]);
  }
  return r;
}

async function peloAparelho() {
  if (navigator.onLine === false) return { fonte: null, erro: 'sem internet' };
  const erros = [];
  for (const fonte of [CAIXA, RESERVA]) {
    let topo;
    try { topo = await buscar(fonte); } catch (err) { erros.push(err.message); continue; }
    const base = await ultimoResultado().catch(() => null);
    const locais = guardados();
    const conhecidos = new Set(locais.map((r) => r.numero));
    const daVersao = await motor.ultimoDaVersao();
    const pedir = [];
    const primeiro = Math.max(daVersao ? daVersao + 1 : topo.numero, topo.numero - MAXIMO + 1);
    for (let n = primeiro; n < topo.numero; n++) if (!conhecidos.has(n)) pedir.push(n);
    // Sem rateio, ou vindos da reserva: pergunta de novo.
    for (const r of locais) {
      if (r.numero !== topo.numero && !pedir.includes(r.numero) && (!r.rateio.length || r.fonte !== CAIXA)) pedir.push(r.numero);
    }
    const vieram = !daVersao || topo.numero > daVersao || (base && base.numero === topo.numero && !base.rateio?.length)
      ? [topo] : [];
    await emParalelo(pedir, 4, async (n) => {
      try { vieram.push(await buscar(fonte, n)); } catch { /* fica para a próxima */ }
    });
    const novos = guardar(vieram);
    if (novos.length) {
      esquecerRespostas();
      avisarTelas(novos.map((r) => r.numero));       // as telas que não dependem do motor já mudam
      await motor.aplicarResultados(novos);
      esquecerRespostas();
      avisarTelas(novos.map((r) => r.numero));
    }
    return { fonte };
  }
  return { fonte: null, erro: erros[0] || 'as fontes não responderam' };
}

async function emParalelo(lista, k, fazer) {
  const fila = [...lista];
  await Promise.all(Array.from({ length: Math.min(k, fila.length) }, async () => {
    while (fila.length) await fazer(fila.shift());
  }));
}

/** Liga a busca automática. */
export function vigiar() {
  atualizar();
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') atualizar(); });
  setInterval(() => { if (document.visibilityState === 'visible') atualizar(); }, ABERTO);
  window.addEventListener('online', () => { quando = 0; atualizar(); });
}
