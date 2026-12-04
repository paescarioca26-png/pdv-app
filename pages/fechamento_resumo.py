"""
PDV - Ponto de Venda
Página: Resumo de Fechamento de Caixa
Exibida após a confirmação do fechamento de caixa.
Design 100% fiel ao padrão ConnectPlug (Pães Carioca) conforme imagem de referência:
  - > Informações Gerais (título todo em azul #2196F3)
  - > Valores Informados (título todo em azul #2196F3)
  - > Sangria/Reforço (título todo em azul #2196F3)
  - > Crédito dos Clientes (título todo em azul #2196F3)
Rodapé fixo:
  - Fundo cinza suave (#F5F5F5)
  - Botão REIMPRIMIR (#64B5F6) e FINALIZAR (#4CAF50)
"""

import os
import json
import datetime
import tkinter as tk
import tkinter.font as tkfont


# ─────────────────────────────────────────────────────────────────────────────
# Paleta de Cores e Fontes
# ─────────────────────────────────────────────────────────────────────────────
_C = {
    "bg":              "#FFFFFF",
    "blue":            "#2196F3",        # Azul ConnectPlug para títulos
    "blue_btn":        "#64B5F6",        # Azul do botão REIMPRIMIR
    "blue_btn_hover":  "#42A5F5",
    "green":           "#4CAF50",        # Verde do botão FINALIZAR
    "green_hover":     "#43A047",
    "text_dark":       "#263238",        # Texto principal / labels em negrito
    "text_val":        "#424242",        # Texto dos valores e métodos
    "text_muted":      "#757575",        # Texto secundário / labels
    "header_fg":       "#757575",        # Cabeçalhos de tabela
    "divider":         "#E0E0E0",        # Linhas divisórias sutis
    "divider_row":     "#EEEEEE",        # Linha entre registros da tabela
    "bar_bg":          "#F5F5F5",        # Barra inferior cinza suave
}


def _get_font(size, weight="normal"):
    """
    Retorna fonte do sistema padronizada com pontos positivos.
    Usar inteiros positivos permite que o Windows aplique escala de DPI e ClearType corretamente,
    garantindo legibilidade em qualquer resolução.
    """
    if isinstance(size, float):
        size = int(round(size))
    elif isinstance(size, int) and size < 0:
        size = abs(size)
    try:
        families = set(tkfont.families())
        for f in ("Roboto", "Segoe UI", "Inter", "Montserrat", "Arial"):
            if f in families:
                return (f, size, weight) if weight != "normal" else (f, size)
    except Exception:
        pass
    return ("Segoe UI", size, weight) if weight != "normal" else ("Segoe UI", size)


def _fmt_money(value: float) -> str:
    """Formata valor monetário: R$ 0,00"""
    return "R$ {:,.2f}".format(value).replace(",", "X").replace(".", ",").replace("X", ".")


