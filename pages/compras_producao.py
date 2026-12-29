"""
PDV - Ponto de Venda
Tela: Compras da Produção (KPIs, Histórico de Compras, Insumos Cadastrados e Nova Compra)
Visual limpo com cards brancos flutuantes sem bordas, sombras transparentes 4x BOX e texto ClearType.
"""

import calendar
import datetime
import tkinter as tk
import tkinter.font as tkfont
import unicodedata

from config import COLORS
from components.ui_primitives import create_modal_scrim, scroll_canvas_wheel
from data.compras_db import (
    delete_compra,
    get_all_compras,
    get_next_compra_codigo,
    save_compra,
)
from data.produtos_db import (
    delete_insumo,
    get_all_insumos,
    save_insumo,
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
    _make_caret_icon,
    _set_win32_owner,
)
from pages.cadastro_produtos import (
    _LayeredPopupShadow,
    _RoundedEntry,
    _RoundedSelect,
    _clip_popup_rounded,
    _format_qty_num,
    _parse_num_br,
)
from pages.historico_cliente import _parse_date_br
from pages.resumo_clientes import _format_brl, _make_calendar_icon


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


def _format_itens_resumo(itens: list[dict]) -> str:
    parts = []
    for it in (itens or []):
        nome = str(it.get("nome") or "").strip()
        if not nome:
            continue
        qtd = _format_qty_num(float(it.get("quantidade") or 0.0))
        un = str(it.get("unidade") or "un").strip()
        parts.append(f"{nome} ({qtd}{un})")
    return " • ".join(parts) if parts else "—"


