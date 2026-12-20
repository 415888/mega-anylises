#!/usr/bin/env Rscript
# =====================================================================
# Etapa 1 do roadmap de inferência — dados e hipóteses (versão em R)
#
# Mesmo conteúdo de `python run.py inferencia dados` e `... hipoteses`:
# confere se os concursos do banco servem para os testes e mostra o que o
# acaso prevê (H0) para o tamanho da amostra.
#
# Uso (na pasta do repositório):
#   Rscript native/r/inferencia/01_dados.R [data/megasena.db]
#
# Dependências: install.packages(c("DBI", "RSQLite"))
# =====================================================================

args <- commandArgs(trailingOnly = TRUE)
banco <- if (length(args) >= 1) args[1] else file.path("data", "megasena.db")

for (pkg in c("DBI", "RSQLite")) {
  if (!requireNamespace(pkg, quietly = TRUE)) {
    stop(sprintf('pacote %s ausente: install.packages(c("DBI", "RSQLite"))', pkg))
  }
}
if (!file.exists(banco)) stop("banco não encontrado: ", banco)

con <- DBI::dbConnect(RSQLite::SQLite(), banco, flags = RSQLite::SQLITE_RO)
d <- DBI::dbGetQuery(con, "SELECT numero, data_sorteio, d1, d2, d3, d4, d5, d6
                            FROM concurso ORDER BY numero")
DBI::dbDisconnect(con)

n <- nrow(d)
m <- as.matrix(d[, c("d1", "d2", "d3", "d4", "d5", "d6")])
minimo <- ceiling(5 * 60 / 6)  # 5 ocorrências esperadas por dezena

# --- Checagens ---------------------------------------------------------
saltos <- diff(d$numero)
lacunas <- which(saltos > 1)
faltando <- sum(saltos[lacunas] - 1)

fora <- apply(m, 1, function(x) any(x < 1 | x > 60))
repetida <- apply(m, 1, function(x) length(unique(x)) != 6)
desordenada <- apply(m, 1, function(x) any(diff(x) <= 0))
invalidos <- d$numero[fora | repetida | desordenada]

datas_fora <- d$numero[-1][d$data_sorteio[-1] < d$data_sorteio[-n]]
chave <- apply(m, 1, paste, collapse = "-")
iguais <- sum(duplicated(chave))

cat("\nETAPA 1 — DADOS (", banco, ")\n", sep = "")
cat(strrep("=", 60), "\n")
cat(sprintf("  concursos ........ %d  (%d a %d)\n", n, d$numero[1], d$numero[n]))
cat(sprintf("  período .......... %s a %s\n", d$data_sorteio[1], d$data_sorteio[n]))
cat(sprintf("  faltando ......... %d\n", faltando))
if (faltando > 0) {
  de <- d$numero[lacunas] + 1
  ate <- d$numero[lacunas + 1] - 1
  faixas <- ifelse(de == ate, as.character(de), sprintf("%d-%d", de, ate))
  cat("    ", paste(head(faixas, 10), collapse = ", "), "\n")
}
cat(sprintf("  inválidos ........ %d\n", length(invalidos)))
cat(sprintf("  datas fora de ordem %d\n", length(datas_fora)))
cat(sprintf("  resultados iguais  %d\n", iguais))
pronto <- n >= minimo && length(invalidos) == 0
cat(sprintf("\n  %s para a Etapa 2 (mínimo %d concursos).\n",
            if (pronto) "PRONTO" else "NÃO PRONTO", minimo))

# --- O que o acaso prevê (H0) -----------------------------------------
p <- 6 / 60
var_soma <- 6 * (60^2 - 1) / 12 * (60 - 6) / (60 - 1)
n_primos <- 17

cat(sprintf("\nO QUE O ACASO PREVÊ PARA %d CONCURSOS\n", n))
cat(sprintf("  frequência por dezena .. %.1f ± %.1f\n", n * p, sqrt(n * p * (1 - p))))
cat(sprintf("  soma das dezenas ....... %.0f ± %.2f\n", 6 * 61 / 2, sqrt(var_soma)))
cat(sprintf("  intervalo médio ........ %.0f concursos\n", 1 / p))
cat(sprintf("  repetidas do anterior .. %.2f por concurso\n", 36 / 60))
cat(sprintf("  com dezenas seguidas ... %.1f%% dos concursos\n",
            100 * (1 - choose(55, 6) / choose(60, 6))))
cat("  pares   0..6:", sprintf("%5.1f%%", 100 * dhyper(0:6, 30, 30, 6)), "\n")
cat("  primos  0..6:", sprintf("%5.1f%%", 100 * dhyper(0:6, n_primos, 60 - n_primos, 6)), "\n")

quit(status = if (pronto) 0 else 1)
