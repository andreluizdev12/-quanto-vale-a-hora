"""
transform.py — T do ETL: limpeza (data wrangling), regras de elegibilidade,
anonimização e criação das variáveis derivadas.

A ordem das etapas importa e é a mesma que deve ser explicada na prova:
  1. Padronizar nomes de colunas
  2. Converter tipos (texto -> número; vírgula decimal -> ponto)
  3. Aplicar o recorte da população (regras de negócio de elegibilidade)
  4. Eliminar duplicatas
  5. Tratar nulos e valores inválidos
  6. Derivar variáveis (UF, região, faixa etária, grupo CBO, salário-hora)
  7. Minimizar: manter só as colunas que vão para o banco (LGPD)

Cada etapa conta quantas linhas removeu: esse relatório documenta a
Veracidade dos dados (quanto da base original era inconsistente e por quê).
"""

from collections import Counter

import numpy as np
import pandas as pd

from etl import config

# Colunas que vão para a tabela fato (nada além disso sai do ETL).
COLUNAS_FATO = [
    "ano", "uf_codigo", "sexo", "raca_cor", "faixa_etaria", "escolaridade",
    "grande_grupo_cbo", "horas_semanais", "remuneracao_media", "salario_hora",
]


# ---------------------------------------------------------------------------
# 1. Padronização de nomes
# ---------------------------------------------------------------------------
def padronizar_colunas(df: pd.DataFrame) -> pd.DataFrame:
    mapa = {}
    for col in df.columns:
        n = config.normalizar_nome(col)
        if n in config.COLUNAS_ANALISE:
            mapa[col] = config.COLUNAS_ANALISE[n]
        elif n in config.COLUNAS_DEDUP:
            mapa[col] = config.COLUNAS_DEDUP[n]
        elif config.TRECHO_COLUNA_ABANDONADO in n:
            mapa[col] = "abandonado"
    df = df.rename(columns=mapa)

    faltando = set(config.COLUNAS_ANALISE.values()) - set(df.columns)
    # "intermitente" não existe em anos antigos; as demais são obrigatórias.
    faltando.discard("intermitente")
    if faltando:
        raise ValueError(f"Colunas obrigatórias ausentes no arquivo: {sorted(faltando)}")
    return df


# ---------------------------------------------------------------------------
# 2. Conversão de tipos
# ---------------------------------------------------------------------------
def _para_numero(serie: pd.Series) -> pd.Series:
    """'1.234,56' -> 1234.56 ; '{ñ class}' ou '' -> NaN (errors='coerce')."""
    s = serie.astype("string").str.strip()
    # Só quando há vírgula o valor está no padrão brasileiro: aí tiramos o
    # ponto de milhar e trocamos a vírgula decimal por ponto.
    tem_virgula = s.str.contains(",", regex=False).fillna(False)
    br = s.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    s = s.where(~tem_virgula, br)
    return pd.to_numeric(s, errors="coerce")


