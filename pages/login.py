"""
PDV - Ponto de Venda
Página: Login (Pães Carioca)
Visual limpo com card branco flutuante em sombra 9-slice sobre fundo bege suave (#F7F5EE),
seletor de usuário, campo de senha com alternância Mostrar/Ocultar e texto ClearType.
"""

import tkinter as tk
import tkinter.font as tkfont

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from data.login_history_db import record_login_event
from data.vendedores_db import (
    get_active_users,
    set_active_vendedor,
    update_user_last_login,
    verify_user_credentials,
)
from components.ui_primitives import (
    _CrispText,
    _FloatingCard,
    _LayeredPopupShadow,
    _clip_popup_rounded,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _set_win32_owner,
    present_rounded_popup,
)

_BG_SCREEN = "#F7F5EE"
_FIELD_BG = "#FAF8F4"
_FIELD_BORDER = "#DBD7CE"
_FIELD_HOVER = "#B8B3A8"
_BRAND = COLORS.get("primary", "#0B1B33")
_BRAND_HOVER = COLORS.get("primary_hover", "#162B4E")
_SELECTED_BG = COLORS.get("selected_bg", "#EAEFF8")
_SELECTED_HOVER = "#DFE7F4"
_TEXT_DARK = "#0F172A"
_TEXT_LABEL = "#1E293B"
_TEXT_PH = "#7C8492"
_BTN_DISABLED_BG = "#DCE2E8"
_BTN_DISABLED_FG = "#64748B"


