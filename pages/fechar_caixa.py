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
from components.page_header import HEADER_STYLE, get_header_font, StandardBackButton
from pages.area_admin import _make_box_img, _hex_to_rgba
from pages.cadastro_produtos import _LayeredPopupShadow, _clip_popup_rounded, _set_win32_owner


# ─────────────────────────────────────────────────────────────────────────────
# Paleta de Cores & Fontes
# ─────────────────────────────────────────────────────────────────────────────

ICONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons")

_C = {
    "page_bg":       "#F6F4ED",
    "card_bg":       "#FAF8F4",
    "card_focus_bg": "#FFFFFF",
    "card_border":   "#DDD8CE",
    "card_focus_bd": "#0B1B33",
    "bar_bg":        HEADER_STYLE["bg"],
    "bar_border":    HEADER_STYLE["divider"],
    "primary_navy":  "#0B1B33",         # Cor oficial da marca (Azul Marinho Pães Carioca)
    "navy_hover":    "#162B4E",
    "primary_blue":  "#1976D2",
    "blue_hover":    "#1565C0",
    "text_dark":     "#0F172A",
    "text_gray":     "#64748B",
    "text_light":    "#94A3B8",
    "line_inactive": "#E2DDD3",
    "line_active":   "#0B1B33",
    "divider":       "#E2DDD3",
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
    """Campo de entrada financeira em card creme arredondado com destaque de foco."""

    CARD_H = 74

    def __init__(self, parent, label_text: str, on_change=None):
        self.label_text = label_text
        self.on_change = on_change
        self._raw_cents = 0
        self._focused = False
        self._img_cache: dict[tuple[int, bool], ImageTk.PhotoImage] = {}

        self.container = tk.Canvas(
            parent, height=self.CARD_H, bg=_C["page_bg"], bd=0, highlightthickness=0, cursor="xterm",
        )

        self.inner = tk.Frame(self.container, bg=_C["card_bg"], bd=0)
        self.inner.place(x=16, y=10, relwidth=1.0, width=-32, relheight=1.0, height=-20)

        self.lbl_title = tk.Label(
            self.inner,
            text=label_text,
            font=_get_font(9.2, "normal"),
            fg=_C["text_gray"],
            bg=_C["card_bg"],
            anchor="w",
            bd=0,
        )
        self.lbl_title.pack(side="top", fill="x", pady=(0, 3))

        self.var_value = tk.StringVar(value="R$ 0,00")
        self.entry = tk.Entry(
            self.inner,
            textvariable=self.var_value,
            font=_get_font(13.5, "bold"),
            fg=_C["text_dark"],
            bg=_C["card_bg"],
            bd=0,
            highlightthickness=0,
            relief="flat",
            insertbackground=_C["primary_navy"],
        )
        self.entry.pack(side="top", fill="x")

        self.container.bind("<Configure>", lambda _e: self._redraw_card())
        self.entry.bind("<Key>", self._on_key)
        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)
        for w in (self.container, self.inner, self.lbl_title):
            w.bind("<Button-1>", lambda _e: self.entry.focus_set())

    def _redraw_card(self):
        cw = int(self.container.winfo_width() or 0)
        ch = int(self.container.winfo_height() or self.CARD_H)
        if cw < 40 or ch < 24:
            return
        key = (cw, self._focused)
        im = self._img_cache.get(key)
        if im is None:
            if len(self._img_cache) > 12:
                self._img_cache.clear()
            fill_c = _C["card_focus_bg"] if self._focused else _C["card_bg"]
            bd_c = _C["card_focus_bd"] if self._focused else _C["card_border"]
            bd_w = 1.4 if self._focused else 1.0
            im = _make_box_img(
                cw, ch, 12,
                _hex_to_rgba(fill_c),
                _hex_to_rgba(bd_c),
                bd_w,
                master=self.container,
            )
            self._img_cache[key] = im
        self.container._bg_ref = im
        self.container.delete("bg")
        self.container.create_image(0, 0, image=im, anchor="nw", tags=("bg",))
        self.container.tag_lower("bg")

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

    def _apply_surface_bg(self, bg_hex: str, title_fg: str):
        self.inner.configure(bg=bg_hex)
        self.lbl_title.configure(bg=bg_hex, fg=title_fg)
        self.entry.configure(bg=bg_hex)

    def _on_focus_in(self, event=None):
        self._focused = True
        self._apply_surface_bg(_C["card_focus_bg"], _C["primary_navy"])
        self._redraw_card()

    def _on_focus_out(self, event=None):
        self._focused = False
        self._apply_surface_bg(_C["card_bg"], _C["text_gray"])
        self._redraw_card()

    def get_valor(self) -> float:
        return self._raw_cents / 100.0

    def set_valor(self, val: float):
        self._raw_cents = int(round(val * 100))
        self._update_display()


