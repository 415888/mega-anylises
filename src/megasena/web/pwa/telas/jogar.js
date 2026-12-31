// Aba Jogar: próximo sorteio, seu jogo com alertas, cartela 10x6, último resultado.
import { motor, getMemo, ultimoResultado } from '../motor.js';
import { salvos, soltos } from '../local.js';
import { doLink } from '../link-cartela.js';
import { criarSugestoes } from '../sugestao.js';
import { criarExclusao, sortearSem } from '../exclusao.js';
import { lerPerfil, blocoPerfil, podeSalvar } from '../perfil.js';
import { e, pad, fmt, reais, reaisCurto, dataBR, tipo, nomeTipo, bola, bolas, avisar, carregando, compartilhar, PRIMOS } from '../util.js';

export const titulo = 'Jogar';

const MAX_SEL = 20;
let ctx, main;
let matriz = null;      // flags por dezena (virada, top10, bot10)
let ultimo = null;      // último concurso (com rateio)
let alerta = { completos: [], parciais: [], restritas: [], bloqueadas: [] };
let validacao = null;   // resposta do /api/validate para o jogo atual
let perfil = null;      // { chave, dados }: resposta do /api/perfil para as 6 dezenas marcadas
let sugestoes;          // quadrantes acesos na cartela (sugestao.js)
let exclusao;           // dezenas riscadas pela pessoa (exclusao.js)
let pedidoAlerta = 0;
let tmAlerta;

export async function render(el, app) {
  ctx = app; main = el;
  validacao = null;
  abrirLink();
  main.innerHTML = `
    <section class="card escuro" aria-label="Próximo sorteio" id="proximo">${carregando('Lendo o banco…')}</section>
    <section class="card" aria-label="Quanto vale a aposta" id="valor" hidden></section>
    <section class="card" aria-label="Seu jogo" id="seu-jogo"></section>
    <section class="card" aria-label="Sugestões de quadrantes" id="sugestoes"></section>
    <section class="card" aria-label="Excluir dezenas" id="exclusao"></section>
    <section class="card" aria-label="Cartela" id="cartela" style="padding:16px 10px"></section>
    <section class="card" aria-label="Último resultado" id="ultimo"></section>
    <section class="card" aria-label="Probabilidades exatas" id="probs"></section>`;
  main.onclick = clique;
  main.onchange = (ev) => { 
    if (ev.target.id !== 'bonus') return;
    ctx.regraBonus = ev.target.checked;
    validacao = null;   // o jogo foi validado com a outra regra
    desenharJogo();
  };
  exclusao = criarExclusao({
    raiz: document.getElementById('exclusao'),
    selecao: () => ctx.sel,
    marcar: mudarSel,
    pintar: desenharCartela,
    sortear: gerar,
    avisar: (texto) => avisar(texto, 5000),
    botao: { principal: 'btn', neutro: 'btn o' },
  });
  sugestoes = criarSugestoes({
    raiz: document.getElementById('sugestoes'),
    estado: ctx.sugestao ??= {},
    post: (rota, dados) => motor.post(`/api${rota}`, dados),
    selecao: () => ctx.sel,
    marcar: (dezenas) => { mudarSel(dezenas); soltos.adicionar(dezenas, 'gerar'); },
    regras: () => ({ regra_bonus: ctx.regraBonus, excluir: exclusao.lista() }),
    pintar: desenharCartela,
    avisar: (texto) => avisar(texto, 5000),
    botao: { principal: 'btn', neutro: 'btn o' },
  });
  exclusao.conferir();
  desenharJogo();
  desenharCartela();
  carregarBase();
  atualizarAlerta();
}

