// Roleta Qmaternion: polígono de 6 a 12 lados com seis camadas (pesos 32,1,16,2,8,4).
// Cada camada para numa face; a soma dos pesos das faces "cheias" dá a dezena.
import { motor } from '../motor.js';
import { salvos } from '../local.js';
import { podeSalvar } from '../perfil.js';
import { e, pad, fmt, tipo, avisar, reduzMovimento } from '../util.js';

export const titulo = 'Roleta';

const W = [32, 1, 16, 2, 8, 4];
const NOMES = ['X1', 'X2', 'X3', 'X4', 'X5', 'X6'];
const COR = { 32: '#D64545', 1: '#3AA865', 16: '#8A5CD6', 2: '#3B82D6', 8: '#E88A2D', 4: '#2BB3B3' };
const TROCA = { 0: 1, 61: 2, 62: 3, 63: 4 };

const st = { n: 6, fill: 'half', out: 'map', rot: [0, 0, 0, 0, 0, 0], ang: [0, 0, 0, 0, 0, 0],
  ult: null, girando: false, freando: false, auto: false, jogo: [], msg: 'Toque em Girar a roleta e depois em STOP no centro.', mc: '', exata: null };
let ctx, main, raf, tmParar, tmAuto, vivo = false, velocidades = [];

const cheia = (k) => (st.fill === 'half' ? k % 2 === 0 : k === 0);
const faceNoTopo = (i) => ((-st.rot[i] % st.n) + st.n) % st.n;
const totalDe = (rot) => W.reduce((s, w, i) => s + (cheia(((-rot[i] % st.n) + st.n) % st.n) ? w : 0), 0);
const final = (t) => (t >= 1 && t <= 60 ? t : st.out === 'map' ? TROCA[t] : null);

export async function render(el, app) {
  ctx = app; main = el; vivo = true;
  main.innerHTML = `
    <section class="card" aria-label="Roleta Qmaternion">
      <div><h2 class="h2">Roleta Qmaternion</h2><p class="sub">Seis camadas, uma por cartão X1…X6. Gire e aperte STOP no centro: cada camada para numa face, e as faces coloridas no topo somam a dezena.</p></div>
      <div class="roda" id="roda"></div>
      <p class="sub" id="msg" role="status" style="text-align:center;min-height:36px"></p>
      <div class="lv" style="justify-content:center;gap:14px"><span class="pill" id="bin">––––––</span><span class="sub" id="calc"></span></div>
      <div class="grade2"><button type="button" class="btn" data-acao="girar" id="b-girar">Girar a roleta</button>
        <button type="button" class="btn o" data-acao="sortear">Sortear jogo</button></div>
      <div class="cartoes" aria-label="Cartões">${W.map((w, i) => `<span><i style="background:${COR[w]}"></i>${NOMES[i]} · peso ${w}</span>`).join('')}</div>
    </section>
    <section class="card" aria-label="Jogo da roleta" id="jogo"></section>
    <section class="card" aria-label="Forma da roleta" id="forma"></section>
    <section class="card" aria-label="A roleta é honesta" id="honesta"></section>`;
  main.onclick = clique;
  desenharRoda();
  desenharTudo();
  carregarExata();
}

export function sair() {
  vivo = false;
  cancelAnimationFrame(raf);
  clearTimeout(tmParar);
  clearTimeout(tmAuto);
  st.girando = false;
  st.freando = false;
  st.auto = false;
}

// ------------------------------------------------------------------ desenho
function poligono(r, n, a0) {
  const step = 360 / n, p = [];
  for (let k = 0; k < n; k++) {
    const a = ((a0 + k * step) * Math.PI) / 180;
    p.push(`${(r * Math.cos(a)).toFixed(2)},${(r * Math.sin(a)).toFixed(2)}`);
  }
  return p;
}

