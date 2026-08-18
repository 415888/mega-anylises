"""CLI unificada — `python -m megasena` ou `python run.py`.

Sem subcomando abre a GUI (o hub). Os subcomandos existem para pipeline,
reprodutibilidade e benchmark entre linguagens.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import config
from .core.constants import TOTAL_COMBINACOES


# ---------------------------------------------------------------------------
# Subcomandos
# ---------------------------------------------------------------------------
def cmd_web(args) -> int:
    from .engine import MegaSenaEngine
    from .web import servir

    try:
        servir(
            host=args.host,
            porta=args.porta,
            abrir_navegador=not args.sem_navegador,
            engine=MegaSenaEngine(caminho_dados=args.dados, backend=args.backend),
        )
    except ImportError as exc:
        print(f"[erro] {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_gui(args) -> int:
    from .engine import MegaSenaEngine
    from .ui.tk_app import main as abrir_gui

    abrir_gui(MegaSenaEngine(caminho_dados=args.dados, backend=args.backend))
    return 0


def cmd_importar(args) -> int:
    from .core.importers import importar_planilha, salvar_historico

    if args.arquivo:
        caminho = Path(args.arquivo)
    else:
        planilhas = sorted(config.PLANILHAS_DIR.glob("*.xlsx"))
        if not planilhas:
            print(f"[erro] nenhuma planilha .xlsx em {config.PLANILHAS_DIR}", file=sys.stderr)
            return 1
        caminho = planilhas[0]

    print(f"Lendo {caminho.name}...")
    resultado = importar_planilha(caminho, abas=args.abas)

    if not resultado.total:
        print("[erro] nenhum sorteio válido encontrado.", file=sys.stderr)
        print("       a planilha tem alguma aba com a coluna 'Concurso'?", file=sys.stderr)
        return 1

    inicial, final = resultado.intervalo
    print(f"\n  sorteios ........ {resultado.total}")
    print(f"  concursos ....... {inicial} a {final}")
    print("  por aba ......... "
          + ", ".join(f"{aba}: {qtd}" for aba, qtd in resultado.por_aba.items()))
    if resultado.abas_ignoradas:
        print(f"  abas sem dados .. {', '.join(resultado.abas_ignoradas)}")
    if resultado.linhas_descartadas:
        print(f"  linhas inválidas  {resultado.linhas_descartadas} (ignoradas)")
    if resultado.duplicados:
        print(f"  duplicados ...... {resultado.duplicados} (ignorados)")

    destino = salvar_historico(resultado, args.saida or config.ARQUIVO_HISTORICO)
    print(f"\n[ok] histórico gravado em {destino}")
    print("     use: python run.py analyze --arquivo " + str(destino))
    return 0


def cmd_doctor(_args) -> int:
    from .backends import listar_status

    print("\nTOOLCHAIN POLIGLOTA")
    print("=" * 78)
    faltando = []
    for item in listar_status():
        marca = "[ok]" if item["disponivel"] else "[--]"
        print(f"{marca} {item['nome']:<8} {item['linguagem']:<8} {item['papel']}")
        print(f"     {item['detalhe']}")
        if not item["disponivel"]:
            faltando.append(str(item["nome"]))
    print("=" * 78)

    if faltando:
        print("\nPara habilitar o que falta:")
        dicas = {
            "cpp": "instale g++ ou clang++ (a compilação é automática)",
            "julia": 'instale Julia e rode: julia -e \'using Pkg; Pkg.add("JSON")\'',
            "r": 'instale R e rode: install.packages(c("jsonlite", "nortest"))',
        }
        for nome in faltando:
            print(f"  {nome:<8} {dicas.get(nome, '-')}")
        print("\nO app funciona sem eles: o backend Python é a implementação de referência.")
    else:
        print("\nToda a toolchain está disponível.")
    return 0


def cmd_build(args) -> int:
    from .backends.cpp_backend import compilar

    try:
        binario = compilar(forcar=args.force, verbose=True)
    except Exception as exc:  # noqa: BLE001
        print(f"[erro] {exc}", file=sys.stderr)
        return 1
    print(f"[ok] kernel C++ em {binario}")
    return 0


def cmd_validate(args) -> int:
    from .engine import MegaSenaEngine

    engine = MegaSenaEngine(caminho_dados=args.dados, backend="python")
    nums = [int(n) for n in args.dezenas]
    validacao = engine.validar(nums)
    print(engine.descrever(nums))

    if validacao.ok and args.salvar:
        ok, msg = engine.salvar(nums, origem="cli")
        print(msg)
    return 0 if validacao.ok else 1


def cmd_simulate(args) -> int:
    from .engine import MegaSenaEngine

    engine = MegaSenaEngine(caminho_dados=args.dados, backend=args.backend)
    r = engine.simular(args.n, top_k=args.top, seed=args.seed)

    print(f"\nMonte Carlo — backend {r.backend}")
    print(f"  avaliados ... {r.avaliados:,}".replace(",", "."))
    print(f"  aprovados ... {r.aprovados:,}".replace(",", "."))
    print(f"  taxa ........ {r.taxa_aprovacao * 100:.4f}%")
    if hasattr(r, "ic95_inferior"):
        print(f"  IC 95% ...... [{r.ic95_inferior*100:.4f}%, {r.ic95_superior*100:.4f}%]")
    print(f"  tempo ....... {r.segundos:.3f}s\n")
    _imprimir_top(r.top, engine)

    if args.salvar:
        print(f"\n{engine.salvar_lote(r.top, origem='cli-simulate')} jogo(s) salvos.")
    return 0


def cmd_combine(args) -> int:
    from .engine import MegaSenaEngine

    engine = MegaSenaEngine(caminho_dados=args.dados, backend=args.backend)
    pool = sorted({int(n) for n in args.pool})
    if not 6 <= len(pool) <= 20:
        print("[erro] informe de 6 a 20 dezenas.", file=sys.stderr)
        return 1

    r = engine.combinacoes(pool, top_k=args.top, impares_puros=args.impares)
    print(f"\nEnumeração C({len(pool)},6) — backend {r.backend}")
    print(f"  avaliadas ... {r.avaliados:,}".replace(",", "."))
    print(f"  aprovadas ... {r.aprovados:,}".replace(",", "."))
    print(f"  tempo ....... {r.segundos:.3f}s\n")
    _imprimir_top(r.top, engine)

    if args.salvar:
        print(f"\n{engine.salvar_lote(r.top, origem='cli-combine')} jogo(s) salvos.")
    return 0


def cmd_diagnose(args) -> int:
    from .engine import MegaSenaEngine

    engine = MegaSenaEngine(caminho_dados=args.dados, backend=args.backend)
    pool = sorted({int(n) for n in args.pool})
    diag = engine.auxiliar(pool, top_k=args.top, impares_puros=args.impares)
    r = diag.resultado

    print(f"\nPool de {len(pool)} dezenas -> {r.avaliados} combinações")
    print(f"  aprovadas: {r.aprovados} ({r.taxa_aprovacao*100:.3f}%) em {r.segundos:.3f}s")
    print(f"\nDezenas inúteis ({len(diag.numeros_inuteis)}): "
          + (", ".join(f"{n:02d}" for n in diag.numeros_inuteis) or "(nenhuma)"))

    print("\nMotivos de reprovação:")
    for motivo, qtd in sorted(r.motivos_reprovacao.items(), key=lambda kv: -kv[1])[:10]:
        print(f"  {qtd:>9,}x  {motivo}".replace(",", "."))

    print("\nSugestões:")
    for s in diag.sugestoes:
        print(f"  {s}")
    print()
    _imprimir_top(r.top, engine)
    return 0


def cmd_analyze(args) -> int:
    from .analysis import MegaSenaAnalyzer
    from .core.repository import JogoRepository
    from .reporting import exportar, plotar, relatorio_texto

    if args.simulado:
        analisador = MegaSenaAnalyzer.simulado(args.simulado, preferir_r=not args.sem_r)
        fonte = f"{args.simulado} sorteios simulados"
    elif args.arquivo:
        analisador = MegaSenaAnalyzer.de_arquivo(args.arquivo, preferir_r=not args.sem_r)
        fonte = str(args.arquivo)
    else:
        repo = JogoRepository(args.dados or config.ARQUIVO_JOGOS)
        analisador = MegaSenaAnalyzer.de_repositorio(repo, preferir_r=not args.sem_r)
        fonte = str(repo.caminho)

    if not analisador.sorteios:
        print(f"[erro] nenhum sorteio em {fonte}.", file=sys.stderr)
        print("       use --simulado N para uma demonstração.", file=sys.stderr)
        return 1

    resultado = analisador.executar()
    print(relatorio_texto(resultado))

    if args.exportar:
        for p in exportar(resultado, args.exportar, args.saida):
            print(f"[ok] exportado: {p}")

    if args.graficos or args.png:
        destino = Path(args.png) if args.png else config.OUTPUT_DIR / "analise_megasena.png"
        plotar(resultado, salvar_em=destino, mostrar=args.graficos and not args.png)
        print(f"[ok] gráficos: {destino}")
    return 0


def cmd_benchmark(args) -> int:
    """Compara os backends disponíveis no mesmo problema."""
    from .backends import nomes_disponiveis
    from .engine import MegaSenaEngine

    pool = sorted({int(n) for n in args.pool}) if args.pool else [
        4, 7, 8, 9, 15, 19, 26, 28, 33, 37, 44, 48, 54, 56, 60
    ]
    backends = nomes_disponiveis()
    print(f"\nBenchmark — pool de {len(pool)} dezenas, backends: {', '.join(backends)}\n")

    referencia = None
    print(f"{'backend':<10}{'aprovadas':>12}{'tempo (s)':>12}{'speedup':>10}  paridade")
    print("-" * 62)

    base_tempo = None
    for nome in backends:
        engine = MegaSenaEngine(caminho_dados=args.dados, backend=nome)
        r = engine.combinacoes(pool, top_k=10, impares_puros=args.impares,
                               excluir_salvos=False)
        assinatura = (r.aprovados, tuple(j.numeros for j in r.top))

        if referencia is None:
            referencia, base_tempo = assinatura, r.segundos
            paridade = "(referência)"
        else:
            paridade = "OK" if assinatura == referencia else "DIVERGIU"

        speedup = f"{base_tempo / r.segundos:.1f}x" if r.segundos > 0 else "—"
        print(f"{nome:<10}{r.aprovados:>12,}{r.segundos:>12.4f}{speedup:>10}  {paridade}"
              .replace(",", "."))

    print("\nMonte Carlo (100.000 jogos):")
    for nome in backends:
        engine = MegaSenaEngine(caminho_dados=args.dados, backend=nome)
        r = engine.simular(100_000, top_k=5, seed=42)
        print(f"  {nome:<8} {r.aprovados:>7,} aprovados  {r.segundos:>8.3f}s  "
              f"taxa {r.taxa_aprovacao*100:.4f}%".replace(",", "."))
    return 0


def cmd_probs(_args) -> int:
    from .analysis import probabilidade_com_jogos, tabela_probabilidades
    from .reporting import AVISO

    print(f"\nCombinações C(60,6) = {TOTAL_COMBINACOES:,}".replace(",", "."))
    print(f"\n{'Faixa':<12}{'1 em':>16}{'Probabilidade':>18}{'Combinações':>18}")
    print("-" * 66)
    for faixa, d in tabela_probabilidades().items():
        um_em = f"{d['um_em']:,.0f}".replace(",", ".") if d["um_em"] < 1e12 else "—"
        comb = f"{d['combinacoes']:,}".replace(",", ".")
        print(f"{faixa:<12}{um_em:>16}{d['probabilidade']*100:>17.6f}%{comb:>18}")

    print("\nP(ao menos uma sena) com N bilhetes distintos:")
    for n in (1, 10, 100, 1_000, 10_000, 100_000):
        print(f"  {n:>8,} jogos: {probabilidade_com_jogos(n)*100:.8f}%".replace(",", "."))
    print("\n" + AVISO)
    return 0


# ---------------------------------------------------------------------------
def _imprimir_top(jogos, engine) -> None:
    if not jogos:
        print("  (nenhum jogo aprovado)")
        return
    for i, j in enumerate(jogos, 1):
        p = engine.perfil(j.numeros)
        print(
            f"  {i:2d}. anal={j.score_analise:7.3f} reg={j.score_regional:5.2f} "
            f"t4={p['t4']} b4={p['b4']} t10={p['t10']} b10={p['b10']}  "
            + " ".join(f"{n:02d}" for n in j.numeros)
        )


# ---------------------------------------------------------------------------
def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="megasena",
        description="Mega-Sena — análise combinatória e estatística (Python/C++/Julia/R).",
        epilog="Sem subcomando, abre o front-end web no navegador.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--dados", help=f"arquivo de jogos (padrão: {config.ARQUIVO_JOGOS})")
    p.add_argument("--backend", default=config.BACKEND_PADRAO,
                   help="auto | python | cpp | julia (padrão: auto)")

    sub = p.add_subparsers(dest="comando")

    w = sub.add_parser("web", help="front-end no navegador (padrão)")
    w.add_argument("--host", default=config.WEB_HOST)
    w.add_argument("--porta", type=int, default=config.WEB_PORT)
    w.add_argument("--sem-navegador", action="store_true", help="não abre o navegador")
    w.set_defaults(func=cmd_web)

    sub.add_parser("gui", help="interface Tkinter (desktop)").set_defaults(func=cmd_gui)
    sub.add_parser("doctor", help="mostra o status da toolchain").set_defaults(func=cmd_doctor)
    sub.add_parser("probs", help="tabela de probabilidades exatas").set_defaults(func=cmd_probs)

    i = sub.add_parser("importar", help="importa sorteios de uma planilha .xlsx")
    i.add_argument("arquivo", nargs="?", help="caminho do .xlsx (padrão: primeiro de data/planilhas)")
    i.add_argument("--abas", nargs="+", help="limita a estas abas")
    i.add_argument("--saida", help=f"destino do histórico (padrão: {config.ARQUIVO_HISTORICO})")
    i.set_defaults(func=cmd_importar)

    b = sub.add_parser("build", help="compila o kernel C++")
    b.add_argument("--force", action="store_true", help="recompila mesmo se atualizado")
    b.set_defaults(func=cmd_build)

    v = sub.add_parser("validate", help="valida um jogo de 6 dezenas")
    v.add_argument("dezenas", nargs=6, type=int)
    v.add_argument("--salvar", action="store_true")
    v.set_defaults(func=cmd_validate)

    s = sub.add_parser("simulate", help="Monte Carlo de N jogos")
    s.add_argument("-n", type=int, default=100_000)
    s.add_argument("--top", type=int, default=10)
    s.add_argument("--seed", type=int, default=42)
    s.add_argument("--salvar", action="store_true")
    s.set_defaults(func=cmd_simulate)

    c = sub.add_parser("combine", help="enumera combinações de um pool")
    c.add_argument("pool", nargs="+", type=int)
    c.add_argument("--top", type=int, default=15)
    c.add_argument("--impares", type=int, choices=[0, 1, 2], default=None,
                   help="exige exatamente N ímpares puros")
    c.add_argument("--salvar", action="store_true")
    c.set_defaults(func=cmd_combine)

    d = sub.add_parser("diagnose", help="explica por que um pool não gera jogos")
    d.add_argument("pool", nargs="+", type=int)
    d.add_argument("--top", type=int, default=10)
    d.add_argument("--impares", type=int, choices=[0, 1, 2], default=None)
    d.set_defaults(func=cmd_diagnose)

    a = sub.add_parser("analyze", help="análise estatística")
    fonte = a.add_mutually_exclusive_group()
    fonte.add_argument("--arquivo", help="histórico .txt/.csv/.json")
    fonte.add_argument("--simulado", type=int, metavar="N",
                       help="usa N sorteios simulados (demonstração)")
    a.add_argument("--exportar", choices=["csv", "xlsx", "json"])
    a.add_argument("--saida", help="prefixo dos arquivos exportados")
    a.add_argument("--graficos", action="store_true", help="abre o painel de gráficos")
    a.add_argument("--png", help="salva o painel neste caminho (não abre janela)")
    a.add_argument("--sem-r", action="store_true", help="força SciPy nos testes")
    a.set_defaults(func=cmd_analyze)

    bm = sub.add_parser("benchmark", help="compara os backends disponíveis")
    bm.add_argument("pool", nargs="*", type=int)
    bm.add_argument("--impares", type=int, choices=[0, 1, 2], default=2)
    bm.set_defaults(func=cmd_benchmark)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = construir_parser()
    args = parser.parse_args(argv)

    if not getattr(args, "func", None):
        # sem subcomando: front-end web com os padrões
        args.func = cmd_web
        args.host = config.WEB_HOST
        args.porta = config.WEB_PORT
        args.sem_navegador = False

    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nInterrompido.")
        return 130
    except Exception as exc:  # noqa: BLE001
        print(f"[erro] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
