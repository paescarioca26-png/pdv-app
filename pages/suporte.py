"""
PDV - Ponto de Venda
Página: Central de Suporte Técnico
Permite registrar problemas por módulo e prioridade, filtrar mensagens,
atualizar status, registrar resoluções técnicas e exportar histórico em JSON.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

from PIL import Image, ImageTk

from components.page_header import HEADER_STYLE, StandardBackButton, get_header_font
from components.ui_primitives import (
    _CrispText,
    _FloatingCard,
    _LayeredPopupShadow,
    ViewportScroller,
    _clip_popup_rounded,
    _get_box_pil_cached,
    _get_floating_9slice_master,
    _set_win32_owner,
    create_modal_scrim,
)
from data.suporte_db import (
    MODULOS_SUPORTE,
    PRIORIDADES_SUPORTE,
    STATUS_SUPORTE,
    add_mensagem_suporte,
    delete_mensagem_suporte,
    exportar_suporte_json,
    get_all_mensagens,
    limpar_resolvidos_suporte,
    registrar_resolucao_suporte,
    update_mensagem_status,
)
from pages.area_admin import (
    _PillButton,
    _ThinScrollbar,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
)
from pages.cadastro_produtos import _RoundedEntry, _RoundedSelect, draw_h3slice_box

SCREEN_BG = "#F6F4ED"
GREEN_CTA = "#144D36"
GREEN_CTA_HOV = "#0F3D2B"


def _norm_q(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(s or "")) if unicodedata.category(c) != "Mn").lower()


def _badge_colors(kind: str, val: str) -> tuple[str, str, str]:
    """Retorna (bg_hex, border_hex, fg_hex) para os badges de módulo, prioridade e status."""
    v = str(val or "").strip()
    if kind == "modulo":
        return ("#EFF6FF", "#DBEAFE", "#1D4ED8")
    if kind == "prioridade":
        if v == "Urgente":
            return ("#FEE2E2", "#FECACA", "#B91C1C")
        if v == "Alta":
            return ("#FFEDD5", "#FED7AA", "#C2410C")
        if v == "Média":
            return ("#FEF9C3", "#FDE68A", "#A16207")
        return ("#F1F5F9", "#E2E8F0", "#475569")
    # status
    if v == "Resolvido":
        return ("#DCFCE7", "#BBF7D0", "#15803D")
    if v == "Em andamento":
        return ("#FEF3C7", "#FDE68A", "#B45309")
    return ("#FEE2E2", "#FECACA", "#B91C1C")


class _BadgesStrip(tk.Canvas):
    """Faixa única em Canvas para exibir os 3 badges (Módulo / Prioridade / Status) com apenas 1 HWND."""

    def __init__(self, parent, items: list[tuple[str, str, str, str]], outer_bg: str = "#FAF8F4"):
        h = 24
        gap = 6
        specs = []
        total_w = 0
        for idx, (txt, bg_hex, border_hex, fg_hex) in enumerate(items):
            s = str(txt or "")
            pw = max(56, len(s) * 7 + 22)
            specs.append((total_w, pw, s, bg_hex, border_hex, fg_hex))
            total_w += pw + (gap if idx < len(items) - 1 else 0)
        super().__init__(parent, width=max(1, total_w), height=h, bg=outer_bg, bd=0, highlightthickness=0)
        top_ref = self.winfo_toplevel()
        cache = getattr(top_ref, "_sup_pill_cache", None)
        if cache is None:
            cache = {}
            top_ref._sup_pill_cache = cache
        self._img_refs = []
        f_badge = _get_font(8.4, "bold")
        for x0, pw, s, bg_hex, border_hex, fg_hex in specs:
            ck = (pw, h, bg_hex, border_hex)
            img = cache.get(ck)
            if img is None:
                if len(cache) > 96:
                    cache.clear()
                img = _make_box_img(pw, h, 11, _hex_to_rgba(bg_hex), _hex_to_rgba(border_hex), border_px=1.0, master=top_ref)
                cache[ck] = img
            self._img_refs.append(img)
            self.create_image(x0, 0, image=img, anchor="nw")
            self.create_text(x0 + pw / 2.0, h / 2.0, text=s, font=f_badge, fill=fg_hex, anchor="center")


class _RoundedMultilineText(tk.Canvas):
    """Área de texto multilinha com borda arredondada nítida e placeholder."""

    def __init__(
        self,
        parent,
        placeholder: str = "",
        height: int = 116,
        radius: int = 8,
        bg_outer: str = "#FFFFFF",
    ):
        super().__init__(parent, width=10, height=height, bg=bg_outer, bd=0, highlightthickness=0)
        self._h = height
        self._radius = radius
        self._placeholder = placeholder
        self._focused = False
        self._is_ph = False
        self._last_w = 0
        top_ref = self.winfo_toplevel()
        shared_c = getattr(top_ref, "_cad_prod_h3_cache", None)
        if shared_c is None:
            shared_c = {}
            top_ref._cad_prod_h3_cache = shared_c
        self._box_cache = shared_c

        self._txt = tk.Text(
            self,
            font=_get_font(9.6),
            fg="#0B1B33",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            wrap="word",
            insertbackground=GREEN_CTA,
            undo=True,
        )
        self._txt.place(x=12, y=10, relwidth=1.0, width=-24, height=max(40, height - 20))

        self.bind("<Configure>", self._on_configure)
        self.bind("<Button-1>", lambda _e: self._txt.focus_set())
        self._txt.bind("<FocusIn>", self._on_focus_in)
        self._txt.bind("<FocusOut>", self._on_focus_out)
        self.set("")

    def _on_configure(self, event):
        if event.width >= 32 and event.width != self._last_w:
            self._last_w = event.width
            self._redraw(event.width)

    def _redraw(self, w: int | None = None):
        cw = int(w or self.winfo_width() or 0)
        if cw < 32:
            return
        b_col = GREEN_CTA if self._focused else "#CBD5E1"
        b_px = 1.5 if self._focused else 1.0
        draw_h3slice_box(
            self, cw, self._h, self._radius,
            (255, 255, 255, 255), _hex_to_rgba(b_col), b_px, self._box_cache,
        )

    def _on_focus_in(self, _=None):
        self._focused = True
        if self._is_ph:
            self._is_ph = False
            self._txt.configure(fg="#0B1B33")
            self._txt.delete("1.0", "end")
        self._redraw()

    def _on_focus_out(self, _=None):
        self._focused = False
        cur = self._txt.get("1.0", "end-1c").strip()
        if not cur and self._placeholder:
            self._is_ph = True
            self._txt.configure(fg="#94A3B8")
            self._txt.delete("1.0", "end")
            self._txt.insert("1.0", self._placeholder)
        self._redraw()

    def get(self) -> str:
        val = self._txt.get("1.0", "end-1c")
        if self._is_ph and val.strip() == self._placeholder.strip():
            return ""
        return val.strip()

    def set(self, value: str):
        val = str(value or "")
        self._txt.delete("1.0", "end")
        if not val and self._placeholder and not self._focused:
            self._is_ph = True
            self._txt.configure(fg="#94A3B8")
            self._txt.insert("1.0", self._placeholder)
        else:
            self._is_ph = False
            self._txt.configure(fg="#0B1B33")
            if val:
                self._txt.insert("1.0", val)


_TICKET_CORNER_CACHE: dict[tuple, tuple] = {}


def _get_ticket_corners(bg_fill: str, border_hex: str, radius: int, master):
    """Pré-renderiza os 4 cantos arredondados em PIL para resize instantâneo (estilo Home)."""
    top_ref = master.winfo_toplevel()
    key = (id(top_ref), bg_fill, border_hex, int(radius))
    cached = _TICKET_CORNER_CACHE.get(key)
    if cached is not None:
        return cached
    if len(_TICKET_CORNER_CACHE) > 24:
        _TICKET_CORNER_CACHE.clear()
    cs = max(10, int(radius) + 2)
    dim = cs * 2 + 8
    pil = _get_box_pil_cached(
        dim, dim, radius,
        _hex_to_rgba(bg_fill), _hex_to_rgba(border_hex), border_px=1.0,
    )
    res = (
        cs,
        ImageTk.PhotoImage(pil.crop((0, 0, cs, cs)), master=top_ref),
        ImageTk.PhotoImage(pil.crop((dim - cs, 0, dim, cs)), master=top_ref),
        ImageTk.PhotoImage(pil.crop((0, dim - cs, cs, dim)), master=top_ref),
        ImageTk.PhotoImage(pil.crop((dim - cs, dim - cs, dim, dim)), master=top_ref),
    )
    _TICKET_CORNER_CACHE[key] = res
    return res


class _SuporteKpiCard(tk.Canvas):
    """Card KPI em Canvas único (estilo Home): bordas arredondadas 14px + zero HWNDs filhos."""

    def __init__(self, parent, title: str, value_color: str = "#0B1B33", height: int = 90):
        super().__init__(parent, width=160, height=height, bg=SCREEN_BG, bd=0, highlightthickness=0)
        self._pad_x = 6
        self._pad_top = 4
        self._pad_bot = 8
        self._radius = 14
        self._alpha = 18
        self._last_size = (0, 0)
        self._drag_fast_mode = False
        self._hq_job = None

        self._slices = _get_floating_9slice_master(self._pad_x, self._pad_top, self._pad_bot, self._radius, self._alpha, SCREEN_BG)
        top_ref = self.winfo_toplevel()
        sh_key = (self._pad_x, self._pad_top, self._pad_bot, self._radius, self._alpha, SCREEN_BG)
        shared_corners = getattr(top_ref, "_fc_shared_corners", None)
        if shared_corners is None:
            shared_corners = {}
            top_ref._fc_shared_corners = shared_corners
        if sh_key not in shared_corners:
            shared_corners[sh_key] = {
                k: ImageTk.PhotoImage(self._slices[k], master=top_ref)
                for k in ("tl", "tr", "bl", "br")
            }
        self._corner_imgs = shared_corners[sh_key]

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

        tx = self._pad_x + 22
        self._id_title = self.create_text(tx, self._pad_top + 22, text=title, font=_get_font(9.2, "semibold"), fill="#475569", anchor="w")
        self._id_val = self.create_text(tx, self._pad_top + 52, text="0", font=_get_font(19.0, "bold"), fill=value_color, anchor="w")

        self.bind("<Configure>", self._on_configure)
        self.bind("<Destroy>", lambda _e: self._cancel_hq_job(), add="+")

    def set_style(self, text: str | None = None):
        if text is not None:
            self.itemconfigure(self._id_val, text=str(text))

    def _cancel_hq_job(self):
        if self._hq_job is not None:
            try:
                self.after_cancel(self._hq_job)
            except Exception:
                pass
            self._hq_job = None

    def _is_native_resizing(self) -> bool:
        try:
            return bool(getattr(self.winfo_toplevel(), "_in_native_resize", False))
        except Exception:
            return False

    def _upgrade_hq(self):
        self._hq_job = None
        if not self.winfo_exists():
            return
        if self._is_native_resizing():
            self._hq_job = self.after(60, self._upgrade_hq)
            return
        self.restore_shadow_chrome()

    def restore_shadow_chrome(self):
        self._cancel_hq_job()
        if not self.winfo_exists():
            return
        w = int(self.winfo_width() or 0)
        h = int(self.winfo_height() or 0)
        if w >= 48 and h >= 48 and (self._drag_fast_mode or (w, h) != self._last_size):
            self._last_size = (0, 0)
            self._paint_chrome(w, h, fast=False)

    def _on_configure(self, event):
        w, h = int(event.width or 0), int(event.height or 0)
        if w < 48 or h < 48 or (w, h) == self._last_size:
            return
        self._paint_chrome(w, h, fast=self._is_native_resizing())

    def _paint_chrome(self, w: int, h: int, fast: bool = False):
        self._last_size = (w, h)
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
        y_base_b = h - c_b
        for y_off, lid in self._bot_ids:
            yy = y_base_b + y_off
            self.coords(lid, c_l, yy, x_end, yy)
        for x_off, lid in self._left_ids:
            self.coords(lid, x_off, c_t, x_off, y_end)
        x_base_r = w - c_r
        for x_off, lid in self._right_ids:
            xx = x_base_r + x_off
            self.coords(lid, xx, c_t, xx, y_end)


class _TicketCard(tk.Canvas):
    """Sub-card arredondado (radius=10) em Canvas único (0 HWNDs filhos, estilo Home)."""

    def __init__(
        self,
        parent,
        msg: dict | None = None,
        empty_text: str | None = None,
        on_status_change=None,
        on_resolve=None,
        on_delete=None,
        bg_outer: str = "#FFFFFF",
        bg_fill: str = "#FAF8F4",
        border_hex: str = "#E2DDD3",
        radius: int = 10,
        init_width: int = 688,
    ):
        super().__init__(parent, width=max(260, int(init_width)), height=120, bg=bg_outer, bd=0, highlightthickness=0)
        self._bg_outer = bg_outer
        self._fill_hex = bg_fill
        self._border_hex = border_hex
        self._radius = int(radius)
        self._msg = msg
        self._empty_text = empty_text
        self._on_status_change = on_status_change
        self._on_resolve = on_resolve
        self._on_delete = on_delete
        self._last_w = 0
        self._cur_h = 120
        self._drag_fast_mode = False
        self._hq_job = None
        self._h_job = None
        self._badge_imgs: list[ImageTk.PhotoImage] = []
        self._btn_imgs: dict[str, ImageTk.PhotoImage] = {}
        self._st_popup: tk.Toplevel | None = None
        self._st_bind_id = None
        self._st_y = 0
        self._act_f = None  # mantido em None (sem HWNDs filhos)

        cs, tl, tr, bl, br = _get_ticket_corners(bg_fill, border_hex, self._radius, self)
        self._cs = cs
        self._c_imgs = (tl, tr, bl, br)

        # Camada de fundo arredondada (ou retângulo plano leve durante arraste)
        self._r_fast = self.create_rectangle(0, 0, 1, 1, fill=bg_fill, outline=border_hex, width=1, state="hidden")
        self._r_h = self.create_rectangle(0, 0, 1, 1, fill=bg_fill, outline="")
        self._r_v = self.create_rectangle(0, 0, 1, 1, fill=bg_fill, outline="")
        self._l_t = self.create_line(0, 0, 1, 0, fill=border_hex, width=1)
        self._l_b = self.create_line(0, 0, 1, 0, fill=border_hex, width=1)
        self._l_l = self.create_line(0, 0, 0, 1, fill=border_hex, width=1)
        self._l_r = self.create_line(0, 0, 0, 1, fill=border_hex, width=1)
        self._i_tl = self.create_image(0, 0, image=tl, anchor="nw")
        self._i_tr = self.create_image(0, 0, image=tr, anchor="nw")
        self._i_bl = self.create_image(0, 0, image=bl, anchor="nw")
        self._i_br = self.create_image(0, 0, image=br, anchor="nw")

        self._id_empty = None
        self._id_title = None
        self._id_sub = None
        self._badge_items: list[tuple[int, int, int]] = []  # (img_id, txt_id, pw)
        self._id_det = None
        self._id_res_rect = None
        self._id_res_txt = None
        self._id_div = None
        self._act_items: list[tuple[int, int, int, int]] = []  # (img_id, txt_id, x, w)
        self._st_caret_id = None

        if empty_text is not None:
            self._id_empty = self.create_text(344, 40, text=empty_text, font=_get_font(9.6), fill="#64748B", anchor="center")
        elif msg is not None:
            self._id_title = self.create_text(16, 15, text=msg.get("titulo") or "Sem título", font=_get_font(10.8, "bold"), fill="#0B1B33", anchor="nw")
            self._id_sub = self.create_text(
                16, 36,
                text=f"Relatado por: {msg.get('relator') or 'Operador'} • {msg.get('data_hora') or ''}",
                font=_get_font(8.8), fill="#64748B", anchor="nw",
            )
            top_ref = self.winfo_toplevel()
            cache = getattr(top_ref, "_sup_pill_cache", None)
            if cache is None:
                cache = {}
                top_ref._sup_pill_cache = cache
            f_badge = _get_font(8.4, "bold")
            bh = 24
            for kind, val in (
                ("modulo", msg.get("modulo") or "PDV / Caixa"),
                ("prioridade", msg.get("prioridade") or "Média"),
                ("status", msg.get("status") or "Aberto"),
            ):
                s = str(val or "")
                bg_h, bd_h, fg_h = _badge_colors(kind, s)
                pw = max(56, len(s) * 7 + 22)
                ck = (pw, bh, bg_h, bd_h)
                img = cache.get(ck)
                if img is None:
                    if len(cache) > 96:
                        cache.clear()
                    img = _make_box_img(pw, bh, 11, _hex_to_rgba(bg_h), _hex_to_rgba(bd_h), border_px=1.0, master=top_ref)
                    cache[ck] = img
                self._badge_imgs.append(img)
                iid = self.create_image(0, 15, image=img, anchor="nw")
                tid = self.create_text(0, 15 + bh / 2.0, text=s, font=f_badge, fill=fg_h, anchor="center")
                self._badge_items.append((iid, tid, pw))

            self._id_det = self.create_text(
                16, 62,
                text=msg.get("detalhes") or "",
                font=_get_font(9.5), fill="#1E293B", anchor="nw",
                width=max(240, int(init_width) - 32),
            )
            res_txt = str(msg.get("resolucao") or "").strip()
            if res_txt:
                self._id_res_rect = self.create_rectangle(16, 100, 300, 130, fill="#F0FDF4", outline="#BBF7D0", width=1)
                self._id_res_txt = self.create_text(
                    26, 108,
                    text=f"Resolução: {res_txt}",
                    font=_get_font(9.0, "semibold"), fill="#15803D", anchor="nw",
                    width=max(220, int(init_width) - 52),
                )
            self._id_div = self.create_line(16, 130, 300, 130, fill="#E5E0D5", width=1)

            # 3 controles inferiores desenhados no próprio Canvas (0 HWNDs extras!)
            btn_cache = getattr(top_ref, "_sup_act_btn_cache", None)
            if btn_cache is None:
                btn_cache = {}
                top_ref._sup_act_btn_cache = btn_cache

            def _get_btn_img(bw: int, fill_h: str, bd_h: str):
                k = (bw, 34, 8, fill_h, bd_h)
                im = btn_cache.get(k)
                if im is None:
                    if len(btn_cache) > 48:
                        btn_cache.clear()
                    im = _make_box_img(bw, 34, 8, _hex_to_rgba(fill_h), _hex_to_rgba(bd_h), border_px=1.0, master=top_ref)
                    btn_cache[k] = im
                return im

            from pages.cadastro_produtos import _make_caret_icon
            caret_down = getattr(top_ref, "_sup_caret_down", None)
            if caret_down is None:
                caret_down = _make_caret_icon("down", (11, 6), color=(71, 85, 105, 255), master=top_ref)
                top_ref._sup_caret_down = caret_down
            self._caret_img = caret_down

            cur_st = str(msg.get("status") or "Aberto")
            self._btn_imgs["st_n"] = _get_btn_img(164, "#FFFFFF", "#CBD5E1")
            self._btn_imgs["st_h"] = _get_btn_img(164, "#FFFFFF", "#94A3B8")
            self._btn_imgs["res_n"] = _get_btn_img(142, "#FFFFFF", "#CBD5E1")
            self._btn_imgs["res_h"] = _get_btn_img(142, "#F1F5F9", "#CBD5E1")
            self._btn_imgs["del_n"] = _get_btn_img(72, "#FFF5F5", "#FECACA")
            self._btn_imgs["del_h"] = _get_btn_img(72, "#FEE2E2", "#FECACA")

            x_st = 16
            iid_st = self.create_image(x_st, 0, image=self._btn_imgs["st_n"], anchor="nw", tags=("btn_st",))
            tid_st = self.create_text(x_st + 13, 0, text=cur_st, font=_get_font(9.5), fill="#0B1B33", anchor="w", tags=("btn_st",))
            self._st_caret_id = self.create_image(x_st + 164 - 14, 0, image=caret_down, anchor="e", tags=("btn_st",))
            self._act_items.append((iid_st, tid_st, x_st, 164))

            x_res = x_st + 164 + 10
            iid_res = self.create_image(x_res, 0, image=self._btn_imgs["res_n"], anchor="nw", tags=("btn_res",))
            tid_res = self.create_text(x_res + 71, 0, text="Registrar resolução", font=_get_font(9.0, "semibold"), fill="#0F172A", anchor="center", tags=("btn_res",))
            self._act_items.append((iid_res, tid_res, x_res, 142))

            x_del = x_res + 142 + 10
            iid_del = self.create_image(x_del, 0, image=self._btn_imgs["del_n"], anchor="nw", tags=("btn_del",))
            tid_del = self.create_text(x_del + 36, 0, text="Excluir", font=_get_font(9.0, "semibold"), fill="#DC2626", anchor="center", tags=("btn_del",))
            self._act_items.append((iid_del, tid_del, x_del, 72))

            for tag, iid, key_pfx, cmd in (
                ("btn_st", iid_st, "st", self._toggle_status_popup),
                ("btn_res", iid_res, "res", lambda _e=None: self._on_resolve(self._msg) if self._on_resolve else None),
                ("btn_del", iid_del, "del", lambda _e=None: self._on_delete(self._msg) if self._on_delete else None),
            ):
                self.tag_bind(tag, "<Enter>", lambda _e, i=iid, kp=key_pfx: (self.itemconfigure(i, image=self._btn_imgs[f"{kp}_h"]), self.configure(cursor="hand2")))
                self.tag_bind(tag, "<Leave>", lambda _e, i=iid, kp=key_pfx: (self.itemconfigure(i, image=self._btn_imgs[f"{kp}_n"]), self.configure(cursor="")))
                self.tag_bind(tag, "<Button-1>", cmd)

        self.bind("<Configure>", self._on_cfg)
        self.bind("<Destroy>", lambda _e: (self._cancel_timers(), self.close_status_popup()), add="+")
        self._relayout(max(260, int(init_width)), fast=False)

    def close_status_popup(self):
        if self._st_bind_id is not None:
            try:
                self.winfo_toplevel().unbind("<Button-1>", self._st_bind_id)
            except Exception:
                pass
            self._st_bind_id = None
        if self._st_popup is not None:
            sh = getattr(self._st_popup, "_layered_shadow", None)
            if sh is not None:
                sh.destroy()
            try:
                if self._st_popup.winfo_exists():
                    self._st_popup.destroy()
            except Exception:
                pass
            self._st_popup = None

    def _toggle_status_popup(self, _e=None):
        if self._st_popup is not None:
            self.close_status_popup()
            return
        if not self._msg:
            return
        top = self.winfo_toplevel()
        top.update_idletasks()
        px = self.winfo_rootx() + 16
        py = self.winfo_rooty() + self._st_y + 38
        pw = 164
        ph = len(STATUS_SUPORTE) * 34 + 12

        pop = tk.Toplevel(top)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.configure(bg="#FFFFFF")
        _set_win32_owner(pop, top)
        sh = _LayeredPopupShadow(pop, top)
        pop._layered_shadow = sh
        self._st_popup = pop

        box = tk.Frame(pop, bg="#FFFFFF", bd=0, highlightthickness=1, highlightbackground="#E2E8F0")
        box.pack(fill="both", expand=True)
        tk.Frame(box, bg="#FFFFFF", height=6).pack(fill="x")
        cur_st = str(self._msg.get("status") or "Aberto")
        for st_val in STATUS_SUPORTE:
            sel = (st_val == cur_st)
            row = tk.Frame(box, bg="#ECFDF5" if sel else "#FFFFFF", height=34, cursor="hand2")
            row.pack(fill="x", padx=4)
            row.pack_propagate(False)
            lbl = tk.Label(
                row,
                text=st_val,
                font=_get_font(9.4, "semibold" if sel else "normal"),
                fg=GREEN_CTA if sel else "#0B1B33",
                bg=row["bg"],
                anchor="w",
                padx=10,
                cursor="hand2",
            )
            lbl.pack(fill="both", expand=True)
            def _pick(_ev=None, v=st_val):
                mid = self._msg.get("id")
                self.close_status_popup()
                if self._on_status_change:
                    self._on_status_change(mid, v)
            for wd in (row, lbl):
                wd.bind("<Enter>", lambda _ev, r=row, l=lbl, s=sel: (r.configure(bg="#ECFDF5" if s else "#F1F5F9"), l.configure(bg="#ECFDF5" if s else "#F1F5F9")))
                wd.bind("<Leave>", lambda _ev, r=row, l=lbl, s=sel: (r.configure(bg="#ECFDF5" if s else "#FFFFFF"), l.configure(bg="#ECFDF5" if s else "#FFFFFF")))
                wd.bind("<Button-1>", _pick)

        from components.ui_primitives import present_rounded_popup
        present_rounded_popup(pop, top, px, py, pw, ph, radius=10, shadow=sh, focus_pop=False)

        def _outside(ev):
            try:
                if self._st_popup is None or not self._st_popup.winfo_exists():
                    return
                rx, ry = self._st_popup.winfo_rootx(), self._st_popup.winfo_rooty()
                if not (rx <= ev.x_root <= rx + pw and ry <= ev.y_root <= ry + ph):
                    sx, sy = self.winfo_rootx() + 16, self.winfo_rooty() + self._st_y
                    if not (sx <= ev.x_root <= sx + 164 and sy <= ev.y_root <= sy + 34):
                        self.close_status_popup()
            except Exception:
                pass
        self._st_bind_id = top.bind("<Button-1>", _outside, add="+")

    def _cancel_timers(self):
        self._cancel_h_job()
        self._cancel_hq_job()

    def _cancel_h_job(self):
        if self._h_job is not None:
            try:
                self.after_cancel(self._h_job)
            except Exception:
                pass
            self._h_job = None

    def _cancel_hq_job(self):
        if self._hq_job is not None:
            try:
                self.after_cancel(self._hq_job)
            except Exception:
                pass
            self._hq_job = None

    def _is_native_resizing(self) -> bool:
        try:
            return bool(getattr(self.winfo_toplevel(), "_in_native_resize", False))
        except Exception:
            return False

    def _upgrade_hq(self):
        self._hq_job = None
        if not self.winfo_exists():
            return
        if self._is_native_resizing():
            self._hq_job = self.after(60, self._upgrade_hq)
            return
        self.restore_shadow_chrome()

    def restore_shadow_chrome(self):
        self._cancel_hq_job()
        if not self.winfo_exists():
            return
        w = int(self.winfo_width() or self._last_w or 0)
        if w >= 120:
            self._relayout(w, fast=False)

    def _sync_height(self):
        self._cancel_h_job()
        w = int(self.winfo_width() or self._last_w or 0)
        if w >= 120:
            self._relayout(w, fast=self._is_native_resizing())

    def _on_cfg(self, event):
        w = int(event.width or 0)
        if w < 120 or w == self._last_w:
            return
        self._relayout(w, fast=self._is_native_resizing())

    def _relayout(self, w: int, fast: bool = False):
        self._last_w = w
        if self._id_empty is not None:
            h = 76
            self.coords(self._id_empty, w / 2.0, h / 2.0)
            if h != self._cur_h:
                self._cur_h = h
                self.configure(height=h)
            self._paint_chrome(w, h, fast=fast)
            return

        # 1. Badges à direita do cabeçalho
        gap = 6
        total_bw = sum(pw for _, _, pw in self._badge_items) + gap * max(0, len(self._badge_items) - 1)
        bx = max(200, w - 16 - total_bw)
        for iid, tid, pw in self._badge_items:
            self.coords(iid, bx, 14)
            self.coords(tid, bx + pw / 2.0, 26.0)
            bx += pw + gap

        if fast:
            # Durante arraste lateral: mantém altura estável e reposiciona somente a borda e badges (<0.05ms)
            self._paint_chrome(w, self._cur_h, fast=True)
            return

        # 2. Corpo da mensagem com quebra automática no Canvas (zero cascade de Label)
        wrap_w = max(220, w - 32)
        y = 62
        if self._id_det is not None:
            self.itemconfigure(self._id_det, width=wrap_w)
            self.coords(self._id_det, 16, y)
            bb = self.bbox(self._id_det)
            det_h = max(18, (bb[3] - bb[1]) if bb else 20)
            y += det_h + 10

        # 3. Bloco de resolução (quando existir)
        if self._id_res_txt is not None and self._id_res_rect is not None:
            res_wrap = max(200, w - 52)
            self.itemconfigure(self._id_res_txt, width=res_wrap)
            self.coords(self._id_res_txt, 26, y + 7)
            rbb = self.bbox(self._id_res_txt)
            rh = max(18, (rbb[3] - rbb[1]) if rbb else 20)
            box_h = rh + 14
            self.coords(self._id_res_rect, 16, y, max(40, w - 16), y + box_h)
            y += box_h + 10

        # 4. Divisória + barra de ações inferior desenhada no Canvas
        if self._id_div is not None:
            self.coords(self._id_div, 16, y, max(40, w - 16), y)
        y += 11
        self._st_y = y
        if self._act_items:
            iid_st, tid_st, x_st, _ = self._act_items[0]
            self.coords(iid_st, x_st, y)
            self.coords(tid_st, x_st + 13, y + 16.5)
            if self._st_caret_id is not None:
                self.coords(self._st_caret_id, x_st + 164 - 14, y + 17.0)
            for iid_b, tid_b, x_b, bw_b in self._act_items[1:]:
                self.coords(iid_b, x_b, y)
                self.coords(tid_b, x_b + bw_b / 2.0, y + 15.5)

        h = y + 34 + 14
        if h != self._cur_h:
            self._cur_h = h
            self.configure(height=h)
        self._paint_chrome(w, h, fast=False)

    def _paint_chrome(self, w: int, h: int, fast: bool = False):
        cs = self._cs
        self.coords(self._r_h, cs, 1, max(cs + 1, w - cs), max(2, h - 1))
        self.coords(self._r_v, 1, cs, max(2, w - 1), max(cs + 1, h - cs))
        self.coords(self._l_t, cs, 0, max(cs + 1, w - cs), 0)
        self.coords(self._l_b, cs, h - 1, max(cs + 1, w - cs), h - 1)
        self.coords(self._l_l, 0, cs, 0, max(cs + 1, h - cs))
        self.coords(self._l_r, w - 1, cs, w - 1, max(cs + 1, h - cs))
        self.coords(self._i_tl, 0, 0)
        self.coords(self._i_tr, w - cs, 0)
        self.coords(self._i_bl, 0, h - cs)
        self.coords(self._i_br, w - cs, h - cs)
        if fast:
            self._cancel_hq_job()
            self._hq_job = self.after(60, self._upgrade_hq)


class SuportePage(tk.Frame):
    """Central de Suporte Técnico — registro e gestão de ocorrências."""

    def __init__(self, parent, navigate_callback=None, app=None, **kw):
        kw.pop("fg_color", None)
        kw.pop("corner_radius", None)
        super().__init__(parent, bg=SCREEN_BG, bd=0, highlightthickness=0, **kw)
        self._nav = navigate_callback or (lambda _: None)
        self._app = app
        self._return_to = "home"
        self._active_modal = None
        self._active_scrim = None
        self._all_msgs: list[dict] = []
        self._filter_q = ""
        self._filter_status = "Todos os status"
        self._filter_prio = "Todas prioridades"
        self._sync_h_job = None
        self._loaded_once = False
        self._ticket_cards: list[_TicketCard] = []
        self._wrap_labels: list[tuple[tk.Label, int]] = []

        self._build_ui()
        # Evita carga duplicada na primeira abertura quando navigate("suporte") chama refresh_data()
        self.after_idle(lambda: None if (self._loaded_once or not self.winfo_exists()) else self.refresh_data())

    def set_return_to(self, page_id: str):
        self._return_to = page_id or "home"

    def _on_voltar(self):
        self.close_active_popups()
        self._nav(getattr(self, "_return_to", "home") or "home")

    def close_active_popups(self) -> bool:
        closed = False
        for tc in list(getattr(self, "_ticket_cards", [])):
            try:
                if tc.winfo_exists() and hasattr(tc, "close_status_popup"):
                    if tc._st_popup is not None:
                        tc.close_status_popup()
                        closed = True
            except Exception:
                pass
        for sel in list(getattr(_RoundedSelect, "_instances", [])):
            try:
                if sel.winfo_exists() and sel._popup is not None:
                    sel.close_popup()
                    closed = True
            except Exception:
                pass
        for fn_name in ("_modal_close_fn",):
            fn = getattr(self, fn_name, None)
            if callable(fn):
                try:
                    fn()
                    closed = True
                except Exception:
                    pass
        return closed

    def _build_ui(self):
        # ── Cabeçalho Padrão ─────────────────────────────────────────────────
        hdr = tk.Frame(self, bg=HEADER_STYLE["bg"], height=HEADER_STYLE["height"])
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)

        self.btn_voltar = StandardBackButton(hdr, command=self._on_voltar)
        self.btn_voltar.pack(side="left", fill="y")

        tk.Label(
            hdr,
            text="Central de Suporte Técnico",
            font=get_header_font(14.0, "semibold"),
            fg=HEADER_STYLE["title_fg"],
            bg=HEADER_STYLE["bg"],
            bd=0,
        ).pack(side="left", padx=18)

        tk.Frame(self, bg=HEADER_STYLE["divider"], height=1).pack(side="top", fill="x")

        # ── Área Principal Rolável ───────────────────────────────────────────
        scroll_wrap = tk.Frame(self, bg=SCREEN_BG)
        scroll_wrap.pack(fill="both", expand=True)

        self._cv = ViewportScroller(scroll_wrap, bg=SCREEN_BG)
        self._vbar = _ThinScrollbar(scroll_wrap, command=self._cv.yview, bg=SCREEN_BG, width=10)
        self._cv.configure(yscrollcommand=self._on_yscroll)
        self._cv.pack(side="left", fill="both", expand=True)
        self._vbar.pack(side="right", fill="y", padx=(0, 4))

        self._body = self._cv.body
        self._mw_bind_id = None

        def _mw(e):
            if hasattr(self, "_cv") and self._cv.winfo_exists():
                if self._cv.scroll_wheel(e, step_scale=0.48, sync_idle=False):
                    return "break"

        def _attach_mw(_e=None):
            if self._mw_bind_id is not None:
                return
            def _global_mw(ev):
                try:
                    if not self.winfo_exists() or not self._cv.winfo_exists() or not self._cv.winfo_viewable():
                        return
                    for sel in list(getattr(_RoundedSelect, "_instances", [])):
                        if sel.winfo_exists() and sel._popup is not None and sel._popup.winfo_exists():
                            return
                    rx, ry = self._cv.winfo_rootx(), self._cv.winfo_rooty()
                    rw, rh = self._cv.winfo_width(), self._cv.winfo_height()
                    ex, ey = getattr(ev, "x_root", -1), getattr(ev, "y_root", -1)
                    if rx <= ex <= rx + rw and ry <= ey <= ry + rh:
                        if self._cv.scroll_wheel(ev, step_scale=0.48, sync_idle=False):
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

        wrap = tk.Frame(self._body, bg=SCREEN_BG)
        wrap.pack(fill="both", expand=True, padx=18, pady=(14, 22))
        wrap.bind("<MouseWheel>", _mw)

        # ── ROW 1: 4 Cards KPI ───────────────────────────────────────────────
        kpi_row = tk.Frame(wrap, bg=SCREEN_BG)
        kpi_row.pack(fill="x", pady=(0, 10))
        for i in range(4):
            kpi_row.columnconfigure(i, weight=1, uniform="sup_kpi")

        self._kpi_vals: dict[str, _SuporteKpiCard] = {}
        kpi_specs = [
            ("total", "Total de mensagens", "#0B1B33"),
            ("abertos", "Abertos", "#0B1B33"),
            ("andamento", "Em andamento", "#0B1B33"),
            ("resolvidos", "Resolvidos", "#0B1B33"),
        ]
        for idx, (key_k, title_k, col_k) in enumerate(kpi_specs):
            kc = _SuporteKpiCard(kpi_row, title=title_k, value_color=col_k, height=90)
            kc.grid(row=0, column=idx, sticky="nsew")
            self._kpi_vals[key_k] = kc

        # ── ROW 2: Coluna Esquerda (Registrar problema) + Direita (Mensagens) ─
        main_row = tk.Frame(wrap, bg=SCREEN_BG)
        main_row.pack(fill="x", pady=(2, 0))
        main_row.columnconfigure(0, weight=34, uniform="sup_cols")
        main_row.columnconfigure(1, weight=66, uniform="sup_cols")

        # ── Card Esquerdo: Registrar problema ────────────────────────────────
        self._left_card = _FloatingCard(main_row, pad_x=6, pad_top=4, pad_bot=10, radius=14, alpha=20, screen_bg=SCREEN_BG)
        self._left_card.configure(height=474)
        self._left_card.grid(row=0, column=0, sticky="new")
        lin = self._left_card.body

        l_hdr = tk.Frame(lin, bg="#FFFFFF")
        l_hdr.pack(fill="x", padx=20, pady=(12, 8))
        _CrispText(l_hdr, text="Registrar problema", font=_get_font(12.2, "bold"), fg="#0F172A", bg="#FFFFFF").pack(anchor="w")
        tk.Frame(lin, bg="#EEF2F6", height=1).pack(fill="x", padx=20, pady=(0, 10))

        form = tk.Frame(lin, bg="#FFFFFF")
        form.pack(fill="both", expand=True, padx=20, pady=(0, 14))

        _CrispText(form, text="Título do problema *", font=_get_font(9.2, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        self._inp_titulo = _RoundedEntry(
            form,
            placeholder="Ex.: Impressora térmica pulando linha",
            height=38,
            radius=8,
            bg_outer="#FFFFFF",
        )
        self._inp_titulo.pack(fill="x", pady=(0, 8))

        row_mp = tk.Frame(form, bg="#FFFFFF")
        row_mp.pack(fill="x", pady=(0, 8))
        row_mp.columnconfigure(0, weight=1, uniform="sup_mp")
        row_mp.columnconfigure(1, weight=1, uniform="sup_mp")

        c_mod = tk.Frame(row_mp, bg="#FFFFFF")
        c_mod.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        _CrispText(c_mod, text="Módulo", font=_get_font(9.2, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        self._sel_modulo = _RoundedSelect(
            c_mod,
            options=[(m, m) for m in MODULOS_SUPORTE],
            selected_key="PDV / Caixa",
            height=38,
            radius=8,
            bg_outer="#FFFFFF",
        )
        self._sel_modulo.pack(fill="x")

        c_pri = tk.Frame(row_mp, bg="#FFFFFF")
        c_pri.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        _CrispText(c_pri, text="Prioridade", font=_get_font(9.2, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        self._sel_prio = _RoundedSelect(
            c_pri,
            options=[(p, p) for p in PRIORIDADES_SUPORTE],
            selected_key="Média",
            height=38,
            radius=8,
            bg_outer="#FFFFFF",
        )
        self._sel_prio.pack(fill="x")

        _CrispText(form, text="Quem relatou", font=_get_font(9.2, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        self._inp_relator = _RoundedEntry(
            form,
            placeholder="Ex.: Balcão / Gabriel",
            height=38,
            radius=8,
            bg_outer="#FFFFFF",
        )
        self._inp_relator.pack(fill="x", pady=(0, 8))

        _CrispText(form, text="Mensagem / Detalhes do problema *", font=_get_font(9.2, "semibold"), fg="#334155", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
        self._inp_detalhes = _RoundedMultilineText(
            form,
            placeholder="Descreva o que aconteceu, em qual tela e como reproduzir...",
            height=90,
            radius=8,
            bg_outer="#FFFFFF",
        )
        self._inp_detalhes.pack(fill="x", pady=(0, 12))

        self._btn_salvar = _PillButton(
            form,
            text="Salvar na fila de suporte",
            font=_get_font(9.8, "bold"),
            fg="#FFFFFF",
            bg_hex=GREEN_CTA,
            hover_hex=GREEN_CTA_HOV,
            parent_bg="#FFFFFF",
            radius=8,
            height=40,
            padx=16,
            command=self._on_save_ticket,
            stretch=True,
        )
        self._btn_salvar.pack(fill="x")

        # ── Card Direito: Mensagens de problemas ─────────────────────────────
        self._right_card = _FloatingCard(main_row, pad_x=6, pad_top=4, pad_bot=10, radius=14, alpha=20, screen_bg=SCREEN_BG)
        self._right_card.configure(height=474)
        self._right_card.grid(row=0, column=1, sticky="new")
        rin = self._right_card.body

        r_hdr_cv = tk.Canvas(rin, height=58, bg="#FFFFFF", bd=0, highlightthickness=0)
        r_hdr_cv.pack(fill="x", padx=20, pady=(4, 12))
        r_hdr_cv.create_text(0, 26, text="Mensagens de problemas", font=_get_font(12.2, "bold"), fill="#0F172A", anchor="w")
        r_div_id = r_hdr_cv.create_line(0, 56, 400, 56, fill="#EEF2F6", width=1)

        top_ref_h = self.winfo_toplevel()
        hdr_btn_cache = getattr(top_ref_h, "_sup_act_btn_cache", None)
        if hdr_btn_cache is None:
            hdr_btn_cache = {}
            top_ref_h._sup_act_btn_cache = hdr_btn_cache

        def _hdr_btn_img(bw: int, fill_h: str):
            k = (bw, 34, 8, fill_h, "#CBD5E1")
            im = hdr_btn_cache.get(k)
            if im is None:
                im = _make_box_img(bw, 34, 8, _hex_to_rgba(fill_h), _hex_to_rgba("#CBD5E1"), border_px=1.0, master=top_ref_h)
                hdr_btn_cache[k] = im
            return im

        img_exp_n = _hdr_btn_img(116, "#FFFFFF")
        img_exp_h = _hdr_btn_img(116, "#F1F5F9")
        img_clr_n = _hdr_btn_img(136, "#FFFFFF")
        img_clr_h = _hdr_btn_img(136, "#F1F5F9")
        r_hdr_cv._imgs = (img_exp_n, img_exp_h, img_clr_n, img_clr_h)

        id_exp_img = r_hdr_cv.create_image(0, 9, image=img_exp_n, anchor="nw", tags=("hdr_exp",))
        id_exp_txt = r_hdr_cv.create_text(0, 25, text="Exportar JSON", font=_get_font(9.0, "semibold"), fill="#0F172A", anchor="center", tags=("hdr_exp",))
        id_clr_img = r_hdr_cv.create_image(0, 9, image=img_clr_n, anchor="nw", tags=("hdr_clr",))
        id_clr_txt = r_hdr_cv.create_text(0, 25, text="Limpar resolvidos", font=_get_font(9.0, "semibold"), fill="#0F172A", anchor="center", tags=("hdr_clr",))

        r_hdr_cv.tag_bind("hdr_exp", "<Enter>", lambda _e: (r_hdr_cv.itemconfigure(id_exp_img, image=img_exp_h), r_hdr_cv.configure(cursor="hand2")))
        r_hdr_cv.tag_bind("hdr_exp", "<Leave>", lambda _e: (r_hdr_cv.itemconfigure(id_exp_img, image=img_exp_n), r_hdr_cv.configure(cursor="")))
        r_hdr_cv.tag_bind("hdr_exp", "<Button-1>", lambda _e: self._on_export_json())

        r_hdr_cv.tag_bind("hdr_clr", "<Enter>", lambda _e: (r_hdr_cv.itemconfigure(id_clr_img, image=img_clr_h), r_hdr_cv.configure(cursor="hand2")))
        r_hdr_cv.tag_bind("hdr_clr", "<Leave>", lambda _e: (r_hdr_cv.itemconfigure(id_clr_img, image=img_clr_n), r_hdr_cv.configure(cursor="")))
        r_hdr_cv.tag_bind("hdr_clr", "<Button-1>", lambda _e: self._on_clear_resolved())

        r_hdr_last_w = [0]

        def _on_rhdr_cfg(ev):
            cw = int(ev.width or 0)
            if cw < 120 or cw == r_hdr_last_w[0]:
                return
            r_hdr_last_w[0] = cw
            r_hdr_cv.coords(r_div_id, 0, 56, cw, 56)
            x_clr = max(180, cw - 136)
            x_exp = max(60, x_clr - 8 - 116)
            r_hdr_cv.coords(id_exp_img, x_exp, 9)
            r_hdr_cv.coords(id_exp_txt, x_exp + 58, 25)
            r_hdr_cv.coords(id_clr_img, x_clr, 9)
            r_hdr_cv.coords(id_clr_txt, x_clr + 68, 25)

        r_hdr_cv.bind("<Configure>", _on_rhdr_cfg)

        # Barra de busca + filtros Status e Prioridade
        flt_row = tk.Frame(rin, bg="#FFFFFF")
        flt_row.pack(fill="x", padx=20, pady=(0, 12))
        flt_row.columnconfigure(0, weight=52, uniform="sup_flt")
        flt_row.columnconfigure(1, weight=24, uniform="sup_flt")
        flt_row.columnconfigure(2, weight=24, uniform="sup_flt")

        self._inp_busca = _RoundedEntry(
            flt_row,
            placeholder="Buscar problema, módulo ou relato...",
            height=38,
            radius=8,
            bg_outer="#FFFFFF",
            on_change=self._on_search_change,
        )
        self._inp_busca.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self._sel_flt_status = _RoundedSelect(
            flt_row,
            options=[("Todos os status", "Todos os status")] + [(s, s) for s in STATUS_SUPORTE],
            selected_key="Todos os status",
            height=38,
            radius=8,
            bg_outer="#FFFFFF",
            on_change=self._on_filter_status_change,
        )
        self._sel_flt_status.grid(row=0, column=1, sticky="ew", padx=(0, 8))

        self._sel_flt_prio = _RoundedSelect(
            flt_row,
            options=[("Todas prioridades", "Todas prioridades")] + [(p, p) for p in PRIORIDADES_SUPORTE],
            selected_key="Todas prioridades",
            height=38,
            radius=8,
            bg_outer="#FFFFFF",
            on_change=self._on_filter_prio_change,
        )
        self._sel_flt_prio.grid(row=0, column=2, sticky="ew")

        self._list_wrap = tk.Frame(rin, bg="#FFFFFF")
        self._list_wrap.pack(fill="x", padx=20, pady=(0, 14))
        self._list_wrap.bind("<Configure>", self._on_list_wrap_cfg)

    def _on_yscroll(self, lo, hi):
        if hasattr(self, "_vbar") and self._vbar.winfo_exists():
            self._vbar.set(lo, hi)

    def _is_dragging(self) -> bool:
        try:
            return bool(getattr(self.winfo_toplevel(), "_in_native_resize", False))
        except Exception:
            return False

    def _on_list_wrap_cfg(self, _e=None):
        if self._is_dragging() or getattr(self._list_wrap, "_in_sync_batch", False):
            return
        self._schedule_right_card_height()

    def _schedule_right_card_height(self):
        if self._is_dragging() or getattr(self._list_wrap, "_in_sync_batch", False):
            return
        if self._sync_h_job is None:
            try:
                self._sync_h_job = self.after_idle(self._sync_right_card_height)
            except Exception:
                self._sync_right_card_height()

    def _cancel_sync_h_job(self):
        if self._sync_h_job is not None:
            try:
                self.after_cancel(self._sync_h_job)
            except Exception:
                pass
            self._sync_h_job = None

    def _sync_right_card_height(self, skip_idle: bool = False):
        self._cancel_sync_h_job()
        if not self.winfo_exists() or not self._right_card.winfo_exists():
            return
        if not skip_idle:
            self.update_idletasks()
        rin_req = int(self._right_card.body.winfo_reqheight() or 0)
        pad_tot = (
            int(getattr(self._right_card, "_pad_top", 4))
            + int(getattr(self._right_card, "_pad_bot", 10))
            + 2 * int(getattr(self._right_card, "_body_inset", 6))
        )
        target_h = max(474, rin_req + pad_tot + 4)
        try:
            cur_h = int(float(self._right_card.cget("height") or 0))
        except Exception:
            cur_h = 0
        if abs(cur_h - target_h) >= 2:
            self._right_card.configure(height=target_h)
        if hasattr(self, "_cv") and self._cv.winfo_exists():
            self._cv.refresh_scrollregion()

    def force_immediate_responsive_layout(self, w: int | None = None, h: int | None = None, fast_only: bool = False):
        """Sincroniza viewport, cards e alturas no mesmo padrão fluido da página inicial."""
        try:
            if fast_only:
                if hasattr(self, "_cv") and self._cv.winfo_exists():
                    self._cv.refresh_scrollregion()
                return
            self._cancel_sync_h_job()
            # Restaura bordas arredondadas dos cards KPI, cards principais e cards de ticket
            for kc in self._kpi_vals.values():
                if hasattr(kc, "restore_shadow_chrome"):
                    kc.restore_shadow_chrome()
            for fc in (getattr(self, "_left_card", None), getattr(self, "_right_card", None)):
                if fc is not None and fc.winfo_exists() and hasattr(fc, "restore_shadow_chrome"):
                    fc.restore_shadow_chrome()
            for wd in (
                getattr(self, "_inp_titulo", None),
                getattr(self, "_sel_modulo", None),
                getattr(self, "_sel_prio", None),
                getattr(self, "_inp_relator", None),
                getattr(self, "_inp_detalhes", None),
                getattr(self, "_inp_busca", None),
                getattr(self, "_sel_flt_status", None),
                getattr(self, "_sel_flt_prio", None),
            ):
                if wd is not None and wd.winfo_exists() and getattr(wd, "_h3_fast_drawn", False):
                    wd._redraw()
            if hasattr(self, "_btn_salvar") and self._btn_salvar.winfo_exists() and getattr(self._btn_salvar, "_h3_fast_drawn", False):
                self._btn_salvar._draw()
            self._list_wrap._in_sync_batch = True
            try:
                self.update_idletasks()
                lw_w = int(self._list_wrap.winfo_width() or 0)
                for tc in self._ticket_cards:
                    if tc.winfo_exists():
                        if lw_w >= 120:
                            tc._relayout(lw_w, fast=False)
                        else:
                            tc.restore_shadow_chrome()
                        if getattr(tc, "_act_f", None) is not None and tc._act_f.winfo_exists():
                            for sub_w in tc._act_f.winfo_children():
                                if getattr(sub_w, "_h3_fast_drawn", False):
                                    sub_w._draw() if hasattr(sub_w, "_draw") else sub_w._redraw()
                                for deep_w in sub_w.winfo_children():
                                    if getattr(deep_w, "_h3_fast_drawn", False):
                                        deep_w._redraw()
                self.update_idletasks()
                self._sync_right_card_height(skip_idle=True)
            finally:
                self._list_wrap._in_sync_batch = False
                self._cancel_sync_h_job()
        except Exception:
            pass

    # ── Ações e Filtros ──────────────────────────────────────────────────────

    def _on_search_change(self, txt: str):
        clean = str(txt or "").strip()
        if clean == self._filter_q:
            return
        self._filter_q = clean
        self._render_tickets()

    def _on_filter_status_change(self, val: str):
        self._filter_status = val or "Todos os status"
        self._render_tickets()

    def _on_filter_prio_change(self, val: str):
        self._filter_prio = val or "Todas prioridades"
        self._render_tickets()

    def _default_relator(self) -> str:
        if self._app:
            u = getattr(self._app, "_logged_in_user", None) or getattr(self._app, "_authenticated_user", None)
            if isinstance(u, dict) and u.get("nome"):
                return str(u["nome"]).strip()
            av = getattr(self._app, "active_vendedor", None)
            if isinstance(av, dict) and av.get("nome"):
                return str(av["nome"]).strip()
        return "Operador"

    def _on_save_ticket(self):
        titulo = self._inp_titulo.get().strip()
        modulo = self._sel_modulo.get() or "PDV / Caixa"
        prio = self._sel_prio.get() or "Média"
        relator = self._inp_relator.get().strip() or self._default_relator()
        detalhes = self._inp_detalhes.get().strip()

        if not titulo:
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Informe o título do problema.")
            self._inp_titulo.focus_input()
            return
        if not detalhes:
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Descreva os detalhes do problema.")
            self._inp_detalhes._txt.focus_set()
            return

        add_mensagem_suporte(
            titulo=titulo,
            modulo=modulo,
            prioridade=prio,
            relator=relator,
            detalhes=detalhes,
        )
        self._inp_titulo.set("")
        self._inp_relator.set("")
        self._inp_detalhes.set("")
        self.refresh_data()
        try:
            if hasattr(self, "_cv") and self._cv.winfo_exists():
                self._cv.yview_moveto(0.0)
        except Exception:
            pass
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast("Problema registrado na fila de suporte!")

    def _on_export_json(self):
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Exportar fila de suporte (JSON)",
            defaultextension=".json",
            initialfile="suporte_mensagens.json",
            filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        try:
            qtd = exportar_suporte_json(path)
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(f"{qtd} {'mensagem exportada' if qtd == 1 else 'mensagens exportadas'} para JSON.")
        except Exception as exc:
            messagebox.showerror("Exportar JSON", f"Erro ao exportar: {exc}", parent=self.winfo_toplevel())

    def _on_clear_resolved(self):
        n = limpar_resolvidos_suporte()
        self.refresh_data()
        if self._app and hasattr(self._app, "show_toast"):
            if n > 0:
                self._app.show_toast(f"{n} {'ocorrência resolvida removida' if n == 1 else 'ocorrências resolvidas removidas'}.")
            else:
                self._app.show_toast("Não há mensagens resolvidas para limpar.")

    def refresh_data(self):
        self._loaded_once = True
        self._all_msgs = get_all_mensagens(force_reload=True)
        total = len(self._all_msgs)
        abertos = sum(1 for m in self._all_msgs if m.get("status") == "Aberto")
        andamento = sum(1 for m in self._all_msgs if m.get("status") == "Em andamento")
        resolvidos = sum(1 for m in self._all_msgs if m.get("status") == "Resolvido")

        self._kpi_vals["total"].set_style(text=str(total))
        self._kpi_vals["abertos"].set_style(text=str(abertos))
        self._kpi_vals["andamento"].set_style(text=str(andamento))
        self._kpi_vals["resolvidos"].set_style(text=str(resolvidos))
        self._render_tickets()

    def _filtered_msgs(self) -> list[dict]:
        qn = _norm_q(self._filter_q)
        fs = self._filter_status
        fp = self._filter_prio
        out = []
        for m in self._all_msgs:
            if fs != "Todos os status" and m.get("status") != fs:
                continue
            if fp != "Todas prioridades" and m.get("prioridade") != fp:
                continue
            if qn:
                hay = _norm_q(f"{m.get('titulo', '')} {m.get('modulo', '')} {m.get('relator', '')} {m.get('detalhes', '')} {m.get('resolucao', '')}")
                if qn not in hay:
                    continue
            out.append(m)
        return out

    def _render_tickets(self):
        for ch in self._list_wrap.winfo_children():
            ch.destroy()
        self._ticket_cards = []
        self._wrap_labels = []

        rows = self._filtered_msgs()
        cur_lw = max(320, int(self._list_wrap.winfo_width() or 688))
        if not rows:
            empty = _TicketCard(
                self._list_wrap,
                empty_text="Nenhuma mensagem de suporte encontrada.",
                bg_outer="#FFFFFF",
                bg_fill="#FAF8F4",
                border_hex="#E5E0D5",
                init_width=cur_lw,
            )
            empty.pack(fill="x", pady=(0, 8))
            self._ticket_cards.append(empty)
            self._schedule_right_card_height()
            return

        for idx, msg in enumerate(rows):
            card = _TicketCard(
                self._list_wrap,
                msg=msg,
                on_status_change=self._on_change_ticket_status,
                on_resolve=self._open_resolucao_modal,
                on_delete=self._on_delete_ticket,
                bg_outer="#FFFFFF",
                bg_fill="#FAF8F4",
                border_hex="#E2DDD3",
                radius=10,
                init_width=cur_lw,
            )
            card.pack(fill="x", pady=(0, 10 if idx < len(rows) - 1 else 2))
            self._ticket_cards.append(card)

        self._schedule_right_card_height()

    def _on_change_ticket_status(self, msg_id, new_status: str):
        update_mensagem_status(msg_id, new_status)
        self.refresh_data()
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(f"Status atualizado para '{new_status}'.")

    def _on_delete_ticket(self, msg: dict):
        if delete_mensagem_suporte(msg.get("id")):
            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Mensagem removida da fila de suporte.")

    def _open_resolucao_modal(self, msg: dict):
        self.close_active_popups()
        top = self.winfo_toplevel()
        top.update_idletasks()
        BG_MODAL = "#FAF8F4"
        DIVIDER = "#E5E0D5"
        RADIUS = 16

        scrim = create_modal_scrim(top, alpha=0.36, bg="#111827")
        dlg = tk.Toplevel(top)
        dlg.withdraw()
        dlg.overrideredirect(True)
        dlg.configure(bg="#E2DDD3")
        _set_win32_owner(dlg, top)
        sh_mgr = _LayeredPopupShadow(dlg, top)
        self._active_modal = dlg
        self._active_scrim = scrim

        pw, ph = 540, 368
        outer = tk.Frame(dlg, bg=BG_MODAL)
        outer.pack(fill="both", expand=True, padx=1, pady=1)

        hdr = tk.Frame(outer, bg=BG_MODAL)
        hdr.pack(fill="x", padx=22, pady=(16, 12))
        hdr_l = tk.Frame(hdr, bg=BG_MODAL)
        hdr_l.pack(side="left", fill="x", expand=True)
        _CrispText(hdr_l, text="Registrar resolução", font=_get_font(12.2, "bold"), fg="#0F172A", bg=BG_MODAL).pack(anchor="w")
        _CrispText(hdr_l, text=str(msg.get("titulo") or "")[:64], font=_get_font(8.8), fg="#64748B", bg=BG_MODAL).pack(anchor="w", pady=(2, 0))

        tk.Frame(outer, bg=DIVIDER, height=1).pack(fill="x")

        foot = tk.Frame(outer, bg=BG_MODAL, height=62)
        foot.pack(fill="x", side="bottom")
        foot.pack_propagate(False)
        tk.Frame(outer, bg=DIVIDER, height=1).pack(fill="x", side="bottom")

        body_m = tk.Frame(outer, bg=BG_MODAL)
        body_m.pack(fill="both", expand=True, padx=22, pady=(14, 12))

        _CrispText(body_m, text="Descrição da resolução / ação aplicada", font=_get_font(9.2, "semibold"), fg="#334155", bg=BG_MODAL).pack(anchor="w", pady=(0, 6))
        txt_res = _RoundedMultilineText(
            body_m,
            placeholder="Descreva o que foi corrigido ou orientado...",
            height=132,
            radius=8,
            bg_outer=BG_MODAL,
        )
        txt_res.pack(fill="x")
        if msg.get("resolucao"):
            txt_res.set(msg["resolucao"])

        mark_done = [True]
        chk_row = tk.Frame(body_m, bg=BG_MODAL, cursor="hand2")
        chk_row.pack(fill="x", pady=(10, 0))
        chk_cv = tk.Canvas(chk_row, width=18, height=18, bg=BG_MODAL, bd=0, highlightthickness=0, cursor="hand2")
        chk_cv.pack(side="left", padx=(0, 8))
        lbl_chk = _CrispText(chk_row, text="Marcar ocorrência como Resolvida", font=_get_font(9.0, "semibold"), fg="#0F172A", bg=BG_MODAL, cursor="hand2")
        lbl_chk.pack(side="left")

        def _paint_chk():
            chk_cv.delete("all")
            on = mark_done[0]
            img = _make_box_img(18, 18, 4, _hex_to_rgba(GREEN_CTA if on else "#FFFFFF"), _hex_to_rgba(GREEN_CTA if on else "#94A3B8"), border_px=1.2, master=chk_cv)
            chk_cv._ref = img
            chk_cv.create_image(0, 0, image=img, anchor="nw")
            if on:
                chk_cv.create_line(4, 9, 8, 13, 14, 5, fill="#FFFFFF", width=2.0, capstyle="round", joinstyle="round")

        def _toggle_chk(_e=None):
            mark_done[0] = not mark_done[0]
            _paint_chk()

        _paint_chk()
        for w_c in (chk_row, chk_cv, lbl_chk):
            w_c.bind("<Button-1>", _toggle_chk)

        state_m = {"closed": False, "bind_cfg": None}

        def _close(_=None):
            if state_m["closed"]:
                return
            state_m["closed"] = True
            self._active_modal = None
            self._active_scrim = None
            self._modal_close_fn = None
            bid = state_m.get("bind_cfg")
            if bid:
                try:
                    top.unbind("<Configure>", bid)
                except Exception:
                    pass
            try:
                sh_mgr.destroy()
            except Exception:
                pass
            for wd in (dlg, scrim):
                try:
                    if wd.winfo_exists():
                        wd.destroy()
                except Exception:
                    pass

        self._modal_close_fn = _close

        def _save(_=None):
            res_val = txt_res.get()
            if not res_val:
                if self._app and hasattr(self._app, "show_toast"):
                    self._app.show_toast("Informe a descrição da resolução.")
                txt_res._txt.focus_set()
                return
            registrar_resolucao_suporte(msg.get("id"), res_val, marcar_resolvido=mark_done[0])
            _close()
            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Resolução salva com sucesso!")

        foot_btns = tk.Frame(foot, bg=BG_MODAL)
        foot_btns.pack(side="right", padx=22, pady=12)
        _PillButton(
            foot_btns,
            text="Cancelar",
            font=_get_font(9.2, "semibold"),
            fg="#0F172A",
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg=BG_MODAL,
            border_hex="#CBD5E1",
            radius=8,
            height=38,
            padx=18,
            command=_close,
        ).pack(side="left", padx=(0, 10))
        _PillButton(
            foot_btns,
            text="Salvar resolução",
            font=_get_font(9.2, "bold"),
            fg="#FFFFFF",
            bg_hex=GREEN_CTA,
            hover_hex=GREEN_CTA_HOV,
            parent_bg=BG_MODAL,
            radius=8,
            height=38,
            padx=20,
            command=_save,
        ).pack(side="left")

        scrim.bind("<Button-1>", _close)

        def _sync_geom(_=None):
            if state_m["closed"] or not top.winfo_exists():
                return
            rx_n, ry_n = top.winfo_rootx(), top.winfo_rooty()
            rw_n, rh_n = top.winfo_width(), top.winfo_height()
            if scrim.winfo_exists():
                scrim.geometry(f"{rw_n}x{rh_n}+{rx_n}+{ry_n}")
            if dlg.winfo_exists():
                dx = rx_n + max(12, (rw_n - pw) // 2)
                dy = ry_n + max(12, (rh_n - ph) // 2)
                dlg.geometry(f"{pw}x{ph}+{dx}+{dy}")
                _clip_popup_rounded(dlg, pw, ph, RADIUS)
                sh_mgr.update(dx, dy, pw, ph, radius=RADIUS)
                scrim.lift(top)
                if sh_mgr._sh_win is not None and sh_mgr._sh_win.winfo_exists():
                    sh_mgr._sh_win.lift(scrim)
                    dlg.lift(sh_mgr._sh_win)
                else:
                    dlg.lift(scrim)

        _sync_geom()
        scrim.deiconify()
        dlg.deiconify()
        _sync_geom()
        dlg.bind("<Escape>", _close)
        state_m["bind_cfg"] = top.bind("<Configure>", _sync_geom, add="+")
        txt_res._txt.focus_set()
