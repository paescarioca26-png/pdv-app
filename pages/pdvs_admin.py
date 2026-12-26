"""
PDV - Ponto de Venda
Tela: Administração -> PDVs / Caixas (Cadastro, Renomeação, Ativação e Exclusão)
Visual limpo Master-Detail + Formulário em página completa no padrão oficial (#F6F4ED).
"""

import re
import tkinter as tk
from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from data.pdvs_db import (
    delete_pdv,
    get_all_pdvs,
    get_current_session_pdv_name,
    is_protected_pdv,
    save_pdv,
    set_current_session_pdv_name,
)
from pages.area_admin import (
    _C,
    _CrispText,
    _FloatingCard,
    _PillButton,
    _ThinScrollbar,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _make_pencil_icon,
    _make_search_icon,
    _make_trash_icon,
)
from pages.cadastro_produtos import (
    _RoundedEntry,
    _sync_floating_card_height,
)


_BRAND = COLORS.get("primary", "#0B1B33")
_BRAND_HOV = COLORS.get("primary_hover", "#162B4E")


def _pdv_badge_text(pdv: dict) -> str:
    cod = str(pdv.get("codigo") or "").strip()
    if cod:
        m = re.search(r"(\d+)$", cod)
        if m:
            return f"P{int(m.group(1))}"
        return cod[:2].upper()
    return f"P{pdv.get('id', 1)}"


