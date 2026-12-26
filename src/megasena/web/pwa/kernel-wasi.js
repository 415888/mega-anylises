// Executa o kernel C++ (WebAssembly) no celular (motor-worker.js) e no servidor MCP
// (web/mcp/), com o mesmo protocolo do PC: JSON em stdin, JSON em stdout.
// WASI mínima para o kernel C++: stdin/stdout em memória, relógio e números
// aleatórios da plataforma. Nada de arquivos, rede ou variáveis de ambiente.
class SaidaWasi extends Error {
  constructor(codigo) { super(`saiu com ${codigo}`); this.codigo = codigo; }
}

export function criarKernelCpp(modulo) {
  const cod = new TextEncoder();
  const decod = new TextDecoder();
  return function rodarKernelCpp(texto) {
    const entrada = cod.encode(String(texto));
    let lido = 0;
    const saida = [];
    let mem = null;
    const vista = () => new DataView(mem.buffer);
    const bytes = () => new Uint8Array(mem.buffer);
    const ESUCCESS = 0, EBADF = 8, ENOSYS = 52;
    const wasi = {
      args_get: () => ESUCCESS,
      args_sizes_get: (pc, pt) => { vista().setUint32(pc, 0, true); vista().setUint32(pt, 0, true); return ESUCCESS; },
      environ_get: () => ESUCCESS,
      environ_sizes_get: (pc, pt) => { vista().setUint32(pc, 0, true); vista().setUint32(pt, 0, true); return ESUCCESS; },
      clock_time_get: (_id, _prec, p) => {
        vista().setBigUint64(p, BigInt(Math.round(performance.now() * 1e6)), true); return ESUCCESS;
      },
      random_get: (p, n) => { crypto.getRandomValues(bytes().subarray(p, p + n)); return ESUCCESS; },
      fd_read: (fd, iovs, n, plido) => {
        if (fd !== 0) return EBADF;
        let total = 0;
        for (let i = 0; i < n; i++) {
          const ptr = vista().getUint32(iovs + i * 8, true), len = vista().getUint32(iovs + i * 8 + 4, true);
          const k = Math.min(len, entrada.length - lido);
          bytes().set(entrada.subarray(lido, lido + k), ptr);
          lido += k; total += k;
          if (k < len) break;
        }
        vista().setUint32(plido, total, true); return ESUCCESS;
      },
      fd_write: (fd, iovs, n, pescrito) => {
        let total = 0;
        for (let i = 0; i < n; i++) {
          const ptr = vista().getUint32(iovs + i * 8, true), len = vista().getUint32(iovs + i * 8 + 4, true);
          if (fd === 1) saida.push(bytes().slice(ptr, ptr + len));
          total += len;
        }
        vista().setUint32(pescrito, total, true); return fd === 1 || fd === 2 ? ESUCCESS : EBADF;
      },
      fd_fdstat_get: (fd, p) => {
        if (fd > 2) return EBADF;
        const v = vista(); v.setUint8(p, 2); v.setUint16(p + 2, 0, true);   // caractere, sem flags
        v.setBigUint64(p + 8, 0xffffffffn, true); v.setBigUint64(p + 16, 0xffffffffn, true);
        return ESUCCESS;
      },
      fd_close: () => ESUCCESS,
      fd_seek: () => ENOSYS,
      fd_prestat_get: () => EBADF,          // nenhuma pasta aberta
      fd_prestat_dir_name: () => EBADF,
      proc_exit: (codigo) => { throw new SaidaWasi(codigo); },
    };
    const inst = new WebAssembly.Instance(modulo, { wasi_snapshot_preview1: wasi });
    mem = inst.exports.memory;
    try {
      inst.exports._start();
    } catch (err) {
      if (!(err instanceof SaidaWasi)) throw err;
      if (err.codigo !== 0) throw new Error(`kernel C++ saiu com código ${err.codigo}`);
    }
    let n = 0;
    for (const s of saida) n += s.length;
    const tudo = new Uint8Array(n);
    let o = 0;
    for (const s of saida) { tudo.set(s, o); o += s.length; }
    return decod.decode(tudo);
  };
}
