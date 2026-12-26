"""
PDV - Ponto de Venda
Página: Início (Home) — Bento Grid moderno em tons suaves (#F7F5EE)
Com ícones outline nítidos, pills de atalho/cliente/vendedor, gradiente suave,
resize instantâneo (gradientes e máscaras cacheadas + reposicionamento por coords)
e efeito hover com pequeno salto vertical (-4px) + borda destacada + sombra.
"""

import os
import sys
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFilter, ImageTk

from config import COLORS
from data.sistema_config_db import (
    DEFAULT_FAVORITOS_COL1,
    DEFAULT_FAVORITOS_COL2,
    HOME_CARD_SPECS,
    load_sistema_config,
)
from components.ui_primitives import _get_font, _hex_to_rgba

_BG_SCREEN = "#F7F5EE"
_BRAND_NAVY = COLORS.get("primary", "#0B1B33")
_HOVER_BORDER_LIGHT = "#0B1B33"
_HOVER_BORDER_DARK = "#60A5FA"

# Caches PIL globais (independe de janela/tamanho, gerados apenas 1 vez)
_GRAD_64_CACHE: dict[tuple[str, str], Image.Image] = {}
_OUTER_MASK_CACHE: dict[int, tuple[int, Image.Image, Image.Image, Image.Image, Image.Image]] = {}
_BORDER_CORNER_CACHE: dict[tuple[int, str, float], tuple[int, Image.Image, Image.Image, Image.Image, Image.Image]] = {}
_CARD_ALPHA_CACHE: dict[tuple[int, int, int], Image.Image] = {}
_CARD_SURFACE_PIL_CACHE: dict[tuple, Image.Image] = {}
_HOVER_SHADOW_PIL_CACHE: dict[tuple, Image.Image] = {}
_ICON_BADGE_PIL_CACHE: dict[tuple, Image.Image] = {}
_PILL_PIL_CACHE: dict[tuple, Image.Image] = {}

# Paleta fiel à referência visual para cada módulo da Home
_CARD_THEMES: dict[str, dict] = {
    "Balcão": {
        "is_dark": True,
        "g0": "#1A3758",
        "g1": "#081729",
        "g0_h": "#20436B",
        "g1_h": "#0B1E36",
        "border": "#1F3F62",
        "hover_border": _HOVER_BORDER_DARK,
        "icon_box_bg": "#2B4869",
        "icon_box_bd": "#42648B",
        "icon_fg": "#FFFFFF",
        "title_fg": "#FFFFFF",
        "pill_bg": "#1B334F",
        "pill_bd": "#365579",
        "pill_fg": "#DCE6F2",
        "icon_kind": "cart",
    },
    "Cliente": {
        "is_dark": False,
        "g0": "#F5EFE1",
        "g1": "#EAE0CA",
        "g0_h": "#F8F3E8",
        "g1_h": "#EFE6D3",
        "border": "#DDD2BC",
        "hover_border": _HOVER_BORDER_LIGHT,
        "icon_box_bg": "#FFFFFF",
        "icon_box_bd": "#E2D9C8",
        "icon_fg": "#1E293B",
        "title_fg": "#0F172A",
        "pill_bg": "#FFFFFF",
        "pill_bd": "#DCD3C0",
        "pill_fg": "#1E293B",
        "icon_kind": "people",
    },
    "Vendedor": {
        "is_dark": False,
        "g0": "#EEF5F0",
        "g1": "#DFECE3",
        "g0_h": "#F3F8F4",
        "g1_h": "#E5F1E9",
        "border": "#CADCCF",
        "hover_border": _HOVER_BORDER_LIGHT,
        "icon_box_bg": "#FFFFFF",
        "icon_box_bd": "#D4E3D8",
        "icon_fg": "#1E293B",
        "title_fg": "#0F172A",
        "pill_bg": "#FFFFFF",
        "pill_bd": "#CFDFD4",
        "pill_fg": "#1E293B",
        "icon_kind": "person",
    },
    "Delivery": {
        "is_dark": False,
        "g0": "#EBF2F9",
        "g1": "#D9E7F4",
        "g0_h": "#F1F6FB",
        "g1_h": "#E0ECF8",
        "border": "#C5D7E9",
        "hover_border": _HOVER_BORDER_LIGHT,
        "icon_box_bg": "#FFFFFF",
        "icon_box_bd": "#CEDEEB",
        "icon_fg": "#1E293B",
        "title_fg": "#0F172A",
        "pill_bg": "#FFFFFF",
        "pill_bd": "#CBDCEB",
        "pill_fg": "#334155",
        "icon_kind": "delivery",
    },
    "Últimas Vendas": {
        "is_dark": False,
        "g0": "#F5EEE0",
        "g1": "#E7DCC6",
        "g0_h": "#F8F2E7",
        "g1_h": "#EDE3CF",
        "border": "#D9CEB7",
        "hover_border": _HOVER_BORDER_LIGHT,
        "icon_box_bg": "#FFFFFF",
        "icon_box_bd": "#E1D7C2",
        "icon_fg": "#1E293B",
        "title_fg": "#0F172A",
        "pill_bg": "#FFFFFF",
        "pill_bd": "#DDD3BE",
        "pill_fg": "#334155",
        "icon_kind": "cart",
    },
    "Pedidos Delivery": {
        "is_dark": False,
        "g0": "#F9ECE7",
        "g1": "#F2DED6",
        "g0_h": "#FBF1EE",
        "g1_h": "#F6E5DE",
        "border": "#E5C9BE",
        "hover_border": _HOVER_BORDER_LIGHT,
        "icon_box_bg": "#FFFFFF",
        "icon_box_bd": "#EAD2C8",
        "icon_fg": "#1E293B",
        "title_fg": "#0F172A",
        "pill_bg": "#FFFFFF",
        "pill_bd": "#E6CCC2",
        "pill_fg": "#334155",
        "icon_kind": "delivery_box",
    },
    "Sangria / Reforço": {
        "is_dark": False,
        "g0": "#EDF5EF",
        "g1": "#DFECE3",
        "g0_h": "#F2F8F4",
        "g1_h": "#E5F0E8",
        "border": "#C9DDD0",
        "hover_border": _HOVER_BORDER_LIGHT,
        "icon_box_bg": "#FFFFFF",
        "icon_box_bd": "#D3E3D8",
        "icon_fg": "#1E293B",
        "title_fg": "#0F172A",
        "pill_bg": "#FFFFFF",
        "pill_bd": "#CFE0D5",
        "pill_fg": "#334155",
        "icon_kind": "briefcase",
    },
    "Configurações": {
        "is_dark": False,
        "g0": "#F1EFE6",
        "g1": "#E4E0D3",
        "g0_h": "#F6F4ED",
        "g1_h": "#EAE6DA",
        "border": "#D4CFC2",
        "hover_border": _HOVER_BORDER_LIGHT,
        "icon_box_bg": "#FFFFFF",
        "icon_box_bd": "#DCD7CA",
        "icon_fg": "#1E293B",
        "title_fg": "#0F172A",
        "pill_bg": "#FFFFFF",
        "pill_bd": "#D7D2C5",
        "pill_fg": "#334155",
        "icon_kind": "gear",
    },
}