function desenharRoda() {
  const n = st.n, step = 360 / n;
  const camadas = W.map((w, i) => {
    const ro = 100 - i * 12.5, ri = ro - 11;
    const vo = poligono(ro, n, -90 - step / 2), vi = poligono(ri, n, -90 - step / 2);
    let faces = '';
    for (let k = 0; k < n; k++) {
      const on = cheia(k);
      faces += `<path d="M${vo[k]}L${vo[(k + 1) % n]}L${vi[(k + 1) % n]}L${vi[k]}Z" fill="${on ? COR[w] : '#062219'}" stroke="#0B3A2C" stroke-width="1.2"/>`;
      if (on) {
        const ca = ((-90 + k * step) * Math.PI) / 180, rr = ((ro + ri) / 2) * Math.cos(Math.PI / n);
        faces += `<text x="${(rr * Math.cos(ca)).toFixed(1)}" y="${(rr * Math.sin(ca)).toFixed(1)}" transform="rotate(${(k * step).toFixed(1)} ${(rr * Math.cos(ca)).toFixed(1)} ${(rr * Math.sin(ca)).toFixed(1)})" fill="#fff" font-family="Space Grotesk" font-weight="700" font-size="7" text-anchor="middle" dominant-baseline="central">${w}</text>`;
      }
    }
    return `<g id="cam${i}" transform="rotate(${st.ang[i].toFixed(2)})">${faces}</g>`;
  }).join('');
  const vo = poligono(103, n, -90 - step / 2), vi = poligono(23, n, -90 - step / 2);
  document.getElementById('roda').innerHTML = `
    <svg viewBox="-112 -120 224 224" role="img" aria-label="Roleta de ${n} lados com seis camadas">
      ${camadas}
      <path d="M${vo[0]}L${vo[1]}L${vi[1]}L${vi[0]}Z" fill="none" stroke="#D9B23A" stroke-width="2" stroke-linejoin="round"/>
      <path d="M-7 -119 L7 -119 L0 -106 Z" fill="#D9B23A"/>
      <g class="stop" data-acao="stop" role="button" tabindex="0" aria-label="STOP: parar a roleta">
        <circle r="22" fill="#0B3A2C" stroke="#D9B23A" stroke-width="1.5"/>
        <text id="centro" y="1" fill="#D9B23A" font-family="Space Grotesk" font-weight="700" font-size="16" text-anchor="middle" dominant-baseline="central">–</text>
      </g>
    </svg>`;
}

function moverCamadas() {
  for (let i = 0; i < 6; i++) document.getElementById(`cam${i}`)?.setAttribute('transform', `rotate(${st.ang[i].toFixed(2)})`);
}

function desenharStatus() {
  if (!document.getElementById('msg')) return;
  const t = st.ult, v = t == null ? null : final(t);
  document.getElementById('msg').textContent = st.msg;
  document.getElementById('centro').textContent = st.girando ? 'STOP' : v == null ? (t == null ? '–' : '×') : pad(v);
  document.getElementById('centro').setAttribute('font-size', st.girando ? '11' : '16');
  const bits = W.map((_, i) => (cheia(faceNoTopo(i)) ? 1 : 0));
  document.getElementById('bin').textContent = st.girando || t == null ? '––––––' : bits.join('');
  document.getElementById('calc').textContent = st.girando || t == null ? 'X1..X6 aparecem após o STOP'
    : `${NOMES.map((x, i) => `${x}=${bits[i]}`).join(' ')} → ${t}`;
  const b = document.getElementById('b-girar');
  b.textContent = st.girando ? 'STOP' : st.freando ? 'Parando…' : st.auto ? 'Sorteando…' : 'Girar a roleta';
  b.style.background = st.girando ? '#C0392B' : '';
}

function desenharJogo() {
  const el = document.getElementById('jogo');
  if (!el) return;
  const seis = Array.from({ length: 6 }, (_, i) => (st.jogo[i]
    ? `<span class="bola ${tipo(st.jogo[i])} novo">${pad(st.jogo[i])}</span>` : '<span class="bola vazia">?</span>')).join('');
  el.innerHTML = `
    <div class="linha"><h2 class="h2">Jogo da roleta</h2><button type="button" class="chip" data-acao="limpar">Limpar</button></div>
    <div class="bolas">${seis}</div>
    <div id="val-roleta"></div>
    <div class="grade3">
      <button type="button" class="btn o" data-acao="validar" ${st.jogo.length === 6 ? '' : 'disabled'}>Validar</button>
      <button type="button" class="btn o" data-acao="cartela" ${st.jogo.length === 6 ? '' : 'disabled'}>Na cartela</button>
      <button type="button" class="btn o" data-acao="salvar" ${st.jogo.length === 6 ? '' : 'disabled'}>Salvar</button></div>`;
}

