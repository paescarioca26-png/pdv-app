"""
PDV - Ponto de Venda
Tela: Cadastro de Produtos
- Lista 'Produtos Cadastrados' com card branco flutuante sem bordas e tabela Canvas
- Formulário completo 'Cadastro de Produto' (Novo / Editar):
  1. Dados do Produto e Preços por Categoria (Balcão + Categorias de Clientes + Margem)
  2. Produção, Rendimento, Insumos e Custos (Insumos + Custo do Lote / Unitário + Margem)
"""

import ctypes
from ctypes import wintypes
import math
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox
import unicodedata
from PIL import Image, ImageDraw, ImageFilter, ImageTk

from config import COLORS
from components.ui_primitives import (
    ViewportScroller,
    _LayeredPopupShadow,
    _clip_popup_rounded,
    draw_h3slice_box,
    freeze_redraw,
    present_rounded_popup,
    scroll_canvas_wheel,
    thaw_redraw,
)
from data.produtos_db import (
    CRT4_CFOP_OPTIONS,
    CRT4_CSOSN_OPTIONS,
    ORIGEM_MERCADORIA_OPTIONS,
    UNIDADE_TRIB_OPTIONS,
    apply_fiscal_to_categoria,
    get_all_produtos,
    get_categorias,
    get_produto_fiscal,
    normalize_produto_fiscal,
    save_produto,
    delete_produto,
    set_produto_ativo,
    get_all_insumos,
    add_produto_categoria,
    delete_produto_categoria,
    compute_product_costs,
)
from data.clientes_db import get_cliente_categorias
from pages.area_admin import (
    _C,
    _CrispText,
    _FloatingCard,
    _PillButton,
    _ThinScrollbar,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _make_caret_icon,
    _make_check_icon,
    _make_popover_box_img,
    _make_trash_icon,
    _set_win32_owner,
)
from pages.resumo_clientes import _format_brl


_EMERALD_ACCENT = "#14532D"
_EMERALD_HOVER = "#166534"


def _norm_text(s: str) -> str:
    txt = str(s or "").strip()
    if not txt:
        return ""
    return "".join(
        ch for ch in unicodedata.normalize("NFD", txt)
        if unicodedata.category(ch) != "Mn"
    ).lower()


def _format_prod_code(prod: dict) -> str:
    exib = str(prod.get("codigo_exibicao") or "").strip().upper()
    if exib:
        return exib
    cod = prod.get("codigo", prod.get("id", ""))
    try:
        num = int(cod)
        return f"PRD-{num:03d}"
    except Exception:
        s = str(cod or "").strip()
        return s if s else "PRD-000"


def _format_cat_display(cat: str) -> str:
    raw = str(cat or "Panificadora").strip()
    if not raw:
        return "Panificadora"
    if raw.isupper():
        small = {"de", "da", "do", "das", "dos", "e"}
        words = raw.lower().split()
        return " ".join(w if (i > 0 and w in small) else w.capitalize() for i, w in enumerate(words))
    return raw


def _parse_num_br(raw: str, default: float = 0.0) -> float:
    txt = str(raw or "").strip()
    if not txt:
        return default
    txt = txt.replace("R$", "").replace("%", "").replace(" ", "")
    if "," in txt and "." in txt:
        txt = txt.replace(".", "").replace(",", ".")
    else:
        txt = txt.replace(",", ".")
    try:
        val = float(txt)
        return val if math.isfinite(val) else default
    except Exception:
        return default


def _format_qty_num(q: float) -> str:
    if abs(q - round(q)) < 1e-6:
        return str(int(round(q)))
    return f"{q:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _calc_margin_pct(preco: float, custo_unit: float) -> float:
    if preco <= 0.0001:
        return 0.0
    return ((preco - custo_unit) / preco) * 100.0


def _format_pct_br(pct: float) -> str:
    return f"{pct:.1f}%".replace(".", ",")


_UNIT_GROUPS = {
    "g": ("g", "kg"),
    "kg": ("kg", "g"),
    "ml": ("ml", "L"),
    "l": ("L", "ml"),
    "m": ("m", "cm"),
    "cm": ("cm", "m"),
}

_UNIT_FACTORS = {
    ("g", "g"): 1.0,
    ("kg", "kg"): 1.0,
    ("g", "kg"): 0.001,
    ("kg", "g"): 1000.0,
    ("ml", "ml"): 1.0,
    ("l", "l"): 1.0,
    ("ml", "l"): 0.001,
    ("l", "ml"): 1000.0,
    ("m", "m"): 1.0,
    ("cm", "cm"): 1.0,
    ("cm", "m"): 0.01,
    ("m", "cm"): 100.0,
}


def _compatible_units(base_unit: str) -> list[tuple[str, str]]:
    u = str(base_unit or "un").strip() or "un"
    grp = _UNIT_GROUPS.get(u.lower())
    if grp:
        return [(g, g) for g in grp]
    return [(u, u)]


def _unit_conversion_factor(used_unit: str, base_unit: str) -> float:
    u_used = str(used_unit or "").strip().lower()
    u_base = str(base_unit or "").strip().lower()
    if not u_used or not u_base or u_used == u_base:
        return 1.0
    return float(_UNIT_FACTORS.get((u_used, u_base), 1.0))


def _sync_floating_card_height(card: _FloatingCard, content_frame: tk.Frame):
    """Ajusta dinamicamente a altura do _FloatingCard (coalescido em after_idle sem bloquear resize)."""
    last_h = [0]
    pending = [False]

    def _apply_height():
        pending[0] = False
        try:
            if not card.winfo_exists() or not content_frame.winfo_exists():
                return
            content_frame.update_idletasks()
            py_top = 0
            py_bot = 0
            try:
                pi = content_frame.pack_info()
                py = pi.get("pady", 0)
                if isinstance(py, (tuple, list)):
                    py_top, py_bot = int(py[0]), int(py[1])
                else:
                    py_top = py_bot = int(py)
            except Exception:
                pass
            req_h = int(content_frame.winfo_reqheight() or 0) + py_top + py_bot
            if req_h < 24:
                return
            total_h = req_h + card._pad_top + card._pad_bot + 2 * card._body_inset
            if abs(total_h - last_h[0]) >= 2:
                last_h[0] = total_h
                card.configure(height=total_h)
        except Exception:
            pass

    def _sync_now(_event=None):
        if not pending[0]:
            pending[0] = True
            try:
                card.after_idle(_apply_height)
            except Exception:
                pending[0] = False

    content_frame.bind("<Configure>", _sync_now, add="+")
    card.after_idle(_apply_height)
    return _apply_height


# ─────────────────────────────────────────────────────────────────────────────
# Componentes Visuais Reutilizáveis (Canvas nítido + PIL BOX 4x)
# ─────────────────────────────────────────────────────────────────────────────

