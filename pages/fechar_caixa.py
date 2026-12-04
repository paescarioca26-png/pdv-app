"""
PDV - Ponto de Venda
Página: Fechamento de Caixa
Design 100% fiel ao padrão ConnectPlug (Pães Carioca) conforme imagem de referência:
- Barra superior:
  * `< VOLTAR (SHIFT + ESC)` à esquerda
  * Divisor vertical de 1px
  * Identificador da sessão/caixa (ex: `PDV - Teste 1`)
- Título da página:
  * Ícone estilizado de porta/saída em azul (#2196F3)
  * Título: `Fechamento de caixa` em azul negrito (#2196F3)
  * Subtítulo: `Informe os valores` em azul (#2196F3)
- Formulário financeiro com campos estilizados:
  * Dinheiro (largura total)
  * Cartão de Crédito e Cartão de Débito (2 colunas)
  * Voucher e Outros (2 colunas)
  * Máscara monetária em tempo real (R$ 0,00)
  * Destaque ativo em azul (#2196F3) com linha sublinhada ao focar
- Botão de ação:
  * `FECHAR CAIXA` em largura total em azul (#2196F3)
"""

import os
import json
import datetime
import tkinter as tk
import tkinter.font as tkfont
from PIL import Image, ImageDraw, ImageTk


# ─────────────────────────────────────────────────────────────────────────────
# Paleta de Cores & Fontes
# ─────────────────────────────────────────────────────────────────────────────

ICONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons")

_C = {
    "page_bg":       "#FFFFFF",
    "bar_bg":        "#FFFFFF",
    "bar_border":    "#E0E0E0",
    "primary_navy":  "#0B1B33",         # Cor oficial da marca (Azul Marinho Pães Carioca)
    "primary_blue":  "#2196F3",
    "blue_hover":    "#1E88E5",
    "text_dark":     "#424242",
    "text_gray":     "#757575",
    "text_light":    "#9E9E9E",
    "line_inactive": "#E0E0E0",
    "line_active":   "#2196F3",
    "divider":       "#E0E0E0",
    "btn_text":      "#FFFFFF",
}


def _get_font(size, weight="normal"):
    """Retorna a fonte oficial do sistema (Roboto -> Segoe UI -> Inter -> Montserrat) com dimensionamento exato em pixels."""
    if isinstance(size, (float, int)):
        if size > 0:
            size = -int(round(size * 96 / 72))
    try:
        families = set(tkfont.families())
        for f in ("Roboto", "Segoe UI", "Inter", "Montserrat"):
            if f in families:
                return (f, size, weight) if weight != "normal" else (f, size)
    except Exception:
        pass
    return ("Roboto", size, weight) if weight != "normal" else ("Roboto", size)


def _load_icon(filename: str, size=None):
    """Carrega o ícone PNG oficial de assets/icons ou retorna None."""
    path = os.path.join(ICONS_DIR, filename)
    if os.path.exists(path):
        try:
            im = Image.open(path).convert("RGBA")
            if size:
                im = im.resize(size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(im)
        except Exception:
            pass
    return None


def _make_chevron_left(size=(11, 15), color=(25, 118, 210, 255)):
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_line = max(2, int(0.24 * W))
    pts = [
        (int(0.80 * W), int(0.14 * H)),
        (int(0.20 * W), int(0.50 * H)),
        (int(0.80 * W), int(0.86 * H))
    ]
    d.line([pts[0], pts[1]], fill=color, width=w_line)
    d.line([pts[1], pts[2]], fill=color, width=w_line)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS))


