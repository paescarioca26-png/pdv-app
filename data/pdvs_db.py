"""
PDV - Ponto de Venda
Gerenciador e Repositório de PDVs (Caixas / Terminais) com persistência em JSON.
"""

import datetime
import json
import os
import re
from config import get_data_dir

DATA_DIR = get_data_dir()
PDVS_FILE = os.path.join(DATA_DIR, "pdvs.json")
ABERTURA_FILE = os.path.join(DATA_DIR, "abertura_caixa.json")
CAIXA_CFG_FILE = os.path.join(DATA_DIR, "caixa_config.json")

DEFAULT_PDVS = [
    {
        "id": 1,
        "nome": "Manha",
        "codigo": "PDV-01",
        "descricao": "Caixa principal do balcão",
        "ativo": True,
        "criado_em": "01/01/2026 08:00",
    },
    {
        "id": 2,
        "nome": "Tarde",
        "codigo": "PDV-02",
        "descricao": "Caixa secundário",
        "ativo": True,
        "criado_em": "01/01/2026 08:00",
    },
]

_memory_pdvs: list[dict] | None = None


def _normalize_pdv(row: dict, idx_fallback: int = 1) -> dict:
    r = dict(row or {})
    pid = r.get("id")
    if pid is None or not str(pid).isdigit():
        pid = idx_fallback
    pid = int(pid)
    nome = str(r.get("nome") or f"PDV {pid}").strip()
    cod = str(r.get("codigo") or "").strip() or f"PDV-{pid:02d}"
    return {
        "id": pid,
        "nome": nome,
        "codigo": cod,
        "descricao": str(r.get("descricao") or "").strip(),
        "ativo": bool(r.get("ativo", True)),
        "criado_em": str(r.get("criado_em") or "").strip(),
    }