class _RoundedEntry(tk.Canvas):
    """Campo de entrada arredondado com borda nítida PIL 4x e suporte a placeholder."""

    def __init__(
        self,
        parent,
        placeholder: str = "",
        initial: str = "",
        height: int = 38,
        width: int | None = None,
        radius: int = 8,
        bg_outer: str = "#FFFFFF",
        on_change=None,
        show: str = "",
    ):
        kw = {"width": width if width is not None else 10}
        super().__init__(parent, height=height, bg=bg_outer, bd=0, highlightthickness=0, **kw)
        self._h = height
        self._radius = radius
        self._placeholder = placeholder
        self._focused = False
        self._is_ph = False
        self._on_change = None
        self._show_char = str(show or "")
        top_ref = self.winfo_toplevel()
        shared_c = getattr(top_ref, "_cad_prod_h3_cache", None)
        if shared_c is None:
            shared_c = {}
            top_ref._cad_prod_h3_cache = shared_c
        self._box_cache = shared_c
        self._last_w = 0

        self._var = tk.StringVar()
        self._ent = tk.Entry(
            self,
            textvariable=self._var,
            font=_get_font(9.8),
            fg="#0B1B33",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_EMERALD_ACCENT,
        )
        self._ent.place(x=12, y=max(4, (height - 22) // 2), relwidth=1.0, width=-24, height=22)

        self.bind("<Configure>", self._on_configure)
        self.bind("<Button-1>", lambda _e: self._ent.focus_set())
        self._ent.bind("<FocusIn>", self._on_focus_in)
        self._ent.bind("<FocusOut>", self._on_focus_out)
        self._ent.bind("<KeyPress>", self._on_key_clear_ph)
        self._var.trace_add("write", self._on_var_write)

        self.set(initial)
        self._on_change = on_change

    def _on_configure(self, event):
        if event.width >= 32 and event.width != self._last_w:
            self._last_w = event.width
            self._redraw(event.width)

    def _redraw(self, w: int | None = None):
        cw = int(w or self.winfo_width() or 0)
        if cw < 32:
            return
        b_col = _EMERALD_ACCENT if self._focused else "#CBD5E1"
        b_px = 1.5 if self._focused else 1.0
        draw_h3slice_box(
            self, cw, self._h, self._radius,
            (255, 255, 255, 255), _hex_to_rgba(b_col), b_px, self._box_cache,
        )

    def _on_key_clear_ph(self, event=None):
        if self._is_ph and getattr(event, "char", ""):
            self._is_ph = False
            self._ent.configure(fg="#0B1B33", show=self._show_char)
            self._var.set("")

    def _on_focus_in(self, _=None):
        self._focused = True
        if self._is_ph:
            self._is_ph = False
            self._ent.configure(fg="#0B1B33", show=self._show_char)
            self._var.set("")
        self._redraw()

    def _on_focus_out(self, _=None):
        self._focused = False
        if not self._var.get() and self._placeholder:
            self._is_ph = True
            self._ent.configure(fg="#94A3B8", show="")
            self._var.set(self._placeholder)
        self._redraw()

    def _on_var_write(self, *_):
        if not self._is_ph and self._on_change:
            self._on_change(self._var.get())

    def get(self) -> str:
        val = self._var.get()
        if self._is_ph and val == self._placeholder:
            return ""
        return val

    def set(self, value: str):
        val = str(value or "")
        if not val and self._placeholder and not self._focused:
            self._is_ph = True
            self._ent.configure(fg="#94A3B8", show="")
            self._var.set(self._placeholder)
            if self._on_change:
                self._on_change("")
        else:
            self._is_ph = False
            self._ent.configure(fg="#0B1B33", show=self._show_char)
            self._var.set(val)

    def set_show(self, show_char: str):
        self._show_char = str(show_char or "")
        if not self._is_ph:
            self._ent.configure(show=self._show_char)

    def focus_input(self):
        self._ent.focus_set()


class _RoundedSelect(tk.Canvas):
    """Seletor dropdown arredondado com popup flutuante e sombra suave."""

    _instances: list = []

    def __init__(
        self,
        parent,
        options: list[tuple[str, str]],
        selected_key: str | None = None,
        placeholder: str = "",
        height: int = 38,
        radius: int = 8,
        bg_outer: str = "#FFFFFF",
        on_change=None,
        extra_action: tuple[str, callable] | None = None,
        max_rows: int = 7,
        anchor_inside_top: bool = False,
    ):
        super().__init__(parent, width=10, height=height, bg=bg_outer, bd=0, highlightthickness=0, cursor="hand2")
        _RoundedSelect._instances = [s for s in _RoundedSelect._instances if s.winfo_exists()]
        _RoundedSelect._instances.append(self)
        self._h = height
        self._radius = radius
        self._placeholder = str(placeholder or "")
        self._items = list(options or [])
        self._max_rows = max(1, int(max_rows or 7))
        self._anchor_inside_top = bool(anchor_inside_top)
        if selected_key is not None:
            self._selected_key = selected_key
        elif self._placeholder:
            self._selected_key = ""
        else:
            self._selected_key = self._items[0][0] if self._items else ""
        self._on_change = on_change
        self._extra_action = extra_action
        self._hovered = False
        self._open = False
        self._popup = None
        self._bind_id = None
        self._last_w = 0
        top_ref = self.winfo_toplevel()
        shared_c = getattr(top_ref, "_cad_prod_h3_cache", None)
        if shared_c is None:
            shared_c = {}
            top_ref._cad_prod_h3_cache = shared_c
        self._box_cache = shared_c

        ico_pack = getattr(top_ref, "_rounded_sel_icons", None)
        if ico_pack is None:
            ico_pack = (
                _make_caret_icon("down", (11, 6), color=(71, 85, 105, 255), master=top_ref),
                _make_caret_icon("up", (11, 6), color=_hex_to_rgba(_EMERALD_ACCENT), master=top_ref),
                _make_check_icon((12, 12), color=_hex_to_rgba(_EMERALD_ACCENT), master=top_ref),
            )
            top_ref._rounded_sel_icons = ico_pack
        self._ico_down, self._ico_up, self._ico_check = ico_pack

        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", self._toggle_popup)
        self.bind("<Destroy>", lambda _e: self.close_popup(redraw=False))

    def set_options(self, options: list[tuple[str, str]], selected_key: str | None = None):
        self._items = list(options or [])
        if selected_key is not None:
            self._selected_key = selected_key
        elif self._items and all(k != self._selected_key for k, _lbl in self._items):
            self._selected_key = self._items[0][0]
        self._redraw()

    def get(self) -> str:
        return self._selected_key

    def get_label(self) -> str:
        for k, lbl in self._items:
            if k == self._selected_key:
                return lbl
        if self._placeholder:
            return self._placeholder
        return self._items[0][1] if self._items else ""

    def _is_showing_placeholder(self) -> bool:
        if not self._placeholder:
            return False
        return all(k != self._selected_key for k, _lbl in self._items)

    def set(self, key: str):
        self._selected_key = key
        self._redraw()

    def _set_hover(self, st: bool):
        self._hovered = st
        self._redraw()

    def _on_configure(self, event):
        if event.width >= 32 and event.width != self._last_w:
            self._last_w = event.width
            self._redraw(event.width)

    def _redraw(self, w: int | None = None):
        cw = int(w or self.winfo_width() or 0)
        if cw < 32:
            return
        b_col = _EMERALD_ACCENT if self._open else ("#94A3B8" if self._hovered else "#CBD5E1")
        b_px = 1.5 if self._open else 1.0
        draw_h3slice_box(
            self, cw, self._h, self._radius,
            (255, 255, 255, 255), _hex_to_rgba(b_col), b_px, self._box_cache,
        )

        lbl = self.get_label()
        is_ph = self._is_showing_placeholder()
        max_chars = max(8, int((cw - 44) / 7))
        if len(lbl) > max_chars:
            lbl = lbl[:max_chars - 1].rstrip() + "…"
        self.create_text(
            13, self._h / 2.0 - 0.5, text=lbl, font=_get_font(9.8),
            fill="#94A3B8" if is_ph else "#0B1B33", anchor="w",
        )
        self.create_image(cw - 14, self._h / 2.0, image=self._ico_up if self._open else self._ico_down, anchor="e")

    def close_popup(self, redraw: bool = True):
        if self._bind_id is not None:
            try:
                self.winfo_toplevel().unbind("<Button-1>", self._bind_id)
            except Exception:
                pass
            self._bind_id = None
        if self._popup is not None:
            sh = getattr(self._popup, "_layered_shadow", None)
            if sh is not None:
                sh.destroy()
            try:
                if self._popup.winfo_exists():
                    self._popup.destroy()
            except Exception:
                pass
            self._popup = None
        if self._open:
            self._open = False
            if redraw and self.winfo_exists():
                try:
                    self._redraw()
                except Exception:
                    pass

    def _close_others(self):
        alive = []
        for s in _RoundedSelect._instances:
            try:
                if s.winfo_exists():
                    alive.append(s)
                    if s is not self and s._open:
                        s.close_popup()
            except Exception:
                pass
        _RoundedSelect._instances = alive

    def _toggle_popup(self, _event=None):
        if self._open:
            self.close_popup()
            return
        self._close_others()
        if not self._items and not self._extra_action:
            return
        self._open = True
        self._redraw()
        self.update_idletasks()

        self_w = int(self.winfo_width() or 160)
        min_w = 220 if self._extra_action else 120
        box_w = max(min_w, self_w)
        row_h = 34
        vis_rows = min(self._max_rows, max(1, len(self._items)))
        extra_h = 40 if self._extra_action else 0
        list_h = vis_rows * (row_h + 2)
        box_h = list_h + extra_h + 12

        top_win = self.winfo_toplevel()
        top_win.update_idletasks()
        pop = tk.Toplevel(self)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.configure(bg="#FFFFFF")
        _set_win32_owner(pop, top_win)
        self._popup = pop

        sh_mgr = _LayeredPopupShadow(pop, top_win)
        pop._layered_shadow = sh_mgr

        bg_img = _make_box_img(
            box_w, box_h, radius=10, fill_rgba=(255, 255, 255, 255),
            border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.0, master=pop,
        )
        pop._bg_ref = bg_img

        ax = self.winfo_rootx()
        ay = self.winfo_rooty() + self.winfo_height() + 4
        scr_w = self.winfo_screenwidth()
        scr_h = self.winfo_screenheight()
        top_x1 = top_win.winfo_rootx() + 10
        top_x2 = top_win.winfo_rootx() + max(240, top_win.winfo_width()) - 10
        if ax + box_w > top_x2:
            ax = max(top_x1, self.winfo_rootx() + self.winfo_width() - box_w)
        if ax + box_w > scr_w - 12:
            ax = max(8, self.winfo_rootx() + self.winfo_width() - box_w)
        ax = max(8, ax)
        if self._anchor_inside_top:
            top_y1 = top_win.winfo_rooty() + 8
            top_y2 = top_win.winfo_rooty() + max(160, top_win.winfo_height()) - 8
            if ay + box_h > top_y2:
                up_y = self.winfo_rooty() - box_h - 4
                if up_y >= top_y1:
                    ay = up_y
                else:
                    avail_h = max(row_h + 16, max(top_y2 - ay, self.winfo_rooty() - 4 - top_y1))
                    vis_rows = max(1, min(vis_rows, (avail_h - extra_h - 12) // (row_h + 2)))
                    list_h = vis_rows * (row_h + 2)
                    box_h = list_h + extra_h + 12
                    bg_img = _make_box_img(
                        box_w, box_h, radius=10, fill_rgba=(255, 255, 255, 255),
                        border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.0, master=pop,
                    )
                    pop._bg_ref = bg_img
                    if self.winfo_rooty() - 4 - top_y1 > top_y2 - ay:
                        ay = max(top_y1, self.winfo_rooty() - box_h - 4)
        elif ay + box_h > scr_h - 16:
            ay = max(12, self.winfo_rooty() - box_h - 4)

        cv_wrap = tk.Canvas(pop, width=box_w, height=box_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        cv_wrap.pack(fill="both", expand=True)
        cv_wrap.create_image(0, 0, image=bg_img, anchor="nw")

        inner = tk.Frame(cv_wrap, bg="#FFFFFF")
        cv_wrap.create_window((2, 6), window=inner, width=box_w - 4, height=box_h - 12, anchor="nw")

        pop.geometry(f"{box_w}x{box_h}+{ax}+{ay}")

        list_cv = tk.Canvas(inner, bg="#FFFFFF", bd=0, highlightthickness=0, height=list_h)
        if len(self._items) > vis_rows:
            sb = _ThinScrollbar(inner, bg="#FFFFFF", width=8)
            sb.pack(side="right", fill="y", padx=(0, 2))
            list_cv.pack(side="left", fill="both", expand=True)
            list_cv.configure(yscrollcommand=sb.set)
            sb._cmd = list_cv.yview
        else:
            list_cv.pack(side="top", fill="both", expand=True)

        rows_holder = tk.Frame(list_cv, bg="#FFFFFF")
        rows_win = list_cv.create_window((0, 0), window=rows_holder, anchor="nw")
        list_cv.bind("<Configure>", lambda e: list_cv.itemconfig(rows_win, width=e.width))
        rows_holder.bind("<Configure>", lambda _e: list_cv.configure(scrollregion=list_cv.bbox("all")))

        def _pick(key):
            self.close_popup()
            if key != self._selected_key:
                self._selected_key = key
                self._redraw()
                if self._on_change:
                    self._on_change(key)

        for key, lbl in self._items:
            sel = (key == self._selected_key)
            rbg = "#F1F5F9" if sel else "#FFFFFF"
            row = tk.Frame(rows_holder, bg=rbg, height=row_h, cursor="hand2")
            row.pack(fill="x", padx=4, pady=1)
            row.pack_propagate(False)
            txt = tk.Label(
                row,
                text=lbl,
                font=_get_font(9.5, "semibold" if sel else "normal"),
                fg=_EMERALD_ACCENT if sel else "#1E293B",
                bg=rbg,
                anchor="w",
                padx=10,
            )
            txt.pack(side="left", fill="both", expand=True)
            chk_lbl = None
            if sel:
                chk_lbl = tk.Label(row, image=self._ico_check, bg=rbg, bd=0, padx=8)
                chk_lbl.pack(side="right")

            def _ent_row(_e, r=row, t=txt, c=chk_lbl, s=sel):
                if not s:
                    r.configure(bg="#F8FAFC")
                    t.configure(bg="#F8FAFC")
                    if c:
                        c.configure(bg="#F8FAFC")

            def _lev_row(_e, r=row, t=txt, c=chk_lbl, s=sel):
                base = "#F1F5F9" if s else "#FFFFFF"
                r.configure(bg=base)
                t.configure(bg=base)
                if c:
                    c.configure(bg=base)

            for w in ([row, txt, chk_lbl] if chk_lbl else [row, txt]):
                w.bind("<Enter>", _ent_row)
                w.bind("<Leave>", _lev_row)
                w.bind("<Button-1>", lambda _e, k=key: _pick(k))

        def _mw(event):
            if len(self._items) > vis_rows:
                scroll_canvas_wheel(list_cv, event, step_scale=0.42, sync_idle=False)
        list_cv.bind("<MouseWheel>", _mw)
        rows_holder.bind("<MouseWheel>", _mw)

        if self._extra_action:
            act_lbl, act_cb = self._extra_action
            tk.Frame(inner, bg="#E2E8F0", height=1).pack(side="top", fill="x", pady=(4, 2))
            foot = tk.Label(
                inner,
                text=act_lbl,
                font=_get_font(9.2, "semibold"),
                fg=_EMERALD_ACCENT,
                bg="#FFFFFF",
                anchor="w",
                padx=12,
                height=2,
                cursor="hand2",
            )
            foot.pack(side="top", fill="x")
            foot.bind("<Enter>", lambda _e: foot.configure(bg="#F0FDF4"))
            foot.bind("<Leave>", lambda _e: foot.configure(bg="#FFFFFF"))
            foot.bind("<Button-1>", lambda _e: (self.close_popup(), act_cb()))

        def _outside_click(ev):
            if self._popup is None or not self._popup.winfo_exists():
                return
            try:
                px1 = self._popup.winfo_rootx()
                py1 = self._popup.winfo_rooty()
                px2 = px1 + self._popup.winfo_width()
                py2 = py1 + self._popup.winfo_height()
                sx1 = self.winfo_rootx()
                sy1 = self.winfo_rooty()
                sx2 = sx1 + self.winfo_width()
                sy2 = sy1 + self.winfo_height()
                in_pop = (px1 <= ev.x_root <= px2 and py1 <= ev.y_root <= py2)
                in_self = (sx1 <= ev.x_root <= sx2 and sy1 <= ev.y_root <= sy2)
                if not in_pop and not in_self:
                    self.close_popup()
            except Exception:
                self.close_popup()

        self._bind_id = self.winfo_toplevel().bind("<Button-1>", _outside_click, add="+")
        present_rounded_popup(pop, top_win, ax, ay, box_w, box_h, radius=10, shadow=sh_mgr, focus_pop=False)


class _ProdCategoriaSelect(_RoundedSelect):
    """Seletor de Categoria do Produto com popup para selecionar, adicionar e excluir categorias."""

    def __init__(self, parent, on_cats_changed=None, **kw):
        super().__init__(parent, options=[("PANIFICADORA", "Panificadora")], **kw)
        self._on_cats_changed = on_cats_changed
        self._msg_after_id = None

    def close_popup(self, redraw: bool = True):
        if self._msg_after_id is not None:
            try:
                self.after_cancel(self._msg_after_id)
            except Exception:
                pass
            self._msg_after_id = None
        super().close_popup(redraw=redraw)

    def _refresh_items_from_db(self, select_key: str | None = None):
        cats = [c for c in get_categorias(force_reload=True) if c.get("id") != "todos"]
        opts = [(str(c["nome"]).strip().upper(), _format_cat_display(c["nome"])) for c in cats]
        if not opts:
            opts = [("PANIFICADORA", "Panificadora")]
        target_key = select_key if select_key is not None else self._selected_key
        if all(k != target_key for k, _ in opts):
            target_key = opts[0][0]
        self.set_options(opts, selected_key=target_key)
        return opts

    def _toggle_popup(self, _event=None):
        if self._open:
            self.close_popup()
            return
        self._close_others()
        self._refresh_items_from_db(self._selected_key)
        self._open = True
        self._redraw()
        self.update_idletasks()

        box_w = max(298, int(self.winfo_width() or 298))
        row_h = 36
        max_vis = 6

        top_win = self.winfo_toplevel()
        pop = tk.Toplevel(self)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.configure(bg="#FFFFFF")
        _set_win32_owner(pop, top_win)
        self._popup = pop
        pop._msg_text = ""

        sh_mgr = _LayeredPopupShadow(pop, top_win)
        pop._layered_shadow = sh_mgr

        ico_trash_idle = _make_trash_icon((14, 14), color=(148, 163, 184, 255), master=pop)
        ico_trash_hover = _make_trash_icon((14, 14), color=(220, 38, 38, 255), master=pop)
        pop._ico_refs = (ico_trash_idle, ico_trash_hover)

        cv_wrap = tk.Canvas(pop, bg="#FFFFFF", bd=0, highlightthickness=0)
        cv_wrap.pack(fill="both", expand=True)
        bg_id = cv_wrap.create_image(0, 0, anchor="nw")

        inner = tk.Frame(cv_wrap, bg="#FFFFFF")
        win_id = cv_wrap.create_window((2, 4), window=inner, anchor="nw")

        # Barra superior: entrada de nova categoria + botão '+ Adicionar'
        top_bar = tk.Frame(inner, bg="#FFFFFF", height=48)
        top_bar.pack(fill="x", padx=10, pady=(4, 0))
        top_bar.pack_propagate(False)

        btn_w = 92
        inp_w = max(140, (box_w - 4) - 20 - btn_w - 8)
        inp_box = _RoundedEntry(top_bar, placeholder="Nova categoria...", height=34, width=inp_w, radius=7)
        inp_box.pack(side="left", pady=7)
        pop._inp_box = inp_box

        btn_add = _PillButton(
            top_bar,
            text="+ Adicionar",
            font=_get_font(9.2, "bold"),
            fg="#FFFFFF",
            bg_hex=_EMERALD_ACCENT,
            hover_hex=_EMERALD_HOVER,
            parent_bg="#FFFFFF",
            radius=7,
            height=34,
            padx=10,
            min_width=btn_w,
            command=lambda: _handle_add(),
        )
        btn_add.pack(side="right", pady=7)

        msg_frame = tk.Frame(inner, bg="#FFFFFF", height=20)
        msg_frame.pack_propagate(False)
        msg_lbl = tk.Label(msg_frame, text="", font=_get_font(8.6, "bold"), bg="#FFFFFF", fg="#DC2626", anchor="w")
        msg_lbl.pack(fill="both", expand=True)

        tk.Frame(inner, bg="#E2E8F0", height=1).pack(fill="x", pady=(4, 0))

        list_host = tk.Frame(inner, bg="#FFFFFF")
        list_host.pack(fill="both", expand=True, pady=(4, 4))

        def _apply_geo():
            if self._popup is None or not pop.winfo_exists():
                return
            vis = min(max_vis, max(1, len(self._items)))
            list_h = vis * (row_h + 2) + 8
            msg_h = 22 if pop._msg_text else 0
            box_h = 54 + 6 + msg_h + list_h + 6

            bg_img = _make_box_img(
                box_w, box_h, radius=10, fill_rgba=(255, 255, 255, 255),
                border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.15, master=pop,
            )
            pop._bg_ref = bg_img

            scr_w = self.winfo_screenwidth()
            scr_h = self.winfo_screenheight()
            ax = self.winfo_rootx()
            if ax + box_w > scr_w - 12:
                ax = max(8, self.winfo_rootx() + self.winfo_width() - box_w)
            ay = self.winfo_rooty() + self.winfo_height() + 4
            if ay + box_h > scr_h - 16:
                alt_y = self.winfo_rooty() - box_h - 4
                if alt_y >= 8:
                    ay = alt_y

            cv_wrap.configure(width=box_w, height=box_h)
            cv_wrap.itemconfig(bg_id, image=bg_img)
            cv_wrap.itemconfig(win_id, width=box_w - 4, height=box_h - 8)
            present_rounded_popup(pop, top_win, ax, ay, box_w, box_h, radius=10, shadow=sh_mgr, focus_pop=False)

        def _set_feedback(text: str = "", color: str = "#DC2626", duration_ms: int = 2400):
            if self._msg_after_id is not None:
                try:
                    self.after_cancel(self._msg_after_id)
                except Exception:
                    pass
                self._msg_after_id = None
            pop._msg_text = text
            if text:
                msg_lbl.configure(text=text, fg=color)
                msg_frame.pack(fill="x", padx=12, pady=(0, 2), after=top_bar)
                if duration_ms > 0:
                    self._msg_after_id = self.after(duration_ms, lambda: _set_feedback("", duration_ms=0))
            else:
                msg_lbl.configure(text="")
                msg_frame.pack_forget()
            _apply_geo()

        def _pick(key):
            self.close_popup()
            if key != self._selected_key:
                self._selected_key = key
                self._redraw()
                if self._on_change:
                    self._on_change(key)

        def _handle_add():
            clean = " ".join(inp_box.get().split())
            if not clean:
                _set_feedback("Informe o nome da categoria.", color="#DC2626")
                inp_box.focus_input()
                return
            try:
                entry, _cats, created = add_produto_categoria(clean)
            except ValueError as err:
                _set_feedback(str(err), color="#DC2626")
                return

            new_key = str(entry["nome"]).strip().upper()
            new_disp = _format_cat_display(new_key)
            self._refresh_items_from_db(select_key=new_key)
            inp_box.set("")
            _rebuild_list()
            if self._on_cats_changed:
                self._on_cats_changed()
            if self._on_change:
                self._on_change(new_key)
            if created:
                _set_feedback(f"Categoria '{new_disp}' adicionada.", color="#059669")
            else:
                _set_feedback(f"'{new_disp}' já existe e foi selecionada.", color="#1D4ED8")

        def _handle_delete(key: str, disp: str):
            cats_now = [c for c in get_categorias(force_reload=True) if c.get("id") != "todos"]
            if len(cats_now) <= 1:
                _set_feedback("Mantenha ao menos uma categoria.", color="#DC2626")
                return
            ok, _cats_after = delete_produto_categoria(key)
            if not ok:
                _set_feedback("Não foi possível excluir a categoria.", color="#DC2626")
                return
            self._refresh_items_from_db(select_key=self._selected_key)
            _rebuild_list()
            if self._on_cats_changed:
                self._on_cats_changed()
            _set_feedback(f"Categoria '{disp}' excluída.", color="#475569")

        def _rebuild_list():
            for ch in list_host.winfo_children():
                ch.destroy()

            needs_scroll = len(self._items) > max_vis
            list_cv = tk.Canvas(list_host, bg="#FFFFFF", bd=0, highlightthickness=0)
            if needs_scroll:
                sb = _ThinScrollbar(list_host, bg="#FFFFFF", width=8)
                sb.pack(side="right", fill="y", padx=(0, 2))
                list_cv.pack(side="left", fill="both", expand=True)
                list_cv.configure(yscrollcommand=sb.set)
                sb._cmd = list_cv.yview
            else:
                list_cv.pack(side="top", fill="both", expand=True)

            rows_holder = tk.Frame(list_cv, bg="#FFFFFF")
            rows_win = list_cv.create_window((0, 0), window=rows_holder, anchor="nw")
            list_cv.bind("<Configure>", lambda e: list_cv.itemconfig(rows_win, width=e.width))
            rows_holder.bind("<Configure>", lambda _e: list_cv.configure(scrollregion=list_cv.bbox("all")))

            can_delete = len(self._items) > 1
            for key, lbl in self._items:
                sel = (key == self._selected_key)
                rbg = "#F0FDF4" if sel else "#FFFFFF"
                row = tk.Frame(rows_holder, bg=rbg, height=row_h, cursor="hand2")
                row.pack(fill="x", padx=4, pady=1)
                row.pack_propagate(False)

                txt = tk.Label(
                    row,
                    text=lbl,
                    font=_get_font(9.5, "semibold" if sel else "normal"),
                    fg=_EMERALD_ACCENT if sel else "#1E293B",
                    bg=rbg,
                    anchor="w",
                    padx=10,
                )
                txt.pack(side="left", fill="both", expand=True)

                del_btn = tk.Label(
                    row,
                    image=ico_trash_idle,
                    bg=rbg,
                    bd=0,
                    padx=8,
                    cursor="hand2" if can_delete else "arrow",
                )
                del_btn.pack(side="right", padx=(2, 4))

                chk_lbl = None
                if sel:
                    chk_lbl = tk.Label(row, image=self._ico_check, bg=rbg, bd=0, padx=4)
                    chk_lbl.pack(side="right")

                def _ent_row(_e, r=row, t=txt, c=chk_lbl, d=del_btn, s=sel):
                    hov_bg = "#ECFDF5" if s else "#F8FAFC"
                    r.configure(bg=hov_bg)
                    t.configure(bg=hov_bg)
                    d.configure(bg=hov_bg)
                    if c:
                        c.configure(bg=hov_bg)

                def _lev_row(_e, r=row, t=txt, c=chk_lbl, d=del_btn, s=sel):
                    base = "#F0FDF4" if s else "#FFFFFF"
                    r.configure(bg=base)
                    t.configure(bg=base)
                    d.configure(bg=base)
                    if c:
                        c.configure(bg=base)

                for w in ([row, txt, chk_lbl] if chk_lbl else [row, txt]):
                    w.bind("<Enter>", _ent_row)
                    w.bind("<Leave>", _lev_row)
                    w.bind("<Button-1>", lambda _e, k=key: _pick(k))

                def _ent_del(_e, d=del_btn, r=row, t=txt, c=chk_lbl, s=sel):
                    _ent_row(_e, r, t, c, d, s)
                    if can_delete:
                        d.configure(image=ico_trash_hover)

                def _lev_del(_e, d=del_btn, r=row, t=txt, c=chk_lbl, s=sel):
                    d.configure(image=ico_trash_idle)
                    _lev_row(_e, r, t, c, d, s)

                del_btn.bind("<Enter>", _ent_del)
                del_btn.bind("<Leave>", _lev_del)
                del_btn.bind("<Button-1>", lambda _e, k=key, disp=lbl: _handle_delete(k, disp))

            def _mw(event):
                if needs_scroll:
                    scroll_canvas_wheel(list_cv, event, step_scale=0.42, sync_idle=False)
            list_cv.bind("<MouseWheel>", _mw)
            rows_holder.bind("<MouseWheel>", _mw)
            _apply_geo()

        pop._handle_add = _handle_add
        pop._handle_delete = _handle_delete
        _rebuild_list()

        inp_box._ent.bind("<Return>", lambda _e: (_handle_add(), "break")[1])
        inp_box._ent.bind("<Escape>", lambda _e: self.close_popup())
        pop.bind("<Escape>", lambda _e: self.close_popup())

        def _outside_click(ev):
            if self._popup is None or not pop.winfo_exists():
                return
            try:
                px1 = pop.winfo_rootx()
                py1 = pop.winfo_rooty()
                px2 = px1 + pop.winfo_width()
                py2 = py1 + pop.winfo_height()
                sx1 = self.winfo_rootx()
                sy1 = self.winfo_rooty()
                sx2 = sx1 + self.winfo_width()
                sy2 = sy1 + self.winfo_height()
                in_pop = (px1 <= ev.x_root <= px2 and py1 <= ev.y_root <= py2)
                in_self = (sx1 <= ev.x_root <= sx2 and sy1 <= ev.y_root <= sy2)
                if not in_pop and not in_self:
                    self.close_popup()
            except Exception:
                self.close_popup()

        self._bind_id = self.winfo_toplevel().bind("<Button-1>", _outside_click, add="+")
        inp_box.focus_input()


class _MarginBadge(tk.Canvas):
    """Pílula arredondada colorida para exibir margem percentual."""

    def __init__(self, parent, bg_outer: str = "#FFFFFF"):
        super().__init__(parent, width=64, height=24, bg=bg_outer, bd=0, highlightthickness=0)
        self._cache = {}
        self.set_pct(0.0)

    def set_pct(self, pct: float):
        txt = _format_pct_br(pct)
        if pct < -0.01:
            bg, fg = "#FEE2E2", "#DC2626"
        else:
            bg, fg = "#E3F6EC", "#15803D"
        tw = max(46, len(txt) * 7 + 18)
        self.configure(width=tw, height=24)
        self.delete("all")
        key = (tw, bg)
        img = self._cache.get(key)
        if img is None:
            img = _make_box_img(tw, 24, 12, _hex_to_rgba(bg), None, 0, master=self)
            self._cache[key] = img
        self.create_image(0, 0, image=img, anchor="nw")
        self.create_text(tw / 2.0, 11.5, text=txt, font=_get_font(8.8, "bold"), fill=fg, anchor="center")


class _AplicacaoBadge(tk.Canvas):
    """Pílula arredondada indicando se o insumo entra na receita (lote) ou por unidade."""

    def __init__(self, parent, aplicacao: str = "receita", bg_outer: str = "#FFFFFF"):
        super().__init__(parent, width=130, height=24, bg=bg_outer, bd=0, highlightthickness=0)
        is_un = (str(aplicacao or "receita").strip().lower() == "unidade")
        txt = "Por Unidade (1x)" if is_un else "Na Receita (Lote)"
        bg, fg = ("#FFFBEB", "#B45309") if is_un else ("#EFF6FF", "#1D4ED8")
        tw = max(110, len(txt) * 7 + 16)
        self.configure(width=tw, height=24)
        img = _make_box_img(tw, 24, 12, _hex_to_rgba(bg), None, 0, master=self)
        self._img = img
        self.create_image(0, 0, image=img, anchor="nw")
        self.create_text(tw / 2.0, 11.5, text=txt, font=_get_font(8.4, "bold"), fill=fg, anchor="center")


# ─────────────────────────────────────────────────────────────────────────────
# Formulário Completo: Cadastro / Edição de Produto
# ─────────────────────────────────────────────────────────────────────────────

class _ProdutoFormView(tk.Frame):
    """Formulário de dois cards flutuantes para Cadastro / Edição de Produto."""

    def __init__(self, parent, list_view, admin_page, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._list_view = list_view
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._editing_prod: dict | None = None
        self._prod_ativo: bool = True
        self._balcao_preco: float = 0.0
        self._cat_tiers: list[dict] = []   # [{"categoria": "Varejo", "preco": 48.0, "entry": ... , "badge": ...}]
        self._insumos_used: list[dict] = []  # [{"insumo_id": ..., "nome": ..., "unidade": ..., "quantidade": ..., "custo_unitario": ..., "subtotal": ...}]
        self._selects: list[_RoundedSelect] = []
        self._fiscal_expanded: bool = False
        self._last_cv_w = 0

        self._build_ui()

    def _build_ui(self):
        # Área rolável vertical ocupando toda a largura
        outer = tk.Frame(self, bg=self._screen_bg)
        outer.pack(fill="both", expand=True)

        self._sb = _ThinScrollbar(outer, bg=self._screen_bg, width=10)
        self._sb.pack(side="right", fill="y", padx=(0, 4), pady=8)

        self._cv = ViewportScroller(outer, bg=self._screen_bg)
        self._cv.pack(side="left", fill="both", expand=True)
        self._cv.configure(yscrollcommand=self._sb.set)
        self._sb._cmd = self._cv.yview

        self._inner = self._cv.body
        self.bind_all_scroll(self._cv)

        wrap = tk.Frame(self._inner, bg=self._screen_bg)
        wrap.pack(fill="x", expand=True, padx=24, pady=(12, 22))

        # ── CARD 1: 1. Dados do Produto e Preços por Categoria ────────────────
        # Frame nativo (sem Canvas aninhado) evita serrilhado/mistura visual ao rolar no Windows
        c1 = tk.Frame(wrap, bg="#DFDBD2", bd=0, highlightthickness=0)
        c1.pack(fill="x", pady=(0, 14))
        c1_inner = tk.Frame(c1, bg="#FFFFFF", bd=0, highlightthickness=0)
        c1_inner.pack(fill="both", expand=True, padx=1, pady=1)
        b1 = tk.Frame(c1_inner, bg="#FFFFFF")
        b1.pack(fill="x", padx=22, pady=(16, 18))

        # Cabeçalho Card 1
        h1 = tk.Frame(b1, bg="#FFFFFF")
        h1.pack(fill="x", pady=(0, 14))
        h1_l = tk.Frame(h1, bg="#FFFFFF")
        h1_l.pack(side="left", fill="x", expand=True)
        _CrispText(
            h1_l,
            text="1. Dados do Produto e Preços por Categoria",
            font=_get_font(12, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            h1_l,
            text="Define os dados básicos e o preço de venda para balcão e categorias de clientes",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 0))

        h1_r = tk.Frame(h1, bg="#FFFFFF")
        h1_r.pack(side="right", anchor="n")

        self._status_pill_cv = tk.Canvas(h1_r, width=102, height=26, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        self._status_pill_cv.pack(side="right", padx=(10, 0))
        self._status_pill_cv.bind("<Button-1>", lambda _e: self._toggle_prod_ativo())

        self._lbl_badge_mode = _CrispText(
            h1_r,
            text="Novo cadastro",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
        )
        self._lbl_badge_mode.pack(side="right", pady=4)

        # Linha 1: 4 campos básicos
        row_basic = tk.Frame(b1, bg="#FFFFFF")
        row_basic.pack(fill="x", pady=(0, 12))
        row_basic.columnconfigure((0, 1, 2, 3), weight=1, uniform="prod_basic")

        def _make_labeled_cell(parent, col: int, label_txt: str, pad_r: int = 12):
            cell = tk.Frame(parent, bg="#FFFFFF")
            cell.grid(row=0, column=col, sticky="ew", padx=(0, pad_r))
            _CrispText(cell, text=label_txt, font=_get_font(9, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 5))
            return cell

        c_nome = _make_labeled_cell(row_basic, 0, "Nome do Produto *")
        self._inp_nome = _RoundedEntry(c_nome, placeholder="Ex.: Bolo Retangular Baunilha")
        self._inp_nome.pack(fill="x")

        c_cod = _make_labeled_cell(row_basic, 1, "Código")
        self._inp_codigo = _RoundedEntry(c_cod, placeholder="Ex.: BOL-001")
        self._inp_codigo.pack(fill="x")

        c_cat = _make_labeled_cell(row_basic, 2, "Categoria do Produto *")
        self._sel_prod_cat = _ProdCategoriaSelect(
            c_cat,
            on_cats_changed=lambda: self._admin._notify_balcao_refresh() if self._admin else None,
        )
        self._sel_prod_cat.pack(fill="x")
        self._selects.append(self._sel_prod_cat)

        c_modo = _make_labeled_cell(row_basic, 3, "Tipo de Rendimento *", pad_r=0)
        self._sel_rend_modo = _RoundedSelect(
            c_modo,
            options=[
                ("unidades", "Por Unidades"),
                ("peso", "Por Peso de Massa (g)"),
            ],
            selected_key="unidades",
            on_change=lambda _k: self._on_rend_modo_change(),
        )
        self._sel_rend_modo.pack(fill="x")
        self._selects.append(self._sel_rend_modo)

        # Linha 2: Detalhamento do Rendimento conforme o modo selecionado
        self._row_rend = tk.Frame(b1, bg="#FFFFFF")
        self._row_rend.pack(fill="x", pady=(0, 16))

        # Sub-bloco Modo Unidades (ex.: Bolo de Aipim = 8 bolos)
        self._rend_un_box = tk.Frame(self._row_rend, bg="#FFFFFF")
        self._rend_un_box.columnconfigure((0, 1, 2), weight=1, uniform="rend_un_cols")

        r_un_c0 = _make_labeled_cell(self._rend_un_box, 0, "Rendimento por Lote (un) *")
        self._inp_rend = _RoundedEntry(r_un_c0, initial="1", on_change=lambda _v: self._recalc_all())
        self._inp_rend.pack(fill="x")

        r_un_info = tk.Frame(self._rend_un_box, bg="#FFFFFF")
        r_un_info.grid(row=0, column=1, columnspan=2, sticky="ew")
        _CrispText(r_un_info, text="Resumo do Rendimento", font=_get_font(9, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 5))
        un_pill = tk.Frame(r_un_info, bg="#F8FAFC", highlightbackground="#E2E8F0", highlightthickness=1, height=38)
        un_pill.pack(fill="x")
        un_pill.pack_propagate(False)
        self._lbl_rend_un_info = tk.Label(
            un_pill,
            text="Receita rende 1 unidade (custo da receita dividido por 1)",
            font=_get_font(9.2),
            fg="#475569",
            bg="#F8FAFC",
            anchor="w",
            padx=12,
        )
        self._lbl_rend_un_info.pack(fill="both", expand=True)

        # Sub-bloco Modo Peso de Massa (ex.: Bolo Redondo: 665 g / 450 g)
        self._rend_peso_box = tk.Frame(self._row_rend, bg="#FFFFFF")
        self._rend_peso_box.columnconfigure((0, 1, 2), weight=1, uniform="rend_peso_cols")

        r_ps_c0 = _make_labeled_cell(self._rend_peso_box, 0, "Peso Total da Receita (g) *")
        self._inp_peso_rec = _RoundedEntry(r_ps_c0, placeholder="Ex.: 665", on_change=lambda _v: self._recalc_all())
        self._inp_peso_rec.pack(fill="x")

        r_ps_c1 = _make_labeled_cell(self._rend_peso_box, 1, "Massa por Forma / Unidade (g) *")
        self._inp_peso_un = _RoundedEntry(r_ps_c1, placeholder="Ex.: 450", on_change=lambda _v: self._recalc_all())
        self._inp_peso_un.pack(fill="x")

        r_ps_c2 = tk.Frame(self._rend_peso_box, bg="#FFFFFF")
        r_ps_c2.grid(row=0, column=2, sticky="ew")
        _CrispText(r_ps_c2, text="Rendimento Calculado", font=_get_font(9, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 5))
        self._peso_res_pill = tk.Frame(r_ps_c2, bg="#F0FDF4", highlightbackground="#BBF7D0", highlightthickness=1, height=38)
        self._peso_res_pill.pack(fill="x")
        self._peso_res_pill.pack_propagate(False)
        self._lbl_rend_peso_info = tk.Label(
            self._peso_res_pill,
            text="Informe o peso da receita e da forma",
            font=_get_font(9.2, "semibold"),
            fg="#15803D",
            bg="#F0FDF4",
            anchor="w",
            padx=12,
        )
        self._lbl_rend_peso_info.pack(fill="both", expand=True)

        self._rend_un_box.pack(fill="x")

        # Subseção: Preços por Categoria de Cliente
        _CrispText(
            b1,
            text="Preços por Categoria de Cliente",
            font=_get_font(10.5, "semibold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            b1,
            text="Balcão atende cliente comum; categorias de clientes cadastrados podem ter preços diferenciados",
            font=_get_font(8.8),
            fg="#64748B",
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(1, 10))

        # Linha adicionar categoria de cliente
        row_add_tier = tk.Frame(b1, bg="#FFFFFF")
        row_add_tier.pack(fill="x", pady=(0, 10))
        row_add_tier.columnconfigure(0, weight=5, uniform="tier_add")
        row_add_tier.columnconfigure(1, weight=4, uniform="tier_add")
        row_add_tier.columnconfigure(2, weight=0)

        t_c0 = tk.Frame(row_add_tier, bg="#FFFFFF")
        t_c0.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        _CrispText(t_c0, text="Categoria de Cliente", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        self._sel_cli_cat = _RoundedSelect(t_c0, options=[("Varejo", "Varejo")])
        self._sel_cli_cat.pack(fill="x")
        self._selects.append(self._sel_cli_cat)

        t_c1 = tk.Frame(row_add_tier, bg="#FFFFFF")
        t_c1.grid(row=0, column=1, sticky="ew", padx=(0, 12))
        _CrispText(t_c1, text="Preço (R$)", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        self._inp_tier_preco = _RoundedEntry(t_c1, placeholder="R$ 48,00")
        self._inp_tier_preco.pack(fill="x")
        self._inp_tier_preco._ent.bind("<Return>", lambda _e: (self._on_add_tier(), "break")[1])

        t_c2 = tk.Frame(row_add_tier, bg="#FFFFFF")
        t_c2.grid(row=0, column=2, sticky="se")
        _PillButton(
            t_c2,
            text="+ Adicionar",
            font=_get_font(9.8, "bold"),
            fg="#FFFFFF",
            bg_hex=_EMERALD_ACCENT,
            hover_hex=_EMERALD_HOVER,
            parent_bg="#FFFFFF",
            radius=8,
            height=38,
            padx=18,
            min_width=116,
            command=self._on_add_tier,
        ).pack(anchor="s")

        # Tabela Preços por Categoria de Cliente (caixa com borda arredondada sutil)
        tbl1_outer = tk.Frame(b1, bg="#FFFFFF", highlightbackground="#E2E8F0", highlightthickness=1)
        tbl1_outer.pack(fill="x", pady=(2, 0))

        self._tiers_hdr = tk.Frame(tbl1_outer, bg="#FFFFFF", height=36)
        self._tiers_hdr.pack(fill="x")
        self._tiers_hdr.pack_propagate(False)
        self._tiers_hdr.columnconfigure(0, weight=32, uniform="t1_cols")
        self._tiers_hdr.columnconfigure(1, weight=20, uniform="t1_cols")
        self._tiers_hdr.columnconfigure(2, weight=24, uniform="t1_cols")
        self._tiers_hdr.columnconfigure(3, weight=12, uniform="t1_cols")
        self._tiers_hdr.columnconfigure(4, weight=12, uniform="t1_cols")

        for col_i, (h_txt, anc, px) in enumerate([
            ("Categoria de Cliente", "w", (14, 4)),
            ("Tipo", "w", (8, 4)),
            ("Preço de Venda (R$)", "w", (8, 4)),
            ("Margem", "w", (8, 4)),
            ("Ação", "e", (4, 16)),
        ]):
            lbl = _CrispText(self._tiers_hdr, text=h_txt, font=_get_font(8.8, "semibold"), fg="#64748B", bg="#FFFFFF")
            lbl.grid(row=0, column=col_i, sticky=anc, padx=px, pady=8)

        tk.Frame(tbl1_outer, bg="#E2E8F0", height=1).pack(fill="x")
        self._tiers_rows_box = tk.Frame(tbl1_outer, bg="#FFFFFF")
        self._tiers_rows_box.pack(fill="x")

        # ── CARD 2: 2. Produção, Rendimento, Insumos e Custos ────────────────
        c2 = tk.Frame(wrap, bg="#DFDBD2", bd=0, highlightthickness=0)
        c2.pack(fill="x", pady=(0, 14))
        c2_inner = tk.Frame(c2, bg="#FFFFFF", bd=0, highlightthickness=0)
        c2_inner.pack(fill="both", expand=True, padx=1, pady=1)
        b2 = tk.Frame(c2_inner, bg="#FFFFFF")
        b2.pack(fill="x", padx=22, pady=(16, 18))

        # Cabeçalho Card 2
        _CrispText(
            b2,
            text="2. Produção, Rendimento, Insumos e Custos",
            font=_get_font(12, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            b2,
            text="Informe o rendimento do lote e os insumos usados para calcular o custo unitário",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 14))

        # Linha adicionar insumo
        row_add_ins = tk.Frame(b2, bg="#FFFFFF")
        row_add_ins.pack(fill="x", pady=(0, 10))
        row_add_ins.columnconfigure(0, weight=34, uniform="ins_add")
        row_add_ins.columnconfigure(1, weight=16, uniform="ins_add")
        row_add_ins.columnconfigure(2, weight=12, uniform="ins_add")
        row_add_ins.columnconfigure(3, weight=38, uniform="ins_add")
        row_add_ins.columnconfigure(4, weight=0)

        i_c0 = tk.Frame(row_add_ins, bg="#FFFFFF")
        i_c0.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        _CrispText(i_c0, text="Insumo", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        self._sel_insumo = _RoundedSelect(
            i_c0,
            options=[("", "Nenhum insumo cadastrado")],
            anchor_inside_top=True,
            max_rows=7,
            on_change=lambda _k: self._on_insumo_select_change(),
        )
        self._sel_insumo.pack(fill="x")
        self._selects.append(self._sel_insumo)

        i_c1 = tk.Frame(row_add_ins, bg="#FFFFFF")
        i_c1.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        _CrispText(i_c1, text="Qtd. Usada", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        self._inp_ins_qtd = _RoundedEntry(i_c1, placeholder="Ex.: 250")
        self._inp_ins_qtd.pack(fill="x")

        i_cu = tk.Frame(row_add_ins, bg="#FFFFFF")
        i_cu.grid(row=0, column=2, sticky="ew", padx=(0, 10))
        _CrispText(i_cu, text="Unid.", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        self._sel_ins_un = _RoundedSelect(
            i_cu,
            options=[("g", "g")],
            selected_key="g",
            anchor_inside_top=True,
            max_rows=5,
        )
        self._sel_ins_un.pack(fill="x")
        self._selects.append(self._sel_ins_un)

        i_c2 = tk.Frame(row_add_ins, bg="#FFFFFF")
        i_c2.grid(row=0, column=3, sticky="ew", padx=(0, 10))
        _CrispText(i_c2, text="Aplicação no Custo", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        self._sel_ins_apl = _RoundedSelect(
            i_c2,
            options=[
                ("receita", "Na Receita / Massa (divide pelo rendimento)"),
                ("unidade", "Por Unidade / Forma (não divide)"),
            ],
            selected_key="receita",
            anchor_inside_top=True,
        )
        self._sel_ins_apl.pack(fill="x")
        self._selects.append(self._sel_ins_apl)

        i_c3 = tk.Frame(row_add_ins, bg="#FFFFFF")
        i_c3.grid(row=0, column=4, sticky="se")
        _PillButton(
            i_c3,
            text="+ Adicionar",
            font=_get_font(9.8, "bold"),
            fg="#FFFFFF",
            bg_hex=_EMERALD_ACCENT,
            hover_hex=_EMERALD_HOVER,
            parent_bg="#FFFFFF",
            radius=8,
            height=38,
            padx=18,
            min_width=116,
            command=self._on_add_insumo,
        ).pack(anchor="s")

        # Tabela Insumos
        tbl2_outer = tk.Frame(b2, bg="#FFFFFF", highlightbackground="#E2E8F0", highlightthickness=1)
        tbl2_outer.pack(fill="x", pady=(2, 12))

        ins_hdr = tk.Frame(tbl2_outer, bg="#FFFFFF", height=36)
        ins_hdr.pack(fill="x")
        ins_hdr.pack_propagate(False)
        ins_hdr.columnconfigure(0, weight=36, uniform="t2_cols")
        ins_hdr.columnconfigure(1, weight=22, uniform="t2_cols")
        ins_hdr.columnconfigure(2, weight=14, uniform="t2_cols")
        ins_hdr.columnconfigure(3, weight=16, uniform="t2_cols")
        ins_hdr.columnconfigure(4, weight=12, uniform="t2_cols")

        for col_i, (h_txt, anc, px) in enumerate([
            ("Insumo", "w", (14, 4)),
            ("Aplicação", "w", (8, 4)),
            ("Qtd.", "w", (8, 4)),
            ("Subtotal", "w", (8, 4)),
            ("Ação", "e", (4, 16)),
        ]):
            _CrispText(ins_hdr, text=h_txt, font=_get_font(8.8, "semibold"), fg="#64748B", bg="#FFFFFF").grid(
                row=0, column=col_i, sticky=anc, padx=px, pady=8
            )

        tk.Frame(tbl2_outer, bg="#E2E8F0", height=1).pack(fill="x")
        self._ins_rows_box = tk.Frame(tbl2_outer, bg="#FFFFFF")
        self._ins_rows_box.pack(fill="x")

        # Linha dos 4 Cards de Resumo (Custo da Receita / Untagem & Emb. / Custo Unitário Final / Margem Balcão)
        kpi_row = tk.Frame(b2, bg="#FFFFFF")
        kpi_row.pack(fill="x", pady=(2, 16))
        kpi_row.columnconfigure(0, weight=1, uniform="kpi_c")
        kpi_row.columnconfigure(1, weight=1, uniform="kpi_c")
        kpi_row.columnconfigure(2, weight=1, uniform="kpi_c")
        kpi_row.columnconfigure(3, weight=1, uniform="kpi_c")

        def _make_kpi_box(col_idx: int, title: str, val_fg: str = "#0B1B33", sub_txt: str = "", pad_r: int = 10):
            box = tk.Frame(kpi_row, bg="#FFFFFF", highlightbackground="#E2E8F0", highlightthickness=1)
            box.grid(row=0, column=col_idx, sticky="ew", padx=(0, pad_r))
            inner_k = tk.Frame(box, bg="#FFFFFF")
            inner_k.pack(fill="x", padx=14, pady=12)
            _CrispText(inner_k, text=title, font=_get_font(8.6), fg="#64748B", bg="#FFFFFF").pack(anchor="w")
            lbl_v = _CrispText(inner_k, text="R$ 0,00", font=_get_font(12.5, "bold"), fg=val_fg, bg="#FFFFFF")
            lbl_v.pack(anchor="w", pady=(3, 0))
            lbl_s = _CrispText(inner_k, text=sub_txt, font=_get_font(8.2), fg="#64748B", bg="#FFFFFF")
            lbl_s.pack(anchor="w", pady=(2, 0))
            return lbl_v, lbl_s

        self._lbl_custo_lote, self._sub_custo_lote = _make_kpi_box(0, "Custo da Receita (Massa)", "#0B1B33", "R$ 0,00 por unidade", pad_r=10)
        self._lbl_custo_extras, self._sub_custo_extras = _make_kpi_box(1, "Untagem / Embalagem", "#B45309", "Direto por unidade (1x)", pad_r=10)
        self._lbl_custo_unit, self._sub_custo_unit = _make_kpi_box(2, "Custo Unitário Final", "#0B1B33", "Massa + Untagem/Emb.", pad_r=10)
        self._lbl_margem_kpi, self._sub_margem_kpi = _make_kpi_box(3, "Margem (Balcão / Comum)", "#15803D", "Sobre preço de balcão", pad_r=0)

        # ── CARD 3: 3. Dados Fiscais NFC-e (MEI — CRT 4) ─────────────────────
        c3 = tk.Frame(wrap, bg="#DFDBD2", bd=0, highlightthickness=0)
        c3.pack(fill="x")
        c3_inner = tk.Frame(c3, bg="#FFFFFF", bd=0, highlightthickness=0)
        c3_inner.pack(fill="both", expand=True, padx=1, pady=1)
        b3 = tk.Frame(c3_inner, bg="#FFFFFF")
        b3.pack(fill="x", padx=22, pady=(16, 18))

        h3 = tk.Frame(b3, bg="#FFFFFF", cursor="hand2")
        h3.pack(fill="x", pady=(0, 4))
        h3_l = tk.Frame(h3, bg="#FFFFFF", cursor="hand2")
        h3_l.pack(side="left", fill="x", expand=True)
        lbl_fisc_t = _CrispText(
            h3_l,
            text="3. Dados Fiscais NFC-e (MEI · CRT = 4)",
            font=_get_font(12, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
            cursor="hand2",
        )
        lbl_fisc_t.pack(anchor="w")
        self._lbl_fisc_sub = _CrispText(
            h3_l,
            text="NCM 19059090 · CFOP 5102 · CSOSN 102 (padrão preenchido — clique para editar)",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
            cursor="hand2",
        )
        self._lbl_fisc_sub.pack(anchor="w", pady=(2, 0))

        h3_r = tk.Frame(h3, bg="#FFFFFF")
        h3_r.pack(side="right", anchor="n")

        self._btn_apply_fisc_cat = _PillButton(
            h3_r,
            text="Aplicar na categoria",
            font=_get_font(9.2, "semibold"),
            fg="#1D4ED8",
            bg_hex="#EFF6FF",
            hover_hex="#DBEAFE",
            parent_bg="#FFFFFF",
            border_hex="#BFDBFE",
            radius=8,
            height=34,
            padx=14,
            command=self._apply_fiscal_to_cat,
        )

        self._btn_toggle_fisc = _PillButton(
            h3_r,
            text="Editar ▾",
            font=_get_font(9.2, "semibold"),
            fg="#334155",
            bg_hex="#F8FAFC",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=34,
            padx=14,
            command=self._toggle_fiscal_section,
        )
        self._btn_toggle_fisc.pack(side="left")

        for _hw in (h3, h3_l, lbl_fisc_t, self._lbl_fisc_sub):
            _hw.bind("<Button-1>", lambda _e: self._toggle_fiscal_section())

        self._fisc_body = tk.Frame(b3, bg="#FFFFFF")

        row_f1 = tk.Frame(self._fisc_body, bg="#FFFFFF")
        row_f1.pack(fill="x", pady=(6, 10))
        row_f1.columnconfigure((0, 1, 2), weight=1, uniform="fisc_r1")

        def _make_fisc_cell(parent, col: int, label_txt: str, pad_r: int = 12):
            cell = tk.Frame(parent, bg="#FFFFFF")
            cell.grid(row=0, column=col, sticky="ew", padx=(0, pad_r))
            _CrispText(cell, text=label_txt, font=_get_font(9, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 5))
            return cell

        f_c0 = _make_fisc_cell(row_f1, 0, "NCM (8 dígitos) *")
        self._inp_ncm = _RoundedEntry(f_c0, placeholder="19059090", initial="19059090")
        self._inp_ncm.pack(fill="x")

        f_c1 = _make_fisc_cell(row_f1, 1, "CFOP (MEI CRT 4) *")
        self._sel_cfop = _RoundedSelect(f_c1, options=CRT4_CFOP_OPTIONS, selected_key="5102", anchor_inside_top=True)
        self._sel_cfop.pack(fill="x")
        self._selects.append(self._sel_cfop)

        f_c2 = _make_fisc_cell(row_f1, 2, "CSOSN (MEI CRT 4) *", pad_r=0)
        self._sel_csosn = _RoundedSelect(f_c2, options=CRT4_CSOSN_OPTIONS, selected_key="102", anchor_inside_top=True)
        self._sel_csosn.pack(fill="x")
        self._selects.append(self._sel_csosn)

        row_f2 = tk.Frame(self._fisc_body, bg="#FFFFFF")
        row_f2.pack(fill="x", pady=(0, 8))
        row_f2.columnconfigure((0, 1, 2), weight=1, uniform="fisc_r2")

        f2_c0 = _make_fisc_cell(row_f2, 0, "Origem da Mercadoria")
        self._sel_origem = _RoundedSelect(f2_c0, options=ORIGEM_MERCADORIA_OPTIONS, selected_key="0", anchor_inside_top=True)
        self._sel_origem.pack(fill="x")
        self._selects.append(self._sel_origem)

        f2_c1 = _make_fisc_cell(row_f2, 1, "Unidade Tributável")
        self._sel_un_trib = _RoundedSelect(f2_c1, options=UNIDADE_TRIB_OPTIONS, selected_key="UN", anchor_inside_top=True)
        self._sel_un_trib.pack(fill="x")
        self._selects.append(self._sel_un_trib)

        f2_c2 = _make_fisc_cell(row_f2, 2, "CEST (opcional — 7 dígitos)", pad_r=0)
        self._inp_cest = _RoundedEntry(f2_c2, placeholder="Opcional (ex.: 1705600)")
        self._inp_cest.pack(fill="x")

        self._fisc_sep = tk.Frame(b3, bg="#EEF2F6", height=1)
        self._fisc_sep.pack(fill="x", pady=(10, 12))

        # Rodapé de Ações do Formulário
        foot = tk.Frame(b3, bg="#FFFFFF")
        foot.pack(fill="x", pady=(0, 2))

        self._btn_excluir = _PillButton(
            foot,
            text="Excluir Produto",
            font=_get_font(9.5, "semibold"),
            fg="#DC2626",
            bg_hex="#FFFFFF",
            hover_hex="#FEF2F2",
            parent_bg="#FFFFFF",
            border_hex="#FCA5A5",
            radius=8,
            height=38,
            padx=16,
            command=self._on_delete,
        )

        self._btn_toggle_ativo = _PillButton(
            foot,
            text="Desativar Produto",
            font=_get_font(9.5, "semibold"),
            fg="#B91C1C",
            bg_hex="#FEF2F2",
            hover_hex="#FEE2E2",
            parent_bg="#FFFFFF",
            border_hex="#FECACA",
            radius=8,
            height=38,
            padx=16,
            command=self._toggle_prod_ativo,
        )
        self._btn_toggle_ativo.pack(side="left", padx=(0, 8))

        self._btn_salvar = _PillButton(
            foot,
            text="Salvar Produto",
            font=_get_font(9.8, "bold"),
            fg="#FFFFFF",
            bg_hex=_EMERALD_ACCENT,
            hover_hex=_EMERALD_HOVER,
            parent_bg="#FFFFFF",
            radius=8,
            height=38,
            padx=20,
            command=self._on_save,
        )
        self._btn_salvar.pack(side="right", padx=(10, 0))

        self._btn_cancelar = _PillButton(
            foot,
            text="Cancelar",
            font=_get_font(9.8, "semibold"),
            fg="#1E293B",
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=38,
            padx=18,
            command=self.close,
        )
        self._btn_cancelar.pack(side="right")

    def bind_all_scroll(self, target_cv):
        def _mw(ev):
            try:
                if not target_cv.winfo_exists() or not target_cv.winfo_ismapped():
                    return
                for sel in self._selects:
                    if sel._open:
                        return
                rx, ry = target_cv.winfo_rootx(), target_cv.winfo_rooty()
                rw, rh = target_cv.winfo_width(), target_cv.winfo_height()
                if rx <= ev.x_root <= rx + rw and ry <= ev.y_root <= ry + rh:
                    if scroll_canvas_wheel(target_cv, ev, step_scale=0.45, sync_idle=False):
                        return "break"
            except Exception:
                pass
        self._mw_handler = _mw
        self._mw_bind_id = None

        def _attach(_e=None):
            if self._mw_bind_id is None:
                try:
                    self._mw_bind_id = self.winfo_toplevel().bind("<MouseWheel>", _mw, add="+")
                except Exception:
                    pass

        def _detach(_e=None):
            if self._mw_bind_id is not None:
                try:
                    self.winfo_toplevel().unbind("<MouseWheel>", self._mw_bind_id)
                except Exception:
                    pass
                self._mw_bind_id = None

        target_cv.bind("<Map>", _attach, add="+")
        target_cv.bind("<Unmap>", _detach, add="+")
        target_cv.bind("<Destroy>", _detach, add="+")
        _attach()

    def _on_cv_configure(self, event):
        if event.width > 120 and abs(event.width - self._last_cv_w) >= 2:
            self._last_cv_w = event.width
            self._cv.itemconfig(self._win_id, width=event.width)
            self._close_all_selects()

    def _close_all_selects(self):
        for sel in self._selects:
            sel.close_popup()

    def load_product(self, prod: dict | None = None):
        self._close_all_selects()
        self._editing_prod = dict(prod) if prod else None
        is_edit = self._editing_prod is not None

        # Carregar categorias de produtos reais
        prod_cats = [c for c in get_categorias(force_reload=True) if c.get("id") != "todos"]
        cat_opts = [(str(c["nome"]).strip().upper(), _format_cat_display(c["nome"])) for c in prod_cats]
        if not cat_opts:
            cat_opts = [("PANIFICADORA", "Panificadora")]

        cur_cat = str((prod or {}).get("categoria") or cat_opts[0][0]).strip().upper()
        if all(k != cur_cat for k, _ in cat_opts):
            cat_opts.append((cur_cat, _format_cat_display(cur_cat)))
        self._sel_prod_cat.set_options(cat_opts, selected_key=cur_cat)

        # Carregar categorias de clientes reais
        cli_cats = get_cliente_categorias(force_reload=True)
        cli_opts = [(c, c) for c in (cli_cats or ["Varejo"])]
        self._sel_cli_cat.set_options(cli_opts, selected_key=cli_opts[0][0])

        # Carregar apenas itens cadastrados na categoria "Insumo" para o seletor de produto
        insumos_db = get_all_insumos(force_reload=True)
        self._insumos_catalog = {i["id"]: i for i in insumos_db}
        insumos_only = sorted(
            [
                i for i in insumos_db
                if str(i.get("categoria") or "Insumo").strip().casefold() == "insumo"
            ],
            key=lambda x: (_norm_text(x.get("nome", "")), str(x.get("nome", "")).casefold()),
        )
        ins_opts = [(i["id"], f"{i['nome']} ({i['unidade']})") for i in insumos_only]
        if not ins_opts:
            ins_opts = [("", "Nenhum insumo cadastrado")]
        self._sel_insumo.set_options(ins_opts, selected_key=ins_opts[0][0])
        self._on_insumo_select_change()

        if is_edit:
            cod_disp = _format_prod_code(self._editing_prod)
            self._lbl_badge_mode.set_style(text=f"Editando {cod_disp}")
            self._inp_nome.set(str(self._editing_prod.get("nome_curto") or self._editing_prod.get("nome") or ""))
            self._inp_codigo.set(cod_disp)

            modo = str(self._editing_prod.get("rendimento_modo") or "unidades").strip().lower()
            if modo not in ("unidades", "peso"):
                modo = "unidades"
            self._sel_rend_modo.set(modo)
            rend_val = float(self._editing_prod.get("rendimento_lote", 1.0) or 1.0)
            self._inp_rend.set(_format_qty_num(rend_val))
            peso_rec = float(self._editing_prod.get("peso_receita_g") or 0.0)
            peso_un = float(self._editing_prod.get("peso_unidade_g") or 0.0)
            self._inp_peso_rec.set(_format_qty_num(peso_rec) if peso_rec > 0 else "")
            self._inp_peso_un.set(_format_qty_num(peso_un) if peso_un > 0 else "")

            self._balcao_preco = float(self._editing_prod.get("preco", 0.0) or 0.0)

            precos_cat = self._editing_prod.get("precos_categorias") or {}
            self._cat_tiers = sorted(
                [
                    {"categoria": k, "preco": float(v or 0.0)}
                    for k, v in precos_cat.items()
                    if str(k).strip()
                ],
                key=lambda x: _norm_text(x.get("categoria", "")),
            )
            self._insumos_used = sorted(
                [
                    {
                        **dict(x),
                        "aplicacao": str(x.get("aplicacao") or "receita").strip().lower()
                        if str(x.get("aplicacao") or "receita").strip().lower() in ("receita", "unidade")
                        else "receita",
                    }
                    for x in (self._editing_prod.get("insumos") or [])
                    if isinstance(x, dict)
                ],
                key=lambda x: (_norm_text(x.get("nome", "")), str(x.get("aplicacao", ""))),
            )
            self._btn_toggle_ativo.pack_forget()
            self._btn_toggle_ativo.pack(side="left", padx=(0, 8))
            self._btn_excluir.pack(side="left")
            self._set_prod_ativo_ui(bool(self._editing_prod.get("ativo", True)))
        else:
            self._lbl_badge_mode.set_style(text="Novo cadastro")
            self._inp_nome.set("")
            next_num = max([int(p.get("codigo") or p.get("id") or 0) for p in get_all_produtos(force_reload=True) if str(p.get("codigo") or p.get("id") or "").isdigit()] or [0]) + 1
            self._inp_codigo.set(f"PRD-{next_num:03d}")
            self._sel_rend_modo.set("unidades")
            self._inp_rend.set("1")
            self._inp_peso_rec.set("")
            self._inp_peso_un.set("")
            self._balcao_preco = 0.0
            self._cat_tiers = []
            self._insumos_used = []
            self._btn_excluir.pack_forget()
            self._btn_toggle_ativo.pack(side="left")
            self._set_prod_ativo_ui(True)

        self._sel_ins_apl.set("receita")
        fisc_vals = get_produto_fiscal(self._editing_prod)
        self._inp_ncm.set(fisc_vals.get("ncm") or "19059090")
        self._sel_cfop.set(fisc_vals.get("cfop") or "5102")
        self._sel_csosn.set(fisc_vals.get("csosn") or "102")
        self._sel_origem.set(fisc_vals.get("origem") or "0")
        self._sel_un_trib.set(fisc_vals.get("unidade_tributavel") or "UN")
        self._inp_cest.set(fisc_vals.get("cest") or "")
        self._toggle_fiscal_section(False)
        self._inp_tier_preco.set("")
        self._inp_ins_qtd.set("")
        self._update_rendimento_ui()
        self._render_tiers_table()
        self._render_insumos_table()
        self._recalc_all()
        self._cv.yview_moveto(0.0)
        self.after(30, self._inp_nome.focus_input)

    def _set_prod_ativo_ui(self, ativo: bool):
        self._prod_ativo = bool(ativo)
        if hasattr(self, "_status_pill_cv") and self._status_pill_cv.winfo_exists():
            cv = self._status_pill_cv
            pw, ph = 102, 26
            fill_c = "#ECFDF5" if self._prod_ativo else "#FEF2F2"
            bd_c = "#A7F3D0" if self._prod_ativo else "#FECACA"
            fg_c = "#15803D" if self._prod_ativo else "#B91C1C"
            txt = "Ativo (venda)" if self._prod_ativo else "Desativado"
            im = _make_box_img(pw, ph, 13, _hex_to_rgba(fill_c), _hex_to_rgba(bd_c), 1.0, master=cv)
            cv._bg_ref = im
            cv.delete("all")
            cv.create_image(0, 0, image=im, anchor="nw")
            cv.create_oval(10, 10, 16, 16, fill=fg_c, outline="")
            cv.create_text(22, ph // 2 - 0.5, text=txt, font=_get_font(8.6, "bold"), fill=fg_c, anchor="w")
        if hasattr(self, "_btn_toggle_ativo") and self._btn_toggle_ativo.winfo_exists():
            if self._prod_ativo:
                self._btn_toggle_ativo.set_style(
                    text="Desativar Produto",
                    fg="#B91C1C",
                    bg_hex="#FEF2F2",
                    hover_hex="#FEE2E2",
                    border_hex="#FECACA",
                )
            else:
                self._btn_toggle_ativo.set_style(
                    text="Reativar Produto",
                    fg="#15803D",
                    bg_hex="#ECFDF5",
                    hover_hex="#D1FAE5",
                    border_hex="#A7F3D0",
                )

    def _toggle_prod_ativo(self):
        new_state = not bool(getattr(self, "_prod_ativo", True))
        self._set_prod_ativo_ui(new_state)
        if self._editing_prod is not None and self._editing_prod.get("id") is not None:
            upd = set_produto_ativo(self._editing_prod.get("id"), new_state)
            if upd is not None:
                self._editing_prod["ativo"] = new_state
                if self._admin is not None:
                    self._admin._notify_balcao_refresh()
                if self._list_view is not None:
                    self._list_view.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                nome_lbl = self._editing_prod.get("nome_curto") or self._editing_prod.get("nome") or "Produto"
                self._app.show_toast(
                    f"Produto '{nome_lbl}' reativado para vendas!"
                    if new_state else
                    f"Produto '{nome_lbl}' desativado (não aparecerá nas vendas)."
                )

    def _on_rend_modo_change(self):
        self._update_rendimento_ui()
        self._recalc_all()

    def _update_rendimento_ui(self):
        if not hasattr(self, "_rend_un_box"):
            return
        modo = self._sel_rend_modo.get()
        if modo == "peso":
            self._rend_un_box.pack_forget()
            self._rend_peso_box.pack(fill="x")
        else:
            self._rend_peso_box.pack_forget()
            self._rend_un_box.pack(fill="x")
        if hasattr(self, "_sync_c1"):
            self._sync_c1()

    def _get_effective_rendimento(self) -> tuple[float, bool]:
        modo = self._sel_rend_modo.get() if hasattr(self, "_sel_rend_modo") else "unidades"
        if modo == "peso":
            peso_rec = _parse_num_br(self._inp_peso_rec.get(), 0.0)
            peso_un = _parse_num_br(self._inp_peso_un.get(), 0.0)
            if peso_rec > 0 and peso_un > 0:
                return max(0.01, peso_rec / peso_un), True
            return 1.0, False
        rend = _parse_num_br(self._inp_rend.get(), 0.0)
        if rend > 0:
            return max(0.01, rend), True
        return 1.0, False

    def _render_tiers_table(self):
        for ch in self._tiers_rows_box.winfo_children():
            ch.destroy()

        def _make_tier_row(row_idx: int, name: str, tipo: str, preco_val: float, is_default: bool):
            row = tk.Frame(self._tiers_rows_box, bg="#FFFFFF", height=50)
            row.pack(fill="x")
            row.pack_propagate(False)
            row.columnconfigure(0, weight=32, uniform="t1_cols")
            row.columnconfigure(1, weight=20, uniform="t1_cols")
            row.columnconfigure(2, weight=24, uniform="t1_cols")
            row.columnconfigure(3, weight=12, uniform="t1_cols")
            row.columnconfigure(4, weight=12, uniform="t1_cols")

            _CrispText(
                row, text=name, font=_get_font(9.5, "bold" if is_default else "semibold"), fg="#0B1B33", bg="#FFFFFF"
            ).grid(row=0, column=0, sticky="w", padx=(14, 4), pady=12)

            _CrispText(
                row, text=tipo, font=_get_font(9.2), fg="#475569", bg="#FFFFFF"
            ).grid(row=0, column=1, sticky="w", padx=(8, 4), pady=12)

            p_wrap = tk.Frame(row, bg="#FFFFFF")
            p_wrap.grid(row=0, column=2, sticky="w", padx=(8, 4), pady=7)
            val_txt = f"R$ {preco_val:.2f}".replace(".", ",")

            if is_default:
                def _on_balcao_change(v_str):
                    self._balcao_preco = max(0.0, _parse_num_br(v_str, 0.0))
                    self._recalc_all()
                p_ent = _RoundedEntry(p_wrap, initial=val_txt, height=34, width=136, radius=7, on_change=_on_balcao_change)
                p_ent.pack(anchor="w")
                self._balcao_entry = p_ent
            else:
                def _on_tier_change(v_str, idx=row_idx):
                    if 0 <= idx < len(self._cat_tiers):
                        self._cat_tiers[idx]["preco"] = max(0.0, _parse_num_br(v_str, 0.0))
                        self._recalc_all()
                p_ent = _RoundedEntry(p_wrap, initial=val_txt, height=34, width=136, radius=7, on_change=_on_tier_change)
                p_ent.pack(anchor="w")

            badge = _MarginBadge(row, bg_outer="#FFFFFF")
            badge.grid(row=0, column=3, sticky="w", padx=(8, 4), pady=12)

            if is_default:
                self._balcao_badge = badge
                _CrispText(
                    row, text="Padrão", font=_get_font(9), fg="#64748B", bg="#FFFFFF"
                ).grid(row=0, column=4, sticky="e", padx=(4, 16), pady=12)
            else:
                self._cat_tiers[row_idx]["entry"] = p_ent
                self._cat_tiers[row_idx]["badge"] = badge
                act = tk.Label(
                    row, text="Remover", font=_get_font(9, "semibold"),
                    fg="#DC2626", bg="#FFFFFF", cursor="hand2", padx=4,
                )
                act.grid(row=0, column=4, sticky="e", padx=(4, 14), pady=12)
                act.bind("<Enter>", lambda _e, w=act: w.configure(fg="#B91C1C"))
                act.bind("<Leave>", lambda _e, w=act: w.configure(fg="#DC2626"))
                act.bind("<Button-1>", lambda _e, idx=row_idx: self._on_remove_tier(idx))

            if row_idx < len(self._cat_tiers) - 1 or (is_default and len(self._cat_tiers) > 0):
                tk.Frame(self._tiers_rows_box, bg="#EEF2F6", height=1).pack(fill="x")

        _make_tier_row(-1, "Balcão (Cliente Comum)", "Cliente Comum", self._balcao_preco, True)
        for idx, tier in enumerate(self._cat_tiers):
            _make_tier_row(idx, tier["categoria"], "Categoria de Cliente", tier["preco"], False)
        if hasattr(self, "_sync_c1"):
            self._sync_c1()

    def _render_insumos_table(self):
        for ch in self._ins_rows_box.winfo_children():
            ch.destroy()

        if not self._insumos_used:
            empty = tk.Frame(self._ins_rows_box, bg="#FFFFFF", height=44)
            empty.pack(fill="x")
            empty.pack_propagate(False)
            _CrispText(
                empty,
                text="Sem insumos adicionados.",
                font=_get_font(9.2),
                fg="#64748B",
                bg="#FFFFFF",
            ).place(relx=0.5, rely=0.5, anchor="center")
            if hasattr(self, "_sync_c2"):
                self._sync_c2()
            return

        for idx, ins in enumerate(self._insumos_used):
            row = tk.Frame(self._ins_rows_box, bg="#FFFFFF", height=46)
            row.pack(fill="x")
            row.pack_propagate(False)
            row.columnconfigure(0, weight=36, uniform="t2_cols")
            row.columnconfigure(1, weight=22, uniform="t2_cols")
            row.columnconfigure(2, weight=14, uniform="t2_cols")
            row.columnconfigure(3, weight=16, uniform="t2_cols")
            row.columnconfigure(4, weight=12, uniform="t2_cols")

            apl = str(ins.get("aplicacao") or "receita").strip().lower()
            nome_disp = f"{ins.get('nome', '')} ({ins.get('unidade', 'g')})"
            qtd_disp = f"{_format_qty_num(float(ins.get('quantidade', 0.0)))} {ins.get('unidade', 'g')}"
            sub_disp = _format_brl(float(ins.get("subtotal", 0.0)))
            if apl == "unidade":
                sub_disp = f"{sub_disp} / un"

            _CrispText(row, text=nome_disp, font=_get_font(9.5, "semibold"), fg="#0B1B33", bg="#FFFFFF").grid(
                row=0, column=0, sticky="w", padx=(14, 4), pady=12
            )
            _AplicacaoBadge(row, aplicacao=apl, bg_outer="#FFFFFF").grid(
                row=0, column=1, sticky="w", padx=(8, 4), pady=11
            )
            _CrispText(row, text=qtd_disp, font=_get_font(9.5), fg="#334155", bg="#FFFFFF").grid(
                row=0, column=2, sticky="w", padx=(8, 4), pady=12
            )
            _CrispText(row, text=sub_disp, font=_get_font(9.5, "semibold"), fg="#0B1B33", bg="#FFFFFF").grid(
                row=0, column=3, sticky="w", padx=(8, 4), pady=12
            )

            act = tk.Label(
                row, text="Remover", font=_get_font(9, "semibold"),
                fg="#DC2626", bg="#FFFFFF", cursor="hand2", padx=4,
            )
            act.grid(row=0, column=4, sticky="e", padx=(4, 14), pady=12)
            act.bind("<Enter>", lambda _e, w=act: w.configure(fg="#B91C1C"))
            act.bind("<Leave>", lambda _e, w=act: w.configure(fg="#DC2626"))
            act.bind("<Button-1>", lambda _e, i=idx: self._on_remove_insumo(i))

            if idx < len(self._insumos_used) - 1:
                tk.Frame(self._ins_rows_box, bg="#EEF2F6", height=1).pack(fill="x")
        if hasattr(self, "_sync_c2"):
            self._sync_c2()

    def _recalc_all(self):
        if not hasattr(self, "_lbl_custo_lote"):
            return
        rend, rend_valid = self._get_effective_rendimento()
        modo = self._sel_rend_modo.get() if hasattr(self, "_sel_rend_modo") else "unidades"

        if modo == "peso" and hasattr(self, "_lbl_rend_peso_info"):
            p_rec = _parse_num_br(self._inp_peso_rec.get(), 0.0)
            p_un = _parse_num_br(self._inp_peso_un.get(), 0.0)
            if p_rec > 0 and p_un > 0:
                rend_fmt = f"{rend:.2f}".replace(".", ",")
                self._peso_res_pill.configure(bg="#F0FDF4", highlightbackground="#BBF7D0")
                self._lbl_rend_peso_info.configure(
                    text=f"{rend_fmt} un  ({_format_qty_num(p_rec)} g ÷ {_format_qty_num(p_un)} g)",
                    bg="#F0FDF4",
                    fg="#15803D",
                )
            else:
                self._peso_res_pill.configure(bg="#FFFBEB", highlightbackground="#FDE68A")
                self._lbl_rend_peso_info.configure(
                    text="Informe peso da receita e da forma (> 0)",
                    bg="#FFFBEB",
                    fg="#B45309",
                )
        elif hasattr(self, "_lbl_rend_un_info"):
            if rend_valid:
                self._lbl_rend_un_info.configure(
                    text=f"Receita rende {_format_qty_num(rend)} {'unidade' if abs(rend - 1.0) < 1e-6 else 'unidades'}",
                    fg="#475569",
                )
            else:
                self._lbl_rend_un_info.configure(text="Informe um rendimento maior que zero", fg="#DC2626")

        costs = compute_product_costs(self._insumos_used, rend)
        custo_receita = costs["custo_receita_lote"]
        custo_massa_un = costs["custo_massa_unitario"]
        custo_extras_un = costs["custo_extras_unidade"]
        custo_unit = costs["custo_unitario"]

        rend_disp = f"{rend:.2f}".replace(".", ",")
        self._lbl_custo_lote.set_style(text=_format_brl(custo_receita))
        self._sub_custo_lote.set_style(text=f"{_format_brl(custo_massa_un)} / un (÷ {rend_disp})")
        self._lbl_custo_extras.set_style(text=_format_brl(custo_extras_un))
        self._sub_custo_extras.set_style(text="Direto por unidade (1x)")
        self._lbl_custo_unit.set_style(text=_format_brl(custo_unit))
        self._sub_custo_unit.set_style(text="Massa + Untagem/Emb.")

        m_balcao = _calc_margin_pct(self._balcao_preco, custo_unit)
        if hasattr(self, "_balcao_badge"):
            self._balcao_badge.set_pct(m_balcao)
        self._lbl_margem_kpi.set_style(
            text=_format_pct_br(m_balcao),
            fg="#DC2626" if m_balcao < -0.01 else "#15803D",
        )

        for tier in self._cat_tiers:
            badge = tier.get("badge")
            if badge is not None:
                badge.set_pct(_calc_margin_pct(float(tier.get("preco", 0.0) or 0.0), custo_unit))

    def _sync_tier_inputs(self):
        if hasattr(self, "_balcao_entry") and self._balcao_entry.winfo_exists():
            self._balcao_preco = max(0.0, _parse_num_br(self._balcao_entry.get(), self._balcao_preco))
        for t in self._cat_tiers:
            t_ent = t.get("entry")
            if t_ent is not None and t_ent.winfo_exists():
                t["preco"] = max(0.0, _parse_num_br(t_ent.get(), float(t.get("preco", 0.0) or 0.0)))

    def _on_add_tier(self):
        self._sync_tier_inputs()
        cat_name = self._sel_cli_cat.get().strip()
        if not cat_name:
            return
        preco = _parse_num_br(self._inp_tier_preco.get(), -1.0)
        if preco < 0:
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Informe um preço válido para a categoria.")
            else:
                messagebox.showwarning("Preço por Categoria", "Informe um preço válido para a categoria.")
            self._inp_tier_preco.focus_input()
            return

        updated = False
        for tier in self._cat_tiers:
            if tier["categoria"].casefold() == cat_name.casefold():
                tier["preco"] = round(preco, 2)
                updated = True
                break
        if not updated:
            self._cat_tiers.append({"categoria": cat_name, "preco": round(preco, 2)})
        self._cat_tiers.sort(key=lambda x: _norm_text(x.get("categoria", "")))

        self._inp_tier_preco.set("")
        self._render_tiers_table()
        self._recalc_all()
        if hasattr(self, "_cv") and self._cv.winfo_exists():
            self._cv.update_idletasks()
            self._cv.configure(scrollregion=self._cv.bbox("all"))

    def _on_remove_tier(self, idx: int):
        self._sync_tier_inputs()
        if 0 <= idx < len(self._cat_tiers):
            self._cat_tiers.pop(idx)
            self._render_tiers_table()
            self._recalc_all()

    def _on_insumo_select_change(self):
        if not hasattr(self, "_sel_ins_un"):
            return
        ins_id = self._sel_insumo.get() if hasattr(self, "_sel_insumo") else ""
        ins_meta = getattr(self, "_insumos_catalog", {}).get(ins_id)
        base_un = str((ins_meta or {}).get("unidade") or "un").strip() or "un"
        u_opts = _compatible_units(base_un)
        self._sel_ins_un.set_options(u_opts, selected_key=u_opts[0][0])

    def _on_add_insumo(self):
        ins_id = self._sel_insumo.get()
        ins_meta = self._insumos_catalog.get(ins_id)
        if not ins_meta:
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Cadastre um item na categoria Insumo primeiro.")
            return
        qtd = _parse_num_br(self._inp_ins_qtd.get(), 0.0)
        if qtd <= 0:
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Informe a quantidade usada do insumo.")
            else:
                messagebox.showwarning("Insumo", "Informe a quantidade usada do insumo.")
            self._inp_ins_qtd.focus_input()
            return

        apl = str(self._sel_ins_apl.get() or "receita").strip().lower()
        if apl not in ("receita", "unidade"):
            apl = "receita"

        base_un = str(ins_meta.get("unidade") or "g").strip() or "g"
        used_un = str(self._sel_ins_un.get() or base_un).strip() or base_un
        factor = _unit_conversion_factor(used_un, base_un)
        cu_base = float(ins_meta.get("custo_unitario", 0.0) or 0.0)
        cu_eff = round(cu_base * factor, 6)

        merged = False
        for cur in self._insumos_used:
            cur_apl = str(cur.get("aplicacao") or "receita").strip().lower()
            cur_un = str(cur.get("unidade") or base_un).strip()
            if cur.get("insumo_id") == ins_id and cur_apl == apl and cur_un == used_un:
                cur["quantidade"] = round(float(cur.get("quantidade", 0.0)) + qtd, 4)
                cur["custo_unitario"] = cu_eff
                cur["subtotal"] = round(cur["quantidade"] * cu_eff, 4)
                merged = True
                break
        if not merged:
            self._insumos_used.append({
                "insumo_id": ins_id,
                "nome": ins_meta["nome"],
                "unidade": used_un,
                "aplicacao": apl,
                "quantidade": round(qtd, 4),
                "custo_unitario": cu_eff,
                "subtotal": round(qtd * cu_eff, 4),
            })
        self._insumos_used.sort(key=lambda x: (_norm_text(x.get("nome", "")), str(x.get("aplicacao", ""))))

        self._inp_ins_qtd.set("")
        self._render_insumos_table()
        self._recalc_all()

    def _on_remove_insumo(self, idx: int):
        if 0 <= idx < len(self._insumos_used):
            self._insumos_used.pop(idx)
            self._render_insumos_table()
            self._recalc_all()

    def _refresh_fiscal_summary_label(self):
        if not hasattr(self, "_lbl_fisc_sub"):
            return
        ncm = (self._inp_ncm.get().strip() or "19059090") if hasattr(self, "_inp_ncm") else "19059090"
        cfop = (self._sel_cfop.get().strip() or "5102") if hasattr(self, "_sel_cfop") else "5102"
        csosn = (self._sel_csosn.get().strip() or "102") if hasattr(self, "_sel_csosn") else "102"
        if self._fiscal_expanded:
            txt = f"Padrão bolos preenchido (NCM {ncm} · CFOP {cfop} · CSOSN {csosn}) — ajuste abaixo se necessário"
        else:
            txt = f"NCM {ncm} · CFOP {cfop} · CSOSN {csosn} (padrão preenchido — clique para editar)"
        self._lbl_fisc_sub.set_style(text=txt)

    def _toggle_fiscal_section(self, open_flag: bool | None = None):
        target = (not self._fiscal_expanded) if open_flag is None else bool(open_flag)
        self._close_all_selects()
        self._fiscal_expanded = target
        if target:
            self._btn_apply_fisc_cat.pack(side="left", padx=(0, 8), before=self._btn_toggle_fisc)
            self._btn_toggle_fisc.set_style(
                text="Fechar ▴",
                fg="#1E293B",
                bg_hex="#F1F5F9",
                hover_hex="#E2E8F0",
                border_hex="#CBD5E1",
            )
            self._fisc_body.pack(fill="x", pady=(8, 4), before=self._fisc_sep)
            for ctrl in (self._inp_ncm, self._sel_cfop, self._sel_csosn, self._sel_origem, self._sel_un_trib, self._inp_cest):
                if hasattr(ctrl, "_redraw"):
                    try:
                        ctrl.after(10, ctrl._redraw)
                    except Exception:
                        pass
        else:
            self._fisc_body.pack_forget()
            self._btn_apply_fisc_cat.pack_forget()
            self._btn_toggle_fisc.set_style(
                text="Editar ▾",
                fg="#334155",
                bg_hex="#F8FAFC",
                hover_hex="#F1F5F9",
                border_hex="#CBD5E1",
            )
        self._refresh_fiscal_summary_label()
        if hasattr(self, "_cv") and hasattr(self._cv, "refresh_scrollregion"):
            self._cv.update_idletasks()
            self._cv.refresh_scrollregion()

    def _collect_fiscal_inputs(self, show_errors: bool = True) -> dict | None:
        ncm_d = "".join(ch for ch in self._inp_ncm.get() if ch.isdigit())
        cest_d = "".join(ch for ch in self._inp_cest.get() if ch.isdigit())
        cfop_d = "".join(ch for ch in self._sel_cfop.get() if ch.isdigit())
        csosn_d = "".join(ch for ch in self._sel_csosn.get() if ch.isdigit())
        orig_d = self._sel_origem.get().strip() or "0"
        un_trib = self._sel_un_trib.get().strip().upper() or "UN"
        if show_errors:
            if len(ncm_d) != 8:
                self._toggle_fiscal_section(True)
                messagebox.showwarning(
                    "Dados Fiscais NFC-e",
                    "Informe o NCM com 8 dígitos (para bolos/confeitaria, use 19059090).",
                    parent=self.winfo_toplevel(),
                )
                self._inp_ncm.focus_input()
                return None
            if cest_d and len(cest_d) != 7:
                self._toggle_fiscal_section(True)
                messagebox.showwarning(
                    "Dados Fiscais NFC-e",
                    "O CEST deve ter 7 dígitos ou ficar em branco.",
                    parent=self.winfo_toplevel(),
                )
                self._inp_cest.focus_input()
                return None
        return normalize_produto_fiscal({
            "ncm": ncm_d,
            "cfop": cfop_d,
            "csosn": csosn_d,
            "cest": cest_d,
            "origem": orig_d,
            "unidade_tributavel": un_trib,
        })

    def _apply_fiscal_to_cat(self):
        fisc = self._collect_fiscal_inputs(show_errors=True)
        if not fisc:
            return
        cat_upper = self._sel_prod_cat.get().strip().upper() or "PANIFICADORA"
        cat_disp = _format_cat_display(cat_upper)
        if not messagebox.askyesno(
            "Aplicar dados fiscais na categoria",
            f"Aplicar NCM {fisc['ncm']}, CFOP {fisc['cfop']} e CSOSN {fisc['csosn']} em todos os produtos da categoria '{cat_disp}'?",
            parent=self.winfo_toplevel(),
        ):
            return
        qtd = apply_fiscal_to_categoria(cat_upper, fisc)
        self._list_view.refresh_data()
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(f"Dados fiscais aplicados a {qtd} produto(s) de {cat_disp}!")

    def _on_save(self):
        nome = self._inp_nome.get().strip()
        if not nome:
            messagebox.showwarning("Cadastro de Produto", "Informe o Nome do Produto.", parent=self.winfo_toplevel())
            self._inp_nome.focus_input()
            return

        modo = self._sel_rend_modo.get() if hasattr(self, "_sel_rend_modo") else "unidades"
        peso_rec = 0.0
        peso_un = 0.0
        if modo == "peso":
            peso_rec = _parse_num_br(self._inp_peso_rec.get(), 0.0)
            peso_un = _parse_num_br(self._inp_peso_un.get(), 0.0)
            if peso_rec <= 0:
                messagebox.showwarning("Cadastro de Produto", "Informe o Peso Total da Receita (g) maior que zero.", parent=self.winfo_toplevel())
                self._inp_peso_rec.focus_input()
                return
            if peso_un <= 0:
                messagebox.showwarning("Cadastro de Produto", "Informe a Massa por Forma / Unidade (g) maior que zero.", parent=self.winfo_toplevel())
                self._inp_peso_un.focus_input()
                return
            rend = max(0.01, peso_rec / peso_un)
        else:
            rend = _parse_num_br(self._inp_rend.get(), 0.0)
            if rend <= 0:
                messagebox.showwarning("Cadastro de Produto", "Rendimento por Lote deve ser maior que zero.", parent=self.winfo_toplevel())
                self._inp_rend.focus_input()
                return

        raw_cod = self._inp_codigo.get().strip().upper()
        cat_upper = self._sel_prod_cat.get().strip().upper() or "PANIFICADORA"
        costs = compute_product_costs(self._insumos_used, rend)
        custo_lote = costs["custo_lote"]
        custo_unit = costs["custo_unitario"]

        if hasattr(self, "_balcao_entry") and self._balcao_entry.winfo_exists():
            self._balcao_preco = max(0.0, _parse_num_br(self._balcao_entry.get(), self._balcao_preco))

        precos_cat = {}
        for t in self._cat_tiers:
            t_ent = t.get("entry")
            val_t = _parse_num_br(t_ent.get(), float(t.get("preco", 0.0) or 0.0)) if (t_ent is not None and t_ent.winfo_exists()) else float(t.get("preco", 0.0) or 0.0)
            precos_cat[t["categoria"]] = round(max(0.0, val_t), 2)

        fisc_vals = self._collect_fiscal_inputs(show_errors=True)
        if not fisc_vals:
            return

        payload = dict(self._editing_prod or {})
        is_edit = self._editing_prod is not None

        # Preserva formato numérico padrão ou código customizado (ex.: BOL-001)
        codigo_num = payload.get("codigo")
        codigo_exib = ""
        if raw_cod:
            if raw_cod.startswith("PRD-") and raw_cod[4:].isdigit():
                codigo_num = int(raw_cod[4:])
                codigo_exib = ""
            elif raw_cod.isdigit():
                codigo_num = int(raw_cod)
                codigo_exib = ""
            else:
                codigo_exib = raw_cod

        payload.update({
            "codigo": codigo_num,
            "codigo_exibicao": codigo_exib,
            "nome_curto": nome,
            "nome": f"{codigo_num} - {nome}" if is_edit and codigo_num else nome,
            "preco": round(max(0.0, self._balcao_preco), 2),
            "categoria": cat_upper,
            "unidade": payload.get("unidade") or "Un",
            "cod_barras": payload.get("cod_barras") or "",
            "rendimento_modo": modo,
            "peso_receita_g": round(peso_rec, 4),
            "peso_unidade_g": round(peso_un, 4),
            "rendimento_lote": round(rend, 4),
            "precos_categorias": precos_cat,
            "insumos": [
                {
                    "insumo_id": i.get("insumo_id", ""),
                    "nome": i.get("nome", ""),
                    "unidade": i.get("unidade", "g"),
                    "aplicacao": str(i.get("aplicacao") or "receita").strip().lower(),
                    "quantidade": float(i.get("quantidade", 0.0)),
                    "custo_unitario": float(i.get("custo_unitario", 0.0)),
                    "subtotal": float(i.get("subtotal", 0.0)),
                }
                for i in self._insumos_used
            ],
            "custo_receita_lote": costs["custo_receita_lote"],
            "custo_extras_unidade": costs["custo_extras_unidade"],
            "custo_lote": custo_lote,
            "custo_unitario": custo_unit,
            "ativo": bool(getattr(self, "_prod_ativo", True)),
            **fisc_vals,
        })
        save_produto(payload)
        self._admin._notify_balcao_refresh()
        self._list_view.close_form(refresh=True)
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(
                f"Produto '{nome}' atualizado com sucesso!" if is_edit else f"Produto '{nome}' cadastrado com sucesso!"
            )

    def _on_delete(self):
        if not self._editing_prod:
            return
        nome_lbl = self._editing_prod.get("nome_curto") or self._editing_prod.get("nome", "produto")
        if messagebox.askyesno("Excluir produto", f"Deseja excluir '{nome_lbl}'?", parent=self.winfo_toplevel()):
            delete_produto(self._editing_prod.get("id"))
            self._admin._notify_balcao_refresh()
            self._list_view.close_form(refresh=True)
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(f"Produto '{nome_lbl}' excluído.")

    def close(self):
        self._close_all_selects()
        self._list_view.close_form(refresh=False)


# ─────────────────────────────────────────────────────────────────────────────
# Tela Principal de Produtos (Lista + Alternância para Formulário Completo)
# ─────────────────────────────────────────────────────────────────────────────

class CadastroProdutosView(tk.Frame):
    """Subtela 'Cadastro de Produto' dentro da Área Administrativa."""

    def __init__(self, parent, admin_page, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._all_prods: list[dict] = []
        self._filtered: list[dict] = []
        self._search_term: str = ""
        self._hover_row: int | None = None
        self._hover_btn: int | None = None
        self._box_cache: dict = {}
        self._row_hits: list = []
        self._form_open: bool = False
        self._form_view: _ProdutoFormView | None = None

        self._build_ui()
        self.refresh_data()
        self.after(220, self._prewarm_form)

    def _prewarm_form(self):
        try:
            if not self.winfo_exists() or not self.winfo_ismapped():
                return
            if self._form_view is None:
                self._form_view = _ProdutoFormView(self, list_view=self, admin_page=self._admin, app=self._app)
        except Exception:
            pass

    def _build_ui(self):
        self._list_wrap = tk.Frame(self, bg=self._screen_bg)
        self._list_wrap.pack(fill="both", expand=True, padx=12, pady=(8, 12))

        shell = _FloatingCard(
            self._list_wrap,
            pad_x=8,
            pad_top=6,
            pad_bot=14,
            radius=13,
            alpha=20,
            screen_bg=self._screen_bg,
        )
        shell.pack(fill="both", expand=True)
        self._card = shell.body

        # Topo do card: Produtos Cadastrados + contador de registros
        top_hdr = tk.Frame(self._card, bg="#FFFFFF", height=48)
        top_hdr.pack(side="top", fill="x", padx=20)
        top_hdr.pack_propagate(False)

        _CrispText(
            top_hdr,
            text="Produtos Cadastrados",
            font=_get_font(12, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(side="left", pady=12)

        self._lbl_count = _CrispText(
            top_hdr,
            text="0 registros",
            font=_get_font(9.5),
            fg="#64748B",
            bg="#FFFFFF",
        )
        self._lbl_count.pack(side="right", pady=14)

        tk.Frame(self._card, bg="#E2E8F0", height=1).pack(side="top", fill="x")

        # Cabeçalho fixo das colunas
        self._tbl_hdr_cv = tk.Canvas(self._card, height=40, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._tbl_hdr_cv.pack(side="top", fill="x", padx=(4, 14))
        self._tbl_hdr_cv.bind("<Configure>", lambda _e: self._draw_header_row())

        tk.Frame(self._card, bg="#EEF2F6", height=1).pack(side="top", fill="x")

        # Área rolável das linhas + barra fina arredondada
        list_box = tk.Frame(self._card, bg="#FFFFFF")
        list_box.pack(side="top", fill="both", expand=True, padx=4, pady=(0, 4))

        self._sb = _ThinScrollbar(list_box, bg="#FFFFFF", width=10)
        self._sb.pack(side="right", fill="y", pady=4)

        self._tbl_cv = tk.Canvas(list_box, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._tbl_cv.pack(side="left", fill="both", expand=True)
        self._tbl_cv.configure(yscrollcommand=self._sb.set)
        self._sb._cmd = self._tbl_cv.yview

        self._last_cv_w = 0
        self._tbl_cv.bind("<Configure>", self._on_tbl_configure)
        self._tbl_cv.bind("<Motion>", self._on_tbl_motion)
        self._tbl_cv.bind("<Leave>", self._on_tbl_leave)
        self._tbl_cv.bind("<Button-1>", self._on_tbl_click)
        self._tbl_cv.bind("<Double-Button-1>", self._on_tbl_double_click)
        self._tbl_cv.bind("<MouseWheel>", self._on_mousewheel)
        self._sb.bind("<MouseWheel>", self._on_mousewheel)

    def is_form_open(self) -> bool:
        return bool(self._form_open)

    def _get_box(self, key, w: int, h: int, r: int, bg_hex: str, border_hex: str | None = None, bpx: float = 1.0):
        img = self._box_cache.get(key)
        if img is None:
            b_rgba = _hex_to_rgba(border_hex) if border_hex else None
            img = _make_box_img(w, h, r, _hex_to_rgba(bg_hex), b_rgba, bpx, master=self)
            self._box_cache[key] = img
        return img

    def refresh_data(self):
        prods = list(get_all_produtos(force_reload=True))

        def _sort_key(p):
            nom = str(p.get("nome_curto") or "").strip()
            if not nom:
                raw_n = str(p.get("nome") or "").strip()
                nom = re.sub(r"^\s*\d+\s*-\s*", "", raw_n).strip() or raw_n
            return (_norm_text(nom), nom.casefold(), str(p.get("codigo") or p.get("id") or ""))

        prods.sort(key=_sort_key)
        self._all_prods = prods
        self._apply_filter()

    def set_search(self, term: str):
        clean = str(term or "").strip()
        if clean == self._search_term:
            return
        self._search_term = clean
        self._apply_filter()

    def _apply_filter(self):
        q = _norm_text(self._search_term)
        if not q:
            self._filtered = list(self._all_prods)
        else:
            out = []
            for p in self._all_prods:
                cod_fmt = _format_prod_code(p)
                cod_raw = str(p.get("codigo") or p.get("id") or "")
                nome = str(p.get("nome_curto") or p.get("nome") or "")
                nome_full = str(p.get("nome") or "")
                cat = str(p.get("categoria") or "")
                bar = str(p.get("cod_barras") or "")
                hay = _norm_text(f"{cod_fmt} {cod_raw} {nome} {nome_full} {cat} {bar}")
                if q in hay:
                    out.append(p)
            self._filtered = out

        n = len(self._filtered)
        self._lbl_count.set_style(text=f"{n} registro" if n == 1 else f"{n} registros")
        self._hover_row = None
        self._hover_btn = None
        self._draw_rows()
        self._tbl_cv.yview_moveto(0.0)

    def _col_positions(self, cw: int):
        x_cod = 18
        x_prd = int(cw * 0.13)
        x_cat = int(cw * 0.44)
        x_pre = int(cw * 0.63)
        x_sts = int(cw * 0.77)
        x_act = cw - 18
        return x_cod, x_prd, x_cat, x_pre, x_sts, x_act

    def _draw_header_row(self):
        cv = self._tbl_hdr_cv
        cv.delete("all")
        cw = int(cv.winfo_width() or 1100)
        if cw < 200:
            cw = 1100
        x_cod, x_prd, x_cat, x_pre, x_sts, x_act = self._col_positions(cw)
        cy = 20
        f_hdr = _get_font(9.5, "semibold")
        cv.create_text(x_cod, cy, text="Código", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_prd, cy, text="Produto", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_cat, cy, text="Categoria", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_pre, cy, text="Preço Unitário", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_sts, cy, text="Situação", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_act - 8, cy, text="Ação", font=f_hdr, fill="#64748B", anchor="e")

    def _draw_rows(self):
        cv = self._tbl_cv
        cv.delete("all")
        self._row_hits = []

        cw = int(cv.winfo_width() or 1100)
        if cw < 200:
            cw = 1100
        ch_vis = int(cv.winfo_height() or 400)

        if not self._filtered:
            cv.configure(scrollregion=(0, 0, cw, max(220, ch_vis)))
            cv.create_text(
                cw // 2, 110,
                text="Nenhum produto encontrado.",
                font=_get_font(10.5), fill="#64748B", anchor="center",
            )
            return

        x_cod, x_prd, x_cat, x_pre, x_sts, x_act = self._col_positions(cw)
        row_h = 54
        f_cod = _get_font(9.8)
        f_prd = _get_font(10.2, "semibold")
        f_cat = _get_font(9.8)
        f_pre = _get_font(10)
        f_sts = _get_font(8.5, "bold")
        f_btn = _get_font(9.5, "semibold")

        btn_w, btn_h = 66, 30
        bx1 = x_act - btn_w
        bx2 = x_act
        sts_w, sts_h = 92, 24

        for idx, prod in enumerate(self._filtered):
            y1 = idx * row_h
            y2 = y1 + row_h
            cy = (y1 + y2) // 2

            if self._hover_row == idx:
                cv.create_rectangle(4, y1 + 1, cw - 4, y2 - 1, fill="#F8FAFC", outline="", tags=(f"row_{idx}",))

            is_ativo = bool(prod.get("ativo", True))
            cod_str = _format_prod_code(prod)
            prd_str = str(prod.get("nome_curto") or prod.get("nome") or "")
            cat_str = _format_cat_display(prod.get("categoria", ""))
            pre_str = _format_brl(prod.get("preco", 0.0))

            cv.create_text(x_cod, cy, text=cod_str, font=f_cod, fill="#475569" if is_ativo else "#94A3B8", anchor="w")
            cv.create_text(x_prd, cy, text=prd_str, font=f_prd, fill="#0B1B33" if is_ativo else "#64748B", anchor="w")
            cv.create_text(x_cat, cy, text=cat_str, font=f_cat, fill="#334155" if is_ativo else "#94A3B8", anchor="w")
            cv.create_text(x_pre, cy, text=pre_str, font=f_pre, fill="#334155" if is_ativo else "#94A3B8", anchor="w")

            s_bg = "#ECFDF5" if is_ativo else "#FEF2F2"
            s_bd = "#A7F3D0" if is_ativo else "#FECACA"
            s_fg = "#15803D" if is_ativo else "#B91C1C"
            s_txt = "Ativo" if is_ativo else "Desativado"
            s_img = self._get_box(("sts", s_bg, s_bd), sts_w, sts_h, 12, s_bg, s_bd, 1.0)
            sy1, sy2 = cy - sts_h // 2, cy + sts_h // 2
            cv.create_image(x_sts, cy, image=s_img, anchor="w")
            cv.create_text(x_sts + sts_w / 2.0, cy - 0.5, text=s_txt, font=f_sts, fill=s_fg, anchor="center")

            hov_b = (self._hover_btn == idx)
            b_bg = "#F1F5F9" if hov_b else "#FFFFFF"
            b_bd = "#94A3B8" if hov_b else "#CBD5E1"
            b_img = self._get_box(("btn_ed", btn_w, btn_h, b_bg, b_bd), btn_w, btn_h, 7, b_bg, b_bd, 1.1)
            by1 = cy - btn_h // 2
            by2 = by1 + btn_h
            cv.create_image(bx1, cy, image=b_img, anchor="w")
            cv.create_text((bx1 + bx2) / 2.0, cy - 0.5, text="Editar", font=f_btn, fill="#1E293B", anchor="center")

            self._row_hits.append((idx, y1, y2, bx1, by1, bx2, by2, x_sts, sy1, x_sts + sts_w, sy2, prod))
            if idx < len(self._filtered) - 1:
                cv.create_line(12, y2, cw - 12, y2, fill="#EEF2F6", width=1)

        total_h = len(self._filtered) * row_h + 6
        cv.configure(scrollregion=(0, 0, cw, max(total_h, ch_vis)))

    def _on_tbl_configure(self, event):
        if event.width > 120 and abs(event.width - self._last_cv_w) >= 2:
            self._last_cv_w = event.width
            self._draw_rows()

    def _hit_at(self, event):
        cv = self._tbl_cv
        cy = cv.canvasy(event.y)
        cx = event.x
        for idx, y1, y2, bx1, by1, bx2, by2, sx1, sy1, sx2, sy2, prod in self._row_hits:
            if y1 <= cy <= y2:
                is_btn = (bx1 <= cx <= bx2 and by1 <= cy <= by2)
                is_sts = (sx1 <= cx <= sx2 and sy1 <= cy <= sy2)
                return idx, is_btn, is_sts, prod
        return None, False, False, None

    def _on_tbl_motion(self, event):
        idx, is_btn, is_sts, _ = self._hit_at(event)
        self._tbl_cv.configure(cursor="hand2" if (is_btn or is_sts) else "")
        new_btn = idx if is_btn else None
        if idx != self._hover_row or new_btn != self._hover_btn:
            self._hover_row = idx
            self._hover_btn = new_btn
            self._draw_rows()

    def _on_tbl_leave(self, _event=None):
        self._tbl_cv.configure(cursor="")
        if self._hover_row is not None or self._hover_btn is not None:
            self._hover_row = None
            self._hover_btn = None
            self._draw_rows()

    def _on_tbl_click(self, event):
        _idx, is_btn, is_sts, prod = self._hit_at(event)
        if prod is None:
            return
        if is_sts:
            new_st = not bool(prod.get("ativo", True))
            set_produto_ativo(prod.get("id"), new_st)
            if self._admin is not None:
                self._admin._notify_balcao_refresh()
            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                nome_lbl = prod.get("nome_curto") or prod.get("nome") or "Produto"
                self._app.show_toast(
                    f"Produto '{nome_lbl}' reativado para vendas!"
                    if new_st else
                    f"Produto '{nome_lbl}' desativado (não aparecerá nas vendas)."
                )
            return
        if is_btn:
            self.open_produto_form(prod)

    def _on_tbl_double_click(self, event):
        _idx, _is_btn, is_sts, prod = self._hit_at(event)
        if prod is not None and not is_sts:
            self.open_produto_form(prod)

    def _on_mousewheel(self, event):
        scroll_canvas_wheel(self._tbl_cv, event, step_scale=0.45, sync_idle=False)

    # ── Alternância Lista <-> Formulário Completo ────────────────────────────

    def open_produto_form(self, prod: dict | None = None):
        self._admin.close_active_popups()
        self._form_open = True
        rz_hwnd = freeze_redraw(self)
        try:
            self._list_wrap.pack_forget()
            if self._form_view is None:
                self._form_view = _ProdutoFormView(self, list_view=self, admin_page=self._admin, app=self._app)
            self._form_view.pack(fill="both", expand=True)
            self._form_view.load_product(prod)
            if self._admin is not None:
                self._admin._render_header()
            self.update_idletasks()
        finally:
            thaw_redraw(rz_hwnd)

    def open_produto_modal(self, prod: dict = None):
        """Compatibilidade: abre a tela completa de Cadastro/Edição de Produto."""
        self.open_produto_form(prod)

    def close_active_popups(self) -> bool:
        closed = False
        if self._form_view is not None:
            for sel in self._form_view._selects:
                if sel._open:
                    sel.close_popup()
                    closed = True
        return closed

    def close_form(self, refresh: bool = False):
        rz_hwnd = freeze_redraw(self)
        try:
            if self._form_view is not None:
                self._form_view._close_all_selects()
                self._form_view.pack_forget()
            self._form_open = False
            self._list_wrap.pack(fill="both", expand=True, padx=12, pady=(8, 12))
            if refresh:
                self.refresh_data()
            if self._admin is not None:
                self._admin._render_header()
            self.update_idletasks()
        finally:
            thaw_redraw(rz_hwnd)
