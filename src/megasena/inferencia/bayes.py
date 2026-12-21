"""Etapa 7 — inferência bayesiana com MCMC, sempre contra o acaso.

Três perguntas, nenhuma delas é previsão de sorteio:

1. **Probabilidade de cada dezena.** As 6·n dezenas sorteadas viram contagens
   c_1..c_60. Com verossimilhança multinomial e priori Dirichlet, a posteriori
   de θ = (θ_1..θ_60) também é Dirichlet. Duas prioris:

   * *fixa* (α = 1 em todas, uniforme no simplex): posteriori exata
     Dir(1 + c), marginal de cada dezena Beta(1 + c_i, 59 + N). Não precisa
     de MCMC — serve de conferência.
   * *hierárquica*: θ ~ Dir(κ/60, …, κ/60) com a concentração κ desconhecida
     (log10 κ uniforme em [1, 7]). κ grande = dezenas quase iguais (honesto);
     κ pequeno = dezenas muito diferentes (viciado). O MCMC (Metropolis em
     log κ, com θ integrado: Dirichlet-multinomial) amostra κ, e para cada κ
     sorteia θ | κ, c ~ Dir(κ/60 + c) exatamente. É aqui que entram R̂ e o
     tamanho efetivo de amostra (ESS).

   Pergunta central: o intervalo de credibilidade de 95% da dezena 26 (a
   menos sorteada) contém 1/60? E, como há 60 dezenas, quantas ficariam fora
   do intervalo só por acaso (verificação preditiva da posteriori).

2. **Honesto × viciado por fator de Bayes.** BF01 = p(c | honesto) /
   p(c | viciado). Sob o honesto θ = 1/60; sob o viciado θ ~ Dir(α). As
   integrais são exatas (conjugação); a do modelo hierárquico é uma
   quadratura em log κ. BF01 > 1 favorece o sorteio honesto. O fator de Bayes
   depende da priori do viciado, por isso mostramos vários α.

3. **Jogos sob as regras.** As regras pétreas (padrão ímpar/par/primo,
   linha, quadrantes, regiões, diagonal…) e, opcionalmente, a regra 10
   (ímpares e primos exatos) definem um conjunto de jogos válidos. Um
   Metropolis com proposta "troca uma dezena" amostra jogos uniformemente
   nesse conjunto, sem enumerar os 50.063.860 jogos. A amostragem por
   rejeição (independente) confere o resultado.

Aproximação declarada: cada concurso tira 6 dezenas *sem* reposição; a
multinomial trata as 6·n dezenas como independentes. A variância de c_i sob o
acaso fica ~4% maior que a real (multinomial 0,0983·n contra binomial 0,09·n),
o que deixa a análise um pouco mais conservadora, nunca mais "otimista".
"""

from __future__ import annotations

from dataclasses import dataclass
from math import comb, log
from typing import Any

import numpy as np
from scipy import special, stats

from ..core.constants import DEZENAS_POR_JOGO, N_MAX
from ..core.rules import RULESET_PETREAS, RuleSet, contar_grupos, validar
from .dados import AmostraSorteios

UNIVERSO = N_MAX  # 60
P_HONESTO = 1 / UNIVERSO
DEZENA_DESTAQUE = 26
LOG10_KAPPA = (1.0, 7.0)  # suporte da priori de κ (log-uniforme)
ALFAS_BF = (0.1, 1.0, 10.0, 100.0, 1000.0)
TOTAL_JOGOS = comb(UNIVERSO, DEZENAS_POR_JOGO)


# ---------------------------------------------------------------------------
# diagnósticos de MCMC (Gelman et al., BDA3, cap. 11; Vehtari et al., 2021)
# ---------------------------------------------------------------------------
def _autocorrelacao(x: np.ndarray) -> np.ndarray:
    """Autocorrelação de cada cadeia (linhas) via FFT."""
    m, n = x.shape
    x = x - x.mean(axis=1, keepdims=True)
    tamanho = 1 << (2 * n - 1).bit_length()
    f = np.fft.rfft(x, n=tamanho, axis=1)
    acov = np.fft.irfft(f * np.conj(f), n=tamanho, axis=1)[:, :n] / n
    var = acov[:, :1]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(var > 0, acov / np.where(var > 0, var, 1), 0.0)


