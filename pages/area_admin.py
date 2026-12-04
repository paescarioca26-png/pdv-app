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
from data.produtos_db import (
    get_all_produtos,
    get_categorias,
    save_produto,
    delete_produto,
    save_categoria,
    delete_categoria,
)
from data.cupons_db import get_all_cupons, save_cupom, delete_cupom
from data.clientes_db import get_all_clientes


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

_RESOLVED_FONTS = None


def _get_font(size, weight="normal"):
    """Retorna a fonte unificada Segoe UI Variable em pixels para máxima nitidez."""
    global _RESOLVED_FONTS
    pt = float(size) if isinstance(size, (int, float)) and size > 0 else 10.5
    px = -int(round(pt * 96 / 72)) if isinstance(size, (int, float)) and size > 0 else int(size)
    if _RESOLVED_FONTS is None:
        try:
            fams = set(tkfont.families())
        except Exception:
            fams = set()
        _RESOLVED_FONTS = {
            "text": "Segoe UI Variable Text" if "Segoe UI Variable Text" in fams else ("Segoe UI" if "Segoe UI" in fams else "Arial"),
            "text_sb": "Segoe UI Variable Text Semibold" if "Segoe UI Variable Text Semibold" in fams else ("Segoe UI Semibold" if "Segoe UI Semibold" in fams else "Segoe UI"),
            "disp": "Segoe UI Variable Display" if "Segoe UI Variable Display" in fams else ("Segoe UI Variable Text" if "Segoe UI Variable Text" in fams else "Segoe UI"),
            "disp_sb": "Segoe UI Variable Display Semib" if "Segoe UI Variable Display Semib" in fams else ("Segoe UI Semibold" if "Segoe UI Semibold" in fams else "Segoe UI"),
        }
    is_disp = pt >= 14.0
    if weight == "semibold":
        return (_RESOLVED_FONTS["disp_sb"] if is_disp else _RESOLVED_FONTS["text_sb"], px)
    if weight == "bold":
        return (_RESOLVED_FONTS["disp"] if is_disp else _RESOLVED_FONTS["text"], px, "bold")
    return (_RESOLVED_FONTS["disp"] if is_disp else _RESOLVED_FONTS["text"], px)


def _set_win32_owner(child_window, parent_window):
    """Define janela pai como proprietária Win32 do modal overrideredirect."""
    try:
        if sys.platform != "win32":
            return
        u32 = ctypes.windll.user32
        hwnd = parent_window.winfo_id()
        p_hwnd = u32.GetAncestor(hwnd, 2) or hwnd
        c_hwnd = child_window.winfo_id()
        if not p_hwnd or not c_hwnd:
            return
        set_long = getattr(u32, "SetWindowLongPtrW", u32.SetWindowLongW)
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_long.restype = ctypes.c_ssize_t
        set_long(c_hwnd, -8, p_hwnd)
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


_TTF_CACHE = {}
_TEXT_IMG_CACHE = {}


