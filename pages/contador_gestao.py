"""
PDV - Ponto de Venda
Página: Gestão > Contador (Controle Fiscal NFC-e · SEFAZ-RJ · MEI CRT = 4)

Layout alinhado à página Finanças:
1. Parte inicial: 4 Cards KPI fiscais (Autorizadas, Faturamento Fiscal, Canceladas/Rejeitadas, Limite MEI).
2. Barra de Acesso Rápido às Configurações & Credenciais (Credenciais NFC-e IE/CSC/A1, Testar SEFAZ-RJ, Dados da Empresa)
   + painel expansível de credenciais NFC-e.
3. Área central 2 colunas:
   - Esquerda (40%): Resumo Fiscal & Contábil (DRE Fiscal MEI) no mesmo visual de seções/subtotais de Finanças.
   - Direita (60%): Documentos Fiscais Emitidos (NFC-e Modelo 65) com filtros e exportação CSV / XMLs (.zip).
"""

from __future__ import annotations

import datetime
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

from PIL import ImageTk

from components.ui_primitives import (
    ViewportScroller,
    _get_floating_9slice_master,
    _hex_to_rgba,
    _make_box_img,
    scroll_canvas_wheel,
)
from data.fiscal_config_db import (
    get_fiscal_config,
    get_fiscal_readiness_summary,
    get_local_cert_config,
    install_certificate_pfx,
    save_fiscal_config,
    save_local_cert_config,
    test_sefaz_rj_status,
)
from data.notas_fiscais_db import (
    MEI_LIMITE_ANUAL,
    export_contador_csv,
    export_contador_pacote_zip,
    get_contador_summary,
    list_notas_fiscais,
)
from data.sistema_config_db import get_empresa_config
from pages.area_admin import _ThinScrollbar, _get_font
from pages.cadastro_produtos import _RoundedEntry, _RoundedSelect
from pages.relatorios_gestao import _fmt_date_br, _parse_date_br, format_brl, preset_period


SCREEN_BG = "#F6F4ED"
NAVY = "#0B1B33"
EMERALD = "#14532D"
DANGER = "#B91C1C"
AMBER = "#B45309"
BLUE = "#1D4ED8"
TEXT_MAIN = "#0F172A"
TEXT_MUTED = "#64748B"


