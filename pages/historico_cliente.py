"""
PDV - Ponto de Venda
Tela: Histórico do Cliente (Extrato de Pedidos, Saldos, Detalhes e Recebimentos)
Layout fiel à referência com cores oficiais (#0B1B33, #EAEFF8, #CBD5E1, #FFFFFF)
e renderização nítida com texto nativo ClearType + 4x BOX.
"""

import calendar
import csv
import datetime
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog
from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from data.clientes_credito_db import get_pedidos_cliente
from pages.area_admin import (
    _C,
    _get_font,
    _hex_to_rgba,
    _bring_window_front,
    _make_box_img,
    _create_layered_popover,
    _place_layered_popover,
    _make_search_icon,
    _make_caret_icon,
    _make_check_icon,
    _make_close_icon,
    _set_win32_owner,
    _FloatingCard,
    _PillButton,
    _CrispText,
    _ThinScrollbar,
)
from pages.resumo_clientes import (
    _format_brl,
    _make_export_icon,
    _make_funnel_icon,
    _make_calendar_icon,
)
from pages.ultimas_vendas import _make_kebab_icon


def _parse_date_br(raw: str) -> datetime.date | None:
    txt = str(raw or "").strip().replace("-", "/").replace(".", "/")
    if not txt:
        return None
    if "/" not in txt and txt.isdigit():
        if len(txt) == 8:
            txt = f"{txt[:2]}/{txt[2:4]}/{txt[4:]}"
        elif len(txt) == 6:
            txt = f"{txt[:2]}/{txt[2:4]}/{txt[4:]}"
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.datetime.strptime(txt, fmt).date()
        except ValueError:
            pass
    return None


