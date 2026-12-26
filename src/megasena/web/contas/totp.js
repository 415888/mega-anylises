// Segundo fator do administrador: código de 6 dígitos do aplicativo autenticador (TOTP, RFC 6238).
// O segredo fica cifrado (AES-256-GCM) com uma chave tirada do CODIGO_ADMIN, que não está no banco:
// quem copiar só o banco não consegue gerar códigos.
const ALFABETO = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
const PASSO = 30_000;
const bytes = (t) => new TextEncoder().encode(t);
const b64 = (b) => btoa(String.fromCharCode(...new Uint8Array(b)));
const deB64 = (t) => Uint8Array.from(atob(t), (c) => c.charCodeAt(0));

function base32(dados) {
  const bits = [...dados].map((b) => b.toString(2).padStart(8, '0')).join('');
  return bits.match(/.{5}/g).map((x) => ALFABETO[parseInt(x, 2)]).join('');
}
function deBase32(t) {
  const bits = [...t].map((c) => ALFABETO.indexOf(c).toString(2).padStart(5, '0')).join('');
  return Uint8Array.from(bits.match(/.{8}/g), (x) => parseInt(x, 2));
}

export const novoSegredo = () => base32(crypto.getRandomValues(new Uint8Array(20)));

export async function codigoDoPasso(segredo, passo) {
  const k = await crypto.subtle.importKey('raw', deBase32(segredo), { name: 'HMAC', hash: 'SHA-1' }, false, ['sign']);
  const msg = new DataView(new ArrayBuffer(8));
  msg.setBigUint64(0, BigInt(passo));
  const h = new DataView(await crypto.subtle.sign('HMAC', k, msg.buffer));
  return String((h.getUint32(h.getUint8(19) & 15) & 0x7fffffff) % 1_000_000).padStart(6, '0');
}

/** O passo do código, se ele vale agora (30 s de folga) e ainda não foi usado; senão null. */
export async function conferirCodigo(segredo, codigo, agora, ultimoPasso) {
  const p = Math.floor(agora / PASSO);
  let achou = null;
  for (const x of [p - 1, p, p + 1]) if (await codigoDoPasso(segredo, x) === codigo && x > ultimoPasso) achou = x;
  return achou;
}

async function chaveDe(codigoAdmin) {
  const k = await crypto.subtle.importKey('raw', bytes(codigoAdmin), 'HKDF', false, ['deriveKey']);
  return crypto.subtle.deriveKey({ name: 'HKDF', hash: 'SHA-256', salt: new Uint8Array(32), info: bytes('mega-sena/totp/v1') },
    k, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
}
export async function cifrar(texto, codigoAdmin) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  return `${b64(iv)}.${b64(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, await chaveDe(codigoAdmin), bytes(texto)))}`;
}
/** null se o CODIGO_ADMIN mudou: aí é preciso ligar o autenticador de novo. */
export async function decifrar(cifrado, codigoAdmin) {
  try {
    const [iv, c] = cifrado.split('.').map(deB64);
    return new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv }, await chaveDe(codigoAdmin), c));
  } catch { return null; }
}