/** `#/jogar?d=05-12-…` (link do assistente de IA) abre a cartela já marcada. */
function abrirLink() {
  const consulta = location.hash.split('?')[1];
  if (!consulta) return;
  // Tira as dezenas do endereço: recarregar a página não desfaz o que a pessoa mudar depois.
  history.replaceState(null, '', '#/jogar');
  const dezenas = doLink(consulta);
  if (!dezenas) { avisar('O link da cartela está incompleto ou foi alterado.', 5000); return; }
  if (ctx.sel.length === 6) soltos.adicionar(ctx.sel, 'cartela');   // o jogo que estava marcado não se perde
  ctx.definirSel(dezenas);
  avisar(`Cartela marcada pelo link: ${dezenas.map(pad).join(' ')}.`, 5000);
}

/** Chegou resultado novo: refaz o que depende do último concurso, sem mexer na seleção. */
export function atualizar() {
  if (!document.getElementById('proximo')) return;
  perfil = null;   // depois de uma Virada, muda quem é inédita
  carregarBase();
  atualizarAlerta();
}

async function carregarBase() {
  try {
    ultimo = await ultimoResultado();
    if (!document.getElementById('proximo')) return;
    desenharProximo();
    desenharCartela();
    desenharUltimo();
    const m = await getMemo('/api/matriz');
    matriz = new Map(m.dezenas.map((d) => [d.n, d]));
    desenharCartela();
  } catch (err) {
    const el = document.getElementById('proximo');
    if (el && !ultimo) el.innerHTML = `<p class="sub">Não consegui ler o banco: ${e(err.message)}</p>`;
  }
  try {
    desenharValor((await getMemo('/api/valor-aposta')).valor);
  } catch { /* opcional */ }
  try {
    const p = await getMemo('/api/probabilidades');
    desenharProbs(p);
  } catch { /* opcional */ }
}

// ------------------------------------------------------------------ desenho
function desenharProximo() {
  const el = document.getElementById('proximo');
  if (!el || !ultimo) return;
  el.innerHTML = `
    <div class="linha" style="align-items:flex-start">
      <div><p class="rot">Próximo sorteio</p>
        <p style="margin:4px 0 0;font:700 20px var(--titulo)">Concurso ${fmt(ultimo.numero + 1)}</p></div>
      <div style="text-align:right"><p class="sub" style="font-size:12px">Estimativa</p>
        <p style="margin:2px 0 0;font:700 20px var(--titulo);color:var(--lima)">${e(reaisCurto(ultimo.estimativa_proximo))}</p></div>
    </div>
    <div class="bolas">${'<span class="bola fantasma">?</span>'.repeat(6)}</div>`;
}

/** Quanto volta, em média, a cada aposta: com faixa, porque a venda só se sabe depois. */
function desenharValor(v) {
  const el = document.getElementById('valor');
  if (!el) return;
  el.hidden = !v;
  if (!v) return;
  const r = v.retorno, g = v.ganhadores_sena, h = v.historico;
  const especial = v.tipo !== 'comum';
  el.innerHTML = `
    <div><h2 class="h2">Quanto vale a aposta hoje?</h2>
      <p class="sub">De cada ${reais(v.preco)} apostados no concurso ${fmt(v.concurso)}, voltam em prêmios, na média de todos os apostadores:</p></div>
    <p style="margin:0;font:700 24px var(--titulo)">${reais(r.min * v.preco)} a ${reais(r.max * v.preco)}</p>
    <div class="lv"><span>Chance de não ganhar nada</span><b>${fmt((1 - v.chance_premio) * 100, 2)}%</b></div>
    <div class="lv"><span>Chance de sena com 6 dezenas</span><b>1 em ${fmt(1 / v.chance_sena)}</b></div>
    <p class="sub">A média não é o que você recebe: quase toda aposta volta zero, e a sena puxa o número. Escolher outras dezenas não muda a chance de ganhar.</p>
    <details><summary>Como é a conta</summary>
      <p class="sub">Prêmio estimado de ${e(reaisCurto(v.premio_estimado))} e venda de ${e(reaisCurto(v.venda.min))} a ${e(reaisCurto(v.venda.max))}, estimada por ${especial ? 'concursos especiais anteriores' : 'concursos comuns parecidos'}.
        Com essa venda, o esperado é ter de ${fmt(g.min, 1)} a ${fmt(g.max, 1)} ganhadores da sena: quanto mais gente joga, mais o prêmio se divide.</p>
      <p class="sub">${especial ? 'Há poucos concursos especiais para comparar, então a faixa é larga e pode errar.'
    : `Testada nos últimos ${fmt(h.concursos)} concursos comuns, a faixa acertou em ${fmt(h.retorno_na_faixa * 100)}% deles.`}
        Nos concursos comuns recentes, a mediana foi ${reais(h.retorno_mediano * v.preco)} de volta a cada ${reais(v.preco)}.</p></details>
    <p class="sub">18+. Loteria é gasto com diversão, não investimento.</p>`;
}

