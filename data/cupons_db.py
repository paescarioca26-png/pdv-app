"""
PDV - Ponto de Venda
Gerenciador e Repositório de Cupons de Desconto com persistência em JSON.
"""

import os
import json
from config import get_data_dir

DATA_DIR = get_data_dir()
DB_FILE = os.path.join(DATA_DIR, "cupons.json")

_memory_cupons = None


def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def get_all_cupons(force_reload: bool = False) -> list[dict]:
    """Retorna todos os cupons de desconto cadastrados."""
    global _memory_cupons
    if _memory_cupons is not None and not force_reload:
        return [dict(c) for c in _memory_cupons]

    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    _memory_cupons = data
                    return [dict(c) for c in _memory_cupons]
        except Exception:
            pass

    _memory_cupons = []
    return []


def _save_list(cupons: list[dict]):
    global _memory_cupons
    _ensure_data_dir()
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(cupons, f, ensure_ascii=False, indent=2)
    _memory_cupons = cupons


def save_cupom(cupom_data: dict) -> dict:
    """Cria ou atualiza um cupom de desconto."""
    cupons = get_all_cupons(force_reload=True)
    cid = cupom_data.get("id")
    codigo = str(cupom_data.get("codigo") or "").strip().upper()
    if not codigo:
        raise ValueError("Código do cupom é obrigatório.")

    tipo = cupom_data.get("tipo") if cupom_data.get("tipo") in ("Percentual (%)", "Valor Fixo (R$)") else "Percentual (%)"
    valor = max(0.0, float(cupom_data.get("valor") or 0.0))
    ativo = bool(cupom_data.get("ativo", True))
    descricao = str(cupom_data.get("descricao") or "").strip()

    if cid:
        for idx, c in enumerate(cupons):
            if c.get("id") == cid:
                updated = {
                    "id": cid,
                    "codigo": codigo,
                    "tipo": tipo,
                    "valor": round(valor, 2),
                    "ativo": ativo,
                    "descricao": descricao,
                }
                cupons[idx] = updated
                _save_list(cupons)
                return dict(updated)

    max_id = max([int(c.get("id") or 0) for c in cupons] or [0])
    new_item = {
        "id": max_id + 1,
        "codigo": codigo,
        "tipo": tipo,
        "valor": round(valor, 2),
        "ativo": ativo,
        "descricao": descricao,
    }
    cupons.insert(0, new_item)
    _save_list(cupons)
    return dict(new_item)


def delete_cupom(cupom_id) -> bool:
    """Remove um cupom pelo id."""
    cupons = get_all_cupons(force_reload=True)
    new_list = [c for c in cupons if c.get("id") != cupom_id]
    if len(new_list) == len(cupons):
        return False
    _save_list(new_list)
    return True
