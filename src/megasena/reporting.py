"""Relatórios em texto, gráficos e exportação."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import config
from .analysis import ResultadoAnalise, probabilidade_com_jogos, tabela_probabilidades
from .core.constants import TOTAL_COMBINACOES, UNIVERSO

AVISO = """
AVISO: análise com fins EDUCACIONAIS e ESTATÍSTICOS.
A Mega-Sena é um jogo de sorte com sorteios independentes: nenhuma análise do
passado altera a probabilidade de um sorteio futuro. Se jogar, jogue por
entretenimento e apenas o que puder perder.
""".strip()


# ---------------------------------------------------------------------------
# Texto
# ---------------------------------------------------------------------------
def relatorio_texto(r: ResultadoAnalise) -> str:
    e = r.estatisticas
    L: list[str] = []
    add = L.append

    add("=" * 78)
    add("RELATÓRIO DE ANÁLISE — MEGA-SENA")
    add("=" * 78)

    add("\nDADOS GERAIS")
    add(f"  Sorteios analisados .......... {r.total_sorteios}")
    add(f"  Fonte dos testes ............. {r.fonte_testes}")

    add("\nFREQUÊNCIA")
    add(f"  Média por dezena ............. {e['freq_media']:.2f}")
    add(f"  Desvio padrão ................ {e['freq_desvio_padrao']:.2f}")
    add(f"  Mais sorteada ................ {e['numero_mais_sorteado']:02d} ({e['freq_max']}x)")
    add(f"  Menos sorteada ............... {e['numero_menos_sorteado']:02d} ({e['freq_min']}x)")
    add(f"  Amplitude .................... {e['freq_max'] - e['freq_min']}")

    add("\nTESTES DE HIPÓTESE")
    add(f"  Qui-quadrado (uniformidade) .. p={_f(e.get('chi2_p'))}  -> "
        f"{'uniforme' if e.get('uniforme') else 'desvia da uniforme'}")
    if "shapiro_p" in e:
        add(f"  Shapiro-Wilk (normalidade) ... p={_f(e['shapiro_p'])}  -> "
            f"{'normal' if e.get('shapiro_normal') else 'não normal'}")
    if "ks_p" in e:
        add(f"  Kolmogorov-Smirnov ........... p={_f(e['ks_p'])}  -> "
            f"{'normal' if e.get('ks_normal') else 'não normal'}")
    if "anderson_stat" in e:
        add(f"  Anderson-Darling ............. A²={_f(e['anderson_stat'])}  -> "
            f"{'normal' if e.get('anderson_normal') else 'não normal'}")
    if "binom_significativos_holm" in e:
        add(f"  Binomial exato + Holm ........ {e['binom_significativos_holm']} dezena(s) "
            "significativa(s) a 5%")

    add("\nALEATORIEDADE")
    add(f"  Entropia ..................... {_f(e.get('entropia'))} de "
        f"{_f(e.get('entropia_maxima'))} bits")
    if "aleatoriedade_relativa" in e:
        add(f"  Aleatoriedade relativa ....... {e['aleatoriedade_relativa'] * 100:.2f}%")
    add(f"  Índice de Gini ............... {_f(e.get('indice_gini'))}")
    add(f"  Coef. de variação ............ {_f(e.get('coef_variacao'))}%")
    add(f"  Índice de dispersão .......... {_f(e.get('indice_dispersao'))}")

    add("\nCLASSIFICAÇÃO")
    add(f"  Quentes (> {r.limite_quente:6.2f}) ......... {len(r.quentes):2d}  "
        f"{_dezenas(n for n, _ in r.quentes[:8])}")
    add(f"  Médios ....................... {len(r.medios):2d}")
    add(f"  Frios   (< {r.limite_frio:6.2f}) ......... {len(r.frios):2d}  "
        f"{_dezenas(n for n, _ in r.frios[:8])}")
    add(f"  Atrasados .................... {len(r.atrasados):2d}  "
        f"{_dezenas(r.atrasados[:8])}")

    add("\nATRASO (sorteios desde a última aparição)")
    add(f"  Médio {e['atraso_medio']:.1f} | máximo {e['atraso_max']} | mínimo {e['atraso_min']}")

    add("\nPADRÕES")
    total = max(r.total_sorteios, 1)
    for chave, rotulo in [
        ("todos_pares", "Todas pares"),
        ("todos_impares", "Todas ímpares"),
        ("todos_baixos", "Todas 1-30"),
        ("todos_altos", "Todas 31-60"),
        ("com_consecutivos", "Com 3+ consecutivos"),
    ]:
        v = r.padroes.get(chave, 0)
        add(f"  {rotulo:.<28} {v:5d}  ({v / total * 100:5.2f}%)")

    add("\nPARES MAIS FREQUENTES")
    for par, qtd in r.top_pares[:5]:
        add(f"  {par[0]:02d}-{par[1]:02d} .......... {qtd}x")

    add("\n" + "-" * 78)
    add("PROBABILIDADES EXATAS (jogo simples de 6 dezenas)")
    for faixa, dados in tabela_probabilidades().items():
        if dados["um_em"] > 1e9:
            continue
        add(f"  {faixa:.<14} 1 em {milhar(dados['um_em']):>12}   "
            f"({dados['probabilidade']*100:.6f}%)")
    add(f"\n  Com 1.000 jogos distintos: {probabilidade_com_jogos(1000)*100:.6f}% de sena")
    add(f"  Total de combinações C(60,6): {milhar(TOTAL_COMBINACOES)}")

    if r.avisos:
        add("\nAVISOS")
        for a in r.avisos:
            add(f"  ! {a}")

    add("\n" + "=" * 78)
    add(AVISO)
    add("=" * 78)
    return "\n".join(L)


def milhar(v: float | int) -> str:
    """Separador de milhar no padrão pt-BR (ponto)."""
    return f"{v:,.0f}".replace(",", ".")


def _f(v: Any, casas: int = 6) -> str:
    if v is None:
        return "--"
    try:
        return f"{float(v):.{casas}f}"
    except (TypeError, ValueError):
        return str(v)


def _dezenas(nums) -> str:
    lista = list(nums)
    return ("→ " + ", ".join(f"{n:02d}" for n in lista)) if lista else ""


# ---------------------------------------------------------------------------
# Gráficos
# ---------------------------------------------------------------------------
def plotar(r: ResultadoAnalise, salvar_em: str | Path | None = None, mostrar: bool = True):
    """Painel 3x3 com as visões principais. Requer matplotlib."""
    import matplotlib

    if not mostrar:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from scipy import stats

    e = r.estatisticas
    arr = np.array([r.frequencias[n] for n in UNIVERSO], dtype=float)
    media, desvio = e["freq_media"], e["freq_desvio_padrao"]

    fig, axes = plt.subplots(3, 3, figsize=(19, 14))
    ax = axes.ravel()

    # 1 histograma + normal teórica
    ax[0].hist(arr, bins=15, density=True, alpha=.7, color="steelblue", edgecolor="black")
    if desvio > 0:
        x = np.linspace(arr.min(), arr.max(), 200)
        ax[0].plot(x, stats.norm.pdf(x, media, desvio), "r-", lw=2, label="Normal teórica")
        ax[0].legend()
    ax[0].set_title("1. Distribuição das frequências")
    ax[0].set_xlabel("Frequência")
    ax[0].set_ylabel("Densidade")

    # 2 frequência por dezena
    cores = ["#c0392b" if f > r.limite_quente else "#2471a3" if f < r.limite_frio else "#7f8c8d"
             for f in arr]
    ax[1].bar(list(UNIVERSO), arr, color=cores, alpha=.85)
    ax[1].axhline(media, color="green", ls="--", lw=2, label=f"média {media:.1f}")
    ax[1].set_title("2. Frequência por dezena")
    ax[1].set_xlabel("Dezena")
    ax[1].set_xticks(range(0, 61, 5))
    ax[1].legend()

    # 3 QQ-plot
    stats.probplot(arr, dist="norm", plot=ax[2])
    ax[2].set_title("3. QQ-plot (normalidade)")

    # 4 classificação
    ax[3].pie(
        [len(r.quentes), len(r.medios), len(r.frios)],
        labels=["Quentes", "Médios", "Frios"],
        colors=["#c0392b", "#7f8c8d", "#2471a3"],
        autopct="%1.1f%%",
        startangle=90,
    )
    ax[3].set_title("4. Classificação das dezenas")

    # 5 heatmap de co-ocorrência (matriz completa)
    im = ax[4].imshow(
        r.matriz_pares, cmap="inferno", interpolation="nearest",
        extent=(0.5, 60.5, 60.5, 0.5),
    )
    ax[4].set_title("5. Co-ocorrência de pares")
    ax[4].set_xlabel("Dezena")
    ax[4].set_ylabel("Dezena")
    fig.colorbar(im, ax=ax[4], label="vezes juntas")

    # 6 atrasos
    ordenados = sorted(r.atrasos.items(), key=lambda kv: kv[1], reverse=True)[:15]
    ax[5].barh([f"{n:02d}" for n, _ in ordenados], [v for _, v in ordenados],
               color="#e67e22", alpha=.85)
    ax[5].invert_yaxis()
    ax[5].set_title("6. 15 dezenas mais atrasadas")
    ax[5].set_xlabel("Sorteios desde a última aparição")

    # 7 CDF empírica vs normal
    s = np.sort(arr)
    ax[6].plot(s, np.arange(1, len(s) + 1) / len(s), "b-", lw=2, label="empírica")
    if desvio > 0:
        ax[6].plot(s, stats.norm.cdf(s, media, desvio), "r--", lw=2, label="normal")
    ax[6].set_title("7. Distribuição acumulada")
    ax[6].legend()

    # 8 boxplot
    ax[7].boxplot([arr], patch_artist=True, boxprops=dict(facecolor="#aed6f1"))
    ax[7].set_xticklabels(["frequências"])
    ax[7].set_title("8. Dispersão das frequências")

    # 9 entropia comparada
    def H(v):
        p = v / v.sum()
        p = p[p > 0]
        return float(-(p * np.log2(p)).sum())

    uniforme = np.full(60, media if media else 1.0)
    concentrada = np.zeros(60)
    concentrada[:10] = (media if media else 1.0) * 6
    valores = [H(arr), H(uniforme), H(concentrada)]
    barras = ax[8].bar(["observada", "uniforme", "concentrada"], valores,
                       color=["#2980b9", "#27ae60", "#c0392b"], alpha=.85)
    for b, v in zip(barras, valores):
        ax[8].text(b.get_x() + b.get_width() / 2, v + .05, f"{v:.2f}", ha="center")
    ax[8].set_title("9. Entropia comparada (bits)")

    fig.suptitle(
        f"ANÁLISE ESTATÍSTICA — MEGA-SENA  |  {r.total_sorteios} sorteios  "
        f"|  testes via {r.fonte_testes}",
        fontsize=15, fontweight="bold",
    )
    fig.tight_layout()

    if salvar_em:
        destino = Path(salvar_em)
        destino.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(destino, dpi=140, bbox_inches="tight")

    if mostrar:
        plt.show()
    else:
        plt.close(fig)
    return fig


# ---------------------------------------------------------------------------
# Exportação
# ---------------------------------------------------------------------------
def exportar(r: ResultadoAnalise, formato: str = "csv", base: str | Path | None = None) -> list[Path]:
    """Grava frequências/estatísticas/pares em csv, xlsx ou json."""
    import pandas as pd

    base = Path(base or (config.OUTPUT_DIR / "analise"))
    base.parent.mkdir(parents=True, exist_ok=True)

    quentes = {n for n, _ in r.quentes}
    frios = {n for n, _ in r.frios}

    df_freq = pd.DataFrame(
        {
            "dezena": list(UNIVERSO),
            "frequencia": [r.frequencias[n] for n in UNIVERSO],
            "frequencia_relativa": [
                r.frequencias[n] / max(r.total_sorteios, 1) for n in UNIVERSO
            ],
            "atraso": [r.atrasos[n] for n in UNIVERSO],
            "classificacao": [
                "QUENTE" if n in quentes else "FRIO" if n in frios else "MEDIO"
                for n in UNIVERSO
            ],
        }
    )
    df_est = pd.DataFrame([r.estatisticas])
    df_pares = pd.DataFrame(
        [{"dezena_a": a, "dezena_b": b, "frequencia": q} for (a, b), q in r.top_pares]
    )

    escritos: list[Path] = []
    formato = formato.lower()

    if formato == "csv":
        for nome, df in [("frequencias", df_freq), ("estatisticas", df_est), ("pares", df_pares)]:
            p = base.with_name(f"{base.name}_{nome}.csv")
            df.to_csv(p, index=False, encoding="utf-8")
            escritos.append(p)

    elif formato in ("excel", "xlsx"):
        p = base.with_suffix(".xlsx")
        with pd.ExcelWriter(p) as writer:
            df_freq.to_excel(writer, sheet_name="Frequencias", index=False)
            df_est.to_excel(writer, sheet_name="Estatisticas", index=False)
            df_pares.to_excel(writer, sheet_name="Pares", index=False)
        escritos.append(p)

    elif formato == "json":
        import json

        p = base.with_suffix(".json")
        p.write_text(
            json.dumps(
                {
                    "total_sorteios": r.total_sorteios,
                    "fonte_testes": r.fonte_testes,
                    "estatisticas": r.estatisticas,
                    "frequencias": {str(k): v for k, v in r.frequencias.items()},
                    "atrasos": {str(k): v for k, v in r.atrasos.items()},
                    "classificacao": {
                        "quentes": [n for n, _ in r.quentes],
                        "frios": [n for n, _ in r.frios],
                        "medios": [n for n, _ in r.medios],
                        "atrasados": r.atrasados,
                    },
                    "top_pares": [{"par": list(p_), "frequencia": q} for p_, q in r.top_pares],
                    "top_ternos": [{"terno": list(t), "frequencia": q} for t, q in r.top_ternos],
                    "padroes": r.padroes,
                },
                ensure_ascii=False,
                indent=2,
                default=str,
            ),
            encoding="utf-8",
        )
        escritos.append(p)
    else:
        raise ValueError(f"formato desconhecido: {formato} (use csv, xlsx ou json)")

    return escritos
