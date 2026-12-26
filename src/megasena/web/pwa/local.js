// Dados de cada pessoa, guardados no aparelho (localStorage).
// Sem conta, o Caderno e os Salvos nunca vão para um servidor. Com conta, conta.js os sincroniza.
// Cada conta tem as próprias chaves (sufixo @id): duas pessoas no mesmo aparelho não se misturam.
// Backup: CSV do Caderno (mesmo formato do app no PC) e JSON com tudo.

const K = { caderno: 'ms.caderno.v1', salvos: 'ms.salvos.v1', cartela: 'ms.cartela.v1', soltos: 'ms.soltos.v1', bolao: 'ms.bolao.v1' };
const COLUNAS_CSV = ['ano', 'mes', 'tipo', 'concurso', 'dezenas', 'valor_pago', 'premio', 'observacao', 'cota'];

const CONTA = 'ms.conta.v1';
/** A conta aberta neste aparelho ({ id, usuario, admin }) ou null. */
export const contaAtual = () => { try { return JSON.parse(localStorage.getItem(CONTA)); } catch { return null; } };
const daConta = (chave, id = contaAtual()?.id) => (id ? `${chave}@${id}` : chave);

function ler(chave, padrao, area = localStorage) {
  try {
    const v = area.getItem(daConta(chave));
    return v == null ? padrao : JSON.parse(v);
  } catch {
    return padrao;
  }
}
function gravar(chave, valor, area = localStorage) {
  area.setItem(daConta(chave), JSON.stringify(valor));
  if (chave === K.caderno || chave === K.salvos) window.dispatchEvent(new CustomEvent('ms:mudou'));
}
const novoId = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;
const ordenar = (d) => [...new Set(d.map(Number))].sort((a, b) => a - b);
const chaveJogo = (d) => ordenar(d).join('-');

// ---------------------------------------------------------------- cartela
export const cartela = {
  ler: () => ler(K.cartela, []),
  gravar: (sel) => gravar(K.cartela, sel),
};

// ---------------------------------------------------------------- bolão que está sendo montado
export const rascunhoBolao = {
  ler: () => ler(K.bolao, null),
  gravar: (b) => gravar(K.bolao, b),
};

// ---------------------------------------------------------------- caderno
/** '3/20' = 3 de 20 cotas de um bolão; null = o jogo é todo seu. Igual a caderno.py. */
function lerCota(v) {
  if (v == null || v === '') return null;
  const m = /^\s*(\d{1,3})\s*\/\s*(\d{1,3})\s*$/.exec(String(v));
  if (!m || Number(m[1]) < 1 || Number(m[2]) < 2 || Number(m[1]) > Number(m[2])) throw new Error('cota inválida (use, por exemplo, 3/20)');
  return `${Number(m[1])}/${Number(m[2])}`;
}

export function validarJogoFeito(j) {
  const dezenas = ordenar(j.dezenas || []);
  if (dezenas.length < 6 || dezenas.length > 20) throw new Error('um jogo tem de 6 a 20 dezenas diferentes');
  if (dezenas.some((d) => !(d >= 1 && d <= 60))) throw new Error('dezenas de 1 a 60');
  const ano = Number(j.ano), mes = Number(j.mes);
  if (!(ano >= 1996 && ano <= 2100)) throw new Error('ano inválido');
  if (!(mes >= 1 && mes <= 12)) throw new Error('mês inválido');
  const num = (v) => (v === '' || v == null || Number.isNaN(Number(v)) ? null : Math.max(0, Number(v)));
  return {
    ano, mes,
    tipo: j.tipo === 'virada' ? 'virada' : 'comum',
    concurso: j.concurso ? Number(j.concurso) : null,
    dezenas,
    valor_pago: num(j.valor_pago),
    premio: num(j.premio),
    observacao: j.observacao ? String(j.observacao).slice(0, 500) : null,
    cota: lerCota(j.cota),
  };
}

