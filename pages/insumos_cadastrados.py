"""
PDV - Ponto de Venda
Tela: Insumos Cadastrados (Listagem completa, busca, + Novo Insumo, Editar e Excluir com confirmação)
"""

import tkinter as tk
import tkinter.font as tkfont
import unicodedata

from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from data.produtos_db import (
    delete_insumo,
    get_all_insumos,
    normalize_insumo_subcategoria,
    save_insumo,
)
from pages.area_admin import (
    _C,
    _CrispText,
    _FloatingCard,
    _PillButton,
    _ThinScrollbar,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _set_win32_owner,
)
from components.ui_primitives import _clip_popup_rounded, _set_win32_owner, present_rounded_popup
from pages.cadastro_produtos import (
    _LayeredPopupShadow,
    _RoundedEntry,
    _RoundedSelect,
    _format_qty_num,
    _parse_num_br,
)


_EMERALD_ACCENT = "#14532D"
_EMERALD_HOVER = "#166534"


def reveal_rounded_modal(dlg, scrim, top, w: int, h: int, x: int, y: int, radius: int = 14):
    """Exibe modal arredondado somente após pintar e recortar completamente (evita flash/piscada)."""
    present_rounded_popup(
        dlg,
        top,
        max(0, int(x)),
        max(0, int(y)),
        int(w),
        int(h),
        radius=radius,
        scrim=scrim,
        shadow=getattr(dlg, "_layered_shadow", None),
        focus_pop=True,
    )


def show_app_toast(app, parent_widget, message: str, above_win=None, duration_ms: int = 3500):
    """Dispara a notificação padrão (toast no canto inferior direito), inclusive sobre modais."""
    if app is not None and hasattr(app, "show_toast"):
        app.show_toast(message, duration_ms=duration_ms)
        return
    try:
        top = parent_widget.winfo_toplevel()
        top.update_idletasks()
    except Exception:
        return
    old_t = getattr(top, "_fallback_toast_win", None)
    old_tm = getattr(top, "_fallback_toast_timer", None)
    if old_tm is not None:
        try:
            top.after_cancel(old_tm)
        except Exception:
            pass
    if old_t is not None:
        try:
            if old_t.winfo_exists():
                old_t.destroy()
        except Exception:
            pass
    try:
        f_msg = tkfont.Font(family="Segoe UI", size=13, weight="bold", root=top)
        f_btn = tkfont.Font(family="Segoe UI", size=12, weight="bold", root=top)
        msg_w, btn_w = f_msg.measure(message), f_btn.measure("FECHAR")
    except Exception:
        msg_w, btn_w = 220, 60
    toast_w = max(300, msg_w + btn_w + 80)
    toast_h = 48
    rx, ry = top.winfo_rootx(), top.winfo_rooty()
    rw, rh = max(400, top.winfo_width()), max(300, top.winfo_height())
    tx = max(0, rx + rw - 20 - toast_w)
    ty = max(0, ry + rh - 20 - toast_h)

    tw = tk.Toplevel(top)
    tw.withdraw()
    tw.overrideredirect(True)
    tw.configure(bg="#4CAF50")
    tw.geometry(f"{toast_w}x{toast_h}+{tx}+{ty}")
    top._fallback_toast_win = tw

    tk.Label(tw, text=message, font=("Segoe UI", 13, "bold"), fg="#FFFFFF", bg="#4CAF50", bd=0, anchor="w").pack(
        side="left", padx=(24, 10), fill="both", expand=True
    )
    btn_close = tk.Label(tw, text="FECHAR", font=("Segoe UI", 12, "bold"), fg="#FFFFFF", bg="#4CAF50", cursor="hand2", bd=0)
    btn_close.pack(side="right", padx=(0, 24))

    def _dismiss(_=None):
        tm = getattr(top, "_fallback_toast_timer", None)
        if tm is not None:
            try:
                top.after_cancel(tm)
            except Exception:
                pass
            top._fallback_toast_timer = None
        if tw.winfo_exists():
            tw.destroy()

    btn_close.bind("<Button-1>", _dismiss)
    tw.update_idletasks()
    tw.deiconify()
    _set_win32_owner(tw, top)
    tw.lift(above_win if (above_win is not None and above_win.winfo_exists()) else top)
    top._fallback_toast_timer = top.after(duration_ms, _dismiss)


def _norm_text(s: str) -> str:
    txt = str(s or "").strip()
    if not txt:
        return ""
    return "".join(
        ch for ch in unicodedata.normalize("NFD", txt)
        if unicodedata.category(ch) != "Mn"
    ).lower()


def _format_custo_unit(cu: float, un: str) -> str:
    if cu == 0.0 or cu >= 0.005:
        val_s = f"R$ {cu:.2f}".replace(".", ",")
    else:
        val_s = f"R$ {cu:.4f}".rstrip("0").rstrip(",").replace(".", ",")
    return f"{val_s} / {un}"


