"""
PDV - Ponto de Venda
Tela: Resumo do Cliente (Gestão de Crédito, Limite a Prazo e Recebimentos)
Layout fiel à referência com cores oficiais (#0B1B33, #EAEFF8, #CBD5E1, #FFFFFF)
e renderização nítida em Canvas + FreeType (Segoe UI Variable).
"""

import csv
import tkinter as tk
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
    _get_pil_font,
    _hex_to_rgba,
    _set_win32_owner,
    _make_box_pil,
    _make_box_img,
    _make_text_img,
    _make_popover_box_img,
    _make_search_icon,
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


class ResumoClientesView(tk.Frame):
    """Subtela 'Resumo do Cliente' embutida na Área Administrativa."""

    def __init__(self, parent, admin_page, app=None):
        screen_bg = COLORS.get("bg_screen", "#F3F5F9")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._search_term = ""
        self._quick_filter = "Todos"   # Todos | Vencidos | A Vencer | Crédito Limite
        self._status_cadastro = "Todos"  # Todos | Ativos | Desativados
        self._sort_mode = "saldo_desc"   # saldo_desc | nome_asc | limite_desc
        self._selected_ids = set()
        self._page_idx = 0
        self._per_page = 7
        self._filter_panel = None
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
            card.configure(height=124)
            card.grid(row=0, column=col, sticky="ew")
            body = card.body

            inner = tk.Frame(body, bg="#FFFFFF")
            inner.pack(fill="both", expand=True, padx=14, pady=(8, 6))

            _CrispText(inner, text=title, font=_get_font(10, "semibold"), fg=_C["text"], bg="#FFFFFF").pack(anchor="w")
            lbl_val = _CrispText(inner, text="—", font=_get_font(20, "bold"), fg=_C["primary"], bg="#FFFFFF")
            lbl_val.pack(anchor="w", pady=(6, 4))
            lbl_sub = _CrispText(inner, text="", font=_get_font(9), fg=_C["muted"], bg="#FFFFFF")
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
            font=_get_font(9.5, "semibold"),
            fg=_C["text"],
            bg_hex="#FFFFFF",
            hover_hex=_C["hover"],
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=9,
            height=36,
            padx=14,
            icon=self._ico_funnel,
            command=self._toggle_filter_popover,
        )
        self._btn_filtros.pack(side="right")

        _PillButton(
            right_acts,
            text="Exportar Relatório",
            font=_get_font(9.5, "semibold"),
            fg=_C["text"],
            bg_hex="#FFFFFF",
            hover_hex=_C["hover"],
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=9,
            height=36,
            padx=14,
            icon=self._ico_export,
            command=self._export_csv,
        ).pack(side="right", padx=(0, 8))

        search_cv = tk.Canvas(toolbar, width=306, height=36, bg="#FFFFFF", bd=0, highlightthickness=0)
        search_cv.pack(side="left", padx=(0, 12))
        search_bg_ref = [None]

        def _redraw_sbg(e=None):
            sw = max(180, int(e.width if e else (search_cv.winfo_width() or 306)))
            search_cv.delete("bg")
            img = _make_box_img(sw, 36, 9, (255, 255, 255, 255), (203, 213, 225, 255), border_px=1.1, master=search_cv)
            search_bg_ref[0] = img
            search_cv.create_image(0, 0, image=img, anchor="nw", tags=("bg",))
            search_cv.tag_lower("bg")

        search_cv.bind("<Configure>", _redraw_sbg)
        search_cv.create_image(12, 18, image=self._ico_search, anchor="w")

        PH = "Buscar cliente por nome, telefone ou CPF..."
        sv = tk.StringVar(value=PH)
        ent = tk.Entry(
            search_cv,
            textvariable=sv,
            font=_get_font(9.5),
            fg="#94A3B8",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_C["primary"],
        )
        ent.place(x=34, y=6, relwidth=1.0, width=-44, height=24)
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
                ent.configure(fg="#94A3B8")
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
                font=_get_font(9.5, "semibold"),
                fg="#FFFFFF" if act0 else _C["text"],
                bg_hex=_C["primary"] if act0 else "#FFFFFF",
                hover_hex=_C["primary_hover"] if act0 else _C["hover"],
                parent_bg="#FFFFFF",
                border_hex=None if act0 else "#CBD5E1",
                radius=15,
                height=31,
                padx=14,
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
        footer = tk.Frame(self._tcard, bg="#FFFFFF", height=48)
        footer.pack(side="top", fill="x", padx=16)
        footer.pack_propagate(False)

        self._lbl_pag_info = _CrispText(footer, text="", font=_get_font(9.5), fg=_C["muted"], bg="#FFFFFF")
        self._lbl_pag_info.pack(side="left", pady=12)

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
                fg="#FFFFFF" if act else _C["text"],
                bg_hex=_C["primary"] if act else "#FFFFFF",
                hover_hex=_C["primary_hover"] if act else _C["hover"],
                border_hex=None if act else "#CBD5E1",
            )
        self._apply_filters_and_draw()

    def _apply_filters_and_draw(self):
        res = []
        term = self._search_term
        qf = self._quick_filter
        st_cad = self._status_cadastro

        for r in self._rows_all:
            if st_cad == "Ativos" and not r["ativo"]:
                continue
            if st_cad == "Desativados" and r["ativo"]:
                continue

            if qf == "Vencidos" and r["status"] != "Em Atraso":
                continue
            if qf == "A Vencer" and r["status"] != "Em Aberto":
                continue
            if qf == "Crédito Limite" and r["limite_prazo"] <= 0:
                continue

            if term:
                hay = f"{r['nome']} {r['telefone']} {r['cpf']}".lower()
                if term not in hay:
                    continue
            res.append(r)

        if self._sort_mode == "nome_asc":
            res.sort(key=lambda r: r["nome"].lower())
        elif self._sort_mode == "limite_desc":
            res.sort(key=lambda r: (-r["limite_prazo"], -r["saldo_devedor"], r["nome"].lower()))
        else:
            res.sort(key=lambda r: (-r["saldo_devedor"], -r["limite_prazo"], r["nome"].lower()))

        self._filtered = res
        self._sync_filter_btn()
        self._draw_table()
        self._draw_pagination()

    def _sync_filter_btn(self):
        act = (self._filter_panel is not None) or (self._status_cadastro != "Todos") or (self._sort_mode != "saldo_desc")
        self._btn_filtros.set_style(
            fg=_C["primary"] if act else _C["text"],
            bg_hex=_C["group_active"] if act else "#FFFFFF",
            hover_hex=_C["group_active"] if act else _C["hover"],
            border_hex=_C["primary"] if act else "#CBD5E1",
            icon=self._ico_funnel_act if act else self._ico_funnel,
        )

    def _on_tbl_configure(self, event):
        sz = (event.width, event.height)
        if sz == self._last_tbl_size or event.width < 200 or event.height < 80:
            return
        self._last_tbl_size = sz
        avail = max(240, event.height - 42)
        new_pp = max(5, min(14, avail // 44))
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
        x_act = max(x_sts + 108, cw - 196)

        hdr_h = 40
        f_hdr = _get_font(9.5, "semibold")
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
        chk_img = self._get_box(("chk", all_checked), 16, 16, 4, _C["primary"] if all_checked else "#FFFFFF", None if all_checked else "#CBD5E1", 1.25)
        cv.create_image(x_chk, hdr_h // 2, image=chk_img, anchor="w")
        if all_checked:
            cv.create_image(x_chk + 8, hdr_h // 2, image=self._ico_chk_white, anchor="center")
        self._tbl_hits.append((x_chk - 6, 4, x_chk + 22, hdr_h - 4, "chk_all", None))

        for hx, htxt in headers:
            himg = _make_text_img(htxt, f_hdr, _C["text"], bg_hex="#FFFFFF", master=cv)
            self._img_refs.append(himg)
            cv.create_image(hx, hdr_h // 2, image=himg, anchor="w")
        cv.create_line(12, hdr_h, cw - 12, hdr_h, fill="#E2E8F0", width=1)

        if not page_rows:
            empty = _make_text_img(
                "Nenhum cliente encontrado para os filtros selecionados.",
                _get_font(11), _C["muted"], bg_hex="#FFFFFF", master=cv,
            )
            self._img_refs.append(empty)
            cv.create_image(cw // 2, hdr_h + 70, image=empty, anchor="center")
            return

        f_cell = _get_font(10)
        f_cell_sb = _get_font(10, "semibold")
        f_badge = _get_font(9, "semibold")
        f_btn = _get_font(9, "semibold")
        pil_cell = _get_pil_font(f_cell_sb)
        d_m = ImageDraw.Draw(Image.new("RGBA", (4, 4)))

        row_h = 44
        max_name_w = max(90, x_tel - x_cli - 16)

        for local_i, r in enumerate(page_rows):
            y1 = hdr_h + 1 + local_i * row_h
            y2 = y1 + row_h
            cy = (y1 + y2) // 2
            is_hov = (self._hover_row == local_i)
            row_bg = "#F8FAFC" if is_hov else "#FFFFFF"
            if is_hov:
                cv.create_rectangle(6, y1 + 1, cw - 6, y2 - 1, fill=row_bg, outline="")

            # Checkbox da linha
            rid = r["id"] or r["nome"]
            checked = rid in self._selected_ids
            c_img = self._get_box(("chk", checked), 16, 16, 4, _C["primary"] if checked else "#FFFFFF", None if checked else "#CBD5E1", 1.25)
            cv.create_image(x_chk, cy, image=c_img, anchor="w")
            if checked:
                cv.create_image(x_chk + 8, cy, image=self._ico_chk_white, anchor="center")
            self._tbl_hits.append((x_chk - 6, y1 + 4, x_chk + 22, y2 - 4, "chk_row", rid))

            # Nome truncado
            nm = r["nome"]
            if d_m.textlength(nm, font=pil_cell) > max_name_w:
                while len(nm) > 3 and d_m.textlength(nm.rstrip() + "...", font=pil_cell) > max_name_w:
                    nm = nm[:-1]
                nm = nm.rstrip() + "..."
            nm_fg = _C["primary"] if r["ativo"] else _C["muted"]
            nm_img = _make_text_img(nm, f_cell_sb, nm_fg, bg_hex=row_bg, master=cv)
            self._img_refs.append(nm_img)
            cv.create_image(x_cli, cy, image=nm_img, anchor="w")

            # Telefone, Limite, Saldo
            tel_img = _make_text_img(r["telefone"], f_cell, _C["text"], bg_hex=row_bg, master=cv)
            lim_img = _make_text_img(_format_brl(r["limite_prazo"]), f_cell, _C["text"], bg_hex=row_bg, master=cv)
            sal_fg = _C["primary"] if r["saldo_devedor"] > 0 else _C["muted"]
            sal_wt = f_cell_sb if r["saldo_devedor"] > 0 else f_cell
            sal_img = _make_text_img(_format_brl(r["saldo_devedor"]), sal_wt, sal_fg, bg_hex=row_bg, master=cv)
            self._img_refs.extend((tel_img, lim_img, sal_img))
            cv.create_image(x_tel, cy, image=tel_img, anchor="w")
            cv.create_image(x_lim, cy, image=lim_img, anchor="w")
            cv.create_image(x_sal, cy, image=sal_img, anchor="w")

            # Badge Status (cores oficiais + semântica de atraso/quitado)
            st = r["status"]
            if st == "Em Atraso":
                st_bg, st_fg = COLORS.get("status_danger_bg", "#FDE8E8"), COLORS.get("status_danger_text", "#9B1C1C")
            elif st == "Em Aberto":
                st_bg, st_fg = _C["group_active"], _C["primary"]
            else:
                st_bg, st_fg = COLORS.get("status_success_bg", "#E3F6EC"), COLORS.get("status_success", "#0E7A4F")

            st_bw = 86
            st_bh = 24
            b_img = self._get_pill_text(("st", st, st_bg, st_fg), st, st_bw, st_bh, 12, st_bg, st_fg, f_badge)
            cv.create_image(x_sts, cy, image=b_img, anchor="w")

            # Botões Ações: Receber (#0B1B33) e Histórico (outline #CBD5E1)
            hov_rec = (self._hover_btn == ("receber", local_i))
            rec_bg = _C["primary_hover"] if hov_rec else _C["primary"]
            rec_img = self._get_pill_text(("rec", rec_bg), "Receber", 76, 28, 7, rec_bg, "#FFFFFF", f_btn)
            cv.create_image(x_act, cy, image=rec_img, anchor="w")
            self._tbl_hits.append((x_act, cy - 14, x_act + 76, cy + 14, ("receber", local_i), r))

            hx_btn = x_act + 84
            hov_hist = (self._hover_btn == ("historico", local_i))
            hist_bg = _C["hover"] if hov_hist else "#FFFFFF"
            hist_img = self._get_pill_text(("hist", hist_bg), "Histórico", 80, 28, 7, hist_bg, _C["text"], f_btn, border_hex="#CBD5E1")
            cv.create_image(hx_btn, cy, image=hist_img, anchor="w")
            self._tbl_hits.append((hx_btn, cy - 14, hx_btn + 80, cy + 14, ("historico", local_i), r))

            self._tbl_hits.append((6, y1, cw - 6, y2, "row", local_i))
            if local_i < len(page_rows) - 1:
                cv.create_line(12, y2, cw - 12, y2, fill="#F1F5F9", width=1)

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

    def _get_pill_text(self, key, text, w, h, radius, bg_hex, fg_hex, font_tuple, border_hex=None):
        if key not in self._box_cache:
            comp = _make_box_pil(
                w, h, radius,
                _hex_to_rgba(bg_hex),
                _hex_to_rgba(border_hex) if border_hex else None,
                border_px=1.2,
            )
            ImageDraw.Draw(comp).text(
                (w / 2.0, h / 2.0), text, font=_get_pil_font(font_tuple), fill=_hex_to_rgba(fg_hex), anchor="mm",
            )
            self._box_cache[key] = ImageTk.PhotoImage(comp, master=self._tbl_cv)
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
        f_pag = _get_font(9.5, "semibold")
        d_m = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
        pil_f = _get_pil_font(f_pag)

        # Mede largura total para alinhar à direita
        widths = []
        for kind, val in items:
            if kind == "page":
                widths.append(28)
            elif kind == "dots":
                widths.append(20)
            else:
                widths.append(int(d_m.textlength(str(val), font=pil_f)) + 16)
        total_w = sum(widths) + 4 * (len(items) - 1)
        x = max(4, 318 - total_w)
        cy = 17

        for (kind, val), iw in zip(items, widths):
            if kind == "page":
                is_cur = (val == self._page_idx)
                bg = _C["group_active"] if is_cur else "#FFFFFF"
                fg = _C["primary"] if is_cur else _C["text"]
                bd = _C["primary"] if is_cur else None
                comp = _make_box_pil(iw, 28, 7, _hex_to_rgba(bg), _hex_to_rgba(bd) if bd else None, border_px=1.2)
                ImageDraw.Draw(comp).text((iw / 2.0, 14), str(val + 1), font=pil_f, fill=_hex_to_rgba(fg), anchor="mm")
                img = ImageTk.PhotoImage(comp, master=pc)
                self._pag_refs.append(img)
                pc.create_image(x, cy, image=img, anchor="w")
                self._pag_hits.append((x, 3, x + iw, 31, ("page", val)))
            elif kind == "dots":
                t_img = _make_text_img("...", f_pag, _C["muted"], bg_hex="#FFFFFF", master=pc)
                self._pag_refs.append(t_img)
                pc.create_image(x + iw // 2, cy, image=t_img, anchor="center")
            else:
                disabled = (kind == "prev" and self._page_idx <= 0) or (kind == "next" and self._page_idx >= total_pages - 1)
                t_col = "#CBD5E1" if disabled else _C["text"]
                t_img = _make_text_img(val, f_pag, t_col, bg_hex="#FFFFFF", master=pc)
                self._pag_refs.append(t_img)
                pc.create_image(x + iw // 2, cy, image=t_img, anchor="center")
                if not disabled:
                    self._pag_hits.append((x, 3, x + iw, 31, (kind, None)))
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

    # ── Popover de Filtros ───────────────────────────────────────────────────

    def close_active_popups(self) -> bool:
        if self._filter_panel is not None:
            try:
                self._filter_panel.destroy()
            except Exception:
                pass
            self._filter_panel = None
            self._sync_filter_btn()
            return True
        return False

    def _toggle_filter_popover(self):
        if self._filter_panel is not None:
            self.close_active_popups()
            return

        draft = {"status": self._status_cadastro, "sort": self._sort_mode}
        pw = 340
        sh_x, sh_t, sh_b = 6, 3, 9
        panel_shell = tk.Canvas(self._tcard, width=pw + 2 * sh_x, height=280, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._filter_panel = panel_shell

        panel = tk.Frame(panel_shell, bg="#FFFFFF", bd=0, highlightthickness=0)
        p_win = panel_shell.create_window(sh_x + 2, sh_t + 6, window=panel, anchor="nw", width=pw - 4)

        fhdr = tk.Frame(panel, bg="#FFFFFF")
        fhdr.pack(side="top", fill="x", padx=15, pady=(8, 10))
        _CrispText(fhdr, text="Filtros do Resumo", font=_get_font(11.5, "semibold"), fg=_C["primary"], bg="#FFFFFF").pack(side="left")
        tk.Frame(panel, bg="#E2E8F0", height=1).pack(side="top", fill="x")

        fbody = tk.Frame(panel, bg="#FFFFFF")
        fbody.pack(side="top", fill="x", padx=15, pady=(12, 8))

        _CrispText(fbody, text="Situação do Cadastro", font=_get_font(10, "semibold"), fg=_C["text"], bg="#FFFFFF").pack(anchor="w", pady=(0, 8))
        st_row = tk.Frame(fbody, bg="#FFFFFF")
        st_row.pack(fill="x", pady=(0, 12))
        st_btns = {}

        def _sync_st():
            for sn, btn in st_btns.items():
                sel = (sn == draft["status"])
                btn.set_style(
                    fg=_C["primary"] if sel else _C["text"],
                    bg_hex=_C["group_active"] if sel else "#FFFFFF",
                    hover_hex=_C["group_active"] if sel else _C["hover"],
                    border_hex=_C["primary"] if sel else "#CBD5E1",
                )

        for sn in ("Todos", "Ativos", "Desativados"):
            sel = (sn == draft["status"])
            b = _PillButton(
                st_row, text=sn, font=_get_font(9.5, "semibold"),
                fg=_C["primary"] if sel else _C["text"],
                bg_hex=_C["group_active"] if sel else "#FFFFFF",
                hover_hex=_C["group_active"] if sel else _C["hover"],
                parent_bg="#FFFFFF", border_hex=_C["primary"] if sel else "#CBD5E1",
                radius=15, height=30, padx=13,
                command=lambda n=sn: (draft.__setitem__("status", n), _sync_st()),
            )
            b.pack(side="left", padx=(0, 7))
            st_btns[sn] = b

        _CrispText(fbody, text="Ordenar por", font=_get_font(10, "semibold"), fg=_C["text"], bg="#FFFFFF").pack(anchor="w", pady=(2, 8))
        so_row = tk.Frame(fbody, bg="#FFFFFF")
        so_row.pack(fill="x", pady=(0, 6))
        so_btns = {}
        sort_opts = [("saldo_desc", "Maior saldo"), ("nome_asc", "Nome A-Z"), ("limite_desc", "Maior limite")]

        def _sync_so():
            for sk, btn in so_btns.items():
                sel = (sk == draft["sort"])
                btn.set_style(
                    fg=_C["primary"] if sel else _C["text"],
                    bg_hex=_C["group_active"] if sel else "#FFFFFF",
                    hover_hex=_C["group_active"] if sel else _C["hover"],
                    border_hex=_C["primary"] if sel else "#CBD5E1",
                )

        for sk, slbl in sort_opts:
            sel = (sk == draft["sort"])
            b = _PillButton(
                so_row, text=slbl, font=_get_font(9.5, "semibold"),
                fg=_C["primary"] if sel else _C["text"],
                bg_hex=_C["group_active"] if sel else "#FFFFFF",
                hover_hex=_C["group_active"] if sel else _C["hover"],
                parent_bg="#FFFFFF", border_hex=_C["primary"] if sel else "#CBD5E1",
                radius=15, height=30, padx=11,
                command=lambda k=sk: (draft.__setitem__("sort", k), _sync_so()),
            )
            b.pack(side="left", padx=(0, 6))
            so_btns[sk] = b

        tk.Frame(panel, bg="#E2E8F0", height=1).pack(side="top", fill="x")
        ffoot = tk.Frame(panel, bg="#FFFFFF", height=48)
        ffoot.pack(side="top", fill="x", padx=15)
        ffoot.pack_propagate(False)

        def _apply():
            self._status_cadastro = draft["status"]
            self._sort_mode = draft["sort"]
            self._page_idx = 0
            self.close_active_popups()
            self._apply_filters_and_draw()

        def _clear():
            draft["status"] = "Todos"
            draft["sort"] = "saldo_desc"
            self._status_cadastro = "Todos"
            self._sort_mode = "saldo_desc"
            self._page_idx = 0
            _sync_st()
            _sync_so()
            self._apply_filters_and_draw()

        _PillButton(
            ffoot, text="Aplicar", font=_get_font(9.5, "semibold"),
            fg="#FFFFFF", bg_hex=_C["primary"], hover_hex=_C["primary_hover"],
            parent_bg="#FFFFFF", radius=9, height=32, padx=16, command=_apply,
        ).pack(side="right", pady=8)

        lbl_clr = _CrispText(ffoot, text="Limpar", font=_get_font(9.5, "semibold"), fg=_C["muted"], bg="#FFFFFF", cursor="hand2", padx=10)
        lbl_clr.pack(side="right", padx=(0, 6), pady=8)
        lbl_clr.bind("<Button-1>", lambda _: _clear())
        lbl_clr.bind("<Enter>", lambda _: lbl_clr.set_style(fg=_C["primary"]))
        lbl_clr.bind("<Leave>", lambda _: lbl_clr.set_style(fg=_C["muted"]))

        panel.update_idletasks()
        ph = panel.winfo_reqheight()
        box_h = ph + 12
        bg_img, ow, oh = _make_popover_box_img(pw, box_h, radius=12, border_hex="#CBD5E1", border_px=1.25, sh_x=sh_x, sh_t=sh_t, sh_b=sh_b, alpha=24, master=panel_shell)
        panel_shell._bg_img = bg_img
        panel_shell.configure(width=ow, height=oh)
        panel_shell.itemconfig(p_win, width=pw - 4, height=ph)
        bg_id = panel_shell.create_image(0, 0, image=bg_img, anchor="nw")
        panel_shell.tag_lower(bg_id)

        self._tcard.update_idletasks()
        card_w = self._tcard.winfo_width() or 1100
        px = max(12, card_w - 16 - pw)
        py = (self._toolbar.winfo_y() + self._toolbar.winfo_height() + 8) if self._toolbar.winfo_height() > 10 else 56
        panel_shell.place(x=px - sh_x, y=py - sh_t, width=ow, height=oh)
        tk.Misc.lift(panel_shell)
        self._sync_filter_btn()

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

    def open_pagamento_modal(self, row: dict | None = None):
        """Modal para registrar recebimento de cliente (+ Registrar Pagamento ou Receber)."""
        self.close_active_popups()
        if not self._rows_all:
            self._rows_all, self._kpis = get_resumo_clientes()

        target = row or next((r for r in self._rows_all if r["saldo_devedor"] > 0), self._rows_all[0] if self._rows_all else None)
        if target is None:
            return

        body, footer = self._admin._create_modal("Registrar Pagamento", width=460, height=476)
        close_fn = self._admin.close_active_popups
        selected_row = [target]

        _CrispText(body, text="Cliente *", font=_get_font(9.5, "semibold"), fg=_C["text"], bg=_C["bg"]).pack(anchor="w")
        names = [r["nome"] for r in self._rows_all]
        var_cli = tk.StringVar(value=target["nome"])
        om = tk.OptionMenu(body, var_cli, *names)
        om.configure(
            font=_get_font(10), fg=_C["title_fg"], bg=_C["page_bg"],
            activebackground=_C["hover"], highlightthickness=1, highlightbackground=_C["divider"], bd=0,
        )
        om.pack(fill="x", ipady=4, pady=(4, 10))

        lbl_saldo = _CrispText(
            body,
            text=f"Saldo devedor atual: {_format_brl(target['saldo_devedor'])}  ·  Limite: {_format_brl(target['limite_prazo'])}",
            font=_get_font(9.5, "semibold"),
            fg=_C["primary"],
            bg=_C["bg"],
        )
        lbl_saldo.pack(anchor="w", pady=(0, 12))

        _CrispText(body, text="Valor recebido (R$) *", font=_get_font(9.5, "semibold"), fg=_C["text"], bg=_C["bg"]).pack(anchor="w")
        ent_val = tk.Entry(
            body, font=_get_font(11, "semibold"), fg=_C["title_fg"], bg=_C["page_bg"],
            bd=0, highlightthickness=1, highlightbackground=_C["divider"], highlightcolor=_C["primary"],
        )
        init_v = f"{target['saldo_devedor']:.2f}".replace(".", ",") if target["saldo_devedor"] > 0 else ""
        ent_val.insert(0, init_v)
        ent_val.pack(fill="x", ipady=7, pady=(4, 12))

        def _on_pick_cli(*_):
            nm = var_cli.get()
            match = next((r for r in self._rows_all if r["nome"] == nm), None)
            if match:
                selected_row[0] = match
                lbl_saldo.set_style(text=f"Saldo devedor atual: {_format_brl(match['saldo_devedor'])}  ·  Limite: {_format_brl(match['limite_prazo'])}")
                ent_val.delete(0, "end")
                if match["saldo_devedor"] > 0:
                    ent_val.insert(0, f"{match['saldo_devedor']:.2f}".replace(".", ","))

        var_cli.trace_add("write", _on_pick_cli)

        _CrispText(body, text="Forma de Pagamento", font=_get_font(9.5, "semibold"), fg=_C["text"], bg=_C["bg"]).pack(anchor="w")
        var_forma = tk.StringVar(value="Dinheiro")
        om_f = tk.OptionMenu(body, var_forma, "Dinheiro", "PIX", "Cartão de Débito", "Cartão de Crédito")
        om_f.configure(
            font=_get_font(10), fg=_C["title_fg"], bg=_C["page_bg"],
            activebackground=_C["hover"], highlightthickness=1, highlightbackground=_C["divider"], bd=0,
        )
        om_f.pack(fill="x", ipady=4, pady=(4, 12))

        _CrispText(body, text="Observação (opcional)", font=_get_font(9.5, "semibold"), fg=_C["text"], bg=_C["bg"]).pack(anchor="w")
        ent_obs = tk.Entry(
            body, font=_get_font(10), fg=_C["title_fg"], bg=_C["page_bg"],
            bd=0, highlightthickness=1, highlightbackground=_C["divider"], highlightcolor=_C["primary"],
        )
        ent_obs.pack(fill="x", ipady=7, pady=(4, 8))

        lbl_err = _CrispText(body, text="", font=_get_font(9), fg=_C["danger"], bg=_C["bg"])
        lbl_err.pack(anchor="w")

        def _confirm():
            val = _parse_brl(ent_val.get())
            if val is None or val <= 0:
                lbl_err.set_style(text="Informe um valor válido maior que zero.")
                ent_val.focus_set()
                return
            sel_r = selected_row[0]
            registrar_pagamento_cliente(
                cliente_id=sel_r["id"],
                valor=val,
                forma=var_forma.get(),
                obs=ent_obs.get().strip() or "Recebimento registrado",
                cliente_nome=sel_r["nome"],
            )
            close_fn()
            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(f"Pagamento de {_format_brl(val)} registrado!")

        self._admin._add_modal_footer_buttons(footer, _confirm)
        ent_val.focus_set()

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
