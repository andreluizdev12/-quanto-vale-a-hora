# Quanto vale a hora? Desigualdade salarial por gênero e raça na RAIS

Pipeline de Big Data em nuvem a custo zero que mede quanto vale a hora de trabalho de cada grupo de **gênero × raça/cor** no emprego formal, a partir dos microdados da **RAIS (PDET/MTE)**, e mostra o resultado num painel interativo.

- **Disciplina:** Big Data e Analytics
- **Tema:** Analytics de GAP Salarial e Funil de Liderança Corporativa
- **ODS:** 5 (Igualdade de Gênero) e 18 (Igualdade Étnico-Racial)
- **Dashboard online:** `COLE_AQUI_O_LINK_DO_STREAMLIT_CLOUD`
- **Integrantes:** `NOMES DO GRUPO`

---

## Sumário
1. [Problema e valor gerado](#1-problema-e-valor-gerado)
2. [Arquitetura da solução](#2-arquitetura-da-solução)
3. [Estrutura do repositório](#3-estrutura-do-repositório)
4. [Fonte de dados e escopo](#4-fonte-de-dados-e-escopo)
5. [Análise dos 5 V's](#5-análise-dos-5-vs)
6. [Classificação dos tipos de dados](#6-classificação-dos-tipos-de-dados)
7. [Conformidade com a LGPD](#7-conformidade-com-a-lgpd)
8. [Pipeline de ETL](#8-pipeline-de-etl)
9. [Modelagem e justificativa do banco de dados](#9-modelagem-e-justificativa-do-banco-de-dados)
10. [Dicionário de dados](#10-dicionário-de-dados)
11. [Regras de negócio e métricas](#11-regras-de-negócio-e-métricas)
12. [Dashboard](#12-dashboard)
13. [Segurança e gestão de credenciais](#13-segurança-e-gestão-de-credenciais)
14. [Guia de reprodução (Deployment Guide)](#14-guia-de-reprodução-deployment-guide)
15. [Limitações](#15-limitações)

---

## 1. Problema e valor gerado

No Brasil, a desigualdade salarial tem dois eixos: gênero e raça. Analisados separadamente, eles escondem o grupo mais afetado. A análise é **interseccional**: se o salário for calculado só por sexo, as mulheres brancas elevam a média feminina e escondem que as mulheres negras recebem bem menos por hora. Por isso, todo indicador cruza **sexo × raça/cor** ao mesmo tempo.

**Perguntas que o projeto responde**
1. Existe diferença no valor da hora entre os grupos de sexo × raça?
2. Qual grupo é o mais prejudicado?
3. A diferença se explica pela escolaridade?
4. Os grupos chegam igualmente a cargos de liderança?
5. Isso varia por estado?

**Valor gerado**

| Quem usa | Que decisão o painel apoia |
|---|---|
| Governo e MTE | Onde fiscalizar e focar políticas de igualdade (contexto da Lei 14.611/2023, de igualdade salarial) |
| Empresas e RH | Comparar a própria situação com a do estado e definir metas de diversidade na liderança |
| Sociedade e pesquisa | Acessar uma evidência que antes exigia processar gigabytes de microdados |

Nível de analítica: **descritiva** (qual é o gap) e parcialmente **diagnóstica** (o controle por escolaridade testa uma explicação).

---

## 2. Arquitetura da solução

```mermaid
flowchart TD
    A["RAIS Vínculos 2024 · Nordeste<br/>FTP PDET/MTE · ~570 MB compactado<br/>15,5 milhões de linhas"] --> B
    T["Terraform (IaC)<br/>main.tf · variables.tf · outputs.tf"] -. cria o serviço e o banco vazio .-> C
    B["ETL em Python (Pandas)<br/>leitura em chunks · limpeza · regras<br/>amostra aleatória de 5%"] -->|COPY| C
    C[("PostgreSQL · Aiven Free Tier (1 GB)<br/>modelo estrela · 54 MB usados")]
    C --> D["Regras de negócio em SQL<br/>view vw_vinculos · salário-hora · gap · liderança"]
    D --> E["Dashboard Streamlit (Streamlit Cloud)<br/>filtros cruzados · média/mediana · drill-down"]
    S["Segredos: .env local · GitHub Secrets · Secrets do Streamlit"] -.-> B
    S -.-> E
```

| Camada | Ferramenta | Responsabilidade |
|---|---|---|
| Infraestrutura | Terraform + provider Aiven | Cria o serviço PostgreSQL e o banco `rais`. Não manipula dados |
| Ingestão e processamento | Python 3 + Pandas | Lê, limpa, transforma, amostra e carrega |
| Armazenamento | PostgreSQL gerenciado (Aiven, PaaS) | Guarda os dados no modelo estrela |
| Regras de negócio | SQL (view) + Python | Calcula salário-hora, gap e índice de liderança |
| Visualização | Streamlit + Plotly | Painel interativo publicado no Streamlit Cloud |
| Automação | GitHub Actions | Execução do ETL em lote, com credenciais em GitHub Secrets |

O banco não relacional (Aiven for OpenSearch) era opcional e não foi usado: a base não tem texto livre, documentos nem logs (ver [seção 9](#9-modelagem-e-justificativa-do-banco-de-dados)).

---

## 3. Estrutura do repositório

```
.
├── terraform/                 # Infraestrutura como Código
│   ├── main.tf                # provider Aiven + serviço PostgreSQL + banco "rais"
│   ├── variables.tf           # parâmetros (token marcado como sensitive)
│   ├── outputs.tf             # dados de conexão (database_url sensitive)
│   └── terraform.tfvars.example
├── etl/                       # Pipeline de dados
│   ├── config.py              # parâmetros, mapeamento de colunas e dicionários das dimensões
│   ├── extract.py             # leitura em chunks + detecção de separador
│   ├── transform.py           # limpeza, regras de elegibilidade, variáveis derivadas, amostragem
│   ├── load.py                # criação do esquema e carga com COPY
│   ├── schema.sql             # modelo estrela + view de regras de negócio
│   ├── pipeline.py            # orquestrador (ponto de entrada)
│   ├── gerar_dados_teste.py   # gera arquivo FALSO no layout da RAIS para testes
│   └── requirements.txt
├── dashboard/                 # Visualização
│   ├── app.py                 # interface Streamlit
│   ├── consultas.py           # SQL parametrizado
│   ├── metricas.py            # cálculo dos KPIs
│   └── requirements.txt
├── .github/workflows/etl.yml  # ETL em lote no GitHub Actions
├── data/raw/                  # dados brutos (fora do Git)
├── .env.example               # modelo de variáveis de ambiente, sem valores
└── .gitignore                 # bloqueia segredos, estado do Terraform e dados brutos
```

---

## 4. Fonte de dados e escopo

| Elemento | Definição |
|---|---|
| Fonte | RAIS Vínculos, microdados públicos do PDET/MTE (`ftp://ftp.mtps.gov.br/pdet/microdados/RAIS/`) |
| Arquivo | `2024/RAIS_VINC_PUB_NORDESTE.7z` (versão completa, não a "Parcial") |
| Dicionário oficial | `Layouts/vínculos/RAIS_vinculos_layout.xls` |
| Unidade de análise | O **vínculo** de emprego formal (não a pessoa: quem tem dois empregos aparece duas vezes) |
| População | Vínculos **ativos em 31/12**, critério oficial de estoque de empregos do MTE |
| Recorte | Região Nordeste, ano-base 2024 |

**Fica de fora:** trabalho informal (não existe na RAIS); vínculos encerrados antes de 31/12 (evita contar duas vezes quem trocou de emprego); contratos intermitentes (muitos têm zero hora no mês); vínculos abandonados (variável criada pelo MTE em 2024); e registros sem salário, sem horas ou com valores inválidos.

O recorte regional foi escolhido por viabilidade de processamento e por ser a região do grupo. Os resultados não se generalizam para o Brasil.

---

## 5. Análise dos 5 V's

| V | Na RAIS | Como o pipeline responde |
|---|---|---|
| **Volume** | 15.465.156 linhas só no arquivo do Nordeste; vários GB descompactado | Leitura em chunks de 500 mil linhas, leitura só das colunas necessárias e amostragem de 5% |
| **Variedade** | Dado estruturado, mas o layout muda entre anos: até 2022 usa `;` e nomes como `Sexo Trabalhador`; de 2023 em diante usa `,` e nomes como `Sexo - Código`. Encoding latin-1 | Detecção automática do separador e mapeamento das duas gerações de nomes para um nome padronizado |
| **Velocidade** | Publicação **anual** | Processamento em **lote (batch)**, com workflow agendado no GitHub Actions |
| **Veracidade** | 1.018.689 ativos sem remuneração, 340.516 com horas inválidas, 37.592 duplicatas, 124.656 abandonados, ~9,5% com raça não identificada | Regras de validação, remoção de duplicatas, tipagem controlada e relatório de qualidade |
| **Valor** | Medir a desigualdade de gênero × raça no mercado formal | Quatro KPIs interseccionais no painel |

A RAIS é Big Data sobretudo por **Volume** e **Veracidade**. Em Velocidade e Variedade ela é modesta.

---

## 6. Classificação dos tipos de dados

| Classificação | Na base |
|---|---|
| **Estruturado** | Os microdados da RAIS: arquivo texto delimitado, uma linha por vínculo, colunas fixas. É o único tipo usado no pipeline |
| **Semi-estruturado** | O relatório de qualidade gerado pelo ETL (`data/processed/relatorio_qualidade_<ano>.json`) |
| **Não estruturado** | Não utilizado. A RAIS não traz texto livre, imagens ou documentos |

Tipagem das variáveis usadas:

| Tipo | Variáveis |
|---|---|
| Categórica nominal | Sexo, raça/cor |
| Categórica ordinal | Escolaridade, faixa etária |
| Numérica discreta | Horas semanais, idade |
| Numérica contínua | Remuneração, salário-hora |
| Código identificador (parece número, mas não é quantidade) | Município (código IBGE), ocupação (CBO, pode começar com zero e por isso é lida como texto) |

---

## 7. Conformidade com a LGPD

A RAIS pública já vem sem identificadores diretos (nome, CPF, PIS, CNPJ). Dado anonimizado não é dado pessoal (LGPD, art. 12), salvo se a anonimização puder ser revertida. Mesmo assim, a base contém dado sensível (raça/cor, art. 5º, II) e permite **reidentificação por combinação de quase-identificadores** (ex.: município pequeno + idade exata + ocupação rara + salário). O projeto aplica:

| Medida | Princípio (art. 6º) |
|---|---|
| Das ~60 colunas, só 11 são usadas na análise (mais 6 lidas apenas para detectar duplicatas e descartadas em seguida) | Necessidade (minimização) |
| Deficiência, afastamento (pode revelar doença), nacionalidade e bairros **nunca são carregados** | Necessidade |
| Generalização: idade → faixa etária; município → UF; CBO de 6 dígitos → grande grupo (1 dígito) | Necessidade e segurança |
| O painel mostra só agregados, nunca registros individuais | Segurança e prevenção |
| Grupos com menos de 30 casos na amostra não são exibidos | Prevenção |
| Raça/cor usada exclusivamente para medir desigualdade | Finalidade e não discriminação |
| Credenciais fora do código e conexão com SSL | Segurança |

O uso dos dados se apoia na Lei de Acesso à Informação (Lei 12.527/2011) e na Política de Dados Abertos (Decreto 8.777/2016), com finalidade de interesse público compatível com a da publicação (LGPD, art. 7º, §3º).

---

## 8. Pipeline de ETL

```
Arquivo bruto (15,5 mi de linhas)
  └─ para cada chunk de 500 mil linhas:
       1. Extrair só as colunas necessárias (usecols, tudo como texto)
       2. Padronizar nomes de colunas (sem acento, minúsculas, duas gerações de layout)
       3. Converter tipos (texto → número; vírgula ou ponto decimal; CBO segue texto)
       4. Recorte da população: ativo em 31/12, não intermitente, não abandonado
       5. Remover duplicatas
       6. Tratar nulos e inválidos
       7. Derivar variáveis: UF, faixa etária, grande grupo CBO, salário-hora
       8. Minimizar: manter só as colunas da tabela fato
       9. Amostra aleatória simples de 5% (semente fixa, peso amostral = 20)
      10. Carregar no PostgreSQL com COPY
  └─ relatório de qualidade (JSON) + tamanho do banco
```

**Decisões de tratamento**
- **Sem imputação** de salário, horas, sexo ou idade: preencher um salário ausente criaria o próprio dado que se quer medir e enviesaria o gap. Essas linhas são removidas.
- **Raça não identificada é mantida** como categoria "Não informado": a linha tem salário válido, e a proporção de não informados é um indicador de qualidade. Ela só fica fora das comparações entre grupos raciais.
- **Duplicatas:** como não há identificador do trabalhador, duas linhas iguais nas colunas de análise podem ser pessoas diferentes. Só é duplicata a linha idêntica também em CNAE, mês de admissão, tempo de emprego, tipo de vínculo, remuneração de dezembro e tamanho do estabelecimento. A verificação é feita dentro de cada chunk.
- **Pandas em vez de PySpark:** com o recorte regional e a leitura em chunks, o volume cabe numa máquina. O Spark exigiria um cluster sem ganho real.

**Resultado da execução (RAIS 2024, Nordeste)**

| Etapa | Linhas |
|---|---|
| Lidas | 15.465.156 |
| − Inativas em 31/12 | 4.729.467 |
| − Intermitentes | 59.329 |
| − Abandonadas | 124.656 |
| − Duplicatas | 37.592 |
| − Horas fora de 1 a 44 | 340.516 |
| − Remuneração nula | 1.018.689 |
| − Idade inválida | 140 |
| − Remuneração implausível | 3.829 |
| **Válidas** | **9.150.938** |
| **Carregadas (amostra de 5%)** | **457.545** |
| **Tamanho do banco** | **54,3 MB de 1 GB** |
| **Tempo de execução** | **230 s** |

**Como o limite de 1 GB foi respeitado:** cada linha tratada ocupa ~105 bytes no banco. Os 9,15 milhões de vínculos válidos ocupariam ~960 MB, sem margem para índices, logs e operação. A solução combinou recorte regional, seleção e generalização de colunas, tipos compactos (`SMALLINT`, `REAL`), modelo estrela (códigos na fato, textos uma vez nas dimensões) e amostragem aleatória de 5%. A amostra preserva a precisão estatística (margem de erro de décimos de ponto percentual) e mantém as consultas rápidas no servidor de 1 CPU. Optou-se por amostra de registros, e não por dados agregados, porque agregados não permitem recalcular a mediana nem cruzar filtros livremente.

---

## 9. Modelagem e justificativa do banco de dados

**Relacional (PostgreSQL), e não NoSQL:**
- os dados são **estruturados**, com esquema fixo;
- as análises são **agregações e cruzamentos** (gênero × raça × UF × escolaridade), que o SQL faz nativamente, inclusive mediana (`percentile_cont`);
- **chaves estrangeiras e restrições `CHECK`** garantem a integridade (Veracidade);
- um banco NoSQL (como o OpenSearch) seria indicado para texto livre, documentos JSON ou logs, que a base não tem.

**Modelo estrela**

```mermaid
erDiagram
    fato_vinculo }o--|| dim_tempo : ano
    fato_vinculo }o--|| dim_localidade : uf_codigo
    fato_vinculo }o--|| dim_sexo : sexo
    fato_vinculo }o--|| dim_raca_cor : raca_cor
    fato_vinculo }o--|| dim_faixa_etaria : faixa_etaria
    fato_vinculo }o--|| dim_escolaridade : escolaridade
    fato_vinculo }o--|| dim_ocupacao : grande_grupo_cbo
```

- **Estrela, e não snowflake:** as dimensões têm no máximo 27 linhas. Normalizá-las mais não economizaria espaço relevante e só acrescentaria JOINs.
- **Uma tabela por dimensão**, e não uma tabela genérica de códigos: os códigos se repetem entre conceitos (2 = feminino em sexo, 2 = branca em raça), e cada dimensão tem atributos próprios (grupo racial, região, "é liderança").
- **Códigos na fato, textos nas dimensões:** o texto "Parda" é guardado uma vez, e não 457 mil vezes.
- **View `vw_vinculos`:** junta a fato às dimensões e cria o grupo interseccional. O painel consulta só essa view.
- **Índice** em `(ano, uf_codigo)`, os filtros mais usados.
- **Carga idempotente:** antes de carregar um ano, a carga anterior daquele ano é apagada.

---

## 10. Dicionário de dados

### 10.1 Colunas da RAIS utilizadas

| Coluna original (layout 2024) | Uso | Transformação |
|---|---|---|
| `Sexo - Código` | Eixo de gênero | 1 = Masculino, 2 = Feminino |
| `Raça Cor - Código` | Eixo racial | Códigos inválidos → 9 (Não identificado) |
| `Vl Rem Média Nom` | Numerador do salário-hora | Texto → número (aceita vírgula ou ponto decimal) |
| `Qtd Hora Contr` | Denominador do salário-hora | Texto → inteiro; válido de 1 a 44 |
| `Escolaridade Após 2005 - Código` | Controle e filtro | 11 códigos → 4 níveis |
| `Idade` | Filtro | Idade exata → faixa etária; válida de 14 a 90 |
| `Município - Código` | Filtro geográfico | 2 primeiros dígitos → UF |
| `CBO 2002 Ocupação - Código` | Funil de liderança | Lido como texto; 1º dígito → grande grupo |
| `Ind Vínculo Ativo 31/12 - Código` | Filtro de população | Mantém = 1 |
| `Ind Trabalho Intermitente - Código` | Filtro de população | Remove = 1 |
| `Ind Vínculo Abandonado - Código` | Filtro de população | Remove = 1 |

### 10.2 Tabela fato `fato_vinculo` (uma linha por vínculo amostrado)

| Coluna | Tipo | Descrição |
|---|---|---|
| `id_vinculo` | BIGSERIAL (PK) | Identificador técnico da linha |
| `ano` | SMALLINT (FK) | Ano-base |
| `uf_codigo` | SMALLINT (FK) | Código IBGE da UF |
| `sexo` | SMALLINT (FK) | Código do sexo |
| `raca_cor` | SMALLINT (FK) | Código da raça/cor |
| `faixa_etaria` | SMALLINT (FK) | Código da faixa etária |
| `escolaridade` | SMALLINT (FK) | Código da escolaridade |
| `grande_grupo_cbo` | SMALLINT (FK) | Grande grupo da ocupação (−1 = não informado) |
| `horas_semanais` | SMALLINT | Horas contratadas por semana (1 a 44) |
| `remuneracao_media` | NUMERIC(12,2) | Remuneração média mensal nominal (R$) |
| `salario_hora` | NUMERIC(10,2) | Remuneração ÷ (horas × 4,345) (R$) |
| `peso` | REAL | Peso amostral = 1 ÷ fração amostrada (= 20) |

### 10.3 Dimensões

**`dim_raca_cor`**

| Código | Raça/cor | Grupo racial |
|---|---|---|
| 1 | Indígena | Indígena |
| 2 | Branca | Branca |
| 4 | Preta | **Negra** |
| 6 | Amarela | Amarela |
| 8 | Parda | **Negra** |
| 9 | Não identificado | Não informado |

**`dim_sexo`:** 1 = Masculino, 2 = Feminino.

**`dim_escolaridade`**

| Códigos | Descrição | Nível agregado |
|---|---|---|
| 1 a 4 | Analfabeto até 9º ano incompleto | Fundamental incompleto |
| 5 e 6 | Fundamental completo, médio incompleto | Fundamental completo |
| 7 e 8 | Médio completo, superior incompleto | Médio completo |
| 9 a 11 | Superior completo, mestrado, doutorado | Superior completo |
| 0 | Não informado | Não informado |

**`dim_faixa_etaria`:** 14 a 17 · 18 a 24 · 25 a 29 · 30 a 39 · 40 a 49 · 50 a 64 · 65 anos ou mais.

**`dim_localidade`:** código IBGE, sigla, nome e região das 27 UFs.

**`dim_ocupacao`** (grande grupo da CBO 2002)

| Código | Grande grupo | Liderança? |
|---|---|---|
| 0 | Forças Armadas, policiais e bombeiros militares | Não |
| 1 | Dirigentes, gerentes e membros superiores do poder público | **Sim** |
| 2 | Profissionais das ciências e das artes | Não |
| 3 | Técnicos de nível médio | Não |
| 4 | Trabalhadores de serviços administrativos | Não |
| 5 | Trabalhadores dos serviços e vendedores do comércio | Não |
| 6 | Trabalhadores agropecuários, florestais e da pesca | Não |
| 7 e 8 | Trabalhadores da produção de bens e serviços industriais | Não |
| 9 | Trabalhadores em serviços de reparação e manutenção | Não |
| −1 | Não informado | Não |

**`dim_tempo`:** ano-base.

---

## 11. Regras de negócio e métricas

| Regra | Definição | Justificativa |
|---|---|---|
| População | Vínculos ativos em 31/12, sem intermitentes nem abandonados | Critério oficial de estoque do MTE |
| Salário-hora | `remuneração média mensal ÷ (horas semanais × 4,345)` | Compara o valor da hora, neutralizando jornadas menores (4,345 = semanas médias por mês) |
| Grupo racial | Preta + Parda = Negra | Critério do IBGE e do Estatuto da Igualdade Racial (Lei 12.288/2010) |
| Grupo interseccional | Sexo × grupo racial (ex.: "Mulher negra") | Recorte central do problema |
| Referência | Homem branco | Grupo de comparação do gap |
| Liderança | CBO grande grupo 1 (dirigentes e gerentes) | Base do funil de liderança |
| Validade | Horas de 1 a 44; idade de 14 a 90; remuneração > 0 e entre 0,3 e 150 salários mínimos | Remove registros impossíveis ou implausíveis (44 h = limite constitucional) |
| Supressão | Grupos com menos de 30 casos na amostra não são exibidos | Estabilidade estatística e LGPD |

**KPIs**

| KPI | Fórmula | Pergunta |
|---|---|---|
| Salário-hora por grupo | Média ou mediana do salário-hora | Existe diferença? |
| Gap interseccional | `(SH homem branco − SH grupo) ÷ SH homem branco` | Quem é mais prejudicado? |
| Gap com mesma escolaridade | O mesmo gap, dentro de cada nível de escolaridade | A escolaridade explica a diferença? |
| Índice de representação na liderança | `% do grupo entre líderes ÷ % do grupo entre todos` (1,0 = proporcional) | O funil afunila para alguns grupos? |

---

## 12. Dashboard

Publicado no Streamlit Cloud: `COLE_AQUI_O_LINK_DO_STREAMLIT_CLOUD`

- **4 KPIs:** salário-hora da mulher negra, gap contra o homem branco, gap entre quem tem ensino superior e índice de liderança.
- **Filtros cruzados:** ano, estado (UF), sexo, raça/cor, faixa etária e escolaridade.
- **Seletor de métrica:** mediana ou média do salário-hora.
- **Gráficos:** salário-hora por grupo; gap por grupo; salário-hora por escolaridade e grupo; índice de liderança.
- **Drill-down:** gap da mulher negra em cada estado do Nordeste e detalhamento por grupo do estado escolhido.

Os filtros de sexo e raça/cor alteram os grupos exibidos; o gap continua calculado contra o homem branco, mesmo quando ele não está selecionado.

---

## 13. Segurança e gestão de credenciais

- Nenhuma senha, token ou string de conexão é escrita no código.
- **Local:** token da Aiven em `terraform/terraform.tfvars`; conexão do banco em `.env` (`DATABASE_URL`).
- **`.gitignore`:** bloqueia `.env`, `*.tfvars`, `*.tfstate` (o estado do Terraform guarda a senha em texto puro), `.streamlit/secrets.toml` e os dados brutos.
- **Terraform:** o token e a `database_url` são marcados como `sensitive`.
- **GitHub Actions:** `DATABASE_URL` vem de GitHub Secrets.
- **Streamlit Cloud:** `DATABASE_URL` vem da tela de Secrets do app.
- **Conexão com SSL** (`sslmode=require`).
- Em caso de exposição de uma credencial, ela deve ser rotacionada (reset da senha na Aiven + `terraform apply -refresh-only` + atualização do `.env` e dos Secrets).

---

## 14. Guia de reprodução (Deployment Guide)

### 14.1 Pré-requisitos
- Python 3.11 ou superior, Terraform 1.5 ou superior, Git e 7-Zip.
- Conta gratuita na [Aiven](https://console.aiven.io/signup) e um **token de API** (perfil → Tokens → Generate token).

### 14.2 Provisionar o banco com Terraform
```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # preencha aiven_api_token e aiven_project
terraform init
terraform plan
terraform apply                                # confirme com "yes"
```

### 14.3 Configurar a conexão
Na raiz do projeto, crie o arquivo `.env` (veja `.env.example`):
```bash
echo "DATABASE_URL=$(cd terraform && terraform output -raw database_url)" > .env
```
No Windows (PowerShell):
```powershell
cd terraform
$url = terraform output -raw database_url
Set-Content -Path ..\.env -Value "DATABASE_URL=$url" -Encoding ascii
```

### 14.4 Baixar os microdados
Baixe `ftp://ftp.mtps.gov.br/pdet/microdados/RAIS/2024/RAIS_VINC_PUB_NORDESTE.7z` e extraia para `data/raw/`. No Windows, use `curl.exe` (no PowerShell, `curl` é um apelido de outro comando):
```bash
curl.exe -O ftp://ftp.mtps.gov.br/pdet/microdados/RAIS/2024/RAIS_VINC_PUB_NORDESTE.7z
```

### 14.5 Rodar o ETL
```bash
pip install -r etl/requirements.txt
python -m etl.pipeline --ano 2024 data/raw/RAIS_VINC_PUB_NORDESTE.COMT
```
Parâmetro opcional: `--fracao 0.05` (fração da amostra). O relatório de qualidade é salvo em `data/processed/`.

Para testar sem baixar a RAIS:
```bash
python -m etl.gerar_dados_teste --linhas 200000 --saida data/raw/TESTE.txt
python -m etl.pipeline --ano 2024 data/raw/TESTE.txt
```

### 14.6 Rodar o dashboard localmente
```bash
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

### 14.7 Publicar no Streamlit Cloud
1. Envie o repositório para o GitHub (confira que `.env`, `*.tfvars` e `*.tfstate` **não** foram enviados).
2. Em [share.streamlit.io](https://share.streamlit.io), clique em **Create app** e escolha o repositório, a branch e o arquivo principal `dashboard/app.py`.
3. Em **Advanced settings → Secrets**, cole:
   ```toml
   DATABASE_URL = "postgresql://avnadmin:SENHA@HOST:PORTA/rais?sslmode=require"
   ```
4. Clique em **Deploy**.

### 14.8 ETL no GitHub Actions (opcional)
Cadastre o secret `DATABASE_URL` em **Settings → Secrets and variables → Actions** e execute o workflow **ETL RAIS** em **Actions → Run workflow**.

> O plano gratuito da Aiven desliga o serviço após um período de inatividade. Antes de usar o painel, confira no console se o serviço está **Running** e, se necessário, clique em **Power on**.

---

## 15. Limitações

- A RAIS cobre só o **emprego formal**. Como há proporcionalmente mais pessoas negras na informalidade, a desigualdade real tende a ser maior.
- A raça/cor é **informada pelo empregador**, e ~9,5% dos registros estão como "não identificado".
- O gap mostra **diferença, não causa**. O controle por escolaridade ajuda, mas setor e experiência não são controlados.
- O **recorte do Nordeste** não permite generalizar para o Brasil.
- Os indicadores são **estimativas de uma amostra** aleatória; cruzamentos pequenos têm menos precisão.
- Duplicatas em chunks diferentes não são detectadas.
- O banco gratuito **desliga por inatividade**.
