"""
PDV - Ponto de Venda
Página: Abertura de Caixa (PDV)
Visual limpo com card branco flutuante em sombra 9-slice sobre fundo bege suave (#F7F5EE),
campos com linha inferior nítida (PDV, Usuário, Senha com Mostrar/Ocultar) e botão ABRIR CAIXA.
"""

import datetime
import json
import os
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from components.ui_primitives import present_rounded_popup, scroll_canvas_wheel
from data.pdvs_db import get_active_pdvs
from data.vendedores_db import get_active_users, set_active_vendedor
from pages.area_admin import (
    _CrispText,
    _FloatingCard,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
)
from pages.cadastro_produtos import _LayeredPopupShadow, _clip_popup_rounded, _set_win32_owner
from pages.login import _make_check_img, _make_tri_down_img

_BG_SCREEN = "#F7F5EE"
_TEXT_DARK = "#0F172A"
_TEXT_LABEL = "#1E293B"
_TEXT_SUB = "#475569"
_TEXT_PH = "#7C8492"
_LINE_IDLE = "#CBD5E1"
_LINE_HOVER = "#94A3B8"
_LINE_ERROR = "#DC2626"
_BRAND = COLORS.get("primary", "#0B1B33")
_BRAND_HOVER = COLORS.get("primary_hover", "#162B4E")
_SELECTED_BG = COLORS.get("selected_bg", "#EAEFF8")
_SELECTED_HOVER = "#DFE7F4"
_BTN_DISABLED_BG = "#DCE2E8"
_BTN_DISABLED_FG = "#64748B"


def _make_smile_icon(size: int = 30, color_hex: str = _TEXT_DARK, master=None):
    """Desenha ícone circular de boas-vindas com sorriso em 4x supersampling LANCZOS."""
    sc = 4
    S = size * sc
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = _hex_to_rgba(color_hex)
    stroke = max(2, int(round(2.1 * sc)))
    pad = int(round(1.6 * sc))

    # Aro externo
    d.ellipse([pad, pad, S - 1 - pad, S - 1 - pad], outline=col, width=stroke)

    # Olhos
    er = 1.65 * sc
    ey = S * 0.39
    for ex in (S * 0.36, S * 0.64):
        d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=col)

    # Sorriso em arco suave
    mx_pad = S * 0.29
    my_top = S * 0.30
    my_bot = S * 0.72
    d.arc([mx_pad, my_top, S - mx_pad, my_bot], start=25, end=155, fill=col, width=stroke)

    return ImageTk.PhotoImage(im.resize((size, size), Image.Resampling.LANCZOS), master=master)