def r_hat(cadeias: np.ndarray) -> float:
    """R̂ com divisão das cadeias ao meio (split-R̂). ~1,00 = cadeias concordam."""
    cadeias = np.asarray(cadeias, dtype=float)
    m, n = cadeias.shape
    meio = n // 2
    partes = np.vstack([cadeias[:, :meio], cadeias[:, n - meio:]])
    n = meio
    medias = partes.mean(axis=1)
    w = partes.var(axis=1, ddof=1).mean()
    b = n * medias.var(ddof=1)
    if w <= 0:
        return 1.0 if b <= 0 else float("inf")
    var_mais = (n - 1) / n * w + b / n
    return float(np.sqrt(var_mais / w))


def tamanho_efetivo(cadeias: np.ndarray) -> float:
    """ESS multicadeia com a sequência inicial positiva de Geyer."""
    cadeias = np.asarray(cadeias, dtype=float)
    m, n = cadeias.shape
    if n < 4:
        return float(m * n)
    w = cadeias.var(axis=1, ddof=1).mean()
    b_n = cadeias.mean(axis=1).var(ddof=1) if m > 1 else 0.0
    var_mais = (n - 1) / n * w + b_n
    if var_mais <= 0:
        return float(m * n)
    acov = _autocorrelacao(cadeias) * cadeias.var(axis=1, ddof=0)[:, None]
    rho = 1 - (w - acov.mean(axis=0)) / var_mais
    rho[0] = 1.0
    soma = 0.0
    t = 0
    anterior = np.inf
    while t + 1 < n:
        par = rho[t] + rho[t + 1]
        if par <= 0:
            break
        par = min(par, anterior)  # monotonia (Geyer)
        soma += par
        anterior = par
        t += 2
    tau = max(-1 + 2 * soma, 1 / np.log10(m * n + 10))
    return float(min(m * n * np.log10(m * n), m * n / tau))


@dataclass
class Diagnostico:
    nome: str
    r_hat: float
    ess: float
    constante: bool = False  # a quantidade não varia (ex.: fixada pela regra 10)

    @property
    def convergiu(self) -> bool:
        """Critério usual: R̂ < 1,01 e ao menos 400 amostras efetivas."""
        return self.constante or (self.r_hat < 1.01 and self.ess >= 400)

    def como_dict(self) -> dict[str, Any]:
        return {"nome": self.nome, "r_hat": self.r_hat, "ess": self.ess,
                "convergiu": self.convergiu, "constante": self.constante}


def diagnosticar(nome: str, cadeias: np.ndarray) -> Diagnostico:
    cadeias = np.asarray(cadeias, dtype=float)
    if np.ptp(cadeias) == 0:
        return Diagnostico(nome, 1.0, float(cadeias.size), constante=True)
    return Diagnostico(nome, r_hat(cadeias), tamanho_efetivo(cadeias))


# ---------------------------------------------------------------------------
# 1. posteriori das dezenas
# ---------------------------------------------------------------------------
def contagens(amostra: AmostraSorteios) -> np.ndarray:
    """Quantas vezes cada dezena 1..60 saiu (vetor de 60)."""
    return np.bincount(amostra.dezenas.ravel(), minlength=UNIVERSO + 1)[1:].astype(np.int64)


def log_dirichlet_multinomial(c: np.ndarray, alfa: float | np.ndarray) -> np.ndarray | float:
    """log p(c | Dir(α,…,α)) sem o coeficiente multinomial (que cancela no BF)."""
    alfa = np.asarray(alfa, dtype=float)
    a = alfa[..., None]
    total = c.sum()
    k = c.size
    return (special.gammaln(k * alfa) - special.gammaln(k * alfa + total)
            + (special.gammaln(a + c) - special.gammaln(a)).sum(axis=-1))


def log_honesto(c: np.ndarray) -> float:
    return float(c.sum() * log(P_HONESTO))