function analisar() {
  const sel = ctx.sel;
  const jaSaiu = new Set(alerta.completos.flatMap((c) => c.dezenas));
  const quase = new Set();
  const restr = new Set();
  const bloq = new Map(); // dezena -> concurso que ela fecharia
  for (const p of alerta.parciais) p.acertos.forEach((n) => { if (sel.includes(n)) quase.add(n); });
  for (const r of alerta.restritas) {
    if (r.faixa === 'quina') r.faltam.forEach((n) => bloq.set(n, r));
    else r.faltam.forEach((n) => restr.add(n));
  }
  return { jaSaiu, quase, restr, bloq };
}

function desenharJogo() {
  const el = document.getElementById('seu-jogo');
  if (!el) return;
  const sel = ctx.sel;
  const seis = Array.from({ length: 6 }, (_, i) => (sel[i]
    ? `<span class="bola ${tipo(sel[i])} novo">${pad(sel[i])}</span>`
    : '<span class="bola vazia">?</span>')).join('');
  const sena = alerta.completos;
  const parciais = alerta.parciais.slice(0, 3);
  const nq = alerta.parciais.filter((p) => p.acertos.length === 5).length;
  const nd = alerta.parciais.length - nq;
  const resumo = [nq ? `${nq} ${nq > 1 ? 'quinas' : 'quina'}` : '', nd ? `${nd} ${nd > 1 ? 'quadras' : 'quadra'}` : '']
    .filter(Boolean).join(' e ');
  const podeValidar = sel.length === 6 && !sena.length;

  let html = `<div><h2 class="h2">Seu jogo</h2><p class="sub">${sel.length
    ? `${sel.length} ${sel.length === 1 ? 'dezena selecionada' : 'dezenas selecionadas'}`
    : 'Toque na cartela ou gere 6 dezenas.'}</p></div>
    <div class="bolas">${seis}</div>`;
  if (sel.length > 6) html += `<p class="sub">+ ${sel.length - 6} dezenas no conjunto: veja todas as apostas em <a href="#/desdobrar">Desdobrar</a> ou filtre em <a href="#/buscar">Buscar</a>.</p>`;
  if (sena.length) {
    html += `<div class="alerta sena" role="alert"><p class="titulo">Este jogo já saiu!</p>
      ${sena.map((c) => `<div class="fila"><b style="font-size:14px">Concurso ${fmt(c.numero)}</b><span class="tag">${c.ano}</span></div>`).join('')}
      <p style="margin:0;font-size:12px">Uma sena repetida nunca aconteceu na Mega-Sena. Troque ao menos uma dezena.</p></div>`;
  } else if (parciais.length) {
    html += `<div class="alerta parcial"><p style="margin:0;font-size:14px"><b>Já saíram ${e(resumo)} com estas dezenas</b>
      <span class="sub">(em ${fmt(alerta.total_concursos || 0)} concursos)</span></p>
      ${parciais.map((p) => {
        const quina = p.acertos.length === 5;
        const nota = quina ? `⛔ ${pad(p.faltam[0])} bloqueada` : `faltam ${p.faltam.map(pad).join(' e ')}: no máximo uma`;
        return `<div class="item"><div class="fila"><b style="font-size:13px">Concurso ${fmt(p.numero)}</b>
          <span class="tag">${p.ano}</span><span class="sub" style="font-size:12px">${quina ? 'quina' : 'quadra'}</span></div>
          <div class="bolas esq">${p.dezenas.map((n) => (sel.includes(n) ? bola(n, 'pp') : `<span class="bola pp vazia">${pad(n)}</span>`)).join('')}</div>
          <p style="margin:0;font-size:12px;font-weight:600;color:${quina ? '#9A2A1B' : 'var(--sub)'}">${nota}</p></div>`;
      }).join('')}
      ${alerta.parciais.length > 3 ? `<p class="sub" style="font-size:12px">e mais ${alerta.parciais.length - 3} concursos.</p>` : ''}</div>`;
  }
  if (sel.length === 6 && perfil?.chave === sel.join()) html += blocoPerfil(perfil.dados);
  if (validacao) html += blocoValidacao(validacao);
  html += `<label class="check"><input type="checkbox" id="bonus" ${ctx.regraBonus ? 'checked' : ''}>
      <span>Regra bônus <span class="sub">· exatamente 1 dezena inédita da Virada (★)</span></span></label>
    <div class="grade2">
      <button type="button" class="btn o" data-acao="gerar">Gerar</button>
      <button type="button" class="btn" data-acao="validar" aria-disabled="${podeValidar ? 'false' : 'true'}">Validar e salvar</button>
      ${sel.length >= 6 ? `<button type="button" class="btn o" data-acao="anotar">Anotar no Caderno</button>
      <button type="button" class="btn o" data-acao="compartilhar">Compartilhar jogo</button>` : ''}
    </div>`;
  el.innerHTML = html;
}