def _make_confirm_shell_img(
    w: int,
    h: int,
    footer_h: int,
    radius: int,
    cancel_rgba: tuple[int, int, int, int],
    confirm_rgba: tuple[int, int, int, int],
    border_rgba: tuple[int, int, int, int],
    div_rgba: tuple[int, int, int, int],
    master=None,
):
    scale = 4
    iw, ih = max(20, int(w)), max(20, int(h))
    W, H = iw * scale, ih * scale
    FH = int(footer_h) * scale
    rad = max(2, int(round(radius * scale)))
    bw = scale
    half_x = W // 2

    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    inner = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    di = ImageDraw.Draw(inner)
    di.rectangle([0, H - FH, half_x, H], fill=cancel_rgba)
    di.rectangle([0, H - FH, W, H - FH + scale], fill=div_rgba)
    di.rectangle([half_x, H - FH + scale, W, H], fill=confirm_rgba)

    outer_border = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    db = ImageDraw.Draw(outer_border)
    db.rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=border_rgba)
    db.rounded_rectangle([bw, bw, W - 1 - bw, H - 1 - bw], radius=max(1, rad - bw), fill=(0, 0, 0, 0))
    db.rectangle([half_x, H - FH + scale, W, H], fill=(0, 0, 0, 0))

    mask = Image.new("L", (W, H), 0)
    dm = ImageDraw.Draw(mask)
    dm.rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=255)

    im.paste(inner, (0, 0), mask)
    im.alpha_composite(outer_border)
    return ImageTk.PhotoImage(im.resize((iw, ih), Image.Resampling.BOX), master=master)


def _truncate_text_px(text: str, measure_fn, max_w: int) -> str:
    txt = str(text or "").strip()
    if not txt or max_w <= 20:
        return txt
    if measure_fn(txt) <= max_w:
        return txt
    out = txt
    while len(out) > 1 and measure_fn(out + "...") > max_w:
        out = out[:-1]
    return out.rstrip() + "..."


