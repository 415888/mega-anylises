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

-- ---------------------------------------------------------------------
-- Padrões (ímpares sem primo, pares sem primo, primos) por sorteio
-- ---------------------------------------------------------------------

-- As 28 combinações que somam 6 e a probabilidade exata de cada uma num
-- sorteio honesto: C(14,a)·C(29,b)·C(17,c) / C(60,6). Grupos: 14 ímpares
-- sem primo (inclui o 1), 29 pares sem primo e 17 primos.
CREATE TABLE IF NOT EXISTS padrao_acaso (
    impares_sem_primo INTEGER NOT NULL,
    pares_sem_primo   INTEGER NOT NULL,
    primos            INTEGER NOT NULL,
    prob_acaso        REAL    NOT NULL,
    PRIMARY KEY (impares_sem_primo, pares_sem_primo, primos),
    CHECK (impares_sem_primo + pares_sem_primo + primos = 6)
);

INSERT OR IGNORE INTO padrao_acaso
    (impares_sem_primo, pares_sem_primo, primos, prob_acaso) VALUES
    (0, 0, 6, 0.000247204271),
    (0, 1, 5, 0.003584461925),
    (0, 2, 4, 0.019300948828),
    (0, 3, 3, 0.049631011272),
    (0, 4, 2, 0.064520314654),
    (0, 5, 1, 0.040325196659),
    (0, 6, 0, 0.009488281567),
    (1, 0, 5, 0.001730429895),
    (1, 1, 4, 0.019300948828),
    (1, 2, 3, 0.077203795313),
    (1, 3, 2, 0.138966831563),
    (1, 4, 1, 0.112910550645),
    (1, 5, 0, 0.033208985484),
    (2, 0, 4, 0.004326074737),
    (2, 1, 3, 0.035844619252),
    (2, 2, 2, 0.100364933906),
    (2, 3, 1, 0.112910550645),
    (2, 4, 0, 0.043171681129),
    (3, 0, 3, 0.004944085414),
    (3, 1, 2, 0.028675695402),
    (3, 2, 1, 0.050182466953),
    (3, 3, 0, 0.026567188387),
    (4, 0, 2, 0.002719246978),
    (4, 1, 1, 0.009857270294),
    (4, 2, 0, 0.008117752007),
    (5, 0, 1, 0.000679811744),
    (5, 1, 0, 0.001159678858),
    (6, 0, 0, 0.000059983389);

-- Padrão de cada concurso.
CREATE VIEW IF NOT EXISTS v_padrao_concurso AS
WITH grupos AS (
    SELECT concurso, data_sorteio,
           SUM(dezena IN (2,3,5,7,11,13,17,19,23,29,31,37,41,43,47,53,59)) AS primos,
           SUM(dezena % 2 = 1
               AND dezena NOT IN (3,5,7,11,13,17,19,23,29,31,37,41,43,47,53,59)) AS impares_sem_primo
    FROM v_dezena
    GROUP BY concurso, data_sorteio
)
SELECT concurso, data_sorteio,
       substr(data_sorteio, 1, 4)              AS ano,
       impares_sem_primo,
       6 - impares_sem_primo - primos          AS pares_sem_primo,
       primos,
       '(' || impares_sem_primo || ',' || (6 - impares_sem_primo - primos)
           || ',' || primos || ')'             AS padrao
FROM grupos;

-- Histórico inteiro: as 28 combinações (também as que nunca saíram), real
-- × acaso. `acima_de_1pct` é o critério da regra 9 (padrões aceitos).
CREATE VIEW IF NOT EXISTS v_padrao_historico AS
WITH total AS (SELECT COUNT(*) AS n FROM concurso),
     cont AS (SELECT impares_sem_primo, pares_sem_primo, primos, COUNT(*) AS qtd
              FROM v_padrao_concurso GROUP BY 1, 2, 3)
SELECT '(' || a.impares_sem_primo || ',' || a.pares_sem_primo || ',' || a.primos || ')' AS padrao,
       a.impares_sem_primo, a.pares_sem_primo, a.primos,
       COALESCE(c.qtd, 0)                                   AS sorteios,
       ROUND(COALESCE(c.qtd, 0) * 1.0 / t.n, 6)             AS pct,
       ROUND(a.prob_acaso, 6)                               AS pct_acaso,
       ROUND(a.prob_acaso * t.n, 1)                         AS esperado,
       (COALESCE(c.qtd, 0) * 1.0 / t.n > 0.01)              AS acima_de_1pct
FROM padrao_acaso a
CROSS JOIN total t
LEFT JOIN cont c USING (impares_sem_primo, pares_sem_primo, primos);

