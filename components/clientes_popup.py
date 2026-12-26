"""
PDV - Ponto de Venda
Componente: Popup / Modal de Clientes
Visual limpo e moderno com:
- Cabeçalho branco: ícone de pessoas + "Clientes" + botão pill "Fechar"
- Corpo bege suave (#F6F4ED) com campo de busca arredondado e lupa outline
- Lista de clientes com avatar circular de iniciais, nome, subtítulo e botão de edição
- Efeito hover destacado em cada linha de cliente (card branco arredondado + borda sutil)
- Rodapé dividido: CANCELAR (ESC) | + NOVO CLIENTE (INSERT) em azul da marca (#0B1B33)
"""

import os
import re
import sys
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from data.clientes_db import get_all_clientes
from pages.area_admin import _ThinScrollbar, _get_font, _hex_to_rgba, _make_box_img
from components.ui_primitives import create_modal_scrim, present_rounded_popup, scroll_canvas_wheel
from pages.cadastro_produtos import _LayeredPopupShadow, _clip_popup_rounded, _set_win32_owner

_HDR_BG = "#FFFFFF"
_BODY_BG = "#F6F4ED"
_TILE_BG = "#FAF8F4"
_TILE_BD = "#DDD8CE"
_DIVIDER = "#E3E0D7"
_BRAND = COLORS.get("primary", "#0B1B33")
_BRAND_HOVER = COLORS.get("primary_hover", "#162B4E")
_TEXT_DARK = "#0F172A"
_TEXT_MUTED = "#64748B"

_CIRCLE_PIL_CACHE: dict[tuple, Image.Image] = {}
_PENCIL_PIL_CACHE: dict[str, Image.Image] = {}


def _load_people_outline_pil(size: tuple[int, int] = (20, 18), color_hex: str = "#64748B") -> Image.Image:
    """Ícone de duas pessoas em outline 4x LANCZOS para o cabeçalho."""
    sc = 4
    w, h = size
    W, H = w * sc, h * sc
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = _hex_to_rgba(color_hex)
    stroke = max(2, int(round(1.6 * sc)))
    # Pessoa principal à esquerda
    d.ellipse([W * 0.14, H * 0.12, W * 0.48, H * 0.48], fill=col)
    d.pieslice([W * 0.04, H * 0.52, W * 0.58, H * 1.10], 180, 360, fill=col)
    # Pessoa secundária à direita
    d.ellipse([W * 0.52, H * 0.18, W * 0.78, H * 0.46], fill=col)
    d.pieslice([W * 0.44, H * 0.54, W * 0.94, H * 1.08], 180, 360, fill=col)
    return im.resize((w, h), Image.Resampling.LANCZOS)


def _make_search_outline_img(size: int = 16, color_hex: str = _TEXT_DARK, master=None) -> ImageTk.PhotoImage:
    """Ícone lupa outline 4x LANCZOS."""
    sc = 4
    S = size * sc
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = _hex_to_rgba(color_hex)
    st = max(2, int(round(1.55 * sc)))
    d.ellipse([2 * sc, 2 * sc, 10.8 * sc, 10.8 * sc], outline=col, width=st)
    d.line([(9.6 * sc, 9.6 * sc), (14 * sc, 14 * sc)], fill=col, width=st)
    return ImageTk.PhotoImage(im.resize((size, size), Image.Resampling.LANCZOS), master=master)


def _get_circle_pil(size: int, fill_hex: str, border_hex: str) -> Image.Image:
    key = (int(size), fill_hex, border_hex)
    im = _CIRCLE_PIL_CACHE.get(key)
    if im is not None:
        return im
    sc = 4
    S = int(size) * sc
    raw = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(raw)
    d.ellipse(
        [sc * 0.5, sc * 0.5, S - 1 - sc * 0.5, S - 1 - sc * 0.5],
        fill=_hex_to_rgba(fill_hex),
        outline=_hex_to_rgba(border_hex),
        width=max(2, sc),
    )
    im = raw.resize((int(size), int(size)), Image.Resampling.LANCZOS)
    _CIRCLE_PIL_CACHE[key] = im
    return im


