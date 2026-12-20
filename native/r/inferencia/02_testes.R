#!/usr/bin/env Rscript
# =====================================================================
# Etapa 2 do roadmap de inferência — testes de aleatoriedade (versão em R)
#
# Mesmos testes e mesmos números de `python run.py inferencia testes`:
# frequência (qui-quadrado corrigido x59/54), pares, primos, soma,
# intervalos entre aparições, repetidas do concurso anterior, sequências
# (Wald-Wolfowitz) e dezenas seguidas (binomial exato), com Holm.
#
# Uso (na pasta do repositório):
#   Rscript native/r/inferencia/02_testes.R [data/megasena.db] [de] [ate]
#
# Dependências: install.packages(c("DBI", "RSQLite"))
# =====================================================================

args <- commandArgs(trailingOnly = TRUE)
banco <- if (length(args) >= 1) args[1] else file.path("data", "megasena.db")
de <- if (length(args) >= 2) as.integer(args[2]) else NA
ate <- if (length(args) >= 3) as.integer(args[3]) else NA

for (pkg in c("DBI", "RSQLite")) {
  if (!requireNamespace(pkg, quietly = TRUE)) {
    stop(sprintf('pacote %s ausente: install.packages(c("DBI", "RSQLite"))', pkg))
  }
}
if (!file.exists(banco)) stop("banco não encontrado: ", banco)

sql <- "SELECT numero, d1, d2, d3, d4, d5, d6 FROM concurso WHERE 1 = 1"
if (!is.na(de)) sql <- paste(sql, "AND numero >=", de)
if (!is.na(ate)) sql <- paste(sql, "AND numero <=", ate)
con <- DBI::dbConnect(RSQLite::SQLite(), banco, flags = RSQLite::SQLITE_RO)
d <- DBI::dbGetQuery(con, paste(sql, "ORDER BY numero"))
DBI::dbDisconnect(con)

m <- as.matrix(d[, -1])
n <- nrow(m)
N <- 60; K <- 6; p <- K / N
if (n < 50) stop("amostra pequena: ", n, " concursos (mínimo 50)")

# Junta células vizinhas até cada uma ter ao menos 5 esperados.
agrupar <- function(obs, esp, minimo = 5) {
  o2 <- c(); e2 <- c(); ao <- 0; ae <- 0
  for (i in seq_along(obs)) {
    ao <- ao + obs[i]; ae <- ae + esp[i]
    if (ae >= minimo) { o2 <- c(o2, ao); e2 <- c(e2, ae); ao <- 0; ae <- 0 }
  }
  if (ae > 0) {
    if (length(o2)) { k <- length(o2); o2[k] <- o2[k] + ao; e2[k] <- e2[k] + ae }
    else { o2 <- ao; e2 <- ae }
  }
  list(obs = o2, esp = e2)
}

qui <- function(obs, probs) {
  g <- agrupar(obs, probs * sum(obs))
  est <- sum((g$obs - g$esp)^2 / g$esp)
  gl <- length(g$obs) - 1
  c(est = est, gl = gl, p = pchisq(est, gl, lower.tail = FALSE))
}

res <- list()

# 1) Frequência — qui-quadrado corrigido para sorteio sem reposição
freq <- tabulate(m, nbins = N)
pearson <- sum((freq - n * p)^2 / (n * p))
est <- pearson * (N - 1) / (N - K)
res$frequencia <- c(est = est, gl = N - 1, p = pchisq(est, N - 1, lower.tail = FALSE))

# 2-3) Pares e primos — hipergeométrica
pares <- rowSums(m %% 2 == 0)
res$pares <- qui(tabulate(pares + 1, K + 1), dhyper(0:K, 30, 30, K))
primos_set <- c(2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59)
primos <- rowSums(matrix(m %in% primos_set, nrow = n))
res$primos <- qui(tabulate(primos + 1, K + 1), dhyper(0:K, 17, 43, K))

