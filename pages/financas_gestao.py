"""
PDV - Ponto de Venda
Tela: Gestão -> Finanças (Fluxo de Caixa, Entradas x Saídas, DRE Simplificado, A Receber e Movimentações)
Visual limpo no padrão creme (#F6F4ED) com cards brancos flutuantes, gráficos vetoriais e texto ClearType.
"""

import calendar
import csv
import datetime
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog
from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from components.ui_primitives import ViewportScroller, create_modal_scrim, scroll_canvas_wheel
from data.financas_db import (
    add_financas_despesa,
    add_pagamento_despesa,
    delete_financas_lancamento,
    delete_recorrente_ocorrencia,
    get_despesas_para_abater,
)
from data.gestao_db import get_financas_data
from pages.area_admin import (
    _C,
    _CrispText,
    _FloatingCard,
    _PillButton,
    _ThinScrollbar,
    _create_layered_popover,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _make_search_icon,
    _make_trash_icon,
    _place_layered_popover,
)
from pages.relatorios_gestao import _pil_font, preset_period
from pages.resumo_clientes import _format_brl, _make_calendar_icon
from pages.historico_cliente import _parse_date_br


_EMERALD = "#14532D"
_DANGER = "#C62828"
_CF_GREEN = "#1B4332"
_CF_RED = "#9E1B1B"


