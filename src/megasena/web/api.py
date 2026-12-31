"""API HTTP local — expõe o `MegaSenaEngine` para o front-end.

Serviço de máquina local: sem autenticação, ligado em 127.0.0.1 por padrão.
Cada rota é uma função síncrona (`def`), então o FastAPI a executa em pool de
threads — as buscas longas não bloqueiam o event loop.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from pydantic import AliasChoices, BaseModel, Field, field_validator

from .. import config
from ..analysis import MegaSenaAnalyzer, probabilidade_com_jogos, tabela_probabilidades
from ..backends import BackendIndisponivel, listar_status, nomes_disponiveis
from ..core.constants import N_MAX, N_MIN, PRIMOS, UNIVERSO
from ..core.geometry import COORD, QUADRANTE, QUADRANTE_12, QUADRANTES_12, REGIAO
from ..core.historical import SET_MAIS12, SET_MENOS12
from ..core.importers import (
    carregar_historico_datado,
    filtrar_por_periodo,
    historico_disponivel,
    importar_planilha,
    listar_planilhas,
)
from ..core.models import ResultadoBusca
from ..core.perfil_comum import avaliar as avaliar_perfil, chance_do_perfil
from ..core.rules import REGRAS_OPCIONAIS, REGRAS_PETREAS
from ..core.sugestao import DEZENAS_DO_QUADRANTE, MAX_QUADRANTES, MIN_QUADRANTES
from ..desdobramento import MAX_DEZENAS, MIN_DEZENAS, desdobrar, preco_atual
from ..engine import MegaSenaEngine
from .. import roleta
from .producao import (
    ROTAS_PESADAS,
    ConfigServidor,
    FilaPesada,
    ServidorOcupado,
    bloqueada_no_publico,
)

ESTATICOS = Path(__file__).resolve().parent / "static"
# App no celular (PWA): versão separada, em /app. O site em / não muda.
PWA = Path(__file__).resolve().parent / "pwa"

# ---------------------------------------------------------------------------
# Cache do front-end
#
# O index.html aponta para /static/app.css?v=<hash> e /static/app.js?v=<hash>,
# onde o hash vem do conteúdo de cada arquivo. Quando o código muda, a URL
# muda junto e o navegador baixa a versão nova sem precisar de Ctrl+F5.
#   - index.html: "no-cache" (sempre revalida; é ele que carrega os hashes);
#   - asset com ?v= igual ao hash atual: guardado por 1 ano, "immutable";
#   - asset sem ?v= (ou com hash velho): "no-cache", revalida por ETag.
# ---------------------------------------------------------------------------
CACHE_SEMPRE_REVALIDAR = "no-cache"
CACHE_IMUTAVEL = "public, max-age=31536000, immutable"

_REF_ESTATICO = re.compile(r'(?P<attr>href|src)="/static/(?P<nome>[\w./-]+?)"')
_versoes: dict[Path, tuple[tuple[int, int], str]] = {}


def versao_estatico(arquivo: Path) -> str | None:
    """Hash curto do conteúdo de `arquivo` (recalculado só se ele mudar)."""
    try:
        st = arquivo.stat()
    except OSError:
        return None
    chave = (st.st_mtime_ns, st.st_size)
    guardado = _versoes.get(arquivo)
    if guardado is None or guardado[0] != chave:
        digest = hashlib.sha256(arquivo.read_bytes()).hexdigest()[:12]
        guardado = (chave, digest)
        _versoes[arquivo] = guardado
    return guardado[1]


def html_versionado(html: str, raiz: Path = ESTATICOS) -> str:
    """Acrescenta ?v=<hash> a cada href/src que aponta para /static/."""

    def trocar(m: re.Match[str]) -> str:
        nome = m.group("nome")
        alvo = (raiz / nome).resolve()
        if raiz.resolve() not in alvo.parents:
            return m.group(0)
        versao = versao_estatico(alvo)
        if versao is None:
            return m.group(0)
        return f'{m.group("attr")}="/static/{nome}?v={versao}"'

    return _REF_ESTATICO.sub(trocar, html)


class EstaticosVersionados(StaticFiles):
    """`StaticFiles` com Cache-Control conforme a versão pedida na URL."""

    def file_response(self, full_path, stat_result, scope, status_code=200) -> Response:
        resposta = super().file_response(full_path, stat_result, scope, status_code)
        consulta = parse_qs(scope.get("query_string", b"").decode("latin-1"))
        pedida = consulta.get("v", [None])[-1]
        atual = versao_estatico(Path(full_path))
        if pedida and pedida == atual:
            resposta.headers["Cache-Control"] = CACHE_IMUTAVEL
        else:
            resposta.headers["Cache-Control"] = CACHE_SEMPRE_REVALIDAR
        return resposta


class EstaticosPWA(StaticFiles):
    """Arquivos do PWA. Quem guarda o app no aparelho é o service worker, então
    o navegador sempre revalida (ETag) e o `sw.js` nunca fica velho."""

    def file_response(self, full_path, stat_result, scope, status_code=200) -> Response:
        resposta = super().file_response(full_path, stat_result, scope, status_code)
        resposta.headers["Cache-Control"] = CACHE_SEMPRE_REVALIDAR
        if str(full_path).endswith(".webmanifest"):
            resposta.headers["Content-Type"] = "application/manifest+json"
        return resposta


# Uma única regra opcional por vez; None = só as pétreas.
RegraOpcional = Literal["virada", "12m", "freq", "colunas", "impares", "score"]


# ---------------------------------------------------------------------------
# Modelos de entrada
# ---------------------------------------------------------------------------
class Dezenas(BaseModel):
    dezenas: list[int] = Field(min_length=6, max_length=6)
    regra_opcional: RegraOpcional | None = None
    impares: int | None = Field(
        default=None, ge=0, le=3, validation_alias=AliasChoices("impares", "impares_puros")
    )
    primos: int | None = Field(default=None, ge=0, le=3)
    regra_bonus: bool = False

    @field_validator("dezenas")
    @classmethod
    def _no_intervalo(cls, v: list[int]) -> list[int]:
        if len(set(v)) != len(v):
            raise ValueError("dezenas repetidas")
        if any(n < N_MIN or n > N_MAX for n in v):
            raise ValueError(f"dezenas fora de {N_MIN}..{N_MAX}")
        return sorted(v)


class PedidoPerfil(BaseModel):
    jogos: list[Dezenas] = Field(min_length=1, max_length=100)


class PedidoDesdobrar(BaseModel):
    dezenas: list[int] = Field(min_length=MIN_DEZENAS, max_length=MAX_DEZENAS)
    inicio: int = Field(default=0, ge=0)
    quantos: int = Field(default=50, ge=1, le=100)


class PedidoGerar(BaseModel):
    regra_opcional: RegraOpcional | None = None
    impares: int | None = Field(default=None, ge=0, le=3)
    primos: int | None = Field(default=None, ge=0, le=3)
    regra_bonus: bool = False
    excluir: list[int] = Field(default_factory=list, max_length=54)   # dezenas que o jogo não pode ter

    @field_validator("excluir")
    @classmethod
    def _excluir_no_intervalo(cls, v: list[int]) -> list[int]:
        if len(set(v)) != len(v) or any(n < N_MIN or n > N_MAX for n in v):
            raise ValueError(f"dezenas excluídas repetidas ou fora de {N_MIN}..{N_MAX}")
        return sorted(v)


class PedidoQuadrantes(PedidoGerar):
    """Dezenas já marcadas (até 6) e as regras ligadas na tela."""

    dezenas: list[int] = Field(default_factory=list, max_length=6)

    @field_validator("dezenas")
    @classmethod
    def _no_intervalo(cls, v: list[int]) -> list[int]:
        if len(set(v)) != len(v) or any(n < N_MIN or n > N_MAX for n in v):
            raise ValueError(f"dezenas repetidas ou fora de {N_MIN}..{N_MAX}")
        return sorted(v)

    def regras(self) -> dict[str, Any]:
        return self.model_dump(include=set(PedidoGerar.model_fields))


class PedidoSugerirQuadrantes(PedidoQuadrantes):
    quantos: int = Field(ge=MIN_QUADRANTES, le=MAX_QUADRANTES)


class PedidoCompletarQuadrantes(PedidoQuadrantes):
    quadrantes: list[Literal[QUADRANTES_12]] = Field(min_length=MIN_QUADRANTES, max_length=MAX_QUADRANTES)

    @field_validator("quadrantes")
    @classmethod
    def _sem_repetir(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("quadrantes repetidos")
        return v


class PedidoPool(BaseModel):
    pool: list[int] = Field(min_length=6, max_length=20)
    top_k: int = Field(default=15, ge=1, le=100)
    impares: int | None = Field(
        default=None, ge=0, le=3, validation_alias=AliasChoices("impares", "impares_puros")
    )
    primos: int | None = Field(default=None, ge=0, le=3)
    excluir_salvos: bool = True
    regra_opcional: RegraOpcional | None = None
    # exatamente 1 dezena que nunca saiu na Mega da Virada; soma-se à opcional
    regra_bonus: bool = False
    perfil_comum: bool = False   # só jogos do perfil comum (core/perfil_comum.py)

    @field_validator("pool")
    @classmethod
    def _validar(cls, v: list[int]) -> list[int]:
        limpo = sorted({n for n in v if N_MIN <= n <= N_MAX})
        if len(limpo) < 6:
            raise ValueError("pool precisa de ao menos 6 dezenas distintas em 1..60")
        return limpo


class PedidoSimulacao(BaseModel):
    n: int = Field(default=100_000, ge=1, le=50_000_000)
    top_k: int = Field(default=10, ge=1, le=100)
    seed: int | None = None
    regra_opcional: RegraOpcional | None = None
    impares: int | None = Field(
        default=None, ge=0, le=3, validation_alias=AliasChoices("impares", "impares_puros")
    )
    primos: int | None = Field(default=None, ge=0, le=3)
    # Monte Carlo por ano: sorteia com o peso das frequências daquele ano
    ano: int | None = Field(default=None, ge=1996, le=2100)
    regra_bonus: bool = False
    perfil_comum: bool = False   # só jogos do perfil comum (core/perfil_comum.py)


class PedidoBackend(BaseModel):
    nome: str


class PedidoSalvar(BaseModel):
    jogos: list[list[int]]
    origem: str = "web"


class PedidoExcluir(BaseModel):
    ids: list[int] = Field(min_length=1)


class PedidoJaSorteado(BaseModel):
    dezenas: list[int] = Field(max_length=60)

    @field_validator("dezenas")
    @classmethod
    def _validar(cls, v: list[int]) -> list[int]:
        if any(n < N_MIN or n > N_MAX for n in v):
            raise ValueError(f"dezenas fora de {N_MIN}..{N_MAX}")
        return sorted(set(v))


class PedidoJogoFeito(BaseModel):
    """Um jogo do caderno: o que você apostou e pagou num concurso."""

    ano: int = Field(ge=1996, le=2100)
    mes: int = Field(ge=1, le=12)
    tipo: Literal["comum", "virada"] = "comum"
    concurso: int | None = Field(default=None, gt=0)
    dezenas: list[int] = Field(min_length=6, max_length=20)
    valor_pago: float | None = Field(default=None, ge=0)
    premio: float | None = Field(default=None, ge=0)
    observacao: str | None = Field(default=None, max_length=500)
    cota: str | None = Field(default=None, max_length=9)   # '3/20' = 3 de 20 cotas de um bolão

    @field_validator("dezenas")
    @classmethod
    def _validar(cls, v: list[int]) -> list[int]:
        if len(set(v)) != len(v):
            raise ValueError("dezenas repetidas")
        if any(n < N_MIN or n > N_MAX for n in v):
            raise ValueError(f"dezenas fora de {N_MIN}..{N_MAX}")
        return sorted(v)


class PedidoConferir(BaseModel):
    """Jogos do Caderno guardado no aparelho, enviados só para conferir."""

    jogos: list[PedidoJogoFeito] = Field(max_length=2000)


class PremioDoApp(BaseModel):
    faixa: int = Field(ge=1, le=3)
    ganhadores: int = Field(ge=0)
    premio: float = Field(ge=0)


class ResultadoDoApp(BaseModel):
    """Um resultado que o navegador do celular buscou na Caixa ou na reserva."""

    numero: int = Field(gt=0)
    data: date
    dezenas: list[int] = Field(min_length=6, max_length=6)
    fonte: Literal["caixa-api", "guto-alves"]
    ordem: list[int] | None = Field(default=None, max_length=6)
    acumulado: bool | None = None
    arrecadado: float | None = Field(default=None, ge=0)
    acumulado_proximo: float | None = Field(default=None, ge=0)
    estimativa_proximo: float | None = Field(default=None, ge=0)
    local: str | None = Field(default=None, max_length=200)
    rateio: list[PremioDoApp] = Field(default_factory=list, max_length=3)


class PedidoResultados(BaseModel):
    resultados: list[ResultadoDoApp] = Field(max_length=200)


class PedidoAtualizar(BaseModel):
    manual: bool = False


class PedidoImportarCaderno(BaseModel):
    csv: str = Field(min_length=1, max_length=2_000_000)


class PedidoImportacao(BaseModel):
    arquivo: str | None = None


# ---------------------------------------------------------------------------
# Serialização
# ---------------------------------------------------------------------------
def _serializar_busca(
    r: ResultadoBusca, engine: MegaSenaEngine, amostral: bool = False
) -> dict[str, Any]:
    """`amostral=True` só para a simulação: a enumeração conta TODAS as combinações
    do pool, então a taxa dela é exata e um intervalo de confiança não faz sentido."""
    dados: dict[str, Any] = {
        "backend": r.backend,
        "avaliados": r.avaliados,
        "aprovados": r.aprovados,
        "taxa_aprovacao": r.taxa_aprovacao,
        "segundos": r.segundos,
        "numeros_vistos": sorted(r.numeros_vistos),
        "motivos": [
            {"motivo": m, "quantidade": q}
            for m, q in sorted(r.motivos_reprovacao.items(), key=lambda kv: -kv[1])
        ],
        "top": [
            {
                **j.as_dict(),
                "perfil": engine.perfil(j.numeros),
                "salvo": engine.repo.contem(j.numeros),
                "ineditas_virada": [n for n in j.numeros if n in engine.ruleset.virada],
            }
            for j in r.top
        ],
    }
    # IC da taxa de aprovação para qualquer motor: Wilson (sempre) e
    # Clopper-Pearson (exato, precisa do SciPy). `ic95_inferior/superior`
    # seguem existindo por compatibilidade e agora são o de Wilson.
    if amostral and r.avaliados:
        dados["ic95_inferior"], dados["ic95_superior"] = r.ic95_wilson
        dados["ic95_metodo"] = "Wilson"
        try:
            from ..inferencia.montecarlo import intervalo_clopper_pearson

            dados["ic95_clopper_pearson"] = list(intervalo_clopper_pearson(r.aprovados, r.avaliados))
        except ImportError:  # SciPy ausente: fica só o Wilson
            pass
    return dados


def criar_app(
    engine: MegaSenaEngine | None = None,
    frequencia_do_banco: bool = True,
    servidor: ConfigServidor | None = None,
) -> FastAPI:
    """`frequencia_do_banco=False` mantém a tabela fixa de 2025 (testes).

    `servidor` liga os ajustes do modo servidor (`web/producao.py`); sem ele,
    valem as variáveis de ambiente, que por padrão deixam tudo desligado.
    """
    motor = engine or MegaSenaEngine()
    if frequencia_do_banco:
        motor.sincronizar_frequencia(config.ARQUIVO_DB)
        motor.sincronizar_virada(config.ARQUIVO_DB)
    cfg = servidor or ConfigServidor.do_ambiente()

    app = FastAPI(
        title="Mega-Sena",
        description="Análise combinatória e estatística — API local",
        version="2.1.0",
        docs_url=None if cfg.producao else "/api/docs",
        redoc_url=None if cfg.producao else "/redoc",
        openapi_url=None if cfg.producao else "/api/openapi.json",
    )
    app.state.fila_pesada = FilaPesada(cfg.pesadas_simultaneas, cfg.espera_fila)

    @app.middleware("http")
    async def _modo_publico(request, call_next):
        if cfg.publico and bloqueada_no_publico(request.method, request.url.path):
            return JSONResponse(
                {"detail": "no app público esta função fica no seu aparelho, não no servidor"},
                status_code=403,
            )
        return await call_next(request)

    @app.middleware("http")
    async def _fila_pesada(request, call_next):
        if request.url.path not in ROTAS_PESADAS:
            return await call_next(request)
        try:
            async with request.app.state.fila_pesada.vaga():
                return await call_next(request)
        except ServidorOcupado as exc:
            return JSONResponse({"detail": str(exc)}, status_code=503,
                                headers={"Retry-After": "10"})

    @app.get("/api/saude")
    def saude() -> dict[str, Any]:
        """Health check do servidor: responde rápido e não grava nada."""
        return {"ok": True, "versao": app.version, "banco": config.ARQUIVO_DB.exists()}

    @app.middleware("http")
    async def _frequencia_do_ano(request, call_next):
        # top/bottom 10 seguem o ano corrente do banco: relê só se o arquivo
        # mudou (ex.: `db atualizar`) ou o ano virou, sem reiniciar o servidor.
        if frequencia_do_banco and request.url.path.startswith("/api/"):
            motor.sincronizar_frequencia(config.ARQUIVO_DB)
            motor.sincronizar_virada(config.ARQUIVO_DB)
        return await call_next(request)

    # -- metadados -------------------------------------------------------
    @app.get("/api/status")
    def status() -> dict[str, Any]:
        return {
            "backend_atual": motor.backend.nome,
            "backends": listar_status(),
            "disponiveis": nomes_disponiveis(),
            "jogos_salvos": len(motor.repo),
            "arquivo_jogos": str(motor.repo.caminho),
            "historico": historico_disponivel(config.ARQUIVO_HISTORICO),
            "planilhas": [p.name for p in listar_planilhas(config.PLANILHAS_DIR)]
            if config.PLANILHAS_DIR.exists() else []
            if config.PLANILHAS_DIR.exists()
            else [],
        }

    @app.get("/api/regras")
    def regras() -> dict[str, Any]:
        """Regras pétreas (sempre ativas) e opcionais (no máximo uma)."""
        return {
            "petreas": [{"numero": n, "nome": t} for n, t in REGRAS_PETREAS.items()],
            "opcionais": [{"id": k, "nome": t} for k, t in REGRAS_OPCIONAIS.items()],
            "padrao": motor.regra_opcional,
        }

    def _regras_ou_422(funcao, *args, **kwargs):
        try:
            return funcao(*args, **kwargs)
        except ValueError as exc:   # duas opcionais pedidas ao mesmo tempo, etc.
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/matriz")
    def matriz() -> dict[str, Any]:
        """Geometria da matriz 6x10 — o front desenha a partir daqui."""
        return {
            "dezenas": [
                {
                    "n": n,
                    "x": COORD[n][0],
                    "y": COORD[n][1],
                    "regiao": REGIAO[n],
                    "quadrante": QUADRANTE[n],
                    "quadrante12": QUADRANTE_12[n],
                    "primo": n in PRIMOS,
                    "par": n % 2 == 0,
                    "virada": n in motor.ruleset.virada,
                    "top10": n in motor.ruleset.top10,
                    "bot10": n in motor.ruleset.bot10,
                    "mais12": n in SET_MAIS12,
                    "menos12": n in SET_MENOS12,
                }
                for n in UNIVERSO
            ],
            "frequencia": {
                "ano": motor.ano_frequencia,
                **({k: v for k, v in motor.frequencia.items() if k != "ano"}
                   if motor.frequencia else {"sorteios": None}),
            },
        }

    @app.post("/api/backend")
    def trocar_backend(pedido: PedidoBackend) -> dict[str, Any]:
        try:
            backend = motor.usar_backend(pedido.nome)
        except BackendIndisponivel as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"backend": backend.nome, "linguagem": backend.linguagem}

    # -- operações -------------------------------------------------------
    @app.post("/api/validate")
    def validar(pedido: Dezenas) -> dict[str, Any]:
        v = _regras_ou_422(
            motor.validar, pedido.dezenas, pedido.impares, pedido.regra_opcional,
            pedido.primos, pedido.regra_bonus
        )
        saida: dict[str, Any] = {
            "ok": v.ok,
            "motivo": v.motivo,
            "codigo": int(v.codigo),
            "padrao": list(v.padrao) if v.padrao else None,
            "score_regional": v.score_regional,
            "dezenas": pedido.dezenas,
        }
        if v.ok:
            saida["score_analise"] = motor.pontuar(pedido.dezenas, v.score_regional)
            saida["perfil"] = motor.perfil(pedido.dezenas)
            if not cfg.publico:   # no app público os Salvos ficam no aparelho
                saida["salvo"] = motor.repo.contem(pedido.dezenas)
        return saida

    @app.post("/api/perfil")
    def perfil_do_jogo(pedido: PedidoPerfil) -> dict[str, Any]:
        """Quanto cada jogo se parece com um sorteio qualquer. Só informa: não reprova."""
        virada = motor.ruleset.virada
        return {
            "chance": chance_do_perfil(virada),
            "jogos": [avaliar_perfil(j.dezenas, virada) for j in pedido.jogos],
        }

    @app.post("/api/gerar")
    def gerar(pedido: PedidoGerar) -> dict[str, Any]:
        """Seis dezenas ao acaso que passam nas regras e no perfil comum."""
        return {"dezenas": _regras_ou_422(
            motor.gerar, pedido.impares, pedido.regra_opcional, pedido.primos, pedido.regra_bonus,
            excluir=pedido.excluir,
        )}

    @app.post("/api/quadrantes/sugerir")
    def sugerir_quadrantes(pedido: PedidoSugerirQuadrantes) -> dict[str, Any]:
        """Quais dos 12 quadrantes acender na cartela, contando as dezenas já marcadas."""
        ids = _regras_ou_422(motor.sugerir_quadrantes, pedido.quantos, pedido.dezenas, **pedido.regras())
        return {"quadrantes": [{"id": q, "dezenas": list(DEZENAS_DO_QUADRANTE[q])} for q in ids]}

    @app.post("/api/quadrantes/completar")
    def completar_quadrantes(pedido: PedidoCompletarQuadrantes) -> dict[str, Any]:
        """Completa o jogo ao acaso dentro dos quadrantes acesos, respeitando as regras."""
        return {"dezenas": _regras_ou_422(
            motor.completar_quadrantes, pedido.quadrantes, pedido.dezenas, **pedido.regras()
        )}

    @app.post("/api/desdobrar")
    def desdobramento(pedido: PedidoDesdobrar) -> dict[str, Any]:
        """Todas as apostas de 6 que as dezenas formam, com o custo e a chance. Não aplica regras."""
        return _regras_ou_422(desdobrar, pedido.dezenas, preco_atual(config.ARQUIVO_DB),
                              pedido.inicio, pedido.quantos)

    @app.post("/api/combine")
    def combinar(pedido: PedidoPool) -> dict[str, Any]:
        r = _regras_ou_422(
            motor.combinacoes,
            pedido.pool,
            top_k=pedido.top_k,
            impares=pedido.impares,
            primos=pedido.primos,
            excluir_salvos=pedido.excluir_salvos,
            regra_opcional=pedido.regra_opcional,
            regra_bonus=pedido.regra_bonus,
            perfil_comum=pedido.perfil_comum,
        )
        return _serializar_busca(r, motor)

    @app.post("/api/simulate")
    def simular(pedido: PedidoSimulacao) -> dict[str, Any]:
        if cfg.max_simulacao and pedido.n > cfg.max_simulacao:
            raise HTTPException(
                status_code=422,
                detail=f"no servidor a simulação vai até {cfg.max_simulacao:,} jogos".replace(",", "."),
            )
        pesos = None
        if pedido.ano is not None:
            from ..inferencia.por_ano import anos_disponiveis, pesos_do_ano

            amostra = _amostra_ou_404()
            if pedido.ano not in anos_disponiveis(amostra):
                raise HTTPException(422, f"sem sorteios de {pedido.ano} no banco")
            pesos = pesos_do_ano(amostra, pedido.ano)
        r = _regras_ou_422(
            motor.simular,
            pedido.n,
            top_k=pedido.top_k,
            seed=pedido.seed,
            regra_opcional=pedido.regra_opcional,
            impares=pedido.impares,
            primos=pedido.primos,
            pesos=pesos,
            regra_bonus=pedido.regra_bonus,
            perfil_comum=pedido.perfil_comum,
        )
        return {**_serializar_busca(r, motor, amostral=True), "ano": pedido.ano}

    @app.post("/api/diagnose")
    def diagnosticar(pedido: PedidoPool) -> dict[str, Any]:
        d = _regras_ou_422(
            motor.auxiliar,
            pedido.pool,
            top_k=pedido.top_k,
            impares=pedido.impares,
            primos=pedido.primos,
            regra_opcional=pedido.regra_opcional,
            regra_bonus=pedido.regra_bonus,
            perfil_comum=pedido.perfil_comum,
        )
        return {
            **_serializar_busca(d.resultado, motor),
            "pool": d.pool,
            "numeros_inuteis": d.numeros_inuteis,
            "sugestoes": d.sugestoes,
        }

    # -- jogos salvos ----------------------------------------------------
    @app.get("/api/jogos")
    def listar_jogos() -> dict[str, Any]:
        return {
            "total": len(motor.repo),
            "jogos": [
                {**j.as_dict(), "perfil": motor.perfil(j.numeros)}
                for j in reversed(motor.repo.jogos)
            ],
        }

    @app.post("/api/jogos")
    def salvar_jogos(pedido: PedidoSalvar) -> dict[str, Any]:
        salvos, recusados = 0, []
        for nums in pedido.jogos:
            ok, msg = motor.salvar(nums, origem=pedido.origem)
            if ok:
                salvos += 1
            else:
                recusados.append({"dezenas": sorted(nums), "motivo": msg})
        return {"salvos": salvos, "recusados": recusados, "total": len(motor.repo)}

    @app.post("/api/jogos/excluir")
    def remover_varios_jogos(pedido: PedidoExcluir) -> dict[str, Any]:
        removidos = motor.repo.remover_varios(pedido.ids)
        return {
            "removidos": sorted(removidos),
            "nao_encontrados": sorted(set(pedido.ids) - removidos),
            "total": len(motor.repo),
        }

    @app.delete("/api/jogos/{jogo_id}")
    def remover_jogo(jogo_id: int) -> dict[str, Any]:
        if not motor.repo.remover(jogo_id):
            raise HTTPException(status_code=404, detail=f"Jogo #{jogo_id} não encontrado.")
        return {"removido": jogo_id, "total": len(motor.repo)}

    # -- análise ---------------------------------------------------------
    @app.get("/api/analyze")
    def analisar(
        fonte: Literal["historico", "salvos", "simulado"] = "historico",
        n_simulado: int = 2000,
        usar_r: bool = True,
        ano: int | None = None,
        data_inicial: date | None = None,
        data_final: date | None = None,
    ) -> dict[str, Any]:
        periodo: dict[str, Any] | None = None
        if fonte == "historico":
            datados = carregar_historico_datado(config.ARQUIVO_HISTORICO)
            if not datados:
                raise HTTPException(
                    status_code=404,
                    detail="Histórico não importado. Use 'Importar planilha' primeiro.",
                )
            # Condição de contorno: um ano civil (1º/jan a 31/dez) ou um
            # intervalo de datas. O ano tem prioridade sobre as datas soltas.
            inicio, fim = data_inicial, data_final
            if ano is not None:
                if not 1996 <= ano <= 2100:
                    raise HTTPException(status_code=400, detail=f"Ano inválido: {ano}.")
                inicio, fim = date(ano, 1, 1), date(ano, 12, 31)
            if inicio and fim and inicio > fim:
                raise HTTPException(
                    status_code=400,
                    detail="A data inicial é posterior à data final.",
                )
            filtrados = filtrar_por_periodo(datados, inicio, fim)
            rotulo = "histórico oficial"
            if inicio or fim:
                if len(filtrados) < 5:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Apenas {len(filtrados)} sorteio(s) no período escolhido "
                        "— insuficiente para análise.",
                    )
                concursos = [s["concurso"] for s in filtrados if s.get("concurso")]
                periodo = {
                    "ano": ano,
                    "data_inicial": inicio.isoformat() if inicio else None,
                    "data_final": fim.isoformat() if fim else None,
                    "concurso_inicial": min(concursos) if concursos else None,
                    "concurso_final": max(concursos) if concursos else None,
                    "primeiro_sorteio": filtrados[0].get("data"),
                    "ultimo_sorteio": filtrados[-1].get("data"),
                }
                if ano is not None:
                    rotulo = f"histórico oficial de {ano}"
                else:
                    de = inicio.strftime("%d/%m/%Y") if inicio else "o início"
                    ate = fim.strftime("%d/%m/%Y") if fim else "hoje"
                    rotulo = f"histórico oficial de {de} a {ate}"
            sorteios = [s["dezenas"] for s in filtrados]
        elif fonte == "salvos":
            sorteios = motor.repo.sorteios()
            if len(sorteios) < 5:
                raise HTTPException(
                    status_code=400,
                    detail=f"Apenas {len(sorteios)} jogo(s) salvo(s) — insuficiente para análise.",
                )
            rotulo = "jogos salvos"
        else:
            analisador = MegaSenaAnalyzer.simulado(n_simulado, preferir_r=usar_r)
            sorteios, rotulo = analisador.sorteios, f"{n_simulado} sorteios simulados"

        # `inferencia` puxa o SciPy, que no celular só chega depois de o motor abrir:
        # importar no topo deste arquivo derruba o app inteiro.
        from ..inferencia.molduras import resumo_molduras

        r = MegaSenaAnalyzer(sorteios, preferir_r=usar_r).executar()
        return {
            "fonte": rotulo,
            "periodo": periodo,
            "total_sorteios": r.total_sorteios,
            "fonte_testes": r.fonte_testes,
            "estatisticas": r.estatisticas,
            "frequencias": [{"n": n, "qtd": r.frequencias[n]} for n in UNIVERSO],
            "atrasos": [{"n": n, "qtd": r.atrasos[n]} for n in UNIVERSO],
            "limite_quente": r.limite_quente,
            "limite_frio": r.limite_frio,
            "quentes": [{"n": n, "qtd": q} for n, q in r.quentes],
            "frios": [{"n": n, "qtd": q} for n, q in r.frios],
            "atrasados": r.atrasados,
            "padroes": r.padroes,
            "padroes_grupos": r.padroes_grupos,
            "molduras": resumo_molduras(sorteios),
            "top_pares": [
                {"a": p[0], "b": p[1], "qtd": q} for p, q in r.top_pares
            ],
            "matriz_pares": r.matriz_pares.tolist(),
            "avisos": r.avisos,
        }

    @app.get("/api/virada")
    def virada() -> dict[str, Any]:
        """Dezenas que nunca saíram na Mega da Virada, ao lado do que o acaso prevê."""
        from math import comb

        from ..db import ler_viradas

        edicoes = ler_viradas(config.ARQUIVO_DB)
        if not edicoes:
            raise HTTPException(404, "o banco não tem todas as edições da Mega da Virada")
        vezes = {n: 0 for n in UNIVERSO}
        for ed in edicoes:
            for n in ed["dezenas"]:
                vezes[n] += 1
        ineditas = [n for n in UNIVERSO if not vezes[n]]
        return {
            "edicoes": edicoes,
            "ineditas": ineditas,
            "vezes": [{"n": n, "qtd": q} for n, q in vezes.items()],
            # cada dezena fica fora de um sorteio com probabilidade 54/60
            "ineditas_esperadas": 60 * 0.9 ** len(edicoes),
            # sair ao menos uma das inéditas na próxima: igual para qualquer grupo desse tamanho
            "chance_sair_alguma": 1 - comb(60 - len(ineditas), 6) / comb(60, 6),
        }

    # -- inferência estatística (roadmap: docs/ROADMAP-INFERENCIA.md) -------
    cache_inferencia: dict[tuple, dict[str, Any]] = {}

    @app.get("/api/inferencia")
    def inferencia(
        simulacoes: int = 500, seed: int = 42, de: int | None = None, ate: int | None = None,
    ) -> dict[str, Any]:
        """Etapas 1 a 5 contra o acaso: dados, testes com p de Monte Carlo, IC por
        dezena, bootstrap, estratégias e Qmaternion. Resultado em cache até o banco mudar."""
        from ..inferencia import carregar_amostra
        from ..inferencia.relatorio import resumo_inferencia

        if not 50 <= simulacoes <= 20_000:
            raise HTTPException(422, "simulacoes deve estar entre 50 e 20.000")
        try:
            mtime = config.ARQUIVO_DB.stat().st_mtime
            chave = (str(config.ARQUIVO_DB), mtime, simulacoes, seed, de, ate)
            if chave not in cache_inferencia:
                amostra = carregar_amostra(config.ARQUIVO_DB, de=de, ate=ate)
                cache_inferencia.clear()
                cache_inferencia[chave] = resumo_inferencia(amostra, b=simulacoes, seed=seed)
        except FileNotFoundError as exc:
            raise HTTPException(404, str(exc)) from exc
        return cache_inferencia[chave]

    # -- inferência bayesiana com MCMC (etapa 7) ---------------------------
    cache_bayes: dict[tuple, dict[str, Any]] = {}

    @app.get("/api/bayes")
    def bayes(
        seed: int = 42, impares: int | None = None, primos: int | None = None,
        preditiva: int = 500,
    ) -> dict[str, Any]:
        """Posteriori Dirichlet de cada dezena (MCMC), fator de Bayes honesto ×
        viciado e jogos amostrados por MCMC sob as regras pétreas (+ regra 10)."""
        from ..inferencia import carregar_amostra
        from ..inferencia.bayes import resumo_bayes

        if impares is not None and not 0 <= impares <= 6:
            raise HTTPException(422, "impares deve estar entre 0 e 6")
        if primos is not None and not 0 <= primos <= 3:
            raise HTTPException(422, "primos deve estar entre 0 e 3")
        if not 0 <= preditiva <= 5000:
            raise HTTPException(422, "preditiva deve estar entre 0 e 5.000")
        try:
            mtime = config.ARQUIVO_DB.stat().st_mtime
            chave = (str(config.ARQUIVO_DB), mtime, seed, impares, primos, preditiva)
            if chave not in cache_bayes:
                amostra = carregar_amostra(config.ARQUIVO_DB)
                if len(amostra) == 0:
                    raise HTTPException(404, "o banco não tem sorteios")
                try:
                    resultado = resumo_bayes(amostra, seed=seed, impares=impares,
                                             primos=primos, preditiva=preditiva)
                except ValueError as exc:
                    raise HTTPException(422, str(exc)) from exc
                cache_bayes.clear()
                cache_bayes[chave] = resultado
        except FileNotFoundError as exc:
            raise HTTPException(404, str(exc)) from exc
        return cache_bayes[chave]

    # -- fórmula média de Markov (etapa 8) ----------------------------------
    cache_markov: dict[tuple, dict[str, Any]] = {}

    @app.get("/api/markov")
    def markov(simulacoes: int = 500, seed: int = 42) -> dict[str, Any]:
        """Fórmula do concurso n para o n+1, teste de memória e validação
        concurso a concurso contra o padrão fixo e jogos aleatórios."""
        from ..inferencia import carregar_amostra
        from ..inferencia.markov import resumo_markov

        if not 50 <= simulacoes <= 5000:
            raise HTTPException(422, "simulacoes deve estar entre 50 e 5.000")
        try:
            chave = (str(config.ARQUIVO_DB), config.ARQUIVO_DB.stat().st_mtime, simulacoes, seed)
            if chave not in cache_markov:
                try:
                    resultado = resumo_markov(carregar_amostra(config.ARQUIVO_DB),
                                              b=simulacoes, seed=seed)
                except ValueError as exc:
                    raise HTTPException(422, str(exc)) from exc
                cache_markov.clear()
                cache_markov[chave] = resultado
        except FileNotFoundError as exc:
            raise HTTPException(404, str(exc)) from exc
        return cache_markov[chave]

    # -- Monte Carlo por ano ----------------------------------------------
    cache_amostra: dict[tuple, Any] = {}
    cache_validacao: dict[tuple, dict[str, Any]] = {}

    def _amostra_ou_404():
        from ..inferencia import carregar_amostra

        try:
            chave = (str(config.ARQUIVO_DB), config.ARQUIVO_DB.stat().st_mtime)
        except FileNotFoundError as exc:
            raise HTTPException(404, f"banco não encontrado: {config.ARQUIVO_DB}") from exc
        if chave not in cache_amostra:
            cache_amostra.clear()
            cache_amostra[chave] = carregar_amostra(config.ARQUIVO_DB)
        return cache_amostra[chave]

    @app.get("/api/por-ano")
    def por_ano(ano: int | None = None, simulacoes: int = 1000) -> dict[str, Any]:
        """Frequências do ano, curva Gaussiana, as 5 linhas da cartela que mais
        saíram e a validação: os pesos de um ano acertam mais no ano seguinte?"""
        from ..inferencia.por_ano import anos_disponiveis, resumo_ano, validar_anos

        if not 100 <= simulacoes <= 20_000:
            raise HTTPException(422, "simulacoes deve estar entre 100 e 20.000")
        amostra = _amostra_ou_404()
        anos = anos_disponiveis(amostra)
        if not anos:
            raise HTTPException(404, "o banco não tem sorteios")
        ano = anos[-1] if ano is None else ano
        if ano not in anos:
            raise HTTPException(422, f"sem sorteios de {ano} no banco")
        chave = (id(amostra), simulacoes)
        if chave not in cache_validacao:
            cache_validacao.clear()
            cache_validacao[chave] = validar_anos(amostra, b=simulacoes)
        return {"anos": anos, **resumo_ano(amostra, ano), "validacao": cache_validacao[chave]}

    # -- molduras e 12 quadrantes, ano a ano --------------------------------
    @app.get("/api/molduras/anos")
    def molduras_anos() -> dict[str, Any]:
        """As 3 molduras e os 12 quadrantes em cada ano: saiu, esperado e desvio."""
        from ..inferencia.molduras import molduras_por_ano

        return molduras_por_ano(_amostra_ou_404())

    @app.get("/api/molduras/anos.csv")
    def molduras_anos_csv() -> Response:
        from ..inferencia.molduras import csv_por_ano, molduras_por_ano

        texto = csv_por_ano(molduras_por_ano(_amostra_ou_404()))
        return Response("\ufeff" + texto, media_type="text/csv; charset=utf-8", headers={
            "Content-Disposition": 'attachment; filename="molduras_por_ano.csv"'})

    @app.get("/api/molduras/concursos")
    def molduras_concursos(ano: int | None = None, numero: int | None = None) -> dict[str, Any]:
        """Os concursos de um ano, para o grafo dos 3 anéis passar de um ao outro.

        Com `numero`, o ano é o daquele concurso; sem nada, o mais recente."""
        amostra = _amostra_ou_404()
        if not len(amostra):
            raise HTTPException(404, "o banco não tem sorteios")
        if numero is not None:
            achado = (amostra.concursos == numero).nonzero()[0]
            if not len(achado):
                raise HTTPException(404, f"O concurso {numero} não está no banco, que vai até o "
                                         f"{int(amostra.concursos.max())}.")
            ano = int(amostra.datas[achado[0]][:4])
        elif ano is None:
            ano = int(amostra.datas[-1][:4])
        lista = [{"numero": int(n), "data": d, "dezenas": z.tolist()}
                 for n, d, z in zip(amostra.concursos, amostra.datas, amostra.dezenas)
                 if d.startswith(f"{ano:04d}-")]
        if not lista:
            raise HTTPException(404, f"sem sorteios de {ano} no banco")
        return {"ano": ano, "concursos": lista}

    cache_repeticao: dict[tuple, dict[str, Any]] = {}

    @app.get("/api/molduras/repeticao")
    def molduras_repeticao(simulacoes: int = 1000) -> dict[str, Any]:
        """Moldura ou quadrante forte num ano segue forte no outro? E o par E2 + M3."""
        from ..inferencia.repeticao import acompanhar_par, testar_repeticao

        if not 100 <= simulacoes <= 10_000:
            raise HTTPException(422, "simulacoes deve estar entre 100 e 10.000")
        amostra = _amostra_ou_404()
        chave = (id(amostra), simulacoes)
        if chave not in cache_repeticao:
            try:
                resultado = testar_repeticao(amostra, b=simulacoes)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            cache_repeticao.clear()
            cache_repeticao[chave] = {**resultado, "par": acompanhar_par(amostra)}
        return cache_repeticao[chave]

    # -- jogos com o score da análise acima de um mínimo (painel do administrador) --
    cache_score: dict[tuple, dict[str, Any]] = {}

    @app.get("/api/score")
    def score_minimo(minimo: float = 9, quantos: int = 20,
                     ordem: Literal["maiores", "variados"] = "maiores") -> dict[str, Any]:
        """Jogos aprovados com score acima do mínimo, quantos existem e a comparação com o acaso."""
        import numpy as np

        from ..score_minimo import contra_o_acaso, maiores, variados

        if not 1 <= quantos <= 100:
            raise HTTPException(422, "quantos deve estar entre 1 e 100")
        if not 0 <= minimo <= 20:
            raise HTTPException(422, "o score mínimo deve estar entre 0 e 20")
        try:
            amostra, versao = _amostra_ou_404(), config.ARQUIVO_DB.stat().st_mtime
        except (HTTPException, ValueError):   # sem banco: só não compara com os sorteios
            amostra, versao = None, None
        chave = (str(config.ARQUIVO_DB), versao, minimo)
        if chave not in cache_score or cache_score[chave]["regras"] != motor.ruleset:
            cache_score.clear()
            cache_score[chave] = {"regras": motor.ruleset, **contra_o_acaso(motor, amostra, minimo)}
        if ordem == "maiores":
            jogos = maiores(motor, quantos, minimo)
        else:
            jogos = variados(motor, quantos, minimo, np.random.default_rng())
        return {"minimo": minimo, "ordem": ordem, "jogos": [j.as_dict() for j in jogos],
                **{k: v for k, v in cache_score[chave].items() if k != "regras"}}

    @app.get("/api/probabilidades")
    def probabilidades() -> dict[str, Any]:
        return {
            "faixas": [
                {"faixa": k, **v} for k, v in tabela_probabilidades().items()
            ],
            "multiplos_jogos": [
                {"jogos": n, "probabilidade": probabilidade_com_jogos(n)}
                for n in (1, 10, 100, 1_000, 10_000, 100_000, 1_000_000)
            ],
        }

    @app.get("/api/roleta")
    def roleta_qmaternion(lados: int = 6, faces: str = "metade",
                          fora: str = "girar") -> dict[str, Any]:
        """Cartões da Roleta Qmaternion e a chance exata de cada dezena."""
        try:
            dist = roleta.distribuicao(lados, faces, fora)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {
            "pesos": list(roleta.PESOS),
            "cartoes": [
                {"nome": roleta.NOMES[w], "peso": w,
                 "dezenas": [n for n in range(1, roleta.N + 1) if n & w]}
                for w in roleta.PESOS
            ],
            "troca": {str(k): v for k, v in roleta.TROCA.items()},
            "lados": lados, "faces": faces, "fora": fora,
            "chance_bit": float(roleta.chance_bit(lados, faces)),
            "distribuicao": [float(dist[n]) for n in range(1, roleta.N + 1)],
            "uniforme": all(v == dist[1] for v in dist.values()),
            **_tabela_bin(),
        }

    @app.post("/api/roleta/validar")
    def roleta_validar(pedido: Dezenas) -> dict[str, Any]:
        """Aplica as regras da cartela ao jogo da roleta e aponta as dezenas
        que interferem, para a roleta girar de novo só essas."""
        from ..core.rules import validar as validar_regras

        rs = _regras_ou_422(motor.regras, pedido.impares, pedido.regra_opcional, pedido.primos)
        checar = lambda j: validar_regras(j, rs)  # noqa: E731
        v = checar(pedido.dezenas)
        return {
            "dezenas": pedido.dezenas,
            "ok": v.ok,
            "motivo": v.motivo,
            "codigo": int(v.codigo),
            "interferem": roleta.interferem(pedido.dezenas, checar),
        }

    def _tabela_bin() -> dict[str, Any]:
        """Tabela BIN 0..63 lida do banco (qmaternion_bin) ou, sem ela, calculada."""
        from ..db import ler_tabela_bin

        tabela = ler_tabela_bin(config.ARQUIVO_DB)
        if tabela is not None:
            return {"tabela": tabela, "fonte_tabela": "banco"}
        return {"tabela": roleta.tabela_bin(), "fonte_tabela": "calculada"}

    @app.get("/api/ultimo-concurso")
    def ultimo_concurso() -> dict[str, Any]:
        """Último concurso gravado no banco SQL — usado pela cartela da aba Jogar."""
        from ..db import ler_ultimo_sorteio

        return {"concurso": ler_ultimo_sorteio(config.ARQUIVO_DB)}

    @app.post("/api/ja-sorteado")
    def ja_sorteado(pedido: PedidoJaSorteado) -> dict[str, Any]:
        """Concursos do banco que repetem a seleção (sena) ou parte dela (quina/quadra)."""
        from ..db import buscar_ja_sorteados

        return buscar_ja_sorteados(config.ARQUIVO_DB, pedido.dezenas)

    # -- leitura do banco para o app no celular ---------------------------
    @app.get("/api/resultado")
    def resultado(numero: int | None = None) -> dict[str, Any]:
        """Um concurso com o rateio (o mais recente, sem `numero`)."""
        from ..db import ler_resultado

        r = ler_resultado(config.ARQUIVO_DB, numero)
        if r is None:
            raise HTTPException(404, "concurso não encontrado no banco")
        return r

    guardado: dict[str, Any] = {}

    @app.get("/api/valor-aposta")
    def valor_aposta() -> dict[str, Any]:
        """Quanto volta, em média, a cada R$ 1 no próximo concurso. `valor` nulo = falta dado."""
        from ..valor_aposta import valor_do_proximo

        chave = config.ARQUIVO_DB.stat().st_mtime_ns if config.ARQUIVO_DB.exists() else 0
        if guardado.get("chave") != chave:
            guardado.update(chave=chave, valor=valor_do_proximo(config.ARQUIVO_DB))
        return {"valor": guardado["valor"]}

    # -- resultados novos ---------------------------------------------------
    if cfg.aparelho:
        # Só dentro do celular: num servidor, esta rota deixaria qualquer
        # visitante gravar resultados falsos no banco de todos.
        @app.post("/api/resultados/aplicar")
        def aplicar_resultados(pedido: PedidoResultados) -> dict[str, Any]:
            """Grava no banco do aparelho os resultados que o navegador buscou."""
            from ..db import Premio, RegistroConcurso
            from ..db.resultados import aplicar

            nomes = {1: "6 acertos", 2: "5 acertos", 3: "4 acertos"}
            try:
                registros = [RegistroConcurso(
                    numero=r.numero, data=r.data.isoformat(), dezenas=r.dezenas, fonte=r.fonte,
                    ordem_sorteio=r.ordem, acumulado=r.acumulado, valor_arrecadado=r.arrecadado,
                    valor_acumulado_proximo=r.acumulado_proximo,
                    valor_estimado_proximo=r.estimativa_proximo, local_sorteio=r.local,
                    rateio=[Premio(p.faixa, nomes[p.faixa], p.ganhadores, p.premio) for p in r.rateio],
                ) for r in pedido.resultados]
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            a = aplicar(config.ARQUIVO_DB, registros, config.ARQUIVO_HISTORICO)
            return {"gravados": a.gravados, "dispensados": a.dispensados, "ultimo": a.ultimo}
    else:
        from ..db.resultados import AtualizadorResultados

        app.state.atualizador = AtualizadorResultados(config.ARQUIVO_DB, config.ARQUIVO_HISTORICO)

        @app.post("/api/resultados/atualizar")
        def atualizar_resultados(pedido: PedidoAtualizar) -> dict[str, Any]:
            """O servidor busca os concursos que faltam. Sem `manual`, só consulta se a
            atualização automática estiver ligada (MEGASENA_ATUALIZAR=1, padrão no Docker)."""
            from ..db import ler_resultado

            if not pedido.manual and not cfg.atualizar_sozinho:
                r = {"consultou": False, "gravados": [], "fonte": None, "erro": None}
            else:
                r = app.state.atualizador.atualizar(manual=pedido.manual)
            # A página compara a marca com a anterior: assim ela percebe também o que outra
            # aba, o `db atualizar` ou o serviço de 6 em 6 horas gravou.
            u = ler_resultado(config.ARQUIVO_DB)
            marca = f"{u['numero']}:{u['fonte']}:{len(u['rateio'])}" if u else ""
            return {**r, "ultimo": u["numero"] if u else None, "marca": marca}

    @app.get("/api/banco")
    def banco_resumo() -> dict[str, Any]:
        """Tamanho do banco de concursos, para a tela de Dados."""
        from ..db import ler_resumo_banco

        return {"banco": ler_resumo_banco(config.ARQUIVO_DB)}

    @app.get("/api/concursos-do-mes")
    def concursos_mes(ano: int, mes: int) -> dict[str, Any]:
        """Concursos de um mês (o mesmo de /api/caderno/concursos, aberto no modo público)."""
        from ..db.caderno import concursos_do_mes

        return {"concursos": concursos_do_mes(config.ARQUIVO_DB, ano, mes)}

    @app.post("/api/conferir")
    def conferir(pedido: PedidoConferir) -> dict[str, Any]:
        """Confere jogos enviados pelo aparelho, sem gravar nada no servidor."""
        from ..db.caderno import conferir_jogos

        return conferir_jogos([_jogo_feito(j) for j in pedido.jogos], config.ARQUIVO_DB)

    # -- caderno dos jogos feitos ---------------------------------------
    def _caderno():
        from ..db.caderno import Caderno

        return Caderno(config.ARQUIVO_CADERNO, config.ARQUIVO_DB)

    def _jogo_feito(pedido: PedidoJogoFeito):
        from ..db.caderno import JogoFeito

        try:
            return JogoFeito(**pedido.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/caderno")
    def caderno(ano: int | None = None) -> dict[str, Any]:
        """Jogos feitos, conferidos com os concursos do banco, e resumo por mês e ano."""
        with _caderno() as cad:
            dados = cad.conferir(ano)
        dados["arquivo"] = config.ARQUIVO_CADERNO.name
        return dados

    @app.get("/api/caderno/concursos")
    def caderno_concursos(ano: int, mes: int) -> dict[str, Any]:
        """Concursos do banco num mês, para escolher no formulário do caderno."""
        from ..db.caderno import concursos_do_mes

        return {"concursos": concursos_do_mes(config.ARQUIVO_DB, ano, mes)}

    @app.post("/api/caderno")
    def caderno_adicionar(pedido: PedidoJogoFeito) -> dict[str, Any]:
        jogo = _jogo_feito(pedido)
        with _caderno() as cad:
            return {"id": cad.adicionar(jogo)}

    @app.put("/api/caderno/{jogo_id}")
    def caderno_atualizar(jogo_id: int, pedido: PedidoJogoFeito) -> dict[str, Any]:
        jogo = _jogo_feito(pedido)
        with _caderno() as cad:
            if not cad.atualizar(jogo_id, jogo):
                raise HTTPException(status_code=404, detail=f"jogo {jogo_id} não está no caderno")
        return {"id": jogo_id}

    @app.delete("/api/caderno/{jogo_id}")
    def caderno_remover(jogo_id: int) -> dict[str, Any]:
        with _caderno() as cad:
            if not cad.remover(jogo_id):
                raise HTTPException(status_code=404, detail=f"jogo {jogo_id} não está no caderno")
        return {"removido": jogo_id}

    @app.get("/api/caderno/exportar.csv")
    def caderno_exportar() -> Response:
        with _caderno() as cad:
            texto = cad.exportar_csv()
        # BOM para o Excel abrir os acentos certos
        return Response("\ufeff" + texto, media_type="text/csv; charset=utf-8", headers={
            "Content-Disposition": 'attachment; filename="caderno_megasena.csv"'})

    @app.post("/api/caderno/importar")
    def caderno_importar(pedido: PedidoImportarCaderno) -> dict[str, Any]:
        with _caderno() as cad:
            try:
                return cad.importar_csv(pedido.csv)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

    # -- importação ------------------------------------------------------
    @app.post("/api/importar")
    def importar(pedido: PedidoImportacao) -> dict[str, Any]:
        """Lê as planilhas (.xlsx/.xlsm/.csv) para o banco SQL e regera o histórico."""
        from ..db import BancoSorteios, registros_do_resultado

        if pedido.arquivo:
            planilhas = [config.PLANILHAS_DIR / Path(pedido.arquivo).name]
        elif config.PLANILHAS_DIR.exists():
            planilhas = listar_planilhas(config.PLANILHAS_DIR)
        else:
            planilhas = []
        if not planilhas:
            raise HTTPException(
                status_code=404,
                detail=f"Nenhuma planilha .xlsx/.xlsm/.csv em {config.PLANILHAS_DIR}",
            )
        for caminho in planilhas:
            if not caminho.exists():
                raise HTTPException(status_code=404, detail=f"não encontrado: {caminho.name}")

        por_aba: dict[str, int] = {}
        abas_ignoradas: list[str] = []
        descartadas = 0
        lidos = 0
        with BancoSorteios(config.ARQUIVO_DB) as banco:
            for caminho in planilhas:
                try:
                    resultado = importar_planilha(caminho)
                except Exception as exc:  # noqa: BLE001
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
                banco.gravar(registros_do_resultado(resultado))
                lidos += resultado.total
                descartadas += resultado.linhas_descartadas
                abas_ignoradas += [f"{caminho.name}!{a}" for a in resultado.abas_ignoradas]
                multiplos = len(planilhas) > 1
                por_aba.update({(f"{caminho.name}!{a}" if multiplos else a): q
                                for a, q in resultado.por_aba.items()})

            if not lidos:
                raise HTTPException(
                    status_code=422,
                    detail="Nenhum sorteio válido encontrado — a planilha tem coluna 'Concurso'?",
                )
            banco.exportar_historico_json(config.ARQUIVO_HISTORICO)
            resumo = banco.resumo()

        return {
            "arquivo": ", ".join(p.name for p in planilhas),
            "total": resumo["total"],
            "lidos_das_planilhas": lidos,
            "concurso_inicial": resumo["concurso_inicial"],
            "concurso_final": resumo["concurso_final"],
            "por_aba": por_aba,
            "abas_ignoradas": abas_ignoradas,
            "linhas_descartadas": descartadas,
            "banco": config.ARQUIVO_DB.name,
        }

    # -- front-end -------------------------------------------------------
    @app.get("/")
    def raiz() -> Response:
        indice = ESTATICOS / "index.html"
        if not indice.exists():  # pragma: no cover
            return JSONResponse(
                {"erro": "front-end não encontrado", "api": "/api/docs"}, status_code=500
            )
        html = html_versionado(indice.read_text(encoding="utf-8"))
        return HTMLResponse(html, headers={"Cache-Control": CACHE_SEMPRE_REVALIDAR})

    @app.get("/roleta")
    def pagina_roleta() -> Response:
        """Roleta Qmaternion em página própria (também aparece na aba Roleta)."""
        pagina = ESTATICOS / "roleta.html"
        if not pagina.exists():  # pragma: no cover
            raise HTTPException(status_code=404, detail="roleta.html não encontrado")
        return HTMLResponse(pagina.read_text(encoding="utf-8"),
                            headers={"Cache-Control": CACHE_SEMPRE_REVALIDAR})

    # -- painel do administrador do app publicado (só no próprio PC) --------
    if not cfg.aparelho:   # no celular o painel fala direto com o /contas/ do próprio endereço
        from .admin_site import criar_rotas

        app.include_router(criar_rotas(
            lambda: html_versionado((ESTATICOS / "admin.html").read_text(encoding="utf-8")), config.APP_URL))

    if ESTATICOS.exists():
        app.mount("/static", EstaticosVersionados(directory=ESTATICOS), name="static")

    # -- app no celular (PWA), versão separada do site acima ---------------
    @app.get("/app", include_in_schema=False)
    def app_sem_barra() -> Response:
        return RedirectResponse("/app/", status_code=308)

    if PWA.exists():
        app.mount("/app", EstaticosPWA(directory=PWA, html=True), name="pwa")

    return app
