/* =====================================================================
   Mega-Sena — front-end

   Sem framework nem build: o servidor é local e a superfície é pequena.
   Estado central em `estado`, render por função pura sobre innerHTML.
   ===================================================================== */

'use strict';

const estado = {
  matriz: [],            // metadados das 60 dezenas, vindos de /api/matriz
  frequencia: null,      // { ano, sorteios, ... } que define ▲ top 10 / ▼ bottom 10
  selecionadas: new Set(),
  regraOpcional: null,   // null = só as regras pétreas; igual ao que #s-regra traz marcado
  imparesExato: null,    // regra 10; null = livre
  primosExato: null,     // regra 10; null = livre
  ultimaAnalise: null,
  ultimaBusca: null,
  salvosMarcados: new Set(), // ids marcados na aba Salvos para excluir juntos
  status: null,
  ultimoConcurso: null,  // { numero, data, dezenas: Set } do banco SQL
  pesquisado: null,      // concurso achado na pesquisa: { numero, data, dezenas }
  plotado: null,         // concurso desenhado na cartela; não mexe na seleção
  pedidoConcurso: 0,
  extremos: new Set(),   // listas da Análise ligadas na cartela: 'mais', 'menos', 'atraso'
  pedidoJaSorteado: 0,   // descarta respostas de seleções antigas
  pedidoPerfil: 0,
  sugestoes: null,       // painel dos quadrantes acesos (/app/sugestao.js)
  exclusao: null,        // dezenas riscadas pela pessoa (/app/exclusao.js)
  bloqueadas: new Map(), // dezena -> concurso que ela fecharia (sena repetida)
  ocupado: false,
};

const $  = (s, raiz = document) => raiz.querySelector(s);
const $$ = (s, raiz = document) => [...raiz.querySelectorAll(s)];

const fmt      = n => (n ?? 0).toLocaleString('pt-BR');
const fmtDec   = (n, c = 2) => (n ?? 0).toLocaleString('pt-BR', { minimumFractionDigits: c, maximumFractionDigits: c });
const fmtPct   = (n, c = 3) => `${fmtDec((n ?? 0) * 100, c)}%`;
const dd       = n => String(n).padStart(2, '0');
const escapar  = t => String(t ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/* ------------------------------------------------------------------ rede */
async function api(rota, opcoes = {}) {
  const resposta = await fetch(`/api${rota}`, {
    headers: { 'Content-Type': 'application/json' },
    ...opcoes,
  });
  let corpo;
  try { corpo = await resposta.json(); } catch { corpo = null; }

  if (!resposta.ok) {
    const detalhe = corpo?.detail;
    throw new Error(
      typeof detalhe === 'string' ? detalhe
        : Array.isArray(detalhe) ? detalhe.map(d => d.msg).join('; ')
          : `Erro ${resposta.status}`
    );
  }
  return corpo;
}

const post = (rota, dados) => api(rota, { method: 'POST', body: JSON.stringify(dados) });
const del  = rota => api(rota, { method: 'DELETE' });

/* --------------------------------------------------------------- torradas */
function torrada(mensagem, tipo = 'ok') {
  const el = document.createElement('div');
  el.className = `torrada ${tipo}`;
  el.textContent = mensagem;
  $('#torradas').appendChild(el);
  setTimeout(() => {
    el.style.transition = 'opacity .25s, transform .25s';
    el.style.opacity = '0';
    el.style.transform = 'translateX(18px)';
    setTimeout(() => el.remove(), 250);
  }, 4200);
}

/* Executa uma ação assíncrona travando o botão e mostrando spinner. */
async function comCarregamento(botao, acao) {
  if (estado.ocupado) { torrada('Já existe um cálculo em andamento.', 'aviso'); return; }
  estado.ocupado = true;

  const original = botao?.innerHTML;
  if (botao) { botao.disabled = true; botao.innerHTML = '<span class="carregando"></span> calculando…'; }

  try {
    return await acao();
  } catch (erro) {
    torrada(erro.message, 'erro');
    return null;
  } finally {
    estado.ocupado = false;
    if (botao) { botao.disabled = false; botao.innerHTML = original; }
  }
}

/* ================================================================ CARTELA */
function classeDezena(n) {
  const info = estado.matriz[n - 1];
  if (!info) return 'impar';
  return info.primo ? 'primo' : info.par ? 'par' : 'impar';
}

/* Moldura = borda da cartela 10x6 (primeira e última linha, primeira e
   última coluna): 28 dezenas. Centro = as 32 restantes. */
const naMoldura = n => n <= 10 || n >= 51 || n % 10 === 0 || n % 10 === 1;

const anoFreq = () => estado.frequencia?.ano ?? 'do ano';

function renderLegendaFrequencia() {
  const f = estado.frequencia;
  const alvo = $('#legenda-freq');
  if (!alvo) return;
  alvo.textContent = f?.sorteios
    ? `▲ top 10 · ▼ bottom 10 de ${f.ano} (${fmt(f.sorteios)} sorteios, até o ${fmt(f.concurso_final)})`
    : `▲ top 10 · ▼ bottom 10 de ${anoFreq()}`;
}

// traços da grade: eixos entre 5|6 e 30|31, retângulo da submatriz 4x8
// e, dentro dele, o retângulo central 2x6 (23 a 28 e 33 a 38)
const TRACOS = ['vertical', 'horizontal', 'sub', 'centro']
  .map(t => `<i class="traco traco-${t}" aria-hidden="true"></i>`).join('');

async function montarMatriz() {
  const dados = await api('/matriz');
  estado.matriz = dados.dezenas;
  estado.frequencia = dados.frequencia ?? null;
  renderLegendaFrequencia();

  const fichas = estado.matriz.map(d => {
    const linha = 7 - d.y;   // 1 no topo (dezenas 1..10)
    const coluna = d.x;      // 1 à esquerda
    const extras = [d.primo ? 'primo' : d.par ? 'par' : 'ímpar',
      naMoldura(d.n) ? 'moldura' : 'centro',
      `região ${d.regiao}`, `quadrante ${d.quadrante12}`,
      d.virada ? 'conjunto Virada' : '', d.top10 ? `top 10 de ${anoFreq()}` : '',
      d.bot10 ? `bottom 10 de ${anoFreq()}` : ''].filter(Boolean).join(', ');
    const marcas = [d.virada ? '★' : '', d.top10 ? '▲' : '', d.bot10 ? '▼' : ''].join('');
    return `<button class="dezena" data-n="${d.n}" type="button"
      style="grid-row:${linha};grid-column:${coluna}"
      title="Dezena ${dd(d.n)} — ${extras}"
      aria-pressed="false">${dd(d.n)}${marcas
        ? `<span class="marcador" aria-hidden="true">${marcas}</span>` : ''}</button>`;
  }).join('');

  $('#matriz').innerHTML = fichas + TRACOS;

}

async function carregarUltimoConcurso() {
  const r = await api('/ultimo-concurso').catch(() => null);
  const c = r?.concurso;
  estado.ultimoConcurso = c ? { ...c, dezenas: new Set(c.dezenas) } : null;

  $('#legenda-ultimo').textContent = c
    ? `saiu no concurso ${c.numero} (${c.data.split('-').reverse().join('/')})`
    : 'saiu no último concurso (banco vazio)';
  $('[data-est="rotulo-ultimo"]').textContent = c
    ? `saiu no último concurso (${c.numero})` : 'saiu no último concurso';

  $$('#matriz .dezena').forEach(botao => {
    botao.classList.toggle('ultimo', !!c && c.dezenas.includes(Number(botao.dataset.n)));
  });
  renderEstatisticasCartela();
}

function estatisticasCartela(nums) {
  const ultimo = estado.ultimoConcurso?.dezenas ?? new Set();
  const conta = f => nums.filter(f).length;
  const ocupados = new Set(nums.map(n => estado.matriz[n - 1]?.quadrante12)).size;
  return {
    total: nums.length,
    pares: conta(n => n % 2 === 0),
    impares: conta(n => n % 2 === 1),
    primos: conta(n => estado.matriz[n - 1]?.primo),
    moldura: conta(naMoldura),
    centro: conta(n => !naMoldura(n)),
    ultimo: conta(n => ultimo.has(n)),
    soma: nums.reduce((s, n) => s + n, 0),
    ocupados12: ocupados,
    vazios12: 12 - ocupados,
  };
}

/* Regra 14: 6 dezenas deixam de 6 a 9 quadrantes vazios; o 9 passa, mas é raro. */
const notaVazios = e => (e.total !== 6 || e.vazios12 < 9 ? ''
  : e.vazios12 === 9 ? ' (raro: 3% dos jogos)' : ' (fora da regra: o máximo é 9)');

function renderEstatisticasCartela() {
  const e = estatisticasCartela([...estado.selecionadas]);
  for (const [chave, valor] of Object.entries(e)) {
    const alvo = $(`[data-est="${chave}"]`);
    if (alvo) alvo.textContent = fmt(valor);
  }
  $('#nota-vazios').textContent = notaVazios(e);
  $('[data-est="rotulo"]').textContent =
    e.total <= 1 ? 'número selecionado' : 'números selecionados';
  renderPlotado();
}

/* ----------------------------------------- pesquisar concurso e plotar */
async function pesquisarConcurso(evento) {
  evento.preventDefault();
  const pedido = ++estado.pedidoConcurso;
  const texto = $('#i-concurso').value.replace(/[.\s]/g, '');
  const numero = /^\d{1,5}$/.test(texto) ? Number(texto) : 0;
  let erro = numero ? '' : 'Digite o número do concurso, por exemplo 2954.';
  let achado = null;
  if (numero) {
    try {
      const resposta = await fetch(`/api/resultado?numero=${numero}`);
      if (resposta.ok) achado = await resposta.json();
      else if (resposta.status === 404) erro = concursoForaDoBanco(numero);
      else erro = `Não consegui pesquisar: erro ${resposta.status}.`;
    } catch { erro = 'Não consegui pesquisar: o servidor não respondeu.'; }
  }
  if (pedido !== estado.pedidoConcurso) return;   // já pesquisaram outro
  estado.pesquisado = achado && { ...achado, dezenas: [...achado.dezenas].sort((a, b) => a - b) };
  renderPesquisado(erro);
}

function concursoForaDoBanco(numero) {
  const ultimo = estado.ultimoConcurso?.numero;
  return ultimo && numero > ultimo
    ? `O concurso ${fmt(numero)} não está no banco, que vai até o ${fmt(ultimo)}.`
    : `O concurso ${fmt(numero)} não está no banco.`;
}

function renderPesquisado(erro = '') {
  const c = estado.pesquisado;
  if (!c) {
    $('#res-concurso').innerHTML = erro ? `<p class="erro">${escapar(erro)}</p>` : '';
    return;
  }
  const e = estatisticasCartela(c.dezenas);
  $('#res-concurso').innerHTML = `<div class="achado">
    <p><b>Concurso ${fmt(c.numero)}</b> · ${escapar(dataBR(c.data))}</p>
    <div class="jogo">${c.dezenas.map(n => `<span class="bola ${classeDezena(n)}">${dd(n)}</span>`).join('')}</div>
    <p>par: ${e.pares}, ímpar: ${e.impares}, primos: ${e.primos}, moldura: ${e.moldura}, centro: ${e.centro}, soma: ${e.soma}, quadrantes vazios: ${e.vazios12}</p>
    ${estado.plotado?.numero === c.numero ? ''
      : '<button class="botao botao-primario" type="button" data-plotar>Plotar na cartela</button>'}
  </div>`;
}

function plotarConcurso(concurso) {
  estado.plotado = concurso;
  $$('#matriz .dezena').forEach(botao => {
    const n = Number(botao.dataset.n);
    const plotada = !!concurso?.dezenas.includes(n);
    botao.classList.toggle('plotada', plotada);
    if (plotada) botao.setAttribute('aria-description', `saiu no concurso ${concurso.numero}`);
    else botao.removeAttribute('aria-description');
  });
  renderPesquisado();
  renderPlotado();
}

/* Linha do concurso plotado: quantas dezenas da seleção saíram nele. */
function renderPlotado() {
  const c = estado.plotado;
  const legenda = $('#legenda-plotado');
  legenda.hidden = !c;
  if (!c) { $('#plotado').innerHTML = ''; return; }
  legenda.lastElementChild.textContent = `saiu no concurso ${c.numero} (plotado)`;
  const acertos = c.dezenas.filter(n => estado.selecionadas.has(n)).length;
  $('#plotado').innerHTML = `<div class="plotado-linha">
    <p><b>Concurso ${fmt(c.numero)} na cartela</b>${estado.selecionadas.size
      ? ` · ${acertos} ${acertos === 1 ? 'dezena sua saiu' : 'dezenas suas saíram'} nele` : ''}</p>
    <button class="botao botao-sutil" type="button" data-tirar>Tirar da cartela</button></div>`;
}

function alternarDezena(n) {
  if (estado.exclusao?.tocar(n)) return;
  if (!estado.selecionadas.has(n) && estado.bloqueadas.has(n)) {
    const c = estado.bloqueadas.get(n);
    torrada(`A dezena ${dd(n)} fecharia o concurso ${fmt(c.numero)} (${c.ano}). ` +
      'Das duas dezenas que faltavam, só uma pode entrar.', 'aviso');
    const botao = $(`#matriz .dezena[data-n="${n}"]`);
    botao?.classList.remove('negada');
    void botao?.offsetWidth;          // reinicia a animação de "negado"
    botao?.classList.add('negada');
    return;
  }
  estado.selecionadas.has(n) ? estado.selecionadas.delete(n) : estado.selecionadas.add(n);
  renderSelecao();
}

function pintarSelecao() {
  $$('#matriz .dezena').forEach(botao => {
    const n = Number(botao.dataset.n);
    const sel = estado.selecionadas.has(n);
    botao.classList.remove('primo', 'par', 'impar');
    botao.classList.toggle('sel', sel);
    if (sel) botao.classList.add(classeDezena(n));
    botao.setAttribute('aria-pressed', String(sel));
  });
  estado.sugestoes?.atualizar();
  renderEstatisticasCartela();
}

function renderSelecao() {
  estado.exclusao?.conferir();
  const nums = [...estado.selecionadas].sort((a, b) => a - b);
  pintarSelecao();

  $('#jogo-selecionado').innerHTML = nums
    .map(n => `<span class="bola ${classeDezena(n)}">${dd(n)}</span>`).join('');

  $('#txt-selecao').textContent = nums.length === 0
    ? 'Nenhuma dezena selecionada.'
    : `${nums.length} dezena${nums.length > 1 ? 's' : ''} selecionada${nums.length > 1 ? 's' : ''}` +
      (nums.length === 6 ? ' — pronto para validar.' : nums.length < 6
        ? ` — faltam ${6 - nums.length} para um jogo.`
        : ' — use Desdobrar para ver todas as apostas e o custo, ou Buscar para filtrar.');

  $('#b-validar').disabled = nums.length !== 6;
  $('#b-salvar-jogo').disabled = true;
  $('#i-pool').value = nums.map(dd).join(' ');
  $('#i-desdobrar').value = nums.map(dd).join(' ');
  atualizarDicaPool();

  if (nums.length !== 6) $('#res-validacao').innerHTML = '';
  verificarJaSorteado(nums);
  mostrarPerfil(nums);
}

/* ============================================== SUGESTÕES DE QUADRANTES */
/* O painel é o mesmo do app do celular; aqui só se liga à cartela do site. */
async function ligarSugestoes() {
  const { criarSugestoes } = await import('/app/sugestao.js');
  estado.sugestoes = criarSugestoes({
    raiz: $('#sugestoes'),
    estado: {},
    post,
    selecao: () => [...estado.selecionadas].sort((a, b) => a - b),
    marcar: dezenas => { estado.selecionadas = new Set(dezenas); renderSelecao(); },
    regras: () => ({ ...paramsRegras(), excluir: excluidas() }),
    pintar: () => {
      $('#matriz').classList.toggle('com-luz', estado.sugestoes.acesa());
      $$('#matriz .dezena').forEach(botao => {
        botao.classList.remove('quad-aceso', 'quad-aceso-E', 'quad-aceso-I', 'quad-aceso-M', 'surge');
        const dica = estado.sugestoes.classe(Number(botao.dataset.n));
        if (dica) botao.classList.add(...dica.split(' '));
      });
    },
    avisar: texto => torrada(texto, 'aviso'),
    botao: { principal: 'botao botao-primario', neutro: 'botao botao-neutro' },
  });
}

/* ===================================================== EXCLUIR DEZENAS */
const excluidas = () => estado.exclusao?.lista() ?? [];

async function ligarExclusao() {
  const { criarExclusao } = await import('/app/exclusao.js');
  const pintar = () => {
    $('#matriz').classList.toggle('excluindo', estado.exclusao.ativo());
    $$('#matriz .dezena').forEach(botao => {
      const fora = estado.exclusao.tem(Number(botao.dataset.n));
      botao.classList.toggle('excluida', fora);
      if (fora) botao.setAttribute('aria-label', `${botao.dataset.n}, excluída`);
      else botao.removeAttribute('aria-label');
    });
  };
  estado.exclusao = criarExclusao({
    raiz: $('#exclusao'),
    selecao: () => [...estado.selecionadas].sort((a, b) => a - b),
    marcar: dezenas => { estado.selecionadas = new Set(dezenas); renderSelecao(); },
    pintar,
    sortear: sortearSeis,
    avisar: texto => torrada(texto, 'aviso'),
    botao: { principal: 'botao botao-primario', neutro: 'botao botao-neutro' },
  });
  pintar();
}

/* ======================================================= JÁ SORTEADO? */
const dataBR = iso => String(iso).split('-').reverse().join('/');

function marcarPiscando(completas, parciais) {
  $$('#matriz .dezena').forEach(botao => {
    const n = Number(botao.dataset.n);
    botao.classList.toggle('ja-saiu', completas.has(n));
    botao.classList.toggle('quase-saiu', !completas.has(n) && parciais.has(n));
  });
}

function marcarRestritas(restritas, bloqueadas) {
  $$('#matriz .dezena').forEach(botao => {
    const n = Number(botao.dataset.n);
    const bloq = bloqueadas.has(n);
    botao.classList.toggle('bloqueada', bloq);
    botao.classList.toggle('restrita', !bloq && restritas.has(n));
    botao.setAttribute('aria-disabled', String(bloq));
  });
}

function limparJaSorteado() {
  marcarPiscando(new Set(), new Set());
  estado.bloqueadas = new Map();
  marcarRestritas(new Set(), new Set());
  $('#alerta-sorteado').innerHTML = '';
}

async function verificarJaSorteado(nums) {
  const pedido = ++estado.pedidoJaSorteado;
  if (nums.length < 4) { limparJaSorteado(); return; }
  const r = await api('/ja-sorteado', {
    method: 'POST', body: JSON.stringify({ dezenas: nums }),
  }).catch(() => null);
  if (pedido !== estado.pedidoJaSorteado) return;   // a seleção mudou no meio
  if (!r || !r.total_concursos) { limparJaSorteado(); return; }
  renderJaSorteado(r);
}

function renderJaSorteado(r) {
  // a sequência inteira pisca; sem sena, pulsa a melhor faixa (quina, senão quadra)
  const completas = new Set(r.completos.flatMap(c => c.acertos));
  const melhor = r.parciais.length ? r.parciais[0].acertos.length : 0;
  const parciais = new Set(r.parciais
    .filter(c => c.acertos.length === melhor).flatMap(c => c.acertos));
  marcarPiscando(completas, parciais);

  // dezenas que fecham quadra/quina antiga: no máximo uma das duas que faltavam
  const restritas = r.restritas ?? [];
  estado.bloqueadas = new Map();
  for (const c of restritas) {
    if (c.faixa === 'quina') c.faltam.forEach(n => estado.bloqueadas.set(n, c));
  }
  marcarRestritas(new Set(restritas.flatMap(c => c.faltam)), new Set(estado.bloqueadas.keys()));

  const bolas = c => c.dezenas.map(n =>
    `<span class="bola sm ${c.acertos.includes(n) ? classeDezena(n) : 'apagada'}">${dd(n)}</span>`).join('');
  const faltam = c => {
    if (!c.faltam?.length) return '';
    if (c.faltam.length === 1) {
      return `<span class="faltam bloq">⛔ ${dd(c.faltam[0])} bloqueada</span>`;
    }
    return `<span class="faltam">faltam ${c.faltam.map(dd).join(' e ')}: no máximo uma</span>`;
  };
  const linha = c => `<li><b>Concurso ${fmt(c.numero)}</b> · ${dataBR(c.data)}
    <span class="ano-sorteio">${c.ano}</span> <span class="jogo">${bolas(c)}</span> ${faltam(c)}</li>`;

  let html = '';
  if (r.completos.length) {
    const unico = r.completos.length === 1;
    html += `<div class="alerta-sorteado alerta-sena" role="alert">
      <p class="alerta-titulo">⚠ ${unico ? 'Esta sequência inteira já foi sorteada!'
        : `${r.completos.length} sequências da seleção já foram sorteadas!`}</p>
      <ul>${r.completos.map(linha).join('')}</ul>
      <p class="alerta-nota">A chance no próximo sorteio continua 1 em 50.063.860, igual à de
        qualquer jogo. Mas muita gente joga resultados antigos: se ganhar, a tendência é dividir o prêmio.</p>
    </div>`;
  }
  const { quina, quadra } = r.contagem;
  if (quina || quadra) {
    const faixas = [quina ? `${fmt(quina)} quina${quina > 1 ? 's' : ''}` : '',
      quadra ? `${fmt(quadra)} quadra${quadra > 1 ? 's' : ''}` : ''].filter(Boolean).join(' e ');
    const lista = r.parciais.slice(0, 5);
    html += `<details class="alerta-sorteado alerta-parcial"${r.completos.length ? '' : ' open'}>
      <summary>${quina + quadra === 1 ? 'Já saiu' : 'Já saíram'} ${faixas} com estas dezenas
        <span class="alerta-total">(em ${fmt(r.total_concursos)} concursos no banco)</span></summary>
      <ul>${lista.map(linha).join('')}</ul>
      ${quina + quadra > lista.length
        ? `<p class="alerta-nota">Mostrando ${lista.length} de ${fmt(quina + quadra)}, os de mais acertos primeiro.</p>` : ''}
    </details>`;
  }
  html += tabelaFrequenciaRestritas(r.frequencia, estado.bloqueadas);
  $('#alerta-sorteado').innerHTML = html;
}

const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];

