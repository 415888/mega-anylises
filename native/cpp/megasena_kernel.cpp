// =====================================================================
// megasena_kernel — backend C++ para enumeração combinatória e Monte Carlo
//
// Protocolo: lê uma requisição JSON em stdin, escreve uma resposta JSON em
// stdout. Sem dependências externas (parser JSON minimalista embutido), de
// modo que basta um g++/clang++ com C++17.
//
//   Requisição:
//   { "op": "enumerate" | "simulate" | "ping",
//     "pool": [1,2,...], "top_k": 15, "n": 100000, "seed": 42,
//     "exclude": [[1,2,3,4,5,6], ...], "collect_reasons": true,
//     "config": { "rules": {...}, "score": {...}, "pesos_frequencia": [...] } }
//
//   Resposta:
//   { "backend":"cpp", "avaliados":N, "aprovados":M,
//     "top":[{"numeros":[...],"score_analise":x,"score_regional":y}],
//     "motivos":{"<codigo>":contagem}, "numeros_vistos":[...],
//     "segundos":t }
//
// As REGRAS são reimplementadas aqui, mas todos os PARÂMETROS chegam do
// Python via `config`. Os códigos de motivo seguem core/reasons.py.
// =====================================================================

#include <algorithm>
#include <array>
#include <chrono>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <map>
#include <memory>
#include <random>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

// ---------------------------------------------------------------------
// JSON minimalista
// ---------------------------------------------------------------------
namespace mj {

struct Value;
using Object = std::map<std::string, Value>;
using Array = std::vector<Value>;

struct Value {
    enum Type { NUL, BOOL, NUM, STR, ARR, OBJ } type = NUL;
    bool b = false;
    double num = 0.0;
    std::string str;
    Array arr;
    Object obj;

    bool has(const std::string& k) const {
        return type == OBJ && obj.find(k) != obj.end();
    }
    const Value& at(const std::string& k) const {
        static const Value empty;
        auto it = obj.find(k);
        return it == obj.end() ? empty : it->second;
    }
    double as_num(double dflt = 0.0) const { return type == NUM ? num : dflt; }
    long long as_int(long long dflt = 0) const {
        return type == NUM ? static_cast<long long>(num) : dflt;
    }
    bool as_bool(bool dflt = false) const { return type == BOOL ? b : dflt; }
    bool is_null() const { return type == NUL; }
};

class Parser {
public:
    explicit Parser(const std::string& s) : s_(s) {}

    Value parse() {
        skip();
        return value();
    }

private:
    const std::string& s_;
    size_t i_ = 0;

    void skip() {
        while (i_ < s_.size() && std::isspace(static_cast<unsigned char>(s_[i_]))) ++i_;
    }

    Value value() {
        skip();
        if (i_ >= s_.size()) return Value{};
        char c = s_[i_];
        if (c == '{') return object();
        if (c == '[') return array();
        if (c == '"') { Value v; v.type = Value::STR; v.str = string(); return v; }
        if (c == 't' || c == 'f') return boolean();
        if (c == 'n') { i_ += 4; return Value{}; }
        return number();
    }

    Value object() {
        Value v; v.type = Value::OBJ;
        ++i_;  // '{'
        skip();
        if (i_ < s_.size() && s_[i_] == '}') { ++i_; return v; }
        while (i_ < s_.size()) {
            skip();
            std::string key = string();
            skip();
            if (i_ < s_.size() && s_[i_] == ':') ++i_;
            v.obj[key] = value();
            skip();
            if (i_ < s_.size() && s_[i_] == ',') { ++i_; continue; }
            if (i_ < s_.size() && s_[i_] == '}') { ++i_; break; }
            break;
        }
        return v;
    }

    Value array() {
        Value v; v.type = Value::ARR;
        ++i_;  // '['
        skip();
        if (i_ < s_.size() && s_[i_] == ']') { ++i_; return v; }
        while (i_ < s_.size()) {
            v.arr.push_back(value());
            skip();
            if (i_ < s_.size() && s_[i_] == ',') { ++i_; continue; }
            if (i_ < s_.size() && s_[i_] == ']') { ++i_; break; }
            break;
        }
        return v;
    }

