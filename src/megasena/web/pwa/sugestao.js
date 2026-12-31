// Sugestões de quadrantes: a pessoa escolhe quantos dos 12 ocupar, a cartela
// acende os sugeridos e ela marca as dezenas. Usado pelo app e pelo site do PC.

const OPCOES = [3, 4, 5, 6];
const PARTE = { 3: '3,0%', 4: '23,5%', 5: '48,6%', 6: '24,8%' };   // dos 50.063.860 jogos
const ONDE = ['alto à esquerda', 'alto à direita', 'baixo à esquerda', 'baixo à direita'];
const MOLDURA = { E: 'moldura externa', I: 'moldura intermediária', M: 'miolo' };
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

/** 'E1' a 'M4', como em core/geometry.py: moldura e canto. Só desenha as miniaturas. */
function quadrante(n) {
  const l = Math.floor((n - 1) / 10), c = (n - 1) % 10;
  return 'EIM'[Math.min(l, 5 - l, c, 9 - c)] + (1 + 2 * (l >= 3) + (c >= 5));
}

// três exemplos para cada opção: a miniatura passa de um para o outro
const EXEMPLOS = {
  3: ['E2 M1 E3', 'I1 E4 M2', 'E1 I4 I2'],
  4: ['E1 I2 M3 E4', 'M1 I3 I4 E2', 'E3 I1 E2 M4'],
  5: ['E1 I2 M3 I3 E4', 'E2 I1 M4 E3 I4', 'M1 E2 I3 E4 I2'],
  6: ['E1 E2 M1 I2 I3 I4', 'E3 E4 I1 M2 E1 I4', 'E2 I1 I3 E4 M3 I2'],
};

function miniatura(n) {
  const casas = {};
  for (let d = 1; d <= 60; d++) {
    const x = ((d - 1) % 10) * 10, y = Math.floor((d - 1) / 10) * 10;
    (casas[quadrante(d)] ??= []).push(`M${x + 1} ${y + 1}h8v8h-8z`);
  }
  const base = `<path d="${Object.values(casas).flat().join('')}" fill="#fff"/>`;
  // atrasos negativos: os exemplos já começam em rodízio, um quadrante depois do outro
  const exemplos = EXEMPLOS[n].map((ids, s) => ids.split(' ').map((q, k) =>
    `<path class="q s${s} ${q[0]}" style="animation-delay:${(s * 2 - 6 + k * 0.15).toFixed(2)}s" d="${casas[q].join('')}"/>`).join('')).join('');
  return `<svg class="sug-mini" viewBox="0 0 100 60" aria-hidden="true">${base}${exemplos}
    <path d="M50 0V60M0 30H100M10 10H90V50H10zM20 20H80V40H20z" fill="none" stroke="#1A1915" stroke-width="1.2"/></svg>`;
}

/** O que falta para o jogo ocupar exatamente os quadrantes acesos. */
export function situacao(quadrantes, sel) {
  const ocupados = quadrantes.filter((q) => q.dezenas.some((n) => sel.includes(n)));
  const dentro = new Set(quadrantes.flatMap((q) => q.dezenas));
  const fora = sel.filter((n) => !dentro.has(n)).length;
  const semDezena = quadrantes.length - ocupados.length;
  const faltam = 6 - sel.length;
  let texto;
  if (fora) texto = `${plural(fora, 'dezena está', 'dezenas estão')} fora dos quadrantes acesos: tire ou troque a sugestão.`;
  else if (faltam < 0) texto = 'A sugestão vale para jogos de 6 dezenas.';
  else if (semDezena > faltam) {
    texto = `${plural(semDezena, 'quadrante aceso ainda está', 'quadrantes acesos ainda estão')} sem dezena, e ${
      faltam ? `só ${faltam === 1 ? 'falta' : 'faltam'} ${faltam}` : 'o jogo já tem 6'}: troque alguma de lugar.`;
  } else if (!faltam) texto = `Pronto: ${quadrantes.length} quadrantes com dezenas e ${12 - quadrantes.length} vazios.`;
  else {
    texto = `${faltam === 1 ? 'Falta' : 'Faltam'} ${plural(faltam, 'dezena', 'dezenas')}${semDezena
      ? `. ${plural(semDezena, 'quadrante aceso ainda está', 'quadrantes acesos ainda estão')} sem nenhuma.`
      : ', em qualquer quadrante aceso.'}`;
  }
  return { ocupados: new Set(ocupados.map((q) => q.id)), texto, completa: !fora && faltam > 0 && semDezena <= faltam };
}

/**
 * Liga o painel a uma cartela.
 * raiz: onde desenhar · estado: objeto que guarda a escolha entre telas · post(rota, dados)
 * selecao(): dezenas marcadas · marcar(dezenas) · regras(): as regras ligadas na tela
 * pintar(): repinta a cartela com classe(n) · avisar(texto) · botao: classes dos botões
 */