export const caderno = {
  todos: () => ler(K.caderno, []),
  adicionar(j) {
    const lista = this.todos();
    const novo = { id: novoId(), ...validarJogoFeito(j) };
    lista.push(novo);
    gravar(K.caderno, lista);
    return novo;
  },
  atualizar(id, j) {
    const lista = this.todos().map((x) => (x.id === id ? { id, ...validarJogoFeito(j) } : x));
    gravar(K.caderno, lista);
  },
  remover(id) {
    gravar(K.caderno, this.todos().filter((x) => x.id !== id));
  },
  /** Corpo do POST /api/conferir: os jogos sem o id local, na mesma ordem. */
  paraConferir: (lista) => lista.map(({ id, ...resto }) => resto),

  exportarCSV() {
    const num = (v) => (v == null ? '' : Number(v).toFixed(2).replace('.', ','));
    const cel = (v) => {
      const s = String(v ?? '');
      return /[;"\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const linhas = [COLUNAS_CSV.join(';')];
    for (const j of this.todos()) {
      linhas.push([j.ano, j.mes, j.tipo, j.concurso ?? '', j.dezenas.map((d) => String(d).padStart(2, '0')).join(' '),
        num(j.valor_pago), num(j.premio), j.observacao ?? '', j.cota ?? ''].map(cel).join(';'));
    }
    return `${linhas.join('\n')}\n`;
  },

  /** Importa um CSV (; ou ,) no formato do app no PC. Tudo ou nada. */
  importarCSV(texto) {
    const linhas = lerCSV(String(texto).replace(/^\uFEFF/, ''));
    if (!linhas.length) throw new Error('arquivo vazio');
    const cab = linhas[0].map((c) => c.trim().toLowerCase());
    const falta = ['ano', 'mes', 'dezenas'].filter((c) => !cab.includes(c));
    if (falta.length) throw new Error(`o CSV precisa das colunas ano, mes e dezenas (faltam: ${falta.join(', ')})`);
    const novos = [], erros = [];
    const lerNum = (t) => {
      t = String(t ?? '').replace('R$', '').trim();
      if (!t) return null;
      if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.');
      return Number(t);
    };
    linhas.slice(1).forEach((cels, i) => {
      if (!cels.some((c) => c.trim())) return;
      const l = Object.fromEntries(cab.map((c, k) => [c, (cels[k] ?? '').trim()]));
      try {
        novos.push({ id: novoId(), ...validarJogoFeito({
          ano: l.ano, mes: l.mes, tipo: l.tipo, concurso: l.concurso,
          dezenas: l.dezenas.split(/[^0-9]+/).filter(Boolean).map(Number),
          valor_pago: lerNum(l.valor_pago), premio: lerNum(l.premio), observacao: l.observacao, cota: l.cota,
        }) });
      } catch (err) {
        erros.push(`linha ${i + 2}: ${err.message}`);
      }
    });
    if (erros.length) throw new Error(erros.slice(0, 5).join('; '));
    gravar(K.caderno, [...this.todos(), ...novos]);
    return novos.length;
  },
};

function lerCSV(texto) {
  const prim = texto.split(/\r?\n/, 1)[0] || '';
  const sep = (prim.match(/;/g) || []).length >= (prim.match(/,/g) || []).length ? ';' : ',';
  const linhas = [];
  let linha = [], cel = '', aspas = false;
  for (let i = 0; i < texto.length; i++) {
    const c = texto[i];
    if (aspas) {
      if (c === '"' && texto[i + 1] === '"') { cel += '"'; i++; } else if (c === '"') aspas = false; else cel += c;
    } else if (c === '"') aspas = true;
    else if (c === sep) { linha.push(cel); cel = ''; } else if (c === '\n' || c === '\r') {
      if (c === '\r' && texto[i + 1] === '\n') i++;
      linha.push(cel); linhas.push(linha); linha = []; cel = '';
    } else cel += c;
  }
  if (cel || linha.length) { linha.push(cel); linhas.push(linha); }
  return linhas;
}

// ---------------------------------------------------------------- salvos
// Coleções de jogos de 6 dezenas. "Não salvos" são os gerados nesta sessão.
function lerSalvos() {
  const s = ler(K.salvos, null);
  if (s && Array.isArray(s.colecoes)) return s;
  return { colecoes: [{ id: 'favoritos', nome: 'Favoritos', jogos: [] }] };
}

export const salvos = {
  colecoes: () => lerSalvos().colecoes,
  criarColecao(nome) {
    nome = String(nome || '').trim().slice(0, 40);
    if (!nome) throw new Error('dê um nome à coleção');
    const s = lerSalvos();
    if (s.colecoes.some((c) => c.nome.toLowerCase() === nome.toLowerCase())) throw new Error('já existe uma coleção com esse nome');
    const c = { id: novoId(), nome, jogos: [] };
    s.colecoes.push(c);
    gravar(K.salvos, s);
    return c;
  },
  removerColecao(id) {
    const s = lerSalvos();
    s.colecoes = s.colecoes.filter((c) => c.id !== id);
    if (!s.colecoes.length) s.colecoes.push({ id: 'favoritos', nome: 'Favoritos', jogos: [] });
    gravar(K.salvos, s);
  },
  /** Guarda um jogo; recusa se já estiver em qualquer coleção. */
  salvar(dezenas, colecaoId, origem = 'app') {
    const d = ordenar(dezenas);
    if (d.length !== 6) throw new Error('um jogo salvo tem 6 dezenas');
    const s = lerSalvos();
    if (s.colecoes.some((c) => c.jogos.some((j) => chaveJogo(j.dezenas) === chaveJogo(d)))) {
      throw new Error('este jogo já está salvo');
    }
    const col = s.colecoes.find((c) => c.id === colecaoId) || s.colecoes[0];
    col.jogos.unshift({ id: novoId(), dezenas: d, origem, criado: new Date().toISOString() });
    gravar(K.salvos, s);
    soltos.remover(d);
    return col;
  },
  remover(jogoId) { this.removerVarios([jogoId]); },
  /** Exclui vários jogos numa gravação só. */
  removerVarios(ids) {
    const fora = new Set(ids);
    const s = lerSalvos();
    s.colecoes.forEach((c) => { c.jogos = c.jogos.filter((j) => !fora.has(j.id)); });
    gravar(K.salvos, s);
  },
  contem(dezenas) {
    const k = chaveJogo(dezenas);
    return lerSalvos().colecoes.some((c) => c.jogos.some((j) => chaveJogo(j.dezenas) === k));
  },
  todosJogos: () => lerSalvos().colecoes.flatMap((c) => c.jogos.map((j) => j.dezenas)),
  total: () => lerSalvos().colecoes.reduce((s, c) => s + c.jogos.length, 0),
};

/** Jogos gerados nesta sessão e ainda não guardados (somem ao fechar o app). */
export const soltos = {
  todos: () => ler(K.soltos, [], sessionStorage),
  adicionar(dezenas, origem = 'app') {
    const d = ordenar(dezenas);
    if (d.length !== 6 || salvos.contem(d)) return;
    const lista = this.todos().filter((x) => chaveJogo(x.dezenas) !== chaveJogo(d));
    lista.unshift({ dezenas: d, origem });
    gravar(K.soltos, lista.slice(0, 50), sessionStorage);
  },
  remover(dezenas) {
    const k = chaveJogo(dezenas);
    gravar(K.soltos, this.todos().filter((x) => chaveJogo(x.dezenas) !== k), sessionStorage);
  },
};

// ---------------------------------------------------------------- backup
export function exportarTudo() {
  return JSON.stringify({
    tipo: 'mega-sena-backup', versao: 1, criado: new Date().toISOString(),
    caderno: caderno.todos(), salvos: lerSalvos(),
  }, null, 2);
}

/** Junta um backup JSON ao que já está no aparelho (sem apagar nada). */
export function importarTudo(texto) {
  const b = JSON.parse(texto);
  if (b?.tipo !== 'mega-sena-backup') throw new Error('não é um backup deste app');
  let jogos = 0, feitos = 0;
  const s = lerSalvos();
  for (const c of b.salvos?.colecoes || []) {
    let alvo = s.colecoes.find((x) => x.nome === c.nome);
    if (!alvo) { alvo = { id: novoId(), nome: String(c.nome).slice(0, 40), jogos: [] }; s.colecoes.push(alvo); }
    for (const j of c.jogos || []) {
      const d = ordenar(j.dezenas || []);
      if (d.length !== 6 || s.colecoes.some((x) => x.jogos.some((y) => chaveJogo(y.dezenas) === chaveJogo(d)))) continue;
      alvo.jogos.push({ id: novoId(), dezenas: d, origem: j.origem || 'backup', criado: j.criado || new Date().toISOString() });
      jogos++;
    }
  }
  gravar(K.salvos, s);
  const lista = caderno.todos();
  for (const j of b.caderno || []) {
    try { lista.push({ id: novoId(), ...validarJogoFeito(j) }); feitos++; } catch { /* linha ruim fica de fora */ }
  }
  gravar(K.caderno, lista);
  return { jogos, feitos };
}

// ---------------------------------------------------------------- conta (usado por conta.js)
export const guardado = {
  trocarConta(conta) {
    if (conta) localStorage.setItem(CONTA, JSON.stringify(conta)); else localStorage.removeItem(CONTA);
  },
  /** Caderno e Salvos de uma conta; sem id, os do aparelho (de quem usa sem conta). */
  ler(id = null) {
    const l = (k) => { try { return JSON.parse(localStorage.getItem(daConta(k, id))); } catch { return null; } };
    return { caderno: l(K.caderno) || [], salvos: l(K.salvos) || { colecoes: [] } };
  },
  gravar(id, dados) {
    localStorage.setItem(daConta(K.caderno, id), JSON.stringify(dados.caderno));
    localStorage.setItem(daConta(K.salvos, id), JSON.stringify(dados.salvos));
  },
  /** Tira do aparelho tudo de uma conta; sem id, só o Caderno e os Salvos sem conta. */
  apagar(id = null) {
    const chaves = id ? [...Object.values(K), 'ms.sync.v1'] : [K.caderno, K.salvos];
    for (const k of chaves) { localStorage.removeItem(daConta(k, id)); sessionStorage.removeItem(daConta(k, id)); }
  },
  sync: (id) => { try { return JSON.parse(localStorage.getItem(daConta('ms.sync.v1', id))); } catch { return null; } },
  gravarSync: (id, s) => localStorage.setItem(daConta('ms.sync.v1', id), JSON.stringify(s)),
};
