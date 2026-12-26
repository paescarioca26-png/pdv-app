"""
PDV - Ponto de Venda
Página: Últimas Vendas
Design 100% fiel ao padrão ConnectPlug do app (atalhos.py / home.py):
- Fonte: Roboto → Inter → Segoe UI
- Barra superior: fundo #F8FAFC, VOLTAR bold 10, atalho 8 #64748B, ações #1976D2
- Cabeçalho colunas: 11px #718096
- Linhas: 12px #2D3748, hover #F2F4F7
- Badge Pendente: borda #FFA726, texto #FB8C00
- Paginação: 10px #718096 / #94A3B8
"""

import sys
import datetime
import tkinter as tk
import tkinter.font as tkfont
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from data.vendas_db import (
    get_ultimas_vendas_e_orcamentos,
    is_orcamento_record,
    zerar_numeracao,
    cancelar_venda,
    cancelar_orcamento,
    emitir_nota_fiscal,
)
from data.clientes_credito_db import _is_venda_a_prazo, get_pedidos_cliente
from components.page_header import HEADER_STYLE, get_header_font, StandardBackButton
from pages.area_admin import _FloatingCard, _make_box_img, _hex_to_rgba
from pages.cadastro_produtos import _LayeredPopupShadow, _clip_popup_rounded


# ─────────────────────────────────────────────────────────────────────────────
# Fonte Helper — igual ao padrão do app (atalhos.py / home.py)
# ─────────────────────────────────────────────────────────────────────────────

def _get_font(size, weight="normal"):
    """Retorna a fonte oficial (Segoe UI / Roboto) com dimensionamento exato."""
    if isinstance(size, float):
        size = -int(round(size * 96 / 72))
    try:
        families = set(tkfont.families())
        for f in ("Segoe UI", "Roboto", "Inter", "Arial"):
            if f in families:
                return (f, size, weight) if weight != "normal" else (f, size)
    except Exception:
        pass
    return ("Segoe UI", size, weight) if weight != "normal" else ("Segoe UI", size)


# ─────────────────────────────────────────────────────────────────────────────
# Geradores de Ícones Vetoriais (Supersampling 4x)
# ─────────────────────────────────────────────────────────────────────────────

def _make_chevron_left(size=(10, 14), color=(25, 118, 210, 255)):
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_line = max(2, int(0.22 * W))
    pts = [
        (int(0.80 * W), int(0.14 * H)),
        (int(0.20 * W), int(0.50 * H)),
        (int(0.80 * W), int(0.86 * H))
    ]
    d.line([pts[0], pts[1]], fill=color, width=w_line)
    d.line([pts[1], pts[2]], fill=color, width=w_line)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_calendar_chevron(direction="left", size=(8, 12), color=(97, 97, 97, 255)):
    """Chevron vetorial nítido (supersampling 4x) para navegação do calendário."""
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_line = max(2, int(0.22 * W))
    if direction == "left":
        pts = [
            (int(0.75 * W), int(0.12 * H)),
            (int(0.25 * W), int(0.50 * H)),
            (int(0.75 * W), int(0.88 * H))
        ]
    else:
        pts = [
            (int(0.25 * W), int(0.12 * H)),
            (int(0.75 * W), int(0.50 * H)),
            (int(0.25 * W), int(0.88 * H))
        ]
    d.line([pts[0], pts[1]], fill=color, width=w_line)
    d.line([pts[1], pts[2]], fill=color, width=w_line)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_today_badge_image(size=(26, 26), text="25", bg_color=(255, 255, 255, 0),
                            border_color=(100, 181, 246, 255), text_color=(25, 118, 210, 255)):
    """Badge circular do dia atual com supersampling 4x (100% nítido, sem serrilhado)."""
    from PIL import ImageFont
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), bg_color)
    d = ImageDraw.Draw(im)
    pad = int(1.5 * scale)
    d.ellipse([pad, pad, W - pad, H - pad], outline=border_color, width=int(1.2 * scale))
    try:
        font = ImageFont.truetype("segoeui.ttf", int(11 * scale))
    except Exception:
        try:
            font = ImageFont.truetype("arial.ttf", int(11 * scale))
        except Exception:
            font = ImageFont.load_default()
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (W - tw) // 2 - bbox[0]
    ty = (H - th) // 2 - bbox[1]
    d.text((tx, ty), text, fill=text_color, font=font)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_search_icon(size=(15, 15), color=(25, 118, 210, 255)):
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_line = max(2, int(0.12 * W))
    pad = int(0.08 * W)
    r = int(0.33 * W)
    cx, cy = pad + r, pad + r
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=w_line)
    d.line([(cx + int(0.68 * r), cy + int(0.68 * r)), (W - pad, H - pad)],
           fill=color, width=max(2, int(w_line * 1.2)))
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_filter_icon(size=(15, 13), color=(100, 116, 139, 255), master=None, return_tk=False):
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_line = max(2, int(0.14 * H))
    d.line([(int(0.08 * W), int(0.20 * H)), (int(0.92 * W), int(0.20 * H))], fill=color, width=w_line)
    d.line([(int(0.22 * W), int(0.52 * H)), (int(0.78 * W), int(0.52 * H))], fill=color, width=w_line)
    d.line([(int(0.38 * W), int(0.82 * H)), (int(0.62 * W), int(0.82 * H))], fill=color, width=w_line)
    res = im.resize(size, Image.Resampling.LANCZOS)
    if return_tk:
        return ImageTk.PhotoImage(res, master=master)
    return ctk.CTkImage(light_image=res, size=size)


