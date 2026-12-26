"""
PDV - Ponto de Venda
Tela: Acompanhar Cupom (métricas de clientes/adesão, gráfico de barras verticais, tendência & projeção, cenários, regras e produtos)
Visual limpo com cards brancos flutuantes sem bordas, sombras transparentes 4x BOX e texto ClearType.
"""

import math
import re
import tkinter as tk
import tkinter.font as tkfont

from PIL import Image, ImageDraw, ImageTk

from config import COLORS
from data.cupons_db import get_all_cupom_regras, get_all_cupons, get_cupom_sales_details
from data.produtos_db import get_all_produtos
from pages.area_admin import (
    _CrispText,
    _FloatingCard,
    _PillButton,
    _ThinScrollbar,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _make_box_pil,
)

_BG_SCREEN = COLORS.get("bg_screen", "#F6F4ED")
_EMERALD = "#14532D"
_EMERALD_HOVER = "#166534"
_BLUE = "#1D4ED8"
_AMBER = "#D97706"
_SLATE = "#334155"


def _fmt_brl(val: float) -> str:
    v = float(val or 0.0)
    s = f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if v < 0 else ''}R$ {s}"


def _fmt_num(val: float) -> str:
    v = float(val or 0.0)
    if abs(v - round(v)) < 1e-6:
        return str(int(round(v)))
    return f"{v:.2f}".replace(".", ",")


def _make_donut_img(size: int, pct: float, active_hex: str, track_hex: str = "#E2E8F0", master=None):
    """Desenha um anel donut 4x supersampled com downscale LANCZOS."""
    sc = 4
    S = size * sc
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = 4 * sc
    thick = 18 * sc
    box = [pad, pad, S - pad - 1, S - pad - 1]
    d.arc(box, start=0, end=360, fill=_hex_to_rgba(track_hex), width=thick)
    p = max(0.0, min(1.0, float(pct)))
    if p >= 0.999:
        d.arc(box, start=0, end=360, fill=_hex_to_rgba(active_hex), width=thick)
    elif p > 0.0:
        d.arc(box, start=-90, end=-90 + p * 360.0, fill=_hex_to_rgba(active_hex), width=thick)
    return ImageTk.PhotoImage(im.resize((size, size), Image.Resampling.LANCZOS), master=master)


