"""
PDV - Ponto de Venda
Página: Início (Home) — Layout Bento Grid estilo ConnectPlug / Caixa Bolo
Com ícones em alta definição, tipografia Segoe UI e letras ampliadas.
"""

import os
import sys
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from data.sistema_config_db import (
    DEFAULT_FAVORITOS_COL1,
    DEFAULT_FAVORITOS_COL2,
    HOME_CARD_SPECS,
    load_sistema_config,
)


# ─────────────────────────────────────────────────────────────────────────────
# Carregador de Ícones em Alta Definição (LANCZOS) e Máscaras de Canto
# ─────────────────────────────────────────────────────────────────────────────

def _load_icon_pil(filename: str, max_size: tuple[int, int]) -> Image.Image:
    """Carrega o ícone PNG RGBA em alta resolução mantendo a proporção exata."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_dir = sys._MEIPASS
    else:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    icon_path = os.path.join(base_dir, "assets", "icons", filename)
    if os.path.exists(icon_path):
        try:
            im = Image.open(icon_path).convert("RGBA")
            bbox = im.getbbox()
            if bbox:
                im = im.crop(bbox)

            max_w, max_h = max_size
            w, h = im.size
            ratio = min(max_w / w, max_h / h)
            new_w = max(1, int(w * ratio))
            new_h = max(1, int(h * ratio))
            return im.resize((new_w, new_h), Image.Resampling.LANCZOS)
        except Exception:
            pass

    return Image.new("RGBA", max_size, (255, 255, 255, 255))


def load_card_icon(filename: str, max_size: tuple[int, int]) -> ctk.CTkImage:
    """Carrega o ícone PNG em alta resolução mantendo a proporção exata sem distorcer ou esticar."""
    im = _load_icon_pil(filename, max_size)
    return ctk.CTkImage(light_image=im, dark_image=im, size=im.size)


# Cache por janela raiz + (radius, outer_hex) para reutilizar imagens de canto entre cards
_CORNER_CACHE: dict[tuple[int, int, str], tuple[ImageTk.PhotoImage, ...]] = {}


def _get_corner_cutouts(widget: tk.Misc, radius: int, outer_hex: str = "#FFFFFF") -> tuple[ImageTk.PhotoImage, ...]:
    """Gera 4 recortes anti-aliased de canto (NW, NE, SW, SE) com centro transparente.

    Ao posicionar sobre o retângulo de fundo do card, qualquer mudança de cor do card
    reflete instantaneamente nos cantos arredondados sem precisar regerar imagens grandes.
    """
    r = max(1, int(radius))
    root = widget.winfo_toplevel()
    key = (id(root), r, outer_hex.upper())
    cached = _CORNER_CACHE.get(key)
    if cached is not None:
        return cached

    oh = outer_hex.lstrip("#")
    rgb = (int(oh[0:2], 16), int(oh[2:4], 16), int(oh[4:6], 16))

    ss = 4  # supersampling 4x para cantos suaves
    full_r = r * ss
    dim = full_r * 2

    alpha = Image.new("L", (dim, dim), 255)
    ImageDraw.Draw(alpha).ellipse((0, 0, dim - 1, dim - 1), fill=0)

    mask = Image.new("RGBA", (dim, dim), (*rgb, 255))
    mask.putalpha(alpha)
    small = mask.resize((r * 2, r * 2), Image.Resampling.LANCZOS)

    cutouts = (
        ImageTk.PhotoImage(small.crop((0, 0, r, r)), master=root),          # NW
        ImageTk.PhotoImage(small.crop((r, 0, r * 2, r)), master=root),      # NE
        ImageTk.PhotoImage(small.crop((0, r, r, r * 2)), master=root),      # SW
        ImageTk.PhotoImage(small.crop((r, r, r * 2, r * 2)), master=root),  # SE
    )
    _CORNER_CACHE[key] = cutouts
    return cutouts


def _rounded_rect_points(x1: float, y1: float, x2: float, y2: float, r: float) -> list[float]:
    """Retorna vértices para criar retângulo com cantos arredondados via create_polygon(smooth=True)."""
    r = max(0.0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    return [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]


# ─────────────────────────────────────────────────────────────────────────────
# Base Única de Card em Canvas Nativo (zero widgets filhos = zero flash)
# ─────────────────────────────────────────────────────────────────────────────

class _BaseCanvasCard(tk.Canvas):
    """Card desenhado integralmente em um único tk.Canvas com buffer atômico.

    Ícones e textos são itens de canvas diretamente sobre o fundo — não existem
    CTkLabels nem tk.Labels filhos, eliminando retângulos de destaque e piscadas
    durante o hover.
    """

    def __init__(self, parent, bg_color: str, icon_file: str, icon_size: tuple[int, int],
                 corner_radius: int = 6, outer_bg: str = "#FFFFFF", on_click=None,
                 focus_on_click: bool = False):
        super().__init__(parent, bg=outer_bg, bd=0, highlightthickness=0, cursor="hand2")
        self._bg = bg_color
        self._hover_bg = self._shade(bg_color, -15)
        self._icon_file = icon_file
        self._icon_size = icon_size
        self._corner_radius = corner_radius
        self._outer_bg = outer_bg
        self._on_click = on_click
        self._focus_on_click = focus_on_click
        self._is_hovered = False
        self._cached_icon_scale: float | None = None
        self._icon_photo: ImageTk.PhotoImage | None = None

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Unmap>", lambda _: self._set_hovered(False))
        self.bind("<Button-1>", self._handle_click)
        self.bind("<Configure>", self._on_configure)

    def _ensure_icon(self, scale: float) -> ImageTk.PhotoImage:
        """Carrega e armazena em cache o ícone escalado com transparência RGBA real."""
        if self._icon_photo is None or self._cached_icon_scale != scale:
            w = max(1, round(self._icon_size[0] * scale))
            h = max(1, round(self._icon_size[1] * scale))
            pil_im = _load_icon_pil(self._icon_file, (w, h))
            self._icon_photo = ImageTk.PhotoImage(pil_im, master=self.winfo_toplevel())
            self._cached_icon_scale = scale
        return self._icon_photo

    def _get_scale(self) -> float:
        try:
            return float(ctk.ScalingTracker.get_widget_scaling(self))
        except Exception:
            return 1.0

    def _on_enter(self, _=None):
        self._set_hovered(True)

    def _on_leave(self, _=None):
        self._set_hovered(False)

    def _set_hovered(self, hovered: bool):
        if self._is_hovered == hovered:
            return
        self._is_hovered = hovered
        fill = self._hover_bg if hovered else self._bg
        self.itemconfig("card_bg", fill=fill)

    def _handle_click(self, _=None):
        if self._focus_on_click:
            try:
                top = self.winfo_toplevel()
                top.lift()
                top.focus_force()
            except Exception:
                pass
        if self._on_click:
            self._on_click()

    def _on_configure(self, _=None):
        self._redraw()

    def _draw_card_base(self, w: int, h: int, scale: float):
        """Desenha o fundo sólido do card (tag 'card_bg') que cobre toda a área."""
        fill = self._hover_bg if self._is_hovered else self._bg
        self.create_rectangle(0, 0, w, h, fill=fill, outline="", width=0, tags=("card_bg",))

    def _draw_card_corners(self, w: int, h: int, scale: float):
        """Aplica máscaras anti-aliased nos 4 cantos sobre todo o conteúdo."""
        r = round(self._corner_radius * scale)
        if r <= 0:
            return
        tl, tr, bl, br = _get_corner_cutouts(self, r, self._outer_bg)
        self.create_image(0, 0, image=tl, anchor="nw", tags=("corners",))
        self.create_image(w, 0, image=tr, anchor="ne", tags=("corners",))
        self.create_image(0, h, image=bl, anchor="sw", tags=("corners",))
        self.create_image(w, h, image=br, anchor="se", tags=("corners",))

    def _redraw(self):
        raise NotImplementedError

    @staticmethod
    def _shade(hex_c: str, delta: int) -> str:
        h = hex_c.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        r = max(0, min(255, r + delta))
        g = max(0, min(255, g + delta))
        b = max(0, min(255, b + delta))
        return f"#{r:02x}{g:02x}{b:02x}"


# ─────────────────────────────────────────────────────────────────────────────
# Componente Card Grande (Balcão, Cliente, Vendedor)
# ─────────────────────────────────────────────────────────────────────────────

class BigCard(_BaseCanvasCard):
    """Card principal com ícone em destaque, título grande, atalho e subtítulo."""

    def __init__(self, parent, bg_color: str, icon_file: str, icon_size: tuple[int, int],
                 title: str, shortcut: str = "", subtitle: str = "", on_click=None,
                 title_size: int = 24, shortcut_size: int = 16, corner_radius: int = 6, **kw):
        super().__init__(
            parent,
            bg_color=bg_color,
            icon_file=icon_file,
            icon_size=icon_size,
            corner_radius=corner_radius,
            on_click=on_click,
            focus_on_click=True,
        )
        self._title = title
        self._shortcut = shortcut
        self._subtitle = subtitle
        self._title_size = title_size
        self._shortcut_size = shortcut_size

    def set_shortcut(self, text: str):
        """Atualiza dinamicamente a etiqueta de atalho do card."""
        if not self._shortcut and text:
            # Mantém o mesmo padrão de fonte usado anteriormente ao adicionar atalho dinâmico
            self._shortcut_size = 15
        self._shortcut = text
        self._redraw()

    def set_subtitle(self, text: str):
        """Atualiza dinamicamente o texto do subtítulo sem alterar o tamanho do card."""
        disp_text = (text or "").strip()
        if len(disp_text) > 46:
            disp_text = disp_text[:43].strip() + "..."
        self._subtitle = disp_text
        self._redraw()

    def _redraw(self):
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1 or h <= 1:
            return

        scale = self._get_scale()
        self.delete("all")

        self._draw_card_base(w, h, scale)

        cx = w / 2.0
        icon_photo = self._ensure_icon(scale)
        icon_h = icon_photo.height()

        # Cria textos temporariamente em y=0 para medir a altura real (inclusive quebra de linha)
        items_specs: list[tuple[int, float]] = []  # (canvas_id, gap_above)

        icon_id = self.create_image(cx, 0, image=icon_photo, anchor="n")
        items_specs.append((icon_id, 0.0))

        title_font = ("Segoe UI", -max(1, round(self._title_size * scale)), "bold")
        title_id = self.create_text(cx, 0, text=self._title, font=title_font, fill="#FFFFFF", anchor="n")
        items_specs.append((title_id, 12.0 * scale))

        if self._shortcut:
            sc_font = ("Segoe UI", -max(1, round(self._shortcut_size * scale)), "bold")
            sc_id = self.create_text(cx, 0, text=self._shortcut, font=sc_font, fill="#FFFFFF", anchor="n")
            items_specs.append((sc_id, 8.0 * scale))

        if self._subtitle:
            sub_font = ("Segoe UI", -max(1, round(12 * scale)), "bold")
            wrap_w = max(100, w - round(24 * scale))
            sub_id = self.create_text(
                cx, 0,
                text=self._subtitle,
                font=sub_font,
                fill="#FFFFFF",
                anchor="n",
                justify="center",
                width=wrap_w,
            )
            items_specs.append((sub_id, 12.0 * scale))

        # Mede alturas exatas e calcula altura total do bloco centralizado
        heights: list[float] = []
        for idx, (cid, gap) in enumerate(items_specs):
            if idx == 0:
                heights.append(float(icon_h))
            else:
                bb = self.bbox(cid)
                heights.append(float(bb[3] - bb[1]) if bb else 0.0)

        total_h = sum(heights) + sum(gap for _, gap in items_specs)
        cur_y = (h - total_h) / 2.0

        for idx, (cid, gap) in enumerate(items_specs):
            cur_y += gap
            if idx == 0:
                self.coords(cid, cx, cur_y)
            else:
                bb = self.bbox(cid)
                dy = cur_y - (bb[1] if bb else 0.0)
                self.move(cid, 0.0, dy)
            cur_y += heights[idx]

        self._draw_card_corners(w, h, scale)


# ─────────────────────────────────────────────────────────────────────────────
# Componente Card Pequeno Horizontal (Coluna da Direita)
# ─────────────────────────────────────────────────────────────────────────────

class SmallCard(_BaseCanvasCard):
    """Card horizontal estreito com ícone à esquerda, título e atalho nítidos e aumentados."""

    def __init__(self, parent, bg_color: str, icon_file: str, icon_size: tuple[int, int],
                 title: str, shortcut: str = "", em_breve: bool = False, on_click=None,
                 corner_radius: int = 6, **kw):
        super().__init__(
            parent,
            bg_color=bg_color,
            icon_file=icon_file,
            icon_size=icon_size,
            corner_radius=corner_radius,
            on_click=on_click,
            focus_on_click=False,
        )
        self._title = title
        self._shortcut = shortcut
        self._em_breve = em_breve

    def set_shortcut(self, text: str):
        """Atualiza dinamicamente a etiqueta de atalho do card."""
        self._shortcut = text
        self._redraw()

    def _redraw(self):
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1 or h <= 1:
            return

        scale = self._get_scale()
        self.delete("all")

        self._draw_card_base(w, h, scale)

        cy = h / 2.0

        # Ícone nítido à esquerda (padx=(22, 12) com largura 36 => centro em 22 + 18 = 40)
        icon_photo = self._ensure_icon(scale)
        icon_cx = (22.0 + 18.0) * scale
        self.create_image(icon_cx, cy, image=icon_photo, anchor="center")

        # Título à esquerda (22 + 36 + 12 = 70)
        title_x = 70.0 * scale
        title_font = ("Segoe UI", -max(1, round(15 * scale)), "bold")
        title_id = self.create_text(title_x, cy, text=self._title, font=title_font, fill="#FFFFFF", anchor="w")

        # Badge "Em breve" (estilo pill laranja ConnectPlug idêntico à sidebar)
        if self._em_breve:
            tb = self.bbox(title_id)
            title_right = tb[2] if tb else (title_x + 70.0 * scale)
            bx = title_right + 8.0 * scale

            badge_font = ("Segoe UI", -max(1, round(9 * scale)), "bold")
            pad_x = 8.0 * scale
            tmp_id = self.create_text(bx + pad_x, cy, text="Em breve", font=badge_font, fill="#FFFFFF", anchor="w")
            bb = self.bbox(tmp_id)
            tw = (bb[2] - bb[0]) if bb else 40.0 * scale
            th = (bb[3] - bb[1]) if bb else 12.0 * scale

            pill_w = tw + pad_x * 2.0
            pill_h = max(20.0 * scale, th + 10.0 * scale)
            px1 = bx
            py1 = cy - pill_h / 2.0
            px2 = bx + pill_w
            py2 = cy + pill_h / 2.0
            pts = _rounded_rect_points(px1, py1, px2, py2, 4.0 * scale)
            pill_id = self.create_polygon(pts, smooth=True, fill="#FF7043", outline="", width=0)
            self.tag_lower(pill_id, tmp_id)

        # Atalho à direita
        if self._shortcut:
            sc_font = ("Segoe UI", -max(1, round(15 * scale)), "bold")
            self.create_text(w - 22.0 * scale, cy, text=self._shortcut, font=sc_font, fill="#FFFFFF", anchor="e")

        self._draw_card_corners(w, h, scale)


# ─────────────────────────────────────────────────────────────────────────────
# Página Início (Home) Bento Grid
# ─────────────────────────────────────────────────────────────────────────────

class HomePage(ctk.CTkFrame):
    """
    Tela inicial estilo Bento Grid ConnectPlug / Caixa Bolo:
    - Coluna 1 (41.5%): Balcão (#53aff6)
    - Coluna 2 (24.8%): Cliente (#8bc34a) e Vendedor (#689f38)
    - Coluna 3 (33.7%): 5 cards (Delivery, Últimas Vendas, Pedidos Delivery, Sangria, Config)
    Tipografia Segoe UI com ClearType e ícones vetoriais fiéis.
    """

    def __init__(self, parent, navigate_callback=None, **kw):
        super().__init__(parent, fg_color="#FFFFFF", corner_radius=0, **kw)
        self._nav = navigate_callback or (lambda _: None)
        self._cards = {}
        self._cliente_nome = "CONSUMIDOR FINAL - PADRÃO"
        self._vendedor_nome = "CONTA TESTE"
        self._cliente_cards = []
        self._vendedor_cards = []
        self._build()
        try:
            from data.atalhos_db import register_listener
            register_listener(self.refresh_shortcuts)
            self.refresh_shortcuts()
        except Exception:
            pass

    def reload_layout(self):
        """Reconstrói os cards favoritos conforme as preferências em sistema_config.json."""
        for ch in self.winfo_children():
            try:
                ch.destroy()
            except Exception:
                pass
        self._cards = {}
        self._cliente_cards = []
        self._vendedor_cards = []
        self.cliente_card = None
        self.vendedor_card = None
        self._build()
        self.refresh_shortcuts()

    def _build_fav_column(self, col_idx: int, names: list[str], padx, pad_outer: int, gap: int, corner: int):
        """Constrói uma coluna de cards favoritos (1 a 3 linhas empilhadas)."""
        col_frame = ctk.CTkFrame(self, fg_color="#FFFFFF", corner_radius=0)
        col_frame.grid(
            row=0, column=col_idx, sticky="nsew",
            padx=padx,
            pady=(pad_outer, pad_outer),
        )
        col_frame.grid_columnconfigure(0, weight=1)
        count = len(names)
        for i, name in enumerate(names):
            col_frame.grid_rowconfigure(i, weight=1, uniform=f"fav_col_{col_idx}_rows")
            spec = HOME_CARD_SPECS[name]
            is_hero = (count == 1 and col_idx == 0)
            if is_hero:
                title_sz, sc_sz, ico_sz = 26, 18, spec["icon_size"]
            elif count <= 2:
                title_sz, sc_sz = 22, 15
                iw, ih = spec["icon_size"]
                ico_sz = (min(iw, 56), min(ih, 52))
            else:
                title_sz, sc_sz = 18, 13
                iw, ih = spec["icon_size"]
                ico_sz = (min(iw, 44), min(ih, 42))

            subtitle = ""
            if spec.get("is_cliente"):
                subtitle = self._cliente_nome
            elif spec.get("is_vendedor"):
                subtitle = self._vendedor_nome

            nav_id = spec["nav_id"]
            card = BigCard(
                col_frame,
                bg_color=spec["bg_color"],
                icon_file=spec["icon_file"],
                icon_size=ico_sz,
                title=spec["title"],
                title_size=title_sz,
                shortcut=spec["shortcut"],
                shortcut_size=sc_sz,
                subtitle=subtitle,
                on_click=lambda pid=nav_id: self._nav(pid),
                corner_radius=corner,
            )
            top_p = 0 if i == 0 else gap // 2
            bot_p = 0 if i == count - 1 else gap // 2
            card.grid(row=i, column=0, sticky="nsew", pady=(top_p, bot_p))
            self._cards.setdefault(spec["action_id"], []).append(card)
            if spec.get("is_cliente"):
                self.cliente_card = card
                self._cliente_cards.append(card)
            if spec.get("is_vendedor"):
                self.vendedor_card = card
                self._vendedor_cards.append(card)

    def _build(self):
        PAD_OUTER = 12  # Margem externa (topo, base, esquerda, direita)
        GAP = 8         # Espaçamento entre os cards (horizontal e vertical)
        CORNER = 6      # Cantos suavemente arredondados

        cfg = load_sistema_config()
        if cfg.get("usar_nova_tela_inicial", True):
            col1_names = [x for x in cfg.get("favoritos_col1", DEFAULT_FAVORITOS_COL1) if x in HOME_CARD_SPECS]
            col2_names = [x for x in cfg.get("favoritos_col2", DEFAULT_FAVORITOS_COL2) if x in HOME_CARD_SPECS]
        else:
            col1_names = list(DEFAULT_FAVORITOS_COL1[:1])
            col2_names = [x for x in DEFAULT_FAVORITOS_COL2 if x]

        w0 = 42 if col1_names else 0
        w1 = 25 if col2_names else 0
        w2 = 100 - w0 - w1

        # 3 colunas principais com proporções dinâmicas conforme colunas vazias/preenchidas
        self.grid_columnconfigure(0, weight=w0, uniform="home_cols" if w0 else "")
        self.grid_columnconfigure(1, weight=w1, uniform="home_cols" if w1 else "")
        self.grid_columnconfigure(2, weight=w2, uniform="home_cols")
        self.grid_rowconfigure(0, weight=1)

        if col1_names:
            self._build_fav_column(0, col1_names, (PAD_OUTER, GAP // 2), PAD_OUTER, GAP, CORNER)

        if col2_names:
            left_px = PAD_OUTER if not col1_names else GAP // 2
            self._build_fav_column(1, col2_names, (left_px, GAP // 2), PAD_OUTER, GAP, CORNER)

        # ── 3. Coluna Direita (5 Cards Verticais) ──────────────────────────────
        right = ctk.CTkFrame(self, fg_color="#FFFFFF", corner_radius=0)
        right_left_px = PAD_OUTER if (not col1_names and not col2_names) else GAP // 2
        right.grid(
            row=0, column=2, sticky="nsew",
            padx=(right_left_px, PAD_OUTER),
            pady=(PAD_OUTER, PAD_OUTER),
        )
        right.grid_columnconfigure(0, weight=1)
        for i in range(5):
            right.grid_rowconfigure(i, weight=1, uniform="right_rows")

        cards_data = [
            ("#3570ca", "icon_delivery_solid.png",  (32, 32), "DELIVERY",           "(D)", "delivery", "delivery", True),
            ("#757575", "icon_cart_solid.png",      (30, 30), "ÚLTIMAS VENDAS",      "(U)", "ultimas_vendas", "ultimas_vendas", False),
            ("#616161", "icon_delivery_solid.png",  (32, 32), "PEDIDOS DELIVERY",    "(W)", "pedidos_delivery", "pedidos_delivery", True),
            ("#b2b2b2", "icon_sangria_solid.png",   (30, 30), "SANGRIA / REFORÇO",   "(S)", "gaveta", "sangria_reforco", False),
            ("#607d8b", "icon_config_solid.png",    (30, 30), "CONFIGURAÇÕES",       "(Ç)", "config", "config", False),
        ]

        for i, (bg, icon_file, sz, title, sc, page_id, action_id, em_breve) in enumerate(cards_data):
            card = SmallCard(
                right,
                bg_color=bg,
                icon_file=icon_file,
                icon_size=sz,
                title=title,
                shortcut=sc,
                em_breve=em_breve,
                on_click=lambda pid=page_id: self._nav(pid),
                corner_radius=CORNER,
            )
            top_pad = 0 if i == 0 else GAP // 2
            bot_pad = 0 if i == 4 else GAP // 2
            card.grid(
                row=i, column=0, sticky="nsew",
                pady=(top_pad, bot_pad),
            )
            self._cards.setdefault(action_id, []).append(card)

    def refresh_shortcuts(self):
        """Atualiza dinamicamente as etiquetas de atalho em todos os cards da Home."""
        try:
            from data.atalhos_db import get_shortcut_display
            for action_id, card_list in self._cards.items():
                disp = get_shortcut_display(action_id)
                items = card_list if isinstance(card_list, list) else [card_list]
                for card in items:
                    if hasattr(card, "set_shortcut"):
                        card.set_shortcut(disp)
        except Exception:
            pass

    def set_cliente(self, nome: str):
        """Atualiza o nome do cliente exibido no card da tela inicial."""
        self._cliente_nome = (nome or "CONSUMIDOR FINAL - PADRÃO").upper()
        for card in getattr(self, "_cliente_cards", []):
            if card.winfo_exists():
                card.set_subtitle(self._cliente_nome)

    def set_vendedor(self, nome: str):
        """Atualiza o nome do vendedor exibido no card da tela inicial."""
        self._vendedor_nome = (nome or "CONTA TESTE").upper()
        for card in getattr(self, "_vendedor_cards", []):
            if card.winfo_exists():
                card.set_subtitle(self._vendedor_nome)
