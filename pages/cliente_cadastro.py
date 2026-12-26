"""
PDV - Ponto de Venda
Página: Cadastro e Edição de Cliente
Layout 100% fiel à referência ConnectPlug:
- Barra superior com:
  * `< VOLTAR (SHIFT + ESC)`
  * Título da página: `Cadastrar cliente` ou `Editar cliente`
  * Botão `SALVAR (F2)` em texto neutro
  * Botão `SALVAR E SELECIONAR (F3)` em destaque verde
- Layout de 2 colunas com cards brancos de borda sutil:
  * Coluna 1:
    - Card 'Dados pessoais' (Nome, Tipo de cliente, CPF/CNPJ, Data de nascimento com ícone 📅,
      Identificador, E-mail, Identificador estrangeiro, Gênero)
    - Card 'Telefones' (Telefone comercial, Telefone celular)
  * Coluna 2:
    - Card 'Endereço' (CEP, Logradouro, Número, Complemento, Bairro, Estado, Cidade)
    - Card 'Categoria' (Dropdown de categorias)
    - Card 'Observações (opcional)' (Área de texto com indicador sutil)
- Campos com linhas inferiores estilo Material Design (azul #1E88E5 ao focar)
"""

import os
import sys
import calendar
from datetime import date, datetime, timedelta
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, messagebox
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk, ImageFilter

from data.clientes_db import (
    save_cliente,
    delete_cliente,
    get_all_clientes,
    get_cliente_categorias,
    add_cliente_categoria,
    delete_cliente_categoria,
)
from components.page_header import HEADER_STYLE, get_header_font, StandardBackButton
from pages.cadastro_produtos import _LayeredPopupShadow, _clip_popup_rounded, _set_win32_owner


ESTADOS_BR = [
    "Acre", "Alagoas", "Amapá", "Amazonas", "Bahia", "Ceará",
    "Distrito Federal", "Espírito Santo", "Goiás", "Maranhão",
    "Mato Grosso", "Mato Grosso do Sul", "Minas Gerais", "Pará",
    "Paraíba", "Paraná", "Pernambuco", "Piauí", "Rio de Janeiro",
    "Rio Grande do Norte", "Rio Grande do Sul", "Rondônia", "Roraima",
    "Santa Catarina", "São Paulo", "Sergipe", "Tocantins"
]

UF_TO_ESTADO = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas",
    "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo",
    "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul",
    "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná",
    "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina",
    "SP": "São Paulo", "SE": "Sergipe", "TO": "Tocantins"
}



ICONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons")

_COLORS = {
    "page_bg":      "#F6F4ED",
    "card_bg":      "#FFFFFF",
    "card_hdr_bg":  "#F8FAFC",
    "card_border":  "#CBD5E1",
    "card_divider": "#E2E8F0",
    "title_fg":     "#0B1B33",
    "label_fg":     "#475569",
    "label_focus":  "#1976D2",
    "input_fg":     "#0F172A",
    "line_idle":    "#CBD5E1",
    "line_focus":   "#1976D2",
    "arrow_fg":     "#64748B",
    "hover_row":    "#EFF6FF",
}


def _parse_brl_limit(raw: str) -> float | None:
    """Converte texto de moeda (ex: '1.250,50', '500.50', 'R$ 300') para float >= 0."""
    txt = str(raw or "").strip().replace("R$", "").replace("r$", "").strip()
    if not txt:
        return 0.0
    txt = txt.replace(" ", "")
    if "," in txt and "." in txt:
        if txt.rfind(",") > txt.rfind("."):
            txt = txt.replace(".", "").replace(",", ".")
        else:
            txt = txt.replace(",", "")
    elif "," in txt:
        txt = txt.replace(",", ".")
    try:
        val = float(txt)
    except ValueError:
        return None
    if val < 0:
        return None
    return round(val, 2)


def _format_brl_limit(val) -> str:
    """Formata valor numérico para exibição editável em padrão brasileiro (ex: '1.250,00')."""
    try:
        num = max(0.0, float(val or 0.0))
    except Exception:
        num = 0.0
    return f"{num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _apply_underline_state(lbl, line, active: bool):
    """Atualiza cor do rótulo e linha inferior Material sem alterar a altura do layout."""
    lbl.configure(fg=_COLORS["label_focus"] if active else _COLORS["label_fg"])
    line.configure(bg=_COLORS["line_focus"] if active else _COLORS["line_idle"], height=2 if active else 1)


_RESOLVED_FONT_FAMILY = None


def _get_font(size, weight="normal"):
    """Retorna a fonte Roboto oficial do ConnectPlug / Material com fallbacks (com cache)."""
    global _RESOLVED_FONT_FAMILY
    if isinstance(size, float):
        size = -int(round(size * 96 / 72))
    if _RESOLVED_FONT_FAMILY is None:
        _RESOLVED_FONT_FAMILY = "Roboto"
        try:
            families = set(tkfont.families())
            for f in ("Roboto", "Segoe UI", "Inter"):
                if f in families:
                    _RESOLVED_FONT_FAMILY = f
                    break
        except Exception:
            pass
    return (_RESOLVED_FONT_FAMILY, size, weight) if weight != "normal" else (_RESOLVED_FONT_FAMILY, size)


_SHADOW_9SLICE_CACHE = {}
_CARET_ICON_CACHE = {}


def _get_shadow_9slice_master(pad_x: int, pad_top: int, pad_bot: int, radius: int, alpha: int, bg_rgb):
    """Gera e armazena em cache a imagem-mestre 9-slice de sombra 360° (2x supersampled)."""
    key = (pad_x, pad_top, pad_bot, radius, alpha, bg_rgb)
    cached = _SHADOW_9SLICE_CACHE.get(key)
    if cached is not None:
        return cached

    mw, mh = 64, 64
    cw = mw + 2 * pad_x
    ch = mh + pad_top + pad_bot
    scale = 2
    scw, sch = cw * scale, ch * scale
    spad_x, spad_top = pad_x * scale, pad_top * scale
    scard_w, scard_h = mw * scale, mh * scale
    sradius = radius * scale

    im = Image.new("RGBA", (scw, sch), bg_rgb)
    sh = Image.new("RGBA", (scw, sch), (0, 0, 0, 0))
    d_sh = ImageDraw.Draw(sh)
    d_sh.rounded_rectangle(
        [spad_x, spad_top + 2 * scale, spad_x + scard_w, spad_top + 2 * scale + scard_h],
        radius=sradius,
        fill=(0, 0, 0, alpha),
    )
    sh_blurred = sh.filter(ImageFilter.GaussianBlur(radius=4 * scale))
    im.alpha_composite(sh_blurred)

    d_card = ImageDraw.Draw(im)
    d_card.rounded_rectangle(
        [spad_x, spad_top, spad_x + scard_w, spad_top + scard_h],
        radius=sradius,
        fill=(255, 255, 255, 255),
    )
    master_im = im.resize((cw, ch), Image.Resampling.LANCZOS)

    sl = pad_x + radius + 6
    sr = pad_x + radius + 6
    st = pad_top + radius + 6
    sb = pad_bot + radius + 6
    mx = sl + 8
    my = st + 8
    parts = {
        "sl": sl, "sr": sr, "st": st, "sb": sb,
        "tl": master_im.crop((0, 0, sl, st)),
        "tr": master_im.crop((cw - sr, 0, cw, st)),
        "bl": master_im.crop((0, ch - sb, sl, ch)),
        "br": master_im.crop((cw - sr, ch - sb, cw, ch)),
        "top": master_im.crop((sl, 0, cw - sr, st)),
        "bot": master_im.crop((sl, ch - sb, cw - sr, ch)),
        "left": master_im.crop((0, st, sl, ch - sb)),
        "right": master_im.crop((cw - sr, st, cw, ch - sb)),
        "top_strip": master_im.crop((mx, 0, mx + 1, st)).resize((2000, st), Image.Resampling.NEAREST),
        "bot_strip": master_im.crop((mx, ch - sb, mx + 1, ch)).resize((2000, sb), Image.Resampling.NEAREST),
        "left_strip": master_im.crop((0, my, sl, my + 1)).resize((sl, 900), Image.Resampling.NEAREST),
        "right_strip": master_im.crop((cw - sr, my, cw, my + 1)).resize((sr, 900), Image.Resampling.NEAREST),
    }
    _SHADOW_9SLICE_CACHE[key] = parts
    return parts