export function criarSugestoes({ raiz, estado, post, selecao, marcar, regras, pintar, avisar, botao }) {
  estado.quantos ??= 5;
  estado.quadrantes ??= null;
  let ocupado = false;
  let surgindo = false;

  raiz.innerHTML = `<div class="sug">
    <h3>Sugestões de quadrantes</h3>
    <p>Quantos dos 12 quadrantes o jogo deve ocupar? A porcentagem é a parte de todos os jogos possíveis.</p>
    <div class="sug-opcoes" role="group" aria-label="Quantos quadrantes ocupar">${OPCOES.map((n) => `
      <button type="button" class="sug-opcao" data-quantos="${n}">${miniatura(n)}${n}<span class="sug-longo"> quadrantes</span>
        <small>${PARTE[n]}<span class="sug-longo"> dos jogos${n === 3 ? ' · raro' : ''}</span></small></button>`).join('')}</div>
    <div class="sug-botoes">
      <button type="button" class="${botao.principal}" data-sug="acionar"></button>
      <button type="button" class="${botao.neutro}" data-sug="completar">Completar</button>
      <button type="button" class="${botao.neutro}" data-sug="apagar">Apagar luzes</button>
    </div>
    <ul class="sug-quads" aria-label="Quadrantes acesos"></ul>
    <p class="sug-situacao" role="status"></p>
    <p>Espalha o jogo pela cartela. Não aumenta a chance de ganhar.</p></div>`;
  const $ = (s) => raiz.querySelector(s);

  function atualizar() {
    const q = estado.quadrantes;
    for (const b of raiz.querySelectorAll('.sug-opcao')) b.setAttribute('aria-pressed', String(Number(b.dataset.quantos) === estado.quantos));
    $('[data-sug="acionar"]').textContent = q ? 'Trocar sugestão' : 'Acionar sugestões';
    $('[data-sug="completar"]').hidden = $('[data-sug="apagar"]').hidden = $('.sug-quads').hidden = !q;
    if (!q) { $('.sug-quads').innerHTML = ''; $('.sug-situacao').textContent = ''; return; }
    const s = situacao(q, selecao());
    $('[data-sug="completar"]').disabled = !s.completa;
    $('.sug-quads').innerHTML = q.map(({ id }) => {
      const nome = `${MOLDURA[id[0]]}, ${ONDE[id[1] - 1]}`;
      const ok = s.ocupados.has(id);
      return `<li class="${id[0]}${ok ? ' ok' : ''}" title="${nome}" aria-label="${id}, ${nome}: ${ok ? 'com dezena' : 'sem dezena'}">${id}${ok ? ' ✓' : ''}</li>`;
    }).join('');
    $('.sug-situacao').textContent = s.texto;
  }

  async function pedir(rota, dados, aplicar) {
    if (ocupado) return;
    ocupado = true;
    const tela = () => JSON.stringify([selecao(), regras()]);
    const antes = tela();
    try {
      const r = await post(rota, { ...dados, dezenas: selecao(), ...regras() });
      // a pessoa mexeu na cartela ou nas regras, ou saiu da tela, enquanto o motor respondia
      if (tela() === antes && raiz.isConnected) aplicar(r);
    } catch (err) {
      avisar(err.message);
    } finally { ocupado = false; }
  }

  function acender(quadrantes) {
    estado.quadrantes = quadrantes;
    atualizar();
    // a animação de acender só toca agora, não a cada dezena que a pessoa marca
    surgindo = true;
    pintar();
    surgindo = false;
  }

  function acionar() {
    if (selecao().length >= 6) { avisar('O jogo já tem 6 dezenas: tire alguma ou limpe a cartela para receber sugestões.'); return; }
    pedir('/quadrantes/sugerir', { quantos: estado.quantos }, (r) => acender(r.quadrantes));
  }

  raiz.onclick = (ev) => {
    const opcao = ev.target.closest('[data-quantos]');
    if (opcao) {
      estado.quantos = Number(opcao.dataset.quantos);
      atualizar();
      if (estado.quadrantes) acionar();
      return;
    }
    const acao = ev.target.closest('[data-sug]')?.dataset.sug;
    if (acao === 'acionar') acionar();
    else if (acao === 'apagar') acender(null);
    else if (acao === 'completar') {
      pedir('/quadrantes/completar', { quadrantes: estado.quadrantes.map((q) => q.id) }, (r) => marcar(r.dezenas));
    }
  };
  atualizar();

  return {
    atualizar,
    acesa: () => !!estado.quadrantes,
    /** Classes da dezena na cartela: vazio se o quadrante dela está apagado. */
    classe: (n) => {
      const q = estado.quadrantes?.find((x) => x.dezenas.includes(n));
      return q ? `quad-aceso quad-aceso-${q.id[0]}${surgindo ? ' surge' : ''}` : '';
    },
  };
}
