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
    get_complemento_config,
    get_default_sistema_config,
    get_empresa_config,
    load_sistema_config as _load_sistema_config,
    save_complemento_config,
    save_empresa_config,
    save_sistema_config as _save_sistema_config,
)
from pages.cliente_cadastro import _DropdownPopup, _make_dropdown_caret_icon
from components.page_header import HEADER_STYLE, get_header_font, StandardBackButton


from config import get_data_dir

DATA_DIR = get_data_dir()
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


def _make_store_form_icon(size=(20, 20), color=(71, 85, 105, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = int(1.5 * scale)
    d.rounded_rectangle([int(w * 0.14), int(h * 0.18), int(w * 0.86), int(h * 0.84)], radius=int(2.2 * scale), outline=color, width=lw)
    d.line([(int(w * 0.14), int(h * 0.38)), (int(w * 0.86), int(h * 0.38))], fill=color, width=lw)
    d.rectangle([int(w * 0.28), int(h * 0.54), int(w * 0.48), int(h * 0.84)], fill=color)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_complemento_icon(size=(20, 20), color=(71, 85, 105, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = int(1.55 * scale)
    for idx_y, kx in ((0.28, 0.64), (0.52, 0.36), (0.76, 0.58)):
        yy = int(h * idx_y)
        d.line([(int(w * 0.14), yy), (int(w * 0.86), yy)], fill=color, width=lw)
        r = int(2.2 * scale)
        cx = int(w * kx)
        d.ellipse([cx - r, yy - r, cx + r, yy + r], fill=(255, 255, 255, 255), outline=color, width=lw)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_cloud_icon(size=(20, 20), color=(71, 85, 105, 255), master=None):
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([int(w * 0.12), int(h * 0.40), int(w * 0.48), int(h * 0.76)], fill=color)
    d.ellipse([int(w * 0.28), int(h * 0.22), int(w * 0.68), int(h * 0.64)], fill=color)
    d.ellipse([int(w * 0.52), int(h * 0.38), int(w * 0.88), int(h * 0.76)], fill=color)
    d.rectangle([int(w * 0.28), int(h * 0.52), int(w * 0.72), int(h * 0.76)], fill=color)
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
        ("sessao",      "Informações da Sessão"),
        ("empresa",     "Dados da Empresa"),
        ("complemento", "Complemento"),
        ("nuvem",       "Banco & Sincronização"),
        ("touch",       "Touch Screen"),
        ("favoritos",   "Favoritos Tela Inicial"),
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
            "sessao":      _make_info_icon((20, 20), color=(71, 85, 105, 255), master=self),
            "empresa":     _make_store_form_icon((20, 20), color=(71, 85, 105, 255), master=self),
            "complemento": _make_complemento_icon((20, 20), color=(71, 85, 105, 255), master=self),
            "nuvem":       _make_cloud_icon((20, 20), color=(71, 85, 105, 255), master=self),
            "touch":       _make_touch_icon((20, 20), color=(71, 85, 105, 255), master=self),
            "favoritos":   _make_star_icon((20, 20), color=(71, 85, 105, 255), master=self),
        }
        self._tab_icons_active = {
            "sessao":      _make_info_icon((20, 20), color=(25, 118, 210, 255), master=self),
            "empresa":     _make_store_form_icon((20, 20), color=(25, 118, 210, 255), master=self),
            "complemento": _make_complemento_icon((20, 20), color=(25, 118, 210, 255), master=self),
            "nuvem":       _make_cloud_icon((20, 20), color=(25, 118, 210, 255), master=self),
            "touch":       _make_touch_icon((20, 20), color=(25, 118, 210, 255), master=self),
            "favoritos":   _make_star_icon((20, 20), color=(25, 118, 210, 255), master=self),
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

        # Topo esquerdo: < VOLTAR (SHIFT + ESC) padrão
        voltar_wrap = tk.Frame(self._left_col, bg=HEADER_STYLE["bg"], height=HEADER_STYLE["height"])
        voltar_wrap.pack(side="top", fill="x")
        voltar_wrap.pack_propagate(False)

        self.btn_voltar = StandardBackButton(voltar_wrap, command=self._on_voltar, width=232, show_divider=False)
        self.btn_voltar.pack(fill="both", expand=True)

        tk.Frame(self._left_col, bg=HEADER_STYLE["divider"], height=1).pack(side="top", fill="x")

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
        hdr = tk.Frame(self._right_col, bg=HEADER_STYLE["bg"], height=HEADER_STYLE["height"])
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)

        self._lbl_section_title = tk.Label(
            hdr,
            text="Informações da Sessão",
            font=get_header_font(15, "bold"),
            fg=HEADER_STYLE["title_fg"],
            bg=HEADER_STYLE["bg"],
            anchor="w",
            bd=0,
        )
        self._lbl_section_title.pack(side="left", padx=20)

        tk.Frame(self._right_col, bg=HEADER_STYLE["divider"], height=1).pack(side="top", fill="x")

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

        if hasattr(self, "_content_area"):
            self._content_area.configure(bg="#F6F4ED" if tab_id == "nuvem" else _C["bg"])

        if tab_id == "sessao":
            self._build_sessao_tab()
        elif tab_id == "empresa":
            self._build_empresa_tab()
        elif tab_id == "complemento":
            self._build_complemento_tab()
        elif tab_id == "nuvem":
            self._build_nuvem_tab()
        elif tab_id == "touch":
            self._build_touch_tab()
        elif tab_id == "favoritos":
            self._build_favoritos_tab()

    def refresh_info(self):
        """Atualiza os dados da sessão ao reentrar na página."""
        if self._active_tab in ("sessao", "nuvem"):
            self.select_tab(self._active_tab)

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
        from data.pdvs_db import get_current_session_pdv_name
        ab = _load_abertura_info()
        caixa_nome = ab.get("caixa") or get_current_session_pdv_name()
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
        self._sys_cfg = _load_sistema_config()
        sync_raw = self._sys_cfg.get("ultima_sincronizacao", "")
        sync_txt = "Nenhuma sincronização registrada"
        if sync_raw:
            try:
                dt_sync = datetime.datetime.fromisoformat(sync_raw)
                sync_txt = f"{dt_sync.strftime('%d/%m/%Y %H:%M')} {_format_relative_pt(dt_sync)}"
            except Exception:
                sync_txt = str(sync_raw)

        try:
            from data.cloud_sync import get_sync_status
            st_cloud = get_sync_status()
            if st_cloud["connected"]:
                modo_banco_txt = f"Firebase Firestore conectado • Fila pendente: {st_cloud['pending_count']}"
            elif st_cloud["has_credentials"]:
                modo_banco_txt = f"Modo offline local (aguardando internet) • Fila pendente: {st_cloud['pending_count']}"
            else:
                modo_banco_txt = f"Modo 100% offline em JSON local • Fila pendente: {st_cloud['pending_count']}"
        except Exception:
            modo_banco_txt = "Modo offline em JSON local"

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

        btn_ger_pdv = tk.Label(
            store_row,
            text="Gerenciar / Renomear PDVs",
            font=_get_font(9.5, "semibold"),
            fg=_C["blue"],
            bg=_C["bg"],
            cursor="hand2",
            padx=12,
            pady=6,
            bd=0,
        )
        btn_ger_pdv.pack(side="right", padx=(6, 20))
        btn_ger_pdv.bind("<Enter>", lambda _e: btn_ger_pdv.configure(bg=_C["nav_active"]))
        btn_ger_pdv.bind("<Leave>", lambda _e: btn_ger_pdv.configure(bg=_C["bg"]))
        btn_ger_pdv.bind("<Button-1>", lambda _e: self._nav("admin_pdvs"))

        btn_chk_upd = tk.Label(
            store_row,
            text="Verificar atualizações",
            font=_get_font(9.5, "semibold"),
            fg=_C["blue"],
            bg=_C["bg"],
            cursor="hand2",
            padx=12,
            pady=6,
            bd=0,
        )
        btn_chk_upd.pack(side="right", padx=(0, 4))
        btn_chk_upd.bind("<Enter>", lambda _e: btn_chk_upd.configure(bg=_C["nav_active"]))
        btn_chk_upd.bind("<Leave>", lambda _e: btn_chk_upd.configure(bg=_C["bg"]))

        from config import APP_VERSION

        def _manual_update_check(_e=None):
            from updater import check_update_async, get_last_update_error
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Verificando atualizações...")

            def _on_res(info):
                err_msg = get_last_update_error()

                def _ui():
                    if not self.winfo_exists():
                        return
                    if info:
                        from components.update_dialog import UpdateDialog
                        UpdateDialog(self.winfo_toplevel(), info)
                    elif err_msg and self._app and hasattr(self._app, "show_toast"):
                        self._app.show_toast(f"Falha ao verificar atualizações: {err_msg[:90]}", 4500)
                    elif self._app and hasattr(self._app, "show_toast"):
                        self._app.show_toast(f"Aplicativo já está na versão mais recente (v{APP_VERSION}).")
                self.after(0, _ui)

            check_update_async(_on_res)

        btn_chk_upd.bind("<Button-1>", _manual_update_check)

        tk.Frame(self._content_area, bg=_C["divider"], height=1).pack(side="top", fill="x")

        # Bloco das informações da sessão
        info_box = tk.Frame(self._content_area, bg=_C["bg"])
        info_box.pack(side="top", fill="both", expand=True, padx=22, pady=20)

        rows = [
            ("Versão do aplicativo",           f"v{APP_VERSION}"),
            ("Nome do caixa",                caixa_nome),
            ("Usuário que abriu o caixa",    usuario_nome),
            ("Data da abertura do caixa",    abertura_txt),
            ("Nome do terminal",             terminal_nome),
            ("Banco de dados & Sincronização", modo_banco_txt),
            ("Data da última sincronização", sync_txt),
        ]
        for titulo, valor in rows:
            item = tk.Frame(info_box, bg=_C["bg"])
            item.pack(side="top", fill="x", pady=(0, 14))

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

    # ── Aba 2: Dados da Empresa (Notas e Comprovantes) ───────────────────────

    def _build_empresa_tab(self):
        box = tk.Frame(self._content_area, bg=_C["bg"])
        box.pack(side="top", fill="both", expand=True, padx=26, pady=20)

        tk.Label(
            box,
            text="Informações exibidas automaticamente no cabeçalho e rodapé das notas térmicas",
            font=_get_font(9.5),
            fg=_C["muted_fg"],
            bg=_C["bg"],
            anchor="w",
            bd=0,
        ).pack(fill="x", pady=(0, 18))

        emp = get_empresa_config()
        fields_spec = [
            ("nome_fantasia", "Nome da loja", "Pães Carioca"),
            ("cnpj", "CNPJ", "00.000.000/0001-00"),
            ("whatsapp", "WhatsApp / Telefone", "(21) 99999-9999"),
            ("instagram", "Instagram", "@paescarioca"),
        ]
        vars_map: dict[str, tk.StringVar] = {}

        form = tk.Frame(box, bg=_C["bg"])
        form.pack(fill="x")
        form.columnconfigure(0, weight=1, uniform="emp_c")
        form.columnconfigure(1, weight=1, uniform="emp_c")

        for idx, (key, lbl_t, _ph) in enumerate(fields_spec):
            sv = tk.StringVar(value=str(emp.get(key) or ""))
            vars_map[key] = sv
            col = idx % 2
            row = idx // 2
            cell = tk.Frame(form, bg=_C["bg"])
            cell.grid(
                row=row,
                column=col,
                sticky="ew",
                padx=(0 if col == 0 else 10, 10 if col == 0 else 0),
                pady=(0, 14),
            )
            tk.Label(cell, text=lbl_t, font=_get_font(9.5, "semibold"), fg=_C["label_fg"], bg=_C["bg"], anchor="w").pack(fill="x", pady=(0, 5))
            ent_wrap = tk.Frame(cell, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1, height=38)
            ent_wrap.pack(fill="x")
            ent_wrap.pack_propagate(False)
            ent = tk.Entry(ent_wrap, textvariable=sv, font=_get_font(10), fg="#0F172A", bg="#FFFFFF", bd=0, highlightthickness=0)
            ent.pack(fill="both", expand=True, padx=10, pady=6)

        lbl_status = tk.Label(box, text="", font=_get_font(9.2, "semibold"), fg="#15803D", bg=_C["bg"], anchor="w")
        lbl_status.pack(fill="x", pady=(4, 12))

        def _salvar_empresa():
            cur_emp = get_empresa_config()
            payload = {**cur_emp, **{k: sv.get().strip() for k, sv in vars_map.items()}}
            saved = save_empresa_config(payload)
            self._sys_cfg = _load_sistema_config()
            for k, sv in vars_map.items():
                sv.set(saved.get(k, ""))
            lbl_status.configure(text="Dados da empresa salvos! As próximas notas usarão estas informações.")
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Dados da empresa atualizados!")

        btn_save = tk.Label(
            box,
            text="SALVAR DADOS DA EMPRESA",
            font=_get_font(9.8, "bold"),
            fg="#FFFFFF",
            bg="#0B1B33",
            cursor="hand2",
            padx=20,
            pady=10,
        )
        btn_save.pack(anchor="w")
        btn_save.bind("<Button-1>", lambda _e: _salvar_empresa())
        btn_save.bind("<Enter>", lambda _e: btn_save.configure(bg="#162B4E"))
        btn_save.bind("<Leave>", lambda _e: btn_save.configure(bg="#0B1B33"))

    # ── Aba 3: Complemento (Status Cliente & Indique e Ganhe) ─────────────────

    def _build_complemento_tab(self):
        box = tk.Frame(self._content_area, bg=_C["bg"])
        box.pack(side="top", fill="both", expand=True, padx=26, pady=20)

        comp = get_complemento_config()
        emp = get_empresa_config()

        # ── Bloco 1: Status do Cliente (Frequente vs. Novo) ──────────────────
        card_st = tk.Frame(box, bg="#FAF8F4", highlightbackground="#E2DDD3", highlightthickness=1)
        card_st.pack(fill="x", pady=(0, 16))
        cin = tk.Frame(card_st, bg="#FAF8F4")
        cin.pack(fill="x", padx=18, pady=14)

        tk.Label(
            cin,
            text="Status do Cliente (Frequente vs. Novo)",
            font=_get_font(10.8, "bold"),
            fg="#0B1B33",
            bg="#FAF8F4",
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            cin,
            text="Define quantos dias úteis na semana o cliente precisa comprar para ser considerado Frequente.",
            font=_get_font(9.0),
            fg=_C["muted_fg"],
            bg="#FAF8F4",
            anchor="w",
        ).pack(fill="x", pady=(2, 12))

        row_params = tk.Frame(cin, bg="#FAF8F4")
        row_params.pack(fill="x", pady=(0, 12))
        row_params.columnconfigure(0, weight=1, uniform="cmp_p")
        row_params.columnconfigure(1, weight=1, uniform="cmp_p")

        # Col 0: Mínimo de dias úteis por semana
        c_min = tk.Frame(row_params, bg="#FAF8F4")
        c_min.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        tk.Label(
            c_min,
            text="Mínimo de dias úteis na semana (Frequente)",
            font=_get_font(9.2, "semibold"),
            fg=_C["label_fg"],
            bg="#FAF8F4",
            anchor="w",
        ).pack(fill="x", pady=(0, 5))

        sv_min_dias = tk.StringVar(value=str(int(comp.get("frequente_dias_min_semana") or 3)))
        step_row = tk.Frame(c_min, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1, height=38)
        step_row.pack(fill="x")
        step_row.pack_propagate(False)

        def _adj_min(delta: int):
            try:
                cur = int(sv_min_dias.get().strip() or 3)
            except Exception:
                cur = 3
            sv_min_dias.set(str(max(1, min(7, cur + delta))))

        b_m = tk.Label(step_row, text="−", font=_get_font(12, "bold"), fg="#334155", bg="#F8FAFC", width=4, cursor="hand2")
        b_m.pack(side="left", fill="y")
        b_m.bind("<Button-1>", lambda _e: _adj_min(-1))
        ent_min = tk.Entry(step_row, textvariable=sv_min_dias, font=_get_font(10.5, "bold"), fg="#0F172A", bg="#FFFFFF", bd=0, highlightthickness=0, justify="center")
        ent_min.pack(side="left", fill="both", expand=True)
        b_p = tk.Label(step_row, text="+", font=_get_font(12, "bold"), fg="#334155", bg="#F8FAFC", width=4, cursor="hand2")
        b_p.pack(side="right", fill="y")
        b_p.bind("<Button-1>", lambda _e: _adj_min(1))

        # Col 1: Prazo padrão para atraso de nota
        c_atr = tk.Frame(row_params, bg="#FAF8F4")
        c_atr.grid(row=0, column=1, sticky="ew", padx=(12, 0))
        tk.Label(
            c_atr,
            text="Prazo padrão em aberto (quando cliente não definir)",
            font=_get_font(9.2, "semibold"),
            fg=_C["label_fg"],
            bg="#FAF8F4",
            anchor="w",
        ).pack(fill="x", pady=(0, 5))

        atr_row = tk.Frame(c_atr, bg="#FAF8F4", height=38)
        atr_row.pack(fill="x")
        atr_row.pack_propagate(False)
        sv_atr_dias = tk.StringVar(value=str(int(comp.get("atraso_padrao_dias") or 7)))
        atr_tipo_ref = ["uteis" if str(comp.get("atraso_padrao_tipo") or "").startswith("ute") else "corridos"]

        ent_atr_wrap = tk.Frame(atr_row, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1, width=76)
        ent_atr_wrap.pack(side="left", fill="y", padx=(0, 8))
        ent_atr_wrap.pack_propagate(False)
        tk.Entry(ent_atr_wrap, textvariable=sv_atr_dias, font=_get_font(10.2, "bold"), fg="#0F172A", bg="#FFFFFF", bd=0, highlightthickness=0, justify="center").pack(fill="both", expand=True)

        btn_atr_tipo = tk.Label(
            atr_row,
            text="Dias úteis" if atr_tipo_ref[0] == "uteis" else "Dias corridos",
            font=_get_font(9.4, "semibold"),
            fg="#0B1B33",
            bg="#FFFFFF",
            highlightbackground="#CBD5E1",
            highlightthickness=1,
            cursor="hand2",
            padx=12,
        )
        btn_atr_tipo.pack(side="left", fill="both", expand=True)

        def _toggle_atr_tipo(_e=None):
            atr_tipo_ref[0] = "corridos" if atr_tipo_ref[0] == "uteis" else "uteis"
            btn_atr_tipo.configure(text="Dias úteis" if atr_tipo_ref[0] == "uteis" else "Dias corridos")

        btn_atr_tipo.bind("<Button-1>", _toggle_atr_tipo)

        # Dias úteis considerados na semana
        tk.Label(
            cin,
            text="Dias considerados úteis na semana (para cálculo de cliente Frequente):",
            font=_get_font(9.0, "semibold"),
            fg=_C["label_fg"],
            bg="#FAF8F4",
            anchor="w",
        ).pack(fill="x", pady=(2, 6))

        days_bar = tk.Frame(cin, bg="#FAF8F4")
        days_bar.pack(fill="x")
        active_wd = set(int(x) for x in (comp.get("dias_uteis_semana") or [0, 1, 2, 3, 4, 5]))
        day_lbls = [(0, "Seg"), (1, "Ter"), (2, "Qua"), (3, "Qui"), (4, "Sex"), (5, "Sáb"), (6, "Dom")]
        wd_btns: dict[int, tk.Label] = {}

        def _paint_wd(wd_idx: int):
            sel = wd_idx in active_wd
            wd_btns[wd_idx].configure(
                bg="#0B1B33" if sel else "#FFFFFF",
                fg="#FFFFFF" if sel else "#475569",
                highlightbackground="#0B1B33" if sel else "#CBD5E1",
            )

        def _toggle_wd(wd_idx: int):
            if wd_idx in active_wd:
                if len(active_wd) > 1:
                    active_wd.remove(wd_idx)
            else:
                active_wd.add(wd_idx)
            _paint_wd(wd_idx)

        for d_idx, d_txt in day_lbls:
            b_d = tk.Label(
                days_bar,
                text=d_txt,
                font=_get_font(9.0, "semibold"),
                width=6,
                height=1,
                pady=5,
                highlightthickness=1,
                cursor="hand2",
            )
            b_d.pack(side="left", padx=(0, 8))
            b_d.bind("<Button-1>", lambda _e, wi=d_idx: _toggle_wd(wi))
            wd_btns[d_idx] = b_d
            _paint_wd(d_idx)

        # ── Bloco 2: Texto do bloco 'Indique e Ganhe' (nas notas) ────────────
        card_ind = tk.Frame(box, bg="#FFFFFF", highlightbackground="#E2DDD3", highlightthickness=1)
        card_ind.pack(fill="x", pady=(0, 14))
        cind_in = tk.Frame(card_ind, bg="#FFFFFF")
        cind_in.pack(fill="x", padx=18, pady=14)

        tk.Label(
            cind_in,
            text="Texto do bloco 'Indique e Ganhe' (Notas Térmicas)",
            font=_get_font(9.8, "semibold"),
            fg=_C["label_fg"],
            bg="#FFFFFF",
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        sv_indique = tk.StringVar(value=str(emp.get("indique_texto") or ""))
        ind_wrap = tk.Frame(cind_in, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1, height=40)
        ind_wrap.pack(fill="x")
        ind_wrap.pack_propagate(False)
        tk.Entry(ind_wrap, textvariable=sv_indique, font=_get_font(10), fg="#0F172A", bg="#FFFFFF", bd=0, highlightthickness=0).pack(fill="both", expand=True, padx=10, pady=6)

        lbl_status = tk.Label(box, text="", font=_get_font(9.2, "semibold"), fg="#15803D", bg=_C["bg"], anchor="w")
        lbl_status.pack(fill="x", pady=(2, 12))

        def _salvar_complemento():
            try:
                m_dias = max(1, min(7, int(sv_min_dias.get().strip() or 3)))
            except Exception:
                m_dias = 3
            try:
                a_dias = max(1, min(365, int(sv_atr_dias.get().strip() or 7)))
            except Exception:
                a_dias = 7
            saved = save_complemento_config(
                {
                    "frequente_dias_min_semana": m_dias,
                    "dias_uteis_semana": sorted(active_wd),
                    "atraso_padrao_dias": a_dias,
                    "atraso_padrao_tipo": atr_tipo_ref[0],
                },
                indique_texto=sv_indique.get().strip(),
            )
            self._sys_cfg = _load_sistema_config()
            sv_min_dias.set(str(saved["frequente_dias_min_semana"]))
            sv_atr_dias.set(str(saved["atraso_padrao_dias"]))
            lbl_status.configure(text="Configurações complementares salvas! Regras de Frequente/Novo e Indique e Ganhe atualizadas.")
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Complemento atualizado com sucesso!")

        btn_save = tk.Label(
            box,
            text="SALVAR COMPLEMENTO",
            font=_get_font(9.8, "bold"),
            fg="#FFFFFF",
            bg="#0B1B33",
            cursor="hand2",
            padx=20,
            pady=10,
        )
        btn_save.pack(anchor="w")
        btn_save.bind("<Button-1>", lambda _e: _salvar_complemento())
        btn_save.bind("<Enter>", lambda _e: btn_save.configure(bg="#162B4E"))
        btn_save.bind("<Leave>", lambda _e: btn_save.configure(bg="#0B1B33"))

    # ── Aba 3: Banco de Dados & Sincronização Offline-First ──────────────────

    def _build_nuvem_tab(self):
        import threading
        from tkinter import filedialog
        from config import get_data_dir
        from components.ui_primitives import _FloatingCard, _hex_to_rgba, draw_h3slice_box
        from data.cloud_sync import get_sync_status, pull_from_cloud, sync_now
        from data.dispositivos_db import list_devices
        from database import install_credentials_file

        SCREEN_BG = "#F6F4ED"
        box = tk.Frame(self._content_area, bg=SCREEN_BG)
        box.pack(side="top", fill="both", expand=True, padx=16, pady=(12, 12))

        h3_cache: dict = {}

        def _make_pill_btn(
            parent,
            text: str,
            width: int,
            height: int,
            radius: int,
            fill_hex: str,
            hover_hex: str,
            border_hex: str | None,
            fg_hex: str,
            font_tuple,
            cmd=None,
        ):
            cv = tk.Canvas(parent, width=width, height=height, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2" if cmd else "")
            state_box = {"fill": fill_hex, "text": text, "fg": fg_hex, "bd": border_hex}

            def _paint():
                if not cv.winfo_exists():
                    return
                cw = max(width, int(cv.winfo_width() or width))
                ch = max(height, int(cv.winfo_height() or height))
                f_rgba = _hex_to_rgba(state_box["fill"])
                b_rgba = _hex_to_rgba(state_box["bd"]) if state_box["bd"] else None
                draw_h3slice_box(cv, cw, ch, radius, f_rgba, b_rgba, 1.0 if b_rgba else 0.0, h3_cache)
                cv.create_text(
                    cw / 2.0,
                    ch / 2.0 - 0.5,
                    text=state_box["text"],
                    font=font_tuple,
                    fill=state_box["fg"],
                    anchor="center",
                )

            _paint()
            cv.bind("<Configure>", lambda _e: _paint())
            if cmd:
                cv.bind("<Button-1>", lambda _e: cmd())
                cv.bind("<Enter>", lambda _e: (state_box.__setitem__("fill", hover_hex), _paint()))
                cv.bind("<Leave>", lambda _e: (state_box.__setitem__("fill", fill_hex), _paint()))

            def _update_style(new_text: str | None = None, new_fill: str | None = None, new_border: str | None = None, new_fg: str | None = None, new_w: int | None = None):
                nonlocal width
                if new_text is not None:
                    state_box["text"] = new_text
                if new_fill is not None:
                    state_box["fill"] = new_fill
                if new_border is not None:
                    state_box["bd"] = new_border
                if new_fg is not None:
                    state_box["fg"] = new_fg
                if new_w is not None and new_w != width:
                    width = int(new_w)
                    cv.configure(width=width)
                _paint()

            cv._update_style = _update_style
            return cv

        # ── 1. Card de Cabeçalho: Banco & Sincronização + Pill de Status ────
        hdr_card = _FloatingCard(box, pad_x=6, pad_top=4, pad_bot=6, radius=14, alpha=16, screen_bg=SCREEN_BG)
        hdr_card.configure(height=88)
        hdr_card.pack(fill="x", pady=(0, 6))

        hdr_left = tk.Frame(hdr_card.body, bg="#FFFFFF")
        hdr_left.pack(side="left", fill="both", expand=True, padx=(12, 10), pady=8)
        tk.Label(
            hdr_left,
            text="Banco & Sincronização",
            font=_get_font(12.5, "bold"),
            fg="#0F172A",
            bg="#FFFFFF",
            anchor="w",
        ).pack(fill="x")
        lbl_hdr_sub = tk.Label(
            hdr_left,
            text="Firebase Firestore (Offline-First) — controle de registros locais e fila pendente",
            font=_get_font(9.2),
            fg="#64748B",
            bg="#FFFFFF",
            anchor="w",
        )
        lbl_hdr_sub.pack(fill="x", pady=(2, 0))

        hdr_right = tk.Frame(hdr_card.body, bg="#FFFFFF")
        hdr_right.pack(side="right", padx=(0, 12))
        pill_status = _make_pill_btn(
            hdr_right,
            text="●  Conectado · Offline-First ativo",
            width=242,
            height=30,
            radius=15,
            fill_hex="#E8F5E9",
            hover_hex="#E8F5E9",
            border_hex="#B7DFBF",
            fg_hex="#15803D",
            font_tuple=_get_font(8.8, "semibold"),
            cmd=None,
        )
        pill_status.pack(anchor="center")

        # ── 2. Linha de 4 Cards KPI ──────────────────────────────────────────
        kpi_row = tk.Frame(box, bg=SCREEN_BG)
        kpi_row.pack(fill="x", pady=(0, 6))
        for col_i in range(4):
            kpi_row.columnconfigure(col_i, weight=1, uniform="nuvem_kpi")

        def _make_kpi_card(col_idx: int, title: str):
            kc = _FloatingCard(kpi_row, pad_x=6, pad_top=4, pad_bot=6, radius=14, alpha=16, screen_bg=SCREEN_BG)
            kc.configure(height=118)
            kc.grid(row=0, column=col_idx, sticky="ew", padx=(0, 4 if col_idx < 3 else 0))
            in_f = tk.Frame(kc.body, bg="#FFFFFF")
            in_f.pack(fill="both", expand=True, padx=12, pady=(6, 6))
            tk.Label(in_f, text=title, font=_get_font(9.0), fg="#475569", bg="#FFFFFF", anchor="w").pack(fill="x")
            lbl_val = tk.Label(in_f, text="—", font=_get_font(16.5, "bold"), fg="#0F172A", bg="#FFFFFF", anchor="w")
            lbl_val.pack(fill="x", pady=(3, 1))
            lbl_sub_k = tk.Label(in_f, text="", font=_get_font(8.4), fg="#64748B", bg="#FFFFFF", anchor="w")
            lbl_sub_k.pack(fill="x")
            return lbl_val, lbl_sub_k

        k_reg_v, k_reg_s = _make_kpi_card(0, "Registros locais salvos")
        k_sync_v, k_sync_s = _make_kpi_card(1, "Última sincronização")
        k_fila_v, k_fila_s = _make_kpi_card(2, "Fila de envio offline")
        k_nuv_v, k_nuv_s = _make_kpi_card(3, "Estado da nuvem")

        # ── 3. Card de Ações e Explicação Offline-First ─────────────────────
        act_card = _FloatingCard(box, pad_x=6, pad_top=4, pad_bot=6, radius=14, alpha=16, screen_bg=SCREEN_BG)
        act_card.configure(height=144)
        act_card.pack(fill="x", pady=(0, 6))

        act_in = tk.Frame(act_card.body, bg="#FFFFFF")
        act_in.pack(fill="both", expand=True, padx=14, pady=(8, 8))

        btns_row = tk.Frame(act_in, bg="#FFFFFF")
        btns_row.pack(fill="x", pady=(0, 8))

        lbl_feedback = tk.Label(btns_row, text="", font=_get_font(8.8, "semibold"), fg=_C["blue"], bg="#FFFFFF", anchor="w")

        def _refresh_status_labels():
            cur = get_sync_status()
            if cur["connected"]:
                pill_status._update_style(
                    new_text="●  Conectado · Offline-First ativo",
                    new_fill="#E8F5E9",
                    new_border="#B7DFBF",
                    new_fg="#15803D",
                    new_w=236,
                )
                k_nuv_v.configure(text="OK", fg="#15803D")
                k_nuv_s.configure(text="Sem conflitos críticos")
            elif cur["has_credentials"]:
                pill_status._update_style(
                    new_text="●  Modo Offline · Aguardando internet",
                    new_fill="#FFF4DC",
                    new_border="#F3D391",
                    new_fg="#B45309",
                    new_w=252,
                )
                k_nuv_v.configure(text="Offline", fg="#B45309")
                k_nuv_s.configure(text="Credenciais prontas")
            else:
                pill_status._update_style(
                    new_text="●  Modo 100% Offline (JSON Local)",
                    new_fill="#F1F5F9",
                    new_border="#CBD5E1",
                    new_fg="#334155",
                    new_w=238,
                )
                k_nuv_v.configure(text="Local", fg="#0B1B33")
                k_nuv_s.configure(text="Configure .json para nuvem")

            k_reg_v.configure(text=str(int(cur.get("total_local_records") or 0)))
            k_reg_s.configure(text="Armazenamento local do PC")

            raw_sync = cur.get("last_sync") or ""
            if raw_sync and "T" in raw_sync:
                try:
                    dt_s = datetime.datetime.fromisoformat(raw_sync)
                    k_sync_v.configure(text=dt_s.strftime("%H:%M:%S"))
                    k_sync_s.configure(text=dt_s.strftime("%d/%m/%Y"))
                except Exception:
                    k_sync_v.configure(text="—")
                    k_sync_s.configure(text=str(raw_sync))
            else:
                k_sync_v.configure(text="—")
                k_sync_s.configure(text="Ainda não sincronizado")

            p_cnt = int(cur.get("pending_count") or 0)
            k_fila_v.configure(text=str(p_cnt), fg="#D97706" if p_cnt > 0 else "#15803D")
            if p_cnt > 0:
                cols_txt = ", ".join((cur.get("pending_collections") or [])[:2])
                k_fila_s.configure(
                    text=f"{'Coleção aguardando' if p_cnt == 1 else 'Coleções aguardando'} ({cols_txt})"
                    if cols_txt
                    else "Coleções aguardando envio"
                )
            else:
                k_fila_s.configure(text="Nenhuma alteração pendente")

        # ── 4. Card de Dispositivos Conectados ao App ────────────────────────
        dev_card = _FloatingCard(box, pad_x=6, pad_top=4, pad_bot=6, radius=14, alpha=16, screen_bg=SCREEN_BG)
        dev_card.configure(height=230)
        dev_card.pack(fill="both", expand=True)

        dev_wrap = tk.Frame(dev_card.body, bg="#FFFFFF")
        dev_wrap.pack(fill="both", expand=True, padx=12, pady=8)

        dev_hdr = tk.Frame(dev_wrap, bg="#FFFFFF")
        dev_hdr.pack(fill="x", pady=(0, 8))

        dev_hdr_l = tk.Frame(dev_hdr, bg="#FFFFFF")
        dev_hdr_l.pack(side="left", fill="x", expand=True)
        tk.Label(
            dev_hdr_l,
            text="Dispositivos Conectados ao App",
            font=_get_font(10.8, "bold"),
            fg="#0F172A",
            bg="#FFFFFF",
            anchor="w",
        ).pack(fill="x")
        lbl_this_dev = tk.Label(
            dev_hdr_l,
            text="",
            font=_get_font(8.8, "semibold"),
            fg="#475569",
            bg="#FFFFFF",
            anchor="w",
        )
        lbl_this_dev.pack(fill="x", pady=(2, 0))

        tk.Frame(dev_wrap, bg="#EDE9E1", height=1).pack(fill="x", pady=(0, 8))

        dev_scroll_host = tk.Frame(dev_wrap, bg="#FFFFFF")
        dev_scroll_host.pack(fill="both", expand=True)

        dev_cv = tk.Canvas(dev_scroll_host, bg="#FFFFFF", bd=0, highlightthickness=0, height=140)
        dev_sb = tk.Scrollbar(dev_scroll_host, orient="vertical", command=dev_cv.yview)
        dev_list_f = tk.Frame(dev_cv, bg="#FFFFFF")
        dev_list_f.bind(
            "<Configure>",
            lambda _e: dev_cv.configure(scrollregion=dev_cv.bbox("all")),
        )
        dev_win = dev_cv.create_window((0, 0), window=dev_list_f, anchor="nw")
        dev_cv.bind("<Configure>", lambda e: dev_cv.itemconfigure(dev_win, width=e.width))
        dev_cv.configure(yscrollcommand=dev_sb.set)
        dev_cv.pack(side="left", fill="both", expand=True)
        dev_sb.pack(side="right", fill="y")

        def _render_devices_ui(res_dev: dict):
            for ch in list(dev_list_f.winfo_children()):
                ch.destroy()

            cur_id = res_dev.get("current_device_id", "")
            in_cloud = bool(res_dev.get("current_registered_cloud"))
            devs = list(res_dev.get("devices") or [])

            if in_cloud:
                lbl_this_dev.configure(
                    text=f"●  Este dispositivo CONSTA na nuvem (ID: {cur_id})  •  {len(devs)} PC(s) listado(s)",
                    fg="#15803D",
                )
            else:
                lbl_this_dev.configure(
                    text=f"●  Este dispositivo consta apenas localmente (ID: {cur_id})  •  Sincronize para enviar à nuvem",
                    fg="#B45309",
                )

            if not devs:
                tk.Label(
                    dev_list_f,
                    text="Nenhum dispositivo registrado ainda.",
                    font=_get_font(9.5),
                    fg="#64748B",
                    bg="#FFFFFF",
                    pady=18,
                ).pack(fill="x")
                return

            f_host = _get_font(9.8, "bold")
            f_pill = _get_font(7.9, "bold")
            f_sub = _get_font(8.4)
            tmp_font_host = tkfont.Font(font=f_host, root=dev_list_f)
            tmp_font_pill = tkfont.Font(font=f_pill, root=dev_list_f)

            for idx, d in enumerate(devs):
                is_cur = bool(d.get("is_current"))
                fill_hex = "#F8FAFC" if is_cur else "#FAF8F4"
                bd_hex = "#0B1B33" if is_cur else "#E2DDD3"
                row_h = 66
                rc = tk.Canvas(dev_list_f, height=row_h, bg="#FFFFFF", bd=0, highlightthickness=0)
                rc.pack(fill="x", pady=(0, 8) if idx < len(devs) - 1 else 0)

                def _draw_dev_row(canvas=rc, item=d, cur=is_cur, fh=fill_hex, bh=bd_hex, rh=row_h):
                    if not canvas.winfo_exists():
                        return
                    cw = max(320, int(canvas.winfo_width() or 700))
                    draw_h3slice_box(
                        canvas,
                        cw,
                        rh,
                        10,
                        _hex_to_rgba(fh),
                        _hex_to_rgba(bh),
                        1.2 if cur else 1.0,
                        h3_cache,
                    )
                    # Nome do computador
                    host = str(item.get("hostname") or item.get("device_id") or "PC")
                    x = 14
                    y_top = 22
                    canvas.create_text(x, y_top, text=host, font=f_host, fill="#0F172A", anchor="w")
                    x += tmp_font_host.measure(host) + 10

                    # Pills inline (rounded via canvas polygon/ovals — leves e rápidos)
                    pills = []
                    if cur:
                        pills.append(("ESTE PC", "#0B1B33", "#FFFFFF"))
                    ver_txt = f"v{str(item.get('app_version') or '?').lstrip('v')}"
                    pills.append((ver_txt, "#DBEAFE", "#1E40AF"))
                    synced_cl = bool(item.get("synced_cloud"))
                    pills.append(("Consta na nuvem" if synced_cl else "Somente local", "#DCFCE7" if synced_cl else "#FEF3C7", "#166534" if synced_cl else "#92400E"))

                    for p_txt, p_bg, p_fg in pills:
                        pw = tmp_font_pill.measure(p_txt) + 14
                        ph = 20
                        py0 = y_top - ph // 2
                        canvas.create_rectangle(x + 4, py0, x + pw - 4, py0 + ph, fill=p_bg, outline="")
                        canvas.create_rectangle(x, py0 + 4, x + pw, py0 + ph - 4, fill=p_bg, outline="")
                        canvas.create_oval(x, py0, x + 8, py0 + 8, fill=p_bg, outline="")
                        canvas.create_oval(x + pw - 8, py0, x + pw, py0 + 8, fill=p_bg, outline="")
                        canvas.create_oval(x, py0 + ph - 8, x + 8, py0 + ph, fill=p_bg, outline="")
                        canvas.create_oval(x + pw - 8, py0 + ph - 8, x + pw, py0 + ph, fill=p_bg, outline="")
                        canvas.create_text(x + pw / 2.0, y_top - 0.5, text=p_txt, font=f_pill, fill=p_fg, anchor="center")
                        x += pw + 6

                    # Pill de status à direita
                    st_cat = str(item.get("status_cat") or "offline")
                    st_lbl = str(item.get("status_label") or "—")
                    st_fg = "#166534" if st_cat == "online" else ("#1D4ED8" if st_cat == "today" else "#64748B")
                    st_bg = "#DCFCE7" if st_cat == "online" else ("#EFF6FF" if st_cat == "today" else "#E2E8F0")
                    sw = tmp_font_pill.measure(st_lbl) + 18
                    sh = 22
                    sx = cw - 14 - sw
                    sy0 = y_top - sh // 2
                    canvas.create_rectangle(sx + 5, sy0, sx + sw - 5, sy0 + sh, fill=st_bg, outline="")
                    canvas.create_rectangle(sx, sy0 + 5, sx + sw, sy0 + sh - 5, fill=st_bg, outline="")
                    canvas.create_oval(sx, sy0, sx + 10, sy0 + 10, fill=st_bg, outline="")
                    canvas.create_oval(sx + sw - 10, sy0, sx + sw, sy0 + 10, fill=st_bg, outline="")
                    canvas.create_oval(sx, sy0 + sh - 10, sx + 10, sy0 + sh, fill=st_bg, outline="")
                    canvas.create_oval(sx + sw - 10, sy0 + sh - 10, sx + sw, sy0 + sh, fill=st_bg, outline="")
                    canvas.create_text(sx + sw / 2.0, y_top - 0.5, text=st_lbl, font=f_pill, fill=st_fg, anchor="center")

                    sub_txt = (
                        f"Usuário: {item.get('usuario', '—')}   •   PDV: {item.get('pdv', '—')}   •   "
                        f"Último sinal: {item.get('last_seen_br', '—')}   •   IP: {item.get('ip_local', '—')}   •   "
                        f"{item.get('modo_instalacao', '—')} ({item.get('device_id', '')})"
                    )
                    canvas.create_text(14, 46, text=sub_txt, font=f_sub, fill="#475569", anchor="w")

                _draw_dev_row()
                rc.bind("<Configure>", lambda _e, fn=_draw_dev_row: fn())

        def _refresh_devices(fetch_cloud: bool = True):
            if fetch_cloud:
                lbl_this_dev.configure(text="●  Consultando dispositivos na nuvem...", fg="#1976D2")

                def _job():
                    res = list_devices(fetch_cloud=True)
                    def _ui():
                        if not self.winfo_exists():
                            return
                        _render_devices_ui(res)
                        if res.get("error") and not res.get("cloud_ok"):
                            lbl_feedback.configure(text=f"Dispositivos (cache local): {res['error']}", fg="#B45309")
                    self.after(0, _ui)

                threading.Thread(target=_job, daemon=True).start()
            else:
                _render_devices_ui(list_devices(fetch_cloud=False))

        def _run_sync():
            lbl_feedback.configure(text="Verificando conexão e sincronizando...", fg="#1976D2")

            def _job():
                res = sync_now(force_all=False, check_network=True)
                def _done():
                    if not self.winfo_exists():
                        return
                    col = "#15803D" if res.get("ok") else ("#B45309" if res.get("offline") else "#DC2626")
                    lbl_feedback.configure(text=res.get("message", ""), fg=col)
                    _refresh_status_labels()
                    _refresh_devices(fetch_cloud=False)
                    if self._app and hasattr(self._app, "show_toast"):
                        self._app.show_toast(res.get("message", ""))
                self.after(0, _done)

            threading.Thread(target=_job, daemon=True).start()

        def _run_pull():
            lbl_feedback.configure(text="Consultando backup na nuvem...", fg="#1976D2")

            def _job():
                res = pull_from_cloud(check_network=True)
                def _done():
                    if not self.winfo_exists():
                        return
                    col = "#15803D" if res.get("ok") else "#B45309"
                    lbl_feedback.configure(text=res.get("message", ""), fg=col)
                    _refresh_status_labels()
                    _refresh_devices(fetch_cloud=False)
                    if self._app and hasattr(self._app, "show_toast"):
                        self._app.show_toast(res.get("message", ""))
                self.after(0, _done)

            threading.Thread(target=_job, daemon=True).start()

        def _import_cred():
            path = filedialog.askopenfilename(
                parent=self.winfo_toplevel(),
                title="Selecionar firebase_credentials.json",
                filetypes=[("JSON do Firebase", "*.json"), ("Todos os arquivos", "*.*")],
            )
            if not path:
                return
            try:
                dest = install_credentials_file(path)
                lbl_feedback.configure(text="Credencial salva! Conectando e sincronizando com o Firebase...", fg="#1976D2")
                _refresh_status_labels()

                def _connect_and_sync():
                    from database import initialize_firebase
                    from data.cloud_sync import sync_bidirectional
                    db = initialize_firebase(force=True)
                    if db is not None:
                        sync_bidirectional(check_network=True)

                    def _done_c():
                        if not self.winfo_exists():
                            return
                        if db is not None:
                            lbl_feedback.configure(
                                text=f"Firebase conectado! Credencial salva em {dest}.",
                                fg="#15803D",
                            )
                        else:
                            lbl_feedback.configure(
                                text=f"Credencial salva em {dest}. Aguardando conexão com a internet.",
                                fg="#B45309",
                            )
                        _refresh_status_labels()
                        _refresh_devices(fetch_cloud=bool(db is not None))
                    self.after(0, _done_c)

                threading.Thread(target=_connect_and_sync, daemon=True).start()
            except Exception as exc:
                lbl_feedback.configure(text=f"Erro ao importar credencial: {exc}", fg="#DC2626")

        # Botões arredondados no card de Ações
        _make_pill_btn(
            btns_row,
            text="Sincronizar agora",
            width=142,
            height=36,
            radius=9,
            fill_hex="#0B1B33",
            hover_hex="#162B4E",
            border_hex=None,
            fg_hex="#FFFFFF",
            font_tuple=_get_font(9.2, "bold"),
            cmd=_run_sync,
        ).pack(side="left", padx=(0, 10))

        _make_pill_btn(
            btns_row,
            text="Baixar da nuvem",
            width=136,
            height=36,
            radius=9,
            fill_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            border_hex="#CBD5E1",
            fg_hex="#0F172A",
            font_tuple=_get_font(9.2, "semibold"),
            cmd=_run_pull,
        ).pack(side="left", padx=(0, 10))

        _make_pill_btn(
            btns_row,
            text="Configurar Firebase (.json)",
            width=192,
            height=36,
            radius=9,
            fill_hex="#E3F5EC",
            hover_hex="#D1EEDF",
            border_hex="#A7D7BA",
            fg_hex="#0F172A",
            font_tuple=_get_font(9.2, "semibold"),
            cmd=_import_cred,
        ).pack(side="left", padx=(0, 12))

        lbl_feedback.pack(side="left", fill="x", expand=True)

        lbl_info = tk.Label(
            act_in,
            text=(
                "Como funciona fora da internet: todas as vendas, clientes, produtos, caixa, finanças e notas são gravados "
                f"imediatamente no computador e enfileirados em data/sync_queue.json para envio automático.\nPasta local: {get_data_dir()}"
            ),
            font=_get_font(8.5),
            fg="#475569",
            bg="#FFFFFF",
            justify="left",
            wraplength=760,
            anchor="w",
        )
        lbl_info.pack(fill="x")
        act_in.bind("<Configure>", lambda e: lbl_info.configure(wraplength=max(320, int(e.width) - 30)))

        # Botão Atualizar Dispositivos dentro do cabeçalho do card Dispositivos
        _make_pill_btn(
            dev_hdr,
            text="Atualizar dispositivos",
            width=162,
            height=32,
            radius=9,
            fill_hex="#FFFFFF",
            hover_hex="#F1F5F9",
            border_hex="#CBD5E1",
            fg_hex="#0F172A",
            font_tuple=_get_font(8.8, "semibold"),
            cmd=lambda: _refresh_devices(fetch_cloud=True),
        ).pack(side="right", padx=(10, 0))

        _refresh_status_labels()
        _render_devices_ui(list_devices(fetch_cloud=False))
        self.after(150, lambda: _refresh_devices(fetch_cloud=True))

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

    def handle_key(self, combo: str, keysym: str, event=None) -> str:
        from data.atalhos_db import get_shortcut_keys, normalize_key_combo
        tabs = [t[0] for t in self._TABS]
        cur = tabs.index(self._active_tab) if self._active_tab in tabs else 0
        if combo == "F3" or combo == normalize_key_combo(get_shortcut_keys("cfg_aba_ant")):
            self.select_tab(tabs[(cur - 1) % len(tabs)])
            return "break"
        if combo == "F4" or combo == normalize_key_combo(get_shortcut_keys("cfg_aba_prox")):
            self.select_tab(tabs[(cur + 1) % len(tabs)])
            return "break"
        return ""
