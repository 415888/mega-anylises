// QR code desenhado no próprio aparelho: o texto pode ser secreto (a chave do autenticador)
// e não passa por nenhum serviço de fora. Um tamanho só, o suficiente para esse link:
// versão 5 (37x37), correção L, modo byte, máscara 0 (ISO/IEC 18004).
const LADO = 37, DADOS = 108, CORRECAO = 26;
export const MAX_BYTES = DADOS - 2;

// Produto no corpo GF(256) do Reed-Solomon do QR.
function vezes(a, b) {
  let r = 0;
  for (; b; b >>= 1) { if (b & 1) r ^= a; a = (a << 1) ^ (a & 128 ? 0x11d : 0); }
  return r;
}
function correcao(dados) {
  let gerador = [1];
  for (let i = 0, raiz = 1; i < CORRECAO; i++, raiz = vezes(raiz, 2)) {
    const g = [...gerador, 0];
    gerador.forEach((c, k) => { g[k + 1] ^= vezes(c, raiz); });
    gerador = g;
  }
  const resto = [...dados, ...Array(CORRECAO).fill(0)];
  for (let i = 0; i < dados.length; i++) {
    const f = resto[i];
    gerador.forEach((c, k) => { resto[i + k] ^= vezes(c, f); });
  }
  return resto.slice(dados.length);
}

/** Matriz de 0 e 1 (1 = escuro). */
export function matriz(texto) {
  const b = [...new TextEncoder().encode(texto)];
  if (b.length > MAX_BYTES) throw new Error('Texto longo demais para o QR code.');
  // Modo byte (0100), tamanho em 8 bits, o texto e o fim (0000); depois, os bytes de enchimento.
  const hex = `4${b.length.toString(16).padStart(2, '0')}${b.map((x) => x.toString(16).padStart(2, '0')).join('')}0`;
  const dados = hex.match(/../g).map((x) => parseInt(x, 16));
  for (let i = 0; dados.length < DADOS; i++) dados.push(i % 2 ? 0x11 : 0xec);
  const bits = [...dados, ...correcao(dados)].flatMap((x) => [...x.toString(2).padStart(8, '0')].map(Number));

  const m = Array.from({ length: LADO }, () => Array(LADO).fill(null));
  const alvo = (l, c, raio) => {   // quadrados concêntricos, com a borda clara dos cantos
    for (let y = -raio; y <= raio; y++) {
      for (let x = -raio; x <= raio; x++) {
        const d = Math.max(Math.abs(x), Math.abs(y));
        if (m[l + y]?.[c + x] !== undefined) m[l + y][c + x] = d === 4 || d === (raio === 2 ? 1 : 2) ? 0 : 1;
      }
    }
  };
  alvo(3, 3, 4); alvo(3, LADO - 4, 4); alvo(LADO - 4, 3, 4); alvo(30, 30, 2);
  for (let i = 8; i < LADO - 8; i++) m[6][i] = m[i][6] = 1 - (i % 2);
  // Formato: correção L com a máscara 0, escrito duas vezes.
  [...'111011111000100'].map(Number).forEach((v, i) => {
    m[8][i < 6 ? i : i < 8 ? i + 1 : LADO - 15 + i] = v;
    m[i < 7 ? LADO - 1 - i : i < 9 ? 15 - i : 14 - i][8] = v;
  });
  m[8][LADO - 8] = m[8][8];   // o bit do meio também vai nas duas cópias
  m[LADO - 8][8] = 1;

  let k = 0, sobe = true;
  for (let c = LADO - 1; c > 0; c -= 2, sobe = !sobe) {
    if (c === 6) c--;   // a coluna 6 é da régua
    for (let i = 0; i < LADO; i++) {
      const l = sobe ? LADO - 1 - i : i;
      for (const x of [c, c - 1]) if (m[l][x] === null) m[l][x] = (bits[k++] ?? 0) ^ ((l + x) % 2 ? 0 : 1);
    }
  }
  return m;
}

/** O QR code em SVG, com a margem branca que a câmera precisa. */
export function qrSvg(texto, rotulo) {
  const m = matriz(texto), lado = LADO + 8;
  const d = m.flatMap((l, y) => l.map((v, x) => (v ? `M${x + 4} ${y + 4}h1v1h-1z` : ''))).join('');
  return `<svg viewBox="0 0 ${lado} ${lado}" role="img" aria-label="${rotulo}" shape-rendering="crispEdges"
    style="width:100%;max-width:260px;align-self:center;background:#fff;border-radius:12px"><path d="${d}" fill="#000"/></svg>`;
}
