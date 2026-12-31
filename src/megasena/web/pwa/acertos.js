// O pop-up do resultado: as dezenas caem uma a uma e acendem nos jogos da pessoa, em repetição, como um GIF.
// Serve ao app (telas) e ao site do PC (/static/app.js), que passam os jogos no mesmo formato:
//   { dezenas, concurso, criado: 'AAAA-MM-DD', origem, cota }
// `concurso` = aposta anotada no Caderno; sem ele é um jogo salvo, que vale para o próximo sorteio.
import { faixas, parte } from './bolao-calculo.js';
import { e, pad, fmt, reais, dataBR } from './util.js';

const MOSTRAR = 30;                    // jogos na lista; os outros entram só na contagem
const NUMERO = { sena: 1, quina: 2, quadra: 3 };   // o rateio vem com o nome ou com o número da faixa
const NOME = { sena: 'SENA!', quina: 'quina', quadra: 'quadra' };

/** Os jogos que concorrem ao concurso, com os acertos, do melhor para o pior. (O sw.js repete o filtro.) */
export function cruzar(resultado, jogos) {
  const saiu = new Set(resultado.dezenas), vistos = new Set();
  const valem = jogos.filter((j) => (j.concurso ? j.concurso === resultado.numero : j.criado && j.criado <= resultado.data));
  valem.sort((a, b) => !!b.concurso - !!a.concurso);
  return valem.filter((j) => {        // anotado e também salvo: conta uma vez, como aposta
    const k = j.dezenas.join('-');
    if (!j.concurso && vistos.has(k)) return false;
    vistos.add(k);
    return true;
  }).map((j) => {
    const acertos = j.dezenas.filter((n) => saiu.has(n));
    const f = faixas(j.dezenas.length, acertos.length);
    return { ...j, acertos, faixa: ['sena', 'quina', 'quadra'].find((x) => f[x]) || null, premio: premioDe(j, f, resultado) };
  }).sort((a, b) => b.acertos.length - a.acertos.length || !!b.concurso - !!a.concurso);
}

/** Só para aposta anotada e com o prêmio já divulgado; senão, null. */
function premioDe(j, f, { rateio }) {
  const ganhas = Object.keys(f).filter((x) => f[x]);
  if (!j.concurso || !ganhas.length || !rateio?.length) return null;
  const valor = (x) => rateio.find((r) => r.faixa === x || r.faixa === NUMERO[x])?.premio;
  if (ganhas.some((x) => valor(x) == null)) return null;
  const total = ganhas.reduce((s, x) => s + f[x] * valor(x), 0);
  const [minhas, cotas] = (j.cota || '1/1').split('/').map(Number);
  return parte(total, minhas, cotas);
}

const plural = (n, um, varios) => `${fmt(n)} ${n === 1 ? um : varios}`;

function frase(lista) {
  if (!lista.length) return 'Você não tinha jogo para este concurso.';
  const m = lista[0].acertos.length;
  if (!m) return `Nenhum acerto ${lista.length === 1 ? 'no seu jogo' : `nos seus ${fmt(lista.length)} jogos`}.`;
  const melhor = `${plural(m, 'acerto', 'acertos')}${lista[0].faixa ? `: ${NOME[lista[0].faixa]}` : ''}`;
  return lista.length === 1 ? `Seu jogo fez ${melhor}` : `Seu melhor jogo fez ${melhor}`;
}

