"""
PDV - Ponto de Venda
Componente: Popup / Modal de Seleção de Vendedor
Visual limpo e moderno:
- Cabeçalho claro com ícone de pessoa + "Vendedor" + botão pill "Fechar"
- Corpo bege suave (#F6F4ED) com busca arredondada e lupa outline
- Lista de vendedores com ícone de pessoa e hover suave com pequeno salto (-2px)
- Ícone de filtro centralizado na base do card
- Sombra externa transparente real + scrim semi-transparente
"""

import os
import tkinter as tk
from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from components.clientes_popup import _make_search_outline_img
from data.vendedores_db import get_all_vendedores
from pages.area_admin import _ThinScrollbar, _get_font, _hex_to_rgba, _make_box_img
from components.ui_primitives import create_modal_scrim, present_rounded_popup, scroll_canvas_wheel
from pages.cadastro_produtos import _LayeredPopupShadow, _clip_popup_rounded, _set_win32_owner

_HDR_BG = "#FAF8F4"
_BODY_BG = "#F6F4ED"
_TILE_BG = "#FAF8F4"
_TILE_BD = "#DDD8CE"
_DIVIDER = "#E3E0D7"
_BRAND = COLORS.get("primary", "#0B1B33")
_TEXT_DARK = "#0F172A"
_TEXT_MUTED = "#64748B"


def _make_person_pil(size: int = 18, color_hex: str = "#64748B") -> Image.Image:
    """Ícone de pessoa sólido 4x LANCZOS."""
    sc = 4
    S = int(size) * sc
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = _hex_to_rgba(color_hex)
    d.ellipse([S * 0.30, S * 0.14, S * 0.70, S * 0.54], fill=col)
    d.pieslice([S * 0.14, S * 0.56, S * 0.86, S * 1.12], 180, 360, fill=col)
    return im.resize((int(size), int(size)), Image.Resampling.LANCZOS)


def _make_filter_bars_pil(w: int = 16, h: int = 12, color_hex: str = "#64748B") -> Image.Image:
    """Ícone de filtro com 3 barras decrescentes 4x LANCZOS."""
    sc = 4
    W, H = w * sc, h * sc
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = _hex_to_rgba(color_hex)
    bh = max(2, int(round(1.7 * sc)))
    r = bh // 2
    d.rounded_rectangle([0, 1 * sc, W - 1, 1 * sc + bh], radius=r, fill=col)
    d.rounded_rectangle([3 * sc, 5 * sc, W - 1 - 3 * sc, 5 * sc + bh], radius=r, fill=col)
    d.rounded_rectangle([5.8 * sc, 9 * sc, W - 1 - 5.8 * sc, 9 * sc + bh], radius=r, fill=col)
    return im.resize((w, h), Image.Resampling.LANCZOS)


def _bring_to_foreground(window):
    """Garante janela ativa sem forçar recomposição -topmost duplicada no DWM."""
    try:
        window.lift()
    except Exception:
        pass


