"""
PDV - Ponto de Venda
Página: Balcão (Frente de Caixa) — Layout 100% fiel à referência ConnectPlug:
- Sub-cabeçalho superior:
  * < VOLTAR (SHIFT + ESC)
  * 👤 CONSUMIDOR FINAL - PADRÃO (clique abre seleção de cliente)
  * 👤 CONTA TESTE (clique abre seleção de vendedor)
  * Ícone de menu/opções ☰
- Barra de busca e código de barras:
  * Campo de busca com lupa azul
  * Campo 'Cód. de barras'
  * Botões de ação: Menu (≡), Carrinho (🛒), Lixeira vermelha (🗑️), Configurações (⚙️)
- Coluna esquerda:
  * Lista vertical de categorias (Todos os produtos, PIZZARIA, FLORICULTURA, etc.)
  * Categoria ativa em azul sólido com texto branco (#1E88E5)
- Centro superior:
  * Tabela de itens da venda (PRODUTO, QNT., VALOR UNIT., DESCONTO, VALOR TOTAL)
  * Botão vermelho de menos (-) para reduzir ou remover
  * Lápis azul para editar quantidade/desconto posicionado junto ao nome
  * Linhas alternadas em cinza claro e branco
- Direita superior:
  * CPF na nota (F6) / CNPJ ⇄
  * Resumo da venda: Produtos (Qtd), Desconto, Total
  * Botão verde de PAGAMENTO (F2) ocupando toda a largura na base
- Centro inferior:
  * Grid de cards de produtos da categoria selecionada (12 - Bolo fatia, 11 - Bolo Morango, etc.)
  * Card em destaque com fundo cinza escuro (#616161) e texto branco
  * Cards brancos com borda sutil e preço
  * Ícone de filtro centralizado abaixo dos cards
"""

import os
import sys
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk, ImageFilter

from data.produtos_db import (
    get_categorias, get_all_produtos, get_produtos_by_categoria,
    find_produto_by_barcode, search_produtos, get_produto_preco_para_cliente,
)
from data.clientes_db import get_all_clientes, get_cliente_by_id
from data.vendedores_db import get_active_vendedor
from data.atalhos_db import get_shortcut_display
from data.cupons_db import (
    get_all_cupons,
    cupom_matches_cliente,
    cupom_applies_to_product,
    cupom_is_per_unit,
    get_best_auto_discount_for_product,
    sync_cupons_usage_from_vendas,
)
from data.vendas_db import add_venda, add_orcamento, update_orcamento, delete_orcamento
from components.page_header import HEADER_STYLE, get_header_font, StandardBackButton
from pages.area_admin import _hex_to_rgba, _make_box_img, _ThinScrollbar
from pages.cadastro_produtos import _LayeredPopupShadow, _clip_popup_rounded
from components.ui_primitives import present_rounded_popup, scroll_canvas_wheel


def _get_font(size, weight="normal"):
    """Retorna a fonte oficial do sistema com fallback."""
    if isinstance(size, float):
        # Tkinter não aceita float para tamanho de fonte.
        # Um número negativo no Tkinter define o tamanho exato em pixels:
        # 10.5 pt * 96/72 dpi = 14 px
        size = -int(round(size * 96 / 72))
    try:
        families = set(tk.font.families())
        for f in ("Roboto", "Segoe UI", "Inter", "Montserrat"):
            if f in families:
                return (f, size, weight) if weight != "normal" else (f, size)
    except Exception:
        pass
    return ("Roboto", size, weight) if weight != "normal" else ("Roboto", size)


def _set_win32_owner(child_window, parent_window):
    """Define parent_window como proprietaria Win32 de child_window para garantir ordem correta."""
    try:
        if sys.platform != "win32":
            return
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        def _get_hwnd(w):
            w.update_idletasks()
            hwnd = w.winfo_id()
            root_hwnd = u32.GetAncestor(hwnd, 2)  # GA_ROOT = 2
            if root_hwnd:
                return root_hwnd
            p = u32.GetParent(hwnd)
            while p:
                hwnd = p
                p = u32.GetParent(hwnd)
            return hwnd
        p_hwnd = _get_hwnd(parent_window)
        c_hwnd = _get_hwnd(child_window)
        if not p_hwnd or not c_hwnd:
            return
        GWLP_HWNDPARENT = -8
        set_long = getattr(u32, "SetWindowLongPtrW", u32.SetWindowLongW)
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_long.restype = ctypes.c_ssize_t
        set_long(c_hwnd, GWLP_HWNDPARENT, p_hwnd)
    except Exception:
        pass


import json

from config import get_data_dir

CFG_FILE = os.path.join(get_data_dir(), "caixa_config.json")

