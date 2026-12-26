"""
PDV - Ponto de Venda
Tela: Resumo do Cliente (Gestão de Crédito, Limite a Prazo e Recebimentos)
Layout fiel à referência com cores oficiais (#0B1B33, #EAEFF8, #CBD5E1, #FFFFFF)
e renderização nítida em Canvas + FreeType (Segoe UI Variable).
"""

import csv
import calendar
import datetime
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog
from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from data.clientes_credito_db import (
    get_resumo_clientes,
    get_historico_cliente,
    registrar_pagamento_cliente,
)
from pages.area_admin import (
    _C,
    _get_font,
    _hex_to_rgba,
    _set_win32_owner,
    _bring_window_front,
    _make_close_btn,
    _make_box_pil,
    _make_box_img,
    _create_layered_popover,
    _place_layered_popover,
    _make_search_icon,
    _make_caret_icon,
    _make_check_icon,
    _FloatingCard,
    _PillButton,
    _CrispText,
    _ThinScrollbar,
)


def _format_brl(val: float) -> str:
    try:
        num = float(val or 0.0)
    except Exception:
        num = 0.0
    return "R$ " + f"{num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _parse_brl(raw: str) -> float | None:
    txt = str(raw or "").strip().replace("R$", "").replace("r$", "").strip().replace(" ", "")
    if not txt:
        return None
    if "," in txt and "." in txt:
        if txt.rfind(",") > txt.rfind("."):
            txt = txt.replace(".", "").replace(",", ".")
        else:
            txt = txt.replace(",", "")
    elif "," in txt:
        txt = txt.replace(",", ".")
    try:
        val = float(txt)
        return round(val, 2) if val > 0 else None
    except Exception:
        return None


def _make_export_icon(size=(15, 15), color=(51, 65, 85, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.35 * scale)))
    # Seta para baixo + bandeja
    d.line([(w * 0.50, h * 0.16), (w * 0.50, h * 0.62)], fill=color, width=lw)
    d.line([(w * 0.30, h * 0.44), (w * 0.50, h * 0.64), (w * 0.70, h * 0.44)], fill=color, width=lw, joint="curve")
    d.line(
        [(w * 0.16, h * 0.66), (w * 0.16, h * 0.84), (w * 0.84, h * 0.84), (w * 0.84, h * 0.66)],
        fill=color, width=lw, joint="curve",
    )
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_funnel_icon(size=(15, 15), color=(51, 65, 85, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.35 * scale)))
    pts = [
        (w * 0.14, h * 0.22),
        (w * 0.86, h * 0.22),
        (w * 0.58, h * 0.54),
        (w * 0.58, h * 0.82),
        (w * 0.42, h * 0.74),
        (w * 0.42, h * 0.54),
        (w * 0.14, h * 0.22),
    ]
    d.line(pts, fill=color, width=lw, joint="curve")
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_calendar_icon(size=(16, 16), color=(71, 85, 105, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.3 * scale)))
    d.rounded_rectangle([w * 0.14, h * 0.22, w * 0.86, h * 0.86], radius=int(1.6 * scale), outline=color, width=lw)
    d.line([(w * 0.14, h * 0.42), (w * 0.86, h * 0.42)], fill=color, width=lw)
    d.line([(w * 0.34, h * 0.12), (w * 0.34, h * 0.28)], fill=color, width=lw)
    d.line([(w * 0.66, h * 0.12), (w * 0.66, h * 0.28)], fill=color, width=lw)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _parse_brl_range(raw: str) -> float | None:
    txt = str(raw or "").strip().replace("R$", "").replace("r$", "").strip().replace(" ", "")
    if not txt:
        return None
    if "," in txt and "." in txt:
        if txt.rfind(",") > txt.rfind("."):
            txt = txt.replace(".", "").replace(",", ".")
        else:
            txt = txt.replace(",", "")
    elif "," in txt:
        txt = txt.replace(",", ".")
    try:
        val = float(txt)
        return round(val, 2) if val >= 0 else None
    except Exception:
        return None


