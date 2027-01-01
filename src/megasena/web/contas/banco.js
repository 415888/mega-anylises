// O banco de jogos: um Durable Object com SQLite. O deploy cria sozinho (migrations no
// wrangler.jsonc), sem id nem chave no repositório.
import { DurableObject } from 'cloudflare:workers';
import { criarContas } from './nucleo.js';

const HORA = 3_600_000;

export class Contas extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.contas = criarContas({
      sql: (q, ...v) => ctx.storage.sql.exec(q, ...v).toArray(),
      codigoAdmin: String(env.CODIGO_ADMIN || '').trim(),
    });
  }

  async fetch(req) {
    const resposta = await this.contas.atender(req);
    if (req.method !== 'GET') await this.agendarLimpeza();
    return resposta;
  }

  /** Chamado pelo agendamento do Worker (triggers no wrangler.jsonc). */
  verificarSorteio() { return this.contas.verificarSorteio(); }

  /** Mesmo sem ninguém usar o app, o IP das tentativas some do banco. */
  async agendarLimpeza() {
    if (await this.ctx.storage.getAlarm() === null) await this.ctx.storage.setAlarm(Date.now() + HORA);
  }
  async alarm() { if (this.contas.limparTentativas()) await this.ctx.storage.setAlarm(Date.now() + HORA); }
}
