"""
pipeline.py — orquestra o ETL completo.

Uso (da raiz do projeto):
    python -m etl.pipeline --ano 2024 data/raw/RAIS_VINC_PUB_NORDESTE.txt
    python -m etl.pipeline --ano 2024 --fracao 0.02 data/raw/*.txt

Para cada arquivo:  ler chunk -> tratar -> amostrar -> carregar  (repete)
A memória usada é a de um chunk, nunca a do arquivo inteiro.
"""

import argparse
import json
import time
from collections import Counter
from pathlib import Path

from etl import config, extract, load, transform


def executar(arquivos: list[str], ano: int, fracao: float) -> dict:
    inicio = time.time()
    engine = load.obter_engine()

    print("1/4 Criando esquema e dimensões (idempotente)...")
    load.criar_schema(engine)
    load.carregar_dimensoes(engine, ano)
    removidas = load.apagar_ano(engine, ano)
    if removidas:
        print(f"    carga anterior de {ano} removida ({removidas:,} linhas)")

    print(f"2/4 Processando {len(arquivos)} arquivo(s) em chunks de {config.TAMANHO_CHUNK:,} linhas")
    contagem = Counter()
    n_chunk = 0
    for arquivo in arquivos:
        print(f"    {arquivo}")
        for chunk in extract.ler_em_chunks(arquivo):
            limpo = transform.tratar_chunk(chunk, ano, contagem)
            amostra = transform.amostrar(limpo, fracao, config.SEMENTE_ALEATORIA + n_chunk)
            load.carregar_fato(engine, amostra)
            contagem["linhas_carregadas"] += len(amostra)
            n_chunk += 1
            print(f"      chunk {n_chunk}: lidas {contagem['linhas_lidas']:,} | "
                  f"válidas {contagem['linhas_validas']:,} | carregadas {contagem['linhas_carregadas']:,}")

    print("3/4 Atualizando estatísticas do banco...")
    tamanho_mb = load.finalizar(engine)

    print("4/4 Relatório de qualidade (Veracidade)")
    relatorio = {"ano": ano, "fracao_amostral": fracao, "arquivos": arquivos,
                 **dict(contagem), "tamanho_banco_mb": round(tamanho_mb, 1),
                 "duracao_s": round(time.time() - inicio, 1)}
    for k, v in relatorio.items():
        print(f"    {k}: {v:,}" if isinstance(v, int) else f"    {k}: {v}")

    if tamanho_mb > config.ALERTA_BANCO_MB:
        print(f"ATENÇÃO: banco com {tamanho_mb:.0f} MB, perto do limite de "
              f"{config.LIMITE_BANCO_MB} MB do plano gratuito. Reduza --fracao.")

    saida = Path("data/processed")
    saida.mkdir(parents=True, exist_ok=True)
    (saida / f"relatorio_qualidade_{ano}.json").write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    return relatorio


def main() -> None:
    p = argparse.ArgumentParser(description="ETL RAIS -> PostgreSQL (Aiven)")
    p.add_argument("arquivos", nargs="+", help="arquivos .txt da RAIS Vínculos (descompactados)")
    p.add_argument("--ano", type=int, required=True, help="ano-base da RAIS")
    p.add_argument("--fracao", type=float, default=config.FRACAO_PADRAO,
                   help="fração da amostra aleatória (padrão 0.01 = 1%%)")
    args = p.parse_args()
    executar(args.arquivos, args.ano, args.fracao)


if __name__ == "__main__":
    main()
