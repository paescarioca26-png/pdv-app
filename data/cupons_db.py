"""
PDV - Ponto de Venda
Gerenciador e Repositório de Cupons de Desconto com persistência em JSON.
"""

import json
import os
import unicodedata
from config import get_data_dir

DATA_DIR = get_data_dir()
DB_FILE = os.path.join(DATA_DIR, "cupons.json")
REGRAS_FILE = os.path.join(DATA_DIR, "cupons_regras.json")
VENDAS_DB_FILE = os.path.join(DATA_DIR, "vendas.json")

DEFAULT_REGRAS = [
    {
        "id": "regra_sem_atraso",
        "nome": "Cliente sem pedido em atraso",
        "sub": "Critério",
    }
]

DEFAULT_CUPONS = []

_memory_cupons = None
_memory_regras = None
_sales_agg_cache = {"mtime": None, "data": {}}


def _norm_cup_txt(s: str) -> str:
    txt = " ".join(str(s or "").split())
    if not txt:
        return ""
    return "".join(
        ch for ch in unicodedata.normalize("NFD", txt)
        if unicodedata.category(ch) != "Mn"
    ).lower()


def _compute_cupom_sales_aggregates(force: bool = False) -> dict[str, dict]:
    """Agrega usos, desconto real e faturamento por código de cupom a partir de vendas.json."""
    global _sales_agg_cache
    mtime = None
    if os.path.exists(VENDAS_DB_FILE):
        try:
            mtime = os.path.getmtime(VENDAS_DB_FILE)
        except Exception:
            mtime = None
    if not force and _sales_agg_cache.get("mtime") == mtime and mtime is not None:
        return _sales_agg_cache.get("data") or {}

    agg: dict[str, dict] = {}
    if os.path.exists(VENDAS_DB_FILE):
        try:
            from data.vendas_db import load_vendas, is_orcamento_record
            vendas = load_vendas() or []
        except Exception:
            vendas = []

        # Processa em ordem cronológica (vendas mais antigas primeiro) para série histórica real
        for v in reversed(vendas):
            if not isinstance(v, dict):
                continue
            st = str(v.get("status") or "").strip().lower()
            if v.get("cancelada") or st.startswith("cancel") or is_orcamento_record(v):
                continue
            sale_tot = max(0.0, float(v.get("valor") or 0.0))
            sale_cupons: dict[str, dict] = {}

            for it in (v.get("itens") or []):
                if not isinstance(it, dict):
                    continue
                desc_it = max(0.0, float(it.get("desconto") or 0.0))
                if desc_it <= 0.0:
                    continue
                rule = it.get("_disc_rule")
                code_raw = ""
                if isinstance(rule, dict):
                    code_raw = str(rule.get("nome") or "").strip()
                if not code_raw:
                    code_raw = str(it.get("cupom_codigo") or "").strip()
                ckey = _norm_cup_txt(code_raw)
                if not ckey:
                    continue
                entry = sale_cupons.setdefault(ckey, {"desc": 0.0, "prods": {}})
                entry["desc"] += desc_it
                p_name = str(it.get("nome_curto") or it.get("nome") or f"Item {it.get('id') or ''}").strip()
                p_tot = max(0.0, float(it.get("total") or 0.0))
                entry["prods"][p_name] = entry["prods"].get(p_name, 0.0) + p_tot

            for ckey, sdata in sale_cupons.items():
                if sdata["desc"] <= 0.0:
                    continue
                bucket = agg.setdefault(ckey, {
                    "usos": 0,
                    "descontado": 0.0,
                    "fat_liq": 0.0,
                    "pedidos_valores": [],
                    "produtos": {},
                })
                bucket["usos"] += 1
                bucket["descontado"] = round(bucket["descontado"] + sdata["desc"], 2)
                order_val = sale_tot if sale_tot > 0 else round(sum(sdata["prods"].values()), 2)
                bucket["fat_liq"] = round(bucket["fat_liq"] + order_val, 2)
                bucket["pedidos_valores"].append(round(order_val, 2))
                for pn, pv in sdata["prods"].items():
                    bucket["produtos"][pn] = round(bucket["produtos"].get(pn, 0.0) + pv, 2)

    _sales_agg_cache = {"mtime": mtime, "data": agg}
    return agg


