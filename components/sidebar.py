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
import time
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
        {"id": "notificacoes",     "label": "Notificações",       "shortcut": ""},
        {"id": "config",           "label": "Configurações",      "shortcut": ""},
        {"id": "suporte",          "label": "Suporte",            "shortcut": "(F1)"},
        {"id": "atalhos",          "label": "Atalhos",            "shortcut": "(F10)"},
        {"id": "area_admin",       "label": "Área administrativa","shortcut": "(F11)", "has_arrow": True},
    ]

    SUB_ITEMS_ADMIN_CORE = [
        {"id": "admin_produtos",   "label": "Cadastro de Produto"},
        {"id": "admin_cupons",     "label": "Cupons"},
        {"id": "admin_compras",    "label": "Compras"},
    ]

    SUB_ITEMS_ADMIN_CLIENTE = [
        {"id": "admin_clientes",           "label": "Cadastro Cliente"},
        {"id": "admin_resumo_clientes",    "label": "Resumo do Cliente"},
        {"id": "admin_extrato_pagamentos", "label": "Extrato de Pagamentos"},
    ]

    SUB_ITEMS_ADMIN_GESTAO = [
        {"id": "admin_relatorios", "label": "Relatórios"},
        {"id": "admin_financas",   "label": "Finanças"},
        {"id": "admin_carteira",   "label": "Carteira"},
        {"id": "admin_contador",   "label": "Contador"},
    ]

    SUB_ITEMS_ADMIN_ADMINISTRACAO = [
        {"id": "admin_usuarios",        "label": "Usuário"},
        {"id": "admin_pdvs",            "label": "PDV"},
        {"id": "admin_historico_login", "label": "Histórico de Login"},
    ]

    ADMIN_PAGE_IDS = (
        "admin_produtos", "admin_cupons", "admin_compras",
        "admin_clientes", "admin_resumo_clientes", "admin_extrato_pagamentos",
        "admin_relatorios", "admin_financas", "admin_carteira", "admin_contador",
        "admin_usuarios", "admin_pdvs", "admin_historico_login",
    )

    ALL_ITEMS = SECTION_1 + SECTION_2

    def __init__(self, parent, navigate_callback=None, logout_callback=None, on_width_change=None, **kwargs):
        super().__init__(
            parent,
            width=self.COLLAPSED_W,
            bg="#F7F5F0",
            bd=0,
            highlightthickness=0,
            **kwargs,
        )
        self.navigate_callback = navigate_callback
        self.logout_callback = logout_callback
        self._on_width_change = on_width_change
        self.active_page = "home"
        self.hover_page = None
        self._hover_dy = 0
        self._hover_anim_job = None

        self._gaveta_open = False  # Inicia fechado; abre ao clicar
        self._admin_open = False   # Seletor acordeão da Área administrativa
        self._admin_cliente_open = True
        self._admin_gestao_open = False
        self._admin_administracao_open = False
        self._sub_items_y = {}
        self._admin_hits = []
        self._sub_divider_y = 0
        self._sub_tk_images = {}
        self._admin_pill_cache = {}

        self._current_w = self.COLLAPSED_W
        self._target_w = self.COLLAPSED_W
        self._animating = False
        self._anim_start_t = 0.0
        self._anim_start_w = self.COLLAPSED_W
        self._collapse_timer = None
        self._is_expanded = False
        self._scroll_y = 0.0
        self._content_h = 0
        self._sb_dragging = False
        self._sb_drag_offset = 0.0
        self._sb_thumb_rect = None
        self._sb_hover = False
        self._lbl_w_cache: dict[tuple[str, tuple], int] = {}
        self._right_border_id = None
        self._render_full_mode = False
        self._notif_count = 0

        self.canvas = tk.Canvas(self, width=self.EXPANDED_W, bg="#F7F5F0", bd=0, highlightthickness=0)
        self.canvas.place(x=0, y=0, width=self.EXPANDED_W, relheight=1.0)

        self._load_images()
        self._setup_items()
        self.render()

        self.canvas.bind("<Enter>", self._on_canvas_enter)
        self.canvas.bind("<Motion>", self._on_canvas_motion)
        self.canvas.bind("<Leave>", self._on_canvas_leave)
        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.canvas.bind("<B1-Motion>", self._on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_canvas_release)
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.bind("<MouseWheel>", self._on_mousewheel)
        self._global_mw_id = self.winfo_toplevel().bind_all("<MouseWheel>", self._on_global_mousewheel, add="+")
        self.bind("<Destroy>", self._on_destroy)
        self.bind("<Configure>", self._on_resize)

    def _on_destroy(self, event=None):
        if event is None or event.widget is self:
            bid = getattr(self, "_global_mw_id", None)
            if bid is not None:
                try:
                    self.winfo_toplevel().unbind_all("<MouseWheel>")
                except Exception:
                    pass
                self._global_mw_id = None

    def _on_global_mousewheel(self, event):
        """Permite rolar o menu lateral com touchpad/scroll mesmo quando o foco está em outra página."""
        try:
            if not self.winfo_exists() or not self.winfo_viewable() or self._current_w < 90:
                return
            if self._max_scroll() <= 0.0:
                return
            rx = self.winfo_rootx()
            ry = self.winfo_rooty()
            rw = self.winfo_width()
            rh = self.winfo_height()
            ex = getattr(event, "x_root", -1)
            ey = getattr(event, "y_root", -1)
            if rx <= ex <= rx + rw and ry <= ey <= ry + rh:
                # Ignora se a janela sob o mouse for um modal/toplevel acima da raiz
                top_at = self.winfo_containing(ex, ey)
                if top_at is not None and top_at.winfo_toplevel() is not self.winfo_toplevel():
                    return
                ev_local = type("_Ev", (), {"delta": getattr(event, "delta", 0), "x": ex - rx, "y": ey - ry})()
                return self._on_mousewheel(ev_local)
        except Exception:
            pass

    def _on_resize(self, event=None):
        if self._animating:
            return
        if event is not None and getattr(event, "height", 0) == getattr(self, "_last_rendered_h", -1):
            return
        self._clamp_scroll()
        self.render()

    def _max_scroll(self) -> float:
        h = self.winfo_height() if self.winfo_height() > 10 else 800
        return float(max(0, int(getattr(self, "_content_h", 0)) - h))

    def _clamp_scroll(self):
        if not (self._current_w >= 90 or getattr(self, "_render_full_mode", False)):
            self._scroll_y = 0.0
            return
        mx = self._max_scroll()
        if self._scroll_y < 0.0:
            self._scroll_y = 0.0
        elif self._scroll_y > mx:
            self._scroll_y = mx

    def _on_mousewheel(self, event):
        if self._current_w < 90:
            return
        mx = self._max_scroll()
        if mx <= 0.0:
            return
        delta = getattr(event, "delta", 0) or 0
        if delta == 0:
            return
        steps = -1 * (delta / 120.0)
        self._scroll_y = max(0.0, min(mx, self._scroll_y + steps * 38.0))
        self.render()
        if hasattr(event, "x") and hasattr(event, "y"):
            try:
                self._on_canvas_motion(event)
            except Exception:
                pass
        return "break"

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

        emblem_path = os.path.join(assets_dir, "carioca_emblem.png")
        if os.path.exists(emblem_path):
            im_emb = Image.open(emblem_path).convert("RGBA").resize((24, 24), Image.Resampling.LANCZOS)
            self._carioca_o_img = ImageTk.PhotoImage(im_emb)
        else:
            self._carioca_o_img = None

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

        # Ícones do submenu Gaveta (Sangria, Reforço, Histórico) — normal e branco (para pill ativa)
        self._sub_tk_images_white = {}
        for sitem in self.SUB_ITEMS_GAVETA:
            sid = sitem["id"]
            spath = os.path.join(icons_dir, sitem["icon_file"])
            if os.path.exists(spath):
                sim = Image.open(spath).convert("RGBA").resize((16, 16), Image.Resampling.LANCZOS)
            else:
                sim = Image.new("RGBA", (16, 16), (100, 116, 139, 255))
            self._sub_tk_images[sid] = ImageTk.PhotoImage(sim)
            alpha = sim.split()[3]
            white_im = Image.new("RGBA", (16, 16), (255, 255, 255, 255))
            white_im.putalpha(alpha)
            self._sub_tk_images_white[sid] = ImageTk.PhotoImage(white_im)

        # Ícone azul oficial da Gaveta (Carteira Azul ConnectPlug)
        gav_blue_path = os.path.join(icons_dir, "sub_gaveta_blue.png")
        if os.path.exists(gav_blue_path):
            self._gaveta_blue_img = ImageTk.PhotoImage(Image.open(gav_blue_path).resize((22, 22), Image.Resampling.LANCZOS))
        else:
            self._gaveta_blue_img = self._tk_images["gaveta"]["hover"]

        # Ícone vetorial de Clientes (2 pessoas) + ícone de Gestão + setinhas suaves com supersampling 8x
        self._admin_users_ico = {
            "normal": self._make_users_icon((20, 20), (30, 41, 59, 255)),
            "active": self._make_users_icon((20, 20), (11, 27, 51, 255)),
        }
        self._admin_gestao_ico = {
            "normal": self._make_gestao_icon((20, 20), (30, 41, 59, 255)),
            "active": self._make_gestao_icon((20, 20), (11, 27, 51, 255)),
        }
        self._admin_adm_ico = {
            "normal": self._make_administracao_icon((20, 20), (30, 41, 59, 255)),
            "active": self._make_administracao_icon((20, 20), (11, 27, 51, 255)),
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

    def _make_gestao_icon(self, size=(20, 20), color=(30, 41, 59, 255)):
        """Desenha ícone vetorial de Gestão (gráfico de barras em moldura limpa) com supersampling 8x."""
        scale = 8
        W, H = size[0] * scale, size[1] * scale
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        lw = max(2, int(round(W * 0.08)))
        pad = W * 0.14
        # Base / moldura sutil de relatório
        d.rounded_rectangle([pad, pad, W - pad, H - pad], radius=int(W * 0.16), outline=color, width=lw)
        # 3 barras verticais crescentes
        cap = lw // 2
        bars = [
            (W * 0.34, H * 0.68, H * 0.50),
            (W * 0.50, H * 0.68, H * 0.34),
            (W * 0.66, H * 0.68, H * 0.42),
        ]
        for bx, by0, by1 in bars:
            d.line([(bx, by0), (bx, by1)], fill=color, width=lw)
            for py in (by0, by1):
                d.ellipse([bx - cap, py - cap, bx + cap, py + cap], fill=color)
        return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS))

    def _make_administracao_icon(self, size=(20, 20), color=(30, 41, 59, 255)):
        """Desenha ícone vetorial de Administração (escudo de segurança limpo) com supersampling 8x."""
        scale = 8
        W, H = size[0] * scale, size[1] * scale
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        lw = max(2, int(round(W * 0.08)))
        cap = lw // 2
        pts = [
            (W * 0.50, H * 0.14),
            (W * 0.80, H * 0.25),
            (W * 0.78, H * 0.54),
            (W * 0.68, H * 0.74),
            (W * 0.50, H * 0.86),
            (W * 0.32, H * 0.74),
            (W * 0.22, H * 0.54),
            (W * 0.20, H * 0.25),
            (W * 0.50, H * 0.14),
        ]
        d.line(pts, fill=color, width=lw, joint="curve")
        # Pequeno usuário / cadeado estilizado no centro (círculo + base curva)
        r_c = W * 0.095
        d.ellipse([W * 0.50 - r_c, H * 0.34 - r_c, W * 0.50 + r_c, H * 0.34 + r_c], outline=color, width=max(2, int(lw * 0.9)))
        arc_pts = [(W * 0.36, H * 0.62), (W * 0.42, H * 0.52), (W * 0.58, H * 0.52), (W * 0.64, H * 0.62)]
        d.line(arc_pts, fill=color, width=max(2, int(lw * 0.9)), joint="curve")
        for px, py in (arc_pts[0], arc_pts[-1]):
            d.ellipse([px - cap, py - cap, px + cap, py + cap], fill=color)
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
        is_exp_layout = bool(self._current_w >= 90 or getattr(self, "_render_full_mode", False))
        draw_w = self.EXPANDED_W if is_exp_layout else self.COLLAPSED_W

        # Seção 1 (Operação)
        for item in self.SECTION_1:
            pid = item["id"]
            self._items_y[pid] = (y, y + item_h)
            y += item_h + gap

            # Submenu Gaveta (visível quando aberto e barra expandida — mesmo padrão de Área Administrativa)
            if pid == "gaveta" and self._gaveta_open and is_exp_layout:
                y += 4
                g_y1 = y + 2
                g_y2 = y
                g_sub_h = 32
                for sub in self.SUB_ITEMS_GAVETA:
                    sid = sub["id"]
                    self._sub_items_y[sid] = (y, y + g_sub_h)
                    g_y2 = y + g_sub_h - 2
                    y += g_sub_h + 3
                self._gaveta_guide = (g_y1, g_y2)
                self._sub_divider_y = y + 2
                y += 6
        if not (self._gaveta_open and is_exp_layout):
            self._gaveta_guide = None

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
            if pid == "area_admin" and self._admin_open and is_exp_layout:
                y += 4
                guide1_y1 = y + 2
                guide1_y2 = y
                for sub in self.SUB_ITEMS_ADMIN_CORE:
                    sh = 42 if "\n" in sub["label"] else 32
                    self._admin_hits.append((44, y, draw_w - 10, y + sh, "item", sub["id"], sub["label"]))
                    guide1_y2 = y + sh - 2
                    y += sh + 3
                self._admin_guide_1 = (guide1_y1, guide1_y2)

                y += 3
                cli_h = 36
                self._admin_hits.append((12, y, draw_w - 10, y + cli_h, "group", "admin_cliente_grp", "Cliente"))
                y += cli_h + 3

                if self._admin_cliente_open:
                    guide2_y1 = y + 2
                    guide2_y2 = y
                    for sub in self.SUB_ITEMS_ADMIN_CLIENTE:
                        sh = 32
                        self._admin_hits.append((44, y, draw_w - 10, y + sh, "item", sub["id"], sub["label"]))
                        guide2_y2 = y + sh - 2
                        y += sh + 3
                    self._admin_guide_2 = (guide2_y1, guide2_y2)
                else:
                    self._admin_guide_2 = None

                y += 3
                ges_h = 36
                self._admin_hits.append((12, y, draw_w - 10, y + ges_h, "group", "admin_gestao_grp", "Gestão"))
                y += ges_h + 3

                if self._admin_gestao_open:
                    guide3_y1 = y + 2
                    guide3_y2 = y
                    for sub in self.SUB_ITEMS_ADMIN_GESTAO:
                        sh = 32
                        self._admin_hits.append((44, y, draw_w - 10, y + sh, "item", sub["id"], sub["label"]))
                        guide3_y2 = y + sh - 2
                        y += sh + 3
                    self._admin_guide_3 = (guide3_y1, guide3_y2)
                else:
                    self._admin_guide_3 = None

                y += 3
                adm_h = 36
                self._admin_hits.append((12, y, draw_w - 10, y + adm_h, "group", "admin_administracao_grp", "Administração"))
                y += adm_h + 3

                if self._admin_administracao_open:
                    guide4_y1 = y + 2
                    guide4_y2 = y
                    for sub in self.SUB_ITEMS_ADMIN_ADMINISTRACAO:
                        sh = 32
                        self._admin_hits.append((44, y, draw_w - 10, y + sh, "item", sub["id"], sub["label"]))
                        guide4_y2 = y + sh - 2
                        y += sh + 3
                    self._admin_guide_4 = (guide4_y1, guide4_y2)
                else:
                    self._admin_guide_4 = None

        self._content_h = int(y + 38)
        self._clamp_scroll()

    def _measure_sb_text(self, text: str, font_tuple) -> int:
        key = (text, font_tuple)
        w = self._lbl_w_cache.get(key)
        if w is None:
            try:
                w = int(tkfont.Font(font=font_tuple, root=self.canvas).measure(text))
            except Exception:
                w = len(text) * 7
            self._lbl_w_cache[key] = w
        return w

    def render(self):
        """Redesenha o canvas de forma instantânea em < 1ms, com zero piscadas e sincronização perfeita."""
        c = self.canvas
        c.delete("all")
        is_exp_draw = bool(self._current_w >= 90 or getattr(self, "_render_full_mode", False))
        w = self.EXPANDED_W if is_exp_draw else self.COLLAPSED_W
        h = self.winfo_height() if self.winfo_height() > 10 else 800
        self._last_rendered_h = h
        self._clamp_scroll()
        sy = int(round(self._scroll_y)) if is_exp_draw else 0

        # 1. Fundo creme quente padrão do menu lateral (#F7F5F0)
        sb_bg = "#F7F5F0"
        c.create_rectangle(0, 0, w, h, fill=sb_bg, outline="")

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
                if self._carioca_o_img is not None:
                    f_hdr = ("Segoe UI", 13, "bold")
                    f_obj = tkfont.Font(font=f_hdr, root=c)
                    pre_w = f_obj.measure("Pães Cari")
                    c.create_text(
                        54,
                        self.HEADER_H // 2 - 9,
                        text="Pães Cari",
                        font=f_hdr,
                        fill="#FFFFFF",
                        anchor="w",
                    )
                    c.create_image(
                        54 + pre_w + 14,
                        self.HEADER_H // 2 - 9,
                        image=self._carioca_o_img,
                        anchor="center",
                    )
                    c.create_text(
                        54 + pre_w + 28,
                        self.HEADER_H // 2 - 9,
                        text="ca",
                        font=f_hdr,
                        fill="#FFFFFF",
                        anchor="w",
                    )
                else:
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
        hover_bg = "#ECE7DC"
        hover_accent = "#5C6870"
        text_inactive = "#1E293B"
        div_col = "#E2DDD3"

        for item in self.ALL_ITEMS:
            pid = item["id"]
            if pid not in self._items_y:
                continue
            ry1, ry2 = self._items_y[pid]
            y1, y2 = ry1 - sy, ry2 - sy
            if y2 < -4 or y1 > h + 4:
                continue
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
                if is_hover:
                    c.create_rectangle(0, y1, w, y2, fill=hover_bg, outline="")
                    c.create_rectangle(0, y1 + 3, 4, y2 - 3, fill=hover_accent, outline="")
                    img = self._gaveta_blue_img
                    label_col = active_bg
                    sc_col = "#64748B"
                elif self._gaveta_open and w >= 90:
                    c.create_rectangle(0, y1, w, y2, fill=hover_bg, outline="")
                    img = self._gaveta_blue_img
                    label_col = "#1E293B"
                    sc_col = "#64748B"
                else:
                    img = self._tk_images[pid]["default"]
                    label_col = text_inactive
                    sc_col = "#7C8492"
            elif pid == "area_admin":
                has_admin_child = self.active_page in self.ADMIN_PAGE_IDS
                if is_hover:
                    c.create_rectangle(0, y1, w, y2, fill=hover_bg, outline="")
                    c.create_rectangle(0, y1 + 3, 4, y2 - 3, fill=hover_accent, outline="")
                    img = self._tk_images[pid]["hover"]
                    label_col = active_bg
                    sc_col = "#64748B"
                elif self._admin_open and w >= 90:
                    bg_adm = "#E4E7EB" if has_admin_child else hover_bg
                    c.create_rectangle(0, y1, w, y2, fill=bg_adm, outline="")
                    img = self._tk_images[pid]["hover"]
                    label_col = active_bg if has_admin_child else "#1E293B"
                    sc_col = "#64748B"
                else:
                    img = self._tk_images[pid]["default"]
                    label_col = text_inactive
                    sc_col = "#7C8492"
            elif is_hover:
                c.create_rectangle(0, y1, w, y2, fill=hover_bg, outline="")
                c.create_rectangle(0, y1 + 3, 4, y2 - 3, fill=hover_accent, outline="")
                img = self._tk_images[pid]["hover"]
                label_col = active_bg
                sc_col = "#64748B"
            else:
                img = self._tk_images[pid]["default"]
                label_col = text_inactive
                sc_col = "#7C8492"

            dy_h = self._hover_dy if is_hover else 0
            h_tag = ("hover_lift",) if is_hover else ()

            # Ícone perfeitamente centralizado no botão recolhido (x=32)
            c.create_image(32, cy + dy_h, image=img, tags=h_tag)

            # Badge numérico de notificações quando recolhido
            if pid == "notificacoes" and w < 90 and getattr(self, "_notif_count", 0) > 0:
                cnt_txt = "9+" if self._notif_count > 9 else str(self._notif_count)
                b_font = ("Segoe UI", 7, "bold")
                bw_c = 16 if len(cnt_txt) == 1 else 20
                bh_c = 15
                pill_nc = self._get_admin_pill(bw_c, bh_c, 7, "#DC2626")
                c.create_image(44, cy + dy_h - 8, image=pill_nc, anchor="center", tags=h_tag)
                c.create_text(44, cy + dy_h - 8, text=cnt_txt, anchor="center", font=b_font, fill="#FFFFFF", tags=h_tag)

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
                    cy + dy_h,
                    text=item["label"],
                    anchor="w",
                    font=lbl_font,
                    fill=label_col,
                    tags=h_tag,
                )
                lbl_w = self._measure_sb_text(item["label"], lbl_font)
                lbl_right = 54 + lbl_w
                sc_right = None
                # Atalho entre parênteses ao lado do texto
                if item["shortcut"]:
                    sc_font = self._sb_font(12)
                    sc_w = self._measure_sb_text(item["shortcut"], sc_font)
                    sc_x = lbl_right + 6
                    max_sc_right = (w - 32) if item.get("has_arrow") else (w - 10)
                    if sc_x + sc_w > max_sc_right:
                        sc_x = max(lbl_right + 3, max_sc_right - sc_w)
                    c.create_text(
                        sc_x,
                        cy + dy_h,
                        text=item["shortcut"],
                        anchor="w",
                        font=sc_font,
                        fill=sc_col if not is_active else "#CBD5E1",
                        tags=h_tag,
                    )
                    sc_right = sc_x + sc_w

                # Badge "Em breve" arredondado para itens marcados com em_breve=True
                if item.get("em_breve"):
                    right_edge = sc_right if sc_right is not None else lbl_right
                    badge_x = right_edge + 8
                    badge_text = "Em breve"
                    badge_font = ("Segoe UI", 7, "bold")
                    bw_p = max(46, self._measure_sb_text(badge_text, badge_font) + 12)
                    bh_p = 16
                    pill_b = self._get_admin_pill(bw_p, bh_p, 4, "#F26539")
                    c.create_image(badge_x, cy + dy_h, image=pill_b, anchor="w", tags=h_tag)
                    c.create_text(
                        badge_x + 6,
                        cy + dy_h,
                        text=badge_text,
                        anchor="w",
                        font=badge_font,
                        fill="#FFFFFF",
                        tags=h_tag,
                    )

                # Badge numérico na linha expandida de Notificações
                if pid == "notificacoes" and getattr(self, "_notif_count", 0) > 0:
                    cnt_val = int(self._notif_count)
                    cnt_txt = "99+" if cnt_val > 99 else str(cnt_val)
                    b_font = ("Segoe UI", 8, "bold")
                    bw_p = max(22, self._measure_sb_text(cnt_txt, b_font) + 12)
                    bh_p = 18
                    pill_col = "#EF4444" if is_active else "#DC2626"
                    pill_n = self._get_admin_pill(bw_p, bh_p, 9, pill_col)
                    bx_p = w - 20
                    c.create_image(bx_p, cy + dy_h, image=pill_n, anchor="e", tags=h_tag)
                    c.create_text(
                        bx_p - bw_p / 2.0,
                        cy + dy_h,
                        text=cnt_txt,
                        anchor="center",
                        font=b_font,
                        fill="#FFFFFF",
                        tags=h_tag,
                    )

                # Seta nos itens acordeão (Gaveta e Área administrativa)
                if item.get("has_arrow") and w > 225:
                    arr_x = w - 22
                    is_open_arr = self._gaveta_open if pid == "gaveta" else self._admin_open
                    c_dir = "up" if is_open_arr else "down"
                    c_var = "white" if is_active else ("active" if is_hover else "dark")
                    c.create_image(arr_x, cy + dy_h, image=self._caret_icons[(c_dir, c_var)], anchor="center", tags=h_tag)

        # 3.5 Renderização dos Subitens de Gaveta quando expandido (mesmo visual de Área Administrativa)
        if self._gaveta_open and w >= 90:
            if getattr(self, "_gaveta_guide", None):
                gy1, gy2 = self._gaveta_guide
                c.create_line(32, gy1 - sy, 32, gy2 - sy, fill="#CBD5E1", width=1)

            x1_sub = 44
            x2_sub = w - 10
            pw_sub = max(10, x2_sub - x1_sub)

            for sub in self.SUB_ITEMS_GAVETA:
                sid = sub["id"]
                if sid in self._sub_items_y:
                    rsy1, rsy2 = self._sub_items_y[sid]
                    sy1, sy2 = rsy1 - sy, rsy2 - sy
                    if sy2 < -4 or sy1 > h + 4:
                        continue
                    ph_sub = max(10, sy2 - sy1)
                    scy = (sy1 + sy2) // 2
                    is_sub_active = (sid == self.active_page)
                    is_sub_hover = (sid == self.hover_page and not is_sub_active)
                    dy_s = self._hover_dy if is_sub_hover else 0
                    s_tag = ("hover_lift",) if is_sub_hover else ()

                    if is_sub_active:
                        c.create_image(x1_sub, sy1, image=self._get_admin_pill(pw_sub, ph_sub, 8, active_bg), anchor="nw")
                        sub_text_col = "#FFFFFF"
                        font_w = "bold"
                    elif is_sub_hover:
                        c.create_image(x1_sub, sy1, image=self._get_admin_pill(pw_sub, ph_sub, 8, hover_bg), anchor="nw")
                        sub_text_col = active_bg
                        font_w = "semibold"
                    else:
                        sub_text_col = "#1E293B"
                        font_w = "normal"

                    c.create_text(
                        54,
                        scy + dy_s,
                        text=sub["label"],
                        anchor="w",
                        font=self._sb_font(14, font_w),
                        fill=sub_text_col,
                        tags=s_tag,
                    )

                    ico_map = self._sub_tk_images_white if is_sub_active else self._sub_tk_images
                    if sid in ico_map:
                        c.create_image(w - 24, scy + dy_s, image=ico_map[sid], anchor="center", tags=s_tag)

            # Linha divisória sutil abaixo do último subitem
            if self._sub_divider_y:
                c.create_line(12, self._sub_divider_y - sy, w - 12, self._sub_divider_y - sy, fill=div_col, width=1)

        # 3.6 Renderização do Seletor Acordeão de Área Administrativa (estilo referência com cores do sistema)
        if self._admin_open and w >= 90 and self._admin_hits:
            if getattr(self, "_admin_guide_1", None):
                gy1, gy2 = self._admin_guide_1
                c.create_line(32, gy1 - sy, 32, gy2 - sy, fill="#CBD5E1", width=1)
            if self._admin_cliente_open and getattr(self, "_admin_guide_2", None):
                gy1, gy2 = self._admin_guide_2
                c.create_line(32, gy1 - sy, 32, gy2 - sy, fill="#CBD5E1", width=1)
            if self._admin_gestao_open and getattr(self, "_admin_guide_3", None):
                gy1, gy2 = self._admin_guide_3
                c.create_line(32, gy1 - sy, 32, gy2 - sy, fill="#CBD5E1", width=1)
            if self._admin_administracao_open and getattr(self, "_admin_guide_4", None):
                gy1, gy2 = self._admin_guide_4
                c.create_line(32, gy1 - sy, 32, gy2 - sy, fill="#CBD5E1", width=1)

            for x1, ry1, x2, ry2, kind, hid, label in self._admin_hits:
                y1, y2 = ry1 - sy, ry2 - sy
                if y2 < -4 or y1 > h + 4:
                    continue
                pw = max(10, x2 - x1)
                ph = max(10, y2 - y1)
                cy = (y1 + y2) // 2

                if kind == "group":
                    is_gestao_grp = (hid == "admin_gestao_grp")
                    is_adm_grp = (hid == "admin_administracao_grp")
                    if is_gestao_grp:
                        grp_active = self.active_page in ("admin_relatorios", "admin_financas", "admin_contador")
                        ico_pair = self._admin_gestao_ico
                        is_open_grp = self._admin_gestao_open
                    elif is_adm_grp:
                        grp_active = self.active_page in ("admin_usuarios", "admin_pdvs", "admin_historico_login")
                        ico_pair = self._admin_adm_ico
                        is_open_grp = self._admin_administracao_open
                    else:
                        grp_active = self.active_page in ("admin_clientes", "admin_resumo_clientes", "admin_extrato_pagamentos")
                        ico_pair = self._admin_users_ico
                        is_open_grp = self._admin_cliente_open
                    is_hov = (self.hover_page == hid)
                    dy_a = self._hover_dy if is_hov else 0
                    a_tag = ("hover_lift",) if is_hov else ()
                    if grp_active:
                        c.create_image(x1, y1, image=self._get_admin_pill(pw, ph, 8, "#E4E7EB"), anchor="nw")
                        grp_fg = active_bg
                        ico = ico_pair["active"]
                    elif is_hov:
                        c.create_image(x1, y1, image=self._get_admin_pill(pw, ph, 8, hover_bg), anchor="nw")
                        grp_fg = active_bg
                        ico = ico_pair["active"]
                    else:
                        grp_fg = text_inactive
                        ico = ico_pair["normal"]

                    c.create_image(32, cy + dy_a, image=ico, anchor="center", tags=a_tag)
                    c.create_text(
                        54, cy + dy_a, text=label, anchor="w",
                        font=self._sb_font(15, "semibold" if (grp_active or is_hov) else "normal"),
                        fill=grp_fg, tags=a_tag,
                    )
                    arr_x = w - 22
                    c_dir = "up" if is_open_grp else "down"
                    c_var = "active" if (grp_active or is_hov) else "dark"
                    c.create_image(arr_x, cy + dy_a, image=self._caret_icons[(c_dir, c_var)], anchor="center", tags=a_tag)
                else:
                    is_sel = (self.active_page == hid)
                    is_hov = (self.hover_page == hid and not is_sel)
                    dy_a = self._hover_dy if is_hov else 0
                    a_tag = ("hover_lift",) if is_hov else ()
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
                        54, cy + dy_a, text=label, anchor="w", justify="left",
                        font=txt_font, fill=txt_col, tags=a_tag,
                    )

        # 4. Linha divisória horizontal entre Seção 1 e Seção 2
        div_y = self._separator_y - sy
        c.create_line(12, div_y, w - 12, div_y, fill=div_col, width=1)

        # 5. Borda direita vertical de 1px + barra de rolagem discreta ("invisível" até rolar/passar o mouse)
        border_col = "#E2DDD3"
        self._right_border_id = c.create_line(self._current_w - 1, 0, self._current_w - 1, h, fill=border_col, width=1)

        mx_sc = self._max_scroll()
        self._sb_thumb_rect = None
        if w >= 90 and mx_sc > 0 and self._content_h > h:
            track_h = max(24, h - 16)
            thumb_h = max(28, int(round(track_h * (h / float(self._content_h)))))
            frac = min(1.0, max(0.0, self._scroll_y / mx_sc))
            ty1 = 8 + int(round((track_h - thumb_h) * frac))
            ty2 = ty1 + thumb_h
            tx1 = w - 6
            tx2 = w - 2
            self._sb_thumb_rect = (tx1 - 6, ty1, w, ty2)
            # Sutil por padrão ("invisível" no repouso), mais nítida no hover ou arrasto
            sb_col = "#94A3B8" if (self._sb_hover or self._sb_dragging) else "#D6D1C7"
            c.create_rectangle(tx1, ty1, tx2, ty2, fill=sb_col, outline="")

        # 6. Versão da aplicação no rodapé do menu lateral
        ver_text = f"v{APP_VERSION}"
        footer_y = max(h - 18, int(getattr(self, "_content_h", h)) - 18) - sy
        if w >= 90:
            c.create_text(
                20,
                footer_y,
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
            if page_id in ("admin_clientes", "admin_resumo_clientes", "admin_extrato_pagamentos"):
                self._admin_cliente_open = True
                if (self.winfo_height() or 800) < 920:
                    self._admin_gestao_open = False
                    self._admin_administracao_open = False
            elif page_id in ("admin_relatorios", "admin_financas", "admin_contador"):
                self._admin_gestao_open = True
                if (self.winfo_height() or 800) < 920:
                    self._admin_cliente_open = False
                    self._admin_administracao_open = False
            elif page_id in ("admin_usuarios", "admin_pdvs", "admin_historico_login"):
                self._admin_administracao_open = True
                if (self.winfo_height() or 800) < 920:
                    self._admin_cliente_open = False
                    self._admin_gestao_open = False
            self._setup_items()
            self.active_page = page_id
        elif page_id == "area_admin":
            if not self._admin_open:
                self._admin_open = True
                self._setup_items()
        else:
            self.active_page = page_id
        self.render()

    def set_notif_count(self, count: int):
        """Atualiza o contador do badge de Notificações e redesenha se mudou."""
        val = max(0, int(count or 0))
        if val != getattr(self, "_notif_count", 0):
            self._notif_count = val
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
        x = event.x
        sy = int(round(self._scroll_y)) if self._current_w >= 90 else 0
        y = event.y + sy
        # Se estiver na borda esquerda de resize da janela (<= 10px), não altera cursor
        if x <= 10:
            return

        if self._current_w >= 90 and self._max_scroll() > 0 and x >= self._current_w - 10:
            if not self._sb_hover:
                self._sb_hover = True
                if not self._animating:
                    self.render()
            self.canvas.configure(cursor="hand2")
            return
        elif self._sb_hover and not self._sb_dragging:
            self._sb_hover = False
            if not self._animating:
                self.render()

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
            self._hover_dy = 0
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

    def _step_hover_jump(self):
        self._hover_anim_job = None
        if self.hover_page is None or not self.winfo_exists():
            return
        if self._hover_dy > -2:
            self._hover_dy -= 1
            self.canvas.move("hover_lift", 0, -1)
            if self._hover_dy > -2:
                self._hover_anim_job = self.after(14, self._step_hover_jump)

    def _on_canvas_leave(self, event=None):
        if getattr(self, "_hover_anim_job", None) is not None:
            try:
                self.after_cancel(self._hover_anim_job)
            except Exception:
                pass
            self._hover_anim_job = None
        if self.hover_page is not None:
            self.hover_page = None
            self._hover_dy = 0
            self.canvas.configure(cursor="")
            self.render()

        if self._is_expanded and not self._collapse_timer:
            self._collapse_timer = self.after(40, self._trigger_collapse)

    def _on_canvas_drag(self, event):
        if not self._sb_dragging or self._current_w < 90:
            return
        mx_sc = self._max_scroll()
        if mx_sc <= 0:
            return
        h = self.winfo_height() if self.winfo_height() > 10 else 800
        track_h = max(24, h - 16)
        thumb_h = max(28, int(round(track_h * (h / float(max(h + 1, self._content_h))))))
        span = max(1, track_h - thumb_h)
        new_top = event.y - self._sb_drag_offset - 8
        frac = min(1.0, max(0.0, new_top / float(span)))
        self._scroll_y = frac * mx_sc
        self.render()

    def _on_canvas_release(self, _event=None):
        if self._sb_dragging:
            self._sb_dragging = False
            self.render()

    def _on_canvas_click(self, event):
        x = event.x
        sy = int(round(self._scroll_y)) if self._current_w >= 90 else 0
        y = event.y + sy
        # Se for na borda esquerda de resize (<= 10px), deixa para o resize da janela
        if x <= 10:
            return

        # Clique / arrasto na barra de rolagem discreta à direita
        if self._current_w >= 90 and self._max_scroll() > 0 and x >= self._current_w - 10:
            h = self.winfo_height() if self.winfo_height() > 10 else 800
            mx_sc = self._max_scroll()
            track_h = max(24, h - 16)
            thumb_h = max(28, int(round(track_h * (h / float(max(h + 1, self._content_h))))))
            rect = self._sb_thumb_rect
            if rect and rect[1] <= event.y <= rect[3]:
                self._sb_dragging = True
                self._sb_drag_offset = event.y - rect[1]
            else:
                span = max(1, track_h - thumb_h)
                frac = min(1.0, max(0.0, (event.y - 8 - thumb_h * 0.5) / float(span)))
                self._scroll_y = frac * mx_sc
                self._sb_dragging = True
                actual_ty1 = 8 + span * frac
                self._sb_drag_offset = max(0.0, min(float(thumb_h), event.y - actual_ty1))
            self.render()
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

        # 1.5 Clique nos subitens / subgrupos de Área Administrativa
        if self._admin_open and self._current_w >= 90:
            for x1, y1, x2, y2, kind, hid, _lbl in self._admin_hits:
                if x1 <= x <= x2 and y1 <= y <= y2:
                    if kind == "group" and hid == "admin_cliente_grp":
                        self._admin_cliente_open = not self._admin_cliente_open
                        if self._admin_cliente_open and (self.winfo_height() or 800) < 920:
                            self._admin_gestao_open = False
                            self._admin_administracao_open = False
                        self._setup_items()
                        self.render()
                        return
                    if kind == "group" and hid == "admin_gestao_grp":
                        self._admin_gestao_open = not self._admin_gestao_open
                        if self._admin_gestao_open and (self.winfo_height() or 800) < 920:
                            self._admin_cliente_open = False
                            self._admin_administracao_open = False
                        self._setup_items()
                        self.render()
                        return
                    if kind == "group" and hid == "admin_administracao_grp":
                        self._admin_administracao_open = not self._admin_administracao_open
                        if self._admin_administracao_open and (self.winfo_height() or 800) < 920:
                            self._admin_cliente_open = False
                            self._admin_gestao_open = False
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

    def toggle_expand(self):
        """Alterna expansão e recolhimento da barra lateral via atalho de teclado."""
        if self._collapse_timer:
            try:
                self.after_cancel(self._collapse_timer)
            except Exception:
                pass
            self._collapse_timer = None
        if self._is_expanded:
            self._is_expanded = False
            self._animate_to(self.COLLAPSED_W)
        else:
            self._is_expanded = True
            self._setup_items()
            self._animate_to(self.EXPANDED_W)

    def _trigger_collapse(self):
        self._collapse_timer = None
        self._is_expanded = False
        self._animate_to(self.COLLAPSED_W)

    def _animate_to(self, target_w: int):
        self._target_w = target_w
        self._anim_start_t = time.perf_counter()
        self._anim_start_w = self._current_w
        if target_w >= 90 and not self._render_full_mode:
            self._render_full_mode = True
            self._setup_items()
            self.render()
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
            self._render_full_mode = (self._target_w >= 90)
            self._setup_items()
            self.render()
            return

        # Deslize leve via clipping do Frame pai (zero redesenho de itens no canvas por frame)
        elapsed = max(0.0, time.perf_counter() - getattr(self, "_anim_start_t", 0.0))
        dur = 0.075
        t = min(1.0, elapsed / dur) if dur > 0 else 1.0
        eased = 1.0 - (1.0 - t) * (1.0 - t) * (1.0 - t)
        if t >= 1.0:
            new_w = self._target_w
        else:
            new_w = int(round(self._anim_start_w + (self._target_w - self._anim_start_w) * eased))
            if new_w == self._current_w:
                new_w = self._current_w + (1 if self._target_w > self._current_w else -1)
                if (self._target_w > self._anim_start_w and new_w > self._target_w) or (
                    self._target_w < self._anim_start_w and new_w < self._target_w
                ):
                    new_w = self._target_w

        self._current_w = new_w
        self.configure(width=new_w)
        if self._right_border_id is not None:
            try:
                h = self.winfo_height() if self.winfo_height() > 10 else 800
                self.canvas.coords(self._right_border_id, new_w - 1, 0, new_w - 1, h)
            except Exception:
                pass
        if self._on_width_change:
            try:
                self._on_width_change(new_w, self._target_w)
            except Exception:
                pass

        if self._current_w != self._target_w:
            self.after(14, self._step_anim)
        else:
            self._animating = False
            self._render_full_mode = (self._target_w >= 90)
            if self._target_w < 90:
                self._setup_items()
                self.render()
            if self._target_w == self.COLLAPSED_W and sys.platform == "win32":
                try:
                    class RECT(ctypes.Structure):
                        _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                                    ("right", wintypes.LONG), ("bottom", wintypes.LONG)]
                    r = RECT(max(0, self.COLLAPSED_W - 2), 0, self.EXPANDED_W + 6, self.winfo_height())
                    ctypes.windll.user32.InvalidateRect(self.master.winfo_id(), ctypes.byref(r), True)
                except Exception:
                    pass
