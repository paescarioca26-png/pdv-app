"""
PDV - Ponto de Venda
Tela: Administração -> Histórico de Login (Auditoria de acessos, falhas e encerramentos)
Visual limpo com cards KPI flutuantes, filtros por status/usuário/período e tabela paginada.
"""

import csv
import datetime
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog
from PIL import ImageTk

from config import COLORS
from data.login_history_db import get_all_login_history
from data.vendedores_db import get_all_vendedores
from pages.area_admin import (
    _C,
    _CrispText,
    _FloatingCard,
    _PillButton,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _make_box_pil,
    _make_caret_icon,
    _make_search_icon,
)
from pages.cadastro_produtos import _RoundedSelect
from pages.resumo_clientes import _make_calendar_icon


_BRAND = COLORS.get("primary", "#0B1B33")
_BRAND_HOV = COLORS.get("primary_hover", "#162B4E")


class HistoricoLoginView(tk.Frame):
    """Subtela 'Histórico de Login' dentro de Área Administrativa -> Administração."""

    def __init__(self, parent, admin_page, app=None, initial_user: str = "Todos"):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._all_rows: list[dict] = []
        self._filtered: list[dict] = []

        self._search_term = ""
        self._status_filter = "Todos"  # Todos | Sucesso | Falha | Logout
        self._user_filter = initial_user or "Todos"
        self._period_filter = "Todo o histórico"  # Todo o histórico | Hoje | Últimos 7 dias | Mês atual
        self._page_idx = 0
        self._per_page = 9

        self._status_btns: dict[str, _PillButton] = {}
        self._box_cache: dict = {}
        self._btn_hits: list = []
        self._hover_btn_idx: int | None = None
        self._last_tbl_w = 0

        self._ico_search = _make_search_icon((15, 15), master=self)
        self._ico_cal = _make_calendar_icon((14, 14), color=(71, 85, 105, 255), master=self)
        self._ico_caret_l = _make_caret_icon("left", (6, 10), color=(51, 65, 85, 255), master=self)
        self._ico_caret_r = _make_caret_icon("right", (6, 10), color=(51, 65, 85, 255), master=self)

        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        wrap = tk.Frame(self, bg=self._screen_bg)
        wrap.pack(fill="both", expand=True, padx=10, pady=(6, 10))

        # ── 1. Linha de 4 Cards KPI Flutuantes ────────────────────────────────
        self._kpi_row = tk.Frame(wrap, bg=self._screen_bg)
        self._kpi_row.pack(side="top", fill="x", pady=(0, 6))
        self._kpi_row.columnconfigure((0, 1, 2, 3), weight=1, uniform="hlog_kpi")

        self._kpi_labels = []
        kpi_defs = (
            ("Total de Registros", _BRAND, "Eventos no filtro atual"),
            ("Logins com Sucesso", "#047857", "0% dos acessos"),
            ("Tentativas Falhas", "#DC2626", "Senhas inválidas / bloqueios"),
            ("Último Acesso", _BRAND, "Nenhum registro ainda"),
        )
        for col, (title, val_fg, sub_txt) in enumerate(kpi_defs):
            fc = _FloatingCard(
                self._kpi_row,
                pad_x=8,
                pad_top=8,
                pad_bot=10,
                radius=13,
                alpha=20,
                screen_bg=self._screen_bg,
            )
            fc.configure(height=124)
            fc.grid(row=0, column=col, sticky="ew")
            inner = tk.Frame(fc.body, bg="#FFFFFF")
            inner.pack(fill="both", expand=True, padx=15, pady=(10, 8))

            _CrispText(inner, text=title, font=_get_font(9.5, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w")
            lbl_v = _CrispText(inner, text="0", font=_get_font(19, "bold"), fg=val_fg, bg="#FFFFFF")
            lbl_v.pack(anchor="w", pady=(3, 2))
            lbl_s = _CrispText(inner, text=sub_txt, font=_get_font(8.8), fg="#64748B", bg="#FFFFFF")
            lbl_s.pack(anchor="w")
            self._kpi_labels.append((lbl_v, lbl_s))

        # ── 2. Card Principal da Tabela + Filtros ─────────────────────────────
        tbl_fc = _FloatingCard(
            wrap, pad_x=8, pad_top=6, pad_bot=12, radius=14, alpha=20, screen_bg=self._screen_bg,
        )
        tbl_fc.pack(side="top", fill="both", expand=True)
        body = tbl_fc.body

        # Barra de Filtros
        bar = tk.Frame(body, bg="#FFFFFF")
        bar.pack(side="top", fill="x", padx=16, pady=(12, 10))

        # Busca
        s_cv = tk.Canvas(bar, width=285, height=36, bg="#FFFFFF", bd=0, highlightthickness=0)
        s_cv.pack(side="left", padx=(0, 10))
        s_refs = {}

        def _draw_sb(w=285, focused=False):
            s_cv.delete("all")
            ck = (w, focused)
            if ck not in s_refs:
                s_refs[ck] = _make_box_img(
                    w, 36, 9, (250, 248, 244, 255),
                    _hex_to_rgba(_BRAND if focused else "#CBD5E1"),
                    1.4 if focused else 1.0, master=s_cv,
                )
            s_cv.create_image(0, 0, image=s_refs[ck], anchor="nw")
            s_cv.create_image(12, 18, image=self._ico_search, anchor="w")

        self._search_var = tk.StringVar()
        self._search_is_ph = True
        _PH = "Buscar usuário, perfil ou observação..."
        self._search_entry = tk.Entry(
            s_cv,
            textvariable=self._search_var,
            font=_get_font(9.5),
            fg="#64748B",
            bg="#FAF8F4",
            bd=0,
            highlightthickness=0,
            insertbackground=_BRAND,
        )
        self._search_var.set(_PH)
        self._search_entry.place(x=34, y=7, width=240, height=22)

        def _on_sin(_e=None):
            _draw_sb(focused=True)
            if self._search_is_ph:
                self._search_is_ph = False
                self._search_entry.configure(fg=_C["title_fg"])
                self._search_var.set("")

        def _on_sout(_e=None):
            _draw_sb(focused=False)
            if not self._search_var.get().strip():
                self._search_is_ph = True
                self._search_entry.configure(fg="#64748B")
                self._search_var.set(_PH)

        def _on_schange(*_):
            if self._search_is_ph:
                return
            self._search_term = self._search_var.get().strip().lower()
            self._page_idx = 0
            self._apply_filters()

        s_cv.bind("<Button-1>", lambda _e: self._search_entry.focus_set())
        self._search_entry.bind("<FocusIn>", _on_sin)
        self._search_entry.bind("<FocusOut>", _on_sout)
        self._search_var.trace_add("write", _on_schange)
        _draw_sb()

        # Pílulas de Status
        for st_lbl in ("Todos", "Sucesso", "Falha", "Logout"):
            pb = _PillButton(
                bar,
                text=st_lbl,
                font=_get_font(9.0, "semibold"),
                fg="#FFFFFF" if st_lbl == "Todos" else "#334155",
                bg_hex=_BRAND if st_lbl == "Todos" else "#F8FAFC",
                hover_hex=_BRAND_HOV if st_lbl == "Todos" else "#EEF2F6",
                parent_bg="#FFFFFF",
                border_hex=None if st_lbl == "Todos" else "#E2E8F0",
                radius=15,
                height=32,
                padx=12,
                command=lambda s=st_lbl: self._set_status_filter(s),
            )
            pb.pack(side="left", padx=(0, 6))
            self._status_btns[st_lbl] = pb

        # Seletor de Período à direita
        period_box = tk.Frame(bar, bg="#FFFFFF", width=175, height=36)
        period_box.pack(side="right")
        period_box.pack_propagate(False)
        self._sel_period = _RoundedSelect(
            period_box,
            options=[
                ("Todo o histórico", "Todo o histórico"),
                ("Hoje", "Hoje"),
                ("Últimos 7 dias", "Últimos 7 dias"),
                ("Mês atual", "Mês atual"),
            ],
            selected_key=self._period_filter,
            height=36,
            radius=9,
            bg_outer="#FFFFFF",
            on_change=self._on_period_change,
        )
        self._sel_period.pack(fill="both", expand=True)

        # Seletor de Usuário à direita do filtro
        user_box = tk.Frame(bar, bg="#FFFFFF", width=200, height=36)
        user_box.pack(side="right", padx=(0, 8))
        user_box.pack_propagate(False)
        self._sel_user = _RoundedSelect(
            user_box,
            options=self._get_user_filter_options(),
            selected_key=self._user_filter,
            height=36,
            radius=9,
            bg_outer="#FFFFFF",
            on_change=self._on_user_change,
        )
        self._sel_user.pack(fill="both", expand=True)

        tk.Frame(body, bg=_C["divider"], height=1).pack(side="top", fill="x")

        # ── Tabela em Canvas ──────────────────────────────────────────────────
        self._tbl_cv = tk.Canvas(body, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._tbl_cv.pack(side="top", fill="both", expand=True)
        self._tbl_cv.bind("<Configure>", lambda e: self._render_table(e.width))
        self._tbl_cv.bind("<Motion>", self._on_tbl_motion)
        self._tbl_cv.bind("<Leave>", self._on_tbl_leave)
        self._tbl_cv.bind("<Button-1>", self._on_tbl_click)

        # ── Rodapé de Paginação ───────────────────────────────────────────────
        tk.Frame(body, bg=_C["divider"], height=1).pack(side="top", fill="x")
        foot = tk.Frame(body, bg="#FFFFFF", height=44)
        foot.pack(side="bottom", fill="x", padx=16)
        foot.pack_propagate(False)

        self._lbl_pag_info = _CrispText(
            foot, text="Mostrando 0 de 0 registros", font=_get_font(9.0),
            fg=_C["muted"], bg="#FFFFFF", anchor="w",
        )
        self._lbl_pag_info.pack(side="left")

        pag_right = tk.Frame(foot, bg="#FFFFFF")
        pag_right.pack(side="right")

        self._btn_prev = _PillButton(
            pag_right,
            text="Anterior",
            font=_get_font(8.8, "semibold"),
            fg="#334155",
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=28,
            padx=10,
            command=self._prev_page,
        )
        self._btn_prev.pack(side="left", padx=(0, 6))

        self._lbl_pag_num = _CrispText(
            pag_right, text="Pág. 1 / 1", font=_get_font(9.0, "semibold"),
            fg=_C["title_fg"], bg="#FFFFFF",
        )
        self._lbl_pag_num.pack(side="left", padx=6)

        self._btn_next = _PillButton(
            pag_right,
            text="Próxima",
            font=_get_font(8.8, "semibold"),
            fg="#334155",
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=28,
            padx=10,
            command=self._next_page,
        )
        self._btn_next.pack(side="left", padx=(6, 0))

    def _get_user_filter_options(self) -> list[tuple[str, str]]:
        names = []
        seen = set()
        for u in get_all_vendedores() or []:
            nm = str(u.get("nome") or "").strip()
            if nm and nm.lower() not in seen:
                seen.add(nm.lower())
                names.append(nm)
        for ev in self._all_rows:
            nm = str(ev.get("usuario_nome") or "").strip()
            if nm and nm.lower() not in seen:
                seen.add(nm.lower())
                names.append(nm)
        opts = [("Todos", "Todos os usuários")]
        for nm in names:
            opts.append((nm, nm))
        return opts

    def set_user_filter(self, user_nome: str):
        self._user_filter = user_nome or "Todos"
        if hasattr(self, "_sel_user") and self._sel_user.winfo_exists():
            self._sel_user.set_options(self._get_user_filter_options(), selected_key=self._user_filter)
        self._page_idx = 0
        self._apply_filters()

    def _set_status_filter(self, status: str):
        self._status_filter = status
        for lbl, pb in self._status_btns.items():
            act = lbl == status
            pb.set_style(
                fg="#FFFFFF" if act else "#334155",
                bg_hex=_BRAND if act else "#F8FAFC",
                hover_hex=_BRAND_HOV if act else "#EEF2F6",
                border_hex=None if act else "#E2E8F0",
            )
        self._page_idx = 0
        self._apply_filters()

    def _on_user_change(self, key: str):
        self._user_filter = key or "Todos"
        self._page_idx = 0
        self._apply_filters()

    def _on_period_change(self, key: str):
        self._period_filter = key or "Todo o histórico"
        self._page_idx = 0
        self._apply_filters()

    def refresh_data(self):
        self._all_rows = get_all_login_history(force_reload=True)
        if hasattr(self, "_sel_user") and self._sel_user.winfo_exists():
            self._sel_user.set_options(self._get_user_filter_options(), selected_key=self._user_filter)
        self._apply_filters()

    def _apply_filters(self):
        today = datetime.date.today()
        p = self._period_filter
        dt_ini = None
        if p == "Hoje":
            dt_ini = today
        elif p == "Últimos 7 dias":
            dt_ini = today - datetime.timedelta(days=6)
        elif p == "Mês atual":
            dt_ini = today.replace(day=1)

        term = self._search_term
        st_f = self._status_filter
        u_f = self._user_filter.strip().lower() if self._user_filter and self._user_filter != "Todos" else ""

        out = []
        for r in self._all_rows:
            if st_f != "Todos" and r.get("status") != st_f:
                continue
            if u_f and str(r.get("usuario_nome") or "").strip().lower() != u_f:
                continue
            if dt_ini is not None:
                try:
                    rd = datetime.date.fromisoformat(str(r.get("iso_date") or ""))
                    if rd < dt_ini:
                        continue
                except Exception:
                    pass
            if term:
                hay = " ".join([
                    str(r.get("usuario_nome") or ""),
                    str(r.get("usuario_login") or ""),
                    str(r.get("perfil") or ""),
                    str(r.get("status") or ""),
                    str(r.get("origem") or ""),
                    str(r.get("maquina") or ""),
                    str(r.get("observacao") or ""),
                    str(r.get("data_hora") or ""),
                ]).lower()
                if term not in hay:
                    continue
            out.append(r)

        self._filtered = out
        total = len(out)
        max_page = max(0, (total - 1) // self._per_page) if total else 0
        if self._page_idx > max_page:
            self._page_idx = max_page

        self._update_kpis()
        self._update_pagination()
        self._render_table()

    def _update_kpis(self):
        rows = self._filtered
        total = len(rows)
        sucesso = sum(1 for r in rows if r.get("status") == "Sucesso")
        falha = sum(1 for r in rows if r.get("status") == "Falha")
        pct = int(round((sucesso / total) * 100)) if total else 0

        self._kpi_labels[0][0].configure(text=str(total))
        self._kpi_labels[0][1].configure(text=f"Filtro: {self._period_filter}")

        self._kpi_labels[1][0].configure(text=str(sucesso))
        self._kpi_labels[1][1].configure(text=f"{pct}% dos registros exibidos")

        self._kpi_labels[2][0].configure(text=str(falha), fg="#DC2626" if falha > 0 else _BRAND)
        self._kpi_labels[2][1].configure(text="Senhas incorretas ou bloqueios" if falha > 0 else "Nenhuma falha no período")

        if rows:
            last = rows[0]
            uname = str(last.get("usuario_nome") or "—")
            if len(uname) > 19:
                uname = uname[:18].rstrip() + "…"
            ufont = _get_font(15, "bold") if len(uname) > 13 else _get_font(18, "bold")
            self._kpi_labels[3][0].configure(text=uname, font=ufont)
            self._kpi_labels[3][1].configure(text=f"{last.get('data_hora', '—')} · {last.get('status', 'Sucesso')}")
        else:
            self._kpi_labels[3][0].configure(text="—", font=_get_font(19, "bold"))
            self._kpi_labels[3][1].configure(text="Sem acessos registrados")

    def _update_pagination(self):
        total = len(self._filtered)
        total_pages = max(1, (total + self._per_page - 1) // self._per_page)
        start = self._page_idx * self._per_page + 1 if total else 0
        end = min(total, (self._page_idx + 1) * self._per_page)
        self._lbl_pag_info.configure(text=f"Mostrando {start}–{end} de {total} registro(s)")
        self._lbl_pag_num.configure(text=f"Pág. {self._page_idx + 1} / {total_pages}")

    def _prev_page(self):
        if self._page_idx > 0:
            self._page_idx -= 1
            self._update_pagination()
            self._render_table()

    def _next_page(self):
        total = len(self._filtered)
        max_page = max(0, (total - 1) // self._per_page) if total else 0
        if self._page_idx < max_page:
            self._page_idx += 1
            self._update_pagination()
            self._render_table()

    def _get_badge_img(self, w: int, h: int, bg_hex: str):
        key = (w, h, bg_hex)
        if key not in self._box_cache:
            if len(self._box_cache) > 32:
                self._box_cache.clear()
            self._box_cache[key] = ImageTk.PhotoImage(
                _make_box_pil(w, h, 10, _hex_to_rgba(bg_hex)),
                master=self._tbl_cv,
            )
        return self._box_cache[key]

    def _get_action_btn_img(self, w: int, h: int, hovered: bool):
        bg_hex = "#EAEFF8" if hovered else "#FFFFFF"
        bd_hex = _BRAND if hovered else "#CBD5E1"
        key = ("act_btn", w, h, hovered)
        if key not in self._box_cache:
            if len(self._box_cache) > 48:
                self._box_cache.clear()
            self._box_cache[key] = ImageTk.PhotoImage(
                _make_box_pil(w, h, 8, _hex_to_rgba(bg_hex), _hex_to_rgba(bd_hex), border_px=1.1),
                master=self._tbl_cv,
            )
        return self._box_cache[key]

    def _render_table(self, width: int | None = None):
        c = self._tbl_cv
        w = int(width or c.winfo_width() or 1100)
        if w < 200:
            w = 1100
        self._last_tbl_w = w
        self._btn_hits = []
        c.delete("all")

        # Cabeçalho da tabela
        HDR_H = 38
        c.create_rectangle(0, 0, w, HDR_H, fill="#FAF8F4", outline="")
        c.create_line(0, HDR_H, w, HDR_H, fill="#E2E8F0", width=1)

        cols = [
            ("DATA / HORA", 0.00, 0.14),
            ("USUÁRIO",     0.14, 0.17),
            ("PERFIL",      0.31, 0.11),
            ("DISPOSITIVO", 0.42, 0.13),
            ("ORIGEM",      0.55, 0.10),
            ("STATUS",      0.65, 0.09),
            ("OBSERVAÇÃO",  0.74, 0.15),
            ("VERIFICAÇÃO", 0.89, 0.11),
        ]
        f_hdr = _get_font(8.5, "bold")
        for title, rx0, _rw in cols:
            c.create_text(int(rx0 * w) + 14, HDR_H // 2, text=title, font=f_hdr, fill="#64748B", anchor="w")

        start = self._page_idx * self._per_page
        page_rows = self._filtered[start:start + self._per_page]
        if not page_rows:
            c.create_text(
                w / 2.0, 140,
                text="Nenhum registro de login encontrado para os filtros aplicados.",
                font=_get_font(10.5),
                fill="#64748B",
                anchor="center",
            )
            return

        ROW_H = 44
        f_val = _get_font(9.8)
        f_bold = _get_font(9.8, "semibold")
        f_badge = _get_font(8.3, "bold")
        f_btn = _get_font(8.8, "semibold")

        for idx, r in enumerate(page_rows):
            y0 = HDR_H + 1 + idx * ROW_H
            cy = y0 + ROW_H // 2
            rbg = "#FFFFFF" if idx % 2 == 0 else "#FCFBF8"
            c.create_rectangle(0, y0, w, y0 + ROW_H, fill=rbg, outline="")
            c.create_line(0, y0 + ROW_H - 1, w, y0 + ROW_H - 1, fill="#F1F5F9", width=1)

            c.create_text(int(cols[0][1] * w) + 14, cy, text=r.get("data_hora", "—"), font=f_val, fill="#334155", anchor="w")

            u_txt = str(r.get("usuario_nome") or "—")
            c.create_text(int(cols[1][1] * w) + 14, cy, text=u_txt, font=f_bold, fill="#0F172A", anchor="w")

            c.create_text(int(cols[2][1] * w) + 14, cy, text=r.get("perfil", "Operador"), font=f_val, fill="#475569", anchor="w")
            maq_txt = str(r.get("maquina") or "—")
            if len(maq_txt) > 16:
                maq_txt = maq_txt[:15].rstrip() + "…"
            c.create_text(int(cols[3][1] * w) + 14, cy, text=maq_txt, font=f_val, fill="#334155", anchor="w")
            c.create_text(int(cols[4][1] * w) + 14, cy, text=r.get("origem", "Tela de Login"), font=f_val, fill="#475569", anchor="w")

            st = str(r.get("status") or "Sucesso")
            if st == "Sucesso":
                sbg, sfg = "#DCFCE7", "#166534"
            elif st == "Falha":
                sbg, sfg = "#FEE2E2", "#DC2626"
            else:
                sbg, sfg = "#E2E8F0", "#334155"
            bx = int(cols[5][1] * w) + 14
            bw = 74
            bh = 24
            bimg = self._get_badge_img(bw, bh, sbg)
            c.create_image(bx, cy, image=bimg, anchor="w")
            c.create_text(bx + bw / 2.0, cy - 0.5, text=st, font=f_badge, fill=sfg, anchor="center")

            obs = str(r.get("observacao") or r.get("maquina") or "—")
            max_obs_w = max(70, int(cols[6][2] * w) - 24)
            try:
                fobj = tkfont.Font(font=f_val, root=c)
                if fobj.measure(obs) > max_obs_w:
                    while len(obs) > 8 and fobj.measure(obs + "…") > max_obs_w:
                        obs = obs[:-1]
                    obs = obs.rstrip() + "…"
            except Exception:
                pass
            c.create_text(int(cols[6][1] * w) + 14, cy, text=obs, font=f_val, fill="#64748B", anchor="w")

            # Botão "Verificar"
            ab_w, ab_h = 88, 28
            ax1 = int(cols[7][1] * w) + 14
            ay1 = cy - ab_h // 2
            ax2, ay2 = ax1 + ab_w, ay1 + ab_h
            is_hov = (self._hover_btn_idx == idx)
            a_img = self._get_action_btn_img(ab_w, ab_h, is_hov)
            c.create_image(ax1, ay1, image=a_img, anchor="nw")
            c.create_text(ax1 + ab_w / 2.0, cy - 0.5, text="Verificar", font=f_btn, fill=_BRAND, anchor="center")
            self._btn_hits.append((idx, ax1, ay1, ax2, ay2, r))

    def _on_tbl_motion(self, event):
        hov = None
        for idx, x1, y1, x2, y2, _r in self._btn_hits:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                hov = idx
                break
        if hov != self._hover_btn_idx:
            self._hover_btn_idx = hov
            self._tbl_cv.configure(cursor="hand2" if hov is not None else "")
            self._render_table(self._last_tbl_w)

    def _on_tbl_leave(self, _=None):
        if self._hover_btn_idx is not None:
            self._hover_btn_idx = None
            self._tbl_cv.configure(cursor="")
            self._render_table(self._last_tbl_w)

    def _on_tbl_click(self, event):
        for _idx, x1, y1, x2, y2, row in self._btn_hits:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                self.open_verificacao_row(row)
                return

    def open_verificacao_row(self, row: dict):
        if self._admin and hasattr(self._admin, "open_verificacao_caixa"):
            self._admin.open_verificacao_caixa(row)

    def close_active_popups(self) -> bool:
        closed = False
        for sel_attr in ("_sel_user", "_sel_period"):
            sel = getattr(self, sel_attr, None)
            if sel is not None:
                try:
                    if getattr(sel, "_open", False):
                        sel.close_popup()
                        closed = True
                except Exception:
                    pass
        return closed

    def export_csv(self):
        rows = list(self._filtered or [])
        if not rows:
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Nenhum registro para exportar.")
            return
        fp = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Exportar Histórico de Login",
            defaultextension=".csv",
            initialfile=f"historico_login_{datetime.date.today().strftime('%Y%m%d')}.csv",
            filetypes=[("Arquivo CSV", "*.csv")],
        )
        if not fp:
            return
        try:
            with open(fp, "w", newline="", encoding="utf-8-sig") as f:
                wr = csv.writer(f, delimiter=";")
                wr.writerow(["ID", "Data/Hora", "Usuário", "Login", "Perfil", "Origem", "Status", "Máquina", "Observação"])
                for r in rows:
                    wr.writerow([
                        r.get("id", ""),
                        r.get("data_hora", ""),
                        r.get("usuario_nome", ""),
                        r.get("usuario_login", ""),
                        r.get("perfil", ""),
                        r.get("origem", ""),
                        r.get("status", ""),
                        r.get("maquina", ""),
                        r.get("observacao", ""),
                    ])
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Histórico de login exportado!")
        except Exception:
            pass
