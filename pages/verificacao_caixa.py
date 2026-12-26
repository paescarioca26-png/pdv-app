"""
PDV - Ponto de Venda
Tela: Verificação de Caixa / Turno (aberta a partir de Histórico de Login -> Verificar)
Exibe: quanto o caixa vendeu, quanto foi de cancelamento, hora de abertura, hora de fechamento,
resumo por forma de pagamento e listagem das vendas/cancelamentos do período.
"""

import tkinter as tk
import tkinter.font as tkfont
from PIL import ImageTk

from config import COLORS
from data.caixa_sessoes_db import get_caixa_verificacao_data
from pages.area_admin import (
    _C,
    _CrispText,
    _FloatingCard,
    _PillButton,
    _ThinScrollbar,
    _get_font,
    _hex_to_rgba,
    _make_box_pil,
)


_BRAND = COLORS.get("primary", "#0B1B33")
_BRAND_HOV = COLORS.get("primary_hover", "#162B4E")


def _fmt_brl(val: float) -> str:
    try:
        v = float(val or 0.0)
    except Exception:
        v = 0.0
    neg = v < 0
    v = abs(v)
    txt = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"-R$ {txt}" if neg else f"R$ {txt}"


class VerificacaoCaixaView(tk.Frame):
    """Página completa de verificação de vendas, cancelamentos e horários do caixa."""

    def __init__(self, parent, admin_page, login_event: dict | None = None, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg
        self._login_event = dict(login_event or {})

        self._data: dict = {}
        self._status_filter = "Todas"  # Todas | Concluídas | Canceladas
        self._filter_btns: dict[str, _PillButton] = {}
        self._box_cache: dict = {}
        self._last_cv_w = 0

        self._build_ui()
        self.load_event(self._login_event)

    def _build_ui(self):
        wrap = tk.Frame(self, bg=self._screen_bg)
        wrap.pack(fill="both", expand=True, padx=10, pady=(6, 10))

        # ── 1. Linha dos 4 Cards KPI Principais ───────────────────────────────
        kpi_row = tk.Frame(wrap, bg=self._screen_bg)
        kpi_row.pack(side="top", fill="x", pady=(0, 6))
        kpi_row.columnconfigure((0, 1, 2, 3), weight=1, uniform="vckpi")

        self._kpi_cards = []
        kpi_defs = (
            ("Total Vendido no Caixa", "#047857", "0 venda(s) concluída(s)"),
            ("Cancelamentos", "#DC2626", "0 venda(s) cancelada(s)"),
            ("Abertura do Caixa", _BRAND, "Data / PDV"),
            ("Fechamento do Caixa", _BRAND, "Data / Status"),
        )
        for col, (title, fg_col, sub) in enumerate(kpi_defs):
            fc = _FloatingCard(
                kpi_row, pad_x=8, pad_top=8, pad_bot=10, radius=13, alpha=20, screen_bg=self._screen_bg,
            )
            fc.configure(height=124)
            fc.grid(row=0, column=col, sticky="ew")
            inner = tk.Frame(fc.body, bg="#FFFFFF")
            inner.pack(fill="both", expand=True, padx=15, pady=(10, 8))

            _CrispText(inner, text=title, font=_get_font(9.5, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w")
            lbl_v = _CrispText(inner, text="—", font=_get_font(18.5, "bold"), fg=fg_col, bg="#FFFFFF")
            lbl_v.pack(anchor="w", pady=(3, 2))
            lbl_s = _CrispText(inner, text=sub, font=_get_font(8.8), fg="#64748B", bg="#FFFFFF")
            lbl_s.pack(anchor="w")
            self._kpi_cards.append((lbl_v, lbl_s))

        # ── 2. Card de Resumo da Sessão e Formas de Pagamento ─────────────────
        info_fc = _FloatingCard(wrap, pad_x=8, pad_top=6, pad_bot=8, radius=13, alpha=20, screen_bg=self._screen_bg)
        info_fc.configure(height=118)
        info_fc.pack(side="top", fill="x", pady=(0, 6))
        ib = tk.Frame(info_fc.body, bg="#FFFFFF")
        ib.pack(fill="both", expand=True, padx=18, pady=(12, 10))

        top_info = tk.Frame(ib, bg="#FFFFFF")
        top_info.pack(fill="x", pady=(0, 8))
        self._lbl_sessao_resumo = _CrispText(
            top_info,
            text="Sessão de Caixa",
            font=_get_font(10.5, "bold"),
            fg=_BRAND,
            bg="#FFFFFF",
        )
        self._lbl_sessao_resumo.pack(side="left")

        self._badge_status_caixa = _PillButton(
            top_info,
            text="Status",
            font=_get_font(8.6, "bold"),
            fg=_BRAND,
            bg_hex="#EAEFF8",
            hover_hex="#EAEFF8",
            parent_bg="#FFFFFF",
            radius=12,
            height=24,
            padx=12,
            command=None,
        )
        self._badge_status_caixa.pack(side="right")

        self._formas_row = tk.Frame(ib, bg="#FFFFFF")
        self._formas_row.pack(fill="x")

        # ── 3. Card da Tabela de Vendas e Cancelamentos ───────────────────────
        tbl_fc = _FloatingCard(wrap, pad_x=8, pad_top=6, pad_bot=12, radius=14, alpha=20, screen_bg=self._screen_bg)
        tbl_fc.pack(side="top", fill="both", expand=True)
        body = tbl_fc.body

        hdr_bar = tk.Frame(body, bg="#FFFFFF")
        hdr_bar.pack(side="top", fill="x", padx=18, pady=(12, 10))
        _CrispText(
            hdr_bar,
            text="Movimentação de Vendas e Cancelamentos",
            font=_get_font(11.2, "bold"),
            fg=_BRAND,
            bg="#FFFFFF",
        ).pack(side="left")

        pills_box = tk.Frame(hdr_bar, bg="#FFFFFF")
        pills_box.pack(side="right")
        for flabel in ("Todas", "Concluídas", "Canceladas"):
            act = (flabel == "Todas")
            pb = _PillButton(
                pills_box,
                text=flabel,
                font=_get_font(9.0, "semibold"),
                fg="#FFFFFF" if act else "#334155",
                bg_hex=_BRAND if act else "#F8FAFC",
                hover_hex=_BRAND_HOV if act else "#EEF2F6",
                parent_bg="#FFFFFF",
                border_hex=None if act else "#E2E8F0",
                radius=15,
                height=30,
                padx=13,
                command=lambda lbl=flabel: self._set_status_filter(lbl),
            )
            pb.pack(side="left", padx=(6, 0))
            self._filter_btns[flabel] = pb

        tk.Frame(body, bg=_C["divider"], height=1).pack(side="top", fill="x")

        # Cabeçalho fixo + canvas rolável
        self._tbl_hdr_cv = tk.Canvas(body, height=36, bg="#FAF8F4", bd=0, highlightthickness=0)
        self._tbl_hdr_cv.pack(side="top", fill="x")
        self._tbl_hdr_cv.bind("<Configure>", lambda _e: self._draw_table_header())
        tk.Frame(body, bg=_C["divider"], height=1).pack(side="top", fill="x")

        list_wrap = tk.Frame(body, bg="#FFFFFF")
        list_wrap.pack(side="top", fill="both", expand=True)

        self._sb = _ThinScrollbar(list_wrap, bg="#FFFFFF", width=10)
        self._sb.pack(side="right", fill="y", padx=(0, 4), pady=4)

        self._tbl_cv = tk.Canvas(list_wrap, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._tbl_cv.pack(side="left", fill="both", expand=True)
        self._tbl_cv.configure(yscrollcommand=self._sb.set)
        self._sb._cmd = self._tbl_cv.yview
        self._tbl_cv.bind("<Configure>", lambda e: self._render_rows(e.width))
        self._tbl_cv.bind("<MouseWheel>", lambda e: self._tbl_cv.yview_scroll(-1 * (e.delta // 120), "units"))

    def load_event(self, login_event: dict | None = None):
        self._login_event = dict(login_event or {})
        self._data = get_caixa_verificacao_data(self._login_event)
        self._status_filter = "Todas"
        for flbl, pb in self._filter_btns.items():
            act = (flbl == "Todas")
            pb.set_style(
                fg="#FFFFFF" if act else "#334155",
                bg_hex=_BRAND if act else "#F8FAFC",
                hover_hex=_BRAND_HOV if act else "#EEF2F6",
                border_hex=None if act else "#E2E8F0",
            )
        self._populate_summary()
        self._draw_table_header()
        self._render_rows()

    def _set_status_filter(self, label: str):
        self._status_filter = label
        for flbl, pb in self._filter_btns.items():
            act = (flbl == label)
            pb.set_style(
                fg="#FFFFFF" if act else "#334155",
                bg_hex=_BRAND if act else "#F8FAFC",
                hover_hex=_BRAND_HOV if act else "#EEF2F6",
                border_hex=None if act else "#E2E8F0",
            )
        self._render_rows()

    def _populate_summary(self):
        d = self._data
        tv = float(d.get("total_vendido") or 0.0)
        qv = int(d.get("qtd_vendidas") or 0)
        tc = float(d.get("total_cancelado") or 0.0)
        qc = int(d.get("qtd_canceladas") or 0)
        pdv = str(d.get("pdv") or "PDV - Teste 1")
        dt_ref = str(d.get("data_ref") or "—")
        st_cx = str(d.get("status_caixa") or "Sem abertura")

        # KPI 1: Vendido
        self._kpi_cards[0][0].configure(text=_fmt_brl(tv), fg="#047857")
        self._kpi_cards[0][1].configure(text=f"{qv} venda(s) concluída(s) · {dt_ref}")

        # KPI 2: Cancelamentos
        self._kpi_cards[1][0].configure(text=_fmt_brl(tc), fg="#DC2626" if qc > 0 else _BRAND)
        self._kpi_cards[1][1].configure(
            text=f"{qc} venda(s) cancelada(s)" if qc > 0 else "Nenhum cancelamento no turno"
        )

        # KPI 3: Hora Abertura
        ab_curta = str(d.get("hora_abertura_curta") or "—")
        self._kpi_cards[2][0].configure(
            text=ab_curta if ab_curta != "—" else "Não aberto",
            font=_get_font(18.5 if ab_curta != "—" else 15.5, "bold"),
        )
        self._kpi_cards[2][1].configure(text=f"{dt_ref} · {pdv}")

        # KPI 4: Hora Fechamento
        fe_curta = str(d.get("hora_fechamento_curta") or "—")
        fe_col = "#047857" if st_cx == "Fechado" else ("#D97706" if st_cx == "Aberto" else "#64748B")
        self._kpi_cards[3][0].configure(
            text=fe_curta if fe_curta != "—" else "Não fechado",
            fg=fe_col,
            font=_get_font(18.5 if len(fe_curta) <= 8 else 15.5, "bold"),
        )
        self._kpi_cards[3][1].configure(
            text=f"Fechado em {dt_ref}" if st_cx == "Fechado" else ("Sessão em andamento" if st_cx == "Aberto" else f"Referência: {dt_ref}")
        )

        # Resumo da sessão & formas de pagamento
        usr = str(d.get("usuario") or "—")
        perf = str(d.get("perfil") or "Operador")
        self._lbl_sessao_resumo.configure(
            text=f"Operador: {usr} ({perf})   ·   Caixa: {pdv}   ·   Abertura: {d.get('hora_abertura_txt')}   ·   Fechamento: {d.get('hora_fechamento_txt')}"
        )

        if st_cx == "Fechado":
            self._badge_status_caixa.set_style(text="Caixa Fechado", fg="#166534", bg_hex="#DCFCE7", hover_hex="#DCFCE7")
        elif st_cx == "Aberto":
            self._badge_status_caixa.set_style(text="Caixa Aberto", fg="#92400E", bg_hex="#FEF3C7", hover_hex="#FEF3C7")
        else:
            self._badge_status_caixa.set_style(text=st_cx, fg="#475569", bg_hex="#F1F5F9", hover_hex="#F1F5F9")

        for ch in self._formas_row.winfo_children():
            ch.destroy()

        por_forma = d.get("por_forma") or {}
        if not por_forma:
            _CrispText(
                self._formas_row,
                text="Nenhuma forma de pagamento registrada nas vendas concluídas deste período.",
                font=_get_font(9.0),
                fg="#64748B",
                bg="#FFFFFF",
            ).pack(side="left", pady=4)
        else:
            _CrispText(
                self._formas_row,
                text="Por pagamento:",
                font=_get_font(9.0, "semibold"),
                fg="#64748B",
                bg="#FFFFFF",
            ).pack(side="left", padx=(0, 10), pady=4)
            for fname, fval in por_forma.items():
                pill = tk.Frame(self._formas_row, bg="#FAF8F4", highlightbackground="#E5E0D4", highlightthickness=1)
                pill.pack(side="left", padx=(0, 8), pady=2)
                tk.Label(
                    pill,
                    text=f"{fname}: {_fmt_brl(fval)}",
                    font=_get_font(9.0, "semibold"),
                    fg="#0F172A",
                    bg="#FAF8F4",
                    padx=10,
                    pady=3,
                    bd=0,
                ).pack()

    def _cols_spec(self):
        return [
            ("Nº",                 0.00, 0.08),
            ("HORA",               0.08, 0.10),
            ("CLIENTE",            0.18, 0.25),
            ("VENDEDOR",           0.43, 0.16),
            ("FORMA DE PAGAMENTO", 0.59, 0.19),
            ("VALOR",              0.78, 0.11),
            ("STATUS",             0.89, 0.11),
        ]

    def _draw_table_header(self):
        c = self._tbl_hdr_cv
        w = int(c.winfo_width() or self._last_cv_w or 1100)
        if w < 200:
            w = 1100
        c.delete("all")
        f_hdr = _get_font(8.4, "bold")
        for title, rx0, _rw in self._cols_spec():
            c.create_text(int(rx0 * w) + 14, 18, text=title, font=f_hdr, fill="#64748B", anchor="w")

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

    def _filtered_sales(self) -> list[dict]:
        rows = list(self._data.get("vendas") or [])
        if self._status_filter == "Concluídas":
            return [r for r in rows if not r.get("cancelada")]
        if self._status_filter == "Canceladas":
            return [r for r in rows if r.get("cancelada")]
        return rows

    def _render_rows(self, width: int | None = None):
        c = self._tbl_cv
        w = int(width or c.winfo_width() or self._last_cv_w or 1100)
        if w < 200:
            w = 1100
        self._last_cv_w = w
        self._draw_table_header()
        c.delete("all")

        rows = self._filtered_sales()
        if not rows:
            c.create_text(
                w / 2.0, 96,
                text="Nenhuma venda ou cancelamento registrado para este turno.",
                font=_get_font(10.5),
                fill="#64748B",
                anchor="center",
            )
            c.configure(scrollregion=(0, 0, w, 180))
            return

        cols = self._cols_spec()
        ROW_H = 42
        f_val = _get_font(9.5)
        f_bold = _get_font(9.5, "semibold")
        f_badge = _get_font(8.2, "bold")
        y = 0

        for idx, r in enumerate(rows):
            y0 = y
            cy = y0 + ROW_H // 2
            is_canc = bool(r.get("cancelada"))
            rbg = "#FFFFFF" if idx % 2 == 0 else "#FCFBF8"
            c.create_rectangle(0, y0, w, y0 + ROW_H, fill=rbg, outline="")
            c.create_line(0, y0 + ROW_H - 1, w, y0 + ROW_H - 1, fill="#F1F5F9", width=1)

            txt_fg = "#94A3B8" if is_canc else "#0F172A"
            sub_fg = "#94A3B8" if is_canc else "#475569"

            num_txt = f"#{r.get('numero')}" if r.get("numero") else "—"
            c.create_text(int(cols[0][1] * w) + 14, cy, text=num_txt, font=f_bold, fill=txt_fg, anchor="w")
            c.create_text(int(cols[1][1] * w) + 14, cy, text=r.get("hora", "—"), font=f_val, fill=sub_fg, anchor="w")

            cli_txt = str(r.get("cliente") or "Consumidor Final - Padrão")
            max_cli_w = max(80, int(cols[2][2] * w) - 24)
            try:
                fobj = tkfont.Font(font=f_bold, root=c)
                if fobj.measure(cli_txt) > max_cli_w:
                    while len(cli_txt) > 8 and fobj.measure(cli_txt + "…") > max_cli_w:
                        cli_txt = cli_txt[:-1]
                    cli_txt = cli_txt.rstrip() + "…"
            except Exception:
                pass
            c.create_text(int(cols[2][1] * w) + 14, cy, text=cli_txt, font=f_bold, fill=txt_fg, anchor="w")
            c.create_text(int(cols[3][1] * w) + 14, cy, text=str(r.get("vendedor") or "—"), font=f_val, fill=sub_fg, anchor="w")
            c.create_text(int(cols[4][1] * w) + 14, cy, text=str(r.get("forma") or "—"), font=f_val, fill=sub_fg, anchor="w")

            val_fg = "#DC2626" if is_canc else "#047857"
            c.create_text(int(cols[5][1] * w) + 14, cy, text=_fmt_brl(float(r.get("valor") or 0.0)), font=f_bold, fill=val_fg, anchor="w")

            st_lbl = "Cancelada" if is_canc else "Concluída"
            sbg = "#FEE2E2" if is_canc else "#DCFCE7"
            sfg = "#DC2626" if is_canc else "#166534"
            bx = int(cols[6][1] * w) + 14
            bw, bh = 84, 24
            bimg = self._get_badge_img(bw, bh, sbg)
            c.create_image(bx, cy, image=bimg, anchor="w")
            c.create_text(bx + bw / 2.0, cy - 0.5, text=st_lbl, font=f_badge, fill=sfg, anchor="center")

            y += ROW_H

        c.configure(scrollregion=(0, 0, w, max(y + 8, 120)))

    def close_active_popups(self) -> bool:
        return False
