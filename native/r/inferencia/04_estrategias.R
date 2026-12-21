#!/usr/bin/env Rscript
# =====================================================================
# Etapa 4 do roadmap de inferência — estratégia contra o acaso (versão em R)
#
# Mesmo backtest de `python run.py inferencia estrategias`:
#   * o jogo do concurso i usa só os concursos 1..i-1 (sem olhar o futuro);
#   * empates desfeitos pela menor dezena;
#   * total de acertos comparado com carteiras aleatórias: p exato pela
#     convolução da hipergeométrica e p por Monte Carlo; Holm entre as
#     estratégias.
#
# Uso (na pasta do repositório):
#   Rscript native/r/inferencia/04_estrategias.R [data/megasena.db] [inicio] [janela] [B] [seed]
#
# Dependências: install.packages(c("DBI", "RSQLite"))
# =====================================================================

args <- commandArgs(trailingOnly = TRUE)
banco  <- if (length(args) >= 1) args[1] else file.path("data", "megasena.db")
inicio <- if (length(args) >= 2) as.integer(args[2]) else 100L
janela <- if (length(args) >= 3) as.integer(args[3]) else 100L
B      <- if (length(args) >= 4) as.integer(args[4]) else 2000L
seed   <- if (length(args) >= 5) as.integer(args[5]) else 42L

for (pkg in c("DBI", "RSQLite")) {
  if (!requireNamespace(pkg, quietly = TRUE)) {
    stop(sprintf('pacote %s ausente: install.packages(c("DBI", "RSQLite"))', pkg))
  }
}
con <- DBI::dbConnect(RSQLite::SQLite(), banco, flags = RSQLite::SQLITE_RO)
d <- DBI::dbGetQuery(con, "SELECT numero, d1, d2, d3, d4, d5, d6 FROM concurso ORDER BY numero")
DBI::dbDisconnect(con)
m <- as.matrix(d[, -1]); n <- nrow(m); N <- 60; K <- 6
set.seed(seed)

# 6 dezenas com maior (ou menor) valor; empate vai para a menor dezena
top6 <- function(v, maior) sort(order(if (maior) -v else v, 1:N)[1:K])

regras <- list(
  quentes          = function(f, fj, at, ant) top6(f, TRUE),
  frias            = function(f, fj, at, ant) top6(f, FALSE),
  atrasadas        = function(f, fj, at, ant) top6(at, TRUE),
  quentes_recentes = function(f, fj, at, ant) top6(fj, TRUE),
  repetir_anterior = function(f, fj, at, ant) sort(ant)
)

# Os 5 backtests numa única passada pelo histórico (índice R = índice Python + 1)
acertos <- matrix(0L, n - inicio, length(regras), dimnames = list(NULL, names(regras)))
f <- fj <- integer(N); ultimo <- rep(-1L, N)
for (i in 0:(n - 1)) {
  if (i >= inicio) {
    at <- ifelse(ultimo >= 0, i - ultimo, i + 1)
    for (r in names(regras)) {
      jogo <- regras[[r]](f, fj, at, m[i, ])
      acertos[i - inicio + 1, r] <- sum(jogo %in% m[i + 1, ])
    }
  }
  dz <- m[i + 1, ]
  f[dz] <- f[dz] + 1L; fj[dz] <- fj[dz] + 1L
  if (i - janela >= 0) { velho <- m[i - janela + 1, ]; fj[velho] <- fj[velho] - 1L }
  ultimo[dz] <- i
}

jogos <- n - inicio
pmf <- dhyper(0:K, K, N - K, K)
# Distribuição exata do total de acertos de `jogos` bilhetes aleatórios
dist <- 1
base <- pmf; e <- jogos
while (e > 0) {
  if (e %% 2 == 1) dist <- convolve(dist, rev(base), type = "open")
  e <- e %/% 2
  if (e > 0) base <- convolve(base, rev(base), type = "open")
}
dist <- pmax(dist, 0)
aleatorias <- colSums(matrix(rhyper(B * jogos, K, N - K, K), nrow = jogos))

totais <- colSums(acertos)
p_ex <- sapply(totais, function(t) min(1, sum(dist[(t + 1):length(dist)])))
p_mc <- sapply(totais, function(t) (sum(aleatorias >= t) + 1) / (B + 1))
holm <- p.adjust(p_ex, method = "holm")

cat(sprintf("\nETAPA 4 — ESTRATÉGIA × ACASO (R)  (concursos %d a %d: %d jogos; janela %d)\n",
            d$numero[inicio + 1], d$numero[n], jogos, janela))
cat(strrep("=", 78), "\n")
cat(sprintf("  acaso: %.0f acertos esperados (0,6 por jogo)\n\n", 0.6 * jogos))
cat(sprintf("  %-18s %8s %8s %9s %8s %8s  %s\n", "estratégia", "acertos", "média",
            "p exato", "p MC", "p Holm", "quadras"))
for (r in names(regras)) {
  cat(sprintf("  %-18s %8d %8.4f %9.4f %8.4f %8.4f  %d\n", r, totais[[r]], totais[[r]] / jogos,
              p_ex[[r]], p_mc[[r]], holm[[r]], sum(acertos[, r] >= 4)))
}