-- Por ano: as 28 combinações em cada ano, com a posição no ano.
CREATE VIEW IF NOT EXISTS v_padrao_ano AS
WITH anos AS (SELECT substr(data_sorteio, 1, 4) AS ano, COUNT(*) AS total
              FROM concurso GROUP BY 1),
     cont AS (SELECT ano, impares_sem_primo, pares_sem_primo, primos, COUNT(*) AS qtd
              FROM v_padrao_concurso GROUP BY 1, 2, 3, 4),
     base AS (
        SELECT y.ano, y.total, a.impares_sem_primo, a.pares_sem_primo, a.primos,
               a.prob_acaso, COALESCE(c.qtd, 0) AS qtd
        FROM anos y
        CROSS JOIN padrao_acaso a
        LEFT JOIN cont c ON c.ano = y.ano
             AND c.impares_sem_primo = a.impares_sem_primo
             AND c.pares_sem_primo = a.pares_sem_primo
             AND c.primos = a.primos)
SELECT ano,
       '(' || impares_sem_primo || ',' || pares_sem_primo || ',' || primos || ')' AS padrao,
       impares_sem_primo, pares_sem_primo, primos,
       qtd                                  AS sorteios,
       total                                AS sorteios_no_ano,
       ROUND(qtd * 1.0 / total, 6)          AS pct,
       ROUND(prob_acaso, 6)                 AS pct_acaso,
       ROUND(prob_acaso * total, 2)         AS esperado,
       RANK() OVER (PARTITION BY ano ORDER BY qtd DESC) AS posicao_no_ano
FROM base;

-- ---------------------------------------------------------------------
-- As 3 molduras da cartela e os 12 quadrantes (E1..E4, I1..I4, M1..M4)
-- ---------------------------------------------------------------------

-- Moldura e quadrante de cada dezena. E = externa (28 dezenas), I =
-- intermediária (20), M = miolo (12); o número é o canto da cartela: 1 alto
-- esquerdo, 2 alto direito, 3 baixo esquerdo, 4 baixo direito.
CREATE VIEW IF NOT EXISTS v_quadrante12 AS
WITH RECURSIVE
     d(dezena) AS (SELECT 1 UNION ALL SELECT dezena + 1 FROM d WHERE dezena < 60),
     g AS (SELECT dezena, (dezena - 1) / 10 AS linha, (dezena - 1) % 10 AS coluna FROM d),
     m AS (SELECT dezena, linha, coluna,
                  MIN(linha, 5 - linha, coluna, 9 - coluna) AS nivel FROM g)
SELECT dezena,
       CASE nivel WHEN 0 THEN 'externa' WHEN 1 THEN 'intermediária' ELSE 'miolo' END AS moldura,
       substr('EIM', nivel + 1, 1) || (1 + (coluna >= 5) + 2 * (linha >= 3))         AS quadrante
FROM m;

-- Padrão externa-intermediária-miolo e quadrantes ocupados de cada concurso.
CREATE VIEW IF NOT EXISTS v_moldura_concurso AS
SELECT v.concurso, v.data_sorteio, substr(v.data_sorteio, 1, 4) AS ano,
       SUM(q.moldura = 'externa')       AS externa,
       SUM(q.moldura = 'intermediária') AS intermediaria,
       SUM(q.moldura = 'miolo')         AS miolo,
       SUM(q.moldura = 'externa') || '-' || SUM(q.moldura = 'intermediária')
           || '-' || SUM(q.moldura = 'miolo') AS padrao,
       COUNT(DISTINCT q.quadrante)      AS quadrantes_ocupados
FROM v_dezena v JOIN v_quadrante12 q USING (dezena)
GROUP BY v.concurso, v.data_sorteio;

-- Por ano: quanto saiu em cada moldura e quanto o acaso espera. `desvio` é em
-- desvios padrão (hipergeométrica: as 6 bolas saem sem reposição). Com 3
-- molduras num ano, só passa do acaso acima de 2,3; na grade de 31 anos, 3,4.
CREATE VIEW IF NOT EXISTS v_moldura_ano AS
WITH anos AS (SELECT ano, sorteios FROM v_ano),
     partes AS (SELECT moldura, COUNT(*) AS dezenas FROM v_quadrante12 GROUP BY moldura),
     cont AS (SELECT substr(v.data_sorteio, 1, 4) AS ano, q.moldura, COUNT(*) AS saiu
              FROM v_dezena v JOIN v_quadrante12 q USING (dezena) GROUP BY 1, 2)
SELECT a.ano, p.moldura, p.dezenas, a.sorteios,
       COALESCE(c.saiu, 0)                       AS saiu,
       ROUND(a.sorteios * p.dezenas / 10.0, 1)   AS esperado,
       ROUND((COALESCE(c.saiu, 0) - a.sorteios * p.dezenas / 10.0)
             / sqrt(a.sorteios * 6 * (p.dezenas / 60.0) * (1 - p.dezenas / 60.0) * 54 / 59.0), 2) AS desvio
FROM anos a CROSS JOIN partes p
LEFT JOIN cont c ON c.ano = a.ano AND c.moldura = p.moldura;

-- O mesmo para os 12 quadrantes. Limites: 2,9 num ano; 3,9 na grade de 31 anos.
CREATE VIEW IF NOT EXISTS v_quadrante_ano AS
WITH anos AS (SELECT ano, sorteios FROM v_ano),
     partes AS (SELECT quadrante, moldura, COUNT(*) AS dezenas FROM v_quadrante12 GROUP BY quadrante),
     cont AS (SELECT substr(v.data_sorteio, 1, 4) AS ano, q.quadrante, COUNT(*) AS saiu
              FROM v_dezena v JOIN v_quadrante12 q USING (dezena) GROUP BY 1, 2)