function chips(campo, vals) {
  return vals.map(([v, t]) => `<button type="button" class="chip peq" data-campo="${campo}" data-valor="${v}" aria-pressed="${String(st[campo]) === String(v)}">${e(t)}</button>`).join('');
}

function desenharForma() {
  const n = st.n, p = st.fill === 'half' ? Math.ceil(n / 2) / n : 1 / n;
  const justica = st.fill === 'half'
    ? (n % 2
      ? `Com ${n} lados a metade não é exata: cada cartão mostra o peso em ${Math.ceil(n / 2)} de ${n} faces (${Math.round(p * 100)}%), e a roleta fica levemente viciada.`
      : `Cada cartão mostra o peso em ${n / 2} de ${n} faces: 50% por bit, então as dezenas saem por igual.`)
    : `Cada cartão mostra o peso em só 1 de ${n} faces (${Math.round(p * 100)}%). Dezenas com poucos bits, como 1, 2, 4 e 8, saem muito mais.`;
  let exata = '';
  if (st.exata) {
    const d = st.exata.distribuicao;
    const mx = d.indexOf(Math.max(...d)) + 1, mn = d.indexOf(Math.min(...d)) + 1;
    exata = st.exata.uniforme
      ? '<p class="sub"><b>Conta exata:</b> todas as 60 dezenas têm a mesma chance.</p>'
      : `<p class="sub"><b>Conta exata:</b> a mais provável é ${pad(mx)} (${fmt(d[mx - 1] * 100, 2)}%) e a menos provável ${pad(mn)} (${fmt(d[mn - 1] * 100, 3)}%); no sorteio real todas têm ${fmt(100 / 60, 2)}%.</p>`;
  }
  document.getElementById('forma').innerHTML = `
    <h2 class="h2">Forma da roleta</h2>
    <div><p class="l">Lados do polígono</p><div class="fila">${chips('n', [6, 7, 8, 9, 10, 11, 12].map((x) => [x, String(x)]))}</div></div>
    <div><p class="l">Faces com peso</p><div class="fila">${chips('fill', [['half', 'Metade (honesta)'], ['one', 'Só uma face']])}</div></div>
    <div><p class="l">Fora de 1 a 60</p><div class="fila">${chips('out', [['map', 'Trocar 0→1, 61→2…'], ['again', 'Girar de novo']])}</div></div>
    <p class="sub">${e(justica)}</p>${exata}`;
}

function desenharHonesta() {
  document.getElementById('honesta').innerHTML = `
    <div><h2 class="h2">A roleta é honesta? Monte Carlo</h2><p class="sub">Gira 60.000 vezes com a forma escolhida e mede, pelo qui-quadrado, se as 60 dezenas saem por igual.</p></div>
    <button type="button" class="btn o largo" data-acao="monte">Rodar 60.000 giros</button>
    ${st.mc ? `<p class="sub" role="status">${e(st.mc)}</p>` : ''}`;
}

function desenharTudo() {
  desenharStatus();
  desenharJogo();
  desenharForma();
  desenharHonesta();
}

async function carregarExata() {
  const faces = st.fill === 'half' ? 'metade' : 'uma';
  const fora = st.out === 'map' ? 'trocar' : 'girar';
  const chave = `${st.n}-${faces}-${fora}`;
  try {
    const r = await motor.get(`/api/roleta?lados=${st.n}&faces=${faces}&fora=${fora}`);
    if (!vivo || chave !== `${st.n}-${st.fill === 'half' ? 'metade' : 'uma'}-${st.out === 'map' ? 'trocar' : 'girar'}`) return;
    st.exata = r;
    desenharForma();
  } catch { /* a conta exata é opcional */ }
}

// ------------------------------------------------------------------ giro
// Enquanto freia, ou entre um giro e outro do jogo, tocar nos botões não começa outro giro.
const ocupada = () => st.girando || st.freando || st.auto;

