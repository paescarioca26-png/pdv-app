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

        self._sessao_ui = None
        self._empresa_ui = None
        self._complemento_ui = None
        self._touch_ui = None
        self._favoritos_ui = None
        self._nuvem_ui = None
        if hasattr(self, "_content_area"):
            self._content_area.configure(bg="#F6F4ED" if tab_id in ("sessao", "empresa", "complemento", "nuvem", "touch", "favoritos") else _C["bg"])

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
                    if hasattr(sw, "close_popup"):
                        sw.close_popup()
                    elif hasattr(pop, "_close"):
                        pop._close()
                    closed = True
                except Exception:
                    pass
        try:
            comp_ui = getattr(self, "_complemento_ui", None)
            sel_atr = comp_ui.get("sel_atr") if comp_ui else None
            if sel_atr is not None and getattr(sel_atr, "_popup", None) is not None:
                sel_atr.close_popup()
                closed = True
        except Exception:
            pass
        return closed

    def set_return_to(self, page_id: str):
        self._return_to = page_id or "home"

    def _on_voltar(self):
        target = getattr(self, "_return_to", "home") or "home"
        self._nav(target)

    # ── Helper Compartilhado: Card 9-slice em Canvas Único (estilo Home, 0 HWNDs filhos) ─

    def _make_fast_card_canvas(
        self,
        parent,
        height: int = 120,
        pad_x: int = 6,
        pad_top: int = 4,
        pad_bot: int = 6,
        radius: int = 14,
        alpha: int = 16,
        screen_bg: str = "#F6F4ED",
    ) -> tk.Canvas:
        """Cria um Canvas card 9-slice leve sem HWNDs internos para resize instantâneo."""
        from components.ui_primitives import _get_floating_9slice_master

        cv = tk.Canvas(parent, width=10, height=height, bg=screen_bg, bd=0, highlightthickness=0)
        top_win = self.winfo_toplevel()
        slices = _get_floating_9slice_master(pad_x, pad_top, pad_bot, radius, alpha, screen_bg)
        sh_key = (pad_x, pad_top, pad_bot, radius, alpha, screen_bg)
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
        id_fast = cv.create_rectangle(0, 0, 1, 1, fill="#FFFFFF", outline="#E2DDD3", width=1, state="hidden")

        cv._fc_corner_imgs = c_imgs
        cv._fc_last_size = (0, 0)
        cv._fc_drag_fast = False
        cv._fc_hq_job = None
        cv._fc_relayout_hook = None
        c_l, c_r, c_t, c_b = slices["c_l"], slices["c_r"], slices["c_t"], slices["c_b"]
        inset = max(6, int(round(radius * 0.35)) + 1)

        def _paint(w: int | None = None, h: int | None = None, fast: bool | None = None, force: bool = False):
            if not cv.winfo_exists():
                return
            cw = int(w or cv.winfo_width() or 0)
            ch = int(h or cv.winfo_height() or 0)
            if cw < 32 or ch < 32:
                return
            is_fast = bool(getattr(top_win, "_in_native_resize", False)) if fast is None else bool(fast)
            if not force and (cw, ch) == cv._fc_last_size and is_fast == cv._fc_drag_fast:
                return
            cv._fc_last_size = (cw, ch)
            cv._fc_drag_fast = is_fast

            if is_fast:
                if cv._fc_hq_job is None:
                    cv._fc_hq_job = cv.after(60, lambda: _paint(fast=False, force=True))
                for _y, lid in top_ids:
                    cv.itemconfigure(lid, state="hidden")
                for _y, lid in bot_ids:
                    cv.itemconfigure(lid, state="hidden")
                for _x, lid in left_ids:
                    cv.itemconfigure(lid, state="hidden")
                for _x, lid in right_ids:
                    cv.itemconfigure(lid, state="hidden")
                for cid in (id_center, id_tl, id_tr, id_bl, id_br):
                    cv.itemconfigure(cid, state="hidden")
                cv.itemconfigure(id_fast, state="normal")
                cv.coords(id_fast, pad_x, pad_top, max(pad_x + 4, cw - pad_x - 1), max(pad_top + 4, ch - pad_bot - 1))
            else:
                if cv._fc_hq_job is not None:
                    try:
                        cv.after_cancel(cv._fc_hq_job)
                    except Exception:
                        pass
                    cv._fc_hq_job = None
                cv.itemconfigure(id_fast, state="hidden")
                for cid in (id_center, id_tl, id_tr, id_bl, id_br):
                    cv.itemconfigure(cid, state="normal")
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
                    cv.itemconfigure(lid, state="normal")
                    cv.coords(lid, c_l, y_off, x_end, y_off)
                for y_off, lid in bot_ids:
                    cv.itemconfigure(lid, state="normal")
                    yy = y_base_b + y_off
                    cv.coords(lid, c_l, yy, x_end, yy)
                for x_off, lid in left_ids:
                    cv.itemconfigure(lid, state="normal")
                    cv.coords(lid, x_off, c_t, x_off, y_end)
                for x_off, lid in right_ids:
                    cv.itemconfigure(lid, state="normal")
                    xx = x_base_r + x_off
                    cv.coords(lid, xx, c_t, xx, y_end)

            hook = cv._fc_relayout_hook
            if hook is not None:
                bx0 = pad_x + inset
                by0 = pad_top + inset
                bw = max(40, cw - 2 * bx0)
                bh = max(24, ch - pad_top - pad_bot - 2 * inset)
                hook(bx0, by0, bw, bh, is_fast)

        cv._fc_paint = _paint
        cv.restore_shadow_chrome = lambda: _paint(fast=False, force=True)
        cv.bind("<Configure>", lambda e: _paint(e.width, e.height))
        cv.bind("<Destroy>", lambda _e: cv.after_cancel(cv._fc_hq_job) if cv._fc_hq_job else None, add="+")
        return cv

    # ── Aba 1: Informações da Sessão ─────────────────────────────────────────

    def _build_sessao_tab(self):
        from config import APP_VERSION
        from components.ui_primitives import _hex_to_rgba, _make_box_img
        from data.pdvs_db import get_current_session_pdv_name

        ab = _load_abertura_info()
        caixa_nome = ab.get("caixa") or get_current_session_pdv_name()
        usuario_nome = ab.get("usuario") or "Conta Teste"
        if self._app and getattr(self._app, "active_vendedor", None) and not ab.get("usuario"):
            usuario_nome = self._app.active_vendedor.get("nome", usuario_nome)

        data_str = ab.get("data", "")
        hora_str = ab.get("hora", "")
        abertura_txt = "— (Caixa fechado)"
        if data_str and hora_str:
            try:
                dt_ab = datetime.datetime.strptime(f"{data_str} {hora_str}", "%d/%m/%Y %H:%M:%S")
                abertura_txt = f"{dt_ab.strftime('%d/%m/%Y %H:%M')} ({_format_relative_pt(dt_ab)})"
            except ValueError:
                try:
                    dt_ab = datetime.datetime.strptime(f"{data_str} {hora_str}", "%d/%m/%Y %H:%M")
                    abertura_txt = f"{dt_ab.strftime('%d/%m/%Y %H:%M')} ({_format_relative_pt(dt_ab)})"
                except ValueError:
                    abertura_txt = f"{data_str} {hora_str}".strip() or "— (Caixa fechado)"

        terminal_nome = socket.gethostname() or "-"
        self._sys_cfg = _load_sistema_config()
        sync_raw = self._sys_cfg.get("ultima_sincronizacao", "")
        sync_txt = "Nenhuma sincronização registrada"
        if sync_raw:
            try:
                dt_sync = datetime.datetime.fromisoformat(sync_raw)
                sync_txt = f"{dt_sync.strftime('%d/%m/%Y %H:%M')} ({_format_relative_pt(dt_sync)})"
            except Exception:
                sync_txt = str(sync_raw)

        pill_txt = "JSON Local · Offline"
        pill_bg, pill_bd, pill_fg = "#F1F5F9", "#CBD5E1", "#334155"
        try:
            from data.cloud_sync import get_sync_status
            st_cloud = get_sync_status()
            p_cnt = int(st_cloud.get("pending_count") or 0)
            if st_cloud["connected"]:
                if p_cnt > 0:
                    pill_txt = f"Firestore · Fila pendente: {p_cnt}"
                    pill_bg, pill_bd, pill_fg = "#FFF8E1", "#F3D391", "#92400E"
                else:
                    pill_txt = "Firestore · Sincronizado"
                    pill_bg, pill_bd, pill_fg = "#E8F5E9", "#B7DFBF", "#15803D"
            elif st_cloud["has_credentials"]:
                pill_txt = f"Offline · Fila pendente: {p_cnt}" if p_cnt > 0 else "Offline · Aguardando rede"
                pill_bg, pill_bd, pill_fg = "#FFF4DC", "#F3D391", "#B45309"
        except Exception:
            pass

        SCREEN_BG = "#F6F4ED"
        top_win = self.winfo_toplevel()
        pill_cache: dict = getattr(top_win, "_nuvem_pill_cache", None)
        if pill_cache is None:
            pill_cache = {}
            top_win._nuvem_pill_cache = pill_cache

        def _pill_photo(pw: int, ph: int, r: int, bg_h: str, bd_h: str | None):
            b_rgba = _hex_to_rgba(bd_h) if bd_h else None
            ck = (int(pw), int(ph), int(r), bg_h, bd_h)
            im = pill_cache.get(ck)
            if im is None:
                im = _make_box_img(pw, ph, r, _hex_to_rgba(bg_h), b_rgba, border_px=1.0 if b_rgba else 0.0, master=top_win)
                pill_cache[ck] = im
            return im

        # ── Corpo principal em fundo creme com 2 cards lado a lado ──────────
        body_wrap = tk.Frame(self._content_area, bg=SCREEN_BG)
        body_wrap.pack(side="top", fill="both", expand=True, padx=16, pady=(14, 14))

        cards_grid = tk.Frame(body_wrap, bg=SCREEN_BG)
        cards_grid.pack(side="top", fill="x")
        cards_grid.columnconfigure(0, weight=1, uniform="sessao_cols")
        cards_grid.columnconfigure(1, weight=1, uniform="sessao_cols")

        f_hdr = _get_font(11.0, "bold")
        f_lbl = _get_font(9.5)
        f_val = _get_font(9.5, "bold")
        f_pill = _get_font(8.8, "semibold")
        m_pill = tkfont.Font(font=f_pill, root=cards_grid)

        # Card Esquerdo: Caixa & Operador
        c_left = self._make_fast_card_canvas(cards_grid, height=192, screen_bg=SCREEN_BG)
        c_left.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        l_title = c_left.create_text(0, 0, text="Caixa & Operador", font=f_hdr, fill="#0F172A", anchor="w")
        left_rows = [
            ("Versão do aplicativo", f"v{APP_VERSION}"),
            ("Nome do caixa", caixa_nome),
            ("Usuário que abriu o caixa", usuario_nome),
            ("Data da abertura do caixa", abertura_txt),
        ]
        l_items = [
            (
                c_left.create_text(0, 0, text=k_t, font=f_lbl, fill="#475569", anchor="w"),
                c_left.create_text(0, 0, text=v_t, font=f_val, fill="#0F172A", anchor="e"),
            )
            for k_t, v_t in left_rows
        ]

        def _relayout_left(bx0, by0, bw, bh, _fast):
            px = bx0 + 14
            rx = bx0 + bw - 14
            c_left.coords(l_title, px, by0 + 18)
            y = by0 + 54
            for lid, vid in l_items:
                c_left.coords(lid, px, y)
                c_left.coords(vid, rx, y)
                y += 32

        c_left._fc_relayout_hook = _relayout_left

        # Card Direito: Terminal & Sincronização
        c_right = self._make_fast_card_canvas(cards_grid, height=192, screen_bg=SCREEN_BG)
        c_right.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        r_title = c_right.create_text(0, 0, text="Terminal & Sincronização", font=f_hdr, fill="#0F172A", anchor="w")

        r_lbl1 = c_right.create_text(0, 0, text="Nome do terminal", font=f_lbl, fill="#475569", anchor="w")
        r_val1 = c_right.create_text(0, 0, text=terminal_nome, font=f_val, fill="#0F172A", anchor="e")

        r_lbl2 = c_right.create_text(0, 0, text="Banco de dados & Sincronização", font=f_lbl, fill="#475569", anchor="w")
        sp_w = max(140, m_pill.measure(pill_txt) + 22)
        sp_h = 26
        sp_img = _pill_photo(sp_w, sp_h, 13, pill_bg, pill_bd)
        c_right._sp_img = sp_img
        r_pill_bg = c_right.create_image(0, 0, image=sp_img, anchor="e")
        r_pill_tx = c_right.create_text(0, 0, text=pill_txt, font=f_pill, fill=pill_fg, anchor="center")

        r_lbl3 = c_right.create_text(0, 0, text="Data da última sincronização", font=f_lbl, fill="#475569", anchor="nw", width=180)
        r_val3 = c_right.create_text(0, 0, text=sync_txt, font=f_val, fill="#0F172A", anchor="ne", justify="right", width=240)

        def _relayout_right(bx0, by0, bw, bh, _fast):
            px = bx0 + 14
            rx = bx0 + bw - 14
            c_right.coords(r_title, px, by0 + 18)
            c_right.coords(r_lbl1, px, by0 + 54)
            c_right.coords(r_val1, rx, by0 + 54)

            c_right.coords(r_lbl2, px, by0 + 90)
            c_right.coords(r_pill_bg, rx, by0 + 90)
            c_right.coords(r_pill_tx, rx - sp_w / 2.0, by0 + 89.5)

            c_right.coords(r_lbl3, px, by0 + 120)
            c_right.itemconfigure(r_lbl3, width=max(110, int(bw * 0.42)))
            c_right.coords(r_val3, rx, by0 + 120)
            c_right.itemconfigure(r_val3, width=max(120, int(bw * 0.50)))

        c_right._fc_relayout_hook = _relayout_right

        # ── Barra inferior fixa branca com botões em pílula arredondados ─────
        tk.Frame(self._content_area, bg="#E2E8F0", height=1).pack(side="bottom", fill="x")
        footer = tk.Frame(self._content_area, bg="#FFFFFF", height=62)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)

        def _make_footer_pill(parent_f, txt: str, w: int, h: int, fill_h: str, hov_h: str, bd_h: str | None, fg_h: str, font_t, cmd):
            bcv = tk.Canvas(parent_f, width=w, height=h, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
            im_n = _pill_photo(w, h, 9, fill_h, bd_h)
            im_h = _pill_photo(w, h, 9, hov_h, bd_h)
            bcv._imgs = (im_n, im_h)
            bid = bcv.create_image(0, 0, image=im_n, anchor="nw")
            bcv.create_text(w / 2.0, h / 2.0 - 0.5, text=txt, font=font_t, fill=fg_h, anchor="center")
            bcv.bind("<Enter>", lambda _e: bcv.itemconfigure(bid, image=im_h))
            bcv.bind("<Leave>", lambda _e: bcv.itemconfigure(bid, image=im_n))
            bcv.bind("<Button-1>", lambda _e: cmd())
            return bcv

        def _manual_update_check():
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

        btn_pdvs = _make_footer_pill(
            footer,
            "Gerenciar / Renomear PDVs",
            204,
            36,
            "#0B1B33",
            "#162B4E",
            None,
            "#FFFFFF",
            _get_font(9.2, "bold"),
            lambda: self._nav("admin_pdvs"),
        )
        btn_pdvs.pack(side="right", padx=(10, 22), pady=13)

        btn_upd = _make_footer_pill(
            footer,
            "Verificar atualizações",
            164,
            36,
            "#FFFFFF",
            "#F1F5F9",
            "#CBD5E1",
            "#0F172A",
            _get_font(9.2, "semibold"),
            _manual_update_check,
        )
        btn_upd.pack(side="right", padx=(0, 0), pady=13)

        self._sessao_ui = {"cards": [c_left, c_right]}

    # ── Aba 2: Dados da Empresa (Notas e Comprovantes) ───────────────────────

    def _build_empresa_tab(self):
        from components.ui_primitives import _hex_to_rgba, _make_box_img
        from data.sistema_config_db import DEFAULT_EMPRESA
        from pages.cadastro_produtos import _RoundedEntry

        SCREEN_BG = "#F6F4ED"
        box = tk.Frame(self._content_area, bg=SCREEN_BG)
        box.pack(side="top", fill="both", expand=True, padx=16, pady=(12, 12))

        top_win = self.winfo_toplevel()
        pill_cache: dict = getattr(top_win, "_nuvem_pill_cache", None)
        if pill_cache is None:
            pill_cache = {}
            top_win._nuvem_pill_cache = pill_cache

        def _pill_photo(pw: int, ph: int, r: int, bg_h: str, bd_h: str | None):
            b_rgba = _hex_to_rgba(bd_h) if bd_h else None
            ck = (int(pw), int(ph), int(r), bg_h, bd_h)
            im = pill_cache.get(ck)
            if im is None:
                im = _make_box_img(pw, ph, r, _hex_to_rgba(bg_h), b_rgba, border_px=1.0 if b_rgba else 0.0, master=top_win)
                pill_cache[ck] = im
            return im

        # ── 1. Card de Cabeçalho (0 HWNDs filhos) ─────────────────────────────
        hdr_card = self._make_fast_card_canvas(box, height=84, screen_bg=SCREEN_BG)
        hdr_card.pack(fill="x", pady=(0, 8))
        id_ht = hdr_card.create_text(0, 0, text="Dados da Empresa", font=_get_font(12.5, "bold"), fill="#0F172A", anchor="w")
        id_hs = hdr_card.create_text(
            0, 0,
            text="Informações exibidas no cupom térmico e endereço de cadastro completo (uso interno — não sai na nota)",
            font=_get_font(9.1),
            fill="#64748B",
            anchor="w",
        )

        def _relayout_hdr(bx0, by0, bw, bh, _fast):
            hdr_card.coords(id_ht, bx0 + 14, by0 + 20)
            hdr_card.coords(id_hs, bx0 + 14, by0 + 46)
            hdr_card.itemconfigure(id_hs, width=max(240, bw - 28))

        hdr_card._fc_relayout_hook = _relayout_hdr

        # ── 2. Grid 2 Colunas: Formulário (esq) | Pré-visualização (dir) ──────
        grid = tk.Frame(box, bg=SCREEN_BG)
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=66, uniform="emp_cols")
        grid.columnconfigure(1, weight=34, uniform="emp_cols")
        grid.rowconfigure(0, weight=1)

        form_card = self._make_fast_card_canvas(grid, height=500, screen_bg=SCREEN_BG)
        form_card.grid(row=0, column=0, sticky="new", padx=(0, 6))

        prev_card = self._make_fast_card_canvas(grid, height=270, screen_bg=SCREEN_BG)
        prev_card.grid(row=0, column=1, sticky="new", padx=(6, 0))

        emp = get_empresa_config()

        f_lbl = _get_font(9.0, "bold")
        f_sec = _get_font(9.6, "bold")
        f_btn_b = _get_font(9.2, "bold")
        f_btn_s = _get_font(9.2, "semibold")
        f_status = _get_font(8.8, "semibold")
        f_mono_b = ("Consolas", -12, "bold")
        f_mono = ("Consolas", -11)

        # Itens de pré-visualização desenhados diretamente em prev_card (0 HWNDs filhos)
        id_pv_title = prev_card.create_text(0, 0, text="Pré-visualização da nota térmica", font=_get_font(8.8, "bold"), fill="#0F172A", anchor="w")
        id_pv_div = prev_card.create_line(0, 0, 1, 0, fill="#EDE9E1", width=1)
        id_pv_box = prev_card.create_rectangle(0, 0, 1, 1, fill="#FAF8F4", outline="#D6D0C4", width=1, dash=(4, 3))
        id_pv_nome = prev_card.create_text(0, 0, text="", font=f_mono_b, fill="#0F172A", anchor="center")
        id_pv_cnpj = prev_card.create_text(0, 0, text="", font=f_mono, fill="#334155", anchor="center")
        id_pv_l1 = prev_card.create_line(0, 0, 1, 0, fill="#CBD5E1", dash=(3, 3))
        id_pv_itens = prev_card.create_text(0, 0, text="... itens da venda ...", font=f_mono, fill="#64748B", anchor="center")
        id_pv_l2 = prev_card.create_line(0, 0, 1, 0, fill="#CBD5E1", dash=(3, 3))
        id_pv_wpp = prev_card.create_text(0, 0, text="", font=f_mono, fill="#334155", anchor="center")
        id_pv_ig = prev_card.create_text(0, 0, text="", font=f_mono, fill="#334155", anchor="center")

        entries_map: dict[str, _RoundedEntry] = {}

        def _update_preview(*_):
            if not prev_card.winfo_exists():
                return
            nome_v = (entries_map["nome_fantasia"].get() if "nome_fantasia" in entries_map else emp.get("nome_fantasia")) or DEFAULT_EMPRESA["nome_fantasia"]
            cnpj_v = (entries_map["cnpj"].get() if "cnpj" in entries_map else emp.get("cnpj")) or DEFAULT_EMPRESA["cnpj"]
            wpp_v = (entries_map["whatsapp"].get() if "whatsapp" in entries_map else emp.get("whatsapp")) or DEFAULT_EMPRESA["whatsapp"]
            ig_v = (entries_map["instagram"].get() if "instagram" in entries_map else emp.get("instagram")) or DEFAULT_EMPRESA["instagram"]
            prev_card.itemconfigure(id_pv_nome, text=str(nome_v))
            prev_card.itemconfigure(id_pv_cnpj, text=f"CNPJ: {cnpj_v}")
            prev_card.itemconfigure(id_pv_wpp, text=f"WhatsApp: {wpp_v}")
            prev_card.itemconfigure(id_pv_ig, text=str(ig_v))

        def _relayout_prev(bx0, by0, bw, bh, _fast):
            px = bx0 + 14
            rx = bx0 + bw - 14
            cx = bx0 + bw / 2.0
            prev_card.coords(id_pv_title, px, by0 + 18)
            prev_card.coords(id_pv_div, px, by0 + 38, rx, by0 + 38)
            bx1 = px + 2
            bx2 = rx - 2
            by1 = by0 + 52
            by2 = by0 + bh - 12
            prev_card.coords(id_pv_box, bx1, by1, bx2, by2)

            lx1, lx2 = bx1 + 16, bx2 - 16
            prev_card.coords(id_pv_nome, cx, by1 + 26)
            prev_card.coords(id_pv_cnpj, cx, by1 + 50)
            prev_card.coords(id_pv_l1, lx1, by1 + 72, lx2, by1 + 72)
            prev_card.coords(id_pv_itens, cx, by1 + 92)
            prev_card.coords(id_pv_l2, lx1, by1 + 112, lx2, by1 + 112)
            prev_card.coords(id_pv_wpp, cx, by1 + 134)
            prev_card.coords(id_pv_ig, cx, by1 + 156)

        prev_card._fc_relayout_hook = _relayout_prev

        # Campos do formulário (posicionados por place() dentro de form_card)
        lbl_ids: dict[str, int] = {}
        fields_def = [
            ("nome_fantasia", "Nome da loja", "Pães Carioca", True),
            ("cnpj", "CNPJ", "00.000.000/0001-00", True),
            ("whatsapp", "WhatsApp / Telefone", "(21) 99999-9999", True),
            ("instagram", "Instagram", "@paescarioca", True),
            ("cep", "CEP", "00000-000", False),
            ("logradouro", "Logradouro / Rua", "Rua, Avenida, Estrada...", False),
            ("numero", "Número", "Ex.: 120", False),
            ("complemento_end", "Complemento", "Loja, Galpão, Sala...", False),
            ("bairro", "Bairro", "Ex.: Copacabana", False),
            ("cidade", "Cidade", "Rio de Janeiro", False),
            ("uf", "UF", "RJ", False),
        ]
        for key, lbl_txt, ph, is_note in fields_def:
            lbl_ids[key] = form_card.create_text(0, 0, text=lbl_txt, font=f_lbl, fill="#0F172A", anchor="w")
            entries_map[key] = _RoundedEntry(
                form_card,
                placeholder=ph,
                initial=str(emp.get(key) or ""),
                height=38,
                radius=9,
                bg_outer="#FFFFFF",
                on_change=_update_preview if is_note else None,
            )

        id_form_div = form_card.create_line(0, 0, 1, 0, fill="#EDE9E1", width=1)
        id_sec_end = form_card.create_text(
            0, 0,
            text="Endereço de cadastro completo (não aparece na nota térmica)",
            font=f_sec,
            fill="#0F172A",
            anchor="w",
        )

        # Botões em pílula anti-aliased no rodapé do card (0 HWNDs filhos)
        save_w, save_h = 192, 36
        rst_w, rst_h = 152, 36
        im_sv_n = _pill_photo(save_w, save_h, 9, "#0B1B33", None)
        im_sv_h = _pill_photo(save_w, save_h, 9, "#162B4E", None)
        im_rs_n = _pill_photo(rst_w, rst_h, 9, "#FFFFFF", "#CBD5E1")
        im_rs_h = _pill_photo(rst_w, rst_h, 9, "#F1F5F9", "#CBD5E1")
        form_card._btn_imgs = (im_sv_n, im_sv_h, im_rs_n, im_rs_h)

        id_sv_bg = form_card.create_image(0, 0, image=im_sv_n, anchor="nw")
        id_sv_tx = form_card.create_text(0, 0, text="Salvar dados da empresa", font=f_btn_b, fill="#FFFFFF", anchor="center")
        id_rs_bg = form_card.create_image(0, 0, image=im_rs_n, anchor="nw")
        id_rs_tx = form_card.create_text(0, 0, text="Restaurar padrão", font=f_btn_s, fill="#0F172A", anchor="center")
        id_emp_status = form_card.create_text(0, 0, text="", font=f_status, fill="#15803D", anchor="w")

        btn_hits: dict[str, tuple[int, int, int, int]] = {}
        btn_hov = {"key": None}

        def _place_field(key: str, fx: int, fy: int, fw: int):
            form_card.coords(lbl_ids[key], fx, fy)
            entries_map[key].place(x=fx, y=fy + 12, width=max(60, int(fw)), height=38)

        def _relayout_form(bx0, by0, bw, bh, _fast):
            px = bx0 + 14
            rx = bx0 + bw - 14
            usable = max(240, bw - 28)
            gap = 10 if usable < 460 else 14
            half_w = (usable - gap) // 2
            x_col2 = px + half_w + gap

            # Bloco superior (dados exibidos na nota térmica)
            _place_field("nome_fantasia", px, by0 + 14, half_w)
            _place_field("cnpj", x_col2, by0 + 14, usable - half_w - gap)

            _place_field("whatsapp", px, by0 + 80, half_w)
            _place_field("instagram", x_col2, by0 + 80, usable - half_w - gap)

            # Divisor e título da seção de endereço interno
            div_y = by0 + 150
            form_card.coords(id_form_div, px, div_y, rx, div_y)
            form_card.coords(id_sec_end, px, div_y + 20)
            form_card.itemconfigure(id_sec_end, width=usable)

            # Linha CEP (21%) | Logradouro (59%) | Número (20%)
            w_cep = max(84, int(round(usable * 0.21)))
            w_num = max(72, int(round(usable * 0.20)))
            w_log = max(110, usable - w_cep - w_num - 2 * gap)
            r3_y = div_y + 48
            _place_field("cep", px, r3_y, w_cep)
            _place_field("logradouro", px + w_cep + gap, r3_y, w_log)
            _place_field("numero", px + w_cep + gap + w_log + gap, r3_y, w_num)

            # Linha Complemento | Bairro
            r4_y = r3_y + 68
            _place_field("complemento_end", px, r4_y, half_w)
            _place_field("bairro", x_col2, r4_y, usable - half_w - gap)

            # Linha Cidade | UF
            r5_y = r4_y + 68
            _place_field("cidade", px, r5_y, half_w)
            _place_field("uf", x_col2, r5_y, usable - half_w - gap)

            # Botões no rodapé do formulário
            by_btn = r5_y + 66
            form_card.coords(id_sv_bg, px, by_btn)
            form_card.coords(id_sv_tx, px + save_w / 2.0, by_btn + save_h / 2.0 - 0.5)
            btn_hits["save"] = (px, by_btn, px + save_w, by_btn + save_h)

            rx_rst = px + save_w + 10
            form_card.coords(id_rs_bg, rx_rst, by_btn)
            form_card.coords(id_rs_tx, rx_rst + rst_w / 2.0, by_btn + rst_h / 2.0 - 0.5)
            btn_hits["reset"] = (rx_rst, by_btn, rx_rst + rst_w, by_btn + rst_h)

            st_x = rx_rst + rst_w + 14
            form_card.coords(id_emp_status, st_x, by_btn + save_h / 2.0)
            form_card.itemconfigure(id_emp_status, width=max(100, rx - st_x))

        form_card._fc_relayout_hook = _relayout_form

        def _salvar_empresa():
            cur_emp = get_empresa_config()
            payload = {**cur_emp, **{k: ent.get().strip() for k, ent in entries_map.items()}}
            saved = save_empresa_config(payload)
            self._sys_cfg = _load_sistema_config()
            for k, ent in entries_map.items():
                ent.set(saved.get(k, ""))
            _update_preview()
            form_card.itemconfigure(id_emp_status, text="Dados salvos com sucesso!", fill="#15803D")
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Dados da empresa atualizados!")

        def _restaurar_empresa():
            cur_emp = get_empresa_config()
            defs = dict(DEFAULT_EMPRESA)
            defs["indique_texto"] = cur_emp.get("indique_texto", DEFAULT_EMPRESA["indique_texto"])
            saved = save_empresa_config(defs)
            self._sys_cfg = _load_sistema_config()
            for k, ent in entries_map.items():
                ent.set(saved.get(k, ""))
            _update_preview()
            form_card.itemconfigure(id_emp_status, text="Padrões restaurados!", fill="#1D4ED8")
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Dados da empresa restaurados ao padrão!")

        def _on_form_motion(event):
            hov = None
            for k_b, (x1, y1, x2, y2) in btn_hits.items():
                if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                    hov = k_b
                    break
            if hov != btn_hov["key"]:
                btn_hov["key"] = hov
                form_card.configure(cursor="hand2" if hov else "")
                form_card.itemconfigure(id_sv_bg, image=im_sv_h if hov == "save" else im_sv_n)
                form_card.itemconfigure(id_rs_bg, image=im_rs_h if hov == "reset" else im_rs_n)

        def _on_form_leave(_e):
            if btn_hov["key"] is not None:
                btn_hov["key"] = None
                form_card.configure(cursor="")
                form_card.itemconfigure(id_sv_bg, image=im_sv_n)
                form_card.itemconfigure(id_rs_bg, image=im_rs_n)

        def _on_form_click(event):
            for k_b, (x1, y1, x2, y2) in btn_hits.items():
                if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                    if k_b == "save":
                        _salvar_empresa()
                    elif k_b == "reset":
                        _restaurar_empresa()
                    return

        form_card.bind("<Motion>", _on_form_motion)
        form_card.bind("<Leave>", _on_form_leave)
        form_card.bind("<Button-1>", _on_form_click)

        _update_preview()
        self._empresa_ui = {
            "cards": [hdr_card, form_card, prev_card],
            "entries": list(entries_map.values()),
        }

    # ── Aba 3: Complemento (Status Cliente & Indique e Ganhe) ─────────────────

    def _build_complemento_tab(self):
        from components.ui_primitives import _hex_to_rgba, _make_box_img
        from data.sistema_config_db import DEFAULT_COMPLEMENTO, DEFAULT_EMPRESA
        from pages.cadastro_produtos import _RoundedEntry, _RoundedSelect, draw_h3slice_box

        SCREEN_BG = "#F6F4ED"
        box = tk.Frame(self._content_area, bg=SCREEN_BG)
        box.pack(side="top", fill="both", expand=True, padx=16, pady=(12, 12))

        top_win = self.winfo_toplevel()
        pill_cache: dict = getattr(top_win, "_nuvem_pill_cache", None)
        if pill_cache is None:
            pill_cache = {}
            top_win._nuvem_pill_cache = pill_cache

        h3_cache: dict = getattr(top_win, "_nuvem_h3_cache", None)
        if h3_cache is None:
            h3_cache = {}
            top_win._nuvem_h3_cache = h3_cache

        def _pill_photo(pw: int, ph: int, r: int, bg_h: str, bd_h: str | None):
            b_rgba = _hex_to_rgba(bd_h) if bd_h else None
            ck = (int(pw), int(ph), int(r), bg_h, bd_h)
            im = pill_cache.get(ck)
            if im is None:
                if len(pill_cache) > 160:
                    pill_cache.clear()
                im = _make_box_img(pw, ph, r, _hex_to_rgba(bg_h), b_rgba, border_px=1.0 if b_rgba else 0.0, master=top_win)
                pill_cache[ck] = im
            return im

        comp = get_complemento_config()
        emp = get_empresa_config()

        f_hdr = _get_font(11.0, "bold")
        f_sub = _get_font(9.0)
        f_lbl = _get_font(9.0, "bold")
        f_cnt = _get_font(8.8, "bold")
        f_day = _get_font(9.2, "bold")
        f_btn_b = _get_font(9.2, "bold")
        f_btn_s = _get_font(9.2, "semibold")
        f_pv_hdr = _get_font(8.0, "bold")
        f_mono = ("Consolas", -11)

        # ── Bloco 1: Status do Cliente (Frequente vs. Novo) ──────────────────
        card_st = self._make_fast_card_canvas(box, height=256, screen_bg=SCREEN_BG)
        card_st.pack(fill="x", pady=(0, 8))

        id_st_title = card_st.create_text(0, 0, text="Status do Cliente (Frequente vs. Novo)", font=f_hdr, fill="#0F172A", anchor="w")
        id_st_sub = card_st.create_text(
            0, 0,
            text="Define quantos dias úteis na semana o cliente precisa comprar para ser considerado Frequente.",
            font=f_sub,
            fill="#64748B",
            anchor="w",
        )
        active_wd = set(int(x) for x in (comp.get("dias_uteis_semana") or [0, 1, 2, 3, 4, 5]))
        id_wd_count = card_st.create_text(0, 0, text=f"{len(active_wd)} de 7 dias ativos", font=f_cnt, fill="#334155", anchor="e")
        id_st_div = card_st.create_line(0, 0, 1, 0, fill="#EDE9E1", width=1)

        id_lbl_min = card_st.create_text(0, 0, text="Mínimo de dias úteis na semana (Frequente)", font=f_lbl, fill="#0F172A", anchor="w")
        id_lbl_atr = card_st.create_text(0, 0, text="Prazo padrão em aberto (quando cliente não definir)", font=f_lbl, fill="#0F172A", anchor="w")
        id_lbl_dias = card_st.create_text(0, 0, text="Dias considerados úteis na semana (para cálculo de cliente Frequente)", font=f_lbl, fill="#0F172A", anchor="w")

        # Stepper esquerdo (− | 3 | +) desenhado em Canvas próprio leve (0 botões HWNDs extras)
        sv_min_dias = tk.StringVar(value=str(int(comp.get("frequente_dias_min_semana") or 3)))
        step_cv = tk.Canvas(card_st, width=10, height=38, bg="#FFFFFF", bd=0, highlightthickness=0)
        step_cv._last_w = 0
        ent_min = tk.Entry(
            step_cv,
            textvariable=sv_min_dias,
            font=_get_font(10.5, "bold"),
            fg="#0F172A",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            justify="center",
        )
        step_hits = {"minus": (0, 0, 0, 0), "plus": (0, 0, 0, 0)}

        def _adj_min(delta: int):
            try:
                cur = int(sv_min_dias.get().strip() or 3)
            except Exception:
                cur = 3
            sv_min_dias.set(str(max(1, min(7, cur + delta))))

        def _redraw_step(w: int | None = None):
            if not step_cv.winfo_exists():
                return
            cw = max(90, int(w or step_cv.winfo_width() or 120))
            draw_h3slice_box(step_cv, cw, 38, 9, (255, 255, 255, 255), _hex_to_rgba("#CBD5E1"), 1.0, h3_cache)
            bw_btn = 42
            step_cv.create_line(bw_btn, 2, bw_btn, 36, fill="#E2E8F0", width=1)
            step_cv.create_line(cw - bw_btn, 2, cw - bw_btn, 36, fill="#E2E8F0", width=1)
            step_cv.create_text(bw_btn / 2.0, 18.5, text="−", font=_get_font(13, "bold"), fill="#0F172A", anchor="center")
            step_cv.create_text(cw - bw_btn / 2.0, 18.5, text="+", font=_get_font(13, "bold"), fill="#0F172A", anchor="center")
            step_hits["minus"] = (0, 0, bw_btn, 38)
            step_hits["plus"] = (cw - bw_btn, 0, cw, 38)
            ent_min.place(x=bw_btn + 4, y=7, width=max(24, cw - 2 * bw_btn - 8), height=24)

        step_cv._redraw = _redraw_step
        step_cv.bind("<Configure>", lambda e: _redraw_step(e.width))
        step_cv.bind(
            "<Motion>",
            lambda e: step_cv.configure(
                cursor="hand2"
                if (e.x <= step_hits["minus"][2] or e.x >= step_hits["plus"][0])
                else "xterm"
            ),
        )
        step_cv.bind(
            "<Button-1>",
            lambda e: (
                _adj_min(-1)
                if e.x <= step_hits["minus"][2]
                else (_adj_min(1) if e.x >= step_hits["plus"][0] else ent_min.focus_set())
            ),
        )

        # Coluna direita: input numérico + seletor Dias corridos / Dias úteis
        ent_atr = _RoundedEntry(
            card_st,
            placeholder="7",
            initial=str(int(comp.get("atraso_padrao_dias") or 7)),
            height=38,
            radius=9,
            bg_outer="#FFFFFF",
        )
        ent_atr._ent.configure(justify="center", font=_get_font(10.2, "bold"))

        atr_tipo_ref = ["uteis" if str(comp.get("atraso_padrao_tipo") or "").startswith("ute") else "corridos"]
        sel_atr = _RoundedSelect(
            card_st,
            options=[("corridos", "Dias corridos"), ("uteis", "Dias úteis")],
            selected_key=atr_tipo_ref[0],
            height=38,
            radius=9,
            bg_outer="#FFFFFF",
            on_change=lambda k: atr_tipo_ref.__setitem__(0, str(k)),
        )

        # 7 Pills dos dias úteis desenhadas diretamente em card_st (0 HWNDs filhos!)
        day_lbls = [(0, "Seg"), (1, "Ter"), (2, "Qua"), (3, "Qui"), (4, "Sex"), (5, "Sáb"), (6, "Dom")]
        day_items: dict[int, tuple[int, int]] = {}
        day_hits: dict[int, tuple[int, int, int, int]] = {}
        day_hov = {"idx": None}
        day_pill_imgs: dict[tuple[int, bool, bool], ImageTk.PhotoImage] = {}

        for wi, wtxt in day_lbls:
            iid = card_st.create_image(0, 0, anchor="nw")
            tid = card_st.create_text(0, 0, text=wtxt, font=f_day, anchor="center")
            day_items[wi] = (iid, tid)

        def _get_day_img(pw: int, selected: bool, hovered: bool):
            key = (int(pw), bool(selected), bool(hovered))
            im = day_pill_imgs.get(key)
            if im is None:
                if selected:
                    bg_h, bd_h = ("#162B4E" if hovered else "#0B1B33"), None
                else:
                    bg_h, bd_h = ("#F1F5F9" if hovered else "#FAF8F4"), "#CBD5E1"
                im = _pill_photo(pw, 36, 9, bg_h, bd_h)
                day_pill_imgs[key] = im
            return im

        def _paint_days(dw_w: int | None = None):
            if not card_st.winfo_exists():
                return
            card_st.itemconfigure(id_wd_count, text=f"{len(active_wd)} de 7 dias ativos")
            for wi, (iid, tid) in day_items.items():
                hit = day_hits.get(wi)
                if not hit:
                    continue
                x1, y1, x2, y2 = hit
                pw = max(40, x2 - x1)
                sel = wi in active_wd
                hov = (day_hov["idx"] == wi)
                im = _get_day_img(pw, sel, hov)
                card_st.itemconfigure(iid, image=im)
                card_st.itemconfigure(tid, fill="#FFFFFF" if sel else "#0F172A")

        def _relayout_st(bx0, by0, bw, bh, _fast):
            px = bx0 + 14
            rx = bx0 + bw - 14
            usable = max(320, bw - 28)
            gap = 18
            half_w = (usable - gap) // 2
            x_c2 = px + half_w + gap

            card_st.coords(id_st_title, px, by0 + 16)
            card_st.coords(id_st_sub, px, by0 + 38)
            card_st.coords(id_wd_count, rx, by0 + 18)
            card_st.coords(id_st_div, px, by0 + 56, rx, by0 + 56)

            row1_y = by0 + 72
            card_st.coords(id_lbl_min, px, row1_y)
            step_cv.place(x=px, y=row1_y + 14, width=max(120, half_w), height=38)

            card_st.coords(id_lbl_atr, x_c2, row1_y)
            c2_w = max(160, usable - half_w - gap)
            w_num = max(68, min(84, int(c2_w * 0.20)))
            ent_atr.place(x=x_c2, y=row1_y + 14, width=w_num, height=38)
            sel_atr.place(x=x_c2 + w_num + 10, y=row1_y + 14, width=max(90, c2_w - w_num - 10), height=38)

            row2_y = row1_y + 72
            card_st.coords(id_lbl_dias, px, row2_y)
            dy = row2_y + 16
            dgap = 10
            pill_w = max(44, (usable - 6 * dgap) // 7)
            cx_d = px
            for idx_d, (wi, _wt) in enumerate(day_lbls):
                pw = pill_w if idx_d < 6 else max(44, rx - cx_d)
                iid, tid = day_items[wi]
                card_st.coords(iid, cx_d, dy)
                card_st.coords(tid, cx_d + pw / 2.0, dy + 17.5)
                day_hits[wi] = (cx_d, dy, cx_d + pw, dy + 36)
                cx_d += pw + dgap
            _paint_days()

        card_st._fc_relayout_hook = _relayout_st

        def _on_st_motion(event):
            hov = None
            for wi, (x1, y1, x2, y2) in day_hits.items():
                if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                    hov = wi
                    break
            if hov != day_hov["idx"]:
                day_hov["idx"] = hov
                card_st.configure(cursor="hand2" if hov is not None else "")
                _paint_days()

        def _on_st_leave(_e):
            if day_hov["idx"] is not None:
                day_hov["idx"] = None
                card_st.configure(cursor="")
                _paint_days()

        def _on_st_click(event):
            for wi, (x1, y1, x2, y2) in day_hits.items():
                if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                    if wi in active_wd:
                        if len(active_wd) > 1:
                            active_wd.remove(wi)
                    else:
                        active_wd.add(wi)
                    _paint_days()
                    return

        card_st.bind("<Motion>", _on_st_motion)
        card_st.bind("<Leave>", _on_st_leave)
        card_st.bind("<Button-1>", _on_st_click)

        # ── Bloco 2: Texto do bloco 'Indique e Ganhe' (Notas Térmicas) ───────
        card_ind = self._make_fast_card_canvas(box, height=174, screen_bg=SCREEN_BG)
        card_ind.pack(fill="x", pady=(0, 8))

        id_ind_title = card_ind.create_text(0, 0, text="Texto do bloco 'Indique e Ganhe' (Notas Térmicas)", font=f_hdr, fill="#0F172A", anchor="w")
        id_ind_sub = card_ind.create_text(0, 0, text="Mensagem promocional exibida no rodapé das notas imprimíveis.", font=f_sub, fill="#64748B", anchor="w")
        id_ind_div = card_ind.create_line(0, 0, 1, 0, fill="#EDE9E1", width=1)
        id_lbl_msg = card_ind.create_text(0, 0, text="Mensagem do cupom", font=f_lbl, fill="#0F172A", anchor="w")

        # Pré-visualização tracejada desenhada diretamente em card_ind
        id_pv_box = card_ind.create_rectangle(0, 0, 1, 1, fill="#FAF8F4", outline="#D6D0C4", width=1, dash=(4, 3))
        id_pv_hdr = card_ind.create_text(0, 0, text="PRÉ-VISUALIZAÇÃO TÉRMICA", font=f_pv_hdr, fill="#475569", anchor="nw")
        id_pv_txt = card_ind.create_text(0, 0, text="", font=f_mono, fill="#0F172A", anchor="nw", width=260)

        ent_ind_ref = [None]

        def _update_indique_preview(*_):
            if not card_ind.winfo_exists():
                return
            ent_w = ent_ind_ref[0]
            txt = (ent_w.get() if ent_w is not None else str(emp.get("indique_texto") or "")).strip()
            card_ind.itemconfigure(id_pv_txt, text=txt or DEFAULT_EMPRESA["indique_texto"])

        ent_indique = _RoundedEntry(
            card_ind,
            placeholder=DEFAULT_EMPRESA["indique_texto"],
            initial=str(emp.get("indique_texto") or ""),
            height=40,
            radius=9,
            bg_outer="#FFFFFF",
            on_change=_update_indique_preview,
        )
        ent_ind_ref[0] = ent_indique

        def _relayout_ind(bx0, by0, bw, bh, _fast):
            px = bx0 + 14
            rx = bx0 + bw - 14
            usable = max(320, bw - 28)
            card_ind.coords(id_ind_title, px, by0 + 16)
            card_ind.coords(id_ind_sub, px, by0 + 38)
            card_ind.coords(id_ind_div, px, by0 + 56, rx, by0 + 56)

            pv_w = max(210, min(330, int(usable * 0.30)))
            gap = 18
            msg_w = max(180, usable - pv_w - gap)

            card_ind.coords(id_lbl_msg, px, by0 + 74)
            ent_indique.place(x=px, y=by0 + 90, width=msg_w, height=40)

            pv_x1 = px + msg_w + gap
            pv_x2 = rx
            pv_y1 = by0 + 68
            pv_y2 = by0 + bh - 12
            card_ind.coords(id_pv_box, pv_x1, pv_y1, pv_x2, pv_y2)
            card_ind.coords(id_pv_hdr, pv_x1 + 12, pv_y1 + 10)
            card_ind.coords(id_pv_txt, pv_x1 + 12, pv_y1 + 29)
            card_ind.itemconfigure(id_pv_txt, width=max(120, (pv_x2 - pv_x1) - 24))

        card_ind._fc_relayout_hook = _relayout_ind
        _update_indique_preview()

        # ── Barra inferior de ações (no fundo creme #F6F4ED) ─────────────────
        act_bar = tk.Canvas(box, width=10, height=48, bg=SCREEN_BG, bd=0, highlightthickness=0)
        act_bar.pack(fill="x", pady=(2, 0))

        rst_w, rst_h = 152, 38
        sav_w, sav_h = 168, 38
        im_rs_n = _pill_photo(rst_w, rst_h, 9, "#FFFFFF", "#CBD5E1")
        im_rs_h = _pill_photo(rst_w, rst_h, 9, "#F1F5F9", "#CBD5E1")
        im_sv_n = _pill_photo(sav_w, sav_h, 9, "#0B1B33", None)
        im_sv_h = _pill_photo(sav_w, sav_h, 9, "#162B4E", None)
        act_bar._imgs = (im_rs_n, im_rs_h, im_sv_n, im_sv_h)

        id_cmp_status = act_bar.create_text(8, 24, text="", font=_get_font(9.0, "semibold"), fill="#15803D", anchor="w")
        id_rs_bg = act_bar.create_image(0, 0, image=im_rs_n, anchor="nw")
        id_rs_tx = act_bar.create_text(0, 0, text="Restaurar padrão", font=f_btn_s, fill="#0F172A", anchor="center")
        id_sv_bg = act_bar.create_image(0, 0, image=im_sv_n, anchor="nw")
        id_sv_tx = act_bar.create_text(0, 0, text="Salvar complemento", font=f_btn_b, fill="#FFFFFF", anchor="center")

        bar_hits: dict[str, tuple[int, int, int, int]] = {}
        bar_hov = {"key": None}

        def _relayout_bar(w: int | None = None):
            if not act_bar.winfo_exists():
                return
            cw = max(360, int(w or act_bar.winfo_width() or 700))
            rx = cw - 6
            sx = rx - sav_w
            rx2 = sx - 10 - rst_w
            by = 5
            act_bar.coords(id_sv_bg, sx, by)
            act_bar.coords(id_sv_tx, sx + sav_w / 2.0, by + sav_h / 2.0 - 0.5)
            bar_hits["save"] = (sx, by, sx + sav_w, by + sav_h)

            act_bar.coords(id_rs_bg, rx2, by)
            act_bar.coords(id_rs_tx, rx2 + rst_w / 2.0, by + rst_h / 2.0 - 0.5)
            bar_hits["reset"] = (rx2, by, rx2 + rst_w, by + rst_h)

            act_bar.coords(id_cmp_status, 8, by + sav_h / 2.0)
            act_bar.itemconfigure(id_cmp_status, width=max(80, rx2 - 20))

        act_bar._relayout = _relayout_bar
        act_bar.bind("<Configure>", lambda e: _relayout_bar(e.width))

        def _salvar_complemento():
            try:
                m_dias = max(1, min(7, int(sv_min_dias.get().strip() or 3)))
            except Exception:
                m_dias = 3
            try:
                a_dias = max(1, min(365, int(ent_atr.get().strip() or 7)))
            except Exception:
                a_dias = 7
            saved = save_complemento_config(
                {
                    "frequente_dias_min_semana": m_dias,
                    "dias_uteis_semana": sorted(active_wd),
                    "atraso_padrao_dias": a_dias,
                    "atraso_padrao_tipo": atr_tipo_ref[0],
                },
                indique_texto=ent_indique.get().strip(),
            )
            self._sys_cfg = _load_sistema_config()
            sv_min_dias.set(str(saved["frequente_dias_min_semana"]))
            ent_atr.set(str(saved["atraso_padrao_dias"]))
            _update_indique_preview()
            act_bar.itemconfigure(id_cmp_status, text="Configurações complementares salvas!", fill="#15803D")
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Complemento atualizado com sucesso!")

        def _restaurar_complemento():
            active_wd.clear()
            active_wd.update(DEFAULT_COMPLEMENTO["dias_uteis_semana"])
            atr_tipo_ref[0] = DEFAULT_COMPLEMENTO["atraso_padrao_tipo"]
            sel_atr.set(atr_tipo_ref[0])
            saved = save_complemento_config(
                dict(DEFAULT_COMPLEMENTO),
                indique_texto=DEFAULT_EMPRESA["indique_texto"],
            )
            self._sys_cfg = _load_sistema_config()
            sv_min_dias.set(str(saved["frequente_dias_min_semana"]))
            ent_atr.set(str(saved["atraso_padrao_dias"]))
            ent_indique.set(DEFAULT_EMPRESA["indique_texto"])
            _paint_days()
            _update_indique_preview()
            act_bar.itemconfigure(id_cmp_status, text="Padrões restaurados!", fill="#1D4ED8")
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Complemento restaurado ao padrão!")

        def _on_bar_motion(event):
            hov = None
            for k_b, (x1, y1, x2, y2) in bar_hits.items():
                if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                    hov = k_b
                    break
            if hov != bar_hov["key"]:
                bar_hov["key"] = hov
                act_bar.configure(cursor="hand2" if hov else "")
                act_bar.itemconfigure(id_rs_bg, image=im_rs_h if hov == "reset" else im_rs_n)
                act_bar.itemconfigure(id_sv_bg, image=im_sv_h if hov == "save" else im_sv_n)

        def _on_bar_leave(_e):
            if bar_hov["key"] is not None:
                bar_hov["key"] = None
                act_bar.configure(cursor="")
                act_bar.itemconfigure(id_rs_bg, image=im_rs_n)
                act_bar.itemconfigure(id_sv_bg, image=im_sv_n)

        def _on_bar_click(event):
            for k_b, (x1, y1, x2, y2) in bar_hits.items():
                if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                    if k_b == "save":
                        _salvar_complemento()
                    elif k_b == "reset":
                        _restaurar_complemento()
                    return

        act_bar.bind("<Motion>", _on_bar_motion)
        act_bar.bind("<Leave>", _on_bar_leave)
        act_bar.bind("<Button-1>", _on_bar_click)

        self._complemento_ui = {
            "cards": [card_st, card_ind],
            "controls": [step_cv, ent_atr, sel_atr, ent_indique],
            "sel_atr": sel_atr,
            "act_bar": act_bar,
        }

    # ── Aba 3: Banco de Dados & Sincronização Offline-First ──────────────────

    def _build_nuvem_tab(self):
        import threading
        from tkinter import filedialog
        from config import get_data_dir
        from components.ui_primitives import (
            ViewportScroller,
            _get_box_pil_cached,
            _hex_to_rgba,
            _make_box_img,
        )
        from data.cloud_sync import get_sync_status, pull_from_cloud, sync_now
        from data.dispositivos_db import list_devices
        from database import install_credentials_file

        SCREEN_BG = "#F6F4ED"
        box = tk.Frame(self._content_area, bg=SCREEN_BG)
        box.pack(side="top", fill="both", expand=True, padx=16, pady=(12, 12))

        top_win = self.winfo_toplevel()
        pill_img_cache: dict = getattr(top_win, "_nuvem_pill_cache", None)
        if pill_img_cache is None:
            pill_img_cache = {}
            top_win._nuvem_pill_cache = pill_img_cache

        corner_cache: dict = getattr(top_win, "_nuvem_dev_corner_cache", None)
        if corner_cache is None:
            corner_cache = {}
            top_win._nuvem_dev_corner_cache = corner_cache

        def _get_pill_photo(pw: int, ph: int, radius: int, bg_hex: str, bd_hex: str | None = None):
            b_rgba = _hex_to_rgba(bd_hex) if bd_hex else None
            ck = (int(pw), int(ph), int(radius), bg_hex, bd_hex)
            im = pill_img_cache.get(ck)
            if im is None:
                if len(pill_img_cache) > 128:
                    pill_img_cache.clear()
                im = _make_box_img(
                    pw,
                    ph,
                    radius,
                    _hex_to_rgba(bg_hex),
                    b_rgba,
                    border_px=1.0 if b_rgba else 0.0,
                    master=top_win,
                )
                pill_img_cache[ck] = im
            return im

        def _get_card_corners(fill_hex: str, border_hex: str, radius: int, border_px: float):
            ck = (fill_hex, border_hex, int(radius), round(float(border_px), 2))
            cached = corner_cache.get(ck)
            if cached is not None:
                return cached
            cs = max(10, int(radius) + 2)
            dim = cs * 2 + 8
            pil = _get_box_pil_cached(
                dim,
                dim,
                radius,
                _hex_to_rgba(fill_hex),
                _hex_to_rgba(border_hex),
                border_px=border_px,
            )
            res = (
                cs,
                ImageTk.PhotoImage(pil.crop((0, 0, cs, cs)), master=top_win),
                ImageTk.PhotoImage(pil.crop((dim - cs, 0, dim, cs)), master=top_win),
                ImageTk.PhotoImage(pil.crop((0, dim - cs, cs, dim)), master=top_win),
                ImageTk.PhotoImage(pil.crop((dim - cs, dim - cs, dim, dim)), master=top_win),
            )
            corner_cache[ck] = res
            return res

        f_pill_hdr = _get_font(8.8, "semibold")
        f_btn_bold = _get_font(9.2, "bold")
        f_btn_semi = _get_font(9.2, "semibold")
        f_ref_btn = _get_font(8.8, "semibold")
        m_pill_hdr = tkfont.Font(font=f_pill_hdr, root=box)

        # ── 1. Card de Cabeçalho: Banco & Sincronização (0 HWNDs filhos) ──────
        hdr_card = self._make_fast_card_canvas(box, height=88, screen_bg=SCREEN_BG)
        hdr_card.pack(fill="x", pady=(0, 6))

        id_hdr_title = hdr_card.create_text(0, 0, text="Banco & Sincronização", font=_get_font(12.5, "bold"), fill="#0F172A", anchor="w")
        id_hdr_sub = hdr_card.create_text(
            0, 0,
            text="Firebase Firestore (Offline-First) — controle de registros locais e fila pendente",
            font=_get_font(9.2),
            fill="#64748B",
            anchor="w",
        )
        hdr_pill_state = {"pw": 236, "img": None}
        id_hdr_pill_bg = hdr_card.create_image(0, 0, anchor="e")
        id_hdr_pill_tx = hdr_card.create_text(0, 0, text="", font=f_pill_hdr, fill="#15803D", anchor="center")

        def _relayout_hdr(bx0, by0, bw, bh, _fast):
            hdr_card.coords(id_hdr_title, bx0 + 14, by0 + 21)
            hdr_card.coords(id_hdr_sub, bx0 + 14, by0 + 47)
            hdr_card.coords(id_hdr_pill_bg, bx0 + bw - 14, by0 + bh / 2.0)
            hdr_card.coords(id_hdr_pill_tx, bx0 + bw - 14 - hdr_pill_state["pw"] / 2.0, by0 + bh / 2.0 - 0.5)

        hdr_card._fc_relayout_hook = _relayout_hdr

        # ── 2. Grade de 4 Cards KPI (0 HWNDs filhos) ──────────────────────────
        kpi_row = tk.Frame(box, bg=SCREEN_BG)
        kpi_row.pack(fill="x", pady=(0, 6))
        for col_i in range(4):
            kpi_row.columnconfigure(col_i, weight=1, uniform="nuvem_kpi")

        kpi_cards = []

        def _make_kpi_card(col_idx: int, title: str):
            kc = self._make_fast_card_canvas(kpi_row, height=116, screen_bg=SCREEN_BG)
            kc.grid(row=0, column=col_idx, sticky="ew", padx=(0, 4 if col_idx < 3 else 0))
            kpi_cards.append(kc)
            id_t = kc.create_text(0, 0, text=title, font=_get_font(9.0), fill="#475569", anchor="w")
            id_v = kc.create_text(0, 0, text="—", font=_get_font(16.5, "bold"), fill="#0F172A", anchor="w")
            id_s = kc.create_text(0, 0, text="", font=_get_font(8.2), fill="#64748B", anchor="w")

            def _relayout_k(bx0, by0, bw, bh, _fast, c=kc, a=id_t, b=id_v, d=id_s):
                px = bx0 + 12
                c.coords(a, px, by0 + 18)
                c.coords(b, px, by0 + 50)
                c.coords(d, px, by0 + 82)

            kc._fc_relayout_hook = _relayout_k
            return kc, id_v, id_s

        kc_reg, k_reg_v, k_reg_s = _make_kpi_card(0, "Registros locais salvos")
        kc_sync, k_sync_v, k_sync_s = _make_kpi_card(1, "Última sincronização")
        kc_fila, k_fila_v, k_fila_s = _make_kpi_card(2, "Fila de envio offline")
        kc_nuv, k_nuv_v, k_nuv_s = _make_kpi_card(3, "Estado da nuvem")

        # ── 3. Card de Ações e Explicação Offline-First (0 HWNDs filhos) ──────
        act_card = self._make_fast_card_canvas(box, height=132, screen_bg=SCREEN_BG)
        act_card.pack(fill="x", pady=(0, 6))

        act_btns_spec = [
            ("sync", "Sincronizar agora", 142, "#0B1B33", "#162B4E", None, "#FFFFFF", f_btn_bold),
            ("pull", "Baixar da nuvem", 136, "#FFFFFF", "#F1F5F9", "#CBD5E1", "#0F172A", f_btn_semi),
            ("cred", "Configurar Firebase (.json)", 192, "#E3F5EC", "#D1EEDF", "#A7D7BA", "#0F172A", f_btn_semi),
        ]
        act_btn_items = []
        act_hits: list[tuple[str, int, int, int, int]] = []
        act_hover = {"id": None}
        for key_b, txt_b, wb, fh_b, hh_b, bdh_b, fgh_b, fnt_b in act_btns_spec:
            im_n = _get_pill_photo(wb, 36, 9, fh_b, bdh_b)
            im_h = _get_pill_photo(wb, 36, 9, hh_b, bdh_b)
            bid = act_card.create_image(0, 0, image=im_n, anchor="nw")
            tid = act_card.create_text(0, 0, text=txt_b, font=fnt_b, fill=fgh_b, anchor="center")
            act_btn_items.append((key_b, wb, im_n, im_h, bid, tid))

        act_card._pill_imgs = [(x[2], x[3]) for x in act_btn_items]
        id_feedback = act_card.create_text(0, 0, text="", font=_get_font(8.8, "semibold"), fill=_C["blue"], anchor="w")
        info_txt = (
            "Como funciona fora da internet: todas as vendas, clientes, produtos, caixa, finanças e notas são gravados "
            f"imediatamente no computador e enfileirados em data/sync_queue.json para envio automático.\nPasta local: {get_data_dir()}"
        )
        id_info = act_card.create_text(0, 0, text=info_txt, font=_get_font(8.5), fill="#475569", anchor="nw", width=760)

        def _relayout_act(bx0, by0, bw, bh, _fast):
            act_hits.clear()
            cx = bx0 + 14
            cy = by0 + 8
            for key_b, wb, _in, _ih, bid, tid in act_btn_items:
                act_card.coords(bid, cx, cy)
                act_card.coords(tid, cx + wb / 2.0, cy + 17.5)
                act_hits.append((key_b, cx, cy, cx + wb, cy + 36))
                cx += wb + 10
            act_card.coords(id_feedback, cx + 6, cy + 18)
            act_card.itemconfigure(id_feedback, width=max(120, (bx0 + bw - 14) - (cx + 6)))
            act_card.coords(id_info, bx0 + 14, by0 + 54)
            act_card.itemconfigure(id_info, width=max(280, bw - 28))

        act_card._fc_relayout_hook = _relayout_act

        def _set_feedback(msg: str, color: str = "#1976D2"):
            if act_card.winfo_exists():
                act_card.itemconfigure(id_feedback, text=str(msg or ""), fill=color)

        def _refresh_status_labels():
            cur = get_sync_status()
            if cur["connected"]:
                p_txt, p_bg, p_bd, p_fg = "●  Conectado · Offline-First ativo", "#E8F5E9", "#B7DFBF", "#15803D"
                kc_nuv.itemconfigure(k_nuv_v, text="OK", fill="#15803D")
                kc_nuv.itemconfigure(k_nuv_s, text="Sem conflitos críticos")
            elif cur["has_credentials"]:
                p_txt, p_bg, p_bd, p_fg = "●  Modo Offline · Aguardando internet", "#FFF4DC", "#F3D391", "#B45309"
                kc_nuv.itemconfigure(k_nuv_v, text="Offline", fill="#B45309")
                kc_nuv.itemconfigure(k_nuv_s, text="Credenciais prontas")
            else:
                p_txt, p_bg, p_bd, p_fg = "●  Modo 100% Offline (JSON Local)", "#F1F5F9", "#CBD5E1", "#334155"
                kc_nuv.itemconfigure(k_nuv_v, text="Local", fill="#0B1B33")
                kc_nuv.itemconfigure(k_nuv_s, text="Configure .json para nuvem")

            pw_new = max(210, m_pill_hdr.measure(p_txt) + 28)
            hdr_pill_state["pw"] = pw_new
            p_im = _get_pill_photo(pw_new, 30, 15, p_bg, p_bd)
            hdr_pill_state["img"] = p_im
            hdr_card.itemconfigure(id_hdr_pill_bg, image=p_im)
            hdr_card.itemconfigure(id_hdr_pill_tx, text=p_txt, fill=p_fg)
            if hdr_card._fc_last_size[0] > 32:
                hdr_card._fc_paint(fast=False, force=True)

            kc_reg.itemconfigure(k_reg_v, text=str(int(cur.get("total_local_records") or 0)))
            kc_reg.itemconfigure(k_reg_s, text="Armazenamento local do PC")

            raw_sync = cur.get("last_sync") or ""
            if raw_sync and "T" in raw_sync:
                try:
                    dt_s = datetime.datetime.fromisoformat(raw_sync)
                    kc_sync.itemconfigure(k_sync_v, text=dt_s.strftime("%H:%M:%S"))
                    kc_sync.itemconfigure(k_sync_s, text=dt_s.strftime("%d/%m/%Y"))
                except Exception:
                    kc_sync.itemconfigure(k_sync_v, text="—")
                    kc_sync.itemconfigure(k_sync_s, text=str(raw_sync))
            else:
                kc_sync.itemconfigure(k_sync_v, text="—")
                kc_sync.itemconfigure(k_sync_s, text="Ainda não sincronizado")

            p_cnt = int(cur.get("pending_count") or 0)
            kc_fila.itemconfigure(k_fila_v, text=str(p_cnt), fill="#D97706" if p_cnt > 0 else "#15803D")
            if p_cnt > 0:
                kc_fila.itemconfigure(
                    k_fila_s,
                    text="Coleção aguardando envio" if p_cnt == 1 else "Coleções aguardando envio",
                )
            else:
                kc_fila.itemconfigure(k_fila_s, text="Nenhuma alteração pendente")

        # ── 4. Card de Dispositivos Conectados ao App (header Canvas + 1 ViewportScroller) ─
        dev_card = self._make_fast_card_canvas(box, height=230, screen_bg=SCREEN_BG)
        dev_card.pack(fill="both", expand=True)

        id_dev_title = dev_card.create_text(0, 0, text="Dispositivos Conectados ao App", font=_get_font(10.8, "bold"), fill="#0F172A", anchor="w")
        id_this_dev = dev_card.create_text(0, 0, text="", font=_get_font(8.8, "semibold"), fill="#475569", anchor="w")
        id_dev_div = dev_card.create_line(0, 0, 1, 0, fill="#EDE9E1", width=1)

        ref_w, ref_h = 162, 32
        ref_im_n = _get_pill_photo(ref_w, ref_h, 9, "#FFFFFF", "#CBD5E1")
        ref_im_h = _get_pill_photo(ref_w, ref_h, 9, "#F1F5F9", "#CBD5E1")
        dev_card._ref_imgs = (ref_im_n, ref_im_h)
        id_ref_bg = dev_card.create_image(0, 0, image=ref_im_n, anchor="nw")
        id_ref_tx = dev_card.create_text(0, 0, text="Atualizar dispositivos", font=f_ref_btn, fill="#0F172A", anchor="center")
        ref_hit = [0, 0, 0, 0]
        ref_hov = [False]

        # Apenas 1 filho dentro de dev_card: ViewportScroller sem scrollbar visível
        dev_vp = ViewportScroller(dev_card, bg="#FFFFFF")
        dev_list_f = dev_vp.body

        def _relayout_dev(bx0, by0, bw, bh, _fast):
            px = bx0 + 12
            rx = bx0 + bw - 12
            dev_card.coords(id_dev_title, px, by0 + 16)
            dev_card.coords(id_this_dev, px, by0 + 38)
            btn_x = rx - ref_w
            btn_y = by0 + 10
            dev_card.coords(id_ref_bg, btn_x, btn_y)
            dev_card.coords(id_ref_tx, btn_x + ref_w / 2.0, btn_y + ref_h / 2.0 - 0.5)
            ref_hit[0], ref_hit[1], ref_hit[2], ref_hit[3] = btn_x, btn_y, btn_x + ref_w, btn_y + ref_h
            div_y = by0 + 54
            dev_card.coords(id_dev_div, px, div_y, rx, div_y)
            vp_x = px
            vp_y = div_y + 10
            vp_w = max(80, bw - 24)
            vp_h = max(40, bh - (vp_y - by0) - 8)
            dev_vp.place(x=vp_x, y=vp_y, width=vp_w, height=vp_h)

        dev_card._fc_relayout_hook = _relayout_dev

        def _on_dev_wheel(event):
            dev_vp.scroll_wheel(event, step_scale=0.35)
            return "break"

        dev_vp.bind("<MouseWheel>", _on_dev_wheel)
        dev_list_f.bind("<MouseWheel>", _on_dev_wheel)

        f_host = _get_font(10.0, "bold")
        f_pill = _get_font(8.0, "bold")
        f_sub = _get_font(8.6)
        m_host = tkfont.Font(font=f_host, root=dev_list_f)
        m_pill = tkfont.Font(font=f_pill, root=dev_list_f)
        m_sub = tkfont.Font(font=f_sub, root=dev_list_f)

        device_cards: list[tk.Canvas] = []

        def _create_device_card_canvas(item: dict, is_last: bool) -> tk.Canvas:
            is_cur = bool(item.get("is_current"))
            fill_hex = "#F8FAFC" if is_cur else "#FAF8F4"
            bd_hex = "#0B1B33" if is_cur else "#E2DDD3"
            row_h = 68
            rc = tk.Canvas(dev_list_f, height=row_h, bg="#FFFFFF", bd=0, highlightthickness=0)
            rc.pack(fill="x", pady=(0, 8) if not is_last else 0)
            rc.bind("<MouseWheel>", _on_dev_wheel)

            cs, c_tl, c_tr, c_bl, c_br = _get_card_corners(fill_hex, bd_hex, 10, 1.2 if is_cur else 1.0)
            rc._c_imgs = (c_tl, c_tr, c_bl, c_br)
            rc._pill_imgs = []
            rc._drag_fast_mode = False
            rc._last_w = 0
            rc._hq_job = None

            r_fast = rc.create_rectangle(0, 0, 1, 1, fill=fill_hex, outline=bd_hex, width=1, state="hidden")
            r_h = rc.create_rectangle(0, 0, 1, 1, fill=fill_hex, outline="")
            r_v = rc.create_rectangle(0, 0, 1, 1, fill=fill_hex, outline="")
            l_t = rc.create_line(0, 0, 1, 0, fill=bd_hex, width=1)
            l_b = rc.create_line(0, 0, 1, 0, fill=bd_hex, width=1)
            l_l = rc.create_line(0, 0, 0, 1, fill=bd_hex, width=1)
            l_r = rc.create_line(0, 0, 0, 1, fill=bd_hex, width=1)
            i_tl = rc.create_image(0, 0, image=c_tl, anchor="nw")
            i_tr = rc.create_image(0, 0, image=c_tr, anchor="nw")
            i_bl = rc.create_image(0, 0, image=c_bl, anchor="nw")
            i_br = rc.create_image(0, 0, image=c_br, anchor="nw")

            host = str(item.get("hostname") or item.get("device_id") or "PC")
            y_top = 23
            x_cur = 14
            rc.create_text(x_cur, y_top, text=host, font=f_host, fill="#0F172A", anchor="w")
            x_cur += m_host.measure(host) + 10

            pills = []
            if is_cur:
                pills.append(("ESTE PC", "#0B1B33", None, "#FFFFFF"))
            ver_txt = f"v{str(item.get('app_version') or '?').lstrip('v')}"
            pills.append((ver_txt, "#DBEAFE", "#BFDBFE", "#1E40AF"))
            synced_cl = bool(item.get("synced_cloud"))
            pills.append((
                "Consta na nuvem" if synced_cl else "Somente local",
                "#DCFCE7" if synced_cl else "#FEF3C7",
                "#BBF7D0" if synced_cl else "#FDE68A",
                "#166534" if synced_cl else "#92400E",
            ))

            for p_txt, p_bg, p_bd, p_fg in pills:
                pw = m_pill.measure(p_txt) + 16
                ph = 22
                pimg = _get_pill_photo(pw, ph, 11, p_bg, p_bd)
                rc._pill_imgs.append(pimg)
                rc.create_image(x_cur, y_top, image=pimg, anchor="w")
                rc.create_text(x_cur + pw / 2.0, y_top - 0.5, text=p_txt, font=f_pill, fill=p_fg, anchor="center")
                x_cur += pw + 6

            st_cat = str(item.get("status_cat") or "offline")
            st_lbl = str(item.get("status_label") or "—")
            st_fg = "#166534" if st_cat == "online" else ("#1D4ED8" if st_cat == "today" else "#64748B")
            st_bg = "#DCFCE7" if st_cat == "online" else ("#EFF6FF" if st_cat == "today" else "#F1F5F9")
            st_bd = "#BBF7D0" if st_cat == "online" else ("#BFDBFE" if st_cat == "today" else "#CBD5E1")
            sw = m_pill.measure(st_lbl) + 18
            sh = 23
            s_img = _get_pill_photo(sw, sh, 11, st_bg, st_bd)
            rc._pill_imgs.append(s_img)
            id_st_bg = rc.create_image(0, y_top, image=s_img, anchor="e")
            id_st_tx = rc.create_text(0, y_top - 0.5, text=st_lbl, font=f_pill, fill=st_fg, anchor="center")

            raw_sub = (
                f"Usuário: {item.get('usuario', '—')}   ·   PDV: {item.get('pdv', '—')}   ·   "
                f"Último sinal: {item.get('last_seen_br', '—')}   ·   IP: {item.get('ip_local', '—')}   ·   "
                f"{item.get('modo_instalacao', '—')} ({item.get('device_id', '')})"
            )
            id_sub = rc.create_text(14, 47, text=raw_sub, font=f_sub, fill="#475569", anchor="w")

            def _relayout(w: int | None = None, fast: bool | None = None):
                if not rc.winfo_exists():
                    return
                cw = max(240, int(w or rc.winfo_width() or 700))
                is_fast = bool(getattr(top_win, "_in_native_resize", False)) if fast is None else bool(fast)
                if cw == rc._last_w and is_fast == rc._drag_fast_mode:
                    return
                rc._last_w = cw
                rc._drag_fast_mode = is_fast

                if is_fast:
                    rc.itemconfigure(r_fast, state="normal")
                    rc.coords(r_fast, 0, 0, cw - 1, row_h - 1)
                    for item_id in (r_h, r_v, l_t, l_b, l_l, l_r, i_tl, i_tr, i_bl, i_br):
                        rc.itemconfigure(item_id, state="hidden")
                    if rc._hq_job is None:
                        rc._hq_job = rc.after(60, lambda: _relayout(fast=False))
                else:
                    if rc._hq_job is not None:
                        try:
                            rc.after_cancel(rc._hq_job)
                        except Exception:
                            pass
                        rc._hq_job = None
                    rc.itemconfigure(r_fast, state="hidden")
                    for item_id in (r_h, r_v, l_t, l_b, l_l, l_r, i_tl, i_tr, i_bl, i_br):
                        rc.itemconfigure(item_id, state="normal")
                    rc.coords(r_h, cs, 1, max(cs + 1, cw - cs), row_h - 1)
                    rc.coords(r_v, 1, cs, cw - 1, max(cs + 1, row_h - cs))
                    rc.coords(l_t, cs, 0, max(cs + 1, cw - cs), 0)
                    rc.coords(l_b, cs, row_h - 1, max(cs + 1, cw - cs), row_h - 1)
                    rc.coords(l_l, 0, cs, 0, max(cs + 1, row_h - cs))
                    rc.coords(l_r, cw - 1, cs, cw - 1, max(cs + 1, row_h - cs))
                    rc.coords(i_tl, 0, 0)
                    rc.coords(i_tr, cw - cs, 0)
                    rc.coords(i_bl, 0, row_h - cs)
                    rc.coords(i_br, cw - cs, row_h - cs)

                rc.coords(id_st_bg, cw - 14, y_top)
                rc.coords(id_st_tx, cw - 14 - sw / 2.0, y_top - 0.5)
                max_sub_w = max(140, cw - 28)
                txt = raw_sub
                if m_sub.measure(txt) > max_sub_w:
                    while len(txt) > 12 and m_sub.measure(txt + "…") > max_sub_w:
                        txt = txt[:-1]
                    txt = txt.rstrip() + "…"
                rc.itemconfigure(id_sub, text=txt)

            def _restore_chrome():
                rc._last_w = 0
                _relayout(fast=False)

            rc._relayout = _relayout
            rc.restore_shadow_chrome = _restore_chrome
            rc.bind("<Configure>", lambda e: _relayout(e.width))
            rc.bind(
                "<Destroy>",
                lambda _e: rc.after_cancel(rc._hq_job) if getattr(rc, "_hq_job", None) else None,
                add="+",
            )
            _relayout(max(320, int(dev_vp.winfo_width() or 700)), fast=False)
            return rc

        def _render_devices_ui(res_dev: dict):
            for ch in list(dev_list_f.winfo_children()):
                ch.destroy()
            device_cards.clear()

            cur_id = res_dev.get("current_device_id", "")
            in_cloud = bool(res_dev.get("current_registered_cloud"))
            devs = list(res_dev.get("devices") or [])

            if in_cloud:
                dev_card.itemconfigure(
                    id_this_dev,
                    text=f"●  Este dispositivo CONSTA na nuvem (ID: {cur_id})  ·  {len(devs)} PC(s) listado(s)",
                    fill="#15803D",
                )
            else:
                dev_card.itemconfigure(
                    id_this_dev,
                    text=f"●  Este dispositivo consta apenas localmente (ID: {cur_id})  ·  Sincronize para enviar à nuvem",
                    fill="#B45309",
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
                dev_vp.refresh_scrollregion()
                return

            n_devs = len(devs)
            for idx, d in enumerate(devs):
                device_cards.append(_create_device_card_canvas(d, is_last=(idx == n_devs - 1)))
            dev_vp.refresh_scrollregion()

        def _refresh_devices(fetch_cloud: bool = True):
            if fetch_cloud:
                dev_card.itemconfigure(id_this_dev, text="●  Consultando dispositivos na nuvem...", fill="#1976D2")

                def _job():
                    res = list_devices(fetch_cloud=True)
                    def _ui():
                        if not self.winfo_exists():
                            return
                        _render_devices_ui(res)
                        if res.get("error") and not res.get("cloud_ok"):
                            _set_feedback(f"Dispositivos (cache local): {res['error']}", "#B45309")
                    self.after(0, _ui)

                threading.Thread(target=_job, daemon=True).start()
            else:
                _render_devices_ui(list_devices(fetch_cloud=False))

        def _run_sync():
            _set_feedback("Verificando conexão e sincronizando...", "#1976D2")

            def _job():
                res = sync_now(force_all=False, check_network=True)
                def _done():
                    if not self.winfo_exists():
                        return
                    col = "#15803D" if res.get("ok") else ("#B45309" if res.get("offline") else "#DC2626")
                    _set_feedback(res.get("message", ""), col)
                    _refresh_status_labels()
                    _refresh_devices(fetch_cloud=False)
                    if self._app and hasattr(self._app, "show_toast"):
                        self._app.show_toast(res.get("message", ""))
                self.after(0, _done)

            threading.Thread(target=_job, daemon=True).start()

        def _run_pull():
            _set_feedback("Consultando backup na nuvem...", "#1976D2")

            def _job():
                res = pull_from_cloud(check_network=True)
                def _done():
                    if not self.winfo_exists():
                        return
                    col = "#15803D" if res.get("ok") else "#B45309"
                    _set_feedback(res.get("message", ""), col)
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
                _set_feedback("Credencial salva! Conectando e sincronizando com o Firebase...", "#1976D2")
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
                            _set_feedback(f"Firebase conectado! Credencial salva em {dest}.", "#15803D")
                        else:
                            _set_feedback(f"Credencial salva em {dest}. Aguardando conexão com a internet.", "#B45309")
                        _refresh_status_labels()
                        _refresh_devices(fetch_cloud=bool(db is not None))
                    self.after(0, _done_c)

                threading.Thread(target=_connect_and_sync, daemon=True).start()
            except Exception as exc:
                _set_feedback(f"Erro ao importar credencial: {exc}", "#DC2626")

        # Hit-testing e hover dos botões dentro do act_card e dev_card
        def _on_act_motion(event):
            hov = None
            for k_b, x1, y1, x2, y2 in act_hits:
                if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                    hov = k_b
                    break
            if hov != act_hover["id"]:
                act_hover["id"] = hov
                act_card.configure(cursor="hand2" if hov else "")
                for k_b, _wb, im_n, im_h, bid, _tid in act_btn_items:
                    act_card.itemconfigure(bid, image=im_h if k_b == hov else im_n)

        def _on_act_leave(_e):
            if act_hover["id"] is not None:
                act_hover["id"] = None
                act_card.configure(cursor="")
                for _k, _wb, im_n, _im_h, bid, _tid in act_btn_items:
                    act_card.itemconfigure(bid, image=im_n)

        def _on_act_click(event):
            for k_b, x1, y1, x2, y2 in act_hits:
                if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                    if k_b == "sync":
                        _run_sync()
                    elif k_b == "pull":
                        _run_pull()
                    elif k_b == "cred":
                        _import_cred()
                    return

        act_card.bind("<Motion>", _on_act_motion)
        act_card.bind("<Leave>", _on_act_leave)
        act_card.bind("<Button-1>", _on_act_click)

        def _on_dev_motion(event):
            hov = (ref_hit[0] <= event.x <= ref_hit[2] and ref_hit[1] <= event.y <= ref_hit[3])
            if hov != ref_hov[0]:
                ref_hov[0] = hov
                dev_card.configure(cursor="hand2" if hov else "")
                dev_card.itemconfigure(id_ref_bg, image=ref_im_h if hov else ref_im_n)

        def _on_dev_leave(_e):
            if ref_hov[0]:
                ref_hov[0] = False
                dev_card.configure(cursor="")
                dev_card.itemconfigure(id_ref_bg, image=ref_im_n)

        def _on_dev_click(event):
            if ref_hit[0] <= event.x <= ref_hit[2] and ref_hit[1] <= event.y <= ref_hit[3]:
                _refresh_devices(fetch_cloud=True)

        dev_card.bind("<Motion>", _on_dev_motion)
        dev_card.bind("<Leave>", _on_dev_leave)
        dev_card.bind("<Button-1>", _on_dev_click)

        self._nuvem_ui = {
            "fast_cards": [hdr_card, *kpi_cards, act_card, dev_card],
            "device_cards": device_cards,
            "dev_vp": dev_vp,
        }

        _refresh_status_labels()
        _render_devices_ui(list_devices(fetch_cloud=False))
        self.after(150, lambda: _refresh_devices(fetch_cloud=True))

    # ── Aba 5: Touch Screen ──────────────────────────────────────────────────

    def _build_touch_tab(self):
        SCREEN_BG = "#F6F4ED"
        box = tk.Frame(self._content_area, bg=SCREEN_BG)
        box.pack(side="top", fill="both", expand=True, padx=16, pady=(12, 12))

        top_win = self.winfo_toplevel()
        card = self._make_fast_card_canvas(box, height=118, screen_bg=SCREEN_BG)
        card.pack(fill="x")

        state = {"val": bool(self._sys_cfg.get("aumentar_barra_rolagem", False))}
        img_off = _make_checkbox_img(False, size=20, color_rgb=(11, 27, 51, 255), master=top_win)
        img_on = _make_checkbox_img(True, size=20, color_rgb=(11, 27, 51, 255), master=top_win)
        card._chk_imgs = (img_off, img_on)

        id_geral = card.create_text(0, 0, text="Geral", font=_get_font(9.2, "bold"), fill="#334155", anchor="w")
        id_chk = card.create_image(0, 0, image=img_on if state["val"] else img_off, anchor="nw")
        id_title = card.create_text(
            0, 0,
            text="Aumentar o tamanho da barra de rolagem",
            font=_get_font(10.4, "bold"),
            fill="#0F172A",
            anchor="w",
        )
        id_sub = card.create_text(
            0, 0,
            text="Isso pode facilitar o seu manuseio quando está em telas touch screen.",
            font=_get_font(9.1),
            fill="#64748B",
            anchor="w",
        )
        row_hit = [0, 0, 0, 0]

        def _toggle(_e=None):
            state["val"] = not state["val"]
            card.itemconfigure(id_chk, image=img_on if state["val"] else img_off)
            self._sys_cfg["aumentar_barra_rolagem"] = state["val"]
            _save_sistema_config(self._sys_cfg)
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast(
                    "Barra de rolagem ampliada ativada." if state["val"] else "Barra de rolagem padrão restaurada."
                )

        def _set_state(val: bool):
            state["val"] = bool(val)
            card.itemconfigure(id_chk, image=img_on if state["val"] else img_off)

        self._chk_touch_scroll = type("_TouchChkProxy", (), {"set": staticmethod(_set_state), "toggle": staticmethod(_toggle)})()

        def _relayout(bx0, by0, bw, bh, _fast):
            px = bx0 + 14
            rx = bx0 + bw - 14
            card.coords(id_geral, px, by0 + 16)
            card.coords(id_chk, px, by0 + 43)
            tx = px + 32
            card.coords(id_title, tx, by0 + 49)
            card.coords(id_sub, tx, by0 + 72)
            card.itemconfigure(id_sub, width=max(180, rx - tx))
            row_hit[0], row_hit[1], row_hit[2], row_hit[3] = px, by0 + 36, rx, by0 + 88

        card._fc_relayout_hook = _relayout

        card.bind(
            "<Motion>",
            lambda e: card.configure(
                cursor="hand2"
                if (row_hit[0] <= e.x <= row_hit[2] and row_hit[1] <= e.y <= row_hit[3])
                else ""
            ),
        )
        card.bind("<Leave>", lambda _e: card.configure(cursor=""))
        card.bind(
            "<Button-1>",
            lambda e: _toggle() if (row_hit[0] <= e.x <= row_hit[2] and row_hit[1] <= e.y <= row_hit[3]) else None,
        )

        self._touch_ui = {"cards": [card]}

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
        from components.ui_primitives import _hex_to_rgba, _make_box_img
        from pages.cadastro_produtos import _RoundedSelect

        SCREEN_BG = "#F6F4ED"
        box = tk.Frame(self._content_area, bg=SCREEN_BG)
        box.pack(side="top", fill="both", expand=True, padx=16, pady=(12, 12))

        top_win = self.winfo_toplevel()
        pill_cache: dict = getattr(top_win, "_nuvem_pill_cache", None)
        if pill_cache is None:
            pill_cache = {}
            top_win._nuvem_pill_cache = pill_cache

        def _pill_photo(pw: int, ph: int, r: int, bg_h: str, bd_h: str | None):
            b_rgba = _hex_to_rgba(bd_h) if bd_h else None
            ck = (int(pw), int(ph), int(r), bg_h, bd_h)
            im = pill_cache.get(ck)
            if im is None:
                if len(pill_cache) > 180:
                    pill_cache.clear()
                im = _make_box_img(pw, ph, r, _hex_to_rgba(bg_h), b_rgba, border_px=1.0 if b_rgba else 0.0, master=top_win)
                pill_cache[ck] = im
            return im

        card = self._make_fast_card_canvas(box, height=442, screen_bg=SCREEN_BG)
        card.pack(fill="x")

        use_new_ref = [bool(self._sys_cfg.get("usar_nova_tela_inicial", True))]
        self._fav_slot_widgets = []

        # Checkbox verde escuro supersampled desenhado direto no Canvas
        img_off = _make_checkbox_img(False, size=20, color_rgb=(20, 83, 45, 255), master=top_win)
        img_on = _make_checkbox_img(True, size=20, color_rgb=(20, 83, 45, 255), master=top_win)
        card._fav_chk_imgs = (img_off, img_on)

        id_geral = card.create_text(0, 0, text="Geral", font=_get_font(9.2, "bold"), fill="#334155", anchor="w")
        id_chk = card.create_image(0, 0, image=img_on if use_new_ref[0] else img_off, anchor="nw")
        id_t_chk = card.create_text(0, 0, text="Usar a nova tela inicial", font=_get_font(10.2, "bold"), fill="#0F172A", anchor="w")
        id_d_chk = card.create_text(0, 0, text="Você pode personalizar seus botões favoritos", font=_get_font(9.0), fill="#64748B", anchor="w")
        id_div = card.create_line(0, 0, 1, 0, fill="#EDE9E1", width=1)

        id_col1_hdr = card.create_text(0, 0, text="Primeira coluna", font=_get_font(9.2, "bold"), fill="#334155", anchor="w")
        id_col2_hdr = card.create_text(0, 0, text="Segunda coluna", font=_get_font(9.2, "bold"), fill="#334155", anchor="w")

        fav_options = [("", "— Nenhum —")] + [(opt, opt) for opt in FAVORITOS_OPTIONS if opt]
        row_names = ["Primeira linha", "Segunda linha", "Terceira linha"]
        slot_lbl_ids: list[tuple[str, int, int]] = []
        slot_selects: dict[tuple[str, int], _RoundedSelect] = {}

        def _sync_enabled_state():
            en = use_new_ref[0]
            for sel in slot_selects.values():
                sel.configure(cursor="hand2" if en else "")
                if not en and getattr(sel, "_open", False):
                    sel.close_popup()
            for _ck, _i, lid in slot_lbl_ids:
                card.itemconfigure(lid, fill="#475569" if en else "#94A3B8")

        def _save_and_sync(show_feedback: bool = False):
            for (ck, idx), sel in slot_selects.items():
                self._sys_cfg.setdefault(ck, ["", "", ""])[idx] = sel.get()
            self._sys_cfg["usar_nova_tela_inicial"] = use_new_ref[0]
            _save_sistema_config(self._sys_cfg)
            self._sync_home_favorites()
            if show_feedback and self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Favoritos salvos e aplicados na tela inicial!")

        for col_key in ("favoritos_col1", "favoritos_col2"):
            slots = self._sys_cfg.setdefault(col_key, ["", "", ""])
            for idx, rname in enumerate(row_names):
                lid = card.create_text(0, 0, text=rname, font=_get_font(8.9, "semibold"), fill="#475569", anchor="w")
                slot_lbl_ids.append((col_key, idx, lid))
                init_val = slots[idx] if idx < len(slots) else ""
                sel = _RoundedSelect(
                    card,
                    options=fav_options,
                    selected_key=init_val,
                    height=38,
                    radius=9,
                    bg_outer="#FFFFFF",
                    on_change=lambda val, ck=col_key, i=idx: _save_and_sync(False),
                )
                orig_toggle = sel._toggle_popup
                sel.bind("<Button-1>", lambda e, fn=orig_toggle: fn(e) if use_new_ref[0] else None)
                slot_selects[(col_key, idx)] = sel
                self._fav_slot_widgets.append(sel)

        _sync_enabled_state()

        # Botões em pílula centralizados na base do card (0 HWNDs filhos)
        rst_w, rst_h = 226, 38
        sav_w, sav_h = 162, 38
        im_rs_n = _pill_photo(rst_w, rst_h, 9, "#FFFFFF", "#CBD5E1")
        im_rs_h = _pill_photo(rst_w, rst_h, 9, "#F1F5F9", "#CBD5E1")
        im_sv_n = _pill_photo(sav_w, sav_h, 9, "#0B1B33", None)
        im_sv_h = _pill_photo(sav_w, sav_h, 9, "#162B4E", None)
        card._fav_btn_imgs = (im_rs_n, im_rs_h, im_sv_n, im_sv_h)

        id_rs_bg = card.create_image(0, 0, image=im_rs_n, anchor="nw")
        id_rs_tx = card.create_text(0, 0, text="RESTAURAR FAVORITOS PADRÃO", font=_get_font(8.8, "bold"), fill="#0F172A", anchor="center")
        id_sv_bg = card.create_image(0, 0, image=im_sv_n, anchor="nw")
        id_sv_tx = card.create_text(0, 0, text="SALVAR FAVORITOS", font=_get_font(8.8, "bold"), fill="#FFFFFF", anchor="center")

        chk_hit = [0, 0, 0, 0]
        btn_hits: dict[str, tuple[int, int, int, int]] = {}
        hov_state = {"id": None}

        def _toggle_chk():
            use_new_ref[0] = not use_new_ref[0]
            card.itemconfigure(id_chk, image=img_on if use_new_ref[0] else img_off)
            _sync_enabled_state()
            _save_and_sync(False)

        def _set_chk_val(val: bool):
            use_new_ref[0] = bool(val)
            card.itemconfigure(id_chk, image=img_on if use_new_ref[0] else img_off)
            _sync_enabled_state()

        self._chk_nova_home = type("_FavChkProxy", (), {"set": staticmethod(_set_chk_val), "toggle": staticmethod(_toggle_chk)})()

        def _restore_defaults():
            defs = get_default_sistema_config()
            self._sys_cfg["usar_nova_tela_inicial"] = defs["usar_nova_tela_inicial"]
            self._sys_cfg["favoritos_col1"] = list(defs["favoritos_col1"])
            self._sys_cfg["favoritos_col2"] = list(defs["favoritos_col2"])
            _save_sistema_config(self._sys_cfg)
            _set_chk_val(True)
            for idx, v in enumerate(defs["favoritos_col1"]):
                slot_selects[("favoritos_col1", idx)].set(v)
            for idx, v in enumerate(defs["favoritos_col2"]):
                slot_selects[("favoritos_col2", idx)].set(v)
            self._sync_home_favorites()
            if self._app and hasattr(self._app, "show_toast"):
                self._app.show_toast("Favoritos padrão restaurados!")

        def _relayout_fav(bx0, by0, bw, bh, _fast):
            px = bx0 + 14
            rx = bx0 + bw - 14
            usable = max(320, bw - 28)

            card.coords(id_geral, px, by0 + 14)
            card.coords(id_chk, px, by0 + 38)
            card.coords(id_t_chk, px + 32, by0 + 44)
            card.coords(id_d_chk, px + 32, by0 + 66)
            chk_hit[0], chk_hit[1], chk_hit[2], chk_hit[3] = px, by0 + 32, min(rx, px + 380), by0 + 82

            div_y = by0 + 92
            card.coords(id_div, px, div_y, rx, div_y)

            gap = 20
            half_w = (usable - gap) // 2
            x_c2 = px + half_w + gap
            c2_w = max(140, usable - half_w - gap)

            card.coords(id_col1_hdr, px, div_y + 18)
            card.coords(id_col2_hdr, x_c2, div_y + 18)

            row_y0 = div_y + 44
            for ck, idx, lid in slot_lbl_ids:
                cx_s = px if ck == "favoritos_col1" else x_c2
                cw_s = half_w if ck == "favoritos_col1" else c2_w
                ry = row_y0 + idx * 70
                card.coords(lid, cx_s, ry)
                slot_selects[(ck, idx)].place(x=cx_s, y=ry + 12, width=cw_s, height=38)

            # Botões centralizados abaixo das 3 linhas
            tot_bw = rst_w + 12 + sav_w
            bx_start = bx0 + max(14, (bw - tot_bw) // 2)
            by_btn = row_y0 + 3 * 70 + 12

            card.coords(id_rs_bg, bx_start, by_btn)
            card.coords(id_rs_tx, bx_start + rst_w / 2.0, by_btn + rst_h / 2.0 - 0.5)
            btn_hits["reset"] = (bx_start, by_btn, bx_start + rst_w, by_btn + rst_h)

            bx_sav = bx_start + rst_w + 12
            card.coords(id_sv_bg, bx_sav, by_btn)
            card.coords(id_sv_tx, bx_sav + sav_w / 2.0, by_btn + sav_h / 2.0 - 0.5)
            btn_hits["save"] = (bx_sav, by_btn, bx_sav + sav_w, by_btn + sav_h)

        card._fc_relayout_hook = _relayout_fav

        def _on_motion(event):
            hov = None
            if chk_hit[0] <= event.x <= chk_hit[2] and chk_hit[1] <= event.y <= chk_hit[3]:
                hov = "chk"
            else:
                for kb, (x1, y1, x2, y2) in btn_hits.items():
                    if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                        hov = kb
                        break
            if hov != hov_state["id"]:
                hov_state["id"] = hov
                card.configure(cursor="hand2" if hov else "")
                card.itemconfigure(id_rs_bg, image=im_rs_h if hov == "reset" else im_rs_n)
                card.itemconfigure(id_sv_bg, image=im_sv_h if hov == "save" else im_sv_n)

        def _on_leave(_e):
            if hov_state["id"] is not None:
                hov_state["id"] = None
                card.configure(cursor="")
                card.itemconfigure(id_rs_bg, image=im_rs_n)
                card.itemconfigure(id_sv_bg, image=im_sv_n)

        def _on_click(event):
            if chk_hit[0] <= event.x <= chk_hit[2] and chk_hit[1] <= event.y <= chk_hit[3]:
                _toggle_chk()
                return
            for kb, (x1, y1, x2, y2) in btn_hits.items():
                if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                    if kb == "reset":
                        _restore_defaults()
                    elif kb == "save":
                        _save_and_sync(True)
                    return

        card.bind("<Motion>", _on_motion)
        card.bind("<Leave>", _on_leave)
        card.bind("<Button-1>", _on_click)

        self._favoritos_ui = {
            "cards": [card],
            "controls": list(slot_selects.values()),
        }

    def force_immediate_responsive_layout(self, w: int | None = None, h: int | None = None, fast_only: bool = False):
        """Sincroniza cards Canvas 9-slice da aba ativa no mesmo padrão fluido da Home."""
        try:
            if self._active_tab == "sessao":
                sui = getattr(self, "_sessao_ui", None)
                if not sui:
                    return
                for fc in sui.get("cards", []):
                    if fc is not None and fc.winfo_exists() and hasattr(fc, "_fc_paint"):
                        fc._fc_paint(fast=fast_only, force=True)
                if not fast_only:
                    self.update_idletasks()
                return

            if self._active_tab == "empresa":
                eui = getattr(self, "_empresa_ui", None)
                if not eui:
                    return
                for fc in eui.get("cards", []):
                    if fc is not None and fc.winfo_exists() and hasattr(fc, "_fc_paint"):
                        fc._fc_paint(fast=fast_only, force=not fast_only)
                if not fast_only:
                    for ent in eui.get("entries", []):
                        if ent is not None and ent.winfo_exists() and getattr(ent, "_h3_fast_drawn", False):
                            ent._redraw()
                    self.update_idletasks()
                return

            if self._active_tab == "complemento":
                cui = getattr(self, "_complemento_ui", None)
                if not cui:
                    return
                for fc in cui.get("cards", []):
                    if fc is not None and fc.winfo_exists() and hasattr(fc, "_fc_paint"):
                        fc._fc_paint(fast=fast_only, force=not fast_only)
                if not fast_only:
                    for ctrl in cui.get("controls", []):
                        if ctrl is not None and ctrl.winfo_exists() and getattr(ctrl, "_h3_fast_drawn", False) and hasattr(ctrl, "_redraw"):
                            ctrl._redraw()
                    ab = cui.get("act_bar")
                    if ab is not None and ab.winfo_exists() and hasattr(ab, "_relayout"):
                        ab._relayout()
                    self.update_idletasks()
                return

            if self._active_tab == "touch":
                tui = getattr(self, "_touch_ui", None)
                if not tui:
                    return
                for fc in tui.get("cards", []):
                    if fc is not None and fc.winfo_exists() and hasattr(fc, "_fc_paint"):
                        fc._fc_paint(fast=fast_only, force=not fast_only)
                if not fast_only:
                    self.update_idletasks()
                return

            if self._active_tab == "favoritos":
                fui = getattr(self, "_favoritos_ui", None)
                if not fui:
                    return
                for fc in fui.get("cards", []):
                    if fc is not None and fc.winfo_exists() and hasattr(fc, "_fc_paint"):
                        fc._fc_paint(fast=fast_only, force=not fast_only)
                if not fast_only:
                    for ctrl in fui.get("controls", []):
                        if ctrl is not None and ctrl.winfo_exists() and getattr(ctrl, "_h3_fast_drawn", False) and hasattr(ctrl, "_redraw"):
                            ctrl._redraw()
                    self.update_idletasks()
                return

            ui = getattr(self, "_nuvem_ui", None)
            if self._active_tab != "nuvem" or not ui:
                if not fast_only:
                    self.update_idletasks()
                return

            dev_vp = ui.get("dev_vp")
            for fc in ui.get("fast_cards", []):
                if fc is not None and fc.winfo_exists() and hasattr(fc, "_fc_paint"):
                    fc._fc_paint(fast=fast_only, force=not fast_only)

            if fast_only:
                if dev_vp is not None and dev_vp.winfo_exists():
                    dev_vp.refresh_scrollregion()
                return

            self.update_idletasks()
            vp_w = int(dev_vp.winfo_width() or 0) if (dev_vp is not None and dev_vp.winfo_exists()) else 0
            for dc in list(ui.get("device_cards") or []):
                if dc is not None and dc.winfo_exists():
                    if vp_w >= 120 and hasattr(dc, "_relayout"):
                        dc._relayout(vp_w, fast=False)
                    elif hasattr(dc, "restore_shadow_chrome"):
                        dc.restore_shadow_chrome()
            if dev_vp is not None and dev_vp.winfo_exists():
                dev_vp.refresh_scrollregion()
        except Exception:
            pass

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
