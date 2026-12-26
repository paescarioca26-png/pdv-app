"""
PDV - Ponto de Venda
Página: Venda Finalizada com Sucesso
Design limpo centralizado sobre o fundo creme (#F6F4ED):
- Ícone circular verde claro com check + título "Venda finalizada com sucesso!"
- Subtítulo "Venda #0001 • DD/MM/AAAA, HH:MM"
- Resumo detalhado (Cliente, Total da venda, Desconto, Valor recebido e Troco)
- Botões: INÍCIO (HOME) em verde escuro, BALCÃO (B) em azul e GERAR NOTA (F6) em creme com borda
- Atalhos: Home, B, F6, Enter e Esc
"""

import datetime
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk


PAGE_BG = "#F6F4ED"
LINE_BD = "#E2DDD3"
TEXT_DARK = "#0F172A"
TEXT_MUTED = "#64748B"


def _get_font(size, weight="normal"):
    """Retorna fonte do sistema com tamanho negativo em pixels quando float."""
    if isinstance(size, float):
        size = -int(round(size * 96 / 72))
    try:
        import tkinter.font as tkfont
        families = set(tkfont.families())
        for f in ("Roboto", "Segoe UI", "Inter", "Montserrat"):
            if f in families:
                return (f, size, weight) if weight != "normal" else (f, size)
    except Exception:
        pass
    return ("Segoe UI", size, weight) if weight != "normal" else ("Segoe UI", size)


def _hex_to_rgba(hex_str: str, alpha: int = 255):
    h = hex_str.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def _make_check_circle_icon(size=(34, 34), bg_hex=PAGE_BG):
    """Ícone circular verde suave com borda esmeralda e check escuro anti-aliased."""
    scale = 4
    W, H = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (W, H), _hex_to_rgba(bg_hex))
    d = ImageDraw.Draw(im)
    pad = int(1.5 * scale)
    d.ellipse(
        [pad, pad, W - 1 - pad, H - 1 - pad],
        fill=(232, 245, 236, 255),
        outline=(116, 198, 157, 255),
        width=max(4, int(1.4 * scale)),
    )
    pts = [
        (W * 0.30, H * 0.52),
        (W * 0.44, H * 0.65),
        (W * 0.70, H * 0.36),
    ]
    d.line(pts, fill=(27, 67, 50, 255), width=max(5, int(2.1 * scale)), joint="curve")
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS))


def _make_pill_img(w: int, h: int, r: int, fill_hex: str, border_hex: str, parent_bg: str = PAGE_BG, border_px: float = 0.0, master=None):
    """Gera imagem arredondada anti-aliased 4x para botões pill."""
    sc = 4
    W, H = max(8, w * sc), max(8, h * sc)
    im = Image.new("RGBA", (W, H), _hex_to_rgba(parent_bg))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(
        [0, 0, W - 1, H - 1],
        radius=r * sc,
        fill=_hex_to_rgba(fill_hex),
        outline=_hex_to_rgba(border_hex) if border_px > 0 else None,
        width=max(1, int(round(border_px * sc))) if border_px > 0 else 0,
    )
    return ImageTk.PhotoImage(im.resize((w, h), Image.Resampling.LANCZOS), master=master)


def _fmt_brl(val: float) -> str:
    try:
        v = float(val or 0.0)
    except (ValueError, TypeError):
        v = 0.0
    return f"R$ {v:.2f}".replace(".", ",")


def _fmt_data_hora(raw_dt: str | None) -> str:
    if not raw_dt:
        return datetime.datetime.now().strftime("%d/%m/%Y, %H:%M")
    s = str(raw_dt).strip()
    for fmt in ("%d/%m/%Y, %H:%M", "%d/%m/%Y %H:%M", "%d/%m/%y %H:%M", "%d/%m/%y, %H:%M"):
        try:
            dt = datetime.datetime.strptime(s, fmt)
            return dt.strftime("%d/%m/%Y, %H:%M")
        except ValueError:
            pass
    return s


