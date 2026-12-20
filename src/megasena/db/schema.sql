-- =====================================================================
-- Banco de sorteios da Mega-Sena (SQLite)
--
-- Fonte da verdade dos concursos oficiais. Duas origens alimentam o banco:
--   * planilha  — data/planilhas/*.xlsx   (python run.py db importar)
--   * caixa-api — API pública da Caixa    (python run.py db atualizar)
-- Quando as duas têm o mesmo concurso, a Caixa prevalece e a divergência
-- fica registrada na tabela `divergencia`.
--
-- O schema é idempotente: pode ser aplicado de novo sem perder dados.
-- =====================================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS meta (
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

-- Um concurso por linha. As dezenas ficam em ordem crescente (d1 < ... < d6)
-- para que o mesmo resultado tenha sempre a mesma representação; a ordem em
-- que as bolas saíram, quando conhecida, vai em `ordem_sorteio`.
CREATE TABLE IF NOT EXISTS concurso (
    numero                  INTEGER PRIMARY KEY CHECK (numero > 0),
    data_sorteio            TEXT    NOT NULL
        CHECK (data_sorteio GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    d1 INTEGER NOT NULL CHECK (d1 BETWEEN 1 AND 60),
    d2 INTEGER NOT NULL CHECK (d2 BETWEEN 1 AND 60),
    d3 INTEGER NOT NULL CHECK (d3 BETWEEN 1 AND 60),
    d4 INTEGER NOT NULL CHECK (d4 BETWEEN 1 AND 60),
    d5 INTEGER NOT NULL CHECK (d5 BETWEEN 1 AND 60),
    d6 INTEGER NOT NULL CHECK (d6 BETWEEN 1 AND 60),
    ordem_sorteio           TEXT,             -- ex.: '07 04 35 16 46 54'
    acumulado               INTEGER CHECK (acumulado IN (0, 1)),
    valor_arrecadado        REAL,
    valor_acumulado_proximo REAL,
    valor_estimado_proximo  REAL,
    local_sorteio           TEXT,
    fonte                   TEXT    NOT NULL, -- 'planilha:<arquivo>!<aba>' | 'caixa-api'
    atualizado_em           TEXT    NOT NULL DEFAULT (datetime('now')),
    CHECK (d1 < d2 AND d2 < d3 AND d3 < d4 AND d4 < d5 AND d5 < d6)
);

CREATE INDEX IF NOT EXISTS idx_concurso_data ON concurso (data_sorteio);

-- Premiação por faixa (6, 5 e 4 acertos). Só a API da Caixa traz isso.
CREATE TABLE IF NOT EXISTS rateio (
    concurso     INTEGER NOT NULL REFERENCES concurso (numero) ON DELETE CASCADE,
    faixa        INTEGER NOT NULL,            -- 1 = sena, 2 = quina, 3 = quadra
    descricao    TEXT,
    ganhadores   INTEGER NOT NULL CHECK (ganhadores >= 0),
    valor_premio REAL    NOT NULL CHECK (valor_premio >= 0),
    PRIMARY KEY (concurso, faixa)
);

-- Concursos em que a planilha e a Caixa discordam (auditoria da planilha).
CREATE TABLE IF NOT EXISTS divergencia (
    concurso       INTEGER NOT NULL,
    campo          TEXT    NOT NULL,
    valor_anterior TEXT,
    fonte_anterior TEXT,
    valor_novo     TEXT,
    fonte_nova     TEXT,
    registrado_em  TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (concurso, campo, valor_anterior, valor_novo)
);

-- ---------------------------------------------------------------------
-- Visões de análise
-- ---------------------------------------------------------------------

-- Formato longo: uma linha por dezena sorteada.
CREATE VIEW IF NOT EXISTS v_dezena AS
          SELECT numero AS concurso, data_sorteio, 1 AS posicao, d1 AS dezena FROM concurso
UNION ALL SELECT numero, data_sorteio, 2, d2 FROM concurso
UNION ALL SELECT numero, data_sorteio, 3, d3 FROM concurso
UNION ALL SELECT numero, data_sorteio, 4, d4 FROM concurso
UNION ALL SELECT numero, data_sorteio, 5, d5 FROM concurso
UNION ALL SELECT numero, data_sorteio, 6, d6 FROM concurso;

-- Frequência e atraso de cada dezena no período que está no banco.
-- `atraso` = quantos concursos se passaram desde a última vez que ela saiu.
CREATE VIEW IF NOT EXISTS v_frequencia AS
SELECT
    v.dezena,
    COUNT(*)                                        AS vezes,
    ROUND(COUNT(*) * 1.0 / (SELECT COUNT(*) FROM concurso), 4) AS taxa,
    MAX(v.concurso)                                 AS ultimo_concurso,
    (SELECT MAX(numero) FROM concurso) - MAX(v.concurso) AS atraso
FROM v_dezena v
GROUP BY v.dezena;

-- Resumo por ano.
CREATE VIEW IF NOT EXISTS v_ano AS
SELECT
    substr(data_sorteio, 1, 4) AS ano,
    COUNT(*)                   AS sorteios,
    MIN(numero)                AS primeiro_concurso,
    MAX(numero)                AS ultimo_concurso,
    SUM(CASE WHEN fonte = 'caixa-api' THEN 1 ELSE 0 END) AS conferidos_caixa
FROM concurso
GROUP BY ano;

-- Buracos na sequência de concursos (o que ainda falta buscar).
CREATE VIEW IF NOT EXISTS v_lacuna AS
SELECT numero + 1 AS de,
       (SELECT MIN(c2.numero) FROM concurso c2 WHERE c2.numero > c.numero) - 1 AS ate
FROM concurso c
WHERE numero + 1 NOT IN (SELECT numero FROM concurso)
  AND numero < (SELECT MAX(numero) FROM concurso);

-- ---------------------------------------------------------------------
-- Quantas pessoas tentaram: apostas e ganhadores da sena por concurso
-- ---------------------------------------------------------------------

-- Preço da aposta simples (6 dezenas) a partir de cada concurso. Conferido
-- com a arrecadação da Caixa: todo valor arrecadado é múltiplo exato do
-- preço vigente (apostas com mais dezenas e bolões custam múltiplos dele).
CREATE TABLE IF NOT EXISTS preco_aposta (
    a_partir_de INTEGER PRIMARY KEY CHECK (a_partir_de > 0),  -- nº do concurso
    valor       REAL    NOT NULL CHECK (valor > 0),
    observacao  TEXT
);

INSERT OR IGNORE INTO preco_aposta (a_partir_de, valor, observacao) VALUES
    (2209, 4.50, 'reajuste de nov/2019'),
    (2588, 5.00, 'reajuste de 03/05/2023'),
    (2887, 6.00, 'reajuste de 09/07/2025');

-- Por concurso: arrecadação, apostas equivalentes (combinações de 6
-- dezenas cobertas = arrecadação / preço), ganhadores da sena e o que o
-- acaso prevê. Com N combinações apostadas e p = 1/50.063.860, o número de
-- ganhadores esperado é N*p e a chance de sair ao menos um é 1 - (1-p)^N.
-- Comparar `ganhadores_sena` com `ganhadores_esperados` é um teste direto
-- de que a sena sai como o acaso manda (o excesso de ganhadores em alguns
-- concursos vem de números populares que muita gente repete, não de viés).
CREATE VIEW IF NOT EXISTS v_premiacao AS
SELECT
    c.numero                                   AS concurso,
    c.data_sorteio,
    c.valor_arrecadado,
    p.valor                                    AS preco_aposta,
    CAST(ROUND(c.valor_arrecadado / p.valor) AS INTEGER) AS apostas_equivalentes,
    r.ganhadores                               AS ganhadores_sena,
    r.valor_premio                             AS premio_sena,
    ROUND(c.valor_arrecadado / p.valor / 50063860.0, 4) AS ganhadores_esperados,
    ROUND(1 - exp(c.valor_arrecadado / p.valor * ln(1 - 1 / 50063860.0)), 4)
                                               AS chance_algum_ganhador
FROM concurso c
LEFT JOIN rateio r ON r.concurso = c.numero AND r.faixa = 1
LEFT JOIN preco_aposta p ON p.a_partir_de = (
    SELECT MAX(a_partir_de) FROM preco_aposta WHERE a_partir_de <= c.numero)
WHERE c.valor_arrecadado IS NOT NULL;