/** O conteúdo do pop-up para um concurso. */
export function desenhar(r, jogos) {
  const lista = cruzar(r, jogos);
  // A ordem do sorteio marca o tempo de cada dezena, na linha de cima e nos jogos.
  const ordem = r.ordem?.length === 6 && r.ordem.every((n) => r.dezenas.includes(n)) ? r.ordem : r.dezenas;
  const vez = (n) => `style="--i:${ordem.indexOf(n)}"`;
  const premiado = lista.find((j) => j.faixa);
  const soSalvo = premiado && !lista.some((j) => j.faixa && j.concurso);
  return `
    <p class="ac-rot">Concurso ${fmt(r.numero)} · ${dataBR(r.data)}</p>
    <div class="ac-sorteio" role="img" aria-label="Dezenas sorteadas: ${r.dezenas.join(', ')}">
      ${r.dezenas.map((n) => `<span class="ac-bola" ${vez(n)}>${pad(n)}</span>`).join('')}</div>
    <p class="ac-frase${premiado ? ' premiado' : ''}">${e(frase(lista))}</p>
    ${premiado ? `<div class="ac-festa" aria-hidden="true">${Array.from({ length: 24 }, (_, i) => `<i style="--k:${i};left:${(i * 37) % 100}%"></i>`).join('')}</div>` : ''}
    <ul class="ac-jogos">${lista.slice(0, MOSTRAR).map((j) => `
      <li><div class="ac-dz">${j.dezenas.map((n) => (j.acertos.includes(n)
    ? `<span class="ac-n sim" ${vez(n)}>${pad(n)}<span class="ac-oculto"> acertou</span></span>` : `<span class="ac-n">${pad(n)}</span>`)).join('')}</div>
        <p><span>${e(j.origem)}</span><b>${plural(j.acertos.length, 'acerto', 'acertos')}${j.faixa ? ` · ${NOME[j.faixa]}` : ''}${j.premio ? ` · ${reais(j.premio)}` : ''}</b></p></li>`).join('')}</ul>
    ${lista.length > MOSTRAR ? `<p class="ac-nota">E mais ${fmt(lista.length - MOSTRAR)} jogos com ${plural(lista[MOSTRAR].acertos.length, 'acerto', 'acertos')} ou menos.</p>` : ''}
    ${soSalvo ? '<p class="ac-nota"><b>Este jogo estava só salvo no app.</b> Ele só vale prêmio se você fez a aposta.</p>' : ''}
    ${lista.length && !premiado ? '<p class="ac-nota">É o mais comum: em cada 100 jogos de 6 dezenas, cerca de 89 fazem 0 ou 1 acerto.</p>' : ''}`;
}

let aberto = null;

/** Abre o pop-up. `resultados` do mais novo ao mais antigo; `extra` = { texto, fazer } de um botão a mais. */
export function mostrarAcertos(resultados, jogos, extra = null) {
  aberto?.close();
  const caixa = document.createElement('dialog');
  caixa.className = 'acertos';
  caixa.setAttribute('aria-labelledby', 'ac-titulo');
  caixa.innerHTML = `<div class="ac-topo"><h2 id="ac-titulo" tabindex="-1" autofocus>Saiu o resultado!</h2>
      <button type="button" class="ac-x" data-ac="fechar" aria-label="Fechar">×</button></div>
    ${resultados.length > 1 ? `<div class="ac-abas" role="group" aria-label="Concurso">${resultados.map((r, i) => `<button type="button" data-ac-i="${i}" aria-pressed="${!i}">${r.numero}</button>`).join('')}</div>` : ''}
    <div class="ac-corpo"></div>
    <div class="ac-botoes"><button type="button" class="ac-btn o" data-ac="pausar">Pausar animação</button>
      ${extra ? `<button type="button" class="ac-btn" data-ac="extra">${e(extra.texto)}</button>` : '<button type="button" class="ac-btn" data-ac="fechar">Fechar</button>'}</div>`;
  const corpo = caixa.querySelector('.ac-corpo');
  corpo.innerHTML = desenhar(resultados[0], jogos);
  caixa.addEventListener('click', (ev) => {
    const aba = ev.target.closest('[data-ac-i]');
    if (aba) {
      caixa.querySelectorAll('[data-ac-i]').forEach((b) => b.setAttribute('aria-pressed', String(b === aba)));
      corpo.innerHTML = desenhar(resultados[Number(aba.dataset.acI)], jogos);
      return;
    }
    const b = ev.target.closest('[data-ac]');
    if (ev.target === caixa || b?.dataset.ac === 'fechar') caixa.close();   // o fundo também fecha
    else if (b?.dataset.ac === 'extra') { caixa.close(); extra.fazer(); }
    else if (b) b.textContent = caixa.classList.toggle('parado') ? 'Continuar animação' : 'Pausar animação';
  });
  caixa.addEventListener('close', () => { caixa.remove(); if (aberto === caixa) aberto = null; });
  document.body.appendChild(caixa);
  caixa.showModal();
  aberto = caixa;
}
