"""
PDV - Ponto de Venda
Tela: Carteira (Gestão > Carteira — Cartões de Crédito)
Visual fiel ao padrão do sistema:
- Fundo creme (#F6F4ED) + cards brancos flutuantes com bordas arredondadas (9-slice rápido)
- 4 KPI cards no topo (Cartões Ativos, Fatura Atual, Próxima Fatura, Limite Disponível)
- Seção dividida:
  - Esquerda: Lista de cartões de crédito cadastrados (fechamento, vencimento, limite e vínculo de compras)
  - Direita: Detalhamento interativo entre Fatura Atual e Próxima Fatura do cartão selecionado
"""

from __future__ import annotations

import datetime
import tkinter as tk
from tkinter import messagebox
from PIL import ImageTk

from components.ui_primitives import (
    ViewportScroller,
    _get_floating_9slice_master,
    _hex_to_rgba as _ui_hex_to_rgba,
    scroll_canvas_wheel,
)
from data.carteira_db import (
    CARD_BANDEIRAS,
    CARD_CORES,
    assign_card_to_unlinked_credit_entries,
    compute_card_invoice_dates,
    delete_cartao,
    format_cartao_label,
    get_cartao_by_id,
    save_cartao,
    summarize_carteira_cards,
)
from data.financas_db import add_pagamento_despesa
from pages.area_admin import (
    _PillButton,
    _ThinScrollbar,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _make_close_icon,
    _set_win32_owner,
)
from pages.cadastro_produtos import _RoundedEntry, _RoundedSelect
from pages.relatorios_gestao import format_brl


SCREEN_BG = "#F6F4ED"
NAVY = "#0B1B33"
EMERALD = "#14532D"
DANGER = "#B91C1C"
AMBER = "#B45309"
BLUE = "#1D4ED8"
TEXT_MAIN = "#0F172A"
TEXT_MUTED = "#64748B"


def _parse_money(raw: str) -> float:
    s = str(raw or "").strip().replace("R$", "").replace(" ", "")
    if not s:
        return 0.0
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return max(0.0, round(float(s), 2))
    except Exception:
        return 0.0