class _UnderlineSelect(tk.Canvas):
    """Seletor dropdown limpo com linha inferior e popup flutuante sombreado."""

    _instances: list = []

    def __init__(
        self,
        parent,
        options: list[tuple[str, str]],
        placeholder: str = "Selecione...",
        height: int = 36,
        bg_outer: str = "#FFFFFF",
        on_change=None,
    ):
        super().__init__(
            parent, width=10, height=height, bg=bg_outer,
            bd=0, highlightthickness=0, cursor="hand2",
        )
        _UnderlineSelect._instances = [s for s in _UnderlineSelect._instances if s.winfo_exists()]
        _UnderlineSelect._instances.append(self)

        self._h = height
        self._bg_outer = bg_outer
        self._placeholder = placeholder
        self._items = list(options or [])
        self._selected_key = ""
        self._on_change = on_change
        self._hovered = False
        self._open = False
        self._error = False
        self._popup = None
        self._bind_id = None
        self._last_w = 0
        self._pop_imgs = []

        self._ico_tri = _make_tri_down_img((9, 5), _TEXT_DARK, master=self)
        self._ico_check = _make_check_img((12, 12), _BRAND, master=self)

        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", self._toggle_popup)
        self.bind("<Destroy>", lambda _e: self.close_popup(redraw=False))

    def set_options(self, options: list[tuple[str, str]]):
        self._items = list(options or [])
        if self._selected_key and all(k != self._selected_key for k, _ in self._items):
            self._selected_key = ""
        self._redraw()

    def get(self) -> str:
        return self._selected_key

    def get_label(self) -> str:
        for k, lbl in self._items:
            if k == self._selected_key:
                return lbl
        return self._placeholder

    def set(self, key: str):
        self._selected_key = str(key or "")
        if self._selected_key:
            self._error = False
        self._redraw()

    def set_error(self, flag: bool):
        self._error = bool(flag)
        self._redraw()

    def _set_hover(self, st: bool):
        self._hovered = st
        self._redraw()

    def _on_configure(self, event):
        if event.width >= 32 and event.width != self._last_w:
            self._last_w = event.width
            self._redraw(event.width)

    def _redraw(self, w: int | None = None):
        cw = int(w or self.winfo_width() or 320)
        if cw < 32:
            cw = 320
        self.delete("all")

        is_ph = not bool(self._selected_key)
        lbl = self.get_label()
        self.create_text(
            0, (self._h - 4) / 2.0, text=lbl, font=_get_font(10.2),
            fill=_TEXT_PH if is_ph else _TEXT_DARK, anchor="w",
        )
        self.create_image(cw - 4, (self._h - 4) / 2.0, image=self._ico_tri, anchor="e")

        if self._error:
            lcol, lh = _LINE_ERROR, 2
        elif self._open:
            lcol, lh = _BRAND, 2
        elif self._hovered:
            lcol, lh = _LINE_HOVER, 1
        else:
            lcol, lh = _LINE_IDLE, 1
        y_line = self._h - lh
        self.create_rectangle(0, y_line, cw, self._h, fill=lcol, outline="")

    def _close_others(self):
        alive = []
        for s in _UnderlineSelect._instances:
            try:
                if s.winfo_exists():
                    alive.append(s)
                    if s is not self and s._open:
                        s.close_popup()
            except Exception:
                pass
        _UnderlineSelect._instances = alive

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
                try:
                    sh.destroy()
                except Exception:
                    pass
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

    def _toggle_popup(self, _event=None):
        if self._open:
            self.close_popup()
            return
        self._close_others()
        if not self._items:
            return
        self._open = True
        self._error = False
        self._redraw()
        self.update_idletasks()

        box_w = max(240, int(self.winfo_width() or 400))
        row_h = 38
        vis_rows = min(6, len(self._items))
        box_h = vis_rows * (row_h + 2) + 12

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

        pop_cache = getattr(top_win, "_ab_sel_box_cache", None)
        if pop_cache is None:
            pop_cache = {}
            top_win._ab_sel_box_cache = pop_cache

        def _cached_box(cw_b: int, ch_b: int, rad: int, fill_c: str, bd_c: str | None, bd_px: float):
            ck = (cw_b, ch_b, rad, fill_c, bd_c, bd_px)
            im = pop_cache.get(ck)
            if im is None:
                if len(pop_cache) > 48:
                    pop_cache.clear()
                im = _make_box_img(
                    cw_b, ch_b, radius=rad,
                    fill_rgba=_hex_to_rgba(fill_c),
                    border_rgba=_hex_to_rgba(bd_c) if bd_c else (0, 0, 0, 0),
                    border_px=bd_px,
                    master=top_win,
                )
                pop_cache[ck] = im
            return im

        bg_img = _cached_box(box_w, box_h, 10, "#FFFFFF", "#DCD9D0", 1.0)
        self._pop_imgs = [bg_img]
        cv = tk.Canvas(pop, width=box_w, height=box_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        cv.pack(fill="both", expand=True)
        cv.create_image(0, 0, image=bg_img, anchor="nw")

        list_cv = tk.Canvas(
            cv, width=box_w - 12, height=box_h - 12,
            bg="#FFFFFF", bd=0, highlightthickness=0, yscrollincrement=1,
        )
        list_cv.place(x=6, y=6)

        holder = tk.Frame(list_cv, bg="#FFFFFF", width=box_w - 12, height=len(self._items) * (row_h + 2))
        list_cv.create_window((0, 0), window=holder, anchor="nw")

        y_cur = 0
        for key, lbl in self._items:
            sel = (key == self._selected_key)
            rc = tk.Canvas(
                holder, width=box_w - 12, height=row_h,
                bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2",
            )
            rc.place(x=0, y=y_cur)
            y_cur += row_h + 2

            im_norm = _cached_box(box_w - 12, row_h, 7, _SELECTED_BG if sel else "#FFFFFF", None, 0.0)
            im_hov = _cached_box(box_w - 12, row_h, 7, _SELECTED_HOVER if sel else "#F5F3EE", None, 0.0)
            self._pop_imgs.extend([im_norm, im_hov])
            bg_id = rc.create_image(0, 0, image=im_norm, anchor="nw")
            rc.create_text(
                14, row_h // 2, text=lbl,
                font=_get_font(9.8, "semibold" if sel else "normal"),
                fill=_BRAND if sel else _TEXT_DARK, anchor="w",
            )
            if sel:
                rc.create_image(box_w - 28, row_h // 2, image=self._ico_check, anchor="e")

            def _pick(_e, k=key):
                self._selected_key = k
                self.close_popup()
                if self._on_change:
                    self._on_change(k)

            rc.bind("<Enter>", lambda _e, w=rc, b=bg_id, ih=im_hov: w.itemconfigure(b, image=ih))
            rc.bind("<Leave>", lambda _e, w=rc, b=bg_id, inorm=im_norm: w.itemconfigure(b, image=inorm))
            rc.bind("<Button-1>", _pick)

        if len(self._items) > vis_rows:
            list_cv.configure(scrollregion=(0, 0, box_w - 12, y_cur))
            def _mw(ev):
                scroll_canvas_wheel(list_cv, ev, step_scale=0.42, sync_idle=False)
            list_cv.bind("<MouseWheel>", _mw)
            for ch in holder.winfo_children():
                ch.bind("<MouseWheel>", _mw, add="+")

        rx = self.winfo_rootx()
        ry = self.winfo_rooty() + self._h + 4
        sh = pop.winfo_screenheight()
        if ry + box_h > sh - 12:
            ry = max(8, self.winfo_rooty() - box_h - 4)

        present_rounded_popup(pop, top_win, rx, ry, box_w, box_h, radius=10, shadow=sh_mgr, focus_pop=False)

        def _on_root_click(e):
            if not self._popup or not self._popup.winfo_exists():
                return
            try:
                px0, py0 = self._popup.winfo_rootx(), self._popup.winfo_rooty()
                px1, py1 = px0 + self._popup.winfo_width(), py0 + self._popup.winfo_height()
                sx0, sy0 = self.winfo_rootx(), self.winfo_rooty()
                sx1, sy1 = sx0 + self.winfo_width(), sy0 + self.winfo_height()
                in_pop = px0 <= e.x_root <= px1 and py0 <= e.y_root <= py1
                in_self = sx0 <= e.x_root <= sx1 and sy0 <= e.y_root <= sy1
                if not in_pop and not in_self:
                    self.close_popup()
            except Exception:
                self.close_popup()

        self._bind_id = top_win.bind("<Button-1>", _on_root_click, add="+")
        pop.bind("<Escape>", lambda _e: self.close_popup())


class AberturaPage(tk.Frame):
    """Tela de Abertura de Caixa (PDV) — aparece após o login, antes do Home."""

    def __init__(self, parent, navigate_callback, app=None, usuario: str = "Admin", **kwargs):
        super().__init__(parent, bg=_BG_SCREEN, bd=0, highlightthickness=0, **kwargs)
        self._nav = navigate_callback
        self._app = app
        self._usuario = usuario

        self._selected_pdv = tk.StringVar(value="")
        self._selected_usuario = tk.StringVar(value="")
        self._show_pwd = False
        self._pwd_is_ph = True
        self._pwd_focused = False
        self._btn_active = False
        self._btn_hover = False
        self._btn_box_cache = {}
        self._vendedores = []

        self._pdv_options = self._load_pdv_options()
        self._usuario_options = self._load_usuario_options()

        self._build_ui()
        self.bind("<Map>", lambda _e: self._on_reload_options())

    def _load_pdv_options(self) -> list[str]:
        """Carrega opções de PDV cadastradas no repositório (data/pdvs.json)."""
        try:
            pdvs = list(get_active_pdvs(force_reload=True) or [])
            names = [str(p.get("nome") or "").strip() for p in pdvs if isinstance(p, dict) and str(p.get("nome") or "").strip()]
            if names:
                return names
        except Exception:
            pass
        return ["PDV - Teste 1", "PDV - Teste 2"]

    def _load_usuario_options(self) -> list[str]:
        """Carrega lista de usuários ativos."""
        try:
            self._vendedores = list(get_active_users() or [])
            names = [v.get("nome", "") for v in self._vendedores if isinstance(v, dict) and v.get("nome")]
            if names:
                return names
        except Exception:
            pass
        return ["Conta Teste", "Vendedor - Teste 1", "Vendedor - Teste 2"]

    def _on_reload_options(self):
        self._pdv_options = self._load_pdv_options()
        self._usuario_options = self._load_usuario_options()
        if getattr(self, "sel_pdv", None) is not None and self.sel_pdv.winfo_exists():
            self.sel_pdv.set_options([(o, o) for o in self._pdv_options])
        if getattr(self, "sel_usuario", None) is not None and self.sel_usuario.winfo_exists():
            self.sel_usuario.set_options([(o, o) for o in self._usuario_options])

    def _build_ui(self):
        self._fc = _FloatingCard(
            self,
            width=860,
            pad_x=20,
            pad_top=14,
            pad_bot=22,
            radius=16,
            alpha=22,
            screen_bg=_BG_SCREEN,
        )
        self._fc.place(relx=0.5, rely=0.5, anchor="center")
        card = self._fc.body
        card.configure(padx=44, pady=24)

        # 1. Cabeçalho PDV centralizado + linha divisória escura
        _CrispText(
            card, text="PDV", font=_get_font(12, "bold"),
            fg=_TEXT_DARK, bg="#FFFFFF", anchor="center", justify="center",
        ).pack(pady=(6, 10))

        tk.Frame(card, bg=_TEXT_DARK, height=2).pack(fill="x", padx=28, pady=(0, 22))

        # 2. Saudação: ícone smile + "Bem-vindo de volta" e subtítulo "Abertura de Caixa"
        greet_row = tk.Frame(card, bg="#FFFFFF")
        greet_row.pack(fill="x")
        self._smile_img = _make_smile_icon(size=30, color_hex=_TEXT_DARK, master=card)
        tk.Label(greet_row, image=self._smile_img, bg="#FFFFFF", bd=0).pack(side="left", padx=(0, 10))
        _CrispText(
            greet_row, text="Bem-vindo de volta", font=_get_font(17.5, "bold"),
            fg=_TEXT_DARK, bg="#FFFFFF",
        ).pack(side="left")

        _CrispText(
            card, text="Abertura de Caixa", font=_get_font(9.8),
            fg=_TEXT_SUB, bg="#FFFFFF",
        ).pack(anchor="w", pady=(3, 20))

        # 3. Campo PDV (underline select)
        _CrispText(
            card, text="PDV", font=_get_font(9.5, "semibold"),
            fg=_TEXT_LABEL, bg="#FFFFFF",
        ).pack(anchor="w", pady=(0, 4))

        self.sel_pdv = _UnderlineSelect(
            card,
            options=[(o, o) for o in self._pdv_options],
            placeholder="Selecione o PDV",
            height=36,
            bg_outer="#FFFFFF",
            on_change=self._on_pdv_picked,
        )
        self.sel_pdv.pack(fill="x")

        # 4. Campo Usuário (underline select)
        _CrispText(
            card, text="Usuário", font=_get_font(9.5, "semibold"),
            fg=_TEXT_LABEL, bg="#FFFFFF",
        ).pack(anchor="w", pady=(18, 4))

        self.sel_usuario = _UnderlineSelect(
            card,
            options=[(o, o) for o in self._usuario_options],
            placeholder="Selecione o usuário",
            height=36,
            bg_outer="#FFFFFF",
            on_change=self._on_usuario_picked,
        )
        self.sel_usuario.pack(fill="x")

        # 5. Campo Senha (underline entry + Mostrar/Ocultar)
        _CrispText(
            card, text="Senha", font=_get_font(9.5, "semibold"),
            fg=_TEXT_LABEL, bg="#FFFFFF",
        ).pack(anchor="w", pady=(18, 4))

        pwd_wrap = tk.Frame(card, bg="#FFFFFF", height=36)
        pwd_wrap.pack(fill="x")
        pwd_wrap.pack_propagate(False)

        pwd_top = tk.Frame(pwd_wrap, bg="#FFFFFF")
        pwd_top.pack(fill="both", expand=True)

        self._pwd_var = tk.StringVar()
        self._senha_entry = tk.Entry(
            pwd_top,
            textvariable=self._pwd_var,
            font=_get_font(10.2),
            fg=_TEXT_PH,
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_BRAND,
            show="",
        )
        self._pwd_var.set("Digite a senha")
        self._pwd_is_ph = True
        self._senha_entry.pack(side="left", fill="both", expand=True)

        self._lbl_toggle_pwd = _CrispText(
            pwd_top, text="Mostrar", font=_get_font(9.2, "semibold"),
            fg="#334155", bg="#FFFFFF", cursor="hand2",
        )
        self._lbl_toggle_pwd.pack(side="right", padx=(8, 2))

        self._senha_line_wrap = tk.Frame(pwd_wrap, bg="#FFFFFF", height=2)
        self._senha_line_wrap.pack(side="bottom", fill="x")
        self._senha_line_wrap.pack_propagate(False)
        self._senha_line = tk.Frame(self._senha_line_wrap, bg=_LINE_IDLE, height=1)
        self._senha_line.pack(side="bottom", fill="x")

        self._senha_entry.bind("<FocusIn>", self._on_senha_focus_in)
        self._senha_entry.bind("<FocusOut>", self._on_senha_focus_out)
        self._senha_entry.bind("<KeyRelease>", lambda _e: self._on_form_changed())
        self._senha_entry.bind("<Return>", lambda _e: self._on_abrir_caixa())
        self._lbl_toggle_pwd.bind("<Button-1>", self._toggle_password_visibility)
        self._lbl_toggle_pwd.bind("<Enter>", lambda _e: self._lbl_toggle_pwd.configure(fg=_TEXT_DARK))
        self._lbl_toggle_pwd.bind("<Leave>", lambda _e: self._lbl_toggle_pwd.configure(fg="#334155"))

        # 6. Feedback discreto de erro + espaçamento antes do botão
        err_slot = tk.Frame(card, bg="#FFFFFF", height=22)
        err_slot.pack(fill="x", pady=(6, 4))
        err_slot.pack_propagate(False)
        self.lbl_error = _CrispText(
            err_slot, text="", font=_get_font(8.8),
            fg=_LINE_ERROR, bg="#FFFFFF",
        )
        self.lbl_error.pack(anchor="w", pady=(2, 0))

        # 7. Botão ABRIR CAIXA
        self._btn_cv = tk.Canvas(card, height=48, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        self._btn_cv.pack(fill="x", pady=(2, 4))
        self._btn_cv.bind("<Configure>", lambda _e: self._draw_abrir_btn())
        self._btn_cv.bind("<Enter>", lambda _e: self._set_btn_hover(True))
        self._btn_cv.bind("<Leave>", lambda _e: self._set_btn_hover(False))
        self._btn_cv.bind("<Button-1>", lambda _e: self._on_abrir_caixa())

        # Sincroniza altura exata do _FloatingCard
        self.update_idletasks()
        req_h = int(card.winfo_reqheight()) + 14 + 22 + 2 * self._fc._body_inset + 2
        self._fc.configure(height=max(500, req_h))

    def _on_pdv_picked(self, val: str):
        self._selected_pdv.set(val)
        self._on_form_changed()

    def _on_usuario_picked(self, val: str):
        self._selected_usuario.set(val)
        self._on_form_changed()

    def _on_senha_focus_in(self, _e=None):
        self._pwd_focused = True
        if self._pwd_is_ph:
            self._pwd_is_ph = False
            self._senha_entry.configure(fg=_TEXT_DARK, show="" if self._show_pwd else "•")
            self._pwd_var.set("")
        self._senha_line.configure(bg=_BRAND, height=2)

    def _on_senha_focus_out(self, _e=None):
        self._pwd_focused = False
        if not self._pwd_var.get():
            self._pwd_is_ph = True
            self._senha_entry.configure(fg=_TEXT_PH, show="")
            self._pwd_var.set("Digite a senha")
        self._senha_line.configure(bg=_LINE_IDLE, height=1)

    def _toggle_password_visibility(self, _e=None):
        self._show_pwd = not self._show_pwd
        self._lbl_toggle_pwd.configure(text="Ocultar" if self._show_pwd else "Mostrar")
        if not self._pwd_is_ph:
            self._senha_entry.configure(show="" if self._show_pwd else "•")
        self._senha_entry.focus_set()

    def _get_password(self) -> str:
        if self._pwd_is_ph:
            return ""
        return self._pwd_var.get().strip()

    def _set_btn_hover(self, hovering: bool):
        self._btn_hover = hovering
        self._draw_abrir_btn()

    def _draw_abrir_btn(self):
        cw = int(self._btn_cv.winfo_width() or 720)
        if cw < 32:
            cw = 720
        if self._btn_active:
            bg_c = _BRAND_HOVER if self._btn_hover else _BRAND
            fg_c = "#FFFFFF"
        else:
            bg_c = "#CFD6DF" if self._btn_hover else _BTN_DISABLED_BG
            fg_c = _BTN_DISABLED_FG

        key = (cw, 48, bg_c)
        img = self._btn_box_cache.get(key)
        if img is None:
            if len(self._btn_box_cache) > 16:
                self._btn_box_cache.clear()
            img = _make_box_img(cw, 48, 10, _hex_to_rgba(bg_c), (0, 0, 0, 0), 0.0, master=self._btn_cv)
            self._btn_box_cache[key] = img
        self._btn_cv.delete("all")
        self._btn_cv.create_image(0, 0, image=img, anchor="nw")
        self._btn_cv.create_text(
            cw / 2.0, 24, text="ABRIR CAIXA",
            font=_get_font(10.5, "bold"), fill=fg_c, anchor="center",
        )

    def _on_form_changed(self):
        pdv = self.sel_pdv.get()
        usr = self.sel_usuario.get()
        if self.lbl_error.cget("text"):
            self.lbl_error.configure(text="")
        ready = bool(pdv) and bool(usr)
        if ready != self._btn_active:
            self._btn_active = ready
            self._draw_abrir_btn()

    def _on_reload(self):
        """Recarrega as listas de PDV e Usuário e limpa seleção."""
        self._on_reload_options()
        self._selected_pdv.set("")
        self._selected_usuario.set("")
        self.sel_pdv.set("")
        self.sel_usuario.set("")
        self._on_form_changed()

    def _on_abrir_caixa(self):
        """Valida campos e abre o caixa, navegando para Home."""
        pdv = self.sel_pdv.get().strip() or self._selected_pdv.get().strip()
        usuario = self.sel_usuario.get().strip() or self._selected_usuario.get().strip()
        senha = self._get_password()

        if not pdv:
            self.sel_pdv.set_error(True)
            self.lbl_error.configure(text="Por favor, selecione o PDV.")
            return
        if not usuario:
            self.sel_usuario.set_error(True)
            self.lbl_error.configure(text="Por favor, selecione o usuário.")
            return

        self.lbl_error.configure(text="")
        self._save_abertura(pdv, usuario, senha)

        if self._app and usuario:
            try:
                v_match = next(
                    (v for v in self._vendedores if isinstance(v, dict) and str(v.get("nome")) == usuario),
                    {"nome": usuario},
                )
                self._app.active_vendedor = v_match
                set_active_vendedor(v_match)
                home_page = self._app._pages.get("home")
                if home_page and hasattr(home_page, "set_vendedor"):
                    home_page.set_vendedor(usuario)
            except Exception:
                pass

        self._nav("home")

    def _save_abertura(self, pdv: str, usuario: str, senha: str):
        """Persiste dados da abertura em data/abertura_caixa.json."""
        try:
            from config import get_data_dir
            data_dir = get_data_dir()
            os.makedirs(data_dir, exist_ok=True)
            path = os.path.join(data_dir, "abertura_caixa.json")
            now = datetime.datetime.now()
            payload = {
                "data": now.strftime("%d/%m/%Y"),
                "hora": now.strftime("%H:%M:%S"),
                "caixa": pdv,
                "usuario": usuario,
                "status": "aberto",
            }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            from data.caixa_sessoes_db import open_caixa_session
            from data.cloud_sync import mark_collection_dirty
            open_caixa_session(pdv=pdv, usuario=usuario, dt=now)
            mark_collection_dirty("abertura_caixa")
        except Exception:
            pass
