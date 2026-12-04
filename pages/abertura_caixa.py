"""
PDV - Ponto de Venda
Página: Abertura de Caixa
- Card centralizado estilo ConnectPlug
- Campos: PDV (dropdown), Usuário (dropdown), Senha
- Botão ABRIR CAIXA navega para home
"""

import os
import sys
import json
import tkinter as tk
import customtkinter as ctk
import datetime
from PIL import Image, ImageDraw, ImageFilter, ImageTk

from config import COLORS
from data.vendedores_db import get_all_vendedores


def _create_floating_card_shadow_image(card_w, card_h, pad_x=24, pad_top=18, pad_bot=28, radius=16, alpha=45):
    """Cria imagem com sombra suave em todos os 4 lados e card branco com cantos arredondados perfeitos."""
    cw = card_w + 2 * pad_x
    ch = card_h + pad_top + pad_bot
    bg_color = (243, 245, 249, 255)

    # Super-sampling 2x para cantos super nítidos e sombra ultra suave
    scale = 2
    scw = cw * scale
    sch = ch * scale
    spad_x = pad_x * scale
    spad_top = pad_top * scale
    scard_w = card_w * scale
    scard_h = card_h * scale
    sradius = radius * scale

    im = Image.new("RGBA", (scw, sch), bg_color)
    sh = Image.new("RGBA", (scw, sch), (0, 0, 0, 0))
    d_sh = ImageDraw.Draw(sh)

    # Sombra 360° com leve deslocamento para baixo (4px)
    d_sh.rounded_rectangle(
        [spad_x, spad_top + 4 * scale, spad_x + scard_w, spad_top + 4 * scale + scard_h],
        radius=sradius,
        fill=(0, 0, 0, alpha),
    )
    sh_blurred = sh.filter(ImageFilter.GaussianBlur(radius=8 * scale))
    im.alpha_composite(sh_blurred)

    # Card branco com cantos arredondados anti-aliased
    d_card = ImageDraw.Draw(im)
    d_card.rounded_rectangle(
        [spad_x, spad_top, spad_x + scard_w, spad_top + scard_h],
        radius=sradius,
        fill=(255, 255, 255, 255),
    )

    im = im.resize((cw, ch), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(im)


def _create_dropdown_shadow_image(card_w, card_h, pad_x=12, pad_top=4, pad_bot=14, radius=3, alpha=38):
    """Cria imagem com sombra suave 360° para o menu dropdown flutuante sem bordas."""
    cw = card_w + 2 * pad_x
    ch = card_h + pad_top + pad_bot
    im = Image.new("RGBA", (cw, ch), (255, 255, 255, 255))
    sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d_sh = ImageDraw.Draw(sh)
    # Sombra suave com leve deslocamento para baixo (2px)
    d_sh.rounded_rectangle(
        [pad_x, pad_top + 2, pad_x + card_w, pad_top + 2 + card_h],
        radius=radius,
        fill=(0, 0, 0, alpha),
    )
    blurred = sh.filter(ImageFilter.GaussianBlur(radius=5))
    im.alpha_composite(blurred)
    # Card branco central
    d_card = ImageDraw.Draw(im)
    d_card.rounded_rectangle(
        [pad_x, pad_top, pad_x + card_w, pad_top + card_h],
        radius=radius,
        fill=(255, 255, 255, 255),
    )
    return ImageTk.PhotoImage(im)


def _make_lock_photo(size: int = 18, color: str = "#7B8794"):
    """Gera ícone de cadeado sólido anti-aliased com PIL."""
    try:
        from PIL import Image, ImageDraw, ImageTk
        scale = 4
        s = size * scale
        img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # ── Corpo: retângulo arredondado na metade inferior ──
        bx1 = s * 0.15
        bx2 = s * 0.85
        by1 = s * 0.44   # topo do corpo (sobreposição com alça)
        by2 = s * 0.92   # base
        r   = int(s * 0.10)
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=r, fill=color)

        # ── Alça: arco semicircular sobre o corpo ──
        aw  = int(s * 0.11)   # espessura da alça
        ax1 = s * 0.28
        ax2 = s * 0.72
        ay1 = s * 0.08
        ay2 = s * 0.58        # desce até dentro do corpo para fechar
        draw.arc([ax1, ay1, ax2, ay2], start=180, end=0, fill=color, width=aw)

        img = img.resize((size, size), Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(img)
    except Exception:
        return None


def _make_chevron_photo(size: int = 18, color: str = "#1976D2", thickness: int = 2):
    """Gera um triângulo sólido preenchido apontando para baixo, anti-aliased com PIL."""
    try:
        from PIL import Image, ImageDraw, ImageTk
        scale = 4                          # super-sample 4×
        s = size * scale
        img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        pad_x = s * 0.15
        top_y  = s * 0.28
        bot_y  = s * 0.72
        # Triângulo sólido: ponta em baixo
        points = [
            (pad_x,      top_y),   # canto esquerdo
            (s - pad_x,  top_y),   # canto direito
            (s / 2,      bot_y),   # ponta inferior
        ]
        draw.polygon(points, fill=color)
        img = img.resize((size, size), Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(img)
    except Exception:
        return None


# ── Helpers de fonte ────────────────────────────────────────────────────────

def _get_font(size: float, weight: str = "normal") -> tuple:
    size_pt = max(8, int(round(float(size))))
    bold = "bold" if weight == "bold" else "normal"
    return ("Segoe UI", size_pt, bold)


def _get_ctk_font(size: float, weight: str = "normal"):
    size_pt = max(8, int(round(float(size))))
    bold = "bold" if weight == "bold" else "normal"
    return ctk.CTkFont(family="Segoe UI", size=size_pt, weight=bold)


# ── Constantes de cor (Paleta Oficial Pães Carioca) ──────────────────────────

_brand_color = COLORS.get("total_bg", "#0B1B33")
_brand_hover = COLORS.get("primary_hover", "#162B4E")

_C = {
    "brand":       _brand_color,                        # #0B1B33 (Azul Marinho Oficial)
    "brand_hover": _brand_hover,                        # #162B4E (Hover Pães Carioca)
    "brand_sub":   COLORS.get("text_secondary", "#566178"), # Subtítulo
    "bg":          COLORS.get("bg_screen", "#F3F5F9"),  # Fundo da tela
    "white":       "#FFFFFF",
    "border":      COLORS.get("border", "#DDE3EC"),
    "divider":     "#CBD5E1",
    "text_dark":   COLORS.get("text_primary", "#0F1A2E"),
    "text_gray":   COLORS.get("sidebar_text", "#64748B"),
    "text_hint":   "#94A3B8",
}


class AberturaPage(ctk.CTkFrame):
    """Tela de Abertura de Caixa — aparece após o login, antes do Home."""

    def __init__(self, parent, navigate_callback, app=None, usuario: str = "Admin", **kwargs):
        super().__init__(parent, fg_color=_C["bg"], corner_radius=0, **kwargs)
        self._nav = navigate_callback
        self._app = app
        self._usuario = usuario

        # Estado dos dropdowns
        self._pdv_options = self._load_pdv_options()
        self._usuario_options = self._load_usuario_options()
        self._selected_pdv = tk.StringVar(value="")
        self._selected_usuario = tk.StringVar(value="")

        # Exibe dropdowns
        self._pdv_menu_open = False
        self._usuario_menu_open = False
        self._pdv_menu_frame = None
        self._usuario_menu_frame = None

        self._load_icons()
        self._chevron_photo = _make_chevron_photo(size=14, color=_brand_color, thickness=2)
        self._lock_photo    = _make_lock_photo(size=18, color=_brand_color)
        self._build_ui()
        # Registra handler global UMA VEZ após a janela estar pronta
        self._global_click_registered = False
        self.after(50, self._register_global_click_once)

    def _load_icons(self):
        """Carrega ícone vetorial anti-aliased de boas-vindas com linhas mais grossas e tamanho maior."""
        assets_dir = os.path.join(
            getattr(self._app, "base_dir", None) or os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))
            ),
            "assets",
        )
        ico_path = os.path.join(assets_dir, "icon_welcome_smile_36.png")
        if not os.path.exists(ico_path):
            ico_path = os.path.join(assets_dir, "icon_welcome_smile.png")
        self._smile_photo = None
        if os.path.exists(ico_path):
            try:
                from PIL import Image, ImageTk
                im = Image.open(ico_path)
                if im.size != (36, 36):
                    im = im.resize((36, 36), Image.Resampling.LANCZOS)
                self._smile_photo = ImageTk.PhotoImage(im)
            except Exception:
                self._smile_photo = None

    # ── Dados ────────────────────────────────────────────────────────────────

    def _load_pdv_options(self) -> list:
        """Carrega opções de PDV do arquivo de config ou usa padrão."""
        try:
            base = getattr(self._app, "base_dir", None) or os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))
            )
            cfg = os.path.join(base, "data", "caixa_config.json")
            if os.path.exists(cfg):
                with open(cfg, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    return [d.get("nome", str(d)) for d in data if d.get("nome")]
                if isinstance(data, dict) and "nome" in data:
                    return [data["nome"]]
        except Exception:
            pass
        return ["PDV - Teste 1", "PDV - Teste 2"]

    def _load_usuario_options(self) -> list:
        """Carrega lista de usuários/vendedores."""
        try:
            vendedores = get_all_vendedores()
            return [v.get("nome", "") for v in vendedores if v.get("nome")]
        except Exception:
            pass
        return ["Conta Teste", "Vendedor - Teste 1"]

    # ── UI ───────────────────────────────────────────────────────────────────

    def _build_ui(self):
        self.configure(fg_color=_C["bg"])

        card_w = 920
        card_h = 520
        pad_x = 24
        pad_top = 18
        pad_bot = 28
        inset = 5   # pequeno recuo interno para preservar os cantos arredondados

        canv_w = card_w + 2 * pad_x
        canv_h = card_h + pad_top + pad_bot

        # ── Canvas que renderiza a sombra 360° e o card branco arredondado ──
        self._shadow_canvas = tk.Canvas(
            self, width=canv_w, height=canv_h,
            bg=_C["bg"], highlightthickness=0, bd=0,
        )
        self._shadow_canvas.place(relx=0.5, rely=0.5, anchor="center")

        self._shadow_img = _create_floating_card_shadow_image(
            card_w, card_h,
            pad_x=pad_x, pad_top=pad_top, pad_bot=pad_bot,
            radius=16, alpha=45,
        )
        self._shadow_canvas.create_image(0, 0, anchor="nw", image=self._shadow_img)

        # ── Frame interno onde ficam os campos e botões ──
        self.card = tk.Frame(
            self._shadow_canvas,
            bg=_C["white"],
            bd=0,
            highlightthickness=0,
        )
        self._shadow_canvas.create_window(
            pad_x + inset,
            pad_top + inset,
            anchor="nw",
            window=self.card,
            width=card_w - 2 * inset,
            height=card_h - 2 * inset,
        )

        self._build_card_header()
        self._build_card_body()

    def _build_card_header(self):
        """Topo do card: label PDV + linha divisora."""
        hdr = tk.Frame(self.card, bg=_C["white"])
        hdr.pack(fill="x", padx=16, pady=(6, 0))

        # Label "PDV" centralizado no topo com tipografia Segoe UI nítida
        tk.Label(
            hdr,
            text="PDV",
            font=("Segoe UI", 13, "bold"),
            fg="#374151",
            bg=_C["white"],
        ).pack(pady=(18, 10))

        # Linha divisora com recuo lateral (não fica de ponta a ponta, na cor oficial do app)
        tk.Frame(hdr, bg=_C["brand"], height=2).pack(fill="x", padx=32, pady=(0, 0))

    def _build_card_body(self):
        """Corpo do card: ícone + título + campos + botão."""
        body = tk.Frame(self.card, bg=_C["white"])
        body.pack(fill="both", expand=True, padx=32, pady=(18, 24))

        # ── Linha: ícone + título ──────────────────────────────────────────
        top_row = tk.Frame(body, bg=_C["white"])
        top_row.pack(fill="x", pady=(0, 0))

        # Container do título
        title_box = tk.Frame(top_row, bg=_C["white"])
        title_box.pack(side="left", fill="y")

        # Linha 1: Ícone vetorial + "Bem-vindo de volta"
        h1_row = tk.Frame(title_box, bg=_C["white"])
        h1_row.pack(anchor="w")

        if getattr(self, "_smile_photo", None):
            self.lbl_smile = tk.Label(h1_row, image=self._smile_photo, bg=_C["white"], bd=0)
            self.lbl_smile.pack(side="left", padx=(0, 12))

        tk.Label(
            h1_row,
            text="Bem-vindo de volta",
            font=("Segoe UI", 18, "bold"),
            fg=_C["brand"],
            bg=_C["white"],
            bd=0,
        ).pack(side="left")

        # Linha 2: "Abertura de caixa" (alinhada à esquerda)
        tk.Label(
            title_box,
            text="Abertura de caixa",
            font=("Segoe UI", 12),
            fg=_C["brand_sub"],
            bg=_C["white"],
            bd=0,
        ).pack(anchor="w", pady=(3, 0))

        # ── Campo PDV ─────────────────────────────────────────────────────
        self._build_dropdown_field(
            body,
            label="PDV",
            var=self._selected_pdv,
            options=self._pdv_options,
            placeholder="Selecione o PDV",
            attr_prefix="pdv",
            pady_top=34,
        )

        # ── Campo Usuário ─────────────────────────────────────────────────
        self._build_dropdown_field(
            body,
            label="Usuário",
            var=self._selected_usuario,
            options=self._usuario_options,
            placeholder="Usuário",
            attr_prefix="usuario",
            pady_top=34,
            show_label=False,
            show_arrow=True,
        )

        # ── Campo Senha ───────────────────────────────────────────────────
        senha_wrap = tk.Frame(body, bg=_C["white"])
        senha_wrap.pack(fill="x", pady=(34, 0))

        senha_row = tk.Frame(senha_wrap, bg=_C["white"])
        senha_row.pack(fill="x")

        self._senha_var = tk.StringVar()
        self._senha_entry = tk.Entry(
            senha_row,
            textvariable=self._senha_var,
            show="*",
            font=_get_font(11),
            fg=_C["text_dark"],
            bg=_C["white"],
            bd=0,
            highlightthickness=0,
            relief="flat",
        )
        self._senha_entry.insert(0, "")
        # placeholder manual
        self._senha_placeholder = True
        self._senha_entry.insert(0, "Senha")
        self._senha_entry.configure(fg=_C["text_hint"])
        self._senha_entry.pack(side="left", fill="x", expand=True, ipady=4)
        self._senha_entry.bind("<FocusIn>", self._on_senha_focus_in)
        self._senha_entry.bind("<FocusOut>", self._on_senha_focus_out)
        self._senha_entry.bind("<Return>", lambda e: self._on_abrir_caixa())

        # Ícone cadeado PIL
        if getattr(self, "_lock_photo", None):
            tk.Label(senha_row, image=self._lock_photo, bg=_C["white"], bd=0).pack(
                side="right", padx=(4, 8)
            )

        self._senha_line = tk.Frame(senha_wrap, bg=_C["divider"], height=1)
        self._senha_line.pack(fill="x", pady=(2, 0))

        # ── Botão ABRIR CAIXA ─────────────────────────────────────────────
        self._btn_abrir = tk.Button(
            body,
            text="ABRIR CAIXA",
            font=_get_font(13, "bold"),
            fg=_C["white"],
            bg="#1E88E5",
            activebackground="#1976D2",
            activeforeground=_C["white"],
            relief="flat",
            bd=0,
            pady=13,
            cursor="hand2",
            highlightthickness=0,
            command=self._on_abrir_caixa,
        )
        self._btn_abrir.pack(fill="x", pady=(36, 0))

    def _build_dropdown_field(
        self, parent, label, var, options, placeholder, attr_prefix, pady_top=12,
        show_label=True, show_arrow=True,
    ):
        """Cria um campo dropdown estilo ConnectPlug com linha inferior."""
        wrap = tk.Frame(parent, bg=_C["white"])
        wrap.pack(fill="x", pady=(pady_top, 0))

        # Label acima do campo — cinza pequeno
        lbl = tk.Label(
            wrap,
            text=label,
            font=_get_font(11),
            fg=_C["text_gray"],
            bg=_C["white"],
        )
        if show_label:
            lbl.pack(anchor="w", pady=(0, 0))
        setattr(self, f"_{attr_prefix}_label", lbl)

        # Linha clicável com texto + seta
        row = tk.Frame(wrap, bg=_C["white"], cursor="hand2")
        row.pack(fill="x", pady=(0, 0))

        value_lbl = tk.Label(
            row,
            text=placeholder,
            font=_get_font(11),
            fg="#94A3B8",
            bg=_C["white"],
            anchor="w",
        )
        value_lbl.pack(side="left", fill="x", expand=True, ipady=0)
        setattr(self, f"_{attr_prefix}_value_lbl", value_lbl)

        if self._chevron_photo:
            arrow_lbl = tk.Label(
                row,
                image=self._chevron_photo,
                bg=_C["white"],
                cursor="hand2",
            )
        else:
            arrow_lbl = tk.Label(
                row,
                text="▼",
                font=_get_font(9),
                fg="#555E6B",
                bg=_C["white"],
                cursor="hand2",
            )
        if show_arrow:
            arrow_lbl.pack(side="right", padx=(4, 8))

        # Linha inferior — cinza por padrão, 1px
        line = tk.Frame(wrap, bg=_C["divider"], height=1)
        line.pack(fill="x", pady=(2, 0))
        setattr(self, f"_{attr_prefix}_line", line)

        # Bind cliques
        for w in (row, value_lbl, arrow_lbl):
            w.bind("<Button-1>", lambda e, p=attr_prefix, o=options, v=var, pl=placeholder:
                   self._toggle_dropdown(p, o, v, pl, wrap))
        var.trace_add("write", lambda *a, p=attr_prefix, pl=placeholder:
                      self._on_var_changed(p, pl))

    # ── Dropdown ─────────────────────────────────────────────────────────────

    def _register_global_click_once(self):
        """Registra UMA VEZ o handler global de clique na janela raiz."""
        if getattr(self, "_global_click_registered", False):
            return
        try:
            top = self.winfo_toplevel()
            top.bind("<Button-1>", self._on_global_click, add="+")
            self._global_click_registered = True
        except Exception:
            pass

    def _is_inside_dropdown(self, widget, canv):
        """Sobe a hierarquia de masters para ver se widget é filho de canv."""
        w = widget
        while w is not None:
            if w is canv:
                return True
            try:
                w = w.master
            except Exception:
                break
        return False

    def _on_global_click(self, event):
        """Fecha dropdowns quando o clique cai fora do menu aberto."""
        # Ignora o clique que acabou de abrir o dropdown (mesmo evento)
        if getattr(self, "_dropdown_just_opened", False):
            self._dropdown_just_opened = False
            return

        for prefix in ("pdv", "usuario"):
            canv = getattr(self, f"_{prefix}_menu_canvas", None)
            if canv is None:
                continue
            try:
                if not canv.winfo_exists():
                    setattr(self, f"_{prefix}_menu_canvas", None)
                    continue
            except Exception:
                setattr(self, f"_{prefix}_menu_canvas", None)
                continue
            if not self._is_inside_dropdown(event.widget, canv):
                self._close_all_dropdowns()
            return

    def _close_all_dropdowns(self, *_):
        """Destrói todos os menus de dropdown abertos."""
        for prefix in ("pdv", "usuario"):
            canv_attr = f"_{prefix}_menu_canvas"
            canv = getattr(self, canv_attr, None)
            if canv is not None:
                try:
                    if canv.winfo_exists():
                        canv.destroy()
                except Exception:
                    pass
                setattr(self, canv_attr, None)
            setattr(self, f"_{prefix}_menu_frame", None)

    def _toggle_dropdown(self, prefix, options, var, placeholder, anchor_widget):
        """Abre ou fecha o dropdown do campo indicado."""
        canv_attr = f"_{prefix}_menu_canvas"
        existing = getattr(self, canv_attr, None)
        is_open = False
        if existing is not None:
            try:
                is_open = existing.winfo_exists()
            except Exception:
                pass
        if is_open:
            self._close_all_dropdowns()
            return
        self._close_all_dropdowns()
        self._open_dropdown_menu(prefix, options, var, placeholder, anchor_widget)

    def _offset_in_card(self, widget):
        """Retorna a posição (x, y) do widget relativa ao self.card."""
        w = widget
        total_x = 0
        total_y = 0
        while w and w != self.card:
            total_x += w.winfo_x()
            total_y += w.winfo_y()
            try:
                w = w.master
            except Exception:
                break
        return total_x, total_y

    def _open_dropdown_menu(self, prefix, options, var, placeholder, anchor_widget):
        """Cria o menu flutuante abaixo do campo, sem bordas, com sombra suave e scroll acima do botão."""
        if not options:
            return

        self._register_global_click_once()
        self.card.update_idletasks()
        anchor_widget.update_idletasks()

        total_x, total_y = self._offset_in_card(anchor_widget)
        aw = anchor_widget.winfo_width()
        menu_w = max(aw, 240)

        row_h = 46
        pad_container = 8
        pad_x = 12
        pad_top = 4
        pad_bot = 12

        # ── Calcula posição Y e limite inferior para nunca cobrir ABRIR CAIXA ──
        menu_y = total_y + 22 if prefix == "pdv" else total_y + 2
        menu_top = menu_y - pad_top

        card_h = self.card.winfo_height()
        btn_abrir = getattr(self, "_btn_abrir", None)
        if btn_abrir and btn_abrir.winfo_exists():
            _, btn_top = self._offset_in_card(btn_abrir)
            limit_bottom = min(card_h - 6, btn_top - 8)
        else:
            limit_bottom = card_h - 8

        available_canv_h = max(row_h + pad_container + pad_top + pad_bot, limit_bottom - menu_top)
        max_menu_h = available_canv_h - pad_top - pad_bot

        total_items_h = len(options) * row_h + pad_container
        MAX_VISIBLE = 4
        max_rows_fit = max(1, (max_menu_h - pad_container) // row_h)
        visible_rows = min(len(options), MAX_VISIBLE, max_rows_fit)

        needs_scroll = len(options) > visible_rows
        menu_h = visible_rows * row_h + pad_container

        canv_w = menu_w + 2 * pad_x
        canv_h = menu_h + pad_top + pad_bot

        shadow_img = _create_dropdown_shadow_image(
            menu_w, menu_h,
            pad_x=pad_x, pad_top=pad_top, pad_bot=pad_bot,
            radius=3, alpha=40,
        )
        setattr(self, f"_{prefix}_shadow_img", shadow_img)

        canv = tk.Canvas(
            self.card,
            width=canv_w,
            height=canv_h,
            bg=_C["white"],
            bd=0,
            highlightthickness=0,
        )
        setattr(self, f"_{prefix}_menu_canvas", canv)
        canv.create_image(0, 0, anchor="nw", image=shadow_img)

        # ── Área interna (com scroll fino quando há mais itens que o espaço) ──
        SCROLLBAR_W = 14 if needs_scroll else 0
        scroll_content_w = menu_w - SCROLLBAR_W
        container_h = max(row_h, menu_h - pad_container)

        container = tk.Frame(canv, bg=_C["white"], bd=0, highlightthickness=0)
        canv.create_window(
            pad_x, pad_top + (pad_container // 2),
            anchor="nw",
            window=container,
            width=menu_w,
            height=container_h,
        )

        if needs_scroll:
            inner_canv = tk.Canvas(
                container,
                bg=_C["white"],
                bd=0,
                highlightthickness=0,
                width=scroll_content_w,
                height=container_h,
                yscrollincrement=23,
            )
            scrollbar = ctk.CTkScrollbar(
                container,
                orientation="vertical",
                command=inner_canv.yview,
                width=8,
                fg_color=_C["white"],
                button_color="#CBD5E1",
                button_hover_color="#94A3B8",
            )
            inner_canv.configure(yscrollcommand=scrollbar.set)
            scrollbar.pack(side="right", fill="y", padx=(2, 4), pady=2)
            inner_canv.pack(side="left", fill="both", expand=True)

            items_frame = tk.Frame(inner_canv, bg=_C["white"], bd=0, highlightthickness=0)
            inner_canv.create_window(0, 0, anchor="nw", window=items_frame, width=scroll_content_w)

            def _update_scrollregion(e=None):
                inner_canv.configure(scrollregion=inner_canv.bbox("all"))
            items_frame.bind("<Configure>", _update_scrollregion)

            def _on_mousewheel(e):
                if not inner_canv.winfo_exists():
                    return
                top_f, bot_f = inner_canv.yview()
                step = -1 * (e.delta // 120) if abs(e.delta) >= 120 else (-1 if e.delta > 0 else 1)
                if step < 0 and top_f <= 0.0:
                    return
                if step > 0 and bot_f >= 1.0:
                    return
                inner_canv.yview_scroll(step, "units")

            for w_bind in (container, inner_canv, items_frame, scrollbar):
                w_bind.bind("<MouseWheel>", _on_mousewheel)
        else:
            items_frame = tk.Frame(container, bg=_C["white"], bd=0, highlightthickness=0)
            items_frame.pack(fill="both", expand=True)

        setattr(self, f"_{prefix}_menu_frame", items_frame)

        canv.place(x=total_x - pad_x, y=menu_top, width=canv_w, height=canv_h)
        # Usa tk.Misc.lift para evitar o bug do Canvas.lift() que chama tag_raise
        tk.Misc.lift(canv)
        # Sinaliza que este clique abriu o dropdown — _on_global_click deve ignorá-lo
        self._dropdown_just_opened = True

        is_pdv = (prefix == "pdv")
        row_padx = (16, 8) if needs_scroll else 16
        for option in options:
            opt_nome = option if isinstance(option, str) else option.get("nome", str(option))
            opt_val = "R$ 0,00" if is_pdv else ""

            row = tk.Frame(items_frame, bg=_C["white"], cursor="hand2")
            row.pack(fill="x", padx=row_padx, pady=4)

            lbl_nome = tk.Label(
                row,
                text=opt_nome,
                font=_get_font(11),
                fg="#262626",
                bg=_C["white"],
                anchor="w",
                cursor="hand2",
            )
            lbl_nome.pack(side="left", fill="x", expand=True, ipady=6)

            if opt_val:
                lbl_val = tk.Label(
                    row,
                    text=opt_val,
                    font=_get_font(11),
                    fg="#262626",
                    bg=_C["white"],
                    anchor="e",
                    cursor="hand2",
                )
                lbl_val.pack(side="right", ipady=6)
            else:
                lbl_val = None

            def _on_enter(e, r=row, ln=lbl_nome, lv=lbl_val):
                r.configure(bg="#F5F7FA")
                ln.configure(bg="#F5F7FA")
                if lv:
                    lv.configure(bg="#F5F7FA")

            def _on_leave(e, r=row, ln=lbl_nome, lv=lbl_val):
                r.configure(bg=_C["white"])
                ln.configure(bg=_C["white"])
                if lv:
                    lv.configure(bg=_C["white"])

            # Propaga scroll do mouse também dos itens para o canvas interno
            if needs_scroll:
                for w_bind in (row, lbl_nome):
                    w_bind.bind("<MouseWheel>", _on_mousewheel)
                if lbl_val:
                    lbl_val.bind("<MouseWheel>", _on_mousewheel)

            for w_elem in ([row, lbl_nome, lbl_val] if lbl_val else [row, lbl_nome]):
                w_elem.bind("<Enter>", _on_enter)
                w_elem.bind("<Leave>", _on_leave)
                w_elem.bind("<Button-1>", lambda e, opt=opt_nome, v=var, p=prefix:
                            self._select_option(p, opt, v))

    def _select_option(self, prefix, option, var):
        """Seleciona uma opção do dropdown."""
        self._close_all_dropdowns()
        var.set(option)

        # Atualiza o label do campo imediatamente
        lbl = getattr(self, f"_{prefix}_value_lbl", None)
        if lbl:
            lbl.configure(text=option, fg=_C["text_dark"])

        # Muda cor da linha para azul da marca ao selecionar
        line = getattr(self, f"_{prefix}_line", None)
        if line:
            line.configure(bg="#1976D2", height=2)

    def _on_var_changed(self, prefix, placeholder):
        """Atualiza aparência do label quando a variável muda."""
        if prefix == "pdv":
            var = self._selected_pdv
        elif prefix == "usuario":
            var = self._selected_usuario
        else:
            return

        lbl = getattr(self, f"_{prefix}_value_lbl", None)
        if lbl:
            val = var.get()
            if val:
                lbl.configure(text=val, fg=_C["text_dark"])
            else:
                lbl.configure(text=placeholder, fg="#94A3B8")



    # ── Senha placeholder ─────────────────────────────────────────────────────

    def _on_senha_focus_in(self, event=None):
        if self._senha_placeholder:
            self._senha_entry.delete(0, "end")
            self._senha_entry.configure(fg=_C["text_dark"], show="*")
            self._senha_placeholder = False
        self._senha_line.configure(bg=_C["brand"], height=2)

    def _on_senha_focus_out(self, event=None):
        if not self._senha_entry.get():
            self._senha_entry.configure(show="", fg=_C["text_hint"])
            self._senha_entry.insert(0, "Senha")
            self._senha_placeholder = True
        self._senha_line.configure(bg=_C["divider"], height=1)

    # ── Ações ─────────────────────────────────────────────────────────────────

    def _on_reload(self):
        """Recarrega as listas de PDV e Usuário."""
        self._pdv_options = self._load_pdv_options()
        self._usuario_options = self._load_usuario_options()
        self._selected_pdv.set("")
        self._selected_usuario.set("")
        # Reseta labels
        for prefix, placeholder in [("pdv", "Selecione o PDV"), ("usuario", "Usuário")]:
            lbl = getattr(self, f"_{prefix}_value_lbl", None)
            if lbl:
                lbl.configure(text=placeholder, fg=_C["text_hint"])
            line = getattr(self, f"_{prefix}_line", None)
            if line:
                line.configure(bg=_C["divider"], height=1)

    def _on_abrir_caixa(self):
        """Valida campos e abre o caixa, navegando para Home."""
        pdv = self._selected_pdv.get().strip()
        usuario = self._selected_usuario.get().strip()
        senha = "" if self._senha_placeholder else self._senha_entry.get().strip()

        # Validação mínima: PDV e Usuário obrigatórios
        if not pdv:
            self._selected_pdv.set("")
            pdv_line = getattr(self, "_pdv_line", None)
            if pdv_line:
                pdv_line.configure(bg="#F44336", height=2)
            return
        if not usuario:
            usuario_line = getattr(self, "_usuario_line", None)
            if usuario_line:
                usuario_line.configure(bg="#F44336", height=2)
            return

        # Salva dados da abertura
        self._save_abertura(pdv, usuario, senha)

        # Atualiza vendedor ativo no app e na tela inicial
        if self._app and usuario:
            try:
                self._app.active_vendedor = {"nome": usuario}
                from data.vendedores_db import set_active_vendedor
                set_active_vendedor({"nome": usuario})
                home_page = self._app._pages.get("home")
                if home_page and hasattr(home_page, "set_vendedor"):
                    home_page.set_vendedor(usuario)
            except Exception:
                pass

        # Navega para Home (o navigate restaura automaticamente a barra lateral)
        self._nav("home")

    def _save_abertura(self, pdv: str, usuario: str, senha: str):
        """Persiste dados da abertura em data/abertura_caixa.json."""
        try:
            base = getattr(self._app, "base_dir", None) or os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))
            )
            data_dir = os.path.join(base, "data")
            os.makedirs(data_dir, exist_ok=True)
            path = os.path.join(data_dir, "abertura_caixa.json")
            now = datetime.datetime.now()
            payload = {
                "data": now.strftime("%d/%m/%Y"),
                "hora": now.strftime("%H:%M:%S"),
                "caixa": pdv,
                "usuario": usuario,
                "status": "aberto",
            }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