class ContadorGestaoView(tk.Frame):
    """Subtela 'Contador' dentro do menu Gestão da Área Administrativa."""

    def __init__(self, parent, admin_page=None, app=None, **kw):
        super().__init__(parent, bg=SCREEN_BG, bd=0, highlightthickness=0, **kw)
        self.admin_page = admin_page
        self._app = app
        self._seg_bar = None
        self._preset_label = "Mês atual"
        self._date_start, self._date_end = preset_period("Mês atual")
        self._ambiente_filter = "todos"
        self._status_filter = "todos"
        self._search_text = ""
        self._sefaz_testing = False
        self._sefaz_last_msg = ""
        self._sefaz_last_ok = None
        self._period_pop = None
        self._reposition_period_cb = None
        self._period_pop_w = 340
        self._selects: list[_RoundedSelect] = []
        self._rows_data: list[dict] = []
        self._row_hits: list[tuple[int, int, int, int, str, dict]] = []
        self._fast_cards: list[tk.Canvas] = []
        self._cfg_open = False
        self._cfg_controls: list = []
        self._last_summary: dict = {}
        self._last_fisc: dict = {}
        self._last_dre_w = 0

        self._build_ui()
        self.refresh_data()

    # ── Helpers visuais 9-slice ──────────────────────────────────────────────

    def _pill_photo(self, pw: int, ph: int, r: int, bg_h: str, bd_h: str | None = None):
        top_win = self.winfo_toplevel()
        cache: dict = getattr(top_win, "_nuvem_pill_cache", None)
        if cache is None:
            cache = {}
            top_win._nuvem_pill_cache = cache
        b_rgba = _hex_to_rgba(bd_h) if bd_h else None
        ck = (int(pw), int(ph), int(r), bg_h, bd_h)
        im = cache.get(ck)
        if im is None:
            if len(cache) > 160:
                cache.clear()
            im = _make_box_img(pw, ph, r, _hex_to_rgba(bg_h), b_rgba, border_px=1.0 if b_rgba else 0.0, master=top_win)
            cache[ck] = im
        return im

    def _make_fast_card(
        self,
        parent,
        height: int = 120,
        pad_x: int = 6,
        pad_top: int = 4,
        pad_bot: int = 6,
        radius: int = 14,
        alpha: int = 16,
    ) -> tk.Canvas:
        cv = tk.Canvas(parent, width=10, height=height, bg=SCREEN_BG, bd=0, highlightthickness=0)
        top_win = self.winfo_toplevel()
        slices = _get_floating_9slice_master(pad_x, pad_top, pad_bot, radius, alpha, SCREEN_BG)
        sh_key = (pad_x, pad_top, pad_bot, radius, alpha, SCREEN_BG)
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
        cv._fc_last_size = (0, 0)
        cv._fc_relayout_hook = None
        c_l, c_r, c_t, c_b = slices["c_l"], slices["c_r"], slices["c_t"], slices["c_b"]
        inset = max(6, int(round(radius * 0.35)) + 1)
        paint_job = {"id": None}

        def _paint(w: int | None = None, h: int | None = None, fast: bool = False, force: bool = False):
            if not cv.winfo_exists():
                return
            cw = int(w or cv.winfo_width() or 0)
            ch = int(h or cv.winfo_height() or 0)
            if cw < 32 or ch < 32:
                return
            if not force and cv._fc_last_size == (cw, ch):
                return
            cv._fc_last_size = (cw, ch)

            x_end = max(c_l + 1, cw - c_r)
            y_end = max(c_t + 1, ch - c_b)
            cv.coords(id_center, pad_x + 1, pad_top + 1, max(pad_x + 4, cw - pad_x - 1), max(pad_top + 4, ch - pad_bot - 1))
            cv.coords(id_tl, 0, 0)
            cv.coords(id_tr, cw - c_r, 0)
            cv.coords(id_bl, 0, ch - c_b)
            cv.coords(id_br, cw - c_r, ch - c_b)
            y_base_b = ch - c_b
            x_base_r = cw - c_r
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

            hook = getattr(cv, "_fc_relayout_hook", None)
            if hook is not None:
                bx0 = pad_x + inset
                by0 = pad_top + inset
                bw = max(40, cw - 2 * bx0)
                bh = max(24, ch - pad_top - pad_bot - 2 * inset)
                hook(bx0, by0, bw, bh, False)

        def _on_cfg(ev):
            if paint_job["id"] is not None:
                try:
                    cv.after_cancel(paint_job["id"])
                except Exception:
                    pass
                paint_job["id"] = None
            _paint(ev.width, ev.height, fast=False)

        cv._fc_paint = lambda fast=False, force=True: _paint(None, None, fast=fast, force=force)
        cv.bind("<Configure>", _on_cfg)
        self._fast_cards.append(cv)
        return cv

    # ── Período ──────────────────────────────────────────────────────────────

    def get_period_subtitle(self) -> str:
        if self._preset_label in ("Últimos 7 dias", "7 dias"):
            tag = "últimos 7 dias"
        elif self._preset_label in ("Últimos 14 dias", "14 dias"):
            tag = "últimos 14 dias"
        elif self._preset_label in ("Mês atual", "Este mês"):
            tag = "mês atual"
        elif self._date_start and self._date_end:
            tag = f"{_fmt_date_br(self._date_start)} a {_fmt_date_br(self._date_end)}"
        else:
            tag = "todo o histórico"
        return f"Controle fiscal NFC-e, resumo contábil MEI e exportação de XMLs ({tag})."

    def _on_segmented_period_click(self, label: str):
        if label == "Personalizar":
            self._open_period_modal()
            return
        self.close_active_popups()
        self._preset_label = label
        self._date_start, self._date_end = preset_period(label)
        if self._seg_bar is not None:
            try:
                self._seg_bar.set_active(label)
            except Exception:
                pass
        if self.admin_page is not None and hasattr(self.admin_page, "_render_header"):
            self.admin_page._render_header()
        self.refresh_data()

    def _open_period_modal(self):
        self.close_active_popups()
        owner = self.winfo_toplevel()
        d_ini_cur = self._date_start or (datetime.date.today() - datetime.timedelta(days=29))
        d_fim_cur = self._date_end or datetime.date.today()

        pop = tk.Toplevel(owner)
        pop.title("Período Personalizado")
        pop.resizable(False, False)
        pop.configure(bg=SCREEN_BG)
        pop.transient(owner)
        pop.grab_set()
        self._period_pop = pop

        pw, ph = 340, 210
        rx = owner.winfo_rootx() + max(40, (owner.winfo_width() - pw) // 2)
        ry = owner.winfo_rooty() + 86
        pop.geometry(f"{pw}x{ph}+{rx}+{ry}")

        wrap = tk.Frame(pop, bg=SCREEN_BG)
        wrap.pack(fill="both", expand=True, padx=18, pady=16)

        tk.Label(wrap, text="Período personalizado (Contador)", font=_get_font(11.5, "bold"), fg=TEXT_MAIN, bg=SCREEN_BG).pack(anchor="w", pady=(0, 10))
        row_d = tk.Frame(wrap, bg=SCREEN_BG)
        row_d.pack(fill="x", pady=(0, 14))
        row_d.columnconfigure((0, 1), weight=1, uniform="cp_d")

        c0 = tk.Frame(row_d, bg=SCREEN_BG)
        c0.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        tk.Label(c0, text="Data inicial", font=_get_font(8.8, "bold"), fg="#334155", bg=SCREEN_BG).pack(anchor="w", pady=(0, 4))
        ent_i = _RoundedEntry(c0, placeholder="DD/MM/AAAA", initial=_fmt_date_br(d_ini_cur), height=36, bg_outer=SCREEN_BG)
        ent_i.pack(fill="x")

        c1 = tk.Frame(row_d, bg=SCREEN_BG)
        c1.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        tk.Label(c1, text="Data final", font=_get_font(8.8, "bold"), fg="#334155", bg=SCREEN_BG).pack(anchor="w", pady=(0, 4))
        ent_f = _RoundedEntry(c1, placeholder="DD/MM/AAAA", initial=_fmt_date_br(d_fim_cur), height=36, bg_outer=SCREEN_BG)
        ent_f.pack(fill="x")

        def _apply():
            di = _parse_date_br(ent_i.get())
            df = _parse_date_br(ent_f.get())
            if di is None or df is None:
                messagebox.showwarning("Período", "Informe datas válidas no formato DD/MM/AAAA.", parent=pop)
                return
            if di > df:
                di, df = df, di
            self._date_start, self._date_end = di, df
            self._preset_label = "Personalizar"
            self.close_active_popups()
            if self._seg_bar is not None:
                try:
                    self._seg_bar.set_active("Personalizar")
                except Exception:
                    pass
            if self.admin_page is not None and hasattr(self.admin_page, "_render_header"):
                self.admin_page._render_header()
            self.refresh_data()

        btns = tk.Frame(wrap, bg=SCREEN_BG)
        btns.pack(fill="x", pady=(6, 0))
        tk.Button(btns, text="Cancelar", font=_get_font(9.5, "semibold"), bg="#FFFFFF", fg=TEXT_MAIN, relief="solid", bd=1, padx=14, pady=6, cursor="hand2", command=self.close_active_popups).pack(side="left")
        tk.Button(btns, text="Aplicar", font=_get_font(9.5, "bold"), bg=NAVY, fg="#FFFFFF", relief="flat", bd=0, padx=18, pady=7, cursor="hand2", command=_apply).pack(side="right")

    # ── Construção da UI ─────────────────────────────────────────────────────

    def _build_ui(self):
        outer = tk.Frame(self, bg=SCREEN_BG)
        outer.pack(fill="both", expand=True)

        self._sb = _ThinScrollbar(outer, bg=SCREEN_BG, width=9)
        self._vp = ViewportScroller(outer, bg=SCREEN_BG)
        self._sb.pack(side="right", fill="y", padx=(0, 3), pady=6)
        self._vp.pack(side="left", fill="both", expand=True)
        self._vp.configure(yscrollcommand=self._sb.set)
        self._sb._cmd = self._vp.yview
        self._cv = self._vp

        box = tk.Frame(self._vp.body, bg=SCREEN_BG)
        box.pack(side="top", fill="x", expand=True, padx=(16, 10), pady=(12, 20))

        self._main_view = tk.Frame(box, bg=SCREEN_BG)
        self._main_view.pack(fill="x")

        self._creds_view = tk.Frame(box, bg=SCREEN_BG)

        # ── 1. PARTE INICIAL: 4 Cards KPI Fiscais ────────────────────────────
        kpi_row = tk.Frame(self._main_view, bg=SCREEN_BG)
        kpi_row.pack(fill="x", pady=(0, 8))
        kpi_row.columnconfigure((0, 1, 2, 3), weight=1, uniform="cnt_kpi")

        self._kpi_cards: list[dict] = []
        kpi_defs = [
            ("NFC-E AUTORIZADAS", "0", "No período selecionado", NAVY, False),
            ("FATURAMENTO FISCAL", "R$ 0,00", "0 de 0 vendas com NFC-e", EMERALD, False),
            ("CANCELADAS / REJEITADAS", "0 / 0", "Contingência e rejeições", AMBER, False),
            ("LIMITE ANUAL MEI (R$ 81 MIL)", "0,0%", "Base anual", TEXT_MAIN, True),
        ]
        for col_i, (tit, init_v, init_s, v_fg, has_bar) in enumerate(kpi_defs):
            kc = self._make_fast_card(kpi_row, height=122)
            kc.grid(row=0, column=col_i, sticky="ew", padx=(0, 6 if col_i < 3 else 0))
            id_t = kc.create_text(0, 0, text=tit, font=_get_font(8.8, "bold"), fill="#475569", anchor="w")
            id_v = kc.create_text(0, 0, text=init_v, font=_get_font(18.0, "bold"), fill=v_fg, anchor="w")
            id_s = kc.create_text(0, 0, text=init_s, font=_get_font(8.4), fill=TEXT_MUTED, anchor="w")
            bar_bg = kc.create_rectangle(0, 0, 1, 1, fill="#E2E8F0", outline="") if has_bar else None
            bar_fg = kc.create_rectangle(0, 0, 1, 1, fill="#16A34A", outline="") if has_bar else None
            meta = {"cv": kc, "id_t": id_t, "id_v": id_v, "id_s": id_s, "bar_bg": bar_bg, "bar_fg": bar_fg, "pct": 0.0}

            def _make_kpi_hook(m_ref):
                def _rel(bx0, by0, bw, bh, _fast):
                    px = bx0 + 14
                    rx = bx0 + bw - 14
                    m_ref["cv"].coords(m_ref["id_t"], px, by0 + 18)
                    m_ref["cv"].coords(m_ref["id_v"], px, by0 + 48)
                    if m_ref["bar_bg"] is not None:
                        m_ref["cv"].coords(m_ref["id_s"], px, by0 + 74)
                        by_b1 = by0 + 92
                        by_b2 = by_b1 + 7
                        m_ref["cv"].coords(m_ref["bar_bg"], px, by_b1, rx, by_b2)
                        frac = max(0.0, min(1.0, float(m_ref.get("pct", 0.0)) / 100.0))
                        fill_x = px + max(0, int(round((rx - px) * frac)))
                        m_ref["cv"].coords(m_ref["bar_fg"], px, by_b1, fill_x, by_b2)
                    else:
                        m_ref["cv"].coords(m_ref["id_s"], px, by0 + 80)
                    m_ref["cv"].itemconfigure(m_ref["id_s"], width=max(100, bw - 28))
                return _rel

            kc._fc_relayout_hook = _make_kpi_hook(meta)
            self._kpi_cards.append(meta)

        # ── 2. Miolo 2 Colunas (estilo Finanças): DRE NFC-e (esq) | Documentos (dir) ─
        self._mid_row = tk.Frame(self._main_view, bg=SCREEN_BG)
        self._mid_row.pack(fill="x")
        self._mid_row.columnconfigure(0, weight=41, uniform="cnt_mid")
        self._mid_row.columnconfigure(1, weight=59, uniform="cnt_mid")
        self._mid_row.rowconfigure(0, weight=1)

        # ── 3. Botões de Acesso Rápido no fim da página (direto no fundo) ────
        self._access_bar = tk.Canvas(self._main_view, width=10, height=44, bg=SCREEN_BG, bd=0, highlightthickness=0)
        self._access_bar.pack(fill="x", pady=(10, 4))
        ac = self._access_bar

        bw_cred, bw_tst, bw_emp, bw_prod = 196, 138, 144, 124
        bh_ac = 36
        self._im_cred_n = self._pill_photo(bw_cred, bh_ac, 9, NAVY, None)
        self._im_cred_h = self._pill_photo(bw_cred, bh_ac, 9, "#162B4E", None)
        self._im_tst_n = self._pill_photo(bw_tst, bh_ac, 9, "#FFFFFF", "#CBD5E1")
        self._im_tst_h = self._pill_photo(bw_tst, bh_ac, 9, "#F1F5F9", "#CBD5E1")
        self._im_emp_n = self._pill_photo(bw_emp, bh_ac, 9, "#FFFFFF", "#CBD5E1")
        self._im_emp_h = self._pill_photo(bw_emp, bh_ac, 9, "#F1F5F9", "#CBD5E1")
        self._im_prd_n = self._pill_photo(bw_prod, bh_ac, 9, "#FFFFFF", "#CBD5E1")
        self._im_prd_h = self._pill_photo(bw_prod, bh_ac, 9, "#F1F5F9", "#CBD5E1")

        self._id_ac_cred_bg = ac.create_image(0, 0, image=self._im_cred_n, anchor="nw")
        self._id_ac_cred_tx = ac.create_text(0, 0, text="Credenciais IE, CSC & A1", font=_get_font(8.9, "bold"), fill="#FFFFFF", anchor="center")
        self._id_ac_tst_bg = ac.create_image(0, 0, image=self._im_tst_n, anchor="nw")
        self._id_ac_tst_tx = ac.create_text(0, 0, text="Testar SEFAZ-RJ", font=_get_font(8.9, "semibold"), fill=TEXT_MAIN, anchor="center")
        self._id_ac_emp_bg = ac.create_image(0, 0, image=self._im_emp_n, anchor="nw")
        self._id_ac_emp_tx = ac.create_text(0, 0, text="Dados da Empresa", font=_get_font(8.9, "semibold"), fill=TEXT_MAIN, anchor="center")
        self._id_ac_prd_bg = ac.create_image(0, 0, image=self._im_prd_n, anchor="nw")
        self._id_ac_prd_tx = ac.create_text(0, 0, text="NCM Produtos", font=_get_font(8.9, "semibold"), fill=TEXT_MAIN, anchor="center")

        ac_hits: dict[str, tuple[int, int, int, int]] = {}
        ac_hov = {"key": None}

        def _relayout_ac(ev=None):
            if not ac.winfo_exists():
                return
            bw = int((ev.width if ev is not None else ac.winfo_width()) or 0)
            bh = int((ev.height if ev is not None else ac.winfo_height()) or 44)
            if bw < 80:
                return
            px = 6
            cy = bh / 2.0
            by_b = int(round(cy - bh_ac / 2.0))

            x_crd = px
            x_tst = x_crd + bw_cred + 8
            x_emp = x_tst + bw_tst + 8
            x_prd = x_emp + bw_emp + 8

            ac.coords(self._id_ac_cred_bg, x_crd, by_b)
            ac.coords(self._id_ac_cred_tx, x_crd + bw_cred / 2.0, cy)
            ac_hits["cred"] = (x_crd, by_b, x_crd + bw_cred, by_b + bh_ac)

            ac.coords(self._id_ac_tst_bg, x_tst, by_b)
            ac.coords(self._id_ac_tst_tx, x_tst + bw_tst / 2.0, cy)
            ac_hits["test"] = (x_tst, by_b, x_tst + bw_tst, by_b + bh_ac)

            ac.coords(self._id_ac_emp_bg, x_emp, by_b)
            ac.coords(self._id_ac_emp_tx, x_emp + bw_emp / 2.0, cy)
            ac_hits["empresa"] = (x_emp, by_b, x_emp + bw_emp, by_b + bh_ac)

            ac.coords(self._id_ac_prd_bg, x_prd, by_b)
            ac.coords(self._id_ac_prd_tx, x_prd + bw_prod / 2.0, cy)
            ac_hits["produtos"] = (x_prd, by_b, x_prd + bw_prod, by_b + bh_ac)

        ac._relayout_bar = _relayout_ac
        ac.bind("<Configure>", _relayout_ac)

        def _ac_motion(ev):
            hov = None
            for kb, (x1, y1, x2, y2) in ac_hits.items():
                if x1 <= ev.x <= x2 and y1 <= ev.y <= y2:
                    hov = kb
                    break
            if hov != ac_hov["key"]:
                ac_hov["key"] = hov
                ac.configure(cursor="hand2" if hov else "")
                ac.itemconfigure(self._id_ac_cred_bg, image=self._im_cred_h if hov == "cred" else self._im_cred_n)
                ac.itemconfigure(self._id_ac_tst_bg, image=self._im_tst_h if hov == "test" else self._im_tst_n)
                ac.itemconfigure(self._id_ac_emp_bg, image=self._im_emp_h if hov == "empresa" else self._im_emp_n)
                ac.itemconfigure(self._id_ac_prd_bg, image=self._im_prd_h if hov == "produtos" else self._im_prd_n)

        def _ac_click(ev):
            for kb, (x1, y1, x2, y2) in ac_hits.items():
                if x1 <= ev.x <= x2 and y1 <= ev.y <= y2:
                    if kb == "cred":
                        self._toggle_fiscal_cfg()
                    elif kb == "test":
                        self._run_sefaz_test()
                    elif kb == "empresa":
                        self._go_to_config_empresa()
                    elif kb == "produtos":
                        self._go_to_produtos()
                    return

        ac.bind("<Motion>", _ac_motion)
        ac.bind("<Leave>", lambda _e: _ac_motion(type("E", (), {"x": -1, "y": -1})()))
        ac.bind("<Button-1>", _ac_click)

        # ── Sub-página interna de Credenciais NFC-e (substitui _main_view) ────
        self._cfg_card = self._make_fast_card(self._creds_view, height=520)
        self._cfg_card.pack(fill="x")
        self._build_fiscal_creds_card(self._cfg_card)

        # Card Esquerdo: Resumo Fiscal & Contábil (DRE Fiscal)
        self._dre_card = self._make_fast_card(self._mid_row, height=604)
        self._dre_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        dc = self._dre_card

        self._id_dc_title = dc.create_text(0, 0, text="Resumo das Notas Fiscais (NFC-e)", font=_get_font(11.0, "bold"), fill=TEXT_MAIN, anchor="w")
        self._id_dc_sub = dc.create_text(
            0, 0,
            text="Emissões por ambiente, cobertura fiscal, formas de pagamento (tPag) e teto MEI",
            font=_get_font(8.8),
            fill=TEXT_MUTED,
            anchor="w",
        )
        self._cv_dre = tk.Canvas(dc, width=10, height=510, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._cv_dre.bind("<Configure>", lambda e: self._draw_dre(force=False, new_w=e.width))

        def _relayout_dc(bx0, by0, bw, bh, _fast):
            px = bx0 + 14
            usable = max(240, bw - 28)
            dc.coords(self._id_dc_title, px, by0 + 18)
            dc.coords(self._id_dc_sub, px, by0 + 38)
            dc.itemconfigure(self._id_dc_sub, width=usable)
            self._cv_dre.place(x=px, y=by0 + 56, width=usable, height=max(420, bh - 62))

        dc._fc_relayout_hook = _relayout_dc

        # Card Direito: Documentos Fiscais Emitidos (NFC-e Modelo 65)
        self._tbl_card = self._make_fast_card(self._mid_row, height=604)
        self._tbl_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        tc = self._tbl_card

        self._id_tc_title = tc.create_text(0, 0, text="Documentos Fiscais (NFC-e)", font=_get_font(11.0, "bold"), fill=TEXT_MAIN, anchor="w")
        self._id_tc_sub = tc.create_text(0, 0, text="0 documento(s)", font=_get_font(8.8), fill=TEXT_MUTED, anchor="w")

        self._search_entry = _RoundedEntry(
            tc,
            placeholder="Buscar nº nota, chave, cliente...",
            initial="",
            height=36,
            radius=9,
            bg_outer="#FFFFFF",
            on_change=lambda v: self._on_filter_search(v),
        )
        self._sel_amb = _RoundedSelect(
            tc,
            options=[
                ("todos", "Ambiente: Todos"),
                ("producao", "Produção"),
                ("homologacao", "Homologação"),
            ],
            selected_key="todos",
            height=36,
            radius=9,
            bg_outer="#FFFFFF",
            on_change=lambda k: self._on_filter_amb(k),
        )
        self._sel_status = _RoundedSelect(
            tc,
            options=[
                ("todos", "Status: Todos"),
                ("autorizada", "Autorizada"),
                ("cancelada", "Cancelada"),
                ("rejeitada", "Rejeitada"),
            ],
            selected_key="todos",
            height=36,
            radius=9,
            bg_outer="#FFFFFF",
            on_change=lambda k: self._on_filter_status(k),
        )
        self._selects.extend([self._sel_amb, self._sel_status])

        bw_csv, bw_zip, bh_ex = 104, 148, 34
        self._im_csv_n = self._pill_photo(bw_csv, bh_ex, 9, "#FFFFFF", "#CBD5E1")
        self._im_csv_h = self._pill_photo(bw_csv, bh_ex, 9, "#F1F5F9", "#CBD5E1")
        self._im_zip_n = self._pill_photo(bw_zip, bh_ex, 9, EMERALD, None)
        self._im_zip_h = self._pill_photo(bw_zip, bh_ex, 9, "#166534", None)
        self._id_csv_bg = tc.create_image(0, 0, image=self._im_csv_n, anchor="nw")
        self._id_csv_tx = tc.create_text(0, 0, text="Exportar CSV", font=_get_font(8.8, "semibold"), fill=TEXT_MAIN, anchor="center")
        self._id_zip_bg = tc.create_image(0, 0, image=self._im_zip_n, anchor="nw")
        self._id_zip_tx = tc.create_text(0, 0, text="Baixar XMLs (.zip)", font=_get_font(8.8, "bold"), fill="#FFFFFF", anchor="center")

        self._rows_cv = tk.Canvas(tc, width=10, height=440, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._rows_cv.bind("<Configure>", lambda _e: self._draw_table_rows())
        self._rows_cv.bind("<Motion>", self._on_table_motion)
        self._rows_cv.bind("<Leave>", lambda _e: self._rows_cv.configure(cursor=""))
        self._rows_cv.bind("<Button-1>", self._on_table_click)

        tc_hits: dict[str, tuple[int, int, int, int]] = {}
        tc_hov = {"key": None}

        def _relayout_tc(bx0, by0, bw, bh, _fast):
            px = bx0 + 14
            rx = bx0 + bw - 14
            usable = max(320, bw - 28)

            # Botões Exportar CSV + Baixar XMLs (.zip) no topo direito
            x_zip = rx - bw_zip
            x_csv = x_zip - 8 - bw_csv
            by_top = by0 + 10
            tc.coords(self._id_csv_bg, x_csv, by_top)
            tc.coords(self._id_csv_tx, x_csv + bw_csv / 2.0, by_top + bh_ex / 2.0)
            tc_hits["csv"] = (x_csv, by_top, x_csv + bw_csv, by_top + bh_ex)

            tc.coords(self._id_zip_bg, x_zip, by_top)
            tc.coords(self._id_zip_tx, x_zip + bw_zip / 2.0, by_top + bh_ex / 2.0)
            tc_hits["zip"] = (x_zip, by_top, x_zip + bw_zip, by_top + bh_ex)

            tc.coords(self._id_tc_title, px, by0 + 18)
            tc.itemconfigure(self._id_tc_title, width=max(140, x_csv - px - 10))
            tc.coords(self._id_tc_sub, px, by0 + 38)
            tc.itemconfigure(self._id_tc_sub, width=max(160, x_csv - px - 10))

            # Linha de filtros: Busca + Ambiente + Status
            ry1 = by0 + 58
            w_amb = max(148, min(176, int(usable * 0.30)))
            w_st = max(134, min(160, int(usable * 0.27)))
            w_srch = max(120, usable - w_amb - w_st - 16)
            self._search_entry.place(x=px, y=ry1, width=w_srch, height=36)
            self._sel_amb.place(x=px + w_srch + 8, y=ry1, width=w_amb, height=36)
            self._sel_status.place(x=px + w_srch + 8 + w_amb + 8, y=ry1, width=w_st, height=36)

            self._rows_cv.place(x=px, y=ry1 + 46, width=usable, height=max(320, bh - 110))

        tc._fc_relayout_hook = _relayout_tc

        def _tc_motion(ev):
            hov = None
            for kb, (x1, y1, x2, y2) in tc_hits.items():
                if x1 <= ev.x <= x2 and y1 <= ev.y <= y2:
                    hov = kb
                    break
            if hov != tc_hov["key"]:
                tc_hov["key"] = hov
                tc.configure(cursor="hand2" if hov else "")
                tc.itemconfigure(self._id_csv_bg, image=self._im_csv_h if hov == "csv" else self._im_csv_n)
                tc.itemconfigure(self._id_zip_bg, image=self._im_zip_h if hov == "zip" else self._im_zip_n)

        def _tc_click(ev):
            for kb, (x1, y1, x2, y2) in tc_hits.items():
                if x1 <= ev.x <= x2 and y1 <= ev.y <= y2:
                    if kb == "csv":
                        self.export_csv()
                    elif kb == "zip":
                        self.export_pacote()
                    return

        tc.bind("<Motion>", _tc_motion)
        tc.bind("<Leave>", lambda _e: _tc_motion(type("E", (), {"x": -1, "y": -1})()))
        tc.bind("<Button-1>", _tc_click)

        # Rolagem por roda do mouse
        top_win = self.winfo_toplevel()
        mw_state = {"bind_id": None}

        def _on_wheel(ev):
            try:
                if not self._vp.winfo_exists() or not self._vp.winfo_ismapped():
                    return
                for s in self._selects:
                    if getattr(s, "_open", False):
                        return
                rx, ry = self._vp.winfo_rootx(), self._vp.winfo_rooty()
                rw, rh = self._vp.winfo_width(), self._vp.winfo_height()
                if rx <= ev.x_root <= rx + rw and ry <= ev.y_root <= ry + rh:
                    if scroll_canvas_wheel(self._vp, ev, step_scale=0.45, sync_idle=False):
                        return "break"
            except Exception:
                pass

        def _attach_mw(_e=None):
            if mw_state["bind_id"] is None:
                try:
                    mw_state["bind_id"] = top_win.bind("<MouseWheel>", _on_wheel, add="+")
                except Exception:
                    pass

        def _detach_mw(_e=None):
            if mw_state["bind_id"] is not None:
                try:
                    top_win.unbind("<MouseWheel>", mw_state["bind_id"])
                except Exception:
                    pass
                mw_state["bind_id"] = None

        for w_sc in (self._vp, self._vp.body, box, self._main_view, self._creds_view, self._cfg_card, self._mid_row, self._dre_card, self._tbl_card, self._cv_dre, self._rows_cv, self._access_bar):
            try:
                w_sc.bind("<MouseWheel>", _on_wheel, add="+")
            except Exception:
                pass
        self._vp.bind("<Map>", _attach_mw, add="+")
        self._vp.bind("<Unmap>", _detach_mw, add="+")
        self._vp.bind("<Destroy>", _detach_mw, add="+")
        _attach_mw()

    # ── Painel Interno de Credenciais NFC-e (IE, CSC & Certificado A1) ─────────

    def _build_fiscal_creds_card(self, fc_cv: tk.Canvas):
        emp = get_empresa_config()
        fisc = get_fiscal_config()
        cert_cfg = get_local_cert_config()

        f_lbl = _get_font(9.0, "bold")
        f_sec = _get_font(9.5, "bold")
        f_btn_b = _get_font(9.0, "bold")
        f_btn_s = _get_font(9.0, "semibold")

        id_t = fc_cv.create_text(0, 0, text="Credenciais NFC-e (SEFAZ-RJ · MEI CRT = 4)", font=_get_font(11.0, "bold"), fill=TEXT_MAIN, anchor="w")
        id_s = fc_cv.create_text(
            0, 0,
            text="Preencha Inscrição Estadual, CSC e Certificado e-CNPJ A1 (.pfx) quando disponíveis. Salvo exclusivamente para NFC-e.",
            font=_get_font(8.8),
            fill=TEXT_MUTED,
            anchor="w",
        )
        id_div1 = fc_cv.create_line(0, 0, 1, 0, fill="#EDE9E1", width=1)

        state = {
            "ambiente": fisc.get("ambiente") or "homologacao",
            "csc_id_homolog": str(fisc.get("csc_id_homolog") or ""),
            "csc_homolog": str(fisc.get("csc_homolog") or ""),
            "csc_id_prod": str(fisc.get("csc_id_prod") or ""),
            "csc_prod": str(fisc.get("csc_prod") or ""),
            "show_pwd": False,
        }

        lbls: dict[str, int] = {}
        ents: dict[str, _RoundedEntry] = {}
        f_defs = [
            ("ie", "Inscrição Estadual (IE)", "Aguardando JUCERJA...", fisc.get("ie") or "", ""),
            ("razao_social", "Razão Social (CCMEI)", "Ex.: 49.989.738 NOME COMPLETO", fisc.get("razao_social") or "", ""),
            ("codigo_municipio_ibge", "Cód. IBGE (RJ)", "3304557", fisc.get("codigo_municipio_ibge") or "3304557", ""),
            ("serie_nfce", "Série NFC-e", "1", str(fisc.get("serie_nfce") or 1), ""),
            ("proximo_numero_nfce", "Próximo Nº", "1", str(fisc.get("proximo_numero_nfce") or 1), ""),
            ("csc_id", "ID Token CSC (Homolog.)", "Ex.: 000001", state["csc_id_homolog"] if state["ambiente"] == "homologacao" else state["csc_id_prod"], ""),
            ("csc_token", "Código CSC (Token SEFAZ-RJ)", "Código alfanumérico gerado no Portal DF-e", state["csc_homolog"] if state["ambiente"] == "homologacao" else state["csc_prod"], ""),
            ("cert_path", "Arquivo (.pfx / .p12)", "Selecione o arquivo .pfx quando emitir o A1", cert_cfg.get("cert_path") or "", ""),
            ("cert_password", "Senha do certificado", "Senha do arquivo .pfx", cert_cfg.get("cert_password") or "", "•"),
        ]
        for fk, flbl, fph, finit, fshow in f_defs:
            lbls[fk] = fc_cv.create_text(0, 0, text=flbl, font=f_lbl, fill=TEXT_MAIN, anchor="w")
            ents[fk] = _RoundedEntry(
                fc_cv,
                placeholder=fph,
                initial=str(finit),
                height=36,
                radius=9,
                bg_outer="#FFFFFF",
                show=fshow,
            )

        lbls["ambiente"] = fc_cv.create_text(0, 0, text="Ambiente SEFAZ-RJ", font=f_lbl, fill=TEXT_MAIN, anchor="w")

        def _sync_csc(env_k: str):
            cid = ents["csc_id"].get().strip()
            ctk = ents["csc_token"].get().strip()
            if env_k == "producao":
                state["csc_id_prod"] = cid
                state["csc_prod"] = ctk
            else:
                state["csc_id_homolog"] = cid
                state["csc_homolog"] = ctk

        def _on_amb_chg(new_k: str):
            _sync_csc(state["ambiente"])
            state["ambiente"] = new_k or "homologacao"
            is_prod = state["ambiente"] == "producao"
            fc_cv.itemconfigure(lbls["csc_id"], text="ID Token CSC (Produção)" if is_prod else "ID Token CSC (Homolog.)")
            ents["csc_id"].set(state["csc_id_prod"] if is_prod else state["csc_id_homolog"])
            ents["csc_token"].set(state["csc_prod"] if is_prod else state["csc_homolog"])

        sel_amb = _RoundedSelect(
            fc_cv,
            options=[
                ("homologacao", "Homologação (Testes · Sem validade)"),
                ("producao", "Produção (Validade Fiscal)"),
            ],
            selected_key=state["ambiente"],
            height=36,
            radius=9,
            bg_outer="#FFFFFF",
            on_change=_on_amb_chg,
        )
        self._selects.append(sel_amb)
        self._cfg_controls = list(ents.values()) + [sel_amb]

        pk_w, pk_h = 128, 36
        ey_w, ey_h = 84, 36
        sv_w, sv_h = 192, 36
        ts_w, ts_h = 216, 36
        cl_w, cl_h = 166, 36

        im_pk_n = self._pill_photo(pk_w, pk_h, 9, "#F8FAFC", "#CBD5E1")
        im_pk_h = self._pill_photo(pk_w, pk_h, 9, "#EFF6FF", "#93C5FD")
        im_ey_n = self._pill_photo(ey_w, ey_h, 9, "#F8FAFC", "#CBD5E1")
        im_ey_h = self._pill_photo(ey_w, ey_h, 9, "#F1F5F9", "#94A3B8")
        im_sv_n = self._pill_photo(sv_w, sv_h, 9, NAVY, None)
        im_sv_h = self._pill_photo(sv_w, sv_h, 9, "#162B4E", None)
        im_ts_n = self._pill_photo(ts_w, ts_h, 9, "#FFFFFF", "#CBD5E1")
        im_ts_h = self._pill_photo(ts_w, ts_h, 9, "#F1F5F9", "#CBD5E1")
        im_cl_n = self._pill_photo(cl_w, cl_h, 9, "#FFFFFF", "#CBD5E1")
        im_cl_h = self._pill_photo(cl_w, cl_h, 9, "#F1F5F9", "#CBD5E1")
        fc_cv._cfg_imgs = (im_pk_n, im_pk_h, im_ey_n, im_ey_h, im_sv_n, im_sv_h, im_ts_n, im_ts_h, im_cl_n, im_cl_h)

        id_badge_bg = fc_cv.create_image(0, 0, anchor="ne")
        id_badge_tx = fc_cv.create_text(0, 0, text="", font=_get_font(8.3, "bold"), fill="#92400E", anchor="center")

        id_pk_bg = fc_cv.create_image(0, 0, image=im_pk_n, anchor="nw")
        id_pk_tx = fc_cv.create_text(0, 0, text="Selecionar .pfx", font=f_btn_s, fill=TEXT_MAIN, anchor="center")
        id_ey_bg = fc_cv.create_image(0, 0, image=im_ey_n, anchor="nw")
        id_ey_tx = fc_cv.create_text(0, 0, text="Mostrar", font=f_btn_s, fill="#334155", anchor="center")

        id_div2 = fc_cv.create_line(0, 0, 1, 0, fill="#EDE9E1", width=1)
        id_sec2 = fc_cv.create_text(0, 0, text="Certificado Digital A1", font=f_sec, fill=TEXT_MAIN, anchor="w")

        id_sv_bg = fc_cv.create_image(0, 0, image=im_sv_n, anchor="nw")
        id_sv_tx = fc_cv.create_text(0, 0, text="Salvar Credenciais NFC-e", font=f_btn_b, fill="#FFFFFF", anchor="center")
        id_ts_bg = fc_cv.create_image(0, 0, image=im_ts_n, anchor="nw")
        id_ts_tx = fc_cv.create_text(0, 0, text="Testar Certificado & SEFAZ-RJ", font=f_btn_s, fill=TEXT_MAIN, anchor="center")
        id_cl_bg = fc_cv.create_image(0, 0, image=im_cl_n, anchor="nw")
        id_cl_tx = fc_cv.create_text(0, 0, text="Voltar ao Resumo", font=f_btn_s, fill=TEXT_MAIN, anchor="center")
        id_msg = fc_cv.create_text(0, 0, text="", font=_get_font(8.8, "semibold"), fill="#15803D", anchor="w")

        hits: dict[str, tuple[int, int, int, int]] = {}
        hov_st = {"key": None}
        badge_geo = {"x": 0, "y": 0}

        def _refresh_creds_badge():
            if not fc_cv.winfo_exists():
                return
            _sync_csc(state["ambiente"])
            f_cur = {
                "ie": ents["ie"].get().strip(),
                "ambiente": state["ambiente"],
                "csc_id_homolog": state["csc_id_homolog"],
                "csc_homolog": state["csc_homolog"],
                "csc_id_prod": state["csc_id_prod"],
                "csc_prod": state["csc_prod"],
            }
            sm_c = get_fiscal_readiness_summary(get_empresa_config(), f_cur, {"cert_path": ents["cert_path"].get().strip()})
            txt_b = sm_c["badge_text"]
            bw_b = max(144, min(252, len(txt_b) * 7 + 24))
            if sm_c.get("badge_kind") == "ok" and sm_c.get("ambiente") == "producao":
                b_bg, b_bd, b_fg = "#DCFCE7", "#86EFAC", "#15803D"
            elif sm_c.get("badge_kind") == "ok":
                b_bg, b_bd, b_fg = "#EFF6FF", "#93C5FD", BLUE
            else:
                b_bg, b_bd, b_fg = "#FEF3C7", "#FDE68A", "#92400E"
            im_b = self._pill_photo(bw_b, 26, 13, b_bg, b_bd)
            fc_cv._badge_ref = im_b
            fc_cv.itemconfigure(id_badge_bg, image=im_b)
            fc_cv.itemconfigure(id_badge_tx, text=txt_b, fill=b_fg)
            if badge_geo["x"] > 0:
                fc_cv.coords(id_badge_bg, badge_geo["x"], badge_geo["y"])
                fc_cv.coords(id_badge_tx, badge_geo["x"] - bw_b / 2.0, badge_geo["y"] + 13)

        def _relayout_cfg(bx0, by0, bw, bh, _fast):
            px = bx0 + 16
            rx = bx0 + bw - 16
            usable = max(320, bw - 32)
            gap = 10 if usable < 520 else 14

            fc_cv.coords(id_t, px, by0 + 20)
            badge_geo["x"] = rx
            badge_geo["y"] = by0 + 10
            _refresh_creds_badge()
            fc_cv.coords(id_s, px, by0 + 44)
            fc_cv.itemconfigure(id_s, width=max(220, usable - 220))
            d1_y = by0 + 66
            fc_cv.coords(id_div1, px, d1_y, rx, d1_y)

            w_ie = max(110, int(round(usable * 0.25)))
            w_ib = max(92, int(round(usable * 0.19)))
            w_rz = max(140, usable - w_ie - w_ib - 2 * gap)
            r1_y = d1_y + 14
            fc_cv.coords(lbls["ie"], px, r1_y)
            ents["ie"].place(x=px, y=r1_y + 12, width=w_ie, height=36)
            fc_cv.coords(lbls["razao_social"], px + w_ie + gap, r1_y)
            ents["razao_social"].place(x=px + w_ie + gap, y=r1_y + 12, width=w_rz, height=36)
            fc_cv.coords(lbls["codigo_municipio_ibge"], px + w_ie + gap + w_rz + gap, r1_y)
            ents["codigo_municipio_ibge"].place(x=px + w_ie + gap + w_rz + gap, y=r1_y + 12, width=w_ib, height=36)

            r2_y = r1_y + 66
            w_am = max(210, int(round(usable * 0.48)))
            w_sr = max(90, int(round(usable * 0.24)))
            w_nm = max(96, usable - w_am - w_sr - 2 * gap)
            fc_cv.coords(lbls["ambiente"], px, r2_y)
            sel_amb.place(x=px, y=r2_y + 12, width=w_am, height=36)
            xs = px + w_am + gap
            fc_cv.coords(lbls["serie_nfce"], xs, r2_y)
            ents["serie_nfce"].place(x=xs, y=r2_y + 12, width=w_sr, height=36)
            xn = xs + w_sr + gap
            fc_cv.coords(lbls["proximo_numero_nfce"], xn, r2_y)
            ents["proximo_numero_nfce"].place(x=xn, y=r2_y + 12, width=w_nm, height=36)

            r2b_y = r2_y + 66
            w_ci = max(130, int(round(usable * 0.28)))
            w_ct = max(200, usable - w_ci - gap)
            fc_cv.coords(lbls["csc_id"], px, r2b_y)
            ents["csc_id"].place(x=px, y=r2b_y + 12, width=w_ci, height=36)
            xt = px + w_ci + gap
            fc_cv.coords(lbls["csc_token"], xt, r2b_y)
            ents["csc_token"].place(x=xt, y=r2b_y + 12, width=w_ct, height=36)

            d2_y = r2b_y + 66
            fc_cv.coords(id_div2, px, d2_y, rx, d2_y)
            fc_cv.coords(id_sec2, px, d2_y + 18)

            r3_y = d2_y + 38
            w_lb = max(200, int(round((usable - gap) * 0.58)))
            w_rb = max(160, usable - w_lb - gap)
            xrb = px + w_lb + gap

            fc_cv.coords(lbls["cert_path"], px, r3_y)
            w_cp = max(90, w_lb - pk_w - 8)
            ents["cert_path"].place(x=px, y=r3_y + 12, width=w_cp, height=36)
            xpk = px + w_cp + 8
            fc_cv.coords(id_pk_bg, xpk, r3_y + 12)
            fc_cv.coords(id_pk_tx, xpk + pk_w / 2.0, r3_y + 12 + pk_h / 2.0)
            hits["pick"] = (xpk, r3_y + 12, xpk + pk_w, r3_y + 12 + pk_h)

            fc_cv.coords(lbls["cert_password"], xrb, r3_y)
            w_pw = max(72, w_rb - ey_w - 8)
            ents["cert_password"].place(x=xrb, y=r3_y + 12, width=w_pw, height=36)
            xey = xrb + w_pw + 8
            fc_cv.coords(id_ey_bg, xey, r3_y + 12)
            fc_cv.coords(id_ey_tx, xey + ey_w / 2.0, r3_y + 12 + ey_h / 2.0)
            hits["pwd"] = (xey, r3_y + 12, xey + ey_w, r3_y + 12 + ey_h)

            by_b = r3_y + 68
            fc_cv.coords(id_sv_bg, px, by_b)
            fc_cv.coords(id_sv_tx, px + sv_w / 2.0, by_b + sv_h / 2.0)
            hits["save"] = (px, by_b, px + sv_w, by_b + sv_h)

            x_ts = px + sv_w + 10
            fc_cv.coords(id_ts_bg, x_ts, by_b)
            fc_cv.coords(id_ts_tx, x_ts + ts_w / 2.0, by_b + ts_h / 2.0)
            hits["test_sefaz"] = (x_ts, by_b, x_ts + ts_w, by_b + ts_h)

            x_cl = rx - cl_w
            fc_cv.coords(id_cl_bg, x_cl, by_b)
            fc_cv.coords(id_cl_tx, x_cl + cl_w / 2.0, by_b + cl_h / 2.0)
            hits["close"] = (x_cl, by_b, x_cl + cl_w, by_b + cl_h)

            fc_cv.coords(id_msg, px, by_b + sv_h + 18)
            fc_cv.itemconfigure(id_msg, width=usable)

        fc_cv._fc_relayout_hook = _relayout_cfg

        def _pick():
            fp = filedialog.askopenfilename(
                parent=self.winfo_toplevel(),
                title="Selecionar Certificado Digital e-CNPJ A1 (.pfx / .p12)",
                filetypes=[("Certificado A1", "*.pfx *.p12"), ("Todos os arquivos", "*.*")],
            )
            if fp:
                ents["cert_path"].set(fp)
                fc_cv.itemconfigure(id_msg, text="Arquivo selecionado. Informe a senha e clique em Salvar.", fill=BLUE)

        def _pwd():
            state["show_pwd"] = not state["show_pwd"]
            ents["cert_password"].set_show("" if state["show_pwd"] else "•")
            fc_cv.itemconfigure(id_ey_tx, text="Ocultar" if state["show_pwd"] else "Mostrar")

        def _save():
            _sync_csc(state["ambiente"])
            payload = {
                "ie": ents["ie"].get().strip(),
                "razao_social": ents["razao_social"].get().strip(),
                "codigo_municipio_ibge": ents["codigo_municipio_ibge"].get().strip(),
                "municipio_ibge_nome": emp.get("cidade") or "Rio de Janeiro",
                "crt": "4",
                "ambiente": state["ambiente"],
                "serie_nfce": ents["serie_nfce"].get().strip(),
                "proximo_numero_nfce": ents["proximo_numero_nfce"].get().strip(),
                "csc_id_homolog": state["csc_id_homolog"],
                "csc_homolog": state["csc_homolog"],
                "csc_id_prod": state["csc_id_prod"],
                "csc_prod": state["csc_prod"],
                "ncm_padrao": "19059090",
                "cfop_padrao": "5102",
                "csosn_padrao": "102",
                "origem_padrao": "0",
                "unidade_trib_padrao": "UN",
            }
            saved = save_fiscal_config(payload)
            ents["ie"].set(saved.get("ie", ""))
            ents["razao_social"].set(saved.get("razao_social", ""))
            ents["codigo_municipio_ibge"].set(saved.get("codigo_municipio_ibge", "3304557"))
            ents["serie_nfce"].set(str(saved.get("serie_nfce", 1)))
            ents["proximo_numero_nfce"].set(str(saved.get("proximo_numero_nfce", 1)))

            cp = ents["cert_path"].get().strip()
            cpwd = ents["cert_password"].get()
            msg_out = "Credenciais NFC-e salvas e sincronizadas!"
            msg_col = "#15803D"
            if cp and os.path.exists(cp):
                res_c = install_certificate_pfx(cp, cpwd, copy_to_data_dir=True, sync_cloud=True)
                if res_c.get("ok"):
                    ents["cert_path"].set(res_c.get("cert_path") or cp)
                    msg_out = f"Salvo e sincronizado! Certificado válido até {res_c.get('valid_until')}."
                else:
                    save_local_cert_config(cp, cpwd)
                    msg_out = str(res_c.get("error") or "Confira a senha do .pfx.")
                    msg_col = DANGER
            elif cp:
                save_local_cert_config(cp, cpwd)
            else:
                save_local_cert_config("", "")

            fc_cv.itemconfigure(id_msg, text=msg_out, fill=msg_col)
            _refresh_creds_badge()
            self._sefaz_last_msg = ""
            self._sefaz_last_ok = None
            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(msg_out)

        def _load_creds_into_form():
            f_cur = get_fiscal_config()
            c_cur = get_local_cert_config()
            state["ambiente"] = f_cur.get("ambiente") or "homologacao"
            state["csc_id_homolog"] = str(f_cur.get("csc_id_homolog") or "")
            state["csc_homolog"] = str(f_cur.get("csc_homolog") or "")
            state["csc_id_prod"] = str(f_cur.get("csc_id_prod") or "")
            state["csc_prod"] = str(f_cur.get("csc_prod") or "")
            is_prod = state["ambiente"] == "producao"
            ents["ie"].set(f_cur.get("ie") or "")
            ents["razao_social"].set(f_cur.get("razao_social") or "")
            ents["codigo_municipio_ibge"].set(f_cur.get("codigo_municipio_ibge") or "3304557")
            ents["serie_nfce"].set(str(f_cur.get("serie_nfce") or 1))
            ents["proximo_numero_nfce"].set(str(f_cur.get("proximo_numero_nfce") or 1))
            fc_cv.itemconfigure(lbls["csc_id"], text="ID Token CSC (Produção)" if is_prod else "ID Token CSC (Homolog.)")
            ents["csc_id"].set(state["csc_id_prod"] if is_prod else state["csc_id_homolog"])
            ents["csc_token"].set(state["csc_prod"] if is_prod else state["csc_homolog"])
            ents["cert_path"].set(c_cur.get("cert_path") or "")
            ents["cert_password"].set(c_cur.get("cert_password") or "")
            sel_amb.set(state["ambiente"])
            _refresh_creds_badge()

        self._load_creds_into_form = _load_creds_into_form

        def _test_cred_sefaz():
            _sync_csc(state["ambiente"])
            payload = {
                "ie": ents["ie"].get().strip(),
                "razao_social": ents["razao_social"].get().strip(),
                "codigo_municipio_ibge": ents["codigo_municipio_ibge"].get().strip(),
                "crt": "4",
                "ambiente": state["ambiente"],
                "serie_nfce": ents["serie_nfce"].get().strip(),
                "proximo_numero_nfce": ents["proximo_numero_nfce"].get().strip(),
                "csc_id_homolog": state["csc_id_homolog"],
                "csc_homolog": state["csc_homolog"],
                "csc_id_prod": state["csc_id_prod"],
                "csc_prod": state["csc_prod"],
            }
            cp = ents["cert_path"].get().strip()
            cpwd = ents["cert_password"].get()
            fc_cv.itemconfigure(id_msg, text="Validando certificado A1 e consultando NFeStatusServico4 na SEFAZ-RJ...", fill=BLUE)

            def _worker():
                res = test_sefaz_rj_status(payload, cert_path=cp, cert_password=cpwd)

                def _apply():
                    if not fc_cv.winfo_exists():
                        return
                    ok = bool(res.get("ok"))
                    txt = str(res.get("message") or "Consulta finalizada.")
                    fc_cv.itemconfigure(id_msg, text=txt, fill="#15803D" if ok else AMBER)
                    self._sefaz_last_ok = ok
                    self._sefaz_last_msg = txt
                    if self._app and hasattr(self._app, "show_toast"):
                        self._app.show_toast(txt)

                try:
                    self.after(0, _apply)
                except Exception:
                    pass

            threading.Thread(target=_worker, daemon=True).start()

        def _motion(ev):
            hov = None
            for kb, (x1, y1, x2, y2) in hits.items():
                if x1 <= ev.x <= x2 and y1 <= ev.y <= y2:
                    hov = kb
                    break
            if hov != hov_st["key"]:
                hov_st["key"] = hov
                fc_cv.configure(cursor="hand2" if hov else "")
                fc_cv.itemconfigure(id_pk_bg, image=im_pk_h if hov == "pick" else im_pk_n)
                fc_cv.itemconfigure(id_ey_bg, image=im_ey_h if hov == "pwd" else im_ey_n)
                fc_cv.itemconfigure(id_sv_bg, image=im_sv_h if hov == "save" else im_sv_n)
                fc_cv.itemconfigure(id_ts_bg, image=im_ts_h if hov == "test_sefaz" else im_ts_n)
                fc_cv.itemconfigure(id_cl_bg, image=im_cl_h if hov == "close" else im_cl_n)

        def _click(ev):
            for kb, (x1, y1, x2, y2) in hits.items():
                if x1 <= ev.x <= x2 and y1 <= ev.y <= y2:
                    if kb == "pick":
                        _pick()
                    elif kb == "pwd":
                        _pwd()
                    elif kb == "save":
                        _save()
                    elif kb == "test_sefaz":
                        _test_cred_sefaz()
                    elif kb == "close":
                        self.close_creds_view()
                    return

        fc_cv.bind("<Motion>", _motion)
        fc_cv.bind("<Leave>", lambda _e: _motion(type("E", (), {"x": -1, "y": -1})()))
        fc_cv.bind("<Button-1>", _click)
        self._refresh_creds_badge = _refresh_creds_badge

    def is_creds_open(self) -> bool:
        return bool(self._cfg_open)

    def open_creds_view(self):
        if self._cfg_open:
            return
        self.close_active_popups()
        self._cfg_open = True
        self._main_view.pack_forget()
        self._creds_view.pack(fill="x")
        if hasattr(self, "_load_creds_into_form"):
            self._load_creds_into_form()
        elif hasattr(self, "_refresh_creds_badge"):
            self._refresh_creds_badge()
        if self.admin_page is not None and hasattr(self.admin_page, "_render_header"):
            self.admin_page._render_header()
        if hasattr(self._vp, "yview_moveto"):
            self._vp.yview_moveto(0.0)
        self.after(20, lambda: self.force_immediate_responsive_layout(fast_only=False))

    def close_creds_view(self):
        if not self._cfg_open:
            return
        self.close_active_popups()
        self._cfg_open = False
        self._creds_view.pack_forget()
        self._main_view.pack(fill="x")
        if self.admin_page is not None and hasattr(self.admin_page, "_render_header"):
            self.admin_page._render_header()
        if hasattr(self._vp, "yview_moveto"):
            self._vp.yview_moveto(0.0)
        self.after(20, lambda: self.force_immediate_responsive_layout(fast_only=False))

    def _toggle_fiscal_cfg(self, open_flag: bool | None = None):
        target = (not self._cfg_open) if open_flag is None else bool(open_flag)
        if target:
            self.open_creds_view()
        else:
            self.close_creds_view()

    # ── Atualização de Dados, DRE Fiscal & Tabela ────────────────────────────

    def _on_filter_search(self, val: str):
        self._search_text = str(val or "").strip()
        self._refresh_table_only()

    def _on_filter_amb(self, key: str):
        self._ambiente_filter = key or "todos"
        self.refresh_data()

    def _on_filter_status(self, key: str):
        self._status_filter = key or "todos"
        self._refresh_table_only()

    def refresh_data(self, only_if_changed: bool = False):
        emp = get_empresa_config()
        fisc = get_fiscal_config()
        cert = get_local_cert_config()
        sm = get_fiscal_readiness_summary(emp, fisc, cert)
        summary = get_contador_summary(
            date_start=self._date_start,
            date_end=self._date_end,
            ambiente=self._ambiente_filter,
        )
        self._last_summary = summary
        self._last_fisc = fisc
        self._rows_data = list_notas_fiscais(
            date_start=self._date_start,
            date_end=self._date_end,
            ambiente=self._ambiente_filter,
            status=self._status_filter,
            search=self._search_text,
        )

        # 1. 4 Cards KPI iniciais
        amb_txt = "Produção" if fisc.get("ambiente") == "producao" else "Homologação"
        v_pend = summary["vendas_pendentes_nfce"]
        v_tot = summary["vendas_periodo_qtd"]
        v_emit = max(0, v_tot - v_pend)

        k0, k1, k2, k3 = self._kpi_cards
        k0["cv"].itemconfigure(k0["id_v"], text=str(summary["autorizadas_qtd"]))
        k0["cv"].itemconfigure(k0["id_s"], text=f"No período ({amb_txt}) · Série {fisc.get('serie_nfce', 1)}")

        k1["cv"].itemconfigure(k1["id_v"], text=format_brl(summary["faturamento_fiscal"]))
        k1["cv"].itemconfigure(k1["id_s"], text=f"{v_emit} de {v_tot} vendas do período com NFC-e")

        k2["cv"].itemconfigure(k2["id_v"], text=f"{summary['canceladas_qtd']} / {summary['rejeitadas_qtd']}")
        k2["cv"].itemconfigure(k2["id_s"], text=f"Canceladas e rejeitadas ({amb_txt})")

        pct = summary["mei_pct"]
        k3["pct"] = pct
        bar_col = "#DC2626" if pct >= 90.0 else ("#D97706" if pct >= 70.0 else "#16A34A")
        k3["cv"].itemconfigure(k3["bar_fg"], fill=bar_col)
        k3["cv"].itemconfigure(k3["id_v"], text=f"{pct:.1f}%".replace(".", ","), fill=bar_col if pct >= 70.0 else TEXT_MAIN)
        k3["cv"].itemconfigure(k3["id_s"], text=f"{format_brl(summary['mei_base_ano'])} de {format_brl(MEI_LIMITE_ANUAL)}")
        for km in self._kpi_cards:
            km["cv"]._fc_paint(fast=False, force=True)

        # 2. Atualiza barra de botões no fundo
        if hasattr(self, "_access_bar") and hasattr(self._access_bar, "_relayout_bar"):
            self._access_bar._relayout_bar()

        # 3. DRE das Notas Fiscais + Tabela (subtítulo atualizado em _draw_table_rows)
        self._draw_dre(force=True)
        self._draw_table_rows()
        if hasattr(self._vp, "refresh_scrollregion"):
            self._vp.refresh_scrollregion()

    def _draw_dre(self, force: bool = True, new_w: int | None = None):
        cv = self._cv_dre
        if not cv.winfo_exists():
            return
        cur_w = int(new_w or cv.winfo_width() or 0)
        if cur_w < 80:
            return
        w = max(260, cur_w)
        if not force and w == self._last_dre_w:
            return
        self._last_dre_w = w
        cv.delete("all")

        s = self._last_summary or {}

        v_pdv = float(s.get("vendas_periodo_val") or 0.0)
        v_cob = float(s.get("vendas_cobertas_val") or 0.0)
        v_pend = float(s.get("vendas_pendentes_val") or 0.0)

        val_prod = float(s.get("producao_val") or 0.0)
        val_hom = float(s.get("homologacao_val") or 0.0)
        val_canc = float(s.get("canceladas_val") or 0.0)
        val_rej = float(s.get("rejeitadas_val") or 0.0)
        qtd_prod = int(s.get("producao_qtd") or 0)
        qtd_hom = int(s.get("homologacao_qtd") or 0)
        qtd_canc = int(s.get("canceladas_qtd") or 0)
        qtd_rej = int(s.get("rejeitadas_qtd") or 0)
        qtd_auth = int(s.get("autorizadas_qtd") or 0)
        xml_qtd = int(s.get("xml_salvos_qtd") or 0)
        cpf_qtd = int(s.get("com_cpf_qtd") or 0)

        p_din = float(s.get("pag_dinheiro") or 0.0)
        p_pix = float(s.get("pag_pix") or 0.0)
        p_car = float(s.get("pag_cartao") or 0.0)
        p_out = float(s.get("pag_outros") or 0.0)
        p_tot = round(p_din + p_pix + p_car + p_out, 2)

        fat_ano_nfce = float(s.get("faturamento_fiscal_ano") or 0.0)
        mei_lim = float(s.get("mei_limite_anual") or MEI_LIMITE_ANUAL)
        mei_rest = float(s.get("mei_restante") or max(0.0, mei_lim - fat_ano_nfce))

        # (label, valor_ou_texto, cor_valor, kind)
        linhas = [
            ("EMISSÕES DE NFC-e (MODELO 65 · PERÍODO)", None, NAVY, "sec"),
            (f"(+) Autorizadas Produção ({qtd_prod})", val_prod, EMERALD, "item"),
            (f"(+) Autorizadas Homologação ({qtd_hom})", val_hom, BLUE if val_hom > 0 else TEXT_MUTED, "item"),
            (f"(-) Canceladas ({qtd_canc})", -val_canc, AMBER if val_canc > 0 else TEXT_MUTED, "item"),
            (f"(-) Rejeitadas SEFAZ ({qtd_rej})", -val_rej, DANGER if val_rej > 0 else TEXT_MUTED, "item"),
            (f"(=) Total Autorizado ({qtd_auth} NFC-e)", val_prod + val_hom, EMERALD, "sub_ent"),

            ("COBERTURA FISCAL DAS VENDAS", None, NAVY, "sec"),
            ("(+) Total de Vendas Elegíveis (PDV)", v_pdv, TEXT_MAIN, "item"),
            ("(+) Vendas com NFC-e Emitida", v_cob, EMERALD, "item"),
            ("(=) Vendas Sem NFC-e (Nota Simples)", v_pend, AMBER if v_pend > 0 else EMERALD, "sub_aberta" if v_pend > 0 else "sub_ent"),

            ("PAGAMENTOS NAS NOTAS FISCAIS (tPag)", None, NAVY, "sec"),
            ("(+) Dinheiro (tPag 01)", p_din, EMERALD if p_din > 0 else TEXT_MUTED, "item"),
            ("(+) Pix (tPag 17)", p_pix, EMERALD if p_pix > 0 else TEXT_MUTED, "item"),
            ("(+) Cartão Crédito / Débito (tPag 03/04)", p_car, EMERALD if p_car > 0 else TEXT_MUTED, "item"),
            ("(+) Outros / Crédito Loja", p_out, BLUE if p_out > 0 else TEXT_MUTED, "item"),
            ("(=) Total Recebido em NFC-e", p_tot, EMERALD, "sub_ent"),

            ("ARQUIVOS XML & TETO ANUAL MEI", None, NAVY, "sec"),
            ("XMLs NFC-e Armazenados (Período)", f"{xml_qtd} arquivo(s)", TEXT_MAIN, "item_txt"),
            ("Notas com CPF/CNPJ do Consumidor", f"{cpf_qtd} nota(s)", TEXT_MAIN, "item_txt"),
            ("(-) Emitido em NFC-e Produção (Ano)", -fat_ano_nfce, AMBER if fat_ano_nfce > 0 else TEXT_MUTED, "item"),
            ("(=) Margem Restante no Teto MEI", mei_rest, EMERALD if mei_rest >= mei_lim * 0.2 else DANGER, "tot_final"),
        ]

        y = 2
        for idx, (lbl, val, col, kind) in enumerate(linhas):
            if kind == "sec":
                if idx > 0:
                    y += 4
                row_h = 22
                cv.create_rectangle(0, y, w, y + row_h, fill="#E8EEF5", outline="")
                cv.create_text(8, y + row_h / 2.0, text=lbl, font=_get_font(8.1, "bold"), fill=TEXT_MAIN, anchor="w")
                y += row_h
                continue

            if kind == "tot_final":
                row_h = 28
                cv.create_rectangle(0, y, w, y + row_h, fill="#F1F5F9", outline="")
                cv.create_line(0, y, w, y, fill=NAVY, width=1.4)
                cv.create_line(0, y + row_h, w, y + row_h, fill=NAVY, width=1.4)
                yc = y + row_h / 2.0
                font_l = _get_font(9.0, "bold")
                font_v = _get_font(9.5, "bold")
                fg_l = TEXT_MAIN
            elif kind in ("sub_ent", "sub_desp", "sub_aberta"):
                row_h = 23
                if kind == "sub_ent":
                    bg_sub, ln_sub = "#EBF7F0", "#BBF7D0"
                elif kind == "sub_desp":
                    bg_sub, ln_sub = "#FEF2F2", "#FECACA"
                else:
                    bg_sub, ln_sub = "#FFFBEB", "#FDE68A"
                cv.create_rectangle(0, y, w, y + row_h, fill=bg_sub, outline="")
                cv.create_line(0, y, w, y, fill=ln_sub, width=1.0)
                yc = y + row_h / 2.0
                font_l = _get_font(8.7, "bold")
                font_v = _get_font(9.0, "bold")
                fg_l = TEXT_MAIN
            else:
                row_h = 20
                if idx < len(linhas) - 1 and linhas[idx + 1][3] in ("item", "item_txt"):
                    cv.create_line(0, y + row_h - 1, w, y + row_h - 1, fill="#F1F5F9")
                yc = y + row_h / 2.0
                font_l = _get_font(8.5, "normal")
                font_v = _get_font(8.7, "semibold")
                fg_l = "#334155"

            cv.create_text(8, yc, text=lbl, font=font_l, fill=fg_l, anchor="w")
            if kind == "item_txt":
                v_str = str(val)
            else:
                v_num = float(val or 0.0)
                v_str = format_brl(abs(v_num))
                if v_num < 0:
                    v_str = f"- {v_str}"
                elif kind in ("sub_ent", "tot_final") and v_num >= 0:
                    v_str = f"+ {v_str}"
            cv.create_text(w - 8, yc, text=v_str, font=font_v, fill=col, anchor="e")
            y += row_h

        need_cv_h = max(494, y + 10)
        if int(cv.cget("height") or 0) != need_cv_h:
            cv.configure(height=need_cv_h)
        need_card_h = need_cv_h + 78
        if int(self._dre_card.cget("height") or 0) < need_card_h:
            self._dre_card.configure(height=need_card_h)
            self._tbl_card.configure(height=need_card_h)

    def _refresh_table_only(self):
        self._rows_data = list_notas_fiscais(
            date_start=self._date_start,
            date_end=self._date_end,
            ambiente=self._ambiente_filter,
            status=self._status_filter,
            search=self._search_text,
        )
        self._draw_table_rows()

    def _draw_table_rows(self):
        cv = self._rows_cv
        if not cv.winfo_exists():
            return
        w = max(420, int(cv.winfo_width() or 540))
        h = max(300, int(cv.winfo_height() or 400))
        cv.delete("all")
        self._row_hits = []

        s_sum = self._last_summary or {}
        self._tbl_card.itemconfigure(
            self._id_tc_sub,
            text=f"{len(self._rows_data)} documento(s) · {s_sum.get('xml_salvos_qtd', 0)} XML(s) salvos",
        )

        cv.create_rectangle(0, 0, w, 34, fill="#F8FAFC", outline="#E2E8F0")
        cols = [
            ("Data/Hora", 0.00),
            ("Nº / Série", 0.19),
            ("Amb.", 0.35),
            ("Cliente", 0.48),
            ("Valor", 0.69),
            ("Status", 0.85),
        ]
        f_hd = _get_font(8.6, "bold")
        for tit, xf in cols:
            cv.create_text(int(w * xf) + 10, 17, text=tit, font=f_hd, fill="#475569", anchor="w")

        if not self._rows_data:
            cv.create_text(
                w / 2.0,
                max(140, h * 0.44),
                text="Nenhuma NFC-e emitida neste período ainda.",
                font=_get_font(10.8, "bold"),
                fill="#334155",
                anchor="center",
            )
            cv.create_text(
                w / 2.0,
                max(168, h * 0.44 + 26),
                text="Quando a IE e o Certificado A1 estiverem ativos no botão 'Credenciais IE, CSC & A1' abaixo, as notas emitidas aparecerão aqui.",
                font=_get_font(8.9),
                fill=TEXT_MUTED,
                anchor="center",
                width=max(240, w - 64),
            )
            return

        row_h = 36
        max_rows = max(1, (h - 38) // row_h)
        f_row = _get_font(8.9)
        f_row_b = _get_font(8.9, "bold")
        for idx, n in enumerate(self._rows_data[:max_rows]):
            y0 = 34 + idx * row_h
            y1 = y0 + row_h
            bg_r = "#FFFFFF" if idx % 2 == 0 else "#FCFBF8"
            cv.create_rectangle(0, y0, w, y1, fill=bg_r, outline="")
            cv.create_line(0, y1, w, y1, fill="#EFECE4")

            ym = (y0 + y1) / 2.0
            dt_s = str(n.get("data_emissao") or "").replace("T", " ")[:16]
            num_s = f"#{int(n.get('numero') or 0):05d}/S{int(n.get('serie') or 1)}"
            amb_s = "Prod." if n.get("ambiente") == "producao" else "Homol."
            cli_s = str(n.get("cliente_nome") or "Consumidor Final")[:18]
            val_s = format_brl(float(n.get("valor_total") or 0.0))

            st_raw = str(n.get("status") or "autorizada").lower()
            st_map = {
                "autorizada": ("Autorizada", "#15803D"),
                "cancelada": ("Cancelada", AMBER),
                "rejeitada": ("Rejeitada", DANGER),
            }
            st_disp, st_col = st_map.get(st_raw, (st_raw.title(), "#475569"))

            cv.create_text(int(w * 0.00) + 10, ym, text=dt_s, font=f_row, fill=TEXT_MAIN, anchor="w")
            cv.create_text(int(w * 0.19) + 10, ym, text=num_s, font=f_row_b, fill=TEXT_MAIN, anchor="w")
            cv.create_text(int(w * 0.35) + 10, ym, text=amb_s, font=f_row, fill=BLUE if amb_s == "Homol." else "#15803D", anchor="w")
            cv.create_text(int(w * 0.48) + 10, ym, text=cli_s, font=f_row, fill=TEXT_MAIN, anchor="w")
            cv.create_text(int(w * 0.69) + 10, ym, text=val_s, font=f_row_b, fill=TEXT_MAIN, anchor="w")
            cv.create_text(int(w * 0.85) + 10, ym, text=st_disp, font=f_row_b, fill=st_col, anchor="w")
            self._row_hits.append((0, y0, w, y1, "detail", n))

    def _on_table_motion(self, ev):
        over = any(x1 <= ev.x <= x2 and y1 <= ev.y <= y2 for x1, y1, x2, y2, _, _ in self._row_hits)
        self._rows_cv.configure(cursor="hand2" if over else "")

    def _on_table_click(self, ev):
        for x1, y1, x2, y2, _act, nota in self._row_hits:
            if x1 <= ev.x <= x2 and y1 <= ev.y <= y2:
                self._show_nota_details(nota)
                return

    def _show_nota_details(self, nota: dict):
        if nota.get("status") in ("autorizada", "cancelada") and nota.get("chave_acesso"):
            try:
                from components.notas_cupom import build_nota_nfce, show_nota_preview_modal
                itens_src = [
                    {
                        "codigo": it.get("cod") or "",
                        "nome": it.get("nome") or "Produto",
                        "quantidade": float(it.get("qtd") or 1.0),
                        "total": float(it.get("valor") or 0.0),
                    }
                    for it in (nota.get("itens_resumo") or [])
                    if isinstance(it, dict)
                ]
                venda_stub = {
                    "codigo": nota.get("venda_codigo") or "",
                    "numero": nota.get("venda_numero") or nota.get("numero") or 1,
                    "data_hora": nota.get("data_emissao") or "",
                    "cliente": nota.get("cliente_nome") or "Consumidor Final",
                    "forma_pagamento": nota.get("forma_pagamento") or "À Vista",
                    "operador": nota.get("operador") or "",
                    "itens": itens_src or [
                        {
                            "codigo": "001",
                            "nome": "Venda PDV",
                            "quantidade": 1,
                            "total": float(nota.get("valor_total") or 0.0),
                        }
                    ],
                    "total_liquido": float(nota.get("valor_total") or 0.0),
                }
                t_nf, d_nf = build_nota_nfce(
                    venda_stub,
                    nota_fiscal=nota,
                    operador=str(nota.get("operador") or ""),
                    consumidor_doc=str(nota.get("cpf_cnpj") or ""),
                    consumidor_nome=str(nota.get("cliente_nome") or ""),
                )
                show_nota_preview_modal(self, t_nf, d_nf, app=self._app)
                return
            except Exception:
                pass

        msg = (
            f"NFC-e Nº {nota.get('numero')} (Série {nota.get('serie')})\n"
            f"Ambiente: {'Produção' if nota.get('ambiente') == 'producao' else 'Homologação'}\n"
            f"Status: {str(nota.get('status') or '').upper()}\n"
            f"Valor: {format_brl(nota.get('valor_total') or 0.0)}\n"
            f"Cliente: {nota.get('cliente_nome') or 'Consumidor Final'}\n"
            f"Chave: {nota.get('chave_acesso') or '—'}\n"
            f"Protocolo SEFAZ: {nota.get('protocolo') or '—'}\n"
            f"Retorno SEFAZ: {nota.get('motivo_sefaz') or '—'}"
        )
        messagebox.showinfo("Detalhes da NFC-e", msg, parent=self.winfo_toplevel())

    # ── Ações dos Botões de Acesso ───────────────────────────────────────────

    def _go_to_config_empresa(self):
        if self._app and hasattr(self._app, "navigate"):
            self._app.navigate("config")
            cfg_p = self._app._pages.get("config") if hasattr(self._app, "_pages") else None
            if cfg_p is not None and hasattr(cfg_p, "select_tab"):
                cfg_p.select_tab("empresa")

    def _go_to_produtos(self):
        if self._app and hasattr(self._app, "navigate"):
            self._app.navigate("admin_produtos")

    def _run_sefaz_test(self):
        if self._sefaz_testing:
            return
        self._sefaz_testing = True
        self._sefaz_last_msg = "Consultando certificado A1 e NFeStatusServico4 na SEFAZ-RJ..."
        self._sefaz_last_ok = None
        self.refresh_data()

        def _worker():
            res = test_sefaz_rj_status()

            def _apply():
                self._sefaz_testing = False
                if not self.winfo_exists():
                    return
                self._sefaz_last_ok = bool(res.get("ok"))
                self._sefaz_last_msg = str(res.get("message") or "Consulta finalizada.")
                self.refresh_data()
                if self._app and hasattr(self._app, "show_toast"):
                    self._app.show_toast(self._sefaz_last_msg)

            try:
                self.after(0, _apply)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def export_csv(self):
        today_tag = datetime.date.today().strftime("%Y%m%d")
        dest = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Exportar Planilha NFC-e (CSV)",
            defaultextension=".csv",
            initialfile=f"NFCe_Contador_{today_tag}.csv",
            filetypes=[("Planilha CSV", "*.csv")],
        )
        if not dest:
            return
        cnt = export_contador_csv(
            dest,
            date_start=self._date_start,
            date_end=self._date_end,
            ambiente=self._ambiente_filter,
            status=self._status_filter,
            search=self._search_text,
        )
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(f"CSV exportado com {cnt} registro(s)!")

    def export_pacote(self):
        today_tag = datetime.date.today().strftime("%Y-%m")
        dest = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Exportar Pacote Fiscal (CSV + XMLs .zip)",
            defaultextension=".zip",
            initialfile=f"Pacote_NFCe_{today_tag}.zip",
            filetypes=[("Arquivo ZIP", "*.zip")],
        )
        if not dest:
            return
        res = export_contador_pacote_zip(
            dest,
            date_start=self._date_start,
            date_end=self._date_end,
            ambiente=self._ambiente_filter,
        )
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(
                f"Pacote criado ({res['csv_rows']} linhas no CSV, {res['xml_files']} XMLs)!"
            )

    def close_active_popups(self) -> bool:
        closed = False
        for s in self._selects:
            try:
                if getattr(s, "_popup", None) is not None and hasattr(s, "close_popup"):
                    s.close_popup()
                    closed = True
            except Exception:
                pass
        if self._period_pop is not None:
            try:
                if self._period_pop.winfo_exists():
                    self._period_pop.grab_release()
                    self._period_pop.destroy()
                    closed = True
            except Exception:
                pass
            self._period_pop = None
        return closed

    def force_immediate_responsive_layout(self, fast_only: bool = False):
        for fc in self._fast_cards:
            if fc is not None and fc.winfo_exists() and hasattr(fc, "_fc_paint"):
                fc._fc_paint(fast=fast_only, force=not fast_only)
        if not fast_only:
            if hasattr(self, "_access_bar") and hasattr(self._access_bar, "_relayout_bar"):
                self._access_bar._relayout_bar()
            for ctrl in [self._search_entry, self._sel_amb, self._sel_status] + list(self._cfg_controls):
                if ctrl is not None and ctrl.winfo_exists() and hasattr(ctrl, "_redraw"):
                    ctrl._redraw()
            self._draw_dre(force=True)
            self._draw_table_rows()
        if hasattr(self, "_vp") and self._vp.winfo_exists():
            self._vp.refresh_scrollregion()
