"""
PDV - Ponto de Venda
Tela: Administração -> Usuário (Cadastro, Edição, Permissões de Colaborador, Senha e Exclusão)
Visual Master-Detail no padrão oficial (card esquerdo idêntico ao Cadastro de Clientes +
formulário em página completa com permissões condicionais para Colaboradores).
"""

import re
import tkinter as tk
import tkinter.font as tkfont
from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from data.login_history_db import get_user_login_history
from data.vendedores_db import (
    PERFIS_ACESSO,
    PERMISSOES_CATALOG,
    count_granted_permissions,
    delete_vendedor,
    get_active_vendedor,
    get_all_vendedores,
    get_default_permissions_for_perfil,
    is_admin_profile,
    is_protected_user,
    save_vendedor,
    set_active_vendedor,
)
from pages.area_admin import (
    _C,
    _CrispText,
    _FloatingCard,
    _PillButton,
    _ThinScrollbar,
    _bring_window_front,
    _create_layered_popover,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _make_close_btn,
    _make_history_icon,
    _make_pencil_icon,
    _make_search_icon,
    _make_sliders_icon,
    _make_trash_icon,
    _place_layered_popover,
    _set_win32_owner,
)
from pages.cadastro_produtos import (
    _LayeredPopupShadow,
    _RoundedEntry,
    _RoundedSelect,
    _clip_popup_rounded,
    _sync_floating_card_height,
)
from pages.configuracoes import _CheckBox


_BRAND = COLORS.get("primary", "#0B1B33")
_BRAND_HOV = COLORS.get("primary_hover", "#162B4E")


