"""
PDV - Ponto de Venda
Componente: Barra Lateral Animada de Alta Performance Estilo ConnectPlug (Pães Carioca)
- Topo com Logo Oficial Pães Carioca em vetor limpo e sem artefatos
- Recolhido (64px): exibe apenas o ícone do logo perfeitamente centralizado
- Expandido (265px): tipografia nítida Segoe UI com margens confortáveis
- 12 Itens de menu com atalhos e espaçamento vertical otimizado
- Submenu acordeão completo em 'Gaveta' com:
    * Sangria (ícone cifrão cortado à direita)
    * Reforço (ícone cifrão à direita)
    * Histórico (ícone relógio com seta à direita)
    * Seta para cima / para baixo com alternância ao clicar
    * Linha divisória sutil abaixo do submenu
- Animação atômica ultra fluida em Canvas nativo sem caixas brancas e sem fantasmas
"""

import os
import sys
import ctypes
from ctypes import wintypes
import tkinter as tk
import tkinter.font as tkfont
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk
from config import COLORS, APP_VERSION


class Sidebar(tk.Frame):
    """Barra lateral retrátil de alta performance desenhada em Canvas nativo."""

    COLLAPSED_W = 64
    EXPANDED_W = 285
    HEADER_H = 0

    # Itens do Menu estilo ConnectPlug
    SECTION_1 = [
        {"id": "home",             "label": "Início",            "shortcut": "(HOME)"},
        {"id": "balcao",           "label": "Balcão",            "shortcut": "(B)"},
        {"id": "delivery",         "label": "Delivery",          "shortcut": "(D)", "em_breve": True},
        {"id": "ultimas_vendas",   "label": "Últimas vendas",    "shortcut": "(U)"},
        {"id": "pedidos_delivery", "label": "Pedidos delivery",  "shortcut": "(W)", "em_breve": True},
        {"id": "gaveta",           "label": "Gaveta",            "shortcut": "(S)", "has_arrow": True},
        {"id": "fechar_caixa",     "label": "Fechar caixa",      "shortcut": "(CTRL + F12)"},
    ]

    SUB_ITEMS_GAVETA = [
        {"id": "sangria",          "label": "Sangria",   "icon_file": "sub_sangria.png"},
        {"id": "reforco",          "label": "Reforço",   "icon_file": "sub_reforco.png"},
        {"id": "historico_gaveta", "label": "Histórico", "icon_file": "sub_historico.png"},
    ]

    SECTION_2 = [
        {"id": "config",           "label": "Configurações",      "shortcut": ""},
        {"id": "suporte",          "label": "Suporte",            "shortcut": "(F1)"},
        {"id": "atalhos",          "label": "Atalhos",            "shortcut": "(F10)"},
        {"id": "area_admin",       "label": "Área administrativa","shortcut": "(F11)", "has_arrow": True},
    ]

    SUB_ITEMS_ADMIN_CORE = [
        {"id": "admin_produtos",   "label": "Cadastro de Produto"},
        {"id": "admin_categorias", "label": "Categoria de Produtos"},
        {"id": "admin_cupons",     "label": "Cadastro Cupom de\nDesconto"},
    ]

    SUB_ITEMS_ADMIN_CLIENTE = [
        {"id": "admin_clientes",        "label": "Cadastro Cliente"},
        {"id": "admin_resumo_clientes", "label": "Resumo do Cliente"},
    ]

    ADMIN_PAGE_IDS = ("admin_produtos", "admin_categorias", "admin_cupons", "admin_clientes", "admin_resumo_clientes")

    ALL_ITEMS = SECTION_1 + SECTION_2

    def __init__(self, parent, navigate_callback=None, logout_callback=None, on_width_change=None, **kwargs):
        super().__init__(
            parent,
            width=self.COLLAPSED_W,
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            **kwargs,
        )
        self.navigate_callback = navigate_callback
        self.logout_callback = logout_callback
        self._on_width_change = on_width_change
        self.active_page = "home"
        self.hover_page = None

        self._gaveta_open = False  # Inicia fechado; abre ao clicar
        self._admin_open = False   # Seletor acordeão da Área administrativa
        self._admin_cliente_open = True
        self._sub_items_y = {}
        self._admin_hits = []
        self._sub_divider_y = 0
        self._sub_tk_images = {}
        self._admin_pill_cache = {}

        self._current_w = self.COLLAPSED_W
        self._target_w = self.COLLAPSED_W
        self._animating = False
        self._collapse_timer = None
        self._is_expanded = False

        self.canvas = tk.Canvas(self, width=self.COLLAPSED_W, bg="#FFFFFF", bd=0, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self._load_images()
        self._setup_items()
        self.render()

        self.canvas.bind("<Enter>", self._on_canvas_enter)
        self.canvas.bind("<Motion>", self._on_canvas_motion)
        self.canvas.bind("<Leave>", self._on_canvas_leave)
        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, event=None):
        if not self._animating:
            self.render()

    def _load_images(self):
        """Carrega os ícones em formato PhotoImage nativo para renderização instantânea."""
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            base_dir = sys._MEIPASS
        else:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        assets_dir = os.path.join(base_dir, "assets")
        icons_dir = os.path.join(assets_dir, "icons")

        from components.sidebar_icons import ensure_sidebar_icons
        ensure_sidebar_icons(icons_dir)

        # Ícone do logo (caixa registradora) no cabeçalho
        logo_path = os.path.join(icons_dir, "logo_caixa.png")
        if os.path.exists(logo_path):
            im_logo = Image.open(logo_path).resize((34, 34), Image.Resampling.LANCZOS)
        else:
            im_logo = Image.new("RGBA", (34, 34), (255, 255, 255, 255))
        self._logo_img = ImageTk.PhotoImage(im_logo)

        # Ícones dos 12 itens do menu principal
        self._tk_images = {}
        icon_keys = [item["id"] for item in self.ALL_ITEMS]
        for k in icon_keys:
            im_def = Image.open(os.path.join(icons_dir, f"{k}_default.png")).resize((22, 22), Image.Resampling.LANCZOS)
            im_act = Image.open(os.path.join(icons_dir, f"{k}_active.png")).resize((22, 22), Image.Resampling.LANCZOS)
            im_hov = Image.open(os.path.join(icons_dir, f"{k}_hover.png")).resize((22, 22), Image.Resampling.LANCZOS)
            self._tk_images[k] = {
                "default": ImageTk.PhotoImage(im_def),
                "active":  ImageTk.PhotoImage(im_act),
                "hover":   ImageTk.PhotoImage(im_hov),
            }

        # Ícones do submenu Gaveta (Sangria, Reforço, Histórico)
        for sitem in self.SUB_ITEMS_GAVETA:
            sid = sitem["id"]
            spath = os.path.join(icons_dir, sitem["icon_file"])
            if os.path.exists(spath):
                sim = Image.open(spath).resize((16, 16), Image.Resampling.LANCZOS)
            else:
                sim = Image.new("RGBA", (16, 16), (100, 116, 139, 255))
            self._sub_tk_images[sid] = ImageTk.PhotoImage(sim)

        # Ícone azul oficial da Gaveta (Carteira Azul ConnectPlug)
        gav_blue_path = os.path.join(icons_dir, "sub_gaveta_blue.png")
        if os.path.exists(gav_blue_path):
            self._gaveta_blue_img = ImageTk.PhotoImage(Image.open(gav_blue_path).resize((22, 22), Image.Resampling.LANCZOS))
        else:
            self._gaveta_blue_img = self._tk_images["gaveta"]["hover"]

        # Ícone vetorial de Clientes (2 pessoas) + setinhas suaves com supersampling 8x
        self._admin_users_ico = {
            "normal": self._make_users_icon((20, 20), (30, 41, 59, 255)),
            "active": self._make_users_icon((20, 20), (11, 27, 51, 255)),
        }
        self._caret_icons = {
            ("up", "dark"):     self._make_caret_icon("up",   (12, 7), (30, 41, 59, 255)),
            ("down", "dark"):   self._make_caret_icon("down", (12, 7), (30, 41, 59, 255)),
            ("up", "active"):   self._make_caret_icon("up",   (12, 7), (11, 27, 51, 255)),
            ("down", "active"): self._make_caret_icon("down", (12, 7), (11, 27, 51, 255)),
            ("up", "white"):    self._make_caret_icon("up",   (12, 7), (255, 255, 255, 255)),
            ("down", "white"):  self._make_caret_icon("down", (12, 7), (255, 255, 255, 255)),
        }
        self._font_cache = {}
        try:
            self._font_families = set(tkfont.families())
        except Exception:
            self._font_families = set()

    def _sb_font(self, px_size: int, weight: str = "normal"):
        """Retorna fonte em pixels exatos (Roboto / Segoe UI Semibold) para máxima nitidez no Canvas."""
        key = (px_size, weight)
        if key in self._font_cache:
            return self._font_cache[key]
        fams = self._font_families
        if weight == "semibold":
            if "Segoe UI Variable Text Semibold" in fams:
                fn = ("Segoe UI Variable Text Semibold", -px_size)
            elif "Segoe UI Semibold" in fams:
                fn = ("Segoe UI Semibold", -px_size)
            elif "Roboto" in fams:
                fn = ("Roboto", -px_size, "bold")
            else:
                fn = ("Segoe UI", -px_size, "bold")
        else:
            fam = "Roboto" if "Roboto" in fams else "Segoe UI"
            fn = (fam, -px_size, weight) if weight != "normal" else (fam, -px_size)
        self._font_cache[key] = fn
        return fn

    def _make_caret_icon(self, direction: str = "down", size=(12, 7), color=(30, 41, 59, 255)):
        """Desenha chevron ^ / v suavizado com supersampling 8x e pontas arredondadas."""
        scale = 8
        W, H = size[0] * scale, size[1] * scale
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        lw = max(3, int(H * 0.24))
        pad_x = int(W * 0.14)
        top_y = int(H * 0.20)
        bot_y = int(H * 0.80)
        cx = W // 2
        if direction == "up":
            pts = [(pad_x, bot_y), (cx, top_y), (W - pad_x, bot_y)]
        else:
            pts = [(pad_x, top_y), (cx, bot_y), (W - pad_x, top_y)]
        d.line(pts, fill=color, width=lw, joint="curve")
        r = lw // 2
        for px, py in pts:
            d.ellipse([px - r, py - r, px + r, py + r], fill=color)
        return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS))

    def _make_users_icon(self, size=(20, 20), color=(30, 41, 59, 255)):
        """Desenha ícone vetorial limpo de dois usuários (estilo Lucide) com supersampling 8x."""
        import math
        scale = 8
        W, H = size[0] * scale, size[1] * scale
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        lw = max(2, int(round(W * 0.08)))
        cap_r = lw // 2

        def _stroke_path(pts):
            d.line(pts, fill=color, width=lw, joint="curve")
            for px, py in (pts[0], pts[-1]):
                d.ellipse([px - cap_r, py - cap_r, px + cap_r, py + cap_r], fill=color)

        def _arc_pts(cx, cy, rx, ry, deg_start, deg_end, steps=28):
            pts = []
            for i in range(steps + 1):
                a = math.radians(deg_start + (deg_end - deg_start) * i / steps)
                pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
            return pts

        # 1. Usuário principal (esquerda): cabeça + ombros arredondados completos
        r1 = W * 0.165
        cx1, cy1 = W * 0.375, H * 0.32
        d.ellipse([cx1 - r1, cy1 - r1, cx1 + r1, cy1 + r1], outline=color, width=lw)

        y_bot = H * 0.84
        busto1 = (
            [(W * 0.11, y_bot)]
            + _arc_pts(W * 0.25, H * 0.74, W * 0.14, H * 0.14, 180, 270, 16)
            + [(W * 0.50, H * 0.60)]
            + _arc_pts(W * 0.50, H * 0.74, W * 0.14, H * 0.14, 270, 360, 16)
            + [(W * 0.64, y_bot)]
        )
        _stroke_path(busto1)

        # 2. Segundo usuário (direita, atrás): arco da cabeça + ombro direito alinhado na base
        r2 = W * 0.145
        cx2, cy2 = W * 0.635, H * 0.325
        head2 = _arc_pts(cx2, cy2, r2, r2, -62, 62, 22)
        _stroke_path(head2)

        busto2 = (
            [(W * 0.72, H * 0.61)]
            + _arc_pts(W * 0.75, H * 0.74, W * 0.14, H * 0.13, 270, 360, 16)
            + [(W * 0.89, y_bot)]
        )
        _stroke_path(busto2)

        return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS))

    def _get_admin_pill(self, w: int, h: int, radius: int, hex_col: str):
        key = (w, h, radius, hex_col)
        if key not in self._admin_pill_cache:
            scale = 8
            W, H = max(4, w) * scale, max(4, h) * scale
            hx = hex_col.lstrip("#")
            rgba = (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), 255)
            im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(im).rounded_rectangle([0, 0, W - 1, H - 1], radius=radius * scale, fill=rgba)
            self._admin_pill_cache[key] = ImageTk.PhotoImage(im.resize((w, h), Image.Resampling.LANCZOS))
        return self._admin_pill_cache[key]

    def _setup_items(self):
        """Mapeia as posições Y fixas de cada item da navegação e do submenu Gaveta."""
        self._items_y = {}
        self._sub_items_y = {}
        y = 0
        item_h = 36
        sub_h = 34
        gap = 2

        # Seção 1 (Operação)
        for item in self.SECTION_1:
            pid = item["id"]
            self._items_y[pid] = (y, y + item_h)
            y += item_h + gap

            # Submenu Gaveta (visível quando aberto e barra expandida)
            if pid == "gaveta" and self._gaveta_open and self._current_w >= 90:
                for sub in self.SUB_ITEMS_GAVETA:
                    sid = sub["id"]
                    self._sub_items_y[sid] = (y, y + sub_h)
                    y += sub_h + gap
                self._sub_divider_y = y + 2
                y += 6

        # Divisor horizontal
        self._separator_y = y + 4
        y += 10

        # Seção 2 (Gestão / Sistema)
        self._admin_hits = []
        for item in self.SECTION_2:
            pid = item["id"]
            self._items_y[pid] = (y, y + item_h)
            y += item_h + gap

            # Submenu acordeão Área Administrativa (visível quando aberto e barra expandida)
            if pid == "area_admin" and self._admin_open and self._current_w >= 90:
                y += 4
                guide1_y1 = y + 2
                guide1_y2 = y
                for sub in self.SUB_ITEMS_ADMIN_CORE:
                    sh = 42 if "\n" in sub["label"] else 32
                    self._admin_hits.append((44, y, self._current_w - 10, y + sh, "item", sub["id"], sub["label"]))
                    guide1_y2 = y + sh - 2
                    y += sh + 3
                self._admin_guide_1 = (guide1_y1, guide1_y2)

                y += 3
                cli_h = 36
                self._admin_hits.append((12, y, self._current_w - 10, y + cli_h, "group", "admin_cliente_grp", "Cliente"))
                y += cli_h + 3

                if self._admin_cliente_open:
                    guide2_y1 = y + 2
                    guide2_y2 = y
                    for sub in self.SUB_ITEMS_ADMIN_CLIENTE:
                        sh = 32
                        self._admin_hits.append((44, y, self._current_w - 10, y + sh, "item", sub["id"], sub["label"]))
                        guide2_y2 = y + sh - 2
                        y += sh + 3
                    self._admin_guide_2 = (guide2_y1, guide2_y2)
                else:
                    self._admin_guide_2 = None

    def render(self):
        """Redesenha o canvas de forma instantânea em < 1ms, com zero piscadas e sincronização perfeita."""
        c = self.canvas
        c.delete("all")
        w = self._current_w
        h = self.winfo_height() if self.winfo_height() > 10 else 800

        # 1. Fundo branco do corpo
        c.create_rectangle(0, 0, w, h, fill="#FFFFFF", outline="")

        # 2. Cabeçalho escuro do Logo (Pães Carioca) - omitido se HEADER_H == 0
        if self.HEADER_H > 0:
            header_bg = COLORS.get("total_bg", "#0B1B33")
            c.create_rectangle(0, 0, w, self.HEADER_H, fill=header_bg, outline="")
            c.create_line(0, self.HEADER_H - 1, w, self.HEADER_H - 1, fill="#162B4E", width=1)

            # Ícone da caixa registradora centralizado no cabeçalho
            c.create_image(
                32,
                self.HEADER_H // 2,
                image=self._logo_img,
                anchor="center",
            )

            # Tipografia Pães Carioca ao expandir
            if w >= 90:
                c.create_text(
                    54,
                    self.HEADER_H // 2 - 9,
                    text="Pães Carioca",
                    font=("Segoe UI", 13, "bold"),
                    fill="#FFFFFF",
                    anchor="w",
                )
                c.create_text(
                    54,
                    self.HEADER_H // 2 + 10,
                    text="PANIFICADORA & PDV",
                    font=("Segoe UI", 8),
                    fill="#94A3B8",
                    anchor="w",
                )

        # 3. Itens da Navegação
        active_bg = COLORS.get("sidebar_active", "#0B1B33")
        hover_bg = COLORS.get("sidebar_hover", "#F1F5F9")
        text_inactive = "#1E293B"

        for item in self.ALL_ITEMS:
            pid = item["id"]
            if pid not in self._items_y:
                continue
            y1, y2 = self._items_y[pid]
            cy = (y1 + y2) // 2
            is_active = (pid == self.active_page) or (
                pid == "area_admin"
                and self.active_page in self.ADMIN_PAGE_IDS
                and (w < 90 or not self._admin_open)
            )
            is_hover = (pid == self.hover_page and not is_active)

            # Destaque do botão
            if is_active:
                c.create_rectangle(0, y1, w, y2, fill=active_bg, outline="")
                img = self._tk_images[pid]["active"]
                label_col = "#FFFFFF"
                sc_col = "#CBD5E1"
            elif pid == "gaveta":
                if self._gaveta_open and w >= 90:
                    c.create_rectangle(0, y1, w, y2, fill="#F5F5F5", outline="")
                    img = self._gaveta_blue_img
                    label_col = "#1E293B"
                    sc_col = "#64748B"
                elif is_hover:
                    c.create_rectangle(0, y1, w, y2, fill=hover_bg, outline="")
                    img = self._gaveta_blue_img
                    label_col = active_bg
                    sc_col = "#64748B"
                else:
                    img = self._tk_images[pid]["default"]
                    label_col = text_inactive
                    sc_col = "#94A3B8"
            elif pid == "area_admin":
                has_admin_child = self.active_page in self.ADMIN_PAGE_IDS
                if self._admin_open and w >= 90:
                    bg_adm = "#EAEFF8" if has_admin_child else "#F5F5F5"
                    c.create_rectangle(0, y1, w, y2, fill=bg_adm, outline="")
                    img = self._tk_images[pid]["hover"]
                    label_col = active_bg if has_admin_child else "#1E293B"
                    sc_col = "#64748B"
                elif is_hover:
                    c.create_rectangle(0, y1, w, y2, fill=hover_bg, outline="")
                    img = self._tk_images[pid]["hover"]
                    label_col = active_bg
                    sc_col = "#64748B"
                else:
                    img = self._tk_images[pid]["default"]
                    label_col = text_inactive
                    sc_col = "#94A3B8"
            elif is_hover:
                c.create_rectangle(0, y1, w, y2, fill=hover_bg, outline="")
                img = self._tk_images[pid]["hover"]
                label_col = active_bg
                sc_col = "#64748B"
            else:
                img = self._tk_images[pid]["default"]
                label_col = text_inactive
                sc_col = "#94A3B8"

            # Ícone perfeitamente centralizado no botão recolhido (x=32)
            c.create_image(32, cy, image=img)

            # Rótulo e Atalho quando a barra está expandida
            if w >= 90:
                if is_active:
                    lbl_font = self._sb_font(15, "bold")
                elif is_hover:
                    lbl_font = self._sb_font(15, "semibold")
                else:
                    lbl_font = self._sb_font(15, "normal")
                lbl_id = c.create_text(
                    54,
                    cy,
                    text=item["label"],
                    anchor="w",
                    font=lbl_font,
                    fill=label_col,
                )
                bbox = c.bbox(lbl_id)
                sc_bbox = None
                # Atalho entre parênteses ao lado do texto
                if item["shortcut"] and bbox:
                    sc_x = bbox[2] + 6
                    max_sc_right = (w - 32) if item.get("has_arrow") else (w - 10)
                    sc_id = c.create_text(
                        sc_x,
                        cy,
                        text=item["shortcut"],
                        anchor="w",
                        font=self._sb_font(12),
                        fill=sc_col if not is_active else "#CBD5E1",
                    )
                    sc_bbox = c.bbox(sc_id)
                    if sc_bbox and sc_bbox[2] > max_sc_right:
                        c.coords(sc_id, max(bbox[2] + 3, max_sc_right - (sc_bbox[2] - sc_bbox[0])), cy)
                        sc_bbox = c.bbox(sc_id)

                # Badge "Em breve" para itens marcados com em_breve=True
                if item.get("em_breve") and bbox:
                    right_edge = sc_bbox[2] if sc_bbox else bbox[2]
                    badge_x = right_edge + 8
                    badge_text = "Em breve"
                    badge_font = ("Segoe UI", 7)
                    # Posição do texto do badge
                    badge_text_id = c.create_text(
                        badge_x,
                        cy,
                        text=badge_text,
                        anchor="w",
                        font=badge_font,
                        fill="#FFFFFF",
                    )
                    bb = c.bbox(badge_text_id)
                    if bb:
                        pad_x, pad_y = 4, 2
                        c.create_rectangle(
                            bb[0] - pad_x, bb[1] - pad_y,
                            bb[2] + pad_x, bb[3] + pad_y,
                            fill="#FF7043", outline="", tags=("badge_delivery",)
                        )
                        # Redesenha o texto sobre o fundo
                        c.delete(badge_text_id)
                        c.create_text(
                            badge_x,
                            cy,
                            text=badge_text,
                            anchor="w",
                            font=badge_font,
                            fill="#FFFFFF",
                        )

                # Seta nos itens acordeão (Gaveta e Área administrativa)
                if item.get("has_arrow") and w > 225:
                    arr_x = w - 22
                    is_open_arr = self._gaveta_open if pid == "gaveta" else self._admin_open
                    c_dir = "up" if is_open_arr else "down"
                    c_var = "white" if is_active else ("active" if is_hover else "dark")
                    c.create_image(arr_x, cy, image=self._caret_icons[(c_dir, c_var)], anchor="center")

        # 3.5 Renderização dos Subitens de Gaveta quando expandido
        if self._gaveta_open and w >= 90:
            for sub in self.SUB_ITEMS_GAVETA:
                sid = sub["id"]
                if sid in self._sub_items_y:
                    sy1, sy2 = self._sub_items_y[sid]
                    scy = (sy1 + sy2) // 2
                    is_sub_active = (sid == self.active_page)
                    is_sub_hover = (sid == self.hover_page and not is_sub_active)

                    if is_sub_active:
                        c.create_rectangle(0, sy1, w, sy2, fill="#E2E8F0", outline="")
                        sub_text_col = "#0B1B33"
                        font_w = "bold"
                    elif is_sub_hover:
                        c.create_rectangle(0, sy1, w, sy2, fill="#F8FAFC", outline="")
                        sub_text_col = "#0B1B33"
                        font_w = "normal"
                    else:
                        sub_text_col = "#1E293B"
                        font_w = "normal"

                    # Rótulo à esquerda alinhado em x=54
                    c.create_text(
                        54,
                        scy,
                        text=sub["label"],
                        anchor="w",
                        font=self._sb_font(14, font_w),
                        fill=sub_text_col,
                    )

                    # Ícone à direita alinhado em x = w - 28
                    if sid in self._sub_tk_images:
                        c.create_image(w - 28, scy, image=self._sub_tk_images[sid], anchor="center")

            # Linha divisória sutil abaixo do último subitem
            if self._sub_divider_y:
                c.create_line(12, self._sub_divider_y, w - 12, self._sub_divider_y, fill="#E2E8F0", width=1)

        # 3.6 Renderização do Seletor Acordeão de Área Administrativa (estilo referência com cores do sistema)
        if self._admin_open and w >= 90 and self._admin_hits:
            if getattr(self, "_admin_guide_1", None):
                gy1, gy2 = self._admin_guide_1
                c.create_line(32, gy1, 32, gy2, fill="#CBD5E1", width=1)
            if self._admin_cliente_open and getattr(self, "_admin_guide_2", None):
                gy1, gy2 = self._admin_guide_2
                c.create_line(32, gy1, 32, gy2, fill="#CBD5E1", width=1)

            for x1, y1, x2, y2, kind, hid, label in self._admin_hits:
                pw = max(10, x2 - x1)
                ph = max(10, y2 - y1)
                cy = (y1 + y2) // 2

                if kind == "group":
                    cli_active = (self.active_page in ("admin_clientes", "admin_resumo_clientes"))
                    is_hov = (self.hover_page == hid)
                    if cli_active:
                        c.create_image(x1, y1, image=self._get_admin_pill(pw, ph, 8, "#EAEFF8"), anchor="nw")
                        grp_fg = active_bg
                        ico = self._admin_users_ico["active"]
                    elif is_hov:
                        c.create_image(x1, y1, image=self._get_admin_pill(pw, ph, 8, hover_bg), anchor="nw")
                        grp_fg = active_bg
                        ico = self._admin_users_ico["active"]
                    else:
                        grp_fg = text_inactive
                        ico = self._admin_users_ico["normal"]

                    c.create_image(32, cy, image=ico, anchor="center")
                    c.create_text(
                        54, cy, text=label, anchor="w",
                        font=self._sb_font(15, "semibold" if (cli_active or is_hov) else "normal"),
                        fill=grp_fg,
                    )
                    arr_x = w - 22
                    c_dir = "up" if self._admin_cliente_open else "down"
                    c_var = "active" if (cli_active or is_hov) else "dark"
                    c.create_image(arr_x, cy, image=self._caret_icons[(c_dir, c_var)], anchor="center")
                else:
                    is_sel = (self.active_page == hid)
                    is_hov = (self.hover_page == hid and not is_sel)
                    if is_sel:
                        c.create_image(x1, y1, image=self._get_admin_pill(pw, ph, 8, active_bg), anchor="nw")
                        txt_col = "#FFFFFF"
                        txt_font = self._sb_font(14, "bold")
                    elif is_hov:
                        c.create_image(x1, y1, image=self._get_admin_pill(pw, ph, 8, hover_bg), anchor="nw")
                        txt_col = active_bg
                        txt_font = self._sb_font(14, "semibold")
                    else:
                        txt_col = "#1E293B"
                        txt_font = self._sb_font(14, "normal")

                    c.create_text(
                        54, cy, text=label, anchor="w", justify="left",
                        font=txt_font, fill=txt_col,
                    )

        # 4. Linha divisória horizontal entre Seção 1 e Seção 2
        div_y = self._separator_y
        c.create_line(12, div_y, w - 12, div_y, fill="#E2E8F0", width=1)

        # 5. Borda direita vertical de 1px desenhada sobre o limite da barra
        border_col = COLORS.get("sidebar_border", "#E2E8F0")
        c.create_line(w - 1, 0, w - 1, h, fill=border_col, width=1)

        # 6. Versão da aplicação no rodapé do menu lateral
        ver_text = f"v{APP_VERSION}"
        if w >= 90:
            c.create_text(
                20,
                h - 18,
                text=ver_text,
                anchor="w",
                font=("Segoe UI", 10, "bold"),
                fill="#94A3B8",
            )
        else:
            c.create_text(
                w // 2,
                h - 18,
                text=ver_text,
                anchor="center",
                font=("Segoe UI", 9, "bold"),
                fill="#94A3B8",
            )

    def toggle_gaveta(self, open_only: bool = False):
        """Alterna a abertura do submenu Gaveta (ou força abertura se open_only=True)."""
        if open_only:
            self._gaveta_open = True
        else:
            self._gaveta_open = not self._gaveta_open

        if self._gaveta_open and (self.winfo_height() or 800) < 770:
            self._admin_open = False

        if self._gaveta_open and not self._is_expanded:
            self._is_expanded = True
            self._animate_to(self.EXPANDED_W)

        self._setup_items()
        self.render()

    def toggle_admin(self, open_only: bool = False):
        """Alterna a abertura do seletor acordeão de Área Administrativa no menu lateral."""
        if open_only:
            self._admin_open = True
        else:
            self._admin_open = not self._admin_open

        if self._admin_open and (self.winfo_height() or 800) < 770:
            self._gaveta_open = False

        if self._admin_open and not self._is_expanded:
            self._is_expanded = True
            self._animate_to(self.EXPANDED_W)

        self._setup_items()
        self.render()

    def set_active(self, page_id: str):
        """Define a página ativa e atualiza a renderização instantaneamente."""
        if page_id in ("sangria", "reforco", "historico_gaveta"):
            if not self._gaveta_open:
                self._gaveta_open = True
                self._setup_items()
            self.active_page = page_id
        elif page_id == "gaveta":
            if not self._gaveta_open:
                self._gaveta_open = True
                self._setup_items()
        elif page_id in self.ADMIN_PAGE_IDS:
            if not self._admin_open:
                self._admin_open = True
            if page_id in ("admin_clientes", "admin_resumo_clientes"):
                self._admin_cliente_open = True
            self._setup_items()
            self.active_page = page_id
        elif page_id == "area_admin":
            if not self._admin_open:
                self._admin_open = True
                self._setup_items()
        else:
            self.active_page = page_id
        self.render()

    def _on_canvas_enter(self, event=None):
        if self._collapse_timer:
            self.after_cancel(self._collapse_timer)
            self._collapse_timer = None
        if not self._is_expanded:
            self._is_expanded = True
            self._setup_items()
            self._animate_to(self.EXPANDED_W)

    def _on_canvas_motion(self, event):
        x, y = event.x, event.y
        # Se estiver na borda esquerda de resize da janela (<= 10px), não altera cursor
        if x <= 10:
            return

        new_hover = None

        # Verifica itens principais
        for pid, (y1, y2) in self._items_y.items():
            if y1 <= y <= y2 and 0 <= x <= self._current_w:
                new_hover = pid
                break

        # Verifica subitens de gaveta
        if new_hover is None and self._gaveta_open and self._current_w >= 90:
            for sid, (y1, y2) in self._sub_items_y.items():
                if y1 <= y <= y2 and 0 <= x <= self._current_w:
                    new_hover = sid
                    break

        # Verifica subitens de Área Administrativa
        if new_hover is None and self._admin_open and self._current_w >= 90:
            for x1, y1, x2, y2, _kind, hid, _lbl in self._admin_hits:
                if x1 <= x <= x2 and y1 <= y <= y2:
                    new_hover = hid
                    break

        if new_hover != self.hover_page:
            self.hover_page = new_hover
            self.canvas.configure(cursor="hand2" if new_hover else "")
            if not self._animating:
                self.render()

        # Garante expansão imediata
        if not self._is_expanded:
            if self._collapse_timer:
                self.after_cancel(self._collapse_timer)
                self._collapse_timer = None
            self._is_expanded = True
            self._setup_items()
            self._animate_to(self.EXPANDED_W)

    def _on_canvas_leave(self, event=None):
        if self.hover_page is not None:
            self.hover_page = None
            self.canvas.configure(cursor="")
            self.render()

        if self._is_expanded and not self._collapse_timer:
            self._collapse_timer = self.after(40, self._trigger_collapse)

    def _on_canvas_click(self, event):
        x, y = event.x, event.y
        # Se for na borda esquerda de resize (<= 10px), deixa para o resize da janela
        if x <= 10:
            return

        # 1. Clique nos subitens de Gaveta
        if self._gaveta_open and self._current_w >= 90:
            for sid, (y1, y2) in self._sub_items_y.items():
                if y1 <= y <= y2 and 0 <= x <= self._current_w:
                    self.active_page = sid
                    self.render()
                    if self.navigate_callback:
                        self.navigate_callback(sid)
                    return

        # 1.5 Clique nos subitens / subgrupo de Área Administrativa
        if self._admin_open and self._current_w >= 90:
            for x1, y1, x2, y2, kind, hid, _lbl in self._admin_hits:
                if x1 <= x <= x2 and y1 <= y <= y2:
                    if kind == "group" and hid == "admin_cliente_grp":
                        self._admin_cliente_open = not self._admin_cliente_open
                        self._setup_items()
                        self.render()
                        return
                    self.active_page = hid
                    self.render()
                    if self.navigate_callback:
                        self.navigate_callback(hid)
                    return

        # 2. Clique nos itens de navegação principais
        for pid, (y1, y2) in self._items_y.items():
            if y1 <= y <= y2 and 0 <= x <= self._current_w:
                if pid == "fechar_caixa":
                    self.active_page = pid
                    self.render()
                    if self.navigate_callback:
                        self.navigate_callback(pid)
                    return

                if pid == "gaveta":
                    # Alterna o submenu gaveta sem navegar para página
                    self.toggle_gaveta()
                    return

                if pid == "area_admin":
                    # Alterna o seletor acordeão de Área Administrativa sem navegar diretamente
                    self.toggle_admin()
                    return

                # Se for item 'em_breve', não altera active_page, apenas notifica
                for it in self.ALL_ITEMS:
                    if it["id"] == pid and it.get("em_breve"):
                        if self.navigate_callback:
                            self.navigate_callback(pid)
                        return

                self.active_page = pid
                self.render()
                if self.navigate_callback:
                    self.navigate_callback(pid)
                return

    def _trigger_collapse(self):
        self._collapse_timer = None
        self._is_expanded = False
        self._animate_to(self.COLLAPSED_W)

    def _animate_to(self, target_w: int):
        self._target_w = target_w
        self._setup_items()
        if not self._animating:
            self._animating = True
            try:
                self.lift()
            except Exception:
                pass
            self._step_anim()

    def _step_anim(self):
        if self._current_w == self._target_w:
            self._animating = False
            self._setup_items()
            self.render()
            return

        old_w = self._current_w
        diff = self._target_w - self._current_w
        abs_diff = abs(diff)

        if abs_diff <= 28:
            new_w = self._target_w
        else:
            step = int(diff * 0.72)
            if diff > 0:
                step = min(145, max(30, step))
                new_w = min(self._target_w, self._current_w + step)
            else:
                step = max(-145, min(-30, step))
                new_w = max(self._target_w, self._current_w + step)

        self._current_w = new_w
        self.configure(width=new_w)
        self.canvas.configure(width=new_w)
        self.render()
        # Notifica callback externo com progresso da animação
        if self._on_width_change:
            try:
                self._on_width_change(new_w, self._target_w)
            except Exception:
                pass

        if new_w < old_w and sys.platform == "win32":
            try:
                class RECT(ctypes.Structure):
                    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]
                r = RECT(new_w - 2, 0, old_w + 6, self.winfo_height())
                parent_hwnd = self.master.winfo_id()
                ctypes.windll.user32.InvalidateRect(parent_hwnd, ctypes.byref(r), True)
                ctypes.windll.user32.UpdateWindow(parent_hwnd)
            except Exception:
                pass

        if self._current_w != self._target_w:
            self.after(8, self._step_anim)
        else:
            self._animating = False
            self._setup_items()
            self.render()