# 4) Soma — distribuição exata por programação dinâmica, 10 faixas
smax <- sum((N - K + 1):N)
dp <- matrix(0, K + 1, smax + 1); dp[1, 1] <- 1      # dp[k+1, s+1]
for (x in 1:N) for (k in min(K, x):1) {
  dp[k + 1, (x + 1):(smax + 1)] <- dp[k + 1, (x + 1):(smax + 1)] + dp[k, 1:(smax + 1 - x)]
}
prob_soma <- dp[K + 1, ] / choose(N, K)
acum <- cumsum(prob_soma)
cortes <- sapply(seq(0.1, 0.9, by = 0.1), function(q) which(acum >= q)[1] - 1)  # soma
limites <- c(sum(1:K), cortes + 1, smax + 1)
somas <- rowSums(m)
obs_s <- pr_s <- numeric(length(limites) - 1)
for (i in seq_len(length(limites) - 1)) {
  lo <- limites[i]; hi <- limites[i + 1]
  obs_s[i] <- sum(somas >= lo & somas < hi)
  pr_s[i] <- sum(prob_soma[(lo:(hi - 1)) + 1])
}
res$soma <- qui(obs_s, pr_s)

# 5) Intervalos entre aparições — geométrica(p = 0,1), 1..40 e cauda
gaps <- unlist(lapply(1:N, function(dz) diff(which(rowSums(m == dz) > 0))))
ks <- 1:40
pr_g <- c(p * (1 - p)^(ks - 1), (1 - p)^40)
obs_g <- c(sapply(ks, function(k) sum(gaps == k)), sum(gaps > 40))
res$atrasos <- qui(obs_g, pr_g)

# 6) Repetidas do concurso anterior — hipergeométrica(6 em 60)
rep_ant <- sapply(2:n, function(i) length(intersect(m[i, ], m[i - 1, ])))
res$repeticao <- qui(tabulate(rep_ant + 1, K + 1), dhyper(0:K, K, N - K, K))

# 7) Sequências (Wald-Wolfowitz) da soma acima/abaixo de 183
s <- somas[somas != 183] > 183
n1 <- sum(s); n2 <- sum(!s); nn <- n1 + n2
runs <- 1 + sum(s[-1] != s[-length(s)])
mu <- 2 * n1 * n2 / nn + 1
v <- 2 * n1 * n2 * (2 * n1 * n2 - nn) / (nn^2 * (nn - 1))
z <- (runs - mu) / sqrt(v)
res$sequencias <- c(est = z, gl = NA, p = 2 * pnorm(-abs(z)))

# 8) Dezenas seguidas — binomial exato
p0 <- 1 - choose(N - K + 1, K) / choose(N, K)
tem <- sum(apply(m, 1, function(x) any(diff(x) == 1)))
res$consecutivos <- c(est = tem / n, gl = NA, p = binom.test(tem, n, p0)$p.value)

# --- Tabela com Holm ----------------------------------------------------
tab <- do.call(rbind, res)
holm <- p.adjust(tab[, "p"], method = "holm")
cat(sprintf("\nETAPA 2 — TESTES DE ALEATORIEDADE (R)  (%d concursos, %d a %d)\n",
            n, d$numero[1], d$numero[n]))
cat(strrep("=", 70), "\n")
cat(sprintf("  %-14s %12s %4s %9s %9s   %s\n", "teste", "estatística", "gl", "p", "p Holm",
            "decisão (α=0.05)"))
for (i in seq_len(nrow(tab))) {
  cat(sprintf("  %-14s %12.3f %4s %9.4f %9.4f   %s\n", rownames(tab)[i], tab[i, "est"],
              ifelse(is.na(tab[i, "gl"]), "-", tab[i, "gl"]), tab[i, "p"], holm[i],
              ifelse(holm[i] < 0.05, "REJEITA H0", "não rejeita")))
}
cat(sprintf("\n  dezena mais sorteada: %02d (%dx); menos: %02d (%dx); acaso: %.1f ± %.1f\n",
            which.max(freq), max(freq), which.min(freq), min(freq), n * p, sqrt(n * p * (1 - p))))