function blocoValidacao(v) {
  if (!v.ok) {
    return `<div class="alerta erro" role="status"><b>Não passa nas regras</b><p style="margin:0;font-size:13px">${e(v.motivo)}</p></div>`;
  }
  return `<div class="alerta ok" role="status"><b>Passa nas regras${v.guardado ? ' e foi salvo' : ''}</b>
    <p style="margin:0;font-size:13px">Score regional ${fmt(v.score_regional, 2)} · score da análise ${fmt(v.score_analise, 2)}${v.padrao ? ` · padrão ${v.padrao.join('/')}` : ''}.
    ${v.guardado ? `Está em <a href="#/salvos">Salvos › ${e(v.guardado)}</a>.` : e(v.nota || '')}</p></div>`;
}

function desenharCartela() {
  const el = document.getElementById('cartela');
  if (!el) return;
  const sel = ctx.sel;
  const { jaSaiu, quase, restr, bloq } = analisar();
  const ult = new Set(ultimo?.dezenas || []);
  const cels = [];
  for (let n = 1; n <= 60; n++) {
    const on = sel.includes(n);
    const f = matriz?.get(n) || {};
    const marc = `${f.virada ? '★' : ''}${f.top10 ? '▲' : ''}${f.bot10 ? '▼' : ''}`;
    const cls = ['cel', tipo(n)];
    if (on && jaSaiu.has(n)) cls.push('saiu');
    else if (on && quase.has(n)) cls.push('quase');
    else if (!on && bloq.has(n)) cls.push('bloq');
    else if (!on && restr.has(n)) cls.push('restr');
    const fora = exclusao?.tem(n);
    if (fora) cls.push('excluida');
    const dica = sugestoes?.classe(n);
    if (dica) cls.push(...dica.split(' '));
    const aria = `Dezena ${n}, ${nomeTipo(n)}${bloq.has(n) && !on ? ', bloqueada' : ''}${fora ? ', excluída' : ''}${dica ? ', quadrante aceso' : ''}${marc ? `, ${marc}` : ''}`;
    cels.push(`<button type="button" class="${cls.join(' ')}" data-n="${n}" aria-pressed="${on}" aria-label="${e(aria)}">${pad(n)}${ult.has(n) ? '<i class="ult"></i>' : ''}${marc ? `<span class="marc" aria-hidden="true">${marc}</span>` : ''}</button>`);
  }
  const par = sel.filter((n) => n % 2 === 0).length;
  const prim = sel.filter((n) => PRIMOS.has(n)).length;
  const mold = sel.filter((n) => n <= 10 || n > 50 || n % 10 === 0 || n % 10 === 1).length;
  const top = sel.filter((n) => matriz?.get(n)?.top10).length;
  const bot = sel.filter((n) => matriz?.get(n)?.bot10).length;
  const noUlt = sel.filter((n) => ult.has(n)).length;
  const est = [['pares', par], ['ímpares', sel.length - par], ['primos', prim], [ultimo ? `no ${ultimo.numero}` : 'no último', noUlt],
    ['moldura', mold], ['centro', sel.length - mold], ['▲ top', top], ['▼ bottom', bot]];
  const ocup = new Set(sel.map((n) => matriz?.get(n)?.quadrante12)).size;
  const nota = sel.length !== 6 || ocup > 3 ? '' : ocup === 3 ? ' Raro: 3% dos jogos.' : ' Fora da regra: o máximo é 9 vazios.';
  const ano = new Date().getFullYear();
  el.innerHTML = `
    <div class="linha" style="padding:0 6px"><div><h2 class="h2">Cartela</h2>
      <p class="sub">${sel.length} ${sel.length === 1 ? 'dezena' : 'dezenas'} · soma ${sel.reduce((a, b) => a + b, 0)}</p></div>
      <button type="button" class="chip" data-acao="limpar">Limpar</button></div>
    <div class="cartela${exclusao?.ativo() ? ' excluindo' : ''}">
      <div class="cels${sugestoes?.acesa() ? ' com-luz' : ''}" role="group" aria-label="Dezenas de 1 a 60">${cels.join('')}</div>
      <i class="eixo v" aria-hidden="true"></i><i class="eixo h" aria-hidden="true"></i><i class="ret" aria-hidden="true"></i><i class="ret centro" aria-hidden="true"></i>
    </div>
    <div class="grade4" style="padding:0 6px">${est.map(([k, v]) => `<div class="estat"><p>${v}</p><small>${e(k)}</small></div>`).join('')}</div>
    ${matriz ? `<p class="sub" id="quadrantes12" style="padding:0 6px">12 quadrantes: <b>${ocup}</b> com dezenas, <b>${12 - ocup}</b> vazios.${nota}</p>` : ''}
    <div class="legenda" style="padding:0 6px">
      <span><i style="background:var(--primo)"></i>primo</span><span><i style="background:var(--par)"></i>par</span>
      <span><i style="background:var(--impar)"></i>ímpar</span>
      <span><i style="width:6px;height:6px;border-radius:50%;background:#1A1915"></i>saiu no ${ultimo ? ultimo.numero : 'último'}</span>
      <span><i style="outline:2px dotted var(--primo-b)"></i>fecha quadra antiga</span>
      <span><i style="background:linear-gradient(to top right,transparent 42%,var(--impar) 42%,var(--impar) 58%,transparent 58%);border:1px solid var(--cartela-b)"></i>bloqueada</span>
      <span><s>00</s> excluída por você</span>
      <span>★ Virada · ▲ top 10 · ▼ bottom 10 de ${ano}</span>
    </div>
    <div style="padding:0 6px"><button type="button" class="btn o largo" data-acao="sugerir">Sugerir conjunto de 15</button></div>`;
}

