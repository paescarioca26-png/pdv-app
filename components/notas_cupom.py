"""
PDV - Ponto de Venda
Módulo unificado de Notas e Comprovantes Térmicos (Pães Carioca):
  1. nota_orcamento    -> ORÇAMENTO
  2. venda_prazo       -> VENDA A PRAZO (com bloco Indique e Ganhe + Assinatura obrigatória)
  3. venda_avista      -> VENDA (pago à vista + Indique e Ganhe)
  4. recebimento       -> COMPROVANTE DE RECEBIMENTO (Baixa de Débito)
  5. fechamento        -> FECHAMENTO DE CAIXA
  6. nfce              -> DANFE NFC-e (Modelo 65 · SEFAZ-RJ · MEI CRT = 4)

Fornece:
  - Conversores a partir dos registros do sistema (`build_nota_from_venda`, `build_nota_nfce`, `build_nota_recebimento`, `build_nota_fechamento`)
  - Modal de pré-visualização nítida em papel térmico 80mm (`show_nota_preview_modal`)
  - Geração e impressão HTML 80mm com `window.print()` (`print_nota_html`)
"""

from __future__ import annotations

import base64
import ctypes
import datetime
import hashlib
import io
import os
import sys
import tempfile
import tkinter as tk
import tkinter.font as tkfont
from PIL import Image, ImageDraw, ImageFont, ImageTk

from pages.area_admin import (
    _CrispText,
    _PillButton,
    _ThinScrollbar,
    _bring_window_front,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _make_close_icon,
    _set_win32_owner,
)


ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
EMBLEM_PATH = os.path.join(ASSETS_DIR, "carioca_emblem.png")

STORE_INFO = {
    "nome_left": "PÃES CARI",
    "nome_right": "CA",
    "razao_social": "49.989.738 GABRIEL SANTOS DO AMARAL SILVA",
    "cnpj": "00.000.000/0001-00",
    "ie": "000.000.000.000",
    "logradouro": "Rua União",
    "numero": "52",
    "complemento_end": "",
    "bairro": "Acari",
    "cidade": "Rio de Janeiro",
    "uf": "RJ",
    "whatsapp": "(21) 99999-9999",
    "instagram": "@paescarioca",
    "indique_texto": "Indique um amigo e ganhe desconto em produtos. Fale com Gabriel.",
}


def _get_store_info() -> dict:
    """Carrega dados da empresa e parâmetros fiscais configurados (com fallback seguro)."""
    info = dict(STORE_INFO)
    try:
        from data.sistema_config_db import get_empresa_config
        emp = get_empresa_config()
        if isinstance(emp, dict):
            for k in (
                "cnpj", "whatsapp", "instagram", "indique_texto",
                "logradouro", "numero", "complemento_end", "bairro", "cidade", "uf",
            ):
                v = " ".join(str(emp.get(k) or "").split())
                if v:
                    info[k] = v
    except Exception:
        pass
    try:
        from data.fiscal_config_db import get_fiscal_config
        fisc = get_fiscal_config()
        if isinstance(fisc, dict):
            if str(fisc.get("razao_social") or "").strip():
                info["razao_social"] = " ".join(str(fisc["razao_social"]).split())
            if str(fisc.get("ie") or "").strip():
                info["ie"] = str(fisc["ie"]).strip()
            info["ambiente"] = str(fisc.get("ambiente") or "homologacao")
            info["serie_nfce"] = int(fisc.get("serie_nfce") or 1)
            info["proximo_numero_nfce"] = int(fisc.get("proximo_numero_nfce") or 1)
    except Exception:
        pass
    return info

_BG_MODAL = "#F6F4ED"
_PAPER_BG = "#FFFFFF"
_TEXT_INK = "#0F172A"
_BORDER_PAPER = "#E2DDD3"

_LOGO_IMG_CACHE: dict[tuple[int, bool], ImageTk.PhotoImage] = {}


def _fmt_brl(val: float, with_sign_neg: bool = False) -> str:
    try:
        v = float(val or 0.0)
    except Exception:
        v = 0.0
    neg = v < -0.001
    abs_v = abs(v)
    s = f"R$ {abs_v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if neg or (with_sign_neg and abs_v > 0.001):
        return f"-{s}"
    return s


def _fmt_qty_x(qtd) -> str:
    try:
        q = float(qtd or 0.0)
    except Exception:
        q = 1.0
    if abs(q - round(q)) < 0.005:
        return f"{int(round(q))}x"
    return f"{q:.2f}".replace(".", ",") + "x"


def _fmt_num_doc(num) -> str:
    if num in (None, ""):
        return "#0001"
    s = str(num).strip()
    if s.startswith("#"):
        s = s[1:]
    try:
        return f"#{int(s):04d}"
    except Exception:
        return f"#{s}"