    std::string string() {
        std::string out;
        if (i_ >= s_.size() || s_[i_] != '"') return out;
        ++i_;
        while (i_ < s_.size() && s_[i_] != '"') {
            if (s_[i_] == '\\' && i_ + 1 < s_.size()) {
                ++i_;
                char e = s_[i_];
                switch (e) {
                    case 'n': out += '\n'; break;
                    case 't': out += '\t'; break;
                    case 'r': out += '\r'; break;
                    case 'b': out += '\b'; break;
                    case 'f': out += '\f'; break;
                    case 'u': {
                        // mantém o escape bruto: chaves do protocolo são ASCII
                        out += "\\u";
                        for (int k = 0; k < 4 && i_ + 1 < s_.size(); ++k) out += s_[++i_];
                        break;
                    }
                    default: out += e;
                }
                ++i_;
            } else {
                out += s_[i_++];
            }
        }
        if (i_ < s_.size()) ++i_;  // '"'
        return out;
    }

    Value boolean() {
        Value v; v.type = Value::BOOL;
        if (s_.compare(i_, 4, "true") == 0) { v.b = true; i_ += 4; }
        else { v.b = false; i_ += 5; }
        return v;
    }

    Value number() {
        size_t start = i_;
        while (i_ < s_.size() &&
               (std::isdigit(static_cast<unsigned char>(s_[i_])) || s_[i_] == '-' ||
                s_[i_] == '+' || s_[i_] == '.' || s_[i_] == 'e' || s_[i_] == 'E')) {
            ++i_;
        }
        Value v; v.type = Value::NUM;
        v.num = std::strtod(s_.substr(start, i_ - start).c_str(), nullptr);
        return v;
    }
};

}  // namespace mj

// ---------------------------------------------------------------------
// Configuração (espelha core/rules.py::RuleSet e core/scoring.py)
// ---------------------------------------------------------------------
constexpr int NMAX = 60;
constexpr int K = 6;

struct Config {
    // pertencimento por dezena (índice 1..60)
    std::array<bool, NMAX + 1> primo{};
    std::array<bool, NMAX + 1> virada{};
    std::array<bool, NMAX + 1> dez{};
    std::array<bool, NMAX + 1> mais12{};
    std::array<bool, NMAX + 1> menos12{};
    std::array<bool, NMAX + 1> top4{};
    std::array<bool, NMAX + 1> top10{};
    std::array<bool, NMAX + 1> bot4{};
    std::array<bool, NMAX + 1> bot10{};

    std::array<int, NMAX + 1> linha{};
    std::array<int, NMAX + 1> coluna{};
    std::array<int, NMAX + 1> quadrante{};
    std::array<int, NMAX + 1> quadrante12{};  // 0..11: moldura x canto
    std::array<int, NMAX + 1> regiao_id{};
    std::array<double, NMAX + 1> peso_regiao{};
    std::array<double, NMAX + 1> peso_freq{};

    int max_por_linha = 4;
    int max_por_quadrante = 4;
    int max_quadrantes_vazios = 2;
    int max_por_coluna = 2;
    std::vector<int> colunas_com_par_permitidas{1, 2};
    int max_consecutivos = 3;
    int max_por_regiao = 4;
    int min_regioes_distintas = 2;
    int max_por_diagonal = 4;
    int max_quadrantes12_vazios = 9;
    int min_faixas = 1, max_faixas = 6, max_primos = 6;  // perfil comum
    int virada_min = 1, virada_max = 2;
    int min_mais12 = 1, min_menos12 = 1, min_top10 = 1;
    double score_regional_minimo = 6.5;
    int impares_exato = -1;  // -1 = desligado
    int primos_exato = -1;   // -1 = desligado

    // padrões válidos codificados como i*100 + p*10 + r
    std::array<bool, 1000> padrao_ok{};

    // coeficientes do score
    double w_reg = 1.0, w_hist = 0.8;
    double b_dez = 0.35, b_virada = 0.55, b_menos12 = 0.25, p_mais12 = 0.20;
    double b_top4 = 0.30, b_bot4 = 0.30, b_top10 = 0.10, b_bot10 = 0.10;
    double p_top4_excesso = 0.10;
    int top4_limite = 3;
};

static void marcar(std::array<bool, NMAX + 1>& dest, const mj::Value& arr) {
    dest.fill(false);
    if (arr.type != mj::Value::ARR) return;
    for (const auto& v : arr.arr) {
        int n = static_cast<int>(v.as_int());
        if (n >= 1 && n <= NMAX) dest[n] = true;
    }
}

