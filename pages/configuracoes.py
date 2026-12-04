"""
PDV - Ponto de Venda
Página: Configurações do Sistema (Informações da Sessão, Touch Screen, Favoritos Tela Inicial)
Layout fiel à referência ConnectPlug:
- Coluna esquerda (~232px) com:
  * Topo: ‹ VOLTAR (SHIFT + ESC)
  * Menu lateral: Informações da Sessão, Touch Screen, Favoritos Tela Inicial
- Área principal à direita com:
  * Cabeçalho exibindo o título da seção ativa
  * Conteúdo correspondente à aba selecionada
"""

import os
import socket
import datetime
import tkinter as tk
import tkinter.font as tkfont
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from data.sistema_config_db import (
    FAVORITOS_OPTIONS,
    get_default_sistema_config,
    load_sistema_config as _load_sistema_config,
    save_sistema_config as _save_sistema_config,
)
from pages.cliente_cadastro import _DropdownPopup, _make_dropdown_caret_icon


DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
ICONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons")
ABERTURA_FILE = os.path.join(DATA_DIR, "abertura_caixa.json")

_C = {
    "bg":          "#FFFFFF",
    "divider":     "#E2E8F0",
    "nav_hover":   "#F8FAFC",
    "nav_active":  "#EFF6FF",
    "nav_accent":  "#1976D2",
    "title_fg":    "#1E293B",
    "label_fg":    "#1E293B",
    "nav_fg":      "#334155",
    "value_fg":    "#475569",
    "muted_fg":    "#64748B",
    "icon_fg":     "#475569",
    "icon_active": "#0B1B33",
    "blue":        "#1976D2",
    "green":       "#4CAF50",
    "switch_off":  "#CBD5E1",
}

_RESOLVED_FONT_FAMILY = None


def _get_font(size, weight="normal"):
    """Retorna a fonte Roboto oficial do ConnectPlug / Material (com dimensionamento consistente em px)."""
    global _RESOLVED_FONT_FAMILY
    if isinstance(size, (int, float)) and size > 0:
        size = -int(round(size * 96 / 72))
    if _RESOLVED_FONT_FAMILY is None:
        _RESOLVED_FONT_FAMILY = "Roboto"
        try:
            families = set(tkfont.families())
            for f in ("Roboto", "Segoe UI", "Inter"):
                if f in families:
                    _RESOLVED_FONT_FAMILY = f
                    break
        except Exception:
            pass
    if weight == "semibold":
        if _RESOLVED_FONT_FAMILY == "Segoe UI":
            return ("Segoe UI Semibold", size)
        return (_RESOLVED_FONT_FAMILY, size, "bold")
    return (_RESOLVED_FONT_FAMILY, size, weight) if weight != "normal" else (_RESOLVED_FONT_FAMILY, size)


def _format_relative_pt(dt: datetime.datetime) -> str:
    """Formata diferença temporal relativa em português (ex.: 'há poucos segundos')."""
    now = datetime.datetime.now()
    diff = now - dt
    secs = int(max(0, diff.total_seconds()))
    if secs < 60:
        return "há poucos segundos"
    mins = secs // 60
    if mins == 1:
        return "há 1 minuto"
    if mins < 60:
        return f"há {mins} minutos"
    hours = mins // 60
    if hours == 1:
        return "há 1 hora"
    if hours < 24:
        return f"há {hours} horas"
    days = hours // 24
    if days == 1:
        return "há 1 dia"
    if days < 30:
        return f"há {days} dias"
    months = days // 30
    if months == 1:
        return "há 1 mês"
    if months < 12:
        return f"há {months} meses"
    years = days // 365
    return "há 1 ano" if years == 1 else f"há {years} anos"