function desenharUltimo() {
  const el = document.getElementById('ultimo');
  if (!el || !ultimo) return;
  const nomes = { sena: '6 acertos', quina: '5 acertos', quadra: '4 acertos' };
  el.innerHTML = `
    <div class="linha"><div><h2 class="h2">Último resultado</h2>
      <p class="sub">Concurso ${fmt(ultimo.numero)} · ${dataBR(ultimo.data)}${ultimo.local ? ` · ${e(ultimo.local)}` : ''}</p></div>
      ${ultimo.acumulado ? '<span class="tag" style="background:#9A2A1B">acumulou</span>' : ''}</div>
    ${bolas(ultimo.dezenas, '', '')}
    ${ultimo.rateio?.length ? `<table class="tabela"><thead><tr><th>Faixa</th><th class="n">Ganhadores</th><th class="n">Prêmio</th></tr></thead><tbody>
      ${ultimo.rateio.map((r) => `<tr><td>${e(nomes[r.faixa] || r.faixa)}</td><td class="n">${fmt(r.ganhadores)}</td><td class="n">${r.ganhadores ? reais(r.premio) : '—'}</td></tr>`).join('')}
    </tbody></table>` : '<p class="sub">A Caixa ainda não divulgou os prêmios deste concurso.</p>'}
    <div class="grade2"><button type="button" class="btn o" data-acao="conferir-ultimo">Conferir a cartela</button>
      <a class="btn o" href="#/caderno">Caderno</a></div>`;
}

