// Aviso do resultado: decide quando abrir o pop-up dos acertos (acertos.js) e cuida da notificação que
// chega com o app fechado. O servidor só acorda o aparelho; quem cruza os jogos é o sw.js, com a cópia
// que fica no próprio aparelho. Nenhum jogo vai para o servidor por causa do aviso.
import { mostrarAcertos, cruzar } from './acertos.js';
import { pedir } from './envio.js';
import { tudo } from './local.js';
import { motor, resultadoDo, ultimoResultado } from './motor.js';
import { avisar } from './util.js';

const K = 'ms.avisos.v1';              // { visto: último concurso mostrado, ligado }
const COPIA = 'ms-avisos', JOGOS = 'avisos-jogos.json';   // o sw.js lê os dois nomes
const MAXIMO = 5;                      // concursos num pop-up só
const ler = () => { try { return JSON.parse(localStorage.getItem(K)) || {}; } catch { return {}; } };
const gravar = (parte) => { try { localStorage.setItem(K, JSON.stringify({ ...ler(), ...parte })); } catch { /* sem espaço */ } };

/** AAAA-MM-DD no fuso da pessoa: um jogo salvo às 21h30 é do mesmo dia do sorteio. */
function dia(iso) {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

/** Caderno (só os que têm concurso) e Salvos no formato do pop-up. */
export function meusJogos() {
  const t = tudo();
  return [
    ...t.caderno.filter((j) => j.concurso).map((j) => ({ dezenas: j.dezenas, concurso: j.concurso, criado: null, cota: j.cota || null,
      origem: j.cota ? `Caderno · bolão ${j.cota}` : 'Caderno' })),
    ...t.salvos.colecoes.flatMap((c) => c.jogos.map((j) => ({ dezenas: j.dezenas, concurso: null, criado: dia(j.criado), cota: null,
      origem: `Salvo em ${c.nome}` }))),
  ];
}

// ---------------------------------------------------------------- pop-up
const oferta = () => (avisos.podeOferecer() ? { texto: 'Avisar no próximo sorteio', fazer: () => avisos.ligar() } : null);

/** Primeiro o servidor do app: a notificação pode chegar antes de a Caixa responder a este aparelho. */
async function doConcurso(numero) {
  const r = await pedir('GET', 'resultado').then((x) => x.resultado, () => null);
  return r?.numero === numero ? r : resultadoDo(numero);
}

/** Mostra os acertos de um concurso que a pessoa pediu, mesmo já visto. */
export async function verAcertos(numero = null) {
  const r = await (numero ? doConcurso(numero) : ultimoResultado()).catch(() => null);
  if (!r) { avisar('Não consegui abrir este resultado agora.'); return; }
  gravar({ visto: Math.max(ler().visto || 0, r.numero) });
  mostrarAcertos([r], meusJogos(), oferta());
}

let emCurso = null;
/** Há resultado que a pessoa ainda não viu e jogo dela nele? Abre o pop-up e devolve true. */
export function conferirNovos() {
  emCurso ??= novos().catch(() => false).finally(() => { emCurso = null; });
  return emCurso;
}
async function novos() {
  const u = await ultimoResultado(), { visto } = ler();
  if (visto == null) { gravar({ visto: u.numero }); return false; }   // primeira vez: vale dos próximos em diante
  if (u.numero <= visto || location.hash.startsWith('#/admin')) return false;
  const lista = [];
  for (let n = u.numero; n > Math.max(visto, u.numero - MAXIMO); n--) {
    const r = n === u.numero ? u : await resultadoDo(n).catch(() => null);
    if (r) lista.push(r);
  }
  gravar({ visto: u.numero });
  const jogos = meusJogos(), comJogo = lista.filter((r) => cruzar(r, jogos).length);
  if (!comJogo.length) return false;
  mostrarAcertos(comJogo, jogos, oferta());
  return true;
}

// ---------------------------------------------------------------- notificação com o app fechado
const suporta = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
const iphoneSemInstalar = () => /iPhone|iPad/.test(navigator.userAgent) && !navigator.standalone;
let chave = null;      // chave pública do servidor; só o app publicado tem

/** Deixa no aparelho a cópia dos jogos que o sw.js lê quando a notificação chega. */
async function copiar() {
  if (!ler().ligado) return;
  const c = await caches.open(COPIA);
  await c.put(JOGOS, new Response(JSON.stringify(meusJogos().map(({ dezenas, concurso, criado }) => ({ dezenas, concurso, criado })))));
}

async function inscrever() {
  const reg = await navigator.serviceWorker.ready;
  const bytes = Uint8Array.from(atob(chave.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
  const s = await reg.pushManager.getSubscription() || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes });
  await pedir('POST', 'avisos', { endpoint: s.endpoint });
}

export const avisos = {
  /** 'ligado', 'desligado', 'bloqueado', 'instalar' (iPhone no Safari) ou '' (aqui não tem). */
  estado() {
    if (!chave) return '';
    if (!suporta()) return iphoneSemInstalar() ? 'instalar' : '';
    if (Notification.permission === 'denied') return 'bloqueado';
    return ler().ligado && Notification.permission === 'granted' ? 'ligado' : 'desligado';
  },
  podeOferecer() { return this.estado() === 'desligado'; },

  async ligar() {
    try {
      // Primeiro de tudo: o iPhone só deixa perguntar logo depois do toque.
      if (await Notification.requestPermission() !== 'granted') { avisar('Sem a permissão do navegador não dá para avisar.', 5000); return; }
      await inscrever();
      gravar({ ligado: true });
      await copiar();
      avisar('Pronto: você recebe um aviso quando sair o resultado.', 5000);
    } catch { avisar('Não consegui ligar o aviso agora. Tente de novo com internet.', 5000); } finally { mudou(); }
  },
  async desligar() {
    try {
      const s = await (await navigator.serviceWorker.ready).pushManager.getSubscription();
      if (s) {
        await pedir('DELETE', 'avisos', { endpoint: s.endpoint }).catch(() => { /* cancelada, o servidor descobre no próximo envio */ });
        await s.unsubscribe();
      }
      gravar({ ligado: false });
      await caches.delete(COPIA);
      avisar('Aviso desligado.');
    } catch { avisar('Não consegui desligar agora. Tente de novo.', 5000); } finally { mudou(); }
  },
};
const mudou = () => window.dispatchEvent(new CustomEvent('ms:avisos'));

/** O cartão do Caderno. */
export function cartaoAvisos() {
  const s = avisos.estado();
  const texto = {
    ligado: 'O aviso chega neste aparelho mesmo com o app fechado.',
    desligado: 'Receba um aviso neste aparelho quando sair o resultado, mesmo com o app fechado.',
    bloqueado: 'As notificações estão bloqueadas nas configurações do navegador para este site.',
    instalar: 'No iPhone, instale o app para receber o aviso: Compartilhar, Adicionar à Tela de Início.',
  }[s] || 'Quando chega um resultado novo, o app abre os seus acertos.';
  return `<div><h2 class="h2">Acertos do sorteio</h2><p class="sub">${texto}</p></div>
    <button type="button" class="btn largo" data-acao="ver-acertos">Ver acertos do último sorteio</button>
    ${s === 'ligado' || s === 'desligado' ? `<button type="button" class="btn o largo" data-acao="avisos">${s === 'ligado' ? 'Desligar o aviso' : 'Avisar quando sair o resultado'}</button>` : ''}`;
}

/** Tocou na notificação: `#/caderno?resultado=3100` se o app abriu agora, ou uma mensagem do sw.js. */
function pedidoNoEndereco() {
  const m = /[?&]resultado=(\d+)/.exec(location.hash);
  if (!m) return null;
  history.replaceState(null, '', '#/caderno');
  return Number(m[1]);
}

/** Ao abrir o app, antes da primeira busca de resultados. */
export async function iniciarAvisos() {
  const pedido = pedidoNoEndereco();
  navigator.serviceWorker?.addEventListener('message', (ev) => { if (ev.data?.tipo === 'acertos') verAcertos(ev.data.numero); });
  window.addEventListener('ms:mudou', () => { copiar().catch(() => { /* a cópia anterior continua valendo */ }); });
  prepararPush();
  if (pedido) await verAcertos(pedido); else await conferirNovos();
}

async function prepararPush() {
  try {
    if (await motor.modo === 'servidor') return;
    chave = (await pedir('GET', 'avisos')).chave;
    mudou();
    // O navegador pode trocar a inscrição sozinho: confirma a cada abertura.
    if (avisos.estado() === 'ligado') { await copiar(); await inscrever(); }
  } catch { /* sem internet: tenta na próxima vez que abrir */ }
}