# ─────────────────────────────────────────────────────────────────────────────
# Página Principal de Fechamento de Caixa
# ─────────────────────────────────────────────────────────────────────────────

def _make_question_circle_icon(size=(36, 36), bg_hex="#FAF8F4"):
    """Ícone circular verde suave com ponto de interrogação para confirmação."""
    sc = 4
    W, H = size[0] * sc, size[1] * sc
    im = Image.new("RGBA", (W, H), _hex_to_rgba(bg_hex))
    d = ImageDraw.Draw(im)
    pad = int(1.5 * sc)
    d.ellipse(
        [pad, pad, W - 1 - pad, H - 1 - pad],
        fill=(230, 239, 232, 255),
        outline=(169, 197, 176, 255),
        width=max(4, int(1.35 * sc)),
    )
    cx = W * 0.50
    lw = max(5, int(2.0 * sc))
    ink = (27, 67, 50, 255)
    r_arc = W * 0.14
    d.arc(
        [cx - r_arc, H * 0.24, cx + r_arc, H * 0.24 + 2 * r_arc],
        start=195, end=30, fill=ink, width=lw,
    )
    d.line([(cx + r_arc * 0.85, H * 0.24 + r_arc * 1.45), (cx, H * 0.57)], fill=ink, width=lw, joint="curve")
    d.line([(cx, H * 0.57), (cx, H * 0.62)], fill=ink, width=lw)
    r_dot = max(3, int(1.45 * sc))
    dy = H * 0.72
    d.ellipse([cx - r_dot, dy - r_dot, cx + r_dot, dy + r_dot], fill=ink)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS))


