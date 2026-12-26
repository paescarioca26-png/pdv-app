"""
PDV - Ponto de Venda
Repositório de Histórico de Login (acessos, tentativas inválidas e encerramentos de sessão).
"""

import datetime
import json
import os
import socket
from config import get_data_dir

DATA_DIR = get_data_dir()
HISTORY_FILE = os.path.join(DATA_DIR, "login_history.json")

_memory_history: list[dict] | None = None


def _normalize_entry(row: dict) -> dict:
    r = dict(row or {})
    r["id"] = int(r.get("id") or 0)
    r["usuario_id"] = r.get("usuario_id")
    r["usuario_nome"] = str(r.get("usuario_nome") or "Usuário").strip()
    r["usuario_login"] = str(r.get("usuario_login") or "").strip()
    r["perfil"] = str(r.get("perfil") or "Operador").strip()
    r["status"] = str(r.get("status") or "Sucesso").strip()
    r["origem"] = str(r.get("origem") or "Tela de Login").strip()
    r["observacao"] = str(r.get("observacao") or "").strip()
    r["maquina"] = str(r.get("maquina") or "").strip()
    dt_hr = str(r.get("data_hora") or "").strip()
    iso_d = str(r.get("iso_date") or "").strip()
    if not dt_hr:
        now = datetime.datetime.now()
        dt_hr = now.strftime("%d/%m/%Y %H:%M:%S")
        iso_d = now.strftime("%Y-%m-%d")
    elif not iso_d:
        try:
            iso_d = datetime.datetime.strptime(dt_hr[:10], "%d/%m/%Y").strftime("%Y-%m-%d")
        except Exception:
            iso_d = datetime.date.today().strftime("%Y-%m-%d")
    r["data_hora"] = dt_hr
    r["iso_date"] = iso_d
    return r


def get_all_login_history(force_reload: bool = False) -> list[dict]:
    """Retorna todos os registros de login ordenados do mais recente ao mais antigo."""
    global _memory_history
    if _memory_history is not None and not force_reload:
        return list(_memory_history)

    loaded = []
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
                if isinstance(raw, list):
                    loaded = [_normalize_entry(x) for x in raw if isinstance(x, dict)]
        except Exception:
            loaded = []

    loaded.sort(key=lambda r: (r.get("iso_date", ""), r.get("data_hora", "")[11:], r.get("id", 0)), reverse=True)
    _memory_history = loaded
    return list(_memory_history)


def get_user_login_history(usuario_nome: str, usuario_id=None, limit: int = 8) -> list[dict]:
    """Retorna os últimos eventos de login de um usuário específico."""
    target = str(usuario_nome or "").strip().lower()
    rows = []
    for r in get_all_login_history():
        if usuario_id is not None and r.get("usuario_id") == usuario_id:
            rows.append(r)
        elif target and str(r.get("usuario_nome") or "").strip().lower() == target:
            rows.append(r)
        if len(rows) >= limit:
            break
    return rows


def record_login_event(
    usuario_nome: str,
    status: str = "Sucesso",
    usuario_id=None,
    usuario_login: str = "",
    perfil: str = "",
    origem: str = "Tela de Login",
    observacao: str = "",
) -> dict:
    """Registra um evento de acesso no histórico de login e persiste em JSON."""
    global _memory_history
    rows = get_all_login_history()
    now = datetime.datetime.now()
    next_id = max((int(r.get("id") or 0) for r in rows), default=0) + 1

    try:
        host = socket.gethostname()
    except Exception:
        host = "PDV Local"

    if not perfil or usuario_id is None or not usuario_login:
        try:
            from data.vendedores_db import get_vendedor_by_nome
            u = get_vendedor_by_nome(usuario_nome)
            if u is not None:
                usuario_id = u.get("id") if usuario_id is None else usuario_id
                perfil = perfil or str(u.get("perfil") or "Operador")
                usuario_login = usuario_login or str(u.get("usuario") or "")
        except Exception:
            pass

    entry = _normalize_entry({
        "id": next_id,
        "usuario_id": usuario_id,
        "usuario_nome": str(usuario_nome or "Admin").strip(),
        "usuario_login": usuario_login,
        "perfil": perfil or "Operador",
        "data_hora": now.strftime("%d/%m/%Y %H:%M:%S"),
        "iso_date": now.strftime("%Y-%m-%d"),
        "status": status,
        "origem": origem,
        "observacao": observacao,
        "maquina": host,
    })
    rows.insert(0, entry)
    if len(rows) > 2000:
        rows = rows[:2000]
    _memory_history = rows
    _persist(rows)
    return entry


def delete_login_event(entry_id: int) -> bool:
    """Remove um evento pelo ID (usado principalmente para limpeza de testes)."""
    global _memory_history
    rows = get_all_login_history()
    new_rows = [r for r in rows if r.get("id") != entry_id]
    if len(new_rows) == len(rows):
        return False
    _memory_history = new_rows
    _persist(new_rows)
    return True


def _persist(rows: list[dict]):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("login_history")
    except Exception:
        pass