/* Frequência das dezenas que faltam, no mês e no ano do último concurso:
   ajuda a decidir qual das duas manter. Só descreve o passado. */
function tabelaFrequenciaRestritas(freq, bloqueadas) {
  const ref = freq?.referencia;
  const linhas = freq?.dezenas ?? [];
  if (!ref || !linhas.length) return '';
  const [ano, mes] = ref.mes.split('-');
  const rotuloMes = `${MESES[Number(mes) - 1]}/${ano}`;
  const chave = d => [d.ano, d.mes, d.total];
  const comparar = (a, b) => {
    const [x, y] = [chave(a), chave(b)];
    for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return x[i] - y[i];
    return 0;
  };
  const ordenadas = [...linhas].sort((a, b) => comparar(b, a));
  const mais = ordenadas[0];
  const menos = ordenadas[ordenadas.length - 1];
  const variam = comparar(mais, menos) !== 0;
  const corpo = ordenadas.map(d => {
    const marca = !variam ? '' : d === mais ? '<span class="freq-mais">▲ mais saiu</span>'
      : d === menos ? '<span class="freq-menos">▼ menos saiu</span>' : '';
    const estadoDezena = bloqueadas.has(d.dezena) ? '<span class="faltam bloq">bloqueada</span>' : '';
    return `<tr><td><span class="bola sm ${classeDezena(d.dezena)}">${dd(d.dezena)}</span></td>
      <td class="num">${fmt(d.mes)}</td><td class="num">${fmt(d.ano)}</td>
      <td class="num">${fmt(d.total)}</td><td>${marca} ${estadoDezena}</td></tr>`;
  }).join('');
  return `<div class="alerta-sorteado alerta-frequencia">
    <p class="alerta-titulo-sm">Frequência das dezenas que fecham esses concursos</p>
    <table class="tabela-freq">
      <thead><tr><th>Dezena</th><th class="num">${rotuloMes} (${fmt(ref.sorteios_mes)} sorteios)</th>
        <th class="num">${ano} (${fmt(ref.sorteios_ano)})</th><th class="num">Desde o início</th><th></th></tr></thead>
      <tbody>${corpo}</tbody>
    </table>
    <p class="alerta-nota">Ordenado pelo ano, depois pelo mês. Frequência passada não muda a
      chance do próximo sorteio: cada dezena tem 6 em 60.</p>
  </div>`;
}

function lerPool() {
  return ($('#i-pool').value.match(/\d+/g) || [])
    .map(Number).filter(n => n >= 1 && n <= 60);
}

function atualizarDicaPool() {
  const pool = [...new Set(lerPool())];
  const dica = $('#dica-pool');
  if (pool.length === 0) { dica.textContent = 'Separe por espaço ou vírgula.'; return; }

  const combinacoes = pool.length >= 6 ? binomial(pool.length, 6) : 0;
  dica.textContent = pool.length < 6
    ? `${pool.length} dezenas — mínimo 6.`
    : pool.length > 20
      ? `${pool.length} dezenas — máximo 20.`
      : `${pool.length} dezenas → ${fmt(combinacoes)} combinações a avaliar.`;
}

function binomial(n, k) {
  let r = 1;
  for (let i = 0; i < k; i++) r = r * (n - i) / (i + 1);
  return Math.round(r);
}

/* ============================================================== VALIDAÇÃO */
/* O app escolhe: 6 dezenas ao acaso que passam nas regras marcadas e no perfil comum. */
async function sortearSeis(botao) {
  const excluir = excluidas();
  const r = await comCarregamento(botao, () => post('/gerar', { ...paramsRegras(), excluir }));
  if (!r) return;
  if (excluidas().join() !== excluir.join()) { torrada('As excluídas mudaram durante o sorteio. Sorteie de novo.', 'aviso'); return; }
  estado.selecionadas = new Set(r.dezenas);
  renderSelecao();
}

/* ------------------------------------------------------------ perfil comum */
// A conta é do motor (/api/perfil): quanto o jogo se parece com um sorteio qualquer.
const lerPerfil = jogos => post('/perfil', { jogos: jogos.map(dezenas => ({ dezenas })) });
const fmtFrequencia = p => (p < 0.0001 ? 'menos de 0,01%' : fmtPct(p, p < 0.01 ? 2 : 1));

async function mostrarPerfil(nums) {
  const alvo = $('#perfil-jogo');
  const pedido = ++estado.pedidoPerfil;
  if (nums.length !== 6) { alvo.innerHTML = ''; return; }
  const r = await lerPerfil([nums]).catch(() => null);
  if (pedido !== estado.pedidoPerfil) return;   // a seleção mudou no meio
  if (!r) { alvo.innerHTML = ''; return; }
  const [jogo] = r.jogos;
  alvo.innerHTML = `
    <div class="perfil-topo"><h3 class="secao-titulo">Perfil do jogo</h3>
      <span class="selo ${jogo.dentro ? 'ok' : 'fora'}">${jogo.dentro ? 'comum' : 'fora do comum'}</span></div>
    <div class="metricas">${jogo.itens.map(i => `
      <div class="metrica ${i.dentro ? '' : 'alerta'}"><div class="rotulo">${escapar(i.nome)}</div>
        <div class="valor">${i.qtd}</div>
        <div class="nota">${fmtFrequencia(i.chance)} dos sorteios<br>o comum é ${escapar(i.comum)}</div></div>`).join('')}
    </div>
    <p class="dica">${fmtDec(r.chance * 100, 0)} em cada 100 sorteios ficam no perfil comum. Estar nele não aumenta a chance de ganhar.</p>`;
}

/* Pergunta "Tem certeza?" quando algum jogo foge do perfil comum. Devolve true para salvar. */
async function podeSalvar(jogos) {
  const { jogos: perfis } = await lerPerfil(jogos);
  const fora = perfis.map((p, i) => ({ ...p, dezenas: jogos[i] })).filter(p => !p.dentro);
  if (!fora.length) return true;

  const caixa = document.createElement('dialog');
  caixa.className = 'pergunta';
  caixa.setAttribute('aria-labelledby', 'pergunta-t');
  const motivos = fora.length === 1 && jogos.length === 1
    ? `<p><b>${fora[0].dezenas.map(dd).join(' ')}</b> foge do perfil comum dos sorteios:</p>
       <ul>${fora[0].itens.filter(i => !i.dentro).map(i =>
    `<li><b>${escapar(i.nome)}: ${i.qtd}.</b> O comum é ${escapar(i.comum)}; ${i.qtd} sai em ${fmtFrequencia(i.chance)} dos sorteios.</li>`).join('')}</ul>`
    : `<p>${fora.length} de ${jogos.length} jogos ${fora.length === 1 ? 'foge' : 'fogem'} do perfil comum dos sorteios:</p>
       <ul>${fora.slice(0, 5).map(p => `<li><b>${p.dezenas.map(dd).join(' ')}</b></li>`).join('')}${fora.length > 5 ? `<li>e mais ${fora.length - 5}</li>` : ''}</ul>`;
  caixa.innerHTML = `<form method="dialog">
    <h2 class="cartao-titulo" id="pergunta-t">Tem certeza em salvar ${jogos.length === 1 ? 'o jogo' : 'os jogos'}?</h2>
    ${motivos}
    <p class="dica">A chance de ganhar é a mesma de qualquer outro jogo.</p>
    <div class="linha-botoes"><button class="botao botao-neutro" value="nao">Voltar</button>
      <button class="botao botao-verde" value="sim">Salvar assim</button></div></form>`;
  document.body.appendChild(caixa);
  return new Promise(resolve => {
    caixa.addEventListener('close', () => { caixa.remove(); resolve(caixa.returnValue === 'sim'); }, { once: true });
    caixa.showModal();
  });
}

async function validarJogo() {
  const dezenas = [...estado.selecionadas].sort((a, b) => a - b);
  const r = await comCarregamento($('#b-validar'), () => post('/validate', { dezenas, ...paramsRegras() }));
  if (!r) return;

  $('#res-validacao').innerHTML = r.ok
    ? `<div class="aviso ok">
         <strong>Jogo aprovado.</strong>
         <div class="metricas" style="margin-top:12px">
           <div class="metrica"><div class="rotulo">Score de análise</div><div class="valor">${fmtDec(r.score_analise, 3)}</div></div>
           <div class="metrica"><div class="rotulo">Score regional</div><div class="valor">${fmtDec(r.score_regional)}</div></div>
           <div class="metrica"><div class="rotulo">Padrão</div><div class="valor">${r.padrao.join('·')}</div>
             <div class="nota">ímpar puro · par puro · primo</div></div>
         </div>
         <p style="margin:12px 0 0">
           Frequência ${anoFreq()}: ${r.perfil.t10} no top 10, ${r.perfil.b10} no bottom 10.
           ${r.salvo ? '<br><em>Este jogo já está salvo.</em>' : ''}
         </p>
       </div>`
    : `<div class="aviso erro"><strong>Reprovado.</strong><br>${escapar(r.motivo)}</div>`;

  $('#b-salvar-jogo').disabled = !r.ok || r.salvo;
}

async function salvarJogoAtual() {
  const dezenas = [...estado.selecionadas].sort((a, b) => a - b);
  const r = await comCarregamento($('#b-salvar-jogo'), async () =>
    (await podeSalvar([dezenas])) && post('/jogos', { jogos: [dezenas], origem: 'web' }));
  if (!r) return;

  if (r.salvos) {
    torrada(`Jogo salvo. Total: ${r.total}.`);
    $('#b-salvar-jogo').disabled = true;
    carregarSalvos();
    carregarStatus();
  } else {
    torrada(r.recusados[0]?.motivo || 'Não foi possível salvar.', 'aviso');
  }
}

/* ================================================================= BUSCAS */
// Pétreas sempre valem; da lista opcional, no máximo uma vai para a API.
function paramsRegras() {
  const p = { regra_opcional: estado.regraOpcional, regra_bonus: estado.regraBonus };
  if (estado.regraOpcional === 'impares') {
    if (estado.imparesExato !== null) p.impares = estado.imparesExato;
    if (estado.primosExato !== null) p.primos = estado.primosExato;
    if (p.impares === undefined && p.primos === undefined) p.regra_opcional = null;
  }
  return p;
}

// Só na aba Buscar: em Jogar o perfil avisa, mas não reprova.
const paramsBusca = () => ({ ...paramsRegras(), perfil_comum: $('#c-perfil').checked });

function paramsPool() {
  const pool = [...new Set(lerPool())].sort((a, b) => a - b);
  if (pool.length < 6 || pool.length > 20) {
    torrada('Informe de 6 a 20 dezenas distintas.', 'erro');
    return null;
  }
  return {
    pool,
    top_k: Math.max(1, Math.min(100, Number($('#i-topk').value) || 15)),
    ...paramsBusca(),
    excluir_salvos: $('#c-excluir').checked,
  };
}

async function combinar() {
  const p = paramsPool();
  if (!p) return;
  const r = await comCarregamento($('#b-combinar'), () => post('/combine', p));
  if (r) { estado.ultimaBusca = r; renderBusca(r, `Enumeração de C(${p.pool.length}, 6)`); }
}

/* ============================================================== DESDOBRAR */
/* Todas as apostas de 6 das dezenas marcadas. A conta é do Python (/api/desdobrar). */
const reais = v => v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });

const linhasDesdobrar = r => r.jogos.map((nums, i) => `
  <tr><td class="num">${fmt(r.inicio + i + 1)}</td>
    <td><div class="jogo">${nums.map(n => `<span class="bola sm ${classeDezena(n)}">${dd(n)}</span>`).join('')}</div></td>
    <td><button class="botao botao-sutil" data-salvar="${nums.join(',')}">salvar</button></td></tr>`).join('');

async function desdobrar() {
  const dezenas = [...new Set(($('#i-desdobrar').value.match(/\d+/g) || []).map(Number))];
  if (dezenas.length < 7 || dezenas.length > 20 || dezenas.some(n => n < 1 || n > 60)) {
    torrada('Informe de 7 a 20 dezenas distintas, de 1 a 60.', 'erro');
    return;
  }
  const r = await comCarregamento($('#b-desdobrar'), () => post('/desdobrar', { dezenas }));
  if (!r) return;
  estado.desdobrado = { dezenas: r.dezenas, vistos: r.jogos.length, total: r.apostas };
  $('#res-desdobrar').innerHTML = `<div class="metricas">
      <div class="metrica destaque"><div class="rotulo">Apostas de 6</div><div class="valor">${fmt(r.apostas)}</div>
        <div class="nota">com ${r.dezenas.length} dezenas</div></div>
      <div class="metrica"><div class="rotulo">Custo</div><div class="valor">${r.custo === null ? '—' : reais(r.custo)}</div>
        <div class="nota">${r.preco === null ? 'sem o preço no banco' : `${reais(r.preco)} por aposta`}</div></div>
      <div class="metrica"><div class="rotulo">Chance de sena</div><div class="valor">1 em ${fmt(Math.round(r.um_em))}</div>
        <div class="nota">${fmt(r.apostas)} em ${fmt(r.combinacoes)}</div></div>
    </div>
    <p class="dica">Mais dezenas dão mais chance só porque são mais apostas pagas: custo e chance crescem na mesma
      proporção. Marcar as ${r.dezenas.length} num bilhete só custa e vale o mesmo que fazer as apostas uma a uma.</p>
    <h3 class="secao-titulo">Lista de apostas</h3>
    <div class="rolavel"><table><thead><tr><th>#</th><th>Dezenas</th><th></th></tr></thead>
      <tbody id="lista-desdobrar">${linhasDesdobrar(r)}</tbody></table></div>
    <p class="dica" id="txt-desdobrar"></p>
    <p class="dica">A lista mostra todas as apostas, sem filtro. Aqui no site, só dá para salvar as que passam nas regras fixas.</p>
    <div class="linha-botoes"><button class="botao botao-sutil" id="b-mais-desdobrar">Mostrar mais</button></div>`;
  contarDesdobrados();
}