def _get_pencil_pil(color_hex: str = _TEXT_DARK) -> Image.Image:
    if color_hex in _PENCIL_PIL_CACHE:
        return _PENCIL_PIL_CACHE[color_hex]
    base_dir = sys._MEIPASS if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS") else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p = os.path.join(base_dir, "assets", "icons", "icon_pencil_navy.png")
    if os.path.exists(p):
        try:
            raw = Image.open(p).convert("RGBA")
            bbox = raw.getbbox()
            if bbox:
                raw = raw.crop(bbox)
            res = raw.resize((13, 13), Image.Resampling.LANCZOS)
            alpha = res.split()[3]
            r, g, b, _ = _hex_to_rgba(color_hex)
            colored = Image.new("RGBA", res.size, (r, g, b, 255))
            colored.putalpha(alpha)
            _PENCIL_PIL_CACHE[color_hex] = colored
            return colored
        except Exception:
            pass
    # Fallback vetorial 4x LANCZOS
    sc = 4
    S = 14 * sc
    raw = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(raw)
    col = _hex_to_rgba(color_hex)
    d.polygon([(3 * sc, 9.5 * sc), (9.8 * sc, 2.7 * sc), (11.7 * sc, 4.6 * sc), (4.9 * sc, 11.4 * sc)], fill=col)
    d.polygon([(2 * sc, 12.2 * sc), (3 * sc, 9.5 * sc), (4.9 * sc, 11.4 * sc)], fill=col)
    im = raw.resize((14, 14), Image.Resampling.LANCZOS)
    _PENCIL_PIL_CACHE[color_hex] = im
    return im


def _client_initials(nome: str) -> str:
    tokens = [t for t in re.findall(r"[A-Za-zÀ-ÿ0-9]+", str(nome or "").upper()) if t]
    if not tokens:
        return "CL"
    if len(tokens) == 1:
        return tokens[0][:2]
    return f"{tokens[0][0]}{tokens[-1][0]}"


def _client_subtitle(cli: dict) -> str:
    nome = str(cli.get("nome") or "").upper()
    if "CONSUMIDOR FINAL" in nome:
        return "Padrão do balcão"
    tel = str(cli.get("telefone_celular") or cli.get("telefone_comercial") or "").strip()
    obs = str(cli.get("observacoes") or "").strip()
    cat = str(cli.get("categoria") or "").strip()
    if obs and tel:
        return f"{obs} • {tel}"
    if tel:
        if cat and cat.lower() != "padrão":
            return f"{cat} • {tel}"
        return tel
    if obs:
        return obs
    if cat and cat.lower() != "padrão":
        return f"Cliente {cat}"
    return "Cliente cadastrado"


class MaterialTooltip:
    """Tooltip discreto para o botão Editar."""

    def __init__(self, target_widget, text: str = "Editar"):
        self.target = target_widget
        self.text = text
        self.tip_window = None

    def show_at(self, rx: int, ry: int):
        if self.tip_window or not self.target.winfo_exists():
            return
        try:
            self.tip_window = tw = tk.Toplevel(self.target)
            tw.wm_overrideredirect(True)
            tw.attributes("-topmost", True)
            _set_win32_owner(tw, self.target.winfo_toplevel())
            lbl = tk.Label(
                tw, text=self.text, font=_get_font(8.5, "semibold"),
                fg="#FFFFFF", bg=_BRAND, padx=8, pady=3, bd=0,
            )
            lbl.pack()
            tw.update_idletasks()
            tw_w = tw.winfo_width()
            tw_h = tw.winfo_height()
            tw.geometry(f"{tw_w}x{tw_h}+{int(rx - tw_w // 2)}+{int(ry)}")
        except Exception:
            self.hide()

    def hide(self, _=None):
        if self.tip_window:
            try:
                self.tip_window.destroy()
            except Exception:
                pass
            self.tip_window = None


