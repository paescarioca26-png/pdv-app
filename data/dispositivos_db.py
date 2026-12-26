"""
PDV - Ponto de Venda
Registro e monitoramento multi-PC de dispositivos conectados (offline-first + Firestore).

Cada computador grava seu próprio documento em `pdv_dispositivos/{device_id}` no Firestore,
evitando sobrescrever outros PCs, e mantém cache local em `data/dispositivos.json`.
"""

import datetime
import json
import os
import platform
import re
import socket
import sys
import threading
import uuid
from typing import Optional

from config import APP_VERSION, get_data_dir

_LOCK = threading.RLock()
_DISPOSITIVOS_CACHE: Optional[list[dict]] = None
_ACTIVE_PDV_NAME = ""
_ACTIVE_USER_NAME = ""


def _device_id_file() -> str:
    return os.path.join(get_data_dir(), "device_id.txt")


def _dispositivos_file() -> str:
    return os.path.join(get_data_dir(), "dispositivos.json")


def _sanitize_id(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", str(raw or "").strip()).strip("-_")
    return cleaned[:48] or "pc"


def get_device_id() -> str:
    """Retorna (ou cria e persiste) um identificador único estável para este computador."""
    fp = _device_id_file()
    with _LOCK:
        try:
            if os.path.exists(fp):
                with open(fp, "r", encoding="utf-8") as f:
                    val = f.read().strip()
                if val:
                    return val
        except Exception:
            pass

        host = _sanitize_id(socket.gethostname() or "PDV")
        try:
            node_hex = f"{uuid.getnode():012x}"[-6:]
        except Exception:
            node_hex = uuid.uuid4().hex[:6]
        dev_id = f"{host}_{node_hex}"

        try:
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            with open(fp, "w", encoding="utf-8") as f:
                f.write(dev_id)
        except Exception:
            pass
        return dev_id


def _load_local_devices(force_reload: bool = False) -> list[dict]:
    global _DISPOSITIVOS_CACHE
    with _LOCK:
        if _DISPOSITIVOS_CACHE is not None and not force_reload:
            return list(_DISPOSITIVOS_CACHE)
        fp = _dispositivos_file()
        rows: list[dict] = []
        if os.path.exists(fp):
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    rows = [dict(r) for r in data if isinstance(r, dict)]
            except Exception:
                rows = []
        _DISPOSITIVOS_CACHE = rows
        return list(rows)


def _save_local_devices(rows: list[dict]):
    global _DISPOSITIVOS_CACHE
    fp = _dispositivos_file()
    with _LOCK:
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        tmp = fp + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
        os.replace(tmp, fp)
        _DISPOSITIVOS_CACHE = list(rows)


def _detect_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.25)
        try:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
        finally:
            s.close()
    except Exception:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        return ip or "—"
    except Exception:
        return "—"


def _detect_install_mode() -> str:
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        if os.path.isdir(os.path.join(exe_dir, "_internal")):
            return "Instalado (--onedir)"
        return "Executável único"
    return "Modo desenvolvimento"


def _detect_install_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def set_active_session_context(usuario: str = "", pdv: str = ""):
    """Atualiza contexto atual de usuário/PDV para próximos heartbeats."""
    global _ACTIVE_USER_NAME, _ACTIVE_PDV_NAME
    with _LOCK:
        if usuario:
            _ACTIVE_USER_NAME = str(usuario).strip()
        if pdv:
            _ACTIVE_PDV_NAME = str(pdv).strip()


def _infer_usuario_pdv(usuario: str = "", pdv: str = "") -> tuple[str, str]:
    u = str(usuario or _ACTIVE_USER_NAME or "").strip()
    p = str(pdv or _ACTIVE_PDV_NAME or "").strip()
    if not u or not p:
        try:
            from data.caixa_sessoes_db import get_sessoes_abertas
            abertas = get_sessoes_abertas() or []
            if abertas:
                last_s = abertas[-1]
                if not u:
                    u = str(last_s.get("usuario") or last_s.get("operador") or "").strip()
                if not p:
                    p = str(last_s.get("pdv_nome") or last_s.get("pdv") or "").strip()
        except Exception:
            pass
    return u, p