function desenharProbs(p) {
  const el = document.getElementById('probs');
  if (!el) return;
  const faixas = p.faixas.filter((f) => /^[456] /.test(f.faixa));
  el.innerHTML = `<div><h2 class="h2">Probabilidades exatas</h2><p class="sub">Por aposta simples de 6 dezenas.</p></div>
    ${faixas.map((f) => `<div class="lv"><span>${e(f.faixa)}</span><b>1 em ${fmt(Math.round(f.um_em))}</b></div>`).join('')}
    <p class="sub">Com 1.000 jogos diferentes a chance de sena é ${fmt(p.multiplos_jogos.find((m) => m.jogos === 1000)?.probabilidade * 100, 4)}%. Sorteios passados não mudam essas chances.</p>`;
}

// ------------------------------------------------------------------ ações
function mudarSel(lista) {
  ctx.definirSel(lista);
  exclusao?.conferir();
  sugestoes?.atualizar();
  validacao = null;
  atualizarAlerta();
  desenharJogo();
  desenharCartela();
}

function atualizarAlerta() {
  clearTimeout(tmAlerta);
  const sel = ctx.sel;
  if (sel.length < 4) {
    pedidoAlerta++;
    alerta = { completos: [], parciais: [], restritas: [], bloqueadas: [] };
    return;
  }
  const meu = ++pedidoAlerta;
  if (sel.length === 6) carregarPerfil(sel);
  tmAlerta = setTimeout(async () => {
    try {
      const r = await motor.post('/api/ja-sorteado', { dezenas: sel });
      if (meu !== pedidoAlerta || !main.isConnected) return;
      alerta = r;
      desenharJogo();
      desenharCartela();
    } catch { /* sem alerta se o motor ainda não estiver pronto */ }
  }, 120);
}

async function carregarPerfil(sel) {
  const chave = sel.join();
  if (perfil?.chave === chave) return;
  try {
    const dados = await lerPerfil([sel]);
    if (ctx.sel.join() !== chave) return;
    perfil = { chave, dados };
    desenharJogo();
  } catch { /* o jogo aparece sem o perfil se o motor não abrir */ }
}

