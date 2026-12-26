"""
PDV - Ponto de Venda
Gerenciador e Repositório de Clientes com persistência em JSON.
"""

import os
import json
import unicodedata
from config import get_data_dir

DATA_DIR = get_data_dir()
DB_FILE = os.path.join(DATA_DIR, "clientes.json")
CLIENTES_CATEGORIAS_FILE = os.path.join(DATA_DIR, "clientes_categorias.json")
DEFAULT_CLIENTES_CATEGORIAS = ["Varejo", "Geral", "Atacado", "VIP", "Funcionário"]

DEFAULT_CLIENTES = [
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
_memory_cliente_categorias = None


def _normalize_categoria_list(raw_list) -> list[str]:
    clean = []
    seen = set()
    for item in (raw_list or []):
        name = " ".join(str(item or "").split())
        if not name:
            continue
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        clean.append(name)
    # Mantém 'Varejo' sempre como primeira categoria padrão e ordena as demais em ordem alfabética
    clean_no_def = sorted(
        [c for c in clean if c.casefold() != "varejo"],
        key=lambda c: ("".join(ch for ch in unicodedata.normalize("NFD", c) if unicodedata.category(ch) != "Mn").lower(), c.casefold()),
    )
    default_name = next((c for c in clean if c.casefold() == "varejo"), "Varejo")
    return [default_name] + clean_no_def


def _sort_clientes_list(clientes: list) -> list:
    def _cli_key(c: dict):
        cid = (c or {}).get("id")
        nom = " ".join(str((c or {}).get("nome") or "").split())
        is_def = (cid == 4) or (nom.upper() == "CONSUMIDOR FINAL - PADRÃO")
        nom_norm = "".join(ch for ch in unicodedata.normalize("NFD", nom) if unicodedata.category(ch) != "Mn").lower()
        return (0 if is_def else 1, nom_norm, nom.casefold())
    out = [dict(c) for c in (clientes or []) if isinstance(c, dict)]
    out.sort(key=_cli_key)
    return out


def _persist_cliente_categorias(cats: list[str]):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(CLIENTES_CATEGORIAS_FILE, "w", encoding="utf-8") as f:
            json.dump(list(cats), f, ensure_ascii=False, indent=2)
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("clientes_categorias")
    except Exception:
        pass


def get_cliente_categorias(force_reload: bool = False) -> list[str]:
    """Retorna a lista persistida de categorias de clientes."""
    global _memory_cliente_categorias
    if _memory_cliente_categorias is None or force_reload:
        loaded = None
        if os.path.exists(CLIENTES_CATEGORIAS_FILE):
            try:
                with open(CLIENTES_CATEGORIAS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    loaded = _normalize_categoria_list(data)
            except Exception:
                loaded = None
        if loaded is None:
            loaded = list(DEFAULT_CLIENTES_CATEGORIAS)
            _persist_cliente_categorias(loaded)
        _memory_cliente_categorias = loaded
    return list(_memory_cliente_categorias)


def add_cliente_categoria(nome: str) -> tuple[str, list[str], bool]:
    """Adiciona nova categoria de cliente se não existir. Retorna (nome_canonico, lista, criada)."""
    global _memory_cliente_categorias
    clean_name = " ".join(str(nome or "").split())
    if not clean_name:
        raise ValueError("Informe o nome da categoria.")
    cats = get_cliente_categorias(force_reload=True)
    cf = clean_name.casefold()
    for existing in cats:
        if existing.casefold() == cf:
            return existing, list(cats), False
    cats.append(clean_name)
    _memory_cliente_categorias = list(cats)
    _persist_cliente_categorias(_memory_cliente_categorias)
    return clean_name, list(cats), True


def delete_cliente_categoria(nome: str) -> tuple[bool, list[str]]:
    """Exclui uma categoria de cliente (mantendo 'Varejo' protegida) e atualiza clientes vinculados."""
    global _memory_cliente_categorias
    target = " ".join(str(nome or "").split())
    if not target:
        return False, get_cliente_categorias(force_reload=True)
    t_cf = target.casefold()
    if t_cf == "varejo":
        return False, get_cliente_categorias(force_reload=True)

    cats = get_cliente_categorias(force_reload=True)
    new_cats = [c for c in cats if c.casefold() != t_cf]
    if len(new_cats) == len(cats):
        return False, list(cats)

    new_cats = _normalize_categoria_list(new_cats)
    _memory_cliente_categorias = list(new_cats)
    _persist_cliente_categorias(_memory_cliente_categorias)

    # Atualiza clientes que estavam usando a categoria removida para 'Varejo'
    clientes = get_all_clientes()
    changed = False
    for c in clientes:
        if str(c.get("categoria") or "").strip().casefold() == t_cf:
            c["categoria"] = "Varejo"
            changed = True
    if changed:
        _persist(clientes)
    return True, list(new_cats)


def get_all_clientes(force_reload: bool = False):
    """Retorna a lista atual de clientes."""
    global _memory_clientes
    if _memory_clientes is not None and not force_reload:
        return _memory_clientes

    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                loaded_cli = json.load(f)
                valid_ids = [
                    int(c["id"]) for c in loaded_cli
                    if c.get("id") is not None and str(c.get("id")).isdigit()
                ]
                next_id = max(valid_ids, default=0) + 1
                repaired = False
                for c in loaded_cli:
                    if c.get("id") is None:
                        c["id"] = next_id
                        next_id += 1
                        repaired = True
                _memory_clientes = _sort_clientes_list(loaded_cli)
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


def delete_cliente(cliente_id) -> bool:
    """Remove um cliente pelo ID (protege o consumidor padrão do sistema)."""
    global _memory_clientes
    clientes = get_all_clientes()
    kept = []
    removed = False
    for c in clientes:
        cid = c.get("id")
        is_default = (cid == 4) or (str(c.get("nome") or "").strip().upper() == "CONSUMIDOR FINAL - PADRÃO")
        if cid == cliente_id and not is_default:
            removed = True
            continue
        kept.append(c)
    if not removed:
        return False
    _memory_clientes = kept
    _persist(_memory_clientes)
    return True


def _persist(clientes):
    global _memory_clientes
    try:
        ordered = _sort_clientes_list(clientes)
        _memory_clientes = ordered
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(ordered, f, ensure_ascii=False, indent=2)
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("clientes")
    except Exception:
        pass