function girar(auto) {
  if (st.girando || st.freando) return;
  const n = st.n, step = 360 / n;
  if (reduzMovimento()) {
    const rot = st.rot.map(() => Math.floor(Math.random() * n));
    fim(rot, rot.map((k) => k * step));
    return;
  }
  velocidades = W.map((_, i) => 0.28 + 0.09 * i + Math.random() * 0.08);
  st.girando = true;
  st.msg = 'Girando… aperte STOP no centro (ou espere: ela para sozinha).';
  desenharStatus();
  let ultimoT = performance.now();
  const loop = (agora) => {
    if (!vivo || !st.girando) return;
    const dt = Math.min(50, agora - ultimoT);
    ultimoT = agora;
    st.ang = st.ang.map((a, i) => a + velocidades[i] * dt);
    moverCamadas();
    raf = requestAnimationFrame(loop);
  };
  raf = requestAnimationFrame(loop);
  tmParar = setTimeout(() => parar(auto ? 500 : 2600), auto ? 250 : 2500 + Math.random() * 3500);
}

function parar(freio) {
  if (!st.girando) return;
  cancelAnimationFrame(raf);
  clearTimeout(tmParar);
  const n = st.n, step = 360 / n, base = Math.max(300, (freio || 2600) - 900);
  const a0 = st.ang.slice(), rot = [], alvo = [];
  a0.forEach((a, i) => {
    const r = Math.floor(Math.random() * n), T = base + i * 180;
    let k = Math.ceil((a + (velocidades[i] * T) / 3) / step);
    while (((k % n) + n) % n !== r) k++;
    rot.push(k);
    alvo.push(k * step);
  });
  st.girando = false;
  st.freando = true;
  st.msg = 'Desacelerando…';
  desenharStatus();
  document.getElementById('centro').textContent = '…';
  const t0 = performance.now();
  const f = (agora) => {
    if (!vivo) return;
    let acabou = true;
    st.ang = a0.map((a, i) => {
      const T = base + i * 180, p = Math.min(1, (agora - t0) / T), ease = 1 - (1 - p) ** 3;
      if (p < 1) acabou = false;
      return a + (alvo[i] - a) * ease;
    });
    moverCamadas();
    if (!acabou) raf = requestAnimationFrame(f);
    else fim(rot, alvo);
  };
  raf = requestAnimationFrame(f);
}

function fim(rot, ang) {
  st.freando = false;
  st.rot = rot;
  st.ang = ang;
  moverCamadas();
  const t = totalDe(rot), v = final(t), j = st.jogo.slice();
  if (v == null) st.msg = `Caiu em ${t}, fora da Mega-Sena: gire de novo.`;
  else if (j.includes(v)) st.msg = `Deu ${v}, que já está no jogo: gire de novo.`;
  else if (j.length >= 6) st.msg = `Deu ${v}. O jogo já tem 6 dezenas: limpe para recomeçar.`;
  else {
    j.push(v);
    j.sort((a, b) => a - b);
    st.msg = t === v ? `Deu ${v}.` : `Caiu em ${t}: pela regra de troca, vira ${v}.`;
  }
  st.ult = t;
  st.jogo = j;
  desenharStatus();
  desenharJogo();
  if (st.auto) {
    if (j.length < 6) tmAuto = setTimeout(() => vivo && girar(true), 350);
    else { st.auto = false; st.msg = 'Jogo completo sorteado pela roleta.'; desenharStatus(); }
  }
}

