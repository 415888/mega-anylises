#!/usr/bin/env julia
# =====================================================================
# kernel.jl — backend Julia para simulação Monte Carlo e enumeração
#
# Mesmo protocolo do kernel C++: JSON em stdin, JSON em stdout.
# Julia entra aqui pelo que ela faz melhor: laços numéricos rápidos com
# código legível, e experimentação matemática (estimativa da taxa de
# aprovação com intervalo de confiança de Wilson).
#
# Dependência: JSON.jl  ->  julia -e 'using Pkg; Pkg.add("JSON")'
# =====================================================================

using JSON
using Random

const NMAX = 60
const K = 6

# Códigos idênticos a core/reasons.py::Motivo
const OK = 0
const PA_CONSECUTIVA = 4
const LINHA_EXCEDIDA = 5
const QUADRANTE_EXCEDIDO = 6
const QUADRANTES_VAZIOS = 7
const VIRADA = 8
const MAIS_12M = 9
const MENOS_12M = 10
const TOP10 = 11
const BOTTOM10 = 12
const COLUNA_EXCEDIDA = 13
const COLUNAS_COM_PAR = 14
const PADRAO_INVALIDO = 15
const IMPARES_EXATO = 16
const REGIAO_UNICA = 17
const REGIAO_CONCENTRADA = 18
const SCORE_REGIONAL_BAIXO = 19
const DIAGONAL_EXCEDIDA = 20
const FAIXAS = 21
const PRIMOS_EXCEDIDOS = 22
const QUADRANTES_12_VAZIOS = 23

struct Config
    primo::BitVector
    virada::BitVector
    dez::BitVector
    mais12::BitVector
    menos12::BitVector
    top4::BitVector
    top10::BitVector
    bot4::BitVector
    bot10::BitVector

    linha::Vector{Int}
    coluna::Vector{Int}
    quadrante::Vector{Int}
    quadrante12::Vector{Int}    # 0..11: moldura x canto
    regiao_id::Vector{Int}
    peso_regiao::Vector{Float64}
    peso_freq::Vector{Float64}

    max_por_linha::Int
    max_por_quadrante::Int
    max_quadrantes_vazios::Int
    max_por_coluna::Int
    colunas_com_par::Vector{Int}
    max_consecutivos::Int
    max_por_regiao::Int
    min_regioes::Int
    max_por_diagonal::Int
    max_quadrantes12_vazios::Int
    min_faixas::Int             # perfil comum
    max_faixas::Int
    max_primos::Int
    virada_min::Int
    virada_max::Int
    min_mais12::Int
    min_menos12::Int
    min_top10::Int
    score_regional_minimo::Float64
    impares_exato::Int          # -1 = desligado
    primos_exato::Int           # -1 = desligado
    padroes::Set{NTuple{3,Int}}

    w_reg::Float64
    w_hist::Float64
    b_dez::Float64
    b_virada::Float64
    b_menos12::Float64
    p_mais12::Float64
    b_top4::Float64
    b_bot4::Float64
    b_top10::Float64
    b_bot10::Float64
    p_top4_excesso::Float64
    top4_limite::Int
end

function bitset(lista)::BitVector
    bv = falses(NMAX)
    for n in lista
        ni = Int(n)
        if 1 <= ni <= NMAX
            bv[ni] = true
        end
    end
    return bv
end

getn(d, k, dflt) = haskey(d, k) && d[k] !== nothing ? d[k] : dflt

