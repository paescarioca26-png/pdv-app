"""
PDV - Ponto de Venda
Página: Área Administrativa (Administração & Cliente)
Menu lateral acordeão com guias verticais e pílulas arredondadas nas cores oficiais do sistema:
- Administração:
  * Cadastro de Produto
  * Categoria de Produtos
  * Cadastro Cupom de Desconto
- Cliente:
  * Cadastro Cliente
"""

import os
import sys
import ctypes
from ctypes import wintypes
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk

from config import COLORS
from components.ui_primitives import (
    _CrispText,
    _FloatingCard,
    _get_floating_9slice_master,
    _get_font,
    _get_pil_font,
    _hex_to_rgba,
    _make_box_img,
    _make_box_pil,
    _make_pill_img,
    _make_text_img,
    _set_win32_owner,
    freeze_redraw,
    thaw_redraw,
    _wrap_pil_lines,
)
from components.page_header import HEADER_STYLE, get_header_font, make_chevron_icon
from data.produtos_db import (
    get_all_produtos,
    get_categorias,
    save_produto,
    delete_produto,
    save_categoria,
    delete_categoria,
)
from data.cupons_db import get_all_cupons, save_cupom, delete_cupom
from data.clientes_db import get_all_clientes, get_cliente_categorias, delete_cliente


_C = {
    "bg":            "#FFFFFF",
    "page_bg":       "#F8FAFC",
    "divider":       "#E2E8F0",
    "guide_line":    "#CBD5E1",
    "primary":       COLORS.get("primary", "#0B1B33"),
    "primary_hover": COLORS.get("primary_hover", "#162B4E"),
    "group_active":  COLORS.get("selected_bg", "#EAEFF8"),
    "hover":         COLORS.get("sidebar_hover", "#F0F4F8"),
    "title_fg":      "#1E293B",
    "text":          "#334155",
    "muted":         "#64748B",
    "blue":          "#1976D2",
    "danger":        "#DC2626",
    "danger_bg":     "#FEE2E2",
    "success":       "#16A34A",
    "success_bg":    "#DCFCE7",
}


def _bring_window_front(window):
    """Traz a janela principal do PDV para frente no Windows sem usar -topmost."""
    try:
        window.lift()
        window.focus_force()
        if sys.platform == "win32":
            u32 = ctypes.windll.user32
            hwnd = window.winfo_id()
            root_hwnd = u32.GetAncestor(hwnd, 2) or hwnd
            if root_hwnd:
                u32.BringWindowToTop(root_hwnd)
                u32.SetForegroundWindow(root_hwnd)
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────────────────────
# Ícones Vetoriais e Pílulas Arredondadas (8x Supersampling + LANCZOS)
# ─────────────────────────────────────────────────────────────────────────────

