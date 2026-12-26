"""
PDV - Ponto de Venda
Repositório e Gerenciador de Vendas com persistência em JSON.
"""

import os
import json
import time
import datetime
from config import get_data_dir

DATA_DIR = get_data_dir()
DB_FILE = os.path.join(DATA_DIR, "vendas.json")
ORCAMENTOS_FILE = os.path.join(DATA_DIR, "orcamentos.json")


def is_orcamento_record(rec: dict) -> bool:
    """Retorna True se o registro representa um Orçamento (não uma venda finalizada)."""
    if not isinstance(rec, dict):
        return False
    raw_st = str(rec.get("status") or "").strip().lower()
    if rec.get("orcamento") or raw_st in ("orçamento", "orcamento"):
        return True
    return any(
        str(pg.get("forma") or "").strip().lower() in ("orçamento", "orcamento")
        for pg in (rec.get("pagamentos") or [])
    )

DEFAULT_VENDAS = []


def _is_legacy_demo_venda(v: dict) -> bool:
    if not isinstance(v, dict):
        return False
    return (
        str(v.get("codigo") or "") == "1795272200022"
        and str(v.get("data_hora") or "") == "21/11/26 11:43"
    )


def load_vendas() -> list[dict]:
    """Carrega a lista de vendas do arquivo JSON."""
    if not os.path.exists(DB_FILE):
        return []
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            vendas = json.load(f)
            if isinstance(vendas, list):
                cleaned = [v for v in vendas if isinstance(v, dict) and not _is_legacy_demo_venda(v)]
                if len(cleaned) != len(vendas):
                    save_vendas(cleaned)
                return cleaned
            return []
    except Exception as e:
        print(f"[vendas_db] Erro ao carregar {DB_FILE}: {e}")
        return []


def save_vendas(vendas: list[dict]):
    """Salva a lista de vendas no arquivo JSON."""
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(vendas, f, ensure_ascii=False, indent=2)
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("vendas")
    except Exception as e:
        print(f"[vendas_db] Erro ao salvar {DB_FILE}: {e}")


def get_ultimas_vendas() -> list[dict]:
    """Retorna todas as vendas registradas."""
    return load_vendas()


def _parse_seq_num(num_val) -> int:
    s = str(num_val or "").strip().upper()
    if s.startswith("ORÇ-"):
        s = s[4:]
    elif s.startswith("ORC-"):
        s = s[4:]
    try:
        return int(s)
    except (ValueError, TypeError):
        return 0


def _next_sequencial_numero(vendas: list[dict] | None = None, orcs: list[dict] | None = None) -> int:
    """Retorna o próximo número sequencial único considerando vendas e orçamentos."""
    v_list = vendas if vendas is not None else load_vendas()
    o_list = orcs if orcs is not None else load_orcamentos()
    maior = max((_parse_seq_num(r.get("numero")) for r in (list(v_list) + list(o_list))), default=0)
    return maior + 1


def add_venda(sale_dict: dict) -> dict:
    """
    Registra uma nova venda finalizada.
    Gera código sequencial de 13 dígitos e número incremental compartilhado com orçamentos.
    """
    vendas = load_vendas()

    req_num = _parse_seq_num(sale_dict.get("numero"))
    used_venda_nums = {_parse_seq_num(v.get("numero")) for v in vendas}
    if req_num > 0 and req_num not in used_venda_nums:
        next_num = req_num
    else:
        next_num = _next_sequencial_numero(vendas=vendas)

    # Gera código da venda (13 dígitos estilo timestamp)
    codigo = sale_dict.get("codigo")
    if not codigo:
        codigo = str(int(time.time() * 1000))

    # Formata data/hora
    data_hora = sale_dict.get("data_hora")
    if not data_hora:
        now = datetime.datetime.now()
        data_hora = now.strftime("%d/%m/%y %H:%M")

    # Formata valor líquido
    valor = sale_dict.get("total_liquido", sale_dict.get("valor", 0.0))
    try:
        valor = float(valor)
    except (ValueError, TypeError):
        valor = 0.0

    cliente = sale_dict.get("cliente")
    if not cliente or str(cliente).strip() == "":
        cliente = "Consumidor Final - Padrão"

    nova_venda = {
        "codigo": str(codigo),
        "data_hora": str(data_hora),
        "cliente": str(cliente),
        "numero": next_num,
        "valor": round(valor, 2),
        "nota_fiscal": sale_dict.get("nota_fiscal", "Pendente"),
        "vendedor": sale_dict.get("vendedor", "Admin"),
        "cpf_nota": sale_dict.get("cpf_nota", ""),
        "itens": list(sale_dict.get("itens", [])),
        "pagamentos": list(sale_dict.get("pagamentos", [])),
    }
    if sale_dict.get("cliente_id") is not None:
        nova_venda["cliente_id"] = sale_dict.get("cliente_id")
    if (
        sale_dict.get("orcamento")
        or str(sale_dict.get("status") or "").strip().lower() in ("orçamento", "orcamento")
        or any(
            str(pg.get("forma") or "").strip().lower() in ("orçamento", "orcamento")
            for pg in nova_venda["pagamentos"]
        )
    ):
        nova_venda["orcamento"] = True
        nova_venda["status"] = "Orçamento"

    # Insere no início (mais recente primeiro)
    vendas.insert(0, nova_venda)
    save_vendas(vendas)
    return nova_venda


