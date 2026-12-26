"""
PDV - Ponto de Venda
Componente compartilhado de cabeçalho padrão das páginas:
- Fundo branco (#FFFFFF), altura 58px + divisor inferior #E2E8F0
- Tipografia ClearType oficial (Segoe UI / Segoe UI Semibold)
- Botão < VOLTAR (SHIFT + ESC) padronizado com destaque hover único (#F0F4F8)
"""

import tkinter as tk
import tkinter.font as tkfont
from PIL import Image, ImageDraw, ImageTk


HEADER_STYLE = {
    "bg": "#FFFFFF",
    "height": 58,
    "divider": "#E2E8F0",
    "back_width": 152,
    "back_hover": "#F0F4F8",
    "chevron_rgba": (100, 116, 139, 255),
    "chevron_hover_rgba": (25, 118, 210, 255),
    "voltar_fg": "#1E293B",
    "voltar_hover_fg": "#1976D2",
    "shortcut_fg": "#475569",
    "shortcut_hover_fg": "#1976D2",
    "title_fg": "#0B1B33",
}

_RESOLVED_HDR_FONTS = None


def get_header_font(size, weight="normal"):
    """Retorna fonte Segoe UI nítida em pixels (mesmo padrão da Área Administrativa)."""
    global _RESOLVED_HDR_FONTS
    pt = float(size) if isinstance(size, (int, float)) and size > 0 else 10.5
    px = -int(round(pt * 96 / 72)) if isinstance(size, (int, float)) and size > 0 else int(size)
    if _RESOLVED_HDR_FONTS is None:
        try:
            fams = set(tkfont.families())
        except Exception:
            fams = set()
        _RESOLVED_HDR_FONTS = {
            "norm": "Segoe UI" if "Segoe UI" in fams else ("Segoe UI Variable Text" if "Segoe UI Variable Text" in fams else "Arial"),
            "sb": "Segoe UI Semibold" if "Segoe UI Semibold" in fams else ("Segoe UI" if "Segoe UI" in fams else "Arial"),
            "disp": "Segoe UI" if "Segoe UI" in fams else ("Segoe UI Variable Display" if "Segoe UI Variable Display" in fams else "Arial"),
            "disp_sb": "Segoe UI Semibold" if "Segoe UI Semibold" in fams else ("Segoe UI" if "Segoe UI" in fams else "Arial"),
        }
    is_disp = pt >= 14.0
    if weight == "semibold":
        fam = _RESOLVED_HDR_FONTS["disp_sb"] if is_disp else _RESOLVED_HDR_FONTS["sb"]
        return (fam, px) if "Semibold" in fam else (fam, px, "bold")
    if weight == "bold":
        return (_RESOLVED_HDR_FONTS["disp"] if is_disp else _RESOLVED_HDR_FONTS["norm"], px, "bold")
    return (_RESOLVED_HDR_FONTS["disp"] if is_disp else _RESOLVED_HDR_FONTS["norm"], px)


def make_chevron_icon(size=(9, 14), color=None, master=None):
    """Ícone chevron '<' vetorial 8x com anti-aliasing LANCZOS."""
    if color is None:
        color = HEADER_STYLE["chevron_rgba"]
    scale = 8
    w, h = size[0] * scale, size[1] * scale
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.line(
        [(int(w * 0.72), int(h * 0.16)), (int(w * 0.24), int(h * 0.50)), (int(w * 0.72), int(h * 0.84))],
        fill=color,
        width=int(1.6 * scale),
        joint="curve",
    )
    return ImageTk.PhotoImage(im.resize(size, Image.Resampling.LANCZOS), master=master)