SELECT a.ano, p.quadrante, p.moldura, p.dezenas, a.sorteios,
       COALESCE(c.saiu, 0)                       AS saiu,
       ROUND(a.sorteios * p.dezenas / 10.0, 1)   AS esperado,
       ROUND((COALESCE(c.saiu, 0) - a.sorteios * p.dezenas / 10.0)
             / sqrt(a.sorteios * 6 * (p.dezenas / 60.0) * (1 - p.dezenas / 60.0) * 54 / 59.0), 2) AS desvio
FROM anos a CROSS JOIN partes p
LEFT JOIN cont c ON c.ano = a.ano AND c.quadrante = p.quadrante;

-- ---------------------------------------------------------------------
-- Qmaternion: cada valor de 0 a 63 em notação BIN (Deixis ad Oculus)
-- ---------------------------------------------------------------------

-- Q = 32·X1 + 1·X2 + 16·X3 + 2·X4 + 8·X5 + 4·X6. A coluna `bin` escreve os
-- bits na ordem X1..X6 (ex.: 1 = '010000', 2 = '000100', 23 = '011101').
-- As 60 dezenas são válidas; 0, 61, 62 e 63 são os "fantasmas" que a
-- Roleta Qmaternion pode sortear: com a regra de troca viram 1, 2, 3 e 4.
-- A roleta lê o BIN sob o ponteiro e busca a dezena nesta tabela.
CREATE TABLE IF NOT EXISTS qmaternion_bin (
    valor      INTEGER PRIMARY KEY CHECK (valor BETWEEN 0 AND 63),
    bin        TEXT    NOT NULL UNIQUE CHECK (length(bin) = 6 AND bin NOT GLOB '*[^01]*'),
    x1 INTEGER NOT NULL CHECK (x1 IN (0, 1)),
    x2 INTEGER NOT NULL CHECK (x2 IN (0, 1)),
    x3 INTEGER NOT NULL CHECK (x3 IN (0, 1)),
    x4 INTEGER NOT NULL CHECK (x4 IN (0, 1)),
    x5 INTEGER NOT NULL CHECK (x5 IN (0, 1)),
    x6 INTEGER NOT NULL CHECK (x6 IN (0, 1)),
    cartoes    INTEGER NOT NULL,                    -- em quantos cartões o valor aparece
    valida     INTEGER NOT NULL CHECK (valida IN (0, 1)),
    troca_para INTEGER CHECK (troca_para BETWEEN 1 AND 60),
    CHECK (32*x1 + x2 + 16*x3 + 2*x4 + 8*x5 + 4*x6 = valor)
);

INSERT OR IGNORE INTO qmaternion_bin
    (valor, bin, x1, x2, x3, x4, x5, x6, cartoes, valida, troca_para)
WITH RECURSIVE v(n) AS (SELECT 0 UNION ALL SELECT n + 1 FROM v WHERE n < 63),
b AS (SELECT n, (n / 32) % 2 AS x1, n % 2 AS x2, (n / 16) % 2 AS x3,
             (n / 2) % 2 AS x4, (n / 8) % 2 AS x5, (n / 4) % 2 AS x6 FROM v)
SELECT n, x1 || x2 || x3 || x4 || x5 || x6, x1, x2, x3, x4, x5, x6,
       x1 + x2 + x3 + x4 + x5 + x6,
       CASE WHEN n BETWEEN 1 AND 60 THEN 1 ELSE 0 END,
       CASE n WHEN 0 THEN 1 WHEN 61 THEN 2 WHEN 62 THEN 3 WHEN 63 THEN 4 END
FROM b;

-- Os seis cartões lidos da tabela: uma linha por (cartão, dezena).
CREATE VIEW IF NOT EXISTS v_qmaternion_cartao AS
          SELECT 'X1' AS cartao, 32 AS peso, valor AS dezena FROM qmaternion_bin WHERE valida AND x1
UNION ALL SELECT 'X2', 1,  valor FROM qmaternion_bin WHERE valida AND x2
UNION ALL SELECT 'X3', 16, valor FROM qmaternion_bin WHERE valida AND x3
UNION ALL SELECT 'X4', 2,  valor FROM qmaternion_bin WHERE valida AND x4
UNION ALL SELECT 'X5', 8,  valor FROM qmaternion_bin WHERE valida AND x5
UNION ALL SELECT 'X6', 4,  valor FROM qmaternion_bin WHERE valida AND x6;

-- Cada dezena sorteada no histórico com o seu BIN.
CREATE VIEW IF NOT EXISTS v_dezena_bin AS
SELECT d.concurso, d.data_sorteio, d.posicao, d.dezena, q.bin, q.cartoes
FROM v_dezena d JOIN qmaternion_bin q ON q.valor = d.dezena;