def zerar_numeracao():
    """Zera as listas de vendas e orçamentos para reiniciar a contagem a partir de 1."""
    save_vendas([])
    save_orcamentos([])


def cancelar_venda(codigo: str) -> bool:
    """Marca uma venda como cancelada pelo código, mantendo-a na lista."""
    vendas = load_vendas()
    updated = False
    for v in vendas:
        if str(v.get("codigo")) == str(codigo):
            v["status"] = "Cancelada"
            v["cancelada"] = True
            updated = True
            break
    if updated:
        save_vendas(vendas)
    return updated


def emitir_nota_fiscal(codigo: str) -> bool:
    """Atualiza o status da nota fiscal de uma venda para 'Emitida'."""
    vendas = load_vendas()
    updated = False
    for v in vendas:
        if str(v.get("codigo")) == str(codigo):
            v["nota_fiscal"] = "Emitida"
            updated = True
            break
    if updated:
        save_vendas(vendas)
    return updated


# ─────────────────────────────────────────────────────────────────────────────
# Orçamentos (armazenados separados das vendas reais em orcamentos.json)
# ─────────────────────────────────────────────────────────────────────────────

def load_orcamentos() -> list[dict]:
    """Carrega orçamentos de orcamentos.json (e migra legados que estavam em vendas.json)."""
    data = []
    if os.path.exists(ORCAMENTOS_FILE):
        try:
            with open(ORCAMENTOS_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, list):
                    data = loaded
        except Exception as e:
            print(f"[vendas_db] Erro ao carregar {ORCAMENTOS_FILE}: {e}")
            return []

    migrated = False
    existing_cods = {str(o.get("codigo") or "") for o in data if o.get("codigo")}

    # Migra orçamentos antigos que possam estar em vendas.json para orcamentos.json
    vendas = load_vendas()
    vendas_filtradas = []
    for v in vendas:
        if is_orcamento_record(v):
            v_copy = dict(v)
            cod_v = str(v_copy.get("codigo") or "")
            if cod_v and cod_v not in existing_cods:
                existing_cods.add(cod_v)
                data.append(v_copy)
            migrated = True
        else:
            vendas_filtradas.append(v)

    if len(vendas_filtradas) != len(vendas):
        save_vendas(vendas_filtradas)

    if not data:
        return []

    vendas_nums = {_parse_seq_num(v.get("numero")) for v in vendas_filtradas}
    used_nums = {
        int(o.get("numero"))
        for o in data
        if str(o.get("numero") or "").strip().isdigit()
    } | vendas_nums
    for o in data:
        if not str(o.get("numero") or "").strip().isdigit():
            nxt = max(used_nums, default=0) + 1
            used_nums.add(nxt)
            o["numero"] = nxt
            migrated = True

    if migrated:
        save_orcamentos(data)
    return data


def save_orcamentos(orcs: list[dict]):
    """Salva a lista de orçamentos em orcamentos.json."""
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        with open(ORCAMENTOS_FILE, "w", encoding="utf-8") as f:
            json.dump(orcs, f, ensure_ascii=False, indent=2)
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("orcamentos")
    except Exception as e:
        print(f"[vendas_db] Erro ao salvar {ORCAMENTOS_FILE}: {e}")


def get_orcamentos() -> list[dict]:
    """Retorna todos os orçamentos registrados."""
    return load_orcamentos()