def converter_tipos(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    numericas = ["vinculo_ativo", "sexo", "raca_cor", "idade", "escolaridade",
                 "horas_semanais", "remuneracao_media", "municipio",
                 "intermitente", "abandonado"]
    for col in numericas:
        if col in df.columns:
            df[col] = _para_numero(df[col])
    # CBO continua texto: "010105" começa com zero e o zero é significativo.
    df["cbo"] = df["cbo"].astype("string").str.strip()
    return df


# ---------------------------------------------------------------------------
# 3. Recorte da população analisada (regra de negócio)
# ---------------------------------------------------------------------------
def aplicar_elegibilidade(df: pd.DataFrame, contagem: Counter) -> pd.DataFrame:
    """Mantém apenas o ESTOQUE de empregos formais em 31/12, como o MTE.

    * vinculo_ativo == 1  -> quem estava empregado em 31/12 (evita contar duas
      vezes quem trocou de emprego no ano).
    * intermitente != 1   -> contrato intermitente costuma ter 0 hora/0 salário
      no mês; distorceria o salário-hora.
    * abandonado != 1     -> vínculo abandonado (a partir de 2024).
    """
    antes = len(df)
    mask = df["vinculo_ativo"] == 1
    contagem["removido_inativo_31_12"] += int((~mask).sum())
    df = df[mask]

    if "intermitente" in df.columns:
        mask = df["intermitente"] != 1
        contagem["removido_intermitente"] += int((~mask).sum())
        df = df[mask]

    if "abandonado" in df.columns:
        mask = df["abandonado"] != 1
        contagem["removido_abandonado"] += int((~mask).sum())
        df = df[mask]

    assert len(df) <= antes
    return df


# ---------------------------------------------------------------------------
# 4. Duplicatas
# ---------------------------------------------------------------------------
def remover_duplicatas(df: pd.DataFrame, contagem: Counter) -> pd.DataFrame:
    """Remove linhas idênticas em TODAS as colunas lidas (análise + dedup).

    Observação: a verificação é dentro de cada chunk. Duplicatas que caiam em
    chunks diferentes não são detectadas — limitação aceita e documentada,
    porque checar o arquivo inteiro exigiria carregá-lo todo na memória.
    """
    dup = df.duplicated(keep="first")
    contagem["removido_duplicata"] += int(dup.sum())
    return df[~dup]


# ---------------------------------------------------------------------------
# 5. Nulos e valores inválidos
# ---------------------------------------------------------------------------
def tratar_nulos_invalidos(df: pd.DataFrame, ano: int, contagem: Counter) -> pd.DataFrame:
    """Regra geral: NÃO imputamos salário, horas, sexo ou idade.

    Inventar a remuneração de alguém (ex.: preencher com a média) criaria
    exatamente o dado que queremos medir e enviesaria o gap. Por isso, linhas
    sem essas informações essenciais são removidas.

    Já para raça/cor e escolaridade, o "não informado" é um dado real (e
    relevante: mostra a qualidade do preenchimento), então mantemos a linha
    com um código de categoria "Não informado".
    """
    df = df.copy()

    regras = {
        "removido_sexo_invalido": ~df["sexo"].isin(list(config.SEXO)),
        "removido_horas_invalidas": ~df["horas_semanais"].between(config.HORAS_MIN, config.HORAS_MAX),
        "removido_remuneracao_nula": ~(df["remuneracao_media"] > 0),
        "removido_idade_invalida": ~df["idade"].between(config.IDADE_MIN, config.IDADE_MAX),
        "removido_uf_invalida": ~(df["municipio"] // 10000).isin(list(config.UF)),
    }

    sm = config.SALARIO_MINIMO.get(ano)
    if sm:
        regras["removido_remuneracao_implausivel"] = ~df["remuneracao_media"].between(
            config.REMUN_MIN_SM * sm, config.REMUN_MAX_SM * sm)

    invalida = pd.Series(False, index=df.index)
    for nome, mask in regras.items():
        mask = mask.fillna(True)  # NaN em comparação = inválido
        novas = mask & ~invalida  # conta cada linha só na 1ª regra que a pega
        contagem[nome] += int(novas.sum())
        invalida |= mask
    df = df[~invalida].copy()

    # Categorias "não informado" (mantém a linha)
    raca_ok = df["raca_cor"].isin(list(config.RACA_COR))
    contagem["raca_recodificada_nao_informado"] += int((~raca_ok).sum())
    df.loc[~raca_ok, "raca_cor"] = config.RACA_NAO_INFORMADA

    esc_ok = df["escolaridade"].isin(list(config.ESCOLARIDADE))
    df.loc[~esc_ok, "escolaridade"] = 0
    return df


# ---------------------------------------------------------------------------
# 6. Variáveis derivadas
# ---------------------------------------------------------------------------
def _faixa_etaria(idade: pd.Series) -> pd.Series:
    bins = [f[2] - 0.5 for f in config.FAIXA_ETARIA] + [config.FAIXA_ETARIA[-1][3] + 0.5]
    codigos = [f[0] for f in config.FAIXA_ETARIA]
    return pd.cut(idade, bins=bins, labels=codigos).astype(int)


def _grande_grupo(cbo: pd.Series) -> pd.Series:
    primeiro = cbo.str[0]
    gg = pd.to_numeric(primeiro.where(primeiro.str.isdigit()), errors="coerce")
    return gg.fillna(-1).astype(int)


def derivar_variaveis(df: pd.DataFrame, ano: int) -> pd.DataFrame:
    df = df.copy()
    df["ano"] = ano
    df["uf_codigo"] = (df["municipio"] // 10000).astype(int)        # município -> UF
    df["faixa_etaria"] = _faixa_etaria(df["idade"])                  # idade -> faixa
    df["grande_grupo_cbo"] = _grande_grupo(df["cbo"])                 # ocupação -> grupo

    # REGRA DE NEGÓCIO CENTRAL: salário por hora contratada.
    # Comparar só o salário mensal é injusto: mulheres têm, em média, mais
    # contratos de jornada reduzida. Dividindo pelas horas, comparamos o valor
    # pago por cada hora de trabalho.
    #   horas no mês   = horas semanais × 4,345 semanas
    #   salário-hora   = remuneração média mensal ÷ horas no mês
    horas_mes = df["horas_semanais"] * config.SEMANAS_POR_MES
    df["salario_hora"] = (df["remuneracao_media"] / horas_mes).round(2)
    df["remuneracao_media"] = df["remuneracao_media"].round(2)

    for col in ["sexo", "raca_cor", "escolaridade", "horas_semanais"]:
        df[col] = df[col].astype(int)
    return df


# ---------------------------------------------------------------------------
# Função principal chamada pelo pipeline para cada chunk
# ---------------------------------------------------------------------------
def tratar_chunk(df_bruto: pd.DataFrame, ano: int, contagem: Counter) -> pd.DataFrame:
    contagem["linhas_lidas"] += len(df_bruto)
    df = padronizar_colunas(df_bruto)
    df = converter_tipos(df)
    df = aplicar_elegibilidade(df, contagem)
    df = remover_duplicatas(df, contagem)
    df = tratar_nulos_invalidos(df, ano, contagem)
    df = derivar_variaveis(df, ano)
    # 7. Minimização (LGPD): sai só o necessário. Idade exata, município, CBO
    #    completo, CNAE etc. ficam para trás e nunca chegam ao banco.
    df = df[COLUNAS_FATO]
    contagem["linhas_validas"] += len(df)
    return df


def amostrar(df: pd.DataFrame, fracao: float, semente: int) -> pd.DataFrame:
    """Amostragem aleatória simples sem reposição.

    Cada vínculo válido tem a mesma probabilidade (= fracao) de entrar.
    O peso amostral (1/fracao) permite estimar totais: somando os pesos,
    recuperamos o número estimado de vínculos da população.
    """
    if fracao >= 1:
        amostra = df.copy()
    else:
        amostra = df.sample(frac=fracao, random_state=semente)
    amostra = amostra.copy()
    amostra["peso"] = np.float32(1.0 / fracao) if fracao < 1 else np.float32(1.0)
    return amostra
