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
from PIL import Image, ImageDraw

from data.vendas_db import get_ultimas_vendas, zerar_numeracao, cancelar_venda, emitir_nota_fiscal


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


def _make_filter_icon(size=(15, 13), color=(100, 116, 139, 255)):
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_line = max(2, int(0.14 * H))
    d.line([(int(0.08 * W), int(0.20 * H)), (int(0.92 * W), int(0.20 * H))], fill=color, width=w_line)
    d.line([(int(0.22 * W), int(0.52 * H)), (int(0.78 * W), int(0.52 * H))], fill=color, width=w_line)
    d.line([(int(0.38 * W), int(0.82 * H)), (int(0.62 * W), int(0.82 * H))], fill=color, width=w_line)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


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


def _make_kebab_icon(size=(14, 18), color=(100, 116, 139, 255)):
    scale = 8
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = int(0.14 * min(W, H))
    cx = W // 2
    for frac in (0.22, 0.50, 0.78):
        cy = int(frac * H)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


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
    """Ícone de círculo azul claro com 'i' branco."""
    scale = 8
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Círculo azul claro (#E1F5FE com borda #90CAF9)
    d.ellipse([0, 0, W - 1, H - 1], fill=(225, 245, 254, 255), outline=(144, 202, 249, 255), width=max(2, int(0.04 * W)))
    cx = W // 2
    # Ponto do 'i'
    r_dot = int(0.075 * W)
    dot_y = int(0.28 * H)
    d.ellipse([cx - r_dot, dot_y - r_dot, cx + r_dot, dot_y + r_dot], fill=(144, 202, 249, 255))
    # Haste do 'i'
    stem_w = int(0.13 * W)
    stem_top = int(0.42 * H)
    stem_bot = int(0.75 * H)
    d.rounded_rectangle([cx - stem_w // 2, stem_top, cx + stem_w // 2, stem_bot], radius=stem_w // 2, fill=(144, 202, 249, 255))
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
# Popup Modal de Ações da Venda (100% fiel ao padrão do App e ConnectPlug)
# ─────────────────────────────────────────────────────────────────────────────

class AcoesVendaPopup:
    """
    Popup Modal de Ações da Venda no padrão oficial do app (idêntico a Clientes/Vendedores/Atalhos):
    - Centralizado na tela sobre o PDV (não colado aos 3 pontinhos)
    - Backdrop escurecido semi-transparente (scrim com alpha 0.45)
    - Dimensões 345x345 com visual idêntico à imagem de referência
    - Cabeçalho: 'Ações Venda Nº {numero}' + botão '✕'
    - 5 opções com ícones vetoriais coloridos e atalhos (1) a (5)
    - Hover cinza claro (#EEEEEE)
    - Linha divisória fina #E0E0E0
    - Rodapé 'CANCELAR (ESC)' com fundo cinza (#F1F1F1)
    """
    WIDTH = 345
    HEIGHT = 345

    def __init__(self, parent, venda: dict, on_action=None):
        self._parent = parent.winfo_toplevel()
        self.venda = venda
        self.on_action = on_action or (lambda action, v: None)
        self._is_closed = False

        # 1. Scrim (fundo escurecido semi-transparente sobre o PDV)
        self._scrim = tk.Toplevel(self._parent)
        self._scrim.attributes("-alpha", 0.45)
        self._scrim.configure(bg="#000000")
        self._scrim.overrideredirect(True)
        self._update_scrim_geometry()
        _set_win32_owner(self._scrim, self._parent)

        self._scrim.bind("<Button-1>", lambda _: self.close())

        # 2. Janela do Popup Modal (centralizada)
        self.top = tk.Toplevel(self._parent)
        self.top.overrideredirect(True)
        self.top.configure(bg="#D0D0D0")  # Borda externa 1px
        self._center_popup()
        _set_win32_owner(self.top, self._parent)

        # Constrói o visual interno
        self._build_ui()

        # Ordenação: scrim embaixo, popup em cima
        self._scrim.lift(self._parent)
        self.top.lift(self._scrim)

        # Foco imediato
        self.top.focus_force()

        # Vincula redimensionamento da janela pai para manter centralizado
        self._resize_binding = self._parent.bind("<Configure>", self._on_parent_configure, add="+")

        # Atalhos de Teclado
        self.top.bind("<Escape>", lambda _: (self.close(), "break")[1])
        self.top.bind("<Key-1>", lambda _: self._exec_action("gerar_nota"))
        self.top.bind("<KP_1>",  lambda _: self._exec_action("gerar_nota"))
        self.top.bind("<Key-2>", lambda _: self._exec_action("relatorio"))
        self.top.bind("<KP_2>",  lambda _: self._exec_action("relatorio"))
        self.top.bind("<Key-3>", lambda _: self._exec_action("pedidos"))
        self.top.bind("<KP_3>",  lambda _: self._exec_action("pedidos"))
        self.top.bind("<Key-4>", lambda _: self._exec_action("detalhes"))
        self.top.bind("<KP_4>",  lambda _: self._exec_action("detalhes"))
        self.top.bind("<Key-5>", lambda _: self._exec_action("cancelar"))
        self.top.bind("<KP_5>",  lambda _: self._exec_action("cancelar"))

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

    def _on_parent_configure(self, event=None):
        if self._is_closed:
            return
        try:
            self._update_scrim_geometry()
            self._center_popup()
        except Exception:
            pass

    def winfo_exists(self):
        return not self._is_closed and hasattr(self, "top") and self.top.winfo_exists()

    def _build_ui(self):
        # Container interno com borda cinza fina 1px
        inner = tk.Frame(self.top, bg="#FFFFFF")
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── Cabeçalho ──────────────────────────────────────────────────────────
        header = tk.Frame(inner, bg="#FFFFFF", height=56)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        num_venda = self.venda.get("numero", 1)
        lbl_title = tk.Label(
            header,
            text=f"Ações Venda Nº {num_venda}",
            font=("Roboto", 14, "bold"),
            fg="#212121",
            bg="#FFFFFF",
        )
        lbl_title.pack(side="left", padx=(18, 0), pady=0)

        btn_close = tk.Label(
            header,
            text="×",
            font=("Segoe UI", 16),
            fg="#757575",
            bg="#FFFFFF",
            cursor="hand2",
        )
        btn_close.pack(side="right", padx=(0, 16), pady=0)
        btn_close.bind("<Button-1>", lambda _: self.close())
        btn_close.bind("<Enter>", lambda _: btn_close.configure(fg="#212121"))
        btn_close.bind("<Leave>", lambda _: btn_close.configure(fg="#757575"))

        # Divisor sob o cabeçalho
        tk.Frame(inner, bg="#E0E0E0", height=1).pack(fill="x")

        # ── Rodapé ─────────────────────────────────────────────────────────────
        tk.Frame(inner, bg="#E0E0E0", height=1).pack(side="bottom", fill="x")

        footer = tk.Frame(inner, bg="#F5F5F5", height=46, cursor="hand2")
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)

        lbl_cancel = tk.Label(
            footer,
            text="CANCELAR (ESC)",
            font=("Roboto", 10, "bold"),
            fg="#757575",
            bg="#F5F5F5",
            cursor="hand2",
            letter_spacing=1,
        ) if False else tk.Label(
            footer,
            text="CANCELAR (ESC)",
            font=("Roboto", 10, "bold"),
            fg="#757575",
            bg="#F5F5F5",
            cursor="hand2",
        )
        lbl_cancel.pack(fill="both", expand=True)

        for w in (footer, lbl_cancel):
            w.bind("<Button-1>", lambda _: self.close())
            w.bind("<Enter>", lambda _: (footer.configure(bg="#EEEEEE"), lbl_cancel.configure(bg="#EEEEEE", fg="#424242")))
            w.bind("<Leave>", lambda _: (footer.configure(bg="#F5F5F5"), lbl_cancel.configure(bg="#F5F5F5", fg="#757575")))

        # ── Corpo: 5 Opções ───────────────────────────────────────────────────
        body = tk.Frame(inner, bg="#FFFFFF")
        body.pack(fill="both", expand=True)

        self._img_nota    = _make_gerar_nota_icon((22, 26))
        self._img_p_light = _make_printer_icon((24, 22), (33, 150, 243, 255))
        self._img_p_dark  = _make_printer_icon((24, 22), (21, 101, 192, 255))
        self._img_info    = _make_info_circle_icon((24, 24))
        self._img_cancel  = _make_cancel_circle_icon((24, 24))

        options = [
            ("Gerar Nota",          self._img_nota,    "(1)", "gerar_nota"),
            ("Relatório Gerencial", self._img_p_light, "(2)", "relatorio"),
            ("Pedidos",             self._img_p_dark,  "(3)", "pedidos"),
            ("Detalhes da venda",   self._img_info,    "(4)", "detalhes"),
            ("Cancelar",            self._img_cancel,  "(5)", "cancelar"),
        ]

        for text, img, shortcut, act_key in options:
            row_opt = tk.Frame(body, bg="#FFFFFF", height=50, cursor="hand2")
            row_opt.pack(fill="x")
            row_opt.pack_propagate(False)

            # Ícone — usa CTkLabel para suporte a CTkImage de alta resolução
            lbl_ic = ctk.CTkLabel(
                row_opt,
                image=img,
                text="",
                width=28,
                height=28,
                fg_color="transparent",
                cursor="hand2",
            )
            lbl_ic.pack(side="left", padx=(16, 12))

            # Texto da ação — Roboto 13, azul (#1565C0 fiel à referência)
            lbl_txt = tk.Label(
                row_opt,
                text=text,
                font=("Roboto", 13),
                fg="#1565C0",
                bg="#FFFFFF",
                cursor="hand2",
                anchor="w",
            )
            lbl_txt.pack(side="left", fill="both", expand=True)

            # Atalho — Roboto 12, cinza #9E9E9E (fiel à referência)
            lbl_sc = tk.Label(
                row_opt,
                text=shortcut,
                font=("Roboto", 12),
                fg="#9E9E9E",
                bg="#FFFFFF",
                cursor="hand2",
            )
            lbl_sc.pack(side="right", padx=(0, 18))

            handler = lambda a=act_key: self._exec_action(a)

            # Hover suave (#EEEEEE) em todos os widgets da linha
            hover_widgets = (row_opt, lbl_txt, lbl_sc)

            def _on_enter(e, r=row_opt, ws=hover_widgets):
                r.configure(bg="#EEEEEE")
                for w in ws:
                    w.configure(bg="#EEEEEE")

            def _on_leave(e, r=row_opt, ws=hover_widgets):
                r.configure(bg="#FFFFFF")
                for w in ws:
                    w.configure(bg="#FFFFFF")

            for w in (row_opt, lbl_ic, lbl_txt, lbl_sc):
                w.bind("<Enter>", _on_enter)
                w.bind("<Leave>", _on_leave)
                w.bind("<Button-1>", lambda _, h=handler: h())

    def _exec_action(self, action: str):
        if action == "cancelar":
            if bool(self.venda.get("cancelada") or self.venda.get("status") == "Cancelada"):
                self.close()
                self.on_action("ja_cancelada", self.venda)
                return

            def _on_confirm():
                self.close()
                self.on_action("cancelar", self.venda)

            def _on_close():
                try:
                    self.top.focus_force()
                    self.top.grab_set()
                except Exception:
                    pass

            ConfirmarCancelamentoPopup(
                parent=self._parent,
                venda=self.venda,
                on_confirm=_on_confirm,
                on_close=_on_close,
                over_window=self.top,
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
            self.top.destroy()
        except Exception:
            pass
        try:
            self._scrim.destroy()
        except Exception:
            pass


class AcoesVendaCanceladaPopup:
    """
    Popup de Ações para Venda já Cancelada — 100% fiel à imagem:
    - Apenas 2 opções: Detalhes da venda (1) e Cancelar (2)
    - Dimensões 345x224 (cabeçalho 68 + divisor + 2×48 opções + divisor + rodapé 56 + 2px borda)
    - Atalhos (1) e (2) em laranja #FB8C00
    """
    WIDTH  = 345
    HEIGHT = 224

    def __init__(self, parent, venda: dict, on_action=None):
        self._parent   = parent.winfo_toplevel()
        self.venda     = venda
        self.on_action = on_action or (lambda action, v: None)
        self._is_closed = False

        self._scrim = tk.Toplevel(self._parent)
        self._scrim.attributes("-alpha", 0.45)
        self._scrim.configure(bg="#000000")
        self._scrim.overrideredirect(True)
        self._update_scrim_geometry()
        _set_win32_owner(self._scrim, self._parent)
        self._scrim.bind("<Button-1>", lambda _: self.close())

        self.top = tk.Toplevel(self._parent)
        self.top.overrideredirect(True)
        self.top.configure(bg="#D0D0D0")
        self._center_popup()
        _set_win32_owner(self.top, self._parent)

        self._build_ui()

        self._scrim.lift(self._parent)
        self.top.lift(self._scrim)
        self.top.focus_force()

        self._resize_binding = self._parent.bind("<Configure>", self._on_parent_configure, add="+")

        self.top.bind("<Escape>", lambda _: (self.close(), "break")[1])
        self.top.bind("<Key-1>",  lambda _: self._exec_action("detalhes"))
        self.top.bind("<KP_1>",   lambda _: self._exec_action("detalhes"))
        self.top.bind("<Key-2>",  lambda _: self._exec_action("cancelar"))
        self.top.bind("<KP_2>",   lambda _: self._exec_action("cancelar"))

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
        x = rx + (rw - self.WIDTH)  // 2
        y = ry + (rh - self.HEIGHT) // 2
        self.top.geometry(f"{self.WIDTH}x{self.HEIGHT}+{x}+{y}")

    def _on_parent_configure(self, event=None):
        if self._is_closed:
            return
        try:
            self._update_scrim_geometry()
            self._center_popup()
        except Exception:
            pass

    def winfo_exists(self):
        return not self._is_closed and hasattr(self, "top") and self.top.winfo_exists()

    def _build_ui(self):
        inner = tk.Frame(self.top, bg="#FFFFFF")
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── Cabeçalho ──────────────────────────────────────────────────────────
        header = tk.Frame(inner, bg="#FFFFFF", height=68)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        num_venda = self.venda.get("numero", 1)
        tk.Label(
            header,
            text=f"Ações Venda Nº {num_venda}",
            font=("Roboto", 14, "bold"),
            fg="#212121",
            bg="#FFFFFF",
        ).pack(side="left", padx=(18, 0))

        btn_close = tk.Label(header, text="×", font=("Segoe UI", 16),
                             fg="#757575", bg="#FFFFFF", cursor="hand2")
        btn_close.pack(side="right", padx=(0, 16))
        btn_close.bind("<Button-1>", lambda _: self.close())
        btn_close.bind("<Enter>",    lambda _: btn_close.configure(fg="#212121"))
        btn_close.bind("<Leave>",    lambda _: btn_close.configure(fg="#757575"))

        tk.Frame(inner, bg="#E0E0E0", height=1).pack(fill="x")

        # ── Rodapé ─────────────────────────────────────────────────────────────
        tk.Frame(inner, bg="#E0E0E0", height=1).pack(side="bottom", fill="x")
        footer = tk.Frame(inner, bg="#F5F5F5", height=56, cursor="hand2")
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        lbl_cancel = tk.Label(footer, text="CANCELAR (ESC)",
                              font=("Roboto", 10, "bold"), fg="#757575",
                              bg="#F5F5F5", cursor="hand2")
        lbl_cancel.pack(fill="both", expand=True)
        for w in (footer, lbl_cancel):
            w.bind("<Button-1>", lambda _: self.close())
            w.bind("<Enter>",    lambda _: (footer.configure(bg="#EEEEEE"),    lbl_cancel.configure(bg="#EEEEEE",    fg="#424242")))
            w.bind("<Leave>",    lambda _: (footer.configure(bg="#F5F5F5"),    lbl_cancel.configure(bg="#F5F5F5",    fg="#757575")))

        # ── Corpo: 2 Opções ───────────────────────────────────────────────────
        body = tk.Frame(inner, bg="#FFFFFF")
        body.pack(fill="both", expand=True)

        self._img_info   = _make_info_circle_icon((24, 24))
        self._img_cancel = _make_cancel_circle_icon((24, 24))

        options = [
            ("Detalhes da venda", self._img_info,   "(1)", "detalhes"),
            ("Cancelar",          self._img_cancel, "(2)", "cancelar"),
        ]

        for text, img, shortcut, act_key in options:
            row_opt = tk.Frame(body, bg="#FFFFFF", height=48, cursor="hand2")
            row_opt.pack(fill="x")
            row_opt.pack_propagate(False)

            lbl_ic = ctk.CTkLabel(row_opt, image=img, text="", width=28, height=28,
                                  fg_color="transparent", cursor="hand2")
            lbl_ic.pack(side="left", padx=(16, 12))

            lbl_txt = tk.Label(row_opt, text=text, font=("Roboto", 13),
                               fg="#9E9E9E", bg="#FFFFFF", cursor="hand2", anchor="w")
            lbl_txt.pack(side="left", fill="both", expand=True)

            lbl_sc = tk.Label(row_opt, text=shortcut, font=("Roboto", 12),
                              fg="#9E9E9E", bg="#FFFFFF", cursor="hand2")
            lbl_sc.pack(side="right", padx=(0, 18))

            handler = lambda a=act_key: self._exec_action(a)
            hover_ws = (row_opt, lbl_txt, lbl_sc)

            def _on_enter(e, r=row_opt, ws=hover_ws):
                r.configure(bg="#EEEEEE")
                for w in ws:
                    w.configure(bg="#EEEEEE")

            def _on_leave(e, r=row_opt, ws=hover_ws):
                r.configure(bg="#FFFFFF")
                for w in ws:
                    w.configure(bg="#FFFFFF")

            for w in (row_opt, lbl_ic, lbl_txt, lbl_sc):
                w.bind("<Enter>",    _on_enter)
                w.bind("<Leave>",    _on_leave)
                w.bind("<Button-1>", lambda _, h=handler: h())

    def _exec_action(self, action: str):
        if action == "cancelar":
            # Venda já cancelada — avisa e fecha
            self.close()
            self.on_action("ja_cancelada", self.venda)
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
            self.top.destroy()
        except Exception:
            pass
        try:
            self._scrim.destroy()
        except Exception:
            pass


class ConfirmarCancelamentoPopup:
    """
    Popup Modal de Confirmação de Cancelamento de Venda:
    - Dimensões exatas: 400x110
    - Visual 100% idêntico à imagem de referência
    - Fundo escurecido semi-transparente (scrim alpha 0.40)
    - Mensagem centralizada: 'Você tem certeza que deseja cancelar esta venda?'
      Fonte: Segoe UI / Roboto tamanho 12, cor #333333
    - Linha divisória horizontal: 1px (#E0E0E0)
    - Dois botões inferiores divididos 50% / 50%:
      * CANCELAR (ESC): fundo #F5F5F5, texto #616161, fonte bold 10
      * SIM (ENTER): fundo #4CAF50, texto #FFFFFF, fonte bold 11
    - Teclas de atalho:
      * ESC fecha sem cancelar
      * ENTER / KP_Enter confirma o cancelamento
      * Clique fora (no scrim) cancela
    """
    WIDTH = 400
    HEIGHT = 110

    def __init__(self, parent, venda: dict, on_confirm=None, on_close=None, over_window=None):
        self._parent = parent.winfo_toplevel()
        self._over_window = over_window
        self.venda = venda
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
        self.top.configure(bg="#D0D0D0")
        self._center_popup()
        _set_win32_owner(self.top, self._parent)

        # 3. Constrói interface interna
        self._build_ui()

        # 4. Ordenação
        if self._over_window:
            try:
                self._scrim.lift(self._over_window)
            except Exception:
                self._scrim.lift(self._parent)
        else:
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
        inner = tk.Frame(self.top, bg="#FFFFFF", highlightthickness=1, highlightbackground="#D0D0D0")
        inner.pack(fill="both", expand=True)

        # ── Área da Mensagem (Cabeçalho 54px) ──
        msg_frame = tk.Frame(inner, bg="#FFFFFF", height=54)
        msg_frame.pack(side="top", fill="x")
        msg_frame.pack_propagate(False)

        lbl_msg = tk.Label(
            msg_frame,
            text="Você tem certeza que deseja cancelar esta venda?",
            font=_get_font(12),
            fg="#333333",
            bg="#FFFFFF",
        )
        lbl_msg.pack(fill="both", expand=True)

        # ── Divisória horizontal 1px ──
        div = tk.Frame(inner, bg="#E0E0E0", height=1)
        div.pack(side="top", fill="x")

        # ── Linha de Botões (55px) dividida 50% / 50% ──
        btn_row = tk.Frame(inner, bg="#FFFFFF", height=55)
        btn_row.pack(side="top", fill="both", expand=True)
        btn_row.pack_propagate(False)

        # Botão Esquerdo: CANCELAR (ESC)
        btn_cancel = tk.Frame(btn_row, bg="#F5F5F5", cursor="hand2")
        btn_cancel.pack(side="left", fill="both", expand=True)

        lbl_cancel = tk.Label(
            btn_cancel,
            text="CANCELAR (ESC)",
            font=_get_font(10, "bold"),
            fg="#616161",
            bg="#F5F5F5",
            cursor="hand2",
        )
        lbl_cancel.pack(fill="both", expand=True)

        def _cancel_enter(_):
            btn_cancel.configure(bg="#EEEEEE")
            lbl_cancel.configure(bg="#EEEEEE", fg="#333333")

        def _cancel_leave(_):
            btn_cancel.configure(bg="#F5F5F5")
            lbl_cancel.configure(bg="#F5F5F5", fg="#616161")

        for w in (btn_cancel, lbl_cancel):
            w.bind("<Enter>", _cancel_enter)
            w.bind("<Leave>", _cancel_leave)
            w.bind("<Button-1>", lambda _: self.close())

        # Botão Direito: SIM (ENTER)
        btn_sim = tk.Frame(btn_row, bg="#4CAF50", cursor="hand2")
        btn_sim.pack(side="left", fill="both", expand=True)

        lbl_sim = tk.Label(
            btn_sim,
            text="SIM (ENTER)",
            font=_get_font(11, "bold"),
            fg="#FFFFFF",
            bg="#4CAF50",
            cursor="hand2",
        )
        lbl_sim.pack(fill="both", expand=True)

        def _sim_enter(_):
            btn_sim.configure(bg="#43A047")
            lbl_sim.configure(bg="#43A047")

        def _sim_leave(_):
            btn_sim.configure(bg="#4CAF50")
            lbl_sim.configure(bg="#4CAF50")

        for w in (btn_sim, lbl_sim):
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
    "bar_bg":     "#F8FAFC",   # fundo barra superior
    "bar_divider":"#E2E8F0",   # divisores da barra superior
    "body_bg":    "#FFFFFF",   # fundo corpo
    "page_bg":    "#F3F5F9",   # fundo oficial da tela / página (config.COLORS['bg_screen'])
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
        self._vendas = []
        self._filtered_vendas = []
        self._search_term = ""
        self._is_placeholder = True
        self._filter_date_de = None
        self._filter_date_ate = None
        self._filtros_open = False
        self._is_placeholder_de = True
        self._is_placeholder_ate = True

        # Ícones vetoriais
        self._img_chevron  = _make_chevron_left((10, 14))
        self._img_search   = _make_search_icon((15, 15))
        self._img_filter   = _make_filter_icon((15, 13))
        self._img_kebab        = _make_kebab_icon((14, 18), color=(100, 116, 139, 255))
        self._img_kebab_muted  = _make_kebab_icon((14, 18), color=(180, 180, 180, 255))
        self._img_calendar     = _make_calendar_icon((16, 16))
        self._img_pag_prev     = _make_calendar_chevron("left", (6, 10), color=(148, 163, 184, 255))
        self._img_pag_next     = _make_calendar_chevron("right", (6, 10), color=(148, 163, 184, 255))

        self._build_ui()
        self.refresh_vendas()

    # ── Construção da UI ──────────────────────────────────────────────────────

    def _build_ui(self):
        self._build_top_bar()
        self._build_filter_panel()
        self._build_table_header()
        self._build_bottom_bar()
        self._build_table_body()

    def _build_top_bar(self):
        """Barra superior: VOLTAR · Buscar · Lupa · FILTROS · ZERAR NUMERAÇÃO"""
        bar = tk.Frame(self, bg=_C["bar_bg"], height=52)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)

        # ── Botão VOLTAR ──────────────────────────────────────────────────────
        btn_back = tk.Frame(bar, bg=_C["bar_bg"], cursor="hand2")
        btn_back.pack(side="left", padx=(12, 16), fill="y")

        lbl_arr = ctk.CTkLabel(
            btn_back,
            image=self._img_chevron,
            text="",
            width=11,
            height=15,
            fg_color="transparent"
        )
        lbl_arr.pack(side="left", padx=(4, 8))

        txt_box = tk.Frame(btn_back, bg=_C["bar_bg"])
        txt_box.pack(side="left")

        lbl_v = tk.Label(
            txt_box,
            text="VOLTAR",
            font=_get_font(10, "bold"),
            fg=_C["back_fg"],
            bg=_C["bar_bg"],
            bd=0,
            anchor="w",
        )
        lbl_v.pack(anchor="w")

        lbl_sc = tk.Label(
            txt_box,
            text="(SHIFT + ESC)",
            font=_get_font(8),
            fg=_C["shortcut_fg"],
            bg=_C["bar_bg"],
            bd=0,
            anchor="w",
        )
        lbl_sc.pack(anchor="w")

        for w in (btn_back, lbl_arr, txt_box, lbl_v, lbl_sc):
            w.bind("<Button-1>", lambda _: self._on_voltar())
            w.bind("<Enter>", lambda _: btn_back.configure(bg="#EFF6FF"))
            w.bind("<Leave>", lambda _: btn_back.configure(bg=_C["bar_bg"]))

        # Divisor vertical 1
        tk.Frame(bar, bg=_C["bar_divider"], width=1).pack(side="left", fill="y", pady=10)

        # ── Direita: ZERAR NUMERAÇÃO ──────────────────────────────────────────
        frame_zerar = tk.Frame(bar, bg=_C["bar_bg"], cursor="hand2")
        frame_zerar.pack(side="right", padx=(12, 16), fill="y")

        lbl_zerar = tk.Label(
            frame_zerar,
            text="ZERAR NUMERAÇÃO",
            font=_get_font(11, "bold"),
            fg=_C["blue"],
            bg=_C["bar_bg"],
            bd=0,
        )
        lbl_zerar.pack(side="right", pady=14)
        for w in (frame_zerar, lbl_zerar):
            w.bind("<Button-1>", lambda _: self._on_zerar_numeracao())
            w.bind("<Enter>", lambda _, z=lbl_zerar: z.configure(fg=_C["blue_hover"]))
            w.bind("<Leave>", lambda _, z=lbl_zerar: z.configure(fg=_C["blue"]))

        # Divisor vertical 3
        tk.Frame(bar, bg=_C["bar_divider"], width=1).pack(side="right", fill="y", pady=10)

        # ── FILTROS ───────────────────────────────────────────────────────────
        frame_filtros = tk.Frame(bar, bg=_C["bar_bg"], cursor="hand2")
        frame_filtros.pack(side="right", padx=(14, 14), fill="y")

        self._lbl_filtros_icon = ctk.CTkLabel(
            frame_filtros,
            image=self._img_filter,
            text="",
            width=16,
            height=14,
            fg_color="transparent"
        )
        self._lbl_filtros_icon.pack(side="right", padx=(5, 0))

        self._lbl_filtros = tk.Label(
            frame_filtros,
            text="FILTROS",
            font=_get_font(11, "bold"),
            fg=_C["filters_fg"],
            bg=_C["bar_bg"],
            bd=0,
        )
        self._lbl_filtros.pack(side="right")

        for w in (frame_filtros, self._lbl_filtros, self._lbl_filtros_icon):
            w.bind("<Button-1>", lambda _: self._on_filtros())

        # Divisor vertical 2
        tk.Frame(bar, bg=_C["bar_divider"], width=1).pack(side="right", fill="y", pady=10)

        # ── Campo Buscar ──────────────────────────────────────────────────────
        search_wrap = tk.Frame(bar, bg=_C["bar_bg"])
        search_wrap.pack(side="left", fill="both", expand=True, padx=16, pady=8)

        search_border = tk.Frame(search_wrap, bg=_C["bar_divider"], bd=0, height=36)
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
            font=_get_font(12),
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

        # Linha divisória inferior da barra
        tk.Frame(self, bg=_C["bar_divider"], height=1).pack(side="top", fill="x")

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

    def _build_table_header(self):
        """Cabeçalho fixo das colunas da tabela."""
        hdr = tk.Frame(self, bg=_C["header_bg"], height=28)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)

        # Colunas: relx, relwidth, label, anchor
        cols = [
            (0.013, 0.158, "Código",      "w"),
            (0.175, 0.157, "Data / Hora", "w"),
            (0.335, 0.232, "Cliente",     "w"),
            (0.572, 0.098, "Número",      "w"),
            (0.674, 0.138, "Valor",       "w"),
            (0.816, 0.118, "Nota Fiscal", "w"),
            (0.940, 0.050, "Ações",       "center"),
        ]

        for relx, relw, text, anchor in cols:
            tk.Label(
                hdr,
                text=text,
                font=_get_font(-11),
                fg=_C["header_fg"],
                bg=_C["header_bg"],
                bd=0,
                anchor=anchor,
            ).place(relx=relx, rely=0.0, relwidth=relw, relheight=1.0)

        tk.Frame(self, bg=_C["bar_divider"], height=1).pack(side="top", fill="x")

    def _build_bottom_bar(self):
        """Barra de paginação fixada na base com chevrons vetoriais perfeitamente alinhados."""
        self._bottom_bar = tk.Frame(self, bg=_C["body_bg"], height=38)
        self._bottom_bar.pack(side="bottom", fill="x")
        self._bottom_bar.pack_propagate(False)

        tk.Frame(self._bottom_bar, bg=_C["bar_divider"], height=1).pack(side="top", fill="x")

        self._bottom_bar_right_box = tk.Frame(self._bottom_bar, bg=_C["body_bg"])
        self._bottom_bar_right_box.pack(side="right", fill="y", padx=(0, 24))

        # ── Botão PRÓXIMO ──
        self._btn_next_box = tk.Frame(self._bottom_bar_right_box, bg=_C["body_bg"], cursor="hand2")
        self._btn_next_box.pack(side="right", padx=(16, 0))

        self._lbl_next = tk.Label(
            self._btn_next_box,
            text="PRÓXIMO",
            font=_get_font(10, "bold"),
            fg=_C["pag_btn_fg"],
            bg=_C["body_bg"],
            cursor="hand2",
        )
        self._lbl_next.pack(side="left", padx=(0, 4))

        self._ic_next = ctk.CTkLabel(
            self._btn_next_box,
            image=self._img_pag_next,
            text="",
            width=6,
            height=10,
            fg_color="transparent",
            cursor="hand2",
        )
        self._ic_next.pack(side="left")

        # ── Botão VOLTAR ──
        self._btn_prev_box = tk.Frame(self._bottom_bar_right_box, bg=_C["body_bg"], cursor="hand2")
        self._btn_prev_box.pack(side="right", padx=(16, 0))

        self._ic_prev = ctk.CTkLabel(
            self._btn_prev_box,
            image=self._img_pag_prev,
            text="",
            width=6,
            height=10,
            fg_color="transparent",
            cursor="hand2",
        )
        self._ic_prev.pack(side="left", padx=(0, 4))

        self._lbl_prev = tk.Label(
            self._btn_prev_box,
            text="VOLTAR",
            font=_get_font(10, "bold"),
            fg=_C["pag_btn_fg"],
            bg=_C["body_bg"],
            cursor="hand2",
        )
        self._lbl_prev.pack(side="left")

        # ── Texto "1 - 1 de 1" ──
        self._lbl_pagination = tk.Label(
            self._bottom_bar_right_box,
            text="1 - 1 de 1",
            font=_get_font(10),
            fg=_C["pag_fg"],
            bg=_C["body_bg"],
        )
        self._lbl_pagination.pack(side="right", padx=(0, 8))

    def _build_table_body(self):
        """Área scrollável das linhas de venda."""
        self._canvas_container = tk.Frame(self, bg=_C["body_bg"])
        self._canvas_container.pack(side="top", fill="both", expand=True)

        self._canvas = tk.Canvas(
            self._canvas_container,
            bg=_C["body_bg"],
            bd=0,
            highlightthickness=0,
        )
        self._scrollbar = tk.Scrollbar(
            self._canvas_container,
            orient="vertical",
            command=self._canvas.yview,
        )
        self._canvas.configure(yscrollcommand=self._scrollbar.set)

        self._table_rows_frame = tk.Frame(self._canvas, bg=_C["body_bg"])
        self._window_id = self._canvas.create_window(
            (0, 0), window=self._table_rows_frame, anchor="nw"
        )

        self._table_rows_frame.bind("<Configure>", self._on_frame_configure)
        self._canvas.bind("<Configure>", self._on_canvas_configure)
        self._canvas.pack(side="left", fill="both", expand=True)

        self._canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _on_frame_configure(self, event=None):
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self._canvas.itemconfig(self._window_id, width=event.width)

    def _on_mousewheel(self, event):
        if not self.winfo_ismapped():
            return
        try:
            self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except Exception:
            pass

    # ── Dados e Renderização ──────────────────────────────────────────────────

    def refresh_vendas(self):
        self._vendas = get_ultimas_vendas()
        self._apply_filter()

    def _apply_filter(self):
        term = self._search_term.strip().lower()
        de_date = self._filter_date_de
        ate_date = self._filter_date_ate

        filtered = []
        for v in self._vendas:
            # 1. Filtro por período de data
            if de_date or ate_date:
                v_date = _parse_date(v.get("data_hora", ""))
                if v_date:
                    if de_date and v_date < de_date:
                        continue
                    if ate_date and v_date > ate_date:
                        continue
                else:
                    continue

            # 2. Filtro por busca textual
            if term and not self._is_placeholder:
                haystack = " ".join([
                    str(v.get("codigo", "")),
                    str(v.get("data_hora", "")),
                    str(v.get("cliente", "")),
                    str(v.get("numero", "")),
                    str(v.get("nota_fiscal", "")),
                    f"{v.get('valor', 0.0):.2f}".replace(".", ","),
                ]).lower()
                if term not in haystack:
                    continue

            filtered.append(v)

        self._filtered_vendas = filtered
        self._render_rows()
        self._update_pagination()

    def _render_rows(self):
        for child in self._table_rows_frame.winfo_children():
            child.destroy()

        if not self._filtered_vendas:
            # Fundo quando não há pedidos: idêntico ao fundo da página (#F3F5F9)
            bg_empty = _C["page_bg"]
            self._table_rows_frame.configure(bg=bg_empty)
            self._canvas.configure(bg=bg_empty)
            self._canvas_container.configure(bg=bg_empty)
            if hasattr(self, "_bottom_bar"):
                self._bottom_bar.configure(bg=bg_empty)
            if hasattr(self, "_bottom_bar_right_box"):
                self._bottom_bar_right_box.configure(bg=bg_empty)
            if hasattr(self, "_btn_next_box"):
                self._btn_next_box.configure(bg=bg_empty)
            if hasattr(self, "_lbl_next"):
                self._lbl_next.configure(bg=bg_empty)
            if hasattr(self, "_btn_prev_box"):
                self._btn_prev_box.configure(bg=bg_empty)
            if hasattr(self, "_lbl_prev"):
                self._lbl_prev.configure(bg=bg_empty)
            if hasattr(self, "_lbl_pagination"):
                self._lbl_pagination.configure(bg=bg_empty)

            tk.Label(
                self._table_rows_frame,
                text="Sem dados para mostrar",
                font=_get_font(-11),
                fg=_C["empty_fg"],
                bg=bg_empty,
                pady=12,
            ).pack(fill="x")
            return

        # Restaura fundo padrão da tabela quando há pedidos
        bg_body = _C["body_bg"]
        self._table_rows_frame.configure(bg=bg_body)
        self._canvas.configure(bg=bg_body)
        self._canvas_container.configure(bg=bg_body)
        if hasattr(self, "_bottom_bar"):
            self._bottom_bar.configure(bg=bg_body)
        if hasattr(self, "_bottom_bar_right_box"):
            self._bottom_bar_right_box.configure(bg=bg_body)
        if hasattr(self, "_btn_next_box"):
            self._btn_next_box.configure(bg=bg_body)
        if hasattr(self, "_lbl_next"):
            self._lbl_next.configure(bg=bg_body)
        if hasattr(self, "_btn_prev_box"):
            self._btn_prev_box.configure(bg=bg_body)
        if hasattr(self, "_lbl_prev"):
            self._lbl_prev.configure(bg=bg_body)
        if hasattr(self, "_lbl_pagination"):
            self._lbl_pagination.configure(bg=bg_body)

        for idx, venda in enumerate(self._filtered_vendas):
            self._render_single_row(venda, idx)

    def _render_single_row(self, venda: dict, idx: int):
        is_cancelada = bool(venda.get("cancelada") or venda.get("status") == "Cancelada")

        if is_cancelada:
            # Linha cancelada: fundo branco e texto cinza claro #C8C8C8 (100% fiel à imagem)
            row_bg = _C["row_canceled_bg"]
            hover_bg = _C["row_canceled_hover"]
            text_fg = _C["row_canceled_fg"]
            num_fg = _C["row_canceled_fg"]
            num_weight = "normal"
            kebab_img = self._img_kebab_muted
        else:
            # Zebra striping: linha 0, 2, 4… → #EEEEEE  |  linha 1, 3, 5… → #FFFFFF
            row_bg = _C["row_even"] if idx % 2 == 0 else _C["row_odd"]
            hover_bg = _C["row_hover_even"] if idx % 2 == 0 else _C["row_hover_odd"]
            text_fg = _C["row_fg"]
            num_fg = _C["row_num_fg"]
            num_weight = "bold"
            kebab_img = self._img_kebab

        row = tk.Frame(self._table_rows_frame, bg=row_bg, height=34)
        row.pack(fill="x")
        row.pack_propagate(False)

        codigo    = str(venda.get("codigo", ""))
        data_hora = str(venda.get("data_hora", ""))
        cliente   = str(venda.get("cliente", "Consumidor Final - Padrão"))
        numero    = str(venda.get("numero", ""))

        try:
            val_f = float(venda.get("valor", 0.0))
            # Formato brasileiro: R$ 22,90
            valor_str = "R$ " + f"{val_f:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        except (ValueError, TypeError):
            valor_str = "R$ 0,00"

        nota_fiscal = str(venda.get("nota_fiscal", "Pendente"))

        # ── Labels de cada coluna ──────────────────────────────────────────
        lbl_cod = tk.Label(row, text=codigo, font=_get_font(-11),
                           fg=text_fg, bg=row_bg, anchor="w", bd=0)
        lbl_cod.place(relx=0.013, rely=0.0, relwidth=0.158, relheight=1.0)

        lbl_dt = tk.Label(row, text=data_hora, font=_get_font(-11),
                          fg=text_fg, bg=row_bg, anchor="w", bd=0)
        lbl_dt.place(relx=0.175, rely=0.0, relwidth=0.157, relheight=1.0)

        lbl_cli = tk.Label(row, text=cliente, font=_get_font(-11),
                           fg=text_fg, bg=row_bg, anchor="w", bd=0)
        lbl_cli.place(relx=0.335, rely=0.0, relwidth=0.232, relheight=1.0)

        lbl_num = tk.Label(row, text=numero, font=_get_font(-11, num_weight),
                           fg=num_fg, bg=row_bg, anchor="w", bd=0)
        lbl_num.place(relx=0.572, rely=0.0, relwidth=0.098, relheight=1.0)

        lbl_val = tk.Label(row, text=valor_str, font=_get_font(-11),
                           fg=text_fg, bg=row_bg, anchor="w", bd=0)
        lbl_val.place(relx=0.674, rely=0.0, relwidth=0.138, relheight=1.0)

        # Badge Nota Fiscal (Pendente: laranja, Emitida: verde)
        if nota_fiscal == "Emitida":
            badge_border = "#4CAF50"
            badge_fg = "#2E7D32"
        else:
            badge_border = _C["badge_border"]
            badge_fg = _C["badge_fg"]

        nf_frame = tk.Frame(
            row, bg=row_bg,
            highlightthickness=1,
            highlightbackground=badge_border,
            highlightcolor=badge_border,
            bd=0,
        )
        nf_frame.place(relx=0.816, rely=0.5, anchor="w", width=68, height=20)

        lbl_nf = tk.Label(
            nf_frame, text=nota_fiscal,
            font=_get_font(-10, "bold"),
            fg=badge_fg, bg=row_bg, bd=0,
        )
        lbl_nf.pack(fill="both", expand=True)

        # Kebab ⋮
        btn_kebab = ctk.CTkLabel(
            row, image=kebab_img, text="",
            width=18, height=22,
            fg_color="transparent", cursor="hand2",
        )
        btn_kebab.place(relx=0.965, rely=0.5, anchor="center")
        btn_kebab.bind("<Button-1>", lambda e, v=venda: self._show_kebab_menu(e, v))

        # Divisor inferior
        tk.Frame(row, bg=_C["row_div"], height=1).pack(side="bottom", fill="x")

        # Linhas de strikethrough por coluna: largura exata do texto de cada label
        strikethroughs = []
        if is_cancelada:
            text_labels = [lbl_cod, lbl_dt, lbl_cli, lbl_num, lbl_val, lbl_nf]
            for lbl in text_labels:
                st = tk.Frame(row, bg="#C8C8C8", height=1)
                strikethroughs.append((lbl, st))

            def _place_strikethroughs(event=None):
                row.update_idletasks()
                row_w = row.winfo_width()
                if row_w <= 1:
                    return
                row_rx = row.winfo_rootx()
                for lbl, st in strikethroughs:
                    try:
                        font_obj = tkfont.Font(font=lbl.cget("font"))
                        txt_w = font_obj.measure(lbl.cget("text"))
                        # Posição x do label relativa ao row (funciona com labels aninhados)
                        lbl_abs_x = lbl.winfo_rootx() - row_rx
                        lbl_w = lbl.winfo_width()
                        # Compensar alinhamento central (badge Nota Fiscal é center)
                        anchor = lbl.cget("anchor") if lbl.keys().__contains__("anchor") else "center"
                        if anchor in ("center", ""):
                            offset = max(0, (lbl_w - txt_w) // 2)
                        else:
                            offset = 0
                        st.place(x=lbl_abs_x + offset, rely=0.5, width=txt_w, height=1)
                    except Exception:
                        pass

            row.bind("<Configure>", _place_strikethroughs, add="+")

        # Hover suave e sem flicker entre widgets da linha
        all_row_widgets = [row, lbl_cod, lbl_dt, lbl_cli, lbl_num, lbl_val, nf_frame, lbl_nf, btn_kebab]
        if is_cancelada:
            all_row_widgets.extend(st for _, st in strikethroughs)

        def _set_row_bg(color):
            row.configure(bg=color)
            for w in (lbl_cod, lbl_dt, lbl_cli, lbl_num, lbl_val, nf_frame, lbl_nf):
                try:
                    w.configure(bg=color)
                except Exception:
                    pass

        def _enter(e):
            _set_row_bg(hover_bg)

        def _leave(e):
            try:
                x, y = row.winfo_pointerxy()
                rx, ry = row.winfo_rootx(), row.winfo_rooty()
                rw, rh = row.winfo_width(), row.winfo_height()
                if rx <= x < rx + rw and ry <= y < ry + rh:
                    return
            except Exception:
                pass
            _set_row_bg(row_bg)

        for w in all_row_widgets:
            w.bind("<Enter>", _enter, add="+")
            w.bind("<Leave>", _leave, add="+")

    def _update_pagination(self):
        total = len(self._filtered_vendas)
        if total == 0:
            self._lbl_pagination.configure(text="0 - 0 de 0")
        else:
            self._lbl_pagination.configure(text=f"1 - {total} de {total}")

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
            self._lbl_filtros.configure(fg=_C["filters_fg"])
        else:
            self._filter_panel.place(x=0, y=53, relwidth=1.0, height=124)
            self._filter_panel.lift()
            self._filtros_open = True
            self._lbl_filtros.configure(fg=_C["blue"])

    def _on_aplicar_filtros(self):
        de_str = self._entry_de.get().strip() if not self._is_placeholder_de else ""
        ate_str = self._entry_ate.get().strip() if not self._is_placeholder_ate else ""

        self._filter_date_de = _parse_date(de_str) if de_str else None
        self._filter_date_ate = _parse_date(ate_str) if ate_str else None

        self._apply_filter()

        # Fecha a sobreposição para revelar a tabela de pedidos
        self._filter_panel.place_forget()
        self._filtros_open = False
        self._lbl_filtros.configure(fg=_C["filters_fg"])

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

        is_cancelada = bool(venda.get("cancelada") or venda.get("status") == "Cancelada")
        if is_cancelada:
            self._active_popup = AcoesVendaCanceladaPopup(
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

        if action == "gerar_nota":
            emitir_nota_fiscal(codigo)
            self.refresh_vendas()
            if hasattr(self._app, "show_toast"):
                self._app.show_toast(f"Nota fiscal da venda Nº {numero} gerada com sucesso!")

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
        dialog = ctk.CTkToplevel(self)
        dialog.title(f"Detalhes — Venda #{venda.get('numero')}")
        dialog.geometry("480x420")
        dialog.resizable(False, False)
        dialog.configure(fg_color="#FFFFFF")
        dialog.transient(self)
        dialog.grab_set()

        dialog.update_idletasks()
        rx = self.winfo_rootx() + (self.winfo_width() // 2) - 240
        ry = self.winfo_rooty() + (self.winfo_height() // 2) - 210
        dialog.geometry(f"+{max(0, rx)}+{max(0, ry)}")

        container = tk.Frame(dialog, bg="#FFFFFF", padx=28, pady=22)
        container.pack(fill="both", expand=True)

        tk.Label(
            container,
            text=f"Venda #{venda.get('numero')} · Código {venda.get('codigo')}",
            font=_get_font(14, "bold"), fg="#1A202C", bg="#FFFFFF",
        ).pack(anchor="w")

        tk.Label(
            container,
            text=f"{venda.get('data_hora')} · Cliente: {venda.get('cliente')}",
            font=_get_font(11), fg="#718096", bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 16))

        tk.Frame(container, bg=_C["bar_divider"], height=1).pack(fill="x", pady=(0, 10))

        tk.Label(container, text="Itens da Venda:", font=_get_font(11, "bold"),
                 fg="#2D3748", bg="#FFFFFF").pack(anchor="w", pady=(0, 6))

        items_frame = tk.Frame(container, bg="#F8FAFC", bd=1, relief="solid")
        items_frame.pack(fill="both", expand=True, pady=(0, 14))

        itens = venda.get("itens", [])
        if not itens:
            tk.Label(items_frame, text="Nenhum item discriminado.",
                     bg="#F8FAFC", fg=_C["empty_fg"], font=_get_font(11)).pack(pady=10)
        else:
            for it in itens:
                r = tk.Frame(items_frame, bg="#F8FAFC")
                r.pack(fill="x", padx=12, pady=5)
                qtd = it.get("quantidade", 1.0)
                tot = it.get("total", it.get("preco", 0.0) * qtd)
                tot_str = "R$ " + f"{tot:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
                tk.Label(r, text=f"{qtd}x  {it.get('nome', 'Item')}",
                         font=_get_font(11), fg="#2D3748", bg="#F8FAFC").pack(side="left")
                tk.Label(r, text=tot_str,
                         font=_get_font(11, "bold"), fg="#1A202C", bg="#F8FAFC").pack(side="right")

        val = venda.get("valor", 0.0)
        val_str = "R$ " + f"{val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        tot_frame = tk.Frame(container, bg="#FFFFFF")
        tot_frame.pack(fill="x", pady=(0, 16))
        tk.Label(tot_frame, text="Total Líquido:", font=_get_font(12, "bold"),
                 fg="#2D3748", bg="#FFFFFF").pack(side="left")
        tk.Label(tot_frame, text=val_str, font=_get_font(14, "bold"),
                 fg=_C["blue"], bg="#FFFFFF").pack(side="right")

        ctk.CTkButton(
            container, text="FECHAR",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=_C["blue"], text_color="#FFFFFF",
            hover_color=_C["blue_hover"], height=36, corner_radius=4,
            command=dialog.destroy,
        ).pack(fill="x")

    def _reimprimir_comprovante(self, venda: dict):
        if hasattr(self._app, "show_toast"):
            self._app.show_toast("Comprovante enviado para impressão!")

    def _cancelar_venda(self, venda: dict):
        if cancelar_venda(str(venda.get("codigo"))):
            self.refresh_vendas()
            if hasattr(self._app, "show_toast"):
                self._app.show_toast("Venda cancelada com sucesso!")
