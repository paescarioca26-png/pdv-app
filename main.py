"""
PDV - Ponto de Venda
Arquivo principal — ponto de entrada do aplicativo
- Cabeçalho único estilo ConnectPlug com nome 'Pães Carioca'
- Tela de login com PIN ativa por padrão
- Navegação para telas internas e logout
"""

import sys
import tkinter as tk
import os
import ctypes
from ctypes import wintypes
import datetime
import time
import customtkinter as ctk
from PIL import Image

from config import APP_NAME, APP_WIDTH, APP_HEIGHT, APP_MIN_WIDTH, APP_MIN_HEIGHT, APP_VERSION, COLORS
from fonts import init_fonts, get_font
from database import initialize_firebase
from components.sidebar import Sidebar
from components.update_dialog import UpdateDialog
from pages.login import LoginPage
from pages.home import HomePage
from pages.caixa import CaixaPage
from pages.placeholder import PlaceholderPage
from pages.atalhos import AtalhosPage
from pages.cliente_cadastro import ClienteCadastroPage
from pages.final_venda import FinalVendaPage
from pages.ultimas_vendas import UltimasVendasPage
from pages.gaveta import GavetaPage
from pages.fechar_caixa import FecharCaixaPage
from pages.fechamento_resumo import FechamentoResumoPage
from pages.abertura_caixa import AberturaPage
from pages.configuracoes import ConfiguracoesPage
from pages.area_admin import AreaAdminPage
from components.clientes_popup import ClientesPopup
from components.vendedores_popup import VendedoresPopup
from data.vendedores_db import get_active_vendedor, set_active_vendedor
from updater import check_update_async
from data.atalhos_db import get_shortcut_keys, normalize_key_combo, normalize_event

# Garante identificador de processo para atalho e agrupamento no Windows
if sys.platform == "win32":
    try:
        app_id = "paocarioca.pdv.app"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


# ── Patch de performance: suprime redesenho CTk durante drag nativo ──────────
# CTkBaseClass._update_dimensions_event dispara _draw() em cada widget CTk a
# cada <Configure> (60fps durante drag). Como o drag é nativo Win32, os widgets
# visualmente ficam corretos sem redesenho — podemos pular até o drag terminar.
try:
    import customtkinter.windows.widgets.core_widget_classes.widget_base_class as _ctk_base
    _ctk_orig_update_dims = _ctk_base.CTkBaseClass._update_dimensions_event

    def _patched_update_dimensions(ctk_self, event):
        """Pula redesenho CTk durante drag nativo (restaurado ao soltar a borda)."""
        try:
            root = ctk_self.winfo_toplevel()
            if getattr(root, "_in_native_resize", False):
                return
        except Exception:
            pass
        return _ctk_orig_update_dims(ctk_self, event)

    _ctk_base.CTkBaseClass._update_dimensions_event = _patched_update_dimensions
except Exception:
    pass  # Se a versão do CTk mudar a estrutura interna, ignora o patch
# ─────────────────────────────────────────────────────────────────────────────


