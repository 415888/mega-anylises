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
def _garantir_historico() -> None:
    """Gera historico_oficial.json a partir do banco SQL num clone novo.

    O JSON não é versionado (é derivado); sem ele a aba Análise começaria vazia.
    """
    if config.ARQUIVO_HISTORICO.exists() or not config.ARQUIVO_DB.exists():
        return
    from .db import BancoSorteios

    with BancoSorteios(config.ARQUIVO_DB) as banco:
        if banco.total():
            banco.exportar_historico_json(config.ARQUIVO_HISTORICO)
            print(f"[ok] histórico com {banco.total()} sorteios gerado a partir do banco SQL")


def cmd_web(args) -> int:
    from .web import servir

    _garantir_historico()

    try:
        servir(
            host=args.host,
            porta=args.porta,
            abrir_navegador=not args.sem_navegador,
            engine=_motor(args),
        )
    except ImportError as exc:
        print(f"[erro] {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_gui(args) -> int:
    from .ui.tk_app import main as abrir_gui

    abrir_gui(_motor(args))
    return 0


def cmd_importar(args) -> int:
    from .core.importers import importar_planilha, salvar_historico

    if args.arquivo:
        caminho = Path(args.arquivo)
    else:
        from .core.importers import listar_planilhas

        planilhas = listar_planilhas(config.PLANILHAS_DIR) if config.PLANILHAS_DIR.exists() else []
        if not planilhas:
            print(f"[erro] nenhuma planilha .xlsx em {config.PLANILHAS_DIR}", file=sys.stderr)
            return 1
        principais = [p for p in planilhas if p.name.lower() == config.PLANILHA_PRINCIPAL.lower()]
        caminho = (principais or planilhas)[0]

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


# ---------------------------------------------------------------------------
# Banco SQL
# ---------------------------------------------------------------------------
def _abrir_banco(args):
    from .db import BancoSorteios

    return BancoSorteios(args.banco or config.ARQUIVO_DB)


def _exportar_json(banco, args) -> None:
    if getattr(args, "sem_json", False):
        return
    destino = banco.exportar_historico_json(config.ARQUIVO_HISTORICO)
    print(f"[ok] {destino.name} regerado a partir do banco ({banco.total()} sorteios)")


def _imprimir_gravacao(res) -> None:
    print(f"  inseridos ....... {len(res.inseridos)}")
    print(f"  atualizados ..... {len(res.atualizados)}")
    if res.mantidos:
        print(f"  mantidos ........ {len(res.mantidos)} (já conferidos com a Caixa)")
    for concurso, campo, antes, depois in res.divergencias:
        print(f"  [divergência] concurso {concurso} {campo}: planilha/antes={antes} -> {depois}")


def cmd_db_importar(args) -> int:
    from .core.importers import importar_planilha, listar_planilhas, ordenar_planilhas
    from .db import registros_do_resultado

    planilhas = ordenar_planilhas(
        listar_planilhas(*(args.arquivos or [config.PLANILHAS_DIR])), config.PLANILHA_PRINCIPAL)
    if not planilhas:
        print(f"[erro] nenhuma planilha .xlsx/.xlsm/.csv em {config.PLANILHAS_DIR}",
              file=sys.stderr)
        return 1
    falhas = 0
    with _abrir_banco(args) as banco:
        for caminho in planilhas:
            print(f"Lendo {caminho.name}...")
            try:
                resultado = importar_planilha(caminho, abas=args.abas)
            except (OSError, ValueError, ImportError) as exc:
                print(f"  [erro] {exc}", file=sys.stderr)
                falhas += 1
                continue
            if not resultado.total:
                print("  [aviso] nenhum sorteio encontrado (falta uma coluna 'Concurso'?)")
                continue
            print("  abas ............ " + ", ".join(
                f"{aba}: {qtd}" for aba, qtd in resultado.por_aba.items()))
            if resultado.linhas_descartadas:
                print(f"  linhas inválidas  {resultado.linhas_descartadas} (ignoradas)")
            _imprimir_gravacao(banco.gravar(registros_do_resultado(resultado)))
        print(f"[ok] banco {banco.caminho} com {banco.total()} concursos")
        _exportar_json(banco, args)
    return 1 if falhas else 0


def cmd_db_atualizar(args) -> int:
    from .db.caixa import ClienteCaixa, ErroCaixa, concursos_a_buscar
    from .db.resultados import ClienteReserva, a_confirmar, aplicar

    cliente = ClienteCaixa()
    da_reserva = False
    with _abrir_banco(args) as banco:
        try:
            ultimo = cliente.ultimo()
        except ErroCaixa as exc:
            if args.conferir:   # conferir é só com a fonte oficial
                print(f"[erro] {exc}", file=sys.stderr)
                return 1
            print(f"[aviso] {exc}\n[aviso] usando a reserva guto-alves/loterias-api;"
                  " a Caixa confere na próxima vez.", file=sys.stderr)
            cliente, da_reserva = ClienteReserva(), True
            try:
                ultimo = cliente.ultimo()
            except ErroCaixa as exc2:
                print(f"[erro] {exc2}", file=sys.stderr)
                return 1
        print(f"Último concurso oficial: {ultimo.numero} ({ultimo.data})")

        alvo = min(ultimo.numero, args.ate) if args.ate else ultimo.numero
        numeros = concursos_a_buscar(
            banco.numeros(), alvo, desde=args.desde, conferir=args.conferir,
            sem_conferencia=banco.concursos_sem_conferencia(),
        )
        # Recentes sem prêmio divulgado, ou que vieram da reserva: busca de novo.
        numeros = sorted({*numeros, *(n for n in a_confirmar(banco.caminho) if n <= alvo)})
        if not numeros:
            print("[ok] o banco já está em dia.")
            _exportar_json(banco, args)
            return 0

        print(f"Baixando {len(numeros)} concurso(s): {numeros[0]} a {numeros[-1]}...")
        registros = []
        try:
            for n in numeros:
                registros.append(ultimo if n == ultimo.numero else cliente.concurso(n))
                if len(registros) % 25 == 0:
                    print(f"  {len(registros)}/{len(numeros)}")
        except ErroCaixa as exc:
            print(f"[aviso] parei no concurso {n}: {exc}", file=sys.stderr)
        if not registros:
            return 1

        if da_reserva:
            print(f"  gravados ........ {len(aplicar(banco.caminho, registros).gravados)}")
        else:
            _imprimir_gravacao(banco.gravar(registros))
        print(f"[ok] banco com {banco.total()} concursos, até o {banco.ultimo_concurso()}")
        _exportar_json(banco, args)
    return 0 if len(registros) == len(numeros) else 1


def cmd_db_status(args) -> int:
    with _abrir_banco(args) as banco:
        r = banco.resumo()
    print(f"\nBANCO {r['arquivo']}")
    print("=" * 60)
    print(f"  concursos ....... {r['total']}  ({r['concurso_inicial']} a {r['concurso_final']})")
    print(f"  período ......... {r['data_inicial']} a {r['data_final']}")
    print(f"  divergências .... {r['divergencias']} (planilha x Caixa)")
    print("\n  ano   sorteios  concursos        conferidos com a Caixa")
    for a in r["por_ano"]:
        print(f"  {a['ano']}  {a['sorteios']:8d}  {a['primeiro_concurso']}-{a['ultimo_concurso']}"
              f"        {a['conferidos_caixa']}")
    if r["lacunas"]:
        print("\n  faltando: " + ", ".join(
            str(l["de"]) if l["de"] == l["ate"] else f"{l['de']}-{l['ate']}" for l in r["lacunas"]))
    return 0


def cmd_db_sql(args) -> int:
    import sqlite3

    with _abrir_banco(args) as banco:
        try:
            colunas, linhas = banco.consultar(args.consulta)
        except sqlite3.Error as exc:
            print(f"[erro] {exc}", file=sys.stderr)
            return 1
    if not colunas:
        return 0
    larguras = [max(len(str(c)), *(len(str(l[i])) for l in linhas)) if linhas else len(c)
                for i, c in enumerate(colunas)]
    print("  ".join(str(c).ljust(w) for c, w in zip(colunas, larguras)))
    print("  ".join("-" * w for w in larguras))
    for linha in linhas:
        print("  ".join(str(v).ljust(w) for v, w in zip(linha, larguras)))
    print(f"({len(linhas)} linha(s))")
    return 0


def cmd_db_exportar(args) -> int:
    with _abrir_banco(args) as banco:
        destino = banco.exportar_historico_json(args.saida or config.ARQUIVO_HISTORICO)
        print(f"[ok] {banco.total()} sorteios em {destino}")
    return 0


def cmd_pwa_construir(args) -> int:
    from .pwa_construir import main as construir

    argv = ["--saida", args.saida] if args.saida else []
    if args.banco:
        argv += ["--banco", args.banco]
    if args.pyodide_de:
        argv += ["--pyodide-de", args.pyodide_de]
    if args.sem_pyodide:
        argv.append("--sem-pyodide")
    if args.sem_r:
        argv.append("--sem-r")
    return construir(argv)


def cmd_pwa_wasm(args) -> int:
    from .wasm_construir import main as compilar_wasm

    return compilar_wasm(["--wasi-sdk", args.wasi_sdk] if args.wasi_sdk else [])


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

    engine = _motor(args, backend="python")
    nums = [int(n) for n in args.dezenas]
    validacao = engine.validar(nums)
    print(engine.descrever(nums))

    if validacao.ok and args.salvar:
        ok, msg = engine.salvar(nums, origem="cli")
        print(msg)
    return 0 if validacao.ok else 1


def cmd_simulate(args) -> int:

    engine = _motor(args)
    pesos = None
    if getattr(args, "ano", None) is not None:
        from .inferencia import carregar_amostra
        from .inferencia.por_ano import ajuste_gaussiano, anos_disponiveis, pesos_do_ano

        amostra = carregar_amostra(config.ARQUIVO_DB)
        if args.ano not in anos_disponiveis(amostra):
            print(f"sem sorteios de {args.ano} no banco")
            return 1
        pesos = pesos_do_ano(amostra, args.ano)
        aj = ajuste_gaussiano(amostra, args.ano)
        print(f"\nPeso das dezenas: {args.ano} ({aj.concursos} concursos; desvio "
              f"{aj.desvio:.2f} contra {aj.desvio_acaso:.2f} do acaso, p {aj.p_dispersao:.3f})")
    r = engine.simular(args.n, top_k=args.top, seed=args.seed, pesos=pesos,
                       regra_bonus=args.regra_bonus)

    print(f"\nMonte Carlo — backend {r.backend}")
    print(f"  avaliados ... {r.avaliados:,}".replace(",", "."))
    print(f"  aprovados ... {r.aprovados:,}".replace(",", "."))
    print(f"  taxa ........ {r.taxa_aprovacao * 100:.4f}%")
    lo, hi = r.ic95_wilson
    print(f"  IC 95% ...... [{lo*100:.4f}%, {hi*100:.4f}%]  (Wilson)")
    print(f"  tempo ....... {r.segundos:.3f}s\n")
    _imprimir_top(r.top, engine)

    if args.salvar:
        print(f"\n{engine.salvar_lote(r.top, origem='cli-simulate')} jogo(s) salvos.")
    return 0


def _motor(args, backend: str | None = None):
    """Engine com a regra opcional escolhida em --regra (None = só pétreas)."""
    from .engine import MegaSenaEngine

    engine = MegaSenaEngine(caminho_dados=args.dados, backend=backend or args.backend)
    engine.regra_opcional = getattr(args, "regra", None)
    engine.sincronizar_virada()
    return engine


def cmd_regras(args) -> int:
    from .core.rules import REGRAS_OPCIONAIS, REGRAS_PETREAS

    print("\nRegras pétreas (sempre ativas):")
    for n, nome in REGRAS_PETREAS.items():
        print(f"  {n:>2}. {nome}")
    print("\nRegras opcionais (liga no máximo uma):")
    for chave, nome in REGRAS_OPCIONAIS.items():
        uso = "--impares N" if chave == "impares" else f"--regra {chave}"
        print(f"  {nome:<58} {uso}")
    ativa = getattr(args, "regra", None)
    print(f"\nAgora: {ativa or 'nenhuma opcional (só as pétreas)'}\n")
    return 0


def cmd_combine(args) -> int:

    engine = _motor(args)
    pool = sorted({int(n) for n in args.pool})
    if not 6 <= len(pool) <= 20:
        print("[erro] informe de 6 a 20 dezenas.", file=sys.stderr)
        return 1

    r = engine.combinacoes(pool, top_k=args.top, impares=args.impares, primos=args.primos,
                           regra_bonus=args.regra_bonus)
    print(f"\nEnumeração C({len(pool)},6) — backend {r.backend}")
    print(f"  avaliadas ... {r.avaliados:,}".replace(",", "."))
    print(f"  aprovadas ... {r.aprovados:,}".replace(",", "."))
    print(f"  tempo ....... {r.segundos:.3f}s\n")
    _imprimir_top(r.top, engine)

    if args.salvar:
        print(f"\n{engine.salvar_lote(r.top, origem='cli-combine')} jogo(s) salvos.")
    return 0


def cmd_diagnose(args) -> int:

    engine = _motor(args)
    pool = sorted({int(n) for n in args.pool})
    diag = engine.auxiliar(pool, top_k=args.top, impares=args.impares, primos=args.primos,
                           regra_bonus=args.regra_bonus)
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
        engine = _motor(args, backend=nome)
        r = engine.combinacoes(pool, top_k=10, impares=args.impares, primos=args.primos,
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
        engine = _motor(args, backend=nome)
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
# Inferência estatística (roadmap: docs/ROADMAP-INFERENCIA.md)
# ---------------------------------------------------------------------------
def cmd_inferencia_dados(args) -> int:
    import json

    from .inferencia import carregar_amostra, checar_dados

    caminho = args.banco or config.ARQUIVO_DB
    rel = checar_dados(carregar_amostra(caminho, de=args.de, ate=args.ate))
    if args.json:
        print(json.dumps(rel.como_dict(), ensure_ascii=False, indent=2))
        return 0 if rel.pronto else 1

    print(f"\nETAPA 1 — DADOS  ({caminho})")
    print("=" * 60)
    if not rel.total:
        print("  nenhum concurso na amostra.")
        return 1
    print(f"  concursos ........ {rel.total}  ({rel.primeiro_concurso} a {rel.ultimo_concurso})")
    print(f"  período .......... {rel.primeira_data} a {rel.ultima_data}")
    print(f"  faltando ......... {rel.concursos_faltando}"
          + (" (" + ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in rel.lacunas[:10])
             + (" ..." if len(rel.lacunas) > 10 else "") + ")" if rel.lacunas else ""))
    print(f"  inválidos ........ {len(rel.invalidos)}")
    print(f"  datas fora de ordem {len(rel.datas_fora_de_ordem)}")
    print(f"  resultados iguais  {len(rel.resultados_repetidos)}")
    print(f"  mínimo p/ testes . {rel.minimo_necessario} concursos")
    for aviso in rel.avisos:
        print(f"  [aviso] {aviso}")
    print(f"\n  {'PRONTO' if rel.pronto else 'NÃO PRONTO'} para a Etapa 2 (testes de aleatoriedade).")
    return 0 if rel.pronto else 1


def cmd_inferencia_testes(args) -> int:
    import json

    from .inferencia import bateria, carregar_amostra, checar_dados

    caminho = args.banco or config.ARQUIVO_DB
    amostra = carregar_amostra(caminho, de=args.de, ate=args.ate)
    rel = checar_dados(amostra)
    if not rel.pronto:
        print("[erro] a amostra não está pronta; rode `python run.py inferencia dados`.",
              file=sys.stderr)
        return 1
    resultados = bateria(amostra, args.teste or None)

    if args.json:
        print(json.dumps({
            "amostra": {"total": rel.total, "de": rel.primeiro_concurso, "ate": rel.ultimo_concurso,
                        "periodo": [rel.primeira_data, rel.ultima_data]},
            "alfa": args.alfa,
            "testes": [r.como_dict() | {"rejeita_h0": r.rejeita(args.alfa)} for r in resultados],
        }, ensure_ascii=False, indent=2, default=float))
        return 0

    print(f"\nETAPA 2 — TESTES DE ALEATORIEDADE  ({rel.total} concursos, "
          f"{rel.primeiro_concurso} a {rel.ultimo_concurso})")
    print("=" * 78)
    print(f"  {'teste':<34}{'estatística':>12}{'p':>9}{'p Holm':>9}   decisão (α={args.alfa:g})")
    for r in resultados:
        ph = "-" if r.p_holm is None else f"{r.p_holm:.4f}"
        decisao = "REJEITA H0" if r.rejeita(args.alfa) else "não rejeita"
        print(f"  {r.nome:<34}{r.estatistica:>12.3f}{r.p_valor:>9.4f}{ph:>9}   {decisao}")
    print()
    for r in resultados:
        if r.resumo:
            print(f"  • {r.nome}: {r.resumo}")
    print("\n  p Holm = p-valor corrigido por fazer vários testes ao mesmo tempo.")
    print("  Rejeitar H0 é sinal para investigar (dados, período, equipamento),")
    print("  não uma previsão: a Etapa 4 mede se algum desvio rende acertos.")
    return 0


def cmd_inferencia_montecarlo(args) -> int:
    import json

    from .inferencia import (bootstrap_padrao, carregar_amostra, checar_dados,
                             intervalos_por_dezena, monte_carlo)

    caminho = args.banco or config.ARQUIVO_DB
    amostra = carregar_amostra(caminho, de=args.de, ate=args.ate)
    rel = checar_dados(amostra)
    if not rel.pronto:
        print("[erro] a amostra não está pronta; rode `python run.py inferencia dados`.",
              file=sys.stderr)
        return 1

    def progresso(i: int, total: int) -> None:
        if not args.json:
            print(f"\r  simulando históricos honestos: {i}/{total}", end="", file=sys.stderr,
                  flush=True)

    resultados = monte_carlo(amostra, args.teste or None, b=args.b, seed=args.seed,
                             progresso=progresso)
    if not args.json:
        print(file=sys.stderr)
    intervalos = intervalos_por_dezena(amostra)
    fora = [i for i in intervalos if not i.contem_acaso]
    boot = [] if args.sem_bootstrap else bootstrap_padrao(amostra, b=args.b, seed=args.seed)

    if args.json:
        print(json.dumps({
            "amostra": {"total": rel.total, "de": rel.primeiro_concurso,
                        "ate": rel.ultimo_concurso},
            "simulacoes": args.b, "seed": args.seed,
            "testes": [r.como_dict() | {"rejeita_h0": r.rejeita(args.alfa)} for r in resultados],
            "intervalos_por_dezena": [i.como_dict() for i in intervalos],
            "bootstrap": [r.como_dict() for r in boot],
        }, ensure_ascii=False, indent=2, default=float))
        return 0

    print(f"\nETAPA 3 — MONTE CARLO  ({rel.total} concursos, {rel.primeiro_concurso} a "
          f"{rel.ultimo_concurso}; {args.b} históricos simulados, seed {args.seed})")
    print("=" * 86)
    print(f"  {'teste':<34}{'p aprox.':>10}{'p MC':>9}{'IC 95% do p MC':>20}{'p MC Holm':>11}  decisão")
    for r in resultados:
        ic = f"[{r.ic_p_mc[0]:.4f}, {r.ic_p_mc[1]:.4f}]"
        decisao = "REJEITA H0" if r.rejeita(args.alfa) else "não rejeita"
        print(f"  {r.teste.nome:<34}{r.teste.p_valor:>10.4f}{r.p_mc:>9.4f}{ic:>20}"
              f"{r.p_mc_holm:>11.4f}  {decisao}")
    print("\n  p MC = fração de históricos honestos tão extremos quanto o real.")
    print("  Se p aprox. e p MC concordam, a aproximação clássica é confiável.")

    print("\n  INTERVALOS POR DEZENA (Clopper-Pearson, 95% conjunto com Bonferroni)")
    print("  sob H0 cada dezena sai em 10% dos concursos.")
    if fora:
        for i in fora:
            print(f"   dezena {i.dezena:02d}: {i.vezes}x, taxa {100 * i.taxa:.2f}% — IC "
                  f"[{100 * i.clopper_pearson[0]:.2f}%, {100 * i.clopper_pearson[1]:.2f}%] não contém 10%")
    else:
        print("   todas as 60 dezenas têm 10% dentro do intervalo.")

    if boot:
        print(f"\n  BOOTSTRAP ({args.b} reamostragens, IC 95% percentil)")
        for r in boot:
            marca = "contém" if r.contem_h0 else "NÃO contém"
            print(f"   {r.nome:<34} {r.observado:9.4f}  IC [{r.ic[0]:.4f}, {r.ic[1]:.4f}]"
                  f"  {marca} o acaso ({r.valor_h0:.4f})")
    return 0


def cmd_inferencia_estrategias(args) -> int:
    import json

    from .inferencia import backtest, carregar_amostra, checar_dados
    from .inferencia.estrategias import FAIXAS, PMF_ACERTOS

    caminho = args.banco or config.ARQUIVO_DB
    amostra = carregar_amostra(caminho, de=args.de, ate=args.ate)
    rel = checar_dados(amostra)
    if not rel.pronto:
        print("[erro] a amostra não está pronta; rode `python run.py inferencia dados`.",
              file=sys.stderr)
        return 1
    resultados = backtest(amostra, args.estrategia or None, inicio=args.inicio,
                          janela=args.janela, b=args.b, seed=args.seed)
    primeiro = int(amostra.concursos[args.inicio])

    if args.json:
        print(json.dumps({
            "amostra": {"total": rel.total, "testados_de": primeiro,
                        "testados_ate": rel.ultimo_concurso},
            "inicio": args.inicio, "janela": args.janela, "simulacoes": args.b, "seed": args.seed,
            "estrategias": [r.como_dict() | {"supera_acaso": r.supera_acaso(args.alfa)}
                            for r in resultados],
        }, ensure_ascii=False, indent=2, default=float))
        return 0

    r0 = resultados[0]
    print(f"\nETAPA 4 — ESTRATÉGIA × ACASO  (concursos {primeiro} a {rel.ultimo_concurso}: "
          f"{r0.jogos} jogos por estratégia; janela recente = {args.janela})")
    print("=" * 92)
    print(f"  acaso: {r0.esperado:.0f} acertos esperados (0,6 por jogo); "
          f"{args.b} carteiras aleatórias simuladas")
    print(f"\n  {'estratégia':<40}{'acertos':>8}{'média':>8}{'p exato':>9}{'p MC':>8}"
          f"{'p Holm':>8}  supera o acaso?")
    for r in resultados:
        print(f"  {r.descricao:<40}{r.acertos:>8}{r.media:>8.4f}{r.p_exato:>9.4f}{r.p_mc:>8.4f}"
              f"{r.p_holm:>8.4f}  {'SIM' if r.supera_acaso(args.alfa) else 'não'}")
    print("\n  prêmios (quadra/quina/sena) contra o esperado ao acaso:")
    for r in resultados:
        partes = [f"{nome} {r.distribuicao[k]} (esp. {PMF_ACERTOS[k] * r.jogos:.2f})"
                  for k, nome in FAIXAS.items()]
        print(f"   {r.codigo:<18} " + "  ".join(partes))
    piores = [r for r in resultados if r.p_inferior < args.alfa]
    if piores:
        print("\n  acertaram MENOS que o acaso (p inferior < α, sem correção): "
              + ", ".join(f"{r.codigo} ({r.p_inferior:.4f})" for r in piores))
    print("\n  p exato = chance de uma carteira aleatória acertar tanto ou mais (convolução")
    print("  da hipergeométrica); p MC = o mesmo por simulação. Holm corrige por testar")
    print("  várias estratégias. Mudar janela/início até achar p pequeno é p-hacking.")
    return 0


def cmd_inferencia_qmaternion(args) -> int:
    import json

    from .inferencia import carregar_amostra, checar_dados
    from .inferencia import qmaternion as qm
    from .inferencia.montecarlo import monte_carlo

    if args.adivinhar:
        try:
            n = qm.adivinhar(args.adivinhar)
        except ValueError as exc:
            print(f"[erro] {exc}", file=sys.stderr)
            return 1
        marcados = ", ".join(f"X{c}" for c in sorted(set(args.adivinhar)))
        print(f"cartões {marcados} -> dezena {n:02d}  (soma dos menores números de cada cartão)")
        return 0

    if args.cartoes:
        print("\nCARTÕES DO QMATERNION  (Q = 32·X1 + 1·X2 + 16·X3 + 2·X4 + 8·X5 + 4·X6)")
        for i, c in qm.cartoes().items():
            print(f"  X{i} (peso {qm.PESOS[i - 1]:>2}, {len(c)} dezenas): "
                  + " ".join(f"{d:02d}" for d in c))
        print(f"\n  reconstrução de 1..60 nas bases binária e de Walsh-Hadamard: "
              f"{qm.verificar_reconstrucao()} erro(s)")
        return 0

    caminho = args.banco or config.ARQUIVO_DB
    amostra = carregar_amostra(caminho, de=args.de, ate=args.ate)
    rel = checar_dados(amostra)
    if not rel.pronto:
        print("[erro] a amostra não está pronta; rode `python run.py inferencia dados`.",
              file=sys.stderr)
        return 1
    exatos = qm.bateria_qmaternion(amostra)
    mc = monte_carlo(amostra, b=args.b, seed=args.seed, catalogo=qm.TESTES_QMATERNION)
    p_mc = {r.teste.codigo: r for r in mc}

    if args.json:
        print(json.dumps({
            "amostra": {"total": rel.total, "de": rel.primeiro_concurso,
                        "ate": rel.ultimo_concurso},
            "simulacoes": args.b, "seed": args.seed,
            "tamanho_cartoes": qm.tamanho_cartoes(),
            "testes": [r.como_dict() | {"p_mc": p_mc[r.codigo].p_mc,
                                        "p_mc_holm": p_mc[r.codigo].p_mc_holm,
                                        "rejeita_h0": r.rejeita(args.alfa)} for r in exatos],
        }, ensure_ascii=False, indent=2, default=float))
        return 0

    print(f"\nETAPA 5 — QMATERNION × ACASO  ({rel.total} concursos, {rel.primeiro_concurso} a "
          f"{rel.ultimo_concurso}; {args.b} históricos simulados)")
    print("=" * 88)
    print("  Q é uma bijeção (Q = n): os bits de uma dezena repetem o teste de frequência e")
    print("  'Q do concurso' é a soma. O novo aqui é cada cartão como grupo:")
    print(f"\n  {'teste':<44}{'p exato':>9}{'p MC':>9}{'p Holm':>9}  decisão (α={args.alfa:g})")
    for r in exatos:
        decisao = "REJEITA H0" if r.rejeita(args.alfa) else "não rejeita"
        print(f"  {r.nome:<44}{r.p_valor:>9.4f}{p_mc[r.codigo].p_mc:>9.4f}{r.p_holm:>9.4f}  {decisao}")
    print()
    for r in exatos:
        print(f"  • {r.nome}: {r.resumo}")
    print("\n  X2 = ímpares: a contagem dele é o mesmo teste de pares da Etapa 2.")
    return 0


def cmd_roleta(args) -> int:
    import random

    from . import roleta

    try:
        dist = roleta.distribuicao(args.lados, args.faces, args.fora)
    except ValueError as exc:
        print(f"[erro] {exc}", file=sys.stderr)
        return 1
    if args.tabela:
        from .db import ler_tabela_bin

        tabela = ler_tabela_bin(args.banco or config.ARQUIVO_DB)
        fonte = "banco (qmaternion_bin)"
        if tabela is None:
            tabela, fonte = roleta.tabela_bin(), "calculada (o banco ainda não tem a tabela)"
        print(f"\nTABELA BIN DO QMATERNION  (ordem X1..X6 = pesos 32 1 16 2 8 4; fonte: {fonte})")
        for linha in tabela:
            extra = "" if linha["valida"] else f"  fantasma -> troca para {linha['troca_para']:02d}"
            print(f"  {linha['valor']:02d}  {linha['bin']}  ({linha['cartoes']} cartões){extra}")
        return 0
    rng = random.Random(args.seed)
    print(f"\nROLETA QMATERNION  ({args.lados} lados, peso em {args.faces} das faces, "
          f"fora da faixa: {args.fora})")
    print("  Q = 32·X1 + 1·X2 + 16·X3 + 2·X4 + 8·X5 + 4·X6")
    if args.jogo and args.regras:
        from .core.rules import RULESET_PETREAS, validar

        r = roleta.sortear_jogo_valido(rng, lambda j: validar(j, RULESET_PETREAS),
                                       args.lados, args.faces, args.fora)
        print("  jogo com as regras pétreas da cartela (gira de novo só as que interferem):")
        for i, rod in enumerate(r["rodadas"], 1):
            dez = " ".join(f"{d:02d}" for d in rod["jogo"])
            if rod["ok"]:
                print(f"    rodada {i}: {dez}  aprovado")
            else:
                culp = " ".join(f"{d:02d}" for d in rod["interferem"])
                print(f"    rodada {i}: {dez}  reprovado ({rod['motivo']})  girar de novo: {culp}")
        print("  jogo: " + " ".join(f"{d:02d}" for d in r["jogo"]))
    elif args.jogo:
        jogo = roleta.sortear_jogo(rng, 6, args.lados, args.faces, args.fora)
        print("  jogo: " + " ".join(f"{d:02d}" for d in jogo))
    for _ in range(args.giros):
        g = roleta.girar(rng, args.lados, args.faces)
        d = roleta.resolver(g["total"], args.fora)
        soma = " + ".join(str(v) for v in g["visiveis"].values() if v) or "0"
        saida = f"{d:02d}" if d is not None else "gira de novo"
        print(f"  giro: {soma} = {g['total']:>2}  ->  {saida}")
    mx = max(dist, key=dist.get)
    mn = min(dist, key=dist.get)
    print(f"\n  chance exata: {'uniforme, 1/60 cada' if roleta.uniforme(args.lados, args.faces, args.fora) else 'VICIADA'}"
          f"  (maior {mx:02d} = {float(dist[mx]):.4%}, menor {mn:02d} = {float(dist[mn]):.4%})")
    return 0


def cmd_inferencia_bayes(args) -> int:
    import json

    from .inferencia import carregar_amostra, checar_dados
    from .inferencia.bayes import resumo_bayes

    caminho = args.banco or config.ARQUIVO_DB
    amostra = carregar_amostra(caminho, de=args.de, ate=args.ate)
    if not checar_dados(amostra).pronto:
        print("[erro] a amostra não está pronta; rode `python run.py inferencia dados`.",
              file=sys.stderr)
        return 1
    try:
        r = resumo_bayes(amostra, seed=args.seed, impares=args.impares, primos=args.primos,
                         preditiva=args.preditiva)
    except ValueError as exc:
        print(f"[erro] {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0

    p = r["posteriori"]
    d = p["destaque"]
    pct = lambda v: f"{100 * v:.3f}%"  # noqa: E731
    print(f"\nBAYES COM MCMC  ({p['concursos']} concursos, seed {r['seed']})")
    print(f"  dezena {d['dezena']}: {d['vezes']} vezes, 1/60 = {pct(1 / 60)}")
    print(f"    priori fixa Dir(1):   {pct(d['ic_fixa'][0])} – {pct(d['ic_fixa'][1])}  "
          f"{'inclui' if d['contem_fixa'] else 'NÃO inclui'} 1/60")
    print(f"    priori hierárquica:   {pct(d['ic_hier'][0])} – {pct(d['ic_hier'][1])}  "
          f"{'inclui' if d['contem_hier'] else 'NÃO inclui'} 1/60")
    pr = p.get("preditiva")
    if pr:
        print(f"  fora do intervalo (fixa): {p['fora_fixa']}  — acaso: {pr['fora_media_acaso']:.1f} "
              f"(p = {pr['p_fora']:.4f}); menor contagem {pr['menor_contagem']} (p = {pr['p_menor']:.4f})")
    print("  diagnósticos:")
    for g in p["diagnosticos"]:
        print(f"    {g['nome']:<26} R̂ = {g['r_hat']:.3f}  ESS = {g['ess']:>7.0f}")
    print("\n  fator de Bayes honesto × viciado (log10 BF01; > 0 favorece o honesto):")
    for b in r["fator_bayes"]["fixos"]:
        rotulo = f"Dir(α = {b['alfa']:g}):"
        print(f"    {rotulo:<20} {b['log10_bf01']:>8.2f}  {b['leitura']}")
    h = r["fator_bayes"]["hierarquico"]
    print(f"    {'κ desconhecido:':<20} {h['log10_bf01']:>8.2f}  {h['leitura']}")
    j = r["jogos"]
    mc, rej = j["mcmc"], j["rejeicao"]
    print(f"\n  jogos por MCMC: aceitação {100 * mc['aceitacao']:.1f}%, "
          f"{mc['jogos_distintos']} distintos; ≈ {rej['jogos_validos_estimados']:,.0f} jogos válidos")
    print(f"  distância MCMC × rejeição nos padrões: {100 * j['distancia_padroes']:.1f}%")
    for jogo in mc["jogos_finais"]:
        print("    " + " ".join(f"{n:02d}" for n in jogo))
    return 0


def cmd_inferencia_markov(args) -> int:
    import json

    from .inferencia import carregar_amostra, checar_dados
    from .inferencia.markov import resumo_markov

    if args.b < 1:
        print("[erro] simulacoes deve ser pelo menos 1", file=sys.stderr)
        return 1
    amostra = carregar_amostra(args.banco or config.ARQUIVO_DB, de=args.de, ate=args.ate)
    if not checar_dados(amostra).pronto:
        print("[erro] a amostra não está pronta; rode `python run.py inferencia dados`.",
              file=sys.stderr)
        return 1
    try:
        r = resumo_markov(amostra, inicio=args.inicio, b=args.b, seed=args.seed)
    except ValueError as exc:
        print(f"[erro] {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0

    jogo = lambda g: " ".join(f"{n:02d}" for n in g)  # noqa: E731
    print(f"\nFÓRMULA MÉDIA DE MARKOV  (concursos {r['primeiro_concurso']} a {r['ultimo_concurso']})")
    print("  próxima[i] = média[i] + φ[i] × (atual[i] − média[i])")
    print(f"\n  {'dezena':<8}{'média':>8}{'acaso':>8}{'φ':>9}   IC 95% de φ")
    for f in r["formula"]:
        print(f"  {f['posicao']}ª{'':<6}{f['media']:>8.2f}{f['media_teorica']:>8.2f}{f['phi']:>+9.4f}"
              f"   {f['ic95_phi'][0]:+.4f} a {f['ic95_phi'][1]:+.4f}")
    d = r["dependencia"]
    print(f"\n  existe memória? (contra {d['embaralhamentos']} embaralhamentos da ordem)")
    print(f"    fórmula por posição:  p = {d['memoria']['p_mc']:.4f}  (Holm {d['memoria']['p_holm']:.4f})")
    print(f"    matriz 60×60:         p = {d['matriz']['p_mc']:.4f}  (Holm {d['matriz']['p_holm']:.4f})")
    v = r["validacao"]
    print(f"\n  validação em {v['jogos']} concursos, desde o {v['primeiro_concurso']}, só com o passado")
    print(f"  {'modelo':<34}{'distância':>10}{'perto':>8}{'acertos/jogo':>14}{'p Holm':>9}")
    for m in v["modelos"]:
        print(f"  {m['nome']:<34}{m['distancia']:>10.3f}{m['perto']:>8.2f}"
              f"{m['media_acertos']:>14.4f}{m['p_holm']:>9.4f}")
    a = v["acaso"]
    print(f"  {'Jogo aleatório (esperado)':<34}{a['distancia']:>10.3f}{a['perto']:>8.2f}"
          f"{a['media_acertos']:>14.4f}")
    print(f"  distância: erro médio por dezena; perto: dezenas (de 6) a até {v['perto']} do resultado")
    g = v["ganho_memoria"]
    print(f"  Markov − padrão fixo: {g['distancia']:+.4f} (IC 95% {g['ic95'][0]:+.4f} a {g['ic95'][1]:+.4f})")
    p = r["proximo"]
    print(f"\n  concurso {p['concurso']} pela fórmula: {jogo(p['jogo'])}   pela matriz: {jogo(p['jogo_matriz'])}")
    print("  (a chance é a de qualquer jogo: 1 em 50.063.860)")
    return 0


def cmd_inferencia_padroes(args) -> int:
    import json

    from .engine import MegaSenaEngine
    from .inferencia import carregar_amostra, checar_dados
    from .inferencia.padroes import resumo_padroes

    if args.b < 99:
        print("[erro] simulacoes deve ser pelo menos 99", file=sys.stderr)
        return 1
    banco = args.banco or config.ARQUIVO_DB
    amostra = carregar_amostra(banco, de=args.de, ate=args.ate)
    if not checar_dados(amostra).pronto:
        print("[erro] a amostra não está pronta; rode `python run.py inferencia dados`.",
              file=sys.stderr)
        return 1
    engine = MegaSenaEngine(caminho_dados=args.dados, backend="python")
    engine.sincronizar_frequencia(banco)
    engine.sincronizar_virada(banco)
    r = resumo_padroes(amostra, banco, engine.ruleset, b=args.b, seed=args.seed)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0

    s = r["sorteios"]
    print(f"\n1. OS SORTEIOS TÊM PADRÃO?  ({s['concursos']} concursos, {s['simulacoes']} históricos simulados)")
    print(f"  {'característica':<34}{'p':>8}{'p corrigido':>13}   {'veredito':<13}maior desvio")
    for x in s["padroes"]:
        d = x["maiores_desvios"][0]
        print(f"  {x['nome']:<34}{x['p']:>8.4f}{x['p_familia']:>13.4f}   {x['veredito']:<13}"
              f"{d['valor']}: {d['vezes']} (acaso {d['esperado']:.0f})")

    g = r["regras"]
    if g is None:
        print(f"\n2. A REGRA MUDA O PRÊMIO?  Sem dados: só {r['concursos_com_premio']} concursos com preço e rateio.")
    else:
        dezenas = lambda ns: " ".join(f"{n:02d}" for n in ns)  # noqa: E731
        print(f"\n2. A REGRA MUDA O PRÊMIO?  ({g['concursos']} concursos, {g['primeiro']} a {g['ultimo']})")
        print(f"  mais procuradas pelos apostadores:  {dezenas(g['mais_procuradas'])}")
        print(f"  menos procuradas:                   {dezenas(g['menos_procuradas'])}")
        for titulo, chave in (("regras candidatas", "candidatas"), ("regras atuais", "atuais")):
            print(f"\n  {titulo:<42}{'corta':>7}{'quina':>8}   {'IC 95%':<16}{'p Holm':>8}{'cent./R$':>10}  veredito")
            for x in g[chave]:
                e = x["efeito"]
                faixa = "" if e is None else f"{e['ic95'][0] - 1:+.0%} a {e['ic95'][1] - 1:+.0%}"
                medida = " " * 45 if e is None else (
                    f"{e['premio_quina'] - 1:>+8.0%}   {faixa:<16}"
                    f"{e['p_holm']:>8.4f}{e['centavos_por_real']:>+10.2f}")
                print(f"  {x['nome']:<42}{x['corta']:>7.1%}{medida}  {x['veredito']}")
        print("  quina: prêmio nos sorteios que passam na regra contra os que não passam")
        print("  cent./R$: centavos a mais por real, em quina e quadra, contra um jogo ao acaso")

    print("\n3. PARA DECIDIR")
    for titulo, chave in (("Decidir", "decidir"), ("Observar", "observar"), ("Descartar", "descartar")):
        print(f"  {titulo}:")
        for linha in r["decisoes"][chave] or ["nada"]:
            print(f"    - {linha}")
    print("\n  Nenhuma regra muda a chance de acertar: todo jogo tem 1 em 50.063.860.")
    return 0


def cmd_inferencia_hipoteses(args) -> int:
    from .inferencia import HIPOTESES, valores_esperados

    if args.n is None:
        from .inferencia import carregar_amostra

        try:
            n = len(carregar_amostra(args.banco or config.ARQUIVO_DB))
        except FileNotFoundError:
            n = 1000
    else:
        n = args.n
    esp = valores_esperados(n)

    print("\nHIPÓTESE NULA GERAL (H0): cada concurso sorteia 6 dezenas distintas de 1..60,")
    print("todas as combinações com a mesma chance e sem depender dos concursos anteriores.\n")
    for h in HIPOTESES:
        print(f"[etapa {h.etapa}] {h.nome}  ({h.codigo})")
        print(f"   H0: {h.h0}")
        print(f"   H1: {h.h1}")
        print(f"   estatística: {h.estatistica}")
        print(f"   sob H0: {h.distribuicao_nula}  — método: {h.metodo}\n")

    print(f"O QUE O ACASO PREVÊ PARA {n} CONCURSOS")
    print(f"  frequência por dezena .. {esp['frequencia_por_dezena']:.1f} ± {esp['desvio_frequencia']:.1f}")
    print(f"  soma das dezenas ....... {esp['soma_media']:.0f} ± {esp['soma_desvio']:.2f}")
    print(f"  intervalo médio ........ {esp['intervalo_medio']:.0f} concursos")
    print(f"  repetidas do anterior .. {esp['repeticao_media']:.2f} por concurso")
    print(f"  com dezenas seguidas ... {esp['prob_consecutivos']*100:.1f}% dos concursos")
    print("  pares   0..6: " + " ".join(f"{p*100:5.1f}%" for p in esp["pares"]))
    print("  primos  0..6: " + " ".join(f"{p*100:5.1f}%" for p in esp["primos"]))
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
    p.add_argument("--regra", choices=["virada", "12m", "freq", "colunas", "score"],
                   default=None,
                   help="liga UMA regra opcional além das pétreas (para ímpares, "
                        "use --impares N em combine/diagnose/benchmark)")

    sub = p.add_subparsers(dest="comando")

    w = sub.add_parser("web", help="front-end no navegador (padrão)")
    w.add_argument("--host", default=config.WEB_HOST)
    w.add_argument("--porta", type=int, default=config.WEB_PORT)
    w.add_argument("--sem-navegador", action="store_true", help="não abre o navegador")
    w.set_defaults(func=cmd_web)

    sub.add_parser("gui", help="interface Tkinter (desktop)").set_defaults(func=cmd_gui)
    sub.add_parser("doctor", help="mostra o status da toolchain").set_defaults(func=cmd_doctor)
    sub.add_parser("probs", help="tabela de probabilidades exatas").set_defaults(func=cmd_probs)

    ro = sub.add_parser("roleta", help="Roleta Qmaternion: polígonos sobrepostos (cartões X1-X6)")
    ro.add_argument("--giros", type=int, default=1, help="quantos giros mostrar (padrão 1)")
    ro.add_argument("--jogo", action="store_true", help="sorteia um jogo de 6 dezenas na roleta")
    ro.add_argument("--regras", action="store_true",
                    help="com --jogo: aplica as regras pétreas e gira de novo as dezenas que interferem")
    ro.add_argument("--lados", type=int, default=6, help="lados do polígono: 4, 6, 8, 10 ou 12")
    ro.add_argument("--faces", choices=("metade", "uma"), default="metade",
                    help="peso em metade das faces (honesta) ou em uma só")
    ro.add_argument("--fora", choices=("girar", "trocar"), default="girar",
                    help="0 e 61-63: girar de novo ou trocar (0->1, 61->2, 62->3, 63->4)")
    ro.add_argument("--seed", type=int, default=None)
    ro.add_argument("--tabela", action="store_true",
                    help="mostra a tabela BIN (0 a 63) gravada no banco")
    ro.add_argument("--banco", default=None, help="caminho do banco SQLite")
    ro.set_defaults(func=cmd_roleta)

    i = sub.add_parser("importar", help="importa sorteios de uma planilha .xlsx")
    i.add_argument("arquivo", nargs="?", help="caminho do .xlsx (padrão: primeiro de data/planilhas)")
    i.add_argument("--abas", nargs="+", help="limita a estas abas")
    i.add_argument("--saida", help=f"destino do histórico (padrão: {config.ARQUIVO_HISTORICO})")
    i.set_defaults(func=cmd_importar)

    dbp = sub.add_parser("db", help="banco SQL (SQLite) dos sorteios oficiais")
    dbp.add_argument("--banco", help=f"arquivo SQLite (padrão: {config.ARQUIVO_DB})")
    dbs = dbp.add_subparsers(dest="acao_db", required=True)

    di = dbs.add_parser("importar", help="planilhas .xlsx/.xlsm/.csv -> banco")
    di.add_argument("arquivos", nargs="*",
                    help="arquivos ou pastas (padrão: tudo em data/planilhas)")
    di.add_argument("--abas", nargs="+", help="limita a estas abas")
    di.add_argument("--sem-json", action="store_true", help="não regera historico_oficial.json")
    di.set_defaults(func=cmd_db_importar)

    da = dbs.add_parser("atualizar", help="baixa da API da Caixa os concursos que faltam")
    da.add_argument("--desde", type=int, help="primeiro concurso a considerar")
    da.add_argument("--ate", type=int, help="último concurso a baixar")
    da.add_argument("--conferir", action="store_true",
                    help="também rebaixa os concursos que vieram só da planilha")
    da.add_argument("--sem-json", action="store_true", help="não regera historico_oficial.json")
    da.set_defaults(func=cmd_db_atualizar)

    dbs.add_parser("status", help="resumo do banco").set_defaults(func=cmd_db_status)

    dq = dbs.add_parser("sql", help="executa uma consulta SELECT (somente leitura)")
    dq.add_argument("consulta")
    dq.set_defaults(func=cmd_db_sql)

    de = dbs.add_parser("exportar", help="banco -> historico_oficial.json")
    de.add_argument("--saida")
    de.set_defaults(func=cmd_db_exportar)

    pw = sub.add_parser("pwa", help="app do celular como site estático (Cloudflare Pages)")
    pws = pw.add_subparsers(dest="pwa_comando", required=True)
    pc = pws.add_parser("construir", help="monta dist-pwa/ com as telas, o banco e o Pyodide")
    pc.add_argument("--saida", help="pasta do site (padrão: dist-pwa/)")
    pc.add_argument("--banco", help="banco de concursos (padrão: data/megasena.db)")
    pc.add_argument("--pyodide-de", help="pasta com o Pyodide já baixado")
    pc.add_argument("--sem-pyodide", action="store_true", help="só as telas, sem o motor")
    pc.add_argument("--sem-r", action="store_true", help="sem o R para o navegador (webR)")
    pc.set_defaults(func=cmd_pwa_construir)
    pwz = pws.add_parser("wasm", help="compila o kernel C++ para WebAssembly (motor C++ do celular)")
    pwz.add_argument("--wasi-sdk", help="pasta de um wasi-sdk já instalado (padrão: baixa)")
    pwz.set_defaults(func=cmd_pwa_wasm)

    b = sub.add_parser("build", help="compila o kernel C++")
    b.add_argument("--force", action="store_true", help="recompila mesmo se atualizado")
    b.set_defaults(func=cmd_build)

    rg = sub.add_parser("regras", help="lista as regras pétreas e as opcionais")
    rg.set_defaults(func=cmd_regras)

    v = sub.add_parser("validate", help="valida um jogo de 6 dezenas")
    v.add_argument("dezenas", nargs=6, type=int)
    v.add_argument("--salvar", action="store_true")
    v.set_defaults(func=cmd_validate)

    s = sub.add_parser("simulate", help="Monte Carlo de N jogos")
    s.add_argument("-n", type=int, default=100_000)
    s.add_argument("--top", type=int, default=10)
    s.add_argument("--seed", type=int, default=42)
    s.add_argument("--ano", type=int, default=None,
                   help="sorteia com o peso das frequências deste ano (validado: não supera o acaso)")
    s.add_argument("--salvar", action="store_true")
    s.add_argument("--regra-bonus", action="store_true",
                   help="regra bônus: cada jogo leva exatamente 1 dezena que nunca saiu na Virada")
    s.set_defaults(func=cmd_simulate)

    c = sub.add_parser("combine", help="enumera combinações de um pool")
    c.add_argument("pool", nargs="+", type=int)
    c.add_argument("--top", type=int, default=15)
    c.add_argument("--impares", type=int, choices=range(4), default=None,
                   help="exige exatamente N dezenas ímpares (primos ímpares contam)")
    c.add_argument("--primos", type=int, choices=range(4), default=None,
                   help="exige exatamente N primos")
    c.add_argument("--salvar", action="store_true")
    c.add_argument("--regra-bonus", action="store_true",
                   help="regra bônus: cada jogo leva exatamente 1 dezena que nunca saiu na Virada")
    c.set_defaults(func=cmd_combine)

    d = sub.add_parser("diagnose", help="explica por que um pool não gera jogos")
    d.add_argument("pool", nargs="+", type=int)
    d.add_argument("--top", type=int, default=10)
    d.add_argument("--impares", type=int, choices=range(4), default=None)
    d.add_argument("--primos", type=int, choices=range(4), default=None)
    d.add_argument("--regra-bonus", action="store_true",
                   help="regra bônus: cada jogo leva exatamente 1 dezena que nunca saiu na Virada")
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
    bm.add_argument("--impares", type=int, choices=range(4), default=3)
    bm.add_argument("--primos", type=int, choices=range(4), default=None,
                    help="exige exatamente N primos")
    bm.set_defaults(func=cmd_benchmark)

    inf = sub.add_parser("inferencia", help="inferência estatística contra o acaso (roadmap)")
    infs = inf.add_subparsers(dest="etapa", required=True)

    idd = infs.add_parser("dados", help="etapa 1: confere se os concursos estão prontos")
    idd.add_argument("--banco", help=f"arquivo SQLite (padrão: {config.ARQUIVO_DB})")
    idd.add_argument("--de", type=int, help="primeiro concurso da amostra")
    idd.add_argument("--ate", type=int, help="último concurso da amostra")
    idd.add_argument("--json", action="store_true", help="saída em JSON")
    idd.set_defaults(func=cmd_inferencia_dados)

    ih = infs.add_parser("hipoteses", help="etapa 1: hipóteses e o que o acaso prevê")
    ih.add_argument("--banco", help=f"arquivo SQLite (padrão: {config.ARQUIVO_DB})")
    ih.add_argument("-n", type=int, help="tamanho da amostra (padrão: concursos no banco)")
    ih.set_defaults(func=cmd_inferencia_hipoteses)

    it = infs.add_parser("testes", help="etapa 2: testes de aleatoriedade (com correção de Holm)")
    it.add_argument("--banco", help=f"arquivo SQLite (padrão: {config.ARQUIVO_DB})")
    it.add_argument("--de", type=int, help="primeiro concurso da amostra")
    it.add_argument("--ate", type=int, help="último concurso da amostra")
    it.add_argument("--teste", action="append",
                    choices=["frequencia", "pares", "primos", "soma", "atrasos",
                             "repeticao", "sequencias", "consecutivos"],
                    help="roda só este teste (pode repetir)")
    it.add_argument("--alfa", type=float, default=0.05, help="nível de significância")
    it.add_argument("--json", action="store_true", help="saída em JSON")
    it.set_defaults(func=cmd_inferencia_testes)

    imc = infs.add_parser("montecarlo",
                          help="etapa 3: p-valores por Monte Carlo, IC por dezena e bootstrap")
    imc.add_argument("--banco", help=f"arquivo SQLite (padrão: {config.ARQUIVO_DB})")
    imc.add_argument("--de", type=int, help="primeiro concurso da amostra")
    imc.add_argument("--ate", type=int, help="último concurso da amostra")
    imc.add_argument("-b", "--simulacoes", dest="b", type=int, default=2000,
                     help="históricos simulados (padrão: 2000)")
    imc.add_argument("--seed", type=int, default=42, help="semente (reprodutível)")
    imc.add_argument("--teste", action="append",
                     choices=["frequencia", "pares", "primos", "soma", "atrasos",
                              "repeticao", "sequencias", "consecutivos"],
                     help="simula só este teste (pode repetir)")
    imc.add_argument("--alfa", type=float, default=0.05, help="nível de significância")
    imc.add_argument("--sem-bootstrap", action="store_true", help="pula o bootstrap")
    imc.add_argument("--json", action="store_true", help="saída em JSON")
    imc.set_defaults(func=cmd_inferencia_montecarlo)

    ie = infs.add_parser("estrategias", help="etapa 4: backtest de estratégias contra o acaso")
    ie.add_argument("--banco", help=f"arquivo SQLite (padrão: {config.ARQUIVO_DB})")
    ie.add_argument("--de", type=int, help="primeiro concurso da amostra")
    ie.add_argument("--ate", type=int, help="último concurso da amostra")
    ie.add_argument("--estrategia", action="append",
                    choices=["quentes", "frias", "atrasadas", "quentes_recentes",
                             "repetir_anterior"],
                    help="testa só esta estratégia (pode repetir)")
    ie.add_argument("--inicio", type=int, default=100,
                    help="concursos usados só como histórico antes de começar a jogar (padrão 100)")
    ie.add_argument("--janela", type=int, default=100,
                    help="tamanho da janela de 'quentes_recentes' (padrão 100)")
    ie.add_argument("-b", "--simulacoes", dest="b", type=int, default=2000,
                    help="carteiras aleatórias simuladas (padrão 2000)")
    ie.add_argument("--seed", type=int, default=42, help="semente (reprodutível)")
    ie.add_argument("--alfa", type=float, default=0.05, help="nível de significância")
    ie.add_argument("--json", action="store_true", help="saída em JSON")
    ie.set_defaults(func=cmd_inferencia_estrategias)

    iq = infs.add_parser("qmaternion", help="etapa 5: cartões X1..X6 do Qmaternion contra o acaso")
    iq.add_argument("--banco", help=f"arquivo SQLite (padrão: {config.ARQUIVO_DB})")
    iq.add_argument("--de", type=int, help="primeiro concurso da amostra")
    iq.add_argument("--ate", type=int, help="último concurso da amostra")
    iq.add_argument("-b", "--simulacoes", dest="b", type=int, default=2000,
                    help="históricos simulados (padrão 2000)")
    iq.add_argument("--seed", type=int, default=42, help="semente (reprodutível)")
    iq.add_argument("--alfa", type=float, default=0.05, help="nível de significância")
    iq.add_argument("--cartoes", action="store_true", help="mostra os 6 cartões e sai")
    iq.add_argument("--adivinhar", type=int, nargs="+", metavar="CARTAO",
                    help="adivinhador: diga em quais cartões (1..6) está a dezena")
    iq.add_argument("--json", action="store_true", help="saída em JSON")
    iq.set_defaults(func=cmd_inferencia_qmaternion)

    ib = infs.add_parser("bayes", help="etapa 7: posteriori Dirichlet, fator de Bayes e MCMC de jogos")
    ib.add_argument("--banco", help=f"arquivo SQLite (padrão: {config.ARQUIVO_DB})")
    ib.add_argument("--de", type=int, help="primeiro concurso da amostra")
    ib.add_argument("--ate", type=int, help="último concurso da amostra")
    ib.add_argument("--seed", type=int, default=42, help="semente (reprodutível)")
    ib.add_argument("--impares", type=int, choices=range(0, 7), help="regra 10: ímpares exatos")
    ib.add_argument("--primos", type=int, choices=range(0, 4), help="regra 10: primos exatos")
    ib.add_argument("--preditiva", type=int, default=500,
                    help="Mega-Senas honestas para a verificação preditiva (padrão 500)")
    ib.add_argument("--json", action="store_true", help="saída em JSON")
    ib.set_defaults(func=cmd_inferencia_bayes)

    im = infs.add_parser("markov", help="etapa 8: fórmula média de Markov, do concurso n ao n+1")
    im.add_argument("--banco", help=f"arquivo SQLite (padrão: {config.ARQUIVO_DB})")
    im.add_argument("--de", type=int, help="primeiro concurso da amostra")
    im.add_argument("--ate", type=int, help="último concurso da amostra")
    im.add_argument("--inicio", type=int, default=100,
                    help="concursos usados só como histórico antes de validar (padrão 100)")
    im.add_argument("-b", "--simulacoes", dest="b", type=int, default=500,
                    help="embaralhamentos do teste de memória (padrão 500)")
    im.add_argument("--seed", type=int, default=42, help="semente (reprodutível)")
    im.add_argument("--json", action="store_true", help="saída em JSON")
    im.set_defaults(func=cmd_inferencia_markov)

    ip = infs.add_parser("padroes", help="etapa 9: varredura de padrões e regras candidatas, para decidir")
    ip.add_argument("--banco", help=f"arquivo SQLite (padrão: {config.ARQUIVO_DB})")
    ip.add_argument("--de", type=int, help="primeiro concurso da amostra")
    ip.add_argument("--ate", type=int, help="último concurso da amostra")
    ip.add_argument("-b", "--simulacoes", dest="b", type=int, default=2000,
                    help="históricos honestos simulados (padrão 2000, cerca de 25 s)")
    ip.add_argument("--seed", type=int, default=42, help="semente (reprodutível)")
    ip.add_argument("--json", action="store_true", help="saída em JSON")
    ip.set_defaults(func=cmd_inferencia_padroes)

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
