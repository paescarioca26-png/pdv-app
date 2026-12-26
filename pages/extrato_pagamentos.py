"""
PDV - Ponto de Venda
Tela: Extrato Geral de Pagamentos (Consolidado de PIX, Dinheiro, Cartão e Combinados)
Visual limpo com cards KPI flutuantes, badges 4x BOX e texto ClearType nativo.
"""

import calendar
import csv
import datetime
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog
from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from data.clientes_credito_db import get_extrato_geral_pagamentos
from pages.area_admin import (
    _C,
    _CrispText,
    _FloatingCard,
    _PillButton,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _make_caret_icon,
    _make_popover_box_img,
    _make_search_icon,
)
from pages.resumo_clientes import (
    _format_brl,
    _make_calendar_icon,
    _make_funnel_icon,
)
from pages.historico_cliente import _parse_date_br
from pages.cadastro_produtos import _LayeredPopupShadow, _clip_popup_rounded, _set_win32_owner


_EMERALD_ACCENT = "#14532D"
_EMERALD_HOVER = "#166534"
_EMERALD_VAL = "#047857"


def _make_printer_outline_icon(size=(15, 15), color=(30, 41, 59, 255), master=None):
    """Ícone de impressora vetorial 8x para cabeçalho 'Imprimir Extrato'."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(round(1.3 * scale)))
    d.rectangle([w * 0.28, h * 0.12, w * 0.72, h * 0.36], outline=color, width=lw)
    d.rounded_rectangle(
        [w * 0.12, h * 0.34, w * 0.88, h * 0.70],
        radius=int(1.6 * scale),
        fill=(255, 255, 255, 0),
        outline=color,
        width=lw,
    )
    d.rectangle([w * 0.28, h * 0.56, w * 0.72, h * 0.88], fill=(255, 255, 255, 255), outline=color, width=lw)
    d.line([(w * 0.36, h * 0.68), (w * 0.64, h * 0.68)], fill=color, width=max(2, int(round(1.05 * scale))))
    d.line([(w * 0.36, h * 0.78), (w * 0.58, h * 0.78)], fill=color, width=max(2, int(round(1.05 * scale))))
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


class ExtratoPagamentosView(tk.Frame):
    """Subtela 'Extrato Geral de Pagamentos' dentro da Área Administrativa."""

    def __init__(self, parent, admin_page, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._rows_all: list[dict] = []
        self._filtered: list[dict] = []
        self._kpis: dict = {}

        self._search_term = ""
        self._quick_filter = "Todos"  # Todos | PIX | Dinheiro | Cartão | Combinado
        self._filter_dt_ini: datetime.date | None = None
        self._filter_dt_fim: datetime.date | None = None
        self._page_idx = 0
        self._per_page = 7

        self._period_pop = None
        self._cal_dropdown = None
        self._hover_row = None
        self._box_cache = {}
        self._tbl_hits = []
        self._pag_hits = []
        self._pag_refs = []
        self._last_tbl_size = (0, 0)

        self._ico_search = _make_search_icon((15, 15), master=self)
        self._ico_funnel = _make_funnel_icon((15, 15), color=_hex_to_rgba("#1E293B"), master=self)
        self._ico_funnel_act = _make_funnel_icon((15, 15), color=_hex_to_rgba(_EMERALD_ACCENT), master=self)
        self._ico_cal = _make_calendar_icon((14, 14), color=(100, 116, 139, 255), master=self)
        self._ico_caret_l = _make_caret_icon("left", (6, 10), color=(51, 65, 85, 255), master=self)
        self._ico_caret_r = _make_caret_icon("right", (6, 10), color=(51, 65, 85, 255), master=self)

        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        wrap = tk.Frame(self, bg=self._screen_bg)
        wrap.pack(fill="both", expand=True, padx=10, pady=(6, 8))

        # 1. Linha de 4 Cards KPI Flutuantes
        self._kpi_row = tk.Frame(wrap, bg=self._screen_bg)
        self._kpi_row.pack(side="top", fill="x", pady=(0, 6))
        self._kpi_row.columnconfigure((0, 1, 2, 3), weight=1, uniform="ext_kpi")

        self._kpi_cards = []
        kpi_defs = (
            ("Total Recebido (Geral)", _EMERALD_VAL, "0 lançamentos exibidos"),
            ("Recebido via PIX", "#0B1B33", "Inclui parcelas PIX em pagamentos\ncombinados"),
            ("Recebido em Dinheiro", "#0B1B33", "Inclui parcelas em dinheiro em\npagamentos combinados"),
            ("Recebido em Cartão", "#0B1B33", "Débito e crédito registrados"),
        )
        for col, (title, val_fg, sub_txt) in enumerate(kpi_defs):
            card = _FloatingCard(
                self._kpi_row,
                pad_x=8,
                pad_top=8,
                pad_bot=10,
                radius=13,
                alpha=20,
                screen_bg=self._screen_bg,
            )
            card.configure(height=144)
            card.grid(row=0, column=col, sticky="ew")
            body = card.body

            inner = tk.Frame(body, bg="#FFFFFF")
            inner.pack(fill="both", expand=True, padx=15, pady=(9, 6))

            _CrispText(inner, text=title, font=_get_font(9.5, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w")
            lbl_val = _CrispText(inner, text="R$ 0,00", font=_get_font(20, "bold"), fg=val_fg, bg="#FFFFFF")
            lbl_val.pack(anchor="w", pady=(3, 2))
            lbl_sub = _CrispText(inner, text=sub_txt, font=_get_font(8.8), fg="#64748B", bg="#FFFFFF")
            lbl_sub.pack(anchor="w")
            self._kpi_cards.append((lbl_val, lbl_sub))

        # 2. Card Principal da Tabela Flutuante
        table_shell = _FloatingCard(
            wrap,
            pad_x=8,
            pad_top=6,
            pad_bot=14,
            radius=13,
            alpha=22,
            screen_bg=self._screen_bg,
        )
        table_shell.pack(side="top", fill="both", expand=True)
        self._tcard = table_shell.body
        self._tcard.bind("<Configure>", self._on_tcard_configure, add="+")

        # Toolbar: Busca + Pílulas rápidas + Período
        toolbar = tk.Frame(self._tcard, bg="#FFFFFF")
        toolbar.pack(side="top", fill="x", padx=16, pady=(12, 12))
        self._toolbar = toolbar

        self._btn_periodo = _PillButton(
            toolbar,
            text="Período",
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
            command=self._toggle_period_popover,
        )
        self._btn_periodo.pack(side="right", padx=(10, 0))

        search_cv = tk.Canvas(toolbar, width=285, height=38, bg="#FFFFFF", bd=0, highlightthickness=0)
        search_cv.pack(side="left", padx=(0, 12))
        search_bg_ref = [None]

        def _redraw_sbg(e=None):
            sw = max(200, int(e.width if e else (search_cv.winfo_width() or 285)))
            search_cv.delete("bg")
            img = _make_box_img(sw, 38, 9, (255, 255, 255, 255), (184, 196, 212, 255), border_px=1.2, master=search_cv)
            search_bg_ref[0] = img
            search_cv.create_image(0, 0, image=img, anchor="nw", tags=("bg",))
            search_cv.tag_lower("bg")

        search_cv.bind("<Configure>", _redraw_sbg)
        search_cv.create_image(12, 19, image=self._ico_search, anchor="w")

        PH = "Buscar por cliente, pedido ou código..."
        sv = tk.StringVar(value=PH)
        ent = tk.Entry(
            search_cv,
            textvariable=sv,
            font=_get_font(9.5),
            fg="#64748B",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_EMERALD_ACCENT,
        )
        ent.place(x=34, y=7, relwidth=1.0, width=-42, height=24)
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

        pills_wrap = tk.Frame(toolbar, bg="#FFFFFF")
        pills_wrap.pack(side="left", fill="x", expand=True)
        self._pill_btns = {}
        for pname in ("Todos", "PIX", "Dinheiro", "Cartão", "Combinado"):
            act0 = (pname == self._quick_filter)
            b = _PillButton(
                pills_wrap,
                text=pname,
                font=_get_font(10, "semibold"),
                fg="#FFFFFF" if act0 else "#1E293B",
                bg_hex=_EMERALD_ACCENT if act0 else "#FFFFFF",
                hover_hex=_EMERALD_HOVER if act0 else _C["hover"],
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
        self._tbl_cv.bind("<Button-1>", lambda _: self.close_active_popups())
        self._tbl_cv.bind("<MouseWheel>", self._on_mousewheel)

        # Rodapé: contagem + paginação + soma exibida
        tk.Frame(self._tcard, bg="#E2E8F0", height=1).pack(side="top", fill="x")
        footer = tk.Frame(self._tcard, bg="#FFFFFF", height=48)
        footer.pack(side="top", fill="x", padx=18)
        footer.pack_propagate(False)

        self._lbl_pag_info = _CrispText(footer, text="", font=_get_font(9.5), fg="#475569", bg="#FFFFFF")
        self._lbl_pag_info.pack(side="left", pady=12)

        self._lbl_soma = _CrispText(footer, text="Soma exibida: R$ 0,00", font=_get_font(9.5, "semibold"), fg="#1E293B", bg="#FFFFFF")
        self._lbl_soma.pack(side="right", pady=12)

        self._pag_cv = tk.Canvas(footer, width=280, height=34, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._pag_cv.pack(side="right", padx=(0, 14), pady=7)
        self._pag_cv.bind("<Button-1>", self._on_pag_click)
        self._pag_cv.bind("<Motion>", self._on_pag_motion)
        self._pag_cv.bind("<Leave>", lambda _: self._pag_cv.configure(cursor=""))

    # ── Dados & Filtragem ────────────────────────────────────────────────────

    def refresh_data(self):
        self._rows_all, self._kpis = get_extrato_geral_pagamentos()
        self._apply_filters_and_draw()

    def _set_quick_filter(self, name: str):
        self.close_active_popups()
        self._quick_filter = name
        self._page_idx = 0
        for pname, btn in self._pill_btns.items():
            act = (pname == name)
            btn.set_style(
                fg="#FFFFFF" if act else "#1E293B",
                bg_hex=_EMERALD_ACCENT if act else "#FFFFFF",
                hover_hex=_EMERALD_HOVER if act else _C["hover"],
                border_hex=None if act else "#B8C4D4",
            )
        self._apply_filters_and_draw()

    def _apply_filters_and_draw(self):
        res = []
        term = self._search_term
        qf = self._quick_filter
        dt_ini = self._filter_dt_ini
        dt_fim = self._filter_dt_fim

        for r in self._rows_all:
            if qf == "PIX" and "pix" not in r["buckets"]:
                continue
            if qf == "Dinheiro" and "dinheiro" not in r["buckets"]:
                continue
            if qf == "Cartão" and "cartao" not in r["buckets"]:
                continue
            if qf == "Combinado" and not r["is_combinado"]:
                continue

            if dt_ini is not None or dt_fim is not None:
                rdt = r.get("_dt")
                if not rdt or rdt == datetime.datetime.min:
                    continue
                rd = rdt.date()
                if dt_ini is not None and rd < dt_ini:
                    continue
                if dt_fim is not None and rd > dt_fim:
                    continue

            if term:
                hay = f"{r['cliente_nome']} {r['id_codigo']} {r['referencia']} {r['forma_label']} {r['tipo']} {r['data_hora']}".lower()
                if term not in hay:
                    continue
            res.append(r)

        self._filtered = res

        # Atualiza KPIs conforme o conjunto filtrado exibido
        sum_geral = round(sum(r["valor"] for r in res), 2)
        sum_pix = round(sum(r["valor_pix"] for r in res), 2)
        sum_din = round(sum(r["valor_dinheiro"] for r in res), 2)
        sum_car = round(sum(r["valor_cartao"] for r in res), 2)
        n = len(res)

        k0, k1, k2, k3 = self._kpi_cards
        k0[0].set_style(text=_format_brl(sum_geral))
        k0[1].set_style(text="1 lançamento exibido" if n == 1 else f"{n} lançamentos exibidos")
        k1[0].set_style(text=_format_brl(sum_pix))
        k2[0].set_style(text=_format_brl(sum_din))
        k3[0].set_style(text=_format_brl(sum_car))
        self._lbl_soma.set_style(text=f"Soma exibida: {_format_brl(sum_geral)}")

        self._sync_period_btn()
        self._draw_table()
        self._draw_pagination()

    def _sync_period_btn(self):
        act = (self._period_pop is not None) or (self._filter_dt_ini is not None) or (self._filter_dt_fim is not None)
        self._btn_periodo.set_style(
            fg=_EMERALD_ACCENT if act else "#1E293B",
            bg_hex="#ECFDF5" if act else "#FFFFFF",
            hover_hex="#D1FAE5" if act else _C["hover"],
            border_hex=_EMERALD_ACCENT if act else "#B8C4D4",
            icon=self._ico_funnel_act if act else self._ico_funnel,
        )

    # ── Renderização da Tabela & Paginação ───────────────────────────────────

    def _on_tbl_configure(self, event):
        sz = (event.width, event.height)
        if sz == self._last_tbl_size or event.width < 200 or event.height < 80:
            return
        self._last_tbl_size = sz
        avail = max(240, event.height - 46)
        new_pp = max(5, min(14, avail // 58))
        if new_pp != self._per_page:
            self._per_page = new_pp
            self._page_idx = 0
        self._draw_table()
        self._draw_pagination()

    def _on_mousewheel(self, event):
        total_pages = max(1, (len(self._filtered) + self._per_page - 1) // self._per_page)
        if total_pages <= 1:
            return
        step = -1 if event.delta > 0 else 1
        nxt = max(0, min(total_pages - 1, self._page_idx + step))
        if nxt != self._page_idx:
            self._page_idx = nxt
            self._hover_row = None
            self._draw_table()
            self._draw_pagination()

    def _on_tbl_motion(self, event):
        x, y = event.x, event.y
        new_row = None
        for x1, y1, x2, y2, kind, payload in self._tbl_hits:
            if kind == "row" and x1 <= x <= x2 and y1 <= y <= y2:
                new_row = payload
                break
        if new_row != self._hover_row:
            self._hover_row = new_row
            self._draw_table()

    def _on_tbl_leave(self, _=None):
        if self._hover_row is not None:
            self._hover_row = None
            self._draw_table()

    def _get_box(self, key, w, h, radius, bg_hex, border_hex=None, border_px=1.0):
        if key not in self._box_cache:
            self._box_cache[key] = _make_box_img(
                w, h, radius,
                _hex_to_rgba(bg_hex),
                _hex_to_rgba(border_hex) if border_hex else None,
                border_px=border_px,
                master=self._tbl_cv,
            )
        return self._box_cache[key]

    @staticmethod
    def _forma_badge_colors(row: dict) -> tuple[str, str]:
        if row["is_combinado"]:
            return ("#DBEAFE", "#1D4ED8")
        b = next(iter(row["buckets"]), "outros")
        if b == "cartao":
            return ("#E0F2FE", "#0369A1")
        if b in ("pix", "dinheiro"):
            return ("#DCFCE7", "#047857")
        return ("#F1F5F9", "#334155")

    def _draw_table(self):
        cv = self._tbl_cv
        cv.delete("all")
        self._tbl_hits = []

        cw = int(cv.winfo_width() or 1100)
        if cw < 200:
            cw = 1100

        x_dt = 20
        x_cli = int(cw * 0.175)
        x_ref = int(cw * 0.365)
        x_frm = int(cw * 0.495)
        x_tip = int(cw * 0.745)
        x_val = cw - 20

        hdr_h = 42
        f_hdr = _get_font(9.5, "semibold")
        cv.create_text(x_dt, hdr_h // 2, text="Data / Hora", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_cli, hdr_h // 2, text="Cliente", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_ref, hdr_h // 2, text="Referência", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_frm, hdr_h // 2, text="Forma de Pagamento", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_tip, hdr_h // 2, text="Tipo", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_val, hdr_h // 2, text="Valor Recebido", font=f_hdr, fill="#64748B", anchor="e")
        cv.create_line(12, hdr_h, cw - 12, hdr_h, fill="#E2E8F0", width=1)

        start_i = self._page_idx * self._per_page
        page_rows = self._filtered[start_i:start_i + self._per_page]
        if not page_rows:
            cv.create_text(
                cw // 2, hdr_h + 84,
                text="Nenhum pagamento encontrado para os filtros aplicados.",
                font=_get_font(10.5), fill="#64748B", anchor="center",
            )
            return

        f_dt = _get_font(9.5)
        f_cli = _get_font(10, "semibold")
        f_sub = _get_font(8.5)
        f_badge = _get_font(9, "semibold")
        f_val = _get_font(10, "semibold")
        f_badge_m = tkfont.Font(font=f_badge, root=cv)
        row_h = 58

        for local_i, r in enumerate(page_rows):
            y1 = hdr_h + 1 + local_i * row_h
            y2 = y1 + row_h
            cy = (y1 + y2) // 2

            if self._hover_row == local_i:
                cv.create_rectangle(6, y1 + 1, cw - 6, y2 - 1, fill="#F8FAFC", outline="")

            cv.create_text(x_dt, cy, text=r["data_hora"], font=f_dt, fill="#334155", anchor="w")

            # Cliente + código PG-10XX
            cli_s = str(r["cliente_nome"] or "Cliente")
            cv.create_text(x_cli, cy - 9, text=cli_s, font=f_cli, fill="#0B1B33", anchor="w")
            cv.create_text(x_cli, cy + 9, text=r["id_codigo"], font=f_sub, fill="#64748B", anchor="w")

            cv.create_text(x_ref, cy, text=r["referencia"], font=f_dt, fill="#334155", anchor="w")

            # Forma de Pagamento badge (+ detalhamento combinado quando houver)
            b_bg, b_fg = self._forma_badge_colors(r)
            flbl = r["forma_label"]
            bw = max(48, f_badge_m.measure(flbl) + 18)
            bh = 22
            if r["is_combinado"] and r["detalhes_txt"]:
                by_c = cy - 9
                b_img = self._get_box(("f_bg", flbl, bw, bh, b_bg), bw, bh, 6, b_bg)
                cv.create_image(x_frm, by_c, image=b_img, anchor="w")
                cv.create_text(x_frm + bw / 2.0, by_c - 1.0, text=flbl, font=f_badge, fill=b_fg, anchor="center")
                cv.create_text(x_frm, cy + 10, text=r["detalhes_txt"], font=f_sub, fill="#475569", anchor="w")
            else:
                b_img = self._get_box(("f_bg", flbl, bw, bh, b_bg), bw, bh, 6, b_bg)
                cv.create_image(x_frm, cy, image=b_img, anchor="w")
                cv.create_text(x_frm + bw / 2.0, cy - 1.0, text=flbl, font=f_badge, fill=b_fg, anchor="center")

            cv.create_text(x_tip, cy, text=r["tipo"], font=f_dt, fill="#334155", anchor="w")
            cv.create_text(x_val, cy, text=f"+ {_format_brl(r['valor'])}", font=f_val, fill=_EMERALD_VAL, anchor="e")

            self._tbl_hits.append((6, y1, cw - 6, y2, "row", local_i))
            if local_i < len(page_rows) - 1:
                cv.create_line(12, y2, cw - 12, y2, fill="#EEF2F6", width=1)

    def _draw_pagination(self):
        total = len(self._filtered)
        total_pages = max(1, (total + self._per_page - 1) // self._per_page)
        if self._page_idx >= total_pages:
            self._page_idx = total_pages - 1

        if total == 0:
            self._lbl_pag_info.set_style(text="Exibindo 0 lançamentos")
        else:
            s_n = self._page_idx * self._per_page + 1
            e_n = min(total, s_n + self._per_page - 1)
            self._lbl_pag_info.set_style(text=f"Exibindo {s_n}-{e_n} de {total} lançamentos")

        pc = self._pag_cv
        pc.delete("all")
        self._pag_hits = []
        self._pag_refs = []
        if total_pages <= 1:
            return

        cur = self._page_idx
        if total_pages > 5:
            shown = sorted({0, total_pages - 1, max(0, cur - 1), cur, min(total_pages - 1, cur + 1)})
            tokens = []
            prev_p = -1
            for p in shown:
                if p - prev_p > 1:
                    tokens.append("...")
                tokens.append(p)
                prev_p = p
        else:
            tokens = list(range(total_pages))

        items = [("prev", "Anterior")] + [("page", t) if isinstance(t, int) else ("dots", "...") for t in tokens] + [("next", "Próximo")]
        f_pag = _get_font(9.5, "semibold")
        meas = tkfont.Font(font=f_pag, root=pc).measure
        widths = []
        for kind, val in items:
            if kind == "page":
                widths.append(30)
            elif kind == "dots":
                widths.append(18)
            else:
                widths.append(max(62, meas(str(val)) + 16))
        tot_w = sum(widths) + 4 * (len(widths) - 1)
        x = max(2, 278 - tot_w)
        cy = 17
        for (kind, val), iw in zip(items, widths):
            if kind == "page":
                act = (val == self._page_idx)
                bg = _EMERALD_ACCENT if act else "#FFFFFF"
                fg = "#FFFFFF" if act else "#1E293B"
                img = _make_box_img(iw, 28, 7, _hex_to_rgba(bg), None if act else (203, 213, 225, 255), 1.0, master=pc)
                self._pag_refs.append(img)
                pc.create_image(x, cy, image=img, anchor="w")
                pc.create_text(x + iw / 2.0, cy - 1.0, text=str(val + 1), font=f_pag, fill=fg, anchor="center")
                self._pag_hits.append((x, 2, x + iw, 32, ("page", val)))
            elif kind == "dots":
                pc.create_text(x + iw / 2.0, cy - 1.0, text="...", font=f_pag, fill="#475569", anchor="center")
            else:
                dis = (kind == "prev" and self._page_idx <= 0) or (kind == "next" and self._page_idx >= total_pages - 1)
                pc.create_text(x + iw / 2.0, cy - 1.0, text=str(val), font=f_pag, fill="#94A3B8" if dis else "#1E293B", anchor="center")
                if not dis:
                    self._pag_hits.append((x, 2, x + iw, 32, (kind, None)))
            x += iw + 4

    def _on_pag_motion(self, event):
        hit = any(x1 <= event.x <= x2 and y1 <= event.y <= y2 for x1, y1, x2, y2, _ in self._pag_hits)
        self._pag_cv.configure(cursor="hand2" if hit else "")

    def _on_pag_click(self, event):
        for x1, y1, x2, y2, (kind, val) in self._pag_hits:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                total_pages = max(1, (len(self._filtered) + self._per_page - 1) // self._per_page)
                if kind == "prev" and self._page_idx > 0:
                    self._page_idx -= 1
                elif kind == "next" and self._page_idx < total_pages - 1:
                    self._page_idx += 1
                elif kind == "page":
                    self._page_idx = val
                self._hover_row = None
                self._draw_table()
                self._draw_pagination()
                return

    # ── Popover Período ──────────────────────────────────────────────────────

    def _on_tcard_configure(self, _event=None):
        if self._cal_dropdown is not None or self._period_pop is not None:
            self.after_idle(self._reposition_active_popups)

    def _reposition_active_popups(self):
        pop = getattr(self, "_period_pop", None)
        if pop is not None and callable(getattr(pop, "_reposition_fn", None)):
            try:
                if pop.winfo_exists():
                    pop._reposition_fn()
            except Exception:
                pass
        dd = getattr(self, "_cal_dropdown", None)
        if dd is not None and callable(getattr(dd, "_reposition_fn", None)):
            try:
                if dd.winfo_exists():
                    dd._reposition_fn()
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
        closed = False
        if self._cal_dropdown is not None:
            self._close_cal_dropdown()
            closed = True
        pop = getattr(self, "_period_pop", None)
        if pop is not None:
            bind_id = getattr(pop, "_outside_bind_id", None)
            top_win = getattr(pop, "_top_win", None)
            if bind_id and top_win is not None:
                try:
                    if top_win.winfo_exists():
                        top_win.unbind("<Button-1>", bind_id)
                except Exception:
                    pass
            try:
                pop.destroy()
            except Exception:
                pass
            self._period_pop = None
            self._sync_period_btn()
            closed = True
        return closed

    def _build_date_input(self, parent, title: str, initial_dt: datetime.date | None, width: int = 128):
        cv_h = 44
        cv = tk.Canvas(parent, width=width + 2, height=cv_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        state = {"focus": False, "bg": None}
        sv = tk.StringVar(value=initial_dt.strftime("%d/%m/%Y") if initial_dt else "dd/mm/aaaa")
        is_ph = [initial_dt is None]

        def _redraw():
            cv.delete("bg")
            col_b = _hex_to_rgba(_EMERALD_ACCENT) if state["focus"] else (184, 196, 212, 255)
            img = _make_box_img(width, 36, 8, (255, 255, 255, 255), col_b, border_px=1.3 if state["focus"] else 1.2, master=cv)
            state["bg"] = img
            cv.create_image(1, 6, image=img, anchor="nw", tags=("bg",))
            lbl_w = tkfont.Font(font=_get_font(8.5, "semibold"), root=cv).measure(title) + 6
            cv.create_rectangle(10, 0, 10 + lbl_w, 12, fill="#FFFFFF", outline="", tags=("bg",))
            cv.create_text(13, 6, text=title, font=_get_font(8.5, "semibold"), fill=_EMERALD_ACCENT if state["focus"] else "#475569", anchor="w", tags=("bg",))
            cv.create_image(width - 13, 24, image=self._ico_cal, anchor="center", tags=("bg",))
            cv.tag_lower("bg")

        _redraw()

        ent = tk.Entry(
            cv, textvariable=sv, font=_get_font(9.5),
            fg="#64748B" if is_ph[0] else "#0B1B33", bg="#FFFFFF", bd=0, highlightthickness=0,
            insertbackground=_EMERALD_ACCENT,
        )
        ent.place(x=11, y=13, width=width - 36, height=22)

        def _get_parsed() -> datetime.date | None:
            return None if is_ph[0] else _parse_date_br(sv.get())

        def _set_date(d_obj: datetime.date):
            is_ph[0] = False
            sv.set(d_obj.strftime("%d/%m/%Y"))
            ent.configure(fg="#0B1B33")

        def _open_cal():
            if self._cal_dropdown is not None:
                cur_t = getattr(self._cal_dropdown, "_owner_key", None)
                self._close_cal_dropdown()
                if cur_t == title:
                    return
            pop_parent = getattr(self, "_period_pop", None)
            owner_win = pop_parent if (pop_parent is not None and pop_parent.winfo_exists()) else self.winfo_toplevel()
            cw_cal, ch_cal = 236, 224
            c_win = tk.Toplevel(owner_win)
            c_win.withdraw()
            c_win.overrideredirect(True)
            c_win.configure(bg="#FFFFFF")
            _set_win32_owner(c_win, owner_win)
            sh_cal = _LayeredPopupShadow(c_win, owner_win)
            c_win._layered_shadow = sh_cal
            c_win._owner_key = title
            self._cal_dropdown = c_win

            c_shell = tk.Canvas(c_win, width=cw_cal, height=ch_cal, bg="#FFFFFF", bd=0, highlightthickness=0)
            c_shell.pack(fill="both", expand=True)
            c_bg = _make_box_img(
                cw_cal, ch_cal, radius=11, fill_rgba=(255, 255, 255, 255),
                border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.2, master=c_win,
            )
            c_shell._bg_ref = c_bg
            c_shell.create_image(0, 0, image=c_bg, anchor="nw")
            ox, oy = 0, 0
            base = _get_parsed() or datetime.date.today()
            cal_state = {"y": base.year, "m": base.month}
            c_shell._dyn_refs = []
            _meses = ("Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez")

            def _render_cal():
                c_shell.delete("cal_dyn")
                c_shell._dyn_refs.clear()
                iw = cw_cal - 20
                c_shell.create_text(
                    ox + cw_cal / 2, oy + 16,
                    text=f"{_meses[cal_state['m'] - 1]} {cal_state['y']}",
                    font=_get_font(10, "semibold"), fill="#0B1B33", tags=("cal_dyn",),
                )
                c_shell.create_image(ox + 18, oy + 16, image=self._ico_caret_l, anchor="center", tags=("cal_dyn",))
                hit_p = c_shell.create_rectangle(ox + 6, oy + 4, ox + 30, oy + 28, fill="", outline="", tags=("cal_dyn",))
                c_shell.create_image(ox + cw_cal - 18, oy + 16, image=self._ico_caret_r, anchor="center", tags=("cal_dyn",))
                hit_n = c_shell.create_rectangle(ox + cw_cal - 30, oy + 4, ox + cw_cal - 6, oy + 28, fill="", outline="", tags=("cal_dyn",))

                def _shift_m(delta: int):
                    nm = cal_state["m"] + delta
                    ny = cal_state["y"]
                    if nm < 1:
                        nm, ny = 12, ny - 1
                    elif nm > 12:
                        nm, ny = 1, ny + 1
                    cal_state["y"], cal_state["m"] = ny, nm
                    _render_cal()

                c_shell.tag_bind(hit_p, "<Button-1>", lambda _e: _shift_m(-1))
                c_shell.tag_bind(hit_n, "<Button-1>", lambda _e: _shift_m(1))
                for h_w in (hit_p, hit_n):
                    c_shell.tag_bind(h_w, "<Enter>", lambda _e: c_shell.configure(cursor="hand2"))
                    c_shell.tag_bind(h_w, "<Leave>", lambda _e: c_shell.configure(cursor=""))

                col_w = iw / 7.0
                for idx_d, wd_lbl in enumerate(("D", "S", "T", "Q", "Q", "S", "S")):
                    c_shell.create_text(
                        ox + 10 + idx_d * col_w + col_w / 2, oy + 38,
                        text=wd_lbl, font=_get_font(8.5, "semibold"), fill="#64748B", tags=("cal_dyn",),
                    )
                picked = _get_parsed()
                today = datetime.date.today()
                weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(cal_state["y"], cal_state["m"])
                for r_idx, wk in enumerate(weeks[:6]):
                    yc = oy + 60 + r_idx * 25
                    for c_idx, d_obj in enumerate(wk):
                        xc = ox + 10 + c_idx * col_w + col_w / 2
                        in_m = (d_obj.month == cal_state["m"])
                        is_sel = (picked == d_obj)
                        is_td = (today == d_obj)
                        if is_sel:
                            pill = _make_box_img(24, 20, 6, _hex_to_rgba(_EMERALD_ACCENT), master=c_shell)
                            c_shell._dyn_refs.append(pill)
                            c_shell.create_image(xc, yc, image=pill, anchor="center", tags=("cal_dyn",))
                            fg_d, fn_d = "#FFFFFF", _get_font(8.5, "bold")
                        elif is_td:
                            pill = _make_box_img(24, 20, 6, _hex_to_rgba("#DCFCE7"), master=c_shell)
                            c_shell._dyn_refs.append(pill)
                            c_shell.create_image(xc, yc, image=pill, anchor="center", tags=("cal_dyn",))
                            fg_d, fn_d = _EMERALD_ACCENT, _get_font(8.5, "semibold")
                        else:
                            fg_d, fn_d = ("#1E293B" if in_m else "#CBD5E1"), _get_font(8.5)
                        c_shell.create_text(xc, yc, text=str(d_obj.day), font=fn_d, fill=fg_d, tags=("cal_dyn",))
                        hit = c_shell.create_rectangle(
                            ox + 10 + c_idx * col_w + 1, yc - 10, ox + 10 + (c_idx + 1) * col_w - 1, yc + 10,
                            fill="", outline="", tags=("cal_dyn",),
                        )
                        c_shell.tag_bind(hit, "<Button-1>", lambda _e, dv=d_obj: (_set_date(dv), self._close_cal_dropdown()))
                        c_shell.tag_bind(hit, "<Enter>", lambda _e: c_shell.configure(cursor="hand2"))
                        c_shell.tag_bind(hit, "<Leave>", lambda _e: c_shell.configure(cursor=""))

            _render_cal()

            def _place_cal():
                if not c_win.winfo_exists() or not cv.winfo_exists():
                    return
                cv.update_idletasks()
                scr_w = self.winfo_screenwidth()
                scr_h = self.winfo_screenheight()
                px_c = min(max(8, cv.winfo_rootx()), max(8, scr_w - cw_cal - 12))
                py_c = cv.winfo_rooty() + 44
                if py_c + ch_cal > scr_h - 12:
                    alt_y = cv.winfo_rooty() - ch_cal - 4
                    if alt_y >= 8:
                        py_c = alt_y
                c_win.geometry(f"{cw_cal}x{ch_cal}+{px_c}+{py_c}")
                c_win.update_idletasks()
                if not c_win.winfo_ismapped():
                    _set_win32_owner(c_win, owner_win)
                    _clip_popup_rounded(c_win, cw_cal, ch_cal, radius=11)
                    sh_cal.update(px_c, py_c, cw_cal, ch_cal, radius=11)
                    c_win.deiconify()
                else:
                    _clip_popup_rounded(c_win, cw_cal, ch_cal, radius=11)
                    sh_cal.update(px_c, py_c, cw_cal, ch_cal, radius=11)
                try:
                    c_win.lift(sh_cal._sh_win if sh_cal._sh_win is not None else owner_win)
                except Exception:
                    pass

            c_win._reposition_fn = _place_cal
            c_win.bind("<Escape>", lambda _e: self._close_cal_dropdown())
            _place_cal()

        def _fin(_=None):
            state["focus"] = True
            if is_ph[0]:
                is_ph[0] = False
                ent.configure(fg="#0B1B33")
                sv.set("")
            _redraw()

        def _fout(_=None):
            state["focus"] = False
            if not sv.get().strip():
                is_ph[0] = True
                ent.configure(fg="#64748B")
                sv.set("dd/mm/aaaa")
            _redraw()

        def _on_cv_click(event):
            if event.x >= width - 25:
                _open_cal()
            else:
                self._close_cal_dropdown()
                ent.focus_set()

        cv.bind("<Button-1>", _on_cv_click)
        cv.bind("<Motion>", lambda e: cv.configure(cursor="hand2" if e.x >= width - 25 else "xterm"))
        cv.bind("<Leave>", lambda _e: cv.configure(cursor=""))
        ent.bind("<FocusIn>", _fin)
        ent.bind("<FocusOut>", _fout)

        def _reset():
            is_ph[0] = True
            state["focus"] = False
            sv.set("dd/mm/aaaa")
            ent.configure(fg="#64748B")
            _redraw()

        return cv, _get_parsed, _reset

    def _toggle_period_popover(self):
        if self._period_pop is not None:
            self.close_active_popups()
            return

        top_win = self.winfo_toplevel()
        top_win.update_idletasks()
        self._tcard.update_idletasks()
        pw = 340
        ph = 152

        pop = tk.Toplevel(top_win)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.configure(bg="#FFFFFF")
        _set_win32_owner(pop, top_win)
        sh_mgr = _LayeredPopupShadow(pop, top_win)
        pop._layered_shadow = sh_mgr
        pop._top_win = top_win
        self._period_pop = pop

        cv_wrap = tk.Canvas(pop, width=pw, height=ph, bg="#FFFFFF", bd=0, highlightthickness=0)
        cv_wrap.pack(fill="both", expand=True)
        bg_img = _make_box_img(
            pw, ph, radius=12, fill_rgba=(255, 255, 255, 255),
            border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.2, master=pop,
        )
        pop._bg_ref = bg_img
        cv_wrap.create_image(0, 0, image=bg_img, anchor="nw")

        inner = tk.Frame(cv_wrap, bg="#FFFFFF")
        cv_wrap.create_window(2, 6, window=inner, anchor="nw", width=pw - 4, height=ph - 10)

        body = tk.Frame(inner, bg="#FFFFFF")
        body.pack(fill="both", expand=True, padx=16, pady=(8, 10))
        _CrispText(body, text="Filtrar por Período", font=_get_font(10.5, "semibold"), fg="#0B1B33", bg="#FFFFFF").pack(anchor="w", pady=(0, 8))

        row_dt = tk.Frame(body, bg="#FFFFFF")
        row_dt.pack(fill="x")
        c_ini, get_ini, reset_ini = self._build_date_input(row_dt, "Data Inicial", self._filter_dt_ini, width=130)
        c_ini.pack(side="left")
        c_fim, get_fim, reset_fim = self._build_date_input(row_dt, "Data Final", self._filter_dt_fim, width=130)
        c_fim.pack(side="right")
        _CrispText(row_dt, text="até", font=_get_font(9), fg="#64748B", bg="#FFFFFF").pack(side="left", expand=True, pady=(6, 0))

        acts = tk.Frame(body, bg="#FFFFFF")
        acts.pack(fill="x", pady=(10, 0))

        def _limpar():
            self._filter_dt_ini = None
            self._filter_dt_fim = None
            self._page_idx = 0
            reset_ini()
            reset_fim()
            self.close_active_popups()
            self._apply_filters_and_draw()

        def _aplicar():
            self._filter_dt_ini = get_ini()
            self._filter_dt_fim = get_fim()
            self._page_idx = 0
            self.close_active_popups()
            self._apply_filters_and_draw()

        _PillButton(
            acts, text="Aplicar", font=_get_font(9.5, "semibold"),
            fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
            parent_bg="#FFFFFF", radius=8, height=30, padx=14, command=_aplicar,
        ).pack(side="right")

        lbl_clr = _CrispText(acts, text="Limpar", font=_get_font(9.5, "semibold"), fg="#64748B", bg="#FFFFFF", cursor="hand2")
        lbl_clr.pack(side="right", padx=(0, 12))
        lbl_clr.bind("<Button-1>", lambda _: _limpar())

        def _place_pop():
            if not pop.winfo_exists() or not self._tcard.winfo_exists():
                return
            self._btn_periodo.update_idletasks()
            scr_w = self.winfo_screenwidth()
            scr_h = self.winfo_screenheight()
            bx = self._btn_periodo.winfo_rootx() + self._btn_periodo.winfo_width() - pw
            by = self._btn_periodo.winfo_rooty() + self._btn_periodo.winfo_height() + 6
            px = min(max(8, bx), max(8, scr_w - pw - 12))
            py = by if (by + ph <= scr_h - 12) else max(8, self._btn_periodo.winfo_rooty() - ph - 6)
            pop.geometry(f"{pw}x{ph}+{px}+{py}")
            pop.update_idletasks()
            if not pop.winfo_ismapped():
                _set_win32_owner(pop, top_win)
                _clip_popup_rounded(pop, pw, ph, radius=12)
                sh_mgr.update(px, py, pw, ph, radius=12)
                pop.deiconify()
            else:
                _clip_popup_rounded(pop, pw, ph, radius=12)
                sh_mgr.update(px, py, pw, ph, radius=12)
            try:
                pop.lift(sh_mgr._sh_win if sh_mgr._sh_win is not None else top_win)
            except Exception:
                pass

        def _outside_click(ev):
            if self._period_pop is None or not pop.winfo_exists():
                return
            try:
                px1, py1 = pop.winfo_rootx(), pop.winfo_rooty()
                in_pop = (px1 <= ev.x_root <= px1 + pop.winfo_width() and py1 <= ev.y_root <= py1 + pop.winfo_height())
                bx1, by1 = self._btn_periodo.winfo_rootx(), self._btn_periodo.winfo_rooty()
                in_btn = (bx1 <= ev.x_root <= bx1 + self._btn_periodo.winfo_width() and by1 <= ev.y_root <= by1 + self._btn_periodo.winfo_height())
                in_cal = False
                if self._cal_dropdown is not None and self._cal_dropdown.winfo_exists():
                    cx1, cy1 = self._cal_dropdown.winfo_rootx(), self._cal_dropdown.winfo_rooty()
                    in_cal = (cx1 <= ev.x_root <= cx1 + self._cal_dropdown.winfo_width() and cy1 <= ev.y_root <= cy1 + self._cal_dropdown.winfo_height())
                if not (in_pop or in_btn or in_cal):
                    self.close_active_popups()
            except Exception:
                self.close_active_popups()

        pop._reposition_fn = _place_pop
        pop.bind("<Escape>", lambda _e: self.close_active_popups())
        pop.after_idle(lambda: setattr(pop, "_outside_bind_id", top_win.bind("<Button-1>", _outside_click, add="+")) if pop.winfo_exists() else None)
        _place_pop()
        self._sync_period_btn()

    # ── Ações do Cabeçalho (Imprimir / Exportar CSV) ─────────────────────────

    def open_print_action(self):
        n = len(self._filtered)
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(
                f"Extrato geral ({n} lançamento{'s' if n != 1 else ''}) enviado para impressão!"
            )

    def export_csv(self):
        if not self._filtered:
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Nenhum lançamento visível para exportar.")
            return
        path = filedialog.asksaveasfilename(
            title="Exportar Extrato Geral de Pagamentos",
            defaultextension=".csv",
            initialfile=f"extrato_geral_pagamentos_{datetime.date.today().strftime('%Y%m%d')}.csv",
            filetypes=[("CSV (Excel)", "*.csv"), ("Todos os arquivos", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                wr = csv.writer(f, delimiter=";")
                wr.writerow(["Data / Hora", "Código", "Cliente", "Referência", "Forma de Pagamento", "Detalhamento", "Tipo", "Valor Recebido"])
                for r in self._filtered:
                    wr.writerow([
                        r["data_hora"],
                        r["id_codigo"],
                        r["cliente_nome"],
                        r["referencia"],
                        r["forma_label"],
                        r["detalhes_txt"],
                        r["tipo"],
                        f"{r['valor']:.2f}".replace(".", ","),
                    ])
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Extrato geral exportado em CSV com sucesso!")
        except Exception as e:
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(f"Erro ao exportar CSV: {e}")
