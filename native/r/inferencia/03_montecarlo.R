#!/usr/bin/env Rscript
# =====================================================================
# Etapa 3 do roadmap de inferência — Monte Carlo como H0 (versão em R)
#
# Mesmo método de `python run.py inferencia montecarlo`:
#   * p-valor por Monte Carlo do teste de frequência (qui-quadrado
#     corrigido x59/54), das sequências e das repetidas do anterior;
#   * IC de Clopper-Pearson (binom.test) e Wilson (prop.test) por dezena,
#     com Bonferroni para os 60 intervalos;
#   * bootstrap percentil da soma média e da média de pares.
#
# Os geradores aleatórios de R e Python são diferentes: os p-valores batem
# dentro do erro de Monte Carlo, não casa por casa.
#
# Uso (na pasta do repositório):
#   Rscript native/r/inferencia/03_montecarlo.R [data/megasena.db] [B] [seed]
#
# Dependências: install.packages(c("DBI", "RSQLite"))
# =====================================================================

args <- commandArgs(trailingOnly = TRUE)
banco <- if (length(args) >= 1) args[1] else file.path("data", "megasena.db")
B <- if (length(args) >= 2) as.integer(args[2]) else 2000L
seed <- if (length(args) >= 3) as.integer(args[3]) else 42L

for (pkg in c("DBI", "RSQLite")) {
  if (!requireNamespace(pkg, quietly = TRUE)) {
    stop(sprintf('pacote %s ausente: install.packages(c("DBI", "RSQLite"))', pkg))
  }
}
con <- DBI::dbConnect(RSQLite::SQLite(), banco, flags = RSQLite::SQLITE_RO)
m <- as.matrix(DBI::dbGetQuery(con, "SELECT d1, d2, d3, d4, d5, d6 FROM concurso ORDER BY numero"))
DBI::dbDisconnect(con)

n <- nrow(m); N <- 60; K <- 6; p <- K / N
set.seed(seed)

# n concursos honestos (6 dezenas distintas de 1..60 por linha), vetorizado:
# cada linha recebe 60 chaves aleatórias em (linha, linha + 1); uma única
# ordenação global embaralha as 60 dezenas de cada linha e ficamos com as 6
# primeiras. As linhas não saem ordenadas, e nenhum teste aqui precisa disso.
simular <- function(n) {
  o <- order(rep(seq_len(n), each = N) + runif(n * N))
  t(matrix((o - 1) %% N + 1, nrow = N)[1:K, , drop = FALSE])
}

est_freq <- function(m) {
  f <- tabulate(m, N)
  sum((f - n * p)^2 / (n * p)) * (N - 1) / (N - K)
}
est_runs <- function(m) {
  s <- rowSums(m); s <- s[s != 183] > 183
  n1 <- sum(s); n2 <- sum(!s); nn <- n1 + n2
  r <- 1 + sum(s[-1] != s[-length(s)])
  mu <- 2 * n1 * n2 / nn + 1
  v <- 2 * n1 * n2 * (2 * n1 * n2 - nn) / (nn^2 * (nn - 1))
  abs((r - mu) / sqrt(v))
}
est_rep <- function(m) {
  pres <- matrix(FALSE, nrow(m), N)
  pres[cbind(rep(seq_len(nrow(m)), K), as.vector(m))] <- TRUE
  rep_ant <- rowSums(pres[-1, ] & pres[-nrow(m), ])
  obs <- tabulate(rep_ant + 1, K + 1)
  esp <- dhyper(0:K, K, N - K, K) * sum(obs)
  # mesmas células agrupadas do Python para n grande: 0, 1, 2, 3+
  o <- c(obs[1:3], sum(obs[4:7])); e <- c(esp[1:3], sum(esp[4:7]))
  sum((o - e)^2 / e)
}

testes <- list(frequencia = est_freq, sequencias = est_runs, repeticao = est_rep)
obs <- sapply(testes, function(f) f(m))
sims <- matrix(NA_real_, B, length(testes), dimnames = list(NULL, names(testes)))
for (b in seq_len(B)) {
  s <- simular(n)
  sims[b, ] <- sapply(testes, function(f) f(s))
}
k <- colSums(sweep(sims, 2, obs - 1e-12, ">="))
p_mc <- (k + 1) / (B + 1)

cat(sprintf("\nETAPA 3 — MONTE CARLO (R)  (%d concursos; %d históricos simulados, seed %d)\n",
            n, B, seed))
cat(strrep("=", 70), "\n")
cat(sprintf("  %-12s %12s %9s %22s\n", "teste", "estatística", "p MC", "IC 95% do p MC"))
for (t in names(testes)) {
  ic <- binom.test(k[[t]], B)$conf.int
  cat(sprintf("  %-12s %12.3f %9.4f      [%.4f, %.4f]\n", t, obs[[t]], p_mc[[t]], ic[1], ic[2]))
}
cat(sprintf("  frequência, p aproximado (qui-quadrado 59 g.l.): %.4f\n",
            pchisq(obs[["frequencia"]], N - 1, lower.tail = FALSE)))

# --- IC por dezena: Clopper-Pearson e Wilson, Bonferroni ---------------
conf <- 1 - 0.05 / N
f <- tabulate(m, N)
cat("\n  INTERVALOS POR DEZENA (95% conjunto, Bonferroni) que NÃO contêm 10%:\n")
nenhum <- TRUE
for (d in 1:N) {
  cp <- binom.test(f[d], n, conf.level = conf)$conf.int
  wi <- prop.test(f[d], n, conf.level = conf, correct = FALSE)$conf.int
  if (p < cp[1] || p > cp[2]) {
    nenhum <- FALSE
    cat(sprintf("   dezena %02d: %dx, taxa %.2f%%  CP [%.2f%%, %.2f%%]  Wilson [%.2f%%, %.2f%%]\n",
                d, f[d], 100 * f[d] / n, 100 * cp[1], 100 * cp[2], 100 * wi[1], 100 * wi[2]))
  }
}
if (nenhum) cat("   nenhuma\n")

# --- Bootstrap percentil -----------------------------------------------
boot <- function(fn) {
  v <- replicate(B, fn(m[sample.int(n, n, replace = TRUE), , drop = FALSE]))
  c(fn(m), quantile(v, c(0.025, 0.975)))
}
bs <- boot(function(x) mean(rowSums(x)))
bp <- boot(function(x) mean(rowSums(x %% 2 == 0)))
cat(sprintf("\n  BOOTSTRAP (%d reamostragens, IC 95%%)\n", B))
cat(sprintf("   soma média      %.4f  IC [%.4f, %.4f]  acaso: 183\n", bs[1], bs[2], bs[3]))
cat(sprintf("   pares (média)   %.4f  IC [%.4f, %.4f]  acaso: 3\n", bp[1], bp[2], bp[3]))
