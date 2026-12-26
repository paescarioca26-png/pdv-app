"""
PDV - Ponto de Venda
Primitivas visuais leves compartilhadas (fontes, cores, 9-slice, 3-slice e popups Win32).
Isolado de telas pesadas para garantir inicialização instantânea da LoginPage e do app.
"""

import ctypes
from ctypes import wintypes
import os
import sys
import tkinter as tk
import tkinter.font as tkfont
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk

_RESOLVED_FONTS = None
_TTF_CACHE = {}
_TEXT_IMG_CACHE = {}
_9SLICE_CACHE = {}
_H3SLICE_CACHE = {}


def _hex_to_rgba(hex_c: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_c.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def _get_font(size, weight="normal"):
    """Retorna a fonte oficial Segoe UI em pixels para máxima nitidez (TrueType hinted GDI)."""
    global _RESOLVED_FONTS
    pt = float(size) if isinstance(size, (int, float)) and size > 0 else 10.5
    px = -int(round(pt * 96 / 72)) if isinstance(size, (int, float)) and size > 0 else int(size)
    if _RESOLVED_FONTS is None:
        try:
            fams = set(tkfont.families())
        except Exception:
            fams = set()
        _RESOLVED_FONTS = {
            "norm": "Segoe UI" if "Segoe UI" in fams else ("Segoe UI Variable Text" if "Segoe UI Variable Text" in fams else "Arial"),
            "sb": "Segoe UI Semibold" if "Segoe UI Semibold" in fams else ("Segoe UI" if "Segoe UI" in fams else "Arial"),
            "disp": "Segoe UI" if "Segoe UI" in fams else ("Segoe UI Variable Display" if "Segoe UI Variable Display" in fams else "Arial"),
            "disp_sb": "Segoe UI Semibold" if "Segoe UI Semibold" in fams else ("Segoe UI" if "Segoe UI" in fams else "Arial"),
        }
    is_disp = pt >= 14.0
    if weight == "semibold":
        fam = _RESOLVED_FONTS["disp_sb"] if is_disp else _RESOLVED_FONTS["sb"]
        return (fam, px) if "Semibold" in fam else (fam, px, "bold")
    if weight == "bold":
        return (_RESOLVED_FONTS["disp"] if is_disp else _RESOLVED_FONTS["norm"], px, "bold")
    return (_RESOLVED_FONTS["disp"] if is_disp else _RESOLVED_FONTS["norm"], px)


def _set_win32_owner(child_window, parent_window, do_idle: bool = False):
    """Define janela pai como proprietária Win32 do modal overrideredirect."""
    try:
        if sys.platform != "win32":
            return
        u32 = ctypes.windll.user32
        hwnd = parent_window.winfo_id()
        p_hwnd = u32.GetAncestor(hwnd, 2) or hwnd
        if do_idle or p_hwnd == hwnd:
            parent_window.update_idletasks()
            hwnd = parent_window.winfo_id()
            p_hwnd = u32.GetAncestor(hwnd, 2) or hwnd
        c_raw = child_window.winfo_id()
        c_hwnd = u32.GetAncestor(c_raw, 2) or c_raw
        if do_idle or c_hwnd == c_raw:
            child_window.update_idletasks()
            c_raw = child_window.winfo_id()
            c_hwnd = u32.GetAncestor(c_raw, 2) or c_raw
        if not p_hwnd or not c_hwnd or c_hwnd == p_hwnd:
            return
        own_key = (p_hwnd, c_hwnd)
        if getattr(child_window, "_win32_owned_key", None) == own_key:
            return
        set_long = getattr(u32, "SetWindowLongPtrW", u32.SetWindowLongW)
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_long.restype = ctypes.c_ssize_t
        set_long(c_hwnd, -8, p_hwnd)
        child_window._win32_owned_key = own_key
    except Exception:
        pass


_FREEZE_DEPTH: dict[int, int] = {}


def freeze_redraw(widget) -> int:
    """Suspende WM_PAINT no HWND raiz/container durante redimensionamento ou troca de tela (com refcount)."""
    if sys.platform != "win32" or widget is None:
        return 0
    try:
        if not widget.winfo_exists() or not widget.winfo_ismapped():
            return 0
        hwnd = int(widget.winfo_id() or 0)
        if hwnd:
            cnt = _FREEZE_DEPTH.get(hwnd, 0)
            _FREEZE_DEPTH[hwnd] = cnt + 1
            if cnt == 0:
                ctypes.windll.user32.SendMessageW(hwnd, 0x000B, 0, 0)  # WM_SETREDRAW = FALSE
            return hwnd
    except Exception:
        pass
    return 0


def thaw_redraw(hwnd: int):
    """Reabilita WM_PAINT e repinta o HWND em passo único síncrono ao fim da transição mais externa."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        ih = int(hwnd)
        cnt = _FREEZE_DEPTH.get(ih, 0)
        if cnt > 1:
            _FREEZE_DEPTH[ih] = cnt - 1
            return
        _FREEZE_DEPTH.pop(ih, None)
        u32 = ctypes.windll.user32
        u32.SendMessageW(ih, 0x000B, 1, 0)  # WM_SETREDRAW = TRUE
        # RDW_INVALIDATE(0x1) | RDW_ERASE(0x4) | RDW_ALLCHILDREN(0x80) | RDW_UPDATENOW(0x100) | RDW_ERASENOW(0x200)
        u32.RedrawWindow(ih, None, None, 0x0385)
    except Exception:
        pass


def _clip_popup_rounded(win: tk.Toplevel, w: int, h: int, radius: int = 10, do_idle: bool = True, dwm_round: bool = False):
    """Recorta os cantos externos de um Toplevel sem deixar quadrado branco em volta."""
    if sys.platform != "win32":
        return
    try:
        is_mapped = bool(win.winfo_ismapped())
        if do_idle:
            win.update_idletasks()
        u32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        hwnd = u32.GetAncestor(win.winfo_id(), 2) or win.winfo_id()
        rgn = gdi32.CreateRoundRectRgn(0, 0, int(w) + 1, int(h) + 1, int(radius * 2 + 1), int(radius * 2 + 1))
        if rgn:
            if not u32.SetWindowRgn(hwnd, rgn, is_mapped):
                gdi32.DeleteObject(rgn)
        try:
            dwm = ctypes.windll.dwmapi
            # Evita dupla sombra/borda nativa do Windows 11 quando já usamos SetWindowRgn + _LayeredPopupShadow
            nc_pol = ctypes.c_int(1)  # DWMNCRP_DISABLED
            dwm.DwmSetWindowAttribute(hwnd, 2, ctypes.byref(nc_pol), ctypes.sizeof(nc_pol))
            pref = ctypes.c_int(2 if dwm_round else 1)  # 2=DWMWCP_ROUND, 1=DWMWCP_DONOTROUND
            dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
        except Exception:
            pass
    except Exception:
        pass


def present_rounded_popup(
    pop: tk.Toplevel,
    top_win,
    x: int,
    y: int,
    w: int,
    h: int,
    radius: int = 10,
    scrim: tk.Toplevel | None = None,
    shadow=None,
    focus_pop: bool = True,
    focus_widget=None,
):
    """Revela popup arredondado em um único frame sincronizado (zero piscada no Windows)."""
    try:
        iw, ih = max(1, int(w)), max(1, int(h))
        ix, iy = int(x), int(y)
        if scrim is not None and scrim.winfo_exists():
            _set_win32_owner(scrim, top_win)
            if not scrim.winfo_ismapped():
                scrim.deiconify()
            scrim.lift(top_win)
        _set_win32_owner(pop, top_win)
        pop.geometry(f"{iw}x{ih}+{ix}+{iy}")
        pop.update_idletasks()
        _clip_popup_rounded(pop, iw, ih, radius=radius, do_idle=False)
        if shadow is not None:
            shadow.update(ix, iy, iw, ih, radius=radius, do_idle=False)
        if not pop.winfo_ismapped():
            pop.deiconify()
        if shadow is not None and getattr(shadow, "_sh_win", None) is not None and shadow._sh_win.winfo_exists():
            ref = scrim if (scrim is not None and scrim.winfo_exists()) else top_win
            shadow._sh_win.lift(ref)
            pop.lift(shadow._sh_win)
        elif scrim is not None and scrim.winfo_exists():
            pop.lift(scrim)
        else:
            pop.lift(top_win)
        if focus_pop:
            pop.focus_force()
        if focus_widget is not None:
            focus_widget.focus_set()
    except Exception:
        pass


def create_modal_scrim(top_win, alpha: float = 0.40, bg: str = "#000000") -> tk.Toplevel:
    """Cria scrim semi-transparente já oculto e dimensionado (evita piscada preta no Windows)."""
    rx = int(top_win.winfo_rootx())
    ry = int(top_win.winfo_rooty())
    rw = max(1, int(top_win.winfo_width()))
    rh = max(1, int(top_win.winfo_height()))
    scrim = tk.Toplevel(top_win)
    scrim.withdraw()
    scrim.overrideredirect(True)
    scrim.configure(bg=bg)
    try:
        scrim.attributes("-alpha", float(alpha))
    except Exception:
        pass
    scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
    _set_win32_owner(scrim, top_win)
    return scrim


def scroll_canvas_wheel(canvas, event, step_scale: float = 0.45, sync_idle: bool = True) -> bool:
    """Rola ViewportScroller ou tk.Canvas suavemente em pixels (suporta touchpad com delta < 120)."""
    try:
        if canvas is None or not canvas.winfo_exists():
            return False
        if hasattr(canvas, "scroll_wheel"):
            return canvas.scroll_wheel(event, step_scale=step_scale, sync_idle=sync_idle)
        if not getattr(canvas, "_yinc1_set", False):
            canvas.configure(yscrollincrement=1)
            canvas._yinc1_set = True
        lo, hi = canvas.yview()
        if lo <= 0.0 and hi >= 1.0:
            return False
        delta = getattr(event, "delta", 0) or 0
        if delta == 0:
            return False
        px = -int(round(delta * step_scale))
        if px == 0:
            px = -8 if delta > 0 else 8
        if (px < 0 and lo <= 0.0) or (px > 0 and hi >= 1.0):
            return False
        canvas.yview_scroll(px, "units")
        if sync_idle:
            canvas.update_idletasks()
        return True
    except Exception:
        return False


class ViewportScroller(tk.Frame):
    """Viewport rolável via place(y=-offset) sem Win32 ScrollWindowEx (zero esticamento/piscada)."""

    def __init__(self, parent, bg: str = "#F6F4ED", yscrollcommand=None):
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0)
        self._bg = bg
        self._yscroll_cmd = yscrollcommand
        self._scroll_y = 0.0
        self._vp_h = 1
        self._body_h = 1
        self._sr_job = None

        self.body = tk.Frame(self, bg=bg, bd=0, highlightthickness=0)
        self.body.place(x=0, y=0, relwidth=1.0)

        self.bind("<Configure>", self._on_vp_cfg)
        self.body.bind("<Configure>", self._on_body_cfg)

    def configure(self, cnf=None, **kw):
        ycmd = kw.pop("yscrollcommand", None)
        if ycmd is not None:
            self._yscroll_cmd = ycmd
            self._notify_sb()
        kw.pop("yscrollincrement", None)
        sr = kw.pop("scrollregion", None)
        if cnf or kw:
            super().configure(cnf, **kw) if cnf else super().configure(**kw)
        if sr is not None:
            self.refresh_scrollregion()

    config = configure

    def _on_vp_cfg(self, event):
        nh = max(1, int(event.height or 1))
        if nh != self._vp_h:
            self._vp_h = nh
            self._clamp_and_apply()

    def _on_body_cfg(self, event=None):
        if event is not None and event.widget is not self.body:
            return
        if self._sr_job is None:
            try:
                self._sr_job = self.after_idle(self._flush_body_cfg)
            except Exception:
                self._flush_body_cfg()

    def _flush_body_cfg(self):
        self._sr_job = None
        if not self.winfo_exists() or not self.body.winfo_exists():
            return
        self._body_h = max(1, int(self.body.winfo_reqheight() or 1))
        self._clamp_and_apply()

    def refresh_scrollregion(self):
        if not self.winfo_exists() or not self.body.winfo_exists():
            return
        self._vp_h = max(1, int(self.winfo_height() or self._vp_h or 1))
        self._body_h = max(1, int(self.body.winfo_reqheight() or self.body.winfo_height() or 1))
        self._clamp_and_apply()

    def _max_scroll(self) -> float:
        return float(max(0, int(self._body_h) - int(self._vp_h)))

    def _notify_sb(self):
        if self._yscroll_cmd is None:
            return
        lo, hi = self.yview()
        try:
            self._yscroll_cmd(lo, hi)
        except Exception:
            pass

    def _clamp_and_apply(self):
        mx = self._max_scroll()
        new_y = max(0.0, min(mx, float(self._scroll_y)))
        self._scroll_y = new_y
        yi = -int(round(new_y))
        try:
            if int(self.body.place_info().get("y", 0) or 0) != yi:
                self.body.place_configure(y=yi)
        except Exception:
            self.body.place_configure(y=yi)
        self._notify_sb()

    def yview(self, *args):
        bh = max(1.0, float(self._body_h))
        vh = max(1.0, float(self._vp_h))
        if not args:
            if bh <= vh:
                return (0.0, 1.0)
            lo = max(0.0, min(1.0, self._scroll_y / bh))
            hi = max(lo, min(1.0, (self._scroll_y + vh) / bh))
            return (lo, hi)
        cmd = str(args[0])
        if cmd == "moveto" and len(args) >= 2:
            self.yview_moveto(float(args[1]))
        elif cmd == "scroll" and len(args) >= 2:
            amt = float(args[1])
            what = str(args[2]) if len(args) >= 3 else "units"
            step = (vh * 0.85) if "page" in what else 40.0
            self.yview_scroll(int(round(amt * step)), "units")

    def yview_moveto(self, frac: float):
        bh = float(max(1, self._body_h))
        self._scroll_y = float(frac) * bh
        self._clamp_and_apply()

    def yview_scroll(self, number: int, what: str = "units"):
        step = max(1.0, float(self._vp_h) * 0.85) if "page" in str(what) else 1.0
        self._scroll_y += float(number) * step
        self._clamp_and_apply()

    def scroll_wheel(self, event, step_scale: float = 0.45, sync_idle: bool = False) -> bool:
        try:
            if not self.winfo_exists():
                return False
            self._vp_h = max(1, int(self.winfo_height() or self._vp_h or 1))
            self._body_h = max(1, int(self.body.winfo_reqheight() or self._body_h or 1))
            mx = self._max_scroll()
            if mx <= 0.0:
                return False
            delta = getattr(event, "delta", 0) or 0
            if delta == 0:
                return False
            px = -int(round(delta * step_scale))
            if px == 0:
                px = -8 if delta > 0 else 8
            if (px < 0 and self._scroll_y <= 0.0) or (px > 0 and self._scroll_y >= mx):
                return False
            self._scroll_y = max(0.0, min(mx, self._scroll_y + px))
            self.body.place_configure(y=-int(round(self._scroll_y)))
            self._notify_sb()
            if sync_idle:
                self.update_idletasks()
            return True
        except Exception:
            return False


class _CrispCard(tk.Frame):
    """Card branco leve sem Canvas aninhado (zero PIL edge-cache e zero piscada ao rolar)."""

    def __init__(
        self,
        parent,
        width: int | None = None,
        pad_x: int = 6,
        pad_top: int = 4,
        pad_bot: int = 8,
        radius: int = 14,
        alpha: int = 18,
        screen_bg: str = "#F6F4ED",
        border_hex: str = "#E2DDD3",
    ):
        kw = {"width": width} if width is not None else {}
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0, **kw)
        self._pad_x = pad_x
        self._pad_top = pad_top
        self._pad_bot = pad_bot
        self._body_inset = 1
        self._border_frame = tk.Frame(self, bg=border_hex, bd=0, highlightthickness=0)
        self._border_frame.pack(fill="both", expand=True, padx=pad_x, pady=(pad_top, pad_bot))
        self.body = tk.Frame(self._border_frame, bg="#FFFFFF", bd=0, highlightthickness=0)
        self.body.pack(fill="both", expand=True, padx=1, pady=1)

    def configure(self, cnf=None, **kw):
        h_val = kw.get("height")
        if h_val is not None:
            try:
                if int(h_val) > 0:
                    super().pack_propagate(False)
            except Exception:
                pass
        return super().configure(cnf, **kw) if cnf else super().configure(**kw)

    config = configure


def _get_pil_font(font_tuple) -> ImageFont.FreeTypeFont:
    """Resolve tupla de fonte para SegUIVar.ttf / Segoe UI em 1x."""
    fam = str(font_tuple[0]) if font_tuple else "Segoe UI Variable Text"
    raw_sz = int(font_tuple[1]) if len(font_tuple) > 1 else -14
    px = abs(raw_sz) if raw_sz < 0 else int(round(raw_sz * 96 / 72))
    weight = str(font_tuple[2]).lower() if len(font_tuple) > 2 else "normal"
    fl = fam.lower()
    if "semib" in fl:
        weight = "semibold"
    elif "medium" in fl:
        weight = "medium"

    wght_val = {"normal": 400, "medium": 500, "semibold": 600, "bold": 680}.get(weight, 400)
    opsz_val = round(max(8.0, min(36.0, px * 0.75)), 1)
    key = (wght_val, px, opsz_val)
    if key in _TTF_CACHE:
        return _TTF_CACHE[key]

    loaded = None
    var_fp = r"C:\Windows\Fonts\SegUIVar.ttf"
    if os.path.exists(var_fp):
        try:
            vf = ImageFont.truetype(var_fp, px)
            vf.set_variation_by_axes([wght_val, opsz_val])
            loaded = vf
        except Exception:
            loaded = None

    if loaded is None:
        if weight in ("semibold", "medium"):
            cands = (r"C:\Windows\Fonts\seguisb.ttf", r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\segoeui.ttf")
        elif weight == "bold":
            cands = (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\seguisb.ttf", r"C:\Windows\Fonts\segoeui.ttf")
        else:
            cands = (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\Roboto-Regular.ttf")
        for fp in cands:
            if os.path.exists(fp):
                try:
                    loaded = ImageFont.truetype(fp, px)
                    break
                except Exception:
                    pass
    if loaded is None:
        loaded = ImageFont.load_default()
    _TTF_CACHE[key] = loaded
    return loaded


def _wrap_pil_lines(text: str, pil_font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines = []
    d = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    for para in str(text).splitlines() or [""]:
        if max_w <= 0:
            lines.append(para)
            continue
        words = para.split(" ")
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip() if cur else w
            if d.textlength(cand, font=pil_font) <= max_w or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        if cur or not words:
            lines.append(cur)
    return lines or [""]


def _make_text_img(
    text: str,
    font_tuple,
    fg_hex: str,
    bg_hex: str | None = None,
    wraplength: int = 0,
    master=None,
) -> ImageTk.PhotoImage:
    """Renderiza texto FreeType antialiased com cache por janela raiz."""
    root_id = id(master.winfo_toplevel()) if master is not None else 0
    key = (root_id, str(text), font_tuple, fg_hex, bg_hex, int(wraplength or 0))
    cached = _TEXT_IMG_CACHE.get(key)
    if cached is not None:
        return cached
    if len(_TEXT_IMG_CACHE) > 700:
        _TEXT_IMG_CACHE.clear()

    pil_font = _get_pil_font(font_tuple)
    lines = _wrap_pil_lines(str(text), pil_font, int(wraplength or 0))
    ascent, descent = pil_font.getmetrics()
    line_h = max(12, ascent + descent + 1)

    d_m = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    max_w = 1
    min_top = 0
    for ln in lines:
        bb = d_m.textbbox((0, 0), ln or " ", font=pil_font, anchor="la")
        max_w = max(max_w, bb[2] + 1)
        if bb[1] < min_top:
            min_top = bb[1]

    pad_t = max(0, -min_top)
    img_w = max(2, int(max_w) + 1)
    img_h = max(line_h, len(lines) * line_h + pad_t)
    bg_rgba = _hex_to_rgba(bg_hex) if bg_hex else (0, 0, 0, 0)
    fg_rgba = _hex_to_rgba(fg_hex)

    im = Image.new("RGBA", (img_w, img_h), bg_rgba)
    d = ImageDraw.Draw(im)
    for i, ln in enumerate(lines):
        d.text((0, pad_t + i * line_h), ln, font=pil_font, fill=fg_rgba, anchor="la")

    photo = ImageTk.PhotoImage(im, master=master)
    _TEXT_IMG_CACHE[key] = photo
    return photo


_BOX_PIL_CACHE: dict[tuple, Image.Image] = {}


def _get_box_pil_cached(
    w: int,
    h: int,
    radius: int,
    fill_rgba: tuple[int, int, int, int],
    border_rgba: tuple[int, int, int, int] | None = None,
    border_px: float = 1.25,
) -> Image.Image:
    """Gera (com cache PIL global) retângulo arredondado 2x concêntrico com downscale BOX."""
    iw, ih = max(4, int(w)), max(4, int(h))
    rad_i = int(round(radius))
    bpx_i = round(float(border_px or 1.0), 2)
    key = (iw, ih, rad_i, fill_rgba, border_rgba, bpx_i)
    cached = _BOX_PIL_CACHE.get(key)
    if cached is not None:
        return cached
    if len(_BOX_PIL_CACHE) > 256:
        _BOX_PIL_CACHE.clear()
    scale = 2
    W, H = iw * scale, ih * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rad = max(1, int(round(radius * scale)))
    if border_rgba:
        bw = max(1, int(round(border_px * scale)))
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=border_rgba)
        d.rounded_rectangle([bw, bw, W - 1 - bw, H - 1 - bw], radius=max(1, rad - bw), fill=fill_rgba)
    else:
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=fill_rgba)
    out = im.resize((iw, ih), Image.Resampling.BOX)
    _BOX_PIL_CACHE[key] = out
    return out


def _make_box_pil(
    w: int,
    h: int,
    radius: int,
    fill_rgba: tuple[int, int, int, int],
    border_rgba: tuple[int, int, int, int] | None = None,
    border_px: float = 1.25,
) -> Image.Image:
    """Retorna cópia mutável do retângulo arredondado em cache para composições personalizadas."""
    return _get_box_pil_cached(w, h, radius, fill_rgba, border_rgba, border_px).copy()


def _make_box_img(
    w: int,
    h: int,
    radius: int,
    fill_rgba: tuple[int, int, int, int],
    border_rgba: tuple[int, int, int, int] | None = None,
    border_px: float = 1.25,
    master=None,
):
    return ImageTk.PhotoImage(_get_box_pil_cached(w, h, radius, fill_rgba, border_rgba, border_px), master=master)


def _make_pill_img(w: int, h: int, radius: int, rgba: tuple[int, int, int, int], master=None):
    return _make_box_img(w, h, radius, rgba, master=master)


def _get_h3slice_master(
    h: int,
    radius: int,
    fill_rgba: tuple[int, int, int, int],
    border_rgba: tuple[int, int, int, int] | None,
    border_px: float,
):
    """Pré-renderiza caps esquerdo/direito + linhas centrais para inputs arredondados (<0.05ms no resize)."""
    ih = max(8, int(h))
    cap_w = max(4, min(20, int(radius) + 3))
    key = (ih, int(radius), cap_w, fill_rgba, border_rgba, round(float(border_px or 1.0), 2))
    cached = _H3SLICE_CACHE.get(key)
    if cached is not None:
        return cached
    mw = cap_w * 2 + 12
    master_pil = _make_box_pil(mw, ih, radius, fill_rgba, border_rgba, border_px)
    mid_1px = master_pil.crop((cap_w + 5, 0, cap_w + 6, ih))
    # Pré-amostra linhas horizontais da faixa central para desenho instantâneo sem alocar PhotoImage no arraste
    mid_lines = []
    for y in range(ih):
        r, g, b, a = mid_1px.getpixel((0, y))
        if a >= 16:
            mid_lines.append((y, (r, g, b, a)))
    slices = {
        "cap_w": cap_w,
        "h": ih,
        "left_pil": master_pil.crop((0, 0, cap_w, ih)),
        "right_pil": master_pil.crop((mw - cap_w, 0, mw, ih)),
        "mid_1px": mid_1px,
        "mid_lines": mid_lines,
    }
    _H3SLICE_CACHE[key] = slices
    return slices


def draw_h3slice_box(
    canvas: tk.Canvas,
    w: int,
    h: int,
    radius: int,
    fill_rgba: tuple[int, int, int, int],
    border_rgba: tuple[int, int, int, int] | None,
    border_px: float,
    cache_dict: dict,
):
    """Desenha caixa arredondada em largura arbitrária usando 3-slice (vetorial no centro durante drag)."""
    cw = max(16, int(w))
    ih = max(8, int(h))
    top_ref = canvas.winfo_toplevel()
    sl = _get_h3slice_master(ih, radius, fill_rgba, border_rgba, border_px)
    cap_w = sl["cap_w"]
    mid_w = max(1, cw - 2 * cap_w)

    caps_key = ("caps", id(top_ref), ih, radius, fill_rgba, border_rgba, round(float(border_px or 1.0), 2))
    caps = cache_dict.get(caps_key)
    if caps is None:
        caps = (
            ImageTk.PhotoImage(sl["left_pil"], master=top_ref),
            ImageTk.PhotoImage(sl["right_pil"], master=top_ref),
        )
        cache_dict[caps_key] = caps

    if getattr(top_ref, "_in_native_resize", False):
        # Mantém exatamente os cantos arredondados 3-slice + centro vetorial sem alocar PhotoImage no arraste
        fill_hex = f"#{fill_rgba[0]:02x}{fill_rgba[1]:02x}{fill_rgba[2]:02x}"
        try:
            bg_c = str(canvas.cget("bg") or "#FFFFFF")
            br, bg_g, bb, _ = _hex_to_rgba(bg_c)
        except Exception:
            br, bg_g, bb = 255, 255, 255
        canvas.delete("all")
        canvas._h3_cur_imgs = (caps[0], caps[1])
        canvas._h3_fast_drawn = True
        x0, x1 = cap_w, cw - cap_w
        canvas.create_rectangle(x0, 2, x1, max(3, ih - 2), fill=fill_hex, outline="")
        for y, (r, g, b, a) in sl["mid_lines"]:
            if y >= 3 and y <= ih - 4 and (r, g, b) == fill_rgba[:3]:
                continue
            if a < 255:
                inv = 255 - a
                r = (r * a + br * inv) // 255
                g = (g * a + bg_g * inv) // 255
                b = (b * a + bb * inv) // 255
            canvas.create_line(x0, y, x1, y, fill=f"#{r:02x}{g:02x}{b:02x}", width=1)
        canvas.create_image(0, 0, image=caps[0], anchor="nw")
        canvas.create_image(cw - cap_w, 0, image=caps[1], anchor="nw")
        return

    canvas._h3_fast_drawn = False
    mid_key = ("mid", id(top_ref), mid_w, ih, radius, fill_rgba, border_rgba, round(float(border_px or 1.0), 2))
    mid_img = cache_dict.get(mid_key)
    if mid_img is None:
        if len(cache_dict) > 384:
            # Preserva todos os caps e as entradas mid mais recentes ao podar o cache
            caps_items = {k: v for k, v in cache_dict.items() if k[0] == "caps"}
            mid_items = [(k, v) for k, v in cache_dict.items() if k[0] != "caps"][-128:]
            cache_dict.clear()
            cache_dict.update(caps_items)
            cache_dict.update(mid_items)
        mid_img = ImageTk.PhotoImage(sl["mid_1px"].resize((mid_w, ih), Image.Resampling.NEAREST), master=top_ref)
        cache_dict[mid_key] = mid_img

    canvas.delete("all")
    # Mantém referência forte no próprio Canvas para que podas de cache nunca apaguem a borda horizontal
    canvas._h3_cur_imgs = (caps[0], mid_img, caps[1])
    canvas.create_image(0, 0, image=caps[0], anchor="nw")
    canvas.create_image(cap_w, 0, image=mid_img, anchor="nw")
    canvas.create_image(cw - cap_w, 0, image=caps[1], anchor="nw")


class _CrispText(tk.Label):
    """tk.Label nativo com TrueType hinting + ClearType para máxima nitidez em tela."""

    def __init__(
        self,
        parent,
        text: str = "",
        font=None,
        fg: str = "#1E293B",
        bg: str = "#FFFFFF",
        wraplength: int = 0,
        **kw,
    ):
        self._t_text = str(text)
        self._t_font = font or _get_font(10.5)
        self._t_fg = fg
        self._t_bg = bg
        self._t_wrap = int(wraplength or 0)
        kw.setdefault("justify", "left")
        kw.setdefault("anchor", "w")
        super().__init__(
            parent,
            text=self._t_text,
            font=self._t_font,
            fg=self._t_fg,
            bg=self._t_bg,
            wraplength=self._t_wrap,
            bd=0,
            highlightthickness=0,
            **kw,
        )

    def set_style(self, text: str | None = None, fg: str | None = None, bg: str | None = None, wraplength: int | None = None):
        kw = {}
        if text is not None and str(text) != self._t_text:
            self._t_text = str(text)
            kw["text"] = self._t_text
        if fg is not None and fg != self._t_fg:
            self._t_fg = fg
            kw["fg"] = self._t_fg
        if bg is not None and bg != self._t_bg:
            self._t_bg = bg
            kw["bg"] = self._t_bg
        if wraplength is not None and int(wraplength) != self._t_wrap:
            self._t_wrap = int(wraplength)
            kw["wraplength"] = self._t_wrap
        if kw:
            super().configure(**kw)


def _get_floating_9slice_master(
    pad_x: int = 16,
    pad_top: int = 14,
    pad_bot: int = 18,
    radius: int = 14,
    alpha: int = 24,
    screen_bg: str = "#F6F4ED",
):
    """Gera textura modelo com sombra 360° e recorta cantos/tiras reutilizáveis em <2ms."""
    key = (pad_x, pad_top, pad_bot, radius, alpha, screen_bg)
    if key in _9SLICE_CACHE:
        return _9SLICE_CACHE[key]

    c_l = pad_x + radius
    c_r = pad_x + radius
    c_t = pad_top + radius
    c_b = pad_bot + radius
    mw = c_l + c_r + 24
    mh = c_t + c_b + 24
    card_w = mw - 2 * pad_x
    card_h = mh - pad_top - pad_bot

    scale = 2
    sw, sh = mw * scale, mh * scale
    spx, spt = pad_x * scale, pad_top * scale
    scw, sch = card_w * scale, card_h * scale
    srad = radius * scale

    im = Image.new("RGBA", (sw, sh), _hex_to_rgba(screen_bg))
    shadow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [spx, spt + 2 * scale, spx + scw, spt + 2 * scale + sch],
        radius=srad,
        fill=(15, 23, 42, alpha),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=4.5 * scale))
    im.alpha_composite(shadow)

    d_card = ImageDraw.Draw(im)
    d_card.rounded_rectangle([spx, spt, spx + scw, spt + sch], radius=srad, fill=(226, 232, 240, 255))
    d_card.rounded_rectangle(
        [spx + scale, spt + scale, spx + scw - scale, spt + sch - scale],
        radius=max(2, srad - scale),
        fill=(255, 255, 255, 255),
    )
    master_pil = im.resize((mw, mh), Image.Resampling.BOX)

    mx = c_l + 12
    my = c_t + 12
    top_pil = master_pil.crop((mx, 0, mx + 1, c_t)).convert("RGB")
    bot_pil = master_pil.crop((mx, mh - c_b, mx + 1, mh)).convert("RGB")
    left_pil = master_pil.crop((0, my, c_l, my + 1)).convert("RGB")
    right_pil = master_pil.crop((mw - c_r, my, mw, my + 1)).convert("RGB")

    def _to_hex(rgb):
        return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"

    bg_rgb = _hex_to_rgba(screen_bg)[:3]
    top_cols = [(y, _to_hex(top_pil.getpixel((0, y)))) for y in range(c_t) if top_pil.getpixel((0, y)) != bg_rgb and top_pil.getpixel((0, y)) != (255, 255, 255)]
    bot_cols = [(y, _to_hex(bot_pil.getpixel((0, y)))) for y in range(c_b) if bot_pil.getpixel((0, y)) != bg_rgb and bot_pil.getpixel((0, y)) != (255, 255, 255)]
    left_cols = [(x, _to_hex(left_pil.getpixel((x, 0)))) for x in range(c_l) if left_pil.getpixel((x, 0)) != bg_rgb and left_pil.getpixel((x, 0)) != (255, 255, 255)]
    right_cols = [(x, _to_hex(right_pil.getpixel((x, 0)))) for x in range(c_r) if right_pil.getpixel((x, 0)) != bg_rgb and right_pil.getpixel((x, 0)) != (255, 255, 255)]

    slices = {
        "c_l": c_l,
        "c_r": c_r,
        "c_t": c_t,
        "c_b": c_b,
        "tl": master_pil.crop((0, 0, c_l, c_t)),
        "tr": master_pil.crop((mw - c_r, 0, mw, c_t)),
        "bl": master_pil.crop((0, mh - c_b, c_l, mh)),
        "br": master_pil.crop((mw - c_r, mh - c_b, mw, mh)),
        "top_lines": top_cols,
        "bot_lines": bot_cols,
        "left_lines": left_cols,
        "right_lines": right_cols,
    }
    _9SLICE_CACHE[key] = slices
    return slices


class _FloatingCard(tk.Canvas):
    """Card branco flutuante com cantos 9-slice + bordas vetoriais (<0.05ms por resize, zero churn)."""

    def __init__(
        self,
        parent,
        width: int | None = None,
        pad_x: int = 16,
        pad_top: int = 14,
        pad_bot: int = 18,
        radius: int = 14,
        alpha: int = 24,
        screen_bg: str = "#F6F4ED",
    ):
        kw = {"width": width} if width is not None else {}
        super().__init__(parent, bg=screen_bg, bd=0, highlightthickness=0, **kw)
        self._pad_x = pad_x
        self._pad_top = pad_top
        self._pad_bot = pad_bot
        self._radius = radius
        self._alpha = alpha
        self._screen_bg = screen_bg
        self._last_size = (0, 0)
        self._last_body_size = (0, 0)
        self._drag_fast_mode = False
        self._hq_job = None
        self._slices = _get_floating_9slice_master(pad_x, pad_top, pad_bot, radius, alpha, screen_bg)
        top_ref = self.winfo_toplevel()
        sh_key = (pad_x, pad_top, pad_bot, radius, alpha, screen_bg)
        shared_corners = getattr(top_ref, "_fc_shared_corners", None)
        if shared_corners is None:
            shared_corners = {}
            top_ref._fc_shared_corners = shared_corners
        if sh_key not in shared_corners:
            shared_corners[sh_key] = {
                k: ImageTk.PhotoImage(self._slices[k], master=top_ref)
                for k in ("tl", "tr", "bl", "br")
            }
        self._corner_imgs = shared_corners[sh_key]

        s = self._slices
        self._id_center = self.create_rectangle(0, 0, 1, 1, fill="#FFFFFF", outline="")
        self._top_ids = [(y, self.create_line(0, 0, 1, 0, fill=col, width=1)) for y, col in s["top_lines"]]
        self._bot_ids = [(y, self.create_line(0, 0, 1, 0, fill=col, width=1)) for y, col in s["bot_lines"]]
        self._left_ids = [(x, self.create_line(0, 0, 0, 1, fill=col, width=1)) for x, col in s["left_lines"]]
        self._right_ids = [(x, self.create_line(0, 0, 0, 1, fill=col, width=1)) for x, col in s["right_lines"]]
        self._id_tl = self.create_image(0, 0, image=self._corner_imgs["tl"], anchor="nw")
        self._id_tr = self.create_image(0, 0, image=self._corner_imgs["tr"], anchor="nw")
        self._id_bl = self.create_image(0, 0, image=self._corner_imgs["bl"], anchor="nw")
        self._id_br = self.create_image(0, 0, image=self._corner_imgs["br"], anchor="nw")

        self.body = tk.Frame(self, bg="#FFFFFF", bd=0, highlightthickness=0)
        self._body_inset = max(6, int(round(radius * 0.35)) + 1)
        ox = pad_x + self._body_inset
        oy = pad_top + self._body_inset
        self._win_id = None
        # place() nativo garante que o container interno acompanhe o card no mesmo passo sem atraso de create_window
        self.body.place(
            x=ox,
            y=oy,
            relwidth=1.0,
            width=-2 * ox,
            relheight=1.0,
            height=-(pad_top + pad_bot + 2 * self._body_inset),
        )
        self.bind("<Configure>", self._on_configure)
        self.bind("<Destroy>", lambda _e: self._cancel_hq_job(), add="+")

    def _cancel_hq_job(self):
        if getattr(self, "_hq_job", None) is not None:
            try:
                self.after_cancel(self._hq_job)
            except Exception:
                pass
            self._hq_job = None

    def _is_native_resizing(self) -> bool:
        try:
            return bool(getattr(self.winfo_toplevel(), "_in_native_resize", False))
        except Exception:
            return False

    def _upgrade_hq(self):
        self._hq_job = None
        if not self.winfo_exists():
            return
        if self._is_native_resizing():
            self._hq_job = self.after(60, self._upgrade_hq)
            return
        self.restore_shadow_chrome()

    def restore_shadow_chrome(self):
        """Restaura os cantos arredondados e sombra suave após o arraste."""
        self._cancel_hq_job()
        if not self.winfo_exists():
            return
        w = int(self.winfo_width() or 0)
        h = int(self.winfo_height() or 0)
        if w >= 48 and h >= 48 and (self._drag_fast_mode or (w, h) != self._last_size):
            self._last_size = (0, 0)
            self._paint_chrome(w, h, fast=False)

    def _on_configure(self, event):
        w, h = int(event.width or 0), int(event.height or 0)
        if w < 48 or h < 48 or (w, h) == self._last_size:
            return
        self._paint_chrome(w, h, fast=self._is_native_resizing())

    def _paint_chrome(self, w: int, h: int, fast: bool = False):
        self._last_size = (w, h)
        s = self._slices
        c_l, c_r, c_t, c_b = s["c_l"], s["c_r"], s["c_t"], s["c_b"]
        x_end = max(c_l + 1, w - c_r)
        y_end = max(c_t + 1, h - c_b)

        self.coords(self._id_center, self._pad_x + 1, self._pad_top + 1, w - self._pad_x - 1, h - self._pad_bot - 1)
        self.coords(self._id_tl, 0, 0)
        self.coords(self._id_tr, w - c_r, 0)
        self.coords(self._id_bl, 0, h - c_b)
        self.coords(self._id_br, w - c_r, h - c_b)

        for y_off, lid in self._top_ids:
            self.coords(lid, c_l, y_off, x_end, y_off)
        y_base_b = h - c_b
        for y_off, lid in self._bot_ids:
            yy = y_base_b + y_off
            self.coords(lid, c_l, yy, x_end, yy)
        for x_off, lid in self._left_ids:
            self.coords(lid, x_off, c_t, x_off, y_end)
        x_base_r = w - c_r
        for x_off, lid in self._right_ids:
            xx = x_base_r + x_off
            self.coords(lid, xx, c_t, xx, y_end)


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


_LAYERED_SHADOW_CACHE: dict[tuple[int, int, int], tuple[int, int, bytes]] = {}


class _LayeredPopupShadow:
    """Janela de sombra RGBA por pixel via Win32 UpdateLayeredWindow (transparente real)."""

    def __init__(self, pop: tk.Toplevel, top_win, alpha: int = 20, blur: float = 1.05):
        self._pop = pop
        self._top_win = top_win
        self._alpha = int(alpha)
        self._blur = float(blur)
        self._pad_x = 18
        self._pad_t = 12
        self._pad_b = 20
        self._sh_win: tk.Toplevel | None = None
        if sys.platform != "win32":
            return
        try:
            sh = tk.Toplevel(top_win)
            sh.overrideredirect(True)
            sh.withdraw()
            sh.update_idletasks()
            _set_win32_owner(sh, top_win)
            u32 = ctypes.windll.user32
            hwnd = u32.GetAncestor(sh.winfo_id(), 2) or sh.winfo_id()
            get_long = getattr(u32, "GetWindowLongPtrW", u32.GetWindowLongW)
            set_long = getattr(u32, "SetWindowLongPtrW", u32.SetWindowLongW)
            get_long.argtypes = [wintypes.HWND, ctypes.c_int]
            get_long.restype = ctypes.c_ssize_t
            set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            set_long.restype = ctypes.c_ssize_t
            ex = get_long(hwnd, -20)
            ex |= 0x00080000 | 0x00000020 | 0x00000080 | 0x08000000
            set_long(hwnd, -20, ex)
            self._sh_win = sh
            self._sh_hwnd = hwnd
            self._last_sh_key = None
            pop.bind("<Destroy>", lambda _e: self.destroy(), add="+")
        except Exception:
            self._sh_win = None
            self._sh_hwnd = None
            self._last_sh_key = None

    def move(self, card_x: int, card_y: int):
        """Move instantaneamente a janela de sombra via Win32 SetWindowPos."""
        if self._sh_win is None or not self._sh_win.winfo_exists():
            return
        try:
            ox = int(card_x) - getattr(self, "_pad_x", 18)
            oy = int(card_y) - getattr(self, "_pad_t", 12)
            if sys.platform == "win32" and getattr(self, "_sh_hwnd", None):
                ctypes.windll.user32.SetWindowPos(
                    self._sh_hwnd,
                    0,
                    ox,
                    oy,
                    0,
                    0,
                    0x0001 | 0x0004 | 0x0010,
                )
            else:
                self._sh_win.geometry(f"+{ox}+{oy}")
        except Exception:
            pass

    def update(self, card_x: int, card_y: int, card_w: int, card_h: int, radius: int = 10, do_idle: bool = True):
        if self._sh_win is None or not self._sh_win.winfo_exists():
            return
        try:
            sh_key = (int(card_w), int(card_h), int(radius), getattr(self, "_alpha", 20), getattr(self, "_blur", 1.05))
            if self._last_sh_key == sh_key and self._sh_win.winfo_ismapped():
                self.move(card_x, card_y)
                return
            self._last_sh_key = sh_key
            pad_x = getattr(self, "_pad_x", 18)
            pad_t = getattr(self, "_pad_t", 12)
            pad_b = getattr(self, "_pad_b", 20)
            ox = card_x - pad_x
            oy = card_y - pad_t

            cached = _LAYERED_SHADOW_CACHE.get(sh_key)
            if cached is not None:
                ow, oh, bgra = cached
            else:
                if len(_LAYERED_SHADOW_CACHE) > 48:
                    _LAYERED_SHADOW_CACHE.clear()
                ow = int(card_w) + 2 * pad_x
                oh = int(card_h) + pad_t + pad_b
                # 1/4 da resolução com margem ampla evita qualquer recorte retangular do GaussianBlur
                sw = max(24, ow // 4)
                sh_h = max(24, oh // 4)
                sx_pad = pad_x * 0.25
                st_pad = (pad_t + 2) * 0.25
                im = Image.new("RGBA", (sw, sh_h), (0, 0, 0, 0))
                d = ImageDraw.Draw(im)
                d.rounded_rectangle(
                    [sx_pad, st_pad, sx_pad + card_w * 0.25, st_pad + card_h * 0.25],
                    radius=max(1.0, radius * 0.25),
                    fill=(15, 23, 42, getattr(self, "_alpha", 20)),
                )
                im = im.filter(ImageFilter.GaussianBlur(radius=getattr(self, "_blur", 1.05)))
                im = im.resize((ow, oh), Image.Resampling.BILINEAR)
                r, g, b, a = im.convert("RGBa").split()
                bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()
                _LAYERED_SHADOW_CACHE[sh_key] = (ow, oh, bgra)

            self._sh_win.geometry(f"{ow}x{oh}{ox:+d}{oy:+d}")
            if do_idle:
                self._sh_win.update_idletasks()

            u32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32
            sdc = u32.GetDC(0)
            mdc = gdi32.CreateCompatibleDC(sdc)

            bmi = _BITMAPINFOHEADER()
            bmi.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
            bmi.biWidth = ow
            bmi.biHeight = -oh
            bmi.biPlanes = 1
            bmi.biBitCount = 32
            bmi.biCompression = 0

            bits = ctypes.c_void_p()
            hbmp = gdi32.CreateDIBSection(sdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
            if hbmp and bits.value:
                ctypes.memmove(bits.value, bgra, len(bgra))
                old = gdi32.SelectObject(mdc, hbmp)
                pt_dst = wintypes.POINT(ox, oy)
                sz = wintypes.SIZE(ow, oh)
                pt_src = wintypes.POINT(0, 0)
                blend = _BLENDFUNCTION(0, 0, 255, 1)
                u32.UpdateLayeredWindow(
                    self._sh_hwnd,
                    sdc,
                    ctypes.byref(pt_dst),
                    ctypes.byref(sz),
                    mdc,
                    ctypes.byref(pt_src),
                    0,
                    ctypes.byref(blend),
                    0x00000002,
                )
                gdi32.SelectObject(mdc, old)
                gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(mdc)
            u32.ReleaseDC(0, sdc)
            if not self._sh_win.winfo_ismapped():
                u32.ShowWindow(self._sh_hwnd, 4)  # SW_SHOWNOACTIVATE: já pintado com alfa por pixel
            if self._pop.winfo_ismapped():
                self._sh_win.lift(self._top_win)
                self._pop.lift(self._sh_win)
            else:
                self._sh_win.lift(self._top_win)
        except Exception:
            pass

    def destroy(self):
        if self._sh_win is not None:
            try:
                if self._sh_win.winfo_exists():
                    self._sh_win.destroy()
            except Exception:
                pass
            self._sh_win = None
