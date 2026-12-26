"""
PDV - Ponto de Venda
Página: Central de Notificações e Lembretes do Dia
Agrupa automaticamente:
1. Despesas atrasadas (vencimento anterior a hoje com saldo em aberto)
2. Clientes em atraso (fiado vencido)
3. Clientes ativos que ainda não realizaram pedido no dia atual
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from PIL import Image, ImageTk

from components.page_header import HEADER_STYLE, StandardBackButton, get_header_font
from components.ui_primitives import (
    _CrispText,
    _FloatingCard,
    ViewportScroller,
    _get_box_pil_cached,
    _get_floating_9slice_master,
)
from data.notificacoes_db import (
    dismiss_cliente_hoje,
    get_notificacoes_snapshot,
    restore_all_muted,
    restore_dismissed_hoje,
    set_somente_padeiro,
    toggle_mute_cliente,
)
from pages.area_admin import (
    _PillButton,
    _ThinScrollbar,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
)
from pages.cadastro_produtos import _RoundedEntry

SCREEN_BG = "#F6F4ED"
NAVY = "#0B1B33"
GREEN_CTA = "#144D36"


def _fmt_brl(val: float) -> str:
    try:
        v = float(val or 0.0)
    except Exception:
        v = 0.0
    return "R$ {:,.2f}".format(abs(v)).replace(",", "X").replace(".", ",").replace("X", ".")


def _norm_q(s: str) -> str:
    import unicodedata
    return "".join(
        c for c in unicodedata.normalize("NFD", str(s or ""))
        if unicodedata.category(c) != "Mn"
    ).lower()


class _NotifKpiCard(tk.Canvas):
    """Card KPI leve em Canvas único (estilo Home): resize instantâneo e cantos arredondados."""

    def __init__(self, parent, title: str, value_color: str = NAVY, height: int = 92):
        super().__init__(parent, width=160, height=height, bg=SCREEN_BG, bd=0, highlightthickness=0)
        self._pad_x = 6
        self._pad_top = 4
        self._pad_bot = 8
        self._radius = 14
        self._alpha = 18
        self._title = title
        self._val_color = value_color
        self._val_txt = "0"
        self._sub_txt = ""
        self._last_sz = (0, 0)

        top_ref = self.winfo_toplevel()
        sh_key = (self._pad_x, self._pad_top, self._pad_bot, self._radius, self._alpha, SCREEN_BG)
        shared_c = getattr(top_ref, "_fc_shared_corners", None)
        if shared_c is None:
            shared_c = {}
            top_ref._fc_shared_corners = shared_c
        if sh_key not in shared_c:
            slices_init = _get_floating_9slice_master(
                self._pad_x, self._pad_top, self._pad_bot, self._radius, self._alpha, SCREEN_BG,
            )
            shared_c[sh_key] = {
                k: ImageTk.PhotoImage(slices_init[k], master=top_ref)
                for k in ("tl", "tr", "bl", "br")
            }
        self._slices = _get_floating_9slice_master(
            self._pad_x, self._pad_top, self._pad_bot, self._radius, self._alpha, SCREEN_BG,
        )
        self._corner_imgs = shared_c[sh_key]

        s = self._slices
        self._id_center = self.create_rectangle(0, 0, 1, 1, fill="#FFFFFF", outline="")
        self._top_ids = [(y, self.create_line(0, 0, 1, 0, fill=col, width=1)) for y, col in s["top_lines"]]
        self._bot_ids = [(y, self.create_line(0, 0, 1, 0, fill=col, width=1)) for y, col in s["bot_lines"]]
        self._left_ids = [(x, self.create_line(0, 0, 0, 1, fill=col, width=1)) for x, col in s["left_lines"]]
        self._right_ids = [(x, self.create_line(0, 0, 0, 1, fill=col, width=1)) for x, col in s["right_lines"]]
        self._id_tl = self.create_image(0, 0, image=self._corner_imgs["tl"], anchor="nw")
        self._id_tr = self.create_image(0, 0, image=self._corner_imgs["tr"], anchor="nw")
        self._id_bl = self.create_image(0, 0, image=self._corner_imgs["bl"], anchor="nw")
        self._id_br = self.create_image(0, 0, image=self._corner_imgs["br"], anchor="nw")

        tx = self._pad_x + 18
        self._id_title = self.create_text(tx, self._pad_top + 18, text=self._title, font=_get_font(8.8, "bold"), fill="#475569", anchor="w")
        self._id_val = self.create_text(tx, self._pad_top + 44, text="0", font=_get_font(17.5, "bold"), fill=self._val_color, anchor="w")
        self._id_sub = self.create_text(tx, self._pad_top + 66, text="", font=_get_font(8.4), fill="#64748B", anchor="w")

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

    def set_value(self, val_txt: str, sub_txt: str = "", val_color: str | None = None):
        self._val_txt = str(val_txt)
        self._sub_txt = str(sub_txt)
        if val_color is not None:
            self._val_color = val_color
        self.itemconfigure(self._id_val, text=self._val_txt, fill=self._val_color)
        self.itemconfigure(self._id_sub, text=self._sub_txt)


class _NotifItemCanvas(tk.Canvas):
    """Card de notificação em Canvas único com botões de ação nativos sem HWNDs extras."""

    def __init__(self, parent, item: dict, actions: list[dict], width: int = 900):
        self._item = item
        self._actions = actions
        self._h = 84
        self._last_w = 0
        self._refs: list = []
        self._btns_meta: list[dict] = []
        self._hov_btn: int | None = None
        super().__init__(parent, width=max(320, width), height=self._h, bg="#FFFFFF", bd=0, highlightthickness=0)
        self.bind("<Configure>", self._on_cfg)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self._paint(max(320, width))

    def _on_cfg(self, e):
        w = int(e.width or 0)
        if w >= 240 and w != self._last_w:
            self._paint(w)

    def _kind_palette(self, kind: str) -> tuple[str, str, str, str]:
        if kind == "despesa_atrasada":
            return ("#DC2626", "#FEE2E2", "#FECACA", "#991B1B")
        if kind == "cliente_atraso":
            return ("#EA580C", "#FFEDD5", "#FED7AA", "#9A3412")
        return ("#D97706", "#FEF3C7", "#FDE68A", "#92400E")

    def _paint(self, w: int):
        self._last_w = w
        self.delete("all")
        self._refs.clear()
        self._btns_meta.clear()
        h = self._h

        top_ref = self.winfo_toplevel()
        card_img = _make_box_img(
            w, h, 11, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E4DFD3"), border_px=1.0, master=top_ref,
        )
        self._refs.append(card_img)
        self.create_image(0, 0, image=card_img, anchor="nw")

        accent_c, b_bg, b_bd, b_fg = self._kind_palette(self._item.get("kind", ""))
        # Faixa indicadora esquerda arredondada dentro do card
        stripe_img = _make_box_img(5, h - 18, 2, _hex_to_rgba(accent_c), master=top_ref)
        self._refs.append(stripe_img)
        self.create_image(10, 9, image=stripe_img, anchor="nw")

        # Calcula largura ocupada pelos botões à direita
        f_btn = _get_font(8.6, "semibold")
        f_obj = tkfont.Font(font=f_btn, root=self)
        bx_cursor = w - 14
        btn_rects = []
        for idx in range(len(self._actions) - 1, -1, -1):
            act = self._actions[idx]
            lbl = str(act["label"])
            bw = max(84, int(f_obj.measure(lbl)) + 24)
            bh = 30
            x2 = bx_cursor
            x1 = x2 - bw
            y1 = (h - bh) // 2
            y2 = y1 + bh
            btn_rects.append((idx, act, x1, y1, x2, y2, bw, bh))
            bx_cursor = x1 - 8
        btn_rects.reverse()

        val = float(self._item.get("valor") or 0.0)
        val_right_x = bx_cursor - 6
        if val > 0.009:
            val_txt = _fmt_brl(val)
            self.create_text(val_right_x, h / 2.0, text=val_txt, font=_get_font(12.2, "bold"), fill=b_fg, anchor="e")
            text_max_x = val_right_x - 108
        else:
            text_max_x = val_right_x - 12

        # Pill de categoria + título na linha superior
        badge_txt = str(self._item.get("badge") or "")
        f_badge = _get_font(7.8, "bold")
        bw_tag = max(92, int(tkfont.Font(font=f_badge, root=self).measure(badge_txt)) + 16)
        badge_img = _make_box_img(bw_tag, 20, 9, _hex_to_rgba(b_bg), _hex_to_rgba(b_bd), 1.0, master=top_ref)
        self._refs.append(badge_img)
        self.create_image(24, 15, image=badge_img, anchor="nw")
        self.create_text(24 + bw_tag / 2.0, 25, text=badge_txt, font=f_badge, fill=b_fg, anchor="center")

        title_x = 24 + bw_tag + 10
        avail_title_w = max(80, text_max_x - title_x)
        title_txt = str(self._item.get("titulo") or "")
        f_title = _get_font(10.6, "bold")
        f_t_obj = tkfont.Font(font=f_title, root=self)
        if f_t_obj.measure(title_txt) > avail_title_w:
            while len(title_txt) > 4 and f_t_obj.measure(title_txt + "…") > avail_title_w:
                title_txt = title_txt[:-1]
            title_txt += "…"
        self.create_text(title_x, 25, text=title_txt, font=f_title, fill="#0F172A", anchor="w")

        # Subtítulo e detalhe
        sub_txt = str(self._item.get("subtitulo") or "")
        det_txt = str(self._item.get("detalhe") or "")
        line2 = sub_txt if not det_txt else f"{sub_txt}  •  {det_txt}"
        avail_sub_w = max(120, text_max_x - 24)
        f_sub = _get_font(8.8)
        f_s_obj = tkfont.Font(font=f_sub, root=self)
        if f_s_obj.measure(line2) > avail_sub_w:
            while len(line2) > 6 and f_s_obj.measure(line2 + "…") > avail_sub_w:
                line2 = line2[:-1]
            line2 += "…"
        self.create_text(24, 54, text=line2, font=f_sub, fill="#475569", anchor="w")

        # Botões desenhados na camada Canvas
        for idx, act, x1, y1, x2, y2, bw, bh in btn_rects:
            is_prim = bool(act.get("primary"))
            bg_norm = act.get("bg", GREEN_CTA if is_prim else "#FFFFFF")
            bg_hov = act.get("hover", "#0F3D2B" if is_prim else "#F1F5F9")
            fg_col = act.get("fg", "#FFFFFF" if is_prim else "#334155")
            bd_col = None if is_prim else act.get("border", "#CBD5E1")
            img_n = _make_box_img(bw, bh, 8, _hex_to_rgba(bg_norm), _hex_to_rgba(bd_col) if bd_col else None, 1.0 if bd_col else 0.0, master=top_ref)
            img_h = _make_box_img(bw, bh, 8, _hex_to_rgba(bg_hov), _hex_to_rgba(bd_col) if bd_col else None, 1.0 if bd_col else 0.0, master=top_ref)
            self._refs.extend((img_n, img_h))
            bg_id = self.create_image(x1, y1, image=img_n, anchor="nw")
            self.create_text((x1 + x2) / 2.0, (y1 + y2) / 2.0, text=act["label"], font=f_btn, fill=fg_col, anchor="center")
            self._btns_meta.append({
                "idx": idx, "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                "bg_id": bg_id, "img_n": img_n, "img_h": img_h, "cb": act["command"],
            })

    def _hit_btn(self, x: int, y: int) -> int | None:
        for bm in self._btns_meta:
            if bm["x1"] <= x <= bm["x2"] and bm["y1"] <= y <= bm["y2"]:
                return bm["idx"]
        return None

    def _on_motion(self, e):
        hit = self._hit_btn(e.x, e.y)
        if hit == self._hov_btn:
            return
        if self._hov_btn is not None:
            for bm in self._btns_meta:
                if bm["idx"] == self._hov_btn:
                    self.itemconfigure(bm["bg_id"], image=bm["img_n"])
        self._hov_btn = hit
        if hit is not None:
            for bm in self._btns_meta:
                if bm["idx"] == hit:
                    self.itemconfigure(bm["bg_id"], image=bm["img_h"])
            self.configure(cursor="hand2")
        else:
            self.configure(cursor="")

    def _on_leave(self, _e=None):
        if self._hov_btn is not None:
            for bm in self._btns_meta:
                if bm["idx"] == self._hov_btn:
                    self.itemconfigure(bm["bg_id"], image=bm["img_n"])
            self._hov_btn = None
        self.configure(cursor="")

    def _on_click(self, e):
        hit = self._hit_btn(e.x, e.y)
        if hit is None:
            return
        for bm in self._btns_meta:
            if bm["idx"] == hit and callable(bm["cb"]):
                bm["cb"]()
                return


class NotificacoesPage(tk.Frame):
    """Central de Notificações e Lembretes Diários acessada pelo menu lateral."""

    def __init__(self, parent, navigate_callback=None, app=None):
        super().__init__(parent, bg=SCREEN_BG, bd=0, highlightthickness=0)
        self._nav = navigate_callback
        self._app = app
        self._return_to = "home"
        self._filter_kind = "todas"
        self._search_q = ""
        self._snapshot: dict = {}
        self._filter_pills: dict[str, _PillButton] = {}
        self._build_ui()
        self.refresh_data()

    def set_return_to(self, target: str):
        self._return_to = target or "home"

    def _build_ui(self):
        # 1. Cabeçalho padrão
        hdr = tk.Frame(self, bg=HEADER_STYLE["bg"], height=HEADER_STYLE["height"])
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)

        self._btn_back = StandardBackButton(hdr, command=self._on_back)
        self._btn_back.pack(side="left", fill="y", padx=(8, 0))
        tk.Frame(hdr, bg=HEADER_STYLE["divider"], width=1, height=22).pack(side="left", padx=(10, 14))
        tk.Label(
            hdr,
            text="Notificações e Lembretes",
            font=get_header_font(12.2, "bold"),
            fg=HEADER_STYLE["title_fg"],
            bg=HEADER_STYLE["bg"],
        ).pack(side="left")

        hdr_r = tk.Frame(hdr, bg=HEADER_STYLE["bg"])
        hdr_r.pack(side="right", padx=16)

        self._btn_restore = _PillButton(
            hdr_r,
            text="Reexibir dispensados",
            font=_get_font(8.8, "semibold"),
            fg="#334155",
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg=HEADER_STYLE["bg"],
            border_hex="#CBD5E1",
            radius=9,
            height=30,
            padx=12,
            command=self._on_restore_all,
        )

        self._btn_refresh = _PillButton(
            hdr_r,
            text="Atualizar",
            font=_get_font(9.0, "bold"),
            fg="#FFFFFF",
            bg_hex=GREEN_CTA,
            hover_hex="#0F3D2B",
            parent_bg=HEADER_STYLE["bg"],
            radius=9,
            height=30,
            padx=14,
            command=self.refresh_data,
        )
        self._btn_refresh.pack(side="right")

        tk.Frame(self, bg=HEADER_STYLE["divider"], height=1).pack(side="top", fill="x")

        # 2. Área principal rolável
        outer = tk.Frame(self, bg=SCREEN_BG)
        outer.pack(side="top", fill="both", expand=True)

        self._sb = _ThinScrollbar(outer, bg=SCREEN_BG, width=9)
        self._sc = ViewportScroller(outer, bg=SCREEN_BG)
        self._sb.pack(side="right", fill="y", padx=(0, 3), pady=6)
        self._sc.pack(side="left", fill="both", expand=True)
        self._sc.configure(yscrollcommand=self._sb.set)
        self._sb._cmd = self._sc.yview

        body = self._sc.body

        def _mw(e):
            if hasattr(self._sc, "scroll_wheel"):
                self._sc.scroll_wheel(e, step_scale=0.45, sync_idle=False)

        self.bind("<MouseWheel>", _mw)
        body.bind("<MouseWheel>", _mw)

        wrap = tk.Frame(body, bg=SCREEN_BG)
        wrap.pack(fill="both", expand=True, padx=14, pady=(10, 18))
        wrap.bind("<MouseWheel>", _mw)

        # ── KPI Strip (4 cards) ──────────────────────────────────────────────
        kpi_row = tk.Frame(wrap, bg=SCREEN_BG)
        kpi_row.pack(fill="x", pady=(0, 8))
        for col_i in range(4):
            kpi_row.columnconfigure(col_i, weight=1, uniform="nkpi")

        self._kpi_total = _NotifKpiCard(kpi_row, "TOTAL DE ALERTAS", NAVY)
        self._kpi_total.grid(row=0, column=0, sticky="nsew")

        self._kpi_sem_ped = _NotifKpiCard(kpi_row, "NÃO PEDIRAM HOJE", "#B45309")
        self._kpi_sem_ped.grid(row=0, column=1, sticky="nsew")

        self._kpi_desp = _NotifKpiCard(kpi_row, "DESPESAS ATRASADAS", "#DC2626")
        self._kpi_desp.grid(row=0, column=2, sticky="nsew")

        self._kpi_cli = _NotifKpiCard(kpi_row, "CLIENTES EM ATRASO", "#991B1B")
        self._kpi_cli.grid(row=0, column=3, sticky="nsew")

        # ── Card principal de Filtros + Lista ────────────────────────────────
        self._list_fc = _FloatingCard(wrap, pad_x=6, pad_top=4, pad_bot=10, radius=14, alpha=20, screen_bg=SCREEN_BG)
        self._list_fc.configure(height=280)
        self._list_fc.pack(fill="x", pady=(0, 6))
        lin = self._list_fc.body

        top_bar = tk.Frame(lin, bg="#FFFFFF")
        top_bar.pack(fill="x", padx=18, pady=(14, 10))

        pills_l = tk.Frame(top_bar, bg="#FFFFFF")
        pills_l.pack(side="left", fill="x", expand=True)

        pill_specs = [
            ("todas", "Todas"),
            ("cliente_sem_pedido_hoje", "Não pediram hoje"),
            ("despesa_atrasada", "Despesas atrasadas"),
            ("cliente_atraso", "Clientes em atraso"),
        ]
        for fk, flbl in pill_specs:
            pb = _PillButton(
                pills_l,
                text=flbl,
                font=_get_font(9.0, "semibold"),
                fg="#FFFFFF" if fk == "todas" else "#334155",
                bg_hex=NAVY if fk == "todas" else "#FAF8F4",
                hover_hex="#162B4E" if fk == "todas" else "#EFECE3",
                parent_bg="#FFFFFF",
                border_hex=None if fk == "todas" else "#DDD8CE",
                radius=15,
                height=32,
                padx=13,
                command=lambda k=fk: self._set_filter(k),
            )
            pb.pack(side="left", padx=(0, 6))
            self._filter_pills[fk] = pb

        ctrl_r = tk.Frame(top_bar, bg="#FFFFFF")
        ctrl_r.pack(side="right")

        self._btn_padeiro = _PillButton(
            ctrl_r,
            text="Filtro: Todos ativos",
            font=_get_font(8.8, "semibold"),
            fg="#1E293B",
            bg_hex="#FAF8F4",
            hover_hex="#EFECE3",
            parent_bg="#FFFFFF",
            border_hex="#DDD8CE",
            radius=9,
            height=34,
            padx=12,
            command=self._toggle_somente_padeiro,
        )
        self._btn_padeiro.pack(side="left", padx=(0, 10))

        self._inp_busca = _RoundedEntry(
            ctrl_r,
            placeholder="Buscar cliente ou despesa...",
            height=34,
            radius=9,
            bg_outer="#FFFFFF",
            on_change=self._on_search_change,
        )
        self._inp_busca.configure(width=230)
        self._inp_busca.pack(side="left")

        tk.Frame(lin, bg="#E5E0D5", height=1).pack(fill="x", padx=18)

        self._items_holder = tk.Frame(lin, bg="#FFFFFF")
        self._items_holder.pack(fill="x", padx=18, pady=(12, 14))
        self._items_holder.bind("<MouseWheel>", _mw)

    def _on_back(self):
        if self._nav:
            self._nav(self._return_to or "home")

    def _set_filter(self, kind: str):
        self._filter_kind = kind
        self._paint_filter_pills()
        self._render_list()

    def _on_search_change(self, val: str):
        self._search_q = _norm_q(val)
        self._render_list()

    def _toggle_somente_padeiro(self):
        cur = bool((self._snapshot.get("config") or {}).get("somente_padeiro"))
        set_somente_padeiro(not cur)
        self.refresh_data()

    def _on_restore_all(self):
        restore_dismissed_hoje()
        restore_all_muted()
        self.refresh_data()
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast("Lembretes restaurados para hoje!")

    def _paint_filter_pills(self):
        cnts = (self._snapshot or {}).get("counts") or {}
        labels_map = {
            "todas": f"Todas ({cnts.get('total', 0)})",
            "cliente_sem_pedido_hoje": f"Não pediram hoje ({cnts.get('cliente_sem_pedido_hoje', 0)})",
            "despesa_atrasada": f"Despesas atrasadas ({cnts.get('despesa_atrasada', 0)})",
            "cliente_atraso": f"Clientes em atraso ({cnts.get('cliente_atraso', 0)})",
        }
        for fk, pb in self._filter_pills.items():
            act = (self._filter_kind == fk)
            pb.set_style(
                text=labels_map.get(fk, fk),
                fg="#FFFFFF" if act else "#334155",
                bg_hex=NAVY if act else "#FAF8F4",
                hover_hex="#162B4E" if act else "#EFECE3",
                border_hex=None if act else "#DDD8CE",
            )

    def refresh_data(self):
        snap = get_notificacoes_snapshot()
        self._snapshot = snap
        cnts = snap.get("counts") or {}
        tots = snap.get("totals") or {}
        cfg = snap.get("config") or {}

        tot_alertas = int(cnts.get("total") or 0)
        sem_ped = int(cnts.get("cliente_sem_pedido_hoje") or 0)
        ja_ped = int(cnts.get("ordered_today") or 0)
        desp_q = int(cnts.get("despesa_atrasada") or 0)
        desp_v = float(tots.get("despesa_atrasada_val") or 0.0)
        cli_q = int(cnts.get("cliente_atraso") or 0)
        cli_v = float(tots.get("cliente_atraso_val") or 0.0)
        extra_ocultos = int(cnts.get("dismissed_today") or 0) + int(cnts.get("muted") or 0)

        self._kpi_total.set_value(str(tot_alertas), "Pendências ativas no momento" if tot_alertas else "Tudo em dia no momento")
        self._kpi_sem_ped.set_value(str(sem_ped), f"{ja_ped} já {'pediu' if ja_ped == 1 else 'pediram'} hoje")
        self._kpi_desp.set_value(str(desp_q), f"Em aberto: {_fmt_brl(desp_v)}" if desp_q else "Nenhuma conta vencida")
        self._kpi_cli.set_value(str(cli_q), f"Débito atrasado: {_fmt_brl(cli_v)}" if cli_q else "Nenhum cliente atrasado")

        only_pad = bool(cfg.get("somente_padeiro"))
        self._btn_padeiro.set_style(
            text="Filtro: Somente Padeiros" if only_pad else "Filtro: Todos ativos",
            fg=GREEN_CTA if only_pad else "#1E293B",
            bg_hex="#E4EDE7" if only_pad else "#FAF8F4",
            hover_hex="#D6E6DC" if only_pad else "#EFECE3",
            border_hex=GREEN_CTA if only_pad else "#DDD8CE",
        )

        if extra_ocultos > 0:
            if not self._btn_restore.winfo_manager():
                self._btn_restore.pack(side="right", padx=(0, 8), before=self._btn_refresh)
        else:
            if self._btn_restore.winfo_manager():
                self._btn_restore.pack_forget()

        if self._app and hasattr(self._app, "sidebar") and self._app.sidebar:
            self._app.sidebar.set_notif_count(tot_alertas)

        self._paint_filter_pills()
        self._render_list()

    def _actions_for_item(self, item: dict) -> list[dict]:
        kind = item.get("kind")
        if kind == "despesa_atrasada":
            return [{
                "label": "Ir para Finanças",
                "primary": True,
                "command": lambda: self._nav("admin_financas") if self._nav else None,
            }]
        if kind == "cliente_atraso":
            return [{
                "label": "Ver Cliente",
                "primary": True,
                "command": lambda it=item: self._open_cliente_resumo(it),
            }]
        # cliente_sem_pedido_hoje
        cid = item.get("cliente_id")
        cnome = str(item.get("cliente_nome") or "")
        return [
            {
                "label": "Fazer pedido",
                "primary": True,
                "command": lambda it=item: self._start_order_for_client(it),
            },
            {
                "label": "Dispensar hoje",
                "primary": False,
                "command": lambda i_id=cid, i_nm=cnome: self._dismiss_today(i_id, i_nm),
            },
            {
                "label": "Silenciar",
                "primary": False,
                "fg": "#64748B",
                "command": lambda i_id=cid, i_nm=cnome: self._mute_client(i_id, i_nm),
            },
        ]

    def _open_cliente_resumo(self, item: dict):
        if self._nav:
            self._nav("admin_resumo_clientes")

    def _start_order_for_client(self, item: dict):
        cli_obj = item.get("cliente_obj") or {
            "id": item.get("cliente_id"),
            "nome": item.get("cliente_nome") or "CONSUMIDOR FINAL - PADRÃO",
        }
        if self._app and hasattr(self._app, "_on_cliente_selected"):
            self._app._on_cliente_selected(cli_obj)
        if self._nav:
            self._nav("balcao")

    def _dismiss_today(self, cid, cnome: str):
        dismiss_cliente_hoje(cid, cnome)
        self.refresh_data()
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(f"Lembrete de {cnome} dispensado por hoje.")

    def _mute_client(self, cid, cnome: str):
        toggle_mute_cliente(cid, cnome, mute=True)
        self.refresh_data()
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(f"{cnome} silenciado dos lembretes diários.")

    def _render_list(self):
        for ch in self._items_holder.winfo_children():
            ch.destroy()

        items = list((self._snapshot or {}).get("items") or [])
        if self._filter_kind != "todas":
            items = [x for x in items if x.get("kind") == self._filter_kind]
        if self._search_q:
            q = self._search_q
            items = [
                x for x in items
                if q in _norm_q(x.get("titulo"))
                or q in _norm_q(x.get("subtitulo"))
                or q in _norm_q(x.get("detalhe"))
                or q in _norm_q(x.get("badge"))
            ]

        if not items:
            emp = tk.Frame(self._items_holder, bg="#FAF8F4", highlightbackground="#E4DFD3", highlightthickness=1, height=110)
            emp.pack(fill="x", pady=6)
            emp.pack_propagate(False)
            _CrispText(
                emp,
                text="Nenhuma notificação pendente neste filtro.",
                font=_get_font(10.5, "semibold"),
                fg="#475569",
                bg="#FAF8F4",
            ).place(relx=0.5, rely=0.44, anchor="center")
            _CrispText(
                emp,
                text="Todas as despesas, contas em aberto e pedidos do dia estão acompanhados.",
                font=_get_font(9.0),
                fg="#64748B",
                bg="#FAF8F4",
            ).place(relx=0.5, rely=0.66, anchor="center")
            if getattr(self, "_list_fc", None) is not None:
                self._list_fc.configure(height=240)
            return

        w_est = max(620, int(self._items_holder.winfo_width() or 920))
        for item in items:
            card = _NotifItemCanvas(self._items_holder, item=item, actions=self._actions_for_item(item), width=w_est)
            card.pack(fill="x", pady=(0, 8))
            card.bind("<MouseWheel>", lambda e: self._sc.scroll_wheel(e, step_scale=0.45, sync_idle=False) if hasattr(self._sc, "scroll_wheel") else None)
        if getattr(self, "_list_fc", None) is not None:
            card_tot_h = len(items) * 92
            self._list_fc.configure(height=max(240, 128 + card_tot_h))
