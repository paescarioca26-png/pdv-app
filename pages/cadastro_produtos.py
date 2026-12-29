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
        try:
            top_w = card.winfo_toplevel()
            if getattr(top_w, "_in_native_resize", False):
                return
            if _event is not None and _event.widget is content_frame:
                req_h = int(content_frame.winfo_reqheight() or 0)
                if req_h >= 24:
                    total_h = req_h + card._pad_top + card._pad_bot + 2 * card._body_inset
                    if abs(total_h - last_h[0]) < 2:
                        return
        except Exception:
            pass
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
    """Pílula arredondada indicando o tipo (Receita, Untar Forma ou Embalagem) e a aplicação no custo."""

    def __init__(self, parent, aplicacao: str = "receita", uso_tipo: str = "", bg_outer: str = "#FFFFFF"):
        super().__init__(parent, width=150, height=24, bg=bg_outer, bd=0, highlightthickness=0)
        apl_n = str(aplicacao or "receita").strip().lower()
        is_un = (apl_n == "unidade")
        uso_n = str(uso_tipo or "").strip().lower()
        if uso_n == "embalagem":
            txt = "Embalagem (1x)" if is_un else "Embalagem (Lote)"
            bg, fg = ("#F0FDFA", "#0F766E")
        elif uso_n == "unta_forma":
            txt = "Untar Forma (1x)" if is_un else "Untar Forma (Lote)"
            bg, fg = ("#FFFBEB", "#B45309")
        elif uso_n == "receita":
            txt = "Receita / Bolo (1x)" if is_un else "Receita / Bolo (Lote)"
            bg, fg = ("#EFF6FF", "#1D4ED8")
        else:
            txt = "Por Unidade (1x)" if is_un else "Na Receita (Lote)"
            bg, fg = ("#FFFBEB", "#B45309") if is_un else ("#EFF6FF", "#1D4ED8")
        tw = max(124, len(txt) * 7 + 18)
        self.configure(width=tw, height=24)
        img = _make_box_img(tw, 24, 12, _hex_to_rgba(bg), None, 0, master=self)
        self._img = img
        self.create_image(0, 0, image=img, anchor="nw")
        self.create_text(tw / 2.0, 11.5, text=txt, font=_get_font(8.3, "bold"), fill=fg, anchor="center")


# ─────────────────────────────────────────────────────────────────────────────
# Helpers gráficos em Canvas (bordas 9-slice 4x AA e pílulas cacheadas)
# ─────────────────────────────────────────────────────────────────────────────

def _get_rrect_corners(top_win, radius: int, fill_hex: str, bd_hex: str | None = None) -> dict:
    cache = getattr(top_win, "_prod_form_rrect_cache", None)
    if cache is None:
        cache = {}
        top_win._prod_form_rrect_cache = cache
    key = (int(radius), str(fill_hex).upper(), str(bd_hex or "").upper())
    entry = cache.get(key)
    if entry is not None:
        return entry

    r = max(2, int(radius))
    s = 4
    sz = 2 * r + 16
    img = Image.new("RGBA", (sz * s, sz * s), (255, 255, 255, 0))
    drw = ImageDraw.Draw(img)
    fill_rgba = _hex_to_rgba(fill_hex)
    if bd_hex:
        drw.rounded_rectangle(
            (0, 0, sz * s - 1, sz * s - 1),
            radius=r * s,
            fill=fill_rgba,
            outline=_hex_to_rgba(bd_hex),
            width=s,
        )
    else:
        drw.rounded_rectangle(
            (0, 0, sz * s - 1, sz * s - 1),
            radius=r * s,
            fill=fill_rgba,
        )
    img = img.resize((sz, sz), Image.LANCZOS)
    c = r + 1
    entry = {
        "c": c,
        "fill": fill_hex,
        "bd": bd_hex,
        "tl": ImageTk.PhotoImage(img.crop((0, 0, c, c)), master=top_win),
        "tr": ImageTk.PhotoImage(img.crop((sz - c, 0, sz, c)), master=top_win),
        "bl": ImageTk.PhotoImage(img.crop((0, sz - c, c, sz)), master=top_win),
        "br": ImageTk.PhotoImage(img.crop((sz - c, sz - c, sz, sz)), master=top_win),
    }
    cache[key] = entry
    return entry


