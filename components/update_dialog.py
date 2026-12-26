"""
PDV - Ponto de Venda
Componente: Diálogo de atualização disponível (Padronizado)
"""

import threading
import customtkinter as ctk
from config import COLORS
from fonts import get_font
from components.ui import PrimaryButton, SecondaryButton, StatusPill


class UpdateDialog(ctk.CTkToplevel):
    """Janela de notificação de nova versão disponível com o Design System oficial."""

    def __init__(self, parent, update_info: dict):
        super().__init__(parent)
        self.update_info = update_info
        self.title("Atualização Disponível")
        self.geometry("460x280")
        self.resizable(False, False)
        self._build()
        self._center(parent)
        try:
            from components.ui_primitives import _set_win32_owner
            _set_win32_owner(self, parent)
        except Exception:
            pass
        try:
            self.lift(parent)
            self.attributes("-topmost", True)
            self.after(200, lambda: self.winfo_exists() and self.attributes("-topmost", False))
        except Exception:
            pass
        try:
            self.grab_set()
            self.focus_force()
        except Exception:
            pass

    def _center(self, parent):
        self.update_idletasks()
        try:
            px_0 = int(parent.winfo_rootx() or parent.winfo_x() or 0)
            py_0 = int(parent.winfo_rooty() or parent.winfo_y() or 0)
            pw = max(480, int(parent.winfo_width() or self.winfo_screenwidth()))
            ph = max(320, int(parent.winfo_height() or self.winfo_screenheight()))
            px = max(12, px_0 + (pw - 460) // 2)
            py = max(12, py_0 + (ph - 280) // 2)
        except Exception:
            px = max(12, (self.winfo_screenwidth() - 460) // 2)
            py = max(12, (self.winfo_screenheight() - 280) // 2)
        self.geometry(f"460x280+{px}+{py}")

    def _build(self):
        self.configure(fg_color=COLORS["card_bg"])

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=28, pady=24)

        # Header com Pill
        StatusPill(content, text="Nova Versão", status="info", icon="🔄").pack(anchor="w", pady=(0, 10))

        ctk.CTkLabel(
            content,
            text="Atualização Disponível!",
            font=get_font("subtitle"),
            text_color=COLORS["text_primary"],
        ).pack(anchor="w")

        ctk.CTkLabel(
            content,
            text=f"A versão v{self.update_info['version']} já está pronta para instalação.",
            font=get_font("body"),
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", pady=(4, 16))

        # Barra de progresso (oculta inicialmente)
        self.progress_bar = ctk.CTkProgressBar(
            content,
            width=400,
            progress_color=COLORS["primary"],
            fg_color=COLORS["selected_bg"],
        )
        self.progress_bar.set(0)

        self.status_label = ctk.CTkLabel(
            content,
            text="",
            font=get_font("caption"),
            text_color=COLORS["text_secondary"],
        )

        # Botões
        btn_frame = ctk.CTkFrame(content, fg_color="transparent")
        btn_frame.pack(side="bottom", fill="x", pady=(12, 0))

        self.later_btn = SecondaryButton(
            btn_frame,
            text="Agora não",
            width=130,
            command=self.destroy,
        )
        self.later_btn.pack(side="right", padx=(10, 0))

        self.update_btn = PrimaryButton(
            btn_frame,
            text="Atualizar Agora",
            width=160,
            command=self._start_update,
        )
        self.update_btn.pack(side="right")

    def _start_update(self):
        """Inicia o download em background e mostra progresso."""
        self.later_btn.configure(state="disabled")
        self.update_btn.configure(state="disabled", text="Baixando...")

        self.status_label.pack(pady=(6, 2))
        self.progress_bar.pack(pady=(0, 8))
        self.progress_bar.configure(mode="indeterminate")
        self.progress_bar.start()

        def _on_progress(percent):
            if not self.winfo_exists():
                return
            self.progress_bar.configure(mode="determinate")
            self.progress_bar.stop()
            self.progress_bar.set(percent / 100)
            self.status_label.configure(text=f"Baixando nova versão... {percent}%")

        def _run():
            try:
                from updater import download_and_install
                download_and_install(
                    self.update_info["download_url"],
                    on_progress=lambda p: self.winfo_exists() and self.after(0, _on_progress, p),
                )
            except Exception as e:
                if self.winfo_exists():
                    self.after(0, self._show_error, str(e))

        threading.Thread(target=_run, daemon=True).start()

    def _show_error(self, msg):
        if not self.winfo_exists():
            return
        self.progress_bar.stop()
        self.status_label.configure(
            text=f"Erro no download: {msg}", text_color=COLORS["status_danger"]
        )
        self.later_btn.configure(state="normal")
        self.update_btn.configure(state="normal", text="Tentar novamente")
