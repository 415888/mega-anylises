// O banco das contas: um Durable Object com SQLite. O deploy cria sozinho (migrations no
// wrangler.jsonc), sem id nem chave no repositório.
import { DurableObject } from 'cloudflare:workers';
import { criarContas } from './nucleo.js';

export class Contas extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.atender = criarContas({
      sql: (q, ...v) => ctx.storage.sql.exec(q, ...v).toArray(),
      codigoAdmin: String(env.CODIGO_ADMIN || '').trim(),
    });
  }

  fetch(req) { return this.atender(req); }
}
