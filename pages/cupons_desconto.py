"""
PDV - Ponto de Venda
Tela: Cupons de Desconto (KPIs, Cupons Cadastrados, busca, + Novo Cupom, Editar, Ativar/Desativar e Excluir)
Visual limpo com cards brancos flutuantes sem bordas, sombras transparentes 4x BOX e texto ClearType.
"""

import math
import re
import tkinter as tk
import tkinter.font as tkfont
import unicodedata

from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from components.ui_primitives import create_modal_scrim
from data.clientes_db import get_all_clientes
from data.produtos_db import get_all_produtos
from data.cupons_db import (
    add_cupom_regra,
    delete_cupom,
    delete_cupom_regra,
    get_all_cupom_regras,
    get_all_cupons,
    save_cupom,
)
from pages.area_admin import (
    _CrispText,
    _FloatingCard,
    _PillButton,
    _ThinScrollbar,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _make_box_pil,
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
from pages.insumos_cadastrados import (
    reveal_rounded_modal,
    show_app_toast,
    show_confirm_dialog,
)
from pages.resumo_clientes import _format_brl


_EMERALD_ACCENT = "#14532D"
_EMERALD_HOVER = "#166534"


def _make_dashed_box_img(
    w: int,
    h: int,
    radius: int,
    fill_rgba: tuple[int, int, int, int],
    dash_rgba: tuple[int, int, int, int],
    dash_len: float = 5.0,
    gap_len: float = 4.0,
    master=None,
):
    """Gera retângulo arredondado 4x com borda tracejada nítida via downscale BOX."""
    sc = 4
    iw, ih = max(8, int(w)), max(8, int(h))
    W, H = iw * sc, ih * sc
    rad = max(2, min(int(round(radius * sc)), min(W, H) // 2 - 2))
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=fill_rgba)

    # Amostra pontos ao longo do perímetro do retângulo arredondado a cada 1px (1x = 4 subpixels)
    x0, y0, x1, y1 = 2.0, 2.0, float(W - 3), float(H - 3)
    r = float(rad - 2)
    pts: list[tuple[float, float]] = []

    def _add_line(ax, ay, bx, by):
        dist = math.hypot(bx - ax, by - ay)
        steps = max(1, int(dist / 2.0))
        for k in range(steps):
            t = k / steps
            pts.append((ax + (bx - ax) * t, ay + (by - ay) * t))

    def _add_arc(cx, cy, a_start, a_end):
        arc_len = abs(a_end - a_start) * r
        steps = max(2, int(arc_len / 2.0))
        for k in range(steps):
            ang = a_start + (a_end - a_start) * (k / steps)
            pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))

    _add_line(x0 + r, y0, x1 - r, y0)
    _add_arc(x1 - r, y0 + r, -math.pi / 2, 0.0)
    _add_line(x1, y0 + r, x1, y1 - r)
    _add_arc(x1 - r, y1 - r, 0.0, math.pi / 2)
    _add_line(x1 - r, y1, x0 + r, y1)
    _add_arc(x0 + r, y1 - r, math.pi / 2, math.pi)
    _add_line(x0, y1 - r, x0, y0 + r)
    _add_arc(x0 + r, y0 + r, math.pi, 1.5 * math.pi)

    dl = dash_len * sc
    gl = gap_len * sc
    cycle = dl + gl
    acc = 0.0
    bw = sc
    for i in range(len(pts)):
        p1 = pts[i]
        p2 = pts[(i + 1) % len(pts)]
        seg = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if (acc % cycle) < dl:
            d.line([p1, p2], fill=dash_rgba, width=bw)
        acc += seg

    return ImageTk.PhotoImage(im.resize((iw, ih), Image.Resampling.BOX), master=master)


def _norm_text(s: str) -> str:
    txt = str(s or "").strip()
    if not txt:
        return ""
    return "".join(
        ch for ch in unicodedata.normalize("NFD", txt)
        if unicodedata.category(ch) != "Mn"
    ).lower()


def _format_tipo_desconto(c: dict) -> str:
    tipo = str(c.get("tipo") or "Percentual (%)")
    val = float(c.get("valor") or 0.0)
    if "Percentual" in tipo:
        pct_s = _format_qty_num(val)
        return f"Percentual ({pct_s}%)"
    return f"Valor Fixo ({_format_brl(val)})"


