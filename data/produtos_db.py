"""
PDV - Ponto de Venda
Gerenciador e Repositório de Produtos e Categorias com persistência em JSON.
"""

import os
import re
import json
import unicodedata
from config import get_data_dir

DATA_DIR = get_data_dir()
DB_FILE = os.path.join(DATA_DIR, "produtos.json")
CATEGORIAS_FILE = os.path.join(DATA_DIR, "categorias.json")
INSUMOS_FILE = os.path.join(DATA_DIR, "insumos.json")

DEFAULT_INSUMOS = []

DEFAULT_PRODUTO_FISCAL = {
    "ncm": "19059090",           # Bolos, pães e confeitaria
    "cfop": "5102",              # Venda de mercadoria (MEI CRT=4)
    "csosn": "102",              # Tributada sem permissão de crédito (CRT=4)
    "cest": "",
    "origem": "0",               # 0 = Nacional
    "unidade_tributavel": "UN",
}

CRT4_CSOSN_OPTIONS = [
    ("102", "102 - Tributada s/ crédito (Padrão MEI)"),
    ("300", "300 - Imune pelo Simples Nacional"),
    ("400", "400 - Não tributada pelo Simples"),
    ("900", "900 - Outros"),
]

CRT4_CFOP_OPTIONS = [
    ("5102", "5102 - Venda no estado (Padrão MEI)"),
    ("5910", "5910 - Remessa em bonificação / brinde"),
]

ORIGEM_MERCADORIA_OPTIONS = [
    ("0", "0 - Nacional"),
    ("1", "1 - Estrangeira (Importação direta)"),
    ("2", "2 - Estrangeira (Mercado interno)"),
    ("3", "3 - Nacional (conteúdo importado 40% a 70%)"),
    ("5", "5 - Nacional (conteúdo importado até 40%)"),
]

UNIDADE_TRIB_OPTIONS = [
    ("UN", "UN - Unidade"),
    ("KG", "KG - Quilograma"),
    ("PCT", "PCT - Pacote"),
    ("CX", "CX - Caixa"),
    ("FD", "FD - Fardo"),
]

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
_memory_insumos = None
_sig_produtos = None
_sig_insumos = None


def _file_sig(path: str):
    try:
        st = os.stat(path)
        return (int(st.st_mtime_ns), int(st.st_size))
    except Exception:
        return None


def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def _alpha_key(text: str) -> tuple[str, str]:
    s = " ".join(str(text or "").split())
    return (_strip_accents(s), s.casefold())


def _prod_sort_name(prod: dict) -> str:
    short = " ".join(str((prod or {}).get("nome_curto") or "").split())
    if short:
        return short
    raw = " ".join(str((prod or {}).get("nome") or "").split())
    stripped = re.sub(r"^\s*\d+\s*-\s*", "", raw).strip()
    return stripped or raw


def _prod_alpha_key(prod: dict) -> tuple[str, str, int]:
    k1, k2 = _alpha_key(_prod_sort_name(prod))
    try:
        pid = int((prod or {}).get("codigo") or (prod or {}).get("id") or 0)
    except Exception:
        pid = 0
    return (k1, k2, pid)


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
        loaded.sort(key=lambda c: _alpha_key(c.get("nome", "")))
        _memory_categorias = [{"id": "todos", "nome": "Todos os produtos"}] + loaded
    return [dict(c) for c in _memory_categorias]