class ClienteItemWidget(tk.Canvas):
    """Linha de cliente em Canvas único com avatar circular, lápis e hover com salto + destaque."""

    _HEIGHT = 62

    def __init__(self, parent, cliente: dict, on_select=None, on_edit=None, em_atraso: bool = False, **kw):
        super().__init__(parent, height=self._HEIGHT, bg=_BODY_BG, bd=0, highlightthickness=0, cursor="hand2")
        self.cliente = dict(cliente or {})
        self._on_select = on_select
        self._on_edit = on_edit
        self._em_atraso = bool(em_atraso)
        self._editable = bool(self.cliente.get("editavel", True) or on_edit is not None)

        self._row_hovered = False
        self._edit_hovered = False
        self._cur_dy = 0
        self._target_dy = 0
        self._anim_job = None
        self._last_w = 0
        hover_cache = getattr(parent, "_row_hover_cache", None)
        if hover_cache is None:
            hover_cache = {}
            parent._row_hover_cache = hover_cache
        self._hover_card_cache = hover_cache

        icons = getattr(parent, "_row_icons", None)
        if icons is None:
            icons = {
                "av_norm": ImageTk.PhotoImage(_get_circle_pil(38, _TILE_BG, _TILE_BD), master=parent),
                "av_hov": ImageTk.PhotoImage(_get_circle_pil(38, "#F2F0E8", "#D4CFC4"), master=parent),
                "av_late_norm": ImageTk.PhotoImage(_get_circle_pil(38, "#FEE2E2", "#EF4444"), master=parent),
                "av_late_hov": ImageTk.PhotoImage(_get_circle_pil(38, "#FECACA", "#DC2626"), master=parent),
                "ed_norm": ImageTk.PhotoImage(_get_box_pil_simple(32, 32, 9, _TILE_BG, _TILE_BD), master=parent),
                "ed_hov": ImageTk.PhotoImage(_get_box_pil_simple(32, 32, 9, _BRAND, _BRAND), master=parent),
                "pen_norm": ImageTk.PhotoImage(_get_pencil_pil(_TEXT_DARK), master=parent),
                "pen_hov": ImageTk.PhotoImage(_get_pencil_pil("#FFFFFF"), master=parent),
            }
            parent._row_icons = icons
        self._avatar_norm = icons["av_late_norm"] if self._em_atraso else icons["av_norm"]
        self._avatar_hov = icons["av_late_hov"] if self._em_atraso else icons["av_hov"]
        self._name_fg = "#DC2626" if self._em_atraso else _TEXT_DARK
        self._initials_fg = "#B91C1C" if self._em_atraso else _TEXT_DARK
        self._edit_norm = icons["ed_norm"]
        self._edit_hov = icons["ed_hov"]
        self._pencil_norm = icons["pen_norm"]
        self._pencil_hov = icons["pen_hov"]

        self.tooltip = None
        self._edit_bbox = (0, 0, 0, 0)

        cy = self._HEIGHT // 2 + 1
        self._bg_card_id = self.create_image(14, 4, anchor="nw", state="hidden", tags=("row_lift",))
        self._av_id = self.create_image(42, cy, image=self._avatar_norm, anchor="center", tags=("row_lift",))
        self.create_text(
            42, cy, text=_client_initials(self.cliente.get("nome", "")),
            font=_get_font(9.8, "bold"), fill=self._initials_fg, anchor="center", tags=("row_lift",),
        )
        self._name_id = self.create_text(
            72, 22, text=str(self.cliente.get("nome") or "").upper(),
            font=_get_font(9.8, "bold"), fill=self._name_fg, anchor="w", tags=("row_lift",),
        )
        self._sub_id = self.create_text(
            72, 41, text=_client_subtitle(self.cliente),
            font=_get_font(8.5), fill=_TEXT_MUTED, anchor="w", tags=("row_lift",),
        )

        self._ed_bg_id = None
        self._ed_ico_id = None
        if self._editable:
            self._ed_bg_id = self.create_image(0, cy, image=self._edit_norm, anchor="center", tags=("row_lift",))
            self._ed_ico_id = self.create_image(0, cy, image=self._pencil_norm, anchor="center", tags=("row_lift",))

        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.bind("<Destroy>", self._on_destroy)

    def _cancel_anim(self):
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None

    def _on_destroy(self, _=None):
        self._cancel_anim()
        if self.tooltip is not None:
            self.tooltip.hide()

    def _on_configure(self, event):
        w = int(event.width or self.winfo_width() or 0)
        if w < 100 or w == self._last_w:
            return
        self._last_w = w
        if self._editable and self._ed_bg_id is not None:
            ex = w - 34
            ey = (self._HEIGHT // 2 + 1) + self._cur_dy
            self.coords(self._ed_bg_id, ex, ey)
            self.coords(self._ed_ico_id, ex, ey)
            self._edit_bbox = (ex - 18, (self._HEIGHT // 2 + 1) - 18, ex + 18, (self._HEIGHT // 2 + 1) + 18)
        if self._row_hovered:
            self._apply_row_hover_card(w)

    def _apply_row_hover_card(self, w: int):
        im = self._hover_card_cache.get(w)
        if im is None:
            if len(self._hover_card_cache) > 6:
                self._hover_card_cache.clear()
            im = _make_box_img(
                max(40, w - 28), self._HEIGHT - 6, 12,
                _hex_to_rgba("#ECE9E0"), _hex_to_rgba("#E3DFD4"), 1.0, master=self,
            )
            self._hover_card_cache[w] = im
        self.itemconfigure(self._bg_card_id, image=im, state="normal")

    def _in_edit(self, x: int, y: int) -> bool:
        if not self._editable:
            return False
        x0, y0, x1, y1 = self._edit_bbox
        return x0 <= x <= x1 and (y0 + self._cur_dy) <= y <= (y1 + self._cur_dy)

    def _step_jump(self):
        self._cancel_anim()
        if not self.winfo_exists():
            return
        diff = self._target_dy - self._cur_dy
        if diff == 0:
            return
        step = -1 if diff < 0 else 1
        self.move("row_lift", 0, step)
        self._cur_dy += step
        if self._cur_dy != self._target_dy:
            self._anim_job = self.after(14, self._step_jump)

    def _set_hover_state(self, row_hov: bool, edit_hov: bool):
        if row_hov == self._row_hovered and edit_hov == self._edit_hovered:
            return
        self._cancel_anim()
        self._row_hovered = row_hov
        self._edit_hovered = edit_hov
        new_dy = -1 if row_hov else 0
        diff = new_dy - self._cur_dy
        self._cur_dy = new_dy
        self._target_dy = new_dy
        if diff:
            self.move("row_lift", 0, diff)

        w = int(self.winfo_width() or self._last_w or 0)
        if row_hov and w >= 100:
            self._apply_row_hover_card(w)
            self.itemconfigure(self._av_id, image=self._avatar_hov)
            self.itemconfigure(self._name_id, fill=self._name_fg)
        else:
            self.itemconfigure(self._bg_card_id, state="hidden")
            self.itemconfigure(self._av_id, image=self._avatar_norm)
            self.itemconfigure(self._name_id, fill=self._name_fg)

        if self._editable and self._ed_bg_id is not None:
            if edit_hov:
                self.itemconfigure(self._ed_bg_id, image=self._edit_hov)
                self.itemconfigure(self._ed_ico_id, image=self._pencil_hov)
                ex = (self._edit_bbox[0] + self._edit_bbox[2]) // 2
                rx = self.winfo_rootx() + ex
                ry = self.winfo_rooty() + self._HEIGHT - 2
                if self.tooltip is None:
                    self.tooltip = MaterialTooltip(self, text="Editar")
                self.tooltip.show_at(rx, ry)
            else:
                self.itemconfigure(self._ed_bg_id, image=self._edit_norm)
                self.itemconfigure(self._ed_ico_id, image=self._pencil_norm)
                if self.tooltip is not None:
                    self.tooltip.hide()

    def _on_enter(self, event):
        self._set_hover_state(True, self._in_edit(event.x, event.y))

    def _on_motion(self, event):
        self._set_hover_state(True, self._in_edit(event.x, event.y))

    def _on_leave(self, _=None):
        self._set_hover_state(False, False)

    def _on_click(self, event):
        if self.tooltip is not None:
            self.tooltip.hide()
        if self._in_edit(event.x, event.y):
            if self._on_edit:
                self._on_edit(self.cliente)
            return
        if self._on_select:
            self._on_select(self.cliente)


def _make_box_pil_simple(w: int, h: int, r: int, fill_hex: str, bd_hex: str) -> Image.Image:
    sc = 4
    W, H = w * sc, h * sc
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(
        [0, 0, W - 1, H - 1],
        radius=r * sc,
        fill=_hex_to_rgba(fill_hex),
        outline=_hex_to_rgba(bd_hex),
        width=max(2, sc),
    )
    return im.resize((w, h), Image.Resampling.LANCZOS)


def _get_box_pil_simple(w: int, h: int, r: int, fill_hex: str, bd_hex: str) -> Image.Image:
    return _make_box_pil_simple(w, h, r, fill_hex, bd_hex)


def _bring_to_foreground(window):
    """Garante janela ativa sem forçar recomposição -topmost duplicada no DWM."""
    try:
        window.lift()
    except Exception:
        pass


class ClientesPopup:
    """Modal moderno de seleção e busca de Clientes no padrão visual da aplicação."""

    WIDTH = 740
    HEIGHT = 458

    def __init__(self, parent, on_select=None, on_novo=None, on_edit=None, on_close=None):
        self._parent = parent
        self._on_select = on_select
        self._on_novo = on_novo
        self._on_edit = on_edit
        self._on_close = on_close

        raw = [c for c in get_all_clientes() if isinstance(c, dict) and c.get("ativo", True)]
        # Mantém CONSUMIDOR FINAL - PADRÃO no topo para seleção imediata no balcão
        raw.sort(key=lambda c: (0 if "CONSUMIDOR FINAL" in str(c.get("nome", "")).upper() else 1, c.get("id", 0)))
        self._all_clientes = raw
        try:
            from data.clientes_credito_db import get_clientes_em_atraso_keys
            self._atraso_ids, self._atraso_nomes = get_clientes_em_atraso_keys()
        except Exception:
            self._atraso_ids, self._atraso_nomes = set(), set()
        self._items_widgets: list[ClienteItemWidget] = []
        self._filtered_clientes = []
        self._is_closed = False
        self._search_focused = False
        self._search_box_cache = {}
        self._is_placeholder = True

        _bring_to_foreground(self._parent)

        self._parent.update_idletasks()
        prx = self._parent.winfo_rootx()
        pry = self._parent.winfo_rooty()
        prw = self._parent.winfo_width()
        prh = self._parent.winfo_height()

        # 1. Scrim semi-transparente sobre a janela principal (retirado antes de montar)
        self._scrim = create_modal_scrim(self._parent, alpha=0.40, bg="#000000")
        self._scrim.bind("<Button-1>", lambda _e: self.close())

        # 2. Janela do Modal com cantos arredondados e sombra externa RGBA
        self.top = tk.Toplevel(self._parent)
        self.top.withdraw()
        self.top.overrideredirect(True)
        self.top.configure(bg=_BODY_BG)
        rx = prx + (prw - self.WIDTH) // 2
        ry = pry + (prh - self.HEIGHT) // 2
        self.top.geometry(f"{self.WIDTH}x{self.HEIGHT}+{rx}+{ry}")
        _set_win32_owner(self.top, self._parent)

        self._sh_mgr = _LayeredPopupShadow(self.top, self._parent)
        self._build_ui()

        present_rounded_popup(
            self.top, self._parent, rx, ry, self.WIDTH, self.HEIGHT,
            radius=16, scrim=self._scrim, shadow=self._sh_mgr, focus_pop=True,
        )

        def _on_parent_focus(_e=None):
            if getattr(self, "_is_closed", False):
                return
            try:
                self._scrim.lift(self._parent)
                if self._sh_mgr._sh_win is not None and self._sh_mgr._sh_win.winfo_exists():
                    self._sh_mgr._sh_win.lift(self._scrim)
                    self.top.lift(self._sh_mgr._sh_win)
                else:
                    self.top.lift(self._scrim)
            except Exception:
                pass

        self._focus_bind_id = self._parent.bind("<FocusIn>", _on_parent_focus, add="+")
        self.top.bind("<Escape>", lambda _: self.close())
        self.top.bind("<Insert>", lambda _: self._handle_novo())
        self.top.bind("<Return>", lambda _: self._select_top_item())

    def _update_scrim_geometry(self):
        self._parent.update_idletasks()
        rx = self._parent.winfo_rootx()
        ry = self._parent.winfo_rooty()
        rw = self._parent.winfo_width()
        rh = self._parent.winfo_height()
        self._scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")

    def _compute_center_pos(self) -> tuple[int, int]:
        self._parent.update_idletasks()
        rx = self._parent.winfo_rootx()
        ry = self._parent.winfo_rooty()
        rw = self._parent.winfo_width()
        rh = self._parent.winfo_height()
        return rx + (rw - self.WIDTH) // 2, ry + (rh - self.HEIGHT) // 2

    def _build_ui(self):
        shell = tk.Frame(self.top, bg=_DIVIDER, bd=0)
        shell.pack(fill="both", expand=True)

        inner = tk.Frame(shell, bg=_BODY_BG, bd=0)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── 1. Cabeçalho ──────────────────────────────────────────────────────
        header = tk.Frame(inner, bg=_HDR_BG, height=62)
        header.pack(fill="x")
        header.pack_propagate(False)

        self._ico_people_hdr = ImageTk.PhotoImage(_load_people_outline_pil((20, 18), "#64748B"), master=header)
        tk.Label(header, image=self._ico_people_hdr, bg=_HDR_BG, bd=0).pack(side="left", padx=(22, 10))
        tk.Label(
            header, text="Clientes", font=_get_font(13, "semibold"),
            fg=_TEXT_DARK, bg=_HDR_BG, bd=0,
        ).pack(side="left")

        # Botão pill "Fechar" à direita
        close_cv = tk.Canvas(header, width=68, height=34, bg=_HDR_BG, bd=0, highlightthickness=0, cursor="hand2")
        close_cv.pack(side="right", padx=20)
        close_norm = _make_box_img(68, 34, 9, _hex_to_rgba(_TILE_BG), _hex_to_rgba(_TILE_BD), 1.0, master=close_cv)
        close_hov = _make_box_img(68, 34, 9, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#B8B3A8"), 1.0, master=close_cv)
        self._close_refs = (close_norm, close_hov)
        cbg_id = close_cv.create_image(0, 0, image=close_norm, anchor="nw")
        close_cv.create_text(34, 17, text="Fechar", font=_get_font(9, "bold"), fill=_TEXT_DARK, anchor="center")
        close_cv.bind("<Enter>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_hov))
        close_cv.bind("<Leave>", lambda _e: close_cv.itemconfigure(cbg_id, image=close_norm))
        close_cv.bind("<Button-1>", lambda _e: self.close())

        tk.Frame(inner, bg=_DIVIDER, height=1).pack(fill="x")

        # ── 2. Campo de Busca arredondado ─────────────────────────────────────
        search_wrap = tk.Frame(inner, bg=_BODY_BG)
        search_wrap.pack(fill="x", padx=20, pady=(16, 10))

        self._search_cv = tk.Canvas(search_wrap, height=44, bg=_BODY_BG, bd=0, highlightthickness=0)
        self._search_cv.pack(fill="x")
        self._search_cv.bind("<Configure>", lambda _e: self._draw_search_box())
        self._search_cv.bind("<Button-1>", lambda _e: self._entry.focus_set())

        self._ico_search = _make_search_outline_img(16, _TEXT_DARK, master=self._search_cv)
        self._search_cv.create_image(22, 22, image=self._ico_search, anchor="center", tags=("ico",))

        self._search_var = tk.StringVar()
        self._entry = tk.Entry(
            self._search_cv,
            textvariable=self._search_var,
            font=_get_font(10),
            fg="#7C8492",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground=_BRAND,
            insertwidth=2,
        )
        self._entry.place(x=40, y=11, relwidth=1.0, width=-56, height=22)
        self._entry.insert(0, "Buscar por nome ou telefone...")
        self._is_placeholder = True

        self._entry.bind("<FocusIn>", self._on_search_focus_in)
        self._entry.bind("<FocusOut>", self._on_search_focus_out)
        self._search_var.trace_add("write", lambda *_: self._filter_clientes())

        # ── 3. Rodapé dividido (empacotado antes da lista com altura fixa 55px) ──
        footer_wrap = tk.Frame(inner, bg=_BODY_BG, height=55)
        footer_wrap.pack(fill="x", side="bottom")
        footer_wrap.pack_propagate(False)
        tk.Frame(footer_wrap, bg=_DIVIDER, height=1).pack(fill="x")

        footer = tk.Frame(footer_wrap, bg=_TILE_BG, height=54)
        footer.pack(fill="x")
        footer.pack_propagate(False)
        footer.columnconfigure(0, weight=1, uniform="cli_foot")
        footer.columnconfigure(1, weight=1, uniform="cli_foot")
        footer.rowconfigure(0, weight=1)

        # Metade esquerda: CANCELAR (ESC)
        self._cancel_cv = tk.Canvas(footer, height=54, bg=_TILE_BG, bd=0, highlightthickness=0, cursor="hand2")
        self._cancel_cv.grid(row=0, column=0, sticky="nsew")
        self._cancel_lbls = None
        def _draw_cancel(_e=None):
            cw = int(self._cancel_cv.winfo_width() or 360)
            ch = int(self._cancel_cv.winfo_height() or 54)
            self._cancel_cv.delete("all")
            self._cancel_cv.create_text(cw / 2.0 - 20, ch / 2.0, text="CANCELAR", font=_get_font(9.5, "bold"), fill=_TEXT_DARK, anchor="center")
            self._cancel_cv.create_text(cw / 2.0 + 36, ch / 2.0, text="(ESC)", font=_get_font(9), fill="#334155", anchor="center")
        self._cancel_cv.bind("<Configure>", _draw_cancel)
        self._cancel_cv.bind("<Enter>", lambda _e: self._cancel_cv.configure(bg="#EFECE3"))
        self._cancel_cv.bind("<Leave>", lambda _e: self._cancel_cv.configure(bg=_TILE_BG))
        self._cancel_cv.bind("<Button-1>", lambda _e: self.close())

        # Metade direita: + NOVO CLIENTE (INSERT) em azul oficial (#0B1B33)
        self._novo_cv = tk.Canvas(footer, height=54, bg=_BRAND, bd=0, highlightthickness=0, cursor="hand2")
        self._novo_cv.grid(row=0, column=1, sticky="nsew")
        def _draw_novo(_e=None):
            cw = int(self._novo_cv.winfo_width() or 360)
            ch = int(self._novo_cv.winfo_height() or 54)
            self._novo_cv.delete("all")
            self._novo_cv.create_text(cw / 2.0 - 28, ch / 2.0, text="+ NOVO CLIENTE", font=_get_font(9.5, "bold"), fill="#FFFFFF", anchor="center")
            self._novo_cv.create_text(cw / 2.0 + 58, ch / 2.0, text="(INSERT)", font=_get_font(9), fill="#CBD5E1", anchor="center")
        self._novo_cv.bind("<Configure>", _draw_novo)
        self._novo_cv.bind("<Enter>", lambda _e: self._novo_cv.configure(bg=_BRAND_HOVER))
        self._novo_cv.bind("<Leave>", lambda _e: self._novo_cv.configure(bg=_BRAND))
        self._novo_cv.bind("<Button-1>", lambda _e: self._handle_novo())

        # ── 4. Lista de Clientes rolável ──────────────────────────────────────
        list_container = tk.Frame(inner, bg=_BODY_BG)
        list_container.pack(fill="both", expand=True, pady=(0, 6))

        self._sb = _ThinScrollbar(list_container, bg=_BODY_BG, width=8)
        self._sb.pack(side="right", fill="y", padx=(0, 4), pady=4)

        self._canvas = tk.Canvas(list_container, bg=_BODY_BG, bd=0, highlightthickness=0)
        self._canvas.pack(side="left", fill="both", expand=True)
        self._canvas.configure(yscrollcommand=self._sb.set)
        self._sb._cmd = self._canvas.yview

        self._list_frame = tk.Frame(self._canvas, bg=_BODY_BG)
        self._canvas_win = self._canvas.create_window((0, 0), window=self._list_frame, anchor="nw")

        self._list_frame.bind("<Configure>", lambda _: self._canvas.configure(scrollregion=self._canvas.bbox("all")))
        self._canvas.bind("<Configure>", lambda e: self._canvas.itemconfig(self._canvas_win, width=e.width))
        self._canvas.bind("<MouseWheel>", self._on_wheel)

        self._render_list(self._all_clientes)

    def _draw_search_box(self):
        cw = int(self._search_cv.winfo_width() or 680)
        if cw < 32:
            cw = 680
        b_col = _BRAND if self._search_focused else _TILE_BD
        b_px = 1.4 if self._search_focused else 1.0
        key = (cw, b_col)
        im = self._search_box_cache.get(key)
        if im is None:
            if len(self._search_box_cache) > 8:
                self._search_box_cache.clear()
            im = _make_box_img(cw, 44, 10, (255, 255, 255, 255), _hex_to_rgba(b_col), b_px, master=self._search_cv)
            self._search_box_cache[key] = im
        self._search_cv.delete("box")
        self._search_cv.create_image(0, 0, image=im, anchor="nw", tags=("box",))
        self._search_cv.tag_lower("box")
        self._search_cv.tag_raise("ico")

    def _on_wheel(self, event):
        scroll_canvas_wheel(self._canvas, event, step_scale=0.45, sync_idle=False)

    def _on_search_focus_in(self, _=None):
        self._search_focused = True
        if self._is_placeholder:
            self._entry.delete(0, "end")
            self._entry.configure(fg=_TEXT_DARK)
            self._is_placeholder = False
        self._draw_search_box()

    def _on_search_focus_out(self, _=None):
        self._search_focused = False
        if not self._entry.get().strip():
            self._entry.insert(0, "Buscar por nome ou telefone...")
            self._entry.configure(fg="#7C8492")
            self._is_placeholder = True
        self._draw_search_box()

    def _filter_clientes(self):
        termo = "" if self._is_placeholder else self._search_var.get().strip().lower()
        if termo:
            filtrados = [
                c for c in self._all_clientes
                if (
                    termo in str(c.get("nome", "")).lower()
                    or termo in str(c.get("telefone_celular", "")).lower()
                    or termo in str(c.get("telefone_comercial", "")).lower()
                    or termo in str(c.get("cpf", "")).lower()
                    or termo in str(c.get("observacoes", "")).lower()
                )
            ]
        else:
            filtrados = self._all_clientes
        self._render_list(filtrados)

    def _render_list(self, clientes):
        for child in self._list_frame.winfo_children():
            child.destroy()
        self._items_widgets.clear()
        self._filtered_clientes = clientes

        if not clientes:
            tk.Label(
                self._list_frame, text="Nenhum cliente encontrado.",
                font=_get_font(9.8), fg=_TEXT_MUTED, bg=_BODY_BG, pady=28,
            ).pack(fill="x")
            return

        for cli in clientes:
            cid = cli.get("id")
            cid_s = str(cid).strip() if cid is not None and str(cid).strip() != "" else ""
            nm_k = " ".join(str(cli.get("nome") or "").strip().lower().split())
            is_atr = (cid_s in self._atraso_ids) or (nm_k in self._atraso_nomes)
            item = ClienteItemWidget(
                self._list_frame,
                cliente=cli,
                on_select=self._handle_select,
                on_edit=self._handle_edit,
                em_atraso=is_atr,
            )
            item.pack(fill="x", pady=1)
            item.bind("<MouseWheel>", self._on_wheel, add="+")
            self._items_widgets.append(item)

        self._canvas.yview_moveto(0.0)

    def _select_top_item(self):
        if self._filtered_clientes:
            self._handle_select(self._filtered_clientes[0])

    def _handle_select(self, cliente):
        self.close()
        if self._on_select:
            self._on_select(cliente)

    def _handle_edit(self, cliente):
        self.close()
        if self._on_edit:
            self._on_edit(cliente)

    def _handle_novo(self):
        self.close()
        if self._on_novo:
            self._on_novo()

    def close(self):
        if getattr(self, "_is_closed", False):
            return
        self._is_closed = True
        try:
            if getattr(self, "_focus_bind_id", None):
                self._parent.unbind("<FocusIn>", self._focus_bind_id)
                self._focus_bind_id = None
        except Exception:
            pass
        for item in self._items_widgets:
            try:
                if hasattr(item, "tooltip") and item.tooltip:
                    item.tooltip.hide()
            except Exception:
                pass
        if getattr(self, "_sh_mgr", None) is not None:
            try:
                self._sh_mgr.destroy()
            except Exception:
                pass
        try:
            self.top.destroy()
        except Exception:
            pass
        try:
            if getattr(self, "_scrim", None):
                self._scrim.destroy()
        except Exception:
            pass
        self._scrim = None
        try:
            self._parent.lift()
            self._parent.focus_force()
            self._parent.focus_set()
        except Exception:
            pass
        if self._on_close:
            self._on_close()