def _log_post_kappa(log10k: np.ndarray, c: np.ndarray) -> np.ndarray:
    """log p(log10 κ | c) a menos de constante (priori uniforme em log10 κ)."""
    dentro = (log10k >= LOG10_KAPPA[0]) & (log10k <= LOG10_KAPPA[1])
    lp = np.full(np.shape(log10k), -np.inf)
    if np.any(dentro):
        lp[dentro] = log_dirichlet_multinomial(c, 10.0 ** log10k[dentro] / c.size)
    return lp


@dataclass
class CadeiaKappa:
    log10_kappa: np.ndarray  # (cadeias, iterações) depois do aquecimento
    aceitacao: float


def mcmc_kappa(
    c: np.ndarray, cadeias: int = 4, iteracoes: int = 3000, aquecimento: int = 500,
    passo: float = 0.6, seed: int = 42,
) -> CadeiaKappa:
    """Metropolis de passeio aleatório em log10 κ, várias cadeias em paralelo."""
    rng = np.random.default_rng(seed)
    x = rng.uniform(*LOG10_KAPPA, size=cadeias)  # inícios espalhados
    lp = _log_post_kappa(x, c)
    guardadas = np.empty((cadeias, iteracoes))
    aceitas = 0
    for t in range(aquecimento + iteracoes):
        prop = x + passo * rng.standard_normal(cadeias)
        lp_prop = _log_post_kappa(prop, c)
        aceita = np.log(rng.random(cadeias)) < lp_prop - lp
        x = np.where(aceita, prop, x)
        lp = np.where(aceita, lp_prop, lp)
        if t >= aquecimento:
            guardadas[:, t - aquecimento] = x
            aceitas += int(aceita.sum())
    return CadeiaKappa(guardadas, aceitas / (cadeias * iteracoes))


