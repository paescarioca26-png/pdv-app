import csv
import datetime
import os
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox

from PIL import Image, ImageDraw, ImageFont, ImageTk

from components.ui_primitives import ViewportScroller, scroll_canvas_wheel
from data.gestao_db import get_relatorios_data
from pages.area_admin import (
    _CrispText,
    _FloatingCard,
    _PillButton,
    _ThinScrollbar,
    _create_layered_popover,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _make_search_icon,
    _place_layered_popover,
)


SCREEN_BG = "#F6F4ED"
CARD_BG = "#FFFFFF"
NAVY = "#0B1B33"
DARK_GREEN = "#14532D"
TEXT_MAIN = "#0F172A"
TEXT_MUTED = "#64748B"
TEXT_LABEL = "#475569"
BORDER_SUBTLE = "#E5E7EB"
DIVIDER_ROW = "#EFECE4"
PILL_CAT_BG = "#FAF8F4"
PILL_CAT_BORDER = "#DDD8CE"


def format_brl(val: float) -> str:
    try:
        v = float(val or 0.0)
    except Exception:
        v = 0.0
    neg = v < 0
    v = abs(v)
    txt = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"-R$ {txt}" if neg else f"R$ {txt}"


def preset_period(label: str) -> tuple[datetime.date | None, datetime.date | None]:
    today = datetime.date.today()
    if label == "Hoje":
        return today, today
    if label in ("Últimos 7 dias", "7 dias"):
        return today - datetime.timedelta(days=6), today
    if label in ("Últimos 14 dias", "14 dias"):
        return today - datetime.timedelta(days=13), today
    if label in ("Mês atual", "Este mês"):
        return today.replace(day=1), today
    if label in ("Últimos 30 dias", "30 dias"):
        return today - datetime.timedelta(days=29), today
    return None, None


def _fmt_qty(val: float) -> str:
    try:
        v = float(val or 0.0)
    except Exception:
        v = 0.0
    if abs(v - round(v)) < 1e-6:
        return f"{int(round(v))} un."
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " un."


def _fmt_int(val: int) -> str:
    return f"{int(val):,}".replace(",", ".")


def _fmt_date_br(d: datetime.date | None) -> str:
    if d is None:
        return "—"
    return d.strftime("%d/%m/%Y")


def _parse_date_br(s: str) -> datetime.date | None:
    s = (s or "").strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(s, fmt).date()
        except Exception:
            pass
    return None


def _pil_font(size_px: int, bold: bool = False):
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/seguisb.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, max(8, int(size_px)))
            except Exception:
                pass
    return ImageFont.load_default()


_HCARD_MASTER_CAPS: dict[tuple, tuple[Image.Image, Image.Image, int]] = {}