def get_current_device_snapshot(usuario: str = "", pdv: str = "", app_version: str = APP_VERSION) -> dict:
    """Retorna os metadados atuais deste computador."""
    now = datetime.datetime.now()
    u, p = _infer_usuario_pdv(usuario, pdv)
    return {
        "device_id": get_device_id(),
        "hostname": socket.gethostname() or "Desconhecido",
        "app_version": str(app_version or APP_VERSION),
        "modo_instalacao": _detect_install_mode(),
        "usuario": u or "—",
        "pdv": p or "—",
        "os_info": f"{platform.system()} {platform.release()}",
        "ip_local": _detect_local_ip(),
        "install_dir": _detect_install_dir(),
        "data_dir": get_data_dir(),
        "last_seen_iso": now.isoformat(timespec="seconds"),
        "last_seen_br": now.strftime("%d/%m/%Y %H:%M:%S"),
    }


def _upsert_local_record(snap: dict, cloud_ok: Optional[bool] = None) -> dict:
    rows = _load_local_devices(force_reload=False)
    dev_id = snap.get("device_id", "")
    rec = dict(snap)
    existing = next((r for r in rows if r.get("device_id") == dev_id), None)
    if existing is not None:
        if cloud_ok is None:
            rec["synced_cloud"] = bool(existing.get("synced_cloud", False))
            rec["cloud_last_sync_iso"] = existing.get("cloud_last_sync_iso", "")
        else:
            rec["synced_cloud"] = bool(cloud_ok)
            rec["cloud_last_sync_iso"] = snap["last_seen_iso"] if cloud_ok else existing.get("cloud_last_sync_iso", "")
        rows = [rec if r.get("device_id") == dev_id else r for r in rows]
    else:
        rec["synced_cloud"] = bool(cloud_ok) if cloud_ok is not None else False
        rec["cloud_last_sync_iso"] = snap["last_seen_iso"] if cloud_ok else ""
        rows.append(rec)
    rows.sort(key=lambda r: str(r.get("last_seen_iso") or ""), reverse=True)
    _save_local_devices(rows)
    return rec


def register_or_heartbeat(
    usuario: str = "",
    pdv: str = "",
    push_cloud: bool = True,
    fetch_cloud: bool = False,
) -> dict:
    """
    Registra ou atualiza a presença deste computador localmente e no Firestore (`pdv_dispositivos/{device_id}`).
    """
    if usuario or pdv:
        set_active_session_context(usuario=usuario, pdv=pdv)

    snap = get_current_device_snapshot(usuario=usuario, pdv=pdv)
    cloud_ok = False
    cloud_err = ""

    if push_cloud:
        try:
            from database import find_credentials_path, get_db, initialize_firebase
            if find_credentials_path():
                db = get_db() or initialize_firebase()
                if db is not None:
                    payload = dict(snap)
                    payload["synced_cloud"] = True
                    payload["cloud_last_sync_iso"] = snap["last_seen_iso"]
                    db.collection("pdv_dispositivos").document(snap["device_id"]).set(payload, merge=True)
                    cloud_ok = True
                    if fetch_cloud:
                        _merge_cloud_devices_into_local(db)
        except Exception as exc:
            cloud_err = str(exc)

    saved = _upsert_local_record(snap, cloud_ok=True if cloud_ok else None)
    return {
        "ok": True,
        "cloud_ok": cloud_ok,
        "error": cloud_err,
        "device": saved,
    }


def _merge_cloud_devices_into_local(db) -> list[dict]:
    """Mescla documentos de `pdv_dispositivos` no Firestore com o cache local."""
    cloud_rows: dict[str, dict] = {}
    for doc in db.collection("pdv_dispositivos").stream():
        d = doc.to_dict() or {}
        if not isinstance(d, dict):
            continue
        did = str(d.get("device_id") or doc.id).strip()
        if not did:
            continue
        d["device_id"] = did
        d["synced_cloud"] = True
        cloud_rows[did] = d

    local_rows = _load_local_devices(force_reload=True)
    merged: dict[str, dict] = {}
    for r in local_rows:
        did = str(r.get("device_id") or "").strip()
        if did:
            merged[did] = dict(r)

    for did, cr in cloud_rows.items():
        loc = merged.get(did)
        if not loc or str(cr.get("last_seen_iso") or "") >= str(loc.get("last_seen_iso") or ""):
            merged[did] = cr
        else:
            # Preserva flag de presença na nuvem
            loc["synced_cloud"] = True
            if cr.get("cloud_last_sync_iso"):
                loc["cloud_last_sync_iso"] = cr["cloud_last_sync_iso"]

    out = list(merged.values())
    out.sort(key=lambda r: str(r.get("last_seen_iso") or ""), reverse=True)
    _save_local_devices(out)
    return out