# ─────────────────────────────────────────────────────────────────────────────
# Página principal
# ─────────────────────────────────────────────────────────────────────────────
class FechamentoResumoPage(tk.Frame):
    """
    Página de Resumo exibida imediatamente após confirmar o fechamento de caixa.
    """

    def __init__(self, parent, navigate_callback=None, app=None, dados: dict = None):
        super().__init__(parent, bg=_C["bg"])
        self._nav   = navigate_callback
        self._app   = app
        self._dados = dados or {}

        self._build()

        # Vincula atalhos de teclado (Enter confirma / finaliza)
        self.bind("<Return>", lambda _: self._on_finalizar())
        self.bind("<KP_Enter>", lambda _: self._on_finalizar())
        self.bind("<Escape>", lambda _: self._on_finalizar())
        self.after(100, self._focus_safe)

    def _focus_safe(self):
        try:
            self.focus_set()
        except Exception:
            pass

    def set_dados(self, dados: dict):
        """Atualiza os dados exibidos e remonta o layout."""
        self._dados = dados or {}
        for child in self.winfo_children():
            child.destroy()
        self._build()

    def _build(self):
        d = self._dados

        # ── 1. Barra inferior fixa (#F5F5F5) ─────────────────────────────────
        footer = tk.Frame(self, bg=_C["bar_bg"], height=48)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        self._build_footer(footer)

        # ── 2. Conteúdo rolável ───────────────────────────────────────────────
        outer = tk.Frame(self, bg=_C["bg"])
        outer.pack(side="top", fill="both", expand=True)

        canvas = tk.Canvas(outer, bg=_C["bg"], highlightthickness=0, bd=0)
        vsb = tk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)

        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg=_C["bg"])
        inner_id = canvas.create_window((0, 0), window=inner, anchor="nw")

        def _on_configure(e):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_resize(e):
            canvas.itemconfig(inner_id, width=e.width)

        inner.bind("<Configure>", _on_configure)
        canvas.bind("<Configure>", _on_canvas_resize)

        def _on_mousewheel(e):
            canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")

        canvas.bind_all("<MouseWheel>", _on_mousewheel)

        # ── 3. Layout proporcional em 2 colunas (~40% esquerda / ~60% direita) ─
        pad_x = 32
        pad_top = 22

        # Bloco Superior: Informações Gerais (Esq) + Valores Informados (Dir)
        row1 = tk.Frame(inner, bg=_C["bg"])
        row1.pack(fill="x", padx=pad_x, pady=(pad_top, 0))

        row1.columnconfigure(0, weight=4, minsize=320)
        row1.columnconfigure(1, weight=6, minsize=460)

        left1 = tk.Frame(row1, bg=_C["bg"])
        left1.grid(row=0, column=0, sticky="nsew", padx=(0, 40))

        right1 = tk.Frame(row1, bg=_C["bg"])
        right1.grid(row=0, column=1, sticky="nsew")

        self._build_info_gerais(left1, d)
        self._build_valores_informados(right1, d)

        # Bloco Inferior: Sangria/Reforço (Esq) + Crédito dos Clientes (Dir)
        row2 = tk.Frame(inner, bg=_C["bg"])
        row2.pack(fill="x", padx=pad_x, pady=(28, 36))

        row2.columnconfigure(0, weight=4, minsize=320)
        row2.columnconfigure(1, weight=6, minsize=460)

        left2 = tk.Frame(row2, bg=_C["bg"])
        left2.grid(row=0, column=0, sticky="nsew", padx=(0, 40))

        right2 = tk.Frame(row2, bg=_C["bg"])
        right2.grid(row=0, column=1, sticky="nsew")

        self._build_sangria_reforco(left2, d)
        self._build_credito_clientes(right2, d)

    # ── Título com ">" em azul ConnectPlug (#2196F3) ─────────────────────────
    def _section_title(self, parent, text: str):
        row = tk.Frame(parent, bg=_C["bg"])
        row.pack(fill="x", pady=(0, 16))

        tk.Label(
            row,
            text=">",
            font=_get_font(18, "bold"),
            fg=_C["blue"],
            bg=_C["bg"],
        ).pack(side="left", padx=(0, 7))

        tk.Label(
            row,
            text=text,
            font=_get_font(18, "bold"),
            fg=_C["blue"],
            bg=_C["bg"],
        ).pack(side="left")

    # ── 1. Informações Gerais ────────────────────────────────────────────────
    def _build_info_gerais(self, parent, d: dict):
        self._section_title(parent, "Informações Gerais")

        info = d.get("info_gerais", {})

        campos = [
            ("PDV:",                   info.get("pdv",          "PDV - Teste 1")),
            ("Caixa:",                 info.get("caixa",        "Conta Teste")),
            ("Aberto em:",             info.get("aberto_em",    "—")),
            ("Valor na abertura:",     _fmt_money(info.get("valor_abertura", 0.0))),
            ("Fechado em:",            info.get("fechado_em",   "—")),
            ("Valor no fechamento:",   _fmt_money(info.get("valor_fechamento", 0.0))),
            ("Total de vendas:",       str(info.get("total_vendas", 0))),
            ("Total de cancelamentos:", str(info.get("total_cancelamentos", 0))),
        ]

        for label_text, value_text in campos:
            row = tk.Frame(parent, bg=_C["bg"])
            row.pack(fill="x", pady=(0, 8))

            tk.Label(
                row,
                text=label_text,
                font=_get_font(11, "bold"),
                fg=_C["text_dark"],
                bg=_C["bg"],
                anchor="w",
            ).pack(side="top", fill="x")

            tk.Label(
                row,
                text=value_text,
                font=_get_font(11, "normal"),
                fg=_C["text_val"],
                bg=_C["bg"],
                anchor="w",
            ).pack(side="top", fill="x", pady=(1, 0))

    # ── 2. Valores Informados ────────────────────────────────────────────────
    def _build_valores_informados(self, parent, d: dict):
        self._section_title(parent, "Valores Informados")

        valores = d.get("valores_informados", {})
        metodos = [
            ("Dinheiro",           "dinheiro"),
            ("Cartão de Crédito",  "cartao_de_credito"),
            ("Cartão de Débito",   "cartao_de_debito"),
            ("Voucher",            "voucher"),
            ("Outros",             "outros"),
        ]

        # Cabeçalho da tabela
        hdr = tk.Frame(parent, bg=_C["bg"])
        hdr.pack(fill="x", pady=(2, 6))

        tk.Label(hdr, text="Método",     font=_get_font(11, "normal"), fg=_C["header_fg"], bg=_C["bg"], anchor="w").pack(side="left", fill="x", expand=True)
        tk.Label(hdr, text="Informado",  font=_get_font(11, "normal"), fg=_C["header_fg"], bg=_C["bg"], anchor="e", width=18).pack(side="left", padx=(0, 24))
        tk.Label(hdr, text="Registrado", font=_get_font(11, "normal"), fg=_C["header_fg"], bg=_C["bg"], anchor="e", width=18).pack(side="left")

        tk.Frame(parent, bg=_C["divider"], height=1).pack(fill="x")

        total_inf = 0.0
        total_reg = 0.0

        for metodo_nome, chave in metodos:
            d_val = valores.get(chave, {})
            inf_val = d_val.get("informado", 0.0)
            reg_val = d_val.get("registrado", 0.0)
            total_inf += inf_val
            total_reg += reg_val

            row = tk.Frame(parent, bg=_C["bg"], height=38)
            row.pack(fill="x")
            row.pack_propagate(False)

            tk.Label(row, text=metodo_nome,          font=_get_font(11.5, "normal"), fg=_C["text_val"], bg=_C["bg"], anchor="w").pack(side="left", fill="x", expand=True)
            tk.Label(row, text=_fmt_money(inf_val),  font=_get_font(11.5, "normal"), fg=_C["text_val"], bg=_C["bg"], anchor="e", width=18).pack(side="left", padx=(0, 24))
            tk.Label(row, text=_fmt_money(reg_val),  font=_get_font(11.5, "normal"), fg=_C["text_val"], bg=_C["bg"], anchor="e", width=18).pack(side="left")

            tk.Frame(parent, bg=_C["divider_row"], height=1).pack(fill="x")

        # Linha Total (única linha divisória acima)
        tot_row = tk.Frame(parent, bg=_C["bg"], height=42)
        tot_row.pack(fill="x", pady=(4, 0))
        tot_row.pack_propagate(False)

        tk.Label(tot_row, text="Total:", font=_get_font(12, "bold"), fg=_C["text_dark"], bg=_C["bg"], anchor="w").pack(side="left", fill="x", expand=True)
        tk.Label(tot_row, text=_fmt_money(total_inf), font=_get_font(12, "bold"), fg=_C["text_dark"], bg=_C["bg"], anchor="e", width=18).pack(side="left", padx=(0, 24))
        tk.Label(tot_row, text=_fmt_money(total_reg), font=_get_font(12, "bold"), fg=_C["text_dark"], bg=_C["bg"], anchor="e", width=18).pack(side="left")

    # ── 3. Sangria/Reforço ───────────────────────────────────────────────────
    def _build_sangria_reforco(self, parent, d: dict):
        self._section_title(parent, "Sangria/Reforço")

        sangria = d.get("sangria_reforco", {})
        total   = sangria.get("total", 0.0)
        ops     = sangria.get("operacoes", [])

        # Total
        tk.Label(parent, text="Total:", font=_get_font(11, "bold"), fg=_C["text_dark"], bg=_C["bg"], anchor="w").pack(fill="x")
        tk.Label(parent, text=_fmt_money(total), font=_get_font(11, "normal"), fg=_C["text_val"], bg=_C["bg"], anchor="w").pack(fill="x", pady=(1, 8))

        # Operações
        tk.Label(parent, text="Operações:", font=_get_font(11, "bold"), fg=_C["text_dark"], bg=_C["bg"], anchor="w").pack(fill="x", pady=(0, 6))

        # Cabeçalho da tabela
        hdr = tk.Frame(parent, bg=_C["bg"])
        hdr.pack(fill="x", pady=(2, 6))

        tk.Label(hdr, text="Tipo",        font=_get_font(10.5, "normal"), fg=_C["header_fg"], bg=_C["bg"], anchor="w", width=10).pack(side="left")
        tk.Label(hdr, text="Data / Hora", font=_get_font(10.5, "normal"), fg=_C["header_fg"], bg=_C["bg"], anchor="w", width=16).pack(side="left")
        tk.Label(hdr, text="Valor",       font=_get_font(10.5, "normal"), fg=_C["header_fg"], bg=_C["bg"], anchor="w", width=12).pack(side="left")
        tk.Label(hdr, text="Operação",    font=_get_font(10.5, "normal"), fg=_C["header_fg"], bg=_C["bg"], anchor="w", width=12).pack(side="left")
        tk.Label(hdr, text="Ações",       font=_get_font(10.5, "normal"), fg=_C["header_fg"], bg=_C["bg"], anchor="w", width=8).pack(side="left")

        tk.Frame(parent, bg=_C["divider"], height=1).pack(fill="x")

        if not ops:
            msg_box = tk.Frame(parent, bg=_C["bg"], height=52)
            msg_box.pack(fill="x")
            msg_box.pack_propagate(False)
            tk.Label(msg_box, text="Sem dados para mostrar", font=_get_font(11, "normal"), fg=_C["text_muted"], bg=_C["bg"]).place(relx=0.5, rely=0.5, anchor="center")
        else:
            for op in ops:
                row = tk.Frame(parent, bg=_C["bg"], height=32)
                row.pack(fill="x")
                row.pack_propagate(False)

                tk.Label(row, text=op.get("tipo", ""),      font=_get_font(10.5, "normal"), fg=_C["text_val"], bg=_C["bg"], anchor="w", width=10).pack(side="left")
                tk.Label(row, text=op.get("data_hora", ""), font=_get_font(10.5, "normal"), fg=_C["text_val"], bg=_C["bg"], anchor="w", width=16).pack(side="left")
                tk.Label(row, text=_fmt_money(op.get("valor", 0.0)), font=_get_font(10.5, "normal"), fg=_C["text_val"], bg=_C["bg"], anchor="w", width=12).pack(side="left")
                tk.Label(row, text=op.get("operacao", ""),  font=_get_font(10.5, "normal"), fg=_C["text_val"], bg=_C["bg"], anchor="w", width=12).pack(side="left")
                tk.Label(row, text="—",                     font=_get_font(10.5, "normal"), fg=_C["text_muted"], bg=_C["bg"], anchor="w", width=8).pack(side="left")

                tk.Frame(parent, bg=_C["divider_row"], height=1).pack(fill="x")

    # ── 4. Crédito dos Clientes ──────────────────────────────────────────────
    def _build_credito_clientes(self, parent, d: dict):
        self._section_title(parent, "Crédito dos Clientes")

        credito = d.get("credito_clientes", {})
        total   = credito.get("total", 0.0)
        ops     = credito.get("operacoes", [])

        # Total
        tk.Label(parent, text="Total:", font=_get_font(11, "bold"), fg=_C["text_dark"], bg=_C["bg"], anchor="w").pack(fill="x")
        tk.Label(parent, text=_fmt_money(total), font=_get_font(11, "normal"), fg=_C["text_val"], bg=_C["bg"], anchor="w").pack(fill="x", pady=(1, 8))

        # Operações
        tk.Label(parent, text="Operações:", font=_get_font(11, "bold"), fg=_C["text_dark"], bg=_C["bg"], anchor="w").pack(fill="x", pady=(0, 6))

        # Cabeçalho da tabela
        hdr = tk.Frame(parent, bg=_C["bg"])
        hdr.pack(fill="x", pady=(2, 6))

        tk.Label(hdr, text="Data",      font=_get_font(10.5, "normal"), fg=_C["header_fg"], bg=_C["bg"], anchor="w", width=18).pack(side="left")
        tk.Label(hdr, text="Valor",     font=_get_font(10.5, "normal"), fg=_C["header_fg"], bg=_C["bg"], anchor="w", width=16).pack(side="left")
        tk.Label(hdr, text="Devolução", font=_get_font(10.5, "normal"), fg=_C["header_fg"], bg=_C["bg"], anchor="w", width=16).pack(side="left")

        tk.Frame(parent, bg=_C["divider"], height=1).pack(fill="x")

        if not ops:
            msg_box = tk.Frame(parent, bg=_C["bg"], height=52)
            msg_box.pack(fill="x")
            msg_box.pack_propagate(False)
            tk.Label(msg_box, text="Sem dados para mostrar", font=_get_font(11, "normal"), fg=_C["text_muted"], bg=_C["bg"]).place(relx=0.5, rely=0.5, anchor="center")
        else:
            for op in ops:
                row = tk.Frame(parent, bg=_C["bg"], height=32)
                row.pack(fill="x")
                row.pack_propagate(False)

                tk.Label(row, text=op.get("data", ""),               font=_get_font(10.5, "normal"), fg=_C["text_val"], bg=_C["bg"], anchor="w", width=18).pack(side="left")
                tk.Label(row, text=_fmt_money(op.get("valor", 0.0)), font=_get_font(10.5, "normal"), fg=_C["text_val"], bg=_C["bg"], anchor="w", width=16).pack(side="left")
                tk.Label(row, text=_fmt_money(op.get("devolucao", 0.0)), font=_get_font(10.5, "normal"), fg=_C["text_val"], bg=_C["bg"], anchor="w", width=16).pack(side="left")

                tk.Frame(parent, bg=_C["divider_row"], height=1).pack(fill="x")

    # ── Rodapé com botões REIMPRIMIR e FINALIZAR ─────────────────────────────
    def _build_footer(self, parent):
        btn_container = tk.Frame(parent, bg=_C["bar_bg"])
        btn_container.pack(side="right", padx=16, fill="y")

        # Botão REIMPRIMIR (#64B5F6)
        btn_reimp = tk.Frame(btn_container, bg=_C["blue_btn"], cursor="hand2", width=130, height=38)
        btn_reimp.pack(side="left", padx=(0, 14), pady=5)
        btn_reimp.pack_propagate(False)

        lbl_reimp = tk.Label(
            btn_reimp,
            text="REIMPRIMIR",
            font=_get_font(11, "bold"),
            fg="#FFFFFF",
            bg=_C["blue_btn"],
            cursor="hand2",
        )
        lbl_reimp.place(relx=0.5, rely=0.5, anchor="center")

        for w in (btn_reimp, lbl_reimp):
            w.bind("<Button-1>", lambda _: self._on_reimprimir())
            w.bind("<Enter>", lambda _: [btn_reimp.configure(bg=_C["blue_btn_hover"]), lbl_reimp.configure(bg=_C["blue_btn_hover"])])
            w.bind("<Leave>", lambda _: [btn_reimp.configure(bg=_C["blue_btn"]), lbl_reimp.configure(bg=_C["blue_btn"])])

        # Botão FINALIZAR (#4CAF50)
        btn_fin = tk.Frame(btn_container, bg=_C["green"], cursor="hand2", width=130, height=38)
        btn_fin.pack(side="left", pady=5)
        btn_fin.pack_propagate(False)

        lbl_fin = tk.Label(
            btn_fin,
            text="FINALIZAR",
            font=_get_font(11, "bold"),
            fg="#FFFFFF",
            bg=_C["green"],
            cursor="hand2",
        )
        lbl_fin.place(relx=0.5, rely=0.5, anchor="center")

        for w in (btn_fin, lbl_fin):
            w.bind("<Button-1>", lambda _: self._on_finalizar())
            w.bind("<Enter>", lambda _: [btn_fin.configure(bg=_C["green_hover"]), lbl_fin.configure(bg=_C["green_hover"])])
            w.bind("<Leave>", lambda _: [btn_fin.configure(bg=_C["green"]), lbl_fin.configure(bg=_C["green"])])

    # ── Ações ────────────────────────────────────────────────────────────────
    def _on_reimprimir(self):
        """Ação de reimprimir comprovante de fechamento."""
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast("Reimprimindo comprovante...", 2500)

    def _on_finalizar(self):
        """Finaliza o ciclo e redireciona para o login do PDV."""
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast("Caixa fechado com sucesso!", 2500)

        if self._app and hasattr(self._app, "_show_login"):
            self._app._show_login()
        elif self._nav:
            self._nav("home")