def _get_hcard_caps(
    master,
    h: int,
    radius: int,
    fill_hex: str,
    border_hex: str,
) -> tuple[ImageTk.PhotoImage, ImageTk.PhotoImage, int]:
    """Retorna tampas esquerda/direita (4x LANCZOS) reutilizáveis sem recriar imagem no resize."""
    h_i = max(12, int(h))
    r_i = max(4, min(int(radius), h_i // 2 - 1))
    cap_w = r_i + 2
    key = (h_i, r_i, fill_hex, border_hex)
    if key not in _HCARD_MASTER_CAPS:
        sc = 4
        full_w = max(cap_w * 2 + 12, 48)
        im = Image.new("RGBA", (full_w * sc, h_i * sc), (255, 255, 255, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle(
            [0, 0, full_w * sc - 1, h_i * sc - 1],
            radius=r_i * sc,
            fill=_hex_to_rgba(fill_hex),
            outline=_hex_to_rgba(border_hex),
            width=int(1.0 * sc),
        )
        out = im.resize((full_w, h_i), Image.Resampling.LANCZOS)
        left_im = out.crop((0, 0, cap_w, h_i))
        right_im = out.crop((full_w - cap_w, 0, full_w, h_i))
        _HCARD_MASTER_CAPS[key] = (left_im, right_im, cap_w)

    left_im, right_im, cap_w = _HCARD_MASTER_CAPS[key]
    top = master.winfo_toplevel() if hasattr(master, "winfo_toplevel") else master
    cache = getattr(top, "_hcard_tk_caps", None)
    if cache is None:
        cache = {}
        top._hcard_tk_caps = cache
    if key not in cache:
        cache[key] = (
            ImageTk.PhotoImage(left_im, master=top),
            ImageTk.PhotoImage(right_im, master=top),
            cap_w,
        )
    return cache[key]


def _update_hcard_bg(
    cv: tk.Canvas,
    w: int,
    h: int,
    radius: int = 10,
    fill_hex: str = "#FFFFFF",
    border_hex: str = "#E5E0D5",
):
    """Desenha/atualiza fundo arredondado 9-slice em <0.05ms (sem PIL nem ImageTk no resize)."""
    w_i = max(28, int(w))
    h_i = max(12, int(h))
    l_ph, r_ph, cap_w = _get_hcard_caps(cv, h_i, radius, fill_hex, border_hex)
    ids = getattr(cv, "_bg9_ids", None)
    mid_x0 = cap_w
    mid_x1 = max(cap_w + 1, w_i - cap_w)
    if ids is None:
        id_l = cv.create_image(0, 0, image=l_ph, anchor="nw", tags=("hcard_bg",))
        id_r = cv.create_image(w_i - cap_w, 0, image=r_ph, anchor="nw", tags=("hcard_bg",))
        id_fill = cv.create_rectangle(mid_x0, 1, mid_x1, h_i - 1, fill=fill_hex, outline="", tags=("hcard_bg",))
        id_top = cv.create_line(mid_x0, 0, mid_x1, 0, fill=border_hex, width=1, tags=("hcard_bg",))
        id_bot = cv.create_line(mid_x0, h_i - 1, mid_x1, h_i - 1, fill=border_hex, width=1, tags=("hcard_bg",))
        cv._bg9_ids = (id_l, id_r, id_fill, id_top, id_bot, cap_w)
        cv._bg9_refs = (l_ph, r_ph)
        cv.tag_lower("hcard_bg")
    else:
        id_l, id_r, id_fill, id_top, id_bot, cap_w = ids
        cv.coords(id_l, 0, 0)
        cv.coords(id_r, w_i - cap_w, 0)
        cv.coords(id_fill, mid_x0, 1, mid_x1, h_i - 1)
        cv.coords(id_top, mid_x0, 0, mid_x1, 0)
        cv.coords(id_bot, mid_x0, h_i - 1, mid_x1, h_i - 1)


def _make_cat_badge_img(
    text: str,
    fill_hex: str = PILL_CAT_BG,
    border_hex: str = PILL_CAT_BORDER,
    text_hex: str = "#475569",
    master=None,
) -> tuple[ImageTk.PhotoImage, int, int]:
    """Cria badge arredondado 4x LANCZOS para a coluna CATEGORIA sem serrilhado."""
    scale = 4
    f_pil = _pil_font(12 * scale, bold=False)
    tmp = Image.new("RGBA", (8, 8))
    td = ImageDraw.Draw(tmp)
    bb = td.textbbox((0, 0), text, font=f_pil)
    tw = bb[2] - bb[0]
    th = bb[3] - bb[1]
    w = max(54, int(round(tw / scale)) + 24)
    h = 26
    W, H = w * scale, h * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = (H - 2 * scale) // 2
    d.rounded_rectangle(
        [scale, scale, W - scale - 1, H - scale - 1],
        radius=r,
        fill=_hex_to_rgba(fill_hex),
        outline=_hex_to_rgba(border_hex),
        width=scale,
    )
    tx = (W - tw) // 2 - bb[0]
    ty = (H - th) // 2 - bb[1] - scale // 2
    d.text((tx, ty), text, font=f_pil, fill=_hex_to_rgba(text_hex))
    out = im.resize((w, h), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(out, master=master), w, h


class _SalesLineChart(tk.Canvas):
    """Gráfico de linhas duplo de alta nitidez (Valor R$ + Quantidade un.) com tooltip ao passar o mouse."""

    def __init__(self, parent, bg: str = CARD_BG, height: int = 232):
        super().__init__(parent, bg=bg, height=height, bd=0, highlightthickness=0)
        self._series: list[dict] = []
        self._pts_xy: list[tuple[float, float, float]] = []  # (x, y_val, y_qty)
        self._plot_rect = (62, 16, 62, 34)  # pad_l, pad_t, pad_r, pad_b
        self._last_size = (0, 0)
        self._hover_idx: int | None = None
        self._chart_photo = None
        self._tooltip_photos: dict[int, ImageTk.PhotoImage] = {}
        self._badge_cache_key = None
        self._render_after_id = None

        self.bind("<Configure>", self._on_configure)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)

    def set_data(self, series: list[dict]):
        self._series = list(series or [])
        self._hover_idx = None
        self._tooltip_photos.clear()
        self._hq_after_id = getattr(self, "_hq_after_id", None)
        w_cur = int(self.winfo_width() or 0)
        if w_cur >= 80:
            self._schedule_render(immediate=True, fast=False)
        else:
            # Aguarda o primeiro <Configure> com largura real para renderizar uma única vez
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
        hq_id = getattr(self, "_hq_after_id", None)
        if hq_id is not None:
            try:
                self.after_cancel(hq_id)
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
        w = max(120, int(self.winfo_width() or self._last_size[0] or 760))
        h = max(120, int(self.winfo_height() or self._last_size[1] or 232))
        self.delete("all")
        self._pts_xy = []
        if not fast:
            self._tooltip_photos.clear()

        if not self._series:
            self.create_text(
                w // 2,
                h // 2,
                text="Nenhuma venda registrada no período selecionado.",
                font=_get_font(10.5),
                fill=TEXT_MUTED,
            )
            return

        if fast:
            pad_l, pad_t, pad_r, pad_b = 68, 18, 32, 34
            x0, x1 = pad_l, max(pad_l + 40, w - pad_r)
            y0, y1 = pad_t, max(pad_t + 40, h - pad_b)
            plot_w = x1 - x0
            plot_h = y1 - y0
            max_val = max((float(p.get("valor") or 0.0) for p in self._series), default=0.0)
            max_qty = max((float(p.get("qtd") or 0.0) for p in self._series), default=0.0)
            y_top_val = max(100.0, max_val * 1.15) if max_val > 0 else 100.0
            y_top_qty = max(10.0, max_qty * 1.15) if max_qty > 0 else 10.0
            f_ax = _get_font(8.8)

            steps = 4
            for i in range(steps + 1):
                frac = i / steps
                yy = int(round(y1 - frac * plot_h))
                self.create_line(x0, yy, x1, yy, fill="#E5E7EB", width=1, dash=(5, 4))
                tick_v = int(round(y_top_val * frac))
                self.create_text(x0 - 10, yy, text=f"R$ {tick_v:,}".replace(",", "."), font=f_ax, fill=TEXT_MUTED, anchor="e")

            n = len(self._series)
            pts_val_1x = []
            pts_qty_1x = []
            for idx, pt in enumerate(self._series):
                px = (x0 + plot_w * 0.5) if n == 1 else (x0 + (idx / (n - 1)) * plot_w)
                v = float(pt.get("valor") or 0.0)
                q = float(pt.get("qtd") or 0.0)
                py_v = y1 - (min(max(v, 0.0), y_top_val) / y_top_val) * plot_h
                py_q = y1 - (min(max(q, 0.0), y_top_qty) / y_top_qty) * plot_h
                if abs(py_q - py_v) < 5 and max_qty > 0:
                    py_q = min(y1 - 2, py_v + 5)
                pts_val_1x.append((px, py_v))
                pts_qty_1x.append((px, py_q))
                self._pts_xy.append((px, py_v, py_q))

            max_labels = max(2, int(plot_w // 64))
            step_lbl = max(1, (n + max_labels - 1) // max_labels)
            for idx, pt in enumerate(self._series):
                if idx % step_lbl != 0 and idx != n - 1:
                    continue
                self.create_text(pts_val_1x[idx][0], y1 + 14, text=str(pt.get("label") or ""), font=f_ax, fill=TEXT_MUTED, anchor="center")

            if len(pts_qty_1x) >= 2:
                self.create_line([c for p in pts_qty_1x for c in p], fill=DARK_GREEN, width=2)
            if len(pts_val_1x) >= 2:
                self.create_line([c for p in pts_val_1x for c in p], fill=NAVY, width=2.2)
            for px, py in pts_qty_1x:
                self.create_oval(px - 4, py - 4, px + 4, py + 4, fill="#FFFFFF", outline=DARK_GREEN, width=2)
            for px, py in pts_val_1x:
                self.create_oval(px - 4.5, py - 4.5, px + 4.5, py + 4.5, fill=NAVY, outline="#FFFFFF", width=1.5)
            return

        scale = 2
        W, H = w * scale, h * scale
        im = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(im)

        pad_l, pad_t, pad_r, pad_b = 68 * scale, 18 * scale, 32 * scale, 34 * scale
        x0 = pad_l
        x1 = max(x0 + 40 * scale, W - pad_r)
        y0 = pad_t
        y1 = max(y0 + 40 * scale, H - pad_b)
        plot_w = x1 - x0
        plot_h = y1 - y0

        max_val = max((float(p.get("valor") or 0.0) for p in self._series), default=0.0)
        max_qty = max((float(p.get("qtd") or 0.0) for p in self._series), default=0.0)

        # Escala Y arredondada para Valor (5 marcas: 0, 25%, 50%, 75%, 100%)
        y_top_val = max(100.0, max_val * 1.15) if max_val > 0 else 100.0
        y_top_qty = max(10.0, max_qty * 1.15) if max_qty > 0 else 10.0

        f_axis = _pil_font(10.5 * scale, bold=False)
        steps = 4
        grid_color = (229, 231, 235)
        axis_text_color = (100, 116, 139)

        for i in range(steps + 1):
            frac = i / steps
            yy = int(round(y1 - frac * plot_h))
            # Linha tracejada horizontal
            dash_len = 5 * scale
            gap_len = 4 * scale
            cx = x0
            while cx < x1:
                seg_end = min(x1, cx + dash_len)
                d.line([(cx, yy), (seg_end, yy)], fill=grid_color, width=scale)
                cx += dash_len + gap_len

            tick_v = int(round(y_top_val * frac))
            lbl = f"R$ {tick_v:,}".replace(",", ".")
            bb = d.textbbox((0, 0), lbl, font=f_axis)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            d.text((x0 - 10 * scale - tw - bb[0], yy - th // 2 - bb[1]), lbl, font=f_axis, fill=axis_text_color)

        n = len(self._series)
        pts_val_s = []
        pts_qty_s = []
        self._pts_xy = []
        for idx, pt in enumerate(self._series):
            px_s = (x0 + plot_w * 0.5) if n == 1 else (x0 + (idx / (n - 1)) * plot_w)
            v = float(pt.get("valor") or 0.0)
            q = float(pt.get("qtd") or 0.0)
            py_val_s = y1 - (min(max(v, 0.0), y_top_val) / y_top_val) * plot_h
            # Pequeno deslocamento visual quando quantidades são 100% proporcionais ao valor evita colisão exata
            py_qty_s = y1 - (min(max(q, 0.0), y_top_qty) / y_top_qty) * plot_h
            if abs(py_qty_s - py_val_s) < 5 * scale and max_qty > 0:
                py_qty_s = min(y1 - 2 * scale, py_val_s + 5 * scale)
            pts_val_s.append((px_s, py_val_s))
            pts_qty_s.append((px_s, py_qty_s))
            self._pts_xy.append((px_s / scale, py_val_s / scale, py_qty_s / scale))

        # Rótulos X-axis (evita sobreposição se houver muitos dias)
        max_labels = max(2, int((plot_w / scale) // 64))
        step_lbl = max(1, (n + max_labels - 1) // max_labels)
        for idx, pt in enumerate(self._series):
            if idx % step_lbl != 0 and idx != n - 1:
                continue
            lbl = str(pt.get("label") or "")
            px_s = pts_val_s[idx][0]
            bb = d.textbbox((0, 0), lbl, font=f_axis)
            tw = bb[2] - bb[0]
            d.text((px_s - tw // 2 - bb[0], y1 + 10 * scale - bb[1]), lbl, font=f_axis, fill=axis_text_color)

        c_navy = _hex_to_rgba(NAVY)[:3]
        c_green = _hex_to_rgba(DARK_GREEN)[:3]
        c_white = (255, 255, 255)

        if len(pts_qty_s) >= 2:
            d.line(pts_qty_s, fill=c_green, width=int(2.2 * scale), joint="curve")
        if len(pts_val_s) >= 2:
            d.line(pts_val_s, fill=c_navy, width=int(2.4 * scale), joint="curve")

        # Pontos Quantidade (anel verde escuro + centro branco)
        r_q_outer = 4.6 * scale
        r_q_inner = 2.6 * scale
        for px_s, py_s in pts_qty_s:
            d.ellipse([px_s - r_q_outer, py_s - r_q_outer, px_s + r_q_outer, py_s + r_q_outer], fill=c_green)
            d.ellipse([px_s - r_q_inner, py_s - r_q_inner, px_s + r_q_inner, py_s + r_q_inner], fill=c_white)

        # Pontos Valor (anel branco + centro azul marinho)
        r_v_ring = 5.6 * scale
        r_v_dot = 4.0 * scale
        for px_s, py_s in pts_val_s:
            d.ellipse([px_s - r_v_ring, py_s - r_v_ring, px_s + r_v_ring, py_s + r_v_ring], fill=c_white)
            d.ellipse([px_s - r_v_dot, py_s - r_v_dot, px_s + r_v_dot, py_s + r_v_dot], fill=c_navy)

        if scale == 1:
            out = im
        else:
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
        max_snap = 44.0 if len(self._pts_xy) <= 12 else 28.0
        for idx, (px, _, _) in enumerate(self._pts_xy):
            dx = abs(mx - px)
            if dx < best_dx:
                best_dx = dx
                best_idx = idx
        h = float(self.winfo_height() or 232)
        if best_idx is not None and best_dx <= max_snap and 6.0 <= my <= h - 18.0:
            if self._hover_idx != best_idx:
                self._hover_idx = best_idx
                self._draw_hover_overlay(best_idx)
        else:
            if self._hover_idx is not None:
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
        d_txt = str(pt.get("label") or pt.get("data_fmt") or "")
        v_prefix = "Valor: "
        v_val = format_brl(pt.get("valor") or 0.0)
        q_prefix = "Quantidade: "
        q_val = _fmt_qty(pt.get("qtd") or 0.0)

        scale = 3
        f_title = _pil_font(13.5 * scale, bold=True)
        f_reg = _pil_font(12.8 * scale, bold=False)
        f_bold = _pil_font(12.8 * scale, bold=True)

        tmp = Image.new("RGBA", (8, 8))
        td = ImageDraw.Draw(tmp)
        w1 = td.textbbox((0, 0), d_txt, font=f_title)[2]
        w_vp = td.textbbox((0, 0), v_prefix, font=f_reg)[2]
        w_vv = td.textbbox((0, 0), v_val, font=f_bold)[2]
        w_qp = td.textbbox((0, 0), q_prefix, font=f_reg)[2]
        w_qv = td.textbbox((0, 0), q_val, font=f_bold)[2]

        content_w = max(w1, w_vp + w_vv, w_qp + w_qv)
        box_w = max(164, int(round(content_w / scale)) + 30)
        box_h = 88
        W, H = box_w * scale, box_h * scale
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle(
            [0, 0, W - 1, H - 1],
            radius=10 * scale,
            fill=(15, 29, 48, 250),
        )
        pad_x = 14 * scale
        c_white = (255, 255, 255, 255)
        c_soft = (226, 232, 240, 255)

        d.text((pad_x, 10 * scale), d_txt, font=f_title, fill=c_white)
        d.text((pad_x, 34 * scale), v_prefix, font=f_reg, fill=c_soft)
        d.text((pad_x + w_vp + 2 * scale, 34 * scale), v_val, font=f_bold, fill=c_white)
        d.text((pad_x, 56 * scale), q_prefix, font=f_reg, fill=c_soft)
        d.text((pad_x + w_qp + 2 * scale, 56 * scale), q_val, font=f_bold, fill=c_white)

        out = im.resize((box_w, box_h), Image.Resampling.LANCZOS)
        ph = ImageTk.PhotoImage(out, master=self)
        self._tooltip_photos[idx] = ph
        return ph, box_w, box_h

    def _draw_hover_overlay(self, idx: int):
        self.delete("hover_ov")
        if idx < 0 or idx >= len(self._pts_xy):
            return
        px, py_v, py_q = self._pts_xy[idx]
        w = max(200, int(self.winfo_width() or 760))
        h = max(140, int(self.winfo_height() or 232))

        ph, bw, bh = self._get_tooltip_photo(idx)
        tx = px + 10 if px + 10 + bw <= w - 8 else max(8, px - 10 - bw)
        ty = min(h - bh - 12, max(8, py_v + 4))
        self.create_image(int(tx), int(ty), image=ph, anchor="nw", tags=("hover_ov",))


class _ExpensesBarChart(tk.Canvas):
    """Gráfico de barras horizontal para Despesas por categoria (Insumo, Limpeza, Outros)."""

    _CAT_COLORS = {
        "Insumo": "#0B1B33",
        "Limpeza": "#1F4E3D",
        "Outros": "#9A5B13",
    }

    def __init__(self, parent, bg: str = CARD_BG, height: int = 196):
        super().__init__(parent, bg=bg, height=height, bd=0, highlightthickness=0)
        self._items: list[dict] = []
        self._last_size = (0, 0)
        self._photo = None
        self._render_after_id = None
        self._hq_after_id = None
        self.bind("<Configure>", self._on_configure)

    def set_data(self, items: list[dict]):
        self._items = list(items or [])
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
            self._render(fast=fast)
            if fast:
                self._hq_after_id = self.after(180, self._upgrade_hq)
        else:
            self._render_after_id = self.after(12, lambda: self._render(fast=False))

    def _upgrade_hq(self):
        self._hq_after_id = None
        try:
            if getattr(self.winfo_toplevel(), "_in_native_resize", False):
                self._hq_after_id = self.after(180, self._upgrade_hq)
                return
        except Exception:
            pass
        self._render(fast=False)

    def _render(self, fast: bool = False):
        self._render_after_id = None
        if not fast:
            self._hq_after_id = None
        w = max(120, int(self.winfo_width() or self._last_size[0] or 760))
        h = max(120, int(self.winfo_height() or self._last_size[1] or 196))
        self.delete("all")

        items = self._items or [
            {"categoria": "Insumo", "valor": 0.0},
            {"categoria": "Limpeza", "valor": 0.0},
            {"categoria": "Outros", "valor": 0.0},
        ]

        if fast:
            pad_l, pad_t, pad_r, pad_b = 86, 12, 134, 30
            x0, x1 = pad_l, max(pad_l + 80, w - pad_r)
            y0, y1 = pad_t, max(pad_t + 60, h - pad_b)
            plot_w, plot_h = x1 - x0, y1 - y0
            total_all = sum(max(0.0, float(it.get("valor") or 0.0)) for it in items)
            max_val = max((float(it.get("valor") or 0.0) for it in items), default=0.0)
            x_top = max(100.0, max_val * 1.12) if max_val > 0 else 100.0
            f_ax = _get_font(8.5)
            f_lbl = _get_font(9.2, "bold")
            f_val = _get_font(9.0, "bold")

            steps = 4
            for i in range(steps + 1):
                frac = i / steps
                xx = int(round(x0 + frac * plot_w))
                self.create_line(xx, y0, xx, y1, fill="#E5E7EB", width=1, dash=(5, 4))
                self.create_text(xx, y1 + 12, text=f"R$ {int(round(x_top * frac)):,}".replace(",", "."), font=f_ax, fill=TEXT_MUTED, anchor="center")

            n = len(items)
            slot_h = plot_h / max(1, n)
            bar_h = int(min(32, max(18, slot_h * 0.62)))
            for idx, it in enumerate(items):
                cat = str(it.get("categoria") or "Outros")
                val = max(0.0, float(it.get("valor") or 0.0))
                col = self._CAT_COLORS.get(cat, "#9A5B13")
                cy = int(round(y0 + (idx + 0.5) * slot_h))
                by0, by1 = cy - bar_h // 2, cy + bar_h // 2
                self.create_text(x0 - 14, cy, text=cat, font=f_lbl, fill=TEXT_MAIN, anchor="e")
                self.create_rectangle(x0, by0, x1, by1, fill="#F7F5EE", outline="")
                bw = int(round((val / x_top) * plot_w)) if x_top > 0 else 0
                bw = max(14, bw) if val > 0 else 5
                bx1 = min(x1, x0 + bw)
                self.create_rectangle(x0, by0, bx1, by1, fill=col, outline="")
                lbl_v = format_brl(val)
                if val > 0 and total_all > 0:
                    lbl_v += f" ({(val / total_all * 100.0):.1f}%)".replace(".", ",")
                self.create_text(bx1 + 10, cy, text=lbl_v, font=f_val, fill=TEXT_MAIN if val > 0 else TEXT_MUTED, anchor="w")
            return

        scale = 2
        W, H = w * scale, h * scale
        im = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(im)

        pad_l, pad_t, pad_r, pad_b = 86 * scale, 12 * scale, 134 * scale, 30 * scale
        x0 = pad_l
        x1 = max(x0 + 80 * scale, W - pad_r)
        y0 = pad_t
        y1 = max(y0 + 60 * scale, H - pad_b)
        plot_w = x1 - x0
        plot_h = y1 - y0

        total_all = sum(max(0.0, float(it.get("valor") or 0.0)) for it in items)
        max_val = max((float(it.get("valor") or 0.0) for it in items), default=0.0)
        x_top = max(100.0, max_val * 1.12) if max_val > 0 else 100.0

        f_axis = _pil_font(10.0 * scale, bold=False)
        f_val = _pil_font(10.5 * scale, bold=True)
        f_pct = _pil_font(9.8 * scale, bold=False)
        f_lbl = _pil_font(10.8 * scale, bold=True)
        grid_color = (229, 231, 235)
        axis_color = (100, 116, 139)
        text_dark = (15, 23, 42)
        track_bg = (247, 245, 238)

        steps = 4
        for i in range(steps + 1):
            frac = i / steps
            xx = int(round(x0 + frac * plot_w))
            dash_len = 5 * scale
            gap_len = 4 * scale
            cy_g = y0
            while cy_g < y1:
                seg_end = min(y1, cy_g + dash_len)
                d.line([(xx, cy_g), (xx, seg_end)], fill=grid_color, width=scale)
                cy_g += dash_len + gap_len

            tick_v = int(round(x_top * frac))
            lbl = f"R$ {tick_v:,}".replace(",", ".")
            bb = d.textbbox((0, 0), lbl, font=f_axis)
            tw = bb[2] - bb[0]
            d.text((xx - tw // 2 - bb[0], y1 + 8 * scale - bb[1]), lbl, font=f_axis, fill=axis_color)

        n = len(items)
        slot_h = plot_h / max(1, n)
        bar_h = int(min(32 * scale, max(18 * scale, slot_h * 0.62)))
        bar_rad = min(9 * scale, bar_h // 2)

        for idx, it in enumerate(items):
            cat = str(it.get("categoria") or "Outros")
            val = max(0.0, float(it.get("valor") or 0.0))
            col = _hex_to_rgba(self._CAT_COLORS.get(cat, "#9A5B13"))[:3]

            cy = int(round(y0 + (idx + 0.5) * slot_h))
            by0 = cy - bar_h // 2
            by1 = by0 + bar_h

            # Rótulo da categoria à esquerda
            bb_l = d.textbbox((0, 0), cat, font=f_lbl)
            tlw, tlh = bb_l[2] - bb_l[0], bb_l[3] - bb_l[1]
            d.text((x0 - 14 * scale - tlw - bb_l[0], cy - tlh // 2 - bb_l[1]), cat, font=f_lbl, fill=text_dark)

            # Trilha horizontal sutil
            d.rounded_rectangle([x0, by0, x1, by1], radius=bar_rad, fill=track_bg)

            # Barra preenchida proporcional ao valor
            bar_w = int(round((val / x_top) * plot_w)) if x_top > 0 else 0
            if val > 0:
                bar_w = max(14 * scale, bar_w)
            else:
                bar_w = 5 * scale
            bx1 = min(x1, x0 + bar_w)
            r_use = min(bar_rad, bar_w // 2)
            d.rounded_rectangle([x0, by0, bx1, by1], radius=r_use, fill=col)

            # Valor + percentual à direita da barra (ou após o filete quando 0)
            v_txt = format_brl(val)
            bb_v = d.textbbox((0, 0), v_txt, font=f_val)
            tvw, tvh = bb_v[2] - bb_v[0], bb_v[3] - bb_v[1]
            vx = bx1 + 10 * scale
            d.text(
                (vx - bb_v[0], cy - tvh // 2 - bb_v[1]),
                v_txt,
                font=f_val,
                fill=text_dark if val > 0 else axis_color,
            )
            if val > 0 and total_all > 0:
                pct_txt = f"({(val / total_all * 100.0):.1f}%)".replace(".", ",")
                bb_p = d.textbbox((0, 0), pct_txt, font=f_pct)
                tph = bb_p[3] - bb_p[1]
                d.text(
                    (vx + tvw + 6 * scale - bb_p[0], cy - tph // 2 - bb_p[1]),
                    pct_txt,
                    font=f_pct,
                    fill=axis_color,
                )

        out = im if scale == 1 else im.resize((w, h), Image.Resampling.LANCZOS)
        self._photo = ImageTk.PhotoImage(out, master=self)
        self.create_image(0, 0, image=self._photo, anchor="nw")


class _ClientsPieCanvas(tk.Canvas):
    """Gráfico de pizza anti-aliased para distribuição de clientes (Recorrentes, Novos, Avulsos)."""

    _CAT_COLORS = {
        "Recorrentes": "#0B1B33",
        "Novos": "#1F4E3D",
        "Avulsos": "#9A5B13",
    }

    def __init__(self, parent, bg: str = CARD_BG, size: int = 188):
        super().__init__(parent, width=size, height=size, bg=bg, bd=0, highlightthickness=0)
        self._size = size
        self._photo = None
        self._slices: list[tuple[float, float, dict]] = []  # (start_rel_deg, end_rel_deg, item)
        self._total_compras = 0
        self._hover_idx: int | None = None
        self._tip_photos: dict[int, tuple[ImageTk.PhotoImage, int, int]] = {}
        self._tip_win: tk.Toplevel | None = None
        self._tip_cv: tk.Canvas | None = None
        self._tip_clip_dim = None
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Unmap>", self._on_leave)
        self.bind("<Destroy>", self._on_destroy)
        self.set_data([])

    def set_data(self, items: list[dict]):
        self._hide_tip()
        self._hover_idx = None
        self._tip_photos.clear()
        self._slices = []
        self.delete("all")
        s = self._size
        scale = 2
        S = s * scale
        im = Image.new("RGBA", (S, S), _hex_to_rgba(CARD_BG))
        d = ImageDraw.Draw(im)

        pad = 6 * scale
        bbox = [pad, pad, S - pad, S - pad]
        cx = S / 2.0
        cy = S / 2.0
        rad = (S - 2 * pad) / 2.0

        active = [
            it for it in (items or [])
            if int(it.get("compras") or 0) > 0
        ]
        total = sum(int(it.get("compras") or 0) for it in active)
        self._total_compras = total

        if total <= 0:
            d.ellipse(bbox, fill=(229, 231, 235, 255))
        elif len(active) == 1:
            cat = str(active[0].get("categoria") or "Avulsos")
            col = _hex_to_rgba(self._CAT_COLORS.get(cat, "#9A5B13"))
            d.ellipse(bbox, fill=col)
            self._slices.append((0.0, 360.0, active[0]))
        else:
            import math
            ang = -90.0
            rel_ang = 0.0
            splits = []
            for it in active:
                cat = str(it.get("categoria") or "Avulsos")
                val = int(it.get("compras") or 0)
                sweep = (val / total) * 360.0
                col = _hex_to_rgba(self._CAT_COLORS.get(cat, "#9A5B13"))
                d.pieslice(bbox, start=ang, end=ang + sweep, fill=col)
                self._slices.append((rel_ang, rel_ang + sweep, it))
                splits.append(ang)
                ang += sweep
                rel_ang += sweep
            for sp in splits:
                r_rad = math.radians(sp)
                ex = cx + (rad + 2 * scale) * math.cos(r_rad)
                ey = cy + (rad + 2 * scale) * math.sin(r_rad)
                d.line([(cx, cy), (ex, ey)], fill=(255, 255, 255, 255), width=int(2.2 * scale))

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
        cat = str(it.get("categoria") or "Avulsos")
        cmp_n = int(it.get("compras") or 0)
        tot_v = float(it.get("total") or 0.0)
        pct_f = (cmp_n / self._total_compras * 100.0) if self._total_compras > 0 else 0.0

        cmp_prefix = "Compras: "
        cmp_val = f"{cmp_n} ({pct_f:.1f}%)".replace(".", ",")
        tot_prefix = "Total gasto: "
        tot_val = format_brl(tot_v)

        scale = 3
        f_title = _pil_font(13.2 * scale, bold=True)
        f_reg = _pil_font(12.2 * scale, bold=False)
        f_bold = _pil_font(12.2 * scale, bold=True)

        tmp = Image.new("RGBA", (8, 8))
        td = ImageDraw.Draw(tmp)
        w1 = td.textbbox((0, 0), cat, font=f_title)[2]
        w_cp = td.textbbox((0, 0), cmp_prefix, font=f_reg)[2]
        w_cv = td.textbbox((0, 0), cmp_val, font=f_bold)[2]
        w_tp = td.textbbox((0, 0), tot_prefix, font=f_reg)[2]
        w_tv = td.textbbox((0, 0), tot_val, font=f_bold)[2]

        content_w = max(w1, w_cp + w_cv, w_tp + w_tv)
        box_w = max(172, int(round(content_w / scale)) + 30)
        box_h = 88
        W, H = box_w * scale, box_h * scale
        im = Image.new("RGBA", (W, H), _hex_to_rgba("#0F1D30"))
        d = ImageDraw.Draw(im)
        pad_x = 14 * scale
        c_white = (255, 255, 255, 255)
        c_soft = (226, 232, 240, 255)
        d.text((pad_x, 10 * scale), cat, font=f_title, fill=c_white)
        d.text((pad_x, 34 * scale), cmp_prefix, font=f_reg, fill=c_soft)
        d.text((pad_x + w_cp + 2 * scale, 34 * scale), cmp_val, font=f_bold, fill=c_white)
        d.text((pad_x, 56 * scale), tot_prefix, font=f_reg, fill=c_soft)
        d.text((pad_x + w_tp + 2 * scale, 56 * scale), tot_val, font=f_bold, fill=c_white)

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
        else:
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
            tw.deiconify()
            _set_win32_owner(tw, owner)
            _clip_popup_rounded(tw, bw, bh, radius=10)
            self._tip_clip_dim = (bw, bh)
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
        if self._tip_win is not None:
            try:
                if self._tip_win.winfo_exists():
                    self._tip_win.withdraw()
            except Exception:
                pass

    def _on_motion(self, event):
        idx = self._hit_slice(float(event.x), float(event.y))
        if idx is None:
            self.configure(cursor="")
            if self._hover_idx is not None:
                self._hover_idx = None
                self._hide_tip()
            return
        self.configure(cursor="hand2")
        self._hover_idx = idx
        self._show_tip(idx, float(event.x), float(event.y))

    def _on_leave(self, _event=None):
        self.configure(cursor="")
        if self._hover_idx is not None:
            self._hover_idx = None
        self._hide_tip()

    def _on_destroy(self, _event=None):
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except Exception:
                pass
            self._tip_win = None


class _SegmentedPeriodBar(tk.Canvas):
    """Seletor segmentado arredondado (Últimos 7 dias | Últimos 14 dias | Mês atual | Personalizar)."""

    ITEMS = ("Últimos 7 dias", "Últimos 14 dias", "Mês atual", "Personalizar")

    def __init__(self, parent, on_select=None, active: str = "Últimos 7 dias", screen_bg: str = "#FFFFFF"):
        self._widths = (114, 120, 94, 102)
        self._pad_outer = 4
        self._h = 40
        total_w = sum(self._widths) + self._pad_outer * 2
        super().__init__(parent, width=total_w, height=self._h, bg=screen_bg, bd=0, highlightthickness=0, cursor="hand2")
        self._total_w = total_w
        self._screen_bg = screen_bg
        self._on_select = on_select
        self._active = active
        self._hover_idx: int | None = None
        self._rects: list[tuple[int, int, int, int]] = []
        cx = self._pad_outer
        for bw in self._widths:
            self._rects.append((cx, 4, cx + bw, self._h - 4))
            cx += bw
        self._img_cache: dict[tuple, ImageTk.PhotoImage] = {}
        self._render()

        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def set_active(self, active: str):
        mapped = "Personalizar" if active == "Personalizado" else ("Mês atual" if active == "Este mês" else active)
        if mapped != self._active:
            self._active = mapped
            self._render()

    def _hit_index(self, x: int) -> int | None:
        for i, (x1, _y1, x2, _y2) in enumerate(self._rects):
            if x1 <= x <= x2:
                return i
        return None

    def _on_motion(self, event):
        idx = self._hit_index(int(event.x))
        if idx != self._hover_idx:
            self._hover_idx = idx
            self._render()

    def _on_leave(self, _event=None):
        if self._hover_idx is not None:
            self._hover_idx = None
            self._render()

    def _on_click(self, event):
        idx = self._hit_index(int(event.x))
        if idx is not None and self._on_select:
            self._on_select(self.ITEMS[idx])

    def _render(self):
        key = (self._active, self._hover_idx)
        if key not in self._img_cache:
            scale = 4
            W, H = self._total_w * scale, self._h * scale
            im = Image.new("RGBA", (W, H), _hex_to_rgba(self._screen_bg))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle(
                [scale // 2, scale // 2, W - scale, H - scale],
                radius=11 * scale,
                fill=_hex_to_rgba("#FFFFFF"),
                outline=_hex_to_rgba("#E2DDD2"),
                width=scale,
            )
            f_sb = _pil_font(12 * scale, bold=True)
            f_reg = _pil_font(12 * scale, bold=False)
            for idx, (label, (x1, y1, x2, y2)) in enumerate(zip(self.ITEMS, self._rects)):
                is_act = label == self._active
                is_hov = idx == self._hover_idx and not is_act
                if is_act:
                    d.rounded_rectangle(
                        [x1 * scale, y1 * scale, x2 * scale, y2 * scale],
                        radius=8 * scale,
                        fill=_hex_to_rgba(NAVY),
                    )
                elif is_hov:
                    d.rounded_rectangle(
                        [x1 * scale, y1 * scale, x2 * scale, y2 * scale],
                        radius=8 * scale,
                        fill=_hex_to_rgba("#F4F2EC"),
                    )
                font_p = f_sb if is_act else f_sb
                col = (255, 255, 255, 255) if is_act else _hex_to_rgba(TEXT_MAIN)
                bb = d.textbbox((0, 0), label, font=font_p)
                tw, th = bb[2] - bb[0], bb[3] - bb[1]
                tx = ((x1 + x2) * scale - tw) // 2 - bb[0]
                ty = ((y1 + y2) * scale - th) // 2 - bb[1] - scale // 2
                d.text((tx, ty), label, font=font_p, fill=col)

            out = im.resize((self._total_w, self._h), Image.Resampling.LANCZOS)
            if len(self._img_cache) > 24:
                self._img_cache.clear()
            self._img_cache[key] = ImageTk.PhotoImage(out, master=self)

        self.delete("all")
        self.create_image(0, 0, image=self._img_cache[key], anchor="nw")


class RelatoriosGestaoView(tk.Frame):
    """Tela Gestão > Relatórios no estilo do layout consolidado com gráfico de linhas e produtos vendidos."""

    _PAGE_SIZE = 15

    def __init__(self, parent, admin_page=None, app=None):
        super().__init__(parent, bg=SCREEN_BG)
        self.admin_page = admin_page
        self.app = app

        d_start, d_end = preset_period("Últimos 7 dias")
        self._preset_label = "Últimos 7 dias"
        self._date_start: datetime.date | None = d_start
        self._date_end: datetime.date | None = d_end

        self._selected_category = "Todas as categorias"
        self._search_text = ""
        self._page = 1

        self._comp_selected_category = "Todas as categorias"
        self._comp_search_text = ""

        self._cli_selected_category = "Todas as categorias"
        self._cli_search_text = ""

        self._data: dict = {}
        self._filtered_products: list[dict] = []
        self._filtered_compras: list[dict] = []
        self._filtered_clientes: list[dict] = []

        self._period_pop = None
        self._cat_pop = None
        self._comp_cat_pop = None
        self._cli_cat_pop = None
        self._cal_pop = None
        self._seg_bar = None
        self._photo_refs: list = []
        self._badge_cache: dict[str, tuple[ImageTk.PhotoImage, int, int]] = {}
        self._row_frames: list[tk.Frame] = []
        self._last_scroll_w = 0
        self._last_data_sig = None

        self._build_ui()
        self.refresh_data()

    # =========================================================================
    # CONSTRUÇÃO DO LAYOUT
    # =========================================================================
    def _build_ui(self):
        # Área rolável principal (o título "Relatório da empresa" e os dias ficam no cabeçalho superior)
        scroll_wrap = tk.Frame(self, bg=SCREEN_BG)
        scroll_wrap.pack(fill="both", expand=True)

        self._cv = ViewportScroller(scroll_wrap, bg=SCREEN_BG)
        self._vbar = _ThinScrollbar(scroll_wrap, command=self._cv.yview, bg=SCREEN_BG, width=10)
        self._cv.configure(yscrollcommand=self._on_yscroll)
        self._cv.pack(side="left", fill="both", expand=True)
        self._vbar.pack(side="right", fill="y", padx=(0, 4))

        self._inner = self._cv.body
        self._bind_wheel_recursive(self._cv)
        self._bind_wheel_recursive(self._inner)
        self._mw_bind_id = None
        self._cv.bind("<Map>", lambda _e: self._attach_global_wheel(), add="+")
        self._cv.bind("<Unmap>", lambda _e: self._detach_global_wheel(), add="+")
        self._cv.bind("<Destroy>", lambda _e: self._detach_global_wheel(), add="+")

        # ---- ROW 1: 4 KPI Cards ----
        kpi_row = tk.Frame(self._inner, bg=SCREEN_BG)
        kpi_row.pack(fill="x", padx=18, pady=(12, 4))
        for c in range(4):
            kpi_row.grid_columnconfigure(c, weight=1, uniform="kpi_gestao")

        self._kpi_val_labels: list[_CrispText] = []
        kpi_defs = [
            ("FATURAMENTO DO PERÍODO", "R$ 0,00", "Vendas confirmadas"),
            ("UNIDADES VENDIDAS", "0 un.", "Total de itens entregues"),
            ("PEDIDOS REALIZADOS", "0", "Atendimentos no período"),
            ("TICKET MÉDIO", "R$ 0,00", "Média por pedido"),
        ]
        for idx, (title, init_val, sub) in enumerate(kpi_defs):
            card = _FloatingCard(
                kpi_row,
                pad_x=6,
                pad_top=4,
                pad_bot=8,
                radius=14,
                alpha=18,
                screen_bg=SCREEN_BG,
            )
            card.configure(height=124)
            card.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 4, 0 if idx == 3 else 4))

            body = card.body
            body.configure(bg=CARD_BG)
            wrap = tk.Frame(body, bg=CARD_BG)
            wrap.pack(fill="both", expand=True, padx=16, pady=(11, 11))

            _CrispText(
                wrap,
                text=title,
                font=_get_font(9.0, "bold"),
                fg=TEXT_LABEL,
                bg=CARD_BG,
            ).pack(anchor="w")

            lbl_val = _CrispText(
                wrap,
                text=init_val,
                font=_get_font(18.0, "bold"),
                fg=TEXT_MAIN,
                bg=CARD_BG,
            )
            lbl_val.pack(anchor="w", pady=(3, 2))
            self._kpi_val_labels.append(lbl_val)

            _CrispText(
                wrap,
                text=sub,
                font=_get_font(9.2),
                fg=TEXT_MUTED,
                bg=CARD_BG,
            ).pack(anchor="w")

        # ---- ROW 2: Gráfico de linhas (Evolução de vendas) ----
        self._chart_card = _FloatingCard(
            self._inner,
            pad_x=6,
            pad_top=4,
            pad_bot=8,
            radius=14,
            alpha=18,
            screen_bg=SCREEN_BG,
        )
        self._chart_card.configure(height=322)
        self._chart_card.pack(fill="x", padx=18, pady=(2, 6))

        ch_body = self._chart_card.body
        ch_body.configure(bg=CARD_BG)
        ch_head = tk.Frame(ch_body, bg=CARD_BG)
        ch_head.pack(fill="x", padx=18, pady=(14, 6))

        ch_titles = tk.Frame(ch_head, bg=CARD_BG)
        ch_titles.pack(side="left", fill="x", expand=True)
        _CrispText(
            ch_titles,
            text="Evolução de vendas (Gráfico de linhas)",
            font=_get_font(12.0, "bold"),
            fg=TEXT_MAIN,
            bg=CARD_BG,
        ).pack(anchor="w")
        _CrispText(
            ch_titles,
            text="Passe o mouse sobre os pontos para ver o valor e a quantidade vendidos em cada dia.",
            font=_get_font(9.5),
            fg=TEXT_MUTED,
            bg=CARD_BG,
        ).pack(anchor="w", pady=(2, 0))

        # Legenda direita: — Valor (R$)  — Quantidade (un.)
        leg = tk.Frame(ch_head, bg=CARD_BG)
        leg.pack(side="right", anchor="ne", pady=(4, 0))

        for color_hex, label_txt in ((NAVY, "Valor (R$)"), (DARK_GREEN, "Quantidade (un.)")):
            item = tk.Frame(leg, bg=CARD_BG)
            item.pack(side="left", padx=(14, 0))
            swatch = tk.Canvas(item, width=14, height=10, bg=CARD_BG, bd=0, highlightthickness=0)
            swatch.pack(side="left", padx=(0, 5), pady=2)
            swatch.create_line(1, 5, 13, 5, fill=color_hex, width=2.4)
            _CrispText(item, text=label_txt, font=_get_font(9.5, "semibold"), fg=TEXT_LABEL, bg=CARD_BG).pack(side="left")

        self._line_chart = _SalesLineChart(ch_body, bg=CARD_BG, height=224)
        self._line_chart.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        self._bind_wheel_recursive(self._line_chart)

        # ---- ROW 3: Card Produtos vendidos ----
        self._prod_card = _FloatingCard(
            self._inner,
            pad_x=6,
            pad_top=4,
            pad_bot=10,
            radius=14,
            alpha=18,
            screen_bg=SCREEN_BG,
        )
        self._prod_card.configure(height=420)
        self._prod_card.pack(fill="x", padx=18, pady=(2, 18))

        pb = self._prod_card.body
        pb.configure(bg=CARD_BG)

        # Header do card Produtos vendidos
        ph = tk.Frame(pb, bg=CARD_BG)
        ph.pack(fill="x", padx=18, pady=(14, 10))

        ph_left = tk.Frame(ph, bg=CARD_BG)
        ph_left.pack(side="left", fill="x", expand=True)
        _CrispText(
            ph_left,
            text="Produtos vendidos",
            font=_get_font(12.0, "bold"),
            fg=TEXT_MAIN,
            bg=CARD_BG,
        ).pack(anchor="w")
        _CrispText(
            ph_left,
            text="Quantidade vendida e valores consolidados por item.",
            font=_get_font(9.5),
            fg=TEXT_MUTED,
            bg=CARD_BG,
        ).pack(anchor="w", pady=(2, 0))

        ph_right = tk.Frame(ph, bg=CARD_BG)
        ph_right.pack(side="right", anchor="e")

        # Campo Buscar produto...
        sw, sh = 236, 38
        self._search_wrap = tk.Canvas(ph_right, width=sw, height=sh, bg=CARD_BG, bd=0, highlightthickness=0)
        self._search_wrap.pack(side="left", padx=(0, 10))
        s_bg = _make_box_img(
            sw,
            sh,
            radius=10,
            fill_rgba=_hex_to_rgba("#FAF9F5"),
            border_rgba=_hex_to_rgba("#DDD8CE"),
            border_px=1.1,
            master=self,
        )
        self._photo_refs.append(s_bg)
        self._search_wrap.create_image(0, 0, image=s_bg, anchor="nw")
        s_ico = _make_search_icon((15, 15), color=_hex_to_rgba(TEXT_MUTED), master=self)
        self._photo_refs.append(s_ico)
        self._search_wrap.create_image(12, sh // 2, image=s_ico, anchor="w")

        self._search_var = tk.StringVar()
        self._search_entry = tk.Entry(
            self._search_wrap,
            textvariable=self._search_var,
            font=_get_font(10.0),
            fg=TEXT_MUTED,
            bg="#FAF9F5",
            bd=0,
            highlightthickness=0,
            insertbackground=NAVY,
        )
        self._search_entry.insert(0, "Buscar produto...")
        self._search_has_ph = True
        self._search_wrap.create_window(34, sh // 2, window=self._search_entry, anchor="w", width=sw - 46, height=24)

        self._search_entry.bind("<FocusIn>", self._on_search_focus_in)
        self._search_entry.bind("<FocusOut>", self._on_search_focus_out)
        self._search_entry.bind("<KeyRelease>", self._on_search_change)

        # Botão Dropdown Categoria ("Todas as categorias v")
        cw, ch = 204, 38
        self._cat_btn = tk.Canvas(ph_right, width=cw, height=ch, bg=CARD_BG, bd=0, highlightthickness=0, cursor="hand2")
        self._cat_btn.pack(side="left")
        self._cat_btn_w = cw
        self._cat_btn_h = ch
        self._cat_btn_hover = False
        self._draw_cat_btn()
        self._cat_btn.bind("<Enter>", lambda _e: self._set_cat_hover(True))
        self._cat_btn.bind("<Leave>", lambda _e: self._set_cat_hover(False))
        self._cat_btn.bind("<Button-1>", lambda _e: self._toggle_cat_popover())

        # Tabela única em Canvas (cabeçalho + linhas + total consolidado = zero child HWNDs por linha)
        self._prod_tbl_cv = tk.Canvas(pb, bg=CARD_BG, bd=0, highlightthickness=0, height=130)
        self._prod_tbl_cv.pack(fill="x", padx=18, pady=(2, 0))
        self._prod_tbl_cv.bind("<Configure>", self._on_prod_tbl_configure)
        self._prod_tbl_cv.bind("<MouseWheel>", self._on_mouse_wheel, add="+")
        self._prod_page_rows: list[dict] = []
        self._prod_tbl_last_w = 0
        self._prod_tbl_layout = (0, 0, 0)

        # Paginação discreta (aparece apenas quando excede _PAGE_SIZE)
        self._pag_bar = tk.Frame(pb, bg=CARD_BG, height=36)
        self._lbl_pag = _CrispText(self._pag_bar, text="", font=_get_font(9.0), fg=TEXT_MUTED, bg=CARD_BG)
        self._lbl_pag.pack(side="left")

        self._btn_prev_pag = _PillButton(
            self._pag_bar,
            text="Anterior",
            font=_get_font(9.0, "semibold"),
            fg="#334155",
            bg_hex="#FFFFFF",
            hover_hex="#F8FAFC",
            parent_bg=CARD_BG,
            border_hex="#CBD5E1",
            radius=8,
            height=28,
            padx=12,
            min_width=84,
            command=lambda: self._go_page(self._page - 1),
        )
        self._btn_next_pag = _PillButton(
            self._pag_bar,
            text="Próximo",
            font=_get_font(9.0, "semibold"),
            fg="#334155",
            bg_hex="#FFFFFF",
            hover_hex="#F8FAFC",
            parent_bg=CARD_BG,
            border_hex="#CBD5E1",
            radius=8,
            height=28,
            padx=12,
            min_width=84,
            command=lambda: self._go_page(self._page + 1),
        )
        self._btn_next_pag.pack(side="right", pady=4)
        self._btn_prev_pag.pack(side="right", padx=(0, 6), pady=4)

        self._bind_wheel_recursive(self._prod_card)

        # ---- ROW 4: Despesas por categoria (Gráfico de barras) ----
        self._exp_card = _FloatingCard(
            self._inner,
            pad_x=6,
            pad_top=4,
            pad_bot=8,
            radius=14,
            alpha=18,
            screen_bg=SCREEN_BG,
        )
        self._exp_card.configure(height=292)
        self._exp_card.pack(fill="x", padx=18, pady=(0, 6))

        eb = self._exp_card.body
        eb.configure(bg=CARD_BG)
        eh = tk.Frame(eb, bg=CARD_BG)
        eh.pack(fill="x", padx=18, pady=(14, 6))

        eh_titles = tk.Frame(eh, bg=CARD_BG)
        eh_titles.pack(side="left", fill="x", expand=True)
        _CrispText(
            eh_titles,
            text="Despesas por categoria (Gráfico de barras)",
            font=_get_font(12.0, "bold"),
            fg=TEXT_MAIN,
            bg=CARD_BG,
        ).pack(anchor="w")
        _CrispText(
            eh_titles,
            text="Comparação direta do total gasto em Insumo, Limpeza e Outros no período.",
            font=_get_font(9.5),
            fg=TEXT_MUTED,
            bg=CARD_BG,
        ).pack(anchor="w", pady=(2, 0))

        exp_leg = tk.Frame(eh, bg=CARD_BG)
        exp_leg.pack(side="right", anchor="ne", pady=(4, 0))
        for color_hex, label_txt in ((NAVY, "Insumo"), ("#1F4E3D", "Limpeza"), ("#9A5B13", "Outros")):
            item = tk.Frame(exp_leg, bg=CARD_BG)
            item.pack(side="left", padx=(14, 0))
            sw_c = tk.Canvas(item, width=14, height=10, bg=CARD_BG, bd=0, highlightthickness=0)
            sw_c.pack(side="left", padx=(0, 5), pady=2)
            sw_c.create_line(1, 5, 13, 5, fill=color_hex, width=2.4)
            _CrispText(item, text=label_txt, font=_get_font(9.5, "semibold"), fg=TEXT_LABEL, bg=CARD_BG).pack(side="left")

        self._exp_chart = _ExpensesBarChart(eb, bg=CARD_BG, height=196)
        self._exp_chart.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        self._bind_wheel_recursive(self._exp_card)

        # ---- ROW 5: Principais produtos comprados ----
        self._comp_card = _FloatingCard(
            self._inner,
            pad_x=6,
            pad_top=4,
            pad_bot=10,
            radius=14,
            alpha=18,
            screen_bg=SCREEN_BG,
        )
        self._comp_card.configure(height=280)
        self._comp_card.pack(fill="x", padx=18, pady=(0, 20))

        cb = self._comp_card.body
        cb.configure(bg=CARD_BG)

        ch_bar = tk.Frame(cb, bg=CARD_BG)
        ch_bar.pack(fill="x", padx=18, pady=(14, 12))

        ch_left = tk.Frame(ch_bar, bg=CARD_BG)
        ch_left.pack(side="left", fill="x", expand=True)
        _CrispText(
            ch_left,
            text="Principais produtos comprados",
            font=_get_font(12.0, "bold"),
            fg=TEXT_MAIN,
            bg=CARD_BG,
        ).pack(anchor="w")
        self._lbl_compras_sub = _CrispText(
            ch_left,
            text="Total gasto em todas as categorias: R$ 0,00.",
            font=_get_font(9.5),
            fg=TEXT_MUTED,
            bg=CARD_BG,
        )
        self._lbl_compras_sub.pack(anchor="w", pady=(2, 0))

        ch_right = tk.Frame(ch_bar, bg=CARD_BG)
        ch_right.pack(side="right", anchor="e")

        csw, csh = 236, 38
        self._comp_search_wrap = tk.Canvas(ch_right, width=csw, height=csh, bg=CARD_BG, bd=0, highlightthickness=0)
        self._comp_search_wrap.pack(side="left", padx=(0, 10))
        cs_bg = _make_box_img(
            csw,
            csh,
            radius=10,
            fill_rgba=_hex_to_rgba("#FAF9F5"),
            border_rgba=_hex_to_rgba("#DDD8CE"),
            border_px=1.1,
            master=self,
        )
        self._photo_refs.append(cs_bg)
        self._comp_search_wrap.create_image(0, 0, image=cs_bg, anchor="nw")
        self._comp_search_wrap.create_image(12, csh // 2, image=s_ico, anchor="w")

        self._comp_search_var = tk.StringVar()
        self._comp_search_entry = tk.Entry(
            self._comp_search_wrap,
            textvariable=self._comp_search_var,
            font=_get_font(10.0),
            fg=TEXT_MUTED,
            bg="#FAF9F5",
            bd=0,
            highlightthickness=0,
            insertbackground=NAVY,
        )
        self._comp_search_entry.insert(0, "Buscar produto comprado...")
        self._comp_search_has_ph = True
        self._comp_search_wrap.create_window(34, csh // 2, window=self._comp_search_entry, anchor="w", width=csw - 46, height=24)

        self._comp_search_entry.bind("<FocusIn>", self._on_comp_search_focus_in)
        self._comp_search_entry.bind("<FocusOut>", self._on_comp_search_focus_out)
        self._comp_search_entry.bind("<KeyRelease>", self._on_comp_search_change)

        self._comp_cat_btn = tk.Canvas(ch_right, width=cw, height=ch, bg=CARD_BG, bd=0, highlightthickness=0, cursor="hand2")
        self._comp_cat_btn.pack(side="left")
        self._comp_cat_btn_hover = False
        self._draw_comp_cat_btn()
        self._comp_cat_btn.bind("<Enter>", lambda _e: self._set_comp_cat_hover(True))
        self._comp_cat_btn.bind("<Leave>", lambda _e: self._set_comp_cat_hover(False))
        self._comp_cat_btn.bind("<Button-1>", lambda _e: self._toggle_comp_cat_popover())

        self._comp_grid_box = tk.Frame(cb, bg=CARD_BG)
        self._comp_grid_box.pack(fill="x", padx=18, pady=(0, 10))

        self._comp_tot_cv = tk.Canvas(cb, height=46, bg=CARD_BG, bd=0, highlightthickness=0)
        self._comp_tot_cv.pack(fill="x", padx=18, pady=(2, 16))
        self._comp_tot_cv.bind("<Configure>", lambda _e: self._draw_compras_total_bar())
        self._comp_tot_qty_txt = "0 un."
        self._comp_tot_val_txt = "R$ 0,00"
        self._comp_tot_bg_cache = {}

        self._bind_wheel_recursive(self._comp_card)

        # ---- ROW 6: Clientes por categoria (Gráfico de pizza) ----
        self._cli_pie_card = _FloatingCard(
            self._inner,
            pad_x=6,
            pad_top=4,
            pad_bot=8,
            radius=14,
            alpha=18,
            screen_bg=SCREEN_BG,
        )
        self._cli_pie_card.configure(height=332)
        self._cli_pie_card.pack(fill="x", padx=18, pady=(0, 6))

        cpb = self._cli_pie_card.body
        cpb.configure(bg=CARD_BG)
        cph = tk.Frame(cpb, bg=CARD_BG)
        cph.pack(fill="x", padx=18, pady=(14, 8))

        cph_titles = tk.Frame(cph, bg=CARD_BG)
        cph_titles.pack(side="left", fill="x", expand=True)
        _CrispText(
            cph_titles,
            text="Clientes por categoria (Gráfico de pizza)",
            font=_get_font(12.0, "bold"),
            fg=TEXT_MAIN,
            bg=CARD_BG,
        ).pack(anchor="w")
        _CrispText(
            cph_titles,
            text="Distribuição percentual e volume de clientes entre Recorrentes, Novos e Avulsos.",
            font=_get_font(9.5),
            fg=TEXT_MUTED,
            bg=CARD_BG,
        ).pack(anchor="w", pady=(2, 0))

        cli_leg = tk.Frame(cph, bg=CARD_BG)
        cli_leg.pack(side="right", anchor="ne", pady=(4, 0))
        for color_hex, label_txt in ((NAVY, "Recorrentes"), ("#1F4E3D", "Novos"), ("#9A5B13", "Avulsos")):
            item = tk.Frame(cli_leg, bg=CARD_BG)
            item.pack(side="left", padx=(14, 0))
            sw_p = tk.Canvas(item, width=14, height=10, bg=CARD_BG, bd=0, highlightthickness=0)
            sw_p.pack(side="left", padx=(0, 5), pady=2)
            sw_p.create_line(1, 5, 13, 5, fill=color_hex, width=2.4)
            _CrispText(item, text=label_txt, font=_get_font(9.5, "semibold"), fg=TEXT_LABEL, bg=CARD_BG).pack(side="left")

        pie_row = tk.Frame(cpb, bg=CARD_BG)
        pie_row.pack(fill="both", expand=True, padx=18, pady=(0, 12))

        self._cli_pie_cv = _ClientsPieCanvas(pie_row, bg=CARD_BG, size=188)
        self._cli_pie_cv.pack(side="left", padx=(10, 26), pady=8)

        self._cli_summary_cards_wrap = tk.Frame(pie_row, bg=CARD_BG)
        self._cli_summary_cards_wrap.pack(side="left", fill="x", expand=True, pady=2)
        self._cli_summary_canvases: list[tk.Canvas] = []
        for col_i in range(3):
            scv = tk.Canvas(self._cli_summary_cards_wrap, height=66, bg=CARD_BG, bd=0, highlightthickness=0)
            scv.pack(fill="x", pady=(0, 8 if col_i < 2 else 0))
            scv._box_cache = {}
            self._cli_summary_canvases.append(scv)

        self._bind_wheel_recursive(self._cli_pie_card)

        # ---- ROW 7: Clientes por categoria (Lista detalhada) ----
        self._cli_list_card = _FloatingCard(
            self._inner,
            pad_x=6,
            pad_top=4,
            pad_bot=10,
            radius=14,
            alpha=18,
            screen_bg=SCREEN_BG,
        )
        self._cli_list_card.configure(height=280)
        self._cli_list_card.pack(fill="x", padx=18, pady=(0, 22))

        clb = self._cli_list_card.body
        clb.configure(bg=CARD_BG)

        clh = tk.Frame(clb, bg=CARD_BG)
        clh.pack(fill="x", padx=18, pady=(14, 12))

        clh_left = tk.Frame(clh, bg=CARD_BG)
        clh_left.pack(side="left", fill="x", expand=True)
        _CrispText(
            clh_left,
            text="Clientes por categoria",
            font=_get_font(12.0, "bold"),
            fg=TEXT_MAIN,
            bg=CARD_BG,
        ).pack(anchor="w")
        self._lbl_clientes_sub = _CrispText(
            clh_left,
            text="Total gasto em todas as categorias: R$ 0,00.",
            font=_get_font(9.5),
            fg=TEXT_MUTED,
            bg=CARD_BG,
        )
        self._lbl_clientes_sub.pack(anchor="w", pady=(2, 0))

        clh_right = tk.Frame(clh, bg=CARD_BG)
        clh_right.pack(side="right", anchor="e")

        self._cli_search_wrap = tk.Canvas(clh_right, width=csw, height=csh, bg=CARD_BG, bd=0, highlightthickness=0)
        self._cli_search_wrap.pack(side="left", padx=(0, 10))
        cli_s_bg = _make_box_img(
            csw,
            csh,
            radius=10,
            fill_rgba=_hex_to_rgba("#FAF9F5"),
            border_rgba=_hex_to_rgba("#DDD8CE"),
            border_px=1.1,
            master=self,
        )
        self._photo_refs.append(cli_s_bg)
        self._cli_search_wrap.create_image(0, 0, image=cli_s_bg, anchor="nw")
        self._cli_search_wrap.create_image(12, csh // 2, image=s_ico, anchor="w")

        self._cli_search_var = tk.StringVar()
        self._cli_search_entry = tk.Entry(
            self._cli_search_wrap,
            textvariable=self._cli_search_var,
            font=_get_font(10.0),
            fg=TEXT_MUTED,
            bg="#FAF9F5",
            bd=0,
            highlightthickness=0,
            insertbackground=NAVY,
        )
        self._cli_search_entry.insert(0, "Buscar cliente...")
        self._cli_search_has_ph = True
        self._cli_search_wrap.create_window(34, csh // 2, window=self._cli_search_entry, anchor="w", width=csw - 46, height=24)

        self._cli_search_entry.bind("<FocusIn>", self._on_cli_search_focus_in)
        self._cli_search_entry.bind("<FocusOut>", self._on_cli_search_focus_out)
        self._cli_search_entry.bind("<KeyRelease>", self._on_cli_search_change)

        self._cli_cat_btn = tk.Canvas(clh_right, width=cw, height=ch, bg=CARD_BG, bd=0, highlightthickness=0, cursor="hand2")
        self._cli_cat_btn.pack(side="left")
        self._cli_cat_btn_hover = False
        self._draw_cli_cat_btn()
        self._cli_cat_btn.bind("<Enter>", lambda _e: self._set_cli_cat_hover(True))
        self._cli_cat_btn.bind("<Leave>", lambda _e: self._set_cli_cat_hover(False))
        self._cli_cat_btn.bind("<Button-1>", lambda _e: self._toggle_cli_cat_popover())

        self._cli_rows_box = tk.Frame(clb, bg=CARD_BG)
        self._cli_rows_box.pack(fill="x", padx=18, pady=(0, 8))

        self._cli_tot_cv = tk.Canvas(clb, height=46, bg=CARD_BG, bd=0, highlightthickness=0)
        self._cli_tot_cv.pack(fill="x", padx=18, pady=(2, 16))
        self._cli_tot_cv.bind("<Configure>", lambda _e: self._draw_clientes_total_bar())
        self._cli_tot_left_txt = "Total na seleção (0 clientes)"
        self._cli_tot_mid_txt = "0 compras"
        self._cli_tot_val_txt = "R$ 0,00"
        self._cli_tot_bg_cache = {}

        self._bind_wheel_recursive(self._cli_list_card)

    def _configure_table_cols(self, frame: tk.Frame):
        frame.grid_columnconfigure(0, weight=30, uniform="rel_tbl")
        frame.grid_columnconfigure(1, weight=18, uniform="rel_tbl")
        frame.grid_columnconfigure(2, weight=13, uniform="rel_tbl")
        frame.grid_columnconfigure(3, weight=13, uniform="rel_tbl")
        frame.grid_columnconfigure(4, weight=13, uniform="rel_tbl")
        frame.grid_columnconfigure(5, weight=13, uniform="rel_tbl")

    # =========================================================================
    # BOTÃO CATEGORIA + POPOVER CAMADA TRANSPARENTE
    # =========================================================================
    def _set_cat_hover(self, hovered: bool):
        if self._cat_btn_hover != hovered:
            self._cat_btn_hover = hovered
            self._draw_cat_btn()

    def _draw_cat_dropdown_btn(self, cv: tk.Canvas, w: int, h: int, text_val: str, hovered: bool):
        cv.delete("all")
        fill = "#F8FAFC" if hovered else "#FFFFFF"
        border = "#94A3B8" if hovered else "#CBD5E1"
        img = _make_box_img(
            w,
            h,
            radius=10,
            fill_rgba=_hex_to_rgba(fill),
            border_rgba=_hex_to_rgba(border),
            border_px=1.2,
            master=cv,
        )
        cv._bg_img = img
        cv.create_image(0, 0, image=img, anchor="nw")
        lbl = text_val
        if len(lbl) > 22:
            lbl = lbl[:20] + "…"
        cv.create_text(14, h // 2, text=lbl, font=_get_font(9.8, "semibold"), fill=TEXT_MAIN, anchor="w")
        cx, cy = w - 18, h // 2
        cv.create_line(cx - 4, cy - 2, cx, cy + 2, cx + 4, cy - 2, fill="#334155", width=1.6, capstyle="round", joinstyle="round")

    def _draw_cat_btn(self):
        self._draw_cat_dropdown_btn(self._cat_btn, self._cat_btn_w, self._cat_btn_h, self._selected_category, self._cat_btn_hover)

    def _set_comp_cat_hover(self, hovered: bool):
        if self._comp_cat_btn_hover != hovered:
            self._comp_cat_btn_hover = hovered
            self._draw_comp_cat_btn()

    def _draw_comp_cat_btn(self):
        self._draw_cat_dropdown_btn(self._comp_cat_btn, self._cat_btn_w, self._cat_btn_h, self._comp_selected_category, self._comp_cat_btn_hover)

    def _set_cli_cat_hover(self, hovered: bool):
        if self._cli_cat_btn_hover != hovered:
            self._cli_cat_btn_hover = hovered
            self._draw_cli_cat_btn()

    def _draw_cli_cat_btn(self):
        self._draw_cat_dropdown_btn(self._cli_cat_btn, self._cat_btn_w, self._cat_btn_h, self._cli_selected_category, self._cli_cat_btn_hover)

    def _open_category_popover(self, pop_attr: str, close_fn, anchor_btn: tk.Canvas, cats_list: list[str], selected_val: str, on_pick_cb):
        existing = getattr(self, pop_attr, None)
        if existing is not None:
            close_fn()
            return

        owner = self.winfo_toplevel()
        cats = ["Todas as categorias"] + list(cats_list or [])
        row_h = 34
        pop_w = 216
        max_vis = min(8, len(cats))
        pop_h = max_vis * row_h + 14

        pop, cv_wrap, bg_id, sh_mgr = _create_layered_popover(
            owner,
            pop_w,
            pop_h,
            radius=12,
            border_hex="#CBD5E1",
            border_px=1.2,
        )
        setattr(self, pop_attr, pop)

        body = tk.Frame(cv_wrap, bg="#FFFFFF")
        cv_wrap.create_window(1, 7, window=body, anchor="nw", width=pop_w - 2, height=pop_h - 14)

        inner = body
        if len(cats) > max_vis:
            sc = tk.Canvas(body, bg="#FFFFFF", bd=0, highlightthickness=0)
            sc.pack(fill="both", expand=True)
            inner = tk.Frame(sc, bg="#FFFFFF")
            sc.create_window((0, 0), window=inner, anchor="nw", width=pop_w - 4)
            inner.bind("<Configure>", lambda _e, s=sc: s.configure(scrollregion=s.bbox("all")))
            sc.bind("<MouseWheel>", lambda e, s=sc: scroll_canvas_wheel(s, e, step_scale=0.42, sync_idle=False))

        pill_w = pop_w - 14
        pill_h = row_h - 4
        sel_pill_img = _make_box_img(
            pill_w,
            pill_h,
            radius=8,
            fill_rgba=_hex_to_rgba("#EAEFF8"),
            border_rgba=_hex_to_rgba("#BFDBFE"),
            border_px=1.0,
            master=pop,
        )
        hov_pill_img = _make_box_img(
            pill_w,
            pill_h,
            radius=8,
            fill_rgba=_hex_to_rgba("#F4F7FC"),
            master=pop,
        )
        pop._cat_pill_refs = (sel_pill_img, hov_pill_img)

        for c_name in cats:
            is_sel = c_name == selected_val
            fg_row = "#1976D2" if is_sel else "#334155"
            rw = tk.Canvas(inner, width=pill_w, height=row_h, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
            rw.pack(fill="x", padx=6, pady=0)
            if is_sel:
                rw.create_image(pill_w // 2, row_h // 2, image=sel_pill_img, anchor="center", tags=("pill_bg",))
            else:
                hov_id = rw.create_image(pill_w // 2, row_h // 2, image=hov_pill_img, anchor="center", state="hidden", tags=("pill_bg",))
            txt_id = rw.create_text(
                11,
                row_h // 2,
                text=c_name,
                font=_get_font(9.8, "semibold" if is_sel else "normal"),
                fill=fg_row,
                anchor="w",
            )
            if is_sel:
                cx0, cy0 = pill_w - 15, row_h // 2
                rw.create_line(cx0 - 4, cy0, cx0 - 1, cy0 + 3, cx0 + 5, cy0 - 3, fill="#1976D2", width=1.8, capstyle="round", joinstyle="round")

            if not is_sel:
                rw.bind("<Enter>", lambda _e, c=rw, hid=hov_id, tid=txt_id: (c.itemconfigure(hid, state="normal"), c.itemconfigure(tid, fill="#1976D2")))
                rw.bind("<Leave>", lambda _e, c=rw, hid=hov_id, tid=txt_id: (c.itemconfigure(hid, state="hidden"), c.itemconfigure(tid, fill="#334155")))
            rw.bind("<Button-1>", lambda _e, cn=c_name: on_pick_cb(cn))

        pop.bind("<Escape>", lambda _e: self.close_active_popups())

        self.update_idletasks()
        bx = anchor_btn.winfo_rootx() + self._cat_btn_w - pop_w
        by = anchor_btn.winfo_rooty() + self._cat_btn_h + 6
        _place_layered_popover(pop, cv_wrap, bg_id, sh_mgr, bx, by, pop_w, pop_h, radius=12)

        def _on_cat_outside(ev):
            p = getattr(self, pop_attr, None)
            if p is None or not p.winfo_exists():
                return
            try:
                cx1, cy1 = p.winfo_rootx(), p.winfo_rooty()
                cx2, cy2 = cx1 + p.winfo_width(), cy1 + p.winfo_height()
                if cx1 <= ev.x_root <= cx2 and cy1 <= ev.y_root <= cy2:
                    return
            except Exception:
                pass
            close_fn()

        def _attach_cat_click():
            p = getattr(self, pop_attr, None)
            if p is not None and p.winfo_exists():
                try:
                    setattr(self, f"{pop_attr}_owner", owner)
                    setattr(self, f"{pop_attr}_bid", owner.bind("<Button-1>", _on_cat_outside, add="+"))
                except Exception:
                    pass

        pop.after_idle(_attach_cat_click)

    def _toggle_cat_popover(self):
        def _pick(cat_name: str):
            self._selected_category = cat_name
            self._page = 1
            self._draw_cat_btn()
            self.close_active_popups()
            self._render_products_table()

        self._open_category_popover(
            "_cat_pop",
            self._close_cat_pop,
            self._cat_btn,
            list(self._data.get("categorias_disponiveis") or []),
            self._selected_category,
            _pick,
        )

    def _toggle_comp_cat_popover(self):
        def _pick_comp(cat_name: str):
            self._comp_selected_category = cat_name
            self._draw_comp_cat_btn()
            self.close_active_popups()
            self._render_compras_cards()

        self._open_category_popover(
            "_comp_cat_pop",
            self._close_comp_cat_pop,
            self._comp_cat_btn,
            list(self._data.get("compras_categorias_disponiveis") or ["Insumo", "Limpeza", "Outros"]),
            self._comp_selected_category,
            _pick_comp,
        )

    def _toggle_cli_cat_popover(self):
        def _pick_cli(cat_name: str):
            self._cli_selected_category = cat_name
            self._draw_cli_cat_btn()
            self.close_active_popups()
            self._render_clientes_list()

        self._open_category_popover(
            "_cli_cat_pop",
            self._close_cli_cat_pop,
            self._cli_cat_btn,
            ["Recorrentes", "Novos", "Avulsos"],
            self._cli_selected_category,
            _pick_cli,
        )

    # =========================================================================
    # ROLAGEM E REDIMENSIONAMENTO
    # =========================================================================
    def _on_yscroll(self, lo, hi):
        try:
            self._vbar.set(lo, hi)
        except Exception:
            pass

    def _on_scroll_resize(self, event):
        w = max(200, int(event.width))
        if w != self._last_scroll_w:
            self._last_scroll_w = w
            if hasattr(self._cv, "itemconfigure") and hasattr(self, "_win_id"):
                self._cv.itemconfigure(self._win_id, width=w)

    def _on_inner_configure(self, event=None):
        if event is not None and event.widget is not self._inner:
            return
        if hasattr(self._cv, "refresh_scrollregion"):
            self._cv.refresh_scrollregion()
            return
        job = getattr(self, "_inner_cfg_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        def _flush():
            self._inner_cfg_job = None
            try:
                self._cv.configure(scrollregion=self._cv.bbox("all"))
            except Exception:
                pass
        if event is None:
            _flush()
        else:
            self._inner_cfg_job = self.after(60, _flush)

    def _attach_global_wheel(self):
        if getattr(self, "_mw_bind_id", None) is not None:
            return
        try:
            self._mw_bind_id = self.winfo_toplevel().bind("<MouseWheel>", self._on_global_wheel, add="+")
        except Exception:
            self._mw_bind_id = None

    def _detach_global_wheel(self):
        bid = getattr(self, "_mw_bind_id", None)
        if bid is not None:
            try:
                self.winfo_toplevel().unbind("<MouseWheel>", bid)
            except Exception:
                pass
            self._mw_bind_id = None

    def _on_global_wheel(self, event):
        try:
            if not self._cv.winfo_exists() or not self._cv.winfo_ismapped():
                return
            for p_attr in ("_period_pop", "_cat_pop", "_comp_cat_pop", "_cli_cat_pop", "_cal_pop"):
                p = getattr(self, p_attr, None)
                if p is not None and p.winfo_exists():
                    return
            rx, ry = self._cv.winfo_rootx(), self._cv.winfo_rooty()
            rw, rh = self._cv.winfo_width(), self._cv.winfo_height()
            if rx <= event.x_root <= rx + rw and ry <= event.y_root <= ry + rh:
                top_at = self.winfo_containing(event.x_root, event.y_root)
                if top_at is not None and top_at.winfo_toplevel() is not self.winfo_toplevel():
                    return
                if scroll_canvas_wheel(self._cv, event, step_scale=0.48, sync_idle=False):
                    return "break"
        except Exception:
            pass

    def _on_mouse_wheel(self, event):
        scroll_canvas_wheel(self._cv, event, step_scale=0.48, sync_idle=False)

    def _bind_wheel_recursive(self, widget):
        try:
            widget.bind("<MouseWheel>", self._on_mouse_wheel, add="+")
        except Exception:
            pass
        for ch in widget.winfo_children():
            self._bind_wheel_recursive(ch)

    # =========================================================================
    # BUSCA E PERÍODO
    # =========================================================================
    def _on_search_focus_in(self, _e=None):
        if self._search_has_ph:
            self._search_has_ph = False
            self._search_entry.delete(0, "end")
            self._search_entry.configure(fg=TEXT_MAIN)

    def _on_search_focus_out(self, _e=None):
        if not self._search_entry.get().strip():
            self._search_has_ph = True
            self._search_entry.insert(0, "Buscar produto...")
            self._search_entry.configure(fg=TEXT_MUTED)

    def _on_search_change(self, _e=None):
        if self._search_has_ph:
            return
        self._search_text = self._search_var.get().strip().lower()
        self._page = 1
        self._render_products_table()

    def get_period_subtitle(self) -> str:
        if self._preset_label in ("Últimos 7 dias", "7 dias"):
            tag = "7 dias"
        elif self._preset_label in ("Últimos 14 dias", "14 dias"):
            tag = "14 dias"
        elif self._preset_label in ("Mês atual", "Este mês"):
            tag = "mês atual"
        elif self._date_start and self._date_end:
            tag = f"{_fmt_date_br(self._date_start)} a {_fmt_date_br(self._date_end)}"
        else:
            tag = "todo o histórico"
        return f"Relatório completo ({tag}) de desempenho, evolução diária, produtos vendidos e despesas."

    def _on_segmented_period_click(self, label: str):
        if label == "Personalizar":
            self._toggle_period_popover()
        else:
            self._select_preset(label)

    def _sync_preset_buttons(self):
        seg = self._seg_bar or (getattr(self.admin_page, "_hdr_rel_seg", None) if self.admin_page else None)
        if seg is not None:
            try:
                seg.set_active(self._preset_label)
            except Exception:
                pass
        if self.admin_page is not None and hasattr(self.admin_page, "_render_header"):
            try:
                self.admin_page._render_header()
            except Exception:
                pass

    def _select_preset(self, label: str):
        self.close_active_popups()
        self._preset_label = label
        self._date_start, self._date_end = preset_period(label)
        self._page = 1
        self._sync_preset_buttons()
        self.refresh_data()

    def _close_cal_pop(self):
        bid_root = getattr(self, "_cal_root_bid", None)
        bid_owner = getattr(self, "_cal_root_owner", None)
        self._cal_root_bid = None
        self._cal_root_owner = None
        if bid_root and bid_owner is not None:
            try:
                if bid_owner.winfo_exists():
                    bid_owner.unbind("<Button-1>", bid_root)
            except Exception:
                pass
        w = getattr(self, "_cal_pop", None)
        self._cal_pop = None
        if w is not None:
            try:
                w.destroy()
            except Exception:
                pass

    def _toggle_period_popover(self):
        if self._period_pop is not None:
            self.close_active_popups()
            return

        from pages.cadastro_produtos import _LayeredPopupShadow, _clip_popup_rounded, _set_win32_owner
        from pages.cliente_cadastro import _CalendarPopup
        from pages.resumo_clientes import _make_calendar_icon

        owner = self.winfo_toplevel()
        pop_w, pop_h = 432, 214
        radius = 16
        hdr_h = 60
        foot_h = 50
        foot_y = pop_h - foot_h

        pop = tk.Toplevel(owner)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.configure(bg=SCREEN_BG)
        _set_win32_owner(pop, owner)
        sh_mgr = _LayeredPopupShadow(pop, owner)
        pop._layered_shadow = sh_mgr
        pop._owner_win = owner
        self._period_pop = pop

        cv_wrap = tk.Canvas(pop, width=pop_w, height=pop_h, bg=SCREEN_BG, bd=0, highlightthickness=0)
        cv_wrap.pack(fill="both", expand=True)

        bg_cache: dict[tuple, ImageTk.PhotoImage] = {}
        state = {"hover": None}  # "fechar" | "cancelar" | "aplicar" | None

        fechar_rect = (pop_w - 94, 14, pop_w - 20, 46)
        cancel_rect = (0, foot_y, pop_w // 2, pop_h)
        apply_rect = (pop_w // 2, foot_y, pop_w, pop_h)

        def _render_shell():
            hov = state["hover"]
            if hov not in bg_cache:
                scale = 4
                W, H = pop_w * scale, pop_h * scale
                r_s = radius * scale
                fy_s = foot_y * scale
                hy_s = hdr_h * scale
                mid_x_s = (pop_w // 2) * scale

                base = Image.new("RGBA", (W, H), _hex_to_rgba(SCREEN_BG))
                # Máscara arredondada completa do card
                mask = Image.new("L", (W, H), 0)
                ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1], radius=r_s, fill=255)

                inner = Image.new("RGBA", (W, H), _hex_to_rgba(SCREEN_BG))
                di = ImageDraw.Draw(inner)
                # Rodapé Cancelar (esquerda) e Aplicar (direita no azul padrão do app)
                c_bg = _hex_to_rgba("#EAE5D9" if hov == "cancelar" else SCREEN_BG)
                a_bg = _hex_to_rgba("#162B4E" if hov == "aplicar" else NAVY)
                di.rectangle([0, fy_s, mid_x_s, H], fill=c_bg)
                di.rectangle([mid_x_s, fy_s, W, H], fill=a_bg)

                # Divisores horizontais
                di.line([(0, hy_s), (W, hy_s)], fill=_hex_to_rgba("#E4DFD4"), width=scale)
                di.line([(0, fy_s), (mid_x_s, fy_s)], fill=_hex_to_rgba("#E4DFD4"), width=scale)

                # Botão Fechar (pill outlined no header)
                fx1, fy1, fx2, fy2 = fechar_rect
                f_fill = _hex_to_rgba("#EAE5D9" if hov == "fechar" else SCREEN_BG)
                di.rounded_rectangle(
                    [fx1 * scale, fy1 * scale, fx2 * scale, fy2 * scale],
                    radius=9 * scale,
                    fill=f_fill,
                    outline=_hex_to_rgba("#D8D3C7"),
                    width=int(1.1 * scale),
                )

                base.paste(inner, (0, 0), mask)
                db = ImageDraw.Draw(base)
                # Borda externa arredondada sutil
                db.rounded_rectangle(
                    [scale // 2, scale // 2, W - scale, H - scale],
                    radius=r_s,
                    outline=_hex_to_rgba("#D8D3C7"),
                    width=int(1.1 * scale),
                )
                out = base.resize((pop_w, pop_h), Image.Resampling.LANCZOS)
                bg_cache[hov] = ImageTk.PhotoImage(out, master=pop)

            cv_wrap.delete("shell_dyn")
            cv_wrap.create_image(0, 0, image=bg_cache[hov], anchor="nw", tags=("shell_dyn",))
            cv_wrap.tag_lower("shell_dyn")
            cv_wrap.create_text(22, 30, text="Período personalizado", font=_get_font(13.0, "bold"), fill=TEXT_MAIN, anchor="w", tags=("shell_dyn",))
            cv_wrap.create_text((fechar_rect[0] + fechar_rect[2]) // 2, 30, text="Fechar", font=_get_font(9.5, "semibold"), fill=TEXT_MAIN, anchor="center", tags=("shell_dyn",))
            cv_wrap.create_text(pop_w // 4, foot_y + foot_h // 2, text="CANCELAR", font=_get_font(10.0, "bold"), fill=TEXT_MAIN, anchor="center", tags=("shell_dyn",))
            cv_wrap.create_text((pop_w * 3) // 4, foot_y + foot_h // 2, text="APLICAR", font=_get_font(10.0, "bold"), fill="#FFFFFF", anchor="center", tags=("shell_dyn",))

        _render_shell()

        # Campos Data inicial e Data final sobre o fundo creme
        d_def_ini = self._date_start or (datetime.date.today() - datetime.timedelta(days=6))
        d_def_fim = self._date_end or datetime.date.today()
        v_ini = tk.StringVar(value=_fmt_date_br(d_def_ini))
        v_fim = tk.StringVar(value=_fmt_date_br(d_def_fim))

        ico_cal = _make_calendar_icon((16, 16), color=_hex_to_rgba("#334155"), master=pop)
        pop._ico_cal_ref = ico_cal

        def _build_date_box(x_pos: int, y_pos: int, caption: str, var: tk.StringVar):
            box_w, box_h = 186, 44
            cv_wrap.create_text(x_pos + 2, y_pos, text=caption, font=_get_font(9.5, "bold"), fill=TEXT_LABEL, anchor="nw")

            fld_cv = tk.Canvas(cv_wrap, width=box_w, height=box_h, bg=SCREEN_BG, bd=0, highlightthickness=0)
            cv_wrap.create_window(x_pos, y_pos + 22, window=fld_cv, anchor="nw", width=box_w, height=box_h)

            box_imgs: dict[bool, ImageTk.PhotoImage] = {}

            def _draw_box(focused: bool):
                if focused not in box_imgs:
                    scale = 4
                    W, H = box_w * scale, box_h * scale
                    im = Image.new("RGBA", (W, H), _hex_to_rgba(SCREEN_BG))
                    d = ImageDraw.Draw(im)
                    if focused:
                        # Halo suave + borda navy interna idêntica à referência
                        d.rounded_rectangle(
                            [0, 0, W - 1, H - 1],
                            radius=11 * scale,
                            fill=_hex_to_rgba("#CBD5E1"),
                        )
                        d.rounded_rectangle(
                            [3 * scale, 3 * scale, W - 3 * scale - 1, H - 3 * scale - 1],
                            radius=9 * scale,
                            fill=_hex_to_rgba("#FFFFFF"),
                            outline=_hex_to_rgba(NAVY),
                            width=int(1.4 * scale),
                        )
                    else:
                        d.rounded_rectangle(
                            [3 * scale, 3 * scale, W - 3 * scale - 1, H - 3 * scale - 1],
                            radius=9 * scale,
                            fill=_hex_to_rgba("#FFFFFF"),
                            outline=_hex_to_rgba("#DDD8CE"),
                            width=int(1.1 * scale),
                        )
                    box_imgs[focused] = ImageTk.PhotoImage(im.resize((box_w, box_h), Image.Resampling.LANCZOS), master=pop)
                fld_cv.delete("box_bg")
                fld_cv.create_image(0, 0, image=box_imgs[focused], anchor="nw", tags=("box_bg",))
                fld_cv.tag_lower("box_bg")

            _draw_box(False)

            ent = tk.Entry(
                fld_cv,
                textvariable=var,
                font=_get_font(10.5),
                fg=TEXT_MAIN,
                bg="#FFFFFF",
                bd=0,
                highlightthickness=0,
                insertbackground=NAVY,
                selectbackground="#0078D7",
                selectforeground="#FFFFFF",
            )
            fld_cv.create_window(14, box_h // 2, window=ent, anchor="w", width=box_w - 50, height=24)

            cal_id = fld_cv.create_image(box_w - 22, box_h // 2, image=ico_cal, anchor="center")

            def _open_cal(_e=None):
                was_same = (
                    self._cal_pop is not None
                    and self._cal_pop.winfo_exists()
                    and getattr(self._cal_pop, "_owner_caption", None) == caption
                )
                self._close_cal_pop()
                if was_same:
                    return "break"

                def _on_pick(date_str: str):
                    if date_str:
                        var.set(date_str)
                    self._close_cal_pop()
                    try:
                        ent.focus_set()
                    except Exception:
                        pass

                cal = _CalendarPopup(fld_cv, var.get(), _on_pick)
                cal._owner_caption = caption
                cal._anchor_field = fld_cv
                self._cal_pop = cal

                def _on_owner_click(ev):
                    c = getattr(self, "_cal_pop", None)
                    if c is None or not c.winfo_exists():
                        self._close_cal_pop()
                        return
                    try:
                        cx1, cy1 = c.winfo_rootx(), c.winfo_rooty()
                        cx2, cy2 = cx1 + c.winfo_width(), cy1 + c.winfo_height()
                        if cx1 <= ev.x_root <= cx2 and cy1 <= ev.y_root <= cy2:
                            return
                    except Exception:
                        pass
                    self._close_cal_pop()

                def _attach_cal_listeners():
                    c = getattr(self, "_cal_pop", None)
                    if c is None or not c.winfo_exists():
                        return
                    try:
                        self._cal_root_owner = owner
                        self._cal_root_bid = owner.bind("<Button-1>", _on_owner_click, add="+")
                    except Exception:
                        pass

                try:
                    pop.after_idle(_attach_cal_listeners)
                except Exception:
                    pass
                return "break"

            fld_cv.tag_bind(cal_id, "<Button-1>", _open_cal)
            fld_cv.bind("<Motion>", lambda e: fld_cv.configure(cursor="hand2" if e.x >= box_w - 36 else "xterm"))
            ent.bind("<FocusIn>", lambda _e: _draw_box(True))
            ent.bind("<FocusOut>", lambda _e: _draw_box(False))
            return ent, _draw_box, _open_cal

        e_ini, draw_ini, open_cal_ini = _build_date_box(22, hdr_h + 14, "Data inicial", v_ini)
        e_fim, _, open_cal_fim = _build_date_box(224, hdr_h + 14, "Data final", v_fim)
        pop._open_cal_ini = open_cal_ini
        pop._open_cal_fim = open_cal_fim

        def _apply():
            ds = _parse_date_br(v_ini.get())
            de = _parse_date_br(v_fim.get())
            if ds is None or de is None:
                messagebox.showwarning("Período inválido", "Informe datas válidas no formato dd/mm/aaaa.", parent=pop)
                return
            if ds > de:
                ds, de = de, ds
            self._preset_label = "Personalizado"
            self._date_start, self._date_end = ds, de
            self._page = 1
            self.close_active_popups()
            self._sync_preset_buttons()
            self.refresh_data()

        def _hit_target(x: int, y: int) -> str | None:
            for nm, (x1, y1, x2, y2) in (
                ("fechar", fechar_rect),
                ("cancelar", cancel_rect),
                ("aplicar", apply_rect),
            ):
                if x1 <= x <= x2 and y1 <= y <= y2:
                    return nm
            return None

        def _on_motion(e):
            tgt = _hit_target(int(e.x), int(e.y))
            cv_wrap.configure(cursor="hand2" if tgt else "")
            if tgt != state["hover"]:
                state["hover"] = tgt
                _render_shell()

        def _on_leave(_e=None):
            if state["hover"] is not None:
                state["hover"] = None
                _render_shell()

        def _on_click(e):
            tgt = _hit_target(int(e.x), int(e.y))
            if tgt in ("fechar", "cancelar"):
                self.close_active_popups()
            elif tgt == "aplicar":
                _apply()

        cv_wrap.bind("<Motion>", _on_motion)
        cv_wrap.bind("<Leave>", _on_leave)
        cv_wrap.bind("<Button-1>", _on_click)
        pop.bind("<Escape>", lambda _e: self.close_active_popups())
        e_ini.bind("<Return>", lambda _e: _apply())
        e_fim.bind("<Return>", lambda _e: _apply())

        self.update_idletasks()
        anchor_init = self._seg_bar or (getattr(self.admin_page, "_hdr_rel_seg", None) if self.admin_page else None) or self
        last_pop_pos = [None]

        def _get_anchor():
            return self._seg_bar or (getattr(self.admin_page, "_hdr_rel_seg", None) if self.admin_page else None) or self

        def _move_toplevel_fast(win_tl, x: int, y: int):
            try:
                import ctypes
                import sys as _sys
                if _sys.platform == "win32":
                    u32 = ctypes.windll.user32
                    hwnd = u32.GetAncestor(win_tl.winfo_id(), 2) or win_tl.winfo_id()
                    if hwnd:
                        u32.SetWindowPos(hwnd, 0, int(x), int(y), 0, 0, 0x0001 | 0x0004 | 0x0010)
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
                    px, py = int(anchor_override[0]), int(anchor_override[1])
                else:
                    anchor_w = _get_anchor()
                    px = int(anchor_w.winfo_rootx() + anchor_w.winfo_width() - pop_w)
                    py = int(anchor_w.winfo_rooty() + anchor_w.winfo_height() + 8)
                ow_x = owner.winfo_rootx()
                ow_w = owner.winfo_width()
                if ow_w > pop_w + 16:
                    px = max(ow_x + 8, min(px, ow_x + ow_w - pop_w - 8))
                if last_pop_pos[0] == (px, py) and p.winfo_ismapped():
                    return
                last_pop_pos[0] = (px, py)
                if not p.winfo_ismapped():
                    p.geometry(f"{pop_w}x{pop_h}+{px}+{py}")
                    p.update_idletasks()
                    _set_win32_owner(p, owner)
                    _clip_popup_rounded(p, pop_w, pop_h, radius=radius)
                    sh_mgr.update(px, py, pop_w, pop_h, radius=radius)
                    p.deiconify()
                    try:
                        p.lift(sh_mgr._sh_win if sh_mgr._sh_win is not None else owner)
                    except Exception:
                        pass
                else:
                    _move_toplevel_fast(p, px, py)
                    sh_mgr.move(px, py)

                c = getattr(self, "_cal_pop", None)
                af = getattr(c, "_anchor_field", None) if c is not None else None
                if c is not None and c.winfo_exists() and af is not None and af.winfo_exists():
                    cw_c = int(getattr(c, "_card_w", 290))
                    ch_c = int(getattr(c, "_card_h", 330))
                    cx_c = int(af.winfo_rootx())
                    if cx_c + cw_c > c.winfo_screenwidth() - 10:
                        cx_c = max(8, int(af.winfo_rootx() + af.winfo_width() - cw_c))
                    cy_c = int(af.winfo_rooty() + af.winfo_height() + 4)
                    if cy_c + ch_c > c.winfo_screenheight() - 12:
                        alt_y = int(af.winfo_rooty() - ch_c - 4)
                        if alt_y >= 8:
                            cy_c = alt_y
                    _move_toplevel_fast(c, cx_c, cy_c)
                    if getattr(c, "_sh_mgr", None) is not None:
                        c._sh_mgr.move(cx_c, cy_c)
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
        try:
            pop.lift(sh_mgr._sh_win if sh_mgr._sh_win is not None else owner)
        except Exception:
            pass
        draw_ini(True)
        e_ini.focus_set()
        e_ini.icursor(0)
        e_ini.select_range(0, 2)

    def _on_comp_search_focus_in(self, _e=None):
        if self._comp_search_has_ph:
            self._comp_search_has_ph = False
            self._comp_search_entry.delete(0, "end")
            self._comp_search_entry.configure(fg=TEXT_MAIN)

    def _on_comp_search_focus_out(self, _e=None):
        if not self._comp_search_entry.get().strip():
            self._comp_search_has_ph = True
            self._comp_search_entry.insert(0, "Buscar produto comprado...")
            self._comp_search_entry.configure(fg=TEXT_MUTED)

    def _on_comp_search_change(self, _e=None):
        if self._comp_search_has_ph:
            return
        self._comp_search_text = self._comp_search_var.get().strip().lower()
        self._render_compras_cards()

    def _on_cli_search_focus_in(self, _e=None):
        if self._cli_search_has_ph:
            self._cli_search_has_ph = False
            self._cli_search_entry.delete(0, "end")
            self._cli_search_entry.configure(fg=TEXT_MAIN)

    def _on_cli_search_focus_out(self, _e=None):
        if not self._cli_search_entry.get().strip():
            self._cli_search_has_ph = True
            self._cli_search_entry.insert(0, "Buscar cliente...")
            self._cli_search_entry.configure(fg=TEXT_MUTED)

    def _on_cli_search_change(self, _e=None):
        if self._cli_search_has_ph:
            return
        self._cli_search_text = self._cli_search_var.get().strip().lower()
        self._render_clientes_list()

    def _close_popover_by_attr(self, pop_attr: str):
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

    def _close_cat_pop(self):
        self._close_popover_by_attr("_cat_pop")

    def _close_comp_cat_pop(self):
        self._close_popover_by_attr("_comp_cat_pop")

    def _close_cli_cat_pop(self):
        self._close_popover_by_attr("_cli_cat_pop")

    def close_active_popups(self) -> bool:
        closed = False
        for w_ref, bid in getattr(self, "_period_cfg_binds", []) or []:
            try:
                if w_ref is not None and w_ref.winfo_exists() and bid:
                    w_ref.unbind("<Configure>", bid)
            except Exception:
                pass
        self._period_cfg_binds = []
        self._reposition_period_cb = None
        if getattr(self, "_cal_pop", None) is not None:
            self._close_cal_pop()
            closed = True
        if getattr(self, "_cat_pop", None) is not None:
            self._close_cat_pop()
            closed = True
        if getattr(self, "_comp_cat_pop", None) is not None:
            self._close_comp_cat_pop()
            closed = True
        if getattr(self, "_cli_cat_pop", None) is not None:
            self._close_cli_cat_pop()
            closed = True
        w_p = getattr(self, "_period_pop", None)
        self._period_pop = None
        if w_p is not None:
            try:
                w_p.destroy()
                closed = True
            except Exception:
                pass
        return closed

    # =========================================================================
    # DADOS E RENDERIZAÇÃO
    # =========================================================================
    def refresh_data(self, only_if_changed: bool = False):
        data = get_relatorios_data(self._date_start, self._date_end)
        sig = (
            self._date_start,
            self._date_end,
            data.get("faturamento_liquido", 0.0),
            data.get("qtd_vendas", 0),
            data.get("qtd_itens", 0.0),
            data.get("compras_total_gasto", 0.0),
            len(data.get("compras_produtos") or []),
        )
        if only_if_changed and sig == getattr(self, "_last_data_sig", None):
            return
        self._last_data_sig = sig
        self._data = data

        # Se categoria selecionada não existir mais no período, reseta
        cats = set(self._data.get("categorias_disponiveis") or [])
        if self._selected_category != "Todas as categorias" and self._selected_category not in cats:
            self._selected_category = "Todas as categorias"
            self._draw_cat_btn()

        ccats = set(self._data.get("compras_categorias_disponiveis") or [])
        if self._comp_selected_category != "Todas as categorias" and self._comp_selected_category not in ccats:
            self._comp_selected_category = "Todas as categorias"
            self._draw_comp_cat_btn()

        # Atualiza os 4 KPIs
        kpi_vals = [
            format_brl(self._data.get("faturamento_liquido", 0.0)),
            _fmt_qty(self._data.get("qtd_itens", 0.0)),
            _fmt_int(self._data.get("qtd_vendas", 0)),
            format_brl(self._data.get("ticket_medio", 0.0)),
        ]
        for lbl, val in zip(self._kpi_val_labels, kpi_vals):
            lbl.set_style(text=val)

        # Atualiza Gráfico de Linhas
        self._line_chart.set_data(self._data.get("evolucao_diaria") or [])

        # Atualiza Tabela Produtos vendidos
        self._render_products_table()

        # Atualiza Gráfico Despesas por categoria + Principais produtos comprados
        self._exp_chart.set_data(self._data.get("despesas_por_categoria") or [])
        self._render_compras_cards()

        # Atualiza Clientes por categoria (Pizza + Cards + Lista detalhada)
        self._render_clientes_summary()
        self._render_clientes_list()

    def _compute_filtered_compras(self) -> list[dict]:
        all_c = list(self._data.get("compras_produtos") or [])
        cat_sel = self._comp_selected_category
        q = self._comp_search_text
        out = []
        for p in all_c:
            if cat_sel != "Todas as categorias" and str(p.get("categoria") or "") != cat_sel:
                continue
            if q:
                hay = f"{p.get('nome', '')} {p.get('categoria', '')}".lower()
                if q not in hay:
                    continue
            out.append(p)
        return out

    def _draw_compras_total_bar(self, event=None):
        cv = self._comp_tot_cv
        w = max(220, int((event.width if event else cv.winfo_width()) or 720))
        h = 46
        sig = (w, self._comp_tot_val_txt, self._comp_tot_qty_txt)
        if event is not None and getattr(cv, "_last_sig", None) == sig:
            return
        cv._last_sig = sig
        _update_hcard_bg(cv, w, h, radius=10, fill_hex="#FAF8F3", border_hex="#E5E0D5")
        if not hasattr(cv, "_txt_ids"):
            id_l = cv.create_text(16, h // 2, text="Total gasto na seleção", font=_get_font(10.2, "bold"), fill=TEXT_MAIN, anchor="w")
            id_v = cv.create_text(w - 16, h // 2, text=self._comp_tot_val_txt, font=_get_font(11.0, "bold"), fill="#B91C1C", anchor="e")
            bb = cv.bbox(id_v)
            vx_left = bb[0] if bb else (w - 110)
            id_q = cv.create_text(vx_left - 18, h // 2, text=self._comp_tot_qty_txt, font=_get_font(10.2, "bold"), fill=TEXT_MAIN, anchor="e")
            cv._txt_ids = (id_l, id_v, id_q)
        else:
            id_l, id_v, id_q = cv._txt_ids
            cv.coords(id_v, w - 16, h // 2)
            cv.itemconfigure(id_v, text=self._comp_tot_val_txt)
            bb = cv.bbox(id_v)
            vx_left = bb[0] if bb else (w - 110)
            cv.coords(id_q, vx_left - 18, h // 2)
            cv.itemconfigure(id_q, text=self._comp_tot_qty_txt)

    def _render_compras_cards(self):
        for w in self._comp_grid_box.winfo_children():
            w.destroy()

        self._filtered_compras = self._compute_filtered_compras()
        total_val = sum(float(x.get("total") or 0.0) for x in self._filtered_compras)
        total_qty = sum(float(x.get("qtd") or 0.0) for x in self._filtered_compras)
        cat_txt_sub = (
            "todas as categorias"
            if self._comp_selected_category == "Todas as categorias"
            else self._comp_selected_category.lower()
        )
        self._lbl_compras_sub.set_style(text=f"Total gasto em {cat_txt_sub}: {format_brl(total_val)}.")

        self._comp_tot_qty_txt = _fmt_qty(total_qty)
        self._comp_tot_val_txt = format_brl(total_val)
        self._draw_compras_total_bar()

        if not self._filtered_compras:
            empty = tk.Frame(self._comp_grid_box, bg=CARD_BG, height=78)
            empty.pack(fill="x")
            empty.pack_propagate(False)
            _CrispText(
                empty,
                text="Nenhuma compra registrada para os filtros selecionados.",
                font=_get_font(10.0),
                fg=TEXT_MUTED,
                bg=CARD_BG,
                anchor="center",
            ).pack(expand=True)
            self._comp_card.configure(height=264)
            self._on_inner_configure()
            return

        for col_i in range(3):
            self._comp_grid_box.grid_columnconfigure(col_i, weight=1, uniform="comp_cards_grid")

        card_h = 88
        rows_count = (len(self._filtered_compras) + 2) // 3
        for idx, item in enumerate(self._filtered_compras):
            r_idx = idx // 3
            c_idx = idx % 3
            pad_l = 0 if c_idx == 0 else 5
            pad_r = 0 if c_idx == 2 else 5

            item_cv = tk.Canvas(
                self._comp_grid_box,
                height=card_h,
                bg=CARD_BG,
                bd=0,
                highlightthickness=0,
            )
            item_cv.grid(row=r_idx, column=c_idx, sticky="ew", padx=(pad_l, pad_r), pady=(0, 10))
            item_cv._box_cache = {}

            cat_str = str(item.get("categoria") or "Insumo")
            b_img, bw, bh = self._get_cat_badge(cat_str)
            item_cv._badge_ref = b_img
            nome_raw = str(item.get("nome") or "Item")
            un_str = str(item.get("unidade") or "un.")
            q_val = float(item.get("qtd") or 0.0)
            q_num_txt = (
                f"{int(round(q_val))}"
                if abs(q_val - round(q_val)) < 1e-6
                else f"{q_val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            )
            left_sub = f"{q_num_txt} {un_str} × {format_brl(item.get('preco_unit') or 0.0)}"
            right_tot = format_brl(item.get("total") or 0.0)

            def _redraw_item_card(_e=None, cv=item_cv, nm=nome_raw, bi=b_img, b_w=bw, ls=left_sub, rt=right_tot):
                cw_i = max(180, int((_e.width if _e else cv.winfo_width()) or 300))
                if getattr(cv, "_last_cw", None) == cw_i:
                    return
                cv._last_cw = cw_i
                _update_hcard_bg(cv, cw_i, card_h, radius=10, fill_hex="#FFFFFF", border_hex="#E5E0D5")

                f_nm = _get_font(10.0, "bold")
                max_nm_w = max(80, cw_i - b_w - 36)
                nm_show = nm
                try:
                    tf_n = getattr(self, "_comp_nm_tkf", None)
                    if tf_n is None:
                        import tkinter.font as _tkf
                        tf_n = _tkf.Font(font=f_nm, root=self)
                        self._comp_nm_tkf = tf_n
                    if tf_n.measure(nm_show) > max_nm_w:
                        while len(nm_show) > 6 and tf_n.measure(nm_show + "…") > max_nm_w:
                            nm_show = nm_show[:-1]
                        nm_show = nm_show.rstrip() + "…"
                except Exception:
                    pass

                if not hasattr(cv, "_card_ids"):
                    id_bi = cv.create_image(cw_i - 14, 24, image=bi, anchor="e")
                    id_nm = cv.create_text(14, 24, text=nm_show, font=f_nm, fill=TEXT_MAIN, anchor="w")
                    id_ln = cv.create_line(14, 46, cw_i - 14, 46, fill="#ECE7DC", width=1, dash=(3, 3))
                    id_ls = cv.create_text(14, 66, text=ls, font=_get_font(9.2), fill=TEXT_MUTED, anchor="w")
                    id_rt = cv.create_text(cw_i - 14, 66, text=rt, font=_get_font(10.6, "bold"), fill=TEXT_MAIN, anchor="e")
                    cv._card_ids = (id_bi, id_nm, id_ln, id_ls, id_rt)
                else:
                    id_bi, id_nm, id_ln, id_ls, id_rt = cv._card_ids
                    cv.coords(id_bi, cw_i - 14, 24)
                    cv.itemconfigure(id_nm, text=nm_show)
                    cv.coords(id_ln, 14, 46, cw_i - 14, 46)
                    cv.coords(id_rt, cw_i - 14, 66)

            item_cv.bind("<Configure>", _redraw_item_card)
            _redraw_item_card()

        self._bind_wheel_recursive(self._comp_grid_box)
        card_total_h = 84 + rows_count * (card_h + 10) + 74 + 18
        self._comp_card.configure(height=card_total_h)
        self._on_inner_configure()

    # =========================================================================
    # CLIENTES POR CATEGORIA (PIZZA + LISTA DETALHADA)
    # =========================================================================
    def _render_clientes_summary(self):
        resumo = list(self._data.get("clientes_categorias_resumo") or [])
        if not resumo:
            resumo = [
                {"categoria": "Recorrentes", "compras": 0, "pct": 0, "perfis": 0, "total": 0.0},
                {"categoria": "Novos", "compras": 0, "pct": 0, "perfis": 0, "total": 0.0},
                {"categoria": "Avulsos", "compras": 0, "pct": 0, "perfis": 0, "total": 0.0},
            ]
        self._cli_pie_cv.set_data(resumo)

        colors_map = {"Recorrentes": NAVY, "Novos": "#1F4E3D", "Avulsos": "#9A5B13"}
        for cv, rec in zip(self._cli_summary_canvases, resumo):
            cat = str(rec.get("categoria") or "")
            cmp_n = int(rec.get("compras") or 0)
            pct = int(rec.get("pct") or 0)
            perfis = int(rec.get("perfis") or 0)
            tot = float(rec.get("total") or 0.0)
            col_c = colors_map.get(cat, NAVY)

            cmp_lbl = "compra" if cmp_n == 1 else "compras"
            perf_lbl = "perfil" if perfis == 1 else "perfis"
            main_txt = f"{cmp_n} {cmp_lbl} ({pct}%)"
            sub_txt = f"{perfis} {perf_lbl} · {format_brl(tot)}"

            def _redraw(_e=None, c=cv, title=cat, m_t=main_txt, s_t=sub_txt, line_c=col_c):
                cw_s = max(220, int((_e.width if _e else c.winfo_width()) or 540))
                ch_s = 66
                sig_s = (cw_s, title, m_t, s_t, line_c)
                if getattr(c, "_last_sig", None) == sig_s:
                    return
                c._last_sig = sig_s
                _update_hcard_bg(c, cw_s, ch_s, radius=10, fill_hex="#FFFFFF", border_hex="#E5E0D5")
                if not hasattr(c, "_sum_ids"):
                    id_t = c.create_text(16, 20, text=title, font=_get_font(9.5, "semibold"), fill=TEXT_LABEL, anchor="w")
                    id_ln = c.create_line(cw_s - 28, 20, cw_s - 14, 20, fill=line_c, width=2.4)
                    id_m = c.create_text(16, 44, text=m_t, font=_get_font(13.5, "bold"), fill=TEXT_MAIN, anchor="w")
                    id_s = c.create_text(cw_s - 14, 45, text=s_t, font=_get_font(9.5), fill=TEXT_MUTED, anchor="e")
                    c._sum_ids = (id_t, id_ln, id_m, id_s)
                else:
                    id_t, id_ln, id_m, id_s = c._sum_ids
                    c.itemconfigure(id_t, text=title)
                    c.coords(id_ln, cw_s - 28, 20, cw_s - 14, 20)
                    c.itemconfigure(id_ln, fill=line_c)
                    c.itemconfigure(id_m, text=m_t)
                    c.coords(id_s, cw_s - 14, 45)
                    c.itemconfigure(id_s, text=s_t)

            cv.bind("<Configure>", _redraw)
            _redraw()

    def _compute_filtered_clientes(self) -> list[dict]:
        all_c = list(self._data.get("clientes_lista_relatorio") or [])
        cat_sel = self._cli_selected_category
        q = self._cli_search_text
        out = []
        for c in all_c:
            if cat_sel != "Todas as categorias" and str(c.get("categoria") or "") != cat_sel:
                continue
            if q:
                hay = f"{c.get('nome', '')} {c.get('categoria', '')}".lower()
                if q not in hay:
                    continue
            out.append(c)
        return out

    def _draw_clientes_total_bar(self, event=None):
        cv = self._cli_tot_cv
        w = max(240, int((event.width if event else cv.winfo_width()) or 760))
        h = 46
        sig = (w, self._cli_tot_left_txt, self._cli_tot_val_txt, self._cli_tot_mid_txt)
        if event is not None and getattr(cv, "_last_sig", None) == sig:
            return
        cv._last_sig = sig
        _update_hcard_bg(cv, w, h, radius=10, fill_hex="#FAF8F3", border_hex="#E5E0D5")
        if not hasattr(cv, "_txt_ids"):
            id_l = cv.create_text(16, h // 2, text=self._cli_tot_left_txt, font=_get_font(10.2, "bold"), fill=TEXT_MAIN, anchor="w")
            id_v = cv.create_text(w - 16, h // 2, text=self._cli_tot_val_txt, font=_get_font(11.0, "bold"), fill="#B91C1C", anchor="e")
            bb = cv.bbox(id_v)
            vx_left = bb[0] if bb else (w - 120)
            id_m = cv.create_text(vx_left - 18, h // 2, text=self._cli_tot_mid_txt, font=_get_font(10.2, "bold"), fill=TEXT_MAIN, anchor="e")
            cv._txt_ids = (id_l, id_v, id_m)
        else:
            id_l, id_v, id_m = cv._txt_ids
            cv.itemconfigure(id_l, text=self._cli_tot_left_txt)
            cv.coords(id_v, w - 16, h // 2)
            cv.itemconfigure(id_v, text=self._cli_tot_val_txt)
            bb = cv.bbox(id_v)
            vx_left = bb[0] if bb else (w - 120)
            cv.coords(id_m, vx_left - 18, h // 2)
            cv.itemconfigure(id_m, text=self._cli_tot_mid_txt)

    def _render_clientes_list(self):
        for w in self._cli_rows_box.winfo_children():
            w.destroy()

        self._filtered_clientes = self._compute_filtered_clientes()
        total_val = sum(float(x.get("total") or 0.0) for x in self._filtered_clientes)
        total_cmp = sum(int(x.get("compras") or 0) for x in self._filtered_clientes)
        n_cli = len(self._filtered_clientes)

        cat_txt_sub = (
            "todas as categorias"
            if self._cli_selected_category == "Todas as categorias"
            else self._cli_selected_category.lower()
        )
        self._lbl_clientes_sub.set_style(text=f"Total gasto em {cat_txt_sub}: {format_brl(total_val)}.")

        cli_word = "cliente" if n_cli == 1 else "clientes"
        cmp_word = "compra" if total_cmp == 1 else "compras"
        self._cli_tot_left_txt = f"Total na seleção ({n_cli} {cli_word})"
        self._cli_tot_mid_txt = f"{total_cmp} {cmp_word}"
        self._cli_tot_val_txt = format_brl(total_val)
        self._draw_clientes_total_bar()

        if n_cli == 0:
            empty = tk.Frame(self._cli_rows_box, bg=CARD_BG, height=78)
            empty.pack(fill="x")
            empty.pack_propagate(False)
            _CrispText(
                empty,
                text="Nenhum cliente encontrado para os filtros selecionados.",
                font=_get_font(10.0),
                fg=TEXT_MUTED,
                bg=CARD_BG,
                anchor="center",
            ).pack(expand=True)
            self._cli_list_card.configure(height=264)
            self._on_inner_configure()
            return

        sel_tot = total_val if total_val > 0 else 1.0
        row_h = 54
        for item in self._filtered_clientes:
            row_cv = tk.Canvas(self._cli_rows_box, height=row_h, bg=CARD_BG, bd=0, highlightthickness=0)
            row_cv.pack(fill="x", pady=(0, 8))
            row_cv._box_cache = {}

            nome_cli = str(item.get("nome") or "Cliente")
            cat_str = str(item.get("categoria") or "Avulsos")
            b_img, bw, bh = self._get_cat_badge(cat_str)
            row_cv._badge_ref = b_img
            cmp_i = int(item.get("compras") or 0)
            tkt_i = float(item.get("ticket") or 0.0)
            tot_i = float(item.get("total") or 0.0)
            pct_i = int(round((tot_i / sel_tot) * 100.0))

            def _redraw_cli_row(_e=None, cv=row_cv, nm=nome_cli, bi=b_img, b_w=bw, ci=cmp_i, tk_v=tkt_i, tv=tot_i, pv=pct_i):
                cw_r = max(480, int((_e.width if _e else cv.winfo_width()) or 920))
                if getattr(cv, "_last_cw", None) == cw_r:
                    return
                cv._last_cw = cw_r
                _update_hcard_bg(cv, cw_r, row_h, radius=10, fill_hex="#FFFFFF", border_hex="#E5E0D5")

                x_mid_cmp = int(cw_r * 0.34)
                x_bar0 = int(cw_r * 0.50)
                bar_w = max(120, int(cw_r * 0.25))
                x_bar1 = x_bar0 + bar_w

                f_nm = _get_font(10.0, "bold")
                max_nm_w = max(80, x_mid_cmp - b_w - 38)
                nm_show = nm
                try:
                    tf_c = getattr(self, "_comp_nm_tkf", None)
                    if tf_c is None:
                        import tkinter.font as _tkf
                        tf_c = _tkf.Font(font=f_nm, root=self)
                        self._comp_nm_tkf = tf_c
                    if tf_c.measure(nm_show) > max_nm_w:
                        while len(nm_show) > 6 and tf_c.measure(nm_show + "…") > max_nm_w:
                            nm_show = nm_show[:-1]
                        nm_show = nm_show.rstrip() + "…"
                except Exception:
                    pass

                by_t = 34
                by_b = 40
                by_m = (by_t + by_b) // 2
                fill_w = max(8, int(round((max(0, min(100, pv)) / 100.0) * bar_w))) if pv > 0 else 0
                c_word = "compra" if ci == 1 else "compras"

                if not hasattr(cv, "_row_ids"):
                    id_nm = cv.create_text(16, row_h // 2, text=nm_show, font=f_nm, fill=TEXT_MAIN, anchor="w")
                    bb_n = cv.bbox(id_nm)
                    nx_end = (bb_n[2] + 10) if bb_n else 140
                    id_bi = cv.create_image(min(nx_end, x_mid_cmp - b_w - 14), row_h // 2, image=bi, anchor="w")

                    id1 = cv.create_text(x_mid_cmp, row_h // 2, text=f"{ci}", font=_get_font(10.0, "bold"), fill=TEXT_MAIN, anchor="w")
                    x_cur = (cv.bbox(id1)[2] + 4) if cv.bbox(id1) else (x_mid_cmp + 14)
                    id2 = cv.create_text(x_cur, row_h // 2, text=f"{c_word} · Ticket ", font=_get_font(9.6), fill=TEXT_MUTED, anchor="w")
                    x_cur2 = (cv.bbox(id2)[2] + 1) if cv.bbox(id2) else (x_cur + 84)
                    id3 = cv.create_text(x_cur2, row_h // 2, text=format_brl(tk_v), font=_get_font(10.0, "bold"), fill=TEXT_MAIN, anchor="w")

                    id_p1 = cv.create_text(x_bar0, 19, text="Participação na seleção", font=_get_font(9.0), fill=TEXT_MUTED, anchor="w")
                    id_p2 = cv.create_text(x_bar1, 19, text=f"{pv}%", font=_get_font(9.2, "bold"), fill=TEXT_LABEL, anchor="e")
                    id_bt = cv.create_line(x_bar0 + 3, by_m, x_bar1 - 3, by_m, fill="#EFECE4", width=6, capstyle="round")
                    id_bf = cv.create_line(
                        x_bar0 + 3,
                        by_m,
                        min(x_bar1 - 3, x_bar0 + fill_w - 3) if fill_w > 0 else x_bar0 + 3,
                        by_m,
                        fill=NAVY,
                        width=6,
                        capstyle="round",
                        state="normal" if fill_w > 0 else "hidden",
                    )
                    id_tv = cv.create_text(cw_r - 16, row_h // 2, text=format_brl(tv), font=_get_font(10.6, "bold"), fill=TEXT_MAIN, anchor="e")
                    cv._row_ids = (id_nm, id_bi, id1, id2, id3, id_p1, id_p2, id_bt, id_bf, id_tv)
                else:
                    id_nm, id_bi, id1, id2, id3, id_p1, id_p2, id_bt, id_bf, id_tv = cv._row_ids
                    cv.itemconfigure(id_nm, text=nm_show)
                    bb_n = cv.bbox(id_nm)
                    nx_end = (bb_n[2] + 10) if bb_n else 140
                    cv.coords(id_bi, min(nx_end, x_mid_cmp - b_w - 14), row_h // 2)
                    cv.coords(id1, x_mid_cmp, row_h // 2)
                    x_cur = (cv.bbox(id1)[2] + 4) if cv.bbox(id1) else (x_mid_cmp + 14)
                    cv.coords(id2, x_cur, row_h // 2)
                    x_cur2 = (cv.bbox(id2)[2] + 1) if cv.bbox(id2) else (x_cur + 84)
                    cv.coords(id3, x_cur2, row_h // 2)
                    cv.coords(id_p1, x_bar0, 19)
                    cv.coords(id_p2, x_bar1, 19)
                    cv.coords(id_bt, x_bar0 + 3, by_m, x_bar1 - 3, by_m)
                    if fill_w > 0:
                        cv.itemconfigure(id_bf, state="normal")
                        cv.coords(id_bf, x_bar0 + 3, by_m, min(x_bar1 - 3, x_bar0 + fill_w - 3), by_m)
                    else:
                        cv.itemconfigure(id_bf, state="hidden")
                    cv.coords(id_tv, cw_r - 16, row_h // 2)

            row_cv.bind("<Configure>", _redraw_cli_row)
            _redraw_cli_row()

        self._bind_wheel_recursive(self._cli_rows_box)
        card_cli_h = 84 + n_cli * (row_h + 8) + 74 + 16
        self._cli_list_card.configure(height=card_cli_h)
        self._on_inner_configure()

    def _compute_filtered_products(self) -> list[dict]:
        all_prods = list(self._data.get("por_produto") or [])
        cat_sel = self._selected_category
        q = self._search_text
        out = []
        for p in all_prods:
            if cat_sel != "Todas as categorias" and str(p.get("categoria") or "") != cat_sel:
                continue
            if q:
                hay = f"{p.get('nome', '')} {p.get('categoria', '')}".lower()
                if q not in hay:
                    continue
            out.append(p)
        return out

    def _get_cat_badge(self, cat_name: str) -> tuple[ImageTk.PhotoImage, int, int]:
        key = cat_name or "Geral"
        if key not in self._badge_cache:
            self._badge_cache[key] = _make_cat_badge_img(key, master=self)
        return self._badge_cache[key]

    def _on_prod_tbl_configure(self, event=None):
        w = int((event.width if event else self._prod_tbl_cv.winfo_width()) or 0)
        if w < 120 or w == getattr(self, "_prod_tbl_last_w", 0):
            return
        self._draw_products_table_canvas(w)

    def _draw_products_table_canvas(self, w: int | None = None, data_changed: bool = False):
        cv = self._prod_tbl_cv
        cw = max(320, int(w or cv.winfo_width() or 920))
        if not data_changed and cw == getattr(self, "_prod_tbl_last_w", 0):
            return
        self._prod_tbl_last_w = cw

        hdr_h = 35
        row_h = 52
        tot_h = 50
        page_rows = self._prod_page_rows

        # Posições das colunas (mesma proporção 30 / 18 / 13 / 13 / 13 / 13)
        x_prod = 4
        x_cat = int(cw * 0.30) + 8
        x_qtd = int(cw * 0.545)
        x_unit = int(cw * 0.74) - 8
        x_desc = int(cw * 0.87) - 8
        x_tot = cw - 4

        if not page_rows:
            cv.delete("all")
            self._prod_tbl_items = None
            f_hdr = _get_font(8.8, "bold")
            cv.create_text(x_prod, 17, text="PRODUTO", font=f_hdr, fill=TEXT_LABEL, anchor="w")
            cv.create_text(x_cat, 17, text="CATEGORIA", font=f_hdr, fill=TEXT_LABEL, anchor="w")
            cv.create_text(x_qtd, 17, text="QTD. VENDIDA", font=f_hdr, fill=TEXT_LABEL, anchor="center")
            cv.create_text(x_unit, 17, text="VALOR UNITÁRIO", font=f_hdr, fill=TEXT_LABEL, anchor="e")
            cv.create_text(x_desc, 17, text="DESCONTO", font=f_hdr, fill=TEXT_LABEL, anchor="e")
            cv.create_text(x_tot, 17, text="VALOR TOTAL", font=f_hdr, fill=TEXT_LABEL, anchor="e")
            cv.create_line(0, hdr_h - 1, cw, hdr_h - 1, fill=BORDER_SUBTLE, width=1)
            cv.create_text(
                cw // 2,
                hdr_h + 48,
                text="Nenhum produto vendido encontrado para os filtros selecionados.",
                font=_get_font(10.0),
                fill=TEXT_MUTED,
                anchor="center",
            )
            new_h = hdr_h + 96
            if getattr(self, "_prod_tbl_last_h", 0) != new_h:
                self._prod_tbl_last_h = new_h
                cv.configure(height=new_h)
            return

        f_bold = _get_font(10.2, "bold")
        max_nm_w = max(80, x_cat - x_prod - 16)
        tf_nm = getattr(self, "_comp_nm_tkf", None)
        if tf_nm is None:
            import tkinter.font as _tkf
            tf_nm = _tkf.Font(font=f_bold, root=self)
            self._comp_nm_tkf = tf_nm

        tbl_items = getattr(self, "_prod_tbl_items", None)
        if data_changed or not tbl_items or len(tbl_items["rows"]) != len(page_rows):
            cv.delete("all")
            f_hdr = _get_font(8.8, "bold")
            hdr_ids = (
                cv.create_text(x_prod, 17, text="PRODUTO", font=f_hdr, fill=TEXT_LABEL, anchor="w"),
                cv.create_text(x_cat, 17, text="CATEGORIA", font=f_hdr, fill=TEXT_LABEL, anchor="w"),
                cv.create_text(x_qtd, 17, text="QTD. VENDIDA", font=f_hdr, fill=TEXT_LABEL, anchor="center"),
                cv.create_text(x_unit, 17, text="VALOR UNITÁRIO", font=f_hdr, fill=TEXT_LABEL, anchor="e"),
                cv.create_text(x_desc, 17, text="DESCONTO", font=f_hdr, fill=TEXT_LABEL, anchor="e"),
                cv.create_text(x_tot, 17, text="VALOR TOTAL", font=f_hdr, fill=TEXT_LABEL, anchor="e"),
                cv.create_line(0, hdr_h - 1, cw, hdr_h - 1, fill=BORDER_SUBTLE, width=1),
            )
            f_reg = _get_font(10.0)
            f_semi = _get_font(10.0, "semibold")
            f_tot = _get_font(10.5, "bold")
            cv._badge_refs = []
            row_ids = []
            y_cur = hdr_h
            for item in page_rows:
                ym = y_cur + row_h // 2
                nm_raw = str(item.get("nome") or "—")
                nm_show = nm_raw
                if tf_nm.measure(nm_show) > max_nm_w:
                    while len(nm_show) > 6 and tf_nm.measure(nm_show + "…") > max_nm_w:
                        nm_show = nm_show[:-1]
                    nm_show = nm_show.rstrip() + "…"
                id_n = cv.create_text(x_prod, ym, text=nm_show, font=f_bold, fill=TEXT_MAIN, anchor="w")
                b_img, _bw, _bh = self._get_cat_badge(str(item.get("categoria") or "Geral"))
                cv._badge_refs.append(b_img)
                id_c = cv.create_image(x_cat, ym, image=b_img, anchor="w")
                id_q = cv.create_text(x_qtd, ym, text=_fmt_qty(item.get("qtd") or 0.0), font=f_bold, fill=TEXT_MAIN, anchor="center")
                id_u = cv.create_text(x_unit, ym, text=format_brl(item.get("preco_unit") or 0.0), font=f_reg, fill=TEXT_LABEL, anchor="e")
                desc_val = float(item.get("desconto") or 0.0)
                id_d = cv.create_text(
                    x_desc,
                    ym,
                    text=format_brl(desc_val),
                    font=f_semi if desc_val > 0 else f_reg,
                    fill="#B45309" if desc_val > 0 else TEXT_MUTED,
                    anchor="e",
                )
                id_t = cv.create_text(x_tot, ym, text=format_brl(item.get("receita") or 0.0), font=f_bold, fill=TEXT_MAIN, anchor="e")
                y_cur += row_h
                id_ln = cv.create_line(0, y_cur, cw, y_cur, fill=DIVIDER_ROW, width=1)
                row_ids.append((id_n, id_c, id_q, id_u, id_d, id_t, id_ln, ym, y_cur, nm_raw))
                y_cur += 1

            sum_qty, sum_desc, sum_val = self._prod_tbl_totals
            ytm = y_cur + tot_h // 2
            tot_ids = (
                cv.create_text(x_prod, ytm, text="Total consolidado", font=f_tot, fill=TEXT_MAIN, anchor="w"),
                cv.create_text(x_qtd, ytm, text=_fmt_qty(sum_qty), font=f_tot, fill=TEXT_MAIN, anchor="center"),
                cv.create_text(x_desc, ytm, text=format_brl(sum_desc), font=f_tot, fill="#B45309" if sum_desc > 0 else TEXT_MAIN, anchor="e"),
                cv.create_text(x_tot, ytm, text=format_brl(sum_val), font=f_tot, fill=TEXT_MAIN, anchor="e"),
                ytm,
            )
            self._prod_tbl_items = {"hdr": hdr_ids, "rows": row_ids, "tot": tot_ids}
            new_h = y_cur + tot_h
            if getattr(self, "_prod_tbl_last_h", 0) != new_h:
                self._prod_tbl_last_h = new_h
                cv.configure(height=new_h)
        else:
            # Resize rápido apenas reposicionando coords (<0.2ms, sem delete/create)
            h_p, h_c, h_q, h_u, h_d, h_t, h_ln = tbl_items["hdr"]
            cv.coords(h_p, x_prod, 17)
            cv.coords(h_c, x_cat, 17)
            cv.coords(h_q, x_qtd, 17)
            cv.coords(h_u, x_unit, 17)
            cv.coords(h_d, x_desc, 17)
            cv.coords(h_t, x_tot, 17)
            cv.coords(h_ln, 0, hdr_h - 1, cw, hdr_h - 1)
            for id_n, id_c, id_q, id_u, id_d, id_t, id_ln, ym, yl, _nm_raw in tbl_items["rows"]:
                cv.coords(id_c, x_cat, ym)
                cv.coords(id_q, x_qtd, ym)
                cv.coords(id_u, x_unit, ym)
                cv.coords(id_d, x_desc, ym)
                cv.coords(id_t, x_tot, ym)
                cv.coords(id_ln, 0, yl, cw, yl)
            t_l, t_q, t_d, t_v, ytm = tbl_items["tot"]
            cv.coords(t_l, x_prod, ytm)
            cv.coords(t_q, x_qtd, ytm)
            cv.coords(t_d, x_desc, ytm)
            cv.coords(t_v, x_tot, ytm)

    def _render_products_table(self):
        self._filtered_products = self._compute_filtered_products()
        total_items = len(self._filtered_products)

        if total_items == 0:
            self._prod_page_rows = []
            self._prod_tbl_totals = (0.0, 0.0, 0.0)
            self._pag_bar.pack_forget()
            self._draw_products_table_canvas(data_changed=True)
            self._prod_card.configure(height=248)
            self._on_inner_configure()
            return

        total_pages = max(1, (total_items + self._PAGE_SIZE - 1) // self._PAGE_SIZE)
        if self._page > total_pages:
            self._page = total_pages
        if self._page < 1:
            self._page = 1

        start_i = (self._page - 1) * self._PAGE_SIZE
        page_rows = self._filtered_products[start_i : start_i + self._PAGE_SIZE]
        self._prod_page_rows = page_rows
        self._prod_tbl_totals = (
            sum(float(x.get("qtd") or 0.0) for x in self._filtered_products),
            sum(float(x.get("desconto") or 0.0) for x in self._filtered_products),
            sum(float(x.get("receita") or 0.0) for x in self._filtered_products),
        )
        self._draw_products_table_canvas(data_changed=True)

        # Paginação somente se houver mais de 1 página
        pag_extra_h = 0
        if total_pages > 1:
            self._pag_bar.pack(fill="x", padx=18, pady=(6, 6))
            self._lbl_pag.set_style(text=f"Mostrando {start_i + 1}–{min(start_i + self._PAGE_SIZE, total_items)} de {total_items} produtos • Página {self._page}/{total_pages}")
            pag_extra_h = 48
        else:
            self._pag_bar.pack_forget()

        # Altura total exata do FloatingCard de Produtos vendidos
        card_h = 132 + len(page_rows) * 53 + 50 + pag_extra_h + 24
        self._prod_card.configure(height=card_h)
        self._on_inner_configure()

    def _go_page(self, p: int):
        total_pages = max(1, (len(self._filtered_products) + self._PAGE_SIZE - 1) // self._PAGE_SIZE)
        p = max(1, min(total_pages, int(p)))
        if p != self._page:
            self._page = p
            self._render_products_table()
            self._cv.yview_moveto(0.35)

    # =========================================================================
    # EXPORTAÇÃO E IMPRESSÃO (preservado para botões do cabeçalho)
    # =========================================================================
    def export_csv(self):
        rows = [
            [
                str(p.get("nome") or ""),
                str(p.get("categoria") or ""),
                _fmt_qty(p.get("qtd") or 0.0),
                format_brl(p.get("preco_unit") or 0.0),
                format_brl(p.get("desconto") or 0.0),
                format_brl(p.get("receita") or 0.0),
            ]
            for p in self._filtered_products
        ]
        default_name = f"relatorio_produtos_vendidos_{datetime.date.today().strftime('%Y%m%d')}.csv"
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Exportar Relatório CSV",
            initialfile=default_name,
            defaultextension=".csv",
            filetypes=[("Planilha CSV", "*.csv")],
        )
        if not path:
            return
        headers = ["Produto", "Categoria", "Qtd. Vendida", "Valor Unitário", "Desconto", "Valor Total"]
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(headers)
            writer.writerows(rows)
        messagebox.showinfo("Exportar CSV", f"Relatório exportado com sucesso!\n\n{path}", parent=self.winfo_toplevel())

    def print_report(self):
        d = self._data or {}
        per = f"{_fmt_date_br(self._date_start)} a {_fmt_date_br(self._date_end)}" if self._date_start and self._date_end else "Todo o histórico"
        sum_qty = sum(float(x.get("qtd") or 0.0) for x in self._filtered_products)
        sum_desc = sum(float(x.get("desconto") or 0.0) for x in self._filtered_products)
        sum_val = sum(float(x.get("receita") or 0.0) for x in self._filtered_products)

        rows_html = []
        for p in self._filtered_products:
            rows_html.append(
                f"<tr>"
                f"<td><b>{p.get('nome', '')}</b></td>"
                f"<td><span class='pill'>{p.get('categoria', '')}</span></td>"
                f"<td style='text-align:center'><b>{_fmt_qty(p.get('qtd') or 0)}</b></td>"
                f"<td style='text-align:right'>{format_brl(p.get('preco_unit') or 0)}</td>"
                f"<td style='text-align:right'>{format_brl(p.get('desconto') or 0)}</td>"
                f"<td style='text-align:right'><b>{format_brl(p.get('receita') or 0)}</b></td>"
                f"</tr>"
            )

        html = f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>Relatório de Vendas — Pães Carioca</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #0F172A; margin: 28px; }}
  h1 {{ margin: 0 0 4px 0; font-size: 20px; }}
  .sub {{ color: #64748B; font-size: 12px; margin-bottom: 18px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 20px; }}
  .kpi {{ border: 1px solid #E2E8F0; border-radius: 10px; padding: 12px 14px; }}
  .kpi .t {{ font-size: 10px; font-weight: 700; color: #475569; }}
  .kpi .v {{ font-size: 18px; font-weight: 700; margin: 4px 0 2px; }}
  .kpi .s {{ font-size: 11px; color: #64748B; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 12px; }}
  th {{ text-align: left; font-size: 10px; color: #475569; padding: 8px; border-bottom: 1px solid #CBD5E1; }}
  td {{ padding: 9px 8px; border-bottom: 1px solid #EFECE4; }}
  .pill {{ background: #FAF8F4; border: 1px solid #DDD8CE; border-radius: 99px; padding: 2px 10px; font-size: 11px; }}
  tfoot td {{ border-top: 1px solid #CBD5E1; font-weight: 700; background: #FAF9F5; }}
</style></head><body>
  <h1>Relatório de Vendas — Gestão</h1>
  <div class="sub">Período: {per} • Gerado em {datetime.datetime.now().strftime('%d/%m/%Y %H:%M')}</div>
  <div class="kpis">
    <div class="kpi"><div class="t">FATURAMENTO DO PERÍODO</div><div class="v">{format_brl(d.get('faturamento_liquido', 0))}</div><div class="s">Vendas confirmadas</div></div>
    <div class="kpi"><div class="t">UNIDADES VENDIDAS</div><div class="v">{_fmt_qty(d.get('qtd_itens', 0))}</div><div class="s">Total de itens entregues</div></div>
    <div class="kpi"><div class="t">PEDIDOS REALIZADOS</div><div class="v">{_fmt_int(d.get('qtd_vendas', 0))}</div><div class="s">Atendimentos no período</div></div>
    <div class="kpi"><div class="t">TICKET MÉDIO</div><div class="v">{format_brl(d.get('ticket_medio', 0))}</div><div class="s">Média por pedido</div></div>
  </div>
  <table>
    <thead><tr>
      <th>PRODUTO</th><th>CATEGORIA</th><th style="text-align:center">QTD. VENDIDA</th><th style="text-align:right">VALOR UNITÁRIO</th><th style="text-align:right">DESCONTO</th><th style="text-align:right">VALOR TOTAL</th>
    </tr></thead>
    <tbody>{''.join(rows_html)}</tbody>
    <tfoot><tr>
      <td>Total consolidado</td><td></td><td style="text-align:center">{_fmt_qty(sum_qty)}</td><td></td><td style='text-align:right'>{format_brl(sum_desc)}</td><td style="text-align:right">{format_brl(sum_val)}</td>
    </tr></tfoot>
  </table>
  <script>window.onload = function(){{ window.print(); }};</script>
</body></html>"""
        tmp = os.path.join(tempfile.gettempdir(), "pdv_relatorio_gestao.html")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(html)
        try:
            os.startfile(tmp)
        except Exception as exc:
            messagebox.showinfo("Imprimir Relatório", f"Relatório salvo em:\n{tmp}\n({exc})", parent=self.winfo_toplevel())
