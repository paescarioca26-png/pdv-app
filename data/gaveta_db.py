"""
PDV - Ponto de Venda
Base de Dados de Movimentações da Gaveta (Sangria e Reforço)
"""

import os
import json
import datetime
from config import get_data_dir

DATA_DIR = get_data_dir()
GAVETA_FILE = os.path.join(DATA_DIR, "gaveta.json")


def _load_data() -> list:
    if not os.path.exists(GAVETA_FILE):
        return []
    try:
        with open(GAVETA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _save_data(data: list):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(GAVETA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("gaveta")
    except Exception:
        pass


def get_movimentacoes() -> list:
    """Retorna todas as movimentações ordenadas da mais recente para a mais antiga."""
    items = _load_data()
    return sorted(items, key=lambda x: x.get("id", 0), reverse=True)


def add_movimentacao(tipo: str, valor: float, conta: str = "Gaveta Principal",
                     operacao: str = "", observacao: str = "", usuario: str = "Admin") -> dict:
    """Adiciona uma nova movimentação de Sangria ou Reforço."""
    items = _load_data()
    next_id = max([it.get("id", 0) for it in items], default=0) + 1
    now_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")

    record = {
        "id": next_id,
        "tipo": tipo,              # "Sangria" ou "Reforço"
        "data_hora": now_str,
        "valor": round(float(valor), 2),
        "conta": conta or "Gaveta Principal",
        "operacao": operacao or (tipo if tipo else "Operação"),
        "observacao": observacao or "",
        "usuario": usuario or "Admin",
    }
    items.append(record)
    _save_data(items)
    return record


def remover_movimentacao(record_id: int) -> bool:
    """Remove uma movimentação pelo ID."""
    items = _load_data()
    new_items = [it for it in items if it.get("id") != record_id]
    if len(new_items) != len(items):
        _save_data(new_items)
        return True
    return False
