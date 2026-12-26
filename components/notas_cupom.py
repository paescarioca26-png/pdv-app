"""
PDV - Ponto de Venda
Módulo unificado de Notas e Comprovantes Térmicos (Pães Carioca):
  1. nota_orcamento    -> ORÇAMENTO
  2. venda_prazo       -> VENDA A PRAZO (com bloco Indique e Ganhe + Assinatura obrigatória)
  3. venda_avista      -> VENDA (pago à vista + Indique e Ganhe)
  4. recebimento       -> COMPROVANTE DE RECEBIMENTO (Baixa de Débito)
  5. fechamento        -> FECHAMENTO DE CAIXA

Fornece:
  - Conversores a partir dos registros do sistema (`build_nota_from_venda`, `build_nota_recebimento`, `build_nota_fechamento`)
  - Modal de pré-visualização nítida em papel térmico 80mm (`show_nota_preview_modal`)
  - Geração e impressão HTML 80mm com `window.print()` (`print_nota_html`)
"""

from __future__ import annotations

import base64
import ctypes
import datetime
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
    "cnpj": "00.000.000/0001-00",
    "whatsapp": "(21) 99999-9999",
    "instagram": "@paescarioca",
    "indique_texto": "Indique um amigo e ganhe desconto em produtos. Fale com Gabriel.",
}


def _get_store_info() -> dict:
    """Carrega dados da empresa configurados (com fallback seguro aos padrões)."""
    info = dict(STORE_INFO)
    try:
        from data.sistema_config_db import get_empresa_config
        emp = get_empresa_config()
        if isinstance(emp, dict):
            for k in ("cnpj", "whatsapp", "instagram", "indique_texto"):
                v = " ".join(str(emp.get(k) or "").split())
                if v:
                    info[k] = v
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


def render_nota_to_canvas(cv: tk.Canvas, tipo_nota: str, dados: dict, paper_w: int = 340) -> int:
    """Desenha uma das 5 notas no Canvas térmico branco e retorna a altura total."""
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


def build_nota_html(tipo_nota: str, dados: dict) -> str:
    d = dict(dados or {})
    logo_uri = _brand_banner_data_uri()
    logo_html = (
        f'<img src="{logo_uri}" alt="Pães Carioca" style="width:240px;height:auto;display:block;margin:0 auto 4px;">'
        if logo_uri
        else '<div style="font-size:22px;font-weight:900;letter-spacing:1px;text-align:center;">PÃES CARIOCA</div>'
    )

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