def show_rounded_confirm_modal(root_win, msg_text: str, on_confirm, on_close=None):
    """Abre modal centralizado de confirmação em card creme arredondado. Retorna (popup, close_fn)."""
    root_win.update_idletasks()
    POP_W, POP_H, RADIUS = 480, 158, 14
    BG_CARD = "#FAF8F4"
    DIVIDER = "#E2DDD3"
    GREEN_BG = "#1B4332"
    GREEN_HOV = "#143527"
    CANCEL_HOV = "#EFECE3"
    TEXT_DARK = "#0F172A"

    scrim = tk.Toplevel(root_win)
    scrim.withdraw()
    scrim.overrideredirect(True)
    scrim.configure(bg="#000000")
    scrim.attributes("-alpha", 0.42)
    _set_win32_owner(scrim, root_win)

    popup = tk.Toplevel(root_win)
    popup.withdraw()
    popup.overrideredirect(True)
    popup.configure(bg="#DDD8CE")
    _set_win32_owner(popup, root_win)
    sh_mgr = _LayeredPopupShadow(popup, root_win)

    closed = {"v": False}
    resize_bind = {"id": None}

    def _sync_geom(_e=None):
        if closed["v"] or not popup.winfo_exists():
            return
        try:
            root_win.update_idletasks()
            rx, ry = root_win.winfo_rootx(), root_win.winfo_rooty()
            rw, rh = root_win.winfo_width(), root_win.winfo_height()
            px = rx + (rw - POP_W) // 2
            py = ry + (rh - POP_H) // 2
            scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
            popup.geometry(f"{POP_W}x{POP_H}+{px}+{py}")
            sh_mgr.update(px, py, POP_W, POP_H, radius=RADIUS)
            scrim.lift(root_win)
            if sh_mgr._sh_win is not None and sh_mgr._sh_win.winfo_exists():
                sh_mgr._sh_win.lift(scrim)
                popup.lift(sh_mgr._sh_win)
            else:
                popup.lift(scrim)
        except Exception:
            pass

    def _fechar_dialog(notify_close: bool = True):
        if closed["v"]:
            return
        closed["v"] = True
        try:
            if resize_bind["id"]:
                root_win.unbind("<Configure>", resize_bind["id"])
        except Exception:
            pass
        for fn in (sh_mgr.destroy, popup.destroy, scrim.destroy):
            try:
                fn()
            except Exception:
                pass
        if notify_close and callable(on_close):
            on_close()

    def _efetivar():
        _fechar_dialog(notify_close=False)
        if callable(on_confirm):
            on_confirm()

    inner = tk.Frame(popup, bg=BG_CARD)
    inner.pack(fill="both", expand=True, padx=1, pady=1)

    btn_bar = tk.Frame(inner, bg=BG_CARD, height=52)
    btn_bar.pack(side="bottom", fill="x")
    btn_bar.pack_propagate(False)
    tk.Frame(inner, bg=DIVIDER, height=1).pack(side="bottom", fill="x")

    btn_cancel = tk.Frame(btn_bar, bg=BG_CARD, cursor="hand2")
    btn_cancel.place(relx=0.0, rely=0.0, relwidth=0.5, relheight=1.0)
    box_cancel = tk.Frame(btn_cancel, bg=BG_CARD)
    box_cancel.place(relx=0.5, rely=0.5, anchor="center")
    lbl_c_main = tk.Label(box_cancel, text="CANCELAR", font=_get_font(10.0, "bold"), fg=TEXT_DARK, bg=BG_CARD, bd=0)
    lbl_c_main.pack(side="left", padx=(0, 5))
    lbl_c_esc = tk.Label(box_cancel, text="(ESC)", font=_get_font(9.2), fg="#475569", bg=BG_CARD, bd=0)
    lbl_c_esc.pack(side="left")

    for w in (btn_cancel, box_cancel, lbl_c_main, lbl_c_esc):
        w.bind("<Button-1>", lambda _e: _fechar_dialog())
        w.bind("<Enter>", lambda _e: [x.configure(bg=CANCEL_HOV) for x in (btn_cancel, box_cancel, lbl_c_main, lbl_c_esc)])
        w.bind("<Leave>", lambda _e: [x.configure(bg=BG_CARD) for x in (btn_cancel, box_cancel, lbl_c_main, lbl_c_esc)])

    tk.Frame(btn_bar, bg=DIVIDER, width=1).place(relx=0.5, rely=0.0, relheight=1.0)

    btn_conf = tk.Frame(btn_bar, bg=GREEN_BG, cursor="hand2")
    btn_conf.place(relx=0.5, rely=0.0, relwidth=0.5, relheight=1.0)
    box_conf = tk.Frame(btn_conf, bg=GREEN_BG)
    box_conf.place(relx=0.5, rely=0.5, anchor="center")
    lbl_k_main = tk.Label(box_conf, text="CONFIRMAR", font=_get_font(10.0, "bold"), fg="#FFFFFF", bg=GREEN_BG, bd=0)
    lbl_k_main.pack(side="left", padx=(0, 5))
    lbl_k_ent = tk.Label(box_conf, text="(ENTER)", font=_get_font(9.2), fg="#CBD5E1", bg=GREEN_BG, bd=0)
    lbl_k_ent.pack(side="left")

    for w in (btn_conf, box_conf, lbl_k_main, lbl_k_ent):
        w.bind("<Button-1>", lambda _e: _efetivar())
        w.bind("<Enter>", lambda _e: [x.configure(bg=GREEN_HOV) for x in (btn_conf, box_conf, lbl_k_main, lbl_k_ent)])
        w.bind("<Leave>", lambda _e: [x.configure(bg=GREEN_BG) for x in (btn_conf, box_conf, lbl_k_main, lbl_k_ent)])

    msg_box = tk.Frame(inner, bg=BG_CARD)
    msg_box.pack(side="top", fill="both", expand=True, padx=24, pady=18)

    ico_q = _make_question_circle_icon((36, 36), bg_hex=BG_CARD)
    lbl_q = tk.Label(msg_box, image=ico_q, bg=BG_CARD, bd=0)
    lbl_q.image = ico_q
    lbl_q.pack(side="left", padx=(0, 16))

    lbl_msg = tk.Label(
        msg_box, text=msg_text, font=_get_font(11.5), fg=TEXT_DARK, bg=BG_CARD,
        bd=0, justify="left", anchor="w", wraplength=POP_W - 110,
    )
    lbl_msg.pack(side="left", fill="both", expand=True)

    scrim.bind("<Button-1>", lambda _e: _fechar_dialog())
    popup.bind("<Escape>", lambda _e: (_fechar_dialog(), "break")[1])
    popup.bind("<Return>", lambda _e: (_efetivar(), "break")[1])
    popup.bind("<KP_Enter>", lambda _e: (_efetivar(), "break")[1])
    resize_bind["id"] = root_win.bind("<Configure>", _sync_geom, add="+")

    popup.update_idletasks()
    _clip_popup_rounded(popup, POP_W, POP_H, radius=RADIUS)
    _sync_geom()
    scrim.deiconify()
    popup.deiconify()
    _sync_geom()
    popup.focus_force()
    return popup, (lambda: _fechar_dialog(notify_close=False))