def _make_tri_down_img(size: tuple[int, int] = (9, 5), color_hex: str = "#0F172A", master=None):
    """Triângulo sólido apontando para baixo renderizado com supersampling 4x LANCZOS."""
    sc = 4
    w, h = size
    W, H = w * sc, h * sc
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon([(0, 0), (W - 1, 0), (W // 2, H - 1)], fill=_hex_to_rgba(color_hex))
    return ImageTk.PhotoImage(im.resize((w, h), Image.Resampling.LANCZOS), master=master)


def _make_check_img(size: tuple[int, int] = (12, 12), color_hex: str = _BRAND, master=None):
    """Ícone check nítido 4x LANCZOS para o item selecionado no dropdown."""
    sc = 4
    w, h = size
    im = Image.new("RGBA", (w * sc, h * sc), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pts = [(2.2 * sc, 6.2 * sc), (4.8 * sc, 8.8 * sc), (9.8 * sc, 3.2 * sc)]
    d.line(pts, fill=_hex_to_rgba(color_hex), width=int(round(1.8 * sc)), joint="curve")
    return ImageTk.PhotoImage(im.resize((w, h), Image.Resampling.LANCZOS), master=master)


class _LoginUserSelect(tk.Canvas):
    """Seletor arredondado de usuário em #FAF8F4 com popup flutuante limpo."""

    def __init__(
        self,
        parent,
        options: list[tuple[str, str]],
        placeholder: str = "Selecione o usuário",
        height: int = 44,
        radius: int = 10,
        bg_outer: str = "#FFFFFF",
        on_change=None,
    ):
        super().__init__(
            parent, width=10, height=height, bg=bg_outer,
            bd=0, highlightthickness=0, cursor="hand2",
        )
        self._h = height
        self._radius = radius
        self._placeholder = placeholder
        self._items = list(options or [])
        self._selected_key = ""
        self._on_change = on_change
        self._hovered = False
        self._open = False
        self._popup = None
        self._bind_id = None
        self._last_w = 0
        self._box_cache = {}
        self._pop_imgs = []

        self._ico_tri = _make_tri_down_img((9, 5), "#0F172A", master=self)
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

        b_col = _BRAND if self._open else (_FIELD_HOVER if self._hovered else _FIELD_BORDER)
        b_px = 1.4 if self._open else 1.0
        key = (cw, self._h, b_col)
        img = self._box_cache.get(key)
        if img is None:
            if len(self._box_cache) > 16:
                self._box_cache.clear()
            img = _make_box_img(
                cw, self._h, self._radius,
                _hex_to_rgba(_FIELD_BG), _hex_to_rgba(b_col), b_px, master=self,
            )
            self._box_cache[key] = img
        self.create_image(0, 0, image=img, anchor="nw")

        is_ph = not bool(self._selected_key)
        lbl = self.get_label()
        self.create_text(
            15, self._h / 2.0, text=lbl, font=_get_font(10),
            fill=_TEXT_PH if is_ph else _TEXT_DARK, anchor="w",
        )
        self.create_image(cw - 16, self._h / 2.0, image=self._ico_tri, anchor="e")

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
        if not self._items:
            return
        self._open = True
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
        self._popup = pop

        sh_mgr = _LayeredPopupShadow(pop, top_win)
        pop._layered_shadow = sh_mgr

        bg_img = _make_box_img(
            box_w, box_h, radius=10,
            fill_rgba=(255, 255, 255, 255),
            border_rgba=_hex_to_rgba("#DCD9D0"), border_px=1.0, master=pop,
        )
        self._pop_imgs = [bg_img]
        cv = tk.Canvas(pop, width=box_w, height=box_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        cv.pack(fill="both", expand=True)
        cv.create_image(0, 0, image=bg_img, anchor="nw")

        list_cv = tk.Canvas(
            cv, width=box_w - 12, height=box_h - 12,
            bg="#FFFFFF", bd=0, highlightthickness=0,
        )
        list_cv.place(x=6, y=6)

        y_cur = 0
        for key, lbl in self._items:
            sel = (key == self._selected_key)
            rc = tk.Canvas(
                list_cv, width=box_w - 12, height=row_h,
                bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2",
            )
            rc.place(x=0, y=y_cur)
            y_cur += row_h + 2

            im_norm = _make_box_img(
                box_w - 12, row_h, radius=7,
                fill_rgba=_hex_to_rgba(_SELECTED_BG if sel else "#FFFFFF"),
                border_rgba=(0, 0, 0, 0), border_px=0.0, master=rc,
            )
            im_hov = _make_box_img(
                box_w - 12, row_h, radius=7,
                fill_rgba=_hex_to_rgba(_SELECTED_HOVER if sel else "#F5F3EE"),
                border_rgba=(0, 0, 0, 0), border_px=0.0, master=rc,
            )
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

        rx = self.winfo_rootx()
        ry = self.winfo_rooty() + self._h + 4
        sh = pop.winfo_screenheight()
        if ry + box_h > sh - 12:
            ry = max(8, self.winfo_rooty() - box_h - 4)

        present_rounded_popup(pop, top_win, rx, ry, box_w, box_h, radius=10, shadow=sh_mgr, focus_pop=False)

        def _on_root_click(e):
            if not self._popup or not self._popup.winfo_exists():
                return
            px0, py0 = self._popup.winfo_rootx(), self._popup.winfo_rooty()
            px1, py1 = px0 + self._popup.winfo_width(), py0 + self._popup.winfo_height()
            sx0, sy0 = self.winfo_rootx(), self.winfo_rooty()
            sx1, sy1 = sx0 + self.winfo_width(), sy0 + self.winfo_height()
            in_pop = px0 <= e.x_root <= px1 and py0 <= e.y_root <= py1
            in_self = sx0 <= e.x_root <= sx1 and sy0 <= e.y_root <= sy1
            if not in_pop and not in_self:
                self.close_popup()

        self._bind_id = top_win.bind("<Button-1>", _on_root_click, add="+")
        pop.bind("<Escape>", lambda _e: self.close_popup())


class LoginPage(ctk.CTkFrame):
    """Tela de Login com card flutuante branco, seletor de usuário e senha com Mostrar/Ocultar."""

    def __init__(self, parent, on_login_success, **kwargs):
        super().__init__(parent, fg_color=_BG_SCREEN, corner_radius=0, **kwargs)
        self.on_login_success = on_login_success
        self._show_pwd = False
        self._pwd_is_ph = True
        self._pwd_focused = False
        self._pwd_box_cache = {}
        self._btn_box_cache = {}
        self._btn_active = False
        self._btn_hover = False
        self._vendedores = []

        self._build_ui()
        self.bind("<Map>", lambda _e: self._reload_users())

    def _get_user_options(self) -> list[tuple[str, str]]:
        self._vendedores = list(get_active_users(force_reload=True) or [])
        opts = []
        for v in self._vendedores:
            if isinstance(v, dict) and v.get("nome"):
                opts.append((str(v["nome"]), str(v["nome"])))
        if not opts:
            opts = [("Conta Teste", "Conta Teste")]
        return opts

    def _reload_users(self):
        if getattr(self, "sel_usuario", None) is not None and self.sel_usuario.winfo_exists():
            self.sel_usuario.set_options(self._get_user_options())
        if getattr(self, "ent_pin", None) is not None and self.ent_pin.winfo_exists():
            self._pwd_focused = False
            self._pwd_is_ph = True
            self.ent_pin.configure(fg=_TEXT_PH, show="")
            self._pwd_var.set("Digite a senha")
            self._draw_pwd_box()
        if getattr(self, "lbl_error", None) is not None and self.lbl_error.winfo_exists():
            self.lbl_error.configure(text="")
        self._on_form_changed()

    def _build_ui(self):
        # Card branco flutuante centralizado no padrão da foto de referência
        self._fc = _FloatingCard(
            self,
            width=790,
            pad_x=20,
            pad_top=14,
            pad_bot=22,
            radius=16,
            alpha=22,
            screen_bg=_BG_SCREEN,
        )
        self._fc.place(relx=0.5, rely=0.5, anchor="center")
        card = self._fc.body
        card.configure(padx=46, pady=32)

        # 1. Título e aba LOGIN
        _CrispText(
            card, text="Pães Carioca", font=_get_font(22, "bold"),
            fg=_TEXT_DARK, bg="#FFFFFF", anchor="center", justify="center",
        ).pack(pady=(6, 14))

        _CrispText(
            card, text="LOGIN", font=_get_font(9.5, "bold"),
            fg=_TEXT_DARK, bg="#FFFFFF", anchor="center", justify="center",
        ).pack(pady=(0, 6))

        underline = tk.Frame(card, bg=_TEXT_DARK, width=44, height=2)
        underline.pack(pady=(0, 24))
        underline.pack_propagate(False)

        # 2. Campo Usuário (Dropdown)
        _CrispText(
            card, text="Usuário", font=_get_font(9.8, "semibold"),
            fg=_TEXT_LABEL, bg="#FFFFFF",
        ).pack(anchor="w", pady=(0, 7))

        self.sel_usuario = _LoginUserSelect(
            card,
            options=self._get_user_options(),
            placeholder="Selecione o usuário",
            height=48,
            radius=10,
            bg_outer="#FFFFFF",
            on_change=lambda _k: self._on_form_changed(),
        )
        self.sel_usuario.pack(fill="x")

        # 3. Campo Senha (com botão Mostrar/Ocultar interno)
        _CrispText(
            card, text="Senha", font=_get_font(9.8, "semibold"),
            fg=_TEXT_LABEL, bg="#FFFFFF",
        ).pack(anchor="w", pady=(18, 7))

        self._pwd_cv = tk.Canvas(card, height=48, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._pwd_cv.pack(fill="x")

        self._pwd_var = tk.StringVar()
        self.ent_pin = tk.Entry(
            self._pwd_cv,
            textvariable=self._pwd_var,
            font=_get_font(10.2),
            fg=_TEXT_PH,
            bg=_FIELD_BG,
            bd=0,
            highlightthickness=0,
            insertbackground=_BRAND,
            show="",
        )
        self._pwd_var.set("Digite a senha")
        self._pwd_is_ph = True
        self.ent_pin.place(x=16, y=13, relwidth=1.0, width=-96, height=22)

        self._lbl_toggle_pwd = _CrispText(
            self._pwd_cv, text="Mostrar", font=_get_font(9.2, "semibold"),
            fg="#334155", bg=_FIELD_BG, cursor="hand2",
        )
        self._lbl_toggle_pwd.place(relx=1.0, x=-18, rely=0.5, anchor="e")

        self._pwd_cv.bind("<Configure>", lambda _e: self._draw_pwd_box())
        self._pwd_cv.bind("<Button-1>", lambda _e: self.ent_pin.focus_set())
        self.ent_pin.bind("<FocusIn>", self._on_pwd_focus_in)
        self.ent_pin.bind("<FocusOut>", self._on_pwd_focus_out)
        self.ent_pin.bind("<KeyRelease>", self._on_form_changed)
        self.ent_pin.bind("<Return>", lambda _e: self._on_entrar_click())
        self._lbl_toggle_pwd.bind("<Button-1>", self._toggle_password_visibility)
        self._lbl_toggle_pwd.bind("<Enter>", lambda _e: self._lbl_toggle_pwd.configure(fg=_TEXT_DARK))
        self._lbl_toggle_pwd.bind("<Leave>", lambda _e: self._lbl_toggle_pwd.configure(fg="#334155"))

        # 4. Feedback discreto de validação (espaçamento limpo antes do botão)
        err_slot = tk.Frame(card, bg="#FFFFFF", height=26)
        err_slot.pack(fill="x", pady=(6, 6))
        err_slot.pack_propagate(False)
        self.lbl_error = _CrispText(
            err_slot, text="", font=_get_font(8.8),
            fg="#DC2626", bg="#FFFFFF",
        )
        self.lbl_error.pack(anchor="w", pady=(3, 0))

        # 5. Botão ENTRAR (desabilitado em cinza suave até preencher usuário e senha)
        self._btn_cv = tk.Canvas(card, height=48, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        self._btn_cv.pack(fill="x")
        self._btn_cv.bind("<Configure>", lambda _e: self._draw_entrar_btn())
        self._btn_cv.bind("<Enter>", lambda _e: self._set_btn_hover(True))
        self._btn_cv.bind("<Leave>", lambda _e: self._set_btn_hover(False))
        self._btn_cv.bind("<Button-1>", lambda _e: self._on_entrar_click())

        # Sincroniza altura exata do _FloatingCard sem espaço ocioso
        self.update_idletasks()
        req_h = int(card.winfo_reqheight()) + 14 + 22 + 2 * self._fc._body_inset + 2
        self._fc.configure(height=max(440, req_h))

    def _draw_pwd_box(self):
        cw = int(self._pwd_cv.winfo_width() or 640)
        if cw < 32:
            cw = 640
        b_col = _BRAND if self._pwd_focused else _FIELD_BORDER
        b_px = 1.4 if self._pwd_focused else 1.0
        key = (cw, 48, b_col)
        img = self._pwd_box_cache.get(key)
        if img is None:
            if len(self._pwd_box_cache) > 16:
                self._pwd_box_cache.clear()
            img = _make_box_img(
                cw, 48, 10, _hex_to_rgba(_FIELD_BG), _hex_to_rgba(b_col), b_px, master=self._pwd_cv,
            )
            self._pwd_box_cache[key] = img
        self._pwd_cv.delete("box")
        self._pwd_cv.create_image(0, 0, image=img, anchor="nw", tags=("box",))
        self._pwd_cv.tag_lower("box")

    def _on_pwd_focus_in(self, _e=None):
        self._pwd_focused = True
        if self._pwd_is_ph:
            self._pwd_is_ph = False
            self.ent_pin.configure(fg=_TEXT_DARK, show="" if self._show_pwd else "•")
            self._pwd_var.set("")
        self._draw_pwd_box()

    def _on_pwd_focus_out(self, _e=None):
        self._pwd_focused = False
        if not self._pwd_var.get():
            self._pwd_is_ph = True
            self.ent_pin.configure(fg=_TEXT_PH, show="")
            self._pwd_var.set("Digite a senha")
        self._draw_pwd_box()

    def _toggle_password_visibility(self, _e=None):
        self._show_pwd = not self._show_pwd
        self._lbl_toggle_pwd.configure(text="Ocultar" if self._show_pwd else "Mostrar")
        if not self._pwd_is_ph:
            self.ent_pin.configure(show="" if self._show_pwd else "•")
        self.ent_pin.focus_set()

    def _get_password(self) -> str:
        if self._pwd_is_ph:
            return ""
        return self._pwd_var.get().strip()

    def _set_btn_hover(self, hovering: bool):
        self._btn_hover = hovering
        self._draw_entrar_btn()

    def _draw_entrar_btn(self):
        cw = int(self._btn_cv.winfo_width() or 640)
        if cw < 32:
            cw = 640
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
            cw / 2.0, 24, text="ENTRAR",
            font=_get_font(10.5, "bold"), fill=fg_c, anchor="center",
        )

    def _on_form_changed(self, _e=None):
        user = self.sel_usuario.get()
        pwd = self._get_password()
        if self.lbl_error.cget("text"):
            self.lbl_error.configure(text="")
        ready = bool(user) and len(pwd) >= 1
        if ready != self._btn_active:
            self._btn_active = ready
            self._draw_entrar_btn()

    def _on_entrar_click(self):
        user = self.sel_usuario.get().strip()
        pwd = self._get_password()
        if not user:
            self.lbl_error.configure(text="Por favor, selecione o usuário.")
            return
        if not pwd:
            self.lbl_error.configure(text="Por favor, digite a senha.")
            self.ent_pin.focus_set()
            return

        ok, matched_user, err_msg = verify_user_credentials(user, pwd)
        if ok and matched_user is not None:
            self.lbl_error.configure(text="")
            set_active_vendedor(matched_user)
            update_user_last_login(matched_user.get("nome") or user)
            record_login_event(
                matched_user.get("nome") or user,
                status="Sucesso",
                usuario_id=matched_user.get("id"),
                usuario_login=matched_user.get("usuario", ""),
                perfil=matched_user.get("perfil", ""),
                origem="Tela de Login",
                observacao="Login realizado",
            )
            self.on_login_success(usuario=user)
        else:
            record_login_event(
                user,
                status="Falha",
                usuario_id=(matched_user or {}).get("id"),
                usuario_login=(matched_user or {}).get("usuario", ""),
                perfil=(matched_user or {}).get("perfil", ""),
                origem="Tela de Login",
                observacao=err_msg or "Falha de autenticação",
            )
            self.lbl_error.configure(text=err_msg or "Senha incorreta para este usuário.")