def _theme_for(name: str, fallback_bg: str = "#EEF2F6") -> dict:
    if name in _CARD_THEMES:
        return _CARD_THEMES[name]
    return {
        "is_dark": False,
        "g0": "#F4F6F9",
        "g1": "#E6ECF2",
        "g0_h": "#F8FAFC",
        "g1_h": "#ECF1F6",
        "border": "#CBD5E1",
        "hover_border": _HOVER_BORDER_LIGHT,
        "icon_box_bg": "#FFFFFF",
        "icon_box_bd": "#D8E0E8",
        "icon_fg": "#1E293B",
        "title_fg": "#0F172A",
        "pill_bg": "#FFFFFF",
        "pill_bd": "#CBD5E1",
        "pill_fg": "#334155",
        "icon_kind": "gear",
    }


def _asset_icon_pil(filename: str) -> Image.Image | None:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_dir = sys._MEIPASS
    else:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p = os.path.join(base_dir, "assets", "icons", filename)
    if os.path.exists(p):
        try:
            return Image.open(p).convert("RGBA")
        except Exception:
            pass
    return None


def _recolor_icon_pil(pil_im: Image.Image, target_size: tuple[int, int], color_hex: str) -> Image.Image:
    bbox = pil_im.getbbox()
    im = pil_im.crop(bbox) if bbox else pil_im.copy()
    max_w, max_h = target_size
    ratio = min(max_w / max(1, im.width), max_h / max(1, im.height))
    nw = max(1, int(round(im.width * ratio)))
    nh = max(1, int(round(im.height * ratio)))
    resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
    alpha = resized.split()[3]
    r, g, b, _ = _hex_to_rgba(color_hex)
    colored = Image.new("RGBA", (nw, nh), (r, g, b, 255))
    colored.putalpha(alpha)
    return colored


def _make_people_outline_pil(size: int, color_hex: str) -> Image.Image:
    """Ícone vetorial de duas pessoas em outline 4x LANCZOS para o card Cliente."""
    sc = 4
    S = size * sc
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = _hex_to_rgba(color_hex)
    w = max(2, int(round(1.65 * sc)))
    d.ellipse([0.22 * S, 0.22 * S, 0.48 * S, 0.48 * S], outline=col, width=w)
    d.arc([0.12 * S, 0.54 * S, 0.58 * S, 0.94 * S], start=195, end=345, fill=col, width=w)
    d.arc([0.52 * S, 0.24 * S, 0.72 * S, 0.46 * S], start=-85, end=85, fill=col, width=w)
    d.arc([0.58 * S, 0.55 * S, 0.88 * S, 0.90 * S], start=235, end=345, fill=col, width=w)
    return im.resize((size, size), Image.Resampling.LANCZOS)


def _make_briefcase_outline_pil(size: int, color_hex: str) -> Image.Image:
    """Ícone vetorial de maleta/caixa em outline 4x LANCZOS para Sangria / Reforço."""
    sc = 4
    S = size * sc
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = _hex_to_rgba(color_hex)
    w = max(2, int(round(1.6 * sc)))
    d.rounded_rectangle([0.36 * S, 0.16 * S, 0.64 * S, 0.34 * S], radius=2 * sc, outline=col, width=w)
    d.rounded_rectangle([0.14 * S, 0.28 * S, 0.86 * S, 0.80 * S], radius=3 * sc, fill=(0, 0, 0, 0), outline=col, width=w)
    d.line([(0.16 * S, 0.52 * S), (0.84 * S, 0.52 * S)], fill=col, width=w)
    d.line([(0.50 * S, 0.46 * S), (0.50 * S, 0.58 * S)], fill=col, width=w)
    return im.resize((size, size), Image.Resampling.LANCZOS)


def _build_icon_badge_photo(
    box_size: int,
    radius: int,
    box_bg: str,
    box_bd: str,
    icon_kind: str,
    icon_color: str,
    master,
) -> ImageTk.PhotoImage:
    """Renderiza a caixinha arredondada com ícone outline nítido com cache PIL global."""
    key = (int(box_size), int(radius), box_bg, box_bd, icon_kind, icon_color)
    badge = _ICON_BADGE_PIL_CACHE.get(key)
    if badge is None:
        sc = 4
        S = box_size * sc
        im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle(
            [0, 0, S - 1, S - 1],
            radius=radius * sc,
            fill=_hex_to_rgba(box_bg),
            outline=_hex_to_rgba(box_bd),
            width=max(2, int(round(1.1 * sc))),
        )
        badge = im.resize((box_size, box_size), Image.Resampling.LANCZOS)

        ico_px = max(14, int(round(box_size * 0.48)))
        file_map = {
            "cart": "balcao_default.png",
            "person": "clientes_default.png",
            "delivery": "delivery_default.png",
            "delivery_box": "pedidos_delivery_default.png",
            "gear": "config_default.png",
        }
        if icon_kind == "people":
            ico_im = _make_people_outline_pil(ico_px + 2, icon_color)
        elif icon_kind == "briefcase":
            ico_im = _make_briefcase_outline_pil(ico_px + 2, icon_color)
        else:
            raw = _asset_icon_pil(file_map.get(icon_kind, "balcao_default.png"))
            if raw is not None:
                ico_im = _recolor_icon_pil(raw, (ico_px, ico_px), icon_color)
            else:
                ico_im = _make_people_outline_pil(ico_px, icon_color)

        ox = (box_size - ico_im.width) // 2
        oy = (box_size - ico_im.height) // 2
        badge.alpha_composite(ico_im, (ox, oy))
        _ICON_BADGE_PIL_CACHE[key] = badge
    return ImageTk.PhotoImage(badge, master=master)


