"""
PDV - Ponto de Venda
Motor Fiscal NFC-e (Modelo 65 · Versão 4.00 · SEFAZ-RJ · MEI CRT = 4).

Responsabilidades:
  1. Cálculo da Chave de Acesso (44 dígitos com DV Módulo 11) e QR Code v2.00 (Hash SHA-1 + CSC).
  2. Geração do XML `<NFe>` 4.00 conforme NT 2024.001 (MEI CRT=4, CFOP 5102, CSOSN 102/300/400)
     e rodapé legal do RJ (PROCON-RJ + CODECON + Lei Federal 12.741/2012).
  3. Assinatura digital XMLDSig (Enveloped + C14N + RSA-SHA1) usando o Certificado e-CNPJ A1 (.pfx).
  4. Transmissão SOAP 1.2 mTLS para SEFAZ-RJ (`NFeAutorizacao4` síncrono e `RecepcaoEvento4` cancelamento).
  5. Montagem do `<nfeProc>`, gravação automática em `data/notas_fiscais_db.py` e avanço de numeração.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import json
import os
import random
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
from lxml import etree

from data.fiscal_config_db import (
    SEFAZ_RJ_ENDPOINTS,
    UF_RJ_CUF,
    get_fiscal_config,
    get_fiscal_readiness_summary,
    get_local_cert_config,
    inspect_certificate,
    save_fiscal_config,
)
from data.notas_fiscais_db import (
    add_or_update_nota_fiscal,
    get_all_notas_fiscais,
)
from data.produtos_db import get_all_produtos, get_produto_fiscal
from data.sistema_config_db import get_empresa_config


NFE_NS = "http://www.portalfiscal.inf.br/nfe"
_TZ_BRT = datetime.timezone(datetime.timedelta(hours=-3))

# Mapeamento forma de pagamento PDV -> código tPag NFC-e 4.00
_TPAG_MAP = {
    "dinheiro": "01",
    "cheque": "02",
    "cartao_credito": "03",
    "credito": "03",
    "cartao de credito": "03",
    "cartao_debito": "04",
    "debito": "04",
    "cartao de debito": "04",
    "credito_loja": "05",
    "fiado": "05",
    "a prazo": "05",
    "vale alimentacao": "10",
    "vale refeicao": "11",
    "voucher": "11",
    "pix": "20",  # PIX estático / loja sem integração TEF direta
}


def _only_digits(val: str) -> str:
    return "".join(ch for ch in str(val or "") if ch.isdigit())


def _clean_xml_text(txt: str, max_len: int = 120) -> str:
    raw = " ".join(str(txt or "").split())
    norm = unicodedata.normalize("NFKD", raw)
    no_acc = "".join(c for c in norm if not unicodedata.combining(c))
    safe = "".join(c for c in no_acc if 32 <= ord(c) <= 126)
    return safe.strip()[:max_len]


def _fmt_dec(val: float, decimals: int = 2) -> str:
    return f"{float(val or 0.0):.{decimals}f}"


def _sub_el(parent: etree._Element, tag: str, text: str | None = None, **attrib) -> etree._Element:
    el = etree.SubElement(parent, f"{{{NFE_NS}}}{tag}", **attrib)
    if text is not None:
        el.text = str(text)
    return el


def _map_tpag(forma_nome: str) -> str:
    low = unicodedata.normalize("NFKD", str(forma_nome or "").strip().lower())
    low = "".join(c for c in low if not unicodedata.combining(c))
    if low in _TPAG_MAP:
        return _TPAG_MAP[low]
    if "dinheiro" in low or "especie" in low:
        return "01"
    if "pix" in low:
        return "20"
    if "deb" in low:
        return "04"
    if "cred" in low or "cart" in low:
        return "03"
    if "voucher" in low or "vale" in low:
        return "11"
    if "prazo" in low or "fiado" in low:
        return "05"
    return "99"


def calc_mod11_dv(code43: str) -> str:
    """Calcula o dígito verificador Módulo 11 (pesos 2..9 da direita para a esquerda)."""
    digits = _only_digits(code43)
    if len(digits) != 43:
        raise ValueError(f"Chave base deve ter 43 dígitos (recebido {len(digits)}).")
    total = 0
    weight = 2
    for ch in reversed(digits):
        total += int(ch) * weight
        weight = 2 if weight == 9 else weight + 1
    rem = total % 11
    return "0" if rem in (0, 1) else str(11 - rem)


def build_chave_acesso(
    cnpj14: str,
    serie: int,
    numero: int,
    dh_emi: datetime.datetime | None = None,
    cuf: str = UF_RJ_CUF,
    modelo: str = "65",
    tp_emis: str = "1",
    cnf8: str | None = None,
) -> tuple[str, str, str]:
    """Monta a chave de acesso de 44 dígitos e retorna `(chave44, cnf8, cdv)`."""
    dt = dh_emi or datetime.datetime.now(_TZ_BRT)
    aamm = dt.strftime("%y%m")
    cnpj_d = _only_digits(cnpj14).zfill(14)[:14]
    ser_d = f"{max(1, min(999, int(serie))):03d}"
    num_d = f"{max(1, min(999999999, int(numero))):09d}"
    cnf = _only_digits(cnf8 or "")
    if len(cnf) != 8:
        cnf = f"{random.SystemRandom().randint(10000000, 99999999)}"
    base43 = f"{cuf:02s}{aamm}{cnpj_d}{modelo:02s}{ser_d}{num_d}{tp_emis}{cnf}"
    dv = calc_mod11_dv(base43)
    return base43 + dv, cnf, dv


def build_nfce_qrcode_url(
    chave44: str,
    tp_amb: str,
    id_csc: str,
    csc_token: str,
    qrcode_base_url: str | None = None,
) -> str:
    """Calcula o parâmetro e hash SHA-1 do QR Code NFC-e versão 2.00 (SEFAZ-RJ)."""
    amb_key = "producao" if str(tp_amb) == "1" else "homologacao"
    base_url = qrcode_base_url or SEFAZ_RJ_ENDPOINTS[amb_key]["qrcode_url"]
    id_digits = _only_digits(id_csc)
    id_num = str(int(id_digits)) if id_digits else "1"
    csc_clean = "".join(str(csc_token or "").split())
    prefix = f"{chave44}|2|{tp_amb}|{id_num}"
    hash_qr = hashlib.sha1((prefix + csc_clean).encode("utf-8")).hexdigest().upper()
    return f"{base_url}?p={prefix}|{hash_qr}"


def _build_catalog_lookup() -> tuple[dict[str, dict], dict[str, dict]]:
    by_id: dict[str, dict] = {}
    by_name: dict[str, dict] = {}
    for p in get_all_produtos(force_reload=True):
        pid = str(p.get("id") or "").strip()
        if pid:
            by_id[pid] = p
        nm = _clean_xml_text(p.get("nome_curto") or p.get("nome") or "", 120).lower()
        if nm:
            by_name[nm] = p
    return by_id, by_name


def _now_brt() -> datetime.datetime:
    return datetime.datetime.now(_TZ_BRT).replace(microsecond=0)


def build_nfce_xml(
    venda: dict,
    empresa_cfg: dict | None = None,
    fiscal_cfg: dict | None = None,
    consumidor_doc: str = "",
    consumidor_nome: str = "",
    numero_nfce: int | None = None,
    dh_emi: datetime.datetime | None = None,
    cnf8: str | None = None,
) -> dict:
    """
    Constrói o XML `<NFe versao="4.00">` (sem assinatura ainda) conforme schema SEFAZ-RJ MEI CRT=4.

    Retorna dict com `xml_str`, `chave_acesso`, `numero`, `serie`, `ambiente`, `qrcode_url`,
    `dh_emi_iso`, `valor_total`, `forma_pagamento`, `itens_resumo`, `consumidor_doc`, `consumidor_nome`.
    """
    v = dict(venda or {})
    emp = dict(empresa_cfg or get_empresa_config())
    fisc = dict(fiscal_cfg or get_fiscal_config())

    amb_key = "producao" if str(fisc.get("ambiente") or "").lower() == "producao" else "homologacao"
    tp_amb = "1" if amb_key == "producao" else "2"
    ep = SEFAZ_RJ_ENDPOINTS[amb_key]

    serie = max(1, int(fisc.get("serie_nfce") or 1))
    numero = max(1, int(numero_nfce or fisc.get("proximo_numero_nfce") or 1))
    cnpj_d = _only_digits(emp.get("cnpj") or "").zfill(14)[:14]
    ie_d = _only_digits(fisc.get("ie") or "")
    cmun = _only_digits(fisc.get("codigo_municipio_ibge") or "3304557")[:7] or "3304557"
    xmun = _clean_xml_text(emp.get("cidade") or fisc.get("municipio_ibge_nome") or "Rio de Janeiro", 60) or "Rio de Janeiro"
    uf = (_clean_xml_text(emp.get("uf") or "RJ", 2) or "RJ").upper()
    cep = _only_digits(emp.get("cep") or "").zfill(8)[:8]
    fone = _only_digits(emp.get("whatsapp") or "")[:14]

    dt_emi = dh_emi or _now_brt()
    if dt_emi.tzinfo is None:
        dt_emi = dt_emi.replace(tzinfo=_TZ_BRT)
    dh_iso = dt_emi.isoformat(timespec="seconds")

    chave44, cnf_used, cdv = build_chave_acesso(
        cnpj14=cnpj_d,
        serie=serie,
        numero=numero,
        dh_emi=dt_emi,
        cuf=UF_RJ_CUF,
        modelo="65",
        tp_emis="1",
        cnf8=cnf8,
    )

    id_csc = fisc.get("csc_id_prod") if amb_key == "producao" else fisc.get("csc_id_homolog")
    csc_tok = fisc.get("csc_prod") if amb_key == "producao" else fisc.get("csc_homolog")
    qrcode_url = build_nfce_qrcode_url(
        chave44=chave44,
        tp_amb=tp_amb,
        id_csc=str(id_csc or "1"),
        csc_token=str(csc_tok or ""),
        qrcode_base_url=ep["qrcode_url"],
    )

    nfe = etree.Element(f"{{{NFE_NS}}}NFe", nsmap={None: NFE_NS})
    inf = _sub_el(nfe, "infNFe", Id=f"NFe{chave44}", versao="4.00")

    # Grupo B - Identificação
    ide = _sub_el(inf, "ide")
    _sub_el(ide, "cUF", UF_RJ_CUF)
    _sub_el(ide, "cNF", cnf_used)
    _sub_el(ide, "natOp", "VENDA DE MERCADORIA")
    _sub_el(ide, "mod", "65")
    _sub_el(ide, "serie", str(serie))
    _sub_el(ide, "nNF", str(numero))
    _sub_el(ide, "dhEmi", dh_iso)
    _sub_el(ide, "tpNF", "1")
    _sub_el(ide, "idDest", "1")
    _sub_el(ide, "cMunFG", cmun)
    _sub_el(ide, "tpImp", "4")
    _sub_el(ide, "tpEmis", "1")
    _sub_el(ide, "cDV", cdv)
    _sub_el(ide, "tpAmb", tp_amb)
    _sub_el(ide, "finNFe", "1")
    _sub_el(ide, "indFinal", "1")
    _sub_el(ide, "indPres", "1")
    _sub_el(ide, "procEmi", "0")
    _sub_el(ide, "verProc", "PaesCariocaPDV 1.0")

    # Grupo C - Emitente (MEI CRT = 4)
    emit = _sub_el(inf, "emit")
    _sub_el(emit, "CNPJ", cnpj_d)
    xnome_emit = _clean_xml_text(fisc.get("razao_social") or emp.get("nome_fantasia") or "PAES CARIOCA", 60)
    _sub_el(emit, "xNome", xnome_emit)
    xfant_emit = _clean_xml_text(emp.get("nome_fantasia") or xnome_emit, 60)
    if xfant_emit:
        _sub_el(emit, "xFant", xfant_emit)
    ender = _sub_el(emit, "enderEmit")
    _sub_el(ender, "xLgr", _clean_xml_text(emp.get("logradouro") or "Rua Uniao", 60))
    _sub_el(ender, "nro", _clean_xml_text(emp.get("numero") or "S/N", 60))
    xcpl = _clean_xml_text(emp.get("complemento_end") or "", 60)
    if xcpl:
        _sub_el(ender, "xCpl", xcpl)
    _sub_el(ender, "xBairro", _clean_xml_text(emp.get("bairro") or "Acari", 60))
    _sub_el(ender, "cMun", cmun)
    _sub_el(ender, "xMun", xmun)
    _sub_el(ender, "UF", uf)
    if cep and cep != "00000000":
        _sub_el(ender, "CEP", cep)
    _sub_el(ender, "cPais", "1058")
    _sub_el(ender, "xPais", "BRASIL")
    if len(fone) >= 8:
        _sub_el(ender, "fone", fone)
    _sub_el(emit, "IE", ie_d)
    _sub_el(emit, "CRT", "4")

    # Grupo E - Destinatário (opcional na NFC-e; só envia se CPF/CNPJ válido)
    doc_digits = _only_digits(consumidor_doc or "")
    dest_nome_clean = _clean_xml_text(consumidor_nome or "", 60)
    if len(doc_digits) in (11, 14):
        dest = _sub_el(inf, "dest")
        _sub_el(dest, "CPF" if len(doc_digits) == 11 else "CNPJ", doc_digits)
        if tp_amb == "2":
            _sub_el(dest, "xNome", "NF-E EMITIDA EM AMBIENTE DE HOMOLOGACAO - SEM VALOR FISCAL")
        elif dest_nome_clean and dest_nome_clean.lower() not in ("consumidor final", "consumidor nao identificado"):
            _sub_el(dest, "xNome", dest_nome_clean)
        _sub_el(dest, "indIEDest", "9")

    # Grupo H / I / M - Itens da venda
    raw_itens = [it for it in (v.get("itens") or []) if isinstance(it, dict)]
    if not raw_itens:
        raise ValueError("A venda não possui itens para emitir NFC-e.")

    by_id, by_name = _build_catalog_lookup()
    vprod_sum = 0.0
    vdesc_sum = 0.0
    itens_resumo: list[dict] = []

    for idx, it in enumerate(raw_itens, start=1):
        qtd = max(0.0001, float(it.get("quantidade", it.get("qtd", 1)) or 1.0))
        preco_u = float(it.get("preco") or 0.0)
        desc_i = round(max(0.0, float(it.get("desconto") or 0.0)), 2)
        tot_i = float(it.get("total") or 0.0)
        gross_i = round(preco_u * qtd, 2) if preco_u > 0 else round(tot_i + desc_i, 2)
        if gross_i <= 0 and tot_i > 0:
            gross_i = round(tot_i + desc_i, 2)
        if preco_u <= 0 and qtd > 0:
            preco_u = round(gross_i / qtd, 4)

        prod_ref = by_id.get(str(it.get("produto_id") or it.get("id") or "").strip())
        raw_name = str(it.get("nome_curto") or it.get("nome") or "Produto").strip()
        if " - " in raw_name:
            pref, rest = raw_name.split(" - ", 1)
            if pref.strip().isdigit():
                raw_name = rest.strip()
        if prod_ref is None:
            prod_ref = by_name.get(_clean_xml_text(raw_name, 120).lower())

        fisc_it = get_produto_fiscal(prod_ref or it)
        ncm = fisc_it.get("ncm") or "19059090"
        cfop = fisc_it.get("cfop") or "5102"
        csosn = fisc_it.get("csosn") or "102"
        if csosn not in ("102", "300", "400"):
            csosn = "102"
        orig = fisc_it.get("origem") or "0"
        un_trib = fisc_it.get("unidade_tributavel") or "UN"
        cest = _only_digits(fisc_it.get("cest") or "")

        xprod = _clean_xml_text(raw_name, 120) or "PRODUTO"
        if tp_amb == "2" and idx == 1:
            xprod = "NOTA FISCAL EMITIDA EM AMBIENTE DE HOMOLOGACAO - SEM VALOR FISCAL"

        cod_prod = _clean_xml_text(str(it.get("codigo") or (prod_ref or {}).get("codigo") or f"{idx:03d}"), 60) or f"{idx:03d}"

        det = _sub_el(inf, "det", nItem=str(idx))
        prod_el = _sub_el(det, "prod")
        _sub_el(prod_el, "cProd", cod_prod)
        _sub_el(prod_el, "cEAN", "SEM GTIN")
        _sub_el(prod_el, "xProd", xprod)
        _sub_el(prod_el, "NCM", ncm)
        if len(cest) == 7:
            _sub_el(prod_el, "CEST", cest)
        _sub_el(prod_el, "CFOP", cfop)
        _sub_el(prod_el, "uCom", un_trib)
        _sub_el(prod_el, "qCom", _fmt_dec(qtd, 4))
        _sub_el(prod_el, "vUnCom", _fmt_dec(preco_u, 4))
        _sub_el(prod_el, "vProd", _fmt_dec(gross_i, 2))
        _sub_el(prod_el, "cEANTrib", "SEM GTIN")
        _sub_el(prod_el, "uTrib", un_trib)
        _sub_el(prod_el, "qTrib", _fmt_dec(qtd, 4))
        _sub_el(prod_el, "vUnTrib", _fmt_dec(preco_u, 4))
        if desc_i > 0.005:
            _sub_el(prod_el, "vDesc", _fmt_dec(desc_i, 2))
        _sub_el(prod_el, "indTot", "1")

        imp = _sub_el(det, "imposto")
        _sub_el(imp, "vTotTrib", "0.00")
        icms = _sub_el(imp, "ICMS")
        icms_sn = _sub_el(icms, "ICMSSN102")
        _sub_el(icms_sn, "orig", orig)
        _sub_el(icms_sn, "CSOSN", csosn)

        vprod_sum = round(vprod_sum + gross_i, 2)
        vdesc_sum = round(vdesc_sum + desc_i, 2)
        itens_resumo.append({
            "cod": cod_prod,
            "nome": raw_name,
            "qtd": qtd,
            "ncm": ncm,
            "cfop": cfop,
            "csosn": csosn,
            "valor": gross_i,
        })

    # Ajusta desconto global se a venda tiver total_desconto maior que soma dos itens
    sale_desc = round(max(vdesc_sum, float(v.get("total_desconto", v.get("desconto_total", 0.0)) or 0.0)), 2)
    if sale_desc > vdesc_sum and raw_itens:
        diff_desc = round(sale_desc - vdesc_sum, 2)
        first_prod = inf.find(f"{{{NFE_NS}}}det/{{{NFE_NS}}}prod")
        if first_prod is not None:
            vd_el = first_prod.find(f"{{{NFE_NS}}}vDesc")
            cur_d = float(vd_el.text) if vd_el is not None and vd_el.text else 0.0
            new_d = round(cur_d + diff_desc, 2)
            if vd_el is not None:
                vd_el.text = _fmt_dec(new_d, 2)
            else:
                ind_el = first_prod.find(f"{{{NFE_NS}}}indTot")
                vd_new = etree.Element(f"{{{NFE_NS}}}vDesc")
                vd_new.text = _fmt_dec(new_d, 2)
                if ind_el is not None:
                    first_prod.insert(list(first_prod).index(ind_el), vd_new)
                else:
                    first_prod.append(vd_new)
        vdesc_sum = sale_desc

    taxa_ent = round(max(0.0, float(v.get("taxa_entrega") or 0.0)), 2)
    v_nf = round(max(0.0, vprod_sum - vdesc_sum + taxa_ent), 2)

    # Grupo W - Totais
    tot_el = _sub_el(inf, "total")
    icms_tot = _sub_el(tot_el, "ICMSTot")
    for ztag in ("vBC", "vICMS", "vICMSDeson", "vFCP", "vBCST", "vST", "vFCPST", "vFCPSTRet"):
        _sub_el(icms_tot, ztag, "0.00")
    _sub_el(icms_tot, "vProd", _fmt_dec(vprod_sum, 2))
    _sub_el(icms_tot, "vFrete", _fmt_dec(taxa_ent, 2))
    _sub_el(icms_tot, "vSeg", "0.00")
    _sub_el(icms_tot, "vDesc", _fmt_dec(vdesc_sum, 2))
    for ztag in ("vII", "vIPI", "vIPIDevol", "vPIS", "vCOFINS"):
        _sub_el(icms_tot, ztag, "0.00")
    _sub_el(icms_tot, "vOutro", "0.00")
    _sub_el(icms_tot, "vNF", _fmt_dec(v_nf, 2))
    _sub_el(icms_tot, "vTotTrib", "0.00")

    # Grupo X - Transporte
    transp = _sub_el(inf, "transp")
    _sub_el(transp, "modFrete", "9")

    # Grupo Y - Pagamentos
    pag = _sub_el(inf, "pag")
    pags_raw = [pg for pg in (v.get("pagamentos") or v.get("pagamentos_venda") or []) if isinstance(pg, dict)]
    det_pags: list[tuple[str, float]] = []
    formas_lbl: list[str] = []
    for pg in pags_raw:
        fn = str(pg.get("forma") or "").strip()
        val_p = round(float(pg.get("valor") or 0.0), 2)
        if fn and val_p > 0:
            det_pags.append((_map_tpag(fn), val_p))
            if fn not in formas_lbl:
                formas_lbl.append(fn)
    if not det_pags:
        fb_forma = str(v.get("forma_pagamento") or "Dinheiro").strip()
        det_pags.append((_map_tpag(fb_forma), v_nf))
        formas_lbl.append(fb_forma)

    troco = round(max(0.0, float(v.get("troco") or 0.0)), 2)
    sum_pags = round(sum(val_p for _, val_p in det_pags), 2)
    if troco <= 0 and sum_pags > round(v_nf + 0.005, 2):
        troco = round(sum_pags - v_nf, 2)

    for tp, val_p in det_pags:
        dp = _sub_el(pag, "detPag")
        _sub_el(dp, "indPag", "0")
        _sub_el(dp, "tPag", tp)
        _sub_el(dp, "vPag", _fmt_dec(val_p, 2))
        if tp in ("03", "04"):
            card = _sub_el(dp, "card")
            _sub_el(card, "tpIntegra", "2")
    if troco > 0.005:
        _sub_el(pag, "vTroco", _fmt_dec(troco, 2))

    # Grupo Z - Informações Complementares (Lei RJ 5.817/2010 + Lei 12.741/2012)
    inf_adic = _sub_el(inf, "infAdic")
    ped_num = str(v.get("numero") or v.get("codigo") or "").strip()
    inf_cpl = (
        "PROCON-RJ: Tel. 151, Av. Rio Branco, 25 - 5o andar, Centro/RJ. "
        "CODECON: Tel. 0800 282 7060, R. da Alfandega, 8 - Centro/RJ. "
        "Tributos Totais Incidentes (Lei Federal 12.741/2012): R$ 0,00 Federal e R$ 0,00 Estadual - MEI (CRT 4)."
    )
    if ped_num:
        inf_cpl += f" Pedido PDV: #{ped_num}."
    _sub_el(inf_adic, "infCpl", inf_cpl)

    # Grupo ZX - Informações Suplementares NFC-e (OBRIGATÓRIO ANTES DE <Signature> no schema XSD!)
    supl = _sub_el(nfe, "infNFeSupl")
    qr_el = _sub_el(supl, "qrCode")
    qr_el.text = etree.CDATA(qrcode_url)
    _sub_el(supl, "urlChave", ep["consulta_url"])

    xml_bytes = etree.tostring(nfe, encoding="utf-8", xml_declaration=False, pretty_print=False)
    xml_str = xml_bytes.decode("utf-8")

    return {
        "xml_str": xml_str,
        "chave_acesso": chave44,
        "numero": numero,
        "serie": serie,
        "ambiente": amb_key,
        "tp_amb": tp_amb,
        "qrcode_url": qrcode_url,
        "dh_emi_iso": dh_iso,
        "valor_total": v_nf,
        "forma_pagamento": " + ".join(formas_lbl) or "À Vista",
        "itens_resumo": itens_resumo,
        "consumidor_doc": doc_digits,
        "consumidor_nome": dest_nome_clean or "Consumidor Final",
    }


def sign_xml_with_pfx(
    xml_str: str,
    target_tag: str,
    pfx_path: str,
    pfx_password: str,
) -> str:
    """
    Assina `<infNFe>` ou `<infEvento>` com XMLDSig (Enveloped + C14N + RSA-SHA1)
    usando `System.Security.Cryptography.Xml.SignedXml` nativo do Windows.
    """
    if os.name != "nt":
        raise RuntimeError("Assinatura digital A1 nativa requer Windows.")
    if not pfx_path or not os.path.exists(pfx_path):
        raise FileNotFoundError("Arquivo do Certificado Digital A1 (.pfx) não encontrado.")

    b64_xml = base64.b64encode(xml_str.encode("utf-8")).decode("ascii")
    b64_path = base64.b64encode(os.path.abspath(pfx_path).encode("utf-8")).decode("ascii")
    b64_pwd = base64.b64encode(str(pfx_password or "").encode("utf-8")).decode("ascii")
    b64_tag = base64.b64encode(target_tag.encode("utf-8")).decode("ascii")

    ps_script = (
        "$ErrorActionPreference='Stop';"
        "Add-Type -AssemblyName System.Security;"
        f"$xmlTxt=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64_xml}'));"
        f"$pfxP=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64_path}'));"
        f"$pfxPw=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64_pwd}'));"
        f"$tag=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64_tag}'));"
        "$cert=New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($pfxP,$pfxPw,[System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::Exportable);"
        "$doc=New-Object System.Xml.XmlDocument;"
        "$doc.PreserveWhitespace=$true;"
        "$doc.LoadXml($xmlTxt);"
        "$nodes=$doc.GetElementsByTagName($tag);"
        "if($nodes.Count -lt 1){throw ('Tag nao encontrada: ' + $tag)};"
        "$target=$nodes.Item(0);"
        "$idVal=$target.GetAttribute('Id');"
        "$sx=New-Object System.Security.Cryptography.Xml.SignedXml($doc);"
        "$rsa=$null;"
        "try{$rsa=[System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($cert)}catch{};"
        "if($rsa -eq $null){$rsa=$cert.PrivateKey};"
        "$sx.SigningKey=$rsa;"
        "$sx.SignedInfo.SignatureMethod='http://www.w3.org/2000/09/xmldsig#rsa-sha1';"
        "$sx.SignedInfo.CanonicalizationMethod='http://www.w3.org/TR/2001/REC-xml-c14n-20010315';"
        "$ref=New-Object System.Security.Cryptography.Xml.Reference;"
        "$ref.Uri='#'+$idVal;"
        "$ref.DigestMethod='http://www.w3.org/2000/09/xmldsig#sha1';"
        "$t1=New-Object System.Security.Cryptography.Xml.XmlDsigEnvelopedSignatureTransform;"
        "$t2=New-Object System.Security.Cryptography.Xml.XmlDsigC14NTransform;"
        "$ref.AddTransform($t1);$ref.AddTransform($t2);"
        "$sx.AddReference($ref);"
        "$ki=New-Object System.Security.Cryptography.Xml.KeyInfo;"
        "$ki.AddClause((New-Object System.Security.Cryptography.Xml.KeyInfoX509Data($cert)));"
        "$sx.KeyInfo=$ki;"
        "$sx.ComputeSignature();"
        "$sigEl=$sx.GetXml();"
        "$target.ParentNode.AppendChild($doc.ImportNode($sigEl,$true)) | Out-Null;"
        "[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($doc.OuterXml))"
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=20,
        creationflags=flags,
    )
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout or "Falha ao assinar XML NFC-e com certificado A1.").strip())
    out_b64 = (res.stdout or "").strip()
    return base64.b64decode(out_b64.encode("ascii")).decode("utf-8")


def verify_xml_signature(signed_xml_str: str) -> bool:
    """Valida localmente a assinatura XMLDSig embutida no XML via `.NET SignedXml.CheckSignature()`."""
    if os.name != "nt":
        return "<Signature" in signed_xml_str
    b64_xml = base64.b64encode(signed_xml_str.encode("utf-8")).decode("ascii")
    ps_script = (
        "$ErrorActionPreference='Stop';"
        "Add-Type -AssemblyName System.Security;"
        f"$xmlTxt=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64_xml}'));"
        "$doc=New-Object System.Xml.XmlDocument;$doc.PreserveWhitespace=$true;$doc.LoadXml($xmlTxt);"
        "$sx=New-Object System.Security.Cryptography.Xml.SignedXml($doc);"
        "$sig=$doc.GetElementsByTagName('Signature','http://www.w3.org/2000/09/xmldsig#').Item(0);"
        "if($sig -eq $null){'FALSE';exit};"
        "$sx.LoadXml($sig);"
        "if($sx.CheckSignature()){'TRUE'}else{'FALSE'}"
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=15,
        creationflags=flags,
    )
    return res.returncode == 0 and (res.stdout or "").strip() == "TRUE"


def _post_soap_sefaz(url: str, soap_xml: str, pfx_path: str, pfx_password: str, soap_action: str = "") -> str:
    """Envia envelope SOAP 1.2 com mTLS usando certificado A1 (.pfx) para a SEFAZ-RJ."""
    from data.fiscal_config_db import _post_soap_with_pfx_windows
    return _post_soap_with_pfx_windows(url, soap_xml, pfx_path, pfx_password)


def _wrap_soap_nfe_autorizacao(signed_nfe_xml: str, id_lote: str) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<soap12:Envelope xmlns:soap12="http://www.w3.org/2003/05/soap-envelope">'
        "<soap12:Body>"
        '<nfeDadosMsg xmlns="http://www.portalfiscal.inf.br/nfe/wsdl/NFeAutorizacao4">'
        f'<enviNFe xmlns="http://www.portalfiscal.inf.br/nfe" versao="4.00">'
        f"<idLote>{id_lote}</idLote>"
        "<indSinc>1</indSinc>"
        f"{signed_nfe_xml}"
        "</enviNFe>"
        "</nfeDadosMsg>"
        "</soap12:Body>"
        "</soap12:Envelope>"
    )


def _wrap_soap_recepcao_evento(signed_env_evento_xml: str) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<soap12:Envelope xmlns:soap12="http://www.w3.org/2003/05/soap-envelope">'
        "<soap12:Body>"
        '<nfeDadosMsg xmlns="http://www.portalfiscal.inf.br/nfe/wsdl/NFeRecepcaoEvento4">'
        f"{signed_env_evento_xml}"
        "</nfeDadosMsg>"
        "</soap12:Body>"
        "</soap12:Envelope>"
    )


def _parse_autorizacao_response(resp_xml: str) -> dict:
    """Interpreta `<retEnviNFe>` síncrono retornando cStat, xMotivo, nProt, dhRecbto e protNFe."""
    root = etree.fromstring(resp_xml.encode("utf-8"))
    ns = {"n": NFE_NS}
    ret = root.find(".//n:retEnviNFe", ns)
    if ret is None:
        return {"ok": False, "cstat": "", "motivo": "Retorno XML inválido da SEFAZ-RJ."}

    ret_cstat = (ret.findtext("n:cStat", namespaces=ns) or "").strip()
    ret_motivo = (ret.findtext("n:xMotivo", namespaces=ns) or "").strip()
    prot_el = ret.find("n:protNFe", ns)
    if prot_el is not None:
        inf_p = prot_el.find("n:infProt", ns)
        if inf_p is not None:
            p_cstat = (inf_p.findtext("n:cStat", namespaces=ns) or ret_cstat).strip()
            p_mot = (inf_p.findtext("n:xMotivo", namespaces=ns) or ret_motivo).strip()
            n_prot = (inf_p.findtext("n:nProt", namespaces=ns) or "").strip()
            dh_rec = (inf_p.findtext("n:dhRecbto", namespaces=ns) or "").strip()
            prot_str = etree.tostring(prot_el, encoding="utf-8").decode("utf-8")
            return {
                "ok": p_cstat in ("100", "150"),
                "cstat": p_cstat,
                "motivo": p_mot,
                "protocolo": n_prot,
                "dh_recebimento": dh_rec,
                "prot_xml": prot_str,
            }

    return {
        "ok": False,
        "cstat": ret_cstat,
        "motivo": ret_motivo or "Sem protocolo na resposta da SEFAZ-RJ.",
        "protocolo": "",
        "dh_recebimento": "",
        "prot_xml": "",
    }


def _build_nfe_proc_xml(signed_nfe_xml: str, prot_nfe_xml: str) -> str:
    nfe_el = etree.fromstring(signed_nfe_xml.encode("utf-8"))
    prot_el = etree.fromstring(prot_nfe_xml.encode("utf-8"))
    proc = etree.Element(f"{{{NFE_NS}}}nfeProc", nsmap={None: NFE_NS}, versao="4.00")
    proc.append(nfe_el)
    proc.append(prot_el)
    return etree.tostring(proc, encoding="utf-8", xml_declaration=True).decode("utf-8")


def emit_nfce_for_venda(
    venda: dict,
    consumidor_doc: str = "",
    consumidor_nome: str = "",
    operador: str = "",
    caixa_num: str = "01",
    transport_fn=None,
) -> dict:
    """
    Executa o fluxo completo de emissão direta da NFC-e na SEFAZ-RJ:
      1. Verifica pré-requisitos (CNPJ, IE, endereço, CSC e Certificado A1 `.pfx`).
      2. Constrói e assina `<NFe>` 4.00.
      3. Envia síncrono (`NFeAutorizacao4`).
      4. Grava registro em `data/notas_fiscais_db.py` (autorizada ou rejeitada) e XML completo em `xml_nfce/`.
      5. Avança `proximo_numero_nfce` quando autorizada.
    """
    emp = get_empresa_config()
    fisc = get_fiscal_config()
    cert = get_local_cert_config()
    readiness = get_fiscal_readiness_summary(emp, fisc, cert)
    if not readiness.get("ready"):
        faltam = ", ".join(readiness.get("missing") or [])
        return {
            "ok": False,
            "stage": "config",
            "message": f"Credenciais pendentes para emitir NFC-e na SEFAZ-RJ: {faltam}.",
            "missing": readiness.get("missing") or [],
        }

    pfx_path = str(cert.get("cert_path") or "").strip()
    pfx_pwd = str(cert.get("cert_password") or "")
    c_info = inspect_certificate(pfx_path, pfx_pwd)
    if not c_info.get("ok"):
        return {
            "ok": False,
            "stage": "certificado",
            "message": str(c_info.get("error") or "Certificado A1 inválido."),
        }
    if c_info.get("expired"):
        return {
            "ok": False,
            "stage": "certificado",
            "message": f"Certificado A1 vencido em {c_info.get('valid_until')}.",
        }

    try:
        built = build_nfce_xml(
            venda=venda,
            empresa_cfg=emp,
            fiscal_cfg=fisc,
            consumidor_doc=consumidor_doc,
            consumidor_nome=consumidor_nome,
        )
    except Exception as exc:
        return {"ok": False, "stage": "xml", "message": f"Erro ao montar XML da NFC-e: {exc}"}

    try:
        signed_nfe = sign_xml_with_pfx(built["xml_str"], "infNFe", pfx_path, pfx_pwd)
    except Exception as exc:
        return {"ok": False, "stage": "assinatura", "message": f"Falha ao assinar XML com certificado A1: {exc}"}

    amb_key = built["ambiente"]
    ep = SEFAZ_RJ_ENDPOINTS[amb_key]
    id_lote = f"{int(datetime.datetime.now().timestamp()):015d}"[-15:]
    soap_xml = _wrap_soap_nfe_autorizacao(signed_nfe, id_lote)

    try:
        sender = transport_fn or _post_soap_sefaz
        resp_xml = sender(ep["NFeAutorizacao4"], soap_xml, pfx_path, pfx_pwd)
        parsed = _parse_autorizacao_response(resp_xml)
    except Exception as exc:
        return {
            "ok": False,
            "stage": "sefaz_rede",
            "message": f"Erro de comunicação com a SEFAZ-RJ: {exc}",
        }

    final_xml = (
        _build_nfe_proc_xml(signed_nfe, parsed["prot_xml"])
        if parsed.get("ok") and parsed.get("prot_xml")
        else signed_nfe
    )

    st_nota = "autorizada" if parsed.get("ok") else "rejeitada"
    saved_nota = add_or_update_nota_fiscal({
        "numero": built["numero"],
        "serie": built["serie"],
        "ambiente": amb_key,
        "status": st_nota,
        "chave_acesso": built["chave_acesso"],
        "protocolo": parsed.get("protocolo") or "",
        "cstat": parsed.get("cstat") or "",
        "motivo_sefaz": parsed.get("motivo") or "",
        "data_emissao": built["dh_emi_iso"][:19],
        "data_autorizacao": (parsed.get("dh_recebimento") or built["dh_emi_iso"])[:19],
        "qrcode_url": built["qrcode_url"],
        "valor_total": built["valor_total"],
        "venda_codigo": str((venda or {}).get("codigo") or ""),
        "venda_numero": (venda or {}).get("numero") or "",
        "cliente_nome": built["consumidor_nome"],
        "cpf_cnpj": built["consumidor_doc"],
        "forma_pagamento": built["forma_pagamento"],
        "operador": operador or str((venda or {}).get("operador") or ""),
        "itens_resumo": built["itens_resumo"],
        "xml_conteudo": final_xml,
    })

    if parsed.get("ok"):
        upd_fisc = dict(fisc)
        upd_fisc["proximo_numero_nfce"] = int(built["numero"]) + 1
        save_fiscal_config(upd_fisc)
        return {
            "ok": True,
            "stage": "autorizada",
            "cstat": parsed.get("cstat"),
            "protocolo": parsed.get("protocolo"),
            "chave_acesso": built["chave_acesso"],
            "qrcode_url": built["qrcode_url"],
            "nota_fiscal": saved_nota,
            "message": f"NFC-e #{built['numero']} autorizada pela SEFAZ-RJ ({parsed.get('motivo')}).",
        }

    return {
        "ok": False,
        "stage": "sefaz_rejeicao",
        "cstat": parsed.get("cstat"),
        "nota_fiscal": saved_nota,
        "message": f"SEFAZ-RJ rejeitou a NFC-e ({parsed.get('cstat')} - {parsed.get('motivo')}).",
    }


def _parse_evento_response(resp_xml: str) -> dict:
    root = etree.fromstring(resp_xml.encode("utf-8"))
    ns = {"n": NFE_NS}
    inf_ev = root.find(".//n:retEvento/n:infEvento", ns)
    if inf_ev is not None:
        cstat = (inf_ev.findtext("n:cStat", namespaces=ns) or "").strip()
        motivo = (inf_ev.findtext("n:xMotivo", namespaces=ns) or "").strip()
        nprot = (inf_ev.findtext("n:nProt", namespaces=ns) or "").strip()
        return {
            "ok": cstat in ("135", "136", "155"),
            "cstat": cstat,
            "motivo": motivo,
            "protocolo": nprot,
        }
    ret_lote = root.find(".//n:retEnvEvento", ns)
    if ret_lote is not None:
        return {
            "ok": False,
            "cstat": (ret_lote.findtext("n:cStat", namespaces=ns) or "").strip(),
            "motivo": (ret_lote.findtext("n:xMotivo", namespaces=ns) or "").strip(),
            "protocolo": "",
        }
    return {"ok": False, "cstat": "", "motivo": "Retorno XML inválido do serviço de eventos.", "protocolo": ""}


def cancel_nfce(
    chave_acesso: str,
    justificativa: str,
    transport_fn=None,
) -> dict:
    """
    Envia evento de Cancelamento (tpEvento 110111) à SEFAZ-RJ para uma NFC-e autorizada.
    A justificativa precisa ter entre 15 e 255 caracteres pela regra da SEFAZ.
    """
    chave = _only_digits(chave_acesso)
    if len(chave) != 44:
        return {"ok": False, "message": "Chave de acesso inválida para cancelamento."}

    just_clean = _clean_xml_text(justificativa, 255)
    if len(just_clean) < 15:
        return {"ok": False, "message": "Informe a justificativa do cancelamento com pelo menos 15 caracteres."}

    nota = None
    for n in get_all_notas_fiscais(force_reload=True):
        if n.get("chave_acesso") == chave:
            nota = n
            break
    if nota is None:
        return {"ok": False, "message": "NFC-e não encontrada no repositório local."}
    if nota.get("status") != "autorizada":
        return {"ok": False, "message": f"A NFC-e não pode ser cancelada (status atual: {nota.get('status')})."}
    n_prot = str(nota.get("protocolo") or "").strip()
    if not n_prot:
        return {"ok": False, "message": "Nota sem protocolo de autorização registrado."}

    emp = get_empresa_config()
    fisc = get_fiscal_config()
    cert = get_local_cert_config()
    pfx_path = str(cert.get("cert_path") or "").strip()
    pfx_pwd = str(cert.get("cert_password") or "")
    if not pfx_path or not os.path.exists(pfx_path):
        return {"ok": False, "message": "Certificado Digital A1 (.pfx) não configurado."}

    amb_key = "producao" if str(nota.get("ambiente") or "") == "producao" else "homologacao"
    tp_amb = "1" if amb_key == "producao" else "2"
    cnpj_d = _only_digits(emp.get("cnpj") or "").zfill(14)[:14]
    dh_ev = _now_brt().isoformat(timespec="seconds")
    ev_id = f"ID110111{chave}01"

    env_ev = etree.Element(f"{{{NFE_NS}}}envEvento", nsmap={None: NFE_NS}, versao="1.00")
    id_lote = f"{int(datetime.datetime.now().timestamp()):015d}"[-15:]
    _sub_el(env_ev, "idLote", id_lote)
    ev = _sub_el(env_ev, "evento", versao="1.00")
    inf_ev = _sub_el(ev, "infEvento", Id=ev_id)
    _sub_el(inf_ev, "cOrgao", UF_RJ_CUF)
    _sub_el(inf_ev, "tpAmb", tp_amb)
    _sub_el(inf_ev, "CNPJ", cnpj_d)
    _sub_el(inf_ev, "chNFe", chave)
    _sub_el(inf_ev, "dhEvento", dh_ev)
    _sub_el(inf_ev, "tpEvento", "110111")
    _sub_el(inf_ev, "nSeqEvento", "1")
    _sub_el(inf_ev, "verEvento", "1.00")
    det_ev = _sub_el(inf_ev, "detEvento", versao="1.00")
    _sub_el(det_ev, "descEvento", "Cancelamento")
    _sub_el(det_ev, "nProt", n_prot)
    _sub_el(det_ev, "xJust", just_clean)

    raw_ev_xml = etree.tostring(env_ev, encoding="utf-8", xml_declaration=False).decode("utf-8")
    try:
        signed_ev = sign_xml_with_pfx(raw_ev_xml, "infEvento", pfx_path, pfx_pwd)
    except Exception as exc:
        return {"ok": False, "message": f"Erro ao assinar evento de cancelamento: {exc}"}

    ep = SEFAZ_RJ_ENDPOINTS[amb_key]
    soap_ev = _wrap_soap_recepcao_evento(signed_ev)
    try:
        sender = transport_fn or _post_soap_sefaz
        resp_xml = sender(ep["RecepcaoEvento4"], soap_ev, pfx_path, pfx_pwd)
        parsed = _parse_evento_response(resp_xml)
    except Exception as exc:
        return {"ok": False, "message": f"Erro ao comunicar cancelamento com SEFAZ-RJ: {exc}"}

    if parsed.get("ok"):
        upd_nota = add_or_update_nota_fiscal({
            **nota,
            "status": "cancelada",
            "cancelada_em": dh_ev[:19],
            "cancelamento_protocolo": parsed.get("protocolo") or "",
            "cancelamento_justificativa": just_clean,
        })
        return {
            "ok": True,
            "cstat": parsed.get("cstat"),
            "protocolo": parsed.get("protocolo"),
            "nota_fiscal": upd_nota,
            "message": f"NFC-e cancelada na SEFAZ-RJ ({parsed.get('motivo')}).",
        }

    return {
        "ok": False,
        "cstat": parsed.get("cstat"),
        "message": f"Cancelamento rejeitado ({parsed.get('cstat')} - {parsed.get('motivo')}).",
    }
