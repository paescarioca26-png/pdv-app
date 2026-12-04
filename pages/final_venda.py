"""
PDV - Ponto de Venda
Página: Venda Finalizada com Sucesso
Design fiel à referência ConnectPlug com fontes e cards maiores:
- Mensagem central com ícone circular verde grande e texto bold em 24px
- Botão superior verde "INÍCIO (HOME)" largo (520px), 56px alto, fonte 15px
- Dois botões centrais: "BALCÃO (B)" e "DELIVERY (D)", 258x90px, fonte 16px
- Dois botões inferiores em cinza: "GERAR NOTA (F6)" e "RELATÓRIO GERENCIAL (F7)", 38px, fonte 13px
- Atalhos: Home, B, D, F6, F7, Enter e Esc
"""

import sys
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageDraw


# ─────────────────────────────────────────────────────────────────────────────
# Fonte helper (sem depender de fonts.py)
# ─────────────────────────────────────────────────────────────────────────────

def _get_font(size, weight="normal"):
    """Retorna a fonte padrão do sistema."""
    if isinstance(size, float):
        size = -int(round(size * 96 / 72))
    try:
        import tkinter.font as tkfont
        families = set(tkfont.families())
        for f in ("Roboto", "Segoe UI", "Inter", "Montserrat"):
            if f in families:
                return (f, size, weight) if weight != "normal" else (f, size)
    except Exception:
        pass
    return ("Segoe UI", size, weight) if weight != "normal" else ("Segoe UI", size)


def _ctk_font(size, weight="normal"):
    """Retorna CTkFont para uso em CTkButton."""
    try:
        import tkinter.font as tkfont
        families = set(tkfont.families())
        for f in ("Roboto", "Segoe UI", "Inter", "Montserrat"):
            if f in families:
                return ctk.CTkFont(family=f, size=size, weight=weight)
    except Exception:
        pass
    return ctk.CTkFont(family="Segoe UI", size=size, weight=weight)


# ─────────────────────────────────────────────────────────────────────────────
# Geradores de Ícones Vetoriais com Anti-aliasing (Supersampling 4x)
# ─────────────────────────────────────────────────────────────────────────────