def _compute_status(last_seen_iso: str, now: datetime.datetime) -> tuple[str, str]:
    """Retorna (status_texto, categoria) sendo categoria in {'online', 'today', 'offline'}."""
    if not last_seen_iso:
        return ("Sem registro", "offline")
    try:
        dt = datetime.datetime.fromisoformat(str(last_seen_iso))
        diff = (now - dt).total_seconds()
        if diff <= 300:
            return ("Ativo agora", "online")
        if dt.date() == now.date():
            mins = max(1, int(diff // 60))
            if mins < 60:
                return (f"Há {mins} min", "today")
            hrs = int(mins // 60)
            return (f"Hoje ({hrs}h)", "today")
        return (dt.strftime("%d/%m/%Y %H:%M"), "offline")
    except Exception:
        return ("—", "offline")


def list_devices(fetch_cloud: bool = False) -> dict:
    """
    Retorna todos os dispositivos conhecidos (deste PC + demais PCs na nuvem).
    Também informa se o computador atual consta registrado na nuvem e localmente.
    """
    cur_id = get_device_id()
    cloud_ok = False
    cloud_err = ""

    # Garante que este computador tenha ao menos um snapshot local atualizado
    local_rows = _load_local_devices(force_reload=False)
    if not any(r.get("device_id") == cur_id for r in local_rows):
        _upsert_local_record(get_current_device_snapshot(), cloud_ok=None)
        local_rows = _load_local_devices(force_reload=False)

    if fetch_cloud:
        try:
            from database import find_credentials_path, get_db, initialize_firebase
            if find_credentials_path():
                db = get_db() or initialize_firebase()
                if db is not None:
                    # Garante envio deste dispositivo ao consultar a nuvem
                    snap = get_current_device_snapshot()
                    payload = dict(snap)
                    payload["synced_cloud"] = True
                    payload["cloud_last_sync_iso"] = snap["last_seen_iso"]
                    db.collection("pdv_dispositivos").document(cur_id).set(payload, merge=True)
                    local_rows = _merge_cloud_devices_into_local(db)
                    cloud_ok = True
                else:
                    cloud_err = "Firebase indisponível no momento."
            else:
                cloud_err = "Credenciais Firebase não configuradas."
        except Exception as exc:
            cloud_err = str(exc)

    now = datetime.datetime.now()
    enriched: list[dict] = []
    cur_in_cloud = False
    cur_in_local = False

    for r in local_rows:
        item = dict(r)
        did = str(item.get("device_id") or "")
        is_cur = (did == cur_id)
        item["is_current"] = is_cur
        st_txt, st_cat = _compute_status(str(item.get("last_seen_iso") or ""), now)
        item["status_label"] = st_txt
        item["status_cat"] = st_cat
        if is_cur:
            cur_in_local = True
            cur_in_cloud = bool(item.get("synced_cloud"))
        enriched.append(item)

    enriched.sort(
        key=lambda x: (
            0 if x.get("is_current") else 1,
            str(x.get("last_seen_iso") or ""),
        ),
    )
    # Mantém o dispositivo atual no topo e demais ordenados do mais recente ao mais antigo
    others = [x for x in enriched if not x.get("is_current")]
    others.sort(key=lambda x: str(x.get("last_seen_iso") or ""), reverse=True)
    currents = [x for x in enriched if x.get("is_current")]
    ordered = currents + others

    return {
        "devices": ordered,
        "current_device_id": cur_id,
        "current_registered_local": cur_in_local,
        "current_registered_cloud": cur_in_cloud,
        "cloud_ok": cloud_ok,
        "error": cloud_err,
    }