function carregar_config(payload::AbstractDict)::Config
    r = payload["rules"]
    s = payload["score"]

    imp = getn(r, "impares_exato", nothing)
    pri = getn(r, "primos_exato", nothing)
    padroes = Set{NTuple{3,Int}}()
    for p in r["padroes_validos"]
        push!(padroes, (Int(p[1]), Int(p[2]), Int(p[3])))
    end

    return Config(
        bitset(r["primos"]), bitset(r["virada"]), bitset(r["dez_nao_caiu"]),
        bitset(r["mais12"]), bitset(r["menos12"]),
        bitset(r["top4"]), bitset(r["top10"]), bitset(r["bot4"]), bitset(r["bot10"]),
        Vector{Int}(r["linha"]), Vector{Int}(r["coluna"]),
        Vector{Int}(r["quadrante"]), Vector{Int}(r["quadrante12"]),
        Vector{Int}(r["regiao_id"]),
        Vector{Float64}(r["peso_regiao_por_numero"]),
        Vector{Float64}(payload["pesos_frequencia"]),
        Int(getn(r, "max_por_linha", 4)),
        Int(getn(r, "max_por_quadrante", 4)),
        Int(getn(r, "max_quadrantes_vazios", 2)),
        Int(getn(r, "max_por_coluna", 2)),
        Vector{Int}(getn(r, "colunas_com_par_permitidas", [1, 2])),
        Int(getn(r, "max_consecutivos", 3)),
        Int(getn(r, "max_por_regiao", 4)),
        Int(getn(r, "min_regioes_distintas", 2)),
        Int(getn(r, "max_por_diagonal", 4)),
        Int(getn(r, "max_quadrantes12_vazios", 9)),
        Int(getn(r, "min_faixas", 1)), Int(getn(r, "max_faixas", 6)),
        Int(getn(r, "max_primos", 6)),
        Int(getn(r, "virada_min", 1)), Int(getn(r, "virada_max", 2)),
        Int(getn(r, "min_mais12", 1)), Int(getn(r, "min_menos12", 1)),
        Int(getn(r, "min_top10", 1)),
        Float64(getn(r, "score_regional_minimo", 6.5)),
        imp === nothing ? -1 : Int(imp),
        pri === nothing ? -1 : Int(pri),
        padroes,
        Float64(getn(s, "w_reg", 1.0)), Float64(getn(s, "w_hist", 0.8)),
        Float64(getn(s, "b_dez", 0.35)), Float64(getn(s, "b_virada", 0.55)),
        Float64(getn(s, "b_menos12", 0.25)), Float64(getn(s, "p_mais12", 0.20)),
        Float64(getn(s, "b_top4", 0.30)), Float64(getn(s, "b_bot4", 0.30)),
        Float64(getn(s, "b_top10", 0.10)), Float64(getn(s, "b_bot10", 0.10)),
        Float64(getn(s, "p_top4_excesso", 0.10)), Int(getn(s, "top4_limite", 3)),
    )
end

"""Valida um jogo ORDENADO. Devolve (codigo, score_regional)."""
function validar(jogo::Vector{Int}, c::Config)
    # PA de razão 1
    run = 1
    @inbounds for i in 2:K
        if jogo[i] == jogo[i-1] + 1
            run += 1
            run >= c.max_consecutivos && return (PA_CONSECUTIVA, 0.0)
        else
            run = 1
        end
    end

    cl = zeros(Int, 8)
    cq = zeros(Int, 4)
    cc = zeros(Int, 12)
    cr = zeros(Int, 16)
    n_vir = n_mais = n_menos = n_freq = 0
    n_primo = n_par_np = 0

    @inbounds for n in jogo
        cl[c.linha[n]] += 1
        cq[c.quadrante[n]] += 1
        cc[c.coluna[n]] += 1
        cr[c.regiao_id[n]+1] += 1
        n_vir += c.virada[n]
        n_mais += c.mais12[n]
        n_menos += c.menos12[n]
        n_freq += (c.top10[n] || c.bot10[n]) ? 1 : 0
        if c.primo[n]
            n_primo += 1
        elseif n % 2 == 0
            n_par_np += 1
        end
    end

    maximum(cl) > c.max_por_linha && return (LINHA_EXCEDIDA, 0.0)
    maximum(cq) > c.max_por_quadrante && return (QUADRANTE_EXCEDIDO, 0.0)
    count(==(0), cq) > c.max_quadrantes_vazios && return (QUADRANTES_VAZIOS, 0.0)

    (n_vir < c.virada_min || n_vir > c.virada_max) && return (VIRADA, 0.0)
    n_mais < c.min_mais12 && return (MAIS_12M, 0.0)
    n_menos < c.min_menos12 && return (MENOS_12M, 0.0)
    n_freq < c.min_top10 && return (TOP10, 0.0)

    maximum(cc) > c.max_por_coluna && return (COLUNA_EXCEDIDA, 0.0)
    com_par = count(==(2), cc)
    !(com_par in c.colunas_com_par) && return (COLUNAS_COM_PAR, 0.0)

    imp_np = K - n_primo - n_par_np
    !((imp_np, n_par_np, n_primo) in c.padroes) && return (PADRAO_INVALIDO, 0.0)
    # regra 10: todas as ímpares, primos incluídos
    (c.impares_exato >= 0 && count(isodd, jogo) != c.impares_exato) &&
        return (IMPARES_EXATO, 0.0)
    (c.primos_exato >= 0 && n_primo != c.primos_exato) &&
        return (IMPARES_EXATO, 0.0)

    count(>(0), cr) < c.min_regioes && return (REGIAO_UNICA, 0.0)
    maximum(cr) >= c.max_por_regiao && return (REGIAO_CONCENTRADA, 0.0)

    reg = 0.0
    @inbounds for n in jogo
        reg += c.peso_regiao[n]
    end
    # mesma tolerância de core/constants.py::TOLERANCIA_SCORE
    reg < c.score_regional_minimo - 1e-9 && return (SCORE_REGIONAL_BAIXO, reg)

    # diagonais: ↘ coluna+linha constante, ↙ coluna-linha constante
    dd1 = zeros(Int, 20)
    dd2 = zeros(Int, 20)
    @inbounds for n in jogo
        x = c.coluna[n]; y = c.linha[n]
        dd1[x + y] += 1
        dd2[x - y + 6] += 1
    end
    (maximum(dd1) > c.max_por_diagonal || maximum(dd2) > c.max_por_diagonal) &&
        return (DIAGONAL_EXCEDIDA, reg)

    # perfil comum: linhas da cartela ocupadas e máximo de primos
    faixas = count(>(0), cl)
    (faixas < c.min_faixas || faixas > c.max_faixas) && return (FAIXAS, reg)
    n_primo > c.max_primos && return (PRIMOS_EXCEDIDOS, reg)

    # 12 quadrantes (3 molduras x 4 cantos): quantos ficam sem dezena
    12 - length(Set(c.quadrante12[n] for n in jogo)) > c.max_quadrantes12_vazios &&
        return (QUADRANTES_12_VAZIOS, reg)

    return (OK, reg)
