"""
config.py — parâmetros e dicionários de dados do ETL.

Fica tudo aqui, num só lugar, para que:
  * o mapeamento de colunas da RAIS seja fácil de ajustar quando o layout muda
    de um ano para outro;
  * as tabelas de dimensão do banco sejam geradas a partir destes dicionários
    (fonte única da verdade);
  * as regras de negócio (limites, constantes) fiquem explícitas e documentadas.
"""

import re
import unicodedata

# -----------------------------------------------------------------------------
# Leitura dos arquivos da RAIS (.txt do PDET/MTE)
# -----------------------------------------------------------------------------
# O separador mudou entre as gerações do arquivo: ";" até a RAIS 2022 e ","
# da RAIS 2023 em diante. O extract.py detecta qual é lendo a 1ª linha.
SEPARADORES_POSSIVEIS = [",", ";"]
ENCODING = "latin-1"        # os arquivos da RAIS vêm em ISO-8859-1, não UTF-8
TAMANHO_CHUNK = 500_000     # linhas lidas por vez (controla o uso de memória)

# Fração padrão da amostra aleatória simples (5% dos vínculos elegíveis).
# Nordeste: ~10 mi vínculos ativos (estimativa) -> ~500 mil linhas -> ~55 MB.
# O relatório do ETL mostra o número real; ajuste com --fracao se quiser.
FRACAO_PADRAO = 0.05
SEMENTE_ALEATORIA = 42      # semente fixa = amostra reproduzível

# Limite do plano gratuito da Aiven. Usamos uma margem de segurança.
LIMITE_BANCO_MB = 1024
ALERTA_BANCO_MB = 800


def normalizar_nome(nome: str) -> str:
    """'Vínculo Ativo 31/12' -> 'vinculoativo3112'.

    O layout da RAIS muda acentos, espaços e maiúsculas entre anos. Comparar
    nomes normalizados deixa o ETL robusto a essas variações.
    """
    sem_acento = unicodedata.normalize("NFKD", str(nome))
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", sem_acento.lower())


# -----------------------------------------------------------------------------
# Colunas lidas da RAIS (minimização de dados — LGPD art. 6º, III)
# Chave = nome normalizado no arquivo; valor = nome padronizado (snake_case).
# Qualquer coluna fora desta lista NUNCA é carregada na memória. Por exemplo,
# "Ind Portador Defic" e "Tipo Defic" (dado sensível de saúde) são ignoradas.
# -----------------------------------------------------------------------------
#
# Há DUAS gerações de nomes: até a RAIS 2022 (ex.: "Sexo Trabalhador") e da
# RAIS 2023 em diante (ex.: "Sexo - Código"). As duas apontam para o mesmo
# nome padronizado, então o resto do ETL não precisa saber o ano do layout.
COLUNAS_ANALISE = {
    # layout 2023 em diante           # layout até 2022
    "indvinculoativo3112codigo": "vinculo_ativo", "vinculoativo3112": "vinculo_ativo",
    "sexocodigo": "sexo",                         "sexotrabalhador": "sexo",
    "racacorcodigo": "raca_cor",                  "racacor": "raca_cor",
    "idade": "idade",
    "escolaridadeapos2005codigo": "escolaridade", "escolaridadeapos2005": "escolaridade",
    "qtdhoracontr": "horas_semanais",
    "vlremmedianom": "remuneracao_media",         "vlremunmedianom": "remuneracao_media",
    "municipiocodigo": "municipio",               "municipio": "municipio",
    "cbo2002ocupacaocodigo": "cbo",               "cboocupacao2002": "cbo",
    "indtrabalhointermitentecodigo": "intermitente", "indtrabintermitente": "intermitente",
}

# Colunas lidas SÓ para detectar registros duplicados e depois descartadas.
# A RAIS pública não tem identificador do trabalhador; duas linhas iguais
# apenas nas colunas de análise podem ser pessoas diferentes. Exigir igualdade
# também nestas colunas torna a detecção de duplicata muito mais confiável.
COLUNAS_DEDUP = {
    "cnae20classecodigo": "cnae_classe",          "cnae20classe": "cnae_classe",
    "mesadmissaocodigo": "mes_admissao",          "mesadmissao": "mes_admissao",
    "tempoemprego": "tempo_emprego",
    "tipovinculocodigo": "tipo_vinculo",          "tipovinculo": "tipo_vinculo",
    "vlremdezembronom": "remuneracao_dezembro",   "vlremundezembronom": "remuneracao_dezembro",
    "tamanhoestabelecimentocodigo": "tamanho_estab", "tamanhoestabelecimento": "tamanho_estab",
}

# Em 2024 o MTE criou o indicador de "vínculo abandonado" (contratos que seguem
# ativos no cadastro, mas sem atividade). Procuramos qualquer coluna que contenha
# este trecho no nome normalizado e, se existir, excluímos esses vínculos.
TRECHO_COLUNA_ABANDONADO = "abandonad"

# -----------------------------------------------------------------------------
# Regras de negócio / validação (Veracidade)
# -----------------------------------------------------------------------------
HORAS_MIN, HORAS_MAX = 1, 44     # CF art. 7º, XIII: jornada máx. de 44h semanais
IDADE_MIN, IDADE_MAX = 14, 90    # 14 = idade mínima legal (aprendiz)
SEMANAS_POR_MES = 4.345           # 52,14 semanas / 12 meses

