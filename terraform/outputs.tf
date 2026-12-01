# =============================================================================
# outputs.tf — valores que o Terraform devolve depois do apply
# São usados para montar o DATABASE_URL do .env (ETL) e dos secrets (dashboard).
# Os que contêm senha são marcados como sensitive: só aparecem com
#   terraform output -raw database_url
# =============================================================================

output "pg_host" {
  description = "Host do PostgreSQL."
  value       = aiven_pg.rais.service_host
}

output "pg_port" {
  description = "Porta do PostgreSQL."
  value       = aiven_pg.rais.service_port
}

output "pg_user" {
  description = "Usuário administrador."
  value       = aiven_pg.rais.service_username
}

output "database_name" {
  value = aiven_pg_database.rais.database_name
}

# URI pronta para o SQLAlchemy, já apontando para o banco "rais" e exigindo SSL.
output "database_url" {
  description = "String de conexão completa (contém senha)."
  sensitive   = true
  value = format(
    "postgresql://%s:%s@%s:%s/%s?sslmode=require",
    aiven_pg.rais.service_username,
    aiven_pg.rais.service_password,
    aiven_pg.rais.service_host,
    aiven_pg.rais.service_port,
    aiven_pg_database.rais.database_name,
  )
}