template <typename T, size_t N>
static void preencher(std::array<T, N>& dest, const mj::Value& arr) {
    if (arr.type != mj::Value::ARR) return;
    for (size_t i = 0; i < arr.arr.size() && i + 1 < N; ++i) {
        dest[i + 1] = static_cast<T>(arr.arr[i].as_num());
    }
}

static Config carregar_config(const mj::Value& root) {
    Config c;
    const mj::Value& cfg = root.at("config");
    const mj::Value& r = cfg.at("rules");
    const mj::Value& s = cfg.at("score");

    marcar(c.primo, r.at("primos"));
    marcar(c.virada, r.at("virada"));
    marcar(c.dez, r.at("dez_nao_caiu"));
    marcar(c.mais12, r.at("mais12"));
    marcar(c.menos12, r.at("menos12"));
    marcar(c.top4, r.at("top4"));
    marcar(c.top10, r.at("top10"));
    marcar(c.bot4, r.at("bot4"));
    marcar(c.bot10, r.at("bot10"));

    preencher(c.linha, r.at("linha"));
    preencher(c.coluna, r.at("coluna"));
    preencher(c.quadrante, r.at("quadrante"));
    preencher(c.quadrante12, r.at("quadrante12"));
    preencher(c.regiao_id, r.at("regiao_id"));
    preencher(c.peso_regiao, r.at("peso_regiao_por_numero"));
    preencher(c.peso_freq, cfg.at("pesos_frequencia"));

    auto geti = [&](const char* k, int d) {
        return r.has(k) ? static_cast<int>(r.at(k).as_int(d)) : d;
    };
    auto getd = [&](const char* k, double d) {
        return r.has(k) ? r.at(k).as_num(d) : d;
    };

    c.max_por_linha = geti("max_por_linha", c.max_por_linha);
    c.max_por_quadrante = geti("max_por_quadrante", c.max_por_quadrante);
    c.max_quadrantes_vazios = geti("max_quadrantes_vazios", c.max_quadrantes_vazios);
    c.max_por_coluna = geti("max_por_coluna", c.max_por_coluna);
    c.max_consecutivos = geti("max_consecutivos", c.max_consecutivos);
    c.max_por_regiao = geti("max_por_regiao", c.max_por_regiao);
    c.min_regioes_distintas = geti("min_regioes_distintas", c.min_regioes_distintas);
    c.max_por_diagonal = geti("max_por_diagonal", c.max_por_diagonal);
    c.max_quadrantes12_vazios = geti("max_quadrantes12_vazios", c.max_quadrantes12_vazios);
    c.min_faixas = geti("min_faixas", c.min_faixas);
    c.max_faixas = geti("max_faixas", c.max_faixas);
    c.max_primos = geti("max_primos", c.max_primos);
    c.virada_min = geti("virada_min", c.virada_min);
    c.virada_max = geti("virada_max", c.virada_max);
    c.min_mais12 = geti("min_mais12", c.min_mais12);
    c.min_menos12 = geti("min_menos12", c.min_menos12);
    c.min_top10 = geti("min_top10", c.min_top10);
    c.score_regional_minimo = getd("score_regional_minimo", c.score_regional_minimo);

    if (r.has("impares_exato") && !r.at("impares_exato").is_null()) {
        c.impares_exato = static_cast<int>(r.at("impares_exato").as_int(-1));
    }
    if (r.has("primos_exato") && !r.at("primos_exato").is_null()) {
        c.primos_exato = static_cast<int>(r.at("primos_exato").as_int(-1));
    }

    if (r.has("colunas_com_par_permitidas")) {
        c.colunas_com_par_permitidas.clear();
        for (const auto& v : r.at("colunas_com_par_permitidas").arr) {
            c.colunas_com_par_permitidas.push_back(static_cast<int>(v.as_int()));
        }
    }

    c.padrao_ok.fill(false);
    for (const auto& p : r.at("padroes_validos").arr) {
        if (p.type == mj::Value::ARR && p.arr.size() == 3) {
            int i = static_cast<int>(p.arr[0].as_int());
            int q = static_cast<int>(p.arr[1].as_int());
            int t = static_cast<int>(p.arr[2].as_int());
            if (i >= 0 && i < 10 && q >= 0 && q < 10 && t >= 0 && t < 10) {
                c.padrao_ok[i * 100 + q * 10 + t] = true;
            }
        }
    }

    auto gets = [&](const char* k, double d) {
        return s.has(k) ? s.at(k).as_num(d) : d;
    };
    c.w_reg = gets("w_reg", c.w_reg);
    c.w_hist = gets("w_hist", c.w_hist);
    c.b_dez = gets("b_dez", c.b_dez);
    c.b_virada = gets("b_virada", c.b_virada);
    c.b_menos12 = gets("b_menos12", c.b_menos12);
    c.p_mais12 = gets("p_mais12", c.p_mais12);
    c.b_top4 = gets("b_top4", c.b_top4);
    c.b_bot4 = gets("b_bot4", c.b_bot4);
    c.b_top10 = gets("b_top10", c.b_top10);
    c.b_bot10 = gets("b_bot10", c.b_bot10);
    c.p_top4_excesso = gets("p_top4_excesso", c.p_top4_excesso);
    c.top4_limite = static_cast<int>(gets("top4_limite", c.top4_limite));

    return c;
}

