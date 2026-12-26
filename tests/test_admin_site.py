"""Aba Administrador do site no PC: repassa o painel ao app publicado sem guardar nem afrouxar nada."""

from __future__ import annotations

import shutil
import subprocess

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from megasena import config
from megasena.web import admin_site
from megasena.web.api import criar_app
from test_nuvem import ARNES, WEB

PC = "http://127.0.0.1:8000"
SEGREDO = "segredo-do-dono-com-32-caracteres"

# O núcleo verdadeiro do app publicado, num servidor HTTP no lugar da Cloudflare.
SERVIDOR = ARNES + """
import http from 'node:http';
agora = Date.now();
await aparelho(1)('PUT', 'jogos', { dados: dados([jogo('a1', A), jogo('a2', B)], [anotado('a3', C)]) });
await aparelho(2, '2.2.2.2')('PUT', 'jogos', { dados: dados([jogo('b1', A)]) });
const servidor = http.createServer(async (req, res) => {
  const partes = [];
  for await (const p of req) partes.push(p);
  const base = `http://${req.headers.host}`;
  if (req.url.startsWith('/contas/admin/desvio')) { res.writeHead(307, { location: `${base}/contas/admin/abrir` }); res.end(); return; }
  if (req.url.startsWith('/contas/admin/pagina')) { res.writeHead(200, { 'content-type': 'text/html' }); res.end('<html>'); return; }
  if (req.url === '/codigo') { res.end(await cod()); return; }
  const r = await atender(new Request(base + req.url, { method: req.method, headers: req.headers,
    body: req.method === 'GET' ? undefined : Buffer.concat(partes) }));
  const h = Object.fromEntries(r.headers);
  res.writeHead(r.status, h);
  res.end(await r.text());
});
await abrirPainel(navegador());
sql('UPDATE dono SET passo = 0');
servidor.listen(Number(process.argv[2] || 0), '127.0.0.1', () => console.log(servidor.address().port));
"""


@pytest.fixture(scope="module")
def nuvem(tmp_path_factory):
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('node:sqlite')"], capture_output=True).returncode:
        pytest.skip("node com node:sqlite não instalado")
    pasta = tmp_path_factory.mktemp("nuvem-http")
    for sub in ("contas", "pwa"):
        (pasta / sub).mkdir()
        for arq in (WEB / sub).glob("*.js"):
            shutil.copy(arq, pasta / sub)
    (pasta / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (pasta / "s.mjs").write_text(SERVIDOR, encoding="utf-8")
    p = subprocess.Popen(["node", "--no-warnings", str(pasta / "s.mjs")], stdout=subprocess.PIPE, text=True)
    porta = p.stdout.readline().strip()
    assert porta
    yield f"http://127.0.0.1:{porta}"
    p.kill()
    p.wait()


@pytest.fixture
def site(nuvem, monkeypatch):
    monkeypatch.setattr(config, "APP_URL", nuvem)
    return TestClient(criar_app(), base_url=PC)


def _codigo(nuvem: str) -> str:
    return admin_site._abrir(f"{nuvem}/codigo").read().decode()


def test_abre_o_painel_aceita_o_aparelho_e_fecha(site, nuvem):
    pc = {"Origin": PC}
    assert site.get("/contas/admin/usuarios").status_code == 401
    r = site.post("/contas/admin/abrir", json={"codigo": "errado", "seis": "000000"}, headers=pc)
    assert r.status_code == 403 and "incorreto" in r.json()["erro"]

    r = site.post("/contas/admin/abrir", json={"codigo": SEGREDO, "seis": _codigo(nuvem)}, headers=pc)
    assert r.status_code == 200, r.text
    biscoito = r.headers["set-cookie"]
    assert all(x in biscoito for x in ("HttpOnly", "Secure", "SameSite=Strict", "Path=/contas"))
    pc["Cookie"] = "outro=segredo; " + biscoito.split(";")[0]

    usuarios = site.get("/contas/admin/usuarios", headers=pc)
    assert usuarios.headers["cache-control"] == "no-store"
    assert {u["estado"] for u in usuarios.json()["usuarios"]} == {"pendente"}
    assert site.post("/contas/admin/aceite", json={"numero": 1, "aceito": True}, headers=pc).status_code == 200
    assert site.get("/contas/admin/cruzado", headers=pc).json()["jogos"] == 3
    r = site.get("/contas/admin/competicao?concurso=2954&fonte=todos", headers=pc)   # a consulta também passa
    assert r.json()["concurso"] == 2954

    assert site.post("/contas/admin/fechar", json={}, headers=pc).status_code == 200
    assert site.get("/contas/admin/usuarios", headers=pc).status_code == 401


def test_outro_site_nao_age_pelo_painel(site):
    for origem in ("https://mal.example", "http://127.0.0.1:3000", "null", None):
        h = {"Origin": origem} if origem else {}
        assert site.post("/contas/admin/fechar", json={}, headers=h).status_code == 403
    csp = site.get("/administrador").headers["content-security-policy"]
    assert "frame-ancestors 'self'" in csp and "default-src 'self'" in csp


@pytest.mark.parametrize("cabecalhos", [
    {"Host": "192.168.0.10:8000"}, {"Host": "megasena.exemplo.com.br"}, {"Host": "127.0.0.1.mal.example"},
    {"X-Forwarded-For": "8.8.8.8"},
])
def test_so_abre_no_proprio_pc(site, cabecalhos):
    assert site.get("/administrador", headers=cabecalhos).status_code == 404
    r = site.post("/contas/admin/abrir", json={}, headers={"Origin": PC, **cabecalhos})
    assert r.status_code == 404


def test_abre_pelo_docker_do_pc(nuvem, monkeypatch):
    # A porta publicada pelo Docker chega com o IP da rede dele; quem diz que é o próprio PC é o endereço aberto.
    monkeypatch.setattr(config, "APP_URL", nuvem)
    docker = TestClient(criar_app(), base_url=PC, client=("172.18.0.1", 50000))
    assert docker.get("/administrador").status_code == 200
    assert docker.get("/contas/admin/usuarios").status_code == 401


def test_so_repassa_o_painel_e_nao_segue_desvio(site):
    for rota in ("/contas/jogos", "/contas/estado", "/contas/admin/..%2Fjogos"):
        assert site.get(rota).status_code == 404
    assert site.post("/contas/admin/desvio", json={"codigo": SEGREDO}, headers={"Origin": PC}).status_code == 502
    assert site.get("/contas/admin/pagina").status_code == 502
    assert site.post("/contas/admin/abrir", content=b"x" * 10_001, headers={"Origin": PC}).status_code == 413


def test_sem_internet_o_painel_explica(monkeypatch):
    monkeypatch.setattr(config, "APP_URL", "http://127.0.0.1:9")
    r = TestClient(criar_app(), base_url=PC).get("/contas/admin/usuarios")
    assert r.status_code == 502 and "Cloudflare" in r.json()["erro"]


def test_endereco_do_app_exige_https():
    assert admin_site.endereco_valido("https://app.example/x") == "https://app.example"
    for ruim in ("http://app.example", "app.example", "file:///etc/passwd"):
        with pytest.raises(ValueError):
            admin_site.endereco_valido(ruim)


def test_a_aba_usa_o_mesmo_painel_do_celular():
    tela = (WEB / "static/admin.js").read_text(encoding="utf-8")
    assert "from '/app/telas/admin.js'" in tela
    indice = (WEB / "static/index.html").read_text(encoding="utf-8")
    assert 'data-painel="p-admin"' in indice and 'src="/administrador"' in indice