def _load_caixa_config():
    try:
        if os.path.exists(CFG_FILE):
            with open(CFG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {
        "esconder_categorias": False,
        "esconder_produtos":   False,
    }

def _save_caixa_config(cfg):
    try:
        os.makedirs(os.path.dirname(CFG_FILE), exist_ok=True)
        with open(CFG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

ICONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons")


def _format_qty(qtd, unidade: str = "Un", include_unit: bool = True) -> str:
    """Formata quantidade: 3 casas decimais para Kg; inteiro sem ',00' quando unidade for inteira."""
    try:
        q = float(qtd or 0.0)
    except (TypeError, ValueError):
        q = 0.0
    un = str(unidade or "Un").strip() or "Un"
    if un.lower() == "kg":
        num = f"{q:.3f}".replace(".", ",")
    elif abs(q - round(q)) < 1e-6:
        num = str(int(round(q)))
    else:
        num = f"{q:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{num} {un}" if include_unit else num


def _get_round_rect_pts(x1, y1, x2, y2, r=8):
    """Gera pontos vetoriais para retangulo com cantos arredondados suavizados nativo do Tkinter (0.001ms)."""
    r = max(2, min(r, (x2 - x1) // 2, (y2 - y1) // 2))
    return [
        x1 + r, y1,
        x1 + r, y1,
        x2 - r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1 + r,
        x1, y1
    ]


# Cache global de imagens de fundo arredondado dos cards de produtos
# Evita milhares de re-renderizações PIL idênticas durante o redimensionamento
_CARD_BG_CACHE = {}

def _get_card_bg_image(
    w: int,
    h: int,
    bg_rgb=(255, 255, 255, 255),
    canvas_rgb=(0, 0, 0, 0),
    radius: int = 10,
    pad_x: int = 12,
    pad_top: int = 8,
    pad_bot: int = 14,
    shadow_alpha: int = 18,
    blur_radius: float = 3.5,
    border_rgb=(221, 216, 206, 255),
    border_px: float = 1.0,
    master=None,
):
    """Gera card flutuante arredondado com borda sutil e sombra suave em 4x LANCZOS (em cache)."""
    if w < 12 or h < 12:
        return None
    qw = max(12, int(round(w / 2.0) * 2))
    qh = max(12, int(round(h / 2.0) * 2))
    key = ("float_card", qw, qh, bg_rgb, canvas_rgb, radius, pad_x, pad_top, pad_bot, shadow_alpha, blur_radius, border_rgb, border_px)
    if key in _CARD_BG_CACHE:
        return _CARD_BG_CACHE[key]
    try:
        cw = qw + 2 * pad_x
        ch = qh + pad_top + pad_bot
        im = Image.new("RGBA", (cw, ch), canvas_rgb)

        sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        d_sh = ImageDraw.Draw(sh)
        d_sh.rounded_rectangle(
            [pad_x, pad_top + 2, pad_x + qw, pad_top + 2 + qh],
            radius=radius,
            fill=(15, 23, 42, shadow_alpha),
        )
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(radius=blur_radius)))

        sc = 2
        body_hi = Image.new("RGBA", (qw * sc, qh * sc), (0, 0, 0, 0))
        d_b = ImageDraw.Draw(body_hi)
        bw = max(1, int(round(border_px * sc))) if border_rgb else 0
        d_b.rounded_rectangle(
            [0, 0, qw * sc - 1, qh * sc - 1],
            radius=radius * sc,
            fill=bg_rgb,
            outline=border_rgb if border_rgb else None,
            width=bw,
        )
        body = body_hi.resize((qw, qh), Image.Resampling.BILINEAR)
        im.alpha_composite(body, (pad_x, pad_top))

        photo = ImageTk.PhotoImage(im, master=master)
        _CARD_BG_CACHE[key] = photo
        return photo
    except Exception:
        return None


_CAIXA_PIL_CACHE: dict[tuple, Image.Image] = {}


def _load_icon(filename: str, fallback_func=None, size=None):
    """Carrega o ícone PNG oficial de assets/icons com cache PIL global."""
    key = ("raw", filename, tuple(size) if size else None)
    pil_im = _CAIXA_PIL_CACHE.get(key)
    if pil_im is None:
        path = os.path.join(ICONS_DIR, filename)
        if os.path.exists(path):
            try:
                im = Image.open(path).convert("RGBA")
                if size:
                    im = im.resize(size, Image.Resampling.BILINEAR)
                pil_im = im
            except Exception:
                pil_im = None
        if pil_im is None and fallback_func:
            pil_im = fallback_func(size or (20, 20))
        if pil_im is not None:
            _CAIXA_PIL_CACHE[key] = pil_im
    return ImageTk.PhotoImage(pil_im) if pil_im is not None else None


def _load_tinted_icon(filename: str, color=(97, 97, 97, 255), size=None, fallback_func=None):
    """Carrega um ícone PNG de assets/icons, aplica tintura e cacheia em memória."""
    key = ("tint", filename, tuple(color), tuple(size) if size else None)
    pil_im = _CAIXA_PIL_CACHE.get(key)
    if pil_im is None:
        path = os.path.join(ICONS_DIR, filename)
        if os.path.exists(path):
            try:
                im = Image.open(path).convert("RGBA")
                r, g, b, a = im.split()
                color_img = Image.new("RGBA", im.size, color)
                tinted = Image.composite(color_img, Image.new("RGBA", im.size, (0, 0, 0, 0)), a)
                if size:
                    tinted = tinted.resize(size, Image.Resampling.BILINEAR)
                pil_im = tinted
            except Exception:
                pil_im = None
        if pil_im is None and fallback_func:
            pil_im = fallback_func(size or (20, 20))
        if pil_im is not None:
            _CAIXA_PIL_CACHE[key] = pil_im
    return ImageTk.PhotoImage(pil_im) if pil_im is not None else None


def _load_person_icon(size=(18, 18), color=(97, 97, 97, 255)):
    """Carrega ou desenha o ícone de pessoa cinza (com cache PIL global)."""
    key = ("person_ico", tuple(size), tuple(color))
    pil_im = _CAIXA_PIL_CACHE.get(key)
    if pil_im is None:
        path = os.path.join(ICONS_DIR, "icon_person_solid.png")
        if os.path.exists(path):
            try:
                im = Image.open(path).convert("RGBA")
                _, _, _, a = im.split()
                color_img = Image.new("RGBA", im.size, color)
                tinted = Image.composite(color_img, Image.new("RGBA", im.size, (0, 0, 0, 0)), a)
                pil_im = tinted.resize(size, Image.Resampling.BILINEAR)
            except Exception:
                pil_im = None
        if pil_im is None:
            im = Image.new("RGBA", size, (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            w, h = size
            d.ellipse([w * 0.28, h * 0.08, w * 0.72, h * 0.52], fill=color)
            d.pieslice([w * 0.10, h * 0.52, w * 0.90, h * 1.12], 180, 360, fill=color)
            pil_im = im
        _CAIXA_PIL_CACHE[key] = pil_im
    return ImageTk.PhotoImage(pil_im)


def _load_minus_icon(size=(16, 16)):
    """Desenha o ícone vermelho circular de menos (-)."""
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w, h = size
    d.ellipse([1, 1, w - 2, h - 2], fill=(229, 57, 53, 255))
    d.line([(w * 0.25, h * 0.5), (w * 0.75, h * 0.5)], fill=(255, 255, 255, 255), width=2)
    return ImageTk.PhotoImage(im)


def _load_trash_icon(size=(18, 18)):
    """Desenha o ícone de lixeira vermelha."""
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (229, 57, 53, 255)
    w, h = size
    d.line([(w * 0.2, h * 0.28), (w * 0.8, h * 0.28)], fill=col, width=2)
    d.line([(w * 0.38, h * 0.18), (w * 0.62, h * 0.18)], fill=col, width=2)
    d.rectangle([w * 0.28, h * 0.32, w * 0.72, h * 0.85], outline=col, width=1)
    d.line([(w * 0.42, h * 0.42), (w * 0.42, h * 0.75)], fill=col, width=1)
    d.line([(w * 0.58, h * 0.42), (w * 0.58, h * 0.75)], fill=col, width=1)
    return ImageTk.PhotoImage(im)


def _draw_menu_edit_icon(size=(22, 18)):
    """Desenha ícone ≡ com pequeno lápis no canto inferior direito (referência ConnectPlug)."""
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (80, 80, 80, 255)
    w, h = size
    # 3 barras horizontais (≡), ocupando 65% da largura
    bar_w = int(w * 0.62)
    for y_rel in (0.22, 0.50, 0.78):
        y = int(h * y_rel)
        d.line([(0, y), (bar_w, y)], fill=col, width=2)
    # Pequeno lápis no canto inferior direito
    px0, py0 = int(w * 0.70), int(h * 0.55)
    px1, py1 = int(w * 0.96), int(h * 0.82)
    # corpo do lápis (diagonal)
    d.line([(px0, py0), (px1 - 3, py1 - 3)], fill=col, width=2)
    # pontinha inferior
    d.line([(px1 - 4, py1 - 1), (px1, py1)], fill=col, width=1)
    # topo do lápis (cabeça)
    d.line([(px0, py0), (px0 + 3, py0 - 3)], fill=col, width=2)
    return ImageTk.PhotoImage(im)


def _load_menu_bars_icon(size=(18, 18)):
    """Desenha o ícone de 3 barras horizontais (Menu) — usado na barra de busca."""
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (97, 97, 97, 255)
    w, h = size
    for y_rel in (0.28, 0.50, 0.72):
        y = int(h * y_rel)
        d.line([(w * 0.2, y), (w * 0.8, y)], fill=col, width=2)
    return ImageTk.PhotoImage(im)


def _fb_search(size=(18, 18)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (2, 136, 209, 255)
    d.ellipse([2, 2, 11, 11], outline=col, width=2)
    d.line([(9, 9), (15, 15)], fill=col, width=2)
    return im


def _fb_filter(size=(24, 16)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (158, 158, 158, 255)
    d.rounded_rectangle([0, 1, 24, 4], radius=1, fill=col)
    d.rounded_rectangle([4, 6, 20, 9], radius=1, fill=col)
    d.rounded_rectangle([8, 11, 16, 14], radius=1, fill=col)
    return im


def _fb_pencil(size=(11, 11)):
    path = os.path.join(ICONS_DIR, "icon_pencil_navy.png")
    if os.path.exists(path):
        try:
            im = Image.open(path).convert("RGBA")
            return im.resize(size, Image.Resampling.LANCZOS)
        except Exception:
            pass
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (11, 27, 51, 255)
    d.line([(2, size[1] - 3), (size[0] - 3, 2)], fill=col, width=2)
    return im


def _make_chevron_icon(size=(16, 16), direction="down", color=(158, 158, 158, 255), scale=4):
    """Cria ícone de chevron down ou up com anti-aliasing via PIL supersampling."""
    sw, sh = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Ponto central e margens
    mx, my = sw * 0.18, sh * 0.30
    cx = sw / 2
    tip_y = sh * 0.68 if direction == "down" else sh * 0.32
    left_y = sh * 0.32 if direction == "down" else sh * 0.68
    right_y = left_y
    pts = [
        (mx,       left_y),
        (cx,       tip_y),
        (sw - mx,  right_y),
    ]
    d.line(pts, fill=color, width=max(2, int(scale * 1.6)), joint="curve")
    im = im.resize(size, Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(im)


def _draw_card_empty_icon(size=(48, 34), scale=4):
    """Desenha ícone outline de cartão de crédito para estado vazio de pagamentos."""
    sw, sh = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (175, 175, 175, 255)
    w = int(scale * 1.5)
    r = scale * 3
    d.rounded_rectangle([w, w, sw - w - 1, sh - w - 1], radius=r, outline=col, width=w)
    stripe_y = int(sh * 0.32)
    d.line([(w, stripe_y), (sw - w - 1, stripe_y)], fill=col, width=int(scale * 2.8))
    d.rectangle([int(sw * 0.14), int(sh * 0.55), int(sw * 0.34), int(sh * 0.78)], fill=col)
    im = im.resize(size, Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(im)


def _draw_backspace_icon(size=(24, 18), scale=4):
    """Desenha ícone de backspace: tag branca sólida com X laranja no centro."""
    sw, sh = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Tag sólida branca
    col_white = (255, 255, 255, 255)
    tip_x  = int(sw * 0.05)
    mid_y  = int(sh * 0.50)
    split_x = int(sw * 0.35)
    r_x    = int(sw * 0.95)
    top_y  = int(sh * 0.10)
    bot_y  = int(sh * 0.90)
    pts = [
        (tip_x, mid_y),
        (split_x, top_y),
        (r_x, top_y),
        (r_x, bot_y),
        (split_x, bot_y),
    ]
    d.polygon(pts, fill=col_white)
    # X laranja sobreposto
    col_x = (255, 87, 34, 255)
    cx = int(sw * 0.62)
    cy = mid_y
    xr = int(scale * 2.6)
    wx = max(1, int(scale * 1.5))
    d.line([(cx - xr, cy - xr), (cx + xr, cy + xr)], fill=col_x, width=wx)
    d.line([(cx + xr, cy - xr), (cx - xr, cy + xr)], fill=col_x, width=wx)
    im = im.resize(size, Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(im)


def _create_floating_card_shadow_image(card_w, card_h, pad_x=5, pad_top=2, pad_bot=5, radius=2, alpha=36):
    """Cria imagem com sombra suave em todos os 4 lados (box-shadow) para o card flutuante."""
    cw = card_w + 2 * pad_x
    ch = card_h + pad_top + pad_bot
    im = Image.new("RGBA", (cw, ch), (255, 255, 255, 255))
    sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d_sh = ImageDraw.Draw(sh)
    # Sombra sutil deslocada 1px para baixo
    d_sh.rounded_rectangle(
        [pad_x, pad_top + 1, pad_x + card_w, pad_top + 1 + card_h],
        radius=radius,
        fill=(0, 0, 0, alpha)
    )
    blurred = sh.filter(ImageFilter.GaussianBlur(radius=2.5))
    im.alpha_composite(blurred)
    # Card branco no centro
    d_card = ImageDraw.Draw(im)
    d_card.rounded_rectangle(
        [pad_x, pad_top, pad_x + card_w, pad_top + card_h],
        radius=radius,
        fill=(255, 255, 255, 255)
    )
    return ImageTk.PhotoImage(im)


def _create_btn_shadow_image(btn_w=94, btn_h=62, shad_h=3, face_color="#9E9E9E", alpha=60):
    """Cria imagem com sombra suave 360° para os botões do teclado numérico."""
    cw = btn_w
    ch = btn_h + shad_h
    im = Image.new("RGBA", (cw, ch), (255, 255, 255, 255))
    sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d_sh = ImageDraw.Draw(sh)
    d_sh.rounded_rectangle([1, 1, cw - 2, btn_h + 1], radius=2, fill=(0, 0, 0, alpha))
    blurred = sh.filter(ImageFilter.GaussianBlur(radius=1.8))
    im.alpha_composite(blurred)
    d_c = ImageDraw.Draw(im)
    d_c.rounded_rectangle([1, 0, cw - 2, btn_h], radius=1, fill=face_color)
    return ImageTk.PhotoImage(im)


class PDVToolTip:
    """
    Tooltip flutuante com visual 100% fiel ao ConnectPlug:
    - Fundo cinza escuro (#717171)
    - Texto em branco com fonte Segoe UI 10 bold
    - Posicionado logo abaixo da barra com padding preciso
    - Não pisca ao mover o mouse entre filhos do botão
    - Some imediatamente ao clicar ou sair
    """

    def __init__(self, widgets, get_text, offset_y=7, delay_ms=150, align="center"):
        self.widgets = widgets if isinstance(widgets, (list, tuple, set)) else [widgets]
        self.get_text = get_text
        self.offset_y = offset_y
        self.delay_ms = delay_ms
        self.align = align
        self.tip_window = None
        self._show_job = None
        self._hide_job = None

        for w in self.widgets:
            w.bind("<Enter>", self._on_enter, add="+")
            w.bind("<Leave>", self._on_leave, add="+")
            w.bind("<Button-1>", self._on_click, add="+")
            w.bind("<Destroy>", lambda _: self.hide(), add="+")

    def _on_enter(self, event=None):
        if self._hide_job and self.widgets:
            try:
                self.widgets[0].after_cancel(self._hide_job)
            except Exception:
                pass
            self._hide_job = None

        if not self.tip_window and not self._show_job and self.widgets:
            self._show_job = self.widgets[0].after(self.delay_ms, self.show)

    def _on_leave(self, event=None):
        if self._show_job and self.widgets:
            try:
                self.widgets[0].after_cancel(self._show_job)
            except Exception:
                pass
            self._show_job = None

        if self.tip_window and self.widgets:
            # Debounce de 60ms para evitar piscar na transição de elementos filhos
            self._hide_job = self.widgets[0].after(60, self.hide)

    def _on_click(self, event=None):
        self.hide()

    def show(self):
        self._show_job = None
        if self.tip_window:
            return

        text = self.get_text() if callable(self.get_text) else self.get_text
        if not text or not self.widgets:
            return

        ref_w = self.widgets[0]
        try:
            if not ref_w.winfo_exists():
                return
            y = ref_w.winfo_rooty() + ref_w.winfo_height() + self.offset_y
        except Exception:
            return

        self.tip_window = tw = tk.Toplevel(ref_w)
        tw.wm_overrideredirect(True)
        try:
            tw.attributes("-topmost", True)
        except Exception:
            pass

        lbl = tk.Label(
            tw,
            text=text,
            font=_get_font(10, "bold"),
            fg="#FFFFFF",
            bg="#717171",
            padx=8,
            pady=4,
            bd=0,
        )
        lbl.pack()
        lbl.bind("<Button-1>", lambda _: self.hide())
        lbl.bind("<Enter>", self._on_enter)
        lbl.bind("<Leave>", self._on_leave)

        tw.update_idletasks()

        # Posicionamento horizontal (center, right ou left)
        try:
            tip_w = tw.winfo_width()
            if self.align == "right":
                # Alinha a borda direita do tooltip com a borda direita do widget
                x = ref_w.winfo_rootx() + ref_w.winfo_width() - tip_w
            elif self.align == "left":
                x = ref_w.winfo_rootx()
            else:  # "center"
                btn_center_x = ref_w.winfo_rootx() + (ref_w.winfo_width() // 2)
                x = int(btn_center_x - (tip_w // 2))

            screen_w = tw.winfo_screenwidth()
            # Garante que não ultrapasse a janela do app
            try:
                top = ref_w.winfo_toplevel()
                win_right_x = top.winfo_rootx() + top.winfo_width()
                if x + tip_w > win_right_x - 8:
                    x = win_right_x - tip_w - 8
                if x < top.winfo_rootx() + 8:
                    x = top.winfo_rootx() + 8
            except Exception:
                pass

            if x + tip_w > screen_w - 8:
                x = max(8, screen_w - tip_w - 8)
            if x < 8:
                x = 8
            tw.wm_geometry(f"+{x}+{y}")
        except Exception:
            pass

    def hide(self):
        if self._show_job and self.widgets:
            try:
                self.widgets[0].after_cancel(self._show_job)
            except Exception:
                pass
            self._show_job = None

        if self._hide_job and self.widgets:
            try:
                self.widgets[0].after_cancel(self._hide_job)
            except Exception:
                pass
            self._hide_job = None

        if self.tip_window:
            try:
                self.tip_window.destroy()
            except Exception:
                pass
            self.tip_window = None


# ─────────────────────────────────────────────────────────────────────────────
# Classe Principal da Página Balcão / Caixa
# ─────────────────────────────────────────────────────────────────────────────

class CaixaPage(tk.Frame):
    """
    Página do Balcão (Frente de Caixa) ConnectPlug.
    """

    def __init__(self, parent, navigate_callback=None, app=None, **kwargs):
        kwargs.pop("corner_radius", None)
        kwargs.pop("fg_color", None)
        super().__init__(parent, bg="#FFFFFF", bd=0, highlightthickness=0, **kwargs)
        self._nav = navigate_callback or (lambda _: None)
        self._app = app

        # Dados da venda
        self.cliente_nome = "CONSUMIDOR FINAL - PADRÃO"
        self.cliente_id = None
        self.cliente_categoria = ""
        self.vendedor_nome = "ADMINISTRADOR"
        self.cpf_nota = ""
        self.categoria_ativa = "Todos os produtos"

        if self._app and hasattr(self._app, "active_cliente") and self._app.active_cliente:
            self.cliente_nome = self._app.active_cliente.get("nome", self.cliente_nome)
            self.cliente_id = self._app.active_cliente.get("id")
            self.cliente_categoria = self._resolve_cliente_categoria(self.cliente_nome, self.cliente_id)
        if self._app and hasattr(self._app, "active_vendedor") and self._app.active_vendedor:
            self.vendedor_nome = self._app.active_vendedor.get("nome", self.vendedor_nome)

        # Carrinho inicia vazio pronto para lançar vendas
        self.cart_items = []

        self._pending_quantity = None
        self._editing_orcamento_codigo = None
        self._editing_orcamento_numero = None
        self._orcamento_edit_intent = False

        # Estado da tela de pagamento
        self._in_pagamento_view = False
        self._pagamentos_adicionados = []
        self._pagto_cents = 0
        self._active_forma = "Dinheiro"
        self._pagamento_container = None

        # Carrega os ícones visuais
        self._load_all_icons()

        # Carrega preferências do balcão
        self._caixa_cfg = _load_caixa_config()

        # Constrói o layout completo
        self._build_sub_header()
        self._build_search_barcode_bar()
        self._build_main_body()
        self._apply_caixa_config()

        # Atualiza totais e visual
        self._refresh_cart_table()
        self._refresh_products_grid()

        # Permite que a tela receba foco e redirecione digitação para o campo de busca (lupa)
        self.bind("<Key>", self.redirect_key_to_search)

        # Pré-constrói a tela de pagamento em idle para transição instantânea sem atrasar abertura
        self.after(650, self._prebuild_pagamento_view)

    def _create_modal_scrim(self, on_close=None):
        """Cria backdrop escurecido semi-transparente (scrim) sobre o PDV ao abrir qualquer modal."""
        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx()
        ry = root.winfo_rooty()
        rw = root.winfo_width()
        rh = root.winfo_height()
        scrim = tk.Toplevel(root)
        scrim.withdraw()
        scrim.overrideredirect(True)
        scrim.configure(bg="#000000")
        try:
            scrim.attributes("-alpha", 0.45)
        except Exception:
            pass
        scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
        scrim.transient(root)
        _set_win32_owner(scrim, root)
        # Fechar o modal ao clicar no scrim (backdrop).
        def _on_scrim_click(_=None):
            if callable(on_close):
                try:
                    on_close()
                except Exception:
                    pass

        scrim.bind("<Button-1>", _on_scrim_click)
        scrim.lift(root)
        return scrim

    def _raise_existing_popup(self, pop_attr: str, scrim_attr: str) -> bool:
        """Se o popup indicado já estiver aberto, traz scrim + popup à frente e retorna True."""
        pop = getattr(self, pop_attr, None)
        scrim = getattr(self, scrim_attr, None)
        try:
            if pop is not None and pop.winfo_exists():
                root = self.winfo_toplevel()
                if scrim is not None and scrim.winfo_exists():
                    scrim.lift(root)
                    pop.lift(scrim)
                else:
                    pop.lift(root)
                pop.focus_force()
                return True
        except Exception:
            pass
        setattr(self, pop_attr, None)
        if scrim is not None:
            try:
                if scrim.winfo_exists():
                    scrim.destroy()
            except Exception:
                pass
            setattr(self, scrim_attr, None)
        return False

    def _load_all_icons(self):
        self._ico_person = _load_person_icon((17, 17), color=(97, 97, 97, 255))
        self._ico_person_vendedor = _load_icon("icon_vendedor_person.png", None, None)
        self._ico_edit_note = _load_icon("icon_edit_note.png", None, None)
        self._ico_chevron = _load_icon("icon_blue_chevron.png", None, None)
        self._ico_search_blue = _load_icon("icon_search_blue.png", None, None)
        self._ico_barcode_bars = _load_icon("icon_barcode_bars.png", None, None)
        self._ico_cart_add = _load_icon("icon_cart_add.png", None, None)
        self._ico_trash_red = _load_icon("icon_trash_red.png", None, None)
        self._ico_gear_settings = _load_icon("icon_gear_settings.png", None, None)
        self._ico_search = self._ico_search_blue or _load_icon("modal_search.png", _fb_search, (18, 18))
        self._ico_pencil = _load_tinted_icon("icon_pencil_navy.png", color=(11, 27, 51, 255), size=(11, 11), fallback_func=_fb_pencil)
        self._pencil_icons = {
            "#EEEEEE": self._create_pencil_hover_pair("#EEEEEE"),
            "#FFFFFF": self._create_pencil_hover_pair("#FFFFFF"),
        }
        self._obs_chevron_icons = {
            ("#EEEEEE", "down"): self._create_obs_chevron_pair("#EEEEEE", "down"),
            ("#EEEEEE", "up"):   self._create_obs_chevron_pair("#EEEEEE", "up"),
            ("#FFFFFF", "down"): self._create_obs_chevron_pair("#FFFFFF", "down"),
            ("#FFFFFF", "up"):   self._create_obs_chevron_pair("#FFFFFF", "up"),
        }
        self._ico_filter = _load_icon("modal_filter.png", _fb_filter, (20, 14))
        self._ico_minus  = _load_icon("icon_minus_circle.png", _load_minus_icon, (14, 14))
        self._ico_row_trash = _load_tinted_icon("icon_trash_red.png", color=(220, 38, 38, 255), size=(13, 14)) or self._ico_minus
        self._ico_row_trash_hover = _load_tinted_icon("icon_trash_red.png", color=(153, 27, 27, 255), size=(13, 14)) or self._ico_row_trash
        self._ico_trash  = self._ico_trash_red or _load_trash_icon((18, 18))
        self._ico_menu   = self._ico_barcode_bars or _load_menu_bars_icon((18, 18))
        self._ico_cart   = self._ico_cart_add or _load_tinted_icon("icon_cart_solid.png", color=(97, 97, 97, 255), size=(17, 17))
        self._ico_gear   = self._ico_gear_settings or _load_tinted_icon("icon_gear_hd.png", color=(97, 97, 97, 255), size=(17, 17))
        self._ico_cart_hover  = _load_tinted_icon("icon_cart_add.png", color=(25, 118, 210, 255)) or _load_tinted_icon("icon_cart_solid.png", color=(25, 118, 210, 255), size=(17, 17))
        self._ico_trash_hover = _load_tinted_icon("icon_trash_red.png", color=(153, 27, 27, 255)) or self._ico_trash
        self._ico_gear_hover  = _load_tinted_icon("icon_gear_settings.png", color=(25, 118, 210, 255)) or _load_tinted_icon("icon_gear_hd.png", color=(25, 118, 210, 255), size=(17, 17))
        self._ico_note_hover  = _load_tinted_icon("icon_edit_note.png", color=(25, 118, 210, 255)) or _load_tinted_icon("icon_barcode_bars.png", color=(25, 118, 210, 255))

    def _create_pencil_hover_pair(self, bg_hex, size=(30, 30), pencil_size=(12, 12)):
        """Gera par de ícones com cache PIL global para não recalcular no carregamento."""
        key = ("pencil_pair", bg_hex, size, pencil_size)
        pair = _CAIXA_PIL_CACHE.get(key)
        if pair is None:
            path = os.path.join(ICONS_DIR, "icon_pencil_navy.png")
            if os.path.exists(path):
                try:
                    pencil_master = Image.open(path).convert("RGBA")
                except Exception:
                    pencil_master = _fb_pencil(pencil_size)
            else:
                pencil_master = _fb_pencil(pencil_size)

            pencil = pencil_master.resize(pencil_size, Image.Resampling.BILINEAR)
            px = (size[0] - pencil_size[0]) // 2
            py = (size[1] - pencil_size[1]) // 2

            im_norm = Image.new("RGBA", size, bg_hex + "FF")
            im_norm.alpha_composite(pencil, (px, py))

            scale = 2
            sw, sh = size[0] * scale, size[1] * scale
            box_im = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
            d = ImageDraw.Draw(box_im)
            pad = 2 * scale
            d.rounded_rectangle(
                [pad, pad, sw - 1 - pad, sh - 1 - pad],
                radius=8 * scale,
                fill=_hex_to_rgba("#EDF3FB"),
                outline=_hex_to_rgba("#C4D7ED"),
                width=max(2, int(round(1.0 * scale))),
            )
            box_smooth = box_im.resize(size, Image.Resampling.BILINEAR)

            im_hov = Image.new("RGBA", size, bg_hex + "FF")
            im_hov.alpha_composite(box_smooth, (0, 0))
            im_hov.alpha_composite(pencil, (px, py))
            pair = (im_norm, im_hov)
            _CAIXA_PIL_CACHE[key] = pair
        return ImageTk.PhotoImage(pair[0]), ImageTk.PhotoImage(pair[1])

    def _create_obs_chevron_pair(self, bg_hex, direction="down", size=(26, 26)):
        """Gera par de ícones com cache PIL global para botão circular de observações."""
        key = ("obs_chev_pair", bg_hex, direction, size)
        pair = _CAIXA_PIL_CACHE.get(key)
        if pair is None:
            scale = 2
            big = (size[0] * scale, size[1] * scale)
            cx, cy = big[0] / 2, big[1] / 2
            hw = 8.5
            hh = 5.0

            if direction == "down":
                pts = [(cx - hw, cy - hh), (cx, cy + hh), (cx + hw, cy - hh)]
            else:
                pts = [(cx - hw, cy + hh), (cx, cy - hh), (cx + hw, cy + hh)]

            w = max(2, int(scale * 1.5))
            r = w / 2

            def _render(circle_alpha, stroke_color):
                c_im = Image.new("RGBA", big, (0, 0, 0, 0))
                d = ImageDraw.Draw(c_im)
                if circle_alpha > 0:
                    d.ellipse([scale, scale, big[0] - scale - 1, big[1] - scale - 1], fill=(0, 0, 0, circle_alpha))
                d.line([(pts[0][0], pts[0][1]), (pts[1][0], pts[1][1])], fill=stroke_color, width=w)
                d.line([(pts[1][0], pts[1][1]), (pts[2][0], pts[2][1])], fill=stroke_color, width=w)
                for px, py in pts:
                    d.ellipse([px - r, py - r, px + r, py + r], fill=stroke_color)
                smooth = c_im.resize(size, Image.Resampling.BILINEAR)
                final_im = Image.new("RGBA", size, bg_hex + "FF")
                final_im.alpha_composite(smooth, (0, 0))
                return final_im

            pair = (_render(20, (97, 97, 97, 255)), _render(42, (33, 33, 33, 255)))
            _CAIXA_PIL_CACHE[key] = pair
        return ImageTk.PhotoImage(pair[0]), ImageTk.PhotoImage(pair[1])

    # ─────────────────────────────────────────────────────────────────────────
    # 1. Sub-Cabeçalho Superior (< VOLTAR | CLIENTE ... VENDEDOR [☰])
    # ─────────────────────────────────────────────────────────────────────────

    def _build_sub_header(self):
        # ── Barra superior padrão (#FFFFFF, 58px + divisor #E2E8F0) ──
        h_bg = HEADER_STYLE["bg"]
        bar = tk.Frame(self, bg=h_bg, height=HEADER_STYLE["height"], bd=0)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)

        # Borda inferior 1px padrão
        tk.Frame(self, bg=HEADER_STYLE["divider"], height=1).pack(side="top", fill="x")

        # ── LADO ESQUERDO ─────────────────────────────────────────────────────
        left_box = tk.Frame(bar, bg=h_bg)
        left_box.pack(side="left", fill="y")

        # < VOLTAR (SHIFT + ESC) — componente padrão do sistema
        self.btn_voltar = StandardBackButton(left_box, command=self._on_voltar)
        self.btn_voltar.pack(side="left", fill="y")

        # 👤 CONSUMIDOR FINAL - PADRÃO (somente exibição; alteração apenas na Home)
        self.btn_cliente = tk.Frame(left_box, bg=h_bg)
        self.btn_cliente.pack(side="left", fill="y", padx=(20, 0))

        ico_c = self._ico_person_vendedor or self._ico_person
        lbl_c_ico = tk.Label(self.btn_cliente, image=ico_c, bg=h_bg, bd=0)
        lbl_c_ico.pack(side="left", padx=(0, 10))

        self.lbl_cliente_nome = tk.Label(
            self.btn_cliente,
            text=self.cliente_nome,
            font=get_header_font(10, "semibold"),
            fg=HEADER_STYLE["voltar_fg"], bg=h_bg, bd=0,
        )
        self.lbl_cliente_nome.pack(side="left", padx=(0, 12))

        # Tooltip do cliente (exibe 'Cliente: Consumidor Final - Padrão')
        self._tip_cliente = PDVToolTip(
            (self.btn_cliente, lbl_c_ico, self.lbl_cliente_nome),
            lambda: f"Cliente: {self.cliente_nome.title()}",
            offset_y=7,
        )

        # ── LADO DIREITO ──────────────────────────────────────────────────────
        right_box = tk.Frame(bar, bg=h_bg)
        right_box.pack(side="right", fill="y", padx=(0, 16))

        # Ícone de bloco de notas com lápis (edit_note) no extremo direito — hover muda cor + salto
        ico_note = self._ico_edit_note or self._ico_menu
        note_wrap = tk.Frame(right_box, bg=h_bg, width=42, height=HEADER_STYLE["height"])
        note_wrap.pack(side="right", fill="y")
        note_wrap.pack_propagate(False)
        self.btn_menu_opt = tk.Label(
            note_wrap, image=ico_note,
            bg=h_bg, bd=0, cursor="hand2", padx=4,
        )
        self.btn_menu_opt.place(relx=0.5, rely=0.5, anchor="center", y=0)
        self._attach_icon_hover_jump(self.btn_menu_opt, ico_note, self._ico_note_hover or ico_note, self._on_menu_opt_click)

        # Tooltip para o ícone de observação da venda
        self._tip_menu_opt = PDVToolTip(
            self.btn_menu_opt,
            "Observa\u00e7\u00e3o da venda (F4)",
            offset_y=7,
            align="right",
        )

        # 👤 CONTA TESTE — ícone pessoa + nome (somente exibição; alteração apenas na Home)
        self.btn_vendedor = tk.Frame(right_box, bg=h_bg)
        self.btn_vendedor.pack(side="right", fill="y", padx=(0, 22))

        ico_v = self._ico_person_vendedor or self._ico_person
        lbl_v_ico = tk.Label(self.btn_vendedor, image=ico_v, bg=h_bg, bd=0)
        lbl_v_ico.pack(side="left", padx=(0, 6))

        self.lbl_vendedor_nome = tk.Label(
            self.btn_vendedor,
            text=self.vendedor_nome,
            font=get_header_font(10, "semibold"),
            fg=HEADER_STYLE["voltar_fg"], bg=h_bg, bd=0,
        )
        self.lbl_vendedor_nome.pack(side="left", padx=(0, 4))

        # Tooltip do vendedor (exibe 'Vendedor: Conta Teste')
        self._tip_vendedor = PDVToolTip(
            (self.btn_vendedor, lbl_v_ico, self.lbl_vendedor_nome),
            lambda: f"Vendedor: {self.vendedor_nome.title()}",
            offset_y=7,
        )

    def _attach_icon_hover_jump(self, lbl: tk.Label, norm_img, hov_img, cmd, hover_fg="#1976D2", jump_px: int = -3):
        """Aplica troca de cor do ícone e pequeno salto vertical no hover."""
        state = {"dy": 0, "target": 0, "job": None}

        def _cancel(_e=None):
            if state["job"] is not None:
                try:
                    lbl.after_cancel(state["job"])
                except Exception:
                    pass
                state["job"] = None

        def _step():
            _cancel()
            if not lbl.winfo_exists():
                return
            diff = state["target"] - state["dy"]
            if diff == 0:
                return
            state["dy"] += -1 if diff < 0 else 1
            lbl.place_configure(y=state["dy"])
            if state["dy"] != state["target"]:
                state["job"] = lbl.after(14, _step)

        def _on_enter(_e=None):
            lbl.configure(image=hov_img or norm_img, fg=hover_fg)
            if state["dy"] != jump_px:
                state["dy"] = jump_px
                state["target"] = jump_px
                lbl.place_configure(y=jump_px)

        def _on_leave(_e=None):
            lbl.configure(image=norm_img, fg="#0B1B33" if lbl.cget("text") else "#475569")
            if state["dy"] != 0:
                state["dy"] = 0
                state["target"] = 0
                lbl.place_configure(y=0)

        lbl.bind("<Button-1>", lambda _e: cmd())
        lbl.bind("<Enter>", _on_enter)
        lbl.bind("<Leave>", _on_leave)
        lbl.bind("<Destroy>", _cancel)
        lbl._jump_state = state

    # ─────────────────────────────────────────────────────────────────────────
    # 2. Barra de Busca e Código de Barras (Altura 54px)
    # ─────────────────────────────────────────────────────────────────────────
    _SEARCH_PH = "Buscar produto ou código..."

    def _build_search_barcode_bar(self):
        self._search_bar = tk.Frame(self, bg="#FFFFFF", height=54, bd=0)
        self._search_bar.pack(side="top", fill="x")
        self._search_bar.pack_propagate(False)
        bar = self._search_bar

        # Borda inferior 1px sutil
        self._search_bar_divider = tk.Frame(self, bg="#E2E8F0", height=1)
        self._search_bar_divider.pack(side="top", fill="x")

        pill_bg = "#FAF8F4"
        pill_bd = "#DCD7CE"
        pill_focus_bd = "#0B1B33"
        self._pill_cache = {}
        self._search_focused = False
        self._barcode_focused = False

        # ── 1. Botões de Ação no Extremo Direito: [🛒⁺] [🗑️] [⚙️] ────────────
        actions_box = tk.Frame(bar, bg="#FFFFFF", height=40)
        actions_box.pack(side="right", padx=(0, 14), pady=7)

        def _make_action_btn(col_parent, norm_img, hov_img, tip_text, cmd, align="center", hover_fg="#1976D2"):
            wrap = tk.Frame(col_parent, bg="#FFFFFF", width=38, height=40)
            wrap.pack(side="left", padx=(4, 0))
            wrap.pack_propagate(False)
            lbl = tk.Label(
                wrap, image=norm_img, text="", compound="left",
                font=_get_font(10.5, "bold"), fg="#475569", bg="#FFFFFF", bd=0, cursor="hand2",
            )
            lbl.place(relx=0.5, rely=0.5, anchor="center", y=0)
            self._attach_icon_hover_jump(lbl, norm_img, hov_img, cmd, hover_fg=hover_fg)
            tip = PDVToolTip(lbl, tip_text, offset_y=7, align=align)
            return wrap, lbl, tip

        self._cart_wrap, self.btn_cart, self._tip_cart = _make_action_btn(
            actions_box,
            self._ico_cart_add or self._ico_cart,
            self._ico_cart_hover,
            "Inserir Quantidade (F10)",
            self._on_cart_button_click,
            hover_fg="#1976D2",
        )
        _, self.btn_trash, self._tip_trash = _make_action_btn(
            actions_box,
            self._ico_trash_red or self._ico_trash,
            self._ico_trash_hover,
            "Abandonar venda (CTRL + DEL)",
            self._clear_cart_confirm,
            hover_fg="#991B1B",
        )
        _, self.btn_gear, self._tip_gear = _make_action_btn(
            actions_box,
            self._ico_gear_settings or self._ico_gear,
            self._ico_gear_hover,
            "Configura\u00e7\u00f5es do caixa (CTRL + SHIFT + Q)",
            self._on_config_balcao,
            align="right",
            hover_fg="#1976D2",
        )

        # ── 2. Campo Cód. de barras arredondado ───────────────────────────────
        self._barcode_cv = tk.Canvas(bar, width=210, height=38, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="xterm")
        self._barcode_cv.pack(side="right", padx=(0, 8), pady=8)

        def _redraw_barcode(_e=None):
            cw = int(self._barcode_cv.winfo_width() or 210)
            if cw < 60:
                return
            bcol = pill_focus_bd if self._barcode_focused else pill_bd
            bpx = 1.3 if self._barcode_focused else 1.0
            key = ("bc", cw, bcol)
            im = self._pill_cache.get(key)
            if im is None:
                im = _make_box_img(cw, 38, 11, _hex_to_rgba(pill_bg), _hex_to_rgba(bcol), bpx, master=self._barcode_cv)
                self._pill_cache[key] = im
            self._barcode_cv.delete("box")
            self._barcode_cv.create_image(0, 0, image=im, anchor="nw", tags=("box",))
            self._barcode_cv.tag_lower("box")

        self._barcode_cv.bind("<Configure>", _redraw_barcode)
        self._redraw_barcode_box = _redraw_barcode

        self._barcode_var = tk.StringVar()
        self._entry_barcode = tk.Entry(
            self._barcode_cv,
            textvariable=self._barcode_var,
            font=_get_font(10),
            fg="#7C8492",
            bg=pill_bg,
            bd=0,
            highlightthickness=0,
            insertbackground="#0B1B33",
        )
        self._entry_barcode.place(x=14, y=8, relwidth=1.0, width=-50, height=22)

        lbl_bars = tk.Label(self._barcode_cv, image=self._ico_barcode_bars or self._ico_menu, bg=pill_bg, bd=0, cursor="hand2")
        lbl_bars.place(relx=1.0, x=-12, rely=0.5, anchor="e")
        lbl_bars.bind("<Button-1>", lambda _: self._toggle_view_mode())
        self._barcode_cv.bind("<Button-1>", lambda _: self._entry_barcode.focus_set())

        self._entry_barcode.insert(0, "Cód. de barras")
        self._entry_barcode.xview_moveto(0)
        self._is_barcode_placeholder = True

        self._entry_barcode.bind("<FocusIn>", self._on_barcode_focus_in)
        self._entry_barcode.bind("<FocusOut>", self._on_barcode_focus_out)
        self._entry_barcode.bind("<Return>", lambda _: self._on_barcode_enter())

        # ── 3. Campo de Busca limpo à esquerda (sem card/borda em volta) ──────
        search_wrap = tk.Frame(bar, bg="#FFFFFF", cursor="xterm")
        search_wrap.pack(side="left", fill="both", expand=True, padx=(14, 16), pady=8)
        search_wrap.bind("<Button-1>", lambda _: self._entry_search.focus_set())

        lbl_lupa = tk.Label(search_wrap, image=self._ico_search_blue or self._ico_search, bg="#FFFFFF", bd=0, cursor="hand2")
        lbl_lupa.pack(side="left", padx=(2, 8))
        lbl_lupa.bind("<Button-1>", lambda _: self._on_lupa_click())

        self._search_var = tk.StringVar()
        self._entry_search = tk.Entry(
            search_wrap,
            textvariable=self._search_var,
            font=_get_font(10.5),
            fg="#7C8492",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground="#0B1B33",
        )
        self._entry_search.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self._entry_search.insert(0, self._SEARCH_PH)
        self._is_search_placeholder = True

        self._entry_search.bind("<FocusIn>", self._on_search_focus_in)
        self._entry_search.bind("<FocusOut>", self._on_search_focus_out)
        self._entry_search.bind("<Return>", lambda _: self._on_search_enter())
        self._entry_search.bind("<Escape>", self._on_search_escape)
        self._search_var.trace_add("write", lambda *_: self._filter_products_from_search())

    # ─────────────────────────────────────────────────────────────────────────
    # 3. Corpo Principal Dividido em Colunas
    # ─────────────────────────────────────────────────────────────────────────

    # Constantes de layout para place
    _CAT_W    = 261   # 260px cat + 1px divider
    _SUMMARY_W = 320  # largura inicial do painel de totais
    _TOP_H     = 318  # altura inicial da área carrinho/totais
    _PAGE_BG   = "#F6F4ED"
    _CARD_BD   = "#DDD8CE"

    @staticmethod
    def _make_top_card_corners(radius: int = 12, page_bg: str = "#F6F4ED", card_bg: str = "#FFFFFF", bd_hex: str = "#DDD8CE", master=None):
        """Gera os 4 cantos arredondados 12x12 em 2x BILINEAR com cache PIL para resize O(1) do card superior."""
        key = ("top_corners", radius, page_bg, card_bg, bd_hex)
        full = _CAIXA_PIL_CACHE.get(key)
        if full is None:
            sc = 2
            S = radius * sc * 2
            im = Image.new("RGBA", (S, S), _hex_to_rgba(page_bg))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle(
                [0, 0, S - 1, S - 1],
                radius=radius * sc,
                fill=_hex_to_rgba(card_bg),
                outline=_hex_to_rgba(bd_hex),
                width=max(2, int(1.25 * sc)),
            )
            full = im.resize((radius * 2, radius * 2), Image.Resampling.BILINEAR)
            _CAIXA_PIL_CACHE[key] = full
        r = radius
        return {
            "nw": ImageTk.PhotoImage(full.crop((0, 0, r, r)), master=master),
            "ne": ImageTk.PhotoImage(full.crop((r, 0, r * 2, r)), master=master),
            "sw": ImageTk.PhotoImage(full.crop((0, r, r, r * 2)), master=master),
            "se": ImageTk.PhotoImage(full.crop((r, r, r * 2, r * 2)), master=master),
        }

    def _build_main_body(self):
        # ── Container principal abaixo do sub-header ────────────────────────
        self._body_container = tk.Frame(self, bg=self._PAGE_BG)
        self._body_container.pack(fill="both", expand=True)

        # ── 3.1 Coluna Esquerda: Categorias ─────────────────────────────────
        self.cat_frame = tk.Frame(self._body_container, bg="#FFFFFF", width=self._CAT_W)
        self.cat_frame.place(x=0, y=0, width=self._CAT_W, relheight=1.0)
        self.cat_frame.pack_propagate(False)

        # Divisor vertical
        self.cat_divider = tk.Frame(self._body_container, bg=self._CARD_BD, width=1)
        self.cat_divider.place(x=self._CAT_W, y=0, width=1, relheight=1.0)

        self._build_categories_list()

        # ── 3.2 Área Direita (fundo creme #F6F4ED) ──────────────────────────
        self.right_panel = tk.Frame(self._body_container, bg=self._PAGE_BG)
        self.right_panel.place(
            x=self._CAT_W + 1, y=0,
            relwidth=1.0, width=-(self._CAT_W + 1), relheight=1.0,
        )

        # ── Parte Superior: Card único arredondado (Carrinho + Pagamento) ─────
        self.top_half = tk.Frame(self.right_panel, bg=self._PAGE_BG)
        self.top_half.place(x=0, y=0, relwidth=1.0, height=self._TOP_H)

        self.top_card = tk.Frame(self.top_half, bg=self._PAGE_BG)
        self.top_card.place(x=14, y=10, relwidth=1.0, width=-28, relheight=1.0, height=-18)

        self._top_card_cv = tk.Canvas(self.top_card, bg=self._PAGE_BG, bd=0, highlightthickness=0)
        self._top_card_cv.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self._top_corners = self._make_top_card_corners(12, self._PAGE_BG, "#FFFFFF", self._CARD_BD, master=self._top_card_cv)

        def _redraw_top_card(_e=None):
            cw = int(self._top_card_cv.winfo_width() or 0)
            ch = int(self._top_card_cv.winfo_height() or 0)
            if cw < 40 or ch < 40:
                return
            r = 12
            cv = self._top_card_cv
            cv.delete("all")
            cv.create_rectangle(1, r, cw - 1, ch - r, fill="#FFFFFF", outline="")
            cv.create_rectangle(r, 1, cw - r, ch - 1, fill="#FFFFFF", outline="")
            cv.create_image(0, 0, image=self._top_corners["nw"], anchor="nw")
            cv.create_image(cw, 0, image=self._top_corners["ne"], anchor="ne")
            cv.create_image(0, ch, image=self._top_corners["sw"], anchor="sw")
            cv.create_image(cw, ch, image=self._top_corners["se"], anchor="se")
            cv.create_line(r, 0, cw - r, 0, fill=self._CARD_BD)
            cv.create_line(r, ch - 1, cw - r, ch - 1, fill=self._CARD_BD)
            cv.create_line(0, r, 0, ch - r, fill=self._CARD_BD)
            cv.create_line(cw - 1, r, cw - 1, ch - r, fill=self._CARD_BD)

        self._top_card_cv.bind("<Configure>", _redraw_top_card)

        # Carrinho (esquerda do card — margem 6px preserva os cantos arredondados nw/sw)
        self.cart_frame = tk.Frame(self.top_card, bg="#FFFFFF")
        self.cart_frame.place(
            x=6, y=6,
            relwidth=1.0, width=-(self._SUMMARY_W + 7), relheight=1.0, height=-12,
        )

        # Divisor vertical entre tabela e resumo
        self._cart_summary_div = tk.Frame(self.top_card, bg=self._CARD_BD, width=1)
        self._cart_summary_div.place(
            relx=1.0, x=-(self._SUMMARY_W + 1), y=1,
            width=1, relheight=1.0, height=-2,
        )

        # Painel de Totais (margem superior/direita 6px preserva o canto ne arredondado)
        self.summary_frame = tk.Frame(self.top_card, bg="#FFFFFF")
        self.summary_frame.place(
            relx=1.0, x=-self._SUMMARY_W, y=6,
            width=self._SUMMARY_W - 6, relheight=1.0, height=-55,
        )

        self._build_cart_table()
        self._build_summary_panel()

        # Espaçador compatível com código antigo (sem linha dura)
        self.grid_divider = tk.Frame(self.right_panel, bg=self._PAGE_BG, height=1)
        self.grid_divider.place(x=0, y=self._TOP_H, relwidth=1.0, height=1)

        # ── Parte Inferior (Título da categoria + Grid de Cards) ─────────────
        self.grid_panel = tk.Frame(self.right_panel, bg=self._PAGE_BG)
        self.grid_panel.place(
            x=0, y=self._TOP_H + 1,
            relwidth=1.0, relheight=1.0, height=-(self._TOP_H + 1),
        )

        self._build_products_grid_container()

    def _apply_caixa_config(self):
        """Aplica as preferências do balcão (esconder categorias, esconder produtos)."""
        if not hasattr(self, "_caixa_cfg") or self._caixa_cfg is None:
            return

        hide_cats = self._caixa_cfg.get("esconder_categorias", False)
        hide_prods = self._caixa_cfg.get("esconder_produtos", False)

        if hasattr(self, "cat_frame") and hasattr(self, "cat_divider") and hasattr(self, "right_panel"):
            if hide_cats:
                self.cat_frame.place_forget()
                self.cat_divider.place_forget()
                self.right_panel.place_configure(x=0, relwidth=1.0, width=0)
            else:
                self.cat_frame.place(x=0, y=0, width=self._CAT_W, relheight=1.0)
                self.cat_divider.place(x=self._CAT_W, y=0, width=1, relheight=1.0)
                self.right_panel.place_configure(x=self._CAT_W + 1, width=-(self._CAT_W + 1))

        if hasattr(self, "grid_panel") and hasattr(self, "grid_divider") and hasattr(self, "top_half"):
            if hide_prods:
                self.grid_divider.place_forget()
                self.grid_panel.place_forget()
                self.top_half.place_configure(height=0, relheight=1.0)
            else:
                h = getattr(self, "_last_res_h", 600)
                top_h = max(290, min(370, int(h * 0.44)))
                self._last_top_h = top_h
                self.top_half.place_configure(height=top_h, relheight=0)
                self.grid_divider.place(x=0, y=top_h, relwidth=1.0, height=1)
                self.grid_panel.place(
                    x=0, y=top_h + 1,
                    relwidth=1.0, relheight=1.0, height=-(top_h + 1),
                )

    def _on_responsive_resize(self, event=None):
        """Mantido por compatibilidade. O layout agora é gerenciado pelo main.py (throttle 30fps)."""
        pass

    def _apply_responsive_layout(self, w: int, h: int, fast_only: bool = False):
        """Aplica o layout responsivo usando place_configure e Canvas nativo — O(1), sem cascata."""
        last_w = getattr(self, "_last_res_w", 0)
        last_h = getattr(self, "_last_res_h", 0)
        if abs(w - last_w) < 2 and abs(h - last_h) < 2:
            return
        self._last_res_w = w
        self._last_res_h = h

        self._in_apply_layout = True
        try:
            cfg = getattr(self, "_caixa_cfg", {}) or {}
            cat_w = 0 if cfg.get("esconder_categorias", False) else (self._CAT_W + 1)
            body_h = max(200, h - 97)

            # 1. Summary adaptativo: ~25% da largura (min 300px, max 390px)
            summary_w = max(300, min(390, int(w * 0.25)))
            last_sum = getattr(self, "_last_summary_w", 0)
            if abs(summary_w - last_sum) >= 2 and hasattr(self, "summary_frame"):
                self._last_summary_w = summary_w
                self.cart_frame.place_configure(relwidth=1.0, width=-(summary_w + 7))
                self._cart_summary_div.place_configure(x=-(summary_w + 1))
                self.summary_frame.place_configure(x=-summary_w, width=summary_w - 6)
                if hasattr(self, "_btn_balcao_pagto") and self._btn_balcao_pagto.winfo_exists():
                    self._btn_balcao_pagto.place_configure(x=-summary_w, width=summary_w)

            # 2. Altura adaptativa da área carrinho/pagamento
            if not cfg.get("esconder_produtos", False):
                top_h = max(290, min(370, int(body_h * 0.44)))
                if abs(top_h - getattr(self, "_last_top_h", 0)) >= 2 and hasattr(self, "top_half"):
                    self._last_top_h = top_h
                    self.top_half.place_configure(height=top_h)
                    self.grid_divider.place_configure(y=top_h)
                    self.grid_panel.place_configure(y=top_h + 1, height=-(top_h + 1))

                gw = max(100, w - cat_w)
                if abs(gw - getattr(self, "_last_grid_w", 0)) >= 2:
                    self._last_grid_w = gw
                    self._update_grid_columns(gw)

            # 4. Se a tela de pagamento estiver ativa, atualiza layout proporcional da área de pagamento
            if getattr(self, "_in_pagamento_view", False) and hasattr(self, "_layout_pagamento_view"):
                pagto = getattr(self, "_pagamento_container", None)
                if pagto and pagto.winfo_exists():
                    pw = int(pagto.winfo_width() or w)
                    ph = int(pagto.winfo_height() or max(300, h - 59))
                    self._layout_pagamento_view(pw, ph)
                return

            # 5. Tabela do carrinho (canvas inner frame)
            sum_w = getattr(self, "_last_summary_w", self._SUMMARY_W)
            cart_w = max(100, w - cat_w - 28 - sum_w - 15)
            if fast_only and len(getattr(self, "cart_items", [])) > 15:
                self._pending_cart_w = cart_w
                return

            if abs(cart_w - getattr(self, "_last_cart_w", 0)) >= 2:
                self._last_cart_w = cart_w
                if hasattr(self, "cart_canvas") and self.cart_canvas.winfo_exists():
                    try:
                        self.cart_canvas.itemconfig(self.cart_canvas_win, width=cart_w)
                    except Exception:
                        pass
        finally:
            self._in_apply_layout = False

    def _flush_canvas_layout(self):
        """Chamado ao soltar a borda: aplica layout final dos canvas pendentes."""
        w = getattr(self, "_pending_layout_w", None)
        h = getattr(self, "_pending_layout_h", None)
        self._pending_layout_w = None
        self._pending_layout_h = None
        self._pending_canvas_w = None
        self._pending_cart_w = None

        if not w or not h:
            if hasattr(self, "_body_container") and self._body_container.winfo_exists():
                w = self._body_container.winfo_width()
                h = self._body_container.winfo_height() + 97

        if w and h and w > 200 and h > 200:
            self._apply_responsive_layout(w, h, fast_only=False)

    def force_immediate_responsive_layout(self, w: int = None, h: int = None, fast_only: bool = False):
        """Aplica o layout responsivo imediatamente (inclusive ao arrastar bordas)."""
        if w:
            self._pending_layout_w = w
        if h:
            self._pending_layout_h = h

        if w is None or h is None:
            w = getattr(self, "_pending_layout_w", None)
            h = getattr(self, "_pending_layout_h", None)
            if w is None and hasattr(self, "_body_container") and self._body_container.winfo_exists():
                w = self._body_container.winfo_width()
                h = self._body_container.winfo_height() + 97

        if w and h and w > 200 and h > 200:
            self._apply_responsive_layout(w, h, fast_only=fast_only)

    # ─────────────────────────────────────────────────────────────────────────
    # 4. Categorias (Sidebar Esquerda)
    # ─────────────────────────────────────────────────────────────────────────

    def _build_categories_list(self):
        cats = get_categorias()
        self.cat_buttons = {}

        for cat in cats:
            c_name = cat["nome"]
            is_active = (c_name.upper() == self.categoria_ativa.upper())

            btn = tk.Frame(
                self.cat_frame,
                bg="#0B1B33" if is_active else "#FFFFFF",
                height=42,
                cursor="hand2",
            )
            btn.pack(fill="x")
            btn.pack_propagate(False)

            lbl = tk.Label(
                btn,
                text=c_name.upper(),
                font=_get_font(9.2, "bold"),
                fg="#FFFFFF" if is_active else "#0F172A",
                bg="#0B1B33" if is_active else "#FFFFFF",
                bd=0,
                anchor="w",
                padx=14,
                wraplength=220,
                justify="left",
            )
            lbl.pack(fill="both", expand=True)

            tk.Frame(self.cat_frame, bg="#E3E0D7", height=1).pack(fill="x")

            def _make_hover(b=btn, l=lbl, n=c_name):
                def _enter(_):
                    if n.upper() != self.categoria_ativa.upper():
                        b.configure(bg="#F8FAFC")
                        l.configure(bg="#F8FAFC")
                def _leave(_):
                    if n.upper() != self.categoria_ativa.upper():
                        b.configure(bg="#FFFFFF")
                        l.configure(bg="#FFFFFF")
                b.bind("<Enter>", _enter)
                l.bind("<Enter>", _enter)
                b.bind("<Leave>", _leave)
                l.bind("<Leave>", _leave)

            _make_hover()

            btn.bind("<Button-1>", lambda _, name=c_name: self._on_select_category(name))
            lbl.bind("<Button-1>", lambda _, name=c_name: self._on_select_category(name))

            self.cat_buttons[c_name.upper()] = (btn, lbl)

    def _on_select_category(self, cat_name: str):
        self.categoria_ativa = cat_name

        for name, (btn, lbl) in self.cat_buttons.items():
            is_active = (name == cat_name.upper())
            bg_col = "#0B1B33" if is_active else "#FFFFFF"
            fg_col = "#FFFFFF" if is_active else "#0F172A"
            btn.configure(bg=bg_col)
            lbl.configure(bg=bg_col, fg=fg_col)

        if hasattr(self, "_lbl_grid_categoria") and self._lbl_grid_categoria.winfo_exists():
            self._lbl_grid_categoria.configure(text=cat_name)

        self._refresh_products_grid()

    # ─────────────────────────────────────────────────────────────────────────
    # 5. Tabela do Carrinho (Itens da Venda)
    # ─────────────────────────────────────────────────────────────────────────

    def _build_cart_table(self):
        C = 12
        col_defs = [
            ("PRODUTO",     0, 4, "w"),
            ("QNT.",        4, 2, "center"),
            ("VALOR UNIT.", 6, 2, "center"),
            ("DESCONTO",    8, 2, "center"),
            ("VALOR TOTAL", 10, 2, "center"),
        ]

        hdr = tk.Frame(self.cart_frame, bg="#FFFFFF", height=36)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)

        for title, col_start, colspan, anc in col_defs:
            padx_val = 16 if col_start == 0 else 0
            lbl = tk.Label(
                hdr,
                text=title,
                font=_get_font(8.0, "bold"),
                fg="#475569",
                bg="#FFFFFF",
                bd=0,
                anchor=anc,
                padx=padx_val,
            )
            lbl.place(relx=col_start / C, rely=0, relwidth=colspan / C, relheight=1.0)

        tk.Frame(self.cart_frame, bg="#E2E8F0", height=1).pack(side="top", fill="x")

        self._cart_vbar = _ThinScrollbar(self.cart_frame, bg="#FFFFFF", width=8)
        self._cart_vbar.pack(side="right", fill="y", padx=(0, 2), pady=4)

        self.cart_canvas = tk.Canvas(
            self.cart_frame, bg="#FFFFFF", bd=0, highlightthickness=0,
            yscrollcommand=self._cart_vbar.set,
        )
        self.cart_canvas.pack(fill="both", expand=True)
        self._cart_vbar._cmd = self.cart_canvas.yview

        self.cart_rows_frame = tk.Frame(self.cart_canvas, bg="#FFFFFF")
        self.cart_canvas_win = self.cart_canvas.create_window((0, 0), window=self.cart_rows_frame, anchor="nw")

        def _sync_cart_scroll(content_h: int | None = None):
            if not hasattr(self, "cart_canvas") or not self.cart_canvas.winfo_exists():
                return
            cw = max(100, int(self.cart_canvas.winfo_width() or getattr(self, "_last_cart_w", 600)))
            ch = int(self.cart_canvas.winfo_height() or 0)
            if content_h is None:
                content_h = int(self.cart_rows_frame.winfo_reqheight() or 1)
            content_h = max(1, int(content_h))
            self._last_cart_h = content_h
            self.cart_canvas.configure(scrollregion=(0, 0, cw, content_h))
            if ch > 10 and content_h <= ch:
                self.cart_canvas.yview_moveto(0.0)
                self._cart_vbar.set(0.0, 1.0)
            else:
                lo, hi = self.cart_canvas.yview()
                self._cart_vbar.set(lo, hi)

        self._sync_cart_scroll = _sync_cart_scroll

        def _on_cart_rows_conf(e):
            if getattr(self.winfo_toplevel(), "_in_native_resize", False):
                return
            h = e.height
            if abs(h - getattr(self, "_last_cart_h", 0)) >= 2:
                _sync_cart_scroll(h)
        self.cart_rows_frame.bind("<Configure>", _on_cart_rows_conf)

        def _on_cart_canvas_conf(e):
            if getattr(self.winfo_toplevel(), "_in_native_resize", False):
                return
            if getattr(self, "_in_apply_layout", False):
                return
            w = e.width
            if abs(w - getattr(self, "_last_cart_w", 0)) >= 2:
                self._last_cart_w = w
                self.cart_canvas.itemconfig(self.cart_canvas_win, width=w)
            _sync_cart_scroll()
        self.cart_canvas.bind("<Configure>", _on_cart_canvas_conf)

        def _cart_scroll(e):
            if self._cart_vbar._hi - self._cart_vbar._lo < 0.999:
                scroll_canvas_wheel(self.cart_canvas, e, step_scale=0.45, sync_idle=False)
        self.cart_canvas.bind("<MouseWheel>", _cart_scroll)
        self.cart_rows_frame.bind("<MouseWheel>", _cart_scroll)

    def _get_discount_pill_img(self, pill_w: int):
        cache = getattr(self, "_desc_pill_cache", None)
        if cache is None:
            cache = {}
            self._desc_pill_cache = cache
        im = cache.get(pill_w)
        if im is None:
            im = _make_box_img(
                pill_w, 26, 7,
                _hex_to_rgba("#EDF3FB"),
                _hex_to_rgba("#E1EAF6"),
                0.8,
                master=self.cart_canvas,
            )
            cache[pill_w] = im
        return im

    def _create_discount_cell(self, row, idx: int, d_val: float, d_str: str, bg_col: str):
        """Célula de desconto com destaque em pílula azul suave e salto (-2px) no hover."""
        cv = tk.Canvas(row, bg=bg_col, bd=0, highlightthickness=0, cursor="hand2")
        pill_w = max(68, len(d_str) * 7 + 22)
        pill_img = self._get_discount_pill_img(pill_w)
        cv._pill_img = pill_img

        f_norm = _get_font(9.2, "bold" if d_val > 0 else "normal")
        f_hov = _get_font(9.2, "bold")
        fg_norm = "#1D4ED8" if d_val > 0 else "#0F172A"
        fg_hov = "#1D4ED8" if d_val > 0 else "#0B1B33"

        st = {"hov": False, "dy": 0, "target": 0, "job": None, "bg_id": None, "txt_id": None}
        cv._jump_state = st

        def _render():
            cw = int(cv.winfo_width() or 120)
            ch = int(cv.winfo_height() or 43)
            cx = cw / 2.0
            cy = ch / 2.0 + st["dy"]
            if st["bg_id"] is None:
                st["bg_id"] = cv.create_image(cx, cy, image=pill_img, anchor="center", state="normal" if st["hov"] else "hidden")
                st["txt_id"] = cv.create_text(
                    cx, cy, text=d_str,
                    font=f_hov if st["hov"] else f_norm,
                    fill=fg_hov if st["hov"] else fg_norm,
                    anchor="center",
                )
            else:
                cv.coords(st["bg_id"], cx, cy)
                cv.coords(st["txt_id"], cx, cy)
                cv.itemconfigure(st["bg_id"], state="normal" if st["hov"] else "hidden")
                cv.itemconfigure(
                    st["txt_id"],
                    font=f_hov if st["hov"] else f_norm,
                    fill=fg_hov if st["hov"] else fg_norm,
                )

        def _cancel(_e=None):
            if st["job"] is not None:
                try:
                    cv.after_cancel(st["job"])
                except Exception:
                    pass
                st["job"] = None

        def _step():
            _cancel()
            if not cv.winfo_exists():
                return
            diff = st["target"] - st["dy"]
            if diff == 0:
                _render()
                return
            st["dy"] += -1 if diff < 0 else 1
            _render()
            if st["dy"] != st["target"]:
                st["job"] = cv.after(14, _step)

        def _on_enter(_e=None):
            st["hov"] = True
            st["dy"] = -1
            st["target"] = -1
            _render()

        def _on_leave(_e=None):
            st["hov"] = False
            st["dy"] = 0
            st["target"] = 0
            _render()

        cv.bind("<Configure>", lambda _e: _render())
        cv.bind("<Enter>", _on_enter)
        cv.bind("<Leave>", _on_leave)
        cv.bind("<Button-1>", lambda _e, i=idx: self._open_discount_modal(i))
        cv.bind("<Destroy>", _cancel)
        return cv

    def _refresh_cart_table(self):
        """Redesenha todas as linhas do carrinho em card branco limpo."""
        for child in self.cart_rows_frame.winfo_children():
            child.destroy()
        old_rows = self.cart_rows_frame.grid_size()[1]
        for r_i in range(old_rows):
            self.cart_rows_frame.grid_rowconfigure(r_i, minsize=0)

        ROW_H = 44
        C = 12
        COL_PROD_END = 4

        if not self.cart_items:
            if not hasattr(self, "_ico_empty_basket") or self._ico_empty_basket is None:
                path = os.path.join(ICONS_DIR, "icon_empty_basket.png")
                try:
                    im = Image.open(path).convert("RGBA")
                    im = im.resize((36, 32), Image.Resampling.LANCZOS)
                    self._ico_empty_basket = ImageTk.PhotoImage(im)
                except Exception:
                    self._ico_empty_basket = None

            empty_box = tk.Frame(self.cart_rows_frame, bg="#FFFFFF")
            empty_box.pack(fill="both", expand=True, pady=24)

            if self._ico_empty_basket:
                lbl_icon = tk.Label(empty_box, image=self._ico_empty_basket, bg="#FFFFFF", bd=0)
                lbl_icon.pack(anchor="center")
                lbl_icon._img = self._ico_empty_basket

            tk.Label(
                empty_box,
                text="Sem produtos",
                font=_get_font(10.5),
                fg="#94A3B8",
                bg="#FFFFFF",
                bd=0,
            ).pack(anchor="center", pady=(6, 0))

            self.cart_rows_frame.configure(height=110)
            if hasattr(self, "_sync_cart_scroll"):
                self._sync_cart_scroll(110)
            self._update_totals()
            return

        def _get_obs_h(obs_text):
            lines = [l.strip() for l in obs_text.split("\n") if l.strip()]
            num_lines = max(1, len(lines))
            return 28 + num_lines * 20

        def _row_total_h(item_data):
            obs = item_data.get("observacao", "").strip()
            expanded = item_data.get("_obs_expanded", False) and obs
            return ROW_H + (_get_obs_h(obs) if expanded else 0)

        total_h = sum(_row_total_h(item) for item in self.cart_items)
        self.cart_rows_frame.configure(height=max(total_h, 1))
        self.cart_rows_frame.grid_columnconfigure(0, weight=1)

        bg_col = "#FFFFFF"
        if bg_col not in self._pencil_icons:
            self._pencil_icons[bg_col] = self._create_pencil_hover_pair(bg_col)

        grid_row = 0
        for idx, item in enumerate(self.cart_items):
            obs_txt = item.get("observacao", "").strip()
            has_obs = bool(obs_txt)
            expanded = item.get("_obs_expanded", False) and has_obs

            row = tk.Frame(self.cart_rows_frame, bg=bg_col, height=ROW_H)
            row.grid(row=grid_row, column=0, sticky="ew")
            row.grid_propagate(False)
            self.cart_rows_frame.grid_rowconfigure(grid_row, minsize=ROW_H)
            grid_row += 1

            prod_frame = tk.Frame(row, bg=bg_col)
            prod_frame.place(relx=0, rely=0, relwidth=COL_PROD_END / C, relheight=1.0, height=-1)

            ico_del = getattr(self, "_ico_row_trash", self._ico_minus)
            ico_del_hov = getattr(self, "_ico_row_trash_hover", ico_del)
            trash_wrap = tk.Frame(prod_frame, bg=bg_col, width=26, height=30)
            trash_wrap.pack(side="left", padx=(10, 8), pady=0)
            trash_wrap.pack_propagate(False)
            btn_minus = tk.Label(trash_wrap, image=ico_del, bg=bg_col, bd=0, cursor="hand2")
            btn_minus.place(relx=0.5, rely=0.5, anchor="center", y=0)
            self._attach_icon_hover_jump(btn_minus, ico_del, ico_del_hov, lambda i=idx: self._on_item_minus(i), jump_px=-2)
            row._trash_btn = btn_minus

            img_norm, img_hov = self._pencil_icons[bg_col]
            edit_wrap = tk.Frame(prod_frame, bg=bg_col, width=32, height=34)
            edit_wrap.pack(side="right", padx=(2, 6))
            edit_wrap.pack_propagate(False)
            btn_edit = tk.Label(edit_wrap, image=img_norm, bg=bg_col, bd=0, cursor="hand2")
            btn_edit.place(relx=0.5, rely=0.5, anchor="center", y=0)
            self._attach_icon_hover_jump(btn_edit, img_norm, img_hov, lambda i=idx: self._on_edit_item(i), jump_px=-2)
            row._edit_btn = btn_edit

            disp_nome = item.get("nome_curto", item["nome"])
            tk.Label(
                prod_frame, text=disp_nome, font=_get_font(9.2),
                fg="#0F172A", bg=bg_col, bd=0, anchor="w",
            ).pack(side="left", padx=(0, 4))

            tk.Label(
                row, text=_format_qty(item.get("quantidade", 1.0), item.get("unidade", "Un")), font=_get_font(9.2),
                fg="#0F172A", bg=bg_col, bd=0, anchor="center",
            ).place(relx=4 / C, rely=0, relwidth=2 / C, relheight=1.0, height=-1)

            u_str = f"R$ {item['preco']:.2f}".replace(".", ",")
            tk.Label(
                row, text=u_str, font=_get_font(9.2),
                fg="#0F172A", bg=bg_col, bd=0, anchor="center",
            ).place(relx=6 / C, rely=0, relwidth=2 / C, relheight=1.0, height=-1)

            d_val = float(item.get("desconto", 0.0) or 0.0)
            d_str = f"R$ {d_val:.2f}".replace(".", ",")
            lbl_desc = self._create_discount_cell(row, idx, d_val, d_str, bg_col)
            lbl_desc.place(relx=8 / C, rely=0, relwidth=2 / C, relheight=1.0, height=-1)
            row._desc_cv = lbl_desc

            tot = (item["preco"] * item["quantidade"]) - d_val
            tot_str = f"R$ {max(0.0, tot):.2f}".replace(".", ",")
            tk.Label(
                row, text=tot_str, font=_get_font(9.2, "bold"),
                fg="#0F172A", bg=bg_col, bd=0, anchor="center",
            ).place(relx=10 / C, rely=0, relwidth=2 / C, relheight=1.0, height=-1)

            if has_obs:
                dir_key = "up" if expanded else "down"
                pair_key = (bg_col, dir_key)
                if not hasattr(self, "_obs_chevron_icons") or pair_key not in self._obs_chevron_icons:
                    if not hasattr(self, "_obs_chevron_icons"):
                        self._obs_chevron_icons = {}
                    self._obs_chevron_icons[pair_key] = self._create_obs_chevron_pair(bg_col, dir_key)
                img_norm, img_hov = self._obs_chevron_icons[pair_key]

                btn_chev = tk.Label(row, image=img_norm, bg=bg_col, bd=0, cursor="hand2")
                btn_chev.place(relx=1.0, rely=0.5, anchor="e", x=-8)
                btn_chev._img_ref = img_norm

                def _toggle_obs(it=item):
                    it["_obs_expanded"] = not it.get("_obs_expanded", False)
                    self._refresh_cart_table()

                btn_chev.bind("<Button-1>", lambda _, it=item: _toggle_obs(it))
                btn_chev.bind("<Enter>", lambda _, b=btn_chev, h=img_hov: b.configure(image=h))
                btn_chev.bind("<Leave>", lambda _, b=btn_chev, n=img_norm: b.configure(image=n))

            row_sep = tk.Frame(row, bg="#E6E2D8", height=1)
            row_sep.place(relx=0, rely=1.0, relwidth=1.0, height=1, anchor="sw")
            row_sep.lift()

            def _bind_row_scroll(widget):
                for child in widget.winfo_children():
                    child.bind("<MouseWheel>", lambda e: scroll_canvas_wheel(self.cart_canvas, e, step_scale=0.45, sync_idle=False))
                    _bind_row_scroll(child)
                widget.bind("<MouseWheel>", lambda e: scroll_canvas_wheel(self.cart_canvas, e, step_scale=0.45, sync_idle=False))

            if has_obs and expanded:
                obs_h = _get_obs_h(obs_txt)
                obs_row = tk.Frame(self.cart_rows_frame, bg="#FAF8F4", height=obs_h)
                obs_row.grid(row=grid_row, column=0, sticky="ew")
                obs_row.grid_propagate(False)
                self.cart_rows_frame.grid_rowconfigure(grid_row, minsize=obs_h)
                grid_row += 1

                tk.Label(
                    obs_row,
                    text="Observações:",
                    font=_get_font(9.0),
                    fg="#64748B", bg="#FAF8F4", bd=0, anchor="w",
                ).place(x=16, y=5, height=18)

                lines = [l.strip() for l in obs_txt.split("\n") if l.strip()]
                if not lines:
                    lines = [obs_txt]
                for li, line_text in enumerate(lines):
                    ly = 24 + li * 20
                    tk.Label(
                        obs_row,
                        text=f"•  {line_text}",
                        font=_get_font(9.5),
                        fg="#0F172A", bg="#FAF8F4", bd=0, anchor="w",
                    ).place(x=22, y=ly, relwidth=0.94, height=20)

                obs_sep = tk.Frame(obs_row, bg="#E6E2D8", height=1)
                obs_sep.place(relx=0, rely=1.0, relwidth=1.0, height=1, anchor="sw")
                obs_sep.lift()

                _bind_row_scroll(obs_row)

            _bind_row_scroll(row)

        if hasattr(self, "_sync_cart_scroll"):
            self._sync_cart_scroll(total_h)
        self._update_totals()

    # ─────────────────────────────────────────────────────────────────────────
    # 6. Painel de Totais e Botão PAGAMENTO (F2)
    # ─────────────────────────────────────────────────────────────────────────

    def _draw_balcao_primary_btn(self):
        """Desenha o botão PAGAMENTO / ATUALIZAR ORÇAMENTO com canto inferior direito arredondado."""
        btn = getattr(self, "_btn_balcao_pagto", None)
        if not btn or not btn.winfo_exists():
            return
        cw = int(btn.winfo_width() or 320)
        ch = int(btn.winfo_height() or 48)
        is_orc = bool(getattr(self, "_orcamento_edit_intent", False) and getattr(self, "_editing_orcamento_codigo", None))
        hov = bool(getattr(self, "_balcao_btn_hovered", False))
        if is_orc:
            bg_hex = "#FDE047" if hov else "#FEF08A"
            fg_hex = "#713F12"
            txt = "ATUALIZAR OR\u00c7AMENTO (F2)"
            c_key = ("orc", hov)
        else:
            bg_hex = "#162B4E" if hov else "#0B1B33"
            fg_hex = "#FFFFFF"
            txt = "PAGAMENTO (F2)"
            c_key = ("pag", hov)

        if not hasattr(self, "_pagto_se_corners"):
            self._pagto_se_corners = {}
        se_img = self._pagto_se_corners.get(c_key)
        if se_img is None:
            r = 12
            sc = 4
            S = r * sc * 2
            im = Image.new("RGBA", (S, S), _hex_to_rgba(self._PAGE_BG))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle([0, 0, S - 1, S - 1], radius=r * sc, fill=_hex_to_rgba(bg_hex))
            full = im.resize((r * 2, r * 2), Image.Resampling.LANCZOS)
            se_img = ImageTk.PhotoImage(full.crop((r, r, r * 2, r * 2)), master=btn)
            self._pagto_se_corners[c_key] = se_img

        btn.delete("all")
        btn.create_rectangle(0, 0, cw, ch, fill=bg_hex, outline="")
        btn.create_image(cw, ch, image=se_img, anchor="se")
        btn.create_text(cw / 2.0, ch / 2.0, text=txt, font=_get_font(10.0, "bold"), fill=fg_hex, anchor="center")

    def _build_summary_panel(self):
        """Painel lateral direito: CPF/CNPJ, resumo de totais e botão PAGAMENTO fixo na base."""
        self._balcao_btn_hovered = False
        self._btn_balcao_pagto = tk.Canvas(
            self.top_card,
            height=48,
            bg=self._PAGE_BG,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._btn_balcao_pagto.place(
            relx=1.0, x=-self._SUMMARY_W, rely=1.0, y=-48,
            width=self._SUMMARY_W, height=48,
        )
        self._btn_balcao_pagto.bind("<Configure>", lambda _e: self._draw_balcao_primary_btn())
        self._btn_balcao_pagto.bind("<Enter>", lambda _: self._on_balcao_btn_hover(True))
        self._btn_balcao_pagto.bind("<Leave>", lambda _: self._on_balcao_btn_hover(False))
        self._btn_balcao_pagto.bind("<Button-1>", lambda _: self._on_pagamento())

        # ── Topo: CPF/CNPJ — Entry + pill button [CNPJ ⇄] ────────────────────
        self._cpf_mode = True
        self._doc_has_placeholder = True

        doc_outer = tk.Frame(self.summary_frame, bg="#FFFFFF", height=36)
        doc_outer.pack(side="top", fill="x")
        doc_outer.pack_propagate(False)

        self._doc_toggle_text = "CNPJ \u21c4"
        self._lbl_doc_toggle = tk.Canvas(
            doc_outer,
            width=64,
            height=26,
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._lbl_doc_toggle.pack(side="right", padx=(4, 14))
        self._doc_pill_n = _make_box_img(64, 26, 7, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#CBD5E1"), 1.0, master=self._lbl_doc_toggle)
        self._doc_pill_h = _make_box_img(64, 26, 7, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#94A3B8"), 1.0, master=self._lbl_doc_toggle)
        self._doc_pill_bg = self._lbl_doc_toggle.create_image(0, 0, image=self._doc_pill_n, anchor="nw")
        self._doc_pill_txt = self._lbl_doc_toggle.create_text(
            32, 13, text=self._doc_toggle_text, font=_get_font(8.2, "bold"), fill="#0F172A", anchor="center",
        )
        self._lbl_doc_toggle.bind("<Enter>", lambda _e: self._lbl_doc_toggle.itemconfigure(self._doc_pill_bg, image=self._doc_pill_h))
        self._lbl_doc_toggle.bind("<Leave>", lambda _e: self._lbl_doc_toggle.itemconfigure(self._doc_pill_bg, image=self._doc_pill_n))
        self._lbl_doc_toggle.bind("<Button-1>", lambda _: self._toggle_doc_mode())

        self._tip_doc_toggle = PDVToolTip(
            self._lbl_doc_toggle,
            "Alternar para CNPJ (F7)",
            offset_y=4,
            align="right",
        )

        self._entry_doc_var = tk.StringVar()
        self._entry_doc = tk.Entry(
            doc_outer,
            textvariable=self._entry_doc_var,
            font=_get_font(9.5),
            fg="#64748B",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground="#0B1B33",
        )
        self._entry_doc.pack(side="left", fill="both", expand=True, padx=(14, 4))
        self._entry_doc.insert(0, "CPF na nota (F6)")

        def _doc_focus_in(e):
            if self._doc_has_placeholder:
                self._entry_doc.delete(0, "end")
                self._entry_doc.configure(fg="#0F172A")
                self._doc_has_placeholder = False

        def _doc_focus_out(e):
            val = self._entry_doc_var.get().strip()
            digits = "".join(c for c in val if c.isdigit())
            if not digits:
                ph = "CPF na nota (F6)" if self._cpf_mode else "CNPJ na nota (F6)"
                self._entry_doc.delete(0, "end")
                self._entry_doc.insert(0, ph)
                self._entry_doc.configure(fg="#64748B")
                self._doc_has_placeholder = True
            else:
                self._entry_doc.configure(fg="#0F172A")

        def _on_doc_key_release(e):
            if self._doc_has_placeholder:
                return
            if e.keysym in ("BackSpace", "Delete", "Left", "Right", "Up", "Down", "Tab", "Escape"):
                return
            raw = self._entry_doc_var.get()
            digits = "".join(c for c in raw if c.isdigit())
            if self._cpf_mode:
                digits = digits[:11]
                if len(digits) > 9:
                    formatted = f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}"
                elif len(digits) > 6:
                    formatted = f"{digits[:3]}.{digits[3:6]}.{digits[6:]}"
                elif len(digits) > 3:
                    formatted = f"{digits[:3]}.{digits[3:]}"
                else:
                    formatted = digits
            else:
                digits = digits[:14]
                if len(digits) > 12:
                    formatted = f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"
                elif len(digits) > 8:
                    formatted = f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:]}"
                elif len(digits) > 5:
                    formatted = f"{digits[:2]}.{digits[2:5]}.{digits[5:]}"
                elif len(digits) > 2:
                    formatted = f"{digits[:2]}.{digits[2:]}"
                else:
                    formatted = digits

            if formatted != raw:
                self._entry_doc.delete(0, "end")
                self._entry_doc.insert(0, formatted)
            self._entry_doc.configure(fg="#0F172A")

        self._entry_doc.bind("<FocusIn>", _doc_focus_in)
        self._entry_doc.bind("<FocusOut>", _doc_focus_out)
        self._entry_doc.bind("<KeyRelease>", _on_doc_key_release)

        tk.Frame(self.summary_frame, bg="#E2E8F0", height=1).pack(side="top", fill="x")

        # ── Bloco de Totais ─────────────────────────────────────────────────
        totais_box = tk.Frame(self.summary_frame, bg="#FFFFFF")
        totais_box.pack(side="top", fill="x", padx=16, pady=(6, 0))
        totais_box.grid_columnconfigure(0, weight=1)
        totais_box.grid_columnconfigure(1, weight=0)
        totais_box.grid_rowconfigure(0, minsize=34)
        totais_box.grid_rowconfigure(1, minsize=34)
        totais_box.grid_rowconfigure(2, minsize=13)
        totais_box.grid_rowconfigure(3, minsize=46)

        self.lbl_prod_count = tk.Label(
            totais_box, text="Produtos (3)",
            font=_get_font(9.8), fg="#475569", bg="#FFFFFF", bd=0, anchor="w",
        )
        self.lbl_prod_count.grid(row=0, column=0, sticky="nsw")

        self.lbl_prod_subtotal = tk.Label(
            totais_box, text="R$ 52,05",
            font=_get_font(9.8), fg="#0F172A", bg="#FFFFFF", bd=0, anchor="e",
        )
        self.lbl_prod_subtotal.grid(row=0, column=1, sticky="nse")

        lbl_d_txt = tk.Label(
            totais_box, text="Desconto",
            font=_get_font(9.8), fg="#475569", bg="#FFFFFF", bd=0, anchor="w",
        )
        lbl_d_txt.grid(row=1, column=0, sticky="nsw")

        self.lbl_total_desconto = tk.Label(
            totais_box, text="R$ 0,00",
            font=_get_font(9.8), fg="#0F172A", bg="#FFFFFF", bd=0, anchor="e",
        )
        self.lbl_total_desconto.grid(row=1, column=1, sticky="nse")

        tk.Frame(totais_box, bg="#E2E8F0", height=1).grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=6,
        )

        lbl_t_txt = tk.Label(
            totais_box, text="Total",
            font=_get_font(11.5, "bold"), fg="#0F172A", bg="#FFFFFF", bd=0, anchor="w",
        )
        lbl_t_txt.grid(row=3, column=0, sticky="nsw")

        self.lbl_total_geral = tk.Label(
            totais_box, text="R$ 52,05",
            font=_get_font(15.5, "bold"), fg="#0F172A", bg="#FFFFFF", bd=0, anchor="e",
        )
        self.lbl_total_geral.grid(row=3, column=1, sticky="nse")

    def _update_totals(self):
        count = sum(int(it["quantidade"]) for it in self.cart_items)
        subtotal = sum(it["preco"] * it["quantidade"] for it in self.cart_items)
        total_desc = sum(it.get("desconto", 0.0) for it in self.cart_items)
        total_final = max(0.0, subtotal - total_desc)

        if hasattr(self, "lbl_prod_count"):
            self.lbl_prod_count.configure(text=f"Produtos ({count})")
        if hasattr(self, "lbl_prod_subtotal"):
            self.lbl_prod_subtotal.configure(text=f"R$ {subtotal:.2f}".replace(".", ","))
        if hasattr(self, "lbl_total_desconto"):
            self.lbl_total_desconto.configure(text=f"R$ {total_desc:.2f}".replace(".", ","))
        if hasattr(self, "lbl_total_geral"):
            self.lbl_total_geral.configure(text=f"R$ {total_final:.2f}".replace(".", ","))

    # ─────────────────────────────────────────────────────────────────────────
    # 7. Grid de Produtos (Inferior)
    # ─────────────────────────────────────────────────────────────────────────

    def _build_products_grid_container(self):
        self._lbl_grid_categoria = tk.Label(
            self.grid_panel,
            text=self.categoria_ativa,
            font=_get_font(11.5, "bold"),
            fg="#0F172A",
            bg=self._PAGE_BG,
            bd=0,
            anchor="w",
        )
        self._lbl_grid_categoria.pack(side="top", fill="x", padx=16, pady=(6, 4))

        self._grid_vbar = _ThinScrollbar(self.grid_panel, bg=self._PAGE_BG, width=8)
        self._grid_vbar.pack(side="right", fill="y", padx=(0, 2), pady=4)

        self.grid_canvas = tk.Canvas(
            self.grid_panel, bg=self._PAGE_BG, bd=0, highlightthickness=0,
            yscrollcommand=self._grid_vbar.set, yscrollincrement=1,
        )
        self.grid_canvas.pack(fill="both", expand=True)
        self._grid_vbar._cmd = self.grid_canvas.yview

        self._card_items_data = []
        self._grid_hover_idx = -1
        self._grid_filter_item = None
        self._grid_layout_params = None  # (cols, card_w, pad_x, pad_top, gap_x, gap_y, card_h)

        self.grid_canvas.bind("<Configure>", self._on_grid_canvas_configure)
        self.grid_canvas.bind("<Motion>", self._on_grid_motion)
        self.grid_canvas.bind("<Leave>", lambda _: self._set_grid_hover(-1))
        self.grid_canvas.bind("<Button-1>", self._on_grid_click)
        self.grid_canvas.bind("<MouseWheel>", lambda e: scroll_canvas_wheel(self.grid_canvas, e, step_scale=0.50, sync_idle=False))

    def _on_grid_canvas_configure(self, event):
        if event.widget != getattr(self, "grid_canvas", None):
            return
        if getattr(self, "_in_apply_layout", False):
            return
        w = event.width
        if w < 100:
            return
        h = int(event.height or 0)
        if abs(w - getattr(self, "_last_grid_w", 0)) < 8 and abs(h - getattr(self, "_last_grid_h", 0)) < 8:
            return
        self._last_grid_w = w
        self._last_grid_h = h
        self._update_grid_columns(w)

    def _grid_hit_test(self, cx: float, cy: float) -> int:
        lp = getattr(self, "_grid_layout_params", None)
        if not lp or not self._card_items_data:
            return -1
        cols, card_w, pad_x, pad_top, gap_x, gap_y, card_h = lp
        if cx < pad_x or cy < pad_top:
            return -1
        col_step = card_w + gap_x
        row_step = card_h + gap_y
        c = int((cx - pad_x) // col_step)
        r = int((cy - pad_top) // row_step)
        if c < 0 or c >= cols or r < 0:
            return -1
        in_x = (cx - pad_x) - c * col_step
        in_y = (cy - pad_top) - r * row_step
        if in_x > card_w or in_y > card_h:
            return -1
        idx = r * cols + c
        return idx if 0 <= idx < len(self._card_items_data) else -1

    def _set_grid_hover(self, idx: int):
        prev = getattr(self, "_grid_hover_idx", -1)
        if idx == prev:
            return
        gc = self.grid_canvas
        img_n, img_h = getattr(self, "_card_img_pair", (None, None))
        if 0 <= prev < len(self._card_items_data) and img_n is not None:
            bg_id, t_id, p_id, _ = self._card_items_data[prev]
            gc.itemconfigure(bg_id, image=img_n)
            gc.move(bg_id, 0, 2)
            gc.move(t_id, 0, 2)
            gc.move(p_id, 0, 2)
            op_id = getattr(self, "_card_orig_price_ids", {}).get(prev)
            if op_id is not None:
                gc.move(op_id, 0, 2)
        self._grid_hover_idx = idx
        if 0 <= idx < len(self._card_items_data) and img_h is not None:
            bg_id, t_id, p_id, _ = self._card_items_data[idx]
            gc.itemconfigure(bg_id, image=img_h)
            gc.move(bg_id, 0, -2)
            gc.move(t_id, 0, -2)
            gc.move(p_id, 0, -2)
            op_id = getattr(self, "_card_orig_price_ids", {}).get(idx)
            if op_id is not None:
                gc.move(op_id, 0, -2)
            gc.configure(cursor="hand2")
        else:
            gc.configure(cursor="")

    def _on_grid_motion(self, event):
        cx = self.grid_canvas.canvasx(event.x)
        cy = self.grid_canvas.canvasy(event.y)
        self._set_grid_hover(self._grid_hit_test(cx, cy))

    def _on_grid_click(self, event):
        cx = self.grid_canvas.canvasx(event.x)
        cy = self.grid_canvas.canvasy(event.y)
        idx = self._grid_hit_test(cx, cy)
        if 0 <= idx < len(self._card_items_data):
            self._on_product_card_click(self._card_items_data[idx][3])

    def _update_grid_columns(self, avail_w: int):
        if not hasattr(self, "grid_canvas") or not self.grid_canvas.winfo_exists():
            return
        if not getattr(self, "_card_items_data", None):
            return
        self._relayout_grid_cards(avail_w)

    def _relayout_grid_cards(self, avail_w: int):
        gc = self.grid_canvas
        n = len(self._card_items_data)
        if n == 0:
            gc.configure(scrollregion=(0, 0, avail_w, 100))
            return

        PAD_X = 16
        PAD_TOP = 9
        GAP_X = 12
        GAP_Y = 12
        CARD_H = 104
        SH_PX, SH_PT, SH_PB = 12, 8, 14

        cols = max(2, min(7, int((avail_w - 24) / 152)))
        self._grid_num_cols = cols
        card_w = max(120.0, (avail_w - 2 * PAD_X - (cols - 1) * GAP_X) / cols)
        wrap_w = max(90, int(card_w) - 18)
        need_wrap_cfg = (wrap_w != getattr(self, "_last_grid_wrap_w", 0))
        self._last_grid_wrap_w = wrap_w
        self._grid_layout_params = (cols, card_w, PAD_X, PAD_TOP, GAP_X, GAP_Y, CARD_H)

        iw = max(98, int(round(card_w)))
        img_n = _get_card_bg_image(
            iw, CARD_H, bg_rgb=(255, 255, 255, 255), canvas_rgb=(0, 0, 0, 0),
            border_rgb=(221, 216, 206, 255), border_px=1.0,
            shadow_alpha=18, blur_radius=3.5, pad_x=SH_PX, pad_top=SH_PT, pad_bot=SH_PB, master=gc,
        )
        img_h = _get_card_bg_image(
            iw, CARD_H, bg_rgb=(255, 255, 255, 255), canvas_rgb=(0, 0, 0, 0),
            border_rgb=(11, 27, 51, 255), border_px=1.25,
            shadow_alpha=28, blur_radius=4.0, pad_x=SH_PX, pad_top=SH_PT, pad_bot=SH_PB, master=gc,
        )
        self._card_img_pair = (img_n, img_h)
        hov_idx = getattr(self, "_grid_hover_idx", -1)

        col_step = card_w + GAP_X
        row_step = CARD_H + GAP_Y

        for idx, (bg_id, t_id, p_id, _prod) in enumerate(self._card_items_data):
            r = idx // cols
            c = idx % cols
            dy_lift = -2 if idx == hov_idx else 0
            x1 = PAD_X + c * col_step
            y1 = PAD_TOP + r * row_step + dy_lift
            x2 = x1 + card_w
            cx = (x1 + x2) * 0.5
            gc.coords(bg_id, x1 - SH_PX, y1 - SH_PT)
            target_img = img_h if idx == hov_idx else img_n
            if target_img is not None:
                gc.itemconfigure(bg_id, image=target_img)
            if need_wrap_cfg:
                gc.itemconfigure(t_id, width=wrap_w)
            bb_t = gc.bbox(t_id)
            bb_p = gc.bbox(p_id)
            t_h = (bb_t[3] - bb_t[1]) if bb_t else 18
            p_h = (bb_p[3] - bb_p[1]) if bb_p else 18
            op_id = getattr(self, "_card_orig_price_ids", {}).get(idx)
            if op_id is not None:
                bb_o = gc.bbox(op_id)
                o_h = (bb_o[3] - bb_o[1]) if bb_o else 13
                gap_o = 3
                gap_p = 2
                top_y = y1 + (CARD_H - (t_h + gap_o + o_h + gap_p + p_h)) * 0.5
                gc.coords(t_id, cx, top_y + t_h * 0.5)
                gc.coords(op_id, cx, top_y + t_h + gap_o + o_h * 0.5)
                gc.coords(p_id, cx, top_y + t_h + gap_o + o_h + gap_p + p_h * 0.5)
            else:
                gap = 5
                top_y = y1 + (CARD_H - (t_h + gap + p_h)) * 0.5
                gc.coords(t_id, cx, top_y + t_h * 0.5)
                gc.coords(p_id, cx, top_y + t_h + gap + p_h * 0.5)

        rows_count = (n + cols - 1) // cols
        cards_bottom = PAD_TOP + rows_count * CARD_H + max(0, rows_count - 1) * GAP_Y
        canvas_h = int(gc.winfo_height() or 0)
        filter_y = max(cards_bottom + 26, canvas_h - 24) if canvas_h > 100 else (cards_bottom + 26)
        if self._grid_filter_item is not None:
            gc.coords(self._grid_filter_item, avail_w * 0.5, filter_y)
        total_h = max(cards_bottom + 46, filter_y + 20)
        gc.configure(scrollregion=(0, 0, avail_w, total_h))

    def _refresh_products_grid(self, produtos_lista=None):
        """Preenche o grid com cards desenhados diretamente no Canvas (zero lag no resize)."""
        if produtos_lista is None:
            produtos_lista = get_produtos_by_categoria(self.categoria_ativa)

        cli_nome_cur = getattr(self, "cliente_nome", "CONSUMIDOR FINAL - PADRÃO")
        cli_cat_cur = self._get_active_cliente_categoria()
        eff_prices = [get_produto_preco_para_cliente(p, cli_cat_cur) for p in produtos_lista]
        auto_by_idx = [
            get_best_auto_discount_for_product(cli_nome_cur, {**p, "preco": eff_p}, quantidade=1.0)
            for p, eff_p in zip(produtos_lista, eff_prices)
        ]
        render_keys = [
            (
                p.get("id"),
                p.get("nome"),
                eff_p,
                cli_cat_cur,
                (ad["preco_final_unit"], ad["nome"]) if ad else None,
            )
            for p, eff_p, ad in zip(produtos_lista, eff_prices, auto_by_idx)
        ]
        if (
            getattr(self, "_rendered_categoria", None) == self.categoria_ativa
            and getattr(self, "_rendered_prod_keys", None) == render_keys
            and hasattr(self, "grid_canvas")
            and self.grid_canvas.winfo_exists()
            and self._card_items_data
        ):
            return

        gc = self.grid_canvas
        gc.delete("all")
        self._rendered_categoria = self.categoria_ativa
        self._rendered_prod_keys = render_keys
        self._current_produtos_lista = produtos_lista
        self._card_items_data = []
        self._card_orig_price_ids = {}
        self._grid_hover_idx = -1
        self._grid_filter_item = None
        self._last_grid_wrap_w = 0

        try:
            canvas_w = gc.winfo_width()
        except Exception:
            canvas_w = 0
        if canvas_w < 200:
            canvas_w = getattr(self, "_last_grid_w", 850) or 850
        self._last_grid_w = canvas_w

        f_title = _get_font(9.8, "bold")
        f_orig = _get_font(8.2, "normal")
        f_price = _get_font(10.0, "bold")
        img_init = _get_card_bg_image(144, 104, canvas_rgb=(0, 0, 0, 0), master=gc)
        self._card_img_pair = (img_init, img_init)

        for idx_p, (prod, base_p, ad) in enumerate(zip(produtos_lista, eff_prices, auto_by_idx)):
            bg_id = gc.create_image(0, 0, anchor="nw", image=img_init)
            t_id = gc.create_text(
                60, 28,
                text=prod["nome"],
                font=f_title,
                fill="#0F172A",
                justify="center",
                width=96,
            )
            if ad is not None and ad["desconto_unit"] > 0:
                orig_s = f"R$ {base_p:.2f}".replace(".", ",")
                disc_s = f"-R$ {ad['desconto_unit']:.2f}".replace(".", ",")
                op_id = gc.create_text(
                    60, 48,
                    text=f"{orig_s} ({disc_s})",
                    font=f_orig,
                    fill="#64748B",
                    justify="center",
                )
                self._card_orig_price_ids[idx_p] = op_id
                price_str = f"R$ {ad['preco_final_unit']:.2f}".replace(".", ",")
                p_fill = "#15803D"
            else:
                price_str = f"R$ {base_p:.2f}".replace(".", ",")
                p_fill = "#0F172A"
            p_id = gc.create_text(
                60, 66,
                text=price_str,
                font=f_price,
                fill=p_fill,
                justify="center",
            )
            self._card_items_data.append((bg_id, t_id, p_id, prod))

        if getattr(self, "_ico_filter", None) is not None:
            self._grid_filter_item = gc.create_image(
                canvas_w * 0.5, 40,
                image=self._ico_filter,
                anchor="center",
            )

        self._relayout_grid_cards(canvas_w)
        gc.yview_moveto(0.0)

    # ─────────────────────────────────────────────────────────────────────────
    # 8. Interações e Ações
    # ─────────────────────────────────────────────────────────────────────────

    def _on_item_minus(self, index: int):
        """Remove o produto diretamente do carrinho."""
        if 0 <= index < len(self.cart_items):
            self.cart_items.pop(index)
            self._refresh_cart_table()

    def _set_pending_quantity(self, qtd):
        """Define ou limpa a quantidade pendente para o próximo produto a ser selecionado."""
        self._pending_quantity = qtd
        if hasattr(self, "btn_cart") and self.btn_cart.winfo_exists():
            if qtd and qtd > 0:
                q_disp = f"{qtd:.3f}".replace(".", ",") if isinstance(qtd, float) and not qtd.is_integer() else str(int(qtd))
                self.btn_cart.configure(text=f" {q_disp}", fg="#0B1B33")
                if hasattr(self, "_cart_wrap") and self._cart_wrap.winfo_exists():
                    self._cart_wrap.configure(width=max(38, 34 + len(q_disp) * 8))
                if hasattr(self, "_tip_cart"):
                    self._tip_cart.get_text = f"Qtd: {q_disp}x (F10)"
            else:
                self.btn_cart.configure(text="")
                if hasattr(self, "_cart_wrap") and self._cart_wrap.winfo_exists():
                    self._cart_wrap.configure(width=38)
                if hasattr(self, "_tip_cart"):
                    self._tip_cart.get_text = "Inserir Quantidade (F10)"

    def _on_edit_item(self, index: int):
        """Abre popup de edição e observações do item selecionado do carrinho (fiel à imagem de referência)."""
        if not (0 <= index < len(self.cart_items)):
            return
        self._open_edit_item_modal(index)

    def _open_edit_item_modal(self, index: int):
        """Modal moderno para edição de item, quantidade e observações."""
        if not (0 <= index < len(self.cart_items)):
            return

        if self._raise_existing_popup("_edit_popup", "_edit_scrim"):
            return

        item = self.cart_items[index]
        item_nome = item.get("nome_curto", item.get("nome", "Produto"))
        unidade = item.get("unidade", "Un")
        preco_unit = float(item.get("preco", 0.0))
        desconto_unit = float(item.get("desconto", 0.0))

        init_qty = float(item.get("quantidade", 1.0))
        qty_val = [init_qty]

        POP_W, POP_H = 740, 460
        RADIUS = 16
        HDR_H = 58
        FTR_H = 54
        SIDEBAR_W = 200
        HDR_BG = "#FFFFFF"
        SIDE_BG = "#FAF8F4"
        DIVIDER = "#E3E0D7"
        TILE_BG = "#FAF8F4"
        TILE_BD = "#DDD8CE"
        BRAND = "#0B1B33"
        BRAND_HOV = "#162B4E"
        TEXT_DARK = "#0F172A"
        TEXT_MUTED = "#64748B"

        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx() + (root.winfo_width() - POP_W) // 2
        ry = root.winfo_rooty() + (root.winfo_height() - POP_H) // 2

        popup = tk.Toplevel(self)
        popup.withdraw()
        self._edit_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg=HDR_BG)
        popup.geometry(f"{POP_W}x{POP_H}+{rx}+{ry}")
        popup.transient(root)
        _set_win32_owner(popup, root)

        sh_mgr = _LayeredPopupShadow(popup, root)
        self._edit_shadow = sh_mgr

        def _cleanup_edit_overlay():
            try:
                if getattr(self, "_edit_shadow", None) is not None:
                    self._edit_shadow.destroy()
            except Exception:
                pass
            self._edit_shadow = None
            try:
                if hasattr(self, "_edit_scrim") and self._edit_scrim and self._edit_scrim.winfo_exists():
                    self._edit_scrim.destroy()
            except Exception:
                pass
            self._edit_scrim = None

        def _close(save=False):
            if not hasattr(self, "_edit_popup") or self._edit_popup is None:
                return
            self._edit_popup = None
            if save:
                try:
                    q = max(0.001, qty_val[0])
                    item["quantidade"] = q
                    item["observacao"] = txt_obs.get().strip()
                    self._recalc_item_discount(item)
                    item["total"] = max(0.0, (preco_unit * q) - float(item.get("desconto", 0.0) or 0.0))
                    self._refresh_cart_table()
                except Exception:
                    pass
            try:
                popup.destroy()
            except Exception:
                pass
            _cleanup_edit_overlay()
            self._schedule_modal_refocus()

        scrim = self._create_modal_scrim(lambda: _close(False))
        self._edit_scrim = scrim
        popup.protocol("WM_DELETE_WINDOW", lambda: _close(False))

        shell = tk.Frame(popup, bg=DIVIDER, bd=0)
        shell.pack(fill="both", expand=True)
        inner = tk.Frame(shell, bg=HDR_BG, bd=0)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── Cabeçalho branco ──────────────────────────────────────────────────
        header = tk.Frame(inner, bg=HDR_BG, height=HDR_H)
        header.pack(fill="x")
        header.pack_propagate(False)

        _ico_cart_hdr = None
        for _cname in ("icon_cart_add.png", "icon_cart_solid.png", "icon_cart_hd.png"):
            try:
                _cart_path = os.path.join(ICONS_DIR, _cname)
                if os.path.exists(_cart_path):
                    _c_src = Image.open(_cart_path).convert("RGBA")
                    _bbox = _c_src.getbbox()
                    if _bbox:
                        _c_src = _c_src.crop(_bbox)
                    _res = _c_src.resize((18, 18), Image.Resampling.LANCZOS)
                    _r, _g, _b, _ = _hex_to_rgba(TEXT_DARK)
                    _colored = Image.new("RGBA", _res.size, (_r, _g, _b, 255))
                    _colored.putalpha(_res.split()[3])
                    _ico_cart_hdr = ImageTk.PhotoImage(_colored, master=header)
                    popup._ico_cart_hdr_ref = _ico_cart_hdr
                    break
            except Exception:
                _ico_cart_hdr = None

        hdr_left = tk.Frame(header, bg=HDR_BG)
        hdr_left.pack(side="left", fill="y", padx=(20, 0))
        if _ico_cart_hdr:
            tk.Label(hdr_left, image=_ico_cart_hdr, bg=HDR_BG, bd=0).pack(side="left", padx=(0, 10))
        tk.Label(
            hdr_left, text=item_nome, font=_get_font(12.5, "bold"),
            fg=TEXT_DARK, bg=HDR_BG, bd=0,
        ).pack(side="left")

        close_cv = tk.Canvas(header, width=68, height=34, bg=HDR_BG, bd=0, highlightthickness=0, cursor="hand2")
        close_cv.pack(side="right", padx=20)
        close_norm = _make_box_img(68, 34, 9, _hex_to_rgba(TILE_BG), _hex_to_rgba(TILE_BD), 1.0, master=close_cv)
        close_hov = _make_box_img(68, 34, 9, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#B8B3A8"), 1.0, master=close_cv)
        popup._close_refs = (close_norm, close_hov)
        cbg_id = close_cv.create_image(0, 0, image=close_norm, anchor="nw")
        close_cv.create_text(34, 17, text="Fechar", font=_get_font(9, "bold"), fill=TEXT_DARK, anchor="center")
        close_cv.bind("<Enter>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_hov))
        close_cv.bind("<Leave>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_norm))
        close_cv.bind("<Button-1>", lambda _e: _close(False))

        tk.Frame(inner, bg=DIVIDER, height=1).pack(fill="x")

        # ── Rodapé (Valor parcial + CANCELAR (ESC) + CONFIRMAR (F4)) ─────────
        footer_wrap = tk.Frame(inner, bg=HDR_BG, height=FTR_H + 1)
        footer_wrap.pack(side="bottom", fill="x")
        footer_wrap.pack_propagate(False)
        tk.Frame(footer_wrap, bg=DIVIDER, height=1).pack(fill="x")

        footer = tk.Frame(footer_wrap, bg=HDR_BG, height=FTR_H)
        footer.pack(fill="x")
        footer.pack_propagate(False)

        ftr_left = tk.Frame(footer, bg=HDR_BG, width=SIDEBAR_W)
        ftr_left.pack(side="left", fill="y")
        ftr_left.pack_propagate(False)

        tk.Frame(footer, bg=DIVIDER, width=1).pack(side="left", fill="y")

        tk.Label(
            ftr_left, text="Valor parcial:", font=_get_font(8.8),
            fg=TEXT_MUTED, bg=HDR_BG, bd=0, anchor="w",
        ).pack(fill="x", padx=(16, 0), pady=(8, 0))

        def _fmt_price(p):
            return f"R$ {p:.2f}".replace(".", ",")

        lbl_vp_val = tk.Label(
            ftr_left, text=_fmt_price(preco_unit * qty_val[0]),
            font=_get_font(12, "bold"), fg=TEXT_DARK, bg=HDR_BG, bd=0, anchor="w",
        )
        lbl_vp_val.pack(fill="x", padx=(16, 0), pady=(0, 6))

        ftr_right = tk.Frame(footer, bg=HDR_BG)
        ftr_right.pack(side="left", fill="both", expand=True)
        ftr_right.columnconfigure(0, weight=1, uniform="ed_foot")
        ftr_right.columnconfigure(1, weight=1, uniform="ed_foot")
        ftr_right.rowconfigure(0, weight=1)

        cancel_cv = tk.Canvas(ftr_right, height=FTR_H, bg=HDR_BG, bd=0, highlightthickness=0, cursor="hand2")
        cancel_cv.grid(row=0, column=0, sticky="nsew")

        def _draw_cancel(_e=None):
            cw = int(cancel_cv.winfo_width() or 260)
            ch = int(cancel_cv.winfo_height() or FTR_H)
            cancel_cv.delete("all")
            cancel_cv.create_text(
                cw / 2.0, ch / 2.0, text="CANCELAR (ESC)",
                font=_get_font(9.8, "bold"), fill="#334155", anchor="center",
            )

        cancel_cv.bind("<Configure>", _draw_cancel)
        cancel_cv.bind("<Enter>", lambda _e: cancel_cv.configure(bg="#EFECE3"))
        cancel_cv.bind("<Leave>", lambda _e: cancel_cv.configure(bg=HDR_BG))
        cancel_cv.bind("<Button-1>", lambda _e: _close(False))

        ok_cv = tk.Canvas(ftr_right, height=FTR_H, bg=BRAND, bd=0, highlightthickness=0, cursor="hand2")
        ok_cv.grid(row=0, column=1, sticky="nsew")

        def _draw_ok(_e=None):
            cw = int(ok_cv.winfo_width() or 260)
            ch = int(ok_cv.winfo_height() or FTR_H)
            ok_cv.delete("all")
            ok_cv.create_text(
                cw / 2.0, ch / 2.0, text="CONFIRMAR (F4)",
                font=_get_font(9.8, "bold"), fill="#FFFFFF", anchor="center",
            )

        ok_cv.bind("<Configure>", _draw_ok)
        ok_cv.bind("<Enter>", lambda _e: ok_cv.configure(bg=BRAND_HOV))
        ok_cv.bind("<Leave>", lambda _e: ok_cv.configure(bg=BRAND))
        ok_cv.bind("<Button-1>", lambda _e: _close(True))

        # ── Corpo ─────────────────────────────────────────────────────────────
        body = tk.Frame(inner, bg=HDR_BG)
        body.pack(fill="both", expand=True)

        sidebar = tk.Frame(body, bg=SIDE_BG, width=SIDEBAR_W)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        tk.Frame(body, bg=DIVIDER, width=1).pack(side="left", fill="y")

        # Tab "Observações" em azul da marca
        tab_obs = tk.Frame(sidebar, bg=BRAND, height=46, cursor="hand2")
        tab_obs.pack(side="top", fill="x")
        tab_obs.pack_propagate(False)
        tk.Label(
            tab_obs, text="Observa\u00e7\u00f5es",
            font=_get_font(10.2, "bold"), fg="#FFFFFF", bg=BRAND, bd=0,
        ).pack(side="left", padx=(16, 0))
        tk.Label(
            tab_obs, text="\u203a",
            font=_get_font(12, "bold"), fg="#FFFFFF", bg=BRAND, bd=0,
        ).pack(side="right", padx=(0, 14))

        # Caixa de quantidade no fundo da sidebar
        qty_box = tk.Frame(sidebar, bg=HDR_BG, height=56)
        qty_box.pack(side="bottom", fill="x")
        qty_box.pack_propagate(False)
        tk.Frame(sidebar, bg=DIVIDER, height=1).pack(side="bottom", fill="x")

        def _make_circle_btn(parent, symbol, fill_n, fill_h, bd_n, bd_h, fg_col, on_click):
            S = 30
            cv = tk.Canvas(parent, width=S, height=S, bg=HDR_BG, bd=0, highlightthickness=0, cursor="hand2")
            sc = 4
            SS = S * sc

            def _make_img(fhex, bhex):
                im = Image.new("RGBA", (SS, SS), _hex_to_rgba(HDR_BG))
                d = ImageDraw.Draw(im)
                d.ellipse([sc // 2, sc // 2, SS - 1 - sc // 2, SS - 1 - sc // 2], fill=_hex_to_rgba(fhex), outline=_hex_to_rgba(bhex), width=sc)
                lw = max(2, int(round(1.6 * sc)))
                mid = SS / 2.0
                arm = int(round(4.5 * sc))
                scol = _hex_to_rgba(fg_col)
                d.line([(mid - arm, mid), (mid + arm, mid)], fill=scol, width=lw)
                if symbol == "+":
                    d.line([(mid, mid - arm), (mid, mid + arm)], fill=scol, width=lw)
                return ImageTk.PhotoImage(im.resize((S, S), Image.Resampling.LANCZOS), master=cv)

            im_n = _make_img(fill_n, bd_n)
            im_h = _make_img(fill_h, bd_h)
            cv._refs = (im_n, im_h)
            bid = cv.create_image(0, 0, image=im_n, anchor="nw")
            cv.bind("<Enter>", lambda _e: cv.itemconfigure(bid, image=im_h))
            cv.bind("<Leave>", lambda _e: cv.itemconfigure(bid, image=im_n))
            cv.bind("<Button-1>", lambda _e: on_click())
            return cv

        def _fmt_qty(q):
            return _format_qty(q, unidade)

        lbl_qty_disp = tk.Label(
            qty_box, text=_fmt_qty(qty_val[0]),
            font=_get_font(10.5, "bold"), fg=TEXT_DARK, bg=HDR_BG, bd=0, cursor="hand2",
        )

        def _update_qty_display():
            lbl_qty_disp.configure(text=_fmt_qty(qty_val[0]))
            lbl_vp_val.configure(text=_fmt_price(preco_unit * qty_val[0]))

        def _on_minus():
            step = 0.1 if unidade.lower() == "kg" else 1.0
            qty_val[0] = round(qty_val[0] - step, 3) if qty_val[0] > step else step
            _update_qty_display()

        def _on_plus():
            step = 0.1 if unidade.lower() == "kg" else 1.0
            qty_val[0] = round(qty_val[0] + step, 3)
            _update_qty_display()

        btn_minus = _make_circle_btn(qty_box, "-", TILE_BG, "#EFECE3", TILE_BD, "#C5BFB4", TEXT_DARK, _on_minus)
        btn_minus.pack(side="left", padx=(14, 4))
        lbl_qty_disp.pack(side="left", fill="both", expand=True)
        btn_plus = _make_circle_btn(qty_box, "+", BRAND, BRAND_HOV, BRAND, BRAND_HOV, "#FFFFFF", _on_plus)
        btn_plus.pack(side="right", padx=(4, 14))

        def _edit_qty_inline(_=None):
            dlg_entry = tk.Entry(qty_box, font=_get_font(10, "bold"), justify="center", bd=1, relief="solid")
            dlg_entry.insert(0, _format_qty(qty_val[0], unidade, include_unit=False))
            dlg_entry.place(relx=0.25, rely=0.18, relwidth=0.5, relheight=0.64)
            dlg_entry.focus_set()
            dlg_entry.select_range(0, "end")

            def _commit_entry(_=None):
                val_s = dlg_entry.get().replace(",", ".").strip()
                try:
                    new_q = float(val_s)
                    if new_q > 0:
                        qty_val[0] = new_q
                        _update_qty_display()
                except ValueError:
                    pass
                try:
                    dlg_entry.destroy()
                except Exception:
                    pass

            dlg_entry.bind("<Return>", _commit_entry)
            dlg_entry.bind("<KP_Enter>", _commit_entry)
            dlg_entry.bind("<FocusOut>", lambda _: _commit_entry())
            dlg_entry.bind("<Escape>", lambda _: dlg_entry.destroy())

        lbl_qty_disp.bind("<Button-1>", _edit_qty_inline)

        # ── Área direita: título do produto e campo de observação ────────────
        content = tk.Frame(body, bg=HDR_BG)
        content.pack(side="left", fill="both", expand=True, padx=(24, 28), pady=24)

        tk.Label(
            content, text=f"{index + 1}\u00ba Produto",
            font=_get_font(10.5, "bold"), fg=TEXT_DARK, bg=HDR_BG, bd=0, anchor="w",
        ).pack(fill="x")

        obs_container = tk.Frame(content, bg=HDR_BG)
        obs_container.pack(fill="x", pady=(10, 0))

        initial_obs = str(item.get("observacao") or "").strip()
        txt_obs = tk.Entry(
            obs_container,
            font=_get_font(10.5),
            fg=TEXT_DARK,
            bg=HDR_BG,
            bd=0,
            relief="flat",
            highlightthickness=0,
            insertbackground=BRAND,
        )
        if initial_obs:
            txt_obs.insert(0, initial_obs)
        txt_obs.pack(fill="x", ipady=6)

        lbl_obs_ph = tk.Label(
            obs_container,
            text="Digite a observa\u00e7\u00e3o...",
            font=_get_font(10.5),
            fg="#94A3B8",
            bg=HDR_BG,
            bd=0,
            anchor="w",
            cursor="xterm",
        )
        lbl_obs_ph.bind("<Button-1>", lambda _e: txt_obs.focus_set())

        line_bot = tk.Frame(obs_container, bg="#CBD5E1", height=1)
        line_bot.pack(fill="x")

        def _sync_obs_ph(_e=None):
            if txt_obs.get():
                lbl_obs_ph.place_forget()
            else:
                lbl_obs_ph.place(x=0, y=6)

        def _on_obs_focus_in(_):
            line_bot.configure(bg=BRAND, height=2)

        def _on_obs_focus_out(_):
            line_bot.configure(bg="#CBD5E1", height=1)

        _sync_obs_ph()
        txt_obs.bind("<FocusIn>", _on_obs_focus_in)
        txt_obs.bind("<FocusOut>", _on_obs_focus_out)
        txt_obs.bind("<KeyRelease>", _sync_obs_ph)
        txt_obs.bind("<<Paste>>", lambda _e: popup.after_idle(_sync_obs_ph))

        for w_bind in (popup, txt_obs):
            w_bind.bind("<Escape>", lambda e: (_close(False), "break")[1])
            w_bind.bind("<F4>", lambda e: (_close(True), "break")[1])
            w_bind.bind("<Return>", lambda e: (_close(True), "break")[1])
            w_bind.bind("<KP_Enter>", lambda e: (_close(True), "break")[1])

        present_rounded_popup(
            popup, root, rx, ry, POP_W, POP_H,
            radius=RADIUS, scrim=scrim, shadow=sh_mgr, focus_pop=True, focus_widget=txt_obs,
        )

    @staticmethod
    def _calc_rule_discount_rs(rule: dict | None, preco_unit: float, quantidade: float) -> float:
        if not isinstance(rule, dict):
            return 0.0
        p_u = max(0.0, float(preco_unit or 0.0))
        qtd = max(0.0, float(quantidade or 0.0))
        valor_orig = round(p_u * qtd, 2)
        if valor_orig <= 0.0:
            return 0.0
        val = max(0.0, float(rule.get("valor") or 0.0))
        if rule.get("tipo") == "rs":
            if rule.get("por_unidade"):
                return round(min(valor_orig, min(p_u, val) * qtd), 2)
            return round(min(valor_orig, val), 2)
        return round(min(valor_orig, valor_orig * val / 100.0), 2)

    def _recalc_item_discount(self, item: dict):
        """Recalcula o desconto do item conforme sua regra/cupom e quantidade atual."""
        rule = item.get("_disc_rule")
        p_u = max(0.0, float(item.get("preco") or 0.0))
        qtd = max(0.0, float(item.get("quantidade") or 0.0))
        valor_orig = round(p_u * qtd, 2)
        if isinstance(rule, dict):
            item["desconto"] = self._calc_rule_discount_rs(rule, p_u, qtd)
        else:
            item["desconto"] = round(min(valor_orig, max(0.0, float(item.get("desconto") or 0.0))), 2)
        item["total"] = round(max(0.0, valor_orig - float(item.get("desconto") or 0.0)), 2)

    def _on_product_card_click(self, prod: dict):
        """Adiciona o produto clicado ao carrinho ou incrementa se já existir."""
        disp_nome = prod.get("nome_curto", prod["nome"])
        qtd = getattr(self, "_pending_quantity", None) or 1.0
        self._set_pending_quantity(None)

        eff_preco = self._get_prod_preco_cliente(prod)
        prod_eff = {**prod, "preco": eff_preco}

        for item in self.cart_items:
            if item.get("codigo") == prod.get("codigo") or item["id"] == prod["id"]:
                item["quantidade"] += qtd
                if not item.get("_manual_preco"):
                    item["preco"] = eff_preco
                if item.get("_disc_rule") is None:
                    auto_d = get_best_auto_discount_for_product(
                        getattr(self, "cliente_nome", ""), prod_eff, quantidade=item["quantidade"]
                    )
                    if auto_d is not None:
                        item["_disc_rule"] = {
                            "nome": auto_d["nome"],
                            "sub": auto_d["sub"],
                            "tipo": auto_d["tipo"],
                            "valor": auto_d["valor"],
                            "por_unidade": auto_d["por_unidade"],
                            "auto_cliente": True,
                        }
                self._recalc_item_discount(item)
                self._refresh_cart_table()
                return

        auto_d = get_best_auto_discount_for_product(
            getattr(self, "cliente_nome", ""), prod_eff, quantidade=qtd
        )
        disc_rule = None
        desc_v = 0.0
        if auto_d is not None:
            disc_rule = {
                "nome": auto_d["nome"],
                "sub": auto_d["sub"],
                "tipo": auto_d["tipo"],
                "valor": auto_d["valor"],
                "por_unidade": auto_d["por_unidade"],
                "auto_cliente": True,
            }
            desc_v = float(auto_d["desconto_total"])

        new_item = {
            "id": prod["id"],
            "codigo": prod.get("codigo", prod["id"]),
            "nome": prod["nome"],
            "nome_curto": disp_nome,
            "preco": eff_preco,
            "quantidade": qtd,
            "unidade": prod.get("unidade", "Un"),
            "desconto": desc_v,
            "total": max(0.0, (eff_preco * qtd) - desc_v),
        }
        if disc_rule is not None:
            new_item["_disc_rule"] = disc_rule
        self.cart_items.append(new_item)
        self._refresh_cart_table()

    def _get_active_item_discounts(self, prod_id, item: dict) -> list[dict]:
        """Reúne os descontos/cupons ativos aplicáveis ao produto selecionado e ao cliente ativo."""
        out: list[dict] = []
        prod_data = next((p for p in get_all_produtos() if p.get("id") == prod_id), {})
        for d in (prod_data.get("descontos", []) or []):
            if isinstance(d, dict):
                out.append({
                    "nome": str(d.get("nome") or "Desconto"),
                    "sub": "",
                    "tipo": "rs" if d.get("tipo") == "rs" else "pct",
                    "valor": float(d.get("valor") or 0.0),
                    "por_unidade": True,
                })

        cli_nome = getattr(self, "cliente_nome", "")
        try:
            cupons = get_all_cupons()
        except Exception:
            cupons = []

        for cup in cupons:
            if not isinstance(cup, dict) or not cup.get("ativo", False):
                continue
            if not cupom_matches_cliente(cup, cli_nome):
                continue
            if not cupom_applies_to_product(cup, prod_id, item.get("codigo")):
                continue
            tipo = "rs" if "fixo" in str(cup.get("tipo") or "").lower() else "pct"
            val = float(cup.get("valor") or 0.0)
            if val <= 0:
                continue
            codigo = str(cup.get("codigo") or cup.get("descricao") or "DESCONTO").strip()
            desc_txt = str(cup.get("descricao") or "").strip()
            out.append({
                "nome": codigo,
                "sub": desc_txt,
                "tipo": tipo,
                "valor": val,
                "por_unidade": cupom_is_per_unit(cup),
            })
        return out

    def _open_discount_modal(self, item_index: int):
        """Popup moderno de Desconto com seletor para descontos ativos."""
        if self._app and hasattr(self._app, "current_user_has_permission") and not self._app.current_user_has_permission("descontos"):
            if hasattr(self._app, "show_toast"):
                self._app.show_toast("Sem permissão para aplicar descontos.")
            return
        if self._raise_existing_popup("_disc_popup", "_disc_scrim"):
            return

        if not (0 <= item_index < len(self.cart_items)):
            return

        item = self.cart_items[item_index]
        preco_unit = float(item["preco"])
        quantidade = float(item["quantidade"])
        valor_orig = preco_unit * quantidade
        desc_atual = float(item.get("desconto", 0.0) or 0.0)
        prod_id = item.get("id")
        descontos = self._get_active_item_discounts(prod_id, item)

        def _calc_rs(d):
            return self._calc_rule_discount_rs(d, preco_unit, quantidade)

        def _fmt(v):
            return f"{v:.2f}".replace(".", ",")

        def _fmtv(v):
            return f"R$ {_fmt(v)}"

        POP_W, POP_H = 490, 294
        RADIUS = 16
        HDR_H = 58
        FTR_H = 54
        BG = "#FFFFFF"
        TILE_BG = "#FAF8F4"
        TILE_BD = "#DDD8CE"
        DIVIDER = "#E3E0D7"
        BRAND = "#0B1B33"
        BRAND_HOV = "#162B4E"
        TEXT_DARK = "#0F172A"
        TEXT_MUTED = "#64748B"

        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx() + (root.winfo_width() - POP_W) // 2
        ry = root.winfo_rooty() + (root.winfo_height() - POP_H) // 2

        _close_ref = [None]

        popup = tk.Toplevel(self)
        popup.withdraw()
        self._disc_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg=BG)
        popup.geometry(f"{POP_W}x{POP_H}+{rx}+{ry}")
        popup.transient(root)
        _set_win32_owner(popup, root)

        sh_mgr = _LayeredPopupShadow(popup, root)
        self._disc_shadow = sh_mgr

        selected = [None]
        if desc_atual > 0:
            for d in descontos:
                if abs(_calc_rs(d) - desc_atual) < 0.01:
                    selected[0] = d
                    break

        dropdown = [None]
        dd_shadow = [None]
        sel_state = {"open": False, "hover": False}

        def _close_dropdown():
            sel_state["open"] = False
            if dd_shadow[0] is not None:
                try:
                    dd_shadow[0].destroy()
                except Exception:
                    pass
                dd_shadow[0] = None
            if dropdown[0] and dropdown[0].winfo_exists():
                try:
                    dropdown[0].destroy()
                except Exception:
                    pass
            dropdown[0] = None
            _redraw_selector()

        def _cleanup_disc_overlay():
            try:
                if getattr(self, "_disc_shadow", None) is not None:
                    self._disc_shadow.destroy()
            except Exception:
                pass
            self._disc_shadow = None
            try:
                if hasattr(self, "_disc_scrim") and self._disc_scrim and self._disc_scrim.winfo_exists():
                    self._disc_scrim.destroy()
            except Exception:
                pass
            self._disc_scrim = None

        def _close(save=False):
            if getattr(self, "_disc_popup", None) is None:
                return
            self._disc_popup = None
            _close_dropdown()
            if save:
                if selected[0] is not None:
                    self.cart_items[item_index]["_disc_rule"] = {
                        **selected[0],
                        "auto_cliente": False,
                    }
                    desc_val = _calc_rs(selected[0])
                else:
                    self.cart_items[item_index].pop("_disc_rule", None)
                    desc_val = 0.0
                self.cart_items[item_index]["desconto"] = desc_val
                self.cart_items[item_index]["total"] = max(0.0, valor_orig - desc_val)
                self._refresh_cart_table()
            try:
                popup.destroy()
            except Exception:
                pass
            _cleanup_disc_overlay()
            self._schedule_modal_refocus()

        _close_ref[0] = _close
        scrim = self._create_modal_scrim(lambda: _close(False))
        self._disc_scrim = scrim
        popup.protocol("WM_DELETE_WINDOW", lambda: _close(False))

        shell = tk.Frame(popup, bg=DIVIDER, bd=0)
        shell.pack(fill="both", expand=True)
        inner = tk.Frame(shell, bg=BG, bd=0)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── Cabeçalho ─────────────────────────────────────────────────────────
        header = tk.Frame(inner, bg=BG, height=HDR_H)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(
            header, text="Desconto", font=_get_font(13, "bold"),
            fg=TEXT_DARK, bg=BG, bd=0,
        ).pack(side="left", padx=(22, 0))

        close_cv = tk.Canvas(header, width=68, height=34, bg=BG, bd=0, highlightthickness=0, cursor="hand2")
        close_cv.pack(side="right", padx=20)
        close_norm = _make_box_img(68, 34, 9, _hex_to_rgba(TILE_BG), _hex_to_rgba(TILE_BD), 1.0, master=close_cv)
        close_hov = _make_box_img(68, 34, 9, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#B8B3A8"), 1.0, master=close_cv)
        popup._close_refs = (close_norm, close_hov)
        cbg_id = close_cv.create_image(0, 0, image=close_norm, anchor="nw")
        close_cv.create_text(34, 17, text="Fechar", font=_get_font(9, "bold"), fill=TEXT_DARK, anchor="center")
        close_cv.bind("<Enter>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_hov))
        close_cv.bind("<Leave>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_norm))
        close_cv.bind("<Button-1>", lambda _e: _close(False))

        tk.Frame(inner, bg=DIVIDER, height=1).pack(fill="x")

        # ── Rodapé dividido ───────────────────────────────────────────────────
        footer_wrap = tk.Frame(inner, bg=BG, height=FTR_H + 1)
        footer_wrap.pack(side="bottom", fill="x")
        footer_wrap.pack_propagate(False)
        tk.Frame(footer_wrap, bg=DIVIDER, height=1).pack(fill="x")

        footer = tk.Frame(footer_wrap, bg=BG, height=FTR_H)
        footer.pack(fill="x")
        footer.pack_propagate(False)
        footer.columnconfigure(0, weight=1, uniform="disc_foot")
        footer.columnconfigure(1, weight=1, uniform="disc_foot")
        footer.rowconfigure(0, weight=1)

        cancel_cv = tk.Canvas(footer, height=FTR_H, bg=BG, bd=0, highlightthickness=0, cursor="hand2")
        cancel_cv.grid(row=0, column=0, sticky="nsew")

        def _draw_cancel(_e=None):
            cw = int(cancel_cv.winfo_width() or (POP_W // 2))
            ch = int(cancel_cv.winfo_height() or FTR_H)
            cancel_cv.delete("all")
            cancel_cv.create_text(
                cw / 2.0, ch / 2.0, text="CANCELAR (ESC)",
                font=_get_font(9.8, "bold"), fill="#334155", anchor="center",
            )

        cancel_cv.bind("<Configure>", _draw_cancel)
        cancel_cv.bind("<Enter>", lambda _e: cancel_cv.configure(bg="#EFECE3"))
        cancel_cv.bind("<Leave>", lambda _e: cancel_cv.configure(bg=BG))
        cancel_cv.bind("<Button-1>", lambda _e: _close(False))

        ok_cv = tk.Canvas(footer, height=FTR_H, bg=BRAND, bd=0, highlightthickness=0, cursor="hand2")
        ok_cv.grid(row=0, column=1, sticky="nsew")

        def _draw_ok(_e=None):
            cw = int(ok_cv.winfo_width() or (POP_W // 2))
            ch = int(ok_cv.winfo_height() or FTR_H)
            ok_cv.delete("all")
            ok_cv.create_text(
                cw / 2.0, ch / 2.0, text="CONFIRMAR (ENTER)",
                font=_get_font(9.8, "bold"), fill="#FFFFFF", anchor="center",
            )

        ok_cv.bind("<Configure>", _draw_ok)
        ok_cv.bind("<Enter>", lambda _e: ok_cv.configure(bg=BRAND_HOV))
        ok_cv.bind("<Leave>", lambda _e: ok_cv.configure(bg=BRAND))
        ok_cv.bind("<Button-1>", lambda _e: _close(True))

        # ── Corpo ─────────────────────────────────────────────────────────────
        body = tk.Frame(inner, bg=BG)
        body.pack(fill="both", expand=True, padx=24, pady=(18, 12))

        vo = tk.Frame(body, bg=BG)
        vo.pack(fill="x", pady=(0, 12))
        tk.Label(vo, text="Valor original", font=_get_font(11), fg=TEXT_MUTED, bg=BG, bd=0, anchor="w").pack(side="left")
        tk.Label(vo, text=_fmtv(valor_orig), font=_get_font(11.5, "bold"), fg=TEXT_DARK, bg=BG, bd=0, anchor="e").pack(side="right")

        ds = tk.Frame(body, bg=BG)
        ds.pack(fill="x", pady=(0, 14))
        tk.Label(ds, text="Desconto", font=_get_font(11), fg=TEXT_MUTED, bg=BG, bd=0, anchor="w").pack(side="left")

        SEL_W, SEL_H = 248, 40
        sel_cv = tk.Canvas(ds, width=SEL_W, height=SEL_H, bg=BG, bd=0, highlightthickness=0, cursor="hand2")
        sel_cv.pack(side="right")

        sel_box_norm = _make_box_img(SEL_W, SEL_H, 10, (255, 255, 255, 255), _hex_to_rgba("#CBD5E1"), 1.0, master=sel_cv)
        sel_box_act = _make_box_img(SEL_W, SEL_H, 10, (255, 255, 255, 255), _hex_to_rgba(BRAND), 1.4, master=sel_cv)

        # Chevron para baixo 4x LANCZOS
        sc = 4
        cw_ch, ch_ch = 12, 8
        cim = Image.new("RGBA", (cw_ch * sc, ch_ch * sc), (0, 0, 0, 0))
        cd = ImageDraw.Draw(cim)
        cd.line(
            [(2 * sc, 2 * sc), (cw_ch * sc / 2.0, 6 * sc), ((cw_ch - 2) * sc, 2 * sc)],
            fill=_hex_to_rgba("#475569"), width=max(2, int(round(1.5 * sc))), joint="curve",
        )
        chev_img = ImageTk.PhotoImage(cim.resize((cw_ch, ch_ch), Image.Resampling.LANCZOS), master=sel_cv)
        popup._disc_sel_refs = (sel_box_norm, sel_box_act, chev_img)

        def _sel_label_text() -> str:
            if selected[0] is None:
                return "Selecionar desconto..."
            d = selected[0]
            dr = _calc_rs(d)
            if d["tipo"] == "rs":
                return f"{d['nome']}  (- R$ {_fmt(dr)})"
            val_pct = f"{d['valor']:.0f}%" if float(d["valor"]).is_integer() else f"{_fmt(d['valor'])}%"
            return f"{d['nome']}  (-{val_pct})"

        def _redraw_selector():
            if not sel_cv.winfo_exists():
                return
            sel_cv.delete("all")
            active = sel_state["open"] or sel_state["hover"]
            sel_cv.create_image(0, 0, image=sel_box_act if active else sel_box_norm, anchor="nw")
            txt = _sel_label_text()
            if len(txt) > 25:
                txt = txt[:23] + "..."
            sel_cv.create_text(
                14, SEL_H / 2.0,
                text=txt,
                font=_get_font(9.8, "bold" if selected[0] else "normal"),
                fill=TEXT_DARK if selected[0] else "#64748B",
                anchor="w",
            )
            sel_cv.create_image(SEL_W - 14, SEL_H / 2.0, image=chev_img, anchor="e")

        tk.Frame(body, bg=DIVIDER, height=1).pack(fill="x", pady=(0, 12))

        vff = tk.Frame(body, bg=BG)
        vff.pack(fill="x")
        tk.Label(vff, text="Valor final", font=_get_font(11), fg=TEXT_MUTED, bg=BG, bd=0, anchor="w").pack(side="left")
        vf_init = max(0.0, valor_orig - (_calc_rs(selected[0]) if selected[0] else 0.0))
        lbl_v = tk.Label(vff, text=_fmtv(vf_init), font=_get_font(14, "bold"), fg=BRAND, bg=BG, bd=0, anchor="e")
        lbl_v.pack(side="right")

        def _update_vf():
            desc_v = _calc_rs(selected[0]) if selected[0] else 0.0
            vf = max(0.0, valor_orig - desc_v)
            lbl_v.configure(text=_fmtv(vf))
            _redraw_selector()

        def _open_dropdown():
            if dropdown[0] and dropdown[0].winfo_exists():
                _close_dropdown()
                return
            sel_cv.update_idletasks()
            ax = sel_cv.winfo_rootx()
            ay = sel_cv.winfo_rooty() + sel_cv.winfo_height() + 4
            DW = SEL_W
            entries = list(descontos)
            if selected[0] is not None or desc_atual > 0:
                entries.append(None)  # opção para remover desconto

            ITEM_H = 44
            VISI = min(max(1, len(entries)), 5)
            DH = 2 + (44 if not entries else VISI * ITEM_H)

            dd = tk.Toplevel(popup)
            dd.withdraw()
            dropdown[0] = dd
            popup._disc_dd = dd
            dd.overrideredirect(True)
            dd.configure(bg=BG)
            dd.geometry(f"{DW}x{DH}+{ax}+{ay}")
            dd.transient(popup)
            _set_win32_owner(dd, popup)

            d_sh = _LayeredPopupShadow(dd, popup)
            dd_shadow[0] = d_sh

            dd_shell = tk.Frame(dd, bg=DIVIDER, bd=0)
            dd_shell.pack(fill="both", expand=True)
            dd_in = tk.Frame(dd_shell, bg=BG, bd=0)
            dd_in.pack(fill="both", expand=True, padx=1, pady=1)

            def _pick(d):
                selected[0] = d
                _update_vf()
                _close_dropdown()

            if not entries:
                tk.Label(
                    dd_in, text="Nenhum desconto ativo.",
                    font=_get_font(9.5), fg=TEXT_MUTED, bg=BG, bd=0,
                ).pack(expand=True)
            else:
                for idx_e, d in enumerate(entries):
                    if idx_e > 0:
                        tk.Frame(dd_in, bg="#EFECE5", height=1).pack(fill="x")
                    is_sel = (d == selected[0])
                    base_bg = "#EDF3FB" if is_sel else BG
                    rf = tk.Frame(dd_in, bg=base_bg, height=ITEM_H - (1 if idx_e > 0 else 0), cursor="hand2")
                    rf.pack(fill="x")
                    rf.pack_propagate(False)

                    if d is None:
                        ln = tk.Label(rf, text="Sem desconto", font=_get_font(9.5), fg=TEXT_MUTED, bg=base_bg, bd=0, anchor="w")
                        ln.pack(side="left", padx=12, fill="y")
                        lv = tk.Label(rf, text="R$ 0,00", font=_get_font(9.2), fg=TEXT_MUTED, bg=base_bg, bd=0, anchor="e")
                        lv.pack(side="right", padx=12, fill="y")
                    else:
                        dr = _calc_rs(d)
                        ln = tk.Label(rf, text=d["nome"], font=_get_font(9.5, "bold"), fg=TEXT_DARK, bg=base_bg, bd=0, anchor="w")
                        ln.pack(side="left", padx=(12, 6), fill="y")
                        if d["tipo"] == "rs":
                            if d.get("por_unidade") and quantidade > 1:
                                vt = f"- R$ {_fmt(dr)} ({_fmt(d['valor'])}/un)"
                            else:
                                vt = f"- R$ {_fmt(dr)}"
                        else:
                            val_pct = f"{d['valor']:.0f}%" if float(d["valor"]).is_integer() else f"{_fmt(d['valor'])}%"
                            vt = f"-{val_pct}  (-R$ {_fmt(dr)})"
                        lv = tk.Label(rf, text=vt, font=_get_font(9.0, "bold"), fg=BRAND, bg=base_bg, bd=0, anchor="e")
                        lv.pack(side="right", padx=(4, 12), fill="y")

                    def _on_e(_e=None, f=rf, a=ln, b=lv, sel=is_sel):
                        hc = "#E4ECF7" if sel else TILE_BG
                        f.configure(bg=hc); a.configure(bg=hc); b.configure(bg=hc)

                    def _on_l(_e=None, f=rf, a=ln, b=lv, bg=base_bg):
                        f.configure(bg=bg); a.configure(bg=bg); b.configure(bg=bg)

                    for w_item in (rf, ln, lv):
                        w_item.bind("<Enter>", _on_e)
                        w_item.bind("<Leave>", _on_l)
                        w_item.bind("<Button-1>", lambda _e, _d=d: _pick(_d))

            sel_state["open"] = True
            _redraw_selector()
            present_rounded_popup(dd, popup, ax, ay, DW, DH, radius=10, shadow=d_sh, focus_pop=True)
            dd.bind("<Escape>", lambda _e: _close_dropdown())
            dd.bind("<FocusOut>", lambda _e: popup.after(100, lambda: _close_dropdown() if dropdown[0] and not dd.focus_get() else None))

        sel_cv.bind("<Enter>", lambda _e: (sel_state.__setitem__("hover", True), _redraw_selector()))
        sel_cv.bind("<Leave>", lambda _e: (sel_state.__setitem__("hover", False), _redraw_selector()))
        sel_cv.bind("<Button-1>", lambda _e: _open_dropdown())

        _redraw_selector()

        def _on_key(e):
            k = e.keysym
            if k in ("Return", "KP_Enter"):
                _close(True)
                return "break"
            if k == "Escape":
                _close(False)
                return "break"

        popup.bind("<Key>", _on_key)
        popup.bind("<Escape>", lambda e: (_close(False), "break")[1])
        popup.bind("<Return>", lambda e: (_close(True), "break")[1])
        popup.bind("<KP_Enter>", lambda e: (_close(True), "break")[1])

        present_rounded_popup(
            popup, root, rx, ry, POP_W, POP_H,
            radius=RADIUS, scrim=scrim, shadow=sh_mgr, focus_pop=True,
        )


    def _schedule_modal_refocus(self):
        """Devolve foco ao campo de busca apenas se nenhum modal estiver aberto."""
        def _has_open_modal() -> bool:
            return any(
                getattr(self, a, None) is not None
                for a in ("_obs_popup", "_qty_popup", "_abandon_popup", "_cfg_popup", "_edit_popup", "_disc_popup")
            )

        def _refocus():
            try:
                if _has_open_modal():
                    return
                r = self.winfo_toplevel()
                if r and r.winfo_exists():
                    r.lift()
                    r.focus_force()
                if hasattr(self, "_entry_search") and self._entry_search.winfo_exists():
                    self._entry_search.focus_set()
                else:
                    self.focus_set()
            except Exception:
                pass

        self.after(20, _refocus)
        self.after(
            60,
            lambda: (self.winfo_toplevel().focus_force(), self._entry_search.focus_set())
            if (not _has_open_modal() and hasattr(self, "_entry_search") and self._entry_search.winfo_exists())
            else None,
        )

    def _open_qty_modal(self, target_item_index=None):
        """Popup moderno de Quantidade com numpad."""
        if self._raise_existing_popup("_qty_popup", "_qty_scrim"):
            return

        POP_W, POP_H = 440, 474
        RADIUS = 16
        HDR_H = 58
        FTR_H = 54
        HDR_BG = "#FFFFFF"
        BODY_BG = "#FAF8F4"
        DIVIDER = "#E3E0D7"
        KEY_BG = "#ECEAE2"
        KEY_HOV = "#E2DFD5"
        KEY_BD = "#E2DFD5"
        TILE_BG = "#FAF8F4"
        TILE_BD = "#DDD8CE"
        BRAND = "#0B1B33"
        BRAND_HOV = "#162B4E"
        TEXT_DARK = "#0F172A"

        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx() + (root.winfo_width() - POP_W) // 2
        ry = root.winfo_rooty() + (root.winfo_height() - POP_H) // 2

        popup = tk.Toplevel(self)
        popup.withdraw()
        self._qty_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg=BODY_BG)
        popup.geometry(f"{POP_W}x{POP_H}+{rx}+{ry}")
        popup.transient(root)
        _set_win32_owner(popup, root)

        sh_mgr = _LayeredPopupShadow(popup, root)
        self._qty_shadow = sh_mgr

        # Determina unidade e quantidade inicial
        if target_item_index is not None and 0 <= target_item_index < len(self.cart_items):
            item = self.cart_items[target_item_index]
            unidade = item.get("unidade", "Un")
            init_val = item["quantidade"]
            qty_str = [str(int(init_val)) if init_val == int(init_val) else str(init_val).replace(".", ",")]
            _is_first_press = [True]
        else:
            unidade = "Un"
            pending = getattr(self, "_pending_quantity", None)
            if pending and pending > 0:
                qty_str = [str(int(pending)) if pending == int(pending) else str(pending).replace(".", ",")]
                _is_first_press = [True]
            else:
                qty_str = ["1"]
                _is_first_press = [True]

        def _cleanup_qty_overlay():
            try:
                if getattr(self, "_qty_shadow", None) is not None:
                    self._qty_shadow.destroy()
            except Exception:
                pass
            self._qty_shadow = None
            try:
                if hasattr(self, "_qty_scrim") and self._qty_scrim and self._qty_scrim.winfo_exists():
                    self._qty_scrim.destroy()
            except Exception:
                pass
            self._qty_scrim = None

        def _close_qty(save=False):
            if getattr(self, "_qty_popup", None) is None:
                return
            self._qty_popup = None

            if save:
                raw = (qty_str[0] or "0").replace(",", ".")
                try:
                    val = float(raw)
                except ValueError:
                    val = 0.0

                if target_item_index is not None and 0 <= target_item_index < len(self.cart_items):
                    if val <= 0:
                        self.cart_items.pop(target_item_index)
                    else:
                        t_item = self.cart_items[target_item_index]
                        t_item["quantidade"] = val
                        t_item["total"] = max(0.0, (t_item["preco"] * val) - t_item.get("desconto", 0.0))
                    self._refresh_cart_table()
                else:
                    if val > 0:
                        self._set_pending_quantity(val)
                    else:
                        self._set_pending_quantity(None)

            try:
                popup.destroy()
            except Exception:
                pass
            _cleanup_qty_overlay()
            self._schedule_modal_refocus()

        scrim = self._create_modal_scrim(lambda: _close_qty(False))
        self._qty_scrim = scrim
        popup.protocol("WM_DELETE_WINDOW", lambda: _close_qty(False))

        # ── Estrutura externa com borda sutil 1px ─────────────────────────────
        shell = tk.Frame(popup, bg=DIVIDER, bd=0)
        shell.pack(fill="both", expand=True)
        inner = tk.Frame(shell, bg=BODY_BG, bd=0)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── Cabeçalho branco ──────────────────────────────────────────────────
        header = tk.Frame(inner, bg=HDR_BG, height=HDR_H)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text="Quantidade",
            font=_get_font(13, "bold"),
            fg=TEXT_DARK,
            bg=HDR_BG,
            bd=0,
        ).pack(side="left", padx=(22, 0))

        # Botão pill "Fechar" à direita
        close_cv = tk.Canvas(header, width=68, height=34, bg=HDR_BG, bd=0, highlightthickness=0, cursor="hand2")
        close_cv.pack(side="right", padx=20)
        close_norm = _make_box_img(68, 34, 9, _hex_to_rgba(TILE_BG), _hex_to_rgba(TILE_BD), 1.0, master=close_cv)
        close_hov = _make_box_img(68, 34, 9, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#B8B3A8"), 1.0, master=close_cv)
        popup._close_refs = (close_norm, close_hov)
        cbg_id = close_cv.create_image(0, 0, image=close_norm, anchor="nw")
        close_cv.create_text(34, 17, text="Fechar", font=_get_font(9, "bold"), fill=TEXT_DARK, anchor="center")
        close_cv.bind("<Enter>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_hov))
        close_cv.bind("<Leave>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_norm))
        close_cv.bind("<Button-1>", lambda _e: _close_qty(False))

        tk.Frame(inner, bg=DIVIDER, height=1).pack(fill="x")

        # ── Rodapé dividido (empacotado antes do corpo) ───────────────────────
        footer_wrap = tk.Frame(inner, bg=BODY_BG, height=FTR_H + 1)
        footer_wrap.pack(side="bottom", fill="x")
        footer_wrap.pack_propagate(False)
        tk.Frame(footer_wrap, bg=DIVIDER, height=1).pack(fill="x")

        footer = tk.Frame(footer_wrap, bg=HDR_BG, height=FTR_H)
        footer.pack(fill="x")
        footer.pack_propagate(False)
        footer.columnconfigure(0, weight=1, uniform="qty_foot")
        footer.columnconfigure(1, weight=1, uniform="qty_foot")
        footer.rowconfigure(0, weight=1)

        cancel_cv = tk.Canvas(footer, height=FTR_H, bg=HDR_BG, bd=0, highlightthickness=0, cursor="hand2")
        cancel_cv.grid(row=0, column=0, sticky="nsew")

        def _draw_cancel(_e=None):
            cw = int(cancel_cv.winfo_width() or (POP_W // 2))
            ch = int(cancel_cv.winfo_height() or FTR_H)
            cancel_cv.delete("all")
            cancel_cv.create_text(
                cw / 2.0, ch / 2.0,
                text="CANCELAR (ESC)",
                font=_get_font(9.8, "bold"),
                fill="#334155",
                anchor="center",
            )

        cancel_cv.bind("<Configure>", _draw_cancel)
        cancel_cv.bind("<Enter>", lambda _e: cancel_cv.configure(bg="#EFECE3"))
        cancel_cv.bind("<Leave>", lambda _e: cancel_cv.configure(bg=HDR_BG))
        cancel_cv.bind("<Button-1>", lambda _e: _close_qty(False))

        ok_cv = tk.Canvas(footer, height=FTR_H, bg=BRAND, bd=0, highlightthickness=0, cursor="hand2")
        ok_cv.grid(row=0, column=1, sticky="nsew")

        def _draw_ok(_e=None):
            cw = int(ok_cv.winfo_width() or (POP_W // 2))
            ch = int(ok_cv.winfo_height() or FTR_H)
            ok_cv.delete("all")
            ok_cv.create_text(
                cw / 2.0, ch / 2.0,
                text="CONFIRMAR (ENTER)",
                font=_get_font(9.8, "bold"),
                fill="#FFFFFF",
                anchor="center",
            )

        ok_cv.bind("<Configure>", _draw_ok)
        ok_cv.bind("<Enter>", lambda _e: ok_cv.configure(bg=BRAND_HOV))
        ok_cv.bind("<Leave>", lambda _e: ok_cv.configure(bg=BRAND))
        ok_cv.bind("<Button-1>", lambda _e: _close_qty(True))

        # ── Corpo ─────────────────────────────────────────────────────────────
        body = tk.Frame(inner, bg=BODY_BG)
        body.pack(fill="both", expand=True)

        def _update_display():
            val = qty_str[0] or "0"
            if "_disp_text_id" in locals_ref:
                disp_cv.itemconfigure(locals_ref["_disp_text_id"], text=val)

        locals_ref: dict[str, int] = {}

        def _press(digit):
            if _is_first_press[0]:
                _is_first_press[0] = False
                qty_str[0] = ""
            current = qty_str[0]
            if current == "0" and digit != ",":
                current = ""
            if digit == ",":
                if not current:
                    current = "0"
                if "," in current:
                    return
            if len(current.replace(",", "")) >= 6:
                return
            qty_str[0] = current + digit
            _update_display()

        def _backspace():
            _is_first_press[0] = False
            if len(qty_str[0]) > 1:
                qty_str[0] = qty_str[0][:-1]
            else:
                qty_str[0] = "0"
            _update_display()

        def _clear():
            _is_first_press[0] = False
            qty_str[0] = "0"
            _update_display()

        def _increment():
            _is_first_press[0] = False
            raw = (qty_str[0] or "0").replace(",", ".")
            try:
                v = float(raw)
            except ValueError:
                v = 0.0
            v += 1.0
            qty_str[0] = str(int(v)) if v.is_integer() else f"{v:.3f}".rstrip("0").rstrip(".").replace(".", ",")
            _update_display()

        def _decrement():
            _is_first_press[0] = False
            raw = (qty_str[0] or "0").replace(",", ".")
            try:
                v = float(raw)
            except ValueError:
                v = 0.0
            v = max(0.0, v - 1.0)
            qty_str[0] = str(int(v)) if v.is_integer() else f"{v:.3f}".rstrip("0").rstrip(".").replace(".", ",")
            _update_display()

        # Linha de controle: [−] [   1   (Un)] [+]
        ctrl = tk.Frame(body, bg=BODY_BG)
        ctrl.pack(fill="x", padx=22, pady=(20, 16))

        def _make_sq_btn(parent, symbol, fill_norm, fill_hov, bd_norm, bd_hov, fg_col, on_click):
            S = 50
            cv = tk.Canvas(parent, width=S, height=S, bg=BODY_BG, bd=0, highlightthickness=0, cursor="hand2")
            im_n = _make_box_img(S, S, 12, _hex_to_rgba(fill_norm), _hex_to_rgba(bd_norm), 1.0, master=cv)
            im_h = _make_box_img(S, S, 12, _hex_to_rgba(fill_hov), _hex_to_rgba(bd_hov), 1.0, master=cv)

            # Ícone +/- vetorial 4x LANCZOS
            sc = 4
            IS = 16 * sc
            sym_im = Image.new("RGBA", (IS, IS), (0, 0, 0, 0))
            sd = ImageDraw.Draw(sym_im)
            scol = _hex_to_rgba(fg_col)
            lw = max(2, int(round(1.9 * sc)))
            mid = IS / 2.0
            sd.line([(2.5 * sc, mid), (IS - 2.5 * sc, mid)], fill=scol, width=lw)
            if symbol == "plus":
                sd.line([(mid, 2.5 * sc), (mid, IS - 2.5 * sc)], fill=scol, width=lw)
            ico_tk = ImageTk.PhotoImage(sym_im.resize((16, 16), Image.Resampling.LANCZOS), master=cv)

            cv._refs = (im_n, im_h, ico_tk)
            bg_id = cv.create_image(0, 0, image=im_n, anchor="nw")
            cv.create_image(S // 2, S // 2, image=ico_tk, anchor="center")
            cv.bind("<Enter>", lambda _e: cv.itemconfigure(bg_id, image=im_h))
            cv.bind("<Leave>", lambda _e: cv.itemconfigure(bg_id, image=im_n))
            cv.bind("<Button-1>", lambda _e: on_click())
            return cv

        btn_minus = _make_sq_btn(ctrl, "minus", TILE_BG, "#EFECE3", TILE_BD, "#C5BFB4", TEXT_DARK, _decrement)
        btn_minus.pack(side="left")

        btn_plus = _make_sq_btn(ctrl, "plus", BRAND, BRAND_HOV, BRAND, BRAND_HOV, "#FFFFFF", _increment)
        btn_plus.pack(side="right")

        # Campo central com borda arredondada + valor + pill unidade ("Un")
        DISP_H = 50
        disp_cv = tk.Canvas(ctrl, height=DISP_H, bg=BODY_BG, bd=0, highlightthickness=0)
        disp_cv.pack(side="left", fill="x", expand=True, padx=12)

        _disp_cache: dict[int, tuple[ImageTk.PhotoImage, ImageTk.PhotoImage]] = {}
        unit_text = str(unidade or "Un").strip() or "Un"
        badge_w = max(40, len(unit_text) * 9 + 22)

        def _draw_disp(_e=None):
            dw = max(120, int(disp_cv.winfo_width() or 250))
            imgs = _disp_cache.get(dw)
            if imgs is None:
                box_im = _make_box_img(dw, DISP_H, 12, (255, 255, 255, 255), _hex_to_rgba(TILE_BD), 1.0, master=disp_cv)
                pill_im = _make_box_img(badge_w, 26, 7, _hex_to_rgba("#E9EFF7"), _hex_to_rgba("#D6E0EE"), 1.0, master=disp_cv)
                imgs = (box_im, pill_im)
                _disp_cache[dw] = imgs
            box_im, pill_im = imgs
            popup._disp_refs = imgs
            disp_cv.delete("all")
            disp_cv.create_image(0, 0, image=box_im, anchor="nw")
            locals_ref["_disp_text_id"] = disp_cv.create_text(
                16, DISP_H // 2,
                text=qty_str[0] or "0",
                font=_get_font(17, "bold"),
                fill=TEXT_DARK,
                anchor="w",
            )
            bx = dw - 14 - badge_w // 2
            disp_cv.create_image(bx, DISP_H // 2, image=pill_im, anchor="center")
            disp_cv.create_text(
                bx, DISP_H // 2,
                text=unit_text,
                font=_get_font(9.2, "bold"),
                fill=BRAND,
                anchor="center",
            )

        disp_cv.bind("<Configure>", _draw_disp)

        # Divisor sutil horizontal
        tk.Frame(body, bg=DIVIDER, height=1).pack(fill="x", padx=22, pady=(0, 16))

        # ── Numpad 3x4 ────────────────────────────────────────────────────────
        pad = tk.Frame(body, bg=BODY_BG)
        pad.pack(fill="both", expand=True, padx=22, pady=(0, 18))

        for c in range(3):
            pad.grid_columnconfigure(c, weight=1, uniform="np_col")
        for r in range(4):
            pad.grid_rowconfigure(r, weight=1, uniform="np_row")

        def _make_backspace_pil(color_hex: str = TEXT_DARK) -> Image.Image:
            sc = 4
            W, H = 22 * sc, 15 * sc
            im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            col = _hex_to_rgba(color_hex)
            st = max(2, int(round(1.55 * sc)))
            pts = [
                (1.5 * sc, H * 0.50),
                (7.2 * sc, 1.5 * sc),
                (W - 1.5 * sc, 1.5 * sc),
                (W - 1.5 * sc, H - 1.5 * sc),
                (7.2 * sc, H - 1.5 * sc),
            ]
            d.polygon(pts, outline=col, width=st)
            # X interno
            cx = 13.8 * sc
            cy = H * 0.50
            xr = 2.7 * sc
            d.line([(cx - xr, cy - xr), (cx + xr, cy + xr)], fill=col, width=st)
            d.line([(cx + xr, cy - xr), (cx - xr, cy + xr)], fill=col, width=st)
            return im.resize((22, 15), Image.Resampling.LANCZOS)

        _bs_ico_pil = _make_backspace_pil(TEXT_DARK)
        _key_img_cache: dict[tuple[int, int, str, str], ImageTk.PhotoImage] = {}

        def _make_key(row, col, text, fill_n, fill_h, bd_n, bd_h, fg_col, cmd, special=None):
            cv = tk.Canvas(pad, bg=BODY_BG, bd=0, highlightthickness=0, cursor="hand2")
            cv.grid(row=row, column=col, padx=5, pady=5, sticky="nsew")
            hovered = [False]
            if special == "backspace":
                cv._bs_img = ImageTk.PhotoImage(_bs_ico_pil, master=cv)

            def _get_box(w: int, h: int, fill: str, bd: str) -> ImageTk.PhotoImage:
                k = (w, h, fill, bd)
                im = _key_img_cache.get(k)
                if im is None:
                    im = _make_box_img(w, h, 10, _hex_to_rgba(fill), _hex_to_rgba(bd), 1.0, master=cv)
                    _key_img_cache[k] = im
                return im

            def _redraw_key(_e=None):
                kw = int(cv.winfo_width() or 118)
                kh = int(cv.winfo_height() or 46)
                if kw < 16 or kh < 16:
                    return
                fill = fill_h if hovered[0] else fill_n
                bd = bd_h if hovered[0] else bd_n
                bg_im = _get_box(kw, kh, fill, bd)
                cv._bg_ref = bg_im
                cv.delete("all")
                cv.create_image(0, 0, image=bg_im, anchor="nw")
                if special == "backspace":
                    cv.create_image(kw / 2.0, kh / 2.0, image=cv._bs_img, anchor="center")
                else:
                    cv.create_text(
                        kw / 2.0, kh / 2.0,
                        text=text,
                        font=_get_font(11.5, "bold" if text == "C" else "normal"),
                        fill=fg_col,
                        anchor="center",
                    )

            def _set_hov(state: bool):
                if hovered[0] != state:
                    hovered[0] = state
                    _redraw_key()

            cv.bind("<Configure>", _redraw_key)
            cv.bind("<Enter>", lambda _e: _set_hov(True))
            cv.bind("<Leave>", lambda _e: _set_hov(False))
            cv.bind("<Button-1>", lambda _e: cmd())
            return cv

        for r, row_items in enumerate([["1", "2", "3"], ["4", "5", "6"], ["7", "8", "9"]]):
            for c, dig in enumerate(row_items):
                _make_key(r, c, dig, KEY_BG, KEY_HOV, KEY_BD, "#CBC6B9", TEXT_DARK, lambda d=dig: _press(d))

        _make_key(3, 0, "", "#FFFFFF", "#F3F1EA", TILE_BD, "#C5BFB4", TEXT_DARK, _backspace, special="backspace")
        _make_key(3, 1, "0", KEY_BG, KEY_HOV, KEY_BD, "#CBC6B9", TEXT_DARK, lambda: _press("0"))
        _make_key(3, 2, "C", "#FCEEEF", "#F9DFE3", "#F6CBD2", "#EEAAB5", "#B91C1C", _clear)

        # ── Atalhos de teclado ────────────────────────────────────────────────
        def _on_key(e):
            k = e.keysym or ""
            ch = e.char or ""
            if k == "Escape":
                _close_qty(False)
                return "break"
            if k in ("Return", "KP_Enter"):
                _close_qty(True)
                return "break"
            if k == "BackSpace":
                _backspace()
                return "break"
            if k in ("Delete", "c", "C") or ch in ("c", "C"):
                _clear()
                return "break"
            if k in ("plus", "KP_Add") or ch == "+":
                _increment()
                return "break"
            if k in ("minus", "KP_Subtract") or ch == "-":
                _decrement()
                return "break"
            if ch and ch.isdigit():
                _press(ch)
                return "break"
            if k in ("0", "1", "2", "3", "4", "5", "6", "7", "8", "9"):
                _press(k)
                return "break"
            if k.startswith("KP_") and k[3:].isdigit():
                _press(k[3:])
                return "break"
            if ch in (",", ".") or k in ("comma", "period", "KP_Decimal"):
                _press(",")
                return "break"

        popup.bind("<Key>", _on_key)
        popup.bind("<Escape>", lambda e: (_close_qty(False), "break")[1])
        popup.bind("<Return>", lambda e: (_close_qty(True), "break")[1])
        popup.bind("<KP_Enter>", lambda e: (_close_qty(True), "break")[1])

        _draw_disp()
        present_rounded_popup(
            popup, root, rx, ry, POP_W, POP_H,
            radius=RADIUS, scrim=scrim, shadow=sh_mgr, focus_pop=True,
        )

    def _clear_cart_confirm(self):
        """Abre modal moderno com scrim para confirmar abandono da venda."""
        if self._app and hasattr(self._app, "current_user_has_permission") and not self._app.current_user_has_permission("cancelar_venda"):
            if hasattr(self._app, "show_toast"):
                self._app.show_toast("Sem permissão para cancelar ou limpar a venda.")
            return
        if hasattr(self, "_tip_trash"):
            self._tip_trash.hide()
        if not self.cart_items and not getattr(self, "_pending_quantity", None):
            return

        if self._raise_existing_popup("_abandon_popup", "_abandon_scrim"):
            return

        POP_W, POP_H = 530, 174
        RADIUS = 16
        FTR_H = 54
        BG = "#FFFFFF"
        DIVIDER = "#E3E0D7"
        BRAND = "#0B1B33"
        BRAND_HOV = "#162B4E"
        TEXT_DARK = "#0F172A"
        TEXT_MUTED = "#475569"

        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx() + (root.winfo_width() - POP_W) // 2
        ry = root.winfo_rooty() + (root.winfo_height() - POP_H) // 2

        popup = tk.Toplevel(self)
        popup.withdraw()
        self._abandon_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg=BG)
        popup.geometry(f"{POP_W}x{POP_H}+{rx}+{ry}")
        popup.transient(root)
        _set_win32_owner(popup, root)

        sh_mgr = _LayeredPopupShadow(popup, root)
        self._abandon_shadow = sh_mgr

        def _cleanup_abandon_overlay():
            try:
                if getattr(self, "_abandon_shadow", None) is not None:
                    self._abandon_shadow.destroy()
            except Exception:
                pass
            self._abandon_shadow = None
            try:
                if hasattr(self, "_abandon_scrim") and self._abandon_scrim and self._abandon_scrim.winfo_exists():
                    self._abandon_scrim.destroy()
            except Exception:
                pass
            self._abandon_scrim = None

        def _close(confirm=False):
            if getattr(self, "_abandon_popup", None) is None:
                return
            self._abandon_popup = None

            if confirm:
                self.cart_items.clear()
                self._editing_orcamento_codigo = None
                self._editing_orcamento_numero = None
                self._orcamento_edit_intent = False
                self._set_pending_quantity(None)
                self._refresh_cart_table()
                self._update_balcao_primary_btn()

            try:
                popup.destroy()
            except Exception:
                pass
            _cleanup_abandon_overlay()
            self._schedule_modal_refocus()

        scrim = self._create_modal_scrim(lambda: _close(False))
        self._abandon_scrim = scrim
        popup.protocol("WM_DELETE_WINDOW", lambda: _close(False))

        shell = tk.Frame(popup, bg=DIVIDER, bd=0)
        shell.pack(fill="both", expand=True)
        inner = tk.Frame(shell, bg=BG, bd=0)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── Rodapé dividido (empacotado antes do corpo) ───────────────────────
        footer_wrap = tk.Frame(inner, bg=BG, height=FTR_H + 1)
        footer_wrap.pack(side="bottom", fill="x")
        footer_wrap.pack_propagate(False)
        tk.Frame(footer_wrap, bg=DIVIDER, height=1).pack(fill="x")

        footer = tk.Frame(footer_wrap, bg=BG, height=FTR_H)
        footer.pack(fill="x")
        footer.pack_propagate(False)
        footer.columnconfigure(0, weight=1, uniform="ab_foot")
        footer.columnconfigure(1, weight=1, uniform="ab_foot")
        footer.rowconfigure(0, weight=1)

        cancel_cv = tk.Canvas(footer, height=FTR_H, bg=BG, bd=0, highlightthickness=0, cursor="hand2")
        cancel_cv.grid(row=0, column=0, sticky="nsew")

        def _draw_cancel(_e=None):
            cw = int(cancel_cv.winfo_width() or (POP_W // 2))
            ch = int(cancel_cv.winfo_height() or FTR_H)
            cancel_cv.delete("all")
            cancel_cv.create_text(
                cw / 2.0, ch / 2.0,
                text="CANCELAR (ESC)",
                font=_get_font(9.8, "bold"),
                fill="#334155",
                anchor="center",
            )

        cancel_cv.bind("<Configure>", _draw_cancel)
        cancel_cv.bind("<Enter>", lambda _e: cancel_cv.configure(bg="#EFECE3"))
        cancel_cv.bind("<Leave>", lambda _e: cancel_cv.configure(bg=BG))
        cancel_cv.bind("<Button-1>", lambda _e: _close(False))

        ok_cv = tk.Canvas(footer, height=FTR_H, bg=BRAND, bd=0, highlightthickness=0, cursor="hand2")
        ok_cv.grid(row=0, column=1, sticky="nsew")

        def _draw_ok(_e=None):
            cw = int(ok_cv.winfo_width() or (POP_W // 2))
            ch = int(ok_cv.winfo_height() or FTR_H)
            ok_cv.delete("all")
            ok_cv.create_text(
                cw / 2.0, ch / 2.0,
                text="CONFIRMAR (ENTER)",
                font=_get_font(9.8, "bold"),
                fill="#FFFFFF",
                anchor="center",
            )

        ok_cv.bind("<Configure>", _draw_ok)
        ok_cv.bind("<Enter>", lambda _e: ok_cv.configure(bg=BRAND_HOV))
        ok_cv.bind("<Leave>", lambda _e: ok_cv.configure(bg=BRAND))
        ok_cv.bind("<Button-1>", lambda _e: _close(True))

        # ── Corpo com ícone de alerta + título + subtítulo ────────────────────
        body = tk.Frame(inner, bg=BG)
        body.pack(fill="both", expand=True, padx=24, pady=(24, 18))

        # Badge âmbar com exclamação 4x LANCZOS
        BADGE_S = 50
        sc = 4
        BS = BADGE_S * sc
        b_im = Image.new("RGBA", (BS, BS), (0, 0, 0, 0))
        bd_draw = ImageDraw.Draw(b_im)
        bd_draw.rounded_rectangle(
            [0, 0, BS - 1, BS - 1],
            radius=12 * sc,
            fill=_hex_to_rgba("#FEF3C7"),
            outline=_hex_to_rgba("#FDE08D"),
            width=sc,
        )
        # Símbolo "!" vetorial limpo e centralizado
        excl_col = _hex_to_rgba("#B45309")
        bw = int(round(3.0 * sc))
        cx = BS // 2
        bd_draw.rounded_rectangle([cx - bw // 2, int(BS * 0.28), cx + bw // 2, int(BS * 0.56)], radius=bw // 2, fill=excl_col)
        dr = int(round(2.0 * sc))
        cy_dot = int(BS * 0.67)
        bd_draw.ellipse([cx - dr, cy_dot - dr, cx + dr, cy_dot + dr], fill=excl_col)
        badge_tk = ImageTk.PhotoImage(b_im.resize((BADGE_S, BADGE_S), Image.Resampling.LANCZOS), master=body)
        popup._badge_ref = badge_tk

        tk.Label(body, image=badge_tk, bg=BG, bd=0).pack(side="left", anchor="n")

        txt_col = tk.Frame(body, bg=BG)
        txt_col.pack(side="left", fill="both", expand=True, padx=(18, 0))

        tk.Label(
            txt_col,
            text="Voc\u00ea tem certeza que deseja abandonar a venda?",
            font=_get_font(12.2, "bold"),
            fg=TEXT_DARK,
            bg=BG,
            bd=0,
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            txt_col,
            text="Os itens lan\u00e7ados nesta venda ser\u00e3o descartados e o carrinho ser\u00e1 limpo.",
            font=_get_font(9.5),
            fg=TEXT_MUTED,
            bg=BG,
            bd=0,
            anchor="w",
            justify="left",
            wraplength=410,
        ).pack(fill="x", pady=(6, 0))

        def _on_key(e):
            k = e.keysym or ""
            if k == "Escape":
                _close(False)
                return "break"
            if k in ("Return", "KP_Enter"):
                _close(True)
                return "break"

        popup.bind("<Key>", _on_key)
        popup.bind("<Escape>", lambda e: (_close(False), "break")[1])
        popup.bind("<Return>", lambda e: (_close(True), "break")[1])
        popup.bind("<KP_Enter>", lambda e: (_close(True), "break")[1])

        present_rounded_popup(
            popup, root, rx, ry, POP_W, POP_H,
            radius=RADIUS, scrim=scrim, shadow=sh_mgr, focus_pop=True,
        )

    def _on_cart_button_click(self):
        self._focus_cart()
        return "break"

    def _on_menu_opt_click(self):
        self._on_menu_options()
        return "break"

    def _focus_cart(self):
        """Abre o popup de Inserir Quantidade (F10) para definir a quantidade do produto a ser selecionado."""
        if hasattr(self, "_tip_cart"):
            self._tip_cart.hide()
        self._open_qty_modal(target_item_index=None)

    def _toggle_view_mode(self):
        """Alterna visualização de produtos."""
        pass

    def _on_config_balcao(self):
        """Abre popup moderno 'Configurações do caixa' com 2 toggles."""
        if hasattr(self, "_tip_gear"):
            self._tip_gear.hide()

        if self._raise_existing_popup("_cfg_popup", "_cfg_scrim"):
            return

        _OPTIONS = [
            ("esconder_categorias", "Esconder a listagem de categorias"),
            ("esconder_produtos",   "Esconder a listagem de produtos"),
        ]

        if not hasattr(self, "_caixa_cfg") or self._caixa_cfg is None:
            self._caixa_cfg = _load_caixa_config()

        POP_W = 530
        RADIUS = 16
        HDR_H = 58
        FTR_H = 54
        ROW_H = 58
        POP_H = 2 + HDR_H + 1 + len(_OPTIONS) * ROW_H + (len(_OPTIONS) - 1) + 1 + FTR_H

        BG = "#FFFFFF"
        TILE_BG = "#FAF8F4"
        TILE_BD = "#DDD8CE"
        DIVIDER = "#E3E0D7"
        BRAND = "#0B1B33"
        BRAND_HOV = "#162B4E"
        TEXT_DARK = "#0F172A"

        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx() + (root.winfo_width() - POP_W) // 2
        ry = root.winfo_rooty() + (root.winfo_height() - POP_H) // 2

        popup = tk.Toplevel(self)
        popup.withdraw()
        self._cfg_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg=BG)
        popup.geometry(f"{POP_W}x{POP_H}+{rx}+{ry}")
        popup.transient(root)
        _set_win32_owner(popup, root)

        sh_mgr = _LayeredPopupShadow(popup, root)
        self._cfg_shadow = sh_mgr

        def _cleanup_cfg_overlay():
            try:
                if getattr(self, "_cfg_shadow", None) is not None:
                    self._cfg_shadow.destroy()
            except Exception:
                pass
            self._cfg_shadow = None
            try:
                if hasattr(self, "_cfg_scrim") and self._cfg_scrim and self._cfg_scrim.winfo_exists():
                    self._cfg_scrim.destroy()
            except Exception:
                pass
            self._cfg_scrim = None

        def _close(save=False):
            if not hasattr(self, "_cfg_popup") or self._cfg_popup is None:
                return
            self._cfg_popup = None
            if save:
                for key, _ in _OPTIONS:
                    self._caixa_cfg[key] = bool(_vars[key].get())
                _save_caixa_config(self._caixa_cfg)
                self._apply_caixa_config()
            try:
                popup.destroy()
            except Exception:
                pass
            _cleanup_cfg_overlay()
            self._schedule_modal_refocus()

        scrim = self._create_modal_scrim(lambda: _close(False))
        self._cfg_scrim = scrim
        popup.protocol("WM_DELETE_WINDOW", lambda: _close(False))

        shell = tk.Frame(popup, bg=DIVIDER, bd=0)
        shell.pack(fill="both", expand=True)
        inner = tk.Frame(shell, bg=BG, bd=0)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── Cabeçalho ──────────────────────────────────────────────────────
        header = tk.Frame(inner, bg=BG, height=HDR_H)
        header.pack(fill="x")
        header.pack_propagate(False)

        _ico_gear_hdr = None
        for _gname in ("icon_gear_settings.png", "icon_gear_hd.png"):
            try:
                _gear_path = os.path.join(ICONS_DIR, _gname)
                if os.path.exists(_gear_path):
                    _g_src = Image.open(_gear_path).convert("RGBA")
                    _bbox = _g_src.getbbox()
                    if _bbox:
                        _g_src = _g_src.crop(_bbox)
                    _res = _g_src.resize((19, 19), Image.Resampling.LANCZOS)
                    _r, _g, _b, _ = _hex_to_rgba(TEXT_DARK)
                    _colored = Image.new("RGBA", _res.size, (_r, _g, _b, 255))
                    _colored.putalpha(_res.split()[3])
                    _ico_gear_hdr = ImageTk.PhotoImage(_colored, master=header)
                    popup._ico_gear_hdr_ref = _ico_gear_hdr
                    break
            except Exception:
                _ico_gear_hdr = None

        hdr_left = tk.Frame(header, bg=BG)
        hdr_left.pack(side="left", fill="y", padx=(22, 0))
        if _ico_gear_hdr:
            tk.Label(hdr_left, image=_ico_gear_hdr, bg=BG, bd=0).pack(side="left", padx=(0, 10))

        tk.Label(
            hdr_left,
            text="Configura\u00e7\u00f5es do caixa",
            font=_get_font(13, "bold"),
            fg=TEXT_DARK,
            bg=BG,
            bd=0,
        ).pack(side="left")

        close_cv = tk.Canvas(header, width=68, height=34, bg=BG, bd=0, highlightthickness=0, cursor="hand2")
        close_cv.pack(side="right", padx=20)
        close_norm = _make_box_img(68, 34, 9, _hex_to_rgba(TILE_BG), _hex_to_rgba(TILE_BD), 1.0, master=close_cv)
        close_hov = _make_box_img(68, 34, 9, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#B8B3A8"), 1.0, master=close_cv)
        popup._close_refs = (close_norm, close_hov)
        cbg_id = close_cv.create_image(0, 0, image=close_norm, anchor="nw")
        close_cv.create_text(34, 17, text="Fechar", font=_get_font(9, "bold"), fill=TEXT_DARK, anchor="center")
        close_cv.bind("<Enter>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_hov))
        close_cv.bind("<Leave>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_norm))
        close_cv.bind("<Button-1>", lambda _e: _close(False))

        tk.Frame(inner, bg=DIVIDER, height=1).pack(fill="x")

        # ── Rodapé dividido ────────────────────────────────────────────────
        footer_wrap = tk.Frame(inner, bg=BG, height=FTR_H + 1)
        footer_wrap.pack(side="bottom", fill="x")
        footer_wrap.pack_propagate(False)
        tk.Frame(footer_wrap, bg=DIVIDER, height=1).pack(fill="x")

        footer = tk.Frame(footer_wrap, bg=BG, height=FTR_H)
        footer.pack(fill="x")
        footer.pack_propagate(False)
        footer.columnconfigure(0, weight=1, uniform="cfg_foot")
        footer.columnconfigure(1, weight=1, uniform="cfg_foot")
        footer.rowconfigure(0, weight=1)

        cancel_cv = tk.Canvas(footer, height=FTR_H, bg=BG, bd=0, highlightthickness=0, cursor="hand2")
        cancel_cv.grid(row=0, column=0, sticky="nsew")

        def _draw_cancel(_e=None):
            cw = int(cancel_cv.winfo_width() or (POP_W // 2))
            ch = int(cancel_cv.winfo_height() or FTR_H)
            cancel_cv.delete("all")
            cancel_cv.create_text(
                cw / 2.0, ch / 2.0,
                text="CANCELAR (ESC)",
                font=_get_font(9.8, "bold"),
                fill="#334155",
                anchor="center",
            )

        cancel_cv.bind("<Configure>", _draw_cancel)
        cancel_cv.bind("<Enter>", lambda _e: cancel_cv.configure(bg="#EFECE3"))
        cancel_cv.bind("<Leave>", lambda _e: cancel_cv.configure(bg=BG))
        cancel_cv.bind("<Button-1>", lambda _e: _close(False))

        save_cv = tk.Canvas(footer, height=FTR_H, bg=BRAND, bd=0, highlightthickness=0, cursor="hand2")
        save_cv.grid(row=0, column=1, sticky="nsew")

        def _draw_save(_e=None):
            cw = int(save_cv.winfo_width() or (POP_W // 2))
            ch = int(save_cv.winfo_height() or FTR_H)
            save_cv.delete("all")
            save_cv.create_text(
                cw / 2.0, ch / 2.0,
                text="SALVAR (ENTER)",
                font=_get_font(9.8, "bold"),
                fill="#FFFFFF",
                anchor="center",
            )

        save_cv.bind("<Configure>", _draw_save)
        save_cv.bind("<Enter>", lambda _e: save_cv.configure(bg=BRAND_HOV))
        save_cv.bind("<Leave>", lambda _e: save_cv.configure(bg=BRAND))
        save_cv.bind("<Button-1>", lambda _e: _close(True))

        # ── Corpo com 2 linhas de configuração ────────────────────────────
        body = tk.Frame(inner, bg=BG)
        body.pack(fill="both", expand=True)

        SW_W, SW_H = 46, 26
        SC = 4
        SSW, SSH = SW_W * SC, SW_H * SC

        def _render_switch_photo(is_on: bool, bg_hex: str = BG) -> ImageTk.PhotoImage:
            im = Image.new("RGBA", (SSW, SSH), _hex_to_rgba(bg_hex))
            d = ImageDraw.Draw(im)
            trk_col = _hex_to_rgba(BRAND if is_on else "#CBD5E1")
            d.rounded_rectangle([0, 0, SSW - 1, SSH - 1], radius=SSH // 2, fill=trk_col)
            pad = int(3 * SC)
            kd = SSH - pad * 2
            kx = (SSW - pad - kd) if is_on else pad
            d.ellipse([kx, pad, kx + kd, pad + kd], fill=(255, 255, 255, 255))
            return ImageTk.PhotoImage(im.resize((SW_W, SW_H), Image.Resampling.LANCZOS), master=popup)

        _sw_imgs = {
            (False, BG): _render_switch_photo(False, BG),
            (True, BG): _render_switch_photo(True, BG),
            (False, TILE_BG): _render_switch_photo(False, TILE_BG),
            (True, TILE_BG): _render_switch_photo(True, TILE_BG),
        }
        popup._sw_photos = _sw_imgs

        _vars: dict = {}
        _row_widgets: dict = {}

        def _update_row_ui(key: str, hov: bool = False):
            val = bool(_vars[key].get())
            r_bg = TILE_BG if hov else BG
            row_f, lbl_txt, lbl_sw = _row_widgets[key]
            row_f.configure(bg=r_bg)
            lbl_txt.configure(bg=r_bg)
            lbl_sw.configure(bg=r_bg, image=_sw_imgs[(val, r_bg)])

        for idx, (key, label_text) in enumerate(_OPTIONS):
            if idx > 0:
                tk.Frame(body, bg=DIVIDER, height=1).pack(fill="x")

            var = tk.IntVar(value=1 if self._caixa_cfg.get(key, False) else 0)
            _vars[key] = var

            row = tk.Frame(body, bg=BG, height=ROW_H, cursor="hand2")
            row.pack(fill="x")
            row.pack_propagate(False)

            lbl_txt = tk.Label(
                row,
                text=label_text,
                font=_get_font(10.5),
                fg=TEXT_DARK,
                bg=BG,
                bd=0,
                anchor="w",
                cursor="hand2",
            )
            lbl_txt.pack(side="left", padx=(24, 12), fill="y")

            lbl_sw = tk.Label(
                row,
                image=_sw_imgs[(bool(var.get()), BG)],
                bg=BG,
                bd=0,
                cursor="hand2",
            )
            lbl_sw.pack(side="right", padx=(0, 24))

            _row_widgets[key] = (row, lbl_txt, lbl_sw)
            _hov_state = {key: False}

            def _toggle_action(k=key):
                _vars[k].set(0 if _vars[k].get() else 1)
                _update_row_ui(k, _hov_state.get(k, False))

            def _on_row_enter(_e=None, k=key, st=_hov_state):
                st[k] = True
                _update_row_ui(k, True)

            def _on_row_leave(_e=None, k=key, st=_hov_state):
                st[k] = False
                _update_row_ui(k, False)

            for w in (row, lbl_txt, lbl_sw):
                w.bind("<Button-1>", lambda _e, k=key: _toggle_action(k))
                w.bind("<Enter>", _on_row_enter)
                w.bind("<Leave>", _on_row_leave)

        popup.bind("<Escape>", lambda e: (_close(False), "break")[1])
        popup.bind("<Return>", lambda e: (_close(True), "break")[1])
        popup.bind("<KP_Enter>", lambda e: (_close(True), "break")[1])

        present_rounded_popup(
            popup, root, rx, ry, POP_W, POP_H,
            radius=RADIUS, scrim=scrim, shadow=sh_mgr, focus_pop=True,
        )


    def _on_menu_options(self):
        """Abre popup moderno de Observação da venda."""
        if hasattr(self, "_tip_menu_opt"):
            self._tip_menu_opt.hide()

        # Evita abrir múltiplos popups simultâneos
        if self._raise_existing_popup("_obs_popup", "_obs_scrim"):
            return

        MAX_CHARS = 240
        POP_W, POP_H = 530, 344
        RADIUS = 16
        HDR_H = 58
        FTR_H = 54
        HDR_BG = "#FFFFFF"
        BODY_BG = "#FAF8F4"
        DIVIDER = "#E3E0D7"
        BOX_BG = "#E8E8E6"
        BOX_BD = "#D4D1C8"
        BRAND = "#0B1B33"
        BRAND_HOV = "#162B4E"
        TEXT_DARK = "#0F172A"
        TEXT_MUTED = "#64748B"

        popup = tk.Toplevel(self)
        popup.withdraw()
        self._obs_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg=BODY_BG)

        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx() + (root.winfo_width() - POP_W) // 2
        ry = root.winfo_rooty() + (root.winfo_height() - POP_H) // 2

        popup.geometry(f"{POP_W}x{POP_H}+{rx}+{ry}")
        popup.transient(root)
        _set_win32_owner(popup, root)

        sh_mgr = _LayeredPopupShadow(popup, root)
        self._obs_shadow = sh_mgr

        def _cleanup_overlay():
            try:
                if getattr(self, "_obs_shadow", None) is not None:
                    self._obs_shadow.destroy()
            except Exception:
                pass
            self._obs_shadow = None
            try:
                if hasattr(self, "_obs_scrim") and self._obs_scrim and self._obs_scrim.winfo_exists():
                    self._obs_scrim.destroy()
            except Exception:
                pass
            self._obs_scrim = None

        def _close_popup(save=False):
            """Fecha o popup com segurança, sem grab e devolvendo o foco."""
            if self._obs_popup is None:
                return
            self._obs_popup = None
            if save:
                try:
                    self._obs_venda = txt.get("1.0", "end-1c").strip()[:MAX_CHARS]
                except Exception:
                    pass
            try:
                popup.destroy()
            except Exception:
                pass
            _cleanup_overlay()
            self._schedule_modal_refocus()

        scrim = self._create_modal_scrim(lambda: _close_popup(False))
        self._obs_scrim = scrim
        popup.protocol("WM_DELETE_WINDOW", lambda: _close_popup(False))

        # ── Estrutura externa com borda sutil 1px ─────────────────────────────
        shell = tk.Frame(popup, bg=DIVIDER, bd=0)
        shell.pack(fill="both", expand=True)
        inner = tk.Frame(shell, bg=BODY_BG, bd=0)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── Cabeçalho branco ──────────────────────────────────────────────────
        header = tk.Frame(inner, bg=HDR_BG, height=HDR_H)
        header.pack(fill="x")
        header.pack_propagate(False)

        _ico_hdr = None
        try:
            _path_note = os.path.join(ICONS_DIR, "icon_edit_note.png")
            if os.path.exists(_path_note):
                _raw = Image.open(_path_note).convert("RGBA")
                _bbox = _raw.getbbox()
                if _bbox:
                    _raw = _raw.crop(_bbox)
                _res = _raw.resize((18, 17), Image.Resampling.LANCZOS)
                _r, _g, _b, _ = _hex_to_rgba(TEXT_DARK)
                _colored = Image.new("RGBA", _res.size, (_r, _g, _b, 255))
                _colored.putalpha(_res.split()[3])
                _ico_hdr = ImageTk.PhotoImage(_colored, master=header)
                popup._ico_hdr_ref = _ico_hdr
        except Exception:
            _ico_hdr = None

        hdr_left = tk.Frame(header, bg=HDR_BG)
        hdr_left.pack(side="left", fill="y", padx=(22, 0))
        if _ico_hdr:
            tk.Label(hdr_left, image=_ico_hdr, bg=HDR_BG, bd=0).pack(side="left", padx=(0, 10))
        else:
            tk.Label(hdr_left, text="\u2261", font=_get_font(14), fg=TEXT_DARK, bg=HDR_BG, bd=0).pack(side="left", padx=(0, 10))

        tk.Label(
            hdr_left,
            text="Observa\u00e7\u00e3o da venda",
            font=_get_font(13, "bold"),
            fg=TEXT_DARK,
            bg=HDR_BG,
            bd=0,
        ).pack(side="left")

        # Botão pill "Fechar" à direita
        close_cv = tk.Canvas(header, width=68, height=34, bg=HDR_BG, bd=0, highlightthickness=0, cursor="hand2")
        close_cv.pack(side="right", padx=20)
        close_norm = _make_box_img(68, 34, 9, _hex_to_rgba(BODY_BG), _hex_to_rgba("#DDD8CE"), 1.0, master=close_cv)
        close_hov = _make_box_img(68, 34, 9, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#B8B3A8"), 1.0, master=close_cv)
        popup._close_refs = (close_norm, close_hov)
        cbg_id = close_cv.create_image(0, 0, image=close_norm, anchor="nw")
        close_cv.create_text(34, 17, text="Fechar", font=_get_font(9, "bold"), fill=TEXT_DARK, anchor="center")
        close_cv.bind("<Enter>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_hov))
        close_cv.bind("<Leave>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_norm))
        close_cv.bind("<Button-1>", lambda _e: _close_popup(False))

        tk.Frame(inner, bg=DIVIDER, height=1).pack(fill="x")

        # ── Rodapé dividido (empacotado antes do corpo) ───────────────────────
        footer_wrap = tk.Frame(inner, bg=BODY_BG, height=FTR_H + 1)
        footer_wrap.pack(side="bottom", fill="x")
        footer_wrap.pack_propagate(False)
        tk.Frame(footer_wrap, bg=DIVIDER, height=1).pack(fill="x")

        footer = tk.Frame(footer_wrap, bg=HDR_BG, height=FTR_H)
        footer.pack(fill="x")
        footer.pack_propagate(False)
        footer.columnconfigure(0, weight=1, uniform="obs_foot")
        footer.columnconfigure(1, weight=1, uniform="obs_foot")
        footer.rowconfigure(0, weight=1)

        cancel_cv = tk.Canvas(footer, height=FTR_H, bg=HDR_BG, bd=0, highlightthickness=0, cursor="hand2")
        cancel_cv.grid(row=0, column=0, sticky="nsew")

        def _draw_cancel(_e=None):
            cw = int(cancel_cv.winfo_width() or (POP_W // 2))
            ch = int(cancel_cv.winfo_height() or FTR_H)
            cancel_cv.delete("all")
            cancel_cv.create_text(
                cw / 2.0, ch / 2.0,
                text="CANCELAR (ESC)",
                font=_get_font(9.8, "bold"),
                fill="#334155",
                anchor="center",
            )

        cancel_cv.bind("<Configure>", _draw_cancel)
        cancel_cv.bind("<Enter>", lambda _e: cancel_cv.configure(bg="#EFECE3"))
        cancel_cv.bind("<Leave>", lambda _e: cancel_cv.configure(bg=HDR_BG))
        cancel_cv.bind("<Button-1>", lambda _e: _close_popup(False))

        ok_cv = tk.Canvas(footer, height=FTR_H, bg=BRAND, bd=0, highlightthickness=0, cursor="hand2")
        ok_cv.grid(row=0, column=1, sticky="nsew")

        def _draw_ok(_e=None):
            cw = int(ok_cv.winfo_width() or (POP_W // 2))
            ch = int(ok_cv.winfo_height() or FTR_H)
            ok_cv.delete("all")
            ok_cv.create_text(
                cw / 2.0, ch / 2.0,
                text="CONFIRMAR (ENTER)",
                font=_get_font(9.8, "bold"),
                fill="#FFFFFF",
                anchor="center",
            )

        ok_cv.bind("<Configure>", _draw_ok)
        ok_cv.bind("<Enter>", lambda _e: ok_cv.configure(bg=BRAND_HOV))
        ok_cv.bind("<Leave>", lambda _e: ok_cv.configure(bg=BRAND))
        ok_cv.bind("<Button-1>", lambda _e: _close_popup(True))

        # ── Corpo ─────────────────────────────────────────────────────────────
        body = tk.Frame(inner, bg=BODY_BG)
        body.pack(fill="both", expand=True, padx=22, pady=(18, 12))

        BOX_W = POP_W - 2 - 44
        BOX_H = 154
        box_cv = tk.Canvas(body, width=BOX_W, height=BOX_H, bg=BODY_BG, bd=0, highlightthickness=0)
        box_cv.pack(fill="x")

        _box_cache: dict[tuple[int, int, bool], ImageTk.PhotoImage] = {}
        _focused = [False]

        def _make_obs_box_img(w: int, h: int, focused: bool) -> ImageTk.PhotoImage:
            key = (w, h, focused)
            cached = _box_cache.get(key)
            if cached is not None:
                return cached
            sc = 4
            W, H = max(40, int(w)) * sc, max(40, int(h)) * sc
            rad = 12 * sc
            im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            accent_h = int(2.2 * sc) if focused else int(1.4 * sc)
            accent_col = BRAND if focused else "#8C897F"
            # Base com borda inferior acentuada acompanhando os cantos arredondados
            d.rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=_hex_to_rgba(accent_col))
            d.rounded_rectangle(
                [0, 0, W - 1, H - 1 - accent_h],
                radius=rad,
                fill=_hex_to_rgba(BOX_BG),
                outline=_hex_to_rgba(BOX_BD),
                width=sc,
            )
            # Tracinho diagonal sutil no canto inferior direito (estilo textarea)
            grip_col = _hex_to_rgba("#64748B")
            lw = max(2, int(round(1.1 * sc)))
            d.line([(W - 14 * sc, H - 5 * sc), (W - 6 * sc, H - 13 * sc)], fill=grip_col, width=lw)
            d.line([(W - 9 * sc, H - 5 * sc), (W - 6 * sc, H - 8 * sc)], fill=grip_col, width=lw)
            photo = ImageTk.PhotoImage(im.resize((int(w), int(h)), Image.Resampling.LANCZOS), master=box_cv)
            _box_cache[key] = photo
            return photo

        _box_bg_id = box_cv.create_image(0, 0, anchor="nw", tags=("box_bg",))

        def _redraw_obs_box(_e=None):
            cw = max(120, int(box_cv.winfo_width() or BOX_W))
            ch = max(80, int(box_cv.winfo_height() or BOX_H))
            img = _make_obs_box_img(cw, ch, _focused[0])
            popup._obs_box_ref = img
            box_cv.itemconfigure(_box_bg_id, image=img)

        box_cv.bind("<Configure>", _redraw_obs_box)

        txt = tk.Text(
            box_cv,
            font=_get_font(10.5),
            fg=TEXT_DARK,
            bg=BOX_BG,
            bd=0,
            highlightthickness=0,
            relief="flat",
            wrap="word",
            insertbackground=BRAND,
            insertwidth=2,
        )
        txt.place(x=16, y=14, relwidth=1.0, width=-32, height=BOX_H - 28)

        lbl_ph = tk.Label(
            box_cv,
            text="Observa\u00e7\u00f5es",
            font=_get_font(10.5),
            fg="#7C8492",
            bg=BOX_BG,
            bd=0,
            anchor="nw",
            cursor="xterm",
        )
        lbl_ph.bind("<Button-1>", lambda _e: txt.focus_set())
        box_cv.bind("<Button-1>", lambda _e: txt.focus_set())

        # Rodapé informativo do campo: dica à esquerda + contador à direita
        meta_row = tk.Frame(body, bg=BODY_BG)
        meta_row.pack(fill="x", pady=(8, 0))
        tk.Label(
            meta_row,
            text="Shift + Enter para nova linha",
            font=_get_font(8.8),
            fg=TEXT_MUTED,
            bg=BODY_BG,
            bd=0,
            anchor="w",
        ).pack(side="left")

        lbl_count = tk.Label(
            meta_row,
            text=f"0 / {MAX_CHARS}",
            font=_get_font(8.8),
            fg="#334155",
            bg=BODY_BG,
            bd=0,
            anchor="e",
        )
        lbl_count.pack(side="right")

        _updating_text = [False]

        def _sync_text_state(_e=None):
            if _updating_text[0]:
                return
            _updating_text[0] = True
            try:
                content = txt.get("1.0", "end-1c")
                if len(content) > MAX_CHARS:
                    txt.delete(f"1.0 + {MAX_CHARS} chars", "end")
                    content = txt.get("1.0", "end-1c")
                n = len(content)
                lbl_count.configure(
                    text=f"{n} / {MAX_CHARS}",
                    fg="#B91C1C" if n >= MAX_CHARS else "#334155",
                )
                if n > 0:
                    lbl_ph.place_forget()
                else:
                    lbl_ph.place(x=20, y=14)
            finally:
                _updating_text[0] = False

        def _on_txt_focus_in(_e=None):
            _focused[0] = True
            _redraw_obs_box()

        def _on_txt_focus_out(_e=None):
            _focused[0] = False
            _redraw_obs_box()

        def _on_shift_return(_e=None):
            if len(txt.get("1.0", "end-1c")) < MAX_CHARS:
                txt.insert("insert", "\n")
                _sync_text_state()
            return "break"

        def _on_escape(_e=None):
            _close_popup(False)
            return "break"

        def _on_enter(_e=None):
            _close_popup(True)
            return "break"

        txt.bind("<FocusIn>", _on_txt_focus_in)
        txt.bind("<FocusOut>", _on_txt_focus_out)
        txt.bind("<KeyRelease>", _sync_text_state)
        txt.bind("<<Paste>>", lambda _e: popup.after_idle(_sync_text_state))
        txt.bind("<Shift-Return>", _on_shift_return)
        txt.bind("<Shift-KP_Enter>", _on_shift_return)
        txt.bind("<Return>", _on_enter)
        txt.bind("<KP_Enter>", _on_enter)
        txt.bind("<Escape>", _on_escape)
        popup.bind("<Escape>", _on_escape)
        popup.bind("<Return>", _on_enter)
        popup.bind("<KP_Enter>", _on_enter)

        saved = str(getattr(self, "_obs_venda", "") or "")[:MAX_CHARS]
        if saved:
            txt.insert("1.0", saved)
        _sync_text_state()

        _redraw_obs_box()
        present_rounded_popup(
            popup, root, rx, ry, POP_W, POP_H,
            radius=RADIUS, scrim=scrim, shadow=sh_mgr, focus_pop=True, focus_widget=txt,
        )
        _on_txt_focus_in()

    def _toggle_doc_mode(self):
        """Alterna entre CPF na nota e CNPJ na nota."""
        if hasattr(self, "_tip_doc_toggle"):
            self._tip_doc_toggle.hide()
        self._cpf_mode = not self._cpf_mode
        if self._cpf_mode:
            self._doc_toggle_text = "CNPJ \u21c4"
            ph = "CPF na nota (F6)"
            if hasattr(self, "_tip_doc_toggle"):
                self._tip_doc_toggle.get_text = "Alternar para CNPJ (F7)"
        else:
            self._doc_toggle_text = "CPF \u21c4"
            ph = "CNPJ na nota (F6)"
            if hasattr(self, "_tip_doc_toggle"):
                self._tip_doc_toggle.get_text = "Alternar para CPF (F7)"
        if hasattr(self, "_lbl_doc_toggle") and self._lbl_doc_toggle.winfo_exists():
            self._lbl_doc_toggle.itemconfigure(self._doc_pill_txt, text=self._doc_toggle_text)

        # Atualiza placeholder se o campo estiver vazio
        if self._doc_has_placeholder:
            self._entry_doc.delete(0, "end")
            self._entry_doc.insert(0, ph)
            self._entry_doc.configure(fg="#64748B")
        else:
            raw = self._entry_doc_var.get()
            digits = "".join(c for c in raw if c.isdigit())
            if digits:
                if self._cpf_mode:
                    digits = digits[:11]
                    if len(digits) > 9:
                        fmt = f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}"
                    elif len(digits) > 6:
                        fmt = f"{digits[:3]}.{digits[3:6]}.{digits[6:]}"
                    elif len(digits) > 3:
                        fmt = f"{digits[:3]}.{digits[3:]}"
                    else:
                        fmt = digits
                else:
                    digits = digits[:14]
                    if len(digits) > 12:
                        fmt = f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"
                    elif len(digits) > 8:
                        fmt = f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:]}"
                    elif len(digits) > 5:
                        fmt = f"{digits[:2]}.{digits[2:5]}.{digits[5:]}"
                    elif len(digits) > 2:
                        fmt = f"{digits[:2]}.{digits[2:]}"
                    else:
                        fmt = digits
                self._entry_doc.delete(0, "end")
                self._entry_doc.insert(0, fmt)

    def _on_cpf_nota(self):
        """Foca no campo inline de CPF/CNPJ na nota."""
        if hasattr(self, "_entry_doc"):
            self._entry_doc.focus_set()
            if getattr(self, "_doc_has_placeholder", False):
                self._entry_doc.delete(0, "end")
                self._entry_doc.configure(fg="#212121")
                self._doc_has_placeholder = False

    def _on_balcao_btn_hover(self, hovered: bool):
        self._balcao_btn_hovered = bool(hovered)
        self._draw_balcao_primary_btn()

    def _update_balcao_primary_btn(self):
        """Atualiza o botão inferior do Balcão: 'ATUALIZAR ORÇAMENTO (F2)' em edição ou 'PAGAMENTO (F2)'."""
        self._draw_balcao_primary_btn()

    def _on_pagamento(self):
        """Abre a tela de pagamento ou atualiza orçamento em edição direta no Balcão."""
        if getattr(self, "_orcamento_edit_intent", False) and getattr(self, "_editing_orcamento_codigo", None):
            if not self.cart_items:
                messagebox.showinfo("Balcão", "O carrinho está vazio! Adicione produtos antes de atualizar.")
                return
            self._save_or_update_orcamento()
            return
        self._open_pagamento_view()

    def _prebuild_pagamento_view(self):
        """Pré-constrói a tela de pagamento apenas quando o Balcão estiver ativo e ocioso."""
        try:
            if not self.winfo_exists():
                return
            if getattr(self, "_pagamento_container", None) is not None:
                return
            top = self.winfo_toplevel()
            if not self.winfo_ismapped() or getattr(top, "_in_native_resize", False):
                self.after(950, self._prebuild_pagamento_view)
                return
            self._build_pagamento_view(pack_now=False)
        except Exception:
            pass

    def _open_pagamento_view(self):
        """Abre a tela completa de pagamento ocultando apenas o menu lateral."""
        if not self.cart_items:
            messagebox.showinfo("Balcão", "O carrinho está vazio! Adicione produtos antes de finalizar.")
            return

        self._in_pagamento_view = True
        self._pagamentos_adicionados = []
        self._pagto_cents = 0
        self._active_forma = "Dinheiro"

        # Garante construção prévia caso ainda não tenha sido montada
        if not hasattr(self, "_pagamento_container") or self._pagamento_container is None:
            self._build_pagamento_view(pack_now=False)

        # Sincroniza CPF na nota antes de exibir
        if hasattr(self, "_entry_pagto_cpf") and self._entry_pagto_cpf.winfo_exists():
            self._entry_pagto_cpf.delete(0, "end")
            if self.cpf_nota:
                self._entry_pagto_cpf.insert(0, self.cpf_nota)
                self._entry_pagto_cpf.configure(fg="#0F172A")
            else:
                self._entry_pagto_cpf.insert(0, "CPF na nota (F6)")
                self._entry_pagto_cpf.configure(fg="#94A3B8")

        # Atualiza estado visual antes de empacotar (transição limpa e imediata)
        self._update_pagto_ui()

        if hasattr(self, "_app") and self._app and hasattr(self._app, "set_sidebar_visible"):
            self._app.set_sidebar_visible(False)

        if hasattr(self, "_search_bar") and self._search_bar:
            self._search_bar.pack_forget()
        if hasattr(self, "_search_bar_divider") and self._search_bar_divider:
            self._search_bar_divider.pack_forget()
        if hasattr(self, "_body_container") and self._body_container:
            self._body_container.pack_forget()

        self._pagamento_container.pack(fill="both", expand=True)

        if hasattr(self, "_layout_pagamento_view"):
            pw = int(self._pagamento_container.winfo_width() or self.winfo_width() or 0)
            ph = int(self._pagamento_container.winfo_height() or max(300, (self.winfo_height() or 0) - 59))
            if pw >= 300 and ph >= 300:
                self._layout_pagamento_view(pw, ph)

        self.after(20, lambda: self._pagamento_container.focus_set() if hasattr(self, "_pagamento_container") and self._pagamento_container else None)

    def _close_pagamento_view(self):
        """Fecha a tela de pagamento e restaura o menu lateral e o balcão."""
        self._in_pagamento_view = False
        if hasattr(self, "_pagamento_container") and self._pagamento_container:
            self._pagamento_container.pack_forget()

        if hasattr(self, "_app") and self._app and hasattr(self._app, "set_sidebar_visible"):
            self._app.set_sidebar_visible(True)

        # Restaura barras do balcão na ordem correta
        if hasattr(self, "_search_bar") and self._search_bar:
            self._search_bar.pack(side="top", fill="x")
        if hasattr(self, "_search_bar_divider") and self._search_bar_divider:
            self._search_bar_divider.pack(side="top", fill="x")
        if hasattr(self, "_body_container") and self._body_container:
            self._body_container.pack(fill="both", expand=True)

        self._refresh_cart_table()
        self._update_totals()

        self.after(50, lambda: self._entry_search.focus_set() if hasattr(self, "_entry_search") and self._entry_search.winfo_exists() else None)

    @staticmethod
    def _make_pagto_pill_btn(parent, height: int, bg_parent: str, command, font_sz: float = 9.8):
        """Cria botão em pílula arredondada desenhado em Canvas (4x LANCZOS)."""
        cv = tk.Canvas(parent, height=height, bg=bg_parent, bd=0, highlightthickness=0, cursor="hand2")
        st = {
            "text": "",
            "enabled": False,
            "bg": "#DDD9CF",
            "fg": "#94A3B8",
            "active_bg": "#DDD9CF",
            "hov": False,
            "img_cache": {},
        }
        cv._pill_state = st
        cv._pill_cmd = command

        def _get_img(w: int, h: int, fill_hex: str):
            k = (w, h, fill_hex)
            im = st["img_cache"].get(k)
            if im is None:
                if len(st["img_cache"]) > 12:
                    st["img_cache"].clear()
                im = _make_box_img(w, h, 10, _hex_to_rgba(fill_hex), _hex_to_rgba(fill_hex), 0.0, master=cv)
                st["img_cache"][k] = im
            return im

        def _redraw(_e=None):
            if not cv.winfo_exists():
                return
            w = int(cv.winfo_width() or 260)
            h = int(cv.winfo_height() or height)
            if w < 24 or h < 16:
                return
            fill_hex = (st["active_bg"] if (st["enabled"] and st["hov"]) else st["bg"])
            im = _get_img(w, h, fill_hex)
            cv._bg_ref = im
            cv.delete("all")
            cv.create_image(0, 0, image=im, anchor="nw")
            cv.create_text(
                w / 2.0, h / 2.0,
                text=st["text"],
                font=_get_font(font_sz, "bold"),
                fill=st["fg"],
                anchor="center",
            )

        cv._redraw = _redraw
        cv.bind("<Configure>", _redraw)
        cv.bind("<Enter>", lambda _e: (st.__setitem__("hov", True), _redraw()))
        cv.bind("<Leave>", lambda _e: (st.__setitem__("hov", False), _redraw()))
        cv.bind("<Button-1>", lambda _e: st["enabled"] and callable(cv._pill_cmd) and cv._pill_cmd())
        return cv

    def _build_pagamento_view(self, pack_now: bool = True):
        """Constrói a tela de pagamento limpa e moderna sem menu lateral."""
        PAGE_BG = self._PAGE_BG
        CARD_BD = self._CARD_BD
        TILE_BG = "#FAF8F4"
        BRAND = "#0B1B33"
        BRAND_HOV = "#162B4E"
        TEXT_DARK = "#0F172A"
        TEXT_MUTED = "#64748B"

        self._pagamento_container = tk.Frame(self, bg=PAGE_BG)
        if pack_now:
            self._pagamento_container.pack(fill="both", expand=True)

        # ── 1. Seção Inferior: RESUMO DO PAGAMENTO (lado a lado) ──────────────
        res_outer = tk.Frame(self._pagamento_container, bg=PAGE_BG)
        self._pagto_res_outer = res_outer

        # Faixa superior azul marinho arredondada no topo
        HDR_H = 48
        res_hdr = tk.Canvas(res_outer, height=HDR_H, bg=PAGE_BG, bd=0, highlightthickness=0)
        res_hdr.pack(side="top", fill="x")

        r_hd = 14
        sc = 4
        S_hd = r_hd * sc * 2
        im_hd = Image.new("RGBA", (S_hd, S_hd), _hex_to_rgba(PAGE_BG))
        ImageDraw.Draw(im_hd).rounded_rectangle([0, 0, S_hd - 1, S_hd - 1], radius=r_hd * sc, fill=_hex_to_rgba(BRAND))
        full_hd = im_hd.resize((r_hd * 2, r_hd * 2), Image.Resampling.LANCZOS)
        res_hdr._top_corners = (
            ImageTk.PhotoImage(full_hd.crop((0, 0, r_hd, r_hd)), master=res_hdr),
            ImageTk.PhotoImage(full_hd.crop((r_hd, 0, r_hd * 2, r_hd)), master=res_hdr),
        )
        self._lbl_pagto_count_txt = "0 pagamentos"

        def _redraw_res_hdr(_e=None):
            cw = int(res_hdr.winfo_width() or 1200)
            ch = int(res_hdr.winfo_height() or HDR_H)
            nw_c, ne_c = res_hdr._top_corners
            res_hdr.delete("all")
            res_hdr.create_rectangle(0, r_hd, cw, ch, fill=BRAND, outline="")
            res_hdr.create_rectangle(r_hd, 0, cw - r_hd, ch, fill=BRAND, outline="")
            res_hdr.create_image(0, 0, image=nw_c, anchor="nw")
            res_hdr.create_image(cw, 0, image=ne_c, anchor="ne")
            res_hdr.create_text(
                24, ch / 2.0, text="RESUMO DO PAGAMENTO",
                font=_get_font(12.2, "bold"), fill="#FFFFFF", anchor="w",
            )
            res_hdr._cnt_id = res_hdr.create_text(
                cw - 24, ch / 2.0, text=self._lbl_pagto_count_txt,
                font=_get_font(10.5, "bold"), fill="#E2E8F0", anchor="e",
            )

        res_hdr._redraw = _redraw_res_hdr
        res_hdr.bind("<Configure>", _redraw_res_hdr)
        self._res_hdr_cv = res_hdr

        # Corpo inferior branco com 2 cards arredondados em O(1)
        res_body = tk.Frame(res_outer, bg="#FFFFFF")
        res_body.pack(side="top", fill="both", expand=True, padx=0, pady=0)

        res_cols = tk.Frame(res_body, bg="#FFFFFF")
        res_cols.pack(fill="both", expand=True, padx=18, pady=12)
        res_cols.columnconfigure(0, weight=56, uniform="res_c")
        res_cols.columnconfigure(1, weight=44, uniform="res_c")
        res_cols.rowconfigure(0, weight=1)

        def _setup_fast_rounded_box(cv: tk.Canvas, fill_hex: str, bd_hex: str):
            corners = self._make_top_card_corners(12, "#FFFFFF", fill_hex, bd_hex, master=cv)
            cv._fast_corners = corners

            def _redraw(_e=None):
                cw = int(cv.winfo_width() or 0)
                ch = int(cv.winfo_height() or 0)
                if cw < 40 or ch < 40:
                    return
                r = 12
                c = cv._fast_corners
                cv.delete("bg")
                cv.create_rectangle(1, r, cw - 1, ch - r, fill=fill_hex, outline="", tags=("bg",))
                cv.create_rectangle(r, 1, cw - r, ch - 1, fill=fill_hex, outline="", tags=("bg",))
                cv.create_image(0, 0, image=c["nw"], anchor="nw", tags=("bg",))
                cv.create_image(cw, 0, image=c["ne"], anchor="ne", tags=("bg",))
                cv.create_image(0, ch, image=c["sw"], anchor="sw", tags=("bg",))
                cv.create_image(cw, ch, image=c["se"], anchor="se", tags=("bg",))
                cv.create_line(r, 0, cw - r, 0, fill=bd_hex, tags=("bg",))
                cv.create_line(r, ch - 1, cw - r, ch - 1, fill=bd_hex, tags=("bg",))
                cv.create_line(0, r, 0, ch - r, fill=bd_hex, tags=("bg",))
                cv.create_line(cw - 1, r, cw - 1, ch - r, fill=bd_hex, tags=("bg",))
                cv.tag_lower("bg")

            cv.bind("<Configure>", _redraw)

        # Card Esquerdo: Lista rolável de pagamentos adicionados
        left_box_cv = tk.Canvas(res_cols, bg="#FFFFFF", bd=0, highlightthickness=0)
        left_box_cv.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        _setup_fast_rounded_box(left_box_cv, "#FFFFFF", CARD_BD)

        list_wrap = tk.Frame(left_box_cv, bg="#FFFFFF")
        list_wrap.place(x=10, y=10, relwidth=1.0, width=-20, relheight=1.0, height=-20)
        self._pagto_list_sb = _ThinScrollbar(list_wrap, bg="#FFFFFF", width=8)
        self._pagto_list_sb.pack(side="right", fill="y", padx=(2, 0))
        self._pagto_list_cv = tk.Canvas(list_wrap, bg="#FFFFFF", bd=0, highlightthickness=0, yscrollcommand=self._pagto_list_sb.set)
        self._pagto_list_cv.pack(side="left", fill="both", expand=True)
        self._pagto_list_sb._cmd = self._pagto_list_cv.yview
        self._pagto_list_container = tk.Frame(self._pagto_list_cv, bg="#FFFFFF")
        self._pagto_list_win = self._pagto_list_cv.create_window((0, 0), window=self._pagto_list_container, anchor="nw")
        self._pagto_list_empty_frame = tk.Frame(list_wrap, bg="#FFFFFF")

        def _sync_pagto_list_scroll(_e=None):
            cw = int(self._pagto_list_cv.winfo_width() or 400)
            ch = int(self._pagto_list_cv.winfo_height() or 180)
            self._pagto_list_cv.itemconfig(self._pagto_list_win, width=cw)
            req_h = int(self._pagto_list_container.winfo_reqheight() or ch)
            self._pagto_list_cv.configure(scrollregion=(0, 0, cw, max(ch, req_h)))

        self._pagto_list_container.bind("<Configure>", _sync_pagto_list_scroll)
        self._pagto_list_cv.bind("<Configure>", _sync_pagto_list_scroll)
        self._pagto_list_cv.bind("<MouseWheel>", lambda e: scroll_canvas_wheel(self._pagto_list_cv, e, step_scale=0.45, sync_idle=False))
        self._pagto_item_cache: dict[tuple[int, int], tuple[ImageTk.PhotoImage, ImageTk.PhotoImage]] = {}

        # Card Direito: CPF na nota + Totais proporcionais + FINALIZAR (F2)
        right_box_cv = tk.Canvas(res_cols, bg="#FFFFFF", bd=0, highlightthickness=0)
        right_box_cv.grid(row=0, column=1, sticky="nsew")
        _setup_fast_rounded_box(right_box_cv, "#FFFFFF", CARD_BD)

        right_card_in = tk.Frame(right_box_cv, bg="#FFFFFF")
        right_card_in.place(x=16, y=10, relwidth=1.0, width=-32, relheight=1.0, height=-20)
        self._pagto_right_card_in = right_card_in

        # Botão FINALIZAR (F2) arredondado na base do card direito
        self._btn_finalizar = self._make_pagto_pill_btn(
            right_card_in, height=44, bg_parent="#FFFFFF", command=self._pagto_finalizar, font_sz=10.5,
        )
        self._btn_finalizar.pack(side="bottom", fill="x", pady=(6, 0))

        # CPF/CNPJ na nota no topo do card direito
        cpf_box = tk.Frame(right_card_in, bg="#FFFFFF", height=32)
        cpf_box.pack(side="top", fill="x")
        cpf_box.pack_propagate(False)
        self._pagto_cpf_box = cpf_box

        self._pagto_doc_text = "CNPJ \u21c4"
        pagto_doc_cv = tk.Canvas(cpf_box, width=68, height=26, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        pagto_doc_cv.pack(side="right", padx=(4, 0))
        doc_n = _make_box_img(68, 26, 7, _hex_to_rgba(TILE_BG), _hex_to_rgba("#CBD5E1"), 1.0, master=pagto_doc_cv)
        doc_h = _make_box_img(68, 26, 7, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#94A3B8"), 1.0, master=pagto_doc_cv)
        pagto_doc_cv._refs = (doc_n, doc_h)
        doc_bg_id = pagto_doc_cv.create_image(0, 0, image=doc_n, anchor="nw")
        doc_txt_id = pagto_doc_cv.create_text(34, 13, text=self._pagto_doc_text, font=_get_font(8.4, "bold"), fill=TEXT_DARK, anchor="center")
        pagto_doc_cv.bind("<Enter>", lambda _e: pagto_doc_cv.itemconfigure(doc_bg_id, image=doc_h))
        pagto_doc_cv.bind("<Leave>", lambda _e: pagto_doc_cv.itemconfigure(doc_bg_id, image=doc_n))

        self._entry_pagto_cpf = tk.Entry(
            cpf_box, font=_get_font(10.0), fg="#94A3B8", bg="#FFFFFF", relief="flat", bd=0, insertbackground=BRAND,
        )
        self._entry_pagto_cpf.insert(0, self.cpf_nota if self.cpf_nota else "CPF na nota (F6)")
        self._entry_pagto_cpf.pack(side="left", fill="both", expand=True)

        def _toggle_pagto_cpf_mode(_=None):
            if "CNPJ" in self._pagto_doc_text:
                self._pagto_doc_text = "CPF \u21c4"
                if not self.cpf_nota:
                    self._entry_pagto_cpf.delete(0, "end")
                    self._entry_pagto_cpf.insert(0, "CNPJ na nota (F6)")
            else:
                self._pagto_doc_text = "CNPJ \u21c4"
                if not self.cpf_nota:
                    self._entry_pagto_cpf.delete(0, "end")
                    self._entry_pagto_cpf.insert(0, "CPF na nota (F6)")
            pagto_doc_cv.itemconfigure(doc_txt_id, text=self._pagto_doc_text)

        pagto_doc_cv.bind("<Button-1>", _toggle_pagto_cpf_mode)
        self._toggle_pagto_cpf_mode = _toggle_pagto_cpf_mode

        def _on_cpf_focus_in(_=None):
            val = self._entry_pagto_cpf.get()
            if "na nota" in val:
                self._entry_pagto_cpf.delete(0, "end")
                self._entry_pagto_cpf.configure(fg=TEXT_DARK)

        def _on_cpf_focus_out(_=None):
            val = self._entry_pagto_cpf.get().strip()
            if not val:
                self.cpf_nota = ""
                ph = "CNPJ na nota (F6)" if "CPF" in self._pagto_doc_text else "CPF na nota (F6)"
                self._entry_pagto_cpf.delete(0, "end")
                self._entry_pagto_cpf.insert(0, ph)
                self._entry_pagto_cpf.configure(fg="#94A3B8")
            else:
                self.cpf_nota = val

        self._entry_pagto_cpf.bind("<FocusIn>", _on_cpf_focus_in)
        self._entry_pagto_cpf.bind("<FocusOut>", _on_cpf_focus_out)

        tk.Frame(right_card_in, bg="#EFECE5", height=1).pack(side="top", fill="x", pady=(3, 4))

        # Bloco de Totais em grid com weight=1 para se distribuir proporcionalmente ao crescer a janela
        totais_box = tk.Frame(right_card_in, bg="#FFFFFF")
        totais_box.pack(side="top", fill="both", expand=True)
        totais_box.columnconfigure(0, weight=1)
        totais_box.columnconfigure(1, weight=0)
        for r_i in (0, 1, 2, 4):
            totais_box.rowconfigure(r_i, weight=1)
        totais_box.rowconfigure(3, weight=0)

        self._lbl_pagto_totais = {}
        linhas_tot = [
            ("Total",     "total",    0, 10.2, 10.8, TEXT_MUTED, TEXT_DARK),
            ("Recebido",  "recebido", 1, 10.2, 10.8, TEXT_MUTED, TEXT_DARK),
            ("A receber", "areceber", 2, 10.2, 10.8, TEXT_MUTED, TEXT_DARK),
        ]
        for label_text, key, r_i, f_lbl, f_val, c_lbl, c_val in linhas_tot:
            l_w = tk.Label(totais_box, text=label_text, font=_get_font(f_lbl), fg=c_lbl, bg="#FFFFFF", bd=0, anchor="w")
            l_w.grid(row=r_i, column=0, sticky="w")
            v_w = tk.Label(totais_box, text="R$ 0,00", font=_get_font(f_val, "bold"), fg=c_val, bg="#FFFFFF", bd=0, anchor="e")
            v_w.grid(row=r_i, column=1, sticky="e")
            self._lbl_pagto_totais[key] = (l_w, v_w)

        tk.Frame(totais_box, bg="#EFECE5", height=1).grid(row=3, column=0, columnspan=2, sticky="ew", pady=4)

        l_tr = tk.Label(totais_box, text="Troco", font=_get_font(11.0), fg=TEXT_MUTED, bg="#FFFFFF", bd=0, anchor="w")
        l_tr.grid(row=4, column=0, sticky="w")
        v_tr = tk.Label(totais_box, text="R$ 0,00", font=_get_font(14.5, "bold"), fg=BRAND, bg="#FFFFFF", bd=0, anchor="e")
        v_tr.grid(row=4, column=1, sticky="e")
        self._lbl_pagto_totais["troco"] = (l_tr, v_tr)

        # ── 2. Área Superior (#F6F4ED): Responsiva (Card + Painel Valor alinhado) ──
        top_area = tk.Frame(self._pagamento_container, bg=PAGE_BG)
        self._pagto_top_area = top_area

        workspace = tk.Frame(top_area, bg=PAGE_BG)
        self._pagto_workspace = workspace

        SH_PX, SH_PT, SH_PB = 12, 8, 14
        card_holder = tk.Canvas(workspace, bg=PAGE_BG, bd=0, highlightthickness=0)
        card_holder.place(x=0, y=0)
        self._pagto_card_bg_cache: dict[tuple[int, int], ImageTk.PhotoImage] = {}
        self._pagto_card_holder = card_holder

        forma_card = tk.Frame(card_holder, bg="#FFFFFF")
        self._pagto_forma_card = forma_card

        forma_hdr = tk.Frame(forma_card, bg="#FFFFFF", height=30)
        forma_hdr.pack(fill="x", pady=(0, 6))
        forma_hdr.pack_propagate(False)
        self._lbl_forma_hdr = tk.Label(
            forma_hdr, text="FORMA DE PAGAMENTO",
            font=_get_font(10.8, "bold"), fg="#334155", bg="#FFFFFF", bd=0, anchor="w",
        )
        self._lbl_forma_hdr.pack(side="left")

        self._lbl_forma_badge_cv = tk.Canvas(forma_hdr, width=108, height=25, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._lbl_forma_badge_cv.pack(side="right")

        def _update_forma_badge(nome: str):
            cv = self._lbl_forma_badge_cv
            if not cv.winfo_exists():
                return
            bw = max(72, len(nome) * 8 + 20)
            cv.configure(width=bw, height=25)
            im = _make_box_img(bw, 25, 12, _hex_to_rgba(BRAND), _hex_to_rgba(BRAND), 0.0, master=cv)
            cv._badge_im = im
            cv.delete("all")
            cv.create_image(0, 0, image=im, anchor="nw")
            cv.create_text(bw / 2.0, 12.5, text=nome, font=_get_font(9.0, "bold"), fill="#FFFFFF", anchor="center")

        self._update_forma_badge = _update_forma_badge

        self._pagto_formas = [
            "Dinheiro",
            "PIX",
            "Cartão de Crédito",
            "Cartão de Débito",
            "Boleto",
            "Venda a Prazo",
            "Orçamento",
        ]
        self._pagto_tab_widgets = {}
        self._pagto_row_img_cache: dict[tuple[int, int], dict] = {}
        self._pagto_row_dims = [340, 42, 10.2]

        for f_nome in self._pagto_formas:
            rc = tk.Canvas(forma_card, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
            rc.pack(side="top", pady=2)
            rc._hovered = False

            def _render_forma(fn=f_nome, cv=rc):
                rw, rh, f_sz = self._pagto_row_dims
                imgs = self._pagto_row_img_cache.get((rw, rh))
                if imgs is None:
                    imgs = {
                        "act": _make_box_img(rw, rh, 9, _hex_to_rgba(BRAND), _hex_to_rgba(BRAND), 0.0, master=forma_card),
                        "norm": _make_box_img(rw, rh, 9, _hex_to_rgba(TILE_BG), _hex_to_rgba("#E3E0D7"), 1.0, master=forma_card),
                        "hov": _make_box_img(rw, rh, 9, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#C9C3B8"), 1.0, master=forma_card),
                    }
                    self._pagto_row_img_cache[(rw, rh)] = imgs
                is_act = (fn == self._active_forma)
                im = imgs["act" if is_act else ("hov" if cv._hovered else "norm")]
                fg_c = "#FFFFFF" if is_act else TEXT_DARK
                dot_c = "#FFFFFF" if is_act else "#C5BFB4"
                cv.delete("all")
                cv.create_image(0, 0, image=im, anchor="nw")
                cv.create_text(14, rh / 2.0, text=fn, font=_get_font(f_sz, "bold"), fill=fg_c, anchor="w")
                r_dot = 3.4
                cx_dot, cy_dot = rw - 16, rh / 2.0
                cv.create_oval(cx_dot - r_dot, cy_dot - r_dot, cx_dot + r_dot, cy_dot + r_dot, fill=dot_c, outline="")

            rc._render = _render_forma
            self._pagto_tab_widgets[f_nome] = (rc, None)

            def _select_forma(fn=f_nome):
                self._active_forma = fn
                self._update_pagto_tabs()

            def _enter(_e=None, cv=rc, fn=f_nome):
                cv._hovered = True
                if fn != self._active_forma:
                    cv._render()

            def _leave(_e=None, cv=rc, fn=f_nome):
                cv._hovered = False
                if fn != self._active_forma:
                    cv._render()

            rc.bind("<Button-1>", lambda _e, fn=f_nome: _select_forma(fn))
            rc.bind("<Enter>", _enter)
            rc.bind("<Leave>", _leave)

        # 2.2 Painel direito: VALOR + Atalhos rápidos + RECEBER + RECEBER VALOR TOTAL
        val_panel = tk.Frame(workspace, bg=PAGE_BG)
        self._pagto_val_panel = val_panel

        lbl_valor = tk.Label(
            val_panel, text="VALOR", font=_get_font(12.0, "bold"),
            fg=TEXT_DARK, bg=PAGE_BG, bd=0, anchor="w",
        )
        self._pagto_lbl_valor = lbl_valor

        val_box_cv = tk.Canvas(val_panel, bg=PAGE_BG, bd=0, highlightthickness=0)
        self._val_box_cv = val_box_cv
        self._lbl_pagto_val = val_box_cv
        self._val_box_cache: dict[tuple[int, int], tuple] = {}
        self._val_cur_str = "0,00"
        self._val_box_dims = [540, 62]
        self._val_clr_hovered = False

        def _redraw_val_box():
            iw, ih = self._val_box_dims
            if iw < 160 or ih < 36:
                return
            imgs = self._val_box_cache.get((iw, ih))
            if imgs is None:
                if len(self._val_box_cache) > 8:
                    self._val_box_cache.clear()
                imgs = (
                    _make_box_img(iw, ih, 12, _hex_to_rgba("#EFECE5"), _hex_to_rgba("#D6D1C6"), 1.0, master=val_box_cv),
                    _make_box_img(42, 32, 7, _hex_to_rgba("#E9EFF7"), _hex_to_rgba("#CBD5E1"), 1.0, master=val_box_cv),
                    _make_box_img(74, 34, 7, _hex_to_rgba(TILE_BG), _hex_to_rgba("#D6D1C6"), 1.0, master=val_box_cv),
                    _make_box_img(74, 34, 7, _hex_to_rgba("#E4DFD4"), _hex_to_rgba("#B8B2A6"), 1.0, master=val_box_cv),
                )
                self._val_box_cache[(iw, ih)] = imgs
            bg_i, rs_i, clr_n, clr_h = imgs
            val_box_cv._refs = imgs
            val_box_cv.delete("all")
            val_box_cv.create_image(0, 0, image=bg_i, anchor="nw")
            val_box_cv.create_image(14, ih / 2.0, image=rs_i, anchor="w")
            val_box_cv.create_text(35, ih / 2.0, text="R$", font=_get_font(10.5, "bold"), fill=BRAND, anchor="center")
            self._val_disp_id = val_box_cv.create_text(
                iw - 104, ih / 2.0, text=self._val_cur_str,
                font=_get_font(19.5, "bold"), fill=TEXT_DARK, anchor="e",
            )
            self._val_clr_bg_id = val_box_cv.create_image(
                iw - 14, ih / 2.0, image=clr_h if self._val_clr_hovered else clr_n, anchor="e",
            )
            val_box_cv.create_text(
                iw - 51, ih / 2.0, text="Limpar",
                font=_get_font(10.5, "bold"), fill=TEXT_DARK, anchor="center",
            )

        self._redraw_val_box = _redraw_val_box
        val_box_cv.bind("<Button-1>", lambda e: self._pagto_clear() if e.x >= self._val_box_dims[0] - 96 else self._pagamento_container.focus_set())

        def _val_motion(e):
            iw = self._val_box_dims[0]
            hov = e.x >= iw - 96
            val_box_cv.configure(cursor="hand2" if hov else "")
            if hov != self._val_clr_hovered:
                self._val_clr_hovered = hov
                imgs = self._val_box_cache.get(tuple(self._val_box_dims))
                if imgs and hasattr(self, "_val_clr_bg_id"):
                    val_box_cv.itemconfigure(self._val_clr_bg_id, image=imgs[3] if hov else imgs[2])

        def _val_leave(_e=None):
            val_box_cv.configure(cursor="")
            if self._val_clr_hovered:
                self._val_clr_hovered = False
                imgs = self._val_box_cache.get(tuple(self._val_box_dims))
                if imgs and hasattr(self, "_val_clr_bg_id"):
                    val_box_cv.itemconfigure(self._val_clr_bg_id, image=imgs[2])

        val_box_cv.bind("<Motion>", _val_motion)
        val_box_cv.bind("<Leave>", _val_leave)

        row_act = tk.Frame(val_panel, bg=PAGE_BG)
        self._pagto_row_act = row_act

        for q_val in (10, 20, 30, 100):
            chip = tk.Canvas(row_act, width=54, height=44, bg=PAGE_BG, bd=0, highlightthickness=0, cursor="hand2")
            chip.pack(side="left", padx=(0, 6))
            chip_hov_im = _make_box_img(54, 38, 8, _hex_to_rgba("#E8E4DA"), _hex_to_rgba("#D6D1C6"), 1.0, master=chip)
            chip._hov_im = chip_hov_im
            c_st = {"hov": False, "dy": 0, "target": 0, "job": None}

            def _render_chip(c=chip, st=c_st, txt=f"+{q_val}"):
                c.delete("all")
                cy = 22 + st["dy"]
                if st["hov"]:
                    c.create_image(27, cy, image=c._hov_im, anchor="center")
                c.create_text(27, cy, text=txt, font=_get_font(11.8, "bold"), fill=TEXT_DARK, anchor="center")

            def _step_chip(c=chip, st=c_st, rf=_render_chip):
                if st["job"] is not None:
                    try:
                        c.after_cancel(st["job"])
                    except Exception:
                        pass
                    st["job"] = None
                if not c.winfo_exists():
                    return
                diff = st["target"] - st["dy"]
                if diff == 0:
                    rf()
                    return
                st["dy"] += -1 if diff < 0 else 1
                rf()
                if st["dy"] != st["target"]:
                    st["job"] = c.after(14, lambda: _step_chip(c, st, rf))

            _render_chip()
            chip.bind("<Enter>", lambda _e, s=c_st, sc=_step_chip: (s.__setitem__("hov", True), s.__setitem__("target", -2), sc()))
            chip.bind("<Leave>", lambda _e, s=c_st, sc=_step_chip: (s.__setitem__("hov", False), s.__setitem__("target", 0), sc()))
            chip.bind("<Button-1>", lambda _e, qv=q_val: self._pagto_add_quick(qv))

        self._btn_receber = self._make_pagto_pill_btn(
            row_act, height=44, bg_parent=PAGE_BG, command=self._pagto_receber, font_sz=11.4,
        )
        self._btn_receber.pack(side="left", fill="both", expand=True, padx=(8, 0))

        row_lnk = tk.Frame(val_panel, bg=PAGE_BG)
        self._pagto_row_lnk = row_lnk

        self._lbl_rec_total = tk.Label(
            row_lnk,
            text="RECEBER VALOR TOTAL (R$ 0,00) (INSERT)",
            font=_get_font(10.8, "bold"),
            fg=BRAND,
            bg=PAGE_BG,
            bd=0,
            cursor="hand2",
        )
        self._lbl_rec_total.pack(expand=True)
        self._lbl_rec_total.bind("<Enter>", lambda _e: self._lbl_rec_total.configure(fg="#1D4ED8"))
        self._lbl_rec_total.bind("<Leave>", lambda _e: self._lbl_rec_total.configure(fg=BRAND))
        self._lbl_rec_total.bind("<Button-1>", lambda _: self._pagto_receber_total())

        self._pagto_last_layout = (0, 0)

        def _layout_pagamento_view(w: int, h: int):
            if w < 300 or h < 300:
                return
            if abs(w - self._pagto_last_layout[0]) < 2 and abs(h - self._pagto_last_layout[1]) < 2:
                return
            self._pagto_last_layout = (w, h)

            res_h = max(258, min(390, int(h * 0.43)))
            top_h = max(280, h - res_h)
            top_area.place(x=0, y=0, width=w, height=top_h)
            res_outer.place(x=0, y=top_h, width=w, height=res_h)

            # Ajusta escalas do card direito do resumo conforme a altura disponível
            scale_t = res_h >= 340
            f_row = 11.2 if scale_t else (10.5 if res_h >= 300 else 9.8)
            f_troco = 16.5 if scale_t else (14.5 if res_h >= 300 else 13.0)
            btn_h = 46 if scale_t else (42 if res_h >= 300 else 38)
            self._btn_finalizar.configure(height=btn_h)
            self._btn_finalizar._redraw()
            for k_t, (lw_t, vw_t) in self._lbl_pagto_totais.items():
                if k_t == "troco":
                    lw_t.configure(font=_get_font(f_row + 0.8))
                    vw_t.configure(font=_get_font(f_troco, "bold"))
                else:
                    lw_t.configure(font=_get_font(f_row))
                    vw_t.configure(font=_get_font(f_row + 0.6, "bold"))

            # Card esquerdo FORMA DE PAGAMENTO e painel VALOR
            card_h = max(280, min(480, top_h - 24))
            card_w = max(320, min(460, int(w * 0.285)))
            gap_mid = max(24, min(68, int(w * 0.04)))
            lbl_w = 74
            inp_w = max(380, min(680, int(w * 0.45)))
            inp_h = max(54, min(68, int(card_h * 0.155)))

            ws_w = (card_w + 2 * SH_PX) + gap_mid + lbl_w + inp_w
            if ws_w > w - 24:
                overflow = ws_w - (w - 24)
                inp_w = max(310, inp_w - overflow)
                ws_w = (card_w + 2 * SH_PX) + gap_mid + lbl_w + inp_w

            qw_c = int(round(card_w / 4.0) * 4)
            qh_c = int(round(card_h / 4.0) * 4)
            ws_h = qh_c + SH_PT + SH_PB
            ws_x = max(12, (w - ws_w) // 2)
            ws_y = max(4, (top_h - ws_h) // 2)
            workspace.place(x=ws_x, y=ws_y, width=ws_w, height=ws_h)

            card_holder.place(x=0, y=0, width=qw_c + 2 * SH_PX, height=ws_h)
            bg_im = self._pagto_card_bg_cache.get((qw_c, qh_c))
            if bg_im is None:
                if len(self._pagto_card_bg_cache) > 8:
                    self._pagto_card_bg_cache.clear()
                bg_im = _get_card_bg_image(
                    qw_c, qh_c,
                    bg_rgb=(255, 255, 255, 255),
                    canvas_rgb=_hex_to_rgba(PAGE_BG),
                    radius=14,
                    pad_x=SH_PX, pad_top=SH_PT, pad_bot=SH_PB,
                    shadow_alpha=24, blur_radius=4.0,
                    border_rgb=_hex_to_rgba(CARD_BD), border_px=1.0,
                    master=card_holder,
                )
                self._pagto_card_bg_cache[(qw_c, qh_c)] = bg_im
            card_holder._bg_img = bg_im
            card_holder.delete("card_bg")
            card_holder.create_image(0, 0, image=bg_im, anchor="nw", tags=("card_bg",))

            in_w = qw_c - 28
            in_h = qh_c - 22
            forma_card.place(x=SH_PX + 14, y=SH_PT + 11, width=in_w, height=in_h)
            self._lbl_forma_hdr.configure(font=_get_font(11.4 if qw_c >= 390 else 10.6, "bold"))
            hdr_pb = 6 if in_h >= 310 else 4
            forma_hdr.pack_configure(pady=(0, hdr_pb))
            avail_rows_h = in_h - (30 + hdr_pb + 2)
            row_pad = 3 if avail_rows_h >= 300 else (2 if avail_rows_h >= 245 else 1)
            n_f = len(self._pagto_formas)
            row_h = max(24, min(50, (avail_rows_h - n_f * (row_pad * 2)) // n_f))
            f_sz = 10.8 if row_h >= 42 else (10.0 if row_h >= 34 else 9.3)
            q_rw = int(round(in_w / 4.0) * 4)
            self._pagto_row_dims = [q_rw, row_h, f_sz]
            for fn, (rc_w, _unused) in self._pagto_tab_widgets.items():
                rc_w.configure(width=q_rw, height=row_h)
                rc_w.pack_configure(pady=row_pad)
                rc_w._render()

            # Painel direito alinhado à direita
            vp_x = (card_w + 2 * SH_PX) + gap_mid
            vp_w = lbl_w + inp_w
            vp_h = inp_h + 14 + 44 + 12 + 28
            vp_y = max(4, (ws_h - vp_h) // 2)
            val_panel.place(x=vp_x, y=vp_y, width=vp_w, height=vp_h)

            lbl_valor.place(x=0, y=0, width=lbl_w, height=inp_h)
            q_iw = int(round(inp_w / 4.0) * 4)
            self._val_box_dims = [q_iw, inp_h]
            val_box_cv.place(x=lbl_w, y=0, width=q_iw, height=inp_h)
            _redraw_val_box()

            row_act.place(x=lbl_w, y=inp_h + 14, width=q_iw, height=44)
            row_lnk.place(x=lbl_w, y=inp_h + 14 + 44 + 10, width=q_iw, height=28)

        self._layout_pagamento_view = _layout_pagamento_view
        self._pagamento_container.bind(
            "<Configure>",
            lambda e: _layout_pagamento_view(int(e.width or 0), int(e.height or 0)) if e.widget == self._pagamento_container else None,
        )
        self._pagamento_container.bind("<Key>", self._on_pagto_key)

    def _update_pagto_ui(self):
        """Atualiza a interface de pagamento com base no estado atual."""
        if not getattr(self, "_in_pagamento_view", False):
            return

        val_digitado = self._pagto_cents / 100.0
        val_str = f"{val_digitado:.2f}".replace(".", ",")
        self._val_cur_str = val_str
        if hasattr(self, "_val_box_cv") and self._val_box_cv.winfo_exists() and hasattr(self, "_val_disp_id"):
            self._val_box_cv.itemconfigure(self._val_disp_id, text=val_str)

        self._update_pagto_tabs()

        tot_bruto, tot_desc, tot_liq, tot_rec, a_receber, troco = self._pagto_totals()

        qtd_itens = len(self.cart_items)
        if hasattr(self, "_lbl_pagto_totais") and self._lbl_pagto_totais:
            if "produtos" in self._lbl_pagto_totais:
                self._lbl_pagto_totais["produtos"][0].configure(text=f"Produtos ({qtd_itens})")
                self._lbl_pagto_totais["produtos"][1].configure(text=f"R$ {tot_bruto:.2f}".replace(".", ","))
            if "desconto" in self._lbl_pagto_totais:
                self._lbl_pagto_totais["desconto"][1].configure(text=f"R$ {tot_desc:.2f}".replace(".", ","))
            if "total" in self._lbl_pagto_totais:
                self._lbl_pagto_totais["total"][1].configure(text=f"R$ {tot_liq:.2f}".replace(".", ","))
            if "recebido" in self._lbl_pagto_totais:
                self._lbl_pagto_totais["recebido"][1].configure(text=f"R$ {tot_rec:.2f}".replace(".", ","))
            if "areceber" in self._lbl_pagto_totais:
                self._lbl_pagto_totais["areceber"][1].configure(text=f"R$ {a_receber:.2f}".replace(".", ","))
            if "troco" in self._lbl_pagto_totais:
                self._lbl_pagto_totais["troco"][1].configure(text=f"R$ {troco:.2f}".replace(".", ","))

        n_pag = len(getattr(self, "_pagamentos_adicionados", []))
        self._lbl_pagto_count_txt = f"{n_pag} pagamento" if n_pag == 1 else f"{n_pag} pagamentos"
        if hasattr(self, "_res_hdr_cv") and self._res_hdr_cv.winfo_exists():
            if hasattr(self._res_hdr_cv, "_cnt_id"):
                self._res_hdr_cv.itemconfigure(self._res_hdr_cv._cnt_id, text=self._lbl_pagto_count_txt)

        self._update_pagto_action_buttons()
        self._refresh_pagto_list()

    def _pagto_totals(self) -> tuple[float, float, float, float, float, float]:
        """Calcula (tot_bruto, tot_desc, tot_liq, tot_rec, a_receber, troco)."""
        tot_bruto = sum(it["preco"] * it["quantidade"] for it in self.cart_items)
        tot_desc  = sum(it.get("desconto", 0.0) for it in self.cart_items)
        tot_liq   = max(0.0, tot_bruto - tot_desc)
        tot_rec   = sum(p["valor"] for p in getattr(self, "_pagamentos_adicionados", []))
        a_receber = max(0.0, tot_liq - tot_rec)
        troco     = max(0.0, tot_rec - tot_liq)
        return (tot_bruto, tot_desc, tot_liq, tot_rec, a_receber, troco)

    def _pagto_can_finalize(self) -> bool:
        """Só permite finalizar/gerar orçamento após lançar forma(s) que cubram o total."""
        if not self.cart_items:
            return False
        _, _, tot_liq, _, a_receber, _ = self._pagto_totals()
        if tot_liq <= 0.005:
            return True
        return len(getattr(self, "_pagamentos_adicionados", [])) > 0 and a_receber <= 0.005

    def _is_orcamento_mode(self) -> bool:
        """Retorna True se Orçamento foi lançado nos pagamentos (ou selecionado antes de qualquer lançamento)."""
        pags = getattr(self, "_pagamentos_adicionados", [])
        if pags:
            return any(
                str(p.get("forma") or "").strip().lower() in ("orçamento", "orcamento")
                for p in pags
            )
        return getattr(self, "_active_forma", "").strip().lower() in ("orçamento", "orcamento")

    def _is_venda_a_prazo_mode(self) -> bool:
        """Retorna True se Venda a Prazo foi lançada nos pagamentos (ou selecionada antes de qualquer lançamento)."""
        pags = getattr(self, "_pagamentos_adicionados", [])
        if pags:
            return any(
                str(p.get("forma") or "").strip().lower() == "venda a prazo"
                for p in pags
            )
        return getattr(self, "_active_forma", "").strip().lower() == "venda a prazo"

    @staticmethod
    def _apply_pagto_btn_style(btn, text: str, enabled: bool, bg: str = "#0B1B33", fg: str = "#FFFFFF", active_bg: str = "#162B4E"):
        """Aplica texto, estado e paleta uniforme aos botões de pagamento."""
        if not btn or not btn.winfo_exists():
            return
        if hasattr(btn, "_pill_state"):
            st = btn._pill_state
            st["text"] = text
            st["enabled"] = bool(enabled)
            if not enabled:
                st["bg"] = "#DDD9CF"
                st["fg"] = "#94A3B8"
                st["active_bg"] = "#DDD9CF"
                btn.configure(cursor="arrow")
            else:
                st["bg"] = bg
                st["fg"] = fg
                st["active_bg"] = active_bg
                btn.configure(cursor="hand2")
            btn._redraw()
            return
        if not enabled:
            btn.configure(
                text=text,
                state="disabled",
                bg="#DDD9CF",
                fg="#94A3B8",
                disabledforeground="#94A3B8",
                activebackground="#DDD9CF",
                activeforeground="#94A3B8",
                cursor="arrow",
            )
            return
        btn.configure(
            text=text,
            state="normal",
            bg=bg,
            fg=fg,
            disabledforeground=fg,
            activebackground=active_bg,
            activeforeground=fg,
            cursor="hand2",
        )

    def _update_pagto_finalizar_btn(self):
        """Atualiza estado, texto e cor do botão inferior conforme pagamentos lançados."""
        btn = getattr(self, "_btn_finalizar", None)
        if not btn or not btn.winfo_exists():
            return
        is_orc = self._is_orcamento_mode()
        is_prazo = (not is_orc) and self._is_venda_a_prazo_mode()
        if is_orc and getattr(self, "_editing_orcamento_codigo", None):
            txt = "ATUALIZAR ORÇAMENTO (F2)"
        elif is_orc:
            txt = "GERAR ORÇAMENTO (F2)"
        elif is_prazo:
            txt = "GERAR VENDA A PRAZO (F2)"
        else:
            txt = "FINALIZAR (F2)"

        can_fin = self._pagto_can_finalize()
        if is_orc:
            self._apply_pagto_btn_style(btn, txt, can_fin, bg="#FEF08A", fg="#713F12", active_bg="#FDE047")
        elif is_prazo:
            self._apply_pagto_btn_style(btn, txt, can_fin, bg="#F57C00", fg="#FFFFFF", active_bg="#EF6C00")
        else:
            self._apply_pagto_btn_style(btn, txt, can_fin, bg="#0B1B33", fg="#FFFFFF", active_bg="#162B4E")

    def _update_pagto_action_buttons(self):
        """Atualiza textos, estado e cores dos botões RECEBER/LANÇAR e FINALIZAR/GERAR ORÇAMENTO."""
        _, _, _, _, a_receber, _ = self._pagto_totals()
        rec_tot_str = f"R$ {a_receber:.2f}".replace(".", ",")
        forma_l = getattr(self, "_active_forma", "Dinheiro").strip().lower()
        is_prazo_tab = forma_l == "venda a prazo"
        is_orc_tab = forma_l in ("orçamento", "orcamento")

        if is_prazo_tab:
            rec_btn_txt = "LANÇAR VENDA A PRAZO"
            rec_link_txt = f"LANÇAR VALOR TOTAL ({rec_tot_str}) (INSERT)"
        elif is_orc_tab:
            rec_btn_txt = "LANÇAR ORÇAMENTO"
            rec_link_txt = f"LANÇAR VALOR TOTAL ({rec_tot_str}) (INSERT)"
        else:
            rec_btn_txt = "RECEBER"
            rec_link_txt = f"RECEBER VALOR TOTAL ({rec_tot_str}) (INSERT)"

        if hasattr(self, "_lbl_rec_total") and self._lbl_rec_total.winfo_exists():
            self._lbl_rec_total.configure(text=rec_link_txt)

        if hasattr(self, "_btn_receber") and self._btn_receber.winfo_exists():
            can_launch = (
                self._pagto_cents > 0
                or ((is_prazo_tab or is_orc_tab) and a_receber > 0.005)
            )
            if is_orc_tab:
                self._apply_pagto_btn_style(
                    self._btn_receber, rec_btn_txt, can_launch,
                    bg="#FEF08A", fg="#713F12", active_bg="#FDE047",
                )
            elif is_prazo_tab:
                self._apply_pagto_btn_style(
                    self._btn_receber, rec_btn_txt, can_launch,
                    bg="#F57C00", fg="#FFFFFF", active_bg="#EF6C00",
                )
            else:
                self._apply_pagto_btn_style(
                    self._btn_receber, rec_btn_txt, can_launch,
                    bg="#0B1B33", fg="#FFFFFF", active_bg="#162B4E",
                )

        self._update_pagto_finalizar_btn()

    def _update_pagto_tabs(self):
        """Atualiza a aba ativa de pagamento e o badge do cabeçalho."""
        for fn, (tab, _lbl) in getattr(self, "_pagto_tab_widgets", {}).items():
            if hasattr(tab, "_render"):
                tab._render()
        if hasattr(self, "_update_forma_badge"):
            self._update_forma_badge(self._active_forma)
        self._update_pagto_action_buttons()

    def _refresh_pagto_list(self):
        """Redesenha os pagamentos adicionados em cards modernos ou exibe estado vazio."""
        if not hasattr(self, "_pagto_list_container") or not self._pagto_list_container.winfo_exists():
            return

        for child in self._pagto_list_container.winfo_children():
            child.destroy()

        empty_f = getattr(self, "_pagto_list_empty_frame", None)
        if not self._pagamentos_adicionados:
            if empty_f is not None and empty_f.winfo_exists():
                for ch in empty_f.winfo_children():
                    ch.destroy()
                empty_f.place(x=0, y=0, relwidth=1.0, relheight=1.0)
                box = tk.Frame(empty_f, bg="#FFFFFF")
                box.place(relx=0.5, rely=0.48, anchor="center")
                if not hasattr(self, "_ico_card_empty") or self._ico_card_empty is None:
                    self._ico_card_empty = _draw_card_empty_icon((46, 32))
                lbl_ico = tk.Label(box, image=self._ico_card_empty, bg="#FFFFFF", bd=0)
                lbl_ico.pack(anchor="center")
                lbl_ico._img = self._ico_card_empty
                tk.Label(
                    box, text="Nenhum pagamento adicionado",
                    font=_get_font(10.0), fg="#94A3B8", bg="#FFFFFF", bd=0,
                ).pack(anchor="center", pady=(8, 0))
            return

        if empty_f is not None and empty_f.winfo_exists():
            empty_f.place_forget()

        ROW_H = 54
        REM_W, REM_H = 74, 28
        rem_n = _make_box_img(REM_W, REM_H, 8, _hex_to_rgba("#FFF5F5"), _hex_to_rgba("#FECACA"), 1.0, master=self._pagto_list_container)
        rem_h = _make_box_img(REM_W, REM_H, 8, _hex_to_rgba("#FEE2E2"), _hex_to_rgba("#F87171"), 1.0, master=self._pagto_list_container)
        self._pagto_rem_refs = (rem_n, rem_h)

        for idx, pag in enumerate(self._pagamentos_adicionados):
            card_cv = tk.Canvas(self._pagto_list_container, height=ROW_H, bg="#FFFFFF", bd=0, highlightthickness=0)
            card_cv.pack(fill="x", pady=(0, 8), padx=(2, 4))

            def _draw_pay_card(_e=None, cv=card_cv, i=idx, p=pag):
                cw = int(cv.winfo_width() or 520)
                if cw < 80:
                    return
                forma_l = str(p.get("forma", "")).strip().lower()
                if forma_l == "venda a prazo":
                    strip_hex = "#F57C00"
                elif forma_l in ("orçamento", "orcamento"):
                    strip_hex = "#FACC15"
                else:
                    strip_hex = "#0B1B33"
                if not hasattr(cv, "_card_cache"):
                    cv._card_cache = {}
                im_bg = cv._card_cache.get((cw, strip_hex))
                if im_bg is None:
                    sc = 4
                    W, H = cw * sc, ROW_H * sc
                    rad = 10 * sc
                    im = Image.new("RGBA", (W, H), _hex_to_rgba("#FFFFFF"))
                    d = ImageDraw.Draw(im)
                    d.rounded_rectangle(
                        [0, 0, W - 1, H - 1],
                        radius=rad,
                        fill=_hex_to_rgba("#FAF8F4"),
                        outline=_hex_to_rgba("#D8D3C8"),
                        width=max(4, int(1.25 * sc)),
                    )
                    # Faixa colorida arredondada restrita à borda esquerda
                    strip_mask = Image.new("L", (W, H), 0)
                    smd = ImageDraw.Draw(strip_mask)
                    smd.rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=255)
                    smd.rectangle([5 * sc, 0, W, H], fill=0)
                    strip = Image.new("RGBA", (W, H), _hex_to_rgba(strip_hex))
                    im.paste(strip, (0, 0), strip_mask)
                    im_bg = ImageTk.PhotoImage(im.resize((cw, ROW_H), Image.Resampling.LANCZOS), master=cv)
                    cv._card_cache[(cw, strip_hex)] = im_bg
                cv._bg_ref = im_bg
                cv.delete("all")
                cv.create_image(0, 0, image=im_bg, anchor="nw")
                cv.create_text(
                    16, 17, text=p["forma"],
                    font=_get_font(10.2, "bold"), fill="#0F172A", anchor="w",
                )
                cv.create_text(
                    16, 36, text=f"Pagamento #{i + 1}",
                    font=_get_font(8.8), fill="#64748B", anchor="w",
                )
                v_str = f"R$ {p['valor']:.2f}".replace(".", ",")
                cv.create_text(
                    cw - REM_W - 24, ROW_H / 2.0, text=v_str,
                    font=_get_font(11.0, "bold"), fill="#0B1B33", anchor="e",
                )

            card_cv.bind("<Configure>", _draw_pay_card)
            card_cv.bind("<MouseWheel>", lambda e: scroll_canvas_wheel(self._pagto_list_cv, e, step_scale=0.45, sync_idle=False))

            rem_cv = tk.Canvas(card_cv, width=REM_W, height=REM_H, bg="#FAF8F4", bd=0, highlightthickness=0, cursor="hand2")
            rem_cv.place(relx=1.0, rely=0.5, x=-12, anchor="e")
            rem_bg_id = rem_cv.create_image(0, 0, image=rem_n, anchor="nw")
            rem_cv.create_text(REM_W / 2.0, REM_H / 2.0, text="Remover", font=_get_font(8.8, "bold"), fill="#DC2626", anchor="center")
            rem_cv.bind("<Enter>", lambda _e, rc=rem_cv, bid=rem_bg_id: rc.itemconfigure(bid, image=rem_h))
            rem_cv.bind("<Leave>", lambda _e, rc=rem_cv, bid=rem_bg_id: rc.itemconfigure(bid, image=rem_n))
            rem_cv.bind("<Button-1>", lambda _e, i=idx: self._pagto_remover(i))

    def _pagto_digit(self, d: int):
        if self._pagto_cents < 100_000_00:
            self._pagto_cents = self._pagto_cents * 10 + d
            self._update_pagto_ui()

    def _pagto_backspace(self):
        self._pagto_cents = self._pagto_cents // 10
        self._update_pagto_ui()

    def _pagto_clear(self):
        self._pagto_cents = 0
        self._update_pagto_ui()

    def _pagto_add_quick(self, val: int):
        if self._pagto_cents + val * 100 < 100_000_00:
            self._pagto_cents += val * 100
            self._update_pagto_ui()

    def _pagto_receber(self):
        val = self._pagto_cents / 100.0
        forma_l = getattr(self, "_active_forma", "").strip().lower()
        if val <= 0 and forma_l in ("venda a prazo", "orçamento", "orcamento"):
            _, _, _, _, a_receber, _ = self._pagto_totals()
            if a_receber > 0.005:
                val = a_receber
        if val <= 0:
            return
        self._pagamentos_adicionados.append({
            "forma": self._active_forma,
            "valor": val
        })
        self._pagto_cents = 0
        self._update_pagto_ui()

    def _pagto_receber_total(self):
        _, _, _, _, a_receber, _ = self._pagto_totals()
        if a_receber <= 0:
            return
        self._pagamentos_adicionados.append({
            "forma": self._active_forma,
            "valor": a_receber
        })
        self._pagto_cents = 0
        self._update_pagto_ui()

    def _pagto_remover(self, index: int):
        if 0 <= index < len(self._pagamentos_adicionados):
            self._pagamentos_adicionados.pop(index)
            self._update_pagto_ui()

    def _save_or_update_orcamento(self, pagamentos: list | None = None):
        """Salva novo orçamento ou atualiza orçamento em edição sem registrar venda."""
        _, _, tot_liq, _, _, _ = self._pagto_totals()
        pags = list(pagamentos) if pagamentos else [{"forma": "Orçamento", "valor": round(tot_liq, 2)}]
        orc_payload = {
            "total_liquido": tot_liq,
            "pagamentos": pags,
            "itens": list(self.cart_items),
            "cliente": self.cliente_nome,
            "cliente_id": getattr(self, "cliente_id", None),
            "vendedor": self.vendedor_nome,
            "cpf_nota": self.cpf_nota,
            "orcamento": True,
            "status": "Orçamento",
        }
        edit_cod = getattr(self, "_editing_orcamento_codigo", None)
        edit_num = getattr(self, "_editing_orcamento_numero", None)
        saved_orc = None
        try:
            if edit_cod or edit_num not in (None, ""):
                saved_orc = update_orcamento(edit_cod or "", orc_payload, fallback_numero=edit_num)
            if saved_orc is None:
                saved_orc = add_orcamento(orc_payload)
        except Exception as e:
            print(f"[caixa] Erro ao salvar orçamento em vendas_db: {e}")

        self.cart_items.clear()
        self.cpf_nota = ""
        self._editing_orcamento_codigo = None
        self._editing_orcamento_numero = None
        self._orcamento_edit_intent = False
        self._pagamentos_adicionados.clear()
        self._pagto_cents = 0
        if getattr(self, "_in_pagamento_view", False):
            self._close_pagamento_view()
        else:
            self._refresh_cart_table()
        self._update_balcao_primary_btn()

        if hasattr(self, "_app") and self._app and hasattr(self._app, "show_toast"):
            num_orc = (saved_orc or {}).get("numero", "")
            verb = "atualizado" if edit_cod else "salvo"
            self._app.show_toast(
                f"Orçamento Nº {num_orc} {verb}! Altere ou registre a venda em Últimas Vendas.".strip()
            )
        return saved_orc

    def _pagto_finalizar(self):
        if not self.cart_items:
            messagebox.showinfo("Balcão", "O carrinho está vazio! Adicione produtos antes de finalizar.")
            return
        if not self._pagto_can_finalize():
            return

        tot_bruto, tot_desc, tot_liq, tot_rec, _, troco = self._pagto_totals()
        is_orcamento = self._is_orcamento_mode()

        if is_orcamento:
            self._save_or_update_orcamento(self._pagamentos_adicionados)
            return

        sale_data = {
            "total_bruto": tot_bruto,
            "total_desconto": tot_desc,
            "total_liquido": tot_liq,
            "total_recebido": tot_rec,
            "troco": troco,
            "pagamentos": list(self._pagamentos_adicionados),
            "itens": list(self.cart_items),
            "cliente": self.cliente_nome,
            "cliente_id": getattr(self, "cliente_id", None),
            "vendedor": self.vendedor_nome,
            "cpf_nota": self.cpf_nota,
        }
        edit_num = getattr(self, "_editing_orcamento_numero", None)
        if edit_num not in (None, ""):
            sale_data["numero"] = edit_num

        # Registra no banco de dados de últimas vendas
        try:
            saved_v = add_venda(sale_data)
            if isinstance(saved_v, dict):
                if saved_v.get("numero") not in (None, ""):
                    sale_data["numero"] = saved_v.get("numero")
                if saved_v.get("codigo"):
                    sale_data["codigo"] = saved_v.get("codigo")
            edit_cod = getattr(self, "_editing_orcamento_codigo", None)
            if edit_cod:
                delete_orcamento(edit_cod)
            sync_cupons_usage_from_vendas()
        except Exception as e:
            print(f"[caixa] Erro ao registrar venda em vendas_db: {e}")

        # Limpa o carrinho e reseta a tela de pagamento
        self.cart_items.clear()
        self.cpf_nota = ""
        self._editing_orcamento_codigo = None
        self._editing_orcamento_numero = None
        self._orcamento_edit_intent = False
        self._pagamentos_adicionados.clear()
        self._pagto_cents = 0
        self._close_pagamento_view()
        self._update_balcao_primary_btn()

        # Navega para a tela de venda finalizada
        if hasattr(self, "_app") and self._app and hasattr(self._app, "_get_page"):
            final_p = self._app._get_page("final_venda")
            if hasattr(final_p, "set_sale_data"):
                final_p.set_sale_data(sale_data)
            self._app.navigate("final_venda")
        elif hasattr(self, "_nav") and self._nav:
            self._nav("final_venda")

    def _on_pagto_key(self, event):
        """Trata teclas na tela de pagamento."""
        from data.atalhos_db import get_shortcut_keys, normalize_event, normalize_key_combo
        k = event.keysym
        combo = normalize_event(event)

        if k in ("Escape",):
            if event.state & 0x0001:
                self._close_pagamento_view()
                return "break"
            if self._pagto_cents > 0:
                self._pagto_clear()
            else:
                self._close_pagamento_view()
            return "break"

        if k in ("Return", "KP_Enter") or combo == normalize_key_combo(get_shortcut_keys("pagto_receber")):
            if self._pagto_cents > 0:
                self._pagto_receber()
            else:
                self._pagto_finalizar()
            return "break"

        if k in ("Insert",) or combo == normalize_key_combo(get_shortcut_keys("pagto_receber_total")):
            self._pagto_receber_total()
            return "break"

        if k in ("F2",) or combo == normalize_key_combo(get_shortcut_keys("pagto_finalizar")):
            self._pagto_finalizar()
            return "break"

        if k in ("F4",) or combo == normalize_key_combo(get_shortcut_keys("pagto_obs")):
            self._on_menu_opt_click()
            return "break"

        if k in ("F6",) or combo == normalize_key_combo(get_shortcut_keys("pagto_cpf")):
            if hasattr(self, "_entry_pagto_cpf") and self._entry_pagto_cpf.winfo_exists():
                self._entry_pagto_cpf.focus_set()
                self._entry_pagto_cpf.select_range(0, "end")
            return "break"

        if k in ("F7",) or combo == normalize_key_combo(get_shortcut_keys("pagto_doc_toggle")):
            if hasattr(self, "_toggle_pagto_cpf_mode") and callable(self._toggle_pagto_cpf_mode):
                self._toggle_pagto_cpf_mode()
            return "break"

        if k in ("Up",) or combo == normalize_key_combo(get_shortcut_keys("pagto_forma_ant")):
            formas = getattr(self, "_pagto_formas", [])
            if formas:
                cur = formas.index(self._active_forma) if self._active_forma in formas else 0
                self._active_forma = formas[(cur - 1) % len(formas)]
                self._update_pagto_tabs()
            return "break"

        if k in ("Down",) or combo == normalize_key_combo(get_shortcut_keys("pagto_forma_prox")):
            formas = getattr(self, "_pagto_formas", [])
            if formas:
                cur = formas.index(self._active_forma) if self._active_forma in formas else 0
                self._active_forma = formas[(cur + 1) % len(formas)]
                self._update_pagto_tabs()
            return "break"

        if k in ("BackSpace",):
            self._pagto_backspace()
            return "break"

        if k in ("c", "C", "Delete", "KP_Delete") or combo == normalize_key_combo(get_shortcut_keys("pagto_limpar")):
            self._pagto_clear()
            return "break"

        if k.isdigit():
            self._pagto_digit(int(k))
            return "break"
        if k.startswith("KP_") and k[3:].isdigit():
            self._pagto_digit(int(k[3:]))
            return "break"


    # ── Handlers de Busca ────────────────────────────────────────────────────

    def _on_lupa_click(self):
        """Ao clicar na lupa: se vazio/placeholder foca o campo; se tem texto pesquisa/adiciona."""
        if self._is_search_placeholder:
            self._entry_search.focus_set()
        else:
            self._on_search_enter()

    def _on_search_focus_in(self, _=None):
        self._search_focused = True
        if self._is_search_placeholder or self._entry_search.get().strip().lower() in ("buscar", self._SEARCH_PH.lower()):
            # Mantém _is_search_placeholder=True durante o delete() para o trace não disparar filtro/redraw
            self._is_search_placeholder = True
            self._entry_search.delete(0, "end")
            self._is_search_placeholder = False
            self._entry_search.configure(fg="#0F172A")
        if hasattr(self, "_redraw_search_box"):
            self._redraw_search_box()

    def _on_search_focus_out(self, _=None):
        self._search_focused = False
        cur = self._entry_search.get().strip()
        if not cur or cur.lower() in ("buscar", self._SEARCH_PH.lower()):
            was_placeholder = self._is_search_placeholder
            self._is_search_placeholder = True
            if cur != self._SEARCH_PH:
                self._entry_search.delete(0, "end")
                self._entry_search.insert(0, self._SEARCH_PH)
            self._entry_search.configure(fg="#7C8492")
            if not was_placeholder:
                self._refresh_products_grid()
        if hasattr(self, "_redraw_search_box"):
            self._redraw_search_box()

    def _on_search_escape(self, _=None):
        """Limpa a busca atual ao pressionar Escape e restaura a listagem de produtos."""
        self._is_search_placeholder = True
        self._entry_search.delete(0, "end")
        self._entry_search.insert(0, self._SEARCH_PH)
        self._entry_search.configure(fg="#7C8492")
        self._refresh_products_grid()
        try:
            self.focus_set()
        except Exception:
            pass
        return "break"

    def _on_search_enter(self):
        termo = "" if self._is_search_placeholder else self._search_var.get().strip()
        if termo and termo.lower() not in ("buscar", self._SEARCH_PH.lower()):
            prods = search_produtos(termo)
            if prods:
                self._on_product_card_click(prods[0])
                self._entry_search.delete(0, "end")
                self._on_search_focus_out()
                try:
                    self.focus_set()
                except Exception:
                    pass

    def _filter_products_from_search(self):
        if self._is_search_placeholder:
            return
        termo = self._search_var.get().strip()
        if termo and termo.lower() not in ("buscar", self._SEARCH_PH.lower()):
            prods = search_produtos(termo)
            self._refresh_products_grid(prods)
        else:
            self._refresh_products_grid()

    def redirect_key_to_search(self, event):
        """
        Redireciona qualquer tecla alfanumérica/símbolo digitada no Balcão diretamente para o campo de busca (lupa).
        Permite ao operador digitar o nome ou código de barras/produto sem precisar clicar antes na barra.
        """
        if getattr(self, "_in_pagamento_view", False):
            return self._on_pagto_key(event)
        if not hasattr(self, "_entry_search") or not self._entry_search.winfo_exists():
            return

        # Se houver diálogo modal aberto na aplicação, não rouba foco
        try:
            if self.grab_current() is not None:
                return
        except Exception:
            pass

        # Se outro campo de entrada (ex: código de barras ou CPF) estiver ativamente focado e visível, não rouba foco
        try:
            focused = self.focus_get()
            if focused and hasattr(focused, "winfo_viewable") and focused.winfo_viewable():
                if focused == self._entry_search:
                    return
                if focused in (getattr(self, "_entry_barcode", None), getattr(self, "_entry_doc", None)):
                    return
                cls_name = getattr(focused, "__class__", None)
                cls_name = cls_name.__name__ if cls_name else ""
                if any(t in cls_name for t in ("Entry", "Text", "CTkEntry", "CTkTextbox")):
                    return
        except Exception:
            pass

        char = getattr(event, "char", "")
        keysym = getattr(event, "keysym", "")

        # Se char estiver vazio (comum em teclas do teclado numérico KP_* no Windows), extrai de keysym
        if not char:
            if keysym.startswith("KP_") and len(keysym) == 4 and keysym[3:].isdigit():
                char = keysym[3:]
            elif keysym in ("KP_Decimal", "period", "comma"):
                char = ","
            elif len(keysym) == 1 and keysym.isprintable():
                char = keysym

        # Trata BackSpace
        if keysym == "BackSpace":
            self._entry_search.focus_set()
            if not self._is_search_placeholder:
                current_text = self._search_var.get()
                if current_text:
                    new_text = current_text[:-1]
                    self._entry_search.delete(0, "end")
                    if new_text:
                        self._entry_search.insert(0, new_text)
                    else:
                        self._on_search_focus_out()
                    self._filter_products_from_search()
            return "break"

        # Aceita caracteres imprimíveis (letras, números, pontuação, acentos, espaço)
        if not char or not char.isprintable() or char in ("\r", "\n", "\t"):
            return

        # Foca no campo de busca da lupa
        self._entry_search.focus_set()

        # Remove o placeholder "Buscar" se estiver ativo
        if self._is_search_placeholder:
            self._entry_search.delete(0, "end")
            self._entry_search.configure(fg="#212121")
            self._is_search_placeholder = False

        # Insere o caractere digitado no final
        self._entry_search.insert("end", char)
        self._entry_search.icursor("end")

        # Filtra os produtos com o novo termo
        self._filter_products_from_search()

        return "break"

    # ── Handlers de Código de Barras ─────────────────────────────────────────

    def _on_barcode_focus_in(self, _=None):
        self._barcode_focused = True
        if self._is_barcode_placeholder or self._entry_barcode.get().strip().lower() in ("cód. de barras", "cod. de barras"):
            self._is_barcode_placeholder = False
            self._entry_barcode.delete(0, "end")
            self._entry_barcode.configure(fg="#0F172A")
        if hasattr(self, "_redraw_barcode_box"):
            self._redraw_barcode_box()

    def _on_barcode_focus_out(self, _=None):
        self._barcode_focused = False
        cur = self._entry_barcode.get().strip().lower()
        if not cur or cur in ("cód. de barras", "cod. de barras"):
            self._is_barcode_placeholder = True
            self._entry_barcode.delete(0, "end")
            self._entry_barcode.insert(0, "Cód. de barras")
            self._entry_barcode.xview_moveto(0)
            self._entry_barcode.configure(fg="#7C8492")
        if hasattr(self, "_redraw_barcode_box"):
            self._redraw_barcode_box()

    def _on_barcode_enter(self):
        code = "" if self._is_barcode_placeholder else self._barcode_var.get().strip()
        if code:
            prod = find_produto_by_barcode(code)
            if prod:
                self._on_product_card_click(prod)
                self._entry_barcode.delete(0, "end")
            else:
                messagebox.showwarning("Código de barras", f"Nenhum produto cadastrado com o código '{code}'.")

    # ── Navegação e Atualização de Cliente / Vendedor ────────────────────────

    def _on_voltar(self):
        if getattr(self, "_in_pagamento_view", False):
            self._close_pagamento_view()
            return
        if self._nav:
            self._nav("home")

    def _on_cliente_click(self):
        """Alteração de cliente permitida apenas na página Home."""
        return

    def _on_vendedor_click(self):
        """Alteração de vendedor permitida apenas na página Home."""
        return

    def load_orcamento(self, orc: dict, open_pagamento: bool = False):
        """Carrega um orçamento no Balcão para alteração ou conversão em venda."""
        if not isinstance(orc, dict):
            return
        self.close_active_popups()
        if getattr(self, "_in_pagamento_view", False):
            self._close_pagamento_view()

        self.set_cliente(str(orc.get("cliente") or "CONSUMIDOR FINAL - PADRÃO"), cliente_id=orc.get("cliente_id"))
        self.cpf_nota = str(orc.get("cpf_nota") or "")
        self._editing_orcamento_codigo = str(orc.get("codigo") or "") or None
        self._editing_orcamento_numero = orc.get("numero")
        self._orcamento_edit_intent = (not open_pagamento) and bool(self._editing_orcamento_codigo)
        self._pagamentos_adicionados = []
        self._pagto_cents = 0

        loaded_items = []
        for raw_it in orc.get("itens") or []:
            it = dict(raw_it)
            nome_full = str(it.get("nome") or "Produto")
            if "nome_curto" not in it:
                it["nome_curto"] = nome_full.split(" - ", 1)[1] if " - " in nome_full else nome_full
            it.setdefault("unidade", "Un")
            it.setdefault("desconto", 0.0)
            preco = float(it.get("preco") or 0.0)
            qtd = float(it.get("quantidade") or 1.0)
            desc = float(it.get("desconto") or 0.0)
            it["preco"] = preco
            it["quantidade"] = qtd
            it["desconto"] = desc
            it["total"] = max(0.0, (preco * qtd) - desc)
            loaded_items.append(it)

        self.cart_items = loaded_items
        self._refresh_cart_table()
        self._update_totals()
        self._update_balcao_primary_btn()
        if open_pagamento and self.cart_items:
            self._open_pagamento_view()

    def _resolve_cliente_categoria(self, nome: str = "", cliente_id=None) -> str:
        """Obtém a categoria cadastrada do cliente selecionado (ex.: Padeiro, Varejo)."""
        try:
            cli = None
            if cliente_id is not None:
                cli = get_cliente_by_id(cliente_id)
            if cli is None and nome:
                n_clean = " ".join(str(nome).split()).casefold()
                if n_clean and n_clean != "consumidor final - padrão":
                    for c in get_all_clientes():
                        if isinstance(c, dict) and " ".join(str(c.get("nome") or "").split()).casefold() == n_clean:
                            cli = c
                            break
            if isinstance(cli, dict):
                return str(cli.get("categoria") or "").strip()
        except Exception:
            pass
        return ""

    def _get_active_cliente_categoria(self) -> str:
        cat = getattr(self, "cliente_categoria", None)
        if cat is None:
            cat = self._resolve_cliente_categoria(
                getattr(self, "cliente_nome", ""),
                getattr(self, "cliente_id", None),
            )
            self.cliente_categoria = cat
        return str(cat or "").strip()

    def _get_prod_preco_cliente(self, prod: dict) -> float:
        return get_produto_preco_para_cliente(prod, self._get_active_cliente_categoria())

    def sync_cupons_and_grid(self):
        """Reavalia tabela de preços por categoria de cliente e cupons automáticos no grid e carrinho."""
        cli_nom = getattr(self, "cliente_nome", "CONSUMIDOR FINAL - PADRÃO")
        cli_cat = self._get_active_cliente_categoria()
        if hasattr(self, "grid_canvas") and self.grid_canvas.winfo_exists():
            self._rendered_prod_keys = None
            self._refresh_products_grid()
        if getattr(self, "cart_items", None):
            prods_by_id = {p.get("id"): p for p in get_all_produtos()}
            changed = False
            for it in self.cart_items:
                prod_ref = prods_by_id.get(it.get("id"))
                if prod_ref is not None and not it.get("_manual_preco"):
                    new_preco = get_produto_preco_para_cliente(prod_ref, cli_cat)
                    if abs(float(it.get("preco") or 0.0) - new_preco) > 0.001:
                        it["preco"] = new_preco
                        changed = True
                rule = it.get("_disc_rule")
                if rule is not None and not rule.get("auto_cliente", False):
                    self._recalc_item_discount(it)
                    continue
                auto_d = get_best_auto_discount_for_product(cli_nom, it, quantidade=it.get("quantidade", 1.0))
                if auto_d is not None:
                    it["_disc_rule"] = {
                        "nome": auto_d["nome"],
                        "sub": auto_d["sub"],
                        "tipo": auto_d["tipo"],
                        "valor": auto_d["valor"],
                        "por_unidade": auto_d["por_unidade"],
                        "auto_cliente": True,
                    }
                    self._recalc_item_discount(it)
                    changed = True
                elif rule is not None and rule.get("auto_cliente", False):
                    it.pop("_disc_rule", None)
                    it["desconto"] = 0.0
                    self._recalc_item_discount(it)
                    changed = True
                else:
                    self._recalc_item_discount(it)
            if changed:
                self._refresh_cart_table()

    def set_cliente(self, nome: str, cliente_id=None):
        """Atualiza dinamicamente o nome, id e categoria do cliente no sub-cabeçalho e aplica preços/cupons."""
        self.cliente_nome = (nome or "CONSUMIDOR FINAL - PADRÃO").upper()
        self.cliente_id = cliente_id
        self.cliente_categoria = self._resolve_cliente_categoria(self.cliente_nome, cliente_id)
        if hasattr(self, "lbl_cliente_nome"):
            self.lbl_cliente_nome.configure(text=self.cliente_nome)
        self.sync_cupons_and_grid()

    def set_vendedor(self, nome: str):
        """Atualiza dinamicamente o nome do vendedor no sub-cabeçalho."""
        self.vendedor_nome = (nome or "ADMINISTRADOR").upper()
        if hasattr(self, "lbl_vendedor_nome"):
            self.lbl_vendedor_nome.configure(text=self.vendedor_nome)

    def close_active_popups(self) -> bool:
        """Fecha todos os popups/modais abertos desta página.
        Retorna True se pelo menos um popup foi fechado.
        Chamado por main.py antes de navegar para outra página."""
        closed = False
        _pairs = [
            ("_qty_popup",     "_qty_scrim"),
            ("_edit_popup",    "_edit_scrim"),
            ("_obs_popup",     "_obs_scrim"),
            ("_disc_popup",    "_disc_scrim"),
            ("_cfg_popup",     "_cfg_scrim"),
            ("_abandon_popup", "_abandon_scrim"),
            ("_pagto_popup",   "_pagto_scrim"),
        ]
        for pop_attr, scrim_attr in _pairs:
            pop   = getattr(self, pop_attr,   None)
            scrim = getattr(self, scrim_attr, None)
            if pop is not None or scrim is not None:
                setattr(self, pop_attr,   None)
                setattr(self, scrim_attr, None)
                try:
                    if pop:
                        pop.destroy()
                except Exception:
                    pass
                try:
                    if scrim:
                        scrim.destroy()
                except Exception:
                    pass
                closed = True
        return closed