function monteCarlo() {
  const N = 60000, n = st.n, cnt = new Array(61).fill(0);
  let ok = 0, fora = 0, trocados = 0;
  for (let s = 0; s < N; s++) {
    let t = 0;
    for (const w of W) if (cheia(Math.floor(Math.random() * n))) t += w;
    const f = final(t);
    if (f == null) { fora++; continue; }
    if (f !== t) trocados++;
    cnt[f]++;
    ok++;
  }
  const esp = ok / 60;
  let chi = 0, mx = 1, mn = 1;
  for (let d = 1; d <= 60; d++) {
    chi += (cnt[d] - esp) ** 2 / esp;
    if (cnt[d] > cnt[mx]) mx = d;
    if (cnt[d] < cnt[mn]) mn = d;
  }
  // p-valor do qui-quadrado com 59 g.l. pela aproximação de Wilson-Hilferty.
  const k = 59, z = ((chi / k) ** (1 / 3) - (1 - 2 / (9 * k))) / Math.sqrt(2 / (9 * k));
  const erf = (x) => {
    const tq = 1 / (1 + 0.3275911 * Math.abs(x));
    const y = 1 - (((((1.061405429 * tq - 1.453152027) * tq) + 1.421413741) * tq - 0.284496736) * tq + 0.254829592) * tq * Math.exp(-x * x);
    return x >= 0 ? y : -y;
  };
  const p = 0.5 * (1 - erf(z / Math.SQRT2));
  st.mc = `${fmt(ok)} dezenas válidas, ${fmt(fora)} giros descartados${trocados ? `, ${fmt(trocados)} trocados` : ''}. `
    + `Qui-quadrado = ${fmt(chi, 1)}, p ≈ ${p < 0.0001 ? '< 0,0001' : fmt(p, 3)}. `
    + (p < 0.01 ? `NÃO é uniforme: a mais frequente foi ${mx} (${fmt(cnt[mx])}) e a menos frequente ${mn} (${fmt(cnt[mn])}).`
      : 'Compatível com uma roleta honesta.');
  desenharHonesta();
}

async function validarJogo() {
  const alvo = document.getElementById('val-roleta');
  alvo.innerHTML = '<p class="carregando">Conferindo as regras…</p>';
  try {
    const r = await motor.post('/api/roleta/validar', { dezenas: st.jogo });
    if (r.ok) alvo.innerHTML = '<div class="alerta ok"><b>Passa nas regras da cartela.</b></div>';
    else {
      alvo.innerHTML = `<div class="alerta erro"><b>${e(r.motivo)}</b>
        ${r.interferem?.length ? `<p style="margin:0;font-size:13px">Atrapalham: ${r.interferem.map(pad).join(', ')}.</p>
        <button type="button" class="btn o" data-acao="regirar" data-tirar="${r.interferem.join(',')}">Girar de novo só essas</button>` : ''}</div>`;
    }
  } catch (err) {
    alvo.innerHTML = `<div class="alerta erro">${e(err.message)}</div>`;
  }
}

async function salvarJogo() {
  const jogo = st.jogo;
  if (!(await podeSalvar(jogo))) return;
  try { avisar(`Salvo em ${salvos.salvar(jogo, undefined, 'roleta').nome}.`); } catch (err) { avisar(err.message); }
}

function girarOuParar() {
  if (st.girando) parar();
  else if (!ocupada()) girar(false);
}

function clique(ev) {
  const chip = ev.target.closest('[data-campo]');
  if (chip) {
    if (ocupada()) return;
    const campo = chip.dataset.campo, v = chip.dataset.valor;
    if (campo === 'n') { st.n = Number(v); st.rot = [0, 0, 0, 0, 0, 0]; st.ang = [0, 0, 0, 0, 0, 0]; st.ult = null; } else st[campo] = v;
    st.exata = null;
    st.mc = '';
    desenharRoda();
    desenharTudo();
    carregarExata();
    return;
  }
  const alvo = ev.target.closest('[data-acao]');
  const acao = alvo?.dataset.acao;
  if (acao === 'girar' || acao === 'stop') girarOuParar();
  else if (acao === 'sortear') {
    if (ocupada()) return;
    st.auto = true;
    st.jogo = [];
    desenharJogo();
    girar(true);
  } else if (acao === 'limpar') { clearTimeout(tmAuto); st.jogo = []; st.auto = false; desenharStatus(); desenharJogo(); }
  else if (acao === 'monte') monteCarlo();
  else if (acao === 'validar') validarJogo();
  else if (acao === 'regirar') {
    if (ocupada()) return;
    const tirar = alvo.dataset.tirar.split(',').map(Number);
    st.jogo = st.jogo.filter((n) => !tirar.includes(n));
    st.auto = true;
    desenharJogo();
    girar(true);
  } else if (acao === 'cartela') { ctx.definirSel(st.jogo); ctx.ir('jogar'); }
  else if (acao === 'salvar') salvarJogo();
}

document.addEventListener('keydown', (ev) => {
  if ((ev.key === 'Enter' || ev.key === ' ') && ev.target?.closest?.('.stop')) {
    ev.preventDefault();
    girarOuParar();
  }
});