function contarDesdobrados() {
  const { vistos, total } = estado.desdobrado;
  $('#txt-desdobrar').textContent = `Mostrando ${fmt(vistos)} de ${fmt(total)}.`;
  $('#b-mais-desdobrar').hidden = vistos >= total;
}

async function maisDesdobrados(botao) {
  const d = estado.desdobrado;
  const r = await comCarregamento(botao, () => post('/desdobrar', { dezenas: d.dezenas, inicio: d.vistos, quantos: 100 }));
  if (!r || d !== estado.desdobrado) return;   // desdobrou outras dezenas no meio
  $('#lista-desdobrar').insertAdjacentHTML('beforeend', linhasDesdobrar(r));
  d.vistos += r.jogos.length;
  contarDesdobrados();
}

async function simular() {
  const n = Math.max(1, Number($('#i-n').value) || 100000);
  const ano = Number($('#sel-ano-mc').value) || null;
  const r = await comCarregamento($('#b-simular'),
    () => post('/simulate', { n, top_k: 10, ...paramsBusca(), ...(ano ? { ano } : {}) }));
  if (r) {
    estado.ultimaBusca = r;
    renderBusca(r, `Monte Carlo de ${fmt(n)} jogos${ano ? ` com o peso de ${ano}` : ''}`);
  }
}

/* ------------------------------------------------- Monte Carlo por ano */
async function carregarAnosMC() {
  try {
    const r = await api('/por-ano');
    const sel = $('#sel-ano-mc');
    for (const ano of [...r.anos].reverse()) {
      const op = document.createElement('option');
      op.value = ano; op.textContent = `${ano}`;
      sel.appendChild(op);
    }
    estado.porAno = r;
  } catch { /* sem banco: fica só o sorteio uniforme */ }
}

async function mudarAnoMC() {
  const ano = Number($('#sel-ano-mc').value) || null;
  const caixa = $('#res-por-ano');
  if (!ano) { caixa.innerHTML = ''; return; }
  caixa.innerHTML = '<div class="dica">Calculando as frequências do ano…</div>';
  try {
    renderPorAno(await api(`/por-ano?ano=${ano}`));
  } catch (erro) {
    caixa.innerHTML = `<div class="aviso erro">${escapar(erro.message)}</div>`;
  }
}

/* Histograma das 60 frequências do ano com a Normal que o acaso produz:
   Binomial(n, 0,1) ≈ Normal(0,1·n, √(0,09·n)). */
function svgGaussiana(freqs, ajuste) {
  const L = 300, A = 110, m = 18;
  const min = Math.min(...freqs), max = Math.max(...freqs);
  const lo = Math.min(min, Math.floor(ajuste.media - 3 * ajuste.desvio_acaso));
  const hi = Math.max(max, Math.ceil(ajuste.media + 3 * ajuste.desvio_acaso));
  const cont = new Map();
  freqs.forEach(f => cont.set(f, (cont.get(f) || 0) + 1));
  const pdf = x => 60 * Math.exp(-0.5 * ((x - ajuste.media) / ajuste.desvio_acaso) ** 2)
    / (ajuste.desvio_acaso * Math.sqrt(2 * Math.PI));
  const topo = Math.max(...cont.values(), pdf(ajuste.media)) * 1.1;
  const X = x => m + (x - lo + 0.5) / (hi - lo + 1) * (L - 2 * m);
  const Y = y => A - m - y / topo * (A - 2 * m);
  const larg = (L - 2 * m) / (hi - lo + 1) - 1;
  const barras = [...cont].map(([f, c]) =>
    `<rect x="${X(f) - larg / 2}" y="${Y(c)}" width="${larg}" height="${Y(0) - Y(c)}"
       fill="var(--azul)" opacity=".55"><title>${c} dezena(s) saíram ${f} vezes</title></rect>`).join('');
  let curva = '';
  for (let x = lo; x <= hi; x += (hi - lo) / 80) curva += `${curva ? 'L' : 'M'}${X(x).toFixed(1)},${Y(pdf(x)).toFixed(1)}`;
  return `<svg viewBox="0 0 ${L} ${A}" width="100%" role="img"
      aria-label="Histograma das frequências do ano com a curva normal do acaso">
    ${barras}<path d="${curva}" fill="none" stroke="var(--vermelho)" stroke-width="2"/>
    <line x1="${m}" x2="${L - m}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--borda)"/>
    <text x="${m}" y="${A - 3}" font-size="10" fill="var(--tinta-suave)">${lo}</text>
    <text x="${L - m}" y="${A - 3}" font-size="10" text-anchor="end" fill="var(--tinta-suave)">${hi} vezes</text>
  </svg>`;
}

function renderPorAno(r) {
  const aj = r.ajuste, ln = r.linhas, v = r.validacao;
  const parAno = v.pares.find(p => p.ano_pesos === r.ano);
  const linhas = ln.linhas.map((l, i) => `<div class="linha-ano">
      <span class="pos">${i + 1}º</span>
      <span class="faixa">${l.faixa}</span>
      <span class="vezes" title="esperado ${fmtDec(l.esperado, 0)} (z ${fmtDec(l.z, 2)})">${fmt(l.vezes)}x</span>
      <span class="bolas">${l.dezenas.slice(0, 3).map(d =>
        `<span class="bola sm ${classeDezena(d.dezena)}" title="${d.vezes} vezes">${dd(d.dezena)}</span>`).join('')}</span>
    </div>`).join('');
  $('#res-por-ano').innerHTML = `<div class="caixa-ano">
    <div class="dica"><strong>${r.ano}</strong> · ${fmt(r.concursos)} concursos · cada dezena saiu em média
      ${fmtDec(aj.media, 1)} vezes</div>
    ${svgGaussiana(r.frequencias, aj)}
    <div class="dica">Barras: quantas dezenas saíram tantas vezes. Curva vermelha: o que o acaso produz.
      Desvio observado ${fmtDec(aj.desvio, 2)} contra ${fmtDec(aj.desvio_acaso, 2)} do acaso
      ${seloDecisao(aj.p_dispersao < 0.05, 'fora do acaso', 'dentro do acaso')}</div>
    <h4 class="sub-ano">5 linhas da cartela que mais saíram</h4>
    ${linhas}
    <div class="dica">Cada linha espera ${fmtDec(ln.todas[0].esperado, 0)} dezenas no ano.
      Diferença entre as linhas: p = ${fmtP(ln.p_valor)} ${seloDecisao(ln.p_valor < 0.05)}</div>
    <div class="aviso">Os pesos de um ano <strong>não</strong> acertam mais no ano seguinte do que o sorteio
      uniforme: em ${fmt(v.concursos_testados)} concursos o ganho foi de ${fmtDec(v.ganho_por_jogo, 4)}
      dezena por jogo (p = ${fmtP(v.p_valor)}).${parAno
        ? ` Os pesos de ${r.ano} em ${parAno.ano_teste}: ${fmtDec(parAno.acertos_esperados, 3)} acertos por jogo contra 0,600 do acaso.`
        : ''}
      A forma de sino é justamente o que o acaso gera.</div>
  </div>`;
}

async function diagnosticar() {
  const p = paramsPool();
  if (!p) return;
  const r = await comCarregamento($('#b-diagnosticar'), () => post('/diagnose', { ...p, top_k: 10 }));
  if (r) { estado.ultimaBusca = r; renderDiagnostico(r); }
}

function renderMetricasBusca(r) {
  const ic = r.ic95_inferior !== undefined
    ? `<div class="metrica"><div class="rotulo">IC 95% da taxa</div>
         <div class="valor" style="font-size:17px">${fmtPct(r.ic95_inferior, 2)} – ${fmtPct(r.ic95_superior, 2)}</div>
         <div class="nota">Wilson${r.ic95_clopper_pearson
           ? ` · exato ${fmtPct(r.ic95_clopper_pearson[0], 2)} – ${fmtPct(r.ic95_clopper_pearson[1], 2)}`
           : ''}</div></div>`
    : '';

  return `<div class="metricas">
    <div class="metrica"><div class="rotulo">Avaliados</div><div class="valor">${fmt(r.avaliados)}</div></div>
    <div class="metrica destaque"><div class="rotulo">Aprovados</div><div class="valor">${fmt(r.aprovados)}</div>
      <div class="nota">${fmtPct(r.taxa_aprovacao)} do total</div></div>
    <div class="metrica"><div class="rotulo">Tempo</div><div class="valor">${fmtDec(r.segundos, 3)}s</div>
      <div class="nota">motor ${escapar(r.backend)}</div></div>
    ${ic}
  </div>`;
}

function tabelaJogos(jogos, idTabela) {
  if (!jogos.length) {
    return '<div class="vazio"><span class="icone">∅</span>Nenhum jogo aprovado com estes parâmetros.</div>';
  }

  const linhas = jogos.map((j, i) => `
    <tr>
      <td class="num">${i + 1}</td>
      <td><div class="jogo">${j.numeros.map(n => `<span class="bola sm ${classeDezena(n)}">${dd(n)}</span>`).join('')}${j.ineditas_virada.length
        ? `<span class="selo virada" style="margin:0" title="nunca saiu na Mega da Virada">★ ${j.ineditas_virada.map(dd).join(' ')}</span>` : ''}</div></td>
      <td class="num">${fmtDec(j.score_analise, 3)}</td>
      <td class="num">${fmtDec(j.score_regional)}</td>
      <td class="num">${j.perfil.t10}/${j.perfil.b10}</td>
      <td>${j.salvo
        ? '<span class="selo ok">salvo</span>'
        : `<button class="botao botao-sutil" data-salvar="${j.numeros.join(',')}">salvar</button>`}</td>
    </tr>`).join('');

  return `<div class="rolavel"><table id="${idTabela}">
    <thead><tr>
      <th>#</th><th>Dezenas</th><th>Score</th><th>Regional</th>
      <th title="quantas do top 10 / bottom 10 de frequência">T10/B10</th><th></th>
    </tr></thead>
    <tbody>${linhas}</tbody>
  </table></div>
  <div class="linha-botoes" style="margin-top:14px">
    <button class="botao botao-verde" id="b-salvar-todos">Salvar todos os ${jogos.length}</button>
  </div>`;
}

function renderBusca(r, titulo) {
  $('#txt-resultado-sub').textContent = `${titulo} — motor ${r.backend}.`;
  $('#res-busca').innerHTML = renderMetricasBusca(r) +
    '<h3 class="secao-titulo">Melhores jogos</h3>' + tabelaJogos(r.top, 'tab-busca');
  ligarBotoesSalvar(r.top);
}

function renderDiagnostico(r) {
  $('#txt-resultado-sub').textContent = `Diagnóstico do conjunto — motor ${r.backend}.`;

  const inuteis = r.numeros_inuteis.length
    ? `<div class="aviso"><strong>${r.numeros_inuteis.length} dezena(s) nunca aparecem em jogo válido:</strong>
         <div class="jogo" style="margin-top:9px">
           ${r.numeros_inuteis.map(n => `<span class="bola sm" style="background:var(--tinta)">${dd(n)}</span>`).join('')}
         </div>
       </div>`
    : '<div class="aviso ok">Todas as dezenas do conjunto participam de ao menos um jogo válido.</div>';

  const motivos = r.motivos.length
    ? `<table><thead><tr><th>Regra que barrou</th><th class="num">Combinações</th><th style="width:34%"></th></tr></thead>
       <tbody>${r.motivos.slice(0, 10).map(m => `
         <tr><td>${escapar(m.motivo)}</td><td class="num">${fmt(m.quantidade)}</td>
         <td><div class="barra" style="width:${(m.quantidade / r.motivos[0].quantidade * 100).toFixed(1)}%"></div></td></tr>`).join('')}
       </tbody></table>`
    : '';

  $('#res-busca').innerHTML = renderMetricasBusca(r) + inuteis +
    '<h3 class="secao-titulo">Por que as combinações foram reprovadas</h3>' + motivos +
    '<h3 class="secao-titulo">Sugestões</h3>' +
    `<div class="aviso info">${r.sugestoes.map(escapar).join('<br>')}</div>` +
    '<h3 class="secao-titulo">Melhores jogos válidos</h3>' + tabelaJogos(r.top, 'tab-diag');

  ligarBotoesSalvar(r.top);
  pintarMatriz({ inuteis: r.numeros_inuteis, vistos: r.numeros_vistos });
}

function pintarMatriz({ inuteis = [], vistos = [], quentes = [], frias = [] }) {
  const cInut = new Set(inuteis), cVis = new Set(vistos);
  const cQ = new Set(quentes), cF = new Set(frias);

  $$('#matriz .dezena').forEach(botao => {
    const n = Number(botao.dataset.n);
    botao.classList.toggle('inutil', cInut.has(n));
    botao.classList.toggle('vista', cVis.has(n) && !cInut.has(n));
    botao.classList.toggle('quente', cQ.has(n));
    botao.classList.toggle('fria', cF.has(n));
  });
}

async function salvarUm(botao, origem) {
  const dezenas = botao.dataset.salvar.split(',').map(Number);
  const r = await podeSalvar([dezenas])
    .then(sim => sim && post('/jogos', { jogos: [dezenas], origem }))
    .catch(e => { torrada(e.message, 'erro'); return null; });
  if (!r) return;
  if (r.salvos) {
    botao.outerHTML = '<span class="selo ok">salvo</span>';
    torrada(`Jogo salvo. Total: ${r.total}.`);
    carregarSalvos(); carregarStatus();
  } else {
    torrada(r.recusados[0]?.motivo || 'Não salvo.', 'aviso');
  }
}

function ligarBotoesSalvar(jogos) {
  $$('#res-busca [data-salvar]').forEach(botao => {
    botao.addEventListener('click', () => salvarUm(botao, 'web-busca'));
  });

  const todos = $('#b-salvar-todos');
  if (todos) {
    todos.addEventListener('click', () => comCarregamento(todos, async () => {
      const lista = jogos.map(j => j.numeros);
      if (!(await podeSalvar(lista))) return;
      const r = await post('/jogos', { jogos: lista, origem: 'web-lote' });
      torrada(`${r.salvos} novo(s) salvo(s); ${r.recusados.length} já existiam. Total: ${r.total}.`);
      carregarSalvos(); carregarStatus();
      if (estado.ultimaBusca) {
        estado.ultimaBusca.top.forEach(j => { j.salvo = true; });
        $$('#res-busca [data-salvar]').forEach(b => { b.outerHTML = '<span class="selo ok">salvo</span>'; });
      }
    }));
  }
}

/* ================================================================ ANÁLISE */
/* Condição de contorno da análise: ano civil ou intervalo de datas. */
function parametrosPeriodo() {
  const escolha = $('#sel-ano-analise').value;
  if (!escolha) return '';
  if (escolha === 'personalizado') {
    const de = $('#data-inicial-analise').value;
    const ate = $('#data-final-analise').value;
    return (de ? `&data_inicial=${de}` : '') + (ate ? `&data_final=${ate}` : '');
  }
  return `&ano=${encodeURIComponent(escolha)}`;
}

function preencherAnos(historico) {
  const sel = $('#sel-ano-analise');
  const atual = sel.value;
  const anos = (historico?.anos || []).slice().reverse();
  sel.innerHTML = '<option value="">Todos os anos</option>'
    + anos.map(a => `<option value="${a.ano}">${a.ano} (${fmt(a.sorteios)} sorteios)</option>`).join('')
    + '<option value="personalizado">Período personalizado…</option>';
  if ([...sel.options].some(o => o.value === atual)) sel.value = atual;
  mostrarDatas();
}

function mostrarDatas() {
  const personalizado = $('#sel-ano-analise').value === 'personalizado';
  $('#campo-datas').hidden = !personalizado;
  $('#campo-datas-fim').hidden = !personalizado;
}

/* Dezenas que nunca saíram na Mega da Virada, lidas das edições do banco. */
async function carregarVirada() {
  const alvo = $('#res-virada');
  try {
    const r = await api('/virada');
    const eds = r.edicoes;
    const ult = eds[eds.length - 1];
    alvo.innerHTML = `
      <p class="cartao-sub">${eds.length} edições, de ${eds[0].ano} a ${ult.ano} (concursos ${fmt(eds[0].concurso)} a ${fmt(ult.concurso)}).</p>
      ${r.ineditas.length
        ? `<div class="jogo">${r.ineditas.map(n => `<span class="bola ${classeDezena(n)}">${dd(n)}</span>`).join('')}</div>`
        : '<div class="aviso ok">Todas as 60 dezenas já saíram na Virada.</div>'}
      <p class="dica" style="margin-top:12px">${r.ineditas.length} dezenas inéditas; em ${eds.length} sorteios honestos o acaso
        deixaria cerca de ${fmtDec(r.ineditas_esperadas, 0)} de fora.${r.ineditas.length
        ? ` Elas não estão "devendo": a chance de sair ao menos uma na próxima Virada é ${fmtPct(r.chance_sair_alguma, 0)},
          a mesma de quaisquer outras ${r.ineditas.length} dezenas.` : ''}</p>
      <details><summary class="dica" style="cursor:pointer">Ver as ${eds.length} edições</summary>
        <div class="rolavel"><table><thead><tr><th>Virada</th><th class="num">Concurso</th><th>Dezenas</th></tr></thead>
        <tbody>${[...eds].reverse().map(d => `<tr><td>${d.ano}</td><td class="num">${fmt(d.concurso)}</td>
          <td><div class="jogo">${d.dezenas.map(n => `<span class="bola sm ${classeDezena(n)}">${dd(n)}</span>`).join('')}</div></td></tr>`).join('')}
        </tbody></table></div></details>`;
  } catch (erro) {
    alvo.innerHTML = `<div class="aviso">${escapar(erro.message)}</div>`;
  }
}

