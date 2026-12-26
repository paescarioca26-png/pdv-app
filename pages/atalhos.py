"""
PDV - Ponto de Venda
Página: Configuração e Guia de Atalhos de Teclado
Design 100% fiel ao ConnectPlug / Caixa Bolo:
- Barra superior com:
  * Botão `< VOLTAR (SHIFT + ESC)` à esquerda
  * Campo de busca central com placeholder 'Buscar' e lupa azul
  * Botão `RESTAURAR PADRÃO (F2)` em azul à direita
- Lista categorizada com rolagem suave contendo todas as 12 seções de atalhos
- Cada linha possui:
  * Ícone de lápis de edição azul
  * Descrição da ação
  * Badges / keycaps visuais para as teclas (ex: [ Home ], [ Ctrl ] + [ F12 ])
  * Efeito hover com destaque de linha (#F2F4F7)
- Filtro em tempo real ao digitar no campo de busca
- Modal para editar/redefinir atalho ao clicar no lápis
"""

import os
import sys
import bisect
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from data.atalhos_db import (
    get_all_atalhos,
    save_shortcut,
    reset_to_defaults,
    register_listener,
)
from components.page_header import HEADER_STYLE, get_header_font, StandardBackButton
from pages.area_admin import _make_box_img, _hex_to_rgba
from pages.cadastro_produtos import _LayeredPopupShadow, _clip_popup_rounded


def _set_win32_owner(child_window, parent_window):
    """
    Define a janela pai como proprietária (owner) Win32 da janela filha.
    Garante que modais overrideredirect(True) apareçam sobre o PDV
    e nunca fiquem escondidos atrás da janela principal no Windows.
    """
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


ICONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons")


_RESOLVED_FONT_FAMILY = None
_KEYCAP_IMG_CACHE = {}


def _get_font(size, weight="normal"):
    """Retorna a fonte Roboto oficial do ConnectPlug / Material (com dimensionamento consistente em px)."""
    global _RESOLVED_FONT_FAMILY
    if isinstance(size, (int, float)) and size > 0:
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
    if weight == "semibold":
        if _RESOLVED_FONT_FAMILY == "Segoe UI":
            return ("Segoe UI Semibold", size)
        return (_RESOLVED_FONT_FAMILY, size, "bold")
    return (_RESOLVED_FONT_FAMILY, size, weight) if weight != "normal" else (_RESOLVED_FONT_FAMILY, size)


def _make_chevron_icon(size=(9, 14), color=(25, 118, 210, 255), master=None):
    """Desenha seta '<' nítida (supersampled 8x) para o botão Voltar."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = int(1.6 * scale)
    pts = [(int(w * 0.72), int(h * 0.16)), (int(w * 0.24), int(h * 0.50)), (int(w * 0.72), int(h * 0.84))]
    d.line(pts, fill=color, width=lw, joint="curve")
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_pencil_icon(size=(15, 15), color=(29, 99, 184, 255), master=None):
    """Desenha ícone de lápis outline nítido em alta definição (supersampled 8x)."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(1.15 * scale))
    # Contorno inclinado do lápis
    p1 = (int(w * 0.68), int(h * 0.14))
    p2 = (int(w * 0.86), int(h * 0.32))
    p3 = (int(w * 0.34), int(h * 0.84))
    p4 = (int(w * 0.16), int(h * 0.66))
    tip = (int(w * 0.10), int(h * 0.90))
    d.polygon([p1, p2, p3, tip, p4], outline=color, width=lw)
    d.line([p4, p3], fill=color, width=lw)
    d.line([(int(w * 0.58), int(h * 0.24)), (int(w * 0.76), int(h * 0.42))], fill=color, width=lw)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_keyboard_icon(size=(20, 14), color=(11, 27, 51, 255), master=None):
    """Desenha ícone vetorial de teclado nítido 8x para o cabeçalho de Alterar atalho."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(1.2 * scale))
    d.rounded_rectangle([1, 1, w - 2, h - 2], radius=int(2.4 * scale), outline=color, width=lw)
    dot_r = max(2, int(0.85 * scale))
    for rx in (0.20, 0.35, 0.50, 0.65, 0.80):
        cx = int(w * rx)
        cy = int(h * 0.36)
        d.ellipse([cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r], fill=color)
    # Fileira inferior + barra de espaço
    for rx in (0.20, 0.80):
        cx = int(w * rx)
        cy = int(h * 0.66)
        d.ellipse([cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r], fill=color)
    d.rounded_rectangle(
        [int(w * 0.30), int(h * 0.60), int(w * 0.70), int(h * 0.74)],
        radius=dot_r,
        fill=color,
    )
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_search_icon(size=(16, 16), color=(25, 118, 210, 255), master=None):
    """Desenha lupa vetorial em alta definição (supersampled 8x)."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = int(1.6 * scale)
    d.ellipse([int(w * 0.14), int(h * 0.14), int(w * 0.68), int(h * 0.68)], outline=color, width=lw)
    d.line([(int(w * 0.60), int(h * 0.60)), (int(w * 0.86), int(h * 0.86))], fill=color, width=lw)
    r_tip = int(0.8 * scale)
    tx, ty = int(w * 0.86), int(h * 0.86)
    d.ellipse([tx - r_tip, ty - r_tip, tx + r_tip, ty + r_tip], fill=color)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _get_keycap_bg(w: int, h: int, master=None):
    """Gera fundo creme arredondado 8x supersampled para badges de teclas."""
    key = (id(master.winfo_toplevel()) if master is not None else 0, w, h)
    cached = _KEYCAP_IMG_CACHE.get(key)
    if cached is not None:
        return cached
    scale = 8
    W, H = max(1, w) * scale, max(1, h) * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(
        [0, 0, W - 1, H - 1],
        radius=int(5.5 * scale),
        fill=(250, 248, 244, 255),
        outline=(214, 209, 198, 255),
        width=scale,
    )
    img = ImageTk.PhotoImage(im.resize((w, h), Image.Resampling.LANCZOS), master=master)
    _KEYCAP_IMG_CACHE[key] = img
    return img