class CarteiraGestaoView(tk.Frame):
    """Subtela 'Carteira' dentro do menu Gestão da Área Administrativa."""

    def __init__(self, parent, admin_page=None, app=None, **kw):
        super().__init__(parent, bg=SCREEN_BG, bd=0, highlightthickness=0, **kw)
        self.admin_page = admin_page
        self._app = app
        self._fast_cards: list[tk.Canvas] = []
        self._selects: list[_RoundedSelect] = []
        self._summary_data: dict = {}
        self._selected_card_id: int | None = None
        self._cycle_tab: str = "atual"  # "atual" | "proxima" | "anteriores"
        self._card_hits: list[tuple[int, int, int, int, str, int]] = []
        self._banner_hits: list[tuple[int, int, int, int, str]] = []

        self._build_ui()
        self.refresh_data()

    # ── Helpers visuais 9-slice ──────────────────────────────────────────────

    def _pill_photo(self, pw: int, ph: int, r: int, bg_h: str, bd_h: str | None = None):
        top_win = self.winfo_toplevel()
        cache: dict = getattr(top_win, "_carteira_pill_cache", None)
        if cache is None:
            cache = {}
            top_win._carteira_pill_cache = cache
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

        cv._fc_paint = lambda fast=False, force=True: _paint(None, None, fast=fast, force=force)
        cv.bind("<Configure>", lambda ev: _paint(ev.width, ev.height, fast=False))
        self._fast_cards.append(cv)
        return cv

    # ── Construção da Interface ──────────────────────────────────────────────

    def _build_ui(self):
        vp_wrap = tk.Frame(self, bg=SCREEN_BG, bd=0, highlightthickness=0)
        vp_wrap.pack(fill="both", expand=True)

        self._sb = _ThinScrollbar(vp_wrap, bg=SCREEN_BG, width=9)
        self._sb.pack(side="right", fill="y", padx=(0, 4), pady=8)

        self._vp = ViewportScroller(vp_wrap, bg=SCREEN_BG)
        self._vp.pack(side="left", fill="both", expand=True)
        self._vp.configure(yscrollcommand=self._sb.set)
        self._sb._cmd = self._vp.yview

        box = tk.Frame(self._vp.body, bg=SCREEN_BG)
        box.pack(fill="x", padx=18, pady=(12, 20))

        # ── 1. 4 Cards KPI no topo ──────────────────────────────────────────
        kpi_row = tk.Frame(box, bg=SCREEN_BG)
        kpi_row.pack(fill="x", pady=(0, 10))
        kpi_row.columnconfigure((0, 1, 2, 3), weight=1, uniform="cart_kpi")

        self._kpi_cards: list[dict] = []
        kpi_defs = [
            ("CARTÕES ATIVOS", "0", "Nenhum cartão cadastrado", TEXT_MAIN),
            ("FATURA ABERTA", "R$ 0,00", "Ciclo corrente a vencer", BLUE),
            ("PRÓXIMO CICLO (APÓS FECHAMENTO)", "R$ 0,00", "Compras após fechamento e parcelas", AMBER),
            ("LIMITE DISPONÍVEL", "R$ 0,00", "Soma dos limites livres", EMERALD),
        ]
        for idx, (tit, v_init, sub_init, v_col) in enumerate(kpi_defs):
            fc = self._make_fast_card(kpi_row, height=112, pad_x=4, pad_top=4, pad_bot=6, radius=14)
            fc.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 4, 0 if idx == 3 else 4))
            id_t = fc.create_text(0, 0, text=tit, font=_get_font(8.4, "bold"), fill=TEXT_MUTED, anchor="w")
            id_v = fc.create_text(0, 0, text=v_init, font=_get_font(17.5, "bold"), fill=v_col, anchor="w")
            id_s = fc.create_text(0, 0, text=sub_init, font=_get_font(8.3), fill=TEXT_MUTED, anchor="w")

            def _relayout_k(bx0, by0, bw, bh, _fast, c=fc, it=id_t, iv=id_v, isub=id_s):
                px = bx0 + 14
                c.coords(it, px, by0 + 20)
                c.coords(iv, px, by0 + 48)
                c.coords(isub, px, by0 + 78)
                c.itemconfigure(isub, width=max(120, bw - 28))

            fc._fc_relayout_hook = _relayout_k
            self._kpi_cards.append({"cv": fc, "id_t": id_t, "id_v": id_v, "id_s": id_s})

        # ── 2. Área Principal (2 Colunas) ───────────────────────────────────
        self._mid_row = tk.Frame(box, bg=SCREEN_BG)
        self._mid_row.pack(fill="x", pady=(2, 8))
        self._mid_row.columnconfigure(0, weight=10, uniform="cart_mid")
        self._mid_row.columnconfigure(1, weight=12, uniform="cart_mid")

        # Esquerda: Meus Cartões
        self._cards_panel = self._make_fast_card(self._mid_row, height=540, pad_x=4, pad_top=4, pad_bot=6, radius=14)
        self._cards_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        id_cp_t = self._cards_panel.create_text(0, 0, text="Meus Cartões de Crédito", font=_get_font(11.4, "bold"), fill=TEXT_MAIN, anchor="w")
        id_cp_s = self._cards_panel.create_text(0, 0, text="Clique em um cartão para ver as compras por mês de fatura.", font=_get_font(8.6), fill=TEXT_MUTED, anchor="w")
        self._cv_cards = tk.Canvas(self._cards_panel, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._cv_cards.bind("<Configure>", lambda _e: self._draw_cards_list())
        self._cv_cards.bind("<Motion>", self._on_cards_motion)
        self._cv_cards.bind("<Leave>", lambda _e: self._cv_cards.configure(cursor=""))
        self._cv_cards.bind("<Button-1>", self._on_cards_click)

        def _relayout_cp(bx0, by0, bw, bh, _fast):
            px = bx0 + 16
            self._cards_panel.coords(id_cp_t, px, by0 + 20)
            self._cards_panel.coords(id_cp_s, px, by0 + 42)
            self._cards_panel.itemconfigure(id_cp_s, width=max(180, bw - 32))
            self._cv_cards.place(x=px, y=by0 + 62, width=max(200, bw - 32), height=max(320, bh - 78))

        self._cards_panel._fc_relayout_hook = _relayout_cp

        # Direita: Detalhamento Fatura Atual vs Próxima Fatura
        self._det_panel = self._make_fast_card(self._mid_row, height=540, pad_x=4, pad_top=4, pad_bot=6, radius=14)
        self._det_panel.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        self._id_dp_t = self._det_panel.create_text(0, 0, text="Detalhamento da Fatura", font=_get_font(11.4, "bold"), fill=TEXT_MAIN, anchor="w")
        self._id_dp_s = self._det_panel.create_text(0, 0, text="Selecione ou cadastre um cartão ao lado.", font=_get_font(8.6), fill=TEXT_MUTED, anchor="w")

        self._tab_frame = tk.Frame(self._det_panel, bg="#FFFFFF")
        self._tab_btns: dict[str, _PillButton] = {}
        for tkey, tlbl in (("atual", "Fatura Atual"), ("proxima", "Próxima Fatura"), ("anteriores", "Anteriores")):
            b = _PillButton(
                self._tab_frame,
                text=tlbl,
                font=_get_font(8.6, "semibold"),
                fg=TEXT_MAIN,
                bg_hex="#F8FAFC",
                hover_hex="#E2E8F0",
                parent_bg="#FFFFFF",
                border_hex="#CBD5E1",
                radius=8,
                height=30,
                padx=12,
                command=lambda k=tkey: self._set_cycle_tab(k),
            )
            b.pack(side="left", padx=(0, 6))
            self._tab_btns[tkey] = b

        self._cv_det = tk.Canvas(self._det_panel, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._cv_det.bind("<Configure>", lambda _e: self._draw_detail_table())

        self._det_foot = tk.Frame(self._det_panel, bg="#FFFFFF")
        self._btn_pay_fat = _PillButton(
            self._det_foot,
            text="Pagar Fatura Atual",
            font=_get_font(9.0, "bold"),
            fg="#FFFFFF",
            bg_hex=EMERALD,
            hover_hex="#166534",
            parent_bg="#FFFFFF",
            radius=8,
            height=34,
            padx=16,
            command=self._on_pagar_fatura_atual,
        )
        self._btn_pay_fat.pack(side="right")

        self._btn_edit_card = _PillButton(
            self._det_foot,
            text="Editar Cartão",
            font=_get_font(9.0, "semibold"),
            fg=TEXT_MAIN,
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=34,
            padx=14,
            command=self._on_edit_selected_card,
        )
        self._btn_edit_card.pack(side="left")

        def _relayout_dp(bx0, by0, bw, bh, _fast):
            px = bx0 + 16
            self._det_panel.coords(self._id_dp_t, px, by0 + 20)
            self._det_panel.coords(self._id_dp_s, px, by0 + 42)
            self._det_panel.itemconfigure(self._id_dp_s, width=max(200, bw - 32))
            self._tab_frame.place(x=px, y=by0 + 62, width=max(220, bw - 32), height=34)
            self._cv_det.place(x=px, y=by0 + 102, width=max(220, bw - 32), height=max(220, bh - 160))
            self._det_foot.place(x=px, y=by0 + bh - 50, width=max(220, bw - 32), height=38)

        self._det_panel._fc_relayout_hook = _relayout_dp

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

        def _attach(_e=None):
            if mw_state["bind_id"] is None:
                try:
                    mw_state["bind_id"] = top_win.bind("<MouseWheel>", _on_wheel, add="+")
                except Exception:
                    pass

        def _detach(_e=None):
            if mw_state["bind_id"] is not None:
                try:
                    top_win.unbind("<MouseWheel>", mw_state["bind_id"])
                except Exception:
                    pass
                mw_state["bind_id"] = None

        for w_sc in (self._vp, self._vp.body, box, self._mid_row, self._cards_panel, self._det_panel, self._cv_cards, self._cv_det):
            try:
                w_sc.bind("<MouseWheel>", _on_wheel, add="+")
            except Exception:
                pass
        self._vp.bind("<Map>", _attach, add="+")
        self._vp.bind("<Unmap>", _detach, add="+")
        self._vp.bind("<Destroy>", _detach, add="+")
        _attach()

    # ── Atualização de Dados e Desenho ───────────────────────────────────────

    def refresh_data(self, only_if_changed: bool = False):
        sm = summarize_carteira_cards()
        self._summary_data = sm
        cards_sm = sm.get("cards") or []

        if cards_sm:
            cur_ids = {int(s["card"]["id"]) for s in cards_sm}
            if self._selected_card_id not in cur_ids:
                self._selected_card_id = int(cards_sm[0]["card"]["id"])
        else:
            self._selected_card_id = None

        # Atualiza 4 KPI cards
        k0, k1, k2, k3 = self._kpi_cards
        principal = next((s["card"] for s in cards_sm if s["card"].get("principal")), None)
        k0["cv"].itemconfigure(k0["id_v"], text=str(len(cards_sm)))
        k0["cv"].itemconfigure(
            k0["id_s"],
            text=f"Principal: {format_cartao_label(principal)}" if principal else "Clique em + Novo Cartão",
        )

        k1["cv"].itemconfigure(k1["id_v"], text=format_brl(sm.get("total_fatura_atual") or 0.0))
        k2["cv"].itemconfigure(k2["id_v"], text=format_brl(sm.get("total_prox_fatura") or 0.0))
        ref_card_sm = next((s for s in cards_sm if s["card"].get("principal")), None) or (cards_sm[0] if cards_sm else None)
        if ref_card_sm is not None and len(cards_sm) == 1:
            rw = ref_card_sm["window"]
            k1["cv"].itemconfigure(k1["id_t"], text=f"FATURA {rw['fatura_atual_mes_curto'].upper()} (VENC. {rw['fatura_atual_venc'].strftime('%d/%m')})")
            k1["cv"].itemconfigure(k1["id_s"], text=f"Compras até {rw['fatura_atual_ate'].strftime('%d/%m')} (fecha {rw['fatura_atual_fechamento'].strftime('%d/%m')})")
            k2["cv"].itemconfigure(k2["id_t"], text=f"CICLO {rw['prox_fatura_mes_curto'].upper()} (VENC. {rw['prox_fatura_venc'].strftime('%d/%m')})")
            k2["cv"].itemconfigure(k2["id_s"], text=f"Compras de {rw['prox_fatura_inicio'].strftime('%d/%m')} a {rw['prox_fatura_ate'].strftime('%d/%m')}")
        else:
            k1["cv"].itemconfigure(k1["id_t"], text="FATURA ABERTA (ATUAL)")
            k1["cv"].itemconfigure(k1["id_s"], text="Total das faturas do ciclo corrente")
            k2["cv"].itemconfigure(k2["id_t"], text="CICLO SEGUINTE (APÓS FECHAMENTO)")
            k2["cv"].itemconfigure(k2["id_s"], text="Compras após o fechamento + parcelas")

        tot_lim_sum = sum(float(s["card"].get("limite") or 0.0) for s in cards_sm)
        k3["cv"].itemconfigure(k3["id_v"], text=format_brl(sm.get("total_limite_disponivel") or 0.0))
        k3["cv"].itemconfigure(
            k3["id_s"],
            text=f"De {format_brl(tot_lim_sum)} cadastrados" if tot_lim_sum > 0 else "Informe o limite ao editar o cartão",
        )

        self._sync_tab_buttons()
        self._draw_cards_list()
        self._draw_detail_table()

    def _sync_tab_buttons(self):
        s_obj = self._get_selected_summary()
        if s_obj is not None:
            win = s_obj["window"]
            lbl_map = {
                "atual": f"Fatura {win['fatura_atual_mes_curto']} ({win['fatura_atual_venc'].strftime('%d/%m')})",
                "proxima": f"Ciclo {win['prox_fatura_mes_curto']} ({win['prox_fatura_venc'].strftime('%d/%m')})",
                "anteriores": "Anteriores",
            }
        else:
            lbl_map = {"atual": "Fatura Atual", "proxima": "Próximo Ciclo", "anteriores": "Anteriores"}

        for k, b in self._tab_btns.items():
            active = (self._cycle_tab == k)
            b.set_style(
                text=lbl_map.get(k, k),
                fg="#FFFFFF" if active else TEXT_MAIN,
                bg_hex=NAVY if active else "#F8FAFC",
                hover_hex="#162B4E" if active else "#E2E8F0",
                border_hex=None if active else "#CBD5E1",
            )

    def _set_cycle_tab(self, tab_key: str):
        self._cycle_tab = tab_key
        self._sync_tab_buttons()
        self._draw_detail_table()

    def _get_selected_summary(self) -> dict | None:
        cards_sm = (self._summary_data or {}).get("cards") or []
        for s in cards_sm:
            if int(s["card"]["id"]) == int(self._selected_card_id or -1):
                return s
        return cards_sm[0] if cards_sm else None

    def _draw_cards_list(self):
        cv = self._cv_cards
        if not cv.winfo_exists():
            return
        w = max(240, int(cv.winfo_width() or 380))
        h = max(300, int(cv.winfo_height() or 460))
        cv.delete("all")
        self._card_hits = []
        self._banner_hits = []

        sm = self._summary_data or {}
        cards_sm = sm.get("cards") or []
        unlinked = sm.get("unlinked_entries") or []

        y = 4
        if unlinked:
            bh = 62
            bg_b = self._pill_photo(w - 4, bh, 10, "#FFFBEB", "#FDE68A")
            cv._unlinked_bg = bg_b
            cv.create_image(2, y, image=bg_b, anchor="nw")
            u_tot = format_brl(sm.get("unlinked_total") or 0.0)
            cv.create_text(
                14, y + 19,
                text=f"{len(unlinked)} compra(s)/despesa(s) no crédito sem cartão ({u_tot})",
                font=_get_font(8.6, "bold"),
                fill="#92400E",
                anchor="w",
            )
            if cards_sm:
                im_btn_l = self._pill_photo(188, 24, 7, BLUE, "#1D4ED8")
                cv._unlinked_btn_bg = im_btn_l
                cv.create_image(14, y + 31, image=im_btn_l, anchor="nw")
                cv.create_text(108, y + 43, text="Vincular agora ao cartão", font=_get_font(8.2, "bold"), fill="#FFFFFF", anchor="center")
                self._banner_hits.append((12, y + 29, 206, y + 57, "link_unlinked"))
            else:
                cv.create_text(14, y + 42, text="Cadastre seu cartão acima para calcular o vencimento real.", font=_get_font(8.3), fill="#92400E", anchor="w")
            y += bh + 10

        if not cards_sm:
            cv.create_text(
                w / 2.0,
                max(150, h * 0.45),
                text="Nenhum cartão cadastrado na Carteira.",
                font=_get_font(10.8, "bold"),
                fill="#334155",
                anchor="center",
            )
            cv.create_text(
                w / 2.0,
                max(182, h * 0.45 + 28),
                text="Adicione seu cartão com Dia de Fechamento e Dia de Vencimento para separar automaticamente Fatura Atual e Próxima Fatura.",
                font=_get_font(8.8),
                fill=TEXT_MUTED,
                anchor="center",
                width=max(220, w - 48),
            )
            return

        card_h = 112
        cv._card_imgs = []
        for s_obj in cards_sm:
            c = s_obj["card"]
            win = s_obj["window"]
            cid = int(c["id"])
            is_sel = (cid == int(self._selected_card_id or -1))
            bg_hex = "#F8FAFC" if is_sel else "#FFFFFF"
            bd_hex = NAVY if is_sel else "#E2E8F0"
            im_c = self._pill_photo(w - 4, card_h, 12, bg_hex, bd_hex)
            cv._card_imgs.append(im_c)
            cv.create_image(2, y, image=im_c, anchor="nw")

            # Faixa vertical colorida com a cor do cartão
            acc = str(c.get("cor") or NAVY)
            cv.create_rectangle(10, y + 12, 16, y + card_h - 12, fill=acc, outline="")

            title_c = format_cartao_label(c)
            cv.create_text(26, y + 20, text=title_c, font=_get_font(10.4, "bold"), fill=TEXT_MAIN, anchor="w")

            sub_c = f"{c.get('bandeira', 'Mastercard')} · Fecha dia {c.get('dia_fechamento', 1):02d} · Vence dia {c.get('dia_vencimento', 10):02d}"
            cv.create_text(26, y + 40, text=sub_c, font=_get_font(8.4), fill=TEXT_MUTED, anchor="w")

            if c.get("principal"):
                im_p = self._pill_photo(68, 22, 11, "#DCFCE7", "#86EFAC")
                cv._card_imgs.append(im_p)
                cv.create_image(w - 14, y + 12, image=im_p, anchor="ne")
                cv.create_text(w - 48, y + 23, text="Principal", font=_get_font(7.9, "bold"), fill="#15803D", anchor="center")

            # Linha de valores Fatura Aberta vs Ciclo Pós-Fechamento
            v_at = format_brl(s_obj.get("fatura_atual_aberta") or 0.0)
            v_px = format_brl(s_obj.get("prox_fatura_aberta") or 0.0)
            dt_at_s = win["fatura_atual_venc"].strftime("%d/%m")
            dt_px_s = win["prox_fatura_venc"].strftime("%d/%m")
            m_at_s = win["fatura_atual_mes_curto"]
            m_px_s = win["prox_fatura_mes_curto"]
            cv.create_text(26, y + 66, text=f"{m_at_s} ({dt_at_s}): {v_at}", font=_get_font(8.8, "bold"), fill=BLUE, anchor="w")
            cv.create_text(w - 14, y + 66, text=f"Pós-fech. {m_px_s} ({dt_px_s}): {v_px}", font=_get_font(8.8, "bold"), fill=AMBER, anchor="e")

            # Barra de limite ou ações rápidas
            lim = float(c.get("limite") or 0.0)
            if lim > 0:
                used = float(s_obj.get("total_em_aberto") or 0.0)
                pct = min(1.0, max(0.0, used / lim))
                bar_w = max(100, w - 160)
                cv.create_rectangle(26, y + 90, 26 + bar_w, y + 96, fill="#E2E8F0", outline="")
                if pct > 0:
                    fill_bar = DANGER if pct >= 0.85 else (AMBER if pct >= 0.6 else EMERALD)
                    cv.create_rectangle(26, y + 90, 26 + int(bar_w * pct), y + 96, fill=fill_bar, outline="")
                cv.create_text(w - 14, y + 92, text=f"Disp.: {format_brl(s_obj.get('limite_disponivel') or 0.0)}", font=_get_font(8.0), fill=TEXT_MUTED, anchor="e")
            else:
                cv.create_text(26, y + 91, text="Sem limite cadastrado", font=_get_font(8.0), fill=TEXT_MUTED, anchor="w")

            self._card_hits.append((2, y, w - 2, y + card_h, "select", cid))
            y += card_h + 10

    def _on_cards_motion(self, ev):
        over = (
            any(x1 <= ev.x <= x2 and y1 <= ev.y <= y2 for x1, y1, x2, y2, _, _ in self._card_hits)
            or any(x1 <= ev.x <= x2 and y1 <= ev.y <= y2 for x1, y1, x2, y2, _ in self._banner_hits)
        )
        self._cv_cards.configure(cursor="hand2" if over else "")

    def _on_cards_click(self, ev):
        for x1, y1, x2, y2, act in self._banner_hits:
            if x1 <= ev.x <= x2 and y1 <= ev.y <= y2 and act == "link_unlinked":
                self._link_unlinked_to_selected()
                return
        for x1, y1, x2, y2, _act, cid in self._card_hits:
            if x1 <= ev.x <= x2 and y1 <= ev.y <= y2:
                self._selected_card_id = cid
                self._sync_tab_buttons()
                self._draw_cards_list()
                self._draw_detail_table()
                return

    def _link_unlinked_to_selected(self):
        s_obj = self._get_selected_summary()
        if s_obj is None:
            return
        card = s_obj["card"]
        res = assign_card_to_unlinked_credit_entries(int(card["id"]))
        tot_upd = int(res.get("updated_compras") or 0) + int(res.get("updated_financas") or 0)
        if tot_upd > 0:
            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(
                    f"{tot_upd} lançamento(s) vinculado(s) a {format_cartao_label(card)} com vencimento recalculado!"
                )

    def _draw_detail_table(self):
        cv = self._cv_det
        if not cv.winfo_exists():
            return
        w = max(280, int(cv.winfo_width() or 460))
        h = max(220, int(cv.winfo_height() or 360))
        cv.delete("all")

        s_obj = self._get_selected_summary()
        if s_obj is None:
            self._det_panel.itemconfigure(self._id_dp_t, text="Detalhamento da Fatura")
            self._det_panel.itemconfigure(self._id_dp_s, text="Cadastre um cartão de crédito para separar Fatura Atual e Próxima Fatura.")
            cv.create_text(w / 2.0, h * 0.45, text="Nenhum cartão selecionado.", font=_get_font(9.8), fill=TEXT_MUTED, anchor="center")
            return

        c = s_obj["card"]
        win = s_obj["window"]
        tab = self._cycle_tab

        if tab == "proxima":
            itens = list(s_obj.get("prox_fatura_itens") or [])
            v_aberta = float(s_obj.get("prox_fatura_aberta") or 0.0)
            dt_fech = win["prox_fatura_fechamento"].strftime("%d/%m/%Y")
            dt_venc = win["prox_fatura_venc"].strftime("%d/%m/%Y")
            m_px = win["prox_fatura_mes_curto"]
            sub_t = (
                f"Ciclo {m_px} · Compras de {win['prox_fatura_inicio'].strftime('%d/%m')} "
                f"a {win['prox_fatura_ate'].strftime('%d/%m')} · Vence {dt_venc} · Total: {format_brl(v_aberta)}"
            )
            self._btn_pay_fat.set_style(text=f"Pagar {m_px}", bg_hex=EMERALD, hover_hex="#166534")
        elif tab == "anteriores":
            itens = list(s_obj.get("anteriores_itens") or [])
            v_aberta = float(s_obj.get("anteriores_aberta") or 0.0)
            sub_t = f"Faturas Anteriores em aberto: {format_brl(v_aberta)}"
            self._btn_pay_fat.set_style(text=f"Pagar {win['fatura_atual_mes_curto']}", bg_hex=EMERALD, hover_hex="#166534")
        else:
            itens = list(s_obj.get("fatura_atual_itens") or [])
            v_aberta = float(s_obj.get("fatura_atual_aberta") or 0.0)
            dt_fech = win["fatura_atual_fechamento"].strftime("%d/%m/%Y")
            dt_venc = win["fatura_atual_venc"].strftime("%d/%m/%Y")
            m_at = win["fatura_atual_mes_curto"]
            st_ciclo = "Fechada" if win.get("fatura_atual_fechada") else "Aberta"
            sub_t = (
                f"Fatura {m_at} ({st_ciclo}) · Compras até {win['fatura_atual_ate'].strftime('%d/%m')} "
                f"· Fecha {dt_fech} · Vence {dt_venc} · Em aberto: {format_brl(v_aberta)}"
            )
            self._btn_pay_fat.set_style(text=f"Pagar {m_at}", bg_hex=EMERALD, hover_hex="#166534")

        self._det_panel.itemconfigure(self._id_dp_t, text=f"{format_cartao_label(c)} — Faturas")
        self._det_panel.itemconfigure(self._id_dp_s, text=sub_t)

        # Cabeçalho da tabela
        cv.create_rectangle(0, 0, w, 32, fill="#F8FAFC", outline="#E2E8F0")
        cols = [
            ("Compra", 0.00),
            ("Descrição / Origem", 0.19),
            ("Vencimento", 0.62),
            ("Valor", 0.82),
        ]
        for tit, xf in cols:
            cv.create_text(int(w * xf) + 10, 16, text=tit, font=_get_font(8.4, "bold"), fill="#475569", anchor="w")

        if not itens:
            msg_empty = (
                "Nenhuma compra/despesa nesta fatura ainda."
                if tab != "anteriores"
                else "Nenhuma fatura anterior em aberto."
            )
            cv.create_text(w / 2.0, max(120, h * 0.44), text=msg_empty, font=_get_font(9.8, "bold"), fill="#334155", anchor="center")
            return

        row_h = 36
        max_rows = max(1, (h - 36) // row_h)
        f_r = _get_font(8.6)
        f_rb = _get_font(8.6, "bold")
        for idx, it in enumerate(itens[:max_rows]):
            y0 = 32 + idx * row_h
            y1 = y0 + row_h
            ym = (y0 + y1) / 2.0
            bg_r = "#FFFFFF" if idx % 2 == 0 else "#FCFBF8"
            cv.create_rectangle(0, y0, w, y1, fill=bg_r, outline="")
            cv.create_line(0, y1, w, y1, fill="#EFECE4")

            dt_c = str(it.get("data_compra_str") or "—")[:10]
            tit_c = str(it.get("titulo") or "Despesa")[:28]
            venc_c = str(it.get("data_vencimento") or "—")[:10]
            val_c = format_brl(float(it.get("saldo") if float(it.get("saldo") or 0) > 0 else float(it.get("valor") or 0)))

            cv.create_text(int(w * 0.00) + 10, ym, text=dt_c, font=f_r, fill=TEXT_MAIN, anchor="w")
            cv.create_text(int(w * 0.19) + 10, ym, text=tit_c, font=f_rb, fill=TEXT_MAIN, anchor="w")
            cv.create_text(int(w * 0.62) + 10, ym, text=venc_c, font=f_r, fill=BLUE if tab != "anteriores" else DANGER, anchor="w")
            cv.create_text(int(w * 0.82) + 10, ym, text=val_c, font=f_rb, fill=TEXT_MAIN, anchor="w")

    # ── Ações / Modais ───────────────────────────────────────────────────────

    def _on_edit_selected_card(self):
        s_obj = self._get_selected_summary()
        if s_obj is None:
            self.open_cartao_modal(None)
        else:
            self.open_cartao_modal(s_obj["card"])

    def _on_pagar_fatura_atual(self):
        s_obj = self._get_selected_summary()
        if s_obj is None:
            return
        card = s_obj["card"]
        win = s_obj["window"]
        if self._cycle_tab == "proxima":
            f_ym = win["prox_fatura_ym"]
            venc_s = win["prox_fatura_venc"].strftime("%d/%m/%Y")
            aberto = float(s_obj.get("prox_fatura_aberta") or 0.0)
            lbl_f = f"Próxima Fatura ({venc_s})"
        else:
            f_ym = win["fatura_atual_ym"]
            venc_s = win["fatura_atual_venc"].strftime("%d/%m/%Y")
            aberto = float(s_obj.get("fatura_atual_aberta") or 0.0)
            lbl_f = f"Fatura Atual ({venc_s})"

        if aberto <= 0.009:
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(f"Não há saldo em aberto na {lbl_f} deste cartão.")
            else:
                messagebox.showinfo("Fatura", f"Não há saldo em aberto na {lbl_f}.", parent=self.winfo_toplevel())
            return

        if not messagebox.askyesno(
            "Pagar Fatura do Cartão",
            f"Registrar pagamento de {format_brl(aberto)} referente a {lbl_f} do cartão {format_cartao_label(card)} via Pix em Finanças?",
            parent=self.winfo_toplevel(),
        ):
            return

        op_u = str(getattr(self._app, "_logged_in_user", "") or "Admin")
        add_pagamento_despesa(
            valor=aberto,
            target_key=f"cartao:{card['id']}:{f_ym}",
            target_titulo=f"Fatura {format_cartao_label(card)} ({venc_s})",
            categoria_fin="Fatura do cartão",
            meio="Pix",
            descricao=f"Pagamento Fatura {format_cartao_label(card)} ({venc_s})",
            pagamento_modo="Total",
            usuario=op_u,
        )
        self.refresh_data()
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(f"Pagamento de {format_brl(aberto)} registrado em Finanças!")

    def open_cartao_modal(self, card: dict | None = None):
        """Modal limpo para cadastrar ou editar um cartão de crédito da Carteira."""
        top = self.winfo_toplevel()
        top.update_idletasks()
        rx, ry, rw, rh = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

        is_edit = card is not None and bool(card.get("id"))
        mw, mh = 510, 490

        scrim = tk.Toplevel(top)
        scrim.overrideredirect(True)
        scrim.configure(bg="#000000")
        try:
            scrim.attributes("-alpha", 0.38)
        except Exception:
            pass
        scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
        _set_win32_owner(scrim, top)

        dlg = tk.Toplevel(top)
        dlg.overrideredirect(True)
        dlg.configure(bg=SCREEN_BG)
        mx = rx + (rw - mw) // 2
        my = ry + (rh - mh) // 2
        dlg.geometry(f"{mw}x{mh}+{mx}+{my}")
        _set_win32_owner(dlg, top)

        try:
            import ctypes, sys
            if sys.platform == "win32":
                dlg.update_idletasks()
                u32 = ctypes.windll.user32
                dwm = ctypes.windll.dwmapi
                hwnd = u32.GetParent(dlg.winfo_id()) or dlg.winfo_id()
                dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)
        except Exception:
            pass

        scrim.lift(top)
        dlg.lift(scrim)
        dlg.focus_force()

        state = {"closed": False, "principal": bool((card or {}).get("principal", False))}
        sels: list[_RoundedSelect] = []

        def _close(_=None):
            if state["closed"]:
                return
            state["closed"] = True
            for s in sels:
                try:
                    s.close_popup(redraw=False)
                except Exception:
                    pass
            for w_d in (dlg, scrim):
                try:
                    if w_d is not None and w_d.winfo_exists():
                        w_d.destroy()
                except Exception:
                    pass

        scrim.bind("<Button-1>", _close)
        dlg.bind("<Escape>", _close)

        hdr = tk.Frame(dlg, bg=SCREEN_BG)
        hdr.pack(fill="x", padx=20, pady=(16, 10))
        tk.Label(
            hdr,
            text="Editar Cartão de Crédito" if is_edit else "Novo Cartão de Crédito",
            font=_get_font(12.5, "bold"),
            fg=TEXT_MAIN,
            bg=SCREEN_BG,
        ).pack(side="left")

        btn_x = tk.Canvas(hdr, width=28, height=28, bg=SCREEN_BG, bd=0, highlightthickness=0, cursor="hand2")
        btn_x.pack(side="right")
        ico_xn = _make_close_icon((10, 10), color=(71, 85, 105, 255), master=btn_x)
        bg_xh = _make_box_img(28, 28, 7, _hex_to_rgba("#E8E4DA"), (0, 0, 0, 0), 0.0, master=btn_x)
        btn_x._refs = (ico_xn, bg_xh)

        def _draw_x(hov: bool):
            btn_x.delete("all")
            if hov:
                btn_x.create_image(14, 14, image=bg_xh, anchor="center")
            btn_x.create_image(14, 14, image=ico_xn, anchor="center")

        _draw_x(False)
        btn_x.bind("<Enter>", lambda _e: _draw_x(True))
        btn_x.bind("<Leave>", lambda _e: _draw_x(False))
        btn_x.bind("<Button-1>", _close)

        card_bd = tk.Frame(dlg, bg="#E2DDD3")
        card_bd.pack(fill="both", expand=True, padx=20, pady=(0, 12))
        card_in = tk.Frame(card_bd, bg="#FFFFFF")
        card_in.pack(fill="both", expand=True, padx=1, pady=1)
        body = tk.Frame(card_in, bg="#FFFFFF")
        body.pack(fill="both", expand=True, padx=18, pady=16)

        # Linha 1: Nome do Cartão + Bandeira + Últimos 4 dígitos
        r1 = tk.Frame(body, bg="#FFFFFF")
        r1.pack(fill="x", pady=(0, 10))
        r1.columnconfigure(0, weight=5, uniform="cm_r1")
        r1.columnconfigure(1, weight=3, uniform="cm_r1")
        r1.columnconfigure(2, weight=2, uniform="cm_r1")

        c0 = tk.Frame(r1, bg="#FFFFFF")
        c0.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        tk.Label(c0, text="Nome do Cartão *", font=_get_font(8.8, "bold"), fg=TEXT_MAIN, bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        ent_nome = _RoundedEntry(c0, placeholder="Ex.: Nubank, Itaú, Inter", initial=str((card or {}).get("nome") or ""), height=36, radius=8)
        ent_nome.pack(fill="x")

        c1 = tk.Frame(r1, bg="#FFFFFF")
        c1.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        tk.Label(c1, text="Bandeira", font=_get_font(8.8, "bold"), fg=TEXT_MAIN, bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        sel_band = _RoundedSelect(
            c1,
            options=[(b, b) for b in CARD_BANDEIRAS],
            selected_key=str((card or {}).get("bandeira") or "Mastercard"),
            height=36,
            radius=8,
        )
        sel_band.pack(fill="x")
        sels.append(sel_band)

        c2 = tk.Frame(r1, bg="#FFFFFF")
        c2.grid(row=0, column=2, sticky="ew")
        tk.Label(c2, text="Final", font=_get_font(8.8, "bold"), fg=TEXT_MAIN, bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        ent_u4 = _RoundedEntry(c2, placeholder="1906", initial=str((card or {}).get("ultimos_4") or ""), height=36, radius=8)
        ent_u4.pack(fill="x")

        # Linha 2: Dia Fechamento | Dia Vencimento | Limite
        r2 = tk.Frame(body, bg="#FFFFFF")
        r2.pack(fill="x", pady=(0, 10))
        r2.columnconfigure((0, 1, 2), weight=1, uniform="cm_r2")

        preview_lbl = tk.Label(
            body,
            text="",
            font=_get_font(8.6, "semibold"),
            fg=BLUE,
            bg="#EFF6FF",
            anchor="w",
            justify="left",
            wraplength=mw - 96,
            padx=10,
            pady=8,
            highlightbackground="#BFDBFE",
            highlightthickness=1,
        )

        def _update_preview(*_):
            try:
                cf = max(1, min(31, int("".join(ch for ch in ent_fech.get() if ch.isdigit()) or 25)))
            except Exception:
                cf = 25
            try:
                cv_d = max(1, min(31, int("".join(ch for ch in ent_venc.get() if ch.isdigit()) or 5)))
            except Exception:
                cv_d = 5
            sim_card = {"dia_fechamento": cf, "dia_vencimento": cv_d}
            today = datetime.date.today()
            calc_t = compute_card_invoice_dates(sim_card, today, ref_today=today)
            preview_lbl.configure(
                text=(
                    f"Simulação hoje ({today.strftime('%d/%m/%Y')}): "
                    f"entra na {calc_t['ciclo_label']} (compras até {calc_t['data_limite_compra_str']}) "
                    f"· Fecha {calc_t['data_fechamento'].strftime('%d/%m/%Y')} "
                    f"· Vence {calc_t['data_vencimento_str']}"
                )
            )

        d0 = tk.Frame(r2, bg="#FFFFFF")
        d0.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        tk.Label(d0, text="Dia Fechamento *", font=_get_font(8.8, "bold"), fg=TEXT_MAIN, bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        ent_fech = _RoundedEntry(
            d0,
            placeholder="Ex.: 25",
            initial=str((card or {}).get("dia_fechamento") or ""),
            height=36,
            radius=8,
            on_change=_update_preview,
        )
        ent_fech.pack(fill="x")

        d1 = tk.Frame(r2, bg="#FFFFFF")
        d1.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        tk.Label(d1, text="Dia Vencimento *", font=_get_font(8.8, "bold"), fg=TEXT_MAIN, bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        ent_venc = _RoundedEntry(
            d1,
            placeholder="Ex.: 5",
            initial=str((card or {}).get("dia_vencimento") or ""),
            height=36,
            radius=8,
            on_change=_update_preview,
        )
        ent_venc.pack(fill="x")

        d2 = tk.Frame(r2, bg="#FFFFFF")
        d2.grid(row=0, column=2, sticky="ew")
        lim_init = ""
        if card and float(card.get("limite") or 0) > 0:
            lim_init = f"{float(card['limite']):.2f}".replace(".", ",")
        tk.Label(d2, text="Limite (R$)", font=_get_font(8.8, "bold"), fg=TEXT_MAIN, bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        ent_lim = _RoundedEntry(d2, placeholder="Opcional (ex.: 2000)", initial=lim_init, height=36, radius=8)
        ent_lim.pack(fill="x")

        # Linha 3: Cor do Cartão + Cartão Principal
        r3 = tk.Frame(body, bg="#FFFFFF")
        r3.pack(fill="x", pady=(0, 12))
        r3.columnconfigure(0, weight=6, uniform="cm_r3")
        r3.columnconfigure(1, weight=4, uniform="cm_r3")

        k0 = tk.Frame(r3, bg="#FFFFFF")
        k0.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        tk.Label(k0, text="Cor de identificação", font=_get_font(8.8, "bold"), fg=TEXT_MAIN, bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        sel_cor = _RoundedSelect(
            k0,
            options=CARD_CORES,
            selected_key=str((card or {}).get("cor") or CARD_CORES[0][0]),
            height=36,
            radius=8,
        )
        sel_cor.pack(fill="x")
        sels.append(sel_cor)

        k1 = tk.Frame(r3, bg="#FFFFFF")
        k1.grid(row=0, column=1, sticky="sw")
        btn_pri = _PillButton(
            k1,
            text="✓ Cartão Principal" if state["principal"] else "Definir como Principal",
            font=_get_font(8.8, "bold"),
            fg="#15803D" if state["principal"] else TEXT_MAIN,
            bg_hex="#DCFCE7" if state["principal"] else "#F8FAFC",
            hover_hex="#BBF7D0" if state["principal"] else "#E2E8F0",
            parent_bg="#FFFFFF",
            border_hex="#86EFAC" if state["principal"] else "#CBD5E1",
            radius=8,
            height=36,
            padx=12,
            command=lambda: _toggle_pri(),
        )
        btn_pri.pack(fill="x")

        def _toggle_pri():
            state["principal"] = not state["principal"]
            btn_pri.set_style(
                text="✓ Cartão Principal" if state["principal"] else "Definir como Principal",
                fg="#15803D" if state["principal"] else TEXT_MAIN,
                bg_hex="#DCFCE7" if state["principal"] else "#F8FAFC",
                hover_hex="#BBF7D0" if state["principal"] else "#E2E8F0",
                border_hex="#86EFAC" if state["principal"] else "#CBD5E1",
            )

        preview_lbl.pack(fill="x", pady=(2, 8))
        _update_preview()

        err_lbl = tk.Label(body, text="", font=_get_font(8.6, "semibold"), fg=DANGER, bg="#FFFFFF", anchor="w")
        err_lbl.pack(fill="x")

        foot = tk.Frame(dlg, bg=SCREEN_BG)
        foot.pack(side="bottom", fill="x", padx=20, pady=(0, 16))

        def _do_save(_=None):
            nm = ent_nome.get().strip()
            if not nm:
                err_lbl.configure(text="Informe o nome do cartão (ex.: Nubank, Itaú).")
                ent_nome.focus_input()
                return
            try:
                cf_val = int("".join(ch for ch in ent_fech.get() if ch.isdigit()) or 0)
            except Exception:
                cf_val = 0
            try:
                cv_val = int("".join(ch for ch in ent_venc.get() if ch.isdigit()) or 0)
            except Exception:
                cv_val = 0
            if not (1 <= cf_val <= 31):
                err_lbl.configure(text="Informe o dia de fechamento entre 1 e 31.")
                ent_fech.focus_input()
                return
            if not (1 <= cv_val <= 31):
                err_lbl.configure(text="Informe o dia de vencimento entre 1 e 31.")
                ent_venc.focus_input()
                return

            saved_c = save_cartao({
                "id": (card or {}).get("id") or 0,
                "nome": nm,
                "bandeira": sel_band.get() or "Mastercard",
                "ultimos_4": ent_u4.get().strip(),
                "dia_fechamento": cf_val,
                "dia_vencimento": cv_val,
                "limite": _parse_money(ent_lim.get()),
                "cor": sel_cor.get() or "#0B1B33",
                "principal": state["principal"],
                "ativo": True,
            })
            self._selected_card_id = int(saved_c["id"])
            _close()

            sm_after = summarize_carteira_cards()
            unlinked_after = sm_after.get("unlinked_entries") or []
            if unlinked_after and saved_c.get("principal"):
                u_tot_s = format_brl(sm_after.get("unlinked_total") or 0.0)
                if messagebox.askyesno(
                    "Vincular Lançamentos no Crédito",
                    f"Existem {len(unlinked_after)} compra(s)/despesa(s) no crédito sem cartão vinculado ({u_tot_s}).\n\n"
                    f"Deseja vincular agora ao cartão {format_cartao_label(saved_c)} para atualizar as datas de vencimento nas Finanças?",
                    parent=self.winfo_toplevel(),
                ):
                    assign_card_to_unlinked_credit_entries(int(saved_c["id"]))

            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(f"Cartão {format_cartao_label(saved_c)} salvo na Carteira!")

        def _do_delete():
            if not is_edit:
                return
            if not messagebox.askyesno("Excluir Cartão", f"Remover o cartão {format_cartao_label(card)} da Carteira?", parent=dlg):
                return
            delete_cartao(card["id"])
            _close()
            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Cartão removido da Carteira.")

        if is_edit:
            _PillButton(
                foot,
                text="Excluir",
                font=_get_font(9.2, "semibold"),
                fg=DANGER,
                bg_hex="#FEF2F2",
                hover_hex="#FEE2E2",
                parent_bg=SCREEN_BG,
                border_hex="#FECACA",
                radius=9,
                height=38,
                padx=14,
                command=_do_delete,
            ).pack(side="left")

        _PillButton(
            foot,
            text="Salvar Cartão",
            font=_get_font(9.5, "bold"),
            fg="#FFFFFF",
            bg_hex=NAVY,
            hover_hex="#162B4E",
            parent_bg=SCREEN_BG,
            radius=9,
            height=38,
            padx=18,
            command=_do_save,
        ).pack(side="right")

        _PillButton(
            foot,
            text="Cancelar",
            font=_get_font(9.2, "semibold"),
            fg="#334155",
            bg_hex="#FFFFFF",
            hover_hex="#EFECE3",
            parent_bg=SCREEN_BG,
            border_hex="#CBD5E1",
            radius=9,
            height=38,
            padx=14,
            command=_close,
        ).pack(side="right", padx=(0, 8))

        dlg.after(30, ent_nome.focus_input)
        return dlg

    def close_active_popups(self) -> bool:
        return False

    def force_immediate_responsive_layout(self, fast_only: bool = False):
        for fc in self._fast_cards:
            if fc is not None and fc.winfo_exists() and hasattr(fc, "_fc_paint"):
                fc._fc_paint(fast=fast_only, force=not fast_only)
        if not fast_only:
            self._draw_cards_list()
            self._draw_detail_table()
        if hasattr(self, "_vp") and self._vp.winfo_exists():
            self._vp.refresh_scrollregion()