/* Trocar o ano já refaz a análise; no período personalizado faltam as datas, então espera o botão. */
async function trocarAnoAnalise() {
  mostrarDatas();
  const sel = $('#sel-ano-analise');
  if (sel.value === 'personalizado') return;
  sel.disabled = true;   // sem trocar de novo no meio do cálculo
  await analisar('historico', $('#b-analisar-historico'));
  if (sel.value) passarPor(sel.value);   // o grafo acompanha o ano escolhido
  sel.disabled = false;
  sel.focus({ preventScroll: true });
}

async function analisar(fonte, botao) {
  const periodo = fonte === 'historico' ? parametrosPeriodo() : '';
  const r = await comCarregamento(botao, () => api(`/analyze?fonte=${fonte}&usar_r=true${periodo}`));
  if (!r) return;
  estado.ultimaAnalise = r;
  renderAnalise(r);
}

/* ------------------------------ extremos observados, plotados na cartela */
/* Uma dezena pode estar em duas listas (pouco sorteada e atrasada), então o
   atraso é um anel e convive com a cor de mais ou menos sorteada. */
const vezes = n => `${fmt(n)} ${n === 1 ? 'vez' : 'vezes'}`;
const semSair = n => n ? `${fmt(n)} ${n === 1 ? 'sorteio' : 'sorteios'} sem sair` : 'saiu no último sorteio';
const EXTREMOS = [
  { id: 'mais', titulo: 'Mais sorteadas', legenda: '▲ mais sorteada', vazio: 'nenhuma acima de +1σ',
    itens: r => r.quentes, dica: vezes },
  { id: 'menos', titulo: 'Menos sorteadas', legenda: '▼ menos sorteada', vazio: 'nenhuma abaixo de −1σ',
    itens: r => r.frios, dica: vezes },
  { id: 'atraso', titulo: 'Maiores atrasos', legenda: 'maior atraso', vazio: 'nenhum atraso',
    itens: r => r.atrasos.slice().sort((a, b) => b.qtd - a.qtd), dica: semSair },
];
const listaExtremo = (x, r) => x.itens(r).slice(0, 12);

function extremosNaCartela(r) {
  const listas = EXTREMOS.map(x => {
    const itens = listaExtremo(x, r);
    return `<div class="extremo-topo"><h3 class="secao-titulo">${x.titulo}</h3>
        <button class="botao botao-neutro botao-plotar" type="button" data-extremo="${x.id}" aria-pressed="false"
          aria-label="Plotar ${x.titulo.toLowerCase()} na cartela" ${itens.length ? '' : 'disabled'}><i
          class="ponto ponto-${x.id}" aria-hidden="true"></i>Plotar</button></div>
      <div class="jogo">${itens.map(i =>
        `<span class="bola sm ${classeDezena(i.n)}" title="${x.dica(i.qtd)}">${dd(i.n)}</span>`).join('')
        || `<em>${x.vazio}</em>`}</div>`;
  }).join('');
  const fichas = estado.matriz.map(d => `<button class="dezena" type="button" data-n="${d.n}"
    style="grid-row:${7 - d.y};grid-column:${d.x}">${dd(d.n)}<span class="marcador" aria-hidden="true"></span></button>`).join('');

  return `${listas}
    <div class="matriz-envolucro extremos-cartela">
      <div class="cartela" id="cartela-extremos" role="group" aria-label="Cartela dos extremos observados">${fichas}${TRACOS}</div>
      <div class="legenda">${EXTREMOS.map(x =>
        `<span><i class="ponto ponto-${x.id}"></i> ${x.legenda}</span>`).join('')}</div>
      <p class="dica" id="detalhe-extremo" aria-live="polite">${DICA_EXTREMOS}</p>
    </div>`;
}
const DICA_EXTREMOS = 'Clique em Plotar para mostrar uma lista e de novo para tirar. Clique numa dezena para ver os números dela.';

/* Liga na cartela as listas marcadas; elas continuam ligadas ao trocar o período. */
function pintarExtremos() {
  const r = estado.ultimaAnalise;
  const ligadas = EXTREMOS.map(x => ({ ...x,
    dezenas: new Set(estado.extremos.has(x.id) ? listaExtremo(x, r).map(i => i.n) : []) }));
  $$('#res-analise [data-extremo]').forEach(botao => {
    const ligado = estado.extremos.has(botao.dataset.extremo) && !botao.disabled;
    botao.setAttribute('aria-pressed', String(ligado));
  });
  $$('#cartela-extremos .dezena').forEach(botao => {
    const n = Number(botao.dataset.n);
    const em = ligadas.filter(x => x.dezenas.has(n));
    ligadas.forEach(x => botao.classList.toggle(`ext-${x.id}`, em.includes(x)));
    botao.querySelector('.marcador').textContent =
      em.some(x => x.id === 'mais') ? '▲' : em.some(x => x.id === 'menos') ? '▼' : '';
    if (em.length) botao.setAttribute('aria-description', em.map(x => x.titulo.toLowerCase()).join(', '));
    else botao.removeAttribute('aria-description');
  });
}

function clicarExtremos(evento) {
  const lista = evento.target.closest('[data-extremo]')?.dataset.extremo;
  if (lista) {
    if (!estado.extremos.delete(lista)) estado.extremos.add(lista);
    pintarExtremos();
    return;
  }
  const ficha = evento.target.closest('#cartela-extremos .dezena');
  if (!ficha) return;
  const n = Number(ficha.dataset.n);
  const r = estado.ultimaAnalise;
  const qtd = itens => itens.find(i => i.n === n)?.qtd ?? 0;
  const aberta = ficha.getAttribute('aria-current') === 'true';
  $$('#cartela-extremos [aria-current]').forEach(b => b.removeAttribute('aria-current'));
  if (!aberta) ficha.setAttribute('aria-current', 'true');
  $('#detalhe-extremo').innerHTML = aberta ? DICA_EXTREMOS
    : `<b>Dezena ${dd(n)}</b>: sorteada ${vezes(qtd(r.frequencias))} em ${fmt(r.total_sorteios)} sorteios
       (média ${fmtDec(r.estatisticas.freq_media, 1)}) · ${semSair(qtd(r.atrasos))}.`;
}

function renderAnalise(r) {
  const e = r.estatisticas;
  const freqs = r.frequencias.map(f => f.qtd);
  const quentes = r.quentes.map(q => q.n);
  const frias = r.frios.map(f => f.n);

  const testes = [
    ['Qui-quadrado (uniformidade)', e.chi2_p, e.uniforme, 'uniforme', 'desvia da uniforme'],
    ['Shapiro-Wilk (normalidade)', e.shapiro_p, e.shapiro_normal, 'normal', 'não normal'],
    ['Kolmogorov-Smirnov', e.ks_p, e.ks_normal, 'normal', 'não normal'],
  ].filter(t => t[1] !== undefined && t[1] !== null);

  const linhasTeste = testes.map(([nome, p, ok, simN, naoN]) => `
    <tr><td>${nome}</td><td class="num">${fmtDec(p, 6)}</td>
    <td><span class="selo ${ok ? 'ok' : 'aviso'}">${ok ? simN : naoN}</span></td></tr>`).join('');

  const linhasBinom = e.binom_significativos_holm !== undefined
    ? `<tr><td>Binomial exato + correção de Holm</td>
         <td class="num">${e.binom_significativos_holm}</td>
         <td><span class="selo ${e.binom_significativos_holm ? 'aviso' : 'ok'}">
           ${e.binom_significativos_holm ? 'dezena(s) fora do esperado' : 'nenhuma dezena atípica'}</span></td></tr>`
    : '';

  const conclusao = e.uniforme
    ? `<div class="aviso ok"><strong>Compatível com sorteio uniforme.</strong>
         Em ${fmt(r.total_sorteios)} sorteios, as diferenças de frequência entre dezenas estão
         dentro do que o acaso produz. Aleatoriedade relativa de ${fmtDec((e.aleatoriedade_relativa ?? 0) * 100, 2)}%
         da entropia máxima. Não há dezena "quente" no sentido de ser mais provável — as
         classificações abaixo descrevem o passado, não preveem o futuro.</div>`
    : `<div class="aviso"><strong>Desvio da uniformidade detectado</strong> (p = ${fmtDec(e.chi2_p, 6)}).
         Com poucos sorteios isso é esperado por variação amostral. Só seria evidência de viés
         físico se persistisse ao longo de milhares de concursos.</div>`;

  $('#res-analise').innerHTML = `
    <div class="cartao" style="margin-bottom:22px">
      <h2 class="cartao-titulo">${escapar(r.fonte)}</h2>
      <p class="cartao-sub">${fmt(r.total_sorteios)} sorteios${r.periodo
        ? ` · concursos ${escapar(r.periodo.concurso_inicial)}–${escapar(r.periodo.concurso_final)}
            (${escapar(r.periodo.primeiro_sorteio)} a ${escapar(r.periodo.ultimo_sorteio)})`
        : ''} · testes calculados via ${escapar(r.fonte_testes)}</p>

      <div class="metricas">
        <div class="metrica"><div class="rotulo">Frequência média</div><div class="valor">${fmtDec(e.freq_media, 1)}</div>
          <div class="nota">por dezena</div></div>
        <div class="metrica"><div class="rotulo">Desvio padrão</div><div class="valor">${fmtDec(e.freq_desvio_padrao, 1)}</div>
          <div class="nota">CV ${fmtDec(e.coef_variacao, 2)}%</div></div>
        <div class="metrica"><div class="rotulo">Entropia</div><div class="valor">${fmtDec(e.entropia, 3)}</div>
          <div class="nota">máx. ${fmtDec(e.entropia_maxima, 3)} bits</div></div>
        <div class="metrica"><div class="rotulo">Índice de Gini</div><div class="valor">${fmtDec(e.indice_gini, 4)}</div>
          <div class="nota">0 = distribuição perfeita</div></div>
      </div>

      <h3 class="secao-titulo">Conclusão</h3>
      ${conclusao}
    </div>

    <div class="cartao" style="margin-bottom:22px">
      <h2 class="cartao-titulo">Frequência por dezena</h2>
      <p class="cartao-sub">Vermelho acima de +1 desvio, azul abaixo de −1 desvio; a linha verde é a média.</p>
      ${graficoBarras(r)}
    </div>

    <div class="grade grade-2" style="margin-bottom:22px">
      <div class="cartao">
        <h2 class="cartao-titulo">Testes de hipótese</h2>
        <p class="cartao-sub">Hipótese nula: as dezenas são equiprováveis.</p>
        <table><thead><tr><th>Teste</th><th class="num">valor</th><th>leitura</th></tr></thead>
        <tbody>${linhasTeste}${linhasBinom}</tbody></table>
      </div>

      <div class="cartao">
        <h2 class="cartao-titulo">Extremos observados</h2>
        <p class="cartao-sub">Descrição do passado — não indica probabilidade futura.</p>

        ${extremosNaCartela(r)}
      </div>
    </div>

    ${cartaoMolduras(r)}

    ${cartaoPadroesGrupos(r)}

    <div class="cartao">
      <h2 class="cartao-titulo">Padrões nos sorteios</h2>
      <p class="cartao-sub">Frequência observada de configurações notáveis.</p>
      <table><thead><tr><th>Configuração</th><th class="num">Sorteios</th><th class="num">%</th><th style="width:30%"></th></tr></thead>
      <tbody>${[
        ['Todas as dezenas pares', r.padroes.todos_pares],
        ['Todas as dezenas ímpares', r.padroes.todos_impares],
        ['Todas entre 1 e 30', r.padroes.todos_baixos],
        ['Todas entre 31 e 60', r.padroes.todos_altos],
        ['Com 3 ou mais consecutivas', r.padroes.com_consecutivos],
      ].map(([nome, qtd]) => {
        const pct = qtd / Math.max(r.total_sorteios, 1) * 100;
        return `<tr><td>${nome}</td><td class="num">${fmt(qtd)}</td><td class="num">${fmtDec(pct, 2)}%</td>
                <td><div class="barra" style="width:${Math.min(pct * 8, 100).toFixed(1)}%"></div></td></tr>`;
      }).join('')}</tbody></table>
    </div>`;

  pintarExtremos();
  pintarMolduras();
  pintarMatriz({ quentes, frias });
}

/* ============================================== INFERÊNCIA (roadmap etapas 1–5) */
const seloDecisao = (rejeita, sim = 'fora do acaso', nao = 'dentro do acaso') =>
  `<span class="selo ${rejeita ? 'aviso' : 'ok'}">${rejeita ? sim : nao}</span>`;
const fmtP = p => (p === null || p === undefined || Number.isNaN(p)) ? '–'
  : p < 0.0001 ? '< 0,0001' : fmtDec(p, 4);

async function rodarInferencia(botao) {
  const b = Number($('#sel-simulacoes').value) || 500;
  $('#res-inferencia').innerHTML =
    `<div class="vazio"><span class="icone">◔</span>Simulando ${fmt(b)} históricos honestos…</div>`;
  const r = await comCarregamento(botao, () => api(`/inferencia?simulacoes=${b}`));
  if (!r) { $('#res-inferencia').innerHTML = ''; return; }
  renderInferencia(r);
}

function renderInferencia(r) {
  const d = r.dados;
  if (!d.pronto) {
    $('#res-inferencia').innerHTML = `<div class="aviso erro"><strong>Amostra não está pronta.</strong>
      ${(d.avisos || []).map(escapar).join(' ')}</div>`;
    return;
  }
  const testes = r.testes || [];
  const rejeitados = testes.filter(t => t.rejeita_h0);
  const est = r.estrategias.itens;
  const venceu = est.filter(e => e.supera_acaso);
  const qm = r.qmaternion || [];

  const linhasTestes = testes.map(t => `<tr>
      <td>${escapar(t.nome)}<div class="dica-tab">${escapar(t.resumo)}</div></td>
      <td class="num">${fmtP(t.p_aproximado)}</td><td class="num">${fmtP(t.p_mc)}</td>
      <td class="num">${fmtP(t.p_mc_holm)}</td><td>${seloDecisao(t.rejeita_h0)}</td></tr>`).join('');

  const fora = r.dezenas_fora_do_ic.length
    ? r.dezenas_fora_do_ic.map(i => `<span class="bola sm ${classeDezena(i.dezena)}"
        title="${i.vezes} vezes; IC ${fmtPct(i.clopper_pearson[0], 2)} – ${fmtPct(i.clopper_pearson[1], 2)}">${dd(i.dezena)}</span>`).join('')
      + `<div class="dica-tab">${r.dezenas_fora_do_ic.map(i =>
          `${dd(i.dezena)}: ${fmt(i.vezes)}x (${fmtPct(i.taxa, 2)}; IC ${fmtPct(i.clopper_pearson[0], 2)} – ${fmtPct(i.clopper_pearson[1], 2)})`).join(' · ')}</div>`
    : '<em>todas as 60 dezenas têm 10% dentro do intervalo</em>';

  const linhasBoot = r.bootstrap.map(b => `<tr><td>${escapar(b.nome)}</td>
      <td class="num">${fmtDec(b.observado, 4)}</td>
      <td class="num">${fmtDec(b.ic[0], 4)} – ${fmtDec(b.ic[1], 4)}</td>
      <td class="num">${fmtDec(b.valor_h0, 4)}</td>
      <td>${seloDecisao(!b.contem_h0, 'não contém o acaso', 'contém o acaso')}</td></tr>`).join('');

  const linhasEst = est.map(e => `<tr><td>${escapar(e.descricao)}</td>
      <td class="num">${fmt(e.acertos)}</td><td class="num">${fmtDec(e.media, 4)}</td>
      <td class="num">${fmtP(e.p_exato)}</td><td class="num">${fmtP(e.p_holm)}</td>
      <td class="num">${e.distribuicao['4'] + e.distribuicao['5'] + e.distribuicao['6']}</td>
      <td>${seloDecisao(e.supera_acaso, 'supera o acaso', 'não supera')}</td></tr>`).join('');

  const linhasQm = qm.map(t => `<tr><td>${escapar(t.nome)}</td>
      <td class="num">${fmtP(t.p_valor)}</td><td class="num">${fmtP(t.p_mc)}</td>
      <td class="num">${fmtP(t.p_holm)}</td><td>${seloDecisao(t.rejeita_h0)}</td></tr>`).join('');

  const resumo = rejeitados.length
    ? `<div class="aviso"><strong>${rejeitados.length} de ${testes.length} testes fora do acaso</strong>
         (${rejeitados.map(t => escapar(t.nome)).join(', ')}), mesmo com a correção de Holm.
         ${venceu.length ? '' : 'Ainda assim, nenhuma estratégia acertou mais que carteiras aleatórias: o desvio não vira vantagem.'}</div>`
    : `<div class="aviso ok"><strong>Tudo dentro do acaso.</strong> Nenhum teste rejeita H0 depois da
         correção de Holm, e nenhuma estratégia supera carteiras aleatórias.</div>`;

  $('#res-inferencia').innerHTML = `
    <p class="cartao-sub">${fmt(d.total)} concursos (${escapar(d.primeiro_concurso)} a ${escapar(d.ultimo_concurso)},
      ${escapar(d.primeira_data)} a ${escapar(d.ultima_data)}) · ${fmt(r.simulacoes)} históricos simulados · seed ${r.seed}
      ${d.concursos_faltando ? ` · <strong>${d.concursos_faltando} concurso(s) faltando</strong>` : ''}</p>
    ${resumo}

    <h3 class="secao-titulo">Testes de aleatoriedade</h3>
    <p class="cartao-sub">p MC = fração de históricos honestos tão extremos quanto o real; Holm corrige por fazer vários testes.</p>
    <div class="rolavel"><table><thead><tr><th>Teste</th><th class="num">p aprox.</th><th class="num">p MC</th>
      <th class="num">p Holm</th><th>leitura</th></tr></thead><tbody>${linhasTestes}</tbody></table></div>

    <h3 class="secao-titulo">Dezenas com 10% fora do intervalo de confiança</h3>
    <p class="cartao-sub">Clopper-Pearson com Bonferroni: 95% para as 60 dezenas juntas.</p>
    <div class="jogo">${fora}</div>

    <h3 class="secao-titulo">Bootstrap</h3>
    <div class="rolavel"><table><thead><tr><th>Estatística</th><th class="num">observado</th><th class="num">IC 95%</th>
      <th class="num">acaso</th><th>leitura</th></tr></thead><tbody>${linhasBoot}</tbody></table></div>

    <h3 class="secao-titulo">Estratégias contra carteiras aleatórias</h3>
    <p class="cartao-sub">Um jogo por concurso a partir do ${fmt(r.estrategias.primeiro_concurso)}, usando só o passado.
      Acaso: ${fmt(Math.round(est[0].esperado))} acertos (0,6 por jogo).</p>
    <div class="rolavel"><table><thead><tr><th>Estratégia</th><th class="num">acertos</th><th class="num">média</th>
      <th class="num">p exato</th><th class="num">p Holm</th><th class="num">quadras+</th><th>leitura</th></tr></thead>
      <tbody>${linhasEst}</tbody></table></div>

    <h3 class="secao-titulo">Cartões do Qmaternion (X1–X6)</h3>
    <p class="cartao-sub">Contagem de dezenas em cada cartão e paridade de Walsh, contra a hipergeométrica.</p>
    <div class="rolavel"><table><thead><tr><th>Teste</th><th class="num">p exato</th><th class="num">p MC</th>
      <th class="num">p Holm</th><th>leitura</th></tr></thead><tbody>${linhasQm}</tbody></table></div>`;
}