def _make_fechar_icon(size=(24, 24), color=(11, 27, 51, 255)):
    """Ícone estilizado de fechamento/saída [→] com supersampling 4x na cor oficial (#0B1B33)."""
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_line = max(2, int(0.08 * W))

    # Moldura externa com abertura à direita
    # Canto sup-esq -> inf-esq -> inf-dir, e sup-dir -> sup-esq
    pad = int(0.12 * W)
    mid_y = int(0.50 * H)
    right_x = int(0.88 * W)
    left_x = int(0.14 * W)
    top_y = int(0.14 * H)
    bot_y = int(0.86 * H)

    # Linha superior
    d.line([(int(0.60 * W), top_y), (left_x, top_y)], fill=color, width=w_line)
    # Linha esquerda
    d.line([(left_x, top_y), (left_x, bot_y)], fill=color, width=w_line)
    # Linha inferior
    d.line([(left_x, bot_y), (int(0.60 * W), bot_y)], fill=color, width=w_line)

    # Seta saindo para a direita
    arrow_left = int(0.32 * W)
    arrow_right = int(0.92 * W)
    d.line([(arrow_left, mid_y), (arrow_right, mid_y)], fill=color, width=w_line)
    # Cabeça da seta
    head_size = int(0.20 * W)
    d.line([(arrow_right - head_size, mid_y - head_size), (arrow_right, mid_y)], fill=color, width=w_line)
    d.line([(arrow_right - head_size, mid_y + head_size), (arrow_right, mid_y)], fill=color, width=w_line)

    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS))


# ─────────────────────────────────────────────────────────────────────────────
# Classe do Campo Monetário com Underline Dinâmico
# ─────────────────────────────────────────────────────────────────────────────

class _CurrencyField:
    """Campo de entrada financeira com label flutuante e sublinhado interativo no padrão ConnectPlug."""

    def __init__(self, parent, label_text: str, on_change=None):
        self.label_text = label_text
        self.on_change = on_change
        self._raw_cents = 0

        self.container = tk.Frame(parent, bg=_C["page_bg"])

        # Label do campo (ex: Dinheiro, Cartão de Crédito)
        self.lbl_title = tk.Label(
            self.container,
            text=label_text,
            font=_get_font(8.5, "normal"),
            fg=_C["text_gray"],
            bg=_C["page_bg"],
            anchor="w",
            bd=0,
        )
        self.lbl_title.pack(side="top", fill="x", pady=(0, 4))

        # Entrada monetária unificada ("R$ 0,00")
        self.var_value = tk.StringVar(value="R$ 0,00")
        self.entry = tk.Entry(
            self.container,
            textvariable=self.var_value,
            font=_get_font(11, "normal"),
            fg=_C["text_dark"],
            bg=_C["page_bg"],
            bd=0,
            highlightthickness=0,
            insertbackground=_C["primary_blue"],
        )
        self.entry.pack(side="top", fill="x", pady=(0, 4))

        # Linha sublinhada inferior
        self.line = tk.Frame(self.container, bg=_C["line_inactive"], height=1)
        self.line.pack(side="top", fill="x")

        # Eventos
        self.entry.bind("<Key>", self._on_key)
        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)
        self.lbl_title.bind("<Button-1>", lambda _: self.entry.focus_set())

    def _on_key(self, event):
        if event.keysym in ("BackSpace", "Delete"):
            self._raw_cents //= 10
            self._update_display()
            return "break"
        if event.char and event.char.isdigit():
            if self._raw_cents < 99999999:  # Até R$ 999.999,99
                self._raw_cents = self._raw_cents * 10 + int(event.char)
            self._update_display()
            return "break"
        if event.keysym in ("Tab", "Return", "Escape", "Left", "Right", "Up", "Down"):
            return None
        return "break"

    def _update_display(self):
        val = self._raw_cents / 100.0
        val_str = f"R$ {val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        self.var_value.set(val_str)
        if self.on_change:
            self.on_change()

    def _on_focus_in(self, event=None):
        self.line.configure(bg=_C["line_active"], height=2)
        self.lbl_title.configure(fg=_C["primary_blue"])
        self.entry.configure(fg=_C["primary_blue"])

    def _on_focus_out(self, event=None):
        self.line.configure(bg=_C["line_inactive"], height=1)
        self.lbl_title.configure(fg=_C["text_gray"])
        self.entry.configure(fg=_C["text_dark"])

    def get_valor(self) -> float:
        return self._raw_cents / 100.0

    def set_valor(self, val: float):
        self._raw_cents = int(round(val * 100))
        self._update_display()


