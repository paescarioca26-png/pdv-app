"""
PDV - Ponto de Venda
Gerenciador e Repositório de Vendedores com persistência em JSON.
"""

import os
import json

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
DB_FILE = os.path.join(DATA_DIR, "vendedores.json")
ACTIVE_FILE = os.path.join(DATA_DIR, "vendedor_ativo.json")

DEFAULT_VENDEDORES = [
    {
        "id": 1,
        "nome": "Conta Teste"
    },
    {
        "id": 2,
        "nome": "Vendedor - Teste 1"
    },
    {
        "id": 3,
        "nome": "Vendedor - Teste 2"
    }
]

_memory_vendedores = None


def get_all_vendedores():
    """Retorna a lista completa de vendedores cadastrados."""
    global _memory_vendedores
    if _memory_vendedores is not None:
        return _memory_vendedores

    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                _memory_vendedores = json.load(f)
                return _memory_vendedores
        except Exception:
            pass

    _memory_vendedores = list(DEFAULT_VENDEDORES)
    _persist(_memory_vendedores)
    return _memory_vendedores


def get_vendedor_by_id(vid):
    """Busca um vendedor pelo seu ID."""
    for v in get_all_vendedores():
        if v.get("id") == vid:
            return v
    return None


def get_active_vendedor():
    """Retorna o vendedor atualmente ativo/selecionado."""
    if os.path.exists(ACTIVE_FILE):
        try:
            with open(ACTIVE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass

    vendedores = get_all_vendedores()
    default_vendedor = vendedores[0] if vendedores else {"id": 1, "nome": "Conta Teste"}
    set_active_vendedor(default_vendedor)
    return default_vendedor


def set_active_vendedor(vendedor):
    """Define e persiste o vendedor atualmente ativo."""
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(ACTIVE_FILE, "w", encoding="utf-8") as f:
            json.dump(vendedor, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def save_vendedor(vendedor_data):
    """Insere ou atualiza um vendedor."""
    global _memory_vendedores
    vendedores = get_all_vendedores()

    vid = vendedor_data.get("id")
    if vid:
        for idx, v in enumerate(vendedores):
            if v.get("id") == vid:
                vendedores[idx] = {**v, **vendedor_data}
                _persist(vendedores)
                return vendedores[idx]

    valid_ids = [int(v["id"]) for v in vendedores if v.get("id") is not None and str(v.get("id")).isdigit()]
    new_id = max(valid_ids, default=0) + 1
    new_vendedor = {
        "id": new_id,
        **vendedor_data,
    }
    vendedores.append(new_vendedor)
    _persist(vendedores)
    return new_vendedor


def delete_vendedor(vendedor_id):
    """Remove um vendedor pelo ID."""
    global _memory_vendedores
    vendedores = get_all_vendedores()
    _memory_vendedores = [v for v in vendedores if v.get("id") != vendedor_id]
    _persist(_memory_vendedores)


def _persist(vendedores):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(vendedores, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