class CuponsDescontoView(tk.Frame):
    """Subtela 'Cupons de Desconto' dentro da Área Administrativa."""

    def __init__(self, parent, admin_page, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._all_cupons: list[dict] = []
        self._filtered: list[dict] = []
        self._search_term: str = ""

        self._hover_row: int | None = None
        self._hover_btn: int | None = None
        self._box_cache: dict = {}
        self._row_hits: list = []
        self._last_cv_w = 0

        self._action_pop = None
        self._action_bind_id = None

        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        wrap = tk.Frame(self, bg=self._screen_bg)
        wrap.pack(fill="both", expand=True, padx=12, pady=(8, 12))

        # ── 1. Linha dos 3 Cards KPI Flutuantes ───────────────────────────────
        kpi_row = tk.Frame(wrap, bg=self._screen_bg)
        kpi_row.pack(side="top", fill="x", pady=(0, 8))
        kpi_row.columnconfigure((0, 1, 2), weight=1, uniform="cup_kpi")

        self._kpi_widgets = []
        kpi_defs = (
            ("Cupons Ativos", "0", "0 cadastrados no total"),
            ("Usos Registrados", "0", "resgates acumulados"),
            ("Desconto Concedido", "R$ 0,00", "acumulado em vendas com cupom"),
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

        # ── 2. Card Principal: Cupons Cadastrados ─────────────────────────────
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

        toolbar = tk.Frame(self._card, bg="#FFFFFF", height=54)
        toolbar.pack(side="top", fill="x", padx=18)
        toolbar.pack_propagate(False)

        left_tb = tk.Frame(toolbar, bg="#FFFFFF")
        left_tb.pack(side="left", fill="y")
        _CrispText(
            left_tb,
            text="Cupons Cadastrados",
            font=_get_font(12, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(side="left", pady=14)

        self._pill_count_cv = tk.Canvas(left_tb, width=82, height=24, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._pill_count_cv.pack(side="left", padx=(10, 0), pady=15)

        right_tb = tk.Frame(toolbar, bg="#FFFFFF")
        right_tb.pack(side="right", fill="y")

        self._inp_search = _RoundedEntry(
            right_tb,
            placeholder="Buscar código, categoria, desconto, validade ou status",
            height=34,
            width=260,
            radius=8,
            bg_outer="#FFFFFF",
            on_change=self._on_search_change,
        )
        self._inp_search.pack(side="right", pady=10)

        tk.Frame(self._card, bg="#EEF2F6", height=1).pack(side="top", fill="x", padx=18)

        self._tbl_hdr_cv = tk.Canvas(self._card, height=38, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._tbl_hdr_cv.pack(side="top", fill="x", padx=18)
        self._tbl_hdr_cv.bind("<Configure>", lambda _e: self._draw_header_row())

        tk.Frame(self._card, bg="#E2E8F0", height=1).pack(side="top", fill="x", padx=18)

        body_wrap = tk.Frame(self._card, bg="#FFFFFF")
        body_wrap.pack(side="top", fill="both", expand=True, padx=18, pady=(0, 8))

        self._sb = _ThinScrollbar(body_wrap, bg="#FFFFFF", width=9)
        self._sb.pack(side="right", fill="y", pady=4)

        self._tbl_cv = tk.Canvas(body_wrap, bg="#FFFFFF", bd=0, highlightthickness=0)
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
        txt = f"{count} cupom" if count == 1 else f"{count} cupons"
        pw = max(68, len(txt) * 7 + 18)
        cv = self._pill_count_cv
        cv.configure(width=pw, height=24)
        cv.delete("all")
        img = self._get_box(("cnt_pill", pw), pw, 24, 12, "#F1F5F9", None, 0)
        cv.create_image(0, 0, image=img, anchor="nw")
        cv.create_text(pw / 2.0, 11.5, text=txt, font=_get_font(8.8, "semibold"), fill="#475569", anchor="center")

    def _update_kpis(self):
        tot = len(self._all_cupons)
        ativos = sum(1 for c in self._all_cupons if c.get("ativo", True))
        usos = sum(int(c.get("usos") or 0) for c in self._all_cupons)
        desc = sum(float(c.get("descontado") or 0.0) for c in self._all_cupons)

        cad_txt = f"{tot} cadastrado no total" if tot == 1 else f"{tot} cadastrados no total"
        self._kpi_widgets[0][0].set_style(text=str(ativos))
        self._kpi_widgets[0][1].set_style(text=cad_txt)
        self._kpi_widgets[1][0].set_style(text=str(usos))
        self._kpi_widgets[1][1].set_style(text="resgates acumulados")
        self._kpi_widgets[2][0].set_style(text=_format_brl(desc))
        self._kpi_widgets[2][1].set_style(text="acumulado em vendas com cupom")

    def refresh_data(self):
        self._all_cupons = get_all_cupons(force_reload=True)
        self._update_kpis()
        self._apply_filter()

    def _on_search_change(self, txt: str):
        clean = str(txt or "").strip()
        if clean == self._search_term:
            return
        self._search_term = clean
        self._apply_filter()

    def _apply_filter(self):
        q = _norm_text(self._search_term)
        if not q:
            self._filtered = list(self._all_cupons)
        else:
            out = []
            for c in self._all_cupons:
                st_txt = "ativo" if c.get("ativo", True) else "inativo"
                hay = _norm_text(
                    f"{c.get('codigo', '')} {c.get('categoria', '')} {_format_tipo_desconto(c)} {c.get('validade', '')} {st_txt}"
                )
                if q in hay:
                    out.append(c)
            self._filtered = out

        self._update_count_pill(len(self._filtered))
        self._hover_row = None
        self._hover_btn = None
        self._draw_rows()
        self._tbl_cv.yview_moveto(0.0)

    def _col_positions(self, cw: int):
        x_cod = 16
        x_cat = int(cw * 0.215)
        x_tip = int(cw * 0.440)
        x_val = int(cw * 0.590)
        x_des = int(cw * 0.750)
        x_sta = int(cw * 0.855)
        x_act = cw - 16
        return x_cod, x_cat, x_tip, x_val, x_des, x_sta, x_act

    def _clip_text_px(self, txt: str, font_obj, max_px: int) -> str:
        s = str(txt or "")
        if max_px <= 16 or font_obj.measure(s) <= max_px:
            return s
        ell = "…"
        lo, hi = 0, len(s)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if font_obj.measure(s[:mid] + ell) <= max_px:
                lo = mid
            else:
                hi = mid - 1
        return (s[:lo].rstrip() + ell) if lo > 0 else ell

    def _draw_header_row(self):
        cv = self._tbl_hdr_cv
        cv.delete("all")
        cw = int(cv.winfo_width() or 1100)
        if cw < 240:
            cw = 1100
        x_cod, x_cat, x_tip, x_val, x_des, x_sta, x_act = self._col_positions(cw)
        cy = 19
        f_hdr = _get_font(9.2, "semibold")
        cv.create_text(x_cod, cy, text="Código", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_cat, cy, text="Categoria", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_tip, cy, text="Tipo Desconto", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_val, cy, text="Validade", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_des, cy, text="Descontado", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_sta, cy, text="Status", font=f_hdr, fill="#64748B", anchor="w")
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
                text="Nenhum cupom encontrado.",
                font=_get_font(10.5), fill="#64748B", anchor="center",
            )
            return

        x_cod, x_cat, x_tip, x_val, x_des, x_sta, x_act = self._col_positions(cw)
        row_h = 54
        f_bold = _get_font(9.75, "bold")
        f_txt = _get_font(9.5)
        f_stat = _get_font(9.5, "semibold")
        f_act = _get_font(10, "bold")
        f_bold_m = tkfont.Font(font=f_bold, root=cv)
        f_txt_m = tkfont.Font(font=f_txt, root=cv)

        btn_w, btn_h = 34, 28
        bx1 = x_act - btn_w
        bx2 = x_act

        for idx, c in enumerate(self._filtered):
            y1 = idx * row_h
            y2 = y1 + row_h
            cy = (y1 + y2) // 2

            if self._hover_row == idx:
                cv.create_rectangle(4, y1 + 1, cw - 4, y2 - 1, fill="#F8FAFC", outline="")

            cod_str = str(c.get("codigo") or "").strip().upper()
            cat_str = str(c.get("categoria") or "Geral").strip()
            tip_str = _format_tipo_desconto(c)
            val_str = str(c.get("validade") or "7 dias (a partir de agora)").strip()
            des_str = _format_brl(float(c.get("descontado") or 0.0))
            is_ativo = bool(c.get("ativo", True))
            sta_str = "Ativo" if is_ativo else "Inativo"
            sta_col = "#0F766E" if is_ativo else "#B45309"

            cod_disp = self._clip_text_px(cod_str, f_bold_m, x_cat - x_cod - 12)
            cat_disp = self._clip_text_px(cat_str, f_txt_m, x_tip - x_cat - 12)
            val_disp = self._clip_text_px(val_str, f_txt_m, x_des - x_val - 12)

            cv.create_text(x_cod, cy, text=cod_disp, font=f_bold, fill="#0B1B33", anchor="w")
            cv.create_text(x_cat, cy, text=cat_disp, font=f_txt, fill="#334155", anchor="w")
            cv.create_text(x_tip, cy, text=tip_str, font=f_bold, fill="#0B1B33", anchor="w")
            cv.create_text(x_val, cy, text=val_disp, font=f_txt, fill="#334155", anchor="w")
            cv.create_text(x_des, cy, text=des_str, font=f_bold, fill="#0B1B33", anchor="w")
            cv.create_text(x_sta, cy, text=sta_str, font=f_stat, fill=sta_col, anchor="w")

            hov_b = (self._hover_btn == idx)
            b_bg = "#F1F5F9" if hov_b else "#FFFFFF"
            b_bd = "#94A3B8" if hov_b else "#CBD5E1"
            b_img = self._get_box(("btn_dots", btn_w, btn_h, b_bg, b_bd), btn_w, btn_h, 7, b_bg, b_bd, 1.0)
            by1 = cy - btn_h // 2
            by2 = by1 + btn_h
            cv.create_image(bx1, cy, image=b_img, anchor="w")
            cv.create_text((bx1 + bx2) / 2.0, cy - 1.0, text="•••", font=f_act, fill="#334155", anchor="center")

            self._row_hits.append((idx, y1, y2, bx1, by1, bx2, by2, c))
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
        for idx, y1, y2, bx1, by1, bx2, by2, cup in self._row_hits:
            if y1 <= cy <= y2:
                is_btn = (bx1 <= cx <= bx2 and by1 <= cy <= by2)
                return idx, is_btn, cup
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
        idx, is_btn, cup = self._hit_at(event)
        if is_btn and cup is not None:
            self._open_action_popover(idx, cup)
            return "break"

    def _on_tbl_double_click(self, event):
        _idx, is_btn, cup = self._hit_at(event)
        if is_btn:
            return "break"
        if cup is not None:
            self.open_cupom_modal(cup)

    def _on_mousewheel(self, event):
        try:
            lo, hi = self._tbl_cv.yview()
            if lo <= 0.0 and hi >= 1.0:
                return
            self._tbl_cv.yview_scroll(-1 * (event.delta // 120), "units")
        except Exception:
            pass

    def has_active_popups(self) -> bool:
        try:
            return self._action_pop is not None and self._action_pop.winfo_exists()
        except Exception:
            return False

    def close_active_popups(self) -> bool:
        closed = False
        if self._action_bind_id is not None:
            try:
                self.winfo_toplevel().unbind("<Button-1>", self._action_bind_id)
            except Exception:
                pass
            self._action_bind_id = None
        if self._action_pop is not None:
            sh = getattr(self._action_pop, "_layered_shadow", None)
            if sh is not None:
                sh.destroy()
            try:
                if self._action_pop.winfo_exists():
                    self._action_pop.destroy()
                    closed = True
            except Exception:
                pass
            self._action_pop = None
        return closed

    def _toggle_status(self, cup: dict):
        novo_ativo = not bool(cup.get("ativo", True))
        payload = dict(cup)
        payload["ativo"] = novo_ativo
        save_cupom(payload)
        self.refresh_data()
        cod = str(cup.get("codigo") or "").strip()
        show_app_toast(self._app, self, f"Cupom '{cod}' {'ativado' if novo_ativo else 'inativado'}!")

    def _open_action_popover(self, row_idx: int, cup: dict):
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

        is_ativo = bool(cup.get("ativo", True))
        box_w, box_h = 152, 156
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
        hov_norm = _make_box_img(box_w - 12, 34, radius=7, fill_rgba=_hex_to_rgba("#F5F4F0"), master=pop)
        hov_del = _make_box_img(box_w - 12, 34, radius=7, fill_rgba=_hex_to_rgba("#FEF2F2"), master=pop)
        pop._refs = [bg_img, hov_norm, hov_del]

        ax = max(12, scr_bx2 - box_w)
        ay = scr_by2 + 4
        if ay + box_h > self.winfo_screenheight() - 16:
            ay = max(12, scr_by2 - (by2 - by1) - box_h - 4)

        cv_wrap = tk.Canvas(pop, width=box_w, height=box_h, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        cv_wrap.pack(fill="both", expand=True)
        cv_wrap.create_image(0, 0, image=bg_img, anchor="nw")

        items = [
            ("Acompanhar", "#0F172A", hov_norm, lambda item=cup: (self.close_active_popups(), self.open_acompanhar_modal(item))),
            ("Editar", "#0F172A", hov_norm, lambda item=cup: (self.close_active_popups(), self.open_cupom_modal(item))),
            ("Inativar" if is_ativo else "Ativar", "#0F172A", hov_norm, lambda item=cup: (self.close_active_popups(), self._toggle_status(item))),
            ("Excluir", "#B91C1C", hov_del, lambda item=cup: (self.close_active_popups(), self._delete_cupom(item))),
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
        pop.deiconify()
        _set_win32_owner(pop, top_win)
        _clip_popup_rounded(pop, box_w, box_h, radius=10)
        sh_mgr.update(ax, ay, box_w, box_h, radius=10)
        try:
            pop.lift(sh_mgr._sh_win if sh_mgr._sh_win is not None else top_win)
        except Exception:
            pass

    def _delete_cupom(self, cup: dict):
        cod = str(cup.get("codigo") or "CUPOM").strip()
        cat = str(cup.get("categoria") or "Geral").strip()
        badge = _format_tipo_desconto(cup)
        sta = "Ativo" if cup.get("ativo", True) else "Inativo"

        def _do_del():
            delete_cupom(cup.get("id"))
            self.refresh_data()
            show_app_toast(self._app, self, f"Cupom '{cod}' excluído.")

        show_confirm_dialog(
            self._admin,
            self,
            "Esta ação removerá o cupom da lista de cupons cadastrados.",
            _do_del,
            title="Excluir cupom cadastrado?",
            card_title=cod,
            card_badge=badge,
            card_meta_left=f"Categoria: {cat}",
            card_meta_right=f"Status: {sta}",
        )

    def open_acompanhar_modal(self, cup: dict):
        self.close_active_popups()
        if self._admin is None:
            return
        self._admin.close_active_popups()
        if hasattr(self._admin, "open_acompanhar_cupom"):
            self._admin.open_acompanhar_cupom(cup)
            return
        top = self.winfo_toplevel()
        top.update_idletasks()
        rx, ry, rw, rh = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

        cod = str(cup.get("codigo") or "CUPOM").strip().upper()
        cat = str(cup.get("categoria") or "Geral").strip()
        is_ativo = bool(cup.get("ativo", True))
        sta = "Ativo" if is_ativo else "Inativo"
        usos = int(cup.get("usos") or 0)
        desc = float(cup.get("descontado") or 0.0)
        tip = _format_tipo_desconto(cup)
        val = str(cup.get("validade") or "7 dias (a partir de agora)").strip()
        obs = str(cup.get("descricao") or "").strip() or "Sem observações adicionais."

        w = min(540, max(440, rw - 32))
        h = 358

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

        def _close():
            self._admin.close_active_popups()

        scrim.bind("<Button-1>", lambda _e: _close())
        dlg.bind("<Escape>", lambda _e: (_close(), "break")[1])

        bg_img = _make_box_img(
            w, h, radius=14, fill_rgba=(255, 255, 255, 255),
            border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.0, master=dlg,
        )
        dlg._bg_ref = bg_img

        bg_cv = tk.Canvas(dlg, width=w, height=h, bg="#FFFFFF", bd=0, highlightthickness=0)
        bg_cv.pack(fill="both", expand=True)
        bg_cv.create_image(0, 0, image=bg_img, anchor="nw")

        content = tk.Frame(bg_cv, bg="#FFFFFF")
        bg_cv.create_window((6, 6), window=content, width=w - 12, height=h - 12, anchor="nw")

        # Cabeçalho
        top_hdr = tk.Frame(content, bg="#FFFFFF")
        top_hdr.pack(fill="x", padx=20, pady=(14, 10))
        hdr_l = tk.Frame(top_hdr, bg="#FFFFFF")
        hdr_l.pack(side="left", fill="x", expand=True)
        _CrispText(hdr_l, text=f"Acompanhar Cupom • {cod}", font=_get_font(13, "bold"), fg="#0F172A", bg="#FFFFFF").pack(anchor="w")
        _CrispText(hdr_l, text=f"Categoria: {cat}  •  Status: {sta}", font=_get_font(9), fg="#64748B", bg="#FFFFFF").pack(anchor="w", pady=(2, 0))
        _PillButton(
            top_hdr, text="Fechar", font=_get_font(9.2, "semibold"),
            fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
            parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=32, padx=14, command=_close,
        ).pack(side="right", anchor="n")

        tk.Frame(content, bg="#E2E8F0", height=1).pack(fill="x", padx=20, pady=(0, 12))

        # Mini-cards de desempenho
        card_w = (w - 52 - 12) // 2
        card_h = 80
        kpi_row = tk.Frame(content, bg="#FFFFFF")
        kpi_row.pack(fill="x", padx=20, pady=(0, 12))

        kpi_specs = [
            ("Usos Registrados", str(usos), "resgates acumulados", "#0B1B33", 0),
            ("Desconto Concedido", _format_brl(desc), "acumulado em vendas", _EMERALD_ACCENT, 12),
        ]
        dlg._kpi_bg_refs = []
        for t_lbl, val_txt, sub_txt, v_col, lx in kpi_specs:
            kcv = tk.Canvas(kpi_row, width=card_w, height=card_h, bg="#FFFFFF", bd=0, highlightthickness=0)
            kcv.pack(side="left", padx=(lx, 0))
            kbg = _make_box_img(card_w, card_h, 10, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E4E1DA"), 1.0, master=dlg)
            dlg._kpi_bg_refs.append(kbg)
            kcv.create_image(0, 0, image=kbg, anchor="nw")
            kcv.create_text(14, 18, text=t_lbl, font=_get_font(9), fill="#64748B", anchor="w")
            kcv.create_text(14, 42, text=val_txt, font=_get_font(15, "bold"), fill=v_col, anchor="w")
            kcv.create_text(14, 64, text=sub_txt, font=_get_font(8.5), fill="#64748B", anchor="w")

        # Card de detalhes
        det_w = w - 52
        det_h = 92
        dcv = tk.Canvas(content, width=det_w, height=det_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        dcv.pack(fill="x", padx=20, pady=(0, 12))
        dbg = _make_box_img(det_w, det_h, 10, (255, 255, 255, 255), _hex_to_rgba("#CBD5E1"), 1.0, master=dlg)
        dlg._det_bg_ref = dbg
        dcv.create_image(0, 0, image=dbg, anchor="nw")
        dcv.create_text(14, 20, text="Desconto:", font=_get_font(9, "semibold"), fill="#64748B", anchor="w")
        dcv.create_text(104, 20, text=tip, font=_get_font(9.5, "bold"), fill="#0B1B33", anchor="w")
        dcv.create_line(14, 38, det_w - 14, 38, fill="#EEF2F6", width=1)
        dcv.create_text(14, 52, text="Validade:", font=_get_font(9, "semibold"), fill="#64748B", anchor="w")
        dcv.create_text(104, 52, text=val, font=_get_font(9.5), fill="#334155", anchor="w")
        dcv.create_line(14, 68, det_w - 14, 68, fill="#EEF2F6", width=1)
        dcv.create_text(14, 80, text="Descrição:", font=_get_font(9, "semibold"), fill="#64748B", anchor="w")
        dcv.create_text(104, 80, text=obs, font=_get_font(9), fill="#475569", anchor="w")

        tk.Frame(content, bg="#E2E8F0", height=1).pack(fill="x", padx=20, pady=(0, 10))

        foot = tk.Frame(content, bg="#FFFFFF")
        foot.pack(fill="x", padx=20, pady=(0, 12))
        _PillButton(
            foot, text="Concluir", font=_get_font(9.8, "bold"),
            fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
            parent_bg="#FFFFFF", radius=8, height=36, padx=20, command=_close,
        ).pack(side="right")
        _PillButton(
            foot, text="Editar", font=_get_font(9.5, "semibold"),
            fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
            parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=36, padx=16,
            command=lambda: (_close(), self.open_cupom_modal(cup)),
        ).pack(side="right", padx=(0, 8))

        reveal_rounded_modal(dlg, scrim, top, w, h, x, y, radius=14)
        dlg.focus_force()

    def open_novo_cupom_wizard(self, cupom: dict | None = None):
        """Assistente em etapas para criação ou edição de Cupom."""
        self.close_active_popups()
        if self._admin is None:
            return
        self._admin.close_active_popups()
        top = self.winfo_toplevel()
        top.update_idletasks()
        rx, ry, rw, rh = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

        is_edit = cupom is not None
        cup_d = dict(cupom or {})
        edit_id = cup_d.get("id") if is_edit else None

        w = min(604, max(480, rw - 32))
        cur_h = 340

        scrim = create_modal_scrim(top, alpha=0.40, bg="#000000")

        dlg = tk.Toplevel(top)
        dlg.withdraw()
        dlg.overrideredirect(True)
        dlg.configure(bg="#FFFFFF")
        x = max(rx + 8, rx + (rw - w) // 2)
        # Mantém o topo do popup fixo durante toda a jornada (evita pulos verticais entre etapas).
        y = max(ry + 10, min(ry + (rh - 460) // 2, ry + rh - 592))
        _set_win32_owner(dlg, top)

        self._admin._active_modal = dlg
        self._admin._active_scrim = scrim

        bg_cache = getattr(top, "_cupom_wizard_bg_cache", None)
        if bg_cache is None:
            bg_cache = {}
            top._cupom_wizard_bg_cache = bg_cache

        def _get_bg(hh: int):
            ck = (w, hh)
            im = bg_cache.get(ck)
            if im is None:
                if len(bg_cache) > 16:
                    bg_cache.clear()
                im = _make_box_img(
                    w, hh, radius=14, fill_rgba=(255, 255, 255, 255),
                    border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.0, master=top,
                )
                bg_cache[ck] = im
            return im

        bg_cv = tk.Canvas(dlg, width=w, height=cur_h, bg="#FFFFFF", bd=0, highlightthickness=0)
        bg_cv.pack(fill="both", expand=True)
        bg_img_id = bg_cv.create_image(0, 0, image=_get_bg(cur_h), anchor="nw")

        content = tk.Frame(bg_cv, bg="#FFFFFF")
        content_win_id = bg_cv.create_window((6, 6), window=content, width=w - 12, height=cur_h - 12, anchor="nw")

        # Pré-carrega valores quando em modo edição
        init_cli = str(cup_d.get("cliente_especifico") or "").strip()
        raw_cat_s = str(cup_d.get("categoria") or "").strip()
        if not init_cli and "(" in raw_cat_s:
            init_cli = raw_cat_s.split("(", 1)[1].rsplit(")", 1)[0].strip()
        init_cat = "Cliente específico" if (init_cli or "espec" in raw_cat_s.lower()) else "Geral"

        init_cli_id = ""
        init_cli_tel = ""
        init_ind = str(cup_d.get("cliente_indicado") or "").strip()
        raw_desc_s = str(cup_d.get("descricao") or "").strip()
        if not init_ind and "→" in raw_desc_s:
            init_ind = raw_desc_s.split("→", 1)[1].strip()
        init_ind_id = ""

        all_cli_pre = [dict(c) for c in (get_all_clientes() or []) if isinstance(c, dict)]
        if init_cli or init_ind:
            norm_cli_t = _norm_text(init_cli)
            norm_ind_t = _norm_text(init_ind)
            for c_row in all_cli_pre:
                nom_row = str(c_row.get("nome") or "").strip()
                k_row = str(c_row.get("id") or nom_row)
                tel_row = str(
                    c_row.get("telefone_celular") or c_row.get("telefone_comercial") or c_row.get("telefone") or ""
                ).strip()
                if init_cli and not init_cli_id and _norm_text(nom_row) == norm_cli_t:
                    init_cli_id = k_row
                    init_cli_tel = tel_row
                if init_ind and not init_ind_id and _norm_text(nom_row) == norm_ind_t:
                    init_ind_id = k_row
            if init_cli and not init_cli_id:
                init_cli_id = f"__saved__:{init_cli}"
            if init_ind and not init_ind_id:
                init_ind_id = f"__saved__:{init_ind}"

        raw_val_str = str(cup_d.get("validade") or "").strip() or "7 dias (a partir de agora)"
        val_nums = re.findall(r"\d+", raw_val_str)
        raw_camp = str(cup_d.get("campanha") or "").strip()
        if raw_camp in ("Indique e Ganhe", "Outros"):
            init_camp = raw_camp
        elif init_cat == "Cliente específico":
            looks_ind = (
                bool(init_ind)
                or "indica" in raw_desc_s.lower()
                or "indique" in str(cup_d.get("codigo") or "").lower()
                or "regra" in raw_val_str.lower()
                or bool(cup_d.get("regras"))
            )
            init_camp = "Indique e Ganhe" if looks_ind else "Outros"
        else:
            init_camp = "Indique e Ganhe"

        raw_modo_at = str(cup_d.get("modo_ativacao") or "").strip()
        if raw_modo_at in ("apos_regra", "sem_regra"):
            init_modo_at = raw_modo_at
        elif "regra" in raw_val_str.lower():
            init_modo_at = "apos_regra"
        else:
            init_modo_at = "sem_regra"

        if init_modo_at == "apos_regra":
            init_prazo_d = str(cup_d.get("prazo_regra_dias") or (val_nums[0] if val_nums else "5"))
            init_val_d = str(cup_d.get("validade_dias") or (val_nums[1] if len(val_nums) >= 2 else "7"))
        else:
            init_prazo_d = str(cup_d.get("prazo_regra_dias") or "5")
            init_val_d = str(cup_d.get("validade_dias") or (val_nums[0] if val_nums else "7"))

        init_val_fmt = ""
        if is_edit:
            fv = float(cup_d.get("valor") or 0.0)
            if fv > 0:
                init_val_fmt = str(int(fv)) if abs(fv - round(fv)) < 1e-6 else f"{fv:.2f}".replace(".", ",")

        init_prods_modo = "especificos" if cup_d.get("participacao_produtos") == "especificos" else "todos"
        init_prods_sel = [str(p) for p in (cup_d.get("produtos_ids") or []) if p is not None and str(p).strip()]
        init_regras_sel = [str(r) for r in (cup_d.get("regras") or []) if str(r).strip()]

        state = {
            "edit_id": edit_id,
            "is_edit": is_edit,
            "ativo": bool(cup_d.get("ativo", True)),
            "descricao_orig": raw_desc_s,
            "step": 1,
            "categoria": init_cat,
            "regras_sel": init_regras_sel,
            "adding_regra": False,
            "produtos_modo": init_prods_modo,
            "produtos_sel": init_prods_sel,
            "prod_busca": "",
            "shown": False,
            "cur_h": cur_h,
            "sel_refs": [],
            "codigo": str(cup_d.get("codigo") or "").strip().upper(),
            "cliente": init_cli,
            "cliente_id": init_cli_id,
            "cliente_telefone": init_cli_tel,
            "cliente_indicado": init_ind,
            "cliente_indicado_id": init_ind_id,
            "campanha": init_camp,
            "tipo": cup_d.get("tipo") if cup_d.get("tipo") in ("Percentual (%)", "Valor Fixo (R$)") else "Percentual (%)",
            "valor": init_val_fmt,
            "status": "Ativo" if cup_d.get("ativo", True) else "Inativo",
            "validade": raw_val_str,
            "validade_dias": init_val_d,
            "modo_ativacao": init_modo_at,
            "prazo_regra_dias": init_prazo_d,
        }

        def _close_selects():
            for sr in state["sel_refs"]:
                try:
                    sr.close_popup()
                except Exception:
                    pass
            state["sel_refs"] = []

        def _cancel():
            _close_selects()
            self._admin.close_active_popups()

        scrim.bind("<Button-1>", lambda _e: _cancel())
        dlg.bind("<Escape>", lambda _e: (_cancel(), "break")[1])

        # ── Cabeçalho fixo (subtítulo dinâmico por etapa) ────────────────────
        top_hdr = tk.Frame(content, bg="#FFFFFF")
        top_hdr.pack(fill="x", padx=20, pady=(14, 10))
        hdr_l = tk.Frame(top_hdr, bg="#FFFFFF")
        hdr_l.pack(side="left", fill="x", expand=True)
        _CrispText(
            hdr_l,
            text=f"Editar Cupom • {state['codigo']}" if is_edit else "Novo Cupom",
            font=_get_font(12.75, "semibold"), fg="#0F172A", bg="#FFFFFF",
        ).pack(anchor="w")
        lbl_hdr_sub = _CrispText(
            hdr_l, text="Qual Categoria do cupom?", font=_get_font(9), fg="#64748B", bg="#FFFFFF",
        )
        lbl_hdr_sub.pack(anchor="w", pady=(2, 0))
        _PillButton(
            top_hdr, text="Fechar", font=_get_font(9, "semibold"),
            fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
            parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=32, padx=14, command=_cancel,
        ).pack(side="right", anchor="n")

        tk.Frame(content, bg="#E2E8F0", height=1).pack(fill="x", padx=20, pady=(0, 14))

        view_w = w - 52
        viewport = tk.Frame(content, bg="#FFFFFF")
        viewport.pack(fill="both", expand=True, padx=20)

        tk.Frame(content, bg="#E2E8F0", height=1).pack(fill="x", padx=20, pady=(10, 10))

        foot_viewport = tk.Frame(content, bg="#FFFFFF", height=36)
        foot_viewport.pack_propagate(False)
        foot_viewport.pack(fill="x", padx=20, pady=(0, 12))

        stage = {
            "body": None,
            "foot": None,
            "anim_id": None,
            "anim_old_b": None,
            "anim_old_f": None,
        }

        def _sync_modal_height(nh: int, animating: bool = False):
            prev_h = state["cur_h"]
            if state["shown"] and nh == prev_h:
                return
            state["cur_h"] = nh
            bg_cv.configure(height=nh)
            bg_cv.itemconfigure(bg_img_id, image=_get_bg(nh), state="normal")
            bg_cv.itemconfig(content_win_id, height=nh - 12)
            if state["shown"]:
                try:
                    import ctypes
                    u32 = ctypes.windll.user32
                    gdi32 = ctypes.windll.gdi32
                    hwnd = u32.GetAncestor(dlg.winfo_id(), 2) or dlg.winfo_id()
                except Exception:
                    u32 = gdi32 = None
                    hwnd = 0
                if nh > prev_h and hwnd and u32 is not None:
                    rgn = gdi32.CreateRoundRectRgn(0, 0, int(w) + 1, int(nh) + 1, 29, 29)
                    if rgn and not u32.SetWindowRgn(hwnd, rgn, False):
                        gdi32.DeleteObject(rgn)
                dlg.geometry(f"{w}x{nh}+{x}+{y}")
                if nh <= prev_h and hwnd and u32 is not None:
                    rgn = gdi32.CreateRoundRectRgn(0, 0, int(w) + 1, int(nh) + 1, 29, 29)
                    if rgn and not u32.SetWindowRgn(hwnd, rgn, False):
                        gdi32.DeleteObject(rgn)
                dlg.update_idletasks()

        def _cancel_slide():
            aid = stage.get("anim_id")
            if aid is not None:
                try:
                    dlg.after_cancel(aid)
                except Exception:
                    pass
                stage["anim_id"] = None
            h_aid = stage.get("h_anim_id")
            if h_aid is not None:
                try:
                    dlg.after_cancel(h_aid)
                except Exception:
                    pass
                stage["h_anim_id"] = None
            for k in ("anim_old_b", "anim_old_f"):
                ow = stage.get(k)
                if ow is not None and ow.winfo_exists():
                    ow.destroy()
                stage[k] = None
            for k in ("body", "foot"):
                cw_p = stage.get(k)
                if cw_p is not None and cw_p.winfo_exists():
                    cw_p.place_configure(x=0)

        def _begin_step(direction: int, hdr_sub: str):
            _close_selects()
            _cancel_slide()
            lbl_hdr_sub.set_style(text=hdr_sub)

            old_body = stage["body"]
            old_foot = stage["foot"]
            # Troca instantânea entre etapas sem animação multi-frame Pesada em notebooks
            use_slide = False

            new_body = tk.Frame(viewport, bg="#FFFFFF")
            new_foot = tk.Frame(foot_viewport, bg="#FFFFFF")
            if use_slide:
                new_body.place(x=direction * view_w, y=0, relwidth=1.0, relheight=1.0)
                new_foot.place(x=direction * view_w, y=0, relwidth=1.0, relheight=1.0)
            else:
                new_body.place(x=0, y=0, relwidth=1.0, relheight=1.0)
                new_foot.place(x=0, y=0, relwidth=1.0, relheight=1.0)

            def _commit(target_h: int, on_done=None):
                if not use_slide:
                    _sync_modal_height(target_h)
                    for ow in (old_body, old_foot):
                        if ow is not None and ow.winfo_exists():
                            ow.destroy()
                    stage["body"] = new_body
                    stage["foot"] = new_foot
                    if callable(on_done):
                        on_done()
                    return

                # Define altura final antes do deslize (topo y fixo) e garante layout completo antes do 1º frame.
                if target_h != state["cur_h"]:
                    _sync_modal_height(target_h, animating=False)
                _get_bg(target_h)
                new_body.update_idletasks()
                new_foot.update_idletasks()

                try:
                    import ctypes
                    u32 = ctypes.windll.user32
                    vp_hwnd = viewport.winfo_id()
                    fv_hwnd = foot_viewport.winfo_id()
                except Exception:
                    u32 = None
                    vp_hwnd = fv_hwnd = 0

                stage["body"] = new_body
                stage["foot"] = new_foot
                stage["anim_old_b"] = old_body
                stage["anim_old_f"] = old_foot

                total_steps = 6
                cur_step = [0]

                def _tick():
                    if not dlg.winfo_exists():
                        return
                    cur_step[0] += 1
                    t = cur_step[0] / total_steps
                    ease = t * t * (3.0 - 2.0 * t)
                    dx_new = round((1.0 - ease) * direction * view_w)
                    dx_old = round(-ease * direction * view_w)
                    new_body.place_configure(x=dx_new)
                    new_foot.place_configure(x=dx_new)
                    if old_body is not None and old_body.winfo_exists():
                        old_body.place_configure(x=dx_old)
                    if old_foot is not None and old_foot.winfo_exists():
                        old_foot.place_configure(x=dx_old)
                    dlg.update_idletasks()
                    # Sincroniza WM_PAINT de títulos, cards e botões filhos no mesmo frame Win32.
                    if u32 is not None and vp_hwnd:
                        try:
                            u32.RedrawWindow(vp_hwnd, None, None, 0x0180)
                            u32.RedrawWindow(fv_hwnd, None, None, 0x0180)
                        except Exception:
                            pass
                    if cur_step[0] < total_steps:
                        stage["anim_id"] = dlg.after(8, _tick)
                    else:
                        stage["anim_id"] = None
                        for w_old in (old_body, old_foot):
                            if w_old is not None and w_old.winfo_exists():
                                w_old.destroy()
                        stage["anim_old_b"] = None
                        stage["anim_old_f"] = None
                        if callable(on_done):
                            on_done()

                stage["anim_id"] = dlg.after(1, _tick)

            return new_body, new_foot, _commit

        def _render_step1(direction: int = 0):
            state["step"] = 1
            state["adding_regra"] = False
            body_wrap, foot, _commit_step = _begin_step(direction, "Qual Categoria do cupom?")

            _CrispText(
                body_wrap, text="CATEGORIA DO CUPOM", font=_get_font(9, "bold"),
                fg=_EMERALD_ACCENT, bg="#FFFFFF",
            ).pack(anchor="w")
            _CrispText(
                body_wrap, text="Qual Categoria do cupom?", font=_get_font(12, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).pack(anchor="w", pady=(3, 1))
            _CrispText(
                body_wrap, text="Selecione Cliente específico ou Geral para avançar", font=_get_font(9),
                fg="#64748B", bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 12))

            cards_row = tk.Frame(body_wrap, bg="#FFFFFF")
            cards_row.pack(fill="x")

            inner_w = w - 52
            gap = 12
            cw = (inner_w - gap) // 2
            ch = 92

            card_defs = [
                ("Cliente específico", "Selecione o cliente, campanha, cliente indicado e regra", 0),
                ("Geral", "Selecione regras (ex.: pedido em atraso), produtos e validade", gap),
            ]
            card_widgets = []

            # Badge esquerda do rodapé: 'Categoria: Geral' com _CrispText nativo
            badge_cv = tk.Canvas(foot, width=160, height=28, bg="#FFFFFF", bd=0, highlightthickness=0)
            badge_cv.pack(side="left", pady=3)
            badge_ref = [None]
            lbl_b1 = _CrispText(badge_cv, text="Categoria:", font=_get_font(9), fg="#64748B", bg="#FAF8F4")
            lbl_b2 = _CrispText(badge_cv, text=state["categoria"], font=_get_font(9, "semibold"), fg="#0F172A", bg="#FAF8F4")

            def _draw_footer_badge():
                badge_cv.delete("all")
                cat_txt = state["categoria"]
                lbl_b2.set_style(text=cat_txt)
                w1 = int(tkfont.Font(font=_get_font(9), root=badge_cv).measure("Categoria: "))
                w2 = int(tkfont.Font(font=_get_font(9, "semibold"), root=badge_cv).measure(cat_txt))
                bw = w1 + w2 + 24
                bh = 28
                badge_cv.configure(width=bw, height=bh)
                b_im = _make_box_img(
                    bw, bh, 14, fill_rgba=_hex_to_rgba("#FAF8F4"),
                    border_rgba=_hex_to_rgba("#E2E0DA"), border_px=1.0, master=badge_cv,
                )
                badge_ref[0] = b_im
                badge_cv.create_image(0, 0, image=b_im, anchor="nw")
                lbl_b1.place(x=11, y=4)
                lbl_b2.place(x=11 + w1, y=4)

            for key, desc_txt, pad_l in card_defs:
                c_cv = tk.Canvas(cards_row, width=cw, height=ch, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
                c_cv.pack(side="left", padx=(pad_l, 0))
                lbl_t = _CrispText(c_cv, text=key, font=_get_font(10.5, "semibold"), fg="#0F172A", bg="#FFFFFF", cursor="hand2")
                lbl_arr = _CrispText(c_cv, text="›", font=_get_font(13, "bold"), fg=_EMERALD_ACCENT, bg="#FFFFFF", cursor="hand2")
                lbl_d = _CrispText(
                    c_cv, text=desc_txt, font=_get_font(9), fg="#475569", bg="#FFFFFF",
                    wraplength=cw - 32, cursor="hand2",
                )
                lbl_t.place(x=15, y=12)
                lbl_arr.place(x=cw - 22, y=9)
                lbl_d.place(x=15, y=38)

                st_d = {"hov": False, "img": None}
                card_widgets.append((c_cv, key, lbl_t, lbl_arr, lbl_d, st_d))

                def _pick(_e, k=key):
                    state["categoria"] = k
                    _redraw_cards()

                def _dbl(_e, k=key):
                    state["categoria"] = k
                    _go_from_step1()

                def _ent(_e, s=st_d):
                    s["hov"] = True
                    _redraw_cards()

                def _lev(_e, s=st_d):
                    s["hov"] = False
                    _redraw_cards()

                for wdg in (c_cv, lbl_t, lbl_arr, lbl_d):
                    wdg.bind("<Button-1>", _pick)
                    wdg.bind("<Double-Button-1>", _dbl)
                    wdg.bind("<Enter>", _ent)
                    wdg.bind("<Leave>", _lev)

            def _redraw_cards():
                c_cache = getattr(top, "_cupom_step1_box_cache", None)
                if c_cache is None:
                    c_cache = {}
                    top._cupom_step1_box_cache = c_cache
                for c_cv, key, lt, la, ld, st_d in card_widgets:
                    sel = (state["categoria"] == key)
                    hov = st_d["hov"]
                    bg_c = "#EFF6F2" if sel else ("#F8FAF9" if hov else "#FFFFFF")
                    bd_c = _EMERALD_ACCENT if sel else ("#94A3B8" if hov else "#D8D6D0")
                    ck_c = (cw, ch, bg_c, bd_c)
                    im = c_cache.get(ck_c)
                    if im is None:
                        if len(c_cache) > 12:
                            c_cache.clear()
                        im = _make_box_img(cw, ch, 10, _hex_to_rgba(bg_c), _hex_to_rgba(bd_c), 1.0, master=top)
                        c_cache[ck_c] = im
                    c_cv.delete("all")
                    st_d["img"] = im
                    c_cv.create_image(0, 0, image=im, anchor="nw")
                    lt.set_style(bg=bg_c)
                    la.set_style(bg=bg_c)
                    ld.set_style(bg=bg_c)
                _draw_footer_badge()

            def _go_from_step1():
                if state["categoria"] == "Geral":
                    _render_step2_geral_regras(direction=1)
                else:
                    _render_step2_cliente_campanha(direction=1)

            _redraw_cards()

            _PillButton(
                foot, text="Continuar ›", font=_get_font(9.75, "semibold"),
                fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
                parent_bg="#FFFFFF", radius=8, height=34, padx=18, command=_go_from_step1,
            ).pack(side="right")
            _PillButton(
                foot, text="Cancelar", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=16, command=_cancel,
            ).pack(side="right", padx=(0, 8))
            _commit_step(340)

        def _render_step2_cliente_campanha(direction: int = 1):
            state["step"] = 2
            state["adding_regra"] = False
            body_wrap, foot, _commit_step = _begin_step(
                direction, "Cliente específico • Selecione o cliente e a campanha",
            )

            _CrispText(
                body_wrap, text="CLIENTE ESPECÍFICO • PASSO 1 DE 3", font=_get_font(9, "bold"),
                fg=_EMERALD_ACCENT, bg="#FFFFFF",
            ).pack(anchor="w")
            _CrispText(
                body_wrap, text="Cliente e tipo de campanha", font=_get_font(12, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).pack(anchor="w", pady=(3, 1))
            _CrispText(
                body_wrap, text="Selecione o cliente cadastrado e escolha a campanha",
                font=_get_font(9), fg="#64748B", bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 10))

            inner_w = w - 52

            # Cliente Selecionado *
            _CrispText(
                body_wrap, text="Cliente Selecionado *", font=_get_font(9, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 4))

            all_cli = [dict(c) for c in (get_all_clientes() or []) if isinstance(c, dict)]
            cli_opts: list[tuple[str, str]] = []
            cli_by_key: dict[str, tuple[str, str]] = {}
            for c in all_cli:
                if not c.get("ativo", True):
                    continue
                nom_c = str(c.get("nome") or "").strip()
                if not nom_c:
                    continue
                tel_c = str(
                    c.get("telefone_celular") or c.get("telefone_comercial") or c.get("telefone") or ""
                ).strip()
                k_c = str(c.get("id") or nom_c)
                lbl_opt = f"{nom_c} • {tel_c}" if tel_c else nom_c
                cli_opts.append((k_c, lbl_opt))
                cli_by_key[k_c] = (nom_c, tel_c)

            if state["cliente_id"] and state["cliente_id"] not in cli_by_key and state["cliente"]:
                cli_opts.insert(0, (state["cliente_id"], state["cliente"]))
                cli_by_key[state["cliente_id"]] = (state["cliente"], state.get("cliente_telefone", ""))

            sel_key0 = state["cliente_id"] if state["cliente_id"] in cli_by_key else ""

            # Barra de status do cliente selecionado
            st_cv = tk.Canvas(body_wrap, width=inner_w, height=38, bg="#FFFFFF", bd=0, highlightthickness=0)
            st_im = _make_box_img(
                inner_w, 38, 10, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E4E1DA"), 1.0, master=st_cv,
            )
            st_cv._bg_ref = st_im
            st_cv.create_image(0, 0, image=st_im, anchor="nw")
            st_left_fr = tk.Frame(st_cv, bg="#FAF8F4")
            st_left_fr.place(x=14, y=9)
            lbl_st_prefix = _CrispText(
                st_left_fr, text="Selecione um cliente na lista", font=_get_font(9), fg="#64748B", bg="#FAF8F4",
            )
            lbl_st_prefix.pack(side="left")
            lbl_st_name = _CrispText(
                st_left_fr, text="", font=_get_font(9, "semibold"),
                fg="#0F172A", bg="#FAF8F4",
            )
            lbl_st_name.pack(side="left")
            lbl_st_r = _CrispText(
                st_cv, text="Obrigatório para continuar", font=_get_font(9, "semibold"),
                fg="#0F172A", bg="#FAF8F4",
            )
            lbl_st_r.place(x=inner_w - 14, y=9, anchor="ne")

            def _sync_cli_status(cid_k: str):
                info = cli_by_key.get(cid_k)
                if info:
                    nom_s, tel_s = info
                    state["cliente_id"] = cid_k
                    state["cliente"] = nom_s
                    state["cliente_telefone"] = tel_s
                    lbl_st_prefix.set_style(text="Cliente: ", fg="#64748B")
                    lbl_st_name.set_style(text=nom_s, fg="#0F172A")
                    if tel_s:
                        lbl_st_r.set_style(text=tel_s, fg="#0F172A")
                    else:
                        lbl_st_r.set_style(text="Selecionado", fg=_EMERALD_ACCENT)
                else:
                    state["cliente_id"] = ""
                    state["cliente"] = ""
                    state["cliente_telefone"] = ""
                    lbl_st_prefix.set_style(text="Selecione um cliente na lista", fg="#64748B")
                    lbl_st_name.set_style(text="", fg="#0F172A")
                    lbl_st_r.set_style(text="Obrigatório para continuar", fg="#0F172A")

            sel_cli = _RoundedSelect(
                body_wrap, options=cli_opts, selected_key=sel_key0,
                placeholder="Selecione um cliente...", height=36, radius=8, max_rows=5,
                anchor_inside_top=True, on_change=_sync_cli_status,
            )
            sel_cli.pack(fill="x", pady=(0, 8))
            state["sel_refs"].append(sel_cli)
            st_cv.pack(fill="x", pady=(0, 12))
            _sync_cli_status(sel_key0)

            # Tipo da Campanha *
            _CrispText(
                body_wrap, text="Tipo da Campanha *", font=_get_font(9, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 6))

            camp_row = tk.Frame(body_wrap, bg="#FFFFFF")
            camp_row.pack(fill="x")

            gap = 12
            cw = (inner_w - gap) // 2
            ch = 88
            camp_defs = [
                ("Indique e Ganhe", "Define cliente indicado e regras com valores", 0),
                ("Outros", "Vai direto para produto, validade do cupom e finalizar", gap),
            ]
            camp_widgets = []

            def _go_next_cli():
                if not state["cliente_id"] or not state["cliente"]:
                    show_app_toast(self._app, self, "Selecione um cliente cadastrado para continuar.", above_win=dlg)
                    return
                if state["campanha"] == "Indique e Ganhe":
                    _render_step3_indique_indicado(direction=1)
                else:
                    _render_step_cliente_produtos(direction=1)

            for key_c, desc_c, pad_l in camp_defs:
                c_cv = tk.Canvas(camp_row, width=cw, height=ch, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
                c_cv.pack(side="left", padx=(pad_l, 0))
                lbl_t = _CrispText(c_cv, text=key_c, font=_get_font(10.2, "semibold"), fg="#0F172A", bg="#FFFFFF", cursor="hand2")
                lbl_arr = _CrispText(c_cv, text="›", font=_get_font(12, "bold"), fg=_EMERALD_ACCENT, bg="#FFFFFF", cursor="hand2")
                lbl_d = _CrispText(
                    c_cv, text=desc_c, font=_get_font(8.6), fg="#475569", bg="#FFFFFF",
                    wraplength=cw - 24, cursor="hand2",
                )
                lbl_t.place(x=14, y=10)
                lbl_arr.place(x=cw - 20, y=8)
                lbl_d.place(x=14, y=35)

                st_c = {"hov": False, "img": None}
                camp_widgets.append((c_cv, key_c, lbl_t, lbl_arr, lbl_d, st_c))

                def _pick_c(_e, k=key_c):
                    state["campanha"] = k
                    _redraw_camps()

                def _dbl_c(_e, k=key_c):
                    state["campanha"] = k
                    _redraw_camps()
                    _go_next_cli()

                def _ent_c(_e, s=st_c):
                    s["hov"] = True
                    _redraw_camps()

                def _lev_c(_e, s=st_c):
                    s["hov"] = False
                    _redraw_camps()

                for wdg in (c_cv, lbl_t, lbl_arr, lbl_d):
                    wdg.bind("<Button-1>", _pick_c)
                    wdg.bind("<Double-Button-1>", _dbl_c)
                    wdg.bind("<Enter>", _ent_c)
                    wdg.bind("<Leave>", _lev_c)

            def _redraw_camps():
                for c_cv, key_c, lt, la, ld, st_c in camp_widgets:
                    sel = (state["campanha"] == key_c)
                    hov = st_c["hov"]
                    bg_c = "#EFF6F2" if sel else ("#F8FAF9" if hov else "#FFFFFF")
                    bd_c = _EMERALD_ACCENT if sel else ("#94A3B8" if hov else "#D8D6D0")
                    c_cv.delete("all")
                    im = _make_box_img(cw, ch, 10, _hex_to_rgba(bg_c), _hex_to_rgba(bd_c), 1.0, master=c_cv)
                    st_c["img"] = im
                    c_cv.create_image(0, 0, image=im, anchor="nw")
                    lt.set_style(bg=bg_c)
                    la.set_style(bg=bg_c)
                    ld.set_style(bg=bg_c)

            _redraw_camps()

            _PillButton(
                foot, text="‹ Categoria", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=14,
                command=lambda: _render_step1(-1),
            ).pack(side="left")
            _PillButton(
                foot, text="Continuar ›", font=_get_font(9.75, "semibold"),
                fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
                parent_bg="#FFFFFF", radius=8, height=34, padx=18, command=_go_next_cli,
            ).pack(side="right")
            _PillButton(
                foot, text="Cancelar", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=16, command=_cancel,
            ).pack(side="right", padx=(0, 8))

            body_wrap.update_idletasks()
            step_cli_h = max(480, body_wrap.winfo_reqheight() + 176)
            _commit_step(step_cli_h)

        def _render_step3_indique_indicado(direction: int = 1):
            state["step"] = 3
            state["adding_regra"] = False
            body_wrap, foot, _commit_step = _begin_step(
                direction, "Indique e Ganhe • Selecione o cliente indicado",
            )

            _CrispText(
                body_wrap, text="INDIQUE E GANHE", font=_get_font(9, "bold"),
                fg=_EMERALD_ACCENT, bg="#FFFFFF",
            ).pack(anchor="w")
            _CrispText(
                body_wrap, text="Selecione o cliente indicado", font=_get_font(12, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).pack(anchor="w", pady=(3, 1))
            _CrispText(
                body_wrap, text="Escolha qual cliente foi indicado para avançar para a regra",
                font=_get_font(9), fg="#64748B", bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 12))

            inner_w = w - 52

            # Card resumo: Cliente: <Nome> | Campanha: Indique e Ganhe
            sum_cv = tk.Canvas(body_wrap, width=inner_w, height=40, bg="#FFFFFF", bd=0, highlightthickness=0)
            sum_cv.pack(fill="x", pady=(0, 12))
            sum_im = _make_box_img(
                inner_w, 40, 10, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E4E1DA"), 1.0, master=sum_cv,
            )
            sum_cv._bg_ref = sum_im
            sum_cv.create_image(0, 0, image=sum_im, anchor="nw")

            sum_l = tk.Frame(sum_cv, bg="#FAF8F4")
            sum_l.place(x=14, y=10)
            _CrispText(sum_l, text="Cliente: ", font=_get_font(9), fg="#64748B", bg="#FAF8F4").pack(side="left")
            _CrispText(sum_l, text=state["cliente"] or "-", font=_get_font(9, "semibold"), fg="#0F172A", bg="#FAF8F4").pack(side="left")

            sum_r = tk.Frame(sum_cv, bg="#FAF8F4")
            sum_r.place(x=inner_w - 14, y=10, anchor="ne")
            _CrispText(sum_r, text="Campanha: ", font=_get_font(9), fg="#64748B", bg="#FAF8F4").pack(side="left")
            _CrispText(sum_r, text="Indique e Ganhe", font=_get_font(9, "semibold"), fg="#0F172A", bg="#FAF8F4").pack(side="left")

            # Cliente Indicado *
            _CrispText(
                body_wrap, text="Cliente Indicado *", font=_get_font(9, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 5))

            all_cli = [dict(c) for c in (get_all_clientes() or []) if isinstance(c, dict)]
            active_cli = [c for c in all_cli if c.get("ativo", True) and str(c.get("nome") or "").strip()]
            ind_opts: list[tuple[str, str]] = []
            ind_by_key: dict[str, str] = {}
            for c in active_cli:
                nom_c = str(c.get("nome") or "").strip()
                k_c = str(c.get("id") or nom_c)
                if len(active_cli) > 1 and k_c == state["cliente_id"]:
                    continue
                tel_c = str(
                    c.get("telefone_celular") or c.get("telefone_comercial") or c.get("telefone") or ""
                ).strip()
                lbl_opt = f"{nom_c} • {tel_c}" if tel_c else nom_c
                ind_opts.append((k_c, lbl_opt))
                ind_by_key[k_c] = nom_c

            if state["cliente_indicado_id"] and state["cliente_indicado_id"] not in ind_by_key and state["cliente_indicado"]:
                ind_opts.insert(0, (state["cliente_indicado_id"], state["cliente_indicado"]))
                ind_by_key[state["cliente_indicado_id"]] = state["cliente_indicado"]

            sel_ind0 = state["cliente_indicado_id"] if state["cliente_indicado_id"] in ind_by_key else ""

            def _on_ind_change(k_sel: str):
                state["cliente_indicado_id"] = k_sel
                state["cliente_indicado"] = ind_by_key.get(k_sel, "")

            sel_ind = _RoundedSelect(
                body_wrap, options=ind_opts, selected_key=sel_ind0,
                placeholder="Selecione o cliente indicado...", height=36, radius=8, max_rows=5,
                anchor_inside_top=True, on_change=_on_ind_change,
            )
            sel_ind.pack(fill="x", pady=(0, 6))
            state["sel_refs"].append(sel_ind)

            def _go_regra():
                if not state["cliente_indicado_id"] or not state["cliente_indicado"]:
                    show_app_toast(self._app, self, "Selecione o cliente indicado para continuar.", above_win=dlg)
                    return
                _render_step4_indique_regras(direction=1)

            _PillButton(
                foot, text="‹ Voltar", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=14,
                command=lambda: _render_step2_cliente_campanha(-1),
            ).pack(side="left")
            _PillButton(
                foot, text="Regra ›", font=_get_font(9.75, "semibold"),
                fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
                parent_bg="#FFFFFF", radius=8, height=34, padx=18, command=_go_regra,
            ).pack(side="right")
            _PillButton(
                foot, text="Cancelar", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=16, command=_cancel,
            ).pack(side="right", padx=(0, 8))

            body_wrap.update_idletasks()
            step_ind_h = max(348, body_wrap.winfo_reqheight() + 176)
            _commit_step(step_ind_h)

        def _render_rules_step(
            direction: int,
            step_num: int,
            hdr_sub: str,
            eyebrow: str,
            title: str,
            subtitle: str,
            summary_prefix: str,
            summary_value: str,
            back_label: str,
            back_fn,
            next_fn,
        ):
            state["step"] = step_num
            body_wrap, foot, _commit_step = _begin_step(direction, hdr_sub)

            _CrispText(
                body_wrap, text=eyebrow, font=_get_font(9, "bold"),
                fg=_EMERALD_ACCENT, bg="#FFFFFF",
            ).pack(anchor="w")
            _CrispText(
                body_wrap, text=title, font=_get_font(12, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).pack(anchor="w", pady=(3, 1))
            _CrispText(
                body_wrap, text=subtitle, font=_get_font(9), fg="#64748B", bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 10))

            inner_w = w - 52

            # Barra resumo: Categoria/Indicação   |   Selecionadas: N
            sum_cv = tk.Canvas(body_wrap, width=inner_w, height=44, bg="#FFFFFF", bd=0, highlightthickness=0)
            sum_cv.pack(fill="x", pady=(0, 10))
            sum_im = _make_box_img(inner_w, 44, 10, (255, 255, 255, 255), _hex_to_rgba("#D8D6D0"), 1.0, master=sum_cv)
            sum_cv._bg_ref = sum_im
            sum_cv.create_image(0, 0, image=sum_im, anchor="nw")

            sum_val_disp = summary_value if len(summary_value) <= 44 else (summary_value[:41].rstrip() + "...")
            sum_left = tk.Frame(sum_cv, bg="#FFFFFF")
            sum_left.place(x=14, y=12)
            _CrispText(sum_left, text=summary_prefix, font=_get_font(9), fg="#64748B", bg="#FFFFFF").pack(side="left")
            _CrispText(sum_left, text=sum_val_disp, font=_get_font(9, "semibold"), fg="#0F172A", bg="#FFFFFF").pack(side="left")

            sel_pill_cv = tk.Canvas(sum_cv, width=130, height=28, bg="#FFFFFF", bd=0, highlightthickness=0)
            sel_pill_cv.place(x=inner_w - 12, y=22, anchor="e")
            sel_pill_ref = [None]
            lbl_sp1 = _CrispText(sel_pill_cv, text="Selecionadas:", font=_get_font(9), fg="#64748B", bg="#FAF8F4")
            lbl_sp2 = _CrispText(sel_pill_cv, text="0", font=_get_font(9, "bold"), fg="#0F172A", bg="#FAF8F4")

            def _sync_selected_pill():
                cnt_s = str(len(state["regras_sel"]))
                lbl_sp2.set_style(text=cnt_s)
                w1 = int(tkfont.Font(font=_get_font(9), root=sel_pill_cv).measure("Selecionadas: "))
                w2 = int(tkfont.Font(font=_get_font(9, "bold"), root=sel_pill_cv).measure(cnt_s))
                pw = w1 + w2 + 24
                ph = 28
                sel_pill_cv.configure(width=pw, height=ph)
                sel_pill_cv.delete("all")
                pim = _make_box_img(pw, ph, 14, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E2E0DA"), 1.0, master=sel_pill_cv)
                sel_pill_ref[0] = pim
                sel_pill_cv.create_image(0, 0, image=pim, anchor="nw")
                lbl_sp1.place(x=12, y=4)
                lbl_sp2.place(x=12 + w1, y=4)

            rules_host = tk.Frame(body_wrap, bg="#FFFFFF")
            rules_host.pack(fill="x")

            add_host = tk.Frame(body_wrap, bg="#FFFFFF")
            add_host.pack(fill="x", pady=(8, 0))

            chk_imgs = {
                False: _make_box_img(18, 18, 5, (255, 255, 255, 255), _hex_to_rgba("#94A3B8"), 1.0, master=dlg),
                True: _make_box_img(18, 18, 5, _hex_to_rgba(_EMERALD_ACCENT), None, 0, master=dlg),
            }
            del_imgs = {
                "norm": _make_box_img(66, 28, 7, (255, 255, 255, 255), _hex_to_rgba("#F3C4C4"), 1.0, master=dlg),
                "hov": _make_box_img(66, 28, 7, _hex_to_rgba("#FEF2F2"), _hex_to_rgba("#FCA5A5"), 1.0, master=dlg),
            }
            dlg._rule_imgs = (chk_imgs, del_imgs)

            step2_h = [406]
            allow_resize = [False]

            def _calc_step2_h(num_rules: int) -> int:
                vis = min(2, max(1, num_rules)) if num_rules > 0 else 1
                list_h = vis * 70 + (6 if num_rules == 0 else 0)
                add_h = 86 if state["adding_regra"] else 42
                return 294 + list_h + add_h

            def _sync_step2_size(num_rules: int):
                step2_h[0] = _calc_step2_h(num_rules)
                if allow_resize[0]:
                    _sync_modal_height(step2_h[0])

            def _rebuild_rules_list():
                for ch in rules_host.winfo_children():
                    ch.destroy()
                regras = get_all_cupom_regras(force_reload=True)
                valid_ids = {r["id"] for r in regras}
                state["regras_sel"] = [rid for rid in state["regras_sel"] if rid in valid_ids]
                _sync_selected_pill()
                _sync_step2_size(len(regras))

                if not regras:
                    empty_cv = tk.Canvas(rules_host, width=inner_w, height=74, bg="#FFFFFF", bd=0, highlightthickness=0)
                    empty_cv.pack(fill="x", pady=(0, 4))
                    eim = _make_box_img(inner_w, 74, 10, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E2E0DA"), 1.0, master=empty_cv)
                    empty_cv._im_ref = eim
                    empty_cv.create_image(0, 0, image=eim, anchor="nw")
                    _CrispText(
                        empty_cv, text="Nenhuma regra cadastrada. Crie uma abaixo ou avance para Produtos.",
                        font=_get_font(9), fg="#64748B", bg="#FAF8F4",
                    ).place(relx=0.5, rely=0.5, anchor="center")
                    return

                use_scroll = len(regras) > 2
                if use_scroll:
                    sc_wrap = tk.Frame(rules_host, bg="#FFFFFF", height=140)
                    sc_wrap.pack(fill="x")
                    sc_wrap.pack_propagate(False)
                    sb = _ThinScrollbar(sc_wrap, bg="#FFFFFF", width=8)
                    sb.pack(side="right", fill="y", padx=(4, 0))
                    sc_cv = tk.Canvas(sc_wrap, bg="#FFFFFF", bd=0, highlightthickness=0)
                    sc_cv.pack(side="left", fill="both", expand=True)
                    sc_cv.configure(yscrollcommand=sb.set)
                    sb._cmd = sc_cv.yview
                    list_parent = tk.Frame(sc_cv, bg="#FFFFFF")
                    lwin = sc_cv.create_window((0, 0), window=list_parent, anchor="nw")
                    sc_cv.bind("<Configure>", lambda e: sc_cv.itemconfig(lwin, width=e.width))
                    list_parent.bind("<Configure>", lambda _e: sc_cv.configure(scrollregion=sc_cv.bbox("all")))
                    sc_cv.bind("<MouseWheel>", lambda e: sc_cv.yview_scroll(-1 * (e.delta // 120), "units"))
                    card_w = inner_w - 14
                else:
                    list_parent = rules_host
                    card_w = inner_w

                card_h = 64
                for idx, reg in enumerate(regras):
                    rid = reg["id"]
                    r_cv = tk.Canvas(list_parent, width=card_w, height=card_h, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
                    r_cv.pack(fill="x", pady=(0, 6 if idx < len(regras) - 1 else 0))

                    lbl_nom = _CrispText(r_cv, text=reg["nome"], font=_get_font(9.75, "semibold"), fg="#0F172A", bg="#FFFFFF", cursor="hand2")
                    lbl_sub = _CrispText(r_cv, text=reg.get("sub") or "Critério", font=_get_font(8.8), fg="#64748B", bg="#FFFFFF", cursor="hand2")
                    lbl_nom.place(x=44, y=12)
                    lbl_sub.place(x=44, y=34)

                    r_st = {"hov": False, "del_hov": False, "bg_im": None}

                    def _draw_rule(cv=r_cv, r_id=rid, ln=lbl_nom, ls=lbl_sub, st=r_st, cw_r=card_w):
                        is_chk = (r_id in state["regras_sel"])
                        bg_c = "#EFF6F2" if is_chk else ("#F8FAF9" if st["hov"] else "#FFFFFF")
                        bd_c = _EMERALD_ACCENT if is_chk else ("#94A3B8" if st["hov"] else "#D8D6D0")
                        cv.delete("all")
                        bim = _make_box_img(cw_r, card_h, 10, _hex_to_rgba(bg_c), _hex_to_rgba(bd_c), 1.0, master=cv)
                        st["bg_im"] = bim
                        cv.create_image(0, 0, image=bim, anchor="nw")
                        cv.create_image(14, 23, image=chk_imgs[is_chk], anchor="nw")
                        if is_chk:
                            cv.create_line(18, 32, 21, 35, 28, 28, fill="#FFFFFF", width=2, capstyle="round", joinstyle="round")
                        dx = cw_r - 14 - 33
                        dy = card_h // 2
                        cv.create_image(dx, dy, image=del_imgs["hov" if st["del_hov"] else "norm"], anchor="center", tags=("del_btn",))
                        cv.create_text(dx, dy - 0.5, text="Excluir", font=_get_font(9, "semibold"), fill="#DC2626", anchor="center", tags=("del_btn",))
                        cv.tag_bind("del_btn", "<Enter>", lambda _e, s=st, dr=_draw_rule: (s.__setitem__("del_hov", True), dr()))
                        cv.tag_bind("del_btn", "<Leave>", lambda _e, s=st, dr=_draw_rule: (s.__setitem__("del_hov", False), dr()))
                        cv.tag_bind("del_btn", "<Button-1>", lambda _e, r_del=r_id: (_on_del_rule(r_del), "break")[1])
                        ln.set_style(bg=bg_c)
                        ls.set_style(bg=bg_c)

                    def _toggle_rule(_e=None, r_id=rid, dr=_draw_rule):
                        if r_id in state["regras_sel"]:
                            state["regras_sel"].remove(r_id)
                        else:
                            state["regras_sel"].append(r_id)
                        _sync_selected_pill()
                        dr()

                    def _on_del_rule(r_id):
                        delete_cupom_regra(r_id)
                        if r_id in state["regras_sel"]:
                            state["regras_sel"].remove(r_id)
                        _rebuild_rules_list()

                    _draw_rule()
                    for wdg in (r_cv, lbl_nom, lbl_sub):
                        wdg.bind("<Button-1>", _toggle_rule)
                        wdg.bind("<Enter>", lambda _e, s=r_st, dr=_draw_rule: (s.__setitem__("hov", True), dr()))
                        wdg.bind("<Leave>", lambda _e, s=r_st, dr=_draw_rule: (s.__setitem__("hov", False), dr()))
                    if use_scroll:
                        for wdg in (r_cv, lbl_nom, lbl_sub):
                            wdg.bind("<MouseWheel>", lambda e: sc_cv.yview_scroll(-1 * (e.delta // 120), "units"))

            def _rebuild_add_area():
                for ch in add_host.winfo_children():
                    ch.destroy()
                regras = get_all_cupom_regras(force_reload=False)
                _sync_step2_size(len(regras))

                if not state["adding_regra"]:
                    d_cv = tk.Canvas(add_host, width=inner_w, height=40, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
                    d_cv.pack(fill="x")
                    d_imgs = {
                        False: _make_dashed_box_img(inner_w, 40, 10, (255, 255, 255, 255), _hex_to_rgba("#CBD5E1"), master=d_cv),
                        True: _make_dashed_box_img(inner_w, 40, 10, _hex_to_rgba("#F8FAF9"), _hex_to_rgba("#94A3B8"), master=d_cv),
                    }
                    d_cv._imgs = d_imgs
                    d_bg_id = d_cv.create_image(0, 0, image=d_imgs[False], anchor="nw")
                    lbl_add = _CrispText(
                        d_cv, text="+ Criar nova regra", font=_get_font(9.5, "semibold"),
                        fg="#0F172A", bg="#FFFFFF", cursor="hand2",
                    )
                    lbl_add.place(relx=0.5, rely=0.5, anchor="center")

                    def _open_inline(_e=None):
                        state["adding_regra"] = True
                        _rebuild_add_area()

                    for wdg in (d_cv, lbl_add):
                        wdg.bind("<Button-1>", _open_inline)
                        wdg.bind("<Enter>", lambda _e: (d_cv.itemconfig(d_bg_id, image=d_imgs[True]), lbl_add.set_style(bg="#F8FAF9")))
                        wdg.bind("<Leave>", lambda _e: (d_cv.itemconfig(d_bg_id, image=d_imgs[False]), lbl_add.set_style(bg="#FFFFFF")))
                else:
                    in_cv = tk.Canvas(add_host, width=inner_w, height=84, bg="#FFFFFF", bd=0, highlightthickness=0)
                    in_cv.pack(fill="x")
                    in_im = _make_box_img(inner_w, 84, 10, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E2E0DA"), 1.0, master=in_cv)
                    in_cv._im_ref = in_im
                    in_cv.create_image(0, 0, image=in_im, anchor="nw")
                    in_frm = tk.Frame(in_cv, bg="#FAF8F4")
                    in_cv.create_window((12, 10), window=in_frm, width=inner_w - 24, height=64, anchor="nw")
                    in_frm.columnconfigure(0, weight=1)
                    _CrispText(in_frm, text="Nome da nova regra *", font=_get_font(8.8), fg="#475569", bg="#FAF8F4").grid(row=0, column=0, sticky="w", pady=(0, 3))
                    inp_nr = _RoundedEntry(in_frm, placeholder="Ex.: Pedido mínimo de R$ 50,00", height=36, radius=8, bg_outer="#FAF8F4")
                    inp_nr.grid(row=1, column=0, sticky="ew", padx=(0, 8))

                    def _save_nr():
                        nom = inp_nr.get().strip()
                        if not nom:
                            show_app_toast(self._app, self, "Informe o nome da regra.", above_win=dlg)
                            inp_nr.focus_input()
                            return
                        created = add_cupom_regra(nom, "Critério")
                        if created["id"] not in state["regras_sel"]:
                            state["regras_sel"].append(created["id"])
                        state["adding_regra"] = False
                        _rebuild_rules_list()
                        _rebuild_add_area()

                    def _cancel_nr():
                        state["adding_regra"] = False
                        _rebuild_add_area()

                    _PillButton(
                        in_frm, text="Adicionar", font=_get_font(9.2, "semibold"),
                        fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
                        parent_bg="#FAF8F4", radius=8, height=36, padx=14, command=_save_nr,
                    ).grid(row=1, column=1, padx=(0, 6))
                    _PillButton(
                        in_frm, text="Cancelar", font=_get_font(9.2, "semibold"),
                        fg="#475569", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                        parent_bg="#FAF8F4", border_hex="#CBD5E1", radius=8, height=36, padx=12, command=_cancel_nr,
                    ).grid(row=1, column=2)
                    inp_nr._ent.bind("<Return>", lambda _e: (_save_nr(), "break")[1])
                    inp_nr.focus_input()

            _rebuild_rules_list()
            _rebuild_add_area()

            _PillButton(
                foot, text=back_label, font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=14,
                command=back_fn,
            ).pack(side="left")
            _PillButton(
                foot, text="Produtos ›", font=_get_font(9.75, "semibold"),
                fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
                parent_bg="#FFFFFF", radius=8, height=34, padx=18,
                command=next_fn,
            ).pack(side="right")
            _PillButton(
                foot, text="Cancelar", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=16, command=_cancel,
            ).pack(side="right", padx=(0, 8))

            def _after_rules_slide():
                allow_resize[0] = True

            _commit_step(step2_h[0], on_done=_after_rules_slide)

        def _render_step2_geral_regras(direction: int = 1):
            _render_rules_step(
                direction=direction,
                step_num=2,
                hdr_sub="Geral • Selecione ou crie regras",
                eyebrow="GERAL • REGRAS",
                title="Regras do cupom geral",
                subtitle="Ex.: bloqueio se o cliente estiver com pedido em atraso. Crie ou exclua se precisar",
                summary_prefix="Categoria: ",
                summary_value="Geral",
                back_label="‹ Categoria",
                back_fn=lambda: _render_step1(-1),
                next_fn=lambda: _render_step3_geral_produtos(1),
            )

        def _render_step4_indique_regras(direction: int = 1):
            ind_pair = f"{state['cliente']} → {state['cliente_indicado']}"
            _render_rules_step(
                direction=direction,
                step_num=4,
                hdr_sub="Indique e Ganhe • Selecione a regra",
                eyebrow="INDIQUE E GANHE",
                title="Selecione a regra",
                subtitle="Escolha a regra do cupom, ou crie/exclua regras se precisar",
                summary_prefix="Indicação: ",
                summary_value=ind_pair,
                back_label="‹ Cliente Indicado",
                back_fn=lambda: _render_step3_indique_indicado(-1),
                next_fn=lambda: _render_step_cliente_produtos(1),
            )

        def _render_produtos_step(
            direction: int,
            step_num: int,
            hdr_sub: str,
            eyebrow: str,
            back_fn,
            next_fn,
            subtitle: str = "Defina se o desconto vale para todos os produtos ou apenas específicos",
        ):
            state["step"] = step_num
            state["adding_regra"] = False
            body_wrap, foot, _commit_step = _begin_step(direction, hdr_sub)

            _CrispText(
                body_wrap, text=eyebrow, font=_get_font(9, "bold"),
                fg=_EMERALD_ACCENT, bg="#FFFFFF",
            ).pack(anchor="w")
            _CrispText(
                body_wrap, text="Qual produto participa do desconto?", font=_get_font(12, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).pack(anchor="w", pady=(3, 1))
            _CrispText(
                body_wrap, text=subtitle,
                font=_get_font(9), fg="#64748B", bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 12))

            inner_w = w - 52

            # Card segmentado: Participação no desconto * | [Todos os produtos] [Produtos específicos (N)]
            seg_cv = tk.Canvas(body_wrap, width=inner_w, height=54, bg="#FFFFFF", bd=0, highlightthickness=0)
            seg_cv.pack(fill="x")
            seg_imgs = {
                54: _make_box_img(inner_w, 54, 10, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E4E1DA"), 1.0, master=seg_cv),
                248: _make_box_img(inner_w, 248, 10, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E4E1DA"), 1.0, master=seg_cv),
            }
            seg_cv._bg_imgs = seg_imgs
            seg_bg_id = seg_cv.create_image(0, 0, image=seg_imgs[54], anchor="nw")

            _CrispText(
                seg_cv, text="Participação no desconto *", font=_get_font(9.5, "semibold"),
                fg="#0F172A", bg="#FAF8F4",
            ).place(x=14, y=16)

            btns_box = tk.Frame(seg_cv, bg="#FAF8F4")
            btns_box.place(x=inner_w - 12, y=27, anchor="e")

            btn_todos = _PillButton(
                btns_box, text="Todos os produtos", font=_get_font(9, "semibold"),
                fg=_EMERALD_ACCENT, bg_hex="#EFF6F2", hover_hex="#E5F1EA",
                parent_bg="#FAF8F4", border_hex=_EMERALD_ACCENT, radius=8, height=32, padx=12,
                command=lambda: _set_modo("todos"),
            )
            btn_todos.pack(side="left", padx=(0, 8))

            btn_esp = _PillButton(
                btns_box, text=f"Produtos específicos ({len(state['produtos_sel'])})",
                font=_get_font(9, "semibold"),
                fg="#475569", bg_hex="#FFFFFF", hover_hex="#F8FAFC",
                parent_bg="#FAF8F4", border_hex="#CBD5E1", radius=8, height=32, padx=12,
                command=lambda: _set_modo("especificos"),
            )
            btn_esp.pack(side="left")

            prods_host = tk.Frame(seg_cv, bg="#FAF8F4")

            row_w = inner_w - 24 - 14
            chk_imgs = {
                False: _make_box_img(18, 18, 5, (255, 255, 255, 255), _hex_to_rgba("#94A3B8"), 1.0, master=dlg),
                True: _make_box_img(18, 18, 5, _hex_to_rgba(_EMERALD_ACCENT), None, 0, master=dlg),
            }
            row_bg_imgs = {
                False: _make_box_img(row_w, 38, 8, (255, 255, 255, 255), _hex_to_rgba("#E2E8F0"), 1.0, master=dlg),
                True: _make_box_img(row_w, 38, 8, _hex_to_rgba("#EFF6F2"), _hex_to_rgba(_EMERALD_ACCENT), 1.0, master=dlg),
            }
            dlg._prod_chk_imgs = chk_imgs
            dlg._prod_row_bg_imgs = row_bg_imgs

            def _sync_seg_buttons():
                is_todos = (state["produtos_modo"] == "todos")
                btn_todos.set_style(
                    fg=_EMERALD_ACCENT if is_todos else "#475569",
                    bg_hex="#EFF6F2" if is_todos else "#FFFFFF",
                    hover_hex="#E5F1EA" if is_todos else "#F8FAFC",
                    border_hex=_EMERALD_ACCENT if is_todos else "#CBD5E1",
                )
                btn_esp.set_style(
                    text=f"Produtos específicos ({len(state['produtos_sel'])})",
                    fg="#475569" if is_todos else _EMERALD_ACCENT,
                    bg_hex="#FFFFFF" if is_todos else "#EFF6F2",
                    hover_hex="#F8FAFC" if is_todos else "#E5F1EA",
                    border_hex="#CBD5E1" if is_todos else _EMERALD_ACCENT,
                )

            picker_ui: dict[str, object] = {"built": False, "redraw_all": None}

            def _ensure_prods_picker_built():
                if picker_ui["built"]:
                    fn_r = picker_ui.get("redraw_all")
                    if callable(fn_r):
                        fn_r()
                    return
                picker_ui["built"] = True

                all_p = [
                    dict(pr)
                    for pr in (get_all_produtos(force_reload=True, only_active=True) or [])
                    if isinstance(pr, dict)
                ]
                search_wrap = tk.Frame(prods_host, bg="#FAF8F4")
                search_wrap.pack(fill="x", pady=(0, 8))

                list_outer = tk.Frame(prods_host, bg="#FAF8F4", height=142)
                list_outer.pack(fill="x")
                list_outer.pack_propagate(False)
                sb = _ThinScrollbar(list_outer, bg="#FAF8F4", width=8)
                sb.pack(side="right", fill="y", padx=(4, 0))
                p_cv = tk.Canvas(list_outer, bg="#FAF8F4", bd=0, highlightthickness=0)
                p_cv.pack(side="left", fill="both", expand=True)
                p_cv.configure(yscrollcommand=sb.set)
                sb._cmd = p_cv.yview
                p_list = tk.Frame(p_cv, bg="#FAF8F4")
                p_win = p_cv.create_window((0, 0), window=p_list, width=row_w, anchor="nw")
                p_cv.bind("<Configure>", lambda e: p_cv.itemconfig(p_win, width=e.width))
                p_list.bind("<Configure>", lambda _e: p_cv.configure(scrollregion=p_cv.bbox("all")))
                p_cv.bind("<MouseWheel>", lambda e: p_cv.yview_scroll(-1 * (e.delta // 120), "units"))

                row_updaters: list = []
                matched_ids: list[str] = []

                def _draw_filtered_prods(q_txt: str = ""):
                    row_updaters.clear()
                    matched_ids.clear()
                    for ch in p_list.winfo_children():
                        ch.destroy()
                    qn = _norm_text(q_txt)
                    matched = [
                        pr for pr in all_p
                        if not qn or qn in _norm_text(f"{pr.get('nome', '')} {pr.get('categoria', '')}")
                    ]
                    if not matched:
                        _CrispText(p_list, text="Nenhum produto encontrado.", font=_get_font(9), fg="#64748B", bg="#FAF8F4").pack(pady=18)
                        return
                    for idx, pr in enumerate(matched):
                        pid = str(pr.get("id") or pr.get("nome") or idx)
                        matched_ids.append(pid)
                        nom = str(pr.get("nome") or "Produto").strip()
                        cat_p = str(pr.get("categoria") or "").strip()
                        sel0 = pid in state["produtos_sel"]
                        bg_c0 = "#EFF6F2" if sel0 else "#FFFFFF"
                        rc = tk.Canvas(p_list, width=row_w, height=38, bg="#FAF8F4", bd=0, highlightthickness=0, cursor="hand2")
                        rc.pack(fill="x", pady=(0, 4))
                        bg_item = rc.create_image(0, 0, image=row_bg_imgs[sel0], anchor="nw")
                        chk_item = rc.create_image(12, 10, image=chk_imgs[sel0], anchor="nw")
                        tick_item = rc.create_line(
                            16, 19, 19, 22, 26, 15,
                            fill="#FFFFFF", width=2, capstyle="round", joinstyle="round",
                            state=("normal" if sel0 else "hidden"),
                        )
                        ln = _CrispText(rc, text=nom, font=_get_font(9.2, "semibold"), fg="#0F172A", bg=bg_c0, cursor="hand2")
                        ln.place(x=38, y=9)
                        l_cat = None
                        if cat_p:
                            l_cat = _CrispText(rc, text=cat_p, font=_get_font(8.5), fg="#64748B", bg=bg_c0, cursor="hand2")
                            l_cat.place(x=row_w - 12, y=10, anchor="ne")

                        def _redraw_row(c=rc, p_id=pid, bi=bg_item, ci=chk_item, ti=tick_item, l_n=ln, l_c=l_cat):
                            sel = p_id in state["produtos_sel"]
                            bg_c = "#EFF6F2" if sel else "#FFFFFF"
                            c.itemconfig(bi, image=row_bg_imgs[sel])
                            c.itemconfig(ci, image=chk_imgs[sel])
                            c.itemconfig(ti, state=("normal" if sel else "hidden"))
                            l_n.set_style(bg=bg_c)
                            if l_c is not None:
                                l_c.set_style(bg=bg_c)

                        def _tog(_e=None, p_id=pid, dr=_redraw_row):
                            if p_id in state["produtos_sel"]:
                                state["produtos_sel"].remove(p_id)
                            else:
                                state["produtos_sel"].append(p_id)
                            _sync_seg_buttons()
                            dr()

                        row_updaters.append(_redraw_row)
                        rc.bind("<Button-1>", _tog)
                        rc.bind("<MouseWheel>", lambda e: p_cv.yview_scroll(-1 * (e.delta // 120), "units"))
                        for w_ch in rc.winfo_children():
                            w_ch.bind("<Button-1>", _tog)
                            w_ch.bind("<MouseWheel>", lambda e: p_cv.yview_scroll(-1 * (e.delta // 120), "units"))

                picker_ui["redraw_all"] = lambda: [fn() for fn in row_updaters]

                def _select_all_prods():
                    for p_id in matched_ids:
                        if p_id not in state["produtos_sel"]:
                            state["produtos_sel"].append(p_id)
                    _sync_seg_buttons()
                    for fn in row_updaters:
                        fn()

                def _clear_all_prods():
                    state["produtos_sel"].clear()
                    _sync_seg_buttons()
                    for fn in row_updaters:
                        fn()

                inp_ps = _RoundedEntry(
                    search_wrap, placeholder="Buscar produto pelo nome...",
                    initial=state["prod_busca"], height=34, width=320, radius=8, bg_outer="#FAF8F4",
                    on_change=lambda t: (state.__setitem__("prod_busca", t), _draw_filtered_prods(t)),
                )
                inp_ps.pack(side="left", fill="x", expand=True, padx=(0, 8))

                _PillButton(
                    search_wrap, text="Marcar todos", font=_get_font(9, "semibold"),
                    fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                    parent_bg="#FAF8F4", border_hex="#CBD5E1", radius=8, height=34, padx=12,
                    command=_select_all_prods,
                ).pack(side="left", padx=(0, 6))

                _PillButton(
                    search_wrap, text="Limpar", font=_get_font(9, "semibold"),
                    fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                    parent_bg="#FAF8F4", border_hex="#CBD5E1", radius=8, height=34, padx=12,
                    command=_clear_all_prods,
                ).pack(side="left")

                _draw_filtered_prods(state["prod_busca"])

            def _rebuild_prods_picker(sync_win: bool = True):
                if state["produtos_modo"] == "todos":
                    prods_host.place_forget()
                    seg_cv.configure(height=54)
                    seg_cv.itemconfig(seg_bg_id, image=seg_imgs[54])
                    if sync_win:
                        _sync_modal_height(304)
                    return 304
                _ensure_prods_picker_built()
                seg_cv.configure(height=248)
                seg_cv.itemconfig(seg_bg_id, image=seg_imgs[248])
                prods_host.place(x=12, y=54, width=inner_w - 24, height=184)
                if sync_win:
                    _sync_modal_height(498)
                return 498

            def _set_modo(m: str):
                if state["produtos_modo"] == m:
                    return
                state["produtos_modo"] = m
                _sync_seg_buttons()
                _rebuild_prods_picker(sync_win=True)

            def _go_validade():
                if state["produtos_modo"] == "especificos" and not state["produtos_sel"]:
                    show_app_toast(self._app, self, "Selecione ao menos um produto participante.", above_win=dlg)
                    return
                next_fn()

            _sync_seg_buttons()
            step3_h = _rebuild_prods_picker(sync_win=False)

            def _prewarm_prods():
                try:
                    if not dlg.winfo_exists() or state["step"] != step_num:
                        return
                    _get_bg(498)
                    _ensure_prods_picker_built()
                except Exception:
                    pass

            _PillButton(
                foot, text="‹ Voltar", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=14,
                command=back_fn,
            ).pack(side="left")
            _PillButton(
                foot, text="Validade ›", font=_get_font(9.75, "semibold"),
                fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
                parent_bg="#FFFFFF", radius=8, height=34, padx=18, command=_go_validade,
            ).pack(side="right")
            _PillButton(
                foot, text="Cancelar", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=16, command=_cancel,
            ).pack(side="right", padx=(0, 8))

            def _after_prods_slide():
                if state["produtos_modo"] == "todos":
                    dlg.after(15, _prewarm_prods)

            _commit_step(step3_h, on_done=_after_prods_slide)

        def _render_step3_geral_produtos(direction: int = 1):
            _render_produtos_step(
                direction=direction,
                step_num=3,
                hdr_sub="Geral • Produtos participantes",
                eyebrow="GERAL • PRODUTOS DO DESCONTO",
                back_fn=lambda: _render_step2_geral_regras(-1),
                next_fn=lambda: _render_step4_geral_validade(1),
            )

        def _render_step_cliente_produtos(direction: int = 1):
            is_ind = (state["campanha"] == "Indique e Ganhe")
            cli_nom = str(state.get("cliente") or "").strip()
            if is_ind:
                hdr_sub = "Produtos participantes do desconto"
                eyebrow = "PRODUTOS DO DESCONTO"
                sub_txt = "Defina se o desconto vale para todos os produtos ou apenas específicos"
                back_target = lambda: _render_step4_indique_regras(-1)
            else:
                hdr_sub = f"Outros • {cli_nom} • Produtos" if cli_nom else "Outros • Produtos"
                eyebrow = f"OUTROS • {cli_nom.upper()}" if cli_nom else "OUTROS • PRODUTOS DO DESCONTO"
                sub_txt = "Sem regra: escolha os produtos do cupom e siga para a validade"
                back_target = lambda: _render_step2_cliente_campanha(-1)
            _render_produtos_step(
                direction=direction,
                step_num=5,
                hdr_sub=hdr_sub,
                eyebrow=eyebrow,
                subtitle=sub_txt,
                back_fn=back_target,
                next_fn=(
                    (lambda: _render_step_cliente_validade(1))
                    if is_ind
                    else (lambda: _render_step_outros_validade(1))
                ),
            )

        def _render_step_cliente_validade(direction: int = 1):
            state["step"] = 6
            state["adding_regra"] = False
            body_wrap, foot, _commit_step = _begin_step(direction, "Prazo da regra e validade do cupom")

            _CrispText(
                body_wrap, text="VALIDADE E PRAZOS", font=_get_font(9, "bold"),
                fg=_EMERALD_ACCENT, bg="#FFFFFF",
            ).pack(anchor="w")
            _CrispText(
                body_wrap, text="Prazo para cumprir a regra e validade do cupom", font=_get_font(12, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).pack(anchor="w", pady=(3, 1))
            _CrispText(
                body_wrap,
                text="Defina quantos dias há para cumprir a regra e por quantos dias o cupom vale após cumprir",
                font=_get_font(9), fg="#64748B", bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 10))

            inner_w = w - 52
            card_h = 374
            card_cv = tk.Canvas(body_wrap, width=inner_w, height=card_h, bg="#FFFFFF", bd=0, highlightthickness=0)
            card_cv.pack(fill="x")
            card_im = _make_box_img(
                inner_w, card_h, 10, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E4E1DA"), 1.0, master=card_cv,
            )
            card_cv._bg_ref = card_im
            card_cv.create_image(0, 0, image=card_im, anchor="nw")

            _CrispText(
                card_cv, text="Modo de ativação *", font=_get_font(9.5, "semibold"),
                fg="#0F172A", bg="#FAF8F4",
            ).place(x=14, y=12)

            resumo_cv = tk.Canvas(card_cv, width=190, height=26, bg="#FAF8F4", bd=0, highlightthickness=0)
            resumo_cv.place(x=inner_w - 14, y=21, anchor="e")
            resumo_lbl_pre = _CrispText(resumo_cv, text="Resumo:", font=_get_font(8.5), fg="#64748B", bg="#FFFFFF")
            resumo_lbl_val = _CrispText(resumo_cv, text="7 dias de validade", font=_get_font(8.5, "semibold"), fg="#0F172A", bg="#FFFFFF")
            resumo_cache: dict[int, object] = {}

            def _update_resumo(val_txt: str):
                resumo_lbl_val.set_style(text=val_txt)
                pw_pre = resumo_lbl_pre.winfo_reqwidth()
                pw_val = resumo_lbl_val.winfo_reqwidth()
                pill_w = pw_pre + pw_val + 26
                resumo_cv.configure(width=pill_w)
                bim = resumo_cache.get(pill_w)
                if bim is None:
                    bim = _make_box_img(pill_w, 26, 13, (255, 255, 255, 255), _hex_to_rgba("#CBD5E1"), 1.0, master=resumo_cv)
                    resumo_cache[pill_w] = bim
                resumo_cv.delete("all")
                resumo_cv.create_image(0, 0, image=bim, anchor="nw")
                resumo_lbl_pre.place(x=11, y=5)
                resumo_lbl_val.place(x=11 + pw_pre + 4, y=5)

            # Dois cards de modo de ativação
            sub_w = inner_w - 24
            gap_m = 10
            mw = (sub_w - gap_m) // 2
            mh = 68
            mode_defs = [
                ("apos_regra", "Após cumprimento das regras", "Exige cumprir a regra no prazo; depois o cupom vale pelos dias definidos", 0),
                ("sem_regra", "Sem regra / A partir de agora", "Cupom vale direto a partir de agora pelos dias definidos", gap_m),
            ]
            mode_row = tk.Frame(card_cv, bg="#FAF8F4")
            mode_row.place(x=12, y=42, width=sub_w, height=mh)
            mode_widgets = []

            for m_key, m_title, m_desc, m_pad in mode_defs:
                mc = tk.Canvas(mode_row, width=mw, height=mh, bg="#FAF8F4", bd=0, highlightthickness=0, cursor="hand2")
                mc.pack(side="left", padx=(m_pad, 0))
                lt = _CrispText(mc, text=m_title, font=_get_font(9.2, "semibold"), fg="#0F172A", bg="#FFFFFF", cursor="hand2")
                ld = _CrispText(
                    mc, text=m_desc, font=_get_font(8.2), fg="#475569", bg="#FFFFFF",
                    wraplength=mw - 20, cursor="hand2",
                )
                lt.place(x=12, y=9)
                ld.place(x=12, y=29)
                m_st = {"hov": False, "img": None}
                mode_widgets.append((mc, m_key, lt, ld, m_st))

                def _pick_m(_e, k=m_key):
                    if state["modo_ativacao"] == k:
                        return
                    state["modo_ativacao"] = k
                    _redraw_modes()
                    _refresh_all()

                def _ent_m(_e, s=m_st):
                    s["hov"] = True
                    _redraw_modes()

                def _lev_m(_e, s=m_st):
                    s["hov"] = False
                    _redraw_modes()

                for wdg in (mc, lt, ld):
                    wdg.bind("<Button-1>", _pick_m)
                    wdg.bind("<Enter>", _ent_m)
                    wdg.bind("<Leave>", _lev_m)

            def _redraw_modes():
                for mc, m_key, lt, ld, m_st in mode_widgets:
                    sel = (state["modo_ativacao"] == m_key)
                    hov = m_st["hov"]
                    bg_c = "#EFF6F2" if sel else ("#F8FAF9" if hov else "#FFFFFF")
                    bd_c = _EMERALD_ACCENT if sel else ("#94A3B8" if hov else "#E2E8F0")
                    mc.delete("all")
                    im = _make_box_img(mw, mh, 9, _hex_to_rgba(bg_c), _hex_to_rgba(bd_c), 1.0, master=mc)
                    m_st["img"] = im
                    mc.create_image(0, 0, image=im, anchor="nw")
                    lt.set_style(bg=bg_c)
                    ld.set_style(bg=bg_c)

            def _parse_pos_int(raw: str) -> int | None:
                s = "".join(ch for ch in str(raw or "").strip() if ch.isdigit())
                if not s:
                    return None
                n = int(s)
                return n if n >= 1 else None

            # Subcard 1: Prazo p/ cumprir regra (dias) *
            sub_h = 108
            sub1 = tk.Canvas(card_cv, width=sub_w, height=sub_h, bg="#FAF8F4", bd=0, highlightthickness=0)
            sub1.place(x=12, y=118)
            sub1_im = _make_box_img(sub_w, sub_h, 10, (255, 255, 255, 255), _hex_to_rgba("#E2E8F0"), 1.0, master=sub1)
            sub1._bg_ref = sub1_im
            sub1.create_image(0, 0, image=sub1_im, anchor="nw")

            lbl_s1_t = _CrispText(
                sub1, text="Prazo p/ cumprir regra (dias) *", font=_get_font(9, "semibold"),
                fg="#94A3B8", bg="#FFFFFF",
            )
            lbl_s1_t.place(x=12, y=8)

            lock1 = {"flag": False}

            def _on_prazo_change(t: str):
                if lock1["flag"]:
                    return
                n_p = _parse_pos_int(t)
                if n_p is not None:
                    state["prazo_regra_dias"] = str(n_p)
                _refresh_all(from_typing=True)

            inp_prazo = _RoundedEntry(
                sub1, placeholder="Ex.: 5", initial=state["prazo_regra_dias"],
                height=32, width=sub_w - 24, radius=8, bg_outer="#FFFFFF",
                on_change=_on_prazo_change,
            )
            inp_prazo.place(x=12, y=28, width=sub_w - 24, height=32)

            chips1_fr = tk.Frame(sub1, bg="#FFFFFF")
            chips1_fr.place(x=12, y=65)
            chips1_btns: dict[str, _PillButton] = {}

            def _pick_p1(d_k: str):
                if state["modo_ativacao"] != "apos_regra":
                    return
                lock1["flag"] = True
                try:
                    inp_prazo.set(d_k)
                finally:
                    lock1["flag"] = False
                state["prazo_regra_dias"] = d_k
                _refresh_all()

            for p1 in ("3", "5", "7", "10"):
                pb1 = _PillButton(
                    chips1_fr, text=f"{p1}d", font=_get_font(8.5, "semibold"),
                    fg="#94A3B8", bg_hex="#FFFFFF", hover_hex="#F8FAFC",
                    parent_bg="#FFFFFF", border_hex="#E2E8F0", radius=7, height=23, padx=9,
                    command=lambda k=p1: _pick_p1(k),
                )
                pb1.pack(side="left", padx=(0, 6))
                chips1_btns[p1] = pb1

            lbl_s1_cap = _CrispText(
                sub1, text="Se passar desse prazo sem cumprir, o cupom fica inválido",
                font=_get_font(8.3), fg="#94A3B8", bg="#FFFFFF",
            )
            lbl_s1_cap.place(x=12, y=90)

            # Subcard 2: Validade do cupom após regra (dias) *
            sub2 = tk.Canvas(card_cv, width=sub_w, height=sub_h, bg="#FAF8F4", bd=0, highlightthickness=0)
            sub2.place(x=12, y=234)
            sub2_im = _make_box_img(sub_w, sub_h, 10, (255, 255, 255, 255), _hex_to_rgba("#E2E8F0"), 1.0, master=sub2)
            sub2._bg_ref = sub2_im
            sub2.create_image(0, 0, image=sub2_im, anchor="nw")

            _CrispText(
                sub2, text="Validade do cupom após regra (dias) *", font=_get_font(9, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).place(x=12, y=8)

            lock2 = {"flag": False}

            def _on_val_change(t: str):
                if lock2["flag"]:
                    return
                n_v = _parse_pos_int(t)
                if n_v is not None:
                    state["validade_dias"] = str(n_v)
                _refresh_all(from_typing=True)

            inp_val_d = _RoundedEntry(
                sub2, placeholder="Ex.: 7", initial=state["validade_dias"],
                height=32, width=sub_w - 24, radius=8, bg_outer="#FFFFFF",
                on_change=_on_val_change,
            )
            inp_val_d.place(x=12, y=28, width=sub_w - 24, height=32)

            chips2_fr = tk.Frame(sub2, bg="#FFFFFF")
            chips2_fr.place(x=12, y=65)
            chips2_btns: dict[str, _PillButton] = {}

            def _pick_p2(d_k: str):
                lock2["flag"] = True
                try:
                    inp_val_d.set(d_k)
                finally:
                    lock2["flag"] = False
                state["validade_dias"] = d_k
                _refresh_all()

            for p2 in ("7", "15", "30"):
                pb2 = _PillButton(
                    chips2_fr, text=f"{p2}d", font=_get_font(8.5, "semibold"),
                    fg="#334155", bg_hex="#FFFFFF", hover_hex="#F8FAFC",
                    parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=7, height=23, padx=9,
                    command=lambda k=p2: _pick_p2(k),
                )
                pb2.pack(side="left", padx=(0, 6))
                chips2_btns[p2] = pb2

            lbl_s2_cap = _CrispText(
                sub2, text="O cupom valerá por estes dias a partir de agora",
                font=_get_font(8.3), fg="#64748B", bg="#FFFFFF",
            )
            lbl_s2_cap.place(x=12, y=90)

            # Rodapé do card bege: Início: ... | Validade: ...
            ini_fr = tk.Frame(card_cv, bg="#FAF8F4")
            ini_fr.place(x=14, y=349)
            _CrispText(ini_fr, text="Início: ", font=_get_font(8.75), fg="#64748B", bg="#FAF8F4").pack(side="left")
            lbl_ini_v = _CrispText(ini_fr, text="A partir de agora", font=_get_font(8.75, "semibold"), fg="#0F172A", bg="#FAF8F4")
            lbl_ini_v.pack(side="left")

            val_fr = tk.Frame(card_cv, bg="#FAF8F4")
            val_fr.place(x=inner_w - 14, y=349, anchor="ne")
            _CrispText(val_fr, text="Validade: ", font=_get_font(8.75), fg="#64748B", bg="#FAF8F4").pack(side="left")
            lbl_bot_v = _CrispText(val_fr, text="7 dias", font=_get_font(8.75, "semibold"), fg="#0F172A", bg="#FAF8F4")
            lbl_bot_v.pack(side="left")

            def _refresh_all(from_typing: bool = False):
                is_regra = (state["modo_ativacao"] == "apos_regra")
                n_p = _parse_pos_int(inp_prazo.get())
                n_v = _parse_pos_int(inp_val_d.get())

                # Habilita/desabilita Subcard 1 conforme modo de ativação
                lbl_s1_t.set_style(fg="#0F172A" if is_regra else "#94A3B8")
                lbl_s1_cap.set_style(fg="#64748B" if is_regra else "#94A3B8")
                if is_regra:
                    inp_prazo._ent.configure(state="normal", fg="#0B1B33", bg="#FFFFFF")
                else:
                    inp_prazo._ent.configure(state="disabled", disabledforeground="#94A3B8", disabledbackground="#FFFFFF")

                cur_p = str(n_p) if n_p is not None else ""
                for kp, b1 in chips1_btns.items():
                    act1 = (cur_p == kp)
                    if is_regra:
                        b1.set_style(
                            fg=_EMERALD_ACCENT if act1 else "#334155",
                            bg_hex="#EFF6F2" if act1 else "#FFFFFF",
                            hover_hex="#E5F1EA" if act1 else "#F8FAFC",
                            border_hex=_EMERALD_ACCENT if act1 else "#CBD5E1",
                        )
                    else:
                        b1.set_style(
                            fg="#6D9B82" if act1 else "#94A3B8",
                            bg_hex="#F3F8F5" if act1 else "#FFFFFF",
                            hover_hex="#F3F8F5" if act1 else "#FFFFFF",
                            border_hex="#94BEA6" if act1 else "#E2E8F0",
                        )

                cur_v = str(n_v) if n_v is not None else ""
                for kv, b2 in chips2_btns.items():
                    act2 = (cur_v == kv)
                    b2.set_style(
                        fg=_EMERALD_ACCENT if act2 else "#334155",
                        bg_hex="#EFF6F2" if act2 else "#FFFFFF",
                        hover_hex="#E5F1EA" if act2 else "#F8FAFC",
                        border_hex=_EMERALD_ACCENT if act2 else "#CBD5E1",
                    )

                if is_regra:
                    lbl_s2_cap.set_style(text="O cupom valerá por estes dias após cumprir a regra")
                    lbl_ini_v.set_style(text="Após cumprir a regra")
                    if n_p is not None and n_v is not None:
                        _update_resumo(f"{n_p}d regra • {n_v}d cupom")
                        lbl_bot_v.set_style(text=f"{n_p}d regra • {n_v}d cupom")
                    else:
                        _update_resumo("Informe os prazos")
                        lbl_bot_v.set_style(text="--")
                else:
                    lbl_s2_cap.set_style(text="O cupom valerá por estes dias a partir de agora")
                    lbl_ini_v.set_style(text="A partir de agora")
                    if n_v is not None:
                        d_str = f"{n_v} {'dia' if n_v == 1 else 'dias'}"
                        _update_resumo(f"{d_str} de validade")
                        lbl_bot_v.set_style(text=d_str)
                    else:
                        _update_resumo("Informe os dias")
                        lbl_bot_v.set_style(text="--")

            _redraw_modes()
            _refresh_all()

            def _back_cli_prods():
                rp = inp_prazo.get().strip()
                rv = inp_val_d.get().strip()
                if rp:
                    state["prazo_regra_dias"] = rp
                if rv:
                    state["validade_dias"] = rv
                _render_step_cliente_produtos(-1)

            def _go_cli_finalizar():
                n_v = _parse_pos_int(inp_val_d.get())
                if n_v is None:
                    show_app_toast(self._app, self, "Informe quantos dias o cupom vai durar (mínimo 1).", above_win=dlg)
                    inp_val_d.focus_input()
                    return
                if state["modo_ativacao"] == "apos_regra":
                    n_p = _parse_pos_int(inp_prazo.get())
                    if n_p is None:
                        show_app_toast(self._app, self, "Informe o prazo em dias para cumprir a regra (mínimo 1).", above_win=dlg)
                        inp_prazo.focus_input()
                        return
                    state["prazo_regra_dias"] = str(n_p)
                    state["validade_dias"] = str(n_v)
                    state["validade"] = (
                        f"{n_p} {'dia' if n_p == 1 else 'dias'} regra • "
                        f"{n_v} {'dia' if n_v == 1 else 'dias'} cupom"
                    )
                else:
                    state["validade_dias"] = str(n_v)
                    state["validade"] = f"{n_v} {'dia' if n_v == 1 else 'dias'} (a partir de agora)"
                _render_step_cliente_finalizar(1)

            _PillButton(
                foot, text="‹ Produtos", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=14,
                command=_back_cli_prods,
            ).pack(side="left")
            _PillButton(
                foot, text="Finalizar ›", font=_get_font(9.75, "semibold"),
                fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
                parent_bg="#FFFFFF", radius=8, height=34, padx=18, command=_go_cli_finalizar,
            ).pack(side="right")
            _PillButton(
                foot, text="Cancelar", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=16, command=_cancel,
            ).pack(side="right", padx=(0, 8))

            inp_val_d._ent.bind("<Return>", lambda _e: (_go_cli_finalizar(), "break")[1])
            body_wrap.update_idletasks()
            step_cv_h = max(576, body_wrap.winfo_reqheight() + 174)
            _commit_step(step_cv_h, on_done=inp_val_d.focus_input)

        def _render_simple_validade_step(
            direction: int,
            step_num: int,
            hdr_sub: str,
            eyebrow: str,
            subtitle: str,
            back_fn,
            next_fn,
        ):
            state["step"] = step_num
            state["adding_regra"] = False
            body_wrap, foot, _commit_step = _begin_step(direction, hdr_sub)

            _CrispText(
                body_wrap, text=eyebrow, font=_get_font(9, "bold"),
                fg=_EMERALD_ACCENT, bg="#FFFFFF",
            ).pack(anchor="w")
            _CrispText(
                body_wrap, text="Validade do cupom", font=_get_font(12, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).pack(anchor="w", pady=(3, 1))
            _CrispText(
                body_wrap, text=subtitle,
                font=_get_font(9), fg="#64748B", bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 12))

            inner_w = w - 52
            card_h = 226
            card_cv = tk.Canvas(body_wrap, width=inner_w, height=card_h, bg="#FFFFFF", bd=0, highlightthickness=0)
            card_cv.pack(fill="x")
            card_im = _make_box_img(
                inner_w, card_h, 10, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E4E1DA"), 1.0, master=card_cv,
            )
            card_cv._bg_ref = card_im
            card_cv.create_image(0, 0, image=card_im, anchor="nw")

            _CrispText(
                card_cv, text="Validade do cupom *", font=_get_font(9.5, "semibold"),
                fg="#0F172A", bg="#FAF8F4",
            ).place(x=14, y=13)

            # Badge de resumo no topo direito do card
            resumo_cv = tk.Canvas(card_cv, width=180, height=26, bg="#FAF8F4", bd=0, highlightthickness=0)
            resumo_cv.place(x=inner_w - 14, y=22, anchor="e")
            resumo_lbl_pre = _CrispText(resumo_cv, text="Resumo:", font=_get_font(8.5), fg="#64748B", bg="#FFFFFF")
            resumo_lbl_val = _CrispText(resumo_cv, text="7 dias de validade", font=_get_font(8.5, "semibold"), fg="#0F172A", bg="#FFFFFF")
            resumo_cache: dict[int, object] = {}

            def _update_resumo_pill(val_txt: str):
                resumo_lbl_val.set_style(text=val_txt)
                pw_pre = resumo_lbl_pre.winfo_reqwidth()
                pw_val = resumo_lbl_val.winfo_reqwidth()
                pill_w = pw_pre + pw_val + 26
                resumo_cv.configure(width=pill_w)
                bim = resumo_cache.get(pill_w)
                if bim is None:
                    bim = _make_box_img(pill_w, 26, 13, (255, 255, 255, 255), _hex_to_rgba("#CBD5E1"), 1.0, master=resumo_cv)
                    resumo_cache[pill_w] = bim
                resumo_cv.delete("all")
                resumo_cv.create_image(0, 0, image=bim, anchor="nw")
                resumo_lbl_pre.place(x=11, y=5)
                resumo_lbl_val.place(x=11 + pw_pre + 4, y=5)

            # Subcard branco interno: Por quantos dias o cupom vai durar? *
            sub_w = inner_w - 24
            sub_h = 136
            sub_cv = tk.Canvas(card_cv, width=sub_w, height=sub_h, bg="#FAF8F4", bd=0, highlightthickness=0)
            sub_cv.place(x=12, y=46)
            sub_im = _make_box_img(
                sub_w, sub_h, 10, (255, 255, 255, 255), _hex_to_rgba("#E2E8F0"), 1.0, master=sub_cv,
            )
            sub_cv._bg_ref = sub_im
            sub_cv.create_image(0, 0, image=sub_im, anchor="nw")

            _CrispText(
                sub_cv, text="Por quantos dias o cupom vai durar? *", font=_get_font(9.2, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).place(x=14, y=12)

            syncing_guard = {"lock": False}

            def _parse_dias_int(raw: str) -> int | None:
                s = "".join(ch for ch in str(raw or "").strip() if ch.isdigit())
                if not s:
                    return None
                n = int(s)
                return n if n >= 1 else None

            chips_fr = tk.Frame(sub_cv, bg="#FFFFFF")
            chips_fr.place(x=14, y=80)
            chip_btns: dict[str, _PillButton] = {}

            _CrispText(
                sub_cv, text="O cupom valerá por estes dias a partir de agora",
                font=_get_font(8.5), fg="#64748B", bg="#FFFFFF",
            ).place(x=14, y=111)

            # Rodapé informativo dentro do card bege
            ini_fr = tk.Frame(card_cv, bg="#FAF8F4")
            ini_fr.place(x=14, y=194)
            _CrispText(ini_fr, text="Início: ", font=_get_font(8.75), fg="#64748B", bg="#FAF8F4").pack(side="left")
            _CrispText(ini_fr, text="A partir de agora", font=_get_font(8.75, "semibold"), fg="#0F172A", bg="#FAF8F4").pack(side="left")

            val_fr = tk.Frame(card_cv, bg="#FAF8F4")
            val_fr.place(x=inner_w - 14, y=194, anchor="ne")
            _CrispText(val_fr, text="Validade: ", font=_get_font(8.75), fg="#64748B", bg="#FAF8F4").pack(side="left")
            lbl_bot_val = _CrispText(val_fr, text="7 dias", font=_get_font(8.75, "semibold"), fg="#0F172A", bg="#FAF8F4")
            lbl_bot_val.pack(side="left")

            def _refresh_validade_ui(raw_txt: str):
                n_dias = _parse_dias_int(raw_txt)
                if n_dias is not None:
                    d_str = f"{n_dias} {'dia' if n_dias == 1 else 'dias'}"
                    _update_resumo_pill(f"{d_str} de validade")
                    lbl_bot_val.set_style(text=d_str)
                    state["validade_dias"] = str(n_dias)
                else:
                    _update_resumo_pill("Informe os dias")
                    lbl_bot_val.set_style(text="--")
                cur_d = str(n_dias) if n_dias is not None else ""
                for key_d, c_btn in chip_btns.items():
                    active = (cur_d == key_d)
                    c_btn.set_style(
                        fg=_EMERALD_ACCENT if active else "#334155",
                        bg_hex="#EFF6F2" if active else "#FFFFFF",
                        hover_hex="#E5F1EA" if active else "#F8FAFC",
                        border_hex=_EMERALD_ACCENT if active else "#CBD5E1",
                    )

            def _on_dias_change(t: str):
                if syncing_guard["lock"]:
                    return
                _refresh_validade_ui(t)

            inp_dias = _RoundedEntry(
                sub_cv, placeholder="Ex.: 7", initial=state["validade_dias"],
                height=36, width=sub_w - 28, radius=8, bg_outer="#FFFFFF",
                on_change=_on_dias_change,
            )
            inp_dias.place(x=14, y=36, width=sub_w - 28, height=36)

            def _pick_preset(d_key: str):
                syncing_guard["lock"] = True
                try:
                    inp_dias.set(d_key)
                finally:
                    syncing_guard["lock"] = False
                _refresh_validade_ui(d_key)

            for p_dias in ("7", "15", "30"):
                pb = _PillButton(
                    chips_fr, text=f"{p_dias}d", font=_get_font(8.8, "semibold"),
                    fg="#334155", bg_hex="#FFFFFF", hover_hex="#F8FAFC",
                    parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=7, height=26, padx=10,
                    command=lambda k=p_dias: _pick_preset(k),
                )
                pb.pack(side="left", padx=(0, 6))
                chip_btns[p_dias] = pb

            _refresh_validade_ui(state["validade_dias"])

            def _back_prods():
                raw_s = inp_dias.get().strip()
                if raw_s:
                    state["validade_dias"] = raw_s
                back_fn()

            def _go_finalizar():
                n_dias = _parse_dias_int(inp_dias.get())
                if n_dias is None:
                    show_app_toast(self._app, self, "Informe quantos dias o cupom vai durar (mínimo 1).", above_win=dlg)
                    inp_dias.focus_input()
                    return
                state["validade_dias"] = str(n_dias)
                state["validade"] = f"{n_dias} {'dia' if n_dias == 1 else 'dias'} (a partir de agora)"
                next_fn()

            _PillButton(
                foot, text="‹ Produtos", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=14,
                command=_back_prods,
            ).pack(side="left")
            _PillButton(
                foot, text="Finalizar ›", font=_get_font(9.75, "semibold"),
                fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
                parent_bg="#FFFFFF", radius=8, height=34, padx=18, command=_go_finalizar,
            ).pack(side="right")
            _PillButton(
                foot, text="Cancelar", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=16, command=_cancel,
            ).pack(side="right", padx=(0, 8))

            inp_dias._ent.bind("<Return>", lambda _e: (_go_finalizar(), "break")[1])
            _commit_step(468, on_done=inp_dias.focus_input)

        def _render_step4_geral_validade(direction: int = 1):
            _render_simple_validade_step(
                direction=direction,
                step_num=4,
                hdr_sub="Geral • Validade do cupom",
                eyebrow="GERAL • VALIDADE DO CUPOM",
                subtitle="Sem prazo para cumprir regra: informe apenas quantos dias o cupom vale",
                back_fn=lambda: _render_step3_geral_produtos(-1),
                next_fn=lambda: _render_step5_geral_finalizar(1),
            )

        def _render_step_outros_validade(direction: int = 1):
            cli_nom = str(state.get("cliente") or "").strip()
            _render_simple_validade_step(
                direction=direction,
                step_num=6,
                hdr_sub=f"Outros • {cli_nom} • Validade do cupom" if cli_nom else "Outros • Validade do cupom",
                eyebrow=f"OUTROS • {cli_nom.upper()}" if cli_nom else "OUTROS • VALIDADE DO CUPOM",
                subtitle="Sem regra: defina quantos dias o cupom vai durar a partir de agora",
                back_fn=lambda: _render_step_cliente_produtos(-1),
                next_fn=lambda: _render_step_cliente_finalizar(1),
            )

        def _render_finalizar_step(
            direction: int,
            step_num: int,
            hdr_sub: str,
            eyebrow: str,
            title: str,
            subtitle: str,
            back_fn,
            show_rules: bool = True,
        ):
            state["step"] = step_num
            state["adding_regra"] = False
            body_wrap, foot, _commit_step = _begin_step(direction, hdr_sub)

            _CrispText(
                body_wrap, text=eyebrow, font=_get_font(9, "bold"),
                fg=_EMERALD_ACCENT, bg="#FFFFFF",
            ).pack(anchor="w")
            _CrispText(
                body_wrap, text=title, font=_get_font(12, "semibold"),
                fg="#0F172A", bg="#FFFFFF",
            ).pack(anchor="w", pady=(3, 1))
            _CrispText(
                body_wrap, text=subtitle, font=_get_font(9), fg="#64748B", bg="#FFFFFF",
            ).pack(anchor="w", pady=(0, 12))

            inner_w = w - 52
            is_cli = (state["categoria"] == "Cliente específico")
            all_regras = {r["id"]: r for r in (get_all_cupom_regras(force_reload=False) or [])}
            sel_regras = [all_regras[rid] for rid in state["regras_sel"] if rid in all_regras]

            rules_sum_wrap = tk.Frame(body_wrap, bg="#FFFFFF")
            rules_sum_wrap.pack(fill="x")

            def _make_rule_summary_card(parent_f, cw_r: int, title_r: str, sub_r: str, pill_r: str):
                ch_r = 58
                rc = tk.Canvas(parent_f, width=cw_r, height=ch_r, bg="#FFFFFF", bd=0, highlightthickness=0)
                rc.pack(fill="x", pady=(0, 6))
                rim = _make_box_img(cw_r, ch_r, 10, _hex_to_rgba("#FAF8F4"), _hex_to_rgba("#E4E1DA"), 1.0, master=rc)
                rc._bg_ref = rim
                rc.create_image(0, 0, image=rim, anchor="nw")
                _CrispText(rc, text=title_r, font=_get_font(9.5, "semibold"), fg="#0F172A", bg="#FAF8F4").place(x=14, y=10)
                _CrispText(rc, text=sub_r, font=_get_font(8.5), fg="#64748B", bg="#FAF8F4").place(x=14, y=31)

                # Pill direita com texto completo do critério
                f_pill = tkfont.Font(font=_get_font(8.5), root=rc)
                pw_txt = int(f_pill.measure(pill_r))
                pill_w = min(cw_r - 220, max(84, pw_txt + 24))
                p_cv = tk.Canvas(rc, width=pill_w, height=28, bg="#FAF8F4", bd=0, highlightthickness=0)
                p_cv.place(x=cw_r - 12, y=ch_r // 2, anchor="e")
                pim = _make_box_img(pill_w, 28, 8, (255, 255, 255, 255), _hex_to_rgba("#CBD5E1"), 1.0, master=p_cv)
                p_cv._bg_ref = pim
                p_cv.create_image(0, 0, image=pim, anchor="nw")
                _CrispText(p_cv, text=pill_r, font=_get_font(8.5), fg="#1E293B", bg="#FFFFFF").place(relx=0.5, rely=0.5, anchor="center")

            if not show_rules:
                _make_rule_summary_card(
                    rules_sum_wrap, inner_w,
                    f"Cliente: {state['cliente'] or '-'}", "Campanha: Outros",
                    state["validade"] or "7 dias (a partir de agora)",
                )
                rules_h = 64
            elif not sel_regras:
                _make_rule_summary_card(
                    rules_sum_wrap, inner_w,
                    "Nenhuma regra restritiva selecionada",
                    f"Cliente: {state['cliente']}" if is_cli else "Critério livre",
                    f"Indicado: {state['cliente_indicado']}" if (is_cli and state["cliente_indicado"]) else "Aplicável a todos os clientes",
                )
                rules_h = 64
            elif len(sel_regras) == 1:
                reg0 = sel_regras[0]
                crit0 = (
                    "Bloqueia se houver pedido em atraso"
                    if reg0["id"] == "regra_sem_atraso"
                    else (reg0.get("criterio") or "Critério ativo")
                )
                _make_rule_summary_card(
                    rules_sum_wrap, inner_w, reg0["nome"], reg0.get("sub") or "Critério", crit0,
                )
                rules_h = 64
            else:
                sc_box = tk.Frame(rules_sum_wrap, bg="#FFFFFF", height=120)
                sc_box.pack(fill="x")
                sc_box.pack_propagate(False)
                sb_r = _ThinScrollbar(sc_box, bg="#FFFFFF", width=8)
                sb_r.pack(side="right", fill="y", padx=(4, 0))
                r_cv = tk.Canvas(sc_box, bg="#FFFFFF", bd=0, highlightthickness=0)
                r_cv.pack(side="left", fill="both", expand=True)
                r_cv.configure(yscrollcommand=sb_r.set)
                sb_r._cmd = r_cv.yview
                r_list = tk.Frame(r_cv, bg="#FFFFFF")
                r_win = r_cv.create_window((0, 0), window=r_list, width=inner_w - 14, anchor="nw")
                r_cv.bind("<Configure>", lambda e: r_cv.itemconfig(r_win, width=e.width))
                r_list.bind("<Configure>", lambda _e: r_cv.configure(scrollregion=r_cv.bbox("all")))
                r_cv.bind("<MouseWheel>", lambda e: r_cv.yview_scroll(-1 * (e.delta // 120), "units"))
                for reg in sel_regras:
                    crit = (
                        "Bloqueia se houver pedido em atraso"
                        if reg["id"] == "regra_sem_atraso"
                        else (reg.get("criterio") or "Critério ativo")
                    )
                    _make_rule_summary_card(r_list, inner_w - 14, reg["nome"], reg.get("sub") or "Critério", crit)
                rules_h = 122

            # Linha de 3 colunas: Nome/Código * | Tipo de Desconto * | Valor do Desconto *
            r_form = tk.Frame(body_wrap, bg="#FFFFFF")
            r_form.pack(fill="x", pady=(8, 4))
            r_form.columnconfigure(0, weight=38, uniform="w_gfin")
            r_form.columnconfigure(1, weight=34, uniform="w_gfin")
            r_form.columnconfigure(2, weight=28, uniform="w_gfin")

            f0 = tk.Frame(r_form, bg="#FFFFFF")
            f0.grid(row=0, column=0, sticky="ew", padx=(0, 10))
            _CrispText(f0, text="Nome / Código do Cupom *", font=_get_font(9, "semibold"), fg="#0F172A", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
            inp_cod = _RoundedEntry(
                f0, placeholder="EX.: BEMVINDO10", initial=state["codigo"], height=36, width=200, radius=8,
            )
            inp_cod.pack(fill="x")

            f2 = tk.Frame(r_form, bg="#FFFFFF")
            f2.grid(row=0, column=2, sticky="ew")
            lbl_val_h = _CrispText(f2, text="Valor do Desconto *", font=_get_font(9, "semibold"), fg="#0F172A", bg="#FFFFFF")
            lbl_val_h.pack(anchor="w", pady=(0, 4))

            def _val_title(tipo_k: str) -> str:
                if state.get("produtos_modo") == "especificos" and "Percentual" not in str(tipo_k or ""):
                    return "Desconto por Un. (R$) *"
                return "Valor do Desconto *"

            def _val_ph(tipo_k: str) -> str:
                return "%  10" if "Percentual" in str(tipo_k or "") else ("R$  0,50" if state.get("produtos_modo") == "especificos" else "R$  15,00")

            lbl_val_h.set_style(text=_val_title(state["tipo"]))
            inp_val = _RoundedEntry(
                f2, placeholder=_val_ph(state["tipo"]), initial=state["valor"], height=36, width=148, radius=8,
            )
            inp_val.pack(fill="x")

            def _on_tipo_change(new_k: str, _lbl=None):
                state["tipo"] = new_k
                lbl_val_h.set_style(text=_val_title(new_k))
                inp_val._placeholder = _val_ph(new_k)
                if inp_val._is_ph:
                    inp_val.set("")

            f1 = tk.Frame(r_form, bg="#FFFFFF")
            f1.grid(row=0, column=1, sticky="ew", padx=(0, 10))
            _CrispText(f1, text="Tipo de Desconto *", font=_get_font(9, "semibold"), fg="#0F172A", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
            sel_tipo = _RoundedSelect(
                f1,
                options=[("Percentual (%)", "Percentual (%)"), ("Valor Fixo (R$)", "Valor Fixo (R$)")],
                selected_key=state["tipo"], height=36, radius=8, anchor_inside_top=True, on_change=_on_tipo_change,
            )
            sel_tipo.pack(fill="x")
            state["sel_refs"].append(sel_tipo)

            def _back():
                state["codigo"] = inp_cod.get()
                state["tipo"] = sel_tipo.get()
                state["valor"] = inp_val.get()
                back_fn()

            def _save():
                cod = inp_cod.get().strip().upper()
                if not cod:
                    show_app_toast(self._app, self, "Informe o nome / código do cupom.", above_win=dlg)
                    inp_cod.focus_input()
                    return
                val = _parse_num_br(inp_val.get(), -1.0)
                if val <= 0:
                    show_app_toast(self._app, self, "Informe um valor de desconto válido.", above_win=dlg)
                    inp_val.focus_input()
                    return
                cli_s = state["cliente"].strip() if is_cli else ""
                desc_s = (
                    f"Indicação: {cli_s} → {state['cliente_indicado']}"
                    if (is_cli and state["campanha"] == "Indique e Ganhe" and state["cliente_indicado"])
                    else (state["descricao_orig"] if state["is_edit"] else "")
                )
                payload = {
                    "codigo": cod,
                    "categoria": f"Cliente específico ({cli_s})" if cli_s else "Geral",
                    "cliente_especifico": cli_s,
                    "tipo": sel_tipo.get() or "Percentual (%)",
                    "valor": val,
                    "validade": state["validade"] or "7 dias (a partir de agora)",
                    "ativo": state["ativo"] if state["is_edit"] else True,
                    "regras": list(state["regras_sel"]) if show_rules else [],
                    "participacao_produtos": state["produtos_modo"],
                    "produtos_ids": list(state["produtos_sel"]) if state["produtos_modo"] == "especificos" else [],
                    "descricao": desc_s,
                    "campanha": state["campanha"] if is_cli else "",
                    "cliente_indicado": state["cliente_indicado"] if (is_cli and state["campanha"] == "Indique e Ganhe") else "",
                    "modo_ativacao": state["modo_ativacao"] if (is_cli and state["campanha"] == "Indique e Ganhe") else "sem_regra",
                    "prazo_regra_dias": state["prazo_regra_dias"] if (is_cli and state["campanha"] == "Indique e Ganhe" and state["modo_ativacao"] == "apos_regra") else "",
                    "validade_dias": state["validade_dias"],
                }
                if state["edit_id"] is not None:
                    payload["id"] = state["edit_id"]
                save_cupom(payload)
                _cancel()
                self.refresh_data()
                if self._app is not None:
                    for pid in ("balcao", "caixa"):
                        pg = getattr(self._app, "_pages", {}).get(pid)
                        if pg is not None and hasattr(pg, "sync_cupons_and_grid"):
                            try:
                                pg.sync_cupons_and_grid()
                            except Exception:
                                pass
                show_app_toast(
                    self._app,
                    self,
                    f"Cupom '{cod}' atualizado!" if state["is_edit"] else f"Cupom '{cod}' cadastrado!",
                )

            _PillButton(
                foot, text="‹ Validade", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=14, command=_back,
            ).pack(side="left")
            _PillButton(
                foot, text="Salvar Cupom", font=_get_font(9.75, "semibold"),
                fg="#FFFFFF", bg_hex=_EMERALD_ACCENT, hover_hex=_EMERALD_HOVER,
                parent_bg="#FFFFFF", radius=8, height=34, padx=18, command=_save,
            ).pack(side="right")
            _PillButton(
                foot, text="Cancelar", font=_get_font(9.5, "semibold"),
                fg="#1E293B", bg_hex="#FFFFFF", hover_hex="#F1F5F9",
                parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=34, padx=16, command=_cancel,
            ).pack(side="right", padx=(0, 8))

            inp_val._ent.bind("<Return>", lambda _e: (_save(), "break")[1])
            _commit_step(314 + rules_h, on_done=inp_cod.focus_input)

        def _render_step5_geral_finalizar(direction: int = 1):
            _render_finalizar_step(
                direction=direction,
                step_num=5,
                hdr_sub="Geral • Finalizar cupom",
                eyebrow="GERAL • FINALIZAR CUPOM",
                title="Regras e dados do desconto",
                subtitle="Confirme os critérios das regras e informe código, tipo e valor do desconto",
                back_fn=lambda: _render_step4_geral_validade(-1),
                show_rules=True,
            )

        def _render_step_cliente_finalizar(direction: int = 1):
            is_ind = (state["campanha"] == "Indique e Ganhe")
            _render_finalizar_step(
                direction=direction,
                step_num=7,
                hdr_sub="Indique e Ganhe • Finalizar" if is_ind else "Cliente específico • Finalizar",
                eyebrow="INDIQUE E GANHE • FINALIZAR" if is_ind else "CLIENTE ESPECÍFICO • FINALIZAR",
                title="Regras e dados do desconto" if is_ind else "Dados do desconto",
                subtitle=(
                    "Informe os valores das regras e o nome, tipo e valor do desconto"
                    if is_ind
                    else "Informe o nome, tipo e valor do desconto"
                ),
                back_fn=(
                    (lambda: _render_step_cliente_validade(-1))
                    if is_ind
                    else (lambda: _render_step_outros_validade(-1))
                ),
                show_rules=is_ind,
            )

        _render_step1(0)
        reveal_rounded_modal(dlg, scrim, top, w, cur_h, x, y, radius=14)
        # Remove WS_EX_LAYERED após abertura para evitar realocação de superfície DWM ao redimensionar.
        try:
            import ctypes
            u32 = ctypes.windll.user32
            hwnd_d = u32.GetAncestor(dlg.winfo_id(), 2) or dlg.winfo_id()
            ex = u32.GetWindowLongW(hwnd_d, -20)
            if ex & 0x00080000:
                u32.SetWindowLongW(hwnd_d, -20, ex & ~0x00080000)
        except Exception:
            pass
        state["shown"] = True
        dlg.focus_force()

    def open_cupom_modal(self, cupom: dict | None = None):
        self.open_novo_cupom_wizard(cupom=cupom)
