# =============================================================================
# variables.tf — parâmetros da infraestrutura
# Separar variáveis do main.tf permite reaproveitar o mesmo código mudando só
# os valores (ex.: outro projeto Aiven, outro nome de serviço).
# =============================================================================

variable "aiven_api_token" {
  description = "Token de API da Aiven (Console > User information > Tokens). SEGREDO."
  type        = string
  sensitive   = true # o Terraform não imprime este valor em plan/apply
}

variable "aiven_project" {
  description = "Nome do projeto na Aiven onde o serviço será criado."
  type        = string
}

variable "service_name" {
  description = "Nome do serviço PostgreSQL."
  type        = string
  default     = "pg-rais-gap-salarial"
}

variable "plan" {
  description = "Plano do serviço. Free tier: 1 CPU, 1 GB RAM, 1 GB de disco. Confira o identificador exato no Console (Create service > Free) ou com `avn service plans --service-type pg`."
  type        = string
  default     = "free-1-1gb"
}

variable "cloud_name" {
  description = "Nuvem/região. Deixe vazio no plano gratuito (a Aiven escolhe)."
  type        = string
  default     = ""
}

variable "database_name" {
  description = "Nome do banco lógico criado dentro do serviço."
  type        = string
  default     = "rais"
}
