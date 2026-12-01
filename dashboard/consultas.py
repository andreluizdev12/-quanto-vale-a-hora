"""
consultas.py — o SQL do dashboard (regras de negócio que rodam no banco).

Tudo consulta a VIEW vw_vinculos (criada no schema.sql), que já junta a
tabela fato com as dimensões. Assim o painel nunca precisa saber que
"raça 8" significa "Parda": o JOIN com a dimensão resolve isso.

Os filtros entram como PARÂMETROS (:ano, :ufs, ...), nunca colados no texto
do SQL. Isso evita SQL injection e deixa o banco reaproveitar o plano.
"""

from sqlalchemy import text

# Colunas extras pelas quais o painel pode quebrar o resultado.
# Lista fechada: só nomes daqui entram no SQL (segurança).
QUEBRAS_PERMITIDAS = {"uf_sigla", "escolaridade"}

OPCOES_FILTROS = text("""
    SELECT 'ano' AS filtro, ano::text AS valor, ano AS ordem FROM dim_tempo
    UNION ALL
    SELECT 'uf', uf_sigla, uf_codigo FROM dim_localidade
        WHERE uf_codigo IN (SELECT DISTINCT uf_codigo FROM fato_vinculo)
    UNION ALL
    SELECT 'faixa', faixa_etaria, faixa_etaria_codigo FROM dim_faixa_etaria
    UNION ALL
    SELECT DISTINCT 'escolaridade', nivel, nivel_ordem FROM dim_escolaridade
    ORDER BY 1, 3
""")


def sql_agregado(quebra: str | None = None):
    """Agrega o salário-hora por grupo interseccional (e, opcionalmente, por
    UF ou escolaridade).

    Devolve, para cada grupo:
      n          -> linhas da amostra (usado para esconder grupos pequenos)
      n_lider    -> quantas dessas linhas são cargos de liderança (CBO grupo 1)
      media      -> média do salário-hora
      mediana    -> mediana do salário-hora (percentile_cont = valor do meio)
      estoque    -> soma dos pesos = estimativa do nº real de vínculos
    """
    if quebra is not None and quebra not in QUEBRAS_PERMITIDAS:
        raise ValueError(f"quebra não permitida: {quebra}")
    extra = f"{quebra}, " if quebra else ""
    return text(f"""
        SELECT {extra}
               grupo_interseccional,
               COUNT(*)::int                                      AS n,
               SUM(CASE WHEN eh_lideranca THEN 1 ELSE 0 END)::int AS n_lider,
               -- ::float8 converte para número comum: sem isso, AVG de uma
               -- coluna NUMERIC volta como Decimal e quebra cálculos e gráficos.
               AVG(salario_hora)::float8                          AS media,
               PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY salario_hora)::float8 AS mediana,
               SUM(peso)::float8                                  AS estoque
        FROM vw_vinculos
        WHERE ano = :ano
          AND uf_sigla      = ANY(:ufs)
          AND faixa_etaria  = ANY(:faixas)
          AND escolaridade  = ANY(:niveis)
        GROUP BY {extra} grupo_interseccional
    """)
