"""
PDV - Ponto de Venda
Página: Resumo de Fechamento de Caixa
Exibida após a confirmação do fechamento de caixa com resumo completo do turno/dia:
- Barra de KPIs do fechamento (Total Vendido, Valor Informado, Diferença, A Prazo/PIX)
- Card Informações Gerais do Turno
- Card Conferência de Valores (Informado x Registrado x Diferença)
- Card Sangria / Reforço
- Card Crédito / Recebimento dos Clientes
- Rodapé fixo com Reimprimir Nota e Finalizar
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from PIL import ImageTk

from components.page_header import HEADER_STYLE, get_header_font
from components.ui_primitives import (
    _CrispText,
    _FloatingCard,
    ViewportScroller,
    _get_floating_9slice_master,
)
from pages.area_admin import (
    _PillButton,
    _ThinScrollbar,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
)

SCREEN_BG = "#F6F4ED"
NAVY = "#0B1B33"
GREEN_CTA = "#144D36"
GREEN_CTA_HOV = "#0F3D2B"
BLUE_BTN = "#1976D2"
BLUE_BTN_HOV = "#1565C0"


def _fmt_money(value: float) -> str:
    try:
        v = float(value or 0.0)
    except Exception:
        v = 0.0
    neg = v < -0.005
    v = abs(v)
    txt = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"-R$ {txt}" if neg else f"R$ {txt}"


def _fmt_signed(value: float) -> str:
    try:
        v = float(value or 0.0)
    except Exception:
        v = 0.0
    if abs(v) < 0.005:
        return "R$ 0,00"
    txt = f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"+ R$ {txt}" if v > 0 else f"- R$ {txt}"


class _ResumoKpiCard(tk.Canvas):
    """Card KPI leve em Canvas único (estilo Home): bordas arredondadas e zero lag."""

    def __init__(self, parent, title: str, value: str, value_color: str, sub: str, height: int = 96):
        super().__init__(parent, width=160, height=height, bg=SCREEN_BG, bd=0, highlightthickness=0)
        self._pad_x = 6
        self._pad_top = 4
        self._pad_bot = 8
        self._radius = 14
        self._alpha = 18
        self._last_sz = (0, 0)

        top_ref = self.winfo_toplevel()
        sh_key = (self._pad_x, self._pad_top, self._pad_bot, self._radius, self._alpha, SCREEN_BG)
        shared_c = getattr(top_ref, "_fc_shared_corners", None)
        if shared_c is None:
            shared_c = {}
            top_ref._fc_shared_corners = shared_c
        slices = _get_floating_9slice_master(
            self._pad_x, self._pad_top, self._pad_bot, self._radius, self._alpha, SCREEN_BG,
        )
        if sh_key not in shared_c:
            shared_c[sh_key] = {
                k: ImageTk.PhotoImage(slices[k], master=top_ref)
                for k in ("tl", "tr", "bl", "br")
            }
        self._slices = slices
        self._corner_imgs = shared_c[sh_key]

        self._id_center = self.create_rectangle(0, 0, 1, 1, fill="#FFFFFF", outline="")
        self._top_ids = [(y, self.create_line(0, 0, 1, 0, fill=col, width=1)) for y, col in slices["top_lines"]]
        self._bot_ids = [(y, self.create_line(0, 0, 1, 0, fill=col, width=1)) for y, col in slices["bot_lines"]]
        self._left_ids = [(x, self.create_line(0, 0, 0, 1, fill=col, width=1)) for x, col in slices["left_lines"]]
        self._right_ids = [(x, self.create_line(0, 0, 0, 1, fill=col, width=1)) for x, col in slices["right_lines"]]
        self._id_tl = self.create_image(0, 0, image=self._corner_imgs["tl"], anchor="nw")
        self._id_tr = self.create_image(0, 0, image=self._corner_imgs["tr"], anchor="nw")
        self._id_bl = self.create_image(0, 0, image=self._corner_imgs["bl"], anchor="nw")
        self._id_br = self.create_image(0, 0, image=self._corner_imgs["br"], anchor="nw")

        tx = self._pad_x + 18
        self.create_text(tx, self._pad_top + 18, text=title, font=_get_font(8.6, "bold"), fill="#475569", anchor="w")
        self.create_text(tx, self._pad_top + 46, text=value, font=_get_font(17.5, "bold"), fill=value_color, anchor="w")
        self.create_text(tx, self._pad_top + 69, text=sub, font=_get_font(8.4), fill="#64748B", anchor="w")

        self.bind("<Configure>", self._on_cfg)

    def _on_cfg(self, e):
        w, h = int(e.width or 0), int(e.height or 0)
        if w < 48 or h < 48 or (w, h) == self._last_sz:
            return
        self._last_sz = (w, h)
        s = self._slices
        c_l, c_r, c_t, c_b = s["c_l"], s["c_r"], s["c_t"], s["c_b"]
        x_end = max(c_l + 1, w - c_r)
        y_end = max(c_t + 1, h - c_b)
        self.coords(self._id_center, self._pad_x + 1, self._pad_top + 1, w - self._pad_x - 1, h - self._pad_bot - 1)
        self.coords(self._id_tl, 0, 0)
        self.coords(self._id_tr, w - c_r, 0)
        self.coords(self._id_bl, 0, h - c_b)
        self.coords(self._id_br, w - c_r, h - c_b)
        for y_off, lid in self._top_ids:
            self.coords(lid, c_l, y_off, x_end, y_off)
        y_b = h - c_b
        for y_off, lid in self._bot_ids:
            self.coords(lid, c_l, y_b + y_off, x_end, y_b + y_off)
        for x_off, lid in self._left_ids:
            self.coords(lid, x_off, c_t, x_off, y_end)
        x_r = w - c_r
        for x_off, lid in self._right_ids:
            self.coords(lid, x_r + x_off, c_t, x_r + x_off, y_end)


class FechamentoResumoPage(tk.Frame):
    """Página executiva de Resumo do Dia exibida após confirmar o fechamento de caixa."""

    def __init__(self, parent, navigate_callback=None, app=None, dados: dict | None = None):
        super().__init__(parent, bg=SCREEN_BG, bd=0, highlightthickness=0)
        self._nav = navigate_callback
        self._app = app
        self._dados = dados or {}

        self._build()

        self.bind("<Return>", lambda _: self._on_finalizar())
        self.bind("<KP_Enter>", lambda _: self._on_finalizar())
        self.bind("<Escape>", lambda _: self._on_finalizar())
        self.after(100, self._focus_safe)

    def _focus_safe(self):
        try:
            self.focus_set()
        except Exception:
            pass

    def set_dados(self, dados: dict):
        self._dados = dados or {}
        for child in self.winfo_children():
            child.destroy()
        self._build()

    def _extract_metrics(self) -> dict:
        d = self._dados or {}
        info = dict(d.get("info_gerais") or {})
        val_map = dict(d.get("valores_informados") or {})
        san = dict(d.get("sangria_reforco") or {})
        cred = dict(d.get("credito_clientes") or {})
        ext = dict(d.get("nota_fechamento_ext") or {})

        met_rows = []
        tot_inf = 0.0
        tot_reg = 0.0
        for nome, chave in (
            ("Dinheiro", "dinheiro"),
            ("Cartão de Crédito", "cartao_de_credito"),
            ("Cartão de Débito", "cartao_de_debito"),
            ("Voucher", "voucher"),
            ("Outros (incl. PIX)", "outros"),
        ):
            dv = val_map.get(chave) or {}
            inf_v = float(dv.get("informado") or 0.0)
            reg_v = float(dv.get("registrado") or 0.0)
            dif_v = round(inf_v - reg_v, 2)
            tot_inf = round(tot_inf + inf_v, 2)
            tot_reg = round(tot_reg + reg_v, 2)
            met_rows.append((nome, inf_v, reg_v, dif_v))

        reg_pix = float(ext.get("reg_pix") or 0.0)
        vendas_prazo = float(ext.get("vendas_prazo_aberto") or 0.0)
        receb_dev = float(ext.get("receb_devedores") if "receb_devedores" in ext else (cred.get("total") or 0.0))
        sangrias = float(ext.get("sangrias") or 0.0)
        reforcos = float(ext.get("reforcos") or 0.0)
        san_net = float(san.get("total") if "total" in san else (reforcos - sangrias))

        total_vendido_dia = round(tot_reg + vendas_prazo, 2)
        esperado_caixa = float(ext.get("esperado_caixa") or round(tot_reg + receb_dev + float(info.get("valor_abertura") or 0.0) - sangrias, 2))
        val_fech = float(info.get("valor_fechamento") if "valor_fechamento" in info else tot_inf)
        diferenca_caixa = float(ext.get("diferenca") if "diferenca" in ext else round(val_fech - esperado_caixa, 2))

        return {
            "info": info,
            "met_rows": met_rows,
            "tot_inf": tot_inf,
            "tot_reg": tot_reg,
            "reg_pix": reg_pix,
            "vendas_prazo": vendas_prazo,
            "receb_dev": receb_dev,
            "sangrias": sangrias,
            "reforcos": reforcos,
            "san_net": san_net,
            "san_ops": list(san.get("operacoes") or []),
            "cred_total": float(cred.get("total") or receb_dev),
            "cred_ops": list(cred.get("operacoes") or []),
            "total_vendido_dia": total_vendido_dia,
            "esperado_caixa": esperado_caixa,
            "val_fech": val_fech,
            "diferenca_caixa": diferenca_caixa,
        }

    def _build(self):
        m = self._extract_metrics()
        info = m["info"]

        # ── 1. Cabeçalho Superior ────────────────────────────────────────────
        hdr = tk.Frame(self, bg=HEADER_STYLE["bg"], height=64)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)

        hdr_l = tk.Frame(hdr, bg=HEADER_STYLE["bg"])
        hdr_l.pack(side="left", padx=20)

        top_line = tk.Frame(hdr_l, bg=HEADER_STYLE["bg"])
        top_line.pack(anchor="w")

        tk.Label(
            top_line,
            text="Resumo do Fechamento de Caixa",
            font=get_header_font(12.2, "bold"),
            fg=HEADER_STYLE["title_fg"],
            bg=HEADER_STYLE["bg"],
        ).pack(side="left")

        pill_enc = tk.Canvas(top_line, width=116, height=22, bg=HEADER_STYLE["bg"], bd=0, highlightthickness=0)
        pill_enc.pack(side="left", padx=(12, 0))
        p_img = _make_box_img(116, 22, 10, _hex_to_rgba("#DCFCE7"), _hex_to_rgba("#86EFAC"), 1.0, master=self)
        pill_enc._ref = p_img
        pill_enc.create_image(0, 0, image=p_img, anchor="nw")
        pill_enc.create_text(58, 11, text="CAIXA FECHADO", font=_get_font(7.8, "bold"), fill="#166534", anchor="center")

        sub_txt = (
            f"PDV: {info.get('pdv', 'PDV')}   •   Operador: {info.get('caixa', '—')}   •   "
            f"Aberto: {info.get('aberto_em', '—')}   •   Fechado: {info.get('fechado_em', '—')}"
        )
        _CrispText(hdr_l, text=sub_txt, font=_get_font(8.8), fg="#64748B", bg=HEADER_STYLE["bg"]).pack(anchor="w", pady=(1, 0))

        tk.Frame(self, bg=HEADER_STYLE["divider"], height=1).pack(side="top", fill="x")

        # ── 2. Rodapé Fixo com Ações ─────────────────────────────────────────
        footer = tk.Frame(self, bg="#FAF8F4", height=58)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        tk.Frame(self, bg="#E2DDD3", height=1).pack(side="bottom", fill="x")
        self._build_footer(footer, m)

        # ── 3. Área Principal Rolável ────────────────────────────────────────
        outer = tk.Frame(self, bg=SCREEN_BG)
        outer.pack(side="top", fill="both", expand=True)

        sb = _ThinScrollbar(outer, bg=SCREEN_BG, width=9)
        sc = ViewportScroller(outer, bg=SCREEN_BG)
        sb.pack(side="right", fill="y", padx=(0, 3), pady=6)
        sc.pack(side="left", fill="both", expand=True)
        sc.configure(yscrollcommand=sb.set)
        sb._cmd = sc.yview

        body = sc.body

        def _mw(e):
            if hasattr(sc, "scroll_wheel"):
                sc.scroll_wheel(e, step_scale=0.45, sync_idle=False)

        self.bind("<MouseWheel>", _mw)
        body.bind("<MouseWheel>", _mw)

        wrap = tk.Frame(body, bg=SCREEN_BG)
        wrap.pack(fill="both", expand=True, padx=16, pady=(12, 20))
        wrap.bind("<MouseWheel>", _mw)

        # ── 4. Faixa dos 4 Cards KPI do Dia ──────────────────────────────────
        kpi_row = tk.Frame(wrap, bg=SCREEN_BG)
        kpi_row.pack(fill="x", pady=(0, 8))
        for i in range(4):
            kpi_row.columnconfigure(i, weight=1, uniform="frkpi")

        q_vend = int(info.get("total_vendas") or 0)
        q_canc = int(info.get("total_cancelamentos") or 0)
        dif_v = m["diferenca_caixa"]
        if abs(dif_v) < 0.005:
            dif_col = "#15803D"
            dif_sub = "Caixa conferido e batido"
        elif dif_v > 0:
            dif_col = BLUE_BTN
            dif_sub = "Sobra apurada no fechamento"
        else:
            dif_col = "#DC2626"
            dif_sub = "Falta apurada no fechamento"

        _ResumoKpiCard(
            kpi_row,
            "TOTAL VENDIDO NO TURNO",
            _fmt_money(m["total_vendido_dia"]),
            GREEN_CTA,
            f"{q_vend} {'venda' if q_vend == 1 else 'vendas'} concluída(s) • {q_canc} cancel.",
        ).grid(row=0, column=0, sticky="nsew")

        _ResumoKpiCard(
            kpi_row,
            "VALOR INFORMADO",
            _fmt_money(m["val_fech"]),
            NAVY,
            f"Esperado no sistema: {_fmt_money(m['esperado_caixa'])}",
        ).grid(row=0, column=1, sticky="nsew")

        _ResumoKpiCard(
            kpi_row,
            "DIFERENÇA DE CAIXA",
            _fmt_signed(dif_v),
            dif_col,
            dif_sub,
        ).grid(row=0, column=2, sticky="nsew")

        _ResumoKpiCard(
            kpi_row,
            "A PRAZO & RECEBIMENTOS",
            _fmt_money(m["vendas_prazo"]),
            "#B45309" if m["vendas_prazo"] > 0 else "#475569",
            f"Receb. fiado: {_fmt_money(m['receb_dev'])} • PIX: {_fmt_money(m['reg_pix'])}",
        ).grid(row=0, column=3, sticky="nsew")

        # ── 5. Bloco Superior: Informações Gerais (40%) + Valores Informados (60%)
        # Calcula alturas explícitas para _FloatingCard (Canvas com .body via .place)
        row1_h = 398
        row1 = tk.Frame(wrap, bg=SCREEN_BG)
        row1.pack(fill="x", pady=(0, 8))
        row1.columnconfigure(0, weight=40, uniform="fr1")
        row1.columnconfigure(1, weight=60, uniform="fr1")

        c_info = _FloatingCard(row1, pad_x=6, pad_top=4, pad_bot=8, radius=14, alpha=20, screen_bg=SCREEN_BG)
        c_info.configure(height=row1_h)
        c_info.grid(row=0, column=0, sticky="nsew")

        c_val = _FloatingCard(row1, pad_x=6, pad_top=4, pad_bot=8, radius=14, alpha=20, screen_bg=SCREEN_BG)
        c_val.configure(height=row1_h)
        c_val.grid(row=0, column=1, sticky="nsew")

        self._build_info_gerais(c_info.body, m)
        self._build_valores_informados(c_val.body, m)

        # ── 6. Bloco Inferior: Sangria/Reforço (50%) + Crédito dos Clientes (50%)
        max_ops_r2 = max(len(m["san_ops"]), len(m["cred_ops"]), 2)
        row2_h = max(238, 172 + max_ops_r2 * 38)
        row2 = tk.Frame(wrap, bg=SCREEN_BG)
        row2.pack(fill="x")
        row2.columnconfigure(0, weight=50, uniform="fr2")
        row2.columnconfigure(1, weight=50, uniform="fr2")

        c_san = _FloatingCard(row2, pad_x=6, pad_top=4, pad_bot=8, radius=14, alpha=20, screen_bg=SCREEN_BG)
        c_san.configure(height=row2_h)
        c_san.grid(row=0, column=0, sticky="nsew")

        c_cre = _FloatingCard(row2, pad_x=6, pad_top=4, pad_bot=8, radius=14, alpha=20, screen_bg=SCREEN_BG)
        c_cre.configure(height=row2_h)
        c_cre.grid(row=0, column=1, sticky="nsew")

        self._build_sangria_reforco(c_san.body, m)
        self._build_credito_clientes(c_cre.body, m)

    def _card_header(self, parent, title: str, subtitle: str = ""):
        hdr = tk.Frame(parent, bg="#FFFFFF")
        hdr.pack(fill="x", padx=18, pady=(14, 10))
        _CrispText(hdr, text=title, font=_get_font(11.0, "bold"), fg=NAVY, bg="#FFFFFF").pack(anchor="w")
        if subtitle:
            _CrispText(hdr, text=subtitle, font=_get_font(8.6), fg="#64748B", bg="#FFFFFF").pack(anchor="w", pady=(1, 0))

    # ── 1. Informações Gerais ────────────────────────────────────────────────
    def _build_info_gerais(self, parent, m: dict):
        info = m["info"]
        self._card_header(parent, "Informações Gerais do Turno", "Identificação da sessão e movimentação resumida")

        box = tk.Frame(parent, bg="#FFFFFF")
        box.pack(fill="both", expand=True, padx=18, pady=(0, 14))

        # Duas pílulas crema para PDV e Operador
        for k_lbl, v_lbl in (
            ("PDV", str(info.get("pdv", "PDV"))),
            ("Caixa / Operador", str(info.get("caixa", "—"))),
        ):
            pill = tk.Frame(box, bg="#FAF8F4", highlightbackground="#E4DFD3", highlightthickness=1, height=34)
            pill.pack(fill="x", pady=(0, 6))
            pill.pack_propagate(False)
            tk.Label(pill, text=k_lbl, font=_get_font(9.2, "semibold"), fg="#64748B", bg="#FAF8F4", anchor="w", padx=12).pack(side="left")
            tk.Label(pill, text=v_lbl, font=_get_font(9.6, "bold"), fg="#0F172A", bg="#FAF8F4", anchor="e", padx=12).pack(side="right")

        rows = [
            ("Aberto em", str(info.get("aberto_em", "—")), "#334155"),
            ("Valor na abertura / reforços", _fmt_money(info.get("valor_abertura", 0.0)), "#0F172A"),
            ("Fechado em", str(info.get("fechado_em", "—")), "#334155"),
            ("Vendas concluídas", str(info.get("total_vendas", 0)), "#0F172A"),
            ("Cancelamentos", str(info.get("total_cancelamentos", 0)), "#DC2626" if int(info.get("total_cancelamentos") or 0) > 0 else "#475569"),
            ("Recebido em PIX", _fmt_money(m["reg_pix"]), GREEN_CTA if m["reg_pix"] > 0 else "#475569"),
            ("Vendas a prazo (fiado)", _fmt_money(m["vendas_prazo"]), "#B45309" if m["vendas_prazo"] > 0 else "#475569"),
        ]
        for idx, (lbl, val, col) in enumerate(rows):
            r = tk.Frame(box, bg="#FFFFFF", height=29)
            r.pack(fill="x")
            r.pack_propagate(False)
            tk.Label(r, text=lbl, font=_get_font(9.1), fg="#475569", bg="#FFFFFF", anchor="w").pack(side="left")
            tk.Label(r, text=val, font=_get_font(9.3, "bold"), fg=col, bg="#FFFFFF", anchor="e").pack(side="right")
            if idx < len(rows) - 1:
                tk.Frame(box, bg="#F1F5F9", height=1).pack(fill="x")

    # ── 2. Valores Informados (Canvas tabular alinhado) ──────────────────────
    def _build_valores_informados(self, parent, m: dict):
        self._card_header(
            parent,
            "Conferência de Valores por Meio de Pagamento",
            "Comparativo entre o saldo contado no fechamento e o registrado pelo sistema",
        )

        cv_wrap = tk.Frame(parent, bg="#FFFFFF")
        cv_wrap.pack(fill="both", expand=True, padx=18, pady=(0, 14))

        met_rows = m["met_rows"]
        hdr_h = 34
        row_h = 44
        tot_h = 42
        canvas_h = hdr_h + len(met_rows) * row_h + tot_h + 4
        cv = tk.Canvas(cv_wrap, height=canvas_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        cv.pack(fill="both", expand=True)

        def _paint_vals(e=None):
            w = max(380, int(e.width if e else (cv.winfo_width() or 520)))
            cv.delete("all")
            cv._refs = []

            # Cabeçalho com fundo creme suave
            cv.create_rectangle(0, 0, w, hdr_h, fill="#FAF8F4", outline="")
            cv.create_line(0, hdr_h - 1, w, hdr_h - 1, fill="#E2DDD3")

            cols = [
                ("MÉTODO", 0.36, "w"),
                ("INFORMADO", 0.22, "e"),
                ("REGISTRADO", 0.21, "e"),
                ("DIFERENÇA", 0.21, "e"),
            ]
            cx = 0.0
            for cname, frac, anch in cols:
                cw = w * frac
                tx = (cx + 12) if anch == "w" else (cx + cw - 12)
                cv.create_text(tx, hdr_h / 2.0, text=cname, font=_get_font(8.1, "bold"), fill="#64748B", anchor=anch)
                cx += cw

            for idx, (m_nome, inf_v, reg_v, dif_v) in enumerate(met_rows):
                y0 = hdr_h + idx * row_h
                yc = y0 + row_h / 2.0
                cv.create_line(0, y0 + row_h - 1, w, y0 + row_h - 1, fill="#F1F5F9")

                # Col 0: Método
                c0_w = w * cols[0][1]
                cv.create_text(12, yc, text=m_nome, font=_get_font(9.5, "semibold"), fill="#0F172A", anchor="w")

                # Col 1: Informado em pílula creme suave
                c1_x = c0_w
                c1_w = w * cols[1][1]
                pill_w = min(104, max(76, int(c1_w - 18)))
                p_img = _make_box_img(pill_w, 28, 8, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E4DFD3"), 1.0, master=self)
                cv._refs.append(p_img)
                px_r = c1_x + c1_w - 10
                cv.create_image(px_r - pill_w, yc, image=p_img, anchor="w")
                cv.create_text(px_r - 10, yc, text=_fmt_money(inf_v), font=_get_font(9.2, "bold"), fill="#0F172A", anchor="e")

                # Col 2: Registrado
                c2_x = c1_x + c1_w
                c2_w = w * cols[2][1]
                cv.create_text(c2_x + c2_w - 12, yc, text=_fmt_money(reg_v), font=_get_font(9.2), fill="#475569", anchor="e")

                # Col 3: Diferença
                c3_x = c2_x + c2_w
                c3_w = w * cols[3][1]
                d_col = "#15803D" if dif_v > 0.005 else ("#DC2626" if dif_v < -0.005 else "#64748B")
                cv.create_text(c3_x + c3_w - 12, yc, text=_fmt_signed(dif_v), font=_get_font(9.2, "bold"), fill=d_col, anchor="e")

            # Linha Total
            yt0 = hdr_h + len(met_rows) * row_h
            ytc = yt0 + tot_h / 2.0
            cv.create_rectangle(0, yt0, w, yt0 + tot_h, fill="#EAEFF8", outline="")
            tot_dif = round(m["tot_inf"] - m["tot_reg"], 2)
            td_col = "#15803D" if tot_dif > 0.005 else ("#DC2626" if tot_dif < -0.005 else NAVY)

            cx = 0.0
            tot_vals = [
                ("Total Conferido", NAVY),
                (_fmt_money(m["tot_inf"]), NAVY),
                (_fmt_money(m["tot_reg"]), "#334155"),
                (_fmt_signed(tot_dif), td_col),
            ]
            for (_cn, frac, anch), (t_txt, t_col) in zip(cols, tot_vals):
                cw = w * frac
                tx = (cx + 12) if anch == "w" else (cx + cw - 12)
                cv.create_text(tx, ytc, text=t_txt, font=_get_font(9.8, "bold"), fill=t_col, anchor=anch)
                cx += cw

        cv.bind("<Configure>", _paint_vals)

    # ── 3. Sangria / Reforço ─────────────────────────────────────────────────
    def _build_sangria_reforco(self, parent, m: dict):
        self._card_header(parent, "Sangria e Reforço", "Retiradas e suprimentos realizados na gaveta durante o turno")

        wrap = tk.Frame(parent, bg="#FFFFFF")
        wrap.pack(fill="both", expand=True, padx=18, pady=(0, 14))

        # Resumo horizontal
        bar = tk.Frame(wrap, bg="#FAF8F4", highlightbackground="#E4DFD3", highlightthickness=1, height=36)
        bar.pack(fill="x", pady=(0, 10))
        bar.pack_propagate(False)
        tk.Label(bar, text=f"Reforços: + {_fmt_money(m['reforcos'])}", font=_get_font(9.0, "semibold"), fg="#15803D", bg="#FAF8F4", padx=12).pack(side="left")
        tk.Label(bar, text=f"Sangrias: - {_fmt_money(m['sangrias'])}", font=_get_font(9.0, "semibold"), fg="#DC2626", bg="#FAF8F4", padx=8).pack(side="left")
        tk.Label(bar, text=f"Líquido: {_fmt_signed(m['san_net'])}", font=_get_font(9.2, "bold"), fg=NAVY, bg="#FAF8F4", padx=12).pack(side="right")

        ops = m["san_ops"]
        hdr_h = 32
        row_h = 38
        body_h = max(72, len(ops) * row_h)
        cv = tk.Canvas(wrap, height=hdr_h + body_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        cv.pack(fill="both", expand=True)

        def _paint_san(e=None):
            w = max(320, int(e.width if e else (cv.winfo_width() or 420)))
            cv.delete("all")
            cv._refs = []
            cv.create_rectangle(0, 0, w, hdr_h, fill="#FAF8F4", outline="")
            cv.create_line(0, hdr_h - 1, w, hdr_h - 1, fill="#E2DDD3")

            cols = [
                ("TIPO", 0.22, "w"),
                ("DATA / HORA", 0.28, "w"),
                ("OPERAÇÃO", 0.28, "w"),
                ("VALOR", 0.22, "e"),
            ]
            cx = 0.0
            for cname, frac, anch in cols:
                cw = w * frac
                tx = (cx + 10) if anch == "w" else (cx + cw - 10)
                cv.create_text(tx, hdr_h / 2.0, text=cname, font=_get_font(8.0, "bold"), fill="#64748B", anchor=anch)
                cx += cw

            if not ops:
                cv.create_text(w / 2.0, hdr_h + 36, text="Nenhuma sangria ou reforço registrado no turno.", font=_get_font(9.2), fill="#64748B", anchor="center")
                return

            for idx, op in enumerate(ops):
                y0 = hdr_h + idx * row_h
                yc = y0 + row_h / 2.0
                cv.create_line(0, y0 + row_h - 1, w, y0 + row_h - 1, fill="#F1F5F9")
                tipo_s = str(op.get("tipo") or "Sangria")
                is_ref = "refor" in tipo_s.lower()
                t_col = "#15803D" if is_ref else "#DC2626"
                vals = [
                    (tipo_s, t_col, "bold"),
                    (str(op.get("data_hora") or "—"), "#475569", "normal"),
                    (str(op.get("operacao") or tipo_s), "#334155", "normal"),
                    (_fmt_money(op.get("valor", 0.0)), t_col, "bold"),
                ]
                cx = 0.0
                for (_cn, frac, anch), (txt, col_t, wt) in zip(cols, vals):
                    cw = w * frac
                    tx = (cx + 10) if anch == "w" else (cx + cw - 10)
                    cv.create_text(tx, yc, text=txt, font=_get_font(9.0, wt), fill=col_t, anchor=anch)
                    cx += cw

        cv.bind("<Configure>", _paint_san)

    # ── 4. Crédito dos Clientes ──────────────────────────────────────────────
    def _build_credito_clientes(self, parent, m: dict):
        self._card_header(parent, "Recebimentos e Crédito dos Clientes", "Quitações de fiado recebidas durante o expediente")

        wrap = tk.Frame(parent, bg="#FFFFFF")
        wrap.pack(fill="both", expand=True, padx=18, pady=(0, 14))

        bar = tk.Frame(wrap, bg="#FAF8F4", highlightbackground="#E4DFD3", highlightthickness=1, height=36)
        bar.pack(fill="x", pady=(0, 10))
        bar.pack_propagate(False)
        tk.Label(bar, text="Total recebido de clientes", font=_get_font(9.1, "semibold"), fg="#475569", bg="#FAF8F4", padx=12).pack(side="left")
        tk.Label(bar, text=_fmt_money(m["cred_total"]), font=_get_font(9.4, "bold"), fg=GREEN_CTA if m["cred_total"] > 0 else NAVY, bg="#FAF8F4", padx=12).pack(side="right")

        ops = m["cred_ops"]
        hdr_h = 32
        row_h = 38
        body_h = max(72, len(ops) * row_h)
        cv = tk.Canvas(wrap, height=hdr_h + body_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        cv.pack(fill="both", expand=True)

        def _paint_cre(e=None):
            w = max(320, int(e.width if e else (cv.winfo_width() or 420)))
            cv.delete("all")
            cv.create_rectangle(0, 0, w, hdr_h, fill="#FAF8F4", outline="")
            cv.create_line(0, hdr_h - 1, w, hdr_h - 1, fill="#E2DDD3")

            cols = [
                ("DATA / HORA", 0.25, "w"),
                ("CLIENTE", 0.37, "w"),
                ("VALOR", 0.20, "e"),
                ("DEVOLUÇÃO", 0.18, "e"),
            ]
            cx = 0.0
            for cname, frac, anch in cols:
                cw = w * frac
                tx = (cx + 10) if anch == "w" else (cx + cw - 10)
                cv.create_text(tx, hdr_h / 2.0, text=cname, font=_get_font(8.0, "bold"), fill="#64748B", anchor=anch)
                cx += cw

            if not ops:
                cv.create_text(w / 2.0, hdr_h + 36, text="Nenhum recebimento de crédito registrado no turno.", font=_get_font(9.2), fill="#64748B", anchor="center")
                return

            for idx, op in enumerate(ops):
                y0 = hdr_h + idx * row_h
                yc = y0 + row_h / 2.0
                cv.create_line(0, y0 + row_h - 1, w, y0 + row_h - 1, fill="#F1F5F9")
                cli_nm = str(op.get("cliente") or "Cliente")
                if len(cli_nm) > 22:
                    cli_nm = cli_nm[:21] + "…"
                vals = [
                    (str(op.get("data") or "—"), "#475569", "normal"),
                    (cli_nm, "#0F172A", "semibold"),
                    (_fmt_money(op.get("valor", 0.0)), GREEN_CTA, "bold"),
                    (_fmt_money(op.get("devolucao", 0.0)), "#64748B", "normal"),
                ]
                cx = 0.0
                for (_cn, frac, anch), (txt, col_t, wt) in zip(cols, vals):
                    cw = w * frac
                    tx = (cx + 10) if anch == "w" else (cx + cw - 10)
                    cv.create_text(tx, yc, text=txt, font=_get_font(9.0, wt), fill=col_t, anchor=anch)
                    cx += cw

        cv.bind("<Configure>", _paint_cre)

    # ── Rodapé com botões arredondados ───────────────────────────────────────
    def _build_footer(self, parent, m: dict):
        info = m["info"]
        left_f = tk.Frame(parent, bg="#FAF8F4")
        left_f.pack(side="left", padx=20)
        _CrispText(
            left_f,
            text=f"Total apurado: {_fmt_money(m['val_fech'])}  •  Vendido: {_fmt_money(m['total_vendido_dia'])}  •  {info.get('total_vendas', 0)} venda(s)",
            font=_get_font(9.2, "semibold"),
            fg="#475569",
            bg="#FAF8F4",
        ).pack(side="left")

        btn_box = tk.Frame(parent, bg="#FAF8F4")
        btn_box.pack(side="right", padx=20)

        _PillButton(
            btn_box,
            text="REIMPRIMIR (F6)",
            font=_get_font(9.6, "bold"),
            fg="#FFFFFF",
            bg_hex=BLUE_BTN,
            hover_hex=BLUE_BTN_HOV,
            parent_bg="#FAF8F4",
            radius=9,
            height=38,
            padx=20,
            command=self._on_reimprimir,
        ).pack(side="left", padx=(0, 12))

        _PillButton(
            btn_box,
            text="FINALIZAR (ENTER)",
            font=_get_font(9.6, "bold"),
            fg="#FFFFFF",
            bg_hex=GREEN_CTA,
            hover_hex=GREEN_CTA_HOV,
            parent_bg="#FAF8F4",
            radius=9,
            height=38,
            padx=22,
            command=self._on_finalizar,
        ).pack(side="left")

    # ── Ações ────────────────────────────────────────────────────────────────
    def _on_reimprimir(self):
        """Exibe pré-visualização e impressão da Nota de Fechamento de Caixa."""
        from components.notas_cupom import build_nota_fechamento, show_nota_preview_modal
        tipo_n, dados_n = build_nota_fechamento(self._dados)
        show_nota_preview_modal(self, tipo_n, dados_n, app=self._app)

    def _on_finalizar(self):
        """Finaliza o ciclo e redireciona para o login do PDV."""
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast("Caixa fechado com sucesso!", 2500)

        if self._app and hasattr(self._app, "_show_login"):
            self._app._show_login()
        elif self._nav:
            self._nav("home")

    def handle_key(self, combo: str, keysym: str, event=None) -> str:
        from data.atalhos_db import get_shortcut_keys, normalize_key_combo
        if combo in ("F6", "CTRL+P") or combo == normalize_key_combo(get_shortcut_keys("resumo_reimprimir")):
            self._on_reimprimir()
            return "break"
        if combo in ("F2", "ENTER", "ESC") or combo == normalize_key_combo(get_shortcut_keys("resumo_finalizar")):
            self._on_finalizar()
            return "break"
        return ""