def _make_top_rounded_bar_pil(w: int, h: int, color_hex: str, radius: int = 8) -> Image.Image:
    """Barra vertical PIL com topo arredondado 4x LANCZOS."""
    sc = 4
    iw, ih = max(6, int(w)), max(6, int(h))
    W, H = iw * sc, ih * sc
    rad = max(2, min(int(radius * sc), W // 2 - 1, H // 2 - 1))
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = _hex_to_rgba(color_hex)
    d.rounded_rectangle([0, 0, W - 1, H + rad], radius=rad, fill=col)
    return im.resize((iw, ih), Image.Resampling.LANCZOS)


def _make_top_rounded_bar_img(w: int, h: int, color_hex: str, radius: int = 8, master=None):
    return ImageTk.PhotoImage(_make_top_rounded_bar_pil(w, h, color_hex, radius=radius), master=master)


def _make_dot_img(size: int, color_hex: str, master=None):
    """Bolinha vetorial anti-aliased 4x LANCZOS para substituir create_oval serrilhado."""
    sc = 4
    S = max(4, int(size)) * sc
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = sc * 0.5
    d.ellipse([pad, pad, S - 1 - pad, S - 1 - pad], fill=_hex_to_rgba(color_hex))
    return ImageTk.PhotoImage(im.resize((size, size), Image.Resampling.LANCZOS), master=master)


def _draw_aa_polyline(draw: ImageDraw.ImageDraw, pts: list[tuple[float, float]], color_rgba, width_px: float, sc: int = 4):
    """Desenha polilinha contínua suave em escala supersampled com junções circulares."""
    if len(pts) < 2:
        return
    w_s = max(2, int(round(width_px * sc)))
    r = w_s / 2.0
    s_pts = [(x * sc, y * sc) for x, y in pts]
    for i in range(len(s_pts) - 1):
        x0, y0 = s_pts[i]
        x1, y1 = s_pts[i + 1]
        draw.line([(x0, y0), (x1, y1)], fill=color_rgba, width=w_s)
    for px, py in s_pts:
        draw.ellipse([px - r, py - r, px + r, py + r], fill=color_rgba)


def _draw_aa_dashed_polyline(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    color_rgba,
    width_px: float,
    dash_px: float = 6.5,
    gap_px: float = 4.5,
    sc: int = 4,
):
    """Desenha polilinha tracejada contínua ao longo de múltiplos segmentos em 4x supersampling."""
    if len(pts) < 2:
        return
    w_s = max(2, int(round(width_px * sc)))
    r = w_s / 2.0
    dash_s = dash_px * sc
    gap_s = gap_px * sc
    cycle_s = dash_s + gap_s

    dist_acc = 0.0
    for i in range(len(pts) - 1):
        x0, y0 = pts[i][0] * sc, pts[i][1] * sc
        x1, y1 = pts[i + 1][0] * sc, pts[i + 1][1] * sc
        seg_len = math.hypot(x1 - x0, y1 - y0)
        if seg_len < 1e-3:
            continue
        ux, uy = (x1 - x0) / seg_len, (y1 - y0) / seg_len
        phase = dist_acc % cycle_s
        start_k = -1 if phase > 0 else 0
        end_k = int(math.ceil((seg_len + phase) / cycle_s)) + 1
        for k in range(start_k, end_k):
            a = max(0.0, k * cycle_s - phase)
            b = min(seg_len, k * cycle_s - phase + dash_s)
            if b > a + 0.5:
                ax, ay = x0 + ux * a, y0 + uy * a
                bx, by = x0 + ux * b, y0 + uy * b
                draw.line([(ax, ay), (bx, by)], fill=color_rgba, width=w_s)
                draw.ellipse([ax - r, ay - r, ax + r, ay + r], fill=color_rgba)
                draw.ellipse([bx - r, by - r, bx + r, by + r], fill=color_rgba)
        dist_acc += seg_len


_BOX_CORNER_CACHE: dict[tuple, dict] = {}
_BAR_PIL_CACHE: dict[tuple, Image.Image] = {}
_LEGEND_SWATCH_PIL_CACHE: dict[tuple, Image.Image] = {}


def _get_box_corners_pil(radius: int, bg_hex: str, border_hex: str, parent_bg: str):
    """Gera cantos 4x LANCZOS cacheados para tiles responsivos sem alocação PIL no resize."""
    key = (int(radius), bg_hex, border_hex, parent_bg)
    if key in _BOX_CORNER_CACHE:
        return _BOX_CORNER_CACHE[key]
    r = max(2, int(radius))
    s = r + 2
    size = s * 2 + 12
    sc = 4
    W, H = size * sc, size * sc
    im = Image.new("RGBA", (W, H), _hex_to_rgba(parent_bg))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(
        [0, 0, W - 1, H - 1],
        radius=r * sc,
        fill=_hex_to_rgba(bg_hex),
        outline=_hex_to_rgba(border_hex),
        width=sc,
    )
    res = im.resize((size, size), Image.Resampling.LANCZOS)
    corners = {
        "s": s,
        "tl": res.crop((0, 0, s, s)),
        "tr": res.crop((size - s, 0, size, s)),
        "bl": res.crop((0, size - s, s, size)),
        "br": res.crop((size - s, size - s, size, size)),
    }
    _BOX_CORNER_CACHE[key] = corners
    return corners


def _get_bar_photo(bar_w: int, bh: int, col_b: str, master, local_cache: dict):
    key = (int(bar_w), int(bh), col_b)
    if key in local_cache:
        return local_cache[key]
    pil_im = _BAR_PIL_CACHE.get(key)
    if pil_im is None:
        if len(_BAR_PIL_CACHE) > 128:
            _BAR_PIL_CACHE.clear()
        pil_im = _make_top_rounded_bar_pil(bar_w, bh, col_b, radius=7)
        _BAR_PIL_CACHE[key] = pil_im
    im = ImageTk.PhotoImage(pil_im, master=master)
    local_cache[key] = im
    return im


def _get_legend_swatch_photo(dashed: bool, col_hex: str, master):
    key = (bool(dashed), col_hex)
    pil_im = _LEGEND_SWATCH_PIL_CACHE.get(key)
    if pil_im is None:
        sc = 4
        w, h = 20, 8
        im = Image.new("RGBA", (w * sc, h * sc), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        cy = h / 2.0
        if dashed:
            _draw_aa_dashed_polyline(d, [(1.0, cy), (float(w - 1), cy)], _hex_to_rgba(col_hex), width_px=2.4, dash_px=4.8, gap_px=3.2, sc=sc)
        else:
            _draw_aa_polyline(d, [(1.0, cy), (float(w - 3), cy)], _hex_to_rgba(col_hex), width_px=2.4, sc=sc)
        pil_im = im.resize((w, h), Image.Resampling.LANCZOS)
        _LEGEND_SWATCH_PIL_CACHE[key] = pil_im
    return ImageTk.PhotoImage(pil_im, master=master)


def _create_box_group(
    cv: tk.Canvas,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    radius: int = 8,
    bg_hex: str = "#FAF8F4",
    border_hex: str = "#E4E1DA",
    parent_bg: str = "#FFFFFF",
):
    """Desenha um retângulo arredondado 4x reutilizável dentro de um Canvas pai."""
    corners = _get_box_corners_pil(radius, bg_hex, border_hex, parent_bg)
    if not hasattr(cv, "_box_corner_imgs"):
        cv._box_corner_imgs = {}
    key = (int(radius), bg_hex, border_hex, parent_bg)
    if key not in cv._box_corner_imgs:
        cv._box_corner_imgs[key] = {
            k: ImageTk.PhotoImage(corners[k], master=cv) for k in ("tl", "tr", "bl", "br")
        }
    ci = cv._box_corner_imgs[key]
    rect = cv.create_rectangle(x0, y0, max(x0 + 8, x1 - 1), max(y0 + 8, y1 - 1), fill=bg_hex, outline=border_hex, width=1)
    id_tl = cv.create_image(x0, y0, image=ci["tl"], anchor="nw")
    id_tr = cv.create_image(x1, y0, image=ci["tr"], anchor="ne")
    id_bl = cv.create_image(x0, y1, image=ci["bl"], anchor="sw")
    id_br = cv.create_image(x1, y1, image=ci["br"], anchor="se")
    return (rect, id_tl, id_tr, id_bl, id_br)


def _move_box_group(cv: tk.Canvas, grp: tuple, x0: float, y0: float, x1: float, y1: float):
    rect, id_tl, id_tr, id_bl, id_br = grp
    cv.coords(rect, x0, y0, max(x0 + 8, x1 - 1), max(y0 + 8, y1 - 1))
    cv.coords(id_tl, x0, y0)
    cv.coords(id_tr, x1, y0)
    cv.coords(id_bl, x0, y1)
    cv.coords(id_br, x1, y1)


def _make_info_box_canvas(parent, width: int | None = None, height: int = 50, bg_hex: str = "#FAF8F4", border_hex: str = "#E4E1DA", radius: int = 8, parent_bg: str = "#FFFFFF"):
    """Canvas responsivo instantâneo (<0.05ms por resize) com cantos 4x cacheados."""
    cv = tk.Canvas(parent, width=width or 10, height=height, bg=parent_bg, bd=0, highlightthickness=0)
    corners = _get_box_corners_pil(radius, bg_hex, border_hex, parent_bg)
    c_imgs = {k: ImageTk.PhotoImage(corners[k], master=cv) for k in ("tl", "tr", "bl", "br")}
    rect_id = cv.create_rectangle(0, 0, max(20, width or 180) - 1, height - 1, fill=bg_hex, outline=border_hex, width=1, tags=("box_bg",))
    id_tl = cv.create_image(0, 0, image=c_imgs["tl"], anchor="nw", tags=("box_bg",))
    id_tr = cv.create_image(max(20, width or 180), 0, image=c_imgs["tr"], anchor="ne", tags=("box_bg",))
    id_bl = cv.create_image(0, height, image=c_imgs["bl"], anchor="sw", tags=("box_bg",))
    id_br = cv.create_image(max(20, width or 180), height, image=c_imgs["br"], anchor="se", tags=("box_bg",))
    cv._box_cfg = {"last_w": 0, "c_imgs": c_imgs, "right_items": []}

    def _redraw(nw: int | None = None):
        cw = int(nw or cv.winfo_width() or width or 180)
        if cw < 24 or cv._box_cfg["last_w"] == cw:
            return
        cv._box_cfg["last_w"] = cw
        cv.coords(rect_id, 0, 0, cw - 1, height - 1)
        cv.coords(id_tr, cw, 0)
        cv.coords(id_br, cw, height)
        for iid, r_pad, yy in cv._box_cfg["right_items"]:
            cv.coords(iid, cw - r_pad, yy)
        cv.tag_lower("box_bg")

    cv.bind("<Configure>", lambda e: _redraw(e.width))
    if width:
        _redraw(width)
    return cv


def compute_cupom_analytics(cupom: dict) -> dict:
    """Calcula métricas, séries para gráficos, cenários, regras e produtos de um cupom."""
    cup = dict(cupom or {})
    cod = str(cup.get("codigo") or "CUPOM").strip().upper()
    cat = str(cup.get("categoria") or "Geral").strip()
    cli = str(cup.get("cliente_especifico") or "").strip()
    if not cli and "(" in cat:
        cli = cat.split("(", 1)[1].rsplit(")", 1)[0].strip()

    ind = str(cup.get("cliente_indicado") or "").strip()
    desc_s = str(cup.get("descricao") or "").strip()
    if not ind and "→" in desc_s:
        ind = desc_s.split("→", 1)[1].strip()

    val_s = str(cup.get("validade") or "7 dias (a partir de agora)").strip()
    nums = re.findall(r"\d+", val_s)
    camp = str(cup.get("campanha") or "").strip()
    is_cli = bool(cli) or "espec" in cat.lower()
    if camp not in ("Indique e Ganhe", "Outros"):
        if is_cli:
            looks_ind = bool(ind) or "indica" in desc_s.lower() or "indique" in cod.lower() or "regra" in val_s.lower() or bool(cup.get("regras"))
            camp = "Indique e Ganhe" if looks_ind else "Outros"
        else:
            camp = "Cupom Geral"

    tipo = cup.get("tipo") or "Percentual (%)"
    valor = float(cup.get("valor") or 0.0)
    real_stats = get_cupom_sales_details(cup)
    usos = max(0, int(real_stats.get("usos") or cup.get("usos") or 0))
    descontado = max(0.0, float(real_stats.get("descontado") or cup.get("descontado") or 0.0))
    real_fat_liq = max(0.0, float(real_stats.get("fat_liq") or 0.0))
    real_pedidos_vals = list(real_stats.get("pedidos_valores") or [])
    real_prods_map = dict(real_stats.get("produtos") or {})
    ativo = bool(cup.get("ativo", True))

    if "Percentual" in tipo:
        desc_label = f"Percentual ({_fmt_num(valor)}%)"
    else:
        desc_label = f"Fixo ({_fmt_brl(valor)})"

    # Métricas financeiras consistentes com vendas reais (ou fallback se histórico sintético)
    if descontado <= 0 and usos <= 0:
        fat_liq = 0.0
        venda_bruta = 0.0
        base_sem_cupom = 0.0
        variacao_pct = 0.0
        retorno_x = 0.0
        pedidos_indicado = 0
    elif real_fat_liq > 0:
        fat_liq = round(real_fat_liq, 2)
        venda_bruta = round(fat_liq + descontado, 2)
        base_sem_cupom = round(fat_liq * 1.12, 2)
        variacao_pct = round(((fat_liq - base_sem_cupom) / base_sem_cupom) * 100.0, 0) if base_sem_cupom > 0 else 0.0
        retorno_x = round(fat_liq / descontado, 1) if descontado > 0 else 0.0
        pedidos_indicado = usos
    elif "Percentual" in tipo and valor > 0:
        pct = max(1.0, min(95.0, valor))
        venda_bruta = round(descontado / (pct / 100.0), 2)
        fat_liq = round(max(0.0, venda_bruta - descontado), 2)
        base_sem_cupom = round(fat_liq * 1.12, 2)
        variacao_pct = round(((fat_liq - base_sem_cupom) / base_sem_cupom) * 100.0, 0) if base_sem_cupom > 0 else 0.0
        retorno_x = round(fat_liq / descontado, 1) if descontado > 0 else 0.0
        pedidos_indicado = usos
    else:
        # Valor Fixo (R$)
        retorno_base = 2.6
        fat_liq = round(descontado * retorno_base, 2) if descontado > 0 else round(max(valor, 25.0) * usos * 2.0, 2)
        venda_bruta = round(fat_liq + descontado, 2)
        base_sem_cupom = round(fat_liq / 0.85, 2)
        variacao_pct = round(((fat_liq - base_sem_cupom) / base_sem_cupom) * 100.0, 0) if base_sem_cupom > 0 else 0.0
        retorno_x = round(fat_liq / descontado, 1) if descontado > 0 else 0.0
        pedidos_indicado = max(1, round(descontado / valor)) if (camp == "Indique e Ganhe" and valor > 0 and descontado > 0) else usos

    # Dias de vigência
    if "regra" in val_s.lower() and len(nums) >= 2:
        dias_vig = max(1, int(nums[1]))
        prazo_regra = max(1, int(nums[0]))
    else:
        dias_vig = max(1, int(cup.get("validade_dias") or (nums[0] if nums else 7)))
        prazo_regra = int(cup.get("prazo_regra_dias") or 0)

    ritmo_ped = round(fat_liq / max(1, pedidos_indicado), 2) if fat_liq > 0 else round(max(valor * 2.5, 45.0), 2)
    cenario_conservador = round(max(fat_liq * 1.4, ritmo_ped * max(5, usos + 1)), 2) if (fat_liq > 0 or usos > 0) else round(ritmo_ped * 3, 2)
    meta_provavel = round(fat_liq * (1.0 + max(3, min(dias_vig, 20)) * 0.23), 2) if fat_liq > 0 else round(ritmo_ped * max(4, min(dias_vig, 10)), 2)
    teto_alcance = round(ritmo_ped * max(10, usos + 6), 2)

    # Série histórica (P1..P4) e projeção (+1..+3)
    if real_pedidos_vals:
        cum_vals = []
        acc_v = 0.0
        for pv in real_pedidos_vals:
            acc_v = round(acc_v + pv, 2)
            cum_vals.append(acc_v)
        if len(cum_vals) >= 4:
            hist_vals = cum_vals[-4:]
        else:
            hist_vals = ([0.0] * (4 - len(cum_vals))) + cum_vals
    elif fat_liq > 0:
        hist_vals = [
            round(fat_liq * 0.42, 2),
            round(fat_liq * 0.62, 2),
            round(fat_liq * 0.82, 2),
            round(fat_liq, 2),
        ]
    else:
        hist_vals = [0.0, 0.0, 0.0, 0.0]

    step_proj = max(12.0, (meta_provavel - hist_vals[-1]) / 3.0)
    proj_vals = [
        round(hist_vals[-1] + step_proj * 1.0, 2),
        round(hist_vals[-1] + step_proj * 2.0, 2),
        round(meta_provavel, 2),
    ]

    # Regras e Vínculos legíveis
    all_regras = {r["id"]: r for r in (get_all_cupom_regras(force_reload=False) or [])}
    regras_ids = [str(r) for r in (cup.get("regras") or []) if str(r).strip()]
    regras_bullets: list[str] = []
    if cli:
        regras_bullets.append(f"Cliente titular: {cli}")
    if ind:
        regras_bullets.append(f"Cliente novo indicado: {ind}")
    for rid in regras_ids:
        reg = all_regras.get(rid)
        regras_bullets.append(reg["nome"] if reg else rid)
    if prazo_regra > 0:
        regras_bullets.append(f"Prazo para cumprir regra: {prazo_regra} {'dia' if prazo_regra == 1 else 'dias'}")
    regras_bullets.append(f"Validade do cupom: {dias_vig} {'dia' if dias_vig == 1 else 'dias'}")
    if not regras_ids and not cli:
        regras_bullets.insert(0, "Cupom aberto: sem restrição de regras adicionais")

    # Produtos participantes legíveis
    part_modo = "especificos" if cup.get("participacao_produtos") == "especificos" else "todos"
    prod_ids = [str(p) for p in (cup.get("produtos_ids") or []) if p is not None and str(p).strip()]
    all_prods = {str(p.get("id")): p for p in (get_all_produtos(force_reload=False) or []) if isinstance(p, dict)}
    prod_bullets: list[str] = []
    if part_modo == "todos" or not prod_ids:
        prod_bullets = ["Todos os produtos cadastrados"]
        part_badge = "Todos"
    else:
        for pid in prod_ids:
            pr = all_prods.get(pid)
            prod_bullets.append(str(pr.get("nome") or f"Produto #{pid}") if pr else f"Produto #{pid}")
        part_badge = f"{len(prod_bullets)} {'item' if len(prod_bullets) == 1 else 'itens'}"

    return {
        "cupom": cup,
        "codigo": cod,
        "categoria": cat,
        "campanha": camp,
        "ativo": ativo,
        "desc_label": desc_label,
        "validade": val_s,
        "is_cli": is_cli,
        "cliente": cli,
        "indicado": ind,
        "usos": usos,
        "pedidos_indicado": pedidos_indicado,
        "descontado": descontado,
        "fat_liq": fat_liq,
        "venda_bruta": venda_bruta,
        "base_sem_cupom": base_sem_cupom,
        "variacao_pct": variacao_pct,
        "retorno_x": retorno_x,
        "dias_vig": dias_vig,
        "ritmo_ped": ritmo_ped,
        "cenario_conservador": cenario_conservador,
        "meta_provavel": meta_provavel,
        "teto_alcance": teto_alcance,
        "hist_vals": hist_vals,
        "proj_vals": proj_vals,
        "regras_bullets": regras_bullets,
        "prod_bullets": prod_bullets,
        "part_badge": part_badge,
        "prod_saidas": sorted(real_prods_map.items(), key=lambda kv: kv[1], reverse=True),
    }


class AcompanharCupomView(tk.Frame):
    """Sub-página completa de acompanhamento analítico de um cupom de desconto."""

    def __init__(self, parent, admin_page=None, app=None, cupom: dict | None = None):
        super().__init__(parent, bg=_BG_SCREEN)
        self._admin = admin_page
        self._app = app
        self._cupom = dict(cupom or {})
        self._chart_tab = "faturamento"  # "faturamento" | "desc_vs" | "produtos"
        self._tab_btns: dict[str, _PillButton] = {}
        self._img_refs: list = []
        self._card_rows: list[list[tuple]] = []

        self._build_ui()
        self.load_cupom(self._cupom)

    def _build_ui(self):
        self._sb = _ThinScrollbar(self, bg=_BG_SCREEN, width=9)
        self._sb.pack(side="right", fill="y", padx=(0, 3), pady=6)

        self._scroll_cv = tk.Canvas(self, bg=_BG_SCREEN, bd=0, highlightthickness=0)
        self._scroll_cv.pack(side="left", fill="both", expand=True)
        self._scroll_cv.configure(yscrollcommand=self._sb.set)
        self._sb._cmd = self._scroll_cv.yview

        self._body = tk.Frame(self._scroll_cv, bg=_BG_SCREEN)
        self._body_win = self._scroll_cv.create_window((0, 0), window=self._body, anchor="nw")

        self._scroll_state = {"w": 0, "sr_key": None}
        def _on_sc_cfg(e):
            if e.width != self._scroll_state["w"]:
                self._scroll_state["w"] = e.width
                self._scroll_cv.itemconfig(self._body_win, width=e.width)

        def _on_body_cfg(_e):
            key = (self._body.winfo_reqwidth(), self._body.winfo_reqheight())
            if key != self._scroll_state["sr_key"]:
                self._scroll_state["sr_key"] = key
                self._scroll_cv.configure(scrollregion=(0, 0, key[0], key[1]))

        self._scroll_cv.bind("<Configure>", _on_sc_cfg)
        self._body.bind("<Configure>", _on_body_cfg)
        self._scroll_cv.bind("<MouseWheel>", self._on_wheel)
        self.bind("<MouseWheel>", self._on_wheel)

    def _on_wheel(self, event):
        try:
            self._scroll_cv.yview_scroll(-1 * (event.delta // 120), "units")
        except Exception:
            pass

    def _bind_wheel_recursive(self, w):
        w.bind("<MouseWheel>", self._on_wheel, add="+")
        for ch in w.winfo_children():
            self._bind_wheel_recursive(ch)

    def refresh_data(self):
        """Recarrega o cupom atual a partir do disco e redesenha a página."""
        all_c = get_all_cupons(force_reload=True)
        cur_id = self._cupom.get("id")
        cur_cod = str(self._cupom.get("codigo") or "").upper()
        found = None
        for c in all_c:
            if (cur_id is not None and c.get("id") == cur_id) or (cur_cod and c.get("codigo") == cur_cod):
                found = c
                break
        if found is None and all_c:
            found = all_c[0]
        if found is not None:
            self._cupom = dict(found)
        self.load_cupom(self._cupom)

    def _new_card(self, parent, init_h: int = 200, padx: int = 12, pady: int = 10):
        fc = _FloatingCard(
            parent,
            radius=12,
            pad_x=8,
            pad_top=6,
            pad_bot=10,
            alpha=20,
            screen_bg=_BG_SCREEN,
        )
        fc.configure(height=init_h)
        fc.body.configure(padx=padx, pady=pady)
        overhead = 6 + 10 + 2 * fc._body_inset + 2
        return fc, overhead

    def _sync_all_card_heights(self):
        self.update_idletasks()
        for row_items in self._card_rows:
            max_h = 0
            for fc, overhead in row_items:
                try:
                    req_h = int(fc.body.winfo_reqheight()) + overhead
                    if req_h > max_h:
                        max_h = req_h
                except Exception:
                    pass
            if max_h > 48:
                for fc, _overhead in row_items:
                    try:
                        fc.configure(height=max_h)
                    except Exception:
                        pass

    def load_cupom(self, cupom: dict):
        self._cupom = dict(cupom or {})
        self._img_refs.clear()
        self._tab_btns.clear()
        self._card_rows.clear()
        for ch in self._body.winfo_children():
            ch.destroy()

        m = compute_cupom_analytics(self._cupom)
        wrap = tk.Frame(self._body, bg=_BG_SCREEN)
        wrap.pack(fill="both", expand=True, padx=10, pady=(6, 14))

        # ── Linha 1: Banner de identificação do cupom ────────────────────────
        fc_top, oh_top = self._new_card(wrap, init_h=82, padx=12, pady=8)
        fc_top.pack(fill="x", pady=(0, 2))
        self._card_rows.append([(fc_top, oh_top)])
        top_in = fc_top.body

        top_l = tk.Frame(top_in, bg="#FFFFFF")
        top_l.pack(side="left", fill="x", expand=True)
        _CrispText(
            top_l, text=f"{m['codigo']} • {m['categoria']}",
            font=_get_font(10.75, "semibold"), fg="#0F172A", bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            top_l, text=f"Campanha: {m['campanha']}",
            font=_get_font(8.8), fg="#64748B", bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 0))

        top_r = tk.Frame(top_in, bg="#FFFFFF")
        top_r.pack(side="right")
        self._build_pill_chip(top_r, f"Desconto: {m['desc_label']}").pack(side="left", padx=(0, 8))
        self._build_pill_chip(top_r, f"Validade: {m['validade']}").pack(side="left")

        # ── Linha 2: 2 Cards principais (Clientes + Barras Verticais) ─────────
        r2 = tk.Frame(wrap, bg=_BG_SCREEN)
        r2.pack(fill="x", pady=(0, 2))
        r2.columnconfigure(0, weight=1, uniform="ac_r2")
        r2.columnconfigure(1, weight=1, uniform="ac_r2")

        fc_cli, oh_cli = self._build_clients_card(r2, m)
        fc_cli.grid(row=0, column=0, sticky="nsew", padx=(0, 2))
        fc_bar, oh_bar = self._build_bars_card(r2, m)
        fc_bar.grid(row=0, column=1, sticky="nsew", padx=(2, 0))
        self._card_rows.append([(fc_cli, oh_cli), (fc_bar, oh_bar)])

        # ── Linha 3: Tendência & Projeção + Onde Podemos Atingir ──────────────
        r3 = tk.Frame(wrap, bg=_BG_SCREEN)
        r3.pack(fill="x", pady=(0, 2))
        r3.columnconfigure(0, weight=56, uniform="ac_r3")
        r3.columnconfigure(1, weight=44, uniform="ac_r3")

        fc_tr, oh_tr = self._build_trend_card(r3, m)
        fc_tr.grid(row=0, column=0, sticky="nsew", padx=(0, 2))
        fc_sc, oh_sc = self._build_scenarios_card(r3, m)
        fc_sc.grid(row=0, column=1, sticky="nsew", padx=(2, 0))
        self._card_rows.append([(fc_tr, oh_tr), (fc_sc, oh_sc)])

        # ── Linha 4: Regras e Vínculos + Produtos Participantes ───────────────
        r4 = tk.Frame(wrap, bg=_BG_SCREEN)
        r4.pack(fill="x")
        r4.columnconfigure(0, weight=1, uniform="ac_r4")
        r4.columnconfigure(1, weight=1, uniform="ac_r4")

        fc_b1, oh_b1 = self._build_bullets_card(
            r4, "Regras e Vínculos do Cupom",
            f"{len(m['regras_bullets'])} {'item' if len(m['regras_bullets']) == 1 else 'itens'}",
            m["regras_bullets"],
        )
        fc_b1.grid(row=0, column=0, sticky="nsew", padx=(0, 2))

        fc_b2, oh_b2 = self._build_bullets_card(
            r4, "Produtos Participantes",
            m["part_badge"],
            m["prod_bullets"],
        )
        fc_b2.grid(row=0, column=1, sticky="nsew", padx=(2, 0))
        self._card_rows.append([(fc_b1, oh_b1), (fc_b2, oh_b2)])

        self._sync_all_card_heights()
        self._bind_wheel_recursive(self._body)
        self._scroll_cv.yview_moveto(0.0)

    def _build_pill_chip(self, parent, text: str, bg_hex: str = "#FAF8F4", border_hex: str = "#E2E0DA", fg_hex: str = "#0F172A"):
        f_tp = _get_font(8.6, "semibold")
        tw = int(tkfont.Font(font=f_tp, root=parent).measure(text))
        pw = tw + 22
        ph = 26
        cv = tk.Canvas(parent, width=pw, height=ph, bg="#FFFFFF", bd=0, highlightthickness=0)
        bim = _make_box_img(pw, ph, 13, _hex_to_rgba(bg_hex), _hex_to_rgba(border_hex), 1.0, master=cv)
        self._img_refs.append(bim)
        cv.create_image(0, 0, image=bim, anchor="nw")
        _CrispText(cv, text=text, font=f_tp, fg=fg_hex, bg=bg_hex).place(relx=0.5, rely=0.5, anchor="center")
        return cv

    def _build_clients_card(self, parent, m: dict):
        fc, oh = self._new_card(parent, init_h=316, padx=12, pady=10)
        card = fc.body

        if m["campanha"] == "Indique e Ganhe":
            sub_txt = f"Cliente novo indicado: {m['indicado'] or 'Em aberto'} • Indicador: {m['cliente'] or '—'}"
            kpi_n = str(max(1, m["pedidos_indicado"]) if m["descontado"] > 0 else 0)
            kpi_sub = "cliente impulsionado" if kpi_n == "1" else "clientes impulsionados"
        elif m["is_cli"]:
            sub_txt = f"Cliente vinculado: {m['cliente'] or '—'} • Uso exclusivo"
            kpi_n = str(m["usos"])
            kpi_sub = "pedido realizado" if m["usos"] == 1 else "pedidos realizados"
        else:
            sub_txt = "Desempenho de adesão e recorrência em vendas com cupom"
            kpi_n = str(m["usos"])
            kpi_sub = "resgate registrado" if m["usos"] == 1 else "resgates registrados"

        ped_n = m["pedidos_indicado"]
        if m["campanha"] == "Indique e Ganhe":
            t1_title = f"Indicado: {m['indicado'] or 'Aguardando uso'}"
            t1_right = f"{ped_n} {'pedido' if ped_n == 1 else 'pedidos'}"
            t1_sub = f"Indicado por {m['cliente'] or '—'} • {_fmt_brl(m['fat_liq'])} em pedidos"
        elif m["is_cli"]:
            t1_title = f"Cliente: {m['cliente'] or '—'}"
            t1_right = f"{ped_n} {'pedido' if ped_n == 1 else 'pedidos'}"
            t1_sub = f"Total líquido gerado • {_fmt_brl(m['fat_liq'])}"
        else:
            t1_title = f"Resgates do cupom {m['codigo']}"
            t1_right = f"{m['usos']} {'uso' if m['usos'] == 1 else 'usos'}"
            t1_sub = f"Faturamento líquido atribuído • {_fmt_brl(m['fat_liq'])}"

        if ped_n <= 0:
            t2_title, t2_right, t2_sub = "Sem pedidos com o cupom ainda", "0 usos", "Aguardando o primeiro pedido"
            cont_lbl = "Sem resgates"
        elif ped_n == 1:
            t2_title, t2_right, t2_sub = "Sem continuidade no pedido", "1 pedido só", "Fez apenas o pedido inicial e não voltou a pedir"
            cont_lbl = "Não voltou a pedir"
        else:
            t2_title, t2_right, t2_sub = "Continuidade confirmada", f"{ped_n} pedidos", "Cliente voltou a comprar utilizando a campanha"
            cont_lbl = f"{ped_n} pedidos"

        ret_txt = f"{_fmt_num(m['retorno_x'])}x" if m["retorno_x"] > 0 else "—"
        t3_title = "Desconto dado vs. pedido"
        t3_right = "Bom retorno" if m["retorno_x"] >= 3.0 else ("Avaliar" if m["descontado"] > 0 else "—")
        t3_sub = f"{_fmt_brl(m['descontado'])} de desconto dado • retorno de {ret_txt}"

        tile_specs = [
            (_EMERALD, t1_title, t1_right, t1_sub),
            (_AMBER, t2_title, t2_right, t2_sub),
            (_SLATE, t3_title, t3_right, t3_sub),
        ]
        minis = [
            ("Desconto dado", _fmt_brl(m["descontado"])),
            ("Pedidos do indicado" if m["campanha"] == "Indique e Ganhe" else "Vendas com cupom", _fmt_brl(m["fat_liq"])),
            ("Continuidade", cont_lbl),
        ]

        cli_cv = tk.Canvas(card, height=270, bg="#FFFFFF", bd=0, highlightthickness=0)
        cli_cv.pack(fill="both", expand=True)

        # Cabeçalho desenhado no mesmo Canvas (zero child HWNDs)
        cli_cv.create_text(0, 0, text="Clientes Que Passaram a Pedir", font=_get_font(10.25, "semibold"), fill="#0F172A", anchor="nw")
        cli_cv.create_text(0, 21, text=sub_txt, font=_get_font(8.5), fill="#64748B", anchor="nw")
        kpi_n_id = cli_cv.create_text(520, -2, text=kpi_n, font=_get_font(15, "bold"), fill="#0F172A", anchor="ne")
        kpi_sub_id = cli_cv.create_text(520, 22, text=kpi_sub, font=_get_font(8.2), fill="#64748B", anchor="ne")

        # Donut à esquerda
        d_size = 132
        dim = _make_donut_img(d_size, 1.0 if ped_n > 0 else 0.0, _EMERALD, master=cli_cv)
        self._img_refs.append(dim)
        donut_cx, donut_cy = 6 + d_size // 2, 54 + d_size // 2
        cli_cv.create_image(donut_cx, donut_cy, image=dim, anchor="center")
        cli_cv.create_text(donut_cx, donut_cy - 10, text=str(ped_n), font=_get_font(14, "bold"), fill="#0F172A", anchor="center")
        cli_cv.create_text(donut_cx, donut_cy + 13, text="pedido feito" if ped_n == 1 else "pedidos feitos", font=_get_font(8.3), fill="#64748B", anchor="center")

        # 3 Tiles empilhados à direita
        tile_items = []
        for idx, (dot_c, tl, tr, ts) in enumerate(tile_specs):
            ty0 = 52 + idx * 52
            ty1 = ty0 + 46
            grp = _create_box_group(cli_cv, 154, ty0, 520, ty1, radius=8)
            dot_im = _make_dot_img(8, dot_c, master=cli_cv)
            self._img_refs.append(dot_im)
            dot_id = cli_cv.create_image(169, ty0 + 14, image=dot_im, anchor="center")
            tl_id = cli_cv.create_text(180, ty0 + 7, text=tl, font=_get_font(9, "semibold"), fill="#0F172A", anchor="nw")
            tr_id = cli_cv.create_text(508, ty0 + 7, text=tr, font=_get_font(8.8, "semibold"), fill="#0F172A", anchor="ne")
            ts_id = cli_cv.create_text(180, ty0 + 25, text=ts, font=_get_font(8.2), fill="#64748B", anchor="nw")
            tile_items.append((grp, dot_id, tl_id, tr_id, ts_id, ty0, ty1))

        # 3 Mini-KPIs no rodapé
        mini_items = []
        my0, my1 = 218, 270
        for mk, mv in minis:
            grp = _create_box_group(cli_cv, 0, my0, 160, my1, radius=8)
            mk_id = cli_cv.create_text(10, my0 + 8, text=mk, font=_get_font(8.2), fill="#64748B", anchor="nw")
            mv_id = cli_cv.create_text(10, my0 + 26, text=mv, font=_get_font(9.8, "bold"), fill="#0F172A", anchor="nw")
            mini_items.append((grp, mk_id, mv_id))

        cli_state = {"w": 0}
        def _on_cli_cfg(e=None):
            cw = int((e.width if e else 0) or cli_cv.winfo_width() or 520)
            if cw < 200 or cw == cli_state["w"]:
                return
            cli_state["w"] = cw
            cli_cv.coords(kpi_n_id, cw, -2)
            cli_cv.coords(kpi_sub_id, cw, 22)
            tx0 = 154
            for grp, _dot, _tl, tr_id, _ts, ty0, ty1 in tile_items:
                _move_box_group(cli_cv, grp, tx0, ty0, cw, ty1)
                cli_cv.coords(tr_id, cw - 12, ty0 + 7)
            gap = 8
            col_w = (cw - gap * 2) / 3.0
            for idx_m, (grp, mk_id, mv_id) in enumerate(mini_items):
                mx0 = round(idx_m * (col_w + gap))
                mx1 = cw if idx_m == 2 else round(mx0 + col_w)
                _move_box_group(cli_cv, grp, mx0, my0, mx1, my1)
                cli_cv.coords(mk_id, mx0 + 10, my0 + 8)
                cli_cv.coords(mv_id, mx0 + 10, my0 + 26)

        cli_cv.bind("<Configure>", _on_cli_cfg)
        return fc, oh

    def _build_bars_card(self, parent, m: dict):
        fc, oh = self._new_card(parent, init_h=316, padx=12, pady=10)
        card = fc.body

        _CrispText(
            card, text="Faturamento Por Conta do Desconto (Barras Verticais)",
            font=_get_font(10.25, "semibold"), fg="#0F172A", bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            card, text="Comparativo vertical de base sem cupom, venda bruta, desconto e líquido",
            font=_get_font(8.5), fg="#64748B", bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 8))

        tabs_row = tk.Frame(card, bg="#FFFFFF")
        tabs_row.pack(fill="x", pady=(0, 8))

        # Canvas único unificando gráfico de barras + 3 mini-KPIs no rodapé
        chart_cv = tk.Canvas(card, height=214, bg="#FFFFFF", bd=0, highlightthickness=0)
        chart_cv.pack(fill="both", expand=True)
        bar_slots = [
            {
                "img_id": chart_cv.create_image(0, 0, anchor="n"),
                "val_id": chart_cv.create_text(0, 0, text="", font=_get_font(8.6, "bold"), fill="#0F172A", anchor="center"),
                "lbl_id": chart_cv.create_text(0, 0, text="", font=_get_font(8.6, "semibold"), fill="#0F172A", anchor="center"),
                "sub_id": chart_cv.create_text(0, 0, text="", font=_get_font(8), fill="#64748B", anchor="center"),
                "last_key": None,
                "has_txt": False,
            }
            for _ in range(4)
        ]

        var_s = f"{int(m['variacao_pct']):+d}%" if m["base_sem_cupom"] > 0 else "0%"
        minis = [
            ("Faturamento líquido", _fmt_brl(m["fat_liq"])),
            ("Desconto concedido", _fmt_brl(m["descontado"])),
            ("Variação vs. base", var_s),
        ]
        bar_minis = []
        my0, my1 = 162, 214
        for mk, mv in minis:
            grp = _create_box_group(chart_cv, 0, my0, 160, my1, radius=8)
            mk_id = chart_cv.create_text(10, my0 + 8, text=mk, font=_get_font(8.2), fill="#64748B", anchor="nw")
            mv_id = chart_cv.create_text(10, my0 + 26, text=mv, font=_get_font(9.8, "bold"), fill="#0F172A", anchor="nw")
            bar_minis.append((grp, mk_id, mv_id))

        bar_state = {"last_key": None, "tab_dirty": True, "imgs": [None, None, None, None], "cache": {}, "mini_w": 0}

        def _get_bars_spec():
            if self._chart_tab == "faturamento":
                return [
                    ("Base sem cupom", "referência", m["base_sem_cupom"], _SLATE),
                    ("Venda bruta", "antes desconto", m["venda_bruta"], _BLUE),
                    ("Desconto", "abatimento", m["descontado"], _AMBER),
                    ("Fat. líquido", "após desconto", m["fat_liq"], _EMERALD),
                ]
            if self._chart_tab == "desc_vs":
                return [
                    ("Desconto dado", "investimento", m["descontado"], _AMBER),
                    ("Fat. líquido", "retorno real", m["fat_liq"], _EMERALD),
                    ("Meta campanha", f"em {m['dias_vig']} dias", m["meta_provavel"], _BLUE),
                    ("Teto estimado", "10+ usos", m["teto_alcance"], _SLATE),
                ]
            if m.get("prod_saidas"):
                cols = [_EMERALD, _BLUE, _SLATE, _AMBER]
                top_prods = m["prod_saidas"][:4]
                return [
                    (pname[:16], "com cupom", round(float(pval), 2), cols[i % 4])
                    for i, (pname, pval) in enumerate(top_prods)
                ]
            if len(m["prod_bullets"]) > 1 and m["prod_bullets"][0] != "Todos os produtos cadastrados":
                cols = [_EMERALD, _BLUE, _SLATE, _AMBER]
                n_p = min(4, len(m["prod_bullets"]))
                each_v = round(m["fat_liq"] / max(1, n_p), 2)
                return [
                    (m["prod_bullets"][i][:16], "participante", each_v, cols[i % 4])
                    for i in range(n_p)
                ]
            return [
                ("Todos produtos", "catálogo ativo", m["fat_liq"], _EMERALD),
                ("Ticket c/ cupom", "média por uso", m["ritmo_ped"], _BLUE),
                ("Desc. médio", "por resgate", round(m["descontado"] / max(1, m["usos"]), 2), _AMBER),
            ]

        def _draw_bars(_e=None):
            cw = int(chart_cv.winfo_width() or 480)
            ch_plot = 152
            if cw < 120:
                return
            if bar_state["mini_w"] != cw:
                bar_state["mini_w"] = cw
                gap = 8
                col_m = (cw - gap * 2) / 3.0
                for idx_m, (grp, mk_id, mv_id) in enumerate(bar_minis):
                    mx0 = round(idx_m * (col_m + gap))
                    mx1 = cw if idx_m == 2 else round(mx0 + col_m)
                    _move_box_group(chart_cv, grp, mx0, my0, mx1, my1)
                    chart_cv.coords(mk_id, mx0 + 10, my0 + 8)
                    chart_cv.coords(mv_id, mx0 + 10, my0 + 26)

            rkey = (cw, self._chart_tab)
            if not bar_state["tab_dirty"] and bar_state["last_key"] == rkey:
                return
            bar_state["last_key"] = rkey
            text_dirty = bar_state["tab_dirty"]
            bar_state["tab_dirty"] = False

            bars = _get_bars_spec()
            max_v = max([b[2] for b in bars] + [1.0])
            top_pad = 22
            bot_pad = 36
            avail_h = max(28, ch_plot - top_pad - bot_pad)
            col_w = cw / len(bars)
            bar_w = min(40, max(24, int(col_w * 0.28)))
            base_y = ch_plot - bot_pad

            for idx in range(4):
                slot = bar_slots[idx]
                if idx >= len(bars):
                    for k_id in ("img_id", "val_id", "lbl_id", "sub_id"):
                        chart_cv.itemconfigure(slot[k_id], state="hidden")
                    continue
                lbl_b, sub_b, val_b, col_b = bars[idx]
                cx = col_w * (idx + 0.5)
                bh = max(8, int(round((val_b / max_v) * avail_h))) if val_b > 0 else 8
                by0 = base_y - bh
                bkey = (bar_w, bh, col_b)
                if slot["last_key"] != bkey:
                    slot["last_key"] = bkey
                    bim = _get_bar_photo(bar_w, bh, col_b, master=chart_cv, local_cache=bar_state["cache"])
                    bar_state["imgs"][idx] = bim
                    chart_cv.itemconfigure(slot["img_id"], image=bim)
                for k_id in ("img_id", "val_id", "lbl_id", "sub_id"):
                    chart_cv.itemconfigure(slot[k_id], state="normal")
                chart_cv.coords(slot["img_id"], cx, by0)
                if text_dirty or not slot["has_txt"]:
                    slot["has_txt"] = True
                    chart_cv.itemconfigure(slot["val_id"], text=_fmt_brl(val_b))
                    chart_cv.itemconfigure(slot["lbl_id"], text=lbl_b)
                    chart_cv.itemconfigure(slot["sub_id"], text=sub_b)
                chart_cv.coords(slot["val_id"], cx, by0 - 11)
                chart_cv.coords(slot["lbl_id"], cx, base_y + 12)
                chart_cv.coords(slot["sub_id"], cx, base_y + 26)

        chart_cv.bind("<Configure>", _draw_bars)

        def _set_tab(tkey: str):
            self._chart_tab = tkey
            bar_state["tab_dirty"] = True
            for k_t, btn_t in self._tab_btns.items():
                act = (k_t == tkey)
                btn_t.set_style(
                    fg=_EMERALD if act else "#475569",
                    bg_hex="#EFF6F2" if act else "#FFFFFF",
                    hover_hex="#E5F1EA" if act else "#F8FAFC",
                    border_hex=_EMERALD if act else "#CBD5E1",
                )
            _draw_bars()

        tab_specs = [
            ("faturamento", "Faturamento"),
            ("desc_vs", "Desc. vs. Indicado" if m["campanha"] == "Indique e Ganhe" else "Desc. vs. Retorno"),
            ("produtos", "Saída Produtos"),
        ]
        for tkey, tlabel in tab_specs:
            act0 = (tkey == self._chart_tab)
            tb = _PillButton(
                tabs_row, text=tlabel, font=_get_font(8.5, "semibold"),
                fg=_EMERALD if act0 else "#475569",
                bg_hex="#EFF6F2" if act0 else "#FFFFFF",
                hover_hex="#E5F1EA" if act0 else "#F8FAFC",
                parent_bg="#FFFFFF",
                border_hex=_EMERALD if act0 else "#CBD5E1",
                radius=7, height=26, padx=10,
                command=lambda k=tkey: _set_tab(k),
            )
            tb.pack(side="left", padx=(0, 6))
            self._tab_btns[tkey] = tb

        return fc, oh

    def _build_trend_card(self, parent, m: dict):
        fc, oh = self._new_card(parent, init_h=258, padx=12, pady=10)
        card = fc.body

        hdr = tk.Frame(card, bg="#FFFFFF")
        hdr.pack(fill="x", pady=(0, 10))
        hdr_l = tk.Frame(hdr, bg="#FFFFFF")
        hdr_l.pack(side="left", fill="x", expand=True)
        _CrispText(hdr_l, text="Tendência da Campanha & Projeção", font=_get_font(10.25, "semibold"), fg="#0F172A", bg="#FFFFFF").pack(anchor="w")
        _CrispText(
            hdr_l, text="Histórico realizado (linha contínua) e projeção de evolução (linha tracejada)",
            font=_get_font(8.5), fg="#64748B", bg="#FFFFFF",
        ).pack(anchor="w", pady=(2, 0))

        hdr_r = tk.Frame(hdr, bg="#FFFFFF")
        hdr_r.pack(side="right")
        _CrispText(hdr_r, text=_fmt_brl(m["meta_provavel"]), font=_get_font(12, "bold"), fg=_EMERALD, bg="#FFFFFF").pack(anchor="e")
        _CrispText(hdr_r, text="projeção de faturamento líquido", font=_get_font(8.2), fg="#64748B", bg="#FFFFFF").pack(anchor="e")

        # Container com fundo bege suave #FAF8F4 instantâneo + gráfico AA reutilizável
        chart_h = 166
        chart_box = _make_info_box_canvas(card, height=chart_h, bg_hex="#FAF8F4", border_hex="#ECEAE4", radius=10, parent_bg="#FFFFFF")
        chart_box.pack(fill="x")

        x_pad = 36
        y_top = 24
        y_bot = chart_h - 48
        grid_h = max(40, y_bot - y_top)
        ly = chart_h - 15
        labels = ["P1", "P2", "P3", "P4", "+1", "+2", "+3"]
        all_v = m["hist_vals"] + m["proj_vals"]
        max_v = max(all_v + [1.0])
        ys_plot = [y_bot - (v / max_v) * (grid_h - 10) for v in all_v]

        grid_ids = [
            chart_box.create_line(x_pad - 12, int(round(y_top + grid_h * frac)), 520, int(round(y_top + grid_h * frac)), fill="#E8E5DD", width=1)
            for frac in (0.0, 0.33, 0.66, 1.0)
        ]
        plot_img_id = chart_box.create_image(0, 0, anchor="nw")

        f_leg = _get_font(8.2)
        leg1_w = int(tkfont.Font(font=f_leg, root=chart_box).measure("Realizado com cupom"))
        x_dash0 = 40 + leg1_w + 18
        sw_solid_im = _get_legend_swatch_photo(False, _EMERALD, master=chart_box)
        sw_dash_im = _get_legend_swatch_photo(True, _BLUE, master=chart_box)
        chart_box.create_image(16, ly, image=sw_solid_im, anchor="w")
        chart_box.create_image(x_dash0, ly, image=sw_dash_im, anchor="w")

        x_lbl_ids = [
            chart_box.create_text(0, y_bot + 14, text=lb, font=f_leg, fill="#64748B", anchor="center")
            for lb in labels
        ]
        chart_box.create_text(40, ly, text="Realizado com cupom", font=f_leg, fill="#475569", anchor="w")
        chart_box.create_text(x_dash0 + 26, ly, text="Projeção estimada", font=f_leg, fill="#475569", anchor="w")
        ritmo_id = chart_box.create_text(
            520, ly, text=f"Ritmo médio por pedido: {_fmt_brl(m['ritmo_ped'])}",
            font=f_leg, fill="#475569", anchor="e",
        )

        trend_state = {"size": (0, 0), "drawn_w": 0, "im": None, "job": None, "refs": (sw_solid_im, sw_dash_im)}

        def _render_plot_overlay(cw: int):
            trend_state["job"] = None
            if cw < 140 or trend_state["drawn_w"] == cw:
                return
            trend_state["drawn_w"] = cw

            px0 = max(1, x_pad - 12)
            py0 = max(1, y_top - 8)
            pw = max(24, cw - 2 * px0)
            ph = max(24, (y_bot + 9) - py0)

            sc = 4
            over = Image.new("RGBA", (pw * sc, ph * sc), (0, 0, 0, 0))
            od = ImageDraw.Draw(over)

            xs_loc = [(x_pad - px0) + (cw - 2 * x_pad) * (i / (len(labels) - 1)) for i in range(len(labels))]
            ys_loc = [y - py0 for y in ys_plot]
            hist_pts = [(xs_loc[i], ys_loc[i]) for i in range(4)]
            proj_pts = [(xs_loc[i], ys_loc[i]) for i in range(3, 7)]

            _draw_aa_polyline(od, hist_pts, _hex_to_rgba(_EMERALD), width_px=2.5, sc=sc)
            _draw_aa_dashed_polyline(od, proj_pts, _hex_to_rgba(_BLUE), width_px=2.5, dash_px=6.5, gap_px=4.2, sc=sc)

            ring_r = 5.4 * sc
            dot_r = 3.7 * sc
            bg_ring = _hex_to_rgba("#FAF8F4")
            for i in range(len(labels)):
                col_pt = _hex_to_rgba(_EMERALD if i < 4 else _BLUE)
                px_s, py_s = xs_loc[i] * sc, ys_loc[i] * sc
                od.ellipse([px_s - ring_r, py_s - ring_r, px_s + ring_r, py_s + ring_r], fill=bg_ring)
                od.ellipse([px_s - dot_r, py_s - dot_r, px_s + dot_r, py_s + dot_r], fill=col_pt)

            im_tk = ImageTk.PhotoImage(over.resize((pw, ph), Image.Resampling.LANCZOS), master=chart_box)
            trend_state["im"] = im_tk
            chart_box.coords(plot_img_id, px0, py0)
            chart_box.itemconfigure(plot_img_id, image=im_tk)

        def _draw_trend(event=None):
            cw = int((event.width if event else 0) or chart_box.winfo_width() or 560)
            ch = int((event.height if event else 0) or chart_h)
            if cw < 140 or (cw, ch) == trend_state["size"]:
                return
            trend_state["size"] = (cw, ch)

            # Move linhas de grade e textos imediatamente em <0.1ms
            for idx_g, gid in enumerate(grid_ids):
                gy = int(round(y_top + grid_h * (0.0, 0.33, 0.66, 1.0)[idx_g]))
                chart_box.coords(gid, x_pad - 12, gy, cw - x_pad + 12, gy)

            for i, tid in enumerate(x_lbl_ids):
                px = x_pad + (cw - 2 * x_pad) * (i / (len(labels) - 1))
                chart_box.coords(tid, px, y_bot + 14)
            chart_box.coords(ritmo_id, cw - 14, ly)

            # Renderização síncrona ao maximizar/abrir; debounce leve só durante arrasto contínuo de borda
            in_drag = bool(self._app and getattr(self._app, "_in_native_resize", False))
            if trend_state["im"] is None or not in_drag:
                if trend_state["job"] is not None:
                    try:
                        chart_box.after_cancel(trend_state["job"])
                    except Exception:
                        pass
                    trend_state["job"] = None
                _render_plot_overlay(cw)
            else:
                if trend_state["job"] is not None:
                    try:
                        chart_box.after_cancel(trend_state["job"])
                    except Exception:
                        pass
                trend_state["job"] = chart_box.after(30, lambda w_cur=cw: _render_plot_overlay(w_cur))

        chart_box.bind("<Configure>", _draw_trend, add="+")
        return fc, oh

    def _build_scenarios_card(self, parent, m: dict):
        fc, oh = self._new_card(parent, init_h=258, padx=12, pady=10)
        card = fc.body

        scenarios = [
            ("Cenário conservador", "Manutenção do ritmo atual de resgates", _fmt_brl(m["cenario_conservador"]), _EMERALD),
            ("Meta provável da campanha", f"Projeção em {m['dias_vig']} {'dia' if m['dias_vig'] == 1 else 'dias'} de vigência", _fmt_brl(m["meta_provavel"]), _BLUE),
            ("Teto de alcance estimado", "Baseado no limite de 10 usos do cupom", _fmt_brl(m["teto_alcance"]), _AMBER),
        ]
        sc_cv = tk.Canvas(card, height=220, bg="#FFFFFF", bd=0, highlightthickness=0)
        sc_cv.pack(fill="both", expand=True)

        sc_cv.create_text(0, 0, text="Onde Podemos Atingir", font=_get_font(10.25, "semibold"), fill="#0F172A", anchor="nw")
        sc_cv.create_text(0, 21, text="Potencial estimado com a campanha ativa", font=_get_font(8.5), fill="#64748B", anchor="nw")

        sc_items = []
        for idx, (st_t, st_s, st_v, st_c) in enumerate(scenarios):
            sy0 = 50 + idx * 58
            sy1 = sy0 + 50
            grp = _create_box_group(sc_cv, 0, sy0, 340, sy1, radius=8)
            sc_cv.create_text(12, sy0 + 8, text=st_t, font=_get_font(9.2, "semibold"), fill="#0F172A", anchor="nw")
            sc_cv.create_text(12, sy0 + 27, text=st_s, font=_get_font(8.2), fill="#64748B", anchor="nw")
            sv_id = sc_cv.create_text(328, sy0 + 25, text=st_v, font=_get_font(10, "bold"), fill=st_c, anchor="e")
            sc_items.append((grp, sv_id, sy0, sy1))

        sc_state = {"w": 0}
        def _on_sc_cfg(e=None):
            cw = int((e.width if e else 0) or sc_cv.winfo_width() or 340)
            if cw < 120 or cw == sc_state["w"]:
                return
            sc_state["w"] = cw
            for grp, sv_id, sy0, sy1 in sc_items:
                _move_box_group(sc_cv, grp, 0, sy0, cw, sy1)
                sc_cv.coords(sv_id, cw - 12, sy0 + 25)

        sc_cv.bind("<Configure>", _on_sc_cfg)
        return fc, oh

    def _build_bullets_card(self, parent, title: str, badge_txt: str, bullets: list[str]):
        fc, oh = self._new_card(parent, init_h=150, padx=12, pady=10)
        card = fc.body

        hdr = tk.Frame(card, bg="#FFFFFF")
        hdr.pack(fill="x", pady=(0, 8))
        _CrispText(hdr, text=title, font=_get_font(10, "semibold"), fg="#0F172A", bg="#FFFFFF").pack(side="left")
        b_pill = self._build_pill_chip(hdr, badge_txt, bg_hex="#FFFFFF", border_hex="#CBD5E1", fg_hex="#475569")
        b_pill.pack(side="right")

        for b_txt in bullets:
            _CrispText(
                card, text=f"•  {b_txt}", font=_get_font(8.8), fg="#334155", bg="#FFFFFF",
            ).pack(anchor="w", pady=2)

        return fc, oh