def _make_receipt_icon(size=(15, 15), color=(30, 41, 59, 255), master=None):
    """Ícone documento/extrato vetorial 8x para o botão Extrato de Pagamentos."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.3 * scale)))
    d.rounded_rectangle(
        [w * 0.20, h * 0.12, w * 0.80, h * 0.88],
        radius=int(1.6 * scale),
        outline=color,
        width=lw,
    )
    d.line([(w * 0.34, h * 0.35), (w * 0.66, h * 0.35)], fill=color, width=lw)
    d.line([(w * 0.34, h * 0.52), (w * 0.66, h * 0.52)], fill=color, width=lw)
    d.line([(w * 0.34, h * 0.69), (w * 0.54, h * 0.69)], fill=color, width=lw)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_printer_icon(size=(15, 15), color=(100, 116, 139, 255), master=None):
    """Ícone de impressora vetorial 8x para impressão do extrato de pagamentos."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.3 * scale)))
    # Bandeja superior de papel
    d.rectangle([w * 0.28, h * 0.12, w * 0.72, h * 0.36], outline=color, width=lw)
    # Corpo principal da impressora
    d.rounded_rectangle(
        [w * 0.12, h * 0.34, w * 0.88, h * 0.70],
        radius=int(1.6 * scale),
        fill=(255, 255, 255, 0),
        outline=color,
        width=lw,
    )
    # Folha impressa inferior + linhas
    d.rectangle([w * 0.28, h * 0.56, w * 0.72, h * 0.88], fill=(255, 255, 255, 255), outline=color, width=lw)
    d.line([(w * 0.36, h * 0.68), (w * 0.64, h * 0.68)], fill=color, width=max(2, int(round(1.05 * scale))))
    d.line([(w * 0.36, h * 0.78), (w * 0.58, h * 0.78)], fill=color, width=max(2, int(round(1.05 * scale))))
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_info_icon(size=(16, 16), color=(100, 116, 139, 255), master=None):
    """Ícone discreto (i) vetorial 8x para o card de Limite de Compras a Prazo."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.25 * scale)))
    d.ellipse([w * 0.10, h * 0.10, w * 0.90, h * 0.90], outline=color, width=lw)
    r_dot = 0.8 * scale
    d.ellipse([w * 0.50 - r_dot, h * 0.28 - r_dot, w * 0.50 + r_dot, h * 0.28 + r_dot], fill=color)
    d.line([(w * 0.50, h * 0.44), (w * 0.50, h * 0.72)], fill=color, width=lw)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


class HistoricoClienteView(tk.Frame):
    """Subtela 'Histórico do Cliente' embutida na Área Administrativa."""

    def __init__(self, parent, admin_page, cliente_row: dict, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg
        self._cliente_row = dict(cliente_row or {})

        self._search_term = ""
        self._quick_filter = "Todos"       # Todos | Em Aberto | Pago | Em Atraso
        self._filter_status = "Todos"      # Todos | Em Aberto | Parcial | Em Atraso | Pago
        self._filter_dt_ini = None
        self._filter_dt_fim = None
        self._sort_mode = "Mais recentes"  # Mais recentes | Mais antigos | Maior saldo restante | Maior valor do pedido
        self._cal_dropdown = None
        self._selected_nums = set()
        self._page_idx = 0
        self._per_page = 7
        self._filter_panel = None
        self._sort_dropdown = None
        self._info_tip = None
        self._hover_row = None
        self._hover_btn = None  # ("detalhes" | "receber", idx)
        self._box_cache = {}

        self._pedidos_all = []
        self._summary = {}
        self._filtered = []

        self._ico_search = _make_search_icon((15, 15), master=self)
        self._ico_export = _make_export_icon((15, 15), color=_hex_to_rgba("#1E293B"), master=self)
        self._ico_funnel = _make_funnel_icon((15, 15), color=_hex_to_rgba("#1E293B"), master=self)
        self._ico_funnel_act = _make_funnel_icon((15, 15), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_caret_down = _make_caret_icon("down", (12, 7), color=(100, 116, 139, 255), master=self)
        self._ico_caret_up = _make_caret_icon("up", (12, 7), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_check_dark = _make_check_icon((13, 13), color=_hex_to_rgba(_C["primary"]), master=self)
        self._ico_info = _make_info_icon((16, 16), color=(100, 116, 139, 255), master=self)
        self._ico_chk_white = _make_check_icon((11, 11), color=(255, 255, 255, 255), master=self)
        self._ico_kebab_orc = _make_kebab_icon((14, 18), color=(51, 65, 85, 255), master=self, return_tk=True)

        self._build_ui()
        self.refresh_data()

    # ── Construção do Layout ─────────────────────────────────────────────────

    def _build_ui(self):
        wrap = tk.Frame(self, bg=self._screen_bg)
        wrap.pack(fill="both", expand=True, padx=10, pady=(6, 8))

        # 1. Linha dos 3 Cards KPI Flutuantes
        self._kpi_row = tk.Frame(wrap, bg=self._screen_bg)
        self._kpi_row.pack(side="top", fill="x", pady=(0, 6))
        self._kpi_row.columnconfigure((0, 1, 2), weight=1, uniform="hist_kpi")

        self._kpi_cards = []
        kpi_titles = (
            "Saldo Devedor Atual",
            "Limite de Compras a Prazo",
            "Total de Pedidos Realizados",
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
            card.configure(height=138)
            card.grid(row=0, column=col, sticky="ew")
            body = card.body

            inner = tk.Frame(body, bg="#FFFFFF")
            inner.pack(fill="both", expand=True, padx=16, pady=(8, 8))

            top_row = tk.Frame(inner, bg="#FFFFFF")
            top_row.pack(fill="x")
            _CrispText(top_row, text=title, font=_get_font(10.5, "semibold"), fg="#334155", bg="#FFFFFF").pack(side="left")

            if col == 1:
                lbl_info = tk.Label(top_row, image=self._ico_info, bg="#FFFFFF", bd=0, cursor="hand2")
                lbl_info.pack(side="right", padx=(6, 0))
                lbl_info.bind("<Enter>", lambda e, w=lbl_info: self._show_limit_tip(w))
                lbl_info.bind("<Leave>", lambda _: self._hide_limit_tip())

            lbl_val = _CrispText(inner, text="—", font=_get_font(22, "bold"), fg=_C["primary"], bg="#FFFFFF")
            lbl_val.pack(anchor="w", pady=(4, 4))
            lbl_sub = _CrispText(inner, text="", font=_get_font(10), fg="#475569", bg="#FFFFFF")
            lbl_sub.pack(anchor="w")
            self._kpi_cards.append((lbl_val, lbl_sub))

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

        # Toolbar: Busca + Pílulas + Exportar Histórico + Filtros
        toolbar = tk.Frame(self._tcard, bg="#FFFFFF")
        toolbar.pack(side="top", fill="x", padx=16, pady=(12, 12))
        self._toolbar = toolbar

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
            text="Exportar Histórico",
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

        search_cv = tk.Canvas(toolbar, width=308, height=38, bg="#FFFFFF", bd=0, highlightthickness=0)
        search_cv.pack(side="left", padx=(0, 12))
        search_bg_ref = [None]

        def _redraw_sbg(e=None):
            sw = max(200, int(e.width if e else (search_cv.winfo_width() or 308)))
            search_cv.delete("bg")
            img = _make_box_img(sw, 38, 9, (255, 255, 255, 255), (184, 196, 212, 255), border_px=1.2, master=search_cv)
            search_bg_ref[0] = img
            search_cv.create_image(0, 0, image=img, anchor="nw", tags=("bg",))
            search_cv.tag_lower("bg")

        search_cv.bind("<Configure>", _redraw_sbg)
        search_cv.create_image(12, 19, image=self._ico_search, anchor="w")

        PH = "Buscar pedido por número ou data"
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
                ent.configure(fg="#0B1B33")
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

        # Pílulas rápidas: Todos | Em Aberto | Pago | Em Atraso
        pills_wrap = tk.Frame(toolbar, bg="#FFFFFF")
        pills_wrap.pack(side="left", fill="x", expand=True)
        self._pill_btns = {}
        for pname in ("Todos", "Em Aberto", "Pago", "Em Atraso", "Orçamento"):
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

        # Tabela Canvas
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

    def _show_limit_tip(self, anchor_w):
        self._hide_limit_tip()
        disp = _format_brl(self._summary.get("limite_disponivel", 0.0))
        tip = tk.Toplevel(self)
        tip.overrideredirect(True)
        tip.configure(bg="#0B1B33")
        lbl = tk.Label(
            tip,
            text=f"Limite disponível agora: {disp}",
            font=_get_font(9.5, "semibold"),
            fg="#FFFFFF",
            bg="#0B1B33",
            padx=10,
            pady=5,
        )
        lbl.pack()
        tip.update_idletasks()
        ax = anchor_w.winfo_rootx() - tip.winfo_reqwidth() + 20
        ay = anchor_w.winfo_rooty() + anchor_w.winfo_height() + 4
        tip.geometry(f"+{ax}+{ay}")
        self._info_tip = tip

    def _hide_limit_tip(self):
        if self._info_tip is not None:
            try:
                self._info_tip.destroy()
            except Exception:
                pass
            self._info_tip = None

    # ── Dados, Filtros e Renderização ────────────────────────────────────────

    def refresh_data(self):
        cid = self._cliente_row.get("id")
        cnome = self._cliente_row.get("nome", "")
        self._pedidos_all, self._summary = get_pedidos_cliente(cid, cnome)
        if self._summary.get("cliente_row"):
            self._cliente_row = self._summary["cliente_row"]

        s0, s1, s2 = self._kpi_cards
        saldo = float(self._summary.get("saldo_devedor", 0.0))
        lim = float(self._summary.get("limite_prazo", 0.0))
        tot_p = int(self._summary.get("total_pedidos", 0))
        tot_orc = int(self._summary.get("total_orcamentos", 0))

        s0[0].set_style(text=_format_brl(saldo))
        s0[1].set_style(text="Débito em aberto" if saldo > 0 else "Nenhum débito em aberto")

        s1[0].set_style(text=_format_brl(lim))
        s1[1].set_style(text="Limite total concedido")

        s2[0].set_style(text=f"{tot_p} Pedido" if tot_p == 1 else f"{tot_p} Pedidos")
        if tot_orc > 0:
            s2[1].set_style(text=f"Histórico completo ({tot_orc} orçamento{'s' if tot_orc > 1 else ''})")
        else:
            s2[1].set_style(text="Histórico completo de compras")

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
        fs = self._filter_status
        dt_ini = self._filter_dt_ini
        dt_fim = self._filter_dt_fim

        for p in self._pedidos_all:
            st = p["status"]
            if qf == "Em Aberto" and st not in ("Em Aberto", "Parcial"):
                continue
            if qf == "Pago" and st != "Pago":
                continue
            if qf == "Em Atraso" and st != "Em Atraso":
                continue
            if qf == "Orçamento" and st != "Orçamento":
                continue

            if fs != "Todos" and st != fs:
                continue

            if dt_ini is not None or dt_fim is not None:
                pdt = p.get("_dt")
                if not pdt or pdt == datetime.datetime.min:
                    continue
                pd = pdt.date()
                if dt_ini is not None and pd < dt_ini:
                    continue
                if dt_fim is not None and pd > dt_fim:
                    continue

            if term:
                hay = f"{p['numero_fmt']} {p['codigo']} {p['data_fmt']} {p['data_hora']}".lower()
                if term not in hay:
                    continue
            res.append(p)

        if self._sort_mode == "Mais antigos":
            res.sort(key=lambda p: (p["_dt"], int(p["numero"] or 0) if str(p["numero"] or "").isdigit() else 0))
        elif self._sort_mode == "Maior saldo restante":
            res.sort(key=lambda p: (-p["saldo_restante"], -p["valor_pedido"]))
        elif self._sort_mode == "Maior valor do pedido":
            res.sort(key=lambda p: (-p["valor_pedido"], -p["saldo_restante"]))

        self._filtered = res
        self._sync_filter_btn()
        self._draw_table()
        self._draw_pagination()

    def _sync_filter_btn(self):
        act = (
            (self._filter_panel is not None)
            or (self._filter_status != "Todos")
            or (self._filter_dt_ini is not None)
            or (self._filter_dt_fim is not None)
            or (self._sort_mode != "Mais recentes")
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

    def _draw_table(self):
        cv = self._tbl_cv
        cv.delete("all")
        self._tbl_hits = []

        cw = int(cv.winfo_width() or 1100)
        if cw < 200:
            cw = 1100

        x_chk = 18
        x_ped = 52
        x_dat = int(cw * 0.16)
        x_val = int(cw * 0.29)
        x_pag = int(cw * 0.43)
        x_sal = int(cw * 0.56)
        x_sts = int(cw * 0.69)
        x_act = max(x_sts + 114, cw - 204)

        hdr_h = 44
        f_hdr = _get_font(10, "semibold")
        headers = [
            (x_ped, "Pedido"),
            (x_dat, "Data"),
            (x_val, "Valor do Pedido"),
            (x_pag, "Valor Pago"),
            (x_sal, "Saldo Restante"),
            (x_sts, "Status"),
            (x_act, "Ações"),
        ]

        start_i = self._page_idx * self._per_page
        page_rows = self._filtered[start_i:start_i + self._per_page]
        all_checked = bool(page_rows) and all((p["numero_fmt"] or p["codigo"]) in self._selected_nums for p in page_rows)
        chk_img = self._get_box(("chk", all_checked), 17, 17, 4, _C["primary"] if all_checked else "#FFFFFF", None if all_checked else "#B8C4D4", 1.25)
        cv.create_image(x_chk, hdr_h // 2, image=chk_img, anchor="w")
        if all_checked:
            cv.create_image(x_chk + 8.5, hdr_h // 2, image=self._ico_chk_white, anchor="center")
        self._tbl_hits.append((x_chk - 6, 4, x_chk + 22, hdr_h - 4, "chk_all", None))

        for hx, htxt in headers:
            if htxt == "Ações":
                cv.create_text(cw - 18, hdr_h // 2, text=htxt, font=f_hdr, fill="#334155", anchor="e")
            else:
                cv.create_text(hx, hdr_h // 2, text=htxt, font=f_hdr, fill="#334155", anchor="w")
        cv.create_line(12, hdr_h, cw - 12, hdr_h, fill="#E2E8F0", width=1)

        if not page_rows:
            cv.create_text(
                cw // 2, hdr_h + 72,
                text="Nenhum pedido encontrado para este cliente.",
                font=_get_font(11), fill="#475569", anchor="center",
            )
            return

        f_cell = _get_font(10.5)
        f_cell_sb = _get_font(10.5, "semibold")
        f_badge = _get_font(10, "semibold")
        f_btn = _get_font(10, "semibold")
        row_h = 48

        for local_i, p in enumerate(page_rows):
            y1 = hdr_h + 1 + local_i * row_h
            y2 = y1 + row_h
            cy = (y1 + y2) // 2
            if self._hover_row == local_i:
                cv.create_rectangle(6, y1 + 1, cw - 6, y2 - 1, fill="#F8FAFC", outline="")

            key_id = p["numero_fmt"] or p["codigo"]
            checked = key_id in self._selected_nums
            c_img = self._get_box(("chk", checked), 17, 17, 4, _C["primary"] if checked else "#FFFFFF", None if checked else "#B8C4D4", 1.25)
            cv.create_image(x_chk, cy, image=c_img, anchor="w")
            if checked:
                cv.create_image(x_chk + 8.5, cy, image=self._ico_chk_white, anchor="center")
            self._tbl_hits.append((x_chk - 6, y1 + 4, x_chk + 22, y2 - 4, "chk_row", key_id))

            cv.create_text(x_ped, cy, text=p["numero_fmt"], font=f_cell_sb, fill=_C["primary"], anchor="w")
            cv.create_text(x_dat, cy, text=p["data_fmt"], font=f_cell, fill="#1E293B", anchor="w")
            cv.create_text(x_val, cy, text=_format_brl(p["valor_pedido"]), font=f_cell, fill="#1E293B", anchor="w")
            cv.create_text(x_pag, cy, text=_format_brl(p["valor_pago"]), font=f_cell, fill="#1E293B", anchor="w")

            sal_fg = _C["primary"] if p["saldo_restante"] > 0 else "#475569"
            sal_fn = f_cell_sb if p["saldo_restante"] > 0 else f_cell
            cv.create_text(x_sal, cy, text=_format_brl(p["saldo_restante"]), font=sal_fn, fill=sal_fg, anchor="w")

            st = p["status"]
            if st == "Parcial":
                st_bg, st_fg, st_bd = "#FEF3C7", "#92400E", "#FCD34D"
            elif st == "Em Atraso":
                st_bg, st_fg, st_bd = COLORS.get("status_danger_bg", "#FDE8E8"), COLORS.get("status_danger_text", "#9B1C1C"), "#F5B7B7"
            elif st == "Em Aberto":
                st_bg, st_fg, st_bd = _C["group_active"], _C["primary"], "#CBD5E1"
            elif st == "Orçamento":
                st_bg, st_fg, st_bd = "#DBEAFE", "#1D4ED8", "#93C5FD"
            else:
                st_bg, st_fg, st_bd = COLORS.get("status_success_bg", "#E3F6EC"), "#0A6640", "#A7DEC0"

            st_bw, st_bh = 94, 26
            b_img = self._get_box(("st_bg", st, st_bg), st_bw, st_bh, 13, st_bg, border_hex=st_bd, border_px=1.0)
            cv.create_image(x_sts, cy, image=b_img, anchor="w")
            cv.create_text(x_sts + st_bw / 2.0, cy - 1.5, text=st, font=f_badge, fill=st_fg, anchor="center")

            # Ações alinhadas à direita:
            # - Orçamento: apenas ícone 3 pontinhos (⋮) abrindo o popup AcoesOrcamentoPopup (igual Últimas Vendas)
            # - Pedido com saldo: [Ver Detalhes] [Receber]
            # - Pedido quitado: [Ver Detalhes]
            det_w, rec_w, btn_h = 98, 82, 30
            right_edge = cw - 16
            if p.get("orcamento") or st == "Orçamento":
                k_cx = cw - 34
                if self._hover_btn == ("orc_acoes", local_i):
                    k_hov = self._get_box(("k_orc_hov", 30, 30), 30, 30, 7, "#F0F4F8")
                    cv.create_image(k_cx, cy, image=k_hov, anchor="center")
                cv.create_image(k_cx, cy, image=self._ico_kebab_orc, anchor="center")
                self._tbl_hits.append((k_cx - 18, cy - 16, k_cx + 18, cy + 16, ("orc_acoes", local_i), p))
            else:
                if p["saldo_restante"] > 0:
                    rx_btn = right_edge - rec_w
                    dx_btn = rx_btn - 8 - det_w
                    hov_rec = (self._hover_btn == ("receber", local_i))
                    rec_bg = _C["primary_hover"] if hov_rec else _C["primary"]
                    rec_img = self._get_box(("rec_bg", rec_bg), rec_w, btn_h, 8, rec_bg)
                    cv.create_image(rx_btn, cy, image=rec_img, anchor="w")
                    cv.create_text(rx_btn + rec_w / 2.0, cy - 1.5, text="Receber", font=f_btn, fill="#FFFFFF", anchor="center")
                    self._tbl_hits.append((rx_btn, cy - 15, rx_btn + rec_w, cy + 15, ("receber", local_i), p))
                else:
                    dx_btn = right_edge - det_w

                hov_det = (self._hover_btn == ("detalhes", local_i))
                det_bg = _C["hover"] if hov_det else "#FFFFFF"
                det_img = self._get_box(("det_bg", det_bg), det_w, btn_h, 8, det_bg, border_hex="#B8C4D4", border_px=1.2)
                cv.create_image(dx_btn, cy, image=det_img, anchor="w")
                cv.create_text(dx_btn + det_w / 2.0, cy - 1.5, text="Ver Detalhes", font=f_btn, fill="#1E293B", anchor="center")
                self._tbl_hits.append((dx_btn, cy - 15, dx_btn + det_w, cy + 15, ("detalhes", local_i), p))

            self._tbl_hits.append((6, y1, cw - 6, y2, "row", local_i))
            if local_i < len(page_rows) - 1:
                cv.create_line(12, y2, cw - 12, y2, fill="#EEF2F6", width=1)

    def _draw_pagination(self):
        total = len(self._filtered)
        total_pages = max(1, (total + self._per_page - 1) // self._per_page)
        if self._page_idx >= total_pages:
            self._page_idx = total_pages - 1

        if total == 0:
            self._lbl_pag_info.set_style(text="Exibindo 0 pedidos")
        else:
            s_n = self._page_idx * self._per_page + 1
            e_n = min(total, s_n + self._per_page - 1)
            self._lbl_pag_info.set_style(text=f"Exibindo {s_n}-{e_n} de {total} pedido(s)")

        pc = self._pag_cv
        pc.delete("all")
        self._pag_hits = []
        self._pag_refs = []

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

        widths = [30 if k == "page" else (20 if k == "dots" else int(meas_pag(str(v))) + 16) for k, v in items]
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
                    keys = {p["numero_fmt"] or p["codigo"] for p in page_rows}
                    if keys and keys.issubset(self._selected_nums):
                        self._selected_nums -= keys
                    else:
                        self._selected_nums |= keys
                    self._draw_table()
                elif kind == "chk_row":
                    if payload in self._selected_nums:
                        self._selected_nums.remove(payload)
                    else:
                        self._selected_nums.add(payload)
                    self._draw_table()
                elif isinstance(kind, tuple) and kind[0] == "receber":
                    self.open_pagamento_modal(pedido=payload)
                elif isinstance(kind, tuple) and kind[0] == "orc_acoes":
                    self._open_orcamento_acoes(payload)
                elif isinstance(kind, tuple) and kind[0] == "detalhes":
                    self.open_pedido_detalhes_modal(payload)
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

    def _close_sort_dropdown(self):
        dd = getattr(self, "_sort_dropdown", None)
        self._sort_dropdown = None
        if dd is not None:
            try:
                dd.destroy()
            except Exception:
                pass
        if getattr(self, "_sort_redraw_fn", None):
            try:
                self._sort_redraw_fn()
            except Exception:
                pass

    def _close_cal_dropdown(self):
        dd = getattr(self, "_cal_dropdown", None)
        self._cal_dropdown = None
        if dd is not None:
            try:
                dd.destroy()
            except Exception:
                pass

    def close_active_popups(self) -> bool:
        self._hide_limit_tip()
        closed = False
        if getattr(self, "_cal_dropdown", None) is not None:
            self._close_cal_dropdown()
            closed = True
        if getattr(self, "_sort_dropdown", None) is not None:
            self._close_sort_dropdown()
            closed = True
        self._sort_redraw_fn = None
        if getattr(self, "_orc_acoes_popup", None) is not None:
            try:
                pop = self._orc_acoes_popup
                self._orc_acoes_popup = None
                if hasattr(pop, "close"):
                    pop.close()
                closed = True
            except Exception:
                self._orc_acoes_popup = None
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
        if getattr(self, "_orc_acoes_popup", None) is not None:
            try:
                pop = self._orc_acoes_popup
                self._orc_acoes_popup = None
                if hasattr(pop, "close"):
                    pop.close()
                closed = True
            except Exception:
                self._orc_acoes_popup = None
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
        inner.pack(fill="x", padx=14, pady=(10, 12))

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

        _CrispText(grid_f, text="Status do Pedido", font=_get_font(10, "semibold"), fg="#1E293B", bg="#FFFFFF").grid(
            row=0, column=0, sticky="w", padx=(0, 10), pady=(0, 5),
        )
        _CrispText(grid_f, text="Período", font=_get_font(10, "semibold"), fg="#1E293B", bg="#FFFFFF").grid(
            row=0, column=1, sticky="w", padx=(0, 10), pady=(0, 5),
        )
        _CrispText(grid_f, text="Ordenar por", font=_get_font(10, "semibold"), fg="#1E293B", bg="#FFFFFF").grid(
            row=0, column=2, sticky="w", padx=(0, 10), pady=(0, 5),
        )

        draft = {"status": self._filter_status, "sort": self._sort_mode}

        # 1) Bloco Status do Pedido
        st_row = tk.Frame(grid_f, bg="#FFFFFF")
        st_row.grid(row=1, column=0, sticky="w", padx=(0, 10))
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

        st_opts = ("Todos", "Em Aberto", "Parcial", "Em Atraso", "Pago", "Orçamento")
        for idx_s, sn in enumerate(st_opts):
            sel = (sn == draft["status"])
            b = _PillButton(
                st_row, text=sn, font=_get_font(9.5, "semibold"),
                fg=_C["primary"] if sel else "#334155",
                bg_hex=_C["group_active"] if sel else "#FFFFFF",
                hover_hex=_C["group_active"] if sel else _C["hover"],
                parent_bg="#FFFFFF", border_hex=_C["primary"] if sel else "#CBD5E1",
                radius=16, height=32, padx=9,
                command=lambda n=sn: (draft.__setitem__("status", n), _sync_st()),
            )
            b.pack(side="left", padx=(0, 4 if idx_s < len(st_opts) - 1 else 0))
            st_btns[sn] = b

        # 2) Bloco Período (inputs Data Inicial / Data Final com floating label + mini-calendário)
        rng_row = tk.Frame(grid_f, bg="#FFFFFF")
        rng_row.grid(row=1, column=1, sticky="w", padx=(0, 10))

        ini_cv, get_dt_ini, reset_ini = self._build_date_input(rng_row, "Data Inicial", "dd/mm/aaaa", self._filter_dt_ini, width=112)
        ini_cv.pack(side="left")
        _CrispText(rng_row, text="até", font=_get_font(9.5), fg="#475569", bg="#FFFFFF").pack(side="left", padx=4, pady=(6, 0))
        fim_cv, get_dt_fim, reset_fim = self._build_date_input(rng_row, "Data Final", "dd/mm/aaaa", self._filter_dt_fim, width=112)
        fim_cv.pack(side="left")

        # 3) Bloco Ordenar por (dropdown estilizado igual Categoria do Cliente)
        sort_opts = ["Mais recentes", "Mais antigos", "Maior saldo restante", "Maior valor do pedido"]
        sel_cv = tk.Canvas(grid_f, width=155, height=36, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        sel_cv.grid(row=1, column=2, sticky="ew", padx=(0, 10), pady=(6, 0))
        sel_state = {"bg": None}

        def _draw_sort_select(_=None):
            sw = int(sel_cv.winfo_width() or 190)
            if sw < 140:
                sw = 190
            dd_open = self._sort_dropdown is not None
            b_rgba = _hex_to_rgba(_C["primary"]) if dd_open else (184, 196, 212, 255)
            b_px = 1.4 if dd_open else 1.2
            sel_cv.delete("all")
            img = _make_box_img(sw, 36, 8, (255, 255, 255, 255), b_rgba, border_px=b_px, master=sel_cv)
            sel_state["bg"] = img
            sel_cv.create_image(0, 0, image=img, anchor="nw")
            is_def = (draft["sort"] == "Mais recentes")
            sel_cv.create_text(
                13, 18,
                text=draft["sort"],
                font=_get_font(10, "normal" if is_def else "semibold"),
                fill="#1E293B" if is_def else _C["primary"],
                anchor="w",
            )
            sel_cv.create_image(sw - 16, 18, image=self._ico_caret_up if dd_open else self._ico_caret_down, anchor="center")

        self._sort_redraw_fn = _draw_sort_select

        def _toggle_sort_dropdown(_=None):
            self._close_cal_dropdown()
            if self._sort_dropdown is not None:
                self._close_sort_dropdown()
                return
            sel_cv.update_idletasks()
            dd_w = max(190, int(sel_cv.winfo_width() or 190))
            sx = sel_cv.winfo_rootx()
            sy = sel_cv.winfo_rooty()

            pad_v = 6
            row_h = 34
            max_list_h = len(sort_opts) * row_h
            box_h = max_list_h + 2 * pad_v

            dd_shell, dd_cv_wrap, d_bg_id, d_sh_mgr = _create_layered_popover(
                panel_shell, dd_w, box_h, radius=10, border_hex="#CBD5E1", border_px=1.25,
            )
            self._sort_dropdown = dd_shell

            inner_w = dd_w - 4
            dd_body = tk.Frame(dd_cv_wrap, bg="#FFFFFF", bd=0, highlightthickness=0)
            dd_cv_wrap.create_window(2, pad_v, window=dd_body, anchor="nw", width=inner_w, height=max_list_h)

            row_w = max(170, inner_w - 10)
            for opt in sort_opts:
                is_cur = (opt == draft["sort"])
                r_cv = tk.Canvas(dd_body, width=inner_w, height=row_h, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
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
                        rcv.create_image(inner_w - 18, row_h // 2, image=self._ico_check_dark, anchor="center")

                _draw_opt()
                r_cv.bind("<Button-1>", lambda _, val=opt: (draft.__setitem__("sort", val), self._close_sort_dropdown()))
                r_cv.bind("<Enter>", lambda _, d=_draw_opt, st=r_st: (st.__setitem__("hov", True), d()))
                r_cv.bind("<Leave>", lambda _, d=_draw_opt, st=r_st: (st.__setitem__("hov", False), d()))

            _place_layered_popover(
                dd_shell, dd_cv_wrap, d_bg_id, d_sh_mgr, sx, sy + 40, dd_w, box_h,
                radius=10, border_hex="#CBD5E1", border_px=1.25,
            )
            dd_shell.bind("<Escape>", lambda _e: self._close_sort_dropdown())
            _draw_sort_select()

        sel_cv.bind("<Configure>", _draw_sort_select)
        sel_cv.bind("<Button-1>", _toggle_sort_dropdown)

        # 4) Ações à direita: Limpar Filtros + Aplicar Filtros
        acts_row = tk.Frame(grid_f, bg="#FFFFFF")
        acts_row.grid(row=1, column=3, sticky="e", pady=(6, 0))

        def _apply():
            d_ini = get_dt_ini()
            d_fim = get_dt_fim()
            if d_ini is not None and d_fim is not None and d_ini > d_fim:
                d_ini, d_fim = d_fim, d_ini
            self._filter_status = draft["status"]
            self._filter_dt_ini = d_ini
            self._filter_dt_fim = d_fim
            self._sort_mode = draft["sort"]
            self._page_idx = 0
            self.close_active_popups()
            self._apply_filters_and_draw()

        def _clear():
            self._close_sort_dropdown()
            self._close_cal_dropdown()
            draft["status"] = "Todos"
            draft["sort"] = "Mais recentes"
            reset_ini()
            reset_fim()
            _sync_st()
            _draw_sort_select()
            self._filter_status = "Todos"
            self._filter_dt_ini = None
            self._filter_dt_fim = None
            self._sort_mode = "Mais recentes"
            self._page_idx = 0
            self._apply_filters_and_draw()

        lbl_clr = _CrispText(acts_row, text="Limpar Filtros", font=_get_font(10, "semibold"), fg="#334155", bg="#FFFFFF", cursor="hand2", padx=10)
        lbl_clr.pack(side="left", padx=(0, 8))
        lbl_clr.bind("<Button-1>", lambda _: _clear())
        lbl_clr.bind("<Enter>", lambda _: lbl_clr.set_style(fg=_C["primary"]))
        lbl_clr.bind("<Leave>", lambda _: lbl_clr.set_style(fg="#334155"))

        _PillButton(
            acts_row, text="Aplicar Filtros", font=_get_font(10, "semibold"),
            fg="#FFFFFF", bg_hex=_C["primary"], hover_hex=_C["primary_hover"],
            parent_bg="#FFFFFF", radius=9, height=36, padx=16, command=_apply,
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
                in_extra = False
                for extra in (self._sort_dropdown, self._cal_dropdown):
                    if extra is not None and extra.winfo_exists():
                        ex1, ey1 = extra.winfo_rootx(), extra.winfo_rooty()
                        if ex1 <= ev.x_root <= ex1 + extra.winfo_width() and ey1 <= ev.y_root <= ey1 + extra.winfo_height():
                            in_extra = True
                            break
                bx1, by1 = self._btn_filtros.winfo_rootx(), self._btn_filtros.winfo_rooty()
                in_btn = (bx1 <= ev.x_root <= bx1 + self._btn_filtros.winfo_width() and by1 <= ev.y_root <= by1 + self._btn_filtros.winfo_height())
                if not (in_p or in_extra or in_btn):
                    self.close_active_popups()
            except Exception:
                self.close_active_popups()

        panel_shell.bind("<Escape>", lambda _e: self.close_active_popups())
        panel_shell.after_idle(lambda: setattr(panel_shell, "_outside_bind_id", top_win.bind("<Button-1>", _outside_filter, add="+")) if panel_shell.winfo_exists() else None)
        _place_filter()
        self._sync_filter_btn()
        panel_shell.after_idle(_draw_sort_select)

    def _build_date_input(self, parent, label_txt: str, ph_txt: str, init_dt: datetime.date | None, width: int = 116, cal_host=None):
        """Input com floating label na borda superior e mini-calendário acoplado."""
        _MESES_PT = [
            "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
            "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
        ]
        cv = tk.Canvas(parent, width=width, height=44, bg="#FFFFFF", bd=0, highlightthickness=0)
        state = {"focused": False, "is_ph": init_dt is None, "bg_ref": None, "ico_ref": None}
        var = tk.StringVar(
            value=(init_dt.strftime("%d/%m/%Y") if init_dt is not None else ph_txt)
        )
        f_lbl = _get_font(8.5, "semibold")
        f_inp = _get_font(9.5)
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
            ico = _make_calendar_icon((13, 13), (11, 27, 51, 255) if state["focused"] else (100, 116, 139, 255), master=cv)
            state["ico_ref"] = ico
            ico_id = cv.create_image(width - 14, 24, image=ico, anchor="center", tags=("box", "cal_btn"))
            cv.tag_bind(ico_id, "<Button-1>", lambda _e: _open_cal())
            cv.tag_bind(ico_id, "<Enter>", lambda _e: cv.configure(cursor="hand2"))
            cv.tag_bind(ico_id, "<Leave>", lambda _e: cv.configure(cursor=""))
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
        ent.place(x=9, y=13, width=width - 33, height=22)

        def _set_date(dt_val: datetime.date):
            state["is_ph"] = False
            state["focused"] = False
            ent.configure(fg="#0B1B33")
            var.set(dt_val.strftime("%d/%m/%Y"))
            _redraw_box()

        def _open_cal():
            self._close_sort_dropdown()
            already = (
                getattr(self, "_cal_dropdown", None) is not None
                and getattr(self._cal_dropdown, "_owner_cv", None) is cv
            )
            self._close_cal_dropdown()
            if already:
                return
            host = cal_host if cal_host is not None else self.winfo_toplevel()
            cur_dt = _get_parsed() or datetime.date.today()
            cal_state = {"y": cur_dt.year, "m": cur_dt.month}

            cv.update_idletasks()
            rx = cv.winfo_rootx()
            ry = cv.winfo_rooty()
            scr_w = self.winfo_screenwidth()
            scr_h = self.winfo_screenheight()

            cw, ch = 228, 220
            cal_win, c_shell, c_bg_id, c_sh_mgr = _create_layered_popover(
                host, cw, ch, radius=10, border_hex="#CBD5E1", border_px=1.2,
            )
            cal_win._owner_cv = cv
            self._cal_dropdown = cal_win
            c_shell._dyn_refs = []

            ox, oy = 10, 8
            iw = cw - 20

            def _shift(dm):
                m = cal_state["m"] + dm
                y = cal_state["y"]
                if m < 1:
                    m, y = 12, y - 1
                elif m > 12:
                    m, y = 1, y + 1
                cal_state["m"], cal_state["y"] = m, y
                _render_cal()

            def _render_cal():
                c_shell.delete("cal_dyn")
                c_shell._dyn_refs = []

                # Cabeçalho mês/ano e setas ‹ › desenhados diretamente no canvas (zero flicker)
                c_shell.create_text(ox + 10, oy + 12, text="‹", font=_get_font(12, "bold"), fill="#334155", anchor="center", tags=("cal_dyn",))
                hit_p = c_shell.create_rectangle(ox - 2, oy, ox + 26, oy + 24, fill="", outline="", tags=("cal_dyn",))
                c_shell.tag_bind(hit_p, "<Button-1>", lambda _e: (_shift(-1), "break")[1])
                c_shell.tag_bind(hit_p, "<Enter>", lambda _e: c_shell.configure(cursor="hand2"))
                c_shell.tag_bind(hit_p, "<Leave>", lambda _e: c_shell.configure(cursor=""))

                c_shell.create_text(
                    ox + iw / 2, oy + 12,
                    text=f"{_MESES_PT[cal_state['m'] - 1]} {cal_state['y']}",
                    font=_get_font(9.5, "semibold"), fill=_C["primary"], anchor="center", tags=("cal_dyn",),
                )

                c_shell.create_text(ox + iw - 10, oy + 12, text="›", font=_get_font(12, "bold"), fill="#334155", anchor="center", tags=("cal_dyn",))
                hit_n = c_shell.create_rectangle(ox + iw - 26, oy, ox + iw + 2, oy + 24, fill="", outline="", tags=("cal_dyn",))
                c_shell.tag_bind(hit_n, "<Button-1>", lambda _e: (_shift(1), "break")[1])
                c_shell.tag_bind(hit_n, "<Enter>", lambda _e: c_shell.configure(cursor="hand2"))
                c_shell.tag_bind(hit_n, "<Leave>", lambda _e: c_shell.configure(cursor=""))

                col_w = iw / 7.0
                for idx_d, wd_lbl in enumerate(["D", "S", "T", "Q", "Q", "S", "S"]):
                    c_shell.create_text(
                        ox + idx_d * col_w + col_w / 2, oy + 35,
                        text=wd_lbl, font=_get_font(8.5, "semibold"), fill="#64748B", tags=("cal_dyn",),
                    )

                picked = _get_parsed()
                today = datetime.date.today()
                weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(cal_state["y"], cal_state["m"])
                for r_idx, wk in enumerate(weeks[:6]):
                    yc = oy + 56 + r_idx * 24
                    for c_idx, d_obj in enumerate(wk):
                        xc = ox + c_idx * col_w + col_w / 2
                        in_m = (d_obj.month == cal_state["m"])
                        is_sel = (picked == d_obj)
                        is_td = (today == d_obj)
                        if is_sel:
                            pill = _make_box_img(24, 20, 6, _hex_to_rgba(_C["primary"]), master=c_shell)
                            c_shell._dyn_refs.append(pill)
                            c_shell.create_image(xc, yc, image=pill, anchor="center", tags=("cal_dyn",))
                            fg_d, fn_d = "#FFFFFF", _get_font(8.5, "bold")
                        elif is_td:
                            pill = _make_box_img(24, 20, 6, _hex_to_rgba(_C["group_active"]), master=c_shell)
                            c_shell._dyn_refs.append(pill)
                            c_shell.create_image(xc, yc, image=pill, anchor="center", tags=("cal_dyn",))
                            fg_d, fn_d = _C["primary"], _get_font(8.5, "semibold")
                        else:
                            fg_d = "#1E293B" if in_m else "#CBD5E1"
                            fn_d = _get_font(8.5)
                        c_shell.create_text(xc, yc, text=str(d_obj.day), font=fn_d, fill=fg_d, tags=("cal_dyn",))
                        hit = c_shell.create_rectangle(
                            ox + c_idx * col_w + 1, yc - 10, ox + (c_idx + 1) * col_w - 1, yc + 10,
                            fill="", outline="", tags=("cal_dyn",),
                        )
                        c_shell.tag_bind(hit, "<Button-1>", lambda _e, dv=d_obj: (_set_date(dv), self._close_cal_dropdown()))
                        c_shell.tag_bind(hit, "<Enter>", lambda _e: c_shell.configure(cursor="hand2"))
                        c_shell.tag_bind(hit, "<Leave>", lambda _e: c_shell.configure(cursor=""))

            _render_cal()
            px = min(max(8, rx), max(8, scr_w - cw - 12))
            py = ry + 44
            if py + ch > scr_h - 12:
                py = max(8, ry - ch - 4)
            _place_layered_popover(
                cal_win, c_shell, c_bg_id, c_sh_mgr, px, py, cw, ch,
                radius=10, border_hex="#CBD5E1", border_px=1.2,
            )
            cal_win.bind("<Escape>", lambda _e: self._close_cal_dropdown())

        def _fin(_=None):
            self._close_sort_dropdown()
            self._close_cal_dropdown()
            state["focused"] = True
            if state["is_ph"]:
                state["is_ph"] = False
                ent.configure(fg="#0B1B33")
                var.set("")
            _redraw_box()

        def _fout(_=None):
            state["focused"] = False
            raw = var.get().strip()
            if not raw:
                state["is_ph"] = True
                ent.configure(fg="#64748B")
                var.set(ph_txt)
            else:
                parsed = _parse_date_br(raw)
                if parsed is not None:
                    var.set(parsed.strftime("%d/%m/%Y"))
            _redraw_box()

        def _get_parsed() -> datetime.date | None:
            if state["is_ph"]:
                return None
            return _parse_date_br(var.get())

        def _reset():
            state["focused"] = False
            state["is_ph"] = True
            ent.configure(fg="#64748B")
            var.set(ph_txt)
            _redraw_box()

        ent.bind("<FocusIn>", _fin)
        ent.bind("<FocusOut>", _fout)
        return cv, _get_parsed, _reset

    # ── Exportar CSV + Modais da Página ──────────────────────────────────────

    def _export_csv(self):
        self.close_active_popups()
        nome_slug = "".join(ch if ch.isalnum() else "_" for ch in self._cliente_row.get("nome", "cliente").lower()).strip("_") or "cliente"
        path = filedialog.asksaveasfilename(
            title="Exportar Histórico do Cliente",
            defaultextension=".csv",
            initialfile=f"historico_{nome_slug}.csv",
            filetypes=[("Planilha CSV", "*.csv")],
        )
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(["Pedido", "Data", "Valor do Pedido", "Valor Pago", "Saldo Restante", "Status"])
            for p in self._filtered:
                writer.writerow([
                    p["numero_fmt"],
                    p["data_fmt"],
                    f"{p['valor_pedido']:.2f}".replace(".", ","),
                    f"{p['valor_pago']:.2f}".replace(".", ","),
                    f"{p['saldo_restante']:.2f}".replace(".", ","),
                    p["status"],
                ])
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast("Histórico exportado com sucesso!")

    def open_pagamento_modal(self, pedido: dict | None = None):
        """Abre o modal Registrar Pagamento já preenchido com este cliente (e opcionalmente este pedido)."""
        self.close_active_popups()
        from pages.resumo_clientes import ResumoClientesView
        helper = getattr(self._admin, "_resumo_view", None)
        if helper is None:
            helper = ResumoClientesView(self._admin._content_area, admin_page=self._admin, app=self._app)
        init_v = pedido["saldo_restante"] if pedido and pedido.get("saldo_restante", 0) > 0 else None
        p_num = pedido.get("numero") if pedido else None
        helper.open_pagamento_modal(
            row=self._cliente_row,
            initial_val=init_v,
            pedido_numero=p_num,
            on_saved=self.refresh_data,
        )

    def open_extrato_modal(self):
        """Abre a gaveta lateral à direita da página com o Extrato de Pagamentos do cliente."""
        self.close_active_popups()
        self._admin.close_active_popups()

        top = self.winfo_toplevel()
        top.update_idletasks()
        def _compute_drawer_geom():
            rx_n, ry_n, rw_n, rh_n = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()
            bc = getattr(top, "body_container", None)
            if bc is not None and bc.winfo_exists():
                ty_n = bc.winfo_rooty()
                ah_n = max(320, bc.winfo_height() or (rh_n - max(0, ty_n - ry_n)))
            else:
                ty_n = ry_n + 46
                ah_n = max(320, rh_n - 46)
            dw_n = min(460, max(410, int(rw_n * 0.35)))
            dx_n = rx_n + rw_n - dw_n
            return rx_n, ry_n, rw_n, rh_n, ty_n, ah_n, dw_n, dx_n

        rx, ry, rw, rh, top_y, area_h, drawer_w, dx = _compute_drawer_geom()

        scrim = tk.Toplevel(top)
        scrim.overrideredirect(True)
        scrim.configure(bg="#000000")
        try:
            scrim.attributes("-alpha", 0.38)
        except Exception:
            pass
        scrim.geometry(f"{rw}x{area_h}+{rx}+{top_y}")
        _set_win32_owner(scrim, top)

        drawer = tk.Toplevel(top)
        drawer.overrideredirect(True)
        drawer.configure(bg="#FFFFFF")
        drawer.geometry(f"{drawer_w}x{area_h}+{dx}+{top_y}")
        _set_win32_owner(drawer, top)
        scrim.lift(top)
        drawer.lift(scrim)
        drawer.focus_force()

        self._admin._active_scrim = scrim
        self._admin._active_modal = drawer

        extrato_all = list(self._summary.get("extrato_pagamentos") or [])
        nome_cli = self._cliente_row.get("nome", "Cliente")
        saldo_dev = float(self._summary.get("saldo_devedor") or 0.0)
        state = {
            "forma": "Todos",
            "dt_ini": None,
            "dt_fim": None,
            "period_pop": None,
            "summary_ref": None,
            "filtered": list(extrato_all),
        }

        def _close_period_pop():
            pp = state.get("period_pop")
            state["period_pop"] = None
            if pp is not None:
                try:
                    pp.destroy()
                except Exception:
                    pass
            _sync_period_btn()

        resize_bind = {"id": None, "job": None, "last": (rx, top_y, rw, area_h, drawer_w, dx)}

        def _unbind_resize():
            if resize_bind["job"] is not None:
                try:
                    top.after_cancel(resize_bind["job"])
                except Exception:
                    pass
                resize_bind["job"] = None
            if resize_bind["id"] is not None and top.winfo_exists():
                try:
                    top.unbind("<Configure>", resize_bind["id"])
                except Exception:
                    pass
                resize_bind["id"] = None

        def _close_drawer(_=None):
            _unbind_resize()
            _close_period_pop()
            self._close_cal_dropdown()
            self._admin.close_active_popups()
            _bring_window_front(top)

        def _is_descendant(widget, ancestor) -> bool:
            w = widget
            while w is not None:
                if w is ancestor:
                    return True
                w = getattr(w, "master", None)
            return False

        def _on_drawer_click(event=None):
            try:
                had_focus = top.focus_displayof() is not None
                w = getattr(event, "widget", None)
                pp = state.get("period_pop")
                cal = getattr(self, "_cal_dropdown", None)
                in_pop = (pp is not None and _is_descendant(w, pp))
                in_cal = (cal is not None and _is_descendant(w, cal))
                in_btn = _is_descendant(w, btn_periodo)
                if not in_pop and not in_cal and not in_btn:
                    if cal is not None:
                        self._close_cal_dropdown()
                    if pp is not None:
                        _close_period_pop()
                if not had_focus:
                    top.lift()
                    if scrim.winfo_exists():
                        scrim.lift(top)
                        drawer.lift(scrim)
                    else:
                        drawer.lift(top)
                    _bring_window_front(drawer)
                    if w is not None and isinstance(w, tk.Entry):
                        drawer.after_idle(lambda ew=w: ew.focus_set() if ew.winfo_exists() else None)
            except Exception:
                pass

        scrim.bind("<Button-1>", _close_drawer)
        drawer.bind("<Escape>", _close_drawer)
        drawer.bind("<Button-1>", _on_drawer_click, add="+")

        # Borda esquerda sutil separando a gaveta do conteúdo escurecido
        tk.Frame(drawer, bg="#CBD5E1", width=1).pack(side="left", fill="y")
        wrap = tk.Frame(drawer, bg="#FFFFFF")
        wrap.pack(side="left", fill="both", expand=True)

        inner_w = drawer_w - 1 - 44

        # ── Cabeçalho ──
        hdr = tk.Frame(wrap, bg="#FFFFFF")
        hdr.pack(fill="x", padx=22, pady=(20, 14))

        def _imprimir_extrato(_=None):
            itens_ext = list(state.get("filtered") or [])
            cnt = len(itens_ext)
            cnt_lbl = "1 lançamento" if cnt == 1 else f"{cnt} lançamentos"
            msg = (
                f"Extrato enviado para impressão! ({cnt_lbl})"
                if cnt > 0
                else "Nenhum lançamento no extrato para imprimir."
            )
            old_t = getattr(drawer, "_local_toast", None)
            if old_t is not None:
                try:
                    old_t.destroy()
                except Exception:
                    pass
            t_bg = "#16A34A" if cnt > 0 else "#475569"
            t_cv = tk.Canvas(wrap, width=inner_w, height=42, bg="#FFFFFF", bd=0, highlightthickness=0)
            drawer._local_toast = t_cv
            t_img = _make_box_img(inner_w, 42, 10, _hex_to_rgba(t_bg), master=t_cv)
            t_cv._bg_ref = t_img
            t_cv.create_image(0, 0, image=t_img, anchor="nw")
            t_cv.create_text(
                inner_w // 2, 21,
                text=msg,
                font=_get_font(9.5, "semibold"),
                fill="#FFFFFF",
                anchor="center",
                width=inner_w - 28,
            )
            t_cv.place(relx=0.5, rely=1.0, y=-16, anchor="s", width=inner_w, height=42)
            tk.Misc.lift(t_cv)
            drawer.after(2400, lambda f=t_cv: f.destroy() if f.winfo_exists() else None)

        def _make_hdr_icon_btn(parent, ico_n, ico_h, command, padx=(0, 0)):
            b = tk.Canvas(parent, width=34, height=34, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
            b.pack(side="right", anchor="n", padx=padx)
            b_norm = _make_box_img(34, 34, 9, (255, 255, 255, 255), (203, 213, 225, 255), border_px=1.2, master=b)
            b_hov = _make_box_img(34, 34, 9, _hex_to_rgba("#F1F5F9"), _hex_to_rgba(_C["primary"]), border_px=1.2, master=b)
            b._refs = (b_norm, b_hov, ico_n, ico_h)

            def _draw_btn(hov: bool):
                b.delete("all")
                b.create_image(0, 0, image=b_hov if hov else b_norm, anchor="nw")
                b.create_image(17, 17, image=ico_h if hov else ico_n, anchor="center")

            _draw_btn(False)
            b.bind("<Enter>", lambda _e: _draw_btn(True))
            b.bind("<Leave>", lambda _e: _draw_btn(False))
            b.bind("<Button-1>", command)
            return b

        # Botões empacotados PRIMEIRO à direita para nunca serem comprimidos pelo título/nome do cliente
        hdr_btns = tk.Frame(hdr, bg="#FFFFFF", width=76, height=34)
        hdr_btns.pack(side="right", anchor="n", padx=(10, 0))
        hdr_btns.pack_propagate(False)

        btn_x = _make_hdr_icon_btn(
            hdr_btns,
            _make_close_icon((11, 11), color=(100, 116, 139, 255), master=hdr_btns),
            _make_close_icon((11, 11), color=_hex_to_rgba(_C["primary"]), master=hdr_btns),
            _close_drawer,
        )
        btn_print = _make_hdr_icon_btn(
            hdr_btns,
            _make_printer_icon((15, 15), color=(100, 116, 139, 255), master=hdr_btns),
            _make_printer_icon((15, 15), color=_hex_to_rgba(_C["primary"]), master=hdr_btns),
            _imprimir_extrato,
            padx=(0, 8),
        )

        hdr_l = tk.Frame(hdr, bg="#FFFFFF")
        hdr_l.pack(side="left", fill="x", expand=True)
        text_wrap_w = max(160, inner_w - 86)
        lbl_hdr_title = _CrispText(
            hdr_l,
            text="Extrato de Pagamentos",
            font=_get_font(14, "semibold"),
            fg=_C["primary"],
            bg="#FFFFFF",
            wraplength=text_wrap_w,
        )
        lbl_hdr_title.pack(anchor="w")
        lbl_hdr_sub = _CrispText(
            hdr_l,
            text=f"{nome_cli} • Saldo devedor: {_format_brl(saldo_dev)}",
            font=_get_font(9.5),
            fg="#475569",
            bg="#FFFFFF",
            wraplength=text_wrap_w,
        )
        lbl_hdr_sub.pack(anchor="w", pady=(3, 0))

        def _apply_drawer_geom():
            resize_bind["job"] = None
            if not drawer.winfo_exists() or not scrim.winfo_exists() or not top.winfo_exists():
                _unbind_resize()
                return
            rx_n, _, rw_n, _, ty_n, ah_n, dw_n, dx_n = _compute_drawer_geom()
            cur = (rx_n, ty_n, rw_n, ah_n, dw_n, dx_n)
            if cur == resize_bind["last"]:
                return
            resize_bind["last"] = cur
            scrim.geometry(f"{rw_n}x{ah_n}+{rx_n}+{ty_n}")
            drawer.geometry(f"{dw_n}x{ah_n}+{dx_n}+{ty_n}")
            drawer.update_idletasks()
            new_inner_w = dw_n - 1 - 44
            new_wrap_w = max(160, new_inner_w - 86)
            lbl_hdr_title.set_style(wraplength=new_wrap_w)
            lbl_hdr_sub.set_style(wraplength=new_wrap_w)
            scrim.lift(top)
            drawer.lift(scrim)
            pp = state.get("period_pop")
            if pp is not None and pp.winfo_exists() and callable(getattr(pp, "_reposition_fn", None)):
                pp._reposition_fn()

        def _on_top_configure(_=None):
            if not drawer.winfo_exists():
                _unbind_resize()
                return
            rx_n, _, rw_n, _, ty_n, ah_n, dw_n, dx_n = _compute_drawer_geom()
            if (rx_n, ty_n, rw_n, ah_n, dw_n, dx_n) == resize_bind["last"]:
                return
            _apply_drawer_geom()

        resize_bind["id"] = top.bind("<Configure>", _on_top_configure, add="+")
        drawer.bind("<Destroy>", lambda _e: _unbind_resize(), add="+")

        # ── Card Total Recebido ──
        sum_cv = tk.Canvas(wrap, width=inner_w, height=74, bg="#FFFFFF", bd=0, highlightthickness=0)
        sum_cv.pack(fill="x", padx=22, pady=(0, 14))

        def _draw_summary_card(rows_list: list[dict]):
            sum_cv.delete("all")
            cw = max(280, int(sum_cv.winfo_width() or inner_w))
            bg_card = _make_box_img(cw, 74, 12, (255, 255, 255, 255), (203, 213, 225, 255), border_px=1.2, master=sum_cv)
            state["summary_ref"] = bg_card
            sum_cv.create_image(0, 0, image=bg_card, anchor="nw")
            cnt = len(rows_list)
            tot = round(sum(float(r.get("valor") or 0.0) for r in rows_list), 2)
            cnt_txt = f"{cnt} lançamento" if cnt == 1 else f"{cnt} lançamentos"
            sum_cv.create_text(16, 25, text="Total Recebido", font=_get_font(9.5), fill="#475569", anchor="w")
            sum_cv.create_text(16, 49, text=cnt_txt, font=_get_font(9), fill="#64748B", anchor="w")
            sum_cv.create_text(cw - 16, 37, text=_format_brl(tot), font=_get_font(16, "bold"), fill="#065F46", anchor="e")

        sum_cv.bind("<Configure>", lambda _e: _draw_summary_card(state["filtered"]))

        # ── Filtros (Todos | PIX | Dinheiro | Cartão   [Período]) ──
        flt_row = tk.Frame(wrap, bg="#FFFFFF")
        flt_row.pack(fill="x", padx=22, pady=(0, 14))

        pill_btns = {}
        for idx_p, pname in enumerate(("Todos", "PIX", "Dinheiro", "Cartão")):
            is_sel = (pname == state["forma"])
            pb = _PillButton(
                flt_row,
                text=pname,
                font=_get_font(9, "semibold"),
                fg="#FFFFFF" if is_sel else "#1E293B",
                bg_hex=_C["primary"] if is_sel else "#FFFFFF",
                hover_hex=_C["primary_hover"] if is_sel else _C["hover"],
                parent_bg="#FFFFFF",
                border_hex=None if is_sel else "#CBD5E1",
                radius=15,
                height=30,
                padx=10,
                command=lambda n=pname: _select_forma(n),
            )
            pb.pack(side="left", padx=(0, 6 if idx_p < 3 else 0))
            pill_btns[pname] = pb

        def _sync_period_btn():
            act = (state["period_pop"] is not None) or (state["dt_ini"] is not None) or (state["dt_fim"] is not None)
            btn_periodo.set_style(
                fg=_C["primary"] if act else "#1E293B",
                bg_hex=_C["group_active"] if act else "#FFFFFF",
                hover_hex=_C["group_active"] if act else _C["hover"],
                border_hex=_C["primary"] if act else "#CBD5E1",
                icon=self._ico_funnel_act if act else self._ico_funnel,
            )

        def _toggle_period_popover():
            if state["period_pop"] is not None:
                self._close_cal_dropdown()
                _close_period_pop()
                return

            bx_r = btn_periodo.winfo_rootx() + btn_periodo.winfo_width()
            by_b = btn_periodo.winfo_rooty() + btn_periodo.winfo_height()

            pw = min(inner_w, 304)
            p_shell, p_cv, p_bg_id, p_sh_mgr = _create_layered_popover(
                drawer, pw, 150, radius=12, border_hex="#CBD5E1", border_px=1.2,
            )
            state["period_pop"] = p_shell

            p_body = tk.Frame(p_cv, bg="#FFFFFF", bd=0, highlightthickness=0)
            p_win = p_cv.create_window(2, 2, window=p_body, anchor="nw")

            pin = tk.Frame(p_body, bg="#FFFFFF")
            pin.pack(fill="both", expand=True, padx=14, pady=(12, 12))
            _CrispText(pin, text="Filtrar Período", font=_get_font(10, "semibold"), fg=_C["primary"], bg="#FFFFFF").pack(anchor="w", pady=(0, 8))

            d_row = tk.Frame(pin, bg="#FFFFFF")
            d_row.pack(fill="x")
            ini_cv, get_ini, reset_ini = self._build_date_input(d_row, "Data Inicial", "dd/mm/aaaa", state["dt_ini"], width=116, cal_host=p_shell)
            ini_cv.pack(side="left")
            _CrispText(d_row, text="até", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(side="left", padx=4, pady=(6, 0))
            fim_cv, get_fim, reset_fim = self._build_date_input(d_row, "Data Final", "dd/mm/aaaa", state["dt_fim"], width=116, cal_host=p_shell)
            fim_cv.pack(side="left")

            p_acts = tk.Frame(pin, bg="#FFFFFF")
            p_acts.pack(fill="x", pady=(10, 0))

            def _clr_p():
                self._close_cal_dropdown()
                reset_ini()
                reset_fim()
                state["dt_ini"] = None
                state["dt_fim"] = None
                _sync_period_btn()
                _render_list()

            def _apl_p():
                di = get_ini()
                df = get_fim()
                if di is not None and df is not None and di > df:
                    di, df = df, di
                state["dt_ini"] = di
                state["dt_fim"] = df
                self._close_cal_dropdown()
                _close_period_pop()
                _render_list()

            lbl_p_clr = _CrispText(p_acts, text="Limpar", font=_get_font(9.5, "semibold"), fg="#475569", bg="#FFFFFF", cursor="hand2", padx=6)
            lbl_p_clr.pack(side="left")
            lbl_p_clr.bind("<Button-1>", lambda _e: _clr_p())
            lbl_p_clr.bind("<Enter>", lambda _e: lbl_p_clr.set_style(fg=_C["primary"]))
            lbl_p_clr.bind("<Leave>", lambda _e: lbl_p_clr.set_style(fg="#475569"))

            _PillButton(
                p_acts, text="Aplicar", font=_get_font(9.5, "semibold"),
                fg="#FFFFFF", bg_hex=_C["primary"], hover_hex=_C["primary_hover"],
                parent_bg="#FFFFFF", radius=8, height=30, padx=14, command=_apl_p,
            ).pack(side="right")

            p_body.update_idletasks()
            ph = p_body.winfo_reqheight()
            box_h = ph + 10
            p_cv.itemconfig(p_win, width=pw - 4, height=ph)

            def _place_p():
                if not p_shell.winfo_exists() or not btn_periodo.winfo_exists():
                    return
                btn_periodo.update_idletasks()
                bx_r2 = btn_periodo.winfo_rootx() + btn_periodo.winfo_width()
                by_b2 = btn_periodo.winfo_rooty() + btn_periodo.winfo_height()
                px = max(8, bx_r2 - pw + 4)
                py = by_b2 + 4
                _place_layered_popover(
                    p_shell, p_cv, p_bg_id, p_sh_mgr, px, py, pw, box_h,
                    radius=12, border_hex="#CBD5E1", border_px=1.2,
                )

            p_shell._reposition_fn = _place_p
            _place_p()
            _sync_period_btn()

        btn_periodo = _PillButton(
            flt_row,
            text="Período",
            font=_get_font(9, "semibold"),
            fg="#1E293B",
            bg_hex="#FFFFFF",
            hover_hex=_C["hover"],
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=15,
            height=30,
            padx=10,
            icon=self._ico_funnel,
            command=_toggle_period_popover,
        )
        btn_periodo.pack(side="right")

        tk.Frame(wrap, bg="#E2E8F0", height=1).pack(fill="x", padx=22)

        # ── Lista rolável de lançamentos ──
        list_host = tk.Frame(wrap, bg="#FFFFFF")
        list_host.pack(fill="both", expand=True, padx=22, pady=(4, 18))

        list_cv = tk.Canvas(list_host, bg="#FFFFFF", bd=0, highlightthickness=0)
        list_sb = _ThinScrollbar(list_host, command=list_cv.yview, bg="#FFFFFF", width=8)
        list_cv.configure(yscrollcommand=list_sb.set)
        list_cv.pack(side="left", fill="both", expand=True)

        list_inner = tk.Frame(list_cv, bg="#FFFFFF")
        list_win = list_cv.create_window((0, 0), window=list_inner, anchor="nw")

        def _sync_scroll(_=None):
            list_cv.update_idletasks()
            list_cv.configure(scrollregion=list_cv.bbox("all"))
            bbox = list_cv.bbox("all")
            need = bool(bbox and bbox[3] > max(120, list_cv.winfo_height()))
            if need and not list_sb.winfo_ismapped():
                list_sb.pack(side="right", fill="y", padx=(4, 0))
            elif not need and list_sb.winfo_ismapped():
                list_sb.pack_forget()

        list_cv.bind("<Configure>", lambda e: (list_cv.itemconfig(list_win, width=e.width), _sync_scroll()))
        list_inner.bind("<Configure>", _sync_scroll)

        def _on_mw(e):
            if list_cv.yview() != (0.0, 1.0):
                list_cv.yview_scroll(-1 * int(e.delta / 120), "units")

        list_cv.bind("<MouseWheel>", _on_mw)

        def _match_forma(forma_str: str, pill: str) -> bool:
            if pill == "Todos":
                return True
            fl = forma_str.lower()
            if pill == "PIX":
                return "pix" in fl
            if pill == "Dinheiro":
                return "dinheiro" in fl
            if pill == "Cartão":
                return any(k in fl for k in ("cart", "créd", "cred", "déb", "deb"))
            return True

        def _select_forma(pname: str):
            state["forma"] = pname
            for k, btn in pill_btns.items():
                sel = (k == pname)
                btn.set_style(
                    fg="#FFFFFF" if sel else "#1E293B",
                    bg_hex=_C["primary"] if sel else "#FFFFFF",
                    hover_hex=_C["primary_hover"] if sel else _C["hover"],
                    border_hex=None if sel else "#CBD5E1",
                )
            _render_list()

        def _render_list():
            for w in list_inner.winfo_children():
                w.destroy()

            di, df = state["dt_ini"], state["dt_fim"]
            res = []
            for it in extrato_all:
                if not _match_forma(str(it.get("forma") or ""), state["forma"]):
                    continue
                if di is not None or df is not None:
                    pdt = it.get("_dt")
                    if not pdt or pdt == datetime.datetime.min:
                        continue
                    pd = pdt.date()
                    if di is not None and pd < di:
                        continue
                    if df is not None and pd > df:
                        continue
                res.append(it)

            state["filtered"] = res
            _draw_summary_card(res)

            if not res:
                has_flt = (state["forma"] != "Todos") or (di is not None) or (df is not None)
                msg = (
                    "Nenhum pagamento encontrado para os filtros selecionados."
                    if has_flt
                    else "Nenhum recebimento registrado para este cliente."
                )
                empty_box = tk.Frame(list_inner, bg="#FFFFFF")
                empty_box.pack(fill="x", pady=44)
                _CrispText(empty_box, text=msg, font=_get_font(10), fg="#475569", bg="#FFFFFF").pack(anchor="center")
                if has_flt:
                    lbl_rst = _CrispText(
                        empty_box, text="Limpar filtros", font=_get_font(9.5, "semibold"),
                        fg=_C["primary"], bg="#FFFFFF", cursor="hand2",
                    )
                    lbl_rst.pack(anchor="center", pady=(8, 0))
                    lbl_rst.bind(
                        "<Button-1>",
                        lambda _e: (
                            state.__setitem__("dt_ini", None),
                            state.__setitem__("dt_fim", None),
                            _sync_period_btn(),
                            _select_forma("Todos"),
                        ),
                    )
                list_inner.after_idle(_sync_scroll)
                return

            for it in res:
                rc = tk.Canvas(list_inner, height=68, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
                rc.pack(fill="x")
                item_data = it

                def _draw_row(ev=None, canvas=rc, item=item_data):
                    rw_c = int((ev.width if ev else canvas.winfo_width()) or inner_w)
                    if rw_c < 180:
                        rw_c = inner_w
                    canvas.delete("all")
                    top_l = f"{item.get('data_fmt') or '—'} • {item.get('pedido_fmt') or 'Recebimento Avulso'}"
                    bot_l = f"{item.get('tipo_baixa') or 'Recebimento'} • {item.get('forma') or 'Dinheiro'}"
                    val_r = f"+ {_format_brl(item.get('valor') or 0.0)}"
                    s_apos = item.get("saldo_pedido_apos")
                    bot_r = f"Saldo pedido: {_format_brl(s_apos)}" if s_apos is not None else "Crédito em conta"

                    canvas.create_text(0, 22, text=top_l, font=_get_font(10.5, "semibold"), fill=_C["primary"], anchor="w")
                    canvas.create_text(0, 44, text=bot_l, font=_get_font(9), fill="#475569", anchor="w")
                    canvas.create_text(rw_c, 22, text=val_r, font=_get_font(10.5, "bold"), fill="#065F46", anchor="e")
                    canvas.create_text(rw_c, 44, text=bot_r, font=_get_font(9), fill="#475569", anchor="e")
                    canvas.create_line(0, 67, rw_c, 67, fill="#E2E8F0")

                def _open_recibo_item(_e=None, item=item_data):
                    from components.notas_cupom import build_nota_recebimento, show_nota_preview_modal
                    saldo_rest_it = item.get("saldo_pedido_apos")
                    if saldo_rest_it is None:
                        saldo_rest_it = saldo_dev
                    tipo_n, dados_n = build_nota_recebimento(
                        cliente_nome=nome_cli,
                        pagamentos=[(str(item.get("forma") or "Dinheiro"), float(item.get("valor") or 0.0))],
                        total_recebido=float(item.get("valor") or 0.0),
                        saldo_restante=float(saldo_rest_it or 0.0),
                        recibo_num=item.get("pedido_numero") or item.get("id") or 1,
                        data_hora=str(item.get("data_hora") or item.get("data_fmt") or ""),
                    )
                    show_nota_preview_modal(drawer, tipo_n, dados_n, app=self._app)

                _draw_row()
                rc.bind("<Configure>", _draw_row)
                rc.bind("<Button-1>", _open_recibo_item)
                rc.bind("<MouseWheel>", _on_mw)

            list_inner.after_idle(_sync_scroll)

        def _set_period_filter(dt_ini: datetime.date | None, dt_fim: datetime.date | None):
            state["dt_ini"] = dt_ini
            state["dt_fim"] = dt_fim
            _sync_period_btn()
            _render_list()

        drawer._close_fn = _close_drawer
        drawer._btn_print = btn_print
        drawer._print_fn = _imprimir_extrato
        drawer._pill_btns = pill_btns
        drawer._btn_periodo = btn_periodo
        drawer._toggle_period_fn = _toggle_period_popover
        drawer._set_period_fn = _set_period_filter
        drawer._get_filtered_fn = lambda: list(state["filtered"])
        drawer._state = state

        _render_list()

    def _open_orcamento_acoes(self, pedido: dict):
        """Abre popup de ações do Orçamento (Editar, Registrar como Venda, Detalhes, Cancelar)."""
        self.close_active_popups()
        self._admin.close_active_popups()
        from pages.ultimas_vendas import AcoesOrcamentoPopup
        from data.vendas_db import cancelar_orcamento

        orc_rec = {
            "codigo": str(pedido.get("codigo") or ""),
            "numero": pedido.get("numero"),
            "data_hora": str(pedido.get("data_hora") or ""),
            "cliente": str(pedido.get("cliente") or self._cliente_row.get("nome") or "CONSUMIDOR FINAL - PADRÃO"),
            "cliente_id": pedido.get("cliente_id") if pedido.get("cliente_id") is not None else self._cliente_row.get("id"),
            "cpf_nota": str(pedido.get("cpf_nota") or ""),
            "valor": float(pedido.get("valor_pedido") or 0.0),
            "vendedor": str(pedido.get("vendedor") or "Admin"),
            "itens": list(pedido.get("itens") or []),
            "pagamentos": list(pedido.get("pagamentos_venda") or []),
            "orcamento": True,
            "status": "Orçamento",
        }

        def _on_act(action: str, orc_data: dict):
            self._orc_acoes_popup = None
            num_orc = orc_data.get("numero", "—")
            if action in ("editar_orcamento", "registrar_venda_orcamento"):
                if self._app and hasattr(self._app, "_get_page"):
                    balcao = self._app._get_page("balcao")
                    self._app.navigate("balcao")
                    if hasattr(balcao, "load_orcamento"):
                        balcao.load_orcamento(
                            orc_data,
                            open_pagamento=(action == "registrar_venda_orcamento"),
                        )
                    if action == "editar_orcamento" and hasattr(self._app, "show_toast"):
                        self._app.show_toast(
                            f"Orçamento Nº {num_orc} carregado no Balcão para edição."
                        )
            elif action == "detalhes":
                self.open_pedido_detalhes_modal(pedido)
            elif action == "cancelar":
                if cancelar_orcamento(str(orc_data.get("codigo") or "")):
                    self.refresh_data()
                    if self._app and hasattr(self._app, "show_toast"):
                        self._app.show_toast("Orçamento cancelado com sucesso!")

        self._orc_acoes_popup = AcoesOrcamentoPopup(self, orc_rec, on_action=_on_act)
        return self._orc_acoes_popup

    def open_pedido_detalhes_modal(self, pedido: dict):
        """Exibe popup nítido (ClearType nativo) com resumo, pagamento e itens do pedido."""
        self.close_active_popups()
        self._admin.close_active_popups()
        from components.pedido_detalhes_modal import show_pedido_detalhes_modal
        return show_pedido_detalhes_modal(
            overlay_host=self._admin,
            pedido=pedido,
            cliente_nome=self._cliente_row.get("nome") or "Cliente",
            app=self._app,
            on_close_fn=self._admin.close_active_popups,
        )
