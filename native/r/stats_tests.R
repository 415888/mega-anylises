#!/usr/bin/env Rscript
# =====================================================================
# stats_tests.R — backend estatístico
#
# R entra no projeto pelo que é canônico nele: testes de hipótese com
# implementações de referência. Recebe as frequências observadas por dezena
# e devolve os testes de aderência/normalidade em JSON.
#
# Protocolo: JSON em stdin, JSON em stdout.
#   { "op": "tests"|"ping", "frequencias": [f1..f60], "n_sorteios": 1000 }
#
# Dependências: jsonlite (obrigatório), nortest (opcional, Anderson-Darling).
#   install.packages(c("jsonlite", "nortest"))
# =====================================================================

suppressWarnings(suppressMessages({
  ok_json <- requireNamespace("jsonlite", quietly = TRUE)
}))

if (!ok_json) {
  cat('{"erro":"pacote jsonlite ausente: install.packages(\\"jsonlite\\")"}\n')
  quit(status = 1)
}

library(jsonlite)

entrada <- paste(readLines(file("stdin"), warn = FALSE), collapse = "")
if (nchar(trimws(entrada)) == 0) {
  cat('{"erro":"requisicao vazia"}\n')
  quit(status = 1)
}

req <- fromJSON(entrada, simplifyVector = TRUE)
op <- if (!is.null(req$op)) req$op else ""

if (identical(op, "ping")) {
  cat(toJSON(list(backend = "r", ok = TRUE), auto_unbox = TRUE), "\n", sep = "")
  quit(status = 0)
}

freq <- as.numeric(req$frequencias)
if (length(freq) == 0) {
  cat('{"erro":"campo frequencias vazio"}\n')
  quit(status = 1)
}

t0 <- Sys.time()
res <- list(backend = "r", n_dezenas = length(freq))

# --- Aderência à uniforme (qui-quadrado) -----------------------------
qui <- suppressWarnings(chisq.test(freq))
res$chi2_stat <- unname(qui$statistic)
res$chi2_df <- unname(qui$parameter)
res$chi2_p <- unname(qui$p.value)
res$uniforme <- unname(qui$p.value) > 0.05

# --- Normalidade da distribuição de frequências ----------------------
if (length(freq) >= 3 && length(freq) <= 5000) {
  sw <- shapiro.test(freq)
  res$shapiro_stat <- unname(sw$statistic)
  res$shapiro_p <- unname(sw$p.value)
  res$shapiro_normal <- unname(sw$p.value) > 0.05
}

media <- mean(freq)
desvio <- sd(freq)
if (is.finite(desvio) && desvio > 0) {
  ks <- suppressWarnings(ks.test(freq, "pnorm", mean = media, sd = desvio))
  res$ks_stat <- unname(ks$statistic)
  res$ks_p <- unname(ks$p.value)
  res$ks_normal <- unname(ks$p.value) > 0.05
}

if (requireNamespace("nortest", quietly = TRUE)) {
  ad <- nortest::ad.test(freq)
  res$anderson_stat <- unname(ad$statistic)
  res$anderson_p <- unname(ad$p.value)
  res$anderson_normal <- unname(ad$p.value) > 0.05
} else {
  res$anderson_aviso <- "pacote nortest ausente: install.packages(\"nortest\")"
}

# --- Descritivas e medidas de concentração ---------------------------
res$media <- media
res$mediana <- median(freq)
res$desvio_padrao <- desvio
res$variancia <- var(freq)
res$coef_variacao <- if (media != 0) 100 * desvio / media else NA
res$indice_dispersao <- if (media != 0) var(freq) / media else NA

p <- freq / sum(freq)
p_pos <- p[p > 0]
res$entropia <- -sum(p_pos * log2(p_pos))
res$entropia_maxima <- log2(length(freq))

ordenado <- sort(freq)
n <- length(ordenado)
acum <- cumsum(ordenado)
res$indice_gini <- (n + 1 - 2 * sum(acum) / acum[n]) / n

# --- Teste de proporção por dezena (binomial exato, com Holm) --------
n_sorteios <- if (!is.null(req$n_sorteios)) as.numeric(req$n_sorteios) else sum(freq) / 6
if (is.finite(n_sorteios) && n_sorteios > 0) {
  p0 <- 6 / length(freq)
  pvals <- sapply(freq, function(f) {
    binom.test(round(f), round(n_sorteios), p = p0)$p.value
  })
  ajustados <- p.adjust(pvals, method = "holm")
  res$binom_p_min <- min(pvals)
  res$binom_significativos_holm <- sum(ajustados < 0.05)
  res$dezenas_significativas <- which(ajustados < 0.05)
}

res$segundos <- as.numeric(difftime(Sys.time(), t0, units = "secs"))

cat(toJSON(res, auto_unbox = TRUE, digits = 10, na = "null"), "\n", sep = "")
