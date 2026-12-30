"""Resultados novos: Caixa, reserva, prêmio pendente e as rotas do servidor e do celular."""

from __future__ import annotations

import itertools
import json

import pytest

from megasena.db import BancoSorteios
from megasena.db.caderno import JogoFeito, conferir_jogos
from megasena.db.caixa import ErroCaixa, converter
from megasena.db.resultados import (
    AtualizadorResultados,
    a_confirmar,
    aplicar,
    buscar_novos,
    converter_reserva,
)


def caixa(n, dezenas=(1, 2, 3, 4, 5, 6), premios=(1e6, 5e4, 1e3)):
    return converter({
        "numero": n, "dataApuracao": "01/01/2027", "listaDezenas": [f"{d:02d}" for d in dezenas],
        "acumulado": False, "listaRateioPremio": [
            {"faixa": i + 1, "descricaoFaixa": "x", "numeroDeGanhadores": int(v > 0), "valorPremio": v}
            for i, v in enumerate(premios)]})


def reserva(n, dezenas=(1, 2, 3, 4, 5, 6), premios=(1e6, 5e4, 1e3)):
    return converter_reserva({
        "loteria": "megasena", "concurso": n, "data": "01/01/2027", "local": "SÃO PAULO, SP",
        "dezenas": [f"{d:02d}" for d in dezenas], "acumulou": False,
        "premiacoes": [{"faixa": i + 1, "descricao": "x", "ganhadores": int(v > 0), "valorPremio": v}
                       for i, v in enumerate(premios)]})


ZERO = (0, 0, 0)


class Fonte:
    def __init__(self, fazer, ultimo, fora=()):
        self.fazer, self.n, self.fora, self.pedidos = fazer, ultimo, set(fora), []

    def ultimo(self):
        if self.n is None:
            raise ErroCaixa("fora do ar")
        return self.fazer(self.n)

    def concurso(self, n):
        self.pedidos.append(n)
        if n in self.fora:
            raise ErroCaixa("fora do ar")
        return self.fazer(n)


@pytest.fixture
def db(tmp_path):
    caminho = tmp_path / "m.db"
    aplicar(caminho, [caixa(3098), caixa(3099)])
    return caminho


def _linha(db, n):
    with BancoSorteios(db) as b:
        fonte = b.con.execute("SELECT fonte FROM concurso WHERE numero = ?", (n,)).fetchone()[0]
        premios = [r[0] for r in b.con.execute(
            "SELECT valor_premio FROM rateio WHERE concurso = ? ORDER BY faixa", (n,))]
    return fonte, premios


def test_rateio_zerado_fica_pendente(db):
    aplicar(db, [caixa(3100, premios=ZERO)])
    assert _linha(db, 3100) == ("caixa-api", [])
    assert a_confirmar(db) == [3100]


def test_reserva_completa_o_rateio_e_a_caixa_confirma(db):
    aplicar(db, [caixa(3100, premios=ZERO)])
    assert aplicar(db, [reserva(3100, premios=(7, 5, 3))]).gravados == [3100]
    assert _linha(db, 3100) == ("guto-alves", [7, 5, 3])
    assert a_confirmar(db) == [3100]
    # a Caixa, ainda sem prêmio, não apaga o rateio que já chegou
    assert aplicar(db, [caixa(3100, premios=ZERO)]).gravados == []
    assert aplicar(db, [caixa(3100, premios=(8, 5, 3))]).gravados == [3100]
    assert _linha(db, 3100) == ("caixa-api", [8, 5, 3])
    assert a_confirmar(db) == []


def test_reserva_nunca_troca_o_que_veio_da_caixa(db):
    a = aplicar(db, [reserva(3099, dezenas=(10, 20, 30, 40, 50, 60))])
    assert (a.gravados, a.dispensados) == ([], [3099])
    aplicar(db, [caixa(3100, premios=ZERO)])
    aplicar(db, [reserva(3100, dezenas=(10, 20, 30, 40, 50, 60))])
    assert _linha(db, 3100) == ("caixa-api", [])


def test_busca_usa_a_reserva_quando_a_caixa_falha(db):
    registros, fonte = buscar_novos(db, Fonte(caixa, None), Fonte(reserva, 3101))
    assert fonte == "guto-alves"
    assert [r.numero for r in registros] == [3100, 3101]
    with pytest.raises(ErroCaixa):
        buscar_novos(db, Fonte(caixa, None), Fonte(reserva, None))