end

function score_heuristico(jogo::Vector{Int}, c::Config, reg::Float64)
    hist = 0.0
    n_dez = n_vir = n_menos = n_mais = t4 = b4 = t10 = b10 = 0
    @inbounds for n in jogo
        hist += c.peso_freq[n]
        n_dez += c.dez[n]
        n_vir += c.virada[n]
        n_menos += c.menos12[n]
        n_mais += c.mais12[n]
        t4 += c.top4[n]
        b4 += c.bot4[n]
        t10 += c.top10[n]
        b10 += c.bot10[n]
    end
    s = c.w_reg * reg + c.w_hist * hist
    s += c.b_dez * n_dez + c.b_virada * n_vir + c.b_menos12 * n_menos
    s -= c.p_mais12 * n_mais
    s += c.b_top4 * t4 + c.b_bot4 * b4 + c.b_top10 * t10 + c.b_bot10 * b10
    t4 >= c.top4_limite && (s -= c.p_top4_excesso * (t4 - 2))
    return s
end

# --- Top-K -----------------------------------------------------------
mutable struct TopK
    k::Int
    itens::Vector{Tuple{Float64,Float64,Vector{Int}}}
end
TopK(k) = TopK(k, Vector{Tuple{Float64,Float64,Vector{Int}}}())

# Chave (score quantizado, dezenas). Ver core/models.py: as somas do score
# associam em ordem diferente em cada linguagem, gerando ruído de ~1e-15;
# quantizar em 9 casas torna o Top-K idêntico entre os backends.
const CASAS_ORDENACAO = 9
chave(x) = (round(x[1], digits = CASAS_ORDENACAO), x[3])

function push_topk!(t::TopK, score, reg, jogo)
    novo = (score, reg, copy(jogo))
    if length(t.itens) < t.k
        push!(t.itens, novo)
        sort!(t.itens, by = chave)
    elseif chave(novo) > chave(t.itens[1])
        t.itens[1] = novo
        sort!(t.itens, by = chave)
    end
end

ordenado(t::TopK) = sort(t.itens, by = x -> (-round(x[1], digits = CASAS_ORDENACAO), x[3]))

function montar_resposta(avaliados, aprovados, top::TopK, motivos, vistos, segundos,
                         extra = Dict{String,Any}())
    resp = Dict{String,Any}(
        "backend" => "julia",
        "avaliados" => avaliados,
        "aprovados" => aprovados,
        "segundos" => segundos,
        "top" => [Dict("numeros" => j, "score_analise" => s, "score_regional" => r)
                  for (s, r, j) in ordenado(top)],
        "motivos" => Dict(string(k) => v for (k, v) in motivos),
        "numeros_vistos" => sort(collect(vistos)),
    )
    merge!(resp, extra)
    return resp
