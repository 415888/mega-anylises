// Aba Administrador do site: o mesmo painel do app (web/pwa/telas/admin.js), em tela de computador.
// Os dados vêm do app publicado, por /contas/admin/* (web/admin_site.py).
import * as painel from '/app/telas/admin.js';
import { vigiar } from '/app/atualizacao.js';
import { motor } from '/app/motor.js';

const chave = (dezenas) => [...dezenas].sort((a, b) => a - b).join('-');

/** Os jogos escolhidos por score vão para a aba Salvos do site, não para os Salvos do celular. */
const salvosDoSite = {
  async preparar() {
    // No Docker em modo público, o site não guarda jogos: a lista fica vazia e salvar explica o motivo.
    const r = await motor.get('/api/jogos').catch(() => ({ jogos: [] }));
    this.chaves = new Set(r.jogos.map((j) => chave(j.numeros)));
  },
  contem(dezenas) { return this.chaves.has(chave(dezenas)); },
  async guardar(jogos) {
    let r;
    try { r = await motor.post('/api/jogos', { jogos, origem: 'score' }); } catch (err) {
      if (err.status === 403) throw new Error('Este site está no modo público e não guarda jogos. Para salvar, use o painel no celular.');
      throw err;
    }
    await this.preparar();
    window.parent.recarregarSalvos?.();
    return `${r.salvos} ${r.salvos === 1 ? 'jogo salvo' : 'jogos salvos'} na aba Salvos do site.${r.recusados.length ? ` ${r.recusados.length} não: ${r.recusados[0].motivo}` : ''}`;
  },
};

window.addEventListener('ms:resultados', () => painel.atualizar());
painel.render(document.getElementById('tela'), { destino: salvosDoSite });
vigiar();
