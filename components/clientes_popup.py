"""
PDV - Ponto de Venda
Componente: Popup / Modal de Clientes
Layout 100% fiel à referência do ConnectPlug:
- Cabeçalho: Ícone de pessoas + "Clientes" + botão "✕"
- Campo de busca com borda sutil, placeholder "Buscar" e lupa azul
- Lista de clientes com ícone de grupo e lápis azul de edição
- Ícone de filtro centralizado abaixo dos clientes
- Rodapé dividido: CANCELAR (ESC) | + NOVO CLIENTE (INSERT)
- Backdrop escurecido semi-transparente (scrim) sobre a tela
"""

import os
import sys
import tkinter as tk
from tkinter import ttk
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from data.clientes_db import get_all_clientes


def _get_font(size, weight="normal"):
    """Retorna a fonte Roboto (padrão oficial ConnectPlug / Material) com fallbacks."""
    try:
        families = set(tk.font.families())
        for f in ("Roboto", "Inter", "Segoe UI"):
            if f in families:
                return (f, size, weight) if weight != "normal" else (f, size)
    except Exception:
        pass
    return ("Roboto", size, weight) if weight != "normal" else ("Roboto", size)


ICONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons")


def _load_icon(filename: str, fallback_func=None, size=None):
    """Carrega o ícone PNG oficial de assets/icons ou gera via fallback."""
    path = os.path.join(ICONS_DIR, filename)
    if os.path.exists(path):
        try:
            im = Image.open(path).convert("RGBA")
            if size:
                im = im.resize(size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(im)
        except Exception:
            pass
    if fallback_func:
        return ImageTk.PhotoImage(fallback_func(size or (24, 24)))
    return None


def _load_ctk_icon(filename: str, fallback_func=None, size=(18, 18)):
    """Carrega o ícone PNG como CTkImage para suporte a botões vetoriais com hover arredondado."""
    path = os.path.join(ICONS_DIR, filename)
    im = None
    if os.path.exists(path):
        try:
            im = Image.open(path).convert("RGBA")
        except Exception:
            pass
    if im is None and fallback_func:
        try:
            im = fallback_func(size)
        except Exception:
            pass
    if im:
        return ctk.CTkImage(light_image=im, dark_image=im, size=size)
    return None



# ─────────────────────────────────────────────────────────────────────────────
# Fallback geradores de ícones caso os arquivos PNG não existam
# ─────────────────────────────────────────────────────────────────────────────

def _fb_people(size=(24, 20)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w, h = size
    col = (80, 90, 105, 255)
    # Pessoa esquerda (frente)
    d.ellipse([w * 0.10, h * 0.10, w * 0.45, h * 0.45], fill=col)
    d.pieslice([w * 0.02, h * 0.48, w * 0.54, h * 1.05], 180, 360, fill=col)
    # Pessoa direita (atrás)
    d.ellipse([w * 0.48, h * 0.06, w * 0.78, h * 0.42], fill=col)
    d.pieslice([w * 0.35, h * 0.44, w * 0.90, h * 1.05], 180, 360, fill=col)
    return im


def _fb_search(size=(20, 20)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (2, 136, 209, 255)
    d.ellipse([2, 2, 13, 13], outline=col, width=2)
    d.line([(11, 11), (17, 17)], fill=col, width=2)
    return im


def _fb_pencil(size=(18, 18)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (25, 118, 210, 255)
    d.polygon([(3, 12), (11, 4), (14, 7), (6, 15)], fill=col)
    d.polygon([(1, 16), (3, 12), (6, 15)], fill=col)
    return im


def _fb_close(size=(16, 16)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (66, 66, 66, 255)
    d.line([(2, 2), (14, 14)], fill=col, width=2)
    d.line([(14, 2), (2, 14)], fill=col, width=2)
    return im


def _fb_filter(size=(24, 16)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (117, 117, 117, 255)
    d.line([(3, 3), (21, 3)], fill=col, width=2)
    d.line([(6, 8), (18, 8)], fill=col, width=2)
    d.line([(9, 13), (15, 13)], fill=col, width=2)
    return im


# ─────────────────────────────────────────────────────────────────────────────
# Base de Dados Fiel à Imagem
# ─────────────────────────────────────────────────────────────────────────────

CLIENTES_SAMPLE = [
    {"id": 1, "nome": "Consumidor Final - Padrão", "editavel": False},
    {"id": 2, "nome": "CLIENTE TESTE - DESCONTO",  "editavel": True},
    {"id": 3, "nome": "CLIENTE TESTE",             "editavel": True},
]


# ─────────────────────────────────────────────────────────────────────────────
# Tooltip Estilo Material Design (ConnectPlug)
# ─────────────────────────────────────────────────────────────────────────────

class MaterialTooltip:
    """
    Tooltip elegante no padrão Material Design / ConnectPlug:
    - Fundo cinza escuro (#616161)
    - Cantos arredondados sutis (corner_radius=4)
    - Texto em branco nítido (Roboto 11px)
    - Posicionado centralizado abaixo do botão do lápis
    """

    def __init__(self, target_widget, text: str = "Editar"):
        self.target = target_widget
        self.text = text
        self.tip_window = None

    def show(self, _=None):
        if self.tip_window or not self.target.winfo_exists():
            return

        try:
            self.target.update_idletasks()
            rx = self.target.winfo_rootx()
            ry = self.target.winfo_rooty()
            rw = self.target.winfo_width()
            rh = self.target.winfo_height()

            self.tip_window = tw = tk.Toplevel(self.target)
            tw.wm_overrideredirect(True)
            tw.attributes("-topmost", True)

            try:
                import ctypes
                top_id = self.target.winfo_toplevel().winfo_id()
                ctypes.windll.user32.SetWindowLongPtrW(tw.winfo_id(), -8, top_id)
            except Exception:
                pass

            frame = ctk.CTkFrame(
                tw,
                fg_color="#616161",
                corner_radius=4,
            )
            frame.pack(fill="both", expand=True)

            lbl = ctk.CTkLabel(
                frame,
                text=self.text,
                font=ctk.CTkFont("Roboto", 11),
                text_color="#FFFFFF",
                padx=8,
                pady=4,
            )
            lbl.pack()

            tw.update_idletasks()
            tw_w = tw.winfo_width()
            tw_h = tw.winfo_height()

            # Centralizado horizontalmente abaixo do lápis
            pos_x = rx + (rw // 2) - (tw_w // 2)
            pos_y = ry + rh + 4
            tw.geometry(f"{tw_w}x{tw_h}+{pos_x}+{pos_y}")
        except Exception:
            self.hide()

    def hide(self, _=None):
        if self.tip_window:
            try:
                self.tip_window.destroy()
            except Exception:
                pass
            self.tip_window = None


# ─────────────────────────────────────────────────────────────────────────────
# Linha de Cliente na Lista
# ─────────────────────────────────────────────────────────────────────────────

class ClienteItemWidget(tk.Frame):
    """Linha única de cliente com ícone de grupo, nome e lápis de edição com tooltip."""

    def __init__(self, parent, cliente: dict, people_img, pencil_img,
                 pencil_ctk_img=None, on_select=None, on_edit=None, **kw):
        super().__init__(parent, bg="#FFFFFF", height=56, cursor="hand2", **kw)
        self.pack_propagate(False)
        self.cliente = cliente
        self._on_select = on_select
        self._on_edit = on_edit
        self._bg_default = "#FFFFFF"
        self._bg_hover   = "#F8FAFC"
        self.tooltip = None

        # Ícone de pessoas à esquerda
        lbl_ico = tk.Label(self, image=people_img, bg="#FFFFFF", bd=0)
        lbl_ico.pack(side="left", padx=(20, 16))
        lbl_ico._img = people_img

        # Nome do cliente
        lbl_nome = tk.Label(
            self,
            text=cliente["nome"],
            font=_get_font(13),
            fg="#212121",
            bg="#FFFFFF",
            bd=0,
            anchor="w",
        )
        lbl_nome.pack(side="left", fill="both", expand=True)

        # Lápis de edição com badge circular e tooltip 'Editar'
        self.btn_edit = None
        if cliente.get("editavel", False):
            if pencil_ctk_img:
                self.btn_edit = ctk.CTkButton(
                    self,
                    image=pencil_ctk_img,
                    text="",
                    width=34,
                    height=34,
                    corner_radius=17,
                    fg_color="transparent",
                    hover_color="#E0E0E0",
                    cursor="hand2",
                    command=self._handle_edit,
                )
            else:
                self.btn_edit = tk.Label(
                    self,
                    image=pencil_img,
                    bg="#FFFFFF",
                    bd=0,
                    cursor="hand2",
                )
                self.btn_edit._img = pencil_img
                self.btn_edit.bind("<Button-1>", lambda e: self._handle_edit())

            self.btn_edit.pack(side="right", padx=(8, 20))

            # Tooltip 'Editar' no padrão Material
            self.tooltip = MaterialTooltip(self.btn_edit, text="Editar")
            self.btn_edit.bind("<Enter>", self._on_pencil_enter, add="+")
            self.btn_edit.bind("<Leave>", self._on_pencil_leave, add="+")

        # Eventos de clique e hover na linha
        for w in (self, lbl_ico, lbl_nome):
            w.bind("<Button-1>", self._handle_click)
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)

        self.bind("<Destroy>", lambda _: self._on_destroy())

    def _on_enter(self, _=None):
        self.configure(bg=self._bg_hover)
        for child in self.winfo_children():
            try:
                if child != self.btn_edit:
                    child.configure(bg=self._bg_hover)
            except Exception:
                pass

    def _on_leave(self, _=None):
        self.configure(bg=self._bg_default)
        for child in self.winfo_children():
            try:
                if child != self.btn_edit:
                    child.configure(bg=self._bg_default)
            except Exception:
                pass

    def _on_pencil_enter(self, _=None):
        if self.tooltip:
            self.tooltip.show()

    def _on_pencil_leave(self, _=None):
        if self.tooltip:
            self.tooltip.hide()

    def _handle_click(self, _=None):
        if self.tooltip:
            self.tooltip.hide()
        if self._on_select:
            self._on_select(self.cliente)

    def _handle_edit(self, event=None):
        if self.tooltip:
            self.tooltip.hide()
        if self._on_edit:
            self._on_edit(self.cliente)
        return "break"

    def _on_destroy(self):
        if self.tooltip:
            self.tooltip.hide()



# ─────────────────────────────────────────────────────────────────────────────
# Funções utilitárias de gerenciamento de janelas no Windows
# ─────────────────────────────────────────────────────────────────────────────

def _bring_to_foreground(window):
    """Garante que a janela informada seja trazida ao primeiro plano no Windows."""
    try:
        window.lift()
        window.attributes("-topmost", True)
        window.attributes("-topmost", False)
        window.focus_force()
    except Exception:
        pass


def _set_win32_owner(child_window, parent_window):
    """
    Define a janela pai como proprietária (owner) Win32 da janela filha.
    No Windows, janelas com overrideredirect(True) perdem o vínculo de owner,
    flutuando sobre outros programas (como VS Code) ou ficando fora de ordem.

    Ao definir GWLP_HWNDPARENT:
    - O modal e o scrim pertencem à janela principal do PDV.
    - Se outro aplicativo estiver ativo e o usuário clicar no PDV,
      a janela principal do PDV vem para a frente de tudo junto com o modal.
    - Se o usuário alternar para outro aplicativo, o PDV e o modal vão para trás
      juntos, sem deixar o modal flutuando sobre outras janelas.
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
# Popup Modal Principal
# ─────────────────────────────────────────────────────────────────────────────

class ClientesPopup:
    """
    Modal de Clientes fiel à referência ConnectPlug:
    - Largura ~792px, Altura ~592px
    - Backdrop escurecido semi-transparente
    - Busca com placeholder 'Buscar' e lupa azul à direita
    - Lista de clientes com ícone de grupo e lápis azul
    - Linhas horizontais decrescentes de filtro centralizadas
    - Rodapé com CANCELAR (ESC) | + NOVO CLIENTE (INSERT)
    """

    WIDTH  = 792
    HEIGHT = 592

    def __init__(self, parent, on_select=None, on_novo=None, on_edit=None, on_close=None):
        self._parent = parent
        self._on_select = on_select
        self._on_novo = on_novo
        self._on_edit = on_edit
        self._on_close = on_close
        self._all_clientes = [c for c in get_all_clientes() if c.get("ativo", True)]
        self._items_widgets = []
        self._filtered_clientes = []
        self._is_closed = False

        # Garante que a aplicação principal (PDV) venha para a frente de tudo no Windows
        _bring_to_foreground(self._parent)

        # Carrega os ícones oficiais fiéis à foto
        self._ico_people_hdr = _load_icon("modal_people.png", _fb_people, (24, 20))
        self._ico_people_row = _load_icon("modal_people.png", _fb_people, (22, 18))
        self._ico_search     = _load_icon("modal_search.png", _fb_search, (20, 20))
        self._ico_pencil     = _load_icon("modal_pencil.png", _fb_pencil, (18, 18))
        self._ico_pencil_ctk = _load_ctk_icon("modal_pencil.png", _fb_pencil, (18, 18))
        self._ico_filter     = _load_icon("modal_filter.png", _fb_filter, (24, 16))
        self._ico_close      = _load_icon("modal_close.png",  _fb_close,  (16, 16))

        # 1. Scrim (fundo escurecido semi-transparente sobre o PDV)
        self._scrim = tk.Toplevel(self._parent)
        self._scrim.attributes("-alpha", 0.45)
        self._scrim.configure(bg="#000000")
        self._scrim.overrideredirect(True)
        self._update_scrim_geometry()
        _set_win32_owner(self._scrim, self._parent)
        def _on_scrim_clicked(_=None):
            self.close()
        self._scrim.bind("<Button-1>", _on_scrim_clicked)

        # 2. Janela do Popup Modal
        self.top = tk.Toplevel(self._parent)
        self.top.overrideredirect(True)
        self.top.configure(bg="#FFFFFF")
        self._center_popup()
        _set_win32_owner(self.top, self._parent)

        # Constrói o visual idêntico à foto
        self._build_ui()

        # Ordena: scrim embaixo, popup em cima
        self._scrim.lift(self._parent)
        self.top.lift(self._scrim)

        # Foco e ativação modal (sem grab_set para que cliques no scrim possam ativar a janela pai no Windows)
        self.top.focus_force()

        # Quando o app pai recupera foco, mantém o modal ordenado à frente
        def _on_parent_focus(e=None):
            if getattr(self, "_is_closed", False):
                return
            try:
                self._scrim.lift(self._parent)
                self.top.lift(self._scrim)
            except Exception:
                pass

        self._focus_bind_id = self._parent.bind("<FocusIn>", _on_parent_focus, add="+")
        self._focus_binding = _on_parent_focus

        # Atalhos de teclado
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

    def _center_popup(self):
        self._parent.update_idletasks()
        rx = self._parent.winfo_rootx()
        ry = self._parent.winfo_rooty()
        rw = self._parent.winfo_width()
        rh = self._parent.winfo_height()
        x = rx + (rw - self.WIDTH) // 2
        y = ry + (rh - self.HEIGHT) // 2
        self.top.geometry(f"{self.WIDTH}x{self.HEIGHT}+{x}+{y}")

    def _build_ui(self):
        # ── Borda externa (Drop shadow sutil) ─────────────────────────────────
        border_frame = tk.Frame(self.top, bg="#D0D7E0", bd=0)
        border_frame.pack(fill="both", expand=True)

        inner = tk.Frame(border_frame, bg="#FFFFFF", bd=0)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── 1. Cabeçalho ──────────────────────────────────────────────────────
        header = tk.Frame(inner, bg="#FFFFFF", height=66)
        header.pack(fill="x")
        header.pack_propagate(False)

        # Ícone de pessoas
        lbl_hico = tk.Label(header, image=self._ico_people_hdr, bg="#FFFFFF", bd=0)
        lbl_hico.pack(side="left", padx=(18, 10))

        # Título "Clientes"
        lbl_title = tk.Label(
            header,
            text="Clientes",
            font=_get_font(19),
            fg="#212121",
            bg="#FFFFFF",
            bd=0,
        )
        lbl_title.pack(side="left")

        # Botão Fechar ✕ — container circular com hover limpo
        close_wrap = tk.Frame(header, bg="#FFFFFF", width=36, height=36, cursor="hand2")
        close_wrap.pack(side="right", padx=16, pady=14)
        close_wrap.pack_propagate(False)

        btn_close = tk.Label(
            close_wrap,
            text="✕",
            font=_get_font(14),
            fg="#757575",
            bg="#FFFFFF",
            bd=0,
            cursor="hand2",
        )
        btn_close.place(relx=0.5, rely=0.5, anchor="center")

        def _close_enter(_=None):
            close_wrap.configure(bg="#F1F5F9")
            btn_close.configure(bg="#F1F5F9", fg="#1A202C")

        def _close_leave(_=None):
            close_wrap.configure(bg="#FFFFFF")
            btn_close.configure(bg="#FFFFFF", fg="#757575")

        for w in (close_wrap, btn_close):
            w.bind("<Button-1>", lambda _: self.close())
            w.bind("<Enter>", _close_enter)
            w.bind("<Leave>", _close_leave)

        # Linha divisória abaixo do cabeçalho
        tk.Frame(inner, bg="#E0E0E0", height=1).pack(fill="x")

        # ── 2. Campo de Busca ─────────────────────────────────────────────────
        search_wrap = tk.Frame(inner, bg="#FFFFFF")
        search_wrap.pack(fill="x", padx=16, pady=(16, 16))

        # Borda sutil de 1px ao redor da busca
        search_border = tk.Frame(search_wrap, bg="#D0D5DD", bd=0, height=44)
        search_border.pack(fill="x")
        search_border.pack_propagate(False)

        search_box = tk.Frame(search_border, bg="#FFFFFF", bd=0)
        search_box.pack(fill="both", expand=True, padx=1, pady=1)

        # Campo de entrada
        self._search_var = tk.StringVar()
        self._entry = tk.Entry(
            search_box,
            textvariable=self._search_var,
            font=_get_font(13),
            fg="#94A3B8",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground="#1976D2",
            insertwidth=2,
        )
        self._entry.pack(side="left", fill="both", expand=True, padx=(12, 4), pady=6)
        self._entry.insert(0, "Buscar")
        self._is_placeholder = True

        self._entry.bind("<FocusIn>", self._on_search_focus_in)
        self._entry.bind("<FocusOut>", self._on_search_focus_out)
        self._search_var.trace_add("write", lambda *_: self._filter_clientes())

        # Lupa azul à direita
        lbl_lupa = tk.Label(search_box, image=self._ico_search, bg="#FFFFFF", bd=0)
        lbl_lupa.pack(side="right", padx=(4, 12))

        # ── 3. Lista de Clientes ──────────────────────────────────────────────
        list_container = tk.Frame(inner, bg="#FFFFFF")
        list_container.pack(fill="both", expand=True, pady=(6, 0))

        # Canvas para scroll suave
        self._canvas = tk.Canvas(list_container, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._canvas.pack(side="left", fill="both", expand=True)

        self._list_frame = tk.Frame(self._canvas, bg="#FFFFFF")
        self._canvas_win = self._canvas.create_window((0, 0), window=self._list_frame, anchor="nw")

        self._list_frame.bind("<Configure>", lambda _: self._canvas.configure(scrollregion=self._canvas.bbox("all")))
        self._canvas.bind("<Configure>", lambda e: self._canvas.itemconfig(self._canvas_win, width=e.width))
        self._canvas.bind("<MouseWheel>", lambda e: self._canvas.yview_scroll(-1 * (e.delta // 120), "units"))

        # Renderiza lista inicial
        self._render_list(self._all_clientes)

        # ── 4. Rodapé ─────────────────────────────────────────────────────────
        # Linha divisória antes do rodapé
        tk.Frame(inner, bg="#E0E0E0", height=1).pack(fill="x", side="bottom")

        footer = tk.Frame(inner, bg="#F5F5F5", height=56)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)

        # Linha divisória vertical no centro do rodapé
        tk.Frame(footer, bg="#E0E0E0", width=1).place(relx=0.5, y=0, height=56)

        # Botão Esquerdo: CANCELAR (ESC)
        self._btn_cancel = tk.Frame(footer, bg="#F5F5F5", cursor="hand2")
        self._btn_cancel.place(x=0, y=0, relwidth=0.5, height=56)

        box_cancel = tk.Frame(self._btn_cancel, bg="#F5F5F5")
        box_cancel.place(relx=0.5, rely=0.5, anchor="center")

        lbl_c1 = tk.Label(box_cancel, text="CANCELAR", font=_get_font(11, "bold"), fg="#212121", bg="#F5F5F5")
        lbl_c1.pack(side="left")
        lbl_c2 = tk.Label(box_cancel, text=" (ESC)", font=_get_font(10), fg="#757575", bg="#F5F5F5")
        lbl_c2.pack(side="left")

        for w in (self._btn_cancel, box_cancel, lbl_c1, lbl_c2):
            w.bind("<Button-1>", lambda _: self.close())
            w.bind("<Enter>", lambda _: self._set_cancel_hover(True, box_cancel, lbl_c1, lbl_c2))
            w.bind("<Leave>", lambda _: self._set_cancel_hover(False, box_cancel, lbl_c1, lbl_c2))

        # Botão Direito: + NOVO CLIENTE (INSERT)
        self._btn_novo = tk.Frame(footer, bg="#FFFFFF", cursor="hand2")
        self._btn_novo.place(relx=0.5, y=0, relwidth=0.5, height=56)

        box_novo = tk.Frame(self._btn_novo, bg="#FFFFFF")
        box_novo.place(relx=0.5, rely=0.5, anchor="center")

        lbl_n_plus = tk.Label(box_novo, text="+", font=_get_font(14, "bold"), fg="#4CAF50", bg="#FFFFFF")
        lbl_n_plus.pack(side="left")
        lbl_n_txt  = tk.Label(box_novo, text=" NOVO CLIENTE", font=_get_font(11, "bold"), fg="#424242", bg="#FFFFFF")
        lbl_n_txt.pack(side="left")
        lbl_n_sc   = tk.Label(box_novo, text=" (INSERT)", font=_get_font(10), fg="#757575", bg="#FFFFFF")
        lbl_n_sc.pack(side="left")

        for w in (self._btn_novo, box_novo, lbl_n_plus, lbl_n_txt, lbl_n_sc):
            w.bind("<Button-1>", lambda _: self._handle_novo())
            w.bind("<Enter>", lambda _: self._set_novo_hover(True, box_novo, lbl_n_plus, lbl_n_txt, lbl_n_sc))
            w.bind("<Leave>", lambda _: self._set_novo_hover(False, box_novo, lbl_n_plus, lbl_n_txt, lbl_n_sc))

    # ── Hover Helpers ─────────────────────────────────────────────────────────

    def _set_cancel_hover(self, hover: bool, box, l1, l2):
        bg = "#EAEAEA" if hover else "#F5F5F5"
        self._btn_cancel.configure(bg=bg)
        box.configure(bg=bg)
        l1.configure(bg=bg)
        l2.configure(bg=bg)

    def _set_novo_hover(self, hover: bool, box, l1, l2, l3):
        bg = "#F5FAF5" if hover else "#FFFFFF"
        self._btn_novo.configure(bg=bg)
        box.configure(bg=bg)
        l1.configure(bg=bg)
        l2.configure(bg=bg)
        l3.configure(bg=bg)

    # ── Busca e Filtro ────────────────────────────────────────────────────────

    def _on_search_focus_in(self, _=None):
        if self._is_placeholder:
            self._entry.delete(0, "end")
            self._entry.configure(fg="#212121")
            self._is_placeholder = False

    def _on_search_focus_out(self, _=None):
        if not self._entry.get().strip():
            self._entry.insert(0, "Buscar")
            self._entry.configure(fg="#94A3B8")
            self._is_placeholder = True

    def _filter_clientes(self):
        if self._is_placeholder:
            termo = ""
        else:
            termo = self._search_var.get().strip().lower()

        if termo:
            filtrados = [c for c in self._all_clientes if termo in c["nome"].lower()]
        else:
            filtrados = self._all_clientes

        self._render_list(filtrados)

    def _render_list(self, clientes):
        """Redesenha as linhas de clientes e o ícone de filtro central."""
        for child in self._list_frame.winfo_children():
            child.destroy()
        self._items_widgets.clear()
        self._filtered_clientes = clientes

        for cli in clientes:
            item = ClienteItemWidget(
                self._list_frame,
                cliente=cli,
                people_img=self._ico_people_row,
                pencil_img=self._ico_pencil,
                pencil_ctk_img=self._ico_pencil_ctk,
                on_select=self._handle_select,
                on_edit=self._handle_edit,
            )
            item.pack(fill="x")
            self._items_widgets.append(item)

        # Ícone de filtro centralizado abaixo dos clientes (três barras)
        lbl_filter = tk.Label(
            self._list_frame,
            image=self._ico_filter,
            bg="#FFFFFF",
            bd=0,
        )
        lbl_filter.pack(anchor="center", pady=(24, 20))
        lbl_filter._img = self._ico_filter

    # ── Ações ─────────────────────────────────────────────────────────────────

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
        """Fecha o modal e destrói o scrim."""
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

        try:
            if hasattr(self.top, "grab_release"):
                self.top.grab_release()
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
