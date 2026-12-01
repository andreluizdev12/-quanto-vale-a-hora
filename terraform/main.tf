# =============================================================================
# main.tf — Infraestrutura como Código (IaC) do projeto
# -----------------------------------------------------------------------------
# O que este arquivo faz:
#   1. Declara qual "provider" o Terraform vai usar (o plugin da Aiven).
#   2. Cria um serviço PostgreSQL gerenciado na Aiven (plano gratuito).
#   3. Cria, dentro desse serviço, o banco de dados "rais".
#
# Por que IaC? Porque a infraestrutura fica descrita em texto, versionada no
# Git e reproduzível: qualquer pessoa do grupo roda `terraform apply` e obtém
# exatamente o mesmo banco, sem clicar em telas. `terraform destroy` apaga tudo.
#
# Fluxo:  terraform init  ->  terraform plan  ->  terraform apply
# =============================================================================

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aiven = {
      source  = "aiven/aiven"
      version = ">= 4.0.0, < 5.0.0"
    }
  }
}

# O token NUNCA fica escrito aqui. Ele vem da variável aiven_api_token,
# preenchida pelo arquivo terraform.tfvars (que está no .gitignore) ou pela
# variável de ambiente TF_VAR_aiven_api_token.
provider "aiven" {
  api_token = var.aiven_api_token
}

# -----------------------------------------------------------------------------
# Serviço PostgreSQL gerenciado (PaaS): a Aiven cuida de servidor, backups,
# atualizações e monitoramento. Nós só usamos o banco.
# -----------------------------------------------------------------------------
resource "aiven_pg" "rais" {
  project      = var.aiven_project
  service_name = var.service_name
  plan         = var.plan

  # No plano gratuito a Aiven escolhe a nuvem/região sozinha. Se a variável
  # vier vazia, passamos null e deixamos a Aiven decidir.
  cloud_name = var.cloud_name != "" ? var.cloud_name : null

  # Sem pg_version: a Aiven usa a versão padrão atual do PostgreSQL.
}

# Banco de dados lógico onde ficarão as tabelas do modelo estrela.
resource "aiven_pg_database" "rais" {
  project       = var.aiven_project
  service_name  = aiven_pg.rais.service_name
  database_name = var.database_name
}