def _apply_sales_stats_to_cupom(cup: dict, agg_map: dict[str, dict]) -> dict:
    """Atualiza campos de uso/desconto do cupom com os totais reais das vendas."""
    out = dict(cup)
    ckey = _norm_cup_txt(out.get("codigo"))
    dkey = _norm_cup_txt(out.get("descricao"))
    st = agg_map.get(ckey) or (agg_map.get(dkey) if dkey else None)
    if st is not None:
        out["usos"] = int(st.get("usos") or 0)
        out["descontado"] = round(float(st.get("descontado") or 0.0), 2)
    elif os.path.exists(VENDAS_DB_FILE):
        out["usos"] = 0
        out["descontado"] = 0.0
    return out


def get_cupom_sales_details(cupom: dict) -> dict:
    """Retorna estatísticas reais de vendas para a tela Acompanhar Cupom."""
    agg = _compute_cupom_sales_aggregates(force=False)
    ckey = _norm_cup_txt((cupom or {}).get("codigo"))
    dkey = _norm_cup_txt((cupom or {}).get("descricao"))
    st = agg.get(ckey) or (agg.get(dkey) if dkey else None) or {}
    usos = int(st.get("usos") or 0)
    desc = round(float(st.get("descontado") or 0.0), 2)
    fat_liq = round(float(st.get("fat_liq") or 0.0), 2)
    return {
        "usos": usos,
        "descontado": desc,
        "fat_liq": fat_liq,
        "venda_bruta": round(fat_liq + desc, 2),
        "pedidos_valores": list(st.get("pedidos_valores") or []),
        "produtos": dict(st.get("produtos") or {}),
    }


def sync_cupons_usage_from_vendas() -> list[dict]:
    """Recalcula usos e valor descontado de cada cupom a partir das vendas e persiste em cupons.json."""
    cupons = get_all_cupons(force_reload=True)
    agg = _compute_cupom_sales_aggregates(force=True)
    changed = False
    updated_list = []
    for c in cupons:
        merged = _apply_sales_stats_to_cupom(c, agg)
        if merged.get("usos") != c.get("usos") or abs(float(merged.get("descontado") or 0.0) - float(c.get("descontado") or 0.0)) > 0.005:
            changed = True
        updated_list.append(merged)
    if changed and os.path.exists(DB_FILE):
        _save_list(updated_list)
    return [dict(c) for c in updated_list]


def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def _normalize_cupom(raw: dict) -> dict:
    item = dict(raw or {})
    cat = " ".join(str(item.get("categoria") or "").split()) or "Geral"
    cli = " ".join(str(item.get("cliente_especifico") or "").split())
    if cli and "espec" not in cat.lower():
        cat = f"Cliente específico ({cli})"
    validade = " ".join(str(item.get("validade") or "").split()) or "7 dias (a partir de agora)"
    regras = [str(r).strip() for r in (item.get("regras") or []) if str(r).strip()]
    part_modo = "especificos" if item.get("participacao_produtos") == "especificos" else "todos"
    prod_ids = [p for p in (item.get("produtos_ids") or []) if p is not None and str(p).strip()]
    return {
        "id": item.get("id"),
        "codigo": str(item.get("codigo") or "").strip().upper(),
        "categoria": cat,
        "cliente_especifico": cli,
        "tipo": item.get("tipo") if item.get("tipo") in ("Percentual (%)", "Valor Fixo (R$)") else "Percentual (%)",
        "valor": round(max(0.0, float(item.get("valor") or 0.0)), 2),
        "validade": validade,
        "usos": max(0, int(item.get("usos") or 0)),
        "descontado": round(max(0.0, float(item.get("descontado") or 0.0)), 2),
        "ativo": bool(item.get("ativo", True)),
        "regras": regras,
        "participacao_produtos": part_modo,
        "produtos_ids": prod_ids,
        "descricao": str(item.get("descricao") or "").strip(),
        "campanha": str(item.get("campanha") or "").strip(),
        "cliente_indicado": " ".join(str(item.get("cliente_indicado") or "").split()),
        "modo_ativacao": str(item.get("modo_ativacao") or "").strip(),
        "prazo_regra_dias": str(item.get("prazo_regra_dias") or "").strip(),
        "validade_dias": str(item.get("validade_dias") or "").strip(),
    }