// ---------------------------------------------------------------------
// Regras — códigos idênticos a core/reasons.py::Motivo
// ---------------------------------------------------------------------
enum Motivo {
    OK = 0, QUANTIDADE = 1, INTERVALO = 2, REPETIDO = 3, PA_CONSECUTIVA = 4,
    LINHA_EXCEDIDA = 5, QUADRANTE_EXCEDIDO = 6, QUADRANTES_VAZIOS = 7,
    VIRADA = 8, MAIS_12M = 9, MENOS_12M = 10, TOP10 = 11, BOTTOM10 = 12,
    COLUNA_EXCEDIDA = 13, COLUNAS_COM_PAR = 14, PADRAO_INVALIDO = 15,
    IMPARES_EXATO = 16, REGIAO_UNICA = 17, REGIAO_CONCENTRADA = 18,
    SCORE_REGIONAL_BAIXO = 19, DIAGONAL_EXCEDIDA = 20,
    FAIXAS = 21, PRIMOS_EXCEDIDOS = 22, QUADRANTES_12_VAZIOS = 23
};

// `jogo` deve estar ordenado crescentemente.
static int validar(const int* jogo, const Config& c, double& score_reg_out) {
    // PA de razão 1
    int run = 1;
    for (int i = 1; i < K; ++i) {
        if (jogo[i] == jogo[i - 1] + 1) {
            if (++run >= c.max_consecutivos) return PA_CONSECUTIVA;
        } else {
            run = 1;
        }
    }

    // linhas
    int cl[8] = {0};
    for (int i = 0; i < K; ++i) ++cl[c.linha[jogo[i]]];
    for (int i = 0; i < 8; ++i) if (cl[i] > c.max_por_linha) return LINHA_EXCEDIDA;

    // quadrantes
    int cq[5] = {0};
    for (int i = 0; i < K; ++i) ++cq[c.quadrante[jogo[i]]];
    int vazios = 0;
    for (int q = 1; q <= 4; ++q) {
        if (cq[q] > c.max_por_quadrante) return QUADRANTE_EXCEDIDO;
        if (cq[q] == 0) ++vazios;
    }
    if (vazios > c.max_quadrantes_vazios) return QUADRANTES_VAZIOS;

    // conjuntos históricos
    int n_vir = 0, n_mais = 0, n_menos = 0, n_freq = 0;
    int n_t4 = 0, n_b4 = 0, n_dez = 0, n_primo = 0, n_par_np = 0;
    for (int i = 0; i < K; ++i) {
        int n = jogo[i];
        n_vir += c.virada[n];
        n_mais += c.mais12[n];
        n_menos += c.menos12[n];
        n_freq += (c.top10[n] || c.bot10[n]) ? 1 : 0;
        n_t4 += c.top4[n];
        n_b4 += c.bot4[n];
        n_dez += c.dez[n];
        if (c.primo[n]) ++n_primo;
        else if (n % 2 == 0) ++n_par_np;
    }

    if (n_vir < c.virada_min || n_vir > c.virada_max) return VIRADA;
    if (n_mais < c.min_mais12) return MAIS_12M;
    if (n_menos < c.min_menos12) return MENOS_12M;
    if (n_freq < c.min_top10) return TOP10;

    // colunas
    int cc[12] = {0};
    for (int i = 0; i < K; ++i) ++cc[c.coluna[jogo[i]]];
    int com_par = 0;
    for (int i = 0; i < 12; ++i) {
        if (cc[i] > c.max_por_coluna) return COLUNA_EXCEDIDA;
        if (cc[i] == 2) ++com_par;
    }
    bool col_ok = false;
    for (int v : c.colunas_com_par_permitidas) if (com_par == v) col_ok = true;
    if (!col_ok) return COLUNAS_COM_PAR;

    // padrão (impNP, parNP, primos)
    int imp_np = K - n_primo - n_par_np;
    if (!c.padrao_ok[imp_np * 100 + n_par_np * 10 + n_primo]) return PADRAO_INVALIDO;
    int n_impar = 0;  // regra 10: todas as ímpares, primos incluídos
    for (int i = 0; i < K; ++i) if (jogo[i] % 2 == 1) ++n_impar;
    if (c.impares_exato >= 0 && n_impar != c.impares_exato) {
        return IMPARES_EXATO;
    }
    if (c.primos_exato >= 0 && n_primo != c.primos_exato) return IMPARES_EXATO;

    // regiões
    int cr[16] = {0};
    int distintas = 0;
    for (int i = 0; i < K; ++i) {
        int rid = c.regiao_id[jogo[i]];
        if (cr[rid]++ == 0) ++distintas;
    }
    if (distintas < c.min_regioes_distintas) return REGIAO_UNICA;
    for (int i = 0; i < 16; ++i) if (cr[i] >= c.max_por_regiao) return REGIAO_CONCENTRADA;

    double reg = 0.0;
    for (int i = 0; i < K; ++i) reg += c.peso_regiao[jogo[i]];
    // mesma tolerância de core/constants.py::TOLERANCIA_SCORE
    if (reg < c.score_regional_minimo - 1e-9) { score_reg_out = reg; return SCORE_REGIONAL_BAIXO; }

    score_reg_out = reg;

    // diagonais: ↘ coluna+linha constante, ↙ coluna-linha constante
    int dd1[20] = {0}, dd2[20] = {0};
    for (int i = 0; i < K; ++i) {
        int x = c.coluna[jogo[i]], y = c.linha[jogo[i]];
        if (++dd1[x + y] > c.max_por_diagonal) return DIAGONAL_EXCEDIDA;
        if (++dd2[x - y + 6] > c.max_por_diagonal) return DIAGONAL_EXCEDIDA;
    }

    // perfil comum: linhas da cartela ocupadas e máximo de primos
    int faixas = 0;
    for (int i = 0; i < 8; ++i) if (cl[i] > 0) ++faixas;
    if (faixas < c.min_faixas || faixas > c.max_faixas) return FAIXAS;
    if (n_primo > c.max_primos) return PRIMOS_EXCEDIDOS;

    // 12 quadrantes (3 molduras x 4 cantos): quantos ficam sem dezena
    unsigned ocupados = 0;
    for (int i = 0; i < K; ++i) ocupados |= 1u << c.quadrante12[jogo[i]];
    int vazios12 = 12;
    for (; ocupados; ocupados &= ocupados - 1) --vazios12;
    if (vazios12 > c.max_quadrantes12_vazios) return QUADRANTES_12_VAZIOS;
    return OK;
}

