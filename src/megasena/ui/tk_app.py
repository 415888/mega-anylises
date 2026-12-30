"""GUI Tkinter — hub do projeto.

Diferenças em relação ao app original:
  * nenhuma regra ou score vive aqui; tudo vem de `MegaSenaEngine`;
  * buscas rodam em thread separada (a UI não congela mais em pools grandes);
  * seletor de backend (Python / C++ / Julia) no topo;
  * botões de análise estatística e gráficos integrados na mesma janela.
"""

from __future__ import annotations

import queue
import re
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .. import config
from ..backends import BackendIndisponivel, nomes_disponiveis
from ..core.constants import COLS, PRIMOS, ROWS, UNIVERSO
from ..core.geometry import indice_grid
from ..engine import MegaSenaEngine

INTERVALO_PISCA_MS = 450
ESPESSURA_TRACO = 4
CORES = {
    "primo": ("yellow", "black"),
    "par": ("#1f4e9c", "white"),
    "impar": ("#b32020", "white"),
    "apagado": ("black", "white"),
    "faixa": "#ffe6e6",
    "fundo": "white",
}


class MegaSenaApp:
    def __init__(self, engine: MegaSenaEngine | None = None):
        self.engine = engine or MegaSenaEngine()
        self.engine.sincronizar_virada()
        self.ultimo_jogo: list[int] | None = None

        self._pisca = {"ativo": False, "ligado": False, "nums": [], "modo": "jogo"}
        self._fila: queue.Queue = queue.Queue()
        self._ocupado = False

        self.root = tk.Tk()
        self.root.title("Mega-Sena — Matriz Cartesiana (poliglota)")
        self.root.geometry("980x1000")
        self.root.configure(bg=CORES["fundo"])

        self._montar()
        self._drenar_fila()
        self._status(
            f"{len(self.engine.repo)} jogos carregados | backend: {self.engine.backend.nome}",
            "black",
        )

    def run(self) -> None:
        self.root.mainloop()

    # ==================================================================
    # Construção da interface
    # ==================================================================
    def _montar(self) -> None:
        tk.Label(
            self.root, text="MEGA-SENA", bg="#2f5597", fg="white",
            font=("Arial", 13, "bold"), height=2,
        ).pack(fill="x")

        self._montar_barra_backend()
        self._montar_matriz()
        self._montar_entrada()
        self._montar_busca()
        self._montar_acoes()

        self.progresso = ttk.Progressbar(self.root, mode="indeterminate")
        self.progresso.pack(fill="x", padx=12, pady=(6, 0))

        self.status_var = tk.StringVar()
        self.status_lbl = tk.Label(
            self.root, textvariable=self.status_var, bg=CORES["fundo"],
            font=("Arial", 10), wraplength=940, justify="left",
        )
        self.status_lbl.pack(pady=8, padx=12, fill="x")

    def _montar_barra_backend(self) -> None:
        barra = tk.Frame(self.root, bg=CORES["fundo"])
        barra.pack(fill="x", padx=12, pady=(8, 0))

        tk.Label(barra, text="Backend de cálculo:", bg=CORES["fundo"],
                 font=("Arial", 10, "bold")).pack(side="left")

        disponiveis = nomes_disponiveis()
        self.var_backend = tk.StringVar(value=self.engine.backend.nome)
        self.combo_backend = ttk.Combobox(
            barra, textvariable=self.var_backend, values=disponiveis,
            state="readonly", width=12,
        )
        self.combo_backend.pack(side="left", padx=8)
        self.combo_backend.bind("<<ComboboxSelected>>", self._trocar_backend)

        indisponiveis = [n for n in ("cpp", "julia") if n not in disponiveis]
        if indisponiveis:
            tk.Label(
                barra, text=f"(indisponível: {', '.join(indisponiveis)} — veja 'Diagnóstico')",
                bg=CORES["fundo"], fg="#888", font=("Arial", 9),
            ).pack(side="left", padx=6)

        tk.Button(barra, text="Diagnóstico", command=self._mostrar_diagnostico,
                  font=("Arial", 9)).pack(side="right")

    def _montar_matriz(self) -> None:
        # As dezenas ficam nas linhas/colunas pares da grade; as ímpares são os
        # vãos, todos da mesma largura, por onde passam os traços.
        frame = tk.Frame(self.root, bg=CORES["fundo"])
        frame.pack(pady=12)
        for vao in range(1, ROWS * 2 - 1, 2):
            frame.grid_rowconfigure(vao, minsize=ESPESSURA_TRACO)
        for vao in range(1, COLS * 2 - 1, 2):
            frame.grid_columnconfigure(vao, minsize=ESPESSURA_TRACO)

        self.celulas: dict[int, tk.Label] = {}
        self.bg_padrao: dict[int, str] = {}

        for n in UNIVERSO:
            i, j = indice_grid(n)
            bg = CORES["faixa"] if (i in (1, 4) or j in (1, 8)) else CORES["fundo"]
            self.bg_padrao[n] = bg
            lbl = tk.Label(
                frame, text=f"{n}", width=4, height=2, bg=bg, fg="black",
                relief="solid", borderwidth=1, font=("Arial", 9, "bold"),
            )
            lbl.grid(row=i * 2, column=j * 2, sticky="nsew")
            lbl.bind("<Button-1>", lambda _e, num=n: self._alternar_dezena(num))
            self.celulas[n] = lbl

        # eixos entre 5|6 e 30|31
        self._traco(frame, row=0, column=9, rowspan=ROWS * 2 - 1)
        self._traco(frame, row=5, column=0, columnspan=COLS * 2 - 1)
        self._retangulo(frame, i0=1, j0=1, h=4, w=8)  # submatriz 4x8
        self._retangulo(frame, i0=2, j0=2, h=2, w=6)  # centro 2x6: 23 a 28 e 33 a 38

    @staticmethod
    def _traco(frame: tk.Frame, **grade: int) -> None:
        tk.Frame(frame, bg="black", width=ESPESSURA_TRACO, height=ESPESSURA_TRACO).grid(
            sticky="nsew", **grade)

    def _retangulo(self, frame: tk.Frame, i0: int, j0: int, h: int, w: int) -> None:
        """Contorno de h linhas por w colunas a partir da célula (i0, j0)."""
        topo, base = i0 * 2 - 1, (i0 + h) * 2 - 1
        esq, dir_ = j0 * 2 - 1, (j0 + w) * 2 - 1
        for linha in (topo, base):
            self._traco(frame, row=linha, column=esq, columnspan=dir_ - esq + 1)
        for coluna in (esq, dir_):
            self._traco(frame, row=topo, column=coluna, rowspan=base - topo + 1)

    def _montar_entrada(self) -> None:
        bloco = tk.Frame(self.root, bg=CORES["fundo"])
        bloco.pack(pady=4)

        tk.Label(bloco, text="Jogo (6 dezenas):", bg=CORES["fundo"]).grid(row=0, column=0, padx=6)
        self.entry_jogo = tk.Entry(bloco, width=42, font=("Arial", 10))
        self.entry_jogo.grid(row=0, column=1, padx=6)
        self.entry_jogo.bind("<Return>", lambda _e: self.validar_jogo())

        tk.Button(bloco, text="Validar / Marcar", bg="#2f5597", fg="white", width=16,
                  font=("Arial", 10, "bold"), command=self.validar_jogo).grid(row=0, column=2, padx=6)
        tk.Button(bloco, text="Limpar", width=8, command=self.limpar).grid(row=0, column=3, padx=4)

    def _montar_busca(self) -> None:
        caixa = tk.LabelFrame(self.root, text="Busca", bg=CORES["fundo"], font=("Arial", 10, "bold"))
        caixa.pack(pady=10, padx=12, fill="x")

        # --- simulação
        tk.Label(caixa, text="Monte Carlo (N jogos):", bg=CORES["fundo"]).grid(
            row=0, column=0, padx=6, pady=6, sticky="e")
        self.entry_n = tk.Entry(caixa, width=12, font=("Arial", 10))
        self.entry_n.insert(0, "100000")
        self.entry_n.grid(row=0, column=1, padx=6, pady=6, sticky="w")
        tk.Button(caixa, text="Simular (Top 10)", bg="#1f7a4a", fg="white",
                  font=("Arial", 10, "bold"), command=self.simular).grid(
            row=0, column=2, padx=6, sticky="w")

        # --- pool
        tk.Label(caixa, text="Pool (6 a 20 dezenas):", bg=CORES["fundo"]).grid(
            row=1, column=0, padx=6, pady=6, sticky="e")
        self.entry_pool = tk.Entry(caixa, width=54, font=("Arial", 10))
        self.entry_pool.grid(row=1, column=1, columnspan=2, padx=6, pady=6, sticky="w")

        tk.Label(caixa, text="Top K:", bg=CORES["fundo"]).grid(
            row=2, column=0, padx=6, pady=6, sticky="e")
        self.spin_k = tk.Spinbox(caixa, from_=6, to=50, width=6, font=("Arial", 10))
        self.spin_k.delete(0, "end")
        self.spin_k.insert(0, "15")
        self.spin_k.grid(row=2, column=1, padx=6, pady=6, sticky="w")

        tk.Label(caixa, text="Ímpares (exato, primos contam):", bg=CORES["fundo"]).grid(
            row=3, column=0, padx=6, pady=6, sticky="e")
        opcoes = tk.Frame(caixa, bg=CORES["fundo"])
        opcoes.grid(row=3, column=1, columnspan=2, padx=6, pady=6, sticky="w")
        self.var_impares = tk.IntVar(value=-1)
        for valor, rotulo in [(-1, "livre")] + [(v, str(v)) for v in range(4)]:
            tk.Radiobutton(opcoes, text=rotulo, bg=CORES["fundo"],
                           variable=self.var_impares, value=valor).pack(side="left", padx=8)

        tk.Label(caixa, text="Primos (exato):", bg=CORES["fundo"]).grid(
            row=4, column=0, padx=6, pady=6, sticky="e")
        opcoes_p = tk.Frame(caixa, bg=CORES["fundo"])
        opcoes_p.grid(row=4, column=1, columnspan=2, padx=6, pady=6, sticky="w")
        self.var_primos = tk.IntVar(value=-1)
        for valor, rotulo in [(-1, "livre")] + [(v, str(v)) for v in range(4)]:
            tk.Radiobutton(opcoes_p, text=rotulo, bg=CORES["fundo"],
                           variable=self.var_primos, value=valor).pack(side="left", padx=8)

        self.var_bonus = tk.BooleanVar(value=False)
        tk.Checkbutton(caixa, text="Regra bônus: exatamente 1 dezena inédita da Virada por jogo",
                       bg=CORES["fundo"], variable=self.var_bonus).grid(
            row=5, column=1, columnspan=2, padx=6, sticky="w")

        botoes = tk.Frame(caixa, bg=CORES["fundo"])
        botoes.grid(row=6, column=1, columnspan=2, padx=6, pady=8, sticky="w")
        tk.Button(botoes, text="Gerar combinações (Top K)", bg="#0b5394", fg="white",
                  font=("Arial", 10, "bold"), command=self.combinar).pack(side="left", padx=4)
        tk.Button(botoes, text="Auxílio: diagnosticar pool", bg="#444444", fg="white",
                  font=("Arial", 10, "bold"), command=self.auxiliar).pack(side="left", padx=4)

        self.var_sem_pisca = tk.BooleanVar(value=False)
        tk.Checkbutton(caixa, text="Apenas analisar (sem piscar)", bg=CORES["fundo"],
                       variable=self.var_sem_pisca).grid(row=7, column=1, padx=6, sticky="w")

    def _montar_acoes(self) -> None:
        acoes = tk.LabelFrame(self.root, text="Jogos salvos e análise", bg=CORES["fundo"],
                              font=("Arial", 10, "bold"))
        acoes.pack(pady=6, padx=12, fill="x")

        linha1 = tk.Frame(acoes, bg=CORES["fundo"])
        linha1.pack(pady=6)
        for texto, cor, cmd in [
            ("Salvar jogo atual", "#7a4a1f", self.salvar_jogo),
            ("Listar salvos", "#555555", self.listar_jogos),
            ("Exportar TXT", "#333399", self.exportar_txt),
        ]:
            tk.Button(linha1, text=texto, bg=cor, fg="white", width=18,
                      font=("Arial", 10, "bold"), command=cmd).pack(side="left", padx=5)

        linha2 = tk.Frame(acoes, bg=CORES["fundo"])
        linha2.pack(pady=(0, 8))
        for texto, cor, cmd in [
            ("Análise estatística", "#990033", self.analisar),
            ("Gráficos", "#7d3c98", self.graficos),
            ("Probabilidades", "#117864", self.probabilidades),
        ]:
            tk.Button(linha2, text=texto, bg=cor, fg="white", width=18,
                      font=("Arial", 10, "bold"), command=cmd).pack(side="left", padx=5)

    # ==================================================================
    # Infraestrutura: status, threads, pisca
    # ==================================================================
    def _status(self, texto: str, cor: str = "black") -> None:
        self.status_var.set(texto)
        self.status_lbl.config(fg=cor)

    def _drenar_fila(self) -> None:
        """Recebe resultados das threads no laço principal do Tk."""
        while True:
            try:
                callback, args = self._fila.get_nowait()
            except queue.Empty:
                break
            try:
                callback(*args)
            except Exception as exc:  # noqa: BLE001
                self._status(f"Erro ao processar resultado: {exc}", "red")
        self.root.after(60, self._drenar_fila)

    def _em_thread(self, tarefa, ao_terminar, rotulo: str) -> None:
        """Executa `tarefa()` fora da UI e devolve o resultado via fila."""
        if self._ocupado:
            messagebox.showinfo("Aguarde", "Já existe um cálculo em andamento.")
            return

        self._ocupado = True
        self.progresso.start(12)
        self._status(f"{rotulo} (backend: {self.engine.backend.nome})...", "black")

        def worker():
            try:
                resultado = tarefa()
                self._fila.put((self._concluir, (ao_terminar, resultado, None)))
            except Exception as exc:  # noqa: BLE001
                self._fila.put((self._concluir, (ao_terminar, None, exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _concluir(self, ao_terminar, resultado, erro) -> None:
        self._ocupado = False
        self.progresso.stop()
        if erro is not None:
            messagebox.showerror("Erro no cálculo", str(erro))
            self._status(f"Falhou: {erro}", "red")
            return
        ao_terminar(resultado)

    # --- pisca --------------------------------------------------------
    def _parar_pisca(self) -> None:
        self._pisca.update({"ativo": False, "nums": [], "ligado": False})

    def _iniciar_pisca(self, nums, modo: str = "jogo") -> None:
        self._parar_pisca()
        self._pisca.update({"ativo": True, "nums": list(nums), "modo": modo, "ligado": False})
        self._tick_pisca()

    def _tick_pisca(self) -> None:
        if not self._pisca["ativo"]:
            return
        self._pisca["ligado"] = not self._pisca["ligado"]
        ligado = self._pisca["ligado"]

        for n in self._pisca["nums"]:
            if n not in self.celulas:
                continue
            if not ligado:
                self.celulas[n].config(bg=self.bg_padrao[n], fg="black")
            elif self._pisca["modo"] == "invalidos":
                bg, fg = CORES["apagado"]
                self.celulas[n].config(bg=bg, fg=fg)
            else:
                self._pintar(n)

        self.root.after(INTERVALO_PISCA_MS, self._tick_pisca)

    def _pintar(self, n: int) -> None:
        chave = "primo" if n in PRIMOS else ("par" if n % 2 == 0 else "impar")
        bg, fg = CORES[chave]
        self.celulas[n].config(bg=bg, fg=fg)

    def _resetar_matriz(self) -> None:
        for n in UNIVERSO:
            self.celulas[n].config(bg=self.bg_padrao[n], fg="black")

    def _exibir_jogo(self, nums) -> None:
        self._parar_pisca()
        self._resetar_matriz()
        for n in nums:
            self._pintar(n)
        self.ultimo_jogo = sorted(nums)
        self._iniciar_pisca(nums, "jogo")

    # ==================================================================
    # Entrada
    # ==================================================================
    @staticmethod
    def _parse(texto: str) -> list[int]:
        tokens = [t for t in re.split(r"[,\s;]+", texto.strip()) if t]
        nums = []
        for t in tokens:
            if not re.fullmatch(r"\d+", t):
                raise ValueError(f"token inválido: {t}")
            nums.append(int(t))
        return nums

    def _impares_selecionados(self) -> int | None:
        valor = self.var_impares.get()
        return None if valor < 0 else valor

    def _primos_selecionados(self) -> int | None:
        valor = self.var_primos.get()
        return None if valor < 0 else valor

    def _alternar_dezena(self, n: int) -> None:
        """Clique na matriz adiciona/remove a dezena do campo de pool."""
        atual = []
        try:
            atual = self._parse(self.entry_pool.get())
        except ValueError:
            pass
        if n in atual:
            atual.remove(n)
        else:
            atual.append(n)
        self.entry_pool.delete(0, "end")
        self.entry_pool.insert(0, " ".join(f"{x:02d}" for x in sorted(set(atual))))

    def limpar(self) -> None:
        self._parar_pisca()
        self._resetar_matriz()
        self.entry_jogo.delete(0, "end")
        self.ultimo_jogo = None
        self._status("Matriz limpa.", "black")

    # ==================================================================
    # Ações
    # ==================================================================
    def _trocar_backend(self, _evento=None) -> None:
        try:
            backend = self.engine.usar_backend(self.var_backend.get())
        except BackendIndisponivel as exc:
            messagebox.showerror("Backend indisponível", str(exc))
            self.var_backend.set(self.engine.backend.nome)
            return
        self._status(f"Backend agora é {backend.nome} ({backend.linguagem}).", "green")

    def _mostrar_diagnostico(self) -> None:
        from ..backends import listar_status

        linhas = ["TOOLCHAIN POLIGLOTA", "=" * 70, ""]
        for item in listar_status():
            marca = "OK  " if item["disponivel"] else "--  "
            linhas.append(f"{marca}{item['nome']:<8} {item['linguagem']:<8} {item['papel']}")
            linhas.append(f"      {item['detalhe']}")
            linhas.append("")
        linhas += [
            "-" * 70,
            "Como habilitar os que faltam:",
            "  C++   : instale g++ ou clang++ (compilação é automática)",
            "  Julia : instale Julia e rode  julia -e 'using Pkg; Pkg.add(\"JSON\")'",
            "  R     : instale R e rode  install.packages(c(\"jsonlite\",\"nortest\"))",
        ]
        self._janela_texto("Diagnóstico da toolchain", "\n".join(linhas))

    def validar_jogo(self) -> None:
        self._parar_pisca()
        self._resetar_matriz()
        self.ultimo_jogo = None

        try:
            nums = self._parse(self.entry_jogo.get())
        except ValueError:
            messagebox.showerror("Erro", "Use dezenas separadas por espaço ou vírgula.")
            self._status("Entrada inválida.", "red")
            return

        validacao = self.engine.validar(nums)
        if not validacao.ok:
            for n in UNIVERSO:
                bg, fg = CORES["apagado"]
                self.celulas[n].config(bg=bg, fg=fg)
            piscar = sorted({n for n in nums if 1 <= n <= 60})
            if piscar:
                self._iniciar_pisca(piscar, "invalidos")
            messagebox.showerror("Reprovado", validacao.motivo)
            self._status(validacao.motivo, "red")
            return

        self._status(self.engine.descrever(nums), "green")
        self._exibir_jogo(nums)

    def simular(self) -> None:
        try:
            n = int(self.entry_n.get().strip())
            if n <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Erro", "Informe um N inteiro maior que zero.")
            return

        bonus = self.var_bonus.get()
        self._em_thread(
            lambda: self.engine.simular(n, top_k=10, regra_bonus=bonus),
            self._exibir_resultado_busca_simulacao,
            f"Simulando {n:,} jogos".replace(",", "."),
        )

    def _exibir_resultado_busca_simulacao(self, resultado) -> None:
        lo, hi = resultado.ic95_wilson
        extra = f" | IC95 Wilson {lo*100:.3f}–{hi*100:.3f}%"
        self._status(
            f"Simulação: {resultado.aprovados:,} aprovados de {resultado.avaliados:,} "
            f"({resultado.taxa_aprovacao*100:.3f}%) em {resultado.segundos:.2f}s "
            f"[{resultado.backend}]{extra}".replace(",", "."),
            "green",
        )
        self._janela_lista(
            f"Top {len(resultado.top)} — simulação ({resultado.backend})", resultado.top
        )

    def combinar(self) -> None:
        pool = self._ler_pool()
        if pool is None:
            return
        try:
            k = max(6, min(50, int(self.spin_k.get())))
        except ValueError:
            k = 15

        imp = self._impares_selecionados()
        bonus = self.var_bonus.get()
        self._em_thread(
            lambda: self.engine.combinacoes(pool, top_k=k, impares=imp, regra_bonus=bonus,
                                             primos=self._primos_selecionados()),
            self._exibir_combinacoes,
            f"Enumerando C({len(pool)},6)",
        )

    def _exibir_combinacoes(self, resultado) -> None:
        if not resultado.top:
            messagebox.showinfo(
                "Sem resultados",
                "Nenhuma combinação passou nos limitadores.\n"
                "Use 'Auxílio: diagnosticar pool' para ver o que está bloqueando.",
            )
            self._status("Nenhuma combinação aprovada.", "red")
            return
        self._status(
            f"{resultado.aprovados} aprovadas de {resultado.avaliados} avaliadas "
            f"em {resultado.segundos:.3f}s [{resultado.backend}]",
            "green",
        )
        self._janela_lista(f"Top {len(resultado.top)} combinações", resultado.top)

    def auxiliar(self) -> None:
        pool = self._ler_pool()
        if pool is None:
            return
        imp = self._impares_selecionados()
        bonus = self.var_bonus.get()
        self._em_thread(
            lambda: self.engine.auxiliar(pool, top_k=10, impares=imp, regra_bonus=bonus,
                                         primos=self._primos_selecionados()),
            self._exibir_diagnostico,
            f"Diagnosticando pool de {len(pool)} dezenas",
        )

    def _exibir_diagnostico(self, diag) -> None:
        r = diag.resultado
        linhas = [
            f"Pool: {len(diag.pool)} dezenas → {r.avaliados} combinações avaliadas",
            f"Aprovadas: {r.aprovados}  ({r.taxa_aprovacao*100:.3f}%)",
            f"Backend: {r.backend} | {r.segundos:.3f}s",
            "",
            f"Dezenas que nunca aparecem em jogo válido: {len(diag.numeros_inuteis)}",
            "  " + (", ".join(f"{n:02d}" for n in diag.numeros_inuteis) or "(nenhuma)"),
            "",
            "Motivos de reprovação (mais frequentes):",
        ]
        for motivo, qtd in sorted(
            r.motivos_reprovacao.items(), key=lambda kv: kv[1], reverse=True
        )[:8]:
            linhas.append(f"  {qtd:>8,}x  {motivo}".replace(",", "."))

        linhas += ["", "Sugestões:"] + diag.sugestoes

        self._janela_lista(
            "Auxílio — diagnóstico do pool", r.top, texto_extra="\n".join(linhas)
        )

        if not self.var_sem_pisca.get() and diag.numeros_inuteis:
            self._resetar_matriz()
            self._iniciar_pisca(diag.numeros_inuteis, "invalidos")
        elif r.top:
            self._exibir_jogo(list(r.top[0].numeros))

        self._status(
            f"Auxílio concluído: {r.aprovados}/{r.avaliados} válidas [{r.backend}]", "green"
        )

    def _ler_pool(self) -> list[int] | None:
        try:
            nums = self._parse(self.entry_pool.get())
        except ValueError:
            messagebox.showerror("Erro", "Use dezenas separadas por espaço ou vírgula.")
            return None

        pool = sorted({n for n in nums if 1 <= n <= 60})
        if not 6 <= len(pool) <= 20:
            messagebox.showerror("Erro", "Informe de 6 a 20 dezenas distintas (1..60).")
            return None
        return pool

    # ==================================================================
    # Persistência
    # ==================================================================
    def salvar_jogo(self) -> None:
        if not self.ultimo_jogo:
            messagebox.showwarning("Aviso", "Nenhum jogo aprovado selecionado.")
            return
        ok, msg = self.engine.salvar(self.ultimo_jogo, origem="tkinter")
        (messagebox.showinfo if ok else messagebox.showwarning)("Salvar", msg)
        self._status(msg, "green" if ok else "red")

    def listar_jogos(self) -> None:
        jogos = self.engine.repo.jogos
        if not jogos:
            messagebox.showinfo("Jogos salvos", "Nenhum jogo salvo ainda.")
            return

        janela = tk.Toplevel(self.root)
        janela.title(f"Jogos salvos ({len(jogos)})")
        janela.geometry("900x520")
        janela.configure(bg=CORES["fundo"])

        lista = tk.Listbox(janela, font=("Consolas", 10))
        lista.pack(padx=10, pady=10, fill="both", expand=True)

        ordenados = list(reversed(jogos))
        for j in ordenados:
            p = self.engine.perfil(j.numeros)
            sa = f"{j.score_analise:6.2f}" if j.score_analise is not None else "    --"
            sr = f"{j.score_regional:5.2f}" if j.score_regional is not None else "   --"
            lista.insert(
                tk.END,
                f"#{j.id:03d} {j.data:<20} anal={sa} reg={sr} "
                f"t4={p['t4']} b4={p['b4']} t10={p['t10']} b10={p['b10']}  "
                + " ".join(f"{n:02d}" for n in j.numeros),
            )

        def selecionar(_evento=None):
            sel = lista.curselection()
            if sel:
                nums = ordenados[sel[0]].numeros
                self._exibir_jogo(nums)
                self._status(self.engine.descrever(nums), "green")

        lista.bind("<<ListboxSelect>>", selecionar)

    def exportar_txt(self) -> None:
        jogos = self.engine.repo.jogos
        if not jogos:
            messagebox.showwarning("Aviso", "Nenhum jogo salvo para exportar.")
            return

        padrao = f"jogos_megasena_{datetime.now():%Y%m%d_%H%M%S}.txt"
        caminho = filedialog.asksaveasfilename(
            title="Exportar jogos", defaultextension=".txt",
            initialfile=padrao, filetypes=[("Texto", "*.txt")],
        )
        if not caminho:
            return

        linhas = [
            "=" * 88,
            "JOGOS SALVOS — Mega-Sena",
            f"Gerado em: {datetime.now():%d/%m/%Y %H:%M:%S}",
            f"Total: {len(jogos)}",
            "=" * 88,
            "",
        ]
        for j in jogos:
            p = self.engine.perfil(j.numeros)
            sa = f"{j.score_analise:.2f}" if j.score_analise is not None else "--"
            sr = f"{j.score_regional:.2f}" if j.score_regional is not None else "--"
            linhas += [
                f"Jogo #{j.id} | {j.data} | anal={sa} | reg={sr} | "
                f"t4={p['t4']} b4={p['b4']} t10={p['t10']} b10={p['b10']}",
                "Dezenas: " + " - ".join(f"{n:02d}" for n in j.numeros),
                "-" * 88,
            ]

        Path(caminho).write_text("\n".join(linhas), encoding="utf-8")
        self._status(f"Exportado: {Path(caminho).name}", "green")

    # ==================================================================
    # Análise integrada
    # ==================================================================
    def _sorteios_para_analise(self) -> list[list[int]] | None:
        sorteios = self.engine.repo.sorteios()
        if len(sorteios) >= 20:
            return sorteios

        usar_arquivo = messagebox.askyesno(
            "Poucos jogos salvos",
            f"Há apenas {len(sorteios)} jogo(s) salvo(s) — pouco para inferência.\n\n"
            "Quer carregar um histórico de sorteios (.txt/.csv/.json)?\n"
            "Escolhendo 'Não', uso os jogos salvos mesmo assim.",
        )
        if not usar_arquivo:
            return sorteios or None

        caminho = filedialog.askopenfilename(
            title="Histórico de sorteios",
            filetypes=[("Dados", "*.txt *.csv *.json"), ("Todos", "*.*")],
        )
        if not caminho:
            return sorteios or None

        from ..analysis import MegaSenaAnalyzer

        return MegaSenaAnalyzer.de_arquivo(caminho).sorteios

    def analisar(self) -> None:
        sorteios = self._sorteios_para_analise()
        if not sorteios:
            messagebox.showwarning("Análise", "Nenhum dado disponível para analisar.")
            return

        from ..analysis import MegaSenaAnalyzer
        from ..reporting import relatorio_texto

        def tarefa():
            resultado = MegaSenaAnalyzer(sorteios).executar()
            self._ultima_analise = resultado
            return resultado

        def apresentar(r):
            self._janela_texto(
                f"Análise estatística — {r.total_sorteios} sorteios", relatorio_texto(r)
            )
            self._status(
                f"Análise concluída ({r.total_sorteios} sorteios, testes via {r.fonte_testes}). "
                "Use 'Gráficos' para o painel visual.",
                "green",
            )

        self._em_thread(tarefa, apresentar, f"Analisando {len(sorteios)} sorteios")

    def graficos(self) -> None:
        resultado = getattr(self, "_ultima_analise", None)
        if resultado is None:
            messagebox.showinfo("Gráficos", "Rode 'Análise estatística' primeiro.")
            return

        from ..reporting import plotar

        config.garantir_diretorios()
        destino = config.OUTPUT_DIR / "analise_megasena.png"
        plotar(resultado, salvar_em=destino, mostrar=True)
        self._status(f"Gráficos salvos em {destino}", "green")

    def probabilidades(self) -> None:
        from ..analysis import probabilidade_com_jogos, tabela_probabilidades
        from ..core.constants import TOTAL_COMBINACOES
        from ..reporting import AVISO

        linhas = ["PROBABILIDADES EXATAS — MEGA-SENA", "=" * 66, ""]
        linhas.append(f"Combinações possíveis C(60,6): {TOTAL_COMBINACOES:,}".replace(",", "."))
        linhas.append("")
        linhas.append(f"{'Faixa':<12}{'1 em':>16}{'Probabilidade':>18}{'Combinações':>18}")
        linhas.append("-" * 66)
        for faixa, d in tabela_probabilidades().items():
            um_em = f"{d['um_em']:,.0f}".replace(",", ".") if d["um_em"] < 1e12 else "—"
            comb = f"{d['combinacoes']:,}".replace(",", ".")
            linhas.append(f"{faixa:<12}{um_em:>16}{d['probabilidade']*100:>17.6f}%{comb:>18}")

        linhas += ["", "P(ao menos uma sena) jogando N bilhetes distintos:", "-" * 66]
        for n in (1, 10, 100, 1_000, 10_000, 100_000):
            linhas.append(
                f"  {n:>8,} jogos: {probabilidade_com_jogos(n)*100:.8f}%".replace(",", ".")
            )

        linhas += ["", "=" * 66, "", AVISO]
        self._janela_texto("Probabilidades", "\n".join(linhas))

    # ==================================================================
    # Janelas auxiliares
    # ==================================================================
    def _janela_lista(self, titulo: str, jogos, texto_extra: str | None = None) -> None:
        janela = tk.Toplevel(self.root)
        janela.title(titulo)
        janela.geometry("980x620" if texto_extra else "980x420")
        janela.configure(bg=CORES["fundo"])

        tk.Label(janela, text=titulo, bg=CORES["fundo"],
                 font=("Arial", 11, "bold")).pack(anchor="w", padx=10, pady=(10, 4))

        lista = tk.Listbox(janela, font=("Consolas", 10), height=13)
        lista.pack(padx=10, pady=6, fill="both", expand=True)

        dados = list(jogos)
        for j in dados:
            p = self.engine.perfil(j.numeros)
            lista.insert(
                tk.END,
                f"anal={j.score_analise:7.3f} | reg={j.score_regional:5.2f} | "
                f"t4={p['t4']} b4={p['b4']} t10={p['t10']} b10={p['b10']} | "
                + " ".join(f"{n:02d}" for n in j.numeros),
            )

        def selecionar(_evento=None):
            sel = lista.curselection()
            if sel:
                nums = list(dados[sel[0]].numeros)
                self._exibir_jogo(nums)
                self._status(self.engine.descrever(nums), "green")

        lista.bind("<<ListboxSelect>>", selecionar)

        rodape = tk.Frame(janela, bg=CORES["fundo"])
        rodape.pack(fill="x", padx=10, pady=4)

        def salvar_selecionado():
            sel = lista.curselection()
            if not sel:
                messagebox.showinfo("Salvar", "Selecione um jogo na lista.")
                return
            ok, msg = self.engine.salvar(dados[sel[0]].numeros, origem=titulo[:24])
            (messagebox.showinfo if ok else messagebox.showwarning)("Salvar", msg)

        def salvar_todos():
            n = self.engine.salvar_lote(dados, origem=titulo[:24])
            messagebox.showinfo("Salvar", f"{n} novo(s) jogo(s) gravado(s).")

        tk.Button(rodape, text="Salvar selecionado", command=salvar_selecionado).pack(
            side="left", padx=4)
        tk.Button(rodape, text="Salvar todos", command=salvar_todos).pack(side="left", padx=4)

        if texto_extra:
            caixa = tk.Text(janela, font=("Consolas", 10), height=14)
            caixa.pack(padx=10, pady=8, fill="both", expand=True)
            caixa.insert("1.0", texto_extra)
            caixa.configure(state="disabled")

    def _janela_texto(self, titulo: str, conteudo: str) -> None:
        janela = tk.Toplevel(self.root)
        janela.title(titulo)
        janela.geometry("900x680")
        janela.configure(bg=CORES["fundo"])

        moldura = tk.Frame(janela)
        moldura.pack(fill="both", expand=True, padx=10, pady=10)

        barra = tk.Scrollbar(moldura)
        barra.pack(side="right", fill="y")

        caixa = tk.Text(moldura, font=("Consolas", 10), yscrollcommand=barra.set, wrap="none")
        caixa.pack(side="left", fill="both", expand=True)
        barra.config(command=caixa.yview)

        caixa.insert("1.0", conteudo)
        caixa.configure(state="disabled")

        def salvar():
            caminho = filedialog.asksaveasfilename(
                defaultextension=".txt", initialfile="relatorio_megasena.txt",
                filetypes=[("Texto", "*.txt")],
            )
            if caminho:
                Path(caminho).write_text(conteudo, encoding="utf-8")
                self._status(f"Salvo em {Path(caminho).name}", "green")

        tk.Button(janela, text="Salvar como .txt", command=salvar).pack(pady=(0, 10))


def main(engine: MegaSenaEngine | None = None) -> None:
    MegaSenaApp(engine).run()