# ─────────────────────────────────────────────────────────────────────────────
# Página Principal de Fechamento de Caixa
# ─────────────────────────────────────────────────────────────────────────────

class FecharCaixaPage(tk.Frame):
    """Página de Fechamento de Caixa estilo ConnectPlug."""

    def __init__(self, parent, navigate_callback=None, app=None, **kwargs):
        super().__init__(parent, bg=_C["page_bg"], **kwargs)
        self._nav = navigate_callback
        self._app = app
        self._return_to = "home"
        self.caixa_nome = "PDV - Teste 1"

        # Ícones oficiais do sistema
        self._ico_chevron = _load_icon("icon_blue_chevron.png", (11, 15)) or _make_chevron_left((11, 15), (25, 118, 210, 255))
        self._ico_fechar = _make_fechar_icon(size=(22, 22), color=(11, 27, 51, 255))

        self._build_top_bar()
        self._build_content()

        # Vincula atalho Shift+Esc para voltar
        try:
            parent.bind("<Shift-Escape>", lambda _: self._on_voltar(), add="+")
        except Exception:
            pass

    def set_return_to(self, page_id: str):
        self._return_to = page_id or "home"

    def set_caixa_nome(self, nome: str):
        self.caixa_nome = nome or "PDV - Teste 1"
        if hasattr(self, "lbl_caixa_nome"):
            self.lbl_caixa_nome.configure(text=self.caixa_nome)

    # ── 1. Barra Superior ────────────────────────────────────────────────────

    def _build_top_bar(self):
        bar = tk.Frame(self, bg=_C["bar_bg"], height=48)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)

        # Botão VOLTAR (SHIFT + ESC)
        self.btn_voltar = tk.Frame(bar, bg=_C["bar_bg"], cursor="hand2")
        self.btn_voltar.pack(side="left", padx=(14, 16), fill="y")

        lbl_arr = tk.Label(
            self.btn_voltar,
            image=self._ico_chevron,
            bg=_C["bar_bg"],
            bd=0,
        )
        lbl_arr.pack(side="left", padx=(0, 10))

        txt_box = tk.Frame(self.btn_voltar, bg=_C["bar_bg"])
        txt_box.pack(side="left", fill="y", pady=6)

        lbl_v = tk.Label(
            txt_box,
            text="VOLTAR",
            font=_get_font(10.5, "bold"),
            fg="#424242",
            bg=_C["bar_bg"],
            bd=0,
            anchor="w",
        )
        lbl_v.pack(side="top", fill="x")

        lbl_sc = tk.Label(
            txt_box,
            text="(SHIFT + ESC)",
            font=_get_font(8.5, "normal"),
            fg="#757575",
            bg=_C["bar_bg"],
            bd=0,
            anchor="w",
        )
        lbl_sc.pack(side="top", fill="x")

        for w in (self.btn_voltar, lbl_arr, txt_box, lbl_v, lbl_sc):
            w.bind("<Button-1>", lambda _: self._on_voltar())
            w.bind("<Enter>", lambda _: [self.btn_voltar.configure(bg="#F1F5F9"), lbl_arr.configure(bg="#F1F5F9"), txt_box.configure(bg="#F1F5F9"), lbl_v.configure(bg="#F1F5F9"), lbl_sc.configure(bg="#F1F5F9")])
            w.bind("<Leave>", lambda _: [self.btn_voltar.configure(bg=_C["bar_bg"]), lbl_arr.configure(bg=_C["bar_bg"]), txt_box.configure(bg=_C["bar_bg"]), lbl_v.configure(bg=_C["bar_bg"]), lbl_sc.configure(bg=_C["bar_bg"])])

        # Divisor vertical sutil
        tk.Frame(bar, bg=_C["divider"], width=1).pack(side="left", fill="y", pady=8)

        # Nome da sessão/caixa (ex: "PDV - Teste 1")
        self.lbl_caixa_nome = tk.Label(
            bar,
            text=self.caixa_nome,
            font=_get_font(10.5, "normal"),
            fg="#424242",
            bg=_C["bar_bg"],
            bd=0,
        )
        self.lbl_caixa_nome.pack(side="left", padx=(16, 0))

        # Borda inferior da barra superior
        tk.Frame(self, bg=_C["bar_border"], height=1).pack(side="top", fill="x")

    # ── 2. Conteúdo Principal ────────────────────────────────────────────────

    def _build_content(self):
        # Container centralizado com margens adequadas
        container = tk.Frame(self, bg=_C["page_bg"])
        container.pack(side="top", fill="x", padx=36, pady=(24, 20))

        # Cabeçalho da página: Ícone + Título
        header_row = tk.Frame(container, bg=_C["page_bg"])
        header_row.pack(side="top", fill="x")

        lbl_ico = tk.Label(
            header_row,
            image=self._ico_fechar,
            bg=_C["page_bg"],
            bd=0,
        )
        lbl_ico.pack(side="left", padx=(0, 10))

        lbl_title = tk.Label(
            header_row,
            text="Fechamento de caixa",
            font=_get_font(15, "bold"),
            fg=_C["primary_navy"],
            bg=_C["page_bg"],
            bd=0,
            anchor="w",
        )
        lbl_title.pack(side="left")

        # Subtítulo: Informe os valores
        lbl_subtitle = tk.Label(
            container,
            text="Informe os valores",
            font=_get_font(9.5, "bold"),
            fg=_C["primary_navy"],
            bg=_C["page_bg"],
            bd=0,
            anchor="w",
        )
        lbl_subtitle.pack(side="top", fill="x", pady=(2, 22))

        # ── Formulário Financeiro ──────────────────────────────────────────

        # 1. Campo Dinheiro (Largura total)
        self.field_dinheiro = _CurrencyField(container, "Dinheiro")
        self.field_dinheiro.container.pack(side="top", fill="x", pady=(0, 16))

        # 2. Grid de 2 colunas para os demais campos
        grid_frame = tk.Frame(container, bg=_C["page_bg"])
        grid_frame.pack(side="top", fill="x")
        grid_frame.columnconfigure(0, weight=1)
        grid_frame.columnconfigure(1, weight=1)

        # Linha 1: Cartão de Crédito e Cartão de Débito
        self.field_credito = _CurrencyField(grid_frame, "Cartão de Crédito")
        self.field_credito.container.grid(row=0, column=0, sticky="ew", padx=(0, 24), pady=(0, 16))

        self.field_debito = _CurrencyField(grid_frame, "Cartão de Débito")
        self.field_debito.container.grid(row=0, column=1, sticky="ew", padx=(24, 0), pady=(0, 16))

        # Linha 2: Voucher e Outros
        self.field_voucher = _CurrencyField(grid_frame, "Voucher")
        self.field_voucher.container.grid(row=1, column=0, sticky="ew", padx=(0, 24), pady=(0, 22))

        self.field_outros = _CurrencyField(grid_frame, "Outros")
        self.field_outros.container.grid(row=1, column=1, sticky="ew", padx=(24, 0), pady=(0, 22))

        # ── Botão de Ação: FECHAR CAIXA ────────────────────────────────────

        self.btn_fechar = tk.Button(
            container,
            text="FECHAR CAIXA",
            font=_get_font(10.5, "bold"),
            fg=_C["btn_text"],
            bg=_C["primary_blue"],
            activeforeground=_C["btn_text"],
            activebackground=_C["blue_hover"],
            bd=0,
            relief="flat",
            cursor="hand2",
            height=2,
            command=self._on_confirmar_fechamento,
        )
        self.btn_fechar.pack(side="top", fill="x")

        self.btn_fechar.bind("<Enter>", lambda _: self.btn_fechar.configure(bg=_C["blue_hover"]))
        self.btn_fechar.bind("<Leave>", lambda _: self.btn_fechar.configure(bg=_C["primary_blue"]))

    # ── 3. Ações ────────────────────────────────────────────────────────────

    def _on_voltar(self):
        """Retorna para a página anterior (balcão ou home)."""
        target = self._return_to if self._return_to else "home"
        if self._nav:
            self._nav(target)

    def _on_confirmar_fechamento(self):
        """Coleta os valores e abre o popup de confirmação."""
        valores = {
            "dinheiro":        self.field_dinheiro.get_valor(),
            "cartao_credito":  self.field_credito.get_valor(),
            "cartao_debito":   self.field_debito.get_valor(),
            "voucher":         self.field_voucher.get_valor(),
            "outros":          self.field_outros.get_valor(),
        }
        total = sum(valores.values())
        valores["total"] = total
        self._show_confirm_dialog(valores, total)

    def _show_confirm_dialog(self, valores: dict, total: float):
        """Abre modal in-app centralizado de confirmação de fechamento de caixa."""
        root_win = self._app or self.winfo_toplevel()
        root_win.update_idletasks()

        rw = root_win.winfo_width()
        rh = root_win.winfo_height()

        # Se já houver overlay aberto, remove antes de criar outro
        if hasattr(self, "_confirm_overlay") and self._confirm_overlay:
            try:
                self._confirm_overlay.destroy()
            except Exception:
                pass
            self._confirm_overlay = None

        # 1. Overlay container preenchendo 100% do aplicativo
        overlay = tk.Frame(root_win)
        overlay.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        overlay.lift()
        self._confirm_overlay = overlay

        # 2. Canvas para fundo escurecido semi-transparente realista
        canv = tk.Canvas(overlay, highlightthickness=0, bd=0)
        canv.place(x=0, y=0, relwidth=1.0, relheight=1.0)

        try:
            from PIL import ImageGrab
            rx = root_win.winfo_rootx()
            ry = root_win.winfo_rooty()
            snap = ImageGrab.grab(bbox=(rx, ry, rx + rw, ry + rh))
            dimmed = snap.point(lambda p: int(p * 0.45))
            tk_scrim_img = ImageTk.PhotoImage(dimmed)
            canv._scrim_ref = tk_scrim_img
            canv.create_image(0, 0, anchor="nw", image=tk_scrim_img)
        except Exception:
            overlay.configure(bg="#1A2533")
            canv.configure(bg="#1A2533")

        # 3. Card do modal centralizado exatamente no meio do app
        card_w = 420
        card_h = 132

        card = tk.Frame(overlay, bg="#FFFFFF", bd=0, highlightthickness=1, highlightbackground="#BDBDBD")
        card.place(relx=0.5, rely=0.5, anchor="center", width=card_w, height=card_h)
        card.lift()

        # Fontes do popup — usa _get_font para consistência com o restante da página
        _font_msg   = _get_font(10.5)             # mensagem principal — regular 10.5pt
        _font_btn   = _get_font(10.5)             # CANCELAR — regular 10.5pt
        _font_btn_b = _get_font(10.5, "bold")     # CONFIRMAR — bold 10.5pt
        _font_sub   = _get_font(8.5)              # (ESC) / (ENTER) — 8.5pt

        # Texto de confirmação
        if total <= 0:
            msg_text = "Deseja confirmar o fechamento de caixa com\nvalores zerados?"
        else:
            val_fmt = f"{total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            msg_text = f"Deseja confirmar o fechamento de caixa no valor\ntotal de R$ {val_fmt}?"

        msg_box = tk.Frame(card, bg="#FFFFFF")
        msg_box.pack(side="top", fill="both", expand=True, padx=22, pady=(18, 12))

        lbl_msg = tk.Label(
            msg_box,
            text=msg_text,
            font=_font_msg,
            fg="#263238",
            bg="#FFFFFF",
            bd=0,
            justify="left",
            wraplength=card_w - 44,
            anchor="w",
        )
        lbl_msg.pack(side="left", fill="both", expand=True)

        # Linha divisória horizontal sutil
        tk.Frame(card, bg="#E0E0E0", height=1).pack(side="top", fill="x")

        # Barra de botões (50% / 50%)
        btn_bar = tk.Frame(card, bg="#F5F5F5", height=48)
        btn_bar.pack(side="bottom", fill="x")
        btn_bar.pack_propagate(False)

        def _fechar_dialog():
            if hasattr(self, "_confirm_overlay") and self._confirm_overlay:
                try:
                    self._confirm_overlay.destroy()
                except Exception:
                    pass
                self._confirm_overlay = None

        def _efetivar():
            _fechar_dialog()
            self._efetivar_fechamento(valores)

        # Botão CANCELAR (ESC) - lado esquerdo
        btn_cancel = tk.Frame(btn_bar, bg="#F5F5F5", cursor="hand2")
        btn_cancel.place(relx=0.0, rely=0.0, relwidth=0.5, relheight=1.0)

        box_cancel_txt = tk.Frame(btn_cancel, bg="#F5F5F5")
        box_cancel_txt.place(relx=0.5, rely=0.5, anchor="center")

        lbl_c_main = tk.Label(
            box_cancel_txt,
            text="CANCELAR",
            font=_font_btn,
            fg="#424242",
            bg="#F5F5F5",
            bd=0
        )
        lbl_c_main.pack(side="left", padx=(0, 4))

        lbl_c_esc = tk.Label(
            box_cancel_txt,
            text="(ESC)",
            font=_font_sub,
            fg="#757575",
            bg="#F5F5F5",
            bd=0
        )
        lbl_c_esc.pack(side="left")

        for w in (btn_cancel, box_cancel_txt, lbl_c_main, lbl_c_esc):
            w.bind("<Button-1>", lambda _: _fechar_dialog())
            w.bind("<Enter>", lambda _: [btn_cancel.configure(bg="#EEEEEE"), box_cancel_txt.configure(bg="#EEEEEE"), lbl_c_main.configure(bg="#EEEEEE"), lbl_c_esc.configure(bg="#EEEEEE")])
            w.bind("<Leave>", lambda _: [btn_cancel.configure(bg="#F5F5F5"), box_cancel_txt.configure(bg="#F5F5F5"), lbl_c_main.configure(bg="#F5F5F5"), lbl_c_esc.configure(bg="#F5F5F5")])

        # Divisor vertical entre os botões
        tk.Frame(btn_bar, bg="#E0E0E0", width=1).place(relx=0.5, rely=0.0, relheight=1.0)

        # Botão CONFIRMAR (ENTER) - lado direito (verde)
        btn_conf = tk.Frame(btn_bar, bg="#4CAF50", cursor="hand2")
        btn_conf.place(relx=0.5, rely=0.0, relwidth=0.5, relheight=1.0)

        box_conf_txt = tk.Frame(btn_conf, bg="#4CAF50")
        box_conf_txt.place(relx=0.5, rely=0.5, anchor="center")

        lbl_conf_main = tk.Label(
            box_conf_txt,
            text="CONFIRMAR",
            font=_font_btn_b,
            fg="#FFFFFF",
            bg="#4CAF50",
            bd=0
        )
        lbl_conf_main.pack(side="left", padx=(0, 4))

        lbl_conf_ent = tk.Label(
            box_conf_txt,
            text="(ENTER)",
            font=_font_sub,
            fg="#E8F5E9",
            bg="#4CAF50",
            bd=0
        )
        lbl_conf_ent.pack(side="left")

        for w in (btn_conf, box_conf_txt, lbl_conf_main, lbl_conf_ent):
            w.bind("<Button-1>", lambda _: _efetivar())
            w.bind("<Enter>", lambda _: [btn_conf.configure(bg="#43A047"), box_conf_txt.configure(bg="#43A047"), lbl_conf_main.configure(bg="#43A047"), lbl_conf_ent.configure(bg="#43A047")])
            w.bind("<Leave>", lambda _: [btn_conf.configure(bg="#4CAF50"), box_conf_txt.configure(bg="#4CAF50"), lbl_conf_main.configure(bg="#4CAF50"), lbl_conf_ent.configure(bg="#4CAF50")])

        # Atalhos de teclado no modal e clique fora
        canv.bind("<Button-1>", lambda _: _fechar_dialog())
        overlay.bind("<Button-1>", lambda _: _fechar_dialog())
        card.bind("<Button-1>", lambda _: "break")
        msg_box.bind("<Button-1>", lambda _: "break")
        lbl_msg.bind("<Button-1>", lambda _: "break")

        def _on_key(event):
            if not (hasattr(self, "_confirm_overlay") and self._confirm_overlay):
                return
            if event.keysym == "Escape":
                _fechar_dialog()
                return "break"
            if event.keysym == "Return":
                _efetivar()
                return "break"

        overlay.bind_all("<Escape>", _on_key, add="+")
        overlay.bind_all("<Return>", _on_key, add="+")
        card.focus_set()

    def _efetivar_fechamento(self, valores: dict):
        """Salva o fechamento de caixa e exibe a página de resumo."""
        # Garante remoção de overlay de confirmação se ainda estiver visível
        if hasattr(self, "_confirm_overlay") and self._confirm_overlay:
            try:
                self._confirm_overlay.destroy()
            except Exception:
                pass
            self._confirm_overlay = None

        now = datetime.datetime.now()
        aberto_em = "—"
        try:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            abertura_file = os.path.join(base_dir, "data", "abertura_caixa.json")
            if os.path.exists(abertura_file):
                with open(abertura_file, "r", encoding="utf-8") as f:
                    ab = json.load(f)
                    if isinstance(ab, list) and ab:
                        last = ab[-1]
                        aberto_em = f"{last.get('data', '')} {last.get('hora', '')}".strip()
                    elif isinstance(ab, dict):
                        aberto_em = f"{ab.get('data', '')} {ab.get('hora', '')}".strip()
        except Exception:
            pass

        total = sum(valores.values()) if valores else 0.0

        if aberto_em == "—":
            aberto_em = now.strftime("%d/%m") + " 19:58"

        dados_resumo = {
            "info_gerais": {
                "pdv":                  getattr(self, "caixa_nome", "PDV - Teste 1"),
                "caixa":                "Conta Teste",
                "aberto_em":            aberto_em,
                "valor_abertura":       0.0,
                "fechado_em":           now.strftime("%d/%m %H:%M"),
                "valor_fechamento":     total,
                "total_vendas":         0,
                "total_cancelamentos":  0,
            },
            "valores_informados": {
                "dinheiro":          {"informado": valores.get("dinheiro", 0.0),       "registrado": 0.0},
                "cartao_de_credito": {"informado": valores.get("cartao_credito", 0.0), "registrado": 0.0},
                "cartao_de_debito":  {"informado": valores.get("cartao_debito", 0.0),  "registrado": 0.0},
                "voucher":           {"informado": valores.get("voucher", 0.0),         "registrado": 0.0},
                "outros":            {"informado": valores.get("outros", 0.0),          "registrado": 0.0},
            },
            "sangria_reforco":  {"total": 0.0, "operacoes": []},
            "credito_clientes": {"total": 0.0, "operacoes": []},
        }

        # Grava registro em arquivo local
        try:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            data_dir = os.path.join(base_dir, "data")
            os.makedirs(data_dir, exist_ok=True)
            fechamento_file = os.path.join(data_dir, "fechamento_caixa.json")
            historico = []
            if os.path.exists(fechamento_file):
                try:
                    with open(fechamento_file, "r", encoding="utf-8") as f:
                        historico = json.load(f)
                except Exception:
                    historico = []
            registro = {
                "id":     len(historico) + 1,
                "data":   now.strftime("%d/%m/%Y"),
                "hora":   now.strftime("%H:%M:%S"),
                "caixa":  getattr(self, "caixa_nome", ""),
                "valores": valores,
            }
            historico.append(registro)
            with open(fechamento_file, "w", encoding="utf-8") as f:
                json.dump(historico, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

        # Navega para a página de resumo
        if self._app and hasattr(self._app, "show_fechamento_resumo"):
            self._app.show_fechamento_resumo(dados_resumo)
        elif self._app and hasattr(self._app, "_show_login"):
            self._app._show_login()
        elif self._nav:
            self._nav("home")