# Salário mínimo nominal por ano: usado para remover remunerações implausíveis.
SALARIO_MINIMO = {2020: 1045, 2021: 1100, 2022: 1212, 2023: 1320,
                  2024: 1412, 2025: 1518}
REMUN_MIN_SM = 0.3   # abaixo disso: vínculo com pagamento residual/erro
REMUN_MAX_SM = 150   # acima disso: provável erro de declaração

# -----------------------------------------------------------------------------
# Dicionários das dimensões (códigos oficiais do layout da RAIS)
# -----------------------------------------------------------------------------
SEXO = {1: "Masculino", 2: "Feminino"}

# Raça/cor (IBGE). "Negra" = Preta + Parda, conforme o Estatuto da Igualdade
# Racial (Lei 12.288/2010, art. 1º, IV) e a convenção do IBGE.
RACA_COR = {
    # codigo: (descricao, grupo_racial, informado)
    1: ("Indígena", "Indígena", True),
    2: ("Branca", "Branca", True),
    4: ("Preta", "Negra", True),
    6: ("Amarela", "Amarela", True),
    8: ("Parda", "Negra", True),
    9: ("Não identificado", "Não informado", False),
}
RACA_NAO_INFORMADA = 9

FAIXA_ETARIA = [
    # (codigo, descricao, idade_min, idade_max)
    (1, "14 a 17 anos", 14, 17),
    (2, "18 a 24 anos", 18, 24),
    (3, "25 a 29 anos", 25, 29),
    (4, "30 a 39 anos", 30, 39),
    (5, "40 a 49 anos", 40, 49),
    (6, "50 a 64 anos", 50, 64),
    (7, "65 anos ou mais", 65, 200),
]

ESCOLARIDADE = {
    # codigo: (descricao, nivel_agregado, ordem_nivel)
    0: ("Não informado", "Não informado", 0),
    1: ("Analfabeto", "Fundamental incompleto", 1),
    2: ("Até 5º ano incompleto", "Fundamental incompleto", 1),
    3: ("5º ano completo", "Fundamental incompleto", 1),
    4: ("6º ao 9º ano incompleto", "Fundamental incompleto", 1),
    5: ("Fundamental completo", "Fundamental completo", 2),
    6: ("Médio incompleto", "Fundamental completo", 2),
    7: ("Médio completo", "Médio completo", 3),
    8: ("Superior incompleto", "Médio completo", 3),
    9: ("Superior completo", "Superior completo", 4),
    10: ("Mestrado", "Superior completo", 4),
    11: ("Doutorado", "Superior completo", 4),
}

# Grande grupo da CBO 2002 = 1º dígito do código da ocupação.
# O grupo 1 (dirigentes e gerentes) define "cargo de liderança".
GRANDE_GRUPO_CBO = {
    # codigo: (descricao, eh_lideranca)
    -1: ("Não informado", False),
    0: ("Forças Armadas, policiais e bombeiros militares", False),
    1: ("Dirigentes, gerentes e membros superiores do poder público", True),
    2: ("Profissionais das ciências e das artes", False),
    3: ("Técnicos de nível médio", False),
    4: ("Trabalhadores de serviços administrativos", False),
    5: ("Trabalhadores dos serviços e vendedores do comércio", False),
    6: ("Trabalhadores agropecuários, florestais e da pesca", False),
    7: ("Trabalhadores da produção de bens e serviços industriais (7)", False),
    8: ("Trabalhadores da produção de bens e serviços industriais (8)", False),
    9: ("Trabalhadores em serviços de reparação e manutenção", False),
}

# Código IBGE da UF = 2 primeiros dígitos do código do município.
UF = {
    # codigo: (sigla, nome, regiao)
    11: ("RO", "Rondônia", "Norte"), 12: ("AC", "Acre", "Norte"),
    13: ("AM", "Amazonas", "Norte"), 14: ("RR", "Roraima", "Norte"),
    15: ("PA", "Pará", "Norte"), 16: ("AP", "Amapá", "Norte"),
    17: ("TO", "Tocantins", "Norte"),
    21: ("MA", "Maranhão", "Nordeste"), 22: ("PI", "Piauí", "Nordeste"),
    23: ("CE", "Ceará", "Nordeste"), 24: ("RN", "Rio Grande do Norte", "Nordeste"),
    25: ("PB", "Paraíba", "Nordeste"), 26: ("PE", "Pernambuco", "Nordeste"),
    27: ("AL", "Alagoas", "Nordeste"), 28: ("SE", "Sergipe", "Nordeste"),
    29: ("BA", "Bahia", "Nordeste"),
    31: ("MG", "Minas Gerais", "Sudeste"), 32: ("ES", "Espírito Santo", "Sudeste"),
    33: ("RJ", "Rio de Janeiro", "Sudeste"), 35: ("SP", "São Paulo", "Sudeste"),
    41: ("PR", "Paraná", "Sul"), 42: ("SC", "Santa Catarina", "Sul"),
    43: ("RS", "Rio Grande do Sul", "Sul"),
    50: ("MS", "Mato Grosso do Sul", "Centro-Oeste"),
    51: ("MT", "Mato Grosso", "Centro-Oeste"),
    52: ("GO", "Goiás", "Centro-Oeste"), 53: ("DF", "Distrito Federal", "Centro-Oeste"),
}
