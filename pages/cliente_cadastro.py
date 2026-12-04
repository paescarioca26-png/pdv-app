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
from datetime import date, datetime
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, messagebox
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk, ImageFilter

from data.clientes_db import save_cliente, get_all_clientes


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
    "page_bg":      "#F1F5F9",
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
    bg_rgb=(241, 245, 249, 255),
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
            height // 2,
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

class _FloatingLabelField(tk.Frame):
    """Base compartilhada para campos Material com rótulo flutuante animado."""

    _FIELD_H = 46
    _Y_UP = 0
    _Y_DOWN = 18

    def __init__(self, parent, label: str, y_down: int = None, **kw):
        super().__init__(parent, bg=_COLORS["card_bg"], height=self._FIELD_H, **kw)
        self.pack_propagate(False)
        self.grid_propagate(False)
        self._y_down = self._Y_DOWN if y_down is None else y_down
        self._focused = False
        self._anim_id = None
        self._cur_y = float(self._y_down)
        self._is_up = False
        self._line_wrap = None

        self._font_up = _get_font(9.5, "bold")
        self._font_down = _get_font(11)

        self.lbl = tk.Label(
            self,
            text=label,
            font=self._font_down,
            fg="#64748B",
            bg=_COLORS["card_bg"],
            anchor="w",
            bd=0,
            pady=0,
            cursor="xterm",
        )
        self.lbl.place(x=0, y=self._y_down)

    def _raise_label_and_line(self):
        self.lbl.lift()
        if self._line_wrap is not None:
            self._line_wrap.lift()

    def _has_text(self) -> bool:
        return False

    def _focus_widget(self):
        pass

    def _bind_label_click(self):
        self.lbl.bind("<Button-1>", lambda _: self._focus_widget())

    def _sync_floating_label(self, animate: bool = True):
        should_up = self._focused or self._has_text()
        target_y = float(self._Y_UP if should_up else self._y_down)

        if should_up:
            self.lbl.configure(
                font=self._font_up,
                fg=_COLORS["label_focus"] if self._focused else _COLORS["label_fg"],
                cursor="arrow",
            )
        else:
            self.lbl.configure(
                font=self._font_down,
                fg="#64748B",
                cursor="xterm",
            )
        self.line.configure(
            bg=_COLORS["line_focus"] if self._focused else _COLORS["line_idle"],
            height=2 if self._focused else 1,
        )

        if self._anim_id is not None:
            try:
                self.after_cancel(self._anim_id)
            except Exception:
                pass
            self._anim_id = None

        if not animate or abs(self._cur_y - target_y) < 0.5:
            self._cur_y = target_y
            self._is_up = should_up
            self.lbl.place(x=0, y=int(round(target_y)))
            if not should_up:
                self._raise_label_and_line()
            return

        self._is_up = should_up
        if not should_up:
            self._raise_label_and_line()

        steps = 5
        start_y = self._cur_y
        delta = (target_y - start_y) / steps

        def _step(idx: int):
            self._anim_id = None
            if not self.winfo_exists():
                return
            if idx >= steps:
                self._cur_y = target_y
                self.lbl.place(x=0, y=int(round(target_y)))
                if not should_up:
                    self._raise_label_and_line()
                return
            self._cur_y = start_y + delta * idx
            self.lbl.place(x=0, y=int(round(self._cur_y)))
            self._anim_id = self.after(14, lambda: _step(idx + 1))

        _step(1)


