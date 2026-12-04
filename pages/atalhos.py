"""
PDV - Ponto de Venda
Página: Configuração e Guia de Atalhos de Teclado
Design 100% fiel ao ConnectPlug / Caixa Bolo:
- Barra superior com:
  * Botão `< VOLTAR (SHIFT + ESC)` à esquerda
  * Campo de busca central com placeholder 'Buscar' e lupa azul
  * Botão `RESTAURAR PADRÃO (F2)` em azul à direita
- Lista categorizada com rolagem suave contendo todas as 12 seções de atalhos
- Cada linha possui:
  * Ícone de lápis de edição azul
  * Descrição da ação
  * Badges / keycaps visuais para as teclas (ex: [ Home ], [ Ctrl ] + [ F12 ])
  * Efeito hover com destaque de linha (#F2F4F7)
- Filtro em tempo real ao digitar no campo de busca
- Modal para editar/redefinir atalho ao clicar no lápis
"""

import os
import sys
import bisect
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from data.atalhos_db import (
    get_all_atalhos,
    save_shortcut,
    reset_to_defaults,
    register_listener,
)


def _set_win32_owner(child_window, parent_window):
    """
    Define a janela pai como proprietária (owner) Win32 da janela filha.
    Garante que modais overrideredirect(True) apareçam sobre o PDV
    e nunca fiquem escondidos atrás da janela principal no Windows.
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


ICONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons")


_RESOLVED_FONT_FAMILY = None
_KEYCAP_IMG_CACHE = {}


def _get_font(size, weight="normal"):
    """Retorna a fonte Roboto oficial do ConnectPlug / Material (com dimensionamento consistente em px)."""
    global _RESOLVED_FONT_FAMILY
    if isinstance(size, (int, float)) and size > 0:
        size = -int(round(size * 96 / 72))
    if _RESOLVED_FONT_FAMILY is None:
        _RESOLVED_FONT_FAMILY = "Roboto"
        try:
            families = set(tkfont.families())
            for f in ("Roboto", "Segoe UI", "Inter"):
                if f in families:
                    _RESOLVED_FONT_FAMILY = f
                    break
        except Exception:
            pass
    if weight == "semibold":
        if _RESOLVED_FONT_FAMILY == "Segoe UI":
            return ("Segoe UI Semibold", size)
        return (_RESOLVED_FONT_FAMILY, size, "bold")
    return (_RESOLVED_FONT_FAMILY, size, weight) if weight != "normal" else (_RESOLVED_FONT_FAMILY, size)


def _make_chevron_icon(size=(9, 14), color=(25, 118, 210, 255), master=None):
    """Desenha seta '<' nítida (supersampled 8x) para o botão Voltar."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = int(1.6 * scale)
    pts = [(int(w * 0.72), int(h * 0.16)), (int(w * 0.24), int(h * 0.50)), (int(w * 0.72), int(h * 0.84))]
    d.line(pts, fill=color, width=lw, joint="curve")
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_pencil_icon(size=(15, 15), color=(25, 118, 210, 255), master=None):
    """Desenha ícone de lápis vetorial em alta definição (supersampled 8x)."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Corpo inclinado do lápis (canto superior direito para inferior esquerdo)
    d.polygon([
        (int(w * 0.68), int(h * 0.14)),
        (int(w * 0.86), int(h * 0.32)),
        (int(w * 0.34), int(h * 0.84)),
        (int(w * 0.16), int(h * 0.66)),
    ], fill=color)
    # Ponta triangular
    d.polygon([
        (int(w * 0.16), int(h * 0.66)),
        (int(w * 0.34), int(h * 0.84)),
        (int(w * 0.10), int(h * 0.90)),
    ], fill=color)
    # Corte fino separando a borracha no topo
    d.line(
        [(int(w * 0.60), int(h * 0.22)), (int(w * 0.78), int(h * 0.40))],
        fill=(255, 255, 255, 255),
        width=max(2, int(0.9 * scale)),
    )
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _make_search_icon(size=(16, 16), color=(25, 118, 210, 255), master=None):
    """Desenha lupa vetorial em alta definição (supersampled 8x)."""
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = int(1.6 * scale)
    d.ellipse([int(w * 0.14), int(h * 0.14), int(w * 0.68), int(h * 0.68)], outline=color, width=lw)
    d.line([(int(w * 0.60), int(h * 0.60)), (int(w * 0.86), int(h * 0.86))], fill=color, width=lw)
    r_tip = int(0.8 * scale)
    tx, ty = int(w * 0.86), int(h * 0.86)
    d.ellipse([tx - r_tip, ty - r_tip, tx + r_tip, ty + r_tip], fill=color)
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


def _get_keycap_bg(w: int, h: int, master=None):
    """Gera fundo arredondado 8x supersampled para badges de teclas."""
    key = (id(master.winfo_toplevel()) if master is not None else 0, w, h)
    cached = _KEYCAP_IMG_CACHE.get(key)
    if cached is not None:
        return cached
    scale = 8
    W, H = max(1, w) * scale, max(1, h) * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(
        [0, 0, W - 1, H - 1],
        radius=int(3.2 * scale),
        fill=(248, 250, 252, 255),
        outline=(203, 213, 225, 255),
        width=scale,
    )
    img = ImageTk.PhotoImage(im.resize((w, h), Image.Resampling.LANCZOS), master=master)
    _KEYCAP_IMG_CACHE[key] = img
    return img


# ─────────────────────────────────────────────────────────────────────────────
# Base de Dados Completa de Atalhos (Fiel aos Screenshots ConnectPlug)
# ─────────────────────────────────────────────────────────────────────────────

DEFAULT_ATALHOS_DATA = [
    {
        "categoria": "Atalhos gerais",
        "descricao": "Estes atalhos estarão disponíveis para serem usados em todo o PDV.",
        "itens": [
            {"acao": "Voltar para o início", "teclas": ["Home"], "id": "home"},
            {"acao": "Abrir chat com suporte", "teclas": ["F1"], "id": "suporte"},
            {"acao": "Abrir janela do cliente", "teclas": ["F8"], "id": "clientes"},
            {"acao": "Abrir janela do vendedor", "teclas": ["F9"], "id": "vendedor"},
            {"acao": "Abrir modal para edição de status do pedido", "teclas": ["Alt", "+", "X"], "id": "status_pedido"},
            {"acao": "Ir para o fechamento de caixa", "teclas": ["Ctrl", "+", "F12"], "id": "fechar_caixa"},
            {"acao": "Cima", "teclas": ["▲"], "id": "cima"},
            {"acao": "Baixo", "teclas": ["▼"], "id": "baixo"},
            {"acao": "Esquerda", "teclas": ["◀"], "id": "esquerda"},
            {"acao": "Direita", "teclas": ["▶"], "id": "direita"},
            {"acao": "Voltar para a tela anterior", "teclas": ["Shift", "+", "Esc"], "id": "voltar"},
            {"acao": "Ir para o item anterior", "teclas": ["F3"], "id": "item_anterior"},
            {"acao": "Ir para o próximo item", "teclas": ["F4"], "id": "item_proximo"},
            {"acao": "Sair da ação", "teclas": ["Esc"], "id": "sair"},
            {"acao": "Confirmar a etapa de uma ação", "teclas": ["Enter"], "id": "confirmar_etapa"},
            {"acao": "Confirmar / Finalizar ação", "teclas": ["F2"], "id": "confirmar_acao"},
            {"acao": "Abrir / Fechar console", "teclas": ["Ctrl", "+", "Shift", "+", "C"], "id": "console"},
            {"acao": "Acesso de suporte", "teclas": ["Ctrl", "+", "Shift", "+", "F11"], "id": "suporte_remoto"},
            {"acao": "Abrir gaveta", "teclas": ["Ctrl", "+", "G"], "id": "abrir_gaveta"},
            {"acao": "Abrir Menu Fiscal", "teclas": ["F12"], "id": "menu_fiscal"},
            {"acao": "Sincronizar", "teclas": ["Ctrl", "+", "S"], "id": "sincronizar"},
            {"acao": "Selecionar elemento", "teclas": ["Enter"], "id": "selecionar_elem"},
            {"acao": "Cancelar seleção", "teclas": ["Esc"], "id": "cancelar_sel"},
            {"acao": "Alternar entre adicionar e remover", "teclas": ["Ctrl", "+", "Tab"], "id": "alternar_add_rem"},
            {"acao": "Abrir / Fechar a barra lateral", "teclas": ["End"], "id": "toggle_sidebar"},
            {"acao": "Imprimir", "teclas": ["Ctrl", "+", "P"], "id": "imprimir"},
            {"acao": "Copiar item", "teclas": ["Ctrl", "+", "C"], "id": "copiar_item"},
        ]
    },
    {
        "categoria": "Início",
        "descricao": "Esta é a tela inicial do pdv quando o caixa está aberto.",
        "itens": [
            {"acao": "Abrir tela do delivery", "teclas": ["D"], "id": "delivery"},
            {"acao": "Abrir tela do balcão", "teclas": ["B"], "id": "balcao"},
            {"acao": "Realizar sangria / reforço", "teclas": ["S"], "id": "sangria_reforco"},
            {"acao": "Abrir tela de últimas vendas", "teclas": ["U"], "id": "ultimas_vendas"},
            {"acao": "Abrir tela de vendas delivery", "teclas": ["W"], "id": "pedidos_delivery"},
            {"acao": "Abrir janela de crédito dos clientes", "teclas": ["C"], "id": "credito_clientes"},
            {"acao": "Abrir Crediário", "teclas": ["F"], "id": "crediario"},
            {"acao": "Abrir tela dos atendimentos", "teclas": ["A"], "id": "atendimentos"},
            {"acao": "Abrir tela das comandas", "teclas": ["Q"], "id": "comandas"},
            {"acao": "Abrir Painel de Senha", "teclas": ["E"], "id": "painel_senha"},
            {"acao": "Abrir tela das mesas", "teclas": ["M"], "id": "mesas"},
            {"acao": "Abrir tela do KDS", "teclas": ["K"], "id": "kds"},
            {"acao": "Abrir vendas em dinheiro do auto atendimento", "teclas": ["T"], "id": "auto_atendimento"},
            {"acao": "Abrir Consignado", "teclas": ["G"], "id": "consignado"},
            {"acao": "Abrir devolução", "teclas": ["V"], "id": "devolucao"},
            {"acao": "Abrir Configurações", "teclas": ["Ç"], "id": "config"},
            {"acao": "Abrir as configurações de atalhos", "teclas": ["F10"], "id": "atalhos"},
            {"acao": "Abrir área administrativa", "teclas": ["F11"], "id": "area_admin"},
            {"acao": "Abrir os consumos pendentes", "teclas": ["P"], "id": "consumos_pendentes"},
        ]
    },
    {
        "categoria": "Balcão / Delivery",
        "descricao": "Esta é a tela de seleção de produtos do modulo de balcão e delivery.",
        "itens": [
            {"acao": "Selecionar uma categoria", "teclas": ["Insert"], "id": "sel_categoria"},
            {"acao": "Abrir as configurações do balcão", "teclas": ["Ctrl", "+", "Shift", "+", "Q"], "id": "config_balcao"},
            {"acao": "Abandonar venda", "teclas": ["Ctrl", "+", "Del"], "id": "abandonar_venda"},
            {"acao": "Abrir comanda", "teclas": ["F3"], "id": "comanda_balcao"},
            {"acao": "Abrir consignado", "teclas": ["Ctrl", "+", "F3"], "id": "consignado_balcao"},
            {"acao": "Alternar produtos / comandas", "teclas": ["Shift"], "id": "alternar_prod_com"},
            {"acao": "Alternar produtos / Vouchers", "teclas": ["Ctrl", "+", "Shift", "+", "V"], "id": "alternar_vouchers"},
            {"acao": "Focar no carrinho", "teclas": ["Ctrl", "+", "P"], "id": "focar_carrinho"},
            {"acao": "Abrir modal de quantidade padrão", "teclas": ["F10"], "id": "modal_qtd"},
            {"acao": "Últimas compras do cliente", "teclas": ["Ctrl", "+", "U"], "id": "ultimas_compras"},
        ]
    },
    {
        "categoria": "Pagamento",
        "descricao": "Esta é a tela de pagamento da venda.",
        "itens": [
            {"acao": "Finalizar após a entrega", "teclas": ["F3"], "id": "finalizar_entrega"},
            {"acao": "Abrir comanda", "teclas": ["F3"], "id": "comanda_pagto"},
            {"acao": "Escolher forma de pagamento", "teclas": ["1..9"], "id": "forma_pagto"},
            {"acao": "Abrir configurações de pagamento", "teclas": ["Ctrl", "+", "Shift", "+", "Q"], "id": "config_pagto"},
            {"acao": "Enviar nota fiscal por email", "teclas": ["Ctrl", "+", "Shift", "+", "E"], "id": "email_nf"},
        ]
    },
    {
        "categoria": "Final da venda",
        "descricao": "Esta é a tela de conclusão de venda.",
        "itens": [
            {"acao": "Ir para os atendimentos", "teclas": ["A"], "id": "final_atendimentos"},
            {"acao": "Ir para o delivery", "teclas": ["D"], "id": "final_delivery"},
            {"acao": "Ir para o balcão", "teclas": ["B"], "id": "final_balcao"},
            {"acao": "Imprimir pedidos", "teclas": ["F4"], "id": "final_imprimir_pedidos"},
            {"acao": "Gerar nota", "teclas": ["F6"], "id": "final_gerar_nota"},
            {"acao": "Imprimir relatório gerencial", "teclas": ["F7"], "id": "final_relatorio"},
            {"acao": "Imprimir cupom de troca", "teclas": ["F8"], "id": "final_cupom_troca"},
        ]
    },
    {
        "categoria": "Cadastrar / Editar cliente",
        "descricao": "Esta é a tela de cadastro/edição de cliente.",
        "itens": [
            {"acao": "Salvar o cliente", "teclas": ["F2"], "id": "salvar_cliente"},
            {"acao": "Salvar e selecionar o cliente", "teclas": ["F3"], "id": "salvar_sel_cliente"},
        ]
    },
    {
        "categoria": "Vendas delivery",
        "descricao": "Esta é a tela de listagem de pedidos delivery.",
        "itens": [
            {"acao": "Edita o pedido", "teclas": ["F3"], "id": "edita_pedido"},
            {"acao": "Aceita o pedido", "teclas": ["F2"], "id": "aceita_pedido"},
            {"acao": "Alterar Status", "teclas": ["F2"], "id": "alterar_status"},
            {"acao": "Confirma o recebimento do pedido", "teclas": ["F8"], "id": "confirma_recebimento"},
            {"acao": "Abrir os detalhes do pedido", "teclas": ["Enter"], "id": "detalhes_pedido"},
            {"acao": "Cancela pedido", "teclas": ["Ctrl", "+", "Del"], "id": "cancela_pedido"},
            {"acao": "Alterna entre Informações / Produtos", "teclas": ["Tab"], "id": "alterna_info_prod"},
            {"acao": "Foca no campo de busca", "teclas": ["Tab"], "id": "foca_busca_delivery"},
            {"acao": "Confirma edição do pedido", "teclas": ["Insert"], "id": "confirma_edicao_pedido"},
        ]
    },
    {
        "categoria": "Consumos Pendentes",
        "descricao": "Esta é a tela de consumos pendentes para integração TAP.",
        "itens": [
            {"acao": "Alterna entre Consumos e Pedidos", "teclas": ["Tab"], "id": "alterna_consumos"},
            {"acao": "Gera venda do consumo", "teclas": ["F6"], "id": "gera_venda_consumo"},
            {"acao": "Aplica desconto ao consumo", "teclas": ["Ctrl", "+", "D"], "id": "desconto_consumo"},
        ]
    },
    {
        "categoria": "Painel de Senha",
        "descricao": "Esta é a tela do painel de senha.",
        "itens": [
            {"acao": "Abrir em Tela Cheia", "teclas": ["F11"], "id": "senha_fullscreen"},
            {"acao": "Alternar entre Colunas", "teclas": ["Tab"], "id": "senha_colunas"},
        ]
    },
    {
        "categoria": "Janela de Produtos/Combos",
        "descricao": "Está é a modal de edição de produto/combo.",
        "itens": [
            {"acao": "Ir para o próximo produto", "teclas": ["F5"], "id": "prod_proximo"},
            {"acao": "Ir para o produto anterior", "teclas": ["F6"], "id": "prod_anterior"},
            {"acao": "Editar quantidade", "teclas": ["Ctrl", "+", "U"], "id": "prod_qtd"},
        ]
    },
    {
        "categoria": "Janela de clientes",
        "descricao": "Está é a modal de seleção de cliente.",
        "itens": [
            {"acao": "Inserir um novo cliente", "teclas": ["Insert"], "id": "janela_cli_novo"},
            {"acao": "Mudar para modo delivery", "teclas": ["F5"], "id": "janela_cli_delivery"},
            {"acao": "Mudar para modo retirada", "teclas": ["F6"], "id": "janela_cli_retirada"},
        ]
    },
    {
        "categoria": "Barra superior do KDS",
        "descricao": "Esta barra só é visível no KDS.",
        "itens": [
            {"acao": "Alterna entre cozinha e balcão do KDS", "teclas": ["Tab"], "id": "kds_alternar"},
        ]
    },
]


class _CanvasScrollbar(tk.Canvas):
    """Barra de rolagem em Canvas nativo com cápsula anti-aliased (8x supersampling)."""

    _THUMB_COLORS = {
        "idle":   ((203, 213, 225, 255), "#CBD5E1"),
        "hover":  ((148, 163, 184, 255), "#94A3B8"),
        "active": ((100, 116, 139, 255), "#64748B"),
    }

    def __init__(self, parent, command=None, width: int = 16, bg: str = "#FFFFFF", wheel_target=None, **kw):
        super().__init__(parent, width=width, bg=bg, bd=0, highlightthickness=0, **kw)
        self._cmd = command
        self._sb_width = width
        self._wheel_target = wheel_target
        self._first = 0.0
        self._last = 1.0
        self._dragging = False
        self._drag_off = 0.0
        self._hovered = False
        self._thumb_y1 = 0.0
        self._thumb_y2 = 0.0
        self._pill_cache = {}
        self._track_item = None
        self._thumb_item = None

        self.bind("<Configure>", lambda _: self._draw())
        self.bind("<Enter>", lambda _: self._set_hover(True))
        self.bind("<Leave>", lambda _: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<MouseWheel>", self._on_wheel)

    def _on_wheel(self, event):
        if self._wheel_target is not None:
            step = -1 * (event.delta // 120) if event.delta else 0
            if step:
                self._wheel_target.yview_scroll(step * 2, "units")

    def _in_resize_border(self, event) -> bool:
        try:
            top = self.winfo_toplevel()
            if hasattr(top, "_get_resize_hit") and not getattr(top, "_is_maximized", False):
                rx = event.x_root - top.winfo_rootx()
                ry = event.y_root - top.winfo_rooty()
                return top._get_resize_hit(rx, ry) != 0
        except Exception:
            pass
        return False

    def _get_pill_img(self, pw: int, ph: int, rgba: tuple[int, int, int, int]):
        pw = max(4, int(pw))
        ph = max(pw, int(ph))
        key = (pw, ph, rgba)
        cached = self._pill_cache.get(key)
        if cached is not None:
            return cached
        if len(self._pill_cache) > 64:
            self._pill_cache.clear()
        scale = 8
        W, H = pw * scale, ph * scale
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=W // 2, fill=rgba)
        img = ImageTk.PhotoImage(im.resize((pw, ph), Image.Resampling.LANCZOS), master=self)
        self._pill_cache[key] = img
        return img

    def set(self, first, last):
        try:
            self._first = max(0.0, min(1.0, float(first)))
            self._last = max(0.0, min(1.0, float(last)))
        except Exception:
            return
        self._draw()

    def _set_hover(self, state: bool):
        if self._hovered != state:
            self._hovered = state
            self._draw()

    def _draw(self):
        self.delete("all")
        h = self.winfo_height()
        w = self.winfo_width() or self._sb_width
        if h <= 12 or self._last - self._first >= 0.999:
            self._thumb_y1 = 0.0
            self._thumb_y2 = float(h)
            return

        bar_w = 8
        pad_y = 6
        track_h = max(bar_w, h - 2 * pad_y)
        cx = (w - 2) // 2  # leve respiro à direita antes da borda da janela

        # Trilha sutil arredondada 8x supersampled
        track_img = self._get_pill_img(bar_w, track_h, (241, 245, 249, 255))
        self._track_item = self.create_image(cx, pad_y, image=track_img, anchor="n")

        span_px = max(32, int(round((self._last - self._first) * track_h)))
        span_px = min(track_h, span_px)
        max_top = max(0.0, track_h - span_px)
        denom = max(1e-6, 1.0 - (self._last - self._first))
        top_px = int(round(pad_y + (self._first / denom) * max_top))
        bot_px = top_px + span_px

        self._thumb_y1 = float(top_px)
        self._thumb_y2 = float(bot_px)

        state = "active" if self._dragging else ("hover" if self._hovered else "idle")
        rgba, _ = self._THUMB_COLORS[state]
        thumb_img = self._get_pill_img(bar_w, span_px, rgba)
        self._thumb_item = self.create_image(cx, top_px, image=thumb_img, anchor="n")

    def _on_press(self, event):
        if self._in_resize_border(event):
            return
        if self._last - self._first >= 0.999:
            return
        if self._thumb_y1 <= event.y <= self._thumb_y2:
            self._dragging = True
            self._drag_off = event.y - self._thumb_y1
            self._draw()
        else:
            self._move_to_y(event.y - (self._thumb_y2 - self._thumb_y1) / 2.0)

    def _on_drag(self, event):
        if self._dragging:
            self._move_to_y(event.y - self._drag_off)

    def _on_release(self, _=None):
        if self._dragging:
            self._dragging = False
            self._draw()

    def _move_to_y(self, top_px: float):
        if not callable(self._cmd):
            return
        h = self.winfo_height()
        pad_y = 6
        track_h = max(1, h - 2 * pad_y)
        span_frac = self._last - self._first
        span_px = max(32, span_frac * track_h)
        max_top = max(1.0, track_h - span_px)
        clamped = max(0.0, min(max_top, top_px - pad_y))
        new_first = (clamped / max_top) * max(0.0, 1.0 - span_frac)
        self._cmd("moveto", f"{new_first:.6f}")


# ─────────────────────────────────────────────────────────────────────────────
# Página Principal de Atalhos (Renderização Direta em Canvas Nativo)
# ─────────────────────────────────────────────────────────────────────────────

class AtalhosPage(ctk.CTkFrame):
    """
    Página oficial de atalhos estilo ConnectPlug:
    - Barra de navegação com Voltar, Buscar e Restaurar Padrão
    - Lista categorizada com todas as seções oficiais
    - Filtro instantâneo em tempo real
    """

    def __init__(self, parent, navigate_callback=None, **kw):
        super().__init__(parent, fg_color="#FFFFFF", corner_radius=0, **kw)
        self._nav = navigate_callback or (lambda _: None)
        self._data = get_all_atalhos()
        self._chevron_img = _make_chevron_icon((9, 14), master=self)
        self._pencil_img = _make_pencil_icon((15, 15), master=self)
        self._search_img = _make_search_icon((16, 16), master=self)

        self._build_top_bar()
        self._build_content_area()
        try:
            register_listener(self._on_shortcuts_changed)
        except Exception:
            pass

    def _build_top_bar(self):
        """Barra superior com Voltar, Campo de Busca e Restaurar Padrão."""
        top_bar = tk.Frame(self, bg="#FFFFFF", height=54)
        top_bar.pack(fill="x", side="top")
        top_bar.pack_propagate(False)

        # ── 1. Botão VOLTAR (SHIFT + ESC) ─────────────────────────────────────
        btn_back = tk.Frame(top_bar, bg="#FFFFFF", cursor="hand2")
        btn_back.pack(side="left", padx=(12, 16), fill="y")

        # Seta azul supersampled 8x
        lbl_arr = tk.Label(
            btn_back,
            image=self._chevron_img,
            bg="#FFFFFF",
            bd=0,
        )
        lbl_arr.pack(side="left", padx=(6, 8))

        # Texto 'VOLTAR' e atalho
        txt_box = tk.Frame(btn_back, bg="#FFFFFF")
        txt_box.pack(side="left")

        lbl_v = tk.Label(
            txt_box,
            text="VOLTAR",
            font=_get_font(10),
            fg="#334155",
            bg="#FFFFFF",
            bd=0,
            anchor="w",
        )
        lbl_v.pack(anchor="w")

        lbl_sc = tk.Label(
            txt_box,
            text="(SHIFT + ESC)",
            font=_get_font(8),
            fg="#64748B",
            bg="#FFFFFF",
            bd=0,
            anchor="w",
        )
        lbl_sc.pack(anchor="w")

        for w in (btn_back, lbl_arr, txt_box, lbl_v, lbl_sc):
            w.bind("<Button-1>", lambda _: self._on_back())
            w.bind("<Enter>", lambda _: [x.configure(bg="#F8FAFC") for x in (btn_back, lbl_arr, txt_box, lbl_v, lbl_sc)])
            w.bind("<Leave>", lambda _: [x.configure(bg="#FFFFFF") for x in (btn_back, lbl_arr, txt_box, lbl_v, lbl_sc)])

        # Separador vertical
        tk.Frame(top_bar, bg="#E2E8F0", width=1).pack(side="left", fill="y", pady=10)

        # ── 2. Campo de Busca Central ─────────────────────────────────────────
        search_wrap = tk.Frame(top_bar, bg="#FFFFFF")
        search_wrap.pack(side="left", fill="both", expand=True, padx=18, pady=9)

        search_border = tk.Frame(search_wrap, bg="#E2E8F0", bd=0, height=36)
        search_border.pack(side="left", fill="x", expand=True)
        search_border.pack_propagate(False)

        search_inner = tk.Frame(search_border, bg="#FFFFFF", bd=0)
        search_inner.pack(fill="both", expand=True, padx=1, pady=1)

        self._search_var = tk.StringVar()
        self._entry = tk.Entry(
            search_inner,
            textvariable=self._search_var,
            font=_get_font(10.5),
            fg="#94A3B8",
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
            insertbackground="#1976D2",
        )
        self._entry.pack(side="left", fill="both", expand=True, padx=(12, 4), pady=4)
        self._entry.insert(0, "Buscar")
        self._is_placeholder = True

        self._entry.bind("<FocusIn>", self._on_focus_in)
        self._entry.bind("<FocusOut>", self._on_focus_out)
        self._search_var.trace_add("write", lambda *_: self._filter_shortcuts())

        lbl_lupa = tk.Label(search_inner, image=self._search_img, bg="#FFFFFF", bd=0)
        lbl_lupa.pack(side="right", padx=(4, 10))
        lbl_lupa._img = self._search_img

        # ── 3. Botão RESTAURAR PADRÃO (F2) ────────────────────────────────────
        btn_restore = tk.Label(
            top_bar,
            text="RESTAURAR PADRÃO (F2)",
            font=_get_font(10, "semibold"),
            fg="#1976D2",
            bg="#FFFFFF",
            bd=0,
            cursor="hand2",
            padx=18,
        )
        btn_restore.pack(side="right", fill="y")
        btn_restore.bind("<Button-1>", lambda _: self._restaurar_padrao())
        btn_restore.bind("<Enter>", lambda _: btn_restore.configure(fg="#1565C0", bg="#F8FAFC"))
        btn_restore.bind("<Leave>", lambda _: btn_restore.configure(fg="#1976D2", bg="#FFFFFF"))

        # Linha divisória inferior
        tk.Frame(self, bg="#E2E8F0", height=1).pack(fill="x", side="top")

    def _build_content_area(self):
        """Área scrollável em Canvas nativo (zero widgets filhos = zero lag no resize/scroll)."""
        container = tk.Frame(self, bg="#FFFFFF")
        container.pack(fill="both", expand=True)

        self._canvas = tk.Canvas(container, bg="#FFFFFF", bd=0, highlightthickness=0, yscrollincrement=24)
        self._scrollbar = _CanvasScrollbar(
            container,
            command=self._canvas.yview,
            width=16,
            bg="#FFFFFF",
            wheel_target=self._canvas,
        )
        self._canvas.configure(yscrollcommand=self._scrollbar.set)

        self._canvas.pack(side="left", fill="both", expand=True)
        self._scrollbar.pack(side="right", fill="y", padx=(0, 2))

        self._drawn_w = 1000
        self._total_h = 0
        self._row_hits = []
        self._row_y1s = []
        self._sep_items = []
        self._cap_imgs = []
        self._hover_rect = None
        self._hover_idx = -1
        self._last_term = ""

        self._canvas.bind("<Configure>", lambda e: self._sync_canvas_width(e.width))
        self._canvas.bind("<Motion>", self._on_canvas_motion)
        self._canvas.bind("<Leave>", lambda _: self._set_hover_idx(-1))
        self._canvas.bind("<Button-1>", self._on_canvas_click)
        self._canvas.bind("<MouseWheel>", self._on_mousewheel)

        self._render_sections(self._data)

    def force_immediate_responsive_layout(self, w: int = None, h: int = None, fast_only: bool = False):
        """Ajusta instantaneamente a largura do Canvas durante redimensionamento da janela."""
        if w and w > 40:
            try:
                sb_w = self._scrollbar.winfo_width()
                if sb_w <= 1:
                    sb_w = 17
                self._sync_canvas_width(max(200, w - sb_w))
            except Exception:
                pass

    def _sync_canvas_width(self, new_w: int):
        if new_w <= 20 or new_w == self._drawn_w:
            return
        c = self._canvas
        dx = new_w - self._drawn_w
        self._drawn_w = new_w
        c.move("right_align", dx, 0)
        for sep_id, y_sep in self._sep_items:
            c.coords(sep_id, 16, y_sep, new_w - 16, y_sep)
        if self._hover_rect is not None and 0 <= self._hover_idx < len(self._row_hits):
            y1, y2, _ = self._row_hits[self._hover_idx]
            c.coords(self._hover_rect, 16, y1, new_w - 16, y2)
        c.configure(scrollregion=(0, 0, new_w, self._total_h))

    def _hit_test_row(self, canvas_y: float) -> int:
        if not self._row_y1s:
            return -1
        idx = bisect.bisect_right(self._row_y1s, canvas_y) - 1
        if 0 <= idx < len(self._row_hits):
            y1, y2, _ = self._row_hits[idx]
            if y1 <= canvas_y < y2:
                return idx
        return -1

    def _set_hover_idx(self, idx: int):
        if idx == self._hover_idx:
            return
        self._hover_idx = idx
        c = self._canvas
        if self._hover_rect is None:
            return
        if 0 <= idx < len(self._row_hits):
            y1, y2, _ = self._row_hits[idx]
            c.coords(self._hover_rect, 16, y1, self._drawn_w - 16, y2)
            c.itemconfigure(self._hover_rect, state="normal")
            c.configure(cursor="hand2")
        else:
            c.itemconfigure(self._hover_rect, state="hidden")
            c.configure(cursor="")

    def _on_canvas_motion(self, event):
        cy = self._canvas.canvasy(event.y)
        self._set_hover_idx(self._hit_test_row(cy))

    def _on_canvas_click(self, event):
        cy = self._canvas.canvasy(event.y)
        idx = self._hit_test_row(cy)
        if 0 <= idx < len(self._row_hits):
            self._open_edit_dialog(self._row_hits[idx][2])

    def _on_mousewheel(self, event):
        step = -1 * (event.delta // 120) if event.delta else 0
        if step:
            self._canvas.yview_scroll(step * 2, "units")

    def _render_sections(self, data_list):
        """Renderiza cada seção diretamente no Canvas nativo."""
        c = self._canvas
        prev_y = c.yview()[0] if self._total_h > 0 else 0.0
        c.delete("all")
        self._row_hits = []
        self._row_y1s = []
        self._sep_items = []
        self._cap_imgs = []
        self._hover_idx = -1

        termo = ""
        if not self._is_placeholder:
            termo = self._search_var.get().strip().lower()
        term_changed = (termo != self._last_term)
        self._last_term = termo

        cw = c.winfo_width()
        W = cw if cw > 20 else (self._drawn_w if self._drawn_w > 20 else 1000)
        self._drawn_w = W

        self._hover_rect = c.create_rectangle(16, 0, W - 16, 36, fill="#F1F5F9", outline="", state="hidden")

        f_cat = _get_font(12.5, "semibold")
        f_sub = _get_font(9.5)
        f_desc = _get_font(10.5)
        f_key = _get_font(9)
        key_font_obj = tkfont.Font(font=f_key)
        plus_w = key_font_obj.measure("+")

        y = 18
        row_h = 36

        for cat in data_list:
            itens = cat["itens"]
            if termo:
                itens = [it for it in itens if termo in it["acao"].lower() or any(termo in t.lower() for t in it["teclas"])]
                if not itens:
                    continue

            c.create_text(24, y, text=cat["categoria"], font=f_cat, fill="#1E293B", anchor="nw")
            y += 22
            c.create_text(24, y, text=cat["descricao"], font=f_sub, fill="#64748B", anchor="nw")
            y += 26

            for item in itens:
                y1 = y
                y2 = y + row_h
                cy = (y1 + y2) // 2

                c.create_image(39, cy, image=self._pencil_img, anchor="center")
                c.create_text(61, cy, text=item["acao"], font=f_desc, fill="#334155", anchor="w")

                rx = W - 38
                for tk_str in reversed(item.get("teclas", [])):
                    if tk_str == "+":
                        rx -= 2
                        c.create_text(rx, cy, text="+", font=f_key, fill="#64748B", anchor="e", tags=("right_align",))
                        rx -= (plus_w + 6)
                    else:
                        tw = key_font_obj.measure(tk_str)
                        kw_w = max(24, tw + 14)
                        cap_img = _get_keycap_bg(kw_w, 22, master=self)
                        self._cap_imgs.append(cap_img)
                        c.create_image(rx, cy, image=cap_img, anchor="e", tags=("right_align",))
                        c.create_text(
                            rx - kw_w / 2.0,
                            cy,
                            text=tk_str,
                            font=f_key,
                            fill="#334155",
                            anchor="center",
                            tags=("right_align",),
                        )
                        rx -= (kw_w + 4)

                sep_id = c.create_line(16, y2 - 1, W - 16, y2 - 1, fill="#F1F5F9")
                self._sep_items.append((sep_id, y2 - 1))
                self._row_y1s.append(y1)
                self._row_hits.append((y1, y2, item))
                y = y2

            y += 16

        self._total_h = y + 8
        c.configure(scrollregion=(0, 0, W, self._total_h))
        c.yview_moveto(0.0 if term_changed else prev_y)

    def _open_edit_dialog(self, item):
        """Abre diálogo ConnectPlug para alterar o atalho — 100% fiel ao screenshot ConnectPlug."""
        if getattr(self, "_active_dialog", None) is not None:
            try:
                if self._active_dialog.winfo_exists():
                    if getattr(self, "_active_scrim", None) is not None and self._active_scrim.winfo_exists():
                        self._active_scrim.lift()
                    self._active_dialog.lift()
                    self._active_dialog.focus_force()
                    return
            except Exception:
                pass
            self._active_dialog = None
            self._active_scrim = None

        top = self.winfo_toplevel()
        top.update_idletasks()
        rx = top.winfo_rootx()
        ry = top.winfo_rooty()
        rw = top.winfo_width()
        rh = top.winfo_height()

        # 1. Scrim (fundo escurecido semi-transparente sobre o PDV)
        scrim = tk.Toplevel(top)
        scrim.overrideredirect(True)
        scrim.configure(bg="#000000")
        try:
            scrim.attributes("-alpha", 0.45)
        except Exception:
            pass
        scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
        scrim.attributes("-topmost", True)
        _set_win32_owner(scrim, top)

        # 2. Janela Modal de Alteração de Atalho (altura aumentada para garantir visibilidade com DPI scaling)
        W, H = 460, 270
        x = rx + (rw - W) // 2
        y = ry + (rh - H) // 2

        dialog = tk.Toplevel(top)
        dialog.overrideredirect(True)
        dialog.configure(bg="#FFFFFF")
        dialog.geometry(f"{W}x{H}+{x}+{y}")
        dialog.attributes("-topmost", True)
        _set_win32_owner(dialog, top)

        self._active_dialog = dialog
        self._active_scrim = scrim

        def _close_dialog(_=None):
            self._active_dialog = None
            self._active_scrim = None
            try:
                dialog.grab_release()
            except Exception:
                pass
            try:
                dialog.destroy()
            except Exception:
                pass
            try:
                scrim.destroy()
            except Exception:
                pass
            try:
                top.lift()
                top.focus_force()
                self.focus_set()
            except Exception:
                pass

        scrim.bind("<Button-1>", _close_dialog)

        # Borda externa sutil
        border = tk.Frame(dialog, bg="#CBD5E1", bd=0)
        border.pack(fill="both", expand=True)

        inner = tk.Frame(border, bg="#FFFFFF")
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # ── HEADER (Fundo Branco, Ícone Teclado, Título 'Alterar atalho', Botão ✕) ──
        hdr = tk.Frame(inner, bg="#FFFFFF", height=46)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)

        tk.Label(
            hdr,
            text="⌨",
            font=_get_font(15),
            fg="#424242",
            bg="#FFFFFF",
            bd=0,
        ).pack(side="left", padx=(16, 8))

        tk.Label(
            hdr,
            text="Alterar atalho",
            font=_get_font(13),
            fg="#212121",
            bg="#FFFFFF",
            bd=0,
        ).pack(side="left")

        btn_x = tk.Label(
            hdr,
            text="✕",
            font=_get_font(13),
            fg="#424242",
            bg="#FFFFFF",
            bd=0,
            cursor="hand2",
            padx=16,
        )
        btn_x.pack(side="right", fill="y")
        btn_x.bind("<Button-1>", _close_dialog)
        btn_x.bind("<Enter>", lambda _: btn_x.configure(fg="#1976D2", bg="#F8FAFC"))
        btn_x.bind("<Leave>", lambda _: btn_x.configure(fg="#424242", bg="#FFFFFF"))

        # Linha divisória inferior do header
        tk.Frame(inner, bg="#EEEEEE", height=1).pack(side="top", fill="x")

        # ── FOOTER: 50% CANCELAR | 50% CONFIRMAR (empacotado primeiro no rodapé para nunca ser cortado) ──
        footer = tk.Frame(inner, bg="#FFFFFF", height=48)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)

        # Linha divisória superior do rodapé
        tk.Frame(inner, bg="#E0E0E0", height=1).pack(side="bottom", fill="x")

        # Initial keys setup
        initial_keys = "".join([t if t == "+" else t.upper() for t in item.get("teclas", [])])
        captured_keys = {"value": initial_keys}

        def _salvar_shortcut(_=None):
            novo = captured_keys["value"].strip()
            if novo:
                tokens = [t.strip() for t in novo.split("+") if t.strip()]
                res = []
                for idx, tok in enumerate(tokens):
                    res.append(tok.capitalize() if len(tok) > 1 and not tok.startswith("F") else tok)
                    if idx < len(tokens) - 1:
                        res.append("+")
                item["teclas"] = res
                action_id = item.get("id")
                if action_id:
                    save_shortcut(action_id, res)
                else:
                    self._filter_shortcuts()
            _close_dialog()

        # CANCELAR (Lado Esquerdo - 50%)
        btn_cancel = tk.Label(
            footer,
            text="CANCELAR",
            font=_get_font(11, "bold"),
            fg="#424242",
            bg="#FFFFFF",
            bd=0,
            cursor="hand2",
        )
        btn_cancel.pack(side="left", fill="both", expand=True)

        def _c_enter(_):
            btn_cancel.configure(bg="#F5F5F5", fg="#212121")

        def _c_leave(_):
            btn_cancel.configure(bg="#FFFFFF", fg="#424242")

        btn_cancel.bind("<Button-1>", _close_dialog)
        btn_cancel.bind("<Enter>", _c_enter)
        btn_cancel.bind("<Leave>", _c_leave)

        # Divisor vertical entre os dois botões
        tk.Frame(footer, bg="#E0E0E0", width=1).pack(side="left", fill="y")

        # CONFIRMAR (Lado Direito - 50% - Verde #4CAF50)
        btn_ok = tk.Label(
            footer,
            text="CONFIRMAR",
            font=_get_font(11, "bold"),
            fg="#FFFFFF",
            bg="#4CAF50",
            bd=0,
            cursor="hand2",
        )
        btn_ok.pack(side="left", fill="both", expand=True)

        def _ok_enter(_):
            btn_ok.configure(bg="#43A047")

        def _ok_leave(_):
            btn_ok.configure(bg="#4CAF50")

        btn_ok.bind("<Button-1>", _salvar_shortcut)
        btn_ok.bind("<Enter>", _ok_enter)
        btn_ok.bind("<Leave>", _ok_leave)

        # ── CORPO DO MODAL (preenche o centro entre o header e o footer) ──
        body = tk.Frame(inner, bg="#FFFFFF", padx=20, pady=16)
        body.pack(side="top", fill="both", expand=True)

        # Caixa cinza claro com nome da ação, combinação de teclas e ✕ azul
        field_card = tk.Frame(body, bg="#F0F2F5", bd=0)
        field_card.pack(fill="x")

        lbl_acao = tk.Label(
            field_card,
            text=item["acao"],
            font=_get_font(10),
            fg="#1976D2",
            bg="#F0F2F5",
            bd=0,
            anchor="w",
        )
        lbl_acao.pack(fill="x", padx=12, pady=(8, 2))

        key_line = tk.Frame(field_card, bg="#F0F2F5")
        key_line.pack(fill="x", padx=12, pady=(0, 8))

        lbl_keys = tk.Label(
            key_line,
            text=captured_keys["value"],
            font=_get_font(14, "bold"),
            fg="#212121",
            bg="#F0F2F5",
            bd=0,
            anchor="w",
        )
        lbl_keys.pack(side="left", fill="x", expand=True)

        def _clear_keys(_=None):
            captured_keys["value"] = ""
            lbl_keys.configure(text="")

        btn_clear = tk.Label(
            key_line,
            text="✕",
            font=_get_font(13, "bold"),
            fg="#1976D2",
            bg="#F0F2F5",
            bd=0,
            cursor="hand2",
            padx=4,
        )
        btn_clear.pack(side="right")
        btn_clear.bind("<Button-1>", _clear_keys)
        btn_clear.bind("<Enter>", lambda _: btn_clear.configure(fg="#D32F2F"))
        btn_clear.bind("<Leave>", lambda _: btn_clear.configure(fg="#1976D2"))

        # Linha azul de 2px (underline)
        tk.Frame(body, bg="#1976D2", height=2).pack(fill="x")

        # Texto explicativo exatamente como na foto de referência
        tk.Label(
            body,
            text="Precione a combinação de teclas desejada",
            font=_get_font(10),
            fg="#757575",
            bg="#FFFFFF",
            bd=0,
            anchor="w",
        ).pack(fill="x", pady=(8, 0))

        # ── CAPTURA DE TECLAS ──
        _modifiers = {"Control": False, "Alt": False, "Shift": False}

        def _format_key_name(k: str) -> str:
            if k.startswith("KP_") and len(k) == 4 and k[3].isdigit():
                return k[3]
            if k == "KP_Enter":
                return "ENTER"
            if k == "KP_Delete":
                return "DEL"
            key_map = {
                "Return": "ENTER",
                "Escape": "ESC",
                "BackSpace": "BACKSPACE",
                "Tab": "TAB",
                "Delete": "DEL",
                "Insert": "INSERT",
                "Home": "HOME",
                "End": "END",
                "Prior": "PAGE UP",
                "Next": "PAGE DOWN",
                "Up": "▲",
                "Down": "▼",
                "Left": "◀",
                "Right": "▶",
                "space": "ESPAÇO",
            }
            if k in key_map:
                return key_map[k]
            if k.startswith("F") and k[1:].isdigit():
                return k.upper()
            return k.upper()

        def _on_key(event):
            key = event.keysym
            if key in ("Control_L", "Control_R"):
                _modifiers["Control"] = True
                return
            if key in ("Alt_L", "Alt_R"):
                _modifiers["Alt"] = True
                return
            if key in ("Shift_L", "Shift_R"):
                _modifiers["Shift"] = True
                return

            ctrl = _modifiers["Control"] or bool(event.state & 0x0004)
            shift = _modifiers["Shift"] or bool(event.state & 0x0001)
            alt = _modifiers["Alt"] or (bool(event.state & 0x20000) if sys.platform == "win32" else (bool(event.state & 0x20000) or bool(event.state & 0x0008)))

            parts = []
            if ctrl:
                parts.append("CTRL")
            if alt:
                parts.append("ALT")
            if shift and key not in ("Shift_L", "Shift_R"):
                parts.append("SHIFT")

            formatted = _format_key_name(key)
            if formatted not in parts:
                parts.append(formatted)

            combo = "+".join(parts)
            captured_keys["value"] = combo
            lbl_keys.configure(text=combo)

        def _on_key_release(event):
            key = event.keysym
            if key in ("Control_L", "Control_R"):
                _modifiers["Control"] = False
            if key in ("Alt_L", "Alt_R"):
                _modifiers["Alt"] = False
            if key in ("Shift_L", "Shift_R"):
                _modifiers["Shift"] = False

        for w in (dialog, inner, body, field_card, key_line, lbl_keys):
            w.bind("<KeyPress>", _on_key)
            w.bind("<KeyRelease>", _on_key_release)

        dialog.focus_force()

    def close_active_dialog(self) -> bool:
        """Fecha o diálogo se estiver aberto. Retorna True se fechou."""
        if getattr(self, "_active_dialog", None) is not None:
            try:
                self._active_dialog.grab_release()
            except Exception:
                pass
            try:
                self._active_dialog.destroy()
            except Exception:
                pass
            try:
                if getattr(self, "_active_scrim", None) is not None:
                    self._active_scrim.destroy()
            except Exception:
                pass
            self._active_dialog = None
            self._active_scrim = None
            return True
        return False

    def close_active_popups(self) -> bool:
        """Alias para compatibilidade com navegação global."""
        return self.close_active_dialog()


    def _restaurar_padrao(self):
        """Restaura todos os atalhos para os valores originais de fábrica."""
        reset_to_defaults()
        self._data = get_all_atalhos()
        self._filter_shortcuts()
        messagebox.showinfo("Atalhos", "Todos os atalhos foram restaurados para o padrão do sistema!")

    def _on_shortcuts_changed(self):
        self._data = get_all_atalhos()
        self._filter_shortcuts()

    def _on_focus_in(self, _=None):
        if self._is_placeholder:
            self._entry.delete(0, "end")
            self._entry.configure(fg="#212121")
            self._is_placeholder = False

    def _on_focus_out(self, _=None):
        if not self._entry.get().strip():
            self._entry.insert(0, "Buscar")
            self._entry.configure(fg="#94A3B8")
            self._is_placeholder = True

    def _filter_shortcuts(self):
        self._render_sections(self._data)

    def set_return_to(self, page_id: str):
        self._return_to = page_id or "home"

    def _on_back(self):
        """Retorna para a tela anterior (balcão ou home)."""
        try:
            self.focus_set()
        except Exception:
            pass
        target = getattr(self, "_return_to", "home") or "home"
        self._nav(target)
