# syntax=docker/dockerfile:1
# =====================================================================
# Imagem do app Mega-Sena para o modo servidor (app na nuvem).
#
#   docker build -t megasena .
#   docker run -p 8000:8000 -v megasena-dados:/dados megasena
#
# Funciona em amd64 e arm64 (VM Ampere da Oracle). O kernel C++ é compilado
# no primeiro estágio; o R e o Julia ficam fora para a imagem continuar leve.
# =====================================================================

# COM_CPP=0 pula o kernel C++ (imagem sem compilador; o app usa só o Python).
ARG COM_CPP=1

# ---- 1. compila o kernel C++ ------------------------------------------
FROM python:3.12-slim AS kernel
ARG COM_CPP
WORKDIR /app
COPY run.py ./
COPY src ./src
COPY native/cpp ./native/cpp
RUN mkdir -p build \
 && if [ "$COM_CPP" = "1" ]; then \
      apt-get update \
      && apt-get install -y --no-install-recommends g++ \
      && rm -rf /var/lib/apt/lists/* \
      && python run.py build; \
    fi

# ---- 2. imagem final ----------------------------------------------------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MPLBACKEND=Agg \
    MEGASENA_DATA_DIR=/dados \
    MEGASENA_OUTPUT_DIR=/tmp/megasena-saida \
    MEGASENA_HOST=0.0.0.0 \
    MEGASENA_PORT=8000 \
    MEGASENA_ATUALIZAR=1 \
    MEGASENA_BACKEND=auto

WORKDIR /app
COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY run.py pyproject.toml ./
COPY src ./src
COPY native ./native
COPY tests ./tests
# Dados iniciais (iguais aos do repositório): copiados para o volume /dados
# só na primeira vez; os testes também leem daqui.
COPY data ./data
COPY --from=kernel /app/build ./build
COPY docker/entrypoint.sh /usr/local/bin/megasena-entrypoint

RUN chmod +x /usr/local/bin/megasena-entrypoint \
 && useradd --create-home --uid 10001 megasena \
 && mkdir -p /dados \
 && chown -R megasena:megasena /dados /app

USER megasena
VOLUME ["/dados"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8000/api/saude', timeout=4); sys.exit(0)"

ENTRYPOINT ["megasena-entrypoint"]
CMD ["python", "run.py", "web", "--sem-navegador"]