/* ===================================== BAYES COM MCMC (etapa 7, inferencia/bayes.py) */
async function rodarBayes(botao) {
  const params = new URLSearchParams();
  const imp = $('#sel-bayes-impares').value, pri = $('#sel-bayes-primos').value;
  if (imp !== '') params.set('impares', imp);
  if (pri !== '') params.set('primos', pri);
  const caixa = $('#res-bayes');
  caixa.innerHTML = `<div class="vazio"><span class="icone">◔</span>Rodando as cadeias de Markov…</div>`;
  try {
    const r = await comCarregamento(botao, () => api(`/bayes?${params}`));
    if (!r) { caixa.innerHTML = ''; return; }
    renderBayes(r);
  } catch (erro) {
    caixa.innerHTML = `<div class="aviso erro">${escapar(erro.message)}</div>`;
  }
}

/* Intervalos de credibilidade de 95% das 60 dezenas, com a linha do acaso (1/60).
   Traço fino: priori fixa Dir(1). Traço grosso: priori hierárquica (MCMC). */
function svgIntervalos(post) {
  const L = 640, A = 190, me = 44, md = 10, mt = 10, mb = 24;
  const ds = post.dezenas;
  const lo = Math.min(...ds.map(d => d.ic_fixa[0]), post.p_honesto) * 0.97;
  const hi = Math.max(...ds.map(d => d.ic_fixa[1]), post.p_honesto) * 1.03;
  const X = i => me + (i + 0.5) / 60 * (L - me - md);
  const Y = v => mt + (hi - v) / (hi - lo) * (A - mt - mb);
  const marcas = [lo, post.p_honesto, hi].map(v => `<text x="${me - 4}" y="${Y(v) + 3}"
      text-anchor="end">${fmtPct(v, 2)}</text>`).join('');
  const barras = ds.map((d, i) => {
    const fora = !d.contem_fixa;
    const cor = fora ? 'var(--vermelho)' : 'var(--azul)';
    return `<g><title>${dd(d.dezena)}: ${fmt(d.vezes)} vezes · fixa ${fmtPct(d.ic_fixa[0], 2)}–${fmtPct(d.ic_fixa[1], 2)}
 · hierárquica ${fmtPct(d.ic_hier[0], 2)}–${fmtPct(d.ic_hier[1], 2)}</title>
      <line x1="${X(i)}" x2="${X(i)}" y1="${Y(d.ic_fixa[0])}" y2="${Y(d.ic_fixa[1])}" stroke="${cor}" stroke-width="1.2"/>
      <line x1="${X(i)}" x2="${X(i)}" y1="${Y(d.ic_hier[0])}" y2="${Y(d.ic_hier[1])}" stroke="var(--verde)"
        stroke-width="4" opacity=".55"/>
      <circle cx="${X(i)}" cy="${Y(d.media_fixa)}" r="2" fill="${cor}"/></g>`;
  }).join('');
  const destaque = new Set(ds.filter(d => !d.contem_fixa).map(d => d.dezena));
  const perto = n => destaque.has(n - 1) || destaque.has(n + 1);
  const rotulos = ds.filter(d => destaque.has(d.dezena)
      || ((d.dezena % 10 === 0 || d.dezena === 1) && !perto(d.dezena)))
    .map(d => `<text x="${X(d.dezena - 1)}" y="${A - 8}" text-anchor="middle"
      ${!d.contem_fixa ? 'fill="var(--vermelho)" font-weight="700"' : ''}>${dd(d.dezena)}</text>`).join('');
  return `<svg class="grafico" viewBox="0 0 ${L} ${A}" role="img"
      aria-label="Intervalos de credibilidade de 95% das 60 dezenas com a linha do acaso em 1/60">
    <line x1="${me}" x2="${L - md}" y1="${Y(post.p_honesto)}" y2="${Y(post.p_honesto)}"
      stroke="var(--vermelho)" stroke-dasharray="4 3"/>
    ${marcas}${barras}${rotulos}</svg>`;
}

const fmtBF = l10 => Math.abs(l10) < 3
  ? fmtDec(10 ** l10, l10 < 0 ? 3 : 1)
  : `10<sup>${fmtDec(l10, 1)}</sup>`;

const tabelaDiag = diags => `<div class="rolavel"><table><thead><tr><th>Quantidade</th>
    <th class="num">R̂</th><th class="num">tamanho efetivo</th><th>leitura</th></tr></thead><tbody>
  ${diags.map(g => `<tr><td>${escapar(g.nome)}</td><td class="num">${g.constante ? '–' : fmtDec(g.r_hat, 3)}</td>
    <td class="num">${g.constante ? '–' : fmt(Math.round(g.ess))}</td>
    <td>${g.constante ? '<span class="selo ok">fixo pela regra</span>'
      : seloDecisao(!g.convergiu, 'rodar mais', 'convergiu')}</td></tr>`).join('')}
  </tbody></table></div>`;

function renderBayes(r) {
  const p = r.posteriori, d26 = p.destaque, bf = r.fator_bayes, j = r.jogos;
  const k = p.kappa, pr = p.preditiva;
  const um60 = fmtPct(p.p_honesto, 3);
  const cred = Math.round(p.credibilidade * 100);

  const veredito26 = `<div class="aviso ${d26.contem_hier ? 'ok' : ''}">
    <strong>Dezena 26:</strong> saiu ${fmt(d26.vezes)} vezes em ${fmt(p.concursos)} concursos
    (o acaso espera ${fmtDec(p.concursos * 0.1, 0)}). Probabilidade estimada ${fmtPct(d26.media_fixa, 3)} contra ${um60} do acaso.
    <br>Priori fixa Dir(1): intervalo de ${cred}% ${fmtPct(d26.ic_fixa[0], 3)} – ${fmtPct(d26.ic_fixa[1], 3)}
    ${seloDecisao(!d26.contem_fixa, 'não inclui 1/60', 'inclui 1/60')}
    <br>Priori hierárquica (MCMC): ${fmtPct(d26.ic_hier[0], 3)} – ${fmtPct(d26.ic_hier[1], 3)}
    ${seloDecisao(!d26.contem_hier, 'não inclui 1/60', 'inclui 1/60')}
    · P(θ<sub>26</sub> &lt; 1/60 | dados) = ${fmtDec(d26.p_abaixo, 3)}</div>`;

  const preditiva = pr ? `<p class="cartao-sub">Com 60 intervalos de ${cred}%, umas
      ${fmtDec(pr.fora_media_acaso, 1)} dezenas ficam fora só por acaso. Aqui ficaram
      <strong>${pr.fora_observado}</strong> (${p.fora_fixa.map(dd).join(', ') || 'nenhuma'}):
      em ${fmt(pr.simulacoes)} Mega-Senas honestas simuladas, p = ${fmtP(pr.p_fora)}.
      A menor contagem real (${fmt(pr.menor_contagem)}) contra ${fmtDec(pr.menor_media_acaso, 0)} em média no acaso:
      p = ${fmtP(pr.p_menor)}. ${seloDecisao(pr.p_menor < 0.05 / 2, 'sinal para investigar', 'dentro do acaso')}</p>` : '';

  const linhasBF = bf.fixos.map(b => `<tr><td>Dir(α = ${fmtDec(b.alfa, b.alfa < 1 ? 1 : 0)}), κ = ${fmt(b.kappa)}</td>
      <td class="num">${fmtDec(b.log10_bf01, 2)}</td><td class="num">${fmtBF(b.log10_bf01)}</td>
      <td>${escapar(b.leitura)}</td></tr>`).join('')
    + `<tr><td><strong>κ desconhecido</strong> (log<sub>10</sub> κ uniforme em ${bf.hierarquico.priori_log10_kappa.join('–')})</td>
      <td class="num">${fmtDec(bf.hierarquico.log10_bf01, 2)}</td><td class="num">${fmtBF(bf.hierarquico.log10_bf01)}</td>
      <td>${escapar(bf.hierarquico.leitura)}</td></tr>`;

  const mc = j.mcmc, rej = j.rejeicao;
  const regra = (j.regra_impares ?? null) === null && (j.regra_primos ?? null) === null
    ? 'regras pétreas (inclui o padrão ímpar/par/primo)'
    : `pétreas + regra 10 (${j.regra_impares ?? 'qualquer'} ímpares, ${j.regra_primos ?? 'qualquer'} primos)`;
  const chaves = [...new Set([...Object.keys(mc.padroes), ...Object.keys(rej.padroes)])]
    .sort((a, b) => (rej.padroes[b] ?? 0) - (rej.padroes[a] ?? 0));
  const linhasPad = chaves.map(c => `<tr><td>${c.replaceAll('-', ' · ')}</td>
      <td class="num">${fmtPct(mc.padroes[c] ?? 0, 1)}</td><td class="num">${fmtPct(rej.padroes[c] ?? 0, 1)}</td></tr>`).join('');
  const jogos = mc.jogos_finais.map(g => `<div class="jogo">${g.map(n =>
      `<span class="bola sm ${classeDezena(n)}">${dd(n)}</span>`).join('')}</div>`).join('');

  $('#res-bayes').innerHTML = `
    <p class="cartao-sub">${fmt(p.concursos)} concursos · ${fmt(p.dezenas_sorteadas)} dezenas sorteadas ·
      ${k.cadeias} cadeias × ${fmt(k.iteracoes)} iterações (+${fmt(k.aquecimento)} de aquecimento) · seed ${r.seed}</p>
    ${veredito26}

    <h3 class="secao-titulo">Probabilidade de cada dezena (intervalos de ${cred}%)</h3>
    <p class="cartao-sub">Traço fino: priori fixa Dir(1), exata. Traço verde: priori hierárquica, em que o MCMC
      aprende o quanto as dezenas podem diferir (κ). Linha tracejada: 1/60 = ${um60}. Em vermelho, intervalo que não inclui 1/60.</p>
    ${svgIntervalos(p)}
    ${preditiva}
    <p class="cartao-sub">Concentração κ (posteriori): mediana ${fmt(Math.round(k.mediana))}, intervalo
      ${fmt(Math.round(k.ic[0]))} – ${fmt(Math.round(k.ic[1]))}. κ alto = dezenas quase iguais (honesto);
      nessa mediana, a probabilidade de uma dezena varia tipicamente ±${fmtDec(100 * Math.sqrt(59 / (k.mediana + 1)), 1)}%
      em torno de 1/60. Aceitação do Metropolis: ${fmtPct(k.aceitacao, 0)}. Na hierárquica,
      ${p.fora_hier.length ? `${p.fora_hier.length} dezena(s) fora` : 'todas as dezenas incluem 1/60'}.</p>
    ${tabelaDiag(p.diagnosticos)}

    <h3 class="secao-titulo">Honesto × viciado (fator de Bayes)</h3>
    <p class="cartao-sub">BF<sub>01</sub> = p(dados | honesto) / p(dados | viciado). Acima de 1 favorece o sorteio honesto.
      O resultado depende de quão viciado o modelo alternativo supõe (α): um vício grosseiro (α pequeno) é
      descartado com folga; um vício sutil é difícil de distinguir do acaso com ${fmt(p.concursos)} concursos.</p>
    <div class="rolavel"><table><thead><tr><th>Modelo viciado</th><th class="num">log<sub>10</sub> BF<sub>01</sub></th>
      <th class="num">BF<sub>01</sub></th><th>leitura (Jeffreys)</th></tr></thead><tbody>${linhasBF}</tbody></table></div>

    <h3 class="secao-titulo">Jogos amostrados por MCMC sob as regras</h3>
    <p class="cartao-sub">${escapar(regra)}. Metropolis com troca de 1 ou 2 dezenas: amostra uniforme entre os jogos válidos
      sem enumerar as ${fmt(j.total_jogos)} combinações. Aceitação ${fmtPct(mc.aceitacao, 1)} ·
      ${fmt(mc.jogos_distintos)} jogos distintos visitados. Conferência por rejeição: ${fmt(rej.validos)} de
      ${fmt(rej.sorteados)} jogos ao acaso passam, ≈ ${fmt(Math.round(rej.jogos_validos_estimados))} jogos válidos
      (${fmt(Math.round(rej.ic_jogos_validos[0]))} – ${fmt(Math.round(rej.ic_jogos_validos[1]))}).
      Distância entre os padrões das duas amostras: ${fmtPct(j.distancia_padroes, 1)}
      ${seloDecisao(j.distancia_padroes > 0.05, 'cadeias divergem', 'concordam')}</p>
    ${tabelaDiag(mc.diagnosticos)}
    <div class="grade grade-2">
      <div><div class="rolavel"><table><thead><tr><th>Padrão ímpar · par · primo</th><th class="num">MCMC</th>
        <th class="num">rejeição</th></tr></thead><tbody>${linhasPad}</tbody></table></div></div>
      <div><p class="cartao-sub">Último jogo de cada cadeia (soma média ${fmtDec(mc.media_soma, 1)},
        ${fmtDec(mc.media_impares, 2)} ímpares, ${fmtDec(mc.media_primos, 2)} primos):</p>${jogos}
        <p class="cartao-sub">Cada jogo válido tem a mesma chance de 1 em ${fmt(j.total_jogos)} no sorteio:
          as regras escolhem <em>quais</em> jogos fazer, não aumentam a chance de acertar.</p></div>
    </div>`;
}

/* ============================== FÓRMULA MÉDIA DE MARKOV (etapa 8, inferencia/markov.py) */
async function rodarMarkov(botao) {
  const caixa = $('#res-markov');
  caixa.innerHTML = `<div class="vazio"><span class="icone">◔</span>Percorrendo a sequência de concursos…</div>`;
  try {
    const r = await comCarregamento(botao, () => api('/markov'));
    if (!r) { caixa.innerHTML = ''; return; }
    renderMarkov(r);
  } catch (erro) {
    caixa.innerHTML = `<div class="aviso erro">${escapar(erro.message)}</div>`;
  }
}

