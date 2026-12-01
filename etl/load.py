"""
load.py — L do ETL: cria o esquema no PostgreSQL da Aiven e carrega os dados.

Segurança: a string de conexão vem da variável de ambiente DATABASE_URL,
lida do arquivo .env (local) ou de um GitHub Secret (no Actions). Ela nunca
aparece escrita no código.
"""

import csv
import io
import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from etl import config

SCHEMA_SQL = Path(__file__).with_name("schema.sql")


def obter_engine() -> Engine:
    load_dotenv()  # lê o .env da raiz do projeto, se existir
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("Defina DATABASE_URL no .env (veja .env.example).")
    # A Aiven entrega a URI como postgres://; o SQLAlchemy exige postgresql://.
    # E fixamos o driver psycopg2 (+psycopg2): versões novas do SQLAlchemy usam
    # outro driver por padrão (psycopg 3), e o COPY deste arquivo é do psycopg2.
    url = url.replace("postgres://", "postgresql://", 1)
    url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return create_engine(url, pool_pre_ping=True)


def criar_schema(engine: Engine) -> None:
    sql = SCHEMA_SQL.read_text(encoding="utf-8")
    raw = engine.raw_connection()
    try:
        with raw.cursor() as cur:
            cur.execute(sql)
        raw.commit()
    finally:
        raw.close()


def carregar_dimensoes(engine: Engine, ano: int) -> None:
    """Insere as dimensões a partir dos dicionários do config.py.
    ON CONFLICT DO NOTHING torna a operação idempotente (pode rodar várias vezes)."""
    linhas = {
        "dim_tempo (ano)": [(ano,)],
        "dim_localidade (uf_codigo, uf_sigla, uf_nome, regiao)":
            [(k, *v) for k, v in config.UF.items()],
        "dim_sexo (sexo_codigo, sexo)": list(config.SEXO.items()),
        "dim_raca_cor (raca_cor_codigo, raca_cor, grupo_racial, informado)":
            [(k, *v) for k, v in config.RACA_COR.items()],
        "dim_faixa_etaria (faixa_etaria_codigo, faixa_etaria)":
            [(c, d) for c, d, _, _ in config.FAIXA_ETARIA],
        "dim_escolaridade (escolaridade_codigo, escolaridade, nivel, nivel_ordem)":
            [(k, *v) for k, v in config.ESCOLARIDADE.items()],
        "dim_ocupacao (grande_grupo_codigo, grande_grupo, eh_lideranca)":
            [(k, *v) for k, v in config.GRANDE_GRUPO_CBO.items()],
    }
    with engine.begin() as conn:
        for destino, valores in linhas.items():
            n = len(valores[0])
            params = ", ".join(f":p{i}" for i in range(n))
            sql = text(f"INSERT INTO {destino} VALUES ({params}) ON CONFLICT DO NOTHING")
            conn.execute(sql, [{f"p{i}": v for i, v in enumerate(linha)} for linha in valores])


def apagar_ano(engine: Engine, ano: int) -> int:
    """Remove a carga anterior do mesmo ano antes de recarregar.
    Assim, rodar o ETL duas vezes não duplica dados (idempotência)."""
    with engine.begin() as conn:
        res = conn.execute(text("DELETE FROM fato_vinculo WHERE ano = :ano"), {"ano": ano})
        return res.rowcount


def carregar_fato(engine: Engine, df: pd.DataFrame) -> None:
    """Carga em massa com COPY (comando nativo do PostgreSQL).

    COPY envia um "arquivo CSV" de uma vez só, em vez de milhares de INSERTs
    individuais: é dezenas de vezes mais rápido, o que importa porque o banco
    está na nuvem (cada ida e volta pela rede custa tempo).
    """
    if df.empty:
        return
    buffer = io.StringIO()
    df.to_csv(buffer, index=False, header=False, quoting=csv.QUOTE_MINIMAL)
    buffer.seek(0)
    colunas = ", ".join(df.columns)
    raw = engine.raw_connection()
    try:
        with raw.cursor() as cur:
            cur.copy_expert(f"COPY fato_vinculo ({colunas}) FROM STDIN WITH CSV", buffer)
        raw.commit()
    finally:
        raw.close()


def finalizar(engine: Engine) -> float:
    """Atualiza estatísticas do otimizador e devolve o tamanho do banco em MB."""
    with engine.connect() as conn:
        conn.execution_options(isolation_level="AUTOCOMMIT").execute(text("ANALYZE fato_vinculo"))
        tamanho = conn.execute(text("SELECT pg_database_size(current_database())")).scalar()
    return tamanho / 1024 / 1024