class ResumoClientesView(tk.Frame):
    """Subtela 'Resumo do Cliente' embutida na Área Administrativa."""

    def __init__(self, parent, admin_page, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._search_term = ""
        self._quick_filter = "Todos"   # Todos | Vencidos | A Vencer | Crédito Limite
        self._filter_saldo_status = "Todos"  # Todos | Em Aberto | Em Atraso | Quitado
        self._filter_min_saldo = None
        self._filter_max_saldo = None
        self._filter_categoria = "Todas as categorias"
        self._selected_ids = set()
        self._page_idx = 0
        self._per_page = 7
        self._filter_panel = None
        self._cat_dropdown = None
        self._hover_row = None
        self._hover_btn = None  # ("receber" | "historico" | "chk", idx)
        self._box_cache = {}
        self._img_refs = []

        self._rows_all = []
        self._kpis = {}
        self._filtered = []

        self._ico_search = _make_search_icon((15, 15), master=self)
        self._ico_export = _make_export_icon((15, 15), color=_hex_to_rgba(_C["text"]), master=self)
        self._ico_funnel = _make_funnel_icon((15, 15), color=_hex_to_rgba(_C["text"]), master=self)
        self._ico_funnel_act = _make_funnel_icon((15, 15), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_caret_down = _make_caret_icon("down", (12, 7), color=(100, 116, 139, 255), master=self)
        self._ico_caret_up = _make_caret_icon("up", (12, 7), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_check_dark = _make_check_icon((13, 13), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_chk_white = _make_check_icon((11, 11), color=(255, 255, 255, 255), master=self)

        self._build_ui()
        self.refresh_data()

    # ── Construção do Layout ─────────────────────────────────────────────────

    def _build_ui(self):
        wrap = tk.Frame(self, bg=self._screen_bg)
        wrap.pack(fill="both", expand=True, padx=10, pady=(6, 8))

        # 1. Linha dos 4 Cards KPI Flutuantes
        self._kpi_row = tk.Frame(wrap, bg=self._screen_bg)
        self._kpi_row.pack(side="top", fill="x", pady=(0, 6))
        self._kpi_row.columnconfigure((0, 1, 2, 3), weight=1, uniform="resumo_kpi")

        self._kpi_widgets = []
        kpi_titles = (
            "Total em Saldo Devedor",
            "Clientes Ativos",
            "Clientes com Saldo Devedor",
            "Maior Saldo Devedor",
        )
        for col, title in enumerate(kpi_titles):
            card = _FloatingCard(
                self._kpi_row,
                pad_x=10,
                pad_top=8,
                pad_bot=12,
                radius=13,
                alpha=20,
                screen_bg=self._screen_bg,
            )
            card.configure(height=140)
            card.grid(row=0, column=col, sticky="ew")
            body = card.body

            inner = tk.Frame(body, bg="#FFFFFF")
            inner.pack(fill="both", expand=True, padx=16, pady=(7, 7))

            _CrispText(inner, text=title, font=_get_font(10.5, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w")
            lbl_val = _CrispText(inner, text="—", font=_get_font(22, "bold"), fg=_C["primary"], bg="#FFFFFF")
            lbl_val.pack(anchor="w", pady=(3, 3))
            lbl_sub = _CrispText(inner, text="", font=_get_font(10), fg="#475569", bg="#FFFFFF")
            lbl_sub.pack(anchor="w")
            self._kpi_widgets.append((lbl_val, lbl_sub))

        # 2. Card Principal da Tabela Flutuante
        table_shell = _FloatingCard(
            wrap,
            pad_x=10,
            pad_top=6,
            pad_bot=14,
            radius=13,
            alpha=22,
            screen_bg=self._screen_bg,
        )
        table_shell.pack(side="top", fill="both", expand=True)
        self._tcard = table_shell.body

        # Toolbar: Busca + Pílulas + Botões à direita
        toolbar = tk.Frame(self._tcard, bg="#FFFFFF")
        toolbar.pack(side="top", fill="x", padx=16, pady=(12, 12))
        self._toolbar = toolbar

        # Empacotar botões da direita ANTES da busca para nunca cortar ao redimensionar
        right_acts = tk.Frame(toolbar, bg="#FFFFFF")
        right_acts.pack(side="right", padx=(10, 0))

        self._btn_filtros = _PillButton(
            right_acts,
            text="Filtros",
            font=_get_font(10, "semibold"),
            fg="#1E293B",
            bg_hex="#FFFFFF",
            hover_hex=_C["hover"],
            parent_bg="#FFFFFF",
            border_hex="#B8C4D4",
            radius=9,
            height=38,
            padx=15,
            icon=self._ico_funnel,
            command=self._toggle_filter_popover,
        )
        self._btn_filtros.pack(side="right")

        _PillButton(
            right_acts,
            text="Exportar Relatório",
            font=_get_font(10, "semibold"),
            fg="#1E293B",
            bg_hex="#FFFFFF",
            hover_hex=_C["hover"],
            parent_bg="#FFFFFF",
            border_hex="#B8C4D4",
            radius=9,
            height=38,
            padx=15,
            icon=self._ico_export,
            command=self._export_csv,
        ).pack(side="right", padx=(0, 8))

        search_cv = tk.Canvas(toolbar, width=342, height=38, bg="#FFFFFF", bd=0, highlightthickness=0)
        search_cv.pack(side="left", padx=(0, 12))
        search_bg_ref = [None]

        def _redraw_sbg(e=None):
            sw = max(200, int(e.width if e else (search_cv.winfo_width() or 342)))
            search_cv.delete("bg")
            img = _make_box_img(sw, 38, 9, (255, 255, 255, 255), (184, 196, 212, 255), border_px=1.2, master=search_cv)
            search_bg_ref[0] = img
            search_cv.create_image(0, 0, image=img, anchor="nw", tags=("bg",))
            search_cv.tag_lower("bg")

        search_cv.bind("<Configure>", _redraw_sbg)
        search_cv.create_image(12, 19, image=self._ico_search, anchor="w")

        PH = "Buscar cliente por nome, telefone ou CPF..."
        sv = tk.StringVar(value=PH)
        ent = tk.Entry(
            search_cv,
            textvariable=sv,
            font=_get_font(10),
            fg="#64748B",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_C["primary"],
        )
        ent.place(x=34, y=7, relwidth=1.0, width=-44, height=24)
        is_ph = [True]

        def _on_fin(_=None):
            self.close_active_popups()
            if is_ph[0]:
                is_ph[0] = False
                ent.configure(fg=_C["title_fg"])
                sv.set("")

        def _on_fout(_=None):
            if not sv.get().strip():
                is_ph[0] = True
                ent.configure(fg="#64748B")
                sv.set(PH)

        def _on_search(*_):
            if is_ph[0]:
                return
            self._search_term = sv.get().strip().lower()
            self._page_idx = 0
            self._apply_filters_and_draw()

        ent.bind("<FocusIn>", _on_fin)
        ent.bind("<FocusOut>", _on_fout)
        sv.trace_add("write", _on_search)

        # Pílulas rápidas: Todos | Vencidos | A Vencer | Crédito Limite
        pills_wrap = tk.Frame(toolbar, bg="#FFFFFF")
        pills_wrap.pack(side="left", fill="x", expand=True)
        self._pill_btns = {}
        for pname in ("Todos", "Vencidos", "A Vencer", "Crédito Limite"):
            act0 = (pname == self._quick_filter)
            b = _PillButton(
                pills_wrap,
                text=pname,
                font=_get_font(10, "semibold"),
                fg="#FFFFFF" if act0 else "#1E293B",
                bg_hex=_C["primary"] if act0 else "#FFFFFF",
                hover_hex=_C["primary_hover"] if act0 else _C["hover"],
                parent_bg="#FFFFFF",
                border_hex=None if act0 else "#B8C4D4",
                radius=17,
                height=34,
                padx=15,
                command=lambda n=pname: self._set_quick_filter(n),
            )
            b.pack(side="left", padx=(0, 7))
            self._pill_btns[pname] = b

        tk.Frame(self._tcard, bg="#E2E8F0", height=1).pack(side="top", fill="x")

        # Área da Tabela em Canvas nativo (redimensionamento instantâneo)
        self._tbl_cv = tk.Canvas(self._tcard, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._tbl_cv.pack(side="top", fill="both", expand=True, padx=4)
        self._tbl_cv.bind("<Configure>", self._on_tbl_configure)
        self._tbl_cv.bind("<Motion>", self._on_tbl_motion)
        self._tbl_cv.bind("<Leave>", self._on_tbl_leave)
        self._tbl_cv.bind("<Button-1>", self._on_tbl_click)

        # Rodapé de Paginação
        tk.Frame(self._tcard, bg="#E2E8F0", height=1).pack(side="top", fill="x")
        footer = tk.Frame(self._tcard, bg="#FFFFFF", height=50)
        footer.pack(side="top", fill="x", padx=16)
        footer.pack_propagate(False)

        self._lbl_pag_info = _CrispText(footer, text="", font=_get_font(10), fg="#475569", bg="#FFFFFF")
        self._lbl_pag_info.pack(side="left", pady=13)

        self._pag_cv = tk.Canvas(footer, width=320, height=34, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._pag_cv.pack(side="right", pady=7)
        self._pag_cv.bind("<Button-1>", self._on_pag_click)
        self._pag_cv.bind("<Motion>", self._on_pag_motion)
        self._pag_cv.bind("<Leave>", lambda _: self._pag_cv.configure(cursor=""))
        self._pag_hits = []
        self._pag_refs = []
        self._tbl_hits = []
        self._last_tbl_size = (0, 0)

    # ── Dados, Filtros e Desenho ─────────────────────────────────────────────

    def refresh_data(self):
        self._rows_all, self._kpis = get_resumo_clientes()
        k = self._kpis
        w0, w1, w2, w3 = self._kpi_widgets

        w0[0].set_style(text=_format_brl(k.get("total_devedor", 0.0)))
        deb_cnt = int(k.get("clientes_com_debito", 0))
        w0[1].set_style(text=f"{deb_cnt} cliente(s) com débito em aberto")

        w1[0].set_style(text=str(k.get("clientes_ativos", 0)))
        inact = int(k.get("clientes_inativos", 0))
        w1[1].set_style(text=f"Cadastros regulares" if inact == 0 else f"Cadastros regulares · {inact} desativado(s)")

        w2[0].set_style(text=str(deb_cnt))
        w2[1].set_style(text="Com débito ativo hoje" if deb_cnt > 0 else "Nenhum débito pendente")

        w3[0].set_style(text=_format_brl(k.get("maior_saldo", 0.0)))
        mc = str(k.get("maior_saldo_cliente") or "Nenhum débito em aberto")
        if len(mc) > 28:
            mc = mc[:26].rstrip() + "..."
        w3[1].set_style(text=f"Cliente: {mc}" if k.get("maior_saldo", 0.0) > 0 else mc)

        self._apply_filters_and_draw()

    def _set_quick_filter(self, name: str):
        self.close_active_popups()
        self._quick_filter = name
        self._page_idx = 0
        for pname, btn in self._pill_btns.items():
            act = (pname == name)
            btn.set_style(
                fg="#FFFFFF" if act else "#1E293B",
                bg_hex=_C["primary"] if act else "#FFFFFF",
                hover_hex=_C["primary_hover"] if act else _C["hover"],
                border_hex=None if act else "#B8C4D4",
            )
        self._apply_filters_and_draw()

    def _apply_filters_and_draw(self):
        res = []
        term = self._search_term
        qf = self._quick_filter
        fs = self._filter_saldo_status
        min_s = self._filter_min_saldo
        max_s = self._filter_max_saldo
        cat_f = self._filter_categoria

        for r in self._rows_all:
            if qf == "Vencidos" and r["status"] != "Em Atraso":
                continue
            if qf == "A Vencer" and r["status"] != "Em Aberto":
                continue
            if qf == "Crédito Limite" and r["limite_prazo"] <= 0:
                continue

            if fs == "Em Aberto" and r["status"] != "Em Aberto":
                continue
            if fs == "Em Atraso" and r["status"] != "Em Atraso":
                continue
            if fs == "Quitado" and r["status"] != "Em Dia":
                continue

            if min_s is not None and r["saldo_devedor"] < min_s:
                continue
            if max_s is not None and r["saldo_devedor"] > max_s:
                continue

            if cat_f == "Clientes Desativados":
                if r["ativo"]:
                    continue
            elif cat_f and cat_f != "Todas as categorias":
                if str(r.get("categoria") or "Padrão").strip().lower() != cat_f.lower():
                    continue

            if term:
                hay = f"{r['nome']} {r['telefone']} {r['cpf']}".lower()
                if term not in hay:
                    continue
            res.append(r)

        res.sort(key=lambda r: (-r["saldo_devedor"], -r["limite_prazo"], r["nome"].lower()))

        self._filtered = res
        self._sync_filter_btn()
        self._draw_table()
        self._draw_pagination()

    def _sync_filter_btn(self):
        act = (
            (self._filter_panel is not None)
            or (self._filter_saldo_status != "Todos")
            or (self._filter_min_saldo is not None)
            or (self._filter_max_saldo is not None)
            or (self._filter_categoria != "Todas as categorias")
        )
        self._btn_filtros.set_style(
            fg=_C["primary"] if act else "#1E293B",
            bg_hex=_C["group_active"] if act else "#FFFFFF",
            hover_hex=_C["group_active"] if act else _C["hover"],
            border_hex=_C["primary"] if act else "#B8C4D4",
            icon=self._ico_funnel_act if act else self._ico_funnel,
        )

    def _on_tbl_configure(self, event):
        sz = (event.width, event.height)
        if sz == self._last_tbl_size or event.width < 200 or event.height < 80:
            return
        self._last_tbl_size = sz
        avail = max(240, event.height - 46)
        new_pp = max(5, min(14, avail // 48))
        if new_pp != self._per_page:
            self._per_page = new_pp
            self._page_idx = 0
        self._draw_table()
        self._draw_pagination()

    def _draw_table(self):
        cv = self._tbl_cv
        cv.delete("all")
        self._tbl_hits = []
        self._img_refs = []

        cw = int(cv.winfo_width() or 1100)
        if cw < 200:
            cw = 1100

        # Definição responsiva das colunas
        x_chk = 18
        x_cli = 52
        x_tel = int(cw * 0.27)
        x_lim = int(cw * 0.44)
        x_sal = int(cw * 0.57)
        x_sts = int(cw * 0.70)
        x_act = max(x_sts + 120, cw - 208)

        hdr_h = 44
        f_hdr = _get_font(10, "semibold")
        headers = [
            (x_cli, "Cliente"),
            (x_tel, "Telefone / WhatsApp"),
            (x_lim, "Limite a Prazo"),
            (x_sal, "Saldo Devedor"),
            (x_sts, "Status"),
            (x_act, "Ações"),
        ]
        # Checkbox geral no cabeçalho
        start_i = self._page_idx * self._per_page
        page_rows = self._filtered[start_i:start_i + self._per_page]
        all_checked = bool(page_rows) and all((r["id"] or r["nome"]) in self._selected_ids for r in page_rows)
        chk_img = self._get_box(("chk", all_checked), 17, 17, 4, _C["primary"] if all_checked else "#FFFFFF", None if all_checked else "#B8C4D4", 1.25)
        cv.create_image(x_chk, hdr_h // 2, image=chk_img, anchor="w")
        if all_checked:
            cv.create_image(x_chk + 8.5, hdr_h // 2, image=self._ico_chk_white, anchor="center")
        self._tbl_hits.append((x_chk - 6, 4, x_chk + 22, hdr_h - 4, "chk_all", None))

        for hx, htxt in headers:
            cv.create_text(hx, hdr_h // 2, text=htxt, font=f_hdr, fill="#334155", anchor="w")
        cv.create_line(12, hdr_h, cw - 12, hdr_h, fill="#E2E8F0", width=1)

        if not page_rows:
            cv.create_text(
                cw // 2, hdr_h + 70,
                text="Nenhum cliente encontrado para os filtros selecionados.",
                font=_get_font(11), fill="#475569", anchor="center",
            )
            return

        f_cell = _get_font(10.5)
        f_cell_sb = _get_font(10.5, "semibold")
        f_badge = _get_font(10, "semibold")
        f_btn = _get_font(10, "semibold")
        try:
            meas_font = tkfont.Font(font=f_cell_sb, root=cv)
            measure_w = meas_font.measure
        except Exception:
            measure_w = lambda s: len(s) * 8

        row_h = 48
        max_name_w = max(90, x_tel - x_cli - 18)

        for local_i, r in enumerate(page_rows):
            y1 = hdr_h + 1 + local_i * row_h
            y2 = y1 + row_h
            cy = (y1 + y2) // 2
            is_hov = (self._hover_row == local_i)
            if is_hov:
                cv.create_rectangle(6, y1 + 1, cw - 6, y2 - 1, fill="#F8FAFC", outline="")

            # Checkbox da linha
            rid = r["id"] or r["nome"]
            checked = rid in self._selected_ids
            c_img = self._get_box(("chk", checked), 17, 17, 4, _C["primary"] if checked else "#FFFFFF", None if checked else "#B8C4D4", 1.25)
            cv.create_image(x_chk, cy, image=c_img, anchor="w")
            if checked:
                cv.create_image(x_chk + 8.5, cy, image=self._ico_chk_white, anchor="center")
            self._tbl_hits.append((x_chk - 6, y1 + 4, x_chk + 22, y2 - 4, "chk_row", rid))

            # Nome truncado
            nm = r["nome"]
            st = r["status"]
            if measure_w(nm) > max_name_w:
                while len(nm) > 3 and measure_w(nm.rstrip() + "...") > max_name_w:
                    nm = nm[:-1]
                nm = nm.rstrip() + "..."
            nm_fg = "#DC2626" if st == "Em Atraso" else (_C["primary"] if r["ativo"] else "#64748B")
            cv.create_text(x_cli, cy, text=nm, font=f_cell_sb, fill=nm_fg, anchor="w")

            # Telefone, Limite, Saldo
            cv.create_text(x_tel, cy, text=r["telefone"], font=f_cell, fill="#1E293B", anchor="w")
            cv.create_text(x_lim, cy, text=_format_brl(r["limite_prazo"]), font=f_cell, fill="#1E293B", anchor="w")
            sal_fg = "#DC2626" if st == "Em Atraso" else (_C["primary"] if r["saldo_devedor"] > 0 else "#475569")
            sal_wt = f_cell_sb if r["saldo_devedor"] > 0 else f_cell
            cv.create_text(x_sal, cy, text=_format_brl(r["saldo_devedor"]), font=sal_wt, fill=sal_fg, anchor="w")

            # Badge Status (4x BOX + texto nativo nítido)
            if st == "Em Atraso":
                st_bg, st_fg, st_bd = COLORS.get("status_danger_bg", "#FDE8E8"), COLORS.get("status_danger_text", "#9B1C1C"), "#F5B7B7"
            elif st == "Em Aberto":
                st_bg, st_fg, st_bd = _C["group_active"], _C["primary"], "#CBD5E1"
            else:
                st_bg, st_fg, st_bd = COLORS.get("status_success_bg", "#E3F6EC"), "#0A6640", "#A7DEC0"

            st_bw = 94
            st_bh = 26
            b_img = self._get_box(("st_bg", st, st_bg), st_bw, st_bh, 13, st_bg, border_hex=st_bd, border_px=1.0)
            cv.create_image(x_sts, cy, image=b_img, anchor="w")
            cv.create_text(x_sts + st_bw / 2.0, cy - 1.5, text=st, font=f_badge, fill=st_fg, anchor="center")

            # Botões Ações: Receber (#0B1B33) e Histórico (outline #B8C4D4)
            rec_w, btn_h = 84, 30
            hov_rec = (self._hover_btn == ("receber", local_i))
            rec_bg = _C["primary_hover"] if hov_rec else _C["primary"]
            rec_img = self._get_box(("rec_bg", rec_bg), rec_w, btn_h, 8, rec_bg)
            cv.create_image(x_act, cy, image=rec_img, anchor="w")
            cv.create_text(x_act + rec_w / 2.0, cy - 1.5, text="Receber", font=f_btn, fill="#FFFFFF", anchor="center")
            self._tbl_hits.append((x_act, cy - 15, x_act + rec_w, cy + 15, ("receber", local_i), r))

            hx_btn = x_act + rec_w + 10
            hist_w = 88
            hov_hist = (self._hover_btn == ("historico", local_i))
            hist_bg = _C["hover"] if hov_hist else "#FFFFFF"
            hist_img = self._get_box(("hist_bg", hist_bg), hist_w, btn_h, 8, hist_bg, border_hex="#B8C4D4", border_px=1.2)
            cv.create_image(hx_btn, cy, image=hist_img, anchor="w")
            cv.create_text(hx_btn + hist_w / 2.0, cy - 1.5, text="Histórico", font=f_btn, fill="#1E293B", anchor="center")
            self._tbl_hits.append((hx_btn, cy - 15, hx_btn + hist_w, cy + 15, ("historico", local_i), r))

            self._tbl_hits.append((6, y1, cw - 6, y2, "row", local_i))
            if local_i < len(page_rows) - 1:
                cv.create_line(12, y2, cw - 12, y2, fill="#EEF2F6", width=1)

    def _get_box(self, key, w, h, radius, bg_hex, border_hex=None, border_px=1.2):
        if key not in self._box_cache:
            self._box_cache[key] = _make_box_img(
                w, h, radius,
                _hex_to_rgba(bg_hex),
                _hex_to_rgba(border_hex) if border_hex else None,
                border_px=border_px,
                master=self._tbl_cv,
            )
        return self._box_cache[key]

    def _draw_pagination(self):
        total = len(self._filtered)
        total_pages = max(1, (total + self._per_page - 1) // self._per_page)
        if self._page_idx >= total_pages:
            self._page_idx = total_pages - 1

        if total == 0:
            self._lbl_pag_info.set_style(text="Exibindo 0 clientes")
        else:
            s_n = self._page_idx * self._per_page + 1
            e_n = min(total, s_n + self._per_page - 1)
            self._lbl_pag_info.set_style(text=f"Exibindo {s_n}-{e_n} de {total} cliente(s)")

        pc = self._pag_cv
        pc.delete("all")
        self._pag_hits = []
        self._pag_refs = []

        # Constrói lista de controles: Anterior | páginas... | Próximo
        pages = list(range(total_pages))
        if total_pages > 5:
            cur = self._page_idx
            shown = sorted({0, total_pages - 1, max(0, cur - 1), cur, min(total_pages - 1, cur + 1)})
            tokens = []
            prev_p = -1
            for p in shown:
                if p - prev_p > 1:
                    tokens.append("...")
                tokens.append(p)
                prev_p = p
        else:
            tokens = pages

        items = [("prev", "Anterior")] + [("page", t) if isinstance(t, int) else ("dots", "...") for t in tokens] + [("next", "Próximo")]
        f_pag = _get_font(10, "semibold")
        try:
            meas_pag = tkfont.Font(font=f_pag, root=pc).measure
        except Exception:
            meas_pag = lambda s: len(str(s)) * 8

        # Mede largura total para alinhar à direita
        widths = []
        for kind, val in items:
            if kind == "page":
                widths.append(30)
            elif kind == "dots":
                widths.append(20)
            else:
                widths.append(int(meas_pag(str(val))) + 16)
        total_w = sum(widths) + 4 * (len(items) - 1)
        x = max(4, 318 - total_w)
        cy = 17

        for (kind, val), iw in zip(items, widths):
            if kind == "page":
                is_cur = (val == self._page_idx)
                bg = _C["group_active"] if is_cur else "#FFFFFF"
                fg = _C["primary"] if is_cur else "#1E293B"
                bd = _C["primary"] if is_cur else None
                img = _make_box_img(iw, 30, 8, _hex_to_rgba(bg), _hex_to_rgba(bd) if bd else None, border_px=1.25, master=pc)
                self._pag_refs.append(img)
                pc.create_image(x, cy, image=img, anchor="w")
                pc.create_text(x + iw / 2.0, cy - 1.5, text=str(val + 1), font=f_pag, fill=fg, anchor="center")
                self._pag_hits.append((x, 2, x + iw, 32, ("page", val)))
            elif kind == "dots":
                pc.create_text(x + iw / 2.0, cy - 1.5, text="...", font=f_pag, fill="#475569", anchor="center")
            else:
                disabled = (kind == "prev" and self._page_idx <= 0) or (kind == "next" and self._page_idx >= total_pages - 1)
                t_col = "#94A3B8" if disabled else "#1E293B"
                pc.create_text(x + iw / 2.0, cy - 1.5, text=str(val), font=f_pag, fill=t_col, anchor="center")
                if not disabled:
                    self._pag_hits.append((x, 2, x + iw, 32, (kind, None)))
            x += iw + 4

    # ── Interações da Tabela e Paginação ─────────────────────────────────────

    def _on_tbl_motion(self, event):
        x, y = event.x, event.y
        new_btn = None
        new_row = None
        cursor = ""
        for x1, y1, x2, y2, kind, payload in self._tbl_hits:
            if x1 <= x <= x2 and y1 <= y <= y2:
                if kind == "row":
                    new_row = payload
                else:
                    if isinstance(kind, tuple):
                        new_btn = kind
                    cursor = "hand2"
                    break
        # Garantir hover na linha mesmo passando sobre botões
        if new_row is None:
            for x1, y1, x2, y2, kind, payload in self._tbl_hits:
                if kind == "row" and x1 <= x <= x2 and y1 <= y <= y2:
                    new_row = payload
                    break
        if new_btn != self._hover_btn or new_row != self._hover_row:
            self._hover_btn = new_btn
            self._hover_row = new_row
            self._tbl_cv.configure(cursor=cursor)
            self._draw_table()
        elif cursor != self._tbl_cv.cget("cursor"):
            self._tbl_cv.configure(cursor=cursor)

    def _on_tbl_leave(self, _=None):
        if self._hover_row is not None or self._hover_btn is not None:
            self._hover_row = None
            self._hover_btn = None
            self._tbl_cv.configure(cursor="")
            self._draw_table()

    def _on_tbl_click(self, event):
        self.close_active_popups()
        x, y = event.x, event.y
        for x1, y1, x2, y2, kind, payload in self._tbl_hits:
            if kind == "row":
                continue
            if x1 <= x <= x2 and y1 <= y <= y2:
                if kind == "chk_all":
                    start_i = self._page_idx * self._per_page
                    page_rows = self._filtered[start_i:start_i + self._per_page]
                    keys = {r["id"] or r["nome"] for r in page_rows}
                    if keys and keys.issubset(self._selected_ids):
                        self._selected_ids -= keys
                    else:
                        self._selected_ids |= keys
                    self._draw_table()
                elif kind == "chk_row":
                    if payload in self._selected_ids:
                        self._selected_ids.remove(payload)
                    else:
                        self._selected_ids.add(payload)
                    self._draw_table()
                elif isinstance(kind, tuple) and kind[0] == "receber":
                    self.open_pagamento_modal(payload)
                elif isinstance(kind, tuple) and kind[0] == "historico":
                    if hasattr(self._admin, "open_historico_cliente"):
                        self._admin.open_historico_cliente(payload)
                    else:
                        self.open_historico_modal(payload)
                return

    def _on_pag_motion(self, event):
        hit = any(x1 <= event.x <= x2 and y1 <= event.y <= y2 for x1, y1, x2, y2, _ in self._pag_hits)
        self._pag_cv.configure(cursor="hand2" if hit else "")

    def _on_pag_click(self, event):
        for x1, y1, x2, y2, action in self._pag_hits:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                kind, val = action
                total_pages = max(1, (len(self._filtered) + self._per_page - 1) // self._per_page)
                if kind == "prev" and self._page_idx > 0:
                    self._page_idx -= 1
                elif kind == "next" and self._page_idx < total_pages - 1:
                    self._page_idx += 1
                elif kind == "page":
                    self._page_idx = val
                self._draw_table()
                self._draw_pagination()
                return

    # ── Popover de Filtros (Barra Horizontal 'Filtrar Resultados') ───────────

    def _close_cat_dropdown(self):
        dd = getattr(self, "_cat_dropdown", None)
        self._cat_dropdown = None
        if dd is not None:
            try:
                dd.destroy()
            except Exception:
                pass
        if getattr(self, "_cat_redraw_fn", None):
            try:
                self._cat_redraw_fn()
            except Exception:
                pass

    def close_active_popups(self) -> bool:
        closed = False
        if getattr(self, "_cat_dropdown", None) is not None:
            self._close_cat_dropdown()
            closed = True
        self._cat_redraw_fn = None
        if self._filter_panel is not None:
            bind_id = getattr(self._filter_panel, "_outside_bind_id", None)
            top_w = getattr(self._filter_panel, "_top_win", None)
            if bind_id and top_w is not None:
                try:
                    if top_w.winfo_exists():
                        top_w.unbind("<Button-1>", bind_id)
                except Exception:
                    pass
            try:
                self._filter_panel.destroy()
            except Exception:
                pass
            self._filter_panel = None
            self._sync_filter_btn()
            closed = True
        return closed

    def _toggle_filter_popover(self):
        if self._filter_panel is not None:
            self.close_active_popups()
            return

        top_win = self.winfo_toplevel()
        top_win.update_idletasks()
        self._tcard.update_idletasks()
        card_w = int(self._tcard.winfo_width() or 1164)
        if card_w < 600:
            card_w = 1164

        pw = max(920, card_w - 32)
        panel_shell, panel_cv, p_bg_id, p_sh_mgr = _create_layered_popover(
            top_win, pw, 160, radius=12, border_hex="#CBD5E1", border_px=1.25,
        )
        panel_shell._top_win = top_win
        self._filter_panel = panel_shell

        panel = tk.Frame(panel_cv, bg="#FFFFFF", bd=0, highlightthickness=0)
        p_win = panel_cv.create_window(2, 6, window=panel, anchor="nw", width=pw - 4)

        inner = tk.Frame(panel, bg="#FFFFFF")
        inner.pack(fill="x", padx=18, pady=(10, 12))

        _CrispText(
            inner,
            text="Filtrar Resultados",
            font=_get_font(12, "semibold"),
            fg=_C["primary"],
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(0, 12))

        grid_f = tk.Frame(inner, bg="#FFFFFF")
        grid_f.pack(fill="x")
        grid_f.columnconfigure(2, weight=1)

        # Rótulos dos grupos na linha 0
        _CrispText(grid_f, text="Status do Saldo", font=_get_font(10, "semibold"), fg="#1E293B", bg="#FFFFFF").grid(
            row=0, column=0, sticky="w", padx=(0, 18), pady=(0, 5),
        )
        _CrispText(grid_f, text="Faixa de Saldo Devedor", font=_get_font(10, "semibold"), fg="#1E293B", bg="#FFFFFF").grid(
            row=0, column=1, sticky="w", padx=(0, 18), pady=(0, 5),
        )
        _CrispText(grid_f, text="Categoria do Cliente", font=_get_font(10, "semibold"), fg="#1E293B", bg="#FFFFFF").grid(
            row=0, column=2, sticky="w", padx=(0, 18), pady=(0, 5),
        )

        # Estado rascunho dos filtros
        draft = {
            "status": self._filter_saldo_status,
            "categoria": self._filter_categoria,
        }

        # 1) Bloco Status do Saldo (Todos | Em Aberto | Em Atraso | Quitado)
        st_row = tk.Frame(grid_f, bg="#FFFFFF")
        st_row.grid(row=1, column=0, sticky="w", padx=(0, 18))
        st_btns = {}

        def _sync_st():
            for sn, btn in st_btns.items():
                sel = (sn == draft["status"])
                btn.set_style(
                    fg=_C["primary"] if sel else "#334155",
                    bg_hex=_C["group_active"] if sel else "#FFFFFF",
                    hover_hex=_C["group_active"] if sel else _C["hover"],
                    border_hex=_C["primary"] if sel else "#CBD5E1",
                )

        for idx_s, sn in enumerate(("Todos", "Em Aberto", "Em Atraso", "Quitado")):
            sel = (sn == draft["status"])
            b = _PillButton(
                st_row,
                text=sn,
                font=_get_font(9.5, "semibold"),
                fg=_C["primary"] if sel else "#334155",
                bg_hex=_C["group_active"] if sel else "#FFFFFF",
                hover_hex=_C["group_active"] if sel else _C["hover"],
                parent_bg="#FFFFFF",
                border_hex=_C["primary"] if sel else "#CBD5E1",
                radius=16,
                height=32,
                padx=12,
                command=lambda n=sn: (draft.__setitem__("status", n), _sync_st()),
            )
            b.pack(side="left", padx=(0, 5 if idx_s < 3 else 0))
            st_btns[sn] = b

        # 2) Bloco Faixa de Saldo Devedor (inputs com floating label na borda superior)
        rng_row = tk.Frame(grid_f, bg="#FFFFFF")
        rng_row.grid(row=1, column=1, sticky="w", padx=(0, 18))

        def _build_float_input(parent, label_txt: str, ph_txt: str, init_val: float | None, width: int = 112):
            cv = tk.Canvas(parent, width=width, height=44, bg="#FFFFFF", bd=0, highlightthickness=0)
            state = {"focused": False, "is_ph": init_val is None, "bg_ref": None}
            var = tk.StringVar(
                value=(f"{init_val:.2f}".replace(".", ",") if init_val is not None else ph_txt)
            )
            f_lbl = _get_font(8.5, "semibold")
            f_inp = _get_font(10)
            try:
                lbl_w = int(tkfont.Font(font=f_lbl, root=cv).measure(label_txt))
            except Exception:
                lbl_w = len(label_txt) * 6

            def _redraw_box():
                cv.delete("box")
                bcol = _hex_to_rgba(_C["primary"]) if state["focused"] else (184, 196, 212, 255)
                bpx = 1.4 if state["focused"] else 1.2
                img = _make_box_img(width, 36, 8, (255, 255, 255, 255), bcol, border_px=bpx, master=cv)
                state["bg_ref"] = img
                cv.create_image(0, 6, image=img, anchor="nw", tags=("box",))
                cv.create_rectangle(9, 1, 15 + lbl_w, 12, fill="#FFFFFF", outline="", tags=("box",))
                lcol = _C["primary"] if state["focused"] else "#475569"
                cv.create_text(12, 6, text=label_txt, font=f_lbl, fill=lcol, anchor="w", tags=("box",))
                cv.tag_lower("box")

            _redraw_box()
            ent = tk.Entry(
                cv,
                textvariable=var,
                font=f_inp,
                fg="#64748B" if state["is_ph"] else "#0B1B33",
                bg="#FFFFFF",
                bd=0,
                highlightthickness=0,
                insertbackground=_C["primary"],
            )
            ent.place(x=10, y=13, width=width - 20, height=22)

            def _fin(_=None):
                self._close_cat_dropdown()
                state["focused"] = True
                if state["is_ph"]:
                    state["is_ph"] = False
                    ent.configure(fg="#0B1B33")
                    var.set("")
                _redraw_box()

            def _fout(_=None):
                state["focused"] = False
                if not var.get().strip():
                    state["is_ph"] = True
                    ent.configure(fg="#64748B")
                    var.set(ph_txt)
                _redraw_box()

            def _get_parsed() -> float | None:
                if state["is_ph"]:
                    return None
                return _parse_brl_range(var.get())

            def _reset():
                state["focused"] = False
                state["is_ph"] = True
                ent.configure(fg="#64748B")
                var.set(ph_txt)
                _redraw_box()

            ent.bind("<FocusIn>", _fin)
            ent.bind("<FocusOut>", _fout)
            return cv, _get_parsed, _reset

        min_cv, get_min_val, reset_min = _build_float_input(rng_row, "Mínimo (R$)", "R$ 0,00", self._filter_min_saldo, width=108)
        min_cv.pack(side="left")
        _CrispText(rng_row, text="e", font=_get_font(10), fg="#475569", bg="#FFFFFF").pack(side="left", padx=7, pady=(6, 0))
        max_cv, get_max_val, reset_max = _build_float_input(rng_row, "Máximo (R$)", "R$ 5.000,00", self._filter_max_saldo, width=116)
        max_cv.pack(side="left")

        # 3) Bloco Categoria do Cliente (dropdown estilizado)
        cats_found = sorted({
            str(r.get("categoria") or "Padrão").strip()
            for r in self._rows_all
            if str(r.get("categoria") or "").strip()
        }, key=lambda s: s.lower())
        cat_opts = ["Todas as categorias"] + (cats_found or ["Padrão"]) + ["Clientes Desativados"]

        sel_cv = tk.Canvas(grid_f, width=210, height=36, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        sel_cv.grid(row=1, column=2, sticky="ew", padx=(0, 18), pady=(6, 0))
        sel_state = {"bg": None}

        def _draw_cat_select(_=None):
            sw = int(sel_cv.winfo_width() or 210)
            if sw < 140:
                sw = 210
            dd_open = self._cat_dropdown is not None
            b_rgba = _hex_to_rgba(_C["primary"]) if dd_open else (184, 196, 212, 255)
            b_px = 1.4 if dd_open else 1.2
            sel_cv.delete("all")
            img = _make_box_img(sw, 36, 8, (255, 255, 255, 255), b_rgba, border_px=b_px, master=sel_cv)
            sel_state["bg"] = img
            sel_cv.create_image(0, 0, image=img, anchor="nw")
            is_def = (draft["categoria"] == "Todas as categorias")
            sel_cv.create_text(
                13, 18,
                text=draft["categoria"],
                font=_get_font(10, "normal" if is_def else "semibold"),
                fill="#1E293B" if is_def else _C["primary"],
                anchor="w",
            )
            sel_cv.create_image(sw - 16, 18, image=self._ico_caret_up if dd_open else self._ico_caret_down, anchor="center")

        self._cat_redraw_fn = _draw_cat_select

        def _toggle_cat_dropdown(_=None):
            if self._cat_dropdown is not None:
                self._close_cat_dropdown()
                return
            sel_cv.update_idletasks()
            dd_w = max(210, int(sel_cv.winfo_width() or 210))
            sx = sel_cv.winfo_rootx()
            sy = sel_cv.winfo_rooty()

            pad_v = 6
            row_h = 34
            max_list_h = min(204, len(cat_opts) * row_h)
            box_h = max_list_h + 2 * pad_v

            dd_shell, dd_cv_wrap, d_bg_id, d_sh_mgr = _create_layered_popover(
                panel_shell, dd_w, box_h, radius=10, border_hex="#CBD5E1", border_px=1.25,
            )
            self._cat_dropdown = dd_shell

            need_scroll = len(cat_opts) * row_h > max_list_h
            inner_w = dd_w - 4
            dd_body = tk.Frame(dd_cv_wrap, bg="#FFFFFF", bd=0, highlightthickness=0)
            dd_cv_wrap.create_window(2, pad_v, window=dd_body, anchor="nw", width=inner_w, height=max_list_h)

            dd_cv = tk.Canvas(dd_body, bg="#FFFFFF", bd=0, highlightthickness=0)
            dd_cv.pack(side="left", fill="both", expand=True)
            if need_scroll:
                dd_sb = _ThinScrollbar(dd_body, command=dd_cv.yview, bg="#FFFFFF", width=9)
                dd_cv.configure(yscrollcommand=dd_sb.set)
                dd_sb.pack(side="right", fill="y", padx=(0, 2))
            cv_w = inner_w - (11 if need_scroll else 0)

            rows_wrap = tk.Frame(dd_cv, bg="#FFFFFF")
            dd_cv.create_window((0, 0), window=rows_wrap, anchor="nw", width=cv_w)
            row_w = max(180, cv_w - 10)

            for opt in cat_opts:
                is_cur = (opt == draft["categoria"])
                r_cv = tk.Canvas(rows_wrap, width=cv_w, height=row_h, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
                r_cv.pack(fill="x")
                r_st = {"hov": False, "refs": []}

                def _draw_opt(rcv=r_cv, st=r_st, val=opt, cur=is_cur):
                    rcv.delete("all")
                    st["refs"] = []
                    if cur:
                        pill = _make_box_img(row_w, row_h - 2, 7, _hex_to_rgba(_C["group_active"]), master=rcv)
                        st["refs"].append(pill)
                        rcv.create_image(5, 1, image=pill, anchor="nw")
                        fg_c, fn = _C["primary"], _get_font(10, "semibold")
                    elif st["hov"]:
                        pill = _make_box_img(row_w, row_h - 2, 7, _hex_to_rgba(_C["hover"]), master=rcv)
                        st["refs"].append(pill)
                        rcv.create_image(5, 1, image=pill, anchor="nw")
                        fg_c, fn = _C["primary"], _get_font(10)
                    else:
                        fg_c, fn = "#1E293B", _get_font(10)
                    rcv.create_text(15, row_h // 2, text=val, font=fn, fill=fg_c, anchor="w")
                    if cur:
                        rcv.create_image(cv_w - 18, row_h // 2, image=self._ico_check_dark, anchor="center")

                _draw_opt()
                r_cv.bind("<Button-1>", lambda _, val=opt: (draft.__setitem__("categoria", val), self._close_cat_dropdown()))
                r_cv.bind("<Enter>", lambda _, d=_draw_opt, st=r_st: (st.__setitem__("hov", True), d()))
                r_cv.bind("<Leave>", lambda _, d=_draw_opt, st=r_st: (st.__setitem__("hov", False), d()))
                if need_scroll:
                    r_cv.bind("<MouseWheel>", lambda e: dd_cv.yview_scroll(-1 * (e.delta // 120), "units"))

            dd_shell._opt_rows = rows_wrap
            rows_wrap.update_idletasks()
            dd_cv.configure(scrollregion=(0, 0, cv_w, len(cat_opts) * row_h))
            if need_scroll:
                dd_cv.bind("<MouseWheel>", lambda e: dd_cv.yview_scroll(-1 * (e.delta // 120), "units"))

            scr_h = self.winfo_screenheight()
            dy = (sy + 40) if (sy + 40 + box_h <= scr_h - 12) else max(8, sy - box_h - 4)
            _place_layered_popover(
                dd_shell, dd_cv_wrap, d_bg_id, d_sh_mgr, sx, dy, dd_w, box_h,
                radius=10, border_hex="#CBD5E1", border_px=1.25,
            )
            dd_shell.bind("<Escape>", lambda _e: self._close_cat_dropdown())
            _draw_cat_select()

        sel_cv.bind("<Configure>", _draw_cat_select)
        sel_cv.bind("<Button-1>", _toggle_cat_dropdown)

        # 4) Ações à direita: Limpar Filtros + Aplicar Filtros
        acts_row = tk.Frame(grid_f, bg="#FFFFFF")
        acts_row.grid(row=1, column=3, sticky="e", pady=(6, 0))

        def _apply():
            v_min = get_min_val()
            v_max = get_max_val()
            if v_min is not None and v_max is not None and v_min > v_max:
                v_min, v_max = v_max, v_min
            self._filter_saldo_status = draft["status"]
            self._filter_min_saldo = v_min
            self._filter_max_saldo = v_max
            self._filter_categoria = draft["categoria"]
            self._page_idx = 0
            self.close_active_popups()
            self._apply_filters_and_draw()

        def _clear():
            self._close_cat_dropdown()
            draft["status"] = "Todos"
            draft["categoria"] = "Todas as categorias"
            reset_min()
            reset_max()
            _sync_st()
            _draw_cat_select()
            self._filter_saldo_status = "Todos"
            self._filter_min_saldo = None
            self._filter_max_saldo = None
            self._filter_categoria = "Todas as categorias"
            self._page_idx = 0
            self._apply_filters_and_draw()

        lbl_clr = _CrispText(
            acts_row,
            text="Limpar Filtros",
            font=_get_font(10, "semibold"),
            fg="#334155",
            bg="#FFFFFF",
            cursor="hand2",
            padx=10,
        )
        lbl_clr.pack(side="left", padx=(0, 8))
        lbl_clr.bind("<Button-1>", lambda _: _clear())
        lbl_clr.bind("<Enter>", lambda _: lbl_clr.set_style(fg=_C["primary"]))
        lbl_clr.bind("<Leave>", lambda _: lbl_clr.set_style(fg="#334155"))

        _PillButton(
            acts_row,
            text="Aplicar Filtros",
            font=_get_font(10, "semibold"),
            fg="#FFFFFF",
            bg_hex=_C["primary"],
            hover_hex=_C["primary_hover"],
            parent_bg="#FFFFFF",
            radius=9,
            height=36,
            padx=16,
            command=_apply,
        ).pack(side="left")

        panel.update_idletasks()
        ph = panel.winfo_reqheight()
        box_h = ph + 12
        panel_cv.itemconfig(p_win, width=pw - 4, height=ph)

        def _place_filter():
            if not panel_shell.winfo_exists() or not self._tcard.winfo_exists():
                return
            self._tcard.update_idletasks()
            self._toolbar.update_idletasks()
            px = self._tcard.winfo_rootx() + 16
            if self._toolbar.winfo_height() > 10:
                py = self._toolbar.winfo_rooty() + self._toolbar.winfo_height() + 4
            else:
                py = self._tcard.winfo_rooty() + 58
            _place_layered_popover(
                panel_shell, panel_cv, p_bg_id, p_sh_mgr, px, py, pw, box_h,
                radius=12, border_hex="#CBD5E1", border_px=1.25,
            )

        def _outside_filter(ev):
            if self._filter_panel is None or not panel_shell.winfo_exists():
                return
            try:
                x1, y1 = panel_shell.winfo_rootx(), panel_shell.winfo_rooty()
                in_p = (x1 <= ev.x_root <= x1 + panel_shell.winfo_width() and y1 <= ev.y_root <= y1 + panel_shell.winfo_height())
                in_dd = False
                if self._cat_dropdown is not None and self._cat_dropdown.winfo_exists():
                    dx1, dy1 = self._cat_dropdown.winfo_rootx(), self._cat_dropdown.winfo_rooty()
                    in_dd = (dx1 <= ev.x_root <= dx1 + self._cat_dropdown.winfo_width() and dy1 <= ev.y_root <= dy1 + self._cat_dropdown.winfo_height())
                bx1, by1 = self._btn_filtros.winfo_rootx(), self._btn_filtros.winfo_rooty()
                in_btn = (bx1 <= ev.x_root <= bx1 + self._btn_filtros.winfo_width() and by1 <= ev.y_root <= by1 + self._btn_filtros.winfo_height())
                if not (in_p or in_dd or in_btn):
                    self.close_active_popups()
            except Exception:
                self.close_active_popups()

        panel_shell.bind("<Escape>", lambda _e: self.close_active_popups())
        panel_shell.after_idle(lambda: setattr(panel_shell, "_outside_bind_id", top_win.bind("<Button-1>", _outside_filter, add="+")) if panel_shell.winfo_exists() else None)
        _place_filter()
        self._sync_filter_btn()
        panel_shell.after_idle(_draw_cat_select)

    # ── Exportação CSV ───────────────────────────────────────────────────────

    def _export_csv(self):
        self.close_active_popups()
        path = filedialog.asksaveasfilename(
            title="Exportar Relatório de Clientes",
            defaultextension=".csv",
            initialfile="resumo_clientes.csv",
            filetypes=[("Planilha CSV", "*.csv")],
        )
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(["Cliente", "Telefone / WhatsApp", "Situação", "Limite a Prazo", "Saldo Devedor", "Limite Disponível", "Status"])
            for r in self._filtered:
                writer.writerow([
                    r["nome"],
                    r["telefone"],
                    "Ativo" if r["ativo"] else "Desativado",
                    f"{r['limite_prazo']:.2f}".replace(".", ","),
                    f"{r['saldo_devedor']:.2f}".replace(".", ","),
                    f"{r['limite_disponivel']:.2f}".replace(".", ","),
                    r["status"],
                ])
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast("Relatório exportado com sucesso!")

    # ── Modais: Registrar Pagamento / Receber e Histórico ────────────────────

    def open_pagamento_modal(
        self,
        row: dict | None = None,
        initial_val: float | None = None,
        pedido_numero: int | str | None = None,
        on_saved=None,
    ):
        """Modal moderno arredondado para Registrar Pagamento (+ Registrar Pagamento / Receber)."""
        self.close_active_popups()
        self._admin.close_active_popups()
        if not self._rows_all:
            self._rows_all, self._kpis = get_resumo_clientes()
        if not self._rows_all:
            return

        # Se aberto via '+ Registrar Pagamento' (row is None), inicia com placeholder 'Selecione o cliente'
        target = row

        top = self._admin.winfo_toplevel()
        top.update_idletasks()
        rx, ry, rw, rh = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

        width, base_height = 458, 614
        misto_extra_h = 84
        modal_h = [base_height]
        scrim = tk.Toplevel(top)
        scrim.overrideredirect(True)
        scrim.configure(bg="#000000")
        try:
            scrim.attributes("-alpha", 0.42)
        except Exception:
            pass
        scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
        _set_win32_owner(scrim, top)

        TRANSP = "#010203"
        dlg = tk.Toplevel(top)
        dlg.overrideredirect(True)
        dlg.configure(bg=TRANSP)
        try:
            dlg.attributes("-transparentcolor", TRANSP)
        except Exception:
            TRANSP = "#FFFFFF"
            dlg.configure(bg="#FFFFFF")
        x = rx + (rw - width) // 2
        y = ry + (rh - base_height) // 2
        dlg.geometry(f"{width}x{base_height}+{x}+{y}")
        # Mesmo owner Win32 do app pai (top), sem -topmost global, mantendo ordem dlg > scrim > top
        _set_win32_owner(dlg, top)
        scrim.lift(top)
        dlg.lift(scrim)

        self._admin._active_modal = dlg
        self._admin._active_scrim = scrim
        close_fn = self._admin.close_active_popups

        def _on_scrim_click(_=None):
            close_fn()
            _bring_window_front(top)

        def _on_dlg_click(event=None):
            try:
                had_focus = top.focus_displayof() is not None
                top.lift()
                if scrim.winfo_exists():
                    scrim.lift(top)
                    dlg.lift(scrim)
                else:
                    dlg.lift(top)
                if not had_focus:
                    _bring_window_front(dlg)
                    w = getattr(event, "widget", None)
                    if w is not None and isinstance(w, tk.Entry):
                        dlg.after_idle(lambda ew=w: ew.focus_set() if ew.winfo_exists() else None)
            except Exception:
                pass

        scrim.bind("<Button-1>", _on_scrim_click)
        dlg.bind("<Button-1>", _on_dlg_click, add="+")

        # Fundo branco com cantos arredondados sem halo nos 4 cantos
        bg_cv = tk.Canvas(dlg, width=width, height=base_height, bg=TRANSP, bd=0, highlightthickness=0)
        bg_cv.pack(fill="both", expand=True)
        bg_win_id = [None]
        content = tk.Frame(bg_cv, bg="#FFFFFF", bd=0, highlightthickness=0)

        def _render_dlg_bg(h_px: int):
            modal_h[0] = h_px
            ny = max(ry + 8, ry + (rh - h_px) // 2)
            dlg.geometry(f"{width}x{h_px}+{x}+{ny}")
            bg_cv.configure(width=width, height=h_px)
            bg_cv.delete("dlg_bg")
            if TRANSP != "#FFFFFF":
                box_pil = _make_box_pil(width, h_px, 14, (255, 255, 255, 255), (203, 213, 225, 255), border_px=1.2)
                key_rgb = (1, 2, 3)
                px_data = box_pil.load()
                for yy in range(h_px):
                    for xx in range(width):
                        r_, g_, b_, a_ = px_data[xx, yy]
                        if a_ < 150:
                            px_data[xx, yy] = (key_rgb[0], key_rgb[1], key_rgb[2], 255)
                        elif a_ < 255:
                            px_data[xx, yy] = (203, 213, 225, 255)
                bg_img = ImageTk.PhotoImage(box_pil, master=bg_cv)
            else:
                bg_img = _make_box_img(width, h_px, 14, (255, 255, 255, 255), (203, 213, 225, 255), border_px=1.2, master=bg_cv)
            bg_cv._bg_img = bg_img
            bg_cv.create_image(0, 0, image=bg_img, anchor="nw", tags=("dlg_bg",))
            bg_cv.tag_lower("dlg_bg")
            if bg_win_id[0] is None:
                bg_win_id[0] = bg_cv.create_window(12, 10, window=content, anchor="nw", width=width - 24, height=h_px - 20)
            else:
                bg_cv.itemconfig(bg_win_id[0], width=width - 24, height=h_px - 20)

        _render_dlg_bg(base_height)

        # Cabeçalho limpo
        hdr = tk.Frame(content, bg="#FFFFFF", height=42)
        hdr.pack(side="top", fill="x", padx=12, pady=(4, 2))
        hdr.pack_propagate(False)
        _CrispText(hdr, text="Registrar Pagamento", font=_get_font(14.5, "bold"), fg=_C["primary"], bg="#FFFFFF").pack(side="left", pady=4)
        btn_x = _make_close_btn(hdr, lambda: (close_fn(), _bring_window_front(top)), bg_hex="#FFFFFF", size=30)
        btn_x.pack(side="right", pady=6)
        tk.Frame(content, bg="#E2E8F0", height=1).pack(side="top", fill="x", padx=12, pady=(2, 10))

        # Empacotar rodapé ANTES do corpo para nunca comprimir/cortar os botões
        footer = tk.Frame(content, bg="#FFFFFF", height=54)
        footer.pack(side="bottom", fill="x", padx=12, pady=(2, 8))
        footer.pack_propagate(False)

        body = tk.Frame(content, bg="#FFFFFF", padx=12)
        body.pack(side="top", fill="both", expand=True)

        selected_row = [target]
        modal_popups = {"cli": None, "cal": None}

        def _close_modal_popups():
            for k in ("cli", "cal"):
                w = modal_popups.get(k)
                modal_popups[k] = None
                if w is not None:
                    try:
                        w.destroy()
                    except Exception:
                        pass
            _draw_cli_select()

        def _fmt_cli_label(r_item: dict) -> str:
            tel = str(r_item.get("telefone") or "").strip()
            if tel and tel != "—":
                return f"{r_item['nome']} - {tel}"
            return r_item["nome"]

        cw = width - 48  # ~410px

        # ── 1. Cliente (Select estilizado) ───────────────────────────────────
        _CrispText(body, text="Cliente", font=_get_font(10, "semibold"), fg="#1E293B", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        cli_cv = tk.Canvas(body, width=cw, height=38, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        cli_cv.pack(fill="x", pady=(0, 10))
        cli_state = {"bg": None}

        def _draw_cli_select(_=None):
            if not cli_cv.winfo_exists():
                return
            sw = int(cli_cv.winfo_width() or cw)
            if sw < 100:
                sw = cw
            dd_open = modal_popups["cli"] is not None
            b_col = _hex_to_rgba(_C["primary"]) if dd_open else (184, 196, 212, 255)
            img = _make_box_img(sw, 38, 8, (255, 255, 255, 255), b_col, border_px=1.35 if dd_open else 1.2, master=cli_cv)
            cli_state["bg"] = img
            cli_cv.delete("all")
            cli_cv.create_image(0, 0, image=img, anchor="nw")
            if selected_row[0] is None:
                cli_cv.create_text(13, 19, text="Selecione o cliente", font=_get_font(10.5), fill="#94A3B8", anchor="w")
            else:
                lbl = _fmt_cli_label(selected_row[0])
                cli_cv.create_text(13, 19, text=lbl, font=_get_font(10.5), fill="#0B1B33", anchor="w")
            cli_cv.create_image(sw - 16, 19, image=self._ico_caret_up if dd_open else self._ico_caret_down, anchor="center")

        # ── 2. Saldo Devedor Atual (Leitura) ─────────────────────────────────
        _CrispText(body, text="Saldo Devedor Atual (Leitura)", font=_get_font(10, "semibold"), fg="#1E293B", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        ro_cv = tk.Canvas(body, width=cw, height=38, bg="#FFFFFF", bd=0, highlightthickness=0)
        ro_cv.pack(fill="x", pady=(0, 10))
        ro_state = {"bg": None}

        def _draw_saldo_ro():
            sw = int(ro_cv.winfo_width() or cw)
            if sw < 100:
                sw = cw
            img = _make_box_img(sw, 38, 8, (241, 245, 249, 255), (203, 213, 225, 255), border_px=1.1, master=ro_cv)
            ro_state["bg"] = img
            ro_cv.delete("all")
            ro_cv.create_image(0, 0, image=img, anchor="nw")
            if selected_row[0] is None:
                ro_cv.create_text(13, 19, text="R$ 0,00", font=_get_font(10.5), fill="#94A3B8", anchor="w")
            else:
                ro_cv.create_text(13, 19, text=_format_brl(selected_row[0]["saldo_devedor"]), font=_get_font(10.5), fill="#475569", anchor="w")

        ro_cv.bind("<Configure>", lambda _: _draw_saldo_ro())

        # ── 3. Valor do Pagamento (R$) ───────────────────────────────────────
        _CrispText(body, text="Valor do Pagamento (R$)", font=_get_font(10, "semibold"), fg="#1E293B", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        val_cv = tk.Canvas(body, width=cw, height=40, bg="#FFFFFF", bd=0, highlightthickness=0)
        val_cv.pack(fill="x", pady=(0, 10))
        val_state = {"focused": True, "bg": None}

        def _draw_val_box():
            sw = int(val_cv.winfo_width() or cw)
            if sw < 100:
                sw = cw
            scale = 4
            W, H = sw * scale, 40 * scale
            im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            rad = 8 * scale
            bw = int(round((1.4 if val_state["focused"] else 1.2) * scale))
            bcol = _hex_to_rgba(_C["primary"]) if val_state["focused"] else (184, 196, 212, 255)
            d.rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=bcol)
            d.rounded_rectangle([bw, bw, W - 1 - bw, H - 1 - bw], radius=max(1, rad - bw), fill=(255, 255, 255, 255))
            # Faixa esquerda R$ cinza suave
            pfx_w = 44 * scale
            d.pieslice([bw, bw, bw + 2 * max(1, rad - bw), bw + 2 * max(1, rad - bw)], 180, 270, fill=(241, 245, 249, 255))
            d.pieslice([bw, H - 1 - bw - 2 * max(1, rad - bw), bw + 2 * max(1, rad - bw), H - 1 - bw], 90, 180, fill=(241, 245, 249, 255))
            d.rectangle([bw + max(1, rad - bw), bw, pfx_w, H - 1 - bw], fill=(241, 245, 249, 255))
            d.rectangle([bw, bw + max(1, rad - bw), pfx_w, H - 1 - bw - max(1, rad - bw)], fill=(241, 245, 249, 255))
            d.line([(pfx_w, bw), (pfx_w, H - 1 - bw)], fill=(203, 213, 225, 255), width=scale)

            img = ImageTk.PhotoImage(im.resize((sw, 40), Image.Resampling.BOX), master=val_cv)
            val_state["bg"] = img
            val_cv.delete("box")
            val_cv.create_image(0, 0, image=img, anchor="nw", tags=("box",))
            val_cv.create_text(22, 20, text="R$", font=_get_font(10.5, "semibold"), fill="#475569", anchor="center", tags=("box",))
            val_cv.tag_lower("box")

        if initial_val is not None and initial_val > 0:
            init_v = f"{float(initial_val):.2f}".replace(".", ",")
        elif target is not None and target["saldo_devedor"] > 0:
            init_v = f"{target['saldo_devedor']:.2f}".replace(".", ",")
        else:
            init_v = ""
        sv_val = tk.StringVar(value=init_v)
        ent_val = tk.Entry(
            val_cv,
            textvariable=sv_val,
            font=_get_font(11.5, "semibold"),
            fg="#0B1B33",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_C["primary"],
        )
        ent_val.place(x=54, y=8, relwidth=1.0, width=-66, height=24)
        val_cv.bind("<Configure>", lambda _: _draw_val_box())
        ent_val.bind("<FocusIn>", lambda _: (_close_modal_popups(), val_state.__setitem__("focused", True), _draw_val_box()))
        ent_val.bind("<FocusOut>", lambda _: (val_state.__setitem__("focused", False), _draw_val_box()))

        # ── 4. Forma de Pagamento (Dinheiro | PIX | Cartão | Misto) ──────────
        _CrispText(body, text="Forma de Pagamento", font=_get_font(10, "semibold"), fg="#1E293B", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        forma_opts = ("Dinheiro", "PIX", "Cartão", "Misto")
        forma_sel = ["PIX"]
        seg_cv = tk.Canvas(body, width=cw, height=38, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        seg_cv.pack(fill="x", pady=(0, 8))
        seg_state = {"bg": None, "hover": None}

        # Container dinâmico arredondado para pagamento Misto (Dinheiro + PIX + Cartão)
        misto_wrap = tk.Frame(body, bg="#FFFFFF")
        misto_vars = {
            "Dinheiro": tk.StringVar(value=""),
            "PIX": tk.StringVar(value=""),
            "Cartão": tk.StringVar(value=""),
        }
        misto_is_ph = {"Dinheiro": True, "PIX": True, "Cartão": True}
        misto_syncing = [False]

        misto_card_h = 76
        misto_cv = tk.Canvas(misto_wrap, width=cw, height=misto_card_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        misto_cv.pack(fill="x", pady=(0, 8))
        misto_card_state = {"bg": None}

        misto_inner = tk.Frame(misto_cv, bg="#F8FAFC", bd=0, highlightthickness=0)
        misto_win = misto_cv.create_window(10, 8, window=misto_inner, anchor="nw", width=cw - 20, height=misto_card_h - 16)
        misto_inner.columnconfigure((0, 1, 2), weight=1, uniform="misto_col")

        def _draw_misto_card(_=None):
            sw = int(misto_cv.winfo_width() or cw)
            if sw < 120:
                sw = cw
            img = _make_box_img(sw, misto_card_h, 10, (248, 250, 252, 255), (203, 213, 225, 255), border_px=1.15, master=misto_cv)
            misto_card_state["bg"] = img
            misto_cv.delete("mbg")
            misto_cv.create_image(0, 0, image=img, anchor="nw", tags=("mbg",))
            misto_cv.tag_lower("mbg")
            misto_cv.itemconfig(misto_win, width=max(100, sw - 20), height=misto_card_h - 16)

        misto_cv.bind("<Configure>", _draw_misto_card)

        misto_entries = {}
        for c_m, m_name in enumerate(("Dinheiro", "PIX", "Cartão")):
            cell_m = tk.Frame(misto_inner, bg="#F8FAFC")
            cell_m.grid(row=0, column=c_m, sticky="ew", padx=(0 if c_m == 0 else 8, 0))
            _CrispText(cell_m, text=m_name, font=_get_font(9.5, "semibold"), fg="#334155", bg="#F8FAFC").pack(anchor="w", pady=(0, 4))

            inp_cv = tk.Canvas(cell_m, height=34, bg="#F8FAFC", bd=0, highlightthickness=0)
            inp_cv.pack(fill="x")
            inp_st = {"focused": False, "bg": None}

            def _redraw_m_inp(cv_i=inp_cv, st_i=inp_st):
                iw = max(80, int(cv_i.winfo_width() or 120))
                b_col = _hex_to_rgba(_C["primary"]) if st_i["focused"] else (184, 196, 212, 255)
                b_px = 1.4 if st_i["focused"] else 1.15
                box_i = _make_box_img(iw, 34, 8, (255, 255, 255, 255), b_col, border_px=b_px, master=cv_i)
                st_i["bg"] = box_i
                cv_i.delete("ibg")
                cv_i.create_image(0, 0, image=box_i, anchor="nw", tags=("ibg",))
                cv_i.create_text(10, 17, text="R$", font=_get_font(9.5, "semibold"), fill="#64748B", anchor="w", tags=("ibg",))
                cv_i.tag_lower("ibg")

            misto_vars[m_name].set("0,00")
            m_ent = tk.Entry(
                inp_cv,
                textvariable=misto_vars[m_name],
                font=_get_font(10.5, "semibold"),
                fg="#94A3B8",
                bg="#FFFFFF",
                bd=0,
                highlightthickness=0,
                insertbackground=_C["primary"],
            )
            m_ent.place(x=31, y=6, relwidth=1.0, width=-39, height=22)

            def _m_fin(_, mn=m_name, e_w=m_ent, r_fn=_redraw_m_inp, st_i=inp_st):
                _close_modal_popups()
                st_i["focused"] = True
                if misto_is_ph[mn]:
                    misto_is_ph[mn] = False
                    e_w.configure(fg="#0B1B33")
                    misto_vars[mn].set("")
                r_fn()

            def _m_fout(_, mn=m_name, e_w=m_ent, r_fn=_redraw_m_inp, st_i=inp_st):
                st_i["focused"] = False
                if not misto_vars[mn].get().strip():
                    misto_is_ph[mn] = True
                    e_w.configure(fg="#94A3B8")
                    misto_vars[mn].set("0,00")
                r_fn()

            inp_cv.bind("<Configure>", lambda _, r_fn=_redraw_m_inp: r_fn())
            inp_cv.bind("<Button-1>", lambda _, e_w=m_ent: e_w.focus_set())
            m_ent.bind("<FocusIn>", _m_fin)
            m_ent.bind("<FocusOut>", _m_fout)
            misto_entries[m_name] = m_ent

        def _sync_misto_sum(*_):
            if forma_sel[0] != "Misto" or misto_syncing[0]:
                return
            misto_syncing[0] = True
            total_m = 0.0
            for m_name in ("Dinheiro", "PIX", "Cartão"):
                if misto_is_ph[m_name]:
                    continue
                pv = _parse_brl(misto_vars[m_name].get())
                if pv and pv > 0:
                    total_m += pv
            total_m = round(total_m, 2)
            sv_val.set(f"{total_m:.2f}".replace(".", ",") if total_m > 0 else "")
            misto_syncing[0] = False

        def _set_misto_val(m_name: str, text_val: str):
            ent_w = misto_entries[m_name]
            if str(text_val or "").strip():
                misto_is_ph[m_name] = False
                ent_w.configure(fg="#0B1B33")
                misto_vars[m_name].set(str(text_val))
            else:
                misto_is_ph[m_name] = True
                ent_w.configure(fg="#94A3B8")
                misto_vars[m_name].set("0,00")

        for mv in misto_vars.values():
            mv.trace_add("write", _sync_misto_sum)

        # Âncora para inserir o bloco Misto exatamente entre Forma e Data do Pagamento
        lbl_data = _CrispText(body, text="Data do Pagamento", font=_get_font(10, "semibold"), fg="#1E293B", bg="#FFFFFF")
        lbl_data.pack(anchor="w", pady=(2, 4))

        def _sync_misto_visibility():
            is_m = (forma_sel[0] == "Misto")
            if is_m:
                ent_val.configure(state="readonly", readonlybackground="#F8FAFC")
                misto_wrap.pack(fill="x", before=lbl_data)
                _render_dlg_bg(base_height + misto_extra_h)
                _draw_misto_card()
                _sync_misto_sum()
                misto_entries["Dinheiro"].focus_set()
            else:
                misto_wrap.pack_forget()
                ent_val.configure(state="normal")
                _render_dlg_bg(base_height)

        def _draw_seg():
            sw = int(seg_cv.winfo_width() or cw)
            if sw < 120:
                sw = cw
            scale = 4
            W, H = sw * scale, 38 * scale
            rad = 8 * scale
            bw = int(round(1.2 * scale))
            n_seg = len(forma_opts)

            im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=(203, 213, 225, 255))
            d.rounded_rectangle([bw, bw, W - 1 - bw, H - 1 - bw], radius=max(1, rad - bw), fill=(255, 255, 255, 255))

            inner_im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            di = ImageDraw.Draw(inner_im)
            seg_w = W / float(n_seg)
            for idx_f, opt_f in enumerate(forma_opts):
                x0 = int(round(idx_f * seg_w))
                x1 = int(round((idx_f + 1) * seg_w))
                if opt_f == forma_sel[0]:
                    di.rectangle([max(bw, x0), bw, min(W - 1 - bw, x1), H - 1 - bw], fill=_hex_to_rgba(_C["primary"]))
                elif seg_state["hover"] == opt_f:
                    di.rectangle([max(bw, x0), bw, min(W - 1 - bw, x1), H - 1 - bw], fill=_hex_to_rgba(_C["hover"]))

            mask = Image.new("L", (W, H), 0)
            ImageDraw.Draw(mask).rounded_rectangle([bw, bw, W - 1 - bw, H - 1 - bw], radius=max(1, rad - bw), fill=255)
            clipped = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            clipped.paste(inner_im, (0, 0), mask)
            im.alpha_composite(clipped)

            d2 = ImageDraw.Draw(im)
            for idx_d in range(1, n_seg):
                dx = int(round(idx_d * seg_w))
                d2.line([(dx, bw), (dx, H - 1 - bw)], fill=(203, 213, 225, 255), width=scale)

            img = ImageTk.PhotoImage(im.resize((sw, 38), Image.Resampling.BOX), master=seg_cv)
            seg_state["bg"] = img
            seg_cv.delete("all")
            seg_cv.create_image(0, 0, image=img, anchor="nw")
            for idx_f, opt_f in enumerate(forma_opts):
                cx_s = (idx_f + 0.5) * (sw / float(n_seg))
                act = (opt_f == forma_sel[0])
                seg_cv.create_text(
                    cx_s, 17.5,
                    text=opt_f,
                    font=_get_font(10, "semibold"),
                    fill="#FFFFFF" if act else "#1E293B",
                    anchor="center",
                )

        def _on_seg_click(event):
            _close_modal_popups()
            sw = max(120, int(seg_cv.winfo_width() or cw))
            n_seg = len(forma_opts)
            idx_c = min(n_seg - 1, max(0, int(event.x / (sw / float(n_seg)))))
            prev_f = forma_sel[0]
            forma_sel[0] = forma_opts[idx_c]
            _draw_seg()
            if (prev_f == "Misto") != (forma_sel[0] == "Misto"):
                _sync_misto_visibility()

        def _on_seg_motion(event):
            sw = max(120, int(seg_cv.winfo_width() or cw))
            n_seg = len(forma_opts)
            idx_c = min(n_seg - 1, max(0, int(event.x / (sw / float(n_seg)))))
            h_opt = forma_opts[idx_c]
            if h_opt != seg_state["hover"]:
                seg_state["hover"] = h_opt
                _draw_seg()

        seg_cv.bind("<Configure>", lambda _: _draw_seg())
        seg_cv.bind("<Button-1>", _on_seg_click)
        seg_cv.bind("<Motion>", _on_seg_motion)
        seg_cv.bind("<Leave>", lambda _: (seg_state.__setitem__("hover", None), _draw_seg()))

        # ── 5. Data do Pagamento (label já empacotado acima como âncora) ─────
        dt_cv = tk.Canvas(body, width=cw, height=38, bg="#FFFFFF", bd=0, highlightthickness=0)
        dt_cv.pack(fill="x", pady=(0, 12))
        dt_state = {"focused": False, "bg": None}
        ico_cal = _make_calendar_icon((16, 16), color=(71, 85, 105, 255), master=dt_cv)
        dt_cv._ico_cal = ico_cal

        def _draw_dt_box():
            sw = int(dt_cv.winfo_width() or cw)
            if sw < 100:
                sw = cw
            bcol = _hex_to_rgba(_C["primary"]) if dt_state["focused"] else (184, 196, 212, 255)
            img = _make_box_img(sw, 38, 8, (255, 255, 255, 255), bcol, border_px=1.35 if dt_state["focused"] else 1.2, master=dt_cv)
            dt_state["bg"] = img
            dt_cv.delete("box")
            dt_cv.create_image(0, 0, image=img, anchor="nw", tags=("box",))
            dt_cv.create_image(sw - 18, 19, image=ico_cal, anchor="center", tags=("box", "cal_btn"))
            dt_cv.tag_lower("box")

        sv_data = tk.StringVar(value=datetime.date.today().strftime("%d/%m/%Y"))
        ent_data = tk.Entry(
            dt_cv,
            textvariable=sv_data,
            font=_get_font(10.5),
            fg="#0B1B33",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_C["primary"],
        )
        ent_data.place(x=13, y=7, relwidth=1.0, width=-52, height=24)
        dt_cv.bind("<Configure>", lambda _: _draw_dt_box())
        ent_data.bind("<FocusIn>", lambda _: (_close_modal_popups(), dt_state.__setitem__("focused", True), _draw_dt_box()))
        ent_data.bind("<FocusOut>", lambda _: (dt_state.__setitem__("focused", False), _draw_dt_box()))

        def _toggle_cal_popup(event=None):
            sw = int(dt_cv.winfo_width() or cw)
            if event is not None and event.x < sw - 38:
                ent_data.focus_set()
                return
            if modal_popups["cal"] is not None:
                _close_modal_popups()
                return
            _close_modal_popups()

            # Determina mês inicial a partir do campo Data
            base_dt = datetime.date.today()
            try:
                base_dt = datetime.datetime.strptime(sv_data.get().strip(), "%d/%m/%Y").date()
            except Exception:
                pass
            cal_view = {"y": base_dt.year, "m": base_dt.month}

            cal_w, cal_h = 248, 224
            cal_shell, cal_cv, c_bg_id, c_sh_mgr = _create_layered_popover(
                dlg, cal_w, cal_h, radius=10, border_hex="#CBD5E1", border_px=1.25,
            )
            modal_popups["cal"] = cal_shell
            cal_in = tk.Frame(cal_cv, bg="#FFFFFF")
            cal_cv.create_window(2, 6, window=cal_in, anchor="nw", width=cal_w - 4, height=cal_h - 10)

            meses_pt = ("", "Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez")

            def _render_cal():
                for ch in cal_in.winfo_children():
                    ch.destroy()
                yy, mm = cal_view["y"], cal_view["m"]
                top_bar = tk.Frame(cal_in, bg="#FFFFFF")
                top_bar.pack(fill="x", padx=10, pady=(2, 6))
                b_prev = tk.Label(top_bar, text="‹", font=_get_font(12, "bold"), fg="#334155", bg="#FFFFFF", cursor="hand2", padx=6)
                b_prev.pack(side="left")
                b_prev.bind("<Button-1>", lambda _: (cal_view.update(y=yy - 1 if mm == 1 else yy, m=12 if mm == 1 else mm - 1), _render_cal()))
                _CrispText(top_bar, text=f"{meses_pt[mm]} {yy}", font=_get_font(10.5, "semibold"), fg=_C["primary"], bg="#FFFFFF", anchor="center").pack(side="left", expand=True)
                b_next = tk.Label(top_bar, text="›", font=_get_font(12, "bold"), fg="#334155", bg="#FFFFFF", cursor="hand2", padx=6)
                b_next.pack(side="right")
                b_next.bind("<Button-1>", lambda _: (cal_view.update(y=yy + 1 if mm == 12 else yy, m=1 if mm == 12 else mm + 1), _render_cal()))

                grid_c = tk.Frame(cal_in, bg="#FFFFFF")
                grid_c.pack(fill="both", expand=True, padx=8)
                for c_i, wd in enumerate(("D", "S", "T", "Q", "Q", "S", "S")):
                    grid_c.columnconfigure(c_i, weight=1)
                    tk.Label(grid_c, text=wd, font=_get_font(8.5, "semibold"), fg="#64748B", bg="#FFFFFF").grid(row=0, column=c_i, pady=(0, 3))

                cal_obj = calendar.Calendar(firstweekday=6)
                for r_i, week in enumerate(cal_obj.monthdatescalendar(yy, mm), start=1):
                    for c_i, d_obj in enumerate(week):
                        in_m = (d_obj.month == mm)
                        is_sel = (d_obj.strftime("%d/%m/%Y") == sv_data.get().strip())
                        d_bg = _C["primary"] if is_sel else "#FFFFFF"
                        d_fg = "#FFFFFF" if is_sel else ("#0B1B33" if in_m else "#CBD5E1")
                        dl = tk.Label(
                            grid_c, text=str(d_obj.day),
                            font=_get_font(9.5, "semibold" if is_sel else "normal"),
                            fg=d_fg, bg=d_bg, cursor="hand2" if in_m else "",
                            width=3, pady=2,
                        )
                        dl.grid(row=r_i, column=c_i, padx=1, pady=1)
                        if in_m:
                            dl.bind("<Button-1>", lambda _, dd=d_obj: (sv_data.set(dd.strftime("%d/%m/%Y")), _close_modal_popups()))

            _render_cal()
            dt_cv.update_idletasks()
            dx = max(12, dt_cv.winfo_rootx() + sw - cal_w)
            dy = max(12, dt_cv.winfo_rooty() - cal_h - 4)
            _place_layered_popover(
                cal_shell, cal_cv, c_bg_id, c_sh_mgr, dx, dy, cal_w, cal_h,
                radius=10, border_hex="#CBD5E1", border_px=1.25,
            )

        dt_cv.bind("<Button-1>", _toggle_cal_popup)

        # ── 6. Caixa Prévia "Novo Saldo Devedor após pagamento:" ──────────────
        prev_cv = tk.Canvas(body, width=cw, height=68, bg="#FFFFFF", bd=0, highlightthickness=0)
        prev_cv.pack(fill="x", pady=(0, 8))
        prev_state = {"bg": None}

        def _update_preview(*_):
            sw = int(prev_cv.winfo_width() or cw)
            if sw < 100:
                sw = cw
            img = _make_box_img(sw, 68, 10, _hex_to_rgba(_C["group_active"]), (184, 196, 212, 255), border_px=1.1, master=prev_cv)
            prev_state["bg"] = img
            prev_cv.delete("all")
            prev_cv.create_image(0, 0, image=img, anchor="nw")
            prev_cv.create_text(14, 21, text="Novo Saldo Devedor após pagamento:", font=_get_font(10), fill="#334155", anchor="w")

            if selected_row[0] is None:
                prev_cv.create_text(14, 46, text="Selecione um cliente acima", font=_get_font(12, "semibold"), fill="#64748B", anchor="w")
            else:
                saldo_cur = float(selected_row[0]["saldo_devedor"] or 0.0)
                v_pay = _parse_brl(sv_val.get())
                if v_pay is not None and v_pay > 0:
                    novo = max(0.0, round(saldo_cur - v_pay, 2))
                    txt_val = f"{_format_brl(novo)}  -  {_format_brl(v_pay)}"
                else:
                    txt_val = _format_brl(saldo_cur)
                prev_cv.create_text(14, 46, text=txt_val, font=_get_font(14, "bold"), fill=_C["primary"], anchor="w")

        prev_cv.bind("<Configure>", lambda _: _update_preview())
        sv_val.trace_add("write", _update_preview)

        lbl_err = _CrispText(body, text="", font=_get_font(9.5, "semibold"), fg=_C["danger"], bg="#FFFFFF")
        lbl_err.pack(anchor="w", pady=(0, 4))

        # Handler do Select de Clientes (dropdown dentro do modal)
        def _toggle_cli_dropdown(_=None):
            if modal_popups["cli"] is not None:
                _close_modal_popups()
                return
            _close_modal_popups()
            cli_cv.update_idletasks()
            dd_w = max(260, int(cli_cv.winfo_width() or cw))
            row_h = 34
            pad_v = 6
            max_h = min(204, len(self._rows_all) * row_h)
            box_h = max_h + 2 * pad_v

            dd_shell, dd_cv_wrap, d_bg_id, d_sh_mgr = _create_layered_popover(
                dlg, dd_w, box_h, radius=10, border_hex="#CBD5E1", border_px=1.25,
            )
            modal_popups["cli"] = dd_shell

            need_scroll = len(self._rows_all) * row_h > max_h
            inner_w = dd_w - 4
            dd_body = tk.Frame(dd_cv_wrap, bg="#FFFFFF", bd=0, highlightthickness=0)
            dd_cv_wrap.create_window(2, pad_v, window=dd_body, anchor="nw", width=inner_w, height=max_h)
            dd_cv = tk.Canvas(dd_body, bg="#FFFFFF", bd=0, highlightthickness=0)
            dd_cv.pack(side="left", fill="both", expand=True)
            if need_scroll:
                dd_sb = _ThinScrollbar(dd_body, command=dd_cv.yview, bg="#FFFFFF", width=9)
                dd_cv.configure(yscrollcommand=dd_sb.set)
                dd_sb.pack(side="right", fill="y", padx=(0, 2))
            cv_w = inner_w - (11 if need_scroll else 0)
            rows_wrap = tk.Frame(dd_cv, bg="#FFFFFF")
            dd_cv.create_window((0, 0), window=rows_wrap, anchor="nw", width=cv_w)
            row_w = max(180, cv_w - 10)

            for r_opt in self._rows_all:
                cur_id = selected_row[0]["id"] if selected_row[0] is not None else "__NONE__"
                is_cur = (selected_row[0] is not None) and ((r_opt is selected_row[0]) or (r_opt["id"] is not None and r_opt["id"] == cur_id))
                r_cv = tk.Canvas(rows_wrap, width=cv_w, height=row_h, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
                r_cv.pack(fill="x")
                r_st = {"hov": False, "refs": []}
                opt_lbl = _fmt_cli_label(r_opt)

                def _draw_opt(rcv=r_cv, st=r_st, val_txt=opt_lbl, cur=is_cur):
                    rcv.delete("all")
                    st["refs"] = []
                    if cur:
                        pill = _make_box_img(row_w, row_h - 2, 7, _hex_to_rgba(_C["group_active"]), master=rcv)
                        st["refs"].append(pill)
                        rcv.create_image(5, 1, image=pill, anchor="nw")
                        fg_c, fn = _C["primary"], _get_font(10, "semibold")
                    elif st["hov"]:
                        pill = _make_box_img(row_w, row_h - 2, 7, _hex_to_rgba(_C["hover"]), master=rcv)
                        st["refs"].append(pill)
                        rcv.create_image(5, 1, image=pill, anchor="nw")
                        fg_c, fn = _C["primary"], _get_font(10)
                    else:
                        fg_c, fn = "#1E293B", _get_font(10)
                    rcv.create_text(14, row_h // 2, text=val_txt, font=fn, fill=fg_c, anchor="w")
                    if cur:
                        rcv.create_image(cv_w - 18, row_h // 2, image=self._ico_check_dark, anchor="center")

                _draw_opt()

                def _pick(_, item=r_opt):
                    selected_row[0] = item
                    _close_modal_popups()
                    _draw_saldo_ro()
                    if forma_sel[0] != "Misto":
                        if item["saldo_devedor"] > 0:
                            sv_val.set(f"{item['saldo_devedor']:.2f}".replace(".", ","))
                        else:
                            sv_val.set("")
                    _update_preview()

                r_cv.bind("<Button-1>", _pick)
                r_cv.bind("<Enter>", lambda _, d=_draw_opt, st=r_st: (st.__setitem__("hov", True), d()))
                r_cv.bind("<Leave>", lambda _, d=_draw_opt, st=r_st: (st.__setitem__("hov", False), d()))
                if need_scroll:
                    r_cv.bind("<MouseWheel>", lambda e: dd_cv.yview_scroll(-1 * (e.delta // 120), "units"))

            dd_shell._opt_rows = rows_wrap
            rows_wrap.update_idletasks()
            dd_cv.configure(scrollregion=(0, 0, cv_w, len(self._rows_all) * row_h))
            if need_scroll:
                dd_cv.bind("<MouseWheel>", lambda e: dd_cv.yview_scroll(-1 * (e.delta // 120), "units"))

            sx = cli_cv.winfo_rootx()
            sy = cli_cv.winfo_rooty()
            _place_layered_popover(
                dd_shell, dd_cv_wrap, d_bg_id, d_sh_mgr, sx, sy + 42, dd_w, box_h,
                radius=10, border_hex="#CBD5E1", border_px=1.25,
            )
            _draw_cli_select()

        cli_cv.bind("<Configure>", _draw_cli_select)
        cli_cv.bind("<Button-1>", _toggle_cli_dropdown)

        # ── Rodapé à direita: Cancelar | Confirmar Pagamento (já empacotado) ──

        def _confirm():
            _close_modal_popups()
            if selected_row[0] is None:
                lbl_err.set_style(text="Selecione um cliente antes de confirmar o pagamento.")
                _toggle_cli_dropdown()
                return

            dt_raw = sv_data.get().strip()
            try:
                datetime.datetime.strptime(dt_raw, "%d/%m/%Y")
            except Exception:
                lbl_err.set_style(text="Data inválida. Use o formato dd/mm/aaaa.")
                ent_data.focus_set()
                return

            sel_r = selected_row[0]
            saldo_antes = round(max(0.0, float(sel_r.get("saldo_devedor") or 0.0)), 2)
            pags_nota = []
            if forma_sel[0] == "Misto":
                parcelas = []
                for m_name in ("Dinheiro", "PIX", "Cartão"):
                    if misto_is_ph[m_name]:
                        continue
                    pv = _parse_brl(misto_vars[m_name].get())
                    if pv is not None and pv > 0:
                        parcelas.append((m_name, pv))
                if not parcelas:
                    lbl_err.set_style(text="Informe ao menos um valor em Dinheiro, PIX ou Cartão.")
                    misto_entries["Dinheiro"].focus_set()
                    return
                total_p = round(sum(p[1] for p in parcelas), 2)
                formas_desc = " + ".join(f"{f_n}" for f_n, _ in parcelas)
                for f_n, f_v in parcelas:
                    registrar_pagamento_cliente(
                        cliente_id=sel_r["id"],
                        valor=f_v,
                        forma=f_n,
                        obs=f"Recebimento combinado ({formas_desc})",
                        cliente_nome=sel_r["nome"],
                        data_pagamento=dt_raw,
                        pedido_numero=pedido_numero,
                    )
                val_msg = total_p
                pags_nota = list(parcelas)
            else:
                val = _parse_brl(sv_val.get())
                if val is None or val <= 0:
                    lbl_err.set_style(text="Informe um valor de pagamento maior que zero.")
                    ent_val.focus_set()
                    return
                registrar_pagamento_cliente(
                    cliente_id=sel_r["id"],
                    valor=val,
                    forma=forma_sel[0],
                    obs="Recebimento registrado",
                    cliente_nome=sel_r["nome"],
                    data_pagamento=dt_raw,
                    pedido_numero=pedido_numero,
                )
                val_msg = val
                pags_nota = [(forma_sel[0], val)]

            close_fn()
            self.refresh_data()
            if callable(on_saved):
                try:
                    on_saved()
                except Exception:
                    pass
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(f"Pagamento de {_format_brl(val_msg)} registrado!")

            saldo_rest_pos = max(0.0, round(saldo_antes - val_msg, 2))
            for r_up in (self._rows_all or []):
                if r_up.get("id") == sel_r.get("id"):
                    saldo_rest_pos = round(max(0.0, float(r_up.get("saldo_devedor") or 0.0)), 2)
                    break
            from components.notas_cupom import build_nota_recebimento, show_nota_preview_modal
            tipo_n, dados_n = build_nota_recebimento(
                cliente_nome=sel_r.get("nome", "Cliente"),
                pagamentos=pags_nota,
                total_recebido=val_msg,
                saldo_restante=saldo_rest_pos,
                recibo_num=pedido_numero if pedido_numero not in (None, "") else 1,
                data_hora=f"{dt_raw} {datetime.datetime.now().strftime('%H:%M')}",
            )
            show_nota_preview_modal(self, tipo_n, dados_n, app=self._app)

        _PillButton(
            footer,
            text="Confirmar Pagamento",
            font=_get_font(10, "semibold"),
            fg="#FFFFFF",
            bg_hex=_C["primary"],
            hover_hex=_C["primary_hover"],
            parent_bg="#FFFFFF",
            radius=8,
            height=38,
            padx=18,
            command=_confirm,
        ).pack(side="right", pady=6)

        _PillButton(
            footer,
            text="Cancelar",
            font=_get_font(10, "semibold"),
            fg="#1E293B",
            bg_hex="#FFFFFF",
            hover_hex=_C["hover"],
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=38,
            padx=18,
            command=close_fn,
        ).pack(side="right", padx=(0, 10), pady=6)

        dlg._confirm_fn = _confirm
        dlg._cancel_fn = close_fn
        dlg._select_cli_fn = _toggle_cli_dropdown
        dlg._forma_sel = forma_sel
        dlg._set_forma_fn = lambda f: (forma_sel.__setitem__(0, f), _draw_seg(), _sync_misto_visibility())
        dlg._misto_vars = misto_vars
        dlg._set_misto_val = _set_misto_val
        dlg._sv_val = sv_val
        dlg._sv_data = sv_data
        dlg.bind("<Escape>", lambda _: close_fn())
        ent_val.bind("<Return>", lambda _: _confirm())
        ent_data.bind("<Return>", lambda _: _confirm())
        for me in misto_entries.values():
            me.bind("<Return>", lambda _: _confirm())

        dlg.update_idletasks()
        _draw_cli_select()
        _draw_saldo_ro()
        _draw_val_box()
        _draw_seg()
        _draw_dt_box()
        _update_preview()
        scrim.lift(top)
        dlg.lift(scrim)
        dlg.focus_force()
        ent_val.focus_set()
        ent_val.select_range(0, "end")

    def open_historico_modal(self, row: dict):
        """Modal de histórico financeiro do cliente (vendas a prazo e recebimentos)."""
        self.close_active_popups()
        body, footer = self._admin._create_modal(f"Histórico · {row['nome']}", width=560, height=450)
        close_fn = self._admin.close_active_popups

        # Faixa resumo no topo do modal
        summary = tk.Frame(body, bg=_C["group_active"], highlightbackground="#CBD5E1", highlightthickness=1)
        summary.pack(fill="x", pady=(0, 12))
        s_in = tk.Frame(summary, bg=_C["group_active"])
        s_in.pack(fill="x", padx=12, pady=10)
        _CrispText(
            s_in,
            text=f"Limite: {_format_brl(row['limite_prazo'])}   |   Saldo Devedor: {_format_brl(row['saldo_devedor'])}   |   Disponível: {_format_brl(row['limite_disponivel'])}",
            font=_get_font(9.5, "semibold"),
            fg=_C["primary"],
            bg=_C["group_active"],
        ).pack(anchor="w")

        hist = get_historico_cliente(row["id"], row["nome"])
        list_wrap = tk.Frame(body, bg=_C["bg"])
        list_wrap.pack(fill="both", expand=True)

        if not hist:
            _CrispText(
                list_wrap,
                text="Nenhuma movimentação a prazo ou recebimento registrado para este cliente.",
                font=_get_font(10), fg=_C["muted"], bg=_C["bg"],
            ).pack(expand=True, pady=40)
        else:
            cv = tk.Canvas(list_wrap, bg=_C["bg"], bd=0, highlightthickness=0)
            sb = _ThinScrollbar(list_wrap, command=cv.yview, bg=_C["bg"], width=9)
            cv.configure(yscrollcommand=sb.set)
            cv.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")

            inner = tk.Frame(cv, bg=_C["bg"])
            win_id = cv.create_window((0, 0), window=inner, anchor="nw")
            cv.bind("<Configure>", lambda e: cv.itemconfig(win_id, width=e.width))
            inner.bind("<Configure>", lambda _: cv.configure(scrollregion=cv.bbox("all")))

            for item in hist:
                is_pag = (item["tipo"] == "pagamento")
                rbox = tk.Frame(inner, bg="#FFFFFF")
                rbox.pack(fill="x", pady=(0, 2))
                left = tk.Frame(rbox, bg="#FFFFFF")
                left.pack(side="left", fill="x", expand=True, pady=6)
                _CrispText(left, text=item["descricao"], font=_get_font(10, "semibold"), fg=_C["primary"], bg="#FFFFFF").pack(anchor="w")
                _CrispText(left, text=f"{item['data_hora']} · {item['forma']}", font=_get_font(8.5), fg=_C["muted"], bg="#FFFFFF").pack(anchor="w")

                val_str = f"- {_format_brl(item['valor'])}" if is_pag else f"+ {_format_brl(item['valor'])}"
                val_col = COLORS.get("status_success", "#0E7A4F") if is_pag else _C["primary"]
                _CrispText(rbox, text=val_str, font=_get_font(10.5, "bold"), fg=val_col, bg="#FFFFFF").pack(side="right", padx=6)
                tk.Frame(inner, bg="#F1F5F9", height=1).pack(fill="x")

        b_rec = tk.Label(footer, text="RECEBER PAGAMENTO", font=_get_font(10, "bold"), fg=_C["primary"], bg="#FFFFFF", cursor="hand2")
        b_rec.pack(side="left", fill="both", expand=True)
        b_rec.bind("<Button-1>", lambda _: (close_fn(), self.open_pagamento_modal(row)))
        tk.Frame(footer, bg=_C["divider"], width=1).pack(side="left", fill="y")
        b_ok = tk.Label(footer, text="FECHAR", font=_get_font(10, "bold"), fg=_C["text"], bg="#FFFFFF", cursor="hand2")
        b_ok.pack(side="left", fill="both", expand=True)
        b_ok.bind("<Button-1>", lambda _: close_fn())
