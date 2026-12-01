"""
metricas.py — cálculo dos KPIs a partir do resultado agregado do banco.

Separado do app.py para poder ser testado sem abrir o Streamlit.

KPIs do projeto:
  1. Salário-hora por grupo (média ou mediana)
  2. Gap interseccional (%) contra o homem branco
  3. Gap com mesma escolaridade (o mesmo cálculo, quebrado por nível de estudo)
  4. Índice de representação na liderança
"""

import numpy as np
import pandas as pd

REFERENCIA = "Homem branco"

# Grupos principais (os quatro do cruzamento sexo × branca/negra).
GRUPOS_PRINCIPAIS = ["Homem branco", "Mulher branca", "Homem negro", "Mulher negra"]

# Abaixo disso, o grupo não é exibido: poucos casos dão um número instável e
# aumentam o risco de reidentificação (LGPD, princípio da prevenção).
N_MINIMO = 30

# Mínimos para o índice de liderança (líderes são poucos, o índice oscila muito).
MIN_LIDERES_RECORTE = 30   # líderes no recorte inteiro
MIN_LIDERES_GRUPO = 10     # líderes do próprio grupo

CORES = {
    "Homem branco": "#7f8c9a", "Mulher branca": "#b9a3d6",
    "Homem negro": "#3b7dd8", "Mulher negra": "#d9534f",
    "Homem amarelo": "#c9b458", "Mulher amarela": "#e3d38c",
    "Homem indígena": "#5a9e6f", "Mulher indígena": "#97c9a5",
}


SEXOS = ["Homem", "Mulher"]
RACAS = ["Branca", "Negra", "Amarela", "Indígena"]
_RACA_DO_ROTULO = {"branco": "Branca", "branca": "Branca", "negro": "Negra", "negra": "Negra",
                   "amarelo": "Amarela", "amarela": "Amarela", "indígena": "Indígena"}


def remover_nao_informada(df: pd.DataFrame) -> pd.DataFrame:
    """'Raça não informada' não é um grupo racial: fica fora das comparações."""
    return df[~df["grupo_interseccional"].str.contains("não informada")]


def filtrar_sexo_raca(df: pd.DataFrame, sexos: list[str], racas: list[str]) -> pd.DataFrame:
    """Filtro de exibição por Sexo e Raça/Cor.

    É aplicado DEPOIS do cálculo do gap: assim o homem branco continua sendo a
    referência do cálculo mesmo quando ele não está entre os grupos exibidos.
    """
    sexo = df["grupo_interseccional"].str.split().str[0]
    raca = df["grupo_interseccional"].str.split().str[1].map(_RACA_DO_ROTULO)
    return df[sexo.isin(sexos) & raca.isin(racas)]


def suprimir_pequenos(df: pd.DataFrame, coluna: str) -> pd.DataFrame:
    df = df.copy()
    df.loc[df["n"] < N_MINIMO, coluna] = np.nan
    return df


def adicionar_gap(df: pd.DataFrame, medida: str, por: str | None = None) -> pd.DataFrame:
    """gap = (salário-hora do homem branco − do grupo) ÷ salário-hora do homem branco.

    Ex.: homem branco R$ 20, mulher negra R$ 12 -> gap = 40% (a hora dela vale
    40% menos). Se `por` for informado (UF ou escolaridade), a referência é o
    homem branco DAQUELA UF ou DAQUELE nível de estudo.
    """
    df = df.copy()
    chave = [por] if por else []
    ref = (df[df["grupo_interseccional"] == REFERENCIA]
           .set_index(chave)[medida] if por else
           df.loc[df["grupo_interseccional"] == REFERENCIA, medida])
    if por:
        df["referencia"] = df[por].map(ref)
    else:
        df["referencia"] = ref.iloc[0] if len(ref) else np.nan
    df["gap"] = (df["referencia"] - df[medida]) / df["referencia"]
    return df


def indice_lideranca(df: pd.DataFrame) -> pd.DataFrame:
    """Índice = (% do grupo entre os líderes) ÷ (% do grupo entre todos).

    1,0 = presença proporcional; 0,5 = metade da presença esperada na liderança.
    """
    df = df.copy()
    total, lideres = df["n"].sum(), df["n_lider"].sum()
    df["pct_trabalhadores"] = df["n"] / total
    df["pct_lideres"] = df["n_lider"] / lideres if lideres else np.nan
    df["indice_lideranca"] = df["pct_lideres"] / df["pct_trabalhadores"]
    # Líderes são poucos: com poucos casos, uma pessoa a mais ou a menos muda
    # muito o índice. Abaixo destes mínimos, o índice não é exibido.
    if lideres < MIN_LIDERES_RECORTE:
        df["indice_lideranca"] = np.nan
    df.loc[df["n_lider"] < MIN_LIDERES_GRUPO, "indice_lideranca"] = np.nan
    return df