def _make_key_icon(size=(15, 15), color=(15, 26, 46, 255)) -> Image.Image:
    """Ícone vetorial de chave 8x LANCZOS para botão 'Alterar Senha'."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.35 * scale)))
    r = w * 0.20
    cx, cy = w * 0.34, h * 0.38
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=lw)
    d.line([(cx + r * 0.72, cy + r * 0.72), (w * 0.82, h * 0.84)], fill=color, width=lw)
    d.line([(w * 0.68, h * 0.70), (w * 0.78, h * 0.60)], fill=color, width=lw)
    d.line([(w * 0.78, h * 0.80), (w * 0.86, h * 0.72)], fill=color, width=lw)
    return im.resize(size, Image.Resampling.LANCZOS)


def _user_initials(nome: str) -> str:
    parts = [p for p in re.split(r"[\s\-/]+", str(nome or "").strip()) if p and p.lower() not in ("de", "da", "do")]
    if not parts:
        return "US"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def _user_badge_info(user: dict) -> tuple[str, str, str]:
    """Retorna (texto_pill, bg_hex, fg_hex) para o card esquerdo no padrão de Clientes."""
    if user.get("ativo", True) is False:
        return "Inativo", _C["danger_bg"], _C["danger"]
    if is_admin_profile(user.get("perfil", "")):
        return "Administrador", _C["primary"], "#FFFFFF"
    return "Colaborador", _C["group_active"], _C["primary"]


def _perfil_colors(perfil: str) -> tuple[str, str]:
    p = str(perfil or "").strip().lower()
    if "admin" in p:
        return "#EAEFF8", "#0B1B33"
    if "gerente" in p:
        return "#E0F2FE", "#0369A1"
    if "operador" in p:
        return "#DCFCE7", "#166534"
    return "#F1F5F9", "#475569"


class UsuariosAdminView(tk.Frame):
    """Subtela 'Usuário' dentro de Área Administrativa -> Administração."""

    def __init__(self, parent, admin_page, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._all_users: list[dict] = []
        self._filtered: list[dict] = []
        self._selected_id = None
        self._pill_filter = "Todos"          # Todos | Administradores | Colaboradores | Desativados
        self._perfil_adv_filter = "Todos"    # Todos | Administrador | Gerente | Operador de Caixa | Vendedor
        self._status_adv_filter = "Todos"    # Todos | Ativos | Desativados
        self._search_term = ""

        self._active_modal = None
        self._active_scrim = None
        self._filter_panel = None
        self._form_open: bool = False
        self._form_view: "_UsuarioFormView | None" = None
        self._avatar_cache: dict = {}
        self._filter_btns: dict[str, _PillButton] = {}
        self._list_state = {
            "hover_idx": None,
            "row_hits": [],
            "img_refs": [],
            "last_cw": 0,
            "box_cache": {},
        }

        self._ico_search = _make_search_icon((16, 16), master=self)
        self._ico_sliders = _make_sliders_icon((17, 17), color=(51, 65, 85, 255), master=self)
        self._ico_sliders_active = _make_sliders_icon((17, 17), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_pencil_pil = _make_pencil_icon((15, 15), color=(15, 26, 46, 255), return_pil=True)
        self._ico_trash_pil = _make_trash_icon((15, 15), color=(220, 38, 38, 255), return_pil=True)
        self._ico_history_pil = _make_history_icon((15, 15), color=(15, 26, 46, 255), return_pil=True)
        self._ico_key_pil = _make_key_icon((15, 15), color=(15, 26, 46, 255))

        self._build_ui()
        self.refresh_data()

    def _get_avatar_img(self, initials: str, size: int, bg_hex: str, master):
        key = (initials, size, bg_hex)
        if key not in self._avatar_cache:
            scale = 4
            S = size * scale
            im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.ellipse([0, 0, S - 1, S - 1], fill=_hex_to_rgba(bg_hex))
            out = im.resize((size, size), Image.Resampling.LANCZOS)
            self._avatar_cache[key] = ImageTk.PhotoImage(out, master=master)
        return self._avatar_cache[key]

    def _build_ui(self):
        wrap = tk.Frame(self, bg=self._screen_bg)
        wrap.pack(fill="both", expand=True, padx=6, pady=4)
        self._list_wrap = wrap

        # ── Coluna Esquerda Flutuante (idêntica ao card esquerdo de Clientes) ─
        left_shell = _FloatingCard(
            wrap,
            width=456,
            pad_x=16,
            pad_top=14,
            pad_bot=18,
            radius=14,
            alpha=24,
            screen_bg=self._screen_bg,
        )
        left_shell.pack(side="left", fill="y")
        left_shell.pack_propagate(False)
        left_card = left_shell.body

        # Linha busca + botão filtro (empacotar btn_sort à direita ANTES da busca)
        top_search = tk.Frame(left_card, bg="#FFFFFF")
        top_search.pack(side="top", fill="x", padx=16, pady=(16, 12))
        self._top_search_ref = top_search

        btn_sort_slot = tk.Frame(top_search, bg="#FFFFFF", width=40, height=40)
        btn_sort_slot.pack(side="right")
        btn_sort_slot.pack_propagate(False)

        self._btn_filter = _PillButton(
            btn_sort_slot,
            text="",
            bg_hex="#FFFFFF",
            hover_hex=_C["hover"],
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=9,
            height=40,
            padx=0,
            min_width=40,
            icon=self._ico_sliders,
            command=self._toggle_filter_panel,
        )
        self._btn_filter.pack(fill="both", expand=True)

        search_cv = tk.Canvas(top_search, width=160, height=40, bg="#FFFFFF", bd=0, highlightthickness=0)
        search_cv.pack(side="left", fill="x", expand=True, padx=(0, 10))
        search_bg_ref = [None]

        def _redraw_search_bg(_e=None):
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

        self._search_var = tk.StringVar()
        self._search_is_ph = True
        _PH = "Buscar usuário por nome, login ou perfil..."
        self._search_entry = tk.Entry(
            search_cv,
            textvariable=self._search_var,
            font=_get_font(10.5),
            fg="#94A3B8",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_BRAND,
        )
        self._search_var.set(_PH)
        self._search_entry.place(x=38, y=6, relwidth=1.0, width=-48, height=28)

        def _on_sin(_e=None):
            if self._search_is_ph:
                self._search_is_ph = False
                self._search_entry.configure(fg=_C["title_fg"])
                self._search_var.set("")

        def _on_sout(_e=None):
            if not self._search_var.get().strip():
                self._search_is_ph = True
                self._search_entry.configure(fg="#94A3B8")
                self._search_var.set(_PH)

        def _on_schange(*_):
            if self._search_is_ph:
                return
            self._search_term = self._search_var.get().strip().lower()
            self._apply_filters(keep_selection=True)

        search_cv.bind("<Button-1>", lambda _e: self._search_entry.focus_set())
        self._search_entry.bind("<FocusIn>", _on_sin)
        self._search_entry.bind("<FocusOut>", _on_sout)
        self._search_var.trace_add("write", _on_schange)

        # Pills de filtro: Todos | Administradores | Colaboradores | Desativados
        pills_row = tk.Frame(left_card, bg="#FFFFFF")
        pills_row.pack(side="top", fill="x", padx=16, pady=(0, 14))
        for flabel in ("Todos", "Administradores", "Colaboradores", "Desativados"):
            act0 = (flabel == "Todos")
            pb = _PillButton(
                pills_row,
                text=flabel,
                font=_get_font(9.2, "semibold"),
                fg="#FFFFFF" if act0 else _C["text"],
                bg_hex=_C["primary"] if act0 else "#FFFFFF",
                hover_hex=_C["primary_hover"] if act0 else _C["hover"],
                parent_bg="#FFFFFF",
                border_hex=None if act0 else "#CBD5E1",
                radius=15,
                height=31,
                padx=11,
                command=lambda lbl=flabel: self._set_pill_filter(lbl),
            )
            pb.pack(side="left", padx=(0, 5))
            self._filter_btns[flabel] = pb

        tk.Frame(left_card, bg="#E2E8F0", height=1).pack(side="top", fill="x")

        # Lista rolável em Canvas nativo
        list_wrap = tk.Frame(left_card, bg="#FFFFFF")
        list_wrap.pack(side="top", fill="both", expand=True, padx=4, pady=6)

        self._list_cv = tk.Canvas(list_wrap, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._list_sb = _ThinScrollbar(list_wrap, command=self._list_cv.yview, bg="#FFFFFF", width=10)
        self._list_cv.configure(yscrollcommand=self._list_sb.set)
        self._list_cv.pack(side="left", fill="both", expand=True)
        self._list_sb.pack(side="right", fill="y", padx=(0, 2))

        self._list_cv.bind("<Configure>", self._on_list_cv_configure)
        self._list_cv.bind("<Motion>", self._on_list_motion)
        self._list_cv.bind("<Leave>", self._on_list_leave)
        self._list_cv.bind("<Button-1>", self._on_list_click)
        self._list_cv.bind("<MouseWheel>", lambda e: self._list_cv.yview_scroll(-1 * (e.delta // 120), "units"))

        # ── Coluna Direita Flutuante (Detalhes do Usuário) ────────────────────
        right_shell = _FloatingCard(
            wrap,
            pad_x=16,
            pad_top=14,
            pad_bot=18,
            radius=14,
            alpha=24,
            screen_bg=self._screen_bg,
        )
        right_shell.pack(side="left", fill="both", expand=True)
        right_card = right_shell.body

        self._det_sb = _ThinScrollbar(right_card, bg="#FFFFFF", width=10)
        self._det_sb.pack(side="right", fill="y", padx=(0, 4), pady=8)
        self._det_cv = tk.Canvas(right_card, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._det_cv.pack(side="left", fill="both", expand=True)
        self._det_cv.configure(yscrollcommand=self._det_sb.set)
        self._det_sb._cmd = self._det_cv.yview

        self._detail_body = tk.Frame(self._det_cv, bg="#FFFFFF")
        self._det_win_id = self._det_cv.create_window((0, 0), window=self._detail_body, anchor="nw")
        self._detail_body.bind("<Configure>", lambda _e: self._det_cv.configure(scrollregion=self._det_cv.bbox("all")))
        self._det_cv.bind("<Configure>", lambda e: self._det_cv.itemconfigure(self._det_win_id, width=e.width))
        self._bind_detail_scroll(self._det_cv)

    def _bind_detail_scroll(self, target_cv):
        def _mw(ev):
            try:
                if not target_cv.winfo_exists() or not target_cv.winfo_ismapped():
                    return
                lo, hi = target_cv.yview()
                if lo <= 0.0 and hi >= 1.0:
                    return
                rx, ry = target_cv.winfo_rootx(), target_cv.winfo_rooty()
                rw, rh = target_cv.winfo_width(), target_cv.winfo_height()
                if rx <= ev.x_root <= rx + rw and ry <= ev.y_root <= ry + rh:
                    target_cv.yview_scroll(-1 * (ev.delta // 120), "units")
            except Exception:
                pass

        self._det_mw_id = None

        def _att(_e=None):
            if self._det_mw_id is None:
                self._det_mw_id = self.winfo_toplevel().bind("<MouseWheel>", _mw, add="+")

        def _det(_e=None):
            if self._det_mw_id is not None:
                try:
                    self.winfo_toplevel().unbind("<MouseWheel>", self._det_mw_id)
                except Exception:
                    pass
                self._det_mw_id = None

        target_cv.bind("<Map>", _att, add="+")
        target_cv.bind("<Unmap>", _det, add="+")
        target_cv.bind("<Destroy>", _det, add="+")
        _att()

    def _has_active_adv_filter(self) -> bool:
        return (
            self._perfil_adv_filter != "Todos"
            or self._status_adv_filter != "Todos"
        )

    def _sync_filter_btn(self):
        act = (self._filter_panel is not None) or self._has_active_adv_filter()
        self._btn_filter.set_style(
            bg_hex=_C["group_active"] if act else "#FFFFFF",
            hover_hex=_C["group_active"] if act else _C["hover"],
            border_hex=_C["primary"] if act else "#CBD5E1",
            icon=self._ico_sliders_active if act else self._ico_sliders,
        )

    def _update_pills_ui(self):
        for name, btn in self._filter_btns.items():
            if name == "Desativados":
                act = (self._status_adv_filter == "Desativados")
            elif name == "Todos":
                act = (self._pill_filter == "Todos" and self._status_adv_filter == "Todos" and self._perfil_adv_filter == "Todos")
            else:
                act = (self._status_adv_filter != "Desativados" and self._pill_filter == name)
            btn.set_style(
                fg="#FFFFFF" if act else _C["text"],
                bg_hex=_C["primary"] if act else "#FFFFFF",
                hover_hex=_C["primary_hover"] if act else _C["hover"],
                border_hex=None if act else "#CBD5E1",
            )

    def _set_pill_filter(self, label: str):
        self._close_filter_panel()
        if label == "Desativados":
            self._status_adv_filter = "Desativados"
            self._pill_filter = "Todos"
            self._perfil_adv_filter = "Todos"
        elif label in ("Administradores", "Colaboradores"):
            self._status_adv_filter = "Todos"
            self._pill_filter = label
            self._perfil_adv_filter = "Todos"
        else:
            self._status_adv_filter = "Todos"
            self._pill_filter = "Todos"
            self._perfil_adv_filter = "Todos"
        self._update_pills_ui()
        self._sync_filter_btn()
        self._apply_filters(keep_selection=False)

    def _close_filter_panel(self):
        fp = getattr(self, "_filter_panel", None)
        if fp is not None:
            bind_id = getattr(fp, "_outside_bind_id", None)
            top_w = getattr(fp, "_top_win", None)
            if bind_id and top_w is not None:
                try:
                    if top_w.winfo_exists():
                        top_w.unbind("<Button-1>", bind_id)
                except Exception:
                    pass
            try:
                fp.destroy()
            except Exception:
                pass
        self._filter_panel = None
        if hasattr(self, "_btn_filter"):
            self._sync_filter_btn()

    def _toggle_filter_panel(self):
        if self._filter_panel is not None:
            self._close_filter_panel()
            return

        draft = {
            "perfil": self._perfil_adv_filter,
            "status": self._status_adv_filter,
        }

        top_win = self.winfo_toplevel()
        top_win.update_idletasks()
        self._top_search_ref.update_idletasks()
        px = max(12, self._top_search_ref.winfo_rootx())
        py = self._top_search_ref.winfo_rooty() + (self._top_search_ref.winfo_height() or 40) + 8
        pw = max(340, self._top_search_ref.winfo_width() or 380)

        panel_shell, panel_cv, p_bg_id, p_sh_mgr = _create_layered_popover(
            top_win, pw, 290, radius=12, border_hex="#CBD5E1", border_px=1.25,
        )
        panel_shell._top_win = top_win
        self._filter_panel = panel_shell
        self._sync_filter_btn()

        panel = tk.Frame(panel_cv, bg="#FFFFFF", bd=0, highlightthickness=0)
        panel_cv.create_window(2, 6, window=panel, anchor="nw", width=pw - 4)

        fhdr = tk.Frame(panel, bg="#FFFFFF")
        fhdr.pack(side="top", fill="x", padx=15, pady=(8, 10))
        _CrispText(fhdr, text="Filtrar Usuários", font=_get_font(12, "semibold"), fg=_C["primary"], bg="#FFFFFF").pack(side="left")

        tk.Frame(panel, bg="#E2E8F0", height=1).pack(side="top", fill="x")
        fbody = tk.Frame(panel, bg="#FFFFFF")
        fbody.pack(side="top", fill="x", padx=15, pady=(12, 8))

        _CrispText(fbody, text="Perfil de acesso", font=_get_font(10.2, "semibold"), fg=_C["text"], bg="#FFFFFF").pack(anchor="w", pady=(0, 8))

        perf_flow = tk.Frame(fbody, bg="#FFFFFF")
        perf_flow.pack(fill="x", pady=(0, 12))
        perf_btns = {}

        def _sync_perf_btns():
            for pname, btn in perf_btns.items():
                sel = (pname == draft["perfil"])
                btn.set_style(
                    fg=_C["primary"] if sel else _C["text"],
                    bg_hex=_C["group_active"] if sel else "#FFFFFF",
                    hover_hex=_C["group_active"] if sel else _C["hover"],
                    border_hex=_C["primary"] if sel else "#CBD5E1",
                )

        def _pick_perf(pname):
            draft["perfil"] = pname
            _sync_perf_btns()

        cur_row = tk.Frame(perf_flow, bg="#FFFFFF")
        cur_row.pack(fill="x", pady=(0, 6))
        row_w = 0
        max_row_w = pw - 34
        for pname in ("Todos",) + PERFIS_ACESSO:
            sel = (pname == draft["perfil"])
            b = _PillButton(
                cur_row,
                text=pname,
                font=_get_font(9.2, "semibold"),
                fg=_C["primary"] if sel else _C["text"],
                bg_hex=_C["group_active"] if sel else "#FFFFFF",
                hover_hex=_C["group_active"] if sel else _C["hover"],
                parent_bg="#FFFFFF",
                border_hex=_C["primary"] if sel else "#CBD5E1",
                radius=14,
                height=30,
                padx=12,
                command=lambda n=pname: _pick_perf(n),
            )
            bw = b._btn_w + 6
            if row_w > 0 and row_w + bw > max_row_w:
                cur_row = tk.Frame(perf_flow, bg="#FFFFFF")
                cur_row.pack(fill="x", pady=(0, 6))
                b.pack_forget()
                b = _PillButton(
                    cur_row,
                    text=pname,
                    font=_get_font(9.2, "semibold"),
                    fg=_C["primary"] if sel else _C["text"],
                    bg_hex=_C["group_active"] if sel else "#FFFFFF",
                    hover_hex=_C["group_active"] if sel else _C["hover"],
                    parent_bg="#FFFFFF",
                    border_hex=_C["primary"] if sel else "#CBD5E1",
                    radius=14,
                    height=30,
                    padx=12,
                    command=lambda n=pname: _pick_perf(n),
                )
                row_w = 0
            b.pack(side="left", padx=(0, 6))
            row_w += bw
            perf_btns[pname] = b

        _CrispText(fbody, text="Situação", font=_get_font(10.2, "semibold"), fg=_C["text"], bg="#FFFFFF").pack(anchor="w", pady=(0, 8))
        st_row = tk.Frame(fbody, bg="#FFFFFF")
        st_row.pack(fill="x", pady=(0, 6))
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
            sb_btn = _PillButton(
                st_row,
                text=sname,
                font=_get_font(9.2, "semibold"),
                fg=_C["primary"] if sel else _C["text"],
                bg_hex=_C["group_active"] if sel else "#FFFFFF",
                hover_hex=_C["group_active"] if sel else _C["hover"],
                parent_bg="#FFFFFF",
                border_hex=_C["primary"] if sel else "#CBD5E1",
                radius=14,
                height=30,
                padx=13,
                command=lambda n=sname: _pick_st(n),
            )
            sb_btn.pack(side="left", padx=(0, 6))
            st_btns[sname] = sb_btn

        tk.Frame(panel, bg="#E2E8F0", height=1).pack(side="top", fill="x")
        fftr = tk.Frame(panel, bg="#FFFFFF")
        fftr.pack(side="top", fill="x", padx=15, pady=(10, 10))

        def _limpar():
            self._perfil_adv_filter = "Todos"
            self._status_adv_filter = "Todos"
            self._pill_filter = "Todos"
            self._close_filter_panel()
            self._update_pills_ui()
            self._apply_filters(keep_selection=False)

        def _aplicar():
            self._perfil_adv_filter = draft["perfil"]
            self._status_adv_filter = draft["status"]
            if draft["perfil"] != "Todos":
                self._pill_filter = "Administradores" if is_admin_profile(draft["perfil"]) else "Colaboradores"
            else:
                self._pill_filter = "Todos"
            self._close_filter_panel()
            self._update_pills_ui()
            self._apply_filters(keep_selection=False)

        _PillButton(
            fftr, text="Limpar", font=_get_font(9.5, "semibold"),
            fg=_C["text"], bg_hex="#FFFFFF", hover_hex=_C["hover"],
            parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=14,
            command=_limpar,
        ).pack(side="left")

        _PillButton(
            fftr, text="Aplicar", font=_get_font(9.5, "bold"),
            fg="#FFFFFF", bg_hex=_C["primary"], hover_hex=_C["primary_hover"],
            parent_bg="#FFFFFF", radius=8, height=34, padx=18,
            command=_aplicar,
        ).pack(side="right")

        panel.update_idletasks()
        real_h = max(210, int(panel.winfo_reqheight()) + 14)
        _place_layered_popover(panel_shell, panel_cv, p_bg_id, p_sh_mgr, px, py, pw, real_h, radius=12, border_hex="#CBD5E1", border_px=1.25)

        def _outside_click(ev):
            if self._filter_panel is None or not self._filter_panel.winfo_exists():
                return
            ex, ey = ev.x_root, ev.y_root
            fx0, fy0 = self._filter_panel.winfo_rootx(), self._filter_panel.winfo_rooty()
            fx1, fy1 = fx0 + self._filter_panel.winfo_width(), fy0 + self._filter_panel.winfo_height()
            bx0, by0 = self._btn_filter.winfo_rootx(), self._btn_filter.winfo_rooty()
            bx1, by1 = bx0 + self._btn_filter.winfo_width(), by0 + self._btn_filter.winfo_height()
            if not (fx0 <= ex <= fx1 and fy0 <= ey <= fy1) and not (bx0 <= ex <= bx1 and by0 <= ey <= by1):
                self._close_filter_panel()

        panel_shell._outside_bind_id = top_win.bind("<Button-1>", _outside_click, add="+")
        panel_shell.bind("<Escape>", lambda _e: self._close_filter_panel())

    def select_user_by_id(self, uid):
        self._selected_id = uid
        self.refresh_data()

    def refresh_data(self):
        self._all_users = list(get_all_vendedores(force_reload=True) or [])
        self._apply_filters(keep_selection=True)

    def _apply_filters(self, keep_selection: bool = True):
        term = self._search_term
        pill = self._pill_filter
        adv_st = self._status_adv_filter
        adv_perf = self._perfil_adv_filter

        res = []
        for u in self._all_users:
            is_active = u.get("ativo", True) is not False
            is_adm = is_admin_profile(u.get("perfil", ""))

            if adv_st == "Ativos" and not is_active:
                continue
            if adv_st == "Desativados" and is_active:
                continue

            if adv_st == "Todos":
                if pill == "Administradores" and (not is_active or not is_adm):
                    continue
                if pill == "Colaboradores" and (not is_active or is_adm):
                    continue

            if adv_perf != "Todos" and str(u.get("perfil") or "").strip().lower() != adv_perf.lower():
                continue

            if term:
                hay = " ".join([
                    str(u.get("nome") or ""),
                    str(u.get("usuario") or ""),
                    str(u.get("perfil") or ""),
                    str(u.get("email") or ""),
                ]).lower()
                if term not in hay:
                    continue
            res.append(u)

        self._filtered = res

        if not res:
            self._selected_id = None
        elif not keep_selection or not any(u.get("id") == self._selected_id for u in res):
            self._selected_id = res[0].get("id")

        self._draw_list_canvas()
        self._render_user_detail()

    def _on_list_cv_configure(self, event):
        if event.width != self._list_state["last_cw"] and event.width >= 120:
            self._list_state["last_cw"] = event.width
            self._draw_list_canvas()

    def _draw_list_canvas(self):
        cv = self._list_cv
        st = self._list_state
        cv.delete("all")
        st["row_hits"] = []
        st["img_refs"] = []

        cw = int(cv.winfo_width() or st["last_cw"] or 406)
        if cw < 120:
            cw = 406

        if not self._filtered:
            cv.create_text(
                cw // 2, 56,
                text="Nenhum usuário encontrado.",
                font=_get_font(11),
                fill=_C["muted"],
                anchor="center",
            )
            cv.configure(scrollregion=(0, 0, cw, 120))
            return

        f_nome = _get_font(11, "semibold")
        f_sub = _get_font(9.5)
        f_badge = _get_font(9, "semibold")
        try:
            meas_badge = tkfont.Font(font=f_badge, root=cv).measure
            meas_nome = tkfont.Font(font=f_nome, root=cv).measure
        except Exception:
            meas_badge = lambda s: len(s) * 7
            meas_nome = lambda s: len(s) * 8

        row_h = 72
        pad_x = 12
        card_w = max(180, cw - pad_x - 8)
        y = 4

        for r_idx, u in enumerate(self._filtered):
            uid = u.get("id")
            is_sel = (uid == self._selected_id)
            is_hov = (r_idx == st["hover_idx"] and not is_sel)
            st_label, b_bg, b_fg = _user_badge_info(u)

            y1, y2 = y, y + row_h - 6
            if is_sel:
                bkey = ("sel", card_w, y2 - y1)
                sel_img = st["box_cache"].get(bkey)
                if sel_img is None:
                    sel_img = _make_box_img(
                        card_w, y2 - y1, 10,
                        _hex_to_rgba(_C["group_active"]),
                        _hex_to_rgba(_C["primary"]),
                        border_px=1.5,
                        master=cv,
                    )
                    st["box_cache"][bkey] = sel_img
                st["img_refs"].append(sel_img)
                cv.create_image(pad_x, y1, image=sel_img, anchor="nw")
            elif is_hov:
                bkey = ("hov", card_w, y2 - y1)
                hov_img = st["box_cache"].get(bkey)
                if hov_img is None:
                    hov_img = _make_box_img(card_w, y2 - y1, 10, _hex_to_rgba("#F8FAFC"), master=cv)
                    st["box_cache"][bkey] = hov_img
                st["img_refs"].append(hov_img)
                cv.create_image(pad_x, y1, image=hov_img, anchor="nw")
            else:
                cv.create_line(pad_x + 8, y + row_h - 2, pad_x + card_w - 8, y + row_h - 2, fill="#EEF2F6", width=1)

            # Badge à direita (pílula arredondada estilo 'Recorrente' da referência)
            tw_b = int(meas_badge(st_label))
            bw = int(max(56, tw_b + 22))
            bh = 24
            bx = pad_x + card_w - 14 - bw
            by = y1 + 12
            bg_key = ("badge_bg", bw, bh, b_bg)
            b_img = st["box_cache"].get(bg_key)
            if b_img is None:
                b_img = _make_box_img(bw, bh, 12, _hex_to_rgba(b_bg), master=cv)
                st["box_cache"][bg_key] = b_img
            st["img_refs"].append(b_img)
            cv.create_image(bx, by, image=b_img, anchor="nw")
            cx_b = (bx + bw / 2.0 - 0.5) if (bw - tw_b) % 2 == 1 else (bx + bw / 2.0)
            cv.create_text(cx_b, by + bh / 2.0 - 1.5, text=st_label, font=f_badge, fill=b_fg, anchor="center")

            # Nome truncado dinamicamente
            nome_raw = str(u.get("nome") or "Sem nome").strip()
            max_nw = max(80, bx - (pad_x + 14) - 14)
            nome_txt = nome_raw
            if meas_nome(nome_txt) > max_nw:
                while len(nome_txt) > 3 and meas_nome(nome_txt.rstrip() + "...") > max_nw:
                    nome_txt = nome_txt[:-1]
                nome_txt = nome_txt.rstrip() + "..."

            is_active = u.get("ativo", True) is not False
            nome_fg = _C["primary"] if is_active else _C["muted"]
            cv.create_text(pad_x + 14, y1 + 22, text=nome_txt, font=f_nome, fill=nome_fg, anchor="w")

            login_u = str(u.get("usuario") or "usuario").strip()
            perfil_u = str(u.get("perfil") or "Operador").strip()
            if is_admin_profile(perfil_u):
                sub_txt = f"@{login_u}   Acesso total"
            else:
                cnt_p, _tot_p = count_granted_permissions(u)
                perm_lbl = f"{cnt_p} permissão" if cnt_p == 1 else f"{cnt_p} permissões"
                sub_txt = f"@{login_u}   {perfil_u} · {perm_lbl}"
            cv.create_text(pad_x + 14, y1 + 45, text=sub_txt, font=f_sub, fill=_C["muted"], anchor="w")

            st["row_hits"].append((pad_x, y1, pad_x + card_w, y2, r_idx, uid))
            y += row_h

        cv.configure(scrollregion=(0, 0, cw, y + 6))

    def _on_list_motion(self, event):
        cy = self._list_cv.canvasy(event.y)
        cx = event.x
        new_hov = None
        for x1, y1, x2, y2, idx, _uid in self._list_state["row_hits"]:
            if x1 <= cx <= x2 and y1 <= cy <= y2:
                new_hov = idx
                break
        if new_hov != self._list_state["hover_idx"]:
            self._list_state["hover_idx"] = new_hov
            self._list_cv.configure(cursor="hand2" if new_hov is not None else "")
            self._draw_list_canvas()

    def _on_list_leave(self, _=None):
        if self._list_state["hover_idx"] is not None:
            self._list_state["hover_idx"] = None
            self._list_cv.configure(cursor="")
            self._draw_list_canvas()

    def _on_list_click(self, event):
        if self._filter_panel is not None:
            self._close_filter_panel()
        cy = self._list_cv.canvasy(event.y)
        cx = event.x
        for x1, y1, x2, y2, _idx, uid in self._list_state["row_hits"]:
            if x1 <= cx <= x2 and y1 <= cy <= y2:
                self._on_select_user(uid)
                return

    def _on_select_user(self, uid):
        if self._selected_id == uid:
            return
        self._selected_id = uid
        self._draw_list_canvas()
        self._render_user_detail()

    def _render_user_detail(self):
        for ch in self._detail_body.winfo_children():
            ch.destroy()

        user = next((u for u in self._filtered if u.get("id") == self._selected_id), None)
        if user is None:
            empty = tk.Frame(self._detail_body, bg="#FFFFFF")
            empty.pack(fill="both", expand=True)
            _CrispText(
                empty,
                text="Selecione um usuário na lista ao lado ou clique em '+ Novo Usuário'.",
                font=_get_font(11),
                fg=_C["muted"],
                bg="#FFFFFF",
                anchor="center",
            ).pack(pady=80)
            return

        uid = user.get("id")
        is_active = user.get("ativo", True) is not False
        protected = is_protected_user(user)
        nome = str(user.get("nome") or "Usuário")
        login_u = str(user.get("usuario") or "—")
        perfil = str(user.get("perfil") or "Operador")
        is_adm = is_admin_profile(perfil)

        wrap = tk.Frame(self._detail_body, bg="#FFFFFF")
        wrap.pack(fill="both", expand=True, padx=26, pady=22)

        # ── Cabeçalho do Usuário + Ações ──────────────────────────────────────
        hdr = tk.Frame(wrap, bg="#FFFFFF")
        hdr.pack(fill="x", pady=(0, 14))

        ini = _user_initials(nome)
        av_cv = tk.Canvas(hdr, width=56, height=56, bg="#FFFFFF", bd=0, highlightthickness=0)
        av_cv.pack(side="left", padx=(0, 14))
        av_img = self._get_avatar_img(ini, 56, _BRAND if is_active else "#64748B", av_cv)
        av_cv._img = av_img
        av_cv.create_image(28, 28, image=av_img, anchor="center")
        av_cv.create_text(28, 27, text=ini, font=_get_font(14, "bold"), fill="#FFFFFF", anchor="center")

        acts = tk.Frame(hdr, bg="#FFFFFF")
        acts.pack(side="right", anchor="ne")

        _PillButton(
            acts,
            text="Alterar Senha",
            font=_get_font(9.5, "semibold"),
            fg=_C["title_fg"],
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=9,
            height=36,
            padx=12,
            icon=self._ico_key_pil,
            command=lambda u=user: self.open_password_modal(u),
        ).pack(side="left", padx=(0, 8))

        _PillButton(
            acts,
            text="Editar",
            font=_get_font(9.5, "semibold"),
            fg=_C["title_fg"],
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=9,
            height=36,
            padx=12,
            icon=self._ico_pencil_pil,
            command=lambda u=user: self.open_user_form(u),
        ).pack(side="left", padx=(0, 8 if not protected else 0))

        if not protected:
            _PillButton(
                acts,
                text="Excluir",
                font=_get_font(9.5, "semibold"),
                fg="#DC2626",
                bg_hex="#FFFFFF",
                hover_hex="#FEF2F2",
                parent_bg="#FFFFFF",
                border_hex="#FCA5A5",
                radius=9,
                height=36,
                padx=12,
                icon=self._ico_trash_pil,
                command=lambda u=user: self._confirm_delete_user(u),
            ).pack(side="left")

        title_col = tk.Frame(hdr, bg="#FFFFFF")
        title_col.pack(side="left", fill="x", expand=True)
        _CrispText(
            title_col, text=nome, font=_get_font(15, "bold"),
            fg=_C["title_fg"], bg="#FFFFFF", anchor="w",
        ).pack(anchor="w")

        meta_row = tk.Frame(title_col, bg="#FFFFFF")
        meta_row.pack(anchor="w", pady=(3, 0))
        _CrispText(
            meta_row,
            text=f"@{login_u}  ·  {'Cadastro ativo' if is_active else 'Cadastro desativado'}",
            font=_get_font(9.5),
            fg=_C["muted"],
            bg="#FFFFFF",
        ).pack(side="left", padx=(0, 8))

        pbg, pfg = _perfil_colors(perfil)
        tk.Label(
            meta_row, text=perfil, font=_get_font(8.5, "bold"),
            fg=pfg, bg=pbg, padx=8, pady=2, bd=0,
        ).pack(side="left")

        if uid == 1:
            tk.Label(
                meta_row, text="Principal", font=_get_font(8.2, "bold"),
                fg="#1E40AF", bg="#DBEAFE", padx=8, pady=2, bd=0,
            ).pack(side="left", padx=(6, 0))

        tk.Frame(wrap, bg=_C["divider"], height=1).pack(fill="x", pady=(4, 16))

        # ── Dados Cadastrais e Segurança ──────────────────────────────────────
        _CrispText(
            wrap, text="Dados do Usuário", font=_get_font(11.5, "bold"),
            fg=_C["title_fg"], bg="#FFFFFF", anchor="w",
        ).pack(anchor="w", pady=(0, 10))

        grid_info = tk.Frame(wrap, bg="#FFFFFF")
        grid_info.pack(fill="x", pady=(0, 14))
        grid_info.columnconfigure((0, 1, 2), weight=1, uniform="uinfo")

        fields = [
            ("Login / Usuário", f"@{login_u}"),
            ("Perfil de Acesso", perfil),
            ("Situação", "Ativo" if is_active else "Inativo"),
            ("E-mail", user.get("email") or "—"),
            ("Telefone / WhatsApp", user.get("telefone") or "—"),
            ("Último Login", user.get("ultimo_login") or "Nenhum acesso registrado"),
        ]
        for idx, (flbl, fval) in enumerate(fields):
            r, col = divmod(idx, 3)
            cell = tk.Frame(grid_info, bg="#FFFFFF")
            cell.grid(row=r, column=col, sticky="ew", padx=(0, 14), pady=(0, 10))
            _CrispText(cell, text=flbl, font=_get_font(8.8), fg=_C["muted"], bg="#FFFFFF", anchor="w").pack(anchor="w")
            _CrispText(cell, text=str(fval), font=_get_font(10.2, "semibold"), fg=_C["title_fg"], bg="#FFFFFF", anchor="w").pack(anchor="w", pady=(2, 0))

        # Barra de segurança / ativação rápida
        sec_box = tk.Frame(wrap, bg="#FAF8F4", highlightbackground="#E5E0D4", highlightthickness=1)
        sec_box.pack(fill="x", pady=(0, 16))
        sec_in = tk.Frame(sec_box, bg="#FAF8F4")
        sec_in.pack(fill="x", padx=14, pady=10)

        has_custom_pwd = bool(str(user.get("senha") or "").strip())
        pwd_desc = "Senha personalizada definida" if has_custom_pwd else "Usando senha padrão do sistema (0808)"
        sec_left = tk.Frame(sec_in, bg="#FAF8F4")
        sec_left.pack(side="left", fill="y")
        _CrispText(sec_left, text="Segurança de Acesso", font=_get_font(9.8, "bold"), fg=_C["title_fg"], bg="#FAF8F4", anchor="w").pack(anchor="w")
        _CrispText(
            sec_left,
            text=f"{pwd_desc}   ·   Cadastrado em: {user.get('criado_em') or '—'}",
            font=_get_font(8.8),
            fg=_C["muted"],
            bg="#FAF8F4",
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        if uid != 1:
            tog_txt = "Desativar usuário" if is_active else "Reativar usuário"
            tog_fg = "#DC2626" if is_active else "#15803D"
            tog_hov = "#FEF2F2" if is_active else "#ECFDF5"
            tog_bd = "#FCA5A5" if is_active else "#86EFAC"
            _PillButton(
                sec_in,
                text=tog_txt,
                font=_get_font(9.0, "semibold"),
                fg=tog_fg,
                bg_hex="#FFFFFF",
                hover_hex=tog_hov,
                parent_bg="#FAF8F4",
                border_hex=tog_bd,
                radius=8,
                height=32,
                padx=12,
                command=lambda u=user: self._toggle_active_user(u),
            ).pack(side="right", padx=(8, 0))
        else:
            _CrispText(sec_in, text="Conta principal protegida", font=_get_font(8.8, "semibold"), fg="#475569", bg="#FAF8F4", anchor="e").pack(side="right")

        tk.Frame(wrap, bg=_C["divider"], height=1).pack(fill="x", pady=(0, 14))

        # ── Permissões de Acesso ──────────────────────────────────────────────
        perm_hdr = tk.Frame(wrap, bg="#FFFFFF")
        perm_hdr.pack(fill="x", pady=(0, 8))
        if is_adm:
            _CrispText(
                perm_hdr, text="Permissões de Acesso", font=_get_font(11.2, "bold"),
                fg=_C["title_fg"], bg="#FFFFFF", anchor="w",
            ).pack(side="left")
            adm_banner = tk.Frame(wrap, bg="#EAEFF8", highlightbackground="#CBD5E1", highlightthickness=1)
            adm_banner.pack(fill="x", pady=(0, 16))
            ab_in = tk.Frame(adm_banner, bg="#EAEFF8")
            ab_in.pack(fill="x", padx=14, pady=10)
            _CrispText(
                ab_in,
                text="Acesso total automático",
                font=_get_font(9.8, "bold"),
                fg=_C["primary"],
                bg="#EAEFF8",
            ).pack(anchor="w")
            _CrispText(
                ab_in,
                text="Usuários com perfil Administrador têm acesso completo a todos os módulos e não precisam de permissões individuais.",
                font=_get_font(8.8),
                fg="#475569",
                bg="#EAEFF8",
            ).pack(anchor="w", pady=(2, 0))
        else:
            cnt_p, tot_p = count_granted_permissions(user)
            _CrispText(
                perm_hdr,
                text="Permissões do Colaborador",
                font=_get_font(11.2, "bold"),
                fg=_C["title_fg"],
                bg="#FFFFFF",
                anchor="w",
            ).pack(side="left")

            _PillButton(
                perm_hdr,
                text=f"{cnt_p} de {tot_p} liberadas",
                font=_get_font(8.6, "bold"),
                fg=_C["primary"] if cnt_p > 0 else "#64748B",
                bg_hex=_C["group_active"] if cnt_p > 0 else "#F1F5F9",
                hover_hex=_C["group_active"] if cnt_p > 0 else "#F1F5F9",
                parent_bg="#FFFFFF",
                radius=12,
                height=24,
                padx=11,
                command=None,
            ).pack(side="right")

            perm_map = user.get("permissoes") or {}
            granted = [ptitle for pkey, ptitle, _ in PERMISSOES_CATALOG if perm_map.get(pkey, False)]
            blocked = [ptitle for pkey, ptitle, _ in PERMISSOES_CATALOG if not perm_map.get(pkey, False)]

            p_card = tk.Frame(wrap, bg="#FAF8F4", highlightbackground="#E5E0D4", highlightthickness=1)
            p_card.pack(fill="x", pady=(0, 14))
            p_inner = tk.Frame(p_card, bg="#FAF8F4")
            p_inner.pack(fill="x", padx=16, pady=12)
            p_inner.columnconfigure(0, weight=1, uniform="perm_split")
            p_inner.columnconfigure(1, weight=0)
            p_inner.columnconfigure(2, weight=1, uniform="perm_split")

            col_allow = tk.Frame(p_inner, bg="#FAF8F4")
            col_allow.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
            _CrispText(
                col_allow,
                text=f"LIBERADAS ({len(granted)})",
                font=_get_font(8.4, "bold"),
                fg="#15803D",
                bg="#FAF8F4",
            ).pack(anchor="w", pady=(0, 6))
            if granted:
                for pt in granted:
                    r_g = tk.Frame(col_allow, bg="#FAF8F4")
                    r_g.pack(fill="x", pady=1)
                    tk.Label(r_g, text="✓", font=_get_font(9.2, "bold"), fg="#16A34A", bg="#FAF8F4", bd=0).pack(side="left", padx=(0, 6))
                    _CrispText(r_g, text=pt, font=_get_font(9.2, "semibold"), fg="#0F172A", bg="#FAF8F4").pack(side="left")
            else:
                _CrispText(col_allow, text="Nenhuma permissão liberada.", font=_get_font(9.0), fg="#64748B", bg="#FAF8F4").pack(anchor="w")

            tk.Frame(p_inner, bg="#E5E0D4", width=1).grid(row=0, column=1, sticky="ns", pady=2)

            col_block = tk.Frame(p_inner, bg="#FAF8F4")
            col_block.grid(row=0, column=2, sticky="nsew", padx=(14, 0))
            _CrispText(
                col_block,
                text=f"RESTRITAS ({len(blocked)})",
                font=_get_font(8.4, "bold"),
                fg="#64748B",
                bg="#FAF8F4",
            ).pack(anchor="w", pady=(0, 6))
            if blocked:
                for pt in blocked:
                    r_b = tk.Frame(col_block, bg="#FAF8F4")
                    r_b.pack(fill="x", pady=1)
                    tk.Label(r_b, text="—", font=_get_font(9.0, "bold"), fg="#94A3B8", bg="#FAF8F4", bd=0).pack(side="left", padx=(0, 6))
                    _CrispText(r_b, text=pt, font=_get_font(9.0), fg="#64748B", bg="#FAF8F4").pack(side="left")
            else:
                _CrispText(col_block, text="Todas as permissões estão liberadas.", font=_get_font(9.0), fg="#15803D", bg="#FAF8F4").pack(anchor="w")

        tk.Frame(wrap, bg=_C["divider"], height=1).pack(fill="x", pady=(0, 14))

        # ── Últimos Logins deste Usuário ──────────────────────────────────────
        lh_hdr = tk.Frame(wrap, bg="#FFFFFF")
        lh_hdr.pack(fill="x", pady=(0, 8))
        _CrispText(
            lh_hdr, text="Últimos Logins deste Usuário", font=_get_font(11.2, "bold"),
            fg=_C["title_fg"], bg="#FFFFFF", anchor="w",
        ).pack(side="left")

        _PillButton(
            lh_hdr,
            text="Ver Histórico Completo",
            font=_get_font(9.0, "semibold"),
            fg=_BRAND,
            bg_hex="#FAF8F4",
            hover_hex="#EAEFF8",
            parent_bg="#FFFFFF",
            border_hex="#DDD8CE",
            radius=8,
            height=30,
            padx=10,
            icon=self._ico_history_pil,
            command=lambda un=nome: self._open_full_history(un),
        ).pack(side="right")

        logs = get_user_login_history(nome, usuario_id=uid, limit=5)
        if not logs:
            empty_log = tk.Frame(wrap, bg="#F8FAFC", highlightbackground="#E2E8F0", highlightthickness=1)
            empty_log.pack(fill="x")
            _CrispText(
                empty_log,
                text="Nenhum evento de login registrado para este usuário até o momento.",
                font=_get_font(9.5),
                fg=_C["muted"],
                bg="#F8FAFC",
                anchor="center",
            ).pack(pady=16)
        else:
            tbl = tk.Frame(wrap, bg="#FFFFFF", highlightbackground="#E2E8F0", highlightthickness=1)
            tbl.pack(fill="x")
            th = tk.Frame(tbl, bg="#FAF8F4", height=32)
            th.pack(fill="x")
            th.pack_propagate(False)
            cols = [("DATA / HORA", 0.28), ("ORIGEM", 0.24), ("STATUS", 0.16), ("OBSERVAÇÃO", 0.32)]
            rx = 0.0
            for ctitle, rw in cols:
                tk.Label(
                    th, text=ctitle, font=_get_font(8.2, "bold"),
                    fg=_C["muted"], bg="#FAF8F4", anchor="w", padx=12, bd=0,
                ).place(relx=rx, rely=0, relwidth=rw, relheight=1.0)
                rx += rw
            tk.Frame(tbl, bg="#E2E8F0", height=1).pack(fill="x")

            for idx, ev in enumerate(logs):
                rbg = "#FFFFFF" if idx % 2 == 0 else "#FCFBF8"
                rr = tk.Frame(tbl, bg=rbg, height=36)
                rr.pack(fill="x")
                rr.pack_propagate(False)
                if idx < len(logs) - 1:
                    tk.Frame(rr, bg="#F1F5F9", height=1).place(relx=0, rely=1.0, relwidth=1.0, anchor="sw")
                tk.Label(rr, text=ev.get("data_hora", "—"), font=_get_font(9.2), fg=_C["title_fg"], bg=rbg, anchor="w", padx=12).place(relx=0.0, rely=0, relwidth=0.28, relheight=1.0)
                tk.Label(rr, text=ev.get("origem", "Tela de Login"), font=_get_font(9.2), fg=_C["text"], bg=rbg, anchor="w", padx=12).place(relx=0.28, rely=0, relwidth=0.24, relheight=1.0)

                st = ev.get("status", "Sucesso")
                if st == "Sucesso":
                    sbg, sfg = "#DCFCE7", "#166534"
                elif st == "Falha":
                    sbg, sfg = "#FEE2E2", "#DC2626"
                else:
                    sbg, sfg = "#E2E8F0", "#334155"
                st_cell = tk.Frame(rr, bg=rbg)
                st_cell.place(relx=0.52, rely=0, relwidth=0.16, relheight=1.0)
                tk.Label(st_cell, text=st, font=_get_font(8.2, "bold"), fg=sfg, bg=sbg, padx=8, pady=2).pack(side="left", padx=12, pady=7)

                obs_txt = ev.get("observacao") or ev.get("maquina") or "—"
                tk.Label(rr, text=obs_txt, font=_get_font(9.0), fg=_C["muted"], bg=rbg, anchor="w", padx=12).place(relx=0.68, rely=0, relwidth=0.32, relheight=1.0)

        self._det_cv.yview_moveto(0.0)

    def _open_full_history(self, user_nome: str):
        if self._admin:
            self._admin._pending_login_user_filter = user_nome
            self._admin.select_item("historico_login")
            if self._app and hasattr(self._app, "sidebar"):
                self._app.sidebar.set_active("admin_historico_login")

    def _toggle_active_user(self, user: dict):
        if not isinstance(user, dict) or user.get("id") == 1:
            return
        novo_ativo = not (user.get("ativo", True) is not False)
        saved = save_vendedor({"id": user.get("id"), "ativo": novo_ativo})
        self._sync_after_user_change(saved)
        self.refresh_data()
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(f"Usuário {'reativado' if novo_ativo else 'desativado'}!")

    def _confirm_delete_user(self, user: dict):
        if not isinstance(user, dict) or is_protected_user(user):
            return
        uid = user.get("id")
        nome = str(user.get("nome") or "Usuário")

        def _do_del():
            if delete_vendedor(uid):
                if self._selected_id == uid:
                    self._selected_id = None
                self._sync_after_user_change(deleted_id=uid)
                self.refresh_data()
                if self._app and hasattr(self._app, "show_toast"):
                    self._app.show_toast(f"Usuário '{nome}' excluído!")

        from pages.insumos_cadastrados import show_confirm_dialog

        show_confirm_dialog(
            self,
            self,
            f"Deseja excluir o usuário '{nome}' do sistema?",
            _do_del,
            title="Excluir usuário?",
            card_title=nome,
            card_badge=str(user.get("perfil") or "Operador"),
            card_meta_left=f"@{user.get('usuario') or 'usuario'}",
            card_meta_right="Ação permanente",
            cancel_label="CANCELAR (ESC)",
            confirm_label="EXCLUIR",
        )

    def _sync_after_user_change(self, saved_user: dict | None = None, deleted_id=None):
        """Mantém vendedor ativo, sessão e dropdown de login sincronizados após alterações."""
        try:
            active_v = get_active_vendedor()
            if saved_user and active_v and active_v.get("id") == saved_user.get("id"):
                if saved_user.get("ativo", True) is False:
                    users = [u for u in get_all_vendedores() if u.get("ativo", True) is not False]
                    if users:
                        set_active_vendedor(users[0])
                        if self._app and hasattr(self._app, "_on_vendedor_selected"):
                            self._app._on_vendedor_selected(users[0])
                else:
                    set_active_vendedor(saved_user)
                    if self._app:
                        self._app.active_vendedor = saved_user
                        for pid in ("home", "balcao", "caixa", "gaveta"):
                            pg = self._app._pages.get(pid)
                            if pg and hasattr(pg, "set_vendedor"):
                                pg.set_vendedor(saved_user["nome"])
            elif deleted_id is not None and active_v and active_v.get("id") == deleted_id:
                users = [u for u in get_all_vendedores() if u.get("ativo", True) is not False]
                if users:
                    set_active_vendedor(users[0])
                    if self._app:
                        self._app.active_vendedor = users[0]
            if self._app and getattr(self._app, "login_page", None) is not None:
                self._app.login_page._reload_users()
        except Exception:
            pass

    # ── Formulário em Página Completa (Novo / Editar Usuário) & Modais ───────

    def is_form_open(self) -> bool:
        return bool(self._form_open)

    def is_editing_user(self) -> bool:
        return bool(self._form_open and self._form_view is not None and self._form_view._editing_user is not None)

    def open_user_form(self, user: dict | None = None):
        if self._admin is not None:
            self._admin.close_active_popups()
        self._form_open = True
        self._list_wrap.pack_forget()
        if self._form_view is None:
            self._form_view = _UsuarioFormView(self, list_view=self, admin_page=self._admin, app=self._app)
        self._form_view.pack(fill="both", expand=True)
        self._form_view.load_user(user)
        if self._admin is not None:
            self._admin._render_header()

    def close_form(self, refresh: bool = False):
        if self._form_view is not None:
            self._form_view.close_selects()
            self._form_view.pack_forget()
        self._form_open = False
        self._list_wrap.pack(fill="both", expand=True, padx=6, pady=4)
        if refresh:
            self.refresh_data()
        if self._admin is not None:
            self._admin._render_header()

    def close_active_popups(self) -> bool:
        closed = False
        if self._filter_panel is not None:
            self._close_filter_panel()
            closed = True
        if self._form_view is not None:
            try:
                if self._form_view.close_selects():
                    closed = True
            except Exception:
                pass
        for attr in ("_active_modal", "_active_scrim"):
            w = getattr(self, attr, None)
            setattr(self, attr, None)
            if w is not None:
                try:
                    w.destroy()
                    closed = True
                except Exception:
                    pass
        return closed

    def open_user_modal(self, user: dict | None = None):
        """Compatibilidade: abre a página completa de Cadastro/Edição de Usuário."""
        self.open_user_form(user)

    def _open_styled_modal(self, title: str, width: int, height: int):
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
        _set_win32_owner(scrim, top)

        dlg = tk.Toplevel(top)
        dlg.overrideredirect(True)
        dlg.configure(bg="#FFFFFF")
        px = rx + (rw - width) // 2
        py = ry + (rh - height) // 2
        dlg.geometry(f"{width}x{height}+{px}+{py}")
        _set_win32_owner(dlg, top)

        sh_mgr = _LayeredPopupShadow(dlg, top)
        scrim.lift(top)
        dlg.lift(scrim)
        dlg.update_idletasks()
        _clip_popup_rounded(dlg, width, height, radius=14)
        sh_mgr.update(px, py, width, height, radius=14)
        try:
            dlg.lift(sh_mgr._sh_win if sh_mgr._sh_win is not None else scrim)
        except Exception:
            pass
        dlg.focus_force()

        self._active_modal = dlg
        self._active_scrim = scrim

        def _close_m():
            self.close_active_popups()
            _bring_window_front(top)

        scrim.bind("<Button-1>", lambda _e: _close_m())
        dlg.bind("<Escape>", lambda _e: _close_m())

        shell = tk.Frame(dlg, bg="#CBD5E1", bd=0)
        shell.pack(fill="both", expand=True)
        inner = tk.Frame(shell, bg="#FFFFFF", bd=0)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        hdr = tk.Frame(inner, bg="#FAF8F4", height=52)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)
        _CrispText(hdr, text=title, font=_get_font(12.5, "bold"), fg=_BRAND, bg="#FAF8F4").pack(side="left", padx=20)
        _make_close_btn(hdr, _close_m, bg_hex="#FAF8F4", size=30).pack(side="right", padx=14)
        tk.Frame(inner, bg="#E2E8F0", height=1).pack(side="top", fill="x")

        footer = tk.Frame(inner, bg="#FFFFFF", height=48)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        tk.Frame(inner, bg="#E2E8F0", height=1).pack(side="bottom", fill="x")

        body = tk.Frame(inner, bg="#FFFFFF", padx=22, pady=14)
        body.pack(side="top", fill="both", expand=True)
        return dlg, body, footer, _close_m

    def open_password_modal(self, user: dict):
        if not isinstance(user, dict):
            return
        dlg, body, footer, _close_m = self._open_styled_modal(
            f"Alterar Senha — {user.get('nome')}",
            width=420,
            height=305,
        )

        _CrispText(
            body, text="Nova senha de acesso *", font=_get_font(9.2, "semibold"),
            fg=_C["text"], bg="#FFFFFF",
        ).pack(anchor="w", pady=(0, 4))
        ent_pw = _RoundedEntry(body, placeholder="Mínimo 4 caracteres", height=38, bg_outer="#FFFFFF")
        ent_pw.pack(fill="x", pady=(0, 10))
        ent_pw._ent.configure(show="")

        _CrispText(
            body, text="Confirmar nova senha *", font=_get_font(9.2, "semibold"),
            fg=_C["text"], bg="#FFFFFF",
        ).pack(anchor="w", pady=(0, 4))
        ent_pw2 = _RoundedEntry(body, placeholder="Repita a nova senha", height=38, bg_outer="#FFFFFF")
        ent_pw2.pack(fill="x", pady=(0, 8))
        ent_pw2._ent.configure(show="")

        var_show = tk.BooleanVar(value=False)

        def _toggle_show():
            ch = "" if var_show.get() else "•"
            for ew in (ent_pw, ent_pw2):
                if not ew._is_ph:
                    ew._ent.configure(show=ch)

        for ew in (ent_pw, ent_pw2):
            ew._ent.bind("<FocusIn>", lambda _e, w=ew: w._ent.configure(show="" if var_show.get() else "•"), add="+")
            ew._ent.bind("<FocusOut>", lambda _e, w=ew: w._ent.configure(show="") if not w.get() else None, add="+")

        tk.Checkbutton(
            body,
            text="Mostrar senha",
            variable=var_show,
            command=_toggle_show,
            font=_get_font(9.2),
            fg=_C["muted"],
            bg="#FFFFFF",
            activebackground="#FFFFFF",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        ).pack(anchor="w")

        lbl_err = _CrispText(body, text="", font=_get_font(9.0, "semibold"), fg="#DC2626", bg="#FFFFFF", anchor="w")
        lbl_err.pack(fill="x", pady=(4, 0))

        def _save_pw():
            p1 = ent_pw.get().strip()
            p2 = ent_pw2.get().strip()
            if len(p1) < 4:
                lbl_err.configure(text="A senha deve ter pelo menos 4 caracteres.")
                ent_pw.focus_input()
                return
            if p1 != p2:
                lbl_err.configure(text="As senhas informadas não conferem.")
                ent_pw2.focus_input()
                return
            saved = save_vendedor({"id": user.get("id"), "senha": p1})
            _close_m()
            self._sync_after_user_change(saved)
            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Senha atualizada com sucesso!")

        footer.columnconfigure((0, 1), weight=1, uniform="pwfoot")
        footer.rowconfigure(0, weight=1)

        btn_c = tk.Label(footer, text="CANCELAR (ESC)", font=_get_font(9.8, "bold"), fg="#334155", bg="#FFFFFF", cursor="hand2")
        btn_c.grid(row=0, column=0, sticky="nsew")
        btn_c.bind("<Enter>", lambda _e: btn_c.configure(bg="#F1F5F9"))
        btn_c.bind("<Leave>", lambda _e: btn_c.configure(bg="#FFFFFF"))
        btn_c.bind("<Button-1>", lambda _e: _close_m())

        btn_s = tk.Label(footer, text="ATUALIZAR SENHA", font=_get_font(9.8, "bold"), fg="#FFFFFF", bg=_BRAND, cursor="hand2")
        btn_s.grid(row=0, column=1, sticky="nsew")
        btn_s.bind("<Enter>", lambda _e: btn_s.configure(bg=_BRAND_HOV))
        btn_s.bind("<Leave>", lambda _e: btn_s.configure(bg=_BRAND))
        btn_s.bind("<Button-1>", lambda _e: _save_pw())

        ent_pw.focus_input()


# ─────────────────────────────────────────────────────────────────────────────
# Página Completa: Cadastro / Edição de Usuário + Permissões
# ─────────────────────────────────────────────────────────────────────────────

class _UsuarioFormView(tk.Frame):
    """Tela em página completa com cards flutuantes para Cadastro / Edição e Permissões."""

    def __init__(self, parent, list_view: UsuariosAdminView, admin_page, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._list_view = list_view
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._editing_user: dict | None = None
        self._selects: list[_RoundedSelect] = []
        self._last_cv_w = 0
        self._ativo_val = True
        self._perm_state: dict[str, bool] = {}
        self._perm_checks: dict[str, _CheckBox] = {}
        self._manual_perm_edit = False

        self._build_ui()

    def _build_ui(self):
        outer = tk.Frame(self, bg=self._screen_bg)
        outer.pack(fill="both", expand=True)

        self._sb = _ThinScrollbar(outer, bg=self._screen_bg, width=10)
        self._sb.pack(side="right", fill="y", padx=(0, 4), pady=8)

        self._cv = tk.Canvas(outer, bg=self._screen_bg, bd=0, highlightthickness=0)
        self._cv.pack(side="left", fill="both", expand=True)
        self._cv.configure(yscrollcommand=self._sb.set)
        self._sb._cmd = self._cv.yview

        self._inner = tk.Frame(self._cv, bg=self._screen_bg)
        self._win_id = self._cv.create_window((0, 0), window=self._inner, anchor="nw")

        self._cv.bind("<Configure>", self._on_cv_configure)
        self._inner.bind("<Configure>", lambda _e: self._cv.configure(scrollregion=self._cv.bbox("all")))
        self._bind_scroll(self._cv)

        wrap = tk.Frame(self._inner, bg=self._screen_bg)
        wrap.pack(fill="x", expand=True, padx=24, pady=(12, 22))

        # ── CARD 1: 1. Dados do Usuário e Perfil de Acesso ───────────────────
        c1 = _FloatingCard(wrap, pad_x=8, pad_top=6, pad_bot=12, radius=13, alpha=20, screen_bg=self._screen_bg)
        c1.pack(fill="x", pady=(0, 12))
        b1 = tk.Frame(c1.body, bg="#FFFFFF")
        b1.pack(fill="x", padx=24, pady=(18, 20))
        self._sync_c1 = _sync_floating_card_height(c1, b1)

        h1 = tk.Frame(b1, bg="#FFFFFF")
        h1.pack(fill="x", pady=(0, 16))
        h1_l = tk.Frame(h1, bg="#FFFFFF")
        h1_l.pack(side="left", fill="x", expand=True)
        _CrispText(
            h1_l,
            text="1. Dados do Usuário e Perfil de Acesso",
            font=_get_font(12, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            h1_l,
            text="Define a identificação no PDV, o login de entrada, o perfil e os contatos",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 0))

        self._lbl_badge_mode = _CrispText(
            h1,
            text="Novo cadastro",
            font=_get_font(9.2, "semibold"),
            fg="#64748B",
            bg="#FFFFFF",
        )
        self._lbl_badge_mode.pack(side="right", anchor="n", pady=2)

        def _make_cell(parent, col: int, label_txt: str, pad_r: int = 14):
            cell = tk.Frame(parent, bg="#FFFFFF")
            cell.grid(row=0, column=col, sticky="ew", padx=(0, pad_r))
            _CrispText(cell, text=label_txt, font=_get_font(9.2, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 5))
            return cell

        row1 = tk.Frame(b1, bg="#FFFFFF")
        row1.pack(fill="x", pady=(0, 14))
        row1.columnconfigure((0, 1), weight=1, uniform="uf_r1")

        c_nome = _make_cell(row1, 0, "Nome completo *")
        self._inp_nome = _RoundedEntry(c_nome, placeholder="Ex.: João Silva", height=40, bg_outer="#FFFFFF")
        self._inp_nome.pack(fill="x")

        c_login = _make_cell(row1, 1, "Login / Usuário *", pad_r=0)
        self._inp_login = _RoundedEntry(c_login, placeholder="Ex.: joao.silva", height=40, bg_outer="#FFFFFF")
        self._inp_login.pack(fill="x")

        row2 = tk.Frame(b1, bg="#FFFFFF")
        row2.pack(fill="x")
        row2.columnconfigure((0, 1, 2), weight=1, uniform="uf_r2")

        c_perf = _make_cell(row2, 0, "Perfil de acesso *")
        self._sel_perf = _RoundedSelect(
            c_perf,
            options=[(p, p) for p in PERFIS_ACESSO],
            selected_key=PERFIS_ACESSO[2],
            height=40,
            bg_outer="#FFFFFF",
            on_change=self._on_perfil_changed,
        )
        self._sel_perf.pack(fill="x")
        self._selects.append(self._sel_perf)

        c_mail = _make_cell(row2, 1, "E-mail (opcional)")
        self._inp_email = _RoundedEntry(c_mail, placeholder="usuario@paescarioca.com", height=40, bg_outer="#FFFFFF")
        self._inp_email.pack(fill="x")

        c_tel = _make_cell(row2, 2, "Telefone / WhatsApp", pad_r=0)
        self._inp_tel = _RoundedEntry(c_tel, placeholder="(21) 99999-9999", height=40, bg_outer="#FFFFFF")
        self._inp_tel.pack(fill="x")

        # ── CARD 2: 2. Segurança de Acesso e Situação ────────────────────────
        c2 = _FloatingCard(wrap, pad_x=8, pad_top=6, pad_bot=12, radius=13, alpha=20, screen_bg=self._screen_bg)
        c2.pack(fill="x", pady=(0, 12))
        b2 = tk.Frame(c2.body, bg="#FFFFFF")
        b2.pack(fill="x", padx=24, pady=(18, 20))
        self._sync_c2 = _sync_floating_card_height(c2, b2)

        _CrispText(
            b2,
            text="2. Segurança de Acesso e Situação",
            font=_get_font(12, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            b2,
            text="Defina ou atualize a senha de login do usuário e controle se o acesso está ativo no sistema",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 14))

        row_pw = tk.Frame(b2, bg="#FFFFFF")
        row_pw.pack(fill="x", pady=(0, 8))
        row_pw.columnconfigure((0, 1), weight=1, uniform="uf_pw")

        c_pw = tk.Frame(row_pw, bg="#FFFFFF")
        c_pw.grid(row=0, column=0, sticky="ew", padx=(0, 14))
        self._lbl_pw1 = _CrispText(c_pw, text="Senha de acesso *", font=_get_font(9.2, "semibold"), fg="#334155", bg="#FFFFFF")
        self._lbl_pw1.pack(anchor="w", pady=(0, 5))
        self._inp_pw = _RoundedEntry(c_pw, placeholder="Mínimo 4 dígitos", height=40, bg_outer="#FFFFFF")
        self._inp_pw.pack(fill="x")

        c_pw2 = tk.Frame(row_pw, bg="#FFFFFF")
        c_pw2.grid(row=0, column=1, sticky="ew")
        _CrispText(c_pw2, text="Confirmar senha", font=_get_font(9.2, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 5))
        self._inp_pw2 = _RoundedEntry(c_pw2, placeholder="Repita a senha", height=40, bg_outer="#FFFFFF")
        self._inp_pw2.pack(fill="x")

        self._var_show_pw = tk.BooleanVar(value=False)

        def _toggle_show_pw():
            ch = "" if self._var_show_pw.get() else "•"
            for ew in (self._inp_pw, self._inp_pw2):
                if not ew._is_ph:
                    ew._ent.configure(show=ch)

        for ew in (self._inp_pw, self._inp_pw2):
            ew._ent.bind("<FocusIn>", lambda _e, w=ew: w._ent.configure(show="" if self._var_show_pw.get() else "•"), add="+")
            ew._ent.bind("<FocusOut>", lambda _e, w=ew: w._ent.configure(show="") if not w.get() else None, add="+")

        show_row = tk.Frame(b2, bg="#FFFFFF")
        show_row.pack(fill="x", pady=(0, 14))
        tk.Checkbutton(
            show_row,
            text="Mostrar senha",
            variable=self._var_show_pw,
            command=_toggle_show_pw,
            font=_get_font(9.2),
            fg="#475569",
            bg="#FFFFFF",
            activebackground="#FFFFFF",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        ).pack(side="left")

        status_box = tk.Frame(b2, bg="#FAF8F4", highlightbackground="#E5E0D4", highlightthickness=1)
        status_box.pack(fill="x")
        st_in = tk.Frame(status_box, bg="#FAF8F4")
        st_in.pack(fill="x", padx=16, pady=12)

        st_left = tk.Frame(st_in, bg="#FAF8F4")
        st_left.pack(side="left", fill="y")
        _CrispText(st_left, text="Situação do cadastro", font=_get_font(9.8, "bold"), fg="#0B1B33", bg="#FAF8F4").pack(anchor="w")
        _CrispText(
            st_left,
            text="Usuários desativados não aparecem na tela de login nem no seletor de vendedores do PDV",
            font=_get_font(8.8),
            fg="#64748B",
            bg="#FAF8F4",
        ).pack(anchor="w", pady=(2, 0))

        self._st_right = tk.Frame(st_in, bg="#FAF8F4")
        self._st_right.pack(side="right")

        self._btn_toggle_ativo = _PillButton(
            self._st_right,
            text="Usuário Ativo",
            font=_get_font(9.2, "semibold"),
            fg="#15803D",
            bg_hex="#DCFCE7",
            hover_hex="#BBF7D0",
            parent_bg="#FAF8F4",
            border_hex="#86EFAC",
            radius=8,
            height=34,
            padx=14,
            command=self._toggle_ativo_state,
        )
        self._lbl_protected = _CrispText(
            self._st_right,
            text="Conta principal sempre ativa",
            font=_get_font(9.0, "semibold"),
            fg="#475569",
            bg="#FAF8F4",
        )

        # ── CARD 3: 3. Permissões de Acesso + Rodapé de Ações ────────────────
        c3 = _FloatingCard(wrap, pad_x=8, pad_top=6, pad_bot=12, radius=13, alpha=20, screen_bg=self._screen_bg)
        c3.pack(fill="x")
        b3 = tk.Frame(c3.body, bg="#FFFFFF")
        b3.pack(fill="x", padx=24, pady=(18, 20))
        self._sync_c3 = _sync_floating_card_height(c3, b3)

        h3 = tk.Frame(b3, bg="#FFFFFF")
        h3.pack(fill="x", pady=(0, 12))
        h3_l = tk.Frame(h3, bg="#FFFFFF")
        h3_l.pack(side="left", fill="x", expand=True)
        _CrispText(
            h3_l,
            text="3. Permissões de Acesso",
            font=_get_font(12, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(anchor="w")
        self._lbl_perm_sub = _CrispText(
            h3_l,
            text="Defina quais funções do PDV e áreas administrativas o colaborador pode acessar",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
        )
        self._lbl_perm_sub.pack(anchor="w", pady=(2, 0))

        self._perm_quick_bar = tk.Frame(h3, bg="#FFFFFF")
        _PillButton(
            self._perm_quick_bar,
            text="Marcar todas",
            font=_get_font(8.8, "semibold"),
            fg=_BRAND,
            bg_hex="#FFFFFF",
            hover_hex="#EAEFF8",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=30,
            padx=12,
            command=lambda: self._set_all_perms(True),
        ).pack(side="left", padx=(0, 6))
        _PillButton(
            self._perm_quick_bar,
            text="Desmarcar todas",
            font=_get_font(8.8, "semibold"),
            fg="#475569",
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=30,
            padx=12,
            command=lambda: self._set_all_perms(False),
        ).pack(side="left")

        # Container dinâmico: aviso para Administrador OU grid de permissões para Colaborador
        self._perm_container = tk.Frame(b3, bg="#FFFFFF")
        self._perm_container.pack(fill="x", pady=(0, 14))

        self._admin_perm_notice = tk.Frame(self._perm_container, bg="#EAEFF8", highlightbackground="#CBD5E1", highlightthickness=1)
        an_in = tk.Frame(self._admin_perm_notice, bg="#EAEFF8")
        an_in.pack(fill="x", padx=16, pady=12)
        _CrispText(
            an_in,
            text="Perfil Administrador — Acesso total automático",
            font=_get_font(9.8, "bold"),
            fg=_BRAND,
            bg="#EAEFF8",
        ).pack(anchor="w")
        _CrispText(
            an_in,
            text="Não é necessário configurar permissões individuais para Administrador; todos os módulos e ações ficam liberados.",
            font=_get_font(8.8),
            fg="#475569",
            bg="#EAEFF8",
        ).pack(anchor="w", pady=(2, 0))

        self._collab_perm_grid = tk.Frame(self._perm_container, bg="#FFFFFF")
        self._collab_perm_grid.columnconfigure((0, 1), weight=1, uniform="perm_form")

        for idx, (pkey, ptitle, pdesc) in enumerate(PERMISSOES_CATALOG):
            r, col = divmod(idx, 2)
            row_box = tk.Frame(
                self._collab_perm_grid,
                bg="#FAF8F4",
                highlightbackground="#E5E0D4",
                highlightthickness=1,
                cursor="hand2",
            )
            row_box.grid(row=r, column=col, sticky="ew", padx=(0, 12 if col == 0 else 0), pady=(0, 8))
            r_in = tk.Frame(row_box, bg="#FAF8F4", cursor="hand2")
            r_in.pack(fill="x", padx=12, pady=9)

            chk = _CheckBox(
                r_in,
                initial=False,
                on_toggle=lambda val, k=pkey: self._on_perm_toggled(k, val),
                bg="#FAF8F4",
                checked_rgb=(11, 27, 51, 255),
            )
            chk.pack(side="left", anchor="n", padx=(0, 10), pady=(2, 0))
            self._perm_checks[pkey] = chk

            txt_c = tk.Frame(r_in, bg="#FAF8F4", cursor="hand2")
            txt_c.pack(side="left", fill="x", expand=True)
            lbl_t = _CrispText(txt_c, text=ptitle, font=_get_font(9.5, "semibold"), fg="#0B1B33", bg="#FAF8F4")
            lbl_t.pack(anchor="w")
            lbl_d = _CrispText(txt_c, text=pdesc, font=_get_font(8.4), fg="#64748B", bg="#FAF8F4")
            lbl_d.pack(anchor="w", pady=(1, 0))

            for w in (row_box, r_in, txt_c, lbl_t, lbl_d):
                w.bind("<Button-1>", chk.toggle)

        # Erro de validação inline
        self._lbl_err = _CrispText(
            b3, text="", font=_get_font(9.2, "semibold"),
            fg="#DC2626", bg="#FFFFFF", anchor="w",
        )
        self._lbl_err.pack(fill="x", pady=(0, 8))

        # Rodapé de Ações
        foot = tk.Frame(b3, bg="#FFFFFF")
        foot.pack(fill="x", pady=(4, 2))

        self._btn_excluir = _PillButton(
            foot,
            text="Excluir Usuário",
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

        self._btn_salvar = _PillButton(
            foot,
            text="Salvar Usuário",
            font=_get_font(9.8, "bold"),
            fg="#FFFFFF",
            bg_hex=_BRAND,
            hover_hex=_BRAND_HOV,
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

    def _on_perm_toggled(self, perm_key: str, val: bool):
        self._manual_perm_edit = True
        self._perm_state[perm_key] = bool(val)

    def _set_all_perms(self, val: bool):
        self._manual_perm_edit = True
        for pkey, _, _ in PERMISSOES_CATALOG:
            self._perm_state[pkey] = bool(val)
            if pkey in self._perm_checks:
                self._perm_checks[pkey].set(bool(val))

    def _refresh_permissions_section(self):
        perfil = self._sel_perf.get() or PERFIS_ACESSO[2]
        is_adm = is_admin_profile(perfil)

        self._admin_perm_notice.pack_forget()
        self._collab_perm_grid.pack_forget()
        self._perm_quick_bar.pack_forget()

        if is_adm:
            self._lbl_perm_sub.configure(text="Administradores possuem acesso irrestrito a todo o sistema")
            self._admin_perm_notice.pack(fill="x")
        else:
            self._lbl_perm_sub.configure(text="Defina quais funções do PDV e áreas administrativas este colaborador pode acessar")
            self._perm_quick_bar.pack(side="right", anchor="n")
            for pkey, _, _ in PERMISSOES_CATALOG:
                self._perm_checks[pkey].set(bool(self._perm_state.get(pkey, False)))
            self._collab_perm_grid.pack(fill="x")

        if hasattr(self, "_sync_c3"):
            self._sync_c3()

    def _on_perfil_changed(self, new_perfil: str):
        if self._editing_user is None and not self._manual_perm_edit and not is_admin_profile(new_perfil):
            self._perm_state = get_default_permissions_for_perfil(new_perfil)
        self._refresh_permissions_section()

    def _bind_scroll(self, target_cv):
        def _mw(ev):
            try:
                if not target_cv.winfo_exists() or not target_cv.winfo_ismapped():
                    return
                for sel in self._selects:
                    if sel._open:
                        return
                lo, hi = target_cv.yview()
                if lo <= 0.0 and hi >= 1.0:
                    return
                rx, ry = target_cv.winfo_rootx(), target_cv.winfo_rooty()
                rw, rh = target_cv.winfo_width(), target_cv.winfo_height()
                if rx <= ev.x_root <= rx + rw and ry <= ev.y_root <= ry + rh:
                    target_cv.yview_scroll(-1 * (ev.delta // 120), "units")
            except Exception:
                pass

        self._mw_bind_id = None

        def _attach(_e=None):
            if self._mw_bind_id is None:
                self._mw_bind_id = self.winfo_toplevel().bind("<MouseWheel>", _mw, add="+")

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
            self.close_selects()

    def close_selects(self) -> bool:
        closed = False
        for sel in self._selects:
            if getattr(sel, "_open", False):
                sel.close_popup()
                closed = True
        return closed

    def _sync_ativo_btn(self):
        if self._ativo_val:
            self._btn_toggle_ativo.set_style(
                text="Usuário Ativo",
                fg="#15803D",
                bg_hex="#DCFCE7",
                hover_hex="#BBF7D0",
                border_hex="#86EFAC",
            )
        else:
            self._btn_toggle_ativo.set_style(
                text="Usuário Desativado",
                fg="#DC2626",
                bg_hex="#FEE2E2",
                hover_hex="#FECACA",
                border_hex="#FCA5A5",
            )

    def _toggle_ativo_state(self):
        self._ativo_val = not self._ativo_val
        self._sync_ativo_btn()

    def load_user(self, user: dict | None = None):
        self.close_selects()
        self._editing_user = dict(user) if user else None
        is_edit = self._editing_user is not None
        self._manual_perm_edit = False

        self._lbl_err.configure(text="")
        self._var_show_pw.set(False)

        if is_edit:
            login_u = str(self._editing_user.get("usuario") or "usuario")
            perfil_u = str(self._editing_user.get("perfil") or PERFIS_ACESSO[2])
            self._lbl_badge_mode.configure(text=f"Editando @{login_u}")
            self._inp_nome.set(str(self._editing_user.get("nome") or ""))
            self._inp_login.set(login_u)
            self._sel_perf.set(perfil_u)
            self._inp_email.set(str(self._editing_user.get("email") or ""))
            self._inp_tel.set(str(self._editing_user.get("telefone") or ""))

            self._lbl_pw1.configure(text="Nova senha (opcional)")
            self._inp_pw._placeholder = "Deixe em branco para manter a atual"
            self._inp_pw2._placeholder = "Repita a nova senha"
            self._btn_salvar.set_style(text="Salvar Alterações")
            if is_admin_profile(perfil_u):
                self._perm_state = get_default_permissions_for_perfil("Operador de Caixa")
            else:
                self._perm_state = dict(self._editing_user.get("permissoes") or get_default_permissions_for_perfil(perfil_u))
        else:
            perfil_def = PERFIS_ACESSO[2]
            self._lbl_badge_mode.configure(text="Novo cadastro")
            self._inp_nome.set("")
            self._inp_login.set("")
            self._sel_perf.set(perfil_def)
            self._inp_email.set("")
            self._inp_tel.set("")

            self._lbl_pw1.configure(text="Senha de acesso *")
            self._inp_pw._placeholder = "Mínimo 4 dígitos"
            self._inp_pw2._placeholder = "Repita a senha"
            self._btn_salvar.set_style(text="Salvar Usuário")
            self._perm_state = get_default_permissions_for_perfil(perfil_def)

        self._inp_pw._focused = False
        self._inp_pw2._focused = False
        self._inp_pw._ent.configure(show="")
        self._inp_pw2._ent.configure(show="")
        self._inp_pw.set("")
        self._inp_pw2.set("")

        self._ativo_val = True if not is_edit else (self._editing_user.get("ativo", True) is not False)
        self._btn_toggle_ativo.pack_forget()
        self._lbl_protected.pack_forget()
        if is_edit and self._editing_user.get("id") == 1:
            self._lbl_protected.pack(side="right")
        else:
            self._sync_ativo_btn()
            self._btn_toggle_ativo.pack(side="right")

        self._btn_excluir.pack_forget()
        if is_edit and not is_protected_user(self._editing_user):
            self._btn_excluir.pack(side="left")

        self._refresh_permissions_section()
        if hasattr(self, "_sync_c1"):
            self._sync_c1()
        if hasattr(self, "_sync_c2"):
            self._sync_c2()
        if hasattr(self, "_sync_c3"):
            self._sync_c3()
        self._cv.yview_moveto(0.0)
        self.after(30, self._inp_nome.focus_input)

    def _on_save(self):
        is_edit = self._editing_user is not None
        nome = self._inp_nome.get().strip()
        login_txt = self._inp_login.get().strip()
        perfil = self._sel_perf.get() or PERFIS_ACESSO[2]
        pw1 = self._inp_pw.get().strip()
        pw2 = self._inp_pw2.get().strip()

        if not nome:
            self._lbl_err.configure(text="Informe o nome completo do usuário.")
            self._inp_nome.focus_input()
            return
        if not login_txt:
            login_txt = re.sub(r"[^a-z0-9]+", ".", nome.lower()).strip(".") or "usuario"

        for existing in get_all_vendedores(force_reload=True):
            if is_edit and existing.get("id") == self._editing_user.get("id"):
                continue
            if str(existing.get("nome") or "").strip().lower() == nome.lower():
                self._lbl_err.configure(text="Já existe outro usuário cadastrado com este nome.")
                self._inp_nome.focus_input()
                return

        if not is_edit and len(pw1) < 4:
            self._lbl_err.configure(text="Defina uma senha com pelo menos 4 caracteres.")
            self._inp_pw.focus_input()
            return
        if pw1:
            if len(pw1) < 4:
                self._lbl_err.configure(text="A nova senha deve ter pelo menos 4 caracteres.")
                self._inp_pw.focus_input()
                return
            if pw1 != pw2:
                self._lbl_err.configure(text="As senhas informadas não conferem.")
                self._inp_pw2.focus_input()
                return

        if is_admin_profile(perfil):
            perms_payload = {k: True for k, _, _ in PERMISSOES_CATALOG}
        else:
            perms_payload = {k: bool(self._perm_state.get(k, False)) for k, _, _ in PERMISSOES_CATALOG}

        payload = {
            "nome": nome,
            "usuario": login_txt,
            "perfil": perfil,
            "email": self._inp_email.get().strip(),
            "telefone": self._inp_tel.get().strip(),
            "ativo": True if (is_edit and self._editing_user.get("id") == 1) else bool(self._ativo_val),
            "permissoes": perms_payload,
        }
        if is_edit:
            payload["id"] = self._editing_user.get("id")
            if pw1:
                payload["senha"] = pw1
        else:
            payload["senha"] = pw1

        saved = save_vendedor(payload)
        self._list_view._selected_id = saved.get("id")
        self._list_view._sync_after_user_change(saved)
        self._list_view.close_form(refresh=True)
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast("Usuário atualizado!" if is_edit else "Usuário cadastrado!")

    def _on_delete(self):
        user = self._editing_user
        if not isinstance(user, dict) or is_protected_user(user):
            return
        uid = user.get("id")
        nome = str(user.get("nome") or "Usuário")

        def _do_del():
            if delete_vendedor(uid):
                if self._list_view._selected_id == uid:
                    self._list_view._selected_id = None
                self._list_view._sync_after_user_change(deleted_id=uid)
                self._list_view.close_form(refresh=True)
                if self._app and hasattr(self._app, "show_toast"):
                    self._app.show_toast(f"Usuário '{nome}' excluído!")

        from pages.insumos_cadastrados import show_confirm_dialog

        show_confirm_dialog(
            self,
            self,
            f"Deseja excluir o usuário '{nome}' do sistema?",
            _do_del,
            title="Excluir usuário?",
            card_title=nome,
            card_badge=str(user.get("perfil") or "Operador"),
            card_meta_left=f"@{user.get('usuario') or 'usuario'}",
            card_meta_right="Ação permanente",
            cancel_label="CANCELAR (ESC)",
            confirm_label="EXCLUIR",
        )

    def close(self):
        self.close_selects()
        self._list_view.close_form(refresh=False)