class FinalVendaPage(ctk.CTkFrame):
    """Página exibida após a finalização da venda."""

    def __init__(self, parent, navigate_callback=None, app=None, **kwargs):
        super().__init__(parent, fg_color=PAGE_BG, corner_radius=0, **kwargs)
        self._nav = navigate_callback or (lambda _: None)
        self._app = app
        self._sale_data = {}
        self._feedback_job = None
        self._pill_refs = []

        self._img_check = _make_check_circle_icon((44, 44), bg_hex=PAGE_BG)
        self._build_ui()

    def set_sale_data(self, sale_data: dict):
        """Preenche os dados reais da venda finalizada no resumo central."""
        self._sale_data = dict(sale_data or {})
        is_orc = bool(self._sale_data.get("orcamento"))

        if hasattr(self, "_lbl_title"):
            self._lbl_title.configure(
                text="Orçamento salvo com sucesso!" if is_orc else "Venda finalizada com sucesso!"
            )

        num = self._sale_data.get("numero")
        try:
            num_str = f"#{int(num):04d}" if num not in (None, "") else "#0001"
        except (ValueError, TypeError):
            num_str = f"#{num}"
        prefix = "Orçamento" if is_orc else "Venda"
        dt_str = _fmt_data_hora(self._sale_data.get("data_hora"))
        if hasattr(self, "_lbl_subtitle"):
            self._lbl_subtitle.configure(text=f"{prefix} {num_str} \u2022 {dt_str}")

        cli = str(self._sale_data.get("cliente") or "").strip()
        if not cli or cli.lower() == "consumidor final - padrão":
            cli = "Consumidor final"
        tot_liq = float(self._sale_data.get("total_liquido", self._sale_data.get("valor", 0.0)) or 0.0)
        tot_desc = float(self._sale_data.get("total_desconto", 0.0) or 0.0)
        tot_rec = float(self._sale_data.get("total_recebido", tot_liq) or 0.0)
        troco = float(self._sale_data.get("troco", 0.0) or 0.0)

        desc_txt = f"{_fmt_brl(0.0)} (Sem desconto)" if tot_desc <= 0.005 else _fmt_brl(tot_desc)

        if hasattr(self, "_val_labels"):
            self._val_labels["cliente"].configure(text=cli)
            self._val_labels["total"].configure(text=_fmt_brl(tot_liq))
            self._val_labels["desconto"].configure(text=desc_txt)
            self._val_labels["recebido"].configure(text=_fmt_brl(tot_rec))
            self._val_labels["troco"].configure(text=_fmt_brl(troco))

        if hasattr(self, "_lbl_feedback"):
            self._lbl_feedback.configure(text="")

    def _make_pill_button(
        self,
        parent,
        text: str,
        width: int,
        height: int,
        fill_hex: str,
        hover_hex: str,
        fg_hex: str,
        command,
        border_hex: str = "",
        border_px: float = 0.0,
        font_sz: float = 10.2,
    ):
        cv = tk.Canvas(parent, width=width, height=height, bg=PAGE_BG, bd=0, highlightthickness=0, cursor="hand2")
        im_n = _make_pill_img(width, height, 12, fill_hex, border_hex or fill_hex, PAGE_BG, border_px, master=cv)
        im_h = _make_pill_img(width, height, 12, hover_hex, border_hex or hover_hex, PAGE_BG, border_px, master=cv)
        cv._imgs = (im_n, im_h)
        self._pill_refs.append(cv._imgs)

        bg_id = cv.create_image(0, 0, image=im_n, anchor="nw")
        cv.create_text(width / 2.0, height / 2.0, text=text, font=_get_font(font_sz, "bold"), fill=fg_hex, anchor="center")

        cv.bind("<Enter>", lambda _e: cv.itemconfigure(bg_id, image=im_h))
        cv.bind("<Leave>", lambda _e: cv.itemconfigure(bg_id, image=im_n))
        cv.bind("<Button-1>", lambda _e: command())
        return cv

    def _build_ui(self):
        GRID_W = 580
        GAP = 14
        HALF_W = (GRID_W - GAP) // 2

        self._center_card = tk.Frame(self, bg=PAGE_BG, width=GRID_W)
        self._center_card.place(relx=0.5, rely=0.49, anchor="center")

        # 1. Cabeçalho (ícone circular + título + subtítulo)
        hdr = tk.Frame(self._center_card, bg=PAGE_BG)
        hdr.pack(fill="x", pady=(0, 20))

        hdr_row = tk.Frame(hdr, bg=PAGE_BG)
        hdr_row.pack(anchor="center")

        lbl_check = tk.Label(hdr_row, image=self._img_check, bg=PAGE_BG, bd=0)
        lbl_check.image = self._img_check
        lbl_check.pack(side="left", padx=(0, 14))

        self._lbl_title = tk.Label(
            hdr_row,
            text="Venda finalizada com sucesso!",
            font=_get_font(22.0, "bold"),
            fg=TEXT_DARK,
            bg=PAGE_BG,
            bd=0,
        )
        self._lbl_title.pack(side="left")

        now_str = datetime.datetime.now().strftime("%d/%m/%Y, %H:%M")
        self._lbl_subtitle = tk.Label(
            hdr,
            text=f"Venda #0001 \u2022 {now_str}",
            font=_get_font(11.2),
            fg=TEXT_MUTED,
            bg=PAGE_BG,
            bd=0,
        )
        self._lbl_subtitle.pack(anchor="center", pady=(10, 0))

        # Divisor 1
        tk.Frame(self._center_card, bg=LINE_BD, height=1).pack(fill="x", pady=(0, 18))

        # 2. Tabela de resumo da venda
        rows_frame = tk.Frame(self._center_card, bg=PAGE_BG, width=GRID_W)
        rows_frame.pack(fill="x")

        self._val_labels = {}
        summary_defs = [
            ("cliente", "Cliente", "Consumidor final"),
            ("total", "Total da venda", "R$ 0,00"),
            ("desconto", "Desconto", "R$ 0,00 (Sem desconto)"),
            ("recebido", "Valor recebido", "R$ 0,00"),
        ]
        for key, label_txt, init_val in summary_defs:
            row = tk.Frame(rows_frame, bg=PAGE_BG)
            row.pack(fill="x", pady=6)
            tk.Label(
                row, text=label_txt, font=_get_font(12.0),
                fg=TEXT_MUTED, bg=PAGE_BG, bd=0, anchor="w",
            ).pack(side="left")
            v_lbl = tk.Label(
                row, text=init_val, font=_get_font(12.4, "bold"),
                fg=TEXT_DARK, bg=PAGE_BG, bd=0, anchor="e",
            )
            v_lbl.pack(side="right")
            self._val_labels[key] = v_lbl

        # Divisor 2 antes do Troco
        tk.Frame(self._center_card, bg=LINE_BD, height=1).pack(fill="x", pady=(14, 14))

        row_troco = tk.Frame(self._center_card, bg=PAGE_BG)
        row_troco.pack(fill="x", pady=(0, 24))
        tk.Label(
            row_troco, text="Troco", font=_get_font(12.5),
            fg=TEXT_MUTED, bg=PAGE_BG, bd=0, anchor="w",
        ).pack(side="left")
        v_troco = tk.Label(
            row_troco, text="R$ 0,00", font=_get_font(14.5, "bold"),
            fg=TEXT_DARK, bg=PAGE_BG, bd=0, anchor="e",
        )
        v_troco.pack(side="right")
        self._val_labels["troco"] = v_troco

        # 3. Botões de ação
        btn_home = self._make_pill_button(
            self._center_card,
            text="INÍCIO (HOME)",
            width=GRID_W,
            height=54,
            fill_hex="#1B4332",
            hover_hex="#143527",
            fg_hex="#FFFFFF",
            command=self._on_home,
            font_sz=12.0,
        )
        btn_home.pack(pady=(0, GAP))

        row_actions = tk.Frame(self._center_card, bg=PAGE_BG, width=GRID_W, height=52)
        row_actions.pack(fill="x")
        row_actions.pack_propagate(False)

        btn_balcao = self._make_pill_button(
            row_actions,
            text="BALCÃO (B)",
            width=HALF_W,
            height=52,
            fill_hex="#1877F2",
            hover_hex="#1464CC",
            fg_hex="#FFFFFF",
            command=self._on_balcao,
            font_sz=11.5,
        )
        btn_balcao.pack(side="left")

        btn_nota = self._make_pill_button(
            row_actions,
            text="GERAR NOTA (F6)",
            width=HALF_W,
            height=52,
            fill_hex="#FAF8F4",
            hover_hex="#EFECE3",
            fg_hex=TEXT_DARK,
            border_hex="#D6D1C6",
            border_px=1.0,
            command=self._on_gerar_nota,
            font_sz=11.5,
        )
        btn_nota.pack(side="right")

        # Toast de feedback discreto abaixo
        self._lbl_feedback = tk.Label(
            self._center_card,
            text="",
            font=_get_font(11.0, "bold"),
            fg="#1B4332",
            bg=PAGE_BG,
            bd=0,
        )
        self._lbl_feedback.pack(pady=(16, 0))

    def _show_toast(self, text: str, is_success: bool = True):
        if self._app and hasattr(self._app, "show_toast"):
            self._app.show_toast(text)
            return
        if hasattr(self, "_feedback_job") and self._feedback_job:
            try:
                self.after_cancel(self._feedback_job)
            except Exception:
                pass
        fg_col = "#1B4332" if is_success else "#C62828"
        self._lbl_feedback.configure(text=text, fg=fg_col)
        self._feedback_job = self.after(
            3500,
            lambda: self._lbl_feedback.configure(text="") if self.winfo_exists() else None,
        )

    def _on_home(self):
        self._nav("home")

    def _on_balcao(self):
        self._nav("balcao")

    def _on_delivery(self):
        self._nav("delivery")

    def _on_gerar_nota(self):
        from components.notas_cupom import build_nota_from_venda, print_nota_html, show_nota_preview_modal
        from data.vendas_db import emitir_nota_fiscal, is_orcamento_record

        tipo_nota, dados = build_nota_from_venda(self._sale_data)
        cod = str(self._sale_data.get("codigo") or "")

        def _after_print():
            print_nota_html(tipo_nota, dados, open_browser=True)
            if cod and not is_orcamento_record(self._sale_data):
                emitir_nota_fiscal(cod)

        show_nota_preview_modal(
            self,
            tipo_nota,
            dados,
            app=self._app,
            on_print_fn=_after_print,
        )

    def _on_relatorio(self):
        self._show_toast("Relatório Gerencial impresso com sucesso!")

    def handle_key(self, combo: str, keysym: str, event=None) -> str:
        from data.atalhos_db import get_shortcut_keys, normalize_key_combo
        if combo == normalize_key_combo(get_shortcut_keys("final_balcao")) or keysym in ("b", "B"):
            self._on_balcao()
            return "break"
        if combo == normalize_key_combo(get_shortcut_keys("final_home")) or keysym == "Home":
            self._on_home()
            return "break"
        if combo == normalize_key_combo(get_shortcut_keys("final_gerar_nota")) or keysym == "F6":
            self._on_gerar_nota()
            return "break"
        if keysym in ("Escape", "Return", "KP_Enter"):
            self._on_balcao()
            return "break"
        return ""