class ComprasProducaoView(tk.Frame):
    """Subtela 'Compras da Produção' dentro da Área Administrativa."""

    def __init__(self, parent, admin_page, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._all_compras: list[dict] = []
        self._filtered: list[dict] = []
        self._search_term: str = ""
        self._dt_ini: datetime.date | None = None
        self._dt_fim: datetime.date | None = None
        self._period_label: str = "Período"

        self._hover_row: int | None = None
        self._hover_btn: int | None = None
        self._box_cache: dict = {}
        self._row_hits: list = []
        self._last_cv_w = 0

        self._period_pop = None
        self._period_bind_id = None
        self._action_pop = None
        self._action_bind_id = None

        self._ico_caret_down = _make_caret_icon("down", (10, 6), color=(71, 85, 105, 255), master=self)
        self._ico_caret_act = _make_caret_icon("down", (10, 6), color=_hex_to_rgba(_EMERALD_ACCENT), master=self)

        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        wrap = tk.Frame(self, bg=self._screen_bg)
        wrap.pack(fill="both", expand=True, padx=12, pady=(8, 12))

        # ── 1. Linha dos 3 Cards KPI Flutuantes ───────────────────────────────
        kpi_row = tk.Frame(wrap, bg=self._screen_bg)
        kpi_row.pack(side="top", fill="x", pady=(0, 8))
        kpi_row.columnconfigure((0, 1, 2), weight=1, uniform="cmp_kpi")

        self._kpi_widgets = []
        kpi_defs = (
            ("Total em Compras", "R$ 0,00", "0 compras • 0 itens"),
            ("Crédito", "R$ 0,00", "0 compras no crédito"),
            ("Dinheiro", "R$ 0,00", "0 compras em dinheiro"),
        )
        for col, (title, init_val, init_sub) in enumerate(kpi_defs):
            card = _FloatingCard(
                kpi_row,
                pad_x=8,
                pad_top=6,
                pad_bot=10,
                radius=13,
                alpha=20,
                screen_bg=self._screen_bg,
            )
            card.configure(height=118)
            card.grid(row=0, column=col, sticky="ew")

            inner = tk.Frame(card.body, bg="#FFFFFF")
            inner.pack(fill="both", expand=True, padx=18, pady=(10, 8))

            _CrispText(inner, text=title, font=_get_font(9.2), fg="#64748B", bg="#FFFFFF").pack(anchor="w")
            lbl_val = _CrispText(inner, text=init_val, font=_get_font(18, "bold"), fg="#0B1B33", bg="#FFFFFF")
            lbl_val.pack(anchor="w", pady=(3, 2))
            lbl_sub = _CrispText(inner, text=init_sub, font=_get_font(8.8), fg="#64748B", bg="#FFFFFF")
            lbl_sub.pack(anchor="w")
            self._kpi_widgets.append((lbl_val, lbl_sub))

        # ── 2. Card Principal: Histórico de Compras ───────────────────────────
        tbl_shell = _FloatingCard(
            wrap,
            pad_x=8,
            pad_top=6,
            pad_bot=14,
            radius=13,
            alpha=20,
            screen_bg=self._screen_bg,
        )
        tbl_shell.pack(side="top", fill="both", expand=True)
        self._card = tbl_shell.body

        # Toolbar superior
        toolbar = tk.Frame(self._card, bg="#FFFFFF", height=54)
        toolbar.pack(side="top", fill="x", padx=18)
        toolbar.pack_propagate(False)

        left_tb = tk.Frame(toolbar, bg="#FFFFFF")
        left_tb.pack(side="left", fill="y")
        _CrispText(
            left_tb,
            text="Histórico de Compras",
            font=_get_font(12, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(side="left", pady=14)

        self._pill_count_cv = tk.Canvas(left_tb, width=78, height=24, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._pill_count_cv.pack(side="left", padx=(10, 0), pady=15)

        # Controles à direita: [Período v] [Buscar código, fornecedor ou pagamento]
        right_tb = tk.Frame(toolbar, bg="#FFFFFF")
        right_tb.pack(side="right", fill="y")

        search_wrap = tk.Frame(right_tb, bg="#FFFFFF", width=292, height=34)
        search_wrap.pack(side="right", pady=10)
        search_wrap.pack_propagate(False)
        self._inp_search = _RoundedEntry(
            search_wrap,
            placeholder="Buscar código, fornecedor ou pagamento",
            height=34,
            radius=8,
            on_change=lambda txt: self._on_search_change(txt),
        )
        self._inp_search.pack(fill="both", expand=True)

        self._btn_periodo = _PillButton(
            right_tb,
            text="Período  ▾",
            font=_get_font(9.2, "semibold"),
            fg="#334155",
            bg_hex="#FFFFFF",
            hover_hex="#F8FAFC",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=34,
            padx=14,
            command=self._toggle_period_popover,
        )
        self._btn_periodo.pack(side="right", padx=(0, 8), pady=10)

        tk.Frame(self._card, bg="#E2E8F0", height=1).pack(side="top", fill="x")

        # Cabeçalho fixo das colunas
        self._tbl_hdr_cv = tk.Canvas(self._card, height=38, bg="#FFFFFF", bd=0, highlightthickness=0)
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

        self._tbl_cv.bind("<Configure>", self._on_tbl_configure)
        self._tbl_cv.bind("<Motion>", self._on_tbl_motion)
        self._tbl_cv.bind("<Leave>", self._on_tbl_leave)
        self._tbl_cv.bind("<Button-1>", self._on_tbl_click)
        self._tbl_cv.bind("<Double-Button-1>", self._on_tbl_double_click)
        self._tbl_cv.bind("<MouseWheel>", self._on_mousewheel)
        self._sb.bind("<MouseWheel>", self._on_mousewheel)
        self.bind("<Destroy>", lambda _e: self.close_active_popups())

    def _get_box(self, key, w: int, h: int, r: int, bg_hex: str, border_hex: str | None = None, bpx: float = 1.0):
        img = self._box_cache.get(key)
        if img is None:
            b_rgba = _hex_to_rgba(border_hex) if border_hex else None
            img = _make_box_img(w, h, r, _hex_to_rgba(bg_hex), b_rgba, bpx, master=self)
            self._box_cache[key] = img
        return img

    def _update_count_pill(self, count: int):
        txt = f"{count} registro" if count == 1 else f"{count} registros"
        pw = max(68, len(txt) * 7 + 18)
        cv = self._pill_count_cv
        cv.configure(width=pw, height=24)
        cv.delete("all")
        img = self._get_box(("cnt_pill", pw), pw, 24, 12, "#F1F5F9", None, 0)
        cv.create_image(0, 0, image=img, anchor="nw")
        cv.create_text(pw / 2.0, 11.5, text=txt, font=_get_font(8.8, "semibold"), fill="#475569", anchor="center")

    def refresh_data(self):
        compras = get_all_compras(force_reload=True)

        def _sort_key(c):
            dt = _parse_date_br(c.get("data", "")) or datetime.date(1900, 1, 1)
            try:
                cid = int(c.get("id") or 0)
            except Exception:
                cid = 0
            return (dt, cid)

        compras.sort(key=_sort_key, reverse=True)
        self._all_compras = compras
        self._apply_filter()

    def _on_search_change(self, txt: str):
        clean = str(txt or "").strip()
        if clean == self._search_term:
            return
        self._search_term = clean
        self._apply_filter()

    def _apply_filter(self):
        q = _norm_text(self._search_term)
        out = []
        for c in self._all_compras:
            if self._dt_ini or self._dt_fim:
                dt = _parse_date_br(c.get("data", ""))
                if dt is None:
                    continue
                if self._dt_ini and dt < self._dt_ini:
                    continue
                if self._dt_fim and dt > self._dt_fim:
                    continue
            if q:
                itens_txt = _format_itens_resumo(c.get("itens") or [])
                hay = _norm_text(
                    f"{c.get('data', '')} {c.get('codigo', '')} {c.get('fornecedor', '')} {c.get('pagamento', '')} {itens_txt}"
                )
                if q not in hay:
                    continue
            out.append(c)

        self._filtered = out
        self._update_count_pill(len(out))
        self._update_kpis(out)
        self._hover_row = None
        self._hover_btn = None
        self._draw_rows()
        self._tbl_cv.yview_moveto(0.0)

    def _update_kpis(self, rows: list[dict]):
        tot_val = sum(float(r.get("total") or 0.0) for r in rows)
        tot_itens = sum(len(r.get("itens") or []) for r in rows)

        cred_rows = [r for r in rows if "cred" in _norm_text(r.get("pagamento", ""))]
        din_rows = [r for r in rows if "dinh" in _norm_text(r.get("pagamento", ""))]

        tot_cred = sum(float(r.get("total") or 0.0) for r in cred_rows)
        tot_din = sum(float(r.get("total") or 0.0) for r in din_rows)

        c_lbl = "1 compra" if len(rows) == 1 else f"{len(rows)} compras"
        i_lbl = "1 item" if tot_itens == 1 else f"{tot_itens} itens"
        self._kpi_widgets[0][0].set_style(text=_format_brl(tot_val))
        self._kpi_widgets[0][1].set_style(text=f"{c_lbl} • {i_lbl}")

        cc_lbl = "1 compra no crédito" if len(cred_rows) == 1 else f"{len(cred_rows)} compras no crédito"
        self._kpi_widgets[1][0].set_style(text=_format_brl(tot_cred))
        self._kpi_widgets[1][1].set_style(text=cc_lbl)

        dc_lbl = "1 compra em dinheiro" if len(din_rows) == 1 else f"{len(din_rows)} compras em dinheiro"
        self._kpi_widgets[2][0].set_style(text=_format_brl(tot_din))
        self._kpi_widgets[2][1].set_style(text=dc_lbl)

    def _col_positions(self, cw: int):
        x_dat = 16
        x_cod = int(cw * 0.095)
        x_frn = int(cw * 0.175)
        x_pag = int(cw * 0.345)
        x_ins = int(cw * 0.435)
        x_tot = int(cw * 0.875)
        x_act = cw - 16
        return x_dat, x_cod, x_frn, x_pag, x_ins, x_tot, x_act

    def _draw_header_row(self):
        cv = self._tbl_hdr_cv
        cv.delete("all")
        cw = int(cv.winfo_width() or 1100)
        if cw < 240:
            cw = 1100
        x_dat, x_cod, x_frn, x_pag, x_ins, x_tot, x_act = self._col_positions(cw)
        cy = 19
        f_hdr = _get_font(9.2, "semibold")
        cv.create_text(x_dat, cy, text="Data", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_cod, cy, text="Código", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_frn, cy, text="Fornecedor", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_pag, cy, text="Pagamento", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_ins, cy, text="Insumos Comprados", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_tot, cy, text="Total", font=f_hdr, fill="#64748B", anchor="e")
        cv.create_text(x_act - 4, cy, text="Ação", font=f_hdr, fill="#64748B", anchor="e")

    def _draw_rows(self):
        cv = self._tbl_cv
        cv.delete("all")
        self._row_hits = []

        cw = int(cv.winfo_width() or 1100)
        if cw < 240:
            cw = 1100
        ch_vis = int(cv.winfo_height() or 360)

        if not self._filtered:
            cv.configure(scrollregion=(0, 0, cw, max(220, ch_vis)))
            cv.create_text(
                cw // 2, 110,
                text="Nenhuma compra registrada.",
                font=_get_font(10.5), fill="#64748B", anchor="center",
            )
            return

        x_dat, x_cod, x_frn, x_pag, x_ins, x_tot, x_act = self._col_positions(cw)
        row_h = 54
        f_dat = _get_font(9.5)
        f_cod = _get_font(9.5)
        f_frn = _get_font(9.8, "bold")
        f_pag = _get_font(9.5, "semibold")
        f_ins = _get_font(9.5)
        f_tot = _get_font(9.8, "bold")
        f_act = _get_font(10, "bold")

        btn_w, btn_h = 34, 28
        bx1 = x_act - btn_w
        bx2 = x_act
        ins_max_chars = max(24, int((x_tot - 78 - x_ins) / 6.5))

        for idx, comp in enumerate(self._filtered):
            y1 = idx * row_h
            y2 = y1 + row_h
            cy = (y1 + y2) // 2

            if self._hover_row == idx:
                cv.create_rectangle(4, y1 + 1, cw - 4, y2 - 1, fill="#F8FAFC", outline="")

            dat_str = str(comp.get("data") or "")
            cod_str = str(comp.get("codigo") or f"CMP-{int(comp.get('id') or 0):03d}")
            frn_str = str(comp.get("fornecedor") or "")
            pag_str = str(comp.get("pagamento") or "Dinheiro")
            ins_str = _format_itens_resumo(comp.get("itens") or [])
            if len(ins_str) > ins_max_chars:
                ins_str = ins_str[:ins_max_chars - 1].rstrip() + "…"
            tot_str = _format_brl(comp.get("total") or 0.0)

            pag_fg = "#1D4ED8" if "cred" in _norm_text(pag_str) else "#047857"

            cv.create_text(x_dat, cy, text=dat_str, font=f_dat, fill="#334155", anchor="w")
            cv.create_text(x_cod, cy, text=cod_str, font=f_cod, fill="#475569", anchor="w")
            cv.create_text(x_frn, cy, text=frn_str, font=f_frn, fill="#0B1B33", anchor="w")
            cv.create_text(x_pag, cy, text=pag_str, font=f_pag, fill=pag_fg, anchor="w")
            cv.create_text(x_ins, cy, text=ins_str, font=f_ins, fill="#475569", anchor="w")
            cv.create_text(x_tot, cy, text=tot_str, font=f_tot, fill="#0B1B33", anchor="e")

            hov_b = (self._hover_btn == idx)
            b_bg = "#F1F5F9" if hov_b else "#FFFFFF"
            b_bd = "#94A3B8" if hov_b else "#CBD5E1"
            b_img = self._get_box(("btn_dots", btn_w, btn_h, b_bg, b_bd), btn_w, btn_h, 7, b_bg, b_bd, 1.1)
            by1 = cy - btn_h // 2
            by2 = by1 + btn_h
            cv.create_image(bx1, cy, image=b_img, anchor="w")
            cv.create_text((bx1 + bx2) / 2.0, cy - 1.0, text="•••", font=f_act, fill="#334155", anchor="center")

            self._row_hits.append((idx, y1, y2, bx1, by1, bx2, by2, comp))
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
        for idx, y1, y2, bx1, by1, bx2, by2, comp in self._row_hits:
            if y1 <= cy <= y2:
                is_btn = (bx1 <= cx <= bx2 and by1 <= cy <= by2)
                return idx, is_btn, comp
        return None, False, None

    def _on_tbl_motion(self, event):
        idx, is_btn, _ = self._hit_at(event)
        self._tbl_cv.configure(cursor="hand2" if is_btn else "")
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
        idx, is_btn, comp = self._hit_at(event)
        if is_btn and comp is not None:
            self._open_action_popover(idx, comp)
            return "break"

    def _on_tbl_double_click(self, event):
        _idx, is_btn, comp = self._hit_at(event)
        if is_btn:
            return "break"
        if comp is not None:
            self.open_detalhes_modal(comp)

    def _on_mousewheel(self, event):
        try:
            lo, hi = self._tbl_cv.yview()
            if lo <= 0.0 and hi >= 1.0:
                return
            self._tbl_cv.yview_scroll(-1 * (event.delta // 120), "units")
        except Exception:
            pass

    # ── Popovers Flutuantes (Período + Ação '•••') ────────────────────────────

    def has_active_popups(self) -> bool:
        for attr in ("_period_pop", "_action_pop"):
            w = getattr(self, attr, None)
            try:
                if w is not None and w.winfo_exists():
                    return True
            except Exception:
                pass
        return False

    def close_active_popups(self) -> bool:
        closed = False
        for pop_attr, bind_attr in (("_period_pop", "_period_bind_id"), ("_action_pop", "_action_bind_id")):
            bid = getattr(self, bind_attr, None)
            setattr(self, bind_attr, None)
            if bid is not None:
                try:
                    self.winfo_toplevel().unbind("<Button-1>", bid)
                except Exception:
                    pass
            pop = getattr(self, pop_attr, None)
            setattr(self, pop_attr, None)
            if pop is not None:
                sh = getattr(pop, "_layered_shadow", None)
                if sh is not None:
                    sh.destroy()
                try:
                    if pop.winfo_exists():
                        pop.destroy()
                        closed = True
                except Exception:
                    pass
        return closed

    def _sync_period_btn_style(self):
        active = bool(self._dt_ini or self._dt_fim)
        if active:
            if self._dt_ini and self._dt_fim:
                lbl = f"{self._dt_ini.strftime('%d/%m')} - {self._dt_fim.strftime('%d/%m')}  ▾"
            elif self._dt_ini:
                lbl = f"Desde {self._dt_ini.strftime('%d/%m')}  ▾"
            else:
                lbl = f"Até {self._dt_fim.strftime('%d/%m')}  ▾"
            self._btn_periodo.set_style(text=lbl, fg=_EMERALD_ACCENT, border_hex=_EMERALD_ACCENT)
        else:
            self._btn_periodo.set_style(text="Período  ▾", fg="#334155", border_hex="#CBD5E1")

    def _toggle_period_popover(self):
        if self._period_pop is not None and self._period_pop.winfo_exists():
            self.close_active_popups()
            return
        self.close_active_popups()
        self.update_idletasks()

        box_w, box_h = 310, 224
        top_win = self.winfo_toplevel()
        pop = tk.Toplevel(self)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.configure(bg="#FFFFFF")
        _set_win32_owner(pop, top_win)
        self._period_pop = pop

        sh_mgr = _LayeredPopupShadow(pop, top_win)
        pop._layered_shadow = sh_mgr

        bg_img = _make_box_img(
            box_w, box_h, radius=10, fill_rgba=(255, 255, 255, 255),
            border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.15, master=pop,
        )
        pop._bg_ref = bg_img

        ax = max(12, self._btn_periodo.winfo_rootx() + self._btn_periodo.winfo_width() - box_w)
        ay = self._btn_periodo.winfo_rooty() + self._btn_periodo.winfo_height() + 4
        if ay + box_h > self.winfo_screenheight() - 16:
            ay = max(12, self._btn_periodo.winfo_rooty() - box_h - 4)

        cv_wrap = tk.Canvas(pop, width=box_w, height=box_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        cv_wrap.pack(fill="both", expand=True)
        cv_wrap.create_image(0, 0, image=bg_img, anchor="nw")

        inner = tk.Frame(cv_wrap, bg="#FFFFFF")
        cv_wrap.create_window((2, 4), window=inner, width=box_w - 4, height=box_h - 8, anchor="nw")

        _CrispText(inner, text="Filtrar por Período", font=_get_font(9.8, "bold"), fg="#0B1B33", bg="#FFFFFF").pack(
            anchor="w", padx=14, pady=(10, 8)
        )

        # Atalhos rápidos
        presets = tk.Frame(inner, bg="#FFFFFF")
        presets.pack(fill="x", padx=14, pady=(0, 10))
        today = datetime.date.today()

        def _set_dates(d1, d2):
            e_ini.set(d1.strftime("%d/%m/%Y") if d1 else "")
            e_fim.set(d2.strftime("%d/%m/%Y") if d2 else "")

        for txt, d1, d2 in (
            ("Hoje", today, today),
            ("7 dias", today - datetime.timedelta(days=6), today),
            ("Este mês", today.replace(day=1), today),
        ):
            _PillButton(
                presets, text=txt, font=_get_font(8.5, "semibold"),
                fg="#334155", bg_hex="#F8FAFC", hover_hex="#EEF2F6",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=7, height=26, padx=10,
                command=lambda a=d1, b=d2: _set_dates(a, b),
            ).pack(side="left", padx=(0, 6))

        dates_row = tk.Frame(inner, bg="#FFFFFF")
        dates_row.pack(fill="x", padx=14, pady=(0, 14))
        dates_row.columnconfigure((0, 1), weight=1, uniform="p_dates")

        c0 = tk.Frame(dates_row, bg="#FFFFFF")
        c0.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        _CrispText(c0, text="Data Inicial", font=_get_font(8.5), fg="#64748B", bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        e_ini = _RoundedEntry(
            c0, placeholder="dd/mm/aaaa",
            initial=self._dt_ini.strftime("%d/%m/%Y") if self._dt_ini else "",
            height=34, radius=7,
        )
        e_ini.pack(fill="x")

        c1 = tk.Frame(dates_row, bg="#FFFFFF")
        c1.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        _CrispText(c1, text="Data Final", font=_get_font(8.5), fg="#64748B", bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        e_fim = _RoundedEntry(
            c1, placeholder="dd/mm/aaaa",
            initial=self._dt_fim.strftime("%d/%m/%Y") if self._dt_fim else "",
            height=34, radius=7,
        )
        e_fim.pack(fill="x")

        btns = tk.Frame(inner, bg="#FFFFFF")
        btns.pack(fill="x", padx=14)

        def _clear():
            self._dt_ini = None
            self._dt_fim = None
            self.close_active_popups()
            self._sync_period_btn_style()
            self._apply_filter()

        def _apply():
            s1, s2 = e_ini.get().strip(), e_fim.get().strip()
            d1 = _parse_date_br(s1) if s1 else None
            d2 = _parse_date_br(s2) if s2 else None
            if (s1 and d1 is None) or (s2 and d2 is None):
                from pages.insumos_cadastrados import show_app_toast
                show_app_toast(self._app, self, "Informe datas válidas no formato dd/mm/aaaa.", above_win=pop)
                return
            if d1 and d2 and d1 > d2:
                d1, d2 = d2, d1
            self._dt_ini, self._dt_fim = d1, d2
            self.close_active_popups()
            self._sync_period_btn_style()
            self._apply_filter()

        _PillButton(
            btns, text="Aplicar", font=_get_font(9, "bold"),
            fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
            parent_bg="#FFFFFF", radius=7, height=32, padx=14, command=_apply,
        ).pack(side="right")
        _PillButton(
            btns, text="Limpar", font=_get_font(9, "semibold"),
            fg="#475569", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
            parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=7, height=32, padx=12, command=_clear,
        ).pack(side="right", padx=(0, 8))

        def _outside(ev):
            if self._period_pop is None or not pop.winfo_exists():
                return
            try:
                in_pop = (pop.winfo_rootx() <= ev.x_root <= pop.winfo_rootx() + pop.winfo_width()
                          and pop.winfo_rooty() <= ev.y_root <= pop.winfo_rooty() + pop.winfo_height())
                in_btn = (self._btn_periodo.winfo_rootx() <= ev.x_root <= self._btn_periodo.winfo_rootx() + self._btn_periodo.winfo_width()
                          and self._btn_periodo.winfo_rooty() <= ev.y_root <= self._btn_periodo.winfo_rooty() + self._btn_periodo.winfo_height())
                if not in_pop and not in_btn:
                    self.close_active_popups()
            except Exception:
                self.close_active_popups()

        self._period_bind_id = top_win.bind("<Button-1>", _outside, add="+")
        pop.bind("<Escape>", lambda _e: self.close_active_popups())
        pop.geometry(f"{box_w}x{box_h}+{ax}+{ay}")
        pop.update_idletasks()
        _set_win32_owner(pop, top_win)
        _clip_popup_rounded(pop, box_w, box_h, radius=10)
        sh_mgr.update(ax, ay, box_w, box_h, radius=10)
        pop.deiconify()
        try:
            pop.lift(sh_mgr._sh_win if sh_mgr._sh_win is not None else top_win)
        except Exception:
            pass

    def _open_action_popover(self, row_idx: int, comp: dict):
        was_same = (
            self._action_pop is not None
            and self._action_pop.winfo_exists()
            and getattr(self._action_pop, "_row_idx", None) == row_idx
        )
        self.close_active_popups()
        if was_same:
            return
        self.update_idletasks()
        hit = next((h for h in self._row_hits if h[0] == row_idx), None)
        if not hit:
            return
        _idx, _y1, _y2, bx1, by1, bx2, by2, _c = hit
        scr_bx2 = self._tbl_cv.winfo_rootx() + bx2
        scr_by2 = self._tbl_cv.winfo_rooty() + int(by2 - self._tbl_cv.canvasy(0))

        box_w, box_h = 148, 120
        top_win = self.winfo_toplevel()
        pop = tk.Toplevel(self)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.configure(bg="#FFFFFF")
        pop._row_idx = row_idx
        _set_win32_owner(pop, top_win)
        self._action_pop = pop

        sh_mgr = _LayeredPopupShadow(pop, top_win)
        pop._layered_shadow = sh_mgr

        bg_img = _make_box_img(
            box_w, box_h, radius=10, fill_rgba=(255, 255, 255, 255),
            border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.0, master=pop,
        )
        hov_det = _make_box_img(box_w - 12, 34, radius=7, fill_rgba=_hex_to_rgba("#F5F4F0"), master=pop)
        hov_ed = _make_box_img(box_w - 12, 34, radius=7, fill_rgba=_hex_to_rgba("#EFF6FF"), master=pop)
        hov_del = _make_box_img(box_w - 12, 34, radius=7, fill_rgba=_hex_to_rgba("#FEF2F2"), master=pop)
        pop._refs = [bg_img, hov_det, hov_ed, hov_del]

        ax = max(12, scr_bx2 - box_w)
        ay = scr_by2 + 4
        if ay + box_h > self.winfo_screenheight() - 16:
            ay = max(12, scr_by2 - (by2 - by1) - box_h - 4)

        cv_wrap = tk.Canvas(pop, width=box_w, height=box_h, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        cv_wrap.pack(fill="both", expand=True)
        cv_wrap.create_image(0, 0, image=bg_img, anchor="nw")

        items = [
            ("Detalhes", "#0F172A", hov_det, lambda c=comp: (self.close_active_popups(), self.open_detalhes_modal(c))),
            ("Editar", "#1D4ED8", hov_ed, lambda c=comp: (self.close_active_popups(), self.open_nova_compra_modal(c))),
            ("Excluir", "#B91C1C", hov_del, lambda c=comp: (self.close_active_popups(), self._delete_compra(c))),
        ]
        f_item = _get_font(9.75)
        for i, (lbl_txt, fg_col, h_img, cb) in enumerate(items):
            ry1 = 6 + i * 36
            rcy = ry1 + 17
            tag = f"act_{i}"
            pill_id = cv_wrap.create_image(6, ry1, image=h_img, anchor="nw", state="hidden", tags=(tag,))
            cv_wrap.create_text(16, rcy - 0.5, text=lbl_txt, font=f_item, fill=fg_col, anchor="w", tags=(tag,))
            cv_wrap.create_rectangle(6, ry1, box_w - 6, ry1 + 34, fill="", outline="", tags=(tag,))
            cv_wrap.tag_bind(tag, "<Enter>", lambda _e, pid=pill_id: cv_wrap.itemconfig(pid, state="normal"))
            cv_wrap.tag_bind(tag, "<Leave>", lambda _e, pid=pill_id: cv_wrap.itemconfig(pid, state="hidden"))
            cv_wrap.tag_bind(tag, "<Button-1>", lambda _e, fn=cb: (fn(), "break")[1])

        def _outside(ev):
            if self._action_pop is None or not pop.winfo_exists():
                return
            try:
                in_pop = (pop.winfo_rootx() <= ev.x_root <= pop.winfo_rootx() + pop.winfo_width()
                          and pop.winfo_rooty() <= ev.y_root <= pop.winfo_rooty() + pop.winfo_height())
                if not in_pop:
                    self.close_active_popups()
            except Exception:
                self.close_active_popups()

        def _bind_outside():
            if self._action_pop is pop and pop.winfo_exists():
                self._action_bind_id = top_win.bind("<Button-1>", _outside, add="+")

        pop.after_idle(_bind_outside)
        pop.bind("<Escape>", lambda _e: self.close_active_popups())
        pop.geometry(f"{box_w}x{box_h}+{ax}+{ay}")
        pop.update_idletasks()
        _set_win32_owner(pop, top_win)
        _clip_popup_rounded(pop, box_w, box_h, radius=10)
        sh_mgr.update(ax, ay, box_w, box_h, radius=10)
        pop.deiconify()
        try:
            pop.lift(sh_mgr._sh_win if sh_mgr._sh_win is not None else top_win)
        except Exception:
            pass

    def _delete_compra(self, comp: dict):
        from pages.insumos_cadastrados import show_confirm_dialog
        cod = str(comp.get("codigo") or f"CMP-{comp.get('id')}").strip()
        forn = str(comp.get("fornecedor") or "").strip()
        total = float(comp.get("total") or 0.0)
        itens_cnt = len(list(comp.get("itens") or []))
        itens_txt = f"{itens_cnt} item" if itens_cnt == 1 else f"{itens_cnt} itens"
        data_s = str(comp.get("data") or "").strip()
        pag_s = str(comp.get("pagamento") or "").strip()

        def _do_delete():
            delete_compra(comp.get("id"))
            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(f"Compra '{cod}' excluída.")

        show_confirm_dialog(
            self._admin,
            self,
            "Esta ação removerá o registro da lista do histórico de compras.",
            _do_delete,
            title="Excluir compra do histórico?",
            card_title=f"{cod} — {forn}" if forn else cod,
            card_badge=f"R$ {total:.2f}".replace(".", ","),
            card_meta_left=f"{data_s} • {pag_s} ({itens_txt})" if data_s else pag_s,
            card_meta_right="Histórico de compras",
        )

    # ── Modais: Insumos Cadastrados, Nova Compra e Detalhes ──────────────────

    def open_insumos_modal(self):
        self.close_active_popups()
        if self._admin is None:
            return
        body, footer = self._admin._create_modal("Insumos Cadastrados", width=560, height=520)

        editing_id = [None]
        add_box = tk.Frame(body, bg="#F8FAFC", highlightbackground="#E2E8F0", highlightthickness=1)
        add_box.pack(fill="x", pady=(0, 10))
        add_in = tk.Frame(add_box, bg="#F8FAFC")
        add_in.pack(fill="x", padx=12, pady=10)
        add_in.columnconfigure(0, weight=5, uniform="ins_m")
        add_in.columnconfigure(1, weight=2, uniform="ins_m")
        add_in.columnconfigure(2, weight=3, uniform="ins_m")
        add_in.columnconfigure(3, weight=0)

        f0 = tk.Frame(add_in, bg="#F8FAFC")
        f0.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        _CrispText(f0, text="Nome do Insumo *", font=_get_font(8.5), fg="#475569", bg="#F8FAFC").pack(anchor="w", pady=(0, 3))
        inp_nome = _RoundedEntry(f0, placeholder="Ex.: Manteiga sem Sal", height=34, radius=7, bg_outer="#F8FAFC")
        inp_nome.pack(fill="x")

        f1 = tk.Frame(add_in, bg="#F8FAFC")
        f1.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        _CrispText(f1, text="Unidade", font=_get_font(8.5), fg="#475569", bg="#F8FAFC").pack(anchor="w", pady=(0, 3))
        inp_un = _RoundedEntry(f1, initial="g", height=34, radius=7, bg_outer="#F8FAFC")
        inp_un.pack(fill="x")

        f2 = tk.Frame(add_in, bg="#F8FAFC")
        f2.grid(row=0, column=2, sticky="ew", padx=(0, 8))
        _CrispText(f2, text="Custo Unit. (R$)", font=_get_font(8.5), fg="#475569", bg="#F8FAFC").pack(anchor="w", pady=(0, 3))
        inp_custo = _RoundedEntry(f2, placeholder="0,045", height=34, radius=7, bg_outer="#F8FAFC")
        inp_custo.pack(fill="x")

        def _save_ins():
            from pages.insumos_cadastrados import show_app_toast
            nome = inp_nome.get().strip()
            if not nome:
                show_app_toast(self._app, self, "Informe o nome do insumo.", above_win=self._admin._active_modal)
                inp_nome.focus_input()
                return
            un = inp_un.get().strip() or "g"
            cu = max(0.0, _parse_num_br(inp_custo.get(), 0.0))
            save_insumo({"id": editing_id[0], "nome": nome, "unidade": un, "custo_unitario": cu})
            editing_id[0] = None
            inp_nome.set("")
            inp_un.set("g")
            inp_custo.set("")
            btn_ins_save.set_style(text="+ Salvar")
            _refresh_ins_list()

        btn_ins_save = _PillButton(
            add_in, text="+ Salvar", font=_get_font(9, "bold"),
            fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
            parent_bg="#F8FAFC", radius=7, height=34, padx=12, command=_save_ins,
        )
        btn_ins_save.grid(row=0, column=3, sticky="s")

        list_outer = tk.Frame(body, bg="#FFFFFF", highlightbackground="#E2E8F0", highlightthickness=1)
        list_outer.pack(fill="both", expand=True)

        sb = _ThinScrollbar(list_outer, bg="#FFFFFF", width=9)
        sb.pack(side="right", fill="y", pady=2)
        cv = tk.Canvas(list_outer, bg="#FFFFFF", bd=0, highlightthickness=0)
        cv.pack(side="left", fill="both", expand=True)
        cv.configure(yscrollcommand=sb.set)
        sb._cmd = cv.yview

        holder = tk.Frame(cv, bg="#FFFFFF")
        win_id = cv.create_window((0, 0), window=holder, anchor="nw")
        cv.bind("<Configure>", lambda e: cv.itemconfig(win_id, width=e.width))
        holder.bind("<Configure>", lambda _e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 * (e.delta // 120), "units"))

        def _refresh_ins_list():
            for ch in holder.winfo_children():
                ch.destroy()
            for ins in get_all_insumos(force_reload=True):
                row = tk.Frame(holder, bg="#FFFFFF", height=40)
                row.pack(fill="x")
                row.pack_propagate(False)
                cu = float(ins.get("custo_unitario") or 0.0)
                cu_txt = f"R$ {cu:.4f}".rstrip("0").rstrip(",").replace(".", ",")
                if "," not in cu_txt:
                    cu_txt += ",00"
                elif len(cu_txt.split(",")[1]) == 1:
                    cu_txt += "0"
                _CrispText(
                    row,
                    text=f"{ins['nome']} ({ins['unidade']})",
                    font=_get_font(9.2, "semibold"),
                    fg="#0B1B33",
                    bg="#FFFFFF",
                ).pack(side="left", padx=12)
                _CrispText(
                    row,
                    text=f"{cu_txt} / {ins['unidade']}",
                    font=_get_font(8.8),
                    fg="#64748B",
                    bg="#FFFFFF",
                ).pack(side="left", padx=(4, 8))

                del_l = tk.Label(row, text="Excluir", font=_get_font(8.8, "semibold"), fg="#DC2626", bg="#FFFFFF", cursor="hand2", padx=8)
                del_l.pack(side="right", padx=(0, 8))
                del_l.bind("<Button-1>", lambda _e, iid=ins["id"], n=ins["nome"]: (
                    delete_insumo(iid) if messagebox.askyesno("Excluir insumo", f"Excluir '{n}'?", parent=self._admin._active_modal) else None,
                    _refresh_ins_list(),
                ))

                ed_l = tk.Label(row, text="Editar", font=_get_font(8.8, "semibold"), fg=_EMERALD_ACCENT, bg="#FFFFFF", cursor="hand2", padx=8)
                ed_l.pack(side="right")

                def _load_edit(item=ins):
                    editing_id[0] = item["id"]
                    inp_nome.set(item["nome"])
                    inp_un.set(item["unidade"])
                    inp_custo.set(f"{float(item['custo_unitario']):.4f}".rstrip("0").rstrip(".").replace(".", ","))
                    btn_ins_save.set_style(text="Atualizar")
                    inp_nome.focus_input()

                ed_l.bind("<Button-1>", lambda _e, fn=_load_edit: fn())
                tk.Frame(holder, bg="#EEF2F6", height=1).pack(fill="x")

        _refresh_ins_list()

        btn_close = tk.Label(footer, text="FECHAR", font=_get_font(10, "bold"), fg="#1E293B", bg="#FFFFFF", cursor="hand2")
        btn_close.pack(fill="both", expand=True)
        btn_close.bind("<Button-1>", lambda _e: self._admin.close_active_popups())

    def open_nova_compra_modal(self, compra: dict | None = None):
        self.close_active_popups()
        if self._admin is None:
            return
        self._admin.close_active_popups()
        top = self.winfo_toplevel()
        top.update_idletasks()
        rx, ry, rw, rh = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

        is_edit = compra is not None
        cod_init = str((compra or {}).get("codigo") or get_next_compra_codigo()).strip()
        w = min(820, max(540, rw - 32))
        from data.carteira_db import compute_card_invoice_dates, format_cartao_label, get_all_cartoes, get_principal_cartao
        carteira_cards = get_all_cartoes(force_reload=True, include_inactive=False)
        cards_by_id = {str(c["id"]): c for c in carteira_cards}
        init_pag = (compra or {}).get("pagamento") or "Crédito"
        is_init_cred = ("créd" in str(init_pag).lower() or "cred" in str(init_pag).lower())
        base_no_tbl_h = 386 if is_init_cred else 342
        itens_list = [dict(it) for it in ((compra or {}).get("itens") or [])]

        def _calc_tbl_h(n_items: int) -> int:
            if n_items <= 0:
                return 112
            vis = min(3, n_items)
            return 36 + vis * 46 + 2

        cur_tbl_h = _calc_tbl_h(len(itens_list))
        h = base_no_tbl_h + cur_tbl_h

        scrim = create_modal_scrim(top, alpha=0.40, bg="#000000")

        dlg = tk.Toplevel(top)
        dlg.withdraw()
        dlg.overrideredirect(True)
        dlg.configure(bg="#FFFFFF")
        x = max(rx + 8, rx + (rw - w) // 2)
        y = max(ry + 8, ry + (rh - h) // 2)
        _set_win32_owner(dlg, top)

        self._admin._active_modal = dlg
        self._admin._active_scrim = scrim

        cal_pop_ref = [None]
        cal_bind_ref = [None]

        def _close_cal():
            if cal_bind_ref[0] is not None:
                try:
                    dlg.unbind("<Button-1>", cal_bind_ref[0])
                except Exception:
                    pass
                cal_bind_ref[0] = None
            cp = cal_pop_ref[0]
            cal_pop_ref[0] = None
            dlg._active_cal_pop = None
            if cp is not None:
                sh = getattr(cp, "_layered_shadow", None)
                if sh is not None:
                    sh.destroy()
                try:
                    if cp.winfo_exists():
                        cp.destroy()
                except Exception:
                    pass

        modal_bg_cache = getattr(top, "_compra_modal_bg_cache", None)
        if modal_bg_cache is None:
            modal_bg_cache = {}
            top._compra_modal_bg_cache = modal_bg_cache

        def _get_modal_bg(hh: int):
            ck = (w, hh)
            im = modal_bg_cache.get(ck)
            if im is None:
                if len(modal_bg_cache) > 12:
                    modal_bg_cache.clear()
                im = _make_box_img(
                    w, hh, radius=14, fill_rgba=(255, 255, 255, 255),
                    border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.0, master=top,
                )
                modal_bg_cache[ck] = im
            return im

        bg_img = _get_modal_bg(h)

        bg_cv = tk.Canvas(dlg, width=w, height=h, bg="#FFFFFF", bd=0, highlightthickness=0)
        bg_cv.pack(fill="both", expand=True)
        bg_img_id = bg_cv.create_image(0, 0, image=bg_img, anchor="nw")

        content = tk.Frame(bg_cv, bg="#FFFFFF")
        content_win_id = bg_cv.create_window((6, 6), window=content, width=w - 12, height=h - 12, anchor="nw")

        # Forward declarations para _close limpar dropdowns
        sel_pag_ref = [None]
        sel_ins_ref = [None]
        sel_card_ref = [None]

        def _close():
            _close_cal()
            for sr in (sel_pag_ref[0], sel_ins_ref[0], sel_card_ref[0]):
                if sr is not None:
                    try:
                        sr.close_popup()
                    except Exception:
                        pass
            self._admin.close_active_popups()

        scrim.bind("<Button-1>", lambda _e: _close())
        dlg.bind("<Escape>", lambda _e: (_close(), "break")[1])

        # ── Cabeçalho: Título + Subtítulo + [Fechar] ─────────────────────────
        top_hdr = tk.Frame(content, bg="#FFFFFF")
        top_hdr.pack(fill="x", padx=20, pady=(14, 10))

        hdr_l = tk.Frame(top_hdr, bg="#FFFFFF")
        hdr_l.pack(side="left", fill="x", expand=True)
        _CrispText(
            hdr_l,
            text=f"Editar Compra • {cod_init}" if is_edit else "Nova Compra de Insumos",
            font=_get_font(13, "bold"),
            fg="#0F172A",
            bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            hdr_l,
            text="Ao salvar, o custo de referência dos insumos é atualizado para a produção",
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 0))

        _PillButton(
            top_hdr,
            text="Fechar",
            font=_get_font(9.2, "semibold"),
            fg="#1E293B",
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=32,
            padx=14,
            command=_close,
        ).pack(side="right", anchor="n")

        tk.Frame(content, bg="#E2E8F0", height=1).pack(fill="x", padx=20, pady=(0, 12))

        # ── Linha 1: Data * | Código | Fornecedor * | Forma de Pagamento * ───
        top_row = tk.Frame(content, bg="#FFFFFF")
        top_row.pack(fill="x", padx=20, pady=(0, 12))
        top_row.columnconfigure(0, weight=20, uniform="cmp_r1")
        top_row.columnconfigure(1, weight=16, uniform="cmp_r1")
        top_row.columnconfigure(2, weight=36, uniform="cmp_r1")
        top_row.columnconfigure(3, weight=21, uniform="cmp_r1")

        # Campo Data * com ícone de calendário clicável
        c0 = tk.Frame(top_row, bg="#FFFFFF")
        c0.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        _CrispText(c0, text="Data *", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 3))

        dt_wrap = tk.Canvas(c0, height=36, bg="#FFFFFF", bd=0, highlightthickness=0)
        dt_wrap.pack(fill="x")
        dt_state = {"focused": False, "last_w": 0, "refs": []}
        dt_var = tk.StringVar(value=(compra or {}).get("data") or datetime.date.today().strftime("%d/%m/%Y"))
        dt_ent = tk.Entry(
            dt_wrap,
            textvariable=dt_var,
            font=_get_font(9.75),
            fg="#0B1B33",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_EMERALD_ACCENT,
        )
        dt_ent.place(x=12, y=7, relwidth=1.0, width=-38, height=22)

        def _toggle_cal(_ev=None):
            if cal_pop_ref[0] is not None:
                _close_cal()
                return
            for sr in (sel_pag_ref[0], sel_ins_ref[0]):
                if sr is not None:
                    sr.close_popup()
            dlg.update_idletasks()
            cur_dt = _parse_date_br(dt_var.get().strip()) or datetime.date.today()
            cal_st = {"y": cur_dt.year, "m": cur_dt.month}
            cw, ch = 228, 224
            cx_abs = dt_wrap.winfo_rootx()
            cy_abs = dt_wrap.winfo_rooty() + 40
            if cy_abs + ch > dlg.winfo_screenheight() - 16:
                cy_abs = dt_wrap.winfo_rooty() - ch - 4

            cpop = tk.Toplevel(dlg)
            cpop.withdraw()
            cpop.overrideredirect(True)
            cpop.configure(bg="#FFFFFF")
            _set_win32_owner(cpop, dlg)
            cal_pop_ref[0] = cpop
            dlg._active_cal_pop = cpop
            sh_c = _LayeredPopupShadow(cpop, dlg)
            cpop._layered_shadow = sh_c

            c_bg = _make_box_img(cw, ch, 10, (255, 255, 255, 255), _hex_to_rgba("#CBD5E1"), 1.0, master=cpop)
            cpop._bg_ref = c_bg
            ccv = tk.Canvas(cpop, width=cw, height=ch, bg="#FFFFFF", bd=0, highlightthickness=0)
            ccv.pack(fill="both", expand=True)
            ccv.create_image(0, 0, image=c_bg, anchor="nw")
            _MESES = [
                "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
                "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
            ]

            def _render_cal():
                ccv.delete("cal")
                y_m, m_m = cal_st["y"], cal_st["m"]
                ccv.create_text(cw // 2, 20, text=f"{_MESES[m_m - 1]} {y_m}", font=_get_font(9.5, "bold"), fill="#0F172A", tags=("cal",))
                prev_id = ccv.create_text(22, 20, text="‹", font=_get_font(13, "bold"), fill="#475569", tags=("cal", "cal_prev"))
                next_id = ccv.create_text(cw - 22, 20, text="›", font=_get_font(13, "bold"), fill="#475569", tags=("cal", "cal_next"))
                ccv.tag_bind(prev_id, "<Button-1>", lambda _e: (cal_st.update({"m": 12, "y": y_m - 1} if m_m == 1 else {"m": m_m - 1}), _render_cal()))
                ccv.tag_bind(next_id, "<Button-1>", lambda _e: (cal_st.update({"m": 1, "y": y_m + 1} if m_m == 12 else {"m": m_m + 1}), _render_cal()))
                for wi, wd in enumerate(["D", "S", "T", "Q", "Q", "S", "S"]):
                    ccv.create_text(18 + wi * 30 + 10, 44, text=wd, font=_get_font(8.2, "semibold"), fill="#94A3B8", tags=("cal",))
                sel_d = _parse_date_br(dt_var.get().strip())
                weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(y_m, m_m)
                for r_i, wk in enumerate(weeks[:6]):
                    for c_i, d_obj in enumerate(wk):
                        dx = 18 + c_i * 30 + 10
                        dy = 68 + r_i * 25
                        in_m = (d_obj.month == m_m)
                        is_sel = (sel_d == d_obj)
                        tag_d = f"d_{r_i}_{c_i}"
                        if is_sel:
                            ccv.create_oval(dx - 11, dy - 11, dx + 11, dy + 11, fill=_EMERALD_ACCENT, outline="", tags=("cal", tag_d))
                            fg_d = "#FFFFFF"
                        else:
                            fg_d = "#0F172A" if in_m else "#CBD5E1"
                        ccv.create_text(dx, dy, text=str(d_obj.day), font=_get_font(8.8, "bold" if is_sel else "normal"), fill=fg_d, tags=("cal", tag_d))
                        ccv.tag_bind(tag_d, "<Button-1>", lambda _e, dd=d_obj: (dt_var.set(dd.strftime("%d/%m/%Y")), _close_cal()))

            _render_cal()
            cpop.geometry(f"{cw}x{ch}+{cx_abs}+{cy_abs}")
            cpop.update_idletasks()
            cpop.deiconify()
            cpop.lift(dlg)
            cpop.update_idletasks()
            _clip_popup_rounded(cpop, cw, ch, radius=10)
            sh_c.update(cx_abs, cy_abs, cw, ch, radius=10)
            try:
                cpop.lift(sh_c._sh_win if sh_c._sh_win is not None else dlg)
            except Exception:
                pass

            def _cal_out(ev):
                cp = cal_pop_ref[0]
                if cp is None or not cp.winfo_exists():
                    return
                in_cp = (cp.winfo_rootx() <= ev.x_root <= cp.winfo_rootx() + cp.winfo_width()
                         and cp.winfo_rooty() <= ev.y_root <= cp.winfo_rooty() + cp.winfo_height())
                in_dt = (dt_wrap.winfo_rootx() <= ev.x_root <= dt_wrap.winfo_rootx() + dt_wrap.winfo_width()
                         and dt_wrap.winfo_rooty() <= ev.y_root <= dt_wrap.winfo_rooty() + dt_wrap.winfo_height())
                if not in_cp and not in_dt:
                    _close_cal()

            cal_bind_ref[0] = dlg.bind("<Button-1>", _cal_out, add="+")

        def _draw_dt(w_px=None):
            cw_d = int(w_px or dt_wrap.winfo_width() or 150)
            if cw_d < 32:
                cw_d = 150
            dt_wrap.delete("all")
            dt_state["refs"] = []
            bcol = _EMERALD_ACCENT if dt_state["focused"] else "#CBD5E1"
            bpx = 1.5 if dt_state["focused"] else 1.0
            bimg = _make_box_img(cw_d, 36, 8, (255, 255, 255, 255), _hex_to_rgba(bcol), bpx, master=dt_wrap)
            cico = _make_calendar_icon((14, 14), _hex_to_rgba("#1E293B" if dt_state["focused"] else "#64748B"), master=dt_wrap)
            dt_state["refs"].extend([bimg, cico])
            dt_wrap.create_image(0, 0, image=bimg, anchor="nw")
            cal_id = dt_wrap.create_image(cw_d - 16, 18, image=cico, anchor="center")
            dt_wrap.tag_bind(cal_id, "<Button-1>", _toggle_cal)
            dt_wrap.tag_bind(cal_id, "<Enter>", lambda _e: dt_wrap.configure(cursor="hand2"))
            dt_wrap.tag_bind(cal_id, "<Leave>", lambda _e: dt_wrap.configure(cursor=""))

        dt_wrap.bind("<Configure>", lambda e: (_draw_dt(e.width) if (e.width >= 32 and e.width != dt_state["last_w"]) else None, dt_state.__setitem__("last_w", e.width)))
        dt_ent.bind("<FocusIn>", lambda _e: (dt_state.__setitem__("focused", True), _draw_dt()))
        dt_ent.bind("<FocusOut>", lambda _e: (dt_state.__setitem__("focused", False), _draw_dt()))

        # Código
        c1 = tk.Frame(top_row, bg="#FFFFFF")
        c1.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        _CrispText(c1, text="Código", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        inp_cod = _RoundedEntry(c1, initial=cod_init, height=36, radius=8)
        inp_cod.pack(fill="x")

        # Fornecedor *
        c2 = tk.Frame(top_row, bg="#FFFFFF")
        c2.grid(row=0, column=2, sticky="ew", padx=(0, 10))
        _CrispText(c2, text="Fornecedor *", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        inp_forn = _RoundedEntry(
            c2,
            placeholder="Ex.: Atacadão / Distribuidora",
            initial=(compra or {}).get("fornecedor", ""),
            height=36,
            radius=8,
        )
        inp_forn.pack(fill="x")

        # Forma de Pagamento *
        c3 = tk.Frame(top_row, bg="#FFFFFF")
        c3.grid(row=0, column=3, sticky="ew")
        _CrispText(c3, text="Forma de Pagamento *", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        sel_pag = _RoundedSelect(
            c3,
            options=[("Crédito", "Crédito"), ("Dinheiro", "Dinheiro")],
            selected_key=init_pag,
            height=36,
            radius=8,
        )
        sel_pag.pack(fill="x")
        sel_pag_ref[0] = sel_pag

        # ── Seletor de Cartão da Carteira & Previsão de Fatura (quando Crédito) ─
        card_row = tk.Frame(content, bg="#EFF6FF", highlightbackground="#BFDBFE", highlightthickness=1)
        card_in = tk.Frame(card_row, bg="#EFF6FF")
        card_in.pack(fill="x", padx=12, pady=7)

        if carteira_cards:
            card_opts = [(str(c["id"]), format_cartao_label(c)) for c in carteira_cards]
            init_cid = str((compra or {}).get("cartao_id") or "")
            if init_cid not in cards_by_id:
                pri_c = get_principal_cartao()
                init_cid = str(pri_c["id"]) if pri_c else card_opts[0][0]
            tk.Label(card_in, text="Cartão (Carteira):", font=_get_font(8.6, "bold"), fg="#1E3A8A", bg="#EFF6FF").pack(side="left", padx=(0, 8))
            sel_card = _RoundedSelect(
                card_in,
                options=card_opts,
                selected_key=init_cid,
                height=30,
                radius=8,
                bg_outer="#EFF6FF",
            )
            sel_card.configure(width=220)
            sel_card.pack(side="left")
            sel_card_ref[0] = sel_card
        else:
            sel_card = None

        lbl_card_info = tk.Label(
            card_in,
            text="",
            font=_get_font(8.6, "semibold"),
            fg="#1D4ED8",
            bg="#EFF6FF",
            anchor="w",
        )
        lbl_card_info.pack(side="left", fill="x", expand=True, padx=(12, 0))

        card_calc_state = {"venc": str((compra or {}).get("data_vencimento") or ""), "fatura_ym": str((compra or {}).get("fatura_ym") or "")}

        def _refresh_card_row(*_):
            pag_v = (sel_pag.get() or "Crédito").lower()
            is_c = ("créd" in pag_v or "cred" in pag_v)
            if is_c:
                if not card_row.winfo_manager():
                    card_row.pack(fill="x", padx=20, pady=(0, 10), before=add_cv)
                if carteira_cards and sel_card is not None:
                    c_obj = cards_by_id.get(sel_card.get()) or get_principal_cartao() or carteira_cards[0]
                    dt_c = _parse_date_br(dt_var.get().strip()) or datetime.date.today()
                    calc = compute_card_invoice_dates(c_obj, dt_c)
                    card_calc_state["venc"] = calc["data_vencimento_str"]
                    card_calc_state["fatura_ym"] = calc["fatura_ym"]
                    lbl_card_info.configure(
                        text=(
                            f"Entra na {calc['ciclo_label']} (compras até {calc['data_limite_compra_str']}) "
                            f"· Vence em {calc['data_vencimento_str']}"
                        ),
                        fg="#1D4ED8" if calc.get("ciclo_tipo") == "atual" else "#B45309",
                    )
                else:
                    card_calc_state["venc"] = dt_var.get().strip() or datetime.date.today().strftime("%d/%m/%Y")
                    card_calc_state["fatura_ym"] = ""
                    lbl_card_info.configure(
                        text="Nenhum cartão cadastrado em Gestão > Carteira — cadastre para calcular o vencimento automático.",
                        fg="#92400E",
                    )
            else:
                if card_row.winfo_manager():
                    card_row.pack_forget()
                card_calc_state["venc"] = dt_var.get().strip() or datetime.date.today().strftime("%d/%m/%Y")
                card_calc_state["fatura_ym"] = ""

        # ── Bloco arredondado creme para inclusão de item ────────────────────
        ins_db = get_all_insumos(force_reload=True)
        ins_map = {i["id"]: i for i in ins_db}
        ins_opts = [(i["id"], f"{i['nome']} ({i['unidade']})") for i in ins_db]

        box_w = w - 52
        box_h = 84
        add_cv = tk.Canvas(content, width=box_w, height=box_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        add_cv.pack(fill="x", padx=20, pady=(0, 12))
        add_bg = _make_box_img(
            box_w, box_h, radius=10,
            fill_rgba=_hex_to_rgba("#FAF8F4"),
            border_rgba=_hex_to_rgba("#E4E1DA"),
            border_px=1.0,
            master=dlg,
        )
        dlg._add_bg_ref = add_bg
        add_cv.create_image(0, 0, image=add_bg, anchor="nw")

        add_in = tk.Frame(add_cv, bg="#FAF8F4")
        add_cv.create_window((12, 11), window=add_in, width=box_w - 24, height=box_h - 22, anchor="nw")
        add_in.columnconfigure(0, weight=39, uniform="cmp_add")
        add_in.columnconfigure(1, weight=17, uniform="cmp_add")
        add_in.columnconfigure(2, weight=21, uniform="cmp_add")
        add_in.columnconfigure(3, weight=0)

        a0 = tk.Frame(add_in, bg="#FAF8F4")
        a0.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        _CrispText(a0, text="Insumo", font=_get_font(9), fg="#475569", bg="#FAF8F4").pack(anchor="w", pady=(0, 3))
        sel_ins = _RoundedSelect(
            a0,
            options=ins_opts,
            selected_key="",
            placeholder="Selecione o insumo",
            height=36,
            radius=8,
            bg_outer="#FAF8F4",
        )
        sel_ins.pack(fill="x")
        sel_ins_ref[0] = sel_ins

        a1 = tk.Frame(add_in, bg="#FAF8F4")
        a1.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        _CrispText(a1, text="Quantidade", font=_get_font(9), fg="#475569", bg="#FAF8F4").pack(anchor="w", pady=(0, 3))
        inp_qtd = _RoundedEntry(a1, placeholder="Ex.: 5000", height=36, radius=8, bg_outer="#FAF8F4")
        inp_qtd.pack(fill="x")

        a2 = tk.Frame(add_in, bg="#FAF8F4")
        a2.grid(row=0, column=2, sticky="ew", padx=(0, 10))
        _CrispText(a2, text="Valor Total do Item (R$)", font=_get_font(9), fg="#475569", bg="#FAF8F4").pack(anchor="w", pady=(0, 3))
        inp_sub = _RoundedEntry(a2, placeholder="R$ 26,00", height=36, radius=8, bg_outer="#FAF8F4")
        inp_sub.pack(fill="x")

        def _add_item():
            from pages.insumos_cadastrados import show_app_toast
            iid = sel_ins.get()
            meta = ins_map.get(iid)
            if not iid or not meta:
                show_app_toast(self._app, self, "Selecione um insumo.", above_win=dlg)
                return
            qtd = _parse_num_br(inp_qtd.get(), 0.0)
            sub = _parse_num_br(inp_sub.get(), -1.0)
            if qtd <= 0 or sub < 0:
                show_app_toast(self._app, self, "Informe quantidade e valor válidos para o item.", above_win=dlg)
                if qtd <= 0:
                    inp_qtd.focus_input()
                else:
                    inp_sub.focus_input()
                return
            cu = round(sub / qtd, 6) if qtd > 0 else 0.0
            itens_list.append({
                "insumo_id": iid,
                "nome": meta["nome"],
                "unidade": meta["unidade"],
                "quantidade": round(qtd, 4),
                "custo_unitario": cu,
                "subtotal": round(sub, 2),
            })
            itens_list.sort(key=lambda x: _norm_text(x.get("nome", "")))
            sel_ins.set("")
            inp_qtd.set("")
            inp_sub.set("")
            _render_items()

        inp_sub._ent.bind("<Return>", lambda _e: (_add_item(), "break")[1])

        _PillButton(
            add_in,
            text="+ Incluir Item",
            font=_get_font(9.2, "bold"),
            fg="#FFFFFF",
            bg_hex=_EMERALD_ACCENT,
            hover_hex=_EMERALD_HOVER,
            parent_bg="#FAF8F4",
            radius=8,
            height=36,
            padx=16,
            command=_add_item,
        ).grid(row=0, column=3, sticky="s")

        # ── Tabela arredondada dos itens da compra ───────────────────────────
        tbl_w = w - 52
        tbl_hdr_h = 36
        tbl_row_h = 46

        tbl_wrap = tk.Frame(content, bg="#FFFFFF", width=tbl_w, height=cur_tbl_h)
        tbl_wrap.pack(fill="x", padx=20, pady=(0, 12))
        tbl_wrap.pack_propagate(False)

        tbl_bg_cache = getattr(top, "_compra_tbl_bg_cache", None)
        if tbl_bg_cache is None:
            tbl_bg_cache = {}
            top._compra_tbl_bg_cache = tbl_bg_cache

        def _get_tbl_bg(th: int):
            ck = (tbl_w, th)
            im = tbl_bg_cache.get(ck)
            if im is None:
                if len(tbl_bg_cache) > 12:
                    tbl_bg_cache.clear()
                im = _make_box_img(
                    tbl_w, th, radius=10, fill_rgba=(255, 255, 255, 255),
                    border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.0, master=top,
                )
                tbl_bg_cache[ck] = im
            return im

        tcv = tk.Canvas(tbl_wrap, width=tbl_w, height=cur_tbl_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        tcv.pack(fill="both", expand=True)

        rem_w, rem_h = 74, 28
        rem_imgs = {
            "norm": _make_box_img(rem_w, rem_h, 7, (255, 255, 255, 255), _hex_to_rgba("#CBD5E1"), 1.0, master=dlg),
            "hov": _make_box_img(rem_w, rem_h, 7, _hex_to_rgba("#FEF2F2"), _hex_to_rgba("#FCA5A5"), 1.0, master=dlg),
        }
        dlg._rem_imgs = rem_imgs

        c1_x = int(tbl_w * 0.34)
        c2_x = int(tbl_w * 0.48)
        c3_x = int(tbl_w * 0.66)
        c4_x = int(tbl_w * 0.83)

        rows_scroll_state = {"win": None, "sb": None}
        modal_size_state = {"h": h, "tbl_h": cur_tbl_h, "shown": False}

        def _sync_modal_size(new_tbl_h: int):
            pag_v = (sel_pag.get() or "Crédito").lower()
            is_c = ("créd" in pag_v or "cred" in pag_v)
            eff_base = 386 if is_c else 342
            new_h = eff_base + new_tbl_h
            if new_tbl_h != modal_size_state["tbl_h"]:
                modal_size_state["tbl_h"] = new_tbl_h
                tbl_wrap.configure(height=new_tbl_h)
                tcv.configure(height=new_tbl_h)
            if new_h != modal_size_state["h"]:
                modal_size_state["h"] = new_h
                bg_cv.configure(height=new_h)
                bg_cv.itemconfig(bg_img_id, image=_get_modal_bg(new_h))
                bg_cv.itemconfig(content_win_id, height=new_h - 12)
                if modal_size_state["shown"]:
                    nx = rx + (rw - w) // 2
                    ny = ry + (rh - new_h) // 2
                    dlg.geometry(f"{w}x{new_h}+{max(0, nx)}+{max(0, ny)}")
                    dlg.update_idletasks()
                    _clip_popup_rounded(dlg, w, new_h, radius=14)

        sel_pag._on_change = lambda _v: (_refresh_card_row(), _sync_modal_size(modal_size_state["tbl_h"]))
        if sel_card is not None:
            sel_card._on_change = lambda _v: _refresh_card_row()
        dt_var.trace_add("write", lambda *_: _refresh_card_row())
        _refresh_card_row()

        tk.Frame(content, bg="#E2E8F0", height=1).pack(fill="x", padx=20, pady=(0, 10))

        # ── Rodapé: Total da compra (N itens): R$ X,XX  |  [Limpar] [Salvar Compra] ──
        foot = tk.Frame(content, bg="#FFFFFF")
        foot.pack(fill="x", padx=20, pady=(0, 12))

        tot_cv = tk.Canvas(foot, width=380, height=36, bg="#FFFFFF", bd=0, highlightthickness=0)
        tot_cv.pack(side="left")

        def _update_total_footer():
            tot_cv.delete("all")
            cnt = len(itens_list)
            tot = sum(float(i.get("subtotal") or 0.0) for i in itens_list)
            cnt_lbl = "item" if cnt == 1 else "itens"
            f_reg = _get_font(9.75)
            f_cnt = _get_font(9.75, "bold")
            f_tot = _get_font(13, "bold")
            m_reg = tkfont.Font(font=f_reg, root=tot_cv).measure
            m_cnt = tkfont.Font(font=f_cnt, root=tot_cv).measure
            cx = 0
            cy = 18
            t1 = "Total da compra ("
            t2 = str(cnt)
            t3 = f" {cnt_lbl}):"
            tot_cv.create_text(cx, cy, text=t1, font=f_reg, fill="#475569", anchor="w")
            cx += int(m_reg(t1))
            tot_cv.create_text(cx, cy, text=t2, font=f_cnt, fill="#0F172A", anchor="w")
            cx += int(m_cnt(t2))
            tot_cv.create_text(cx, cy, text=t3, font=f_reg, fill="#475569", anchor="w")
            cx += int(m_reg(t3)) + 8
            tot_cv.create_text(cx, cy - 1, text=_format_brl(tot), font=f_tot, fill=_EMERALD_ACCENT, anchor="w")

        def _draw_item_row(target_cv, idx: int, it: dict, y1: int, col_xs: tuple[int, int, int], left_pad: int, col_pad: int, row_w: int, rem_x: int, is_last: bool, prefix: str):
            cy = y1 + tbl_row_h // 2
            if not is_last:
                target_cv.create_line(2 if prefix == "rem" else 0, y1 + tbl_row_h, row_w - (2 if prefix == "rem" else 0), y1 + tbl_row_h, fill="#EEF2F6", width=1)
            qtd = float(it.get("quantidade") or 0.0)
            sub = float(it.get("subtotal") or 0.0)
            cu = float(it.get("custo_unitario") or (sub / qtd if qtd > 0 else 0.0))
            un = str(it.get("unidade") or "un").strip()
            cu_fmt = f"R$ {cu:.2f}".replace(".", ",") if (cu >= 0.01 or cu == 0.0) else f"R$ {cu:.4f}".rstrip("0").rstrip(",").replace(".", ",")

            f_nom = _get_font(9.75, "bold")
            f_val = _get_font(9.75)
            f_rem = _get_font(9, "semibold")

            nom_txt = str(it.get("nome") or "")
            max_nom_w = max(40, col_xs[0] - left_pad - 12)
            try:
                f_nom_obj = tkfont.Font(font=f_nom, root=target_cv)
                if f_nom_obj.measure(nom_txt) > max_nom_w:
                    while len(nom_txt) > 1 and f_nom_obj.measure(nom_txt + "…") > max_nom_w:
                        nom_txt = nom_txt[:-1]
                    nom_txt = nom_txt.rstrip() + "…"
            except Exception:
                pass

            target_cv.create_text(left_pad, cy, text=nom_txt, font=f_nom, fill="#0B1B33", anchor="w")
            target_cv.create_text(col_xs[0] + col_pad, cy, text=f"{_format_qty_num(qtd)} {un}", font=f_val, fill="#334155", anchor="w")
            target_cv.create_text(col_xs[1] + col_pad, cy, text=f"{cu_fmt} / {un}", font=f_val, fill="#334155", anchor="w")
            target_cv.create_text(col_xs[2] + col_pad, cy, text=_format_brl(sub), font=f_val, fill="#0B1B33", anchor="w")

            r_tag = f"{prefix}_{idx}"
            btn_id = target_cv.create_image(rem_x, cy, image=rem_imgs["norm"], anchor="center", tags=(r_tag,))
            txt_id = target_cv.create_text(rem_x, cy - 0.5, text="Remover", font=f_rem, fill="#0F172A", anchor="center", tags=(r_tag,))

            def _on_ent(_e, c=target_cv, bi=btn_id, ti=txt_id):
                c.itemconfig(bi, image=rem_imgs["hov"])
                c.itemconfig(ti, fill="#B91C1C")
                c.configure(cursor="hand2")

            def _on_lev(_e, c=target_cv, bi=btn_id, ti=txt_id):
                c.itemconfig(bi, image=rem_imgs["norm"])
                c.itemconfig(ti, fill="#0F172A")
                c.configure(cursor="")

            target_cv.tag_bind(r_tag, "<Button-1>", lambda _e, i=idx: (itens_list.pop(i), _render_items()))
            target_cv.tag_bind(r_tag, "<Enter>", _on_ent)
            target_cv.tag_bind(r_tag, "<Leave>", _on_lev)

        def _render_items():
            for key in ("win", "sb"):
                w_old = rows_scroll_state[key]
                if w_old is not None:
                    try:
                        w_old.destroy()
                    except Exception:
                        pass
                    rows_scroll_state[key] = None

            th = _calc_tbl_h(len(itens_list))
            _sync_modal_size(th)

            tcv.delete("all")
            tcv.create_image(0, 0, image=_get_tbl_bg(th), anchor="nw")
            tcv.create_line(2, tbl_hdr_h, tbl_w - 2, tbl_hdr_h, fill="#E2E8F0", width=1)
            for vx in (c1_x, c2_x, c3_x, c4_x):
                tcv.create_line(vx, 2, vx, tbl_hdr_h, fill="#EEF2F6", width=1)

            f_th = _get_font(9, "semibold")
            tcv.create_text(16, tbl_hdr_h // 2, text="Insumo", font=f_th, fill="#64748B", anchor="w")
            tcv.create_text(c1_x + 14, tbl_hdr_h // 2, text="Quantidade", font=f_th, fill="#64748B", anchor="w")
            tcv.create_text(c2_x + 14, tbl_hdr_h // 2, text="Custo Unitário", font=f_th, fill="#64748B", anchor="w")
            tcv.create_text(c3_x + 14, tbl_hdr_h // 2, text="Valor do Item", font=f_th, fill="#64748B", anchor="w")
            tcv.create_text(tbl_w - 16, tbl_hdr_h // 2, text="Ação", font=f_th, fill="#64748B", anchor="e")

            if not itens_list:
                tcv.create_text(
                    tbl_w // 2,
                    tbl_hdr_h + (th - tbl_hdr_h) // 2 - 1,
                    text="Inclua insumos acima para montar a compra.",
                    font=_get_font(9.2),
                    fill="#64748B",
                    anchor="center",
                )
            elif len(itens_list) <= 3:
                for vx in (c1_x, c2_x, c3_x, c4_x):
                    tcv.create_line(vx, tbl_hdr_h, vx, th - 2, fill="#EEF2F6", width=1)
                rem_x = tbl_w - 16 - rem_w // 2
                for idx, it in enumerate(itens_list):
                    _draw_item_row(
                        tcv, idx, it, tbl_hdr_h + idx * tbl_row_h,
                        (c1_x, c2_x, c3_x), 16, 14, tbl_w, rem_x,
                        idx == len(itens_list) - 1, "rem",
                    )
            else:
                rw_in = tbl_w - 16
                rh_in = th - tbl_hdr_h - 4
                rows_cv = tk.Canvas(tbl_wrap, width=rw_in, height=rh_in, bg="#FFFFFF", bd=0, highlightthickness=0)
                tcv.create_window((4, tbl_hdr_h + 1), window=rows_cv, width=rw_in, height=rh_in, anchor="nw")
                sb = _ThinScrollbar(tbl_wrap, bg="#FFFFFF", width=8)
                tcv.create_window((tbl_w - 11, tbl_hdr_h + 2), window=sb, width=8, height=rh_in - 2, anchor="nw")
                rows_cv.configure(yscrollcommand=sb.set)
                sb._cmd = rows_cv.yview
                rows_cv.bind("<MouseWheel>", lambda e: scroll_canvas_wheel(rows_cv, e, step_scale=0.42, sync_idle=False))
                rows_scroll_state["win"] = rows_cv
                rows_scroll_state["sb"] = sb
                rem_x = rw_in - 10 - rem_w // 2
                for idx, it in enumerate(itens_list):
                    y1 = idx * tbl_row_h
                    for vx in (c1_x - 4, c2_x - 4, c3_x - 4, c4_x - 4):
                        rows_cv.create_line(vx, y1, vx, y1 + tbl_row_h, fill="#EEF2F6", width=1)
                    _draw_item_row(
                        rows_cv, idx, it, y1,
                        (c1_x - 4, c2_x - 4, c3_x - 4), 12, 14, rw_in, rem_x,
                        idx == len(itens_list) - 1, "srem",
                    )
                rows_cv.configure(scrollregion=(0, 0, rw_in, len(itens_list) * tbl_row_h))

            _update_total_footer()

        _render_items()

        def _limpar():
            inp_forn.set("")
            sel_ins.set("")
            inp_qtd.set("")
            inp_sub.set("")
            itens_list.clear()
            _render_items()
            inp_forn.focus_input()

        def _save_cmp():
            from pages.insumos_cadastrados import show_app_toast
            dt_s = dt_var.get().strip()
            if _parse_date_br(dt_s) is None:
                show_app_toast(self._app, self, "Informe uma data válida (dd/mm/aaaa).", above_win=dlg)
                dt_ent.focus_set()
                return
            forn = inp_forn.get().strip()
            if not forn:
                show_app_toast(self._app, self, "Informe o Fornecedor.", above_win=dlg)
                inp_forn.focus_input()
                return
            if not itens_list:
                show_app_toast(self._app, self, "Inclua ao menos um insumo na compra.", above_win=dlg)
                return

            cod_val = inp_cod.get().strip().upper() or cod_init
            pag_val = sel_pag.get() or "Crédito"
            is_c_save = ("créd" in pag_val.lower() or "cred" in pag_val.lower())
            sel_card_obj = cards_by_id.get(sel_card.get()) if (is_c_save and sel_card is not None) else None
            payload = {
                "id": (compra or {}).get("id"),
                "codigo": cod_val,
                "data": dt_s,
                "fornecedor": forn,
                "pagamento": pag_val,
                "itens": itens_list,
            }
            if sel_card_obj is not None:
                payload["cartao_id"] = sel_card_obj["id"]
                payload["cartao_nome"] = format_cartao_label(sel_card_obj)
                payload["data_vencimento"] = card_calc_state["venc"]
                payload["fatura_ym"] = card_calc_state["fatura_ym"]
            saved = save_compra(payload)
            for it in itens_list:
                meta = ins_map.get(it.get("insumo_id"))
                if meta and float(it.get("custo_unitario") or 0.0) > 0:
                    save_insumo({
                        "id": meta["id"],
                        "nome": meta["nome"],
                        "unidade": meta["unidade"],
                        "embalagem_referencia": meta.get("embalagem_referencia"),
                        "categoria": meta.get("categoria"),
                        "subcategoria": meta.get("subcategoria"),
                        "custo_unitario": float(it["custo_unitario"]),
                    })
            _close()
            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(
                    f"Compra {saved['codigo']} atualizada!" if is_edit else f"Compra {saved['codigo']} registrada!"
                )

        _PillButton(
            foot,
            text="Salvar Compra",
            font=_get_font(9.8, "bold"),
            fg="#FFFFFF",
            bg_hex=_EMERALD_ACCENT,
            hover_hex=_EMERALD_HOVER,
            parent_bg="#FFFFFF",
            radius=8,
            height=36,
            padx=18,
            command=_save_cmp,
        ).pack(side="right")

        _PillButton(
            foot,
            text="Limpar",
            font=_get_font(9.5, "semibold"),
            fg="#1E293B",
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=36,
            padx=16,
            command=_limpar,
        ).pack(side="right", padx=(0, 8))

        cur_h = modal_size_state["h"]
        cur_y = max(ry + 8, ry + (rh - cur_h) // 2)
        from pages.insumos_cadastrados import reveal_rounded_modal
        reveal_rounded_modal(dlg, scrim, top, w, cur_h, max(0, x), max(0, cur_y), radius=14)
        modal_size_state["shown"] = True
        inp_forn.focus_input()

    def open_detalhes_modal(self, comp: dict):
        self.close_active_popups()
        if self._admin is None:
            return
        self._admin.close_active_popups()
        top = self.winfo_toplevel()
        top.update_idletasks()
        rx, ry, rw, rh = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

        cod = str(comp.get("codigo") or f"CMP-{comp.get('id')}").strip()
        forn = str(comp.get("fornecedor") or "").strip()
        itens = list(comp.get("itens") or [])

        row_h = 44
        hdr_h = 38
        vis_rows = min(6, max(1, len(itens)))
        tbl_h = hdr_h + vis_rows * row_h + 4
        w = 690
        h = 200 + tbl_h

        scrim = create_modal_scrim(top, alpha=0.40, bg="#000000")

        dlg = tk.Toplevel(top)
        dlg.withdraw()
        dlg.overrideredirect(True)
        dlg.configure(bg="#FFFFFF")
        x = rx + (rw - w) // 2
        y = ry + (rh - h) // 2
        _set_win32_owner(dlg, top)

        self._admin._active_modal = dlg
        self._admin._active_scrim = scrim

        def _close():
            self._admin.close_active_popups()

        scrim.bind("<Button-1>", lambda _e: _close())
        dlg.bind("<Escape>", lambda _e: _close())

        bg_img = _make_box_img(
            w, h, radius=14, fill_rgba=(255, 255, 255, 255),
            border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.1, master=dlg,
        )
        dlg._bg_ref = bg_img

        bg_cv = tk.Canvas(dlg, width=w, height=h, bg="#FFFFFF", bd=0, highlightthickness=0)
        bg_cv.pack(fill="both", expand=True)
        bg_cv.create_image(0, 0, image=bg_img, anchor="nw")

        content = tk.Frame(bg_cv, bg="#FFFFFF")
        bg_cv.create_window((6, 6), window=content, width=w - 12, height=h - 12, anchor="nw")

        # ── Topo: Código — Fornecedor / Data • Pagamento + [Fechar] ────────
        top_hdr = tk.Frame(content, bg="#FFFFFF")
        top_hdr.pack(fill="x", padx=20, pady=(16, 12))

        hdr_l = tk.Frame(top_hdr, bg="#FFFFFF")
        hdr_l.pack(side="left", fill="x", expand=True)
        _CrispText(
            hdr_l,
            text=f"{cod} — {forn}",
            font=_get_font(12.5, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(anchor="w")
        det_sub = f"Data: {comp.get('data', '')}  •  Pagamento: {comp.get('pagamento', '')}"
        if comp.get("cartao_nome"):
            det_sub += f" ({comp.get('cartao_nome')})"
        if comp.get("data_vencimento") and comp.get("data_vencimento") != comp.get("data"):
            det_sub += f"  •  Vencimento: {comp.get('data_vencimento')}"
        _CrispText(
            hdr_l,
            text=det_sub,
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(3, 0))

        _PillButton(
            top_hdr,
            text="Fechar",
            font=_get_font(9.2, "semibold"),
            fg="#1E293B",
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=32,
            padx=14,
            command=_close,
        ).pack(side="right", anchor="n")

        tk.Frame(content, bg="#E2E8F0", height=1).pack(fill="x", padx=20)

        # ── Tabela arredondada dos Insumos (desenhada no próprio Canvas para preservar cantos) ──
        tbl_w = w - 52
        tbl_wrap = tk.Frame(content, bg="#FFFFFF", width=tbl_w, height=tbl_h)
        tbl_wrap.pack(fill="x", padx=20, pady=(16, 16))
        tbl_wrap.pack_propagate(False)

        tbl_bg_img = _make_box_img(
            tbl_w, tbl_h, radius=10, fill_rgba=(255, 255, 255, 255),
            border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.15, master=dlg,
        )
        dlg._tbl_bg_ref = tbl_bg_img

        tcv = tk.Canvas(tbl_wrap, width=tbl_w, height=tbl_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        tcv.pack(fill="both", expand=True)
        tcv.create_image(0, 0, image=tbl_bg_img, anchor="nw")

        c1_x = int(tbl_w * 0.28)
        c2_x = int(tbl_w * 0.50)
        c3_x = int(tbl_w * 0.72)

        # Linha horizontal abaixo do cabeçalho
        tcv.create_line(2, hdr_h, tbl_w - 2, hdr_h, fill="#E2E8F0", width=1)

        f_th = _get_font(9, "semibold")
        tcv.create_text(16, hdr_h // 2, text="Insumo", font=f_th, fill="#64748B", anchor="w")
        tcv.create_text(c1_x + 14, hdr_h // 2, text="Quantidade", font=f_th, fill="#64748B", anchor="w")
        tcv.create_text(c2_x + 14, hdr_h // 2, text="Custo Unitário", font=f_th, fill="#64748B", anchor="w")
        tcv.create_text(tbl_w - 16, hdr_h // 2, text="Subtotal", font=f_th, fill="#64748B", anchor="e")

        f_nom = _get_font(9.5, "bold")
        f_val = _get_font(9.5)
        f_sub = _get_font(9.5)

        if len(itens) <= vis_rows:
            # Desenha diretamente em tcv mantendo borda arredondada 100% intacta nos 4 cantos
            for vx in (c1_x, c2_x, c3_x):
                tcv.create_line(vx, 2, vx, tbl_h - 2, fill="#EEF2F6", width=1)

            if not itens:
                tcv.create_text(
                    tbl_w // 2, hdr_h + row_h // 2, text="Nenhum insumo registrado nesta compra.",
                    font=f_val, fill="#64748B", anchor="center",
                )
            else:
                for idx, it in enumerate(itens):
                    y1 = hdr_h + idx * row_h
                    cy = y1 + row_h // 2
                    if idx < len(itens) - 1:
                        tcv.create_line(2, y1 + row_h, tbl_w - 2, y1 + row_h, fill="#EEF2F6", width=1)

                    qtd = float(it.get("quantidade") or 0.0)
                    sub = float(it.get("subtotal") or 0.0)
                    cu = float(it.get("custo_unitario") or (sub / qtd if qtd > 0 else 0.0))
                    un = str(it.get("unidade") or "un").strip()
                    if cu >= 0.01 or cu == 0.0:
                        cu_fmt = f"R$ {cu:.2f}".replace(".", ",")
                    else:
                        cu_fmt = f"R$ {cu:.4f}".rstrip("0").rstrip(",").replace(".", ",")

                    tcv.create_text(16, cy, text=str(it.get("nome") or ""), font=f_nom, fill="#0B1B33", anchor="w")
                    tcv.create_text(c1_x + 14, cy, text=f"{_format_qty_num(qtd)} {un}", font=f_val, fill="#334155", anchor="w")
                    tcv.create_text(c2_x + 14, cy, text=f"{cu_fmt} / {un}", font=f_val, fill="#334155", anchor="w")
                    tcv.create_text(tbl_w - 16, cy, text=_format_brl(sub), font=f_sub, fill="#0B1B33", anchor="e")
        else:
            # Quando houver mais de 6 itens, usa área rolável recuada sem tocar nos cantos arredondados
            for vx in (c1_x, c2_x, c3_x):
                tcv.create_line(vx, 2, vx, hdr_h, fill="#EEF2F6", width=1)
            rw_in = tbl_w - 16
            rh_in = tbl_h - hdr_h - 8
            rows_cv = tk.Canvas(tbl_wrap, width=rw_in, height=rh_in, bg="#FFFFFF", bd=0, highlightthickness=0)
            tcv.create_window((4, hdr_h + 1), window=rows_cv, width=rw_in, height=rh_in, anchor="nw")
            sb = _ThinScrollbar(tbl_wrap, bg="#FFFFFF", width=8)
            tcv.create_window((tbl_w - 11, hdr_h + 2), window=sb, width=8, height=rh_in - 2, anchor="nw")
            rows_cv.configure(yscrollcommand=sb.set)
            sb._cmd = rows_cv.yview
            rows_cv.bind("<MouseWheel>", lambda e: rows_cv.yview_scroll(-1 * (e.delta // 120), "units"))
            for idx, it in enumerate(itens):
                y1 = idx * row_h
                cy = y1 + row_h // 2
                for vx in (c1_x - 4, c2_x - 4, c3_x - 4):
                    rows_cv.create_line(vx, y1, vx, y1 + row_h, fill="#EEF2F6", width=1)
                if idx < len(itens) - 1:
                    rows_cv.create_line(0, y1 + row_h, rw_in, y1 + row_h, fill="#EEF2F6", width=1)

                qtd = float(it.get("quantidade") or 0.0)
                sub = float(it.get("subtotal") or 0.0)
                cu = float(it.get("custo_unitario") or (sub / qtd if qtd > 0 else 0.0))
                un = str(it.get("unidade") or "un").strip()
                if cu >= 0.01 or cu == 0.0:
                    cu_fmt = f"R$ {cu:.2f}".replace(".", ",")
                else:
                    cu_fmt = f"R$ {cu:.4f}".rstrip("0").rstrip(",").replace(".", ",")

                rows_cv.create_text(12, cy, text=str(it.get("nome") or ""), font=f_nom, fill="#0B1B33", anchor="w")
                rows_cv.create_text(c1_x + 10, cy, text=f"{_format_qty_num(qtd)} {un}", font=f_val, fill="#334155", anchor="w")
                rows_cv.create_text(c2_x + 10, cy, text=f"{cu_fmt} / {un}", font=f_val, fill="#334155", anchor="w")
                rows_cv.create_text(rw_in - 6, cy, text=_format_brl(sub), font=f_sub, fill="#0B1B33", anchor="e")
            rows_cv.configure(scrollregion=(0, 0, rw_in, len(itens) * row_h))

        tk.Frame(content, bg="#E2E8F0", height=1).pack(fill="x", padx=20)

        # ── Rodapé: Total da compra: R$ 84,00 + [Concluir] ───────────────────
        foot = tk.Frame(content, bg="#FFFFFF")
        foot.pack(fill="x", padx=20, pady=(14, 14))

        tot_l = tk.Frame(foot, bg="#FFFFFF")
        tot_l.pack(side="left", pady=4)
        _CrispText(tot_l, text="Total da compra:", font=_get_font(9.5), fg="#475569", bg="#FFFFFF").pack(side="left", pady=(4, 0))
        _CrispText(
            tot_l,
            text=_format_brl(float(comp.get("total") or 0.0)),
            font=_get_font(14.5, "bold"),
            fg=_EMERALD_ACCENT,
            bg="#FFFFFF",
        ).pack(side="left", padx=(8, 0))

        _PillButton(
            foot,
            text="Concluir",
            font=_get_font(9.8, "bold"),
            fg="#FFFFFF",
            bg_hex=_EMERALD_ACCENT,
            hover_hex=_EMERALD_HOVER,
            parent_bg="#FFFFFF",
            radius=8,
            height=36,
            padx=20,
            command=_close,
        ).pack(side="right")

        from pages.insumos_cadastrados import reveal_rounded_modal
        reveal_rounded_modal(dlg, scrim, top, w, h, max(0, x), max(0, y), radius=14)
        dlg.focus_force()
