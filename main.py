"""
PDV - Ponto de Venda
Arquivo principal — ponto de entrada do aplicativo
- Cabeçalho único estilo ConnectPlug com nome 'Pães Carioca'
- Tela de login com PIN ativa por padrão
- Navegação para telas internas e logout
"""

import sys
import tkinter as tk
import _tkinter
import os

# Em executável windowed (console=False), sys.stdout/sys.stderr são None e
# bibliotecas como customtkinter falham se precisarem escrever avisos em stderr.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

import ctypes
from ctypes import wintypes
import datetime
import time
import customtkinter as ctk
from PIL import Image

# Fixa modo claro para interromper o loop winreg.OpenKey em segundo plano do CustomTkinter
ctk.set_appearance_mode("light")
try:
    from customtkinter.windows.widgets.scaling import scaling_tracker as _ctk_sc_trk
    _ctk_sc_trk.ScalingTracker.update_loop_interval = 3000
except Exception:
    pass

from config import APP_NAME, APP_WIDTH, APP_HEIGHT, APP_MIN_WIDTH, APP_MIN_HEIGHT, APP_VERSION, COLORS
from fonts import init_fonts, get_font
from components.sidebar import Sidebar
from components.ui_primitives import freeze_redraw, thaw_redraw
from pages.login import LoginPage
from data.vendedores_db import get_active_vendedor, set_active_vendedor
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
        self.title(APP_NAME)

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
        self._drag_data = {"x": -1, "y": -1}

        # Ícone da janela e taskbar no Windows
        self._setup_taskbar()
        self._set_app_icon()

        # Centraliza a janela na tela
        self._center_window()

        # Monta o Cabeçalho Único no modelo ConnectPlug com nome 'Pães Carioca'
        self._build_header()

        # Container principal do corpo (abaixo do cabeçalho) — place com tamanho relativo
        # para evitar a cascata de eventos <Configure> do pack/grid em 290+ widgets
        self.body_container = tk.Frame(self, bg=COLORS["bg_screen"])
        # y=46 = altura do top_bar; height=-46 = altura total - 46px do header
        self.body_container.place(x=0, y=46, relwidth=1.0, relheight=1.0, height=-46)

        # Monta layout interno (sidebar + content_area dentro de body_container)
        self._build_internal_layout()

        # Exibe a tela de Login imediatamente
        self._show_login()

        # Inicia o relógio do cabeçalho
        self._start_clock()

        # Atalhos do teclado conforme menu
        self._setup_keyboard_shortcuts()

        # Inicializa Firebase/Sync e verifica atualizações em segundo plano após o operador estabilizar na Home
        self.after(3200, self._init_cloud_sync)
        self.after(5500, self._check_for_updates)

    def _init_cloud_sync(self):
        """Inicializa Firebase e fila offline-first sem bloquear a abertura da janela."""
        import threading

        def _bg():
            try:
                from data.dispositivos_db import register_or_heartbeat
                register_or_heartbeat(push_cloud=False)
            except Exception:
                pass
            try:
                from database import initialize_firebase
                from data.cloud_sync import start_background_sync, sync_bidirectional
                initialize_firebase()
                sync_bidirectional(check_network=True)
                start_background_sync(45)
            except Exception:
                pass

        threading.Thread(target=_bg, daemon=True).start()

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

    @staticmethod
    def _lift_with_shadow(win, parent):
        sh = getattr(win, "_layered_shadow", None)
        if sh is not None and getattr(sh, "_sh_win", None) and sh._sh_win.winfo_exists():
            sh._sh_win.lift(parent)
            win.lift(sh._sh_win)
        else:
            win.lift(parent)

    def _lift_modal_with_child_popups(self, pop, sc):
        """Mantém modal e seus dropdowns/calendário abertos acima da janela principal."""
        if sc and sc.winfo_exists():
            sc.lift(self)
            pop.lift(sc)
        else:
            pop.lift(self)
        has_child_pop = False
        try:
            from pages.cadastro_produtos import _RoundedSelect
            for sel in list(_RoundedSelect._instances):
                spop = getattr(sel, "_popup", None)
                if spop is not None and spop.winfo_exists() and sel.winfo_toplevel() is pop:
                    self._lift_with_shadow(spop, pop)
                    has_child_pop = True
        except Exception:
            pass
        cpop = getattr(pop, "_active_cal_pop", None)
        try:
            if cpop is not None and cpop.winfo_exists():
                self._lift_with_shadow(cpop, pop)
                has_child_pop = True
        except Exception:
            pass
        if not has_child_pop:
            pop.after(15, lambda p=pop: p.focus_force() if p.winfo_exists() else None)
        tframe = getattr(self, "_toast_frame", None)
        if isinstance(tframe, tk.Toplevel):
            try:
                if tframe.winfo_exists():
                    tframe.lift(pop)
            except Exception:
                pass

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
                    self._lift_modal_with_child_popups(pop, sc)
                    return
                else:
                    self._clientes_popup = None
            if hasattr(self, "_vendedores_popup") and self._vendedores_popup:
                pop = getattr(self._vendedores_popup, "top", None)
                sc  = getattr(self._vendedores_popup, "_scrim", None)
                if pop and pop.winfo_exists():
                    self._lift_modal_with_child_popups(pop, sc)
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
                        self._lift_modal_with_child_popups(pop, sc)
                        return
            # Modais da página ativa (Área Administrativa, Resumo, Últimas Vendas, etc.)
            cur_p = getattr(self, "_current_page", None)
            if cur_p is not None:
                pop = getattr(cur_p, "_active_modal", None)
                sc  = getattr(cur_p, "_active_scrim", None)
                if pop and pop.winfo_exists():
                    self._lift_modal_with_child_popups(pop, sc)
                    return
                prod_v = getattr(cur_p, "_produtos_view", None)
                form_v = getattr(prod_v, "_form_view", None) if prod_v is not None else None
                if form_v is not None:
                    for sel in getattr(form_v, "_selects", ()):
                        spop = getattr(sel, "_popup", None)
                        try:
                            if spop is not None and spop.winfo_exists():
                                sh = getattr(spop, "_layered_shadow", None)
                                if sh is not None and getattr(sh, "_sh_win", None) and sh._sh_win.winfo_exists():
                                    sh._sh_win.lift(self)
                                    spop.lift(sh._sh_win)
                                else:
                                    spop.lift(self)
                                return
                        except Exception:
                            pass
                compras_v = getattr(cur_p, "_compras_view", None)
                if compras_v is not None:
                    for cp_attr in ("_period_pop", "_action_pop"):
                        cpw = getattr(compras_v, cp_attr, None)
                        try:
                            if cpw is not None and cpw.winfo_exists():
                                sh = getattr(cpw, "_layered_shadow", None)
                                if sh is not None and getattr(sh, "_sh_win", None) and sh._sh_win.winfo_exists():
                                    sh._sh_win.lift(self)
                                    cpw.lift(sh._sh_win)
                                else:
                                    cpw.lift(self)
                                return
                        except Exception:
                            pass
                for v_attr in ("_insumos_view", "_cupons_view"):
                    sub_v = getattr(cur_p, v_attr, None)
                    if sub_v is not None:
                        ipw = getattr(sub_v, "_action_pop", None)
                        try:
                            if ipw is not None and ipw.winfo_exists():
                                self._lift_with_shadow(ipw, self)
                                return
                        except Exception:
                            pass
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
                "_active_modal", "_active_scrim",
                "_cli_filter_panel", "_cli_dropdown_panel",
            ):
                w = getattr(page, attr, None)
                try:
                    if w is not None and w.winfo_exists():
                        return True
                except Exception:
                    pass
            resumo = getattr(page, "_resumo_view", None)
            if resumo is not None:
                for rattr in ("_filter_panel", "_cat_dropdown"):
                    rw = getattr(resumo, rattr, None)
                    try:
                        if rw is not None and rw.winfo_exists():
                            return True
                    except Exception:
                        pass
            hist_v = getattr(page, "_historico_view", None)
            if hist_v is not None:
                for hattr in ("_filter_panel", "_sort_dropdown", "_cal_dropdown"):
                    hw = getattr(hist_v, hattr, None)
                    try:
                        if hw is not None and hw.winfo_exists():
                            return True
                    except Exception:
                        pass
            prod_v = getattr(page, "_produtos_view", None)
            form_v = getattr(prod_v, "_form_view", None) if prod_v is not None else None
            if form_v is not None:
                for sel in getattr(form_v, "_selects", ()):
                    spop = getattr(sel, "_popup", None)
                    try:
                        if spop is not None and spop.winfo_exists():
                            return True
                    except Exception:
                        pass
            for v_attr in ("_compras_view", "_insumos_view", "_cupons_view"):
                sub_v = getattr(page, v_attr, None)
                if sub_v is not None and sub_v.has_active_popups():
                    return True
            for attr in ("_active_popup", "_calendar_popup"):
                mod = getattr(page, attr, None)
                top = getattr(mod, "top", None) if mod is not None else None
                try:
                    if top is not None and top.winfo_exists():
                        return True
                except Exception:
                    pass
            for dd_attr in ("f_nasc", "f_tipo", "f_genero", "f_estado", "f_categoria", "sel_pdv", "sel_usuario"):
                dd = getattr(page, dd_attr, None)
                pop = getattr(dd, "_popup", None) if dd is not None else None
                try:
                    if pop is not None and pop.winfo_exists():
                        return True
                except Exception:
                    pass
        lp = getattr(self, "login_page", None)
        if lp is not None:
            su = getattr(lp, "sel_usuario", None)
            sp = getattr(su, "_popup", None) if su is not None else None
            try:
                if sp is not None and sp.winfo_exists():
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
        if action_id == "toggle_sidebar":
            if hasattr(self, "sidebar") and self.sidebar and self.sidebar.winfo_ismapped():
                self.sidebar.toggle_expand()
            return "break"
        if action_id == "voltar":
            return self._on_global_shift_escape()
        if action_id == "sair":
            return self._on_global_escape()

        # Mapeamento real das páginas implementadas
        pages_map = {
            "balcao": "balcao",
            "final_balcao": "balcao",
            "delivery": "delivery",
            "ultimas_vendas": "ultimas_vendas",
            "pedidos_delivery": "pedidos_delivery",
            "sangria_reforco": "gaveta",
            "gaveta": "gaveta",
            "config": "config",
            "atalhos": "atalhos",
            "area_admin": "area_admin",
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
            if combo == normalize_key_combo(get_shortcut_keys("atalhos_restaurar")) or combo == "F2":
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
            if hasattr(self._current_page, "handle_key"):
                if self._current_page.handle_key(combo, keysym, event) == "break":
                    return "break"

        final_venda_page = self._pages.get("final_venda")
        if self._current_page is not None and self._current_page is final_venda_page:
            res = final_venda_page.handle_key(combo, keysym)
            if res == "break":
                return "break"

        caixa_page = self._pages.get("balcao") or self._pages.get("caixa")
        if self._current_page is not None and self._current_page is caixa_page:
            if getattr(self._current_page, "_in_pagamento_view", False):
                # Na tela de pagamento, todas as teclas contextuais (F2, F4, F6, F7, Enter, Up/Down, C, dígitos, etc.) são prioridade
                res = self._current_page._on_pagto_key(event)
                if res == "break":
                    return "break"
                if not (has_ctrl or has_alt or is_fn_key):
                    return "break"

            if combo == "F2" or combo == normalize_key_combo(get_shortcut_keys("balcao_pagamento")):
                self._current_page._on_pagamento()
                return "break"
            if combo == "F4" or combo == normalize_key_combo(get_shortcut_keys("balcao_obs")):
                self._current_page._on_menu_opt_click()
                return "break"
            if combo == "F6" or combo == normalize_key_combo(get_shortcut_keys("balcao_cpf")):
                self._current_page._on_cpf_nota()
                return "break"
            if combo == "F7" or combo == normalize_key_combo(get_shortcut_keys("balcao_doc_toggle")):
                self._current_page._toggle_doc_mode()
                return "break"
            if combo == "F10" or combo == normalize_key_combo(get_shortcut_keys("balcao_qtd")):
                self._current_page._on_cart_button_click()
                return "break"
            if combo in ("Ctrl+Delete", "Ctrl+Del", "CTRL+DEL") or combo == normalize_key_combo(get_shortcut_keys("balcao_abandonar")):
                self._current_page._clear_cart_confirm()
                return "break"
            if combo in ("Ctrl+P", "Control+P", "CTRL+P"):
                self._current_page._focus_cart()
                return "break"
            if combo in ("Shift+Escape", "Shift+Esc", "SHIFT+ESC") or combo == normalize_key_combo(get_shortcut_keys("voltar")):
                self._current_page._on_voltar()
                return "break"
            if combo in ("Ctrl+F12", "Control+F12", "CTRL+F12") or combo == normalize_key_combo(get_shortcut_keys("fechar_caixa")):
                self.navigate("fechar_caixa")
                return "break"
            if combo == normalize_key_combo(get_shortcut_keys("balcao_config")) or (has_ctrl and keysym.upper() == "Q"):
                self._current_page._on_config_balcao()
                return "break"
            if combo == "Escape" or combo == "ESC":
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

        # 1.5 Demais páginas com atalhos próprios (Últimas vendas, Gaveta, Fechamento, Configurações, Área admin)
        if self._current_page is not None and hasattr(self._current_page, "handle_key"):
            try:
                if self._current_page.handle_key(combo, keysym, event) == "break":
                    return "break"
            except TypeError:
                if self._current_page.handle_key(combo, keysym) == "break":
                    return "break"

        # 2. Ações gerais e de tela inicial dinâmicas (todas as ações reais registradas)
        all_action_ids = [
            "clientes", "janela_cli_novo", "vendedor", "home", "suporte",
            "fechar_caixa", "voltar", "sair", "toggle_sidebar", "balcao",
            "delivery", "ultimas_vendas", "pedidos_delivery", "sangria_reforco",
            "config", "atalhos", "area_admin",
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
        """Permite que a janela sem borda nativa apareça normalmente na barra de tarefas
        e restaure após minimizar sem subclasse Python de WndProc."""
        if sys.platform == "win32":
            GWL_EXSTYLE      = -20
            GWL_STYLE        = -16
            WS_EX_APPWINDOW  = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            WS_MINIMIZEBOX   = 0x00020000
            WS_SYSMENU       = 0x00080000

            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            if hwnd == 0:
                hwnd = self.winfo_id()
            self.hwnd = hwnd

            _u32 = ctypes.windll.user32

            # Ex-style: adiciona APPWINDOW (aparece na barra de tarefas), remove TOOLWINDOW
            ex_style = _u32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ex_style = (ex_style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            _u32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)

            # Mantém apenas WS_MINIMIZEBOX | WS_SYSMENU (sem WS_THICKFRAME e sem WS_CAPTION),
            # garantindo restaurar pela barra de tarefas sem bordas extras nem WndProc Python.
            style = _u32.GetWindowLongW(hwnd, GWL_STYLE)
            _u32.SetWindowLongW(hwnd, GWL_STYLE, (style & ~0x00040000) | WS_MINIMIZEBOX | WS_SYSMENU)
            _u32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0027)  # NOMOVE | NOSIZE | NOZORDER | FRAMECHANGED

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
        self.bind_class("PDVRootOnly", "<Map>", self._on_root_map)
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
        if bw == getattr(self, "_conf_w", 0) and bh == getattr(self, "_conf_h", 0):
            return
        self._conf_w = bw
        self._conf_h = bh
        self._in_conf_flush = True
        try:
            self._force_current_page_layout(bw, bh, fast_only=getattr(self, "_in_native_resize", False))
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
        """Define o ícone da janela e da barra de tarefas do Windows."""
        icon_path = os.path.join(self.base_dir, "icon.ico")
        if not os.path.exists(icon_path):
            return
        try:
            self.iconbitmap(icon_path)
        except Exception:
            pass
        try:
            from PIL import ImageTk
            ico_im = Image.open(icon_path).convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
            self._win_icon_photo = ImageTk.PhotoImage(ico_im, master=self)
            self.iconphoto(True, self._win_icon_photo)
        except Exception:
            pass
        if sys.platform == "win32":
            try:
                _u32 = ctypes.windll.user32
                hwnd = getattr(self, "hwnd", None) or (_u32.GetParent(self.winfo_id()) or self.winfo_id())
                IMAGE_ICON = 1
                LR_LOADFROMFILE = 0x00000010
                WM_SETICON = 0x0080
                _u32.LoadImageW.restype = ctypes.c_void_p
                h_big = _u32.LoadImageW(None, icon_path, IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
                h_sml = _u32.LoadImageW(None, icon_path, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
                self._win32_icons = (h_big, h_sml)
                if h_big:
                    _u32.SendMessageW(hwnd, WM_SETICON, 1, ctypes.c_void_p(h_big))
                if h_sml:
                    _u32.SendMessageW(hwnd, WM_SETICON, 0, ctypes.c_void_p(h_sml))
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
        """Cabeçalho único em Canvas único (#0B1B33): zero HWNDs filhos móveis no resize."""
        header_bg = COLORS.get("total_bg", "#0B1B33")
        header_hover = "#162B4E"
        self._header_bg = header_bg
        self._header_hover = header_hover

        self.top_bar = tk.Canvas(self, height=46, bg=header_bg, bd=0, highlightthickness=0)
        self.top_bar.place(x=0, y=0, relwidth=1.0, height=46)

        from PIL import ImageTk
        emblem_path = os.path.join(self.base_dir, "assets", "carioca_emblem.png")
        self._ico_carioca_o = None
        self._ico_carioca_menu_o = None
        if os.path.exists(emblem_path):
            emblem_src = Image.open(emblem_path).convert("RGBA")
            self._ico_carioca_o = ImageTk.PhotoImage(emblem_src.resize((30, 30), Image.Resampling.BILINEAR), master=self)
            self._ico_carioca_menu_o = ImageTk.PhotoImage(emblem_src.resize((32, 32), Image.Resampling.BILINEAR), master=self)

        # Lado Esquerdo: Letra 'P' (recolhido) -> 'Pães Cari[emblema]ca' ao expandir o menu + Data/Hora
        f_p = ("Montserrat", 22, "bold")
        self._id_p_left = self.top_bar.create_text(16, 23, text="P", font=f_p, fill="#FFFFFF", anchor="w")
        if self._ico_carioca_menu_o is not None:
            self._id_p_emblem = self.top_bar.create_image(0, 23, image=self._ico_carioca_menu_o, anchor="w", state="hidden")
        else:
            self._id_p_emblem = self.top_bar.create_text(0, 23, text="o", font=f_p, fill="#FFFFFF", anchor="w", state="hidden")
        self._id_p_right = self.top_bar.create_text(0, 23, text="ca", font=f_p, fill="#FFFFFF", anchor="w", state="hidden")
        self._id_datetime = self.top_bar.create_text(52, 23, text="", font=("Montserrat", 10), fill="#E2E8F0", justify="left", anchor="w")
        self._last_sb_full = False

        # Centro: Nome 'Pães Carioca' com o emblema no lugar do 'o'
        f_t = ("Montserrat", 16, "bold")
        self._id_title_l = self.top_bar.create_text(0, 23, text="Pães Cari", font=f_t, fill="#FFFFFF", anchor="w")
        if self._ico_carioca_o is not None:
            self._id_title_o = self.top_bar.create_image(0, 23, image=self._ico_carioca_o, anchor="w")
            o_w = 30
            o_pad_l, o_pad_r = 3, 2
        else:
            self._id_title_o = self.top_bar.create_text(0, 23, text="o", font=f_t, fill="#FFFFFF", anchor="w")
            bb_o = self.top_bar.bbox(self._id_title_o)
            o_w = (bb_o[2] - bb_o[0]) if bb_o else 14
            o_pad_l, o_pad_r = 0, 0
        self._id_title_r = self.top_bar.create_text(0, 23, text="ca", font=f_t, fill="#FFFFFF", anchor="w")

        bb_l = self.top_bar.bbox(self._id_title_l)
        bb_r = self.top_bar.bbox(self._id_title_r)
        lw = (bb_l[2] - bb_l[0]) if bb_l else 92
        rw = (bb_r[2] - bb_r[0]) if bb_r else 26
        self._title_offsets = (lw, o_pad_l, o_w, o_pad_r, lw + o_pad_l + o_w + o_pad_r + rw)
        self.lbl_title = self.top_bar
        self._title_drag_widgets = ()

        # Lado Direito: Botões de controle da janela desenhados diretamente no Canvas
        assets_dir = os.path.join(self.base_dir, "assets")
        self._ico_min = ImageTk.PhotoImage(
            Image.open(os.path.join(assets_dir, "win_min.png")).convert("RGBA").resize((16, 16), Image.Resampling.BILINEAR),
            master=self,
        )
        self._ico_max = ImageTk.PhotoImage(
            Image.open(os.path.join(assets_dir, "win_max.png")).convert("RGBA").resize((16, 16), Image.Resampling.BILINEAR),
            master=self,
        )
        self._ico_rest = ImageTk.PhotoImage(
            Image.open(os.path.join(assets_dir, "win_restore.png")).convert("RGBA").resize((16, 16), Image.Resampling.BILINEAR),
            master=self,
        )
        self._ico_close = ImageTk.PhotoImage(
            Image.open(os.path.join(assets_dir, "win_close.png")).convert("RGBA").resize((16, 16), Image.Resampling.BILINEAR),
            master=self,
        )

        self._cap_btns = []
        self._cap_pressed = None
        specs = [
            ("min", self._ico_min, 50, header_hover, self._minimize_window),
            ("max", self._ico_max, 50, header_hover, self._toggle_maximize),
            ("close", self._ico_close, 54, "#E81123", self.destroy),
        ]
        for key_b, ico_img, w_px, hbg, cmd in specs:
            tag = f"cap_{key_b}"
            rid = self.top_bar.create_rectangle(0, 0, w_px, 46, fill=header_bg, outline="", tags=(tag,))
            iid = self.top_bar.create_image(0, 23, image=ico_img, anchor="center", tags=(tag,))
            self._cap_btns.append({"key": key_b, "tag": tag, "rid": rid, "iid": iid, "w": w_px, "hbg": hbg, "cmd": cmd, "x0": 0, "x1": w_px})

            def _on_enter(_e=None, k_r=rid, hb=hbg):
                if not getattr(self, "_in_native_resize", False):
                    self.top_bar.itemconfigure(k_r, fill=hb)
                    self.top_bar.configure(cursor="hand2")

            def _on_leave(_e=None, k_r=rid):
                self.top_bar.itemconfigure(k_r, fill=header_bg)
                if not getattr(self, "_in_native_resize", False):
                    self.top_bar.configure(cursor="")

            def _on_press(_e=None, kb=key_b, k_r=rid, hb=hbg):
                self._cap_pressed = kb
                self.top_bar.itemconfigure(k_r, fill=hb)
                return "break"

            def _on_release(ev=None, kb=key_b, k_r=rid, cm=cmd):
                was = (self._cap_pressed == kb)
                self._cap_pressed = None
                if not was or ev is None:
                    return "break"
                for spec in self._cap_btns:
                    if spec["key"] == kb:
                        if spec["x0"] <= ev.x <= spec["x1"] and 0 <= ev.y <= 46:
                            cm()
                        break
                return "break"

            self.top_bar.tag_bind(tag, "<Enter>", _on_enter)
            self.top_bar.tag_bind(tag, "<Leave>", _on_leave)
            self.top_bar.tag_bind(tag, "<ButtonPress-1>", _on_press)
            self.top_bar.tag_bind(tag, "<ButtonRelease-1>", _on_release)

        self._top_bar_last_w = 0
        self.top_bar.bind("<Configure>", self._on_top_bar_cfg)
        self.top_bar.bind("<ButtonPress-1>", self._start_drag)
        self.top_bar.bind("<B1-Motion>", self._do_drag)
        self.top_bar.bind("<Double-Button-1>", self._on_top_bar_dblclick)
        self._layout_top_bar(APP_WIDTH)

    def _on_top_bar_dblclick(self, event):
        w = int(self.top_bar.winfo_width() or 0)
        if w > 0 and event.x >= max(0, w - 154):
            return
        self._toggle_maximize(event)

    def _on_top_bar_cfg(self, event):
        w = int(getattr(event, "width", 0) or 0)
        if w >= 200 and w != getattr(self, "_top_bar_last_w", 0):
            self._layout_top_bar(w)

    def _layout_top_bar(self, w: int):
        self._top_bar_last_w = w
        # 1. Posiciona marca à esquerda + data/hora
        self._reposition_left_header()
        # 2. Centraliza "Pães Cari[emblema]ca"
        lw, o_pad_l, o_w, o_pad_r, tot_w = self._title_offsets
        x0 = (w - tot_w) / 2.0
        self.top_bar.coords(self._id_title_l, x0, 23)
        x_o = x0 + lw + o_pad_l
        self.top_bar.coords(self._id_title_o, x_o, 23)
        self.top_bar.coords(self._id_title_r, x_o + o_w + o_pad_r, 23)
        # 3. Alinha botões - / max / x na direita
        cx = w
        for spec in reversed(self._cap_btns):
            bw = spec["w"]
            x_l = cx - bw
            spec["x0"] = x_l
            spec["x1"] = cx
            self.top_bar.coords(spec["rid"], x_l, 0, cx, 46)
            self.top_bar.coords(spec["iid"], x_l + bw / 2.0, 23)
            cx = x_l

    def _reposition_left_header(self):
        if not hasattr(self, "_id_p_left"):
            return
        if getattr(self, "_last_sb_full", False):
            bb_l = self.top_bar.bbox(self._id_p_left)
            x_o = (bb_l[2] + 3) if bb_l else 156
            self.top_bar.coords(self._id_p_emblem, x_o, 23)
            x_r = x_o + 32 + 2
            self.top_bar.coords(self._id_p_right, x_r, 23)
            bb_r = self.top_bar.bbox(self._id_p_right)
            dt_x = (bb_r[2] + 14) if bb_r else (x_r + 48)
        else:
            bb_l = self.top_bar.bbox(self._id_p_left)
            dt_x = (bb_l[2] + 14) if bb_l else 50
        self.top_bar.coords(self._id_datetime, dt_x, 23)

    def _set_max_icon(self, maximized: bool):
        ico = self._ico_rest if maximized else self._ico_max
        for spec in getattr(self, "_cap_btns", ()):
            if spec["key"] == "max":
                self.top_bar.itemconfigure(spec["iid"], image=ico)
                break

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
        w_tb = int(self.top_bar.winfo_width() or 0)
        if w_tb > 0 and rx >= max(0, w_tb - 154):
            self._drag_data["x"] = -1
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
        drag_d = getattr(self, "_drag_data", None)
        if not isinstance(drag_d, dict) or drag_d.get("x", -1) < 0:  # sentinel: clique foi na borda
            return
        x = self.winfo_x() + (event.x - drag_d["x"])
        y = self.winfo_y() + (event.y - drag_d["y"])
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

        if getattr(self, "_in_max_toggle", False):
            return
        self._in_max_toggle = True
        self._in_native_resize = False
        rz_hwnd = freeze_redraw(self)
        try:
            if not self._is_maximized:
                cur_w = self.winfo_width()
                cur_h = self.winfo_height()
                if cur_w < max_w - 40 or cur_h < max_h - 40:
                    if self.winfo_x() >= -100 and self.winfo_y() >= -100:
                        self._normal_geom = self.geometry()
                elif not getattr(self, "_normal_geom", None):
                    rw = min(APP_WIDTH, max_w - 80)
                    rh = min(APP_HEIGHT, max_h - 60)
                    rx = max_x + (max_w - rw) // 2
                    ry = max_y + (max_h - rh) // 2
                    self._normal_geom = f"{rw}x{rh}+{rx}+{ry}"

                target_w = max_w - 64
                target_h = max_h - 46
                self._conf_w = target_w
                self._conf_h = target_h
                self.geometry(f"{max_w}x{max_h}+{max_x}+{max_y}")
                self._set_max_icon(True)
                self._is_maximized = True
                if sys.platform == "win32":
                    self._apply_dwm_round(rounded=False)
            else:
                geom = getattr(self, "_normal_geom", None)
                need_fallback = False
                if not geom:
                    need_fallback = True
                else:
                    try:
                        gw, rest = geom.split("x")
                        gh, gx, gy = rest.split("+")
                        if (int(gw) >= max_w and int(gh) >= max_h) or int(gx) < -100 or int(gy) < -100:
                            need_fallback = True
                    except Exception:
                        need_fallback = True

                if need_fallback:
                    rw = min(APP_WIDTH, max_w - 120)
                    rh = min(APP_HEIGHT, max_h - 100)
                    rx = max_x + (max_w - rw) // 2
                    ry = max_y + (max_h - rh) // 2
                    geom = f"{rw}x{rh}+{rx}+{ry}"

                try:
                    gw, rest = geom.split("x")
                    gh = rest.split("+")[0]
                    target_w = int(gw) - 64
                    target_h = int(gh) - 46
                except Exception:
                    target_w = None
                    target_h = None

                if target_w and target_h:
                    self._conf_w = target_w
                    self._conf_h = target_h
                self.geometry(geom)
                self._normal_geom = geom
                self._set_max_icon(False)
                self._is_maximized = False
                if sys.platform == "win32":
                    self._apply_dwm_round(rounded=True)

            self.update()
            self.update_idletasks()
            if target_w and target_h:
                self._force_current_page_layout(target_w, target_h, fast_only=False)
        finally:
            self._in_native_resize = False
            thaw_redraw(rz_hwnd)
            if sys.platform == "win32" and getattr(self, "hwnd", None):
                try:
                    flags = _tkinter.WINDOW_EVENTS | _tkinter.IDLE_EVENTS | _tkinter.DONT_WAIT
                    n = 0
                    while self.tk.dooneevent(flags) and n < 120:
                        n += 1
                except Exception:
                    pass
            self._in_max_toggle = False

    def _force_current_page_layout(self, w: int = None, h: int = None, fast_only: bool = False):
        """Aciona re-layout imediato na página ativa e no cabeçalho para acompanhar a janela sem atrasos."""
        try:
            tw = int((w + 64) if w else (self.winfo_width() or 0))
            if tw >= 200 and hasattr(self, "top_bar") and self.top_bar.winfo_exists():
                self._layout_top_bar(tw)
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
        if y < 46 and x >= max(0, w - 160):
            return 0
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
        """Inicia redimensionamento suave pelas bordas sem subclasse WndProc nem SC_SIZE."""
        try:
            if self._is_maximized:
                return
            rx = event.x_root - self.winfo_rootx()
            ry = event.y_root - self.winfo_rooty()
            hit = self._get_resize_hit(rx, ry)
            if hit != 0:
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
                self._force_current_page_layout(w - 64, h - 46, fast_only=True)
                self.update_idletasks()
        except Exception:
            pass
        self._resize_hb_job = self.after(16, self._resize_heartbeat)

    def _apply_drag_geom(self, w: int, h: int, x: int, y: int):
        """Aplica geometria durante arraste processando apenas eventos de janela/idle (sem reentrância de timers)."""
        if getattr(self, "_in_drag_update", False):
            self._pending_geom = (w, h, x, y)
            return
        self._in_drag_update = True
        try:
            self.tk.call("wm", "geometry", self._w, f"{w}x{h}+{x}+{y}")
            self._normal_geom = f"{w}x{h}+{x}+{y}"
            if getattr(self, "_in_native_resize", False):
                self._force_current_page_layout(w - 64, h - 46, fast_only=True)
            self.update_idletasks()
            flags = _tkinter.WINDOW_EVENTS | _tkinter.DONT_WAIT
            n = 0
            while self.tk.dooneevent(flags) and n < 240:
                n += 1
            self.update_idletasks()
        finally:
            self._last_drag_time = time.perf_counter()
            self._in_drag_update = False
        pending_release = getattr(self, "_pending_release_ev", None)
        if pending_release is not None:
            self._pending_release_ev = None
            self._on_border_release(None if pending_release is True else pending_release)

    def _on_border_drag(self, event):
        """Coalesce <B1-Motion> sem bloquear o loop de eventos para zero engasgo em notebooks."""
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
            self._pending_geom = None
            w, h, x, y = geom
            self._apply_drag_geom(w, h, x, y)

    def _on_border_release(self, event):
        """Finaliza o resize manual e restaura o cursor."""
        try:
            if getattr(self, "_in_drag_update", False):
                self._pending_release_ev = event or True
                return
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
                self.update()
                self._force_current_page_layout(target_w, target_h, fast_only=False)
                self._restore_drag_chrome(getattr(self, "_current_page", None))
                self.update_idletasks()
                self.update()
                if sys.platform == "win32" and getattr(self, "hwnd", None):
                    ctypes.windll.user32.RedrawWindow(self.hwnd, None, None, 0x0385)
        except Exception:
            pass

    def _restore_drag_chrome(self, root_w):
        """Restaura bordas 3-slice e sombras _FloatingCard em qualquer página após arraste."""
        if root_w is None:
            return
        try:
            stack = [root_w]
            while stack:
                w = stack.pop()
                if not w.winfo_exists():
                    continue
                if hasattr(w, "restore_shadow_chrome") and getattr(w, "_drag_fast_mode", False):
                    w.restore_shadow_chrome()
                if getattr(w, "_h3_fast_drawn", False):
                    if hasattr(w, "_redraw"):
                        w._redraw()
                    elif hasattr(w, "_draw"):
                        w._draw()
                stack.extend(w.winfo_children())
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
        self._was_minimized = True
        if sys.platform == "win32":
            u32 = ctypes.windll.user32
            hwnd = getattr(self, "hwnd", None) or (u32.GetParent(self.winfo_id()) or self.winfo_id())
            self.hwnd = hwnd
            # ShowWindowAsync(SW_MINIMIZE=6) funciona em qualquer Win10/11 (mesmo maximizado ou sem barra) sem deadlock de GIL
            u32.ShowWindowAsync(hwnd, 6)
        else:
            self.iconify()

    def _on_root_map(self, event):
        if event.widget is self and getattr(self, "_was_minimized", False):
            self.after(10, self._restore_after_minimize)

    def _restore_after_minimize(self):
        """Garante visibilidade, cantos DWM e layout após restaurar janela minimizada."""
        self._was_minimized = False
        try:
            if not self.winfo_exists():
                return
            if sys.platform == "win32" and hasattr(self, "hwnd"):
                u32 = ctypes.windll.user32
                if u32.IsIconic(self.hwnd):
                    u32.ShowWindowAsync(self.hwnd, 9)  # SW_RESTORE assíncrono
                self._apply_dwm_round(rounded=not getattr(self, "_is_maximized", False))
            self.deiconify()
            self.lift()
            self.update_idletasks()
            w = int(self.winfo_width() or 0)
            h = int(self.winfo_height() or 0)
            if w > 400 and h > 300:
                self._force_current_page_layout(w - 64, h - 46, fast_only=False)
        except Exception:
            pass

    def _start_clock(self):
        txt = datetime.datetime.now().strftime("%d/%m/%Y\n%H:%M")
        if txt != getattr(self, "_last_clock_txt", None):
            self._last_clock_txt = txt
            if hasattr(self, "_id_datetime"):
                self.top_bar.itemconfigure(self._id_datetime, text=txt)
        self.after(2000, self._start_clock)

    def _schedule_notif_badge_refresh(self, delay_ms: int = 120):
        prev = getattr(self, "_notif_badge_job", None)
        if prev is not None:
            try:
                self.after_cancel(prev)
            except Exception:
                pass
        try:
            self._notif_badge_job = self.after(delay_ms, self._refresh_notif_badge)
        except Exception:
            self._notif_badge_job = None

    def _refresh_notif_badge(self, periodic: bool = False):
        self._notif_badge_job = None
        try:
            if not self.winfo_exists():
                return
            sb = getattr(self, "sidebar", None)
            if sb is not None and sb.winfo_exists() and sb.winfo_ismapped():
                from data.notificacoes_db import get_notificacoes_badge_count
                sb.set_notif_count(get_notificacoes_badge_count())
        except Exception:
            pass
        if periodic:
            try:
                self._notif_periodic_job = self.after(45000, lambda: self._refresh_notif_badge(periodic=True))
            except Exception:
                pass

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
        self.after(1500, lambda: self._refresh_notif_badge(periodic=True))

    def _on_sidebar_width_change(self, current_w: int, target_w: int):
        """Atualiza o texto 'Pães Cari[emblema]ca' no cabeçalho sem re-layout contínuo durante animação."""
        EXPANDED = getattr(self.sidebar, "EXPANDED_W", 285)
        is_full = current_w >= (EXPANDED - 8) or (target_w >= EXPANDED and current_w >= 140)
        if not hasattr(self, "_id_p_left"):
            return
        if getattr(self, "_last_sb_full", None) == is_full:
            return
        self._last_sb_full = is_full
        if not is_full:
            self.top_bar.itemconfigure(self._id_p_left, text="P")
            self.top_bar.itemconfigure(self._id_p_emblem, state="hidden")
            self.top_bar.itemconfigure(self._id_p_right, state="hidden")
        else:
            self.top_bar.itemconfigure(self._id_p_left, text="Pães Cari")
            self.top_bar.itemconfigure(self._id_p_emblem, state="normal")
            self.top_bar.itemconfigure(self._id_p_right, state="normal")
        self._reposition_left_header()

    def _show_login(self):
        """Exibe a tela de login no corpo principal."""
        prev_u = getattr(self, "_logged_in_user", None)
        if prev_u:
            self._logged_in_user = None
            try:
                from data.login_history_db import record_login_event
                record_login_event(prev_u, status="Logout", origem="Sistema", observacao="Sessão encerrada")
            except Exception:
                pass

        self._close_active_overlays()
        self.sidebar.place_forget()
        self.sidebar_spacer.place_forget()
        self.content_area.place_forget()

        if self.login_page is None:
            self.login_page = LoginPage(self.body_container, on_login_success=self._on_login_success)
        elif hasattr(self.login_page, "_reload_users"):
            self.login_page._reload_users()

        self.login_page.place(x=0, y=0, relwidth=1, relheight=1)
        self.login_page.lift()

    def _on_login_success(self, usuario: str = "Admin", record_history: bool = False):
        """Chamado quando o login (ou modo demonstração) é efetuado com sucesso."""
        self._logged_in_user = usuario
        if record_history:
            try:
                from data.vendedores_db import update_user_last_login
                from data.login_history_db import record_login_event
                update_user_last_login(usuario)
                record_login_event(usuario, status="Sucesso", origem="Tela de Login", observacao="Login realizado")
            except Exception:
                pass
        try:
            import threading
            from data.dispositivos_db import register_or_heartbeat, set_active_session_context
            set_active_session_context(usuario=usuario)
            threading.Thread(
                target=lambda u=usuario: register_or_heartbeat(usuario=u, push_cloud=True),
                daemon=True,
            ).start()
        except Exception:
            pass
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

        from pages.abertura_caixa import AberturaPage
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
        # Pré-constrói a tela Home silenciosamente enquanto o operador escolhe PDV/usuário
        if "home" not in self._pages:
            self.after(550, self._prewarm_home)

    def _prewarm_home(self):
        """Pré-cria a página Home oculta e aquece tamanhos exatos dos cards para abertura instantânea."""
        try:
            if not self.winfo_exists() or "home" in self._pages or not hasattr(self, "content_area"):
                return
            ab = self._pages.get("abertura_caixa")
            if ab is not None and ab.winfo_exists():
                for sel_attr in ("sel_pdv", "sel_usuario"):
                    sel_w = getattr(ab, sel_attr, None)
                    if sel_w is not None and getattr(sel_w, "_open", False):
                        self.after(450, self._prewarm_home)
                        return
            hp = self._create_page("home")
            self._pages["home"] = hp
            if hasattr(hp, "prewarm_cards"):
                w = max(960, int(self.winfo_width() or APP_WIDTH)) - 64
                h = max(554, int(self.body_container.winfo_height() or (APP_HEIGHT - 46)))
                hp.prewarm_cards(w, h)
        except Exception:
            pass

    def set_sidebar_visible(self, visible: bool):
        """Exibe ou oculta o menu lateral mantendo o cabeçalho superior intacto."""
        try:
            if visible:
                if hasattr(self, "content_area"):
                    self.content_area.place(x=64, y=0, relwidth=1.0, width=-64, relheight=1.0)
                if hasattr(self, "sidebar_spacer"):
                    self.sidebar_spacer.place(x=0, y=0, width=64, relheight=1.0)
                if hasattr(self, "sidebar"):
                    self.sidebar.place(x=0, y=0, relheight=1.0)
                    self.sidebar.lift()
            else:
                if hasattr(self, "sidebar") and self.sidebar:
                    self.sidebar.place_forget()
                if hasattr(self, "sidebar_spacer") and self.sidebar_spacer:
                    self.sidebar_spacer.place_forget()
                if hasattr(self, "content_area"):
                    self.content_area.place(x=0, y=0, relwidth=1.0, width=0, relheight=1.0)
        except Exception:
            pass

    def _get_page(self, page_id: str) -> ctk.CTkFrame:
        """Retorna ou cria a página solicitada (lazy loading)."""
        if page_id in ("sangria", "reforco", "historico_gaveta"):
            target_id = "gaveta"
        elif page_id in (
            "admin_produtos", "admin_cupons", "admin_compras",
            "admin_clientes", "admin_resumo_clientes", "admin_extrato_pagamentos",
            "admin_relatorios", "admin_financas", "admin_carteira", "admin_contador",
            "admin_usuarios", "admin_pdvs", "admin_historico_login",
        ):
            target_id = "area_admin"
        else:
            target_id = page_id
        if target_id not in self._pages:
            page = self._create_page(target_id, skip_admin_init=(target_id == "area_admin" and page_id in (
                "admin_produtos", "admin_cupons", "admin_compras", "admin_clientes",
                "admin_resumo_clientes", "admin_extrato_pagamentos", "admin_relatorios", "admin_financas", "admin_carteira", "admin_contador",
                "admin_usuarios", "admin_pdvs", "admin_historico_login",
            )))
            page.place(x=0, y=0, relwidth=1.0, relheight=1.0, in_=self.content_area)
            self._pages[target_id] = page
        return self._pages[target_id]

    def _create_page(self, page_id: str, skip_admin_init: bool = False) -> ctk.CTkFrame:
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
            "notificacoes":     "Notificações e Lembretes",
            "suporte":          "Central de Suporte Técnico",
            "atalhos":          "Guia de Atalhos Rápidos",
            "area_admin":       "Área Administrativa",
            "produtos":         "Produtos & Estoque",
            "vendas":           "Histórico de Vendas",
            "clientes":         "Gestão de Clientes",
            "relatorio":        "Relatórios Financeiros",
        }
        if page_id == "home":
            from pages.home import HomePage
            page = HomePage(self.content_area, navigate_callback=self.navigate)
            if hasattr(self, "active_vendedor") and self.active_vendedor and hasattr(page, "set_vendedor"):
                page.set_vendedor(self.active_vendedor["nome"])
            if hasattr(self, "active_cliente") and self.active_cliente and hasattr(page, "set_cliente"):
                page.set_cliente(self.active_cliente["nome"])
            return page
        if page_id in ("caixa", "balcao"):
            from pages.caixa import CaixaPage
            page = CaixaPage(self.content_area, navigate_callback=self.navigate, app=self)
            if hasattr(self, "active_vendedor") and self.active_vendedor and hasattr(page, "set_vendedor"):
                page.set_vendedor(self.active_vendedor["nome"])
            if hasattr(self, "active_cliente") and self.active_cliente and hasattr(page, "set_cliente"):
                page.set_cliente(self.active_cliente["nome"], cliente_id=self.active_cliente.get("id"))
            return page
        if page_id in ("gaveta", "sangria", "reforco", "historico_gaveta"):
            from pages.gaveta import GavetaPage
            page = GavetaPage(self.content_area, navigate_callback=self.navigate, app=self)
            if hasattr(self, "active_vendedor") and self.active_vendedor and hasattr(page, "set_vendedor"):
                page.set_vendedor(self.active_vendedor["nome"])
            return page
        if page_id == "atalhos":
            from pages.atalhos import AtalhosPage
            return AtalhosPage(self.content_area, navigate_callback=self.navigate)
        if page_id == "ultimas_vendas":
            from pages.ultimas_vendas import UltimasVendasPage
            return UltimasVendasPage(self.content_area, navigate_callback=self.navigate, app=self)
        if page_id in ("final_venda", "venda_finalizada", "final_balcao"):
            from pages.final_venda import FinalVendaPage
            return FinalVendaPage(self.content_area, navigate_callback=self.navigate, app=self)
        if page_id == "fechar_caixa":
            from pages.fechar_caixa import FecharCaixaPage
            return FecharCaixaPage(self.content_area, navigate_callback=self.navigate, app=self)
        if page_id == "fechamento_resumo":
            from pages.fechamento_resumo import FechamentoResumoPage
            page = FechamentoResumoPage(self.content_area, navigate_callback=self.navigate, app=self)
            return page
        if page_id == "cliente_cadastro":
            from pages.cliente_cadastro import ClienteCadastroPage
            return ClienteCadastroPage(
                self.content_area,
                navigate_callback=self.navigate,
                on_cliente_saved=self._on_cliente_saved,
                on_cliente_deleted=self._on_cliente_deleted,
            )
        if page_id == "config":
            from pages.configuracoes import ConfiguracoesPage
            return ConfiguracoesPage(self.content_area, navigate_callback=self.navigate, app=self)
        if page_id == "notificacoes":
            from pages.notificacoes import NotificacoesPage
            return NotificacoesPage(self.content_area, navigate_callback=self.navigate, app=self)
        if page_id == "suporte":
            from pages.suporte import SuportePage
            return SuportePage(self.content_area, navigate_callback=self.navigate, app=self)
        if page_id == "area_admin":
            from pages.area_admin import AreaAdminPage
            init_it = None if skip_admin_init else "produtos"
            return AreaAdminPage(self.content_area, navigate_callback=self.navigate, app=self, initial_item=init_it)
        from pages.placeholder import PlaceholderPage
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
        from pages.fechamento_resumo import FechamentoResumoPage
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

    def _get_top_modal_window(self):
        """Retorna o modal/scrim Toplevel mais alto atualmente aberto no PDV, ou None."""
        for attr in ("_clientes_popup", "_vendedores_popup"):
            mod = getattr(self, attr, None)
            if mod is not None:
                top_m = getattr(mod, "top", None)
                sc_m = getattr(mod, "_scrim", None)
                for w in (top_m, sc_m):
                    try:
                        if w is not None and w.winfo_exists():
                            return w
                    except Exception:
                        pass
        cur_p = getattr(self, "_current_page", None)
        if cur_p is not None:
            for attr in ("_active_modal", "_active_scrim", "_edit_popup", "_cfg_popup", "_qty_popup", "_obs_popup", "_abandon_popup", "_pagto_popup", "_disc_popup"):
                w = getattr(cur_p, attr, None)
                try:
                    if w is not None and w.winfo_exists():
                        return w
                except Exception:
                    pass
        return None

    def show_toast(self, message: str = "Em breve!", duration_ms: int = 3500):
        """Exibe notificação toast estilo ConnectPlug no canto inferior direito, inclusive acima de modais abertos."""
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

        top_modal = self._get_top_modal_window()
        if top_modal is not None:
            self.update_idletasks()
            rx, ry = self.winfo_rootx(), self.winfo_rooty()
            rw, rh = max(400, self.winfo_width()), max(300, self.winfo_height())
            toast_host = tk.Toplevel(self)
            toast_host.withdraw()
            toast_host.overrideredirect(True)
            toast_host.configure(bg="#4CAF50")
            tx = max(0, rx + rw - 20 - toast_w)
            ty = max(0, ry + rh - 20 - toast_h)
            toast_host.geometry(f"{toast_w}x{toast_h}+{tx}+{ty}")
            self._toast_frame = toast_host
            toast = tk.Frame(
                toast_host,
                bg="#4CAF50",
                bd=0,
                highlightthickness=0,
                height=toast_h,
                width=toast_w,
                cursor="arrow",
            )
            toast.pack(fill="both", expand=True)
            toast.pack_propagate(False)
        else:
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

        if top_modal is not None:
            toast_host.update_idletasks()
            toast_host.deiconify()
            try:
                from pages.area_admin import _set_win32_owner
                _set_win32_owner(toast_host, self)
            except Exception:
                pass
            toast_host.lift(top_modal)
        else:
            # Posicionamento no canto inferior direito
            toast.place(relx=1.0, rely=1.0, x=-20, y=-20, anchor="se")
            toast.lift()

        self._toast_timer = self.after(duration_ms, _dismiss)

    _PAGE_PERMISSIONS = {
        "balcao":                   "balcao",
        "caixa":                    "balcao",
        "ultimas_vendas":           "ultimas_vendas",
        "sangria":                  "gaveta",
        "reforco":                  "gaveta",
        "historico_gaveta":         "gaveta",
        "fechar_caixa":             "fechar_caixa",
        "fechamento_resumo":        "fechar_caixa",
        "admin_clientes":           "clientes_admin",
        "admin_resumo_clientes":    "clientes_admin",
        "admin_extrato_pagamentos": "clientes_admin",
        "cliente_cadastro":         "clientes_admin",
        "admin_produtos":           "produtos_admin",
        "admin_cupons":             "produtos_admin",
        "admin_compras":            "produtos_admin",
        "admin_relatorios":         "gestao_relatorios",
        "admin_financas":           "gestao_relatorios",
        "admin_carteira":           "gestao_relatorios",
        "admin_contador":           "gestao_relatorios",
        "admin_usuarios":           "administracao",
        "admin_pdvs":               "administracao",
        "admin_historico_login":    "administracao",
        "config":                   "configuracoes",
        "atalhos":                  "configuracoes",
    }

    def current_user_has_permission(self, perm_key: str) -> bool:
        """Verifica se o usuário autenticado possui a permissão informada."""
        try:
            from data.vendedores_db import user_has_permission
            return user_has_permission(getattr(self, "_logged_in_user", None), perm_key)
        except Exception:
            return True

    def navigate(self, page_id: str):
        """Navega para a página indicada ou abre modal se aplicável."""
        if page_id in ("delivery", "pedidos_delivery"):
            self.show_toast("Em breve!")
            return
        if page_id == "clientes":
            self._close_active_overlays()
            self.open_clientes_popup()
            return
        if page_id == "vendedor":
            self._close_active_overlays()
            self.open_vendedores_popup()
            return
        if page_id == "gaveta":
            self._close_active_overlays()
            if hasattr(self, "sidebar") and self.sidebar:
                self.sidebar.toggle_gaveta()
            return
        if page_id == "area_admin":
            self._close_active_overlays()
            if hasattr(self, "sidebar") and self.sidebar:
                self.sidebar.toggle_admin()
            return

        req_perm = self._PAGE_PERMISSIONS.get(page_id)
        if req_perm and not self.current_user_has_permission(req_perm):
            if hasattr(self, "sidebar") and self.sidebar:
                self.sidebar.set_active(getattr(self, "_current_page_id", "home"))
            self.show_toast("Sem permissão para acessar esta área.")
            return

        # Exibe o menu lateral nas páginas padrão e oculta na tela de Venda Finalizada
        self.set_sidebar_visible(page_id not in ("final_venda", "venda_finalizada", "final_balcao"))

        admin_subpages = (
            "admin_produtos", "admin_cupons", "admin_compras",
            "admin_clientes", "admin_resumo_clientes", "admin_extrato_pagamentos",
            "admin_relatorios", "admin_financas", "admin_carteira", "admin_contador",
            "admin_usuarios", "admin_pdvs", "admin_historico_login",
        )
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
        rz_hwnd = freeze_redraw(getattr(self, "content_area", None))
        try:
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
            if page_id in ("fechar_caixa", "atalhos", "config", "suporte", "notificacoes") and hasattr(page, "set_return_to"):
                ret = "balcao" if getattr(self, "_previous_page_id", "home") in ("balcao", "caixa") else "home"
                page.set_return_to(ret)
            if page_id == "config" and hasattr(page, "refresh_info"):
                page.refresh_info()
            if page_id == "notificacoes" and hasattr(page, "refresh_data"):
                page.refresh_data()
            if page_id == "suporte" and hasattr(page, "refresh_data"):
                page.refresh_data()
            if page_id == "fechar_caixa" and hasattr(page, "refresh_caixa_nome"):
                page.refresh_caixa_nome()
            if page_id == "ultimas_vendas" and hasattr(page, "refresh_vendas"):
                page.refresh_vendas()
            if page_id in ("balcao", "caixa") and hasattr(page, "sync_cupons_and_grid"):
                page.sync_cupons_and_grid()
            if page_id == "area_admin" and getattr(page, "_active_item", None) == "historico_cliente" and getattr(page, "_historico_view", None):
                page._historico_view.refresh_data()

            page.place(x=0, y=0, relwidth=1.0, relheight=1.0, in_=self.content_area)
            self._current_page = page
            self.update()
        finally:
            thaw_redraw(rz_hwnd)

        self.sidebar.set_active(page_id)
        if page_id != "notificacoes":
            self._schedule_notif_badge_refresh(120)
        try:
            page.focus_set()
        except Exception:
            pass
        if page_id == "home":
            if hasattr(self, "active_vendedor") and self.active_vendedor and hasattr(page, "set_vendedor"):
                page.set_vendedor(self.active_vendedor["nome"])
            if hasattr(self, "active_cliente") and self.active_cliente and hasattr(page, "set_cliente"):
                page.set_cliente(self.active_cliente["nome"])
            try:
                if "balcao" not in self._pages and "caixa" not in self._pages:
                    self.after(750, self._prewarm_balcao)
                elif "area_admin" not in self._pages:
                    self.after(950, self._prewarm_relatorios)
                else:
                    self.after(950, self._prewarm_financas)
            except Exception:
                pass

    def open_clientes_popup(self):
        """Abre o modal de seleção/busca de Clientes com visual ConnectPlug (apenas na página Home)."""
        home_page = self._pages.get("home")
        if self._current_page is None or self._current_page is not home_page:
            return
        self._close_active_overlays()
        from components.clientes_popup import ClientesPopup
        self._clientes_popup = ClientesPopup(
            self,
            on_select=self._on_cliente_selected,
            on_novo=lambda: self.open_cliente_cadastro(None),
            on_edit=lambda c: self.open_cliente_cadastro(c),
            on_close=lambda: setattr(self, "_clientes_popup", None),
        )

    def _is_idle_for_prewarm(self) -> bool:
        """Evita pré-carregamentos pesados durante animações, menu aberto ou popups ativos."""
        try:
            if not self.winfo_exists():
                return False
            if getattr(self, "_current_page_id", "home") != "home":
                return False
            sb = getattr(self, "sidebar", None)
            if sb is not None and (getattr(sb, "_animating", False) or getattr(sb, "_is_expanded", False)):
                return False
            if self._has_active_overlay():
                return False
            return True
        except Exception:
            return False

    def _prewarm_balcao(self):
        """Pré-carrega o Balcão (PDV) em segundo plano enquanto a Home está ociosa."""
        try:
            if not self.winfo_exists():
                return
            if not self._is_idle_for_prewarm():
                if "balcao" not in self._pages and "caixa" not in self._pages:
                    self.after(700, self._prewarm_balcao)
                return
            if "balcao" not in self._pages and "caixa" not in self._pages and hasattr(self, "content_area"):
                self._pages["balcao"] = self._create_page("balcao")
            if "area_admin" not in self._pages:
                self.after(700, self._prewarm_relatorios)
            else:
                self.after(700, self._prewarm_financas)
        except Exception:
            pass

    def _prewarm_relatorios(self):
        """Pré-carrega a tela de Relatórios em segundo plano apenas quando a Home estiver ociosa."""
        try:
            if not self.winfo_exists():
                return
            if not self._is_idle_for_prewarm():
                if "area_admin" not in self._pages:
                    self.after(900, self._prewarm_relatorios)
                return
            if "area_admin" not in self._pages and hasattr(self, "content_area"):
                from pages.area_admin import AreaAdminPage
                self._pages["area_admin"] = AreaAdminPage(
                    self.content_area, navigate_callback=self.navigate, app=self, initial_item="relatorios",
                )
            self.after(650, self._prewarm_financas)
        except Exception:
            pass

    def _prewarm_financas(self):
        """Pré-carrega a subpágina Finanças em segundo plano apenas quando a Home estiver ociosa."""
        try:
            if not self.winfo_exists():
                return
            adm = self._pages.get("area_admin")
            if adm is None or not adm.winfo_exists():
                return
            if getattr(adm, "_cached_financas_view", None) is not None:
                return
            if not self._is_idle_for_prewarm():
                self.after(900, self._prewarm_financas)
                return
            if hasattr(adm, "prewarm_financas"):
                adm.prewarm_financas()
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
        elif (self._current_page is not None and self._current_page is admin_page) or getattr(self, "_current_page_id", None) in ("area_admin", "admin_produtos", "admin_cupons", "admin_compras", "admin_clientes", "admin_resumo_clientes", "admin_extrato_pagamentos", "admin_relatorios", "admin_financas", "admin_carteira", "admin_contador", "admin_usuarios", "admin_pdvs", "admin_historico_login"):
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

    def _on_cliente_deleted(self, cliente_id):
        """Atualiza cliente ativo e lista administrativa após exclusão de cliente."""
        if hasattr(self, "active_cliente") and self.active_cliente and self.active_cliente.get("id") == cliente_id:
            self.active_cliente = None
            home_page = self._pages.get("home")
            if home_page and hasattr(home_page, "set_cliente"):
                home_page.set_cliente("CONSUMIDOR FINAL - PADRÃO")
            for pid in ("balcao", "caixa"):
                caixa_page = self._pages.get(pid)
                if caixa_page and hasattr(caixa_page, "set_cliente"):
                    caixa_page.set_cliente("CONSUMIDOR FINAL - PADRÃO")
        admin_page = self._pages.get("area_admin")
        if admin_page is not None:
            if getattr(admin_page, "_cli_selected_id", None) == cliente_id:
                admin_page._cli_selected_id = None
            if getattr(admin_page, "_active_item", None) == "clientes":
                admin_page.refresh_data()

    def _on_cliente_selected(self, cliente: dict):
        """Atualiza o cliente ativo no sistema e reflete na tela inicial e no balcão."""
        self.active_cliente = cliente
        home_page = self._pages.get("home")
        if home_page and hasattr(home_page, "set_cliente"):
            home_page.set_cliente(cliente["nome"])
        for pid in ("balcao", "caixa"):
            caixa_page = self._pages.get(pid)
            if caixa_page and hasattr(caixa_page, "set_cliente"):
                caixa_page.set_cliente(cliente["nome"], cliente_id=cliente.get("id"))
        self.show_toast("Cliente selecionado!")

    def open_vendedores_popup(self):
        """Abre o modal de seleção/busca de Vendedores com visual ConnectPlug (apenas na página Home)."""
        home_page = self._pages.get("home")
        if self._current_page is None or self._current_page is not home_page:
            return
        self._close_active_overlays()
        from components.vendedores_popup import VendedoresPopup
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

    def _check_for_updates(self, retry: bool = True):
        """Verifica atualizações em background sem travar a UI."""
        from updater import check_update_async, get_last_update_error

        def _on_result(update_info):
            if update_info:
                from components.update_dialog import UpdateDialog
                self.after(0, lambda: UpdateDialog(self, update_info))
            elif retry and get_last_update_error():
                try:
                    self.after(20000, lambda: self.winfo_exists() and self._check_for_updates(retry=False))
                except Exception:
                    pass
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