def _make_calendar_icon(size=(16, 16), color=(117, 117, 117, 255)):
    """Ícone de calendário vetorial (alta definição) para os campos De / Até."""
    scale = 8
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    lw = max(2, int(0.08 * W))
    top_y = int(0.18 * H)
    bot_y = int(0.92 * H)
    left_x = int(0.08 * W)
    right_x = int(0.92 * W)
    r = int(0.10 * W)

    # Corpo externo do calendário
    d.rounded_rectangle([left_x, top_y, right_x, bot_y], radius=r, outline=color, width=lw)

    # Linha divisória horizontal no cabeçalho
    header_y = int(0.40 * H)
    d.line([(left_x, header_y), (right_x, header_y)], fill=color, width=lw)

    # Argolas/pinos no topo
    pin_w = max(2, int(0.08 * W))
    pin_top = int(0.04 * H)
    pin_bot = int(0.24 * H)
    pin1_x = int(0.30 * W)
    pin2_x = int(0.70 * W)
    d.line([(pin1_x, pin_top), (pin1_x, pin_bot)], fill=color, width=pin_w)
    d.line([(pin2_x, pin_top), (pin2_x, pin_bot)], fill=color, width=pin_w)

    # Pontos/quadrados dos dias dentro do calendário
    dot_size = max(2, int(0.09 * W))
    for row in (0.58, 0.74):
        for col in (0.28, 0.50, 0.72):
            cx = int(col * W)
            cy = int(row * H)
            d.rectangle([cx - dot_size // 2, cy - dot_size // 2, cx + dot_size // 2, cy + dot_size // 2], fill=color)

    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _parse_date(date_str):
    """Interpreta datas em formato dd/mm/aaaa, dd/mm/aa ou yyyy-mm-dd."""
    if not date_str:
        return None
    d_str = str(date_str).strip()
    if " " in d_str:
        d_str = d_str.split()[0]
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(d_str, fmt).date()
        except (ValueError, TypeError):
            pass
    return None


def _make_kebab_icon(size=(14, 18), color=(100, 116, 139, 255), master=None, return_tk=False):
    scale = 8
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = int(0.14 * min(W, H))
    cx = W // 2
    for frac in (0.22, 0.50, 0.78):
        cy = int(frac * H)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    resized = im.resize(size, Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(resized, master=master) if return_tk else ctk.CTkImage(light_image=resized, size=size)


def _make_gerar_nota_icon(size=(22, 26)):
    """Ícone de nota fiscal com bordas serrilhadas (topo e base) e 3 linhas brancas internas."""
    scale = 8
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    color = (96, 125, 139, 255)   # #607D8B — cinza ardósia
    n_teeth = 6
    tw = W / n_teeth
    th = int(0.055 * H)
    # Polígono com dentes em cima e embaixo
    pts = []
    for i in range(n_teeth):
        x1 = i * tw
        x_mid = x1 + tw / 2
        pts.append((x1, th))
        pts.append((x_mid, 0))
    pts.append((W, th))
    pts.append((W, H - th))
    for i in range(n_teeth - 1, -1, -1):
        x2 = (i + 1) * tw
        x_mid = i * tw + tw / 2
        pts.append((x2, H - th))
        pts.append((x_mid, H))
    pts.append((0, H - th))
    d.polygon(pts, fill=color)
    # 3 linhas brancas internas
    lw = max(3, int(0.065 * H))
    line_w = int(0.58 * W)
    lx1 = (W - line_w) // 2
    lx2 = lx1 + line_w
    for frac in (0.33, 0.51, 0.69):
        d.line([(lx1, int(frac * H)), (lx2, int(frac * H))], fill=(255, 255, 255, 255), width=lw)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_printer_icon(size=(24, 22), color=(33, 150, 243, 255)):
    """Ícone de impressora vetorial com papel saindo embaixo."""
    scale = 8
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Papel alimentado no topo
    feed_w = int(0.54 * W)
    fx1 = (W - feed_w) // 2
    fx2 = fx1 + feed_w
    d.rectangle([fx1, int(0.06 * H), fx2, int(0.32 * H)], fill=color)
    # Corpo da impressora (arredondado)
    d.rounded_rectangle(
        [int(0.07 * W), int(0.28 * H), W - int(0.07 * W), int(0.80 * H)],
        radius=int(0.11 * W), fill=color,
    )
    # Papel saindo embaixo (branco com borda)
    sheet_w = int(0.50 * W)
    sx1 = (W - sheet_w) // 2
    sx2 = sx1 + sheet_w
    bw = max(2, int(0.055 * W))
    d.rectangle([sx1, int(0.56 * H), sx2, int(0.98 * H)], fill=(255, 255, 255, 255))
    d.rectangle([sx1, int(0.56 * H), sx2, int(0.98 * H)], outline=color, width=bw)
    # Ponto indicador (luz) no canto superior direito do corpo
    r_dot = int(0.05 * W)
    dot_cx = W - int(0.19 * W)
    dot_cy = int(0.46 * H)
    d.ellipse([dot_cx - r_dot, dot_cy - r_dot, dot_cx + r_dot, dot_cy + r_dot], fill=(255, 255, 255, 255))
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_info_circle_icon(size=(24, 24)):
    """Ícone de círculo com borda azul nítida e 'i' azul."""
    scale = 8
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    bw = max(2, int(0.055 * W))
    pad = bw // 2
    d.ellipse([pad, pad, W - 1 - pad, H - 1 - pad], fill=(239, 246, 255, 255), outline=(59, 130, 246, 255), width=bw)
    cx = W // 2
    blue_fg = (29, 99, 184, 255)
    r_dot = max(2, int(0.068 * W))
    dot_y = int(0.28 * H)
    d.ellipse([cx - r_dot, dot_y - r_dot, cx + r_dot, dot_y + r_dot], fill=blue_fg)
    stem_w = max(2, int(0.095 * W))
    stem_top = int(0.41 * H)
    stem_bot = int(0.75 * H)
    d.rounded_rectangle([cx - stem_w // 2, stem_top, cx + stem_w // 2, stem_bot], radius=stem_w // 2, fill=blue_fg)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_cancel_circle_icon(size=(24, 24)):
    """Ícone de círculo vermelho coral com 'X' branco."""
    scale = 8
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([0, 0, W - 1, H - 1], fill=(239, 83, 80, 255))
    cx, cy = W // 2, H // 2
    r = int(0.26 * W)
    lw = max(3, int(0.13 * W))
    d.line([(cx - r, cy - r), (cx + r, cy + r)], fill=(255, 255, 255, 255), width=lw)
    d.line([(cx - r, cy + r), (cx + r, cy - r)], fill=(255, 255, 255, 255), width=lw)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_edit_orc_icon(size=(22, 22)):
    """Ícone lápis azul 8x para 'Editar Orçamento'."""
    scale = 8
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (29, 78, 216, 255)
    d.ellipse([0, 0, W - 1, H - 1], fill=(219, 234, 254, 255))
    lw = max(2, int(0.11 * W))
    d.line([(int(0.30 * W), int(0.70 * H)), (int(0.68 * W), int(0.32 * H))], fill=col, width=lw)
    d.polygon([
        (int(0.24 * W), int(0.76 * H)),
        (int(0.28 * W), int(0.58 * H)),
        (int(0.42 * W), int(0.72 * H)),
    ], fill=col)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_convert_sale_icon(size=(22, 22)):
    """Ícone círculo verde com check branco 8x para 'Registrar como Venda'."""
    scale = 8
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([0, 0, W - 1, H - 1], fill=(22, 163, 74, 255))
    lw = max(3, int(0.12 * W))
    d.line(
        [(int(0.27 * W), int(0.52 * H)), (int(0.44 * W), int(0.69 * H)), (int(0.74 * W), int(0.34 * H))],
        fill=(255, 255, 255, 255),
        width=lw,
    )
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


# ─────────────────────────────────────────────────────────────────────────────
# Helper Win32 Owner (mantém modal e scrim acoplados à janela pai)
# ─────────────────────────────────────────────────────────────────────────────

def _set_win32_owner(child_window, parent_window):
    """
    Define a janela pai como proprietária (owner) Win32 da janela filha.
    No Windows, janelas com overrideredirect(True) perdem o vínculo de owner.
    """
    try:
        if sys.platform != "win32":
            return
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32

        def _get_hwnd(w):
            w.update_idletasks()
            hwnd = w.winfo_id()
            root_hwnd = u32.GetAncestor(hwnd, 2)  # GA_ROOT = 2
            if root_hwnd:
                return root_hwnd
            p = u32.GetParent(hwnd)
            while p:
                hwnd = p
                p = u32.GetParent(hwnd)
            return hwnd

        p_hwnd = _get_hwnd(parent_window)
        c_hwnd = _get_hwnd(child_window)
        if not p_hwnd or not c_hwnd:
            return

        GWLP_HWNDPARENT = -8
        set_long = getattr(u32, "SetWindowLongPtrW", u32.SetWindowLongW)
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_long.restype = ctypes.c_ssize_t
        set_long(c_hwnd, GWLP_HWNDPARENT, p_hwnd)
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────────────────────
# CalendarPopup — Calendário dropdown fiel à imagem de referência
# ─────────────────────────────────────────────────────────────────────────────

class CalendarPopup:
    """
    Popup de calendário mensal — 100% fiel à imagem de referência e com nitidez máxima:
    - Chevrons vetoriais supersampleados 4x (< e >)
    - Grade única com alinhamento matemático perfeito entre D S T Q Q S S e os números
    - Hoje circulado com badge suave antialiased 4x em azul celeste (#64B5F6) e número #1976D2
    - Números nítidos em alta definição (ClearType, sem blur subpixel)
    - Hover suave #F0F0F0 nos dias
    """

    _MONTHS_PT = [
        "janeiro", "fevereiro", "março", "abril", "maio", "junho",
        "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
    ]
    _DAYS_PT = ["D", "S", "T", "Q", "Q", "S", "S"]

    # Dimensões da grade
    CELL_W   = 28   # largura por célula
    CELL_H   = 26   # altura por célula
    H_PAD    = 10   # padding horizontal
    HDR_H    = 38   # altura do cabeçalho mês/ano

    def __init__(self, parent, entry_widget, anchor_widget, on_select=None):
        self._parent       = parent.winfo_toplevel()
        self._entry        = entry_widget
        self._anchor       = anchor_widget          # widget onde o popup se ancora
        self._on_select    = on_select or (lambda d: None)
        self._is_closed    = False

        today = datetime.date.today()
        self._year  = today.year
        self._month = today.month
        self._today = today

        # Ícones vetoriais de navegação
        self._img_prev = _make_calendar_chevron("left", (8, 12), color=(97, 97, 97, 255))
        self._img_next = _make_calendar_chevron("right", (8, 12), color=(97, 97, 97, 255))

        # Janela sem decoração — criada oculta para evitar flash em (0,0)
        self.top = tk.Toplevel(self._parent)
        self.top.withdraw()
        self.top.overrideredirect(True)
        self.top.configure(bg="#D6D6D6")          # borda externa fina 1px
        _set_win32_owner(self.top, self._parent)

        # Frame interno branco
        self._inner = tk.Frame(self.top, bg="#FFFFFF")
        self._inner.pack(fill="both", expand=True, padx=1, pady=1)

        self._build_ui()
        self._position_popup()

        self.top.deiconify()
        self.top.lift()
        self.top.focus_force()

        self.top.bind("<Escape>", lambda _: (self.close(), "break")[1])

        # Detectar clique fora do popup com delay (evita fechar no mesmo clique que abriu)
        self._outside_binding = None
        self.top.after(150, self._start_outside_detection)

    # ── Posicionamento ────────────────────────────────────────────────────────

    def _popup_size(self):
        """Calcula (width, height) em pixels para o mês atual garantindo espaço total para todas as semanas."""
        import calendar
        num_days      = calendar.monthrange(self._year, self._month)[1]
        first_weekday = (datetime.date(self._year, self._month, 1).weekday() + 1) % 7
        rows = ((first_weekday + num_days - 1) // 7) + 1
        w = self.CELL_W * 7 + self.H_PAD * 2 + 2
        # HDR_H (38) + cabeçalhos dias semana (22px) + linhas de dias (rows * 28px) + margem inferior (22px)
        h = self.HDR_H + 22 + rows * (self.CELL_H + 2) + 22
        return w, h

    def _position_popup(self):
        self._parent.update_idletasks()
        self._anchor.update_idletasks()
        ax = self._anchor.winfo_rootx()
        ay = self._anchor.winfo_rooty()
        ah = self._anchor.winfo_height()
        w, h = self._popup_size()

        # Garante que a altura nunca corte a última linha de dias (29, 30, 31)
        self.top.update_idletasks()
        req_h = self.top.winfo_reqheight()
        if req_h > h:
            h = req_h + 10

        # Aparece abaixo e alinhado à direita do ícone
        x = ax - w + self._anchor.winfo_width() + 2
        y = ay + ah + 4
        sw = self._parent.winfo_screenwidth()
        sh = self._parent.winfo_screenheight()
        x = max(0, min(x, sw - w))
        y = max(0, min(y, sh - h))
        self.top.geometry(f"{w}x{h}+{x}+{y}")

    # ── Build UI ──────────────────────────────────────────────────────────────

    def _build_ui(self):
        for w in self._inner.winfo_children():
            w.destroy()

        # ── Cabeçalho: < mês de ano > ─────────────────────────────────────────
        hdr = tk.Frame(self._inner, bg="#FFFFFF", height=self.HDR_H)
        hdr.pack(fill="x", padx=self.H_PAD)
        hdr.pack_propagate(False)

        btn_prev = ctk.CTkLabel(
            hdr, image=self._img_prev, text="",
            width=24, height=24, fg_color="transparent", cursor="hand2"
        )
        btn_prev.pack(side="left")
        btn_prev.bind("<Button-1>", lambda _: self._navigate(-1))

        mes_ano = f"{self._MONTHS_PT[self._month - 1]} de {self._year}"
        lbl_mes = tk.Label(
            hdr, text=mes_ano, font=("Segoe UI", 11, "bold"),
            fg="#616161", bg="#FFFFFF"
        )
        lbl_mes.pack(side="left", expand=True)

        btn_next = ctk.CTkLabel(
            hdr, image=self._img_next, text="",
            width=24, height=24, fg_color="transparent", cursor="hand2"
        )
        btn_next.pack(side="right")
        btn_next.bind("<Button-1>", lambda _: self._navigate(+1))

        # ── Grade Única: Linha 0 = Dias da semana, Linhas 1..6 = Dias do mês ──
        self._grid = tk.Frame(self._inner, bg="#FFFFFF")
        self._grid.pack(fill="both", expand=True, padx=self.H_PAD, pady=(0, 6))

        for c in range(7):
            self._grid.grid_columnconfigure(c, minsize=self.CELL_W, weight=1)

        # Linha 0: Cabeçalhos D S T Q Q S S (cinza claro suave #9E9E9E)
        for col_idx, d_name in enumerate(self._DAYS_PT):
            lbl_d = tk.Label(
                self._grid, text=d_name, font=("Segoe UI", 10),
                fg="#9E9E9E", bg="#FFFFFF", anchor="center", height=1
            )
            lbl_d.grid(row=0, column=col_idx, sticky="nsew", pady=(0, 4))

        # Linhas 1..N: Dias do mês
        import calendar
        first_weekday = (datetime.date(self._year, self._month, 1).weekday() + 1) % 7
        num_days      = calendar.monthrange(self._year, self._month)[1]

        col, row = first_weekday, 1
        for day in range(1, num_days + 1):
            self._make_day_cell(day, row, col)
            col += 1
            if col == 7:
                col = 0
                row += 1

    def _make_day_cell(self, day: int, row: int, col: int):
        is_today = (day == self._today.day and
                    self._month == self._today.month and
                    self._year == self._today.year)

        cell = tk.Frame(self._grid, bg="#FFFFFF",
                        width=self.CELL_W, height=self.CELL_H)
        cell.grid(row=row, column=col, sticky="nsew", padx=1, pady=1)
        cell.grid_propagate(False)

        if is_today:
            # Badge circular com antialiasing 4x via PIL
            img_today = _make_today_badge_image(
                size=(24, 24), text=str(day),
                bg_color=(255, 255, 255, 0),
                border_color=(100, 181, 246, 255),
                text_color=(25, 118, 210, 255)
            )
            img_today_hover = _make_today_badge_image(
                size=(24, 24), text=str(day),
                bg_color=(227, 242, 253, 255),
                border_color=(66, 165, 245, 255),
                text_color=(21, 101, 192, 255)
            )
            lbl = ctk.CTkLabel(
                cell, image=img_today, text="",
                width=self.CELL_W, height=self.CELL_H,
                fg_color="transparent", cursor="hand2"
            )
            lbl.pack(fill="both", expand=True)
            lbl.bind("<Button-1>", lambda e, d=day: self._select_day(d))
            lbl.bind("<Enter>",    lambda e, l=lbl, img=img_today_hover: l.configure(image=img))
            lbl.bind("<Leave>",    lambda e, l=lbl, img=img_today: l.configure(image=img))
        else:
            # Letras em cinza claro (#757575) fiel à imagem de referência
            lbl = tk.Label(
                cell, text=str(day), font=("Segoe UI", 11),
                fg="#757575", bg="#FFFFFF", cursor="hand2", anchor="center"
            )
            lbl.pack(fill="both", expand=True)

            def _on_enter(e, l=lbl, c=cell):
                l.configure(bg="#F0F0F0", fg="#424242")
                c.configure(bg="#F0F0F0")

            def _on_leave(e, l=lbl, c=cell):
                l.configure(bg="#FFFFFF", fg="#757575")
                c.configure(bg="#FFFFFF")

            lbl.bind("<Enter>",    _on_enter)
            lbl.bind("<Leave>",    _on_leave)
            lbl.bind("<Button-1>", lambda e, d=day: self._select_day(d))
            cell.bind("<Button-1>", lambda e, d=day: self._select_day(d))

    # ── Navegação ─────────────────────────────────────────────────────────────

    def _navigate(self, delta: int):
        m = self._month + delta
        y = self._year
        while m > 12:
            m -= 12
            y += 1
        while m < 1:
            m += 12
            y -= 1
        self._month = m
        self._year  = y
        self._build_ui()
        self._position_popup()

    # ── Seleção ───────────────────────────────────────────────────────────────

    def _select_day(self, day: int):
        date = datetime.date(self._year, self._month, day)
        date_str = date.strftime("%d/%m/%Y")
        self._entry.delete(0, "end")
        self._entry.insert(0, date_str)
        self._entry.configure(fg="#212121")
        self._on_select(date)
        self.close()

    # ── Fechar ────────────────────────────────────────────────────────────────

    def _start_outside_detection(self):
        """Ativa detecção de clique fora do popup (com delay para ignorar o clique de abertura)."""
        if self._is_closed:
            return
        self._outside_binding = self._parent.bind("<Button-1>", self._on_outside_click, add="+")

    def _on_outside_click(self, event):
        if self._is_closed:
            self._remove_outside_binding()
            return
        try:
            px = self.top.winfo_rootx()
            py = self.top.winfo_rooty()
            pw = self.top.winfo_width()
            ph = self.top.winfo_height()
            # Clique dentro do popup — não fecha
            if px <= event.x_root <= px + pw and py <= event.y_root <= py + ph:
                return
        except Exception:
            pass
        self.close()

    def _remove_outside_binding(self):
        try:
            if self._outside_binding:
                self._parent.unbind("<Button-1>", self._outside_binding)
                self._outside_binding = None
        except Exception:
            pass

    def close(self):
        if self._is_closed:
            return
        self._is_closed = True
        self._remove_outside_binding()
        try:
            self.top.destroy()
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────────────────────
# Popup Modal de Ações da Venda (padrão creme arredondado com pill Fechar)
# ─────────────────────────────────────────────────────────────────────────────

class AcoesVendaPopup:
    """
    Popup Modal de Ações da Venda:
    - Centralizado sobre o PDV com sombra suave, cantos arredondados e scrim (alpha 0.45)
    - Cabeçalho creme (#FAF8F4): 'Ações Venda Nº {numero}' + botão pill 'Fechar'
    - Corpo creme (#FAF8F4): opções com ícone, texto colorido, atalho à direita e hover suave
    - Rodapé (#ECE8DF): 'CANCELAR (ESC)'
    """
    WIDTH = 420
    HEIGHT = 290
    RADIUS = 14

    def __init__(self, parent, venda: dict, on_action=None):
        self._parent = parent.winfo_toplevel()
        self.venda = venda
        self.on_action = on_action or (lambda action, v: None)
        self._is_closed = False

        # 1. Scrim (fundo escurecido semi-transparente sobre o PDV)
        self._scrim = tk.Toplevel(self._parent)
        self._scrim.withdraw()
        self._scrim.overrideredirect(True)
        self._scrim.configure(bg="#000000")
        self._scrim.attributes("-alpha", 0.42)
        self._update_scrim_geometry()
        _set_win32_owner(self._scrim, self._parent)
        self._scrim.bind("<Button-1>", lambda _: self.close())

        # 2. Janela do Popup Modal e Sombra suave por camadas
        self.top = tk.Toplevel(self._parent)
        self.top.withdraw()
        self.top.overrideredirect(True)
        self.top.configure(bg="#DDD8CE")
        _set_win32_owner(self.top, self._parent)
        self._sh_mgr = _LayeredPopupShadow(self.top, self._parent)

        self._build_ui()

        rx, ry = self._center_popup()
        self.top.update_idletasks()
        _clip_popup_rounded(self.top, self.WIDTH, self.HEIGHT, radius=self.RADIUS)
        self._scrim.deiconify()
        self._sh_mgr.update(rx, ry, self.WIDTH, self.HEIGHT, radius=self.RADIUS)
        self.top.deiconify()
        self._raise_stack()

        self.top.focus_force()

        self._resize_binding = self._parent.bind("<Configure>", self._on_parent_configure, add="+")
        self._bind_shortcuts()

    def _raise_stack(self):
        try:
            self._scrim.lift(self._parent)
            if self._sh_mgr._sh_win is not None and self._sh_mgr._sh_win.winfo_exists():
                self._sh_mgr._sh_win.lift(self._scrim)
                self.top.lift(self._sh_mgr._sh_win)
            else:
                self.top.lift(self._scrim)
        except Exception:
            pass

    def _bind_shortcuts(self):
        self.top.bind("<Escape>", lambda _: (self.close(), "break")[1])
        self.top.bind("<Key-1>", lambda _: self._exec_action("gerar_nota"))
        self.top.bind("<KP_1>",  lambda _: self._exec_action("gerar_nota"))
        self.top.bind("<Key-2>", lambda _: self._exec_action("detalhes"))
        self.top.bind("<KP_2>",  lambda _: self._exec_action("detalhes"))
        self.top.bind("<Key-3>", lambda _: self._exec_action("cancelar"))
        self.top.bind("<KP_3>",  lambda _: self._exec_action("cancelar"))

    def _update_scrim_geometry(self):
        self._parent.update_idletasks()
        rx = self._parent.winfo_rootx()
        ry = self._parent.winfo_rooty()
        rw = self._parent.winfo_width()
        rh = self._parent.winfo_height()
        self._scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")

    def _center_popup(self):
        self._parent.update_idletasks()
        rx = self._parent.winfo_rootx()
        ry = self._parent.winfo_rooty()
        rw = self._parent.winfo_width()
        rh = self._parent.winfo_height()
        x = rx + (rw - self.WIDTH) // 2
        y = ry + (rh - self.HEIGHT) // 2
        self.top.geometry(f"{self.WIDTH}x{self.HEIGHT}+{x}+{y}")
        return x, y

    def _on_parent_configure(self, event=None):
        if self._is_closed:
            return
        try:
            self._update_scrim_geometry()
            x, y = self._center_popup()
            self._sh_mgr.update(x, y, self.WIDTH, self.HEIGHT, radius=self.RADIUS)
            self._raise_stack()
        except Exception:
            pass

    def winfo_exists(self):
        return not self._is_closed and hasattr(self, "top") and self.top.winfo_exists()

    def _get_header_title(self) -> str:
        num_venda = self.venda.get("numero", 1)
        return f"Ações Venda Nº {num_venda}"

    def _get_options(self):
        self._img_nota   = _make_gerar_nota_icon((20, 24))
        self._img_info   = _make_info_circle_icon((24, 24))
        self._img_cancel = _make_cancel_circle_icon((22, 22))
        return [
            ("Gerar Nota",        self._img_nota,   "(1)", "gerar_nota", "#1D63B8"),
            ("Detalhes da venda", self._img_info,   "(2)", "detalhes",   "#1D63B8"),
            ("Cancelar",          self._img_cancel, "(3)", "cancelar",   "#88131B"),
        ]

    def _build_ui(self):
        BG_CARD = "#FAF8F4"
        DIVIDER = "#E6E2D8"
        FTR_BG  = "#EDEAE1"
        FTR_HOV = "#E4E0D4"
        ROW_HOV = "#F0EDE4"
        TEXT_DARK = "#0F172A"

        inner = tk.Frame(self.top, bg=BG_CARD)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── Cabeçalho ──────────────────────────────────────────────────────────
        header = tk.Frame(inner, bg=BG_CARD, height=62)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        tk.Label(
            header,
            text=self._get_header_title(),
            font=_get_font(12.5, "bold"),
            fg=TEXT_DARK,
            bg=BG_CARD,
            bd=0,
        ).pack(side="left", padx=(22, 0))

        close_cv = tk.Canvas(header, width=64, height=38, bg=BG_CARD, bd=0, highlightthickness=0, cursor="hand2")
        close_cv.pack(side="right", padx=20)
        close_n = _make_box_img(64, 34, 9, _hex_to_rgba(BG_CARD), _hex_to_rgba("#D6D1C6"), 1.0, master=close_cv)
        close_h = _make_box_img(64, 34, 9, _hex_to_rgba("#EFECE3"), _hex_to_rgba("#B8B3A8"), 1.0, master=close_cv)
        close_cv._refs = (close_norm := close_n, close_hov := close_h)
        close_st = {"hov": False, "dy": 0, "target": 0, "job": None}

        def _render_close():
            close_cv.delete("all")
            cy_c = 19 + close_st["dy"]
            close_cv.create_image(32, cy_c, image=close_hov if close_st["hov"] else close_norm, anchor="center")
            close_cv.create_text(32, cy_c, text="Fechar", font=_get_font(9.2, "bold"), fill=TEXT_DARK, anchor="center")

        def _step_close():
            if close_st["job"] is not None:
                try:
                    close_cv.after_cancel(close_st["job"])
                except Exception:
                    pass
                close_st["job"] = None
            if not close_cv.winfo_exists():
                return
            diff = close_st["target"] - close_st["dy"]
            if diff == 0:
                _render_close()
                return
            close_st["dy"] += -1 if diff < 0 else 1
            _render_close()
            if close_st["dy"] != close_st["target"]:
                close_st["job"] = close_cv.after(14, _step_close)

        _render_close()
        close_cv.bind("<Enter>", lambda _e: (close_st.__setitem__("hov", True), close_st.__setitem__("target", -2), _step_close()))
        close_cv.bind("<Leave>", lambda _e: (close_st.__setitem__("hov", False), close_st.__setitem__("target", 0), _step_close()))
        close_cv.bind("<Button-1>", lambda _e: self.close())

        # Divisor sob o cabeçalho
        tk.Frame(inner, bg=DIVIDER, height=1).pack(fill="x")

        # ── Rodapé ─────────────────────────────────────────────────────────────
        footer = tk.Frame(inner, bg=FTR_BG, height=48, cursor="hand2")
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)

        tk.Frame(inner, bg=DIVIDER, height=1).pack(side="bottom", fill="x")

        lbl_cancel = tk.Label(
            footer,
            text="CANCELAR (ESC)",
            font=_get_font(10.0, "bold"),
            fg="#0B1B33",
            bg=FTR_BG,
            cursor="hand2",
            bd=0,
        )
        lbl_cancel.pack(fill="both", expand=True)

        for w in (footer, lbl_cancel):
            w.bind("<Button-1>", lambda _: self.close())
            w.bind("<Enter>", lambda _: (footer.configure(bg=FTR_HOV), lbl_cancel.configure(bg=FTR_HOV)))
            w.bind("<Leave>", lambda _: (footer.configure(bg=FTR_BG), lbl_cancel.configure(bg=FTR_BG)))

        # ── Corpo: Opções ──────────────────────────────────────────────────────
        body = tk.Frame(inner, bg=BG_CARD)
        body.pack(fill="both", expand=True, pady=(8, 8))

        for text, img, shortcut, act_key, fg_color in self._get_options():
            row_opt = tk.Frame(body, bg=BG_CARD, height=50, cursor="hand2")
            row_opt.pack(fill="x")
            row_opt.pack_propagate(False)

            row_in = tk.Frame(row_opt, bg=BG_CARD, cursor="hand2")
            row_in.place(x=0, y=0, relwidth=1.0, relheight=1.0)

            lbl_ic = ctk.CTkLabel(
                row_in,
                image=img,
                text="",
                width=28,
                height=28,
                fg_color="transparent",
                cursor="hand2",
            )
            lbl_ic.pack(side="left", padx=(24, 14))

            lbl_txt = tk.Label(
                row_in,
                text=text,
                font=_get_font(11.5),
                fg=fg_color,
                bg=BG_CARD,
                cursor="hand2",
                anchor="w",
                bd=0,
            )
            lbl_txt.pack(side="left", fill="both", expand=True)

            lbl_sc = tk.Label(
                row_in,
                text=shortcut,
                font=_get_font(10.5),
                fg="#475569",
                bg=BG_CARD,
                cursor="hand2",
                bd=0,
            )
            lbl_sc.pack(side="right", padx=(0, 24))

            handler = lambda a=act_key: self._exec_action(a)
            hover_widgets = (row_opt, row_in, lbl_txt, lbl_sc)
            row_st = {"dy": 0, "target": 0, "job": None}

            def _step_row(ri=row_in, st=row_st):
                if st["job"] is not None:
                    try:
                        ri.after_cancel(st["job"])
                    except Exception:
                        pass
                    st["job"] = None
                if not ri.winfo_exists():
                    return
                diff = st["target"] - st["dy"]
                if diff == 0:
                    return
                st["dy"] += -1 if diff < 0 else 1
                ri.place_configure(y=st["dy"])
                if st["dy"] != st["target"]:
                    st["job"] = ri.after(14, lambda: _step_row(ri, st))

            def _on_enter(_e, ws=hover_widgets, ic=lbl_ic, st=row_st, ri=row_in):
                for w in ws:
                    w.configure(bg=ROW_HOV)
                try:
                    ic.configure(fg_color=ROW_HOV)
                except Exception:
                    pass
                st["target"] = -2
                _step_row(ri, st)

            def _on_leave(_e, ws=hover_widgets, ic=lbl_ic, st=row_st, ri=row_in):
                for w in ws:
                    w.configure(bg=BG_CARD)
                try:
                    ic.configure(fg_color="transparent")
                except Exception:
                    pass
                st["target"] = 0
                _step_row(ri, st)

            for w in (row_opt, row_in, lbl_ic, lbl_txt, lbl_sc):
                w.bind("<Enter>", _on_enter)
                w.bind("<Leave>", _on_leave)
                w.bind("<Button-1>", lambda _, h=handler: h())

    def _exec_action(self, action: str):
        if action == "cancelar":
            if bool(self.venda.get("cancelada") or self.venda.get("status") == "Cancelada"):
                self.close()
                self.on_action("ja_cancelada", self.venda)
                return

            venda_ref = self.venda
            parent_ref = self._parent
            on_action_ref = self.on_action
            self.close()

            ConfirmarCancelamentoPopup(
                parent=parent_ref,
                venda=venda_ref,
                on_confirm=lambda: on_action_ref("cancelar", venda_ref),
                over_window=None,
            )
            return

        self.close()
        self.on_action(action, self.venda)

    def close(self):
        if self._is_closed:
            return
        self._is_closed = True
        try:
            if hasattr(self, "_resize_binding") and self._resize_binding:
                self._parent.unbind("<Configure>", self._resize_binding)
        except Exception:
            pass
        try:
            if hasattr(self, "_sh_mgr") and self._sh_mgr:
                self._sh_mgr.destroy()
        except Exception:
            pass
        try:
            self.top.destroy()
        except Exception:
            pass
        try:
            self._scrim.destroy()
        except Exception:
            pass


class AcoesOrcamentoPopup(AcoesVendaPopup):
    """
    Popup Modal de Ações para Orçamento:
    - Editar Orçamento (1): reabre no Balcão para ajustes
    - Registrar como Venda (2): abre Balcão no Pagamento (À Vista / A Prazo)
    - Detalhes do Orçamento (3): abre modal de detalhes
    - Gerar Nota (4): exibe e imprime Nota de Orçamento
    - Cancelar Orçamento (5): cancela após confirmação
    """
    WIDTH = 430
    HEIGHT = 392

    def _bind_shortcuts(self):
        self.top.bind("<Escape>", lambda _: (self.close(), "break")[1])
        self.top.bind("<Key-1>", lambda _: self._exec_action("editar_orcamento"))
        self.top.bind("<KP_1>",  lambda _: self._exec_action("editar_orcamento"))
        self.top.bind("<Key-2>", lambda _: self._exec_action("registrar_venda_orcamento"))
        self.top.bind("<KP_2>",  lambda _: self._exec_action("registrar_venda_orcamento"))
        self.top.bind("<Key-3>", lambda _: self._exec_action("detalhes"))
        self.top.bind("<KP_3>",  lambda _: self._exec_action("detalhes"))
        self.top.bind("<Key-4>", lambda _: self._exec_action("gerar_nota"))
        self.top.bind("<KP_4>",  lambda _: self._exec_action("gerar_nota"))
        self.top.bind("<Key-5>", lambda _: self._exec_action("cancelar"))
        self.top.bind("<KP_5>",  lambda _: self._exec_action("cancelar"))

    def _get_header_title(self) -> str:
        num_orc = self.venda.get("numero", "—")
        return f"Ações Orçamento Nº {num_orc}"

    def _get_options(self):
        self._img_edit = _make_edit_orc_icon((22, 22))
        self._img_conv = _make_convert_sale_icon((22, 22))
        self._img_info = _make_info_circle_icon((24, 24))
        self._img_nota = _make_gerar_nota_icon((20, 24))
        self._img_cancel = _make_cancel_circle_icon((22, 22))
        return [
            ("Editar Orçamento",         self._img_edit,   "(1)", "editar_orcamento",          "#1D63B8"),
            ("Registrar como Venda",     self._img_conv,   "(2)", "registrar_venda_orcamento", "#1D63B8"),
            ("Detalhes do Orçamento",    self._img_info,   "(3)", "detalhes",                  "#1D63B8"),
            ("Gerar Nota",               self._img_nota,   "(4)", "gerar_nota",                "#1D63B8"),
            ("Cancelar Orçamento",       self._img_cancel, "(5)", "cancelar",                  "#88131B"),
        ]


class AcoesVendaCanceladaPopup(AcoesVendaPopup):
    """
    Popup de Ações para Venda já Cancelada:
    - Apenas 2 opções: Detalhes da venda (1) e Cancelar (2)
    """
    WIDTH  = 420
    HEIGHT = 240

    def _bind_shortcuts(self):
        self.top.bind("<Escape>", lambda _: (self.close(), "break")[1])
        self.top.bind("<Key-1>",  lambda _: self._exec_action("detalhes"))
        self.top.bind("<KP_1>",   lambda _: self._exec_action("detalhes"))
        self.top.bind("<Key-2>",  lambda _: self._exec_action("cancelar"))
        self.top.bind("<KP_2>",   lambda _: self._exec_action("cancelar"))

    def _get_options(self):
        self._img_info   = _make_info_circle_icon((24, 24))
        self._img_cancel = _make_cancel_circle_icon((22, 22))
        return [
            ("Detalhes da venda", self._img_info,   "(1)", "detalhes", "#1D63B8"),
            ("Cancelar",          self._img_cancel, "(2)", "cancelar", "#94A3B8"),
        ]

    def _exec_action(self, action: str):
        if action == "cancelar":
            self.close()
            self.on_action("ja_cancelada", self.venda)
            return
        self.close()
        self.on_action(action, self.venda)


class ConfirmarCancelamentoPopup:
    """Popup Modal moderno de Confirmação de Cancelamento (Pães Carioca)."""
    WIDTH = 430
    HEIGHT = 178
    RADIUS = 14

    def __init__(self, parent, venda: dict, on_confirm=None, on_close=None, over_window=None):
        self._parent = parent.winfo_toplevel()
        self._over_window = over_window
        self.venda = venda
        self.on_confirm = on_confirm
        self.on_close = on_close
        self._is_closed = False

        self._scrim = tk.Toplevel(self._parent)
        self._scrim.withdraw()
        self._scrim.overrideredirect(True)
        self._scrim.configure(bg="#000000")
        self._scrim.attributes("-alpha", 0.42)
        self._update_scrim_geometry()
        _set_win32_owner(self._scrim, self._parent)
        self._scrim.bind("<Button-1>", lambda _: self.close())

        self.top = tk.Toplevel(self._parent)
        self.top.withdraw()
        self.top.overrideredirect(True)
        self.top.configure(bg="#DDD8CE")
        _set_win32_owner(self.top, self._parent)
        self._sh_mgr = _LayeredPopupShadow(self.top, self._parent)

        self._build_ui()

        rx, ry = self._center_popup()
        self.top.update_idletasks()
        _clip_popup_rounded(self.top, self.WIDTH, self.HEIGHT, radius=self.RADIUS)
        self._scrim.deiconify()
        self._sh_mgr.update(rx, ry, self.WIDTH, self.HEIGHT, radius=self.RADIUS)
        self.top.deiconify()

        self._scrim.lift(self._over_window if self._over_window else self._parent)
        if self._sh_mgr._sh_win is not None and self._sh_mgr._sh_win.winfo_exists():
            self._sh_mgr._sh_win.lift(self._scrim)
            self.top.lift(self._sh_mgr._sh_win)
        else:
            self.top.lift(self._scrim)

        self.top.focus_force()
        try:
            self.top.grab_set()
        except Exception:
            pass

        self._resize_binding = self._parent.bind("<Configure>", self._on_parent_configure, add="+")
        self.top.bind("<Escape>", lambda _: (self.close(), "break")[1])
        self.top.bind("<Return>", lambda _: self._confirm())
        self.top.bind("<KP_Enter>", lambda _: self._confirm())

    def _update_scrim_geometry(self):
        self._parent.update_idletasks()
        rx = self._parent.winfo_rootx()
        ry = self._parent.winfo_rooty()
        rw = self._parent.winfo_width()
        rh = self._parent.winfo_height()
        self._scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")

    def _center_popup(self):
        self._parent.update_idletasks()
        rx = self._parent.winfo_rootx()
        ry = self._parent.winfo_rooty()
        rw = self._parent.winfo_width()
        rh = self._parent.winfo_height()
        x = max(0, rx + (rw - self.WIDTH) // 2)
        y = max(0, ry + (rh - self.HEIGHT) // 2)
        self.top.geometry(f"{self.WIDTH}x{self.HEIGHT}+{x}+{y}")
        return x, y

    def _on_parent_configure(self, event):
        if event.widget == self._parent and not self._is_closed:
            self._update_scrim_geometry()
            rx, ry = self._center_popup()
            self._sh_mgr.update(rx, ry, self.WIDTH, self.HEIGHT, radius=self.RADIUS)

    def _build_ui(self):
        BG_CARD = "#FAF8F4"
        DIVIDER = "#E6E1D6"
        inner = tk.Frame(self.top, bg=BG_CARD)
        inner.pack(fill="both", expand=True)

        hdr = tk.Frame(inner, bg=BG_CARD, height=54)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)

        is_orc = is_orcamento_record(self.venda)
        num_v = self.venda.get("numero", "—")
        tit = f"Cancelar {'Orçamento' if is_orc else 'Venda'} Nº {num_v}"
        tk.Label(
            hdr, text=tit, font=_get_font(12, "bold"),
            fg="#0B1B33", bg=BG_CARD, anchor="w",
        ).pack(side="left", padx=22, pady=(4, 0))

        tk.Frame(inner, bg=DIVIDER, height=1).pack(side="top", fill="x")

        msg_frame = tk.Frame(inner, bg=BG_CARD)
        msg_frame.pack(side="top", fill="both", expand=True, padx=22, pady=12)
        msg_cancel = (
            "Você tem certeza que deseja cancelar este orçamento?"
            if is_orc else
            "Você tem certeza que deseja cancelar esta venda?"
        )
        tk.Label(
            msg_frame, text=msg_cancel, font=_get_font(10.5),
            fg="#334155", bg=BG_CARD, anchor="w", justify="left",
        ).pack(fill="both", expand=True)

        tk.Frame(inner, bg=DIVIDER, height=1).pack(side="top", fill="x")

        btn_row = tk.Frame(inner, bg="#EFECE3", height=54)
        btn_row.pack(side="bottom", fill="x")
        btn_row.pack_propagate(False)

        btn_cancel = tk.Frame(btn_row, bg="#EFECE3", cursor="hand2")
        btn_cancel.place(relx=0.0, rely=0.0, relwidth=0.5, relheight=1.0)
        lbl_cancel = tk.Label(
            btn_cancel, text="VOLTAR (ESC)", font=_get_font(9.8, "bold"),
            fg="#475569", bg="#EFECE3", cursor="hand2",
        )
        lbl_cancel.pack(fill="both", expand=True)
        for w in (btn_cancel, lbl_cancel):
            w.bind("<Enter>", lambda _e: (btn_cancel.configure(bg="#E5E1D6"), lbl_cancel.configure(bg="#E5E1D6", fg="#0B1B33")))
            w.bind("<Leave>", lambda _e: (btn_cancel.configure(bg="#EFECE3"), lbl_cancel.configure(bg="#EFECE3", fg="#475569")))
            w.bind("<Button-1>", lambda _: self.close())

        btn_sim = tk.Frame(btn_row, bg="#C62828", cursor="hand2")
        btn_sim.place(relx=0.5, rely=0.0, relwidth=0.5, relheight=1.0)
        lbl_sim = tk.Label(
            btn_sim, text="CONFIRMAR (ENTER)", font=_get_font(9.8, "bold"),
            fg="#FFFFFF", bg="#C62828", cursor="hand2",
        )
        lbl_sim.pack(fill="both", expand=True)
        for w in (btn_sim, lbl_sim):
            w.bind("<Enter>", lambda _e: (btn_sim.configure(bg="#B71C1C"), lbl_sim.configure(bg="#B71C1C")))
            w.bind("<Leave>", lambda _e: (btn_sim.configure(bg="#C62828"), lbl_sim.configure(bg="#C62828")))
            w.bind("<Button-1>", lambda _: self._confirm())

    def _confirm(self):
        if self._is_closed:
            return
        self.close()
        if callable(self.on_confirm):
            self.on_confirm()

    def close(self):
        if self._is_closed:
            return
        self._is_closed = True
        try:
            if hasattr(self, "_resize_binding") and self._resize_binding:
                self._parent.unbind("<Configure>", self._resize_binding)
        except Exception:
            pass
        try:
            self.top.grab_release()
        except Exception:
            pass
        try:
            if hasattr(self, "_sh_mgr") and self._sh_mgr:
                self._sh_mgr.destroy()
        except Exception:
            pass
        try:
            self.top.destroy()
        except Exception:
            pass
        try:
            self._scrim.destroy()
        except Exception:
            pass
        try:
            self._parent.focus_set()
        except Exception:
            pass
        if callable(self.on_close):
            self.on_close()


class ConfirmarZerarNumeracaoPopup:
    """
    Popup Modal de Confirmação para Zerar Numeração de Vendas:
    - Dimensões exatas: 400x132
    - Visual 100% fiel à imagem de referência ConnectPlug
    - Fundo escurecido semi-transparente (scrim alpha 0.40)
    - Mensagem à esquerda (2 linhas):
      'Você tem certeza que deseja zerar a numeração\ndas vendas?'
      Fonte: Segoe UI / Roboto tamanho 11, cor #333333
    - Linha divisória horizontal: 1px (#E0E0E0)
    - Dois botões inferiores divididos 50% / 50% (55px altura):
      * CANCELAR (ESC): fundo #F5F5F5, CANCELAR bold #333333, (ESC) normal #757575
      * SIM (ENTER): fundo #4CAF50, SIM bold #FFFFFF, (ENTER) normal #E8F5E9
    - Teclas de atalho:
      * ESC fecha sem zerar
      * ENTER / KP_Enter confirma e zera a numeração
      * Clique fora (no scrim) fecha
    """
    WIDTH = 400
    HEIGHT = 132

    def __init__(self, parent, on_confirm=None, on_close=None):
        self._parent = parent.winfo_toplevel()
        self.on_confirm = on_confirm
        self.on_close = on_close
        self._is_closed = False

        # 1. Scrim (fundo escurecido semi-transparente)
        self._scrim = tk.Toplevel(self._parent)
        self._scrim.attributes("-alpha", 0.40)
        self._scrim.configure(bg="#000000")
        self._scrim.overrideredirect(True)
        self._update_scrim_geometry()
        _set_win32_owner(self._scrim, self._parent)
        self._scrim.bind("<Button-1>", lambda _: self.close())

        # 2. Janela do Popup Modal (centralizada)
        self.top = tk.Toplevel(self._parent)
        self.top.overrideredirect(True)
        self.top.configure(bg="#E0E0E0")
        self._center_popup()
        _set_win32_owner(self.top, self._parent)

        # 3. Constrói interface interna
        self._build_ui()

        # 4. Ordenação
        self._scrim.lift(self._parent)
        self.top.lift(self._scrim)

        # 5. Foco e captura de teclado
        self.top.focus_force()
        try:
            self.top.grab_set()
        except Exception:
            pass

        self._resize_binding = self._parent.bind("<Configure>", self._on_parent_configure, add="+")

        # Atalhos
        self.top.bind("<Escape>", lambda _: (self.close(), "break")[1])
        self.top.bind("<Return>", lambda _: self._confirm())
        self.top.bind("<KP_Enter>", lambda _: self._confirm())

    def _update_scrim_geometry(self):
        self._parent.update_idletasks()
        rx = self._parent.winfo_rootx()
        ry = self._parent.winfo_rooty()
        rw = self._parent.winfo_width()
        rh = self._parent.winfo_height()
        self._scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")

    def _center_popup(self):
        self._parent.update_idletasks()
        rx = self._parent.winfo_rootx()
        ry = self._parent.winfo_rooty()
        rw = self._parent.winfo_width()
        rh = self._parent.winfo_height()
        x = rx + (rw - self.WIDTH) // 2
        y = ry + (rh - self.HEIGHT) // 2
        self.top.geometry(f"{self.WIDTH}x{self.HEIGHT}+{max(0, x)}+{max(0, y)}")

    def _on_parent_configure(self, event):
        if event.widget == self._parent and not self._is_closed:
            self._update_scrim_geometry()
            self._center_popup()

    def _build_ui(self):
        inner = tk.Frame(self.top, bg="#FFFFFF")
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── Área da Mensagem (76px) ──
        msg_frame = tk.Frame(inner, bg="#FFFFFF", height=75)
        msg_frame.pack(side="top", fill="x")
        msg_frame.pack_propagate(False)

        lbl_msg = tk.Label(
            msg_frame,
            text="Você tem certeza que deseja zerar a numeração\ndas vendas?",
            font=_get_font(11),
            fg="#333333",
            bg="#FFFFFF",
            justify="left",
            anchor="w",
        )
        lbl_msg.pack(anchor="w", padx=20, pady=(20, 0))

        # ── Divisória horizontal 1px ──
        div = tk.Frame(inner, bg="#E0E0E0", height=1)
        div.pack(side="top", fill="x")

        # ── Linha de Botões (55px) dividida 50% / 50% ──
        btn_row = tk.Frame(inner, bg="#FFFFFF", height=55)
        btn_row.pack(side="top", fill="both", expand=True)
        btn_row.pack_propagate(False)

        # Botão Esquerdo: CANCELAR (ESC)
        btn_cancel = tk.Frame(btn_row, bg="#F5F5F5", cursor="hand2")
        btn_cancel.place(relx=0.0, rely=0.0, relwidth=0.5, relheight=1.0)

        box_cancel = tk.Frame(btn_cancel, bg="#F5F5F5", cursor="hand2")
        box_cancel.place(relx=0.5, rely=0.5, anchor="center")

        lbl_c1 = tk.Label(
            box_cancel,
            text="CANCELAR",
            font=_get_font(10, "bold"),
            fg="#333333",
            bg="#F5F5F5",
            cursor="hand2",
        )
        lbl_c1.pack(side="left", padx=(0, 4))

        lbl_c2 = tk.Label(
            box_cancel,
            text="(ESC)",
            font=_get_font(9.5),
            fg="#757575",
            bg="#F5F5F5",
            cursor="hand2",
        )
        lbl_c2.pack(side="left")

        def _cancel_enter(_):
            for w in (btn_cancel, box_cancel, lbl_c1, lbl_c2):
                w.configure(bg="#EEEEEE")

        def _cancel_leave(_):
            for w in (btn_cancel, box_cancel, lbl_c1, lbl_c2):
                w.configure(bg="#F5F5F5")

        for w in (btn_cancel, box_cancel, lbl_c1, lbl_c2):
            w.bind("<Enter>", _cancel_enter)
            w.bind("<Leave>", _cancel_leave)
            w.bind("<Button-1>", lambda _: self.close())

        # Botão Direito: SIM (ENTER)
        btn_sim = tk.Frame(btn_row, bg="#4CAF50", cursor="hand2")
        btn_sim.place(relx=0.5, rely=0.0, relwidth=0.5, relheight=1.0)

        box_sim = tk.Frame(btn_sim, bg="#4CAF50", cursor="hand2")
        box_sim.place(relx=0.5, rely=0.5, anchor="center")

        lbl_s1 = tk.Label(
            box_sim,
            text="SIM",
            font=_get_font(10, "bold"),
            fg="#FFFFFF",
            bg="#4CAF50",
            cursor="hand2",
        )
        lbl_s1.pack(side="left", padx=(0, 4))

        lbl_s2 = tk.Label(
            box_sim,
            text="(ENTER)",
            font=_get_font(9.5),
            fg="#E8F5E9",
            bg="#4CAF50",
            cursor="hand2",
        )
        lbl_s2.pack(side="left")

        def _sim_enter(_):
            for w in (btn_sim, box_sim, lbl_s1, lbl_s2):
                w.configure(bg="#43A047")

        def _sim_leave(_):
            for w in (btn_sim, box_sim, lbl_s1, lbl_s2):
                w.configure(bg="#4CAF50")

        for w in (btn_sim, box_sim, lbl_s1, lbl_s2):
            w.bind("<Enter>", _sim_enter)
            w.bind("<Leave>", _sim_leave)
            w.bind("<Button-1>", lambda _: self._confirm())

    def _confirm(self):
        if self._is_closed:
            return
        self.close()
        if callable(self.on_confirm):
            self.on_confirm()

    def close(self):
        if self._is_closed:
            return
        self._is_closed = True
        try:
            if hasattr(self, "_resize_binding") and self._resize_binding:
                self._parent.unbind("<Configure>", self._resize_binding)
        except Exception:
            pass
        try:
            self.top.grab_release()
        except Exception:
            pass
        try:
            self.top.destroy()
        except Exception:
            pass
        try:
            self._scrim.destroy()
        except Exception:
            pass
        try:
            self._parent.focus_set()
        except Exception:
            pass
        if callable(self.on_close):
            self.on_close()


# ─────────────────────────────────────────────────────────────────────────────
# Classe Principal: UltimasVendasPage
# ─────────────────────────────────────────────────────────────────────────────

# Paleta de cores — identica ao padrão atalhos.py / home.py
_C = {
    "bar_bg":     HEADER_STYLE["bg"],   # fundo padrão barra superior
    "bar_divider":HEADER_STYLE["divider"],   # divisores da barra superior
    "body_bg":    "#FFFFFF",   # fundo corpo
    "page_bg":    "#F6F4ED",   # fundo creme padrão das páginas atualizadas
    "header_bg":  "#FFFFFF",   # cabeçalho da tabela
    "header_fg":      "#757575",   # texto cabeçalho (cinza médio da foto)
    "row_even":       "#EEEEEE",   # linhas pares (0, 2, 4…) — fundo cinza claro (imagem 2)
    "row_odd":        "#FFFFFF",   # linhas ímpares (1, 3, 5…)  — fundo branco
    "row_hover_odd":  "#EEEEEE",   # hover sobre linha branca (fiel à imagem 1)
    "row_hover_even": "#E0E0E0",   # hover sobre linha cinza (destaque nítido)
    "row_div":        "#E0E0E0",   # divisor entre linhas
    "row_fg":         "#333333",   # texto das linhas (fiel à imagem)
    "row_num_fg":     "#212121",   # Número (bold) mais escuro (fiel à imagem)
    "row_canceled_bg":    "#EEEEEE",   # fundo da linha cancelada (cinza, fiel à imagem)
    "row_canceled_hover": "#E4E4E4",   # hover suave da linha cancelada
    "row_canceled_fg":    "#C8C8C8",   # texto da linha cancelada (cinza claro fiel à imagem)
    "row_canceled_kebab": "#BDBDBD",   # ícone 3 pontinhos na linha cancelada
    "back_fg":    "#1E293B",   # VOLTAR texto
    "shortcut_fg":"#64748B",   # (SHIFT + ESC) cor suave
    "blue":       "#1976D2",   # azul ações (seta, lupa, zerar)
    "blue_hover": "#1565C0",   # hover azul
    "filters_fg": "#475569",   # FILTROS texto
    "pag_fg":     "#718096",   # paginação contador
    "pag_btn_fg": "#94A3B8",   # VOLTAR / PRÓXIMO desabilitado
    "badge_border":"#FFA726",  # badge Pendente borda
    "badge_fg":   "#FB8C00",   # badge Pendente texto
    "empty_fg":   "#757575",   # mensagem "Sem dados para mostrar" (fiel à imagem)
}


class UltimasVendasPage(ctk.CTkFrame):
    """
    Página Últimas Vendas — estilo e tipografia 100% fieis ao padrão do app.
    """

    def __init__(self, parent, navigate_callback=None, app=None, **kwargs):
        super().__init__(parent, fg_color=_C["page_bg"], corner_radius=0, **kwargs)
        self._nav = navigate_callback or (lambda _: None)
        self._app = app
        self._active_modal = None
        self._active_scrim = None
        self._vendas = []
        self._filtered_vendas = []
        self._status_map = {}
        self._search_term = ""
        self._is_placeholder = True
        self._filter_date_de = None
        self._filter_date_ate = None
        self._filtros_open = False
        self._is_placeholder_de = True
        self._is_placeholder_ate = True
        self._page_idx = 0
        self._per_page = 10
        self._hover_row = None
        self._hover_kebab = None
        self._kebab_dy = 0
        self._kebab_anim_job = None
        self._box_cache = {}
        self._tbl_hits = []
        self._pag_hits = []

        # Ícones vetoriais
        self._img_chevron  = _make_chevron_left((10, 14))
        self._img_search   = _make_search_icon((15, 15))
        self._img_filter   = _make_filter_icon((15, 13))
        self._ico_filter_tk       = _make_filter_icon((15, 13), color=(71, 85, 105, 255), master=self, return_tk=True)
        self._ico_filter_hover_tk = _make_filter_icon((15, 13), color=(25, 118, 210, 255), master=self, return_tk=True)
        self._ico_kebab_tk        = _make_kebab_icon((14, 18), color=(71, 85, 105, 255), master=self, return_tk=True)
        self._ico_kebab_hover_tk  = _make_kebab_icon((14, 18), color=(25, 118, 210, 255), master=self, return_tk=True)
        self._ico_kebab_muted_tk  = _make_kebab_icon((14, 18), color=(148, 163, 184, 255), master=self, return_tk=True)
        self._img_calendar     = _make_calendar_icon((16, 16))
        self._img_pag_prev     = _make_calendar_chevron("left", (6, 10), color=(148, 163, 184, 255))
        self._img_pag_next     = _make_calendar_chevron("right", (6, 10), color=(148, 163, 184, 255))

        self._build_ui()
        self.refresh_vendas()

    # ── Construção da UI ──────────────────────────────────────────────────────

    def _build_ui(self):
        self._build_top_bar()
        self._build_filter_panel()
        self._build_table_card()

    def _build_top_bar(self):
        """Barra superior padrão (58px, #FFFFFF): VOLTAR · Buscar · FILTROS · ZERAR NUMERAÇÃO"""
        h_bg = HEADER_STYLE["bg"]
        bar = tk.Frame(self, bg=h_bg, height=HEADER_STYLE["height"])
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)

        # ── Botão < VOLTAR (SHIFT + ESC) padrão ───────────────────────────────
        self.btn_voltar = StandardBackButton(bar, command=self._on_voltar)
        self.btn_voltar.pack(side="left", fill="y")

        # ── Direita: ZERAR NUMERAÇÃO (hover mudança de cor + salto) ───────────
        hdr_h = HEADER_STYLE["height"]
        cv_zerar = tk.Canvas(
            bar, width=164, height=hdr_h, bg=h_bg, bd=0, highlightthickness=0, cursor="hand2",
        )
        cv_zerar.pack(side="right", fill="y")
        self._btn_zerar_cv = cv_zerar
        z_st = {"hov": False, "dy": 0, "target": 0, "job": None}

        def _render_zerar():
            cv_zerar.delete("all")
            fg = "#0D47A1" if z_st["hov"] else _C["blue"]
            cv_zerar.create_text(
                82, hdr_h / 2.0 + z_st["dy"],
                text="ZERAR NUMERAÇÃO",
                font=get_header_font(10.5, "bold"),
                fill=fg,
                anchor="center",
            )

        def _step_zerar():
            if z_st["job"] is not None:
                try:
                    cv_zerar.after_cancel(z_st["job"])
                except Exception:
                    pass
                z_st["job"] = None
            if not cv_zerar.winfo_exists():
                return
            diff = z_st["target"] - z_st["dy"]
            if diff == 0:
                _render_zerar()
                return
            z_st["dy"] += -1 if diff < 0 else 1
            _render_zerar()
            if z_st["dy"] != z_st["target"]:
                z_st["job"] = cv_zerar.after(14, _step_zerar)

        _render_zerar()
        cv_zerar.bind("<Button-1>", lambda _e: self._on_zerar_numeracao())
        cv_zerar.bind("<Enter>", lambda _e: (z_st.__setitem__("hov", True), z_st.__setitem__("target", -3), _step_zerar()))
        cv_zerar.bind("<Leave>", lambda _e: (z_st.__setitem__("hov", False), z_st.__setitem__("target", 0), _step_zerar()))

        # Divisor vertical 3
        tk.Frame(bar, bg=HEADER_STYLE["divider"], width=1).pack(side="right", fill="y", pady=12)

        # ── FILTROS (hover mudança de cor + salto) ─────────────────────────────
        cv_filt = tk.Canvas(
            bar, width=108, height=hdr_h, bg=h_bg, bd=0, highlightthickness=0, cursor="hand2",
        )
        cv_filt.pack(side="right", fill="y")
        self._btn_filtros_cv = cv_filt
        f_st = {"hov": False, "dy": 0, "target": 0, "job": None}

        def _render_filt():
            cv_filt.delete("all")
            fg = _C["blue"] if (f_st["hov"] or self._filtros_open) else _C["filters_fg"]
            ic = self._ico_filter_hover_tk if (f_st["hov"] or self._filtros_open) else self._ico_filter_tk
            cy_f = hdr_h / 2.0 + f_st["dy"]
            cv_filt.create_text(44, cy_f, text="FILTROS", font=get_header_font(10.5, "bold"), fill=fg, anchor="center")
            cv_filt.create_image(82, cy_f, image=ic, anchor="center")

        def _step_filt():
            if f_st["job"] is not None:
                try:
                    cv_filt.after_cancel(f_st["job"])
                except Exception:
                    pass
                f_st["job"] = None
            if not cv_filt.winfo_exists():
                return
            diff = f_st["target"] - f_st["dy"]
            if diff == 0:
                _render_filt()
                return
            f_st["dy"] += -1 if diff < 0 else 1
            _render_filt()
            if f_st["dy"] != f_st["target"]:
                f_st["job"] = cv_filt.after(14, _step_filt)

        self._render_filt_btn = _render_filt
        _render_filt()
        cv_filt.bind("<Button-1>", lambda _e: self._on_filtros())
        cv_filt.bind("<Enter>", lambda _e: (f_st.__setitem__("hov", True), f_st.__setitem__("target", -3), _step_filt()))
        cv_filt.bind("<Leave>", lambda _e: (f_st.__setitem__("hov", False), f_st.__setitem__("target", 0), _step_filt()))

        # Divisor vertical 2
        tk.Frame(bar, bg=HEADER_STYLE["divider"], width=1).pack(side="right", fill="y", pady=12)

        # ── Campo Buscar ──────────────────────────────────────────────────────
        search_wrap = tk.Frame(bar, bg=h_bg)
        search_wrap.pack(side="left", fill="both", expand=True, padx=18, pady=11)

        search_border = tk.Frame(search_wrap, bg=HEADER_STYLE["divider"], bd=0, height=36)
        search_border.pack(side="left", fill="x", expand=True)
        search_border.pack_propagate(False)

        search_inner = tk.Frame(search_border, bg="#FFFFFF", bd=0)
        search_inner.pack(fill="both", expand=True, padx=1, pady=1)

        lbl_lupa = ctk.CTkLabel(
            search_inner,
            image=self._img_search,
            text="",
            width=16,
            height=16,
            fg_color="transparent",
            cursor="hand2"
        )
        lbl_lupa.pack(side="right", padx=(4, 10))
        lbl_lupa.bind("<Button-1>", lambda _: self._entry_search.focus_set())

        self._entry_search = tk.Entry(
            search_inner,
            font=get_header_font(11),
            fg="#94A3B8",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            relief="flat",
            insertbackground=_C["blue"],
        )
        self._entry_search.pack(side="left", fill="both", expand=True, padx=(12, 4), pady=4)
        self._entry_search.insert(0, "Buscar")
        self._is_placeholder = True

        self._entry_search.bind("<FocusIn>", self._on_search_focus_in)
        self._entry_search.bind("<FocusOut>", self._on_search_focus_out)
        self._entry_search.bind("<KeyRelease>", self._on_search_key_release)
        self._entry_search.bind("<Escape>", self._on_search_escape)

        # Linha divisória inferior padrão da barra
        tk.Frame(self, bg=HEADER_STYLE["divider"], height=1).pack(side="top", fill="x")

    def _build_filter_panel(self):
        """Painel expansível de filtros avançados por período (100% fiel a media_1795280404288_e7187a0c.png)."""
        self._filter_panel = tk.Frame(self, bg="#FFFFFF", height=124)
        self._filter_panel.pack_propagate(False)

        # 1. Rótulo 'Período'
        lbl_periodo = tk.Label(
            self._filter_panel,
            text="Período",
            font=_get_font(11),
            fg="#757575",
            bg="#FFFFFF",
            anchor="w",
            bd=0,
        )
        lbl_periodo.place(relx=0.013, rely=0.10, anchor="nw")

        # 2. Campo 'De'
        frame_de = tk.Frame(self._filter_panel, bg="#FFFFFF")
        frame_de.place(relx=0.013, rely=0.36, relwidth=0.48, height=32)

        self._entry_de = tk.Entry(
            frame_de,
            font=_get_font(12),
            fg="#9E9E9E",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            relief="flat",
            insertbackground=_C["blue"],
        )
        self._entry_de.place(relx=0, rely=0, relwidth=0.92, relheight=0.85)
        self._entry_de.insert(0, "De")
        self._is_placeholder_de = True

        line_de = tk.Frame(frame_de, bg="#E0E0E0", height=1)
        line_de.place(relx=0, rely=0.95, relwidth=1.0, height=1)

        lbl_cal_de = ctk.CTkLabel(
            frame_de,
            image=self._img_calendar,
            text="",
            width=18,
            height=18,
            fg_color="transparent",
            cursor="hand2",
        )
        lbl_cal_de.place(relx=0.96, rely=0.42, anchor="center")

        def _open_cal_de(_=None):
            # Fecha popup anterior se existir
            if hasattr(self, "_cal_popup_de") and self._cal_popup_de and not self._cal_popup_de._is_closed:
                self._cal_popup_de.close()
                return
            def _on_select_de(date):
                self._is_placeholder_de = False
            self._cal_popup_de = CalendarPopup(
                parent=self,
                entry_widget=self._entry_de,
                anchor_widget=lbl_cal_de,
                on_select=_on_select_de,
            )

        lbl_cal_de.bind("<Button-1>", _open_cal_de)

        def _on_de_focus_in(e=None):
            line_de.configure(bg=_C["blue"])
            if self._is_placeholder_de:
                self._entry_de.delete(0, "end")
                self._entry_de.configure(fg="#212121")
                self._is_placeholder_de = False

        def _on_de_focus_out(e=None):
            line_de.configure(bg="#E0E0E0")
            if not self._entry_de.get().strip():
                self._entry_de.insert(0, "De")
                self._entry_de.configure(fg="#9E9E9E")
                self._is_placeholder_de = True

        self._entry_de.bind("<FocusIn>", _on_de_focus_in)
        self._entry_de.bind("<FocusOut>", _on_de_focus_out)
        self._entry_de.bind("<Return>", lambda _: self._on_aplicar_filtros())

        # 3. Campo 'Até'
        frame_ate = tk.Frame(self._filter_panel, bg="#FFFFFF")
        frame_ate.place(relx=0.505, rely=0.36, relwidth=0.482, height=32)

        self._entry_ate = tk.Entry(
            frame_ate,
            font=_get_font(12),
            fg="#9E9E9E",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            relief="flat",
            insertbackground=_C["blue"],
        )
        self._entry_ate.place(relx=0, rely=0, relwidth=0.92, relheight=0.85)
        self._entry_ate.insert(0, "Até")
        self._is_placeholder_ate = True

        line_ate = tk.Frame(frame_ate, bg="#E0E0E0", height=1)
        line_ate.place(relx=0, rely=0.95, relwidth=1.0, height=1)

        lbl_cal_ate = ctk.CTkLabel(
            frame_ate,
            image=self._img_calendar,
            text="",
            width=18,
            height=18,
            fg_color="transparent",
            cursor="hand2",
        )
        lbl_cal_ate.place(relx=0.96, rely=0.42, anchor="center")

        def _open_cal_ate(_=None):
            if hasattr(self, "_cal_popup_ate") and self._cal_popup_ate and not self._cal_popup_ate._is_closed:
                self._cal_popup_ate.close()
                return
            def _on_select_ate(date):
                self._is_placeholder_ate = False
            self._cal_popup_ate = CalendarPopup(
                parent=self,
                entry_widget=self._entry_ate,
                anchor_widget=lbl_cal_ate,
                on_select=_on_select_ate,
            )

        lbl_cal_ate.bind("<Button-1>", _open_cal_ate)

        def _on_ate_focus_in(e=None):
            line_ate.configure(bg=_C["blue"])
            if self._is_placeholder_ate:
                self._entry_ate.delete(0, "end")
                self._entry_ate.configure(fg="#212121")
                self._is_placeholder_ate = False

        def _on_ate_focus_out(e=None):
            line_ate.configure(bg="#E0E0E0")
            if not self._entry_ate.get().strip():
                self._entry_ate.insert(0, "Até")
                self._entry_ate.configure(fg="#9E9E9E")
                self._is_placeholder_ate = True

        self._entry_ate.bind("<FocusIn>", _on_ate_focus_in)
        self._entry_ate.bind("<FocusOut>", _on_ate_focus_out)
        self._entry_ate.bind("<Return>", lambda _: self._on_aplicar_filtros())

        # 4. Botões no canto inferior direito: LIMPAR FILTROS e APLICAR
        btn_box = tk.Frame(self._filter_panel, bg="#FFFFFF")
        btn_box.place(relx=0.505, rely=0.66, relwidth=0.482, height=36)

        btn_aplicar = ctk.CTkButton(
            btn_box,
            text="APLICAR",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color="#4CAF50",
            hover_color="#43A047",
            text_color="#FFFFFF",
            corner_radius=3,
            height=30,
            width=88,
            command=self._on_aplicar_filtros,
        )
        btn_aplicar.pack(side="right", padx=(16, 0))

        lbl_limpar = tk.Label(
            btn_box,
            text="LIMPAR FILTROS",
            font=_get_font(10.5, "bold"),
            fg="#616161",
            bg="#FFFFFF",
            cursor="hand2",
            bd=0,
        )
        lbl_limpar.pack(side="right", pady=6)
        lbl_limpar.bind("<Button-1>", lambda _: self._on_limpar_filtros())
        lbl_limpar.bind("<Enter>", lambda _: lbl_limpar.configure(fg="#212121"))
        lbl_limpar.bind("<Leave>", lambda _: lbl_limpar.configure(fg="#616161"))

        # Divisor inferior do painel de filtros com sombra sutil de sobreposição
        tk.Frame(self._filter_panel, bg="#BDBDBD", height=1).pack(side="bottom", fill="x")
        tk.Frame(self._filter_panel, bg="#E8E8E8", height=1).pack(side="bottom", fill="x")

    def _build_table_card(self):
        """Card branco arredondado flutuante com tabela nítida (Status badges + strikethrough)."""
        wrap = tk.Frame(self, bg=_C["page_bg"])
        wrap.pack(side="top", fill="both", expand=True, padx=14, pady=(10, 10))

        self._tbl_card = _FloatingCard(
            wrap,
            pad_x=10,
            pad_top=6,
            pad_bot=14,
            radius=12,
            alpha=22,
            screen_bg=_C["page_bg"],
        )
        self._tbl_card.pack(fill="both", expand=True)

        body = self._tbl_card.body
        self._tbl_cv = tk.Canvas(body, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._tbl_cv.pack(side="top", fill="both", expand=True, padx=4, pady=(6, 0))
        self._tbl_cv.bind("<Configure>", self._on_tbl_configure)
        self._tbl_cv.bind("<Motion>", self._on_tbl_motion)
        self._tbl_cv.bind("<Leave>", self._on_tbl_leave)
        self._tbl_cv.bind("<Button-1>", self._on_tbl_click)
        self._tbl_cv.bind("<MouseWheel>", self._on_mousewheel)

        tk.Frame(body, bg="#E2E8F0", height=1).pack(side="top", fill="x", padx=12)
        self._pag_cv = tk.Canvas(body, bg="#FFFFFF", height=40, bd=0, highlightthickness=0)
        self._pag_cv.pack(side="top", fill="x", padx=12, pady=(0, 2))
        self._pag_cv.bind("<Configure>", lambda _e: self._draw_pagination())
        self._pag_cv.bind("<Motion>", self._on_pag_motion)
        self._pag_cv.bind("<Button-1>", self._on_pag_click)

    def _on_tbl_configure(self, event):
        if event.width < 200 or event.height < 80:
            return
        avail = max(100, event.height - 44)
        new_pp = max(5, min(14, avail // 50))
        if new_pp != self._per_page:
            self._per_page = new_pp
            total_pages = max(1, (len(self._filtered_vendas) + self._per_page - 1) // self._per_page)
            if self._page_idx >= total_pages:
                self._page_idx = total_pages - 1
        self._draw_table()
        self._draw_pagination()

    def _on_mousewheel(self, event):
        if not self.winfo_ismapped():
            return
        total_pages = max(1, (len(self._filtered_vendas) + self._per_page - 1) // self._per_page)
        if total_pages <= 1:
            return
        step = -1 if event.delta > 0 else 1
        nxt = max(0, min(total_pages - 1, self._page_idx + step))
        if nxt != self._page_idx:
            self._page_idx = nxt
            self._hover_row = None
            self._hover_kebab = None
            self._draw_table()
            self._draw_pagination()

    def _get_box(self, key, w, h, radius, bg_hex, border_hex=None, border_px=1.15):
        if key not in self._box_cache:
            self._box_cache[key] = _make_box_img(
                w, h, radius,
                _hex_to_rgba(bg_hex),
                _hex_to_rgba(border_hex) if border_hex else None,
                border_px=border_px,
                master=self._tbl_cv,
            )
        return self._box_cache[key]

    @staticmethod
    def _status_badge_style(status_str: str) -> tuple[str, str, str]:
        if status_str == "Cancelado":
            return ("#FEE2E2", "#FCA5A5", "#DC2626")
        if status_str == "A Prazo":
            return ("#FEF3C7", "#FCD34D", "#B45309")
        if status_str == "Orçamento":
            return ("#DBEAFE", "#93C5FD", "#1D4ED8")
        return ("#DCFCE7", "#86EFAC", "#047857")

    # ── Dados e Renderização ──────────────────────────────────────────────────

    def _resolve_venda_statuses(self):
        status_map = {}
        cred_cache = {}
        for v in self._vendas:
            v_key = id(v)
            raw_st = str(v.get("status") or "").strip().lower()
            if v.get("cancelada") or raw_st in ("cancelada", "cancelado"):
                status_map[v_key] = "Cancelado"
                continue
            if is_orcamento_record(v):
                status_map[v_key] = "Orçamento"
                continue
            if _is_venda_a_prazo(v) > 0.005:
                cid = v.get("cliente_id")
                cname = str(v.get("cliente") or "").strip()
                ck = (cid, cname.lower())
                if ck not in cred_cache:
                    try:
                        pedidos_cli, _ = get_pedidos_cliente(cid, cname)
                    except Exception:
                        pedidos_cli = []
                    cred_cache[ck] = pedidos_cli
                num = v.get("numero")
                cod = str(v.get("codigo") or "")
                matched = None
                for p in cred_cache[ck]:
                    if (cod and p.get("codigo") == cod) or (num not in (None, "") and str(p.get("numero")) == str(num)):
                        matched = p
                        break
                if matched is not None and float(matched.get("saldo_restante") or 0.0) <= 0.005:
                    status_map[v_key] = "Pago"
                else:
                    status_map[v_key] = "A Prazo"
                continue
            status_map[v_key] = "Pago"
        self._status_map = status_map

    def refresh_vendas(self):
        self._vendas = get_ultimas_vendas_e_orcamentos()
        self._resolve_venda_statuses()
        self._apply_filter()

    def _apply_filter(self):
        term = self._search_term.strip().lower()
        de_date = self._filter_date_de
        ate_date = self._filter_date_ate

        filtered = []
        for v in self._vendas:
            if de_date or ate_date:
                v_date = _parse_date(v.get("data_hora", ""))
                if v_date:
                    if de_date and v_date < de_date:
                        continue
                    if ate_date and v_date > ate_date:
                        continue
                else:
                    continue

            st_lbl = self._status_map.get(id(v), "Pago")
            if term and not self._is_placeholder:
                haystack = " ".join([
                    str(v.get("codigo", "")),
                    str(v.get("data_hora", "")),
                    str(v.get("cliente", "")),
                    str(v.get("numero", "")),
                    st_lbl,
                    f"{v.get('valor', 0.0):.2f}".replace(".", ","),
                ]).lower()
                if term not in haystack:
                    continue

            filtered.append(v)

        self._filtered_vendas = filtered
        self._page_idx = 0
        self._hover_row = None
        self._hover_kebab = None
        self._draw_table()
        self._draw_pagination()

    def _draw_table(self):
        cv = getattr(self, "_tbl_cv", None)
        if cv is None:
            return
        cv.delete("all")
        self._tbl_hits = []

        cw = int(cv.winfo_width() or 1100)
        if cw < 240:
            cw = 1100
        ch = int(cv.winfo_height() or 420)

        hdr_h = 42
        row_h = 50

        x_cod = max(16, int(cw * 0.022))
        x_dt  = int(cw * 0.195)
        x_cli = int(cw * 0.345)
        x_num = int(cw * 0.595)
        x_val = int(cw * 0.695)
        x_st  = int(cw * 0.845)
        x_act = int(cw * 0.955)

        f_hdr = get_header_font(10, "semibold")
        cv.create_rectangle(0, 0, cw, hdr_h, fill="#FFFFFF", outline="")
        for hx, htxt, hanc in (
            (x_cod, "Código", "w"),
            (x_dt,  "Data / Hora", "w"),
            (x_cli, "Cliente", "w"),
            (x_num, "Número", "w"),
            (x_val, "Valor", "w"),
            (x_st,  "Status", "center"),
            (x_act, "Ações", "center"),
        ):
            cv.create_text(hx, hdr_h // 2, text=htxt, font=f_hdr, fill="#64748B", anchor=hanc)
        cv.create_line(8, hdr_h - 1, cw - 8, hdr_h - 1, fill="#E2E8F0")

        total = len(self._filtered_vendas)
        if total == 0:
            cv.create_text(
                cw // 2, hdr_h + max(80, (ch - hdr_h) // 2),
                text="Nenhuma venda encontrada.",
                font=get_header_font(11),
                fill="#64748B",
                anchor="center",
            )
            return

        start = self._page_idx * self._per_page
        page_rows = self._filtered_vendas[start:start + self._per_page]

        f_cell = get_header_font(10)
        f_num  = get_header_font(10.5, "bold")
        f_badge = get_header_font(9.5, "semibold")
        f_cell_obj = tkfont.Font(font=f_cell, root=cv)
        f_num_obj = tkfont.Font(font=f_num, root=cv)
        f_badge_obj = tkfont.Font(font=f_badge, root=cv)
        cli_max_w = max(120, x_num - x_cli - 18)

        for idx_r, v in enumerate(page_rows):
            y0 = hdr_h + idx_r * row_h
            y1 = y0 + row_h
            yc = (y0 + y1) // 2

            st_lbl = self._status_map.get(id(v), "Pago")
            is_canc = (st_lbl == "Cancelado")
            row_bg = "#F8FAFC" if self._hover_row == idx_r else "#FFFFFF"
            cv.create_rectangle(6, y0, cw - 6, y1 - 1, fill=row_bg, outline="")

            cod_s = str(v.get("codigo") or "")
            dt_s  = str(v.get("data_hora") or "")
            cli_s = str(v.get("cliente") or "Consumidor Final - Padrão")
            while len(cli_s) > 4 and f_cell_obj.measure(cli_s) > cli_max_w:
                cli_s = cli_s[:-4].rstrip() + "..."
            num_s = str(v.get("numero") or "")
            try:
                val_f = float(v.get("valor") or 0.0)
                val_s = "R$ " + f"{val_f:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            except Exception:
                val_s = "R$ 0,00"

            txt_fg = "#94A3B8" if is_canc else "#334155"
            cli_fg = "#94A3B8" if is_canc else "#1E293B"
            num_fg = "#94A3B8" if is_canc else "#0B1B33"
            num_fn = f_cell if is_canc else f_num

            cols_drawn = [
                (x_cod, cod_s, f_cell, f_cell_obj, txt_fg),
                (x_dt,  dt_s,  f_cell, f_cell_obj, txt_fg),
                (x_cli, cli_s, f_cell, f_cell_obj, cli_fg),
                (x_num, num_s, num_fn, f_cell_obj if is_canc else f_num_obj, num_fg),
                (x_val, val_s, f_cell, f_cell_obj, cli_fg),
            ]
            for cx_t, c_txt, c_fn, c_mobj, c_fg in cols_drawn:
                cv.create_text(cx_t, yc, text=c_txt, font=c_fn, fill=c_fg, anchor="w")
                if is_canc and c_txt:
                    tw_s = c_mobj.measure(c_txt)
                    cv.create_line(cx_t, yc, cx_t + tw_s, yc, fill="#94A3B8", width=1)

            # Badge de Status arredondado 4x BOX
            b_bg, b_bd, b_fg = self._status_badge_style(st_lbl)
            bw = max(68, f_badge_obj.measure(st_lbl) + 22)
            bh = 26
            badge_img = self._get_box(("st", st_lbl, bw, bh), bw, bh, 7, b_bg, b_bd, border_px=1.0)
            cv.create_image(x_st, yc, image=badge_img, anchor="center")
            cv.create_text(x_st, yc - 1.5, text=st_lbl, font=f_badge, fill=b_fg, anchor="center")

            # Botão Ações ⋮ (com destaque azul + salto vertical no hover)
            is_kh = (self._hover_kebab == idx_r)
            dy_k = self._kebab_dy if is_kh else 0
            k_tag = ("kebab_active",) if is_kh else ()
            if is_kh:
                k_hov = self._get_box(("k_hov_blue", 32, 32), 32, 32, 8, "#EDF3FB", "#C4D7ED", border_px=1.0)
                cv.create_image(x_act, yc + dy_k, image=k_hov, anchor="center", tags=k_tag)
            k_ico = (
                self._ico_kebab_muted_tk
                if is_canc
                else (self._ico_kebab_hover_tk if is_kh else self._ico_kebab_tk)
            )
            cv.create_image(x_act, yc + dy_k, image=k_ico, anchor="center", tags=k_tag)
            self._tbl_hits.append((x_act - 18, y0 + 4, x_act + 18, y1 - 4, ("kebab", idx_r, v)))

            if idx_r < len(page_rows) - 1 or (y1 + row_h) < ch:
                cv.create_line(8, y1 - 1, cw - 8, y1 - 1, fill="#E2E8F0")

    def _draw_pagination(self):
        pcv = getattr(self, "_pag_cv", None)
        if pcv is None:
            return
        pcv.delete("all")
        self._pag_hits = []
        pw = int(pcv.winfo_width() or 1060)
        if pw < 200:
            pw = 1060
        total = len(self._filtered_vendas)
        if total == 0:
            pcv.create_text(4, 20, text="Exibindo 0 vendas", font=get_header_font(9.5), fill="#64748B", anchor="w")
            return
        start = self._page_idx * self._per_page + 1
        end = min(total, start + self._per_page - 1)
        total_pages = max(1, (total + self._per_page - 1) // self._per_page)
        pcv.create_text(
            4, 20,
            text=f"Exibindo {start}-{end} de {total} vendas",
            font=get_header_font(9.5), fill="#64748B", anchor="w",
        )

        # Controles de paginação à direita
        x_cur = pw - 4
        next_en = self._page_idx < total_pages - 1
        prev_en = self._page_idx > 0
        next_fg = "#0B1B33" if next_en else "#94A3B8"
        prev_fg = "#0B1B33" if prev_en else "#94A3B8"

        f_pag = get_header_font(9.5, "semibold")
        pcv.create_text(x_cur, 20, text="Próximo  ›", font=f_pag, fill=next_fg, anchor="e")
        if next_en:
            self._pag_hits.append((x_cur - 74, 4, x_cur + 4, 36, ("next", None)))
        x_cur -= 82

        # Número(s) da página
        max_show = min(5, total_pages)
        p_start = max(0, min(self._page_idx - 2, total_pages - max_show))
        for p_i in reversed(range(p_start, p_start + max_show)):
            cur = (p_i == self._page_idx)
            xc = x_cur - 13
            if cur:
                pill = self._get_box(("pg_act",), 26, 24, 6, "#0B1B33")
                pcv.create_image(xc, 20, image=pill, anchor="center")
                pcv.create_text(xc, 19, text=str(p_i + 1), font=get_header_font(9.5, "bold"), fill="#FFFFFF", anchor="center")
            else:
                pcv.create_text(xc, 19, text=str(p_i + 1), font=get_header_font(9.5), fill="#475569", anchor="center")
                self._pag_hits.append((xc - 13, 6, xc + 13, 34, ("page", p_i)))
            x_cur -= 30

        x_cur -= 8
        pcv.create_text(x_cur, 20, text="‹  Anterior", font=f_pag, fill=prev_fg, anchor="e")
        if prev_en:
            self._pag_hits.append((x_cur - 74, 4, x_cur + 4, 36, ("prev", None)))

    def _step_kebab_jump(self):
        if getattr(self, "_kebab_anim_job", None) is not None:
            try:
                self.after_cancel(self._kebab_anim_job)
            except Exception:
                pass
            self._kebab_anim_job = None
        if self._hover_kebab is None or not hasattr(self, "_tbl_cv") or not self._tbl_cv.winfo_exists():
            return
        if self._kebab_dy > -3:
            self._kebab_dy -= 1
            self._tbl_cv.move("kebab_active", 0, -1)
            if self._kebab_dy > -3:
                self._kebab_anim_job = self.after(14, self._step_kebab_jump)

    def _on_tbl_motion(self, event):
        row_idx = None
        if event.y >= 42:
            r_cand = (event.y - 42) // 50
            start = self._page_idx * self._per_page
            count = min(self._per_page, max(0, len(self._filtered_vendas) - start))
            if 0 <= r_cand < count:
                row_idx = r_cand
        kebab_hit = None
        for x1, y1, x2, y2, payload in self._tbl_hits:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2 and payload[0] == "kebab":
                kebab_hit = payload[1]
                break
        self._tbl_cv.configure(cursor="hand2" if kebab_hit is not None else "")
        if row_idx != self._hover_row or kebab_hit != self._hover_kebab:
            kebab_changed = (kebab_hit != self._hover_kebab)
            self._hover_row = row_idx
            self._hover_kebab = kebab_hit
            if kebab_changed:
                if getattr(self, "_kebab_anim_job", None) is not None:
                    try:
                        self.after_cancel(self._kebab_anim_job)
                    except Exception:
                        pass
                    self._kebab_anim_job = None
                self._kebab_dy = 0
            self._draw_table()
            if kebab_changed and kebab_hit is not None:
                self._kebab_anim_job = self.after(14, self._step_kebab_jump)

    def _on_tbl_leave(self, _event=None):
        self._tbl_cv.configure(cursor="")
        if getattr(self, "_kebab_anim_job", None) is not None:
            try:
                self.after_cancel(self._kebab_anim_job)
            except Exception:
                pass
            self._kebab_anim_job = None
        if self._hover_row is not None or self._hover_kebab is not None:
            self._hover_row = None
            self._hover_kebab = None
            self._kebab_dy = 0
            self._draw_table()

    def _on_tbl_click(self, event):
        for x1, y1, x2, y2, payload in self._tbl_hits:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                if payload[0] == "kebab":
                    self._show_kebab_menu(event, payload[2])
                return

    def _on_pag_motion(self, event):
        hit = any(x1 <= event.x <= x2 and y1 <= event.y <= y2 for x1, y1, x2, y2, _ in self._pag_hits)
        self._pag_cv.configure(cursor="hand2" if hit else "")

    def _on_pag_click(self, event):
        for x1, y1, x2, y2, (kind, val) in self._pag_hits:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                total_pages = max(1, (len(self._filtered_vendas) + self._per_page - 1) // self._per_page)
                if kind == "prev" and self._page_idx > 0:
                    self._page_idx -= 1
                elif kind == "next" and self._page_idx < total_pages - 1:
                    self._page_idx += 1
                elif kind == "page":
                    self._page_idx = val
                self._hover_row = None
                self._hover_kebab = None
                self._draw_table()
                self._draw_pagination()
                return

    def _update_pagination(self):
        self._draw_pagination()

    # ── Handlers de Busca ─────────────────────────────────────────────────────

    def _on_search_focus_in(self, event=None):
        if self._is_placeholder:
            self._entry_search.delete(0, "end")
            self._entry_search.configure(fg=_C["row_fg"])
            self._is_placeholder = False

    def _on_search_focus_out(self, event=None):
        if not self._entry_search.get().strip():
            self._entry_search.insert(0, "Buscar")
            self._entry_search.configure(fg="#94A3B8")
            self._is_placeholder = True
            self._search_term = ""
            self._apply_filter()

    def _on_search_key_release(self, event=None):
        if not self._is_placeholder:
            self._search_term = self._entry_search.get()
            self._apply_filter()

    def _on_search_escape(self, event=None):
        if not self._is_placeholder and self._entry_search.get().strip():
            self._entry_search.delete(0, "end")
            self._entry_search.insert(0, "Buscar")
            self._entry_search.configure(fg="#94A3B8")
            self._is_placeholder = True
            self._search_term = ""
            self._apply_filter()
            return "break"
        self._on_voltar()
        return "break"

    def close_active_dialog(self):
        """Fecha qualquer popup ou diálogo ativo e retorna True se fechou algo."""
        closed_modal = False
        for attr in ("_active_modal", "_active_scrim"):
            w = getattr(self, attr, None)
            setattr(self, attr, None)
            if w is not None:
                try:
                    w.destroy()
                    closed_modal = True
                except Exception:
                    pass
        if closed_modal:
            return True
        if hasattr(self, "_active_popup") and self._active_popup:
            try:
                pop = self._active_popup
                self._active_popup = None
                if hasattr(pop, "_is_closed") and not pop._is_closed:
                    pop.close()
                    return True
                elif hasattr(pop, "winfo_exists") and pop.winfo_exists():
                    pop.destroy()
                    return True
            except Exception:
                pass
            self._active_popup = None
        if hasattr(self, "_calendar_popup") and self._calendar_popup:
            try:
                self._calendar_popup.close()
                self._calendar_popup = None
                return True
            except Exception:
                pass
            self._calendar_popup = None
        if getattr(self, "_filtros_open", False):
            self._on_filtros()
            return True
        return False

    def close_active_popups(self) -> bool:
        """Alias para compatibilidade com navegação global."""
        return bool(self.close_active_dialog())

    def _on_escape(self):
        if self.close_active_dialog():
            return "break"
        return self._on_search_escape()

    # ── Ações ─────────────────────────────────────────────────────────────────

    def _on_voltar(self):
        self._nav("home")

    def _on_filtros(self):
        if self._filtros_open:
            self._filter_panel.place_forget()
            self._filtros_open = False
        else:
            self._filter_panel.place(x=0, y=59, relwidth=1.0, height=124)
            tk.Misc.lift(self._filter_panel)
            self._filtros_open = True
        if hasattr(self, "_render_filt_btn"):
            self._render_filt_btn()

    def _on_aplicar_filtros(self):
        de_str = self._entry_de.get().strip() if not self._is_placeholder_de else ""
        ate_str = self._entry_ate.get().strip() if not self._is_placeholder_ate else ""

        self._filter_date_de = _parse_date(de_str) if de_str else None
        self._filter_date_ate = _parse_date(ate_str) if ate_str else None

        self._apply_filter()

        # Fecha a sobreposição para revelar a tabela de pedidos
        self._filter_panel.place_forget()
        self._filtros_open = False
        if hasattr(self, "_render_filt_btn"):
            self._render_filt_btn()

    def _on_limpar_filtros(self):
        self._entry_de.delete(0, "end")
        self._entry_de.insert(0, "De")
        self._entry_de.configure(fg="#9E9E9E")
        self._is_placeholder_de = True

        self._entry_ate.delete(0, "end")
        self._entry_ate.insert(0, "Até")
        self._entry_ate.configure(fg="#9E9E9E")
        self._is_placeholder_ate = True

        self._filter_date_de = None
        self._filter_date_ate = None

        self._apply_filter()

    def _on_zerar_numeracao(self):
        def _do_zerar():
            zerar_numeracao()
            self.refresh_vendas()
            if hasattr(self._app, "show_toast"):
                self._app.show_toast("Numeração zerada com sucesso!")

        self._active_popup = ConfirmarZerarNumeracaoPopup(
            self,
            on_confirm=_do_zerar,
            on_close=lambda: setattr(self, "_active_popup", None),
        )

    def _show_kebab_menu(self, event, venda: dict):
        if hasattr(self, "_active_popup") and self._active_popup and self._active_popup.winfo_exists():
            try:
                self._active_popup.close()
            except Exception:
                pass

        is_cancelada = bool(venda.get("cancelada") or str(venda.get("status") or "").strip().lower() in ("cancelada", "cancelado"))
        if is_cancelada:
            self._active_popup = AcoesVendaCanceladaPopup(
                self,
                venda=venda,
                on_action=self._handle_popup_action,
            )
        elif is_orcamento_record(venda):
            self._active_popup = AcoesOrcamentoPopup(
                self,
                venda=venda,
                on_action=self._handle_popup_action,
            )
        else:
            self._active_popup = AcoesVendaPopup(
                self,
                venda=venda,
                on_action=self._handle_popup_action,
            )
        return "break"

    def _handle_popup_action(self, action: str, venda: dict):
        numero = venda.get("numero", 1)
        codigo = str(venda.get("codigo", ""))

        if action in ("editar_orcamento", "registrar_venda_orcamento"):
            if self._app and hasattr(self._app, "_get_page"):
                balcao = self._app._get_page("balcao")
                self._app.navigate("balcao")
                if hasattr(balcao, "load_orcamento"):
                    balcao.load_orcamento(
                        venda,
                        open_pagamento=(action == "registrar_venda_orcamento"),
                    )
                if action == "editar_orcamento" and hasattr(self._app, "show_toast"):
                    self._app.show_toast(
                        f"Orçamento Nº {numero} carregado no Balcão para edição."
                    )
            return

        if action == "gerar_nota":
            from components.notas_cupom import build_nota_from_venda, print_nota_html, show_nota_preview_modal
            tipo_nota, dados_nota = build_nota_from_venda(venda)
            is_orc = is_orcamento_record(venda)

            def _after_print():
                print_nota_html(tipo_nota, dados_nota, open_browser=True)
                if not is_orc and codigo:
                    emitir_nota_fiscal(codigo)
                    self.refresh_vendas()

            show_nota_preview_modal(
                self,
                tipo_nota,
                dados_nota,
                app=self._app,
                on_print_fn=_after_print,
            )

        elif action == "relatorio":
            if hasattr(self._app, "show_toast"):
                self._app.show_toast(f"Relatório gerencial da venda Nº {numero} enviado para impressão!")

        elif action == "pedidos":
            if hasattr(self._app, "show_toast"):
                self._app.show_toast(f"Comprovante de pedidos da venda Nº {numero} enviado para impressão!")

        elif action == "detalhes":
            self._show_detalhes_modal(venda)

        elif action == "cancelar":
            self._cancelar_venda(venda)

        elif action == "ja_cancelada":
            if hasattr(self._app, "show_toast"):
                self._app.show_toast("Esta venda já foi cancelada!")

    def _confirmar_cancelamento(self, venda: dict):
        ConfirmarCancelamentoPopup(
            parent=self,
            venda=venda,
            on_confirm=lambda: self._cancelar_venda(venda),
        )

    def _show_detalhes_modal(self, venda: dict):
        self.close_active_dialog()
        from components.pedido_detalhes_modal import build_pedido_from_venda, show_pedido_detalhes_modal
        pedido, cliente_nome = build_pedido_from_venda(venda)
        return show_pedido_detalhes_modal(
            overlay_host=self,
            pedido=pedido,
            cliente_nome=cliente_nome,
            app=self._app,
            on_close_fn=self.close_active_dialog,
        )

    def _reimprimir_comprovante(self, venda: dict):
        from components.notas_cupom import build_nota_from_venda, show_nota_preview_modal
        tipo_nota, dados_nota = build_nota_from_venda(venda)
        show_nota_preview_modal(self, tipo_nota, dados_nota, app=self._app)

    def _cancelar_venda(self, venda: dict):
        cod = str(venda.get("codigo") or "")
        if is_orcamento_record(venda):
            if cancelar_orcamento(cod):
                self.refresh_vendas()
                if hasattr(self._app, "show_toast"):
                    self._app.show_toast("Orçamento cancelado com sucesso!")
            return
        if cancelar_venda(cod):
            self.refresh_vendas()
            if hasattr(self._app, "show_toast"):
                self._app.show_toast("Venda cancelada com sucesso!")

    def handle_key(self, combo: str, keysym: str, event=None) -> str:
        from data.atalhos_db import get_shortcut_keys, normalize_key_combo
        if combo in ("CTRL+F", "F3") or combo == normalize_key_combo(get_shortcut_keys("uv_buscar")):
            if hasattr(self, "_entry_search") and self._entry_search.winfo_exists():
                self._entry_search.focus_set()
                self._entry_search.select_range(0, "end")
            return "break"
        if combo == "F5" or combo == normalize_key_combo(get_shortcut_keys("uv_filtros")):
            self._on_filtros()
            return "break"
        if combo == "F9" or combo == normalize_key_combo(get_shortcut_keys("uv_zerar")):
            self._on_zerar_numeracao()
            return "break"
        if keysym in ("Left", "Prior") or combo in ("◀", normalize_key_combo(get_shortcut_keys("uv_pag_ant"))):
            if self._page_idx > 0:
                self._page_idx -= 1
                self._draw_table()
                self._draw_pagination()
            return "break"
        if keysym in ("Right", "Next") or combo in ("▶", normalize_key_combo(get_shortcut_keys("uv_pag_prox"))):
            total_pages = max(1, (len(self._filtered_vendas) + self._per_page - 1) // self._per_page)
            if self._page_idx < total_pages - 1:
                self._page_idx += 1
                self._draw_table()
                self._draw_pagination()
            return "break"
        return ""