class VendedorItemWidget(tk.Canvas):
    """Linha de vendedor em Canvas único com ícone de pessoa e hover com pequeno salto."""

    _HEIGHT = 44

    def __init__(self, parent, vendedor: dict, person_img, on_select=None, **kw):
        super().__init__(parent, height=self._HEIGHT, bg=_BODY_BG, bd=0, highlightthickness=0, cursor="hand2")
        self.vendedor = dict(vendedor or {})
        self._on_select = on_select
        self._row_hovered = False
        self._cur_dy = 0
        self._target_dy = 0
        self._anim_job = None
        self._last_w = 0
        hover_cache = getattr(parent, "_v_row_hover_cache", None)
        if hover_cache is None:
            hover_cache = {}
            parent._v_row_hover_cache = hover_cache
        self._hover_card_cache = hover_cache
        self._ico_ref = person_img

        cy = self._HEIGHT // 2 + 1
        self._bg_card_id = self.create_image(14, 3, anchor="nw", state="hidden", tags=("row_lift",))
        self.create_image(40, cy, image=person_img, anchor="center", tags=("row_lift",))
        self._name_id = self.create_text(
            62, cy, text=str(self.vendedor.get("nome") or ""),
            font=_get_font(9.8), fill=_TEXT_DARK, anchor="w", tags=("row_lift",),
        )

        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", lambda _e: self._set_hovered(True))
        self.bind("<Motion>", lambda _e: self._set_hovered(True))
        self.bind("<Leave>", lambda _e: self._set_hovered(False))
        self.bind("<Button-1>", self._handle_click)
        self.bind("<Destroy>", lambda _e: self._cancel_anim())

    def _cancel_anim(self):
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None

    def _on_configure(self, event):
        w = int(event.width or self.winfo_width() or 0)
        if w < 100 or w == self._last_w:
            return
        self._last_w = w
        if self._row_hovered:
            self._apply_hover_card(w)

    def _apply_hover_card(self, w: int):
        im = self._hover_card_cache.get(w)
        if im is None:
            if len(self._hover_card_cache) > 6:
                self._hover_card_cache.clear()
            im = _make_box_img(
                max(40, w - 28), self._HEIGHT - 4, 10,
                _hex_to_rgba("#ECE9E0"), _hex_to_rgba("#E3DFD4"), 1.0, master=self,
            )
            self._hover_card_cache[w] = im
        self.itemconfigure(self._bg_card_id, image=im, state="normal")

    def _step_jump(self):
        self._cancel_anim()
        if not self.winfo_exists():
            return
        diff = self._target_dy - self._cur_dy
        if diff == 0:
            return
        step = -1 if diff < 0 else 1
        self.move("row_lift", 0, step)
        self._cur_dy += step
        if self._cur_dy != self._target_dy:
            self._anim_job = self.after(14, self._step_jump)

    def _set_hovered(self, hovered: bool):
        if self._row_hovered == hovered:
            return
        self._cancel_anim()
        self._row_hovered = hovered
        new_dy = -1 if hovered else 0
        diff = new_dy - self._cur_dy
        self._cur_dy = new_dy
        self._target_dy = new_dy
        if diff:
            self.move("row_lift", 0, diff)
        w = int(self.winfo_width() or self._last_w or 0)
        if hovered and w >= 100:
            self._apply_hover_card(w)
        else:
            self.itemconfigure(self._bg_card_id, state="hidden")

    def _handle_click(self, _=None):
        if self._on_select:
            self._on_select(self.vendedor)