def _get_grad_64(g0_hex: str, g1_hex: str) -> Image.Image:
    key = (g0_hex, g1_hex)
    im = _GRAD_64_CACHE.get(key)
    if im is not None:
        return im
    r0, g0, b0, _ = _hex_to_rgba(g0_hex)
    r1, g1, b1, _ = _hex_to_rgba(g1_hex)
    # 2x2 bilinear equivale exatamente à interpolação linear 0.55*x + 0.45*y sem loop Python
    tl = (r0, g0, b0, 255)
    tr = (int(round(r0 + (r1 - r0) * 0.55)), int(round(g0 + (g1 - g0) * 0.55)), int(round(b0 + (b1 - b0) * 0.55)), 255)
    bl = (int(round(r0 + (r1 - r0) * 0.45)), int(round(g0 + (g1 - g0) * 0.45)), int(round(b0 + (b1 - b0) * 0.45)), 255)
    br = (r1, g1, b1, 255)
    tiny = Image.new("RGBA", (2, 2))
    tiny.putdata([tl, tr, bl, br])
    im = tiny.resize((64, 64), Image.Resampling.BILINEAR)
    _GRAD_64_CACHE[key] = im
    return im


def _get_outer_corner_masks(radius: int):
    rad = max(2, int(radius))
    cached = _OUTER_MASK_CACHE.get(rad)
    if cached is not None:
        return cached
    sc = 4
    cs = rad + 4
    dim = cs * 2
    m_hi = Image.new("L", (dim * sc, dim * sc), 0)
    ImageDraw.Draw(m_hi).rounded_rectangle([0, 0, dim * sc - 1, dim * sc - 1], radius=rad * sc, fill=255)
    m_lo = m_hi.resize((dim, dim), Image.Resampling.LANCZOS)
    res = (
        cs,
        m_lo.crop((0, 0, cs, cs)),
        m_lo.crop((dim - cs, 0, dim, cs)),
        m_lo.crop((0, dim - cs, cs, dim)),
        m_lo.crop((dim - cs, dim - cs, dim, dim)),
    )
    _OUTER_MASK_CACHE[rad] = res
    return res


def _get_border_corners(radius: int, border_hex: str, border_px: float):
    rad = max(2, int(radius))
    bpx = round(float(border_px), 1)
    key = (rad, border_hex, bpx)
    cached = _BORDER_CORNER_CACHE.get(key)
    if cached is not None:
        return cached
    sc = 4
    cs = rad + 4
    dim = cs * 2
    b_hi = Image.new("RGBA", (dim * sc, dim * sc), (0, 0, 0, 0))
    w_s = max(sc, int(round(bpx * sc)))
    ImageDraw.Draw(b_hi).rounded_rectangle(
        [0, 0, dim * sc - 1, dim * sc - 1],
        radius=rad * sc,
        outline=_hex_to_rgba(border_hex),
        width=w_s,
    )
    b_lo = b_hi.resize((dim, dim), Image.Resampling.LANCZOS)
    res = (
        cs,
        b_lo.crop((0, 0, cs, cs)),
        b_lo.crop((dim - cs, 0, dim, cs)),
        b_lo.crop((0, dim - cs, cs, dim)),
        b_lo.crop((dim - cs, dim - cs, dim, dim)),
    )
    _BORDER_CORNER_CACHE[key] = res
    return res


def _make_card_surface_photo(
    cw: int,
    ch: int,
    radius: int,
    g0_hex: str,
    g1_hex: str,
    border_hex: str,
    border_px: float,
    outer_bg: str,
    master,
) -> ImageTk.PhotoImage:
    """Renderiza superfície RGBA com cantos transparentes e cache PIL global (maximizar/restaurar instantâneo)."""
    w, h = max(24, int(cw)), max(24, int(ch))
    bpx_key = round(float(border_px), 1)
    s_key = (w, h, int(radius), g0_hex, g1_hex, border_hex, bpx_key)
    grad = _CARD_SURFACE_PIL_CACHE.get(s_key)
    if grad is None:
        if len(_CARD_SURFACE_PIL_CACHE) > 72:
            _CARD_SURFACE_PIL_CACHE.clear()
        grad = _get_grad_64(g0_hex, g1_hex).resize((w, h), Image.Resampling.BILINEAR)

        cs, mtl, mtr, mbl, mbr = _get_outer_corner_masks(radius)
        _, btl, btr, bbl, bbr = _get_border_corners(radius, border_hex, border_px)

        a_key = (w, h, int(radius))
        alpha = _CARD_ALPHA_CACHE.get(a_key)
        if alpha is None:
            if len(_CARD_ALPHA_CACHE) > 48:
                _CARD_ALPHA_CACHE.clear()
            alpha = Image.new("L", (w, h), 255)
            alpha.paste(mtl, (0, 0))
            alpha.paste(mtr, (w - cs, 0))
            alpha.paste(mbl, (0, h - cs))
            alpha.paste(mbr, (w - cs, h - cs))
            _CARD_ALPHA_CACHE[a_key] = alpha
        grad.putalpha(alpha)

        bw_px = max(1, int(round(border_px)))
        b_rgba = _hex_to_rgba(border_hex)
        d = ImageDraw.Draw(grad)
        d.rectangle([cs, 0, w - cs - 1, bw_px - 1], fill=b_rgba)
        d.rectangle([cs, h - bw_px, w - cs - 1, h - 1], fill=b_rgba)
        d.rectangle([0, cs, bw_px - 1, h - cs - 1], fill=b_rgba)
        d.rectangle([w - bw_px, cs, w - 1, h - cs - 1], fill=b_rgba)

        for box, bc in (
            ((0, 0, cs, cs), btl),
            ((w - cs, 0, w, cs), btr),
            ((0, h - cs, cs, h), bbl),
            ((w - cs, h - cs, w, h), bbr),
        ):
            patch = Image.alpha_composite(grad.crop(box), bc)
            grad.paste(patch, (box[0], box[1]))
        _CARD_SURFACE_PIL_CACHE[s_key] = grad

    return ImageTk.PhotoImage(grad, master=master)