class MaterialEntry(_FloatingLabelField):
    """
    Campo de entrada estilo Material Design com rótulo flutuante:
    - Vazio e sem foco: rótulo repousa rente à linha inferior
    - Focado ou preenchido: rótulo sobe suavemente acima do texto digitado
    - Linha inferior de 1px (#CBD5E1), vira 2px azul (#1976D2) no foco
    """

    def __init__(self, parent, label: str, icon_img=None, icon_cmd=None, **kw):
        super().__init__(parent, label=label, **kw)
        self._icon_img = icon_img
        self._icon_cmd = icon_cmd

        input_row = tk.Frame(self, bg=_COLORS["card_bg"])
        input_row.place(x=0, y=19, relwidth=1.0, height=23)

        self.entry = tk.Entry(
            input_row,
            font=_get_font(11.5),
            fg=_COLORS["input_fg"],
            bg=_COLORS["card_bg"],
            bd=0,
            relief="flat",
            insertbackground=_COLORS["line_focus"],
        )
        self.entry.pack(side="left", fill="x", expand=True)

        if self._icon_img:
            btn_ico = tk.Label(
                input_row,
                image=self._icon_img,
                bg=_COLORS["card_bg"],
                cursor="hand2" if self._icon_cmd else "arrow",
            )
            btn_ico.pack(side="right", padx=(4, 0))
            if self._icon_cmd:
                btn_ico.bind("<Button-1>", lambda _: self._icon_cmd())

        line_wrap = tk.Frame(self, bg=_COLORS["card_bg"], height=2)
        line_wrap.place(relx=0, rely=1.0, relwidth=1.0, anchor="sw", height=2)
        line_wrap.pack_propagate(False)
        self._line_wrap = line_wrap
        self.line = tk.Frame(line_wrap, bg=_COLORS["line_idle"], height=1)
        self.line.pack(side="bottom", fill="x")

        self._raise_label_and_line()
        self._bind_label_click()
        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)

    def _has_text(self) -> bool:
        return bool(self.entry.get().strip())

    def _focus_widget(self):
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
        self.entry.focus_set()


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
        self.attributes("-topmost", True)

        self._dropdown = parent_dropdown
        self._top_win = top_win
        self._on_select = on_select
        self._options = list(options) if options else ["Sem dados para mostrar"]
        self._current = current
        self._bind_id = None

        parent_dropdown.update_idletasks()
        rx = parent_dropdown.winfo_rootx()
        ry = parent_dropdown.winfo_rooty() + parent_dropdown.winfo_height() + 2
        card_w = max(parent_dropdown.winfo_width(), 160)

        item_h = 38
        pad_y_inner = 6
        visible_count = min(max_visible, len(self._options))
        needs_scroll = len(self._options) > max_visible
        list_h = visible_count * item_h
        card_h = list_h + pad_y_inner * 2

        PAD_X = 7
        PAD_TOP = 3
        PAD_BOT = 9
        CANVAS_W = card_w + 2 * PAD_X
        CANVAS_H = card_h + PAD_TOP + PAD_BOT

        win_x = rx - PAD_X
        win_y = ry - PAD_TOP
        sh_screen = self.winfo_screenheight()
        if win_y + CANVAS_H > sh_screen - 12:
            alt_y = parent_dropdown.winfo_rooty() - card_h - 4 - PAD_TOP
            if alt_y >= 0:
                win_y = alt_y

        self.geometry(f"{CANVAS_W}x{CANVAS_H}+{win_x}+{win_y}")

        self._shadow_img = _create_floating_card_shadow_image(
            card_w=card_w,
            card_h=card_h,
            pad_x=PAD_X,
            pad_top=PAD_TOP,
            pad_bot=PAD_BOT,
            radius=6,
            alpha=40,
            bg_rgb=(255, 255, 255, 255),
            master=self,
        )

        canv = tk.Canvas(self, bg="#FFFFFF", width=CANVAS_W, height=CANVAS_H, bd=0, highlightthickness=0)
        canv.pack(fill="both", expand=True)
        canv.create_image(0, 0, anchor="nw", image=self._shadow_img)

        inset_x = 2
        inner = tk.Frame(canv, bg="#FFFFFF", bd=0, highlightthickness=0)
        canv.create_window(PAD_X + inset_x, PAD_TOP + pad_y_inner, anchor="nw", window=inner, width=card_w - 2 * inset_x, height=list_h)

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

        self.deiconify()
        try:
            import ctypes
            u32 = ctypes.windll.user32
            p_hwnd = u32.GetAncestor(top_win.winfo_id(), 2) or top_win.winfo_id()
            c_hwnd = u32.GetAncestor(self.winfo_id(), 2) or self.winfo_id()
            ctypes.windll.user32.SetWindowLongPtrW(c_hwnd, -8, p_hwnd)
        except Exception:
            pass
        self.lift(top_win)
        self.bind("<Escape>", lambda _: self._close())
        self._bind_id = top_win.bind("<Button-1>", self._on_global_click, add="+")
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


class MaterialDropdown(tk.Frame):
    """
    Dropdown estilo Material Design (ConnectPlug):
    - Rótulo superior (#757575 / #1976D2 quando aberto)
    - Valor selecionado com seta à direita (▾ ou ▲ quando aberto)
    - Linha inferior de 1px (#E0E0E0) / 2px azul (#1976D2) quando aberto
    - Popup customizado flutuante
    """

    def __init__(self, parent, label: str, options: list[str], default: str = None, on_change=None, **kw):
        super().__init__(parent, bg=_COLORS["card_bg"], height=46, **kw)
        self.pack_propagate(False)
        self.grid_propagate(False)
        self.options = list(options) if options else []
        self._on_change = on_change
        self.var = tk.StringVar(value=default or (options[0] if options else ""))
        self._popup = None

        self.lbl = tk.Label(
            self, text=label,
            font=_get_font(9.5, "bold"),
            fg=_COLORS["label_fg"], bg=_COLORS["card_bg"], anchor="w",
        )
        self.lbl.place(x=0, y=0)

        self.row = tk.Frame(self, bg=_COLORS["card_bg"], cursor="hand2")
        self.row.place(x=0, y=19, relwidth=1.0, height=23)

        self.val_lbl = tk.Label(
            self.row, textvariable=self.var,
            font=_get_font(11.5),
            fg=_COLORS["input_fg"], bg=_COLORS["card_bg"], anchor="w",
        )
        self.val_lbl.pack(side="left", fill="x", expand=True)

        self._img_arrow_down = _make_dropdown_caret_icon("down", _COLORS["arrow_fg"], size=(10, 5), master=self)
        self._img_arrow_up = _make_dropdown_caret_icon("up", _COLORS["label_focus"], size=(10, 5), master=self)

        self.arrow = tk.Label(self.row, image=self._img_arrow_down, bg=_COLORS["card_bg"], bd=0)
        self.arrow.pack(side="right", padx=(4, 4))

        line_wrap = tk.Frame(self, bg=_COLORS["card_bg"], height=2)
        line_wrap.place(relx=0, rely=1.0, relwidth=1.0, anchor="sw", height=2)
        line_wrap.pack_propagate(False)
        self.line = tk.Frame(line_wrap, bg=_COLORS["line_idle"], height=1)
        self.line.pack(side="bottom", fill="x")

        for w in (self.row, self.val_lbl, self.arrow):
            w.bind("<Button-1>", self._toggle_popup)

    def _toggle_popup(self, _=None):
        if self._popup and self._popup.winfo_exists():
            self._popup._close()
            return

        _apply_underline_state(self.lbl, self.line, True)
        self.arrow.configure(image=self._img_arrow_up)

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
            _apply_underline_state(self.lbl, self.line, False)
            self.arrow.configure(image=self._img_arrow_down)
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