def _draw_rrect_on_canvas(
    cv: tk.Canvas,
    top_win,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    radius: int,
    fill_hex: str,
    bd_hex: str | None = None,
    tag: str = "dyn",
):
    x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
    if x2 - x1 < 8 or y2 - y1 < 8:
        return
    ec = _get_rrect_corners(top_win, radius, fill_hex, bd_hex)
    c = min(ec["c"], (x2 - x1) // 2, (y2 - y1) // 2)
    cv.create_rectangle(x1 + c, y1, x2 - c + 1, y2 + 1, fill=fill_hex, outline="", tags=tag)
    cv.create_rectangle(x1, y1 + c, x2 + 1, y2 - c + 1, fill=fill_hex, outline="", tags=tag)
    if bd_hex:
        cv.create_line(x1 + c, y1, x2 - c + 1, y1, fill=bd_hex, width=1, tags=tag)
        cv.create_line(x1 + c, y2, x2 - c + 1, y2, fill=bd_hex, width=1, tags=tag)
        cv.create_line(x1, y1 + c, x1, y2 - c + 1, fill=bd_hex, width=1, tags=tag)
        cv.create_line(x2, y1 + c, x2, y2 - c + 1, fill=bd_hex, width=1, tags=tag)
    cv.create_image(x1, y1, image=ec["tl"], anchor="nw", tags=tag)
    cv.create_image(x2 - ec["c"] + 1, y1, image=ec["tr"], anchor="nw", tags=tag)
    cv.create_image(x1, y2 - ec["c"] + 1, image=ec["bl"], anchor="nw", tags=tag)
    cv.create_image(x2 - ec["c"] + 1, y2 - ec["c"] + 1, image=ec["br"], anchor="nw", tags=tag)


def _get_cached_pill_img(top_win, w: int, h: int, r: int, bg_hex: str, bd_hex: str | None = None):
    cache = getattr(top_win, "_prod_form_pills", None)
    if cache is None:
        cache = {}
        top_win._prod_form_pills = cache
    key = (int(w), int(h), int(r), str(bg_hex).upper(), str(bd_hex or "").upper())
    im = cache.get(key)
    if im is None:
        im = _make_box_img(
            int(w),
            int(h),
            int(r),
            _hex_to_rgba(bg_hex),
            _hex_to_rgba(bd_hex) if bd_hex else None,
            1.0,
            master=top_win,
        )
        cache[key] = im
    return im


def _clip_label(txt: str, max_px: int, avg_px: float = 6.8) -> str:
    s = str(txt or "")
    if not s or max_px <= 14:
        return ""
    max_ch = max(4, int(max_px / avg_px))
    if len(s) <= max_ch:
        return s
    return s[: max_ch - 1].rstrip() + "…"


# ─────────────────────────────────────────────────────────────────────────────
# Formulário Completo: Cadastro / Edição de Produto (3 Canvas rápidos)
# ─────────────────────────────────────────────────────────────────────────────

class _ProdutoFormView(tk.Frame):
    """Formulário de três cards Canvas leves para Cadastro / Edição de Produto."""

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
        self._cat_tiers: list[dict] = []
        self._tier_entry_widgets: list[_RoundedEntry] = []
        self._insumos_used: list[dict] = []
        self._insumos_catalog: dict[str, dict] = {}
        self._selects: list[_RoundedSelect] = []
        self._open_ins_sec: str | None = None
        self._fiscal_expanded: bool = False

        self._mode_text: str = "Novo cadastro"
        self._rend_info_text: str = "Receita rende 1 unidade (custo da receita dividido por 1)"
        self._rend_info_fg: str = "#475569"
        self._rend_peso_bg: str = "#F0FDF4"
        self._rend_peso_bd: str = "#BBF7D0"
        self._rend_peso_fg: str = "#15803D"
        self._fisc_sub_text: str = "NCM 19059090 · CFOP 5102 · CSOSN 102 (padrão preenchido — clique para editar)"
        self._kpi_data = [
            ("Custo da Receita (Massa)", "R$ 0,00", "R$ 0,00 / un (÷ 1,00)", "#0B1B33"),
            ("Untagem / Embalagem", "R$ 0,00", "Direto por unidade (1x)", "#B45309"),
            ("Custo Unitário Final", "R$ 0,00", "Massa + Untagem/Emb.", "#0B1B33"),
            ("Margem (Balcão / Comum)", "0,0%", "Sobre preço de balcão", "#15803D"),
        ]

        self._build_ui()

    def _make_fast_card(self, parent, pad_x: int = 6, pad_top: int = 4, pad_bot: int = 8, radius: int = 14, alpha: int = 16, pady=(0, 10)) -> tk.Canvas:
        from components.ui_primitives import _get_floating_9slice_master

        cv = tk.Canvas(parent, bg=self._screen_bg, bd=0, highlightthickness=0, height=180)
        cv.pack(fill="x", padx=24, pady=pady)

        top_win = self.winfo_toplevel()
        slices = _get_floating_9slice_master(pad_x, pad_top, pad_bot, radius, alpha, self._screen_bg)
        sh_key = (pad_x, pad_top, pad_bot, radius, alpha, self._screen_bg)
        shared = getattr(top_win, "_fc_shared_corners", None)
        if shared is None:
            shared = {}
            top_win._fc_shared_corners = shared
        if sh_key not in shared:
            shared[sh_key] = {k: ImageTk.PhotoImage(slices[k], master=top_win) for k in ("tl", "tr", "bl", "br")}
        c_imgs = shared[sh_key]

        id_center = cv.create_rectangle(0, 0, 1, 1, fill="#FFFFFF", outline="")
        top_ids = [(y, cv.create_line(0, 0, 1, 0, fill=col, width=1)) for y, col in slices["top_lines"]]
        bot_ids = [(y, cv.create_line(0, 0, 1, 0, fill=col, width=1)) for y, col in slices["bot_lines"]]
        left_ids = [(x, cv.create_line(0, 0, 0, 1, fill=col, width=1)) for x, col in slices["left_lines"]]
        right_ids = [(x, cv.create_line(0, 0, 0, 1, fill=col, width=1)) for x, col in slices["right_lines"]]
        id_tl = cv.create_image(0, 0, image=c_imgs["tl"], anchor="nw")
        id_tr = cv.create_image(0, 0, image=c_imgs["tr"], anchor="nw")
        id_bl = cv.create_image(0, 0, image=c_imgs["bl"], anchor="nw")
        id_br = cv.create_image(0, 0, image=c_imgs["br"], anchor="nw")

        cv._fc_corner_imgs = c_imgs
        c_l, c_r, c_t, c_b = slices["c_l"], slices["c_r"], slices["c_t"], slices["c_b"]
        cv._card_meta = {"last_w": 0, "last_h": 0}
        cv._hits = []
        cv._hover_key = None

        def _paint_card(w: int, h: int):
            if w < 24 or h < 24:
                return
            x_end = max(c_l + 1, w - c_r)
            y_end = max(c_t + 1, h - c_b)
            cv.coords(id_center, pad_x + 1, pad_top + 1, max(pad_x + 4, w - pad_x - 1), max(pad_top + 4, h - pad_bot - 1))
            cv.coords(id_tl, 0, 0)
            cv.coords(id_tr, w - c_r, 0)
            cv.coords(id_bl, 0, h - c_b)
            cv.coords(id_br, w - c_r, h - c_b)
            y_base_b = h - c_b
            x_base_r = w - c_r
            for y_off, lid in top_ids:
                cv.coords(lid, c_l, y_off, x_end, y_off)
            for y_off, lid in bot_ids:
                yy = y_base_b + y_off
                cv.coords(lid, c_l, yy, x_end, yy)
            for x_off, lid in left_ids:
                cv.coords(lid, x_off, c_t, x_off, y_end)
            for x_off, lid in right_ids:
                xx = x_base_r + x_off
                cv.coords(lid, xx, c_t, xx, y_end)

        cv._paint_card = _paint_card

        def _hit_find(ex: int, ey: int):
            for x1, y1, x2, y2, kind, payload in cv._hits:
                if x1 <= ex <= x2 and y1 <= ey <= y2:
                    return kind, payload
            return None, None

        def _on_motion(e):
            kind, payload = _hit_find(e.x, e.y)
            hk = (kind, payload) if kind is not None else None
            cv.configure(cursor="hand2" if hk is not None else "")
            if hk != cv._hover_key:
                cv._hover_key = hk
                if callable(getattr(cv, "_relayout", None)):
                    cv._relayout()

        def _on_leave(_e=None):
            cv.configure(cursor="")
            if cv._hover_key is not None:
                cv._hover_key = None
                if callable(getattr(cv, "_relayout", None)):
                    cv._relayout()

        def _on_click(e):
            kind, payload = _hit_find(e.x, e.y)
            if kind is None:
                return
            self._handle_canvas_action(kind, payload)

        cv.bind("<Motion>", _on_motion)
        cv.bind("<Leave>", _on_leave)
        cv.bind("<Button-1>", _on_click)
        cv.bind("<Configure>", lambda e, c=cv: c._relayout(e.width) if (e.width >= 120 and e.width != c._card_meta["last_w"] and callable(getattr(c, "_relayout", None))) else None)
        return cv

    @staticmethod
    def _place_ctrl(ctrl, x: int, y: int, w: int, h: int):
        geo = (int(x), int(y), max(24, int(w)), max(20, int(h)))
        was_hidden = not bool(ctrl.winfo_manager())
        old_w = getattr(ctrl, "_last_w", 0)
        if was_hidden or getattr(ctrl, "_last_geo", None) != geo:
            ctrl._last_geo = geo
            ctrl.place(x=geo[0], y=geo[1], width=geo[2], height=geo[3])
            if (was_hidden or old_w != geo[2]) and hasattr(ctrl, "_redraw"):
                ctrl._last_w = geo[2]
                ctrl._redraw(geo[2])

    @staticmethod
    def _hide_ctrl(ctrl):
        if ctrl.winfo_manager():
            ctrl.place_forget()
        ctrl._last_geo = None

    def _draw_btn_pill(
        self,
        cv: tk.Canvas,
        x: int,
        y: int,
        w: int,
        h: int,
        r: int,
        text: str,
        font,
        fg: str,
        bg_hex: str,
        hover_hex: str,
        bd_hex: str | None,
        hit_kind: str,
        hit_payload=None,
    ):
        is_hov = (cv._hover_key == (hit_kind, hit_payload))
        fill = hover_hex if is_hov else bg_hex
        im = _get_cached_pill_img(self.winfo_toplevel(), w, h, r, fill, bd_hex)
        cv.create_image(x, y, image=im, anchor="nw", tags="dyn")
        cv.create_text(x + w / 2.0, y + h / 2.0 - 0.5, text=text, font=font, fill=fg, anchor="center", tags="dyn")
        cv._hits.append((x, y, x + w, y + h, hit_kind, hit_payload))

    def _handle_canvas_action(self, kind: str, payload):
        if kind == "toggle_ativo":
            self._toggle_prod_ativo()
        elif kind == "add_tier":
            self._on_add_tier()
        elif kind == "rem_tier":
            self._on_remove_tier(int(payload))
        elif kind == "toggle_sec":
            self._toggle_ins_section(str(payload))
        elif kind == "add_ins":
            self._on_add_insumo(str(payload))
        elif kind == "rem_ins":
            self._on_remove_insumo(int(payload))
        elif kind == "toggle_fisc":
            self._toggle_fiscal_section()
        elif kind == "apply_fisc":
            self._apply_fiscal_to_cat()
        elif kind == "delete":
            self._on_delete()
        elif kind == "cancel":
            self.close()
        elif kind == "save":
            self._on_save()

    def _build_ui(self):
        self._sb = _ThinScrollbar(self, bg=self._screen_bg, width=10)
        self._sb.pack(side="right", fill="y", padx=(0, 4), pady=8)

        self._cv = ViewportScroller(self, bg=self._screen_bg)
        self._cv.pack(side="left", fill="both", expand=True)
        self._cv.configure(yscrollcommand=self._sb.set)
        self._sb._cmd = self._cv.yview

        self._inner = self._cv.body
        self.bind_all_scroll(self._cv)

        # ── CARD 1: Dados do Produto + Preços por Categoria ──────────────────
        self._c1 = self._make_fast_card(self._inner, pady=(12, 10))

        self._inp_nome = _RoundedEntry(self._c1, placeholder="Ex.: Bolo Retangular Baunilha")
        self._inp_codigo = _RoundedEntry(self._c1, placeholder="Ex.: BOL-001")
        self._sel_prod_cat = _ProdCategoriaSelect(
            self._c1,
            on_cats_changed=lambda: self._admin._notify_balcao_refresh() if self._admin else None,
        )
        self._selects.append(self._sel_prod_cat)
        self._sel_rend_modo = _RoundedSelect(
            self._c1,
            options=[("unidades", "Por Unidades"), ("peso", "Por Peso de Massa (g)")],
            selected_key="unidades",
            on_change=lambda _k: self._on_rend_modo_change(),
        )
        self._selects.append(self._sel_rend_modo)

        self._inp_rend = _RoundedEntry(self._c1, initial="1", on_change=lambda _v: self._recalc_all())
        self._inp_peso_rec = _RoundedEntry(self._c1, placeholder="Ex.: 665", on_change=lambda _v: self._recalc_all())
        self._inp_peso_un = _RoundedEntry(self._c1, placeholder="Ex.: 450", on_change=lambda _v: self._recalc_all())

        self._sel_cli_cat = _RoundedSelect(self._c1, options=[("Varejo", "Varejo")])
        self._selects.append(self._sel_cli_cat)
        self._inp_tier_preco = _RoundedEntry(self._c1, placeholder="R$ 48,00")
        self._inp_tier_preco._ent.bind("<Return>", lambda _e: (self._on_add_tier(), "break")[1])

        self._balcao_entry = _RoundedEntry(
            self._c1,
            initial="R$ 0,00",
            height=34,
            width=136,
            radius=7,
            on_change=lambda v_str: self._on_balcao_price_change(v_str),
        )

        # ── CARD 2: Produção, Insumos (3 seletores) e Custos ─────────────────
        self._c2 = self._make_fast_card(self._inner, pady=(0, 10))
        self._ins_sections: dict[str, dict] = {}
        self._sec_order = ("receita", "unta_forma", "embalagem")

        sec_defs = [
            (
                "receita",
                "Insumo (Direto no Bolo)",
                "Ingredientes da massa e recheio usados na receita",
                "Insumo",
                "receita",
                "#1D4ED8",
                "#EFF6FF",
                "Nenhum insumo da receita adicionado.",
            ),
            (
                "unta_forma",
                "Untar Forma",
                "Manteiga, margarina, farinha ou óleo usados para untar",
                "Insumo para Untar",
                "unidade",
                "#B45309",
                "#FFFBEB",
                "Nenhum item para untar forma adicionado.",
            ),
            (
                "embalagem",
                "Embalagem",
                "Potes, pratinhos, plástico filme e embalagens do produto",
                "Embalagem",
                "unidade",
                "#0F766E",
                "#F0FDFA",
                "Nenhuma embalagem adicionada.",
            ),
        ]

        for sec_key, sec_title, sec_desc, item_lbl, def_apl, acc_fg, acc_bg, empty_msg in sec_defs:
            sel_item = _RoundedSelect(
                self._c2,
                options=[("", "Nenhum item cadastrado")],
                anchor_inside_top=True,
                max_rows=7,
                on_change=lambda _v, sk=sec_key: self._on_insumo_select_change(sk),
            )
            self._selects.append(sel_item)

            inp_qtd = _RoundedEntry(
                self._c2,
                placeholder="Ex.: 250" if def_apl == "receita" else "Ex.: 1",
            )
            inp_qtd._ent.bind("<Return>", lambda _e, k=sec_key: (self._on_add_insumo(k), "break")[1])

            sel_un = _RoundedSelect(
                self._c2,
                options=[("g", "g")],
                selected_key="g",
                anchor_inside_top=True,
                max_rows=5,
            )
            self._selects.append(sel_un)

            self._ins_sections[sec_key] = {
                "key": sec_key,
                "title": sec_title,
                "desc": sec_desc,
                "item_lbl": item_lbl,
                "default_apl": def_apl,
                "acc_fg": acc_fg,
                "acc_bg": acc_bg,
                "empty_msg": empty_msg,
                "sel_item": sel_item,
                "inp_qtd": inp_qtd,
                "sel_un": sel_un,
            }

        self._sel_insumo = self._ins_sections["receita"]["sel_item"]
        self._inp_ins_qtd = self._ins_sections["receita"]["inp_qtd"]
        self._sel_ins_un = self._ins_sections["receita"]["sel_un"]

        # ── CARD 3: Dados Fiscais NFC-e e Rodapé de Ações ────────────────────
        self._c3 = self._make_fast_card(self._inner, pady=(0, 22))

        self._inp_ncm = _RoundedEntry(self._c3, placeholder="19059090", initial="19059090")
        self._sel_cfop = _RoundedSelect(self._c3, options=CRT4_CFOP_OPTIONS, selected_key="5102", anchor_inside_top=True)
        self._selects.append(self._sel_cfop)
        self._sel_csosn = _RoundedSelect(self._c3, options=CRT4_CSOSN_OPTIONS, selected_key="102", anchor_inside_top=True)
        self._selects.append(self._sel_csosn)
        self._sel_origem = _RoundedSelect(self._c3, options=ORIGEM_MERCADORIA_OPTIONS, selected_key="0", anchor_inside_top=True)
        self._selects.append(self._sel_origem)
        self._sel_un_trib = _RoundedSelect(self._c3, options=UNIDADE_TRIB_OPTIONS, selected_key="UN", anchor_inside_top=True)
        self._selects.append(self._sel_un_trib)
        self._inp_cest = _RoundedEntry(self._c3, placeholder="Opcional (ex.: 1705600)")

        self._c1._relayout = self._relayout_c1
        self._c2._relayout = self._relayout_c2
        self._c3._relayout = self._relayout_c3

        self._c1_dyn_ids = {}
        self._c2_kpi_ids = []
        self._c3_fisc_sub_tid = None

    def _on_balcao_price_change(self, v_str: str):
        self._balcao_preco = max(0.0, _parse_num_br(v_str, 0.0))
        self._recalc_all()

    def _on_tier_price_change(self, idx: int, v_str: str):
        if 0 <= idx < len(self._cat_tiers):
            self._cat_tiers[idx]["preco"] = max(0.0, _parse_num_br(v_str, 0.0))
            self._recalc_all()

    def _sync_card_geom(self, cv: tk.Canvas, cw: int, total_h: int):
        meta = cv._card_meta
        h_changed = abs(total_h - meta["last_h"]) >= 1
        meta["last_w"] = cw
        if h_changed:
            meta["last_h"] = total_h
            cv.configure(height=total_h)
        cv._paint_card(cw, total_h)
        return h_changed

    def _relayout_c1(self, w_px: int | None = None):
        cv = self._c1
        cw = int(w_px or cv.winfo_width() or cv._card_meta["last_w"] or 0)
        if cw < 120:
            return
        top_win = self.winfo_toplevel()
        cv.delete("dyn")
        cv._hits.clear()
        self._c1_dyn_ids = {}

        IX = 32
        IR = cw - 32
        IW = max(240, IR - IX)
        IY = 24
        IB = 34
        y = IY

        # Cabeçalho Card 1
        cv.create_text(IX, y, text="1. Dados do Produto e Preços por Categoria", font=_get_font(12, "bold"), fill="#0B1B33", anchor="nw", tags="dyn")
        cv.create_text(IX, y + 22, text=_clip_label("Define os dados básicos e o preço de venda para balcão e categorias de clientes", max(140, IW - 240), 5.6), font=_get_font(9), fill="#64748B", anchor="nw", tags="dyn")

        px_s, py_s, pw_s, ph_s = IR - 102, y, 102, 26
        fill_c = "#ECFDF5" if self._prod_ativo else "#FEF2F2"
        bd_c = "#A7F3D0" if self._prod_ativo else "#FECACA"
        fg_c = "#15803D" if self._prod_ativo else "#B91C1C"
        txt_s = "Ativo (venda)" if self._prod_ativo else "Desativado"
        im_st = _get_cached_pill_img(top_win, pw_s, ph_s, 13, fill_c, bd_c)
        cv.create_image(px_s, py_s, image=im_st, anchor="nw", tags="dyn")
        cv.create_oval(px_s + 10, py_s + 10, px_s + 16, py_s + 16, fill=fg_c, outline="", tags="dyn")
        cv.create_text(px_s + 22, py_s + ph_s / 2.0 - 0.5, text=txt_s, font=_get_font(8.6, "bold"), fill=fg_c, anchor="w", tags="dyn")
        cv._hits.append((px_s, py_s, px_s + pw_s, py_s + ph_s, "toggle_ativo", None))

        cv.create_text(px_s - 12, py_s + 13, text=self._mode_text, font=_get_font(9), fill="#64748B", anchor="e", tags="dyn")
        y += 52

        # Linha 1: 4 campos básicos
        f_lbl = _get_font(9, "semibold")
        gap = 12
        col4_w = (IW - 3 * gap) / 4.0
        r1_ctrls = [
            ("Nome do Produto *", self._inp_nome),
            ("Código", self._inp_codigo),
            ("Categoria do Produto *", self._sel_prod_cat),
            ("Tipo de Rendimento *", self._sel_rend_modo),
        ]
        for ci, (lbl_t, ctrl) in enumerate(r1_ctrls):
            cx0 = int(round(IX + ci * (col4_w + gap)))
            cx1 = IR if ci == 3 else int(round(cx0 + col4_w))
            cv.create_text(cx0, y, text=lbl_t, font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
            self._place_ctrl(ctrl, cx0, y + 21, cx1 - cx0, 38)
        y += 21 + 38 + 12

        # Linha 2: Rendimento conforme modo selecionado
        modo = self._sel_rend_modo.get()
        col3_w = (IW - 2 * gap) / 3.0
        c0_x = IX
        c0_r = int(round(IX + col3_w))
        c1_x = c0_r + gap
        c1_r = int(round(c1_x + col3_w))
        c2_x = c1_r + gap

        if modo == "peso":
            self._hide_ctrl(self._inp_rend)
            cv.create_text(c0_x, y, text="Peso Total da Receita (g) *", font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
            self._place_ctrl(self._inp_peso_rec, c0_x, y + 21, c0_r - c0_x, 38)
            cv.create_text(c1_x, y, text="Massa por Forma / Unidade (g) *", font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
            self._place_ctrl(self._inp_peso_un, c1_x, y + 21, c1_r - c1_x, 38)
            cv.create_text(c2_x, y, text="Rendimento Calculado", font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
            _draw_rrect_on_canvas(cv, top_win, c2_x, y + 21, IR, y + 59, 8, self._rend_peso_bg, self._rend_peso_bd, tag="dyn")
            tid_r = cv.create_text(
                c2_x + 12,
                y + 40,
                text=_clip_label(self._rend_info_text, max(60, IR - c2_x - 24), 6.2),
                font=_get_font(9.2, "semibold"),
                fill=self._rend_peso_fg,
                anchor="w",
                tags="dyn",
            )
            self._c1_dyn_ids["rend"] = (tid_r, max(60, IR - c2_x - 24), c2_x, y + 21, IR, y + 59)
        else:
            self._hide_ctrl(self._inp_peso_rec)
            self._hide_ctrl(self._inp_peso_un)
            cv.create_text(c0_x, y, text="Rendimento por Lote (un) *", font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
            self._place_ctrl(self._inp_rend, c0_x, y + 21, c0_r - c0_x, 38)
            cv.create_text(c1_x, y, text="Resumo do Rendimento", font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
            _draw_rrect_on_canvas(cv, top_win, c1_x, y + 21, IR, y + 59, 8, "#F8FAFC", "#E2E8F0", tag="dyn")
            tid_r = cv.create_text(
                c1_x + 12,
                y + 40,
                text=_clip_label(self._rend_info_text, max(80, IR - c1_x - 24), 6.0),
                font=_get_font(9.2),
                fill=self._rend_info_fg,
                anchor="w",
                tags="dyn",
            )
            self._c1_dyn_ids["rend"] = (tid_r, max(80, IR - c1_x - 24), c1_x, y + 21, IR, y + 59)
        y += 21 + 38 + 16

        # Subseção Preços por Categoria de Cliente
        cv.create_text(IX, y, text="Preços por Categoria de Cliente", font=_get_font(10.5, "semibold"), fill="#0B1B33", anchor="nw", tags="dyn")
        cv.create_text(IX, y + 20, text="Balcão atende cliente comum; categorias de clientes cadastrados podem ter preços diferenciados", font=_get_font(8.8), fill="#64748B", anchor="nw", tags="dyn")
        y += 44

        btn_w = 116
        rem_w = max(180, IW - btn_w - gap)
        t_c0_w = int(rem_w * 5 / 9) - gap // 2
        t_c1_w = rem_w - t_c0_w - gap
        cv.create_text(IX, y, text="Categoria de Cliente", font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
        self._place_ctrl(self._sel_cli_cat, IX, y + 21, t_c0_w, 38)
        t1_x = IX + t_c0_w + gap
        cv.create_text(t1_x, y, text="Preço (R$)", font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
        self._place_ctrl(self._inp_tier_preco, t1_x, y + 21, t_c1_w, 38)
        self._draw_btn_pill(
            cv, IR - btn_w, y + 21, btn_w, 38, 8,
            "+ Adicionar", _get_font(9.8, "bold"), "#FFFFFF", _EMERALD_ACCENT, _EMERALD_HOVER, None,
            "add_tier", None,
        )
        y += 21 + 38 + 12

        # Tabela Preços por Categoria (caixa arredondada radius=10)
        n_rows = 1 + len(self._cat_tiers)
        tbl_h = 35 + n_rows * 50 + max(0, n_rows - 1)
        tbl_top = y
        tbl_bot = tbl_top + tbl_h
        _draw_rrect_on_canvas(cv, top_win, IX, tbl_top, IR, tbl_bot, 10, "#FFFFFF", "#E2E8F0", tag="dyn")

        t1_specs = [
            ("Categoria de Cliente", 32, "w", 14),
            ("Tipo", 20, "w", 8),
            ("Preço de Venda (R$)", 24, "w", 8),
            ("Margem", 12, "w", 8),
            ("Ação", 12, "e", -16),
        ]
        tot_u = 100.0
        f_th = _get_font(8.8, "semibold")
        acc_u = 0
        col_bounds = []
        for h_txt, wu, anc, pad_px in t1_specs:
            x0 = IX + int(IW * acc_u / tot_u)
            x1 = IX + int(IW * (acc_u + wu) / tot_u)
            col_bounds.append((x0, x1))
            px = (x1 + pad_px) if anc == "e" else (x0 + pad_px)
            cv.create_text(px, tbl_top + 17, text=h_txt, font=f_th, fill="#64748B", anchor=anc, tags="dyn")
            acc_u += wu
        cv.create_line(IX + 1, tbl_top + 34, IR, tbl_top + 34, fill="#E2E8F0", width=1, tags="dyn")

        _, custo_unit = self._get_current_custo_unit()
        ry = tbl_top + 35
        self._c1_dyn_ids["tier_margins"] = []

        all_tier_rows = [(-1, "Balcão (Cliente Comum)", "Cliente Comum", self._balcao_preco, self._balcao_entry, True)]
        for idx, tier in enumerate(self._cat_tiers):
            all_tier_rows.append((idx, tier["categoria"], "Categoria de Cliente", float(tier.get("preco", 0.0) or 0.0), tier.get("entry"), False))

        for pos_i, (t_idx, t_name, t_tipo, t_preco, t_ent, is_def) in enumerate(all_tier_rows):
            cy = ry + 25
            cv.create_text(
                col_bounds[0][0] + 14,
                cy,
                text=_clip_label(t_name, max(60, col_bounds[0][1] - col_bounds[0][0] - 20), 6.6),
                font=_get_font(9.5, "bold" if is_def else "semibold"),
                fill="#0B1B33",
                anchor="w",
                tags="dyn",
            )
            cv.create_text(
                col_bounds[1][0] + 8,
                cy,
                text=_clip_label(t_tipo, max(60, col_bounds[1][1] - col_bounds[1][0] - 14), 6.4),
                font=_get_font(9.2),
                fill="#475569",
                anchor="w",
                tags="dyn",
            )
            if t_ent is not None:
                ent_w = min(136, max(72, col_bounds[2][1] - col_bounds[2][0] - 16))
                self._place_ctrl(t_ent, col_bounds[2][0] + 8, ry + 8, ent_w, 34)

            pct = _calc_margin_pct(t_preco, custo_unit)
            m_bg, m_bd, m_fg = self._margin_colors(pct)
            mx = col_bounds[3][0] + 8
            my = cy - 12
            im_m = _get_cached_pill_img(top_win, 58, 24, 12, m_bg, m_bd)
            iid_m = cv.create_image(mx, my, image=im_m, anchor="nw", tags="dyn")
            tid_m = cv.create_text(mx + 29, my + 11.5, text=_format_pct_br(pct), font=_get_font(8.4, "bold"), fill=m_fg, anchor="center", tags="dyn")
            self._c1_dyn_ids["tier_margins"].append((t_idx, iid_m, tid_m))

            ax = col_bounds[4][1] - 14
            if is_def:
                cv.create_text(ax, cy, text="Padrão", font=_get_font(9), fill="#64748B", anchor="e", tags="dyn")
            else:
                hov_rem = (cv._hover_key == ("rem_tier", t_idx))
                cv.create_text(ax, cy, text="Remover", font=_get_font(9, "semibold"), fill="#B91C1C" if hov_rem else "#DC2626", anchor="e", tags="dyn")
                cv._hits.append((max(col_bounds[4][0], ax - 64), ry + 4, ax + 6, ry + 46, "rem_tier", t_idx))

            ry += 50
            if pos_i < len(all_tier_rows) - 1:
                cv.create_line(IX + 1, ry, IR, ry, fill="#EEF2F6", width=1, tags="dyn")
                ry += 1

        total_h = tbl_bot + IB
        if self._sync_card_geom(cv, cw, total_h) and hasattr(self, "_cv") and self._cv.winfo_exists():
            self._cv.refresh_scrollregion()

    @staticmethod
    def _margin_colors(pct: float) -> tuple[str, str, str]:
        if pct < -0.01:
            return "#FEF2F2", "#FECACA", "#DC2626"
        if pct < 15.0:
            return "#FFFBEB", "#FDE68A", "#D97706"
        return "#F0FDF4", "#BBF7D0", "#15803D"

    def _relayout_c2(self, w_px: int | None = None):
        cv = self._c2
        cw = int(w_px or cv.winfo_width() or cv._card_meta["last_w"] or 0)
        if cw < 120:
            return
        top_win = self.winfo_toplevel()
        cv.delete("dyn")
        cv._hits.clear()
        self._c2_kpi_ids = []

        IX = 32
        IR = cw - 32
        IW = max(240, IR - IX)
        IY = 24
        IB = 34
        y = IY

        cv.create_text(IX, y, text="2. Produção, Rendimento, Insumos e Custos", font=_get_font(12, "bold"), fill="#0B1B33", anchor="nw", tags="dyn")
        cv.create_text(IX, y + 22, text="Informe o rendimento do lote e os insumos usados para calcular o custo unitário", font=_get_font(9), fill="#64748B", anchor="nw", tags="dyn")
        y += 50

        f_st = _get_font(10.0, "bold")
        f_sc = _get_font(8.1, "bold")
        f_sd = _get_font(8.6)
        f_bt = _get_font(8.8, "semibold")
        f_lbl = _get_font(9, "semibold")
        f_th = _get_font(8.8, "semibold")

        for sec_k in self._sec_order:
            sec = self._ins_sections[sec_k]
            is_open = (self._open_ins_sec == sec_k)
            sec_items = [
                (gi, ins)
                for gi, ins in enumerate(self._insumos_used)
                if str(ins.get("uso_tipo") or "receita").strip().lower() == sec_k
            ]
            cnt = len(sec_items)
            tot_sec = sum(float(i.get("subtotal") or 0.0) for _, i in sec_items)

            if is_open:
                n_r = len(sec_items)
                tbl_h = 35 + (42 if n_r == 0 else n_r * 46 + max(0, n_r - 1))
                sec_h = 56 + 1 + 76 + tbl_h + 14
            else:
                tbl_h = 0
                sec_h = 56

            sec_top = y
            sec_bot = sec_top + sec_h
            _draw_rrect_on_canvas(cv, top_win, IX, sec_top, IR, sec_bot, 10, "#FFFFFF", "#CBD5E1" if is_open else "#E2E8F0", tag="dyn")

            id_t = cv.create_text(IX + 14, sec_top + 19, text=sec["title"], font=f_st, fill="#0B1B33", anchor="w", tags="dyn")
            bb_t = cv.bbox(id_t)
            tx_end = (bb_t[2] + 10) if bb_t else (IX + 170)

            if cnt == 0:
                cnt_txt, cnt_fg, cnt_bg = "0 itens", "#64748B", "#F1F5F9"
            else:
                it_lbl = "item" if cnt == 1 else "itens"
                cnt_txt = f"{cnt} {it_lbl} · {_format_brl(tot_sec)}"
                cnt_fg, cnt_bg = sec["acc_fg"], sec["acc_bg"]

            pw = max(62, len(cnt_txt) * 7 + 16)
            im_cnt = _get_cached_pill_img(top_win, pw, 20, 10, cnt_bg, None)
            cv.create_image(tx_end, sec_top + 19, image=im_cnt, anchor="w", tags="dyn")
            cv.create_text(tx_end + pw / 2.0, sec_top + 18.5, text=cnt_txt, font=f_sc, fill=cnt_fg, anchor="center", tags="dyn")

            cv.create_text(IX + 14, sec_top + 39, text=_clip_label(sec["desc"], max(140, IW - 124), 5.6), font=f_sd, fill="#64748B", anchor="w", tags="dyn")

            bw, bh = 80, 30
            bx, by = IR - bw - 12, sec_top + 13
            is_hov_hdr = (cv._hover_key == ("toggle_sec", sec_k))
            b_bg = "#E2E8F0" if is_hov_hdr else ("#F1F5F9" if is_open else "#F8FAFC")
            b_fg = "#1E293B" if is_open else "#334155"
            im_b = _get_cached_pill_img(top_win, bw, bh, 7, b_bg, "#CBD5E1")
            cv.create_image(bx, by, image=im_b, anchor="nw", tags="dyn")
            cv.create_text(bx + bw / 2.0, by + bh / 2.0 - 0.5, text="Fechar ▴" if is_open else "Abrir ▾", font=f_bt, fill=b_fg, anchor="center", tags="dyn")
            cv._hits.append((IX, sec_top, IR, sec_top + 56, "toggle_sec", sec_k))

            if is_open:
                cv.create_line(IX + 12, sec_top + 56, IR - 12, sec_top + 56, fill="#EEF2F6", width=1, tags="dyn")
                y_add = sec_top + 66
                in_l = IX + 14
                in_r = IR - 14
                in_w = max(200, in_r - in_l)
                gap = 12
                btn_w = 116
                rem_w = max(140, in_w - btn_w - gap)
                w0 = int(rem_w * 54 / 100) - gap
                w1 = int(rem_w * 24 / 100) - gap
                w2 = rem_w - w0 - w1 - 2 * gap

                x0 = in_l
                x1 = x0 + w0 + gap
                x2 = x1 + w1 + gap
                cv.create_text(x0, y_add, text=sec["item_lbl"], font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
                self._place_ctrl(sec["sel_item"], x0, y_add + 21, w0, 38)
                cv.create_text(x1, y_add, text="Qtd. Usada", font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
                self._place_ctrl(sec["inp_qtd"], x1, y_add + 21, w1, 38)
                cv.create_text(x2, y_add, text="Unid.", font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
                self._place_ctrl(sec["sel_un"], x2, y_add + 21, w2, 38)

                self._draw_btn_pill(
                    cv, in_r - btn_w, y_add + 21, btn_w, 38, 8,
                    "+ Adicionar", _get_font(9.8, "bold"), "#FFFFFF", _EMERALD_ACCENT, _EMERALD_HOVER, None,
                    "add_ins", sec_k,
                )

                # Tabela exclusiva desta seção
                tl = IX + 12
                tr = IR - 12
                tw = max(180, tr - tl)
                t_top = y_add + 21 + 38 + 12
                t_bot = t_top + tbl_h
                _draw_rrect_on_canvas(cv, top_win, tl, t_top, tr, t_bot, 10, "#FFFFFF", "#E2E8F0", tag="dyn")

                t2_specs = [
                    (sec["item_lbl"], 36, "w", 14),
                    ("Aplicação", 22, "w", 8),
                    ("Qtd.", 14, "w", 8),
                    ("Subtotal", 16, "w", 8),
                    ("Ação", 12, "e", -16),
                ]
                acc_u = 0
                c_bnds = []
                for h_txt, wu, anc, pad_px in t2_specs:
                    cx0 = tl + int(tw * acc_u / 100.0)
                    cx1 = tl + int(tw * (acc_u + wu) / 100.0)
                    c_bnds.append((cx0, cx1))
                    px = (cx1 + pad_px) if anc == "e" else (cx0 + pad_px)
                    cv.create_text(px, t_top + 17, text=h_txt, font=f_th, fill="#64748B", anchor=anc, tags="dyn")
                    acc_u += wu
                cv.create_line(tl + 1, t_top + 34, tr, t_top + 34, fill="#E2E8F0", width=1, tags="dyn")

                if not sec_items:
                    cv.create_text((tl + tr) / 2.0, t_top + 35 + 21, text=sec["empty_msg"], font=_get_font(9.1), fill="#64748B", anchor="center", tags="dyn")
                else:
                    ry = t_top + 35
                    for loc_i, (global_idx, ins) in enumerate(sec_items):
                        cy = ry + 23
                        apl = str(ins.get("aplicacao") or "receita").strip().lower()
                        uso = str(ins.get("uso_tipo") or sec_k).strip().lower()
                        nome_disp = f"{ins.get('nome', '')} ({ins.get('unidade', 'g')})"
                        qtd_disp = f"{_format_qty_num(float(ins.get('quantidade', 0.0)))} {ins.get('unidade', 'g')}"
                        sub_disp = _format_brl(float(ins.get("subtotal", 0.0)))
                        if apl == "unidade":
                            sub_disp = f"{sub_disp} / un"

                        cv.create_text(
                            c_bnds[0][0] + 14, cy,
                            text=_clip_label(nome_disp, max(60, c_bnds[0][1] - c_bnds[0][0] - 20), 6.6),
                            font=_get_font(9.5, "semibold"), fill="#0B1B33", anchor="w", tags="dyn",
                        )

                        if uso == "embalagem":
                            b_txt, b_bg, b_bd, b_fg = "Embalagem (1x)", "#F0FDFA", "#99F6E4", "#0F766E"
                        elif uso == "unta_forma" or apl == "unidade":
                            b_txt, b_bg, b_bd, b_fg = "Untar forma (1x)", "#FFFBEB", "#FDE68A", "#B45309"
                        else:
                            b_txt, b_bg, b_bd, b_fg = "Receita (÷ rend.)", "#EFF6FF", "#BFDBFE", "#1D4ED8"
                        ab_w = 114
                        ab_x = c_bnds[1][0] + 8
                        ab_y = cy - 12
                        im_ab = _get_cached_pill_img(top_win, ab_w, 24, 12, b_bg, b_bd)
                        cv.create_image(ab_x, ab_y, image=im_ab, anchor="nw", tags="dyn")
                        cv.create_text(ab_x + ab_w / 2.0, ab_y + 11.5, text=b_txt, font=_get_font(8.3, "bold"), fill=b_fg, anchor="center", tags="dyn")

                        cv.create_text(c_bnds[2][0] + 8, cy, text=qtd_disp, font=_get_font(9.5), fill="#334155", anchor="w", tags="dyn")
                        cv.create_text(c_bnds[3][0] + 8, cy, text=sub_disp, font=_get_font(9.5, "semibold"), fill="#0B1B33", anchor="w", tags="dyn")

                        ax = c_bnds[4][1] - 14
                        hov_rem = (cv._hover_key == ("rem_ins", global_idx))
                        cv.create_text(ax, cy, text="Remover", font=_get_font(9, "semibold"), fill="#B91C1C" if hov_rem else "#DC2626", anchor="e", tags="dyn")
                        cv._hits.append((max(c_bnds[4][0], ax - 64), ry + 4, ax + 6, ry + 42, "rem_ins", global_idx))

                        ry += 46
                        if loc_i < len(sec_items) - 1:
                            cv.create_line(tl + 1, ry, tr, ry, fill="#EEF2F6", width=1, tags="dyn")
                            ry += 1
            else:
                self._hide_ctrl(sec["sel_item"])
                self._hide_ctrl(sec["inp_qtd"])
                self._hide_ctrl(sec["sel_un"])

            y = sec_bot + 8

        # Linha dos 4 KPIs
        y += 4
        k_gap = 10
        kw = (IW - 3 * k_gap) / 4.0
        f_kt = _get_font(8.6)
        f_kv = _get_font(12.5, "bold")
        f_ks = _get_font(8.2)
        for ki, (kt, kv, ks, kfg) in enumerate(self._kpi_data):
            kx0 = int(round(IX + ki * (kw + k_gap)))
            kx1 = IR if ki == 3 else int(round(kx0 + kw))
            _draw_rrect_on_canvas(cv, top_win, kx0, y, kx1, y + 90, 10, "#FFFFFF", "#E2E8F0", tag="dyn")
            cv.create_text(kx0 + 14, y + 18, text=_clip_label(kt, max(60, kx1 - kx0 - 24), 5.8), font=f_kt, fill="#64748B", anchor="w", tags="dyn")
            id_v = cv.create_text(kx0 + 14, y + 44, text=kv, font=f_kv, fill=kfg, anchor="w", tags="dyn")
            id_s = cv.create_text(kx0 + 14, y + 70, text=_clip_label(ks, max(60, kx1 - kx0 - 24), 5.4), font=f_ks, fill="#64748B", anchor="w", tags="dyn")
            self._c2_kpi_ids.append((id_v, id_s, max(60, kx1 - kx0 - 24)))
        y += 90

        total_h = y + IB
        if self._sync_card_geom(cv, cw, total_h) and hasattr(self, "_cv") and self._cv.winfo_exists():
            self._cv.refresh_scrollregion()

    def _relayout_c3(self, w_px: int | None = None):
        cv = self._c3
        cw = int(w_px or cv.winfo_width() or cv._card_meta["last_w"] or 0)
        if cw < 120:
            return
        cv.delete("dyn")
        cv._hits.clear()

        IX = 32
        IR = cw - 32
        IW = max(240, IR - IX)
        IY = 24
        IB = 34
        y = IY

        cv.create_text(IX, y, text="3. Dados Fiscais NFC-e (MEI · CRT = 4)", font=_get_font(12, "bold"), fill="#0B1B33", anchor="nw", tags="dyn")
        sub_max_w = max(120, IW - (258 if self._fiscal_expanded else 104))
        self._c3_fisc_sub_tid = cv.create_text(
            IX, y + 22,
            text=_clip_label(self._fisc_sub_text, sub_max_w, 5.6),
            font=_get_font(9), fill="#64748B", anchor="nw", tags="dyn",
        )

        btn_t_w = 88
        self._draw_btn_pill(
            cv, IR - btn_t_w, y, btn_t_w, 34, 8,
            "Fechar ▴" if self._fiscal_expanded else "Editar ▾",
            _get_font(9.2, "semibold"),
            "#1E293B" if self._fiscal_expanded else "#334155",
            "#F1F5F9" if self._fiscal_expanded else "#F8FAFC",
            "#E2E8F0" if self._fiscal_expanded else "#F1F5F9",
            "#CBD5E1",
            "toggle_fisc", None,
        )
        hdr_hit_r = IR - btn_t_w - 8
        if self._fiscal_expanded:
            btn_a_w = 152
            bx_a = IR - btn_t_w - 8 - btn_a_w
            self._draw_btn_pill(
                cv, bx_a, y, btn_a_w, 34, 8,
                "Aplicar na categoria", _get_font(9.2, "semibold"), "#1D4ED8", "#EFF6FF", "#DBEAFE", "#BFDBFE",
                "apply_fisc", None,
            )
            hdr_hit_r = bx_a - 8
        cv._hits.append((IX, y, max(IX + 80, hdr_hit_r), y + 42, "toggle_fisc", None))
        y += 50

        if self._fiscal_expanded:
            f_lbl = _get_font(9, "semibold")
            gap = 12
            col3_w = (IW - 2 * gap) / 3.0
            f1 = [
                ("NCM (8 dígitos) *", self._inp_ncm),
                ("CFOP (MEI CRT 4) *", self._sel_cfop),
                ("CSOSN (MEI CRT 4) *", self._sel_csosn),
            ]
            for ci, (lt, ctrl) in enumerate(f1):
                cx0 = int(round(IX + ci * (col3_w + gap)))
                cx1 = IR if ci == 2 else int(round(cx0 + col3_w))
                cv.create_text(cx0, y, text=lt, font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
                self._place_ctrl(ctrl, cx0, y + 21, cx1 - cx0, 38)
            y += 21 + 38 + 10

            f2 = [
                ("Origem da Mercadoria", self._sel_origem),
                ("Unidade Tributável", self._sel_un_trib),
                ("CEST (opcional — 7 dígitos)", self._inp_cest),
            ]
            for ci, (lt, ctrl) in enumerate(f2):
                cx0 = int(round(IX + ci * (col3_w + gap)))
                cx1 = IR if ci == 2 else int(round(cx0 + col3_w))
                cv.create_text(cx0, y, text=lt, font=f_lbl, fill="#334155", anchor="nw", tags="dyn")
                self._place_ctrl(ctrl, cx0, y + 21, cx1 - cx0, 38)
            y += 21 + 38 + 8
        else:
            for ctrl in (self._inp_ncm, self._sel_cfop, self._sel_csosn, self._sel_origem, self._sel_un_trib, self._inp_cest):
                self._hide_ctrl(ctrl)

        y += 8
        cv.create_line(IX, y, IR, y, fill="#EEF2F6", width=1, tags="dyn")
        y += 14

        if self._prod_ativo:
            t_txt, t_fg, t_bg, t_hov, t_bd = "Desativar Produto", "#B91C1C", "#FEF2F2", "#FEE2E2", "#FECACA"
        else:
            t_txt, t_fg, t_bg, t_hov, t_bd = "Reativar Produto", "#15803D", "#ECFDF5", "#D1FAE5", "#A7F3D0"
        self._draw_btn_pill(
            cv, IX, y, 148, 38, 8,
            t_txt, _get_font(9.5, "semibold"), t_fg, t_bg, t_hov, t_bd,
            "toggle_ativo", None,
        )
        if self._editing_prod is not None:
            self._draw_btn_pill(
                cv, IX + 156, y, 128, 38, 8,
                "Excluir Produto", _get_font(9.5, "semibold"), "#DC2626", "#FFFFFF", "#FEF2F2", "#FCA5A5",
                "delete", None,
            )

        self._draw_btn_pill(
            cv, IR - 138, y, 138, 38, 8,
            "Salvar Produto", _get_font(9.8, "bold"), "#FFFFFF", _EMERALD_ACCENT, _EMERALD_HOVER, None,
            "save", None,
        )
        self._draw_btn_pill(
            cv, IR - 138 - 10 - 98, y, 98, 38, 8,
            "Cancelar", _get_font(9.8, "semibold"), "#1E293B", "#FFFFFF", "#F1F5F9", "#CBD5E1",
            "cancel", None,
        )
        y += 38

        total_h = y + IB
        if self._sync_card_geom(cv, cw, total_h) and hasattr(self, "_cv") and self._cv.winfo_exists():
            self._cv.refresh_scrollregion()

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

    def _close_all_selects(self):
        for sel in self._selects:
            sel.close_popup()

    def _rebuild_tier_entries(self):
        for w in self._tier_entry_widgets:
            try:
                if w.winfo_exists():
                    w.destroy()
            except Exception:
                pass
        self._tier_entry_widgets = []

        if hasattr(self, "_balcao_entry") and self._balcao_entry.winfo_exists():
            self._balcao_entry.set(f"R$ {self._balcao_preco:.2f}".replace(".", ","))

        for idx, tier in enumerate(self._cat_tiers):
            val_txt = f"R$ {float(tier.get('preco', 0.0) or 0.0):.2f}".replace(".", ",")
            ent = _RoundedEntry(
                self._c1,
                initial=val_txt,
                height=34,
                width=136,
                radius=7,
                on_change=lambda v_str, i=idx: self._on_tier_price_change(i, v_str),
            )
            tier["entry"] = ent
            self._tier_entry_widgets.append(ent)

    def load_product(self, prod: dict | None = None):
        self._close_all_selects()
        self._editing_prod = dict(prod) if prod else None
        is_edit = self._editing_prod is not None

        prod_cats = [c for c in get_categorias(force_reload=True) if c.get("id") != "todos"]
        cat_opts = [(str(c["nome"]).strip().upper(), _format_cat_display(c["nome"])) for c in prod_cats]
        if not cat_opts:
            cat_opts = [("PANIFICADORA", "Panificadora")]

        cur_cat = str((prod or {}).get("categoria") or cat_opts[0][0]).strip().upper()
        if all(k != cur_cat for k, _ in cat_opts):
            cat_opts.append((cur_cat, _format_cat_display(cur_cat)))
        self._sel_prod_cat.set_options(cat_opts, selected_key=cur_cat)

        cli_cats = get_cliente_categorias(force_reload=True)
        cli_opts = [(c, c) for c in (cli_cats or ["Varejo"])]
        self._sel_cli_cat.set_options(cli_opts, selected_key=cli_opts[0][0])

        insumos_db = get_all_insumos(force_reload=True)
        self._insumos_catalog = {i["id"]: i for i in insumos_db}
        cat_insumos = [
            i for i in insumos_db
            if str(i.get("categoria") or "Insumo").strip().casefold() == "insumo"
        ]
        ing_only = sorted(
            [
                i for i in cat_insumos
                if str(i.get("subcategoria") or "Insumo").strip().casefold() != "embalagem"
            ],
            key=lambda x: (_norm_text(x.get("nome", "")), str(x.get("nome", "")).casefold()),
        )
        emb_only = sorted(
            [
                i for i in cat_insumos
                if str(i.get("subcategoria") or "").strip().casefold() == "embalagem"
            ],
            key=lambda x: (_norm_text(x.get("nome", "")), str(x.get("nome", "")).casefold()),
        )
        ing_opts = [(i["id"], f"{i['nome']} ({i['unidade']})") for i in ing_only] or [("", "Nenhum insumo cadastrado")]
        emb_opts = [(i["id"], f"{i['nome']} ({i['unidade']})") for i in emb_only] or [("", "Nenhuma embalagem cadastrada (cadastre em Insumos)")]

        for sec_k in self._sec_order:
            sec = self._ins_sections[sec_k]
            opts = emb_opts if sec_k == "embalagem" else ing_opts
            sec["sel_item"].set_options(opts, selected_key=opts[0][0])
            sec["inp_qtd"].set("")
            self._on_insumo_select_change(sec_k)

        def _infer_uso_tipo(item_dict: dict) -> str:
            raw_u = str(item_dict.get("uso_tipo") or "").strip().lower()
            if raw_u in ("receita", "unta_forma", "embalagem"):
                return raw_u
            apl_v = str(item_dict.get("aplicacao") or "receita").strip().lower()
            if apl_v != "unidade":
                return "receita"
            meta_i = self._insumos_catalog.get(item_dict.get("insumo_id"), {})
            if str(meta_i.get("subcategoria") or "").strip().casefold() == "embalagem":
                return "embalagem"
            if "embalag" in str(item_dict.get("nome") or "").casefold():
                return "embalagem"
            return "unta_forma"

        if is_edit:
            cod_disp = _format_prod_code(self._editing_prod)
            self._mode_text = f"Editando {cod_disp}"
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
                        "uso_tipo": _infer_uso_tipo(x),
                    }
                    for x in (self._editing_prod.get("insumos") or [])
                    if isinstance(x, dict)
                ],
                key=lambda x: (
                    {"receita": 0, "unta_forma": 1, "embalagem": 2}.get(str(x.get("uso_tipo") or "receita"), 0),
                    _norm_text(x.get("nome", "")),
                    str(x.get("aplicacao", "")),
                ),
            )
            self._prod_ativo = bool(self._editing_prod.get("ativo", True))
        else:
            self._mode_text = "Novo cadastro"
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
            self._prod_ativo = True

        self._open_ins_sec = None
        fisc_vals = get_produto_fiscal(self._editing_prod)
        self._inp_ncm.set(fisc_vals.get("ncm") or "19059090")
        self._sel_cfop.set(fisc_vals.get("cfop") or "5102")
        self._sel_csosn.set(fisc_vals.get("csosn") or "102")
        self._sel_origem.set(fisc_vals.get("origem") or "0")
        self._sel_un_trib.set(fisc_vals.get("unidade_tributavel") or "UN")
        self._inp_cest.set(fisc_vals.get("cest") or "")
        self._fiscal_expanded = False
        self._refresh_fiscal_summary_label()

        self._inp_tier_preco.set("")
        self._rebuild_tier_entries()
        self._recalc_all(paint=False)
        self._relayout_c1()
        self._relayout_c2()
        self._relayout_c3()
        self._cv.refresh_scrollregion()
        self._cv.yview_moveto(0.0)
        self.after(30, self._inp_nome.focus_input)

    def _set_prod_ativo_ui(self, ativo: bool):
        self._prod_ativo = bool(ativo)
        if hasattr(self, "_c1"):
            self._relayout_c1()
        if hasattr(self, "_c3"):
            self._relayout_c3()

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
        self._recalc_all(paint=False)
        self._relayout_c1()
        if hasattr(self, "_cv") and self._cv.winfo_exists():
            self._cv.refresh_scrollregion()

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

    def _get_current_custo_unit(self) -> tuple[dict, float]:
        rend, _ = self._get_effective_rendimento()
        costs = compute_product_costs(self._insumos_used, rend)
        return costs, float(costs.get("custo_unitario", 0.0) or 0.0)

    def _render_tiers_table(self):
        self._rebuild_tier_entries()
        self._relayout_c1()

    def _toggle_ins_section(self, sec_key: str | None = None):
        if not hasattr(self, "_ins_sections"):
            return
        self._close_all_selects()
        if sec_key is None or self._open_ins_sec == sec_key:
            target = None
        else:
            target = sec_key
        self._open_ins_sec = target
        self._relayout_c2()
        if hasattr(self, "_cv") and self._cv.winfo_exists():
            self._cv.refresh_scrollregion()

    def _render_insumos_table(self):
        self._relayout_c2()

    def _recalc_all(self, paint: bool = True):
        if not hasattr(self, "_c1"):
            return
        rend, rend_valid = self._get_effective_rendimento()
        modo = self._sel_rend_modo.get() if hasattr(self, "_sel_rend_modo") else "unidades"

        peso_flip = False
        if modo == "peso":
            p_rec = _parse_num_br(self._inp_peso_rec.get(), 0.0)
            p_un = _parse_num_br(self._inp_peso_un.get(), 0.0)
            if p_rec > 0 and p_un > 0:
                rend_fmt = f"{rend:.2f}".replace(".", ",")
                new_bg, new_bd, new_fg = "#F0FDF4", "#BBF7D0", "#15803D"
                self._rend_info_text = f"{rend_fmt} un  ({_format_qty_num(p_rec)} g ÷ {_format_qty_num(p_un)} g)"
            else:
                new_bg, new_bd, new_fg = "#FFFBEB", "#FDE68A", "#B45309"
                self._rend_info_text = "Informe peso da receita e da forma (> 0)"
            if new_bg != self._rend_peso_bg or new_bd != self._rend_peso_bd:
                peso_flip = True
            self._rend_peso_bg, self._rend_peso_bd, self._rend_peso_fg = new_bg, new_bd, new_fg
        else:
            if rend_valid:
                self._rend_info_text = f"Receita rende {_format_qty_num(rend)} {'unidade' if abs(rend - 1.0) < 1e-6 else 'unidades'}"
                self._rend_info_fg = "#475569"
            else:
                self._rend_info_text = "Informe um rendimento maior que zero"
                self._rend_info_fg = "#DC2626"

        costs = compute_product_costs(self._insumos_used, rend)
        custo_receita = costs["custo_receita_lote"]
        custo_massa_un = costs["custo_massa_unitario"]
        custo_extras_un = costs["custo_extras_unidade"]
        custo_unit = costs["custo_unitario"]
        rend_disp = f"{rend:.2f}".replace(".", ",")
        m_balcao = _calc_margin_pct(self._balcao_preco, custo_unit)

        self._kpi_data = [
            ("Custo da Receita (Massa)", _format_brl(custo_receita), f"{_format_brl(custo_massa_un)} / un (÷ {rend_disp})", "#0B1B33"),
            ("Untagem / Embalagem", _format_brl(custo_extras_un), "Direto por unidade (1x)", "#B45309"),
            ("Custo Unitário Final", _format_brl(custo_unit), "Massa + Untagem/Emb.", "#0B1B33"),
            ("Margem (Balcão / Comum)", _format_pct_br(m_balcao), "Sobre preço de balcão", "#DC2626" if m_balcao < -0.01 else "#15803D"),
        ]

        if not paint:
            return

        if peso_flip:
            self._relayout_c1()
        else:
            r_info = self._c1_dyn_ids.get("rend")
            if r_info is not None:
                tid_r, max_px, *_ = r_info
                fg_r = self._rend_peso_fg if modo == "peso" else self._rend_info_fg
                self._c1.itemconfigure(tid_r, text=_clip_label(self._rend_info_text, max_px, 6.0), fill=fg_r)

            top_win = self.winfo_toplevel()
            for t_idx, iid_m, tid_m in self._c1_dyn_ids.get("tier_margins", ()):
                pr = self._balcao_preco if t_idx < 0 else (
                    float(self._cat_tiers[t_idx].get("preco", 0.0) or 0.0) if 0 <= t_idx < len(self._cat_tiers) else 0.0
                )
                pct = _calc_margin_pct(pr, custo_unit)
                m_bg, m_bd, m_fg = self._margin_colors(pct)
                im_m = _get_cached_pill_img(top_win, 58, 24, 12, m_bg, m_bd)
                self._c1.itemconfigure(iid_m, image=im_m)
                self._c1.itemconfigure(tid_m, text=_format_pct_br(pct), fill=m_fg)

        if len(self._c2_kpi_ids) == 4:
            for idx, (id_v, id_s, max_pw) in enumerate(self._c2_kpi_ids):
                _, kv, ks, kfg = self._kpi_data[idx]
                self._c2.itemconfigure(id_v, text=kv, fill=kfg)
                self._c2.itemconfigure(id_s, text=_clip_label(ks, max_pw, 5.4))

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
        self._rebuild_tier_entries()
        self._recalc_all(paint=False)
        self._relayout_c1()
        self._recalc_all(paint=True)
        if hasattr(self, "_cv") and self._cv.winfo_exists():
            self._cv.refresh_scrollregion()

    def force_immediate_responsive_layout(self, w: int | None = None, h: int | None = None, fast_only: bool = False):
        """Redimensionamento instantâneo dos 3 Canvas sem cascatas de frames ou labels."""
        try:
            cw = max(320, int(w) - 62) if (w is not None and int(w) > 160) else None
            for card in (getattr(self, "_c1", None), getattr(self, "_c2", None), getattr(self, "_c3", None)):
                if card is None or not card.winfo_exists():
                    continue
                target_w = cw or int(card.winfo_width() or card._card_meta["last_w"] or 0)
                if target_w >= 120 and (target_w != card._card_meta["last_w"] or not fast_only):
                    card._relayout(target_w)
            if not fast_only:
                for card in (getattr(self, "_c1", None), getattr(self, "_c2", None), getattr(self, "_c3", None)):
                    if card is None or not card.winfo_exists():
                        continue
                    for ch in card.winfo_children():
                        if ch.winfo_manager() and hasattr(ch, "_redraw"):
                            try:
                                ch._redraw()
                            except Exception:
                                pass
                if hasattr(self, "_cv") and self._cv.winfo_exists():
                    self._cv.refresh_scrollregion()
        except Exception:
            pass

    def _on_remove_tier(self, idx: int):
        self._sync_tier_inputs()
        if 0 <= idx < len(self._cat_tiers):
            self._cat_tiers.pop(idx)
            self._rebuild_tier_entries()
            self._recalc_all(paint=False)
            self._relayout_c1()
            self._recalc_all(paint=True)

    def _on_insumo_select_change(self, sec_key: str = "receita"):
        sec = getattr(self, "_ins_sections", {}).get(sec_key)
        if not sec:
            return
        ins_id = sec["sel_item"].get()
        ins_meta = getattr(self, "_insumos_catalog", {}).get(ins_id)
        base_un = str((ins_meta or {}).get("unidade") or "un").strip() or "un"
        u_opts = _compatible_units(base_un)
        sec["sel_un"].set_options(u_opts, selected_key=u_opts[0][0])

    def _on_add_insumo(self, sec_key: str = "receita"):
        sec = getattr(self, "_ins_sections", {}).get(sec_key)
        if not sec:
            return
        ins_id = sec["sel_item"].get()
        ins_meta = self._insumos_catalog.get(ins_id)
        if not ins_meta:
            if self._app and hasattr(self._app, "show_toast"):
                msg_empty = (
                    "Cadastre um item com subcategoria Embalagem em Insumos primeiro."
                    if sec_key == "embalagem"
                    else "Cadastre um item na categoria Insumo primeiro."
                )
                self._app.show_toast(msg_empty)
            return
        qtd = _parse_num_br(sec["inp_qtd"].get(), 0.0)
        if qtd <= 0:
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Informe a quantidade usada do insumo.")
            else:
                messagebox.showwarning("Insumo", "Informe a quantidade usada do insumo.")
            sec["inp_qtd"].focus_input()
            return

        apl = sec["default_apl"]
        base_un = str(ins_meta.get("unidade") or "g").strip() or "g"
        used_un = str(sec["sel_un"].get() or base_un).strip() or base_un
        factor = _unit_conversion_factor(used_un, base_un)
        cu_base = float(ins_meta.get("custo_unitario", 0.0) or 0.0)
        cu_eff = round(cu_base * factor, 6)

        merged = False
        for cur in self._insumos_used:
            cur_apl = str(cur.get("aplicacao") or "receita").strip().lower()
            cur_uso = str(cur.get("uso_tipo") or "receita").strip().lower()
            cur_un = str(cur.get("unidade") or base_un).strip()
            if cur.get("insumo_id") == ins_id and cur_uso == sec_key and cur_apl == apl and cur_un == used_un:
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
                "uso_tipo": sec_key,
                "quantidade": round(qtd, 4),
                "custo_unitario": cu_eff,
                "subtotal": round(qtd * cu_eff, 4),
            })
        self._insumos_used.sort(
            key=lambda x: (
                {"receita": 0, "unta_forma": 1, "embalagem": 2}.get(str(x.get("uso_tipo") or "receita"), 0),
                _norm_text(x.get("nome", "")),
                str(x.get("aplicacao", "")),
            )
        )

        sec["inp_qtd"].set("")
        self._recalc_all(paint=False)
        self._relayout_c2()
        self._recalc_all(paint=True)
        if hasattr(self, "_cv") and self._cv.winfo_exists():
            self._cv.refresh_scrollregion()

    def _on_remove_insumo(self, idx: int):
        if 0 <= idx < len(self._insumos_used):
            self._insumos_used.pop(idx)
            self._recalc_all(paint=False)
            self._relayout_c2()
            self._recalc_all(paint=True)
            if hasattr(self, "_cv") and self._cv.winfo_exists():
                self._cv.refresh_scrollregion()

    def _refresh_fiscal_summary_label(self):
        ncm = (self._inp_ncm.get().strip() or "19059090") if hasattr(self, "_inp_ncm") else "19059090"
        cfop = (self._sel_cfop.get().strip() or "5102") if hasattr(self, "_sel_cfop") else "5102"
        csosn = (self._sel_csosn.get().strip() or "102") if hasattr(self, "_sel_csosn") else "102"
        if self._fiscal_expanded:
            self._fisc_sub_text = f"Padrão bolos preenchido (NCM {ncm} · CFOP {cfop} · CSOSN {csosn}) — ajuste abaixo se necessário"
        else:
            self._fisc_sub_text = f"NCM {ncm} · CFOP {cfop} · CSOSN {csosn} (padrão preenchido — clique para editar)"
        if getattr(self, "_c3_fisc_sub_tid", None) is not None and hasattr(self, "_c3") and self._c3.winfo_exists():
            try:
                self._c3.itemconfigure(self._c3_fisc_sub_tid, text=self._fisc_sub_text)
            except Exception:
                pass

    def _toggle_fiscal_section(self, open_flag: bool | None = None):
        target = (not self._fiscal_expanded) if open_flag is None else bool(open_flag)
        self._close_all_selects()
        self._fiscal_expanded = target
        self._refresh_fiscal_summary_label()
        self._relayout_c3()
        if hasattr(self, "_cv") and self._cv.winfo_exists():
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
                    "uso_tipo": str(i.get("uso_tipo") or "receita").strip().lower(),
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
        self._shell = shell
        self._card = shell.body

        # Topo do card: Produtos Cadastrados + contador de registros (Canvas único sem ghosting)
        self._count_text = "0 registros"
        self._top_hdr_cv = tk.Canvas(self._card, height=48, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._top_hdr_cv.pack(side="top", fill="x")
        self._top_hdr_last_w = 0
        self._top_hdr_cv.bind("<Configure>", lambda e: self._draw_top_hdr(e.width) if e.width != self._top_hdr_last_w else None)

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
        self._count_text = f"{n} registro" if n == 1 else f"{n} registros"
        self._draw_top_hdr()
        self._hover_row = None
        self._hover_btn = None
        self._draw_rows()
        self._tbl_cv.yview_moveto(0.0)

    def _draw_top_hdr(self, w_px: int | None = None):
        cv = getattr(self, "_top_hdr_cv", None)
        if cv is None or not cv.winfo_exists():
            return
        cw = int(w_px or cv.winfo_width() or 1100)
        if cw < 120:
            return
        self._top_hdr_last_w = cw
        cv.delete("all")
        cv.create_text(20, 24, text="Produtos Cadastrados", font=_get_font(12, "bold"), fill="#0B1B33", anchor="w")
        cv.create_text(cw - 20, 24, text=self._count_text, font=_get_font(9.5), fill="#64748B", anchor="e")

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
        try:
            in_drag = bool(getattr(self.winfo_toplevel(), "_in_native_resize", False))
        except Exception:
            in_drag = False
        min_step = 18 if in_drag else 2
        if event.width > 120 and abs(event.width - self._last_cv_w) >= min_step:
            self._last_cv_w = event.width
            self._draw_rows()

    def force_immediate_responsive_layout(self, w: int | None = None, h: int | None = None, fast_only: bool = False):
        """Mantém tabela de produtos ou formulário sincronizado com resize/maximizar/minimizar."""
        try:
            if self._form_open and self._form_view is not None and self._form_view.winfo_exists():
                self._form_view.force_immediate_responsive_layout(w, h, fast_only=fast_only)
                return
            if not fast_only:
                if hasattr(self, "_shell") and self._shell.winfo_exists():
                    self._shell.restore_shadow_chrome()
                if hasattr(self, "_tbl_hdr_cv") and self._tbl_hdr_cv.winfo_exists():
                    self._draw_header_row()
                if hasattr(self, "_tbl_cv") and self._tbl_cv.winfo_exists():
                    cur_cw = int(self._tbl_cv.winfo_width() or 0)
                    if cur_cw > 120 and cur_cw != self._last_cv_w:
                        self._last_cv_w = cur_cw
                        self._draw_rows()
        except Exception:
            pass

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

    def force_immediate_responsive_layout(self, w: int | None = None, h: int | None = None, fast_only: bool = False):
        if self._form_open and self._form_view is not None and self._form_view.winfo_exists():
            self._form_view.force_immediate_responsive_layout(w=w, h=h, fast_only=fast_only)
            return
        try:
            if hasattr(self, "_shell") and self._shell.winfo_exists() and hasattr(self._shell, "_redraw"):
                self._shell._redraw()
            if hasattr(self, "_top_hdr_cv") and self._top_hdr_cv.winfo_exists():
                self._draw_top_hdr()
            if not fast_only:
                if hasattr(self, "_tbl_hdr_cv") and self._tbl_hdr_cv.winfo_exists():
                    self._draw_header_row()
                if hasattr(self, "_tbl_cv") and self._tbl_cv.winfo_exists():
                    self._draw_rows()
        except Exception:
            pass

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