function renderMarkov(r) {
  const v = r.validacao, d = r.dependencia, g = v.ganho_memoria, px = r.proximo;
  const comSinal = (x, casas) => (x < 0 ? '−' : '+') + fmtDec(Math.abs(x), casas);
  const bolas = jogo => `<div class="jogo">${jogo.map(n =>
    `<span class="bola sm ${classeDezena(n)}">${dd(n)}</span>`).join('')}</div>`;
  const cadeia = v.modelos.find(m => m.codigo === 'markov');
  const temMemoria = d.memoria.p_holm < 0.05 || d.matriz.p_holm < 0.05;
  const ajuda = g.ic95[1] < 0;
  const acerta = cadeia.p_holm < 0.05;

  const linhasF = r.formula.map(f => `<tr><td>${f.posicao}ª dezena</td>
      <td class="num">${fmtDec(f.media, 2)}</td><td class="num">${fmtDec(f.media_teorica, 2)}</td>
      <td class="num">${comSinal(f.phi, 3)}</td>
      <td class="num">${comSinal(f.ic95_phi[0], 3)} a ${comSinal(f.ic95_phi[1], 3)}</td></tr>`).join('');
  const linhasM = v.modelos.map(m => `<tr><td>${escapar(m.nome)}</td>
      <td class="num">${fmtDec(m.distancia, 2)}</td><td class="num">${fmtDec(m.perto, 2)}</td>
      <td class="num">${fmtDec(m.media_acertos, 3)}</td><td class="num">${fmtP(m.p_holm)}</td>
      <td>${seloDecisao(m.p_holm < 0.05, 'acerta mais', 'igual ao acaso')}</td></tr>`).join('')
    + `<tr><td><em>Jogo aleatório (esperado)</em></td><td class="num">${fmtDec(v.acaso.distancia, 2)}</td>
      <td class="num">${fmtDec(v.acaso.perto, 2)}</td><td class="num">${fmtDec(v.acaso.media_acertos, 3)}</td>
      <td class="num">–</td><td></td></tr>`;

  $('#res-markov').innerHTML = `
    <p class="cartao-sub">${fmt(r.concursos)} concursos (${r.primeiro_concurso} a ${r.ultimo_concurso}) · seed ${r.seed}</p>
    <div class="aviso ${temMemoria || ajuda || acerta ? '' : 'ok'}">
      <strong>A fórmula erra ${fmtDec(cadeia.distancia, 1)} por dezena, em média</strong>, contra
      ${fmtDec(v.acaso.distancia, 1)} de um jogo aleatório.
      ${ajuda ? 'Parte do ganho vem do concurso anterior.'
        : 'O ganho vem de ficar no centro de cada posição, não do concurso anterior: o padrão fixo chega à mesma distância.'}
      Em dezenas certas, faz ${fmtDec(cadeia.media_acertos, 3)} por jogo; o acaso faz 0,600.</div>

    <h3 class="secao-titulo">A fórmula</h3>
    <p class="cartao-sub"><strong>próxima = média + φ × (atual − média)</strong>, para cada posição, com as dezenas em
      ordem crescente. φ é a memória da cadeia: 0 = o concurso atual não informa nada; 1 = repete o atual.</p>
    <div class="rolavel"><table><thead><tr><th>Posição</th><th class="num">média</th><th class="num">média no acaso</th>
      <th class="num">φ</th><th class="num">IC 95% de φ</th></tr></thead><tbody>${linhasF}</tbody></table></div>
    <p class="cartao-sub">Existe memória? Comparando com ${fmt(d.embaralhamentos)} embaralhamentos da ordem dos concursos:
      fórmula por posição p = ${fmtP(d.memoria.p_mc)}, matriz de transição 60×60 p = ${fmtP(d.matriz.p_mc)}
      ${seloDecisao(temMemoria, 'sinal para investigar', 'sem memória detectável')}</p>

    <h3 class="secao-titulo">O quanto chega perto</h3>
    <p class="cartao-sub">${fmt(v.jogos)} concursos, do ${fmt(v.primeiro_concurso)} em diante, cada um estimado só com os
      anteriores. Distância: erro médio por dezena. Perto: dezenas, de 6, a até ${v.perto} do resultado.</p>
    <div class="rolavel"><table><thead><tr><th>Modelo</th><th class="num">distância</th><th class="num">perto</th>
      <th class="num">acertos/jogo</th><th class="num">p Holm</th><th>acertos</th></tr></thead>
      <tbody>${linhasM}</tbody></table></div>
    <p class="cartao-sub">Markov menos padrão fixo: ${comSinal(g.distancia, 4)} de distância
      (IC 95% ${comSinal(g.ic95[0], 4)} a ${comSinal(g.ic95[1], 4)}).</p>

    <h3 class="secao-titulo">Concurso ${fmt(px.concurso)} pela fórmula</h3>
    <div class="grade grade-2">
      <div><p class="cartao-sub">Fórmula média</p>${bolas(px.jogo)}</div>
      <div><p class="cartao-sub">Matriz de transição</p>${bolas(px.jogo_matriz)}</div>
    </div>
    <p class="cartao-sub">Estes jogos têm a mesma chance de qualquer outro: 1 em 50.063.860.</p>`;
}

/* Padrões (ímpares sem primo, pares sem primo, primos) no período analisado:
   real × acaso, e quais passariam de 1% — base para uma condição de contorno. */
function cartaoPadroesGrupos(r) {
  const linhas = r.padroes_grupos || [];
  if (!linhas.length) return '';
  const total = Math.max(r.total_sorteios, 1);
  const acima = linhas.filter(l => l.pct > 0.01);
  const cobertura = acima.reduce((s, l) => s + l.qtd, 0) / total;
  const aceitos = linhas.filter(l => l.aceito).reduce((s, l) => s + l.qtd, 0) / total;
  const maxPct = Math.max(...linhas.map(l => l.pct), 0.0001);
  const padrao = l => `(${l.padrao.join(', ')})`;

  const corpo = linhas.map((l, i) => {
    const desvio = l.qtd - l.esperado;
    const sinal = desvio > 0 ? '+' : desvio < 0 ? '−' : '';
    return `<tr${l.pct > 0.01 ? '' : ' style="opacity:.6"'}>
      <td class="num">${i + 1}</td>
      <td><strong>${padrao(l)}</strong></td>
      <td class="num">${fmt(l.qtd)}</td>
      <td class="num">${fmtPct(l.pct, 2)}</td>
      <td class="num">${fmtPct(l.pct_acaso, 2)}</td>
      <td class="num">${sinal}${fmtDec(Math.abs(desvio), 1)}</td>
      <td>${l.aceito ? '<span class="selo ok">aceito</span>' : '<span class="selo erro">fora</span>'}</td>
      <td><div class="barra" style="width:${(l.pct / maxPct * 100).toFixed(1)}%"></div></td></tr>`;
  }).join('');

  return `
    <div class="cartao" style="margin-bottom:22px">
      <h2 class="cartao-titulo">Padrões (ímpar, par, primo) no período</h2>
      <p class="cartao-sub">Ímpares sem primo, pares sem primo e primos em cada sorteio de ${escapar(r.fonte)},
        do mais ao menos frequente. "Acaso" é a probabilidade exata de cada padrão num sorteio honesto.</p>
      <div class="aviso info" style="margin-bottom:12px">
        <strong>Condição de contorno sugerida:</strong> ${acima.length} padrões passaram de 1% neste período
        e cobrem ${fmtPct(cobertura, 1)} dos sorteios: ${acima.map(padrao).join(' ') || '—'}.<br>
        A regra atual (padrões &gt; 1% no histórico todo) aprovaria ${fmtPct(aceitos, 1)} dos sorteios deste período.
        <p class="alerta-nota">Com ~100 sorteios por ano, diferenças pequenas entre real e acaso são ruído:
          um padrão "quente" num ano não fica mais provável no seguinte.</p>
      </div>
      <table><thead><tr><th class="num">#</th><th>Padrão</th><th class="num">Sorteios</th>
        <th class="num">% real</th><th class="num">% acaso</th><th class="num">Real − esperado</th>
        <th>Regra</th><th style="width:22%"></th></tr></thead>
      <tbody>${corpo}</tbody></table>
    </div>`;
}

/* Gráfico de barras em SVG — sem dependência externa. */
function graficoBarras(r) {
  const L = 900, A = 260, mE = 34, mB = 24, mT = 12, mD = 8;
  const dados = r.frequencias;
  const max = Math.max(...dados.map(d => d.qtd)) || 1;
  const larguraUtil = L - mE - mD;
  const alturaUtil = A - mT - mB;
  const passo = larguraUtil / dados.length;
  const media = r.estatisticas.freq_media;
  const yMedia = mT + alturaUtil - (media / max) * alturaUtil;

  const barras = dados.map((d, i) => {
    const h = (d.qtd / max) * alturaUtil;
    const cls = d.qtd > r.limite_quente ? ' quente' : d.qtd < r.limite_frio ? ' fria' : '';
    return `<rect class="barra-svg${cls}" x="${(mE + i * passo + passo * .14).toFixed(1)}"
      y="${(mT + alturaUtil - h).toFixed(1)}" width="${(passo * .72).toFixed(1)}" height="${h.toFixed(1)}" rx="1">
      <title>Dezena ${dd(d.n)}: ${d.qtd} vezes</title></rect>`;
  }).join('');

  const rotulos = dados.filter((_, i) => i % 5 === 4).map((d, k) => {
    const i = (k + 1) * 5 - 1;
    return `<text x="${(mE + i * passo + passo / 2).toFixed(1)}" y="${A - 8}" text-anchor="middle">${d.n}</text>`;
  }).join('');

  return `<svg class="grafico" viewBox="0 0 ${L} ${A}" role="img"
      aria-label="Frequência de cada dezena de 1 a 60">
    <line class="eixo" x1="${mE}" y1="${mT + alturaUtil}" x2="${L - mD}" y2="${mT + alturaUtil}"/>
    <line class="media" x1="${mE}" y1="${yMedia.toFixed(1)}" x2="${L - mD}" y2="${yMedia.toFixed(1)}"/>
    <text x="${mE - 5}" y="${(yMedia + 3).toFixed(1)}" text-anchor="end">${fmtDec(media, 0)}</text>
    <text x="${mE - 5}" y="${mT + 8}" text-anchor="end">${max}</text>
    ${barras}${rotulos}
  </svg>`;
}

/* ================================================================= SALVOS */
async function carregarSalvos() {
  const r = await api('/jogos').catch(() => null);
  if (!r) return;

  $('#txt-salvos').textContent = r.total
    ? `${r.total} jogo(s) no arquivo. Clique numa linha para carregar na cartela, ou marque as caixas para excluir vários (Shift+clique marca um intervalo).`
    : 'Nenhum jogo salvo ainda.';

  // a lista pode ter mudado: só continua marcado o que ainda existe
  const existentes = new Set(r.jogos.map(j => j.id));
  estado.salvosMarcados = new Set([...estado.salvosMarcados].filter(id => existentes.has(id)));

  $('#res-salvos').innerHTML = r.total
    ? `<div class="barra-marcados">
        <span id="txt-marcados" role="status"></span>
        <button class="botao botao-neutro" id="b-desmarcar" type="button">Desmarcar</button>
        <button class="botao botao-perigo" id="b-excluir-marcados" type="button">Excluir marcados</button>
      </div>
      <div class="rolavel"><table>
        <thead><tr><th class="celula-marcar"><label><input type="checkbox" id="marcar-todos" aria-label="Marcar todos os jogos"></label></th><th></th><th>#</th><th>Dezenas</th><th>Score</th><th>Regional</th><th>Origem</th><th>Data</th></tr></thead>
        <tbody>${r.jogos.map(j => `
          <tr data-carregar="${j.numeros.join(',')}">
            <td class="celula-marcar"><label><input type="checkbox" data-marcar="${j.id}" aria-label="Marcar jogo #${j.id}"></label></td>
            <td><button class="botao-lixeira" type="button" data-remover="${j.id}" title="Remover jogo #${j.id}" aria-label="Remover jogo #${j.id}">🗑</button></td>
            <td class="num" style="cursor:pointer">${j.id}</td>
            <td style="cursor:pointer"><div class="jogo">${j.numeros.map(n => `<span class="bola sm ${classeDezena(n)}">${dd(n)}</span>`).join('')}</div></td>
            <td class="num" style="cursor:pointer">${j.score_analise !== null ? fmtDec(j.score_analise, 3) : '—'}</td>
            <td class="num" style="cursor:pointer">${j.score_regional !== null ? fmtDec(j.score_regional) : '—'}</td>
            <td style="cursor:pointer"><span class="selo">${escapar(j.origem)}</span></td>
            <td style="white-space:nowrap;color:var(--tinta-suave);cursor:pointer">${escapar(j.data)}</td>
          </tr>`).join('')}
        </tbody></table></div>`
    : '<div class="vazio"><span class="icone">◇</span>Valide um jogo na aba Jogar ou salve resultados de uma busca.</div>';

  $$('[data-carregar]').forEach(linha => {
    linha.addEventListener('click', evento => {
      if (evento.target.closest('[data-remover], .celula-marcar')) return;
      estado.selecionadas = new Set(linha.dataset.carregar.split(',').map(Number));
      renderSelecao();
      trocarAba('p-jogar');
      torrada('Jogo carregado na cartela.');
    });
  });

  $$('[data-remover]').forEach(botao => {
    botao.addEventListener('click', async evento => {
      evento.stopPropagation();
      const id = botao.dataset.remover;
      if (!confirm(`Remover o jogo #${id}? Esta ação não pode ser desfeita.`)) return;
      try {
        await del(`/jogos/${id}`);
        torrada(`Jogo #${id} removido.`);
        carregarSalvos();
        carregarStatus();
      } catch (erro) {
        torrada(erro.message, 'erro');
      }
    });
  });

  if (r.total) ligarMarcacaoSalvos();
}

function ligarMarcacaoSalvos() {
  const marcados = estado.salvosMarcados;
  const caixas = $$('[data-marcar]');
  const idDe = caixa => Number(caixa.dataset.marcar);
  let ultima = null; // onde começa o intervalo do Shift+clique

  const atualizar = () => {
    caixas.forEach(c => {
      c.checked = marcados.has(idDe(c));
      c.closest('tr').classList.toggle('marcada', c.checked);
    });
    const n = caixas.filter(c => c.checked).length;
    const todos = $('#marcar-todos');
    todos.checked = n === caixas.length;
    todos.indeterminate = n > 0 && n < caixas.length;
    $('#txt-marcados').textContent = n ? `${n} de ${caixas.length} marcado(s)` : 'Nenhum jogo marcado';
    $('#b-desmarcar').disabled = !n;
    $('#b-excluir-marcados').disabled = !n;
    $('#b-excluir-marcados').textContent = n ? `Excluir ${n} jogo(s)` : 'Excluir marcados';
  };
  const marcar = (caixa, sim) => { marcados[sim ? 'add' : 'delete'](idDe(caixa)); };

  caixas.forEach((caixa, i) => {
    caixa.addEventListener('click', evento => {
      const sim = caixa.checked;
      const de = evento.shiftKey && ultima !== null ? ultima : i;
      caixas.slice(Math.min(de, i), Math.max(de, i) + 1).forEach(c => marcar(c, sim));
      ultima = i;
      atualizar();
    });
  });

  $('#marcar-todos').addEventListener('change', evento => {
    caixas.forEach(c => marcar(c, evento.target.checked));
    atualizar();
  });
  $('#b-desmarcar').addEventListener('click', () => { marcados.clear(); atualizar(); });

  $('#b-excluir-marcados').addEventListener('click', async evento => {
    const n = caixas.filter(c => c.checked).length;
    if (!confirm(`Excluir ${n} jogo(s) salvo(s)? Esta ação não pode ser desfeita.`)) return;
    const botao = evento.currentTarget;
    botao.disabled = true;
    try {
      const r = await post('/jogos/excluir', { ids: [...marcados] });
      marcados.clear();
      torrada(`${n} jogo(s) excluído(s). Restam ${r.total}.`);
      carregarSalvos();
      carregarStatus();
    } catch (erro) {
      botao.disabled = false;
      torrada(erro.message, 'erro');
    }
  });

  atualizar();
}

/* ================================================================ CADERNO */
// Jogos que você fez e pagou. Ficam em data/caderno.db (fora do Git) e são
// conferidos com os concursos do megasena.db.
const MESES_LONGOS = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho',
  'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
const fmtReal = v => (v === null || v === undefined) ? '—'
  : v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const lerReal = texto => {
  let t = String(texto ?? '').replace(/R\$/g, '').trim();
  if (!t) return null;
  if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.');
  const v = Number(t);
  if (!Number.isFinite(v) || v < 0) throw new Error(`Valor inválido: ${texto}`);
  return v;
};

const caderno = { editando: null, tipo: 'comum', dados: null };

function iniciarCaderno() {
  const hoje = new Date();
  const anoAtual = hoje.getFullYear();
  const anos = [];
  for (let a = anoAtual + 1; a >= 2015; a--) anos.push(a);
  $('#cad-ano').innerHTML = anos.map(a => `<option value="${a}">${a}</option>`).join('');
  $('#cad-ano').value = String(anoAtual);
  $('#cad-mes').innerHTML = MESES_LONGOS.map((m, i) => `<option value="${i + 1}">${m}</option>`).join('');
  $('#cad-mes').value = String(hoje.getMonth() + 1);

  $('#cad-ano').addEventListener('change', () => carregarConcursosDoMes());
  $('#cad-mes').addEventListener('change', () => carregarConcursosDoMes());
  $('#cad-tipo').addEventListener('click', evento => {
    const botao = evento.target.closest('button');
    if (botao) definirTipoCaderno(botao.dataset.valor, true);
  });
  $('#cad-concurso').addEventListener('change', () => {
    $('#cad-concurso-num').value = $('#cad-concurso').value;
    atualizarDicaValor();
  });
  $('#cad-concurso-num').addEventListener('input', () => {
    const v = $('#cad-concurso-num').value;
    $('#cad-concurso').value = [...$('#cad-concurso').options].some(o => o.value === v) ? v : '';
  });
  $('#cad-dezenas').addEventListener('input', atualizarDicaValor);
  $('#cad-da-cartela').addEventListener('click', () => {
    if (estado.selecionadas.size < 6) { torrada('Marque de 6 a 20 dezenas na cartela da aba Jogar.', 'aviso'); return; }
    $('#cad-dezenas').value = [...estado.selecionadas].sort((a, b) => a - b).map(dd).join(' ');
    atualizarDicaValor();
  });
  $('#cad-form').addEventListener('submit', evento => { evento.preventDefault(); salvarJogoFeito(); });
  $('#cad-cancelar').addEventListener('click', limparFormCaderno);
  $('#cad-filtro-ano').addEventListener('change', carregarCaderno);
  $('#cad-arquivo').addEventListener('change', importarCsvCaderno);

  carregarConcursosDoMes();
  carregarCaderno();
}