class PDVApp(ctk.CTk):
    """Janela principal do aplicativo PDV com cabeçalho único estilo ConnectPlug."""

    def __init__(self):
        super().__init__()

        # Inicializa fontes oficiais
        init_fonts()

        # Diretório base
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            self.base_dir = sys._MEIPASS
        else:
            self.base_dir = os.path.dirname(os.path.abspath(__file__))

        # Configuração da janela sem barra nativa duplicada (cabeçalho único)
        self.overrideredirect(True)
        self.geometry(f"{APP_WIDTH}x{APP_HEIGHT}")
        self.minsize(APP_MIN_WIDTH, APP_MIN_HEIGHT)
        self.configure(fg_color=COLORS["bg_screen"])
        self._current_page_id = "home"
        self._previous_page_id = "home"

        # Ícone da janela e taskbar no Windows
        self._set_app_icon()
        self._setup_taskbar()

        # Centraliza a janela na tela
        self._center_window()

        # Monta o Cabeçalho Único no modelo ConnectPlug com nome 'Pães Carioca'
        self._build_header()

        # Container principal do corpo (abaixo do cabeçalho) — place com tamanho relativo
        # para evitar a cascata de eventos <Configure> do pack/grid em 290+ widgets
        self.body_container = tk.Frame(self, bg=COLORS["bg_screen"])
        # y=46 = altura do top_bar; height=-46 = altura total - 46px do header
        self.body_container.place(x=0, y=46, relwidth=1.0, relheight=1.0, height=-46)

        # Inicializa o Firebase em segundo plano
        initialize_firebase()

        # Monta layout interno (sidebar + content_area dentro de body_container)
        self._build_internal_layout()

        # Exibe a tela de Login
        self._show_login()

        # Inicia o relógio do cabeçalho
        self._start_clock()

        # Atalhos do teclado conforme menu
        self._setup_keyboard_shortcuts()

        # Verifica atualização em background (3s após abrir)
        self.after(3000, self._check_for_updates)

    def _update_dimensions_event(self, event=None):
        """Ignora eventos <Configure> propagados de widgets filhos para não sobrecarregar o resize."""
        if event is not None and event.widget is not self:
            return
        return super()._update_dimensions_event(event)

    def _setup_keyboard_shortcuts(self):
        """Atalhos globais de teclado dinâmicos integrados com data/atalhos_db."""
        # ── bind_all garante captura independente de qual widget tem foco ──
        self.bind_all("<Key>",          self._on_global_keypress)
        self.bind_all("<Shift-Escape>", self._on_global_shift_escape, add="+")
        self.bind_all("<Escape>",       self._on_global_escape, add="+")

        # Teclas de função F1..F12 (bind_all já pega, mas registrar explicitamente
        # garante que 'return "break"' funcione corretamente em qualquer nível)
        for fn in range(1, 13):
            self.bind_all(f"<F{fn}>",         self._on_global_keypress, add="+")
            self.bind_all(f"<Control-F{fn}>", self._on_global_keypress, add="+")
            self.bind_all(f"<Shift-F{fn}>",   self._on_global_keypress, add="+")

        # ── Clique em qualquer lugar (não-entrada) devolve foco à janela raiz ──
        self.bind_all("<Button-1>", self._on_any_click, add="+")

        # ── Reativação da janela: mantém popups/modais sempre no topo e focados ──
        self.bind("<FocusIn>", self._on_app_focus_in, add="+")

    def _on_app_focus_in(self, event):
        """Ao alternar de janelas (Alt+Tab ou clique na barra de tarefas), garante que qualquer
        popup ou modal ativo permaneça visível, no topo da janela e focado."""
        try:
            if event.widget != self:
                return
            # Popups globais de Clientes e Vendedores — só re-levanta se o popup ainda existe
            if hasattr(self, "_clientes_popup") and self._clientes_popup:
                pop = getattr(self._clientes_popup, "top", None)
                sc  = getattr(self._clientes_popup, "_scrim", None)
                if pop and pop.winfo_exists():
                    if sc and sc.winfo_exists():
                        sc.lift(self)
                        pop.lift(sc)
                    else:
                        pop.lift(self)
                    pop.after(15, lambda p=pop: p.focus_force() if p.winfo_exists() else None)
                    return
                else:
                    # Popup foi fechado; limpa a referência para não re-levantar na próxima vez
                    self._clientes_popup = None
            if hasattr(self, "_vendedores_popup") and self._vendedores_popup:
                pop = getattr(self._vendedores_popup, "top", None)
                sc  = getattr(self._vendedores_popup, "_scrim", None)
                if pop and pop.winfo_exists():
                    if sc and sc.winfo_exists():
                        sc.lift(self)
                        pop.lift(sc)
                    else:
                        pop.lift(self)
                    pop.after(15, lambda p=pop: p.focus_force() if p.winfo_exists() else None)
                    return
                else:
                    self._vendedores_popup = None
            # Popups da página de Balcão — só re-levanta se a página ativa é o Balcão
            balcao_page = self._pages.get("balcao") or self._pages.get("caixa")
            if (hasattr(self, "_current_page") and self._current_page
                    and self._current_page is balcao_page):
                page = self._current_page
                for pop_attr, sc_attr in [
                    ("_edit_popup",    "_edit_scrim"),
                    ("_cfg_popup",     "_cfg_scrim"),
                    ("_qty_popup",     "_qty_scrim"),
                    ("_obs_popup",     "_obs_scrim"),
                    ("_abandon_popup", "_abandon_scrim"),
                    ("_pagto_popup",   "_pagto_scrim"),
                    ("_disc_popup",    "_disc_scrim"),
                ]:
                    pop = getattr(page, pop_attr, None)
                    sc  = getattr(page, sc_attr, None)
                    if pop and pop.winfo_exists():
                        if sc and sc.winfo_exists():
                            sc.lift(self)
                            pop.lift(sc)
                        else:
                            pop.lift(self)
                        pop.after(15, lambda p=pop: p.focus_force() if p.winfo_exists() else None)
                        return
        except Exception:
            pass

    def _has_active_overlay(self) -> bool:
        """Retorna True se houver qualquer popup, diálogo modal ou dropdown aberto."""
        for attr in ("_clientes_popup", "_vendedores_popup"):
            mod = getattr(self, attr, None)
            if mod is not None:
                top = getattr(mod, "top", None)
                try:
                    if top is not None and top.winfo_exists():
                        return True
                except Exception:
                    pass
        page = getattr(self, "_current_page", None)
        if page is not None:
            for attr in (
                "_qty_popup", "_obs_popup", "_abandon_popup",
                "_edit_popup", "_cfg_popup", "_disc_popup", "_pagto_popup",
                "_active_dialog", "_active_dropdown",
            ):
                w = getattr(page, attr, None)
                try:
                    if w is not None and w.winfo_exists():
                        return True
                except Exception:
                    pass
            for attr in ("_active_popup", "_calendar_popup"):
                mod = getattr(page, attr, None)
                top = getattr(mod, "top", None) if mod is not None else None
                try:
                    if top is not None and top.winfo_exists():
                        return True
                except Exception:
                    pass
            for dd_attr in ("f_nasc", "f_tipo", "f_genero", "f_estado", "f_categoria"):
                dd = getattr(page, dd_attr, None)
                pop = getattr(dd, "_popup", None) if dd is not None else None
                try:
                    if pop is not None and pop.winfo_exists():
                        return True
                except Exception:
                    pass
        return False

    def _close_active_overlays(self):
        """Fecha quaisquer popups, diálogos ou dropdowns ativos (globais e da página atual)."""
        for attr in ("_clientes_popup", "_vendedores_popup"):
            mod = getattr(self, attr, None)
            if mod is not None:
                setattr(self, attr, None)
                try:
                    mod.close()
                except Exception:
                    pass
        page = getattr(self, "_current_page", None)
        if page is not None:
            for method_name in ("close_active_popups", "close_active_dialog"):
                fn = getattr(page, method_name, None)
                if callable(fn):
                    try:
                        fn()
                    except Exception:
                        pass

    def _on_any_click(self, event):
        """Ao clicar em qualquer lugar fora de um campo de texto, devolve o foco à janela raiz
        para que os atalhos de teclado globais funcionem corretamente."""
        # Ignora cliques que ocorrem durante (ou logo após) um resize nativo de borda
        if getattr(self, "_in_native_resize", False):
            return
        try:
            rx = event.x_root - self.winfo_rootx()
            ry = event.y_root - self.winfo_rooty()
            if not getattr(self, "_is_maximized", False) and self._get_resize_hit(rx, ry) != 0:
                return
            w = event.widget
            # Não rouba foco nem levanta a raiz se o clique ocorreu dentro de um popup/diálogo Toplevel
            if w.winfo_toplevel() != self:
                return
            # Não rouba foco nem levanta a raiz se houver popup/diálogo/dropdown aberto
            if self._has_active_overlay():
                return
            # Não rouba foco se houver uma janela modal com grab ativo
            if self.grab_current() is not None:
                return
            try:
                self.lift()
            except Exception:
                pass
            cls_name = type(w).__name__
            if not any(t in cls_name for t in ("Entry", "Text", "CTkEntry", "CTkTextbox", "Canvas")):
                self.focus_set()
        except Exception:
            pass

    def _are_shortcuts_disabled(self) -> bool:
        """Retorna True se os atalhos de teclado devem ser suprimidos (ex: tela de Login ou Abertura de Caixa)."""
        if hasattr(self, "login_page") and self.login_page and self.login_page.winfo_viewable():
            return True
        if getattr(self, "_current_page_id", None) == "abertura_caixa":
            return True
        return False

    def _dispatch_action(self, action_id: str):
        """Executa a ação correspondente ao ID do atalho configurado."""
        if self._are_shortcuts_disabled():
            return

        if action_id in ("clientes", "credito_clientes"):
            self.open_clientes_popup()
            return "break"
        if action_id == "janela_cli_novo":
            self.open_cliente_cadastro(None)
            return "break"
        if action_id == "vendedor":
            self.open_vendedores_popup()
            return "break"
        if action_id == "home":
            self.navigate("home")
            return "break"
        if action_id == "suporte":
            self.navigate("suporte")
            return "break"
        if action_id == "fechar_caixa":
            self.navigate("fechar_caixa")
            return "break"
        if action_id == "voltar":
            return self._on_global_shift_escape()
        if action_id == "sair":
            return self._on_global_escape()

        # Mapeamento completo para todas as páginas e ações que abrem módulos
        pages_map = {
            "balcao": "balcao",
            "final_balcao": "balcao",
            "atendimentos": "balcao",
            "final_atendimentos": "balcao",
            "comandas": "balcao",
            "mesas": "balcao",
            "painel_senha": "balcao",
            "kds": "balcao",
            "auto_atendimento": "balcao",
            "consignado": "balcao",
            "delivery": "delivery",
            "final_delivery": "delivery",
            "ultimas_vendas": "ultimas_vendas",
            "pedidos_delivery": "pedidos_delivery",
            "consumos_pendentes": "pedidos_delivery",
            "sangria_reforco": "gaveta",
            "abrir_gaveta": "gaveta",
            "gaveta": "gaveta",
            "config": "config",
            "menu_fiscal": "config",
            "atalhos": "atalhos",
            "area_admin": "area_admin",
            "sincronizar": "sincronizar",
            "imprimir": "relatorio",
            "relatorio": "relatorio",
            "final_relatorio": "relatorio",
            "vendas": "vendas",
            "devolucao": "vendas",
            "crediario": "vendas",
            "produtos": "produtos",
        }
        if action_id in pages_map:
            self.navigate(pages_map[action_id])
            return "break"

    def _is_text_entry_active(self) -> bool:
        """
        Retorna True SOMENTE se houver um campo de texto (Entry, Text, CTkEntry, etc.)
        que esteja realmente visível na tela e em edição ativa pelo usuário.
        Campos ocultos ou com placeholder não bloqueiam os atalhos do sistema.
        """
        try:
            focused = self.focus_get()
            if not focused or not hasattr(focused, "winfo_exists") or not focused.winfo_exists():
                return False

            # O widget só pode ser considerado focado se for REALMENTE visível na tela
            if not focused.winfo_viewable() or not focused.winfo_ismapped():
                return False

            cls_name = getattr(focused, "__class__", None)
            cls_name = cls_name.__name__ if cls_name else ""
            if not any(t in cls_name for t in ("Entry", "Text", "CTkEntry", "CTkTextbox")):
                return False

            # Se estiver na página de atalhos e o campo de busca estiver com placeholder "Buscar",
            # o usuário NÃO está digitando busca, logo não bloqueia atalhos
            if self._current_page is self._pages.get("atalhos"):
                if getattr(self._current_page, "_is_placeholder", False):
                    return False
                if hasattr(self._current_page, "_entry") and not self._current_page._entry.get().strip():
                    return False

            return True
        except Exception:
            return False

    def _on_global_f2(self, event=None):
        if self._are_shortcuts_disabled():
            return
        if self._current_page is self._pages.get("cliente_cadastro"):
            self._current_page._handle_salvar()
            return "break"
        if self._current_page is self._pages.get("atalhos"):
            self._current_page._restaurar_padrao()
            return "break"

    def _on_global_f3(self, event=None):
        if self._are_shortcuts_disabled():
            return
        if self._current_page is self._pages.get("cliente_cadastro"):
            self._current_page._handle_salvar_e_selecionar()
            return "break"

    def _on_global_shift_escape(self, event=None):
        if self._are_shortcuts_disabled():
            return
        final_venda_page = self._pages.get("final_venda")
        if self._current_page is not None and self._current_page is final_venda_page:
            final_venda_page._on_home()
            return "break"

        caixa_page = self._pages.get("balcao") or self._pages.get("caixa")
        if self._current_page is not None and self._current_page is caixa_page:
            self._current_page._on_voltar()
            return "break"
        if self._current_page is self._pages.get("cliente_cadastro"):
            self._current_page._handle_voltar()
            return "break"
        if self._current_page is self._pages.get("atalhos"):
            self._current_page._on_back()
            return "break"
        if self._current_page is self._pages.get("gaveta"):
            if hasattr(self._current_page, "_on_voltar"):
                self._current_page._on_voltar()
            return "break"
        if self._current_page is self._pages.get("fechar_caixa"):
            if hasattr(self._current_page, "_on_voltar"):
                self._current_page._on_voltar()
            return "break"
        if self._current_page is self._pages.get("config"):
            if hasattr(self._current_page, "_on_voltar"):
                self._current_page._on_voltar()
            return "break"
        if self._current_page is self._pages.get("area_admin"):
            if hasattr(self._current_page, "_on_voltar"):
                self._current_page._on_voltar()
            return "break"
        self._shortcut_back()
        return "break"

    def _on_global_escape(self, event=None):
        if self.grab_current() is not None:
            return
        # Se o foco estiver em qualquer Toplevel (popup sem grab), não interfere
        try:
            focused = self.focus_get()
            if focused and focused.winfo_toplevel() is not self:
                return
        except Exception:
            pass
        if self._are_shortcuts_disabled():
            return
        final_venda_page = self._pages.get("final_venda")
        if self._current_page is not None and self._current_page is final_venda_page:
            final_venda_page._on_balcao()
            return "break"

        caixa_page = self._pages.get("balcao") or self._pages.get("caixa")
        if self._current_page is not None and self._current_page is caixa_page:
            if getattr(self._current_page, "_in_pagamento_view", False):
                if getattr(self._current_page, "_pagto_cents", 0) > 0:
                    self._current_page._pagto_clear()
                else:
                    self._current_page._close_pagamento_view()
                return "break"
            if hasattr(self._current_page, "_on_search_escape") and not getattr(self._current_page, "_is_search_placeholder", True):
                self._current_page._on_search_escape()
                return "break"
            return "break"
        if self._current_page is self._pages.get("cliente_cadastro"):
            if hasattr(self._current_page, "close_active_popups") and self._current_page.close_active_popups():
                return "break"
            self._current_page._handle_voltar()
            return "break"
        if self._current_page is self._pages.get("atalhos"):
            if hasattr(self._current_page, "close_active_dialog") and self._current_page.close_active_dialog():
                return "break"
            self._current_page._on_back()
            return "break"
        if self._current_page is self._pages.get("gaveta"):
            if hasattr(self._current_page, "_on_voltar"):
                self._current_page._on_voltar()
            return "break"
        if self._current_page is self._pages.get("fechar_caixa"):
            if hasattr(self._current_page, "_on_voltar"):
                self._current_page._on_voltar()
            return "break"
        if self._current_page is self._pages.get("config"):
            if hasattr(self._current_page, "_on_voltar"):
                self._current_page._on_voltar()
            return "break"
        if self._current_page is self._pages.get("area_admin"):
            if hasattr(self._current_page, "close_active_popups") and self._current_page.close_active_popups():
                return "break"
            if hasattr(self._current_page, "_on_voltar"):
                self._current_page._on_voltar()
            return "break"
        if self._current_page is self._pages.get("ultimas_vendas"):
            if hasattr(self._current_page, "close_active_dialog") and self._current_page.close_active_dialog():
                return "break"
            if hasattr(self._current_page, "_on_escape"):
                return self._current_page._on_escape()
            self.navigate("home")
            return "break"

    def _on_global_keypress(self, event):
        if self._are_shortcuts_disabled():
            return

        # Se o foco estiver dentro de qualquer Toplevel (popup/diálogo), não intercepta
        try:
            focused = self.focus_get()
            if focused and focused.winfo_toplevel() is not self:
                return
        except Exception:
            pass

        # Se algum popup modal estiver aberto, deixa o próprio popup gerenciar o teclado
        if self.grab_current() is not None:
            return
        if hasattr(self, "_clientes_popup") and self._clientes_popup is not None:
            return
        if hasattr(self, "_vendedores_popup") and self._vendedores_popup is not None:
            return

        keysym = getattr(event, "keysym", "") or ""
        state = getattr(event, "state", 0) or 0
        has_ctrl = bool(state & 0x0004)
        # No Windows, bit 0x0008 NÃO é Alt — apenas 0x20000 (WM_KEYDOWN com Alt)
        has_alt = bool(state & 0x20000)
        is_fn_key = keysym.startswith("F") and len(keysym) > 1 and keysym[1:].isdigit()
        is_special_action_key = keysym in ("Escape", "Return")


        # Se o usuário estiver realmente digitando em um campo de texto ativo, preserva a digitação
        if self._is_text_entry_active() and not (has_ctrl or has_alt or is_fn_key or is_special_action_key):
            return

        combo = normalize_event(event)
        if not combo:
            return


        # 1. Telas específicas têm prioridade contextual
        if self._current_page is self._pages.get("cliente_cadastro"):
            if combo == normalize_key_combo(get_shortcut_keys("salvar_cliente")):
                return self._on_global_f2()
            if combo == normalize_key_combo(get_shortcut_keys("salvar_sel_cliente")):
                return self._on_global_f3()
            if combo == normalize_key_combo(get_shortcut_keys("voltar")):
                return self._on_global_shift_escape()
            if combo == normalize_key_combo(get_shortcut_keys("sair")):
                return self._on_global_escape()

        if self._current_page is self._pages.get("atalhos"):
            if combo == normalize_key_combo(get_shortcut_keys("confirmar_acao")) or combo == "F2":
                self._current_page._restaurar_padrao()
                return "break"
            if combo == normalize_key_combo(get_shortcut_keys("voltar")):
                self._current_page._on_back()
                return "break"
            if combo == normalize_key_combo(get_shortcut_keys("sair")):
                if hasattr(self._current_page, "close_active_dialog") and self._current_page.close_active_dialog():
                    return "break"
                self._current_page._on_back()
                return "break"

        final_venda_page = self._pages.get("final_venda")
        if self._current_page is not None and self._current_page is final_venda_page:
            res = final_venda_page.handle_key(combo, keysym)
            if res == "break":
                return "break"

        caixa_page = self._pages.get("balcao") or self._pages.get("caixa")
        if self._current_page is not None and self._current_page is caixa_page:
            if getattr(self._current_page, "_in_pagamento_view", False):
                # Na tela de pagamento, todas as teclas contextuais (F2, F6, Enter, C, dígitos, etc.) são prioridade
                res = self._current_page._on_pagto_key(event)
                if res == "break":
                    return "break"
                if not (has_ctrl or has_alt or is_fn_key):
                    return "break"

            if combo == "F2":
                self._current_page._on_pagamento()
                return "break"
            if combo == "F6":
                self._current_page._on_cpf_nota()
                return "break"
            if combo == "F10":
                self._current_page._focus_cart()
                return "break"
            if combo in ("Ctrl+Delete", "Ctrl+Del"):
                self._current_page._clear_cart_confirm()
                return "break"
            if combo in ("Ctrl+P", "Control+P"):
                self._current_page._focus_cart()
                return "break"
            if combo in ("Shift+Escape", "Shift+Esc") or combo == normalize_key_combo(get_shortcut_keys("voltar")):
                self._current_page._on_voltar()
                return "break"
            if combo in ("Ctrl+F12", "Control+F12"):
                self._show_login()
                return "break"
            if has_ctrl and keysym.upper() == "Q":
                self._current_page._on_config_balcao()
                return "break"
            if combo == "Escape":
                if hasattr(self._current_page, "_on_search_escape") and not getattr(self._current_page, "_is_search_placeholder", True):
                    return self._current_page._on_search_escape()
                self._current_page._on_voltar()
                return "break"

            # Redireciona qualquer caractere alfanumérico digitado ou BackSpace para o campo de busca (lupa)
            if not (has_ctrl or has_alt or is_fn_key):
                if hasattr(self._current_page, "redirect_key_to_search"):
                    res = self._current_page.redirect_key_to_search(event)
                    if res == "break":
                        return "break"

        # 2. Ações gerais e de tela inicial dinâmicas (todas as ações registradas)
        all_action_ids = [
            "clientes", "credito_clientes", "janela_cli_novo", "vendedor", "home",
            "suporte", "fechar_caixa", "voltar", "sair", "balcao", "final_balcao",
            "delivery", "final_delivery", "ultimas_vendas", "pedidos_delivery",
            "consumos_pendentes", "atendimentos", "final_atendimentos", "comandas",
            "mesas", "painel_senha", "kds", "auto_atendimento", "consignado",
            "devolucao", "crediario", "sangria_reforco", "abrir_gaveta", "gaveta",
            "config", "menu_fiscal", "atalhos", "area_admin", "sincronizar",
            "imprimir", "relatorio", "final_relatorio", "vendas", "produtos"
        ]
        for aid in all_action_ids:
            target_combo = normalize_key_combo(get_shortcut_keys(aid))
            if target_combo and combo == target_combo:
                return self._dispatch_action(aid)

    def _shortcut_back(self):
        """Shift + Esc: volta para a tela Home de qualquer página."""
        if self._are_shortcuts_disabled():
            return
        self.navigate("home")

    def _shortcut_navigate(self, page_id: str):
        if self._are_shortcuts_disabled():
            return
        self.navigate(page_id)


    def _setup_taskbar(self):
        """Permite que a janela sem borda nativa apareça normalmente na barra de tarefas.
        Usa WS_THICKFRAME (necessário para SC_SIZE) + subclasse WM_NCCALCSIZE para zerar NC area."""
        if sys.platform == "win32":
            GWL_EXSTYLE      = -20
            GWL_STYLE        = -16
            GWLP_WNDPROC     = -4
            WS_EX_APPWINDOW  = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            WS_THICKFRAME    = 0x00040000
            WM_NCCALCSIZE    = 0x0083

            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            if hwnd == 0:
                hwnd = self.winfo_id()
            self.hwnd = hwnd

            _u32 = ctypes.windll.user32

            # Ex-style: adiciona APPWINDOW (aparece na barra de tarefas), remove TOOLWINDOW
            ex_style = _u32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ex_style = (ex_style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            _u32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)

            # Adiciona WS_THICKFRAME (necessário para SC_SIZE funcionar)
            # NÃO adiciona WS_CAPTION/WS_SYSMENU para evitar que bordas nativas apareçam
            style = _u32.GetWindowLongW(hwnd, GWL_STYLE)
            _u32.SetWindowLongW(hwnd, GWL_STYLE, style | WS_THICKFRAME)

            # Subclasse o WndProc para interceptar WM_NCCALCSIZE.
            # Retornar 0 com wParam=1 zera a NC area → client area == window area (sem bordas brancas).
            # Técnica usada por Discord, VS Code, apps Electron.
            try:
                # LRESULT é c_ssize_t (64-bit em x64, 32-bit em x86)
                LRESULT = ctypes.c_ssize_t

                WNDPROCTYPE = ctypes.WINFUNCTYPE(
                    LRESULT,
                    wintypes.HWND,
                    wintypes.UINT,
                    wintypes.WPARAM,
                    wintypes.LPARAM,
                )

                # Define argtypes explícitos para CallWindowProcW (evita access violation em 64-bit)
                _u32.CallWindowProcW.restype  = LRESULT
                _u32.CallWindowProcW.argtypes = [
                    ctypes.c_void_p,   # lpPrevWndFunc (endereço do WndProc original)
                    wintypes.HWND,
                    wintypes.UINT,
                    wintypes.WPARAM,
                    wintypes.LPARAM,
                ]

                # Obtém ponteiro do WndProc original como void* (compatível 32/64-bit)
                try:
                    _u32.GetWindowLongPtrW.restype = ctypes.c_void_p
                    orig_ptr = _u32.GetWindowLongPtrW(hwnd, GWLP_WNDPROC)
                    _set_wndproc = _u32.SetWindowLongPtrW
                except AttributeError:
                    _u32.GetWindowLongW.restype = ctypes.c_void_p
                    orig_ptr = _u32.GetWindowLongW(hwnd, GWLP_WNDPROC)
                    _set_wndproc = _u32.SetWindowLongW

                self._orig_wndproc_ptr = orig_ptr  # mantém referência (evita GC)

                def _custom_wndproc(h, msg, wp, lp):
                    # WM_NCCALCSIZE: retorna 0 → NC area = zero → client area == window area
                    if msg == WM_NCCALCSIZE and wp:
                        return 0
                    # WM_NCPAINT: suprime pintura da borda NC (evita borda ao focar/desfocar)
                    if msg == 0x0085:  # WM_NCPAINT
                        return 0
                    # WM_NCACTIVATE: passa lParam=-1 para suprimir redesenho NC ao mudar foco
                    # (acontece quando popups abrem/fecham ou janela perde/ganha foco)
                    if msg == 0x0086:  # WM_NCACTIVATE
                        return _u32.CallWindowProcW(self._orig_wndproc_ptr, h, msg, wp,
                                                    ctypes.c_ssize_t(-1).value)
                    return _u32.CallWindowProcW(self._orig_wndproc_ptr, h, msg, wp, lp)

                self._wndproc_cb = WNDPROCTYPE(_custom_wndproc)  # mantém referência (evita GC)
                _set_wndproc(hwnd, GWLP_WNDPROC, self._wndproc_cb)
            except Exception:
                pass  # Continua sem o patch — SC_SIZE ainda funciona, só pode ter borda

            # Bordas arredondadas via DWM (Windows 11+)
            self._apply_dwm_round(rounded=True)

        # Estado do resize — delegado ao Win32 (sem loop Python)
        self._resize_border       = 10
        self._in_native_resize    = False
        self._resize_hit_code     = 0
        self._resize_start        = {}
        self._last_border_cursor  = None
        self._cursor_target       = None
        self._prev_widget_cursor  = ""
        self._resize_job          = None

        self.bind_all("<Motion>",          self._on_border_motion,  add="+")
        self.bind_all("<ButtonPress-1>",   self._on_border_press,   add="+")
        self.bind_all("<B1-Motion>",       self._on_border_drag,    add="+")
        self.bind_all("<ButtonRelease-1>", self._on_border_release, add="+")
        # Bindtag exclusiva para que <Configure> da raiz não dispare centenas de vezes por widgets filhos
        if "PDVRootOnly" not in self.bindtags():
            self.bindtags(("PDVRootOnly",) + self.bindtags())
        self.unbind("<Configure>")
        self.bind_class("PDVRootOnly", "<Configure>", self._update_dimensions_event)
        self.bind_class("PDVRootOnly", "<Configure>", self._on_root_configure, add="+")
        self._conf_job = None
        self._conf_w   = 0
        self._conf_h   = 0

    def _on_root_configure(self, event):
        """Aciona re-layout da página ativa sincronizado diretamente com o resize da janela."""
        if event.widget is not self or getattr(self, "_in_conf_flush", False):
            return
        if getattr(self, "_in_drag_update", False):
            return
        w = event.width
        h = event.height
        if w < 400 or h < 300:
            return
        bw = w - 64
        bh = h - 46
        if bw < 200 or bh < 200:
            return
        self._conf_w = bw
        self._conf_h = bh
        self._in_conf_flush = True
        try:
            self._force_current_page_layout(bw, bh, fast_only=False)
        finally:
            self._in_conf_flush = False

    def _flush_conf_layout(self):
        """Mantido por compatibilidade; re-layout já ocorre diretamente em _on_root_configure."""
        self._conf_timer_scheduled = False
        bw = getattr(self, "_conf_w", 0)
        bh = getattr(self, "_conf_h", 0)
        if bw > 200 and bh > 200:
            self._force_current_page_layout(bw, bh, fast_only=getattr(self, "_in_native_resize", False))

    def _apply_dwm_round(self, rounded: bool):
        """Aplica ou remove bordas arredondadas via DWM (Windows 11+)."""
        try:
            DWMWA_WINDOW_CORNER_PREFERENCE = 33
            DWMWCP_DONOTROUND = 1
            DWMWCP_ROUND      = 2
            pref = DWMWCP_ROUND if rounded else DWMWCP_DONOTROUND
            val  = ctypes.c_int(pref)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                self.hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(val), ctypes.sizeof(val)
            )
        except Exception:
            pass

    def _set_app_icon(self):
        """Define o ícone da janela."""
        icon_path = os.path.join(self.base_dir, "icon.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

    def _center_window(self):
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = min(APP_WIDTH, sw - 40)
        h = min(APP_HEIGHT, sh - 40)
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")
        self._normal_geom = f"{w}x{h}+{x}+{y}"
        self._is_maximized = False

    def _build_header(self):
        """Cabeçalho único no modelo ConnectPlug com a cor oficial (#0B1B33), fonte Montserrat e ícones profissionais."""
        header_bg = COLORS.get("total_bg", "#0B1B33")
        header_hover = "#162B4E"

        self.top_bar = ctk.CTkFrame(self, height=46, fg_color=header_bg, corner_radius=0)
        self.top_bar.place(x=0, y=0, relwidth=1.0)
        self.top_bar.pack_propagate(False)

        # Lado Esquerdo: Letra 'P' (sem fundo) + Data/Hora + Versão
        left_box = ctk.CTkFrame(self.top_bar, fg_color="transparent")
        left_box.pack(side="left", padx=16, fill="y")

        # Letra 'P' direta sem nenhum fundo
        self.lbl_p = ctk.CTkLabel(
            left_box,
            text="P",
            font=("Montserrat", 22, "bold"),
            text_color="#FFFFFF",
            fg_color="transparent",
        )
        self.lbl_p.pack(side="left", padx=(0, 14))

        self.lbl_datetime = ctk.CTkLabel(
            left_box,
            text="",
            font=("Montserrat", 11),
            text_color="#E2E8F0",
            justify="left",
        )
        self.lbl_datetime.pack(side="left", padx=(0, 16))

        # Centro: Nome Pães Carioca em Montserrat (tk.Label nativo para fluidez imediata sem corte)
        top_bg = COLORS.get("top_bar", "#001737")
        self.lbl_title = tk.Label(
            self.top_bar,
            text="Pães Carioca",
            font=("Montserrat", 16, "bold"),
            fg="#FFFFFF",
            bg=top_bg,
            bd=0,
        )
        self.lbl_title.place(relx=0.5, rely=0.5, anchor="center")

        # Lado Direito: Botões de Controle da Janela com ícones vetoriais profissionais
        right_box = ctk.CTkFrame(self.top_bar, fg_color="transparent")
        right_box.pack(side="right", padx=0, fill="y")

        assets_dir = os.path.join(self.base_dir, "assets")
        self._ico_min = ctk.CTkImage(
            light_image=Image.open(os.path.join(assets_dir, "win_min.png")),
            dark_image=Image.open(os.path.join(assets_dir, "win_min.png")),
            size=(16, 16),
        )
        self._ico_max = ctk.CTkImage(
            light_image=Image.open(os.path.join(assets_dir, "win_max.png")),
            dark_image=Image.open(os.path.join(assets_dir, "win_max.png")),
            size=(16, 16),
        )
        self._ico_rest = ctk.CTkImage(
            light_image=Image.open(os.path.join(assets_dir, "win_restore.png")),
            dark_image=Image.open(os.path.join(assets_dir, "win_restore.png")),
            size=(16, 16),
        )
        self._ico_close = ctk.CTkImage(
            light_image=Image.open(os.path.join(assets_dir, "win_close.png")),
            dark_image=Image.open(os.path.join(assets_dir, "win_close.png")),
            size=(16, 16),
        )

        btn_min = ctk.CTkButton(
            right_box,
            text="",
            image=self._ico_min,
            width=50,
            height=46,
            corner_radius=0,
            fg_color="transparent",
            hover_color=header_hover,
            cursor="hand2",
            command=self._minimize_window,
        )
        btn_min.pack(side="left")

        self.btn_max = ctk.CTkButton(
            right_box,
            text="",
            image=self._ico_max,
            width=50,
            height=46,
            corner_radius=0,
            fg_color="transparent",
            hover_color=header_hover,
            cursor="hand2",
            command=self._toggle_maximize,
        )
        self.btn_max.pack(side="left")

        btn_close = ctk.CTkButton(
            right_box,
            text="",
            image=self._ico_close,
            width=54,
            height=46,
            corner_radius=0,
            fg_color="transparent",
            hover_color="#E81123",
            cursor="hand2",
            command=self.destroy,
        )
        btn_close.pack(side="left")

        # Suporte para arrastar a janela clicando no cabeçalho
        self._drag_data = {"x": 0, "y": 0}
        self.top_bar.bind("<ButtonPress-1>", self._start_drag)
        self.top_bar.bind("<B1-Motion>", self._do_drag)
        self.lbl_title.bind("<ButtonPress-1>", self._start_drag)
        self.lbl_title.bind("<B1-Motion>", self._do_drag)
        self.top_bar.bind("<Double-Button-1>", self._toggle_maximize)

    def _start_resize(self, hit, root_x, root_y):
        self._in_native_resize = True
        self._resize_hit_code  = hit
        self._resize_start = {
            "mx": root_x,
            "my": root_y,
            "wx": self.winfo_x(),
            "wy": self.winfo_y(),
            "ww": self.winfo_width(),
            "wh": self.winfo_height(),
        }

    def _start_drag(self, event):
        try:
            self.lift()
        except Exception:
            pass
        if self._is_maximized:
            self._drag_data["x"] = -1
            self._drag_data["y"] = -1
            return
        # Se o clique estiver na zona de borda de resize, NÃO inicia drag
        rx = event.x_root - self.winfo_rootx()
        ry = event.y_root - self.winfo_rooty()
        hit = self._get_resize_hit(rx, ry)
        if hit != 0:
            self._start_resize(hit, event.x_root, event.y_root)
            self._drag_data["x"] = -1  # sentinel: drag desativado
            self._drag_data["y"] = -1
            return
        self._drag_data["x"] = event.x
        self._drag_data["y"] = event.y

    def _do_drag(self, event):
        # Não move janela se resize estiver ativo ou drag não foi iniciado
        if self._is_maximized:
            return
        if getattr(self, "_in_native_resize", False):
            return
        if self._drag_data.get("x", 0) < 0:  # sentinel: clique foi na borda
            return
        x = self.winfo_x() + (event.x - self._drag_data["x"])
        y = self.winfo_y() + (event.y - self._drag_data["y"])
        self.geometry(f"+{x}+{y}")
        self._normal_geom = self.geometry()

    def _get_autohide_taskbar_info(self):
        """Retorna (is_autohide: bool, edge: int) onde edge: 0=Left, 1=Top, 2=Right, 3=Bottom."""
        if sys.platform != "win32":
            return False, 3
        try:
            class APPBARDATA(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("hWnd", wintypes.HWND),
                    ("uCallbackMessage", wintypes.UINT),
                    ("uEdge", wintypes.UINT),
                    ("rc", wintypes.RECT),
                    ("lParam", wintypes.LPARAM),
                ]
            abd = APPBARDATA()
            abd.cbSize = ctypes.sizeof(APPBARDATA)
            state = ctypes.windll.shell32.SHAppBarMessage(4, ctypes.byref(abd))  # ABM_GETSTATE = 4
            is_autohide = bool(state & 1)  # ABS_AUTOHIDE = 1

            edge = 3  # padrão inferior
            tray_hwnd = ctypes.windll.user32.FindWindowW("Shell_TrayWnd", None)
            if tray_hwnd:
                abd_pos = APPBARDATA()
                abd_pos.cbSize = ctypes.sizeof(APPBARDATA)
                abd_pos.hWnd = tray_hwnd
                if ctypes.windll.shell32.SHAppBarMessage(5, ctypes.byref(abd_pos)):  # ABM_GETTASKBARPOS = 5
                    edge = abd_pos.uEdge

            return is_autohide, edge
        except Exception:
            return False, 3

    def _toggle_maximize(self, event=None):
        class RECT(ctypes.Structure):
            _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                        ("right", wintypes.LONG), ("bottom", wintypes.LONG)]
        rect = RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)
        max_w = rect.right - rect.left
        max_h = rect.bottom - rect.top
        max_x = rect.left
        max_y = rect.top

        # Ajuste para barra de tarefas com ocultamento automático (Auto-Hide Taskbar):
        # Se a janela cobrir exatamente a tela inteira (0..height), o Shell do Windows
        # classifica a janela como Fullscreen Exclusive e suspende o sensor de subida da barra.
        # Deixar 2px na borda onde a barra de tarefas se esconde permite que o Shell detecte o hover do mouse.
        is_autohide, edge = self._get_autohide_taskbar_info()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        if is_autohide or (max_w >= sw and max_h >= sh):
            if edge == 3:  # Bottom
                max_h -= 2
            elif edge == 1:  # Top
                max_y += 2
                max_h -= 2
            elif edge == 0:  # Left
                max_x += 2
                max_w -= 2
            elif edge == 2:  # Right
                max_w -= 2

        if not self._is_maximized:
            cur_w = self.winfo_width()
            cur_h = self.winfo_height()
            if cur_w < max_w - 40 or cur_h < max_h - 40:
                self._normal_geom = self.geometry()
            elif not getattr(self, "_normal_geom", None):
                rw = min(APP_WIDTH, max_w - 80)
                rh = min(APP_HEIGHT, max_h - 60)
                rx = max_x + (max_w - rw) // 2
                ry = max_y + (max_h - rh) // 2
                self._normal_geom = f"{rw}x{rh}+{rx}+{ry}"

            self.geometry(f"{max_w}x{max_h}+{max_x}+{max_y}")
            if hasattr(self, "btn_max"):
                self.btn_max.configure(image=self._ico_rest)
            self._is_maximized = True
            if sys.platform == "win32":
                self._apply_dwm_round(rounded=False)
            target_w = max_w - 64
            target_h = max_h - 46
        else:
            geom = getattr(self, "_normal_geom", None)
            need_fallback = False
            if not geom:
                need_fallback = True
            else:
                try:
                    gw, rest = geom.split("x")
                    gh = rest.split("+")[0]
                    if int(gw) >= max_w and int(gh) >= max_h:
                        need_fallback = True
                except Exception:
                    need_fallback = True

            if need_fallback:
                rw = min(APP_WIDTH, max_w - 120)
                rh = min(APP_HEIGHT, max_h - 100)
                rx = max_x + (max_w - rw) // 2
                ry = max_y + (max_h - rh) // 2
                geom = f"{rw}x{rh}+{rx}+{ry}"

            self.geometry(geom)
            self._normal_geom = geom
            if hasattr(self, "btn_max"):
                self.btn_max.configure(image=self._ico_max)
            self._is_maximized = False
            if sys.platform == "win32":
                self._apply_dwm_round(rounded=True)
            try:
                gw, rest = geom.split("x")
                gh = rest.split("+")[0]
                target_w = int(gw) - 64
                target_h = int(gh) - 46
            except Exception:
                target_w = None
                target_h = None

        self.update_idletasks()
        self._force_current_page_layout(target_w, target_h, fast_only=False)
        self.update_idletasks()
        try:
            self.update()
        except Exception:
            pass

    def _force_current_page_layout(self, w: int = None, h: int = None, fast_only: bool = False):
        """Aciona re-layout imediato na página ativa para acompanhar o tamanho da janela sem atrasos."""
        try:
            page = getattr(self, "_current_page", None)
            if page is None:
                return
            if hasattr(page, "force_immediate_responsive_layout"):
                page.force_immediate_responsive_layout(w, h, fast_only=fast_only)
            else:
                page.update_idletasks()
        except Exception:
            pass

    # ── Redimensionamento nativo por arrasto das bordas ─────────────────────────

    def _get_resize_hit(self, x, y):
        """Retorna o hit-test code Win32 se o cursor estiver na zona de borda (10px), senão 0."""
        if self._is_maximized:
            return 0
        b = getattr(self, "_resize_border", 10)
        w = self.winfo_width()
        h = self.winfo_height()
        on_left   = x < b
        on_right  = x > w - b
        on_top    = y < b
        on_bottom = y > h - b
        if on_top    and on_left:  return 13  # HTTOPLEFT
        if on_top    and on_right: return 14  # HTTOPRIGHT
        if on_bottom and on_left:  return 16  # HTBOTTOMLEFT
        if on_bottom and on_right: return 17  # HTBOTTOMRIGHT
        if on_left:                return 10  # HTLEFT
        if on_right:               return 11  # HTRIGHT
        if on_top:                 return 12  # HTTOP
        if on_bottom:              return 15  # HTBOTTOM
        return 0

    _HIT_CURSOR = {
        10: "size_we",     # HTLEFT
        11: "size_we",     # HTRIGHT
        12: "size_ns",     # HTTOP
        15: "size_ns",     # HTBOTTOM
        13: "size_nw_se",  # HTTOPLEFT
        17: "size_nw_se",  # HTBOTTOMRIGHT
        14: "size_ne_sw",  # HTTOPRIGHT
        16: "size_ne_sw",  # HTBOTTOMLEFT
    }

    def _on_border_motion(self, event):
        """Detecta posição do cursor e troca para cursor de resize nas bordas."""
        try:
            if self._is_maximized or self._in_native_resize:
                return
            rx = event.x_root - self.winfo_rootx()
            ry = event.y_root - self.winfo_rooty()
            hit = self._get_resize_hit(rx, ry)
            cur = self._HIT_CURSOR.get(hit, "")

            w = event.widget
            if cur:
                if getattr(self, "_cursor_target", None) != w or self._last_border_cursor != cur:
                    self._reset_cursor_target()
                    self._cursor_target = w
                    try:
                        self._prev_widget_cursor = w.cget("cursor")
                    except Exception:
                        self._prev_widget_cursor = ""
                    try:
                        w.configure(cursor=cur)
                    except Exception:
                        pass
                    self._last_border_cursor = cur
            else:
                if getattr(self, "_cursor_target", None):
                    self._reset_cursor_target()
        except Exception:
            pass

    def _reset_cursor_target(self):
        try:
            t = getattr(self, "_cursor_target", None)
            if t and hasattr(t, "winfo_exists") and t.winfo_exists():
                prev = getattr(self, "_prev_widget_cursor", "")
                t.configure(cursor=prev)
        except Exception:
            pass
        self._cursor_target = None
        self._last_border_cursor = None

    def _on_border_press(self, event):
        """Ao pressionar nas bordas, delega o resize ao Windows via WM_SYSCOMMAND+SC_SIZE
        com heartbeat de 16ms para sincronizar o conteúdo junto à borda sem bloquear o Tk."""
        try:
            if self._is_maximized:
                return
            rx = event.x_root - self.winfo_rootx()
            ry = event.y_root - self.winfo_rooty()
            hit = self._get_resize_hit(rx, ry)
            if hit != 0 and sys.platform == "win32" and hasattr(self, "hwnd"):
                _HIT_TO_SC = {
                    10: 1,   # HTLEFT       → SC_SIZE + WMSZ_LEFT
                    11: 2,   # HTRIGHT      → SC_SIZE + WMSZ_RIGHT
                    12: 3,   # HTTOP        → SC_SIZE + WMSZ_TOP
                    15: 6,   # HTBOTTOM     → SC_SIZE + WMSZ_BOTTOM
                    13: 4,   # HTTOPLEFT    → SC_SIZE + WMSZ_TOPLEFT
                    14: 5,   # HTTOPRIGHT   → SC_SIZE + WMSZ_TOPRIGHT
                    16: 7,   # HTBOTTOMLEFT → SC_SIZE + WMSZ_BOTTOMLEFT
                    17: 8,   # HTBOTTOMRIGHT→ SC_SIZE + WMSZ_BOTTOMRIGHT
                }
                sc_dir = _HIT_TO_SC.get(hit, 0)
                if sc_dir:
                    if not (ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000):
                        return
                    self._in_native_resize = True
                    self._resize_hit_code = 0
                    hb = getattr(self, "_resize_hb_job", None)
                    if hb:
                        try:
                            self.after_cancel(hb)
                        except Exception:
                            pass
                    # Agenda heartbeat de 16ms antes de entrar no loop modal Win32 SC_SIZE
                    self._resize_hb_job = self.after(16, self._resize_heartbeat)
                    ctypes.windll.user32.ReleaseCapture()
                    lparam = ((int(event.y_root) & 0xFFFF) << 16) | (int(event.x_root) & 0xFFFF)
                    ctypes.windll.user32.PostMessageW(
                        self.hwnd,
                        0x0112,            # WM_SYSCOMMAND
                        0xF000 + sc_dir,   # SC_SIZE + direção
                        lparam,
                    )
                    self._reset_cursor_target()
                    return "break"
            elif hit != 0:
                self._start_resize(hit, event.x_root, event.y_root)
                return "break"
        except Exception:
            self._in_native_resize = False

    def _resize_heartbeat(self):
        """Mantém Tcl_ServiceAll ativo a ~60fps dentro do loop modal SC_SIZE do Windows."""
        self._resize_hb_job = None
        if not getattr(self, "_in_native_resize", False):
            return
        if sys.platform == "win32" and not (ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000):
            self._finish_native_resize()
            return
        try:
            w = self.winfo_width()
            h = self.winfo_height()
            if w > 400 and h > 300 and (w, h) != getattr(self, "_last_hb_size", None):
                self._last_hb_size = (w, h)
                self._force_current_page_layout(w - 64, h - 46, fast_only=False)
                self.update_idletasks()
        except Exception:
            pass
        self._resize_hb_job = self.after(16, self._resize_heartbeat)

    def _on_border_drag(self, event):
        """Resize delegado ao Win32: _on_border_drag só é usado no fallback não-Win32."""
        try:
            if not self._in_native_resize:
                return
            hit = self._resize_hit_code
            if hit == 0:
                return "break"
            s   = self._resize_start
            dx  = event.x_root - s["mx"]
            dy  = event.y_root - s["my"]
            min_w = APP_MIN_WIDTH
            min_h = APP_MIN_HEIGHT
            x, y, w, h = s["wx"], s["wy"], s["ww"], s["wh"]
            if hit in (10, 13, 16):
                new_w = max(min_w, w - dx)
                x     = x + (w - new_w)
                w     = new_w
            if hit in (11, 14, 17):
                w = max(min_w, w + dx)
            if hit in (12, 13, 14):
                new_h = max(min_h, h - dy)
                y     = y + (h - new_h)
                h     = new_h
            if hit in (15, 16, 17):
                h = max(min_h, h + dy)
            self._pending_geom = (w, h, x, y)
            self._last_drag_w = w
            self._last_drag_h = h
            now = time.perf_counter()
            last_t = getattr(self, "_last_drag_time", 0.0)
            if now - last_t >= 0.016:
                self._last_drag_time = now
                self.tk.call("wm", "geometry", self._w, f"{w}x{h}+{x}+{y}")
                self._normal_geom = f"{w}x{h}+{x}+{y}"
                self._force_current_page_layout(w - 64, h - 46, fast_only=False)
                if not getattr(self, "_in_drag_update", False):
                    self._in_drag_update = True
                    try:
                        self.update()
                    finally:
                        self._in_drag_update = False
            else:
                if not getattr(self, "_drag_timer_scheduled", False):
                    self._drag_timer_scheduled = True
                    self.after(16, self._flush_drag_geom)
            return "break"
        except Exception:
            pass

    def _flush_drag_geom(self):
        self._drag_timer_scheduled = False
        geom = getattr(self, "_pending_geom", None)
        if geom and getattr(self, "_in_native_resize", False):
            w, h, x, y = geom
            self._last_drag_time = time.perf_counter()
            self.tk.call("wm", "geometry", self._w, f"{w}x{h}+{x}+{y}")
            self._normal_geom = f"{w}x{h}+{x}+{y}"
            self._force_current_page_layout(w - 64, h - 46, fast_only=False)
            if not getattr(self, "_in_drag_update", False):
                self._in_drag_update = True
                try:
                    self.update()
                finally:
                    self._in_drag_update = False

    def _on_border_release(self, event):
        """Finaliza o resize manual e restaura o cursor."""
        try:
            if self._in_native_resize:
                self._in_native_resize   = False
                self._resize_hit_code    = 0
                self._resize_start       = {}
                self._drag_timer_scheduled = False
                self._reset_cursor_target()
                geom = getattr(self, "_pending_geom", None)
                self._pending_geom = None
                if geom:
                    w, h, x, y = geom
                    self.tk.call("wm", "geometry", self._w, f"{w}x{h}+{x}+{y}")
                    self._normal_geom = f"{w}x{h}+{x}+{y}"
                    fw = w
                    fh = h
                else:
                    fw = getattr(self, "_last_drag_w", None) or self.winfo_width()
                    fh = getattr(self, "_last_drag_h", None) or self.winfo_height()
                self._last_drag_w = None
                self._last_drag_h = None
                target_w = fw - 64
                target_h = fh - 46
                self._force_current_page_layout(target_w, target_h, fast_only=False)
                self.update()
        except Exception:
            pass

    def _finish_native_resize(self):
        """Chamado ao encerrar o resize nativo: restaura CTk e aplica layout final uma vez."""
        self._in_native_resize = False   # libera o patch CTk → redesenha normalmente
        for attr in ("_resize_reset_job", "_resize_hb_job"):
            job = getattr(self, attr, None)
            if job:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
                setattr(self, attr, None)
        self.update_idletasks()
        w = self.winfo_width()
        h = self.winfo_height()
        if w > 400 and h > 300:
            self._normal_geom = self.geometry()
            self._force_current_page_layout(w - 64, h - 46, fast_only=False)

    # ────────────────────────────────────────────────────────────────────────────

    def _minimize_window(self):
        if sys.platform == "win32":
            SW_MINIMIZE = 6
            ctypes.windll.user32.ShowWindow(self.hwnd, SW_MINIMIZE)
        else:
            self.iconify()

    def _start_clock(self):
        now = datetime.datetime.now()
        self.lbl_datetime.configure(text=now.strftime("%d/%m/%Y\n%H:%M"))
        self.after(1000, self._start_clock)

    def _build_internal_layout(self):
        """Monta a estrutura de navegação interna dentro de body_container."""
        # Usa place com relwidth/relheight para resize imediato sem cascata de eventos

        # Spacer invisível para reservar os 64px da barra lateral recolhida
        self.sidebar_spacer = tk.Frame(self.body_container, bg="#FFFFFF", width=64)
        self.sidebar_spacer.place(x=0, y=0, width=64, relheight=1.0)

        # Área de conteúdo principal — ocupa tudo exceto os 64px do spacer
        self.content_area = tk.Frame(self.body_container, bg=COLORS["bg_screen"])
        self.content_area.place(x=64, y=0, relwidth=1.0, width=-64, relheight=1.0)

        # Sidebar retrátil animada (overlay que desliza suavemente sobre a lateral)
        self.sidebar = Sidebar(self.body_container, navigate_callback=self.navigate, logout_callback=self._show_login, on_width_change=self._on_sidebar_width_change)
        self.sidebar.place(x=0, y=0, relheight=1.0)
        self.sidebar.lift()

        # Mapa de páginas
        self._pages: dict[str, ctk.CTkFrame] = {}
        self._current_page = None
        self.login_page = None
        self._clientes_popup = None
        self._vendedores_popup = None
        self.active_vendedor = get_active_vendedor()

    def _on_sidebar_width_change(self, current_w: int, target_w: int):
        """Anima o texto 'Pães Carioca' no cabeçalho conforme a sidebar expande/recolhe."""
        FULL_TEXT = "Pães Carioca"
        COLLAPSED = 64
        EXPANDED = getattr(self.sidebar, "EXPANDED_W", 285)
        THRESHOLD = 90  # px a partir de quando começa a revelar o texto
        if not hasattr(self, "lbl_p"):
            return
        if current_w <= THRESHOLD:
            self.lbl_p.configure(text="P")
        else:
            frac = (current_w - THRESHOLD) / (EXPANDED - THRESHOLD)
            frac = min(1.0, max(0.0, frac))
            n_chars = max(1, int(round(frac * len(FULL_TEXT))))
            self.lbl_p.configure(text=FULL_TEXT[:n_chars])

    def _show_login(self):
        """Exibe a tela de login no corpo principal."""
        self._close_active_overlays()
        self.sidebar.place_forget()
        self.sidebar_spacer.place_forget()
        self.content_area.place_forget()

        if self.login_page is None:
            self.login_page = LoginPage(self.body_container, on_login_success=self._on_login_success)

        self.login_page.place(x=0, y=0, relwidth=1, relheight=1)
        self.login_page.lift()

    def _on_login_success(self, usuario: str = "Admin"):
        """Chamado quando o login (ou modo demonstração) é efetuado com sucesso."""
        if self.login_page:
            self.login_page.place_forget()

        # Oculta a barra lateral e o espaçador durante a abertura de caixa
        if hasattr(self, "sidebar") and self.sidebar:
            self.sidebar.place_forget()
        if hasattr(self, "sidebar_spacer") and self.sidebar_spacer:
            self.sidebar_spacer.place_forget()

        try:
            self.focus_set()
        except Exception:
            pass

        # Exibe tela de abertura de caixa sem menu lateral antes do Home
        self.show_abertura_caixa(usuario)

    def show_abertura_caixa(self, usuario: str = "Admin"):
        """Exibe a página de Abertura de Caixa sem menu lateral antes de navegar para Home."""
        # Garante que menu lateral e espaçador fiquem ocultos
        if hasattr(self, "sidebar") and self.sidebar:
            self.sidebar.place_forget()
        if hasattr(self, "sidebar_spacer") and self.sidebar_spacer:
            self.sidebar_spacer.place_forget()

        # Área de conteúdo ocupa 100% da largura (sem os 64px da sidebar)
        self.content_area.place(x=0, y=0, relwidth=1.0, relheight=1.0)

        # Destrói instância anterior se existir
        if "abertura_caixa" in self._pages:
            try:
                self._pages["abertura_caixa"].destroy()
            except Exception:
                pass
            del self._pages["abertura_caixa"]

        page = AberturaPage(
            self.content_area,
            navigate_callback=self.navigate,
            app=self,
            usuario=usuario,
        )
        # Esconde página atual se houver
        self._close_active_overlays()
        if self._current_page:
            try:
                self._current_page.place_forget()
            except Exception:
                pass

        page.place(x=0, y=0, relwidth=1.0, relheight=1.0, in_=self.content_area)
        self._pages["abertura_caixa"] = page
        self._current_page = page
        self._current_page_id = "abertura_caixa"
        page.lift()

    def _get_page(self, page_id: str) -> ctk.CTkFrame:
        """Retorna ou cria a página solicitada (lazy loading)."""
        if page_id in ("sangria", "reforco", "historico_gaveta"):
            target_id = "gaveta"
        elif page_id in ("admin_produtos", "admin_categorias", "admin_cupons", "admin_clientes", "admin_resumo_clientes"):
            target_id = "area_admin"
        else:
            target_id = page_id
        if target_id not in self._pages:
            page = self._create_page(target_id)
            page.place(x=0, y=0, relwidth=1.0, relheight=1.0, in_=self.content_area)
            self._pages[target_id] = page
        return self._pages[target_id]

    def _create_page(self, page_id: str) -> ctk.CTkFrame:
        """Instancia a página correta pelo ID."""
        titles = {
            "balcao":           "Balcão (Frente de Caixa)",
            "delivery":         "Delivery & Entregas",
            "ultimas_vendas":   "Últimas Vendas Realizadas",
            "pedidos_delivery": "Gestão de Pedidos Delivery",
            "gaveta":           "Controle de Gaveta",
            "sangria":          "Gaveta · Sangria de Caixa",
            "reforco":          "Gaveta · Reforço de Caixa",
            "historico_gaveta": "Gaveta · Histórico de Movimentações",
            "config":           "Configurações do Sistema",
            "sincronizar":      "Sincronização de Dados",
            "suporte":          "Central de Suporte Técnico",
            "atalhos":          "Guia de Atalhos Rápidos",
            "area_admin":       "Área Administrativa",
            "produtos":         "Produtos & Estoque",
            "vendas":           "Histórico de Vendas",
            "clientes":         "Gestão de Clientes",
            "relatorio":        "Relatórios Financeiros",
        }
        if page_id == "home":
            page = HomePage(self.content_area, navigate_callback=self.navigate)
            if hasattr(self, "active_vendedor") and self.active_vendedor and hasattr(page, "set_vendedor"):
                page.set_vendedor(self.active_vendedor["nome"])
            if hasattr(self, "active_cliente") and self.active_cliente and hasattr(page, "set_cliente"):
                page.set_cliente(self.active_cliente["nome"])
            return page
        if page_id in ("caixa", "balcao"):
            page = CaixaPage(self.content_area, navigate_callback=self.navigate, app=self)
            if hasattr(self, "active_vendedor") and self.active_vendedor and hasattr(page, "set_vendedor"):
                page.set_vendedor(self.active_vendedor["nome"])
            if hasattr(self, "active_cliente") and self.active_cliente and hasattr(page, "set_cliente"):
                page.set_cliente(self.active_cliente["nome"])
            return page
        if page_id in ("gaveta", "sangria", "reforco", "historico_gaveta"):
            page = GavetaPage(self.content_area, navigate_callback=self.navigate, app=self)
            if hasattr(self, "active_vendedor") and self.active_vendedor and hasattr(page, "set_vendedor"):
                page.set_vendedor(self.active_vendedor["nome"])
            return page
        if page_id == "atalhos":
            return AtalhosPage(self.content_area, navigate_callback=self.navigate)
        if page_id == "ultimas_vendas":
            return UltimasVendasPage(self.content_area, navigate_callback=self.navigate, app=self)
        if page_id in ("final_venda", "venda_finalizada", "final_balcao"):
            return FinalVendaPage(self.content_area, navigate_callback=self.navigate, app=self)
        if page_id == "fechar_caixa":
            return FecharCaixaPage(self.content_area, navigate_callback=self.navigate, app=self)
        if page_id == "fechamento_resumo":
            page = FechamentoResumoPage(self.content_area, navigate_callback=self.navigate, app=self)
            return page
        if page_id == "cliente_cadastro":
            return ClienteCadastroPage(
                self.content_area,
                navigate_callback=self.navigate,
                on_cliente_saved=self._on_cliente_saved,
            )
        if page_id == "config":
            return ConfiguracoesPage(self.content_area, navigate_callback=self.navigate, app=self)
        if page_id == "area_admin":
            return AreaAdminPage(self.content_area, navigate_callback=self.navigate, app=self)
        return PlaceholderPage(self.content_area, title=titles.get(page_id, page_id.capitalize()))

    def show_fechamento_resumo(self, dados: dict):
        """Navega para a página de resumo do fechamento de caixa passando os dados."""
        # Destrói instância anterior para garantir dados frescos
        if "fechamento_resumo" in self._pages:
            try:
                self._pages["fechamento_resumo"].destroy()
            except Exception:
                pass
            del self._pages["fechamento_resumo"]

        # Cria página nova com os dados do fechamento
        page = FechamentoResumoPage(
            self.content_area,
            navigate_callback=self.navigate,
            app=self,
            dados=dados,
        )
        # Esconde página atual e exibe resumo
        self._close_active_overlays()
        if self._current_page:
            try:
                self._current_page.place_forget()
            except Exception:
                pass

        page.place(x=0, y=0, relwidth=1.0, relheight=1.0, in_=self.content_area)
        self._pages["fechamento_resumo"] = page
        self._current_page = page
        self._current_page_id = "fechamento_resumo"
        page.lift()

    def show_toast(self, message: str = "Em breve!", duration_ms: int = 3500):
        """Exibe notificação toast estilo ConnectPlug no canto inferior direito, sem bordas brancas e com fonte nítida."""
        if hasattr(self, "_toast_timer") and self._toast_timer:
            try:
                self.after_cancel(self._toast_timer)
            except Exception:
                pass
            self._toast_timer = None

        if hasattr(self, "_toast_frame") and self._toast_frame:
            try:
                self._toast_frame.destroy()
            except Exception:
                pass
            self._toast_frame = None

        # Calcula largura necessária: texto + botão FECHAR + paddings
        import tkinter.font as tkfont
        try:
            f_msg = tkfont.Font(family="Segoe UI", size=13, weight="bold")
            f_btn = tkfont.Font(family="Segoe UI", size=12, weight="bold")
            msg_w = f_msg.measure(message)
            btn_w = f_btn.measure("FECHAR")
        except Exception:
            msg_w, btn_w = 220, 60
        # 24 (pad esq) + msg + 24 (gap) + btn + 24 (pad dir) + 8 (folga)
        toast_w = max(300, msg_w + btn_w + 24 + 24 + 24 + 8)
        toast_h = 48

        toast = tk.Frame(
            self,
            bg="#4CAF50",
            bd=0,
            highlightthickness=0,
            height=toast_h,
            width=toast_w,
            cursor="arrow",
        )
        toast.pack_propagate(False)
        self._toast_frame = toast

        lbl_msg = tk.Label(
            toast,
            text=message,
            font=("Segoe UI", 13, "bold"),
            fg="#FFFFFF",
            bg="#4CAF50",
            bd=0,
            anchor="w",
        )
        lbl_msg.pack(side="left", padx=(24, 10), fill="both", expand=True)

        btn_close = tk.Label(
            toast,
            text="FECHAR",
            font=("Segoe UI", 12, "bold"),
            fg="#FFFFFF",
            bg="#4CAF50",
            activeforeground="#E8F5E9",
            activebackground="#4CAF50",
            cursor="hand2",
            bd=0,
        )
        btn_close.pack(side="right", padx=(0, 24))

        def _dismiss(_=None):
            if hasattr(self, "_toast_timer") and self._toast_timer:
                try:
                    self.after_cancel(self._toast_timer)
                except Exception:
                    pass
                self._toast_timer = None
            if hasattr(self, "_toast_frame") and self._toast_frame:
                try:
                    self._toast_frame.destroy()
                except Exception:
                    pass
                self._toast_frame = None

        btn_close.bind("<Button-1>", _dismiss)
        btn_close.bind("<Enter>", lambda _: btn_close.configure(fg="#E8F5E9"))
        btn_close.bind("<Leave>", lambda _: btn_close.configure(fg="#FFFFFF"))

        # Posicionamento no canto inferior direito
        toast.place(relx=1.0, rely=1.0, x=-20, y=-20, anchor="se")
        toast.lift()

        self._toast_timer = self.after(duration_ms, _dismiss)

    def navigate(self, page_id: str):
        """Navega para a página indicada ou abre modal se aplicável."""
        if page_id in ("delivery", "pedidos_delivery"):
            self.show_toast("Em breve!")
            return
        if page_id == "clientes":
            self.open_clientes_popup()
            return
        if page_id == "vendedor":
            self.open_vendedores_popup()
            return
        if page_id == "gaveta":
            if hasattr(self, "sidebar") and self.sidebar:
                self.sidebar.toggle_gaveta()
            return
        if page_id == "area_admin":
            if hasattr(self, "sidebar") and self.sidebar:
                self.sidebar.toggle_admin()
            return

        # Mantém sempre o cabeçalho, sidebar e content_area visíveis em todas as páginas
        try:
            if hasattr(self, "content_area"):
                self.content_area.place(x=64, y=0, relwidth=1.0, width=-64, relheight=1.0)
            if hasattr(self, "sidebar_spacer"):
                self.sidebar_spacer.place(x=0, y=0, width=64, relheight=1.0)
            if hasattr(self, "sidebar"):
                self.sidebar.place(x=0, y=0, relheight=1.0)
                self.sidebar.lift()
        except Exception:
            pass

        admin_subpages = ("admin_produtos", "admin_categorias", "admin_cupons", "admin_clientes", "admin_resumo_clientes")
        if page_id in ("sangria", "reforco", "historico_gaveta"):
            target_page_key = "gaveta"
        elif page_id in admin_subpages:
            target_page_key = "area_admin"
        else:
            target_page_key = page_id

        if self._current_page is not None and self._current_page is self._pages.get(target_page_key):
            self._close_active_overlays()
            if page_id in ("sangria", "reforco", "historico_gaveta") and hasattr(self._current_page, "set_initial_state"):
                self._current_page.set_initial_state(page_id)
                self.sidebar.set_active(page_id)
                self._current_page_id = page_id
            elif page_id in admin_subpages and hasattr(self._current_page, "set_initial_state"):
                self._current_page.set_initial_state(page_id)
                self.sidebar.set_active(page_id)
                self._current_page_id = page_id
            return

        # Guarda a página de origem para permitir retorno contextual
        curr_id = getattr(self, "_current_page_id", "home")
        if curr_id and curr_id != page_id and curr_id not in ("sangria", "reforco", "historico_gaveta", "gaveta", "area_admin") + admin_subpages:
            self._previous_page_id = curr_id
        self._current_page_id = page_id

        self._close_active_overlays()
        if self._current_page:
            self._current_page.place_forget()

        page = self._get_page(page_id)
        if page_id in ("sangria", "reforco", "historico_gaveta", "gaveta") and hasattr(page, "set_initial_state"):
            ret = "balcao" if getattr(self, "_previous_page_id", "home") in ("balcao", "caixa") else "home"
            if hasattr(page, "set_return_to"):
                page.set_return_to(ret)
            if hasattr(self, "active_vendedor") and self.active_vendedor and hasattr(page, "set_vendedor"):
                page.set_vendedor(self.active_vendedor["nome"])
            page.set_initial_state(page_id)
        if page_id in admin_subpages and hasattr(page, "set_initial_state"):
            ret = "balcao" if getattr(self, "_previous_page_id", "home") in ("balcao", "caixa") else "home"
            if hasattr(page, "set_return_to"):
                page.set_return_to(ret)
            page.set_initial_state(page_id)
        if page_id in ("fechar_caixa", "atalhos", "config") and hasattr(page, "set_return_to"):
            ret = "balcao" if getattr(self, "_previous_page_id", "home") in ("balcao", "caixa") else "home"
            page.set_return_to(ret)
        if page_id == "config" and hasattr(page, "refresh_info"):
            page.refresh_info()
        if page_id == "ultimas_vendas" and hasattr(page, "refresh_vendas"):
            page.refresh_vendas()

        page.place(x=0, y=0, relwidth=1.0, relheight=1.0, in_=self.content_area)
        self._current_page = page

        self.sidebar.set_active(page_id)
        try:
            page.focus_set()
        except Exception:
            pass

    def open_clientes_popup(self):
        """Abre o modal de seleção/busca de Clientes com visual ConnectPlug (apenas na página Home)."""
        home_page = self._pages.get("home")
        if self._current_page is None or self._current_page is not home_page:
            return
        self._close_active_overlays()
        try:
            self.lift()
            self.focus_force()
        except Exception:
            pass
        self._clientes_popup = ClientesPopup(
            self,
            on_select=self._on_cliente_selected,
            on_novo=lambda: self.open_cliente_cadastro(None),
            on_edit=lambda c: self.open_cliente_cadastro(c),
            on_close=lambda: setattr(self, "_clientes_popup", None),
        )
        if "cliente_cadastro" not in self._pages:
            self.after(80, self._prewarm_cliente_cadastro)

    def _prewarm_cliente_cadastro(self):
        """Pré-carrega a tela de cadastro em segundo plano enquanto o popup de clientes está aberto."""
        try:
            if "cliente_cadastro" not in self._pages and hasattr(self, "content_area"):
                self._pages["cliente_cadastro"] = self._create_page("cliente_cadastro")
        except Exception:
            pass

    def open_cliente_cadastro(self, cliente: dict = None):
        """Abre a tela de cadastro ou edição de cliente."""
        if hasattr(self, "_clientes_popup") and self._clientes_popup is not None:
            try:
                self._clientes_popup.close()
            except Exception:
                pass
        return_to = "home"
        caixa_page = self._pages.get("balcao") or self._pages.get("caixa")
        admin_page = self._pages.get("area_admin")
        if self._current_page is not None and self._current_page is caixa_page:
            return_to = "balcao"
        elif getattr(self, "_current_page_id", None) in ("balcao", "caixa"):
            return_to = "balcao"
        elif (self._current_page is not None and self._current_page is admin_page) or getattr(self, "_current_page_id", None) in ("area_admin", "admin_produtos", "admin_categorias", "admin_cupons", "admin_clientes", "admin_resumo_clientes"):
            return_to = "admin_clientes"

        page = self._get_page("cliente_cadastro")
        if hasattr(page, "set_return_to"):
            page.set_return_to(return_to)
        if hasattr(page, "load_cliente"):
            page.load_cliente(cliente)
        self.navigate("cliente_cadastro")

    def _on_cliente_saved(self, cliente: dict, select: bool = False):
        """Callback executado ao salvar um cliente."""
        admin_page = self._pages.get("area_admin")
        if admin_page and hasattr(admin_page, "select_cliente_by_id"):
            admin_page.select_cliente_by_id(cliente.get("id"))
        is_ativo = bool(cliente.get("ativo", True))
        if select and is_ativo:
            self._on_cliente_selected(cliente)
        elif hasattr(self, "active_cliente") and self.active_cliente and self.active_cliente.get("id") == cliente.get("id"):
            if is_ativo:
                self._on_cliente_selected(cliente)
            else:
                self.active_cliente = None
                home_page = self._pages.get("home")
                if home_page and hasattr(home_page, "set_cliente"):
                    home_page.set_cliente("CONSUMIDOR FINAL - PADRÃO")
                for pid in ("balcao", "caixa"):
                    caixa_page = self._pages.get(pid)
                    if caixa_page and hasattr(caixa_page, "set_cliente"):
                        caixa_page.set_cliente("CONSUMIDOR FINAL - PADRÃO")

    def _on_cliente_selected(self, cliente: dict):
        """Atualiza o cliente ativo no sistema e reflete na tela inicial e no balcão."""
        self.active_cliente = cliente
        home_page = self._pages.get("home")
        if home_page and hasattr(home_page, "set_cliente"):
            home_page.set_cliente(cliente["nome"])
        for pid in ("balcao", "caixa"):
            caixa_page = self._pages.get(pid)
            if caixa_page and hasattr(caixa_page, "set_cliente"):
                caixa_page.set_cliente(cliente["nome"])
        self.show_toast("Cliente selecionado!")

    def open_vendedores_popup(self):
        """Abre o modal de seleção/busca de Vendedores com visual ConnectPlug (apenas na página Home)."""
        home_page = self._pages.get("home")
        if self._current_page is None or self._current_page is not home_page:
            return
        self._close_active_overlays()
        try:
            self.lift()
            self.focus_force()
        except Exception:
            pass
        self._vendedores_popup = VendedoresPopup(
            self,
            on_select=self._on_vendedor_selected,
            on_close=lambda: setattr(self, "_vendedores_popup", None),
        )

    def _on_vendedor_selected(self, vendedor: dict):
        """Atualiza o vendedor ativo no sistema e reflete na tela inicial e no balcão."""
        self.active_vendedor = vendedor
        set_active_vendedor(vendedor)
        home_page = self._pages.get("home")
        if home_page and hasattr(home_page, "set_vendedor"):
            home_page.set_vendedor(vendedor["nome"])
        for pid in ("balcao", "caixa"):
            caixa_page = self._pages.get(pid)
            if caixa_page and hasattr(caixa_page, "set_vendedor"):
                caixa_page.set_vendedor(vendedor["nome"])
        gaveta_page = self._pages.get("gaveta")
        if gaveta_page and hasattr(gaveta_page, "set_vendedor"):
            gaveta_page.set_vendedor(vendedor["nome"])
        self.show_toast("Vendedor selecionado!")

    def _check_for_updates(self):
        """Verifica atualizações em background sem travar a UI."""
        def _on_result(update_info):
            if update_info:
                self.after(0, lambda: UpdateDialog(self, update_info))
        check_update_async(_on_result)


def main():
    import traceback
    try:
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        app = PDVApp()
        app.mainloop()
    except Exception as e:
        log_path = os.path.join(os.environ.get("TEMP", "."), "pdv_crash.log")
        with open(log_path, "w", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        ctypes.windll.user32.MessageBoxW(0, f"Erro na inicialização:\n{e}\n\nDetalhes salvos em: {log_path}", "Erro PDV", 0x10)


if __name__ == "__main__":
    main()
