"""
PDV - Ponto de Venda
Repositório de Compras da Produção com persistência em data/compras.json.
"""

import datetime
import json
import os
from config import get_data_dir

DATA_DIR = get_data_dir()
COMPRAS_FILE = os.path.join(DATA_DIR, "compras.json")

DEFAULT_COMPRAS = []

_memory_compras = None
_sig_compras = None


def _file_sig(path: str):
    try:
        st = os.stat(path)
        return (int(st.st_mtime_ns), int(st.st_size))
    except Exception:
        return None


def _is_legacy_demo_compra(c: dict) -> bool:
    if not isinstance(c, dict):
        return False
    return (
        str(c.get("codigo") or "") == "CMP-002"
        and str(c.get("data") or "") == "08/12/2026"
        and str(c.get("fornecedor") or "") == "Atacadão da Barra"
    )


def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def _persist_compras(compras: list[dict]):
    global _memory_compras, _sig_compras
    _ensure_data_dir()
    with open(COMPRAS_FILE, "w", encoding="utf-8") as f:
        json.dump(compras, f, ensure_ascii=False, indent=2)
    _memory_compras = compras
    _sig_compras = _file_sig(COMPRAS_FILE)
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("compras")
    except Exception:
        pass


def get_all_compras(force_reload: bool = False) -> list[dict]:
    """Retorna a lista persistida de compras da produção."""
    global _memory_compras, _sig_compras
    cur_sig = _file_sig(COMPRAS_FILE) if os.path.exists(COMPRAS_FILE) else None
    if _memory_compras is None or (force_reload and cur_sig != _sig_compras):
        loaded = None
        if os.path.exists(COMPRAS_FILE):
            try:
                with open(COMPRAS_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, list):
                    loaded = [dict(c) for c in raw if isinstance(c, dict) and not _is_legacy_demo_compra(c)]
                    if len(loaded) != len(raw):
                        _persist_compras(loaded)
            except Exception:
                loaded = None
        if loaded is None:
            loaded = []
        _memory_compras = loaded
        _sig_compras = _file_sig(COMPRAS_FILE) if os.path.exists(COMPRAS_FILE) else None
    return [dict(c) for c in _memory_compras]


def get_next_compra_codigo() -> str:
    compras = get_all_compras(force_reload=True)
    max_num = 0
    for c in compras:
        cod = str(c.get("codigo") or "")
        digits = "".join(ch for ch in cod if ch.isdigit())
        if digits:
            max_num = max(max_num, int(digits))
        else:
            try:
                max_num = max(max_num, int(c.get("id") or 0))
            except Exception:
                pass
    return f"CMP-{max_num + 1:03d}"


def save_compra(compra_data: dict) -> dict:
    """Cria ou atualiza uma compra da produção em data/compras.json."""
    compras = get_all_compras(force_reload=True)
    cid = compra_data.get("id")
    if cid is None:
        max_id = max([int(c.get("id") or 0) for c in compras if str(c.get("id") or "").isdigit()] or [0])
        cid = max_id + 1
    else:
        cid = int(cid)

    codigo = str(compra_data.get("codigo") or "").strip().upper()
    if not codigo:
        codigo = get_next_compra_codigo()

    data_str = str(compra_data.get("data") or "").strip()
    if not data_str:
        data_str = datetime.date.today().strftime("%d/%m/%Y")

    fornecedor = " ".join(str(compra_data.get("fornecedor") or "").split()) or "Fornecedor não informado"
    pagamento = str(compra_data.get("pagamento") or "Dinheiro").strip() or "Dinheiro"

    itens_clean = []
    for it in (compra_data.get("itens") or []):
        if not isinstance(it, dict):
            continue
        qtd = max(0.0, float(it.get("quantidade") or 0.0))
        sub = max(0.0, round(float(it.get("subtotal") or 0.0), 2))
        cu = round(sub / qtd, 6) if qtd > 0 else max(0.0, float(it.get("custo_unitario") or 0.0))
        itens_clean.append({
            "insumo_id": str(it.get("insumo_id") or "").strip(),
            "nome": str(it.get("nome") or "").strip(),
            "unidade": str(it.get("unidade") or "un").strip(),
            "quantidade": round(qtd, 4),
            "custo_unitario": cu,
            "subtotal": sub,
        })
    itens_clean.sort(key=lambda x: str(x.get("nome") or "").casefold())

    total = round(sum(float(i["subtotal"]) for i in itens_clean), 2)
    if total <= 0 and compra_data.get("total"):
        total = max(0.0, round(float(compra_data.get("total") or 0.0), 2))

    cartao_id = compra_data.get("cartao_id")
    cartao_nome = str(compra_data.get("cartao_nome") or "").strip()
    data_venc = str(compra_data.get("data_vencimento") or "").strip()
    fatura_ym = str(compra_data.get("fatura_ym") or "").strip()

    pag_low = pagamento.lower()
    if "créd" in pag_low or "cred" in pag_low:
        try:
            from data.carteira_db import (
                compute_card_invoice_dates,
                format_cartao_label,
                get_cartao_by_id,
                get_principal_cartao,
            )
            card_obj = get_cartao_by_id(cartao_id) if cartao_id not in (None, "") else get_principal_cartao()
            if card_obj is not None:
                cartao_id = card_obj["id"]
                cartao_nome = cartao_nome or format_cartao_label(card_obj)
                calc = compute_card_invoice_dates(card_obj, data_str)
                if not data_venc:
                    data_venc = calc["data_vencimento_str"]
                if not fatura_ym:
                    fatura_ym = calc["fatura_ym"]
        except Exception:
            pass
    else:
        cartao_id = None
        cartao_nome = ""
        if not data_venc:
            data_venc = data_str
        fatura_ym = ""

    entry = {
        "id": cid,
        "codigo": codigo,
        "data": data_str,
        "data_vencimento": data_venc or data_str,
        "fornecedor": fornecedor,
        "pagamento": pagamento,
        "itens": itens_clean,
        "total": total,
        "observacoes": str(compra_data.get("observacoes") or "").strip(),
    }
    if cartao_id not in (None, ""):
        entry["cartao_id"] = cartao_id
        entry["cartao_nome"] = cartao_nome
    if fatura_ym:
        entry["fatura_ym"] = fatura_ym

    updated = False
    for idx, cur in enumerate(compras):
        if int(cur.get("id") or -1) == cid:
            compras[idx] = entry
            updated = True
            break
    if not updated:
        compras.insert(0, entry)

    _persist_compras(compras)
    return dict(entry)


def delete_compra(compra_id) -> bool:
    """Remove uma compra pelo id."""
    compras = get_all_compras(force_reload=True)
    new_list = [c for c in compras if str(c.get("id") or "") != str(compra_id or "")]
    if len(new_list) == len(compras):
        return False
    _persist_compras(new_list)
    return True
