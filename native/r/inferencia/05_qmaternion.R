#!/usr/bin/env Rscript
# =====================================================================
# Etapa 5 do roadmap de inferência — Qmaternion contra o acaso (versão em R)
#
# Q = 32·X1 + 1·X2 + 16·X3 + 2·X4 + 8·X5 + 4·X6, Xi = bit de peso ci da dezena.
# Q reconstrói a própria dezena (bijeção), então o que se testa é cada
# cartão Xi como grupo: quantas das 6 dezenas caem nele (qui-quadrado contra a
# hipergeométrica) e a paridade dessa quantidade (binomial exato), com Holm.
# Mesmos números de `python run.py inferencia qmaternion` (p exato).
#
# Uso (na pasta do repositório):
#   Rscript native/r/inferencia/05_qmaternion.R [data/megasena.db]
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
con <- DBI::dbConnect(RSQLite::SQLite(), banco, flags = RSQLite::SQLITE_RO)
m <- as.matrix(DBI::dbGetQuery(con, "SELECT d1, d2, d3, d4, d5, d6 FROM concurso ORDER BY numero"))
DBI::dbDisconnect(con)
n <- nrow(m); N <- 60; K <- 6
pesos <- c(32, 1, 16, 2, 8, 4)

bits <- sapply(pesos, function(w) (1:N %/% w) %% 2)          # 60 x 6
stopifnot(all(bits %*% pesos == 1:N))                         # Q = n
Y <- 1 - 2 * bits
stopifnot(all(abs(sum(pesos) / 2 - Y %*% (pesos / 2) - 1:N) < 1e-12))  # Walsh-Hadamard

agrupar <- function(obs, esp, minimo = 5) {
  o2 <- c(); e2 <- c(); ao <- 0; ae <- 0
  for (i in seq_along(obs)) {
    ao <- ao + obs[i]; ae <- ae + esp[i]
    if (ae >= minimo) { o2 <- c(o2, ao); e2 <- c(e2, ae); ao <- 0; ae <- 0 }
  }
  if (ae > 0) { k <- length(o2); o2[k] <- o2[k] + ao; e2[k] <- e2[k] + ae }
  list(obs = o2, esp = e2)
}

linhas <- list()
for (i in 1:6) {
  cartao <- which(bits[, i] == 1)
  t <- length(cartao)
  cont <- rowSums(matrix(m %in% cartao, nrow = n))
  pmf <- dhyper(0:K, t, N - t, K)
  g <- agrupar(tabulate(cont + 1, K + 1), pmf * n)
  est <- sum((g$obs - g$esp)^2 / g$esp)
  linhas[[sprintf("cartao_X%d", i)]] <- c(est, pchisq(est, length(g$obs) - 1, lower.tail = FALSE))
  p_par <- sum(pmf[seq(1, K + 1, by = 2)])
  pares <- sum(cont %% 2 == 0)
  linhas[[sprintf("paridade_X%d", i)]] <- c(pares / n, binom.test(pares, n, p_par)$p.value)
}
tab <- do.call(rbind, linhas)
holm <- p.adjust(tab[, 2], method = "holm")

cat(sprintf("\nETAPA 5 — QMATERNION × ACASO (R)  (%d concursos)\n", n))
cat(strrep("=", 62), "\n")
cat("  reconstrução Q = n nas bases binária e de Walsh-Hadamard: OK\n\n")
cat(sprintf("  %-13s %12s %9s %9s  %s\n", "teste", "estatística", "p", "p Holm", "decisão"))
for (k in seq_len(nrow(tab))) {
  cat(sprintf("  %-13s %12.4f %9.4f %9.4f  %s\n", rownames(tab)[k], tab[k, 1], tab[k, 2], holm[k],
              ifelse(holm[k] < 0.05, "REJEITA H0", "não rejeita")))
}