def _build_orcamento_record(orc_dict: dict, codigo: str, numero: int) -> dict:
    data_hora = orc_dict.get("data_hora") or datetime.datetime.now().strftime("%d/%m/%y %H:%M")
    valor = orc_dict.get("total_liquido", orc_dict.get("valor", 0.0))
    try:
        valor = float(valor)
    except (ValueError, TypeError):
        valor = 0.0
    cliente = orc_dict.get("cliente")
    if not cliente or str(cliente).strip() == "":
        cliente = "Consumidor Final - Padrão"
    pagamentos = list(orc_dict.get("pagamentos", [])) or [{"forma": "Orçamento", "valor": round(valor, 2)}]
    rec = {
        "codigo": str(codigo),
        "data_hora": str(data_hora),
        "cliente": str(cliente),
        "numero": int(numero),
        "valor": round(valor, 2),
        "vendedor": orc_dict.get("vendedor", "Admin"),
        "cpf_nota": orc_dict.get("cpf_nota", ""),
        "itens": list(orc_dict.get("itens", [])),
        "pagamentos": pagamentos,
        "orcamento": True,
        "status": "Orçamento",
    }
    if orc_dict.get("cliente_id") is not None:
        rec["cliente_id"] = orc_dict.get("cliente_id")
    return rec


def add_orcamento(orc_dict: dict) -> dict:
    """Registra um novo orçamento em orcamentos.json seguindo o número sequencial das vendas."""
    orcs = load_orcamentos()
    next_num = _next_sequencial_numero(orcs=orcs)
    codigo = str(orc_dict.get("codigo") or int(time.time() * 1000))
    novo = _build_orcamento_record(orc_dict, codigo=codigo, numero=next_num)
    orcs.insert(0, novo)
    save_orcamentos(orcs)
    return novo


def update_orcamento(codigo: str, orc_dict: dict, fallback_numero=None) -> dict | None:
    """Atualiza um orçamento existente (itens, valores, cliente) preservando seu código e número."""
    cod_s = str(codigo or "").strip()
    fb_seq = _parse_seq_num(fallback_numero)
    orcs = load_orcamentos()

    target_idx = None
    if cod_s:
        for idx, o in enumerate(orcs):
            if str(o.get("codigo") or "").strip() == cod_s:
                target_idx = idx
                break
    if target_idx is None and fb_seq > 0:
        for idx, o in enumerate(orcs):
            if _parse_seq_num(o.get("numero")) == fb_seq:
                target_idx = idx
                break

    if target_idx is None:
        return None

    orig = orcs[target_idx]
    keep_cod = str(orig.get("codigo") or cod_s)
    keep_seq = _parse_seq_num(orig.get("numero")) or fb_seq or _next_sequencial_numero(orcs=orcs)
    atual = _build_orcamento_record(orc_dict, codigo=keep_cod, numero=keep_seq)
    orcs[target_idx] = atual
    save_orcamentos(orcs)
    return atual


def delete_orcamento(codigo: str) -> bool:
    """Remove um orçamento (usado ao convertê-lo em venda real)."""
    cod_s = str(codigo or "")
    orcs = load_orcamentos()
    kept = [o for o in orcs if str(o.get("codigo")) != cod_s]
    removed = len(kept) != len(orcs)
    if removed:
        save_orcamentos(kept)
    # Remove também caso exista registro legado marcado como orçamento em vendas.json
    vendas = load_vendas()
    kept_v = [v for v in vendas if not (str(v.get("codigo")) == cod_s and is_orcamento_record(v))]
    if len(kept_v) != len(vendas):
        save_vendas(kept_v)
        removed = True
    return removed


def cancelar_orcamento(codigo: str) -> bool:
    """Marca um orçamento como cancelado em orcamentos.json."""
    cod_s = str(codigo or "")
    orcs = load_orcamentos()
    for o in orcs:
        if str(o.get("codigo")) == cod_s:
            o["status"] = "Cancelada"
            o["cancelada"] = True
            save_orcamentos(orcs)
            return True
    return cancelar_venda(cod_s)


def get_ultimas_vendas_e_orcamentos() -> list[dict]:
    """Retorna vendas reais e orçamentos ordenados do mais recente para o mais antigo."""
    combinado = list(load_vendas()) + list(load_orcamentos())

    def _sort_key(rec: dict):
        s_dt = str(rec.get("data_hora") or "").strip()
        dt_val = datetime.datetime.min
        for fmt in ("%d/%m/%y %H:%M", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%d/%m/%y"):
            try:
                dt_val = datetime.datetime.strptime(s_dt, fmt)
                break
            except Exception:
                pass
        try:
            cod_num = int(str(rec.get("codigo") or "0"))
        except Exception:
            cod_num = 0
        return (dt_val, cod_num)

    combinado.sort(key=_sort_key, reverse=True)
    return combinado