# ─────────────────────────────────────────────────────────────────────────────
# Popup Calendário Interativo (Data de Nascimento)
# ─────────────────────────────────────────────────────────────────────────────

class _CalendarPopup(tk.Toplevel):
    """
    Popup calendário mensal estilo Material Design (ConnectPlug):
    - Cabeçalho azul #1976D2 com navegação de mês (<, >) e ano («, »)
    - Modo seletor rápido de anos ao clicar no título
    - Dias da semana (Dom a Sáb)
    - Grade de dias com seleção de data, destaque para Hoje e data atual
    - Botões LIMPAR e HOJE no rodapé
    """

    MONTHS_PT = [
        "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
        "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"
    ]
    DAYS_PT = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"]

    def __init__(self, parent_field, current_date_str: str, on_select):
        super().__init__(parent_field.winfo_toplevel())
        self.overrideredirect(True)
        self.configure(bg="#CBD5E1")
        self.attributes("-topmost", True)

        try:
            import ctypes
            top_id = parent_field.winfo_toplevel().winfo_id()
            ctypes.windll.user32.SetWindowLongPtrW(self.winfo_id(), -8, top_id)
        except Exception:
            pass

        self._field = parent_field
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
        self._view_mode = "days"  # "days" ou "years"

        outer = tk.Frame(self, bg="#CBD5E1", padx=1, pady=1)
        outer.pack(fill="both", expand=True)

        self._container = tk.Frame(outer, bg="#FFFFFF")
        self._container.pack(fill="both", expand=True)

        self._build_ui()

        self.update_idletasks()
        rx = parent_field.winfo_rootx()
        ry = parent_field.winfo_rooty() + parent_field.winfo_height() + 1
        self.geometry(f"290x320+{rx}+{ry}")

        self.bind("<Escape>", lambda _: self._close())
        self._bind_id = parent_field.winfo_toplevel().bind_all("<Button-1>", self._on_global_click, add="+")
        self.focus_set()

    def _on_global_click(self, e):
        try:
            x, y = e.x_root, e.y_root
            px, py = self.winfo_rootx(), self.winfo_rooty()
            pw, ph = self.winfo_width(), self.winfo_height()
            if px <= x <= px + pw and py <= y <= py + ph:
                return
            self._close()
        except Exception:
            self._close()

    def _build_ui(self):
        for w in self._container.winfo_children():
            w.destroy()

        if self._view_mode == "years":
            self._build_years_ui()
        else:
            self._build_days_ui()

    def _build_days_ui(self):
        # Header azul #1976D2
        hdr = tk.Frame(self._container, bg="#1976D2", height=46)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        # Botão Ano Anterior « (-1 ano)
        btn_py = tk.Label(hdr, text="«", font=_get_font(13, "bold"), fg="#FFFFFF", bg="#1976D2", cursor="hand2", padx=6)
        btn_py.pack(side="left", fill="y")
        btn_py.bind("<Button-1>", lambda _: self._shift_year(-1))

        # Botão Mês Anterior ‹
        btn_pm = tk.Label(hdr, text="‹", font=_get_font(16, "bold"), fg="#FFFFFF", bg="#1976D2", cursor="hand2", padx=8)
        btn_pm.pack(side="left", fill="y")
        btn_pm.bind("<Button-1>", lambda _: self._shift_month(-1))

        # Botão Próximo Ano » (+1 ano)
        btn_ny = tk.Label(hdr, text="»", font=_get_font(13, "bold"), fg="#FFFFFF", bg="#1976D2", cursor="hand2", padx=6)
        btn_ny.pack(side="right", fill="y")
        btn_ny.bind("<Button-1>", lambda _: self._shift_year(1))

        # Botão Próximo Mês ›
        btn_nm = tk.Label(hdr, text="›", font=_get_font(16, "bold"), fg="#FFFFFF", bg="#1976D2", cursor="hand2", padx=8)
        btn_nm.pack(side="right", fill="y")
        btn_nm.bind("<Button-1>", lambda _: self._shift_month(1))

        for b in (btn_py, btn_pm, btn_ny, btn_nm):
            b.bind("<Enter>", lambda e, w=b: w.configure(bg="#1565C0"))
            b.bind("<Leave>", lambda e, w=b: w.configure(bg="#1976D2"))

        # Título Mês / Ano (clique alterna para seletor de anos)
        month_name = self.MONTHS_PT[self._month - 1]
        lbl_title = tk.Label(
            hdr,
            text=f"{month_name}  {self._year} ▾",
            font=_get_font(12, "bold"),
            fg="#FFFFFF", bg="#1976D2",
            cursor="hand2",
        )
        lbl_title.pack(fill="both", expand=True)
        lbl_title.bind("<Button-1>", lambda _: self._toggle_years_view())
        lbl_title.bind("<Enter>", lambda _: lbl_title.configure(bg="#1565C0"))
        lbl_title.bind("<Leave>", lambda _: lbl_title.configure(bg="#1976D2"))

        # Dias da semana
        dr = tk.Frame(self._container, bg="#F1F5F9", height=28)
        dr.pack(fill="x")
        dr.pack_propagate(False)
        for i in range(7):
            dr.grid_columnconfigure(i, weight=1)

        for i, d in enumerate(self.DAYS_PT):
            fg = "#DC2626" if i == 0 else "#475569"
            tk.Label(
                dr, text=d, font=_get_font(10, "bold"),
                fg=fg, bg="#F1F5F9",
            ).grid(row=0, column=i, sticky="nsew", pady=4)

        # Grade de dias
        gr = tk.Frame(self._container, bg="#FFFFFF")
        gr.pack(fill="both", expand=True, padx=8, pady=4)
        for i in range(7):
            gr.grid_columnconfigure(i, weight=1)

        calendar.setfirstweekday(calendar.SUNDAY)
        weeks = calendar.monthcalendar(self._year, self._month)

        for r, week in enumerate(weeks):
            for c, day in enumerate(week):
                if day == 0:
                    tk.Label(gr, text="", bg="#FFFFFF").grid(row=r, column=c, padx=2, pady=2)
                    continue

                is_today = (day == self._today.day and self._month == self._today.month and self._year == self._today.year)
                is_selected = (self._selected and day == self._selected.day and self._month == self._selected.month and self._year == self._selected.year)

                if is_selected:
                    bg_col = "#1976D2"
                    fg_col = "#FFFFFF"
                    font_w = "bold"
                elif is_today:
                    bg_col = "#E0F2FE"
                    fg_col = "#0284C7"
                    font_w = "bold"
                else:
                    bg_col = "#FFFFFF"
                    fg_col = "#DC2626" if c == 0 else "#1E293B"
                    font_w = "normal"

                btn = tk.Label(
                    gr, text=str(day),
                    font=_get_font(11, font_w),
                    fg=fg_col, bg=bg_col,
                    cursor="hand2", width=3, height=1,
                    pady=4,
                )
                btn.grid(row=r, column=c, padx=2, pady=2, sticky="nsew")

                def _make_day_actions(d_num, cur_sel, b_widget, orig_bg):
                    def _enter(_):
                        if not cur_sel:
                            b_widget.configure(bg="#F1F5F9")
                    def _leave(_):
                        if not cur_sel:
                            b_widget.configure(bg=orig_bg)
                    def _click(_):
                        self._select_day(d_num)
                    return _enter, _leave, _click

                d_enter, d_leave, d_click = _make_day_actions(day, is_selected, btn, bg_col)
                btn.bind("<Enter>", d_enter)
                btn.bind("<Leave>", d_leave)
                btn.bind("<Button-1>", d_click)

        # Rodapé com ações
        tk.Frame(self._container, bg="#E2E8F0", height=1).pack(fill="x", side="bottom")

        ft = tk.Frame(self._container, bg="#F8FAFC", height=36)
        ft.pack(fill="x", side="bottom")
        ft.pack_propagate(False)

        btn_limpar = tk.Label(
            ft, text="LIMPAR",
            font=_get_font(10, "bold"),
            fg="#64748B", bg="#F8FAFC",
            cursor="hand2", padx=14,
        )
        btn_limpar.pack(side="left", fill="y")
        btn_limpar.bind("<Button-1>", lambda _: self._clear())
        btn_limpar.bind("<Enter>", lambda _: btn_limpar.configure(bg="#E2E8F0"))
        btn_limpar.bind("<Leave>", lambda _: btn_limpar.configure(bg="#F8FAFC"))

        btn_hoje = tk.Label(
            ft, text="HOJE",
            font=_get_font(10, "bold"),
            fg="#1976D2", bg="#F8FAFC",
            cursor="hand2", padx=14,
        )
        btn_hoje.pack(side="right", fill="y")
        btn_hoje.bind("<Button-1>", lambda _: self._select_today())
        btn_hoje.bind("<Enter>", lambda _: btn_hoje.configure(bg="#E0F2FE"))
        btn_hoje.bind("<Leave>", lambda _: btn_hoje.configure(bg="#F8FAFC"))

    def _build_years_ui(self):
        # Grade de anos para seleção rápida de nascimento
        hdr = tk.Frame(self._container, bg="#1976D2", height=46)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        start_decade = (self._year // 12) * 12
        end_decade = start_decade + 11

        btn_prev = tk.Label(hdr, text="«", font=_get_font(14, "bold"), fg="#FFFFFF", bg="#1976D2", cursor="hand2", padx=12)
        btn_prev.pack(side="left", fill="y")
        btn_prev.bind("<Button-1>", lambda _: self._shift_decade(-12))

        btn_next = tk.Label(hdr, text="»", font=_get_font(14, "bold"), fg="#FFFFFF", bg="#1976D2", cursor="hand2", padx=12)
        btn_next.pack(side="right", fill="y")
        btn_next.bind("<Button-1>", lambda _: self._shift_decade(12))

        lbl_title = tk.Label(
            hdr,
            text=f"{start_decade} - {end_decade}",
            font=_get_font(12, "bold"),
            fg="#FFFFFF", bg="#1976D2",
            cursor="hand2",
        )
        lbl_title.pack(fill="both", expand=True)
        lbl_title.bind("<Button-1>", lambda _: self._toggle_years_view())

        gr = tk.Frame(self._container, bg="#FFFFFF")
        gr.pack(fill="both", expand=True, padx=12, pady=12)
        for i in range(4):
            gr.grid_columnconfigure(i, weight=1)
        for i in range(3):
            gr.grid_rowconfigure(i, weight=1)

        for i, y_num in enumerate(range(start_decade, end_decade + 1)):
            r, c = i // 4, i % 4
            is_cur = (y_num == self._year)
            bg_col = "#1976D2" if is_cur else "#FFFFFF"
            fg_col = "#FFFFFF" if is_cur else "#212121"

            lbl_y = tk.Label(
                gr, text=str(y_num),
                font=_get_font(11, "bold" if is_cur else "normal"),
                fg=fg_col, bg=bg_col,
                cursor="hand2", padx=4, pady=8,
            )
            lbl_y.grid(row=r, column=c, padx=4, pady=4, sticky="nsew")

            def _make_y_clk(chosen_y, is_c, widget):
                def _enter(_):
                    if not is_c: widget.configure(bg="#F1F5F9")
                def _leave(_):
                    if not is_c: widget.configure(bg="#FFFFFF")
                def _clk(_):
                    self._year = chosen_y
                    self._view_mode = "days"
                    self._build_ui()
                return _enter, _leave, _clk

                y_e, y_l, y_c = _make_y_clk(y_num, is_cur, lbl_y)
                lbl_y.bind("<Enter>", y_e)
                lbl_y.bind("<Leave>", y_l)
                lbl_y.bind("<Button-1>", y_c)

    def _toggle_years_view(self):
        self._view_mode = "years" if self._view_mode == "days" else "days"
        self._build_ui()

    def _shift_decade(self, delta: int):
        self._year += delta
        self._build_ui()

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
        self._build_ui()

    def _shift_year(self, delta: int):
        self._year += delta
        self._build_ui()

    def _select_day(self, day: int):
        chosen = date(self._year, self._month, day)
        self._on_select(chosen.strftime("%d/%m/%Y"))
        self._close()

    def _select_today(self):
        self._on_select(self._today.strftime("%d/%m/%Y"))
        self._close()

    def _clear(self):
        self._on_select("")
        self._close()

    def _close(self):
        try:
            self._field.winfo_toplevel().unbind_all("<Button-1>")
        except Exception:
            pass
        if self._field:
            self._field._on_popup_closed()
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

        input_row = tk.Frame(self, bg=_COLORS["card_bg"])
        input_row.place(x=0, y=19, relwidth=1.0, height=23)

        self.entry = tk.Entry(
            input_row,
            font=_get_font(11.5),
            fg=_COLORS["input_fg"],
            bg=_COLORS["card_bg"],
            bd=0,
            relief="flat",
            insertbackground=_COLORS["line_focus"],
        )
        self.entry.pack(side="left", fill="x", expand=True)

        if self._icon_img:
            self.btn_ico = tk.Label(
                input_row,
                image=self._icon_img,
                bg=_COLORS["card_bg"],
                cursor="hand2",
            )
        else:
            self.btn_ico = tk.Label(
                input_row,
                text="📅",
                font=_get_font(11.5),
                bg=_COLORS["card_bg"],
                cursor="hand2",
            )
        self.btn_ico.pack(side="right", padx=(4, 0))

        line_wrap = tk.Frame(self, bg=_COLORS["card_bg"], height=2)
        line_wrap.place(relx=0, rely=1.0, relwidth=1.0, anchor="sw", height=2)
        line_wrap.pack_propagate(False)
        self._line_wrap = line_wrap
        self.line = tk.Frame(line_wrap, bg=_COLORS["line_idle"], height=1)
        self.line.pack(side="bottom", fill="x")

        self._raise_label_and_line()
        self._bind_label_click()
        self.btn_ico.bind("<Button-1>", self._open_calendar)
        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)

    def _has_text(self) -> bool:
        return bool(self.entry.get().strip())

    def _focus_widget(self):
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
            return

        self._focused = True
        self._sync_floating_label(animate=True)

        self._popup = _CalendarPopup(
            parent_field=self,
            current_date_str=self.entry.get(),
            on_select=self.set,
        )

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
        self.entry.focus_set()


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

        bottom_row = tk.Frame(self, bg=_COLORS["card_bg"], height=14)
        bottom_row.place(relx=0, rely=1.0, relwidth=1.0, anchor="sw", height=14)
        self._line_wrap = bottom_row

        line_wrap = tk.Frame(bottom_row, bg=_COLORS["card_bg"], height=2)
        line_wrap.pack(side="left", fill="x", expand=True)
        line_wrap.pack_propagate(False)
        self.line = tk.Frame(line_wrap, bg=_COLORS["line_idle"], height=1)
        self.line.pack(side="bottom", fill="x")

        grip = tk.Label(bottom_row, text="⋰", font=_get_font(9), fg=_COLORS["arrow_fg"], bg=_COLORS["card_bg"])
        grip.pack(side="right", padx=(4, 0))

        self._raise_label_and_line()
        self._bind_label_click()
        self.text.bind("<FocusIn>", self._on_focus_in)
        self.text.bind("<FocusOut>", self._on_focus_out)

    def _has_text(self) -> bool:
        return bool(self.text.get("1.0", "end-1c").strip())

    def _focus_widget(self):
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