def _make_hover_shadow_photo(cw: int, ch: int, pad_x: int, pad_top: int, pad_bot: int, radius: int, master) -> ImageTk.PhotoImage:
    """Sombra inferior suave com cache PIL global para hover sem lag no notebook."""
    w = max(24, int(cw)) + 2 * pad_x
    h = max(24, int(ch)) + pad_top + pad_bot
    key = (w, h, pad_x, pad_top, pad_bot, radius)
    sh = _HOVER_SHADOW_PIL_CACHE.get(key)
    if sh is None:
        if len(_HOVER_SHADOW_PIL_CACHE) > 24:
            _HOVER_SHADOW_PIL_CACHE.clear()
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(sh)
        d.rounded_rectangle(
            [pad_x + 1, pad_top + 2, w - pad_x - 1, h - pad_bot + 2],
            radius=radius,
            fill=(15, 23, 42, 42),
        )
        sh = sh.filter(ImageFilter.GaussianBlur(radius=3.2))
        _HOVER_SHADOW_PIL_CACHE[key] = sh
    return ImageTk.PhotoImage(sh, master=master)


def _make_pill_photo(w: int, h: int, bg_hex: str, bd_hex: str, master) -> ImageTk.PhotoImage:
    """Pílula arredondada 4x LANCZOS com cache PIL global."""
    iw, ih = max(12, int(w)), max(12, int(h))
    key = (iw, ih, bg_hex, bd_hex)
    pil_im = _PILL_PIL_CACHE.get(key)
    if pil_im is None:
        if len(_PILL_PIL_CACHE) > 96:
            _PILL_PIL_CACHE.clear()
        sc = 4
        W, H = iw * sc, ih * sc
        rad = H // 2 - 1
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle(
            [0, 0, W - 1, H - 1],
            radius=rad,
            fill=_hex_to_rgba(bg_hex),
            outline=_hex_to_rgba(bd_hex),
            width=max(2, sc),
        )
        pil_im = im.resize((iw, ih), Image.Resampling.LANCZOS)
        _PILL_PIL_CACHE[key] = pil_im
    return ImageTk.PhotoImage(pil_im, master=master)


