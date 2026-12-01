"""
app.py — Dashboard "Quanto vale a hora?" (Streamlit).

Rodar localmente, da raiz do projeto:
    pip install -r dashboard/requirements.txt
    streamlit run dashboard/app.py

A conexão vem de DATABASE_URL: no seu PC pelo arquivo .env; no Streamlit
Cloud pela tela "Secrets". A senha nunca fica escrita no código.
"""

import os

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine

import consultas
import metricas

st.set_page_config(page_title="Quanto vale a hora?", layout="wide")


# ---------------------------------------------------------------------------
# Conexão com o PostgreSQL da Aiven
# ---------------------------------------------------------------------------
@st.cache_resource
def obter_engine():
    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        try:
            url = st.secrets["DATABASE_URL"]
        except Exception:
            url = None
    if not url:
        st.error(
            "DATABASE_URL não configurada (.env local ou Secrets no Streamlit Cloud)."
        )
        st.stop()
    url = url.replace("postgres://", "postgresql://", 1)
    url = url.replace("postgresql://", "postgresql+psycopg2://", 1)  # fixa o driver
    return create_engine(url, pool_pre_ping=True)


# Cache de 1 hora: o mesmo filtro não volta ao banco a cada clique.
# Importante num servidor gratuito de 1 CPU.
@st.cache_data(ttl=3600, show_spinner="Consultando o banco...")
def consultar(nome: str, quebra: str | None = None, **params) -> pd.DataFrame:
    sql = (
        consultas.OPCOES_FILTROS if nome == "opcoes" else consultas.sql_agregado(quebra)
    )
    with obter_engine().connect() as conn:
        df = pd.read_sql(sql, conn, params=params)
    # Garantia extra: colunas numéricas sempre como número comum (float).
    for col in ["n", "n_lider", "media", "mediana", "estoque"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
    return df


def formatar_reais(v):
    return (
        "—"
        if pd.isna(v)
        else f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    )


def formatar_pct(v):
    return "—" if pd.isna(v) else f"{v:.0%}"


# ---------------------------------------------------------------------------
# Filtros (barra lateral)
# ---------------------------------------------------------------------------
opcoes = consultar("opcoes")
op = {
    f: opcoes.loc[opcoes["filtro"] == f, "valor"].tolist()
    for f in opcoes["filtro"].unique()
}

st.sidebar.header("Filtros")
ano = int(st.sidebar.selectbox("Ano", op["ano"], index=len(op["ano"]) - 1))
ufs = st.sidebar.multiselect("Estado (UF)", op["uf"], default=op["uf"])
faixas = st.sidebar.multiselect("Faixa etária", op["faixa"], default=op["faixa"])
niveis = st.sidebar.multiselect(
    "Escolaridade", op["escolaridade"], default=op["escolaridade"]
)
st.sidebar.divider()
# Rótulo exibido -> nome da coluna no SQL. Declarado aqui para que o texto da
# interface possa mudar (acentos, tradução) sem quebrar o nome da coluna.
MEDIDAS = {"Mediana": "mediana", "Média": "media"}
rotulo_medida = st.sidebar.radio(
    "Medida do salário-hora",
    list(MEDIDAS),
    help="A mediana é o valor do meio: sofre menos com salários muito altos.",
)
medida = MEDIDAS[rotulo_medida]
st.sidebar.divider()
sexos = st.sidebar.multiselect("Sexo", metricas.SEXOS, default=metricas.SEXOS)
racas = st.sidebar.multiselect(
    "Raça/Cor",
    metricas.RACAS,
    default=["Branca", "Negra"],
    help="Negra = pretas + pardas (critério IBGE). Amarela e indígena "
    "têm poucos casos e podem ficar ocultas pela regra de mínimo.",
)

if not (ufs and faixas and niveis and sexos and racas):
    st.warning("Selecione pelo menos uma opção em cada filtro.")
    st.stop()

filtros = dict(ano=ano, ufs=ufs, faixas=faixas, niveis=niveis)


# ---------------------------------------------------------------------------
# Dados
# ---------------------------------------------------------------------------
def preparar(df: pd.DataFrame, por: str | None = None) -> pd.DataFrame:
    """Ordem das regras: tira 'não informada' -> esconde grupos pequenos ->
    calcula o gap contra o homem branco. O filtro de Sexo/Raça vem depois."""
    df = metricas.remover_nao_informada(df)
    df = metricas.suprimir_pequenos(df, medida)
    return metricas.adicionar_gap(df, medida, por=por)


completo = consultar("agregado", **filtros)
completo = metricas.indice_lideranca(completo)  # usa todos os grupos no total
completo = preparar(completo)
# KPIs usam o resultado completo; os gráficos respeitam os filtros de Sexo/Raça.
geral = metricas.filtrar_sexo_raca(completo, sexos, racas).sort_values(
    medida, ascending=False
)

linha = completo.set_index("grupo_interseccional")


def valor(grupo, coluna):
    return linha[coluna].get(grupo) if grupo in linha.index else float("nan")


# ---------------------------------------------------------------------------
# Cabeçalho e KPIs
# ---------------------------------------------------------------------------
st.title("Quanto vale a hora?")
st.caption(
    f"Desigualdade salarial por gênero e raça no emprego formal · RAIS {ano} · "
    f"vínculos ativos em 31/12 · amostra aleatória · {rotulo_medida.lower()} do salário-hora"
)

esc_completo = preparar(
    consultar("agregado", quebra="escolaridade", **filtros), por="escolaridade"
)
esc = metricas.filtrar_sexo_raca(esc_completo, sexos, racas)
gap_superior = esc_completo.loc[
    (esc_completo["escolaridade"] == "Superior completo")
    & (esc_completo["grupo_interseccional"] == "Mulher negra"),
    "gap",
]

st.markdown("**Indicadores da mulher negra** (referência: homem branco)")
k1, k2, k3, k4 = st.columns(4)
sh = valor("Mulher negra", medida)
k1.metric(
    "Salário-hora",
    "—" if pd.isna(sh) else f"{sh:.2f}".replace(".", ","),
    help="Em R$. Remuneração média mensal ÷ (horas semanais × 4,345)",
)
k2.metric(
    "Gap geral",
    formatar_pct(valor("Mulher negra", "gap")),
    help="Quanto a hora dela vale a menos que a do homem branco",
)
k3.metric(
    "Gap no superior",
    formatar_pct(gap_superior.iloc[0] if len(gap_superior) else None),
    help="O mesmo gap, comparando só quem tem superior completo",
)
il = valor("Mulher negra", "indice_lideranca")
k4.metric(
    "Liderança",
    "—" if pd.isna(il) else f"{il:.2f}".replace(".", ","),
    help="% entre dirigentes e gerentes ÷ % entre todos os trabalhadores. 1,00 = proporcional. "
    "Mostra — quando há poucos líderes no recorte (resultado instável).",
)
st.caption(
    "Os indicadores acima não mudam com os filtros de Sexo e Raça/Cor, que só alteram os gráficos."
)

st.caption(
    f"Estoque estimado no filtro: {geral['estoque'].sum():,.0f} vínculos "
    f"(a partir de {int(geral['n'].sum()):,} linhas da amostra)".replace(",", ".")
)

# ---------------------------------------------------------------------------
# Gráficos
# ---------------------------------------------------------------------------
c1, c2 = st.columns(2)

fig = px.bar(
    geral,
    x="grupo_interseccional",
    y=medida,
    color="grupo_interseccional",
    color_discrete_map=metricas.CORES,
    text_auto=".2f",
    labels={
        "grupo_interseccional": "",
        medida: f"{rotulo_medida} do salário-hora (R$)",
    },
    title="Quanto vale a hora de cada grupo",
)
fig.update_layout(showlegend=False)
c1.plotly_chart(fig, use_container_width=True)

gaps = geral[geral["grupo_interseccional"] != metricas.REFERENCIA].sort_values("gap")
fig = px.bar(
    gaps,
    x="gap",
    y="grupo_interseccional",
    orientation="h",
    color="grupo_interseccional",
    color_discrete_map=metricas.CORES,
    text_auto=".0%",
    labels={"gap": "Gap em relação ao homem branco", "grupo_interseccional": ""},
    title="Quanto a hora vale a menos que a do homem branco",
)
fig.update_layout(showlegend=False, xaxis_tickformat=".0%")
c2.plotly_chart(fig, use_container_width=True)

c3, c4 = st.columns(2)

esc_plot = esc[esc["escolaridade"] != "Não informado"]
fig = px.bar(
    esc_plot,
    x="escolaridade",
    y=medida,
    color="grupo_interseccional",
    barmode="group",
    color_discrete_map=metricas.CORES,
    category_orders={
        "escolaridade": [
            "Fundamental incompleto",
            "Fundamental completo",
            "Médio completo",
            "Superior completo",
        ]
    },
    labels={
        "escolaridade": "",
        medida: f"{rotulo_medida} do salário-hora (R$)",
        "grupo_interseccional": "Grupo",
    },
    title="Mesma escolaridade, hora com valor diferente",
)
c3.plotly_chart(fig, use_container_width=True)

lid = geral.sort_values("indice_lideranca")
fig = px.bar(
    lid,
    x="indice_lideranca",
    y="grupo_interseccional",
    orientation="h",
    color="grupo_interseccional",
    color_discrete_map=metricas.CORES,
    text_auto=".2f",
    labels={
        "indice_lideranca": "Índice de representação (1 = proporcional)",
        "grupo_interseccional": "",
    },
    title="Quem chega aos cargos de liderança",
)
fig.add_vline(x=1, line_dash="dash")
fig.update_layout(showlegend=False)
c4.plotly_chart(fig, use_container_width=True)

# ---------------------------------------------------------------------------
# Drill-down: da região para o estado
# ---------------------------------------------------------------------------
st.subheader("Do Nordeste para os estados")
por_uf = preparar(consultar("agregado", quebra="uf_sigla", **filtros), por="uf_sigla")
gap_uf = por_uf[por_uf["grupo_interseccional"] == "Mulher negra"].sort_values(
    "gap", ascending=False
)
por_uf = metricas.filtrar_sexo_raca(por_uf, sexos, racas)

d1, d2 = st.columns(2)
fig = px.bar(
    gap_uf,
    x="uf_sigla",
    y="gap",
    text_auto=".0%",
    labels={"uf_sigla": "UF", "gap": "Gap mulher negra vs. homem branco"},
    title="Gap da mulher negra em cada estado",
)
fig.update_layout(yaxis_tickformat=".0%")
d1.plotly_chart(fig, use_container_width=True)

uf_escolhida = d2.selectbox("Detalhar um estado", gap_uf["uf_sigla"].tolist())
detalhe = por_uf[por_uf["uf_sigla"] == uf_escolhida].sort_values(
    medida, ascending=False
)
fig = px.bar(
    detalhe,
    x="grupo_interseccional",
    y=medida,
    color="grupo_interseccional",
    color_discrete_map=metricas.CORES,
    text_auto=".2f",
    labels={
        "grupo_interseccional": "",
        medida: f"{rotulo_medida} do salário-hora (R$)",
    },
    title=f"Salário-hora por grupo em {uf_escolhida}",
)
fig.update_layout(showlegend=False)
d2.plotly_chart(fig, use_container_width=True)

st.caption(
    f"Grupos com menos de {metricas.N_MINIMO} casos na amostra não são exibidos. "
    "Fonte: RAIS/MTE, microdados públicos e anonimizados. "
    "Pessoas pretas e pardas formam o grupo 'negra' (critério IBGE)."
)
