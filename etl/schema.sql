-- =============================================================================
-- schema.sql — Modelo dimensional (ESTRELA) no PostgreSQL da Aiven
-- -----------------------------------------------------------------------------
-- No centro, a tabela FATO (um registro por vínculo amostrado, com as medidas
-- numéricas: horas, remuneração, salário-hora, peso). Em volta, as tabelas
-- DIMENSÃO (descrições dos códigos: sexo, raça/cor, UF/região, etc.).
--
-- Por que estrela e não snowflake? As dimensões são pequenas (≤ 27 linhas);
-- normalizá-las mais (ex.: tabela separada de região ligada à UF) só
-- acrescentaria JOINs sem economizar espaço relevante. Estrela = consultas
-- mais simples e rápidas para o dashboard.
--
-- Por que relacional (PostgreSQL) e não NoSQL? Os dados são estruturados
-- (tabela com colunas fixas), as análises são agregações e cruzamentos (SQL é
-- feito para isso, inclusive mediana com percentile_cont) e as chaves
-- estrangeiras garantem integridade (Veracidade).
-- Todas as instruções são idempotentes (IF NOT EXISTS / OR REPLACE).
-- =============================================================================

CREATE TABLE IF NOT EXISTS dim_tempo (
    ano SMALLINT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS dim_localidade (
    uf_codigo SMALLINT PRIMARY KEY,      -- código IBGE da UF (ex.: 29 = BA)
    uf_sigla  CHAR(2)     NOT NULL,
    uf_nome   VARCHAR(40) NOT NULL,
    regiao    VARCHAR(15) NOT NULL       -- hierarquia do drill-down: região > UF
);

CREATE TABLE IF NOT EXISTS dim_sexo (
    sexo_codigo SMALLINT PRIMARY KEY,
    sexo        VARCHAR(10) NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_raca_cor (
    raca_cor_codigo SMALLINT PRIMARY KEY,
    raca_cor        VARCHAR(20) NOT NULL,  -- Branca, Preta, Parda, ...
    grupo_racial    VARCHAR(15) NOT NULL,  -- Preta + Parda = Negra
    informado       BOOLEAN     NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_faixa_etaria (
    faixa_etaria_codigo SMALLINT PRIMARY KEY,
    faixa_etaria        VARCHAR(20) NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_escolaridade (
    escolaridade_codigo SMALLINT PRIMARY KEY,
    escolaridade        VARCHAR(30) NOT NULL,
    nivel               VARCHAR(25) NOT NULL,
    nivel_ordem         SMALLINT    NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_ocupacao (
    grande_grupo_codigo SMALLINT PRIMARY KEY,
    grande_grupo        VARCHAR(80) NOT NULL,
    eh_lideranca        BOOLEAN     NOT NULL  -- CBO grupo 1 = dirigentes/gerentes
);

-- Tabela fato: tipos pequenos (SMALLINT, REAL) de propósito, para caber no
-- 1 GB do plano gratuito. Cada linha ocupa ~70 bytes.
CREATE TABLE IF NOT EXISTS fato_vinculo (
    id_vinculo        BIGSERIAL PRIMARY KEY,
    ano               SMALLINT NOT NULL REFERENCES dim_tempo(ano),
    uf_codigo         SMALLINT NOT NULL REFERENCES dim_localidade(uf_codigo),
    sexo              SMALLINT NOT NULL REFERENCES dim_sexo(sexo_codigo),
    raca_cor          SMALLINT NOT NULL REFERENCES dim_raca_cor(raca_cor_codigo),
    faixa_etaria      SMALLINT NOT NULL REFERENCES dim_faixa_etaria(faixa_etaria_codigo),
    escolaridade      SMALLINT NOT NULL REFERENCES dim_escolaridade(escolaridade_codigo),
    grande_grupo_cbo  SMALLINT NOT NULL REFERENCES dim_ocupacao(grande_grupo_codigo),
    horas_semanais    SMALLINT NOT NULL CHECK (horas_semanais BETWEEN 1 AND 44),
    remuneracao_media NUMERIC(12,2) NOT NULL CHECK (remuneracao_media > 0),
    salario_hora      NUMERIC(10,2) NOT NULL CHECK (salario_hora > 0),
    peso              REAL NOT NULL  -- peso amostral = 1 / fração amostrada
);

-- Índice composto nos filtros mais usados do dashboard (ano e UF).
CREATE INDEX IF NOT EXISTS ix_fato_ano_uf ON fato_vinculo (ano, uf_codigo);

-- -----------------------------------------------------------------------------
-- Camada de regras de negócio dentro do banco: uma VIEW que junta a fato com
-- as dimensões e já calcula os atributos analíticos. O dashboard consulta só
-- esta view, então a regra fica definida num lugar só.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_vinculos AS
SELECT
    f.id_vinculo,
    f.ano,
    l.regiao,
    l.uf_sigla,
    s.sexo,
    r.raca_cor,
    r.grupo_racial,
    r.informado                         AS raca_informada,
    -- Recorte interseccional: sexo × grupo racial (ex.: "Mulher negra")
    CASE
        WHEN r.grupo_racial = 'Não informado'
            THEN CASE s.sexo_codigo WHEN 1 THEN 'Homem' ELSE 'Mulher' END || ' (raça não informada)'
        WHEN s.sexo_codigo = 1 THEN 'Homem ' || CASE r.grupo_racial
            WHEN 'Branca' THEN 'branco' WHEN 'Negra' THEN 'negro'
            WHEN 'Amarela' THEN 'amarelo' ELSE 'indígena' END
        ELSE 'Mulher ' || lower(r.grupo_racial)
    END                                 AS grupo_interseccional,
    fe.faixa_etaria,
    fe.faixa_etaria_codigo,
    e.nivel                             AS escolaridade,
    e.nivel_ordem                       AS escolaridade_ordem,
    o.grande_grupo,
    o.eh_lideranca,
    f.horas_semanais,
    f.remuneracao_media,
    f.salario_hora,
    f.peso
FROM fato_vinculo f
JOIN dim_localidade   l  ON l.uf_codigo = f.uf_codigo
JOIN dim_sexo         s  ON s.sexo_codigo = f.sexo
JOIN dim_raca_cor     r  ON r.raca_cor_codigo = f.raca_cor
JOIN dim_faixa_etaria fe ON fe.faixa_etaria_codigo = f.faixa_etaria
JOIN dim_escolaridade e  ON e.escolaridade_codigo = f.escolaridade
JOIN dim_ocupacao     o  ON o.grande_grupo_codigo = f.grande_grupo_cbo;