class _BentoCardBase(tk.Canvas):
    """Base de card Bento em Canvas único com resize instantâneo e hover salto (-4px) + borda."""

    _PAD_X = 8
    _PAD_TOP = 6
    _PAD_BOT = 9
    _RADIUS = 13

    def __init__(
        self,
        parent,
        theme: dict,
        on_click=None,
        focus_on_click: bool = False,
        corner_radius: int = 13,
    ):
        super().__init__(parent, bg=_BG_SCREEN, bd=0, highlightthickness=0, cursor="hand2")
        self._theme = theme
        self._on_click = on_click
        self._focus_on_click = focus_on_click
        self._RADIUS = max(8, int(corner_radius))

        self._is_hovered = False
        self._cur_dy = 0
        self._target_dy = 0
        self._anim_job = None
        self._last_size = (0, 0)
        self._built = False

        self._surface_cache: dict[tuple, ImageTk.PhotoImage] = {}
        self._shadow_cache: dict[tuple, ImageTk.PhotoImage] = {}
        self._pill_cache: dict[tuple, ImageTk.PhotoImage] = {}
        self._icon_badge_img: ImageTk.PhotoImage | None = None
        self._cur_bg_photo: ImageTk.PhotoImage | None = None
        self._hq_bg_job = None

        self._shadow_id: int | None = None
        self._bg_id: int | None = None
        self._fast_bg_id: int | None = None

        self.bind("<Enter>", lambda _e: self._set_hovered(True))
        self.bind("<Leave>", lambda _e: self._set_hovered(False))
        self.bind("<Unmap>", lambda _e: self._reset_hover_instant())
        self.bind("<Destroy>", lambda _e: self._cancel_anim())
        self.bind("<Button-1>", self._handle_click)
        self.bind("<Configure>", self._on_configure)

    def _cancel_anim(self):
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        if self._hq_bg_job is not None:
            try:
                self.after_cancel(self._hq_bg_job)
            except Exception:
                pass
            self._hq_bg_job = None

    def _reset_hover_instant(self):
        self._cancel_anim()
        self._is_hovered = False
        self._target_dy = 0
        if self._cur_dy != 0:
            self.move("liftable", 0, -self._cur_dy)
            self._cur_dy = 0
        if self._shadow_id is not None:
            self.itemconfigure(self._shadow_id, state="hidden")
        if self._bg_id is not None and self._last_size[0] > 24:
            self._apply_bg_surface(False)

    def _get_surface_img(self, cw: int, ch: int, hovered: bool) -> ImageTk.PhotoImage:
        key = (cw, ch, hovered)
        im = self._surface_cache.get(key)
        if im is None:
            if len(self._surface_cache) > 64:
                self._surface_cache.clear()
            t = self._theme
            im = _make_card_surface_photo(
                cw, ch, self._RADIUS,
                t["g0_h"] if hovered else t["g0"],
                t["g1_h"] if hovered else t["g1"],
                t["hover_border"] if hovered else t["border"],
                2.0 if hovered else 1.0,
                _BG_SCREEN,
                master=self,
            )
            self._surface_cache[key] = im
        return im

    def _get_shadow_img(self, cw: int, ch: int) -> ImageTk.PhotoImage:
        key = (cw, ch)
        im = self._shadow_cache.get(key)
        if im is None:
            if len(self._shadow_cache) > 16:
                self._shadow_cache.clear()
            im = _make_hover_shadow_photo(cw, ch, self._PAD_X, self._PAD_TOP, self._PAD_BOT, self._RADIUS, master=self)
            self._shadow_cache[key] = im
        return im

    def _is_native_resizing(self) -> bool:
        try:
            return bool(getattr(self.winfo_toplevel(), "_in_native_resize", False))
        except Exception:
            return False

    def _upgrade_bg_hq(self):
        self._hq_bg_job = None
        if not self.winfo_exists():
            return
        if self._is_native_resizing():
            self._hq_bg_job = self.after(60, self._upgrade_bg_hq)
            return
        self._apply_bg_surface(self._is_hovered, force_hq=True)

    def _apply_bg_surface(self, hovered: bool, force_hq: bool = False):
        w, h = self._last_size
        cw = w - 2 * self._PAD_X
        ch = h - self._PAD_TOP - self._PAD_BOT
        if cw < 24 or ch < 24 or self._bg_id is None:
            return
        x0, y0 = self._PAD_X, self._PAD_TOP + self._cur_dy
        key = (cw, ch, hovered)
        cached_tk = self._surface_cache.get(key)
        if not force_hq and cached_tk is None and self._is_native_resizing():
            t = self._theme
            if self._fast_bg_id is None:
                self._fast_bg_id = self.create_rectangle(
                    x0, y0, x0 + cw, y0 + ch,
                    fill=t["g0_h"] if hovered else t["g0"],
                    outline=t["hover_border"] if hovered else t["border"],
                    width=1,
                )
                self.tag_lower(self._fast_bg_id, self._bg_id)
            else:
                self.coords(self._fast_bg_id, x0, y0, x0 + cw, y0 + ch)
                self.itemconfigure(
                    self._fast_bg_id,
                    fill=t["g0_h"] if hovered else t["g0"],
                    outline=t["hover_border"] if hovered else t["border"],
                    state="normal",
                )
            self.itemconfigure(self._bg_id, state="hidden")
            if self._hq_bg_job is not None:
                try:
                    self.after_cancel(self._hq_bg_job)
                except Exception:
                    pass
            self._hq_bg_job = self.after(60, self._upgrade_bg_hq)
            return

        if self._fast_bg_id is not None:
            self.itemconfigure(self._fast_bg_id, state="hidden")
        img = cached_tk if cached_tk is not None else self._get_surface_img(cw, ch, hovered)
        self._cur_bg_photo = img
        self.coords(self._bg_id, x0, y0)
        self.itemconfigure(self._bg_id, image=img, state="normal")

    def _set_hovered(self, hovered: bool):
        if self._is_hovered == hovered:
            return
        self._cancel_anim()
        self._is_hovered = hovered
        new_dy = -2 if hovered else 0
        diff = new_dy - self._cur_dy
        self._cur_dy = new_dy
        self._target_dy = new_dy
        if diff:
            self.move("liftable", 0, diff)
        self._apply_bg_surface(hovered)
        if self._shadow_id is not None and self._last_size[0] > 24:
            if hovered:
                cw = self._last_size[0] - 2 * self._PAD_X
                ch = self._last_size[1] - self._PAD_TOP - self._PAD_BOT
                self.itemconfigure(self._shadow_id, image=self._get_shadow_img(cw, ch), state="normal")
            else:
                self.itemconfigure(self._shadow_id, state="hidden")

    def _step_jump(self):
        self._cancel_anim()
        if not self.winfo_exists():
            return
        diff = self._target_dy - self._cur_dy
        if diff == 0:
            return
        step = -2 if diff <= -2 else (2 if diff >= 2 else diff)
        self.move("liftable", 0, step)
        self._cur_dy += step
        if self._cur_dy != self._target_dy:
            self._anim_job = self.after(14, self._step_jump)

    def _handle_click(self, _=None):
        if self._focus_on_click:
            try:
                top = self.winfo_toplevel()
                top.lift()
                top.focus_force()
            except Exception:
                pass
        if self._on_click:
            self._on_click()

    def _on_configure(self, event=None):
        w = int((event.width if event else 0) or self.winfo_width() or 0)
        h = int((event.height if event else 0) or self.winfo_height() or 0)
        if w <= 24 or h <= 24 or (w, h) == self._last_size:
            return
        self._last_size = (w, h)
        self._relayout()

    def _build_pill(self, text: str, font, bg_hex: str, bd_hex: str, fg_hex: str, pad_x: int = 12, ph: int = 24):
        tid = self.create_text(0, 0, text=text, font=font, fill=fg_hex, anchor="center", tags=("liftable",))
        bb = self.bbox(tid)
        tw = (bb[2] - bb[0]) if bb else len(text) * 7
        pw = max(32, tw + pad_x * 2)
        key = (pw, ph, bg_hex, bd_hex)
        pim = self._pill_cache.get(key)
        if pim is None:
            pim = _make_pill_photo(pw, ph, bg_hex, bd_hex, master=self)
            self._pill_cache[key] = pim
        pid = self.create_image(0, 0, image=pim, anchor="center", tags=("liftable",))
        self.tag_lower(pid, tid)
        return tid, pid, pw


