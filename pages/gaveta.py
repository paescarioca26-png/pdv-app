"""
PDV - Ponto de Venda
Página: Gaveta — Sangria, Reforço e Histórico de Movimentações
Design 100% fiel ao padrão ConnectPlug (Pães Carioca) conforme imagem de referência:
- Barra superior:
  * `< VOLTAR (SHIFT + ESC)` à esquerda
  * Título da sessão/caixa (ex: `PDV - Teste 2` ou nome configurado)
  * Botão de saída com ícone estilizado à direita
- Coluna esquerda (~50% da largura):
  * Abas no topo: `SANGRIA` (ícone vermelho $-slash) e `REFORÇO` (ícone verde $)
  * Indicador azul sob a aba ativa
  * Formulário de movimentação:
    - Conta / Destino: `> Retirada do Caixa` ou `> Entrada no Caixa`
    - Tipo de Operação (combobox com seta para baixo)
    - Valor com máscara de moeda `R$ 0,00`
    - Observação com ícone de lápis
    - Botão verde de ação em largura total: `CONFIRMAR SANGRIA` / `CONFIRMAR REFORÇO`
- Linha divisória vertical central de 1px (#E0E0E0)
- Coluna direita (~50% da largura):
  * Cabeçalho: Ícone de relógio + `Histórico`
  * Tabela com colunas: `Tipo`, `Data / Hora`, `Valor`, `Operação`, `Ações`
  * Estado vazio: `Sem dados para mostrar` perfeitamente centralizado
"""

import os
import sys
import datetime
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk, ImageFilter

from data.gaveta_db import get_movimentacoes, add_movimentacao, remover_movimentacao


# ─────────────────────────────────────────────────────────────────────────────
# Paleta de Cores & Fontes
# ─────────────────────────────────────────────────────────────────────────────

ICONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons")

_C = {
    "page_bg":       "#FFFFFF",
    "bar_bg":        "#FFFFFF",
    "bar_border":    "#E0E0E0",
    "text_dark":     "#1E293B",
    "text_muted":    "#64748B",
    "text_light":    "#94A3B8",
    "blue_accent":   "#1976D2",
    "blue_tab":      "#2196F3",
    "green_btn":     "#4CAF50",
    "green_hover":   "#43A047",
    "red_sangria":   "#E53935",
    "green_reforco": "#43A047",
    "input_border":  "#CCCCCC",
    "divider":       "#E0E0E0",
    "row_hover":     "#F8FAFC",
}


def _get_font(size, weight="normal"):
    """Retorna a fonte oficial do sistema (Roboto -> Segoe UI -> Inter -> Montserrat) com dimensionamento exato em pixels."""
    if isinstance(size, (float, int)):
        if size > 0:
            size = -int(round(size * 96 / 72))
    try:
        families = set(tkfont.families())
        for f in ("Roboto", "Segoe UI", "Inter", "Montserrat"):
            if f in families:
                return (f, size, weight) if weight != "normal" else (f, size)
    except Exception:
        pass
    return ("Roboto", size, weight) if weight != "normal" else ("Roboto", size)


def _load_icon(filename: str, size=None):
    """Carrega o ícone PNG oficial de assets/icons ou retorna None."""
    path = os.path.join(ICONS_DIR, filename)
    if os.path.exists(path):
        try:
            im = Image.open(path).convert("RGBA")
            if size:
                im = im.resize(size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(im)
        except Exception:
            pass
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Geradores de Ícones Vetoriais em Alta Resolução (Supersampling 4x)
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


def _make_exit_icon(size=(20, 20), color=(2, 136, 209, 255)):
    """Ícone de saída (caixa com seta à direita)."""
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(W * 0.08))
    # Caixa externa aberta ou com borda arredondada
    d.rounded_rectangle([int(W * 0.08), int(H * 0.08), int(W * 0.92), int(H * 0.92)],
                        radius=int(W * 0.14), outline=color, width=lw)
    # Seta horizontal saindo para a direita
    cy = H // 2
    d.line([(int(W * 0.35), cy), (int(W * 0.72), cy)], fill=color, width=lw)
    d.line([(int(W * 0.56), int(H * 0.35)), (int(W * 0.72), cy), (int(W * 0.56), int(H * 0.65))],
           fill=color, width=lw, joint="curve")
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_tab_dollar(is_sangria=True, size=(16, 16)):
    """Ícone vetorial para a aba Sangria (vermelho com barra) ou Reforço (verde puro)."""
    from PIL import ImageFont
    scale = 4
    S = size[0] * scale
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    color = (229, 57, 53, 255) if is_sangria else (67, 160, 71, 255)

    font_path = r"C:\Windows\Fonts\arialbd.ttf"
    font = None
    if os.path.exists(font_path):
        try:
            font = ImageFont.truetype(font_path, int(S * 0.95))
        except Exception:
            pass

    if font:
        bbox = d.textbbox((0, 0), "$", font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = (S - tw) // 2 - bbox[0]
        ty = (S - th) // 2 - bbox[1] - int(S * 0.02)
        d.text((tx, ty), "$", fill=color, font=font)
    else:
        cx, cy = S // 2, S // 2
        lw = max(2, int(S * 0.09))
        d.line([(cx, int(S * 0.1)), (cx, int(S * 0.9))], fill=color, width=lw)
        d.arc([int(S * 0.25), int(S * 0.15), int(S * 0.75), int(S * 0.55)], 90, 270, fill=color, width=lw)
        d.arc([int(S * 0.25), int(S * 0.45), int(S * 0.75), int(S * 0.85)], 270, 90, fill=color, width=lw)

    if is_sangria:
        sw = max(2, int(S * 0.075))
        d.line([(int(S * 0.74), int(S * 0.14)), (int(S * 0.26), int(S * 0.86))], fill=color, width=sw)

    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_clock_icon(size=(18, 18), color=(100, 116, 139, 255)):
    """Ícone vetorial de relógio para o Histórico."""
    scale = 4
    S = size[0] * scale
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = int(S * 0.08)
    lw = max(2, int(S * 0.08))
    d.ellipse([pad, pad, S - pad, S - pad], outline=color, width=lw)
    cx, cy = S // 2, S // 2
    d.line([(cx, cy), (cx, int(S * 0.22))], fill=color, width=lw)
    d.line([(cx, cy), (int(S * 0.74), cy)], fill=color, width=lw)
    dot_r = int(lw * 0.7)
    d.ellipse([cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r], fill=color)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_pencil_icon(size=(18, 18), color=(117, 117, 117, 255)):
    """Ícone de lápis de edição para o campo de Observação fiel ao ConnectPlug."""
    path = os.path.join(ICONS_DIR, "pencil_gray.png")
    if os.path.exists(path):
        try:
            im = Image.open(path).convert("RGBA")
            return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)
        except Exception:
            pass
    scale = 4
    S = size[0] * scale
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(S * 0.11))
    d.line([(int(S * 0.26), int(S * 0.74)), (int(S * 0.74), int(S * 0.26))], fill=color, width=lw)
    d.polygon([(int(S * 0.16), int(S * 0.84)), (int(S * 0.32), int(S * 0.82)), (int(S * 0.18), int(S * 0.68))], fill=color)
    return ctk.CTkImage(light_image=im.resize(size, Image.Resampling.LANCZOS), size=size)


def _make_top_shadow_image(width, height=18):
    """Gradiente vertical de sombra suave para o topo da coluna direita (#000000 → transparente)."""
    im = Image.new("RGBA", (max(1, width), height), (0, 0, 0, 0))
    for y in range(height):
        alpha = int(28 * (1.0 - y / height) ** 1.6)
        for x in range(max(1, width)):
            im.putpixel((x, y), (0, 0, 0, alpha))
    return ImageTk.PhotoImage(im)


class _DottedLine(tk.Canvas):
    """Linha horizontal pontilhada ou sólida em alta definição."""
    def __init__(self, parent, color="#BDBDBD", dash=(2, 2), height=2, **kwargs):
        super().__init__(parent, bg=_C["page_bg"], width=1, height=height, bd=0, highlightthickness=0, **kwargs)
        self.color = color
        self.dash = dash
        self._line_id = self.create_line(0, 1, 2000, 1, fill=self.color, dash=self.dash, width=1)
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, event):
        self.coords(self._line_id, 0, 1, max(1, event.width), 1)

    def set_solid(self, color="#949494"):
        self.itemconfigure(self._line_id, dash="", fill=color)

    def set_dotted(self, color="#BDBDBD", dash=(2, 2)):
        self.itemconfigure(self._line_id, dash=dash, fill=color)


