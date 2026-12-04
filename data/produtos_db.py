"""
PDV - Ponto de Venda
Gerenciador e Repositório de Produtos e Categorias com persistência em JSON.
"""

import os
import json
import unicodedata
from config import get_data_dir

DATA_DIR = get_data_dir()
DB_FILE = os.path.join(DATA_DIR, "produtos.json")
CATEGORIAS_FILE = os.path.join(DATA_DIR, "categorias.json")

DEFAULT_CATEGORIAS = [
    {"id": "pizzaria", "nome": "PIZZARIA"},
    {"id": "floricultura", "nome": "FLORICULTURA"},
    {"id": "roupas", "nome": "ROUPAS E ACESSÓRIOS"},
    {"id": "hamburgueria", "nome": "HAMBURGUERIA"},
    {"id": "panificadora", "nome": "PANIFICADORA"},
]

CATEGORIAS = [{"id": "todos", "nome": "Todos os produtos"}] + DEFAULT_CATEGORIAS

_memory_produtos = None
_memory_categorias = None


def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def get_categorias(force_reload=False):
    """Retorna 'Todos os produtos' seguido das categorias persistidas."""
    global _memory_categorias
    if _memory_categorias is None or force_reload:
        loaded = None
        if os.path.exists(CATEGORIAS_FILE):
            try:
                with open(CATEGORIAS_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                    if isinstance(raw, list):
                        loaded = [c for c in raw if isinstance(c, dict) and c.get("id") != "todos" and c.get("nome")]
            except Exception:
                loaded = None
        if loaded is None:
            loaded = [dict(c) for c in DEFAULT_CATEGORIAS]
        _memory_categorias = [{"id": "todos", "nome": "Todos os produtos"}] + loaded
    return [dict(c) for c in _memory_categorias]


def _save_categorias_list(cats: list):
    global _memory_categorias
    _ensure_data_dir()
    clean = [dict(c) for c in cats if c.get("id") != "todos" and str(c.get("nome", "")).strip()]
    with open(CATEGORIAS_FILE, "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2)
    _memory_categorias = [{"id": "todos", "nome": "Todos os produtos"}] + clean


def save_categoria(nome: str, cat_id: str = None) -> dict:
    """Cria ou renomeia uma categoria de produtos e persiste em JSON."""
    nome_clean = str(nome or "").strip().upper()
    if not nome_clean:
        raise ValueError("Nome da categoria é obrigatório.")
    cats = [c for c in get_categorias(force_reload=True) if c.get("id") != "todos"]
    if cat_id:
        for c in cats:
            if c.get("id") == cat_id:
                old_name = c.get("nome", "")
                c["nome"] = nome_clean
                _save_categorias_list(cats)
                # Atualiza categoria nos produtos vinculados
                if old_name and old_name != nome_clean:
                    prods = get_all_produtos(force_reload=True)
                    changed = False
                    for p in prods:
                        if str(p.get("categoria", "")).upper() == old_name.upper():
                            p["categoria"] = nome_clean
                            changed = True
                    if changed:
                        _save_produtos_list(prods)
                return dict(c)
    slug = _strip_accents(nome_clean).replace(" ", "_") or f"cat_{len(cats) + 1}"
    existing_ids = {c.get("id") for c in cats}
    new_id = slug
    i = 2
    while new_id in existing_ids:
        new_id = f"{slug}_{i}"
        i += 1
    entry = {"id": new_id, "nome": nome_clean}
    cats.append(entry)
    _save_categorias_list(cats)
    return dict(entry)


def delete_categoria(cat_id: str) -> bool:
    """Remove uma categoria pelo id (exceto 'todos')."""
    if not cat_id or cat_id == "todos":
        return False
    cats = [c for c in get_categorias(force_reload=True) if c.get("id") != "todos"]
    new_cats = [c for c in cats if c.get("id") != cat_id]
    if len(new_cats) == len(cats):
        return False
    _save_categorias_list(new_cats)
    return True


def _save_produtos_list(prods: list):
    global _memory_produtos
    _ensure_data_dir()
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(prods, f, ensure_ascii=False, indent=2)
    _memory_produtos = prods


def save_produto(prod_data: dict) -> dict:
    """Cria ou atualiza um produto em data/produtos.json."""
    prods = list(get_all_produtos(force_reload=True))
    pid = prod_data.get("id")
    codigo = prod_data.get("codigo")
    if not codigo:
        max_cod = max([int(p.get("codigo") or p.get("id") or 0) for p in prods] or [0])
        codigo = max_cod + 1
    else:
        codigo = int(codigo)

    nome_curto = str(prod_data.get("nome_curto") or prod_data.get("nome") or "").strip()
    nome_full = str(prod_data.get("nome") or "").strip()
    if not nome_full:
        nome_full = f"{codigo} - {nome_curto}" if nome_curto else f"{codigo} - Produto"
    elif not nome_full.startswith(f"{codigo} -") and not prod_data.get("id"):
        nome_curto = nome_curto or nome_full
        nome_full = f"{codigo} - {nome_curto}"

    item = {
        "id": int(pid) if pid else codigo,
        "codigo": codigo,
        "nome": nome_full,
        "nome_curto": nome_curto or nome_full,
        "preco": round(float(prod_data.get("preco", 0.0)), 2),
        "unidade": str(prod_data.get("unidade") or "Un").strip(),
        "categoria": str(prod_data.get("categoria") or "PANIFICADORA").strip().upper(),
        "cod_barras": str(prod_data.get("cod_barras") or "").strip(),
    }

    updated = False
    for idx, p in enumerate(prods):
        if p.get("id") == item["id"]:
            merged = dict(p)
            merged.update(item)
            prods[idx] = merged
            item = merged
            updated = True
            break
    if not updated:
        existing_ids = {int(p.get("id") or 0) for p in prods}
        while item["id"] in existing_ids:
            item["id"] += 1
        prods.insert(0, item)

    _save_produtos_list(prods)
    return dict(item)


def delete_produto(prod_id) -> bool:
    """Remove um produto pelo id."""
    prods = list(get_all_produtos(force_reload=True))
    new_prods = [p for p in prods if p.get("id") != prod_id]
    if len(new_prods) == len(prods):
        return False
    _save_produtos_list(new_prods)
    return True


def get_all_produtos(force_reload=False):
    """Retorna a lista completa de produtos."""
    global _memory_produtos
    if _memory_produtos is not None and not force_reload:
        return _memory_produtos

    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                _memory_produtos = json.load(f)
                return _memory_produtos
        except Exception:
            pass

    _memory_produtos = []
    return _memory_produtos


def get_produtos_by_categoria(categoria_nome: str):
    """Filtra produtos por categoria."""
    todos = get_all_produtos()
    if not categoria_nome or categoria_nome.lower() == "todos os produtos" or categoria_nome.lower() == "todos":
        return todos
    return [p for p in todos if p.get("categoria", "").upper() == categoria_nome.upper()]


def find_produto_by_barcode(barcode: str):
    """Busca produto por código de barras."""
    code = barcode.strip()
    if not code:
        return None
    for p in get_all_produtos():
        if p.get("cod_barras", "").strip() == code:
            return p
    return None


def _strip_accents(s: str) -> str:
    """Remove acentos e converte para minúsculas para busca flexível."""
    if not s:
        return ""
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def search_produtos(term: str, categoria: str = None):
    """Busca produtos por termo no nome e opcionalmente filtrados por categoria (insensível a acentos)."""
    termo = term.strip()
    base = get_produtos_by_categoria(categoria) if categoria else get_all_produtos()
    if not termo:
        return base
    t_norm = _strip_accents(termo)
    return [
        p for p in base
        if t_norm in _strip_accents(p.get("nome", ""))
        or t_norm in _strip_accents(p.get("cod_barras", ""))
    ]