/** O app escolhe: 6 dezenas ao acaso que passam nas regras e no perfil comum. */
async function gerar(botao) {
  const tela = () => `${ctx.sel}|${exclusao.lista()}`;
  const antes = tela();
  const texto = botao.textContent;
  botao.disabled = true;
  botao.textContent = motor.estado().pronto ? 'Gerando…' : 'Esperando o motor…';
  try {
    const { dezenas } = await motor.post('/api/gerar', { regra_bonus: ctx.regraBonus, excluir: exclusao.lista() });
    // a pessoa mexeu na cartela ou foi para outra tela enquanto o motor abria
    if (tela() !== antes || !document.getElementById('seu-jogo')) return;
    mudarSel(dezenas);
    soltos.adicionar(dezenas, 'gerar');
  } catch (err) {
    avisar(err.message);
    desenharJogo();
  } finally {
    botao.disabled = false;   // o do painel Excluir dezenas não é redesenhado
    botao.textContent = texto;
  }
}

async function clique(ev) {
  const cel = ev.target.closest('[data-n]');
  if (cel) {
    const n = Number(cel.dataset.n);
    if (exclusao.tocar(n)) return;
    const sel = ctx.sel;
    const { bloq } = analisar();
    if (!sel.includes(n) && bloq.has(n)) {
      const c = bloq.get(n);
      cel.classList.remove('negada'); void cel.offsetWidth; cel.classList.add('negada');
      avisar(`A dezena ${pad(n)} fecharia o concurso ${fmt(c.numero)} (${c.ano}). Ela fica bloqueada.`);
      return;
    }
    if (sel.includes(n)) mudarSel(sel.filter((x) => x !== n));
    else if (sel.length < MAX_SEL) mudarSel([...sel, n]);
    else avisar(`No máximo ${MAX_SEL} dezenas.`);
    return;
  }
  const acao = ev.target.closest('[data-acao]')?.dataset.acao;
  if (acao === 'gerar') await gerar(ev.target.closest('[data-acao]'));
  else if (acao === 'sugerir') mudarSel(sortearSem(exclusao.lista(), 15));
  else if (acao === 'limpar') mudarSel([]);
  else if (acao === 'validar') await validar();
  else if (acao === 'anotar') { ctx.anotar = true; ctx.ir('caderno'); }
  else if (acao === 'compartilhar') {
    await compartilhar(`Meu jogo da Mega-Sena: ${ctx.sel.map(pad).join(' ')}. Chance de sena por aposta simples: 1 em 50.063.860.`);
  } else if (acao === 'conferir-ultimo') conferirUltimo();
}

async function validar() {
  const sel = ctx.sel;
  if (sel.length !== 6) { avisar('Escolha exatamente 6 dezenas para validar.'); return; }
  if (alerta.completos.length) { avisar('Este jogo já saiu: troque ao menos uma dezena.'); return; }
  const botao = main.querySelector('[data-acao="validar"]');
  botao.textContent = motor.estado().pronto ? 'Validando…' : 'Esperando o motor…';
  try {
    const v = await motor.post('/api/validate', { dezenas: sel, regra_bonus: ctx.regraBonus });
    if (v.ok && !(await podeSalvar(sel))) {
      v.nota = 'Você preferiu não salvar.';
      soltos.adicionar(sel, 'jogar');
    } else if (v.ok) {
      try {
        v.guardado = salvos.salvar(sel, undefined, 'jogar').nome;
      } catch (err) {
        v.nota = err.message === 'este jogo já está salvo' ? 'Este jogo já estava salvo.' : err.message;
      }
    } else soltos.adicionar(sel, 'jogar');
    validacao = v;
  } catch (err) {
    validacao = { ok: false, motivo: err.message };
  }
  desenharJogo();
}

function conferirUltimo() {
  if (!ultimo) return;
  const sel = ctx.sel;
  if (!sel.length) { avisar('Marque suas dezenas na cartela primeiro.'); return; }
  const acertos = sel.filter((n) => ultimo.dezenas.includes(n));
  avisar(acertos.length
    ? `${acertos.length} ${acertos.length === 1 ? 'acerto' : 'acertos'} no concurso ${ultimo.numero}: ${acertos.map(pad).join(' ')}.`
    : `Nenhum acerto no concurso ${ultimo.numero}.`, 4500);
}
