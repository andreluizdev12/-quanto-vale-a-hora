"""
gerar_dados_teste.py — gera um arquivo FALSO no mesmo layout da RAIS Vínculos.

Serve só para testar o pipeline sem baixar GBs. Os números NÃO são reais e
não devem aparecer em nenhuma análise ou apresentação.

O arquivo imita os "defeitos" da base real para exercitar a limpeza:
vírgula decimal, encoding latin-1, códigos -1, campos vazios, vínculos
inativos, intermitentes, horas zeradas e linhas duplicadas.

Uso:  python -m etl.gerar_dados_teste --linhas 200000 --saida data/raw/TESTE_RAIS.txt
"""

import argparse

import numpy as np
import pandas as pd

from etl import config


def gerar(n: int, semente: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(semente)
    ufs = np.array(list(config.UF))
    pesos_uf = rng.dirichlet(np.ones(len(ufs)) * 2)
    uf = rng.choice(ufs, n, p=pesos_uf)
    municipio = uf * 10000 + rng.integers(1, 9999, n)

    sexo = rng.choice([1, 2], n, p=[0.56, 0.44])
    raca = rng.choice([2, 8, 4, 6, 1, 9, -1], n, p=[0.40, 0.33, 0.08, 0.01, 0.005, 0.165, 0.01])
    idade = rng.integers(16, 70, n)
    esc = rng.choice(range(1, 12), n, p=[.01, .02, .02, .05, .08, .05, .42, .07, .23, .03, .02])
    horas = rng.choice([44, 40, 36, 30, 20, 0], n, p=[.62, .20, .05, .08, .04, .01])
    cbo_gg = rng.choice(range(0, 10), n, p=[.01, .05, .12, .11, .17, .25, .04, .15, .06, .04])

    # Salário-hora "verdadeiro" com gap embutido (só para o teste ter forma).
    base = 18 * (1 + 0.18 * (esc - 7)).clip(0.6) * np.where(cbo_gg == 1, 2.2, 1.0)
    fator = np.ones(n)
    fator *= np.where(sexo == 2, 0.82, 1.0)
    fator *= np.where(np.isin(raca, [4, 8]), 0.78, 1.0)
    sal_hora = base * fator * rng.lognormal(0, 0.45, n)
    remun = sal_hora * np.maximum(horas, 1) * config.SEMANAS_POR_MES

    df = pd.DataFrame({
        "Bairros SP": "0000",
        "CBO Ocupação 2002": [f"{g}{rng.integers(10000, 99999)}" for g in cbo_gg],
        "CNAE 2.0 Classe": rng.integers(1000, 99999, n).astype(str),
        "Escolaridade após 2005": esc.astype(str),
        "Idade": idade.astype(str),
        "Ind Portador Defic": rng.choice(["0", "1"], n, p=[.98, .02]),
        "Ind Trab Intermitente": rng.choice(["0", "1"], n, p=[.99, .01]),
        "Mês Admissão": rng.integers(0, 13, n).astype(str),
        "Município": municipio.astype(str),
        "Qtd Hora Contr": horas.astype(str),
        "Raça Cor": raca.astype(str),
        "Sexo Trabalhador": sexo.astype(str),
        "Tamanho Estabelecimento": rng.integers(1, 11, n).astype(str),
        "Tempo Emprego": np.round(rng.uniform(0, 300, n), 1).astype(str),
        "Tipo Defic": "-1",
        "Tipo Vínculo": rng.choice(["10", "30", "55"], n, p=[.85, .1, .05]),
        "Vínculo Ativo 31/12": rng.choice(["1", "0"], n, p=[.72, .28]),
        "Vl Remun Dezembro Nom": [f"{v:.2f}".replace(".", ",") for v in remun * 1.02],
        "Vl Remun Média Nom": [f"{v:.2f}".replace(".", ",") for v in remun],
    })
    df["Tempo Emprego"] = df["Tempo Emprego"].str.replace(".", ",", regex=False)

    # Defeitos: remunerações vazias, idades ausentes e duplicatas exatas.
    df.loc[rng.random(n) < 0.01, "Vl Remun Média Nom"] = "0,00"
    df.loc[rng.random(n) < 0.005, "Idade"] = ""
    dups = df.sample(frac=0.01, random_state=semente)
    return pd.concat([df, dups], ignore_index=True).sample(frac=1, random_state=semente)


# Nomes das colunas no layout de 2023 em diante (separador ",", ponto decimal).
NOMES_LAYOUT_NOVO = {
    "CBO Ocupação 2002": "CBO 2002 Ocupação - Código",
    "CNAE 2.0 Classe": "CNAE 2.0 Classe - Código",
    "Escolaridade após 2005": "Escolaridade Após 2005 - Código",
    "Ind Trab Intermitente": "Ind Trabalho Intermitente - Código",
    "Mês Admissão": "Mês Admissão - Código",
    "Município": "Município - Código",
    "Raça Cor": "Raça Cor - Código",
    "Sexo Trabalhador": "Sexo - Código",
    "Tamanho Estabelecimento": "Tamanho Estabelecimento - Código",
    "Tipo Vínculo": "Tipo Vínculo - Código",
    "Vínculo Ativo 31/12": "Ind Vínculo Ativo 31/12 - Código",
    "Vl Remun Dezembro Nom": "Vl Rem Dezembro Nom",
    "Vl Remun Média Nom": "Vl Rem Média Nom",
}


def para_layout_novo(df: pd.DataFrame, semente: int = 7) -> pd.DataFrame:
    df = df.rename(columns=NOMES_LAYOUT_NOVO)
    for col in ["Vl Rem Dezembro Nom", "Vl Rem Média Nom", "Tempo Emprego"]:
        df[col] = df[col].str.replace(",", ".", regex=False)
    rng = np.random.default_rng(semente)
    df["Ind Vínculo Abandonado - Código"] = rng.choice(["0", "1"], len(df), p=[.96, .04])
    return df


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--linhas", type=int, default=200_000)
    p.add_argument("--saida", default="data/raw/TESTE_RAIS.txt")
    p.add_argument("--layout", choices=["antigo", "novo"], default="novo",
                   help="antigo = até 2022 (;) · novo = 2023 em diante (,)")
    a = p.parse_args()
    df = gerar(a.linhas)
    if a.layout == "novo":
        para_layout_novo(df).to_csv(a.saida, sep=",", index=False, encoding="latin-1")
    else:
        df.to_csv(a.saida, sep=";", index=False, encoding="latin-1")
    print(f"Arquivo de teste gerado ({a.layout}): {a.saida}")