class FecharCaixaPage(tk.Frame):
    """Página de Fechamento de Caixa estilo ConnectPlug."""

    def __init__(self, parent, navigate_callback=None, app=None, **kwargs):
        super().__init__(parent, bg=_C["page_bg"], **kwargs)
        self._nav = navigate_callback
        self._app = app
        self._return_to = "home"
        from data.pdvs_db import get_current_session_pdv_name
        self.caixa_nome = get_current_session_pdv_name()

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

    def refresh_caixa_nome(self):
        from data.pdvs_db import get_current_session_pdv_name
        self.set_caixa_nome(get_current_session_pdv_name())

    def set_caixa_nome(self, nome: str):
        self.caixa_nome = nome or "PDV - Teste 1"
        if hasattr(self, "lbl_caixa_nome"):
            self.lbl_caixa_nome.configure(text=self.caixa_nome)

    # ── 1. Barra Superior ────────────────────────────────────────────────────

    def _build_top_bar(self):
        bar = tk.Frame(self, bg=HEADER_STYLE["bg"], height=HEADER_STYLE["height"])
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)

        # Botão < VOLTAR (SHIFT + ESC) padrão
        self.btn_voltar = StandardBackButton(bar, command=self._on_voltar)
        self.btn_voltar.pack(side="left", fill="y")

        # Nome da sessão/caixa (ex: "PDV - Teste 1")
        self.lbl_caixa_nome = tk.Label(
            bar,
            text=self.caixa_nome,
            font=get_header_font(13, "semibold"),
            fg=HEADER_STYLE["title_fg"],
            bg=HEADER_STYLE["bg"],
            bd=0,
        )
        self.lbl_caixa_nome.pack(side="left", padx=(20, 0))

        # Borda inferior padrão da barra superior
        tk.Frame(self, bg=HEADER_STYLE["divider"], height=1).pack(side="top", fill="x")

    # ── 2. Conteúdo Principal ────────────────────────────────────────────────

    def _update_total_apurado(self):
        total = sum(
            f.get_valor()
            for f in (
                self.field_dinheiro,
                self.field_credito,
                self.field_debito,
                self.field_voucher,
                self.field_outros,
            )
        )
        val_str = f"R$ {total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        if hasattr(self, "_lbl_total_apurado") and self._lbl_total_apurado.winfo_exists():
            self._lbl_total_apurado.configure(text=val_str)

    def _build_content(self):
        body_area = tk.Frame(self, bg=_C["page_bg"])
        body_area.pack(side="top", fill="both", expand=True)

        container = tk.Frame(body_area, bg=_C["page_bg"])
        container.place(relx=0.5, y=28, anchor="n", width=980)
        self._content_container = container

        def _sync_width(e=None):
            w = int(body_area.winfo_width() or 0)
            if w < 120:
                return
            cw = max(560, min(980, w - 72))
            container.place_configure(width=cw)

        body_area.bind("<Configure>", _sync_width)

        # Cabeçalho da página: Esquerda (Ícone + Título + Subtítulo) | Direita (TOTAL APURADO)
        header_row = tk.Frame(container, bg=_C["page_bg"])
        header_row.pack(side="top", fill="x", pady=(0, 14))

        hdr_left = tk.Frame(header_row, bg=_C["page_bg"])
        hdr_left.pack(side="left", fill="y")

        title_line = tk.Frame(hdr_left, bg=_C["page_bg"])
        title_line.pack(side="top", anchor="w")

        lbl_ico = tk.Label(
            title_line,
            image=self._ico_fechar,
            bg=_C["page_bg"],
            bd=0,
        )
        lbl_ico.pack(side="left", padx=(0, 10))

        lbl_title = tk.Label(
            title_line,
            text="Fechamento de caixa",
            font=_get_font(15.5, "bold"),
            fg=_C["primary_navy"],
            bg=_C["page_bg"],
            bd=0,
            anchor="w",
        )
        lbl_title.pack(side="left")

        tk.Label(
            hdr_left,
            text="Informe os valores",
            font=_get_font(9.5),
            fg=_C["text_gray"],
            bg=_C["page_bg"],
            bd=0,
            anchor="w",
        ).pack(side="top", anchor="w", pady=(3, 0))

        hdr_right = tk.Frame(header_row, bg=_C["page_bg"])
        hdr_right.pack(side="right", fill="y")

        tk.Label(
            hdr_right,
            text="TOTAL APURADO",
            font=_get_font(8.8, "bold"),
            fg="#475569",
            bg=_C["page_bg"],
            bd=0,
            anchor="e",
        ).pack(side="top", anchor="e")

        self._lbl_total_apurado = tk.Label(
            hdr_right,
            text="R$ 0,00",
            font=_get_font(14.5, "bold"),
            fg=_C["primary_navy"],
            bg=_C["page_bg"],
            bd=0,
            anchor="e",
        )
        self._lbl_total_apurado.pack(side="top", anchor="e", pady=(2, 0))

        # Divisor sutil abaixo do cabeçalho
        tk.Frame(container, bg=_C["divider"], height=1).pack(side="top", fill="x", pady=(0, 20))

        # ── Formulário Financeiro em Cards Arredondados ─────────────────────
        self.field_dinheiro = _CurrencyField(container, "Dinheiro", on_change=self._update_total_apurado)
        self.field_dinheiro.container.pack(side="top", fill="x", pady=(0, 14))

        grid_frame = tk.Frame(container, bg=_C["page_bg"])
        grid_frame.pack(side="top", fill="x")
        grid_frame.columnconfigure(0, weight=1, uniform="fc_col")
        grid_frame.columnconfigure(1, weight=1, uniform="fc_col")

        self.field_credito = _CurrencyField(grid_frame, "Cartão de Crédito", on_change=self._update_total_apurado)
        self.field_credito.container.grid(row=0, column=0, sticky="ew", padx=(0, 10), pady=(0, 14))

        self.field_debito = _CurrencyField(grid_frame, "Cartão de Débito", on_change=self._update_total_apurado)
        self.field_debito.container.grid(row=0, column=1, sticky="ew", padx=(10, 0), pady=(0, 14))

        self.field_voucher = _CurrencyField(grid_frame, "Voucher", on_change=self._update_total_apurado)
        self.field_voucher.container.grid(row=1, column=0, sticky="ew", padx=(0, 10), pady=(0, 22))

        self.field_outros = _CurrencyField(grid_frame, "Outros", on_change=self._update_total_apurado)
        self.field_outros.container.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(0, 22))

        # ── Botão de Ação Arredondado: FECHAR CAIXA ────────────────────────
        BTN_H = 50
        self.btn_fechar = tk.Canvas(
            container, height=BTN_H, bg=_C["page_bg"], bd=0, highlightthickness=0, cursor="hand2",
        )
        self.btn_fechar.pack(side="top", fill="x")
        self._btn_fechar_cache: dict[tuple[int, bool], ImageTk.PhotoImage] = {}
        self._btn_fechar_hov = False

        def _render_fechar_btn(_e=None):
            bw = int(self.btn_fechar.winfo_width() or 0)
            if bw < 60:
                return
            key = (bw, self._btn_fechar_hov)
            im = self._btn_fechar_cache.get(key)
            if im is None:
                if len(self._btn_fechar_cache) > 8:
                    self._btn_fechar_cache.clear()
                fill_hex = _C["navy_hover"] if self._btn_fechar_hov else _C["primary_navy"]
                im = _make_box_img(
                    bw, BTN_H, 12,
                    _hex_to_rgba(fill_hex), _hex_to_rgba(fill_hex), 0.0,
                    master=self.btn_fechar,
                )
                self._btn_fechar_cache[key] = im
            self.btn_fechar._bg_ref = im
            self.btn_fechar.delete("all")
            self.btn_fechar.create_image(0, 0, image=im, anchor="nw")
            self.btn_fechar.create_text(
                bw / 2.0, BTN_H / 2.0, text="FECHAR CAIXA",
                font=_get_font(10.5, "bold"), fill=_C["btn_text"], anchor="center",
            )

        self.btn_fechar.bind("<Configure>", _render_fechar_btn)
        self.btn_fechar.bind("<Enter>", lambda _e: (setattr(self, "_btn_fechar_hov", True), _render_fechar_btn()))
        self.btn_fechar.bind("<Leave>", lambda _e: (setattr(self, "_btn_fechar_hov", False), _render_fechar_btn()))
        self.btn_fechar.bind("<Button-1>", lambda _e: self._on_confirmar_fechamento())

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
        """Abre modal centralizado de confirmação em card creme arredondado."""
        root_win = self._app or self.winfo_toplevel()
        if hasattr(self, "_fechar_confirm_close") and callable(self._fechar_confirm_close):
            try:
                self._fechar_confirm_close()
            except Exception:
                pass

        if total <= 0:
            msg_text = "Deseja confirmar o fechamento de caixa com\nvalores zerados?"
        else:
            val_fmt = f"{total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            msg_text = f"Deseja confirmar o fechamento de caixa no valor\ntotal de R$ {val_fmt}?"

        def _on_close():
            self._confirm_overlay = None

        def _on_confirm():
            self._confirm_overlay = None
            self._efetivar_fechamento(valores)

        popup, close_fn = show_rounded_confirm_modal(root_win, msg_text, _on_confirm, on_close=_on_close)
        self._confirm_overlay = popup
        self._fechar_confirm_close = lambda: (close_fn(), setattr(self, "_confirm_overlay", None))

    def _efetivar_fechamento(self, valores: dict):
        """Salva o fechamento de caixa e exibe a página de resumo."""
        # Garante remoção de modal de confirmação se ainda estiver visível
        if hasattr(self, "_fechar_confirm_close") and callable(self._fechar_confirm_close):
            try:
                self._fechar_confirm_close()
            except Exception:
                pass
        if hasattr(self, "_confirm_overlay") and self._confirm_overlay:
            try:
                self._confirm_overlay.destroy()
            except Exception:
                pass
            self._confirm_overlay = None

        now = datetime.datetime.now()
        aberto_em = "—"
        usuario_ab = ""
        ab_dict = {}
        try:
            from config import get_data_dir
            abertura_file = os.path.join(get_data_dir(), "abertura_caixa.json")
            if os.path.exists(abertura_file):
                with open(abertura_file, "r", encoding="utf-8") as f:
                    ab = json.load(f)
                    if isinstance(ab, list) and ab:
                        last = ab[-1]
                        ab_dict = dict(last)
                        aberto_em = f"{last.get('data', '')} {last.get('hora', '')}".strip()
                        usuario_ab = str(last.get("usuario") or "").strip()
                    elif isinstance(ab, dict):
                        ab_dict = dict(ab)
                        aberto_em = f"{ab.get('data', '')} {ab.get('hora', '')}".strip()
                        usuario_ab = str(ab.get("usuario") or "").strip()
        except Exception:
            pass

        if not usuario_ab and self._app and getattr(self._app, "active_vendedor", None):
            usuario_ab = str(self._app.active_vendedor.get("nome") or "").strip()

        total = round(
            sum(
                float(valores.get(k) or 0.0)
                for k in ("dinheiro", "cartao_credito", "cartao_debito", "voucher", "outros")
            ),
            2,
        )

        if aberto_em == "—":
            aberto_em = now.strftime("%d/%m %H:%M")

        try:
            from components.notas_cupom import compute_fechamento_nota_metrics
            m_shift = compute_fechamento_nota_metrics(ab_dict, valores, now)
        except Exception:
            m_shift = {}

        dados_resumo = {
            "info_gerais": {
                "pdv":                  getattr(self, "caixa_nome", "PDV - Teste 1"),
                "caixa":                usuario_ab or "Conta Teste",
                "aberto_em":            aberto_em,
                "valor_abertura":       float(m_shift.get("fundo_inicial") or 0.0),
                "fechado_em":           now.strftime("%d/%m %H:%M"),
                "valor_fechamento":     total,
                "total_vendas":         int(m_shift.get("total_vendas") or 0),
                "total_cancelamentos":  int(m_shift.get("total_cancelamentos") or 0),
            },
            "valores_informados": {
                "dinheiro":          {"informado": float(valores.get("dinheiro", 0.0) or 0.0),       "registrado": float(m_shift.get("reg_dinheiro") or 0.0)},
                "cartao_de_credito": {"informado": float(valores.get("cartao_credito", 0.0) or 0.0), "registrado": float(m_shift.get("reg_credito") or 0.0)},
                "cartao_de_debito":  {"informado": float(valores.get("cartao_debito", 0.0) or 0.0),  "registrado": float(m_shift.get("reg_debito") or 0.0)},
                "voucher":           {"informado": float(valores.get("voucher", 0.0) or 0.0),        "registrado": float(m_shift.get("reg_voucher") or 0.0)},
                "outros":            {"informado": float(valores.get("outros", 0.0) or 0.0),         "registrado": float(m_shift.get("reg_outros") or 0.0)},
            },
            "sangria_reforco":  {"total": float(m_shift.get("sangria_net") or 0.0), "operacoes": list(m_shift.get("sangria_ops") or [])},
            "credito_clientes": {"total": float(m_shift.get("receb_devedores") or 0.0), "operacoes": list(m_shift.get("credito_ops") or [])},
            "nota_fechamento_ext": {
                **m_shift,
                "turno": str(ab_dict.get("caixa") or getattr(self, "caixa_nome", "PDV")),
            },
        }

        # Grava registro em arquivo local
        try:
            from config import get_data_dir
            data_dir = get_data_dir()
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
            from data.caixa_sessoes_db import close_caixa_session
            from data.cloud_sync import mark_collection_dirty
            close_caixa_session(
                pdv=getattr(self, "caixa_nome", ""),
                usuario=usuario_ab,
                valores=valores,
                dt=now,
            )
            mark_collection_dirty("fechamento_caixa")
        except Exception:
            pass

        # Navega para a página de resumo
        if self._app and hasattr(self._app, "show_fechamento_resumo"):
            self._app.show_fechamento_resumo(dados_resumo)
        elif self._app and hasattr(self._app, "_show_login"):
            self._app._show_login()
        elif self._nav:
            self._nav("home")

    def handle_key(self, combo: str, keysym: str, event=None) -> str:
        from data.atalhos_db import get_shortcut_keys, normalize_key_combo
        if combo == "F2" or combo == normalize_key_combo(get_shortcut_keys("fechar_confirmar")):
            self._on_confirmar_fechamento()
            return "break"
        return ""