static double score_heuristico(const int* jogo, const Config& c, double reg) {
    double s = c.w_reg * reg;
    double hist = 0.0;
    int n_dez = 0, n_vir = 0, n_menos = 0, n_mais = 0;
    int t4 = 0, b4 = 0, t10 = 0, b10 = 0;
    for (int i = 0; i < K; ++i) {
        int n = jogo[i];
        hist += c.peso_freq[n];
        n_dez += c.dez[n];
        n_vir += c.virada[n];
        n_menos += c.menos12[n];
        n_mais += c.mais12[n];
        t4 += c.top4[n];
        b4 += c.bot4[n];
        t10 += c.top10[n];
        b10 += c.bot10[n];
    }
    s += c.w_hist * hist;
    s += c.b_dez * n_dez + c.b_virada * n_vir + c.b_menos12 * n_menos;
    s -= c.p_mais12 * n_mais;
    s += c.b_top4 * t4 + c.b_bot4 * b4 + c.b_top10 * t10 + c.b_bot10 * b10;
    if (t4 >= c.top4_limite) s -= c.p_top4_excesso * (t4 - 2);
    return s;
}

// ---------------------------------------------------------------------
// Top-K por min-heap
// ---------------------------------------------------------------------
struct Item {
    double score;
    double reg;
    std::array<int, K> nums;
    bool operator>(const Item& o) const { return score > o.score; }
};

