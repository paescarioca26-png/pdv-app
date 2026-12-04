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
    find_produto_by_barcode, search_produtos
)
from data.vendedores_db import get_active_vendedor
from data.atalhos_db import get_shortcut_display
from data.vendas_db import add_venda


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

CFG_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "caixa_config.json")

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

def _get_card_bg_image(w: int, h: int, bg: str, border: str, radius: int = 8):
    if w < 4 or h < 4:
        return None
    # Quantiza em blocos de 4px para compartilhar cache entre cards e evitar criação excessiva
    qw = max(4, int(round(w / 4.0) * 4))
    qh = max(4, int(round(h / 4.0) * 4))
    key = (qw, qh, bg, border, radius)
    if key in _CARD_BG_CACHE:
        return _CARD_BG_CACHE[key]
    try:
        from PIL import Image as PILImage, ImageDraw, ImageTk
        img = PILImage.new("RGBA", (qw, qh), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle(
            [0, 0, qw - 1, qh - 1],
            radius=radius,
            fill=bg,
            outline=border,
            width=1,
        )
        photo = ImageTk.PhotoImage(img)
        _CARD_BG_CACHE[key] = photo
        return photo
    except Exception:
        return None


def _load_icon(filename: str, fallback_func=None, size=None):
    """Carrega o ícone PNG oficial de assets/icons ou gera via fallback."""
    path = os.path.join(ICONS_DIR, filename)
    if os.path.exists(path):
        try:
            im = Image.open(path).convert("RGBA")
            if size:
                im = im.resize(size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(im)
        except Exception:
            pass
    if fallback_func:
        return ImageTk.PhotoImage(fallback_func(size or (20, 20)))
    return None


def _load_tinted_icon(filename: str, color=(97, 97, 97, 255), size=(18, 18), fallback_func=None):
    """Carrega um ícone PNG de assets/icons, aplica tintura na cor especificada e redimensiona."""
    path = os.path.join(ICONS_DIR, filename)
    if os.path.exists(path):
        try:
            im = Image.open(path).convert("RGBA")
            r, g, b, a = im.split()
            color_img = Image.new("RGBA", im.size, color)
            tinted = Image.composite(color_img, Image.new("RGBA", im.size, (0, 0, 0, 0)), a)
            tinted = tinted.resize(size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(tinted)
        except Exception:
            pass
    if fallback_func:
        return ImageTk.PhotoImage(fallback_func(size))
    return None


def _load_person_icon(size=(18, 18), color=(97, 97, 97, 255)):
    """Carrega ou desenha o ícone de pessoa cinza."""
    path = os.path.join(ICONS_DIR, "icon_person_solid.png")
    if os.path.exists(path):
        try:
            im = Image.open(path).convert("RGBA")
            r, g, b, a = im.split()
            color_img = Image.new("RGBA", im.size, color)
            tinted = Image.composite(color_img, Image.new("RGBA", im.size, (0, 0, 0, 0)), a)
            tinted = tinted.resize(size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(tinted)
        except Exception:
            pass

    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w, h = size
    d.ellipse([w * 0.28, h * 0.08, w * 0.72, h * 0.52], fill=color)
    d.pieslice([w * 0.10, h * 0.52, w * 0.90, h * 1.12], 180, 360, fill=color)
    return ImageTk.PhotoImage(im)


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

class CaixaPage(ctk.CTkFrame):
    """
    Página do Balcão (Frente de Caixa) ConnectPlug.
    """

    def __init__(self, parent, navigate_callback=None, app=None, **kwargs):
        super().__init__(parent, fg_color="#FFFFFF", corner_radius=0, **kwargs)
        self._nav = navigate_callback or (lambda _: None)
        self._app = app

        # Dados da venda
        self.cliente_nome = "CONSUMIDOR FINAL - PADRÃO"
        self.vendedor_nome = "CONTA TESTE"
        self.cpf_nota = ""
        self.categoria_ativa = "PANIFICADORA"

        if self._app and hasattr(self._app, "active_cliente") and self._app.active_cliente:
            self.cliente_nome = self._app.active_cliente.get("nome", self.cliente_nome)
        if self._app and hasattr(self._app, "active_vendedor") and self._app.active_vendedor:
            self.vendedor_nome = self._app.active_vendedor.get("nome", self.vendedor_nome)

        # Itens no carrinho (inicia exatamente com os itens exibidos na foto de referência)
        self.cart_items = [
            {
                "id": 11,
                "codigo": 11,
                "nome": "11 - Bolo Morango",
                "nome_curto": "Bolo Morango",
                "preco": 22.90,
                "quantidade": 1.0,
                "unidade": "Kg",
                "desconto": 0.0,
                "total": 22.90,
            },
            {
                "id": 12,
                "codigo": 12,
                "nome": "12 - Bolo fatia",
                "nome_curto": "Bolo fatia",
                "preco": 6.25,
                "quantidade": 1.0,
                "unidade": "Un",
                "desconto": 0.0,
                "total": 6.25,
            },
            {
                "id": 11,
                "codigo": 11,
                "nome": "11 - Bolo Morango",
                "nome_curto": "Bolo Morango",
                "preco": 22.90,
                "quantidade": 1.0,
                "unidade": "Kg",
                "desconto": 0.0,
                "total": 22.90,
            },
        ]

        self._pending_quantity = None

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

    def _create_modal_scrim(self, on_close=None):
        """Cria backdrop escurecido semi-transparente (scrim) sobre o PDV ao abrir qualquer modal."""
        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx()
        ry = root.winfo_rooty()
        rw = root.winfo_width()
        rh = root.winfo_height()
        scrim = tk.Toplevel(root)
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
        self._ico_filter = _load_icon("modal_filter.png", _fb_filter, (24, 16))
        self._ico_minus  = _load_icon("icon_minus_circle.png", _load_minus_icon, (14, 14))
        self._ico_trash  = self._ico_trash_red or _load_trash_icon((18, 18))
        self._ico_menu   = self._ico_barcode_bars or _load_menu_bars_icon((18, 18))
        self._ico_cart   = self._ico_cart_add or _load_tinted_icon("icon_cart_solid.png", color=(97, 97, 97, 255), size=(17, 17))
        self._ico_gear   = self._ico_gear_settings or _load_tinted_icon("icon_gear_hd.png", color=(97, 97, 97, 255), size=(17, 17))

    def _create_pencil_hover_pair(self, bg_hex, size=(28, 28), pencil_size=(11, 11)):
        """Gera par de ícones (normal e com bola de destaque no hover) para a cor de fundo da linha."""
        path = os.path.join(ICONS_DIR, "icon_pencil_navy.png")
        if os.path.exists(path):
            try:
                pencil_master = Image.open(path).convert("RGBA")
            except Exception:
                pencil_master = _fb_pencil(pencil_size)
        else:
            pencil_master = _fb_pencil(pencil_size)

        pencil = pencil_master.resize(pencil_size, Image.Resampling.LANCZOS)
        px = (size[0] - pencil_size[0]) // 2
        py = (size[1] - pencil_size[1]) // 2

        # 1. Normal (fundo da linha + lápis centralizado)
        im_norm = Image.new("RGBA", size, bg_hex + "FF")
        im_norm.alpha_composite(pencil, (px, py))

        # 2. Hover (fundo da linha + círculo suave de destaque + lápis centralizado)
        scale = 4
        big = (size[0] * scale, size[1] * scale)
        c_im = Image.new("RGBA", big, (0, 0, 0, 0))
        d = ImageDraw.Draw(c_im)
        d.ellipse([scale, scale, big[0] - scale - 1, big[1] - scale - 1], fill=(33, 150, 243, 30))
        c_smooth = c_im.resize(size, Image.Resampling.LANCZOS)

        im_hov = Image.new("RGBA", size, bg_hex + "FF")
        im_hov.alpha_composite(c_smooth, (0, 0))
        im_hov.alpha_composite(pencil, (px, py))

        return ImageTk.PhotoImage(im_norm), ImageTk.PhotoImage(im_hov)

    def _create_obs_chevron_pair(self, bg_hex, direction="down", size=(26, 26)):
        """Gera par de ícones (normal, hover) com botão circular e chevron nítido para observações."""
        scale = 4
        big = (size[0] * scale, size[1] * scale)
        cx, cy = big[0] / 2, big[1] / 2
        hw = 17  # largura da asa da seta (~4.2px final)
        hh = 10  # altura da asa da seta (~2.5px final)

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
            smooth = c_im.resize(size, Image.Resampling.LANCZOS)
            final_im = Image.new("RGBA", size, bg_hex + "FF")
            final_im.alpha_composite(smooth, (0, 0))
            return ImageTk.PhotoImage(final_im)

        # Normal: círculo suave (alpha 20) e chevron cinza escuro (#616161)
        im_norm = _render(20, (97, 97, 97, 255))
        # Hover: círculo mais perceptível (alpha 42) e chevron quase preto (#212121)
        im_hov  = _render(42, (33, 33, 33, 255))
        return im_norm, im_hov

    # ─────────────────────────────────────────────────────────────────────────
    # 1. Sub-Cabeçalho Superior (< VOLTAR | CLIENTE ... VENDEDOR [☰])
    # ─────────────────────────────────────────────────────────────────────────

    def _build_sub_header(self):
        # ── Barra fundo #F5F5F5, altura 50px — idêntica à referência ConnectPlug ──
        bar = tk.Frame(self, bg="#F5F5F5", height=50, bd=0)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)

        # Borda inferior 1px cinza
        tk.Frame(self, bg="#E0E0E0", height=1).pack(side="top", fill="x")

        # ── LADO ESQUERDO (100% idêntico à imagem de referência) ──────────────
        left_box = tk.Frame(bar, bg="#F5F5F5")
        left_box.pack(side="left", fill="y")

        # ‹ VOLTAR (SHIFT + ESC) — chevron azul + textos centralizados
        self.btn_voltar = tk.Frame(left_box, bg="#F5F5F5", cursor="hand2")
        self.btn_voltar.pack(side="left", fill="y", padx=(16, 14))

        if self._ico_chevron:
            lbl_arr = tk.Label(
                self.btn_voltar, image=self._ico_chevron,
                bg="#F5F5F5", bd=0,
            )
        else:
            lbl_arr = tk.Label(
                self.btn_voltar, text="‹",
                font=_get_font(14, "bold"),
                fg="#1976D2", bg="#F5F5F5", bd=0,
            )
        lbl_arr.pack(side="left", padx=(0, 10))

        txt_voltar_box = tk.Frame(self.btn_voltar, bg="#F5F5F5")
        txt_voltar_box.pack(side="left", fill="y", pady=6)

        lbl_v_txt = tk.Label(
            txt_voltar_box, text="VOLTAR",
            font=_get_font(11),
            fg="#424242", bg="#F5F5F5", bd=0,
            anchor="center",
        )
        lbl_v_txt.pack(side="top", fill="x")

        lbl_sc = tk.Label(
            txt_voltar_box, text="(SHIFT + ESC)",
            font=_get_font(8),
            fg="#757575", bg="#F5F5F5", bd=0,
            anchor="center",
        )
        lbl_sc.pack(side="top", fill="x")

        for w in (self.btn_voltar, lbl_arr, txt_voltar_box, lbl_v_txt, lbl_sc):
            w.bind("<Button-1>", lambda _: self._on_voltar())
            w.bind("<Enter>", lambda _: [self.btn_voltar.configure(bg="#EAEAEA"), txt_voltar_box.configure(bg="#EAEAEA"), lbl_arr.configure(bg="#EAEAEA"), lbl_v_txt.configure(bg="#EAEAEA"), lbl_sc.configure(bg="#EAEAEA")])
            w.bind("<Leave>", lambda _: [self.btn_voltar.configure(bg="#F5F5F5"), txt_voltar_box.configure(bg="#F5F5F5"), lbl_arr.configure(bg="#F5F5F5"), lbl_v_txt.configure(bg="#F5F5F5"), lbl_sc.configure(bg="#F5F5F5")])

        # Divisor vertical que ocupa 100% da altura da barra
        tk.Frame(left_box, bg="#D7D7D7", width=1).pack(side="left", fill="y")

        # 👤 CONSUMIDOR FINAL - PADRÃO (somente exibição; alteração apenas na Home)
        self.btn_cliente = tk.Frame(left_box, bg="#F5F5F5")
        self.btn_cliente.pack(side="left", fill="y", padx=(20, 0))

        ico_c = self._ico_person_vendedor or self._ico_person
        lbl_c_ico = tk.Label(self.btn_cliente, image=ico_c, bg="#F5F5F5", bd=0)
        lbl_c_ico.pack(side="left", padx=(0, 10))

        self.lbl_cliente_nome = tk.Label(
            self.btn_cliente,
            text=self.cliente_nome,
            font=_get_font(9.5),
            fg="#424242", bg="#F5F5F5", bd=0,
        )
        self.lbl_cliente_nome.pack(side="left", padx=(0, 12))

        # Tooltip do cliente (exibe 'Cliente: Consumidor Final - Padrão')
        self._tip_cliente = PDVToolTip(
            (self.btn_cliente, lbl_c_ico, self.lbl_cliente_nome),
            lambda: f"Cliente: {self.cliente_nome.title()}",
            offset_y=7,
        )

        # ── LADO DIREITO (100% idêntico à imagem de referência) ───────────────
        right_box = tk.Frame(bar, bg="#F5F5F5")
        right_box.pack(side="right", fill="y", padx=(0, 16))

        # Ícone de bloco de notas com lápis (edit_note) no extremo direito
        ico_note = self._ico_edit_note or self._ico_menu
        self.btn_menu_opt = tk.Label(
            right_box, image=ico_note,
            bg="#F5F5F5", bd=0, cursor="hand2",
        )
        self.btn_menu_opt.pack(side="right", padx=(0, 0))
        self.btn_menu_opt.bind("<Button-1>", lambda _: self._on_menu_opt_click())
        self.btn_menu_opt.bind("<Enter>", lambda _: self.btn_menu_opt.configure(bg="#EAEAEA"))
        self.btn_menu_opt.bind("<Leave>", lambda _: self.btn_menu_opt.configure(bg="#F5F5F5"))

        # Tooltip para o ícone de observação da venda
        self._tip_menu_opt = PDVToolTip(
            self.btn_menu_opt,
            "Observa\u00e7\u00e3o da venda",
            offset_y=7,
            align="right",
        )

        # 👤 CONTA TESTE — ícone pessoa + nome (somente exibição; alteração apenas na Home)
        self.btn_vendedor = tk.Frame(right_box, bg="#F5F5F5")
        self.btn_vendedor.pack(side="right", fill="y", padx=(0, 26))

        ico_v = self._ico_person_vendedor or self._ico_person
        lbl_v_ico = tk.Label(self.btn_vendedor, image=ico_v, bg="#F5F5F5", bd=0)
        lbl_v_ico.pack(side="left", padx=(0, 6))

        self.lbl_vendedor_nome = tk.Label(
            self.btn_vendedor,
            text=self.vendedor_nome,
            font=_get_font(9.5),
            fg="#424242", bg="#F5F5F5", bd=0,
        )
        self.lbl_vendedor_nome.pack(side="left", padx=(0, 4))

        # Tooltip do vendedor (exibe 'Vendedor: Conta Teste')
        self._tip_vendedor = PDVToolTip(
            (self.btn_vendedor, lbl_v_ico, self.lbl_vendedor_nome),
            lambda: f"Vendedor: {self.vendedor_nome.title()}",
            offset_y=7,
        )

    # ─────────────────────────────────────────────────────────────────────────
    # 2. Barra de Busca e Código de Barras (Altura 45px)
    # ─────────────────────────────────────────────────────────────────────────

    def _build_search_barcode_bar(self):
        self._search_bar = tk.Frame(self, bg="#FFFFFF", height=45, bd=0)
        self._search_bar.pack(side="top", fill="x")
        self._search_bar.pack_propagate(False)
        bar = self._search_bar

        # Borda inferior 1px sutil
        self._search_bar_divider = tk.Frame(self, bg="#E0E0E0", height=1)
        self._search_bar_divider.pack(side="top", fill="x")

        # ── 1. Botões de Ação no Extremo Direito: [🛒⁺] [🗑️] [⚙️] ────────────
        # Fundo #F5F5F5 e largura ajustada para 165px (~55px por botao)
        actions_box = tk.Frame(bar, bg="#F5F5F5", width=165)
        actions_box.pack(side="right", fill="y")
        actions_box.pack_propagate(False)
        actions_box.grid_propagate(False)

        actions_box.grid_rowconfigure(0, weight=1)
        actions_box.grid_columnconfigure(0, weight=1)
        actions_box.grid_columnconfigure(1, weight=1)
        actions_box.grid_columnconfigure(2, weight=1)

        # 🛒⁺ Carrinho com add e exibicao da quantidade pendente
        self.btn_cart = tk.Label(
            actions_box,
            image=self._ico_cart_add or self._ico_cart,
            text="",
            compound="left",
            font=_get_font(11),
            fg="#616161",
            bg="#F5F5F5",
            bd=0,
            cursor="hand2",
        )
        self.btn_cart.grid(row=0, column=0, sticky="nsew")
        self.btn_cart.bind("<Button-1>", lambda _: self._on_cart_button_click())
        self.btn_cart.bind("<Enter>", lambda _: self.btn_cart.configure(bg="#E5E5E5"))
        self.btn_cart.bind("<Leave>", lambda _: self.btn_cart.configure(bg="#F5F5F5"))

        # Tooltip para o botão do carrinho (Inserir Quantidade (F10))
        self._tip_cart = PDVToolTip(
            self.btn_cart,
            "Inserir Quantidade (F10)",
            offset_y=7,
        )

        # 🗑️ Lixeira Vermelha
        self.btn_trash = tk.Label(actions_box, image=self._ico_trash_red or self._ico_trash, bg="#F5F5F5", bd=0, cursor="hand2")
        self.btn_trash.grid(row=0, column=1, sticky="nsew")
        self.btn_trash.bind("<Button-1>", lambda _: self._clear_cart_confirm())
        self.btn_trash.bind("<Enter>", lambda _: self.btn_trash.configure(bg="#F5E0DE"))
        self.btn_trash.bind("<Leave>", lambda _: self.btn_trash.configure(bg="#F5F5F5"))

        # Tooltip para a lixeira (Abandonar venda (CTRL + DEL))
        self._tip_trash = PDVToolTip(
            self.btn_trash,
            "Abandonar venda (CTRL + DEL)",
            offset_y=7,
        )

        # ⚙️ Configurações
        self.btn_gear = tk.Label(actions_box, image=self._ico_gear_settings or self._ico_gear, bg="#F5F5F5", bd=0, cursor="hand2")
        self.btn_gear.grid(row=0, column=2, sticky="nsew")
        self.btn_gear.bind("<Button-1>", lambda _: self._on_config_balcao())
        self.btn_gear.bind("<Enter>", lambda _: self.btn_gear.configure(bg="#E5E5E5"))
        self.btn_gear.bind("<Leave>", lambda _: self.btn_gear.configure(bg="#F5F5F5"))

        # Tooltip para configurações (Configurações do caixa (CTRL + SHIFT + Q))
        self._tip_gear = PDVToolTip(
            self.btn_gear,
            "Configura\u00e7\u00f5es do caixa (CTRL + SHIFT + Q)",
            offset_y=7,
            align="right",
        )

        # Divisor vertical 1px (100% da altura)
        tk.Frame(bar, bg="#D7D7D7", width=1).pack(side="right", fill="y")

        # ── 2. Campo Cód. de barras com ícone 4 barras à direita ─────────────
        barcode_wrap = tk.Frame(bar, bg="#FFFFFF", width=240)
        barcode_wrap.pack(side="right", fill="both", padx=(0, 0), pady=4)
        barcode_wrap.pack_propagate(False)

        self._barcode_var = tk.StringVar()
        self._entry_barcode = tk.Entry(
            barcode_wrap,
            textvariable=self._barcode_var,
            font=_get_font(12),
            fg="#9E9E9E",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground="#1976D2",
        )
        self._entry_barcode.pack(side="left", fill="both", expand=True, padx=(12, 4))

        # Ícone de 4 barras horizontais à direita dentro do campo
        lbl_bars = tk.Label(barcode_wrap, image=self._ico_barcode_bars or self._ico_menu, bg="#FFFFFF", bd=0, cursor="hand2")
        lbl_bars.pack(side="right", padx=(4, 12))
        lbl_bars.bind("<Button-1>", lambda _: self._toggle_view_mode())
        self._entry_barcode.insert(0, "Cód. de barras")
        self._entry_barcode.xview_moveto(0)
        self._is_barcode_placeholder = True

        self._entry_barcode.bind("<FocusIn>", self._on_barcode_focus_in)
        self._entry_barcode.bind("<FocusOut>", self._on_barcode_focus_out)
        self._entry_barcode.bind("<Return>", lambda _: self._on_barcode_enter())

        # Divisor vertical 1px (100% da altura)
        tk.Frame(bar, bg="#D7D7D7", width=1).pack(side="right", fill="y")

        # ── 3. Campo de Busca (Preenche todo o espaço restante à esquerda) ────
        search_wrap = tk.Frame(bar, bg="#FFFFFF", cursor="xterm")
        search_wrap.pack(side="left", fill="both", expand=True, padx=(0, 0), pady=4)
        search_wrap.bind("<Button-1>", lambda _: self._entry_search.focus_set())

        # Lupa azul à ESQUERDA dentro do campo de busca
        lbl_lupa = tk.Label(search_wrap, image=self._ico_search_blue or self._ico_search, bg="#FFFFFF", bd=0, cursor="hand2")
        lbl_lupa.pack(side="left", padx=(14, 6))
        lbl_lupa.bind("<Button-1>", lambda _: self._on_lupa_click())

        self._search_var = tk.StringVar()
        self._entry_search = tk.Entry(
            search_wrap,
            textvariable=self._search_var,
            font=_get_font(12),
            fg="#9E9E9E",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground="#1976D2",
        )
        self._entry_search.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self._entry_search.insert(0, "Buscar")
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
    _TOP_H    = 360   # altura inicial da área carrinho/totais

    def _build_main_body(self):
        # ── Container principal — place ocupa tudo abaixo do sub-header ──────
        # sub-header = 51px + search bar = 46px → total 97px
        self._body_container = tk.Frame(self, bg="#FFFFFF")
        self._body_container.pack(fill="both", expand=True)

        # ── 3.1 Coluna Esquerda: Categorias ─────────────────────────────────
        self.cat_frame = tk.Frame(self._body_container, bg="#FFFFFF", width=260)
        self.cat_frame.place(x=0, y=0, width=260, relheight=1.0)
        self.cat_frame.pack_propagate(False)

        # Divisor vertical
        self.cat_divider = tk.Frame(self._body_container, bg="#E2E8F0", width=1)
        self.cat_divider.place(x=260, y=0, width=1, relheight=1.0)

        # Constrói os botões verticais de categorias
        self._build_categories_list()

        # ── 3.2 Área Direita ─────────────────────────────────────────────────
        self.right_panel = tk.Frame(self._body_container, bg="#FFFFFF")
        self.right_panel.place(x=self._CAT_W, y=0,
                               relwidth=1.0, width=-self._CAT_W, relheight=1.0)

        # ── Parte Superior: Carrinho (esquerda) + Totais (direita) ───────────
        self.top_half = tk.Frame(self.right_panel, bg="#FFFFFF")
        self.top_half.place(x=0, y=0, relwidth=1.0, height=self._TOP_H)

        # Carrinho — ocupa tudo exceto a largura do summary
        self.cart_frame = tk.Frame(self.top_half, bg="#FFFFFF")
        self.cart_frame.place(x=0, y=0,
                              relwidth=1.0, width=-self._SUMMARY_W - 1, relheight=1.0)

        # Divisor vertical
        self._cart_summary_div = tk.Frame(self.top_half, bg="#E2E8F0", width=1)
        self._cart_summary_div.place(relx=1.0, x=-(self._SUMMARY_W + 1), y=0,
                                     width=1, relheight=1.0)

        # Painel de Totais
        self.summary_frame = tk.Frame(self.top_half, bg="#FFFFFF")
        self.summary_frame.place(relx=1.0, x=-self._SUMMARY_W, y=0,
                                 width=self._SUMMARY_W, relheight=1.0)

        self._build_cart_table()
        self._build_summary_panel()

        # Linha divisória horizontal
        self.grid_divider = tk.Frame(self.right_panel, bg="#E2E8F0", height=1)
        self.grid_divider.place(x=0, y=self._TOP_H, relwidth=1.0, height=1)

        # ── Parte Inferior (Grid de Cards de Produtos) ───────────────────────
        self.grid_panel = tk.Frame(self.right_panel, bg="#F4F5F7")
        self.grid_panel.place(x=0, y=self._TOP_H + 1,
                              relwidth=1.0, relheight=1.0, height=-(self._TOP_H + 1))

        self._build_products_grid_container()

        # Redimensionamento responsivo gerenciado pelo main.py via
        # force_immediate_responsive_layout (throttle 30fps) — sem bind redundante aqui

    def _apply_caixa_config(self):
        """Aplica as preferências do balcão (esconder categorias, esconder produtos)."""
        if not hasattr(self, "_caixa_cfg") or self._caixa_cfg is None:
            return

        hide_cats = self._caixa_cfg.get("esconder_categorias", False)
        hide_prods = self._caixa_cfg.get("esconder_produtos", False)

        # 1. Categorias (coluna lateral esquerda)
        if hasattr(self, "cat_frame") and hasattr(self, "cat_divider") and hasattr(self, "right_panel"):
            cat_x = self._CAT_W
            if hide_cats:
                self.cat_frame.place_forget()
                self.cat_divider.place_forget()
                cat_x = 0
                self.right_panel.place_configure(x=0, relwidth=1.0, width=0)
            else:
                self.cat_frame.place(x=0, y=0, width=260, relheight=1.0)
                self.cat_divider.place(x=260, y=0, width=1, relheight=1.0)
                self.right_panel.place_configure(x=self._CAT_W, width=-self._CAT_W)

        # 2. Produtos (área inferior direita)
        if hasattr(self, "grid_panel") and hasattr(self, "grid_divider") and hasattr(self, "top_half"):
            if hide_prods:
                self.grid_divider.place_forget()
                self.grid_panel.place_forget()
                # top_half expande para preencher toda a altura
                self.top_half.place_configure(height=0, relheight=1.0)
            else:
                h = getattr(self, "_last_res_h", 600)
                top_h = max(300, min(420, int(h * 0.50)))
                self._last_top_h = top_h
                self.top_half.place_configure(height=top_h, relheight=0)
                self.grid_divider.place(x=0, y=top_h, relwidth=1.0, height=1)
                self.grid_panel.place(x=0, y=top_h + 1,
                                      relwidth=1.0, relheight=1.0, height=-(top_h + 1))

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
            cat_w = 0 if cfg.get("esconder_categorias", False) else self._CAT_W
            body_h = max(200, h - 97)

            # 1. Summary adaptativo: ~28% da largura (min 320px, max 460px)
            summary_w = max(320, min(460, int(w * 0.28)))
            last_sum = getattr(self, "_last_summary_w", 0)
            if abs(summary_w - last_sum) >= 2 and hasattr(self, "summary_frame"):
                self._last_summary_w = summary_w
                self.cart_frame.place_configure(relwidth=1.0, width=-(summary_w + 1))
                self._cart_summary_div.place_configure(x=-(summary_w + 1))
                self.summary_frame.place_configure(x=-summary_w, width=summary_w)

            # 2. Altura adaptativa da área carrinho/pagamento
            if not cfg.get("esconder_produtos", False):
                top_h = max(280, min(420, int(body_h * 0.50)))
                if abs(top_h - getattr(self, "_last_top_h", 0)) >= 2 and hasattr(self, "top_half"):
                    self._last_top_h = top_h
                    self.top_half.place_configure(height=top_h)
                    self.grid_divider.place_configure(y=top_h)
                    self.grid_panel.place_configure(y=top_h + 1, height=-(top_h + 1))

                # 3. Grid de produtos desenhado direto no Canvas (~1ms, seguro inclusive no drag)
                gw = max(100, w - cat_w)
                if abs(gw - getattr(self, "_last_grid_w", 0)) >= 2:
                    self._last_grid_w = gw
                    self._update_grid_columns(gw)

            # 4. Tabela do carrinho (canvas inner frame)
            sum_w = getattr(self, "_last_summary_w", self._SUMMARY_W)
            cart_w = max(100, w - cat_w - sum_w - 1)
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
                text=c_name,
                font=_get_font(12, "bold"),
                fg="#FFFFFF" if is_active else "#0B1B33",
                bg="#0B1B33" if is_active else "#FFFFFF",
                bd=0,
                anchor="w",
                padx=12,
                wraplength=220,
                justify="left",
            )
            lbl.pack(fill="both", expand=True)

            # Linha divisória sutil entre categorias
            tk.Frame(self.cat_frame, bg="#E2E8F0", height=1).pack(fill="x")

            def _make_hover(b=btn, l=lbl, n=c_name):
                def _enter(_):
                    if n.upper() != self.categoria_ativa.upper():
                        b.configure(bg="#F0F4F8")
                        l.configure(bg="#F0F4F8")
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
            fg_col = "#FFFFFF" if is_active else "#0B1B33"
            btn.configure(bg=bg_col)
            lbl.configure(bg=bg_col, fg=fg_col)

        self._refresh_products_grid()

    # ─────────────────────────────────────────────────────────────────────────
    # 5. Tabela do Carrinho (Itens da Venda)
    # ─────────────────────────────────────────────────────────────────────────

    def _build_cart_table(self):
        # Proporções de colunas (12 partes iguais):
        # PRODUTO=0-3 (4/12), QNT=4-5 (2/12), V.UNIT=6-7 (2/12), DESC=8-9 (2/12), TOTAL=10-11 (2/12)
        C = 12
        col_defs = [
            ("PRODUTO",     0, 4, "w"),
            ("QNT.",        4, 2, "center"),
            ("VALOR UNIT.", 6, 2, "w"),
            ("DESCONTO",    8, 2, "w"),
            ("VALOR TOTAL", 10, 2, "w"),
        ]

        hdr = tk.Frame(self.cart_frame, bg="#FFFFFF", height=38)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)

        for title, col_start, colspan, anc in col_defs:
            padx_val = 24 if col_start == 0 else (6 if anc == "w" else 0)
            lbl = tk.Label(
                hdr,
                text=title,
                font=_get_font(8.5, "bold"),
                fg="#757575",
                bg="#FFFFFF",
                bd=0,
                anchor=anc,
                padx=padx_val,
            )
            lbl.place(relx=col_start/C, rely=0,
                      relwidth=colspan/C, relheight=1.0)

        # Divisor sutil abaixo do cabeçalho
        tk.Frame(self.cart_frame, bg="#E0E0E0", height=1).pack(side="top", fill="x")

        # ── Linhas da Tabela (Canvas para rolagem suave) ─────────────────────
        # Scrollbar invisível (width=0) — mantém o estado de scroll sem aparecer
        self._cart_vbar = tk.Scrollbar(self.cart_frame, orient="vertical", width=0)
        self._cart_vbar.pack(side="right", fill="y")

        self.cart_canvas = tk.Canvas(
            self.cart_frame, bg="#FFFFFF", bd=0, highlightthickness=0,
            yscrollcommand=self._cart_vbar.set,
        )
        self.cart_canvas.pack(fill="both", expand=True)
        self._cart_vbar.config(command=self.cart_canvas.yview)

        self.cart_rows_frame = tk.Frame(self.cart_canvas, bg="#FFFFFF")
        self.cart_canvas_win = self.cart_canvas.create_window((0, 0), window=self.cart_rows_frame, anchor="nw")

        def _on_cart_rows_conf(e):
            if getattr(self.winfo_toplevel(), "_in_native_resize", False):
                return
            h = e.height
            if abs(h - getattr(self, "_last_cart_h", 0)) >= 4:
                self._last_cart_h = h
                self.cart_canvas.configure(scrollregion=(0, 0, getattr(self, "_last_cart_w", 600), h))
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
        self.cart_canvas.bind("<Configure>", _on_cart_canvas_conf)

        def _cart_scroll(e):
            self.cart_canvas.yview_scroll(-1 * (e.delta // 120), "units")
        self.cart_canvas.bind("<MouseWheel>", _cart_scroll)
        self.cart_rows_frame.bind("<MouseWheel>", _cart_scroll)

    def _refresh_cart_table(self):
        """Redesenha todas as linhas do carrinho fielmente ao ConnectPlug."""
        for child in self.cart_rows_frame.winfo_children():
            child.destroy()

        ROW_H = 40
        OBS_H = 32   # altura da linha de observação expandida
        C = 12  # total de colunas
        # Mapeamento: (col_start, colspan) para cada seção numérica
        # PRODUTO=0-3, QNT=4-5, V.UNIT=6-7, DESC=8-9, TOTAL=10-11
        COL_PROD_END = 4  # até onde vai a coluna de produto (relx=0, relw=4/12)


        # ── Estado vazio: ícone de cesta + "Sem produtos" ────────────────────
        if not self.cart_items:
            # Carrega o ícone de cesta vazia (lazy, com cache)
            if not hasattr(self, "_ico_empty_basket") or self._ico_empty_basket is None:
                path = os.path.join(ICONS_DIR, "icon_empty_basket.png")
                try:
                    im = Image.open(path).convert("RGBA")
                    im = im.resize((36, 32), Image.Resampling.LANCZOS)
                    self._ico_empty_basket = ImageTk.PhotoImage(im)
                except Exception:
                    self._ico_empty_basket = None

            empty_box = tk.Frame(self.cart_rows_frame, bg="#FFFFFF")
            empty_box.pack(fill="both", expand=True, pady=18)

            if self._ico_empty_basket:
                lbl_icon = tk.Label(
                    empty_box,
                    image=self._ico_empty_basket,
                    bg="#FFFFFF",
                    bd=0,
                )
                lbl_icon.pack(anchor="center")
                lbl_icon._img = self._ico_empty_basket  # evita garbage collection

            tk.Label(
                empty_box,
                text="Sem produtos",
                font=_get_font(11),
                fg="#9E9E9E",
                bg="#FFFFFF",
                bd=0,
            ).pack(anchor="center", pady=(6, 0))

            self.cart_rows_frame.configure(height=100)
            self._update_totals()
            return

        # Função para calcular altura da observação
        def _get_obs_h(obs_text):
            lines = [l.strip() for l in obs_text.split("\n") if l.strip()]
            num_lines = max(1, len(lines))
            return 28 + num_lines * 20  # 48px para 1 linha de observação

        # Calcula altura total levando em conta linhas expandidas
        def _row_total_h(item_data):
            obs = item_data.get("observacao", "").strip()
            expanded = item_data.get("_obs_expanded", False) and obs
            return ROW_H + (_get_obs_h(obs) if expanded else 0)

        total_h = sum(_row_total_h(item) for item in self.cart_items)
        self.cart_rows_frame.configure(height=max(total_h, 1))
        self.cart_rows_frame.grid_columnconfigure(0, weight=1)

        grid_row = 0
        for idx, item in enumerate(self.cart_items):
            bg_col = "#EEEEEE" if idx % 2 == 0 else "#FFFFFF"
            obs_txt = item.get("observacao", "").strip()
            has_obs = bool(obs_txt)
            expanded = item.get("_obs_expanded", False) and has_obs

            # ── Wrapper da linha principal (altura fixa 40px) ─────────────────
            row = tk.Frame(self.cart_rows_frame, bg=bg_col, height=ROW_H)
            row.grid(row=grid_row, column=0, sticky="ew")
            row.grid_propagate(False)
            self.cart_rows_frame.grid_rowconfigure(grid_row, minsize=ROW_H)
            grid_row += 1

            # Divisor 1px no fundo
            tk.Frame(row, bg="#E0E0E0", height=1).place(relx=0, rely=1.0, relwidth=1.0, anchor="sw")

            # ── Coluna PRODUTO (place: 0 a 4/12 da largura) ──────────────────
            prod_frame = tk.Frame(row, bg=bg_col)
            prod_frame.place(relx=0, rely=0, relwidth=COL_PROD_END/C, relheight=1.0)

            btn_minus = tk.Label(prod_frame, image=self._ico_minus, bg=bg_col, bd=0, cursor="hand2")
            btn_minus.pack(side="left", padx=(10, 6), pady=0)
            btn_minus.bind("<Button-1>", lambda _, i=idx: self._on_item_minus(i))

            # Lápis à direita da coluna de produto com destaque circular no hover
            if bg_col not in self._pencil_icons:
                self._pencil_icons[bg_col] = self._create_pencil_hover_pair(bg_col)
            img_norm, img_hov = self._pencil_icons[bg_col]
            btn_edit = tk.Label(prod_frame, image=img_norm, bg=bg_col, bd=0, cursor="hand2")
            btn_edit.pack(side="right", padx=(2, 6))
            btn_edit.bind("<Button-1>", lambda _, i=idx: self._on_edit_item(i))
            btn_edit.bind("<Enter>", lambda _, b=btn_edit, h=img_hov: b.configure(image=h))
            btn_edit.bind("<Leave>", lambda _, b=btn_edit, n=img_norm: b.configure(image=n))

            disp_nome = item.get("nome_curto", item["nome"])
            tk.Label(
                prod_frame, text=disp_nome, font=_get_font(9.5),
                fg="#212121", bg=bg_col, bd=0, anchor="w",
            ).pack(side="left", padx=(0, 4))

            # ── Colunas numéricas (place alinhado com o header via 12-grid) ──
            # QNT: cols 4-5
            q_fmt = f"{item['quantidade']:.3f}".replace(".", ",") if item.get("unidade") == "Kg" else f"{item['quantidade']:.2f}".replace(".", ",")
            tk.Label(
                row, text=f"{q_fmt} {item['unidade']}", font=_get_font(9.5),
                fg="#212121", bg=bg_col, bd=0, anchor="center",
            ).place(relx=4/C, rely=0, relwidth=2/C, relheight=1.0)

            # VALOR UNIT: cols 6-7 (Modelo 2: alinhado à esquerda pelo R$)
            u_str = f"R$ {item['preco']:.2f}".replace(".", ",")
            tk.Label(
                row, text=u_str, font=_get_font(9.5),
                fg="#212121", bg=bg_col, bd=0, anchor="w", padx=6,
            ).place(relx=6/C, rely=0, relwidth=2/C, relheight=1.0)

            # DESCONTO: cols 8-9 — clicável para abrir modal de desconto
            d_str = f"R$ {item.get('desconto', 0.0):.2f}".replace(".", ",")
            lbl_desc = tk.Label(
                row, text=d_str, font=_get_font(9.5),
                fg="#1565C0", bg=bg_col, bd=0, anchor="w", padx=6, cursor="hand2",
            )
            lbl_desc.place(relx=8/C, rely=0, relwidth=2/C, relheight=1.0)
            lbl_desc.bind("<Button-1>", lambda _, i=idx: self._open_discount_modal(i))
            lbl_desc.bind("<Enter>", lambda _, l=lbl_desc, b=bg_col: l.configure(bg="#E3F2FD"))
            lbl_desc.bind("<Leave>", lambda _, l=lbl_desc, b=bg_col: l.configure(bg=b))

            # VALOR TOTAL: cols 10-11 (Modelo 2: alinhado à esquerda pelo R$)
            tot = (item["preco"] * item["quantidade"]) - item.get("desconto", 0.0)
            tot_str = f"R$ {max(0.0, tot):.2f}".replace(".", ",")
            tk.Label(
                row, text=tot_str, font=_get_font(9.5),
                fg="#212121", bg=bg_col, bd=0, anchor="w", padx=6,
            ).place(relx=10/C, rely=0, relwidth=2/C, relheight=1.0)

            # ── Chevron de observação (col 11, extrema direita) ──────────────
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
                btn_chev._img_ref = img_norm  # impede coleta pelo GC

                def _toggle_obs(it=item):
                    it["_obs_expanded"] = not it.get("_obs_expanded", False)
                    self._refresh_cart_table()

                btn_chev.bind("<Button-1>", lambda _, it=item: _toggle_obs(it))
                btn_chev.bind("<Enter>", lambda _, b=btn_chev, h=img_hov: b.configure(image=h))
                btn_chev.bind("<Leave>", lambda _, b=btn_chev, n=img_norm: b.configure(image=n))

            # ── Linha de observação expandida ─────────────────────────────────
            if has_obs and expanded:
                obs_h = _get_obs_h(obs_txt)
                obs_row = tk.Frame(self.cart_rows_frame, bg=bg_col, height=obs_h)
                obs_row.grid(row=grid_row, column=0, sticky="ew")
                obs_row.grid_propagate(False)
                self.cart_rows_frame.grid_rowconfigure(grid_row, minsize=obs_h)
                grid_row += 1

                # Divisor no fundo da linha expandida
                tk.Frame(obs_row, bg="#E0E0E0", height=1).place(
                    relx=0, rely=1.0, relwidth=1.0, anchor="sw")

                # Rótulo "Observações:"
                tk.Label(
                    obs_row,
                    text="Observações:",
                    font=_get_font(9.5),
                    fg="#757575", bg=bg_col, bd=0, anchor="w",
                ).place(x=14, y=5, height=18)

                # Linha(s) de texto da observação
                lines = [l.strip() for l in obs_txt.split("\n") if l.strip()]
                if not lines:
                    lines = [obs_txt]
                for li, line_text in enumerate(lines):
                    ly = 24 + li * 20
                    tk.Label(
                        obs_row,
                        text=f"•  {line_text}",
                        font=_get_font(10.5),
                        fg="#212121", bg=bg_col, bd=0, anchor="w",
                    ).place(x=20, y=ly, relwidth=0.94, height=20)

                _bind_row_scroll(obs_row)

            # Propaga scroll do mouse para o canvas da tabela
            def _bind_row_scroll(widget):
                for child in widget.winfo_children():
                    child.bind("<MouseWheel>", lambda e: self.cart_canvas.yview_scroll(-1 * (e.delta // 120), "units"))
                    _bind_row_scroll(child)
                widget.bind("<MouseWheel>", lambda e: self.cart_canvas.yview_scroll(-1 * (e.delta // 120), "units"))
            _bind_row_scroll(row)

        self._update_totals()

    # ─────────────────────────────────────────────────────────────────────────
    # 6. Painel de Totais e Botão PAGAMENTO (F2)
    # ─────────────────────────────────────────────────────────────────────────

    def _build_summary_panel(self):
        """Painel lateral direito: CPF/CNPJ, resumo de totais e botão PAGAMENTO fixo na base."""
        # summary_frame usa place para posicionar o botão sempre na base (independente da altura)
        # Usamos pack simples mas com expand para os totais e o botão no fundo via side=bottom
        
        # ── Botão PAGAMENTO (F2) — PRIMEIRO no pack, side=bottom, para ficar na base ──
        btn_pagto = tk.Button(
            self.summary_frame,
            text="PAGAMENTO  (F2)",
            font=_get_font(12, "bold"),
            fg="#FFFFFF",
            bg="#FF9800",
            activebackground="#F57C00",
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            cursor="hand2",
            height=1,
            pady=3,
            command=self._on_pagamento,
        )
        btn_pagto.pack(side="bottom", fill="x", padx=0, pady=0)
        btn_pagto.bind("<Enter>", lambda _: btn_pagto.configure(bg="#F57C00"))
        btn_pagto.bind("<Leave>", lambda _: btn_pagto.configure(bg="#FF9800"))

        # ── Topo: CPF/CNPJ — Linha única: Entry com placeholder e botão toggle ──
        self._cpf_mode = True  # True = CPF, False = CNPJ
        self._doc_has_placeholder = True

        doc_outer = tk.Frame(self.summary_frame, bg="#FFFFFF", height=38)
        doc_outer.pack(side="top", fill="x")
        doc_outer.pack_propagate(False)

        # Botão toggle à direita (em coral/vermelho #F44336)
        self._lbl_doc_toggle = tk.Label(
            doc_outer,
            text="CNPJ ⇄",
            font=_get_font(13),
            fg="#F44336",
            bg="#FFFFFF",
            cursor="hand2",
            bd=0,
        )
        self._lbl_doc_toggle.pack(side="right", padx=(4, 16))
        self._lbl_doc_toggle.bind("<Button-1>", lambda _: self._toggle_doc_mode())

        # Tooltip do toggle CPF/CNPJ (texto dinâmico acompanha o estado atual)
        # Estado inicial: CNPJ ⇄ → "Alternar para CNPJ (F7)"
        self._tip_doc_toggle = PDVToolTip(
            self._lbl_doc_toggle,
            "Alternar para CNPJ (F7)",
            offset_y=4,
            align="right",
        )

        # Campo de entrada à esquerda (ocupa todo o espaço restante)
        self._entry_doc_var = tk.StringVar()
        self._entry_doc = tk.Entry(
            doc_outer,
            textvariable=self._entry_doc_var,
            font=_get_font(13),
            fg="#9E9E9E",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground="#1976D2",
        )
        self._entry_doc.pack(side="left", fill="both", expand=True, padx=(16, 4))
        self._entry_doc.insert(0, "CPF na nota (F6)")

        def _doc_focus_in(e):
            if self._doc_has_placeholder:
                self._entry_doc.delete(0, "end")
                self._entry_doc.configure(fg="#1976D2")
                self._doc_has_placeholder = False

        def _doc_focus_out(e):
            val = self._entry_doc_var.get().strip()
            digits = "".join(c for c in val if c.isdigit())
            if not digits:
                ph = "CPF na nota (F6)" if self._cpf_mode else "CNPJ na nota (F6)"
                self._entry_doc.delete(0, "end")
                self._entry_doc.insert(0, ph)
                self._entry_doc.configure(fg="#9E9E9E")
                self._doc_has_placeholder = True
            else:
                self._entry_doc.configure(fg="#1976D2")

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
            self._entry_doc.configure(fg="#1976D2")

        self._entry_doc.bind("<FocusIn>", _doc_focus_in)
        self._entry_doc.bind("<FocusOut>", _doc_focus_out)
        self._entry_doc.bind("<KeyRelease>", _on_doc_key_release)

        # Divisão horizontal 1px abaixo da linha de CPF/CNPJ (exatamente no mesmo nível do cabeçalho)
        tk.Frame(self.summary_frame, bg="#E0E0E0", height=1).pack(side="top", fill="x")

        # ── Bloco de Totais ─────────────────────────────────────────────────
        totais_box = tk.Frame(self.summary_frame, bg="#FFFFFF")
        totais_box.pack(side="top", fill="x", padx=16, pady=(0, 0))
        totais_box.grid_columnconfigure(0, weight=1)
        totais_box.grid_columnconfigure(1, weight=0)
        # Fixa 40px de altura por linha via minsize
        totais_box.grid_rowconfigure(0, minsize=40)
        totais_box.grid_rowconfigure(1, minsize=40)
        totais_box.grid_rowconfigure(2, minsize=1)   # divisor
        totais_box.grid_rowconfigure(3, minsize=40)

        # Linha 1: Produtos (N) — R$ X
        self.lbl_prod_count = tk.Label(
            totais_box, text="Produtos (3)",
            font=_get_font(12), fg="#616161", bg="#FFFFFF", bd=0, anchor="w",
        )
        self.lbl_prod_count.grid(row=0, column=0, sticky="nsw")

        self.lbl_prod_subtotal = tk.Label(
            totais_box, text="R$ 52,05",
            font=_get_font(12), fg="#616161", bg="#FFFFFF", bd=0, anchor="e",
        )
        self.lbl_prod_subtotal.grid(row=0, column=1, sticky="nse")

        # Linha 2: Desconto — R$ 0,00
        lbl_d_txt = tk.Label(
            totais_box, text="Desconto",
            font=_get_font(12), fg="#616161", bg="#FFFFFF", bd=0, anchor="w",
        )
        lbl_d_txt.grid(row=1, column=0, sticky="nsw")

        self.lbl_total_desconto = tk.Label(
            totais_box, text="R$ 0,00",
            font=_get_font(12), fg="#616161", bg="#FFFFFF", bd=0, anchor="e",
        )
        self.lbl_total_desconto.grid(row=1, column=1, sticky="nse")

        # Divisor fino antes do Total
        tk.Frame(totais_box, bg="#E0E0E0", height=1).grid(
            row=2, column=0, columnspan=2, sticky="ew",
        )

        # Linha 3: Total — R$ X (negrito, maior)
        lbl_t_txt = tk.Label(
            totais_box, text="Total",
            font=_get_font(14, "bold"), fg="#212121", bg="#FFFFFF", bd=0, anchor="w",
        )
        lbl_t_txt.grid(row=3, column=0, sticky="nsw")

        self.lbl_total_geral = tk.Label(
            totais_box, text="R$ 52,05",
            font=_get_font(16, "bold"), fg="#212121", bg="#FFFFFF", bd=0, anchor="e",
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
        # Scrollbar invisível (width=0) — mantém estado de scroll sem aparecer na tela
        self._grid_vbar = tk.Scrollbar(self.grid_panel, orient="vertical", width=0)
        self._grid_vbar.pack(side="right", fill="y")

        self.grid_canvas = tk.Canvas(
            self.grid_panel, bg="#F4F5F7", bd=0, highlightthickness=0,
            yscrollcommand=self._grid_vbar.set, yscrollincrement=24,
        )
        self.grid_canvas.pack(fill="both", expand=True)
        self._grid_vbar.config(command=self.grid_canvas.yview)

        self._card_items_data = []
        self._grid_hover_idx = -1
        self._grid_filter_item = None
        self._grid_layout_params = None  # (cols, card_w, pad_x, pad_top, gap_x, gap_y, card_h)

        self.grid_canvas.bind("<Configure>", self._on_grid_canvas_configure)
        self.grid_canvas.bind("<Motion>", self._on_grid_motion)
        self.grid_canvas.bind("<Leave>", lambda _: self._set_grid_hover(-1))
        self.grid_canvas.bind("<Button-1>", self._on_grid_click)
        self.grid_canvas.bind("<MouseWheel>", lambda e: self.grid_canvas.yview_scroll(-1 * (e.delta // 120), "units"))

    def _on_grid_canvas_configure(self, event):
        if event.widget != getattr(self, "grid_canvas", None):
            return
        if getattr(self, "_in_apply_layout", False):
            return
        w = event.width
        if w < 100 or abs(w - getattr(self, "_last_grid_w", 0)) < 8:
            return
        self._last_grid_w = w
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
        if 0 <= prev < len(self._card_items_data):
            gc.itemconfigure(self._card_items_data[prev][0], fill="#FFFFFF", outline="#DADADA")
        self._grid_hover_idx = idx
        if 0 <= idx < len(self._card_items_data):
            gc.itemconfigure(self._card_items_data[idx][0], fill="#EEF0F3", outline="#BBBBBB")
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

        PAD_X = 21
        PAD_TOP = 5
        GAP_X = 10
        GAP_Y = 6
        CARD_H = 108

        cols = max(2, min(6, int((avail_w - 24) / 185)))
        self._grid_num_cols = cols
        card_w = max(110.0, (avail_w - 2 * PAD_X - (cols - 1) * GAP_X) / cols)
        wrap_w = max(80, int(card_w) - 24)
        need_wrap_cfg = (wrap_w != getattr(self, "_last_grid_wrap_w", 0))
        self._last_grid_wrap_w = wrap_w
        self._grid_layout_params = (cols, card_w, PAD_X, PAD_TOP, GAP_X, GAP_Y, CARD_H)

        col_step = card_w + GAP_X
        row_step = CARD_H + GAP_Y

        for idx, (bg_id, t_id, p_id, _prod) in enumerate(self._card_items_data):
            r = idx // cols
            c = idx % cols
            x1 = PAD_X + c * col_step
            y1 = PAD_TOP + r * row_step
            x2 = x1 + card_w
            y2 = y1 + CARD_H
            cx = (x1 + x2) * 0.5
            pts = _get_round_rect_pts(x1 + 1, y1 + 1, x2 - 1, y2 - 1, 8)
            gc.coords(bg_id, *pts)
            gc.coords(t_id, cx, y1 + 42)
            if need_wrap_cfg:
                gc.itemconfigure(t_id, width=wrap_w)
            gc.coords(p_id, cx, y1 + 74)

        rows_count = (n + cols - 1) // cols
        cards_bottom = PAD_TOP + rows_count * CARD_H + max(0, rows_count - 1) * GAP_Y
        if self._grid_filter_item is not None:
            gc.coords(self._grid_filter_item, avail_w * 0.5, cards_bottom + 26)
        total_h = cards_bottom + 54
        gc.configure(scrollregion=(0, 0, avail_w, total_h))

    def _refresh_products_grid(self, produtos_lista=None):
        """Preenche o grid com cards desenhados diretamente no Canvas (zero lag no resize)."""
        if produtos_lista is None:
            produtos_lista = get_produtos_by_categoria(self.categoria_ativa)

        render_keys = [(p.get("id"), p.get("nome"), p.get("preco")) for p in produtos_lista]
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

        f_title = _get_font(9.5, "bold")
        f_price = _get_font(9)
        pts_init = _get_round_rect_pts(1, 1, 120, 107, 8)

        for prod in produtos_lista:
            price_str = f"R$ {prod['preco']:.2f}".replace(".", ",")
            bg_id = gc.create_polygon(
                pts_init,
                fill="#FFFFFF",
                outline="#DADADA",
                width=1,
                smooth=True,
            )
            t_id = gc.create_text(
                60, 42,
                text=prod["nome"],
                font=f_title,
                fill="#212121",
                justify="center",
                width=100,
            )
            p_id = gc.create_text(
                60, 74,
                text=price_str,
                font=f_price,
                fill="#757575",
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
                self.btn_cart.configure(text=f" {q_disp}", fg="#616161")
                if hasattr(self, "_tip_cart"):
                    self._tip_cart.get_text = f"Qtd: {q_disp}x (F10)"
            else:
                self.btn_cart.configure(text="")
                if hasattr(self, "_tip_cart"):
                    self._tip_cart.get_text = "Inserir Quantidade (F10)"

    def _on_edit_item(self, index: int):
        """Abre popup de edição e observações do item selecionado do carrinho (fiel à imagem de referência)."""
        if not (0 <= index < len(self.cart_items)):
            return
        self._open_edit_item_modal(index)

    def _open_edit_item_modal(self, index: int):
        """Modal ConnectPlug para edição de item e observações com layout 100% fiel à imagem de referência."""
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

        POP_W, POP_H = 760, 560
        HDR_H = 64
        FTR_H = 56
        SIDEBAR_W = 195

        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx() + (root.winfo_width()  - POP_W) // 2
        ry = root.winfo_rooty() + (root.winfo_height() - POP_H) // 2

        scrim = self._create_modal_scrim(lambda: _close(False))
        self._edit_scrim = scrim

        popup = tk.Toplevel(self)
        self._edit_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg="#CCCCCC")
        popup.geometry(f"{POP_W}x{POP_H}+{rx}+{ry}")
        popup.transient(root)
        _set_win32_owner(popup, root)
        scrim.lift(root)
        popup.lift(scrim)
        popup.focus_force()
        popup.after(10, lambda: (
            scrim.lift(root), popup.lift(scrim), popup.focus_force()
        ) if (hasattr(self, "_edit_popup") and self._edit_popup and self._edit_popup.winfo_exists()) else None)

        def _close(save=False):
            if not hasattr(self, "_edit_popup") or self._edit_popup is None:
                return
            self._edit_popup = None
            if save:
                try:
                    q = max(0.001, qty_val[0])
                    item["quantidade"] = q
                    obs_str = txt_obs.get().strip() if txt_obs.get() != "observações" else ""
                    item["observacao"] = obs_str
                    item["total"] = max(0.0, (preco_unit * q) - desconto_unit)
                    self._refresh_cart_table()
                except Exception:
                    pass
            try:
                popup.destroy()
            except Exception:
                pass
            try:
                if hasattr(self, "_edit_scrim") and self._edit_scrim and self._edit_scrim.winfo_exists():
                    self._edit_scrim.destroy()
            except Exception:
                pass
            self._edit_scrim = None

            def _refocus():
                try:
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
            self.after(60, lambda: (
                self.winfo_toplevel().focus_force(),
                self._entry_search.focus_set()
            ) if (hasattr(self, "_entry_search") and self._entry_search.winfo_exists()) else None)

        popup.protocol("WM_DELETE_WINDOW", lambda: _close(False))

        # ── Card interno (borda cinza 1px ao redor) ─────────────────────────
        card = tk.Frame(popup, bg="#FFFFFF")
        card.place(x=1, y=1, width=POP_W - 2, height=POP_H - 2)

        # ── Cabeçalho (64px) ────────────────────────────────────────────────
        header = tk.Frame(card, bg="#FFFFFF", height=HDR_H)
        header.pack(fill="x")
        header.pack_propagate(False)

        # Ícone de carrinho no cabeçalho (LANCZOS, cropped, tint #616161)
        _ico_cart_hdr = None
        try:
            _cart_path = os.path.join(ICONS_DIR, "icon_cart_solid.png")
            if not os.path.exists(_cart_path):
                _cart_path = os.path.join(ICONS_DIR, "icon_cart_hd.png")
            if os.path.exists(_cart_path):
                _c_src = Image.open(_cart_path).convert("RGBA")
                _bbox = _c_src.getbbox()
                if _bbox:
                    _c_src = _c_src.crop(_bbox)
                _r, _g, _b, _a = _c_src.split()
                _color_img = Image.new("RGBA", _c_src.size, (97, 97, 97, 255))
                _tinted = Image.composite(_color_img, Image.new("RGBA", _c_src.size, (0, 0, 0, 0)), _a)
                _res = _tinted.resize((19, 19), Image.Resampling.LANCZOS)
                _bg_w = Image.new("RGBA", (19, 19), (255, 255, 255, 255))
                _bg_w.alpha_composite(_res)
                _ico_cart_hdr = ImageTk.PhotoImage(_bg_w)
                popup._ico_cart_hdr_ref = _ico_cart_hdr
        except Exception:
            _ico_cart_hdr = None

        hdr_left = tk.Frame(header, bg="#FFFFFF")
        hdr_left.pack(side="left", fill="y", padx=(18, 0))

        if _ico_cart_hdr:
            lbl_cart_ico = tk.Label(hdr_left, image=_ico_cart_hdr, bg="#FFFFFF", bd=0)
            lbl_cart_ico.pack(side="left", padx=(0, 12))
            lbl_cart_ico._img = _ico_cart_hdr
        else:
            tk.Label(hdr_left, text="🛒", font=_get_font(13), fg="#616161", bg="#FFFFFF", bd=0).pack(side="left", padx=(0, 12))

        tk.Label(hdr_left, text=item_nome, font=_get_font(14.5), fg="#212121", bg="#FFFFFF", bd=0).pack(side="left")

        # Botão X simétrico (32x32, centralizado)
        _CV, _M, _W2 = 32, 10, 2.0
        btn_x = tk.Canvas(header, width=_CV, height=_CV, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        btn_x.pack(side="right", padx=(0, 16))

        def _draw_x(c):
            btn_x.delete("all")
            btn_x.create_line(_M, _M, _CV - _M, _CV - _M, fill=c, width=_W2, capstyle="round")
            btn_x.create_line(_CV - _M, _M, _M, _CV - _M, fill=c, width=_W2, capstyle="round")

        _draw_x("#757575")
        btn_x.bind("<Enter>",    lambda _: _draw_x("#212121"))
        btn_x.bind("<Leave>",    lambda _: _draw_x("#757575"))
        btn_x.bind("<Button-1>", lambda _: _close(False))

        # Divisor 1px abaixo do cabeçalho
        tk.Frame(card, bg="#E0E0E0", height=1).pack(fill="x")

        # ── Rodapé (56px) ───────────────────────────────────────────────────
        footer = tk.Frame(card, bg="#FFFFFF", height=FTR_H)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)

        # Divisor 1px acima do rodapé
        tk.Frame(card, bg="#E0E0E0", height=1).pack(side="bottom", fill="x")

        # ── Corpo central ───────────────────────────────────────────────────
        body = tk.Frame(card, bg="#FFFFFF")
        body.pack(fill="both", expand=True)

        # ── 1. Coluna Esquerda (195px) ──────────────────────────────────────
        sidebar = tk.Frame(body, bg="#FFFFFF", width=SIDEBAR_W)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        # Divisor vertical entre a sidebar e o conteúdo da direita
        tk.Frame(body, bg="#E0E0E0", width=1).pack(side="left", fill="y")

        # Tab "Observações" com fundo azul vibrante (#2196F3)
        tab_obs = tk.Frame(sidebar, bg="#2196F3", height=48, cursor="hand2")
        tab_obs.pack(side="top", fill="x")
        tab_obs.pack_propagate(False)

        lbl_tab_text = tk.Label(tab_obs, text="Observações", font=_get_font(11.5, "bold"), fg="#FFFFFF", bg="#2196F3", bd=0)
        lbl_tab_text.pack(side="left", padx=(16, 0))

        # Chevron super nítido anti-aliasing via PIL
        try:
            sz_w, sz_h = 9, 15
            sc = 4
            im_ch = Image.new("RGBA", (sz_w * sc, sz_h * sc), (0, 0, 0, 0))
            d_ch = ImageDraw.Draw(im_ch)
            w_line = int(2.2 * sc)
            pts = [(2 * sc, 2 * sc), ((sz_w - 2) * sc, (sz_h // 2) * sc), (2 * sc, (sz_h - 2) * sc)]
            d_ch.line(pts, fill=(255, 255, 255, 255), width=w_line, joint="miter")
            res_ch = im_ch.resize((sz_w, sz_h), Image.Resampling.LANCZOS)
            bg_ch = Image.new("RGBA", (sz_w, sz_h), (33, 150, 243, 255))
            bg_ch.alpha_composite(res_ch)
            _ico_chevron = ImageTk.PhotoImage(bg_ch)
            popup._ico_chevron_ref = _ico_chevron
            lbl_tab_arrow = tk.Label(tab_obs, image=_ico_chevron, bg="#2196F3", bd=0)
        except Exception:
            lbl_tab_arrow = tk.Label(tab_obs, text=">", font=_get_font(12, "bold"), fg="#FFFFFF", bg="#2196F3", bd=0)
        lbl_tab_arrow.pack(side="right", padx=(0, 16))

        # Seção inferior da sidebar: Controles de quantidade (- [qtd] +)
        qty_box = tk.Frame(sidebar, bg="#FFFFFF", height=52)
        qty_box.pack(side="bottom", fill="x")
        qty_box.pack_propagate(False)

        # Divisor 1px acima da caixa de quantidade
        tk.Frame(sidebar, bg="#E0E0E0", height=1).pack(side="bottom", fill="x")

        def _make_circle_img(symbol, bg_rgb):
            sz = 20
            sc = 4
            ssz = sz * sc
            im = Image.new("RGBA", (ssz, ssz), (255, 255, 255, 255))
            d = ImageDraw.Draw(im)
            d.ellipse([0, 0, ssz - 1, ssz - 1], fill=(*bg_rgb, 255))
            w_line = int(2.4 * sc)
            inset = int(5.5 * sc)
            cy = ssz // 2
            cx = ssz // 2
            d.line([inset, cy, ssz - inset, cy], fill=(255, 255, 255, 255), width=w_line)
            if symbol == "+":
                d.line([cx, inset, cx, ssz - inset], fill=(255, 255, 255, 255), width=w_line)
            res = im.resize((sz, sz), Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(res)

        img_minus = _make_circle_img("-", (245, 89, 78))
        img_plus  = _make_circle_img("+", (92, 182, 96))
        popup._circle_imgs = (img_minus, img_plus)

        def _fmt_qty(q):
            if unidade.lower() == "kg":
                return f"{q:.3f} Kg".replace(".", ",")
            return f"{q:.2f} {unidade}".replace(".", ",")

        lbl_qty_disp = tk.Label(qty_box, text=_fmt_qty(qty_val[0]), font=_get_font(12, "bold"), fg="#212121", bg="#FFFFFF", bd=0, cursor="hand2")

        btn_minus = tk.Label(qty_box, image=img_minus, bg="#FFFFFF", bd=0, cursor="hand2")
        btn_minus.pack(side="left", padx=(14, 4))

        lbl_qty_disp.pack(side="left", fill="both", expand=True)

        btn_plus = tk.Label(qty_box, image=img_plus, bg="#FFFFFF", bd=0, cursor="hand2")
        btn_plus.pack(side="right", padx=(4, 14))

        # ── Rodapé esquerdo (Valor parcial) ──────────────────────────────────
        ftr_left = tk.Frame(footer, bg="#FFFFFF", width=SIDEBAR_W)
        ftr_left.pack(side="left", fill="y")
        ftr_left.pack_propagate(False)

        tk.Frame(footer, bg="#E0E0E0", width=1).pack(side="left", fill="y")

        lbl_vp_title = tk.Label(ftr_left, text="Valor parcial:", font=_get_font(9), fg="#757575", bg="#FFFFFF", bd=0, anchor="w")
        lbl_vp_title.pack(fill="x", padx=(16, 0), pady=(7, 0))

        def _fmt_price(p):
            return f"R$ {p:.2f}".replace(".", ",")

        lbl_vp_val = tk.Label(ftr_left, text=_fmt_price(preco_unit * qty_val[0]), font=_get_font(13.5, "bold"), fg="#212121", bg="#FFFFFF", bd=0, anchor="w")
        lbl_vp_val.pack(fill="x", padx=(16, 0), pady=(0, 6))

        def _update_qty_display():
            lbl_qty_disp.configure(text=_fmt_qty(qty_val[0]))
            lbl_vp_val.configure(text=_fmt_price(preco_unit * qty_val[0]))

        def _on_minus(_=None):
            step = 0.1 if unidade.lower() == "kg" else 1.0
            if qty_val[0] > step:
                qty_val[0] = round(qty_val[0] - step, 3)
            else:
                qty_val[0] = step
            _update_qty_display()

        def _on_plus(_=None):
            step = 0.1 if unidade.lower() == "kg" else 1.0
            qty_val[0] = round(qty_val[0] + step, 3)
            _update_qty_display()

        btn_minus.bind("<Button-1>", _on_minus)
        btn_plus.bind("<Button-1>", _on_plus)

        # Permite edição direta da quantidade ao clicar no rótulo
        def _edit_qty_inline(_=None):
            dlg_entry = tk.Entry(qty_box, font=_get_font(11, "bold"), justify="center", bd=1, relief="solid")
            dlg_entry.insert(0, str(qty_val[0]).replace(".", ","))
            dlg_entry.place(relx=0.25, rely=0.15, relwidth=0.5, relheight=0.7)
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

        lbl_qty_disp.bind("<Double-Button-1>", _edit_qty_inline)
        lbl_qty_disp.bind("<Button-1>", _edit_qty_inline)

        # ── 2. Área Direita (Conteúdo) ───────────────────────────────────────
        content = tk.Frame(body, bg="#FFFFFF")
        content.pack(side="left", fill="both", expand=True, padx=(20, 24), pady=22)

        prod_ordinal = f"{index + 1}º Produto"
        lbl_prod_num = tk.Label(content, text=prod_ordinal, font=_get_font(9.5, "bold"), fg="#1976D2", bg="#FFFFFF", bd=0, anchor="w")
        lbl_prod_num.pack(fill="x")

        obs_container = tk.Frame(content, bg="#FFFFFF")
        obs_container.pack(fill="x", pady=(6, 0))

        initial_obs = item.get("observacao", "")
        txt_obs = tk.Entry(
            obs_container,
            font=_get_font(12),
            fg="#212121" if initial_obs else "#9E9E9E",
            bg="#FFFFFF",
            bd=0,
            relief="flat",
            highlightthickness=0,
            insertbackground="#212121",
        )
        txt_obs.insert(0, initial_obs if initial_obs else "observações")
        txt_obs.pack(fill="x", ipady=4)

        line_blue = tk.Frame(obs_container, bg="#1976D2", height=2)
        line_blue.pack(fill="x")

        def _on_obs_focus_in(_):
            if txt_obs.get() == "observações":
                txt_obs.delete(0, "end")
                txt_obs.configure(fg="#212121")
            line_blue.configure(bg="#1565C0", height=2)

        def _on_obs_focus_out(_):
            if not txt_obs.get().strip():
                txt_obs.delete(0, "end")
                txt_obs.insert(0, "observações")
                txt_obs.configure(fg="#9E9E9E")
            line_blue.configure(bg="#1976D2", height=2)

        txt_obs.bind("<FocusIn>",  _on_obs_focus_in)
        txt_obs.bind("<FocusOut>", _on_obs_focus_out)

        # ── Rodapé direito: CANCELAR (ESC) e CONFIRMAR (F4) 50/50 ───────────
        ftr_right = tk.Frame(footer, bg="#FFFFFF")
        ftr_right.pack(side="left", fill="both", expand=True)

        btn_cancel = tk.Button(
            ftr_right,
            text="CANCELAR  (ESC)",
            font=_get_font(10.5, "bold"),
            fg="#616161",
            bg="#F5F5F5",
            activebackground="#E8E8E8",
            activeforeground="#333333",
            relief="flat",
            bd=0,
            cursor="hand2",
            command=lambda: _close(False),
        )
        btn_cancel.pack(side="left", fill="both", expand=True)
        btn_cancel.bind("<Enter>", lambda _: btn_cancel.configure(bg="#E8E8E8"))
        btn_cancel.bind("<Leave>", lambda _: btn_cancel.configure(bg="#F5F5F5"))

        btn_confirm = tk.Button(
            ftr_right,
            text="CONFIRMAR  (F4)",
            font=_get_font(10.5, "bold"),
            fg="#FFFFFF",
            bg="#4CAF50",
            activebackground="#43A047",
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            cursor="hand2",
            command=lambda: _close(True),
        )
        btn_confirm.pack(side="left", fill="both", expand=True)
        btn_confirm.bind("<Enter>", lambda _: btn_confirm.configure(bg="#43A047"))
        btn_confirm.bind("<Leave>", lambda _: btn_confirm.configure(bg="#4CAF50"))

        # Atalhos de teclado
        popup.bind("<Escape>",   lambda e: (_close(False), "break")[1])
        popup.bind("<F4>",       lambda e: (_close(True),  "break")[1])
        popup.bind("<Return>",   lambda e: (_close(True),  "break")[1])
        popup.bind("<KP_Enter>", lambda e: (_close(True),  "break")[1])
        txt_obs.bind("<Escape>",   lambda e: (_close(False), "break")[1])
        txt_obs.bind("<F4>",       lambda e: (_close(True),  "break")[1])
        txt_obs.bind("<Return>",   lambda e: (_close(True),  "break")[1])
        txt_obs.bind("<KP_Enter>", lambda e: (_close(True),  "break")[1])

        txt_obs.after(60, txt_obs.focus_set)

    def _on_product_card_click(self, prod: dict):
        """Adiciona o produto clicado ao carrinho ou incrementa se já existir."""
        disp_nome = prod.get("nome_curto", prod["nome"])
        qtd = getattr(self, "_pending_quantity", None) or 1.0
        self._set_pending_quantity(None)

        for item in self.cart_items:
            if item.get("codigo") == prod.get("codigo") or item["id"] == prod["id"]:
                item["quantidade"] += qtd
                item["total"] = (item["preco"] * item["quantidade"]) - item.get("desconto", 0.0)
                self._refresh_cart_table()
                return

        new_item = {
            "id": prod["id"],
            "codigo": prod.get("codigo", prod["id"]),
            "nome": prod["nome"],
            "nome_curto": disp_nome,
            "preco": prod["preco"],
            "quantidade": qtd,
            "unidade": prod.get("unidade", "Un"),
            "desconto": 0.0,
            "total": prod["preco"] * qtd,
        }
        self.cart_items.append(new_item)
        self._refresh_cart_table()

    def _open_discount_modal(self, item_index: int):
        """Popup de desconto: valor original, seletor, valor final."""
        if self._raise_existing_popup("_disc_popup", "_disc_scrim"):
            return

        if not (0 <= item_index < len(self.cart_items)):
            return

        item       = self.cart_items[item_index]
        preco_unit = item["preco"]
        quantidade = item["quantidade"]
        valor_orig = preco_unit * quantidade
        desc_atual = item.get("desconto", 0.0)

        prod_id   = item.get("id")
        prod_data = next((p for p in get_all_produtos() if p.get("id") == prod_id), {})
        descontos = prod_data.get("descontos", [])

        def _calc_rs(d):
            if d["tipo"] == "rs":
                return min(float(d["valor"]), valor_orig)
            return min(valor_orig * float(d["valor"]) / 100.0, valor_orig)

        def _fmt(v): return f"{v:.2f}".replace(".", ",")
        def _fmtv(v): return f"R$ {_fmt(v)}"

        POP_W, POP_H = 380, 295
        HDR_H, FTR_H = 56, 56

        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx() + (root.winfo_width()  - POP_W) // 2
        ry = root.winfo_rooty() + (root.winfo_height() - POP_H) // 2

        # Referência forward para _close (definida abaixo)
        _close_ref = [None]

        scrim = self._create_modal_scrim(lambda: _close_ref[0] and _close_ref[0](False))
        self._disc_scrim = scrim

        popup = tk.Toplevel(self)
        self._disc_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg="#CCCCCC")
        popup.geometry(f"{POP_W}x{POP_H}+{rx}+{ry}")
        popup.transient(root)
        _set_win32_owner(popup, root)
        scrim.lift(root); popup.lift(scrim); popup.focus_force()
        popup.after(10, lambda: (scrim.lift(root), popup.lift(scrim), popup.focus_force())
                    if (hasattr(self, "_disc_popup") and self._disc_popup
                        and self._disc_popup.winfo_exists()) else None)

        selected = [None]   # desconto selecionado (dict ou None)
        lbl_vf   = [None]   # label valor final (atualiza ao selecionar)
        lbl_sel  = [None]   # label dentro do seletor
        dropdown = [None]   # frame do dropdown quando aberto

        # Pré-seleciona se já tinha desconto
        for d in descontos:
            if abs(_calc_rs(d) - desc_atual) < 0.001:
                selected[0] = d
                break

        def _update_vf():
            desc_v = _calc_rs(selected[0]) if selected[0] else 0.0
            vf = max(0.0, valor_orig - desc_v)
            if lbl_vf[0]:
                lbl_vf[0].configure(text=_fmtv(vf))
            if lbl_sel[0]:
                txt = (f"- R$ {_fmt(_calc_rs(selected[0]))}  —  {selected[0]['nome']}"
                       if selected[0] else "Selecionar desconto...")
                lbl_sel[0].configure(text=txt,
                                     fg="#212121" if selected[0] else "#9E9E9E")

        def _close_dropdown():
            if dropdown[0] and dropdown[0].winfo_exists():
                try: dropdown[0].destroy()
                except Exception: pass
            dropdown[0] = None

        def _open_dropdown(anchor_widget):
            _close_dropdown()
            # Posiciona abaixo do seletor
            anchor_widget.update_idletasks()
            ax = anchor_widget.winfo_rootx()
            ay = anchor_widget.winfo_rooty() + anchor_widget.winfo_height() + 2
            DW = POP_W - 42

            dd = tk.Toplevel(popup)
            dropdown[0] = dd
            dd.overrideredirect(True)
            dd.configure(bg="#CCCCCC")
            dd.transient(popup)
            _set_win32_owner(dd, root)

            if not descontos:
                dd.geometry(f"{DW}x44+{ax}+{ay}")
                inner = tk.Frame(dd, bg="#FFFFFF")
                inner.place(x=1, y=1, width=DW-2, height=42)
                tk.Label(inner, text="Sem desconto encontrado.",
                         font=_get_font(10), fg="#9E9E9E", bg="#FFFFFF", bd=0,
                         ).pack(expand=True)
            else:
                ITEM_H = 48
                VISI   = min(len(descontos), 5)
                DH     = VISI * ITEM_H + 2
                dd.geometry(f"{DW}x{DH}+{ax}+{ay}")
                inner = tk.Frame(dd, bg="#FFFFFF")
                inner.place(x=1, y=1, width=DW-2, height=DH-2)

                row_ws = []
                def _pick(d, idx):
                    selected[0] = d
                    _update_vf()
                    _close_dropdown()
                    # Atualiza highlight
                    for j, (rf2, ln2) in enumerate(row_ws):
                        bg2 = "#E3F2FD" if j == idx else ("#F9F9F9" if j%2==0 else "#FFFFFF")
                        rf2.configure(bg=bg2); ln2.configure(bg=bg2)

                for i, d in enumerate(descontos):
                    dr = _calc_rs(d)
                    bg_r = "#E3F2FD" if selected[0] == d else ("#F9F9F9" if i%2==0 else "#FFFFFF")
                    rf2 = tk.Frame(inner, bg=bg_r, height=ITEM_H, cursor="hand2")
                    rf2.pack(fill="x")
                    rf2.pack_propagate(False)
                    tk.Frame(rf2, bg="#E0E0E0", height=1).place(relx=0, rely=1.0,
                                                                relwidth=1.0, anchor="sw")
                    ln2 = tk.Label(rf2, text=d["nome"], font=_get_font(10, "bold"),
                                   fg="#212121", bg=bg_r, bd=0, anchor="w")
                    ln2.place(x=14, rely=0.1, relwidth=0.55, relheight=0.8)
                    if d["tipo"] == "rs":
                        vt = f"- R$ {_fmt(dr)}"
                    else:
                        vt = f"- {_fmt(d['valor'])}%  (R$ {_fmt(dr)})"
                    lv2 = tk.Label(rf2, text=vt, font=_get_font(9.5),
                                   fg="#1565C0", bg=bg_r, bd=0, anchor="e")
                    lv2.place(relx=0.56, rely=0.1, relwidth=0.40, relheight=0.8)
                    row_ws.append((rf2, ln2))
                    for w in (rf2, ln2, lv2):
                        w.bind("<Button-1>", lambda _, _d=d, _i=i: _pick(_d, _i))

            dd.lift(popup)
            dd.focus_set()
            dd.bind("<Escape>", lambda _: _close_dropdown())
            dd.bind("<FocusOut>", lambda _: popup.after(100, lambda: _close_dropdown()
                    if dropdown[0] and not dd.focus_get() else None))

        def _close(save=False):
            if getattr(self, "_disc_popup", None) is None: return
            self._disc_popup = None
            _close_dropdown()
            if save and selected[0] is not None:
                desc_val = _calc_rs(selected[0])
                self.cart_items[item_index]["desconto"] = desc_val
                self.cart_items[item_index]["total"]    = max(0.0, valor_orig - desc_val)
                self._refresh_cart_table()
            try: popup.destroy()
            except Exception: pass
            try:
                if hasattr(self, "_disc_scrim") and self._disc_scrim \
                        and self._disc_scrim.winfo_exists():
                    self._disc_scrim.destroy()
            except Exception: pass
            self._disc_scrim = None
            def _rf():
                try:
                    r = self.winfo_toplevel()
                    if r and r.winfo_exists(): r.lift(); r.focus_force()
                    if hasattr(self, "_entry_search") and self._entry_search.winfo_exists():
                        self._entry_search.focus_set()
                except Exception: pass
            self.after(20, _rf)

        _close_ref[0] = _close
        popup.protocol("WM_DELETE_WINDOW", lambda: _close(False))

        # ── Card branco ────────────────────────────────────────────────────────
        card = tk.Frame(popup, bg="#FFFFFF")
        card.place(x=1, y=1, width=POP_W - 2, height=POP_H - 2)

        # Cabeçalho
        header = tk.Frame(card, bg="#FFFFFF", height=HDR_H)
        header.pack(fill="x"); header.pack_propagate(False)
        tk.Label(header, text="Desconto", font=_get_font(15), fg="#212121",
                 bg="#FFFFFF", bd=0).pack(side="left", padx=(20, 0))
        _CV, _M, _W2 = 30, 9, 2.0
        btn_x = tk.Canvas(header, width=_CV, height=_CV, bg="#FFFFFF",
                          bd=0, highlightthickness=0, cursor="hand2")
        btn_x.pack(side="right", padx=(0, 14))
        def _dx(c):
            btn_x.delete("all")
            btn_x.create_line(_M,_M,_CV-_M,_CV-_M, fill=c, width=_W2, capstyle="round")
            btn_x.create_line(_CV-_M,_M,_M,_CV-_M, fill=c, width=_W2, capstyle="round")
        _dx("#9E9E9E")
        btn_x.bind("<Enter>",    lambda _: _dx("#212121"))
        btn_x.bind("<Leave>",    lambda _: _dx("#9E9E9E"))
        btn_x.bind("<Button-1>", lambda _: _close(False))
        tk.Frame(card, bg="#E0E0E0", height=1).pack(fill="x")

        # Rodapé
        footer = tk.Frame(card, bg="#FFFFFF", height=FTR_H)
        footer.pack(side="bottom", fill="x"); footer.pack_propagate(False)
        tk.Frame(card, bg="#E0E0E0", height=1).pack(side="bottom", fill="x")
        btn_cancel = tk.Button(footer, text="CANCELAR  (ESC)", font=_get_font(11),
                               fg="#616161", bg="#FFFFFF", activebackground="#F5F5F5",
                               relief="flat", bd=0, cursor="hand2",
                               command=lambda: _close(False))
        btn_cancel.pack(side="left", fill="both", expand=True)
        btn_cancel.bind("<Enter>", lambda _: btn_cancel.configure(bg="#F5F5F5"))
        btn_cancel.bind("<Leave>", lambda _: btn_cancel.configure(bg="#FFFFFF"))
        tk.Frame(footer, bg="#E0E0E0", width=1).pack(side="left", fill="y")
        btn_ok = tk.Button(footer, text="CONFIRMAR  (ENTER)", font=_get_font(11, "bold"),
                           fg="#FFFFFF", bg="#4CAF50", activebackground="#43A047",
                           relief="flat", bd=0, cursor="hand2",
                           command=lambda: _close(True))
        btn_ok.pack(side="left", fill="both", expand=True)
        btn_ok.bind("<Enter>", lambda _: btn_ok.configure(bg="#43A047"))
        btn_ok.bind("<Leave>", lambda _: btn_ok.configure(bg="#4CAF50"))

        # Corpo
        body = tk.Frame(card, bg="#FFFFFF")
        body.pack(fill="both", expand=True)

        # Valor original
        vo = tk.Frame(body, bg="#FFFFFF")
        vo.pack(fill="x", padx=20, pady=(18, 8))
        tk.Label(vo, text="Valor original", font=_get_font(12), fg="#757575",
                 bg="#FFFFFF", bd=0, anchor="w").pack(side="left")
        tk.Label(vo, text=_fmtv(valor_orig), font=_get_font(12), fg="#212121",
                 bg="#FFFFFF", bd=0, anchor="e").pack(side="right")

        # Desconto — seletor flutuante com sombra suave 360° (mesmo modelo)
        ds = tk.Frame(body, bg="#FFFFFF")
        ds.pack(fill="x", padx=20, pady=6)
        tk.Label(ds, text="Desconto", font=_get_font(12), fg="#757575",
                 bg="#FFFFFF", bd=0, anchor="w").pack(side="left")

        FW, FH = 210, 40
        PAD_X, PAD_TOP, PAD_BOT = 5, 2, 5
        CANVAS_W = FW + 2 * PAD_X
        CANVAS_H = FH + PAD_TOP + PAD_BOT

        popup._img_sel_shadow = _create_floating_card_shadow_image(
            card_w=FW, card_h=FH, pad_x=PAD_X, pad_top=PAD_TOP, pad_bot=PAD_BOT, radius=2, alpha=36
        )

        canv_sel = tk.Canvas(
            ds, bg="#FFFFFF", width=CANVAS_W, height=CANVAS_H,
            bd=0, highlightthickness=0
        )
        canv_sel.pack(side="right")
        canv_sel.create_image(0, 0, anchor="nw", image=popup._img_sel_shadow)

        sel_card = tk.Frame(canv_sel, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        canv_sel.create_window(PAD_X, PAD_TOP, anchor="nw", window=sel_card, width=FW, height=FH)

        init_txt = (f"- R$ {_fmt(_calc_rs(selected[0]))}  —  {selected[0]['nome']}"
                    if selected[0] else "Selecionar desconto...")
        init_fg  = "#212121" if selected[0] else "#9E9E9E"
        lbl_s = tk.Label(sel_card, text=init_txt, font=_get_font(11),
                         fg=init_fg, bg="#FFFFFF", bd=0, anchor="w", cursor="hand2")
        lbl_s.pack(fill="both", expand=True, padx=10)
        lbl_sel[0] = lbl_s

        def _toggle(e=None):
            if dropdown[0] and dropdown[0].winfo_exists():
                _close_dropdown()
            else:
                _open_dropdown(sel_card)
        for w in (canv_sel, sel_card, lbl_s):
            w.bind("<Button-1>", _toggle)

        # Valor final
        vff = tk.Frame(body, bg="#FFFFFF")
        vff.pack(fill="x", padx=20, pady=(8, 10))
        tk.Label(vff, text="Valor final", font=_get_font(12), fg="#757575",
                 bg="#FFFFFF", bd=0, anchor="w").pack(side="left")
        vf_init = max(0.0, valor_orig - (_calc_rs(selected[0]) if selected[0] else 0.0))
        lbl_v = tk.Label(vff, text=_fmtv(vf_init), font=_get_font(12, "bold"),
                         fg="#212121", bg="#FFFFFF", bd=0, anchor="e")
        lbl_v.pack(side="right")
        lbl_vf[0] = lbl_v

        # Binds teclado
        def _on_key(e):
            k = e.keysym
            if k in ("Return", "KP_Enter"): _close(True)
            elif k == "Escape": _close(False)
        popup.bind("<Key>", _on_key)
        popup.focus_set()


    def _open_qty_modal(self, target_item_index=None):
        """Popup de Quantidade com numpad fiel ao ConnectPlug."""
        # Se já estiver aberto, traz para frente
        if self._raise_existing_popup("_qty_popup", "_qty_scrim"):
            return

        POP_W, POP_H = 360, 420
        HDR_H  = 60
        FTR_H  = 50

        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx() + (root.winfo_width()  - POP_W) // 2
        ry = root.winfo_rooty() + (root.winfo_height() - POP_H) // 2

        scrim = self._create_modal_scrim(lambda: _close_qty(False))
        self._qty_scrim = scrim

        popup = tk.Toplevel(self)
        self._qty_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg="#CCCCCC")
        popup.geometry(f"{POP_W}x{POP_H}+{rx}+{ry}")
        popup.transient(root)
        _set_win32_owner(popup, root)
        scrim.lift(root)
        popup.lift(scrim)
        popup.focus_force()
        popup.after(10, lambda: (scrim.lift(root), popup.lift(scrim), popup.focus_force()) if (hasattr(self, "_qty_popup") and self._qty_popup and self._qty_popup.winfo_exists()) else None)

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
                qty_str = ["0"]
                _is_first_press = [False]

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
            try:
                if hasattr(self, "_qty_scrim") and self._qty_scrim and self._qty_scrim.winfo_exists():
                    self._qty_scrim.destroy()
            except Exception:
                pass
            self._qty_scrim = None

            def _refocus():
                try:
                    root = self.winfo_toplevel()
                    if root and root.winfo_exists():
                        root.lift()
                        root.focus_force()
                    if hasattr(self, "_entry_search") and self._entry_search.winfo_exists():
                        self._entry_search.focus_set()
                    else:
                        self.focus_set()
                except Exception:
                    pass
            self.after(20, _refocus)
            self.after(60, lambda: (self.winfo_toplevel().focus_force(), self._entry_search.focus_set()) if (hasattr(self, "_entry_search") and self._entry_search.winfo_exists()) else None)

        popup.protocol("WM_DELETE_WINDOW", lambda: _close_qty(False))

        # Card branco
        card = tk.Frame(popup, bg="#FFFFFF")
        card.place(x=1, y=1, width=POP_W - 2, height=POP_H - 2)

        # ── Cabeçalho ─────────────────────────────────────────────────────────
        header = tk.Frame(card, bg="#FFFFFF", height=HDR_H)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(
            header, text="Quantidade",
            font=_get_font(16), fg="#212121", bg="#FFFFFF", bd=0,
        ).pack(side="left", padx=(20, 0), pady=(0, 0))

        # Botão X simétrico
        _CV, _M, _W = 32, 9, 2.2
        btn_x = tk.Canvas(header, width=_CV, height=_CV, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        btn_x.pack(side="right", padx=(0, 14))

        def _draw_x_qty(color):
            btn_x.delete("all")
            btn_x.create_line(_M, _M, _CV-_M, _CV-_M, fill=color, width=_W, capstyle="round")
            btn_x.create_line(_CV-_M, _M, _M, _CV-_M, fill=color, width=_W, capstyle="round")

        _draw_x_qty("#9E9E9E")
        btn_x.bind("<Enter>",    lambda _: _draw_x_qty("#212121"))
        btn_x.bind("<Leave>",    lambda _: _draw_x_qty("#9E9E9E"))
        btn_x.bind("<Button-1>", lambda _: _close_qty(False))

        tk.Frame(card, bg="#E0E0E0", height=1).pack(fill="x")

        # ── Rodapé ────────────────────────────────────────────────────────────
        footer = tk.Frame(card, bg="#FFFFFF", height=FTR_H)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        tk.Frame(card, bg="#E0E0E0", height=1).pack(side="bottom", fill="x")

        btn_cancel = tk.Button(
            footer, text="CANCELAR  (ESC)",
            font=_get_font(11),
            fg="#616161", bg="#FFFFFF",
            activebackground="#F5F5F5", activeforeground="#333333",
            relief="flat", bd=0, cursor="hand2",
            command=lambda: _close_qty(False),
        )
        btn_cancel.pack(side="left", fill="both", expand=True)
        btn_cancel.bind("<Enter>", lambda _: btn_cancel.configure(bg="#F5F5F5"))
        btn_cancel.bind("<Leave>", lambda _: btn_cancel.configure(bg="#FFFFFF"))

        tk.Frame(footer, bg="#E0E0E0", width=1).pack(side="left", fill="y")

        btn_ok = tk.Button(
            footer, text="CONFIRMAR  (ENTER)",
            font=_get_font(11, "bold"),
            fg="#FFFFFF", bg="#4CAF50",
            activebackground="#43A047", activeforeground="#FFFFFF",
            relief="flat", bd=0, cursor="hand2",
            command=lambda: _close_qty(True),
        )
        btn_ok.pack(side="left", fill="both", expand=True)
        btn_ok.bind("<Enter>", lambda _: btn_ok.configure(bg="#43A047"))
        btn_ok.bind("<Leave>", lambda _: btn_ok.configure(bg="#4CAF50"))

        # ── Corpo ─────────────────────────────────────────────────────────────
        body = tk.Frame(card, bg="#FFFFFF")
        body.pack(fill="both", expand=True)

        # Linha de controle: [−] [campo] [Un] [+]
        ctrl = tk.Frame(body, bg="#FFFFFF")
        ctrl.pack(fill="x", padx=16, pady=(14, 12))

        def _update_display():
            val = qty_str[0] or "0"
            _lbl_display.configure(text=val)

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
            if len(qty_str[0]) > 1:
                qty_str[0] = qty_str[0][:-1]
            else:
                qty_str[0] = "0"
            _update_display()

        def _clear():
            qty_str[0] = "0"
            _update_display()

        def _increment():
            raw = (qty_str[0] or "0").replace(",", ".")
            try:
                v = float(raw)
            except ValueError:
                v = 0.0
            v += 1.0
            qty_str[0] = str(int(v)) if v.is_integer() else f"{v:.3f}".rstrip("0").rstrip(".").replace(".", ",")
            _update_display()

        def _decrement():
            raw = (qty_str[0] or "0").replace(",", ".")
            try:
                v = float(raw)
            except ValueError:
                v = 0.0
            v = max(0.0, v - 1.0)
            qty_str[0] = str(int(v)) if v.is_integer() else f"{v:.3f}".rstrip("0").rstrip(".").replace(".", ",")
            _update_display()

        # Helper: renderiza circulo PIL (anti-aliased)
        def _make_circle_btn(parent, normal_color, hover_color, symbol, on_click):
            SIZE = 38
            SCALE = 4  # supersample para anti-aliasing
            cv = tk.Canvas(parent, width=SIZE, height=SIZE, bg="#FFFFFF",
                           bd=0, highlightthickness=0, cursor="hand2")

            def _render(hex_color):
                from PIL import Image as _I, ImageDraw as _D, ImageTk as _IT
                s = SIZE * SCALE
                img = _I.new("RGBA", (s, s), (0, 0, 0, 0))
                draw = _D.Draw(img)
                h = hex_color.lstrip("#")
                r, g, b = int(h[0:2],16), int(h[2:4],16), int(h[4:6],16)
                # Circulo preenchido suave
                draw.ellipse([2, 2, s-3, s-3], fill=(r, g, b, 255))
                # Simbolo branco (linha horizontal ou +)
                lw = max(3, SCALE * 2)  # espessura da linha
                cx = s // 2
                cy = s // 2
                arm = int(s * 0.28)
                draw.line([cx - arm, cy, cx + arm, cy], fill=(255,255,255,255), width=lw)
                if symbol == "plus":
                    draw.line([cx, cy - arm, cx, cy + arm], fill=(255,255,255,255), width=lw)
                # Reduz para SIZE com LANCZOS para anti-aliasing
                img = img.resize((SIZE, SIZE), _I.LANCZOS)
                photo = _IT.PhotoImage(img)
                cv._photo = photo
                cv.delete("all")
                cv.create_image(0, 0, anchor="nw", image=photo)

            _render(normal_color)
            cv.bind("<Enter>",     lambda e: _render(hover_color))
            cv.bind("<Leave>",     lambda e: _render(normal_color))
            cv.bind("<Button-1>",  lambda e: on_click())
            return cv

        # Botão circular menos
        cv_minus = _make_circle_btn(ctrl, "#BDBDBD", "#9E9E9E", "minus", _decrement)
        cv_minus.pack(side="left")

        # Campo display central
        field_frame = tk.Frame(ctrl, bg="#FFFFFF", highlightthickness=1,
                               highlightbackground="#D0D0D0", highlightcolor="#1976D2")
        field_frame.pack(side="left", fill="both", expand=True, padx=10, ipady=5)

        _lbl_display = tk.Label(
            field_frame, text=qty_str[0],
            font=_get_font(22), fg="#212121", bg="#FFFFFF", bd=0, anchor="w",
        )
        _lbl_display.pack(side="left", fill="both", expand=True, padx=(12, 0))

        tk.Label(
            field_frame, text=unidade,
            font=_get_font(12), fg="#1976D2", bg="#FFFFFF", bd=0,
        ).pack(side="right", padx=(0, 12))

        # Botão circular mais
        cv_plus = _make_circle_btn(ctrl, "#4CAF50", "#43A047", "plus", _increment)
        cv_plus.pack(side="right")

        # Divisor sutil abaixo do controle
        tk.Frame(body, bg="#E0E0E0", height=1).pack(fill="x", padx=16, pady=(0, 10))

        # ── Numpad ────────────────────────────────────────────────────────────
        pad = tk.Frame(body, bg="#FFFFFF")
        pad.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        for c in range(3):
            pad.grid_columnconfigure(c, weight=1, uniform="np_col")
        for r in range(4):
            pad.grid_rowconfigure(r, weight=1, uniform="np_row")

        def _make_key(row, col, text, bg, hover_bg, cmd, special=None):
            """Cria tecla com cantos arredondados, fonte Roboto, supersampling 3x."""
            RADIUS = 6
            SCALE  = 3          # supersample -> LANCZOS para nitidez maxima
            FONT_PT = 15        # tamanho da fonte (menor que antes)
            cv = tk.Canvas(pad, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
            cv.grid(row=row, column=col, padx=2, pady=2, sticky="nsew")

            def _hex_to_rgb(h):
                h = h.lstrip("#")
                return int(h[0:2],16), int(h[2:4],16), int(h[4:6],16)

            def _draw(fill_hex):
                from PIL import Image as _I, ImageDraw as _D, ImageFont as _IF, ImageTk as _IT
                W = cv.winfo_width()
                H = cv.winfo_height()
                if W < 4 or H < 4:
                    return
                # Renderiza em SCALE vezes o tamanho real
                sw, sh = W * SCALE, H * SCALE
                img  = _I.new("RGBA", (sw, sh), (0, 0, 0, 0))
                draw = _D.Draw(img)
                cr, cg, cb = _hex_to_rgb(fill_hex)
                rad = RADIUS * SCALE
                draw.rounded_rectangle([0, 0, sw-1, sh-1], radius=rad, fill=(cr, cg, cb, 255))

                if special == "backspace":
                    # Icone backspace com tamanho FIXO (nao proporcional ao botao)
                    # para evitar distorcao em botoes largos
                    cx, cy = sw // 2, sh // 2
                    aw = int(min(sw, sh) * 0.72)  # largura baseada no menor lado
                    ah = int(min(sw, sh) * 0.44)  # altura idem -> proporcao quadrada
                    lx = cx - aw // 2
                    rx = cx + aw // 2
                    tip = lx + int(aw * 0.26)
                    pts = [lx, cy, tip, cy - ah//2, rx, cy - ah//2,
                           rx, cy + ah//2, tip, cy + ah//2]
                    draw.polygon(pts, fill=(255, 255, 255, 255))
                    # X interno
                    pad_x = int(aw * 0.10)
                    pad_y = int(ah * 0.22)
                    x1, y1 = tip + pad_x, cy - ah//2 + pad_y
                    x2, y2 = rx  - pad_x, cy + ah//2 - pad_y
                    lw = max(3, SCALE + 1)
                    draw.line([x1, y1, x2, y2], fill=(cr, cg, cb, 255), width=lw)
                    draw.line([x2, y1, x1, y2], fill=(cr, cg, cb, 255), width=lw)
                elif text:
                    # Carrega fonte Roboto (mesma do app)
                    fnt = None
                    fs  = FONT_PT * SCALE
                    for fname in ("Roboto-Bold.ttf", "Roboto-Regular.ttf",
                                  "segoeuib.ttf", "segoeui.ttf",
                                  "arialbd.ttf",  "arial.ttf"):
                        try:
                            fnt = _IF.truetype(fname, fs)
                            break
                        except Exception:
                            pass
                    if fnt is None:
                        fnt = _IF.load_default()
                    try:
                        bb = draw.textbbox((0, 0), text, font=fnt)
                        tx = (sw - (bb[2]-bb[0])) // 2 - bb[0]
                        ty = (sh - (bb[3]-bb[1])) // 2 - bb[1]
                    except AttributeError:
                        tw, th = draw.textsize(text, font=fnt)
                        tx, ty = (sw-tw)//2, (sh-th)//2
                    draw.text((tx, ty), text, font=fnt, fill=(255, 255, 255, 255))

                # Reduz para tamanho real com LANCZOS
                img   = img.resize((W, H), _I.LANCZOS)
                photo = _IT.PhotoImage(img)
                cv._photo = photo
                cv.delete("all")
                cv.create_image(0, 0, anchor="nw", image=photo)

            cv.bind("<Configure>", lambda e: _draw(bg))
            cv.bind("<Enter>",     lambda e: _draw(hover_bg))
            cv.bind("<Leave>",     lambda e: _draw(bg))
            cv.bind("<Button-1>",  lambda e: cmd())
            return cv

        # Teclas 1 a 9
        for r, row_items in enumerate([["1", "2", "3"], ["4", "5", "6"], ["7", "8", "9"]]):
            for c, dig in enumerate(row_items):
                _make_key(r, c, dig, "#8D8D8D", "#757575", lambda d=dig: _press(d))

        # Linha 4: Backspace, 0, C
        _make_key(3, 0, "", "#FF602D", "#E5501F", _backspace, special="backspace")
        _make_key(3, 1, "0", "#8D8D8D", "#757575", lambda: _press("0"))
        _make_key(3, 2, "C", "#FF602D", "#E5501F", _clear)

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
        popup.focus_set()

    def _clear_cart_confirm(self):
        """Abre modal ConnectPlug com scrim para confirmar abandono da venda."""
        if hasattr(self, "_tip_trash"):
            self._tip_trash.hide()
        if not self.cart_items and not getattr(self, "_pending_quantity", None):
            return

        if self._raise_existing_popup("_abandon_popup", "_abandon_scrim"):
            return

        POP_W, POP_H = 414, 120
        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx() + (root.winfo_width()  - POP_W) // 2
        ry = root.winfo_rooty() + (root.winfo_height() - POP_H) // 2

        scrim = self._create_modal_scrim(lambda: _close(False))
        self._abandon_scrim = scrim

        popup = tk.Toplevel(self)
        self._abandon_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg="#CCCCCC")
        popup.geometry(f"{POP_W}x{POP_H}+{rx}+{ry}")
        popup.transient(root)
        _set_win32_owner(popup, root)
        scrim.lift(root)
        popup.lift(scrim)
        popup.focus_force()
        popup.after(10, lambda: (scrim.lift(root), popup.lift(scrim), popup.focus_force()) if (hasattr(self, "_abandon_popup") and self._abandon_popup and self._abandon_popup.winfo_exists()) else None)

        def _close(confirm=False):
            if getattr(self, "_abandon_popup", None) is None:
                return
            self._abandon_popup = None

            if confirm:
                self.cart_items.clear()
                self._set_pending_quantity(None)
                self._refresh_cart_table()

            try:
                popup.destroy()
            except Exception:
                pass
            try:
                if hasattr(self, "_abandon_scrim") and self._abandon_scrim and self._abandon_scrim.winfo_exists():
                    self._abandon_scrim.destroy()
            except Exception:
                pass
            self._abandon_scrim = None

            def _refocus():
                try:
                    if root and root.winfo_exists():
                        root.lift()
                        root.focus_force()
                    if hasattr(self, "_entry_search") and self._entry_search.winfo_exists():
                        self._entry_search.focus_set()
                    else:
                        self.focus_set()
                except Exception:
                    pass
            self.after(20, _refocus)
            self.after(60, lambda: (self.winfo_toplevel().focus_force(), self._entry_search.focus_set()) if (hasattr(self, "_entry_search") and self._entry_search.winfo_exists()) else None)

        popup.protocol("WM_DELETE_WINDOW", lambda: _close(False))

        card = tk.Frame(popup, bg="#FFFFFF")
        card.place(x=1, y=1, width=POP_W - 2, height=POP_H - 2)

        body = tk.Frame(card, bg="#FFFFFF", height=66)
        body.pack(side="top", fill="x")
        body.pack_propagate(False)

        lbl_msg = tk.Label(
            body,
            text="Você tem certeza que deseja abandonar a venda?",
            font=_get_font(12),
            fg="#333333",
            bg="#FFFFFF",
            bd=0,
            anchor="center",
        )
        lbl_msg.pack(fill="both", expand=True, padx=16, pady=4)

        tk.Frame(card, bg="#E0E0E0", height=1).pack(side="top", fill="x")

        footer = tk.Frame(card, bg="#F5F5F5", height=52)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)

        btn_cancel = tk.Button(
            footer,
            text="CANCELAR  (ESC)",
            font=_get_font(11),
            fg="#424242",
            bg="#F5F5F5",
            activebackground="#EBEBEB",
            activeforeground="#212121",
            relief="flat",
            bd=0,
            cursor="hand2",
            command=lambda: _close(False),
        )
        btn_cancel.pack(side="left", fill="both", expand=True)
        btn_cancel.bind("<Enter>", lambda _: btn_cancel.configure(bg="#EBEBEB"))
        btn_cancel.bind("<Leave>", lambda _: btn_cancel.configure(bg="#F5F5F5"))

        tk.Frame(footer, bg="#E0E0E0", width=1).pack(side="left", fill="y")

        btn_confirm = tk.Button(
            footer,
            text="CONFIRMAR  (ENTER)",
            font=_get_font(11, "bold"),
            fg="#FFFFFF",
            bg="#4CAF50",
            activebackground="#43A047",
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            cursor="hand2",
            command=lambda: _close(True),
        )
        btn_confirm.pack(side="left", fill="both", expand=True)
        btn_confirm.bind("<Enter>", lambda _: btn_confirm.configure(bg="#43A047"))
        btn_confirm.bind("<Leave>", lambda _: btn_confirm.configure(bg="#4CAF50"))

        def _on_key(e):
            k = e.keysym or ""
            if k == "Escape":
                _close(False)
                return "break"
            if k in ("Return", "KP_Enter"):
                _close(True)
                return "break"

        popup.bind("<Key>", _on_key)
        popup.focus_set()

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
        """Abre popup 'Configurações do caixa' com 2 toggles."""
        if hasattr(self, "_tip_gear"):
            self._tip_gear.hide()

        # Evita duplicação
        if self._raise_existing_popup("_cfg_popup", "_cfg_scrim"):
            return

        # ── Opções de configuração ─────────────────────────────────────────
        _OPTIONS = [
            ("esconder_categorias", "Esconder a listagem de categorias"),
            ("esconder_produtos",    "Esconder a listagem de produtos"),
        ]

        # Inicializa cfg se necessário
        if not hasattr(self, "_caixa_cfg") or self._caixa_cfg is None:
            self._caixa_cfg = _load_caixa_config()

        # ── Dimensões ──────────────────────────────────────────────────────
        POP_W  = 400
        HDR_H  = 60
        FTR_H  = 52
        ROW_H  = 50
        POP_H  = HDR_H + 1 + len(_OPTIONS) * ROW_H + 1 + FTR_H

        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx() + (root.winfo_width()  - POP_W) // 2
        ry = root.winfo_rooty() + (root.winfo_height() - POP_H) // 2

        scrim = self._create_modal_scrim(lambda: _close(False))
        self._cfg_scrim = scrim

        popup = tk.Toplevel(self)
        self._cfg_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg="#CCCCCC")
        popup.geometry(f"{POP_W}x{POP_H}+{rx}+{ry}")
        popup.transient(root)
        _set_win32_owner(popup, root)
        scrim.lift(root)
        popup.lift(scrim)
        popup.focus_force()
        popup.after(10, lambda: (
            scrim.lift(root), popup.lift(scrim), popup.focus_force()
        ) if (hasattr(self, "_cfg_popup") and self._cfg_popup and self._cfg_popup.winfo_exists()) else None)

        # ── Fechamento ─────────────────────────────────────────────────────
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
            try:
                if hasattr(self, "_cfg_scrim") and self._cfg_scrim and self._cfg_scrim.winfo_exists():
                    self._cfg_scrim.destroy()
            except Exception:
                pass
            self._cfg_scrim = None

            def _refocus():
                try:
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
            self.after(60, lambda: (
                self.winfo_toplevel().focus_force(),
                self._entry_search.focus_set()
            ) if (hasattr(self, "_entry_search") and self._entry_search.winfo_exists()) else None)

        popup.protocol("WM_DELETE_WINDOW", lambda: _close(False))

        # ── Estrutura interna ──────────────────────────────────────────────
        card = tk.Frame(popup, bg="#FFFFFF")
        card.place(x=1, y=1, width=POP_W - 2, height=POP_H - 2)

        # ── Cabeçalho ──────────────────────────────────────────────────────
        header = tk.Frame(card, bg="#FFFFFF", height=HDR_H)
        header.pack(fill="x")
        header.pack_propagate(False)

        # ── Ícone ⚙ HD via PIL LANCZOS (alta nitidez sem serrilhado) ──────────
        _ico_gear_hdr = None
        try:
            _gear_path = os.path.join(ICONS_DIR, "icon_gear_hd.png")
            if os.path.exists(_gear_path):
                _g_src = Image.open(_gear_path).convert("RGBA")
                _bbox = _g_src.getbbox()
                if _bbox:
                    _g_src = _g_src.crop(_bbox)
                _r, _g, _b, _a = _g_src.split()
                _color_img = Image.new("RGBA", _g_src.size, (97, 97, 97, 255))
                _tinted = Image.composite(_color_img, Image.new("RGBA", _g_src.size, (0, 0, 0, 0)), _a)
                ICON_DISP = 20
                _res = _tinted.resize((ICON_DISP, ICON_DISP), Image.Resampling.LANCZOS)
                _bg_w = Image.new("RGBA", (ICON_DISP, ICON_DISP), (255, 255, 255, 255))
                _bg_w.alpha_composite(_res)
                _ico_gear_hdr = ImageTk.PhotoImage(_bg_w)
                popup._ico_gear_hdr_ref = _ico_gear_hdr
        except Exception:
            _ico_gear_hdr = None

        hdr_left = tk.Frame(header, bg="#FFFFFF")
        hdr_left.pack(side="left", fill="y", padx=(22, 0))

        if _ico_gear_hdr:
            lbl_gear_hdr = tk.Label(hdr_left, image=_ico_gear_hdr, bg="#FFFFFF", bd=0)
            lbl_gear_hdr.pack(side="left", padx=(0, 10))
            lbl_gear_hdr._img = _ico_gear_hdr

        # Título usando exatamente a mesma fonte da tabela (Roboto 13.5px)
        tk.Label(
            hdr_left,
            text="Configurações do caixa",
            font=_get_font(13.5),
            fg="#212121",
            bg="#FFFFFF",
            bd=0,
        ).pack(side="left")

        _CV, _M, _W2 = 32, 9, 2.2
        _C_N, _C_H = "#9E9E9E", "#212121"
        btn_x = tk.Canvas(header, width=_CV, height=_CV,
                           bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        btn_x.pack(side="right", padx=(0, 14))

        def _draw_x(c):
            btn_x.delete("all")
            btn_x.create_line(_M, _M, _CV - _M, _CV - _M, fill=c, width=_W2, capstyle="round")
            btn_x.create_line(_CV - _M, _M, _M, _CV - _M, fill=c, width=_W2, capstyle="round")

        _draw_x(_C_N)
        btn_x.bind("<Enter>",    lambda _: _draw_x(_C_H))
        btn_x.bind("<Leave>",    lambda _: _draw_x(_C_N))
        btn_x.bind("<Button-1>", lambda _: _close(False))

        tk.Frame(card, bg="#E0E0E0", height=1).pack(fill="x")

        # ── Rodapé ─────────────────────────────────────────────────────────
        footer = tk.Frame(card, bg="#FFFFFF", height=FTR_H)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        tk.Frame(card, bg="#E0E0E0", height=1).pack(side="bottom", fill="x")

        # ── Corpo ──────────────────────────────────────────────────────────
        body = tk.Frame(card, bg="#FFFFFF")
        body.pack(fill="both", expand=True)

        # ── Switch com PIL 4x Supersampling + LANCZOS (Ultra-nítido) ────────
        SW_W, SW_H = 38, 22
        SCALE = 4
        SSW, SSH = SW_W * SCALE, SW_H * SCALE

        TRK_W = 34 * SCALE
        TRK_H = 14 * SCALE
        TRK_X = (SSW - TRK_W) // 2
        TRK_Y = (SSH - TRK_H) // 2

        KNOB_D = 20 * SCALE
        KNOB_Y = (SSH - KNOB_D) // 2
        KNOB_X_OFF = TRK_X - 1 * SCALE
        KNOB_X_ON  = TRK_X + TRK_W - KNOB_D + 1 * SCALE

        def _render_switch_photo(is_on: bool):
            im = Image.new("RGBA", (SSW, SSH), (255, 255, 255, 255))
            draw = ImageDraw.Draw(im)

            if not is_on:
                trk_color = (189, 189, 189, 255)  # #BDBDBD
                knob_color = (255, 255, 255, 255) # #FFFFFF
                kx = KNOB_X_OFF
            else:
                trk_color = (165, 214, 167, 255)  # #A5D6A7 (verde suave)
                knob_color = (76, 175, 80, 255)   # #4CAF50 (verde vibrante)
                kx = KNOB_X_ON

            # Desenha o trilho arredondado
            r = TRK_H // 2
            draw.rounded_rectangle(
                [TRK_X, TRK_Y, TRK_X + TRK_W, TRK_Y + TRK_H],
                radius=r, fill=trk_color
            )

            # Sombra suave sob o botão circular
            sh_im = Image.new("RGBA", (SSW, SSH), (0, 0, 0, 0))
            sh_draw = ImageDraw.Draw(sh_im)
            sh_draw.ellipse(
                [kx, KNOB_Y + int(1.5 * SCALE), kx + KNOB_D, KNOB_Y + KNOB_D + int(1.5 * SCALE)],
                fill=(0, 0, 0, 40)
            )
            sh_im = sh_im.filter(ImageFilter.GaussianBlur(1.2 * SCALE))
            im.alpha_composite(sh_im)

            # Desenha o botão (knob)
            draw = ImageDraw.Draw(im)
            draw.ellipse([kx, KNOB_Y, kx + KNOB_D, KNOB_Y + KNOB_D], fill=knob_color)
            if not is_on:
                draw.ellipse(
                    [kx, KNOB_Y, kx + KNOB_D, KNOB_Y + KNOB_D],
                    outline=(218, 218, 218, 255), width=SCALE
                )

            res = im.resize((SW_W, SW_H), Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(res)

        _img_sw_off = _render_switch_photo(False)
        _img_sw_on  = _render_switch_photo(True)
        popup._sw_photos = (_img_sw_off, _img_sw_on)  # Evita garbage collection

        _vars: dict = {}
        _tgl_labels: dict = {}

        def _update_toggle_ui(key):
            val = bool(_vars[key].get())
            lbl_widget = _tgl_labels.get(key)
            if lbl_widget and lbl_widget.winfo_exists():
                lbl_widget.configure(image=_img_sw_on if val else _img_sw_off)

        # ── Linhas de opções com a fonte oficial da tabela (Roboto) ─────────
        for key, label_text in _OPTIONS:
            var = tk.IntVar(value=1 if self._caixa_cfg.get(key, False) else 0)
            _vars[key] = var

            row = tk.Frame(body, bg="#FFFFFF", height=ROW_H, cursor="hand2")
            row.pack(fill="x")
            row.pack_propagate(False)

            init_img = _img_sw_on if var.get() else _img_sw_off
            lbl_sw = tk.Label(row, image=init_img, bg="#FFFFFF", bd=0, cursor="hand2")
            lbl_sw.pack(side="left", padx=(22, 14), pady=0, anchor="center")
            _tgl_labels[key] = lbl_sw

            # Letras usando exatamente a mesma fonte e contraste da tabela (#212121)
            lbl_txt = tk.Label(
                row,
                text=label_text,
                font=_get_font(10),
                fg="#212121",
                bg="#FFFFFF",
                bd=0,
                anchor="w",
                cursor="hand2",
            )
            lbl_txt.pack(side="left", fill="y")

            def _toggle_action(k=key):
                _vars[k].set(0 if _vars[k].get() else 1)
                _update_toggle_ui(k)

            # Clique em qualquer elemento da linha alterna o switch
            row.bind("<Button-1>", lambda _, k=key: _toggle_action(k))
            lbl_sw.bind("<Button-1>", lambda _, k=key: _toggle_action(k))
            lbl_txt.bind("<Button-1>", lambda _, k=key: _toggle_action(k))

        # ── Botões do rodapé ────────────────────────────────────────────────
        btn_cancel = tk.Button(
            footer, text="CANCELAR  (ESC)",
            font=_get_font(11),
            fg="#616161", bg="#FFFFFF",
            activebackground="#F5F5F5", activeforeground="#333333",
            relief="flat", bd=0, cursor="hand2",
            command=lambda: _close(False),
        )
        btn_cancel.pack(side="left", fill="both", expand=True, ipady=8)
        btn_cancel.bind("<Enter>", lambda _: btn_cancel.configure(bg="#F5F5F5"))
        btn_cancel.bind("<Leave>", lambda _: btn_cancel.configure(bg="#FFFFFF"))

        tk.Frame(footer, bg="#E0E0E0", width=1).pack(side="left", fill="y")

        btn_save = tk.Button(
            footer, text="SALVAR  (ENTER)",
            font=_get_font(11, "bold"), fg="#FFFFFF", bg="#4CAF50",
            activebackground="#43A047", activeforeground="#FFFFFF",
            relief="flat", bd=0, cursor="hand2",
            command=lambda: _close(True),
        )
        btn_save.pack(side="left", fill="both", expand=True, ipady=8)
        btn_save.bind("<Enter>", lambda _: btn_save.configure(bg="#43A047"))
        btn_save.bind("<Leave>", lambda _: btn_save.configure(bg="#4CAF50"))

        # ── Atalhos ─────────────────────────────────────────────────────────
        popup.bind("<Escape>",   lambda e: (_close(False), "break")[1])
        popup.bind("<Return>",   lambda e: (_close(True),  "break")[1])
        popup.bind("<KP_Enter>", lambda e: (_close(True),  "break")[1])


    def _on_menu_options(self):
        """Abre popup de Observação da venda (fiel ao ConnectPlug)."""
        if hasattr(self, "_tip_menu_opt"):
            self._tip_menu_opt.hide()

        # Evita abrir múltiplos popups simultâneos
        if self._raise_existing_popup("_obs_popup", "_obs_scrim"):
            return

        POP_W, POP_H = 450, 360
        HDR_H = 60
        FTR_H = 52

        popup = tk.Toplevel(self)
        self._obs_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg="#CCCCCC")   # 1px border via background

        root = self.winfo_toplevel()
        root.update_idletasks()
        rx = root.winfo_rootx() + (root.winfo_width()  - POP_W) // 2
        ry = root.winfo_rooty() + (root.winfo_height() - POP_H) // 2
        scrim = self._create_modal_scrim(lambda: _close_popup(False))
        self._obs_scrim = scrim
        popup.geometry(f"{POP_W}x{POP_H}+{rx}+{ry}")
        popup.transient(root)
        _set_win32_owner(popup, root)
        scrim.lift(root)
        popup.lift(scrim)
        popup.focus_force()
        popup.after(10, lambda: (scrim.lift(root), popup.lift(scrim), popup.focus_force()) if (hasattr(self, "_obs_popup") and self._obs_popup and self._obs_popup.winfo_exists()) else None)
        # Não usa grab_set() — evita conflito com bind_all("<Key>") do main.py
        # Gerenciamos o foco manualmente para manter o popup em primeiro plano

        def _close_popup(save=False):
            """Fecha o popup com segurança, sem grab, sem travamento."""
            if self._obs_popup is None:
                return  # já fechado, evita dupla execução
            self._obs_popup = None  # marca como fechado imediatamente
            if save:
                try:
                    self._obs_venda = txt.get("1.0", "end-1c").strip()
                except Exception:
                    pass
            try:
                popup.destroy()
            except Exception:
                pass
            try:
                if hasattr(self, "_obs_scrim") and self._obs_scrim and self._obs_scrim.winfo_exists():
                    self._obs_scrim.destroy()
            except Exception:
                pass
            self._obs_scrim = None
            # Devolve foco à janela principal após um frame para o Tkinter processar o destroy
            def _refocus():
                try:
                    root = self.winfo_toplevel()
                    if root and root.winfo_exists():
                        root.lift()
                        root.focus_force()
                    if hasattr(self, "_entry_search") and self._entry_search.winfo_exists():
                        self._entry_search.focus_set()
                    else:
                        self.focus_set()
                except Exception:
                    pass
            self.after(20, _refocus)
            self.after(60, lambda: (self.winfo_toplevel().focus_force(), self._entry_search.focus_set()) if (hasattr(self, "_entry_search") and self._entry_search.winfo_exists()) else None)

        popup.protocol("WM_DELETE_WINDOW", lambda: _close_popup(False))

        # ── Card interno (fundo branco, 1px dentro da borda cinza) ───────────
        card = tk.Frame(popup, bg="#FFFFFF")
        card.place(x=1, y=1, width=POP_W - 2, height=POP_H - 2)

        # ── Cabeçalho (60px, linha cinza no fundo) ───────────────────────────
        header = tk.Frame(card, bg="#FFFFFF", height=HDR_H)
        header.pack(fill="x")
        header.pack_propagate(False)

        # Ícone de observação oficial extraído fielmente da referência
        _ico_hdr = None
        try:
            _path_obs = os.path.join(ICONS_DIR, "icon_modal_obs.png")
            if os.path.exists(_path_obs):
                _im_obs = Image.open(_path_obs).convert("RGBA")
                _ico_hdr = ImageTk.PhotoImage(_im_obs)
                popup._ico_hdr_ref = _ico_hdr
        except Exception:
            _ico_hdr = None

        # Container para o ícone + texto (centralizado verticalmente)
        hdr_left = tk.Frame(header, bg="#FFFFFF")
        hdr_left.pack(side="left", fill="y", padx=(22, 0))

        if _ico_hdr:
            lbl_ico = tk.Label(hdr_left, image=_ico_hdr, bg="#FFFFFF", bd=0)
            lbl_ico.pack(side="left", padx=(0, 12))
            lbl_ico._img = _ico_hdr
        else:
            tk.Label(hdr_left, text="\u2261", font=_get_font(14),
                     fg="#616161", bg="#FFFFFF", bd=0).pack(side="left", padx=(0, 10))

        # Texto com a mesma família de fontes da tabela
        tk.Label(
            hdr_left,
            text="Observa\u00e7\u00e3o da venda",
            font=_get_font(13.5),
            fg="#212121",
            bg="#FFFFFF",
            bd=0,
        ).pack(side="left")

        # Botão X fechar — Canvas desenhado programaticamente (100% simétrico, sem PNG)
        _CV = 32          # tamanho do canvas em px
        _M  = 9           # margem interna (onde começa/termina o X)
        _W  = 2.2         # espessura do traço
        _C_NORMAL = "#9E9E9E"
        _C_HOVER  = "#212121"

        btn_x = tk.Canvas(
            header, width=_CV, height=_CV,
            bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2",
        )
        btn_x.pack(side="right", padx=(0, 14))

        def _draw_x(color):
            btn_x.delete("all")
            btn_x.create_line(
                _M, _M, _CV - _M, _CV - _M,
                fill=color, width=_W, capstyle="round",
            )
            btn_x.create_line(
                _CV - _M, _M, _M, _CV - _M,
                fill=color, width=_W, capstyle="round",
            )

        _draw_x(_C_NORMAL)
        btn_x.bind("<Enter>",    lambda _: _draw_x(_C_HOVER))
        btn_x.bind("<Leave>",    lambda _: _draw_x(_C_NORMAL))
        btn_x.bind("<Button-1>", lambda _: _close_popup(False))

        # Linha divisória 1px cinza (#E0E0E0) no fundo do cabeçalho
        tk.Frame(card, bg="#E0E0E0", height=1).pack(fill="x")

        # ── Rodapé (fixo na base para nunca ser empurrado) ───────────────────
        footer = tk.Frame(card, bg="#FFFFFF", height=FTR_H)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)

        # Divisor sutil 1px acima do rodapé
        tk.Frame(card, bg="#E0E0E0", height=1).pack(side="bottom", fill="x")

        # ── Corpo (fundo branco, ocupa o espaço restante) ─────────────────────
        body = tk.Frame(card, bg="#FFFFFF")
        body.pack(fill="both", expand=True)

        # Container do campo de observação
        BOX_PAD = 16
        box_wrap = tk.Frame(body, bg="#FFFFFF")
        box_wrap.pack(fill="both", expand=True, padx=BOX_PAD, pady=(16, 22))

        # Linha inferior um pouco mais grossa (3px) posicionada na base do container
        line_bottom = tk.Frame(box_wrap, bg="#757575", height=3)
        line_bottom.pack(side="bottom", fill="x")

        # Caixa cinza claro (#F0F0F0) fiel à foto de referência acima da linha
        box = tk.Frame(box_wrap, bg="#F0F0F0")
        box.pack(side="top", fill="both", expand=True)

        # Label "Observações"
        lbl_ph = tk.Label(
            box,
            text="Observa\u00e7\u00f5es",
            font=_get_font(9.5),
            fg="#757575",
            bg="#F0F0F0",
            bd=0,
            anchor="w",
        )
        lbl_ph.pack(fill="x", padx=16, pady=(16, 0))

        # Campo de texto (fundo #F0F0F0, sem bordas)
        txt = tk.Text(
            box,
            height=5,
            font=_get_font(10),
            fg="#212121",
            bg="#F0F0F0",
            bd=0,
            highlightthickness=0,
            relief="flat",
            wrap="word",
            insertbackground="#212121",
        )
        txt.pack(fill="both", expand=True, padx=16, pady=(4, 8))

        # Destaque ao focar no campo de texto
        def _on_txt_focus_in(_):
            line_bottom.configure(bg="#1976D2")
            lbl_ph.configure(fg="#1976D2")

        def _on_txt_focus_out(_):
            line_bottom.configure(bg="#757575")
            lbl_ph.configure(fg="#757575")

        txt.bind("<FocusIn>", _on_txt_focus_in)
        txt.bind("<FocusOut>", _on_txt_focus_out)

        # Preenche com observação já salva se houver
        saved = getattr(self, "_obs_venda", "")
        if saved:
            txt.insert("1.0", saved)

        # CANCELAR (ESC)
        btn_cancel = tk.Button(
            footer,
            text="CANCELAR  (ESC)",
            font=_get_font(10, "bold"),
            fg="#757575", bg="#FFFFFF",
            activebackground="#F5F5F5", activeforeground="#555555",
            relief="flat", bd=0, cursor="hand2",
            command=lambda: _close_popup(False),
        )
        btn_cancel.pack(side="left", fill="both", expand=True, ipady=8)
        btn_cancel.bind("<Enter>", lambda _: btn_cancel.configure(bg="#F5F5F5"))
        btn_cancel.bind("<Leave>", lambda _: btn_cancel.configure(bg="#FFFFFF"))

        tk.Frame(footer, bg="#E0E0E0", width=1).pack(side="left", fill="y")

        # CONFIRMAR (ENTER)
        btn_ok = tk.Button(
            footer,
            text="CONFIRMAR  (ENTER)",
            font=_get_font(11, "bold"),
            fg="#FFFFFF", bg="#4CAF50",
            activebackground="#43A047", activeforeground="#FFFFFF",
            relief="flat", bd=0, cursor="hand2",
            command=lambda: _close_popup(True),
        )
        btn_ok.pack(side="left", fill="both", expand=True, ipady=8)
        btn_ok.bind("<Enter>", lambda _: btn_ok.configure(bg="#43A047"))
        btn_ok.bind("<Leave>", lambda _: btn_ok.configure(bg="#4CAF50"))

        # Atalhos
        def _on_escape(e):
            _close_popup(False)
            return "break"

        def _on_enter(e):
            _close_popup(True)
            return "break"

        popup.bind("<Escape>", _on_escape)
        txt.bind("<Escape>",   _on_escape)
        popup.bind("<Return>", _on_enter)
        txt.bind("<Return>",   _on_enter)

        txt.focus_set()

    def _toggle_doc_mode(self):
        """Alterna entre CPF na nota e CNPJ na nota."""
        if hasattr(self, "_tip_doc_toggle"):
            self._tip_doc_toggle.hide()
        self._cpf_mode = not self._cpf_mode
        if self._cpf_mode:
            self._lbl_doc_toggle.configure(text="CNPJ ⇄")
            ph = "CPF na nota (F6)"
            if hasattr(self, "_tip_doc_toggle"):
                self._tip_doc_toggle.get_text = "Alternar para CNPJ (F7)"
        else:
            self._lbl_doc_toggle.configure(text="CPF ⇄")
            ph = "CNPJ na nota (F6)"
            if hasattr(self, "_tip_doc_toggle"):
                self._tip_doc_toggle.get_text = "Alternar para CPF (F7)"

        # Atualiza placeholder se o campo estiver vazio
        if self._doc_has_placeholder:
            self._entry_doc.delete(0, "end")
            self._entry_doc.insert(0, ph)
            self._entry_doc.configure(fg="#9E9E9E")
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

    def _on_pagamento(self):
        """Abre a tela de pagamento em tela cheia idêntica à referência ConnectPlug."""
        self._open_pagamento_view()

    def _open_pagamento_view(self):
        """Abre a tela completa de pagamento."""
        if not self.cart_items:
            messagebox.showinfo("Balcão", "O carrinho está vazio! Adicione produtos antes de finalizar.")
            return

        self._in_pagamento_view = True
        self._pagamentos_adicionados = []
        self._pagto_cents = 0
        self._active_forma = "Dinheiro"

        # Esconde as barras do balcão
        if hasattr(self, "_search_bar") and self._search_bar:
            self._search_bar.pack_forget()
        if hasattr(self, "_search_bar_divider") and self._search_bar_divider:
            self._search_bar_divider.pack_forget()
        if hasattr(self, "_body_container") and self._body_container:
            self._body_container.pack_forget()

        # Constrói ou re-empacota a tela de pagamento
        if not hasattr(self, "_pagamento_container") or self._pagamento_container is None:
            self._build_pagamento_view()
        else:
            self._pagamento_container.pack(fill="both", expand=True)

        self._update_pagto_ui()
        self.after(30, lambda: self._pagamento_container.focus_set() if hasattr(self, "_pagamento_container") and self._pagamento_container else None)

    def _close_pagamento_view(self):
        """Fecha a tela de pagamento e retorna ao balcão/carrinho."""
        self._in_pagamento_view = False
        if hasattr(self, "_pagamento_container") and self._pagamento_container:
            self._pagamento_container.pack_forget()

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

    def _build_pagamento_view(self):
        """Constrói o layout em 3 colunas da tela de pagamento com fontes e proporções ampliadas."""
        self._pagamento_container = tk.Frame(self, bg="#FFFFFF")
        self._pagamento_container.pack(fill="both", expand=True)

        # ── 1. Coluna Esquerda: Formas de Pagamento (sidebar vertical) ───────
        side_w = 270
        side_frame = tk.Frame(self._pagamento_container, bg="#FFFFFF", width=side_w)
        side_frame.pack(side="left", fill="y")
        side_frame.pack_propagate(False)

        # Borda direita 1px
        tk.Frame(self._pagamento_container, bg="#E0E0E0", width=1).pack(side="left", fill="y")

        self._pagto_formas = [
            "Dinheiro",
            "PIX",
            "Cartão de Crédito",
            "Cartão de Débito",
            "Boleto",
            "Venda a Prazo",
        ]
        self._pagto_tab_widgets = {}

        for f_nome in self._pagto_formas:
            tab = tk.Frame(side_frame, height=52, cursor="hand2")
            tab.pack(side="top", fill="x")
            tab.pack_propagate(False)

            lbl = tk.Label(
                tab, text=f_nome, font=_get_font(12, "bold"),
                anchor="w", bd=0, cursor="hand2"
            )
            lbl.pack(fill="both", expand=True, padx=22)

            div = tk.Frame(side_frame, bg="#E0E0E0", height=1)
            div.pack(side="top", fill="x")

            self._pagto_tab_widgets[f_nome] = (tab, lbl)

            def _select_forma(fn=f_nome):
                self._active_forma = fn
                self._update_pagto_tabs()

            tab.bind("<Button-1>", lambda _, fn=f_nome: _select_forma(fn))
            lbl.bind("<Button-1>", lambda _, fn=f_nome: _select_forma(fn))

            def _enter(_, fn=f_nome, t=tab, l=lbl):
                if fn != self._active_forma:
                    t.configure(bg="#F0F4F8")
                    l.configure(bg="#F0F4F8")

            def _leave(_, fn=f_nome, t=tab, l=lbl):
                if fn != self._active_forma:
                    t.configure(bg="#FFFFFF")
                    l.configure(bg="#FFFFFF")

            tab.bind("<Enter>", _enter)
            lbl.bind("<Enter>", _enter)
            tab.bind("<Leave>", _leave)
            lbl.bind("<Leave>", _leave)

        # ── 3. Coluna Direita: Resumo e Pagamentos Adicionados ─────────────────
        right_w = 480
        right_frame = tk.Frame(self._pagamento_container, bg="#FFFFFF", width=right_w)
        right_frame.pack(side="right", fill="y")
        right_frame.pack_propagate(False)

        # Borda esquerda 1px
        tk.Frame(self._pagamento_container, bg="#E0E0E0", width=1).pack(side="right", fill="y")

        # Botão FINALIZAR (F2) na base
        self._btn_finalizar = tk.Button(
            right_frame,
            text="FINALIZAR  (F2)",
            font=_get_font(13, "bold"),
            fg="#9E9E9E",
            bg="#E0E0E0",
            relief="flat",
            bd=0,
            cursor="arrow",
            command=self._pagto_finalizar,
        )
        self._btn_finalizar.pack(side="bottom", fill="x", ipady=4)
        tk.Frame(right_frame, bg="#E0E0E0", height=1).pack(side="bottom", fill="x")

        # Totais no painel inferior direito
        totais_box = tk.Frame(right_frame, bg="#FFFFFF")
        totais_box.pack(side="bottom", fill="x", padx=24, pady=(12, 16))

        self._lbl_pagto_totais = {}
        linhas_tot = [
            ("Produtos (1)", "produtos", False, 11, 12.5),
            ("Desconto",     "desconto", False, 11, 12.5),
            ("Total",        "total",    True,  14, 15.5),
            ("Recebido",     "recebido", False, 11, 12.5),
            ("A receber",    "areceber", False, 11, 12.5),
            ("Troco",        "troco",    True,  15, 16.5),
        ]
        for label_text, key, is_bold, f_size_lbl, f_size_val in linhas_tot:
            row = tk.Frame(totais_box, bg="#FFFFFF")
            row.pack(fill="x", pady=3)
            f_lbl = _get_font(f_size_lbl, "bold" if is_bold else "normal")
            f_val = _get_font(f_size_val, "bold")
            c_lbl = "#212121" if is_bold else "#616161"
            l_w = tk.Label(row, text=label_text, font=f_lbl, fg=c_lbl, bg="#FFFFFF", bd=0, anchor="w")
            l_w.pack(side="left")
            v_w = tk.Label(row, text="R$ 0,00", font=f_val, fg="#212121", bg="#FFFFFF", bd=0, anchor="e")
            v_w.pack(side="right")
            self._lbl_pagto_totais[key] = (l_w, v_w)

        tk.Frame(right_frame, bg="#E0E0E0", height=1).pack(side="bottom", fill="x")

        # Campo CPF na nota
        cpf_box = tk.Frame(right_frame, bg="#FFFFFF", height=44)
        cpf_box.pack(side="bottom", fill="x", padx=24, pady=3)
        cpf_box.pack_propagate(False)

        lbl_cnpj_toggle = tk.Label(
            cpf_box, text="CNPJ ⇄", font=_get_font(12, "bold"), fg="#F44336", bg="#FFFFFF", cursor="hand2", bd=0
        )
        lbl_cnpj_toggle.pack(side="right", padx=(4, 0))

        self._entry_pagto_cpf = tk.Entry(
            cpf_box, font=_get_font(11.5), fg="#9E9E9E", bg="#FFFFFF", relief="flat", bd=0
        )
        self._entry_pagto_cpf.insert(0, self.cpf_nota if self.cpf_nota else "CPF na nota (F6)")
        self._entry_pagto_cpf.pack(side="left", fill="both", expand=True)

        def _toggle_pagto_cpf_mode(_=None):
            cur = lbl_cnpj_toggle.cget("text")
            if "CNPJ" in cur:
                lbl_cnpj_toggle.configure(text="CPF ⇄")
                if not self.cpf_nota:
                    self._entry_pagto_cpf.delete(0, "end")
                    self._entry_pagto_cpf.insert(0, "CNPJ na nota (F6)")
            else:
                lbl_cnpj_toggle.configure(text="CNPJ ⇄")
                if not self.cpf_nota:
                    self._entry_pagto_cpf.delete(0, "end")
                    self._entry_pagto_cpf.insert(0, "CPF na nota (F6)")

        lbl_cnpj_toggle.bind("<Button-1>", _toggle_pagto_cpf_mode)

        def _on_cpf_focus_in(_=None):
            val = self._entry_pagto_cpf.get()
            if "na nota" in val:
                self._entry_pagto_cpf.delete(0, "end")
                self._entry_pagto_cpf.configure(fg="#212121")

        def _on_cpf_focus_out(_=None):
            val = self._entry_pagto_cpf.get().strip()
            if not val:
                self.cpf_nota = ""
                cur = lbl_cnpj_toggle.cget("text")
                ph = "CNPJ na nota (F6)" if "CPF" in cur else "CPF na nota (F6)"
                self._entry_pagto_cpf.delete(0, "end")
                self._entry_pagto_cpf.insert(0, ph)
                self._entry_pagto_cpf.configure(fg="#9E9E9E")
            else:
                self.cpf_nota = val

        self._entry_pagto_cpf.bind("<FocusIn>", _on_cpf_focus_in)
        self._entry_pagto_cpf.bind("<FocusOut>", _on_cpf_focus_out)

        tk.Frame(right_frame, bg="#E0E0E0", height=1).pack(side="bottom", fill="x")

        # Cabeçalho da tabela de pagamentos adicionados
        p_hdr = tk.Frame(right_frame, bg="#FFFFFF", height=38)
        p_hdr.pack(side="top", fill="x", padx=24)
        p_hdr.pack_propagate(False)
        tk.Label(p_hdr, text="FORMA DE PAGAMENTO", font=_get_font(10.5, "bold"), fg="#757575", bg="#FFFFFF", bd=0).pack(side="left")
        tk.Label(p_hdr, text="VALOR", font=_get_font(10.5, "bold"), fg="#757575", bg="#FFFFFF", bd=0).pack(side="right")
        tk.Frame(right_frame, bg="#E0E0E0", height=1).pack(side="top", fill="x")

        # Container para lista de pagamentos adicionados
        self._pagto_list_container = tk.Frame(right_frame, bg="#FFFFFF")
        self._pagto_list_container.pack(side="top", fill="both", expand=True)

        # ── 2. Coluna Central: Display e Teclado Numérico ─────────────────────
        center_col = tk.Frame(self._pagamento_container, bg="#FFFFFF")
        center_col.pack(side="left", fill="both", expand=True)

        # ── Dimensões do numpad ──────────────────────────────────────────────────
        BTN_W  = 94   # largura de cada botão
        BTN_H  = 62   # altura do botão (face)
        SHAD   = 3    # pixels de sombra no fundo
        GAP    = 6    # espaço entre botões
        COLS   = 4
        TOTAL_W = COLS * BTN_W + (COLS - 1) * GAP   # 4*94 + 3*6 = 394

        numpad_box = tk.Frame(center_col, bg="#FFFFFF", width=TOTAL_W)
        numpad_box.place(relx=0.5, rely=0.46, anchor="center")

        # ── Display do valor — card flutuante com sombra 360° (suave em todos os lados) ──
        CARD_H   = 50
        PAD_X    = 5
        PAD_TOP  = 2
        PAD_BOT  = 5
        CANVAS_W = TOTAL_W + 2 * PAD_X
        CANVAS_H = CARD_H + PAD_TOP + PAD_BOT

        self._img_disp_card_shadow = _create_floating_card_shadow_image(
            card_w=TOTAL_W, card_h=CARD_H, pad_x=PAD_X, pad_top=PAD_TOP, pad_bot=PAD_BOT
        )

        disp_canvas = tk.Canvas(
            numpad_box, bg="#FFFFFF",
            width=CANVAS_W, height=CANVAS_H,
            bd=0, highlightthickness=0
        )
        disp_canvas.pack(side="top")
        disp_canvas.create_image(0, 0, anchor="nw", image=self._img_disp_card_shadow)

        # Card branco sem bordas encaixado sobre a área central branca
        disp_card = tk.Frame(
            disp_canvas, bg="#FFFFFF",
            bd=0, highlightthickness=0
        )
        disp_canvas.create_window(PAD_X, PAD_TOP, anchor="nw", window=disp_card,
                                   width=TOTAL_W, height=CARD_H)

        # "R$" em âmbar (igual à referência)
        lbl_rs = tk.Label(
            disp_card, text="R$", font=_get_font(13), fg="#CD9221",
            bg="#FFFFFF", bd=0
        )
        lbl_rs.pack(side="left", padx=(14, 0))

        # Valor (0,00) em preto
        self._lbl_pagto_val = tk.Label(
            disp_card, text=" 0,00",
            font=_get_font(13), fg="#212121", bg="#FFFFFF", bd=0
        )
        self._lbl_pagto_val.pack(side="left")

        lbl_x_btn = tk.Label(
            disp_card, text="\u00d7", font=_get_font(14), fg="#757575",
            bg="#FFFFFF", bd=0, cursor="hand2"
        )
        lbl_x_btn.pack(side="right", padx=(0, 20))
        lbl_x_btn.bind("<Button-1>", lambda _: self._pagto_clear())

        # ── Teclado Numérico Grid 4x4 (com sombra de 3px no fundo) ──────────────
        grid_frame = tk.Frame(numpad_box, bg="#FFFFFF")
        grid_frame.pack(side="top", pady=(16, 0), padx=PAD_X)

        self._ico_backspace_orange = _draw_backspace_icon((28, 20))
        self._img_num_btn_shadow   = _create_btn_shadow_image(btn_w=BTN_W, btn_h=BTN_H, shad_h=SHAD, face_color="#9E9E9E", alpha=60)
        self._img_act_btn_shadow   = _create_btn_shadow_image(btn_w=BTN_W, btn_h=BTN_H, shad_h=SHAD, face_color="#FF5722", alpha=60)
        self._img_quick_btn_shadow = _create_btn_shadow_image(btn_w=BTN_W, btn_h=BTN_H, shad_h=SHAD, face_color="#FFFFFF", alpha=48)

        btn_defs = [
            ("1",    0, 0, "num"),
            ("2",    0, 1, "num"),
            ("3",    0, 2, "num"),
            ("+10",  0, 3, "quick"),
            ("4",    1, 0, "num"),
            ("5",    1, 1, "num"),
            ("6",    1, 2, "num"),
            ("+20",  1, 3, "quick"),
            ("7",    2, 0, "num"),
            ("8",    2, 1, "num"),
            ("9",    2, 2, "num"),
            ("+50",  2, 3, "quick"),
            ("back", 3, 0, "act"),
            ("0",    3, 1, "num"),
            ("C",    3, 2, "act"),
            ("+100", 3, 3, "quick"),
        ]

        for text, r, c, b_type in btn_defs:
            cell = tk.Canvas(
                grid_frame, bg="#FFFFFF",
                width=BTN_W, height=BTN_H + SHAD,
                bd=0, highlightthickness=0
            )
            cell.grid(row=r, column=c, padx=GAP//2, pady=GAP//2)

            if b_type == "num":
                cell.create_image(0, 0, anchor="nw", image=self._img_num_btn_shadow)
                d_val = int(text)
                b = tk.Button(
                    cell, text=text, font=_get_font(20), fg="#FFFFFF",
                    bg="#9E9E9E", activebackground="#8A8A8A", activeforeground="#FFFFFF",
                    relief="flat", bd=0, cursor="hand2",
                    command=lambda dv=d_val: self._pagto_digit(dv)
                )
                cell.create_window(1, 0, anchor="nw", window=b, width=BTN_W - 2, height=BTN_H)
                cell.bind("<Button-1>", lambda _, dv=d_val: self._pagto_digit(dv))

            elif b_type == "act":
                cell.create_image(0, 0, anchor="nw", image=self._img_act_btn_shadow)
                if text == "back":
                    b = tk.Button(
                        cell, image=self._ico_backspace_orange,
                        bg="#FF5722", activebackground="#E64A19",
                        relief="flat", bd=0, cursor="hand2",
                        command=self._pagto_backspace
                    )
                    cell.create_window(1, 0, anchor="nw", window=b, width=BTN_W - 2, height=BTN_H)
                    cell.bind("<Button-1>", lambda _: self._pagto_backspace())
                else:
                    b = tk.Button(
                        cell, text="C", font=_get_font(20, "bold"), fg="#FFFFFF",
                        bg="#FF5722", activebackground="#E64A19", activeforeground="#FFFFFF",
                        relief="flat", bd=0, cursor="hand2",
                        command=self._pagto_clear
                    )
                    cell.create_window(1, 0, anchor="nw", window=b, width=BTN_W - 2, height=BTN_H)
                    cell.bind("<Button-1>", lambda _: self._pagto_clear())

            elif b_type == "quick":
                cell.create_image(0, 0, anchor="nw", image=self._img_quick_btn_shadow)
                q_val = int(text.replace("+", ""))
                b = tk.Button(
                    cell, text=text, font=_get_font(17, "bold"), fg="#212121",
                    bg="#FFFFFF", activebackground="#F5F5F5", activeforeground="#212121",
                    relief="flat", bd=0, cursor="hand2",
                    command=lambda qv=q_val: self._pagto_add_quick(qv)
                )
                cell.create_window(1, 0, anchor="nw", window=b, width=BTN_W - 2, height=BTN_H)
                cell.bind("<Button-1>", lambda _, qv=q_val: self._pagto_add_quick(qv))

        # ── Botão RECEBER ─────────────────────────────────────────────────────────
        self._btn_receber = tk.Button(
            numpad_box,
            text="RECEBER",
            font=_get_font(11, "bold"),
            fg="#9E9E9E",
            bg="#E0E0E0",
            relief="flat",
            bd=0,
            cursor="arrow",
            command=self._pagto_receber,
        )
        self._btn_receber.pack(side="top", fill="x", pady=(12, 0), ipady=5, padx=PAD_X)

        # ── Link RECEBER VALOR TOTAL ──────────────────────────────────────────────
        self._lbl_rec_total = tk.Label(
            numpad_box,
            text="RECEBER VALOR TOTAL (R$ 0,00)  (INSERT)",
            font=_get_font(10.5, "bold"),
            fg="#2196F3",
            bg="#FFFFFF",
            bd=0,
            cursor="hand2",
        )
        self._lbl_rec_total.pack(side="top", pady=(10, 0))
        self._lbl_rec_total.bind("<Button-1>", lambda _: self._pagto_receber_total())

        self._pagamento_container.bind("<Key>", self._on_pagto_key)

    def _update_pagto_ui(self):
        """Atualiza a interface de pagamento com base no estado atual."""
        if not getattr(self, "_in_pagamento_view", False):
            return

        # 1. Valor digitado no display (só o número, "R$" é label separado)
        val_digitado = self._pagto_cents / 100.0
        val_str = f"{val_digitado:.2f}".replace(".", ",")
        if hasattr(self, "_lbl_pagto_val") and self._lbl_pagto_val.winfo_exists():
            self._lbl_pagto_val.configure(text=f" {val_str}")

        # 2. Tabs de formas
        self._update_pagto_tabs()

        # 3. Totais
        tot_bruto = sum(it["preco"] * it["quantidade"] for it in self.cart_items)
        tot_desc  = sum(it.get("desconto", 0.0) for it in self.cart_items)
        tot_liq   = max(0.0, tot_bruto - tot_desc)
        tot_rec   = sum(p["valor"] for p in self._pagamentos_adicionados)
        a_receber = max(0.0, tot_liq - tot_rec)
        troco     = max(0.0, tot_rec - tot_liq)

        # 4. Atualiza labels de resumo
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

        # 5. Link de receber total
        rec_tot_str = f"R$ {a_receber:.2f}".replace(".", ",")
        if hasattr(self, "_lbl_rec_total") and self._lbl_rec_total.winfo_exists():
            self._lbl_rec_total.configure(text=f"RECEBER VALOR TOTAL ({rec_tot_str})  (INSERT)")

        # 6. Botão RECEBER
        if hasattr(self, "_btn_receber") and self._btn_receber.winfo_exists():
            if self._pagto_cents > 0:
                self._btn_receber.configure(
                    bg="#4CAF50", fg="#FFFFFF", cursor="hand2", activebackground="#43A047"
                )
            else:
                self._btn_receber.configure(
                    bg="#E0E0E0", fg="#9E9E9E", cursor="arrow", activebackground="#E0E0E0"
                )

        # 7. Botão FINALIZAR
        if hasattr(self, "_btn_finalizar") and self._btn_finalizar.winfo_exists():
            self._btn_finalizar.configure(
                bg="#4CAF50", fg="#FFFFFF", cursor="hand2", activebackground="#43A047"
            )

        # 8. Lista de pagamentos adicionados
        self._refresh_pagto_list()

    def _update_pagto_tabs(self):
        """Atualiza a aba ativa de pagamento com as cores padrão da aplicação (#0B1B33)."""
        for fn, (tab, lbl) in getattr(self, "_pagto_tab_widgets", {}).items():
            if fn == self._active_forma:
                tab.configure(bg="#0B1B33")
                lbl.configure(bg="#0B1B33", fg="#FFFFFF")
            else:
                tab.configure(bg="#FFFFFF")
                lbl.configure(bg="#FFFFFF", fg="#0B1B33")

    def _refresh_pagto_list(self):
        """Redesenha os pagamentos adicionados ou mostra ícone de cartão vazio."""
        if not hasattr(self, "_pagto_list_container") or not self._pagto_list_container.winfo_exists():
            return

        for child in self._pagto_list_container.winfo_children():
            child.destroy()

        if not self._pagamentos_adicionados:
            box = tk.Frame(self._pagto_list_container, bg="#FFFFFF")
            box.place(relx=0.5, rely=0.38, anchor="center")

            if not hasattr(self, "_ico_card_empty") or self._ico_card_empty is None:
                self._ico_card_empty = _draw_card_empty_icon((60, 42))

            lbl_ico = tk.Label(box, image=self._ico_card_empty, bg="#FFFFFF", bd=0)
            lbl_ico.pack(anchor="center")
            lbl_ico._img = self._ico_card_empty

            tk.Label(
                box, text="Nenhum pagamento adicionado",
                font=_get_font(12.5), fg="#9E9E9E", bg="#FFFFFF", bd=0
            ).pack(anchor="center", pady=(10, 0))
            return

        for idx, pag in enumerate(self._pagamentos_adicionados):
            row = tk.Frame(self._pagto_list_container, bg="#FFFFFF", height=42)
            row.pack(fill="x")
            row.pack_propagate(False)

            btn_del = tk.Label(
                row, image=self._ico_minus, bg="#FFFFFF", bd=0, cursor="hand2"
            )
            btn_del.pack(side="left", padx=(20, 10))
            btn_del.bind("<Button-1>", lambda _, i=idx: self._pagto_remover(i))

            tk.Label(
                row, text=pag["forma"], font=_get_font(11.5, "bold"), fg="#212121", bg="#FFFFFF", bd=0, anchor="w"
            ).pack(side="left")

            v_str = f"R$ {pag['valor']:.2f}".replace(".", ",")
            tk.Label(
                row, text=v_str, font=_get_font(12, "bold"), fg="#212121", bg="#FFFFFF", bd=0, anchor="e"
            ).pack(side="right", padx=(0, 24))

            tk.Frame(row, bg="#E0E0E0", height=1).place(relx=0, rely=1.0, relwidth=1.0, anchor="sw")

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
        if val <= 0:
            return
        self._pagamentos_adicionados.append({
            "forma": self._active_forma,
            "valor": val
        })
        self._pagto_cents = 0
        self._update_pagto_ui()

    def _pagto_receber_total(self):
        tot_bruto = sum(it["preco"] * it["quantidade"] for it in self.cart_items)
        tot_desc  = sum(it.get("desconto", 0.0) for it in self.cart_items)
        tot_liq   = max(0.0, tot_bruto - tot_desc)
        tot_rec   = sum(p["valor"] for p in self._pagamentos_adicionados)
        a_receber = max(0.0, tot_liq - tot_rec)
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

    def _pagto_finalizar(self):
        if not self.cart_items:
            messagebox.showinfo("Balcão", "O carrinho está vazio! Adicione produtos antes de finalizar.")
            return

        tot_bruto = sum(it["preco"] * it["quantidade"] for it in self.cart_items)
        tot_desc  = sum(it.get("desconto", 0.0) for it in self.cart_items)
        tot_liq   = max(0.0, tot_bruto - tot_desc)
        tot_rec   = sum(p["valor"] for p in self._pagamentos_adicionados)
        a_receber = max(0.0, tot_liq - tot_rec)

        # Se ainda resta saldo a receber, quita automaticamente com a forma de pagamento ativa
        if a_receber > 0.001:
            self._pagamentos_adicionados.append({
                "forma": getattr(self, "_active_forma", "Dinheiro"),
                "valor": a_receber
            })
            tot_rec += a_receber
            a_receber = 0.0

        troco = max(0.0, tot_rec - tot_liq)

        sale_data = {
            "total_bruto": tot_bruto,
            "total_desconto": tot_desc,
            "total_liquido": tot_liq,
            "total_recebido": tot_rec,
            "troco": troco,
            "pagamentos": list(self._pagamentos_adicionados),
            "itens": list(self.cart_items),
            "cliente": self.cliente_nome,
            "vendedor": self.vendedor_nome,
            "cpf_nota": self.cpf_nota,
        }

        # Registra no banco de dados de últimas vendas
        try:
            add_venda(sale_data)
        except Exception as e:
            print(f"[caixa] Erro ao registrar venda em vendas_db: {e}")

        # Limpa o carrinho e reseta a tela de pagamento
        self.cart_items.clear()
        self.cpf_nota = ""
        self._pagamentos_adicionados.clear()
        self._pagto_cents = 0
        self._close_pagamento_view()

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
        k = event.keysym
        if k in ("Escape",):
            if event.state & 0x0001:
                self._close_pagamento_view()
                return "break"
            if self._pagto_cents > 0:
                self._pagto_clear()
            else:
                self._close_pagamento_view()
            return "break"

        if k in ("Return", "KP_Enter"):
            if self._pagto_cents > 0:
                self._pagto_receber()
            else:
                self._pagto_finalizar()
            return "break"

        if k in ("Insert",):
            self._pagto_receber_total()
            return "break"

        if k in ("F2",):
            self._pagto_finalizar()
            return "break"

        if k in ("F6",):
            if hasattr(self, "_entry_pagto_cpf") and self._entry_pagto_cpf.winfo_exists():
                self._entry_pagto_cpf.focus_set()
                self._entry_pagto_cpf.select_range(0, "end")
            return "break"

        if k in ("BackSpace",):
            self._pagto_backspace()
            return "break"

        if k in ("c", "C", "Delete", "KP_Delete"):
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
        if self._is_search_placeholder or self._entry_search.get().strip().lower() == "buscar":
            # Mantém _is_search_placeholder=True durante o delete() para o trace não disparar filtro/redraw
            self._is_search_placeholder = True
            self._entry_search.delete(0, "end")
            self._is_search_placeholder = False
            self._entry_search.configure(fg="#212121")

    def _on_search_focus_out(self, _=None):
        cur = self._entry_search.get().strip()
        if not cur or cur.lower() == "buscar":
            was_placeholder = self._is_search_placeholder
            self._is_search_placeholder = True
            if cur.lower() != "buscar":
                self._entry_search.delete(0, "end")
                self._entry_search.insert(0, "Buscar")
            self._entry_search.configure(fg="#94A3B8")
            if not was_placeholder:
                self._refresh_products_grid()

    def _on_search_escape(self, _=None):
        """Limpa a busca atual ao pressionar Escape e restaura a listagem de produtos."""
        self._is_search_placeholder = True
        self._entry_search.delete(0, "end")
        self._entry_search.insert(0, "Buscar")
        self._entry_search.configure(fg="#94A3B8")
        self._refresh_products_grid()
        try:
            self.focus_set()
        except Exception:
            pass
        return "break"

    def _on_search_enter(self):
        termo = "" if self._is_search_placeholder else self._search_var.get().strip()
        if termo and termo.lower() != "buscar":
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
        if termo and termo.lower() != "buscar":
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
        if self._is_barcode_placeholder or self._entry_barcode.get().strip().lower() in ("cód. de barras", "cod. de barras"):
            self._is_barcode_placeholder = False
            self._entry_barcode.delete(0, "end")
            self._entry_barcode.configure(fg="#212121")

    def _on_barcode_focus_out(self, _=None):
        cur = self._entry_barcode.get().strip().lower()
        if not cur or cur in ("cód. de barras", "cod. de barras"):
            self._is_barcode_placeholder = True
            self._entry_barcode.delete(0, "end")
            self._entry_barcode.insert(0, "Cód. de barras")
            self._entry_barcode.xview_moveto(0)
            self._entry_barcode.configure(fg="#94A3B8")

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

    def set_cliente(self, nome: str):
        """Atualiza dinamicamente o nome do cliente no sub-cabeçalho."""
        self.cliente_nome = (nome or "CONSUMIDOR FINAL - PADRÃO").upper()
        if hasattr(self, "lbl_cliente_nome"):
            self.lbl_cliente_nome.configure(text=self.cliente_nome)

    def set_vendedor(self, nome: str):
        """Atualiza dinamicamente o nome do vendedor no sub-cabeçalho."""
        self.vendedor_nome = (nome or "CONTA TESTE").upper()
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