def get_all_cupons(force_reload: bool = False) -> list[dict]:
    """Retorna todos os cupons de desconto cadastrados."""
    global _memory_cupons
    if _memory_cupons is not None and not force_reload:
        return [dict(c) for c in _memory_cupons]

    loaded = None
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    loaded = [_normalize_cupom(c) for c in data if isinstance(c, dict) and str(c.get("codigo") or "").strip()]
        except Exception:
            loaded = None

    if loaded is None:
        loaded = [_normalize_cupom(c) for c in DEFAULT_CUPONS]
        try:
            _save_list(loaded)
        except Exception:
            pass

    _memory_cupons = loaded
    agg = _compute_cupom_sales_aggregates(force=force_reload)
    return [_apply_sales_stats_to_cupom(c, agg) for c in _memory_cupons]


def _save_list(cupons: list[dict]):
    global _memory_cupons
    _ensure_data_dir()
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(cupons, f, ensure_ascii=False, indent=2)
    _memory_cupons = cupons
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("cupons")
    except Exception:
        pass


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
    cli = " ".join(str(cupom_data.get("cliente_especifico") or "").split())
    cat_raw = " ".join(str(cupom_data.get("categoria") or "").split()) or "Geral"
    if cli:
        categoria = f"Cliente específico ({cli})"
    elif cat_raw.lower().startswith("cliente espec") and "(" in cat_raw:
        categoria = cat_raw
    else:
        categoria = cat_raw
    validade = " ".join(str(cupom_data.get("validade") or "").split()) or "7 dias (a partir de agora)"

    if cid:
        for idx, c in enumerate(cupons):
            if c.get("id") == cid:
                usos = int(cupom_data["usos"]) if "usos" in cupom_data else int(c.get("usos") or 0)
                descontado = float(cupom_data["descontado"]) if "descontado" in cupom_data else float(c.get("descontado") or 0.0)
                updated = _normalize_cupom({
                    "id": cid,
                    "codigo": codigo,
                    "categoria": categoria,
                    "cliente_especifico": cli or c.get("cliente_especifico", ""),
                    "tipo": tipo,
                    "valor": round(valor, 2),
                    "validade": validade,
                    "usos": max(0, usos),
                    "descontado": round(max(0.0, descontado), 2),
                    "ativo": ativo,
                    "regras": cupom_data.get("regras", c.get("regras", [])),
                    "participacao_produtos": cupom_data.get("participacao_produtos", c.get("participacao_produtos", "todos")),
                    "produtos_ids": cupom_data.get("produtos_ids", c.get("produtos_ids", [])),
                    "descricao": descricao,
                    "campanha": cupom_data.get("campanha", c.get("campanha", "")),
                    "cliente_indicado": cupom_data.get("cliente_indicado", c.get("cliente_indicado", "")),
                    "modo_ativacao": cupom_data.get("modo_ativacao", c.get("modo_ativacao", "")),
                    "prazo_regra_dias": cupom_data.get("prazo_regra_dias", c.get("prazo_regra_dias", "")),
                    "validade_dias": cupom_data.get("validade_dias", c.get("validade_dias", "")),
                })
                if not cli and "cliente_especifico" in cupom_data:
                    updated["cliente_especifico"] = ""
                    updated["categoria"] = cat_raw or "Geral"
                cupons[idx] = updated
                _save_list(cupons)
                return dict(updated)

    max_id = max([int(c.get("id") or 0) for c in cupons] or [0])
    new_item = _normalize_cupom({
        "id": max_id + 1,
        "codigo": codigo,
        "categoria": categoria,
        "cliente_especifico": cli,
        "tipo": tipo,
        "valor": round(valor, 2),
        "validade": validade,
        "usos": max(0, int(cupom_data.get("usos") or 0)),
        "descontado": round(max(0.0, float(cupom_data.get("descontado") or 0.0)), 2),
        "ativo": ativo,
        "regras": cupom_data.get("regras", []),
        "participacao_produtos": cupom_data.get("participacao_produtos", "todos"),
        "produtos_ids": cupom_data.get("produtos_ids", []),
        "descricao": descricao,
        "campanha": cupom_data.get("campanha", ""),
        "cliente_indicado": cupom_data.get("cliente_indicado", ""),
        "modo_ativacao": cupom_data.get("modo_ativacao", ""),
        "prazo_regra_dias": cupom_data.get("prazo_regra_dias", ""),
        "validade_dias": cupom_data.get("validade_dias", ""),
    })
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