def _make_rounded_rect_photo(w: int, h: int, radius: int, color_hex: str, master=None):
    """Cria imagem RGBA supersampled 4x de um retângulo com cantos arredondados nítidos."""
    scale = 4
    W, H, R = w * scale, h * scale, radius * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rgb = tuple(int(color_hex.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) + (255,)
    d.rounded_rectangle([0, 0, W - 1, H - 1], radius=R, fill=rgb)
    return ImageTk.PhotoImage(im.resize((w, h), Image.Resampling.LANCZOS), master=master)


def _create_floating_card_shadow_image(
    card_w: int,
    card_h: int,
    pad_x: int = 8,
    pad_top: int = 4,
    pad_bot: int = 10,
    radius: int = 8,
    alpha: int = 32,
    bg_rgb=(246, 244, 237, 255),
    master=None,
):
    """Cria imagem com sombra suave 360° sem bordas via 9-slice cacheado (render instantâneo)."""
    cw = max(1, card_w + 2 * pad_x)
    ch = max(1, card_h + pad_top + pad_bot)
    parts = _get_shadow_9slice_master(pad_x, pad_top, pad_bot, radius, alpha, bg_rgb)
    sl, sr, st, sb = parts["sl"], parts["sr"], parts["st"], parts["sb"]

    mid_w = cw - sl - sr
    mid_h = ch - st - sb
    if mid_w <= 0 or mid_h <= 0:
        im = Image.new("RGBA", (cw, ch), (255, 255, 255, 255))
        return ImageTk.PhotoImage(im, master=master)

    im = Image.new("RGBA", (cw, ch), (255, 255, 255, 255))
    im.paste(parts["tl"], (0, 0))
    im.paste(parts["tr"], (cw - sr, 0))
    im.paste(parts["bl"], (0, ch - sb))
    im.paste(parts["br"], (cw - sr, ch - sb))
    im.paste(parts["top"].resize((mid_w, st), Image.Resampling.NEAREST), (sl, 0))
    im.paste(parts["bot"].resize((mid_w, sb), Image.Resampling.NEAREST), (sl, ch - sb))
    im.paste(parts["left"].resize((sl, mid_h), Image.Resampling.NEAREST), (0, st))
    im.paste(parts["right"].resize((sr, mid_h), Image.Resampling.NEAREST), (cw - sr, st))
    return ImageTk.PhotoImage(im, master=master)


def _make_dropdown_caret_icon(direction: str = "down", color_hex: str = "#64748B", size=(10, 5), master=None):
    """Cria ícone vetorial nítido (supersampled 4x) de triângulo para seletores dropdown."""
    root_id = id(master.winfo_toplevel()) if master is not None else 0
    key = (direction, color_hex, size, root_id)
    cached = _CARET_ICON_CACHE.get(key)
    if cached is not None:
        return cached
    w, h = size
    scale = 4
    W, H = w * scale, h * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rgb = tuple(int(color_hex.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) + (255,)
    if direction == "up":
        pts = [((W - 1) / 2.0, 0), (0, H - 1), (W - 1, H - 1)]
    else:
        pts = [(0, 0), (W - 1, 0), ((W - 1) / 2.0, H - 1)]
    d.polygon(pts, fill=rgb)
    photo = ImageTk.PhotoImage(im.resize((w, h), Image.Resampling.LANCZOS), master=master)
    _CARET_ICON_CACHE[key] = photo
    return photo


class _RoundedActionButton(tk.Canvas):
    """Botão arredondado nítido em Canvas (evita desfoque/escala do CTkButton no Windows)."""

    def __init__(
        self,
        parent,
        text: str,
        command=None,
        bg_normal="#4CAF50",
        bg_hover="#43A047",
        fg="#FFFFFF",
        parent_bg="#FFFFFF",
        height=36,
        radius=5,
        pad_x=18,
        font=None,
    ):
        self._font = font or _get_font(10.5, "bold")
        self._pad_x = pad_x
        self._h = height
        self._radius = radius
        self._bg_normal = bg_normal
        self._bg_hover = bg_hover
        self._fg = fg
        self._command = command
        self._text = text
        self._hovered = False

        w = self._measure_width(text)
        super().__init__(
            parent,
            width=w,
            height=height,
            bg=parent_bg,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._img_normal = _make_rounded_rect_photo(w, height, radius, bg_normal, master=self)
        self._img_hover = _make_rounded_rect_photo(w, height, radius, bg_hover, master=self)
        self._bg_item = self.create_image(0, 0, anchor="nw", image=self._img_normal)
        self._txt_item = self.create_text(
            w // 2,
            round(height / 2.0 - 1.5, 1),
            text=text,
            font=self._font,
            fill=fg,
            anchor="center",
        )
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def _measure_width(self, text: str) -> int:
        try:
            f = tkfont.Font(font=self._font)
            return max(140, f.measure(text) + self._pad_x * 2)
        except Exception:
            return max(160, len(text) * 9 + self._pad_x * 2)

    def _on_enter(self, _=None):
        self._hovered = True
        self.itemconfig(self._bg_item, image=self._img_hover)

    def _on_leave(self, _=None):
        self._hovered = False
        self.itemconfig(self._bg_item, image=self._img_normal)

    def _on_click(self, _=None):
        if callable(self._command):
            self._command()

    def configure(self, cnf=None, **kw):
        if "text" in kw:
            text = kw.pop("text")
            self._text = text
            w = self._measure_width(text)
            super().configure(width=w)
            self._img_normal = _make_rounded_rect_photo(w, self._h, self._radius, self._bg_normal, master=self)
            self._img_hover = _make_rounded_rect_photo(w, self._h, self._radius, self._bg_hover, master=self)
            self.itemconfig(self._bg_item, image=self._img_hover if self._hovered else self._img_normal)
            self.coords(self._txt_item, w // 2, self._h // 2)
            self.itemconfig(self._txt_item, text=text)
        if kw or cnf:
            return super().configure(cnf, **kw)

    config = configure


# ─────────────────────────────────────────────────────────────────────────────
# Componentes Material Design Underline (Fiéis ao ConnectPlug)
# ─────────────────────────────────────────────────────────────────────────────

class _CanvasLabelProxy:
    """Proxy leve para manter compatibilidade de .lbl sem criar widget HWND."""

    def __init__(self, field):
        self._f = field

    def winfo_y(self) -> int:
        return int(round(self._f._cur_y))

    def configure(self, **kw):
        if "text" in kw and self._f.winfo_exists():
            self._f.itemconfigure(self._f._lbl_id, text=kw["text"])

    config = configure

    def lift(self):
        if self._f.winfo_exists():
            self._f.tag_raise(self._f._lbl_id)

    def bind(self, seq, fn, add=None):
        if self._f.winfo_exists():
            self._f.tag_bind(self._f._lbl_id, seq, fn, add=add)


class _FloatingLabelField(tk.Canvas):
    """Base compartilhada para campos Material em Canvas único leve (0 wrappers extras)."""

    _FIELD_H = 46
    _Y_UP = 0
    _Y_DOWN = 18

    def __init__(self, parent, label: str, y_down: int = None, **kw):
        kw.setdefault("width", 1)
        super().__init__(parent, bg=_COLORS["card_bg"], height=self._FIELD_H, bd=0, highlightthickness=0, **kw)
        self._y_down = self._Y_DOWN if y_down is None else y_down
        self._focused = False
        self._anim_id = None
        self._cur_y = float(self._y_down)
        self._is_up = False

        self._font_up = _get_font(9.5, "bold")
        self._font_down = _get_font(11)

        self._lbl_id = self.create_text(
            0, self._y_down, text=label,
            font=self._font_down, fill="#64748B", anchor="nw",
        )
        self.lbl = _CanvasLabelProxy(self)
        self._line_id = self.create_rectangle(
            0, self._FIELD_H - 1, 3600, self._FIELD_H,
            fill=_COLORS["line_idle"], outline="",
        )
        self.bind("<Button-1>", lambda _e: self._focus_widget(), add="+")

    def _sync_input_bounds(self, active: bool):
        pass

    def _raise_label_and_line(self):
        self.tag_raise(self._lbl_id)

    def _has_text(self) -> bool:
        return False

    def _focus_widget(self):
        pass

    def _bind_label_click(self):
        self.tag_bind(self._lbl_id, "<Button-1>", lambda _: self._focus_widget())

    def _update_underline(self, focused: bool):
        h = self._FIELD_H
        if focused:
            self.coords(self._line_id, 0, h - 2, 3600, h)
            self.itemconfigure(self._line_id, fill=_COLORS["line_focus"])
        else:
            self.coords(self._line_id, 0, h - 1, 3600, h)
            self.itemconfigure(self._line_id, fill=_COLORS["line_idle"])

    def _sync_floating_label(self, animate: bool = True):
        should_up = self._focused or self._has_text()
        target_y = float(self._Y_UP if should_up else self._y_down)

        if should_up:
            self.itemconfigure(
                self._lbl_id,
                font=self._font_up,
                fill=_COLORS["label_focus"] if self._focused else _COLORS["label_fg"],
            )
            self.configure(cursor="arrow")
        else:
            self.itemconfigure(
                self._lbl_id,
                font=self._font_down,
                fill="#64748B",
            )
            self.configure(cursor="xterm")
        self._update_underline(self._focused)

        if self._anim_id is not None:
            try:
                self.after_cancel(self._anim_id)
            except Exception:
                pass
            self._anim_id = None

        self._is_up = should_up
        self._sync_input_bounds(should_up)
        if not animate or abs(self._cur_y - target_y) < 0.5:
            self._cur_y = target_y
            self.coords(self._lbl_id, 0, int(round(target_y)))
            return

        steps = 5
        start_y = self._cur_y
        delta = (target_y - start_y) / steps

        def _step(idx: int):
            self._anim_id = None
            if not self.winfo_exists():
                return
            if idx >= steps:
                self._cur_y = target_y
                self.coords(self._lbl_id, 0, int(round(target_y)))
                return
            self._cur_y = start_y + delta * idx
            self.coords(self._lbl_id, 0, int(round(self._cur_y)))
            self._anim_id = self.after(14, lambda: _step(idx + 1))

        _step(1)


class MaterialEntry(_FloatingLabelField):
    """
    Campo de entrada estilo Material Design em Canvas leve com rótulo flutuante.
    """

    def __init__(self, parent, label: str, icon_img=None, icon_cmd=None, **kw):
        super().__init__(parent, label=label, **kw)
        self._icon_img = icon_img
        self._icon_cmd = icon_cmd

        self.entry = tk.Entry(
            self,
            font=_get_font(11.5),
            fg=_COLORS["input_fg"],
            bg=_COLORS["card_bg"],
            bd=0,
            relief="flat",
            insertbackground=_COLORS["line_focus"],
        )
        if self._icon_img:
            self._ico_id = self.create_image(100, 30, image=self._icon_img, anchor="e")
            self.bind("<Configure>", lambda e: self.coords(self._ico_id, max(20, e.width - 2), 30), add="+")
            if self._icon_cmd:
                self.tag_bind(self._ico_id, "<Button-1>", lambda _: self._icon_cmd())

        self._sync_input_bounds(False)
        self._raise_label_and_line()
        self._bind_label_click()
        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)

    def _sync_input_bounds(self, active: bool):
        if active:
            if self._icon_img:
                self.entry.place(x=0, y=19, relwidth=1.0, width=-24, height=23)
            else:
                self.entry.place(x=0, y=19, relwidth=1.0, height=23)
        else:
            self.entry.place(x=0, y=self._FIELD_H - 3, width=1, height=1)

    def _has_text(self) -> bool:
        return bool(self.entry.get().strip())

    def _focus_widget(self):
        self._sync_input_bounds(True)
        self.entry.focus_set()

    def _on_focus_in(self, _=None):
        self._focused = True
        self._sync_floating_label(animate=True)

    def _on_focus_out(self, _=None):
        self._focused = False
        self._sync_floating_label(animate=True)

    def get(self) -> str:
        return self.entry.get()

    def set(self, val: str):
        self.entry.delete(0, "end")
        if val:
            self.entry.insert(0, str(val))
        self._sync_floating_label(animate=False)

    def set_label(self, text: str):
        self.lbl.configure(text=text)

    def focus(self):
        self._focus_widget()


# ─────────────────────────────────────────────────────────────────────────────
# Popup Dropdown Customizado (ConnectPlug)
# ─────────────────────────────────────────────────────────────────────────────

class _DropdownPopup(tk.Toplevel):
    """
    Popup dropdown flutuante sem bordas e com sombra suave 360°:
    - Sombra difusa ao redor via 9-slice cacheado (efeito flutuante oficial do app)
    - Fundo branco #FFFFFF com cantos arredondados
    - Item selecionado em azul #1976D2 bold
    - Hover com fundo #EFF6FF
    - Scroll nativo rápido com barra elegante para listas longas (ex: Estados)
    - Fecha ao clicar fora ou pressionar ESC
    """

    def __init__(self, parent_dropdown, options: list[str], current: str, on_select, max_visible: int = 7):
        top_win = parent_dropdown.winfo_toplevel()
        super().__init__(top_win)
        self.withdraw()
        self.overrideredirect(True)
        self.configure(bg="#FFFFFF")
        _set_win32_owner(self, top_win)
        self._sh_mgr = _LayeredPopupShadow(self, top_win)

        self._dropdown = parent_dropdown
        self._top_win = top_win
        self._on_select = on_select
        self._options = list(options) if options else ["Sem dados para mostrar"]
        self._current = current
        self._bind_id = None

        parent_dropdown.update_idletasks()
        rx = parent_dropdown.winfo_rootx()
        ry = parent_dropdown.winfo_rooty() + parent_dropdown.winfo_height() + 4
        card_w = max(parent_dropdown.winfo_width(), 160)

        item_h = 38
        pad_y_inner = 6
        visible_count = min(max_visible, len(self._options))
        needs_scroll = len(self._options) > max_visible
        list_h = visible_count * item_h
        card_h = list_h + pad_y_inner * 2

        win_x = rx
        win_y = ry
        sh_screen = self.winfo_screenheight()
        if win_y + card_h > sh_screen - 12:
            alt_y = parent_dropdown.winfo_rooty() - card_h - 4
            if alt_y >= 0:
                win_y = alt_y

        self.geometry(f"{card_w}x{card_h}+{win_x}+{win_y}")

        self._shadow_img = _make_pill_box_photo(
            card_w, card_h, 8, (255, 255, 255, 255), (203, 213, 225, 255), 1.0, master=self
        )

        canv = tk.Canvas(self, bg="#FFFFFF", width=card_w, height=card_h, bd=0, highlightthickness=0)
        canv.pack(fill="both", expand=True)
        canv.create_image(0, 0, anchor="nw", image=self._shadow_img)

        inset_x = 2
        inner = tk.Frame(canv, bg="#FFFFFF", bd=0, highlightthickness=0)
        canv.create_window(inset_x, pad_y_inner, anchor="nw", window=inner, width=card_w - 2 * inset_x, height=list_h)

        if needs_scroll:
            sb_w = 14
            content_w = (card_w - 2 * inset_x) - sb_w - 4

            sb_canvas = tk.Canvas(inner, bg="#FFFFFF", width=sb_w, bd=0, highlightthickness=0, cursor="hand2")
            sb_canvas.pack(side="right", fill="y", padx=(0, 4), pady=2)

            scroll_cv = tk.Canvas(inner, bg="#FFFFFF", bd=0, highlightthickness=0)
            scroll_cv.pack(side="left", fill="both", expand=True)

            container = tk.Frame(scroll_cv, bg="#FFFFFF", bd=0, highlightthickness=0)
            scroll_cv.create_window((0, 0), anchor="nw", window=container, width=content_w)

            def _draw_sb(first=None, last=None):
                sb_canvas.delete("all")
                sh = sb_canvas.winfo_height()
                if sh <= 12:
                    return
                tx = sb_w // 2
                ty1, ty2 = 4, sh - 4
                sb_canvas.create_line(tx, ty1, tx, ty2, width=8, capstyle="round", fill="#F1F5F9")
                f1, f2 = (float(first), float(last)) if (first is not None and last is not None) else scroll_cv.yview()
                usable = max(1, ty2 - ty1)
                py1 = int(ty1 + f1 * usable)
                py2 = max(py1 + 28, int(ty1 + f2 * usable))
                if py2 > ty2:
                    py1 = max(ty1, ty2 - (py2 - py1))
                    py2 = ty2
                sb_canvas.create_line(tx, py1, tx, py2, width=8, capstyle="round", fill="#94A3B8")

            scroll_cv.configure(yscrollcommand=_draw_sb)
            sb_canvas.bind("<Configure>", lambda _: _draw_sb())

            def _on_wheel(e):
                scroll_cv.yview_scroll(-1 * (e.delta // 120), "units")

            def _on_sb_drag(e):
                sh = sb_canvas.winfo_height()
                ty1, ty2 = 4, max(8, sh - 4)
                frac = (e.y - ty1) / max(1, ty2 - ty1)
                scroll_cv.yview_moveto(max(0.0, min(1.0, frac)))

            sb_canvas.bind("<Button-1>", _on_sb_drag)
            sb_canvas.bind("<B1-Motion>", _on_sb_drag)
            scroll_cv.bind("<MouseWheel>", _on_wheel)
            container.bind("<MouseWheel>", _on_wheel)
        else:
            scroll_cv = None
            _on_wheel = None
            container = inner

        for opt in self._options:
            is_empty = (opt == "Sem dados para mostrar")
            is_selected = (opt == self._current and not is_empty)

            fg_col = _COLORS["arrow_fg"] if is_empty else (_COLORS["label_focus"] if is_selected else _COLORS["input_fg"])
            font_w = "bold" if is_selected else "normal"

            row = tk.Frame(container, bg=_COLORS["card_bg"], height=item_h, cursor="arrow" if is_empty else "hand2")
            row.pack(fill="x")
            row.pack_propagate(False)

            lbl = tk.Label(
                row, text=opt,
                font=_get_font(11, font_w),
                fg=fg_col, bg=_COLORS["card_bg"],
                anchor="w", padx=14,
            )
            lbl.pack(fill="both", expand=True)

            if _on_wheel is not None:
                row.bind("<MouseWheel>", _on_wheel)
                lbl.bind("<MouseWheel>", _on_wheel)

            if not is_empty:
                def _bind_row(r, l, val):
                    def _enter(_):
                        r.configure(bg=_COLORS["hover_row"])
                        l.configure(bg=_COLORS["hover_row"])
                    def _leave(_):
                        r.configure(bg=_COLORS["card_bg"])
                        l.configure(bg=_COLORS["card_bg"])
                    def _click(_):
                        self._choose(val)
                    return _enter, _leave, _click

                r_enter, r_leave, r_clk = _bind_row(row, lbl, opt)
                for w in (row, lbl):
                    w.bind("<Enter>", r_enter)
                    w.bind("<Leave>", r_leave)
                    w.bind("<Button-1>", r_clk)

        if needs_scroll:
            container.update_idletasks()
            scroll_cv.configure(scrollregion=(0, 0, content_w, len(self._options) * item_h))
            if self._current in self._options:
                try:
                    idx = self._options.index(self._current)
                    fraction = max(0.0, (idx - 2) / len(self._options))
                    scroll_cv.yview_moveto(fraction)
                except Exception:
                    pass

        self.update_idletasks()
        _set_win32_owner(self, top_win)
        _clip_popup_rounded(self, card_w, card_h, radius=8)
        self._sh_mgr.update(win_x, win_y, card_w, card_h, radius=8)
        self.deiconify()
        try:
            self.lift(self._sh_mgr._sh_win if self._sh_mgr._sh_win is not None else top_win)
        except Exception:
            pass
        self.bind("<Escape>", lambda _: self._close())
        self._bind_id = None

        def _attach_click_outside():
            try:
                if self.winfo_exists() and not getattr(self, "_closed", False) and top_win.winfo_exists():
                    self._bind_id = top_win.bind("<Button-1>", self._on_global_click, add="+")
            except Exception:
                pass

        self.after_idle(_attach_click_outside)
        self.focus_set()

    def _on_global_click(self, e):
        try:
            if not self.winfo_exists():
                return
            x, y = e.x_root, e.y_root
            px, py = self.winfo_rootx(), self.winfo_rooty()
            pw, ph = self.winfo_width(), self.winfo_height()
            if px <= x <= px + pw and py <= y <= py + ph:
                return
            self._close()
        except Exception:
            self._close()

    def _choose(self, val: str):
        if self._on_select:
            self._on_select(val)
        self._close()

    def _close(self):
        if getattr(self, "_closed", False):
            return
        self._closed = True
        try:
            if getattr(self, "_bind_id", None) and self._top_win and self._top_win.winfo_exists():
                self._top_win.unbind("<Button-1>", self._bind_id)
                self._bind_id = None
        except Exception:
            pass
        if self._dropdown:
            self._dropdown._on_popup_closed()
        try:
            self.destroy()
        except Exception:
            pass


class MaterialDropdown(tk.Canvas):
    """
    Dropdown estilo Material Design desenhado inteiramente em Canvas (0 child HWNDs).
    """

    def __init__(self, parent, label: str, options: list[str], default: str = None, on_change=None, **kw):
        kw.setdefault("width", 1)
        super().__init__(parent, bg=_COLORS["card_bg"], height=46, bd=0, highlightthickness=0, cursor="hand2", **kw)
        self.options = list(options) if options else []
        self._on_change = on_change
        self.var = tk.StringVar(value=default or (options[0] if options else ""))
        self._popup = None
        self._active = False
        self._last_w = 0

        self._img_arrow_down = _make_dropdown_caret_icon("down", _COLORS["arrow_fg"], size=(10, 5), master=self)
        self._img_arrow_up = _make_dropdown_caret_icon("up", _COLORS["label_focus"], size=(10, 5), master=self)

        self._lbl_id = self.create_text(
            0, 0, text=label, font=_get_font(9.5, "bold"),
            fill=_COLORS["label_fg"], anchor="nw",
        )
        self._val_id = self.create_text(
            0, 29, text=self.var.get(), font=_get_font(11.5),
            fill=_COLORS["input_fg"], anchor="w",
        )
        self._arr_id = self.create_image(120, 30, image=self._img_arrow_down, anchor="e")
        self._line_id = self.create_rectangle(
            0, 45, 3600, 46, fill=_COLORS["line_idle"], outline="",
        )

        self.var.trace_add("write", lambda *_: self._sync_val_text())
        self.bind("<Configure>", self._on_dd_cfg)
        self.bind("<Button-1>", self._toggle_popup)

    def _on_dd_cfg(self, event):
        if event.width != self._last_w and event.width > 12:
            self._last_w = event.width
            self.coords(self._arr_id, max(16, event.width - 4), 30)

    def _sync_val_text(self):
        if self.winfo_exists():
            self.itemconfigure(self._val_id, text=self.var.get())

    def _set_active(self, active: bool):
        self._active = active
        if active:
            self.itemconfigure(self._lbl_id, fill=_COLORS["label_focus"])
            self.coords(self._line_id, 0, 44, 3600, 46)
            self.itemconfigure(self._line_id, fill=_COLORS["line_focus"])
            self.itemconfigure(self._arr_id, image=self._img_arrow_up)
        else:
            self.itemconfigure(self._lbl_id, fill=_COLORS["label_fg"])
            self.coords(self._line_id, 0, 45, 3600, 46)
            self.itemconfigure(self._line_id, fill=_COLORS["line_idle"])
            self.itemconfigure(self._arr_id, image=self._img_arrow_down)

    def _toggle_popup(self, _=None):
        if self._popup and self._popup.winfo_exists():
            self._popup._close()
            return

        self._set_active(True)
        self._popup = _DropdownPopup(
            parent_dropdown=self,
            options=self.options,
            current=self.var.get(),
            on_select=self._select,
            max_visible=7,
        )

    def _select(self, v: str):
        self.var.set(v)
        if self._on_change:
            self._on_change(v)

    def _on_popup_closed(self):
        try:
            self._set_active(False)
            self._popup = None
        except Exception:
            pass

    def get(self) -> str:
        return self.var.get()

    def set(self, val: str):
        if val in self.options:
            self.var.set(val)
        elif self.options:
            self.var.set(self.options[0])
        else:
            self.var.set(val or "")
        if self._on_change:
            self._on_change(self.var.get())


def _make_trash_icon_cad(size=(14, 14), color=(148, 163, 184, 255), master=None):
    """Ícone vetorial de lixeira 8x supersampled."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.3 * scale)))
    d.line([(int(w * 0.20), int(h * 0.26)), (int(w * 0.80), int(h * 0.26))], fill=color, width=lw)
    d.rounded_rectangle([int(w * 0.38), int(h * 0.14), int(w * 0.62), int(h * 0.26)], radius=scale, outline=color, width=lw)
    d.rounded_rectangle([int(w * 0.26), int(h * 0.26), int(w * 0.74), int(h * 0.84)], radius=int(1.5 * scale), outline=color, width=lw)
    d.line([(int(w * 0.42), int(h * 0.42)), (int(w * 0.42), int(h * 0.70))], fill=color, width=lw)
    d.line([(int(w * 0.58), int(h * 0.42)), (int(w * 0.58), int(h * 0.70))], fill=color, width=lw)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_pill_box_photo(w: int, h: int, radius: int, fill_rgba, border_rgba=None, border_px: float = 1.2, master=None):
    """Cria imagem RGBA supersampled 4x com preenchimento e borda opcional."""
    scale = 4
    W, H, R = max(4, w * scale), max(4, h * scale), max(2, radius * scale)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = int(round(border_px * scale * 0.5)) if border_rgba else 0
    d.rounded_rectangle(
        [pad, pad, W - 1 - pad, H - 1 - pad],
        radius=R,
        fill=fill_rgba,
        outline=border_rgba,
        width=max(2, int(round(border_px * scale))) if border_rgba else 0,
    )
    return ImageTk.PhotoImage(im.resize((w, h), Image.Resampling.LANCZOS), master=master)


class _CategoriaPopup(tk.Toplevel):
    """
    Popup flutuante para selecionar, cadastrar e excluir categorias de cliente:
    - Campo superior para cadastrar nova categoria inline + botão '+ Adicionar'
    - Lista de categorias clicáveis para seleção e botão lixeira para exclusão
    """

    def __init__(self, parent_dropdown, options: list[str], current: str, on_select, max_visible: int = 6):
        top_win = parent_dropdown.winfo_toplevel()
        super().__init__(top_win)
        self.withdraw()
        self.overrideredirect(True)
        self.configure(bg="#FFFFFF")
        _set_win32_owner(self, top_win)
        self._sh_mgr = _LayeredPopupShadow(self, top_win)

        self._dropdown = parent_dropdown
        self._top_win = top_win
        self._on_select = on_select
        self._options = list(options) if options else ["Varejo"]
        self._current = current
        self._max_visible = max_visible
        self._bind_id = None
        self._msg_after_id = None
        self._msg_text = ""
        self._msg_color = "#DC2626"

        parent_dropdown.update_idletasks()
        self._rx = parent_dropdown.winfo_rootx()
        self._ry = parent_dropdown.winfo_rooty() + parent_dropdown.winfo_height() + 4
        self._parent_top_y = parent_dropdown.winfo_rooty()
        self._card_w = max(parent_dropdown.winfo_width(), 292)
        self._pad_x = 0
        self._pad_top = 0
        self._pad_bot = 0
        self._inset_x = 2
        self._item_h = 36
        self._pad_y_list = 6
        self._card_h = 100
        self._win_x = self._rx
        self._win_y = self._ry

        self._ico_trash_idle = _make_trash_icon_cad((14, 14), color=(148, 163, 184, 255), master=self)
        self._ico_trash_hover = _make_trash_icon_cad((14, 14), color=(220, 38, 38, 255), master=self)

        self._canv = tk.Canvas(self, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._canv.pack(fill="both", expand=True)
        self._bg_img_id = self._canv.create_image(0, 0, anchor="nw")

        self._inner = tk.Frame(self._canv, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._win_id = self._canv.create_window(self._inset_x, 4, anchor="nw", window=self._inner)

        # Barra superior: Nova categoria + botão Adicionar
        self._top_bar = tk.Frame(self._inner, bg="#FFFFFF", height=52)
        self._top_bar.pack(fill="x", padx=10, pady=(4, 0))
        self._top_bar.pack_propagate(False)
        top_bar = self._top_bar

        btn_w = 82
        btn_h = 34
        inp_w = max(130, (self._card_w - 2 * self._inset_x - 20) - btn_w - 8)

        self._inp_cv = tk.Canvas(top_bar, width=inp_w, height=btn_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._inp_cv.pack(side="left", pady=9)
        self._inp_focused = False
        self._inp_ph = "Nova categoria..."
        self._inp_is_ph = True
        self._inp_var = tk.StringVar(value=self._inp_ph)

        self._inp_bg_idle = _make_pill_box_photo(inp_w, btn_h, 7, (248, 250, 252, 255), (203, 213, 225, 255), 1.2, master=self)
        self._inp_bg_focus = _make_pill_box_photo(inp_w, btn_h, 7, (255, 255, 255, 255), (25, 118, 210, 255), 1.4, master=self)
        self._inp_bg_id = self._inp_cv.create_image(0, 0, anchor="nw", image=self._inp_bg_idle)

        self._ent = tk.Entry(
            self._inp_cv,
            textvariable=self._inp_var,
            font=_get_font(10),
            fg="#64748B",
            bg="#F8FAFC",
            bd=0,
            highlightthickness=0,
            insertbackground=_COLORS["label_focus"],
        )
        self._ent.place(x=10, y=6, width=inp_w - 18, height=22)

        def _ent_fin(_=None):
            self._inp_focused = True
            self._inp_cv.itemconfigure(self._inp_bg_id, image=self._inp_bg_focus)
            self._ent.configure(bg="#FFFFFF")
            if self._inp_is_ph:
                self._inp_is_ph = False
                self._ent.configure(fg=_COLORS["input_fg"])
                self._inp_var.set("")

        def _ent_fout(_=None):
            self._inp_focused = False
            self._inp_cv.itemconfigure(self._inp_bg_id, image=self._inp_bg_idle)
            if not self._inp_var.get().strip():
                self._inp_is_ph = True
                self._ent.configure(fg="#64748B", bg="#F8FAFC")
                self._inp_var.set(self._inp_ph)
            else:
                self._ent.configure(bg="#F8FAFC")

        self._inp_cv.bind("<Button-1>", lambda _e: self._ent.focus_force())
        self._ent.bind("<Button-1>", lambda _e: self._ent.focus_force(), add="+")
        self._ent.bind("<FocusIn>", _ent_fin)
        self._ent.bind("<FocusOut>", _ent_fout)
        self._ent.bind("<Return>", lambda _e: (self._handle_add(), "break")[1])
        self._ent.bind("<Escape>", lambda _e: self._close())

        btn_cv = tk.Canvas(top_bar, width=btn_w, height=btn_h, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        btn_cv.pack(side="right", pady=9)
        btn_bg_idle = _make_pill_box_photo(btn_w, btn_h, 7, (25, 118, 210, 255), master=self)
        btn_bg_hover = _make_pill_box_photo(btn_w, btn_h, 7, (21, 101, 192, 255), master=self)
        self._btn_refs = (btn_bg_idle, btn_bg_hover)
        btn_bg_id = btn_cv.create_image(0, 0, anchor="nw", image=btn_bg_idle)
        btn_cv.create_text(btn_w / 2.0, btn_h / 2.0 - 0.5, text="+ Adicionar", font=_get_font(9.5, "bold"), fill="#FFFFFF", anchor="center")
        btn_cv.bind("<Enter>", lambda _e: btn_cv.itemconfigure(btn_bg_id, image=btn_bg_hover))
        btn_cv.bind("<Leave>", lambda _e: btn_cv.itemconfigure(btn_bg_id, image=btn_bg_idle))
        btn_cv.bind("<Button-1>", lambda _e: self._handle_add())

        # Faixa opcional de feedback (oculta via pack_forget quando vazia)
        self._msg_frame = tk.Frame(self._inner, bg="#FFFFFF", height=20)
        self._msg_frame.pack_propagate(False)
        self._msg_lbl = tk.Label(self._msg_frame, text="", font=_get_font(8.8, "bold"), bg="#FFFFFF", fg="#DC2626", anchor="w")
        self._msg_lbl.pack(fill="both", expand=True)

        tk.Frame(self._inner, bg="#E2E8F0", height=1).pack(fill="x", pady=(2, 0))

        self._list_host = tk.Frame(self._inner, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._list_host.pack(fill="both", expand=True)

        self._rebuild_list()

        self.update_idletasks()
        _set_win32_owner(self, top_win)
        _clip_popup_rounded(self, self._card_w, self._card_h, radius=8)
        self._sh_mgr.update(self._win_x, self._win_y, self._card_w, self._card_h, radius=8)
        self.deiconify()
        try:
            self.lift(self._sh_mgr._sh_win if self._sh_mgr._sh_win is not None else top_win)
        except Exception:
            pass
        self.bind("<Escape>", lambda _: self._close())
        self._bind_id = None

        def _attach_click_outside():
            try:
                if self.winfo_exists() and not getattr(self, "_closed", False) and top_win.winfo_exists():
                    self._bind_id = top_win.bind("<Button-1>", self._on_global_click, add="+")
            except Exception:
                pass

        self.after_idle(_attach_click_outside)
        self.focus_set()

    def _set_feedback(self, text: str = "", color: str = "#DC2626", duration_ms: int = 2400):
        if self._msg_after_id is not None:
            try:
                self.after_cancel(self._msg_after_id)
            except Exception:
                pass
            self._msg_after_id = None
        self._msg_text = text
        self._msg_color = color
        if text:
            self._msg_lbl.configure(text=text, fg=color)
            self._msg_frame.pack(fill="x", padx=12, pady=(0, 2), after=self._top_bar)
            if duration_ms > 0:
                self._msg_after_id = self.after(duration_ms, lambda: self._set_feedback("", duration_ms=0))
        else:
            self._msg_lbl.configure(text="")
            self._msg_frame.pack_forget()
        self._apply_geometry()

    def _apply_geometry(self):
        visible_count = min(self._max_visible, max(1, len(self._options)))
        list_h = visible_count * self._item_h + self._pad_y_list * 2
        msg_h = 22 if self._msg_text else 0
        inner_h = 56 + 3 + msg_h + list_h
        card_h = inner_h + 8

        sw_screen = self.winfo_screenwidth()
        sh_screen = self.winfo_screenheight()

        win_x = self._rx
        if win_x + self._card_w > sw_screen - 12:
            win_x = max(8, self._rx + self._dropdown.winfo_width() - self._card_w)
        win_y = self._ry
        if win_y + card_h > sh_screen - 12:
            alt_y = self._parent_top_y - card_h - 4
            if alt_y >= 8:
                win_y = alt_y

        self._card_h = card_h
        self._win_x = win_x
        self._win_y = win_y
        self._shadow_img = _make_pill_box_photo(
            self._card_w, card_h, 8, (255, 255, 255, 255), (203, 213, 225, 255), 1.0, master=self
        )
        self._canv.configure(width=self._card_w, height=card_h)
        self._canv.itemconfigure(self._bg_img_id, image=self._shadow_img)
        self._canv.coords(self._bg_img_id, 0, 0)
        self._canv.itemconfigure(
            self._win_id,
            width=self._card_w - 2 * self._inset_x,
            height=inner_h,
        )
        self.geometry(f"{self._card_w}x{card_h}+{win_x}+{win_y}")
        if self.winfo_ismapped():
            _clip_popup_rounded(self, self._card_w, card_h, radius=8)
            self._sh_mgr.update(win_x, win_y, self._card_w, card_h, radius=8)

    def _handle_add(self):
        raw = "" if self._inp_is_ph else self._inp_var.get()
        clean = " ".join(str(raw or "").split())
        if not clean:
            self._set_feedback("Informe o nome da nova categoria.", color="#DC2626")
            self._ent.focus_force()
            return
        try:
            canon_name, new_cats, created = add_cliente_categoria(clean)
        except ValueError as err:
            self._set_feedback(str(err), color="#DC2626")
            return

        self._options = list(new_cats)
        self._current = canon_name
        self._dropdown.set_options(self._options)
        self._dropdown.set(canon_name)

        if self._inp_focused:
            self._inp_is_ph = False
            self._inp_var.set("")
            self._ent.configure(fg=_COLORS["input_fg"], bg="#FFFFFF")
        else:
            self._inp_is_ph = True
            self._inp_var.set(self._inp_ph)
            self._ent.configure(fg="#64748B", bg="#F8FAFC")

        self._rebuild_list()
        if created:
            self._set_feedback(f"Categoria '{canon_name}' adicionada.", color="#059669")
        else:
            self._set_feedback(f"'{canon_name}' já existe e foi selecionada.", color="#1976D2")

    def _handle_delete(self, cat_name: str):
        deleted, new_cats = delete_cliente_categoria(cat_name)
        if not deleted:
            return
        self._options = list(new_cats)
        self._dropdown.set_options(self._options)
        if self._dropdown.get().casefold() == cat_name.casefold():
            fallback = "Varejo" if "Varejo" in self._options else (self._options[0] if self._options else "Varejo")
            self._dropdown.set(fallback)
        self._current = self._dropdown.get()
        self._rebuild_list()
        self._set_feedback(f"Categoria '{cat_name}' excluída.", color="#475569")

    def _rebuild_list(self):
        for w in self._list_host.winfo_children():
            w.destroy()

        inner_pad = tk.Frame(self._list_host, bg="#FFFFFF", bd=0, highlightthickness=0)
        inner_pad.pack(fill="both", expand=True, pady=self._pad_y_list)

        needs_scroll = len(self._options) > self._max_visible
        total_list_w = self._card_w - 2 * self._inset_x
        if needs_scroll:
            sb_w = 14
            content_w = total_list_w - sb_w - 4

            sb_canvas = tk.Canvas(inner_pad, bg="#FFFFFF", width=sb_w, bd=0, highlightthickness=0, cursor="hand2")
            sb_canvas.pack(side="right", fill="y", padx=(0, 4), pady=2)

            scroll_cv = tk.Canvas(inner_pad, bg="#FFFFFF", bd=0, highlightthickness=0)
            scroll_cv.pack(side="left", fill="both", expand=True)

            container = tk.Frame(scroll_cv, bg="#FFFFFF", bd=0, highlightthickness=0)
            scroll_cv.create_window((0, 0), anchor="nw", window=container, width=content_w)

            def _draw_sb(first=None, last=None):
                sb_canvas.delete("all")
                sh = sb_canvas.winfo_height()
                if sh <= 12:
                    return
                tx = sb_w // 2
                ty1, ty2 = 4, sh - 4
                sb_canvas.create_line(tx, ty1, tx, ty2, width=8, capstyle="round", fill="#F1F5F9")
                f1, f2 = (float(first), float(last)) if (first is not None and last is not None) else scroll_cv.yview()
                usable = max(1, ty2 - ty1)
                py1 = int(ty1 + f1 * usable)
                py2 = max(py1 + 28, int(ty1 + f2 * usable))
                if py2 > ty2:
                    py1 = max(ty1, ty2 - (py2 - py1))
                    py2 = ty2
                sb_canvas.create_line(tx, py1, tx, py2, width=8, capstyle="round", fill="#94A3B8")

            scroll_cv.configure(yscrollcommand=_draw_sb)
            sb_canvas.bind("<Configure>", lambda _: _draw_sb())

            def _on_wheel(e):
                scroll_cv.yview_scroll(-1 * (e.delta // 120), "units")

            def _on_sb_drag(e):
                sh = sb_canvas.winfo_height()
                ty1, ty2 = 4, max(8, sh - 4)
                frac = (e.y - ty1) / max(1, ty2 - ty1)
                scroll_cv.yview_moveto(max(0.0, min(1.0, frac)))

            sb_canvas.bind("<Button-1>", _on_sb_drag)
            sb_canvas.bind("<B1-Motion>", _on_sb_drag)
            scroll_cv.bind("<MouseWheel>", _on_wheel)
            container.bind("<MouseWheel>", _on_wheel)
        else:
            scroll_cv = None
            _on_wheel = None
            content_w = total_list_w
            container = inner_pad

        self._pill_del_bg_refs = []
        for opt in self._options:
            is_selected = (opt.casefold() == str(self._current or "").casefold())
            is_default = (opt.casefold() == "varejo")
            fg_col = _COLORS["label_focus"] if is_selected else _COLORS["input_fg"]
            font_w = "bold" if is_selected else "normal"

            row = tk.Frame(container, bg=_COLORS["card_bg"], height=self._item_h, cursor="hand2")
            row.pack(fill="x")
            row.pack_propagate(False)

            lbl = tk.Label(
                row,
                text=opt,
                font=_get_font(11, font_w),
                fg=fg_col,
                bg=_COLORS["card_bg"],
                anchor="w",
                padx=14,
            )
            lbl.pack(side="left", fill="both", expand=True)

            del_cv = None
            if not is_default:
                del_cv = tk.Canvas(row, width=28, height=28, bg=_COLORS["card_bg"], bd=0, highlightthickness=0, cursor="hand2")
                del_cv.pack(side="right", padx=(0, 8), pady=4)
                pill_del = _make_pill_box_photo(26, 26, 6, (254, 226, 226, 255), master=self)
                self._pill_del_bg_refs.append(pill_del)
                del_bg_id = del_cv.create_image(14, 14, image=pill_del, state="hidden")
                del_ico_id = del_cv.create_image(14, 14, image=self._ico_trash_idle)

                def _bind_del(dc, bg_id, ico_id, r_frame, l_lbl, val):
                    def _d_enter(_):
                        dc.configure(bg=_COLORS["hover_row"])
                        r_frame.configure(bg=_COLORS["hover_row"])
                        l_lbl.configure(bg=_COLORS["hover_row"])
                        dc.itemconfigure(bg_id, state="normal")
                        dc.itemconfigure(ico_id, image=self._ico_trash_hover)

                    def _d_leave(_):
                        dc.itemconfigure(bg_id, state="hidden")
                        dc.itemconfigure(ico_id, image=self._ico_trash_idle)

                    def _d_click(_):
                        self._handle_delete(val)
                        return "break"

                    dc.bind("<Enter>", _d_enter)
                    dc.bind("<Leave>", _d_leave)
                    dc.bind("<Button-1>", _d_click)

                _bind_del(del_cv, del_bg_id, del_ico_id, row, lbl, opt)
            else:
                tag_lbl = tk.Label(
                    row,
                    text="Padrão",
                    font=_get_font(8.5, "bold"),
                    fg="#64748B",
                    bg=_COLORS["card_bg"],
                    padx=10,
                )
                tag_lbl.pack(side="right", padx=(0, 6))
                if _on_wheel is not None:
                    tag_lbl.bind("<MouseWheel>", _on_wheel)

            if _on_wheel is not None:
                row.bind("<MouseWheel>", _on_wheel)
                lbl.bind("<MouseWheel>", _on_wheel)
                if del_cv is not None:
                    del_cv.bind("<MouseWheel>", _on_wheel)

            def _bind_row(r_frame, l_lbl, d_cv, val):
                def _enter(_):
                    r_frame.configure(bg=_COLORS["hover_row"])
                    l_lbl.configure(bg=_COLORS["hover_row"])
                    if d_cv is not None:
                        d_cv.configure(bg=_COLORS["hover_row"])

                def _leave(_):
                    r_frame.configure(bg=_COLORS["card_bg"])
                    l_lbl.configure(bg=_COLORS["card_bg"])
                    if d_cv is not None:
                        d_cv.configure(bg=_COLORS["card_bg"])

                def _click(_):
                    self._choose(val)

                return _enter, _leave, _click

            r_enter, r_leave, r_clk = _bind_row(row, lbl, del_cv, opt)
            for w in (row, lbl):
                w.bind("<Enter>", r_enter)
                w.bind("<Leave>", r_leave)
                w.bind("<Button-1>", r_clk)

        self._apply_geometry()

        if needs_scroll:
            container.update_idletasks()
            scroll_cv.configure(scrollregion=(0, 0, content_w, len(self._options) * self._item_h))
            cur_cf = str(self._current or "").casefold()
            cur_idx = next((i for i, o in enumerate(self._options) if o.casefold() == cur_cf), -1)
            if cur_idx >= self._max_visible:
                max_top = max(1, len(self._options) - self._max_visible)
                scroll_cv.yview_moveto(min(1.0, (cur_idx - self._max_visible + 1) / max_top))

    def _on_global_click(self, e):
        try:
            if not self.winfo_exists():
                return
            x, y = e.x_root, e.y_root
            px, py = self.winfo_rootx(), self.winfo_rooty()
            pw, ph = self.winfo_width(), self.winfo_height()
            if px <= x <= px + pw and py <= y <= py + ph:
                return
            self._close()
        except Exception:
            self._close()

    def _choose(self, val: str):
        if self._on_select:
            self._on_select(val)
        self._close()

    def _close(self):
        if getattr(self, "_closed", False):
            return
        self._closed = True
        if self._msg_after_id is not None:
            try:
                self.after_cancel(self._msg_after_id)
            except Exception:
                pass
        try:
            if getattr(self, "_bind_id", None) and self._top_win and self._top_win.winfo_exists():
                self._top_win.unbind("<Button-1>", self._bind_id)
                self._bind_id = None
        except Exception:
            pass
        if self._dropdown:
            self._dropdown._on_popup_closed()
        try:
            self.destroy()
        except Exception:
            pass


class CategoriaDropdown(MaterialDropdown):
    """Dropdown de Categoria do cliente com popup para selecionar, criar e excluir categorias."""

    def __init__(self, parent, label: str = "Categoria", default: str = "Varejo", on_change=None, **kw):
        cats = get_cliente_categorias(force_reload=True)
        super().__init__(parent, label=label, options=cats, default=default, on_change=on_change, **kw)

    def set_options(self, options: list[str]):
        self.options = list(options) if options else ["Varejo"]

    def _toggle_popup(self, _=None):
        if self._popup and self._popup.winfo_exists():
            self._popup._close()
            return

        self.options = get_cliente_categorias(force_reload=True)
        self._set_active(True)

        self._popup = _CategoriaPopup(
            parent_dropdown=self,
            options=self.options,
            current=self.var.get(),
            on_select=self._select,
            max_visible=6,
        )


# ─────────────────────────────────────────────────────────────────────────────
# Popup Calendário Interativo (Data de Nascimento)
# ─────────────────────────────────────────────────────────────────────────────

def _make_cal_chevron_icon(direction: str = "left", size=(8, 12), color_rgba=(51, 65, 85, 255), master=None):
    """Cria ícone vetorial nítido (8x supersampled) de chevron simples ou duplo."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.6 * scale)))
    if direction in ("left", "right"):
        if direction == "left":
            pts = [(w * 0.68, h * 0.16), (w * 0.28, h * 0.50), (w * 0.68, h * 0.84)]
        else:
            pts = [(w * 0.32, h * 0.16), (w * 0.72, h * 0.50), (w * 0.32, h * 0.84)]
        d.line(pts, fill=color_rgba, width=lw, joint="curve")
    else:
        # Duplo « ou »
        offs = (-0.16, 0.18)
        for ox in offs:
            if direction == "dleft":
                pts = [(w * (0.58 + ox), h * 0.20), (w * (0.32 + ox), h * 0.50), (w * (0.58 + ox), h * 0.80)]
            else:
                pts = [(w * (0.42 + ox), h * 0.20), (w * (0.68 + ox), h * 0.50), (w * (0.42 + ox), h * 0.80)]
            d.line(pts, fill=color_rgba, width=lw, joint="curve")
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


class _CalendarPopup(tk.Toplevel):
    """
    Popup calendário flutuante moderno para Data de Nascimento:
    - Cartão branco sem borda dura com sombra difusa 360° e cantos arredondados
    - Cabeçalho limpo com pílulas clicáveis de Mês ▾ e Ano ▾ para salto rápido de nascimento
    - Grade de dias com pílulas arredondadas, destaque de Hoje / Selecionado e hover suave
    - Seletor rápido de Meses (4x3) e Anos (4x3 com rolagem do mouse por década)
    - Rodapé discreto com botões Limpar e Hoje
    """

    MONTHS_PT = [
        "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
        "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
    ]
    MONTHS_SHORT_PT = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    DAYS_PT = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"]

    def __init__(self, parent_field, current_date_str: str, on_select):
        top_win = parent_field.winfo_toplevel()
        super().__init__(top_win)
        self.withdraw()
        self.overrideredirect(True)
        self.configure(bg="#FFFFFF")
        _set_win32_owner(self, top_win)
        self._sh_mgr = _LayeredPopupShadow(self, top_win)

        self._field = parent_field
        self._top_win = top_win
        self._on_select = on_select
        self._today = date.today()

        parsed_date = None
        if current_date_str:
            for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
                try:
                    parsed_date = datetime.strptime(current_date_str.strip(), fmt).date()
                    break
                except Exception:
                    pass

        init_date = parsed_date or self._today
        self._year = init_date.year
        self._month = init_date.month
        self._selected = parsed_date
        self._view_mode = "days"  # "days" | "months" | "years"
        self._hover_key = None
        self._hit_regions = []
        self._pill_cache = {}
        self._bind_id = None

        self._card_w = 290
        self._card_h = 330
        self._pad_x = 0
        self._pad_top = 0
        self._pad_bot = 0
        cw = self._card_w
        ch = self._card_h

        parent_field.update_idletasks()
        rx = parent_field.winfo_rootx()
        ry = parent_field.winfo_rooty() + parent_field.winfo_height() + 4
        sw_s = self.winfo_screenwidth()
        sh_s = self.winfo_screenheight()

        win_x = rx
        if win_x + cw > sw_s - 10:
            win_x = max(8, rx + parent_field.winfo_width() - self._card_w)
        win_y = ry
        if win_y + ch > sh_s - 12:
            alt_y = parent_field.winfo_rooty() - self._card_h - 4
            if alt_y >= 8:
                win_y = alt_y

        self.geometry(f"{cw}x{ch}+{win_x}+{win_y}")

        self._shadow_img = _make_pill_box_photo(
            self._card_w, self._card_h, 10, (255, 255, 255, 255), (203, 213, 225, 255), 1.0, master=self
        )

        self._ico_prev = _make_cal_chevron_icon("left", (8, 12), (71, 85, 105, 255), master=self)
        self._ico_next = _make_cal_chevron_icon("right", (8, 12), (71, 85, 105, 255), master=self)
        self._ico_dprev = _make_cal_chevron_icon("dleft", (12, 12), (71, 85, 105, 255), master=self)
        self._ico_dnext = _make_cal_chevron_icon("dright", (12, 12), (71, 85, 105, 255), master=self)
        self._ico_caret = _make_dropdown_caret_icon("down", "#475569", size=(8, 4), master=self)
        self._ico_caret_blue = _make_dropdown_caret_icon("down", "#1976D2", size=(8, 4), master=self)

        self._cv = tk.Canvas(self, width=cw, height=ch, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._cv.pack(fill="both", expand=True)
        self._cv.bind("<Motion>", self._on_motion)
        self._cv.bind("<Leave>", self._on_leave)
        self._cv.bind("<Button-1>", self._on_click)
        self._cv.bind("<MouseWheel>", self._on_wheel)

        self._render()

        self.update_idletasks()
        _set_win32_owner(self, top_win)
        _clip_popup_rounded(self, self._card_w, self._card_h, radius=10)
        self._sh_mgr.update(win_x, win_y, self._card_w, self._card_h, radius=10)
        self.deiconify()
        try:
            self.lift(self._sh_mgr._sh_win if self._sh_mgr._sh_win is not None else top_win)
        except Exception:
            pass
        self.bind("<Escape>", lambda _: self._close())
        self._bind_id = None

        def _attach_click_outside():
            try:
                if self.winfo_exists() and not getattr(self, "_closed", False) and top_win.winfo_exists():
                    self._bind_id = top_win.bind("<Button-1>", self._on_global_click, add="+")
            except Exception:
                pass

        self.after_idle(_attach_click_outside)
        self.focus_set()

    def _get_pill(self, key, w: int, h: int, r: int, fill_rgba, border_rgba=None):
        img = self._pill_cache.get(key)
        if img is None:
            img = _make_pill_box_photo(w, h, r, fill_rgba, border_rgba, 1.0, master=self)
            self._pill_cache[key] = img
        return img

    def _render(self):
        cv = self._cv
        cv.delete("all")
        self._hit_regions = []
        cv.create_image(0, 0, anchor="nw", image=self._shadow_img)

        ox = self._pad_x
        oy = self._pad_top
        w = self._card_w
        h = self._card_h

        if self._view_mode == "days":
            self._render_days(cv, ox, oy, w, h)
        elif self._view_mode == "months":
            self._render_months(cv, ox, oy, w, h)
        else:
            self._render_years(cv, ox, oy, w, h)

    def _draw_footer(self, cv, ox: int, oy: int, w: int, h: int):
        fy_top = oy + h - 42
        cv.create_line(ox + 12, fy_top, ox + w - 12, fy_top, fill="#E2E8F0", width=1)
        cy = fy_top + 21

        # Botão Limpar
        k_clr = ("action", "clear")
        bw_c, bh = 68, 28
        cx_c = ox + 14 + bw_c / 2.0
        if self._hover_key == k_clr:
            img = self._get_pill(("f_clr_h", bw_c, bh), bw_c, bh, 7, (241, 245, 249, 255))
            cv.create_image(cx_c, cy, image=img, anchor="center")
        cv.create_text(
            cx_c, cy - 0.5, text="Limpar",
            font=_get_font(9.5, "bold"),
            fill="#334155" if self._hover_key == k_clr else "#64748B",
            anchor="center",
        )
        self._hit_regions.append((cx_c - bw_c / 2, cy - bh / 2, cx_c + bw_c / 2, cy + bh / 2, k_clr))

        # Botão Hoje
        k_td = ("action", "today")
        bw_t = 62
        cx_t = ox + w - 14 - bw_t / 2.0
        if self._hover_key == k_td:
            img = self._get_pill(("f_td_h", bw_t, bh), bw_t, bh, 7, (239, 246, 255, 255))
            cv.create_image(cx_t, cy, image=img, anchor="center")
        cv.create_text(
            cx_t, cy - 0.5, text="Hoje",
            font=_get_font(9.5, "bold"),
            fill="#1565C0" if self._hover_key == k_td else "#1976D2",
            anchor="center",
        )
        self._hit_regions.append((cx_t - bw_t / 2, cy - bh / 2, cx_t + bw_t / 2, cy + bh / 2, k_td))

    def _render_days(self, cv, ox: int, oy: int, w: int, h: int):
        # Header branco moderno (48px)
        hy = oy + 25
        # Seta Mês Anterior
        k_pm = ("nav", "prev_m")
        if self._hover_key == k_pm:
            img = self._get_pill(("nav_h", 30, 30), 30, 30, 8, (241, 245, 249, 255))
            cv.create_image(ox + 26, hy, image=img, anchor="center")
        cv.create_image(ox + 26, hy, image=self._ico_prev, anchor="center")
        self._hit_regions.append((ox + 11, hy - 15, ox + 41, hy + 15, k_pm))

        # Seta Próximo Mês
        k_nm = ("nav", "next_m")
        if self._hover_key == k_nm:
            img = self._get_pill(("nav_h", 30, 30), 30, 30, 8, (241, 245, 249, 255))
            cv.create_image(ox + w - 26, hy, image=img, anchor="center")
        cv.create_image(ox + w - 26, hy, image=self._ico_next, anchor="center")
        self._hit_regions.append((ox + w - 41, hy - 15, ox + w - 11, hy + 15, k_nm))

        # Duas pílulas clicáveis centradas: [Mês ▾] [Ano ▾]
        m_name = self.MONTHS_PT[self._month - 1]
        y_txt = str(self._year)
        f_pill = _get_font(10.5, "bold")
        fm = tkfont.Font(font=f_pill, root=cv)
        mw_txt = fm.measure(m_name) + 24
        yw_txt = fm.measure(y_txt) + 24
        gap_p = 6
        tot_pw = mw_txt + gap_p + yw_txt
        px_start = ox + (w - tot_pw) / 2.0

        # Pílula Mês
        k_mp = ("mode", "months")
        m_hov = (self._hover_key == k_mp)
        m_bg = (239, 246, 255, 255) if m_hov else (248, 250, 252, 255)
        m_bd = (191, 219, 254, 255) if m_hov else (226, 232, 240, 255)
        m_img = self._get_pill(("mp", mw_txt, 28, m_hov), mw_txt, 28, 7, m_bg, m_bd)
        mx_c = px_start + mw_txt / 2.0
        cv.create_image(mx_c, hy, image=m_img, anchor="center")
        cv.create_text(mx_c - 6, hy - 0.5, text=m_name, font=f_pill, fill="#1976D2" if m_hov else "#0F172A", anchor="center")
        cv.create_image(px_start + mw_txt - 11, hy, image=self._ico_caret_blue if m_hov else self._ico_caret, anchor="center")
        self._hit_regions.append((px_start, hy - 14, px_start + mw_txt, hy + 14, k_mp))

        # Pílula Ano
        k_yp = ("mode", "years")
        y_hov = (self._hover_key == k_yp)
        y_bg = (239, 246, 255, 255) if y_hov else (248, 250, 252, 255)
        y_bd = (191, 219, 254, 255) if y_hov else (226, 232, 240, 255)
        y_img = self._get_pill(("yp", yw_txt, 28, y_hov), yw_txt, 28, 7, y_bg, y_bd)
        yx_start = px_start + mw_txt + gap_p
        yx_c = yx_start + yw_txt / 2.0
        cv.create_image(yx_c, hy, image=y_img, anchor="center")
        cv.create_text(yx_c - 6, hy - 0.5, text=y_txt, font=f_pill, fill="#1976D2" if y_hov else "#0F172A", anchor="center")
        cv.create_image(yx_start + yw_txt - 11, hy, image=self._ico_caret_blue if y_hov else self._ico_caret, anchor="center")
        self._hit_regions.append((yx_start, hy - 14, yx_start + yw_txt, hy + 14, k_yp))

        cv.create_line(ox + 12, oy + 50, ox + w - 12, oy + 50, fill="#E2E8F0", width=1)

        # Dias da semana
        pad_grid_x = 12
        grid_w = w - 2 * pad_grid_x
        col_w = grid_w / 7.0
        wy = oy + 66
        f_wk = _get_font(9, "bold")
        for c_idx, d_lbl in enumerate(self.DAYS_PT):
            xc = ox + pad_grid_x + c_idx * col_w + col_w / 2.0
            cv.create_text(xc, wy, text=d_lbl, font=f_wk, fill="#EF4444" if c_idx == 0 else "#64748B", anchor="center")

        # Grade fixa 6x7 (consistente e limpa)
        weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(self._year, self._month)
        if len(weeks) < 6:
            last_d = weeks[-1][-1]
            while len(weeks) < 6:
                nxt = [last_d + timedelta(days=i + 1) for i in range(7)]
                weeks.append(nxt)
                last_d = nxt[-1]

        cell_w, cell_h = 34, 30
        y0_grid = oy + 86
        row_step = 32
        for r_idx, wk in enumerate(weeks[:6]):
            yc = y0_grid + r_idx * row_step + cell_h / 2.0
            for c_idx, d_obj in enumerate(wk):
                xc = ox + pad_grid_x + c_idx * col_w + col_w / 2.0
                in_m = (d_obj.month == self._month and d_obj.year == self._year)
                is_sel = (self._selected == d_obj)
                is_td = (self._today == d_obj)
                k_day = ("day", d_obj)
                is_hov = (self._hover_key == k_day)

                if is_sel:
                    pill = self._get_pill(("d_sel", cell_w, cell_h), cell_w, cell_h, 8, (25, 118, 210, 255))
                    cv.create_image(xc, yc, image=pill, anchor="center")
                    fg_c, fn_c = "#FFFFFF", _get_font(10, "bold")
                elif is_td:
                    pill = self._get_pill(("d_td", cell_w, cell_h, is_hov), cell_w, cell_h, 8, (209, 233, 255, 255) if is_hov else (224, 242, 254, 255))
                    cv.create_image(xc, yc, image=pill, anchor="center")
                    fg_c, fn_c = "#0284C7", _get_font(10, "bold")
                else:
                    if is_hov:
                        pill = self._get_pill(("d_hov", cell_w, cell_h), cell_w, cell_h, 8, (239, 246, 255, 255))
                        cv.create_image(xc, yc, image=pill, anchor="center")
                    if not in_m:
                        fg_c = "#94A3B8" if is_hov else "#CBD5E1"
                    elif c_idx == 0:
                        fg_c = "#DC2626"
                    else:
                        fg_c = "#1976D2" if is_hov else "#1E293B"
                    fn_c = _get_font(10, "bold" if is_hov else "normal")

                cv.create_text(xc, yc - 0.5, text=str(d_obj.day), font=fn_c, fill=fg_c, anchor="center")
                self._hit_regions.append((xc - cell_w / 2, yc - cell_h / 2, xc + cell_w / 2, yc + cell_h / 2, k_day))

        self._draw_footer(cv, ox, oy, w, h)

    def _render_months(self, cv, ox: int, oy: int, w: int, h: int):
        hy = oy + 25
        k_py = ("nav", "prev_y")
        if self._hover_key == k_py:
            img = self._get_pill(("nav_h", 30, 30), 30, 30, 8, (241, 245, 249, 255))
            cv.create_image(ox + 26, hy, image=img, anchor="center")
        cv.create_image(ox + 26, hy, image=self._ico_prev, anchor="center")
        self._hit_regions.append((ox + 11, hy - 15, ox + 41, hy + 15, k_py))

        k_ny = ("nav", "next_y")
        if self._hover_key == k_ny:
            img = self._get_pill(("nav_h", 30, 30), 30, 30, 8, (241, 245, 249, 255))
            cv.create_image(ox + w - 26, hy, image=img, anchor="center")
        cv.create_image(ox + w - 26, hy, image=self._ico_next, anchor="center")
        self._hit_regions.append((ox + w - 41, hy - 15, ox + w - 11, hy + 15, k_ny))

        k_yp = ("mode", "years")
        y_hov = (self._hover_key == k_yp)
        y_img = self._get_pill(("my_p", 82, 28, y_hov), 82, 28, 7, (239, 246, 255, 255) if y_hov else (248, 250, 252, 255), (191, 219, 254, 255) if y_hov else (226, 232, 240, 255))
        cv.create_image(ox + w / 2.0, hy, image=y_img, anchor="center")
        cv.create_text(ox + w / 2.0 - 6, hy - 0.5, text=str(self._year), font=_get_font(11, "bold"), fill="#1976D2" if y_hov else "#0F172A", anchor="center")
        cv.create_image(ox + w / 2.0 + 28, hy, image=self._ico_caret_blue if y_hov else self._ico_caret, anchor="center")
        self._hit_regions.append((ox + w / 2.0 - 41, hy - 14, ox + w / 2.0 + 41, hy + 14, k_yp))

        cv.create_line(ox + 12, oy + 50, ox + w - 12, oy + 50, fill="#E2E8F0", width=1)

        pad_x = 16
        gw = w - 2 * pad_x
        cw_cell = gw / 3.0
        pill_w, pill_h = 74, 38
        y0 = oy + 76
        row_h = 50

        for idx, m_lbl in enumerate(self.MONTHS_SHORT_PT):
            m_num = idx + 1
            r, c = idx // 3, idx % 3
            xc = ox + pad_x + c * cw_cell + cw_cell / 2.0
            yc = y0 + r * row_h + pill_h / 2.0
            is_cur = (m_num == self._month)
            is_td_m = (m_num == self._today.month and self._year == self._today.year)
            k_m = ("pick_month", m_num)
            is_hov = (self._hover_key == k_m)

            if is_cur:
                p = self._get_pill(("m_sel", pill_w, pill_h), pill_w, pill_h, 9, (25, 118, 210, 255))
                cv.create_image(xc, yc, image=p, anchor="center")
                fg_m, fn_m = "#FFFFFF", _get_font(10.5, "bold")
            elif is_td_m:
                p = self._get_pill(("m_td", pill_w, pill_h, is_hov), pill_w, pill_h, 9, (224, 242, 254, 255))
                cv.create_image(xc, yc, image=p, anchor="center")
                fg_m, fn_m = "#0284C7", _get_font(10.5, "bold")
            else:
                if is_hov:
                    p = self._get_pill(("m_hov", pill_w, pill_h), pill_w, pill_h, 9, (239, 246, 255, 255))
                    cv.create_image(xc, yc, image=p, anchor="center")
                fg_m = "#1976D2" if is_hov else "#1E293B"
                fn_m = _get_font(10.5, "bold" if is_hov else "normal")

            cv.create_text(xc, yc - 0.5, text=m_lbl, font=fn_m, fill=fg_m, anchor="center")
            self._hit_regions.append((xc - pill_w / 2, yc - pill_h / 2, xc + pill_w / 2, yc + pill_h / 2, k_m))

        self._draw_footer(cv, ox, oy, w, h)

    def _render_years(self, cv, ox: int, oy: int, w: int, h: int):
        hy = oy + 25
        start_decade = (self._year // 12) * 12
        end_decade = start_decade + 11

        k_pd = ("nav", "prev_dec")
        if self._hover_key == k_pd:
            img = self._get_pill(("nav_h", 30, 30), 30, 30, 8, (241, 245, 249, 255))
            cv.create_image(ox + 26, hy, image=img, anchor="center")
        cv.create_image(ox + 26, hy, image=self._ico_dprev, anchor="center")
        self._hit_regions.append((ox + 11, hy - 15, ox + 41, hy + 15, k_pd))

        k_nd = ("nav", "next_dec")
        if self._hover_key == k_nd:
            img = self._get_pill(("nav_h", 30, 30), 30, 30, 8, (241, 245, 249, 255))
            cv.create_image(ox + w - 26, hy, image=img, anchor="center")
        cv.create_image(ox + w - 26, hy, image=self._ico_dnext, anchor="center")
        self._hit_regions.append((ox + w - 41, hy - 15, ox + w - 11, hy + 15, k_nd))

        k_back = ("mode", "days")
        b_hov = (self._hover_key == k_back)
        cv.create_text(
            ox + w / 2.0, hy - 0.5,
            text=f"{start_decade} – {end_decade}",
            font=_get_font(11, "bold"),
            fill="#1976D2" if b_hov else "#0F172A",
            anchor="center",
        )
        self._hit_regions.append((ox + 56, hy - 15, ox + w - 56, hy + 15, k_back))

        cv.create_line(ox + 12, oy + 50, ox + w - 12, oy + 50, fill="#E2E8F0", width=1)
        cv.create_text(
            ox + w / 2.0, oy + 64,
            text="Selecione o ano ou role o mouse",
            font=_get_font(8.5), fill="#94A3B8", anchor="center",
        )

        pad_x = 16
        gw = w - 2 * pad_x
        cw_cell = gw / 3.0
        pill_w, pill_h = 74, 36
        y0 = oy + 82
        row_h = 48

        for i, y_num in enumerate(range(start_decade, end_decade + 1)):
            r, c = i // 3, i % 3
            xc = ox + pad_x + c * cw_cell + cw_cell / 2.0
            yc = y0 + r * row_h + pill_h / 2.0
            is_cur = (y_num == self._year)
            is_td_y = (y_num == self._today.year)
            k_y = ("pick_year", y_num)
            is_hov = (self._hover_key == k_y)

            if is_cur:
                p = self._get_pill(("y_sel", pill_w, pill_h), pill_w, pill_h, 9, (25, 118, 210, 255))
                cv.create_image(xc, yc, image=p, anchor="center")
                fg_y, fn_y = "#FFFFFF", _get_font(10.5, "bold")
            elif is_td_y:
                p = self._get_pill(("y_td", pill_w, pill_h, is_hov), pill_w, pill_h, 9, (224, 242, 254, 255))
                cv.create_image(xc, yc, image=p, anchor="center")
                fg_y, fn_y = "#0284C7", _get_font(10.5, "bold")
            else:
                if is_hov:
                    p = self._get_pill(("y_hov", pill_w, pill_h), pill_w, pill_h, 9, (239, 246, 255, 255))
                    cv.create_image(xc, yc, image=p, anchor="center")
                fg_y = "#1976D2" if is_hov else "#1E293B"
                fn_y = _get_font(10.5, "bold" if is_hov else "normal")

            cv.create_text(xc, yc - 0.5, text=str(y_num), font=fn_y, fill=fg_y, anchor="center")
            self._hit_regions.append((xc - pill_w / 2, yc - pill_h / 2, xc + pill_w / 2, yc + pill_h / 2, k_y))

        self._draw_footer(cv, ox, oy, w, h)

    def _hit_at(self, x: int, y: int):
        for x1, y1, x2, y2, key in reversed(self._hit_regions):
            if x1 <= x <= x2 and y1 <= y <= y2:
                return key
        return None

    def _on_motion(self, event):
        hit = self._hit_at(event.x, event.y)
        self._cv.configure(cursor="hand2" if hit is not None else "")
        if hit != self._hover_key:
            self._hover_key = hit
            self._render()

    def _on_leave(self, _event=None):
        self._cv.configure(cursor="")
        if self._hover_key is not None:
            self._hover_key = None
            self._render()

    def _on_wheel(self, event):
        step = -1 if event.delta > 0 else 1
        if self._view_mode == "years":
            self._year += step * 12
            self._render()
        elif self._view_mode == "months":
            self._year += step
            self._render()
        else:
            self._shift_month(step)

    def _on_click(self, event):
        hit = self._hit_at(event.x, event.y)
        if hit is None:
            return
        kind, val = hit
        self._hover_key = None
        if kind == "day":
            self._on_select(val.strftime("%d/%m/%Y"))
            self._close()
        elif kind == "nav":
            if val == "prev_m":
                self._shift_month(-1)
            elif val == "next_m":
                self._shift_month(1)
            elif val == "prev_y":
                self._year -= 1
                self._render()
            elif val == "next_y":
                self._year += 1
                self._render()
            elif val == "prev_dec":
                self._year -= 12
                self._render()
            elif val == "next_dec":
                self._year += 12
                self._render()
        elif kind == "mode":
            self._view_mode = "days" if self._view_mode == val else val
            self._render()
        elif kind == "pick_month":
            self._month = val
            self._view_mode = "days"
            self._render()
        elif kind == "pick_year":
            self._year = val
            self._view_mode = "days"
            self._render()
        elif kind == "action":
            if val == "clear":
                self._clear()
            elif val == "today":
                self._select_today()

    def _shift_month(self, delta: int):
        m = self._month + delta
        y = self._year
        if m > 12:
            m = 1
            y += 1
        elif m < 1:
            m = 12
            y -= 1
        self._month, self._year = m, y
        self._render()

    def _on_global_click(self, e):
        try:
            if not self.winfo_exists():
                return
            x, y = e.x_root, e.y_root
            px, py = self.winfo_rootx(), self.winfo_rooty()
            pw, ph = self.winfo_width(), self.winfo_height()
            if px <= x <= px + pw and py <= y <= py + ph:
                return
            self._close()
        except Exception:
            self._close()

    def _select_today(self):
        self._on_select(self._today.strftime("%d/%m/%Y"))
        self._close()

    def _clear(self):
        self._on_select("")
        self._close()

    def _close(self):
        if getattr(self, "_closed", False):
            return
        self._closed = True
        try:
            if getattr(self, "_bind_id", None) and self._top_win and self._top_win.winfo_exists():
                self._top_win.unbind("<Button-1>", self._bind_id)
                self._bind_id = None
        except Exception:
            pass
        if self._field and hasattr(self._field, "_on_popup_closed"):
            try:
                self._field._on_popup_closed()
            except Exception:
                pass
        try:
            self.destroy()
        except Exception:
            pass


class MaterialDateField(_FloatingLabelField):
    """
    Campo estilo Material Design com rótulo flutuante e popup de calendário interativo:
    - Vazio e sem foco: rótulo repousa rente à linha inferior
    - Focado/preenchido ou com calendário aberto: rótulo sobe acima do texto
    - Ícone de calendário à direita
    - Suporte a digitação direta (DD/MM/YYYY) e seleção via calendário
    """

    def __init__(self, parent, label: str, icon_img=None, **kw):
        super().__init__(parent, label=label, **kw)
        self._icon_img = icon_img
        self._popup = None

        self.entry = tk.Entry(
            self,
            font=_get_font(11.5),
            fg=_COLORS["input_fg"],
            bg=_COLORS["card_bg"],
            bd=0,
            relief="flat",
            insertbackground=_COLORS["line_focus"],
        )
        self.entry.place(x=0, y=19, relwidth=1.0, width=-26, height=23)

        if self._icon_img:
            self._ico_id = self.create_image(120, 30, image=self._icon_img, anchor="e")
        else:
            self._ico_id = self.create_text(120, 30, text="📅", font=_get_font(11.5), anchor="e")
        self.bind("<Configure>", lambda e: self.coords(self._ico_id, max(24, e.width - 2), 30), add="+")
        self.tag_bind(self._ico_id, "<Button-1>", self._open_calendar)
        self.tag_bind(self._ico_id, "<Enter>", lambda _: self.configure(cursor="hand2"))
        self.tag_bind(self._ico_id, "<Leave>", lambda _: self.configure(cursor=""))

        self._sync_input_bounds(False)
        self._raise_label_and_line()
        self._bind_label_click()
        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)

    def _sync_input_bounds(self, active: bool):
        if active:
            self.entry.place(x=0, y=19, relwidth=1.0, width=-26, height=23)
        else:
            self.entry.place(x=0, y=self._FIELD_H - 3, width=1, height=1)

    def _has_text(self) -> bool:
        return bool(self.entry.get().strip())

    def _focus_widget(self):
        self._sync_input_bounds(True)
        self.entry.focus_set()

    def _on_focus_in(self, _=None):
        self._focused = True
        self._sync_floating_label(animate=True)

    def _on_focus_out(self, _=None):
        if not self._popup or not self._popup.winfo_exists():
            self._focused = False
            self._sync_floating_label(animate=True)

    def _open_calendar(self, _=None):
        if self._popup and self._popup.winfo_exists():
            self._popup._close()
            return "break"

        self._focused = True
        self._sync_floating_label(animate=True)

        self._popup = _CalendarPopup(
            parent_field=self,
            current_date_str=self.entry.get(),
            on_select=self.set,
        )
        return "break"

    def _on_popup_closed(self):
        try:
            self._popup = None
            self._focused = (self.focus_get() == self.entry)
            self._sync_floating_label(animate=True)
        except Exception:
            pass

    def get(self) -> str:
        return self.entry.get()

    def set(self, val: str):
        self.entry.delete(0, "end")
        if val:
            self.entry.insert(0, str(val))
        self._sync_floating_label(animate=False)

    def focus(self):
        self._focus_widget()


class MaterialTextArea(_FloatingLabelField):
    """Área de observações multiline com rótulo flutuante e indicador de redimensionamento."""

    _FIELD_H = 102

    def __init__(self, parent, label: str, height: int = 4, **kw):
        super().__init__(parent, label=label, y_down=64, **kw)

        self.text = tk.Text(
            self,
            font=_get_font(11.5),
            fg=_COLORS["input_fg"],
            bg=_COLORS["card_bg"],
            bd=0,
            relief="flat",
            wrap="word",
            height=height,
            insertbackground=_COLORS["line_focus"],
        )
        self.text.place(x=0, y=18, relwidth=1.0, height=68)

        self._ta_w = 400
        self._grip_id = self.create_text(
            120, self._FIELD_H - 7, text="⋰", font=_get_font(9), fill=_COLORS["arrow_fg"], anchor="e",
        )
        self.bind("<Configure>", self._on_ta_configure, add="+")

        self._update_underline(False)
        self._sync_input_bounds(False)
        self._raise_label_and_line()
        self._bind_label_click()
        self.text.bind("<FocusIn>", self._on_focus_in)
        self.text.bind("<FocusOut>", self._on_focus_out)

    def _sync_input_bounds(self, active: bool):
        if active:
            self.text.place(x=0, y=18, relwidth=1.0, height=68)
        else:
            self.text.place(x=0, y=self._FIELD_H - 10, width=1, height=1)

    def _on_ta_configure(self, event):
        if event.width != self._ta_w and event.width > 24:
            self._ta_w = event.width
            self.coords(self._grip_id, max(20, event.width - 2), self._FIELD_H - 7)
            self._update_underline(self._focused)

    def _update_underline(self, focused: bool):
        h = self._FIELD_H - 7
        x2 = max(20, getattr(self, "_ta_w", 400) - 18)
        if focused:
            self.coords(self._line_id, 0, h - 1, x2, h + 1)
            self.itemconfigure(self._line_id, fill=_COLORS["line_focus"])
        else:
            self.coords(self._line_id, 0, h, x2, h + 1)
            self.itemconfigure(self._line_id, fill=_COLORS["line_idle"])

    def _has_text(self) -> bool:
        return bool(self.text.get("1.0", "end-1c").strip())

    def _focus_widget(self):
        self._sync_input_bounds(True)
        self.text.focus_set()

    def _on_focus_in(self, _=None):
        self._focused = True
        self._sync_floating_label(animate=True)

    def _on_focus_out(self, _=None):
        self._focused = False
        self._sync_floating_label(animate=True)

    def get(self) -> str:
        return self.text.get("1.0", "end-1c").strip()

    def set(self, val: str):
        self.text.delete("1.0", "end")
        if val:
            self.text.insert("1.0", str(val))
        self._sync_floating_label(animate=False)


class _ModernScrollbar(tk.Canvas):
    """Barra de rolagem moderna flutuante desenhada em Canvas (sem trilho cinza duro)."""

    def __init__(self, parent, command=None, bg="#F6F4ED", width=14):
        super().__init__(parent, width=width, bg=bg, bd=0, highlightthickness=0, cursor="")
        self._cmd = command
        self._bar_w = width
        self._lo = 0.0
        self._hi = 1.0
        self._hover = False
        self._dragging = False
        self._drag_y = 0
        self._drag_lo = 0.0
        self.bind("<Configure>", lambda _: self._redraw())
        self.bind("<Enter>", lambda _: self._set_hover(True))
        self.bind("<Leave>", lambda _: self._set_hover(False))
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", lambda _: self._end_drag())

    def configure(self, cnf=None, **kw):
        if "command" in kw:
            self._cmd = kw.pop("command")
        if kw or cnf:
            return super().configure(cnf, **kw) if cnf is not None else super().configure(**kw)

    config = configure

    def set(self, lo, hi):
        self._lo = max(0.0, min(1.0, float(lo)))
        self._hi = max(0.0, min(1.0, float(hi)))
        self._redraw()

    def _set_hover(self, state: bool):
        self._hover = state
        self._redraw()

    def _end_drag(self):
        self._dragging = False
        self._redraw()

    def _on_press(self, event):
        h = max(1, self.winfo_height())
        if (self._hi - self._lo) >= 0.999:
            return
        pad_y = 8
        usable = max(1, h - 2 * pad_y)
        self._dragging = True
        self._drag_y = event.y
        self._drag_lo = self._lo
        y1 = pad_y + self._lo * usable
        y2 = pad_y + self._hi * usable
        if event.y < y1 or event.y > y2:
            span = self._hi - self._lo
            new_lo = max(0.0, min(1.0 - span, (event.y - pad_y) / usable - span / 2.0))
            self._drag_lo = new_lo
            if self._cmd:
                self._cmd("moveto", new_lo)
        self._redraw()

    def _on_drag(self, event):
        if not self._dragging or not self._cmd:
            return
        h = max(1, self.winfo_height())
        pad_y = 8
        usable = max(1, h - 2 * pad_y)
        span = self._hi - self._lo
        delta = (event.y - self._drag_y) / usable
        new_lo = max(0.0, min(1.0 - span, self._drag_lo + delta))
        self._cmd("moveto", new_lo)

    def _redraw(self):
        self.delete("all")
        h = self.winfo_height()
        scrollable = (self._hi - self._lo) < 0.999 and h >= 24
        self.configure(cursor="hand2" if scrollable else "")
        if not scrollable:
            return

        pad_y = 8
        ty1 = pad_y
        ty2 = h - pad_y
        usable = max(1, ty2 - ty1)
        cx = self._bar_w // 2

        active = self._hover or self._dragging
        if active:
            self.create_line(cx, ty1 + 3, cx, ty2 - 3, fill="#E2E8F0", width=6, capstyle="round")

        py1 = int(round(ty1 + self._lo * usable))
        py2 = max(py1 + 32, int(round(ty1 + self._hi * usable)))
        if py2 > ty2:
            py1 = max(ty1, ty2 - (py2 - py1))
            py2 = ty2

        thumb_col = "#64748B" if self._dragging else ("#94A3B8" if self._hover else "#CBD5E1")
        thumb_w = 7 if active else 6
        self.create_line(cx, py1 + 3, cx, py2 - 3, fill=thumb_col, width=thumb_w, capstyle="round")


# ─────────────────────────────────────────────────────────────────────────────
# Página Principal: Cadastrar / Editar Cliente
# ─────────────────────────────────────────────────────────────────────────────

class ClienteCadastroPage(tk.Frame):
    """
    Tela de Cadastro e Edição de Cliente:
    Design 100% fiel à tela ConnectPlug.
    """

    def __init__(self, parent, navigate_callback=None, on_cliente_saved=None, on_cliente_deleted=None, **kw):
        kw.pop("fg_color", None)
        kw.pop("corner_radius", None)
        super().__init__(parent, bg=_COLORS["page_bg"], bd=0, highlightthickness=0, **kw)
        self._nav = navigate_callback or (lambda _: None)
        self._on_saved = on_cliente_saved or (lambda *a, **k: None)
        self._on_deleted = on_cliente_deleted or (lambda *a, **k: None)
        self._cliente_id = None  # None = Novo, int = Editando
        self._cliente_ativo = True
        self._can_delete_cliente = False
        self._active_modal = None
        self._active_scrim = None
        self._card_layouts = []  # Lista para sync instantâneo no resize
        self._scroll_state = {"w": 0, "sr": (0, 0), "sr_job": None}

        self._load_assets()
        self._build_topbar()
        self._build_form()
        self.refresh_shortcuts()
        try:
            from data.atalhos_db import register_listener
            register_listener(self.refresh_shortcuts)
        except Exception:
            pass

    def _load_assets(self):
        cal_path = os.path.join(ICONS_DIR, "modal_calendar.png")
        self._ico_calendar = None
        if os.path.exists(cal_path):
            try:
                im = Image.open(cal_path).convert("RGBA")
                self._ico_calendar = ImageTk.PhotoImage(im, master=self)
            except Exception:
                pass
        chev_path = os.path.join(ICONS_DIR, "icon_blue_chevron.png")
        self._ico_chevron = None
        if os.path.exists(chev_path):
            try:
                im = Image.open(chev_path).convert("RGBA")
                self._ico_chevron = ImageTk.PhotoImage(im, master=self)
            except Exception:
                pass

    def _build_topbar(self):
        """Barra superior padrão (58px, #FFFFFF) com Voltar, Título e Ações."""
        h_bg = HEADER_STYLE["bg"]
        self.topbar = tk.Frame(self, bg=h_bg, height=HEADER_STYLE["height"], bd=0)
        self.topbar.pack(fill="x", side="top")
        self.topbar.pack_propagate(False)

        # Borda inferior padrão
        tk.Frame(self, bg=HEADER_STYLE["divider"], height=1).pack(fill="x", side="top")

        # ── Direita primeiro para nunca sobrepor/cortar em larguras menores ────
        right_box = tk.Frame(self.topbar, bg=h_bg)
        right_box.pack(side="right", fill="y", padx=(8, 20))

        # Botão SALVAR (F2) — estilo texto neutro alinhado na barra
        btn_salvar_box = tk.Frame(right_box, bg=h_bg, cursor="hand2", height=36)
        btn_salvar_box.pack(side="left", padx=(0, 10), pady=11)

        self._lbl_salvar = tk.Label(
            btn_salvar_box,
            text="SALVAR (F2)",
            font=get_header_font(10.5, "bold"),
            fg="#475569",
            bg=h_bg,
            padx=12,
            pady=6,
            bd=0,
        )
        self._lbl_salvar.pack(fill="both", expand=True)

        def _s_enter(_=None):
            btn_salvar_box.configure(bg=HEADER_STYLE["back_hover"])
            self._lbl_salvar.configure(bg=HEADER_STYLE["back_hover"], fg=HEADER_STYLE["title_fg"])

        def _s_leave(_=None):
            btn_salvar_box.configure(bg=h_bg)
            self._lbl_salvar.configure(bg=h_bg, fg="#475569")

        for w in (btn_salvar_box, self._lbl_salvar):
            w.bind("<Enter>", _s_enter)
            w.bind("<Leave>", _s_leave)
            w.bind("<Button-1>", lambda _: self._handle_salvar())

        # Botão SALVAR E SELECIONAR (F3) — verde sólido arredondado nítido
        self.btn_salvar_sel = _RoundedActionButton(
            right_box,
            text="SALVAR E SELECIONAR (F3)",
            command=self._handle_salvar_e_selecionar,
            bg_normal="#4CAF50",
            bg_hover="#43A047",
            fg="#FFFFFF",
            parent_bg=h_bg,
            height=36,
            radius=5,
            pad_x=16,
            font=get_header_font(10.5, "bold"),
        )
        self.btn_salvar_sel.pack(side="left", pady=11)

        # ── Esquerda: < VOLTAR (SHIFT + ESC) padrão + Título ───────────────────
        self.btn_voltar = StandardBackButton(self.topbar, command=self._handle_voltar)
        self.btn_voltar.pack(side="left", fill="y")

        self.lbl_page_title = tk.Label(
            self.topbar,
            text="Cadastrar cliente",
            font=get_header_font(15, "bold"),
            fg=HEADER_STYLE["title_fg"],
            bg=h_bg,
            bd=0,
        )
        self.lbl_page_title.pack(side="left", padx=(16, 0))

    def _build_form(self):
        """Estrutura o formulário em 2 colunas com scroll nativo rápido e cards flutuantes."""
        scroll_wrap = tk.Frame(self, bg=_COLORS["page_bg"], bd=0)
        scroll_wrap.pack(fill="both", expand=True)

        self._scroll_vbar = _ModernScrollbar(scroll_wrap, bg=_COLORS["page_bg"], width=14)
        self._scroll_vbar.pack(side="right", fill="y", padx=(0, 2))

        self._scroll_canvas = tk.Canvas(
            scroll_wrap,
            bg=_COLORS["page_bg"],
            bd=0,
            highlightthickness=0,
            yscrollcommand=self._scroll_vbar.set,
        )
        self._scroll_canvas.pack(side="left", fill="both", expand=True)
        self._scroll_vbar.configure(command=self._scroll_canvas.yview)

        self.scroll = tk.Frame(self._scroll_canvas, bg=_COLORS["page_bg"], bd=0)
        self._scroll_win_id = self._scroll_canvas.create_window((0, 0), window=self.scroll, anchor="nw")

        scroll_state = self._scroll_state

        def _on_canvas_conf(e):
            if e.width > 40 and abs(e.width - scroll_state["w"]) >= 2:
                scroll_state["w"] = e.width
                self._scroll_canvas.itemconfig(self._scroll_win_id, width=e.width)

        def _apply_sr():
            scroll_state["sr_job"] = None
            if not self._scroll_canvas.winfo_exists():
                return
            bb = self._scroll_canvas.bbox("all")
            if bb:
                sr = (bb[2], bb[3])
                if sr != scroll_state["sr"]:
                    scroll_state["sr"] = sr
                    self._scroll_canvas.configure(scrollregion=bb)

        def _on_inner_conf(_=None):
            if scroll_state["sr_job"] is not None:
                try:
                    self._scroll_canvas.after_cancel(scroll_state["sr_job"])
                except Exception:
                    pass
            scroll_state["sr_job"] = self._scroll_canvas.after(20, _apply_sr)

        self._scroll_canvas.bind("<Configure>", _on_canvas_conf)
        self.scroll.bind("<Configure>", _on_inner_conf)

        def _on_mousewheel(e):
            if not self.winfo_viewable():
                return
            try:
                lo, hi = self._scroll_canvas.yview()
                if lo <= 0.0 and hi >= 1.0:
                    return
                self._scroll_canvas.yview_scroll(-1 * (e.delta // 120), "units")
            except Exception:
                pass

        self._scroll_canvas.bind("<MouseWheel>", _on_mousewheel)
        self.scroll.bind("<MouseWheel>", _on_mousewheel)
        self._scroll_vbar.bind("<MouseWheel>", _on_mousewheel)
        self._on_form_mousewheel = _on_mousewheel

        content = tk.Frame(self.scroll, bg=_COLORS["page_bg"])
        content.pack(fill="both", expand=True, padx=10, pady=12)

        content.grid_columnconfigure(0, weight=45, uniform="form_cols")
        content.grid_columnconfigure(1, weight=55, uniform="form_cols")

        # ═════════════════════════════════════════════════════════════════════
        # COLUNA 1 (Esquerda): Dados pessoais e Telefones
        # ═════════════════════════════════════════════════════════════════════
        col_left = tk.Frame(content, bg=_COLORS["page_bg"])
        col_left.grid(row=0, column=0, sticky="nsew", padx=(0, 2))
        self._col_left = col_left

        # ── Card 1: Dados pessoais ────────────────────────────────────────────
        card_dados = self._create_card(col_left, "Dados pessoais")

        self.f_nome = MaterialEntry(card_dados, label="Nome")
        self.f_nome.pack(fill="x", pady=(8, 12))

        self.f_tipo = MaterialDropdown(
            card_dados, label="Tipo de cliente",
            options=["Física", "Jurídica"], default="Física",
            on_change=self._on_tipo_change,
        )
        self.f_tipo.pack(fill="x", pady=(0, 12))

        # Linha: CPF e Data de nascimento
        row_cpf_dt = tk.Frame(card_dados, bg="#FFFFFF")
        row_cpf_dt.pack(fill="x", pady=(0, 12))
        row_cpf_dt.grid_columnconfigure(0, weight=1, uniform="cpf_dt_cols")
        row_cpf_dt.grid_columnconfigure(1, weight=1, uniform="cpf_dt_cols")

        self.f_cpf = MaterialEntry(row_cpf_dt, label="CPF")
        self.f_cpf.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.f_nasc = MaterialDateField(
            row_cpf_dt, label="Data de nascimento",
            icon_img=self._ico_calendar,
        )
        self.f_nasc.grid(row=0, column=1, sticky="ew", padx=(8, 0))

        self.f_identificador = MaterialEntry(card_dados, label="Identificador")
        self.f_identificador.pack(fill="x", pady=(0, 12))

        self.f_email = MaterialEntry(card_dados, label="E-mail")
        self.f_email.pack(fill="x", pady=(0, 12))

        self.f_id_estrangeiro = MaterialEntry(card_dados, label="Identificador estrangeiro")
        self.f_id_estrangeiro.pack(fill="x", pady=(0, 12))

        self.f_genero = MaterialDropdown(
            card_dados, label="Gênero",
            options=["Não informado", "Masculino", "Feminino", "Outro"],
            default="Não informado",
        )
        self.f_genero.pack(fill="x", pady=(0, 6))

        # ── Card 2: Telefones ─────────────────────────────────────────────────
        card_tel = self._create_card(col_left, "Telefones")

        row_tel = tk.Frame(card_tel, bg="#FFFFFF")
        row_tel.pack(fill="x", pady=(8, 6))
        row_tel.grid_columnconfigure(0, weight=1, uniform="tel_cols")
        row_tel.grid_columnconfigure(1, weight=1, uniform="tel_cols")

        self.f_tel_com = MaterialEntry(row_tel, label="Telefone comercial")
        self.f_tel_com.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.f_tel_cel = MaterialEntry(row_tel, label="Telefone celular")
        self.f_tel_cel.grid(row=0, column=1, sticky="ew", padx=(8, 0))

        # ═════════════════════════════════════════════════════════════════════
        # COLUNA 2 (Direita): Endereço, Categoria e Observações
        # ═════════════════════════════════════════════════════════════════════
        col_right = tk.Frame(content, bg=_COLORS["page_bg"])
        col_right.grid(row=0, column=1, sticky="nsew", padx=(2, 0))

        # ── Card 3: Endereço ──────────────────────────────────────────────────
        card_end = self._create_card(col_right, "Endereço")

        # Linha 1: CEP (22%), Logradouro (53%), Número (25%)
        row_e1 = tk.Frame(card_end, bg="#FFFFFF")
        row_e1.pack(fill="x", pady=(8, 12))
        row_e1.grid_columnconfigure(0, weight=22, uniform="e1_cols")
        row_e1.grid_columnconfigure(1, weight=53, uniform="e1_cols")
        row_e1.grid_columnconfigure(2, weight=25, uniform="e1_cols")

        self.f_cep = MaterialEntry(row_e1, label="CEP")
        self.f_cep.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.f_logradouro = MaterialEntry(row_e1, label="Logradouro")
        self.f_logradouro.grid(row=0, column=1, sticky="ew", padx=(8, 8))

        self.f_numero = MaterialEntry(row_e1, label="Número")
        self.f_numero.grid(row=0, column=2, sticky="ew", padx=(8, 0))

        # Linha 2: Complemento (50%), Bairro (50%)
        row_e2 = tk.Frame(card_end, bg="#FFFFFF")
        row_e2.pack(fill="x", pady=(0, 12))
        row_e2.grid_columnconfigure(0, weight=1, uniform="e2_cols")
        row_e2.grid_columnconfigure(1, weight=1, uniform="e2_cols")

        self.f_complemento = MaterialEntry(row_e2, label="Complemento")
        self.f_complemento.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.f_bairro = MaterialEntry(row_e2, label="Bairro")
        self.f_bairro.grid(row=0, column=1, sticky="ew", padx=(8, 0))

        # Linha 3: Estado (50%), Cidade (50%)
        row_e3 = tk.Frame(card_end, bg="#FFFFFF")
        row_e3.pack(fill="x", pady=(0, 6))
        row_e3.grid_columnconfigure(0, weight=1, uniform="e3_cols")
        row_e3.grid_columnconfigure(1, weight=1, uniform="e3_cols")

        self.f_estado = MaterialDropdown(row_e3, label="Estado", options=ESTADOS_BR, default="São Paulo")
        self.f_estado.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.f_cidade = MaterialEntry(row_e3, label="Cidade")
        self.f_cidade.grid(row=0, column=1, sticky="ew", padx=(8, 0))

        # ── Card 4: Categoria, Crédito e Situação ─────────────────────────────
        card_cat = self._create_card(col_right, "Categoria, Crédito e Situação")

        self.f_categoria = CategoriaDropdown(
            card_cat, label="Categoria",
            default="Varejo",
        )
        self.f_categoria.pack(fill="x", pady=(8, 12))

        row_lim_prazo = tk.Frame(card_cat, bg="#FFFFFF")
        row_lim_prazo.pack(fill="x", pady=(0, 12))
        row_lim_prazo.grid_columnconfigure(0, weight=40, uniform="lim_prz")
        row_lim_prazo.grid_columnconfigure(1, weight=28, uniform="lim_prz")
        row_lim_prazo.grid_columnconfigure(2, weight=32, uniform="lim_prz")

        self.f_limite_credito = MaterialEntry(row_lim_prazo, label="Limite a prazo (R$)")
        self.f_limite_credito.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.f_limite_credito.entry.bind("<FocusOut>", self._on_limite_focus_out, add="+")

        self.f_prazo_atraso = MaterialEntry(row_lim_prazo, label="Prazo da nota (dias)")
        self.f_prazo_atraso.grid(row=0, column=1, sticky="ew", padx=(6, 6))

        self.f_prazo_tipo = MaterialDropdown(
            row_lim_prazo,
            label="Contagem",
            options=["Dias corridos", "Dias úteis"],
            default="Dias corridos",
        )
        self.f_prazo_tipo.grid(row=0, column=2, sticky="ew", padx=(6, 0))

        tk.Frame(card_cat, bg=_COLORS["card_divider"], height=1).pack(fill="x", pady=(2, 12))

        status_row = tk.Frame(card_cat, bg="#FFFFFF")
        status_row.pack(fill="x", pady=(0, 4))

        status_ctrl = tk.Frame(status_row, bg="#FFFFFF")
        status_ctrl.pack(side="right", padx=(10, 0))

        self._btn_toggle_ativo = tk.Canvas(
            status_ctrl, width=142, height=32, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2"
        )
        self._btn_toggle_ativo.pack(side="right")
        self._btn_toggle_ativo.bind("<Button-1>", lambda _: self._toggle_ativo_state())

        self._switch_cv = tk.Canvas(
            status_ctrl, width=46, height=26, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2"
        )
        self._switch_cv.pack(side="right", padx=(0, 10))
        self._switch_cv.bind("<Button-1>", lambda _: self._toggle_ativo_state())

        status_txt = tk.Frame(status_row, bg="#FFFFFF")
        status_txt.pack(side="left", fill="x", expand=True)
        tk.Label(
            status_txt,
            text="Situação do cadastro",
            font=_get_font(10.5, "bold"),
            fg=_COLORS["title_fg"],
            bg="#FFFFFF",
            anchor="w",
        ).pack(anchor="w")
        status_desc = tk.Label(
            status_txt,
            text="Clientes desativados não aparecem na seleção de vendas do PDV",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
            anchor="w",
            justify="left",
        )
        status_desc.pack(anchor="w", pady=(2, 0), fill="x")
        _last_wrap = [0]

        def _wrap_status_desc(e):
            nw = max(120, e.width - 4)
            if abs(nw - _last_wrap[0]) >= 4:
                _last_wrap[0] = nw
                status_desc.configure(wraplength=nw)

        status_txt.bind("<Configure>", _wrap_status_desc)

        self._set_ativo_state(True)

        # Linha discreta de exclusão (visível apenas na edição de clientes cadastrados)
        self._del_row = tk.Frame(card_cat, bg="#FFFFFF")
        self._del_sep = tk.Frame(self._del_row, bg="#E2E8F0", height=1)
        self._del_sep.pack(fill="x", pady=(10, 10))
        self._btn_excluir_cli = _RoundedActionButton(
            self._del_row,
            text="Excluir cliente",
            command=self._handle_excluir_cliente,
            bg_normal="#FEF2F2",
            bg_hover="#FEE2E2",
            fg="#DC2626",
            parent_bg="#FFFFFF",
            height=32,
            radius=8,
            pad_x=14,
            font=_get_font(9.5, "bold"),
        )
        self._btn_excluir_cli.pack(side="right", padx=(10, 0))
        tk.Label(
            self._del_row,
            text="Remove este cliente permanentemente do cadastro",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        # ── Card 5: Observações (opcional) ────────────────────────────────────
        card_obs = self._create_card(col_right, "Observações (opcional)")

        self.f_obs = MaterialTextArea(card_obs, label="Observações (opcional)", height=4)
        self.f_obs.pack(fill="both", expand=True, pady=(8, 6))

        def _bind_wheel_recursive(widget):
            if widget is not self.f_obs.text:
                widget.bind("<MouseWheel>", _on_mousewheel, add="+")
            for ch in widget.winfo_children():
                _bind_wheel_recursive(ch)

        _bind_wheel_recursive(content)

    def _create_card(self, parent, title: str) -> tk.Frame:
        """Cria card branco flutuante sem borda com sombra 9-slice rápida e cabeçalho em Canvas."""
        PAD_X, PAD_TOP, PAD_BOT = 8, 4, 10
        INSET = 4
        HDR_H = 42

        card_canvas = tk.Canvas(
            parent,
            bg=_COLORS["page_bg"],
            bd=0,
            highlightthickness=0,
            height=120,
        )
        card_canvas.pack(fill="x", pady=(0, 2))

        slices = _get_shadow_9slice_master(PAD_X, PAD_TOP, PAD_BOT, radius=8, alpha=32, bg_rgb=(246, 244, 237, 255))
        sl, sr, st, sb = slices["sl"], slices["sr"], slices["st"], slices["sb"]
        if not getattr(self, "_shared_card_photos", None):
            self._shared_card_photos = {
                k: ImageTk.PhotoImage(slices[k], master=self)
                for k in ("tl", "tr", "bl", "br", "top_strip", "bot_strip", "left_strip", "right_strip")
            }
        sp = self._shared_card_photos

        # Faixas horizontais/verticais contínuas + cantos + fundo branco + cabeçalho em Canvas
        id_top = card_canvas.create_image(0, 0, image=sp["top_strip"], anchor="nw")
        id_bot = card_canvas.create_image(0, 0, image=sp["bot_strip"], anchor="nw")
        id_left = card_canvas.create_image(0, 0, image=sp["left_strip"], anchor="nw")
        id_right = card_canvas.create_image(0, 0, image=sp["right_strip"], anchor="nw")
        id_tl = card_canvas.create_image(0, 0, image=sp["tl"], anchor="nw")
        id_tr = card_canvas.create_image(0, 0, image=sp["tr"], anchor="nw")
        id_bl = card_canvas.create_image(0, 0, image=sp["bl"], anchor="nw")
        id_br = card_canvas.create_image(0, 0, image=sp["br"], anchor="nw")
        id_center = card_canvas.create_rectangle(0, 0, 1, 1, fill="#FFFFFF", outline="")

        card_canvas.create_text(
            PAD_X + INSET + 14, PAD_TOP + INSET + 20,
            text=title, font=_get_font(12, "bold"),
            fill=_COLORS["title_fg"], anchor="w",
        )
        id_hdiv = card_canvas.create_line(
            PAD_X + INSET + 2, PAD_TOP + INSET + HDR_H,
            600, PAD_TOP + INSET + HDR_H,
            fill=_COLORS["card_divider"], width=1,
        )

        # Corpo com os campos diretamente sobre o canvas (sem wrapper Frame extra)
        body = tk.Frame(card_canvas, bg=_COLORS["card_bg"], padx=14, pady=12)
        win_id = card_canvas.create_window(PAD_X + INSET, PAD_TOP + INSET + HDR_H + 1, anchor="nw", window=body)

        state = {"w": 0, "h": 0, "inner_w": 0, "busy": False}

        def _sync_card_layout(_=None, force_cw: int | None = None):
            if state["busy"] or not card_canvas.winfo_exists() or not body.winfo_exists():
                return
            state["busy"] = True
            try:
                cw = force_cw if (force_cw is not None and force_cw >= 40) else card_canvas.winfo_width()
                if cw < 40:
                    return
                card_w = max(20, cw - 2 * PAD_X)
                inner_w = max(12, card_w - 2 * INSET)
                if inner_w != state["inner_w"]:
                    state["inner_w"] = inner_w
                    card_canvas.itemconfig(win_id, width=inner_w)

                card_h = max(60, HDR_H + 1 + body.winfo_reqheight() + 2 * INSET)
                if card_w == state["w"] and card_h == state["h"]:
                    return
                state["w"] = card_w
                state["h"] = card_h

                total_h = card_h + PAD_TOP + PAD_BOT
                if card_canvas.winfo_height() != total_h:
                    card_canvas.configure(height=total_h)

                w_tot = cw
                h_tot = total_h
                card_canvas.coords(id_top, sl, 0)
                card_canvas.coords(id_bot, sl, h_tot - sb)
                card_canvas.coords(id_left, 0, st)
                card_canvas.coords(id_right, w_tot - sr, st)
                card_canvas.coords(id_tl, 0, 0)
                card_canvas.coords(id_tr, w_tot - sr, 0)
                card_canvas.coords(id_bl, 0, h_tot - sb)
                card_canvas.coords(id_br, w_tot - sr, h_tot - sb)
                card_canvas.coords(id_center, sl, st, w_tot - sr, h_tot - sb)
                card_canvas.coords(
                    id_hdiv,
                    PAD_X + INSET + 2, PAD_TOP + INSET + HDR_H,
                    max(PAD_X + INSET + 10, w_tot - PAD_X - INSET - 2), PAD_TOP + INSET + HDR_H,
                )
            finally:
                state["busy"] = False

        card_canvas.bind("<Configure>", lambda _e: _sync_card_layout())
        body.bind("<Configure>", lambda _e: _sync_card_layout())
        self._card_layouts.append((parent, _sync_card_layout))
        return body

    def force_immediate_responsive_layout(self, w: int = None, h: int = None, fast_only: bool = False):
        """Sincroniza largura do scroll e dos 5 cards em um único passe imediato (<1ms)."""
        try:
            if w and w > 240 and hasattr(self, "_scroll_canvas"):
                sc_w = max(200, int(w) - 16)
                if abs(sc_w - self._scroll_state["w"]) >= 2:
                    self._scroll_state["w"] = sc_w
                    self._scroll_canvas.itemconfig(self._scroll_win_id, width=sc_w)
                    avail = max(300, sc_w - 20)
                    col_w_l = int(avail * 45 / 100) - 2
                    col_w_r = avail - int(avail * 45 / 100) - 2
                    col_left = getattr(self, "_col_left", None)
                    for col_parent, sync_fn in self._card_layouts:
                        sync_fn(force_cw=col_w_l if col_parent is col_left else col_w_r)
            self.update_idletasks()
        except Exception:
            pass

    def _on_tipo_change(self, tipo: str):
        """Alterna rótulo entre CPF e CNPJ dependendo do Tipo de Cliente."""
        if tipo == "Jurídica":
            self.f_cpf.set_label("CNPJ")
        else:
            self.f_cpf.set_label("CPF")

    def _on_limite_focus_out(self, _=None):
        val = _parse_brl_limit(self.f_limite_credito.get())
        if val is not None:
            self.f_limite_credito.set(_format_brl_limit(val))

    def _toggle_ativo_state(self):
        self._set_ativo_state(not getattr(self, "_cliente_ativo", True))

    def _set_ativo_state(self, ativo: bool):
        self._cliente_ativo = bool(ativo)
        if not hasattr(self, "_switch_cv") or not self._switch_cv.winfo_exists():
            return

        # 1. Switch vetorial 4x supersampled (46x26)
        sc = 4
        sw, sh = 46, 26
        im = Image.new("RGBA", (sw * sc, sh * sc), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        track_col = (14, 122, 79, 255) if self._cliente_ativo else (203, 213, 225, 255)
        d.rounded_rectangle([0, 1 * sc, sw * sc - 1, (sh - 1) * sc], radius=12 * sc, fill=track_col)
        kx = (sw - 22) * sc if self._cliente_ativo else 3 * sc
        d.ellipse([kx, 3 * sc, kx + 19 * sc, 22 * sc], fill=(255, 255, 255, 255))
        self._switch_img = ImageTk.PhotoImage(im.resize((sw, sh), Image.Resampling.LANCZOS), master=self._switch_cv)
        self._switch_cv.delete("all")
        self._switch_cv.create_image(0, 0, image=self._switch_img, anchor="nw")

        # 2. Botão pill de ação clara ("Desativar cliente" / "Reativar cliente")
        bw, bh = 142, 32
        bim = Image.new("RGBA", (bw * sc, bh * sc), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bim)
        if self._cliente_ativo:
            fill_c = (254, 226, 226, 255)   # #FEE2E2
            line_c = (248, 113, 113, 255)   # #F87171
            txt_c = "#B91C1C"
            txt_label = "Desativar cliente"
        else:
            fill_c = (227, 246, 236, 255)   # #E3F6EC
            line_c = (14, 122, 79, 255)     # #0E7A4F
            txt_c = "#0B6140"
            txt_label = "Reativar cliente"
        bd.rounded_rectangle([0, 0, bw * sc - 1, bh * sc - 1], radius=8 * sc, fill=line_c)
        bd.rounded_rectangle([int(1.25 * sc), int(1.25 * sc), bw * sc - 1 - int(1.25 * sc), bh * sc - 1 - int(1.25 * sc)], radius=7 * sc, fill=fill_c)
        self._toggle_btn_img = ImageTk.PhotoImage(bim.resize((bw, bh), Image.Resampling.LANCZOS), master=self._btn_toggle_ativo)
        self._btn_toggle_ativo.delete("all")
        self._btn_toggle_ativo.create_image(0, 0, image=self._toggle_btn_img, anchor="nw")
        self._btn_toggle_ativo.create_text(bw // 2, round(bh / 2.0 - 1.5, 1), text=txt_label, font=_get_font(9.5, "bold"), fill=txt_c, anchor="center")

    def _open_calendar_helper(self):
        """Insere data de hoje se o campo estiver vazio como atalho prático."""
        from datetime import date
        if not self.f_nasc.get():
            self.f_nasc.set(date.today().strftime("%d/%m/%Y"))

    def _setup_shortcuts(self):
        """Atalhos da página: F2 = Salvar, F3 = Salvar & Selecionar, Shift+Esc = Voltar, Esc = Voltar.
        Mantido por compatibilidade — os atalhos reais são geridos por main.py via bind_all."""
        pass  # Atalhos agora são capturados globalmente em main.py

    def refresh_shortcuts(self):
        """Atualiza os badges de atalho nos botões da topbar com base nas configurações atuais."""
        try:
            from data.atalhos_db import get_shortcut_display
            sc_salvar = get_shortcut_display("salvar_cliente")
            sc_sel    = get_shortcut_display("salvar_sel_cliente")

            if hasattr(self, "_lbl_salvar"):
                self._lbl_salvar.configure(text=f"SALVAR {sc_salvar}" if sc_salvar else "SALVAR")

            if hasattr(self, "btn_salvar_sel"):
                self.btn_salvar_sel.configure(
                    text=f"SALVAR E SELECIONAR {sc_sel}" if sc_sel else "SALVAR E SELECIONAR"
                )
        except Exception:
            pass

    def _on_f2_pressed(self, e=None):
        if self.winfo_viewable():
            self._handle_salvar()
            return "break"

    def _on_f3_pressed(self, e=None):
        if self.winfo_viewable():
            self._handle_salvar_e_selecionar()
            return "break"

    def _on_shift_esc_pressed(self, e=None):
        if self.winfo_viewable():
            self._handle_voltar()
            return "break"

    def _on_escape_pressed(self, e=None):
        if self.winfo_viewable():
            if self.close_active_popups():
                return "break"
            self._handle_voltar()
            return "break"

    def close_active_popups(self) -> bool:
        """Fecha qualquer popup ativo (calendário ou dropdown). Retorna True se fechou algo."""
        closed = False
        if hasattr(self, "f_nasc") and hasattr(self.f_nasc, "_popup") and self.f_nasc._popup:
            try:
                self.f_nasc._popup.destroy()
                self.f_nasc._popup = None
                closed = True
            except Exception:
                pass
        for dd in ("f_tipo", "f_genero", "f_estado", "f_categoria"):
            widget = getattr(self, dd, None)
            if widget and hasattr(widget, "_popup") and widget._popup:
                try:
                    widget._popup.destroy()
                    widget._popup = None
                    closed = True
                except Exception:
                    pass
        for attr in ("_active_modal", "_active_scrim"):
            w = getattr(self, attr, None)
            setattr(self, attr, None)
            if w is not None:
                try:
                    w.destroy()
                    closed = True
                except Exception:
                    pass
        return closed

    def load_cliente(self, cliente: dict = None):
        """Carrega os dados de um cliente existente para edição ou limpa para novo cadastro."""
        self._saving = False
        if cliente:
            self._cliente_id = cliente.get("id")
            self.lbl_page_title.configure(text="Editar cliente")
            self.f_nome.set(cliente.get("nome", ""))
            self.f_tipo.set(cliente.get("tipo_cliente", "Física"))
            self.f_cpf.set(cliente.get("cpf", ""))
            self.f_nasc.set(cliente.get("data_nascimento", ""))
            self.f_identificador.set(cliente.get("identificador", ""))
            self.f_email.set(cliente.get("email", ""))
            self.f_id_estrangeiro.set(cliente.get("id_estrangeiro", ""))
            self.f_genero.set(cliente.get("genero", "Não informado"))
            self.f_tel_com.set(cliente.get("telefone_comercial", ""))
            self.f_tel_cel.set(cliente.get("telefone_celular", ""))
            self.f_cep.set(cliente.get("cep", ""))
            self.f_logradouro.set(cliente.get("logradouro", ""))
            self.f_numero.set(cliente.get("numero", ""))
            self.f_complemento.set(cliente.get("complemento", ""))
            self.f_bairro.set(cliente.get("bairro", ""))
            est_val = cliente.get("estado", "São Paulo")
            self.f_estado.set(UF_TO_ESTADO.get(est_val, est_val))
            self.f_cidade.set(cliente.get("cidade", ""))
            cli_cat = str(cliente.get("categoria") or "Varejo").strip() or "Varejo"
            cats = get_cliente_categorias(force_reload=True)
            if cli_cat and all(c.casefold() != cli_cat.casefold() for c in cats):
                cats.append(cli_cat)
            self.f_categoria.set_options(cats)
            self.f_categoria.set(cli_cat)
            lim_raw = cliente.get("limite_credito", cliente.get("limite_prazo", 0.0))
            self.f_limite_credito.set(_format_brl_limit(lim_raw))
            try:
                from data.clientes_credito_db import resolve_cliente_prazo_atraso
                p_dias, p_tipo = resolve_cliente_prazo_atraso(cliente)
            except Exception:
                p_dias, p_tipo = 7, "corridos"
            self.f_prazo_atraso.set(str(p_dias))
            self.f_prazo_tipo.set("Dias úteis" if p_tipo == "uteis" else "Dias corridos")
            self._set_ativo_state(bool(cliente.get("ativo", True)))
            self.f_obs.set(cliente.get("observacoes", ""))
            is_default_cli = (self._cliente_id == 4) or (str(cliente.get("nome", "")).strip().upper() == "CONSUMIDOR FINAL - PADRÃO")
            self._can_delete_cliente = (self._cliente_id is not None) and (not is_default_cli)
            if hasattr(self, "_del_row"):
                if self._can_delete_cliente:
                    if not self._del_row.winfo_ismapped():
                        self._del_row.pack(fill="x", pady=(2, 2))
                else:
                    if self._del_row.winfo_ismapped():
                        self._del_row.pack_forget()
        else:
            self._cliente_id = None
            self._can_delete_cliente = False
            if hasattr(self, "_del_row") and self._del_row.winfo_ismapped():
                self._del_row.pack_forget()
            self.lbl_page_title.configure(text="Cadastrar cliente")
            self.f_nome.set("")
            self.f_tipo.set("Física")
            self.f_cpf.set("")
            self.f_nasc.set("")
            self.f_identificador.set("")
            self.f_email.set("")
            self.f_id_estrangeiro.set("")
            self.f_genero.set("Não informado")
            self.f_tel_com.set("")
            self.f_tel_cel.set("")
            self.f_cep.set("")
            self.f_logradouro.set("")
            self.f_numero.set("")
            self.f_complemento.set("")
            self.f_bairro.set("")
            self.f_estado.set("São Paulo")
            self.f_cidade.set("")
            self.f_categoria.set_options(get_cliente_categorias(force_reload=True))
            self.f_categoria.set("Varejo")
            self.f_limite_credito.set("0,00")
            try:
                from data.sistema_config_db import get_complemento_config
                comp_c = get_complemento_config()
                def_d = int(comp_c.get("atraso_padrao_dias") or 7)
                def_t = "Dias úteis" if str(comp_c.get("atraso_padrao_tipo") or "").startswith("ute") else "Dias corridos"
            except Exception:
                def_d, def_t = 7, "Dias corridos"
            self.f_prazo_atraso.set(str(def_d))
            self.f_prazo_tipo.set(def_t)
            self._set_ativo_state(True)
            self.f_obs.set("")

        if hasattr(self, "_scroll_canvas") and self._scroll_canvas.winfo_exists():
            self._scroll_canvas.yview_moveto(0.0)
        self.after(20, lambda: self.f_nome.focus())

    def _collect_data(self) -> dict | None:
        nome = self.f_nome.get().strip()
        if not nome:
            self._show_toast("Por favor, preencha o Nome do cliente.", is_error=True)
            self.f_nome.focus()
            return None

        lim_val = _parse_brl_limit(self.f_limite_credito.get())
        if lim_val is None:
            self._show_toast("Informe um limite de compras a prazo válido (ex: 500,00).", is_error=True)
            self.f_limite_credito.focus()
            return None

        prazo_raw = str(self.f_prazo_atraso.get() or "").strip()
        if not prazo_raw:
            prazo_dias = 7
        else:
            try:
                prazo_dias = int(prazo_raw)
            except Exception:
                prazo_dias = 0
            if prazo_dias < 1 or prazo_dias > 365:
                self._show_toast("Informe um prazo de atraso da nota válido (entre 1 e 365 dias).", is_error=True)
                self.f_prazo_atraso.focus()
                return None
        prazo_tipo = "uteis" if "úte" in str(self.f_prazo_tipo.get() or "").lower() or "ute" in str(self.f_prazo_tipo.get() or "").lower() else "corridos"

        return {
            "id": self._cliente_id,
            "nome": nome.upper(),
            "tipo_cliente": self.f_tipo.get(),
            "cpf": self.f_cpf.get().strip(),
            "data_nascimento": self.f_nasc.get().strip(),
            "identificador": self.f_identificador.get().strip(),
            "email": self.f_email.get().strip(),
            "id_estrangeiro": self.f_id_estrangeiro.get().strip(),
            "genero": self.f_genero.get(),
            "telefone_comercial": self.f_tel_com.get().strip(),
            "telefone_celular": self.f_tel_cel.get().strip(),
            "cep": self.f_cep.get().strip(),
            "logradouro": self.f_logradouro.get().strip(),
            "numero": self.f_numero.get().strip(),
            "complemento": self.f_complemento.get().strip(),
            "bairro": self.f_bairro.get().strip(),
            "estado": self.f_estado.get(),
            "cidade": self.f_cidade.get().strip(),
            "categoria": self.f_categoria.get(),
            "limite_credito": lim_val,
            "prazo_atraso_dias": prazo_dias,
            "prazo_atraso_tipo": prazo_tipo,
            "ativo": bool(getattr(self, "_cliente_ativo", True)),
            "observacoes": self.f_obs.get(),
            "editavel": True,
        }

    def _handle_salvar(self):
        """Ação F2: Salva o cliente e retorna à tela anterior com notificação."""
        if getattr(self, "_saving", False):
            return "break"
        data = self._collect_data()
        if not data:
            return "break"
        self._saving = True
        try:
            saved = save_cliente(data)
            if self._on_saved:
                self._on_saved(saved, select=False)
            self._show_toast(f"Cliente '{saved['nome']}' salvo com sucesso!")
            self.after(500, self._handle_voltar)
        except Exception:
            self._saving = False
            raise
        return "break"

    def set_return_to(self, page_id: str):
        self._return_to = page_id or "home"

    def _handle_salvar_e_selecionar(self):
        """Ação F3: Salva o cliente, define-o como ativo no PDV e retorna à tela anterior."""
        if getattr(self, "_saving", False):
            return "break"
        data = self._collect_data()
        if not data:
            return "break"
        if not data.get("ativo", True):
            self._show_toast("Cliente desativado não pode ser selecionado no PDV. Use SALVAR (F2).", is_error=True)
            return "break"
        self._saving = True
        try:
            saved = save_cliente(data)
            if self._on_saved:
                self._on_saved(saved, select=True)
            self._show_toast(f"Cliente '{saved['nome']}' selecionado!")
            self._saving = False
            target = getattr(self, "_return_to", "home") or "home"
            self.after(350, lambda: self._nav(target))
        except Exception:
            self._saving = False
            raise
        return "break"

    def _do_delete_cliente(self):
        cid = self._cliente_id
        if cid is None or not getattr(self, "_can_delete_cliente", False):
            return
        nome_cli = self.f_nome.get().strip() or "Cliente"
        if delete_cliente(cid):
            try:
                self._on_deleted(cid)
            except Exception:
                pass
            top_app = self.winfo_toplevel()
            if hasattr(top_app, "show_toast"):
                top_app.show_toast(f"Cliente '{nome_cli.upper()}' excluído!")
            target = getattr(self, "_return_to", "home") or "home"
            self.close_active_popups()
            self._nav(target)

    def _handle_excluir_cliente(self):
        if self._cliente_id is None or not getattr(self, "_can_delete_cliente", False):
            return "break"
        nome_cli = self.f_nome.get().strip().upper() or "Cliente"
        cat_cli = self.f_categoria.get().strip() or "Varejo"
        from pages.insumos_cadastrados import show_confirm_dialog

        show_confirm_dialog(
            self,
            self,
            f"Deseja excluir o cliente '{nome_cli}' do cadastro?",
            self._do_delete_cliente,
            title="Excluir cliente cadastrado?",
            card_title=nome_cli,
            card_badge=cat_cli,
            card_meta_left=self.f_cpf.get().strip() or "Sem CPF/CNPJ",
            card_meta_right="Ação permanente",
            cancel_label="CANCELAR (ESC)",
            confirm_label="EXCLUIR",
        )
        return "break"

    def _handle_voltar(self):
        """Ação Shift + Esc: Retorna à tela anterior (balcão ou home)."""
        self._saving = False
        self.close_active_popups()
        target = getattr(self, "_return_to", "home") or "home"
        self._nav(target)
        return "break"

    def _show_toast(self, msg: str, is_error: bool = False):
        """Exibe uma barra de notificação suave temporária."""
        toast = tk.Frame(
            self,
            bg="#EF4444" if is_error else "#10B981",
            padx=16, pady=8,
        )
        lbl = tk.Label(
            toast,
            text=msg,
            font=_get_font(11, "bold"),
            fg="#FFFFFF",
            bg="#EF4444" if is_error else "#10B981",
        )
        lbl.pack()
        toast.place(relx=0.5, rely=0.08, anchor="center")
        self.after(2200, lambda: toast.destroy())