def _get_pil_font(font_tuple) -> ImageFont.FreeTypeFont:
    """Resolve tupla de fonte para SegUIVar.ttf / Segoe UI em 1x (zero ClearType RGB fringe)."""
    fam = str(font_tuple[0]) if font_tuple else "Segoe UI Variable Text"
    raw_sz = int(font_tuple[1]) if len(font_tuple) > 1 else -14
    px = abs(raw_sz) if raw_sz < 0 else int(round(raw_sz * 96 / 72))
    weight = str(font_tuple[2]).lower() if len(font_tuple) > 2 else "normal"
    fl = fam.lower()
    if "semib" in fl:
        weight = "semibold"
    elif "medium" in fl:
        weight = "medium"

    wght_val = {"normal": 400, "medium": 500, "semibold": 600, "bold": 680}.get(weight, 400)
    opsz_val = round(max(8.0, min(36.0, px * 0.75)), 1)
    key = (wght_val, px, opsz_val)
    if key in _TTF_CACHE:
        return _TTF_CACHE[key]

    loaded = None
    var_fp = r"C:\Windows\Fonts\SegUIVar.ttf"
    if os.path.exists(var_fp):
        try:
            vf = ImageFont.truetype(var_fp, px)
            vf.set_variation_by_axes([wght_val, opsz_val])
            loaded = vf
        except Exception:
            loaded = None

    if loaded is None:
        if weight in ("semibold", "medium"):
            cands = (r"C:\Windows\Fonts\seguisb.ttf", r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\segoeui.ttf")
        elif weight == "bold":
            cands = (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\seguisb.ttf", r"C:\Windows\Fonts\segoeui.ttf")
        else:
            cands = (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\Roboto-Regular.ttf")
        for fp in cands:
            if os.path.exists(fp):
                try:
                    loaded = ImageFont.truetype(fp, px)
                    break
                except Exception:
                    pass
    if loaded is None:
        loaded = ImageFont.load_default()
    _TTF_CACHE[key] = loaded
    return loaded


def _wrap_pil_lines(text: str, pil_font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines = []
    d = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    for para in str(text).splitlines() or [""]:
        if max_w <= 0:
            lines.append(para)
            continue
        words = para.split(" ")
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip() if cur else w
            if d.textlength(cand, font=pil_font) <= max_w or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        if cur or not words:
            lines.append(cur)
    return lines or [""]


def _make_text_img(
    text: str,
    font_tuple,
    fg_hex: str,
    bg_hex: str | None = None,
    wraplength: int = 0,
    master=None,
) -> ImageTk.PhotoImage:
    """Renderiza texto FreeType antialiased sem ClearType RGB fringe e com baseline consistente."""
    root_id = id(master.winfo_toplevel()) if master is not None else 0
    key = (root_id, str(text), font_tuple, fg_hex, bg_hex, int(wraplength or 0))
    cached = _TEXT_IMG_CACHE.get(key)
    if cached is not None:
        return cached
    if len(_TEXT_IMG_CACHE) > 700:
        _TEXT_IMG_CACHE.clear()

    pil_font = _get_pil_font(font_tuple)
    lines = _wrap_pil_lines(str(text), pil_font, int(wraplength or 0))
    ascent, descent = pil_font.getmetrics()
    line_h = max(12, ascent + descent + 1)

    d_m = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    max_w = 1
    min_top = 0
    for ln in lines:
        bb = d_m.textbbox((0, 0), ln or " ", font=pil_font, anchor="la")
        max_w = max(max_w, bb[2] + 1)
        if bb[1] < min_top:
            min_top = bb[1]

    pad_t = max(0, -min_top)
    img_w = max(2, int(max_w) + 1)
    img_h = max(line_h, len(lines) * line_h + pad_t)
    bg_rgba = _hex_to_rgba(bg_hex) if bg_hex else (0, 0, 0, 0)
    fg_rgba = _hex_to_rgba(fg_hex)

    im = Image.new("RGBA", (img_w, img_h), bg_rgba)
    d = ImageDraw.Draw(im)
    for i, ln in enumerate(lines):
        d.text((0, pad_t + i * line_h), ln, font=pil_font, fill=fg_rgba, anchor="la")

    photo = ImageTk.PhotoImage(im, master=master)
    _TEXT_IMG_CACHE[key] = photo
    return photo


class _CrispText(tk.Label):
    """tk.Label com texto FreeType Segoe UI Variable (zero ClearType RGB fringe)."""

    def __init__(
        self,
        parent,
        text: str = "",
        font=None,
        fg: str = "#1E293B",
        bg: str = "#FFFFFF",
        wraplength: int = 0,
        **kw,
    ):
        self._t_text = str(text)
        self._t_font = font or _get_font(10.5)
        self._t_fg = fg
        self._t_bg = bg
        self._t_wrap = int(wraplength or 0)
        self._t_img = _make_text_img(self._t_text, self._t_font, self._t_fg, self._t_bg, self._t_wrap, master=parent)
        super().__init__(parent, text=self._t_text, image=self._t_img, bg=self._t_bg, bd=0, highlightthickness=0, **kw)

    def set_style(self, text: str | None = None, fg: str | None = None, bg: str | None = None, wraplength: int | None = None):
        changed = False
        if text is not None and str(text) != self._t_text:
            self._t_text = str(text)
            changed = True
        if fg is not None and fg != self._t_fg:
            self._t_fg = fg
            changed = True
        if bg is not None and bg != self._t_bg:
            self._t_bg = bg
            changed = True
        if wraplength is not None and int(wraplength) != self._t_wrap:
            self._t_wrap = int(wraplength)
            changed = True
        if not changed:
            return
        self._t_img = _make_text_img(self._t_text, self._t_font, self._t_fg, self._t_bg, self._t_wrap, master=self)
        super().configure(text=self._t_text, image=self._t_img, bg=self._t_bg)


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


def _make_trash_icon(size=(14, 14), color=(220, 38, 38, 255), master=None):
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
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_box_pil(
    w: int,
    h: int,
    radius: int,
    fill_rgba: tuple[int, int, int, int],
    border_rgba: tuple[int, int, int, int] | None = None,
    border_px: float = 1.25,
) -> Image.Image:
    """Gera retângulo arredondado 4x concêntrico com downscale BOX (bordas sólidas nítidas e cantos lisos)."""
    scale = 4
    iw, ih = max(4, int(w)), max(4, int(h))
    W, H = iw * scale, ih * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rad = max(1, int(round(radius * scale)))
    if border_rgba:
        bw = max(1, int(round(border_px * scale)))
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=border_rgba)
        d.rounded_rectangle([bw, bw, W - 1 - bw, H - 1 - bw], radius=max(1, rad - bw), fill=fill_rgba)
    else:
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=fill_rgba)
    return im.resize((iw, ih), Image.Resampling.BOX)


def _make_box_img(
    w: int,
    h: int,
    radius: int,
    fill_rgba: tuple[int, int, int, int],
    border_rgba: tuple[int, int, int, int] | None = None,
    border_px: float = 1.25,
    master=None,
):
    return ImageTk.PhotoImage(_make_box_pil(w, h, radius, fill_rgba, border_rgba, border_px), master=master)


def _make_pill_img(w: int, h: int, radius: int, rgba: tuple[int, int, int, int], master=None):
    return _make_box_img(w, h, radius, rgba, master=master)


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
        self._hovered = False
        self._img_cache = {}
        self._recompute_and_draw()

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
        f = _get_pil_font(self._font)
        d = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
        tb = d.textbbox((0, 0), self._text, font=f)
        return max(0, tb[2] - tb[0])

    def _icon_w(self) -> int:
        if self._icon is None:
            return 0
        return self._icon.width if isinstance(self._icon, Image.Image) else self._icon.width()

    def _recompute_and_draw(self):
        tw = self._measure_text_px()
        iw = self._icon_w()
        ico_total = (iw + (8 if self._text else 0)) if iw else 0
        self._btn_w = max(self._min_width, tw + ico_total + 2 * self._padx, self._h)
        self.configure(width=self._btn_w, height=self._h)
        self._draw()

    def _draw(self):
        self.delete("all")
        fill_hex = self._hover_hex if (self._hovered and self._command) else self._bg_hex
        key = (self._btn_w, self._h, self._radius, fill_hex, self._border_hex, self._text, self._fg)
        img = self._img_cache.get(key)
        if img is None:
            comp = _make_box_pil(
                self._btn_w,
                self._h,
                self._radius,
                _hex_to_rgba(fill_hex),
                _hex_to_rgba(self._border_hex) if self._border_hex else None,
                border_px=1.25,
            )
            draw = ImageDraw.Draw(comp)
            pil_font = _get_pil_font(self._font)
            tw = self._measure_text_px()
            fg_rgba = _hex_to_rgba(self._fg)
            cy = self._h / 2.0

            if isinstance(self._icon, Image.Image) and self._text:
                iw = self._icon.width
                total = iw + 8 + tw
                x0 = int(round((self._btn_w - total) / 2.0))
                comp.alpha_composite(self._icon, (x0, (self._h - self._icon.height) // 2))
                draw.text((x0 + iw + 8, cy), self._text, font=pil_font, fill=fg_rgba, anchor="lm")
            elif isinstance(self._icon, Image.Image):
                comp.alpha_composite(self._icon, ((self._btn_w - self._icon.width) // 2, (self._h - self._icon.height) // 2))
            elif self._text and self._icon is None:
                draw.text((self._btn_w / 2.0, cy), self._text, font=pil_font, fill=fg_rgba, anchor="mm")

            img = ImageTk.PhotoImage(comp, master=self)
            self._img_cache[key] = img

        self.create_image(0, 0, image=img, anchor="nw")
        if self._icon is not None and not isinstance(self._icon, Image.Image):
            cy = self._h / 2.0
            if self._text:
                tw = self._measure_text_px()
                iw = self._icon.width()
                total = iw + 8 + tw
                x0 = (self._btn_w - total) / 2.0
                self.create_image(x0 + iw / 2.0, cy, image=self._icon, anchor="center")
                self.create_text(x0 + iw + 8, cy, text=self._text, font=self._font, fill=self._fg, anchor="w")
            else:
                self.create_image(self._btn_w / 2.0, cy, image=self._icon, anchor="center")


_9SLICE_CACHE = {}


def _get_floating_9slice_master(
    pad_x: int = 16,
    pad_top: int = 14,
    pad_bot: int = 18,
    radius: int = 14,
    alpha: int = 24,
    screen_bg: str = "#F3F5F9",
):
    """Gera textura modelo 96x96 com sombra 360° e recorta cantos/tiras reutilizáveis em <2ms (0 blur no resize)."""
    key = (pad_x, pad_top, pad_bot, radius, alpha, screen_bg)
    if key in _9SLICE_CACHE:
        return _9SLICE_CACHE[key]

    c_l = pad_x + radius
    c_r = pad_x + radius
    c_t = pad_top + radius
    c_b = pad_bot + radius
    mw = c_l + c_r + 24
    mh = c_t + c_b + 24
    card_w = mw - 2 * pad_x
    card_h = mh - pad_top - pad_bot

    scale = 2
    sw, sh = mw * scale, mh * scale
    spx, spt = pad_x * scale, pad_top * scale
    scw, sch = card_w * scale, card_h * scale
    srad = radius * scale

    im = Image.new("RGBA", (sw, sh), _hex_to_rgba(screen_bg))
    shadow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [spx, spt + 2 * scale, spx + scw, spt + 2 * scale + sch],
        radius=srad,
        fill=(15, 23, 42, alpha),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=4.5 * scale))
    im.alpha_composite(shadow)

    d_card = ImageDraw.Draw(im)
    d_card.rounded_rectangle([spx, spt, spx + scw, spt + sch], radius=srad, fill=(226, 232, 240, 255))
    d_card.rounded_rectangle(
        [spx + scale, spt + scale, spx + scw - scale, spt + sch - scale],
        radius=max(2, srad - scale),
        fill=(255, 255, 255, 255),
    )
    master_pil = im.resize((mw, mh), Image.Resampling.BOX)

    mx = c_l + 12
    my = c_t + 12
    slices = {
        "c_l": c_l,
        "c_r": c_r,
        "c_t": c_t,
        "c_b": c_b,
        "tl": master_pil.crop((0, 0, c_l, c_t)),
        "tr": master_pil.crop((mw - c_r, 0, mw, c_t)),
        "bl": master_pil.crop((0, mh - c_b, c_l, mh)),
        "br": master_pil.crop((mw - c_r, mh - c_b, mw, mh)),
        "top_1px": master_pil.crop((mx, 0, mx + 1, c_t)),
        "bot_1px": master_pil.crop((mx, mh - c_b, mx + 1, mh)),
        "left_1px": master_pil.crop((0, my, c_l, my + 1)),
        "right_1px": master_pil.crop((mw - c_r, my, mw, my + 1)),
    }
    _9SLICE_CACHE[key] = slices
    return slices


class _FloatingCard(tk.Canvas):
    """Card branco flutuante com sombra suave 9-slice (<0.5ms por resize, sem travamento)."""

    def __init__(
        self,
        parent,
        width: int | None = None,
        pad_x: int = 16,
        pad_top: int = 14,
        pad_bot: int = 18,
        radius: int = 14,
        alpha: int = 24,
        screen_bg: str = "#F3F5F9",
    ):
        kw = {"width": width} if width is not None else {}
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0, **kw)
        self._pad_x = pad_x
        self._pad_top = pad_top
        self._pad_bot = pad_bot
        self._radius = radius
        self._alpha = alpha
        self._screen_bg = screen_bg
        self._last_size = (0, 0)
        self._slices = _get_floating_9slice_master(pad_x, pad_top, pad_bot, radius, alpha, screen_bg)
        self._corner_imgs = {
            k: ImageTk.PhotoImage(self._slices[k], master=self)
            for k in ("tl", "tr", "bl", "br")
        }
        self._edge_imgs = {}
        self._edge_cache_h = {}
        self._edge_cache_w = {}

        self._id_center = self.create_rectangle(0, 0, 1, 1, fill="#FFFFFF", outline="")
        self._id_top = self.create_image(0, 0, anchor="nw")
        self._id_bot = self.create_image(0, 0, anchor="nw")
        self._id_left = self.create_image(0, 0, anchor="nw")
        self._id_right = self.create_image(0, 0, anchor="nw")
        self._id_tl = self.create_image(0, 0, image=self._corner_imgs["tl"], anchor="nw")
        self._id_tr = self.create_image(0, 0, image=self._corner_imgs["tr"], anchor="nw")
        self._id_bl = self.create_image(0, 0, image=self._corner_imgs["bl"], anchor="nw")
        self._id_br = self.create_image(0, 0, image=self._corner_imgs["br"], anchor="nw")

        self.body = tk.Frame(self, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._body_inset = max(6, int(round(radius * 0.35)) + 1)
        self._win_id = self.create_window(
            (pad_x + self._body_inset, pad_top + self._body_inset),
            window=self.body,
            anchor="nw",
        )
        self.bind("<Configure>", self._on_configure)

    def _on_configure(self, event):
        w, h = event.width, event.height
        if w < 48 or h < 48 or (w, h) == self._last_size:
            return
        self._last_size = (w, h)
        s = self._slices
        c_l, c_r, c_t, c_b = s["c_l"], s["c_r"], s["c_t"], s["c_b"]
        mid_w = max(1, w - c_l - c_r)
        mid_h = max(1, h - c_t - c_b)

        ins = self._body_inset
        cw = max(16, w - 2 * self._pad_x - 2 * ins)
        ch = max(16, h - self._pad_top - self._pad_bot - 2 * ins)
        self.coords(self._win_id, self._pad_x + ins, self._pad_top + ins)
        self.itemconfig(self._win_id, width=cw, height=ch)

        # Centro sólido branco e 4 cantos fixos
        self.coords(self._id_center, c_l, c_t, w - c_r, h - c_b)
        self.coords(self._id_tl, 0, 0)
        self.coords(self._id_tr, w - c_r, 0)
        self.coords(self._id_bl, 0, h - c_b)
        self.coords(self._id_br, w - c_r, h - c_b)

        # Faixas horizontais (esticadas sem blur em <0.1ms)
        if mid_w not in self._edge_cache_w:
            if len(self._edge_cache_w) > 32:
                self._edge_cache_w.clear()
            self._edge_cache_w[mid_w] = (
                ImageTk.PhotoImage(s["top_1px"].resize((mid_w, c_t), Image.Resampling.NEAREST), master=self),
                ImageTk.PhotoImage(s["bot_1px"].resize((mid_w, c_b), Image.Resampling.NEAREST), master=self),
            )
        top_img, bot_img = self._edge_cache_w[mid_w]
        self.coords(self._id_top, c_l, 0)
        self.itemconfig(self._id_top, image=top_img)
        self.coords(self._id_bot, c_l, h - c_b)
        self.itemconfig(self._id_bot, image=bot_img)

        # Faixas verticais (esticadas sem blur em <0.1ms)
        if mid_h not in self._edge_cache_h:
            if len(self._edge_cache_h) > 32:
                self._edge_cache_h.clear()
            self._edge_cache_h[mid_h] = (
                ImageTk.PhotoImage(s["left_1px"].resize((c_l, mid_h), Image.Resampling.NEAREST), master=self),
                ImageTk.PhotoImage(s["right_1px"].resize((c_r, mid_h), Image.Resampling.NEAREST), master=self),
            )
        left_img, right_img = self._edge_cache_h[mid_h]
        self.coords(self._id_left, 0, c_t)
        self.itemconfig(self._id_left, image=left_img)
        self.coords(self._id_right, w - c_r, c_t)
        self.itemconfig(self._id_right, image=right_img)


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


def _make_whatsapp_icon(size=(15, 15), color=(22, 163, 74, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = int(w * 0.08)
    d.ellipse([pad, pad, w - pad, h - pad], fill=color)
    lw = max(2, int(1.3 * scale))
    # Telefone estilizado branco dentro do círculo
    d.arc([int(w * 0.28), int(h * 0.28), int(w * 0.72), int(h * 0.72)], start=25, end=215, fill=(255, 255, 255, 255), width=lw)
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


def _hex_to_rgba(hex_c: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_c.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


# ─────────────────────────────────────────────────────────────────────────────
# Página Principal: Área Administrativa
# ─────────────────────────────────────────────────────────────────────────────

class AreaAdminPage(ctk.CTkFrame):
    """Área Administrativa em largura total, acionada pelo seletor acordeão da Sidebar."""

    _ID_ALIASES = {
        "admin_produtos":        "produtos",
        "admin_categorias":      "categorias",
        "admin_cupons":          "cupons",
        "admin_clientes":        "clientes",
        "admin_resumo_clientes": "resumo_clientes",
        "area_admin":            "produtos",
    }

    _TITLES = {
        "produtos":        "Cadastro de Produto",
        "categorias":      "Categoria de Produtos",
        "cupons":          "Cadastro Cupom de Desconto",
        "clientes":        "Cadastro de Clientes",
        "resumo_clientes": "Resumo do Cliente",
    }

    _CTA_LABELS = {
        "produtos":        "+ NOVO PRODUTO",
        "categorias":      "+ NOVA CATEGORIA",
        "cupons":          "+ NOVO CUPOM",
        "clientes":        "+ Novo Cliente",
        "resumo_clientes": "+ Registrar Pagamento",
    }

    def __init__(self, parent, navigate_callback=None, app=None, **kw):
        super().__init__(parent, fg_color=COLORS.get("bg_screen", "#F3F5F9"), corner_radius=0, **kw)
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
        self._hdr_hover = None  # "voltar" | "cta" | None
        self._hdr_hits = {}

        self._load_icons()
        self._build_ui()
        self.select_item("produtos")

    def _load_icons(self):
        self._ico_back = _make_chevron_icon((9, 14), color=(25, 118, 210, 255), master=self)
        self._ico_search = _make_search_icon((16, 16), master=self)
        self._ico_pencil = _make_pencil_icon((15, 15), master=self)
        self._ico_pencil_dark_pil = _make_pencil_icon((16, 16), color=(15, 26, 46, 255), return_pil=True)
        self._ico_trash = _make_trash_icon((14, 14), master=self)
        self._ico_sliders = _make_sliders_icon((17, 17), color=(51, 65, 85, 255), master=self)
        self._ico_sliders_active = _make_sliders_icon((17, 17), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_caret_down = _make_caret_icon("down", (12, 7), color=(100, 116, 139, 255), master=self)
        self._ico_caret_up = _make_caret_icon("up", (12, 7), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_check = _make_check_icon((13, 13), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_wpp = _make_whatsapp_icon((16, 16), master=self)

    def _build_ui(self):
        # ── Cabeçalho único em Canvas atômico (zero rastro/duplicação ao arrastar) ──
        self._hdr_canvas = tk.Canvas(self, bg=_C["bg"], height=59, bd=0, highlightthickness=0)
        self._hdr_canvas.pack(side="top", fill="x")
        self._hdr_canvas.bind("<Configure>", lambda e: self._render_header(e.width))
        self._hdr_canvas.bind("<Motion>", self._on_hdr_motion)
        self._hdr_canvas.bind("<Leave>", lambda _: self._set_hdr_hover(None))
        self._hdr_canvas.bind("<Button-1>", self._on_hdr_click)

        # Área dinâmica de conteúdo em largura total
        self._content_area = tk.Frame(self, bg=COLORS.get("bg_screen", "#F3F5F9"))
        self._content_area.pack(side="top", fill="both", expand=True)

    def _get_hdr_cta_img(self, text: str, hovered: bool):
        key = (text, hovered)
        if key not in self._hdr_cta_cache:
            font_tuple = _get_font(10.5, "bold")
            pil_font = _get_pil_font(font_tuple)
            d_m = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
            tb = d_m.textbbox((0, 0), text, font=pil_font)
            tw = max(0, tb[2] - tb[0])
            bw = max(148, tw + 36)
            bh = 38
            bg_hex = _C["primary_hover"] if hovered else _C["primary"]
            comp = _make_box_pil(bw, bh, 9, _hex_to_rgba(bg_hex))
            ImageDraw.Draw(comp).text(
                (bw / 2.0, bh / 2.0), text, font=pil_font, fill=(255, 255, 255, 255), anchor="mm"
            )
            self._hdr_cta_cache[key] = (ImageTk.PhotoImage(comp, master=self), bw, bh)
        return self._hdr_cta_cache[key]

    def _render_header(self, width: int | None = None):
        c = self._hdr_canvas
        w = int(width or c.winfo_width() or 1216)
        if w < 100:
            w = 1216
        c.delete("all")
        c.create_rectangle(0, 0, w, 58, fill=_C["bg"], outline="")

        voltar_w = 148
        if self._hdr_hover == "voltar":
            c.create_rectangle(0, 0, voltar_w, 58, fill="#F8FAFC", outline="")
        c.create_image(20, 29, image=self._ico_back, anchor="center")
        img_voltar = _make_text_img("VOLTAR", _get_font(10.5, "semibold"), _C["text"], bg_hex=None, master=c)
        img_esc = _make_text_img("(SHIFT + ESC)", _get_font(8.5), _C["muted"], bg_hex=None, master=c)
        c.create_image(36, 21, image=img_voltar, anchor="w")
        c.create_image(36, 39, image=img_esc, anchor="w")

        c.create_line(voltar_w, 12, voltar_w, 46, fill=_C["divider"], width=1)

        title = self._TITLES.get(self._active_item, "Área Administrativa")
        img_title = _make_text_img(title, _get_font(14.5, "bold"), _C["primary"], bg_hex=_C["bg"], master=c)
        c.create_image(voltar_w + 20, 29, image=img_title, anchor="w")
        self._hdr_text_refs = (img_voltar, img_esc, img_title)

        cta_txt = self._CTA_LABELS.get(self._active_item, "+ NOVO")
        cta_img, bw, bh = self._get_hdr_cta_img(cta_txt, self._hdr_hover == "cta")
        bx = max(voltar_w + 180, w - 20 - bw)
        by = (58 - bh) // 2
        c.create_image(bx, by, image=cta_img, anchor="nw")

        c.create_line(0, 58, w, 58, fill=_C["divider"], width=1)
        self._hdr_hits = {
            "voltar": (0, 0, voltar_w, 58),
            "cta": (bx, by, bx + bw, by + bh),
        }

    def _set_hdr_hover(self, target):
        if target == self._hdr_hover:
            return
        self._hdr_hover = target
        self._hdr_canvas.configure(cursor="hand2" if target else "")
        self._render_header()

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
        self._render_header()
        self._search_term = ""
        self._render_active_content()

    def refresh_data(self):
        """Recarrega a listagem ativa ao reentrar na Área Administrativa."""
        self._render_active_content()

    def force_immediate_responsive_layout(self, w: int = None, h: int = None, fast_only: bool = False):
        """Sincroniza imediatamente o cabeçalho e os cards durante resize e maximização."""
        try:
            if w and w > 120:
                self._render_header(w)
            self.update_idletasks()
        except Exception:
            pass

    def set_return_to(self, page_id: str):
        self._return_to = page_id or "home"

    def _on_voltar(self):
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
                            page._refresh_products_grid()
        except Exception:
            pass

    def _render_active_content(self):
        self._resumo_view = None
        for ch in self._content_area.winfo_children():
            ch.destroy()

        if self._active_item == "clientes":
            self._render_clientes_master_detail()
            return
        if self._active_item == "resumo_clientes":
            from pages.resumo_clientes import ResumoClientesView
            self._resumo_view = ResumoClientesView(self._content_area, admin_page=self, app=self._app)
            self._resumo_view.pack(fill="both", expand=True)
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
                on_del = None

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
    def _cli_base_status(cli: dict) -> str:
        explicit = str(cli.get("status") or "").strip()
        if explicit and explicit != "Inativo":
            return explicit
        cat = str(cli.get("categoria") or "").lower()
        nome = str(cli.get("nome") or "").lower()
        if any(k in cat or k in nome for k in ("vip", "recorrente", "atacado", "desconto")):
            return "Recorrente"
        if cli.get("id") in (2, 3, 4) or str(cli.get("telefone_celular") or "").strip():
            return "Frequente"
        return "Novo"

    @classmethod
    def _cli_status(cls, cli: dict, idx: int) -> tuple[str, str, str]:
        """Retorna (status, badge_bg, badge_fg) com paleta oficial #0B1B33 / #EAEFF8."""
        if not cli.get("ativo", True):
            return "Inativo", _C["danger_bg"], _C["danger"]
        st = cls._cli_base_status(cli)
        if st == "Recorrente":
            return st, _C["primary"], "#FFFFFF"
        if st == "Frequente":
            return st, _C["primary_hover"], "#FFFFFF"
        return "Novo", _C["group_active"], _C["primary"]

    def _get_avatar(self, initials: str):
        key = initials.upper()[:2]
        if key not in self._avatar_cache:
            self._avatar_cache[key] = _make_avatar_img(key, size=76, bg_rgba=_hex_to_rgba(_C["primary"]), master=self)
        return self._avatar_cache[key]

    def _render_clientes_master_detail(self):
        screen_bg = COLORS.get("bg_screen", "#F3F5F9")
        wrap = tk.Frame(self._content_area, bg=screen_bg)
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
        }

        def _render_detail(cli: dict | None, status_info: tuple[str, str, str] | None):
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

            # 1. Cabeçalho do Perfil (empacotar avatar e botão à direita ANTES do meta_box para evitar corte!)
            prof_hdr = tk.Frame(right_card, bg="#FFFFFF")
            prof_hdr.pack(side="top", fill="x", padx=32, pady=(28, 24))

            tk.Label(prof_hdr, image=self._get_avatar(self._cli_initials(nome)), bg="#FFFFFF", bd=0).pack(side="left", padx=(0, 20))

            # Botão Editar Cadastro (borda 4x BOX + lápis outline + Segoe UI Variable FreeType)
            _PillButton(
                prof_hdr,
                text="Editar Cadastro",
                font=_get_font(10.5, "semibold"),
                fg=_C["primary"],
                bg_hex="#FFFFFF",
                hover_hex=_C["hover"],
                parent_bg="#FFFFFF",
                border_hex="#B4C0D0",
                radius=9,
                height=40,
                padx=18,
                icon=self._ico_pencil_dark_pil,
                command=lambda c=cli: self._open_cliente_editor(c),
            ).pack(side="right", anchor="n", padx=(14, 0), pady=8)

            meta_box = tk.Frame(prof_hdr, bg="#FFFFFF")
            meta_box.pack(side="left", fill="x", expand=True)

            lbl_prof_nome = _CrispText(
                meta_box, text=nome, font=_get_font(16.5, "bold"),
                fg=_C["primary"], bg="#FFFFFF", wraplength=360,
            )
            lbl_prof_nome.pack(anchor="w")
            prof_hdr.bind(
                "<Configure>",
                lambda e, lbl=lbl_prof_nome: lbl.set_style(wraplength=max(240, ((e.width - 300) // 30) * 30)),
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

            _PillButton(
                meta_box,
                text=f"Cliente {st_label}" if is_ativo else "Cliente Desativado",
                font=_get_font(9.5, "semibold"),
                fg=_C["primary"] if is_ativo else _C["danger"],
                bg_hex=_C["group_active"] if is_ativo else _C["danger_bg"],
                hover_hex=_C["group_active"] if is_ativo else _C["danger_bg"],
                parent_bg="#FFFFFF",
                radius=13,
                height=26,
                padx=14,
                command=None,
            ).pack(anchor="w")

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
                empty_img = _make_text_img("Nenhum cliente encontrado.", _get_font(11), _C["muted"], bg_hex="#FFFFFF", master=cv)
                state["img_refs"].append(empty_img)
                cv.create_image(cw // 2, 56, image=empty_img, anchor="center")
                cv.configure(scrollregion=(0, 0, cw, 120))
                return

            f_nome = _get_font(11, "semibold")
            f_sub = _get_font(9.5)
            f_badge = _get_font(9, "semibold")
            pil_badge = _get_pil_font(f_badge)
            pil_nome = _get_pil_font(f_nome)
            d_m = ImageDraw.Draw(Image.new("RGBA", (4, 4)))

            row_h = 72
            pad_x = 12
            card_w = max(180, cw - pad_x - 8)
            y = 4

            for r_idx, (cli, st_info) in enumerate(filtered):
                is_sel = (r_idx == self._cli_selected_idx)
                is_hov = (r_idx == state["hover_idx"] and not is_sel)
                st_label, b_bg, b_fg = st_info
                row_bg = _C["group_active"] if is_sel else ("#F8FAFC" if is_hov else "#FFFFFF")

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

                # Badge completo (pílula + texto FreeType em 1 imagem sem ClearType fringe)
                tb_b = d_m.textbbox((0, 0), st_label, font=pil_badge)
                bw = int(max(44, (tb_b[2] - tb_b[0]) + 22))
                bh = 24
                bx = pad_x + card_w - 14 - bw
                by = y1 + 12
                bg_key = ("badge_full", st_label, bw, bh, b_bg, b_fg)
                b_img = state["box_cache"].get(bg_key)
                if b_img is None:
                    b_pil = _make_box_pil(bw, bh, 12, _hex_to_rgba(b_bg))
                    ImageDraw.Draw(b_pil).text((bw / 2.0, bh / 2.0), st_label, font=pil_badge, fill=_hex_to_rgba(b_fg), anchor="mm")
                    b_img = ImageTk.PhotoImage(b_pil, master=cv)
                    state["box_cache"][bg_key] = b_img
                state["img_refs"].append(b_img)
                cv.create_image(bx, by, image=b_img, anchor="nw")

                # Nome truncado dinamicamente conforme a largura disponível
                nome_raw = str(cli.get("nome") or "Sem nome").strip()
                max_nw = max(80, bx - (pad_x + 14) - 14)
                nome_txt = nome_raw
                if d_m.textlength(nome_txt, font=pil_nome) > max_nw:
                    while len(nome_txt) > 3 and d_m.textlength(nome_txt.rstrip() + "...", font=pil_nome) > max_nw:
                        nome_txt = nome_txt[:-1]
                    nome_txt = nome_txt.rstrip() + "..."

                nome_fg = _C["primary"] if cli.get("ativo", True) else _C["muted"]
                img_nome = _make_text_img(nome_txt, f_nome, nome_fg, bg_hex=row_bg, master=cv)
                state["img_refs"].append(img_nome)
                cv.create_image(pad_x + 14, y1 + 22, image=img_nome, anchor="w")

                phone = self._cli_phone(cli) or "Sem telefone"
                loc = self._cli_location(cli) or str(cli.get("categoria") or "Padrão")
                img_sub = _make_text_img(f"{phone}   {loc}", f_sub, _C["muted"], bg_hex=row_bg, master=cv)
                state["img_refs"].append(img_sub)
                cv.create_image(pad_x + 14, y1 + 45, image=img_sub, anchor="w")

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

            filtered = []
            for idx, cli in enumerate(all_cls):
                is_ativo = bool(cli.get("ativo", True))
                if status_flt == "Ativos" and not is_ativo:
                    continue
                if status_flt == "Desativados" and is_ativo:
                    continue

                st_info = self._cli_status(cli, idx)
                base_st = self._cli_base_status(cli)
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
                filtered.append((cli, st_info))

            if self._cli_sort == "nome_asc":
                filtered.sort(key=lambda pair: str(pair[0].get("nome", "")).lower())

            state["filtered"] = filtered
            if not filtered:
                _draw_list_canvas()
                _render_detail(None, None)
                return

            if self._cli_selected_id is not None:
                for pos, (c_item, _) in enumerate(filtered):
                    if c_item.get("id") == self._cli_selected_id:
                        self._cli_selected_idx = pos
                        break
                self._cli_selected_id = None

            if self._cli_selected_idx >= len(filtered):
                self._cli_selected_idx = 0

            _draw_list_canvas()
            sel_cli, sel_st = filtered[self._cli_selected_idx]
            _render_detail(sel_cli, sel_st)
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

            top_search.update_idletasks()
            px = max(12, top_search.winfo_x() or 16)
            py = (top_search.winfo_y() + top_search.winfo_height() + 8) if top_search.winfo_height() > 10 else 64
            pw = max(340, top_search.winfo_width() or 380)

            sh_l, sh_r, sh_t, sh_b = 6, 6, 3, 9
            outer_w = pw + sh_l + sh_r
            panel_shell = tk.Canvas(left_card, width=outer_w, height=340, bg="#FFFFFF", bd=0, highlightthickness=0)
            self._cli_filter_panel = panel_shell

            panel = tk.Frame(panel_shell, bg="#FFFFFF", bd=0, highlightthickness=0)
            panel_win = panel_shell.create_window(sh_l + 2, sh_t + 6, window=panel, anchor="nw", width=pw - 4)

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
                txt_img = _make_text_img(
                    draft["loc"],
                    _get_font(10, "semibold" if draft["loc"] != "Todos os bairros" else "normal"),
                    _C["primary"] if draft["loc"] != "Todos os bairros" else _C["text"],
                    bg_hex="#FFFFFF",
                    master=sel_cv,
                )
                sel_ref[0] = img
                sel_ref[1] = txt_img
                sel_cv.create_image(0, 0, image=img, anchor="nw")
                sel_cv.create_image(14, 19, image=txt_img, anchor="w")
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
                left_card.update_idletasks()
                dd_w = max(240, sel_cv.winfo_width() or (pw - 34))
                sx = sel_cv.winfo_rootx() - left_card.winfo_rootx()
                sy = sel_cv.winfo_rooty() - left_card.winfo_rooty()

                d_sh_x, d_sh_t, d_sh_b = 5, 3, 8
                pad_v = 6
                row_h = 34
                max_list_h = min(190, len(loc_opts) * row_h)
                box_h = max_list_h + 2 * pad_v

                dd_shell = tk.Canvas(left_card, bg="#FFFFFF", bd=0, highlightthickness=0)
                self._cli_dropdown_panel = dd_shell
                dd_bg_img, d_outer_w, d_outer_h = _make_popover_box_img(
                    dd_w, box_h, radius=10, border_hex="#CBD5E1", border_px=1.25,
                    sh_x=d_sh_x, sh_t=d_sh_t, sh_b=d_sh_b, alpha=22, master=dd_shell,
                )
                dd_shell._bg_img = dd_bg_img
                dd_shell.configure(width=d_outer_w, height=d_outer_h)
                dd_shell.create_image(0, 0, image=dd_bg_img, anchor="nw")

                need_scroll = len(loc_opts) * row_h > max_list_h
                inner_w = dd_w - 4
                dd_body = tk.Frame(dd_shell, bg="#FFFFFF", bd=0, highlightthickness=0)
                dd_shell.create_window(d_sh_x + 2, d_sh_t + pad_v, window=dd_body, anchor="nw", width=inner_w, height=max_list_h)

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

                        t_img = _make_text_img(val, _get_font(10, wt), fg_c, bg_hex=None, master=rcv)
                        st["refs"].append(t_img)
                        rcv.create_image(15, row_h // 2, image=t_img, anchor="w")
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

                card_h = left_card.winfo_height() or 600
                dy = (sy + 42 - d_sh_t) if (sy + 42 + box_h <= card_h - 10) else max(8, sy - box_h - 4 - d_sh_t)
                dd_shell.place(x=sx - d_sh_x, y=dy, width=d_outer_w, height=d_outer_h)
                tk.Misc.lift(dd_shell)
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
            box_bg, outer_w2, outer_h = _make_popover_box_img(
                pw, box_h, radius=12, border_hex="#CBD5E1", border_px=1.25,
                sh_x=sh_l, sh_t=sh_t, sh_b=sh_b, alpha=24, master=panel_shell,
            )
            panel_shell.configure(width=outer_w2, height=outer_h)
            panel_shell.itemconfig(panel_win, width=pw - 4, height=panel_h)
            panel_shell._bg_img = box_bg  # manter referência viva no widget!
            bg_id = panel_shell.create_image(0, 0, image=box_bg, anchor="nw")
            panel_shell.tag_lower(bg_id)
            panel_shell.place(x=px - sh_l, y=py - sh_t, width=outer_w2, height=outer_h)
            tk.Misc.lift(panel_shell)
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

        ent.bind("<FocusIn>", _on_focus_in)
        ent.bind("<FocusOut>", _on_focus_out)
        sv.trace_add("write", _on_search_change)

        _refresh_list()

    # ── Ações CRUD e Modais ──────────────────────────────────────────────────

    def _on_new_clicked(self):
        iid = self._active_item
        if iid == "produtos":
            self._open_produto_modal(None)
        elif iid == "categorias":
            self._open_categoria_modal(None)
        elif iid == "cupons":
            self._open_cupom_modal(None)
        elif iid == "clientes":
            self._open_cliente_editor(None)
        elif iid == "resumo_clientes" and getattr(self, "_resumo_view", None) is not None:
            self._resumo_view.open_pagamento_modal(None)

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
        scrim.attributes("-topmost", True)
        _set_win32_owner(scrim, top)

        dlg = tk.Toplevel(top)
        dlg.overrideredirect(True)
        dlg.configure(bg="#FFFFFF")
        x = rx + (rw - width) // 2
        y = ry + (rh - height) // 2
        dlg.geometry(f"{width}x{height}+{x}+{y}")
        dlg.attributes("-topmost", True)
        _set_win32_owner(dlg, top)

        self._active_modal = dlg
        self._active_scrim = scrim
        scrim.bind("<Button-1>", lambda _: self.close_active_popups())

        border = tk.Frame(dlg, bg="#CBD5E1")
        border.pack(fill="both", expand=True)
        inner = tk.Frame(border, bg="#FFFFFF")
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        hdr = tk.Frame(inner, bg="#FFFFFF", height=46)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text=title, font=_get_font(12, "semibold"), fg=_C["primary"], bg="#FFFFFF", bd=0).pack(side="left", padx=18)
        btn_x = tk.Label(hdr, text="✕", font=_get_font(12), fg=_C["muted"], bg="#FFFFFF", cursor="hand2", padx=16)
        btn_x.pack(side="right", fill="y")
        btn_x.bind("<Button-1>", lambda _: self.close_active_popups())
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
        if hasattr(self, "_cli_filter_btn_sync"):
            try:
                self._cli_filter_btn_sync()
            except Exception:
                pass
        return closed