def test_busca_que_para_no_meio_entrega_o_que_ja_veio(db):
    registros, _ = buscar_novos(db, Fonte(caixa, 3103, fora=[3102]), Fonte(reserva, None))
    assert [r.numero for r in registros] == [3100, 3101]


def test_reserva_com_formato_estranho_vira_erro():
    for ruim in ({}, {"concurso": 1, "data": "01/01/2027", "dezenas": ["01"] * 6}):
        with pytest.raises(ErroCaixa):
            converter_reserva(ruim)


def test_atualizador_respeita_o_intervalo(db):
    relogio = itertools.count(step=10).__next__   # cada leitura avança 10 s
    vezes = []

    def buscar(caminho):
        vezes.append(1)
        return [caixa(3100)], "caixa-api"

    a = AtualizadorResultados(db, intervalo=180, intervalo_manual=30, buscar=buscar, relogio=relogio)
    assert a.atualizar()["gravados"] == [3100]
    assert a.atualizar()["consultou"] is False
    assert a.atualizar(manual=True)["consultou"] is False
    a.atualizar(manual=True)
    assert len(vezes) == 2


def test_atualizador_conta_o_erro_sem_quebrar(db):
    def buscar(caminho):
        raise ErroCaixa("403")

    r = AtualizadorResultados(db, buscar=buscar).atualizar()
    assert r["erro"] == "403" and r["gravados"] == []


def test_caderno_mostra_premio_pendente_e_depois_o_valor(db):
    jogo = JogoFeito(ano=2026, mes=12, concurso=3100, tipo="virada", dezenas=[1, 2, 3, 4, 50, 60],
                     valor_pago=6.0)
    aplicar(db, [caixa(3100, premios=ZERO)])
    r = conferir_jogos([jogo], db)
    assert r["jogos"][0]["premio_pendente"] is True
    assert r["total"]["premio_pendente"] == 1
    aplicar(db, [caixa(3100, premios=(9e8, 7e4, 1500))])
    r = conferir_jogos([jogo], db)
    assert r["jogos"][0]["premio_pendente"] is False
    assert r["jogos"][0]["premio_estimado"] == 1500
    assert r["total"]["premio_pendente"] == 0


# ---------------------------------------------------------------- rotas
fastapi = pytest.importorskip("fastapi", reason="fastapi não instalado")


def _cliente(tmp_path, monkeypatch, **cfg):
    from fastapi.testclient import TestClient

    from megasena import config
    from megasena.engine import MegaSenaEngine
    from megasena.web.api import criar_app
    from megasena.web.producao import ConfigServidor

    db = tmp_path / "m.db"
    aplicar(db, [caixa(3098), caixa(3099)])
    monkeypatch.setattr(config, "ARQUIVO_DB", db)
    monkeypatch.setattr(config, "ARQUIVO_HISTORICO", tmp_path / "h.json")
    engine = MegaSenaEngine(caminho_dados=tmp_path / "jogos.json", backend="python")
    return TestClient(criar_app(engine, frequencia_do_banco=False, servidor=ConfigServidor(**cfg)))


CORPO = {"resultados": [{
    "numero": 3100, "data": "2027-01-01", "dezenas": [7, 8, 9, 10, 11, 12], "fonte": "caixa-api",
    "acumulado": False, "arrecadado": 3e9, "rateio": [{"faixa": 1, "ganhadores": 2, "premio": 5e8}]}]}


def test_celular_grava_o_que_o_navegador_buscou(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, aparelho=True, publico=True)
    assert c.post("/api/resultados/aplicar", json=CORPO).json()["gravados"] == [3100]
    r = c.get("/api/resultado").json()
    assert (r["numero"], r["dezenas"], r["fonte"]) == (3100, [7, 8, 9, 10, 11, 12], "caixa-api")
    assert json.loads((tmp_path / "h.json").read_text(encoding="utf-8"))
    assert c.post("/api/resultados/aplicar", json=CORPO).json()["dispensados"] == [3100]


@pytest.mark.parametrize("troca", [
    {"dezenas": [1, 1, 2, 3, 4, 5]}, {"dezenas": [1, 2, 3, 4, 5, 61]}, {"fonte": "planilha"}, {"data": "x"}])