end

# --- operações -------------------------------------------------------
function op_simulate(req::AbstractDict, c::Config)
    t0 = time()
    n = Int(getn(req, "n", 10000))
    topk = Int(getn(req, "top_k", 10))
    seed = Int(getn(req, "seed", 0))
    rng = MersenneTwister(seed == 0 ? 0xC0FFEE : seed)

    top = TopK(topk)
    motivos = Dict{Int,Int}()
    vistos = Set{Int}()
    aprovados = 0
    urna = collect(1:NMAX)
    jogo = zeros(Int, K)

    for _ in 1:n
        @inbounds for i in 1:K
            j = rand(rng, i:NMAX)
            urna[i], urna[j] = urna[j], urna[i]
            jogo[i] = urna[i]
        end
        sort!(jogo)

        cod, reg = validar(jogo, c)
        if cod == OK
            aprovados += 1
            union!(vistos, jogo)
            push_topk!(top, score_heuristico(jogo, c, reg), reg, jogo)
        else
            motivos[cod] = get(motivos, cod, 0) + 1
        end
    end

    # Estimativa da taxa de aprovação com intervalo de Wilson 95% (o de Wald
    # cobre menos do que promete com taxa pequena; ver ROADMAP-INFERENCIA.md)
    p_hat = n > 0 ? aprovados / n : 0.0
    z = 1.959963984540054
    centro = n > 0 ? (p_hat + z^2 / (2n)) / (1 + z^2 / n) : 0.0
    meia = n > 0 ? z * sqrt(max(p_hat * (1 - p_hat), 0.0) / n + z^2 / (4n^2)) / (1 + z^2 / n) : 0.0
    extra = Dict{String,Any}(
        "taxa_aprovacao" => p_hat,
        "ic95_inferior" => max(centro - meia, 0.0),
        "ic95_superior" => min(centro + meia, 1.0),
    )

    return montar_resposta(n, aprovados, top, motivos, vistos, time() - t0, extra)
end

function op_enumerate(req::AbstractDict, c::Config)
    t0 = time()
    pool = sort(unique(Int.(req["pool"])))
    topk = Int(getn(req, "top_k", 15))
    coletar = getn(req, "collect_reasons", false) === true
    excluir = Set{Vector{Int}}(Vector{Int}.(getn(req, "exclude", [])))

    top = TopK(topk)
    motivos = Dict{Int,Int}()
    vistos = Set{Int}()
    avaliados = aprovados = 0

    P = length(pool)
    if P >= K
        # avanço lexicográfico dos índices — O(C(P,6)), sem alocar a lista toda
        idx = collect(1:K)
        jogo = zeros(Int, K)
        while true
            avaliados += 1
            @inbounds for i in 1:K
                jogo[i] = pool[idx[i]]
            end

            if !(jogo in excluir)
                cod, reg = validar(jogo, c)
                if cod == OK
                    aprovados += 1
                    union!(vistos, jogo)
                    push_topk!(top, score_heuristico(jogo, c, reg), reg, jogo)
                elseif coletar
                    motivos[cod] = get(motivos, cod, 0) + 1
                end
            end

            i = K
            while i >= 1 && idx[i] == P - K + i
                i -= 1
            end
            i < 1 && break
            idx[i] += 1
            for j in (i+1):K
                idx[j] = idx[j-1] + 1
            end
        end
    end

    return montar_resposta(avaliados, aprovados, top, motivos, vistos, time() - t0)
end

# --- main ------------------------------------------------------------
function main()
    entrada = read(stdin, String)
    if isempty(strip(entrada))
        println(JSON.json(Dict("erro" => "requisicao vazia")))
        return
    end

    req = JSON.parse(entrada)
    op = get(req, "op", "")

    if op == "ping"
        println(JSON.json(Dict("backend" => "julia", "ok" => true)))
        return
    end

    c = carregar_config(req["config"])

    if op == "simulate"
        println(JSON.json(op_simulate(req, c)))
    elseif op == "enumerate"
        println(JSON.json(op_enumerate(req, c)))
    else
        println(JSON.json(Dict("erro" => "op desconhecida: $op")))
    end
end

main()