# ─────────────────────────────────────────────────────────────────────────────
# Página Principal: Cadastrar / Editar Cliente
# ─────────────────────────────────────────────────────────────────────────────

class ClienteCadastroPage(ctk.CTkFrame):
    """
    Tela de Cadastro e Edição de Cliente:
    Design 100% fiel à tela ConnectPlug.
    """

    def __init__(self, parent, navigate_callback=None, on_cliente_saved=None, **kw):
        super().__init__(parent, fg_color=_COLORS["page_bg"], corner_radius=0, **kw)
        self._nav = navigate_callback or (lambda _: None)
        self._on_saved = on_cliente_saved or (lambda _: None)
        self._cliente_id = None  # None = Novo, int = Editando
        self._cliente_ativo = True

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
        """Barra superior com Voltar, Título e Ações (Salvar e Salvar & Selecionar)."""
        self.topbar = tk.Frame(self, bg="#FFFFFF", height=54, bd=0)
        self.topbar.pack(fill="x", side="top")
        self.topbar.pack_propagate(False)

        # Borda inferior da barra
        tk.Frame(self, bg="#E0E0E0", height=1).pack(fill="x", side="top")

        # ── Esquerda: Voltar + Título ─────────────────────────────────────────
        left_box = tk.Frame(self.topbar, bg="#FFFFFF")
        left_box.pack(side="left", fill="y", padx=(12, 16))

        # ‹ VOLTAR (SHIFT + ESC) — padrão visual unificado do sistema
        self.btn_voltar = tk.Frame(left_box, bg="#FFFFFF", cursor="hand2")
        self.btn_voltar.pack(side="left", fill="y", padx=(4, 12))

        if self._ico_chevron:
            lbl_arrow = tk.Label(
                self.btn_voltar, image=self._ico_chevron,
                bg="#FFFFFF", bd=0,
            )
        else:
            lbl_arrow = tk.Label(
                self.btn_voltar, text="‹",
                font=_get_font(14, "bold"), fg="#1976D2", bg="#FFFFFF", bd=0,
            )
        lbl_arrow.pack(side="left", padx=(4, 10))

        txt_voltar_box = tk.Frame(self.btn_voltar, bg="#FFFFFF")
        txt_voltar_box.pack(side="left")

        lbl_voltar = tk.Label(
            txt_voltar_box,
            text="VOLTAR",
            font=_get_font(10.5, "bold"),
            fg="#334155",
            bg="#FFFFFF",
            bd=0,
            anchor="w",
        )
        lbl_voltar.pack(anchor="w")

        lbl_sc = tk.Label(
            txt_voltar_box,
            text="(SHIFT + ESC)",
            font=_get_font(8),
            fg="#64748B",
            bg="#FFFFFF",
            bd=0,
            anchor="w",
        )
        lbl_sc.pack(anchor="w")

        def _v_enter(_=None):
            for w in (self.btn_voltar, txt_voltar_box, lbl_arrow, lbl_voltar, lbl_sc):
                w.configure(bg="#F1F5F9")

        def _v_leave(_=None):
            for w in (self.btn_voltar, txt_voltar_box, lbl_arrow, lbl_voltar, lbl_sc):
                w.configure(bg="#FFFFFF")

        for w in (self.btn_voltar, txt_voltar_box, lbl_arrow, lbl_voltar, lbl_sc):
            w.bind("<Enter>", _v_enter)
            w.bind("<Leave>", _v_leave)
            w.bind("<Button-1>", lambda _: self._handle_voltar())

        # Divisor vertical sutil
        tk.Frame(left_box, bg="#E2E8F0", width=1).pack(side="left", fill="y", padx=(4, 18), pady=11)

        # Título da página
        self.lbl_page_title = tk.Label(
            left_box,
            text="Cadastrar cliente",
            font=_get_font(14.5, "bold"),
            fg="#1E293B",
            bg="#FFFFFF",
            bd=0,
        )
        self.lbl_page_title.pack(side="left")

        # ── Direita: Botões Salvar ───────────────────────────────────────────
        right_box = tk.Frame(self.topbar, bg="#FFFFFF")
        right_box.pack(side="right", fill="y", padx=(12, 20))

        # Botão SALVAR (F2) — estilo texto neutro alinhado na barra
        btn_salvar_box = tk.Frame(right_box, bg="#FFFFFF", cursor="hand2", height=36)
        btn_salvar_box.pack(side="left", padx=(0, 12), pady=9)

        self._lbl_salvar = tk.Label(
            btn_salvar_box,
            text="SALVAR (F2)",
            font=_get_font(10.5, "bold"),
            fg="#475569",
            bg="#FFFFFF",
            padx=14,
            pady=6,
            bd=0,
        )
        self._lbl_salvar.pack(fill="both", expand=True)

        def _s_enter(_=None):
            btn_salvar_box.configure(bg="#F1F5F9")
            self._lbl_salvar.configure(bg="#F1F5F9", fg="#0F172A")

        def _s_leave(_=None):
            btn_salvar_box.configure(bg="#FFFFFF")
            self._lbl_salvar.configure(bg="#FFFFFF", fg="#475569")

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
            parent_bg="#FFFFFF",
            height=36,
            radius=5,
            pad_x=18,
            font=_get_font(10.5, "bold"),
        )
        self.btn_salvar_sel.pack(side="left", pady=9)

    def _build_form(self):
        """Estrutura o formulário em 2 colunas com scroll nativo rápido e cards flutuantes."""
        scroll_wrap = tk.Frame(self, bg=_COLORS["page_bg"], bd=0)
        scroll_wrap.pack(fill="both", expand=True)

        self._scroll_vbar = ttk.Scrollbar(scroll_wrap, orient="vertical")
        self._scroll_vbar.pack(side="right", fill="y")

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

        def _on_canvas_conf(e):
            if e.width > 40:
                self._scroll_canvas.itemconfig(self._scroll_win_id, width=e.width)

        def _on_inner_conf(_=None):
            self._scroll_canvas.configure(scrollregion=self._scroll_canvas.bbox("all"))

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
        row_cpf_dt.grid_columnconfigure(0, weight=1)
        row_cpf_dt.grid_columnconfigure(1, weight=1)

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
        row_tel.grid_columnconfigure(0, weight=1)
        row_tel.grid_columnconfigure(1, weight=1)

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
        row_e1.grid_columnconfigure(0, weight=22)
        row_e1.grid_columnconfigure(1, weight=53)
        row_e1.grid_columnconfigure(2, weight=25)

        self.f_cep = MaterialEntry(row_e1, label="CEP")
        self.f_cep.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.f_logradouro = MaterialEntry(row_e1, label="Logradouro")
        self.f_logradouro.grid(row=0, column=1, sticky="ew", padx=(8, 8))

        self.f_numero = MaterialEntry(row_e1, label="Número")
        self.f_numero.grid(row=0, column=2, sticky="ew", padx=(8, 0))

        # Linha 2: Complemento (50%), Bairro (50%)
        row_e2 = tk.Frame(card_end, bg="#FFFFFF")
        row_e2.pack(fill="x", pady=(0, 12))
        row_e2.grid_columnconfigure(0, weight=1)
        row_e2.grid_columnconfigure(1, weight=1)

        self.f_complemento = MaterialEntry(row_e2, label="Complemento")
        self.f_complemento.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.f_bairro = MaterialEntry(row_e2, label="Bairro")
        self.f_bairro.grid(row=0, column=1, sticky="ew", padx=(8, 0))

        # Linha 3: Estado (50%), Cidade (50%)
        row_e3 = tk.Frame(card_end, bg="#FFFFFF")
        row_e3.pack(fill="x", pady=(0, 6))
        row_e3.grid_columnconfigure(0, weight=1)
        row_e3.grid_columnconfigure(1, weight=1)

        self.f_estado = MaterialDropdown(row_e3, label="Estado", options=ESTADOS_BR, default="São Paulo")
        self.f_estado.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.f_cidade = MaterialEntry(row_e3, label="Cidade")
        self.f_cidade.grid(row=0, column=1, sticky="ew", padx=(8, 0))

        # ── Card 4: Categoria, Crédito e Situação ─────────────────────────────
        card_cat = self._create_card(col_right, "Categoria, Crédito e Situação")

        row_cat_lim = tk.Frame(card_cat, bg="#FFFFFF")
        row_cat_lim.pack(fill="x", pady=(8, 12))
        row_cat_lim.grid_columnconfigure(0, weight=1, uniform="cat_lim")
        row_cat_lim.grid_columnconfigure(1, weight=1, uniform="cat_lim")

        self.f_categoria = MaterialDropdown(
            row_cat_lim, label="Categoria",
            options=["Padrão", "Geral", "Atacado", "Varejo", "VIP", "Funcionário"],
            default="Padrão",
        )
        self.f_categoria.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.f_limite_credito = MaterialEntry(row_cat_lim, label="Limite de compras a prazo (R$)")
        self.f_limite_credito.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        self.f_limite_credito.entry.bind("<FocusOut>", self._on_limite_focus_out, add="+")

        tk.Frame(card_cat, bg=_COLORS["card_divider"], height=1).pack(fill="x", pady=(2, 12))

        status_row = tk.Frame(card_cat, bg="#FFFFFF")
        status_row.pack(fill="x", pady=(0, 4))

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
        tk.Label(
            status_txt,
            text="Clientes desativados não aparecem na seleção de vendas do PDV",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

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

        self._set_ativo_state(True)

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
        """Cria um card branco flutuante sem borda e com sombra suave 360° ao redor."""
        PAD_X, PAD_TOP, PAD_BOT = 8, 4, 10
        INSET = 4

        card_canvas = tk.Canvas(
            parent,
            bg=_COLORS["page_bg"],
            bd=0,
            highlightthickness=0,
            height=120,
        )
        card_canvas.pack(fill="x", pady=(0, 2))

        card_inner = tk.Frame(card_canvas, bg=_COLORS["card_bg"], bd=0)
        win_id = card_canvas.create_window(PAD_X + INSET, PAD_TOP + INSET, anchor="nw", window=card_inner)
        bg_id = card_canvas.create_image(0, 0, anchor="nw")
        card_canvas.tag_lower(bg_id, win_id)

        # Cabeçalho do Card limpo sem costura sobre o card branco
        lbl_h = tk.Label(
            card_inner,
            text=title,
            font=_get_font(12, "bold"),
            fg=_COLORS["title_fg"],
            bg=_COLORS["card_bg"],
            anchor="w",
            padx=14,
            pady=10,
        )
        lbl_h.pack(fill="x")

        # Divisor interno suave
        tk.Frame(card_inner, bg=_COLORS["card_divider"], height=1).pack(fill="x", padx=2)

        # Corpo com os campos
        body = tk.Frame(card_inner, bg=_COLORS["card_bg"], padx=14, pady=12)
        body.pack(fill="x")

        state = {"w": 0, "h": 0, "job": None}

        def _redraw_shadow_now():
            state["job"] = None
            if not card_canvas.winfo_exists() or not card_inner.winfo_exists():
                return
            cw = card_canvas.winfo_width()
            if cw < 40:
                return
            card_w = max(20, cw - 2 * PAD_X)
            inner_w = max(12, card_w - 2 * INSET)
            card_canvas.itemconfig(win_id, width=inner_w)
            card_h = max(40, card_inner.winfo_reqheight() + 2 * INSET)

            if abs(card_w - state["w"]) < 2 and abs(card_h - state["h"]) < 2:
                return
            state["w"] = card_w
            state["h"] = card_h

            total_h = card_h + PAD_TOP + PAD_BOT
            card_canvas.configure(height=total_h)
            img = _create_floating_card_shadow_image(
                card_w,
                card_h,
                pad_x=PAD_X,
                pad_top=PAD_TOP,
                pad_bot=PAD_BOT,
                radius=8,
                alpha=32,
                master=card_canvas,
            )
            card_canvas._shadow_img = img
            card_canvas.itemconfig(bg_id, image=img)

        def _schedule_redraw(_=None):
            if state["job"] is not None:
                try:
                    card_canvas.after_cancel(state["job"])
                except Exception:
                    pass
            if card_canvas.winfo_exists():
                state["job"] = card_canvas.after_idle(_redraw_shadow_now)

        card_canvas.bind("<Configure>", _schedule_redraw)
        card_inner.bind("<Configure>", _schedule_redraw)
        return body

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
        self._btn_toggle_ativo.create_text(bw // 2, bh // 2, text=txt_label, font=_get_font(9.5, "bold"), fill=txt_c, anchor="center")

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
            self.f_categoria.set(cliente.get("categoria", "Padrão"))
            lim_raw = cliente.get("limite_credito", cliente.get("limite_prazo", 0.0))
            self.f_limite_credito.set(_format_brl_limit(lim_raw))
            self._set_ativo_state(bool(cliente.get("ativo", True)))
            self.f_obs.set(cliente.get("observacoes", ""))
        else:
            self._cliente_id = None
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
            self.f_categoria.set("Padrão")
            self.f_limite_credito.set("0,00")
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
