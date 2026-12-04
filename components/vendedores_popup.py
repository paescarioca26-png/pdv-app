"""
PDV - Ponto de Venda
Componente: Popup / Modal de Seleção de Vendedor
Layout 100% fiel à referência do ConnectPlug:
- Cabeçalho: Ícone de vendedor + "Vendedor" + botão "✕"
- Campo de busca com borda sutil, placeholder "Buscar" e lupa azul
- Lista de vendedores com ícone individual de pessoa
- Ícone de filtro centralizado abaixo da lista
- Backdrop escurecido semi-transparente (scrim) sobre a tela
"""

import os
import sys
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from data.vendedores_db import get_all_vendedores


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


def _load_person_icon(size=(20, 20), color=(117, 117, 117, 255)):
    """Carrega o ícone de pessoa única de assets/icons tingido de cinza ou gera fallback."""
    path = os.path.join(ICONS_DIR, "icon_person_solid.png")
    if os.path.exists(path):
        try:
            im = Image.open(path).convert("RGBA")
            r, g, b, a = im.split()
            color_img = Image.new("RGBA", im.size, color)
            tinted = Image.composite(color_img, Image.new("RGBA", im.size, (0, 0, 0, 0)), a)
            tinted = tinted.resize(size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(tinted)
        except Exception:
            pass

    # Fallback desenhado via ImageDraw
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w, h = size
    # Cabeça
    d.ellipse([w * 0.28, h * 0.08, w * 0.72, h * 0.52], fill=color)
    # Tronco
    d.pieslice([w * 0.10, h * 0.52, w * 0.90, h * 1.12], 180, 360, fill=color)
    return ImageTk.PhotoImage(im)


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


def _fb_search(size=(20, 20)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (2, 136, 209, 255)
    d.ellipse([2, 2, 13, 13], outline=col, width=2)
    d.line([(11, 11), (17, 17)], fill=col, width=2)
    return im


def _fb_filter(size=(24, 16)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (189, 189, 189, 255)
    d.rounded_rectangle([0, 1, 24, 4], radius=1, fill=col)
    d.rounded_rectangle([4, 6, 20, 9], radius=1, fill=col)
    d.rounded_rectangle([8, 11, 16, 14], radius=1, fill=col)
    return im


def _fb_close(size=(16, 16)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (117, 117, 117, 255)
    d.line([(2, 2), (14, 14)], fill=col, width=2)
    d.line([(2, 14), (14, 2)], fill=col, width=2)
    return im


def _bring_to_foreground(window):
    """Traz a janela raiz e seus modais para a frente no Windows."""
    try:
        window.lift()
        window.attributes("-topmost", True)
        window.attributes("-topmost", False)
        window.focus_force()
    except Exception:
        pass


def _set_win32_owner(child_window, parent_window):
    """Vincula a janela filha à janela pai via Win32 API."""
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
# Linha de Vendedor na Lista
# ─────────────────────────────────────────────────────────────────────────────

class VendedorItemWidget(tk.Frame):
    """Linha única de vendedor com ícone de pessoa e nome com efeito hover."""

    def __init__(self, parent, vendedor: dict, person_img, on_select=None, **kw):
        super().__init__(parent, bg="#FFFFFF", height=52, cursor="hand2", **kw)
        self.pack_propagate(False)
        self.vendedor = vendedor
        self._on_select = on_select
        self._bg_default = "#FFFFFF"
        self._bg_hover   = "#F8FAFC"

        # Ícone de pessoa à esquerda
        lbl_ico = tk.Label(self, image=person_img, bg="#FFFFFF", bd=0)
        lbl_ico.pack(side="left", padx=(24, 16))
        lbl_ico._img = person_img

        # Nome do vendedor
        lbl_nome = tk.Label(
            self,
            text=vendedor["nome"],
            font=_get_font(13),
            fg="#212121",
            bg="#FFFFFF",
            bd=0,
            anchor="w",
        )
        lbl_nome.pack(side="left", fill="both", expand=True)

        for w in (self, lbl_ico, lbl_nome):
            w.bind("<Button-1>", self._handle_click)
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)

    def _handle_click(self, _=None):
        if self._on_select:
            self._on_select(self.vendedor)

    def _on_enter(self, _=None):
        self.configure(bg=self._bg_hover)
        for child in self.winfo_children():
            try:
                child.configure(bg=self._bg_hover)
            except Exception:
                pass

    def _on_leave(self, _=None):
        self.configure(bg=self._bg_default)
        for child in self.winfo_children():
            try:
                child.configure(bg=self._bg_default)
            except Exception:
                pass


# ─────────────────────────────────────────────────────────────────────────────
# Popup Modal Principal de Vendedores
# ─────────────────────────────────────────────────────────────────────────────

class VendedoresPopup:
    """
    Modal de Vendedores fiel à referência do ConnectPlug:
    - Largura ~792px, Altura ~540px
    - Backdrop escurecido semi-transparente
    - Cabeçalho com ícone de pessoa, título 'Vendedor' e botão ✕
    - Busca com placeholder 'Buscar' e lupa azul à direita
    - Lista de vendedores com ícone de pessoa individual
    - Ícone de filtro centralizado abaixo da lista
    """

    WIDTH  = 792
    HEIGHT = 540

    def __init__(self, parent, on_select=None, on_close=None):
        self._parent = parent
        self._on_select = on_select
        self._on_close = on_close
        self._all_vendedores = list(get_all_vendedores())
        self._items_widgets = []
        self._filtered_vendedores = []
        self._is_closed = False

        # Garante que a aplicação principal (PDV) venha para a frente de tudo no Windows
        _bring_to_foreground(self._parent)

        # Carrega os ícones oficiais fiéis à foto de referência
        self._ico_person_hdr = _load_person_icon((22, 22), color=(97, 97, 97, 255))
        self._ico_person_row = _load_person_icon((20, 20), color=(117, 117, 117, 255))
        self._ico_search     = _load_icon("modal_search.png", _fb_search, (20, 20))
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

        # Constrói a interface fiel à foto
        self._build_ui()

        # Ordena: scrim embaixo, popup em cima
        self._scrim.lift(self._parent)
        self.top.lift(self._scrim)

        # Foco e ativação modal (sem grab_set para permitir cliques no scrim ativarem a janela)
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
        # ── Borda externa sutil ──────────────────────────────────────────────
        border_frame = tk.Frame(self.top, bg="#D0D7E0", bd=0)
        border_frame.pack(fill="both", expand=True)

        inner = tk.Frame(border_frame, bg="#FFFFFF", bd=0)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── 1. Cabeçalho ──────────────────────────────────────────────────────
        header = tk.Frame(inner, bg="#FFFFFF", height=66)
        header.pack(fill="x")
        header.pack_propagate(False)

        # Ícone de pessoa
        lbl_hico = tk.Label(header, image=self._ico_person_hdr, bg="#FFFFFF", bd=0)
        lbl_hico.pack(side="left", padx=(20, 10))

        # Título "Vendedor"
        lbl_title = tk.Label(
            header,
            text="Vendedor",
            font=_get_font(19),
            fg="#212121",
            bg="#FFFFFF",
            bd=0,
        )
        lbl_title.pack(side="left")

        # Botão Fechar ✕ — container circular com hover suave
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
        self._search_var.trace_add("write", lambda *_: self._filter_vendedores())

        # Lupa azul à direita
        lbl_lupa = tk.Label(search_box, image=self._ico_search, bg="#FFFFFF", bd=0)
        lbl_lupa.pack(side="right", padx=(4, 12))

        # ── 3. Lista de Vendedores ────────────────────────────────────────────
        list_container = tk.Frame(inner, bg="#FFFFFF")
        list_container.pack(fill="both", expand=True, pady=(6, 16))

        # Canvas para scroll suave
        self._canvas = tk.Canvas(list_container, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._canvas.pack(side="left", fill="both", expand=True)

        self._list_frame = tk.Frame(self._canvas, bg="#FFFFFF")
        self._canvas_win = self._canvas.create_window((0, 0), window=self._list_frame, anchor="nw")

        self._list_frame.bind("<Configure>", lambda _: self._canvas.configure(scrollregion=self._canvas.bbox("all")))
        self._canvas.bind("<Configure>", lambda e: self._canvas.itemconfig(self._canvas_win, width=e.width))
        self._canvas.bind("<MouseWheel>", lambda e: self._canvas.yview_scroll(-1 * (e.delta // 120), "units"))

        # Renderiza a lista inicial de vendedores
        self._render_list(self._all_vendedores)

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

    def _filter_vendedores(self):
        if self._is_placeholder:
            termo = ""
        else:
            termo = self._search_var.get().strip().lower()

        if termo:
            filtrados = [v for v in self._all_vendedores if termo in v["nome"].lower()]
        else:
            filtrados = self._all_vendedores

        self._render_list(filtrados)

    def _render_list(self, vendedores):
        """Redesenha as linhas de vendedores e o ícone de filtro central."""
        for child in self._list_frame.winfo_children():
            child.destroy()
        self._items_widgets.clear()
        self._filtered_vendedores = vendedores

        for vend in vendedores:
            item = VendedorItemWidget(
                self._list_frame,
                vendedor=vend,
                person_img=self._ico_person_row,
                on_select=self._handle_select,
            )
            item.pack(fill="x")
            self._items_widgets.append(item)

        # Ícone de filtro centralizado abaixo da lista (três barras decrescentes)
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
        if self._filtered_vendedores:
            self._handle_select(self._filtered_vendedores[0])

    def _handle_select(self, vendedor):
        self.close()
        if self._on_select:
            self._on_select(vendedor)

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