function definirTipoCaderno(tipo, doUsuario = false) {
  caderno.tipo = tipo;
  $$('#cad-tipo button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.valor === tipo)));
  // A Mega da Virada é sorteada em 31 de dezembro: pula para dezembro.
  if (doUsuario && tipo === 'virada' && $('#cad-mes').value !== '12') {
    $('#cad-mes').value = '12';
    carregarConcursosDoMes();
  } else if (doUsuario && tipo === 'virada') {
    const virada = [...$('#cad-concurso').options].find(o => o.dataset.virada === '1');
    if (virada) { $('#cad-concurso').value = virada.value; $('#cad-concurso-num').value = virada.value; }
  }
}

async function carregarConcursosDoMes(selecionar = null) {
  const ano = $('#cad-ano').value, mes = $('#cad-mes').value;
  const r = await api(`/caderno/concursos?ano=${ano}&mes=${mes}`).catch(() => ({ concursos: [] }));
  const opcoes = r.concursos.map(c =>
    `<option value="${c.numero}" data-virada="${c.virada ? 1 : 0}">${c.numero} · ${dataBR(c.data)}${c.virada ? ' · Virada' : ''}</option>`);
  $('#cad-concurso').innerHTML = `<option value="">${r.concursos.length ? 'escolha o concurso…' : 'nenhum concurso no banco neste mês'}</option>` + opcoes.join('');
  $('#cad-dica-concurso').textContent = r.concursos.length
    ? `${r.concursos.length} concurso(s) de ${MESES_LONGOS[mes - 1]}/${ano} no banco. Se o seu não está na lista, digite o número ao lado.`
    : 'Este mês ainda não está no banco: digite o número do concurso (ele é conferido quando o banco for atualizado) ou deixe em branco.';
  const alvo = selecionar ?? $('#cad-concurso-num').value;
  if (alvo && r.concursos.some(c => String(c.numero) === String(alvo))) {
    $('#cad-concurso').value = String(alvo);
  } else if (!selecionar && caderno.tipo === 'virada') {
    const virada = r.concursos.find(c => c.virada);
    if (virada) { $('#cad-concurso').value = String(virada.numero); $('#cad-concurso-num').value = virada.numero; }
  }
  atualizarDicaValor();
}

function lerDezenasCaderno() {
  const nums = $('#cad-dezenas').value.split(/[\s,;-]+/).filter(Boolean).map(Number);
  return nums;
}

function atualizarDicaValor() {
  const nums = lerDezenasCaderno();
  const ok = nums.length >= 6 && nums.length <= 20 && nums.every(n => Number.isInteger(n) && n >= 1 && n <= 60)
    && new Set(nums).size === nums.length;
  $('#cad-dica-dezenas').firstChild.textContent = !nums.length ? 'Separe por espaço ou vírgula. '
    : ok ? `${nums.length} dezenas = ${fmt(binomial(nums.length, 6))} aposta(s) simples. `
      : 'Use de 6 a 20 dezenas diferentes, de 1 a 60. ';
}

function lerFormCaderno() {
  const dezenas = lerDezenasCaderno();
  if (dezenas.some(n => !Number.isInteger(n))) throw new Error('Dezenas devem ser números inteiros.');
  const concurso = $('#cad-concurso-num').value.trim();
  return {
    ano: Number($('#cad-ano').value),
    mes: Number($('#cad-mes').value),
    tipo: caderno.tipo,
    concurso: concurso ? Number(concurso) : null,
    dezenas,
    valor_pago: lerReal($('#cad-valor').value),
    premio: lerReal($('#cad-premio').value),
    observacao: $('#cad-obs').value.trim() || null,
    cota: caderno.cota ?? null,
  };
}

async function salvarJogoFeito() {
  let dados;
  try { dados = lerFormCaderno(); } catch (erro) { torrada(erro.message, 'erro'); return; }
  try {
    if (caderno.editando) {
      await api(`/caderno/${caderno.editando}`, { method: 'PUT', body: JSON.stringify(dados) });
      torrada('Jogo atualizado no caderno.');
    } else {
      await post('/caderno', dados);
      torrada(`Jogo anotado em ${MESES_LONGOS[dados.mes - 1]}/${dados.ano}.`);
    }
    limparFormCaderno();  // mantém o período para lançar o próximo jogo do mesmo concurso
    carregarCaderno();
  } catch (erro) {
    torrada(erro.message, 'erro');
  }
}

function limparFormCaderno() {
  caderno.editando = null;
  caderno.cota = null;
  // limpa só o jogo; ano, mês, tipo e concurso ficam para o próximo lançamento
  ['#cad-dezenas', '#cad-valor', '#cad-premio', '#cad-obs'].forEach(sel => { $(sel).value = ''; });
  $('#cad-form-titulo').textContent = 'Anotar jogo feito';
  $('#cad-salvar').textContent = 'Salvar no caderno';
  $('#cad-cancelar').hidden = true;
  atualizarDicaValor();
}

async function editarJogoFeito(id) {
  const j = caderno.dados?.jogos.find(x => x.id === id);
  if (!j) return;
  caderno.editando = id;
  caderno.cota = j.cota ?? null;   // jogo de bolão: o formulário não mostra, mas guarda
  $('#cad-ano').value = String(j.ano);
  $('#cad-mes').value = String(j.mes);
  definirTipoCaderno(j.tipo);
  $('#cad-concurso-num').value = j.concurso ?? '';
  $('#cad-dezenas').value = j.dezenas.map(dd).join(' ');
  $('#cad-valor').value = j.valor_pago !== null ? fmtDec(j.valor_pago) : '';
  $('#cad-premio').value = j.premio !== null ? fmtDec(j.premio) : '';
  $('#cad-obs').value = j.observacao ?? '';
  $('#cad-form-titulo').textContent = `Editar jogo #${id}`;
  $('#cad-salvar').textContent = 'Atualizar jogo';
  $('#cad-cancelar').hidden = false;
  await carregarConcursosDoMes(j.concurso);
  $('#cad-form').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

async function carregarCaderno() {
  const ano = $('#cad-filtro-ano').value;
  const r = await api(`/caderno${ano ? `?ano=${ano}` : ''}`).catch(erro => { torrada(erro.message, 'erro'); return null; });
  if (!r) return;
  caderno.dados = r;

  const filtro = $('#cad-filtro-ano');
  const atual = filtro.value;
  filtro.innerHTML = '<option value="">Todos os anos</option>'
    + r.anos.map(a => `<option value="${a}">${a}</option>`).join('');
  filtro.value = r.anos.map(String).includes(atual) ? atual : '';

  const t = r.total;
  $('#cad-sub').textContent = t
    ? `${fmt(t.jogos)} jogo(s)${ano ? ` em ${ano}` : ''}: ${fmt(t.conferido)} conferido(s)`
      + (t.aguardando ? `, ${fmt(t.aguardando)} aguardando resultado` : '')
      + (t.sem_concurso ? `, ${fmt(t.sem_concurso)} sem número de concurso` : '') + '.'
    : 'Nenhum jogo anotado ainda. Use o formulário ao lado, ou importe um CSV.';
  $('#cad-resumo').innerHTML = t ? renderResumoCaderno(r, Boolean(ano)) : '';
  $('#cad-jogos').innerHTML = r.jogos.length ? renderJogosCaderno(r) : '';

  $$('#cad-jogos [data-cad-editar]').forEach(b =>
    b.addEventListener('click', () => editarJogoFeito(Number(b.dataset.cadEditar))));
  $$('#cad-jogos [data-cad-cartela]').forEach(b => b.addEventListener('click', () => {
    estado.selecionadas = new Set(b.dataset.cadCartela.split(',').map(Number));
    renderSelecao();
    trocarAba('p-jogar');
    torrada('Jogo do caderno carregado na cartela.');
  }));
  $$('#cad-jogos [data-cad-remover]').forEach(b => b.addEventListener('click', async () => {
    const id = b.dataset.cadRemover;
    if (!confirm(`Apagar o jogo #${id} do caderno? Esta ação não pode ser desfeita.`)) return;
    try {
      await del(`/caderno/${id}`);
      torrada(`Jogo #${id} apagado do caderno.`);
      if (String(caderno.editando) === id) limparFormCaderno();
      carregarCaderno();
    } catch (erro) { torrada(erro.message, 'erro'); }
  }));
}

const classeSaldo = v => v < 0 ? 'cad-saldo-neg' : v > 0 ? 'cad-saldo-pos' : '';
const fmtEsperado = v => v >= 0.01 ? fmtDec(v, 2) : v > 0 ? `1 em ${fmt(Math.round(1 / v))}` : '0';

function renderResumoCaderno(r, umAno) {
  const t = r.total;
  const metricas = `<div class="metricas">
      <div class="metrica"><div class="rotulo">Jogos</div><div class="valor">${fmt(t.jogos)}</div>
        <div class="nota">${fmt(t.apostas_simples)} aposta(s) simples${t.virada ? ` · ${fmt(t.virada)} na Virada` : ''}</div></div>
      <div class="metrica"><div class="rotulo">Gasto</div><div class="valor">${fmtReal(t.gasto)}</div>
        <div class="nota">${t.sem_valor ? `${fmt(t.sem_valor)} jogo(s) sem valor` : 'pago ou pelo preço da época'}</div></div>
      <div class="metrica"><div class="rotulo">Prêmios</div><div class="valor">${fmtReal(t.premios)}</div>
        <div class="nota">${t.premio_pendente ? `falta divulgar o de ${fmt(t.premio_pendente)} jogo(s)` : 'informados ou pelo rateio'}</div></div>
      <div class="metrica ${t.saldo >= 0 ? 'destaque' : 'alerta'}"><div class="rotulo">Saldo</div>
        <div class="valor ${classeSaldo(t.saldo)}">${fmtReal(t.saldo)}</div><div class="nota">prêmios − gasto</div></div>
    </div>`;

  // Contra o acaso: quantas faixas eram de esperar para o mesmo volume de apostas.
  const acaso = t.conferido ? `<div class="aviso" style="margin-top:14px">
      <strong>Contra o acaso.</strong> Nos ${fmt(t.conferido)} jogo(s) conferido(s) você teve
      ${fmt(t.faixas.quadra)} quadra(s), ${fmt(t.faixas.quina)} quina(s) e ${fmt(t.faixas.sena)} sena(s).
      O acaso previa ${fmtEsperado(t.esperado.quadra)} quadra(s), ${fmtEsperado(t.esperado.quina)} quina(s)
      e ${fmtEsperado(t.esperado.sena)} sena(s) para o mesmo número de apostas simples.
    </div>` : '';

  const linhas = (umAno ? r.por_mes : r.por_ano).map(g => `<tr>
      <td>${umAno ? `${MESES_LONGOS[g.mes - 1]}` : g.ano}</td>
      <td class="num">${fmt(g.jogos)}${g.virada ? `<div class="cad-obs">${g.virada} na Virada</div>` : ''}</td>
      <td class="num">${fmtReal(g.gasto)}</td>
      <td class="num">${fmtReal(g.premios)}</td>
      <td class="num ${classeSaldo(g.saldo)}">${fmtReal(g.saldo)}</td>
      <td class="num">${g.max_acertos ?? '—'}</td>
      <td class="num">${fmt(g.faixas.quadra)} / ${fmt(g.faixas.quina)} / ${fmt(g.faixas.sena)}</td>
    </tr>`).join('');

  return `${metricas}${acaso}
    <h3 class="secao-titulo">${umAno ? 'Por mês' : 'Por ano'}</h3>
    <div class="rolavel"><table>
      <thead><tr><th>${umAno ? 'Mês' : 'Ano'}</th><th>Jogos</th><th>Gasto</th><th>Prêmios</th><th>Saldo</th>
        <th title="Mais acertos num jogo">Máx.</th><th title="Apostas simples premiadas: quadra / quina / sena">4 / 5 / 6</th></tr></thead>
      <tbody>${linhas}</tbody></table></div>`;
}

function situacaoJogo(j) {
  if (j.situacao === 'aguardando') return '<span class="selo info">aguardando resultado</span>';
  if (j.situacao === 'sem_concurso') return '<span class="selo">sem concurso</span>';
  const k = j.acertos.length;
  const fx = j.faixas;
  const partes = [];
  if (fx.sena) partes.push(`${fx.sena} sena`);
  if (fx.quina) partes.push(`${fx.quina} quina`);
  if (fx.quadra) partes.push(`${fx.quadra} quadra`);
  return `<span class="selo ${partes.length ? 'ok' : ''}">${k} acerto(s)</span>`
    + (partes.length ? `<div><span class="selo premio">${partes.join(' · ')}</span></div>` : '');
}

function renderJogosCaderno(r) {
  const grupos = new Map();
  r.jogos.forEach(j => {
    const chave = `${j.ano}-${dd(j.mes)}`;
    if (!grupos.has(chave)) grupos.set(chave, []);
    grupos.get(chave).push(j);
  });
  const resumoMes = new Map(r.por_mes.map(g => [`${g.ano}-${dd(g.mes)}`, g]));

  return [...grupos.entries()].map(([chave, jogos]) => {
    const g = resumoMes.get(chave);
    const [ano, mes] = chave.split('-').map(Number);
    return `<h3 class="cad-mes-titulo">${MESES_LONGOS[mes - 1]} de ${ano}
        <span class="cad-mes-total">${fmt(g.jogos)} jogo(s) · gasto ${fmtReal(g.gasto)} · prêmios ${fmtReal(g.premios)}</span></h3>
      <div class="rolavel"><table>
        <thead><tr><th>Concurso</th><th>Dezenas</th><th>Resultado</th><th>Valor</th><th>Prêmio</th><th></th></tr></thead>
        <tbody>${jogos.map(j => {
          const acertos = new Set(j.acertos);
          const conferido = j.situacao === 'conferido';
          const bolas = j.dezenas.map(n => `<span class="bola sm ${conferido && !acertos.has(n) ? 'apagada' : classeDezena(n)}${acertos.has(n) ? ' acerto' : ''}">${dd(n)}</span>`).join('');
          const concurso = j.concurso
            ? `${j.concurso}${j.data_sorteio ? `<div class="cad-obs">${dataBR(j.data_sorteio)}</div>` : ''}`
            : '—';
          const valor = j.valor_pago !== null ? fmtReal(j.valor_pago)
            : j.valor_estimado !== null ? `${fmtReal(j.valor_estimado)}<div class="cad-obs">estimado</div>` : '—';
          const premio = j.premio !== null ? fmtReal(j.premio)
            : j.premio_pendente ? '<div class="cad-obs">prêmio ainda não divulgado</div>'
            : j.premio_estimado ? `${fmtReal(j.premio_estimado)}<div class="cad-obs">pelo rateio</div>` : '—';
          return `<tr>
            <td class="num">${concurso}${j.tipo === 'virada' ? '<div><span class="selo virada">Virada</span></div>' : ''}${j.cota ? `<div class="cad-obs">bolão ${escapar(j.cota)}</div>` : ''}</td>
            <td><div class="jogo">${bolas}</div>
              ${j.observacao ? `<div class="cad-obs">${escapar(j.observacao)}</div>` : ''}</td>
            <td>${situacaoJogo(j)}</td>
            <td class="num">${valor}</td>
            <td class="num">${premio}</td>
            <td class="cad-acoes">
              <button class="botao-sutil" type="button" data-cad-editar="${j.id}" title="Editar jogo #${j.id}" aria-label="Editar jogo #${j.id}">✎</button>
              <button class="botao-sutil" type="button" data-cad-cartela="${j.dezenas.join(',')}" title="Levar para a cartela" aria-label="Levar o jogo #${j.id} para a cartela">▦</button>
              <button class="botao-lixeira" type="button" data-cad-remover="${j.id}" title="Apagar jogo #${j.id}" aria-label="Apagar jogo #${j.id}">🗑</button>
            </td></tr>`;
        }).join('')}</tbody></table></div>`;
  }).join('');
}

async function importarCsvCaderno(evento) {
  const arquivo = evento.target.files?.[0];
  evento.target.value = '';
  if (!arquivo) return;
  try {
    const texto = await arquivo.text();
    const r = await post('/caderno/importar', { csv: texto });
    torrada(`${fmt(r.importados)} jogo(s) importado(s) para o caderno.`);
    carregarCaderno();
  } catch (erro) {
    torrada(erro.message, 'erro');
  }
}

/* ========================================================== DADOS/MOTORES */
/* Quanto volta, em média, a cada aposta no próximo concurso. */
async function carregarValorAposta() {
  const v = (await api('/valor-aposta').catch(() => null))?.valor;
  $('#cartao-valor').hidden = !v;
  if (!v) return;
  const h = v.historico;
  $('#valor-aposta').innerHTML = `
    <p class="cartao-sub">De cada ${fmtReal(v.preco)} apostados no concurso ${fmt(v.concurso)}, voltam em prêmios, na média de todos os apostadores:</p>
    <div class="metricas">
      <div class="metrica destaque"><div class="rotulo">Volta em média</div>
        <div class="valor" style="font-size:19px">${fmtReal(v.retorno.min * v.preco)} a ${fmtReal(v.retorno.max * v.preco)}</div></div>
      <div class="metrica"><div class="rotulo">Não ganhar nada</div>
        <div class="valor" style="font-size:19px">${fmtDec((1 - v.chance_premio) * 100, 2)}%</div></div>
      <div class="metrica"><div class="rotulo">Chance de sena</div>
        <div class="valor" style="font-size:15px">1 em ${fmt(Math.round(1 / v.chance_sena))}</div></div>
    </div>
    <div class="aviso" style="margin-top:14px">A média não é o que você recebe: quase toda aposta volta zero, e a sena puxa o número.
      Escolher outras dezenas não muda a chance de ganhar. ${v.tipo === 'comum'
    ? `Nos últimos ${fmt(h.concursos)} concursos comuns, a faixa acertou em ${fmt(Math.round(h.retorno_na_faixa * 100))}%.`
    : 'Há poucos concursos especiais para comparar, então a faixa é larga e pode errar.'}
      18+. Loteria é gasto com diversão, não investimento.</div>`;
}

/* Resultados novos: quem busca é o servidor (Caixa e, se ela falhar, a reserva).
   Sem `manual`, ele só consulta se a busca automática estiver ligada (Docker). */
let marcaResultados = null;   // o que o banco tinha na última consulta
async function atualizarResultados(manual = false) {
  let r;
  try {
    r = await api('/resultados/atualizar', { method: 'POST', body: JSON.stringify({ manual }) });
  } catch (erro) {
    if (manual) torrada(erro.message, 'erro');
    return;
  }
  // Outra aba, ou o próprio servidor, pode ter gravado antes: a marca conta que o banco mudou.
  const mudou = marcaResultados !== null && r.marca !== marcaResultados;
  marcaResultados = r.marca;
  if (r.gravados.length || mudou) {
    const novos = r.gravados.length ? r.gravados : [r.ultimo];
    conferirAcertos(r).catch(() => {});
    torrada(novos.length === 1 ? `Chegou o resultado do concurso ${novos[0]}.` : `Chegaram ${novos.length} resultados novos.`);
    await montarMatriz().catch(() => {});   // depois de uma Virada, muda quem é inédita (★)
    pintarSelecao();
    carregarUltimoConcurso();
    carregarStatus();
    carregarValorAposta();
    carregarVirada();
    carregarAnosMolduras();
    if (caderno.dados) carregarCaderno();
  } else conferirAcertos(r).catch(() => {});
  if (manual && !r.gravados.length && !mudou) {
    torrada(r.erro ? 'Não consegui buscar agora: a Caixa e a reserva não responderam.' : 'Resultados em dia.',
      r.erro ? 'erro' : 'ok');
  }
}

/* Pop-up dos acertos: o mesmo do app do celular (/app/acertos.js), com os jogos do PC. */
const CHAVE_VISTO = 'megasena-acertos-visto', CHAVE_AVISAR = 'megasena-avisar';
const avisarLigado = () => 'Notification' in window && Notification.permission === 'granted'
  && localStorage.getItem(CHAVE_AVISAR) === '1';

async function jogosParaConferir() {
  const [cad, sal] = await Promise.all([api('/caderno').catch(() => null), api('/jogos').catch(() => null)]);
  return [
    ...(cad?.jogos ?? []).filter(j => j.concurso).map(j => ({ dezenas: j.dezenas, concurso: j.concurso, criado: null,
      cota: j.cota, origem: j.cota ? `Caderno · bolão ${j.cota}` : 'Caderno' })),
    ...(sal?.jogos ?? []).map(j => ({ dezenas: [...j.numeros].sort((a, b) => a - b), concurso: null, cota: null, origem: 'Jogo salvo',
      criado: String(j.data).slice(0, 10).split('/').reverse().join('-') })),   // 'dd/mm/aaaa hh:mm:ss'
  ];
}

/* Abre o pop-up se há resultado que a pessoa ainda não viu e jogo dela nele. */
async function conferirAcertos(r) {
  if (!r.ultimo) return;
  const visto = Number(localStorage.getItem(CHAVE_VISTO)) || (r.gravados.length ? Math.min(...r.gravados) - 1 : r.ultimo);
  localStorage.setItem(CHAVE_VISTO, Math.max(visto, r.ultimo));
  if (r.ultimo <= visto) return;
  const { mostrarAcertos, cruzar } = await import('/app/acertos.js');
  const jogos = await jogosParaConferir(), lista = [];
  for (let n = r.ultimo; n > Math.max(visto, r.ultimo - 5); n--) {
    const c = await api(`/resultado?numero=${n}`).catch(() => null);
    if (c && cruzar(c, jogos).length) lista.push(c);
  }
  if (!lista.length) return;
  mostrarAcertos(lista, jogos);
  if (document.hidden && avisarLigado()) {
    const n = cruzar(lista[0], jogos)[0].acertos.length;
    const aviso = new Notification(`Mega-Sena ${lista[0].numero}: ${lista[0].dezenas.map(dd).join(' ')}`,
      { body: `Seu melhor jogo fez ${n} ${n === 1 ? 'acerto' : 'acertos'}. Clique para ver.`, icon: '/app/icones/icone-192.png', tag: 'resultado' });
    aviso.onclick = () => { window.focus(); aviso.close(); };
  }
}

async function verAcertos() {
  const { mostrarAcertos } = await import('/app/acertos.js');
  const r = await api('/resultado').catch(erro => { torrada(erro.message, 'erro'); return null; });
  if (r) mostrarAcertos([r], await jogosParaConferir());
}

function pintarAvisar() {
  const botao = $('#b-avisar');
  botao.hidden = !('Notification' in window) || !window.isSecureContext || Notification.permission === 'denied';
  botao.textContent = avisarLigado() ? 'Desligar o aviso' : 'Avisar com esta página em segundo plano';
}
async function alternarAvisar() {
  if (avisarLigado()) localStorage.removeItem(CHAVE_AVISAR);
  else if (await Notification.requestPermission() === 'granted') {
    localStorage.setItem(CHAVE_AVISAR, '1');
    torrada('Aviso ligado. Deixe esta página aberta, mesmo em outra aba.');
  }
  pintarAvisar();
}

async function carregarStatus() {
  const s = await api('/status').catch(() => null);
  if (!s) return;
  estado.status = s;

  // seletor de motor
  const sel = $('#sel-backend');
  sel.innerHTML = s.disponiveis
    .map(n => `<option value="${n}"${n === s.backend_atual ? ' selected' : ''}>${n}</option>`).join('');

  const atual = s.backends.find(b => b.nome === s.backend_atual);
  $('#selo-backend').className = 'selo ok';
  $('#selo-backend').innerHTML = `<i class="ponto-status"></i>${escapar(atual?.linguagem || '')}`;

  // motores
  $('#lista-backends').innerHTML = s.backends.map(b => `
    <div style="padding:13px 0;border-bottom:1px solid var(--borda)">
      <div style="display:flex;align-items:center;gap:9px;margin-bottom:5px">
        <span class="selo ${b.disponivel ? 'ok' : 'erro'}">
          <i class="ponto-status"></i>${b.disponivel ? 'pronto' : 'ausente'}</span>
        <strong>${escapar(b.linguagem)}</strong>
        <span style="color:var(--tinta-suave);font-size:12px">${escapar(b.papel)}</span>
      </div>
      <div style="font-size:12px;color:var(--tinta-suave);font-family:var(--mono);word-break:break-word">
        ${escapar(b.detalhe)}</div>
    </div>`).join('') + `
    <div class="aviso info" style="margin-top:16px">
      Nenhum motor é obrigatório: o Python é a implementação de referência e está sempre
      disponível. C++ acelera a enumeração, Julia acrescenta intervalo de confiança na
      simulação e R traz os testes de hipótese canônicos.
    </div>`;

  // histórico importado
  $('#info-historico').innerHTML = s.historico
    ? `<div class="metricas">
         <div class="metrica destaque"><div class="rotulo">Sorteios importados</div>
           <div class="valor">${fmt(s.historico.total)}</div></div>
         <div class="metrica"><div class="rotulo">Concursos</div>
           <div class="valor" style="font-size:19px">${s.historico.concurso_inicial} – ${s.historico.concurso_final}</div></div>
         <div class="metrica"><div class="rotulo">Importado em</div>
           <div class="valor" style="font-size:15px">${escapar(s.historico.importado_em || '—')}</div></div>
       </div>
       <div style="margin-top:12px;font-size:13px;color:var(--tinta-media)">
         Por aba: ${Object.entries(s.historico.por_aba || {})
           .map(([aba, qtd]) => `<strong>${escapar(aba)}</strong> ${qtd}`).join(' · ')}
       </div>`
    : '<div class="aviso">Nenhum histórico importado ainda. Clique em <strong>Importar planilha</strong>.</div>';

  $('#lista-planilhas').innerHTML = s.planilhas.length
    ? s.planilhas.map(p => `<div style="font-family:var(--mono);font-size:13px;padding:5px 0">${escapar(p)}</div>`).join('')
    : '<div style="font-size:13px;color:var(--tinta-suave)">Coloque planilhas .xlsx, .xlsm ou .csv em <code>data/planilhas/</code>.</div>';

  preencherAnos(s.historico);

  // rótulo da fonte na aba de análise
  $('#txt-fonte-analise').textContent = s.historico
    ? `Histórico com ${fmt(s.historico.total)} sorteios reais (concursos ${s.historico.concurso_inicial}–${s.historico.concurso_final}) e ${s.jogos_salvos} jogo(s) salvo(s).`
    : `Nenhum histórico importado. Você tem ${s.jogos_salvos} jogo(s) salvo(s).`;
}

async function importarPlanilha() {
  const r = await comCarregamento($('#b-importar'), () => post('/importar', {}));
  if (!r) return;
  torrada(`${fmt(r.lidos_das_planilhas)} sorteios lidos de ${r.arquivo}. Banco SQL com ${fmt(r.total)} concursos (${r.concurso_inicial}–${r.concurso_final}).`);
  carregarStatus();
}

async function carregarProbabilidades() {
  const r = await api('/probabilidades').catch(() => null);
  if (!r) { $('#tab-probabilidades').innerHTML = ''; return; }

  $('#tab-probabilidades').innerHTML = `
    <table><thead><tr><th>Acertos</th><th class="num">1 em</th><th class="num">Probabilidade</th></tr></thead>
    <tbody>${r.faixas.filter(f => f.um_em < 1e9).map(f => `
      <tr><td>${escapar(f.faixa)}</td>
      <td class="num">${fmt(Math.round(f.um_em))}</td>
      <td class="num">${fmtDec(f.probabilidade * 100, 6)}%</td></tr>`).join('')}
    </tbody></table>
    <p class="dica" style="margin-top:12px">
      Com 1.000 bilhetes distintos, a chance de sena é
      ${fmtDec(r.multiplos_jogos.find(m => m.jogos === 1000).probabilidade * 100, 6)}%.
    </p>`;
}

/* =================================================================== ABAS */
function trocarAba(idPainel) {
  $$('.aba').forEach(a => a.setAttribute('aria-selected', String(a.dataset.painel === idPainel)));
  $$('.painel').forEach(p => { p.hidden = p.id !== idPainel; });
}

/* ================================================================= EVENTOS */
function ligarEventos() {
  $('#matriz').addEventListener('click', evento => {
    const botao = evento.target.closest('.dezena');
    if (botao) alternarDezena(Number(botao.dataset.n));
  });
  $('#b-ver-acertos').addEventListener('click', () => verAcertos());
  $('#b-avisar').addEventListener('click', alternarAvisar);
  pintarAvisar();
  $('#b-atualizar').addEventListener('click', async evento => {
    const botao = evento.currentTarget;
    botao.disabled = true;
    await atualizarResultados(true);
    botao.disabled = false;
  });
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') atualizarResultados();
  });
  // Página parada na tela durante o sorteio: consulta de novo a cada 5 minutos.
  setInterval(() => {
    if (document.visibilityState === 'visible' || avisarLigado()) atualizarResultados();
  }, 5 * 60_000);

  $$('.aba').forEach(aba => aba.addEventListener('click', () => trocarAba(aba.dataset.painel)));

  $('#f-concurso').addEventListener('submit', pesquisarConcurso);
  $('#f-concurso').addEventListener('click', evento => {
    if (evento.target.closest('[data-plotar]')) plotarConcurso(estado.pesquisado);
    else if (evento.target.closest('[data-tirar]')) plotarConcurso(null);
  });
  $('#res-analise').addEventListener('click', clicarExtremos);
  $('#res-analise').addEventListener('click', clicarMolduras);
  $('#res-anos').addEventListener('click', clicarAnos);
  $('#res-anos').addEventListener('change', mudarComparacao);
  $('#b-limpar').addEventListener('click', () => {
    estado.selecionadas.clear();
    renderSelecao();
    pintarMatriz({});
  });

  // a caixa aparece em Jogar e em Buscar: é a mesma regra, então as duas andam juntas
  $$('.c-bonus').forEach(caixa => caixa.addEventListener('change', () => {
    estado.regraBonus = caixa.checked;
    $$('.c-bonus').forEach(c => { c.checked = caixa.checked; });
    $('#res-validacao').innerHTML = '';   // o jogo foi validado com a outra regra
  }));

  $('#b-aleatorio').addEventListener('click', e => sortearSeis(e.currentTarget));

  $('#b-sugerir-pool').addEventListener('click', () => {
    // conjunto equilibrado: cobre Virada, top10, bottom10 e os três tipos de dezena
    const fora = new Set(excluidas());
    const m = estado.matriz.filter(d => !fora.has(d.n));
    const pega = (filtro, qtd) => m.filter(filtro).sort(() => Math.random() - .5).slice(0, qtd).map(d => d.n);
    const nums = new Set([
      ...pega(d => d.virada, 2),
      ...pega(d => d.top10, 3),
      ...pega(d => d.bot10, 3),
      ...pega(d => d.primo, 3),
      ...pega(d => d.par && !d.primo, 3),
      ...pega(d => !d.par && !d.primo, 3),
    ]);
    for (const n of pega(() => true, m.length)) { if (nums.size >= 15) break; nums.add(n); }
    estado.selecionadas = new Set([...nums].slice(0, 15));
    renderSelecao();
    trocarAba('p-buscar');
    torrada(fora.size ? `Conjunto de ${estado.selecionadas.size} dezenas sugerido, sem as excluídas.`
      : 'Conjunto de 15 dezenas sugerido — cobre todos os grupos exigidos pelas regras.');
  });

  $('#b-validar').addEventListener('click', validarJogo);
  $('#b-salvar-jogo').addEventListener('click', salvarJogoAtual);

  $('#i-pool').addEventListener('input', atualizarDicaPool);

  // Regra 10: ímpares e primos, cada um "livre" ou de 0 a 3.
  [['#seg-impares', 'imparesExato'], ['#seg-primos', 'primosExato']].forEach(([sel, chave]) => {
    $(sel).addEventListener('click', evento => {
      const botao = evento.target.closest('button');
      if (!botao) return;
      $$(sel + ' button').forEach(b => b.setAttribute('aria-pressed', String(b === botao)));
      estado[chave] = botao.dataset.valor === '' ? null : Number(botao.dataset.valor);
    });
  });

  $('#s-regra').addEventListener('change', evento => {
    estado.regraOpcional = evento.target.value || null;
    $('#campo-impares').hidden = estado.regraOpcional !== 'impares';
  });

  $('#b-combinar').addEventListener('click', combinar);
  $('#b-simular').addEventListener('click', simular);
  $('#b-desdobrar').addEventListener('click', desdobrar);
  $('#i-desdobrar').addEventListener('keydown', evento => { if (evento.key === 'Enter') desdobrar(); });
  $('#res-desdobrar').addEventListener('click', evento => {
    const botao = evento.target.closest('button');
    if (botao?.dataset.salvar) salvarUm(botao, 'web-desdobramento');
    else if (botao?.id === 'b-mais-desdobrar') maisDesdobrados(botao);
  });
  $('#sel-ano-mc').addEventListener('change', mudarAnoMC);
  $('#b-diagnosticar').addEventListener('click', diagnosticar);

  $('#b-analisar-historico').addEventListener('click', e => analisar('historico', e.currentTarget));
  $('#b-analisar-salvos').addEventListener('click', e => analisar('salvos', e.currentTarget));
  $('#b-analisar-simulado').addEventListener('click', e => analisar('simulado', e.currentTarget));
  $('#sel-ano-analise').addEventListener('change', trocarAnoAnalise);
  $('#cartao-grafo').addEventListener('click', clicarGrafo);
  $('#f-grafo').addEventListener('submit', abrirNoGrafo);
  $('#sel-grafo').addEventListener('change', e => passarPor(e.target.value));
  $('#b-repeticao').addEventListener('click', e => testarRepeticao(e.currentTarget));
  $('#b-inferencia').addEventListener('click', e => rodarInferencia(e.currentTarget));
  $('#b-bayes').addEventListener('click', e => rodarBayes(e.currentTarget));
  $('#b-markov').addEventListener('click', e => rodarMarkov(e.currentTarget));

  $('#b-importar').addEventListener('click', importarPlanilha);

  $('#sel-backend').addEventListener('change', async evento => {
    try {
      const r = await post('/backend', { nome: evento.target.value });
      torrada(`Motor alterado para ${r.linguagem}.`);
      carregarStatus();
    } catch (erro) {
      torrada(erro.message, 'erro');
      carregarStatus();
    }
  });
}