class PdvsAdminView(tk.Frame):
    """Subtela 'PDV' dentro de Área Administrativa -> Administração."""

    def __init__(self, parent, admin_page, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._all_pdvs: list[dict] = []
        self._filtered: list[dict] = []
        self._selected_id = None
        self._status_filter = "Todos"
        self._search_term = ""
        self._session_pdv_name = ""

        self._form_open: bool = False
        self._form_view: "_PdvFormView | None" = None
        self._avatar_cache: dict = {}
        self._filter_btns: dict[str, _PillButton] = {}

        self._ico_search = _make_search_icon((16, 16), master=self)
        self._ico_pencil_pil = _make_pencil_icon((15, 15), color=(15, 26, 46, 255), return_pil=True)
        self._ico_trash_pil = _make_trash_icon((15, 15), color=(220, 38, 38, 255), return_pil=True)

        self._build_ui()
        self.refresh_data()

    def _get_avatar_img(self, size: int, bg_hex: str, master):
        key = (size, bg_hex)
        if key not in self._avatar_cache:
            scale = 4
            S = size * scale
            im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.ellipse([0, 0, S - 1, S - 1], fill=_hex_to_rgba(bg_hex))
            self._avatar_cache[key] = ImageTk.PhotoImage(
                im.resize((size, size), Image.Resampling.LANCZOS), master=master
            )
        return self._avatar_cache[key]

    def _build_ui(self):
        wrap = tk.Frame(self, bg=self._screen_bg)
        wrap.pack(fill="both", expand=True, padx=12, pady=(8, 12))
        self._list_wrap = wrap

        # ── Coluna Esquerda (Lista de PDVs) ───────────────────────────────────
        left_fc = _FloatingCard(wrap, width=370, pad_x=10, pad_top=10, pad_bot=14, radius=14, alpha=22, screen_bg=self._screen_bg)
        left_fc.pack(side="left", fill="y", padx=(0, 8))
        left_fc.pack_propagate(False)
        left_body = left_fc.body

        # Busca
        s_wrap = tk.Frame(left_body, bg="#FFFFFF")
        s_wrap.pack(side="top", fill="x", padx=14, pady=(14, 10))
        s_cv = tk.Canvas(s_wrap, height=38, bg="#FFFFFF", bd=0, highlightthickness=0)
        s_cv.pack(fill="x")
        s_refs = {}

        def _draw_search(w=None, focused=False):
            sw = int(w or s_cv.winfo_width() or 320)
            if sw < 40:
                sw = 320
            s_cv.delete("all")
            bcol = _hex_to_rgba(_BRAND if focused else "#CBD5E1")
            bpx = 1.4 if focused else 1.0
            ck = (sw, focused)
            if ck not in s_refs:
                if len(s_refs) > 12:
                    s_refs.clear()
                s_refs[ck] = _make_box_img(sw, 38, 9, (250, 248, 244, 255), bcol, bpx, master=s_cv)
            s_cv.create_image(0, 0, image=s_refs[ck], anchor="nw")
            s_cv.create_image(14, 19, image=self._ico_search, anchor="w")

        self._search_var = tk.StringVar()
        self._search_is_ph = True
        _PH = "Buscar PDV por nome ou código..."
        self._search_entry = tk.Entry(
            s_cv,
            textvariable=self._search_var,
            font=_get_font(9.8),
            fg="#64748B",
            bg="#FAF8F4",
            bd=0,
            highlightthickness=0,
            insertbackground=_BRAND,
        )
        self._search_var.set(_PH)
        self._search_entry.place(x=36, y=8, relwidth=1.0, width=-48, height=22)

        def _on_sin(_e=None):
            _draw_search(focused=True)
            if self._search_is_ph:
                self._search_is_ph = False
                self._search_entry.configure(fg=_C["title_fg"])
                self._search_var.set("")

        def _on_sout(_e=None):
            _draw_search(focused=False)
            if not self._search_var.get().strip():
                self._search_is_ph = True
                self._search_entry.configure(fg="#64748B")
                self._search_var.set(_PH)

        def _on_schange(*_):
            if self._search_is_ph:
                return
            self._search_term = self._search_var.get().strip().lower()
            self._apply_filters(keep_selection=True)

        s_cv.bind("<Configure>", lambda e: _draw_search(e.width, focused=(self.focus_get() == self._search_entry)))
        s_cv.bind("<Button-1>", lambda _e: self._search_entry.focus_set())
        self._search_entry.bind("<FocusIn>", _on_sin)
        self._search_entry.bind("<FocusOut>", _on_sout)
        self._search_var.trace_add("write", _on_schange)
        _draw_search(320, False)

        # Pílulas de filtro (Todos | Ativos | Inativos)
        f_row = tk.Frame(left_body, bg="#FFFFFF")
        f_row.pack(side="top", fill="x", padx=14, pady=(0, 8))
        for flabel in ("Todos", "Ativos", "Inativos"):
            pb = _PillButton(
                f_row,
                text=flabel,
                font=_get_font(9.0, "semibold"),
                fg="#FFFFFF" if flabel == "Todos" else "#334155",
                bg_hex=_BRAND if flabel == "Todos" else "#F8FAFC",
                hover_hex=_BRAND_HOV if flabel == "Todos" else "#EEF2F6",
                parent_bg="#FFFFFF",
                border_hex=None if flabel == "Todos" else "#E2E8F0",
                radius=15,
                height=30,
                padx=14,
                command=lambda lbl=flabel: self._set_status_filter(lbl),
            )
            pb.pack(side="left", padx=(0, 6))
            self._filter_btns[flabel] = pb

        self._lbl_count = _CrispText(
            f_row, text="0 PDV(s)", font=_get_font(8.8),
            fg=_C["muted"], bg="#FFFFFF", anchor="e",
        )
        self._lbl_count.pack(side="right", padx=(4, 0))

        tk.Frame(left_body, bg=_C["divider"], height=1).pack(side="top", fill="x", padx=14)

        # Lista rolável
        list_wrap = tk.Frame(left_body, bg="#FFFFFF")
        list_wrap.pack(side="top", fill="both", expand=True, padx=(8, 4), pady=(6, 8))

        self._list_cv = tk.Canvas(list_wrap, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._list_sb = _ThinScrollbar(list_wrap, command=self._list_cv.yview, bg="#FFFFFF")
        self._list_cv.configure(yscrollcommand=self._list_sb.set)
        self._list_cv.pack(side="left", fill="both", expand=True)
        self._list_sb.pack(side="right", fill="y", padx=(2, 2))

        self._list_inner = tk.Frame(self._list_cv, bg="#FFFFFF")
        self._list_win_id = self._list_cv.create_window((0, 0), window=self._list_inner, anchor="nw")
        self._list_inner.bind("<Configure>", lambda _e: self._list_cv.configure(scrollregion=self._list_cv.bbox("all")))
        self._list_cv.bind("<Configure>", lambda e: self._list_cv.itemconfigure(self._list_win_id, width=e.width))
        self._list_cv.bind("<MouseWheel>", lambda e: self._list_cv.yview_scroll(-1 * (e.delta // 120), "units"))

        # ── Coluna Direita (Detalhes do PDV) ──────────────────────────────────
        right_fc = _FloatingCard(wrap, pad_x=10, pad_top=10, pad_bot=14, radius=14, alpha=22, screen_bg=self._screen_bg)
        right_fc.pack(side="left", fill="both", expand=True)
        self._detail_body = right_fc.body

    def _set_status_filter(self, label: str):
        self._status_filter = label
        for flabel, pb in self._filter_btns.items():
            active = flabel == label
            pb.set_style(
                fg="#FFFFFF" if active else "#334155",
                bg_hex=_BRAND if active else "#F8FAFC",
                hover_hex=_BRAND_HOV if active else "#EEF2F6",
                border_hex=None if active else "#E2E8F0",
            )
        self._apply_filters(keep_selection=True)

    def select_pdv_by_id(self, pid):
        self._selected_id = pid
        self.refresh_data()

    def refresh_data(self):
        self._all_pdvs = list(get_all_pdvs(force_reload=True) or [])
        self._session_pdv_name = get_current_session_pdv_name()
        self._apply_filters(keep_selection=True)

    def _apply_filters(self, keep_selection: bool = True):
        term = self._search_term
        st = self._status_filter
        res = []
        for p in self._all_pdvs:
            is_active = p.get("ativo", True) is not False
            if st == "Ativos" and not is_active:
                continue
            if st == "Inativos" and is_active:
                continue
            if term:
                hay = " ".join([
                    str(p.get("nome") or ""),
                    str(p.get("codigo") or ""),
                    str(p.get("descricao") or ""),
                ]).lower()
                if term not in hay:
                    continue
            res.append(p)

        self._filtered = res
        self._lbl_count.configure(text=f"{len(res)} PDV(s)")

        if not res:
            self._selected_id = None
        elif not keep_selection or not any(p.get("id") == self._selected_id for p in res):
            self._selected_id = res[0].get("id")

        self._render_list()
        self._render_detail()

    def _render_list(self):
        for ch in self._list_inner.winfo_children():
            ch.destroy()

        if not self._filtered:
            _CrispText(
                self._list_inner,
                text="Nenhum PDV encontrado.",
                font=_get_font(10),
                fg=_C["muted"],
                bg="#FFFFFF",
                anchor="center",
            ).pack(fill="x", pady=36)
            return

        sess_low = self._session_pdv_name.strip().lower()
        for p in self._filtered:
            pid = p.get("id")
            is_sel = (pid == self._selected_id)
            is_active = p.get("ativo", True) is not False
            is_sess = str(p.get("nome") or "").strip().lower() == sess_low
            bg_c = "#F1F5F9" if is_sel else "#FFFFFF"
            bd_c = _BRAND if is_sel else "#F1F5F9"

            row_card = tk.Frame(
                self._list_inner,
                bg=bg_c,
                highlightbackground=bd_c,
                highlightthickness=1,
                cursor="hand2",
            )
            row_card.pack(fill="x", padx=6, pady=3)
            inner = tk.Frame(row_card, bg=bg_c)
            inner.pack(fill="x", padx=10, pady=9)

            ini = _pdv_badge_text(p)
            av_bg = _BRAND if is_active else "#94A3B8"
            tk.Label(
                inner, text=ini, font=_get_font(9.5, "bold"),
                fg="#FFFFFF", bg=av_bg, width=3, height=1, padx=2, pady=6, bd=0,
            ).pack(side="left", padx=(0, 10))

            mid = tk.Frame(inner, bg=bg_c)
            mid.pack(side="left", fill="both", expand=True)

            top_l = tk.Frame(mid, bg=bg_c)
            top_l.pack(fill="x")
            _CrispText(
                top_l,
                text=str(p.get("nome") or "PDV"),
                font=_get_font(10.2, "semibold"),
                fg=_C["title_fg"],
                bg=bg_c,
                anchor="w",
            ).pack(side="left")

            st_txt = "Ativo" if is_active else "Inativo"
            st_bg = "#DCFCE7" if is_active else "#FEE2E2"
            st_fg = "#166534" if is_active else "#DC2626"
            tk.Label(
                top_l, text=st_txt, font=_get_font(8.0, "bold"),
                fg=st_fg, bg=st_bg, padx=7, pady=1, bd=0,
            ).pack(side="right")

            sub_parts = [str(p.get("codigo") or f"PDV-{pid:02d}")]
            if is_sess:
                sub_parts.append("Em uso na sessão")
            elif p.get("descricao"):
                sub_parts.append(str(p["descricao"]))
            _CrispText(
                mid,
                text="  ·  ".join(sub_parts),
                font=_get_font(8.8),
                fg="#0E7490" if is_sess else _C["muted"],
                bg=bg_c,
                anchor="w",
            ).pack(anchor="w", pady=(2, 0))

            def _bind_sel(w, target_id=pid):
                w.bind("<Button-1>", lambda _e: self._on_select_pdv(target_id))
                w.bind("<MouseWheel>", lambda e: self._list_cv.yview_scroll(-1 * (e.delta // 120), "units"))
                for c in w.winfo_children():
                    _bind_sel(c, target_id)

            _bind_sel(row_card)

    def _on_select_pdv(self, pid):
        if self._selected_id == pid:
            return
        self._selected_id = pid
        self._render_list()
        self._render_detail()

    def _render_detail(self):
        for ch in self._detail_body.winfo_children():
            ch.destroy()

        pdv = next((p for p in self._filtered if p.get("id") == self._selected_id), None)
        if pdv is None:
            empty = tk.Frame(self._detail_body, bg="#FFFFFF")
            empty.pack(fill="both", expand=True)
            _CrispText(
                empty,
                text="Selecione um PDV na lista ao lado ou clique em '+ Novo PDV'.",
                font=_get_font(11),
                fg=_C["muted"],
                bg="#FFFFFF",
                anchor="center",
            ).pack(expand=True)
            return

        pid = pdv.get("id")
        nome = str(pdv.get("nome") or "PDV")
        cod = str(pdv.get("codigo") or f"PDV-{pid:02d}")
        is_active = pdv.get("ativo", True) is not False
        protected = is_protected_pdv(pdv)
        is_sess = nome.strip().lower() == self._session_pdv_name.strip().lower()

        wrap = tk.Frame(self._detail_body, bg="#FFFFFF")
        wrap.pack(fill="both", expand=True, padx=24, pady=20)

        # ── Cabeçalho ─────────────────────────────────────────────────────────
        hdr = tk.Frame(wrap, bg="#FFFFFF")
        hdr.pack(fill="x", pady=(0, 14))

        ini = _pdv_badge_text(pdv)
        av_cv = tk.Canvas(hdr, width=56, height=56, bg="#FFFFFF", bd=0, highlightthickness=0)
        av_cv.pack(side="left", padx=(0, 14))
        av_img = self._get_avatar_img(56, _BRAND if is_active else "#64748B", av_cv)
        av_cv._img = av_img
        av_cv.create_image(28, 28, image=av_img, anchor="center")
        av_cv.create_text(28, 27, text=ini, font=_get_font(14, "bold"), fill="#FFFFFF", anchor="center")

        title_col = tk.Frame(hdr, bg="#FFFFFF")
        title_col.pack(side="left", fill="y")
        _CrispText(
            title_col, text=nome, font=_get_font(15, "bold"),
            fg=_C["title_fg"], bg="#FFFFFF", anchor="w",
        ).pack(anchor="w")

        meta_row = tk.Frame(title_col, bg="#FFFFFF")
        meta_row.pack(anchor="w", pady=(3, 0))
        _CrispText(
            meta_row,
            text=f"{cod}  ·  {'PDV ativo' if is_active else 'PDV desativado'}",
            font=_get_font(9.5),
            fg=_C["muted"],
            bg="#FFFFFF",
        ).pack(side="left", padx=(0, 8))

        if is_sess:
            tk.Label(
                meta_row, text="Sessão Atual", font=_get_font(8.3, "bold"),
                fg="#0E7490", bg="#E0F2FE", padx=8, pady=2, bd=0,
            ).pack(side="left", padx=(0, 6))

        if pid == 1:
            tk.Label(
                meta_row, text="Principal", font=_get_font(8.3, "bold"),
                fg="#1E40AF", bg="#DBEAFE", padx=8, pady=2, bd=0,
            ).pack(side="left")

        acts = tk.Frame(hdr, bg="#FFFFFF")
        acts.pack(side="right", anchor="ne")

        _PillButton(
            acts,
            text="Editar / Renomear",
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
            command=lambda p=pdv: self.open_pdv_form(p),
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
                command=lambda p=pdv: self._confirm_delete_pdv(p),
            ).pack(side="left")

        tk.Frame(wrap, bg=_C["divider"], height=1).pack(fill="x", pady=(4, 16))

        # ── Dados do PDV ──────────────────────────────────────────────────────
        _CrispText(
            wrap, text="Dados do Ponto de Venda", font=_get_font(11.5, "bold"),
            fg=_C["title_fg"], bg="#FFFFFF", anchor="w",
        ).pack(anchor="w", pady=(0, 10))

        grid_info = tk.Frame(wrap, bg="#FFFFFF")
        grid_info.pack(fill="x", pady=(0, 14))
        grid_info.columnconfigure((0, 1, 2), weight=1, uniform="pdvinfo")

        fields = [
            ("Nome do PDV (Caixa)", nome),
            ("Código", cod),
            ("Situação", "Ativo" if is_active else "Desativado"),
            ("Uso na Sessão", "Sim — caixa em uso agora" if is_sess else "Não selecionado na sessão atual"),
            ("Cadastrado em", pdv.get("criado_em") or "—"),
            ("Local / Descrição", pdv.get("descricao") or "—"),
        ]
        for idx, (flbl, fval) in enumerate(fields):
            r, col = divmod(idx, 3)
            cell = tk.Frame(grid_info, bg="#FFFFFF")
            cell.grid(row=r, column=col, sticky="ew", padx=(0, 14), pady=(0, 10))
            _CrispText(cell, text=flbl, font=_get_font(8.8), fg=_C["muted"], bg="#FFFFFF", anchor="w").pack(anchor="w")
            _CrispText(cell, text=str(fval), font=_get_font(10.2, "semibold"), fg=_C["title_fg"], bg="#FFFFFF", anchor="w").pack(anchor="w", pady=(2, 0))

        # ── Card Ação de Sessão / Situação ────────────────────────────────────
        sec_box = tk.Frame(wrap, bg="#FAF8F4", highlightbackground="#E5E0D4", highlightthickness=1)
        sec_box.pack(fill="x", pady=(4, 0))
        sec_in = tk.Frame(sec_box, bg="#FAF8F4")
        sec_in.pack(fill="x", padx=14, pady=12)

        sec_left = tk.Frame(sec_in, bg="#FAF8F4")
        sec_left.pack(side="left", fill="y")
        _CrispText(
            sec_left, text="Uso na Abertura e Sessão do Caixa", font=_get_font(9.8, "bold"),
            fg=_C["title_fg"], bg="#FAF8F4", anchor="w",
        ).pack(anchor="w")
        _CrispText(
            sec_left,
            text="Ao renomear o PDV em uso, o cabeçalho de Configurações e Fechamento de Caixa atualiza automaticamente.",
            font=_get_font(8.8),
            fg=_C["muted"],
            bg="#FAF8F4",
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        btn_right = tk.Frame(sec_in, bg="#FAF8F4")
        btn_right.pack(side="right")

        if is_active and not is_sess:
            _PillButton(
                btn_right,
                text="Usar na Sessão Atual",
                font=_get_font(9.0, "semibold"),
                fg="#FFFFFF",
                bg_hex=_BRAND,
                hover_hex=_BRAND_HOV,
                parent_bg="#FAF8F4",
                radius=8,
                height=32,
                padx=12,
                command=lambda n=nome: self._set_session_pdv(n),
            ).pack(side="left", padx=(0, 8))

        if pid != 1:
            tog_txt = "Desativar PDV" if is_active else "Reativar PDV"
            tog_fg = "#DC2626" if is_active else "#15803D"
            tog_hov = "#FEF2F2" if is_active else "#ECFDF5"
            tog_bd = "#FCA5A5" if is_active else "#86EFAC"
            _PillButton(
                btn_right,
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
                command=lambda p=pdv: self._toggle_active_pdv(p),
            ).pack(side="left")
        elif is_sess:
            _CrispText(
                btn_right, text="Ativo nesta sessão", font=_get_font(8.8, "semibold"),
                fg="#0E7490", bg="#FAF8F4",
            ).pack(side="left")

    def _sync_app_pdv_refs(self):
        """Sincroniza nome do PDV em Abertura de Caixa, Configurações e Fechamento."""
        if not self._app:
            return
        try:
            cur_name = get_current_session_pdv_name()
            pages = getattr(self._app, "_pages", {}) or {}
            ab = pages.get("abertura_caixa")
            if ab is not None and hasattr(ab, "_on_reload_options"):
                ab._on_reload_options()
            fc = pages.get("fechar_caixa")
            if fc is not None and hasattr(fc, "set_caixa_nome"):
                fc.set_caixa_nome(cur_name)
            cfg = pages.get("config")
            if cfg is not None and hasattr(cfg, "refresh_info"):
                cfg.refresh_info()
        except Exception:
            pass

    def _set_session_pdv(self, nome: str):
        if set_current_session_pdv_name(nome):
            self._sync_app_pdv_refs()
            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(f"Sessão atual definida para '{nome}'!")

    def _toggle_active_pdv(self, pdv: dict):
        if not isinstance(pdv, dict) or pdv.get("id") == 1:
            return
        novo_ativo = not (pdv.get("ativo", True) is not False)
        save_pdv({"id": pdv.get("id"), "ativo": novo_ativo})
        self._sync_app_pdv_refs()
        self.refresh_data()
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(f"PDV {'reativado' if novo_ativo else 'desativado'}!")

    def _confirm_delete_pdv(self, pdv: dict):
        if not isinstance(pdv, dict) or is_protected_pdv(pdv):
            return
        pid = pdv.get("id")
        nome = str(pdv.get("nome") or "PDV")

        def _do_del():
            if delete_pdv(pid):
                if self._selected_id == pid:
                    self._selected_id = None
                self._sync_app_pdv_refs()
                self.refresh_data()
                if self._app and hasattr(self._app, "show_toast"):
                    self._app.show_toast(f"PDV '{nome}' excluído!")

        from pages.insumos_cadastrados import show_confirm_dialog

        show_confirm_dialog(
            self,
            self,
            f"Deseja excluir o ponto de venda '{nome}'?",
            _do_del,
            title="Excluir PDV?",
            card_title=nome,
            card_badge=str(pdv.get("codigo") or "PDV"),
            card_meta_left=str(pdv.get("descricao") or "Ponto de Venda"),
            card_meta_right="Ação permanente",
            cancel_label="CANCELAR (ESC)",
            confirm_label="EXCLUIR",
        )

    # ── Alternância Lista <-> Formulário Completo ─────────────────────────────

    def is_form_open(self) -> bool:
        return bool(self._form_open)

    def is_editing_pdv(self) -> bool:
        return bool(self._form_open and self._form_view is not None and self._form_view._editing_pdv is not None)

    def open_pdv_form(self, pdv: dict | None = None):
        if self._admin is not None:
            self._admin.close_active_popups()
        self._form_open = True
        self._list_wrap.pack_forget()
        if self._form_view is None:
            self._form_view = _PdvFormView(self, list_view=self, admin_page=self._admin, app=self._app)
        self._form_view.pack(fill="both", expand=True)
        self._form_view.load_pdv(pdv)
        if self._admin is not None:
            self._admin._render_header()

    def close_form(self, refresh: bool = False):
        if self._form_view is not None:
            self._form_view.pack_forget()
        self._form_open = False
        self._list_wrap.pack(fill="both", expand=True, padx=12, pady=(8, 12))
        if refresh:
            self.refresh_data()
        if self._admin is not None:
            self._admin._render_header()

    def close_active_popups(self) -> bool:
        return False


class _PdvFormView(tk.Frame):
    """Página completa para Criar / Editar Nome e Dados do PDV."""

    def __init__(self, parent, list_view: PdvsAdminView, admin_page, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._list_view = list_view
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._editing_pdv: dict | None = None
        self._ativo_val: bool = True
        self._last_cv_w = 0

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

        wrap = tk.Frame(self._inner, bg=self._screen_bg)
        wrap.pack(fill="x", expand=True, padx=24, pady=(12, 22))

        # ── CARD 1: Dados do Ponto de Venda ───────────────────────────────────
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
            text="1. Identificação do PDV (Caixa)",
            font=_get_font(12, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            h1_l,
            text="Define o nome exibido na Abertura de Caixa, Configurações e Fechamento de Caixa",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 0))

        self._lbl_mode = _CrispText(
            h1, text="Novo cadastro", font=_get_font(9.2, "semibold"),
            fg="#64748B", bg="#FFFFFF",
        )
        self._lbl_mode.pack(side="right", anchor="n", pady=2)

        row1 = tk.Frame(b1, bg="#FFFFFF")
        row1.pack(fill="x", pady=(0, 14))
        row1.columnconfigure(0, weight=2, uniform="pf_r1")
        row1.columnconfigure(1, weight=1, uniform="pf_r1")

        c_nome = tk.Frame(row1, bg="#FFFFFF")
        c_nome.grid(row=0, column=0, sticky="ew", padx=(0, 14))
        _CrispText(c_nome, text="Nome do PDV *", font=_get_font(9.2, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 5))
        self._inp_nome = _RoundedEntry(c_nome, placeholder="Ex.: Caixa Principal 01", height=40, bg_outer="#FFFFFF")
        self._inp_nome.pack(fill="x")

        c_cod = tk.Frame(row1, bg="#FFFFFF")
        c_cod.grid(row=0, column=1, sticky="ew")
        _CrispText(c_cod, text="Código", font=_get_font(9.2, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 5))
        self._inp_cod = _RoundedEntry(c_cod, placeholder="Ex.: PDV-01", height=40, bg_outer="#FFFFFF")
        self._inp_cod.pack(fill="x")

        _CrispText(b1, text="Descrição / Localização (opcional)", font=_get_font(9.2, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 5))
        self._inp_desc = _RoundedEntry(b1, placeholder="Ex.: Balcão de entrada — Turno manhã e tarde", height=40, bg_outer="#FFFFFF")
        self._inp_desc.pack(fill="x")

        # ── CARD 2: Situação e Ações ──────────────────────────────────────────
        c2 = _FloatingCard(wrap, pad_x=8, pad_top=6, pad_bot=12, radius=13, alpha=20, screen_bg=self._screen_bg)
        c2.pack(fill="x")
        b2 = tk.Frame(c2.body, bg="#FFFFFF")
        b2.pack(fill="x", padx=24, pady=(18, 20))
        self._sync_c2 = _sync_floating_card_height(c2, b2)

        _CrispText(
            b2,
            text="2. Situação e Disponibilidade",
            font=_get_font(12, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            b2,
            text="Controle se este PDV aparece como opção disponível ao abrir o caixa",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 14))

        st_box = tk.Frame(b2, bg="#FAF8F4", highlightbackground="#E5E0D4", highlightthickness=1)
        st_box.pack(fill="x", pady=(0, 14))
        st_in = tk.Frame(st_box, bg="#FAF8F4")
        st_in.pack(fill="x", padx=16, pady=12)

        st_l = tk.Frame(st_in, bg="#FAF8F4")
        st_l.pack(side="left", fill="y")
        _CrispText(st_l, text="Situação do PDV", font=_get_font(9.8, "bold"), fg="#0B1B33", bg="#FAF8F4").pack(anchor="w")
        _CrispText(
            st_l,
            text="PDVs desativados ficam ocultos na tela de Abertura de Caixa",
            font=_get_font(8.8),
            fg="#64748B",
            bg="#FAF8F4",
        ).pack(anchor="w", pady=(2, 0))

        self._st_right = tk.Frame(st_in, bg="#FAF8F4")
        self._st_right.pack(side="right")

        self._btn_toggle_ativo = _PillButton(
            self._st_right,
            text="PDV Ativo",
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
            text="PDV principal sempre ativo",
            font=_get_font(9.0, "semibold"),
            fg="#475569",
            bg="#FAF8F4",
        )

        self._lbl_err = _CrispText(
            b2, text="", font=_get_font(9.2, "semibold"),
            fg="#DC2626", bg="#FFFFFF", anchor="w",
        )
        self._lbl_err.pack(fill="x", pady=(0, 8))

        foot = tk.Frame(b2, bg="#FFFFFF")
        foot.pack(fill="x", pady=(4, 2))

        self._btn_excluir = _PillButton(
            foot,
            text="Excluir PDV",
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
            text="Salvar PDV",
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

    def _on_cv_configure(self, event):
        if event.width > 120 and abs(event.width - self._last_cv_w) >= 2:
            self._last_cv_w = event.width
            self._cv.itemconfig(self._win_id, width=event.width)

    def _sync_ativo_btn(self):
        if self._ativo_val:
            self._btn_toggle_ativo.set_style(
                text="PDV Ativo", fg="#15803D", bg_hex="#DCFCE7", hover_hex="#BBF7D0", border_hex="#86EFAC",
            )
        else:
            self._btn_toggle_ativo.set_style(
                text="PDV Desativado", fg="#DC2626", bg_hex="#FEE2E2", hover_hex="#FECACA", border_hex="#FCA5A5",
            )

    def _toggle_ativo_state(self):
        self._ativo_val = not self._ativo_val
        self._sync_ativo_btn()

    def load_pdv(self, pdv: dict | None = None):
        self._editing_pdv = dict(pdv) if pdv else None
        is_edit = self._editing_pdv is not None
        self._lbl_err.configure(text="")

        if is_edit:
            cod = str(self._editing_pdv.get("codigo") or f"PDV-{int(self._editing_pdv.get('id') or 1):02d}")
            self._lbl_mode.configure(text=f"Editando {cod}")
            self._inp_nome.set(str(self._editing_pdv.get("nome") or ""))
            self._inp_cod.set(cod)
            self._inp_desc.set(str(self._editing_pdv.get("descricao") or ""))
            self._btn_salvar.set_style(text="Salvar Alterações")
        else:
            all_p = get_all_pdvs(force_reload=True)
            next_n = max([int(p.get("id") or 0) for p in all_p] or [0]) + 1
            self._lbl_mode.configure(text="Novo cadastro")
            self._inp_nome.set("")
            self._inp_cod.set(f"PDV-{next_n:02d}")
            self._inp_desc.set("")
            self._btn_salvar.set_style(text="Salvar PDV")

        self._ativo_val = True if not is_edit else (self._editing_pdv.get("ativo", True) is not False)
        self._btn_toggle_ativo.pack_forget()
        self._lbl_protected.pack_forget()
        if is_edit and self._editing_pdv.get("id") == 1:
            self._lbl_protected.pack(side="right")
        else:
            self._sync_ativo_btn()
            self._btn_toggle_ativo.pack(side="right")

        self._btn_excluir.pack_forget()
        if is_edit and not is_protected_pdv(self._editing_pdv):
            self._btn_excluir.pack(side="left")

        if hasattr(self, "_sync_c1"):
            self._sync_c1()
        if hasattr(self, "_sync_c2"):
            self._sync_c2()
        self._cv.yview_moveto(0.0)
        self.after(30, self._inp_nome.focus_input)

    def _on_save(self):
        is_edit = self._editing_pdv is not None
        nome = self._inp_nome.get().strip()
        cod = self._inp_cod.get().strip()
        desc = self._inp_desc.get().strip()

        if not nome:
            self._lbl_err.configure(text="Informe o nome do PDV.")
            self._inp_nome.focus_input()
            return

        for ex in get_all_pdvs(force_reload=True):
            if is_edit and ex.get("id") == self._editing_pdv.get("id"):
                continue
            if str(ex.get("nome") or "").strip().lower() == nome.lower():
                self._lbl_err.configure(text="Já existe outro PDV cadastrado com este nome.")
                self._inp_nome.focus_input()
                return

        payload = {
            "nome": nome,
            "codigo": cod,
            "descricao": desc,
            "ativo": True if (is_edit and self._editing_pdv.get("id") == 1) else bool(self._ativo_val),
        }
        if is_edit:
            payload["id"] = self._editing_pdv.get("id")

        saved = save_pdv(payload)
        self._list_view._selected_id = saved.get("id")
        self._list_view._sync_app_pdv_refs()
        self._list_view.close_form(refresh=True)
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast("PDV atualizado!" if is_edit else "PDV cadastrado!")

    def _on_delete(self):
        pdv = self._editing_pdv
        if not isinstance(pdv, dict) or is_protected_pdv(pdv):
            return
        pid = pdv.get("id")
        nome = str(pdv.get("nome") or "PDV")

        def _do_del():
            if delete_pdv(pid):
                if self._list_view._selected_id == pid:
                    self._list_view._selected_id = None
                self._list_view._sync_app_pdv_refs()
                self._list_view.close_form(refresh=True)
                if self._app and hasattr(self._app, "show_toast"):
                    self._app.show_toast(f"PDV '{nome}' excluído!")

        from pages.insumos_cadastrados import show_confirm_dialog

        show_confirm_dialog(
            self,
            self,
            f"Deseja excluir o ponto de venda '{nome}'?",
            _do_del,
            title="Excluir PDV?",
            card_title=nome,
            card_badge=str(pdv.get("codigo") or "PDV"),
            card_meta_left=str(pdv.get("descricao") or "Ponto de Venda"),
            card_meta_right="Ação permanente",
            cancel_label="CANCELAR (ESC)",
            confirm_label="EXCLUIR",
        )

    def close(self):
        self._list_view.close_form(refresh=False)