def _parse_dt_any(raw_dt) -> datetime.datetime | None:
    if isinstance(raw_dt, datetime.datetime):
        return raw_dt
    s = " ".join(str(raw_dt or "").replace(",", " ").split())
    if not s:
        return None
    for fmt in (
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%y %H:%M:%S",
        "%d/%m/%y %H:%M",
        "%d/%m/%Y",
        "%d/%m/%y",
        "%d/%m %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.datetime.strptime(s, fmt)
            if dt.year == 1900:
                dt = dt.replace(year=datetime.date.today().year)
            return dt
        except ValueError:
            pass
    return None


def _split_data_hora(raw_dt=None) -> tuple[str, str]:
    dt = _parse_dt_any(raw_dt) or datetime.datetime.now()
    return dt.strftime("%d/%m/%Y"), dt.strftime("%H:%M")


def _clean_cliente_nome(raw_cli: str) -> str:
    s = " ".join(str(raw_cli or "").split())
    if not s or s.lower() == "consumidor final - padrão":
        return "Consumidor final"
    return s


def _mono_font(size_pt: float, weight: str = "normal"):
    px = -int(round(size_pt * 96.0 / 72.0))
    try:
        fams = set(tkfont.families())
        for fam in ("Courier New", "Consolas", "Lucida Console"):
            if fam in fams:
                return (fam, px, weight) if weight != "normal" else (fam, px)
    except Exception:
        pass
    return ("Courier New", px, weight) if weight != "normal" else ("Courier New", px)


def _load_black_emblem_pil(size_px: int) -> Image.Image | None:
    if not os.path.exists(EMBLEM_PATH):
        return None
    try:
        src = Image.open(EMBLEM_PATH).convert("RGBA")
        r, g, b, a = src.split()
        black = Image.new("RGBA", src.size, (0, 0, 0, 255))
        black.putalpha(a)
        return black.resize((size_px, size_px), Image.Resampling.LANCZOS)
    except Exception:
        return None


def _find_condensed_font(size_px: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    win_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    candidates = [
        os.path.join(win_fonts, "impact.ttf"),
        os.path.join(win_fonts, "ARIALNB.TTF"),
        os.path.join(win_fonts, "bahnschrift.ttf"),
        os.path.join(win_fonts, "segoeuib.ttf"),
        os.path.join(win_fonts, "arialbd.ttf"),
    ]
    for fp in candidates:
        if os.path.exists(fp):
            try:
                f = ImageFont.truetype(fp, size_px)
                if "bahnschrift" in fp.lower():
                    try:
                        f.set_variation_by_axes([700, 75])
                    except Exception:
                        pass
                return f
            except Exception:
                continue
    return ImageFont.load_default()


def _render_brand_banner_pil(target_w: int = 336, target_h: int = 40) -> Image.Image:
    """Renderiza 'PÃES CARI [emblema preto] CA' em alta resolução para tela e impressão."""
    sc = 4
    W, H = target_w * sc, target_h * sc
    im = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    d = ImageDraw.Draw(im)

    font = _find_condensed_font(int(round(27 * sc)))
    left_txt = STORE_INFO["nome_left"]
    right_txt = STORE_INFO["nome_right"]
    bb_l = d.textbbox((0, 0), left_txt, font=font)
    bb_r = d.textbbox((0, 0), right_txt, font=font)
    lw = bb_l[2] - bb_l[0]
    rw = bb_r[2] - bb_r[0]
    emb_sz = int(round(28 * sc))
    gap = int(round(2.5 * sc))
    total_w = lw + gap + emb_sz + gap + rw

    x0 = (W - total_w) // 2
    cy = H // 2
    d.text((x0 - bb_l[0], cy - (bb_l[3] + bb_l[1]) // 2), left_txt, font=font, fill=(0, 0, 0, 255))

    emb = _load_black_emblem_pil(emb_sz)
    if emb is not None:
        im.paste(emb, (x0 + lw + gap, cy - emb_sz // 2), emb)
    else:
        d.text((x0 + lw + gap, cy - (bb_l[3] + bb_l[1]) // 2), "O", font=font, fill=(0, 0, 0, 255))

    xr = x0 + lw + gap + emb_sz + gap - bb_r[0]
    d.text((xr, cy - (bb_r[3] + bb_r[1]) // 2), right_txt, font=font, fill=(0, 0, 0, 255))

    return im.resize((target_w, target_h), Image.Resampling.LANCZOS)


def _get_brand_banner_photo(target_w: int = 336, target_h: int = 40, master=None) -> ImageTk.PhotoImage:
    key = (target_w, target_h)
    if key in _LOGO_IMG_CACHE:
        try:
            # Verifica se o PhotoImage pertence ao mesmo master ou reutiliza
            return _LOGO_IMG_CACHE[key]
        except Exception:
            pass
    pil_im = _render_brand_banner_pil(target_w, target_h)
    tk_im = ImageTk.PhotoImage(pil_im, master=master)
    _LOGO_IMG_CACHE[key] = tk_im
    return tk_im


def _render_qr_pil(qr_data: str, box_px: int = 88) -> Image.Image:
    """Gera imagem QR Code nítida para tela e impressão 80mm (usa `qrcode` se instalado)."""
    payload = str(qr_data or "https://consultadfe.fazenda.rj.gov.br/consulta").strip()
    try:
        import qrcode
        qr = qrcode.QRCode(version=None, border=1, box_size=4)
        qr.add_data(payload)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF").convert("RGB")
        return img.resize((box_px, box_px), Image.Resampling.NEAREST)
    except Exception:
        pass

    size = 21
    grid = [[False] * size for _ in range(size)]

    def _finder(r0: int, c0: int):
        for r in range(7):
            for c in range(7):
                if r in (0, 6) or c in (0, 6) or (2 <= r <= 4 and 2 <= c <= 4):
                    grid[r0 + r][c0 + c] = True

    _finder(0, 0)
    _finder(0, size - 7)
    _finder(size - 7, 0)
    for i in range(8, size - 8):
        grid[6][i] = (i % 2 == 0)
        grid[i][6] = (i % 2 == 0)

    seed = int.from_bytes(hashlib.sha256(payload.encode("utf-8")).digest()[:4], "big")
    for r in range(size):
        for c in range(size):
            if (r < 8 and c < 8) or (r < 8 and c >= size - 8) or (r >= size - 8 and c < 8) or r == 6 or c == 6:
                continue
            seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
            grid[r][c] = ((seed & 3) != 0) and (((seed >> 4) & 1) == 1)

    margin = 1
    cell = max(3, box_px // (size + margin * 2))
    dim = (size + margin * 2) * cell
    im = Image.new("RGB", (dim, dim), (255, 255, 255))
    d = ImageDraw.Draw(im)
    for r in range(size):
        for c in range(size):
            if grid[r][c]:
                x0 = (c + margin) * cell
                y0 = (r + margin) * cell
                d.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], fill=(15, 23, 42))
    return im.resize((box_px, box_px), Image.Resampling.NEAREST)


def _qr_data_uri(qr_data: str, box_px: int = 88) -> str:
    try:
        im = _render_qr_pil(qr_data, box_px=box_px)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/png;base64,{b64}"
    except Exception:
        return ""


def _fmt_chave_nfce_lines(chave: str) -> tuple[str, str]:
    digits = "".join(ch for ch in str(chave or "") if ch.isdigit()).ljust(44, "0")[:44]
    groups = [digits[i:i + 4] for i in range(0, 44, 4)]
    return " ".join(groups[:6]), " ".join(groups[6:])


def _fmt_num_only(val: float) -> str:
    try:
        v = float(val or 0.0)
    except Exception:
        v = 0.0
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ─────────────────────────────────────────────────────────────────────────────
# Conversores de dados do sistema -> payload estruturado da Nota
# ─────────────────────────────────────────────────────────────────────────────

def build_nota_from_venda(venda_or_pedido: dict) -> tuple[str, dict]:
    """
    Constrói (tipo_nota, dados) a partir de um registro de venda, orçamento ou pedido do histórico.
    tipo_nota in ('orcamento', 'venda_prazo', 'venda_avista').
    """
    v = dict(venda_or_pedido or {})
    raw_st = str(v.get("status") or "").strip().lower()
    pags = list(v.get("pagamentos") or v.get("pagamentos_venda") or [])

    is_orc = bool(
        v.get("orcamento")
        or raw_st in ("orçamento", "orcamento")
        or any(str(pg.get("forma") or "").strip().lower() in ("orçamento", "orcamento") for pg in pags if isinstance(pg, dict))
    )

    prazo_val = 0.0
    vista_formas: list[str] = []
    for pg in pags:
        if not isinstance(pg, dict):
            continue
        forma = str(pg.get("forma") or "").strip()
        val_p = float(pg.get("valor") or 0.0)
        fl = forma.lower()
        if "prazo" in fl or "fiado" in fl or "credi" in fl:
            prazo_val += val_p
        elif forma and fl not in ("orçamento", "orcamento"):
            if forma not in vista_formas:
                vista_formas.append(forma)

    saldo_rest_ext = v.get("saldo_restante")
    if saldo_rest_ext is not None:
        try:
            saldo_rest_num = float(saldo_rest_ext)
        except Exception:
            saldo_rest_num = 0.0
    else:
        saldo_rest_num = prazo_val

    is_prazo = (not is_orc) and (
        prazo_val > 0.005
        or saldo_rest_num > 0.005
        or raw_st in ("em aberto", "parcial", "em atraso", "a prazo")
    )

    if is_orc:
        tipo_nota = "orcamento"
    elif is_prazo:
        tipo_nota = "venda_prazo"
    else:
        tipo_nota = "venda_avista"

    dt_str, hr_str = _split_data_hora(v.get("data_hora"))
    num_fmt = _fmt_num_doc(v.get("numero") if v.get("numero") not in (None, "") else str(v.get("codigo") or "")[-4:])
    cliente = _clean_cliente_nome(v.get("cliente") or v.get("cliente_nome") or "")

    itens_norm: list[dict] = []
    calc_sub = 0.0
    calc_desc = 0.0
    for it in (v.get("itens") or []):
        if not isinstance(it, dict):
            continue
        qtd = float(it.get("quantidade", it.get("qtd", 1)) or 1.0)
        preco = float(it.get("preco", 0.0) or 0.0)
        desc_i = max(0.0, float(it.get("desconto") or 0.0))
        tot_i = float(it.get("total", 0.0) or 0.0)
        gross_i = round(preco * qtd, 2) if preco > 0 else round(tot_i + desc_i, 2)
        if gross_i <= 0 and tot_i > 0:
            gross_i = round(tot_i + desc_i, 2)
        calc_sub = round(calc_sub + gross_i, 2)
        calc_desc = round(calc_desc + desc_i, 2)

        nome_raw = str(it.get("nome_curto") or it.get("nome") or "Produto").strip()
        if " - " in nome_raw:
            pref, rest = nome_raw.split(" - ", 1)
            if pref.strip().isdigit():
                nome_raw = rest.strip()
        obs_it = str(it.get("observacao") or it.get("obs") or "").strip()
        itens_norm.append({
            "qtd": qtd,
            "nome": nome_raw,
            "valor": gross_i,
            "obs": obs_it,
        })

    taxa_ent = round(max(0.0, float(v.get("taxa_entrega") or 0.0)), 2)
    subtotal = round(float(v.get("total_bruto") or calc_sub), 2)
    desconto = round(float(v.get("total_desconto", v.get("desconto_total", calc_desc)) or 0.0), 2)
    total = round(float(v.get("total_liquido", v.get("valor", v.get("valor_pedido", max(0.0, subtotal - desconto + taxa_ent)))) or 0.0), 2)
    if subtotal <= 0 and total > 0:
        subtotal = round(total + desconto - taxa_ent, 2)

    troco = round(max(0.0, float(v.get("troco") or 0.0)), 2)

    if tipo_nota == "orcamento":
        pag_label = "Orçamento"
        sit_label = ""
    elif tipo_nota == "venda_prazo":
        pag_label = "Venda a Prazo"
        if saldo_rest_num > 0.005:
            sit_label = "A prazo (Em aberto)"
        else:
            sit_label = "A prazo (Quitado)"
    else:
        forma_joined = " + ".join(vista_formas) if vista_formas else str(v.get("forma_pagamento") or "À Vista").strip()
        pag_label = f"{forma_joined} (Pago)"
        sit_label = ""

    tem_cupom_desc = any(
        isinstance(it, dict) and isinstance(it.get("_disc_rule"), dict)
        for it in (v.get("itens") or [])
    )

    dados = {
        "numero_fmt": num_fmt,
        "data": dt_str,
        "hora": hr_str,
        "local": str(v.get("origem_canal") or "Balcão / Retirada").strip(),
        "cliente": cliente,
        "itens": itens_norm,
        "subtotal": subtotal,
        "desconto": desconto,
        "desconto_label": "Desconto (Cupom):" if tem_cupom_desc else "Desconto:",
        "taxa_entrega": taxa_ent,
        "total": total,
        "troco": troco,
        "pagamento_label": pag_label,
        "situacao_label": sit_label,
        "cancelada": bool(v.get("cancelada") or raw_st in ("cancelada", "cancelado")),
    }
    return tipo_nota, dados


def build_nota_nfce(
    venda_or_pedido: dict,
    nota_fiscal: dict | None = None,
    operador: str = "",
    caixa_num: str = "01",
    consumidor_doc: str = "",
    consumidor_nome: str = "",
    payment_tef: dict | None = None,
) -> tuple[str, dict]:
    """
    Constrói (tipo_nota='nfce', dados) seguindo exatamente o layout DANFE NFC-e aprovado:
      - Logo no topo + Razão Social, Logradouro/Nº, Bairro/Cidade/UF, CNPJ/IE, Telefone/Data
      - Título 'Documento Auxiliar / da Nota Fiscal de Consumidor Eletrônica' entre pontilhados
      - Itens limpos (CÓD | DESCRIÇÃO | QTD | VL.UN | TOTAL) sem NCM/CFOP/CSOSN impressos
      - Chave de acesso 44 dígitos + QR Code à esquerda / dados NFC-e à direita
      - Rodapé RJ (PROCON-RJ, CODECON, Lei 12.741/2012, CX/Operador) + Via Cliente (sem Indique e Ganhe)
    """
    v = dict(venda_or_pedido or {})
    nf = dict(nota_fiscal or {})
    store = _get_store_info()

    raw_dt = nf.get("data_emissao") or v.get("data_hora")
    dt_obj = _parse_dt_any(raw_dt)
    if dt_obj is None and isinstance(raw_dt, str) and "T" in raw_dt:
        try:
            dt_obj = datetime.datetime.fromisoformat(raw_dt[:19])
        except Exception:
            dt_obj = None
    dt_obj = dt_obj or datetime.datetime.now()
    dt_str = dt_obj.strftime("%d/%m/%Y")
    hr_hm = dt_obj.strftime("%H:%M")
    hr_hms = dt_obj.strftime("%H:%M:%S")

    dt_auth = nf.get("data_autorizacao")
    dt_auth_obj = _parse_dt_any(dt_auth) or dt_obj
    if dt_auth is None and isinstance(nf.get("data_autorizacao"), str):
        try:
            dt_auth_obj = datetime.datetime.fromisoformat(str(nf["data_autorizacao"])[:19])
        except Exception:
            pass
    auth_str = dt_auth_obj.strftime("%d/%m/%Y %H:%M:%S")

    itens_norm: list[dict] = []
    calc_sub = 0.0
    calc_desc = 0.0
    qtd_tot = 0.0
    for idx, it in enumerate((v.get("itens") or []), start=1):
        if not isinstance(it, dict):
            continue
        qtd = float(it.get("quantidade", it.get("qtd", 1)) or 1.0)
        preco = float(it.get("preco", 0.0) or 0.0)
        desc_i = max(0.0, float(it.get("desconto") or 0.0))
        tot_i = float(it.get("total", 0.0) or 0.0)
        gross_i = round(preco * qtd, 2) if preco > 0 else round(tot_i + desc_i, 2)
        if gross_i <= 0 and tot_i > 0:
            gross_i = round(tot_i + desc_i, 2)
        vl_un = round(gross_i / qtd, 2) if qtd > 0 else gross_i
        calc_sub = round(calc_sub + gross_i, 2)
        calc_desc = round(calc_desc + desc_i, 2)
        qtd_tot += qtd

        nome_raw = str(it.get("nome_curto") or it.get("nome") or "Produto").strip()
        if " - " in nome_raw:
            pref, rest = nome_raw.split(" - ", 1)
            if pref.strip().isdigit():
                nome_raw = rest.strip()
        cod_raw = str(it.get("codigo") or f"{idx:03d}").strip()
        if cod_raw.startswith("PRD-"):
            cod_raw = cod_raw[4:]
        un_raw = str(it.get("unidade_tributavel") or it.get("unidade") or "UN").strip().upper()[:4] or "UN"
        itens_norm.append({
            "cod": cod_raw[:6] or f"{idx:03d}",
            "nome": nome_raw,
            "qtd": qtd,
            "un": un_raw,
            "vl_un": vl_un,
            "total": gross_i,
        })

    subtotal = round(float(v.get("total_bruto") or calc_sub), 2)
    desconto = round(float(v.get("total_desconto", v.get("desconto_total", calc_desc)) or 0.0), 2)
    taxa_ent = round(max(0.0, float(v.get("taxa_entrega") or 0.0)), 2)
    total = round(
        float(
            nf.get("valor_total")
            or v.get("total_liquido")
            or v.get("valor")
            or v.get("valor_pedido")
            or max(0.0, subtotal - desconto + taxa_ent)
        ),
        2,
    )
    if subtotal <= 0 and total > 0:
        subtotal = round(total + desconto - taxa_ent, 2)
    troco = round(max(0.0, float(v.get("troco") or 0.0)), 2)

    pags_raw = list(v.get("pagamentos") or v.get("pagamentos_venda") or [])
    pags_norm: list[dict] = []
    for pg in pags_raw:
        if not isinstance(pg, dict):
            continue
        forma = str(pg.get("forma") or "").strip()
        val_p = round(float(pg.get("valor") or 0.0), 2)
        if forma and val_p > 0:
            pags_norm.append({"forma": forma, "valor": val_p})
    if not pags_norm:
        forma_fb = str(nf.get("forma_pagamento") or v.get("forma_pagamento") or "Pix").strip()
        pags_norm.append({"forma": forma_fb, "valor": total})

    # Bloco Via Cliente (baseado na forma de pagamento real da venda)
    tef = dict(payment_tef or {})
    first_pg = pags_norm[0] if pags_norm else {"forma": "À Vista", "valor": total}
    forma_vc = str(tef.get("titulo") or first_pg["forma"]).strip()
    if len(pags_norm) > 1 and not tef.get("titulo"):
        forma_vc = " + ".join(p["forma"] for p in pags_norm)
    via_cliente = {
        "titulo": f"Via Cliente - {forma_vc}",
        "valor": float(tef.get("valor") or total),
        "troco": troco,
        "bandeira": str(tef.get("bandeira") or "").strip(),
        "card_mask": str(tef.get("card_mask") or "").strip(),
        "nsu": str(tef.get("nsu") or "").strip(),
        "rede": str(tef.get("rede") or "").strip(),
        "autorizacao": str(tef.get("autorizacao") or "").strip(),
        "data_nsu": str(tef.get("data_nsu") or dt_obj.strftime("%d/%m/%Y %H:%M:%S")).strip(),
    }

    cnpj_d = "".join(ch for ch in store.get("cnpj", "") if ch.isdigit()).zfill(14)[:14]
    num_nf = int(nf.get("numero") or store.get("proximo_numero_nfce") or 1)
    ser_nf = int(nf.get("serie") or store.get("serie_nfce") or 1)
    amb_nf = str(nf.get("ambiente") or store.get("ambiente") or "homologacao").strip().lower()

    chave = "".join(ch for ch in str(nf.get("chave_acesso") or "") if ch.isdigit())
    if len(chave) != 44:
        aamm = dt_obj.strftime("%y%m")
        chave = f"33{aamm}{cnpj_d}65{ser_nf:03d}{num_nf:09d}1{num_nf:08d}0"[:44].ljust(44, "0")

    qrcode_url = str(nf.get("qrcode_url") or "").strip()
    if not qrcode_url:
        tp_amb = "1" if amb_nf == "producao" else "2"
        qrcode_url = f"https://consultadfe.fazenda.rj.gov.br/consultaNFCe/QRCode?p={chave}|2|{tp_amb}|1"

    doc_cli = " ".join(str(consumidor_doc or nf.get("cliente_cpf_cnpj") or "").split())
    nome_cli = _clean_cliente_nome(consumidor_nome or nf.get("cliente_nome") or v.get("cliente") or "")
    if doc_cli:
        cons_txt = f"CONSUMIDOR CPF/CNPJ: {doc_cli}"
        if nome_cli and nome_cli.lower() != "consumidor final":
            cons_txt += f" · {nome_cli}"
    else:
        cons_txt = "CONSUMIDOR NÃO IDENTIFICADO"

    logr = store.get("logradouro", "Rua União")
    num_end = store.get("numero", "52")
    compl_end = store.get("complemento_end", "")
    end_l1 = f"{logr}, {num_end}".strip(", ")
    if compl_end:
        end_l1 = f"{end_l1} {compl_end}".strip()
    end_l2 = f"{store.get('bairro', 'Acari')}, {store.get('cidade', 'Rio de Janeiro')} - {store.get('uf', 'RJ')}"

    ped_num = _fmt_num_doc(v.get("numero") if v.get("numero") not in (None, "") else str(v.get("codigo") or "")[-4:])
    op_nome = " ".join(str(operador or v.get("operador") or v.get("usuario") or "Admin").split())

    dados = {
        "razao_social": store.get("razao_social") or "49.989.738 GABRIEL SANTOS DO AMARAL SILVA",
        "end_linha1": end_l1,
        "end_linha2": end_l2,
        "cnpj": store.get("cnpj") or "00.000.000/0001-00",
        "ie": store.get("ie") or "Aguardando IE",
        "telefone": store.get("whatsapp") or "(21) 99999-9999",
        "data": dt_str,
        "hora": hr_hm,
        "hora_full": hr_hms,
        "ambiente": amb_nf,
        "itens": itens_norm,
        "qtd_total_itens": qtd_tot,
        "valor_produtos": subtotal,
        "desconto": desconto,
        "taxa_entrega": taxa_ent,
        "valor_pagar": total,
        "troco": troco,
        "pagamentos": pags_norm,
        "consulta_url": "www.fazenda.rj.gov.br/nfce/consulta",
        "chave_acesso": chave,
        "qrcode_url": qrcode_url,
        "consumidor_texto": cons_txt,
        "numero": num_nf,
        "serie": ser_nf,
        "protocolo": str(nf.get("protocolo") or "Aguardando autorização SEFAZ-RJ"),
        "data_autorizacao_str": auth_str,
        "caixa_num": str(caixa_num or "01"),
        "operador": op_nome,
        "pedido_num_fmt": ped_num,
        "via_cliente": via_cliente,
    }
    return "nfce", dados


def build_nota_recebimento(
    cliente_nome: str,
    pagamentos: list[tuple[str, float]] | list[dict] | None,
    total_recebido: float,
    saldo_restante: float,
    recibo_num: int | str | None = None,
    data_hora: str | None = None,
) -> tuple[str, dict]:
    """Constrói (tipo_nota='recebimento', dados) para Comprovante de Recebimento (Baixa de Débito)."""
    dt_str, hr_str = _split_data_hora(data_hora)
    pix_v = 0.0
    din_v = 0.0
    car_v = 0.0

    for item in (pagamentos or []):
        if isinstance(item, dict):
            fn = str(item.get("forma") or "")
            fv = float(item.get("valor") or 0.0)
        elif isinstance(item, (tuple, list)) and len(item) >= 2:
            fn = str(item[0] or "")
            fv = float(item[1] or 0.0)
        else:
            continue
        if fv <= 0:
            continue
        fl = fn.lower()
        if "pix" in fl:
            pix_v = round(pix_v + fv, 2)
        elif "dinheiro" in fl or "esp" in fl:
            din_v = round(din_v + fv, 2)
        else:
            car_v = round(car_v + fv, 2)

    tot = round(max(0.0, float(total_recebido or (pix_v + din_v + car_v))), 2)
    rest = round(max(0.0, float(saldo_restante or 0.0)), 2)

    return "recebimento", {
        "numero_fmt": _fmt_num_doc(recibo_num if recibo_num not in (None, "") else 1),
        "data": dt_str,
        "hora": hr_str,
        "tipo_baixa_hdr": "Baixa de Débito",
        "cliente": _clean_cliente_nome(cliente_nome),
        "pix": pix_v,
        "dinheiro": din_v,
        "cartao": car_v,
        "total_recebido": tot,
        "saldo_restante": rest,
    }


def compute_fechamento_nota_metrics(
    abertura_info: dict | None,
    valores_informados: dict | None,
    fechamento_dt: datetime.datetime | None = None,
) -> dict:
    """
    Calcula totais reais do turno para FechamentoResumoPage e Nota de Fechamento de Caixa:
    entradas por forma (Pix, Dinheiro, Cartão), vendas a prazo em aberto, recebimentos de devedores,
    sangrias/reforços e saldo esperado/diferença.
    """
    from data.vendas_db import load_vendas, is_orcamento_record
    from data.gaveta_db import get_movimentacoes
    from data.clientes_credito_db import load_lancamentos

    now = fechamento_dt or datetime.datetime.now()
    ab = dict(abertura_info or {})
    ab_dt = _parse_dt_any(f"{ab.get('data', '')} {ab.get('hora', '')}".strip())
    if ab_dt is None:
        win_ini = datetime.datetime.combine(now.date(), datetime.time.min)
    else:
        win_ini = ab_dt.replace(second=0, microsecond=0)
    win_fim = now.replace(second=59, microsecond=999999)

    fundo_inicial = round(max(0.0, float(ab.get("valor_abertura") or ab.get("valor") or 0.0)), 2)

    reg_pix = 0.0
    reg_dinheiro = 0.0
    reg_credito = 0.0
    reg_debito = 0.0
    reg_voucher = 0.0
    reg_outros = 0.0
    vendas_prazo_aberto = 0.0
    total_vendas = 0
    total_cancelamentos = 0

    for v in (load_vendas() or []):
        if not isinstance(v, dict) or is_orcamento_record(v):
            continue
        vdt = _parse_dt_any(v.get("data_hora"))
        if vdt is None or not (win_ini <= vdt <= win_fim):
            continue
        st_l = str(v.get("status") or "").strip().lower()
        if v.get("cancelada") or st_l.startswith("cancel"):
            total_cancelamentos += 1
            continue
        total_vendas += 1
        pags = list(v.get("pagamentos") or [])
        for pg in pags:
            if not isinstance(pg, dict):
                continue
            fn = str(pg.get("forma") or "").strip()
            fl = fn.lower()
            fv = float(pg.get("valor") or 0.0)
            if fv <= 0:
                continue
            if "prazo" in fl or "fiado" in fl or "credi" in fl:
                vendas_prazo_aberto = round(vendas_prazo_aberto + fv, 2)
            elif "pix" in fl:
                reg_pix = round(reg_pix + fv, 2)
            elif "dinheiro" in fl:
                reg_dinheiro = round(reg_dinheiro + fv, 2)
            elif "déb" in fl or "deb" in fl:
                reg_debito = round(reg_debito + fv, 2)
            elif "créd" in fl or "cred" in fl or "cart" in fl:
                reg_credito = round(reg_credito + fv, 2)
            elif "voucher" in fl or "vale" in fl:
                reg_voucher = round(reg_voucher + fv, 2)
            else:
                reg_outros = round(reg_outros + fv, 2)

    # Recebimentos de devedores no turno
    receb_devedores = 0.0
    credito_ops: list[dict] = []
    for lc in (load_lancamentos() or []):
        if not isinstance(lc, dict):
            continue
        if str(lc.get("tipo") or "pagamento").strip().lower() != "pagamento":
            continue
        ldt = _parse_dt_any(lc.get("data_hora"))
        if ldt is None or not (win_ini <= ldt <= win_fim):
            continue
        val = float(lc.get("valor") or 0.0)
        if val <= 0:
            continue
        receb_devedores = round(receb_devedores + val, 2)
        credito_ops.append({
            "data": ldt.strftime("%d/%m %H:%M"),
            "cliente": str(lc.get("cliente_nome") or "Cliente").strip() or "Cliente",
            "forma": str(lc.get("forma") or "").strip(),
            "valor": round(val, 2),
            "devolucao": 0.0,
        })

    # Sangrias / Reforços no turno
    sangrias_tot = 0.0
    reforcos_tot = 0.0
    sangria_ops: list[dict] = []
    for mv in (get_movimentacoes() or []):
        if not isinstance(mv, dict):
            continue
        mdt = _parse_dt_any(mv.get("data_hora"))
        if mdt is None or not (win_ini <= mdt <= win_fim):
            continue
        val = float(mv.get("valor") or 0.0)
        if val <= 0:
            continue
        t_raw = str(mv.get("tipo") or "").strip()
        is_ref = "refor" in t_raw.lower()
        if is_ref:
            reforcos_tot = round(reforcos_tot + val, 2)
        else:
            sangrias_tot = round(sangrias_tot + val, 2)
        sangria_ops.append({
            "tipo": t_raw or ("Reforço" if is_ref else "Sangria"),
            "data_hora": mdt.strftime("%d/%m %H:%M"),
            "valor": round(val, 2),
            "operacao": str(mv.get("operacao") or t_raw),
        })

    vi = dict(valores_informados or {})
    inf_din = float(vi.get("dinheiro", 0.0) or 0.0)
    inf_cred = float(vi.get("cartao_credito", 0.0) or 0.0)
    inf_deb = float(vi.get("cartao_debito", 0.0) or 0.0)
    inf_vouc = float(vi.get("voucher", 0.0) or 0.0)
    inf_out = float(vi.get("outros", 0.0) or 0.0)
    total_informado = round(inf_din + inf_cred + inf_deb + inf_vouc + inf_out, 2)

    reg_cartao_tot = round(reg_credito + reg_debito, 2)
    reg_total_entradas = round(reg_pix + reg_dinheiro + reg_cartao_tot + reg_voucher + reg_outros, 2)
    esperado_caixa = round(reg_total_entradas + receb_devedores + reforcos_tot + fundo_inicial - sangrias_tot, 2)
    total_em_caixa = round(total_informado if total_informado > 0 else esperado_caixa, 2)
    diferenca = round(total_informado - esperado_caixa, 2) if (total_informado > 0 or esperado_caixa > 0) else 0.0

    fundo_display = round(reforcos_tot + fundo_inicial, 2)
    return {
        "fundo_inicial": fundo_display,
        "total_vendas": total_vendas,
        "total_cancelamentos": total_cancelamentos,
        "reg_pix": reg_pix,
        "reg_dinheiro": reg_dinheiro,
        "reg_credito": reg_credito,
        "reg_debito": reg_debito,
        "reg_cartao": reg_cartao_tot,
        "reg_voucher": reg_voucher,
        "reg_outros": round(reg_pix + reg_outros, 2),
        "total_entradas": reg_total_entradas,
        "vendas_prazo_aberto": vendas_prazo_aberto,
        "receb_devedores": receb_devedores,
        "sangrias": sangrias_tot,
        "reforcos": reforcos_tot,
        "sangria_net": round(reforcos_tot - sangrias_tot, 2),
        "sangria_ops": sangria_ops,
        "credito_ops": credito_ops,
        "total_informado": total_informado,
        "esperado_caixa": esperado_caixa,
        "total_em_caixa": total_em_caixa,
        "diferenca": diferenca,
    }


def build_nota_fechamento(dados_resumo: dict) -> tuple[str, dict]:
    """Constrói (tipo_nota='fechamento', dados) a partir de FechamentoResumoPage._dados."""
    d = dict(dados_resumo or {})
    info = dict(d.get("info_gerais") or {})
    vi = dict(d.get("valores_informados") or {})
    ext = dict(d.get("nota_fechamento_ext") or {})

    dt_str, hr_str = _split_data_hora(info.get("fechado_em"))
    turno = str(ext.get("turno") or info.get("pdv") or "PDV").strip()
    operador = str(info.get("caixa") or "Operador").strip()

    if ext:
        pix = float(ext.get("reg_pix") or 0.0)
        dinheiro = float(ext.get("reg_dinheiro") or 0.0)
        cartao = float(ext.get("reg_cartao") or 0.0)
        total_entradas = float(ext.get("total_entradas") or (pix + dinheiro + cartao))
        vendas_prazo = float(ext.get("vendas_prazo_aberto") or 0.0)
        receb_dev = float(ext.get("receb_devedores") or 0.0)
        sangrias = float(ext.get("sangrias") or 0.0)
        fundo_ini = float(ext.get("fundo_inicial") or info.get("valor_abertura") or 0.0)
        total_caixa = float(ext.get("total_em_caixa") or 0.0)
        diferenca = float(ext.get("diferenca") or 0.0)
    else:
        def _val_m(k: str) -> float:
            row = vi.get(k) or {}
            reg_v = float(row.get("registrado") or 0.0)
            inf_v = float(row.get("informado") or 0.0)
            return reg_v if reg_v > 0 else inf_v

        dinheiro = _val_m("dinheiro")
        cartao = round(_val_m("cartao_de_credito") + _val_m("cartao_de_debito"), 2)
        pix = _val_m("outros")
        total_entradas = round(pix + dinheiro + cartao + _val_m("voucher"), 2)
        vendas_prazo = 0.0
        receb_dev = float((d.get("credito_clientes") or {}).get("total") or 0.0)
        sang_raw = float((d.get("sangria_reforco") or {}).get("total") or 0.0)
        sangrias = abs(sang_raw) if sang_raw < 0 else sang_raw
        fundo_ini = float(info.get("valor_abertura") or 0.0)
        tot_inf = sum(float((vi.get(k) or {}).get("informado") or 0.0) for k in vi)
        total_caixa = round(tot_inf if tot_inf > 0 else (total_entradas + fundo_ini - sangrias), 2)
        diferenca = round(tot_inf - (total_entradas + fundo_ini - sangrias), 2) if tot_inf > 0 else 0.0

    return "fechamento", {
        "turno": turno,
        "data": dt_str,
        "hora": hr_str,
        "operador": operador,
        "pix": round(pix, 2),
        "dinheiro": round(dinheiro, 2),
        "cartao": round(cartao, 2),
        "total_entradas": round(total_entradas, 2),
        "vendas_prazo_aberto": round(vendas_prazo, 2),
        "receb_devedores": round(receb_dev, 2),
        "sangrias": round(sangrias, 2),
        "fundo_inicial": round(fundo_ini, 2),
        "total_em_caixa": round(total_caixa, 2),
        "diferenca": round(diferenca, 2),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Renderizador visual da Nota em Canvas (papel térmico 80mm nítido)
# ─────────────────────────────────────────────────────────────────────────────

def _wrap_text_mono(text: str, font_obj: tkfont.Font, max_px: int) -> list[str]:
    words = str(text or "").split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        if font_obj.measure(cand) <= max_px:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _render_nfce_canvas(cv: tk.Canvas, d: dict, paper_w: int, y_start: float) -> float:
    """Desenha a DANFE NFC-e no layout aprovado e retorna a coordenada Y final."""
    x_l = 16
    x_r = paper_w - 16
    cx = paper_w / 2.0
    usable_w = x_r - x_l

    f_hdr = _mono_font(7.4)
    f_hdr_sm = _mono_font(6.8)
    f_tit = _mono_font(8.8)
    f_item = _mono_font(8.4)
    f_reg = _mono_font(8.8)
    f_tot = _mono_font(10.5, "bold")
    f_chave_t = _mono_font(9.6, "bold")
    f_chave_u = _mono_font(8.8)
    f_qr_t = _mono_font(8.0)
    f_qr_b = _mono_font(8.2, "bold")
    f_foot = _mono_font(7.8)

    f_hdr_m = tkfont.Font(font=f_hdr, root=cv)
    f_item_m = tkfont.Font(font=f_item, root=cv)
    f_qr_m = tkfont.Font(font=f_qr_t, root=cv)
    f_foot_m = tkfont.Font(font=f_foot, root=cv)

    def _dashed(yp: float):
        cv.create_line(x_l, yp, x_r, yp, fill="#334155", width=1.0, dash=(4, 3))

    def _lr(yp: float, left_t: str, right_t: str, fl=f_reg, fr=f_reg):
        if left_t:
            cv.create_text(x_l, yp, text=left_t, font=fl, fill=_TEXT_INK, anchor="w")
        if right_t:
            cv.create_text(x_r, yp, text=right_t, font=fr, fill=_TEXT_INK, anchor="e")

    y = y_start

    # 2. Dados do emitente alinhados à esquerda, sem negrito
    for rz_l in _wrap_text_mono(str(d.get("razao_social") or ""), f_hdr_m, usable_w):
        cv.create_text(x_l, y, text=rz_l, font=f_hdr, fill=_TEXT_INK, anchor="w")
        y += 14
    for e1_l in _wrap_text_mono(str(d.get("end_linha1") or ""), f_hdr_m, usable_w):
        cv.create_text(x_l, y, text=e1_l, font=f_hdr, fill=_TEXT_INK, anchor="w")
        y += 14
    for e2_l in _wrap_text_mono(str(d.get("end_linha2") or ""), f_hdr_m, usable_w):
        cv.create_text(x_l, y, text=e2_l, font=f_hdr, fill=_TEXT_INK, anchor="w")
        y += 14
    cnpj_line = f"CNPJ: {d.get('cnpj', '')}  IE: {d.get('ie', '')}"
    cv.create_text(
        x_l, y,
        text=cnpj_line,
        font=f_hdr if f_hdr_m.measure(cnpj_line) <= usable_w else f_hdr_sm,
        fill=_TEXT_INK, anchor="w",
    )
    y += 14
    tel_line = f"Telefone: {d.get('telefone', '')}  Data: {d.get('data', '')} - {d.get('hora', '')}"
    cv.create_text(
        x_l, y,
        text=tel_line,
        font=f_hdr if f_hdr_m.measure(tel_line) <= usable_w else f_hdr_sm,
        fill=_TEXT_INK, anchor="w",
    )
    y += 12

    # 3. Título DANFE entre linhas pontilhadas (sem negrito)
    _dashed(y)
    y += 12
    cv.create_text(cx, y, text="Documento Auxiliar", font=f_tit, fill=_TEXT_INK, anchor="center")
    y += 14
    cv.create_text(cx, y, text="da Nota Fiscal de Consumidor Eletrônica", font=f_tit, fill=_TEXT_INK, anchor="center")
    y += 11

    if str(d.get("ambiente") or "homologacao") != "producao":
        y += 3
        cv.create_rectangle(x_l, y, x_r, y + 22, fill="#FFFBEB", outline="#D97706", width=1.0)
        cv.create_text(
            cx, y + 11,
            text="HOMOLOGAÇÃO - SEM VALOR FISCAL",
            font=_mono_font(8.0, "bold"), fill="#92400E", anchor="center",
        )
        y += 26

    # 4. Tabela de itens limpa (sem NCM/CFOP/CSOSN)
    _dashed(y)
    y += 12
    x_desc = x_l + 32
    x_qtd_r = x_r - 104
    x_vlun_r = x_r - 52
    cv.create_text(x_l, y, text="CÓD", font=f_item, fill=_TEXT_INK, anchor="w")
    cv.create_text(x_desc, y, text="DESCRIÇÃO", font=f_item, fill=_TEXT_INK, anchor="w")
    cv.create_text(x_qtd_r, y, text="QTD", font=f_item, fill=_TEXT_INK, anchor="e")
    cv.create_text(x_vlun_r, y, text="VL.UN", font=f_item, fill=_TEXT_INK, anchor="e")
    cv.create_text(x_r, y, text="TOTAL", font=f_item, fill=_TEXT_INK, anchor="e")
    y += 10
    _dashed(y)
    y += 13

    max_desc_px = max(84, int((x_qtd_r - 30) - x_desc))
    for it in (d.get("itens") or []):
        cod_s = str(it.get("cod") or "001")[:5]
        q_raw = float(it.get("qtd") or 1.0)
        q_num = str(int(round(q_raw))) if abs(q_raw - round(q_raw)) < 0.005 else f"{q_raw:.2f}".replace(".", ",")
        qtd_s = f"{q_num} {str(it.get('un') or 'UN')[:3]}"
        vlun_s = _fmt_num_only(it.get("vl_un", 0.0))
        tot_s = _fmt_num_only(it.get("total", 0.0))
        d_lines = _wrap_text_mono(str(it.get("nome") or "Produto"), f_item_m, max_desc_px)

        cv.create_text(x_l, y, text=cod_s, font=f_item, fill=_TEXT_INK, anchor="w")
        cv.create_text(x_desc, y, text=d_lines[0], font=f_item, fill=_TEXT_INK, anchor="w")
        cv.create_text(x_qtd_r, y, text=qtd_s, font=f_item, fill=_TEXT_INK, anchor="e")
        cv.create_text(x_vlun_r, y, text=vlun_s, font=f_item, fill=_TEXT_INK, anchor="e")
        cv.create_text(x_r, y, text=tot_s, font=f_item, fill=_TEXT_INK, anchor="e")
        y += 15
        for ex_l in d_lines[1:]:
            cv.create_text(x_desc, y, text=ex_l, font=f_item, fill=_TEXT_INK, anchor="w")
            y += 15

    y += 2
    _dashed(y)
    y += 13

    # 5. Totais e pagamentos
    qt_tot = float(d.get("qtd_total_itens") or 0.0)
    qt_disp = str(int(round(qt_tot))) if abs(qt_tot - round(qt_tot)) < 0.005 else f"{qt_tot:.2f}".replace(".", ",")
    _lr(y, "Qtd. total de itens:", qt_disp)
    y += 16
    _lr(y, "Valor total dos produtos:", _fmt_brl(d.get("valor_produtos", 0.0)))
    y += 16
    desc_v = float(d.get("desconto") or 0.0)
    desc_s = f"-{_fmt_brl(desc_v)}" if desc_v > 0.005 else _fmt_brl(0.0)
    _lr(y, "Desconto:", desc_s)
    y += 16
    if float(d.get("taxa_entrega") or 0.0) > 0.005:
        _lr(y, "Taxa de Entrega:", _fmt_brl(d.get("taxa_entrega", 0.0)))
        y += 16

    _dashed(y)
    y += 14
    _lr(y, "VALOR A PAGAR:", _fmt_brl(d.get("valor_pagar", 0.0)), fl=f_tot, fr=f_tot)
    y += 18
    _lr(y, "FORMA PAGAMENTO", "VALOR PAGO (R$)", fl=f_item, fr=f_item)
    y += 15
    for pg in (d.get("pagamentos") or []):
        _lr(y, str(pg.get("forma") or "À Vista"), _fmt_brl(pg.get("valor", 0.0)))
        y += 15
    if float(d.get("troco") or 0.0) > 0.005:
        _lr(y, "Troco:", _fmt_brl(d.get("troco", 0.0)))
        y += 15

    y += 2
    _dashed(y)
    y += 14

    # 6. Consulte Pela Chave de Acesso em:
    cv.create_text(cx, y, text="Consulte Pela Chave de Acesso em:", font=f_chave_t, fill=_TEXT_INK, anchor="center")
    y += 16
    cv.create_text(cx, y, text=str(d.get("consulta_url") or "www.fazenda.rj.gov.br/nfce/consulta"), font=f_chave_u, fill=_TEXT_INK, anchor="center")
    y += 16
    k1, k2 = _fmt_chave_nfce_lines(str(d.get("chave_acesso") or ""))
    cv.create_text(cx, y, text=k1, font=f_chave_u, fill=_TEXT_INK, anchor="center")
    y += 15
    cv.create_text(cx, y, text=k2, font=f_chave_u, fill=_TEXT_INK, anchor="center")
    y += 12

    # 7. QR Code à esquerda + Dados NFC-e à direita
    _dashed(y)
    y += 10
    qr_box = 86
    qr_pil = _render_qr_pil(str(d.get("qrcode_url") or ""), box_px=qr_box)
    qr_tk = ImageTk.PhotoImage(qr_pil, master=cv)
    cv._qr_photo_ref = qr_tk
    cv.create_rectangle(x_l, y, x_l + qr_box + 4, y + qr_box + 4, fill="#FFFFFF", outline="#CBD5E1", width=1)
    cv.create_image(x_l + 2, y + 2, image=qr_tk, anchor="nw")

    x_qr_txt = x_l + qr_box + 12
    max_qr_w = max(120, x_r - x_qr_txt)
    yq = y + 6
    for cl in _wrap_text_mono(str(d.get("consumidor_texto") or "CONSUMIDOR NÃO IDENTIFICADO"), f_qr_m, max_qr_w):
        cv.create_text(x_qr_txt, yq, text=cl, font=f_qr_b, fill=_TEXT_INK, anchor="w")
        yq += 13
    yq += 2
    num_s = f"NFC-e nº {int(d.get('numero') or 1):06d} Série {int(d.get('serie') or 1)}"
    dt_s = f"{d.get('data', '')} {d.get('hora_full', d.get('hora', ''))}".strip()
    for nl in _wrap_text_mono(f"{num_s} {dt_s}", f_qr_m, max_qr_w):
        cv.create_text(x_qr_txt, yq, text=nl, font=f_qr_t, fill=_TEXT_INK, anchor="w")
        yq += 13
    for pl in _wrap_text_mono(f"Protocolo de autorização: {d.get('protocolo', '')}", f_qr_m, max_qr_w):
        cv.create_text(x_qr_txt, yq, text=pl, font=f_qr_t, fill=_TEXT_INK, anchor="w")
        yq += 13
    for al in _wrap_text_mono(f"Data da autorização: {d.get('data_autorizacao_str', '')}", f_qr_m, max_qr_w):
        cv.create_text(x_qr_txt, yq, text=al, font=f_qr_t, fill=_TEXT_INK, anchor="w")
        yq += 13

    y = max(y + qr_box + 10, yq + 4)

    # 8. Rodapé legal RJ (PROCON-RJ, CODECON, Lei 12.741, CX/Operador)
    _dashed(y)
    y += 12
    footer_lines = [
        "PROCON-RJ: Tel. 151, End. Av. Rio Branco, 25 - 5º andar, Centro/RJ.",
        "CODECON: Tel. 0800 282 7060, End. R. da Alfândega, 8 - Centro/RJ.",
        "Tributos Totais Incidentes (Lei Federal 12.741/2012): R$ 0,00 Federal e R$ 0,00 Estadual · MEI (CRT 4)",
        f"CX: {d.get('caixa_num', '01')}  Operador: {d.get('operador', 'Admin')}  Pedido: {d.get('pedido_num_fmt', '#0001')}",
    ]
    for fl in footer_lines:
        for wl in _wrap_text_mono(fl, f_foot_m, usable_w):
            cv.create_text(x_l, y, text=wl, font=f_foot, fill=_TEXT_INK, anchor="w")
            y += 13

    # 9. Via Cliente (detalhes de pagamento, sem Indique e Ganhe)
    vc = d.get("via_cliente") if isinstance(d.get("via_cliente"), dict) else {}
    if vc:
        y += 2
        _dashed(y)
        y += 12
        vc_lines = [str(vc.get("titulo") or "Via Cliente")]
        line2 = f"Valor: {_fmt_brl(vc.get('valor', 0.0))}"
        if vc.get("bandeira"):
            line2 += f"  Bandeira: {vc['bandeira']}"
        vc_lines.append(line2)
        if vc.get("troco", 0.0) > 0.005:
            vc_lines.append(f"Troco: {_fmt_brl(vc.get('troco', 0.0))}")
        if vc.get("card_mask") or vc.get("nsu"):
            c_parts = []
            if vc.get("card_mask"):
                c_parts.append(f"Card: {vc['card_mask']}")
            if vc.get("nsu"):
                c_parts.append(f"NSU: {vc['nsu']}")
            vc_lines.append("  ".join(c_parts))
        if vc.get("rede"):
            vc_lines.append(f"Rede: {vc['rede']}")
        auth_parts = []
        if vc.get("autorizacao"):
            auth_parts.append(f"Autorização: {vc['autorizacao']}")
        if vc.get("data_nsu"):
            auth_parts.append(f"Data Pag.: {vc['data_nsu']}")
        if auth_parts:
            vc_lines.append("  ".join(auth_parts))

        for vl in vc_lines:
            for wl in _wrap_text_mono(vl, f_foot_m, usable_w):
                cv.create_text(x_l, y, text=wl, font=f_foot, fill=_TEXT_INK, anchor="w")
                y += 13

    return y


def render_nota_to_canvas(cv: tk.Canvas, tipo_nota: str, dados: dict, paper_w: int = 340) -> int:
    """Desenha uma das 6 notas no Canvas térmico branco e retorna a altura total."""
    cv.delete("all")
    d = dict(dados or {})
    x_l = 16
    x_r = paper_w - 16
    cx = paper_w / 2.0

    f_reg = _mono_font(9.6)
    f_bold = _mono_font(9.6, "bold")
    f_tot = _mono_font(10.8, "bold")
    f_sub = _mono_font(8.8)
    f_promo_t = _mono_font(9.2, "bold")
    f_promo_b = _mono_font(8.8)
    f_reg_m = tkfont.Font(font=f_reg, root=cv)
    f_bold_m = tkfont.Font(font=f_bold, root=cv)

    def _solid(yp: float):
        cv.create_line(x_l, yp, x_r, yp, fill="#111827", width=1.3)

    def _dashed(yp: float):
        cv.create_line(x_l, yp, x_r, yp, fill="#334155", width=1.0, dash=(4, 3))

    def _lr(yp: float, left_t: str, right_t: str, fl=f_reg, fr=f_reg):
        if left_t:
            cv.create_text(x_l, yp, text=left_t, font=fl, fill=_TEXT_INK, anchor="w")
        if right_t:
            cv.create_text(x_r, yp, text=right_t, font=fr, fill=_TEXT_INK, anchor="e")

    y = 14
    # 1. Logo PÃES CARI [pão] CA
    logo_im = _get_brand_banner_photo(min(308, paper_w - 28), 38, master=cv)
    cv._brand_logo_ref = logo_im
    cv.create_image(cx, y + 19, image=logo_im, anchor="center")
    y += 44

    if tipo_nota == "nfce":
        y_end = _render_nfce_canvas(cv, d, paper_w, y + 2)
        total_h = max(140, int(round(y_end + 10)))
        cv.configure(height=total_h, scrollregion=(0, 0, paper_w, total_h))
        return total_h

    # 2. Dados da empresa (nas 4 notas de cliente; omitidos no Fechamento de Caixa)
    store = _get_store_info()
    if tipo_nota != "fechamento":
        cv.create_text(cx, y + 7, text=f"CNPJ: {store['cnpj']}", font=f_reg, fill=_TEXT_INK, anchor="center")
        y += 17
        cv.create_text(cx, y + 7, text=f"WhatsApp: {store['whatsapp']}", font=f_reg, fill=_TEXT_INK, anchor="center")
        y += 17
        cv.create_text(cx, y + 7, text=store["instagram"], font=f_reg, fill=_TEXT_INK, anchor="center")
        y += 18
    else:
        y += 4

    # 3. Faixa título entre linhas sólidas
    titles_map = {
        "orcamento": "ORÇAMENTO",
        "venda_prazo": "VENDA A PRAZO",
        "venda_avista": "VENDA",
        "recebimento": "COMPROVANTE DE RECEBIMENTO",
        "fechamento": "FECHAMENTO DE CAIXA",
    }
    _solid(y)
    y += 14
    cv.create_text(cx, y, text=titles_map.get(tipo_nota, "COMPROVANTE"), font=f_bold, fill=_TEXT_INK, anchor="center")
    y += 14
    _solid(y)
    y += 14

    if tipo_nota in ("orcamento", "venda_prazo", "venda_avista"):
        lbl_doc = "Orçamento" if tipo_nota == "orcamento" else ("Nota" if tipo_nota == "venda_prazo" else "Pedido")
        _lr(y, f"{lbl_doc}: {d.get('numero_fmt', '#0001')}", d.get("data", ""))
        y += 18
        right_hora = "" if tipo_nota == "orcamento" else d.get("local", "Balcão / Retirada")
        _lr(y, f"Hora: {d.get('hora', '')}", right_hora)
        y += 18
        cli_lines = _wrap_text_mono(f"Cliente: {d.get('cliente', 'Consumidor final')}", f_reg_m, x_r - x_l)
        for cl in cli_lines:
            cv.create_text(x_l, y, text=cl, font=f_reg, fill=_TEXT_INK, anchor="w")
            y += 17

        y += 3
        _dashed(y)
        y += 13

        x_item = x_l + 42
        cv.create_text(x_l, y, text="QTD", font=f_bold, fill=_TEXT_INK, anchor="w")
        cv.create_text(x_item, y, text="ITEM", font=f_bold, fill=_TEXT_INK, anchor="w")
        cv.create_text(x_r, y, text="TOTAL", font=f_bold, fill=_TEXT_INK, anchor="e")
        y += 12
        _dashed(y)
        y += 14

        max_item_px = max(90, int(x_r - x_item - 82))
        for it in (d.get("itens") or []):
            q_txt = _fmt_qty_x(it.get("qtd", 1))
            v_txt = _fmt_brl(it.get("valor", 0.0))
            n_lines = _wrap_text_mono(str(it.get("nome") or "Produto"), f_reg_m, max_item_px)
            cv.create_text(x_l, y, text=q_txt, font=f_reg, fill=_TEXT_INK, anchor="w")
            cv.create_text(x_item, y, text=n_lines[0], font=f_reg, fill=_TEXT_INK, anchor="w")
            cv.create_text(x_r, y, text=v_txt, font=f_reg, fill=_TEXT_INK, anchor="e")
            y += 17
            for extra_l in n_lines[1:]:
                cv.create_text(x_item, y, text=extra_l, font=f_reg, fill=_TEXT_INK, anchor="w")
                y += 17
            obs = str(it.get("obs") or "").strip()
            if obs:
                for ol in _wrap_text_mono(f"Obs: {obs}", f_reg_m, x_r - x_item - 4):
                    cv.create_text(x_item, y, text=ol, font=f_sub, fill="#334155", anchor="w")
                    y += 16
            y += 3

        _dashed(y)
        y += 14

        sub_v = float(d.get("subtotal") or 0.0)
        desc_v = float(d.get("desconto") or 0.0)
        taxa_v = float(d.get("taxa_entrega") or 0.0)
        tot_v = float(d.get("total") or 0.0)

        _lr(y, "Subtotal:", _fmt_brl(sub_v))
        y += 18
        desc_fmt = f"-{_fmt_brl(desc_v)}" if desc_v > 0.005 else _fmt_brl(0.0)
        _lr(y, d.get("desconto_label", "Desconto (Cupom):"), desc_fmt)
        y += 18
        _lr(y, "Taxa de Entrega:", _fmt_brl(taxa_v))
        y += 13

        _dashed(y)
        y += 15
        _lr(y, "TOTAL:", _fmt_brl(tot_v), fl=f_tot, fr=f_tot)
        y += 20

        if tipo_nota == "venda_prazo":
            _lr(y, "Situação:", d.get("situacao_label", "A prazo (Em aberto)"))
            y += 16
        else:
            _lr(y, "Pagamento:", d.get("pagamento_label", "Orçamento" if tipo_nota == "orcamento" else "Pix (Pago)"))
            y += 16
            if tipo_nota == "venda_avista" and float(d.get("troco") or 0.0) > 0.005:
                _lr(y, "Troco:", _fmt_brl(d.get("troco") or 0.0))
                y += 16

        if tipo_nota in ("venda_prazo", "venda_avista"):
            _dashed(y)
            y += 12
            # Box tracejado INDIQUE E GANHE
            promo_lines = _wrap_text_mono(store["indique_texto"], tkfont.Font(font=f_promo_b, root=cv), x_r - x_l - 22)
            box_h = 28 + len(promo_lines) * 16 + 8
            cv.create_rectangle(x_l, y, x_r, y + box_h, outline="#1E293B", width=1.1, dash=(4, 3))
            cv.create_text(cx, y + 14, text="INDIQUE E GANHE", font=f_promo_t, fill=_TEXT_INK, anchor="center")
            py = y + 32
            for pl in promo_lines:
                cv.create_text(cx, py, text=pl, font=f_promo_b, fill=_TEXT_INK, anchor="center")
                py += 16
            y += box_h + 16

            if tipo_nota == "venda_prazo":
                cv.create_text(cx, y, text="IMPORTANTE: ASSINATURA OBRIGATÓRIA", font=f_bold, fill=_TEXT_INK, anchor="center")
                y += 28
                cv.create_line(x_l + 14, y, x_r - 14, y, fill="#0F172A", width=1.2)
                y += 13
                cv.create_text(cx, y, text=f"Assinatura — {d.get('cliente', 'Cliente')}", font=f_sub, fill=_TEXT_INK, anchor="center")
                y += 20

            cv.create_text(cx, y, text="Obrigado pela preferência!", font=f_reg, fill=_TEXT_INK, anchor="center")
            y += 17
            cv.create_text(cx, y, text="*** Documento não fiscal ***", font=f_sub, fill="#334155", anchor="center")
            y += 16

    elif tipo_nota == "recebimento":
        _lr(y, f"Recibo: {d.get('numero_fmt', '#0001')}", d.get("data", ""))
        y += 18
        _lr(y, f"Hora: {d.get('hora', '')}", d.get("tipo_baixa_hdr", "Baixa de Débito"))
        y += 18
        for cl in _wrap_text_mono(f"Cliente: {d.get('cliente', 'Cliente')}", f_reg_m, x_r - x_l):
            cv.create_text(x_l, y, text=cl, font=f_reg, fill=_TEXT_INK, anchor="w")
            y += 17

        y += 3
        _dashed(y)
        y += 15
        _lr(y, "Pix:", _fmt_brl(d.get("pix", 0.0)))
        y += 19
        _lr(y, "Dinheiro:", _fmt_brl(d.get("dinheiro", 0.0)))
        y += 19
        _lr(y, "Cartão:", _fmt_brl(d.get("cartao", 0.0)))
        y += 13
        _dashed(y)
        y += 15
        _lr(y, "TOTAL RECEBIDO:", _fmt_brl(d.get("total_recebido", 0.0)))
        y += 20
        _lr(y, "SALDO RESTANTE:", _fmt_brl(d.get("saldo_restante", 0.0)), fl=f_tot, fr=f_tot)
        y += 20

    elif tipo_nota == "fechamento":
        _lr(y, f"Turno: {d.get('turno', 'PDV')}", d.get("data", ""))
        y += 18
        _lr(y, f"Hora: {d.get('hora', '')}", f"Operador: {d.get('operador', 'Admin')}")
        y += 14
        _dashed(y)
        y += 14

        cv.create_text(x_l, y, text="ENTRADAS POR FORMA", font=f_bold, fill=_TEXT_INK, anchor="w")
        y += 19
        _lr(y, "Pix:", _fmt_brl(d.get("pix", 0.0)))
        y += 18
        _lr(y, "Dinheiro:", _fmt_brl(d.get("dinheiro", 0.0)))
        y += 18
        _lr(y, "Cartão:", _fmt_brl(d.get("cartao", 0.0)))
        y += 18
        _lr(y, "Total de entradas:", _fmt_brl(d.get("total_entradas", 0.0)))
        y += 13

        _dashed(y)
        y += 14
        cv.create_text(x_l, y, text="MOVIMENTAÇÕES", font=f_bold, fill=_TEXT_INK, anchor="w")
        y += 19
        _lr(y, "Vendas a prazo (aberto):", _fmt_brl(d.get("vendas_prazo_aberto", 0.0)))
        y += 18
        _lr(y, "Receb. devedores:", _fmt_brl(d.get("receb_devedores", 0.0)))
        y += 18
        sang = float(d.get("sangrias") or 0.0)
        sang_txt = f"-{_fmt_brl(sang)}" if sang > 0.005 else _fmt_brl(0.0)
        _lr(y, "Sangrias / Retiradas:", sang_txt)
        y += 13

        _dashed(y)
        y += 14
        _lr(y, "Fundo inicial:", _fmt_brl(d.get("fundo_inicial", 0.0)))
        y += 13

        _dashed(y)
        y += 16
        _lr(y, "TOTAL EM CAIXA:", _fmt_brl(d.get("total_em_caixa", 0.0)), fl=f_tot, fr=f_tot)
        y += 20
        dif = float(d.get("diferenca") or 0.0)
        dif_txt = f"-{_fmt_brl(abs(dif))}" if dif < -0.005 else _fmt_brl(dif)
        _lr(y, "Diferença:", dif_txt)
        y += 18

    total_h = max(140, int(round(y + 10)))
    cv.configure(height=total_h, scrollregion=(0, 0, paper_w, total_h))
    return total_h


# ─────────────────────────────────────────────────────────────────────────────
# Exportação e Impressão HTML 80mm térmica
# ─────────────────────────────────────────────────────────────────────────────

def _html_esc(txt: str) -> str:
    return (
        str(txt or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _brand_banner_data_uri() -> str:
    try:
        im = _render_brand_banner_pil(336, 40)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/png;base64,{b64}"
    except Exception:
        return ""


def _build_nfce_html(d: dict, logo_html: str) -> str:
    """Gera o HTML 80mm térmico da DANFE NFC-e seguindo exatamente o modelo aprovado."""
    parts: list[str] = []
    parts.append('<div class="hdr-left">')
    parts.append(f'<div>{_html_esc(d.get("razao_social"))}</div>')
    parts.append(f'<div>{_html_esc(d.get("end_linha1"))}</div>')
    parts.append(f'<div>{_html_esc(d.get("end_linha2"))}</div>')
    parts.append(f'<div>CNPJ: {_html_esc(d.get("cnpj"))} &nbsp;IE: {_html_esc(d.get("ie"))}</div>')
    parts.append(f'<div>Telefone: {_html_esc(d.get("telefone"))} &nbsp;Data: {_html_esc(d.get("data"))} - {_html_esc(d.get("hora"))}</div>')
    parts.append('</div>')

    parts.append('<hr class="dash">')
    parts.append('<div class="center nfce-tit"><div>Documento Auxiliar</div><div>da Nota Fiscal de Consumidor Eletrônica</div></div>')
    if str(d.get("ambiente") or "homologacao") != "producao":
        parts.append('<div class="homol-box">EMITIDA EM AMBIENTE DE HOMOLOGAÇÃO - SEM VALOR FISCAL</div>')

    parts.append('<hr class="dash">')
    parts.append('<div class="nfce-hdr"><span>CÓD</span><span>DESCRIÇÃO</span><span class="r">QTD</span><span class="r">VL.UN</span><span class="r">TOTAL</span></div>')
    parts.append('<hr class="dash">')

    for it in (d.get("itens") or []):
        q_raw = float(it.get("qtd") or 1.0)
        q_num = str(int(round(q_raw))) if abs(q_raw - round(q_raw)) < 0.005 else f"{q_raw:.2f}".replace(".", ",")
        qtd_s = f"{q_num} {str(it.get('un') or 'UN')[:3]}"
        parts.append(
            f'<div class="nfce-row">'
            f'<span>{_html_esc(str(it.get("cod") or "001"))}</span>'
            f'<span>{_html_esc(it.get("nome"))}</span>'
            f'<span class="r">{_html_esc(qtd_s)}</span>'
            f'<span class="r">{_html_esc(_fmt_num_only(it.get("vl_un", 0.0)))}</span>'
            f'<span class="r">{_html_esc(_fmt_num_only(it.get("total", 0.0)))}</span>'
            f'</div>'
        )

    parts.append('<hr class="dash">')
    qt_tot = float(d.get("qtd_total_itens") or 0.0)
    qt_disp = str(int(round(qt_tot))) if abs(qt_tot - round(qt_tot)) < 0.005 else f"{qt_tot:.2f}".replace(".", ",")
    parts.append(f'<div class="lr"><span>Qtd. total de itens:</span><span>{_html_esc(qt_disp)}</span></div>')
    parts.append(f'<div class="lr"><span>Valor total dos produtos:</span><span>{_html_esc(_fmt_brl(d.get("valor_produtos", 0.0)))}</span></div>')
    desc_v = float(d.get("desconto") or 0.0)
    desc_s = f"-{_fmt_brl(desc_v)}" if desc_v > 0.005 else _fmt_brl(0.0)
    parts.append(f'<div class="lr"><span>Desconto:</span><span>{_html_esc(desc_s)}</span></div>')
    if float(d.get("taxa_entrega") or 0.0) > 0.005:
        parts.append(f'<div class="lr"><span>Taxa de Entrega:</span><span>{_html_esc(_fmt_brl(d.get("taxa_entrega", 0.0)))}</span></div>')

    parts.append('<hr class="dash">')
    parts.append(f'<div class="lr total"><span>VALOR A PAGAR:</span><span>{_html_esc(_fmt_brl(d.get("valor_pagar", 0.0)))}</span></div>')
    parts.append('<div class="lr small"><span>FORMA PAGAMENTO</span><span>VALOR PAGO (R$)</span></div>')
    for pg in (d.get("pagamentos") or []):
        parts.append(f'<div class="lr"><span>{_html_esc(pg.get("forma"))}</span><span>{_html_esc(_fmt_brl(pg.get("valor", 0.0)))}</span></div>')
    if float(d.get("troco") or 0.0) > 0.005:
        parts.append(f'<div class="lr"><span>Troco:</span><span>{_html_esc(_fmt_brl(d.get("troco", 0.0)))}</span></div>')

    parts.append('<hr class="dash">')
    k1, k2 = _fmt_chave_nfce_lines(str(d.get("chave_acesso") or ""))
    parts.append('<div class="center chave-wrap">')
    parts.append('<div class="bold chave-t">Consulte Pela Chave de Acesso em:</div>')
    parts.append(f'<div class="chave-u">{_html_esc(d.get("consulta_url", "www.fazenda.rj.gov.br/nfce/consulta"))}</div>')
    parts.append(f'<div class="chave-k">{_html_esc(k1)}<br>{_html_esc(k2)}</div>')
    parts.append('</div>')

    parts.append('<hr class="dash">')
    qr_uri = _qr_data_uri(str(d.get("qrcode_url") or ""), box_px=96)
    num_s = f"NFC-e nº {int(d.get('numero') or 1):06d} Série {int(d.get('serie') or 1)} {d.get('data', '')} {d.get('hora_full', d.get('hora', ''))}"
    parts.append('<div class="qr-row">')
    if qr_uri:
        parts.append(f'<div class="qr-box"><img src="{qr_uri}" alt="QR Code NFC-e" style="width:88px;height:88px;display:block;"></div>')
    parts.append('<div class="qr-meta">')
    parts.append(f'<div class="bold">{_html_esc(d.get("consumidor_texto"))}</div>')
    parts.append(f'<div>{_html_esc(num_s)}</div>')
    parts.append(f'<div>Protocolo de autorização: {_html_esc(d.get("protocolo"))}</div>')
    parts.append(f'<div>Data da autorização: {_html_esc(d.get("data_autorizacao_str"))}</div>')
    parts.append('</div></div>')

    parts.append('<hr class="dash">')
    parts.append('<div class="foot-rj">')
    parts.append('<div>PROCON-RJ: Tel. 151, End. Av. Rio Branco, 25 - 5º andar, Centro/RJ.</div>')
    parts.append('<div>CODECON: Tel. 0800 282 7060, End. R. da Alfândega, 8 - Centro/RJ.</div>')
    parts.append('<div>Tributos Totais Incidentes (Lei Federal 12.741/2012): R$ 0,00 Federal e R$ 0,00 Estadual · MEI (CRT 4)</div>')
    parts.append(f'<div>CX: {_html_esc(d.get("caixa_num", "01"))} &nbsp;Operador: {_html_esc(d.get("operador", "Admin"))} &nbsp;Pedido: {_html_esc(d.get("pedido_num_fmt", "#0001"))}</div>')
    parts.append('</div>')

    vc = d.get("via_cliente") if isinstance(d.get("via_cliente"), dict) else {}
    if vc:
        parts.append('<hr class="dash">')
        parts.append('<div class="foot-rj">')
        parts.append(f'<div>{_html_esc(vc.get("titulo", "Via Cliente"))}</div>')
        l2 = f'Valor: {_fmt_brl(vc.get("valor", 0.0))}'
        if vc.get("bandeira"):
            l2 += f' &nbsp;Bandeira: {_html_esc(vc["bandeira"])}'
        parts.append(f'<div>{l2}</div>')
        if float(vc.get("troco") or 0.0) > 0.005:
            parts.append(f'<div>Troco: {_html_esc(_fmt_brl(vc.get("troco", 0.0)))}</div>')
        if vc.get("card_mask") or vc.get("nsu"):
            c_txt = " &nbsp;".join(
                p for p in (
                    f"Card: {_html_esc(vc['card_mask'])}" if vc.get("card_mask") else "",
                    f"NSU: {_html_esc(vc['nsu'])}" if vc.get("nsu") else "",
                ) if p
            )
            parts.append(f'<div>{c_txt}</div>')
        if vc.get("rede"):
            parts.append(f'<div>Rede: {_html_esc(vc["rede"])}</div>')
        if vc.get("autorizacao") or vc.get("data_nsu"):
            a_txt = " &nbsp;".join(
                p for p in (
                    f"Autorização: {_html_esc(vc['autorizacao'])}" if vc.get("autorizacao") else "",
                    f"Data Pag.: {_html_esc(vc['data_nsu'])}" if vc.get("data_nsu") else "",
                ) if p
            )
            parts.append(f'<div>{a_txt}</div>')
        parts.append('</div>')

    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>DANFE NFC-e — Pães Carioca</title>
<style>
  @page {{ size: 80mm auto; margin: 4mm; }}
  body {{ font-family: 'Courier New', Consolas, monospace; font-size: 11px; color: #0F172A; margin: 0; padding: 10px; background: #fff; }}
  .wrap {{ width: 72mm; margin: 0 auto; }}
  .center {{ text-align: center; }}
  .bold {{ font-weight: 700; }}
  .small {{ font-size: 10.5px; }}
  .hdr-left {{ font-size: 10.2px; line-height: 1.42; margin: 4px 0 6px; }}
  .nfce-tit {{ font-size: 11px; line-height: 1.35; padding: 2px 0; }}
  .homol-box {{ border: 1px solid #D97706; background: #FFFBEB; color: #92400E; font-weight: 700; font-size: 9.5px; text-align: center; padding: 4px; margin: 5px 0; }}
  hr.dash {{ border: none; border-top: 1px dashed #334155; margin: 6px 0; }}
  .nfce-hdr, .nfce-row {{ display: grid; grid-template-columns: 34px 1fr 42px 46px 50px; gap: 3px; font-size: 10.5px; line-height: 1.42; }}
  .r {{ text-align: right; white-space: nowrap; }}
  .lr {{ display: flex; justify-content: space-between; line-height: 1.42; }}
  .total {{ font-weight: 700; font-size: 13px; margin: 2px 0; }}
  .chave-wrap {{ line-height: 1.42; }}
  .chave-t {{ font-size: 12px; }}
  .chave-u, .chave-k {{ font-size: 11.2px; }}
  .qr-row {{ display: flex; align-items: center; gap: 8px; margin: 6px 0; }}
  .qr-box {{ flex-shrink: 0; border: 1px solid #CBD5E1; padding: 3px; background: #fff; }}
  .qr-meta {{ flex: 1; min-width: 0; font-size: 9.5px; line-height: 1.4; }}
  .foot-rj {{ font-size: 9.5px; line-height: 1.42; }}
</style></head><body>
<div class="wrap">
  {logo_html}
  {''.join(parts)}
</div>
<script>window.onload = function(){{ window.print(); }};</script>
</body></html>"""


def build_nota_html(tipo_nota: str, dados: dict) -> str:
    d = dict(dados or {})
    logo_uri = _brand_banner_data_uri()
    logo_html = (
        f'<img src="{logo_uri}" alt="Pães Carioca" style="width:240px;height:auto;display:block;margin:0 auto 4px;">'
        if logo_uri
        else '<div style="font-size:22px;font-weight:900;letter-spacing:1px;text-align:center;">PÃES CARIOCA</div>'
    )

    if tipo_nota == "nfce":
        return _build_nfce_html(d, logo_html)

    store = _get_store_info()
    store_html = ""
    if tipo_nota != "fechamento":
        store_html = (
            f'<div class="center">CNPJ: {_html_esc(store["cnpj"])}</div>'
            f'<div class="center">WhatsApp: {_html_esc(store["whatsapp"])}</div>'
            f'<div class="center" style="margin-bottom:6px;">{_html_esc(store["instagram"])}</div>'
        )

    titles_map = {
        "orcamento": "ORÇAMENTO",
        "venda_prazo": "VENDA A PRAZO",
        "venda_avista": "VENDA",
        "recebimento": "COMPROVANTE DE RECEBIMENTO",
        "fechamento": "FECHAMENTO DE CAIXA",
    }
    title_t = titles_map.get(tipo_nota, "COMPROVANTE")

    body_parts: list[str] = []
    if tipo_nota in ("orcamento", "venda_prazo", "venda_avista"):
        lbl_doc = "Orçamento" if tipo_nota == "orcamento" else ("Nota" if tipo_nota == "venda_prazo" else "Pedido")
        right_hora = "" if tipo_nota == "orcamento" else _html_esc(d.get("local", "Balcão / Retirada"))
        body_parts.append(f'<div class="lr"><span>{lbl_doc}: {_html_esc(d.get("numero_fmt"))}</span><span>{_html_esc(d.get("data"))}</span></div>')
        body_parts.append(f'<div class="lr"><span>Hora: {_html_esc(d.get("hora"))}</span><span>{right_hora}</span></div>')
        body_parts.append(f'<div>Cliente: {_html_esc(d.get("cliente"))}</div>')
        body_parts.append('<hr class="dash">')
        body_parts.append('<div class="item-hdr"><span>QTD</span><span>ITEM</span><span>TOTAL</span></div>')
        body_parts.append('<hr class="dash">')
        for it in (d.get("itens") or []):
            q_s = _fmt_qty_x(it.get("qtd", 1))
            v_s = _fmt_brl(it.get("valor", 0.0))
            body_parts.append(
                f'<div class="item-row"><span class="q">{_html_esc(q_s)}</span>'
                f'<span class="n">{_html_esc(it.get("nome"))}</span>'
                f'<span class="v">{_html_esc(v_s)}</span></div>'
            )
            obs = str(it.get("obs") or "").strip()
            if obs:
                body_parts.append(f'<div class="obs">Obs: {_html_esc(obs)}</div>')
        body_parts.append('<hr class="dash">')
        desc_v = float(d.get("desconto") or 0.0)
        desc_fmt = f"-{_fmt_brl(desc_v)}" if desc_v > 0.005 else _fmt_brl(0.0)
        body_parts.append(f'<div class="lr"><span>Subtotal:</span><span>{_html_esc(_fmt_brl(d.get("subtotal", 0.0)))}</span></div>')
        body_parts.append(f'<div class="lr"><span>{_html_esc(d.get("desconto_label", "Desconto (Cupom):"))}</span><span>{_html_esc(desc_fmt)}</span></div>')
        body_parts.append(f'<div class="lr"><span>Taxa de Entrega:</span><span>{_html_esc(_fmt_brl(d.get("taxa_entrega", 0.0)))}</span></div>')
        body_parts.append('<hr class="dash">')
        body_parts.append(f'<div class="lr total"><span>TOTAL:</span><span>{_html_esc(_fmt_brl(d.get("total", 0.0)))}</span></div>')
        if tipo_nota == "venda_prazo":
            body_parts.append(f'<div class="lr"><span>Situação:</span><span>{_html_esc(d.get("situacao_label", "A prazo (Em aberto)"))}</span></div>')
        else:
            body_parts.append(f'<div class="lr"><span>Pagamento:</span><span>{_html_esc(d.get("pagamento_label", ""))}</span></div>')
            if tipo_nota == "venda_avista" and float(d.get("troco") or 0.0) > 0.005:
                body_parts.append(f'<div class="lr"><span>Troco:</span><span>{_html_esc(_fmt_brl(d.get("troco", 0.0)))}</span></div>')
        if tipo_nota in ("venda_prazo", "venda_avista"):
            body_parts.append('<hr class="dash">')
            body_parts.append(
                f'<div class="promo"><b>INDIQUE E GANHE</b><br>{_html_esc(store["indique_texto"])}</div>'
            )
            if tipo_nota == "venda_prazo":
                body_parts.append('<div class="center bold" style="margin-top:8px;">IMPORTANTE: ASSINATURA OBRIGATÓRIA</div>')
                body_parts.append('<div class="sig"></div>')
                body_parts.append(f'<div class="center small">Assinatura — {_html_esc(d.get("cliente", "Cliente"))}</div>')
            body_parts.append('<div class="center" style="margin-top:8px;">Obrigado pela preferência!</div>')
            body_parts.append('<div class="center small">*** Documento não fiscal ***</div>')

    elif tipo_nota == "recebimento":
        body_parts.append(f'<div class="lr"><span>Recibo: {_html_esc(d.get("numero_fmt"))}</span><span>{_html_esc(d.get("data"))}</span></div>')
        body_parts.append(f'<div class="lr"><span>Hora: {_html_esc(d.get("hora"))}</span><span>{_html_esc(d.get("tipo_baixa_hdr", "Baixa de Débito"))}</span></div>')
        body_parts.append(f'<div>Cliente: {_html_esc(d.get("cliente"))}</div>')
        body_parts.append('<hr class="dash">')
        body_parts.append(f'<div class="lr"><span>Pix:</span><span>{_html_esc(_fmt_brl(d.get("pix", 0.0)))}</span></div>')
        body_parts.append(f'<div class="lr"><span>Dinheiro:</span><span>{_html_esc(_fmt_brl(d.get("dinheiro", 0.0)))}</span></div>')
        body_parts.append(f'<div class="lr"><span>Cartão:</span><span>{_html_esc(_fmt_brl(d.get("cartao", 0.0)))}</span></div>')
        body_parts.append('<hr class="dash">')
        body_parts.append(f'<div class="lr"><span>TOTAL RECEBIDO:</span><span>{_html_esc(_fmt_brl(d.get("total_recebido", 0.0)))}</span></div>')
        body_parts.append(f'<div class="lr total"><span>SALDO RESTANTE:</span><span>{_html_esc(_fmt_brl(d.get("saldo_restante", 0.0)))}</span></div>')

    elif tipo_nota == "fechamento":
        body_parts.append(f'<div class="lr"><span>Turno: {_html_esc(d.get("turno"))}</span><span>{_html_esc(d.get("data"))}</span></div>')
        body_parts.append(f'<div class="lr"><span>Hora: {_html_esc(d.get("hora"))}</span><span>Operador: {_html_esc(d.get("operador"))}</span></div>')
        body_parts.append('<hr class="dash">')
        body_parts.append('<div class="bold">ENTRADAS POR FORMA</div>')
        body_parts.append(f'<div class="lr"><span>Pix:</span><span>{_html_esc(_fmt_brl(d.get("pix", 0.0)))}</span></div>')
        body_parts.append(f'<div class="lr"><span>Dinheiro:</span><span>{_html_esc(_fmt_brl(d.get("dinheiro", 0.0)))}</span></div>')
        body_parts.append(f'<div class="lr"><span>Cartão:</span><span>{_html_esc(_fmt_brl(d.get("cartao", 0.0)))}</span></div>')
        body_parts.append(f'<div class="lr"><span>Total de entradas:</span><span>{_html_esc(_fmt_brl(d.get("total_entradas", 0.0)))}</span></div>')
        body_parts.append('<hr class="dash">')
        body_parts.append('<div class="bold">MOVIMENTAÇÕES</div>')
        body_parts.append(f'<div class="lr"><span>Vendas a prazo (aberto):</span><span>{_html_esc(_fmt_brl(d.get("vendas_prazo_aberto", 0.0)))}</span></div>')
        body_parts.append(f'<div class="lr"><span>Receb. devedores:</span><span>{_html_esc(_fmt_brl(d.get("receb_devedores", 0.0)))}</span></div>')
        sang = float(d.get("sangrias") or 0.0)
        sang_txt = f"-{_fmt_brl(sang)}" if sang > 0.005 else _fmt_brl(0.0)
        body_parts.append(f'<div class="lr"><span>Sangrias / Retiradas:</span><span>{_html_esc(sang_txt)}</span></div>')
        body_parts.append('<hr class="dash">')
        body_parts.append(f'<div class="lr"><span>Fundo inicial:</span><span>{_html_esc(_fmt_brl(d.get("fundo_inicial", 0.0)))}</span></div>')
        body_parts.append('<hr class="dash">')
        body_parts.append(f'<div class="lr total"><span>TOTAL EM CAIXA:</span><span>{_html_esc(_fmt_brl(d.get("total_em_caixa", 0.0)))}</span></div>')
        dif = float(d.get("diferenca") or 0.0)
        dif_txt = f"-{_fmt_brl(abs(dif))}" if dif < -0.005 else _fmt_brl(dif)
        body_parts.append(f'<div class="lr"><span>Diferença:</span><span>{_html_esc(dif_txt)}</span></div>')

    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>{_html_esc(title_t)} — Pães Carioca</title>
<style>
  @page {{ size: 80mm auto; margin: 4mm; }}
  body {{ font-family: 'Courier New', Consolas, monospace; font-size: 12px; color: #0F172A; margin: 0; padding: 10px; background: #fff; }}
  .wrap {{ width: 72mm; margin: 0 auto; }}
  .center {{ text-align: center; }}
  .bold {{ font-weight: 700; }}
  .small {{ font-size: 11px; }}
  hr.solid {{ border: none; border-top: 1.5px solid #0F172A; margin: 6px 0; }}
  hr.dash {{ border: none; border-top: 1px dashed #334155; margin: 6px 0; }}
  .lr {{ display: flex; justify-content: space-between; line-height: 1.45; }}
  .item-hdr {{ display: grid; grid-template-columns: 36px 1fr auto; font-weight: 700; gap: 4px; }}
  .item-row {{ display: grid; grid-template-columns: 36px 1fr auto; gap: 4px; line-height: 1.45; }}
  .item-row .v {{ text-align: right; white-space: nowrap; }}
  .obs {{ margin-left: 40px; font-size: 11px; color: #334155; margin-bottom: 2px; }}
  .total {{ font-weight: 700; font-size: 14px; margin: 2px 0; }}
  .promo {{ border: 1px dashed #1E293B; padding: 6px 8px; text-align: center; margin: 8px 0; font-size: 11px; line-height: 1.4; }}
  .sig {{ border-bottom: 1.2px solid #0F172A; margin: 22px 14px 4px; }}
</style></head><body>
<div class="wrap">
  {logo_html}
  {store_html}
  <hr class="solid">
  <div class="center bold">{_html_esc(title_t)}</div>
  <hr class="solid">
  {''.join(body_parts)}
</div>
<script>window.onload = function(){{ window.print(); }};</script>
</body></html>"""


def print_nota_html(tipo_nota: str, dados: dict, open_browser: bool = True) -> str:
    """Grava a nota em HTML 80mm e dispara impressão no aplicativo padrão do sistema."""
    html = build_nota_html(tipo_nota, dados)
    out_path = os.path.join(tempfile.gettempdir(), f"pdv_nota_{tipo_nota}.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    if open_browser and sys.platform == "win32":
        try:
            os.startfile(out_path)
        except Exception:
            pass
    return out_path


# ─────────────────────────────────────────────────────────────────────────────
# Modal de Pré-Visualização e Impressão da Nota
# ─────────────────────────────────────────────────────────────────────────────

def show_nota_preview_modal(
    owner_widget,
    tipo_nota: str,
    dados: dict,
    app=None,
    on_print_fn=None,
    on_close_fn=None,
):
    """Abre modal flutuante arredondado com a pré-visualização da nota térmica e botão Imprimir."""
    top = owner_widget.winfo_toplevel()
    top.update_idletasks()
    rx, ry, rw, rh = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

    paper_w = 344
    mw = 420
    mh = min(max(440, rh - 48), 720)

    scrim = tk.Toplevel(top)
    scrim.overrideredirect(True)
    scrim.configure(bg="#000000")
    try:
        scrim.attributes("-alpha", 0.38)
    except Exception:
        pass
    scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
    _set_win32_owner(scrim, top)

    dlg = tk.Toplevel(top)
    dlg.overrideredirect(True)
    dlg.configure(bg=_BG_MODAL)
    mx = rx + (rw - mw) // 2
    my = ry + (rh - mh) // 2
    dlg.geometry(f"{mw}x{mh}+{mx}+{my}")
    _set_win32_owner(dlg, top)

    try:
        if sys.platform == "win32":
            dlg.update_idletasks()
            u32 = ctypes.windll.user32
            dwm = ctypes.windll.dwmapi
            hwnd = u32.GetParent(dlg.winfo_id()) or dlg.winfo_id()
            dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)
    except Exception:
        pass

    scrim.lift(top)
    dlg.lift(scrim)
    dlg.focus_force()

    closed = {"v": False}

    def _close(_=None):
        if closed["v"]:
            return
        closed["v"] = True
        for w in (dlg, scrim):
            try:
                if w is not None and w.winfo_exists():
                    w.destroy()
            except Exception:
                pass
        _bring_window_front(top)
        if callable(on_close_fn):
            try:
                on_close_fn()
            except Exception:
                pass

    scrim.bind("<Button-1>", _close)
    dlg.bind("<Escape>", _close)

    # Cabeçalho discreto do modal
    hdr = tk.Frame(dlg, bg=_BG_MODAL)
    hdr.pack(fill="x", padx=18, pady=(14, 8))

    titles_hdr = {
        "orcamento": "Nota de Orçamento",
        "venda_prazo": "Nota — Venda a Prazo",
        "venda_avista": "Nota de Venda",
        "recebimento": "Comprovante de Recebimento",
        "fechamento": "Nota — Fechamento de Caixa",
        "nfce": "DANFE NFC-e — Nota Fiscal",
    }
    _CrispText(
        hdr,
        text=titles_hdr.get(tipo_nota, "Visualizar Nota"),
        font=_get_font(12, "bold"),
        fg="#0F172A",
        bg=_BG_MODAL,
    ).pack(side="left")

    btn_x = tk.Canvas(hdr, width=28, height=28, bg=_BG_MODAL, bd=0, highlightthickness=0, cursor="hand2")
    btn_x.pack(side="right")
    ico_xn = _make_close_icon((10, 10), color=(71, 85, 105, 255), master=btn_x)
    bg_xh = _make_box_img(28, 28, 7, _hex_to_rgba("#E8E4DA"), (0, 0, 0, 0), 0.0, master=btn_x)
    btn_x._refs = (ico_xn, bg_xh)

    def _draw_x(hov: bool):
        btn_x.delete("all")
        if hov:
            btn_x.create_image(14, 14, image=bg_xh, anchor="center")
        btn_x.create_image(14, 14, image=ico_xn, anchor="center")

    _draw_x(False)
    btn_x.bind("<Enter>", lambda _e: _draw_x(True))
    btn_x.bind("<Leave>", lambda _e: _draw_x(False))
    btn_x.bind("<Button-1>", _close)

    # Rodapé fixo com ações
    foot = tk.Frame(dlg, bg=_BG_MODAL)
    foot.pack(side="bottom", fill="x", padx=18, pady=(8, 14))

    def _do_print(_=None):
        if callable(on_print_fn):
            try:
                on_print_fn()
            except Exception:
                pass
        else:
            print_nota_html(tipo_nota, dados, open_browser=True)
        if app and hasattr(app, "show_toast"):
            app.show_toast("Nota enviada para impressão!")
        _close()

    _PillButton(
        foot,
        text="Imprimir Nota",
        font=_get_font(9.8, "bold"),
        fg="#FFFFFF",
        bg_hex="#0B1B33",
        hover_hex="#162B4E",
        parent_bg=_BG_MODAL,
        radius=9,
        height=38,
        padx=18,
        command=_do_print,
    ).pack(side="right")

    _PillButton(
        foot,
        text="Fechar (ESC)",
        font=_get_font(9.8, "semibold"),
        fg="#1E293B",
        bg_hex="#FFFFFF",
        hover_hex="#EFECE3",
        parent_bg=_BG_MODAL,
        border_hex="#CBD5E1",
        radius=9,
        height=38,
        padx=16,
        command=_close,
    ).pack(side="right", padx=(0, 10))

    # Área rolável com folha de papel branco centralizada sobre o creme
    scroll_wrap = tk.Frame(dlg, bg=_BG_MODAL)
    scroll_wrap.pack(side="top", fill="both", expand=True, padx=16, pady=(2, 4))

    sb = _ThinScrollbar(scroll_wrap, bg=_BG_MODAL, width=7)
    outer_cv = tk.Canvas(scroll_wrap, bg=_BG_MODAL, bd=0, highlightthickness=0)
    sb.pack(side="right", fill="y", padx=(4, 0))
    outer_cv.pack(side="left", fill="both", expand=True)
    outer_cv.configure(yscrollcommand=sb.set)
    sb._cmd = outer_cv.yview

    paper_holder = tk.Frame(outer_cv, bg=_PAPER_BG, highlightbackground=_BORDER_PAPER, highlightthickness=1)
    paper_cv = tk.Canvas(paper_holder, width=paper_w, height=400, bg=_PAPER_BG, bd=0, highlightthickness=0)
    paper_cv.pack(fill="both", expand=True)

    receipt_h = render_nota_to_canvas(paper_cv, tipo_nota, dados, paper_w=paper_w)

    # Ajusta altura do modal quando a nota couber por inteiro sem sobrar espaço vazio
    ideal_h = min(max(360, receipt_h + 122), max(460, rh - 44))
    my_i = ry + (rh - ideal_h) // 2
    dlg.geometry(f"{mw}x{ideal_h}+{mx}+{my_i}")

    need_scroll = (receipt_h + 110) > ideal_h
    if not need_scroll:
        sb.pack_forget()
    cv_w = (mw - 32 - (11 if need_scroll else 0))
    win_id = outer_cv.create_window(cv_w // 2, 4, window=paper_holder, anchor="n")
    outer_cv.configure(scrollregion=(0, 0, cv_w, receipt_h + 16))

    def _on_wheel(e):
        if outer_cv.yview() != (0.0, 1.0):
            outer_cv.yview_scroll(-1 * int(e.delta / 120), "units")

    outer_cv.bind("<MouseWheel>", _on_wheel)
    paper_cv.bind("<MouseWheel>", _on_wheel)
    dlg.bind("<Control-p>", _do_print)
    dlg.bind("<Control-P>", _do_print)

    dlg._paper_cv = paper_cv
    dlg._tipo_nota = tipo_nota
    dlg._dados = dados
    dlg._close_fn = _close
    return dlg


def _validate_cpf_cnpj_digits(raw: str) -> tuple[bool, str]:
    """Valida CPF (11 dígitos) ou CNPJ (14 dígitos) opcionais antes de enviar à SEFAZ."""
    d = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if not d:
        return True, ""
    if len(d) == 11:
        if len(set(d)) == 1:
            return False, "CPF inválido (dígitos repetidos)."
        s1 = sum(int(d[i]) * (10 - i) for i in range(9))
        d1 = (s1 * 10 % 11) % 10
        s2 = sum(int(d[i]) * (11 - i) for i in range(10))
        d2 = (s2 * 10 % 11) % 10
        if int(d[9]) == d1 and int(d[10]) == d2:
            return True, d
        return False, "CPF inválido. Confira os 11 dígitos."
    if len(d) == 14:
        if len(set(d)) == 1:
            return False, "CNPJ inválido (dígitos repetidos)."
        w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        w2 = [6] + w1
        r1 = sum(int(d[i]) * w1[i] for i in range(12)) % 11
        d1 = 0 if r1 < 2 else 11 - r1
        r2 = sum(int(d[i]) * w2[i] for i in range(13)) % 11
        d2 = 0 if r2 < 2 else 11 - r2
        if int(d[12]) == d1 and int(d[13]) == d2:
            return True, d
        return False, "CNPJ inválido. Confira os 14 dígitos."
    return False, "Informe um CPF (11 dígitos), CNPJ (14 dígitos) ou deixe em branco."


def open_gerar_nota_dialog(
    owner_widget,
    venda: dict,
    app=None,
    on_done_fn=None,
):
    """
    Fluxo unificado do botão 'Gerar Nota (F6)' em Finalização de Venda e Últimas Vendas:
      - Orçamento -> abre visualização direta de Orçamento.
      - Venda com NFC-e já autorizada -> permite reimprimir DANFE NFC-e ou Nota Simples.
      - Venda sem NFC-e -> solicita CPF/CNPJ (opcional) e senha de login do usuário para
        emitir na SEFAZ-RJ, oferecendo também a opção de Nota Simples (Não Fiscal).
    """
    import threading
    from data.fiscal_config_db import get_fiscal_config, get_fiscal_readiness_summary, get_local_cert_config
    from data.nfce_engine import emit_nfce_for_venda
    from data.notas_fiscais_db import find_nota_by_venda
    from data.sistema_config_db import get_empresa_config
    from data.vendas_db import emitir_nota_fiscal, is_orcamento_record
    from data.vendedores_db import get_active_users, verify_user_credentials
    from pages.cadastro_produtos import _RoundedEntry, _RoundedSelect

    v = dict(venda or {})
    cod = str(v.get("codigo") or "").strip()

    if is_orcamento_record(v):
        t_orc, d_orc = build_nota_from_venda(v)
        return show_nota_preview_modal(owner_widget, t_orc, d_orc, app=app)

    existing_nf = find_nota_by_venda(cod, statuses=("autorizada",)) if cod else None
    emp = get_empresa_config()
    fisc = get_fiscal_config()
    cert = get_local_cert_config()
    readiness = get_fiscal_readiness_summary(emp, fisc, cert)

    top = owner_widget.winfo_toplevel()
    top.update_idletasks()
    rx, ry, rw, rh = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

    mw = 500
    mh = 456 if existing_nf is None else 365

    scrim = tk.Toplevel(top)
    scrim.overrideredirect(True)
    scrim.configure(bg="#000000")
    try:
        scrim.attributes("-alpha", 0.38)
    except Exception:
        pass
    scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
    _set_win32_owner(scrim, top)

    dlg = tk.Toplevel(top)
    dlg.overrideredirect(True)
    dlg.configure(bg=_BG_MODAL)
    mx = rx + (rw - mw) // 2
    my = ry + (rh - mh) // 2
    dlg.geometry(f"{mw}x{mh}+{mx}+{my}")
    _set_win32_owner(dlg, top)

    try:
        if sys.platform == "win32":
            dlg.update_idletasks()
            u32 = ctypes.windll.user32
            dwm = ctypes.windll.dwmapi
            hwnd = u32.GetParent(dlg.winfo_id()) or dlg.winfo_id()
            dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)
    except Exception:
        pass

    scrim.lift(top)
    dlg.lift(scrim)
    dlg.focus_force()

    state = {"closed": False, "busy": False}
    sel_ref: list[_RoundedSelect] = []

    def _close(_=None):
        if state["closed"] or state["busy"]:
            return
        state["closed"] = True
        for s in sel_ref:
            try:
                s.close_popup(redraw=False)
            except Exception:
                pass
        for w in (dlg, scrim):
            try:
                if w is not None and w.winfo_exists():
                    w.destroy()
            except Exception:
                pass
        _bring_window_front(top)

    scrim.bind("<Button-1>", _close)
    dlg.bind("<Escape>", _close)

    # Cabeçalho
    hdr = tk.Frame(dlg, bg=_BG_MODAL)
    hdr.pack(fill="x", padx=20, pady=(16, 10))
    _CrispText(
        hdr,
        text="Gerar Nota / Emitir NFC-e",
        font=_get_font(12.5, "bold"),
        fg="#0F172A",
        bg=_BG_MODAL,
    ).pack(side="left")

    btn_x = tk.Canvas(hdr, width=28, height=28, bg=_BG_MODAL, bd=0, highlightthickness=0, cursor="hand2")
    btn_x.pack(side="right")
    ico_xn = _make_close_icon((10, 10), color=(71, 85, 105, 255), master=btn_x)
    bg_xh = _make_box_img(28, 28, 7, _hex_to_rgba("#E8E4DA"), (0, 0, 0, 0), 0.0, master=btn_x)
    btn_x._refs = (ico_xn, bg_xh)

    def _draw_x(hov: bool):
        btn_x.delete("all")
        if hov:
            btn_x.create_image(14, 14, image=bg_xh, anchor="center")
        btn_x.create_image(14, 14, image=ico_xn, anchor="center")

    _draw_x(False)
    btn_x.bind("<Enter>", lambda _e: _draw_x(True))
    btn_x.bind("<Leave>", lambda _e: _draw_x(False))
    btn_x.bind("<Button-1>", _close)

    # Card central branco
    card_bd = tk.Frame(dlg, bg="#E2DDD3")
    card_bd.pack(fill="both", expand=True, padx=20, pady=(0, 12))
    card = tk.Frame(card_bd, bg="#FFFFFF")
    card.pack(fill="both", expand=True, padx=1, pady=1)
    inner = tk.Frame(card, bg="#FFFFFF")
    inner.pack(fill="both", expand=True, padx=18, pady=16)

    num_ped = _fmt_num_doc(v.get("numero") if v.get("numero") not in (None, "") else cod[-4:])
    val_tot = float(v.get("total_liquido", v.get("valor", 0.0)) or 0.0)
    cli_nome = _clean_cliente_nome(v.get("cliente") or v.get("cliente_nome") or "")

    sum_row = tk.Frame(inner, bg="#F8FAFC", highlightbackground="#E2E8F0", highlightthickness=1)
    sum_row.pack(fill="x", pady=(0, 14))
    sum_in = tk.Frame(sum_row, bg="#F8FAFC")
    sum_in.pack(fill="x", padx=12, pady=10)
    _CrispText(
        sum_in,
        text=f"Pedido {num_ped} · {_fmt_brl(val_tot)}",
        font=_get_font(10.5, "bold"),
        fg="#0F172A",
        bg="#F8FAFC",
    ).pack(anchor="w")
    _CrispText(
        sum_in,
        text=f"Cliente: {cli_nome}",
        font=_get_font(8.8),
        fg="#475569",
        bg="#F8FAFC",
    ).pack(anchor="w", pady=(2, 0))

    if existing_nf is not None:
        st_txt = f"NFC-e nº {int(existing_nf.get('numero') or 1):06d} (Série {int(existing_nf.get('serie') or 1)}) já autorizada na SEFAZ-RJ"
        st_col = "#15803D"
    elif readiness.get("ready"):
        amb_lbl = "Produção" if readiness.get("ambiente") == "producao" else "Homologação (Teste)"
        st_txt = f"Pronto para emissão direta na SEFAZ-RJ · Ambiente: {amb_lbl}"
        st_col = "#15803D" if readiness.get("ambiente") == "producao" else "#1D4ED8"
    else:
        faltam = ", ".join(readiness.get("missing") or [])
        st_txt = f"Credenciais pendentes ({faltam}) · Nota Simples disponível abaixo"
        st_col = "#B45309"

    tk.Label(
        sum_in,
        text=st_txt,
        font=_get_font(8.5, "semibold"),
        fg=st_col,
        bg="#F8FAFC",
        anchor="w",
        justify="left",
        wraplength=mw - 108,
    ).pack(fill="x", anchor="w", pady=(4, 0))

    def _print_simple():
        t_nota, d_nota = build_nota_from_venda(v)

        def _after_p():
            print_nota_html(t_nota, d_nota, open_browser=True)
            if cod:
                emitir_nota_fiscal(cod)
            if callable(on_done_fn):
                try:
                    on_done_fn()
                except Exception:
                    pass

        _close()
        show_nota_preview_modal(owner_widget, t_nota, d_nota, app=app, on_print_fn=_after_p)

    # Rodapé fixo
    foot = tk.Frame(dlg, bg=_BG_MODAL)
    foot.pack(side="bottom", fill="x", padx=20, pady=(0, 16))

    _PillButton(
        foot,
        text="Fechar (ESC)",
        font=_get_font(9.2, "semibold"),
        fg="#334155",
        bg_hex="#FFFFFF",
        hover_hex="#EFECE3",
        parent_bg=_BG_MODAL,
        border_hex="#CBD5E1",
        radius=9,
        height=38,
        padx=14,
        command=_close,
    ).pack(side="left")

    if existing_nf is not None:
        info_nf = tk.Frame(inner, bg="#FFFFFF")
        info_nf.pack(fill="x", pady=(4, 0))
        _CrispText(
            info_nf,
            text=f"Chave: {existing_nf.get('chave_acesso') or '—'}",
            font=_get_font(8.6),
            fg="#334155",
            bg="#FFFFFF",
        ).pack(anchor="w")
        _CrispText(
            info_nf,
            text=f"Protocolo SEFAZ-RJ: {existing_nf.get('protocolo') or '—'}",
            font=_get_font(8.6),
            fg="#334155",
            bg="#FFFFFF",
        ).pack(anchor="w", pady=(3, 0))

        def _open_existing_nfce():
            op_n = str(existing_nf.get("operador") or v.get("vendedor") or "Admin")
            t_nf, d_nf = build_nota_nfce(
                v,
                nota_fiscal=existing_nf,
                operador=op_n,
                consumidor_doc=str(existing_nf.get("cpf_cnpj") or ""),
                consumidor_nome=str(existing_nf.get("cliente_nome") or cli_nome),
            )
            _close()
            show_nota_preview_modal(owner_widget, t_nf, d_nf, app=app)

        _PillButton(
            foot,
            text="Visualizar NFC-e",
            font=_get_font(9.5, "bold"),
            fg="#FFFFFF",
            bg_hex="#0B1B33",
            hover_hex="#162B4E",
            parent_bg=_BG_MODAL,
            radius=9,
            height=38,
            padx=18,
            command=_open_existing_nfce,
        ).pack(side="right")

        _PillButton(
            foot,
            text="Nota Simples",
            font=_get_font(9.2, "semibold"),
            fg="#1E293B",
            bg_hex="#FFFFFF",
            hover_hex="#EFECE3",
            parent_bg=_BG_MODAL,
            border_hex="#CBD5E1",
            radius=9,
            height=38,
            padx=14,
            command=_print_simple,
        ).pack(side="right", padx=(0, 8))

        dlg._open_existing_fn = _open_existing_nfce
        dlg._print_simple_fn = _print_simple
        dlg._close_fn = _close
        return dlg

    # Campos para emissão de nova NFC-e: CPF/CNPJ (opcional) + Usuário & Senha de Login
    _CrispText(
        inner,
        text="CPF / CNPJ do Consumidor na Nota (opcional)",
        font=_get_font(9.0, "bold"),
        fg="#0F172A",
        bg="#FFFFFF",
    ).pack(anchor="w", pady=(0, 4))

    ent_cpf = _RoundedEntry(
        inner,
        placeholder="Deixe vazio para Consumidor não identificado",
        initial=str(v.get("cpf_nota") or ""),
        height=36,
        radius=9,
        bg_outer="#FFFFFF",
    )
    ent_cpf.pack(fill="x", pady=(0, 12))

    row_auth = tk.Frame(inner, bg="#FFFFFF")
    row_auth.pack(fill="x", pady=(0, 10))
    row_auth.columnconfigure(0, weight=5, uniform="nf_auth")
    row_auth.columnconfigure(1, weight=5, uniform="nf_auth")

    c_usr = tk.Frame(row_auth, bg="#FFFFFF")
    c_usr.grid(row=0, column=0, sticky="ew", padx=(0, 10))
    _CrispText(c_usr, text="Usuário Autorizador", font=_get_font(9.0, "bold"), fg="#0F172A", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))

    users = list(get_active_users(force_reload=True) or [])
    user_opts = [(str(u.get("nome") or u.get("usuario") or "Admin"), str(u.get("nome") or u.get("usuario") or "Admin")) for u in users]
    if not user_opts:
        user_opts = [("administrador", "administrador")]
    logged = str(getattr(app, "_logged_in_user", "") or "").strip()
    sel_key = user_opts[0][0]
    if logged:
        for uk, _ in user_opts:
            if uk.lower() == logged.lower():
                sel_key = uk
                break

    sel_user = _RoundedSelect(
        c_usr,
        options=user_opts,
        selected_key=sel_key,
        height=36,
        radius=9,
        bg_outer="#FFFFFF",
    )
    sel_user.pack(fill="x")
    sel_ref.append(sel_user)

    c_pwd = tk.Frame(row_auth, bg="#FFFFFF")
    c_pwd.grid(row=0, column=1, sticky="ew")
    _CrispText(c_pwd, text="Senha de Login *", font=_get_font(9.0, "bold"), fg="#0F172A", bg="#FFFFFF").pack(anchor="w", pady=(0, 4))
    ent_pwd = _RoundedEntry(
        c_pwd,
        placeholder="Digite sua senha...",
        height=36,
        radius=9,
        bg_outer="#FFFFFF",
        show="•",
    )
    ent_pwd.pack(fill="x")

    lbl_msg = tk.Label(
        inner,
        text="",
        font=_get_font(8.7, "semibold"),
        fg="#B91C1C",
        bg="#FFFFFF",
        anchor="w",
        justify="left",
        wraplength=mw - 80,
    )
    lbl_msg.pack(fill="x", pady=(4, 0))

    def _set_msg(txt: str, col: str = "#B91C1C"):
        if lbl_msg.winfo_exists():
            lbl_msg.configure(text=txt, fg=col)

    def _emit_nfce(_=None):
        if state["busy"] or state["closed"]:
            return
        cpf_ok, cpf_val = _validate_cpf_cnpj_digits(ent_cpf.get())
        if not cpf_ok:
            _set_msg(cpf_val, "#B91C1C")
            ent_cpf.focus_input()
            return

        usr_name = sel_user.get().strip()
        pwd_val = ent_pwd.get()
        if not str(pwd_val or "").strip():
            _set_msg("Informe a senha do usuário para autorizar a emissão da NFC-e.", "#B91C1C")
            ent_pwd.focus_input()
            return

        auth_ok, user_obj, auth_err = verify_user_credentials(usr_name, pwd_val)
        if not auth_ok:
            _set_msg(auth_err or "Senha incorreta para autorizar a emissão.", "#B91C1C")
            ent_pwd.focus_input()
            return

        if not readiness.get("ready"):
            faltam_s = ", ".join(readiness.get("missing") or [])
            _set_msg(
                f"Falta configurar em Gestão > Contador > Credenciais NFC-e: {faltam_s}.",
                "#B45309",
            )
            return

        state["busy"] = True
        btn_emit.set_style(text="Emitindo...", bg_hex="#334155", hover_hex="#334155")
        _set_msg("Assinando XML com Certificado A1 e comunicando com a SEFAZ-RJ...", "#1D4ED8")

        op_label = str((user_obj or {}).get("nome") or usr_name or "Admin")

        def _worker():
            res = emit_nfce_for_venda(
                v,
                consumidor_doc=cpf_val,
                consumidor_nome=cli_nome,
                operador=op_label,
            )

            def _apply():
                if state["closed"] or not dlg.winfo_exists():
                    return
                state["busy"] = False
                btn_emit.set_style(text="Emitir NFC-e", bg_hex="#0B1B33", hover_hex="#162B4E")
                if not res.get("ok"):
                    _set_msg(str(res.get("message") or "Não foi possível emitir a NFC-e."), "#B91C1C")
                    return

                if cod:
                    emitir_nota_fiscal(cod)
                if callable(on_done_fn):
                    try:
                        on_done_fn()
                    except Exception:
                        pass
                if app and hasattr(app, "show_toast"):
                    app.show_toast(str(res.get("message") or "NFC-e autorizada pela SEFAZ-RJ!"))

                nf_saved = res.get("nota_fiscal") or {}
                t_nf, d_nf = build_nota_nfce(
                    v,
                    nota_fiscal=nf_saved,
                    operador=op_label,
                    consumidor_doc=cpf_val,
                    consumidor_nome=cli_nome,
                )
                _close()
                show_nota_preview_modal(owner_widget, t_nf, d_nf, app=app)

            try:
                dlg.after(0, _apply)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    ent_pwd._ent.bind("<Return>", lambda _e: (_emit_nfce(), "break")[1])

    btn_emit = _PillButton(
        foot,
        text="Emitir NFC-e",
        font=_get_font(9.5, "bold"),
        fg="#FFFFFF",
        bg_hex="#0B1B33",
        hover_hex="#162B4E",
        parent_bg=_BG_MODAL,
        radius=9,
        height=38,
        padx=18,
        command=_emit_nfce,
    )
    btn_emit.pack(side="right")

    _PillButton(
        foot,
        text="Nota Simples",
        font=_get_font(9.2, "semibold"),
        fg="#1E293B",
        bg_hex="#FFFFFF",
        hover_hex="#EFECE3",
        parent_bg=_BG_MODAL,
        border_hex="#CBD5E1",
        radius=9,
        height=38,
        padx=14,
        command=_print_simple,
    ).pack(side="right", padx=(0, 8))

    dlg._ent_cpf = ent_cpf
    dlg._ent_pwd = ent_pwd
    dlg._sel_user = sel_user
    dlg._lbl_msg = lbl_msg
    dlg._emit_fn = _emit_nfce
    dlg._print_simple_fn = _print_simple
    dlg._close_fn = _close
    dlg.after(40, ent_pwd.focus_input)
    return dlg