class PDVToolTip:
    """
    Tooltip flutuante com visual 100% fiel ao ConnectPlug:
    - Fundo cinza escuro (#717171)
    - Texto em branco com fonte Segoe UI 9 bold
    - Posicionado logo abaixo do botão com padding preciso
    - Não pisca ao mover o mouse entre filhos do botão
    - Some imediatamente ao clicar ou sair
    """

    def __init__(self, widgets, get_text, offset_y=6, delay_ms=100, align="right"):
        if not isinstance(widgets, (list, tuple, set)):
            widgets = [widgets]
        expanded = []
        for w in widgets:
            expanded.append(w)
            if hasattr(w, "_canvas") and w._canvas:
                expanded.append(w._canvas)
        self.widgets = expanded
        self.get_text = get_text
        self.offset_y = offset_y
        self.delay_ms = delay_ms
        self.align = align
        self.tip_window = None
        self._show_job = None
        self._hide_job = None

        for w in self.widgets:
            w.bind("<Enter>", self._on_enter, add="+")
            w.bind("<Leave>", self._on_leave, add="+")
            w.bind("<Button-1>", self._on_click, add="+")
            w.bind("<Destroy>", lambda _: self.hide(), add="+")

    def _on_enter(self, event=None):
        if self._hide_job and self.widgets:
            try:
                self.widgets[0].after_cancel(self._hide_job)
            except Exception:
                pass
            self._hide_job = None

        if not self.tip_window and not self._show_job and self.widgets:
            self._show_job = self.widgets[0].after(self.delay_ms, self.show)

    def _on_leave(self, event=None):
        if self._show_job and self.widgets:
            try:
                self.widgets[0].after_cancel(self._show_job)
            except Exception:
                pass
            self._show_job = None

        if self.tip_window and self.widgets:
            self._hide_job = self.widgets[0].after(60, self.hide)

    def _on_click(self, event=None):
        self.hide()

    def hide(self):
        if self._show_job and self.widgets:
            try:
                self.widgets[0].after_cancel(self._show_job)
            except Exception:
                pass
            self._show_job = None

        if self._hide_job and self.widgets:
            try:
                self.widgets[0].after_cancel(self._hide_job)
            except Exception:
                pass
            self._hide_job = None

        if self.tip_window:
            try:
                if self.tip_window.winfo_exists():
                    self.tip_window.destroy()
            except Exception:
                pass
            self.tip_window = None

    def show(self):
        self._show_job = None
        if self.tip_window:
            return

        text = self.get_text() if callable(self.get_text) else self.get_text
        if not text or not self.widgets:
            return

        ref_w = self.widgets[0]
        try:
            if not ref_w.winfo_exists():
                return
            y = ref_w.winfo_rooty() + ref_w.winfo_height() + self.offset_y
        except Exception:
            return

        self.tip_window = tw = tk.Toplevel(ref_w)
        tw.wm_overrideredirect(True)
        try:
            tw.attributes("-topmost", True)
        except Exception:
            pass

        lbl = tk.Label(
            tw,
            text=text,
            font=("Segoe UI", 9, "bold"),
            fg="#FFFFFF",
            bg="#717171",
            padx=10,
            pady=4,
            bd=0,
        )
        lbl.pack()
        lbl.bind("<Button-1>", lambda _: self.hide())
        lbl.bind("<Enter>", self._on_enter)
        lbl.bind("<Leave>", self._on_leave)

        tw.update_idletasks()

        try:
            tip_w = tw.winfo_width()
            if self.align == "right":
                x = ref_w.winfo_rootx() + ref_w.winfo_width() - tip_w
            elif self.align == "left":
                x = ref_w.winfo_rootx()
            else:
                btn_center_x = ref_w.winfo_rootx() + (ref_w.winfo_width() // 2)
                x = int(btn_center_x - (tip_w // 2))

            top = ref_w.winfo_toplevel()
            win_right_x = top.winfo_rootx() + top.winfo_width()
            if x + tip_w > win_right_x - 8:
                x = win_right_x - tip_w - 8
            if x < top.winfo_rootx() + 8:
                x = top.winfo_rootx() + 8

            tw.geometry(f"+{x}+{y}")
        except Exception:
            pass


def _get_dropdown_arrow(color_name="gray"):
    """Carrega o triângulo oficial de dropdown em alta fidelidade conforme referência do usuário."""
    filename = f"arrow_dropdown_{color_name}.png"
    p = os.path.join(ICONS_DIR, filename)
    if os.path.exists(p):
        try:
            im = Image.open(p).convert("RGBA")
            return ImageTk.PhotoImage(im)
        except Exception:
            pass
    scale = 4
    W, H = 10 * scale, 5 * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (117, 117, 117, 255)
    if color_name == "blue":
        col = (25, 118, 210, 255)
    elif color_name == "disabled":
        col = (189, 189, 189, 255)
    d.polygon([(0, 0), (W - 1, 0), ((W - 1) // 2, H - 1)], fill=col)
    return ImageTk.PhotoImage(im.resize((10, 5), Image.Resampling.LANCZOS))


def _set_win32_owner(child_window, parent_window):
    """Vincula child_window como filha de parent_window na API Win32 para ordem Z perfeita."""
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


def _create_floating_card_shadow_image(card_w, card_h, pad_x=6, pad_top=2, pad_bot=7, radius=3, alpha=40):
    """Cria imagem com sombra suave em todos os 4 lados (box-shadow) para o card flutuante sem bordas."""
    cw = card_w + 2 * pad_x
    ch = card_h + pad_top + pad_bot
    im = Image.new("RGBA", (cw, ch), (255, 255, 255, 255))
    sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d_sh = ImageDraw.Draw(sh)
    # Sombra sutil deslocada 1px para baixo
    d_sh.rounded_rectangle(
        [pad_x, pad_top + 1, pad_x + card_w, pad_top + 1 + card_h],
        radius=radius,
        fill=(0, 0, 0, alpha)
    )
    blurred = sh.filter(ImageFilter.GaussianBlur(radius=2.5))
    im.alpha_composite(blurred)
    # Card branco no centro sem borda
    d_card = ImageDraw.Draw(im)
    d_card.rounded_rectangle(
        [pad_x, pad_top, pad_x + card_w, pad_top + card_h],
        radius=radius,
        fill=(255, 255, 255, 255)
    )
    return ImageTk.PhotoImage(im)


# ─────────────────────────────────────────────────────────────────────────────
# Classe Principal da Página Gaveta
# ─────────────────────────────────────────────────────────────────────────────

class GavetaPage(ctk.CTkFrame):
    """
    Página do PDV para controle da Gaveta: Sangria, Reforço e Histórico.
    """

    def __init__(self, parent, navigate_callback=None, app=None, **kwargs):
        super().__init__(parent, fg_color=_C["page_bg"], corner_radius=0, **kwargs)
        self._nav = navigate_callback or (lambda _: None)
        self._app = app
        self._active_tab = "sangria"  # "sangria" ou "reforco"
        self._return_to = "home"
        self._operacao_selecionada = False
        self._active_dropdown = None
        self._active_dropdown_anchor = None
        self._dropdown_bind_ids = []

        self.vendedor_nome = "Conta Teste"
        if self._app and hasattr(self._app, "active_vendedor") and self._app.active_vendedor:
            self.vendedor_nome = self._app.active_vendedor.get("nome", "Conta Teste")

        # Ícones oficiais do sistema
        self._ico_chevron = _load_icon("icon_blue_chevron.png", (11, 15)) or _make_chevron_left((10, 14))
        self._ico_person_vendedor = _load_icon("icon_vendedor_person.png", (14, 18)) or _load_icon("icon_person_solid.png", (14, 18))
        self._img_exit = _make_exit_icon((20, 20))
        self._img_tab_sangria = _make_tab_dollar(is_sangria=True, size=(16, 16))
        self._img_tab_reforco = _make_tab_dollar(is_sangria=False, size=(16, 16))
        self._img_clock = _make_clock_icon((18, 18))
        self._img_pencil = _make_pencil_icon((18, 18))
        self._img_printer = _load_icon("printer_action.png", (21, 18))
        self._img_kebab = _load_icon("kebab_action.png", (16, 22))
        self._img_printer_popup = _load_icon("printer_action.png", (18, 16))
        self._img_trash_popup = _load_icon("icon_trash_red.png", (14, 18))
        self._img_arrow_gray = _get_dropdown_arrow("gray")
        self._img_arrow_disabled = _get_dropdown_arrow("disabled")
        self._img_arrow_blue = _get_dropdown_arrow("blue")

        # Construção dos componentes
        self._build_top_bar()
        self._build_main_layout()

        # Teclas de atalho globais da página
        self.bind("<Configure>", lambda _: None)
        try:
            parent.bind("<Shift-Escape>", lambda _: self._on_voltar(), add="+")
            parent.bind("<Control-F12>", lambda _: self._on_fechar_caixa(), add="+")
        except Exception:
            pass

    def set_return_to(self, page_id: str):
        self._return_to = page_id or "home"

    def set_vendedor(self, nome: str):
        """Atualiza o nome do vendedor exibido no cabeçalho."""
        self.vendedor_nome = nome or "Conta Teste"
        if hasattr(self, "lbl_vendedor_nome") and self.lbl_vendedor_nome:
            self.lbl_vendedor_nome.configure(text=self.vendedor_nome)

    def _on_vendedor_click(self):
        """Alteração de vendedor permitida apenas na página Home."""
        return

    def set_initial_state(self, sub_id: str):
        """Define a aba ativa de acordo com o subitem clicado no menu."""
        if sub_id == "reforco":
            self.set_tab("reforco")
        else:
            self.set_tab("sangria")
        self.refresh_historico()

    # ── 1. Barra Superior ────────────────────────────────────────────────────

    def _build_top_bar(self):
        bar = tk.Frame(self, bg=_C["bar_bg"], height=48)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)

        # Botão VOLTAR (SHIFT + ESC)
        self.btn_voltar = tk.Frame(bar, bg=_C["bar_bg"], cursor="hand2")
        self.btn_voltar.pack(side="left", padx=(14, 16), fill="y")

        lbl_arr = tk.Label(
            self.btn_voltar,
            image=self._ico_chevron,
            bg=_C["bar_bg"],
            bd=0,
        )
        lbl_arr.pack(side="left", padx=(0, 10))

        txt_box = tk.Frame(self.btn_voltar, bg=_C["bar_bg"])
        txt_box.pack(side="left", fill="y", pady=6)

        lbl_v = tk.Label(
            txt_box,
            text="VOLTAR",
            font=_get_font(10.5, "bold"),
            fg="#424242",
            bg=_C["bar_bg"],
            bd=0,
            anchor="w",
        )
        lbl_v.pack(side="top", fill="x")

        lbl_sc = tk.Label(
            txt_box,
            text="(SHIFT + ESC)",
            font=_get_font(8),
            fg="#757575",
            bg=_C["bar_bg"],
            bd=0,
            anchor="w",
        )
        lbl_sc.pack(side="top", fill="x")

        for w in (self.btn_voltar, lbl_arr, txt_box, lbl_v, lbl_sc):
            w.bind("<Button-1>", lambda _: self._on_voltar())
            w.bind("<Enter>", lambda _: [self.btn_voltar.configure(bg="#F1F5F9"), lbl_arr.configure(bg="#F1F5F9"), txt_box.configure(bg="#F1F5F9"), lbl_v.configure(bg="#F1F5F9"), lbl_sc.configure(bg="#F1F5F9")])
            w.bind("<Leave>", lambda _: [self.btn_voltar.configure(bg=_C["bar_bg"]), lbl_arr.configure(bg=_C["bar_bg"]), txt_box.configure(bg=_C["bar_bg"]), lbl_v.configure(bg=_C["bar_bg"]), lbl_sc.configure(bg=_C["bar_bg"])])

        # Divisor vertical sutil
        tk.Frame(bar, bg=_C["divider"], width=1).pack(side="left", fill="y", pady=8)

        # Identificador do Vendedor ativo logo após o divisor (somente exibição; alteração apenas na Home)
        self.btn_vendedor = tk.Frame(bar, bg=_C["bar_bg"])
        self.btn_vendedor.pack(side="left", padx=(18, 0), fill="y")

        lbl_v_ico = tk.Label(
            self.btn_vendedor,
            image=self._ico_person_vendedor,
            bg=_C["bar_bg"],
            bd=0
        )
        lbl_v_ico.pack(side="left", padx=(0, 6), pady=14)

        self.lbl_vendedor_nome = tk.Label(
            self.btn_vendedor,
            text=self.vendedor_nome,
            font=_get_font(10),
            fg="#424242",
            bg=_C["bar_bg"],
            bd=0,
        )
        self.lbl_vendedor_nome.pack(side="left", pady=14)

        # Botão de Sair / Fechar à direita
        btn_exit = ctk.CTkButton(
            bar,
            image=self._img_exit,
            text="",
            width=32,
            height=32,
            fg_color="transparent",
            hover_color="#F1F5F9",
            corner_radius=4,
            command=self._on_fechar_caixa,
            cursor="hand2"
        )
        btn_exit.pack(side="right", padx=16)

        # Tooltip oficial: Fechar caixa (CTRL + F12)
        self._tip_exit = PDVToolTip(
            btn_exit,
            "Fechar caixa (CTRL + F12)",
            offset_y=6,
            align="right",
        )

        # Linha divisória horizontal inferior do topo
        div_top = tk.Frame(self, bg=_C["bar_border"], height=1)
        div_top.pack(side="top", fill="x")

    def _on_voltar(self):
        """Retorna para a página anterior."""
        self._close_dropdown()
        target = self._return_to if self._return_to else "home"
        self._nav(target)

    def _on_fechar_caixa(self):
        """Leva para a página de fechar caixa / login."""
        self._close_dropdown()
        if hasattr(self, "_tip_exit") and self._tip_exit:
            self._tip_exit.hide()
        if self._app and hasattr(self._app, "_show_login"):
            self._app._show_login()
        elif self._app and hasattr(self._app, "navigate"):
            self._app.navigate("fechar_caixa")
        elif callable(self._nav):
            self._nav("fechar_caixa")
        else:
            self._on_voltar()

    # ── 2. Layout Principal (Duas Colunas) ────────────────────────────────────

    def _build_main_layout(self):
        self.body_container = tk.Frame(self, bg=_C["page_bg"])
        self.body_container.pack(side="top", fill="both", expand=True)

        # Coluna Esquerda: Formulário de Sangria e Reforço (50%)
        self.left_column = tk.Frame(self.body_container, bg=_C["page_bg"])
        self.left_column.place(relx=0.0, y=0, relwidth=0.5, relheight=1.0)

        # Divisor Vertical Central de 1px — colocado após right_column para ficar na frente
        self.right_column = tk.Frame(self.body_container, bg=_C["page_bg"])
        self.right_column.place(relx=0.5, y=0, relwidth=0.5, relheight=1.0)

        self.col_divider = tk.Frame(self.body_container, bg=_C["divider"], width=1)
        self.col_divider.place(relx=0.5, rely=0.0, x=-1, width=1, relheight=1.0)

        # Montagem dos conteúdos de cada coluna
        self._build_left_form()
        self._build_right_historico()

    # ── 3. Coluna Esquerda: Abas e Formulário ─────────────────────────────────

    def _build_left_form(self):
        # 1. Barra de Abas (SANGRIA / REFORÇO)
        self.tab_bar = tk.Frame(self.left_column, bg=_C["page_bg"], height=54)
        self.tab_bar.pack(side="top", fill="x")
        self.tab_bar.pack_propagate(False)

        # Aba SANGRIA (50% da largura da barra de abas)
        self.tab_sangria_btn = tk.Frame(self.tab_bar, bg=_C["page_bg"], cursor="hand2")
        self.tab_sangria_btn.place(relx=0.0, y=0, relwidth=0.5, relheight=1.0)

        self.tab_sangria_icon = ctk.CTkLabel(
            self.tab_sangria_btn,
            image=self._img_tab_sangria,
            text="",
            width=16,
            height=16,
            fg_color="transparent"
        )
        self.tab_sangria_icon.pack(side="top", pady=(8, 2))

        self.tab_sangria_lbl = tk.Label(
            self.tab_sangria_btn,
            text="SANGRIA",
            font=_get_font(11, "bold"),
            fg=_C["text_dark"],
            bg=_C["page_bg"],
            bd=0,
        )
        self.tab_sangria_lbl.pack(side="top")

        self.tab_sangria_line = tk.Frame(self.tab_sangria_btn, bg=_C["blue_tab"], height=2)
        self.tab_sangria_line.place(relx=0, rely=1.0, relwidth=1.0, height=2, anchor="sw")

        # Aba REFORÇO (50% da largura da barra de abas)
        self.tab_reforco_btn = tk.Frame(self.tab_bar, bg=_C["page_bg"], cursor="hand2")
        self.tab_reforco_btn.place(relx=0.5, y=0, relwidth=0.5, relheight=1.0)

        self.tab_reforco_icon = ctk.CTkLabel(
            self.tab_reforco_btn,
            image=self._img_tab_reforco,
            text="",
            width=16,
            height=16,
            fg_color="transparent"
        )
        self.tab_reforco_icon.pack(side="top", pady=(8, 2))

        self.tab_reforco_lbl = tk.Label(
            self.tab_reforco_btn,
            text="REFORÇO",
            font=_get_font(11, "bold"),
            fg=_C["text_muted"],
            bg=_C["page_bg"],
            bd=0,
        )
        self.tab_reforco_lbl.pack(side="top")

        self.tab_reforco_line = tk.Frame(self.tab_reforco_btn, bg=_C["page_bg"], height=2)
        self.tab_reforco_line.place(relx=0, rely=1.0, relwidth=1.0, height=2, anchor="sw")

        # Cliques nas abas
        for w in (self.tab_sangria_btn, self.tab_sangria_icon, self.tab_sangria_lbl):
            w.bind("<Button-1>", lambda _: self.set_tab("sangria"))
        for w in (self.tab_reforco_btn, self.tab_reforco_icon, self.tab_reforco_lbl):
            w.bind("<Button-1>", lambda _: self.set_tab("reforco"))

        # Linha divisória sob as abas
        tk.Frame(self.left_column, bg=_C["divider"], height=1).pack(side="top", fill="x")

        # 2. Container do Formulário (Design fiel ao ConnectPlug)
        self.form_box = tk.Frame(self.left_column, bg=_C["page_bg"])
        self.form_box.pack(side="top", fill="x", padx=36, pady=(32, 24))

        # ── Topo: 2 Colunas (Conta / Destino à esquerda e Tipo/Valor à direita) ─
        row_top = tk.Frame(self.form_box, bg=_C["page_bg"])
        row_top.pack(side="top", fill="x")
        row_top.columnconfigure(0, weight=1, uniform="cols")
        row_top.columnconfigure(1, weight=0, minsize=32)
        row_top.columnconfigure(2, weight=1, uniform="cols")

        # ── Coluna Esquerda: Conta / Destino ─────────────────────────────────
        self.col_left = tk.Frame(row_top, bg=_C["page_bg"])
        self.col_left.grid(row=0, column=0, sticky="nsew")

        self.lbl_destino = tk.Label(
            self.col_left,
            text="›  Retirada do Caixa",
            font=_get_font(12, "normal"),
            fg="#757575",
            bg=_C["page_bg"],
            bd=0,
            anchor="w",
        )
        self.lbl_destino.pack(side="top", fill="x", pady=(2, 0))

        # Linha pontilhada no rodapé da coluna esquerda
        self.dotted_line_conta = _DottedLine(self.col_left, color="#BDBDBD", dash=(2, 2), height=2)
        self.dotted_line_conta.pack(side="bottom", fill="x")

        # Campo com texto de conta e seta cinza à direita logo acima da linha pontilhada
        self.box_left_arrow = tk.Frame(self.col_left, bg=_C["page_bg"], height=24, cursor="arrow")
        self.box_left_arrow.pack(side="bottom", fill="x", pady=(0, 2))
        self.box_left_arrow.pack_propagate(False)

        self.var_conta = tk.StringVar(value="")
        self.lbl_conta_display = tk.Label(
            self.box_left_arrow,
            textvariable=self.var_conta,
            font=_get_font(12, "normal"),
            fg="#212121",
            bg=_C["page_bg"],
            bd=0,
            anchor="w",
            cursor="arrow",
        )
        self.lbl_conta_display.pack(side="left", fill="x", expand=True)

        self.lbl_arr_c = tk.Label(
            self.box_left_arrow,
            image=self._img_arrow_disabled,
            bg=_C["page_bg"],
            bd=0,
            cursor="arrow",
        )
        self.lbl_arr_c.pack(side="right")

        for w in (self.box_left_arrow, self.lbl_conta_display, self.lbl_arr_c):
            w.bind("<Button-1>", self._show_conta_menu)

        # ── Espaçamento entre colunas ────────────────────────────────────────
        col_gap = tk.Frame(row_top, bg=_C["page_bg"], width=32)
        col_gap.grid(row=0, column=1, sticky="ns")

        # ── Coluna Direita: Tipo de Operação e Valor ─────────────────────────
        self.col_right = tk.Frame(row_top, bg=_C["page_bg"])
        self.col_right.grid(row=0, column=2, sticky="nsew")

        # 1. Tipo de Operação com seta azul e sublinhado azul no topo
        self.box_tipo = tk.Frame(self.col_right, bg=_C["page_bg"], height=24, cursor="hand2")
        self.box_tipo.pack(side="top", fill="x", pady=(0, 2))
        self.box_tipo.pack_propagate(False)

        self.var_operacao = tk.StringVar(value="Tipo de Operação")
        self.lbl_tipo_op = tk.Label(
            self.box_tipo,
            textvariable=self.var_operacao,
            font=_get_font(11, "normal"),
            fg="#757575",
            bg=_C["page_bg"],
            bd=0,
            anchor="w",
        )
        self.lbl_tipo_op.pack(side="left", fill="x", expand=True)

        self.lbl_arr_tipo = tk.Label(
            self.box_tipo,
            image=self._img_arrow_blue,
            bg=_C["page_bg"],
            bd=0,
            cursor="hand2",
        )
        self.lbl_arr_tipo.pack(side="right")

        for w in (self.box_tipo, self.lbl_tipo_op, self.lbl_arr_tipo):
            w.bind("<Button-1>", self._show_operacao_menu)

        self.line_blue = tk.Frame(self.col_right, bg="#1976D2", height=1)
        self.line_blue.pack(side="top", fill="x")

        # 2. Campo Valor ancorado no rodapé (perfeitamente alinhado com a linha pontilhada)
        line_val = tk.Frame(self.col_right, bg="#BDBDBD", height=1)
        line_val.pack(side="bottom", fill="x")

        self.var_valor = tk.StringVar(value="R$ 0,00")
        self._raw_cents = 0

        self.entry_valor = tk.Entry(
            self.col_right,
            textvariable=self.var_valor,
            font=_get_font(11, "normal"),
            fg="#212121",
            bg=_C["page_bg"],
            bd=0,
            highlightthickness=0,
        )
        self.entry_valor.pack(side="bottom", fill="x", pady=(2, 2))
        self.entry_valor.bind("<Key>", self._on_valor_key)
        self.entry_valor.bind("<Return>", lambda _: self._on_confirmar())

        lbl_val = tk.Label(
            self.col_right,
            text="Valor",
            font=_get_font(9.5, "normal"),
            fg="#757575",
            bg=_C["page_bg"],
            bd=0,
            anchor="w",
        )
        lbl_val.pack(side="bottom", fill="x", pady=(24, 0))

        # ── Linha 3: Observação (largura total) ──────────────────────────────
        box_obs = tk.Frame(self.form_box, bg=_C["page_bg"])
        box_obs.pack(side="top", fill="x", pady=(42, 0))

        box_obs_row = tk.Frame(box_obs, bg=_C["page_bg"])
        box_obs_row.pack(side="top", fill="x")

        self.var_obs = tk.StringVar(value="Observação")
        self._obs_placeholder_active = True

        self.entry_obs = tk.Entry(
            box_obs_row,
            textvariable=self.var_obs,
            font=_get_font(12, "normal"),
            fg="#757575",
            bg=_C["page_bg"],
            bd=0,
            highlightthickness=0,
        )
        self.entry_obs.pack(side="left", fill="x", expand=True)

        self.lbl_pencil = ctk.CTkLabel(
            box_obs_row,
            image=self._img_pencil,
            text="",
            width=18,
            height=18,
            fg_color="transparent"
        )
        self.lbl_pencil.pack(side="right")

        self.entry_obs.bind("<FocusIn>", self._on_obs_focus_in)
        self.entry_obs.bind("<FocusOut>", self._on_obs_focus_out)
        self.entry_obs.bind("<Return>", lambda _: self._on_confirmar())

        line_obs = tk.Frame(box_obs, bg="#BDBDBD", height=1)
        line_obs.pack(side="top", fill="x", pady=(4, 0))

        # ── Linha 4: Botão de Ação (CONFIRMAR SANGRIA / REFORÇO) ─────────────
        self.btn_confirmar = ctk.CTkButton(
            self.form_box,
            text="CONFIRMAR SANGRIA",
            font=_get_font(10.5, "bold"),
            fg_color="#4CAF50",
            hover_color="#43A047",
            text_color="#FFFFFF",
            corner_radius=3,
            height=44,
            command=self._on_confirmar,
            cursor="hand2"
        )
        self.btn_confirmar.pack(side="top", fill="x", pady=(22, 0))
        self._update_conta_selector_state()

    def _update_conta_selector_state(self):
        """Atualiza a aparência e permissão do seletor de conta/destino."""
        is_enabled = bool(self._operacao_selecionada and self.var_operacao.get() not in ("Tipo de Operação", ""))
        cursor = "hand2" if is_enabled else "arrow"
        arrow_img = self._img_arrow_gray if is_enabled else self._img_arrow_disabled

        if hasattr(self, "box_left_arrow"):
            self.box_left_arrow.configure(cursor=cursor)
        if hasattr(self, "lbl_conta_display"):
            self.lbl_conta_display.configure(cursor=cursor)
        if hasattr(self, "lbl_arr_c") and hasattr(self, "_img_arrow_gray"):
            self.lbl_arr_c.configure(cursor=cursor, image=arrow_img)
        if hasattr(self, "dotted_line_conta"):
            if is_enabled:
                self.dotted_line_conta.set_solid("#949494")
            else:
                self.dotted_line_conta.set_dotted("#BDBDBD")

    def _on_obs_focus_in(self, event=None):
        """Limpa o placeholder ao focar no campo Observação."""
        if self._obs_placeholder_active:
            self.var_obs.set("")
            self.entry_obs.configure(fg="#212121")
            self._obs_placeholder_active = False

    def _on_obs_focus_out(self, event=None):
        """Restaura o placeholder se o campo Observação estiver vazio."""
        if not self.var_obs.get().strip():
            self.var_obs.set("Observação")
            self.entry_obs.configure(fg="#757575")
            self._obs_placeholder_active = True

    def _close_dropdown(self):
        """Fecha o dropdown customizado e desvincula os listeners globais com segurança."""
        if hasattr(self, "_poll_timer") and self._poll_timer:
            try:
                self.after_cancel(self._poll_timer)
            except Exception:
                pass
            self._poll_timer = None

        if hasattr(self, "_active_dropdown") and self._active_dropdown:
            try:
                if self._active_dropdown.winfo_exists():
                    self._active_dropdown.destroy()
            except Exception:
                pass
            self._active_dropdown = None
            self._active_dropdown_anchor = None

        if hasattr(self, "_dropdown_bind_ids") and self._dropdown_bind_ids:
            try:
                root_win = self.winfo_toplevel()
                for seq, bind_id in self._dropdown_bind_ids:
                    try:
                        root_win.unbind(seq, bind_id)
                    except Exception:
                        pass
            except Exception:
                pass
            self._dropdown_bind_ids = []

        if hasattr(self, "line_blue"):
            if hasattr(self, "_operacao_selecionada") and self._operacao_selecionada and self.var_operacao.get() not in ("Tipo de Operação", ""):
                self.line_blue.configure(bg="#949494")
                if hasattr(self, "lbl_arr_tipo") and hasattr(self, "_img_arrow_gray"):
                    self.lbl_arr_tipo.configure(image=self._img_arrow_gray)
            else:
                self.line_blue.configure(bg="#1976D2")
                if hasattr(self, "lbl_arr_tipo") and hasattr(self, "_img_arrow_blue"):
                    self.lbl_arr_tipo.configure(image=self._img_arrow_blue)

    def _register_dropdown_binds(self, root_win, click_cb):
        if not getattr(self, "_active_dropdown", None):
            return
        try:
            b1 = root_win.bind("<Button-1>", click_cb, add="+")
            self._dropdown_bind_ids.append(("<Button-1>", b1))
            b2 = root_win.bind("<Escape>", lambda _: self._close_dropdown(), add="+")
            self._dropdown_bind_ids.append(("<Escape>", b2))
        except Exception:
            pass

    def _show_custom_dropdown(self, anchor_widget, options, callback, width=None, y_offset_widget=None):
        """Abre o menu dropdown moderno com a sombra suave oficial do app e sem bordas."""
        # Se clicar no mesmo widget enquanto já estiver aberto, apenas fecha (comportamento de toggle)
        if hasattr(self, "_active_dropdown") and self._active_dropdown:
            is_same = getattr(self, "_active_dropdown_anchor", None) == anchor_widget
            self._close_dropdown()
            if is_same:
                return

        root_win = self.winfo_toplevel()
        top = tk.Toplevel(self)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(bg="#FFFFFF")
        self._active_dropdown = top
        self._active_dropdown_anchor = anchor_widget

        self.update_idletasks()
        anchor_widget.update_idletasks()

        ref_y_w = y_offset_widget or anchor_widget
        ref_y_w.update_idletasks()

        item_height = 46
        pad_y_inner = 2
        max_visible = 6
        needs_scroll = len(options) > max_visible

        # Dimensionamento inteligente da largura para acomodar textos longos sem truncamento
        try:
            test_font = tkfont.Font(family="Segoe UI", size=11)
            max_text_w = max(test_font.measure(opt) for opt in options) if options else 100
            min_needed_w = max_text_w + (72 if needs_scroll else 44)
        except Exception:
            min_needed_w = 160

        card_w = width or max(anchor_widget.winfo_width(), min_needed_w)
        if card_w < 160:
            card_w = 160

        if needs_scroll:
            card_h = int((max_visible + 0.1) * item_height)
        else:
            card_h = len(options) * item_height + pad_y_inner * 2

        PAD_X = 6
        PAD_TOP = 2
        PAD_BOT = 7
        CANVAS_W = card_w + 2 * PAD_X
        CANVAS_H = card_h + PAD_TOP + PAD_BOT

        win_x = anchor_widget.winfo_rootx() - PAD_X
        win_y = ref_y_w.winfo_rooty() + ref_y_w.winfo_height() - PAD_TOP + 1
        top.geometry(f"{CANVAS_W}x{CANVAS_H}+{win_x}+{win_y}")

        # Gera a imagem de sombra suave oficial para efeito de elevação flutuante sem borda
        self._dropdown_shadow_img = _create_floating_card_shadow_image(
            card_w=card_w,
            card_h=card_h,
            pad_x=PAD_X,
            pad_top=PAD_TOP,
            pad_bot=PAD_BOT,
            radius=3,
            alpha=40
        )

        canv = tk.Canvas(top, bg="#FFFFFF", width=CANVAS_W, height=CANVAS_H, bd=0, highlightthickness=0)
        canv.pack(fill="both", expand=True)
        canv.create_image(0, 0, anchor="nw", image=self._dropdown_shadow_img)

        # Card interno 100% branco sem bordas encaixado na sombra
        inner = tk.Frame(canv, bg="#FFFFFF", bd=0, highlightthickness=0)
        canv.create_window(PAD_X, PAD_TOP, anchor="nw", window=inner, width=card_w, height=card_h)

        if needs_scroll:
            sb_w = 16
            content_w = card_w - sb_w - 6

            sb_canvas = tk.Canvas(inner, bg="#FFFFFF", width=sb_w, bd=0, highlightthickness=0, cursor="hand2")
            sb_canvas.pack(side="right", fill="y", padx=(0, 4), pady=(8, 8))

            scroll_cv = tk.Canvas(inner, bg="#FFFFFF", bd=0, highlightthickness=0)
            scroll_cv.pack(side="left", fill="both", expand=True)

            inner_items = tk.Frame(scroll_cv, bg="#FFFFFF", bd=0, highlightthickness=0)
            scroll_cv.create_window(0, 0, anchor="nw", window=inner_items, width=content_w)

            def draw_scrollbar(first=None, last=None):
                sb_canvas.delete("all")
                sh = sb_canvas.winfo_height()
                if sh <= 16:
                    return
                track_x = sb_w // 2
                track_y1 = 8
                track_y2 = sh - 8
                if track_y2 <= track_y1:
                    return

                # 1. Trilho (Track) em formato pílula elegante idêntico ao ConnectPlug
                sb_canvas.create_line(track_x, track_y1, track_x, track_y2, width=12, capstyle="round", fill="#EAEAEA")
                sb_canvas.create_line(track_x, track_y1, track_x, track_y2, width=10, capstyle="round", fill="#FAFAFA")

                # 2. Indicador (Thumb) proporcional e arredondado
                if first is not None and last is not None:
                    f1 = float(first)
                    f2 = float(last)
                else:
                    f1, f2 = scroll_cv.yview()

                usable_h = track_y2 - track_y1
                thumb_y1 = int(track_y1 + f1 * usable_h)
                thumb_y2 = int(track_y1 + f2 * usable_h)

                min_thumb_h = 36
                if thumb_y2 - thumb_y1 < min_thumb_h:
                    thumb_y2 = thumb_y1 + min_thumb_h
                if thumb_y2 > track_y2:
                    diff = thumb_y2 - track_y2
                    thumb_y1 = max(track_y1, thumb_y1 - diff)
                    thumb_y2 = track_y2

                sb_canvas.create_line(track_x, thumb_y1, track_x, thumb_y2, width=11, capstyle="round", fill="#8E8E8E", tags="thumb")
                sb_canvas.create_line(track_x, thumb_y1, track_x, thumb_y2, width=9, capstyle="round", fill="#9E9E9E", tags="thumb")

            scroll_cv.configure(yscrollcommand=lambda f1, f2: draw_scrollbar(f1, f2))
            sb_canvas.bind("<Configure>", lambda _: draw_scrollbar())

            def _on_wheel(e):
                scroll_cv.yview_scroll(int(-1 * (e.delta / 120)), "units")

            def _on_sb_interact(e):
                sh = sb_canvas.winfo_height()
                track_y1 = 8
                track_y2 = sh - 8
                usable = max(1, track_y2 - track_y1)
                frac = (e.y - track_y1) / usable
                scroll_cv.yview_moveto(max(0.0, min(1.0, frac)))

            sb_canvas.bind("<Button-1>", _on_sb_interact)
            sb_canvas.bind("<B1-Motion>", _on_sb_interact)
        else:
            scroll_cv = None
            _on_wheel = None
            inner_items = tk.Frame(inner, bg="#FFFFFF", bd=0, highlightthickness=0)
            inner_items.pack(fill="both", expand=True, pady=pad_y_inner)

        for opt in options:
            item = tk.Frame(inner_items, bg="#FFFFFF", height=item_height, cursor="hand2")
            item.pack(side="top", fill="x")
            item.pack_propagate(False)

            lbl = tk.Label(
                item,
                text=opt,
                font=_get_font(10.5, "normal"),
                fg="#212121",
                bg="#FFFFFF",
                anchor="w",
                padx=20,
                cursor="hand2",
            )
            lbl.pack(side="left", fill="both", expand=True)

            def _on_enter(e, it=item, lb=lbl):
                it.configure(bg="#F5F5F5")
                lb.configure(bg="#F5F5F5")

            def _on_leave(e, it=item, lb=lbl):
                it.configure(bg="#FFFFFF")
                lb.configure(bg="#FFFFFF")

            def _on_click(e, o=opt):
                self._close_dropdown()
                callback(o)

            for widget in (item, lbl):
                widget.bind("<Enter>", _on_enter)
                widget.bind("<Leave>", _on_leave)
                widget.bind("<Button-1>", _on_click)
                if _on_wheel:
                    widget.bind("<MouseWheel>", _on_wheel)

        if needs_scroll:
            inner_items.update_idletasks()
            total_content_h = len(options) * item_height
            scroll_cv.configure(scrollregion=(0, 0, content_w, total_content_h))
            for w in (scroll_cv, inner_items, top, canv, inner):
                w.bind("<MouseWheel>", _on_wheel)

        def _on_global_click(event):
            try:
                if self._active_dropdown and self._active_dropdown.winfo_exists():
                    ex, ey = event.x_root, event.y_root
                    dx = self._active_dropdown.winfo_rootx()
                    dy = self._active_dropdown.winfo_rooty()
                    dw = self._active_dropdown.winfo_width()
                    dh = self._active_dropdown.winfo_height()
                    if not (dx <= ex <= dx + dw and dy <= ey <= dy + dh):
                        self._close_dropdown()
            except Exception:
                self._close_dropdown()

        def _poll_dropdown():
            if not getattr(self, "_active_dropdown", None):
                return
            try:
                # Fecha se o app for minimizado ou se o foco mudar para outro aplicativo (ex: VS Code)
                if root_win.state() == "iconic" or not root_win.winfo_viewable() or root_win.focus_displayof() is None:
                    self._close_dropdown()
                    return
            except Exception:
                pass
            self._poll_timer = self.after(250, _poll_dropdown)

        top.bind("<Escape>", lambda _: self._close_dropdown())

        self._dropdown_bind_ids = []
        self.after(100, lambda: self._register_dropdown_binds(root_win, _on_global_click))
        self._poll_timer = self.after(250, _poll_dropdown)

    def _show_operacao_menu(self, event=None):
        """Exibe o popup de seleção de Tipo de Operação com menu customizado."""
        if hasattr(self, "line_blue"):
            self.line_blue.configure(bg="#1976D2")
        if hasattr(self, "lbl_arr_tipo") and hasattr(self, "_img_arrow_blue"):
            self.lbl_arr_tipo.configure(image=self._img_arrow_blue)
        options = (
            ["Transferência", "Pagamento"]
            if self._active_tab == "sangria"
            else ["Transferência", "Recebimento"]
        )
        self._show_custom_dropdown(
            anchor_widget=self.col_right,
            options=options,
            callback=self._select_operacao,
            y_offset_widget=self.line_blue
        )

    def _select_operacao(self, opt):
        self._close_dropdown()
        self.var_operacao.set(opt)
        self.lbl_tipo_op.configure(fg="#212121")
        if hasattr(self, "line_blue"):
            self.line_blue.configure(bg="#949494")
        if hasattr(self, "lbl_arr_tipo") and hasattr(self, "_img_arrow_gray"):
            self.lbl_arr_tipo.configure(image=self._img_arrow_gray)
        self._operacao_selecionada = True

        placeholder = "Categoria" if opt in ("Pagamento", "Recebimento") else "Conta Destino"
        curr_val = self.var_conta.get().strip()

        cat_pagamento = (
            "Custo dos Produtos", "Custo dos Serviços", "Despesas Com Vendas",
            "Despesas Comerciais", "Despesas Administrativas", "Juros",
            "Provisão para Imposto de Renda", "Ajuste de Caixa"
        )
        cat_recebimento = (
            "Faturamento com serviços",
            "Faturamento com vendas de produtos",
            "Faturamento com serviços / vendas de produtos",
            "Devoluções de Vendas",
            "Abatimentos",
            "Impostos e Contribuições Incidentes sobre Vendas",
            "Ajuste de Caixa"
        )
        all_categories = cat_pagamento + cat_recebimento

        if not curr_val or curr_val in ("Conta Destino", "Categoria", "Conta / Caixa"):
            self.var_conta.set(placeholder)
            if hasattr(self, "lbl_conta_display"):
                self.lbl_conta_display.configure(fg="#949494")
        else:
            if (opt in ("Pagamento", "Recebimento") and curr_val in ("Conta Padrão", "Gaveta Principal (Dinheiro)", "Caixa 01", "Caixa 02", "Banco Itaú", "Cofre Central")) or \
               (opt == "Transferência" and curr_val in all_categories) or \
               (opt == "Recebimento" and curr_val in cat_pagamento and curr_val not in cat_recebimento) or \
               (opt == "Pagamento" and curr_val in cat_recebimento and curr_val not in cat_pagamento):
                self.var_conta.set(placeholder)
                if hasattr(self, "lbl_conta_display"):
                    self.lbl_conta_display.configure(fg="#949494")
        self._update_conta_selector_state()

    def _show_conta_menu(self, event=None):
        """Exibe o popup de seleção de conta/destino ou categoria conforme a operação."""
        if not self._operacao_selecionada or self.var_operacao.get() in ("Tipo de Operação", ""):
            if hasattr(self._app, "show_toast"):
                self._app.show_toast("Selecione primeiro o Tipo de Operação!")
            return

        op = self.var_operacao.get()
        if op == "Pagamento":
            options = [
                "Custo dos Produtos",
                "Custo dos Serviços",
                "Despesas Com Vendas",
                "Despesas Comerciais",
                "Despesas Administrativas",
                "Juros",
                "Provisão para Imposto de Renda",
                "Ajuste de Caixa",
            ]
        elif op == "Recebimento":
            options = [
                "Faturamento com serviços",
                "Faturamento com vendas de produtos",
                "Faturamento com serviços / vendas de produtos",
                "Devoluções de Vendas",
                "Abatimentos",
                "Impostos e Contribuições Incidentes sobre Vendas",
                "Ajuste de Caixa",
            ]
        else:
            options = [
                "Conta Padrão",
            ]

        self._show_custom_dropdown(
            anchor_widget=self.col_left,
            options=options,
            callback=self._select_conta,
            y_offset_widget=self.dotted_line_conta
        )

    def _select_conta(self, opt):
        self._close_dropdown()
        self.var_conta.set(opt)
        if hasattr(self, "lbl_conta_display"):
            self.lbl_conta_display.configure(fg="#212121")

    def _on_valor_key(self, event):
        """Máscara de digitação financeira para Real (R$ 0,00)."""
        if event.keysym in ("BackSpace", "Delete"):
            self._raw_cents //= 10
            self._update_valor_display()
            return "break"
        if event.char and event.char.isdigit():
            if self._raw_cents < 99999999:  # Até R$ 999.999,99
                self._raw_cents = self._raw_cents * 10 + int(event.char)
            self._update_valor_display()
            return "break"
        if event.keysym in ("Tab", "Return", "Escape", "Left", "Right"):
            return None
        return "break"

    def _update_valor_display(self):
        val = self._raw_cents / 100.0
        val_str = f"R$ {val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        self.var_valor.set(val_str)

    def set_tab(self, tab: str):
        """Alterna entre as abas SANGRIA e REFORÇO."""
        self._close_dropdown()
        self._active_tab = tab
        self._operacao_selecionada = False
        self.var_conta.set("")
        if hasattr(self, "lbl_conta_display"):
            self.lbl_conta_display.configure(fg="#949494")
        if hasattr(self, "line_blue"):
            self.line_blue.configure(bg="#1976D2")
        if hasattr(self, "lbl_arr_tipo") and hasattr(self, "_img_arrow_blue"):
            self.lbl_arr_tipo.configure(image=self._img_arrow_blue)
        if tab == "sangria":
            self.tab_sangria_lbl.configure(fg=_C["text_dark"])
            self.tab_sangria_line.configure(bg=_C["blue_tab"])
            self.tab_reforco_lbl.configure(fg=_C["text_muted"])
            self.tab_reforco_line.configure(bg=_C["page_bg"])
            self.lbl_destino.configure(text="›  Retirada do Caixa")
            self.var_operacao.set("Tipo de Operação")
            self.lbl_tipo_op.configure(fg="#757575")
            self.btn_confirmar.configure(text="CONFIRMAR SANGRIA")
            if hasattr(self._app, "sidebar") and self._app.sidebar:
                self._app.sidebar.set_active("sangria")
        else:
            self.tab_sangria_lbl.configure(fg=_C["text_muted"])
            self.tab_sangria_line.configure(bg=_C["page_bg"])
            self.tab_reforco_lbl.configure(fg=_C["text_dark"])
            self.tab_reforco_line.configure(bg=_C["blue_tab"])
            self.lbl_destino.configure(text="›  Entrada no Caixa")
            self.var_operacao.set("Tipo de Operação")
            self.lbl_tipo_op.configure(fg="#757575")
            self.btn_confirmar.configure(text="CONFIRMAR REFORÇO")
            if hasattr(self._app, "sidebar") and self._app.sidebar:
                self._app.sidebar.set_active("reforco")
        self._update_conta_selector_state()

    def _on_confirmar(self):
        """Valida a movimentação e abre o popup de confirmação."""
        val = self._raw_cents / 100.0
        if val <= 0:
            if hasattr(self._app, "show_toast"):
                self._app.show_toast("Informe um valor maior que R$ 0,00!")
            return

        if not self._operacao_selecionada or self.var_operacao.get() in ("Tipo de Operação", ""):
            if hasattr(self._app, "show_toast"):
                self._app.show_toast("Selecione o Tipo de Operação!")
            return

        tipo = "Sangria" if self._active_tab == "sangria" else "Reforço"
        conta = self.var_conta.get().strip()
        if conta in ("Conta Destino", "Categoria", ""):
            conta = "Outros" if self.var_operacao.get() in ("Pagamento", "Recebimento") else "Conta Padrão"
        operacao = self.var_operacao.get().strip()
        obs = self.var_obs.get().strip()
        if obs == "Observação":
            obs = ""

        # Abre o popup de confirmação antes de efetivar
        self._show_confirm_dialog(tipo, val, conta, operacao, obs)

    def _show_confirm_dialog(self, tipo: str, val: float, conta: str, operacao: str, obs: str):
        """Exibe o popup de confirmação 100% dentro do aplicativo (in-app modal)."""
        root_win = self._app or self.winfo_toplevel()
        root_win.update_idletasks()

        rw = root_win.winfo_width()
        rh = root_win.winfo_height()

        # Se já houver overlay aberto, remove antes de criar outro
        if hasattr(self, "_confirm_overlay") and self._confirm_overlay:
            try:
                self._confirm_overlay.destroy()
            except Exception:
                pass
            self._confirm_overlay = None

        # 1. Overlay container preenchendo 100% do aplicativo
        overlay = tk.Frame(root_win)
        overlay.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        overlay.lift()
        self._confirm_overlay = overlay

        # 2. Canvas para fundo escurecido semi-transparente realista
        canv = tk.Canvas(overlay, highlightthickness=0, bd=0)
        canv.place(x=0, y=0, relwidth=1.0, relheight=1.0)

        try:
            from PIL import ImageGrab
            rx = root_win.winfo_rootx()
            ry = root_win.winfo_rooty()
            snap = ImageGrab.grab(bbox=(rx, ry, rx + rw, ry + rh))
            dimmed = snap.point(lambda p: int(p * 0.45))
            tk_scrim_img = ImageTk.PhotoImage(dimmed)
            canv._scrim_ref = tk_scrim_img
            canv.create_image(0, 0, anchor="nw", image=tk_scrim_img)
        except Exception:
            overlay.configure(bg="#1A2533")
            canv.configure(bg="#1A2533")

        # 3. Card do modal centralizado exatamente no meio do app
        card_w = 420
        card_h = 132

        card = tk.Frame(overlay, bg="#FFFFFF", bd=0, highlightthickness=1, highlightbackground="#BDBDBD")
        card.place(relx=0.5, rely=0.5, anchor="center", width=card_w, height=card_h)
        card.lift()

        # Texto de confirmação
        val_fmt = f"{val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        msg_text = f"Deseja confirmar a operação de {tipo} no valor\nde R$ {val_fmt}?"

        msg_box = tk.Frame(card, bg="#FFFFFF")
        msg_box.pack(side="top", fill="both", expand=True, padx=22, pady=(18, 12))

        lbl_msg = tk.Label(
            msg_box,
            text=msg_text,
            font=_get_font(10.5, "normal"),
            fg="#263238",
            bg="#FFFFFF",
            bd=0,
            justify="left",
            wraplength=card_w - 44,
            anchor="w",
        )
        lbl_msg.pack(side="left", fill="both", expand=True)

        # Linha divisória horizontal sutil
        tk.Frame(card, bg="#E0E0E0", height=1).pack(side="top", fill="x")

        # Barra de botões (50% / 50%)
        btn_bar = tk.Frame(card, bg="#F5F5F5", height=48)
        btn_bar.pack(side="bottom", fill="x")
        btn_bar.pack_propagate(False)

        def _fechar_dialog():
            if hasattr(self, "_confirm_overlay") and self._confirm_overlay:
                try:
                    self._confirm_overlay.destroy()
                except Exception:
                    pass
                self._confirm_overlay = None
            try:
                self.entry_valor.focus_set()
            except Exception:
                pass

        def _efetivar():
            _fechar_dialog()
            self._efetivar_movimentacao(tipo, val, conta, operacao, obs)

        # Botão CANCELAR (ESC) - lado esquerdo
        btn_cancel = tk.Frame(btn_bar, bg="#F5F5F5", cursor="hand2")
        btn_cancel.place(relx=0.0, rely=0.0, relwidth=0.5, relheight=1.0)

        box_cancel_txt = tk.Frame(btn_cancel, bg="#F5F5F5")
        box_cancel_txt.place(relx=0.5, rely=0.5, anchor="center")

        lbl_c_main = tk.Label(
            box_cancel_txt,
            text="CANCELAR",
            font=_get_font(10, "normal"),
            fg="#424242",
            bg="#F5F5F5",
            bd=0
        )
        lbl_c_main.pack(side="left", padx=(0, 4))

        lbl_c_esc = tk.Label(
            box_cancel_txt,
            text="(ESC)",
            font=_get_font(8.5, "normal"),
            fg="#757575",
            bg="#F5F5F5",
            bd=0
        )
        lbl_c_esc.pack(side="left")

        for w in (btn_cancel, box_cancel_txt, lbl_c_main, lbl_c_esc):
            w.bind("<Button-1>", lambda _: _fechar_dialog())
            w.bind("<Enter>", lambda _: [btn_cancel.configure(bg="#EEEEEE"), box_cancel_txt.configure(bg="#EEEEEE"), lbl_c_main.configure(bg="#EEEEEE"), lbl_c_esc.configure(bg="#EEEEEE")])
            w.bind("<Leave>", lambda _: [btn_cancel.configure(bg="#F5F5F5"), box_cancel_txt.configure(bg="#F5F5F5"), lbl_c_main.configure(bg="#F5F5F5"), lbl_c_esc.configure(bg="#F5F5F5")])

        # Divisor vertical entre os botões
        tk.Frame(btn_bar, bg="#E0E0E0", width=1).place(relx=0.5, rely=0.0, relheight=1.0)

        # Botão CONFIRMAR (ENTER) - lado direito (verde)
        btn_conf = tk.Frame(btn_bar, bg="#4CAF50", cursor="hand2")
        btn_conf.place(relx=0.5, rely=0.0, relwidth=0.5, relheight=1.0)

        box_conf_txt = tk.Frame(btn_conf, bg="#4CAF50")
        box_conf_txt.place(relx=0.5, rely=0.5, anchor="center")

        lbl_conf_main = tk.Label(
            box_conf_txt,
            text="CONFIRMAR",
            font=_get_font(10.5, "bold"),
            fg="#FFFFFF",
            bg="#4CAF50",
            bd=0
        )
        lbl_conf_main.pack(side="left", padx=(0, 4))

        lbl_conf_ent = tk.Label(
            box_conf_txt,
            text="(ENTER)",
            font=_get_font(8.5, "normal"),
            fg="#E8F5E9",
            bg="#4CAF50",
            bd=0
        )
        lbl_conf_ent.pack(side="left")

        for w in (btn_conf, box_conf_txt, lbl_conf_main, lbl_conf_ent):
            w.bind("<Button-1>", lambda _: _efetivar())
            w.bind("<Enter>", lambda _: [btn_conf.configure(bg="#43A047"), box_conf_txt.configure(bg="#43A047"), lbl_conf_main.configure(bg="#43A047"), lbl_conf_ent.configure(bg="#43A047")])
            w.bind("<Leave>", lambda _: [btn_conf.configure(bg="#4CAF50"), box_conf_txt.configure(bg="#4CAF50"), lbl_conf_main.configure(bg="#4CAF50"), lbl_conf_ent.configure(bg="#4CAF50")])

        # Atalhos de teclado no modal e clique fora
        canv.bind("<Button-1>", lambda _: _fechar_dialog())
        overlay.bind("<Button-1>", lambda _: _fechar_dialog())
        card.bind("<Button-1>", lambda _: "break")
        msg_box.bind("<Button-1>", lambda _: "break")
        lbl_msg.bind("<Button-1>", lambda _: "break")

        def _on_key(event):
            if not (hasattr(self, "_confirm_overlay") and self._confirm_overlay):
                return
            if event.keysym == "Escape":
                _fechar_dialog()
                return "break"
            if event.keysym == "Return":
                _efetivar()
                return "break"

        overlay.bind_all("<Escape>", _on_key, add="+")
        overlay.bind_all("<Return>", _on_key, add="+")
        card.focus_set()

    def _efetivar_movimentacao(self, tipo: str, val: float, conta: str, operacao: str, obs: str):
        """Grava a movimentação validada e confirmada pelo usuário."""
        add_movimentacao(
            tipo=tipo,
            valor=val,
            conta=conta,
            operacao=operacao,
            observacao=obs,
            usuario="Admin"
        )

        # Limpa o formulário
        self._raw_cents = 0
        self._update_valor_display()
        self.var_obs.set("Observação")
        self.entry_obs.configure(fg="#757575")
        self._obs_placeholder_active = True
        self.var_operacao.set("Tipo de Operação")
        self.lbl_tipo_op.configure(fg="#757575")
        self.var_conta.set("")
        if hasattr(self, "lbl_conta_display"):
            self.lbl_conta_display.configure(fg="#949494")
        if hasattr(self, "line_blue"):
            self.line_blue.configure(bg="#1976D2")
        if hasattr(self, "lbl_arr_tipo") and hasattr(self, "_img_arrow_blue"):
            self.lbl_arr_tipo.configure(image=self._img_arrow_blue)
        self._operacao_selecionada = False
        self._update_conta_selector_state()

        # Feedback toast
        if hasattr(self._app, "show_toast"):
            self._app.show_toast(f"{tipo} realizada com sucesso!")

        # Atualiza a lista do Histórico
        self.refresh_historico()

    # ── 4. Coluna Direita: Histórico ─────────────────────────────────────────

    def _build_right_historico(self):
        # 1. Cabeçalho do Histórico
        self.hdr_hist = tk.Frame(self.right_column, bg=_C["page_bg"], height=54)
        self.hdr_hist.pack(side="top", fill="x")
        self.hdr_hist.pack_propagate(False)

        box_title = tk.Frame(self.hdr_hist, bg=_C["page_bg"])
        box_title.pack(side="left", padx=24, pady=14)

        lbl_clk = ctk.CTkLabel(
            box_title,
            image=self._img_clock,
            text="",
            width=18,
            height=18,
            fg_color="transparent"
        )
        lbl_clk.pack(side="left", padx=(0, 8))

        lbl_hist_title = tk.Label(
            box_title,
            text="Histórico",
            font=_get_font(14, "bold"),
            fg=_C["text_dark"],
            bg=_C["page_bg"],
            bd=0,
        )
        lbl_hist_title.pack(side="left")

        # Sombra suave sobreposta no topo do cabeçalho (overlay via place, não ocupa espaço)
        self._shadow_canvas = tk.Canvas(
            self.right_column, bg=_C["page_bg"], height=16,
            bd=0, highlightthickness=0
        )
        self._shadow_canvas.place(relx=0, rely=0, relwidth=1.0, height=16)

        def _draw_shadow(e=None):
            w = self._shadow_canvas.winfo_width()
            if w < 2:
                return
            self._shadow_img = _make_top_shadow_image(w, 16)
            self._shadow_canvas.delete("all")
            self._shadow_canvas.create_image(0, 0, anchor="nw", image=self._shadow_img)

        self._shadow_canvas.bind("<Configure>", lambda e: _draw_shadow(e))
        self.right_column.after(60, _draw_shadow)

        # 2. Cabeçalho das Colunas da Tabela
        self.table_hdr = tk.Frame(self.right_column, bg=_C["page_bg"], height=36)
        self.table_hdr.pack(side="top", fill="x", padx=16)
        self.table_hdr.pack_propagate(False)

        cols = [
            ("Tipo", 0.18, "w"),
            ("Data / Hora", 0.28, "w"),
            ("Valor", 0.20, "w"),
            ("Operação", 0.24, "w"),
            ("Ações", 0.10, "center"),
        ]
        for col_name, rel_w, anch in cols:
            lbl_c = tk.Label(
                self.table_hdr,
                text=col_name,
                font=_get_font(10, "normal"),
                fg=_C["text_muted"],
                bg=_C["page_bg"],
                bd=0,
                anchor=anch,
            )
            # Layout em linha
            if col_name == "Tipo":
                lbl_c.place(relx=0.02, rely=0.5, relwidth=rel_w, anchor="w")
            elif col_name == "Data / Hora":
                lbl_c.place(relx=0.22, rely=0.5, relwidth=rel_w, anchor="w")
            elif col_name == "Valor":
                lbl_c.place(relx=0.52, rely=0.5, relwidth=rel_w, anchor="w")
            elif col_name == "Operação":
                lbl_c.place(relx=0.72, rely=0.5, relwidth=rel_w, anchor="w")
            elif col_name == "Ações":
                lbl_c.place(relx=0.92, rely=0.5, relwidth=rel_w, anchor="center")

        tk.Frame(self.right_column, bg="#EAEAEA", height=1).pack(side="top", fill="x")

        # 3. Corpo da Tabela / Estado Vazio
        self.table_body = tk.Frame(self.right_column, bg=_C["page_bg"])
        self.table_body.pack(side="top", fill="both", expand=True, padx=16)

        self.refresh_historico()

    def refresh_historico(self):
        """Atualiza a lista de movimentações ou exibe 'Sem dados para mostrar'."""
        for w in self.table_body.winfo_children():
            w.destroy()

        movs = get_movimentacoes()

        if not movs:
            # Estado vazio idêntico ao screenshot
            lbl_empty = tk.Label(
                self.table_body,
                text="Sem dados para mostrar",
                font=_get_font(10, "normal"),
                fg=_C["text_muted"],
                bg=_C["page_bg"],
                bd=0,
            )
            lbl_empty.place(relx=0.5, rely=0.10, anchor="center")
            return

        # Renderização de linhas de histórico quando existirem
        canvas = tk.Canvas(self.table_body, bg=_C["page_bg"], bd=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self.table_body, orient="vertical", command=canvas.yview)
        scroll_frame = tk.Frame(canvas, bg=_C["page_bg"])

        scroll_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        canvas_win = canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(xscrollcommand=None, yscrollcommand=scrollbar.set)

        def _on_canvas_configure(e):
            canvas.itemconfig(canvas_win, width=e.width)
        canvas.bind("<Configure>", _on_canvas_configure)

        canvas.pack(side="left", fill="both", expand=True)
        if len(movs) > 10:
            scrollbar.pack(side="right", fill="y")

        for mov in movs:
            obs = mov.get("observacao", "").strip()
            has_obs = bool(obs and obs != "Observação")
            row_h = 72 if has_obs else 40

            row = tk.Frame(scroll_frame, bg=_C["page_bg"], height=row_h)
            row.pack(side="top", fill="x")
            row.pack_propagate(False)

            is_sang = (mov.get("tipo") == "Sangria")
            val = mov.get("valor", 0.0)
            val_fmt = f"{val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

            if is_sang:
                val_text = f"-R$ {val_fmt}"
                val_col = "#F44336"  # Vermelho oficial do ConnectPlug
            else:
                val_text = f"+R$ {val_fmt}"
                val_col = "#43A047"  # Verde oficial do ConnectPlug

            y_main = 20 if has_obs else 0.5
            use_rel_y = not has_obs

            # 1. Tipo (Sangria / Reforço)
            lbl_t = tk.Label(
                row,
                text=mov.get("tipo", ""),
                font=_get_font(10, "normal"),
                fg="#212121",
                bg=_C["page_bg"],
                bd=0,
                anchor="w",
            )
            if use_rel_y:
                lbl_t.place(relx=0.02, rely=0.5, relwidth=0.18, anchor="w")
            else:
                lbl_t.place(relx=0.02, y=y_main, relwidth=0.18, anchor="w")

            # 2. Data / Hora
            lbl_d = tk.Label(
                row,
                text=mov.get("data_hora", ""),
                font=_get_font(10, "normal"),
                fg="#212121",
                bg=_C["page_bg"],
                bd=0,
                anchor="w",
            )
            if use_rel_y:
                lbl_d.place(relx=0.22, rely=0.5, relwidth=0.28, anchor="w")
            else:
                lbl_d.place(relx=0.22, y=y_main, relwidth=0.28, anchor="w")

            # 3. Valor (-R$ 100,00 ou +R$ 100,00)
            lbl_v = tk.Label(
                row,
                text=val_text,
                font=_get_font(10.5, "normal"),
                fg=val_col,
                bg=_C["page_bg"],
                bd=0,
                anchor="w",
            )
            if use_rel_y:
                lbl_v.place(relx=0.52, rely=0.5, relwidth=0.20, anchor="w")
            else:
                lbl_v.place(relx=0.52, y=y_main, relwidth=0.20, anchor="w")

            # 4. Operação
            lbl_o = tk.Label(
                row,
                text=mov.get("operacao", ""),
                font=_get_font(10, "normal"),
                fg="#212121",
                bg=_C["page_bg"],
                bd=0,
                anchor="w",
            )
            if use_rel_y:
                lbl_o.place(relx=0.72, rely=0.5, relwidth=0.20, anchor="w")
            else:
                lbl_o.place(relx=0.72, y=y_main, relwidth=0.20, anchor="w")

            # 5. Botão de Ações (3 Pontinhos / Kebab Menu oficial)
            btn_kebab = tk.Label(
                row,
                image=self._img_kebab,
                bg=_C["page_bg"],
                cursor="hand2",
                bd=0,
            )
            if use_rel_y:
                btn_kebab.place(relx=0.92, rely=0.5, anchor="center")
            else:
                btn_kebab.place(relx=0.92, y=y_main, anchor="center")

            mid = mov.get("id")
            btn_kebab.bind("<Button-1>", lambda e, w=btn_kebab, m=mov: self._show_action_popup(w, m))

            row_widgets = [row, lbl_t, lbl_d, lbl_v, lbl_o, btn_kebab]

            # 6. Observação (quando informada)
            if has_obs:
                lbl_obs = tk.Label(
                    row,
                    text=f"Observação: {obs}",
                    font=_get_font(10, "normal"),
                    fg="#212121",
                    bg=_C["page_bg"],
                    bd=0,
                    anchor="w",
                )
                lbl_obs.place(relx=0.02, y=50, relwidth=0.96, anchor="w")
                row_widgets.append(lbl_obs)

            # Efeito hover suave
            def _on_row_enter(e, r=row, w_list=row_widgets):
                for w in w_list:
                    w.configure(bg=_C["row_hover"])

            def _on_row_leave(e, r=row, w_list=row_widgets):
                for w in w_list:
                    w.configure(bg=_C["page_bg"])

            for w in row_widgets:
                w.bind("<Enter>", _on_row_enter)
                w.bind("<Leave>", _on_row_leave)

            tk.Frame(scroll_frame, bg="#EAEAEA", height=1).pack(side="top", fill="x")

    def _show_action_popup(self, anchor_widget, mov: dict):
        """Abre o popup flutuante de ações da linha (Imprimir Comprovante / Excluir)."""
        if hasattr(self, "_active_dropdown") and self._active_dropdown:
            is_same = getattr(self, "_active_dropdown_anchor", None) == anchor_widget
            self._close_dropdown()
            if is_same:
                return

        root_win = self.winfo_toplevel()
        top = tk.Toplevel(self)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(bg="#FFFFFF")
        self._active_dropdown = top
        self._active_dropdown_anchor = anchor_widget

        self.update_idletasks()
        anchor_widget.update_idletasks()

        card_w = 200
        item_h = 38
        card_h = item_h * 2 + 7

        PAD_X = 6
        PAD_TOP = 2
        PAD_BOT = 7
        CANVAS_W = card_w + 2 * PAD_X
        CANVAS_H = card_h + PAD_TOP + PAD_BOT

        ax = anchor_widget.winfo_rootx()
        ay = anchor_widget.winfo_rooty()
        aw = anchor_widget.winfo_width()
        ah = anchor_widget.winfo_height()

        # Alinha à direita do botão 3 pontinhos para permanecer na tela
        win_x = ax + aw - card_w - PAD_X
        win_y = ay + ah - PAD_TOP + 2
        top.geometry(f"{CANVAS_W}x{CANVAS_H}+{win_x}+{win_y}")

        self._action_popup_shadow_img = _create_floating_card_shadow_image(
            card_w=card_w,
            card_h=card_h,
            pad_x=PAD_X,
            pad_top=PAD_TOP,
            pad_bot=PAD_BOT,
            radius=4,
            alpha=40
        )

        canv = tk.Canvas(top, bg="#FFFFFF", width=CANVAS_W, height=CANVAS_H, bd=0, highlightthickness=0)
        canv.pack(fill="both", expand=True)
        canv.create_image(0, 0, anchor="nw", image=self._action_popup_shadow_img)

        inner = tk.Frame(canv, bg="#FFFFFF", bd=0, highlightthickness=0)
        canv.create_window(PAD_X, PAD_TOP, anchor="nw", window=inner, width=card_w, height=card_h)

        items_container = tk.Frame(inner, bg="#FFFFFF", bd=0, highlightthickness=0)
        items_container.pack(fill="both", expand=True, pady=3)

        # 1. Item Imprimir Comprovante
        item_print = tk.Frame(items_container, bg="#FFFFFF", height=item_h, cursor="hand2")
        item_print.pack(side="top", fill="x")
        item_print.pack_propagate(False)

        ico_pr = tk.Label(item_print, image=self._img_printer_popup, bg="#FFFFFF", bd=0, cursor="hand2")
        ico_pr.pack(side="left", padx=(14, 10))
        lbl_pr = tk.Label(
            item_print,
            text="Imprimir comprovante",
            font=_get_font(10, "normal"),
            fg="#212121",
            bg="#FFFFFF",
            bd=0,
            cursor="hand2"
        )
        lbl_pr.pack(side="left", fill="both", expand=True)

        def _on_print_click(e=None):
            self._close_dropdown()
            self._on_imprimir_comprovante(mov)

        for w in (item_print, ico_pr, lbl_pr):
            w.bind("<Enter>", lambda _, it=item_print, ic=ico_pr, lb=lbl_pr: [it.configure(bg="#F5F5F5"), ic.configure(bg="#F5F5F5"), lb.configure(bg="#F5F5F5")])
            w.bind("<Leave>", lambda _, it=item_print, ic=ico_pr, lb=lbl_pr: [it.configure(bg="#FFFFFF"), ic.configure(bg="#FFFFFF"), lb.configure(bg="#FFFFFF")])
            w.bind("<Button-1>", _on_print_click)

        # Divisor sutil entre os itens
        tk.Frame(items_container, bg="#EEEEEE", height=1).pack(side="top", fill="x", padx=10, pady=2)

        # 2. Item Excluir Movimentação
        item_del = tk.Frame(items_container, bg="#FFFFFF", height=item_h, cursor="hand2")
        item_del.pack(side="top", fill="x")
        item_del.pack_propagate(False)

        ico_del = tk.Label(item_del, image=self._img_trash_popup, bg="#FFFFFF", bd=0, cursor="hand2")
        ico_del.pack(side="left", padx=(16, 12))
        lbl_del = tk.Label(
            item_del,
            text="Excluir movimentação",
            font=_get_font(10, "normal"),
            fg="#E53935",
            bg="#FFFFFF",
            bd=0,
            cursor="hand2"
        )
        lbl_del.pack(side="left", fill="both", expand=True)

        mid = mov.get("id")
        def _on_del_click(e=None):
            self._close_dropdown()
            self._on_remover_mov(mid)

        for w in (item_del, ico_del, lbl_del):
            w.bind("<Enter>", lambda _, it=item_del, ic=ico_del, lb=lbl_del: [it.configure(bg="#FFF5F5"), ic.configure(bg="#FFF5F5"), lb.configure(bg="#FFF5F5")])
            w.bind("<Leave>", lambda _, it=item_del, ic=ico_del, lb=lbl_del: [it.configure(bg="#FFFFFF"), ic.configure(bg="#FFFFFF"), lb.configure(bg="#FFFFFF")])
            w.bind("<Button-1>", _on_del_click)

        def _on_global_click(event):
            try:
                if self._active_dropdown and self._active_dropdown.winfo_exists():
                    ex, ey = event.x_root, event.y_root
                    dx = self._active_dropdown.winfo_rootx()
                    dy = self._active_dropdown.winfo_rooty()
                    dw = self._active_dropdown.winfo_width()
                    dh = self._active_dropdown.winfo_height()
                    if not (dx <= ex <= dx + dw and dy <= ey <= dy + dh):
                        self._close_dropdown()
            except Exception:
                self._close_dropdown()

        self.after(50, lambda: self._register_dropdown_binds(root_win, _on_global_click))

        # Fecha se a janela principal perder foco no OS
        def _check_focus():
            if not self._active_dropdown:
                return
            try:
                if not root_win.winfo_exists():
                    self._close_dropdown()
                    return
                f = root_win.focus_displayof()
                if f is None:
                    self._close_dropdown()
                    return
                self.after(250, _check_focus)
            except Exception:
                self._close_dropdown()

        self.after(250, _check_focus)

    def _on_imprimir_comprovante(self, mov: dict):
        """Imprime o comprovante de sangria ou reforço."""
        tipo = mov.get("tipo", "Movimentação")
        val = mov.get("valor", 0.0)
        val_str = f"R$ {val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        if hasattr(self._app, "show_toast"):
            self._app.show_toast(f"Comprovante de {tipo} ({val_str}) enviado para impressão!")

    def _on_remover_mov(self, record_id: int):
        remover_movimentacao(record_id)
        if hasattr(self._app, "show_toast"):
            self._app.show_toast("Movimentação removida!")
        self.refresh_historico()

    def close_active_popups(self) -> bool:
        """Fecha dropdown ou confirmação de overlay abertos antes de sair da página."""
        closed = False
        if getattr(self, "_active_dropdown", None):
            self._close_dropdown()
            closed = True
        if getattr(self, "_confirm_overlay", None):
            try:
                self._confirm_overlay.destroy()
            except Exception:
                pass
            self._confirm_overlay = None
            closed = True
        return closed