class VendedoresPopup:
    """Modal moderno de seleção e busca de Vendedores."""

    WIDTH = 740
    HEIGHT = 356

    def __init__(self, parent, on_select=None, on_close=None):
        self._parent = parent
        self._on_select = on_select
        self._on_close = on_close
        self._all_vendedores = [
            v for v in get_all_vendedores(force_reload=True)
            if isinstance(v, dict) and v.get("nome") and v.get("ativo", True) is not False
        ]
        self._items_widgets: list[VendedorItemWidget] = []
        self._filtered_vendedores = []
        self._is_closed = False
        self._search_focused = False
        self._search_box_cache = {}
        self._is_placeholder = True

        _bring_to_foreground(self._parent)

        self._parent.update_idletasks()
        prx = self._parent.winfo_rootx()
        pry = self._parent.winfo_rooty()
        prw = self._parent.winfo_width()
        prh = self._parent.winfo_height()

        # 1. Scrim escuro semi-transparente (retirado antes de montar)
        self._scrim = create_modal_scrim(self._parent, alpha=0.40, bg="#000000")
        self._scrim.bind("<Button-1>", lambda _e: self.close())

        # 2. Janela arredondada com sombra externa real
        self.top = tk.Toplevel(self._parent)
        self.top.withdraw()
        self.top.overrideredirect(True)
        self.top.configure(bg=_BODY_BG)
        rx = prx + (prw - self.WIDTH) // 2
        ry = pry + (prh - self.HEIGHT) // 2
        self.top.geometry(f"{self.WIDTH}x{self.HEIGHT}+{rx}+{ry}")
        _set_win32_owner(self.top, self._parent)

        self._sh_mgr = _LayeredPopupShadow(self.top, self._parent)
        self._build_ui()

        present_rounded_popup(
            self.top, self._parent, rx, ry, self.WIDTH, self.HEIGHT,
            radius=16, scrim=self._scrim, shadow=self._sh_mgr, focus_pop=True,
        )

        def _on_parent_focus(_e=None):
            if getattr(self, "_is_closed", False):
                return
            try:
                self._scrim.lift(self._parent)
                if self._sh_mgr._sh_win is not None and self._sh_mgr._sh_win.winfo_exists():
                    self._sh_mgr._sh_win.lift(self._scrim)
                    self.top.lift(self._sh_mgr._sh_win)
                else:
                    self.top.lift(self._scrim)
            except Exception:
                pass

        self._focus_bind_id = self._parent.bind("<FocusIn>", _on_parent_focus, add="+")
        self.top.bind("<Escape>", lambda _: self.close())
        self.top.bind("<Return>", lambda _: self._select_top_item())

    def _update_scrim_geometry(self):
        self._parent.update_idletasks()
        rx = self._parent.winfo_rootx()
        ry = self._parent.winfo_rooty()
        rw = self._parent.winfo_width()
        rh = self._parent.winfo_height()
        self._scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")

    def _compute_center_pos(self) -> tuple[int, int]:
        self._parent.update_idletasks()
        rx = self._parent.winfo_rootx()
        ry = self._parent.winfo_rooty()
        rw = self._parent.winfo_width()
        rh = self._parent.winfo_height()
        return rx + (rw - self.WIDTH) // 2, ry + (rh - self.HEIGHT) // 2

    def _build_ui(self):
        shell = tk.Frame(self.top, bg=_DIVIDER, bd=0)
        shell.pack(fill="both", expand=True)

        inner = tk.Frame(shell, bg=_BODY_BG, bd=0)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── 1. Cabeçalho ──────────────────────────────────────────────────────
        header = tk.Frame(inner, bg=_HDR_BG, height=62)
        header.pack(fill="x")
        header.pack_propagate(False)

        self._ico_person_hdr = ImageTk.PhotoImage(_make_person_pil(18, "#64748B"), master=header)
        self._ico_person_row = ImageTk.PhotoImage(_make_person_pil(17, "#64748B"), master=self.top)
        self._ico_filter = ImageTk.PhotoImage(_make_filter_bars_pil(16, 12, "#64748B"), master=self.top)

        tk.Label(header, image=self._ico_person_hdr, bg=_HDR_BG, bd=0).pack(side="left", padx=(22, 10))
        tk.Label(
            header, text="Vendedor", font=_get_font(13, "semibold"),
            fg=_TEXT_DARK, bg=_HDR_BG, bd=0,
        ).pack(side="left")

        close_cv = tk.Canvas(header, width=68, height=34, bg=_HDR_BG, bd=0, highlightthickness=0, cursor="hand2")
        close_cv.pack(side="right", padx=20)
        close_norm = _make_box_img(68, 34, 9, _hex_to_rgba(_TILE_BG), _hex_to_rgba(_TILE_BD), 1.0, master=close_cv)
        close_hov = _make_box_img(68, 34, 9, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#B8B3A8"), 1.0, master=close_cv)
        self._close_refs = (close_norm, close_hov)
        cbg_id = close_cv.create_image(0, 0, image=close_norm, anchor="nw")
        close_cv.create_text(34, 17, text="Fechar", font=_get_font(9, "bold"), fill=_TEXT_DARK, anchor="center")
        close_cv.bind("<Enter>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_hov))
        close_cv.bind("<Leave>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_norm))
        close_cv.bind("<Button-1>", lambda _e: self.close())

        tk.Frame(inner, bg=_DIVIDER, height=1).pack(fill="x")

        # ── 2. Campo de Busca ─────────────────────────────────────────────────
        search_wrap = tk.Frame(inner, bg=_BODY_BG)
        search_wrap.pack(fill="x", padx=20, pady=(16, 12))

        self._search_cv = tk.Canvas(search_wrap, height=44, bg=_BODY_BG, bd=0, highlightthickness=0)
        self._search_cv.pack(fill="x")
        self._search_cv.bind("<Configure>", lambda _e: self._draw_search_box())
        self._search_cv.bind("<Button-1>", lambda _e: self._entry.focus_set())

        self._ico_search = _make_search_outline_img(16, _TEXT_DARK, master=self._search_cv)
        self._search_cv.create_image(22, 22, image=self._ico_search, anchor="center", tags=("ico",))

        self._search_var = tk.StringVar()
        self._entry = tk.Entry(
            self._search_cv,
            textvariable=self._search_var,
            font=_get_font(10),
            fg="#7C8492",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_BRAND,
            insertwidth=2,
        )
        self._entry.place(x=40, y=11, relwidth=1.0, width=-56, height=22)
        self._entry.insert(0, "Buscar")
        self._is_placeholder = True

        self._entry.bind("<FocusIn>", self._on_search_focus_in)
        self._entry.bind("<FocusOut>", self._on_search_focus_out)
        self._search_var.trace_add("write", lambda *_: self._filter_vendedores())

        # ── 3. Ícone de filtro fixo na base (empacotado antes da lista) ───────
        foot_filter = tk.Frame(inner, bg=_BODY_BG, height=28)
        foot_filter.pack(fill="x", side="bottom")
        foot_filter.pack_propagate(False)
        tk.Label(foot_filter, image=self._ico_filter, bg=_BODY_BG, bd=0).place(relx=0.5, rely=0.5, anchor="center")

        # ── 4. Lista rolável de Vendedores ────────────────────────────────────
        list_container = tk.Frame(inner, bg=_BODY_BG)
        list_container.pack(fill="both", expand=True)

        self._sb = _ThinScrollbar(list_container, bg=_BODY_BG, width=8)
        self._sb.pack(side="right", fill="y", padx=(0, 4), pady=2)

        self._canvas = tk.Canvas(list_container, bg=_BODY_BG, bd=0, highlightthickness=0)
        self._canvas.pack(side="left", fill="both", expand=True)
        self._canvas.configure(yscrollcommand=self._sb.set)
        self._sb._cmd = self._canvas.yview

        self._list_frame = tk.Frame(self._canvas, bg=_BODY_BG)
        self._canvas_win = self._canvas.create_window((0, 0), window=self._list_frame, anchor="nw")

        self._list_frame.bind("<Configure>", lambda _: self._canvas.configure(scrollregion=self._canvas.bbox("all")))
        self._canvas.bind("<Configure>", lambda e: self._canvas.itemconfig(self._canvas_win, width=e.width))
        self._canvas.bind("<MouseWheel>", self._on_wheel)

        self._render_list(self._all_vendedores)

    def _draw_search_box(self):
        cw = int(self._search_cv.winfo_width() or 680)
        if cw < 32:
            cw = 680
        b_col = _BRAND if self._search_focused else "#475569"
        b_px = 1.4 if self._search_focused else 1.15
        key = (cw, b_col)
        im = self._search_box_cache.get(key)
        if im is None:
            if len(self._search_box_cache) > 8:
                self._search_box_cache.clear()
            im = _make_box_img(cw, 44, 10, (255, 255, 255, 255), _hex_to_rgba(b_col), b_px, master=self._search_cv)
            self._search_box_cache[key] = im
        self._search_cv.delete("box")
        self._search_cv.create_image(0, 0, image=im, anchor="nw", tags=("box",))
        self._search_cv.tag_lower("box")
        self._search_cv.tag_raise("ico")

    def _on_wheel(self, event):
        scroll_canvas_wheel(self._canvas, event, step_scale=0.45, sync_idle=False)

    def _on_search_focus_in(self, _=None):
        self._search_focused = True
        if self._is_placeholder:
            self._entry.delete(0, "end")
            self._entry.configure(fg=_TEXT_DARK)
            self._is_placeholder = False
        self._draw_search_box()

    def _on_search_focus_out(self, _=None):
        self._search_focused = False
        if not self._entry.get().strip():
            self._entry.insert(0, "Buscar")
            self._entry.configure(fg="#7C8492")
            self._is_placeholder = True
        self._draw_search_box()

    def _filter_vendedores(self):
        termo = "" if self._is_placeholder else self._search_var.get().strip().lower()
        if termo:
            filtrados = [v for v in self._all_vendedores if termo in str(v.get("nome", "")).lower()]
        else:
            filtrados = self._all_vendedores
        self._render_list(filtrados)

    def _render_list(self, vendedores):
        for child in self._list_frame.winfo_children():
            child.destroy()
        self._items_widgets.clear()
        self._filtered_vendedores = vendedores

        if not vendedores:
            tk.Label(
                self._list_frame, text="Nenhum vendedor encontrado.",
                font=_get_font(9.8), fg=_TEXT_MUTED, bg=_BODY_BG, pady=24,
            ).pack(fill="x")
            return

        for vend in vendedores:
            item = VendedorItemWidget(
                self._list_frame,
                vendedor=vend,
                person_img=self._ico_person_row,
                on_select=self._handle_select,
            )
            item.pack(fill="x", pady=1)
            item.bind("<MouseWheel>", self._on_wheel, add="+")
            self._items_widgets.append(item)

        self._canvas.yview_moveto(0.0)

    def _select_top_item(self):
        if self._filtered_vendedores:
            self._handle_select(self._filtered_vendedores[0])

    def _handle_select(self, vendedor):
        self.close()
        if self._on_select:
            self._on_select(vendedor)

    def close(self):
        if getattr(self, "_is_closed", False):
            return
        self._is_closed = True
        try:
            if getattr(self, "_focus_bind_id", None):
                self._parent.unbind("<FocusIn>", self._focus_bind_id)
                self._focus_bind_id = None
        except Exception:
            pass
        if getattr(self, "_sh_mgr", None) is not None:
            try:
                self._sh_mgr.destroy()
            except Exception:
                pass
        try:
            self.top.destroy()
        except Exception:
            pass
        try:
            if getattr(self, "_scrim", None):
                self._scrim.destroy()
        except Exception:
            pass
        self._scrim = None
        try:
            self._parent.lift()
            self._parent.focus_force()
            self._parent.focus_set()
        except Exception:
            pass
        if self._on_close:
            self._on_close()
