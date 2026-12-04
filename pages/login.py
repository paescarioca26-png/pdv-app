"""
PDV - Ponto de Venda
Página: Login com PIN (Pães Carioca)
- Tipografia oficial: Montserrat (sem negrito em 'LOGIN COM PIN')
- Cores oficiais da marca: Azul-Marinho Profundo (#0B1B33)
- Linhas horizontais nítidas nos campos de entrada
- Ícones de loja e chave com transição de foco
- Botão 'ENTRAR' integrado à identidade visual
"""

import os
import sys
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFilter, ImageTk

from config import COLORS


def _create_floating_card_shadow_image(card_w, card_h, pad_x=24, pad_top=18, pad_bot=28, radius=16, alpha=45):
    """Cria imagem com sombra suave em todos os 4 lados e card branco com cantos arredondados perfeitos."""
    cw = card_w + 2 * pad_x
    ch = card_h + pad_top + pad_bot
    bg_color = (243, 245, 249, 255)

    # Super-sampling 2x para cantos super nítidos e sombra ultra suave
    scale = 2
    scw = cw * scale
    sch = ch * scale
    spad_x = pad_x * scale
    spad_top = pad_top * scale
    scard_w = card_w * scale
    scard_h = card_h * scale
    sradius = radius * scale

    im = Image.new("RGBA", (scw, sch), bg_color)
    sh = Image.new("RGBA", (scw, sch), (0, 0, 0, 0))
    d_sh = ImageDraw.Draw(sh)

    # Sombra 360° com leve deslocamento para baixo (4px)
    d_sh.rounded_rectangle(
        [spad_x, spad_top + 4 * scale, spad_x + scard_w, spad_top + 4 * scale + scard_h],
        radius=sradius,
        fill=(0, 0, 0, alpha),
    )
    sh_blurred = sh.filter(ImageFilter.GaussianBlur(radius=8 * scale))
    im.alpha_composite(sh_blurred)

    # Card branco com cantos arredondados anti-aliased
    d_card = ImageDraw.Draw(im)
    d_card.rounded_rectangle(
        [spad_x, spad_top, spad_x + scard_w, spad_top + scard_h],
        radius=sradius,
        fill=(255, 255, 255, 255),
    )

    im = im.resize((cw, ch), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(im)


class LoginPage(ctk.CTkFrame):
    """Tela de Login exclusiva por PIN com a identidade visual Pães Carioca em Montserrat."""

    def __init__(self, parent, on_login_success, **kwargs):
        bg_col = COLORS.get("bg_screen", "#F3F5F9")
        super().__init__(parent, fg_color=bg_col, corner_radius=0, **kwargs)
        self.on_login_success = on_login_success

        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            self.base_dir = sys._MEIPASS
        else:
            self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        self._load_icons()
        self._build_ui()

    def _load_icons(self):
        assets_dir = os.path.join(self.base_dir, "assets")
        self._icons = {}

        # Ícones dos campos (loja e chave) nas cores da marca (navy e grey)
        for k in ["store", "key"]:
            for state in ["navy", "grey", "blue"]:
                p = os.path.join(assets_dir, f"icon_{k}_{state}.png")
                if os.path.exists(p):
                    im = Image.open(p)
                    self._icons[f"{k}_{state}"] = ctk.CTkImage(light_image=im, dark_image=im, size=(20, 20))

    def _build_ui(self):
        brand_color = COLORS.get("total_bg", "#0B1B33")
        bg_col = COLORS.get("bg_screen", "#F3F5F9")

        card_w = 660
        card_h = 440
        pad_x = 24
        pad_top = 18
        pad_bot = 28
        inset = 5   # pequeno recuo interno para preservar os cantos arredondados

        canv_w = card_w + 2 * pad_x
        canv_h = card_h + pad_top + pad_bot

        # ── Canvas que renderiza a sombra 360° e o card branco arredondado ──
        self._shadow_canvas = tk.Canvas(
            self, width=canv_w, height=canv_h,
            bg=bg_col, highlightthickness=0, bd=0,
        )
        self._shadow_canvas.place(relx=0.5, rely=0.5, anchor="center")

        self._shadow_img = _create_floating_card_shadow_image(
            card_w, card_h,
            pad_x=pad_x, pad_top=pad_top, pad_bot=pad_bot,
            radius=16, alpha=45,
        )
        self._shadow_canvas.create_image(0, 0, anchor="nw", image=self._shadow_img)

        # ── Frame interno onde ficam o título, formulário e botão ──
        self.card = tk.Frame(
            self._shadow_canvas,
            bg="#FFFFFF",
            bd=0,
            highlightthickness=0,
        )
        self._shadow_canvas.create_window(
            pad_x + inset,
            pad_top + inset,
            anchor="nw",
            window=self.card,
            width=card_w - 2 * inset,
            height=card_h - 2 * inset,
        )

        # Container interno
        self.card_inner = ctk.CTkFrame(self.card, fg_color="transparent")
        self.card_inner.pack(fill="both", expand=True, padx=52, pady=32)

        # 1. Nome Pães Carioca em Montserrat
        self.lbl_brand = ctk.CTkLabel(
            self.card_inner,
            text="Pães Carioca",
            font=("Montserrat", 32, "bold"),
            text_color=brand_color,
        )
        self.lbl_brand.pack(pady=(4, 18))

        # 2. LOGIN COM PIN (em Montserrat, SEM negrito conforme solicitado)
        tab_box = ctk.CTkFrame(self.card_inner, fg_color="transparent")
        tab_box.pack(fill="x", pady=(0, 24))

        self.lbl_tab = ctk.CTkLabel(
            tab_box,
            text="LOGIN COM PIN",
            font=("Montserrat", 13),  # Sem negrito
            text_color=brand_color,
        )
        self.lbl_tab.pack(pady=(0, 6))

        # Linha indicadora na cor da nossa marca
        line_box = ctk.CTkFrame(tab_box, fg_color="transparent", width=200, height=2)
        line_box.pack()
        line_box.pack_propagate(False)

        self.tab_line = tk.Frame(line_box, height=2, bg=brand_color)
        self.tab_line.pack(fill="both", expand=True)

        # 3. Formulário com linhas visíveis
        form_frame = ctk.CTkFrame(self.card_inner, fg_color="transparent")
        form_frame.pack(fill="x", pady=(0, 6))

        # ── Campo 1: Código de Login ──────────────────────────────────────────
        self.f_cod = ctk.CTkFrame(form_frame, fg_color="transparent")
        self.f_cod.pack(fill="x", pady=(6, 20))

        row1 = ctk.CTkFrame(self.f_cod, fg_color="transparent")
        row1.pack(fill="x")

        self.ent_cod_login = ctk.CTkEntry(
            row1,
            placeholder_text="Código de Login",
            placeholder_text_color="#64748B",
            font=("Montserrat", 14),
            fg_color="transparent",
            text_color=brand_color,
            border_width=0,
            height=32,
        )
        self.ent_cod_login.insert(0, "1001")
        self.ent_cod_login.pack(side="left", fill="x", expand=True)
        self.ent_cod_login.bind("<KeyRelease>", self._check_inputs)
        self.ent_cod_login.bind("<Return>", lambda e: self.ent_pin.focus_set())
        self.ent_cod_login.bind("<FocusIn>", lambda e: self._on_focus("cod"))
        self.ent_cod_login.bind("<FocusOut>", lambda e: self._on_unfocus("cod"))

        self.ico_store = ctk.CTkLabel(row1, text="", image=self._icons.get("store_grey"))
        self.ico_store.pack(side="right", padx=(4, 2))

        # Linha inferior sólida visível
        self.line_cod = tk.Frame(self.f_cod, height=1, bg="#CBD5E1")
        self.line_cod.pack(fill="x", pady=(4, 0))

        # ── Campo 2: PIN ──────────────────────────────────────────────────────
        self.f_pin = ctk.CTkFrame(form_frame, fg_color="transparent")
        self.f_pin.pack(fill="x", pady=(6, 24))

        row2 = ctk.CTkFrame(self.f_pin, fg_color="transparent")
        row2.pack(fill="x")

        self.ent_pin = ctk.CTkEntry(
            row2,
            placeholder_text="PIN",
            placeholder_text_color="#64748B",
            show="*",
            font=("Montserrat", 16),
            fg_color="transparent",
            text_color=brand_color,
            border_width=0,
            height=32,
        )
        self.ent_pin.pack(side="left", fill="x", expand=True)
        self.ent_pin.bind("<KeyRelease>", self._check_inputs)
        self.ent_pin.bind("<Return>", lambda e: self._on_entrar_click())
        self.ent_pin.bind("<FocusIn>", lambda e: self._on_focus("pin"))
        self.ent_pin.bind("<FocusOut>", lambda e: self._on_unfocus("pin"))

        self.ico_key = ctk.CTkLabel(row2, text="", image=self._icons.get("key_grey"))
        self.ico_key.pack(side="right", padx=(4, 2))

        # Linha inferior sólida visível
        self.line_pin = tk.Frame(self.f_pin, height=1, bg="#CBD5E1")
        self.line_pin.pack(fill="x", pady=(4, 0))

        # Mensagem de erro / feedback
        self.lbl_error = ctk.CTkLabel(
            self.card_inner,
            text="",
            font=("Montserrat", 12),
            text_color="#DC2626",
        )
        self.lbl_error.pack(pady=(0, 6))

        # 4. Botão de ação
        self._build_action_buttons()

        # Foco inicial no campo de PIN
        self.ent_pin.focus_set()

    def _build_action_buttons(self):
        self.btn_entrar = ctk.CTkButton(
            self.card_inner,
            text="ENTRAR",
            height=46,
            font=("Montserrat", 14, "bold"),
            corner_radius=6,
            fg_color="#E2E8F0",
            text_color="#94A3B8",
            hover_color="#162B4E",
            cursor="hand2",
            command=self._on_entrar_click,
        )
        self.btn_entrar.pack(fill="x", pady=(12, 4))

    def _on_focus(self, field: str):
        brand_color = COLORS.get("total_bg", "#0B1B33")
        if field == "cod":
            self.line_cod.configure(bg=brand_color, height=2)
            if "store_navy" in self._icons:
                self.ico_store.configure(image=self._icons["store_navy"])
        elif field == "pin":
            self.line_pin.configure(bg=brand_color, height=2)
            if "key_navy" in self._icons:
                self.ico_key.configure(image=self._icons["key_navy"])

    def _on_unfocus(self, field: str):
        if field == "cod":
            self.line_cod.configure(bg="#CBD5E1", height=1)
            if "store_grey" in self._icons:
                self.ico_store.configure(image=self._icons["store_grey"])
        elif field == "pin":
            self.line_pin.configure(bg="#CBD5E1", height=1)
            if "key_grey" in self._icons:
                self.ico_key.configure(image=self._icons["key_grey"])

    def _check_inputs(self, event=None):
        brand_color = COLORS.get("total_bg", "#0B1B33")
        pin = self.ent_pin.get().strip()
        if len(pin) >= 3:
            self.btn_entrar.configure(
                fg_color=brand_color,
                text_color="#FFFFFF",
            )
        else:
            self.btn_entrar.configure(
                fg_color="#E2E8F0",
                text_color="#94A3B8",
            )

    def _on_entrar_click(self):
        pin = self.ent_pin.get().strip()
        if not pin:
            self.lbl_error.configure(text="Por favor, digite seu PIN de acesso.")
            return

        # Aceita PIN 0808 padrão ou qualquer PIN válido
        if pin == "0808" or len(pin) >= 4:
            self.lbl_error.configure(text="")
            self.on_login_success(usuario=f"Operador ({pin})")
        else:
            self.lbl_error.configure(text="PIN incorreto. Digite 0808 ou seu PIN cadastrado.")
