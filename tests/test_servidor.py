"""Modo servidor: health check, documentação escondida e limites das rotas pesadas.

Sem configuração, a API tem de continuar igual à do app local.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

import pytest

pytest.importorskip("fastapi", reason="fastapi não instalado")
from fastapi.testclient import TestClient  # noqa: E402

from megasena.engine import MegaSenaEngine  # noqa: E402
from megasena.web.api import criar_app  # noqa: E402
from megasena.web.producao import (  # noqa: E402
    ROTAS_PESADAS,
    ConfigServidor,
    FilaPesada,
    ServidorOcupado,
)


def _cliente(tmp_path, servidor: ConfigServidor | None = None) -> TestClient:
    engine = MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")
    return TestClient(criar_app(engine, frequencia_do_banco=False,
                                servidor=servidor or ConfigServidor()))


def test_saude_responde_sem_gravar(tmp_path):
    r = _cliente(tmp_path).get("/api/saude")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert not (tmp_path / "jogos.json").exists()


def test_documentacao_aparece_no_app_local(tmp_path):
    c = _cliente(tmp_path)
    assert c.get("/api/docs").status_code == 200
    assert c.get("/api/openapi.json").status_code == 200


def test_documentacao_some_em_producao(tmp_path):
    c = _cliente(tmp_path, ConfigServidor(producao=True))
    assert c.get("/api/docs").status_code == 404
    assert c.get("/api/openapi.json").status_code == 404
    assert c.get("/redoc").status_code == 404
    assert c.get("/api/saude").status_code == 200


def test_ambiente_sem_variaveis_deixa_tudo_desligado(monkeypatch):
    for nome in ("MEGASENA_PRODUCAO", "MEGASENA_PUBLICO", "MEGASENA_MAX_SIMULACAO",
                 "MEGASENA_PESADAS_SIMULTANEAS"):
        monkeypatch.delenv(nome, raising=False)
    import importlib

    from megasena import config

    importlib.reload(config)
    try:
        assert ConfigServidor.do_ambiente() == ConfigServidor()
    finally:
        importlib.reload(config)


def test_simulacao_sem_limite_no_app_local(tmp_path):
    r = _cliente(tmp_path).post("/api/simulate", json={"n": 2_000, "seed": 1})
    assert r.status_code == 200


def test_simulacao_acima_do_limite_do_servidor(tmp_path):
    c = _cliente(tmp_path, ConfigServidor(max_simulacao=1_000))
    r = c.post("/api/simulate", json={"n": 2_000, "seed": 1})
    assert r.status_code == 422
    assert "1.000" in r.json()["detail"]
    assert c.post("/api/simulate", json={"n": 1_000, "seed": 1}).status_code == 200


def test_rotas_pesadas_existem_na_api(tmp_path):
    app = criar_app(MegaSenaEngine(caminho_dados=tmp_path / "j.json", backend="python"),
                    frequencia_do_banco=False, servidor=ConfigServidor())
    caminhos = {getattr(r, "path", None) for r in app.routes}
    assert ROTAS_PESADAS <= caminhos


def test_fila_sem_vagas_nao_limita():
    async def rodar():
        fila = FilaPesada(0)
        async with fila.vaga():
            async with fila.vaga():
                return True

    assert asyncio.run(rodar())


def test_fila_cheia_devolve_ocupado():
    async def rodar():
        fila = FilaPesada(1, espera=0.05)
        async with fila.vaga():
            with pytest.raises(ServidorOcupado):
                async with fila.vaga():
                    pass
        # a vaga volta quando a primeira chamada termina
        async with fila.vaga():
            return True

    assert asyncio.run(rodar())


class _FilaSempreCheia(FilaPesada):
    @asynccontextmanager
    async def vaga(self):
        raise ServidorOcupado("ocupado")
        yield  # pragma: no cover


def test_rota_pesada_com_fila_cheia_responde_503(tmp_path):
    engine = MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")
    app = criar_app(engine, frequencia_do_banco=False, servidor=ConfigServidor())
    app.state.fila_pesada = _FilaSempreCheia(1)
    c = TestClient(app)

    r = c.post("/api/simulate", json={"n": 100, "seed": 1})
    assert r.status_code == 503
    assert r.headers["retry-after"] == "10"
    # rotas leves não passam pela fila
    assert c.get("/api/regras").status_code == 200
    assert c.post("/api/validate", json={"dezenas": [4, 15, 26, 33, 37, 54]}).status_code == 200


def test_fila_do_app_segue_a_configuracao(tmp_path):
    engine = MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")
    app = criar_app(engine, frequencia_do_banco=False,
                    servidor=ConfigServidor(pesadas_simultaneas=2))
    assert app.state.fila_pesada.vagas == 2


# ---------------------------------------------------------------------------
# Modo público: nada grava no servidor
# ---------------------------------------------------------------------------
JOGO = {"dezenas": [4, 15, 26, 33, 37, 54]}
CADERNO = {"ano": 2025, "mes": 3, "dezenas": [4, 15, 26, 33, 37, 54]}


@pytest.mark.parametrize("metodo, caminho, corpo", [
    ("GET", "/api/jogos", None),
    ("POST", "/api/jogos", {"jogos": [[4, 15, 26, 33, 37, 54]]}),
    ("DELETE", "/api/jogos/1", None),
    ("GET", "/api/caderno", None),
    ("POST", "/api/caderno", CADERNO),
    ("PUT", "/api/caderno/1", CADERNO),
    ("DELETE", "/api/caderno/1", None),
    ("GET", "/api/caderno/exportar.csv", None),
    ("POST", "/api/caderno/importar", {"csv": "ano;mes;dezenas"}),
    ("POST", "/api/importar", {}),
    ("POST", "/api/backend", {"nome": "python"}),
])
def test_publico_bloqueia_o_que_grava_no_servidor(tmp_path, metodo, caminho, corpo):
    c = _cliente(tmp_path, ConfigServidor(publico=True))
    r = c.request(metodo, caminho, json=corpo)
    assert r.status_code == 403
    assert not (tmp_path / "jogos.json").exists()


def test_publico_mantem_as_contas_e_a_analise(tmp_path):
    c = _cliente(tmp_path, ConfigServidor(publico=True))
    assert c.post("/api/validate", json=JOGO).status_code == 200
    assert c.get("/api/regras").status_code == 200
    assert c.get("/api/matriz").status_code == 200
    assert c.post("/api/simulate", json={"n": 500, "seed": 2}).status_code == 200
    assert c.get("/api/roleta").status_code == 200


def test_app_local_continua_gravando(tmp_path):
    c = _cliente(tmp_path)
    r = c.post("/api/jogos", json={"jogos": [[4, 15, 26, 33, 37, 54]]})
    assert r.status_code == 200