// Chave de ordenação (score quantizado, dezenas). Ver core/models.py:
// as somas do score associam em ordem diferente em cada linguagem, gerando
// ruído de ~1e-15; quantizar em 9 casas torna o Top-K idêntico entre backends.
constexpr double ESCALA_ORDENACAO = 1e9;

static double quantizar(double s) {
    return std::floor(s * ESCALA_ORDENACAO + 0.5) / ESCALA_ORDENACAO;
}

static bool menor_que(const Item& a, const Item& b) {
    const double qa = quantizar(a.score), qb = quantizar(b.score);
    if (qa != qb) return qa < qb;
    return a.nums < b.nums;
}

struct MinHeap {
    std::vector<Item> v;
    size_t k;
    explicit MinHeap(size_t k_) : k(k_) {}

    // comparador "maior" => std::push_heap monta um min-heap
    static bool cmp(const Item& a, const Item& b) { return menor_que(b, a); }

    void push(const Item& it) {
        if (v.size() < k) {
            v.push_back(it);
            std::push_heap(v.begin(), v.end(), cmp);
        } else if (!v.empty() && menor_que(v.front(), it)) {
            std::pop_heap(v.begin(), v.end(), cmp);
            v.back() = it;
            std::push_heap(v.begin(), v.end(), cmp);
        }
    }

    std::vector<Item> sorted_desc() {
        std::vector<Item> out = v;
        std::sort(out.begin(), out.end(), [](const Item& a, const Item& b) {
            const double qa = quantizar(a.score), qb = quantizar(b.score);
            if (qa != qb) return qa > qb;
            return a.nums < b.nums;
        });
        return out;
    }
};

// ---------------------------------------------------------------------
// Serialização da resposta
// ---------------------------------------------------------------------
static std::string montar_resposta(const std::string& backend, long long avaliados,
                                   long long aprovados, std::vector<Item> top,
                                   const std::unordered_map<int, long long>& motivos,
                                   const std::array<bool, NMAX + 1>& vistos,
                                   double segundos) {
    std::ostringstream o;
    // 17 dígitos significativos = round-trip exato de double -> texto -> double.
    // Com menos que isso o score perde ~1e-8 e a paridade com o Python quebra.
    o.precision(17);
    o << "{\"backend\":\"" << backend << "\",\"avaliados\":" << avaliados
      << ",\"aprovados\":" << aprovados << ",\"segundos\":" << segundos << ",\"top\":[";
    for (size_t i = 0; i < top.size(); ++i) {
        if (i) o << ',';
        o << "{\"numeros\":[";
        for (int j = 0; j < K; ++j) {
            if (j) o << ',';
            o << top[i].nums[j];
        }
        o << "],\"score_analise\":" << top[i].score
          << ",\"score_regional\":" << top[i].reg << '}';
    }
    o << "],\"motivos\":{";
    bool first = true;
    for (const auto& kv : motivos) {
        if (!first) o << ',';
        first = false;
        o << '"' << kv.first << "\":" << kv.second;
    }
    o << "},\"numeros_vistos\":[";
    first = true;
    for (int n = 1; n <= NMAX; ++n) {
        if (!vistos[n]) continue;
        if (!first) o << ',';
        first = false;
        o << n;
    }
    o << "]}";
    return o.str();
}