def _make_chevron_icon(size=(9, 14), color=(25, 118, 210, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.line(
        [(int(w * 0.72), int(h * 0.16)), (int(w * 0.24), int(h * 0.50)), (int(w * 0.72), int(h * 0.84))],
        fill=color,
        width=int(1.6 * scale),
        joint="curve",
    )
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_close_icon(size=(12, 12), color=(100, 116, 139, 255), master=None):
    """Ícone fechar (X) vetorial 8x com pontas arredondadas e anti-aliasing LANCZOS."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.65 * scale)))
    r = lw / 2.0
    pad = int(round(1.8 * scale))
    x0, y0, x1, y1 = pad, pad, w - 1 - pad, h - 1 - pad
    d.line([(x0, y0), (x1, y1)], fill=color, width=lw)
    d.line([(x1, y0), (x0, y1)], fill=color, width=lw)
    for cx, cy in ((x0, y0), (x1, y1), (x1, y0), (x0, y1)):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_close_btn(parent, command, bg_hex="#FFFFFF", size=30):
    """Botão vetorial de fechar modal (30x30) com fundo hover arredondado e X nítido."""
    cv = tk.Canvas(parent, width=size, height=size, bg=bg_hex, bd=0, highlightthickness=0, cursor="hand2")
    ico_n = _make_close_icon((12, 12), color=(100, 116, 139, 255), master=cv)
    ico_h = _make_close_icon((12, 12), color=_hex_to_rgba(_C["primary"]), master=cv)
    hov_bg = _make_box_img(size, size, 8, _hex_to_rgba("#F1F5F9"), master=cv)
    cv._refs = (ico_n, ico_h, hov_bg)

    def _draw(hovered: bool):
        cv.delete("all")
        if hovered:
            cv.create_image(0, 0, image=hov_bg, anchor="nw")
        cv.create_image(size // 2, size // 2, image=ico_h if hovered else ico_n, anchor="center")

    _draw(False)
    cv.bind("<Enter>", lambda _: _draw(True))
    cv.bind("<Leave>", lambda _: _draw(False))
    cv.bind("<Button-1>", lambda _: command())
    return cv


def _make_caret_icon(direction="up", size=(12, 8), color=(71, 85, 105, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = int(1.35 * scale)
    if direction == "up":
        pts = [(int(w * 0.15), int(h * 0.72)), (int(w * 0.50), int(h * 0.25)), (int(w * 0.85), int(h * 0.72))]
    else:
        pts = [(int(w * 0.15), int(h * 0.28)), (int(w * 0.50), int(h * 0.75)), (int(w * 0.85), int(h * 0.28))]
    d.line(pts, fill=color, width=lw, joint="curve")
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_gear_icon(size=(20, 20), color=(71, 85, 105, 255), master=None):
    import math
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = w / 2.0, h / 2.0
    r_outer = w * 0.42
    r_inner = w * 0.30
    teeth = 8
    pts = []
    for i in range(teeth * 2):
        ang = math.radians(i * (360.0 / (teeth * 2)) - 90)
        half = math.radians(8.5)
        r = r_outer if i % 2 == 0 else r_inner
        pts.append((cx + r * math.cos(ang - half), cy + r * math.sin(ang - half)))
        pts.append((cx + r * math.cos(ang + half), cy + r * math.sin(ang + half)))
    d.polygon(pts, outline=color, width=int(1.25 * scale))
    r_hole = w * 0.15
    d.ellipse([cx - r_hole, cy - r_hole, cx + r_hole, cy + r_hole], outline=color, width=int(1.25 * scale))
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_users_icon(size=(20, 20), color=(71, 85, 105, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = int(1.35 * scale)
    # Pessoa principal (esquerda)
    d.ellipse([int(w * 0.18), int(h * 0.18), int(w * 0.50), int(h * 0.50)], outline=color, width=lw)
    d.arc([int(w * 0.08), int(h * 0.54), int(w * 0.60), int(h * 1.04)], start=185, end=355, fill=color, width=lw)
    # Segunda pessoa (direita, contornada)
    d.arc([int(w * 0.52), int(h * 0.22), int(w * 0.76), int(h * 0.48)], start=270, end=95, fill=color, width=lw)
    d.arc([int(w * 0.56), int(h * 0.56), int(w * 0.92), int(h * 0.98)], start=275, end=355, fill=color, width=lw)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_search_icon(size=(15, 15), color=(100, 116, 139, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = int(1.5 * scale)
    d.ellipse([int(w * 0.14), int(h * 0.14), int(w * 0.68), int(h * 0.68)], outline=color, width=lw)
    d.line([(int(w * 0.60), int(h * 0.60)), (int(w * 0.86), int(h * 0.86))], fill=color, width=lw)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_pencil_icon(size=(16, 16), color=(25, 118, 210, 255), master=None, return_pil=False):
    """Lápis vetorial estilo outline (Lucide) desenhado em 4x e reduzido com BOX para máxima nitidez."""
    scale = 4
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.35 * scale)))

    def _pt(fx, fy):
        return (fx * w, fy * h)

    pts = [
        _pt(0.14, 0.86),
        _pt(0.18, 0.65),
        _pt(0.68, 0.15),
        _pt(0.85, 0.32),
        _pt(0.35, 0.82),
        _pt(0.14, 0.86),
    ]
    d.line(pts, fill=color, width=lw, joint="curve")
    d.line([_pt(0.60, 0.23), _pt(0.77, 0.40)], fill=color, width=lw)
    out = im.resize(size, Image.Resampling.BOX)
    return out if return_pil else ImageTk.PhotoImage(out, master=master)


def _make_history_icon(size=(15, 15), color=(15, 26, 46, 255), master=None, return_pil=False):
    """Ícone relógio/histórico vetorial 8x LANCZOS para o botão Histórico."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.35 * scale)))
    # Arco circular aberto no topo esquerdo com ponta de seta
    pad = int(round(1.8 * scale))
    d.arc([pad, pad, w - pad, h - pad], start=210, end=155, fill=color, width=lw)
    # Seta no início do arco (anti-horário)
    ax, ay = w * 0.20, h * 0.30
    d.line([(ax, ay - h * 0.14), (ax, ay), (ax + w * 0.14, ay)], fill=color, width=lw, joint="curve")
    # Ponteiros do relógio no centro
    cx, cy = w * 0.52, h * 0.52
    d.line([(cx, cy - h * 0.22), (cx, cy), (cx + w * 0.16, cy + h * 0.10)], fill=color, width=lw, joint="curve")
    out = im.resize(size, Image.Resampling.LANCZOS)
    return out if return_pil else ImageTk.PhotoImage(out, master=master)


def _make_trash_icon(size=(14, 14), color=(220, 38, 38, 255), master=None, return_pil: bool = False):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = int(1.3 * scale)
    d.line([(int(w * 0.20), int(h * 0.26)), (int(w * 0.80), int(h * 0.26))], fill=color, width=lw)
    d.rounded_rectangle([int(w * 0.38), int(h * 0.14), int(w * 0.62), int(h * 0.26)], radius=scale, outline=color, width=lw)
    d.rounded_rectangle([int(w * 0.26), int(h * 0.26), int(w * 0.74), int(h * 0.84)], radius=int(1.5 * scale), outline=color, width=lw)
    d.line([(int(w * 0.42), int(h * 0.42)), (int(w * 0.42), int(h * 0.70))], fill=color, width=lw)
    d.line([(int(w * 0.58), int(h * 0.42)), (int(w * 0.58), int(h * 0.70))], fill=color, width=lw)
    out = im.resize(size, Image.Resampling.LANCZOS)
    return out if return_pil else ImageTk.PhotoImage(out, master=master)


class _PillButton(tk.Canvas):
    """Botão/pílula arredondada com borda BOX 4x e texto FreeType 1x sem ClearType RGB fringe."""

    def __init__(
        self,
        parent,
        text: str = "",
        font=None,
        fg: str = "#FFFFFF",
        bg_hex: str = "#0B1B33",
        hover_hex: str = "#162B4E",
        parent_bg: str = "#FFFFFF",
        border_hex: str | None = None,
        radius: int = 9,
        height: int = 36,
        padx: int = 16,
        min_width: int = 0,
        icon=None,
        command=None,
        stretch: bool = False,
    ):
        super().__init__(parent, bg=parent_bg, bd=0, highlightthickness=0, cursor="hand2" if command else "")
        self._text = text
        self._font = font or _get_font(10.5, "semibold")
        self._fg = fg
        self._bg_hex = bg_hex
        self._hover_hex = hover_hex
        self._parent_bg = parent_bg
        self._border_hex = border_hex
        self._radius = radius
        self._h = height
        self._padx = padx
        self._min_width = min_width
        self._icon = icon
        self._command = command
        self._stretch = bool(stretch)
        self._min_btn_w = 0
        self._hovered = False
        top_ref = self.winfo_toplevel()
        sh_cache = getattr(top_ref, "_pill_btn_shared_cache", None)
        if sh_cache is None:
            sh_cache = {}
            top_ref._pill_btn_shared_cache = sh_cache
        self._img_cache = sh_cache
        self._cur_btn_img = None
        self._recompute_and_draw()

        if self._stretch:
            self.bind("<Configure>", self._on_stretch_cfg)
        if command:
            self.bind("<Enter>", self._on_enter)
            self.bind("<Leave>", self._on_leave)
            self.bind("<Button-1>", lambda _: self._command())

    def set_style(
        self,
        text: str | None = None,
        fg: str | None = None,
        bg_hex: str | None = None,
        hover_hex: str | None = None,
        border_hex: str | None = "__KEEP__",
        icon="__KEEP__",
    ):
        if text is not None:
            self._text = text
        if fg is not None:
            self._fg = fg
        if bg_hex is not None:
            self._bg_hex = bg_hex
        if hover_hex is not None:
            self._hover_hex = hover_hex
        if border_hex != "__KEEP__":
            self._border_hex = border_hex
        if icon != "__KEEP__":
            self._icon = icon
        self._recompute_and_draw()

    def _on_enter(self, _=None):
        self._hovered = True
        self._draw()

    def _on_leave(self, _=None):
        self._hovered = False
        self._draw()

    def _measure_text_px(self) -> int:
        if not self._text:
            return 0
        try:
            return int(tkfont.Font(font=self._font, root=self).measure(self._text))
        except Exception:
            f = _get_pil_font(self._font)
            d = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
            tb = d.textbbox((0, 0), self._text, font=f)
            return max(0, tb[2] - tb[0])

    def _icon_w(self) -> int:
        if self._icon is None:
            return 0
        return self._icon.width if isinstance(self._icon, Image.Image) else self._icon.width()

    def _on_stretch_cfg(self, event):
        nw = int(getattr(event, "width", 0) or 0)
        if nw >= 24:
            target = max(self._min_btn_w, nw)
            if target != self._btn_w:
                self._btn_w = target
                self._draw()

    def _recompute_and_draw(self):
        tw = self._measure_text_px()
        iw = self._icon_w()
        ico_total = (iw + (8 if self._text else 0)) if iw else 0
        self._min_btn_w = max(self._min_width, tw + ico_total + 2 * self._padx, self._h)
        if self._stretch:
            cw = int(self.winfo_width() or 0)
            self._btn_w = max(self._min_btn_w, cw) if cw >= 24 else self._min_btn_w
        else:
            self._btn_w = self._min_btn_w
        self.configure(width=self._btn_w, height=self._h)
        self._draw()

    def _draw(self):
        self.delete("all")
        fill_hex = self._hover_hex if (self._hovered and self._command) else self._bg_hex
        has_pil_ico = isinstance(self._icon, Image.Image)
        if self._stretch and not has_pil_ico:
            from components.ui_primitives import draw_h3slice_box
            top_ref = self.winfo_toplevel()
            shared_c = getattr(top_ref, "_pill_h3_cache", None)
            if shared_c is None:
                shared_c = {}
                top_ref._pill_h3_cache = shared_c
            draw_h3slice_box(
                self,
                self._btn_w,
                self._h,
                self._radius,
                _hex_to_rgba(fill_hex),
                _hex_to_rgba(self._border_hex) if self._border_hex else None,
                1.0,
                shared_c,
            )
            img = None
        else:
            key = (id(self.winfo_toplevel()), self._btn_w, self._h, self._radius, fill_hex, self._border_hex, id(self._icon) if has_pil_ico else 0)
            img = self._img_cache.get(key)
            if img is None:
                if len(self._img_cache) > 128:
                    self._img_cache.clear()
                comp = _make_box_pil(
                    self._btn_w,
                    self._h,
                    self._radius,
                    _hex_to_rgba(fill_hex),
                    _hex_to_rgba(self._border_hex) if self._border_hex else None,
                    border_px=1.0,
                )
                if has_pil_ico:
                    iw = self._icon.width
                    if self._text:
                        tw = self._measure_text_px()
                        x0 = int(round((self._btn_w - (iw + 8 + tw)) / 2.0))
                    else:
                        x0 = (self._btn_w - iw) // 2
                    comp.alpha_composite(self._icon, (x0, (self._h - self._icon.height) // 2))
                img = ImageTk.PhotoImage(comp, master=self.winfo_toplevel())
                self._img_cache[key] = img

            self._cur_btn_img = img
            self.create_image(0, 0, image=img, anchor="nw")
        cy = self._h / 2.0
        # Ajuste óptico: na Segoe UI o internal leading do ascent desloca o centro real ~1.5px para cima
        cy_txt = round(cy - 1.5, 1)
        if self._icon is not None and not has_pil_ico:
            if self._text:
                tw = self._measure_text_px()
                iw = self._icon.width()
                x0 = (self._btn_w - (iw + 8 + tw)) / 2.0
                self.create_image(x0 + iw / 2.0, cy, image=self._icon, anchor="center")
                self.create_text(x0 + iw + 8, cy_txt, text=self._text, font=self._font, fill=self._fg, anchor="w")
            else:
                self.create_image(self._btn_w / 2.0, cy, image=self._icon, anchor="center")
        elif has_pil_ico and self._text:
            tw = self._measure_text_px()
            iw = self._icon.width
            x0 = int(round((self._btn_w - (iw + 8 + tw)) / 2.0))
            self.create_text(x0 + iw + 8, cy_txt, text=self._text, font=self._font, fill=self._fg, anchor="w")
        elif self._text:
            tw = self._measure_text_px()
            cx_txt = (self._btn_w - 0.5) / 2.0 if (self._btn_w - tw) % 2 == 1 else self._btn_w / 2.0
            self.create_text(cx_txt, cy_txt, text=self._text, font=self._font, fill=self._fg, anchor="center")


class _ThinScrollbar(tk.Canvas):
    """Barra de rolagem fina arredondada desenhada em Canvas."""

    def __init__(self, parent, command=None, bg="#FFFFFF", width=10):
        super().__init__(parent, width=width, bg=bg, bd=0, highlightthickness=0)
        self._cmd = command
        self._bg = bg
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
        self.bind("<ButtonRelease-1>", lambda _: setattr(self, "_dragging", False))

    def set(self, lo, hi):
        self._lo = max(0.0, min(1.0, float(lo)))
        self._hi = max(0.0, min(1.0, float(hi)))
        self._redraw()

    def _set_hover(self, state: bool):
        self._hover = state
        self._redraw()

    def _on_press(self, event):
        h = max(1, self.winfo_height())
        if self._hi - self._lo >= 0.999:
            return
        self._dragging = True
        self._drag_y = event.y
        self._drag_lo = self._lo
        y1 = self._lo * h
        y2 = self._hi * h
        if event.y < y1 or event.y > y2:
            span = self._hi - self._lo
            new_lo = max(0.0, min(1.0 - span, event.y / h - span / 2.0))
            self._drag_lo = new_lo
            if self._cmd:
                self._cmd("moveto", new_lo)

    def _on_drag(self, event):
        if not self._dragging or not self._cmd:
            return
        h = max(1, self.winfo_height())
        span = self._hi - self._lo
        delta = (event.y - self._drag_y) / h
        new_lo = max(0.0, min(1.0 - span, self._drag_lo + delta))
        self._cmd("moveto", new_lo)

    def _redraw(self):
        self.delete("all")
        h = self.winfo_height()
        if h < 16 or (self._hi - self._lo) >= 0.999:
            return
        y1 = int(round(self._lo * h)) + 2
        y2 = max(y1 + 24, int(round(self._hi * h)) - 2)
        if y2 > h - 2:
            y2 = h - 2
            y1 = max(2, y2 - 24)
        col = "#94A3B8" if (self._hover or self._dragging) else "#CBD5E1"
        cx = self._bar_w // 2
        self.create_line(cx, y1 + 3, cx, y2 - 3, fill=col, width=5, capstyle="round")


def _make_check_icon(size=(13, 13), color=(11, 27, 51, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.line(
        [(int(w * 0.18), int(h * 0.54)), (int(w * 0.42), int(h * 0.76)), (int(w * 0.84), int(h * 0.26))],
        fill=color,
        width=max(2, int(round(1.65 * scale))),
        joint="curve",
    )
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _create_layered_popover(
    owner_win,
    w: int,
    h: int,
    radius: int = 12,
    border_hex: str = "#CBD5E1",
    border_px: float = 1.25,
):
    """Cria Toplevel arredondado com sombra RGBA transparente real via Win32 (zero quadrado branco)."""
    from pages.cadastro_produtos import _LayeredPopupShadow, _set_win32_owner
    w_i, h_i = max(1, int(w)), max(1, int(h))
    pop = tk.Toplevel(owner_win)
    pop.withdraw()
    pop.overrideredirect(True)
    pop.configure(bg="#FFFFFF")
    _set_win32_owner(pop, owner_win)
    sh_mgr = _LayeredPopupShadow(pop, owner_win)
    pop._layered_shadow = sh_mgr
    pop._owner_win = owner_win
    cv_wrap = tk.Canvas(pop, width=w_i, height=h_i, bg="#FFFFFF", bd=0, highlightthickness=0)
    cv_wrap.pack(fill="both", expand=True)
    bg_img = _make_box_img(
        w_i, h_i, radius=radius, fill_rgba=(255, 255, 255, 255),
        border_rgba=_hex_to_rgba(border_hex), border_px=border_px, master=pop,
    )
    pop._bg_img = bg_img
    pop._last_bg_dim = (w_i, h_i, radius, border_hex)
    bg_id = cv_wrap.create_image(0, 0, image=bg_img, anchor="nw")
    return pop, cv_wrap, bg_id, sh_mgr


def _place_layered_popover(
    pop: tk.Toplevel,
    cv_wrap: tk.Canvas,
    bg_id: int,
    sh_mgr,
    x: int,
    y: int,
    w: int,
    h: int,
    radius: int = 12,
    border_hex: str = "#CBD5E1",
    border_px: float = 1.25,
):
    """Atualiza dimensões, fundo arredondado, recorte Win32 e sombra do popover flutuante."""
    from pages.cadastro_produtos import _clip_popup_rounded, _set_win32_owner
    w_i, h_i = max(1, int(w)), max(1, int(h))
    owner_win = getattr(pop, "_owner_win", pop.master)
    if getattr(pop, "_last_bg_dim", None) != (w_i, h_i, radius, border_hex):
        bg_img = _make_box_img(
            w_i, h_i, radius=radius, fill_rgba=(255, 255, 255, 255),
            border_rgba=_hex_to_rgba(border_hex), border_px=border_px, master=pop,
        )
        pop._bg_img = bg_img
        pop._last_bg_dim = (w_i, h_i, radius, border_hex)
        cv_wrap.configure(width=w_i, height=h_i)
        cv_wrap.itemconfigure(bg_id, image=bg_img)
        cv_wrap.tag_lower(bg_id)
    pop.geometry(f"{w_i}x{h_i}+{int(x)}+{int(y)}")
    pop.update_idletasks()
    if not pop.winfo_ismapped():
        pop.deiconify()
        if owner_win is not None:
            _set_win32_owner(pop, owner_win)
    _clip_popup_rounded(pop, w_i, h_i, radius=radius)
    sh_mgr.update(int(x), int(y), w_i, h_i, radius=radius)
    try:
        pop.lift(sh_mgr._sh_win if sh_mgr._sh_win is not None else owner_win)
    except Exception:
        pass


def _make_popover_box_img(
    box_w: int,
    box_h: int,
    radius: int = 12,
    border_hex: str = "#CBD5E1",
    border_px: float = 1.25,
    sh_x: int = 6,
    sh_t: int = 3,
    sh_b: int = 9,
    alpha: int = 24,
    master=None,
) -> tuple[ImageTk.PhotoImage, int, int]:
    """Gera fundo branco arredondado com borda nítida e sombra suave para popovers e dropdowns."""
    outer_w = box_w + 2 * sh_x
    outer_h = box_h + sh_t + sh_b
    sc = 2
    sw, sh_px = outer_w * sc, outer_h * sc
    bx0, by0 = sh_x * sc, sh_t * sc
    bx1, by1 = (sh_x + box_w) * sc - 1, (sh_t + box_h) * sc - 1
    rad_sc = radius * sc
    bw_sc = max(2, int(round(border_px * sc)))

    bg_pil = Image.new("RGBA", (sw, sh_px), (255, 255, 255, 255))
    sh_img = Image.new("RGBA", (sw, sh_px), (0, 0, 0, 0))
    ImageDraw.Draw(sh_img).rounded_rectangle(
        [bx0, by0 + 2 * sc, bx1, by1 + 2 * sc],
        radius=rad_sc,
        fill=(15, 23, 42, alpha),
    )
    sh_img = sh_img.filter(ImageFilter.GaussianBlur(radius=3.0 * sc))
    bg_pil.alpha_composite(sh_img)
    d = ImageDraw.Draw(bg_pil)
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=rad_sc, fill=_hex_to_rgba(border_hex))
    d.rounded_rectangle(
        [bx0 + bw_sc, by0 + bw_sc, bx1 - bw_sc, by1 - bw_sc],
        radius=max(2, rad_sc - bw_sc),
        fill=(255, 255, 255, 255),
    )
    return ImageTk.PhotoImage(bg_pil.resize((outer_w, outer_h), Image.Resampling.BOX), master=master), outer_w, outer_h


def _make_sliders_icon(size=(16, 16), color=(51, 65, 85, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(1.3 * scale))
    r = int(1.8 * scale)
    for frac_y, frac_k in ((0.25, 0.35), (0.50, 0.68), (0.75, 0.44)):
        yy = int(h * frac_y)
        kx = int(w * frac_k)
        d.line([(int(w * 0.12), yy), (int(w * 0.88), yy)], fill=color, width=lw)
        d.ellipse([kx - r, yy - r, kx + r, yy + r], fill="#FFFFFF", outline=color, width=lw)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_whatsapp_icon(size=(18, 18), color=(22, 163, 74, 255), master=None):
    """Ícone vetorial do WhatsApp (balão com rabicho + fone estilizado) em 10x LANCZOS."""
    import math
    scale = 10
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # Balão circular com rabicho no canto inferior esquerdo
    cx, cy = w * 0.52, h * 0.47
    r = w * 0.42
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    tail = [
        (cx - 0.89 * r, cy + 0.44 * r),
        (w * 0.08, h * 0.91),
        (cx - 0.40 * r, cy + 0.90 * r),
    ]
    d.polygon(tail, fill=color)

    # Fone branco nítido estilo WhatsApp (arco + pontas auricular/microfone voltadas para dentro)
    lw = max(3, int(round(1.75 * scale)))
    arc_cx, arc_cy = cx + w * 0.12, cy - h * 0.11
    arc_r = w * 0.27
    pts = []
    for i in range(25):
        ang = math.radians(182 - (182 - 92) * (i / 24.0))
        pts.append((arc_cx + arc_r * math.cos(ang), arc_cy + arc_r * math.sin(ang)))
    d.line(pts, fill=(255, 255, 255, 255), width=lw, joint="curve")

    def _cap(p1, p2, cap_w):
        d.line([p1, p2], fill=(255, 255, 255, 255), width=cap_w)
        cr = cap_w / 2.0
        for px, py in (p1, p2):
            d.ellipse([px - cr, py - cr, px + cr, py + cr], fill=(255, 255, 255, 255))

    cap_w = max(3, int(round(2.3 * scale)))
    # Ponta superior (auricular) voltada para dentro-direita
    _cap(pts[0], (pts[0][0] + w * 0.06, pts[0][1] - h * 0.05), cap_w)
    # Ponta inferior (microfone) voltada para cima-esquerda
    _cap(pts[-1], (pts[-1][0] + w * 0.05, pts[-1][1] - h * 0.07), cap_w)

    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_avatar_img(initials: str, size: int = 64, bg_rgba=(11, 27, 51, 255), master=None):
    scale = 8
    S = size * scale
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([0, 0, S - 1, S - 1], fill=bg_rgba)
    font = None
    for fp in (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\arial.ttf"):
        if os.path.exists(fp):
            try:
                font = ImageFont.truetype(fp, int(S * 0.36))
                break
            except Exception:
                pass
    if font is None:
        font = ImageFont.load_default()
    d.text((S / 2.0, S / 2.0), initials.upper()[:2], fill=(255, 255, 255, 255), font=font, anchor="mm")
    return ImageTk.PhotoImage(im.resize((size, size), Image.Resampling.LANCZOS), master=master)


# ─────────────────────────────────────────────────────────────────────────────
# Página Principal: Área Administrativa
# ─────────────────────────────────────────────────────────────────────────────

class AreaAdminPage(tk.Frame):
    """Área Administrativa em largura total, acionada pelo seletor acordeão da Sidebar."""

    _ID_ALIASES = {
        "admin_produtos":        "produtos",
        "admin_cupons":          "cupons",
        "admin_compras":         "compras",
        "admin_clientes":           "clientes",
        "admin_resumo_clientes":    "resumo_clientes",
        "admin_extrato_pagamentos": "extrato_pagamentos",
        "admin_relatorios":         "relatorios",
        "admin_financas":           "financas",
        "admin_carteira":           "carteira",
        "admin_contador":           "contador",
        "admin_usuarios":           "usuarios",
        "admin_pdvs":               "pdvs",
        "admin_historico_login":    "historico_login",
        "area_admin":               "produtos",
    }

    _TITLES = {
        "produtos":            "Cadastro de Produto",
        "categorias":          "Categoria de Produtos",
        "cupons":              "Cupons de Desconto",
        "acompanhar_cupom":    "Acompanhar Cupom",
        "compras":             "Compras da Produção",
        "insumos_cadastrados": "Insumos Cadastrados",
        "clientes":            "Cadastro de Clientes",
        "resumo_clientes":     "Resumo do Cliente",
        "historico_cliente":   "Histórico do Cliente",
        "extrato_pagamentos":  "Extrato Geral de Pagamentos",
        "relatorios":          "Relatório da empresa",
        "financas":            "Finanças da empresa",
        "carteira":            "Carteira · Cartões de Crédito",
        "contador":            "Contador Fiscal",
        "usuarios":            "Usuários do Sistema",
        "pdvs":                "PDVs (Caixas)",
        "historico_login":     "Histórico de Login",
        "verificacao_caixa":   "Verificação do Caixa",
    }

    _CTA_LABELS = {
        "produtos":            "+ Novo Produto",
        "categorias":          "+ NOVA CATEGORIA",
        "cupons":              "+ Novo Cupom",
        "compras":             "+ Nova Compra",
        "insumos_cadastrados": "+ Novo Insumo",
        "clientes":            "+ Novo Cliente",
        "resumo_clientes":     "+ Registrar Pagamento",
        "historico_cliente":   "+ Registrar Pagamento",
        "extrato_pagamentos":  "Exportar CSV",
        "relatorios":          "Exportar CSV",
        "financas":            "+ Lançamento",
        "carteira":            "+ Novo Cartão",
        "contador":            "Exportar Pacote",
        "usuarios":            "+ Novo Usuário",
        "pdvs":                "+ Novo PDV",
        "historico_login":     "Exportar CSV",
    }

    def __init__(self, parent, navigate_callback=None, app=None, initial_item: str | None = "produtos", **kw):
        kw.pop("corner_radius", None)
        kw.pop("fg_color", None)
        super().__init__(parent, bg=COLORS.get("bg_screen", "#F6F4ED"), bd=0, highlightthickness=0, **kw)
        self._nav = navigate_callback or (lambda _: None)
        self._app = app
        self._return_to = "home"
        self._active_item = "produtos"
        self._active_modal = None
        self._active_scrim = None
        self._search_term = ""
        self._cli_filter = "Todos"
        self._cli_status_filter = "Todos"
        self._cli_limite_filter = "Todos"
        self._cli_local_filter = "Todos os bairros"
        self._cli_sort = "padrao"
        self._cli_selected_idx = 0
        self._cli_selected_id = None
        self._cli_filter_panel = None
        self._cli_dropdown_panel = None
        self._avatar_cache = {}
        self._hdr_cta_cache = {}
        self._hdr_hover = None  # "voltar" | "cta" | "extrato" | None
        self._voltar_dy = 0
        self._voltar_target_dy = 0
        self._voltar_anim_job = None
        self._hdr_hits = {}
        self._historico_cliente_row = None
        self._historico_cliente_nome = ""
        self._historico_view = None
        self._resumo_view = None
        self._extrato_view = None
        self._relatorios_view = None
        self._financas_view = None
        self._carteira_view = None
        self._contador_view = None
        self._produtos_view = None
        self._compras_view = None
        self._insumos_view = None
        self._cupons_view = None
        self._acompanhar_cupom_view = None
        self._acompanhar_cupom_data = None
        self._usuarios_view = None
        self._pdvs_view = None
        self._historico_login_view = None
        self._verificacao_caixa_view = None
        self._verificacao_login_event = None
        self._pending_login_user_filter = None
        self._hdr_prod_search_cv = None
        self._hdr_cupom_sel = None
        self._hdr_rel_seg = None
        self._cached_relatorios_view = None
        self._cached_financas_view = None
        self._cached_views = {}
        self._cached_clientes_wrap = None

        self._load_icons()
        self._build_ui()
        self.bind("<Unmap>", lambda _: self.close_active_popups())
        if initial_item:
            self.select_item(initial_item)

    def _load_icons(self):
        self._ico_back = make_chevron_icon((9, 14), master=self)
        self._ico_back_hover = make_chevron_icon((9, 14), color=HEADER_STYLE.get("chevron_hover_rgba", (25, 118, 210, 255)), master=self)
        self._ico_search = _make_search_icon((16, 16), master=self)
        self._ico_pencil = _make_pencil_icon((15, 15), master=self)
        self._ico_pencil_dark_pil = _make_pencil_icon((16, 16), color=(15, 26, 46, 255), return_pil=True)
        self._ico_history_dark_pil = _make_history_icon((15, 15), color=(15, 26, 46, 255), return_pil=True)
        self._ico_trash = _make_trash_icon((14, 14), master=self)
        self._ico_trash_pil = _make_trash_icon((15, 15), color=(220, 38, 38, 255), return_pil=True)
        self._ico_sliders = _make_sliders_icon((17, 17), color=(51, 65, 85, 255), master=self)
        self._ico_sliders_active = _make_sliders_icon((17, 17), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_caret_down = _make_caret_icon("down", (12, 7), color=(100, 116, 139, 255), master=self)
        self._ico_caret_up = _make_caret_icon("up", (12, 7), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_check = _make_check_icon((13, 13), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_wpp = _make_whatsapp_icon((18, 18), master=self)

    def _build_ui(self):
        # ── Cabeçalho único em Canvas atômico (zero rastro/duplicação ao arrastar) ──
        self._hdr_canvas = tk.Canvas(self, bg=_C["bg"], height=59, bd=0, highlightthickness=0)
        self._hdr_canvas.pack(side="top", fill="x")
        self._hdr_canvas.bind("<Configure>", lambda e: self._render_header(e.width))
        self._hdr_canvas.bind("<Motion>", self._on_hdr_motion)
        self._hdr_canvas.bind("<Leave>", lambda _: self._set_hdr_hover(None))
        self._hdr_canvas.bind("<Button-1>", self._on_hdr_click)

        # Área dinâmica de conteúdo em largura total
        self._content_area = tk.Frame(self, bg=COLORS.get("bg_screen", "#F6F4ED"))
        self._content_area.pack(side="top", fill="both", expand=True)

    def _ensure_prod_header_search(self):
        if self._hdr_prod_search_cv is not None:
            return
        cv = tk.Canvas(self._hdr_canvas, height=38, bg=HEADER_STYLE["bg"], bd=0, highlightthickness=0)
        self._hdr_prod_search_cv = cv
        self._hdr_prod_search_refs = {}
        self._hdr_prod_search_focus = False
        self._hdr_prod_search_w = 0
        PH = "Buscar produto por nome, código ou categoria"
        sv = tk.StringVar(value=PH)
        is_ph = [True]
        self._hdr_prod_search_var = sv
        self._hdr_prod_search_ph = PH
        self._hdr_prod_search_is_ph = is_ph

        def _redraw_sbox(w: int | None = None):
            sw = int(w or cv.winfo_width() or 520)
            if sw < 120:
                sw = 520
            cv.delete("all")
            focused = self._hdr_prod_search_focus
            bcol = _hex_to_rgba("#14532D" if focused else "#CBD5E1")
            bpx = 1.3 if focused else 1.15
            key = ("sbox", sw, focused)
            if key not in self._hdr_prod_search_refs:
                if len(self._hdr_prod_search_refs) > 24:
                    self._hdr_prod_search_refs.clear()
                self._hdr_prod_search_refs[key] = ImageTk.PhotoImage(
                    _make_box_pil(sw, 38, 9, (255, 255, 255, 255), bcol, border_px=bpx),
                    master=cv,
                )
            cv.create_image(0, 0, image=self._hdr_prod_search_refs[key], anchor="nw")
            cv.create_image(sw - 14, 19, image=self._ico_search, anchor="e")

        cv.bind("<Configure>", lambda e: _redraw_sbox(e.width))
        ent = tk.Entry(
            cv,
            textvariable=sv,
            font=_get_font(10),
            fg="#64748B",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground="#14532D",
        )
        ent.place(x=14, y=7, relwidth=1.0, width=-48, height=24)
        self._hdr_prod_search_ent = ent

        def _on_fin(_=None):
            self._hdr_prod_search_focus = True
            _redraw_sbox()
            if is_ph[0]:
                is_ph[0] = False
                ent.configure(fg="#0B1B33")
                sv.set("")

        def _on_fout(_=None):
            self._hdr_prod_search_focus = False
            _redraw_sbox()
            if not sv.get().strip():
                is_ph[0] = True
                ent.configure(fg="#64748B")
                sv.set(PH)

        def _on_change(*_):
            if is_ph[0]:
                return
            term = sv.get().strip()
            self._search_term = term.lower()
            if getattr(self, "_produtos_view", None) is not None:
                self._produtos_view.set_search(term)

        cv.bind("<Button-1>", lambda _e: ent.focus_set())
        ent.bind("<FocusIn>", _on_fin)
        ent.bind("<FocusOut>", _on_fout)
        sv.trace_add("write", _on_change)

        def _reset_search():
            is_ph[0] = True
            self._hdr_prod_search_focus = False
            ent.configure(fg="#64748B")
            sv.set(PH)
            _redraw_sbox()

        self._reset_prod_header_search = _reset_search
        _redraw_sbox(520)

    def _get_hdr_cta_img(self, text: str, hovered: bool):
        font_tuple = _get_font(10.5, "bold")
        try:
            tw = int(tkfont.Font(font=font_tuple, root=self).measure(text))
        except Exception:
            pil_font = _get_pil_font(font_tuple)
            tb = ImageDraw.Draw(Image.new("RGBA", (4, 4))).textbbox((0, 0), text, font=pil_font)
            tw = max(0, tb[2] - tb[0])
        bw = max(152, tw + 38)
        bh = 40
        bg_hex = _C["primary_hover"] if hovered else _C["primary"]
        key = (bw, bh, bg_hex)
        if key not in self._hdr_cta_cache:
            comp = _make_box_pil(bw, bh, 9, _hex_to_rgba(bg_hex))
            self._hdr_cta_cache[key] = ImageTk.PhotoImage(comp, master=self)
        return self._hdr_cta_cache[key], bw, bh, font_tuple

    def _render_header(self, width: int | None = None):
        c = self._hdr_canvas
        w = int(width or c.winfo_width() or 1216)
        if w < 100:
            w = 1216
        rv_pre = getattr(self, "_relatorios_view", None)
        fv_pre = getattr(self, "_financas_view", None)
        cv_pre = getattr(self, "_contador_view", None)
        active_gv_pre = rv_pre if self._active_item == "relatorios" else (fv_pre if self._active_item == "financas" else (cv_pre if self._active_item == "contador" else None))
        vdy = getattr(self, "_voltar_dy", 0)
        in_prod_form = (
            self._active_item == "produtos"
            and getattr(self, "_produtos_view", None) is not None
            and self._produtos_view.is_form_open()
        )
        uv_pre = getattr(self, "_usuarios_view", None)
        in_user_form = (
            self._active_item == "usuarios"
            and uv_pre is not None
            and uv_pre.is_form_open()
        )
        is_user_edit = in_user_form and uv_pre.is_editing_user()
        pv_pre = getattr(self, "_pdvs_view", None)
        in_pdv_form = (
            self._active_item == "pdvs"
            and pv_pre is not None
            and pv_pre.is_form_open()
        )
        is_pdv_edit = in_pdv_form and pv_pre.is_editing_pdv()
        in_contador_creds = (
            self._active_item == "contador"
            and cv_pre is not None
            and cv_pre.is_creds_open()
        )
        sig = (
            w,
            self._active_item,
            self._hdr_hover,
            vdy,
            in_prod_form,
            in_user_form,
            is_user_edit,
            in_pdv_form,
            is_pdv_edit,
            in_contador_creds,
            getattr(self, "_historico_cliente_nome", ""),
            str((getattr(self, "_verificacao_login_event", None) or {}).get("usuario_nome") or ""),
            str((getattr(self, "_acompanhar_cupom_data", None) or {}).get("codigo") or ""),
            bool((getattr(self, "_acompanhar_cupom_data", None) or {}).get("ativo", True)),
            getattr(active_gv_pre, "_preset_label", getattr(active_gv_pre, "_preset", None)) if active_gv_pre is not None else None,
            getattr(active_gv_pre, "_date_start", getattr(active_gv_pre, "_dt_ini", None)) if active_gv_pre is not None else None,
            getattr(active_gv_pre, "_date_end", getattr(active_gv_pre, "_dt_fim", None)) if active_gv_pre is not None else None,
        )
        if sig == getattr(self, "_last_hdr_sig", None) and getattr(self, "_hdr_hits", None):
            return
        self._last_hdr_sig = sig

        c.delete("all")
        c.create_rectangle(0, 0, w, 58, fill=HEADER_STYLE["bg"], outline="")

        voltar_w = HEADER_STYLE["back_width"]
        hov_v = (self._hdr_hover == "voltar")
        c.create_image(20, 29 + vdy, image=self._ico_back_hover if hov_v else self._ico_back, anchor="center", tags=("voltar_lift",))
        c.create_text(
            36, 21 + vdy, text="VOLTAR", font=get_header_font(10.5, "semibold"),
            fill=HEADER_STYLE["voltar_hover_fg"] if hov_v else HEADER_STYLE["voltar_fg"], anchor="w", tags=("voltar_lift",),
        )
        c.create_text(
            36, 39 + vdy, text="(SHIFT + ESC)", font=get_header_font(9),
            fill=HEADER_STYLE["shortcut_hover_fg"] if hov_v else HEADER_STYLE["shortcut_fg"], anchor="w", tags=("voltar_lift",),
        )

        c.create_line(voltar_w, 12, voltar_w, 46, fill=HEADER_STYLE["divider"], width=1)

        title = self._TITLES.get(self._active_item, "Área Administrativa")
        if in_user_form:
            title = "Editar Usuário" if is_user_edit else "Novo Usuário"
        elif in_pdv_form:
            title = "Editar PDV" if is_pdv_edit else "Novo PDV"
        elif in_contador_creds:
            title = "Credenciais NFC-e"
        elif self._active_item == "verificacao_caixa" and getattr(self, "_verificacao_login_event", None):
            un = str(self._verificacao_login_event.get("usuario_nome") or "").strip()
            title = f"Verificação do Caixa — {un}" if un else "Verificação do Caixa"
        elif self._active_item == "historico_cliente" and getattr(self, "_historico_cliente_nome", ""):
            title = f"Histórico do Cliente - {self._historico_cliente_nome}"
        elif self._active_item == "acompanhar_cupom" and getattr(self, "_acompanhar_cupom_data", None):
            title = f"Acompanhar — {str(self._acompanhar_cupom_data.get('codigo') or 'CUPOM').upper()}"
        if self._active_item in ("relatorios", "financas") or (self._active_item == "contador" and not in_contador_creds):
            c.create_text(voltar_w + 20, 19, text=title, font=get_header_font(14.5, "bold"), fill=HEADER_STYLE["title_fg"], anchor="w")
        elif self._active_item != "produtos" or in_prod_form:
            c.create_text(voltar_w + 20, 29, text=title, font=get_header_font(15, "bold"), fill=HEADER_STYLE["title_fg"], anchor="w")

        if self._active_item != "acompanhar_cupom" and getattr(self, "_hdr_cupom_sel", None) is not None:
            try:
                self._hdr_cupom_sel.close_popup(redraw=False)
                self._hdr_cupom_sel.place_forget()
            except Exception:
                pass
        if (self._active_item not in ("relatorios", "financas", "contador") or in_contador_creds) and getattr(self, "_hdr_rel_seg", None) is not None:
            try:
                self._hdr_rel_seg.place_forget()
            except Exception:
                pass

        cta_txt = self._CTA_LABELS.get(self._active_item, "+ NOVO")
        if self._active_item == "acompanhar_cupom":
            if self._hdr_prod_search_cv is not None:
                self._hdr_prod_search_cv.place_forget()
            cup_d = getattr(self, "_acompanhar_cupom_data", None) or {}
            is_at = bool(cup_d.get("ativo", True))
            st_txt = "Ativo" if is_at else "Inativo"
            try:
                tw_title = int(tkfont.Font(font=get_header_font(15, "bold"), root=self).measure(title))
            except Exception:
                tw_title = len(title) * 9
            st_font = _get_font(8.8, "semibold")
            try:
                st_tw = int(tkfont.Font(font=st_font, root=self).measure(st_txt))
            except Exception:
                st_tw = 40
            sbw = st_tw + 20
            sbh = 24
            sx0 = voltar_w + 20 + tw_title + 12
            sy0 = (58 - sbh) // 2 + 1
            s_bg = "#EFF6F2" if is_at else "#FEF3C7"
            s_bd = "#A7F3D0" if is_at else "#FCD34D"
            s_fg = "#14532D" if is_at else "#92400E"
            skey = ("cup_st", st_txt, sbw)
            if skey not in self._hdr_cta_cache:
                self._hdr_cta_cache[skey] = ImageTk.PhotoImage(
                    _make_box_pil(sbw, sbh, 12, _hex_to_rgba(s_bg), _hex_to_rgba(s_bd), border_px=1.0),
                    master=self,
                )
            c.create_image(sx0, sy0, image=self._hdr_cta_cache[skey], anchor="nw")
            c.create_text(sx0 + sbw / 2.0, sy0 + sbh / 2.0 - 0.5, text=st_txt, font=st_font, fill=s_fg, anchor="center")

            # Botão Atualizar
            up_txt = "Atualizar"
            up_font = _get_font(9.5, "semibold")
            try:
                tw_u = int(tkfont.Font(font=up_font, root=self).measure(up_txt))
            except Exception:
                tw_u = 64
            ubw = max(92, tw_u + 28)
            ubh = 36
            ubx = max(sx0 + sbw + 180, w - 20 - ubw)
            uby = (58 - ubh) // 2
            ubg = _C["hover"] if self._hdr_hover == "atualizar_cupom" else "#FFFFFF"
            ukey = ("cup_upd", ubw, ubh, ubg)
            if ukey not in self._hdr_cta_cache:
                self._hdr_cta_cache[ukey] = ImageTk.PhotoImage(
                    _make_box_pil(ubw, ubh, 8, _hex_to_rgba(ubg), (203, 213, 225, 255), border_px=1.1),
                    master=self,
                )
            c.create_image(ubx, uby, image=self._hdr_cta_cache[ukey], anchor="nw")
            c.create_text(ubx + ubw / 2.0, uby + ubh / 2.0 - 0.5, text=up_txt, font=up_font, fill="#1E293B", anchor="center")

            # Seletor de cupom no cabeçalho
            self._ensure_hdr_cupom_select()
            sel_w = min(310, max(190, ubx - (sx0 + sbw + 24) - 10))
            if self._hdr_cupom_sel is not None:
                self._hdr_cupom_sel.place(x=ubx - 10 - sel_w, y=(58 - 36) // 2, width=sel_w, height=36)

            self._hdr_hits = {
                "voltar": (0, 0, voltar_w, 58),
                "atualizar_cupom": (ubx, uby, ubx + ubw, uby + ubh),
            }
        elif (
            (self._active_item == "produtos" and in_prod_form)
            or (self._active_item == "usuarios" and in_user_form)
            or (self._active_item == "pdvs" and in_pdv_form)
            or in_contador_creds
            or (self._active_item == "verificacao_caixa")
        ):
            if self._hdr_prod_search_cv is not None:
                self._hdr_prod_search_cv.place_forget()
            self._hdr_hits = {
                "voltar": (0, 0, voltar_w, 58),
            }
        elif self._active_item == "produtos":
            self._ensure_prod_header_search()
            cta_font = _get_font(10.5, "bold")
            try:
                tw_c = int(tkfont.Font(font=cta_font, root=self).measure(cta_txt))
            except Exception:
                tw_c = len(cta_txt) * 8
            bw = max(148, tw_c + 36)
            bh = 40
            if self._active_item in ("relatorios", "financas"):
                cbg = _C["primary_hover"] if self._hdr_hover == "cta" else _C["primary"]
            else:
                cbg = "#166534" if self._hdr_hover == "cta" else "#14532D"
            ckey = ("prod_cta", bw, bh, cbg)
            if ckey not in self._hdr_cta_cache:
                self._hdr_cta_cache[ckey] = ImageTk.PhotoImage(_make_box_pil(bw, bh, 9, _hex_to_rgba(cbg)), master=self)
            bx = max(voltar_w + 280, w - 20 - bw)
            by = (58 - bh) // 2
            c.create_image(bx, by, image=self._hdr_cta_cache[ckey], anchor="nw")
            c.create_text(bx + bw / 2.0, by + bh / 2.0 - 1.5, text=cta_txt, font=cta_font, fill="#FFFFFF", anchor="center")

            sx = voltar_w + 18
            sw = min(680, max(220, bx - sx - 24))
            self._hdr_prod_search_cv.place(x=sx, y=10, width=sw, height=38)
            self._hdr_hits = {
                "voltar": (0, 0, voltar_w, 58),
                "cta": (bx, by, bx + bw, by + bh),
            }
        elif self._active_item == "compras":
            if self._hdr_prod_search_cv is not None:
                self._hdr_prod_search_cv.place_forget()
            cta_font = _get_font(10, "bold")
            try:
                tw_c = int(tkfont.Font(font=cta_font, root=self).measure(cta_txt))
            except Exception:
                tw_c = len(cta_txt) * 8
            bw = max(136, tw_c + 34)
            bh = 38
            if self._active_item in ("relatorios", "financas"):
                cbg = _C["primary_hover"] if self._hdr_hover == "cta" else _C["primary"]
            else:
                cbg = "#166534" if self._hdr_hover == "cta" else "#14532D"
            ckey = ("cmp_cta", bw, bh, cbg)
            if ckey not in self._hdr_cta_cache:
                self._hdr_cta_cache[ckey] = ImageTk.PhotoImage(_make_box_pil(bw, bh, 8, _hex_to_rgba(cbg)), master=self)
            bx = max(voltar_w + 200, w - 20 - bw)
            by = (58 - bh) // 2
            c.create_image(bx, by, image=self._hdr_cta_cache[ckey], anchor="nw")
            c.create_text(bx + bw / 2.0, by + bh / 2.0 - 1.0, text=cta_txt, font=cta_font, fill="#FFFFFF", anchor="center")

            ins_txt = "Insumos Cadastrados"
            ins_font = _get_font(9.8, "semibold")
            try:
                tw_i = int(tkfont.Font(font=ins_font, root=self).measure(ins_txt))
            except Exception:
                tw_i = len(ins_txt) * 7
            ibw = max(148, tw_i + 28)
            ibh = 38
            ibx = max(voltar_w + 180, bx - 10 - ibw)
            iby = (58 - ibh) // 2
            ibg = _C["hover"] if self._hdr_hover == "insumos_cadastrados" else "#FFFFFF"
            ikey = ("cmp_ins", ibw, ibh, ibg)
            if ikey not in self._hdr_cta_cache:
                self._hdr_cta_cache[ikey] = ImageTk.PhotoImage(
                    _make_box_pil(ibw, ibh, 8, _hex_to_rgba(ibg), (203, 213, 225, 255), border_px=1.15),
                    master=self,
                )
            c.create_image(ibx, iby, image=self._hdr_cta_cache[ikey], anchor="nw")
            c.create_text(ibx + ibw / 2.0, iby + ibh / 2.0 - 1.0, text=ins_txt, font=ins_font, fill="#1E293B", anchor="center")

            self._hdr_hits = {
                "voltar": (0, 0, voltar_w, 58),
                "cta": (bx, by, bx + bw, by + bh),
                "insumos_cadastrados": (ibx, iby, ibx + ibw, iby + ibh),
            }
        elif self._active_item in ("insumos_cadastrados", "cupons"):
            if self._hdr_prod_search_cv is not None:
                self._hdr_prod_search_cv.place_forget()
            cta_font = _get_font(10, "bold")
            try:
                tw_c = int(tkfont.Font(font=cta_font, root=self).measure(cta_txt))
            except Exception:
                tw_c = len(cta_txt) * 8
            bw = max(136, tw_c + 34)
            bh = 38
            if self._active_item in ("relatorios", "financas"):
                cbg = _C["primary_hover"] if self._hdr_hover == "cta" else _C["primary"]
            else:
                cbg = "#166534" if self._hdr_hover == "cta" else "#14532D"
            ckey = ("emerald_cta", self._active_item, bw, bh, cbg)
            if ckey not in self._hdr_cta_cache:
                self._hdr_cta_cache[ckey] = ImageTk.PhotoImage(_make_box_pil(bw, bh, 8, _hex_to_rgba(cbg)), master=self)
            bx = max(voltar_w + 200, w - 20 - bw)
            by = (58 - bh) // 2
            c.create_image(bx, by, image=self._hdr_cta_cache[ckey], anchor="nw")
            c.create_text(bx + bw / 2.0, by + bh / 2.0 - 1.0, text=cta_txt, font=cta_font, fill="#FFFFFF", anchor="center")
            self._hdr_hits = {
                "voltar": (0, 0, voltar_w, 58),
                "cta": (bx, by, bx + bw, by + bh),
            }
        elif self._active_item in ("extrato_pagamentos", "relatorios", "financas", "contador"):
            if self._hdr_prod_search_cv is not None:
                self._hdr_prod_search_cv.place_forget()
            from pages.extrato_pagamentos import _make_printer_outline_icon
            from pages.resumo_clientes import _make_export_icon
            if not hasattr(self, "_ico_export_white"):
                self._ico_export_white = _make_export_icon((15, 15), color=(255, 255, 255, 255), master=self)
            if not hasattr(self, "_ico_print_dark"):
                self._ico_print_dark = _make_printer_outline_icon((15, 15), color=(30, 41, 59, 255), master=self)
            cta_font = _get_font(10.5, "bold")
            try:
                tw_c = int(tkfont.Font(font=cta_font, root=self).measure(cta_txt))
            except Exception:
                tw_c = len(cta_txt) * 8
            is_fin = (self._active_item == "financas")
            bw = max(144, (tw_c + 34) if is_fin else (tw_c + 15 + 8 + 30))
            bh = 40
            if self._active_item in ("relatorios", "financas", "contador"):
                cbg = _C["primary_hover"] if self._hdr_hover == "cta" else _C["primary"]
            else:
                cbg = "#166534" if self._hdr_hover == "cta" else "#14532D"
            ckey = ("ext_csv", bw, bh, cbg)
            if ckey not in self._hdr_cta_cache:
                self._hdr_cta_cache[ckey] = ImageTk.PhotoImage(_make_box_pil(bw, bh, 9, _hex_to_rgba(cbg)), master=self)
            bx = max(voltar_w + 180, w - 20 - bw)
            by = (58 - bh) // 2
            c.create_image(bx, by, image=self._hdr_cta_cache[ckey], anchor="nw")
            if is_fin:
                c.create_text(bx + bw / 2.0, by + bh / 2.0 - 1.5, text=cta_txt, font=cta_font, fill="#FFFFFF", anchor="center")
            else:
                cix = bx + (bw - (15 + 8 + tw_c)) / 2.0
                c.create_image(cix + 7.5, by + bh / 2.0, image=self._ico_export_white, anchor="center")
                c.create_text(cix + 23, by + bh / 2.0 - 1.5, text=cta_txt, font=cta_font, fill="#FFFFFF", anchor="w")

            if self._active_item in ("relatorios", "financas", "contador"):
                rv = getattr(
                    self,
                    "_relatorios_view" if self._active_item == "relatorios" else (
                        "_financas_view" if self._active_item == "financas" else "_contador_view"
                    ),
                    None,
                )
                if self._active_item in ("relatorios", "contador"):
                    cur_preset = getattr(rv, "_preset_label", "Últimos 7 dias" if self._active_item == "relatorios" else "Mês atual")
                else:
                    cur_preset = getattr(rv, "_preset", "Últimos 7 dias")
                    if cur_preset == "Custom":
                        cur_preset = "Personalizar"

                if self._hdr_rel_seg is None or not self._hdr_rel_seg.winfo_exists():
                    from pages.relatorios_gestao import _SegmentedPeriodBar

                    def _on_seg(lbl: str):
                        v = getattr(
                            self,
                            "_relatorios_view" if self._active_item == "relatorios" else (
                                "_financas_view" if self._active_item == "financas" else "_contador_view"
                            ),
                            None,
                        )
                        if v is not None:
                            v._on_segmented_period_click(lbl)

                    self._hdr_rel_seg = _SegmentedPeriodBar(
                        c,
                        on_select=_on_seg,
                        active=cur_preset,
                        screen_bg=HEADER_STYLE["bg"],
                    )
                if rv is not None:
                    rv._seg_bar = self._hdr_rel_seg
                    self._hdr_rel_seg.set_active(cur_preset)

                seg_w = int(self._hdr_rel_seg.cget("width"))
                seg_h = int(self._hdr_rel_seg.cget("height"))
                seg_x = max(voltar_w + 220, bx - 12 - seg_w)
                seg_y = (58 - seg_h) // 2
                self._hdr_rel_seg_rect = (seg_x, seg_y, seg_w, seg_h)
                self._hdr_rel_seg.place(in_=c, x=seg_x, y=seg_y)

                if self._active_item in ("relatorios", "financas", "contador"):
                    default_sub = (
                        "Relatório completo (7 dias) de desempenho, evolução diária, produtos vendidos e despesas."
                        if self._active_item == "relatorios"
                        else (
                            "Despesas fixas, operacionais, temporárias, fatura e resultado líquido (últimos 7 dias)."
                            if self._active_item == "financas"
                            else "Controle fiscal NFC-e, limite anual MEI e exportação de XMLs/CSV para contabilidade."
                        )
                    )
                    sub_raw = (
                        rv.get_period_subtitle()
                        if rv is not None and hasattr(rv, "get_period_subtitle")
                        else default_sub
                    )
                    sub_font = _get_font(8.6)
                    avail_sub = seg_x - (voltar_w + 20) - 16
                    if avail_sub >= 120:
                        sub_cache = getattr(self, "_hdr_sub_cache", None)
                        if sub_cache is None:
                            sub_cache = {}
                            self._hdr_sub_cache = sub_cache
                        ck_sub = (sub_raw, avail_sub // 6)
                        sub_txt = sub_cache.get(ck_sub)
                        if sub_txt is None:
                            sub_txt = sub_raw
                            try:
                                f_sub = getattr(self, "_hdr_sub_tkf", None)
                                if f_sub is None:
                                    f_sub = tkfont.Font(font=sub_font, root=self)
                                    self._hdr_sub_tkf = f_sub
                                if f_sub.measure(sub_txt) > avail_sub:
                                    lo, hi = 12, len(sub_txt)
                                    while lo < hi:
                                        mid = (lo + hi + 1) // 2
                                        if f_sub.measure(sub_txt[:mid].rstrip() + "…") <= avail_sub:
                                            lo = mid
                                        else:
                                            hi = mid - 1
                                    sub_txt = sub_txt[:lo].rstrip() + "…"
                            except Exception:
                                pass
                            if len(sub_cache) > 64:
                                sub_cache.clear()
                            sub_cache[ck_sub] = sub_txt
                        c.create_text(voltar_w + 20, 41, text=sub_txt, font=sub_font, fill="#64748B", anchor="w")

                self._hdr_hits = {
                    "voltar": (0, 0, voltar_w, 58),
                    "cta": (bx, by, bx + bw, by + bh),
                }
            else:
                pr_txt = "Imprimir DRE" if self._active_item == "financas" else "Imprimir Extrato"
                pr_font = _get_font(10, "semibold")
                try:
                    tw_p = int(tkfont.Font(font=pr_font, root=self).measure(pr_txt))
                except Exception:
                    tw_p = len(pr_txt) * 7
                pbw = tw_p + 15 + 8 + 30
                pbh = 40
                pbx = max(voltar_w + 180, bx - 10 - pbw)
                pby = (58 - pbh) // 2
                pbg = _C["hover"] if self._hdr_hover == "imprimir_extrato" else "#FFFFFF"
                pkey = ("ext_print", pbw, pbh, pbg)
                if pkey not in self._hdr_cta_cache:
                    self._hdr_cta_cache[pkey] = ImageTk.PhotoImage(
                        _make_box_pil(pbw, pbh, 9, _hex_to_rgba(pbg), (184, 196, 212, 255), border_px=1.2),
                        master=self,
                    )
                c.create_image(pbx, pby, image=self._hdr_cta_cache[pkey], anchor="nw")
                pix0 = pbx + (pbw - (15 + 8 + tw_p)) / 2.0
                c.create_image(pix0 + 7.5, pby + pbh / 2.0, image=self._ico_print_dark, anchor="center")
                c.create_text(pix0 + 23, pby + pbh / 2.0 - 1.5, text=pr_txt, font=pr_font, fill="#1E293B", anchor="w")
                self._hdr_hits = {
                    "voltar": (0, 0, voltar_w, 58),
                    "cta": (bx, by, bx + bw, by + bh),
                    "imprimir_extrato": (pbx, pby, pbx + pbw, pby + pbh),
                }
        else:
            if self._hdr_prod_search_cv is not None:
                self._hdr_prod_search_cv.place_forget()
            cta_img, bw, bh, cta_font = self._get_hdr_cta_img(cta_txt, self._hdr_hover == "cta")
            bx = max(voltar_w + 180, w - 20 - bw)
            by = (58 - bh) // 2
            c.create_image(bx, by, image=cta_img, anchor="nw")
            c.create_text(bx + bw / 2.0, by + bh / 2.0 - 1.5, text=cta_txt, font=cta_font, fill="#FFFFFF", anchor="center")

            self._hdr_hits = {
                "voltar": (0, 0, voltar_w, 58),
                "cta": (bx, by, bx + bw, by + bh),
            }

        if self._active_item == "historico_cliente":
            ext_txt = "Extrato de Pagamentos"
            ext_font = _get_font(10, "semibold")
            try:
                tw_e = int(tkfont.Font(font=ext_font, root=self).measure(ext_txt))
            except Exception:
                tw_e = len(ext_txt) * 7
            if not hasattr(self, "_ico_extrato"):
                from pages.historico_cliente import _make_receipt_icon
                self._ico_extrato = _make_receipt_icon((15, 15), color=_hex_to_rgba("#1E293B"), master=self)
            ebw = tw_e + 15 + 8 + 32
            ebh = 40
            ebx = max(voltar_w + 180, bx - 10 - ebw)
            eby = (58 - ebh) // 2
            ebg = _C["hover"] if self._hdr_hover == "extrato" else "#FFFFFF"
            ekey = ("extrato", ebw, ebh, ebg)
            if ekey not in self._hdr_cta_cache:
                comp_e = _make_box_pil(ebw, ebh, 9, _hex_to_rgba(ebg), (184, 196, 212, 255), border_px=1.2)
                self._hdr_cta_cache[ekey] = ImageTk.PhotoImage(comp_e, master=self)
            c.create_image(ebx, eby, image=self._hdr_cta_cache[ekey], anchor="nw")
            ix0 = ebx + (ebw - (15 + 8 + tw_e)) / 2.0
            c.create_image(ix0 + 7.5, eby + ebh / 2.0, image=self._ico_extrato, anchor="center")
            c.create_text(ix0 + 23, eby + ebh / 2.0 - 1.5, text=ext_txt, font=ext_font, fill="#1E293B", anchor="w")
            self._hdr_hits["extrato"] = (ebx, eby, ebx + ebw, eby + ebh)

        c.create_line(0, 58, w, 58, fill=HEADER_STYLE["divider"], width=1)

    def _step_voltar_jump(self):
        if getattr(self, "_voltar_anim_job", None) is not None:
            try:
                self.after_cancel(self._voltar_anim_job)
            except Exception:
                pass
            self._voltar_anim_job = None
        if not self.winfo_exists():
            return
        diff = self._voltar_target_dy - self._voltar_dy
        if diff == 0:
            return
        step = -1 if diff < 0 else 1
        self._hdr_canvas.move("voltar_lift", 0, step)
        self._voltar_dy += step
        if self._voltar_dy != self._voltar_target_dy:
            self._voltar_anim_job = self.after(14, self._step_voltar_jump)

    def _set_hdr_hover(self, target):
        if target == self._hdr_hover:
            return
        prev = self._hdr_hover
        self._hdr_hover = target
        self._hdr_canvas.configure(cursor="hand2" if target else "")
        if target == "voltar" or prev == "voltar":
            self._voltar_target_dy = -3 if target == "voltar" else 0
        self._render_header()
        if self._voltar_dy != self._voltar_target_dy:
            self._step_voltar_jump()

    def _on_hdr_motion(self, event):
        x, y = event.x, event.y
        hit = None
        for name, (x1, y1, x2, y2) in self._hdr_hits.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                hit = name
                break
        self._set_hdr_hover(hit)

    def _on_hdr_click(self, event):
        x, y = event.x, event.y
        for name, (x1, y1, x2, y2) in self._hdr_hits.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                if name == "voltar":
                    self._on_voltar()
                elif name == "cta":
                    self._on_new_clicked()
                elif name == "extrato" and getattr(self, "_historico_view", None) is not None:
                    self._historico_view.open_extrato_modal()
                elif name == "imprimir_extrato":
                    if self._active_item == "extrato_pagamentos" and getattr(self, "_extrato_view", None) is not None:
                        self._extrato_view.open_print_action()
                    elif self._active_item == "relatorios" and getattr(self, "_relatorios_view", None) is not None:
                        self._relatorios_view.print_report()
                    elif self._active_item == "financas" and getattr(self, "_financas_view", None) is not None:
                        self._financas_view.print_dre()
                elif name == "insumos_cadastrados" and getattr(self, "_compras_view", None) is not None:
                    self.select_item("insumos_cadastrados")
                elif name == "atualizar_cupom" and getattr(self, "_acompanhar_cupom_view", None) is not None:
                    self._acompanhar_cupom_view.refresh_data()
                    self._acompanhar_cupom_data = dict(self._acompanhar_cupom_view._cupom)
                    self._ensure_hdr_cupom_select()
                    self._render_header()
                return

    # ── Seleção de Sub-tela e Atualização de Dados ───────────────────────────

    def set_initial_state(self, page_id: str):
        """Abre diretamente na opção selecionada no menu lateral."""
        item_id = self._ID_ALIASES.get(page_id, page_id)
        if item_id not in self._TITLES:
            item_id = "produtos"
        self.select_item(item_id)

    def select_item(self, item_id: str):
        """Seleciona a seção ativa e atualiza a área de conteúdo."""
        item_id = self._ID_ALIASES.get(item_id, item_id)
        self.close_active_popups()
        self._active_item = item_id
        self._search_term = ""
        if item_id == "produtos" and hasattr(self, "_reset_prod_header_search"):
            self._reset_prod_header_search()
        self._render_active_content()
        self._render_header()

    def refresh_data(self):
        """Recarrega a listagem ativa ao reentrar na Área Administrativa."""
        self._render_active_content()

    def force_immediate_responsive_layout(self, w: int = None, h: int = None, fast_only: bool = False):
        """Sincroniza imediatamente o cabeçalho e os cards durante resize e maximização."""
        try:
            hdr_w = int(self._hdr_canvas.winfo_width() or w or 0)
            if hdr_w > 120:
                self._render_header(hdr_w)
            active_gv = (
                getattr(self, "_relatorios_view", None)
                if self._active_item == "relatorios"
                else (
                    getattr(self, "_financas_view", None)
                    if self._active_item == "financas"
                    else (
                        getattr(self, "_contador_view", None)
                        if self._active_item == "contador"
                        else (getattr(self, "_carteira_view", None) if self._active_item == "carteira" else None)
                    )
                )
            )
            if active_gv is not None:
                if self._active_item in ("contador", "carteira") and hasattr(active_gv, "force_immediate_responsive_layout"):
                    active_gv.force_immediate_responsive_layout(fast_only=fast_only)
                    return
                try:
                    adm_w = int(self.winfo_width() or 0)
                    cv_g = getattr(active_gv, "_cv", None)
                    if adm_w > 240 and cv_g is not None and cv_g.winfo_exists():
                        if hasattr(cv_g, "refresh_scrollregion"):
                            cv_g.refresh_scrollregion()
                        else:
                            sb_w = 14 if self._active_item == "relatorios" else 12
                            target_cw = max(200, adm_w - sb_w)
                            if self._active_item == "relatorios" and hasattr(active_gv, "_win_id"):
                                if getattr(active_gv, "_last_scroll_w", 0) != target_cw:
                                    active_gv._last_scroll_w = target_cw
                                    cv_g.itemconfigure(active_gv._win_id, width=target_cw)
                            elif self._active_item == "financas" and hasattr(active_gv, "_body_win"):
                                if getattr(active_gv, "_last_scroll_w", 0) != target_cw:
                                    active_gv._last_scroll_w = target_cw
                                    cv_g.itemconfig(active_gv._body_win, width=target_cw)
                    if not fast_only:
                        active_gv.update_idletasks()
                except Exception:
                    pass
                cb = getattr(active_gv, "_reposition_period_cb", None)
                s_rect = getattr(self, "_hdr_rel_seg_rect", None)
                if cb is not None and s_rect is not None:
                    sx, sy, sw_s, sh_s = s_rect
                    ch = self._hdr_canvas
                    pop_w_ref = int(getattr(active_gv, "_period_pop_w", 432))
                    cb(None, anchor_override=(ch.winfo_rootx() + sx + sw_s - pop_w_ref, ch.winfo_rooty() + sy + sh_s + 8))
            elif self._active_item == "produtos" and getattr(self, "_produtos_view", None) is not None:
                fv = getattr(self._produtos_view, "_form_view", None)
                if self._produtos_view.is_form_open() and fv is not None and hasattr(fv, "_cv"):
                    cw = int(self.winfo_width() or w or 0)
                    if cw > 240:
                        if hasattr(fv._cv, "refresh_scrollregion"):
                            fv._cv.refresh_scrollregion()
                        elif hasattr(fv, "_win_id"):
                            fv._cv.itemconfig(fv._win_id, width=max(200, cw - 14))
        except Exception:
            pass

    def set_return_to(self, page_id: str):
        self._return_to = page_id or "home"

    def open_historico_cliente(self, cliente_row: dict, return_item: str | None = None):
        """Abre a página completa 'Histórico do Cliente - Nome' a partir do Resumo ou Cadastro Cliente."""
        self._historico_return_item = (
            return_item
            or (self._active_item if self._active_item in ("clientes", "resumo_clientes") else "resumo_clientes")
        )
        self._historico_cliente_row = dict(cliente_row or {})
        self._historico_cliente_nome = str(self._historico_cliente_row.get("nome") or "Cliente").strip()
        self.select_item("historico_cliente")

    def _ensure_hdr_cupom_select(self):
        from pages.cadastro_produtos import _RoundedSelect
        all_c = get_all_cupons(force_reload=False) or []
        opts = [
            (str(c.get("id") or c.get("codigo")), f"{c.get('codigo')} — {c.get('categoria')}")
            for c in all_c if isinstance(c, dict) and c.get("codigo")
        ]
        cur_d = getattr(self, "_acompanhar_cupom_data", None) or {}
        cur_k = str(cur_d.get("id") or cur_d.get("codigo") or "")

        def _on_pick(new_k: str):
            for c_row in get_all_cupons(force_reload=True):
                if str(c_row.get("id") or c_row.get("codigo")) == new_k:
                    self._acompanhar_cupom_data = dict(c_row)
                    if getattr(self, "_acompanhar_cupom_view", None) is not None:
                        self._acompanhar_cupom_view.load_cupom(c_row)
                    self._render_header()
                    break

        if self._hdr_cupom_sel is None or not self._hdr_cupom_sel.winfo_exists():
            self._hdr_cupom_sel = _RoundedSelect(
                self._hdr_canvas,
                options=opts,
                selected_key=cur_k,
                height=36,
                radius=8,
                bg_outer=HEADER_STYLE["bg"],
                on_change=_on_pick,
            )
        else:
            self._hdr_cupom_sel._items = list(opts)
            self._hdr_cupom_sel.set(cur_k)

    def open_acompanhar_cupom(self, cupom: dict):
        self._acompanhar_cupom_data = dict(cupom or {})
        self.select_item("acompanhar_cupom")
        self._ensure_hdr_cupom_select()
        self._render_header()

    def open_verificacao_caixa(self, login_event: dict | None = None):
        self._verificacao_login_event = dict(login_event or {})
        self.select_item("verificacao_caixa")

    def _on_voltar(self):
        if self._active_item == "acompanhar_cupom":
            self.select_item("cupons")
            return
        if self._active_item == "insumos_cadastrados":
            self.select_item("compras")
            return
        if self._active_item == "verificacao_caixa":
            self.select_item("historico_login")
            return
        if self._active_item == "produtos" and getattr(self, "_produtos_view", None) is not None and self._produtos_view.is_form_open():
            self._produtos_view.close_form(refresh=False)
            return
        if self._active_item == "usuarios" and getattr(self, "_usuarios_view", None) is not None and self._usuarios_view.is_form_open():
            self._usuarios_view.close_form(refresh=False)
            return
        if self._active_item == "pdvs" and getattr(self, "_pdvs_view", None) is not None and self._pdvs_view.is_form_open():
            self._pdvs_view.close_form(refresh=False)
            return
        if self._active_item == "contador" and getattr(self, "_contador_view", None) is not None and self._contador_view.is_creds_open():
            self._contador_view.close_creds_view()
            return
        if self._active_item == "historico_cliente":
            self.select_item(getattr(self, "_historico_return_item", None) or "resumo_clientes")
            return
        target = getattr(self, "_return_to", "home") or "home"
        self._nav(target)

    def _notify_balcao_refresh(self):
        """Atualiza categorias/produtos na tela Balcão caso já esteja carregada."""
        try:
            if self._app and hasattr(self._app, "_pages"):
                for pid in ("balcao", "caixa"):
                    page = self._app._pages.get(pid)
                    if page:
                        if hasattr(page, "cat_frame") and hasattr(page, "_build_categories_list"):
                            for ch in page.cat_frame.winfo_children():
                                ch.destroy()
                            page._build_categories_list()
                        if hasattr(page, "_refresh_products_grid"):
                            page._rendered_categoria = None
                            page._rendered_prod_keys = None
                            page._refresh_products_grid()
                        if hasattr(page, "sync_cupons_and_grid"):
                            page.sync_cupons_and_grid()
        except Exception:
            pass

    def prewarm_financas(self):
        """Pré-carrega a subpágina Finanças em segundo plano para troca instantânea."""
        try:
            if not self.winfo_exists():
                return
            if getattr(self, "_cached_financas_view", None) is None:
                from pages.financas_gestao import FinancasGestaoView
                self._cached_financas_view = FinancasGestaoView(self._content_area, admin_page=self, app=self._app)
        except Exception:
            pass

    def _render_active_content(self):
        rz_hwnd = freeze_redraw(self._content_area)
        try:
            self._render_active_content_impl()
            if self._content_area.winfo_exists():
                self._content_area.update_idletasks()
        finally:
            thaw_redraw(rz_hwnd)

    def _render_active_content_impl(self):
        self._resumo_view = None
        self._historico_view = None
        self._extrato_view = None
        self._relatorios_view = None
        self._financas_view = None
        self._carteira_view = None
        self._contador_view = None
        self._produtos_view = None
        self._compras_view = None
        self._insumos_view = None
        self._cupons_view = None
        self._acompanhar_cupom_view = None
        self._usuarios_view = None
        self._pdvs_view = None
        self._historico_login_view = None
        self._verificacao_caixa_view = None

        cached_rel = getattr(self, "_cached_relatorios_view", None)
        cached_fin = getattr(self, "_cached_financas_view", None)
        cached_cli = getattr(self, "_cached_clientes_wrap", None)
        cached_set = {v for v in (getattr(self, "_cached_views", {}) or {}).values() if v is not None}
        if cached_rel is not None:
            cached_set.add(cached_rel)
        if cached_fin is not None:
            cached_set.add(cached_fin)
        if cached_cli is not None:
            cached_set.add(cached_cli)

        for ch in self._content_area.winfo_children():
            if ch in cached_set:
                ch.pack_forget()
            else:
                ch.destroy()

        def _reuse_or_create(key: str, factory, attr_name: str, close_subform: bool = False):
            vw = self._cached_views.get(key)
            if vw is not None and vw.winfo_exists():
                setattr(self, attr_name, vw)
                if close_subform and hasattr(vw, "is_form_open") and vw.is_form_open():
                    vw.close_form(refresh=False)
                vw.pack(fill="both", expand=True)
                if hasattr(vw, "refresh_data"):
                    vw.refresh_data()
                return vw
            vw = factory()
            self._cached_views[key] = vw
            setattr(self, attr_name, vw)
            vw.pack(fill="both", expand=True)
            return vw

        if self._active_item == "produtos":
            from pages.cadastro_produtos import CadastroProdutosView
            _reuse_or_create(
                "produtos",
                lambda: CadastroProdutosView(self._content_area, admin_page=self, app=self._app),
                "_produtos_view",
                close_subform=True,
            )
            return
        if self._active_item == "compras":
            from pages.compras_producao import ComprasProducaoView
            _reuse_or_create(
                "compras",
                lambda: ComprasProducaoView(self._content_area, admin_page=self, app=self._app),
                "_compras_view",
            )
            return
        if self._active_item == "insumos_cadastrados":
            from pages.insumos_cadastrados import InsumosCadastradosView
            _reuse_or_create(
                "insumos_cadastrados",
                lambda: InsumosCadastradosView(self._content_area, admin_page=self, app=self._app),
                "_insumos_view",
            )
            return
        if self._active_item == "cupons":
            from pages.cupons_desconto import CuponsDescontoView
            _reuse_or_create(
                "cupons",
                lambda: CuponsDescontoView(self._content_area, admin_page=self, app=self._app),
                "_cupons_view",
            )
            return
        if self._active_item == "acompanhar_cupom":
            from pages.acompanhar_cupom import AcompanharCupomView
            self._acompanhar_cupom_view = AcompanharCupomView(
                self._content_area, admin_page=self, app=self._app, cupom=self._acompanhar_cupom_data,
            )
            self._acompanhar_cupom_view.pack(fill="both", expand=True)
            return

        if self._active_item == "clientes":
            if cached_cli is not None and cached_cli.winfo_exists():
                cached_cli.pack(fill="both", expand=True, padx=6, pady=4)
                if hasattr(cached_cli, "_reset_search_fn"):
                    cached_cli._reset_search_fn()
                if hasattr(cached_cli, "_refresh_clientes_fn"):
                    cached_cli._refresh_clientes_fn(preserve_scroll=False)
                return
            self._render_clientes_master_detail()
            return
        if self._active_item == "resumo_clientes":
            from pages.resumo_clientes import ResumoClientesView
            _reuse_or_create(
                "resumo_clientes",
                lambda: ResumoClientesView(self._content_area, admin_page=self, app=self._app),
                "_resumo_view",
            )
            return
        if self._active_item == "extrato_pagamentos":
            from pages.extrato_pagamentos import ExtratoPagamentosView
            _reuse_or_create(
                "extrato_pagamentos",
                lambda: ExtratoPagamentosView(self._content_area, admin_page=self, app=self._app),
                "_extrato_view",
            )
            return
        if self._active_item == "relatorios":
            if cached_rel is not None and cached_rel.winfo_exists():
                self._relatorios_view = cached_rel
                cached_rel.pack(fill="both", expand=True)
                cached_rel.refresh_data(only_if_changed=True)
            else:
                from pages.relatorios_gestao import RelatoriosGestaoView
                self._relatorios_view = RelatoriosGestaoView(self._content_area, admin_page=self, app=self._app)
                self._cached_relatorios_view = self._relatorios_view
                self._relatorios_view.pack(fill="both", expand=True)
            return
        if self._active_item == "financas":
            if cached_fin is not None and cached_fin.winfo_exists():
                self._financas_view = cached_fin
                cached_fin.pack(fill="both", expand=True)
                cached_fin.refresh_data(only_if_changed=True)
            else:
                from pages.financas_gestao import FinancasGestaoView
                self._financas_view = FinancasGestaoView(self._content_area, admin_page=self, app=self._app)
                self._cached_financas_view = self._financas_view
                self._financas_view.pack(fill="both", expand=True)
            return
        if self._active_item == "carteira":
            from pages.carteira_gestao import CarteiraGestaoView
            _reuse_or_create(
                "carteira",
                lambda: CarteiraGestaoView(self._content_area, admin_page=self, app=self._app),
                "_carteira_view",
            )
            return
        if self._active_item == "contador":
            from pages.contador_gestao import ContadorGestaoView
            vw_cnt = _reuse_or_create(
                "contador",
                lambda: ContadorGestaoView(self._content_area, admin_page=self, app=self._app),
                "_contador_view",
            )
            if vw_cnt is not None and hasattr(vw_cnt, "is_creds_open") and vw_cnt.is_creds_open():
                vw_cnt.close_creds_view()
            return
        if self._active_item == "historico_cliente":
            from pages.historico_cliente import HistoricoClienteView
            self._historico_view = HistoricoClienteView(
                self._content_area,
                admin_page=self,
                cliente_row=self._historico_cliente_row or {},
                app=self._app,
            )
            self._historico_view.pack(fill="both", expand=True)
            return
        if self._active_item == "usuarios":
            from pages.usuarios_admin import UsuariosAdminView
            _reuse_or_create(
                "usuarios",
                lambda: UsuariosAdminView(self._content_area, admin_page=self, app=self._app),
                "_usuarios_view",
                close_subform=True,
            )
            return
        if self._active_item == "pdvs":
            from pages.pdvs_admin import PdvsAdminView
            _reuse_or_create(
                "pdvs",
                lambda: PdvsAdminView(self._content_area, admin_page=self, app=self._app),
                "_pdvs_view",
                close_subform=True,
            )
            return
        if self._active_item == "historico_login":
            from pages.historico_login import HistoricoLoginView
            init_u = getattr(self, "_pending_login_user_filter", None) or "Todos"
            self._pending_login_user_filter = None
            vw_hl = self._cached_views.get("historico_login")
            if vw_hl is not None and vw_hl.winfo_exists():
                self._historico_login_view = vw_hl
                vw_hl._user_filter = init_u
                vw_hl.pack(fill="both", expand=True)
                vw_hl.refresh_data()
                return
            self._historico_login_view = HistoricoLoginView(
                self._content_area, admin_page=self, app=self._app, initial_user=init_u,
            )
            self._cached_views["historico_login"] = self._historico_login_view
            self._historico_login_view.pack(fill="both", expand=True)
            return
        if self._active_item == "verificacao_caixa":
            from pages.verificacao_caixa import VerificacaoCaixaView
            self._verificacao_caixa_view = VerificacaoCaixaView(
                self._content_area,
                admin_page=self,
                login_event=getattr(self, "_verificacao_login_event", None),
                app=self._app,
            )
            self._verificacao_caixa_view.pack(fill="both", expand=True)
            return

        card = tk.Frame(self._content_area, bg=_C["bg"], highlightbackground=_C["divider"], highlightthickness=1)
        card.pack(fill="both", expand=True, padx=20, pady=18)

        # Barra de busca interna
        search_bar = tk.Frame(card, bg=_C["bg"], height=52)
        search_bar.pack(side="top", fill="x", padx=16, pady=(10, 6))
        search_bar.pack_propagate(False)

        search_box = tk.Frame(search_bar, bg=_C["page_bg"], highlightbackground=_C["divider"], highlightthickness=1, height=36)
        search_box.pack(side="left", fill="x", expand=True, pady=6)
        search_box.pack_propagate(False)

        tk.Label(search_box, image=self._ico_search, bg=_C["page_bg"], bd=0).pack(side="left", padx=(10, 6))
        sv = tk.StringVar(value=self._search_term)
        ent = tk.Entry(
            search_box,
            textvariable=sv,
            font=_get_font(10.5),
            fg=_C["title_fg"],
            bg=_C["page_bg"],
            bd=0,
            highlightthickness=0,
            insertbackground=_C["primary"],
        )
        ent.pack(side="left", fill="both", expand=True, padx=(0, 10))
        lbl_count = tk.Label(search_bar, text="", font=_get_font(9.5), fg=_C["muted"], bg=_C["bg"], bd=0)
        lbl_count.pack(side="right", padx=(12, 2))

        tk.Frame(card, bg=_C["divider"], height=1).pack(side="top", fill="x")

        # Área da tabela com scroll nativo
        table_wrap = tk.Frame(card, bg=_C["bg"])
        table_wrap.pack(side="top", fill="both", expand=True)

        hdr_row = tk.Frame(table_wrap, bg="#F8FAFC", height=38)
        hdr_row.pack(side="top", fill="x")
        hdr_row.pack_propagate(False)
        tk.Frame(table_wrap, bg=_C["divider"], height=1).pack(side="top", fill="x")

        cv = tk.Canvas(table_wrap, bg=_C["bg"], bd=0, highlightthickness=0)
        sb = tk.Scrollbar(table_wrap, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        rows_frame = tk.Frame(cv, bg=_C["bg"])
        win_id = cv.create_window((0, 0), window=rows_frame, anchor="nw")
        rows_frame.bind("<Configure>", lambda _: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfig(win_id, width=e.width))
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 * (e.delta // 120), "units"))

        def _populate(*_):
            self._search_term = sv.get().strip().lower()
            for ch in rows_frame.winfo_children():
                ch.destroy()
            for ch in hdr_row.winfo_children():
                ch.destroy()
            count = self._populate_table(hdr_row, rows_frame, cv)
            lbl_count.configure(text=f"{count} registro(s)")

        sv.trace_add("write", _populate)
        _populate()

    def _populate_table(self, hdr_row, rows_frame, scroll_cv) -> int:
        iid = self._active_item
        term = self._search_term

        if iid == "produtos":
            cols = [("CÓDIGO", 0.09), ("PRODUTO", 0.37), ("CATEGORIA", 0.22), ("UN.", 0.08), ("PREÇO", 0.12), ("AÇÕES", 0.12)]
            items = [
                p for p in get_all_produtos(force_reload=True)
                if not term or term in str(p.get("nome", "")).lower() or term in str(p.get("categoria", "")).lower()
            ]
        elif iid == "categorias":
            cols = [("ID", 0.20), ("NOME DA CATEGORIA", 0.46), ("PRODUTOS", 0.18), ("AÇÕES", 0.16)]
            prods = get_all_produtos(force_reload=True)
            items = [
                c for c in get_categorias(force_reload=True)
                if c.get("id") != "todos" and (not term or term in c.get("nome", "").lower())
            ]
        elif iid == "cupons":
            cols = [("CÓDIGO", 0.22), ("TIPO", 0.20), ("VALOR", 0.16), ("STATUS", 0.14), ("DESCRIÇÃO", 0.16), ("AÇÕES", 0.12)]
            items = [
                cp for cp in get_all_cupons(force_reload=True)
                if not term or term in cp.get("codigo", "").lower() or term in cp.get("descricao", "").lower()
            ]
        else:  # clientes
            cols = [("NOME", 0.42), ("TIPO", 0.14), ("CPF / CNPJ", 0.20), ("CATEGORIA", 0.12), ("AÇÕES", 0.12)]
            items = [
                cl for cl in get_all_clientes()
                if not term or term in str(cl.get("nome", "")).lower() or term in str(cl.get("cpf", "")).lower()
            ]

        relx = 0.0
        for title, relw in cols:
            tk.Label(
                hdr_row, text=title, font=_get_font(8.5, "bold"),
                fg=_C["muted"], bg="#F8FAFC", anchor="w", padx=14, bd=0,
            ).place(relx=relx, rely=0, relwidth=relw, relheight=1.0)
            relx += relw

        if not items:
            tk.Label(
                rows_frame,
                text="Nenhum registro encontrado.",
                font=_get_font(10.5),
                fg=_C["muted"],
                bg=_C["bg"],
                pady=36,
            ).pack(fill="x")
            return 0

        for idx, item in enumerate(items):
            bg = "#FFFFFF" if idx % 2 == 0 else "#FAFBFC"
            row = tk.Frame(rows_frame, bg=bg, height=44)
            row.pack(fill="x")
            row.pack_propagate(False)
            tk.Frame(row, bg="#F1F5F9", height=1).place(relx=0, rely=1.0, relwidth=1.0, anchor="sw")

            if iid == "produtos":
                vals = [
                    str(item.get("codigo", item.get("id", ""))),
                    item.get("nome_curto") or item.get("nome", ""),
                    item.get("categoria", ""),
                    item.get("unidade", "Un"),
                    f"R$ {float(item.get('preco', 0.0)):.2f}".replace(".", ","),
                ]
                on_edit = lambda it=item: self._open_produto_modal(it)
                on_del = lambda it=item: self._delete_produto(it)
            elif iid == "categorias":
                cat_name = item.get("nome", "")
                cnt = sum(1 for p in prods if str(p.get("categoria", "")).upper() == cat_name.upper())
                vals = [item.get("id", ""), cat_name, f"{cnt} item(ns)"]
                on_edit = lambda it=item: self._open_categoria_modal(it)
                on_del = lambda it=item: self._delete_categoria(it)
            elif iid == "cupons":
                is_pct = "Percentual" in item.get("tipo", "")
                v_txt = f"{item.get('valor', 0):.0f}%" if is_pct else f"R$ {float(item.get('valor', 0)):.2f}".replace(".", ",")
                vals = [
                    item.get("codigo", ""),
                    item.get("tipo", ""),
                    v_txt,
                    "Ativo" if item.get("ativo", True) else "Inativo",
                    item.get("descricao", "") or "—",
                ]
                on_edit = lambda it=item: self._open_cupom_modal(it)
                on_del = lambda it=item: self._delete_cupom(it)
            else:
                vals = [
                    item.get("nome", ""),
                    item.get("tipo_cliente", "Física"),
                    item.get("cpf", "") or "—",
                    item.get("categoria", "Padrão"),
                ]
                on_edit = lambda it=item: self._open_cliente_editor(it)
                is_def_c = (item.get("id") == 4) or (str(item.get("nome") or "").strip().upper() == "CONSUMIDOR FINAL - PADRÃO")
                on_del = None if is_def_c else (lambda it=item: self._delete_cliente(it))

            rx = 0.0
            for val, (_c_title, relw) in zip(vals, cols[:-1]):
                tk.Label(
                    row, text=val, font=_get_font(10),
                    fg=_C["title_fg"], bg=bg, anchor="w", padx=14, bd=0,
                ).place(relx=rx, rely=0, relwidth=relw, relheight=1.0)
                rx += relw

            act_box = tk.Frame(row, bg=bg)
            act_box.place(relx=rx, rely=0, relwidth=cols[-1][1], relheight=1.0)
            if on_edit:
                b_ed = tk.Label(act_box, image=self._ico_pencil, bg=bg, cursor="hand2", padx=6)
                b_ed.pack(side="left", pady=10, padx=(10, 4))
                b_ed.bind("<Button-1>", lambda _, fn=on_edit: fn())
            if on_del:
                b_dl = tk.Label(act_box, image=self._ico_trash, bg=bg, cursor="hand2", padx=6)
                b_dl.pack(side="left", pady=10, padx=4)
                b_dl.bind("<Button-1>", lambda _, fn=on_del: fn())

            def _bind_wheel(w):
                w.bind("<MouseWheel>", lambda e: scroll_cv.yview_scroll(-1 * (e.delta // 120), "units"))
                for ch in w.winfo_children():
                    _bind_wheel(ch)
            _bind_wheel(row)

        return len(items)

    # ── Cadastro de Clientes (Master-Detail estilo ConnectPlug) ──────────────

    @staticmethod
    def _cli_initials(nome: str) -> str:
        import re
        parts = [p for p in re.split(r"[\s\-/]+", str(nome or "").strip()) if p and p.lower() not in ("de", "da", "do", "dos", "das")]
        if not parts:
            return "CL"
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    @staticmethod
    def _cli_phone(cli: dict) -> str:
        return str(cli.get("telefone_celular") or cli.get("telefone_comercial") or "").strip()

    @staticmethod
    def _cli_location(cli: dict) -> str:
        bairro = str(cli.get("bairro") or "").strip()
        cidade = str(cli.get("cidade") or "").strip()
        uf = str(cli.get("estado") or "").strip()
        if bairro and uf:
            return f"{bairro}, {uf}"
        if cidade and uf:
            return f"{cidade}, {uf}"
        return bairro or cidade or ""

    @staticmethod
    def _cli_address(cli: dict) -> str:
        log = str(cli.get("logradouro") or "").strip()
        num = str(cli.get("numero") or "").strip()
        comp = str(cli.get("complemento") or "").strip()
        bairro = str(cli.get("bairro") or "").strip()
        cidade = str(cli.get("cidade") or "").strip()
        uf = str(cli.get("estado") or "").strip()
        line1 = ", ".join([p for p in (log, num, comp) if p])
        loc = " - ".join([p for p in (cidade, uf) if p]) if cidade else ""
        right = ", ".join([p for p in (bairro, loc) if p])
        full = " - ".join([p for p in (line1, right) if p])
        return full or "Não informado"

    def select_cliente_by_id(self, cid):
        """Seleciona o cliente pelo ID e zera a posição de índice quando necessário."""
        self._cli_selected_id = cid
        if self._active_item == "clientes":
            self.refresh_data()

    @staticmethod
    def _cli_base_status(cli: dict, freq_id: dict | None = None, freq_nm: dict | None = None, min_dias: int = 3) -> str:
        explicit = str(cli.get("status") or "").strip()
        if explicit and explicit != "Inativo":
            return explicit
        cat = str(cli.get("categoria") or "").lower()
        nome_raw = str(cli.get("nome") or "")
        nome = nome_raw.lower()
        if any(k in cat or k in nome for k in ("vip", "recorrente", "atacado", "desconto")):
            return "Recorrente"
        cid = cli.get("id")
        cid_s = str(cid).strip() if cid is not None and str(cid).strip() != "" else ""
        nm_k = " ".join(nome.split())
        dias_comp = 0
        if freq_id is not None and cid_s and cid_s in freq_id:
            dias_comp = max(dias_comp, int(freq_id[cid_s] or 0))
        if freq_nm is not None and nm_k and nm_k in freq_nm:
            dias_comp = max(dias_comp, int(freq_nm[nm_k] or 0))
        if dias_comp >= max(1, int(min_dias or 3)):
            return "Frequente"
        return "Novo"

    @classmethod
    def _cli_status(
        cls,
        cli: dict,
        idx: int,
        freq_id: dict | None = None,
        freq_nm: dict | None = None,
        min_dias: int = 3,
        is_overdue: bool = False,
    ) -> tuple[str, str, str]:
        """Retorna (status, badge_bg, badge_fg) destacando inadimplentes em vermelho."""
        if not cli.get("ativo", True):
            return "Inativo", _C["danger_bg"], _C["danger"]
        st = cls._cli_base_status(cli, freq_id=freq_id, freq_nm=freq_nm, min_dias=min_dias)
        if is_overdue:
            return st, "#FEE2E2", "#B91C1C"
        if st == "Recorrente":
            return st, _C["primary"], "#FFFFFF"
        if st == "Frequente":
            return st, _C["primary_hover"], "#FFFFFF"
        return "Novo", _C["group_active"], _C["primary"]

    def _get_avatar(self, initials: str, overdue: bool = False):
        key = (initials.upper()[:2], bool(overdue))
        if key not in self._avatar_cache:
            bg_r = _hex_to_rgba("#DC2626" if overdue else _C["primary"])
            self._avatar_cache[key] = _make_avatar_img(key[0], size=76, bg_rgba=bg_r, master=self)
        return self._avatar_cache[key]

    def _render_clientes_master_detail(self):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        wrap = tk.Frame(self._content_area, bg=screen_bg)
        self._cached_clientes_wrap = wrap
        wrap.pack(fill="both", expand=True, padx=6, pady=4)

        # ── Card Esquerdo Flutuante: Busca + Pills + Lista em Canvas ─────────
        left_shell = _FloatingCard(
            wrap,
            width=456,
            pad_x=16,
            pad_top=14,
            pad_bot=18,
            radius=14,
            alpha=24,
            screen_bg=screen_bg,
        )
        left_shell.pack(side="left", fill="y")
        left_shell.pack_propagate(False)
        left_card = left_shell.body

        # Linha busca + botão filtro (empacotar btn_sort à direita ANTES do canvas flexível!)
        top_search = tk.Frame(left_card, bg="#FFFFFF")
        top_search.pack(side="top", fill="x", padx=16, pady=(16, 12))

        btn_sort_slot = tk.Frame(top_search, bg="#FFFFFF", width=40, height=40)
        btn_sort_slot.pack(side="right")
        btn_sort_slot.pack_propagate(False)

        search_cv = tk.Canvas(top_search, width=160, height=40, bg="#FFFFFF", bd=0, highlightthickness=0)
        search_cv.pack(side="left", fill="x", expand=True, padx=(0, 10))
        search_bg_ref = [None]

        def _redraw_search_bg(e=None):
            sw = search_cv.winfo_width()
            if sw < 20:
                return
            search_cv.delete("bg_box")
            img = _make_box_img(sw, 40, 9, (255, 255, 255, 255), (203, 213, 225, 255), border_px=1.0, master=search_cv)
            search_bg_ref[0] = img
            search_cv.create_image(0, 0, image=img, anchor="nw", tags=("bg_box",))
            search_cv.tag_lower("bg_box")

        search_cv.bind("<Configure>", _redraw_search_bg)
        search_cv.create_image(14, 20, image=self._ico_search, anchor="w")

        PH_TEXT = "Buscar cliente por nome ou WhatsApp..."
        has_real = bool(self._search_term)
        sv = tk.StringVar(value=self._search_term if has_real else PH_TEXT)
        ent = tk.Entry(
            search_cv,
            textvariable=sv,
            font=_get_font(10.5),
            fg=_C["title_fg"] if has_real else "#94A3B8",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_C["primary"],
        )
        ent.place(x=38, y=6, relwidth=1.0, width=-48, height=28)
        is_ph = [not has_real]

        # Pills de filtro: Todos | Frequentes | Novos
        pills_row = tk.Frame(left_card, bg="#FFFFFF")
        pills_row.pack(side="top", fill="x", padx=16, pady=(0, 14))
        pill_btns = {}

        tk.Frame(left_card, bg="#E2E8F0", height=1).pack(side="top", fill="x")

        # Lista scrollável em Canvas nativo (cards e badges 8x supersampled)
        list_wrap = tk.Frame(left_card, bg="#FFFFFF")
        list_wrap.pack(side="top", fill="both", expand=True, padx=4, pady=6)

        cv = tk.Canvas(list_wrap, bg="#FFFFFF", bd=0, highlightthickness=0)
        sb = _ThinScrollbar(list_wrap, command=cv.yview, bg="#FFFFFF", width=10)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y", padx=(0, 2))

        # ── Card Direito Flutuante: Detalhes do Cliente ──────────────────────
        right_shell = _FloatingCard(
            wrap,
            pad_x=16,
            pad_top=14,
            pad_bot=18,
            radius=14,
            alpha=24,
            screen_bg=screen_bg,
        )
        right_shell.pack(side="left", fill="both", expand=True)
        right_card = right_shell.body

        state = {
            "filtered": [],
            "hover_idx": None,
            "row_hits": [],
            "img_refs": [],
            "scroll_top": 0.0,
            "last_cw": 0,
            "box_cache": {},
            "overdue_flags": [],
        }

        def _render_detail(cli: dict | None, status_info: tuple[str, str, str] | None, is_overdue: bool = False):
            for ch in right_card.winfo_children():
                ch.destroy()

            if cli is None:
                _CrispText(
                    right_card,
                    text="Selecione um cliente à esquerda ou clique em '+ Novo Cliente'.",
                    font=_get_font(12),
                    fg=_C["muted"],
                    bg="#FFFFFF",
                ).pack(expand=True)
                return

            st_label, _, _ = status_info
            nome = str(cli.get("nome") or "Cliente sem nome").strip()

            # 1. Cabeçalho do Perfil (linha superior: avatar + nome/badges; linha inferior: ações)
            prof_hdr = tk.Frame(right_card, bg="#FFFFFF")
            prof_hdr.pack(side="top", fill="x", padx=32, pady=(24, 18))

            prof_top = tk.Frame(prof_hdr, bg="#FFFFFF")
            prof_top.pack(side="top", fill="x")

            tk.Label(prof_top, image=self._get_avatar(self._cli_initials(nome), overdue=is_overdue), bg="#FFFFFF", bd=0).pack(side="left", padx=(0, 20))

            meta_box = tk.Frame(prof_top, bg="#FFFFFF")
            meta_box.pack(side="left", fill="x", expand=True)

            lbl_prof_nome = _CrispText(
                meta_box, text=nome, font=_get_font(16.5, "bold"),
                fg="#DC2626" if is_overdue else _C["primary"], bg="#FFFFFF", wraplength=420,
            )
            lbl_prof_nome.pack(anchor="w")
            prof_top.bind(
                "<Configure>",
                lambda e, lbl=lbl_prof_nome: lbl.set_style(wraplength=max(220, ((e.width - 120) // 30) * 30)),
            )

            data_cad = str(cli.get("data_cadastro") or cli.get("criado_em") or "").strip()
            is_ativo = bool(cli.get("ativo", True))
            if data_cad:
                sub_txt = f"Cliente desde {data_cad}" if is_ativo else f"Cliente desde {data_cad} · Desativado"
            else:
                sub_txt = f"Pessoa {cli.get('tipo_cliente', 'Física')} · {'Cadastro ativo' if is_ativo else 'Cadastro desativado'}"
            _CrispText(
                meta_box, text=sub_txt, font=_get_font(10.5),
                fg=_C["muted"] if is_ativo else _C["danger"], bg="#FFFFFF",
            ).pack(anchor="w", pady=(4, 8))

            pills_meta = tk.Frame(meta_box, bg="#FFFFFF")
            pills_meta.pack(anchor="w")

            _PillButton(
                pills_meta,
                text=f"Cliente {st_label}" if is_ativo else "Cliente Desativado",
                font=_get_font(9.5, "semibold"),
                fg="#B91C1C" if is_overdue else (_C["primary"] if is_ativo else _C["danger"]),
                bg_hex="#FEE2E2" if is_overdue else (_C["group_active"] if is_ativo else _C["danger_bg"]),
                hover_hex="#FEE2E2" if is_overdue else (_C["group_active"] if is_ativo else _C["danger_bg"]),
                parent_bg="#FFFFFF",
                radius=13,
                height=26,
                padx=14,
                command=None,
            ).pack(side="left")

            if is_overdue and is_ativo:
                _PillButton(
                    pills_meta,
                    text="Nota em atraso",
                    font=_get_font(9.2, "bold"),
                    fg="#FFFFFF",
                    bg_hex="#DC2626",
                    hover_hex="#DC2626",
                    parent_bg="#FFFFFF",
                    radius=13,
                    height=26,
                    padx=12,
                    command=None,
                ).pack(side="left", padx=(8, 0))

            # Ações do Perfil alinhadas logo abaixo sem comprimir o cabeçalho
            hdr_acts = tk.Frame(prof_hdr, bg="#FFFFFF")
            hdr_acts.pack(side="top", fill="x", pady=(14, 0))

            _PillButton(
                hdr_acts,
                text="Histórico",
                font=_get_font(9.8, "semibold"),
                fg=_C["primary"],
                bg_hex="#FFFFFF",
                hover_hex=_C["hover"],
                parent_bg="#FFFFFF",
                border_hex="#B4C0D0",
                radius=9,
                height=36,
                padx=16,
                icon=self._ico_history_dark_pil,
                command=lambda c=cli: self.open_historico_cliente(
                    {
                        "id": c.get("id"),
                        "nome": str(c.get("nome") or "Cliente").strip(),
                        "cliente": c,
                    },
                    return_item="clientes",
                ),
            ).pack(side="left", padx=(0, 8))

            _PillButton(
                hdr_acts,
                text="Editar Cadastro",
                font=_get_font(9.8, "semibold"),
                fg=_C["primary"],
                bg_hex="#FFFFFF",
                hover_hex=_C["hover"],
                parent_bg="#FFFFFF",
                border_hex="#B4C0D0",
                radius=9,
                height=36,
                padx=16,
                icon=self._ico_pencil_dark_pil,
                command=lambda c=cli: self._open_cliente_editor(c),
            ).pack(side="left")

            is_def_cli = (cli.get("id") == 4) or (nome.upper() == "CONSUMIDOR FINAL - PADRÃO")
            if not is_def_cli:
                _PillButton(
                    hdr_acts,
                    text="Excluir",
                    font=_get_font(9.8, "semibold"),
                    fg="#DC2626",
                    bg_hex="#FFFFFF",
                    hover_hex="#FEF2F2",
                    parent_bg="#FFFFFF",
                    border_hex="#FCA5A5",
                    radius=9,
                    height=36,
                    padx=15,
                    icon=self._ico_trash_pil,
                    command=lambda c=cli: self._delete_cliente(c),
                ).pack(side="left", padx=(8, 0))

            tk.Frame(right_card, bg="#E2E8F0", height=1).pack(side="top", fill="x", padx=32)

            # 2. Dados de Contato e Identificação
            sec1 = tk.Frame(right_card, bg="#FFFFFF")
            sec1.pack(side="top", fill="x", padx=32, pady=(24, 22))

            _CrispText(
                sec1, text="Dados de Contato e Identificação",
                font=_get_font(13, "semibold"), fg=_C["primary"], bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 16))

            grid1 = tk.Frame(sec1, bg="#FFFFFF")
            grid1.pack(fill="x")
            grid1.columnconfigure((0, 1, 2), weight=1, uniform="cli_info")

            def _field_block(parent, row, col, label_txt, val_txt, icon=None, wraplength=0, colspan=1):
                cell = tk.Frame(parent, bg="#FFFFFF")
                cell.grid(row=row, column=col, columnspan=colspan, sticky="nw", padx=(0, 20), pady=(0, 18))
                _CrispText(cell, text=label_txt, font=_get_font(10), fg=_C["muted"], bg="#FFFFFF").pack(anchor="w")
                val_row = tk.Frame(cell, bg="#FFFFFF")
                val_row.pack(anchor="w", pady=(4, 0))
                _CrispText(
                    val_row, text=val_txt or "—", font=_get_font(11.5, "semibold"),
                    fg=_C["title_fg"], bg="#FFFFFF", wraplength=wraplength,
                ).pack(side="left")
                if icon is not None:
                    tk.Label(val_row, image=icon, bg="#FFFFFF", bd=0).pack(side="left", padx=(8, 0))

            phone = self._cli_phone(cli)
            cpf_val = str(cli.get("cpf") or cli.get("identificador") or "").strip() or "—"
            email_val = str(cli.get("email") or "").strip() or "—"
            cat_val = str(cli.get("categoria") or "Padrão").strip() or "Padrão"
            lim_raw = cli.get("limite_credito", cli.get("limite_prazo"))
            try:
                num_lim = float(lim_raw) if lim_raw not in (None, "") else 0.0
                lim_val = "R$ " + f"{num_lim:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            except Exception:
                lim_val = str(lim_raw)

            _field_block(grid1, 0, 0, "Telefone / WhatsApp", phone or "—", icon=self._ico_wpp if phone else None)
            _field_block(grid1, 0, 1, "CPF / CNPJ", cpf_val)
            _field_block(grid1, 0, 2, "Email", email_val)
            _field_block(grid1, 1, 0, "Categoria", cat_val)
            _field_block(grid1, 1, 1, "Limite de Compras a Prazo", lim_val)
            try:
                from data.clientes_credito_db import resolve_cliente_prazo_atraso
                pr_d, pr_t = resolve_cliente_prazo_atraso(cli)
                pr_txt = f"{pr_d} {'dias úteis' if pr_t == 'uteis' else 'dias corridos'}"
            except Exception:
                pr_txt = "7 dias corridos"
            _field_block(grid1, 1, 2, "Prazo da Nota (Atraso)", pr_txt)

            tk.Frame(right_card, bg="#E2E8F0", height=1).pack(side="top", fill="x", padx=32)

            # 3. Endereço de Entrega
            sec2 = tk.Frame(right_card, bg="#FFFFFF")
            sec2.pack(side="top", fill="x", padx=32, pady=(24, 26))

            _CrispText(
                sec2, text="Endereço de Entrega",
                font=_get_font(13, "semibold"), fg=_C["primary"], bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 16))

            grid2 = tk.Frame(sec2, bg="#FFFFFF")
            grid2.pack(fill="x")
            grid2.columnconfigure(0, weight=2, uniform="cli_addr")
            grid2.columnconfigure(1, weight=1, uniform="cli_addr")

            addr_val = self._cli_address(cli)
            cep_val = str(cli.get("cep") or "").strip() or "—"
            ref_val = str(cli.get("ponto_referencia") or cli.get("observacoes") or "").strip() or "—"

            _field_block(grid2, 0, 0, "Endereço", addr_val, wraplength=440)
            _field_block(grid2, 0, 1, "CEP", cep_val)
            _field_block(grid2, 1, 0, "Ponto de referência", ref_val, wraplength=600, colspan=2)

        def _draw_list_canvas():
            cv.delete("all")
            state["row_hits"] = []
            state["img_refs"] = []
            filtered = state["filtered"]
            cw = cv.winfo_width()
            if cw < 120:
                cw = 406

            if not filtered:
                cv.create_text(cw // 2, 56, text="Nenhum cliente encontrado.", font=_get_font(11), fill=_C["muted"], anchor="center")
                cv.configure(scrollregion=(0, 0, cw, 120))
                return

            f_nome = _get_font(11, "semibold")
            f_sub = _get_font(9.5)
            f_badge = _get_font(9, "semibold")
            try:
                meas_badge = tkfont.Font(font=f_badge, root=cv).measure
                meas_nome = tkfont.Font(font=f_nome, root=cv).measure
            except Exception:
                meas_badge = lambda s: len(s) * 7
                meas_nome = lambda s: len(s) * 8

            row_h = 72
            pad_x = 12
            card_w = max(180, cw - pad_x - 8)
            y = 4

            for r_idx, item_pack in enumerate(filtered):
                cli, st_info, is_atr_row = item_pack
                is_sel = (r_idx == self._cli_selected_idx)
                is_hov = (r_idx == state["hover_idx"] and not is_sel)
                st_label, b_bg, b_fg = st_info

                y1, y2 = y, y + row_h - 6
                if is_sel:
                    bkey = ("sel", card_w, y2 - y1)
                    sel_img = state["box_cache"].get(bkey)
                    if sel_img is None:
                        sel_img = _make_box_img(
                            card_w, y2 - y1, 10,
                            _hex_to_rgba(_C["group_active"]),
                            _hex_to_rgba(_C["primary"]),
                            border_px=1.5,
                            master=cv,
                        )
                        state["box_cache"][bkey] = sel_img
                    state["img_refs"].append(sel_img)
                    cv.create_image(pad_x, y1, image=sel_img, anchor="nw")
                elif is_hov:
                    bkey = ("hov", card_w, y2 - y1)
                    hov_img = state["box_cache"].get(bkey)
                    if hov_img is None:
                        hov_img = _make_box_img(
                            card_w, y2 - y1, 10,
                            _hex_to_rgba("#F8FAFC"),
                            master=cv,
                        )
                        state["box_cache"][bkey] = hov_img
                    state["img_refs"].append(hov_img)
                    cv.create_image(pad_x, y1, image=hov_img, anchor="nw")
                else:
                    cv.create_line(pad_x + 8, y + row_h - 2, pad_x + card_w - 8, y + row_h - 2, fill="#EEF2F6", width=1)

                # Badge completo (pílula 4x BOX + texto nativo nítido e centralizado opticamente)
                tw_b = int(meas_badge(st_label))
                bw = int(max(46, tw_b + 22))
                bh = 24
                bx = pad_x + card_w - 14 - bw
                by = y1 + 12
                bg_key = ("badge_bg", bw, bh, b_bg)
                b_img = state["box_cache"].get(bg_key)
                if b_img is None:
                    b_img = _make_box_img(bw, bh, 12, _hex_to_rgba(b_bg), master=cv)
                    state["box_cache"][bg_key] = b_img
                state["img_refs"].append(b_img)
                cv.create_image(bx, by, image=b_img, anchor="nw")
                cx_b = (bx + bw / 2.0 - 0.5) if (bw - tw_b) % 2 == 1 else (bx + bw / 2.0)
                cv.create_text(cx_b, by + bh / 2.0 - 1.5, text=st_label, font=f_badge, fill=b_fg, anchor="center")

                # Nome truncado dinamicamente conforme a largura disponível
                nome_raw = str(cli.get("nome") or "Sem nome").strip()
                max_nw = max(80, bx - (pad_x + 14) - 14)
                nome_txt = nome_raw
                if meas_nome(nome_txt) > max_nw:
                    while len(nome_txt) > 3 and meas_nome(nome_txt.rstrip() + "...") > max_nw:
                        nome_txt = nome_txt[:-1]
                    nome_txt = nome_txt.rstrip() + "..."

                nome_fg = "#DC2626" if (is_atr_row and cli.get("ativo", True)) else (_C["primary"] if cli.get("ativo", True) else _C["muted"])
                cv.create_text(pad_x + 14, y1 + 22, text=nome_txt, font=f_nome, fill=nome_fg, anchor="w")

                phone = self._cli_phone(cli) or "Sem telefone"
                loc = self._cli_location(cli) or str(cli.get("categoria") or "Padrão")
                cv.create_text(pad_x + 14, y1 + 45, text=f"{phone}   {loc}", font=f_sub, fill=_C["muted"], anchor="w")

                state["row_hits"].append((pad_x, y1, pad_x + card_w, y2, r_idx))
                y += row_h

            cv.configure(scrollregion=(0, 0, cw, y + 6))

        def _refresh_list(preserve_scroll: bool = False):
            prev_top = cv.yview()[0] if preserve_scroll else 0.0
            all_cls = list(get_all_clientes())
            term = self._search_term
            flt = self._cli_filter
            status_flt = getattr(self, "_cli_status_filter", "Todos")
            lim_flt = getattr(self, "_cli_limite_filter", "Todos")
            loc_flt = getattr(self, "_cli_local_filter", "Todos os bairros")

            try:
                from data.clientes_credito_db import get_clientes_em_atraso_keys, get_clientes_frequencia_map
                atr_ids, atr_names = get_clientes_em_atraso_keys()
                freq_id, freq_nm, comp_cfg = get_clientes_frequencia_map()
                min_freq_d = int(comp_cfg.get("frequente_dias_min_semana") or 3)
            except Exception:
                atr_ids, atr_names = set(), set()
                freq_id, freq_nm, min_freq_d = {}, {}, 3

            filtered = []
            for idx, cli in enumerate(all_cls):
                is_ativo = bool(cli.get("ativo", True))
                if status_flt == "Ativos" and not is_ativo:
                    continue
                if status_flt == "Desativados" and is_ativo:
                    continue

                cid_cur = cli.get("id")
                cid_s = str(cid_cur).strip() if cid_cur is not None and str(cid_cur).strip() != "" else ""
                nm_k = " ".join(str(cli.get("nome") or "").strip().lower().split())
                is_atr = bool(is_ativo and ((cid_s and cid_s in atr_ids) or (nm_k and nm_k in atr_names)))

                st_info = self._cli_status(cli, idx, freq_id=freq_id, freq_nm=freq_nm, min_dias=min_freq_d, is_overdue=is_atr)
                base_st = self._cli_base_status(cli, freq_id=freq_id, freq_nm=freq_nm, min_dias=min_freq_d)
                if flt != "Todos":
                    if flt == "Frequentes":
                        if not is_ativo or base_st not in ("Recorrente", "Frequente"):
                            continue
                    elif flt == "Novos":
                        if not is_ativo or base_st != "Novo":
                            continue
                    elif flt in ("Recorrente", "Frequente", "Novo"):
                        if base_st != flt:
                            continue
                    elif flt == "Inativo":
                        if is_ativo:
                            continue
                    else:
                        cat_cli = str(cli.get("categoria") or "Padrão").strip().lower()
                        if cat_cli != flt.lower():
                            continue

                if lim_flt != "Todos":
                    lim_raw = cli.get("limite_credito") or cli.get("limite_prazo")
                    try:
                        lim_v = float(lim_raw or 0.0)
                    except Exception:
                        lim_v = 0.0
                    if lim_flt == "Com limite" and lim_v <= 0.0:
                        continue
                    if lim_flt == "Sem limite" and lim_v > 0.0:
                        continue

                if loc_flt and loc_flt != "Todos os bairros":
                    loc_cli = self._cli_location(cli)
                    if loc_cli != loc_flt:
                        continue

                if term:
                    hay = " ".join([
                        str(cli.get("nome", "")),
                        self._cli_phone(cli),
                        str(cli.get("cpf", "")),
                        str(cli.get("bairro", "")),
                        str(cli.get("cidade", "")),
                    ]).lower()
                    if term not in hay:
                        continue
                filtered.append((cli, st_info, is_atr))

            if self._cli_sort == "nome_asc":
                filtered.sort(key=lambda pair: str(pair[0].get("nome", "")).lower())

            state["filtered"] = filtered
            if not filtered:
                _draw_list_canvas()
                _render_detail(None, None, False)
                return

            if self._cli_selected_id is not None:
                for pos, (c_item, _, _) in enumerate(filtered):
                    if c_item.get("id") == self._cli_selected_id:
                        self._cli_selected_idx = pos
                        break
                self._cli_selected_id = None

            if self._cli_selected_idx >= len(filtered):
                self._cli_selected_idx = 0

            _draw_list_canvas()
            sel_cli, sel_st, sel_atr = filtered[self._cli_selected_idx]
            _render_detail(sel_cli, sel_st, sel_atr)
            if preserve_scroll and prev_top > 0:
                cv.update_idletasks()
                cv.yview_moveto(prev_top)
            elif not preserve_scroll and self._cli_selected_idx > 0:
                cv.update_idletasks()
                total_h = max(1, len(filtered) * 72 + 10)
                vis_h = max(100, cv.winfo_height() or 480)
                target_y = self._cli_selected_idx * 72
                if target_y + 72 > vis_h:
                    cv.yview_moveto(min(1.0, max(0.0, (target_y - vis_h + 90) / total_h)))

        def _on_list_motion(event):
            cy = cv.canvasy(event.y)
            cx = event.x
            new_hov = None
            for x1, y1, x2, y2, idx in state["row_hits"]:
                if x1 <= cx <= x2 and y1 <= cy <= y2:
                    new_hov = idx
                    break
            if new_hov != state["hover_idx"]:
                state["hover_idx"] = new_hov
                cv.configure(cursor="hand2" if new_hov is not None else "")
                _draw_list_canvas()

        def _on_list_leave(_=None):
            if state["hover_idx"] is not None:
                state["hover_idx"] = None
                cv.configure(cursor="")
                _draw_list_canvas()

        def _on_list_click(event):
            if self._cli_filter_panel is not None:
                _close_filter_panel()
            cy = cv.canvasy(event.y)
            cx = event.x
            for x1, y1, x2, y2, idx in state["row_hits"]:
                if x1 <= cx <= x2 and y1 <= cy <= y2:
                    if idx != self._cli_selected_idx:
                        self._cli_selected_idx = idx
                        _refresh_list(preserve_scroll=True)
                    return

        def _on_cv_configure(e):
            if e.width != state["last_cw"] and e.width >= 120:
                state["last_cw"] = e.width
                _draw_list_canvas()

        cv.bind("<Configure>", _on_cv_configure)
        cv.bind("<Motion>", _on_list_motion)
        cv.bind("<Leave>", _on_list_leave)
        cv.bind("<Button-1>", _on_list_click)
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 * (e.delta // 120), "units"))

        def _update_pills():
            st_flt = getattr(self, "_cli_status_filter", "Todos")
            for name, btn in pill_btns.items():
                if name == "Desativados":
                    act = (st_flt == "Desativados")
                elif name == "Todos":
                    act = (self._cli_filter == "Todos" and st_flt == "Todos")
                else:
                    act = (
                        st_flt != "Desativados"
                        and (
                            name == self._cli_filter
                            or (name == "Frequentes" and self._cli_filter in ("Recorrente", "Frequente"))
                            or (name == "Novos" and self._cli_filter == "Novo")
                        )
                    )
                btn.set_style(
                    fg="#FFFFFF" if act else _C["text"],
                    bg_hex=_C["primary"] if act else "#FFFFFF",
                    hover_hex=_C["primary_hover"] if act else _C["hover"],
                    border_hex=None if act else "#CBD5E1",
                )

        def _has_active_adv_filter() -> bool:
            return (
                self._cli_filter != "Todos"
                or getattr(self, "_cli_status_filter", "Todos") != "Todos"
                or getattr(self, "_cli_limite_filter", "Todos") != "Todos"
                or getattr(self, "_cli_local_filter", "Todos os bairros") != "Todos os bairros"
            )

        def _update_filter_trigger():
            panel_open = self._cli_filter_panel is not None
            act = panel_open or _has_active_adv_filter()
            btn_sort.set_style(
                bg_hex=_C["group_active"] if act else "#FFFFFF",
                hover_hex=_C["group_active"] if act else _C["hover"],
                border_hex=_C["primary"] if act else "#CBD5E1",
                icon=self._ico_sliders_active if act else self._ico_sliders,
            )

        def _set_filter(name: str):
            if name == "Desativados":
                self._cli_status_filter = "Desativados"
                self._cli_filter = "Todos"
            else:
                self._cli_status_filter = "Todos"
                self._cli_filter = name
            self._cli_selected_idx = 0
            _update_pills()
            _update_filter_trigger()
            _refresh_list()

        for fname in ("Todos", "Frequentes", "Novos", "Desativados"):
            st_flt0 = getattr(self, "_cli_status_filter", "Todos")
            act0 = (st_flt0 == "Desativados") if fname == "Desativados" else (fname == self._cli_filter and st_flt0 == "Todos")
            b = _PillButton(
                pills_row,
                text=fname,
                font=_get_font(9.5, "semibold"),
                fg="#FFFFFF" if act0 else _C["text"],
                bg_hex=_C["primary"] if act0 else "#FFFFFF",
                hover_hex=_C["primary_hover"] if act0 else _C["hover"],
                parent_bg="#FFFFFF",
                border_hex=None if act0 else "#CBD5E1",
                radius=15,
                height=31,
                padx=13,
                command=lambda n=fname: _set_filter(n),
            )
            b.pack(side="left", padx=(0, 6))
            pill_btns[fname] = b

        def _close_filter_panel():
            fp = getattr(self, "_cli_filter_panel", None)
            if fp is not None:
                bind_id = getattr(fp, "_outside_bind_id", None)
                top_w = getattr(fp, "_top_win", None)
                if bind_id and top_w is not None:
                    try:
                        if top_w.winfo_exists():
                            top_w.unbind("<Button-1>", bind_id)
                    except Exception:
                        pass
            for attr in ("_cli_dropdown_panel", "_cli_filter_panel"):
                w = getattr(self, attr, None)
                setattr(self, attr, None)
                if w is not None:
                    try:
                        w.destroy()
                    except Exception:
                        pass
            _update_filter_trigger()

        def _open_filter_panel():
            if self._cli_filter_panel is not None:
                _close_filter_panel()
                return

            all_cls = list(get_all_clientes())
            cat_opts = ["Todos", "Recorrente", "Frequente", "Novo"]
            seen_lower = {c.lower() for c in cat_opts}
            for c_name in get_cliente_categorias(force_reload=True):
                if c_name and c_name.lower() not in seen_lower:
                    seen_lower.add(c_name.lower())
                    cat_opts.append(c_name)
            for cl in all_cls:
                c_name = str(cl.get("categoria") or "").strip()
                if c_name and c_name.lower() not in seen_lower:
                    seen_lower.add(c_name.lower())
                    cat_opts.append(c_name)

            loc_opts = ["Todos os bairros"]
            seen_loc = set()
            for cl in all_cls:
                loc = self._cli_location(cl)
                if loc and loc not in seen_loc:
                    seen_loc.add(loc)
                    loc_opts.append(loc)

            init_cat = "Novo" if self._cli_filter == "Novos" else self._cli_filter
            draft = {
                "cat": init_cat if init_cat in cat_opts else "Todos",
                "status": getattr(self, "_cli_status_filter", "Todos"),
                "lim": getattr(self, "_cli_limite_filter", "Todos"),
                "loc": getattr(self, "_cli_local_filter", "Todos os bairros"),
            }
            if draft["loc"] not in loc_opts:
                draft["loc"] = "Todos os bairros"

            top_win = self.winfo_toplevel()
            top_win.update_idletasks()
            top_search.update_idletasks()
            px = max(12, top_search.winfo_rootx())
            py = top_search.winfo_rooty() + (top_search.winfo_height() or 40) + 8
            pw = max(340, top_search.winfo_width() or 380)

            panel_shell, panel_cv, p_bg_id, p_sh_mgr = _create_layered_popover(
                top_win, pw, 340, radius=12, border_hex="#CBD5E1", border_px=1.25,
            )
            panel_shell._top_win = top_win
            self._cli_filter_panel = panel_shell

            panel = tk.Frame(panel_cv, bg="#FFFFFF", bd=0, highlightthickness=0)
            panel_win = panel_cv.create_window(2, 6, window=panel, anchor="nw", width=pw - 4)

            # Cabeçalho do filtro
            fhdr = tk.Frame(panel, bg="#FFFFFF")
            fhdr.pack(side="top", fill="x", padx=15, pady=(8, 10))
            _CrispText(
                fhdr, text="Filtrar Clientes",
                font=_get_font(12, "semibold"), fg=_C["primary"], bg="#FFFFFF",
            ).pack(side="left")

            div_top = tk.Frame(panel, bg="#E2E8F0", height=1)
            div_top.pack(side="top", fill="x")

            fbody = tk.Frame(panel, bg="#FFFFFF")
            fbody.pack(side="top", fill="x", padx=15, pady=(12, 8))

            # 1. Categoria (flow layout automático)
            _CrispText(
                fbody, text="Categoria",
                font=_get_font(10.5, "semibold"), fg=_C["text"], bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 8))

            cat_flow = tk.Frame(fbody, bg="#FFFFFF")
            cat_flow.pack(fill="x", pady=(0, 12))
            cat_btns = {}

            def _sync_cat_btns():
                for cname, btn in cat_btns.items():
                    sel = (cname == draft["cat"])
                    btn.set_style(
                        fg=_C["primary"] if sel else _C["text"],
                        bg_hex=_C["group_active"] if sel else "#FFFFFF",
                        hover_hex=_C["group_active"] if sel else _C["hover"],
                        border_hex=_C["primary"] if sel else "#CBD5E1",
                    )

            def _pick_cat(cname):
                draft["cat"] = cname
                _sync_cat_btns()

            cur_row = tk.Frame(cat_flow, bg="#FFFFFF")
            cur_row.pack(fill="x", pady=(0, 6))
            row_w = 0
            max_row_w = pw - 34
            for cname in cat_opts:
                sel = (cname == draft["cat"])
                b = _PillButton(
                    cur_row,
                    text=cname,
                    font=_get_font(9.5, "semibold"),
                    fg=_C["primary"] if sel else _C["text"],
                    bg_hex=_C["group_active"] if sel else "#FFFFFF",
                    hover_hex=_C["group_active"] if sel else _C["hover"],
                    parent_bg="#FFFFFF",
                    border_hex=_C["primary"] if sel else "#CBD5E1",
                    radius=15,
                    height=30,
                    padx=14,
                    command=lambda n=cname: _pick_cat(n),
                )
                bw = b._btn_w + 8
                if row_w > 0 and row_w + bw > max_row_w:
                    b.destroy()
                    cur_row = tk.Frame(cat_flow, bg="#FFFFFF")
                    cur_row.pack(fill="x", pady=(0, 6))
                    b = _PillButton(
                        cur_row,
                        text=cname,
                        font=_get_font(9.5, "semibold"),
                        fg=_C["primary"] if sel else _C["text"],
                        bg_hex=_C["group_active"] if sel else "#FFFFFF",
                        hover_hex=_C["group_active"] if sel else _C["hover"],
                        parent_bg="#FFFFFF",
                        border_hex=_C["primary"] if sel else "#CBD5E1",
                        radius=15,
                        height=30,
                        padx=14,
                        command=lambda n=cname: _pick_cat(n),
                    )
                    row_w = 0
                b.pack(side="left", padx=(0, 8))
                cat_btns[cname] = b
                row_w += bw

            # 2. Situação do Cadastro (Todos | Ativos | Desativados)
            _CrispText(
                fbody, text="Situação do Cadastro",
                font=_get_font(10.5, "semibold"), fg=_C["text"], bg="#FFFFFF",
            ).pack(anchor="w", pady=(2, 8))

            st_row = tk.Frame(fbody, bg="#FFFFFF")
            st_row.pack(fill="x", pady=(0, 12))
            st_btns = {}

            def _sync_st_btns():
                for sname, btn in st_btns.items():
                    sel = (sname == draft["status"])
                    btn.set_style(
                        fg=_C["primary"] if sel else _C["text"],
                        bg_hex=_C["group_active"] if sel else "#FFFFFF",
                        hover_hex=_C["group_active"] if sel else _C["hover"],
                        border_hex=_C["primary"] if sel else "#CBD5E1",
                    )

            def _pick_st(sname):
                draft["status"] = sname
                _sync_st_btns()

            for sname in ("Todos", "Ativos", "Desativados"):
                sel = (sname == draft["status"])
                b = _PillButton(
                    st_row,
                    text=sname,
                    font=_get_font(9.5, "semibold"),
                    fg=_C["primary"] if sel else _C["text"],
                    bg_hex=_C["group_active"] if sel else "#FFFFFF",
                    hover_hex=_C["group_active"] if sel else _C["hover"],
                    parent_bg="#FFFFFF",
                    border_hex=_C["primary"] if sel else "#CBD5E1",
                    radius=15,
                    height=30,
                    padx=14,
                    command=lambda n=sname: _pick_st(n),
                )
                b.pack(side="left", padx=(0, 8))
                st_btns[sname] = b

            # 3. Limite a Prazo
            _CrispText(
                fbody, text="Limite a Prazo",
                font=_get_font(10.5, "semibold"), fg=_C["text"], bg="#FFFFFF",
            ).pack(anchor="w", pady=(2, 8))

            lim_row = tk.Frame(fbody, bg="#FFFFFF")
            lim_row.pack(fill="x", pady=(0, 14))
            lim_btns = {}

            def _sync_lim_btns():
                for lname, btn in lim_btns.items():
                    sel = (lname == draft["lim"])
                    btn.set_style(
                        fg=_C["primary"] if sel else _C["text"],
                        bg_hex=_C["group_active"] if sel else "#FFFFFF",
                        hover_hex=_C["group_active"] if sel else _C["hover"],
                        border_hex=_C["primary"] if sel else "#CBD5E1",
                    )

            def _pick_lim(lname):
                draft["lim"] = lname
                _sync_lim_btns()

            for lname in ("Todos", "Com limite", "Sem limite"):
                sel = (lname == draft["lim"])
                b = _PillButton(
                    lim_row,
                    text=lname,
                    font=_get_font(9.5, "semibold"),
                    fg=_C["primary"] if sel else _C["text"],
                    bg_hex=_C["group_active"] if sel else "#FFFFFF",
                    hover_hex=_C["group_active"] if sel else _C["hover"],
                    parent_bg="#FFFFFF",
                    border_hex=_C["primary"] if sel else "#CBD5E1",
                    radius=15,
                    height=30,
                    padx=14,
                    command=lambda n=lname: _pick_lim(n),
                )
                b.pack(side="left", padx=(0, 8))
                lim_btns[lname] = b

            # 3. Bairro / Cidade (Dropdown estilizado 4x BOX + fonte FreeType)
            _CrispText(
                fbody, text="Bairro / Cidade",
                font=_get_font(10.5, "semibold"), fg=_C["text"], bg="#FFFFFF",
            ).pack(anchor="w", pady=(2, 8))

            sel_cv = tk.Canvas(fbody, height=38, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
            sel_cv.pack(fill="x", pady=(0, 8))
            sel_ref = [None, None]

            def _draw_loc_select(e=None):
                sw = int(sel_cv.winfo_width() or (pw - 34))
                if sw < 40:
                    sw = pw - 34
                dd_open = getattr(self, "_cli_dropdown_panel", None) is not None
                b_rgba = _hex_to_rgba(_C["primary"]) if dd_open else (203, 213, 225, 255)
                b_px = 1.4 if dd_open else 1.2
                sel_cv.delete("all")
                img = _make_box_img(sw, 38, 9, (255, 255, 255, 255), b_rgba, border_px=b_px, master=sel_cv)
                sel_ref[0] = img
                sel_cv.create_image(0, 0, image=img, anchor="nw")
                sel_cv.create_text(
                    14, 18.5,
                    text=draft["loc"],
                    font=_get_font(10, "semibold" if draft["loc"] != "Todos os bairros" else "normal"),
                    fill=_C["primary"] if draft["loc"] != "Todos os bairros" else _C["text"],
                    anchor="w",
                )
                sel_cv.create_image(sw - 18, 19, image=self._ico_caret_up if dd_open else self._ico_caret_down, anchor="center")

            def _close_loc_dropdown():
                dd = getattr(self, "_cli_dropdown_panel", None)
                self._cli_dropdown_panel = None
                if dd is not None:
                    try:
                        dd.destroy()
                    except Exception:
                        pass
                try:
                    _draw_loc_select()
                except Exception:
                    pass

            def _toggle_loc_dropdown(_=None):
                if getattr(self, "_cli_dropdown_panel", None) is not None:
                    _close_loc_dropdown()
                    return
                sel_cv.update_idletasks()
                dd_w = max(240, sel_cv.winfo_width() or (pw - 34))
                sx = sel_cv.winfo_rootx()
                sy = sel_cv.winfo_rooty()

                pad_v = 6
                row_h = 34
                max_list_h = min(190, len(loc_opts) * row_h)
                box_h = max_list_h + 2 * pad_v

                dd_shell, dd_cv_wrap, d_bg_id, d_sh_mgr = _create_layered_popover(
                    panel_shell, dd_w, box_h, radius=10, border_hex="#CBD5E1", border_px=1.25,
                )
                self._cli_dropdown_panel = dd_shell

                need_scroll = len(loc_opts) * row_h > max_list_h
                inner_w = dd_w - 4
                dd_body = tk.Frame(dd_cv_wrap, bg="#FFFFFF", bd=0, highlightthickness=0)
                dd_cv_wrap.create_window(2, pad_v, window=dd_body, anchor="nw", width=inner_w, height=max_list_h)

                dd_cv = tk.Canvas(dd_body, bg="#FFFFFF", bd=0, highlightthickness=0)
                dd_cv.pack(side="left", fill="both", expand=True)
                if need_scroll:
                    dd_sb = _ThinScrollbar(dd_body, command=dd_cv.yview, bg="#FFFFFF", width=9)
                    dd_cv.configure(yscrollcommand=dd_sb.set)
                    dd_sb.pack(side="right", fill="y", padx=(0, 2))
                cv_w = inner_w - (11 if need_scroll else 0)

                rows_wrap = tk.Frame(dd_cv, bg="#FFFFFF")
                dd_cv.create_window((0, 0), window=rows_wrap, anchor="nw", width=cv_w)

                row_w = max(180, cv_w - 10)
                for opt in loc_opts:
                    is_cur = (opt == draft["loc"])
                    r_cv = tk.Canvas(rows_wrap, width=cv_w, height=row_h, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
                    r_cv.pack(fill="x")
                    r_state = {"hov": False, "refs": []}

                    def _draw_row(rcv=r_cv, st=r_state, val=opt, cur=is_cur):
                        rcv.delete("all")
                        st["refs"] = []
                        if cur:
                            pill = _make_box_img(row_w, row_h - 2, 7, _hex_to_rgba(_C["group_active"]), master=rcv)
                            st["refs"].append(pill)
                            rcv.create_image(5, 1, image=pill, anchor="nw")
                            fg_c, wt = _C["primary"], "semibold"
                        elif st["hov"]:
                            pill = _make_box_img(row_w, row_h - 2, 7, _hex_to_rgba(_C["hover"]), master=rcv)
                            st["refs"].append(pill)
                            rcv.create_image(5, 1, image=pill, anchor="nw")
                            fg_c, wt = _C["primary"], "normal"
                        else:
                            fg_c, wt = _C["text"], "normal"

                        rcv.create_text(15, row_h / 2.0 - 1.0, text=val, font=_get_font(10, wt), fill=fg_c, anchor="w")
                        if cur:
                            rcv.create_image(cv_w - 18, row_h // 2, image=self._ico_check, anchor="center")

                    _draw_row()

                    def _choose(_, val=opt):
                        draft["loc"] = val
                        _close_loc_dropdown()

                    def _enter(_, dr=_draw_row, st=r_state):
                        st["hov"] = True
                        dr()

                    def _leave(_, dr=_draw_row, st=r_state):
                        st["hov"] = False
                        dr()

                    r_cv.bind("<Button-1>", _choose)
                    r_cv.bind("<Enter>", _enter)
                    r_cv.bind("<Leave>", _leave)
                    if need_scroll:
                        r_cv.bind("<MouseWheel>", lambda e: dd_cv.yview_scroll(-1 * (e.delta // 120), "units"))

                dd_shell._opt_rows = rows_wrap
                rows_wrap.update_idletasks()
                dd_cv.configure(scrollregion=(0, 0, cv_w, len(loc_opts) * row_h))
                if need_scroll:
                    dd_cv.bind("<MouseWheel>", lambda e: dd_cv.yview_scroll(-1 * (e.delta // 120), "units"))

                scr_h = self.winfo_screenheight()
                dy = (sy + 42) if (sy + 42 + box_h <= scr_h - 12) else max(8, sy - box_h - 4)
                _place_layered_popover(
                    dd_shell, dd_cv_wrap, d_bg_id, d_sh_mgr, sx, dy, dd_w, box_h,
                    radius=10, border_hex="#CBD5E1", border_px=1.25,
                )
                dd_shell.bind("<Escape>", lambda _e: _close_loc_dropdown())
                _draw_loc_select()

            sel_cv.bind("<Configure>", _draw_loc_select)
            sel_cv.bind("<Button-1>", _toggle_loc_dropdown)

            # Rodapé: divisor + Limpar + Aplicar
            div_bot = tk.Frame(panel, bg="#E2E8F0", height=1)
            div_bot.pack(side="top", fill="x")
            ffoot = tk.Frame(panel, bg="#FFFFFF", height=50)
            ffoot.pack(side="top", fill="x", padx=15)
            ffoot.pack_propagate(False)

            def _apply_filters():
                self._cli_filter = draft["cat"]
                self._cli_status_filter = draft["status"]
                self._cli_limite_filter = draft["lim"]
                self._cli_local_filter = draft["loc"]
                self._cli_selected_idx = 0
                _close_filter_panel()
                _update_pills()
                _refresh_list()

            def _clear_filters():
                draft["cat"] = "Todos"
                draft["status"] = "Todos"
                draft["lim"] = "Todos"
                draft["loc"] = "Todos os bairros"
                self._cli_filter = "Todos"
                self._cli_status_filter = "Todos"
                self._cli_limite_filter = "Todos"
                self._cli_local_filter = "Todos os bairros"
                self._cli_selected_idx = 0
                _close_loc_dropdown()
                _sync_cat_btns()
                _sync_st_btns()
                _sync_lim_btns()
                _draw_loc_select()
                _update_pills()
                _update_filter_trigger()
                _refresh_list()

            _PillButton(
                ffoot,
                text="Aplicar",
                font=_get_font(10, "semibold"),
                fg="#FFFFFF",
                bg_hex=_C["primary"],
                hover_hex=_C["primary_hover"],
                parent_bg="#FFFFFF",
                radius=9,
                height=34,
                padx=18,
                command=_apply_filters,
            ).pack(side="right", pady=8)

            lbl_clear = _CrispText(
                ffoot, text="Limpar", font=_get_font(10, "semibold"),
                fg=_C["muted"], bg="#FFFFFF", cursor="hand2", padx=12,
            )
            lbl_clear.pack(side="right", padx=(0, 8), pady=8)
            lbl_clear.bind("<Button-1>", lambda _: _clear_filters())
            lbl_clear.bind("<Enter>", lambda _: lbl_clear.set_style(fg=_C["primary"]))
            lbl_clear.bind("<Leave>", lambda _: lbl_clear.set_style(fg=_C["muted"]))

            panel.update_idletasks()
            panel_h = panel.winfo_reqheight()
            box_h = panel_h + 12
            scr_w = self.winfo_screenwidth()
            scr_h = self.winfo_screenheight()
            px_s = min(max(8, px), max(8, scr_w - pw - 12))
            py_s = py if (py + box_h <= scr_h - 12) else max(8, top_search.winfo_rooty() - box_h - 6)
            panel_cv.itemconfig(panel_win, width=pw - 4, height=panel_h)
            _place_layered_popover(
                panel_shell, panel_cv, p_bg_id, p_sh_mgr, px_s, py_s, pw, box_h,
                radius=12, border_hex="#CBD5E1", border_px=1.25,
            )

            def _outside_filter(ev):
                if getattr(self, "_cli_filter_panel", None) is None or not panel_shell.winfo_exists():
                    return
                try:
                    x1, y1 = panel_shell.winfo_rootx(), panel_shell.winfo_rooty()
                    in_p = (x1 <= ev.x_root <= x1 + panel_shell.winfo_width() and y1 <= ev.y_root <= y1 + panel_shell.winfo_height())
                    in_dd = False
                    dd_p = getattr(self, "_cli_dropdown_panel", None)
                    if dd_p is not None and dd_p.winfo_exists():
                        dx1, dy1 = dd_p.winfo_rootx(), dd_p.winfo_rooty()
                        in_dd = (dx1 <= ev.x_root <= dx1 + dd_p.winfo_width() and dy1 <= ev.y_root <= dy1 + dd_p.winfo_height())
                    bx1, by1 = btn_sort.winfo_rootx(), btn_sort.winfo_rooty()
                    in_btn = (bx1 <= ev.x_root <= bx1 + btn_sort.winfo_width() and by1 <= ev.y_root <= by1 + btn_sort.winfo_height())
                    if not (in_p or in_dd or in_btn):
                        _close_filter_panel()
                except Exception:
                    _close_filter_panel()

            panel_shell.bind("<Escape>", lambda _e: _close_filter_panel())
            panel_shell.after_idle(lambda: setattr(panel_shell, "_outside_bind_id", top_win.bind("<Button-1>", _outside_filter, add="+")) if panel_shell.winfo_exists() else None)
            _update_filter_trigger()
            _draw_loc_select()

        act0 = _has_active_adv_filter()
        btn_sort = _PillButton(
            btn_sort_slot,
            text="",
            bg_hex=_C["group_active"] if act0 else "#FFFFFF",
            hover_hex=_C["group_active"] if act0 else _C["hover"],
            parent_bg="#FFFFFF",
            border_hex=_C["primary"] if act0 else "#CBD5E1",
            radius=9,
            height=40,
            padx=0,
            min_width=40,
            icon=self._ico_sliders_active if act0 else self._ico_sliders,
            command=_open_filter_panel,
        )
        btn_sort.pack(fill="both", expand=True)
        self._cli_filter_btn_sync = _update_filter_trigger
        self._open_cli_filter_fn = _open_filter_panel
        self._close_cli_filter_fn = _close_filter_panel

        # Clicar fora na área direita fecha o painel de filtro aberto
        right_card.bind("<Button-1>", lambda _: _close_filter_panel())

        def _on_focus_in(_=None):
            if self._cli_filter_panel is not None:
                _close_filter_panel()
            if is_ph[0]:
                is_ph[0] = False
                ent.configure(fg=_C["title_fg"])
                sv.set("")

        def _on_focus_out(_=None):
            if not sv.get().strip():
                is_ph[0] = True
                ent.configure(fg="#94A3B8")
                sv.set(PH_TEXT)

        def _on_search_change(*_):
            if is_ph[0]:
                return
            self._search_term = sv.get().strip().lower()
            self._cli_selected_idx = 0
            _refresh_list()

        def _reset_search():
            if not is_ph[0]:
                is_ph[0] = True
                ent.configure(fg="#94A3B8")
                sv.set(PH_TEXT)
            self._search_term = ""

        ent.bind("<FocusIn>", _on_focus_in)
        ent.bind("<FocusOut>", _on_focus_out)
        sv.trace_add("write", _on_search_change)
        wrap._refresh_clientes_fn = _refresh_list
        wrap._reset_search_fn = _reset_search

        _refresh_list()

    # ── Ações CRUD e Modais ──────────────────────────────────────────────────

    def _on_new_clicked(self):
        iid = self._active_item
        if iid == "produtos":
            if getattr(self, "_produtos_view", None) is not None:
                self._produtos_view.open_produto_modal(None)
            else:
                self._open_produto_modal(None)
        elif iid == "categorias":
            self._open_categoria_modal(None)
        elif iid == "cupons" and getattr(self, "_cupons_view", None) is not None:
            self._cupons_view.open_cupom_modal(None)
        elif iid == "compras" and getattr(self, "_compras_view", None) is not None:
            self._compras_view.open_nova_compra_modal(None)
        elif iid == "insumos_cadastrados" and getattr(self, "_insumos_view", None) is not None:
            self._insumos_view.open_insumo_modal(None)
        elif iid == "clientes":
            self._open_cliente_editor(None)
        elif iid == "resumo_clientes" and getattr(self, "_resumo_view", None) is not None:
            self._resumo_view.open_pagamento_modal(None)
        elif iid == "historico_cliente" and getattr(self, "_historico_view", None) is not None:
            self._historico_view.open_pagamento_modal()
        elif iid == "extrato_pagamentos" and getattr(self, "_extrato_view", None) is not None:
            self._extrato_view.export_csv()
        elif iid == "relatorios" and getattr(self, "_relatorios_view", None) is not None:
            self._relatorios_view.export_csv()
        elif iid == "financas" and getattr(self, "_financas_view", None) is not None:
            self._financas_view.open_lancamento_modal()
        elif iid == "carteira" and getattr(self, "_carteira_view", None) is not None:
            self._carteira_view.open_cartao_modal(None)
        elif iid == "contador" and getattr(self, "_contador_view", None) is not None:
            self._contador_view.export_pacote()
        elif iid == "usuarios" and getattr(self, "_usuarios_view", None) is not None:
            if not self._usuarios_view.is_form_open():
                self._usuarios_view.open_user_form(None)
        elif iid == "pdvs" and getattr(self, "_pdvs_view", None) is not None:
            if not self._pdvs_view.is_form_open():
                self._pdvs_view.open_pdv_form(None)
        elif iid == "historico_login" and getattr(self, "_historico_login_view", None) is not None:
            self._historico_login_view.export_csv()

    def _open_cliente_editor(self, cliente: dict = None):
        if self._app and hasattr(self._app, "open_cliente_cadastro"):
            self._app.open_cliente_cadastro(cliente)

    def _create_modal(self, title: str, width: int = 440, height: int = 340):
        self.close_active_popups()
        top = self.winfo_toplevel()
        top.update_idletasks()
        rx, ry, rw, rh = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

        scrim = tk.Toplevel(top)
        scrim.overrideredirect(True)
        scrim.configure(bg="#000000")
        try:
            scrim.attributes("-alpha", 0.42)
        except Exception:
            pass
        scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
        _set_win32_owner(scrim, top)

        dlg = tk.Toplevel(top)
        dlg.overrideredirect(True)
        dlg.configure(bg="#FFFFFF")
        x = rx + (rw - width) // 2
        y = ry + (rh - height) // 2
        dlg.geometry(f"{width}x{height}+{x}+{y}")
        _set_win32_owner(dlg, top)
        scrim.lift(top)
        dlg.lift(scrim)
        dlg.focus_force()

        self._active_modal = dlg
        self._active_scrim = scrim

        def _on_scrim_click(_=None):
            self.close_active_popups()
            _bring_window_front(top)

        def _on_dlg_click(event=None):
            try:
                had_focus = top.focus_displayof() is not None
                top.lift()
                if scrim.winfo_exists():
                    scrim.lift(top)
                    dlg.lift(scrim)
                else:
                    dlg.lift(top)
                if not had_focus:
                    _bring_window_front(dlg)
                    w = getattr(event, "widget", None)
                    if w is not None and isinstance(w, tk.Entry):
                        dlg.after_idle(lambda ew=w: ew.focus_set() if ew.winfo_exists() else None)
            except Exception:
                pass

        scrim.bind("<Button-1>", _on_scrim_click)
        dlg.bind("<Button-1>", _on_dlg_click, add="+")

        border = tk.Frame(dlg, bg="#CBD5E1")
        border.pack(fill="both", expand=True)
        inner = tk.Frame(border, bg="#FFFFFF")
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        hdr = tk.Frame(inner, bg="#FFFFFF", height=46)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text=title, font=_get_font(12, "semibold"), fg=_C["primary"], bg="#FFFFFF", bd=0).pack(side="left", padx=18)
        btn_x = _make_close_btn(hdr, lambda: (self.close_active_popups(), _bring_window_front(top)), bg_hex="#FFFFFF", size=30)
        btn_x.pack(side="right", padx=12, pady=8)
        tk.Frame(inner, bg=_C["divider"], height=1).pack(side="top", fill="x")

        body = tk.Frame(inner, bg="#FFFFFF", padx=20, pady=14)
        body.pack(side="top", fill="both", expand=True)
        footer = tk.Frame(inner, bg="#FFFFFF", height=46)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        tk.Frame(inner, bg=_C["divider"], height=1).pack(side="bottom", fill="x")
        return body, footer

    def _add_modal_field(self, parent, label: str, initial: str = ""):
        tk.Label(parent, text=label, font=_get_font(9), fg=_C["muted"], bg="#FFFFFF", anchor="w", bd=0).pack(fill="x", pady=(6, 1))
        var = tk.StringVar(value=initial)
        ent = tk.Entry(
            parent, textvariable=var, font=_get_font(10.5),
            fg=_C["title_fg"], bg="#FFFFFF", bd=0, highlightthickness=0, insertbackground=_C["primary"],
        )
        ent.pack(fill="x", ipady=4)
        tk.Frame(parent, bg="#CBD5E1", height=1).pack(fill="x", pady=(0, 4))
        return var, ent

    def _add_modal_footer_buttons(self, footer, on_save):
        btn_c = tk.Label(footer, text="CANCELAR", font=_get_font(10, "bold"), fg=_C["text"], bg="#FFFFFF", cursor="hand2")
        btn_c.pack(side="left", fill="both", expand=True)
        btn_c.bind("<Button-1>", lambda _: self.close_active_popups())
        tk.Frame(footer, bg=_C["divider"], width=1).pack(side="left", fill="y")
        btn_s = tk.Label(footer, text="SALVAR", font=_get_font(10, "bold"), fg="#FFFFFF", bg=_C["primary"], cursor="hand2")
        btn_s.pack(side="left", fill="both", expand=True)
        btn_s.bind("<Button-1>", lambda _: on_save())

    def _open_produto_modal(self, prod: dict = None):
        is_edit = prod is not None
        body, footer = self._create_modal("Editar Produto" if is_edit else "Novo Produto", width=440, height=400)
        v_nome, ent0 = self._add_modal_field(body, "Nome do produto", (prod or {}).get("nome_curto") or (prod or {}).get("nome", ""))
        v_preco, _ = self._add_modal_field(body, "Preço (R$)", f"{float((prod or {}).get('preco', 0.0)):.2f}".replace(".", ","))
        cats = [c["nome"] for c in get_categorias(force_reload=True) if c.get("id") != "todos"]
        default_cat = (prod or {}).get("categoria") or (cats[0] if cats else "PANIFICADORA")
        v_cat, _ = self._add_modal_field(body, "Categoria", default_cat)
        v_un, _ = self._add_modal_field(body, "Unidade (Un, Kg, Kit...)", (prod or {}).get("unidade", "Un"))
        v_cod, _ = self._add_modal_field(body, "Código de barras", (prod or {}).get("cod_barras", ""))

        def _save():
            nome = v_nome.get().strip()
            if not nome:
                messagebox.showwarning("Produto", "Informe o nome do produto.", parent=self._active_modal)
                return
            try:
                preco = float(v_preco.get().strip().replace(",", ".") or "0")
            except ValueError:
                messagebox.showwarning("Produto", "Preço inválido.", parent=self._active_modal)
                return
            payload = dict(prod or {})
            payload.update({
                "nome_curto": nome,
                "nome": f"{payload['codigo']} - {nome}" if is_edit and payload.get("codigo") else nome,
                "preco": preco,
                "categoria": v_cat.get().strip() or "PANIFICADORA",
                "unidade": v_un.get().strip() or "Un",
                "cod_barras": v_cod.get().strip(),
            })
            save_produto(payload)
            self.close_active_popups()
            self._notify_balcao_refresh()
            self._render_active_content()

        self._add_modal_footer_buttons(footer, _save)
        ent0.focus_set()

    def _delete_produto(self, prod: dict):
        if messagebox.askyesno("Excluir produto", f"Deseja excluir '{prod.get('nome_curto') or prod.get('nome')}'?"):
            delete_produto(prod.get("id"))
            self._notify_balcao_refresh()
            self._render_active_content()

    def _open_categoria_modal(self, cat: dict = None):
        is_edit = cat is not None
        body, footer = self._create_modal("Editar Categoria" if is_edit else "Nova Categoria", width=400, height=215)
        v_nome, ent0 = self._add_modal_field(body, "Nome da categoria", (cat or {}).get("nome", ""))

        def _save():
            nome = v_nome.get().strip()
            if not nome:
                messagebox.showwarning("Categoria", "Informe o nome da categoria.", parent=self._active_modal)
                return
            save_categoria(nome, cat_id=(cat or {}).get("id"))
            self.close_active_popups()
            self._notify_balcao_refresh()
            self._render_active_content()

        self._add_modal_footer_buttons(footer, _save)
        ent0.focus_set()

    def _delete_categoria(self, cat: dict):
        if messagebox.askyesno("Excluir categoria", f"Deseja excluir a categoria '{cat.get('nome')}'?"):
            delete_categoria(cat.get("id"))
            self._notify_balcao_refresh()
            self._render_active_content()

    def _open_cupom_modal(self, cupom: dict = None):
        is_edit = cupom is not None
        body, footer = self._create_modal("Editar Cupom" if is_edit else "Novo Cupom de Desconto", width=420, height=340)
        v_cod, ent0 = self._add_modal_field(body, "Código do cupom (ex.: PROMO10)", (cupom or {}).get("codigo", ""))
        v_tipo, _ = self._add_modal_field(body, "Tipo (Percentual (%) ou Valor Fixo (R$))", (cupom or {}).get("tipo", "Percentual (%)"))
        v_val, _ = self._add_modal_field(body, "Valor do desconto", str((cupom or {}).get("valor", "10")))
        v_desc, _ = self._add_modal_field(body, "Descrição (opcional)", (cupom or {}).get("descricao", ""))

        def _save():
            cod = v_cod.get().strip().upper()
            if not cod:
                messagebox.showwarning("Cupom", "Informe o código do cupom.", parent=self._active_modal)
                return
            try:
                val = float(v_val.get().strip().replace(",", ".") or "0")
            except ValueError:
                messagebox.showwarning("Cupom", "Valor inválido.", parent=self._active_modal)
                return
            tipo_raw = v_tipo.get().strip()
            tipo = "Valor Fixo (R$)" if "fixo" in tipo_raw.lower() or "r$" in tipo_raw.lower() else "Percentual (%)"
            save_cupom({
                "id": (cupom or {}).get("id"),
                "codigo": cod,
                "tipo": tipo,
                "valor": val,
                "ativo": (cupom or {}).get("ativo", True),
                "descricao": v_desc.get().strip(),
            })
            self.close_active_popups()
            self._render_active_content()

        self._add_modal_footer_buttons(footer, _save)
        ent0.focus_set()

    def _delete_cliente(self, cli: dict):
        if not isinstance(cli, dict):
            return
        cid = cli.get("id")
        nome = str(cli.get("nome") or "Cliente").strip()
        if cid == 4 or nome.upper() == "CONSUMIDOR FINAL - PADRÃO":
            return

        def _do_del():
            if delete_cliente(cid):
                if getattr(self, "_cli_selected_id", None) == cid:
                    self._cli_selected_id = None
                if self._app and hasattr(self._app, "_on_cliente_deleted"):
                    self._app._on_cliente_deleted(cid)
                elif self._active_item == "clientes":
                    self.refresh_data()
                if self._app and hasattr(self._app, "show_toast"):
                    self._app.show_toast(f"Cliente '{nome}' excluído!")

        from pages.insumos_cadastrados import show_confirm_dialog

        show_confirm_dialog(
            self,
            self,
            f"Deseja excluir o cliente '{nome}' do cadastro?",
            _do_del,
            title="Excluir cliente cadastrado?",
            card_title=nome,
            card_badge=str(cli.get("categoria") or "Padrão"),
            card_meta_left=str(cli.get("cpf") or cli.get("telefone_celular") or "Sem identificação"),
            card_meta_right="Ação permanente",
            cancel_label="CANCELAR (ESC)",
            confirm_label="EXCLUIR",
        )

    def _delete_cupom(self, cupom: dict):
        if messagebox.askyesno("Excluir cupom", f"Deseja excluir o cupom '{cupom.get('codigo')}'?"):
            delete_cupom(cupom.get("id"))
            self._render_active_content()

    def close_active_popups(self) -> bool:
        closed = False
        for attr in ("_active_modal", "_active_scrim", "_cli_dropdown_panel", "_cli_filter_panel"):
            w = getattr(self, attr, None)
            setattr(self, attr, None)
            if w is not None:
                try:
                    w.destroy()
                    closed = True
                except Exception:
                    pass
        if getattr(self, "_resumo_view", None) is not None:
            try:
                if self._resumo_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if getattr(self, "_historico_view", None) is not None:
            try:
                if self._historico_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if getattr(self, "_extrato_view", None) is not None:
            try:
                if self._extrato_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if getattr(self, "_relatorios_view", None) is not None:
            try:
                if self._relatorios_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if getattr(self, "_financas_view", None) is not None:
            try:
                if self._financas_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if getattr(self, "_contador_view", None) is not None:
            try:
                if self._contador_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if getattr(self, "_produtos_view", None) is not None:
            try:
                if self._produtos_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if getattr(self, "_compras_view", None) is not None:
            try:
                if self._compras_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if getattr(self, "_insumos_view", None) is not None:
            try:
                if self._insumos_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if getattr(self, "_hdr_cupom_sel", None) is not None:
            try:
                self._hdr_cupom_sel.close_popup()
            except Exception:
                pass
        if getattr(self, "_cupons_view", None) is not None:
            try:
                if self._cupons_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if getattr(self, "_usuarios_view", None) is not None:
            try:
                if self._usuarios_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if getattr(self, "_pdvs_view", None) is not None:
            try:
                if self._pdvs_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if getattr(self, "_historico_login_view", None) is not None:
            try:
                if self._historico_login_view.close_active_popups():
                    closed = True
            except Exception:
                pass
        if hasattr(self, "_cli_filter_btn_sync"):
            try:
                self._cli_filter_btn_sync()
            except Exception:
                pass
        return closed

    def handle_key(self, combo: str, keysym: str, event=None) -> str:
        from data.atalhos_db import get_shortcut_keys, normalize_key_combo
        if combo == "F2" or combo == normalize_key_combo(get_shortcut_keys("admin_novo")):
            if self._active_item == "usuarios" and getattr(self, "_usuarios_view", None) is not None and self._usuarios_view.is_form_open():
                if self._usuarios_view._form_view is not None:
                    self._usuarios_view._form_view._on_save()
                return "break"
            if self._active_item == "pdvs" and getattr(self, "_pdvs_view", None) is not None and self._pdvs_view.is_form_open():
                if self._pdvs_view._form_view is not None:
                    self._pdvs_view._form_view._on_save()
                return "break"
            self._on_new_clicked()
            return "break"
        if combo in ("CTRL+F", "F3") or combo == normalize_key_combo(get_shortcut_keys("admin_buscar")):
            ent = getattr(self, "_hdr_prod_search_ent", None)
            if ent is not None and ent.winfo_exists() and ent.winfo_viewable():
                ent.focus_set()
                ent.select_range(0, "end")
                return "break"
            for v_attr in ("_relatorios_view", "_financas_view", "_contador_view", "_resumo_view", "_extrato_view", "_cupons_view", "_compras_view", "_usuarios_view", "_pdvs_view", "_historico_login_view"):
                v_obj = getattr(self, v_attr, None)
                if v_obj is not None:
                    for attr in ("_search_entry", "search_entry", "_entry_search"):
                        w = getattr(v_obj, attr, None)
                        if w is not None and w.winfo_exists() and w.winfo_viewable():
                            w.focus_set()
                            w.select_range(0, "end")
                            return "break"
            for attr in ("_search_entry", "search_entry", "_entry_search", "_cli_search_ent"):
                w = getattr(self, attr, None)
                if w is not None and w.winfo_exists() and w.winfo_viewable():
                    w.focus_set()
                    w.select_range(0, "end")
                    return "break"
        return ""