def _save_regras_list(regras: list[dict]):
    global _memory_regras
    _ensure_data_dir()
    with open(REGRAS_FILE, "w", encoding="utf-8") as f:
        json.dump(regras, f, ensure_ascii=False, indent=2)
    _memory_regras = regras
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("cupons_regras")
    except Exception:
        pass


def get_all_cupom_regras(force_reload: bool = False) -> list[dict]:
    """Retorna as regras configuráveis disponíveis para cupons gerais."""
    global _memory_regras
    if _memory_regras is not None and not force_reload:
        return [dict(r) for r in _memory_regras]
    loaded = None
    if os.path.exists(REGRAS_FILE):
        try:
            with open(REGRAS_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, list):
                loaded = [
                    {
                        "id": str(r.get("id") or f"regra_{i + 1}"),
                        "nome": " ".join(str(r.get("nome") or "").split()),
                        "sub": " ".join(str(r.get("sub") or "").split()) or "Critério",
                    }
                    for i, r in enumerate(raw)
                    if isinstance(r, dict) and str(r.get("nome") or "").strip()
                ]
        except Exception:
            loaded = None
    if loaded is None:
        loaded = [dict(r) for r in DEFAULT_REGRAS]
        try:
            _save_regras_list(loaded)
        except Exception:
            pass
    _memory_regras = loaded
    return [dict(r) for r in _memory_regras]


def add_cupom_regra(nome: str, sub: str = "Critério") -> dict:
    """Adiciona uma nova regra de cupom geral."""
    regras = get_all_cupom_regras(force_reload=True)
    clean = " ".join(str(nome or "").split())
    if not clean:
        raise ValueError("Informe o nome da regra.")
    existing = {str(r.get("id") or "") for r in regras}
    rid = f"regra_{len(regras) + 1}"
    n = len(regras) + 2
    while rid in existing:
        rid = f"regra_{n}"
        n += 1
    item = {"id": rid, "nome": clean, "sub": " ".join(str(sub or "").split()) or "Critério"}
    regras.append(item)
    _save_regras_list(regras)
    return dict(item)


def delete_cupom_regra(regra_id: str) -> bool:
    """Remove uma regra de cupom geral pelo id."""
    regras = get_all_cupom_regras(force_reload=True)
    new_list = [r for r in regras if r.get("id") != regra_id]
    if len(new_list) == len(regras):
        return False
    _save_regras_list(new_list)
    return True


def _extract_cupom_cliente_alvo(cup: dict) -> str:
    cli = " ".join(str((cup or {}).get("cliente_especifico") or "").split())
    if cli:
        return cli
    cat = str((cup or {}).get("categoria") or "").strip()
    if "espec" in cat.lower() and "(" in cat and ")" in cat:
        return " ".join(cat.split("(", 1)[1].rsplit(")", 1)[0].split())
    return ""


def cupom_matches_cliente(cup: dict, cliente_nome: str) -> bool:
    """Verifica se o cupom é geral ou pertence especificamente ao cliente informado."""
    if not isinstance(cup, dict):
        return False
    alvo = _norm_cup_txt(_extract_cupom_cliente_alvo(cup))
    if not alvo:
        return True
    cli_n = _norm_cup_txt(cliente_nome)
    return bool(cli_n and cli_n == alvo)