class BigCard(_BentoCardBase):
    """Card grande vertical (Balcão, Cliente, Vendedor) no Bento Grid."""

    def __init__(
        self,
        parent,
        name: str = "Balcão",
        bg_color: str = "#0B1B33",
        icon_file: str = "",
        icon_size: tuple[int, int] = (52, 52),
        title: str = "",
        shortcut: str = "",
        subtitle: str = "",
        on_click=None,
        title_size: int = 16,
        shortcut_size: int = 10,
        corner_radius: int = 13,
        is_hero: bool = False,
        **kw,
    ):
        super().__init__(
            parent,
            theme=_theme_for(name, bg_color),
            on_click=on_click,
            focus_on_click=True,
            corner_radius=corner_radius,
        )
        self._title = title
        self._shortcut = shortcut
        self._subtitle = subtitle
        self._is_hero = is_hero
        self._items_init()

    def _items_init(self):
        self.delete("all")
        t = self._theme
        box_sz = 52 if self._is_hero else 44
        self._box_sz = box_sz
        self._icon_badge_img = _build_icon_badge_photo(
            box_sz, 12 if self._is_hero else 11,
            t["icon_box_bg"], t["icon_box_bd"], t["icon_kind"], t["icon_fg"], master=self,
        )
        self._shadow_id = self.create_image(0, 0, anchor="nw", state="hidden")
        self._bg_id = self.create_image(self._PAD_X, self._PAD_TOP, anchor="nw", tags=("liftable",))
        self._ico_id = self.create_image(0, 0, image=self._icon_badge_img, anchor="center", tags=("liftable",))

        title_pt = 16.5 if self._is_hero else 12.2
        self._title_id = self.create_text(
            0, 0, text=self._title, font=_get_font(title_pt, "bold"),
            fill=t["title_fg"], anchor="center", tags=("liftable",),
        )

        self._sc_id = None
        self._sc_pid = None
        sc_pt = 9.5 if self._is_hero else 9.2
        if self._shortcut:
            if self._is_hero:
                self._sc_id, self._sc_pid, _ = self._build_pill(
                    self._shortcut, _get_font(sc_pt, "semibold"),
                    t["pill_bg"], t["pill_bd"], t["pill_fg"], pad_x=10, ph=23,
                )
            else:
                self._sc_id = self.create_text(
                    0, 0, text=self._shortcut, font=_get_font(sc_pt, "semibold"),
                    fill="#334155", anchor="center", tags=("liftable",),
                )

        self._sub_id = None
        self._sub_pid = None
        if self._subtitle:
            self._sub_id, self._sub_pid, _ = self._build_pill(
                self._subtitle, _get_font(8.5, "bold"),
                t["pill_bg"], t["pill_bd"], t["pill_fg"], pad_x=14, ph=26,
            )
        self._built = True

    def set_shortcut(self, text: str):
        if text == self._shortcut:
            return
        self._shortcut = text
        self._items_init()
        if self._last_size[0] > 24:
            self._relayout()

    def set_subtitle(self, text: str):
        disp = (text or "").strip()
        if len(disp) > 40:
            disp = disp[:37].strip() + "..."
        if disp == self._subtitle:
            return
        self._subtitle = disp
        self._items_init()
        if self._last_size[0] > 24:
            self._relayout()

    def _relayout(self):
        w, h = self._last_size
        if w <= 24 or h <= 24:
            return
        cw = w - 2 * self._PAD_X
        ch = h - self._PAD_TOP - self._PAD_BOT
        x0, y0 = self._PAD_X, self._PAD_TOP
        cx = x0 + cw / 2.0

        self.coords(self._shadow_id, 0, 0)
        if self._is_hovered:
            self.itemconfigure(self._shadow_id, image=self._get_shadow_img(cw, ch), state="normal")
        self._apply_bg_surface(self._is_hovered)

        box_sz = self._box_sz
        gap_title = 14 if self._is_hero else 12
        gap_sc = 10 if self._is_hero else 5
        gap_sub = 11

        block_h = box_sz + gap_title + 22
        if self._shortcut:
            block_h += gap_sc + (24 if self._is_hero else 16)
        if self._subtitle:
            block_h += gap_sub + 26

        cur_y = y0 + (ch - block_h) / 2.0 + self._cur_dy
        self.coords(self._ico_id, cx, cur_y + box_sz / 2.0)
        cur_y += box_sz + gap_title

        self.coords(self._title_id, cx, cur_y + 11)
        cur_y += 22

        if self._sc_id is not None:
            cur_y += gap_sc
            if self._sc_pid is not None:
                self.coords(self._sc_pid, cx, cur_y + 12)
                self.coords(self._sc_id, cx, cur_y + 12)
                cur_y += 24
            else:
                self.coords(self._sc_id, cx, cur_y + 8)
                cur_y += 16

        if self._sub_id is not None:
            cur_y += gap_sub
            if self._sub_pid is not None:
                self.coords(self._sub_pid, cx, cur_y + 13)
            self.coords(self._sub_id, cx, cur_y + 13)


class SmallCard(_BentoCardBase):
    """Card horizontal da coluna direita no Bento Grid."""

    def __init__(
        self,
        parent,
        name: str = "Delivery",
        bg_color: str = "#EBF2F9",
        icon_file: str = "",
        icon_size: tuple[int, int] = (32, 32),
        title: str = "",
        shortcut: str = "",
        em_breve: bool = False,
        on_click=None,
        corner_radius: int = 12,
        **kw,
    ):
        super().__init__(
            parent,
            theme=_theme_for(name, bg_color),
            on_click=on_click,
            focus_on_click=False,
            corner_radius=corner_radius,
        )
        self._title = title
        self._shortcut = shortcut
        self._em_breve = em_breve
        self._items_init()

    def _items_init(self):
        self.delete("all")
        t = self._theme
        self._box_sz = 34
        self._icon_badge_img = _build_icon_badge_photo(
            34, 9, t["icon_box_bg"], t["icon_box_bd"], t["icon_kind"], t["icon_fg"], master=self,
        )
        self._shadow_id = self.create_image(0, 0, anchor="nw", state="hidden")
        self._bg_id = self.create_image(self._PAD_X, self._PAD_TOP, anchor="nw", tags=("liftable",))
        self._ico_id = self.create_image(0, 0, image=self._icon_badge_img, anchor="center", tags=("liftable",))
        self._title_id = self.create_text(
            0, 0, text=self._title, font=_get_font(9.8, "bold"),
            fill=t["title_fg"], anchor="w", tags=("liftable",),
        )
        bb = self.bbox(self._title_id)
        self._title_w = (bb[2] - bb[0]) if bb else len(self._title) * 8

        self._eb_id = None
        self._eb_pid = None
        self._eb_pw = 0
        if self._em_breve:
            self._eb_id, self._eb_pid, self._eb_pw = self._build_pill(
                "Em breve", _get_font(7.8, "semibold"),
                "#FFFFFF", t["pill_bd"], "#475569", pad_x=9, ph=20,
            )

        self._sc_id = None
        self._sc_pid = None
        self._sc_pw = 0
        if self._shortcut:
            self._sc_id, self._sc_pid, self._sc_pw = self._build_pill(
                self._shortcut, _get_font(8.8, "bold"),
                t["pill_bg"], t["pill_bd"], t["pill_fg"], pad_x=9, ph=24,
            )
        self._built = True

    def set_shortcut(self, text: str):
        if text == self._shortcut:
            return
        self._shortcut = text
        self._items_init()
        if self._last_size[0] > 24:
            self._relayout()

    def _relayout(self):
        w, h = self._last_size
        if w <= 24 or h <= 24:
            return
        cw = w - 2 * self._PAD_X
        ch = h - self._PAD_TOP - self._PAD_BOT
        x0, y0 = self._PAD_X, self._PAD_TOP
        cy = y0 + ch / 2.0 + self._cur_dy

        self.coords(self._shadow_id, 0, 0)
        if self._is_hovered:
            self.itemconfigure(self._shadow_id, image=self._get_shadow_img(cw, ch), state="normal")
        self._apply_bg_surface(self._is_hovered)

        ix = x0 + 20 + self._box_sz / 2.0
        self.coords(self._ico_id, ix, cy)

        tx = x0 + 20 + self._box_sz + 14
        self.coords(self._title_id, tx, cy)

        if self._eb_id is not None:
            ebx = tx + self._title_w + 10 + self._eb_pw / 2.0
            self.coords(self._eb_pid, ebx, cy)
            self.coords(self._eb_id, ebx, cy)

        if self._sc_id is not None:
            scx = x0 + cw - 20 - self._sc_pw / 2.0
            self.coords(self._sc_pid, scx, cy)
            self.coords(self._sc_id, scx, cy)