def _make_check_circle_icon(size=(40, 40)):
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = int(1.5 * scale)
    d.ellipse([pad, pad, W - pad, H - pad], fill=(76, 175, 80, 255))
    # Checkmark branco proporcional
    cx, cy = W * 0.48, H * 0.52
    pts = [
        (cx - 0.22 * W, cy + 0.02 * H),
        (cx - 0.04 * W, cy + 0.20 * H),
        (cx + 0.24 * W, cy - 0.18 * H)
    ]
    w_line = max(3, int(0.09 * min(W, H)))
    d.line([pts[0], pts[1]], fill=(255, 255, 255, 255), width=w_line)
    d.line([pts[1], pts[2]], fill=(255, 255, 255, 255), width=w_line)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_home_icon(size=(24, 24), color=(255, 255, 255, 255)):
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon([
        (W // 2, int(0.08 * H)),
        (int(0.06 * W), int(H * 0.52)),
        (W - int(0.06 * W), int(H * 0.52))
    ], fill=color)
    d.rectangle([
        (int(0.18 * W), int(H * 0.48)),
        (W - int(0.18 * W), H - int(0.06 * H))
    ], fill=color)
    d.rectangle([
        (W - int(0.30 * W), int(0.14 * H)),
        (W - int(0.18 * W), int(0.38 * H))
    ], fill=color)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_cart_icon(size=(36, 32), color=(255, 255, 255, 255)):
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pts = [
        (int(0.08 * W), int(0.14 * H)),
        (int(0.22 * W), int(0.14 * H)),
        (int(0.32 * W), int(0.62 * H)),
        (int(0.80 * W), int(0.62 * H)),
        (int(0.93 * W), int(0.28 * H)),
        (int(0.26 * W), int(0.28 * H))
    ]
    w_line = max(3, int(0.08 * min(W, H)))
    d.line(pts, fill=color, width=w_line)
    r = int(0.10 * min(W, H))
    r_y = int(0.80 * H)
    d.ellipse([int(0.35 * W) - r, r_y - r, int(0.35 * W) + r, r_y + r], fill=color)
    d.ellipse([int(0.72 * W) - r, r_y - r, int(0.72 * W) + r, r_y + r], fill=color)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_delivery_icon(size=(40, 28), color=(255, 255, 255, 255)):
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_line = max(3, int(0.08 * min(W, H)))
    r = int(0.22 * H)
    c1x, c1y = int(0.20 * W), int(0.70 * H)
    d.ellipse([c1x - r, c1y - r, c1x + r, c1y + r], outline=color, width=w_line)
    c2x, c2y = int(0.80 * W), int(0.70 * H)
    d.ellipse([c2x - r, c2y - r, c2x + r, c2y + r], outline=color, width=w_line)
    d.line([(c1x, c1y), (int(0.46 * W), int(0.70 * H)),
            (int(0.56 * W), int(0.38 * H)), (c2x, c2y)], fill=color, width=w_line)
    d.line([(int(0.56 * W), int(0.38 * H)),
            (int(0.52 * W), int(0.20 * H)),
            (int(0.68 * W), int(0.20 * H))], fill=color, width=w_line)
    d.line([(int(0.32 * W), int(0.40 * H)), (int(0.49 * W), int(0.40 * H))],
           fill=color, width=int(w_line * 1.2))
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_nota_icon(size=(20, 20), color=(255, 255, 255, 255)):
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_line = max(2, int(0.075 * min(W, H)))
    d.rectangle([int(0.16 * W), int(0.08 * H), int(0.84 * W), int(0.92 * H)],
                outline=color, width=w_line)
    lw = max(2, int(0.065 * min(W, H)))
    d.line([(int(0.28 * W), int(0.30 * H)), (int(0.72 * W), int(0.30 * H))], fill=color, width=lw)
    d.line([(int(0.28 * W), int(0.52 * H)), (int(0.72 * W), int(0.52 * H))], fill=color, width=lw)
    d.line([(int(0.28 * W), int(0.72 * H)), (int(0.56 * W), int(0.72 * H))], fill=color, width=lw)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_printer_icon(size=(20, 20), color=(255, 255, 255, 255)):
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([int(0.26 * W), int(0.06 * H), int(0.74 * W), int(0.34 * H)], fill=color)
    d.rectangle([int(0.10 * W), int(0.34 * H), int(0.90 * W), int(0.72 * H)], fill=color)
    d.rectangle([int(0.26 * W), int(0.72 * H), int(0.74 * W), int(0.94 * H)], fill=color)
    d.line([(int(0.26 * W), int(0.52 * H)), (int(0.74 * W), int(0.52 * H))],
           fill=(158, 158, 158, 255), width=max(2, int(0.08 * min(W, H))))
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


# ─────────────────────────────────────────────────────────────────────────────
# Classe Principal da Página
# ─────────────────────────────────────────────────────────────────────────────

# Dimensões dos botões — fácil de ajustar
_GRID_W   = 520   # largura total do grid de botões
_BTN_GAP  = 6     # gap entre botões da mesma linha
_BTN_SIDE = (_GRID_W - _BTN_GAP) // 2   # largura de cada botão lateral (257px)

_H_HOME     = 56   # altura do botão INÍCIO
_H_MAIN     = 90   # altura dos botões BALCÃO / DELIVERY
_H_GRAY     = 38   # altura dos botões cinza

_ICON_CHECK    = (40, 40)
_ICON_HOME     = (24, 24)
_ICON_CART     = (36, 32)
_ICON_DELIVERY = (40, 28)
_ICON_NOTA     = (20, 20)
_ICON_PRINTER  = (20, 20)

_FS_TITLE  = 24   # título "Venda finalizada…"
_FS_HOME   = 15   # botão Início
_FS_MAIN   = 16   # botões Balcão / Delivery
_FS_GRAY   = 13   # botões cinza
_FS_TOAST  = 12   # feedback toast


class FinalVendaPage(ctk.CTkFrame):
    """
    Página exibida após a finalização da venda.
    """

    def __init__(self, parent, navigate_callback=None, app=None, **kwargs):
        super().__init__(parent, fg_color="#FFFFFF", corner_radius=0, **kwargs)
        self._nav = navigate_callback or (lambda _: None)
        self._app = app
        self._sale_data = {}
        self._feedback_job = None

        # Ícones (tamanhos aumentados)
        self._img_check    = _make_check_circle_icon(_ICON_CHECK)
        self._img_home     = _make_home_icon(_ICON_HOME)
        self._img_cart     = _make_cart_icon(_ICON_CART)
        self._img_delivery = _make_delivery_icon(_ICON_DELIVERY)
        self._img_nota     = _make_nota_icon(_ICON_NOTA)
        self._img_printer  = _make_printer_icon(_ICON_PRINTER)

        self._build_ui()

    # ── Dados da venda ────────────────────────────────────────────────────────

    def set_sale_data(self, sale_data: dict):
        """Armazena os dados da última venda finalizada."""
        self._sale_data = sale_data or {}
        if hasattr(self, "_lbl_feedback"):
            self._lbl_feedback.configure(text="")

    # ── Construção da UI ──────────────────────────────────────────────────────

    def _build_ui(self):
        # Card central
        self._center_card = tk.Frame(self, bg="#FFFFFF")
        self._center_card.place(relx=0.5, rely=0.5, anchor="center")

        # 1. Cabeçalho: ícone + título
        header_frame = tk.Frame(self._center_card, bg="#FFFFFF")
        header_frame.pack(fill="x", pady=(0, 36))

        header_inner = tk.Frame(header_frame, bg="#FFFFFF")
        header_inner.pack(anchor="center")

        lbl_check = ctk.CTkLabel(
            header_inner,
            image=self._img_check,
            text="",
            width=_ICON_CHECK[0],
            height=_ICON_CHECK[1],
            fg_color="transparent",
        )
        lbl_check.pack(side="left", padx=(0, 14))

        lbl_title = tk.Label(
            header_inner,
            text="Venda finalizada com sucesso!",
            font=_get_font(_FS_TITLE, "bold"),
            fg="#212121",
            bg="#FFFFFF",
            bd=0,
        )
        lbl_title.pack(side="left")

        # 2. Grid de botões
        btn_grid = tk.Frame(self._center_card, bg="#FFFFFF", width=_GRID_W)
        btn_grid.pack(anchor="center")

        # ── Linha 1: INÍCIO (HOME) ─────────────────────────────────────────
        btn_home = ctk.CTkButton(
            btn_grid,
            text="  INÍCIO (HOME)",
            image=self._img_home,
            font=_ctk_font(_FS_HOME, "bold"),
            fg_color="#4CAF50",
            hover_color="#43A047",
            text_color="#FFFFFF",
            corner_radius=4,
            width=_GRID_W,
            height=_H_HOME,
            compound="left",
            cursor="hand2",
            command=self._on_home,
        )
        btn_home.pack(fill="x", pady=(0, _BTN_GAP))

        # ── Linha 2: BALCÃO | DELIVERY ────────────────────────────────────
        row2 = tk.Frame(btn_grid, bg="#FFFFFF")
        row2.pack(fill="x", pady=(0, _BTN_GAP))

        btn_balcao = ctk.CTkButton(
            row2,
            text="BALCÃO (B)",
            image=self._img_cart,
            font=_ctk_font(_FS_MAIN, "bold"),
            fg_color="#42A5F5",
            hover_color="#2196F3",
            text_color="#FFFFFF",
            corner_radius=4,
            width=_BTN_SIDE,
            height=_H_MAIN,
            compound="top",
            cursor="hand2",
            command=self._on_balcao,
        )
        btn_balcao.pack(side="left", padx=(0, _BTN_GAP // 2))

        btn_delivery = ctk.CTkButton(
            row2,
            text="DELIVERY (D)",
            image=self._img_delivery,
            font=_ctk_font(_FS_MAIN, "bold"),
            fg_color="#1976D2",
            hover_color="#1565C0",
            text_color="#FFFFFF",
            corner_radius=4,
            width=_BTN_SIDE,
            height=_H_MAIN,
            compound="top",
            cursor="hand2",
            command=self._on_delivery,
        )
        btn_delivery.pack(side="right", padx=(_BTN_GAP // 2, 0))

        # ── Linha 3: GERAR NOTA | RELATÓRIO GERENCIAL ─────────────────────
        row3 = tk.Frame(btn_grid, bg="#FFFFFF")
        row3.pack(fill="x")

        btn_nota = ctk.CTkButton(
            row3,
            text="  GERAR NOTA (F6)",
            image=self._img_nota,
            font=_ctk_font(_FS_GRAY, "bold"),
            fg_color="#9E9E9E",
            hover_color="#757575",
            text_color="#FFFFFF",
            corner_radius=4,
            width=_BTN_SIDE,
            height=_H_GRAY,
            compound="left",
            cursor="hand2",
            command=self._on_gerar_nota,
        )
        btn_nota.pack(side="left", padx=(0, _BTN_GAP // 2))

        btn_relatorio = ctk.CTkButton(
            row3,
            text="  RELATÓRIO GERENCIAL (F7)",
            image=self._img_printer,
            font=_ctk_font(_FS_GRAY, "bold"),
            fg_color="#9E9E9E",
            hover_color="#757575",
            text_color="#FFFFFF",
            corner_radius=4,
            width=_BTN_SIDE,
            height=_H_GRAY,
            compound="left",
            cursor="hand2",
            command=self._on_relatorio,
        )
        btn_relatorio.pack(side="right", padx=(_BTN_GAP // 2, 0))

        # 3. Toast de feedback
        self._lbl_feedback = tk.Label(
            self._center_card,
            text="",
            font=_get_font(_FS_TOAST, "normal"),
            fg="#2E7D32",
            bg="#FFFFFF",
            bd=0,
        )
        self._lbl_feedback.pack(pady=(18, 0))

    # ── Toast ────────────────────────────────────────────────────────────────

    def _show_toast(self, text: str, is_success: bool = True):
        if hasattr(self, "_feedback_job") and self._feedback_job:
            self.after_cancel(self._feedback_job)
        fg_col = "#2E7D32" if is_success else "#C62828"
        self._lbl_feedback.configure(text=text, fg=fg_col)
        self._feedback_job = self.after(
            3500,
            lambda: self._lbl_feedback.configure(text="") if self.winfo_exists() else None
        )

    # ── Navegação ────────────────────────────────────────────────────────────

    def _on_home(self):
        self._nav("home")

    def _on_balcao(self):
        self._nav("balcao")

    def _on_delivery(self):
        self._nav("delivery")

    def _on_gerar_nota(self):
        self._show_toast("✓ Nota Fiscal emitida com sucesso!")

    def _on_relatorio(self):
        self._show_toast("✓ Relatório Gerencial impresso com sucesso!")

    # ── Teclado ──────────────────────────────────────────────────────────────

    def handle_key(self, combo: str, keysym: str) -> str:
        if combo in ("B", "b") or keysym in ("b", "B"):
            self._on_balcao(); return "break"
        if combo in ("D", "d") or keysym in ("d", "D"):
            self._on_delivery(); return "break"
        if combo in ("Home", "HOME") or keysym == "Home":
            self._on_home(); return "break"
        if combo == "F6" or keysym == "F6":
            self._on_gerar_nota(); return "break"
        if combo == "F7" or keysym == "F7":
            self._on_relatorio(); return "break"
        if keysym in ("Escape", "Return", "KP_Enter"):
            self._on_balcao(); return "break"
        return ""