def _seed_from_legacy_or_defaults() -> list[dict]:
    if os.path.exists(CAIXA_CFG_FILE):
        try:
            with open(CAIXA_CFG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                items = []
                for idx, d in enumerate(data, start=1):
                    if isinstance(d, dict) and d.get("nome"):
                        items.append(_normalize_pdv({"id": idx, **d}, idx))
                if items:
                    return items
            elif isinstance(data, dict) and data.get("nome"):
                return [_normalize_pdv({"id": 1, "nome": data["nome"]}, 1)]
        except Exception:
            pass
    return [_normalize_pdv(d, i + 1) for i, d in enumerate(DEFAULT_PDVS)]


def get_all_pdvs(force_reload: bool = False) -> list[dict]:
    """Retorna todos os PDVs cadastrados."""
    global _memory_pdvs
    if _memory_pdvs is not None and not force_reload:
        return list(_memory_pdvs)

    if os.path.exists(PDVS_FILE):
        try:
            with open(PDVS_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
                if isinstance(raw, list) and raw:
                    _memory_pdvs = [_normalize_pdv(x, i + 1) for i, x in enumerate(raw) if isinstance(x, dict)]
                    return list(_memory_pdvs)
        except Exception:
            pass

    _memory_pdvs = _seed_from_legacy_or_defaults()
    _persist(_memory_pdvs)
    return list(_memory_pdvs)


def get_active_pdvs(force_reload: bool = False) -> list[dict]:
    """Retorna apenas os PDVs ativos para Abertura de Caixa e sessão."""
    all_p = get_all_pdvs(force_reload=force_reload)
    active = [p for p in all_p if p.get("ativo", True) is not False]
    return active or all_p


def get_pdv_by_id(pdv_id) -> dict | None:
    for p in get_all_pdvs():
        if p.get("id") == pdv_id:
            return p
    return None


def get_current_session_pdv_name() -> str:
    """Retorna o nome do PDV da sessão atual (abertura_caixa.json) ou do 1o PDV ativo."""
    if os.path.exists(ABERTURA_FILE):
        try:
            with open(ABERTURA_FILE, "r", encoding="utf-8") as f:
                ab = json.load(f)
                if isinstance(ab, list) and ab:
                    ab = ab[-1]
                if isinstance(ab, dict) and str(ab.get("caixa") or "").strip():
                    return str(ab["caixa"]).strip()
        except Exception:
            pass
    act = get_active_pdvs()
    return str(act[0]["nome"]) if act else "Manha"


def set_current_session_pdv_name(novo_nome: str) -> bool:
    """Atualiza o nome do PDV gravado na sessão atual (abertura_caixa.json)."""
    nome = str(novo_nome or "").strip()
    if not nome:
        return False
    try:
        data = {}
        if os.path.exists(ABERTURA_FILE):
            with open(ABERTURA_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
                elif isinstance(loaded, list) and loaded and isinstance(loaded[-1], dict):
                    data = loaded[-1]
        if not data:
            now = datetime.datetime.now()
            data = {
                "data": now.strftime("%d/%m/%Y"),
                "hora": now.strftime("%H:%M:%S"),
                "caixa": nome,
                "usuario": "administrador",
                "status": "aberto",
            }
        else:
            data["caixa"] = nome
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(ABERTURA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def _sync_abertura_on_rename(old_nome: str, new_nome: str):
    if not old_nome or not new_nome or old_nome == new_nome:
        return
    if not os.path.exists(ABERTURA_FILE):
        return
    try:
        with open(ABERTURA_FILE, "r", encoding="utf-8") as f:
            ab = json.load(f)
        changed = False
        if isinstance(ab, dict) and str(ab.get("caixa") or "").strip() == old_nome:
            ab["caixa"] = new_nome
            changed = True
        elif isinstance(ab, list) and ab and isinstance(ab[-1], dict) and str(ab[-1].get("caixa") or "").strip() == old_nome:
            ab[-1]["caixa"] = new_nome
            changed = True
        if changed:
            with open(ABERTURA_FILE, "w", encoding="utf-8") as f:
                json.dump(ab, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def save_pdv(pdv_data: dict) -> dict:
    """Insere ou atualiza um PDV."""
    global _memory_pdvs
    pdvs = get_all_pdvs()
    now_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")

    pid = pdv_data.get("id")
    if pid is not None:
        for idx, p in enumerate(pdvs):
            if p.get("id") == pid:
                old_nome = str(p.get("nome") or "").strip()
                merged = _normalize_pdv({**p, **pdv_data}, idx + 1)
                if not merged.get("criado_em"):
                    merged["criado_em"] = now_str
                pdvs[idx] = merged
                _memory_pdvs = pdvs
                _persist(pdvs)
                _sync_abertura_on_rename(old_nome, merged["nome"])
                return merged

    valid_ids = [int(p["id"]) for p in pdvs if p.get("id") is not None and str(p.get("id")).isdigit()]
    new_id = max(valid_ids, default=0) + 1
    new_pdv = _normalize_pdv(
        {
            "criado_em": now_str,
            **pdv_data,
            "id": new_id,
        },
        new_id,
    )
    pdvs.append(new_pdv)
    _memory_pdvs = pdvs
    _persist(pdvs)
    return new_pdv


def is_protected_pdv(pdv: dict) -> bool:
    """Protege o PDV principal (id == 1) ou o último PDV cadastrado."""
    if not isinstance(pdv, dict):
        return True
    if pdv.get("id") == 1:
        return True
    return len(get_all_pdvs()) <= 1


def delete_pdv(pdv_id) -> bool:
    """Remove um PDV pelo ID (protegendo id == 1 e o último PDV restante)."""
    global _memory_pdvs
    pdvs = get_all_pdvs()
    target = next((p for p in pdvs if p.get("id") == pdv_id), None)
    if target is None or is_protected_pdv(target):
        return False
    _memory_pdvs = [p for p in pdvs if p.get("id") != pdv_id]
    _persist(_memory_pdvs)
    return True


def _persist(pdvs: list[dict]):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(PDVS_FILE, "w", encoding="utf-8") as f:
            json.dump(pdvs, f, ensure_ascii=False, indent=2)
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("pdvs")
    except Exception:
        pass
