"""
PDV - Ponto de Venda
Gerenciador e Repositório de Clientes com persistência em JSON.
"""

import os
import json
from config import get_data_dir

DATA_DIR = get_data_dir()
DB_FILE = os.path.join(DATA_DIR, "clientes.json")

DEFAULT_CLIENTES = [
    {
        "id": 2,
        "nome": "CLIENTE TESTE - DESCONTO",
        "tipo_cliente": "Física",
        "cpf": "",
        "data_nascimento": "",
        "identificador": "",
        "email": "",
        "id_estrangeiro": "",
        "genero": "Não informado",
        "telefone_comercial": "",
        "telefone_celular": "",
        "cep": "",
        "logradouro": "",
        "numero": "",
        "complemento": "",
        "bairro": "",
        "estado": "SP",
        "cidade": "",
        "categoria": "Padrão",
        "limite_credito": 0.0,
        "ativo": True,
        "observacoes": "",
        "editavel": True,
    },
    {
        "id": 3,
        "nome": "CLIENTE TESTE",
        "tipo_cliente": "Física",
        "cpf": "",
        "data_nascimento": "",
        "identificador": "",
        "email": "",
        "id_estrangeiro": "",
        "genero": "Não informado",
        "telefone_comercial": "",
        "telefone_celular": "",
        "cep": "",
        "logradouro": "",
        "numero": "",
        "complemento": "",
        "bairro": "",
        "estado": "SP",
        "cidade": "",
        "categoria": "Padrão",
        "limite_credito": 0.0,
        "ativo": True,
        "observacoes": "",
        "editavel": True,
    },
    {
        "id": 4,
        "nome": "CONSUMIDOR FINAL - PADRÃO",
        "tipo_cliente": "Física",
        "cpf": "",
        "data_nascimento": "",
        "identificador": "",
        "email": "",
        "id_estrangeiro": "",
        "genero": "Não informado",
        "telefone_comercial": "",
        "telefone_celular": "",
        "cep": "",
        "logradouro": "",
        "numero": "",
        "complemento": "",
        "bairro": "",
        "estado": "SP",
        "cidade": "",
        "categoria": "Padrão",
        "limite_credito": 0.0,
        "ativo": True,
        "observacoes": "",
        "editavel": False,
    },
]

_memory_clientes = None


def get_all_clientes():
    """Retorna a lista atual de clientes."""
    global _memory_clientes
    if _memory_clientes is not None:
        return _memory_clientes

    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                _memory_clientes = json.load(f)
                valid_ids = [
                    int(c["id"]) for c in _memory_clientes
                    if c.get("id") is not None and str(c.get("id")).isdigit()
                ]
                next_id = max(valid_ids, default=0) + 1
                repaired = False
                for c in _memory_clientes:
                    if c.get("id") is None:
                        c["id"] = next_id
                        next_id += 1
                        repaired = True
                if repaired:
                    _persist(_memory_clientes)
                return _memory_clientes
        except Exception:
            pass

    _memory_clientes = list(DEFAULT_CLIENTES)
    _persist(_memory_clientes)
    return _memory_clientes


def get_cliente_by_id(cid):
    """Busca um cliente pelo seu ID."""
    for c in get_all_clientes():
        if c.get("id") == cid:
            return c
    return None


def save_cliente(cliente_data):
    """Insere ou atualiza um cliente. Retorna o cliente salvo."""
    global _memory_clientes
    clientes = get_all_clientes()

    raw_lim = cliente_data.get("limite_credito", cliente_data.get("limite_prazo", 0.0))
    try:
        lim_val = max(0.0, round(float(raw_lim or 0.0), 2))
    except Exception:
        lim_val = 0.0

    normalized = {
        **cliente_data,
        "limite_credito": lim_val,
        "ativo": bool(cliente_data.get("ativo", True)),
    }

    cid = normalized.get("id")
    if cid:
        for idx, c in enumerate(clientes):
            if c.get("id") == cid:
                clientes[idx] = {**c, **normalized}
                _persist(clientes)
                return clientes[idx]

    # Novo cliente
    valid_ids = [int(c["id"]) for c in clientes if c.get("id") is not None and str(c.get("id")).isdigit()]
    new_id = max(valid_ids, default=0) + 1
    new_cliente = {
        **normalized,
        "id": new_id,
        "editavel": normalized.get("editavel", True),
    }
    clientes.append(new_cliente)
    _persist(clientes)
    return new_cliente


def delete_cliente(cliente_id):
    """Remove um cliente pelo ID."""
    global _memory_clientes
    clientes = get_all_clientes()
    _memory_clientes = [c for c in clientes if c.get("id") != cliente_id]
    _persist(_memory_clientes)


def _persist(clientes):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(clientes, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