/* Confere se o app.css carregado combina com este app.js. O index.html
   esconde os traços da grade por padrão e só o app.css atual os mostra; se
   continuarem ocultos, o navegador usou uma folha de estilo velha (cache) ou
   ela não carregou. Recarrega a página uma vez; se não resolver, avisa. */
function conferirEstilos() {
  const traco = $('#matriz .traco');
  if (!traco || getComputedStyle(traco).display !== 'none') {
    sessionStorage.removeItem('megasena-recarregou-css');
    return;
  }
  if (!sessionStorage.getItem('megasena-recarregou-css')) {
    sessionStorage.setItem('megasena-recarregou-css', '1');
    location.reload();
    return;
  }
  torrada('A folha de estilo parece desatualizada. Recarregue com Ctrl+F5.', 'erro');
}

/* =================================================================== INÍCIO */
(async function iniciar() {
  ligarEventos();
  try {
    await montarMatriz();
    conferirEstilos();
    renderSelecao();
    carregarUltimoConcurso();
    ligarExclusao().catch(erro => torrada(`Excluir dezenas indisponível: ${erro.message}`, 'erro'));
    ligarSugestoes().catch(erro => torrada(`Sugestões indisponíveis: ${erro.message}`, 'erro'));
  } catch (erro) {
    torrada(`Falha ao carregar a matriz: ${erro.message}`, 'erro');
  }
  carregarStatus();
  carregarSalvos();
  iniciarCaderno();
  carregarProbabilidades();
  carregarAnosMC();
  carregarValorAposta();
  carregarVirada();
  carregarAnosMolduras();
  atualizarResultados();
})();

/* ==================================================== ROLETA (página /roleta) */
// A roleta roda num quadro na aba Roleta e chama isto para mandar o jogo à cartela.
window.levarJogoParaJogar = dezenas => {
  estado.selecionadas = new Set(dezenas);
  renderSelecao();
  trocarAba('p-jogar');
};

/* ================================== ADMINISTRADOR (página /administrador) */
// Só no próprio PC: fora dele o servidor recusa o painel (web/admin_site.py).
$('#aba-admin').hidden = !['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname);
// O painel roda num quadro e chama isto depois de salvar combinações por score.
window.recarregarSalvos = () => { carregarSalvos(); carregarStatus(); };