class HomePage(tk.Frame):
    """Tela inicial estilo Bento Grid em tons suaves mantendo sidebar e cabeçalho."""

    def __init__(self, parent, navigate_callback=None, **kw):
        super().__init__(parent, bg=_BG_SCREEN, bd=0, highlightthickness=0)
        self._nav = navigate_callback or (lambda _: None)
        self._cards = {}
        self._cliente_nome = "CONSUMIDOR FINAL - PADRÃO"
        self._vendedor_nome = "CONTA TESTE"
        self._cliente_cards = []
        self._vendedor_cards = []
        self.cliente_card = None
        self.vendedor_card = None
        self._build()
        try:
            from data.atalhos_db import register_listener
            register_listener(self.refresh_shortcuts)
            self.refresh_shortcuts()
        except Exception:
            pass

    def reload_layout(self):
        """Reconstrói os cards favoritos conforme as preferências em sistema_config.json."""
        for ch in self.winfo_children():
            try:
                ch.destroy()
            except Exception:
                pass
        self._cards = {}
        self._cliente_cards = []
        self._vendedor_cards = []
        self.cliente_card = None
        self.vendedor_card = None
        self._build()
        self.refresh_shortcuts()

    def _build_fav_column(self, col_idx: int, names: list[str], padx, pad_outer: int, gap: int, corner: int):
        col_frame = tk.Frame(self, bg=_BG_SCREEN, bd=0, highlightthickness=0)
        col_frame.grid(row=0, column=col_idx, sticky="nsew", padx=padx, pady=(pad_outer, pad_outer))
        col_frame.grid_columnconfigure(0, weight=1)
        count = len(names)
        for i, name in enumerate(names):
            col_frame.grid_rowconfigure(i, weight=1, uniform=f"fav_col_{col_idx}_rows")
            spec = HOME_CARD_SPECS[name]
            is_hero = (count == 1 and col_idx == 0)

            subtitle = ""
            if spec.get("is_cliente"):
                subtitle = self._cliente_nome
            elif spec.get("is_vendedor"):
                subtitle = self._vendedor_nome

            nav_id = spec["nav_id"]
            card = BigCard(
                col_frame,
                name=name,
                bg_color=spec["bg_color"],
                icon_file=spec["icon_file"],
                title=spec["title"],
                shortcut=spec["shortcut"],
                subtitle=subtitle,
                on_click=lambda pid=nav_id: self._nav(pid),
                corner_radius=corner,
                is_hero=is_hero,
            )
            top_p = 0 if i == 0 else gap // 2
            bot_p = 0 if i == count - 1 else gap // 2
            card.grid(row=i, column=0, sticky="nsew", pady=(top_p, bot_p))
            self._cards.setdefault(spec["action_id"], []).append(card)
            if spec.get("is_cliente"):
                self.cliente_card = card
                self._cliente_cards.append(card)
            if spec.get("is_vendedor"):
                self.vendedor_card = card
                self._vendedor_cards.append(card)

    def _build(self):
        PAD_OUTER = 10
        GAP = 2
        CORNER = 13

        cfg = load_sistema_config()
        if cfg.get("usar_nova_tela_inicial", True):
            col1_names = [x for x in cfg.get("favoritos_col1", DEFAULT_FAVORITOS_COL1) if x in HOME_CARD_SPECS]
            col2_names = [x for x in cfg.get("favoritos_col2", DEFAULT_FAVORITOS_COL2) if x in HOME_CARD_SPECS]
        else:
            col1_names = list(DEFAULT_FAVORITOS_COL1[:1])
            col2_names = [x for x in DEFAULT_FAVORITOS_COL2 if x]

        w0 = 40 if col1_names else 0
        w1 = 29 if col2_names else 0
        w2 = 100 - w0 - w1

        self.grid_columnconfigure(0, weight=w0, uniform="home_cols" if w0 else "")
        self.grid_columnconfigure(1, weight=w1, uniform="home_cols" if w1 else "")
        self.grid_columnconfigure(2, weight=w2, uniform="home_cols")
        self.grid_rowconfigure(0, weight=1)

        if col1_names:
            self._build_fav_column(0, col1_names, (PAD_OUTER, GAP // 2), PAD_OUTER, GAP, CORNER)

        if col2_names:
            left_px = PAD_OUTER if not col1_names else GAP // 2
            self._build_fav_column(1, col2_names, (left_px, GAP // 2), PAD_OUTER, GAP, CORNER)

        right = tk.Frame(self, bg=_BG_SCREEN, bd=0, highlightthickness=0)
        right_left_px = PAD_OUTER if (not col1_names and not col2_names) else GAP // 2
        right.grid(row=0, column=2, sticky="nsew", padx=(right_left_px, PAD_OUTER), pady=(PAD_OUTER, PAD_OUTER))
        right.grid_columnconfigure(0, weight=1)
        for i in range(5):
            right.grid_rowconfigure(i, weight=1, uniform="right_rows")

        right_specs = [
            ("Delivery", "DELIVERY", "(D)", "delivery", "delivery", True),
            ("Últimas Vendas", "ÚLTIMAS VENDAS", "(U)", "ultimas_vendas", "ultimas_vendas", False),
            ("Pedidos Delivery", "PEDIDOS DELIVERY", "(W)", "pedidos_delivery", "pedidos_delivery", True),
            ("Sangria / Reforço", "SANGRIA / REFORÇO", "(S)", "gaveta", "sangria_reforco", False),
            ("Configurações", "CONFIGURAÇÕES", "(Ç)", "config", "config", False),
        ]

        for i, (name, title, sc, page_id, action_id, em_breve) in enumerate(right_specs):
            card = SmallCard(
                right,
                name=name,
                title=title,
                shortcut=sc,
                em_breve=em_breve,
                on_click=lambda pid=page_id: self._nav(pid),
                corner_radius=12,
            )
            top_pad = 0 if i == 0 else GAP // 2
            bot_pad = 0 if i == 4 else GAP // 2
            card.grid(row=i, column=0, sticky="nsew", pady=(top_pad, bot_pad))
            self._cards.setdefault(action_id, []).append(card)

    def prewarm_cards(self, total_w: int, total_h: int):
        """Pré-renderiza superfícies exatas dos cards antes da navegação para Home."""
        try:
            w = max(800, int(total_w or 1216))
            h = max(480, int(total_h or 754))
            PAD_OUTER = 10
            GAP = 2
            cols_present = []
            col_children = {}
            for cards in self._cards.values():
                for cd in (cards if isinstance(cards, list) else [cards]):
                    try:
                        par = cd.master
                        p_col = int((par.grid_info() if par is not self else {}).get("column", 2))
                        col_children.setdefault(p_col, []).append(cd)
                        if p_col not in cols_present:
                            cols_present.append(p_col)
                    except Exception:
                        pass

            # Calcula larguras alinhadas ao grid uniform="home_cols"
            w0_p = 40 if 0 in col_children else 0
            w1_p = 29 if 1 in col_children else 0
            w2_p = 100 - w0_p - w1_p
            base_u = w / 100.0
            c0_raw = int(round(base_u * w0_p))
            c1_raw = int(round(base_u * w1_p))
            c2_raw = w - c0_raw - c1_raw
            pad_map = {
                0: (PAD_OUTER + GAP // 2, 2 * PAD_OUTER),
                1: ((PAD_OUTER if not w0_p else GAP // 2) + GAP // 2, 2 * PAD_OUTER),
                2: ((PAD_OUTER if (not w0_p and not w1_p) else GAP // 2) + PAD_OUTER, 2 * PAD_OUTER),
            }
            raw_map = {0: c0_raw, 1: c1_raw, 2: c2_raw}

            for c_idx, cd_list in col_children.items():
                px_sum, py_sum = pad_map.get(c_idx, (PAD_OUTER * 2, PAD_OUTER * 2))
                col_w = max(80, raw_map[c_idx] - px_sum)
                n_rows = max(1, len(cd_list))
                avail_h = max(80, h - py_sum)
                gap_tot = max(0, (n_rows - 1) * GAP)
                row_h = max(40, int((avail_h - gap_tot) / n_rows))
                for cd in cd_list:
                    cw = max(24, col_w - 2 * cd._PAD_X)
                    ch = max(24, row_h - cd._PAD_TOP - cd._PAD_BOT)
                    cd._get_surface_img(cw, ch, False)
        except Exception:
            pass

    def refresh_shortcuts(self):
        """Atualiza dinamicamente as etiquetas de atalho em todos os cards da Home."""
        try:
            from data.atalhos_db import get_shortcut_display
            for action_id, card_list in self._cards.items():
                disp = get_shortcut_display(action_id)
                items = card_list if isinstance(card_list, list) else [card_list]
                for card in items:
                    if hasattr(card, "set_shortcut"):
                        card.set_shortcut(disp)
        except Exception:
            pass

    def set_cliente(self, nome: str):
        """Atualiza o nome do cliente exibido no card da tela inicial."""
        self._cliente_nome = (nome or "CONSUMIDOR FINAL - PADRÃO").upper()
        for card in getattr(self, "_cliente_cards", []):
            if card.winfo_exists():
                card.set_subtitle(self._cliente_nome)

    def set_vendedor(self, nome: str):
        """Atualiza o nome do vendedor exibido no card da tela inicial."""
        self._vendedor_nome = (nome or "CONTA TESTE").upper()
        for card in getattr(self, "_vendedor_cards", []):
            if card.winfo_exists():
                card.set_subtitle(self._vendedor_nome)

    def force_immediate_responsive_layout(self, w: int | None = None, h: int | None = None, fast_only: bool = False):
        """Sincroniza superfícies e geometria dos cards da Home imediatamente em maximizar/restaurar."""
        try:
            tw = int(w or self.winfo_width() or 0)
            th = int(h or self.winfo_height() or 0)
            if not fast_only and tw >= 320 and th >= 240:
                self.prewarm_cards(tw, th)
                for cards in self._cards.values():
                    for cd in (cards if isinstance(cards, list) else [cards]):
                        if cd.winfo_exists() and cd._last_size[0] > 24:
                            cd._apply_bg_surface(cd._is_hovered, force_hq=True)
            self.update_idletasks()
        except Exception:
            pass