def _save_categorias_list(cats: list):
    global _memory_categorias
    _ensure_data_dir()
    clean = [dict(c) for c in cats if c.get("id") != "todos" and str(c.get("nome", "")).strip()]
    clean.sort(key=lambda c: _alpha_key(c.get("nome", "")))
    with open(CATEGORIAS_FILE, "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2)
    _memory_categorias = [{"id": "todos", "nome": "Todos os produtos"}] + clean
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("categorias")
    except Exception:
        pass


def save_categoria(nome: str, cat_id: str = None) -> dict:
    """Cria ou renomeia uma categoria de produtos e persiste em JSON."""
    nome_clean = " ".join(str(nome or "").split()).upper()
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

    target_norm = _strip_accents(nome_clean)
    for c in cats:
        if _strip_accents(str(c.get("nome", ""))) == target_norm:
            return dict(c)

    slug = target_norm.replace(" ", "_") or f"cat_{len(cats) + 1}"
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


def add_produto_categoria(nome: str) -> tuple[dict, list[dict], bool]:
    """Adiciona uma categoria de produto se não existir. Retorna (entry, lista, criada)."""
    clean = " ".join(str(nome or "").split()).upper()
    if not clean:
        raise ValueError("Informe o nome da categoria.")
    cats_before = [c for c in get_categorias(force_reload=True) if c.get("id") != "todos"]
    norm = _strip_accents(clean)
    for c in cats_before:
        if _strip_accents(str(c.get("nome", ""))) == norm:
            return dict(c), cats_before, False
    entry = save_categoria(clean)
    cats_after = [c for c in get_categorias(force_reload=True) if c.get("id") != "todos"]
    return entry, cats_after, True


def delete_produto_categoria(cat_id_or_nome: str) -> tuple[bool, list[dict]]:
    """Exclui categoria de produto (mantendo ao menos 1 categoria ativa)."""
    cats = [c for c in get_categorias(force_reload=True) if c.get("id") != "todos"]
    if len(cats) <= 1:
        return False, cats
    key = str(cat_id_or_nome or "").strip()
    target = next(
        (c for c in cats if str(c.get("id", "")) == key or str(c.get("nome", "")).upper() == key.upper()),
        None,
    )
    if target is None:
        return False, cats
    ok = delete_categoria(target.get("id"))
    cats_after = [c for c in get_categorias(force_reload=True) if c.get("id") != "todos"]
    return ok, cats_after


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
    global _memory_produtos, _sig_produtos
    _ensure_data_dir()
    ordered = [dict(p) for p in (prods or []) if isinstance(p, dict)]
    ordered.sort(key=_prod_alpha_key)
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(ordered, f, ensure_ascii=False, indent=2)
    _memory_produtos = ordered
    _sig_produtos = _file_sig(DB_FILE)
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("produtos")
    except Exception:
        pass


def _default_emb_ref(ins: dict) -> str:
    un = str(ins.get("unidade") or "g").strip() or "g"
    by_id = {d["id"]: d["embalagem_referencia"] for d in DEFAULT_INSUMOS}
    if ins.get("id") in by_id:
        return by_id[ins["id"]]
    if un in ("g", "ml"):
        return f"1000 {un}"
    if un == "cm":
        return "100 cm"
    return f"1 {un}"


def normalize_insumo_subcategoria(categoria: str, subcategoria: str | None = None) -> str:
    """Normaliza a subcategoria do item: para 'Insumo', retorna 'Insumo' ou 'Embalagem'; demais ficam vazias."""
    cat_norm = " ".join(str(categoria or "Insumo").split()).strip().casefold()
    if cat_norm != "insumo":
        return ""
    sub_norm = " ".join(str(subcategoria or "").split()).strip().casefold()
    if "embalag" in sub_norm:
        return "Embalagem"
    return "Insumo"


def get_all_insumos(force_reload: bool = False) -> list[dict]:
    """Retorna a lista persistida de insumos para cálculo de custo de produção."""
    global _memory_insumos, _sig_insumos
    cur_sig = _file_sig(INSUMOS_FILE) if os.path.exists(INSUMOS_FILE) else None
    if _memory_insumos is None or (force_reload and cur_sig != _sig_insumos):
        loaded = None
        if os.path.exists(INSUMOS_FILE):
            try:
                with open(INSUMOS_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, list):
                    loaded = [dict(i) for i in raw if isinstance(i, dict) and str(i.get("nome", "")).strip()]
            except Exception:
                loaded = None
        if loaded is None:
            loaded = [dict(i) for i in DEFAULT_INSUMOS]
            try:
                _ensure_data_dir()
                with open(INSUMOS_FILE, "w", encoding="utf-8") as f:
                    json.dump(loaded, f, ensure_ascii=False, indent=2)
            except Exception:
                pass
        by_id_cat = {d["id"]: d.get("categoria", "Insumo") for d in DEFAULT_INSUMOS}
        for item in loaded:
            if not str(item.get("embalagem_referencia") or "").strip():
                item["embalagem_referencia"] = _default_emb_ref(item)
            if not str(item.get("categoria") or "").strip():
                item["categoria"] = by_id_cat.get(item.get("id"), "Insumo")
            item["subcategoria"] = normalize_insumo_subcategoria(
                item.get("categoria"),
                item.get("subcategoria"),
            )
        loaded.sort(key=lambda i: _alpha_key(i.get("nome", "")))
        _memory_insumos = loaded
        _sig_insumos = _file_sig(INSUMOS_FILE) if os.path.exists(INSUMOS_FILE) else None
    return [dict(i) for i in _memory_insumos]


def save_insumo(ins_data: dict) -> dict:
    """Cria ou atualiza um insumo em data/insumos.json."""
    global _memory_insumos
    insumos = get_all_insumos(force_reload=True)
    nome = " ".join(str(ins_data.get("nome") or "").split())
    if not nome:
        raise ValueError("Informe o nome do insumo.")
    unidade = str(ins_data.get("unidade") or "g").strip() or "g"
    iid = str(ins_data.get("id") or "").strip()
    existing_item = next((c for c in insumos if c.get("id") == iid), None) if iid else None

    raw_emb = ins_data.get("embalagem_referencia")
    if raw_emb is None and existing_item is not None:
        raw_emb = existing_item.get("embalagem_referencia")
    emb_ref = " ".join(str(raw_emb or "").split()) or _default_emb_ref(
        {"id": iid, "unidade": unidade}
    )

    raw_cat = ins_data.get("categoria")
    if raw_cat is None and existing_item is not None:
        raw_cat = existing_item.get("categoria")
    categoria = " ".join(str(raw_cat or "").split()) or "Insumo"

    raw_sub = ins_data.get("subcategoria")
    if raw_sub is None and existing_item is not None:
        raw_sub = existing_item.get("subcategoria")
    subcategoria = normalize_insumo_subcategoria(categoria, raw_sub)

    custo = max(0.0, float(ins_data.get("custo_unitario") or 0.0))
    if not iid:
        slug = _strip_accents(nome).replace(" ", "_") or f"ins_{len(insumos) + 1}"
        existing = {str(i.get("id") or "") for i in insumos}
        iid = f"ins_{slug}"
        n = 2
        while iid in existing:
            iid = f"ins_{slug}_{n}"
            n += 1
    entry = {
        "id": iid,
        "nome": nome,
        "unidade": unidade,
        "embalagem_referencia": emb_ref,
        "categoria": categoria,
        "subcategoria": subcategoria,
        "custo_unitario": round(custo, 6),
    }
    updated = False
    for idx, cur in enumerate(insumos):
        if cur.get("id") == iid:
            insumos[idx] = entry
            updated = True
            break
    if not updated:
        insumos.append(entry)
    insumos.sort(key=lambda i: _alpha_key(i.get("nome", "")))
    _ensure_data_dir()
    with open(INSUMOS_FILE, "w", encoding="utf-8") as f:
        json.dump(insumos, f, ensure_ascii=False, indent=2)
    _memory_insumos = insumos
    global _sig_insumos
    _sig_insumos = _file_sig(INSUMOS_FILE)
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("insumos")
    except Exception:
        pass
    return dict(entry)


def delete_insumo(insumo_id: str) -> bool:
    """Remove um insumo pelo id em data/insumos.json."""
    global _memory_insumos
    insumos = get_all_insumos(force_reload=True)
    new_list = [i for i in insumos if str(i.get("id") or "") != str(insumo_id or "")]
    if len(new_list) == len(insumos):
        return False
    _ensure_data_dir()
    with open(INSUMOS_FILE, "w", encoding="utf-8") as f:
        json.dump(new_list, f, ensure_ascii=False, indent=2)
    _memory_insumos = new_list
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("insumos")
    except Exception:
        pass
    return True


def compute_product_costs(insumos: list[dict], rendimento: float) -> dict:
    """Calcula custos separando insumos da receita (divididos) dos por unidade (1x)."""
    rend = max(0.01, float(rendimento or 1.0))
    custo_receita = 0.0
    custo_extras_un = 0.0
    for ins in (insumos or []):
        if not isinstance(ins, dict):
            continue
        sub = float(ins.get("subtotal") or 0.0)
        apl = str(ins.get("aplicacao") or "receita").strip().lower()
        if apl == "unidade":
            custo_extras_un += sub
        else:
            custo_receita += sub
    custo_massa_un = custo_receita / rend
    custo_unit = custo_massa_un + custo_extras_un
    custo_lote = custo_receita + (custo_extras_un * rend)
    return {
        "custo_receita_lote": round(custo_receita, 4),
        "custo_massa_unitario": round(custo_massa_un, 4),
        "custo_extras_unidade": round(custo_extras_un, 4),
        "custo_lote": round(custo_lote, 4),
        "custo_unitario": round(custo_unit, 4),
    }


def save_produto(prod_data: dict) -> dict:
    """Cria ou atualiza um produto em data/produtos.json."""
    prods = list(get_all_produtos(force_reload=True))
    pid = prod_data.get("id")
    raw_cod = prod_data.get("codigo")
    codigo = None
    if raw_cod is not None and str(raw_cod).strip():
        try:
            codigo = int(str(raw_cod).strip())
        except Exception:
            digits = "".join(ch for ch in str(raw_cod) if ch.isdigit())
            codigo = int(digits) if digits else None
    if not codigo:
        max_cod = max([int(p.get("codigo") or p.get("id") or 0) for p in prods if str(p.get("codigo") or p.get("id") or "").isdigit()] or [0])
        codigo = max_cod + 1

    codigo_exibicao = str(prod_data.get("codigo_exibicao") or "").strip().upper()
    if not codigo_exibicao and raw_cod is not None and not str(raw_cod).strip().isdigit():
        codigo_exibicao = str(raw_cod).strip().upper()

    nome_curto = str(prod_data.get("nome_curto") or prod_data.get("nome") or "").strip()
    nome_full = str(prod_data.get("nome") or "").strip()
    if not nome_full:
        nome_full = f"{codigo} - {nome_curto}" if nome_curto else f"{codigo} - Produto"
    elif not nome_full.startswith(f"{codigo} -") and not prod_data.get("id"):
        nome_curto = nome_curto or nome_full
        nome_full = f"{codigo} - {nome_curto}"

    rend_modo = str(prod_data.get("rendimento_modo") or "unidades").strip().lower()
    if rend_modo not in ("unidades", "peso"):
        rend_modo = "unidades"
    try:
        peso_receita_g = max(0.0, round(float(prod_data.get("peso_receita_g") or 0.0), 4))
    except Exception:
        peso_receita_g = 0.0
    try:
        peso_unidade_g = max(0.0, round(float(prod_data.get("peso_unidade_g") or 0.0), 4))
    except Exception:
        peso_unidade_g = 0.0

    if rend_modo == "peso" and peso_receita_g > 0 and peso_unidade_g > 0:
        rendimento = max(0.01, round(peso_receita_g / peso_unidade_g, 4))
    else:
        try:
            rendimento = max(0.01, round(float(prod_data.get("rendimento_lote", 1.0) or 1.0), 4))
        except Exception:
            rendimento = 1.0

    raw_precos_cat = prod_data.get("precos_categorias") or {}
    precos_cat = {}
    if isinstance(raw_precos_cat, dict):
        for k, v in raw_precos_cat.items():
            cname = " ".join(str(k or "").split())
            if cname:
                try:
                    precos_cat[cname] = max(0.0, round(float(v), 2))
                except Exception:
                    pass

    raw_ins = prod_data.get("insumos") or []
    insumos_clean = []
    if isinstance(raw_ins, list):
        for ins in raw_ins:
            if not isinstance(ins, dict):
                continue
            q = max(0.0, float(ins.get("quantidade") or 0.0))
            cu = max(0.0, float(ins.get("custo_unitario") or 0.0))
            sub = round(float(ins.get("subtotal") if ins.get("subtotal") is not None else q * cu), 4)
            apl = str(ins.get("aplicacao") or "receita").strip().lower()
            if apl not in ("receita", "unidade"):
                apl = "receita"
            uso_tipo = str(ins.get("uso_tipo") or "").strip().lower()
            if uso_tipo not in ("receita", "unta_forma", "embalagem"):
                uso_tipo = "unidade" if apl == "unidade" else "receita"
                if uso_tipo == "unidade":
                    uso_tipo = "embalagem" if "embalag" in str(ins.get("nome") or "").casefold() else "unta_forma"
            insumos_clean.append({
                "insumo_id": str(ins.get("insumo_id") or "").strip(),
                "nome": str(ins.get("nome") or "").strip(),
                "unidade": str(ins.get("unidade") or "g").strip(),
                "aplicacao": apl,
                "uso_tipo": uso_tipo,
                "quantidade": round(q, 4),
                "custo_unitario": round(cu, 6),
                "subtotal": sub,
            })

    if insumos_clean:
        insumos_clean.sort(key=lambda x: (_alpha_key(x.get("nome", "")), str(x.get("aplicacao", ""))))
        costs = compute_product_costs(insumos_clean, rendimento)
        custo_receita_lote = costs["custo_receita_lote"]
        custo_extras_unidade = costs["custo_extras_unidade"]
        custo_lote = costs["custo_lote"]
        custo_unit = costs["custo_unitario"]
    else:
        custo_lote = round(float(prod_data.get("custo_lote") or 0.0), 4)
        custo_unit = round(float(prod_data.get("custo_unitario") if prod_data.get("custo_unitario") is not None else (custo_lote / rendimento if rendimento > 0 else 0.0)), 4)
        custo_receita_lote = custo_lote
        custo_extras_unidade = 0.0

    item = {
        "id": int(pid) if pid else codigo,
        "codigo": codigo,
        "nome": nome_full,
        "nome_curto": nome_curto or nome_full,
        "preco": max(0.0, round(float(prod_data.get("preco", 0.0)), 2)),
        "unidade": str(prod_data.get("unidade") or "Un").strip(),
        "categoria": str(prod_data.get("categoria") or "PANIFICADORA").strip().upper(),
        "cod_barras": str(prod_data.get("cod_barras") or "").strip(),
        "rendimento_modo": rend_modo,
        "peso_receita_g": peso_receita_g,
        "peso_unidade_g": peso_unidade_g,
        "rendimento_lote": rendimento,
        "precos_categorias": precos_cat,
        "insumos": insumos_clean,
        "custo_receita_lote": custo_receita_lote,
        "custo_extras_unidade": custo_extras_unidade,
        "custo_lote": custo_lote,
        "custo_unitario": custo_unit,
        "ativo": bool(prod_data.get("ativo", True)),
        **normalize_produto_fiscal(prod_data),
    }
    if codigo_exibicao:
        item["codigo_exibicao"] = codigo_exibicao

    updated = False
    for idx, p in enumerate(prods):
        if p.get("id") == item["id"]:
            merged = dict(p)
            merged.update(item)
            if not codigo_exibicao and "codigo_exibicao" in merged and prod_data.get("codigo_exibicao") == "":
                merged.pop("codigo_exibicao", None)
            prods[idx] = merged
            item = merged
            updated = True
            break
    if not updated:
        existing_ids = {int(p.get("id") or 0) for p in prods if str(p.get("id") or "").isdigit()}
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


def set_produto_ativo(prod_id, ativo: bool) -> dict | None:
    """Ativa ou desativa um produto para vendas no PDV mantendo histórico e custos intactos."""
    prods = list(get_all_produtos(force_reload=True))
    updated = None
    out = []
    for p in prods:
        item = dict(p)
        if item.get("id") == prod_id:
            item["ativo"] = bool(ativo)
            updated = dict(item)
        out.append(item)
    if updated is not None:
        _save_produtos_list(out)
    return updated


def get_all_produtos(force_reload=False, only_active: bool = False):
    """Retorna a lista de produtos (com filtro opcional apenas para produtos ativos)."""
    global _memory_produtos, _sig_produtos
    cur_sig = _file_sig(DB_FILE) if os.path.exists(DB_FILE) else None
    if _memory_produtos is None or (force_reload and cur_sig != _sig_produtos):
        if os.path.exists(DB_FILE):
            try:
                with open(DB_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, list):
                    for p in raw:
                        if isinstance(p, dict):
                            if "ativo" not in p:
                                p["ativo"] = True
                            for fk, fv in DEFAULT_PRODUTO_FISCAL.items():
                                if fk not in p or (fk != "cest" and not str(p.get(fk) or "").strip()):
                                    p[fk] = fv
                    loaded_prods = [p for p in raw if isinstance(p, dict)]
                    loaded_prods.sort(key=_prod_alpha_key)
                    _memory_produtos = loaded_prods
                    _sig_produtos = _file_sig(DB_FILE)
            except Exception:
                pass
        if _memory_produtos is None:
            _memory_produtos = []
            _sig_produtos = None

    if only_active:
        return [p for p in _memory_produtos if isinstance(p, dict) and p.get("ativo", True) is not False]
    return _memory_produtos


def get_produto_preco_para_cliente(prod: dict, cliente_categoria: str = "") -> float:
    """Retorna o preço do produto considerando a tabela por categoria de cliente (fallback para preço balcão)."""
    if not isinstance(prod, dict):
        return 0.0
    base_preco = max(0.0, float(prod.get("preco") or 0.0))
    cat_raw = " ".join(str(cliente_categoria or "").split())
    if not cat_raw:
        return round(base_preco, 2)
    cat_norm = _strip_accents(cat_raw)
    if not cat_norm or cat_norm in ("padrao", "cliente comum", "consumidor final", "consumidor final - padrao"):
        return round(base_preco, 2)
    precos_cat = prod.get("precos_categorias")
    if not isinstance(precos_cat, dict) or not precos_cat:
        return round(base_preco, 2)
    if cat_raw in precos_cat:
        try:
            return max(0.0, round(float(precos_cat[cat_raw]), 2))
        except Exception:
            pass
    for k, v in precos_cat.items():
        if _strip_accents(str(k or "")) == cat_norm:
            try:
                return max(0.0, round(float(v), 2))
            except Exception:
                pass
    return round(base_preco, 2)


def get_produtos_by_categoria(categoria_nome: str, only_active: bool = True):
    """Filtra produtos por categoria (por padrão apenas ativos para registro de vendas)."""
    todos = get_all_produtos(only_active=only_active)
    if not categoria_nome or categoria_nome.lower() == "todos os produtos" or categoria_nome.lower() == "todos":
        return todos
    return [p for p in todos if p.get("categoria", "").upper() == categoria_nome.upper()]


def find_produto_by_barcode(barcode: str, only_active: bool = True):
    """Busca produto por código de barras (por padrão apenas ativos para registro de vendas)."""
    code = barcode.strip()
    if not code:
        return None
    for p in get_all_produtos(only_active=only_active):
        if p.get("cod_barras", "").strip() == code:
            return p
    return None


def _strip_accents(s: str) -> str:
    """Remove acentos e converte para minúsculas para busca flexível."""
    if not s:
        return ""
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def search_produtos(term: str, categoria: str = None, only_active: bool = True):
    """Busca produtos por termo no nome e opcionalmente filtrados por categoria (insensível a acentos)."""
    termo = term.strip()
    base = get_produtos_by_categoria(categoria, only_active=only_active) if categoria else get_all_produtos(only_active=only_active)
    if not termo:
        return base
    t_norm = _strip_accents(termo)
    return [
        p for p in base
        if t_norm in _strip_accents(p.get("nome", ""))
        or t_norm in _strip_accents(p.get("cod_barras", ""))
    ]


def _only_digits_fiscal(val: str) -> str:
    return "".join(ch for ch in str(val or "") if ch.isdigit())


def _fiscal_defaults_from_store() -> dict:
    base = dict(DEFAULT_PRODUTO_FISCAL)
    try:
        from data.fiscal_config_db import get_fiscal_config
        cfg = get_fiscal_config()
        if cfg.get("ncm_padrao"):
            base["ncm"] = str(cfg["ncm_padrao"])
        if cfg.get("cfop_padrao"):
            base["cfop"] = str(cfg["cfop_padrao"])
        if cfg.get("csosn_padrao"):
            base["csosn"] = str(cfg["csosn_padrao"])
        if cfg.get("cest_padrao") is not None:
            base["cest"] = str(cfg.get("cest_padrao") or "")
        if cfg.get("origem_padrao"):
            base["origem"] = str(cfg["origem_padrao"])
        if cfg.get("unidade_trib_padrao"):
            base["unidade_tributavel"] = str(cfg["unidade_trib_padrao"])
    except Exception:
        pass
    return base


def normalize_produto_fiscal(raw: dict | None, defaults: dict | None = None) -> dict:
    """Normaliza NCM, CFOP, CSOSN (CRT=4), CEST, Origem e Unidade Tributável do produto."""
    src = raw if isinstance(raw, dict) else {}
    defs = dict(DEFAULT_PRODUTO_FISCAL)
    if isinstance(defaults, dict):
        defs.update({k: v for k, v in defaults.items() if v is not None})

    ncm_d = _only_digits_fiscal(src.get("ncm") or "")
    ncm = ncm_d[:8] if len(ncm_d) == 8 else defs["ncm"]

    cfop_d = _only_digits_fiscal(src.get("cfop") or "")
    cfop = cfop_d[:4] if len(cfop_d) == 4 else defs["cfop"]

    csosn_d = _only_digits_fiscal(src.get("csosn") or "")
    csosn = csosn_d if csosn_d in ("102", "300", "400", "900") else defs["csosn"]

    cest_d = _only_digits_fiscal(src.get("cest") or "")
    cest = cest_d[:7] if len(cest_d) == 7 else ""

    orig_d = _only_digits_fiscal(src.get("origem") if src.get("origem") is not None else "")
    origem = orig_d[0] if orig_d in tuple(str(i) for i in range(9)) else defs["origem"]

    un_t = " ".join(str(src.get("unidade_tributavel") or defs["unidade_tributavel"]).upper().split())[:6]
    return {
        "ncm": ncm,
        "cfop": cfop,
        "csosn": csosn,
        "cest": cest,
        "origem": origem,
        "unidade_tributavel": un_t or "UN",
    }


def get_produto_fiscal(prod: dict | None) -> dict:
    """Retorna os dados fiscais efetivos do produto usando o padrão da loja como fallback."""
    defs = _fiscal_defaults_from_store()
    return normalize_produto_fiscal(prod, defaults=defs)


def apply_fiscal_to_categoria(categoria_nome: str, fiscal_data: dict) -> int:
    """Aplica NCM/CFOP/CSOSN/CEST/Origem/Unidade Tributável a todos os produtos de uma categoria."""
    cat_target = " ".join(str(categoria_nome or "").split()).upper()
    norm = normalize_produto_fiscal(fiscal_data, defaults=_fiscal_defaults_from_store())
    prods = list(get_all_produtos(force_reload=True))
    updated = 0
    out = []
    for p in prods:
        item = dict(p)
        p_cat = " ".join(str(item.get("categoria") or "").split()).upper()
        if cat_target in ("", "TODOS", "TODOS OS PRODUTOS") or p_cat == cat_target:
            item.update(norm)
            updated += 1
        out.append(item)
    if updated > 0:
        _save_produtos_list(out)
    return updated


def validate_produtos_fiscais(itens: list[dict]) -> tuple[bool, list[str]]:
    """Valida todos os itens de uma venda antes de tentar transmitir NFC-e na SEFAZ-RJ."""
    errors: list[str] = []
    all_prods = get_all_produtos(force_reload=False)
    by_id = {p.get("id"): p for p in all_prods if isinstance(p, dict)}
    by_cod = {p.get("codigo"): p for p in all_prods if isinstance(p, dict)}

    for idx, it in enumerate(itens or [], start=1):
        if not isinstance(it, dict):
            continue
        pid = it.get("produto_id") or it.get("id")
        pcod = it.get("codigo")
        prod_ref = by_id.get(pid) or by_cod.get(pcod) or {}
        merged = {**prod_ref, **it}
        nome = str(merged.get("nome_curto") or merged.get("nome") or f"Item {idx}").strip()

        ncm_d = _only_digits_fiscal(merged.get("ncm") or prod_ref.get("ncm") or "")
        cfop_d = _only_digits_fiscal(merged.get("cfop") or prod_ref.get("cfop") or "")
        csosn_d = _only_digits_fiscal(merged.get("csosn") or prod_ref.get("csosn") or "")
        cest_d = _only_digits_fiscal(merged.get("cest") if "cest" in merged else prod_ref.get("cest") or "")

        if len(ncm_d) != 8:
            errors.append(f"{nome}: NCM inválido ({ncm_d or 'vazio'}; informe 8 dígitos).")
        if len(cfop_d) != 4:
            errors.append(f"{nome}: CFOP inválido ({cfop_d or 'vazio'}; informe 4 dígitos).")
        if csosn_d not in ("102", "300", "400", "900"):
            errors.append(f"{nome}: CSOSN '{csosn_d or 'vazio'}' não permitido no MEI (CRT 4). Use 102, 300, 400 ou 900.")
        if cest_d and len(cest_d) != 7:
            errors.append(f"{nome}: CEST inválido ({cest_d}; informe 7 dígitos ou deixe em branco).")

    return (len(errors) == 0, errors)