class StandardBackButton(tk.Canvas):
    """Botão padrão '< VOLTAR (SHIFT + ESC)' em Canvas atômico (zero borda quebrada no hover)."""

    def __init__(
        self,
        parent,
        command=None,
        width: int | None = None,
        height: int | None = None,
        show_divider: bool = True,
        bg_hex: str | None = None,
        hover_hex: str | None = None,
    ):
        self._area_w = int(width if width is not None else HEADER_STYLE["back_width"])
        self._hdr_h = int(height if height is not None else HEADER_STYLE["height"])
        self._show_divider = bool(show_divider)
        self._bg_hex = bg_hex or HEADER_STYLE["bg"]
        self._hover_hex = hover_hex or HEADER_STYLE["back_hover"]
        self._command = command
        self._hovered = False

        total_w = self._area_w + (1 if self._show_divider else 0)
        super().__init__(
            parent,
            width=total_w,
            height=self._hdr_h,
            bg=self._bg_hex,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._ico_back = make_chevron_icon((9, 14), color=HEADER_STYLE["chevron_rgba"], master=self)
        self._ico_back_hover = make_chevron_icon((9, 14), color=HEADER_STYLE["chevron_hover_rgba"], master=self)
        self._cur_dy = 0
        self._target_dy = 0
        self._anim_job = None
        self._draw()

        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", self._on_click)
        self.bind("<Destroy>", lambda _e: self._cancel_anim())

    def _cancel_anim(self):
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None

    def _set_hover(self, hovered: bool):
        if self._hovered != hovered:
            self._hovered = hovered
            self._target_dy = -3 if hovered else 0
            self._draw()
            self._step_jump()

    def _step_jump(self):
        self._cancel_anim()
        if not self.winfo_exists():
            return
        diff = self._target_dy - self._cur_dy
        if diff == 0:
            return
        step = -1 if diff < 0 else 1
        self.move("voltar_lift", 0, step)
        self._cur_dy += step
        if self._cur_dy != self._target_dy:
            self._anim_job = self.after(14, self._step_jump)

    def _on_click(self, _=None):
        if callable(self._command):
            self._command()

    def _draw(self):
        self.delete("all")
        cy = self._hdr_h // 2 + self._cur_dy
        self.create_rectangle(0, 0, self._area_w, self._hdr_h, fill=self._bg_hex, outline="")
        self.create_image(
            20, cy,
            image=self._ico_back_hover if self._hovered else self._ico_back,
            anchor="center", tags=("voltar_lift",),
        )
        self.create_text(
            36, cy - 8,
            text="VOLTAR",
            font=get_header_font(10.5, "semibold"),
            fill=HEADER_STYLE["voltar_hover_fg"] if self._hovered else HEADER_STYLE["voltar_fg"],
            anchor="w", tags=("voltar_lift",),
        )
        self.create_text(
            36, cy + 10,
            text="(SHIFT + ESC)",
            font=get_header_font(9),
            fill=HEADER_STYLE["shortcut_hover_fg"] if self._hovered else HEADER_STYLE["shortcut_fg"],
            anchor="w", tags=("voltar_lift",),
        )
        if self._show_divider:
            self.create_line(
                self._area_w, 12, self._area_w, self._hdr_h - 12,
                fill=HEADER_STYLE["divider"], width=1,
            )


def create_standard_header(parent, on_back=None, title: str | None = None, show_divider: bool = True):
    """
    Cria a barra de cabeçalho padrão do sistema (58px branco + 1px divisor inferior)
    com '< VOLTAR (SHIFT + ESC)' e título opcional à esquerda.
    Retorna (bar_frame, btn_voltar, lbl_title_ou_None).
    """
    bg = HEADER_STYLE["bg"]
    h = HEADER_STYLE["height"]
    bar = tk.Frame(parent, bg=bg, height=h, bd=0, highlightthickness=0)
    bar.pack(side="top", fill="x")
    bar.pack_propagate(False)

    btn_voltar = StandardBackButton(bar, command=on_back, height=h, show_divider=show_divider, bg_hex=bg)
    btn_voltar.pack(side="left", fill="y")

    lbl_title = None
    if title is not None:
        lbl_title = tk.Label(
            bar,
            text=title,
            font=get_header_font(15, "bold"),
            fg=HEADER_STYLE["title_fg"],
            bg=bg,
            bd=0,
            anchor="w",
        )
        lbl_title.pack(side="left", padx=(20, 0))

    tk.Frame(parent, bg=HEADER_STYLE["divider"], height=1).pack(side="top", fill="x")
    return bar, btn_voltar, lbl_title
