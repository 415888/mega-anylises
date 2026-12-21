#!/bin/sh
# Prepara o volume de dados e entrega para o comando do contêiner.
#
# Na primeira vez o volume /dados está vazio: copia o banco de concursos, as
# planilhas e os jogos salvos que vieram na imagem. Depois disso o volume é a
# fonte da verdade e nunca é sobrescrito (o Caderno e os bancos atualizados
# pela Caixa ficam lá).
set -eu

DADOS="${MEGASENA_DATA_DIR:-/dados}"
mkdir -p "$DADOS/planilhas"

if [ ! -f "$DADOS/megasena.db" ]; then
  echo "[megasena] volume novo: copiando os dados iniciais para $DADOS"
  cp -n /app/data/megasena.db "$DADOS/"
  cp -n /app/data/jogos_megasena.json "$DADOS/" 2>/dev/null || true
  cp -n /app/data/planilhas/* "$DADOS/planilhas/" 2>/dev/null || true
fi

exec "$@"