def amostrar_theta(c: np.ndarray, log10_kappa: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """θ | κ, c ~ Dir(κ/60 + c) para cada κ (forma (…, 60))."""
    alfa = (10.0 ** log10_kappa)[..., None] / c.size + c
    g = rng.gamma(alfa)
    return g / g.sum(axis=-1, keepdims=True)


def intervalo_beta_fixa(c: np.ndarray, alfa: float = 1.0, credibilidade: float = 0.95):
    """Intervalos exatos da priori fixa Dir(α): marginal Beta(α + c_i, (k−1)α + N − c_i)."""
    a = alfa + c
    b = (c.size - 1) * alfa + c.sum() - c
    cauda = (1 - credibilidade) / 2
    return a / (a + b), stats.beta.ppf(cauda, a, b), stats.beta.ppf(1 - cauda, a, b)


def verificacao_preditiva(c: np.ndarray, n_concursos: int, fora_obs: int, b: int,
                          seed: int, credibilidade: float = 0.95) -> dict[str, Any]:
    """Quantas dezenas ficam fora do intervalo em Mega-Senas honestas simuladas?

    Responde à armadilha das 60 comparações: com 60 intervalos de 95%, umas 3
    dezenas ficam fora só por acaso. Usa a priori fixa (exata e rápida).
    """
    rng = np.random.default_rng(seed + 7)
    menor_obs = int(c.min())
    fora_sim = np.empty(b, dtype=int)
    menor_sim = np.empty(b, dtype=int)
    for i in range(b):
        sim = rng.random((n_concursos, UNIVERSO), dtype=np.float32).argpartition(
            DEZENAS_POR_JOGO, axis=1)[:, :DEZENAS_POR_JOGO]
        cs = np.bincount(sim.ravel(), minlength=UNIVERSO)
        _, lo, hi = intervalo_beta_fixa(cs, credibilidade=credibilidade)
        fora_sim[i] = int(((lo > P_HONESTO) | (hi < P_HONESTO)).sum())
        menor_sim[i] = int(cs.min())
    return {
        "simulacoes": b,
        "fora_observado": fora_obs,
        "fora_media_acaso": float(fora_sim.mean()),
        "p_fora": float((1 + (fora_sim >= fora_obs).sum()) / (b + 1)),
        "menor_contagem": menor_obs,
        "menor_media_acaso": float(menor_sim.mean()),
        "p_menor": float((1 + (menor_sim <= menor_obs).sum()) / (b + 1)),
    }


def posteriori_dezenas(
    amostra: AmostraSorteios, cadeias: int = 4, iteracoes: int = 3000,
    aquecimento: int = 500, seed: int = 42, credibilidade: float = 0.95,
    preditiva: int = 500,
) -> dict[str, Any]:
    c = contagens(amostra)
    total = int(c.sum())
    cauda = (1 - credibilidade) / 2

    media_fixa, lo_fixa, hi_fixa = intervalo_beta_fixa(c, 1.0, credibilidade)

    cad = mcmc_kappa(c, cadeias, iteracoes, aquecimento, seed=seed)
    rng = np.random.default_rng(seed + 1)
    theta = amostrar_theta(c, cad.log10_kappa, rng)  # (cadeias, iterações, 60)
    plano = theta.reshape(-1, UNIVERSO)
    lo_h = np.quantile(plano, cauda, axis=0)
    hi_h = np.quantile(plano, 1 - cauda, axis=0)
    media_h = plano.mean(axis=0)
    abaixo = (plano < P_HONESTO).mean(axis=0)

    d = DEZENA_DESTAQUE - 1
    diagnosticos = [
        diagnosticar("log10 κ (concentração)", cad.log10_kappa),
        diagnosticar(f"θ da dezena {DEZENA_DESTAQUE}", theta[:, :, d]),
        diagnosticar("θ máximo", theta.max(axis=2)),
        diagnosticar("θ mínimo", theta.min(axis=2)),
    ]

    dezenas = []
    for i in range(UNIVERSO):
        dezenas.append({
            "dezena": i + 1,
            "vezes": int(c[i]),
            "media_fixa": float(media_fixa[i]),
            "ic_fixa": [float(lo_fixa[i]), float(hi_fixa[i])],
            "contem_fixa": bool(lo_fixa[i] <= P_HONESTO <= hi_fixa[i]),
            "media_hier": float(media_h[i]),
            "ic_hier": [float(lo_h[i]), float(hi_h[i])],
            "contem_hier": bool(lo_h[i] <= P_HONESTO <= hi_h[i]),
            "p_abaixo": float(abaixo[i]),
        })
    fora_fixa = [x["dezena"] for x in dezenas if not x["contem_fixa"]]
    lk = cad.log10_kappa.ravel()

    saida: dict[str, Any] = {
        "concursos": len(amostra),
        "dezenas_sorteadas": total,
        "credibilidade": credibilidade,
        "p_honesto": P_HONESTO,
        "destaque": dezenas[d],
        "dezenas": dezenas,
        "fora_fixa": fora_fixa,
        "fora_hier": [x["dezena"] for x in dezenas if not x["contem_hier"]],
        "kappa": {
            "mediana": float(10 ** np.median(lk)),
            "ic": [float(10 ** np.quantile(lk, cauda)), float(10 ** np.quantile(lk, 1 - cauda))],
            "priori_log10": list(LOG10_KAPPA),
            "aceitacao": cad.aceitacao,
            "cadeias": cadeias,
            "iteracoes": iteracoes,
            "aquecimento": aquecimento,
        },
        "diagnosticos": [x.como_dict() for x in diagnosticos],
    }
    if preditiva:
        saida["preditiva"] = verificacao_preditiva(c, len(amostra), len(fora_fixa),
                                                   preditiva, seed, credibilidade)
    return saida


# ---------------------------------------------------------------------------
# 2. fator de Bayes
# ---------------------------------------------------------------------------
def escala_jeffreys(log10_bf: float) -> str:
    """Leitura de Jeffreys/Kass-Raftery para BF01 (a favor do honesto)."""
    a = abs(log10_bf)
    forca = ("inconclusivo" if a < 0.5 else "substancial" if a < 1 else
             "forte" if a < 1.5 else "muito forte" if a < 2 else "decisivo")
    if forca == "inconclusivo":
        return forca
    return f"{forca} a favor do {'honesto' if log10_bf > 0 else 'viciado'}"


def fator_bayes(c: np.ndarray, alfas: tuple[float, ...] = ALFAS_BF, pontos: int = 4001) -> dict:
    """BF01 honesto × viciado: Dir(α) fixo para cada α e κ hierárquico integrado."""
    l0 = log_honesto(c)
    itens = []
    for alfa in alfas:
        l10 = (l0 - float(log_dirichlet_multinomial(c, alfa))) / np.log(10)
        itens.append({"alfa": alfa, "kappa": alfa * c.size, "log10_bf01": l10,
                      "leitura": escala_jeffreys(l10)})
    grade = np.linspace(*LOG10_KAPPA, pontos)
    lp = log_dirichlet_multinomial(c, 10.0 ** grade / c.size)
    # média de p(c|κ) sob a priori uniforme em log10 κ (regra do trapézio em log)
    pesos = np.full(pontos, 1.0)
    pesos[[0, -1]] = 0.5
    pesos /= pesos.sum()
    l1 = float(special.logsumexp(lp, b=pesos))
    l10h = (l0 - l1) / np.log(10)
    return {
        "fixos": itens,
        "hierarquico": {"log10_bf01": l10h, "leitura": escala_jeffreys(l10h),
                        "priori_log10_kappa": list(LOG10_KAPPA)},
    }


# ---------------------------------------------------------------------------
# 3. jogos sob restrições
# ---------------------------------------------------------------------------
def regras_para(impares: int | None = None, primos: int | None = None) -> RuleSet:
    if impares is None and primos is None:
        return RULESET_PETREAS
    return RULESET_PETREAS.com_opcional("impares", impares, primos)


def _resumo_jogo(jogo: list[int], rs: RuleSet) -> tuple[int, int, int, int]:
    grupos = contar_grupos(jogo, rs)
    return sum(jogo), sum(1 for n in jogo if n % 2), grupos[2], grupos[0] * 100 + grupos[1] * 10 + grupos[2]


def _inicio_valido(rs: RuleSet, rng: np.random.Generator, tentativas: int = 50_000) -> list[int]:
    for _ in range(tentativas):
        jogo = sorted((rng.choice(UNIVERSO, DEZENAS_POR_JOGO, replace=False) + 1).tolist())
        if validar(jogo, rs).ok:
            return jogo
    raise ValueError("nenhum jogo válido encontrado: as regras são restritivas demais")


def mcmc_jogos(
    rs: RuleSet = RULESET_PETREAS, cadeias: int = 4, iteracoes: int = 4000,
    aquecimento: int = 300, seed: int = 42, inicios: list[list[int]] | None = None,
) -> dict[str, Any]:
    """Metropolis uniforme no conjunto de jogos válidos.

    Proposta: com probabilidade 1/2 troca 1 dezena, senão troca 2 (saem k das
    6, entram k das 54 de fora). Ela é simétrica, então a aceitação é 1 se o
    jogo proposto é válido e 0 se não é: a distribuição estacionária é
    uniforme entre os jogos válidos. Ficar parado quando a proposta é inválida
    torna a cadeia aperiódica.

    Por que trocar 2: com a regra 10 (ex.: 3 ímpares e 2 primos), ir de um
    jogo com dois primos ímpares para um com o primo 2 exige mudar duas
    dezenas ao mesmo tempo — qualquer troca simples passa por um jogo
    inválido. Só com trocas simples a cadeia ficaria presa num pedaço do
    conjunto (a conferência por rejeição pegou isso).
    """
    rng = np.random.default_rng(seed)
    estat = np.empty((4, cadeias, iteracoes))
    aceitas = 0
    finais: list[list[int]] = []
    vistos: set[tuple[int, ...]] = set()
    padroes: dict[str, int] = {}
    for k in range(cadeias):
        jogo = list(inicios[k]) if inicios and k < len(inicios) else _inicio_valido(rs, rng)
        for t in range(aquecimento + iteracoes):
            dentro = set(jogo)
            trocas = 1 + int(rng.random() < 0.5)
            sai = set(rng.choice(jogo, trocas, replace=False).tolist())
            fora = [n for n in range(1, UNIVERSO + 1) if n not in dentro]
            entra = rng.choice(fora, trocas, replace=False).tolist()
            prop = sorted([n for n in jogo if n not in sai] + entra)
            if validar(prop, rs).ok:
                jogo = prop
                if t >= aquecimento:
                    aceitas += 1
            if t >= aquecimento:
                r = _resumo_jogo(jogo, rs)
                estat[:, k, t - aquecimento] = r
                vistos.add(tuple(jogo))
                chave = "-".join(map(str, contar_grupos(jogo, rs)))
                padroes[chave] = padroes.get(chave, 0) + 1
        finais.append(jogo)

    total = cadeias * iteracoes
    return {
        "cadeias": cadeias,
        "iteracoes": iteracoes,
        "aquecimento": aquecimento,
        "aceitacao": aceitas / total,
        "jogos_distintos": len(vistos),
        "jogos_finais": finais,
        "media_soma": float(estat[0].mean()),
        "media_impares": float(estat[1].mean()),
        "media_primos": float(estat[2].mean()),
        "padroes": {k: v / total for k, v in sorted(padroes.items(), key=lambda kv: -kv[1])},
        "diagnosticos": [diagnosticar(nome, estat[i]).como_dict() for i, nome in
                         enumerate(("soma das dezenas", "ímpares", "primos"))],
    }


def rejeicao_jogos(rs: RuleSet = RULESET_PETREAS, n: int = 6000, seed: int = 43) -> dict[str, Any]:
    """Conferência independente: sorteia jogos ao acaso e fica com os válidos."""
    rng = np.random.default_rng(seed)
    matriz = np.sort(rng.random((n, UNIVERSO)).argpartition(DEZENAS_POR_JOGO, axis=1)
                     [:, :DEZENAS_POR_JOGO] + 1, axis=1)
    validos = [j for j in matriz.tolist() if validar(j, rs).ok]
    k = len(validos)
    if k == 0:
        raise ValueError(f"nenhum jogo válido em {n:,} sorteados ao acaso: "
                         "as regras são restritivas demais (ou impossíveis)".replace(",", "."))
    frac = k / n
    lo = float(stats.beta.ppf(0.025, k, n - k + 1))
    hi = float(stats.beta.ppf(0.975, k + 1, n - k)) if k < n else 1.0
    padroes: dict[str, int] = {}
    for j in validos:
        chave = "-".join(map(str, contar_grupos(j, rs)))
        padroes[chave] = padroes.get(chave, 0) + 1
    return {
        "sorteados": n,
        "validos": k,
        "fracao": frac,
        "jogos_validos_estimados": frac * TOTAL_JOGOS,
        "ic_jogos_validos": [float(lo) * TOTAL_JOGOS, float(hi) * TOTAL_JOGOS],
        "media_soma": float(np.mean([sum(j) for j in validos])),
        "padroes": {p: v / k for p, v in padroes.items()},
        "exemplos": validos[:8],
    }


def distancia_padroes(a: dict[str, float], b: dict[str, float]) -> float:
    """Distância de variação total entre duas distribuições de padrões (0 a 1)."""
    return 0.5 * sum(abs(a.get(k, 0.0) - b.get(k, 0.0)) for k in set(a) | set(b))


def jogos_sob_regras(impares: int | None = None, primos: int | None = None,
                     iteracoes: int = 4000, seed: int = 42) -> dict[str, Any]:
    rs = regras_para(impares, primos)
    rej = rejeicao_jogos(rs, n=20_000, seed=seed + 1)
    # inícios espalhados (jogos válidos independentes) deixam o R̂ significativo
    mc = mcmc_jogos(rs, iteracoes=iteracoes, seed=seed, inicios=rej.pop("exemplos"))
    return {"regra_impares": impares, "regra_primos": primos, "mcmc": mc, "rejeicao": rej,
            "distancia_padroes": distancia_padroes(mc["padroes"], rej["padroes"]),
            "total_jogos": TOTAL_JOGOS}


# ---------------------------------------------------------------------------
def resumo_bayes(
    amostra: AmostraSorteios, seed: int = 42, iteracoes: int = 3000,
    impares: int | None = None, primos: int | None = None, preditiva: int = 500,
) -> dict[str, Any]:
    """As três análises juntas, serializáveis em JSON (usado pela API)."""
    c = contagens(amostra)
    return {
        "seed": seed,
        "posteriori": posteriori_dezenas(amostra, iteracoes=iteracoes, seed=seed,
                                         preditiva=preditiva),
        "fator_bayes": fator_bayes(c),
        "jogos": jogos_sob_regras(impares, primos, seed=seed),
    }
