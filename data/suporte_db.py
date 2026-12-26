"""
PDV - Ponto de Venda
Repositório de Mensagens de Suporte / Ocorrências do Sistema.
Persistência em data/suporte_mensagens.json com fila automática para Firebase.
"""

from __future__ import annotations

import datetime
import json
import os
import unicodedata

from config import get_data_dir

DATA_DIR = get_data_dir()
SUPORTE_FILE = os.path.join(DATA_DIR, "suporte_mensagens.json")

MODULOS_SUPORTE = [
    "PDV / Caixa",
    "Balcão",
    "Últimas vendas",
    "Gaveta / Fechar caixa",
    "Produtos",
    "Clientes",
    "Compras",
    "Cupons",
    "Relatórios",
    "Finanças",
    "Configurações",
    "Nuvem / Firebase",
    "Impressora / Notas",
    "Outros",
]

PRIORIDADES_SUPORTE = ["Baixa", "Média", "Alta", "Urgente"]
STATUS_SUPORTE = ["Aberto", "Em andamento", "Resolvido"]

_memory_suporte: list[dict] | None = None
_sig_suporte = None


def _file_sig(path: str):
    try:
        st = os.stat(path)
        return (int(st.st_mtime_ns), int(st.st_size))
    except Exception:
        return None


def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def _strip_accents(s: str) -> str:
    if not s:
        return ""
    return "".join(c for c in unicodedata.normalize("NFD", str(s)) if unicodedata.category(c) != "Mn").lower()


def _normalize_item(raw: dict) -> dict:
    item = dict(raw)
    st = str(item.get("status") or "Aberto").strip()
    if st not in STATUS_SUPORTE:
        st = "Aberto"
    pr = str(item.get("prioridade") or "Média").strip()
    if pr not in PRIORIDADES_SUPORTE:
        pr = "Média"
    mod = str(item.get("modulo") or "PDV / Caixa").strip() or "PDV / Caixa"
    item["status"] = st
    item["prioridade"] = pr
    item["modulo"] = mod
    item["titulo"] = " ".join(str(item.get("titulo") or "").split())
    item["relator"] = " ".join(str(item.get("relator") or "").split()) or "Operador"
    item["detalhes"] = str(item.get("detalhes") or "").strip()
    item["resolucao"] = str(item.get("resolucao") or "").strip()
    return item


def _persist_suporte(items: list[dict]):
    global _memory_suporte, _sig_suporte
    _ensure_data_dir()
    ordered = [_normalize_item(x) for x in (items or []) if isinstance(x, dict)]
    with open(SUPORTE_FILE, "w", encoding="utf-8") as f:
        json.dump(ordered, f, ensure_ascii=False, indent=2)
    _memory_suporte = ordered
    _sig_suporte = _file_sig(SUPORTE_FILE)
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("suporte_mensagens")
    except Exception:
        pass


def get_all_mensagens(force_reload: bool = False) -> list[dict]:
    """Retorna todas as mensagens de suporte ordenadas da mais recente para a mais antiga."""
    global _memory_suporte, _sig_suporte
    cur_sig = _file_sig(SUPORTE_FILE) if os.path.exists(SUPORTE_FILE) else None
    if _memory_suporte is None or (force_reload and cur_sig != _sig_suporte):
        loaded: list[dict] = []
        if os.path.exists(SUPORTE_FILE):
            try:
                with open(SUPORTE_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, list):
                    loaded = [_normalize_item(x) for x in raw if isinstance(x, dict)]
            except Exception:
                loaded = []
        _memory_suporte = loaded
        _sig_suporte = cur_sig
    return [dict(x) for x in reversed(_memory_suporte)]


def add_mensagem_suporte(
    titulo: str,
    modulo: str = "PDV / Caixa",
    prioridade: str = "Média",
    relator: str = "",
    detalhes: str = "",
) -> dict:
    """Registra uma nova mensagem de suporte na fila."""
    tit = " ".join(str(titulo or "").split())
    det = str(detalhes or "").strip()
    if not tit:
        raise ValueError("Informe o título do problema.")
    if not det:
        raise ValueError("Informe a mensagem / detalhes do problema.")

    items = list(reversed(get_all_mensagens(force_reload=True)))
    next_id = max([int(x.get("id") or 0) for x in items if str(x.get("id") or "").isdigit()] or [0]) + 1
    now_str = datetime.datetime.now().strftime("%d/%m/%Y, %H:%M")

    rec = _normalize_item({
        "id": next_id,
        "titulo": tit,
        "modulo": str(modulo or "PDV / Caixa").strip() or "PDV / Caixa",
        "prioridade": str(prioridade or "Média").strip() or "Média",
        "relator": " ".join(str(relator or "").split()) or "Operador",
        "detalhes": det,
        "status": "Aberto",
        "resolucao": "",
        "resolvido_em": "",
        "data_hora": now_str,
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
    })
    items.append(rec)
    _persist_suporte(items)
    return dict(rec)


def update_mensagem_status(msg_id: int, novo_status: str) -> dict | None:
    """Atualiza o status de uma mensagem de suporte."""
    st = str(novo_status or "Aberto").strip()
    if st not in STATUS_SUPORTE:
        st = "Aberto"
    items = list(reversed(get_all_mensagens(force_reload=True)))
    updated = None
    for idx, cur in enumerate(items):
        if str(cur.get("id") or "") == str(msg_id):
            row = dict(cur)
            row["status"] = st
            if st == "Resolvido" and not row.get("resolvido_em"):
                row["resolvido_em"] = datetime.datetime.now().strftime("%d/%m/%Y, %H:%M")
            elif st != "Resolvido":
                row["resolvido_em"] = ""
            items[idx] = _normalize_item(row)
            updated = dict(items[idx])
            break
    if updated is not None:
        _persist_suporte(items)
    return updated


def registrar_resolucao_suporte(msg_id: int, resolucao: str, marcar_resolvido: bool = True) -> dict | None:
    """Registra o texto de resolução técnica para uma mensagem e opcionalmente marca como Resolvido."""
    res_txt = str(resolucao or "").strip()
    items = list(reversed(get_all_mensagens(force_reload=True)))
    updated = None
    for idx, cur in enumerate(items):
        if str(cur.get("id") or "") == str(msg_id):
            row = dict(cur)
            row["resolucao"] = res_txt
            if marcar_resolvido:
                row["status"] = "Resolvido"
                row["resolvido_em"] = datetime.datetime.now().strftime("%d/%m/%Y, %H:%M")
            items[idx] = _normalize_item(row)
            updated = dict(items[idx])
            break
    if updated is not None:
        _persist_suporte(items)
    return updated


def delete_mensagem_suporte(msg_id: int) -> bool:
    """Exclui uma mensagem de suporte pelo ID."""
    items = list(reversed(get_all_mensagens(force_reload=True)))
    kept = [x for x in items if str(x.get("id") or "") != str(msg_id)]
    if len(kept) == len(items):
        return False
    _persist_suporte(kept)
    return True


def limpar_resolvidos_suporte() -> int:
    """Remove todas as mensagens marcadas como 'Resolvido'. Retorna quantidade removida."""
    items = list(reversed(get_all_mensagens(force_reload=True)))
    kept = [x for x in items if str(x.get("status") or "") != "Resolvido"]
    removed = len(items) - len(kept)
    if removed > 0:
        _persist_suporte(kept)
    return removed


def exportar_suporte_json(dest_path: str) -> int:
    """Exporta as mensagens de suporte para um arquivo JSON escolhido pelo usuário."""
    items = get_all_mensagens(force_reload=True)
    with open(dest_path, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    return len(items)