def test_celular_recusa_resultado_invalido(tmp_path, monkeypatch, troca):
    c = _cliente(tmp_path, monkeypatch, aparelho=True)
    assert c.post("/api/resultados/aplicar",
                  json={"resultados": [{**CORPO["resultados"][0], **troca}]}).status_code == 422
    assert c.get("/api/resultado").json()["numero"] == 3099


def test_servidor_nao_aceita_resultado_de_visitante(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, publico=True, producao=True, atualizar_sozinho=True)
    assert c.post("/api/resultados/aplicar", json=CORPO).status_code in (403, 404, 405)


def test_servidor_publico_busca_sozinho_so_se_ligado(tmp_path, monkeypatch):
    for ligado in (True, False):
        pasta = tmp_path / str(ligado)
        pasta.mkdir()
        c = _cliente(pasta, monkeypatch, publico=True, atualizar_sozinho=ligado)
        c.app.state.atualizador._buscar = lambda _: ([caixa(3100)], "caixa-api")
        assert c.post("/api/resultados/atualizar", json={}).json()["consultou"] is ligado
        assert c.get("/api/resultado").json()["numero"] == (3100 if ligado else 3099)
        assert c.post("/api/resultados/atualizar", json={"manual": True}).status_code == 200


def test_marca_mostra_o_que_outra_aba_ou_o_servidor_gravou(tmp_path, monkeypatch):
    """Só a aba que fez a busca recebe `gravados`; as outras percebem pela marca."""
    from megasena import config

    c = _cliente(tmp_path, monkeypatch, atualizar_sozinho=False)

    def pedir():
        return c.post("/api/resultados/atualizar", json={}).json()

    antes = pedir()
    assert antes["ultimo"] == 3099 and pedir()["marca"] == antes["marca"]
    aplicar(config.ARQUIVO_DB, [caixa(3100, premios=ZERO)])
    pendente = pedir()
    assert pendente["gravados"] == [] and pendente["ultimo"] == 3100
    aplicar(config.ARQUIVO_DB, [caixa(3100)])
    assert len({antes["marca"], pendente["marca"], pedir()["marca"]}) == 3


# ---------------------------------------------------------------- navegador
def test_csp_libera_so_as_duas_fontes():
    from megasena.pwa_construir import CABECALHOS

    bloco = CABECALHOS.split("/sw.js")[0]
    conexoes = bloco.split("connect-src ")[1].split(";")[0].split()
    assert conexoes == ["'self'", "https://servicebus2.caixa.gov.br", "https://loteriascaixa-api.herokuapp.com"]


def test_navegador_le_as_duas_fontes_igual_ao_python(tmp_path):
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    fonte = Path(__file__).parents[1] / "src/megasena/web/pwa/resultados.js"
    (tmp_path / "resultados.mjs").write_text(fonte.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "t.mjs").write_text("""
import { daCaixa, daReserva, acrescenta } from './resultados.mjs';
const d = ['07','15','22','33','41','58'];
const cx = (v, dez = d, data = '01/01/2027') => ({ numero: 3100, dataApuracao: data, listaDezenas: dez, acumulado: false,
  listaRateioPremio: [{ faixa: 1, numeroDeGanhadores: 0, valorPremio: 0 }, { faixa: 3, numeroDeGanhadores: 2, valorPremio: v }] });
const gt = { concurso: 3100, data: '01/01/2027', dezenas: d, premiacoes: [{ faixa: 3, ganhadores: 2, valorPremio: 9 }] };
const falha = (f) => { try { f(); return false; } catch { return true; } };
const cheio = daCaixa(cx(9)), vazio = daCaixa(cx(0)), res = daReserva(gt);
console.log(JSON.stringify([cheio.data, cheio.rateio.length, vazio.rateio.length, res.fonte,
  falha(() => daCaixa(cx(1, ['07','07','22','33','41','58']))), falha(() => daCaixa(cx(1, d, '31/02/2027'))), falha(() => daCaixa({})),
  acrescenta(res, vazio), acrescenta(vazio, res), acrescenta(cheio, res), acrescenta(res, cheio)]));
""", encoding="utf-8")
    saida = subprocess.run([node, str(tmp_path / "t.mjs")], capture_output=True, text=True, check=True).stdout
    assert json.loads(saida) == ["2027-01-01", 2, 0, "guto-alves", True, True, True, True, False, True, False]