class _CanvasScrollbar(tk.Canvas):
    """Barra de rolagem em Canvas nativo com cápsula anti-aliased (8x supersampling)."""

    _THUMB_COLORS = {
        "idle":   ((203, 213, 225, 255), "#CBD5E1"),
        "hover":  ((148, 163, 184, 255), "#94A3B8"),
        "active": ((100, 116, 139, 255), "#64748B"),
    }

    def __init__(self, parent, command=None, width: int = 16, bg: str = "#FFFFFF", wheel_target=None, **kw):
        super().__init__(parent, width=width, bg=bg, bd=0, highlightthickness=0, **kw)
        self._cmd = command
        self._sb_width = width
        self._wheel_target = wheel_target
        self._first = 0.0
        self._last = 1.0
        self._dragging = False
        self._drag_off = 0.0
        self._hovered = False
        self._thumb_y1 = 0.0
        self._thumb_y2 = 0.0
        self._pill_cache = {}
        self._track_item = None
        self._thumb_item = None

        self.bind("<Configure>", lambda _: self._draw())
        self.bind("<Enter>", lambda _: self._set_hover(True))
        self.bind("<Leave>", lambda _: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<MouseWheel>", self._on_wheel)

    def _on_wheel(self, event):
        if self._wheel_target is not None:
            step = -1 * (event.delta // 120) if event.delta else 0
            if step:
                self._wheel_target.yview_scroll(step * 2, "units")

    def _in_resize_border(self, event) -> bool:
        try:
            top = self.winfo_toplevel()
            if hasattr(top, "_get_resize_hit") and not getattr(top, "_is_maximized", False):
                rx = event.x_root - top.winfo_rootx()
                ry = event.y_root - top.winfo_rooty()
                return top._get_resize_hit(rx, ry) != 0
        except Exception:
            pass
        return False

    def _get_pill_img(self, pw: int, ph: int, rgba: tuple[int, int, int, int]):
        pw = max(4, int(pw))
        ph = max(pw, int(ph))
        key = (pw, ph, rgba)
        cached = self._pill_cache.get(key)
        if cached is not None:
            return cached
        if len(self._pill_cache) > 64:
            self._pill_cache.clear()
        scale = 8
        W, H = pw * scale, ph * scale
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=W // 2, fill=rgba)
        img = ImageTk.PhotoImage(im.resize((pw, ph), Image.Resampling.LANCZOS), master=self)
        self._pill_cache[key] = img
        return img

    def set(self, first, last):
        try:
            self._first = max(0.0, min(1.0, float(first)))
            self._last = max(0.0, min(1.0, float(last)))
        except Exception:
            return
        self._draw()

    def _set_hover(self, state: bool):
        if self._hovered != state:
            self._hovered = state
            self._draw()

    def _draw(self):
        self.delete("all")
        h = self.winfo_height()
        w = self.winfo_width() or self._sb_width
        if h <= 12 or self._last - self._first >= 0.999:
            self._thumb_y1 = 0.0
            self._thumb_y2 = float(h)
            return

        bar_w = 8
        pad_y = 6
        track_h = max(bar_w, h - 2 * pad_y)
        cx = (w - 2) // 2  # leve respiro à direita antes da borda da janela

        # Trilha sutil arredondada 8x supersampled
        track_img = self._get_pill_img(bar_w, track_h, (241, 245, 249, 255))
        self._track_item = self.create_image(cx, pad_y, image=track_img, anchor="n")

        span_px = max(32, int(round((self._last - self._first) * track_h)))
        span_px = min(track_h, span_px)
        max_top = max(0.0, track_h - span_px)
        denom = max(1e-6, 1.0 - (self._last - self._first))
        top_px = int(round(pad_y + (self._first / denom) * max_top))
        bot_px = top_px + span_px

        self._thumb_y1 = float(top_px)
        self._thumb_y2 = float(bot_px)

        state = "active" if self._dragging else ("hover" if self._hovered else "idle")
        rgba, _ = self._THUMB_COLORS[state]
        thumb_img = self._get_pill_img(bar_w, span_px, rgba)
        self._thumb_item = self.create_image(cx, top_px, image=thumb_img, anchor="n")

    def _on_press(self, event):
        if self._in_resize_border(event):
            return
        if self._last - self._first >= 0.999:
            return
        if self._thumb_y1 <= event.y <= self._thumb_y2:
            self._dragging = True
            self._drag_off = event.y - self._thumb_y1
            self._draw()
        else:
            self._move_to_y(event.y - (self._thumb_y2 - self._thumb_y1) / 2.0)

    def _on_drag(self, event):
        if self._dragging:
            self._move_to_y(event.y - self._drag_off)

    def _on_release(self, _=None):
        if self._dragging:
            self._dragging = False
            self._draw()

    def _move_to_y(self, top_px: float):
        if not callable(self._cmd):
            return
        h = self.winfo_height()
        pad_y = 6
        track_h = max(1, h - 2 * pad_y)
        span_frac = self._last - self._first
        span_px = max(32, span_frac * track_h)
        max_top = max(1.0, track_h - span_px)
        clamped = max(0.0, min(max_top, top_px - pad_y))
        new_first = (clamped / max_top) * max(0.0, 1.0 - span_frac)
        self._cmd("moveto", f"{new_first:.6f}")


# ─────────────────────────────────────────────────────────────────────────────
# Página Principal de Atalhos (Renderização Direta em Canvas Nativo)
# ─────────────────────────────────────────────────────────────────────────────

class AtalhosPage(ctk.CTkFrame):
    """
    Página oficial de atalhos no padrão creme (#F6F4ED):
    - Barra superior com Voltar e Campo de Busca
    - Botão pill 'Restaurar padrões' no cabeçalho da lista
    - Lista categorizada com badges de teclas arredondados e hover suave
    """

    PAGE_BG = "#F6F4ED"

    def __init__(self, parent, navigate_callback=None, **kw):
        super().__init__(parent, fg_color=self.PAGE_BG, corner_radius=0, **kw)
        self._nav = navigate_callback or (lambda _: None)
        self._data = get_all_atalhos()
        self._chevron_img = _make_chevron_icon((9, 14), master=self)
        self._pencil_img = _make_pencil_icon((15, 15), master=self)
        self._search_img = _make_search_icon((16, 16), master=self)
        self._kbd_img = _make_keyboard_icon((22, 15), master=self)

        self._build_top_bar()
        self._build_content_area()
        try:
            register_listener(self._on_shortcuts_changed)
        except Exception:
            pass

    def _build_top_bar(self):
        """Barra superior padrão (58px, #FFFFFF) com Voltar e Campo de Busca."""
        h_bg = HEADER_STYLE["bg"]
        top_bar = tk.Frame(self, bg=h_bg, height=HEADER_STYLE["height"])
        top_bar.pack(fill="x", side="top")
        top_bar.pack_propagate(False)

        # ── 1. Botão < VOLTAR (SHIFT + ESC) padrão ────────────────────────────
        self.btn_voltar = StandardBackButton(top_bar, command=self._on_back)
        self.btn_voltar.pack(side="left", fill="y")

        # ── 2. Campo de Busca Central ─────────────────────────────────────────
        search_wrap = tk.Frame(top_bar, bg=h_bg)
        search_wrap.pack(side="left", fill="both", expand=True, padx=18, pady=11)

        search_border = tk.Frame(search_wrap, bg=HEADER_STYLE["divider"], bd=0, height=36)
        search_border.pack(side="left", fill="x", expand=True)
        search_border.pack_propagate(False)

        search_inner = tk.Frame(search_border, bg="#FFFFFF", bd=0)
        search_inner.pack(fill="both", expand=True, padx=1, pady=1)

        self._search_var = tk.StringVar()
        self._entry = tk.Entry(
            search_inner,
            textvariable=self._search_var,
            font=get_header_font(10.5),
            fg="#94A3B8",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground="#1976D2",
        )
        self._entry.pack(side="left", fill="both", expand=True, padx=(12, 4), pady=4)
        self._entry.insert(0, "Buscar")
        self._is_placeholder = True

        self._entry.bind("<FocusIn>", self._on_focus_in)
        self._entry.bind("<FocusOut>", self._on_focus_out)
        self._search_var.trace_add("write", lambda *_: self._filter_shortcuts())

        lbl_lupa = tk.Label(search_inner, image=self._search_img, bg="#FFFFFF", bd=0)
        lbl_lupa.pack(side="right", padx=(4, 10))
        lbl_lupa._img = self._search_img

        # Linha divisória inferior padrão
        tk.Frame(self, bg=HEADER_STYLE["divider"], height=1).pack(fill="x", side="top")

    def _build_content_area(self):
        """Área scrollável em Canvas nativo sobre fundo #F6F4ED."""
        container = tk.Frame(self, bg=self.PAGE_BG)
        container.pack(fill="both", expand=True)

        self._canvas = tk.Canvas(container, bg=self.PAGE_BG, bd=0, highlightthickness=0, yscrollincrement=24)
        self._scrollbar = _CanvasScrollbar(
            container,
            command=self._canvas.yview,
            width=14,
            bg=self.PAGE_BG,
            wheel_target=self._canvas,
        )
        self._canvas.configure(yscrollcommand=self._scrollbar.set)

        self._canvas.pack(side="left", fill="both", expand=True)
        self._scrollbar.pack(side="right", fill="y", padx=(0, 2))

        self._drawn_w = 1000
        self._total_h = 0
        self._row_hits = []
        self._row_y1s = []
        self._sep_items = []
        self._cap_imgs = []
        self._hover_rect = None
        self._hover_idx = -1
        self._last_term = ""
        self._restore_hit = None
        self._restore_hov = False
        self._restore_imgs = None
        self._restore_btn_ids = None

        self._canvas.bind("<Configure>", lambda e: self._sync_canvas_width(e.width))
        self._canvas.bind("<Motion>", self._on_canvas_motion)
        self._canvas.bind("<Leave>", lambda _: (self._set_hover_idx(-1), self._set_restore_hover(False)))
        self._canvas.bind("<Button-1>", self._on_canvas_click)
        self._canvas.bind("<MouseWheel>", self._on_mousewheel)

        self._render_sections(self._data)

    def force_immediate_responsive_layout(self, w: int = None, h: int = None, fast_only: bool = False):
        """Ajusta instantaneamente a largura do Canvas durante redimensionamento da janela."""
        if w and w > 40:
            try:
                sb_w = self._scrollbar.winfo_width()
                if sb_w <= 1:
                    sb_w = 16
                self._sync_canvas_width(max(200, w - sb_w))
            except Exception:
                pass

    def _sync_canvas_width(self, new_w: int):
        if new_w <= 20 or new_w == self._drawn_w:
            return
        c = self._canvas
        dx = new_w - self._drawn_w
        self._drawn_w = new_w
        c.move("right_align", dx, 0)
        if self._restore_hit is not None:
            rx1, ry1, rx2, ry2 = self._restore_hit
            self._restore_hit = (rx1 + dx, ry1, rx2 + dx, ry2)
        for sep_id, y_sep in self._sep_items:
            c.coords(sep_id, 28, y_sep, new_w - 48, y_sep)
        if self._hover_rect is not None and 0 <= self._hover_idx < len(self._row_hits):
            y1, y2, _ = self._row_hits[self._hover_idx]
            c.coords(self._hover_rect, 20, y1, new_w - 42, y2)
        c.configure(scrollregion=(0, 0, new_w, self._total_h))

    def _hit_test_row(self, canvas_y: float) -> int:
        if not self._row_y1s:
            return -1
        idx = bisect.bisect_right(self._row_y1s, canvas_y) - 1
        if 0 <= idx < len(self._row_hits):
            y1, y2, _ = self._row_hits[idx]
            if y1 <= canvas_y < y2:
                return idx
        return -1

    def _set_restore_hover(self, hovered: bool):
        if hovered == self._restore_hov:
            return
        self._restore_hov = hovered
        if self._restore_btn_ids and self._restore_imgs:
            bg_id, _ = self._restore_btn_ids
            self._canvas.itemconfigure(bg_id, image=self._restore_imgs[1] if hovered else self._restore_imgs[0])
        if hovered:
            self._canvas.configure(cursor="hand2")
        elif self._hover_idx < 0:
            self._canvas.configure(cursor="")

    def _set_hover_idx(self, idx: int):
        if idx == self._hover_idx:
            return
        self._hover_idx = idx
        c = self._canvas
        if self._hover_rect is None:
            return
        if 0 <= idx < len(self._row_hits):
            y1, y2, _ = self._row_hits[idx]
            c.coords(self._hover_rect, 20, y1, self._drawn_w - 42, y2)
            c.itemconfigure(self._hover_rect, state="normal")
            c.configure(cursor="hand2")
        else:
            c.itemconfigure(self._hover_rect, state="hidden")
            if not self._restore_hov:
                c.configure(cursor="")

    def _on_canvas_motion(self, event):
        cx = self._canvas.canvasx(event.x)
        cy = self._canvas.canvasy(event.y)
        if self._restore_hit is not None:
            rx1, ry1, rx2, ry2 = self._restore_hit
            if rx1 <= cx <= rx2 and ry1 <= cy <= ry2:
                self._set_hover_idx(-1)
                self._set_restore_hover(True)
                return
        self._set_restore_hover(False)
        self._set_hover_idx(self._hit_test_row(cy))

    def _on_canvas_click(self, event):
        cx = self._canvas.canvasx(event.x)
        cy = self._canvas.canvasy(event.y)
        if self._restore_hit is not None:
            rx1, ry1, rx2, ry2 = self._restore_hit
            if rx1 <= cx <= rx2 and ry1 <= cy <= ry2:
                self._restaurar_padrao()
                return
        idx = self._hit_test_row(cy)
        if 0 <= idx < len(self._row_hits):
            self._open_edit_dialog(self._row_hits[idx][2])

    def _on_mousewheel(self, event):
        step = -1 * (event.delta // 120) if event.delta else 0
        if step:
            self._canvas.yview_scroll(step * 2, "units")

    def _render_sections(self, data_list):
        """Renderiza cada seção diretamente no Canvas nativo com estilo creme."""
        c = self._canvas
        prev_y = c.yview()[0] if self._total_h > 0 else 0.0
        c.delete("all")
        self._row_hits = []
        self._row_y1s = []
        self._sep_items = []
        self._cap_imgs = []
        self._hover_idx = -1
        self._restore_hit = None
        self._restore_hov = False
        self._restore_btn_ids = None

        termo = ""
        if not self._is_placeholder:
            termo = self._search_var.get().strip().lower()
        term_changed = (termo != self._last_term)
        self._last_term = termo

        cw = c.winfo_width()
        W = cw if cw > 20 else (self._drawn_w if self._drawn_w > 20 else 1000)
        self._drawn_w = W

        self._hover_rect = c.create_rectangle(20, 0, W - 42, 42, fill="#EFECE3", outline="", state="hidden")

        f_cat = _get_font(13.5, "bold")
        f_sub = _get_font(9.5)
        f_desc = _get_font(10.5, "semibold")
        f_key = _get_font(9.0, "semibold")
        key_font_obj = tkfont.Font(font=f_key)
        plus_w = key_font_obj.measure("+")

        # Gera imagens do botão pill "Restaurar padrões"
        RB_W, RB_H = 142, 36
        if self._restore_imgs is None:
            self._restore_imgs = (
                _make_box_img(RB_W, RB_H, 9, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#D6D1C6"), 1.0, master=c),
                _make_box_img(RB_W, RB_H, 9, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#B8B3A8"), 1.0, master=c),
            )

        y = 22
        row_h = 44
        drew_restore = False

        for cat in data_list:
            itens = cat["itens"]
            if termo:
                itens = [it for it in itens if termo in it["acao"].lower() or any(termo in t.lower() for t in it["teclas"])]
                if not itens:
                    continue

            c.create_text(28, y, text=cat["categoria"], font=f_cat, fill="#0F172A", anchor="nw")
            c.create_text(28, y + 25, text=cat["descricao"], font=f_sub, fill="#64748B", anchor="nw")

            if not drew_restore:
                drew_restore = True
                rx2 = W - 48
                rx1 = rx2 - RB_W
                ry1 = y + 3
                ry2 = ry1 + RB_H
                bg_id = c.create_image(rx1, ry1, image=self._restore_imgs[0], anchor="nw", tags=("right_align",))
                txt_id = c.create_text(
                    (rx1 + rx2) / 2.0, (ry1 + ry2) / 2.0,
                    text="Restaurar padrões",
                    font=_get_font(9.5, "bold"),
                    fill="#0F172A",
                    anchor="center",
                    tags=("right_align",),
                )
                self._restore_btn_ids = (bg_id, txt_id)
                self._restore_hit = (rx1, ry1, rx2, ry2)

            y += 50
            sep_id = c.create_line(28, y, W - 48, y, fill="#E2DDD3")
            self._sep_items.append((sep_id, y))
            y += 14

            for item in itens:
                y1 = y
                y2 = y + row_h
                cy = (y1 + y2) // 2

                c.create_image(44, cy, image=self._pencil_img, anchor="center")
                c.create_text(72, cy, text=item["acao"], font=f_desc, fill="#0F172A", anchor="w")

                rx = W - 48
                for tk_str in reversed(item.get("teclas", [])):
                    if tk_str == "+":
                        rx -= 4
                        c.create_text(rx, cy, text="+", font=f_key, fill="#64748B", anchor="e", tags=("right_align",))
                        rx -= (plus_w + 8)
                    else:
                        tw = key_font_obj.measure(tk_str)
                        kw_w = max(28, tw + 18)
                        cap_img = _get_keycap_bg(kw_w, 26, master=self)
                        self._cap_imgs.append(cap_img)
                        c.create_image(rx, cy, image=cap_img, anchor="e", tags=("right_align",))
                        c.create_text(
                            rx - kw_w / 2.0,
                            cy,
                            text=tk_str,
                            font=f_key,
                            fill="#0F172A",
                            anchor="center",
                            tags=("right_align",),
                        )
                        rx -= (kw_w + 6)

                self._row_y1s.append(y1)
                self._row_hits.append((y1, y2, item))
                y = y2

            y += 22

        self._total_h = y + 12
        c.configure(scrollregion=(0, 0, W, self._total_h))
        c.yview_moveto(0.0 if term_changed else prev_y)

    def _open_edit_dialog(self, item):
        """Abre diálogo modal creme arredondado para alterar o atalho."""
        if getattr(self, "_active_dialog", None) is not None:
            try:
                if self._active_dialog.winfo_exists():
                    if getattr(self, "_active_scrim", None) is not None and self._active_scrim.winfo_exists():
                        self._active_scrim.lift()
                    self._active_dialog.lift()
                    self._active_dialog.focus_force()
                    return
            except Exception:
                pass
            self._active_dialog = None
            self._active_scrim = None

        top = self.winfo_toplevel()
        top.update_idletasks()
        rx = top.winfo_rootx()
        ry = top.winfo_rooty()
        rw = top.winfo_width()
        rh = top.winfo_height()

        BG_CARD = "#FAF8F4"
        DIVIDER = "#E2DDD3"
        NAVY = "#0B1B33"
        GREEN = "#1B4332"
        GREEN_HOV = "#143527"
        CANCEL_HOV = "#EFECE3"
        TEXT_DARK = "#0F172A"
        W, H, RADIUS = 540, 260, 14

        scrim = tk.Toplevel(top)
        scrim.withdraw()
        scrim.overrideredirect(True)
        scrim.configure(bg="#000000")
        try:
            scrim.attributes("-alpha", 0.42)
        except Exception:
            pass
        scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
        _set_win32_owner(scrim, top)

        dialog = tk.Toplevel(top)
        dialog.withdraw()
        dialog.overrideredirect(True)
        dialog.configure(bg="#DDD8CE")
        _set_win32_owner(dialog, top)
        sh_mgr = _LayeredPopupShadow(dialog, top)

        self._active_dialog = dialog
        self._active_scrim = scrim
        self._active_shadow = sh_mgr
        closed = {"v": False}
        resize_bind = {"id": None}

        def _sync_geom(_=None):
            if closed["v"] or not dialog.winfo_exists():
                return
            try:
                top.update_idletasks()
                tx, ty = top.winfo_rootx(), top.winfo_rooty()
                tw, th = top.winfo_width(), top.winfo_height()
                px = tx + (tw - W) // 2
                py = ty + (th - H) // 2
                scrim.geometry(f"{tw}x{th}+{tx}+{ty}")
                dialog.geometry(f"{W}x{H}+{px}+{py}")
                sh_mgr.update(px, py, W, H, radius=RADIUS)
                scrim.lift(top)
                if sh_mgr._sh_win is not None and sh_mgr._sh_win.winfo_exists():
                    sh_mgr._sh_win.lift(scrim)
                    dialog.lift(sh_mgr._sh_win)
                else:
                    dialog.lift(scrim)
            except Exception:
                pass

        def _close_dialog(_=None):
            if closed["v"]:
                return
            closed["v"] = True
            self._active_dialog = None
            self._active_scrim = None
            self._active_shadow = None
            try:
                if resize_bind["id"]:
                    top.unbind("<Configure>", resize_bind["id"])
            except Exception:
                pass
            for fn in (sh_mgr.destroy, dialog.destroy, scrim.destroy):
                try:
                    fn()
                except Exception:
                    pass
            try:
                top.lift()
                top.focus_force()
                self.focus_set()
            except Exception:
                pass

        scrim.bind("<Button-1>", _close_dialog)

        inner = tk.Frame(dialog, bg=BG_CARD)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── HEADER (Fundo Creme, Ícone Teclado, Título 'Alterar atalho', Botão 'Fechar') ──
        hdr = tk.Frame(inner, bg=BG_CARD, height=62)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)

        lbl_kbd = tk.Label(hdr, image=self._kbd_img, bg=BG_CARD, bd=0)
        lbl_kbd.image = self._kbd_img
        lbl_kbd.pack(side="left", padx=(22, 12))

        tk.Label(
            hdr,
            text="Alterar atalho",
            font=_get_font(13.5, "bold"),
            fg=TEXT_DARK,
            bg=BG_CARD,
            bd=0,
        ).pack(side="left")

        close_cv = tk.Canvas(hdr, width=68, height=34, bg=BG_CARD, bd=0, highlightthickness=0, cursor="hand2")
        close_cv.pack(side="right", padx=20)
        c_norm = _make_box_img(68, 34, 9, _hex_to_rgba(BG_CARD), _hex_to_rgba("#D6D1C6"), 1.0, master=close_cv)
        c_hov = _make_box_img(68, 34, 9, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#B8B3A8"), 1.0, master=close_cv)
        close_cv._refs = (c_norm, c_hov)
        cbg_id = close_cv.create_image(0, 0, image=c_norm, anchor="nw")
        close_cv.create_text(34, 17, text="Fechar", font=_get_font(9.2, "bold"), fill=TEXT_DARK, anchor="center")
        close_cv.bind("<Enter>", lambda _e: close_cv.itemconfigure(cbg_id, image=c_hov))
        close_cv.bind("<Leave>", lambda _e: close_cv.itemconfigure(cbg_id, image=c_norm))
        close_cv.bind("<Button-1>", _close_dialog)

        tk.Frame(inner, bg=DIVIDER, height=1).pack(side="top", fill="x")

        # ── FOOTER: 50% CANCELAR | 50% CONFIRMAR ──
        footer = tk.Frame(inner, bg=BG_CARD, height=52)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        tk.Frame(inner, bg=DIVIDER, height=1).pack(side="bottom", fill="x")

        initial_keys = " + ".join([t.upper() for t in item.get("teclas", []) if t != "+"])
        captured_keys = {"value": initial_keys}

        def _salvar_shortcut(_=None):
            novo = captured_keys["value"].strip()
            if novo:
                tokens = [t.strip() for t in novo.split("+") if t.strip()]
                res = []
                for idx, tok in enumerate(tokens):
                    res.append(tok.capitalize() if len(tok) > 1 and not tok.startswith("F") else tok)
                    if idx < len(tokens) - 1:
                        res.append("+")
                item["teclas"] = res
                action_id = item.get("id")
                if action_id:
                    save_shortcut(action_id, res)
                else:
                    self._filter_shortcuts()
            _close_dialog()

        btn_cancel = tk.Label(
            footer, text="CANCELAR", font=_get_font(10.5, "bold"),
            fg=TEXT_DARK, bg=BG_CARD, bd=0, cursor="hand2",
        )
        btn_cancel.place(relx=0.0, rely=0.0, relwidth=0.5, relheight=1.0)
        btn_cancel.bind("<Button-1>", _close_dialog)
        btn_cancel.bind("<Enter>", lambda _: btn_cancel.configure(bg=CANCEL_HOV))
        btn_cancel.bind("<Leave>", lambda _: btn_cancel.configure(bg=BG_CARD))

        tk.Frame(footer, bg=DIVIDER, width=1).place(relx=0.5, rely=0.0, relheight=1.0)

        btn_ok = tk.Label(
            footer, text="CONFIRMAR", font=_get_font(10.5, "bold"),
            fg="#FFFFFF", bg=GREEN, bd=0, cursor="hand2",
        )
        btn_ok.place(relx=0.5, rely=0.0, relwidth=0.5, relheight=1.0)
        btn_ok.bind("<Button-1>", _salvar_shortcut)
        btn_ok.bind("<Enter>", lambda _: btn_ok.configure(bg=GREEN_HOV))
        btn_ok.bind("<Leave>", lambda _: btn_ok.configure(bg=GREEN))

        # ── CORPO DO MODAL ──
        body = tk.Frame(inner, bg=BG_CARD, padx=22, pady=16)
        body.pack(side="top", fill="both", expand=True)

        BOX_W = W - 46
        BOX_H = 68
        field_cv = tk.Canvas(body, width=BOX_W, height=BOX_H, bg=BG_CARD, bd=0, highlightthickness=0)
        field_cv.pack(fill="x")
        box_im = _make_box_img(BOX_W, BOX_H, 10, _hex_to_rgba("#FFFFFF"), _hex_to_rgba(NAVY), 1.4, master=field_cv)
        field_cv._box_im = box_im
        field_cv.create_image(0, 0, image=box_im, anchor="nw")
        field_cv.create_text(16, 20, text=item["acao"], font=_get_font(9.8, "bold"), fill=NAVY, anchor="w")
        keys_text_id = field_cv.create_text(
            16, 46, text=captured_keys["value"], font=_get_font(13.0, "bold"), fill=TEXT_DARK, anchor="w",
        )

        # Botão limpar (X) à direita da caixa branca
        clr_lbl = tk.Label(field_cv, text="\u2715", font=_get_font(13, "bold"), fg=NAVY, bg="#FFFFFF", bd=0, cursor="hand2")
        clr_lbl.place(x=BOX_W - 24, y=BOX_H // 2, anchor="center")

        def _clear_keys(_=None):
            captured_keys["value"] = ""
            field_cv.itemconfigure(keys_text_id, text="")

        clr_lbl.bind("<Button-1>", _clear_keys)
        clr_lbl.bind("<Enter>", lambda _: clr_lbl.configure(fg="#DC2626"))
        clr_lbl.bind("<Leave>", lambda _: clr_lbl.configure(fg=NAVY))

        tk.Label(
            body,
            text="Precione a combinação de teclas desejada",
            font=_get_font(9.8),
            fg="#475569",
            bg=BG_CARD,
            bd=0,
            anchor="w",
        ).pack(fill="x", pady=(8, 0))

        # ── CAPTURA DE TECLAS ──
        _modifiers = {"Control": False, "Alt": False, "Shift": False}

        def _format_key_name(k: str) -> str:
            if k.startswith("KP_") and len(k) == 4 and k[3].isdigit():
                return k[3]
            if k == "KP_Enter":
                return "ENTER"
            if k == "KP_Delete":
                return "DEL"
            key_map = {
                "Return": "ENTER",
                "Escape": "ESC",
                "BackSpace": "BACKSPACE",
                "Tab": "TAB",
                "Delete": "DEL",
                "Insert": "INSERT",
                "Home": "HOME",
                "End": "END",
                "Prior": "PAGE UP",
                "Next": "PAGE DOWN",
                "Up": "▲",
                "Down": "▼",
                "Left": "◀",
                "Right": "▶",
                "space": "ESPAÇO",
            }
            if k in key_map:
                return key_map[k]
            if k.startswith("F") and k[1:].isdigit():
                return k.upper()
            return k.upper()

        def _on_key(event):
            key = event.keysym
            if key in ("Control_L", "Control_R"):
                _modifiers["Control"] = True
                return
            if key in ("Alt_L", "Alt_R"):
                _modifiers["Alt"] = True
                return
            if key in ("Shift_L", "Shift_R"):
                _modifiers["Shift"] = True
                return

            ctrl = _modifiers["Control"] or bool(event.state & 0x0004)
            shift = _modifiers["Shift"] or bool(event.state & 0x0001)
            alt = _modifiers["Alt"] or (bool(event.state & 0x20000) if sys.platform == "win32" else (bool(event.state & 0x20000) or bool(event.state & 0x0008)))

            parts = []
            if ctrl:
                parts.append("CTRL")
            if alt:
                parts.append("ALT")
            if shift and key not in ("Shift_L", "Shift_R"):
                parts.append("SHIFT")

            formatted = _format_key_name(key)
            if formatted not in parts:
                parts.append(formatted)

            combo = " + ".join(parts)
            captured_keys["value"] = combo
            field_cv.itemconfigure(keys_text_id, text=combo)

        def _on_key_release(event):
            key = event.keysym
            if key in ("Control_L", "Control_R"):
                _modifiers["Control"] = False
            if key in ("Alt_L", "Alt_R"):
                _modifiers["Alt"] = False
            if key in ("Shift_L", "Shift_R"):
                _modifiers["Shift"] = False

        for w in (dialog, inner, body, field_cv):
            w.bind("<KeyPress>", _on_key)
            w.bind("<KeyRelease>", _on_key_release)

        resize_bind["id"] = top.bind("<Configure>", _sync_geom, add="+")
        dialog.update_idletasks()
        _clip_popup_rounded(dialog, W, H, radius=RADIUS)
        _sync_geom()
        scrim.deiconify()
        dialog.deiconify()
        _sync_geom()
        dialog.focus_force()

    def close_active_dialog(self) -> bool:
        """Fecha o diálogo se estiver aberto. Retorna True se fechou."""
        if getattr(self, "_active_dialog", None) is not None:
            try:
                if getattr(self, "_active_shadow", None) is not None:
                    self._active_shadow.destroy()
            except Exception:
                pass
            try:
                self._active_dialog.destroy()
            except Exception:
                pass
            try:
                if getattr(self, "_active_scrim", None) is not None:
                    self._active_scrim.destroy()
            except Exception:
                pass
            self._active_dialog = None
            self._active_scrim = None
            self._active_shadow = None
            return True
        return False

    def close_active_popups(self) -> bool:
        """Alias para compatibilidade com navegação global."""
        return self.close_active_dialog()


    def _restaurar_padrao(self):
        """Restaura todos os atalhos para os valores originais de fábrica."""
        reset_to_defaults()
        self._data = get_all_atalhos()
        self._filter_shortcuts()
        top = self.winfo_toplevel()
        if hasattr(top, "show_toast"):
            top.show_toast("Todos os atalhos foram restaurados para o padrão!")
        else:
            messagebox.showinfo("Atalhos", "Todos os atalhos foram restaurados para o padrão do sistema!")

    def _on_shortcuts_changed(self):
        self._data = get_all_atalhos()
        self._filter_shortcuts()

    def _on_focus_in(self, _=None):
        if self._is_placeholder:
            self._entry.delete(0, "end")
            self._entry.configure(fg="#212121")
            self._is_placeholder = False

    def _on_focus_out(self, _=None):
        if not self._entry.get().strip():
            self._entry.insert(0, "Buscar")
            self._entry.configure(fg="#94A3B8")
            self._is_placeholder = True

    def _filter_shortcuts(self):
        self._render_sections(self._data)

    def set_return_to(self, page_id: str):
        self._return_to = page_id or "home"

    def _on_back(self):
        """Retorna para a tela anterior (balcão ou home)."""
        try:
            self.focus_set()
        except Exception:
            pass
        target = getattr(self, "_return_to", "home") or "home"
        self._nav(target)

    def handle_key(self, combo: str, keysym: str, event=None) -> str:
        from data.atalhos_db import get_shortcut_keys, normalize_key_combo
        if combo in ("CTRL+F",) or combo == normalize_key_combo(get_shortcut_keys("atalhos_buscar")):
            if hasattr(self, "_entry") and self._entry.winfo_exists():
                self._entry.focus_set()
                self._entry.select_range(0, "end")
            return "break"
        if combo == "F2" or combo == normalize_key_combo(get_shortcut_keys("atalhos_restaurar")):
            self._restaurar_padrao()
            return "break"
        return ""