// ---------------------------------------------------------------------
// Operações
// ---------------------------------------------------------------------
static std::string op_enumerate(const mj::Value& root, const Config& c) {
    auto t0 = std::chrono::steady_clock::now();

    std::vector<int> pool;
    for (const auto& v : root.at("pool").arr) {
        int n = static_cast<int>(v.as_int());
        if (n >= 1 && n <= NMAX) pool.push_back(n);
    }
    std::sort(pool.begin(), pool.end());
    pool.erase(std::unique(pool.begin(), pool.end()), pool.end());

    const size_t P = pool.size();
    const size_t topk = static_cast<size_t>(std::max<long long>(1, root.at("top_k").as_int(15)));
    const bool coletar = root.at("collect_reasons").as_bool(false);

    // combinações já salvas: chave de 64 bits por bitmask das dezenas
    std::vector<uint64_t> excluidos;
    for (const auto& e : root.at("exclude").arr) {
        uint64_t mask = 0;
        for (const auto& v : e.arr) {
            int n = static_cast<int>(v.as_int());
            if (n >= 1 && n <= NMAX) mask |= (1ULL << (n - 1));
        }
        excluidos.push_back(mask);
    }
    std::sort(excluidos.begin(), excluidos.end());

    MinHeap heap(topk);
    std::unordered_map<int, long long> motivos;
    std::array<bool, NMAX + 1> vistos{};
    vistos.fill(false);
    long long avaliados = 0, aprovados = 0;

    if (P >= K) {
        std::array<int, K> idx{};
        for (int i = 0; i < K; ++i) idx[i] = i;

        while (true) {
            ++avaliados;
            std::array<int, K> jogo{};
            uint64_t mask = 0;
            for (int i = 0; i < K; ++i) {
                jogo[i] = pool[idx[i]];
                mask |= (1ULL << (jogo[i] - 1));
            }

            bool pular = std::binary_search(excluidos.begin(), excluidos.end(), mask);
            if (!pular) {
                double reg = 0.0;
                int m = validar(jogo.data(), c, reg);
                if (m == OK) {
                    ++aprovados;
                    for (int i = 0; i < K; ++i) vistos[jogo[i]] = true;
                    Item it{score_heuristico(jogo.data(), c, reg), reg, jogo};
                    heap.push(it);
                } else if (coletar) {
                    ++motivos[m];
                }
            }

            // próxima combinação lexicográfica
            int i = K - 1;
            while (i >= 0 && idx[i] == static_cast<int>(P - K + i)) --i;
            if (i < 0) break;
            ++idx[i];
            for (int j = i + 1; j < K; ++j) idx[j] = idx[j - 1] + 1;
        }
    }

    double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    return montar_resposta("cpp", avaliados, aprovados, heap.sorted_desc(), motivos, vistos, secs);
}

static std::string op_simulate(const mj::Value& root, const Config& c) {
    auto t0 = std::chrono::steady_clock::now();

    const long long n = root.at("n").as_int(10000);
    const size_t topk = static_cast<size_t>(std::max<long long>(1, root.at("top_k").as_int(10)));
    const long long seed = root.at("seed").as_int(0);

    std::mt19937_64 rng(static_cast<uint64_t>(seed ? seed : 0xC0FFEEULL));
    MinHeap heap(topk);
    std::unordered_map<int, long long> motivos;
    std::array<bool, NMAX + 1> vistos{};
    vistos.fill(false);
    long long aprovados = 0;

    std::array<int, NMAX> urna{};
    for (int i = 0; i < NMAX; ++i) urna[i] = i + 1;

    for (long long it = 0; it < n; ++it) {
        // Fisher-Yates parcial: K primeiras posições
        for (int i = 0; i < K; ++i) {
            std::uniform_int_distribution<int> d(i, NMAX - 1);
            std::swap(urna[i], urna[d(rng)]);
        }
        std::array<int, K> jogo{};
        for (int i = 0; i < K; ++i) jogo[i] = urna[i];
        std::sort(jogo.begin(), jogo.end());

        double reg = 0.0;
        int m = validar(jogo.data(), c, reg);
        if (m == OK) {
            ++aprovados;
            for (int i = 0; i < K; ++i) vistos[jogo[i]] = true;
            heap.push(Item{score_heuristico(jogo.data(), c, reg), reg, jogo});
        } else {
            ++motivos[m];
        }
    }

    double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    return montar_resposta("cpp", n, aprovados, heap.sorted_desc(), motivos, vistos, secs);
}

// ---------------------------------------------------------------------
int main() {
    std::ios::sync_with_stdio(false);
    std::ostringstream buf;
    buf << std::cin.rdbuf();
    const std::string entrada = buf.str();

    if (entrada.empty()) {
        std::cout << "{\"erro\":\"requisicao vazia\"}" << std::endl;
        return 1;
    }

    mj::Parser parser(entrada);
    mj::Value root = parser.parse();
    const std::string op = root.at("op").str;

    if (op == "ping") {
        std::cout << "{\"backend\":\"cpp\",\"ok\":true}" << std::endl;
        return 0;
    }

    Config c = carregar_config(root);

    if (op == "enumerate") {
        std::cout << op_enumerate(root, c) << std::endl;
    } else if (op == "simulate") {
        std::cout << op_simulate(root, c) << std::endl;
    } else {
        std::cout << "{\"erro\":\"op desconhecida\"}" << std::endl;
        return 1;
    }
    return 0;
}