class _CashFlowLineChart(tk.Canvas):
    """Gráfico de linhas duplo (Entradas vs. Saídas) de alta nitidez com tooltip diário."""

    def __init__(self, parent, bg: str = "#FFFFFF", height: int = 238):
        super().__init__(parent, bg=bg, height=height, bd=0, highlightthickness=0)
        self._series: list[dict] = []
        self._pts_xy: list[tuple[float, float, float]] = []  # (x, y_ent, y_sai)
        self._last_size = (0, 0)
        self._hover_idx: int | None = None
        self._chart_photo = None
        self._tooltip_photos: dict[int, ImageTk.PhotoImage] = {}
        self._render_after_id = None
        self._hq_after_id = None

        self.bind("<Configure>", self._on_configure)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)

    def set_data(self, series: list[dict]):
        self._series = list(series or [])
        self._hover_idx = None
        self._tooltip_photos.clear()
        w_cur = int(self.winfo_width() or 0)
        if w_cur >= 80:
            self._schedule_render(immediate=True, fast=False)
        else:
            self._last_size = (0, 0)

    def _on_configure(self, event):
        sz = (int(event.width), int(event.height))
        if sz[0] < 80 or sz[1] < 80 or sz == self._last_size:
            return
        self._last_size = sz
        try:
            in_drag = bool(getattr(self.winfo_toplevel(), "_in_native_resize", False))
        except Exception:
            in_drag = False
        self._schedule_render(immediate=True, fast=in_drag)

    def _schedule_render(self, immediate: bool = False, fast: bool = False):
        if self._render_after_id is not None:
            try:
                self.after_cancel(self._render_after_id)
            except Exception:
                pass
            self._render_after_id = None
        if self._hq_after_id is not None:
            try:
                self.after_cancel(self._hq_after_id)
            except Exception:
                pass
            self._hq_after_id = None
        if immediate:
            self._render_chart(fast=fast)
            if fast:
                self._hq_after_id = self.after(180, self._upgrade_hq)
        else:
            self._render_after_id = self.after(12, lambda: self._render_chart(fast=False))

    def _upgrade_hq(self):
        self._hq_after_id = None
        try:
            if getattr(self.winfo_toplevel(), "_in_native_resize", False):
                self._hq_after_id = self.after(180, self._upgrade_hq)
                return
        except Exception:
            pass
        self._render_chart(fast=False)

    def _render_chart(self, fast: bool = False):
        self._render_after_id = None
        if not fast:
            self._hq_after_id = None
        w = max(120, int(self.winfo_width() or self._last_size[0] or 700))
        h = max(120, int(self.winfo_height() or self._last_size[1] or 238))
        self.delete("all")
        self._pts_xy = []
        if not fast:
            self._tooltip_photos.clear()

        if not self._series:
            self.create_text(
                w // 2,
                h // 2,
                text="Nenhuma movimentação financeira no período.",
                font=_get_font(10.5),
                fill="#64748B",
            )
            return

        max_v = max((max(float(p.get("entradas") or 0.0), float(p.get("saidas") or 0.0)) for p in self._series), default=0.0)
        y_top = max(20.0, max_v * 1.15) if max_v > 0 else 100.0
        n = len(self._series)

        if fast:
            pad_l, pad_t, pad_r, pad_b = 68, 16, 26, 32
            x0, x1 = pad_l, max(pad_l + 40, w - pad_r)
            y0, y1 = pad_t, max(pad_t + 40, h - pad_b)
            plot_w, plot_h = x1 - x0, y1 - y0
            f_ax = _get_font(8.8)

            for i in range(5):
                frac = i / 4.0
                yy = int(round(y1 - frac * plot_h))
                self.create_line(x0, yy, x1, yy, fill="#E5E7EB", width=1, dash=(5, 4))
                tick_v = int(round(y_top * frac))
                self.create_text(x0 - 10, yy, text=f"R$ {tick_v}", font=f_ax, fill="#64748B", anchor="e")

            pts_e_1x, pts_s_1x = [], []
            for idx, pt in enumerate(self._series):
                px = (x0 + plot_w * 0.5) if n == 1 else (x0 + (idx / (n - 1)) * plot_w)
                ve = float(pt.get("entradas") or 0.0)
                vs = float(pt.get("saidas") or 0.0)
                py_e = y1 - (min(max(ve, 0.0), y_top) / y_top) * plot_h
                py_s = y1 - (min(max(vs, 0.0), y_top) / y_top) * plot_h
                pts_e_1x.append((px, py_e))
                pts_s_1x.append((px, py_s))
                self._pts_xy.append((px, py_e, py_s))

            max_labels = max(2, int(plot_w // 64))
            step_lbl = max(1, (n + max_labels - 1) // max_labels)
            for idx, pt in enumerate(self._series):
                if idx % step_lbl != 0 and idx != n - 1:
                    continue
                self.create_text(pts_e_1x[idx][0], y1 + 13, text=str(pt.get("label") or ""), font=f_ax, fill="#475569", anchor="center")

            if len(pts_s_1x) >= 2:
                self.create_line([c for p in pts_s_1x for c in p], fill=_CF_RED, width=2.2)
            if len(pts_e_1x) >= 2:
                self.create_line([c for p in pts_e_1x for c in p], fill=_CF_GREEN, width=2.4)
            for px, py in pts_e_1x:
                self.create_oval(px - 4.5, py - 4.5, px + 4.5, py + 4.5, fill=_CF_GREEN, outline="#FFFFFF", width=1.6)
            for px, py in pts_s_1x:
                self.create_oval(px - 4.2, py - 4.2, px + 4.2, py + 4.2, fill="#FFFFFF", outline=_CF_RED, width=2.2)
            return

        scale = 2
        W, H = w * scale, h * scale
        im = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(im)

        pad_l, pad_t, pad_r, pad_b = 68 * scale, 16 * scale, 26 * scale, 32 * scale
        x0 = pad_l
        x1 = max(x0 + 40 * scale, W - pad_r)
        y0 = pad_t
        y1 = max(y0 + 40 * scale, H - pad_b)
        plot_w = x1 - x0
        plot_h = y1 - y0

        f_axis = _pil_font(10.5 * scale, bold=False)
        f_x = _pil_font(10.2 * scale, bold=True)
        grid_color = (229, 231, 235)
        y_text_color = (100, 116, 139)
        x_text_color = (71, 85, 105)

        for i in range(5):
            frac = i / 4.0
            yy = int(round(y1 - frac * plot_h))
            dash_len = 5 * scale
            gap_len = 4 * scale
            cx = x0
            while cx < x1:
                seg_end = min(x1, cx + dash_len)
                d.line([(cx, yy), (seg_end, yy)], fill=grid_color, width=scale)
                cx += dash_len + gap_len

            tick_v = int(round(y_top * frac))
            lbl = f"R$ {tick_v}"
            bb = d.textbbox((0, 0), lbl, font=f_axis)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            d.text((x0 - 10 * scale - tw - bb[0], yy - th // 2 - bb[1]), lbl, font=f_axis, fill=y_text_color)

        pts_e_s = []
        pts_s_s = []
        self._pts_xy = []
        for idx, pt in enumerate(self._series):
            px_s = (x0 + plot_w * 0.5) if n == 1 else (x0 + (idx / (n - 1)) * plot_w)
            ve = float(pt.get("entradas") or 0.0)
            vs = float(pt.get("saidas") or 0.0)
            py_e_s = y1 - (min(max(ve, 0.0), y_top) / y_top) * plot_h
            py_s_s = y1 - (min(max(vs, 0.0), y_top) / y_top) * plot_h
            pts_e_s.append((px_s, py_e_s))
            pts_s_s.append((px_s, py_s_s))
            self._pts_xy.append((px_s / scale, py_e_s / scale, py_s_s / scale))

        max_labels = max(2, int((plot_w / scale) // 64))
        step_lbl = max(1, (n + max_labels - 1) // max_labels)
        for idx, pt in enumerate(self._series):
            if idx % step_lbl != 0 and idx != n - 1:
                continue
            lbl = str(pt.get("label") or "")
            px_s = pts_e_s[idx][0]
            bb = d.textbbox((0, 0), lbl, font=f_x)
            tw = bb[2] - bb[0]
            d.text((px_s - tw // 2 - bb[0], y1 + 9 * scale - bb[1]), lbl, font=f_x, fill=x_text_color)

        c_green = _hex_to_rgba(_CF_GREEN)[:3]
        c_red = _hex_to_rgba(_CF_RED)[:3]
        c_white = (255, 255, 255)

        if len(pts_s_s) >= 2:
            d.line(pts_s_s, fill=c_red, width=int(2.4 * scale), joint="curve")
        if len(pts_e_s) >= 2:
            d.line(pts_e_s, fill=c_green, width=int(2.5 * scale), joint="curve")

        # Pontos Entradas: anel branco + centro verde cheio
        r_e_ring = 5.4 * scale
        r_e_dot = 3.8 * scale
        for px_s, py_s in pts_e_s:
            d.ellipse([px_s - r_e_ring, py_s - r_e_ring, px_s + r_e_ring, py_s + r_e_ring], fill=c_white)
            d.ellipse([px_s - r_e_dot, py_s - r_e_dot, px_s + r_e_dot, py_s + r_e_dot], fill=c_green)

        # Pontos Saídas: anel vermelho espesso + centro branco vazado
        r_s_outer = 5.2 * scale
        r_s_inner = 2.8 * scale
        for px_s, py_s in pts_s_s:
            d.ellipse([px_s - r_s_outer, py_s - r_s_outer, px_s + r_s_outer, py_s + r_s_outer], fill=c_red)
            d.ellipse([px_s - r_s_inner, py_s - r_s_inner, px_s + r_s_inner, py_s + r_s_inner], fill=c_white)

        out = im.resize((w, h), Image.Resampling.LANCZOS)
        self._chart_photo = ImageTk.PhotoImage(out, master=self)
        self.create_image(0, 0, image=self._chart_photo, anchor="nw", tags=("chart_base",))

        if self._hover_idx is not None and 0 <= self._hover_idx < len(self._pts_xy):
            self._draw_hover_overlay(self._hover_idx)

    def _on_motion(self, event):
        if not self._pts_xy:
            return
        mx, my = float(event.x), float(event.y)
        best_idx = None
        best_dx = 99999.0
        max_snap = 48.0 if len(self._pts_xy) <= 12 else 28.0
        for idx, (px, _, _) in enumerate(self._pts_xy):
            dx = abs(mx - px)
            if dx < best_dx:
                best_dx = dx
                best_idx = idx
        h = float(self.winfo_height() or 238)
        if best_idx is not None and best_dx <= max_snap and 4.0 <= my <= h - 16.0:
            if self._hover_idx != best_idx:
                self._hover_idx = best_idx
                self._draw_hover_overlay(best_idx)
        elif self._hover_idx is not None:
            self._hover_idx = None
            self.delete("hover_ov")

    def _on_leave(self, _event=None):
        if self._hover_idx is not None:
            self._hover_idx = None
            self.delete("hover_ov")

    def _get_tooltip_photo(self, idx: int) -> tuple[ImageTk.PhotoImage, int, int]:
        if idx in self._tooltip_photos:
            ph = self._tooltip_photos[idx]
            return ph, ph.width(), ph.height()

        pt = self._series[idx]
        d_txt = str(pt.get("data_fmt") or pt.get("label") or "")
        e_val = float(pt.get("entradas") or 0.0)
        s_val = float(pt.get("saidas") or 0.0)
        saldo = e_val - s_val

        e_prefix = "Entradas: "
        e_str = _format_brl(e_val)
        s_prefix = "Saídas: "
        s_str = _format_brl(s_val)
        b_prefix = "Saldo do dia: "
        b_str = f"+ {_format_brl(saldo)}" if saldo > 0 else (_format_brl(saldo) if saldo == 0 else f"- {_format_brl(abs(saldo))}")

        scale = 3
        f_title = _pil_font(13.0 * scale, bold=True)
        f_reg = _pil_font(12.2 * scale, bold=False)
        f_bold = _pil_font(12.2 * scale, bold=True)

        tmp = Image.new("RGBA", (8, 8))
        td = ImageDraw.Draw(tmp)
        w1 = td.textbbox((0, 0), d_txt, font=f_title)[2]
        w_ep, w_ev = td.textbbox((0, 0), e_prefix, font=f_reg)[2], td.textbbox((0, 0), e_str, font=f_bold)[2]
        w_sp, w_sv = td.textbbox((0, 0), s_prefix, font=f_reg)[2], td.textbbox((0, 0), s_str, font=f_bold)[2]
        w_bp, w_bv = td.textbbox((0, 0), b_prefix, font=f_reg)[2], td.textbbox((0, 0), b_str, font=f_bold)[2]

        content_w = max(w1, w_ep + w_ev, w_sp + w_sv, w_bp + w_bv)
        box_w = max(178, int(round(content_w / scale)) + 30)
        box_h = 104
        W, H = box_w * scale, box_h * scale
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=10 * scale, fill=(15, 29, 48, 250))

        pad_x = 14 * scale
        c_white = (255, 255, 255, 255)
        c_soft = (226, 232, 240, 255)
        c_green_lt = (134, 239, 172, 255)
        c_red_lt = (252, 165, 165, 255)
        c_bal = c_green_lt if saldo >= 0 else c_red_lt

        d.text((pad_x, 9 * scale), d_txt, font=f_title, fill=c_white)
        d.text((pad_x, 33 * scale), e_prefix, font=f_reg, fill=c_soft)
        d.text((pad_x + w_ep + 2 * scale, 33 * scale), e_str, font=f_bold, fill=c_green_lt)
        d.text((pad_x, 54 * scale), s_prefix, font=f_reg, fill=c_soft)
        d.text((pad_x + w_sp + 2 * scale, 54 * scale), s_str, font=f_bold, fill=c_red_lt)
        d.text((pad_x, 75 * scale), b_prefix, font=f_reg, fill=c_soft)
        d.text((pad_x + w_bp + 2 * scale, 75 * scale), b_str, font=f_bold, fill=c_bal)

        out = im.resize((box_w, box_h), Image.Resampling.LANCZOS)
        ph = ImageTk.PhotoImage(out, master=self)
        self._tooltip_photos[idx] = ph
        return ph, box_w, box_h

    def _draw_hover_overlay(self, idx: int):
        self.delete("hover_ov")
        if idx < 0 or idx >= len(self._pts_xy):
            return
        px, py_e, py_s = self._pts_xy[idx]
        w = max(200, int(self.winfo_width() or 700))
        h = max(140, int(self.winfo_height() or 238))

        self.create_line(px, 14, px, h - 32, fill="#CBD5E1", width=1, dash=(4, 3), tags=("hover_ov",))
        self.create_oval(px - 6.2, py_e - 6.2, px + 6.2, py_e + 6.2, fill=_CF_GREEN, outline="#FFFFFF", width=2, tags=("hover_ov",))
        self.create_oval(px - 6.0, py_s - 6.0, px + 6.0, py_s + 6.0, fill="#FFFFFF", outline=_CF_RED, width=2.4, tags=("hover_ov",))

        ph, bw, bh = self._get_tooltip_photo(idx)
        tx = px + 12 if px + 12 + bw <= w - 8 else max(8, px - 12 - bw)
        anchor_y = min(py_e, py_s)
        ty = min(h - bh - 12, max(8, anchor_y - 6))
        self.create_image(int(tx), int(ty), image=ph, anchor="nw", tags=("hover_ov",))


class _FaturamentoPieCanvas(tk.Canvas):
    """Gráfico de pizza anti-aliased de faturamento bruto e despesas por categoria."""

    def __init__(self, parent, bg: str = "#FFFFFF", size: int = 186):
        super().__init__(parent, width=size, height=size, bg=bg, bd=0, highlightthickness=0)
        self._size = size
        self._photo = None
        self._slices: list[tuple[float, float, dict]] = []
        self._total_peso = 0.0
        self._hover_idx: int | None = None
        self._tip_photos: dict[int, tuple[ImageTk.PhotoImage, int, int]] = {}
        self._tip_win: tk.Toplevel | None = None
        self._tip_cv: tk.Canvas | None = None
        self._tip_clip_dim = None
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Unmap>", self._on_leave)
        self.bind("<Destroy>", self._on_destroy)

    def set_data(self, items: list[dict]):
        import math
        self._hide_tip()
        self._hover_idx = None
        self._tip_photos.clear()
        self._slices = []
        self.delete("all")
        s = self._size
        scale = 2
        S = s * scale
        im = Image.new("RGBA", (S, S), (255, 255, 255, 255))
        d = ImageDraw.Draw(im)

        pad = 8 * scale
        bbox = [pad, pad, S - pad, S - pad]
        cx = S / 2.0
        cy = S / 2.0
        rad = (S - 2 * pad) / 2.0

        active = [it for it in (items or []) if float(it.get("peso_pizza") or 0.0) > 0.0]
        total = sum(float(it.get("peso_pizza") or 0.0) for it in active)
        self._total_peso = total

        f_pct = _pil_font(10.8 * scale, bold=True)
        f_val = _pil_font(10.2 * scale, bold=True)

        def _draw_slice_label(mid_deg: float, sweep: float, it: dict, single: bool = False):
            if sweep < 16.0:
                return
            pct_v = float(it.get("pct_bruto") or 0.0)
            if pct_v <= 0.0 and total > 0.0:
                pct_v = (float(it.get("peso_pizza") or 0.0) / total) * 100.0
            pct_txt = f"{int(round(pct_v))}%" if pct_v >= 1.0 or pct_v == 0.0 else f"{pct_v:.1f}%".replace(".", ",")
            val_abs = abs(float(it.get("valor") or 0.0))
            val_txt = f"R$ {int(round(val_abs)):,}".replace(",", ".")

            if single:
                lx, ly = cx, cy
            else:
                mr = math.radians(mid_deg)
                rf = 0.60 if sweep >= 50.0 else 0.67
                lx = cx + rad * rf * math.cos(mr)
                ly = cy + rad * rf * math.sin(mr)

            show_val = (sweep >= 40.0)
            bb_p = d.textbbox((0, 0), pct_txt, font=f_pct)
            pw_t, ph_t = bb_p[2] - bb_p[0], bb_p[3] - bb_p[1]
            if show_val:
                bb_v = d.textbbox((0, 0), val_txt, font=f_val)
                vw_t, vh_t = bb_v[2] - bb_v[0], bb_v[3] - bb_v[1]
                gap = 4 * scale
                tot_h = ph_t + gap + vh_t
                d.text((lx - pw_t / 2.0 - bb_p[0], ly - tot_h / 2.0 - bb_p[1]), pct_txt, font=f_pct, fill=(255, 255, 255, 255))
                d.text((lx - vw_t / 2.0 - bb_v[0], ly - tot_h / 2.0 + ph_t + gap - bb_v[1]), val_txt, font=f_val, fill=(255, 255, 255, 255))
            else:
                d.text((lx - pw_t / 2.0 - bb_p[0], ly - ph_t / 2.0 - bb_p[1]), pct_txt, font=f_pct, fill=(255, 255, 255, 255))

        if total <= 0.0:
            d.ellipse(bbox, fill=(229, 231, 235, 255))
        elif len(active) == 1:
            col = _hex_to_rgba(str(active[0].get("cor") or "#234738"))
            d.ellipse(bbox, fill=col)
            self._slices.append((0.0, 360.0, active[0]))
            _draw_slice_label(0.0, 360.0, active[0], single=True)
        else:
            ang = -90.0
            rel_ang = 0.0
            splits = []
            slice_centers = []
            for it in active:
                w_p = float(it.get("peso_pizza") or 0.0)
                sweep = (w_p / total) * 360.0
                col = _hex_to_rgba(str(it.get("cor") or "#234738"))
                d.pieslice(bbox, start=ang, end=ang + sweep, fill=col)
                self._slices.append((rel_ang, rel_ang + sweep, it))
                slice_centers.append((ang + sweep / 2.0, sweep, it))
                splits.append(ang)
                ang += sweep
                rel_ang += sweep
            for sp in splits:
                r_rad = math.radians(sp)
                ex = cx + (rad + 2 * scale) * math.cos(r_rad)
                ey = cy + (rad + 2 * scale) * math.sin(r_rad)
                d.line([(cx, cy), (ex, ey)], fill=(255, 255, 255, 255), width=int(2.2 * scale))
            for m_deg, sw_deg, it in slice_centers:
                _draw_slice_label(m_deg, sw_deg, it, single=False)

        out = im.resize((s, s), Image.Resampling.LANCZOS)
        self._photo = ImageTk.PhotoImage(out, master=self)
        self.create_image(0, 0, image=self._photo, anchor="nw")

    def _hit_slice(self, x: float, y: float) -> int | None:
        if not self._slices:
            return None
        import math
        c = self._size / 2.0
        dx = x - c
        dy = y - c
        dist = math.hypot(dx, dy)
        rad = (self._size - 12) / 2.0
        if dist > rad:
            return None
        ang_rel = (math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0
        for idx, (a0, a1, _it) in enumerate(self._slices):
            if a0 <= ang_rel <= a1:
                return idx
        return len(self._slices) - 1

    def _get_tip_photo(self, idx: int) -> tuple[ImageTk.PhotoImage, int, int]:
        if idx in self._tip_photos:
            return self._tip_photos[idx]
        _a0, _a1, it = self._slices[idx]
        nome = str(it.get("nome") or "Categoria")
        val = float(it.get("valor") or 0.0)
        pct_b = float(it.get("pct_bruto") or 0.0)
        if pct_b <= 0.0 and self._total_peso > 0.0:
            pct_b = (float(it.get("peso_pizza") or 0.0) / self._total_peso) * 100.0
        prefix = "Restante do bruto: " if it.get("is_saldo") else "Peso no bruto: "
        val_txt = f"{_format_brl(abs(val))} ({pct_b:.1f}%)"
        if val < 0:
            val_txt = f"- {val_txt}"

        scale = 3
        f_title = _pil_font(13.2 * scale, bold=True)
        f_reg = _pil_font(12.2 * scale, bold=False)
        f_bold = _pil_font(12.2 * scale, bold=True)

        tmp = Image.new("RGBA", (8, 8))
        td = ImageDraw.Draw(tmp)
        w1_b = td.textbbox((0, 0), nome, font=f_title)
        w1 = w1_b[2] - w1_b[0]
        wp_b = td.textbbox((0, 0), prefix, font=f_reg)
        w_p = wp_b[2] - wp_b[0]
        wv_b = td.textbbox((0, 0), val_txt, font=f_bold)
        w_v = wv_b[2] - wv_b[0]

        content_w = max(w1, w_p + 4 * scale + w_v)
        box_w = max(210, int(round(content_w / scale)) + 34)
        box_h = 68
        W, H = box_w * scale, box_h * scale
        im = Image.new("RGBA", (W, H), _hex_to_rgba("#0F1D30"))
        d = ImageDraw.Draw(im)
        pad_x = 14 * scale
        c_white = (255, 255, 255, 255)
        c_soft = (226, 232, 240, 255)
        d.text((pad_x - w1_b[0], 11 * scale), nome, font=f_title, fill=c_white)
        d.text((pad_x - wp_b[0], 36 * scale), prefix, font=f_reg, fill=c_soft)
        d.text((pad_x + w_p + 4 * scale - wv_b[0], 36 * scale), val_txt, font=f_bold, fill=c_white)

        out = im.resize((box_w, box_h), Image.Resampling.LANCZOS)
        ph = ImageTk.PhotoImage(out, master=self._tip_win or self)
        self._tip_photos[idx] = (ph, box_w, box_h)
        return ph, box_w, box_h

    def _show_tip(self, idx: int, mx: float, my: float):
        from pages.cadastro_produtos import _clip_popup_rounded, _set_win32_owner
        owner = self.winfo_toplevel()
        if self._tip_win is None or not self._tip_win.winfo_exists():
            tw = tk.Toplevel(owner)
            tw.withdraw()
            tw.overrideredirect(True)
            tw.configure(bg="#0F1D30")
            _set_win32_owner(tw, owner)
            cv = tk.Canvas(tw, bg="#0F1D30", bd=0, highlightthickness=0)
            cv.pack(fill="both", expand=True)
            self._tip_win = tw
            self._tip_cv = cv
            self._tip_clip_dim = None
            self._tip_photos.clear()

        ph, bw, bh = self._get_tip_photo(idx)
        tw = self._tip_win
        cv = self._tip_cv
        if self._tip_clip_dim != (bw, bh):
            cv.configure(width=bw, height=bh)
        cv.delete("all")
        cv.create_image(0, 0, image=ph, anchor="nw")

        rx = self.winfo_rootx() + int(mx) + 14
        ry = self.winfo_rooty() + int(my) + 12
        if rx + bw > owner.winfo_rootx() + owner.winfo_width() - 8:
            rx = max(8, self.winfo_rootx() + int(mx) - bw - 12)
        if ry + bh > self.winfo_screenheight() - 12:
            ry = max(8, self.winfo_rooty() + int(my) - bh - 12)

        if not tw.winfo_ismapped():
            tw.geometry(f"{bw}x{bh}+{rx}+{ry}")
            tw.update_idletasks()
            _set_win32_owner(tw, owner)
            _clip_popup_rounded(tw, bw, bh, radius=10)
            self._tip_clip_dim = (bw, bh)
            tw.deiconify()
            try:
                tw.lift(owner)
            except Exception:
                pass
        else:
            if self._tip_clip_dim != (bw, bh):
                tw.geometry(f"{bw}x{bh}+{rx}+{ry}")
                tw.update_idletasks()
                _clip_popup_rounded(tw, bw, bh, radius=10)
                self._tip_clip_dim = (bw, bh)
            else:
                tw.geometry(f"+{rx}+{ry}")

    def _hide_tip(self):
        tw = getattr(self, "_tip_win", None)
        if tw is not None:
            try:
                if tw.winfo_exists():
                    tw.withdraw()
            except Exception:
                pass

    def _on_motion(self, event):
        idx = self._hit_slice(float(event.x), float(event.y))
        if idx is None:
            self._on_leave()
            return
        self._hover_idx = idx
        self._show_tip(idx, float(event.x), float(event.y))

    def _on_leave(self, _event=None):
        self._hover_idx = None
        self._hide_tip()

    def _on_destroy(self, _event=None):
        tw = getattr(self, "_tip_win", None)
        self._tip_win = None
        self._tip_cv = None
        if tw is not None:
            try:
                tw.destroy()
            except Exception:
                pass


class FinancasGestaoView(tk.Frame):
    """Subpágina administrativa: Gestão -> Finanças."""

    def __init__(self, parent, admin_page=None, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._preset = "Últimos 7 dias"
        self._dt_ini, self._dt_fim = preset_period("Últimos 7 dias")
        self._mov_filter = "Todas"  # Compatibilidade + filtro legado
        self._tipo_filter = "Todos os lançamentos"
        self._cat_filter = "Todas as categorias"
        self._search_term = ""
        self._page_idx = 0
        self._page_size = 8

        self._seg_bar = None
        self._period_pop = None
        self._period_pop_w = 340
        self._reposition_period_cb = None
        self._period_cfg_binds = []
        self._cal_dropdown = None
        self._tipo_pop = None
        self._tipo_pop_bid = None
        self._tipo_pop_owner = None
        self._cat_pop = None
        self._cat_pop_bid = None
        self._cat_pop_owner = None
        self._lanc_dialog = None
        self._lanc_close_fn = None
        self._del_dialog = None
        self._del_close_fn = None
        self._last_scroll_w = 0
        self._last_dre_w = 0
        self._last_fat_list_w = 0
        self._last_tbl_w = 0
        self._body_cfg_job = None
        self._tbl_pill_cache: dict = {}
        self._tbl_font_bold = tkfont.Font(font=_get_font(8.2, "bold"), root=self)
        self._tbl_font_semi = tkfont.Font(font=_get_font(8.2, "semibold"), root=self)
        self._last_data_sig = None
        self._data: dict = {}
        self._ico_cal = _make_calendar_icon((15, 15), color=(100, 116, 139, 255), master=self)
        self._ico_search = _make_search_icon((15, 15), color=(100, 116, 139, 255), master=self)
        self._ico_trash_muted = _make_trash_icon((14, 14), color=(148, 163, 184, 255), master=self)
        self._ico_trash_hover = _make_trash_icon((14, 14), color=(220, 38, 38, 255), master=self)
        self._ico_caret_l = self._make_arrow_ico("left")
        self._ico_caret_r = self._make_arrow_ico("right")

        self._build_ui()
        self.bind("<Unmap>", lambda _e: self.close_active_popups())
        self.refresh_data()

    def _make_arrow_ico(self, direction: str):
        sc = 8
        w, h = 10 * sc, 12 * sc
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        lw = int(1.6 * sc)
        if direction == "left":
            pts = [(int(w * 0.68), int(h * 0.18)), (int(w * 0.28), int(h * 0.50)), (int(w * 0.68), int(h * 0.82))]
        else:
            pts = [(int(w * 0.32), int(h * 0.18)), (int(w * 0.72), int(h * 0.50)), (int(w * 0.32), int(h * 0.82))]
        d.line(pts, fill=(51, 65, 85, 255), width=lw, joint="curve")
        return ImageTk.PhotoImage(im.resize((10, 12), Image.Resampling.LANCZOS), master=self)

    def _build_ui(self):
        outer = tk.Frame(self, bg=self._screen_bg)
        outer.pack(fill="both", expand=True)

        self._sb = _ThinScrollbar(outer, bg=self._screen_bg, width=9)
        self._cv = ViewportScroller(outer, bg=self._screen_bg)
        self._sb.pack(side="right", fill="y", padx=(0, 3), pady=6)
        self._cv.pack(side="left", fill="both", expand=True)

        self._cv.configure(yscrollcommand=self._sb.set)
        self._sb._cmd = self._cv.yview

        self._body = self._cv.body

        def _mw(e):
            scroll_canvas_wheel(self._cv, e, step_scale=0.48, sync_idle=False)

        self._mw_bind_id = None

        def _attach_mw(_e=None):
            if self._mw_bind_id is not None:
                return
            def _global_mw(ev):
                try:
                    if not self._cv.winfo_exists() or not self._cv.winfo_ismapped():
                        return
                    for attr in ("_period_pop", "_cat_pop", "_cal_pop", "_del_dialog"):
                        w_p = getattr(self, attr, None)
                        if w_p is not None and w_p.winfo_exists():
                            return
                    rx, ry = self._cv.winfo_rootx(), self._cv.winfo_rooty()
                    rw, rh = self._cv.winfo_width(), self._cv.winfo_height()
                    if rx <= ev.x_root <= rx + rw and ry <= ev.y_root <= ry + rh:
                        top_at = self.winfo_containing(ev.x_root, ev.y_root)
                        if top_at is not None and top_at.winfo_toplevel() is not self.winfo_toplevel():
                            return
                        if scroll_canvas_wheel(self._cv, ev, step_scale=0.48, sync_idle=False):
                            return "break"
                except Exception:
                    pass
            try:
                self._mw_bind_id = self.winfo_toplevel().bind("<MouseWheel>", _global_mw, add="+")
            except Exception:
                self._mw_bind_id = None

        def _detach_mw(_e=None):
            if self._mw_bind_id is not None:
                try:
                    self.winfo_toplevel().unbind("<MouseWheel>", self._mw_bind_id)
                except Exception:
                    pass
                self._mw_bind_id = None

        self._cv.bind("<Map>", _attach_mw, add="+")
        self._cv.bind("<Unmap>", _detach_mw, add="+")
        self._cv.bind("<Destroy>", _detach_mw, add="+")
        self._cv.bind("<MouseWheel>", _mw)
        self._body.bind("<MouseWheel>", _mw)

        wrap = tk.Frame(self._body, bg=self._screen_bg)
        wrap.pack(fill="both", expand=True, padx=14, pady=(8, 16))
        wrap.bind("<MouseWheel>", _mw)

        # ── 4 Cards KPI Financeiros ──────────────────────────────────────────
        kpi_row = tk.Frame(wrap, bg=self._screen_bg)
        kpi_row.pack(fill="x", pady=(0, 6))
        for i in range(4):
            kpi_row.columnconfigure(i, weight=1, uniform="fkpi")

        self._kpi_widgets = []
        kpi_specs = [
            ("FATURAMENTO BRUTO", "#0B1B33", "Total de vendas no período"),
            ("CAIXA / SALDO GERAL", _EMERALD, "Disponível (dinheiro, PIX e cartão)"),
            ("TOTAL DE DESPESAS", "#991B1B", "Não inclui capital de giro (crédito e dinheiro)"),
            ("A RECEBER", "#1D4ED8", "Total em aberto a receber"),
        ]
        for idx, (title_k, val_col, sub_k) in enumerate(kpi_specs):
            kc = _FloatingCard(kpi_row, pad_x=6, pad_top=4, pad_bot=8, radius=14, alpha=18, screen_bg=self._screen_bg)
            kc.configure(height=124)
            kc.grid(row=0, column=idx, sticky="nsew")
            kin = kc.body
            box = tk.Frame(kin, bg="#FFFFFF")
            box.pack(fill="both", expand=True, padx=16, pady=(11, 10))
            _CrispText(box, text=title_k, font=_get_font(9.0, "bold"), fg="#475569", bg="#FFFFFF").pack(anchor="w")
            lbl_v = _CrispText(box, text="R$ 0,00", font=_get_font(18.5, "bold"), fg=val_col, bg="#FFFFFF")
            lbl_v.pack(anchor="w", pady=(4, 2))
            lbl_s = _CrispText(box, text=sub_k, font=_get_font(9.0), fg="#64748B", bg="#FFFFFF")
            lbl_s.pack(anchor="w", pady=(0, 2))
            self._kpi_widgets.append((lbl_v, lbl_s))

        # ── 2 Cards Lado a Lado: DRE Simplificado + Fluxo Entradas x Saídas ──
        mid_row = tk.Frame(wrap, bg=self._screen_bg)
        mid_row.pack(fill="x", pady=(0, 6))
        mid_row.columnconfigure(0, weight=38, uniform="fmid")
        mid_row.columnconfigure(1, weight=62, uniform="fmid")

        # Card Esquerdo: DRE Simplificado
        c_dre = _FloatingCard(mid_row, pad_x=6, pad_top=4, pad_bot=8, radius=14, alpha=20, screen_bg=self._screen_bg)
        c_dre.configure(height=664)
        c_dre.grid(row=0, column=0, sticky="nsew")
        dre_in = c_dre.body
        dre_hdr = tk.Frame(dre_in, bg="#FFFFFF")
        dre_hdr.pack(fill="x", padx=16, pady=(12, 4))
        _CrispText(dre_hdr, text="Resumo Financeiro (DRE Simplificado)", font=_get_font(11, "bold"), fg="#0F172A", bg="#FFFFFF").pack(anchor="w")
        _CrispText(dre_hdr, text="Receitas realizadas, descontos, despesas pagas, provisão e consolidação", font=_get_font(8.8), fg="#64748B", bg="#FFFFFF").pack(anchor="w", pady=(2, 0))
        self._cv_dre = tk.Canvas(dre_in, height=562, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._cv_dre.pack(fill="both", expand=True, padx=16, pady=(2, 10))
        self._cv_dre.bind("<Configure>", lambda e: self._draw_dre(force=False, new_w=e.width))
        self._cv_dre.bind("<MouseWheel>", _mw)

        # Card Direito: Fluxo de caixa (Entradas vs. Saídas)
        c_flx = _FloatingCard(mid_row, pad_x=6, pad_top=4, pad_bot=8, radius=14, alpha=20, screen_bg=self._screen_bg)
        c_flx.configure(height=664)
        c_flx.grid(row=0, column=1, sticky="nsew")
        flx_in = c_flx.body
        flx_hdr = tk.Frame(flx_in, bg="#FFFFFF")
        flx_hdr.pack(fill="x", padx=16, pady=(12, 4))

        flx_hdr_left = tk.Frame(flx_hdr, bg="#FFFFFF")
        flx_hdr_left.pack(side="left", fill="x", expand=True)
        _CrispText(flx_hdr_left, text="Fluxo de caixa (Entradas vs. Saídas)", font=_get_font(11, "bold"), fg="#0F172A", bg="#FFFFFF").pack(anchor="w")
        _CrispText(flx_hdr_left, text="Passe o mouse sobre os pontos para ver o detalhamento diário.", font=_get_font(8.8), fg="#64748B", bg="#FFFFFF").pack(anchor="w", pady=(2, 0))

        flx_leg = tk.Canvas(flx_hdr, width=154, height=22, bg="#FFFFFF", bd=0, highlightthickness=0)
        flx_leg.pack(side="right", anchor="n", pady=(2, 0))
        flx_leg.create_line(4, 11, 14, 11, fill=_CF_GREEN, width=3, capstyle="round")
        flx_leg.create_text(20, 11, text="Entradas", font=_get_font(9.2, "semibold"), fill="#334155", anchor="w")
        flx_leg.create_line(86, 11, 96, 11, fill=_CF_RED, width=3, capstyle="round")
        flx_leg.create_text(102, 11, text="Saídas", font=_get_font(9.2, "semibold"), fill="#334155", anchor="w")

        self._cv_fluxo = _CashFlowLineChart(flx_in, bg="#FFFFFF", height=238)
        self._cv_fluxo.pack(fill="both", expand=True, padx=16, pady=(2, 10))
        self._cv_fluxo.bind("<MouseWheel>", _mw)

        # ── Card Faturamento bruto e despesas por categoria ──────────────────
        fat_card = _FloatingCard(wrap, pad_x=6, pad_top=4, pad_bot=8, radius=14, alpha=20, screen_bg=self._screen_bg)
        fat_card.configure(height=362)
        fat_card.pack(fill="x", pady=(0, 6))
        self._fat_card_shell = fat_card
        fat_in = fat_card.body

        fat_hdr = tk.Frame(fat_in, bg="#FFFFFF")
        fat_hdr.pack(fill="x", padx=18, pady=(13, 6))
        _CrispText(fat_hdr, text="Faturamento bruto e despesas por categoria", font=_get_font(11.2, "bold"), fg="#0F172A", bg="#FFFFFF").pack(anchor="w")
        _CrispText(fat_hdr, text="Quanto cada categoria de despesa pesa em relação ao faturamento bruto.", font=_get_font(8.8), fg="#64748B", bg="#FFFFFF").pack(anchor="w", pady=(2, 0))

        fat_body = tk.Frame(fat_in, bg="#FFFFFF")
        fat_body.pack(fill="both", expand=True, padx=18, pady=(4, 14))
        fat_body.bind("<MouseWheel>", _mw)

        self._cv_fat_pie = _FaturamentoPieCanvas(fat_body, bg="#FFFFFF", size=238)
        self._cv_fat_pie.pack(side="left", anchor="center", padx=(10, 32), pady=(2, 4))
        self._cv_fat_pie.bind("<MouseWheel>", _mw)

        self._cv_fat_list = tk.Canvas(fat_body, height=246, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._cv_fat_list.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self._cv_fat_list.bind("<Configure>", lambda e: self._draw_faturamento_list(force=False, new_w=e.width))
        self._cv_fat_list.bind("<MouseWheel>", _mw)

        # ── Card Movimentações Financeiras ───────────────────────────────────
        t_card = _FloatingCard(wrap, pad_x=6, pad_top=4, pad_bot=10, radius=14, alpha=20, screen_bg=self._screen_bg)
        t_card.configure(height=542)
        t_card.pack(fill="x")
        self._tcard_shell = t_card
        t_in = t_card.body

        toolbar = tk.Frame(t_in, bg="#FFFFFF")
        toolbar.pack(fill="x", padx=18, pady=(14, 10))

        t_hdr_l = tk.Frame(toolbar, bg="#FFFFFF")
        t_hdr_l.pack(side="left", fill="x", expand=True)
        _CrispText(
            t_hdr_l,
            text="Despesas fixas, operacionais, temporárias e movimentações",
            font=_get_font(11.0, "bold"),
            fg="#0F172A",
            bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            t_hdr_l,
            text="Inclui investimentos, obras, custo operacional e lançamentos no cartão.",
            font=_get_font(8.8),
            fg="#64748B",
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 0))

        t_hdr_r = tk.Frame(toolbar, bg="#FFFFFF")
        t_hdr_r.pack(side="right", anchor="n")

        s_cv = tk.Canvas(t_hdr_r, width=238, height=34, bg="#FFFFFF", bd=0, highlightthickness=0)
        s_cv.pack(side="left", padx=(0, 8))
        s_ref = [None]
        s_last_w = [0]

        def _draw_sbg(e=None):
            sw = max(180, int(e.width if e else (s_cv.winfo_width() or 238)))
            if sw == s_last_w[0]:
                return
            s_last_w[0] = sw
            s_cv.delete("bg")
            img = _make_box_img(sw, 34, 9, (255, 255, 255, 255), (203, 213, 225, 255), border_px=1.15, master=s_cv)
            s_ref[0] = img
            s_cv.create_image(0, 0, image=img, anchor="nw", tags=("bg",))
            s_cv.tag_lower("bg")

        s_cv.bind("<Configure>", _draw_sbg)
        _draw_sbg()
        s_cv.create_image(12, 17, image=self._ico_search, anchor="w")

        PH = "Buscar despesa ou movimentação..."
        sv = tk.StringVar(value=PH)
        ent = tk.Entry(
            s_cv,
            textvariable=sv,
            font=_get_font(9.2),
            fg="#64748B",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_C["primary"],
        )
        ent.place(x=32, y=6, relwidth=1.0, width=-40, height=22)
        is_ph = [True]

        def _fin(_=None):
            if is_ph[0]:
                is_ph[0] = False
                ent.configure(fg="#0B1B33")
                sv.set("")

        def _fout(_=None):
            if not sv.get().strip():
                is_ph[0] = True
                ent.configure(fg="#64748B")
                sv.set(PH)

        def _on_search(*_):
            if is_ph[0]:
                return
            self._search_term = sv.get().strip().lower()
            self._page_idx = 0
            self._render_table()

        s_cv.bind("<Button-1>", lambda _e: ent.focus_set())
        ent.bind("<FocusIn>", _fin)
        ent.bind("<FocusOut>", _fout)
        sv.trace_add("write", _on_search)
        self._search_entry = ent

        self._tipo_btn_w = 186
        self._tipo_btn_h = 34
        self._tipo_btn_hover = False
        self._tipo_btn = tk.Canvas(
            t_hdr_r,
            width=self._tipo_btn_w,
            height=self._tipo_btn_h,
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._tipo_btn.pack(side="left", padx=(0, 8))
        self._tipo_btn.bind("<Enter>", lambda _e: self._set_filter_btn_hover("tipo", True))
        self._tipo_btn.bind("<Leave>", lambda _e: self._set_filter_btn_hover("tipo", False))
        self._tipo_btn.bind("<Button-1>", lambda _e: self._toggle_tipo_popover())
        self._draw_tipo_btn()

        self._cat_btn_w = 178
        self._cat_btn_h = 34
        self._cat_btn_hover = False
        self._cat_btn = tk.Canvas(
            t_hdr_r,
            width=self._cat_btn_w,
            height=self._cat_btn_h,
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._cat_btn.pack(side="left")
        self._cat_btn.bind("<Enter>", lambda _e: self._set_filter_btn_hover("cat", True))
        self._cat_btn.bind("<Leave>", lambda _e: self._set_filter_btn_hover("cat", False))
        self._cat_btn.bind("<Button-1>", lambda _e: self._toggle_cat_popover())
        self._draw_cat_btn()

        self._tbl_cv = tk.Canvas(t_in, height=392, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._tbl_cv.pack(fill="x", padx=18)
        self._tbl_cv.bind("<Configure>", lambda e: self._render_table(force=False, new_w=e.width))
        self._tbl_cv.bind("<MouseWheel>", _mw)

        self._foot_pag = tk.Frame(t_in, bg="#FFFFFF", height=40)
        self._foot_pag.pack(fill="x", padx=18, pady=(2, 8))
        self._foot_pag.pack_propagate(False)
        self._lbl_pag = _CrispText(self._foot_pag, text="", font=_get_font(9.0), fg="#64748B", bg="#FFFFFF")
        self._lbl_pag.pack(side="left", pady=8)

        self._pag_r = tk.Frame(self._foot_pag, bg="#FFFFFF")
        self._pag_r.pack(side="right", pady=4)
        _PillButton(
            self._pag_r, text="Anterior", font=_get_font(9, "semibold"),
            fg="#334155", bg_hex="#FFFFFF", hover_hex=_C["hover"],
            parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=28, padx=12,
            command=lambda: self._go_page(self._page_idx - 1),
        ).pack(side="left", padx=(0, 6))
        _PillButton(
            self._pag_r, text="Próximo", font=_get_font(9, "semibold"),
            fg="#334155", bg_hex="#FFFFFF", hover_hex=_C["hover"],
            parent_bg="#FFFFFF", border_hex="#CBD5E1", radius=8, height=28, padx=12,
            command=lambda: self._go_page(self._page_idx + 1),
        ).pack(side="left")

    # ── Período e Calendário ─────────────────────────────────────────────────

    def get_period_subtitle(self) -> str:
        p = self._preset
        if p in ("Últimos 7 dias", "7 dias"):
            tag = "últimos 7 dias"
        elif p in ("Últimos 14 dias", "14 dias"):
            tag = "últimos 14 dias"
        elif p in ("Mês atual", "Este mês"):
            tag = "mês atual"
        elif self._dt_ini and self._dt_fim:
            tag = f"{self._dt_ini.strftime('%d/%m/%Y')} a {self._dt_fim.strftime('%d/%m/%Y')}"
        elif self._dt_ini:
            tag = f"a partir de {self._dt_ini.strftime('%d/%m/%Y')}"
        elif self._dt_fim:
            tag = f"até {self._dt_fim.strftime('%d/%m/%Y')}"
        else:
            tag = "todo o histórico"
        return f"Despesas fixas, operacionais, temporárias, fatura e resultado líquido ({tag})."

    def _on_segmented_period_click(self, label: str):
        if label == "Personalizar":
            self._toggle_period_popover()
        else:
            self._select_preset(label)

    def _select_preset(self, label: str):
        self.close_active_popups()
        self._preset = label
        self._dt_ini, self._dt_fim = preset_period(label)
        self._page_idx = 0
        self._sync_preset_btns()
        self.refresh_data()

    def _sync_preset_btns(self):
        seg = self._seg_bar or (getattr(self._admin, "_hdr_rel_seg", None) if self._admin else None)
        seg_lbl = "Personalizar" if self._preset == "Custom" else self._preset
        if seg is not None:
            try:
                seg.set_active(seg_lbl)
            except Exception:
                pass
        if self._admin is not None and hasattr(self._admin, "_render_header"):
            try:
                self._admin._render_header()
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
        if getattr(self, "_cv_fat_pie", None) is not None:
            try:
                self._cv_fat_pie._on_leave()
            except Exception:
                pass
        for w_ref, bid in getattr(self, "_period_cfg_binds", []) or []:
            try:
                if w_ref is not None and w_ref.winfo_exists() and bid:
                    w_ref.unbind("<Configure>", bid)
            except Exception:
                pass
        self._period_cfg_binds = []
        self._reposition_period_cb = None
        if getattr(self, "_lanc_close_fn", None) is not None:
            try:
                self._lanc_close_fn()
                closed = True
            except Exception:
                pass
        if getattr(self, "_del_close_fn", None) is not None:
            try:
                self._del_close_fn()
                closed = True
            except Exception:
                pass
        if getattr(self, "_tipo_pop", None) is not None:
            self._close_select_popover("_tipo_pop")
            closed = True
        if getattr(self, "_cat_pop", None) is not None:
            self._close_select_popover("_cat_pop")
            closed = True
        if self._cal_dropdown is not None:
            self._close_cal_dropdown()
            closed = True
        pop = getattr(self, "_period_pop", None)
        if pop is not None:
            bind_id = getattr(pop, "_outside_bind_id", None)
            top_w = getattr(pop, "_top_win", None)
            if bind_id and top_w is not None:
                try:
                    if top_w.winfo_exists():
                        top_w.unbind("<Button-1>", bind_id)
                except Exception:
                    pass
            try:
                pop.destroy()
            except Exception:
                pass
            self._period_pop = None
            closed = True
        return closed

    def _build_date_input(self, parent, title: str, initial_dt: datetime.date | None, width: int = 128):
        cv = tk.Canvas(parent, width=width + 2, height=44, bg="#FFFFFF", bd=0, highlightthickness=0)
        state = {"focus": False, "bg": None}
        sv = tk.StringVar(value=initial_dt.strftime("%d/%m/%Y") if initial_dt else "dd/mm/aaaa")
        is_ph = [initial_dt is None]

        def _redraw():
            cv.delete("bg")
            col_b = _hex_to_rgba(_C["primary"]) if state["focus"] else (184, 196, 212, 255)
            img = _make_box_img(width, 36, 8, (255, 255, 255, 255), col_b, border_px=1.2, master=cv)
            state["bg"] = img
            cv.create_image(1, 6, image=img, anchor="nw", tags=("bg",))
            lbl_w = tkfont.Font(font=_get_font(8.5, "semibold"), root=cv).measure(title) + 6
            cv.create_rectangle(10, 0, 10 + lbl_w, 12, fill="#FFFFFF", outline="", tags=("bg",))
            cv.create_text(13, 6, text=title, font=_get_font(8.5, "semibold"), fill=_C["primary"] if state["focus"] else "#475569", anchor="w", tags=("bg",))
            cv.create_image(width - 13, 24, image=self._ico_cal, anchor="center", tags=("bg",))
            cv.tag_lower("bg")

        _redraw()
        ent = tk.Entry(cv, textvariable=sv, font=_get_font(9.5), fg="#64748B" if is_ph[0] else "#0B1B33", bg="#FFFFFF", bd=0, highlightthickness=0)
        ent.place(x=11, y=13, width=width - 36, height=22)

        def _get_parsed():
            return None if is_ph[0] else _parse_date_br(sv.get())

        def _set_date(d_obj):
            is_ph[0] = False
            sv.set(d_obj.strftime("%d/%m/%Y"))
            ent.configure(fg="#0B1B33")

        def _open_cal():
            if self._cal_dropdown is not None:
                cur_t = getattr(self._cal_dropdown, "_owner_key", None)
                self._close_cal_dropdown()
                if cur_t == title:
                    return
            owner_win = self._period_pop if (self._period_pop and self._period_pop.winfo_exists()) else self.winfo_toplevel()
            cw_cal, ch_cal = 236, 224
            c_win, c_shell, c_bg_id, sh_cal = _create_layered_popover(
                owner_win, cw_cal, ch_cal, radius=11, border_hex="#CBD5E1", border_px=1.2,
            )
            c_win._owner_key = title
            self._cal_dropdown = c_win
            base = _get_parsed() or datetime.date.today()
            cal_state = {"y": base.year, "m": base.month}
            c_shell._dyn_refs = []
            _meses = ("Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez")

            def _render_cal():
                c_shell.delete("cal_dyn")
                c_shell._dyn_refs.clear()
                iw = cw_cal - 20
                c_shell.create_text(cw_cal / 2, 16, text=f"{_meses[cal_state['m'] - 1]} {cal_state['y']}", font=_get_font(10, "semibold"), fill="#0B1B33", tags=("cal_dyn",))
                c_shell.create_image(18, 16, image=self._ico_caret_l, anchor="center", tags=("cal_dyn",))
                hit_p = c_shell.create_rectangle(6, 4, 30, 28, fill="", outline="", tags=("cal_dyn",))
                c_shell.create_image(cw_cal - 18, 16, image=self._ico_caret_r, anchor="center", tags=("cal_dyn",))
                hit_n = c_shell.create_rectangle(cw_cal - 30, 4, cw_cal - 6, 28, fill="", outline="", tags=("cal_dyn",))

                def _shift(dm):
                    nm, ny = cal_state["m"] + dm, cal_state["y"]
                    if nm < 1:
                        nm, ny = 12, ny - 1
                    elif nm > 12:
                        nm, ny = 1, ny + 1
                    cal_state["m"], cal_state["y"] = nm, ny
                    _render_cal()

                c_shell.tag_bind(hit_p, "<Button-1>", lambda _e: _shift(-1))
                c_shell.tag_bind(hit_n, "<Button-1>", lambda _e: _shift(1))
                col_w = iw / 7.0
                for idx_d, wd_lbl in enumerate(("D", "S", "T", "Q", "Q", "S", "S")):
                    c_shell.create_text(10 + idx_d * col_w + col_w / 2, 38, text=wd_lbl, font=_get_font(8.5, "semibold"), fill="#64748B", tags=("cal_dyn",))
                picked = _get_parsed()
                today = datetime.date.today()
                weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(cal_state["y"], cal_state["m"])
                for r_idx, wk in enumerate(weeks[:6]):
                    yc = 60 + r_idx * 25
                    for c_idx, d_obj in enumerate(wk):
                        xc = 10 + c_idx * col_w + col_w / 2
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
                            fg_d, fn_d = ("#1E293B" if in_m else "#CBD5E1"), _get_font(8.5)
                        c_shell.create_text(xc, yc, text=str(d_obj.day), font=fn_d, fill=fg_d, tags=("cal_dyn",))
                        hit = c_shell.create_rectangle(10 + c_idx * col_w + 1, yc - 10, 10 + (c_idx + 1) * col_w - 1, yc + 10, fill="", outline="", tags=("cal_dyn",))
                        c_shell.tag_bind(hit, "<Button-1>", lambda _e, dv=d_obj: (_set_date(dv), self._close_cal_dropdown()))

            _render_cal()
            cv.update_idletasks()
            scr_w, scr_h = self.winfo_screenwidth(), self.winfo_screenheight()
            px_c = min(max(8, cv.winfo_rootx()), max(8, scr_w - cw_cal - 12))
            py_c = cv.winfo_rooty() + 44
            if py_c + ch_cal > scr_h - 12:
                py_c = max(8, cv.winfo_rooty() - ch_cal - 4)
            _place_layered_popover(c_win, c_shell, c_bg_id, sh_cal, px_c, py_c, cw_cal, ch_cal, radius=11, border_hex="#CBD5E1", border_px=1.2)
            c_win.bind("<Escape>", lambda _e: self._close_cal_dropdown())

        cv.bind("<Button-1>", lambda e: _open_cal() if e.x >= width - 25 else (self._close_cal_dropdown(), ent.focus_set()))
        cv.bind("<Motion>", lambda e: cv.configure(cursor="hand2" if e.x >= width - 25 else "xterm"))
        ent.bind("<FocusIn>", lambda _e: (state.__setitem__("focus", True), is_ph[0] and (is_ph.__setitem__(0, False), ent.configure(fg="#0B1B33"), sv.set("")), _redraw()))
        ent.bind("<FocusOut>", lambda _e: (state.__setitem__("focus", False), (not sv.get().strip()) and (is_ph.__setitem__(0, True), ent.configure(fg="#64748B"), sv.set("dd/mm/aaaa")), _redraw()))
        return cv, _get_parsed, lambda: (is_ph.__setitem__(0, True), sv.set("dd/mm/aaaa"), ent.configure(fg="#64748B"), _redraw())

    def _toggle_period_popover(self):
        if self._period_pop is not None:
            self.close_active_popups()
            return
        top_win = self.winfo_toplevel()
        top_win.update_idletasks()
        pw, ph = 340, 152
        pop, cv_wrap, bg_id, sh_mgr = _create_layered_popover(top_win, pw, ph, radius=12, border_hex="#CBD5E1", border_px=1.2)
        pop._top_win = top_win
        self._period_pop = pop
        inner = tk.Frame(cv_wrap, bg="#FFFFFF")
        cv_wrap.create_window(2, 6, window=inner, anchor="nw", width=pw - 4, height=ph - 10)
        body = tk.Frame(inner, bg="#FFFFFF")
        body.pack(fill="both", expand=True, padx=16, pady=(8, 10))
        _CrispText(body, text="Filtrar por Período", font=_get_font(10.5, "semibold"), fg="#0B1B33", bg="#FFFFFF").pack(anchor="w", pady=(0, 8))
        row_dt = tk.Frame(body, bg="#FFFFFF")
        row_dt.pack(fill="x")
        c_ini, get_ini, reset_ini = self._build_date_input(row_dt, "Data Inicial", self._dt_ini, width=130)
        c_ini.pack(side="left")
        c_fim, get_fim, reset_fim = self._build_date_input(row_dt, "Data Final", self._dt_fim, width=130)
        c_fim.pack(side="right")
        _CrispText(row_dt, text="até", font=_get_font(9), fg="#64748B", bg="#FFFFFF").pack(side="left", expand=True, pady=(6, 0))
        acts = tk.Frame(body, bg="#FFFFFF")
        acts.pack(fill="x", pady=(10, 0))

        def _limpar():
            reset_ini()
            reset_fim()
            self._select_preset("Tudo")

        def _aplicar():
            di, df = get_ini(), get_fim()
            if di and df and di > df:
                di, df = df, di
            self._dt_ini, self._dt_fim = di, df
            self._preset = "Custom" if (di or df) else "Tudo"
            self._page_idx = 0
            self.close_active_popups()
            self._sync_preset_btns()
            self.refresh_data()

        _PillButton(acts, text="Aplicar", font=_get_font(9.5, "semibold"), fg="#FFFFFF", bg_hex=_C["primary"], hover_hex=_C["primary_hover"], parent_bg="#FFFFFF", radius=8, height=30, padx=14, command=_aplicar).pack(side="right")
        lbl_clr = _CrispText(acts, text="Limpar", font=_get_font(9.5, "semibold"), fg="#64748B", bg="#FFFFFF", cursor="hand2")
        lbl_clr.pack(side="right", padx=(0, 12))
        lbl_clr.bind("<Button-1>", lambda _e: _limpar())

        def _get_anchor():
            seg = self._seg_bar or (getattr(self._admin, "_hdr_rel_seg", None) if self._admin else None)
            if seg is not None and seg.winfo_exists():
                return seg
            return self

        anchor_init = _get_anchor()
        anchor_init.update_idletasks()
        last_pop_pos = [None]

        def _move_toplevel_fast(win_tl, x: int, y: int):
            try:
                import ctypes
                u32 = ctypes.windll.user32
                hwnd = int(win_tl.winfo_id())
                par = u32.GetParent(hwnd)
                target = par if par else hwnd
                u32.SetWindowPos(target, 0, int(x), int(y), 0, 0, 0x0001 | 0x0004 | 0x0010)
                return
            except Exception:
                pass
            win_tl.geometry(f"+{int(x)}+{int(y)}")

        def _reposition_period_pop(event=None, anchor_override=None):
            if event is not None and getattr(event, "widget", None) is not anchor_init:
                return
            p = getattr(self, "_period_pop", None)
            if p is None or not p.winfo_exists():
                return
            try:
                if anchor_override is not None:
                    bx, by = int(anchor_override[0]), int(anchor_override[1])
                else:
                    aw = _get_anchor()
                    bx = int(aw.winfo_rootx() + aw.winfo_width() - pw)
                    by = int(aw.winfo_rooty() + aw.winfo_height() + 8)
                bx = min(max(8, bx), max(8, self.winfo_screenwidth() - pw - 12))
                if last_pop_pos[0] == (bx, by) and p.winfo_ismapped():
                    return
                last_pop_pos[0] = (bx, by)
                if not p.winfo_ismapped():
                    _place_layered_popover(pop, cv_wrap, bg_id, sh_mgr, bx, by, pw, ph, radius=12, border_hex="#CBD5E1", border_px=1.2)
                else:
                    _move_toplevel_fast(p, bx, by)
                    sh_mgr.move(bx, by)
            except Exception:
                pass

        self._reposition_period_cb = _reposition_period_pop
        _reposition_period_pop()
        try:
            self._period_cfg_binds = [
                (anchor_init, anchor_init.bind("<Configure>", _reposition_period_pop, add="+")),
            ]
        except Exception:
            self._period_cfg_binds = []
        pop.bind("<Escape>", lambda _e: self.close_active_popups())

        def _out(ev):
            if self._period_pop is None or not pop.winfo_exists():
                return
            x1, y1 = pop.winfo_rootx(), pop.winfo_rooty()
            in_p = (x1 <= ev.x_root <= x1 + pop.winfo_width() and y1 <= ev.y_root <= y1 + pop.winfo_height())
            in_c = False
            if self._cal_dropdown and self._cal_dropdown.winfo_exists():
                cx1, cy1 = self._cal_dropdown.winfo_rootx(), self._cal_dropdown.winfo_rooty()
                in_c = (cx1 <= ev.x_root <= cx1 + self._cal_dropdown.winfo_width() and cy1 <= ev.y_root <= cy1 + self._cal_dropdown.winfo_height())
            aw = _get_anchor()
            bx1, by1 = aw.winfo_rootx(), aw.winfo_rooty()
            in_b = (bx1 <= ev.x_root <= bx1 + aw.winfo_width() and by1 <= ev.y_root <= by1 + aw.winfo_height())
            if not (in_p or in_c or in_b):
                self.close_active_popups()

        pop.after_idle(lambda: setattr(pop, "_outside_bind_id", top_win.bind("<Button-1>", _out, add="+")) if pop.winfo_exists() else None)

    # ── Dados & Renderização ─────────────────────────────────────────────────

    def refresh_data(self, only_if_changed: bool = False):
        d = get_financas_data(self._dt_ini, self._dt_fim)
        sig = (
            self._dt_ini,
            self._dt_fim,
            d.get("faturamento_bruto", 0.0),
            d.get("caixa_geral_total", d.get("dinheiro_em_caixa", 0.0)),
            d.get("a_pagar_total", 0.0),
            d.get("a_pagar_qtd", 0),
            d.get("despesas_totais", 0.0),
            d.get("a_receber_total", 0.0),
            d.get("clientes_com_debito", 0),
            d.get("fatura_em_aberto", 0.0),
            len(d.get("movimentacoes") or []),
            len(d.get("fluxo_diario") or []),
            d.get("despesas_atrasadas_qtd", 0),
        )
        if only_if_changed and sig == getattr(self, "_last_data_sig", None):
            return
        self._last_data_sig = sig
        self._data = d
        fat_bruto = float(d.get("faturamento_bruto") or 0.0)
        caixa_geral = float(d.get("caixa_geral_total") if "caixa_geral_total" in d else (d.get("dinheiro_em_caixa") or 0.0))
        caixa_ant = float(d.get("caixa_anterior") or 0.0)
        caixa_per = float(d.get("caixa_periodo") if "caixa_periodo" in d else caixa_geral)
        desp_tot_card = float(d.get("despesas_totais") or 0.0)
        a_receber = float(d.get("a_receber_total") or 0.0)
        a_rec_ant = float(d.get("a_receber_anterior") or 0.0)
        a_rec_at = float(d.get("a_receber_atual") if "a_receber_atual" in d else a_receber)
        cli_deb = int(d.get("clientes_com_debito") or 0)

        def _fmt_signed(v_num: float) -> str:
            return f"-{_format_brl(abs(v_num))}" if v_num < -0.005 else _format_brl(abs(v_num))

        self._kpi_widgets[0][0].set_style(text=_format_brl(fat_bruto), fg="#0B1B33")
        self._kpi_widgets[0][1].set_style(text="Total de vendas no período")

        self._kpi_widgets[1][0].set_style(text=_format_brl(caixa_geral), fg=_EMERALD if caixa_geral >= 0 else "#991B1B")
        if self._dt_ini is not None:
            cx_sub = f"Anterior: {_fmt_signed(caixa_ant)} • Atual: {_fmt_signed(caixa_per)}"
        else:
            cx_sub = "Saldo acumulado (dinheiro, PIX e cartão)"
        self._kpi_widgets[1][1].set_style(text=cx_sub)

        self._kpi_widgets[2][0].set_style(text=_format_brl(desp_tot_card), fg="#991B1B" if desp_tot_card > 0 else "#475569")
        self._kpi_widgets[2][1].set_style(text="Não inclui capital de giro (crédito e dinheiro)")

        rec_col = "#1D4ED8" if a_receber > 0 else "#475569"
        if a_receber > 0.005:
            if self._dt_ini is not None:
                rec_sub = f"Anterior: {_format_brl(a_rec_ant)} • Atual: {_format_brl(a_rec_at)}"
            else:
                rec_sub = f"{cli_deb} cliente(s) em aberto"
        else:
            rec_sub = "Nenhum saldo em aberto"
        self._kpi_widgets[3][0].set_style(text=_format_brl(a_receber), fg=rec_col)
        self._kpi_widgets[3][1].set_style(text=rec_sub)

        self._draw_dre()
        self._draw_fluxo_chart()
        self._render_faturamento_categorias()
        self._render_table()

    def _render_faturamento_categorias(self):
        items = (self._data or {}).get("faturamento_categorias") or []
        self._cv_fat_pie.set_data(items)
        list_h = max(246, len(items) * 48 + 32)
        if getattr(self, "_fat_card_shell", None) is not None:
            self._fat_card_shell.configure(height=max(362, 114 + list_h))
        if getattr(self, "_cv_fat_list", None) is not None:
            self._cv_fat_list.configure(height=list_h)
        self._draw_faturamento_list(force=True)

    def _draw_faturamento_list(self, force: bool = True, new_w: int | None = None):
        cv = getattr(self, "_cv_fat_list", None)
        if cv is None:
            return
        cur_w = int(new_w or cv.winfo_width() or 0)
        if cur_w < 80:
            return
        w = max(320, cur_w)
        if not force and w == getattr(self, "_last_fat_list_w", 0):
            return
        self._last_fat_list_w = w
        cv.delete("all")
        h = max(246, int(cv.winfo_height() or 246))
        d = self._data or {}
        items = list(d.get("faturamento_categorias") or [])

        rows = []
        for it in items:
            nome = str(it.get("nome") or "Categoria")
            val = float(it.get("valor") or 0.0)
            pct_b = float(it.get("pct_bruto") or 0.0)
            cor = str(it.get("cor") or "#234738")
            is_saldo = bool(it.get("is_saldo"))
            pct_num = f"{int(round(pct_b))}" if abs(pct_b) >= 1.0 or pct_b == 0.0 else f"{pct_b:.1f}".replace(".", ",")
            pct_txt = f"{pct_num}% do bruto"

            if is_saldo:
                if val > 0:
                    val_str = f"+ {_format_brl(val)}"
                    v_col = _EMERALD
                elif val < 0:
                    val_str = f"- {_format_brl(abs(val))}"
                    v_col = _DANGER
                else:
                    val_str = "R$ 0,00"
                    v_col = "#64748B"
            else:
                if val > 0:
                    val_str = f"- {_format_brl(val)}"
                    v_col = _DANGER
                else:
                    val_str = "R$ 0,00"
                    v_col = "#64748B"

            rows.append((nome, pct_txt, val_str, v_col, cor))

        row_h = 48
        y = max(14, int((h - len(rows) * row_h) / 2))
        for idx, (nome, pct_txt, val_str, v_col, cor) in enumerate(rows):
            if idx < len(rows) - 1:
                cv.create_line(0, y + row_h - 1, w, y + row_h - 1, fill="#F1F5F9")

            yc = y + row_h / 2.0
            cv.create_line(4, yc, 14, yc, fill=cor, width=3, capstyle="round")
            cv.create_text(
                22,
                yc,
                text=nome,
                font=_get_font(9.8, "semibold" if idx == 0 else "normal"),
                fill="#0F172A" if idx == 0 else "#334155",
                anchor="w",
            )
            cv.create_text(
                w - 132,
                yc,
                text=pct_txt,
                font=_get_font(9.2),
                fill="#64748B",
                anchor="e",
            )
            cv.create_text(
                w - 4,
                yc,
                text=val_str,
                font=_get_font(10.0, "semibold"),
                fill=v_col,
                anchor="e",
            )
            y += row_h

    def _draw_dre(self, force: bool = True, new_w: int | None = None):
        cv = self._cv_dre
        cur_w = int(new_w or cv.winfo_width() or 0)
        if cur_w < 80:
            return
        w = max(320, cur_w)
        if not force and w == getattr(self, "_last_dre_w", 0):
            return
        self._last_dre_w = w
        cv.delete("all")
        d = self._data or {}

        fat_bruto = float(d.get("faturamento_bruto") or 0.0)
        desc_conc = float(d.get("descontos_concedidos") or 0.0)
        vendas_liq = round(max(0.0, fat_bruto - desc_conc), 2)

        ent_vista = float(d.get("entradas_vista") or 0.0)
        ent_fiado_at = float(d.get("entradas_fiado_atual") or 0.0)
        ent_fiado_ant = float(d.get("entradas_fiado_anterior") or 0.0)
        ent_ref = float(d.get("entradas_reforco") or 0.0)
        ent_rec_tot = float(d.get("entradas_recebidas_tot") if "entradas_recebidas_tot" in d else (ent_vista + ent_fiado_at + ent_fiado_ant + ent_ref))

        pag_cartao = float(d.get("saidas_pag_cartao") or 0.0)
        comp_vista = float(d.get("saidas_compras_insumos") or 0.0)
        pag_bol = float(d.get("saidas_pag_boletos") or 0.0)
        sangria = float(d.get("saidas_sangria") or 0.0)
        desp_pagas_tot = float(d.get("despesas_pagas_tot") if "despesas_pagas_tot" in d else (pag_cartao + comp_vista + pag_bol + sangria))

        ab_cartao = float(d.get("desp_aberta_cartao") or 0.0)
        ab_bol = float(d.get("desp_aberta_boletos") or 0.0)
        desp_abertas_tot = float(d.get("despesas_abertas_tot") if "despesas_abertas_tot" in d else (ab_cartao + ab_bol))

        res_caixa_puro = float(d.get("resultado_caixa_puro") if "resultado_caixa_puro" in d else (ent_rec_tot - desp_pagas_tot))
        res_sem_rec = float(d.get("resultado_sem_receber") if "resultado_sem_receber" in d else (res_caixa_puro - desp_abertas_tot))
        a_rec_geral = float(d.get("a_receber_total") or 0.0)
        res_com_rec = float(d.get("resultado_com_receber") if "resultado_com_receber" in d else (res_sem_rec + a_rec_geral))

        _AMBER = "#B45309"
        _BLUE = "#1D4ED8"
        _NAVY = "#0B1B33"
        # ("label", val_or_None, color, kind)
        linhas = [
            ("RECEITA E DESCONTOS", None, _NAVY, "sec"),
            ("(+) Faturamento Bruto (Vendas do Período)", fat_bruto, _EMERALD, "item"),
            ("(-) Descontos Concedidos (Cupons / PDV)", -desc_conc, _AMBER if desc_conc > 0 else "#64748B", "item"),
            ("(=) Vendas Líquidas (À Vista + A Prazo)", vendas_liq, _EMERALD if vendas_liq >= 0 else _DANGER, "sub_ent"),
            ("ENTRADA REALIZADA (CAIXA)", None, _NAVY, "sec"),
            ("(+) Vendas à Vista (Dinheiro / PIX / Cartão)", ent_vista, _EMERALD, "item"),
            ("(+) Fiado Recebido (Mês Atual)", ent_fiado_at, _EMERALD, "item"),
            ("(+) Fiado Recebido (Mês Anterior / Atrasados)", ent_fiado_ant, _EMERALD, "item"),
            ("(+) Reforços de Gaveta", ent_ref, _EMERALD, "item"),
            ("(=) Entrada Total (Recebida)", ent_rec_tot, _EMERALD, "sub_ent"),
            ("DESPESAS PAGAS", None, _NAVY, "sec"),
            ("(-) Fatura Cartão (Pagas)", -pag_cartao, _DANGER, "item"),
            ("(-) Compras à Vista (PIX / Dinheiro / Débito)", -comp_vista, _DANGER, "item"),
            ("(-) Boletos Pagos", -pag_bol, _DANGER, "item"),
            ("(-) Sangria / Retirada de Gaveta", -sangria, _DANGER, "item"),
            ("(=) Resultado Despesas Pagas", -desp_pagas_tot, _DANGER, "sub_desp"),
            ("DESPESAS ABERTAS (PROVISÃO)", None, _NAVY, "sec"),
            ("(-) Fatura Cartão (Em Aberto)", -ab_cartao, _AMBER, "item"),
            ("(-) Boletos (Em Aberto)", -ab_bol, _AMBER, "item"),
            ("(=) Resultado Despesas Abertas", -desp_abertas_tot, _AMBER, "sub_aberta"),
            ("CONSOLIDAÇÃO", None, _NAVY, "sec"),
            ("(=) Faturamento Líquido s/ A Receber (Caixa Puro)", res_caixa_puro, _EMERALD if res_caixa_puro >= 0 else _DANGER, "tot_box"),
            ("(=) Faturamento Líquido (Após Despesas Abertas)", res_sem_rec, _EMERALD if res_sem_rec >= 0 else _DANGER, "tot_box"),
            ("(+) A Receber Geral (Clientes)", a_rec_geral, _BLUE, "item"),
            ("(=) Faturamento Líquido c/ A Receber (Consolidado)", res_com_rec, _EMERALD if res_com_rec >= 0 else _DANGER, "tot_final"),
        ]
        y = 2
        for idx, (lbl, val, col, kind) in enumerate(linhas):
            if kind == "sec":
                if idx > 0:
                    y += 3
                row_h = 22
                cv.create_rectangle(0, y, w, y + row_h, fill="#E8EEF5", outline="")
                cv.create_text(8, y + row_h / 2.0, text=lbl, font=_get_font(8.1, "bold"), fill="#0F172A", anchor="w")
                y += row_h
                continue

            if kind == "tot_final":
                row_h = 27
                cv.create_rectangle(0, y, w, y + row_h, fill="#F1F5F9", outline="")
                cv.create_line(0, y, w, y, fill=_NAVY, width=1.4)
                cv.create_line(0, y + row_h, w, y + row_h, fill=_NAVY, width=1.4)
                yc = y + row_h / 2.0
                font_l = _get_font(9.1, "bold")
                font_v = _get_font(9.7, "bold")
                fg_l = "#0F172A"
            elif kind == "tot_box":
                row_h = 24
                cv.create_rectangle(0, y, w, y + row_h, fill="#FFFFFF", outline="")
                cv.create_line(0, y, w, y, fill="#CBD5E1", width=1.0)
                yc = y + row_h / 2.0
                font_l = _get_font(8.8, "bold")
                font_v = _get_font(9.2, "bold")
                fg_l = "#0F172A"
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
                font_v = _get_font(9.1, "bold")
                fg_l = "#0F172A"
            else:
                row_h = 20
                if idx < len(linhas) - 1 and linhas[idx + 1][3] == "item":
                    cv.create_line(0, y + row_h - 1, w, y + row_h - 1, fill="#F1F5F9")
                yc = y + row_h / 2.0
                font_l = _get_font(8.5, "normal")
                font_v = _get_font(8.7, "semibold")
                fg_l = "#334155"

            cv.create_text(8, yc, text=lbl, font=font_l, fill=fg_l, anchor="w")
            v_str = _format_brl(abs(val))
            if val < 0:
                v_str = f"- {v_str}"
            elif kind in ("sub_ent", "tot_box", "tot_final") or val > 0:
                v_str = f"+ {v_str}"
            cv.create_text(w - 8, yc, text=v_str, font=font_v, fill=col, anchor="e")
            y += row_h

    def _draw_fluxo_chart(self):
        days = (self._data or {}).get("fluxo_diario") or []
        self._cv_fluxo.set_data(days)

    def _draw_select_btn(self, cv: tk.Canvas, w: int, h: int, text_val: str, hovered: bool):
        cv.delete("all")
        bg = "#F4F7FC" if hovered else "#FFFFFF"
        img = _make_box_img(w, h, 9, _hex_to_rgba(bg), (203, 213, 225, 255), border_px=1.15, master=cv)
        cv._bg_img = img
        cv.create_image(0, 0, image=img, anchor="nw")
        lbl = text_val
        if len(lbl) > 21:
            lbl = lbl[:19] + "…"
        cv.create_text(13, h // 2, text=lbl, font=_get_font(9.4, "semibold"), fill="#0F172A", anchor="w")
        cx, cy = w - 16, h // 2
        cv.create_line(cx - 4, cy - 2, cx, cy + 2, cx + 4, cy - 2, fill="#334155", width=1.6, capstyle="round", joinstyle="round")

    def _draw_tipo_btn(self):
        self._draw_select_btn(self._tipo_btn, self._tipo_btn_w, self._tipo_btn_h, self._tipo_filter, self._tipo_btn_hover)

    def _draw_cat_btn(self):
        self._draw_select_btn(self._cat_btn, self._cat_btn_w, self._cat_btn_h, self._cat_filter, self._cat_btn_hover)

    def _set_filter_btn_hover(self, which: str, hovered: bool):
        if which == "tipo":
            if self._tipo_btn_hover != hovered:
                self._tipo_btn_hover = hovered
                self._draw_tipo_btn()
        else:
            if self._cat_btn_hover != hovered:
                self._cat_btn_hover = hovered
                self._draw_cat_btn()

    def _close_select_popover(self, pop_attr: str):
        bid = getattr(self, f"{pop_attr}_bid", None)
        own = getattr(self, f"{pop_attr}_owner", None)
        setattr(self, f"{pop_attr}_bid", None)
        setattr(self, f"{pop_attr}_owner", None)
        if bid and own is not None:
            try:
                if own.winfo_exists():
                    own.unbind("<Button-1>", bid)
            except Exception:
                pass
        p = getattr(self, pop_attr, None)
        setattr(self, pop_attr, None)
        if p is not None:
            try:
                p.destroy()
            except Exception:
                pass

    def _open_select_popover(self, pop_attr: str, anchor_btn: tk.Canvas, options: list[str], selected_val: str, on_pick_cb):
        existing = getattr(self, pop_attr, None)
        if existing is not None:
            self._close_select_popover(pop_attr)
            return
        other = "_cat_pop" if pop_attr == "_tipo_pop" else "_tipo_pop"
        if getattr(self, other, None) is not None:
            self._close_select_popover(other)

        owner = self.winfo_toplevel()
        row_h = 34
        pop_w = 216
        pop_h = len(options) * row_h + 14

        pop, cv_wrap, bg_id, sh_mgr = _create_layered_popover(owner, pop_w, pop_h, radius=12, border_hex="#CBD5E1", border_px=1.2)
        setattr(self, pop_attr, pop)

        body = tk.Frame(cv_wrap, bg="#FFFFFF")
        cv_wrap.create_window(1, 7, window=body, anchor="nw", width=pop_w - 2, height=pop_h - 14)

        pill_w = pop_w - 14
        pill_h = row_h - 4
        sel_pill_img = _make_box_img(pill_w, pill_h, 8, _hex_to_rgba("#EAEFF8"), _hex_to_rgba("#BFDBFE"), border_px=1.0, master=pop)
        hov_pill_img = _make_box_img(pill_w, pill_h, 8, _hex_to_rgba("#F4F7FC"), master=pop)
        pop._pill_refs = (sel_pill_img, hov_pill_img)

        for opt in options:
            is_sel = (opt == selected_val)
            fg_row = "#1976D2" if is_sel else "#334155"
            rw = tk.Canvas(body, width=pill_w, height=row_h, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
            rw.pack(fill="x", padx=6, pady=0)
            if is_sel:
                rw.create_image(pill_w // 2, row_h // 2, image=sel_pill_img, anchor="center", tags=("pill_bg",))
            else:
                hov_id = rw.create_image(pill_w // 2, row_h // 2, image=hov_pill_img, anchor="center", state="hidden", tags=("pill_bg",))
            rw.create_text(11, row_h // 2, text=opt, font=_get_font(9.6, "semibold" if is_sel else "normal"), fill=fg_row, anchor="w")
            if not is_sel:
                rw.bind("<Enter>", lambda _e, r_c=rw, hi=hov_id: r_c.itemconfigure(hi, state="normal"))
                rw.bind("<Leave>", lambda _e, r_c=rw, hi=hov_id: r_c.itemconfigure(hi, state="hidden"))
            rw.bind("<Button-1>", lambda _e, v=opt: (self._close_select_popover(pop_attr), on_pick_cb(v)))

        anchor_btn.update_idletasks()
        px = int(anchor_btn.winfo_rootx() + anchor_btn.winfo_width() - pop_w)
        py = int(anchor_btn.winfo_rooty() + anchor_btn.winfo_height() + 6)
        _place_layered_popover(pop, cv_wrap, bg_id, sh_mgr, px, py, pop_w, pop_h, radius=12, border_hex="#CBD5E1", border_px=1.2)
        pop.bind("<Escape>", lambda _e: self._close_select_popover(pop_attr))

        def _out(ev):
            if getattr(self, pop_attr, None) is None or not pop.winfo_exists():
                return
            x1, y1 = pop.winfo_rootx(), pop.winfo_rooty()
            in_p = (x1 <= ev.x_root <= x1 + pop.winfo_width() and y1 <= ev.y_root <= y1 + pop.winfo_height())
            ax1, ay1 = anchor_btn.winfo_rootx(), anchor_btn.winfo_rooty()
            in_a = (ax1 <= ev.x_root <= ax1 + anchor_btn.winfo_width() and ay1 <= ev.y_root <= ay1 + anchor_btn.winfo_height())
            if not (in_p or in_a):
                self._close_select_popover(pop_attr)

        def _arm():
            if pop.winfo_exists():
                setattr(self, f"{pop_attr}_owner", owner)
                setattr(self, f"{pop_attr}_bid", owner.bind("<Button-1>", _out, add="+"))

        pop.after_idle(_arm)

    def _get_category_options_for_tipo(self, tipo_val: str | None = None) -> list[str]:
        tf = tipo_val if tipo_val is not None else self._tipo_filter
        tipo_map = {
            "Entrada": ["Vendas"],
            "Despesas fixas": ["Investimento", "Obras", "Custo operacional", "Capital de giro"],
            "Despesas operacionais": ["Investimento", "Obras", "Custo operacional", "Capital de giro"],
            "Despesas temporárias": ["Investimento", "Obras", "Custo operacional", "Capital de giro"],
            "Pagamento de despesa": ["Fatura do cartão", "Capital de giro", "Investimento", "Obras", "Custo operacional"],
            "Pagamento de fatura": ["Fatura do cartão"],
            "Despesa atrasada": ["Investimento", "Obras", "Custo operacional", "Capital de giro"],
            "Saídas": ["Investimento", "Obras", "Custo operacional", "Fatura do cartão", "Capital de giro"],
        }
        rows = (self._data or {}).get("movimentacoes") or []
        if tf == "Entrada":
            present = [r.get("categoria_fin") for r in rows if r.get("tipo") == "Entrada" and r.get("categoria_fin")]
        elif tf == "Saídas":
            present = [r.get("categoria_fin") for r in rows if r.get("tipo") == "Saída" and r.get("categoria_fin")]
        elif tf == "Despesa atrasada":
            present = [r.get("categoria_fin") for r in rows if r.get("atrasada") and r.get("categoria_fin")]
        elif tf != "Todos os lançamentos":
            present = [
                r.get("categoria_fin")
                for r in rows
                if (r.get("tipo_lancamento") or r.get("tipo")) == tf and r.get("categoria_fin")
            ]
        else:
            present = [r.get("categoria_fin") for r in rows if r.get("categoria_fin")]

        base = tipo_map.get(tf)
        if base is None:
            base = ["Vendas", "Investimento", "Obras", "Custo operacional", "Fatura do cartão", "Capital de giro"]

        merged = list(base)
        for c_nm in present:
            if c_nm and c_nm not in merged:
                merged.append(c_nm)
        return ["Todas as categorias"] + merged

    def _toggle_tipo_popover(self):
        opts = [
            "Todos os lançamentos",
            "Entrada",
            "Despesas fixas",
            "Despesas operacionais",
            "Despesas temporárias",
            "Despesa atrasada",
            "Pagamento de despesa",
        ]
        self._open_select_popover("_tipo_pop", self._tipo_btn, opts, self._tipo_filter, self._select_mov_filter)

    def _toggle_cat_popover(self):
        opts = self._get_category_options_for_tipo()
        self._open_select_popover("_cat_pop", self._cat_btn, opts, self._cat_filter, self._select_cat_filter)

    def _select_cat_filter(self, cat: str):
        self._cat_filter = cat or "Todas as categorias"
        self._page_idx = 0
        self._draw_cat_btn()
        self._render_table()

    def _select_mov_filter(self, key: str):
        alias = {
            "Todas": "Todos os lançamentos",
            "Entradas": "Entrada",
        }
        self._mov_filter = key
        self._tipo_filter = alias.get(key, key)
        valid_cats = self._get_category_options_for_tipo(self._tipo_filter)
        if self._cat_filter not in valid_cats:
            self._cat_filter = "Todas as categorias"
            if getattr(self, "_cat_btn", None) is not None:
                self._draw_cat_btn()
        self._page_idx = 0
        if getattr(self, "_tipo_btn", None) is not None:
            self._draw_tipo_btn()
        self._render_table()

    def _go_page(self, idx: int):
        total_pages = max(1, (self._total_filtered + self._page_size - 1) // self._page_size)
        self._page_idx = max(0, min(idx, total_pages - 1))
        self._render_table()

    def _get_filtered_movs(self) -> list[dict]:
        rows = (self._data or {}).get("movimentacoes") or []
        tf = self._tipo_filter
        if tf == "Entrada":
            rows = [r for r in rows if r["tipo"] == "Entrada"]
        elif tf == "Saídas":
            rows = [r for r in rows if r["tipo"] == "Saída"]
        elif tf == "Despesa atrasada":
            rows = [r for r in rows if r.get("atrasada")]
        elif tf in ("Vendas / Fiado", "Compras", "Gaveta"):
            rows = [r for r in rows if r["cat_filtro"] == tf]
        elif tf != "Todos os lançamentos":
            rows = [r for r in rows if (r.get("tipo_lancamento") or r["tipo"]) == tf]

        cf = self._cat_filter
        if cf and cf != "Todas as categorias":
            rows = [r for r in rows if (r.get("categoria_fin") or "") == cf]

        q = self._search_term
        if q:
            rows = [
                r for r in rows
                if q in r["descricao"].lower()
                or q in r["origem"].lower()
                or q in r["forma"].lower()
                or q in str(r.get("tipo_lancamento") or "").lower()
                or q in str(r.get("categoria_fin") or "").lower()
                or q in str(r.get("status_pgto") or "").lower()
            ]
        return rows

    def _get_tbl_pill_img(self, key_tuple, pw: int, ph: int, fill_rgba, border_rgba, cv):
        ck = (key_tuple, pw, ph)
        cached = self._tbl_pill_cache.get(ck)
        if cached is not None:
            return cached
        if len(self._tbl_pill_cache) > 96:
            self._tbl_pill_cache.clear()
        img = _make_box_img(pw, ph, 11, fill_rgba, border_rgba, border_px=1.0, master=self)
        self._tbl_pill_cache[ck] = img
        return img

    def _render_table(self, force: bool = True, new_w: int | None = None):
        cv = self._tbl_cv
        cur_w = int(new_w or cv.winfo_width() or 0)
        if cur_w < 80:
            return
        w = max(560, cur_w)
        if not force and w == getattr(self, "_last_tbl_w", 0):
            return
        self._last_tbl_w = w
        cv.delete("all")
        cv._refs = []
        rows = self._get_filtered_movs()
        self._total_filtered = len(rows)

        total_pages = max(1, (len(rows) + self._page_size - 1) // self._page_size)
        self._page_idx = max(0, min(self._page_idx, total_pages - 1))
        s = self._page_idx * self._page_size
        page_rows = rows[s:s + self._page_size]

        hdr_h = 34
        row_h = 48
        fixed_n = self._page_size
        tot_h = hdr_h + fixed_n * row_h + 6
        if int(cv.cget("height")) != tot_h:
            cv.configure(height=tot_h)

        if hasattr(self, "_pag_r"):
            if total_pages > 1:
                if not self._pag_r.winfo_manager():
                    self._pag_r.pack(side="right", pady=4)
            else:
                if self._pag_r.winfo_manager():
                    self._pag_r.pack_forget()

        if getattr(self, "_tcard_shell", None) is not None:
            fixed_shell_h = tot_h + 150
            if int(self._tcard_shell.cget("height")) != fixed_shell_h:
                self._tcard_shell.configure(height=fixed_shell_h)

        cv.create_line(0, hdr_h - 1, w, hdr_h - 1, fill="#E2E8F0")

        cols = [
            ("LANÇAMENTO", 0.11, "w"),
            ("VENCIMENTO", 0.12, "w"),
            ("DESCRIÇÃO", 0.225, "w"),
            ("TIPO", 0.17, "w"),
            ("CATEGORIA", 0.135, "w"),
            ("MEIO", 0.095, "w"),
            ("VALOR", 0.105, "e"),
            ("AÇÕES", 0.04, "c"),
        ]
        cx_acc = 0.0
        for cname, frac, anch in cols:
            cw_c = w * frac
            if anch == "c":
                tx = cx_acc + cw_c / 2.0
            else:
                tx = cx_acc + (8 if anch == "w" else cw_c - 8)
            cv.create_text(tx, hdr_h / 2.0, text=cname, font=_get_font(8.3, "bold"), fill="#64748B", anchor=anch)
            cx_acc += cw_c

        if not page_rows:
            cv.create_text(w / 2.0, hdr_h + row_h / 2.0, text="Nenhuma movimentação encontrada para os filtros selecionados.", font=_get_font(10), fill="#64748B", anchor="center")
        else:
            for idx, r in enumerate(page_rows):
                y0 = hdr_h + idx * row_h
                yc = y0 + row_h / 2.0
                cv.create_line(0, y0 + row_h - 1, w, y0 + row_h - 1, fill="#F1F5F9")

                is_ent = (r["tipo"] == "Entrada")
                tipo_lbl = str(r.get("tipo_lancamento") or r["tipo"])
                is_pag_desp = bool(r.get("is_pagamento_despesa")) or tipo_lbl in ("Pagamento de despesa", "Pagamento de fatura")
                cat_lbl = str(r.get("categoria_fin") or ("Vendas" if is_ent else "Custo operacional"))
                lanc_d = str(r.get("data_lancamento") or r.get("data_curta") or str(r.get("data_fmt") or "")[:8] or "—")
                lanc_h = str(r.get("hora_lancamento") or "")
                venc_d = str(r.get("data_vencimento") or "—")
                st_pgto = str(r.get("status_pgto") or "")
                is_atr = bool(r.get("atrasada"))
                val_txt = f"+ {_format_brl(r['valor'])}" if is_ent else f"- {_format_brl(r['valor'])}"

                if is_ent:
                    tipo_fg, p_bg, p_bd = _EMERALD, "#E8F5EE", "#A7F3D0"
                    val_fg = "#0F172A"
                elif is_pag_desp:
                    tipo_fg, p_bg, p_bd = "#1D4ED8", "#EFF6FF", "#BFDBFE"
                    val_fg = "#1D4ED8"
                else:
                    tipo_fg, p_bg, p_bd = "#991B1B", "#FEEAEA", "#FECACA"
                    val_fg = "#991B1B"

                cx_acc = 0.0
                vals = [
                    (lanc_d, "#334155", "semibold"),
                    (venc_d, "#475569", "normal"),
                    (r["descricao"], "#0F172A", "bold"),
                    (tipo_lbl, tipo_fg, "bold"),
                    (cat_lbl, "#334155", "semibold"),
                    (r["forma"], "#475569", "normal"),
                    (val_txt, val_fg, "bold"),
                    ("", "#94A3B8", "normal"),
                ]
                for c_idx, ((_cn, frac, anch), (txt, col_t, wt_t)) in enumerate(zip(cols, vals)):
                    cw_c = w * frac
                    if anch == "c":
                        tx = cx_acc + cw_c / 2.0
                    else:
                        tx = cx_acc + (8 if anch == "w" else cw_c - 8)
                    if c_idx == 0:
                        if lanc_h:
                            cv.create_text(tx, yc - 7, text=lanc_d, font=_get_font(8.9, "semibold" if lanc_d != "—" else "normal"), fill="#334155" if lanc_d != "—" else "#94A3B8", anchor="w")
                            cv.create_text(tx, yc + 8, text=lanc_h, font=_get_font(7.9), fill="#64748B", anchor="w")
                        else:
                            cv.create_text(tx, yc, text=lanc_d, font=_get_font(8.9, "normal"), fill="#475569" if lanc_d != "—" else "#94A3B8", anchor="w")
                    elif c_idx == 1:
                        if is_atr:
                            cv.create_text(tx, yc - 8, text=venc_d, font=_get_font(8.9, "bold"), fill="#B91C1C", anchor="w")
                            cv.create_text(tx, yc + 8, text="Despesa atrasada", font=_get_font(7.8, "bold"), fill="#DC2626", anchor="w")
                        elif st_pgto == "Em aberto":
                            cv.create_text(tx, yc - 7, text=venc_d, font=_get_font(8.9, "semibold"), fill="#0F172A", anchor="w")
                            cv.create_text(tx, yc + 8, text="Em aberto", font=_get_font(7.9, "semibold"), fill="#B45309", anchor="w")
                        elif st_pgto == "Paga":
                            cv.create_text(tx, yc - 7, text=venc_d, font=_get_font(8.9, "semibold"), fill="#334155", anchor="w")
                            cv.create_text(tx, yc + 8, text="Paga", font=_get_font(7.9, "semibold"), fill="#15803D", anchor="w")
                        elif venc_d == "—":
                            cv.create_text(tx, yc, text="—", font=_get_font(9.0), fill="#94A3B8", anchor="w")
                        else:
                            cv.create_text(tx, yc - 7, text=venc_d, font=_get_font(8.9), fill="#475569", anchor="w")
                            if st_pgto:
                                cv.create_text(tx, yc + 8, text=st_pgto, font=_get_font(7.8), fill="#64748B", anchor="w")
                    elif c_idx == 3:
                        tw_t = self._tbl_font_bold.measure(txt)
                        pw_p = max(62, min(int(cw_c - 14), tw_t + 22))
                        p_img = self._get_tbl_pill_img(("tipo", p_bg, p_bd), pw_p, 22, _hex_to_rgba(p_bg), _hex_to_rgba(p_bd), cv)
                        cv._refs.append(p_img)
                        cv.create_image(tx, yc, image=p_img, anchor="w")
                        cv.create_text(tx + pw_p / 2.0, yc, text=txt, font=_get_font(8.2, "bold"), fill=col_t, anchor="center")
                    elif c_idx == 4:
                        tw_t = self._tbl_font_semi.measure(txt)
                        pw_c = max(60, min(int(cw_c - 14), tw_t + 22))
                        c_img = self._get_tbl_pill_img(("cat",), pw_c, 22, (250, 248, 244, 255), (221, 216, 206, 255), cv)
                        cv._refs.append(c_img)
                        cv.create_image(tx, yc, image=c_img, anchor="w")
                        cv.create_text(tx + pw_c / 2.0, yc, text=txt, font=_get_font(8.2, "semibold"), fill=col_t, anchor="center")
                    elif c_idx == 7:
                        if r.get("can_delete") and (r.get("fin_id") is not None or r.get("recorrente_id") is not None):
                            del_tag = f"del_{idx}"
                            hit_tag = f"delhit_{idx}"
                            ico_id = cv.create_image(tx, yc, image=self._ico_trash_muted, anchor="center", tags=(del_tag,))
                            hit_id = cv.create_rectangle(tx - 14, yc - 14, tx + 14, yc + 14, fill="", outline="", tags=(hit_tag,))

                            def _on_del_enter(_e, iid=ico_id):
                                cv.itemconfigure(iid, image=self._ico_trash_hover)
                                cv.configure(cursor="hand2")

                            def _on_del_leave(_e, iid=ico_id):
                                cv.itemconfigure(iid, image=self._ico_trash_muted)
                                cv.configure(cursor="")

                            for tag_n in (del_tag, hit_tag):
                                cv.tag_bind(tag_n, "<Enter>", _on_del_enter)
                                cv.tag_bind(tag_n, "<Leave>", _on_del_leave)
                                cv.tag_bind(tag_n, "<Button-1>", lambda _e, row_d=r: self._confirm_delete_lancamento(row_d))
                        else:
                            cv.create_text(tx, yc, text="—", font=_get_font(9.0), fill="#CBD5E1", anchor="center")
                    else:
                        max_chars = max(8, int((cw_c - 16) / 6.3))
                        t_disp = str(txt)
                        if len(t_disp) > max_chars:
                            t_disp = t_disp[:max_chars - 1] + "…"
                        cv.create_text(tx, yc, text=t_disp, font=_get_font(9.2, wt_t), fill=col_t, anchor=anch)
                    cx_acc += cw_c

        if rows:
            self._lbl_pag.set_style(text=f"Exibindo {s + 1}-{min(len(rows), s + len(page_rows))} de {len(rows)} lançamento(s) • Página {self._page_idx + 1}/{total_pages}")
        else:
            self._lbl_pag.set_style(text="Nenhum lançamento exibido")

    def _confirm_delete_lancamento(self, row: dict):
        fin_id = row.get("fin_id")
        rec_id_row = row.get("recorrente_id")
        rec_ym_row = str(row.get("recorrente_ym") or "").strip()
        if fin_id is None and rec_id_row is None:
            return
        self.close_active_popups()

        from pages.cadastro_produtos import _LayeredPopupShadow, _clip_popup_rounded, _set_win32_owner

        top = self.winfo_toplevel()
        top.update_idletasks()
        BG_MODAL = "#FAF8F4"
        DIVIDER = "#E5E0D5"
        RED = "#DC2626"
        RED_HOV = "#B91C1C"
        CANCEL_HOV = "#EFECE3"
        RADIUS = 16

        rx, ry = top.winfo_rootx(), top.winfo_rooty()
        rw, rh = top.winfo_width(), top.winfo_height()

        scrim = create_modal_scrim(top, alpha=0.36, bg="#111827")

        dialog = tk.Toplevel(top)
        dialog.withdraw()
        dialog.overrideredirect(True)
        dialog.configure(bg="#DDD8CE")
        _set_win32_owner(dialog, top)
        sh_mgr = _LayeredPopupShadow(dialog, top)
        self._del_dialog = dialog

        is_rec_row = bool(row.get("recorrente_id"))
        pw, ph = (468, 296) if is_rec_row else (468, 252)
        outer = tk.Frame(dialog, bg=BG_MODAL)
        outer.pack(fill="both", expand=True)

        hdr = tk.Frame(outer, bg=BG_MODAL)
        hdr.pack(fill="x", padx=20, pady=(16, 10))
        hdr_l = tk.Frame(hdr, bg=BG_MODAL)
        hdr_l.pack(side="left", fill="x", expand=True)
        _CrispText(hdr_l, text="Excluir lançamento", font=_get_font(12.2, "bold"), fg="#0F172A", bg=BG_MODAL).pack(anchor="w")
        _CrispText(hdr_l, text="Esta ação removerá o registro financeiro permanentemente.", font=_get_font(8.8), fg="#64748B", bg=BG_MODAL).pack(anchor="w", pady=(1, 0))

        btn_cls = tk.Canvas(hdr, width=62, height=30, bg=BG_MODAL, bd=0, highlightthickness=0, cursor="hand2")
        btn_cls.pack(side="right", anchor="n")
        _cls_ref = [None]

        def _draw_cls(hov=False):
            btn_cls.delete("all")
            bgc = "#EFECE3" if hov else BG_MODAL
            img = _make_box_img(62, 30, 8, _hex_to_rgba(bgc), _hex_to_rgba("#DDD8CE"), border_px=1.0, master=btn_cls)
            _cls_ref[0] = img
            btn_cls.create_image(0, 0, image=img, anchor="nw")
            btn_cls.create_text(31, 15, text="Fechar", font=_get_font(8.8, "bold"), fill="#0F172A", anchor="center")

        _draw_cls(False)
        btn_cls.bind("<Enter>", lambda _e: _draw_cls(True))
        btn_cls.bind("<Leave>", lambda _e: _draw_cls(False))

        tk.Frame(outer, bg=DIVIDER, height=1).pack(fill="x")

        body = tk.Frame(outer, bg=BG_MODAL)
        body.pack(fill="both", expand=True, padx=20, pady=(14, 12))

        card = tk.Canvas(body, height=66, bg=BG_MODAL, bd=0, highlightthickness=0)
        card.pack(fill="x")
        card_ref = [None]

        def _draw_card(e=None):
            cw = max(240, int(e.width if e else (card.winfo_width() or 420)))
            card.delete("all")
            img = _make_box_img(cw, 66, 11, (255, 255, 255, 255), _hex_to_rgba("#DDD8CE"), border_px=1.0, master=card)
            card_ref[0] = img
            card.create_image(0, 0, image=img, anchor="nw")
            desc_t = str(row.get("descricao") or "Lançamento")
            if len(desc_t) > 38:
                desc_t = desc_t[:37] + "…"
            sub_t = f"{row.get('tipo_lancamento') or row.get('tipo')} • {row.get('data_fmt') or ''}"
            card.create_text(14, 22, text=desc_t, font=_get_font(10.0, "bold"), fill="#0F172A", anchor="w")
            card.create_text(14, 44, text=sub_t, font=_get_font(8.6), fill="#64748B", anchor="w")
            card.create_text(cw - 14, 33, text=_format_brl(float(row.get("valor") or 0.0)), font=_get_font(10.5, "bold"), fill=RED, anchor="e")

        card.bind("<Configure>", _draw_card)
        _draw_card()

        is_exp_row = (row.get("tipo_reg") == "despesa")
        aviso = (
            "Esta despesa pertence a uma recorrência mensal automática."
            if is_rec_row
            else (
                "Se houver pagamentos vinculados a esta despesa, eles não serão excluídos automaticamente."
                if is_exp_row
                else "O saldo em aberto da despesa vinculada será recomposto automaticamente."
            )
        )
        _CrispText(body, text=aviso, font=_get_font(8.6), fg="#475569", bg=BG_MODAL, wraplength=420).pack(anchor="w", pady=(10, 0))

        cancel_rec_var = [False]
        if is_rec_row:
            rec_tog_row = tk.Frame(body, bg=BG_MODAL, cursor="hand2")
            rec_tog_row.pack(fill="x", pady=(10, 0))
            chk_cv = tk.Canvas(rec_tog_row, width=18, height=18, bg=BG_MODAL, bd=0, highlightthickness=0, cursor="hand2")
            chk_cv.pack(side="left", padx=(0, 8))
            lbl_tog = _CrispText(
                rec_tog_row,
                text="Cancelar também os próximos meses (encerrar recorrência)",
                font=_get_font(8.8, "semibold"),
                fg="#0F172A",
                bg=BG_MODAL,
                cursor="hand2",
            )
            lbl_tog.pack(side="left", anchor="w")

            def _paint_rec_chk():
                chk_cv.delete("all")
                on = cancel_rec_var[0]
                fill_c = _hex_to_rgba(RED if on else "#FFFFFF")
                bord_c = _hex_to_rgba(RED if on else "#94A3B8")
                chk_img = _make_box_img(18, 18, 4, fill_c, bord_c, border_px=1.2, master=chk_cv)
                chk_cv._ref = chk_img
                chk_cv.create_image(0, 0, image=chk_img, anchor="nw")
                if on:
                    chk_cv.create_line(4, 9, 8, 13, 14, 5, fill="#FFFFFF", width=2.0, capstyle="round", joinstyle="round")

            def _toggle_rec_chk(_e=None):
                cancel_rec_var[0] = not cancel_rec_var[0]
                _paint_rec_chk()

            _paint_rec_chk()
            for w_t in (rec_tog_row, chk_cv, lbl_tog):
                w_t.bind("<Button-1>", _toggle_rec_chk)

        tk.Frame(outer, bg=DIVIDER, height=1).pack(fill="x", side="bottom")
        f_wrap = tk.Frame(outer, bg=BG_MODAL, height=54)
        f_wrap.pack(fill="x", side="bottom")
        f_wrap.pack_propagate(False)
        f_wrap.columnconfigure(0, weight=1, uniform="delfoot")
        f_wrap.columnconfigure(1, weight=1, uniform="delfoot")

        btn_cancel = tk.Canvas(f_wrap, bg=BG_MODAL, height=54, bd=0, highlightthickness=0, cursor="hand2")
        btn_cancel.grid(row=0, column=0, sticky="nsew")
        tk.Frame(f_wrap, bg=DIVIDER, width=1).place(relx=0.5, rely=0, relheight=1.0)
        btn_del = tk.Canvas(f_wrap, bg=BG_MODAL, height=54, bd=0, highlightthickness=0, cursor="hand2")
        btn_del.grid(row=0, column=1, sticky="nsew")

        def _paint_fbtn(cv_b, label, bg_hex, fg_hex):
            cw_b = max(120, int(cv_b.winfo_width() or pw // 2))
            cv_b.delete("all")
            cv_b.create_rectangle(0, 0, cw_b, 54, fill=bg_hex, outline="")
            cv_b.create_text(cw_b // 2, 27, text=label, font=_get_font(10.0, "bold"), fill=fg_hex, anchor="center")

        btn_cancel.bind("<Configure>", lambda _e: _paint_fbtn(btn_cancel, "CANCELAR", "#FFFFFF", "#0F172A"))
        btn_cancel.bind("<Enter>", lambda _e: _paint_fbtn(btn_cancel, "CANCELAR", CANCEL_HOV, "#0F172A"))
        btn_cancel.bind("<Leave>", lambda _e: _paint_fbtn(btn_cancel, "CANCELAR", "#FFFFFF", "#0F172A"))

        btn_del.bind("<Configure>", lambda _e: _paint_fbtn(btn_del, "EXCLUIR", RED, "#FFFFFF"))
        btn_del.bind("<Enter>", lambda _e: _paint_fbtn(btn_del, "EXCLUIR", RED_HOV, "#FFFFFF"))
        btn_del.bind("<Leave>", lambda _e: _paint_fbtn(btn_del, "EXCLUIR", RED, "#FFFFFF"))

        state = {"closed": False, "bind_cfg": None}

        def _close(_=None):
            if state["closed"]:
                return
            state["closed"] = True
            self._del_dialog = None
            self._del_close_fn = None
            bid = state.get("bind_cfg")
            if bid:
                try:
                    top.unbind("<Configure>", bid)
                except Exception:
                    pass
            try:
                sh_mgr.destroy()
            except Exception:
                pass
            for w_d in (dialog, scrim):
                try:
                    if w_d.winfo_exists():
                        w_d.destroy()
                except Exception:
                    pass

        self._del_close_fn = _close

        def _do_delete(_=None):
            cancel_rec = bool(cancel_rec_var[0]) if is_rec_row else False
            if fin_id is not None:
                ok = delete_financas_lancamento(int(fin_id), cancelar_recorrencia=cancel_rec)
            else:
                ok = delete_recorrente_ocorrencia(rec_id_row, rec_ym_row, cancelar_recorrencia=cancel_rec)
            _close()
            if ok:
                self.refresh_data()
                if self._app and hasattr(self._app, "show_toast"):
                    self._app.show_toast(
                        "Mês excluído e recorrência mensal encerrada."
                        if cancel_rec
                        else "Lançamento financeiro excluído com sucesso."
                    )

        dialog._do_delete = _do_delete
        btn_cls.bind("<Button-1>", _close)
        btn_cancel.bind("<Button-1>", _close)
        scrim.bind("<Button-1>", _close)
        btn_del.bind("<Button-1>", _do_delete)

        def _sync_geom(_=None):
            if state["closed"] or not top.winfo_exists():
                return
            rx_n, ry_n = top.winfo_rootx(), top.winfo_rooty()
            rw_n, rh_n = top.winfo_width(), top.winfo_height()
            if scrim.winfo_exists():
                scrim.geometry(f"{rw_n}x{rh_n}+{rx_n}+{ry_n}")
            if dialog.winfo_exists():
                dx = rx_n + max(12, (rw_n - pw) // 2)
                dy = ry_n + max(12, (rh_n - ph) // 2)
                dialog.geometry(f"{pw}x{ph}+{dx}+{dy}")
                _clip_popup_rounded(dialog, pw, ph, RADIUS)
                sh_mgr.update(dx, dy, pw, ph, radius=RADIUS)
                scrim.lift(top)
                if sh_mgr._sh_win is not None and sh_mgr._sh_win.winfo_exists():
                    sh_mgr._sh_win.lift(scrim)
                    dialog.lift(sh_mgr._sh_win)
                else:
                    dialog.lift(scrim)
                _paint_fbtn(btn_cancel, "CANCELAR", "#FFFFFF", "#0F172A")
                _paint_fbtn(btn_del, "EXCLUIR", RED, "#FFFFFF")

        _sync_geom()
        scrim.deiconify()
        dialog.deiconify()
        _sync_geom()
        dialog.bind("<Escape>", _close)
        state["bind_cfg"] = top.bind("<Configure>", _sync_geom, add="+")
        dialog.focus_set()

    # ── Modal de Lançamento (Passo 1 de 2 -> Passo 2 de 2) ───────────────────

    def open_lancamento_modal(self):
        self.close_active_popups()

        from pages.cadastro_produtos import _LayeredPopupShadow, _clip_popup_rounded, _set_win32_owner

        top = self.winfo_toplevel()
        top.update_idletasks()
        BG_MODAL = "#FAF8F4"
        DIVIDER = "#E5E0D5"
        GREEN = "#1B4332"
        BTN_BLUE = _C["primary"]
        BTN_BLUE_HOV = _C["primary_hover"]
        CANCEL_HOV = "#EFECE3"
        RADIUS = 16

        rx, ry = top.winfo_rootx(), top.winfo_rooty()
        rw, rh = top.winfo_width(), top.winfo_height()

        scrim = create_modal_scrim(top, alpha=0.36, bg="#111827")

        dialog = tk.Toplevel(top)
        dialog.withdraw()
        dialog.overrideredirect(True)
        dialog.configure(bg="#DDD8CE")
        _set_win32_owner(dialog, top)
        sh_mgr = _LayeredPopupShadow(dialog, top)

        closed = {"v": False}
        cur_dim = [520, 232]
        state = {"step": 1, "action": "despesa", "bind_cfg": None, "inner_pop": None}

        def _sync_geom(_=None):
            if closed["v"] or not dialog.winfo_exists():
                return
            try:
                top.update_idletasks()
                tx, ty = top.winfo_rootx(), top.winfo_rooty()
                tw, th = top.winfo_width(), top.winfo_height()
                W, H = cur_dim
                px = tx + (tw - W) // 2
                py = ty + (th - H) // 2
                scrim.geometry(f"{tw}x{th}+{tx}+{ty}")
                dialog.geometry(f"{W}x{H}+{px}+{py}")
                _clip_popup_rounded(dialog, W, H, radius=RADIUS)
                sh_mgr.update(px, py, W, H, radius=RADIUS)
                scrim.lift(top)
                if sh_mgr._sh_win is not None and sh_mgr._sh_win.winfo_exists():
                    sh_mgr._sh_win.lift(scrim)
                    dialog.lift(sh_mgr._sh_win)
                else:
                    dialog.lift(scrim)
            except Exception:
                pass

        def _close_inner_pop():
            bid_ip = state.get("inner_pop_bid")
            own_ip = state.get("inner_pop_owner")
            state["inner_pop_bid"] = None
            state["inner_pop_owner"] = None
            if bid_ip and own_ip is not None:
                try:
                    if own_ip.winfo_exists():
                        own_ip.unbind("<Button-1>", bid_ip)
                except Exception:
                    pass
            ip = state.get("inner_pop")
            state["inner_pop"] = None
            if ip is not None:
                try:
                    ip.destroy()
                except Exception:
                    pass

        def _close(_=None):
            if closed["v"]:
                return
            closed["v"] = True
            _close_inner_pop()
            self._lanc_dialog = None
            self._lanc_close_fn = None
            try:
                if state["bind_cfg"]:
                    top.unbind("<Configure>", state["bind_cfg"])
            except Exception:
                pass
            for fn in (sh_mgr.destroy, dialog.destroy, scrim.destroy):
                try:
                    fn()
                except Exception:
                    pass
            try:
                top.lift()
                top.focus_force()
            except Exception:
                pass

        self._lanc_dialog = dialog
        self._lanc_close_fn = _close
        scrim.bind("<Button-1>", _close)

        inner = tk.Frame(dialog, bg=BG_MODAL)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # Header
        hdr = tk.Frame(inner, bg=BG_MODAL, height=60)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)

        hdr_l = tk.Frame(hdr, bg=BG_MODAL)
        hdr_l.pack(side="left", padx=20, pady=8)
        lbl_title = _CrispText(hdr_l, text="Finanças", font=_get_font(13.2, "bold"), fg="#0F172A", bg=BG_MODAL)
        lbl_title.pack(anchor="w")
        lbl_sub = _CrispText(hdr_l, text="Passo 1 de 2 — Selecione o que deseja fazer", font=_get_font(9.1, "semibold"), fg="#64748B", bg=BG_MODAL)
        lbl_sub.pack(anchor="w", pady=(1, 0))

        close_cv = tk.Canvas(hdr, width=64, height=30, bg=BG_MODAL, bd=0, highlightthickness=0, cursor="hand2")
        close_cv.pack(side="right", padx=18)
        c_norm = _make_box_img(64, 30, 8, _hex_to_rgba(BG_MODAL), _hex_to_rgba("#D6D1C6"), 1.0, master=close_cv)
        c_hov = _make_box_img(64, 30, 8, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#B8B3A8"), 1.0, master=close_cv)
        close_cv._refs = (c_norm, c_hov)
        cbg_id = close_cv.create_image(0, 0, image=c_norm, anchor="nw")
        close_cv.create_text(32, 15, text="Fechar", font=_get_font(9.1, "bold"), fill="#0F172A", anchor="center")
        close_cv.bind("<Enter>", lambda _e: close_cv.itemconfigure(cbg_id, image=c_hov))
        close_cv.bind("<Leave>", lambda _e: close_cv.itemconfigure(cbg_id, image=c_norm))
        close_cv.bind("<Button-1>", _close)

        tk.Frame(inner, bg=DIVIDER, height=1).pack(side="top", fill="x")

        # Footer 50% / 50%
        footer = tk.Frame(inner, bg=BG_MODAL, height=48)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        tk.Frame(inner, bg=DIVIDER, height=1).pack(side="bottom", fill="x")

        btn_left = tk.Label(
            footer,
            text="CANCELAR",
            font=_get_font(10.2, "bold"),
            fg="#0F172A",
            bg=BG_MODAL,
            bd=0,
            cursor="hand2",
        )
        btn_left.place(relx=0.0, rely=0.0, relwidth=0.5, relheight=1.0)
        btn_left.bind("<Enter>", lambda _e: btn_left.configure(bg=CANCEL_HOV))
        btn_left.bind("<Leave>", lambda _e: btn_left.configure(bg=BG_MODAL))

        tk.Frame(footer, bg=DIVIDER, width=1).place(relx=0.5, rely=0.0, relheight=1.0)

        btn_right = tk.Label(
            footer,
            text="AVANÇAR",
            font=_get_font(10.2, "bold"),
            fg="#FFFFFF",
            bg=BTN_BLUE,
            bd=0,
            cursor="hand2",
        )
        btn_right.place(relx=0.5, rely=0.0, relwidth=0.5, relheight=1.0)
        btn_right.bind("<Enter>", lambda _e: btn_right.configure(bg=BTN_BLUE_HOV))
        btn_right.bind("<Leave>", lambda _e: btn_right.configure(bg=BTN_BLUE))

        body = tk.Frame(inner, bg=BG_MODAL)
        body.pack(side="top", fill="both", expand=True, padx=18, pady=12)

        state["selected_exp_key"] = None
        state["selected_exp_item"] = None

        def _step1_sub_text() -> str:
            return (
                "Passo 1 de 3 — Selecione o que deseja fazer"
                if state["action"] == "pagar_despesa"
                else "Passo 1 de 2 — Selecione o que deseja fazer"
            )

        def _render_step1():
            _close_inner_pop()
            state["step"] = 1
            cur_dim[:] = [520, 232]
            lbl_title.set_style(text="Finanças")
            lbl_sub.set_style(text=_step1_sub_text())
            btn_left.configure(text="CANCELAR")
            btn_right.configure(text="AVANÇAR")
            btn_left.bind("<Button-1>", _close)
            btn_right.bind("<Button-1>", lambda _e: _render_step2())

            for ch in body.winfo_children():
                ch.destroy()

            cards_row = tk.Frame(body, bg=BG_MODAL)
            cards_row.pack(fill="both", expand=True)
            cards_row.columnconfigure(0, weight=1, uniform="lstep1")
            cards_row.columnconfigure(1, weight=1, uniform="lstep1")

            opt_specs = [
                ("despesa", "Lançar despesa", "Operacional, temporária ou fixa."),
                ("pagar_despesa", "Pagamento despesas", "Despesas e capital de giro em crédito."),
            ]
            card_canvases = {}

            def _redraw_opt(key: str):
                cv = card_canvases[key]
                w_c = int(cv.cget("width"))
                h_c = int(cv.cget("height"))
                sel = (state["action"] == key)
                fill_r = _hex_to_rgba("#E4EDE7" if sel else "#FFFFFF")
                bord_r = _hex_to_rgba(GREEN if sel else "#DDD8CE")
                cv.delete("all")
                img = _make_box_img(w_c, h_c, 12, fill_r, bord_r, border_px=1.3 if sel else 1.0, master=cv)
                cv._bg_ref = img
                cv.create_image(0, 0, image=img, anchor="nw")
                title_t, sub_t = next((t, s) for k, t, s in opt_specs if k == key)
                cv.create_text(16, 28, text=title_t, font=_get_font(11.0, "bold"), fill="#0F172A", anchor="w")
                cv.create_text(16, 52, text=sub_t, font=_get_font(9.2), fill="#475569", anchor="w")

            def _pick(key: str):
                state["action"] = key
                lbl_sub.set_style(text=_step1_sub_text())
                for k in card_canvases:
                    _redraw_opt(k)

            dialog._pick_action = _pick

            for idx, (key, _t, _s) in enumerate(opt_specs):
                cv = tk.Canvas(cards_row, width=232, height=82, bg=BG_MODAL, bd=0, highlightthickness=0, cursor="hand2")
                cv.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 5, 5 if idx == 0 else 0), pady=2)
                card_canvases[key] = cv
                cv.bind("<Button-1>", lambda _e, k=key: _pick(k))
                cv.bind("<Double-Button-1>", lambda _e, k=key: (_pick(k), _render_step2()))
                _redraw_opt(key)

            _sync_geom()

        def _make_field_box(parent_f, label_t: str, init_val: str = "", placeholder: str = "", width: int | None = None, stepper: bool = False):
            wrap_f = tk.Frame(parent_f, bg=BG_MODAL)
            lbl_w = _CrispText(wrap_f, text=label_t, font=_get_font(8.8, "semibold"), fg="#334155", bg=BG_MODAL)
            lbl_w.pack(anchor="w", pady=(0, 3))
            cv = tk.Canvas(wrap_f, height=36, bg=BG_MODAL, bd=0, highlightthickness=0)
            if width is not None:
                cv.configure(width=width)
            cv.pack(fill="x")
            has_ph = [bool(placeholder and not init_val)]
            sv = tk.StringVar(value=init_val if init_val else placeholder)
            focused = [False]
            bg_ref = [None]

            def _redraw_box(e=None):
                bw_i = max(80, int(e.width if e else (width or cv.winfo_width() or 210)))
                cv.delete("bg")
                col_b = _hex_to_rgba(BTN_BLUE if focused[0] else "#DDD8CE")
                img = _make_box_img(bw_i, 36, 9, (255, 255, 255, 255), col_b, border_px=1.3 if focused[0] else 1.0, master=cv)
                bg_ref[0] = img
                cv.create_image(0, 0, image=img, anchor="nw", tags=("bg",))
                if stepper:
                    sx = bw_i - 14
                    cv.create_polygon(sx - 4, 15, sx + 4, 15, sx, 10, fill="#64748B", outline="", tags=("bg",))
                    cv.create_polygon(sx - 4, 21, sx + 4, 21, sx, 26, fill="#64748B", outline="", tags=("bg",))
                cv.tag_lower("bg")

            cv.bind("<Configure>", _redraw_box)
            _redraw_box()
            pad_r = 34 if stepper else 22
            ent = tk.Entry(
                cv,
                textvariable=sv,
                font=_get_font(9.6),
                fg="#64748B" if has_ph[0] else "#0F172A",
                bg="#FFFFFF",
                bd=0,
                highlightthickness=0,
                insertbackground=BTN_BLUE,
            )
            ent.place(x=11, y=7, relwidth=1.0, width=-pad_r, height=22)

            def _fin(_e=None):
                focused[0] = True
                if has_ph[0]:
                    has_ph[0] = False
                    sv.set("")
                    ent.configure(fg="#0F172A")
                _redraw_box()

            def _fout(_e=None):
                focused[0] = False
                if placeholder and not sv.get().strip():
                    has_ph[0] = True
                    sv.set(placeholder)
                    ent.configure(fg="#64748B")
                _redraw_box()

            ent.bind("<FocusIn>", _fin)
            ent.bind("<FocusOut>", _fout)

            def _get_val() -> str:
                return "" if has_ph[0] else sv.get().strip()

            def _on_click(e):
                if stepper:
                    w_cur = max(80, int(cv.winfo_width() or 210))
                    if e.x >= w_cur - 26:
                        cur_v = _parse_money(_get_val())
                        delta = 1.0 if e.y < 18 else -1.0
                        nxt = max(0.0, round(cur_v + delta, 2))
                        has_ph[0] = False
                        ent.configure(fg="#0F172A")
                        sv.set(f"{nxt:.2f}".replace(".", ","))
                        return
                ent.focus_set()

            cv.bind("<Button-1>", _on_click)
            return wrap_f, sv, ent, _get_val, lbl_w

        def _make_select_box(parent_f, label_t: str, options: list[str], init_val: str = "", placeholder: str = "", on_change=None):
            wrap_f = tk.Frame(parent_f, bg=BG_MODAL)
            _CrispText(wrap_f, text=label_t, font=_get_font(8.8, "semibold"), fg="#334155", bg=BG_MODAL).pack(anchor="w", pady=(0, 3))
            cv = tk.Canvas(wrap_f, height=36, bg=BG_MODAL, bd=0, highlightthickness=0, cursor="hand2")
            cv.pack(fill="x")
            val_ref = [init_val]
            focused = [False]
            bg_ref = [None]

            def _redraw_sel(e=None):
                bw_i = max(90, int(e.width if e else (cv.winfo_width() or 210)))
                cv.delete("all")
                is_empty = not val_ref[0]
                disp_txt = placeholder if is_empty else val_ref[0]
                txt_col = "#64748B" if is_empty else "#0F172A"
                b_col = _hex_to_rgba(BTN_BLUE if focused[0] else "#DDD8CE")
                img = _make_box_img(bw_i, 36, 9, (255, 255, 255, 255), b_col, border_px=1.3 if focused[0] else 1.0, master=cv)
                bg_ref[0] = img
                cv.create_image(0, 0, image=img, anchor="nw")
                cv.create_text(12, 18, text=disp_txt, font=_get_font(9.4, "normal" if is_empty else "semibold"), fill=txt_col, anchor="w")
                cx, cy = bw_i - 16, 18
                cv.create_line(cx - 4, cy - 2, cx, cy + 2, cx + 4, cy - 2, fill="#64748B" if is_empty else "#0F172A", width=1.6, capstyle="round", joinstyle="round")

            def _open_opts(_e=None):
                already = getattr(state.get("inner_pop"), "_anchor_cv", None) is cv
                _close_inner_pop()
                if already:
                    focused[0] = False
                    _redraw_sel()
                    return
                focused[0] = True
                _redraw_sel()
                cv.update_idletasks()
                pw_d = max(180, int(cv.winfo_width() or 210))
                row_h_d = 34
                ph_d = len(options) * row_h_d + 14
                p_sub, cv_sub, bg_s, sh_s = _create_layered_popover(dialog, pw_d, ph_d, radius=11, border_hex="#CBD5E1", border_px=1.2)
                p_sub._anchor_cv = cv
                state["inner_pop"] = p_sub
                b_sub = tk.Frame(cv_sub, bg="#FFFFFF")
                cv_sub.create_window(1, 7, window=b_sub, anchor="nw", width=pw_d - 2, height=ph_d - 14)

                pill_w_d = pw_d - 14
                pill_h_d = row_h_d - 4
                sel_img_d = _make_box_img(pill_w_d, pill_h_d, 8, _hex_to_rgba("#EAEFF8"), _hex_to_rgba("#BFDBFE"), border_px=1.0, master=p_sub)
                hov_img_d = _make_box_img(pill_w_d, pill_h_d, 8, _hex_to_rgba("#F4F7FC"), master=p_sub)
                p_sub._pill_refs = (sel_img_d, hov_img_d)

                for opt in options:
                    is_s = (opt == val_ref[0])
                    rw = tk.Canvas(b_sub, width=pill_w_d, height=row_h_d, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
                    rw.pack(fill="x", padx=6)
                    if is_s:
                        rw.create_image(pill_w_d // 2, row_h_d // 2, image=sel_img_d, anchor="center")
                    else:
                        hid = rw.create_image(pill_w_d // 2, row_h_d // 2, image=hov_img_d, anchor="center", state="hidden")
                    rw.create_text(11, row_h_d // 2, text=opt, font=_get_font(9.4, "semibold" if is_s else "normal"), fill="#1976D2" if is_s else "#334155", anchor="w")
                    if not is_s:
                        rw.bind("<Enter>", lambda _ev, r=rw, h_id=hid: r.itemconfigure(h_id, state="normal"))
                        rw.bind("<Leave>", lambda _ev, r=rw, h_id=hid: r.itemconfigure(h_id, state="hidden"))

                    def _pick_opt(_ev=None, v=opt):
                        val_ref[0] = v
                        focused[0] = False
                        _close_inner_pop()
                        _redraw_sel()
                        if on_change is not None:
                            on_change(v)

                    rw.bind("<Button-1>", _pick_opt)

                px_s = int(cv.winfo_rootx())
                py_s = int(cv.winfo_rooty() + 38)
                scr_h = dialog.winfo_screenheight()
                if py_s + ph_d > scr_h - 12:
                    py_s = max(8, int(cv.winfo_rooty() - ph_d - 4))
                _place_layered_popover(p_sub, cv_sub, bg_s, sh_s, px_s, py_s, pw_d, ph_d, radius=11, border_hex="#CBD5E1", border_px=1.2)
                p_sub.bind("<Escape>", lambda _ev: (focused.__setitem__(0, False), _redraw_sel(), _close_inner_pop()))

                def _out_sub(ev):
                    if state.get("inner_pop") is not p_sub or not p_sub.winfo_exists():
                        return
                    x1, y1 = p_sub.winfo_rootx(), p_sub.winfo_rooty()
                    in_p = (x1 <= ev.x_root <= x1 + p_sub.winfo_width() and y1 <= ev.y_root <= y1 + p_sub.winfo_height())
                    cx1, cy1 = cv.winfo_rootx(), cv.winfo_rooty()
                    in_a = (cx1 <= ev.x_root <= cx1 + cv.winfo_width() and cy1 <= ev.y_root <= cy1 + cv.winfo_height())
                    if not (in_p or in_a):
                        focused[0] = False
                        _redraw_sel()
                        _close_inner_pop()

                def _arm_sub():
                    if p_sub.winfo_exists():
                        state["inner_pop_owner"] = dialog
                        state["inner_pop_bid"] = dialog.bind("<Button-1>", _out_sub, add="+")

                p_sub.after_idle(_arm_sub)

            cv.bind("<Configure>", _redraw_sel)
            cv.bind("<Button-1>", _open_opts)
            _redraw_sel()
            return wrap_f, val_ref, _redraw_sel

        def _make_date_box(parent_f, label_t: str, init_dt: datetime.date):
            wrap_f = tk.Frame(parent_f, bg=BG_MODAL)
            lbl_d = _CrispText(wrap_f, text=label_t, font=_get_font(8.8, "semibold"), fg="#334155", bg=BG_MODAL)
            lbl_d.pack(anchor="w", pady=(0, 3))
            wrap_f._lbl_title = lbl_d
            cv = tk.Canvas(wrap_f, height=36, bg=BG_MODAL, bd=0, highlightthickness=0)
            cv.pack(fill="x")
            sv = tk.StringVar(value=init_dt.strftime("%d/%m/%Y"))
            focused = [False]
            bg_ref = [None]

            def _redraw_d(e=None):
                bw_i = max(90, int(e.width if e else (cv.winfo_width() or 210)))
                cv.delete("bg")
                col_b = _hex_to_rgba(BTN_BLUE if focused[0] else "#DDD8CE")
                img = _make_box_img(bw_i, 36, 9, (255, 255, 255, 255), col_b, border_px=1.3 if focused[0] else 1.0, master=cv)
                bg_ref[0] = img
                cv.create_image(0, 0, image=img, anchor="nw", tags=("bg",))
                cv.create_image(bw_i - 14, 18, image=self._ico_cal, anchor="center", tags=("bg",))
                cv.tag_lower("bg")

            cv.bind("<Configure>", _redraw_d)
            _redraw_d()
            ent = tk.Entry(cv, textvariable=sv, font=_get_font(9.6), fg="#0F172A", bg="#FFFFFF", bd=0, highlightthickness=0, insertbackground=BTN_BLUE)
            ent.place(x=11, y=7, relwidth=1.0, width=-36, height=22)
            ent.bind("<FocusIn>", lambda _e: (focused.__setitem__(0, True), _redraw_d()))
            ent.bind("<FocusOut>", lambda _e: (focused.__setitem__(0, False), _redraw_d()))

            def _open_cal_pick(_e=None):
                already = getattr(state.get("inner_pop"), "_anchor_cv", None) is cv
                _close_inner_pop()
                if already:
                    return
                from pages.cliente_cadastro import _CalendarPopup

                cur_dt = _parse_date_br(sv.get()) or datetime.date.today()

                def _on_pick_dt(dt_sel: datetime.date):
                    sv.set(dt_sel.strftime("%d/%m/%Y"))
                    ent.configure(fg="#0F172A")
                    _close_inner_pop()

                cal_win = _CalendarPopup(dialog, initial_date=cur_dt, anchor_widget=cv, on_select=_on_pick_dt)
                cal_win._anchor_cv = cv
                state["inner_pop"] = cal_win

            def _on_click_d(e):
                w_cur = max(90, int(cv.winfo_width() or 210))
                if e.x >= w_cur - 30:
                    _open_cal_pick()
                else:
                    _close_inner_pop()
                    ent.focus_set()

            cv.bind("<Button-1>", _on_click_d)
            cv.bind("<Motion>", lambda e: cv.configure(cursor="hand2" if e.x >= max(90, int(cv.winfo_width() or 210)) - 30 else "xterm"))
            return wrap_f, sv, ent

        def _parse_money(raw: str) -> float:
            s = str(raw or "").strip().replace("R$", "").replace(" ", "")
            if "," in s and "." in s:
                s = s.replace(".", "").replace(",", ".")
            else:
                s = s.replace(",", ".")
            try:
                v = float(s)
                return v if v > 0 else 0.0
            except Exception:
                return 0.0

        def _render_step2():
            _close_inner_pop()
            state["step"] = 2
            for ch in body.winfo_children():
                ch.destroy()

            today_dt = datetime.date.today()
            today_str = today_dt.strftime("%d/%m/%Y")
            err_var = tk.StringVar(value="")

            if state["action"] == "despesa":
                lbl_title.set_style(text="Lançar despesa")
                lbl_sub.set_style(text="Passo 2 de 2 — Operacional, temporária ou fixa")

                # Row 1: Tipo de despesa + Categoria
                r1 = tk.Frame(body, bg=BG_MODAL)
                r1.pack(fill="x", pady=(0, 8))
                r1.columnconfigure(0, weight=1, uniform="r1d")
                r1.columnconfigure(1, weight=1, uniform="r1d")

                f_tipo, ref_tipo, _ = _make_select_box(
                    r1,
                    "Tipo de despesa",
                    ["Despesas operacionais", "Despesas temporárias", "Despesas fixas"],
                    init_val="",
                    placeholder="Selecione o tipo de despesa",
                )
                f_tipo.grid(row=0, column=0, sticky="ew", padx=(0, 6))

                f_cat, ref_cat, _ = _make_select_box(
                    r1,
                    "Categoria",
                    ["Investimentos", "Obras", "Custo operacional", "Capital de giro"],
                    init_val="",
                    placeholder="Selecione a categoria",
                )
                f_cat.grid(row=0, column=1, sticky="ew", padx=(6, 0))

                # Row 2: Descrição da despesa
                f_desc, _sv_desc, ent_desc, get_desc, _ = _make_field_box(
                    body,
                    "Descrição da despesa",
                    init_val="",
                    placeholder="Ex.: Farinha, reforma do balcão ou equipamento",
                )
                f_desc.pack(fill="x", pady=(0, 8))

                # Row 3: Forma de pagamento + Valor
                r3 = tk.Frame(body, bg=BG_MODAL)
                r3.pack(fill="x", pady=(0, 8))
                r3.columnconfigure(0, weight=1, uniform="r3d")
                r3.columnconfigure(1, weight=1, uniform="r3d")

                f_val, _sv_val, _ent_val, get_val, lbl_val = _make_field_box(
                    r3,
                    "Valor (R$)",
                    init_val="",
                    placeholder="0,00",
                    stepper=True,
                )
                f_val.grid(row=0, column=1, sticky="ew", padx=(6, 0))

                # Container para campos progressivos (Modo: À vista / Parcelado / Recorrente mensal)
                from data.carteira_db import (
                    compute_card_invoice_dates as _calc_card_dt,
                    format_cartao_label as _fmt_card_lbl,
                    get_all_cartoes as _get_carteira_cards,
                    get_principal_cartao as _get_principal_card,
                )
                carteira_cards = _get_carteira_cards(force_reload=True, include_inactive=False)
                card_label_map = {_fmt_card_lbl(c): c for c in carteira_cards}
                pri_card = _get_principal_card()
                init_card_lbl = _fmt_card_lbl(pri_card) if pri_card else (next(iter(card_label_map.keys()), ""))

                parc_wrap = tk.Frame(body, bg=BG_MODAL)
                parc_row_card = tk.Frame(parc_wrap, bg=BG_MODAL)
                parc_row_1 = tk.Frame(parc_wrap, bg=BG_MODAL)
                parc_row_2 = tk.Frame(parc_wrap, bg=BG_MODAL)
                parc_row_2.columnconfigure(0, weight=1, uniform="r5d")
                parc_row_2.columnconfigure(1, weight=1, uniform="r5d")
                rec_row_3 = tk.Frame(parc_wrap, bg=BG_MODAL)

                if card_label_map:
                    f_card, ref_card, _redraw_card_sel = _make_select_box(
                        parc_row_card,
                        "Cartão de crédito (Carteira)",
                        list(card_label_map.keys()),
                        init_val=init_card_lbl,
                        on_change=lambda _v: (_sync_card_due_date(), _refresh_progressive()),
                    )
                    f_card.pack(fill="x")
                else:
                    ref_card = [""]

                def _sync_card_due_date():
                    forma_cur = str(ref_meio[0] or "").strip().lower()
                    if ("créd" in forma_cur or "cred" in forma_cur) and card_label_map:
                        c_obj = card_label_map.get(ref_card[0]) or pri_card
                        if c_obj is not None:
                            calc_d = _calc_card_dt(c_obj, today_dt)
                            sv_dt1.set(calc_d["data_vencimento_str"])
                            if hasattr(f_dt1, "_ent_widget") and f_dt1._ent_widget.winfo_exists():
                                f_dt1._ent_widget.configure(fg="#0F172A")

                f_nparc, _sv_nparc, _ent_nparc, get_nparc, _ = _make_field_box(
                    parc_row_2,
                    "Número de parcelas",
                    init_val="",
                    placeholder="Ex.: 3",
                )
                f_dur, ref_dur, _redraw_dur = _make_select_box(
                    parc_row_2,
                    "Duração da recorrência",
                    ["Contínua (até cancelar)", "Limitar por meses"],
                    init_val="Contínua (até cancelar)",
                    on_change=lambda _v: _refresh_progressive(),
                )
                f_dt1, sv_dt1, _ent_dt1 = _make_date_box(parc_row_2, "Data do 1º pagamento", today_dt)
                f_dt1.grid(row=0, column=1, sticky="ew", padx=(6, 0))

                f_nmeses, _sv_nmeses, _ent_nmeses, get_nmeses, _ = _make_field_box(
                    rec_row_3,
                    "Quantidade de meses",
                    init_val="",
                    placeholder="Ex.: 12",
                )
                f_nmeses.pack(fill="x")

                parc_modes_all = ["À vista / Única", "Parcelado (dividir valor)", "Recorrente (todo mês)"]
                parc_modes_cash = ["À vista (única)", "Recorrente (todo mês)"]
                parc_mode_opts = list(parc_modes_cash)

                def _refresh_progressive(*_):
                    forma_cur = str(ref_meio[0] or "").strip().lower()
                    is_credit_card = ("créd" in forma_cur or "cred" in forma_cur)
                    has_cards_row = bool(is_credit_card and card_label_map)
                    extra_card_h = 62 if has_cards_row else 0
                    supports_inst = ("boleto" in forma_cur or is_credit_card)
                    target_opts = parc_modes_all if supports_inst else parc_modes_cash
                    if parc_mode_opts != target_opts:
                        parc_mode_opts[:] = target_opts
                        cur_m = str(ref_parc[0] or "")
                        if cur_m.startswith("Recorrente"):
                            ref_parc[0] = "Recorrente (todo mês)"
                        elif cur_m.startswith("Parcelado") and supports_inst:
                            ref_parc[0] = "Parcelado (dividir valor)"
                        else:
                            ref_parc[0] = target_opts[0]
                        _redraw_parc_sel()

                    mode_cur = str(ref_parc[0] or "")
                    is_parc = supports_inst and mode_cur.startswith("Parcelado")
                    is_rec = mode_cur.startswith("Recorrente")
                    is_single_deferred = supports_inst and not is_parc and not is_rec
                    is_rec_lim = is_rec and str(ref_dur[0] or "").startswith("Limitar")

                    if is_rec:
                        lbl_val.set_style(text="Valor mensal (R$)")
                        if hasattr(f_dt1, "_lbl_title"):
                            f_dt1._lbl_title.set_style(text="Data do 1º lançamento")
                    elif is_parc:
                        lbl_val.set_style(text="Valor total (R$)")
                        if hasattr(f_dt1, "_lbl_title"):
                            f_dt1._lbl_title.set_style(text="Data do 1º pagamento")
                    elif is_single_deferred:
                        lbl_val.set_style(text="Valor total (R$)")
                        if hasattr(f_dt1, "_lbl_title"):
                            f_dt1._lbl_title.set_style(text="Data de pagamento")
                    else:
                        lbl_val.set_style(text="Valor (R$)")

                    if not parc_wrap.winfo_manager():
                        parc_wrap.pack(fill="x", before=lbl_err, pady=(0, 6))
                    if has_cards_row:
                        if not parc_row_card.winfo_manager():
                            parc_row_card.pack(fill="x", before=parc_row_1, pady=(0, 6))
                    elif parc_row_card.winfo_manager():
                        parc_row_card.pack_forget()
                    if not parc_row_1.winfo_manager():
                        parc_row_1.pack(fill="x", pady=(0, 6))

                    if not is_parc and not is_rec and not is_single_deferred:
                        if rec_row_3.winfo_manager():
                            rec_row_3.pack_forget()
                        if parc_row_2.winfo_manager():
                            parc_row_2.pack_forget()
                        cur_dim[:] = [540, 424 + extra_card_h]
                    elif is_single_deferred:
                        if f_nparc.winfo_manager():
                            f_nparc.grid_forget()
                        if f_dur.winfo_manager():
                            f_dur.grid_forget()
                        if rec_row_3.winfo_manager():
                            rec_row_3.pack_forget()
                        if not parc_row_2.winfo_manager():
                            parc_row_2.pack(fill="x", pady=(2, 4))
                        f_dt1.grid(row=0, column=0, columnspan=2, sticky="ew", padx=0)
                        cur_dim[:] = [540, 494 + extra_card_h]
                    else:
                        if not parc_row_2.winfo_manager():
                            parc_row_2.pack(fill="x", pady=(2, 4))
                        f_dt1.grid(row=0, column=1, columnspan=1, sticky="ew", padx=(6, 0))
                        if is_parc:
                            if f_dur.winfo_manager():
                                f_dur.grid_forget()
                            f_nparc.grid(row=0, column=0, sticky="ew", padx=(0, 6))
                            if rec_row_3.winfo_manager():
                                rec_row_3.pack_forget()
                            cur_dim[:] = [540, 494 + extra_card_h]
                        else:
                            if f_nparc.winfo_manager():
                                f_nparc.grid_forget()
                            f_dur.grid(row=0, column=0, sticky="ew", padx=(0, 6))
                            if is_rec_lim:
                                if not rec_row_3.winfo_manager():
                                    rec_row_3.pack(fill="x", pady=(4, 2))
                                cur_dim[:] = [540, 560 + extra_card_h]
                            else:
                                if rec_row_3.winfo_manager():
                                    rec_row_3.pack_forget()
                                cur_dim[:] = [540, 494 + extra_card_h]
                    _sync_geom()

                f_parc, ref_parc, _redraw_parc_sel = _make_select_box(
                    parc_row_1,
                    "Frequência / Parcelamento",
                    parc_mode_opts,
                    init_val=parc_mode_opts[0],
                    on_change=lambda _v: _refresh_progressive(),
                )
                f_parc.pack(fill="x")

                f_meio, ref_meio, _ = _make_select_box(
                    r3,
                    "Forma de pagamento",
                    ["Pix", "Dinheiro", "Transferência", "Cartão de Débito", "Cartão de Crédito", "Boleto"],
                    init_val="Pix",
                    on_change=lambda _v: (_sync_card_due_date(), _refresh_progressive()),
                )
                f_meio.grid(row=0, column=0, sticky="ew", padx=(0, 6))

                lbl_err = tk.Label(body, textvariable=err_var, font=_get_font(8.8, "semibold"), fg="#B91C1C", bg=BG_MODAL, anchor="w")
                lbl_err.pack(fill="x")

                self._lanc_step2_refs = {
                    "ref_tipo": ref_tipo,
                    "ref_cat": ref_cat,
                    "ref_meio": ref_meio,
                    "ref_parc": ref_parc,
                    "ref_dur": ref_dur,
                    "sv_dt1": sv_dt1,
                    "f_dt1": f_dt1,
                    "refresh_progressive": _refresh_progressive,
                    "parc_row_1": parc_row_1,
                    "parc_row_2": parc_row_2,
                    "rec_row_3": rec_row_3,
                    "lbl_val": lbl_val,
                }

                def _confirmar_despesa(_=None):
                    if not ref_tipo[0]:
                        err_var.set("Selecione o tipo de despesa.")
                        return
                    if not ref_cat[0]:
                        err_var.set("Selecione a categoria da despesa.")
                        return
                    desc_v = get_desc()
                    if not desc_v:
                        err_var.set("Informe a descrição da despesa.")
                        return
                    val_num = _parse_money(get_val())
                    if val_num <= 0.0:
                        err_var.set("Informe um valor maior que zero.")
                        return

                    forma_sel = ref_meio[0]
                    forma_low = forma_sel.lower()
                    supports_inst = ("boleto" in forma_low or "créd" in forma_low or "cred" in forma_low)
                    mode_sel = str(ref_parc[0] or "")
                    is_parc = supports_inst and mode_sel.startswith("Parcelado")
                    is_rec = mode_sel.startswith("Recorrente")
                    is_single_deferred = supports_inst and not is_parc and not is_rec
                    n_parc = 1
                    n_meses_rec = 0
                    dt1_str = today_str

                    if is_parc:
                        try:
                            n_parc = int(str(get_nparc() or "").strip())
                        except Exception:
                            n_parc = 0
                        if n_parc < 2:
                            err_var.set("Informe o número de parcelas (mínimo 2).")
                            return
                        dt1_obj = _parse_date_br(sv_dt1.get())
                        if dt1_obj is None:
                            err_var.set("Informe uma data válida para o 1º pagamento.")
                            return
                        dt1_str = dt1_obj.strftime("%d/%m/%Y")
                    elif is_rec:
                        dt1_obj = _parse_date_br(sv_dt1.get())
                        if dt1_obj is None:
                            err_var.set("Informe uma data válida para o 1º lançamento.")
                            return
                        dt1_str = dt1_obj.strftime("%d/%m/%Y")
                        if str(ref_dur[0] or "").startswith("Limitar"):
                            try:
                                n_meses_rec = int(str(get_nmeses() or "").strip())
                            except Exception:
                                n_meses_rec = 0
                            if n_meses_rec < 1:
                                err_var.set("Informe a quantidade de meses (mínimo 1).")
                                return
                    elif is_single_deferred:
                        dt1_obj = _parse_date_br(sv_dt1.get())
                        if dt1_obj is None:
                            err_var.set("Informe uma data válida para o pagamento.")
                            return
                        dt1_str = dt1_obj.strftime("%d/%m/%Y")

                    sel_c_obj = card_label_map.get(ref_card[0]) if ("créd" in forma_low or "cred" in forma_low) else None
                    res_add = add_financas_despesa(
                        descricao=desc_v,
                        valor=val_num,
                        tipo_despesa=ref_tipo[0],
                        categoria=ref_cat[0],
                        meio=forma_sel,
                        data_str=today_str,
                        parcelado=is_parc,
                        parcelas=n_parc,
                        data_primeiro_pgto=dt1_str,
                        recorrente=is_rec,
                        recorrente_meses=n_meses_rec,
                        cartao_id=(sel_c_obj or {}).get("id"),
                        cartao_nome=(ref_card[0] if sel_c_obj else ""),
                    )
                    _close()
                    self.refresh_data()
                    if self._app and hasattr(self._app, "show_toast"):
                        if is_rec:
                            cnt_r = int((res_add or {}).get("created_count") or 0)
                            if cnt_r > 0:
                                self._app.show_toast(f"Despesa recorrente mensal de {_format_brl(val_num)} lançada!")
                            else:
                                self._app.show_toast(f"Despesa recorrente agendada para {dt1_str} ({_format_brl(val_num)}/mês)!")
                        elif is_single_deferred and dt1_str != today_str:
                            self._app.show_toast(f"Despesa de {_format_brl(val_num)} agendada para {dt1_str}!")
                        else:
                            extra = f" ({n_parc}x)" if is_parc else ""
                            self._app.show_toast(f"Despesa de {_format_brl(val_num)}{extra} lançada em Finanças!")

                btn_left.configure(text="VOLTAR")
                btn_right.configure(text="LANÇAR")
                btn_left.bind("<Button-1>", lambda _e: _render_step1())
                btn_right.bind("<Button-1>", _confirmar_despesa)
                _refresh_progressive()
                dialog.after(30, lambda: ent_desc.focus_set() if ent_desc.winfo_exists() else None)
            else:
                import calendar as _cal_mod
                def _month_bounds(ref_d: datetime.date) -> tuple[datetime.date, datetime.date]:
                    ld = _cal_mod.monthrange(ref_d.year, ref_d.month)[1]
                    return ref_d.replace(day=1), datetime.date(ref_d.year, ref_d.month, ld)

                def _next_month_bounds(ref_d: datetime.date) -> tuple[datetime.date, datetime.date]:
                    y = ref_d.year + (1 if ref_d.month == 12 else 0)
                    m = 1 if ref_d.month == 12 else (ref_d.month + 1)
                    ld = _cal_mod.monthrange(y, m)[1]
                    return datetime.date(y, m, 1), datetime.date(y, m, ld)

                cur_m_ini, cur_m_fim = _month_bounds(today_dt)
                nxt_m_ini, nxt_m_fim = _next_month_bounds(today_dt)

                # Define faixa do filtro ativo na tela de Finanças (ou mês atual quando "Tudo"/"Mês atual")
                has_explicit_range = (self._dt_ini is not None or self._dt_fim is not None)
                if not has_explicit_range or getattr(self, "_preset", "") in ("Mês atual", "Este mês"):
                    dash_ini, dash_fim = cur_m_ini, cur_m_fim
                    dash_tag = f"Mês atual ({today_dt.strftime('%m/%Y')})"
                else:
                    dash_ini, dash_fim = self._dt_ini, self._dt_fim
                    if dash_ini and dash_fim and dash_ini == dash_fim:
                        dash_tag = dash_ini.strftime("%d/%m/%Y")
                    elif dash_ini and dash_fim:
                        dash_tag = f"{dash_ini.strftime('%d/%m/%Y')} a {dash_fim.strftime('%d/%m/%Y')}"
                    elif dash_ini:
                        dash_tag = f"a partir de {dash_ini.strftime('%d/%m/%Y')}"
                    else:
                        dash_tag = f"até {dash_fim.strftime('%d/%m/%Y')}"

                scope_mode = [state.get("pag_scope") or "filtro"]
                cur_dim[:] = [560, 444]
                lbl_title.set_style(text="Pagamento despesas")

                # Barra compacta para escolher entre o Período do Filtro, Mês atual ou Próximo mês
                scope_bar = tk.Frame(body, bg=BG_MODAL)
                scope_bar.pack(fill="x", pady=(0, 8))
                scope_opts = [("filtro", "Período do filtro" if has_explicit_range else "Mês atual")]
                if not has_explicit_range or (dash_ini, dash_fim) != (cur_m_ini, cur_m_fim):
                    if ("filtro", "Mês atual") not in scope_opts:
                        scope_opts.append(("mes_atual", "Mês atual"))
                scope_opts.append(("prox_mes", "Próximo mês"))
                scope_btns: dict[str, tk.Canvas] = {}

                list_wrap = tk.Frame(body, bg=BG_MODAL)
                list_wrap.pack(fill="both", expand=True)

                sb_exp = _ThinScrollbar(list_wrap, bg=BG_MODAL, width=8)
                cv_exp = tk.Canvas(list_wrap, height=238, bg=BG_MODAL, bd=0, highlightthickness=0)
                sb_exp.pack(side="right", fill="y", padx=(4, 0))
                cv_exp.pack(side="left", fill="both", expand=True)
                cv_exp.configure(yscrollcommand=sb_exp.set)
                sb_exp._cmd = cv_exp.yview

                exp_inner = tk.Frame(cv_exp, bg=BG_MODAL)
                exp_win_id = cv_exp.create_window((0, 0), window=exp_inner, anchor="nw")
                cv_exp.bind("<Configure>", lambda e: cv_exp.itemconfig(exp_win_id, width=e.width))
                exp_inner.bind("<Configure>", lambda _e: cv_exp.configure(scrollregion=cv_exp.bbox("all")))

                def _mw_exp(e):
                    scroll_canvas_wheel(cv_exp, e, step_scale=0.42, sync_idle=False)

                cv_exp.bind("<MouseWheel>", _mw_exp)
                exp_inner.bind("<MouseWheel>", _mw_exp)

                exp_cards = {}
                cur_despesas_ref: list[dict] = []

                def _redraw_exp_card(item_d: dict):
                    cv = exp_cards.get(item_d["key"])
                    if cv is None or not cv.winfo_exists():
                        return
                    wc = max(360, int(cv.winfo_width() or 498))
                    hc = 68
                    sel = (state["selected_exp_key"] == item_d["key"])
                    fill_r = _hex_to_rgba("#E4EDE7" if sel else "#FFFFFF")
                    bord_r = _hex_to_rgba(GREEN if sel else "#DDD8CE")
                    cv.delete("all")
                    img = _make_box_img(wc, hc, 11, fill_r, bord_r, border_px=1.35 if sel else 1.0, master=cv)
                    cv._bg_ref = img
                    cv.create_image(0, 0, image=img, anchor="nw")
                    cv.create_text(14, 23, text=item_d["titulo"], font=_get_font(10.0, "bold"), fill="#0F172A", anchor="w")
                    cv.create_text(14, 46, text=item_d["subtitulo"], font=_get_font(8.8), fill="#475569", anchor="w")
                    if item_d.get("permite_avulso"):
                        r_lbl = "Valor livre"
                        r_sub = "Abatimento em crédito"
                        r_col = GREEN if sel else "#0F172A"
                        r_sub_col = "#64748B"
                    elif item_d.get("atrasada"):
                        r_lbl = _format_brl(item_d["saldo_aberto"])
                        r_sub = (
                            f"Despesa atrasada (de {_format_brl(item_d['total_original'])})"
                            if item_d["total_pago"] > 0
                            else "Despesa atrasada"
                        )
                        r_col = "#B91C1C"
                        r_sub_col = "#DC2626"
                    else:
                        r_lbl = _format_brl(item_d["saldo_aberto"])
                        r_sub = (
                            f"Em aberto (de {_format_brl(item_d['total_original'])})"
                            if item_d["total_pago"] > 0
                            else "Em aberto"
                        )
                        r_col = "#991B1B" if item_d["saldo_aberto"] > 0 else GREEN
                        r_sub_col = "#64748B"
                    cv.create_text(wc - 14, 23, text=r_lbl, font=_get_font(10.5, "bold"), fill=r_col, anchor="e")
                    cv.create_text(wc - 14, 46, text=r_sub, font=_get_font(8.4, "bold" if item_d.get("atrasada") else "normal"), fill=r_sub_col, anchor="e")

                def _select_exp(item_d: dict):
                    state["selected_exp_key"] = item_d["key"]
                    state["selected_exp_item"] = item_d
                    for it_row in cur_despesas_ref:
                        _redraw_exp_card(it_row)

                def _active_scope_range() -> tuple[datetime.date | None, datetime.date | None, str]:
                    sc = scope_mode[0]
                    if sc == "mes_atual":
                        return cur_m_ini, cur_m_fim, f"Mês atual ({today_dt.strftime('%m/%Y')})"
                    if sc == "prox_mes":
                        return nxt_m_ini, nxt_m_fim, f"Próximo mês ({nxt_m_ini.strftime('%m/%Y')})"
                    return dash_ini, dash_fim, dash_tag

                def _paint_scope_btns():
                    for sk, sc_cv in scope_btns.items():
                        sel_s = (scope_mode[0] == sk)
                        bw_s = int(sc_cv.cget("width"))
                        sc_cv.delete("all")
                        img_s = _make_box_img(
                            bw_s, 28, 8,
                            _hex_to_rgba("#E4EDE7" if sel_s else "#FFFFFF"),
                            _hex_to_rgba(GREEN if sel_s else "#DDD8CE"),
                            border_px=1.2 if sel_s else 1.0,
                            master=sc_cv,
                        )
                        sc_cv._ref = img_s
                        sc_cv.create_image(0, 0, image=img_s, anchor="nw")
                        sc_cv.create_text(
                            bw_s / 2.0, 14,
                            text=sc_cv._lbl_txt,
                            font=_get_font(8.6, "bold" if sel_s else "semibold"),
                            fill=GREEN if sel_s else "#334155",
                            anchor="center",
                        )

                def _reload_despesas_list():
                    for ch_w in exp_inner.winfo_children():
                        ch_w.destroy()
                    exp_cards.clear()
                    s_ini, s_fim, s_tag = _active_scope_range()
                    lbl_sub.set_style(text=f"Passo 2 de 3 — Contas do período ({s_tag})")
                    d_rows = get_despesas_para_abater(dt_ini=s_ini, dt_fim=s_fim, filter_period=True)
                    cur_despesas_ref[:] = d_rows
                    real_open = [x for x in d_rows if not x.get("permite_avulso")]
                    if state["selected_exp_key"] is None and d_rows:
                        state["selected_exp_key"] = d_rows[0]["key"]
                        state["selected_exp_item"] = d_rows[0]
                    elif d_rows:
                        match = next((x for x in d_rows if x["key"] == state["selected_exp_key"]), None)
                        if match is None:
                            match = d_rows[0]
                        state["selected_exp_key"] = match["key"]
                        state["selected_exp_item"] = match
                    else:
                        state["selected_exp_key"] = None
                        state["selected_exp_item"] = None

                    if not real_open:
                        emp_msg = tk.Label(
                            exp_inner,
                            text=f"Nenhuma conta em aberto encontrada em {s_tag}.",
                            font=_get_font(9.2, "semibold"),
                            fg="#64748B",
                            bg=BG_MODAL,
                            anchor="w",
                            pady=10,
                        )
                        emp_msg.pack(fill="x", pady=(0, 6))

                    for it_row in d_rows:
                        c_it = tk.Canvas(exp_inner, height=68, bg=BG_MODAL, bd=0, highlightthickness=0, cursor="hand2")
                        c_it.pack(fill="x", pady=(0, 6))
                        exp_cards[it_row["key"]] = c_it
                        c_it.bind("<Configure>", lambda _e, d=it_row: _redraw_exp_card(d))
                        c_it.bind("<Button-1>", lambda _e, d=it_row: _select_exp(d))
                        c_it.bind("<Double-Button-1>", lambda _e, d=it_row: (_select_exp(d), _render_step3_pagamento()))
                        c_it.bind("<MouseWheel>", _mw_exp)
                        _redraw_exp_card(it_row)
                    cv_exp.yview_moveto(0.0)
                    _paint_scope_btns()
                    self._pag_step2_refs = {
                        "despesas_list": cur_despesas_ref,
                        "select_exp": _select_exp,
                        "set_scope": _set_scope,
                        "scope_mode": scope_mode,
                        "active_range": _active_scope_range,
                    }

                def _set_scope(sk: str):
                    scope_mode[0] = sk
                    state["pag_scope"] = sk
                    _reload_despesas_list()

                for sk, stxt in scope_opts:
                    bw_s = max(92, len(stxt) * 7 + 24)
                    b_sc = tk.Canvas(scope_bar, width=bw_s, height=28, bg=BG_MODAL, bd=0, highlightthickness=0, cursor="hand2")
                    b_sc._lbl_txt = stxt
                    b_sc.pack(side="left", padx=(0, 6))
                    b_sc.bind("<Button-1>", lambda _e, k_s=sk: _set_scope(k_s))
                    scope_btns[sk] = b_sc

                _reload_despesas_list()

                btn_left.configure(text="VOLTAR")
                btn_right.configure(text="AVANÇAR")
                btn_left.bind("<Button-1>", lambda _e: _render_step1())
                btn_right.bind("<Button-1>", lambda _e: _render_step3_pagamento())
                _sync_geom()

        def _render_step3_pagamento():
            _close_inner_pop()
            state["step"] = 3
            for ch in body.winfo_children():
                ch.destroy()

            item_sel = state.get("selected_exp_item")
            if item_sel is None:
                _render_step2()
                return

            today_dt = datetime.date.today()
            today_str = today_dt.strftime("%d/%m/%Y")
            err_var = tk.StringVar(value="")
            saldo_ab = float(item_sel.get("saldo_aberto") or 0.0)
            is_avulso = bool(item_sel.get("permite_avulso"))
            pay_mode = ["Total" if saldo_ab > 0 else "Parcial"]

            cur_dim[:] = [540, 424]
            lbl_title.set_style(text="Pagamento despesas")
            lbl_sub.set_style(text="Passo 3 de 3 — Valor total ou parcial da despesa")

            # Card resumo da despesa escolhida
            sum_cv = tk.Canvas(body, height=64, bg=BG_MODAL, bd=0, highlightthickness=0)
            sum_cv.pack(fill="x", pady=(0, 10))
            sum_ref = [None]

            def _redraw_sum(e=None):
                ws = max(340, int(e.width if e else (sum_cv.winfo_width() or 500)))
                sum_cv.delete("all")
                img = _make_box_img(ws, 64, 11, _hex_to_rgba("#E4EDE7"), _hex_to_rgba(GREEN), border_px=1.2, master=sum_cv)
                sum_ref[0] = img
                sum_cv.create_image(0, 0, image=img, anchor="nw")
                sum_cv.create_text(14, 21, text=item_sel["titulo"], font=_get_font(10.0, "bold"), fill="#0F172A", anchor="w")
                sum_cv.create_text(14, 43, text=item_sel["subtitulo"], font=_get_font(8.6), fill="#475569", anchor="w")
                r_txt = "Crédito / avulso" if is_avulso else f"Em aberto: {_format_brl(saldo_ab)}"
                sum_cv.create_text(ws - 14, 32, text=r_txt, font=_get_font(9.8, "bold"), fill=GREEN, anchor="e")

            sum_cv.bind("<Configure>", _redraw_sum)
            _redraw_sum()

            # Botões rápidos: Pagamento Total | Pagamento Parcial
            mode_row = tk.Frame(body, bg=BG_MODAL)
            mode_row.pack(fill="x", pady=(0, 8))
            mode_btns = {}

            def _sync_mode_btns():
                for m_k, b_cv in mode_btns.items():
                    sel_m = (pay_mode[0] == m_k)
                    wm = int(b_cv.cget("width"))
                    hm = 30
                    b_cv.delete("all")
                    img = _make_box_img(
                        wm,
                        hm,
                        8,
                        _hex_to_rgba(BTN_BLUE if sel_m else "#FFFFFF"),
                        None if sel_m else _hex_to_rgba("#DDD8CE"),
                        border_px=1.0,
                        master=b_cv,
                    )
                    b_cv._bg = img
                    b_cv.create_image(0, 0, image=img, anchor="nw")
                    b_cv.create_text(
                        wm // 2,
                        hm // 2,
                        text=f"Pagamento {m_k}",
                        font=_get_font(9.0, "bold"),
                        fill="#FFFFFF" if sel_m else "#334155",
                        anchor="center",
                    )

            def _pick_mode(m_k: str):
                pay_mode[0] = m_k
                _sync_mode_btns()
                if m_k == "Total" and saldo_ab > 0:
                    sv_val.set(f"{saldo_ab:.2f}".replace(".", ","))
                    ent_val.configure(fg="#0F172A")
                elif m_k == "Parcial":
                    ent_val.focus_set()
                    ent_val.select_range(0, "end")
                _update_restante_lbl()

            for idx_m, m_k in enumerate(("Total", "Parcial")):
                b_cv = tk.Canvas(mode_row, width=142, height=30, bg=BG_MODAL, bd=0, highlightthickness=0, cursor="hand2")
                b_cv.pack(side="left", padx=(0, 8 if idx_m == 0 else 0))
                mode_btns[m_k] = b_cv
                b_cv.bind("<Button-1>", lambda _e, mk=m_k: _pick_mode(mk))

            lbl_rest = _CrispText(mode_row, text="", font=_get_font(8.8, "semibold"), fg="#475569", bg=BG_MODAL)
            lbl_rest.pack(side="right", pady=4)

            init_pay = f"{saldo_ab:.2f}".replace(".", ",") if saldo_ab > 0 else ""
            r2 = tk.Frame(body, bg=BG_MODAL)
            r2.pack(fill="x", pady=(0, 8))
            r2.columnconfigure(0, weight=1, uniform="r2p")
            r2.columnconfigure(1, weight=1, uniform="r2p")
            f_val, sv_val, ent_val, get_val, _ = _make_field_box(r2, "Valor a pagar (R$) *", init_pay, placeholder="0,00", stepper=True)
            f_val.grid(row=0, column=0, sticky="ew", padx=(0, 6))
            f_dt, sv_dt, _ = _make_date_box(r2, "Data do pagamento *", today_dt)
            f_dt.grid(row=0, column=1, sticky="ew", padx=(6, 0))

            r3 = tk.Frame(body, bg=BG_MODAL)
            r3.pack(fill="x", pady=(0, 6))
            r3.columnconfigure(0, weight=4, uniform="r3p")
            r3.columnconfigure(1, weight=6, uniform="r3p")
            f_meio, ref_meio, _ = _make_select_box(
                r3,
                "Meio de pagamento",
                ["Pix", "Dinheiro", "Transferência", "Cartão de Débito"],
                init_val="Pix",
            )
            f_meio.grid(row=0, column=0, sticky="ew", padx=(0, 6))
            f_desc, _sv_desc, _, get_desc, _ = _make_field_box(
                r3,
                "Descrição / Observação",
                init_val=f"Abatimento • {item_sel['titulo']}",
            )
            f_desc.grid(row=0, column=1, sticky="ew", padx=(6, 0))

            lbl_err = tk.Label(body, textvariable=err_var, font=_get_font(8.8, "semibold"), fg="#B91C1C", bg=BG_MODAL, anchor="w")
            lbl_err.pack(fill="x")

            def _update_restante_lbl(*_):
                v_p = _parse_money(get_val())
                if is_avulso:
                    lbl_rest.set_style(text="Abatimento em crédito" if v_p <= 0 else f"Abater: {_format_brl(v_p)}", fg=GREEN)
                    return
                if v_p <= 0:
                    lbl_rest.set_style(text=f"Em aberto: {_format_brl(saldo_ab)}", fg="#475569")
                elif v_p >= saldo_ab - 0.009:
                    if pay_mode[0] != "Total":
                        pay_mode[0] = "Total"
                        _sync_mode_btns()
                    lbl_rest.set_style(text="Quitação total", fg=GREEN)
                else:
                    if pay_mode[0] != "Parcial":
                        pay_mode[0] = "Parcial"
                        _sync_mode_btns()
                    rest = max(0.0, round(saldo_ab - v_p, 2))
                    lbl_rest.set_style(text=f"Restará: {_format_brl(rest)}", fg="#B45309")

            sv_val.trace_add("write", _update_restante_lbl)
            _sync_mode_btns()
            _update_restante_lbl()

            self._pag_step3_refs = {
                "sv_val": sv_val,
                "pay_mode": pay_mode,
                "lbl_rest": lbl_rest,
                "pick_mode": _pick_mode,
            }

            def _confirmar_pagamento(_=None):
                val_num = _parse_money(get_val())
                if val_num <= 0.0:
                    err_var.set("Informe um valor maior que zero para pagar.")
                    return
                if not is_avulso and val_num > saldo_ab + 0.01:
                    err_var.set(f"O valor informado excede o saldo em aberto ({_format_brl(saldo_ab)}).")
                    return
                dt_obj = _parse_date_br(sv_dt.get())
                if dt_obj is None:
                    err_var.set("Informe uma data válida para o pagamento.")
                    return
                modo_final = "Parcial" if (is_avulso and pay_mode[0] == "Parcial") or (not is_avulso and val_num < saldo_ab - 0.009) else "Total"
                add_pagamento_despesa(
                    valor=val_num,
                    target_key=item_sel["key"],
                    target_titulo=item_sel["titulo"],
                    categoria_fin=item_sel.get("categoria_fin") or "Fatura do cartão",
                    meio=ref_meio[0],
                    descricao=get_desc() or f"Pagamento {modo_final.lower()} • {item_sel['titulo']}",
                    data_str=dt_obj.strftime("%d/%m/%Y"),
                    pagamento_modo=modo_final,
                )
                _close()
                self.refresh_data()
                if self._app and hasattr(self._app, "show_toast"):
                    self._app.show_toast(f"Pagamento {modo_final.lower()} ({_format_brl(val_num)}) registrado!")

            btn_left.configure(text="VOLTAR")
            btn_right.configure(text="CONFIRMAR")
            btn_left.bind("<Button-1>", lambda _e: _render_step2())
            btn_right.bind("<Button-1>", _confirmar_pagamento)
            _sync_geom()
            dialog.after(30, lambda: ent_val.focus_set() if ent_val.winfo_exists() else None)

        dialog._go_step3 = _render_step3_pagamento

        dialog._go_step2 = _render_step2
        _render_step1()
        _sync_geom()
        scrim.deiconify()
        dialog.deiconify()
        _sync_geom()
        dialog.bind("<Escape>", _close)
        state["bind_cfg"] = top.bind("<Configure>", _sync_geom, add="+")
        dialog.focus_set()

    # ── Exportação e Impressão ───────────────────────────────────────────────

    def print_dre(self):
        d = self._data or {}
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(
                f"Resumo financeiro enviado para impressão! (Resultado: {_format_brl(d.get('resultado_liquido', 0.0))})"
            )

    def export_csv(self):
        rows = self._get_filtered_movs()
        if not rows:
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Nenhuma movimentação visível para exportar.")
            return
        path = filedialog.asksaveasfilename(
            title="Exportar Movimentações Financeiras",
            defaultextension=".csv",
            initialfile="financas_movimentacoes.csv",
            filetypes=[("Planilha CSV", "*.csv")],
        )
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            wr = csv.writer(f, delimiter=";")
            wr.writerow(["Lançamento", "Hora", "Vencimento", "Situação", "Descrição", "Tipo", "Categoria", "Meio", "Valor"])
            for r in rows:
                sinal = "" if r["tipo"] == "Entrada" else "-"
                wr.writerow([
                    r.get("data_lancamento") or r.get("data_curta") or r["data_fmt"],
                    r.get("hora_lancamento") or "",
                    r.get("data_vencimento") or "—",
                    r.get("status_pgto") or "",
                    r["descricao"],
                    r.get("tipo_lancamento") or r["tipo"],
                    r.get("categoria_fin") or "",
                    r["forma"],
                    f"{sinal}{r['valor']:.2f}".replace(".", ","),
                ])
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast("Movimentações financeiras exportadas em CSV com sucesso!")