def _load_abertura_info() -> dict:
    """Lê os dados da última abertura de caixa."""
    if os.path.exists(ABERTURA_FILE):
        try:
            with open(ABERTURA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and data:
                    return data[-1]
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {}


# ─────────────────────────────────────────────────────────────────────────────
# Ícones vetoriais supersampled 4x fiéis à imagem de referência
# ─────────────────────────────────────────────────────────────────────────────

def _make_info_icon(size=(20, 20), color=(71, 85, 105, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = int(2 * scale)
    d.ellipse([pad, pad, w - pad, h - pad], fill=color)
    cx = w // 2
    dot_r = int(1.35 * scale)
    dot_y = int(h * 0.30)
    d.ellipse([cx - dot_r, dot_y - dot_r, cx + dot_r, dot_y + dot_r], fill=(255, 255, 255, 255))
    sw = int(1.25 * scale)
    d.rounded_rectangle(
        [cx - sw, int(h * 0.44), cx + sw, int(h * 0.74)],
        radius=sw,
        fill=(255, 255, 255, 255),
    )
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_touch_icon(size=(20, 20), color=(71, 85, 105, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = int(1.4 * scale)
    cx = int(w * 0.46)
    cy = int(h * 0.28)
    # Halo superior de toque
    r_halo = int(w * 0.21)
    d.arc([cx - r_halo, cy - r_halo, cx + r_halo, cy + r_halo], start=165, end=375, fill=color, width=lw)
    # Dedo indicador limpo + corpo da mão
    fw = int(1.45 * scale)
    d.rounded_rectangle([cx - fw, cy, cx + fw, int(h * 0.62)], radius=fw, fill=color)
    d.rounded_rectangle(
        [int(w * 0.28), int(h * 0.50), int(w * 0.74), int(h * 0.86)],
        radius=int(2.4 * scale),
        fill=color,
    )
    # Polegar esquerdo limpo com ponta arredondada
    px1, py1 = int(w * 0.32), int(h * 0.72)
    px2, py2 = int(w * 0.17), int(h * 0.56)
    d.line([(px1, py1), (px2, py2)], fill=color, width=int(2.4 * scale))
    r_tip = int(1.2 * scale)
    d.ellipse([px2 - r_tip, py2 - r_tip, px2 + r_tip, py2 + r_tip], fill=color)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_star_icon(size=(20, 20), color=(71, 85, 105, 255), master=None):
    import math
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = w / 2.0, h / 2.0 + scale * 0.4
    r_out = min(w, h) * 0.40
    r_in = r_out * 0.44
    pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    pts.append(pts[0])
    d.line(pts, fill=color, width=int(1.45 * scale), joint="curve")
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_storefront_icon(size=(44, 38), master=None):
    """Desenha ilustração nítida (supersampled 8x) da fachada da loja."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    d.rounded_rectangle([int(w * 0.05), int(h * 0.85), int(w * 0.95), int(h * 0.93)], radius=scale, fill=(203, 213, 225, 255))
    d.rectangle([int(w * 0.12), int(h * 0.38), int(w * 0.88), int(h * 0.85)], fill=(128, 203, 196, 255))
    d.rectangle([int(w * 0.18), int(h * 0.52), int(w * 0.38), int(h * 0.85)], fill=(141, 110, 99, 255))
    d.rectangle(
        [int(w * 0.46), int(h * 0.50), int(w * 0.80), int(h * 0.72)],
        fill=(224, 242, 254, 255),
        outline=(71, 85, 105, 255),
        width=int(1.1 * scale),
    )
    d.rounded_rectangle([int(w * 0.32), int(h * 0.07), int(w * 0.68), int(h * 0.23)], radius=2 * scale, fill=(51, 65, 85, 255))
    stripes = 6
    ax1, ax2 = int(w * 0.08), int(w * 0.92)
    ay1, ay2 = int(h * 0.22), int(h * 0.41)
    sw = (ax2 - ax1) / stripes
    for i in range(stripes):
        col = (229, 57, 53, 255) if i % 2 == 0 else (248, 250, 252, 255)
        d.rectangle([int(ax1 + i * sw), ay1, int(ax1 + (i + 1) * sw), ay2], fill=col)
    d.rectangle([ax1, ay1, ax2, ay2], outline=(100, 116, 139, 200), width=int(0.9 * scale))

    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_checkbox_img(checked: bool, size: int = 20, color_rgb=(25, 118, 210, 255), master=None):
    """Gera imagem supersampled 4x nítida para checkbox marcado ou desmarcado."""
    scale = 4
    s = size * scale
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = int(1.5 * scale)
    rad = int(3 * scale)
    if checked:
        d.rounded_rectangle([pad, pad, s - pad - 1, s - pad - 1], radius=rad, fill=color_rgb)
        lw = int(2.2 * scale)
        d.line(
            [(int(s * 0.27), int(s * 0.52)), (int(s * 0.44), int(s * 0.69)), (int(s * 0.74), int(s * 0.33))],
            fill=(255, 255, 255, 255),
            width=lw,
            joint="curve",
        )
    else:
        d.rounded_rectangle(
            [pad, pad, s - pad - 1, s - pad - 1],
            radius=rad,
            fill=(255, 255, 255, 255),
            outline=(100, 116, 139, 255),
            width=int(1.6 * scale),
        )
    return ImageTk.PhotoImage(im.resize((size, size), Image.Resampling.LANCZOS), master=master)


class _CheckBox(tk.Label):
    """Checkbox vetorial nítido (20x20 supersampled 4x) no padrão visual do sistema."""

    def __init__(self, parent, initial: bool = False, on_toggle=None, bg="#FFFFFF", checked_rgb=(25, 118, 210, 255)):
        self._state = bool(initial)
        self._on_toggle = on_toggle
        super().__init__(parent, bg=bg, bd=0, cursor="hand2")
        self._img_off = _make_checkbox_img(False, size=20, master=self)
        self._img_on = _make_checkbox_img(True, size=20, color_rgb=checked_rgb, master=self)
        self._draw()
        self.bind("<Button-1>", self.toggle)

    def _draw(self):
        self.configure(image=self._img_on if self._state else self._img_off)

    def toggle(self, _=None):
        self._state = not self._state
        self._draw()
        if callable(self._on_toggle):
            self._on_toggle(self._state)

    def set(self, val: bool):
        self._state = bool(val)
        self._draw()


class _FavoriteSlotDropdown(tk.Frame):
    """Seletor Material com rótulo flutuante para configurar um slot favorito da Tela Inicial."""

    _CLEAR_LABEL = "(Nenhum)"

    def __init__(self, parent, placeholder: str, initial: str = "", on_change=None, enabled: bool = True):
        super().__init__(parent, bg=_C["bg"], height=46)
        self.pack_propagate(False)
        self.grid_propagate(False)
        self._placeholder = placeholder
        self._value = initial if initial in FAVORITOS_OPTIONS else ""
        self._on_change = on_change
        self._enabled = bool(enabled)
        self._popup = None

        self._img_down = _make_dropdown_caret_icon("down", "#64748B", size=(10, 5), master=self)
        self._img_down_dis = _make_dropdown_caret_icon("down", "#CBD5E1", size=(10, 5), master=self)
        self._img_up = _make_dropdown_caret_icon("up", _C["blue"], size=(10, 5), master=self)

        self.lbl_top = tk.Label(
            self,
            text=placeholder,
            font=_get_font(8.5),
            fg=_C["muted_fg"],
            bg=_C["bg"],
            anchor="w",
            bd=0,
        )

        self.row = tk.Frame(self, bg=_C["bg"], cursor="hand2" if self._enabled else "arrow")
        self.row.place(x=0, y=17, relwidth=1.0, height=25)

        self.val_lbl = tk.Label(
            self.row,
            text="",
            font=_get_font(10.5),
            fg=_C["label_fg"],
            bg=_C["bg"],
            anchor="w",
            bd=0,
        )
        self.val_lbl.pack(side="left", fill="x", expand=True)

        self.arrow = tk.Label(self.row, image=self._img_down, bg=_C["bg"], bd=0)
        self.arrow.pack(side="right", padx=(4, 4))

        line_wrap = tk.Frame(self, bg=_C["bg"], height=2)
        line_wrap.place(relx=0, rely=1.0, relwidth=1.0, anchor="sw", height=2)
        line_wrap.pack_propagate(False)
        self.line = tk.Frame(line_wrap, bg="#CBD5E1", height=1)
        self.line.pack(side="bottom", fill="x")

        for w in (self, self.lbl_top, self.row, self.val_lbl, self.arrow):
            w.bind("<Button-1>", self._toggle_popup)

        self._sync_visual()

    def _sync_visual(self, is_open: bool = False):
        has_val = bool(self._value)
        cursor = "hand2" if self._enabled else "arrow"
        self.row.configure(cursor=cursor)
        self.val_lbl.configure(cursor=cursor)
        self.arrow.configure(cursor=cursor)

        if has_val:
            self.lbl_top.configure(
                fg=_C["blue"] if is_open else (_C["muted_fg"] if self._enabled else "#94A3B8"),
                cursor=cursor,
            )
            self.lbl_top.place(x=0, y=0)
            self.val_lbl.configure(
                text=self._value,
                fg=_C["label_fg"] if self._enabled else "#94A3B8",
            )
        else:
            self.lbl_top.place_forget()
            self.val_lbl.configure(
                text=self._placeholder,
                fg=_C["muted_fg"] if self._enabled else "#CBD5E1",
            )

        if is_open:
            self.line.configure(bg=_C["blue"], height=2)
            self.arrow.configure(image=self._img_up)
        else:
            self.line.configure(bg="#CBD5E1" if self._enabled else "#E2E8F0", height=1)
            self.arrow.configure(image=self._img_down if self._enabled else self._img_down_dis)

    def _toggle_popup(self, _=None):
        if not self._enabled:
            return
        if self._popup and self._popup.winfo_exists():
            self._popup._close()
            return

        self._sync_visual(is_open=True)
        opts = [self._CLEAR_LABEL] + [o for o in FAVORITOS_OPTIONS if o]
        cur = self._value if self._value else self._CLEAR_LABEL
        self._popup = _DropdownPopup(
            parent_dropdown=self,
            options=opts,
            current=cur,
            on_select=self._select,
            max_visible=7,
        )

    def _select(self, picked: str):
        new_val = "" if picked == self._CLEAR_LABEL else picked
        self._value = new_val
        self._sync_visual(is_open=False)
        if callable(self._on_change):
            self._on_change(new_val)

    def _on_popup_closed(self):
        try:
            self._popup = None
            self._sync_visual(is_open=False)
        except Exception:
            pass

    def set_value(self, val: str):
        self._value = val if val in FAVORITOS_OPTIONS else ""
        self._sync_visual(is_open=False)

    def set_enabled(self, enabled: bool):
        self._enabled = bool(enabled)
        if not self._enabled and self._popup and self._popup.winfo_exists():
            self._popup._close()
        self._sync_visual(is_open=False)

    def get(self) -> str:
        return self._value


class _ToggleSwitch(tk.Canvas):
    """Switch deslizante limpo para opções booleanas."""

    def __init__(self, parent, initial: bool = False, on_toggle=None, bg="#FFFFFF"):
        super().__init__(parent, width=42, height=24, bg=bg, bd=0, highlightthickness=0, cursor="hand2")
        self._state = bool(initial)
        self._on_toggle = on_toggle
        self._draw()
        self.bind("<Button-1>", self._toggle)

    def _draw(self):
        self.delete("all")
        track_col = _C["green"] if self._state else _C["switch_off"]
        self.create_oval(2, 3, 20, 21, fill=track_col, outline="")
        self.create_oval(22, 3, 40, 21, fill=track_col, outline="")
        self.create_rectangle(11, 3, 31, 21, fill=track_col, outline="")
        kx = 22 if self._state else 4
        self.create_oval(kx, 5, kx + 14, 19, fill="#FFFFFF", outline="")

    def _toggle(self, _=None):
        self._state = not self._state
        self._draw()
        if callable(self._on_toggle):
            self._on_toggle(self._state)

    def set(self, val: bool):
        self._state = bool(val)
        self._draw()


# ─────────────────────────────────────────────────────────────────────────────
# Página Principal: Configurações
# ─────────────────────────────────────────────────────────────────────────────

class ConfiguracoesPage(ctk.CTkFrame):
    """Tela de Configurações do Sistema fiel ao ConnectPlug."""

    _TABS = [
        ("sessao",    "Informações da Sessão"),
        ("touch",     "Touch Screen"),
        ("favoritos", "Favoritos Tela Inicial"),
    ]

    def __init__(self, parent, navigate_callback=None, app=None, **kw):
        super().__init__(parent, fg_color=_C["bg"], corner_radius=0, **kw)
        self._nav = navigate_callback or (lambda _: None)
        self._app = app
        self._return_to = "home"
        self._active_tab = "sessao"
        self._sys_cfg = _load_sistema_config()

        self._load_icons()
        self._build_ui()
        self.select_tab("sessao")

    def _load_icons(self):
        self._ico_chevron = None
        chev_path = os.path.join(ICONS_DIR, "icon_blue_chevron.png")
        if os.path.exists(chev_path):
            try:
                im = Image.open(chev_path).convert("RGBA")
                self._ico_chevron = ImageTk.PhotoImage(im, master=self)
            except Exception:
                pass

        self._tab_icons = {
            "sessao":    _make_info_icon((20, 20), color=(71, 85, 105, 255), master=self),
            "touch":     _make_touch_icon((20, 20), color=(71, 85, 105, 255), master=self),
            "favoritos": _make_star_icon((20, 20), color=(71, 85, 105, 255), master=self),
        }
        self._tab_icons_active = {
            "sessao":    _make_info_icon((20, 20), color=(25, 118, 210, 255), master=self),
            "touch":     _make_touch_icon((20, 20), color=(25, 118, 210, 255), master=self),
            "favoritos": _make_star_icon((20, 20), color=(25, 118, 210, 255), master=self),
        }
        self._ico_store = _make_storefront_icon((44, 38), master=self)

    def _build_ui(self):
        # ── Coluna Esquerda: Navegação ────────────────────────────────────────
        self._left_col = tk.Frame(self, bg=_C["bg"], width=248)
        self._left_col.pack(side="left", fill="y")
        self._left_col.pack_propagate(False)

        # Divisor vertical 1px entre coluna esquerda e conteúdo
        tk.Frame(self, bg=_C["divider"], width=1).pack(side="left", fill="y")

        # ── Coluna Direita: Cabeçalho + Conteúdo ──────────────────────────────
        self._right_col = tk.Frame(self, bg=_C["bg"])
        self._right_col.pack(side="left", fill="both", expand=True)

        # Topo esquerdo: ‹ VOLTAR (SHIFT + ESC)
        voltar_wrap = tk.Frame(self._left_col, bg=_C["bg"], height=54)
        voltar_wrap.pack(side="top", fill="x")
        voltar_wrap.pack_propagate(False)

        self.btn_voltar = tk.Frame(voltar_wrap, bg=_C["bg"], cursor="hand2")
        self.btn_voltar.pack(fill="both", expand=True)

        if self._ico_chevron:
            lbl_arr = tk.Label(self.btn_voltar, image=self._ico_chevron, bg=_C["bg"], bd=0)
        else:
            lbl_arr = tk.Label(self.btn_voltar, text="‹", font=_get_font(14, "bold"), fg=_C["blue"], bg=_C["bg"], bd=0)
        lbl_arr.pack(side="left", padx=(16, 10))

        txt_box = tk.Frame(self.btn_voltar, bg=_C["bg"])
        txt_box.pack(side="left")

        lbl_v = tk.Label(txt_box, text="VOLTAR", font=_get_font(10), fg="#334155", bg=_C["bg"], bd=0, anchor="w")
        lbl_v.pack(anchor="w")

        lbl_sc = tk.Label(txt_box, text="(SHIFT + ESC)", font=_get_font(8), fg=_C["muted_fg"], bg=_C["bg"], bd=0, anchor="w")
        lbl_sc.pack(anchor="w")

        for w in (self.btn_voltar, lbl_arr, txt_box, lbl_v, lbl_sc):
            w.bind("<Button-1>", lambda _: self._on_voltar())
            w.bind("<Enter>", lambda _: [x.configure(bg=_C["nav_hover"]) for x in (self.btn_voltar, lbl_arr, txt_box, lbl_v, lbl_sc)])
            w.bind("<Leave>", lambda _: [x.configure(bg=_C["bg"]) for x in (self.btn_voltar, lbl_arr, txt_box, lbl_v, lbl_sc)])

        tk.Frame(self._left_col, bg=_C["divider"], height=1).pack(side="top", fill="x")

        # Itens do menu lateral
        self._nav_items = {}
        nav_list = tk.Frame(self._left_col, bg=_C["bg"])
        nav_list.pack(side="top", fill="both", expand=True, pady=(6, 0))

        for tab_id, label_txt in self._TABS:
            row = tk.Frame(nav_list, bg=_C["bg"], height=48, cursor="hand2")
            row.pack(side="top", fill="x")
            row.pack_propagate(False)

            accent = tk.Frame(row, bg=_C["bg"], width=3)
            accent.pack(side="left", fill="y")

            ico = tk.Label(row, image=self._tab_icons[tab_id], bg=_C["bg"], bd=0)
            ico.pack(side="left", padx=(14, 12))

            lbl = tk.Label(row, text=label_txt, font=_get_font(10.5), fg=_C["nav_fg"], bg=_C["bg"], anchor="w", bd=0)
            lbl.pack(side="left", fill="x", expand=True)

            self._nav_items[tab_id] = (row, accent, ico, lbl)

            def _enter(_, tid=tab_id):
                if tid != self._active_tab:
                    r, ac, ic, lb = self._nav_items[tid]
                    for w in (r, ac, ic, lb):
                        w.configure(bg=_C["nav_hover"])

            def _leave(_, tid=tab_id):
                if tid != self._active_tab:
                    r, ac, ic, lb = self._nav_items[tid]
                    for w in (r, ac, ic, lb):
                        w.configure(bg=_C["bg"])

            for w in (row, accent, ico, lbl):
                w.bind("<Button-1>", lambda _, tid=tab_id: self.select_tab(tid))
                w.bind("<Enter>", _enter)
                w.bind("<Leave>", _leave)

        # Topo direito: Título da seção
        hdr = tk.Frame(self._right_col, bg=_C["bg"], height=54)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)

        self._lbl_section_title = tk.Label(
            hdr,
            text="Informações da Sessão",
            font=_get_font(13.5),
            fg=_C["title_fg"],
            bg=_C["bg"],
            anchor="w",
            bd=0,
        )
        self._lbl_section_title.pack(side="left", padx=20)

        tk.Frame(self._right_col, bg=_C["divider"], height=1).pack(side="top", fill="x")

        # Área dinâmica de conteúdo
        self._content_area = tk.Frame(self._right_col, bg=_C["bg"])
        self._content_area.pack(side="top", fill="both", expand=True)

    # ── Navegação entre abas ─────────────────────────────────────────────────

    def select_tab(self, tab_id: str):
        """Alterna a aba visível e atualiza estilo da barra lateral."""
        self.close_active_popups()
        self._active_tab = tab_id
        titles = dict(self._TABS)
        if hasattr(self, "_lbl_section_title"):
            self._lbl_section_title.configure(text=titles.get(tab_id, "Configurações"))

        for tid, (r, ac, ic, lb) in self._nav_items.items():
            active = (tid == tab_id)
            bg = _C["nav_active"] if active else _C["bg"]
            fg = _C["icon_active"] if active else _C["nav_fg"]
            for w in (r, ic, lb):
                w.configure(bg=bg)
            ic.configure(image=self._tab_icons_active[tid] if active else self._tab_icons[tid])
            ac.configure(bg=_C["nav_accent"] if active else _C["bg"])
            lb.configure(fg=fg, font=_get_font(10.5))

        for ch in self._content_area.winfo_children():
            ch.destroy()

        if tab_id == "sessao":
            self._build_sessao_tab()
        elif tab_id == "touch":
            self._build_touch_tab()
        elif tab_id == "favoritos":
            self._build_favoritos_tab()

    def refresh_info(self):
        """Atualiza os dados da sessão ao reentrar na página."""
        if self._active_tab == "sessao":
            self.select_tab("sessao")

    def close_active_popups(self) -> bool:
        """Fecha qualquer dropdown aberto na aba Favoritos ao sair da página ou trocar de aba."""
        closed = False
        for sw in getattr(self, "_fav_slot_widgets", []):
            pop = getattr(sw, "_popup", None)
            if pop is not None:
                try:
                    pop._close()
                    closed = True
                except Exception:
                    pass
        return closed

    def set_return_to(self, page_id: str):
        self._return_to = page_id or "home"

    def _on_voltar(self):
        target = getattr(self, "_return_to", "home") or "home"
        self._nav(target)

    # ── Aba 1: Informações da Sessão ─────────────────────────────────────────

    def _build_sessao_tab(self):
        ab = _load_abertura_info()
        caixa_nome = ab.get("caixa") or "PDV - Teste 1"
        usuario_nome = ab.get("usuario") or "Conta Teste"
        if self._app and getattr(self._app, "active_vendedor", None) and not ab.get("usuario"):
            usuario_nome = self._app.active_vendedor.get("nome", usuario_nome)

        # Formata data/hora da abertura com tempo relativo
        data_str = ab.get("data", "")
        hora_str = ab.get("hora", "")
        abertura_txt = "—"
        if data_str and hora_str:
            try:
                dt_ab = datetime.datetime.strptime(f"{data_str} {hora_str}", "%d/%m/%Y %H:%M:%S")
                abertura_txt = f"{dt_ab.strftime('%d/%m/%Y %H:%M')} {_format_relative_pt(dt_ab)}"
            except ValueError:
                try:
                    dt_ab = datetime.datetime.strptime(f"{data_str} {hora_str}", "%d/%m/%Y %H:%M")
                    abertura_txt = f"{dt_ab.strftime('%d/%m/%Y %H:%M')} {_format_relative_pt(dt_ab)}"
                except ValueError:
                    abertura_txt = f"{data_str} {hora_str}".strip()

        terminal_nome = socket.gethostname() or "-"
        sync_raw = self._sys_cfg.get("ultima_sincronizacao", "")
        sync_txt = "Nenhuma sincronização registrada"
        if sync_raw:
            try:
                dt_sync = datetime.datetime.fromisoformat(sync_raw)
                sync_txt = f"{dt_sync.strftime('%d/%m/%Y %H:%M')} {_format_relative_pt(dt_sync)}"
            except Exception:
                sync_txt = str(sync_raw)

        # Faixa superior da loja (ícone loja + nome)
        store_row = tk.Frame(self._content_area, bg=_C["bg"], height=60)
        store_row.pack(side="top", fill="x")
        store_row.pack_propagate(False)

        lbl_store_ico = tk.Label(store_row, image=self._ico_store, bg=_C["bg"], bd=0)
        lbl_store_ico.pack(side="left", padx=(16, 12))

        tk.Label(
            store_row,
            text=f"Pães Carioca ({caixa_nome})",
            font=_get_font(12),
            fg=_C["title_fg"],
            bg=_C["bg"],
            bd=0,
        ).pack(side="left")

        tk.Frame(self._content_area, bg=_C["divider"], height=1).pack(side="top", fill="x")

        # Bloco das informações da sessão
        info_box = tk.Frame(self._content_area, bg=_C["bg"])
        info_box.pack(side="top", fill="both", expand=True, padx=22, pady=20)

        rows = [
            ("Nome do caixa",                caixa_nome),
            ("Usuário que abriu o caixa",    usuario_nome),
            ("Data da abertura do caixa",    abertura_txt),
            ("Nome do terminal",             terminal_nome),
            ("Data da última sincronização", sync_txt),
        ]
        for titulo, valor in rows:
            item = tk.Frame(info_box, bg=_C["bg"])
            item.pack(side="top", fill="x", pady=(0, 18))

            tk.Label(
                item,
                text=titulo,
                font=_get_font(10.5),
                fg=_C["label_fg"],
                bg=_C["bg"],
                anchor="w",
                bd=0,
            ).pack(fill="x")

            tk.Label(
                item,
                text=valor,
                font=_get_font(9.5),
                fg=_C["muted_fg"],
                bg=_C["bg"],
                anchor="w",
                bd=0,
            ).pack(fill="x", pady=(3, 0))

    # ── Aba 2: Touch Screen ──────────────────────────────────────────────────

    def _build_touch_tab(self):
        box = tk.Frame(self._content_area, bg=_C["bg"])
        box.pack(side="top", fill="both", expand=True, padx=22, pady=18)

        tk.Label(
            box,
            text="Geral",
            font=_get_font(9.5),
            fg=_C["muted_fg"],
            bg=_C["bg"],
            anchor="w",
            bd=0,
        ).pack(fill="x", pady=(0, 16))

        row = tk.Frame(box, bg=_C["bg"], cursor="hand2")
        row.pack(side="top", fill="x")

        def _on_chk(val):
            self._sys_cfg["aumentar_barra_rolagem"] = val
            _save_sistema_config(self._sys_cfg)

        chk = _CheckBox(
            row,
            initial=self._sys_cfg.get("aumentar_barra_rolagem", False),
            on_toggle=_on_chk,
            bg=_C["bg"],
        )
        chk.pack(side="left", anchor="n", padx=(2, 18), pady=(4, 0))
        self._chk_touch_scroll = chk

        txt_col = tk.Frame(row, bg=_C["bg"], cursor="hand2")
        txt_col.pack(side="left", fill="x", expand=True)

        lbl_t = tk.Label(
            txt_col,
            text="Aumentar o tamanho da barra de rolagem",
            font=_get_font(10.5),
            fg=_C["label_fg"],
            bg=_C["bg"],
            anchor="w",
            bd=0,
            cursor="hand2",
        )
        lbl_t.pack(fill="x")

        lbl_d = tk.Label(
            txt_col,
            text="Isso pode facilitar o seu manuseio quando está em telas touch screen",
            font=_get_font(9.5),
            fg=_C["muted_fg"],
            bg=_C["bg"],
            anchor="w",
            bd=0,
            cursor="hand2",
        )
        lbl_d.pack(fill="x", pady=(3, 0))

        for w in (row, txt_col, lbl_t, lbl_d):
            w.bind("<Button-1>", chk.toggle)

    # ── Aba 3: Favoritos Tela Inicial ────────────────────────────────────────

    def _sync_home_favorites(self):
        """Notifica a HomePage (se instanciada) para reconstruir os cards favoritos."""
        try:
            if self._app and hasattr(self._app, "_pages"):
                home_page = self._app._pages.get("home")
                if home_page and hasattr(home_page, "reload_layout"):
                    home_page.reload_layout()
        except Exception:
            pass

    def _build_favoritos_tab(self):
        box = tk.Frame(self._content_area, bg=_C["bg"])
        box.pack(side="top", fill="both", expand=True, padx=22, pady=18)

        tk.Label(
            box,
            text="Geral",
            font=_get_font(9.5),
            fg=_C["muted_fg"],
            bg=_C["bg"],
            anchor="w",
            bd=0,
        ).pack(fill="x", pady=(0, 14))

        # Checkbox: Usar a nova tela inicial (verde #4CAF50 como na referência)
        row_top = tk.Frame(box, bg=_C["bg"], cursor="hand2")
        row_top.pack(side="top", fill="x", pady=(0, 22))

        use_new = bool(self._sys_cfg.get("usar_nova_tela_inicial", True))
        self._fav_slot_widgets = []

        def _on_toggle_new(val):
            self._sys_cfg["usar_nova_tela_inicial"] = val
            _save_sistema_config(self._sys_cfg)
            for sw in self._fav_slot_widgets:
                sw.set_enabled(val)
            self._sync_home_favorites()

        chk = _CheckBox(
            row_top,
            initial=use_new,
            on_toggle=_on_toggle_new,
            bg=_C["bg"],
            checked_rgb=(76, 175, 80, 255),
        )
        chk.pack(side="left", anchor="n", padx=(2, 18), pady=(4, 0))
        self._chk_nova_home = chk

        txt_col = tk.Frame(row_top, bg=_C["bg"], cursor="hand2")
        txt_col.pack(side="left", fill="x", expand=True)

        lbl_t = tk.Label(
            txt_col,
            text="Usar a nova tela inicial",
            font=_get_font(10.5),
            fg=_C["label_fg"],
            bg=_C["bg"],
            anchor="w",
            bd=0,
            cursor="hand2",
        )
        lbl_t.pack(fill="x")

        lbl_d = tk.Label(
            txt_col,
            text="Você pode personalizar seus botões favoritos",
            font=_get_font(9.5),
            fg=_C["muted_fg"],
            bg=_C["bg"],
            anchor="w",
            bd=0,
            cursor="hand2",
        )
        lbl_d.pack(fill="x", pady=(2, 0))

        for w in (row_top, txt_col, lbl_t, lbl_d):
            w.bind("<Button-1>", chk.toggle)

        # Grid 2 colunas: Primeira coluna | Segunda coluna
        cols = tk.Frame(box, bg=_C["bg"])
        cols.pack(side="top", fill="x")
        cols.grid_columnconfigure(0, weight=1, uniform="fav_cols")
        cols.grid_columnconfigure(1, weight=1, uniform="fav_cols")

        col1 = tk.Frame(cols, bg=_C["bg"])
        col1.grid(row=0, column=0, sticky="nsew", padx=(0, 18))

        col2 = tk.Frame(cols, bg=_C["bg"])
        col2.grid(row=0, column=1, sticky="nsew", padx=(18, 0))

        row_names = ["Primeira linha", "Segunda linha", "Terceira linha"]
        for col_frame, col_title, col_key in (
            (col1, "Primeira coluna", "favoritos_col1"),
            (col2, "Segunda coluna",  "favoritos_col2"),
        ):
            tk.Label(
                col_frame,
                text=col_title,
                font=_get_font(9.5),
                fg=_C["muted_fg"],
                bg=_C["bg"],
                anchor="w",
                bd=0,
            ).pack(fill="x", pady=(0, 12))

            slots = self._sys_cfg.setdefault(col_key, ["", "", ""])
            for idx, rname in enumerate(row_names):
                def _on_slot_chg(new_val, ck=col_key, i=idx):
                    self._sys_cfg[ck][i] = new_val
                    _save_sistema_config(self._sys_cfg)
                    self._sync_home_favorites()

                dd = _FavoriteSlotDropdown(
                    col_frame,
                    placeholder=rname,
                    initial=slots[idx] if idx < len(slots) else "",
                    on_change=_on_slot_chg,
                    enabled=use_new,
                )
                dd.pack(fill="x", pady=(0, 14))
                self._fav_slot_widgets.append(dd)

        # Botão centralizado: RESTAURAR FAVORITOS PADRÃO
        btn_wrap = tk.Frame(box, bg=_C["bg"])
        btn_wrap.pack(side="top", fill="x", pady=(12, 0))

        btn_reset = tk.Label(
            btn_wrap,
            text="RESTAURAR FAVORITOS PADRÃO",
            font=_get_font(9.5),
            fg=_C["nav_fg"],
            bg=_C["bg"],
            cursor="hand2",
            padx=14,
            pady=8,
            bd=0,
        )
        btn_reset.pack(anchor="center")

        def _restore_defaults(_=None):
            defs = get_default_sistema_config()
            self._sys_cfg["usar_nova_tela_inicial"] = defs["usar_nova_tela_inicial"]
            self._sys_cfg["favoritos_col1"] = list(defs["favoritos_col1"])
            self._sys_cfg["favoritos_col2"] = list(defs["favoritos_col2"])
            _save_sistema_config(self._sys_cfg)
            self._chk_nova_home.set(True)
            all_vals = defs["favoritos_col1"] + defs["favoritos_col2"]
            for sw, val in zip(self._fav_slot_widgets, all_vals):
                sw.set_enabled(True)
                sw.set_value(val)
            self._sync_home_favorites()

        btn_reset.bind("<Button-1>", _restore_defaults)
        btn_reset.bind("<Enter>", lambda _: btn_reset.configure(fg=_C["blue"], bg=_C["nav_hover"]))
        btn_reset.bind("<Leave>", lambda _: btn_reset.configure(fg=_C["nav_fg"], bg=_C["bg"]))
