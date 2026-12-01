"""
extract.py — E do ETL: leitura dos microdados da RAIS em pedaços (chunks).

Problema (Volume): cada arquivo regional da RAIS tem vários GB descompactado.
Ler tudo de uma vez com pd.read_csv estouraria a memória do computador.

Solução: chunking. pd.read_csv(..., chunksize=N) devolve um iterador; cada
iteração traz só N linhas. Processamos um pedaço, guardamos o resultado
(pequeno) e descartamos o pedaço. A memória usada fica constante, não importa
o tamanho do arquivo. É o mesmo princípio do processamento distribuído
(dividir para conquistar), só que numa máquina só.

Além disso, `usecols` faz o pandas descartar na leitura as colunas que não
usamos: menos memória e minimização de dados pessoais (LGPD).
"""

from pathlib import Path
from typing import Iterator

import pandas as pd

from etl import config


def _colunas_desejadas() -> set[str]:
    return set(config.COLUNAS_ANALISE) | set(config.COLUNAS_DEDUP)


def _deve_ler(nome_coluna: str) -> bool:
    """Filtro usado por `usecols`: decide, coluna a coluna, se ela é lida."""
    n = config.normalizar_nome(nome_coluna)
    return n in _colunas_desejadas() or config.TRECHO_COLUNA_ABANDONADO in n


def detectar_separador(caminho: str | Path) -> str:
    """Lê só a 1ª linha (o cabeçalho) e escolhe o separador mais frequente.

    Necessário porque a RAIS usa ";" até 2022 e "," de 2023 em diante. Ler o
    arquivo com o separador errado gera uma única coluna gigante.
    """
    with open(caminho, encoding=config.ENCODING) as f:
        cabecalho = f.readline()
    return max(config.SEPARADORES_POSSIVEIS, key=cabecalho.count)


def ler_em_chunks(caminho: str | Path,
                  tamanho_chunk: int = config.TAMANHO_CHUNK) -> Iterator[pd.DataFrame]:
    """Gera DataFrames de até `tamanho_chunk` linhas do arquivo da RAIS.

    Tudo é lido como texto (dtype=str) de propósito: a conversão de tipos é
    feita de forma controlada no transform, onde tratamos vírgula ou ponto
    decimal, códigos como "-1" e valores inválidos sem quebrar a leitura.
    """
    separador = detectar_separador(caminho)
    print(f"      separador detectado: '{separador}'")
    return pd.read_csv(
        caminho,
        sep=separador,
        encoding=config.ENCODING,
        dtype=str,
        usecols=_deve_ler,
        chunksize=tamanho_chunk,
        low_memory=True,
    )