def cupom_applies_to_product(cup: dict, prod_id=None, codigo=None) -> bool:
    """Verifica se o cupom se aplica ao produto informado."""
    if not isinstance(cup, dict):
        return False
    if cup.get("participacao_produtos") != "especificos":
        return True
    item_ids = {str(x).strip() for x in (prod_id, codigo) if x is not None and str(x).strip()}
    if not item_ids:
        return False
    p_ids = {str(p).strip() for p in (cup.get("produtos_ids") or []) if p is not None and str(p).strip()}
    return bool(item_ids & p_ids)


def cupom_is_per_unit(cup: dict) -> bool:
    """Cupons com produtos selecionados aplicam desconto fixo por unidade de cada produto."""
    return isinstance(cup, dict) and cup.get("participacao_produtos") == "especificos"


def calc_cupom_discount_rs(cup: dict, preco_unit: float, quantidade: float = 1.0) -> float:
    """Calcula o desconto em R$ de um cupom considerando quantidade e modo por unidade."""
    if not isinstance(cup, dict):
        return 0.0
    p_u = max(0.0, float(preco_unit or 0.0))
    qtd = max(0.0, float(quantidade or 0.0))
    base = round(p_u * qtd, 2)
    if base <= 0.0:
        return 0.0
    val = max(0.0, float(cup.get("valor") or 0.0))
    if val <= 0.0:
        return 0.0
    tipo_raw = str(cup.get("tipo") or "").lower()
    if "percentual" in tipo_raw or tipo_raw == "pct":
        return round(min(base, base * val / 100.0), 2)
    if cupom_is_per_unit(cup) or bool(cup.get("por_unidade")):
        unit_disc = min(p_u, val)
        return round(min(base, unit_disc * qtd), 2)
    return round(min(base, val), 2)


def get_cliente_auto_cupons(cliente_nome: str) -> list[dict]:
    """Retorna cupons ativos exclusivos do cliente (campanha Outros ou sem regra) para desconto automático."""
    cli_n = _norm_cup_txt(cliente_nome)
    if not cli_n or cli_n == _norm_cup_txt("CONSUMIDOR FINAL - PADRÃO"):
        return []
    out: list[dict] = []
    for cup in get_all_cupons():
        if not isinstance(cup, dict) or not cup.get("ativo", False):
            continue
        alvo = _norm_cup_txt(_extract_cupom_cliente_alvo(cup))
        if not alvo or alvo != cli_n:
            continue
        camp = str(cup.get("campanha") or "").strip().lower()
        modo = str(cup.get("modo_ativacao") or "").strip().lower()
        if camp == "outros" or (modo == "sem_regra" and not cup.get("regras")):
            out.append(cup)
    return out


def get_best_auto_discount_for_product(cliente_nome: str, prod: dict, quantidade: float = 1.0) -> dict | None:
    """Retorna o melhor cupom automático aplicável ao produto para o cliente selecionado."""
    if not isinstance(prod, dict):
        return None
    p_u = max(0.0, float(prod.get("preco") or 0.0))
    if p_u <= 0.0:
        return None
    best = None
    best_unit_disc = 0.0
    for cup in get_cliente_auto_cupons(cliente_nome):
        if not cupom_applies_to_product(cup, prod.get("id"), prod.get("codigo")):
            continue
        d_unit = calc_cupom_discount_rs(cup, p_u, 1.0)
        if d_unit <= 0.0:
            continue
        if d_unit > best_unit_disc:
            best_unit_disc = d_unit
            qtd = max(0.0, float(quantidade or 1.0))
            d_tot = calc_cupom_discount_rs(cup, p_u, qtd)
            tipo_k = "pct" if "percentual" in str(cup.get("tipo") or "").lower() else "rs"
            best = {
                "cupom": cup,
                "nome": str(cup.get("codigo") or cup.get("descricao") or "DESCONTO").strip(),
                "sub": str(cup.get("descricao") or "").strip(),
                "tipo": tipo_k,
                "valor": float(cup.get("valor") or 0.0),
                "por_unidade": cupom_is_per_unit(cup),
                "desconto_unit": d_unit,
                "desconto_total": d_tot,
                "preco_final_unit": round(max(0.0, p_u - d_unit), 2),
                "auto_cliente": True,
            }
    return best