def show_confirm_dialog(
    admin_page,
    parent_widget,
    message: str,
    on_confirm,
    *,
    title: str = "Excluir produto cadastrado?",
    card_title: str | None = None,
    card_badge: str | None = None,
    card_meta_left: str | None = None,
    card_meta_right: str | None = None,
    cancel_label: str = "CANCELAR (ESC)",
    confirm_label: str = "CONFIRMAR (ENTER)",
):
    """Popup modal arredondado de confirmação de exclusão com card de resumo e rodapé bipartido."""
    if admin_page is None:
        return
    admin_page.close_active_popups()
    top = parent_widget.winfo_toplevel()
    top.update_idletasks()
    rx, ry, rw, rh = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

    w = 468
    footer_h = 50
    radius = 14

    scrim = tk.Toplevel(top)
    scrim.overrideredirect(True)
    scrim.configure(bg="#000000")
    try:
        scrim.attributes("-alpha", 0.42)
    except Exception:
        pass
    scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
    _set_win32_owner(scrim, top)

    dlg = tk.Toplevel(top)
    dlg.withdraw()
    dlg.overrideredirect(True)
    dlg.configure(bg="#FFFFFF")
    _set_win32_owner(dlg, top)

    admin_page._active_modal = dlg
    admin_page._active_scrim = scrim

    def _close():
        try:
            dlg.grab_release()
        except Exception:
            pass
        admin_page.close_active_popups()

    def _confirm():
        _close()
        if callable(on_confirm):
            on_confirm()

    cv = tk.Canvas(dlg, width=w, height=260, bg="#FFFFFF", bd=0, highlightthickness=0)
    cv.pack(fill="both", expand=True)

    tx = 78
    col_w = w - tx - 24
    f_title = _get_font(12.8, "bold")
    f_sub = _get_font(9.8)

    # Ícone de alerta '!' à esquerda
    ico_img = _make_box_img(
        40, 40, 10,
        fill_rgba=_hex_to_rgba("#FEF2F2"),
        border_rgba=_hex_to_rgba("#F5B7B7"),
        border_px=1.0,
        master=dlg,
    )
    dlg._ico_ref = ico_img
    cv.create_image(24, 22, image=ico_img, anchor="nw")
    cv.create_text(44, 42, text="!", font=_get_font(15, "bold"), fill="#B91C1C", anchor="center")

    # Título e subtítulo
    cv.create_text(tx, 21, text=title, font=f_title, fill="#111827", anchor="nw")
    sub_id = cv.create_text(tx, 49, text=message, font=f_sub, fill="#64748B", width=col_w, anchor="nw")
    sb_box = cv.bbox(sub_id)
    sub_y2 = sb_box[3] if sb_box else 84

    # Card interno de resumo (opcional)
    if card_title:
        card_x = tx
        card_y = sub_y2 + 14
        card_w = col_w
        card_h = 66
        card_img = _make_box_img(
            card_w, card_h, 10,
            fill_rgba=_hex_to_rgba("#FAF8F4"),
            border_rgba=_hex_to_rgba("#E4E1DA"),
            border_px=1.0,
            master=dlg,
        )
        dlg._card_ref = card_img
        cv.create_image(card_x, card_y, image=card_img, anchor="nw")

        ry1 = card_y + 22
        ry2 = card_y + 47
        pad_in = 14
        badge_w = 0
        if card_badge:
            f_badge = _get_font(8.8, "semibold")
            b_meas = tkfont.Font(font=f_badge, root=cv).measure
            badge_txt = _truncate_text_px(card_badge, b_meas, 150)
            badge_w = max(56, int(b_meas(badge_txt)) + 20)
            badge_h = 23
            badge_img = _make_box_img(
                badge_w, badge_h, 11,
                fill_rgba=(255, 255, 255, 255),
                border_rgba=_hex_to_rgba("#D6D3CD"),
                border_px=1.0,
                master=dlg,
            )
            dlg._badge_ref = badge_img
            bx = card_x + card_w - pad_in - badge_w
            by = ry1 - badge_h // 2
            cv.create_image(bx, by, image=badge_img, anchor="nw")
            cv.create_text(bx + badge_w / 2.0, ry1, text=badge_txt, font=f_badge, fill="#1E293B", anchor="center")

        f_ctitle = _get_font(10.2, "bold")
        t_meas = tkfont.Font(font=f_ctitle, root=cv).measure
        max_tw = card_w - 2 * pad_in - (badge_w + 10 if badge_w else 0)
        ct_txt = _truncate_text_px(card_title, t_meas, max_tw)
        cv.create_text(card_x + pad_in, ry1, text=ct_txt, font=f_ctitle, fill="#111827", anchor="w")

        f_meta = _get_font(9)
        if card_meta_left:
            cv.create_text(card_x + pad_in, ry2, text=card_meta_left, font=f_meta, fill="#475569", anchor="w")
        if card_meta_right:
            cv.create_text(card_x + card_w - pad_in, ry2, text=card_meta_right, font=f_meta, fill="#64748B", anchor="e")

        body_bottom = card_y + card_h + 22
    else:
        body_bottom = sub_y2 + 24

    h = body_bottom + footer_h
    cv.configure(width=w, height=h)

    bdr_rgba = _hex_to_rgba("#CBD5E1")
    div_rgba = _hex_to_rgba("#E5E7EB")
    shells = {
        "none": _make_confirm_shell_img(
            w, h, footer_h, radius,
            (255, 255, 255, 255), _hex_to_rgba("#B91C1C"), bdr_rgba, div_rgba, master=dlg,
        ),
        "cancel": _make_confirm_shell_img(
            w, h, footer_h, radius,
            _hex_to_rgba("#F8FAFC"), _hex_to_rgba("#B91C1C"), bdr_rgba, div_rgba, master=dlg,
        ),
        "confirm": _make_confirm_shell_img(
            w, h, footer_h, radius,
            (255, 255, 255, 255), _hex_to_rgba("#991B1B"), bdr_rgba, div_rgba, master=dlg,
        ),
    }
    dlg._shells_ref = shells
    shell_id = cv.create_image(0, 0, image=shells["none"], anchor="nw")
    cv.tag_lower(shell_id)

    fy = h - footer_h // 2
    lbl_c_id = cv.create_text(w // 4, fy, text=cancel_label, font=_get_font(10, "bold"), fill="#1E293B", anchor="center")
    cv.create_text((w * 3) // 4, fy, text=confirm_label, font=_get_font(10, "bold"), fill="#FFFFFF", anchor="center")

    hover_state = ["none"]

    def _set_hover(st: str):
        if st == hover_state[0]:
            return
        hover_state[0] = st
        cv.itemconfig(shell_id, image=shells[st])
        cv.itemconfig(lbl_c_id, fill="#0F172A" if st == "cancel" else "#1E293B")
        cv.configure(cursor="hand2" if st != "none" else "")

    def _on_motion(ev):
        if ev.y >= h - footer_h:
            _set_hover("cancel" if ev.x < w // 2 else "confirm")
        else:
            _set_hover("none")

    def _on_click(ev):
        if ev.y >= h - footer_h:
            if ev.x < w // 2:
                _close()
            else:
                _confirm()

    cv.bind("<Motion>", _on_motion)
    cv.bind("<Leave>", lambda _e: _set_hover("none"))
    cv.bind("<Button-1>", _on_click)

    x = rx + (rw - w) // 2
    y = ry + (rh - h) // 2

    scrim.bind("<Button-1>", lambda _e: _close())
    dlg.bind("<Escape>", lambda _e: (_close(), "break")[1])
    dlg.bind("<Return>", lambda _e: (_confirm(), "break")[1])
    dlg.bind("<KP_Enter>", lambda _e: (_confirm(), "break")[1])
    reveal_rounded_modal(dlg, scrim, top, w, h, max(0, x), max(0, y), radius=radius)
    dlg.focus_force()
    try:
        dlg.grab_set()
    except Exception:
        pass


class InsumosCadastradosView(tk.Frame):
    """Subtela 'Insumos Cadastrados' acessada pelo botão da página Compras da Produção."""

    def __init__(self, parent, admin_page, app=None):
        screen_bg = COLORS.get("bg_screen", "#F6F4ED")
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0)
        self._admin = admin_page
        self._app = app
        self._screen_bg = screen_bg

        self._all_insumos: list[dict] = []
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

        shell = _FloatingCard(
            wrap,
            pad_x=8,
            pad_top=6,
            pad_bot=14,
            radius=13,
            alpha=20,
            screen_bg=self._screen_bg,
        )
        shell.pack(fill="both", expand=True)
        self._card = shell.body

        # Toolbar superior: Insumos Cadastrados [N itens] ... [Buscar insumo, unidade ou categoria]
        toolbar = tk.Frame(self._card, bg="#FFFFFF", height=54)
        toolbar.pack(side="top", fill="x", padx=18)
        toolbar.pack_propagate(False)

        left_tb = tk.Frame(toolbar, bg="#FFFFFF")
        left_tb.pack(side="left", fill="y")
        _CrispText(
            left_tb,
            text="Insumos Cadastrados",
            font=_get_font(12, "bold"),
            fg="#0B1B33",
            bg="#FFFFFF",
        ).pack(side="left", pady=14)

        self._pill_count_cv = tk.Canvas(left_tb, width=68, height=24, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._pill_count_cv.pack(side="left", padx=(10, 0), pady=15)

        search_wrap = tk.Frame(toolbar, bg="#FFFFFF", width=285, height=34)
        search_wrap.pack(side="right", pady=10)
        search_wrap.pack_propagate(False)
        self._inp_search = _RoundedEntry(
            search_wrap,
            placeholder="Buscar insumo, unidade ou categoria",
            height=34,
            radius=8,
            on_change=lambda txt: self._on_search_change(txt),
        )
        self._inp_search.pack(fill="both", expand=True)

        tk.Frame(self._card, bg="#E2E8F0", height=1).pack(side="top", fill="x")

        # Cabeçalho fixo das colunas
        self._tbl_hdr_cv = tk.Canvas(self._card, height=38, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._tbl_hdr_cv.pack(side="top", fill="x", padx=(4, 14))
        self._tbl_hdr_cv.bind("<Configure>", lambda _e: self._draw_header_row())

        tk.Frame(self._card, bg="#EEF2F6", height=1).pack(side="top", fill="x")

        # Área rolável das linhas
        list_box = tk.Frame(self._card, bg="#FFFFFF")
        list_box.pack(side="top", fill="both", expand=True, padx=4, pady=(0, 4))

        self._sb = _ThinScrollbar(list_box, bg="#FFFFFF", width=10)
        self._sb.pack(side="right", fill="y", pady=4)

        self._tbl_cv = tk.Canvas(list_box, bg="#FFFFFF", bd=0, highlightthickness=0)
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
        txt = f"{count} item" if count == 1 else f"{count} itens"
        pw = max(62, len(txt) * 7 + 18)
        cv = self._pill_count_cv
        cv.configure(width=pw, height=24)
        cv.delete("all")
        img = self._get_box(("cnt_pill", pw), pw, 24, 12, "#F1F5F9", None, 0)
        cv.create_image(0, 0, image=img, anchor="nw")
        cv.create_text(pw / 2.0, 11.5, text=txt, font=_get_font(8.8, "semibold"), fill="#475569", anchor="center")

    def refresh_data(self):
        self._all_insumos = get_all_insumos(force_reload=True)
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
            self._filtered = list(self._all_insumos)
        else:
            out = []
            for ins in self._all_insumos:
                hay = _norm_text(
                    f"{ins.get('nome', '')} {ins.get('unidade', '')} {ins.get('embalagem_referencia', '')} "
                    f"{ins.get('categoria', '')} {ins.get('subcategoria', '')}"
                )
                if q in hay:
                    out.append(ins)
            self._filtered = out

        self._update_count_pill(len(self._filtered))
        self._hover_row = None
        self._hover_btn = None
        self._draw_rows()
        self._tbl_cv.yview_moveto(0.0)

    def _col_positions(self, cw: int):
        x_nom = 16
        x_uni = int(cw * 0.305)
        x_emb = int(cw * 0.405)
        x_cat = int(cw * 0.585)
        x_cus = int(cw * 0.785)
        x_act = cw - 16
        return x_nom, x_uni, x_emb, x_cat, x_cus, x_act

    def _draw_header_row(self):
        cv = self._tbl_hdr_cv
        cv.delete("all")
        cw = int(cv.winfo_width() or 1100)
        if cw < 240:
            cw = 1100
        x_nom, x_uni, x_emb, x_cat, x_cus, x_act = self._col_positions(cw)
        cy = 19
        f_hdr = _get_font(9.2, "semibold")
        cv.create_text(x_nom, cy, text="Insumo", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_uni, cy, text="Unidade", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_emb, cy, text="Embalagem Referência", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_cat, cy, text="Categoria", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_cus, cy, text="Custo Unitário", font=f_hdr, fill="#64748B", anchor="w")
        cv.create_text(x_act - 4, cy, text="Ação", font=f_hdr, fill="#64748B", anchor="e")

    def _draw_rows(self):
        cv = self._tbl_cv
        cv.delete("all")
        self._row_hits = []

        cw = int(cv.winfo_width() or 1100)
        if cw < 240:
            cw = 1100
        ch_vis = int(cv.winfo_height() or 400)

        if not self._filtered:
            cv.configure(scrollregion=(0, 0, cw, max(220, ch_vis)))
            cv.create_text(
                cw // 2, 110,
                text="Nenhum insumo encontrado.",
                font=_get_font(10.5), fill="#64748B", anchor="center",
            )
            return

        x_nom, x_uni, x_emb, x_cat, x_cus, x_act = self._col_positions(cw)
        row_h = 54
        f_nom = _get_font(9.8, "bold")
        f_txt = _get_font(9.5)
        f_cus = _get_font(9.8, "bold")
        f_act = _get_font(10, "bold")

        btn_w, btn_h = 34, 28
        bx1 = x_act - btn_w
        bx2 = x_act

        for idx, ins in enumerate(self._filtered):
            y1 = idx * row_h
            y2 = y1 + row_h
            cy = (y1 + y2) // 2

            if self._hover_row == idx:
                cv.create_rectangle(4, y1 + 1, cw - 4, y2 - 1, fill="#F8FAFC", outline="")

            nom_str = str(ins.get("nome") or "")
            un_str = str(ins.get("unidade") or "g")
            emb_str = str(ins.get("embalagem_referencia") or f"1 {un_str}")
            cat_str = str(ins.get("categoria") or "Insumo")
            sub_str = normalize_insumo_subcategoria(cat_str, ins.get("subcategoria"))
            cat_disp = f"{cat_str} • {sub_str}" if sub_str else cat_str
            cat_fill = "#0F766E" if sub_str == "Embalagem" else "#334155"
            cus_str = _format_custo_unit(float(ins.get("custo_unitario") or 0.0), un_str)

            cv.create_text(x_nom, cy, text=nom_str, font=f_nom, fill="#0B1B33", anchor="w")
            cv.create_text(x_uni, cy, text=un_str, font=f_txt, fill="#334155", anchor="w")
            cv.create_text(x_emb, cy, text=emb_str, font=f_txt, fill="#334155", anchor="w")
            cv.create_text(x_cat, cy, text=cat_disp, font=f_txt, fill=cat_fill, anchor="w")
            cv.create_text(x_cus, cy, text=cus_str, font=f_cus, fill="#0B1B33", anchor="w")

            hov_b = (self._hover_btn == idx)
            b_bg = "#F1F5F9" if hov_b else "#FFFFFF"
            b_bd = "#94A3B8" if hov_b else "#CBD5E1"
            b_img = self._get_box(("btn_dots", btn_w, btn_h, b_bg, b_bd), btn_w, btn_h, 7, b_bg, b_bd, 1.1)
            by1 = cy - btn_h // 2
            by2 = by1 + btn_h
            cv.create_image(bx1, cy, image=b_img, anchor="w")
            cv.create_text((bx1 + bx2) / 2.0, cy - 1.0, text="•••", font=f_act, fill="#334155", anchor="center")

            self._row_hits.append((idx, y1, y2, bx1, by1, bx2, by2, ins))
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
        for idx, y1, y2, bx1, by1, bx2, by2, ins in self._row_hits:
            if y1 <= cy <= y2:
                is_btn = (bx1 <= cx <= bx2 and by1 <= cy <= by2)
                return idx, is_btn, ins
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
        idx, is_btn, ins = self._hit_at(event)
        if is_btn and ins is not None:
            self._open_action_popover(idx, ins)
            return "break"

    def _on_tbl_double_click(self, event):
        _idx, is_btn, ins = self._hit_at(event)
        if is_btn:
            return "break"
        if ins is not None:
            self.open_insumo_modal(ins)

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

    def _open_action_popover(self, row_idx: int, ins: dict):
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
        _idx, _y1, _y2, bx1, by1, bx2, by2, _ins = hit
        scr_bx2 = self._tbl_cv.winfo_rootx() + bx2
        scr_by2 = self._tbl_cv.winfo_rooty() + int(by2 - self._tbl_cv.canvasy(0))

        box_w, box_h = 148, 84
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
        hov_edit = _make_box_img(box_w - 12, 34, radius=7, fill_rgba=_hex_to_rgba("#F5F4F0"), master=pop)
        hov_del = _make_box_img(box_w - 12, 34, radius=7, fill_rgba=_hex_to_rgba("#FEF2F2"), master=pop)
        pop._refs = [bg_img, hov_edit, hov_del]

        ax = max(12, scr_bx2 - box_w)
        ay = scr_by2 + 4
        if ay + box_h > self.winfo_screenheight() - 16:
            ay = max(12, scr_by2 - (by2 - by1) - box_h - 4)

        cv_wrap = tk.Canvas(pop, width=box_w, height=box_h, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
        cv_wrap.pack(fill="both", expand=True)
        cv_wrap.create_image(0, 0, image=bg_img, anchor="nw")

        items = [
            ("Editar", "#0F172A", hov_edit, lambda item=ins: (self.close_active_popups(), self.open_insumo_modal(item))),
            ("Excluir", "#B91C1C", hov_del, lambda item=ins: (self.close_active_popups(), self._delete_insumo(item))),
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

    def _delete_insumo(self, ins: dict):
        nome = str(ins.get("nome") or "insumo").strip()
        emb = str(ins.get("embalagem_referencia") or f"1 {ins.get('unidade') or 'g'}").strip()
        cat = str(ins.get("categoria") or "Insumo").strip()
        sub = normalize_insumo_subcategoria(cat, ins.get("subcategoria"))
        cat_meta_txt = f"Categoria: {cat} • {sub}" if sub else f"Categoria: {cat}"

        def _do_del():
            delete_insumo(ins.get("id"))
            self.refresh_data()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(f"Insumo '{nome}' excluído.")

        show_confirm_dialog(
            self._admin,
            self,
            "Esta ação removerá o produto da lista de compras cadastradas.",
            _do_del,
            title="Excluir produto cadastrado?",
            card_title=nome,
            card_badge=emb,
            card_meta_left=cat_meta_txt,
            card_meta_right="Cadastro de compras",
        )

    def open_insumo_modal(self, ins: dict | None = None):
        self.close_active_popups()
        if self._admin is None:
            return
        self._admin.close_active_popups()
        top = self.winfo_toplevel()
        top.update_idletasks()
        rx, ry, rw, rh = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

        is_edit = ins is not None
        cur_cat = str((ins or {}).get("categoria") or "Insumo").strip() or "Insumo"
        cur_sub = normalize_insumo_subcategoria("Insumo", (ins or {}).get("subcategoria"))
        is_insumo_cat = (cur_cat.casefold() == "insumo")
        w = min(504, max(420, rw - 32))
        h = 378 if is_insumo_cat else 310

        scrim = tk.Toplevel(top)
        scrim.overrideredirect(True)
        scrim.configure(bg="#000000")
        try:
            scrim.attributes("-alpha", 0.42)
        except Exception:
            pass
        scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
        _set_win32_owner(scrim, top)

        dlg = tk.Toplevel(top)
        dlg.withdraw()
        dlg.overrideredirect(True)
        dlg.configure(bg="#FFFFFF")
        x = max(rx + 8, rx + (rw - w) // 2)
        y = max(ry + 8, ry + (rh - h) // 2)
        _set_win32_owner(dlg, top)

        self._admin._active_modal = dlg
        self._admin._active_scrim = scrim

        def _make_modal_bg(hh: int):
            return _make_box_img(
                w, hh, radius=14, fill_rgba=(255, 255, 255, 255),
                border_rgba=_hex_to_rgba("#CBD5E1"), border_px=1.0, master=dlg,
            )

        bg_img = _make_modal_bg(h)
        dlg._bg_ref = bg_img

        bg_cv = tk.Canvas(dlg, width=w, height=h, bg="#FFFFFF", bd=0, highlightthickness=0)
        bg_cv.pack(fill="both", expand=True)
        bg_img_id = bg_cv.create_image(0, 0, image=bg_img, anchor="nw")

        content = tk.Frame(bg_cv, bg="#FFFFFF")
        content_win_id = bg_cv.create_window((6, 6), window=content, width=w - 12, height=h - 12, anchor="nw")

        sel_un_ref = [None]
        sel_cat_ref = [None]
        sel_sub_ref = [None]

        def _cancel():
            for sr in (sel_un_ref[0], sel_cat_ref[0], sel_sub_ref[0]):
                if sr is not None:
                    try:
                        sr.close_popup()
                    except Exception:
                        pass
            self._admin.close_active_popups()

        scrim.bind("<Button-1>", lambda _e: _cancel())
        dlg.bind("<Escape>", lambda _e: (_cancel(), "break")[1])

        # ── Cabeçalho: Título + Subtítulo + [Fechar] ─────────────────────────
        top_hdr = tk.Frame(content, bg="#FFFFFF")
        top_hdr.pack(fill="x", padx=20, pady=(14, 10))

        hdr_l = tk.Frame(top_hdr, bg="#FFFFFF")
        hdr_l.pack(side="left", fill="x", expand=True)
        _CrispText(
            hdr_l,
            text="Editar Insumo" if is_edit else "Novo Insumo",
            font=_get_font(13, "bold"),
            fg="#0F172A",
            bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            hdr_l,
            text=(
                "Atualize a embalagem e a categoria do item para a produção"
                if is_edit else
                "Cadastre a embalagem e a categoria do item para a produção"
            ),
            font=_get_font(9),
            fg="#64748B",
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 0))

        _PillButton(
            top_hdr,
            text="Fechar",
            font=_get_font(9.2, "semibold"),
            fg="#1E293B",
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=32,
            padx=14,
            command=_cancel,
        ).pack(side="right", anchor="n")

        tk.Frame(content, bg="#E2E8F0", height=1).pack(fill="x", padx=20, pady=(0, 12))

        # ── Linha 1: Nome do Insumo * | Unidade * ─────────────────────────────
        r1 = tk.Frame(content, bg="#FFFFFF")
        r1.pack(fill="x", padx=20, pady=(0, 12))
        r1.columnconfigure(0, weight=73, uniform="ins_r1")
        r1.columnconfigure(1, weight=27, uniform="ins_r1")

        c0 = tk.Frame(r1, bg="#FFFFFF")
        c0.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        _CrispText(c0, text="Nome do Insumo *", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        inp_nome = _RoundedEntry(
            c0,
            placeholder="Ex.: Leite Condensado",
            initial=(ins or {}).get("nome", ""),
            height=36,
            radius=8,
        )
        inp_nome.pack(fill="x")

        c1 = tk.Frame(r1, bg="#FFFFFF")
        c1.grid(row=0, column=1, sticky="ew")
        _CrispText(c1, text="Unidade *", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        sel_un = _RoundedSelect(
            c1,
            options=[
                ("g", "g"),
                ("kg", "kg"),
                ("ml", "ml"),
                ("L", "L"),
                ("m", "m (metro)"),
                ("cm", "cm"),
                ("un", "un"),
            ],
            selected_key=(ins or {}).get("unidade") or "g",
            height=36,
            radius=8,
        )
        sel_un.pack(fill="x")
        sel_un_ref[0] = sel_un

        # ── Linha 2: Qtd. Embalagem * | Categoria * ───────────────────────────
        r2 = tk.Frame(content, bg="#FFFFFF")
        r2.pack(fill="x", padx=20, pady=(0, 14))
        r2.columnconfigure(0, weight=42, uniform="ins_r2")
        r2.columnconfigure(1, weight=58, uniform="ins_r2")

        init_qtd = ""
        if ins is not None:
            raw_emb = str(ins.get("embalagem_referencia") or "").strip()
            parts = raw_emb.split()
            if parts and _parse_num_br(parts[0], -1.0) > 0:
                init_qtd = _format_qty_num(_parse_num_br(parts[0], 0.0))
            else:
                init_qtd = raw_emb

        c2 = tk.Frame(r2, bg="#FFFFFF")
        c2.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        _CrispText(c2, text="Qtd. Embalagem *", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        inp_qtd = _RoundedEntry(
            c2,
            placeholder="Ex.: 395",
            initial=init_qtd,
            height=36,
            radius=8,
        )
        inp_qtd.pack(fill="x")

        cat_opts = [
            ("Insumo", "Insumo"),
            ("Limpeza", "Limpeza"),
            ("Outros", "Outros"),
        ]
        if all(k != cur_cat for k, _ in cat_opts):
            cat_opts.insert(0, (cur_cat, cur_cat))

        c3 = tk.Frame(r2, bg="#FFFFFF")
        c3.grid(row=0, column=1, sticky="ew")
        _CrispText(c3, text="Categoria *", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        sel_cat = _RoundedSelect(
            c3,
            options=cat_opts,
            selected_key=cur_cat,
            height=36,
            radius=8,
        )
        sel_cat.pack(fill="x")
        sel_cat_ref[0] = sel_cat

        # ── Linha 3 (visível quando Categoria == Insumo): Subcategoria * ──────
        r3 = tk.Frame(content, bg="#FFFFFF")
        _CrispText(r3, text="Subcategoria *", font=_get_font(9), fg="#475569", bg="#FFFFFF").pack(anchor="w", pady=(0, 3))
        sel_sub = _RoundedSelect(
            r3,
            options=[
                ("Insumo", "Insumo"),
                ("Embalagem", "Embalagem"),
            ],
            selected_key=cur_sub,
            height=36,
            radius=8,
        )
        sel_sub.pack(fill="x")
        sel_sub_ref[0] = sel_sub

        sep_bot = tk.Frame(content, bg="#E2E8F0", height=1)
        sep_bot.pack(fill="x", padx=20, pady=(0, 12))

        modal_state = {"h": h, "shown": False}

        def _sync_subcat_row(cat_val: str | None = None):
            cv_cat = str(cat_val if cat_val is not None else (sel_cat.get() or "Insumo")).strip().casefold()
            show_sub = (cv_cat == "insumo")
            if show_sub:
                if not r3.winfo_manager():
                    r3.pack(fill="x", padx=20, pady=(0, 14), before=sep_bot)
            else:
                if r3.winfo_manager():
                    r3.pack_forget()
            new_h = 378 if show_sub else 310
            if new_h != modal_state["h"]:
                modal_state["h"] = new_h
                nbg = _make_modal_bg(new_h)
                dlg._bg_ref = nbg
                bg_cv.configure(height=new_h)
                bg_cv.itemconfig(bg_img_id, image=nbg)
                bg_cv.itemconfig(content_win_id, height=new_h - 12)
                if modal_state["shown"]:
                    nx = max(rx + 8, rx + (rw - w) // 2)
                    ny = max(ry + 8, ry + (rh - new_h) // 2)
                    dlg.geometry(f"{w}x{new_h}+{nx}+{ny}")
                    dlg.update_idletasks()
                    _clip_popup_rounded(dlg, w, new_h, radius=14)

        sel_cat._on_change = lambda val: _sync_subcat_row(val)
        if is_insumo_cat:
            r3.pack(fill="x", padx=20, pady=(0, 14), before=sep_bot)

        # ── Rodapé: [Cancelar] [Salvar Insumo] ───────────────────────────────
        foot = tk.Frame(content, bg="#FFFFFF")
        foot.pack(fill="x", padx=20, pady=(0, 12))

        def _save():
            nome = inp_nome.get().strip()
            if not nome:
                show_app_toast(self._app, self, "Informe o Nome do Insumo.", above_win=dlg)
                inp_nome.focus_input()
                return
            un = sel_un.get() or "g"
            raw_qtd = inp_qtd.get().strip()
            if not raw_qtd:
                show_app_toast(self._app, self, "Informe a Qtd. Embalagem.", above_win=dlg)
                inp_qtd.focus_input()
                return
            qtd_num = _parse_num_br(raw_qtd, -1.0)
            if qtd_num > 0 and all(ch.isdigit() or ch in "., " for ch in raw_qtd):
                emb = f"{_format_qty_num(qtd_num)} {un}"
            else:
                emb = raw_qtd
            cat = sel_cat.get() or "Insumo"
            sub = normalize_insumo_subcategoria(cat, sel_sub.get())
            cu = float((ins or {}).get("custo_unitario") or 0.0)

            save_insumo({
                "id": (ins or {}).get("id"),
                "nome": nome,
                "unidade": un,
                "embalagem_referencia": emb,
                "categoria": cat,
                "subcategoria": sub,
                "custo_unitario": cu,
            })
            _cancel()
            self.refresh_data()
            show_app_toast(
                self._app,
                self,
                f"Insumo '{nome}' atualizado!" if is_edit else f"Insumo '{nome}' cadastrado!",
            )

        _PillButton(
            foot,
            text="Salvar Insumo",
            font=_get_font(9.8, "bold"),
            fg="#FFFFFF",
            bg_hex=_EMERALD_ACCENT,
            hover_hex=_EMERALD_HOVER,
            parent_bg="#FFFFFF",
            radius=8,
            height=36,
            padx=18,
            command=_save,
        ).pack(side="right")

        _PillButton(
            foot,
            text="Cancelar",
            font=_get_font(9.5, "semibold"),
            fg="#1E293B",
            bg_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            parent_bg="#FFFFFF",
            border_hex="#CBD5E1",
            radius=8,
            height=36,
            padx=16,
            command=_cancel,
        ).pack(side="right", padx=(0, 8))

        inp_qtd._ent.bind("<Return>", lambda _e: (_save(), "break")[1])

        reveal_rounded_modal(dlg, scrim, top, w, modal_state["h"], x, y, radius=14)
        modal_state["shown"] = True
        inp_nome.focus_input()
