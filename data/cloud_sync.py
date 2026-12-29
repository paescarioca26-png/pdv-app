"""
PDV - Ponto de Venda
Motor de Sincronização Offline-First (JSON Local -> Fila Local -> Firebase Firestore).

Garantias:
  1. Toda escrita e leitura no PDV continua sendo feita primeiro nos arquivos JSON locais,
     funcionando normalmente 100% fora da internet (sem travar nem perder vendas/dados).
  2. Toda alteração local marca a coleção na fila `data/sync_queue.json`.
  3. Quando houver internet e `firebase_credentials.json` configurado, o worker em segundo
     plano (ou o botão 'Sincronizar Agora') envia os pacotes pendentes para o Firestore e
     registra `ultima_sincronizacao` em `sistema_config.json`.
"""

from __future__ import annotations

import datetime
import json
import os
import socket
import threading

from config import get_data_dir

_LOCK = threading.Lock()
_SYNC_THREAD = None
_SYNC_STOP = threading.Event()
_SYNC_IN_FLIGHT = threading.Lock()

SYNC_COLLECTIONS: dict[str, str] = {
    "vendas": "vendas.json",
    "notas_fiscais": "notas_fiscais.json",
    "orcamentos": "orcamentos.json",
    "clientes": "clientes.json",
    "clientes_categorias": "clientes_categorias.json",
    "clientes_credito": "clientes_credito.json",
    "produtos": "produtos.json",
    "categorias": "categorias.json",
    "insumos": "insumos.json",
    "compras": "compras.json",
    "carteira_cartoes": "carteira_cartoes.json",
    "cupons": "cupons.json",
    "cupons_regras": "cupons_regras.json",
    "financas_lancamentos": "financas_lancamentos.json",
    "gaveta": "gaveta.json",
    "vendedores": "vendedores.json",
    "pdvs": "pdvs.json",
    "caixa_sessoes": "caixa_sessoes.json",
    "abertura_caixa": "abertura_caixa.json",
    "fechamento_caixa": "fechamento_caixa.json",
    "login_history": "login_history.json",
    "sistema_config": "sistema_config.json",
    "fiscal_config": "fiscal_config.json",
    "fiscal_cert": "fiscal_cert_sync.json",
    "atalhos": "atalhos.json",
    "suporte_mensagens": "suporte_mensagens.json",
}


def _queue_path() -> str:
    return os.path.join(get_data_dir(), "sync_queue.json")


def _state_path() -> str:
    return os.path.join(get_data_dir(), "sync_state.json")


def _load_json_safe(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json_safe(path: str, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def mark_collection_dirty(collection: str, reason: str = "local_write"):
    """Registra localmente que a coleção possui alterações pendentes de envio à nuvem."""
    col = str(collection or "").strip()
    if col not in SYNC_COLLECTIONS:
        return
    try:
        with _LOCK:
            q = _load_json_safe(_queue_path(), {})
            if not isinstance(q, dict):
                q = {}
            now_iso = datetime.datetime.now().isoformat(timespec="seconds")
            prev = q.get(col) if isinstance(q.get(col), dict) else {}
            q[col] = {
                "updated_at": now_iso,
                "changes": int(prev.get("changes") or 0) + 1,
                "reason": reason,
            }
            _write_json_safe(_queue_path(), q)
    except Exception:
        pass


def get_pending_queue() -> dict:
    with _LOCK:
        q = _load_json_safe(_queue_path(), {})
        return dict(q) if isinstance(q, dict) else {}


def has_internet(timeout: float = 1.2) -> bool:
    """Teste rápido e não-blocante de conectividade antes de tentar sincronizar com a nuvem."""
    for host, port in (("firestore.googleapis.com", 443), ("8.8.8.8", 53)):
        sock = None
        try:
            sock = socket.create_connection((host, port), timeout=timeout)
            return True
        except Exception:
            pass
        finally:
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
    return False


def _count_local_records() -> dict[str, int]:
    data_dir = get_data_dir()
    counts: dict[str, int] = {}
    for col, fname in SYNC_COLLECTIONS.items():
        fp = os.path.join(data_dir, fname)
        if not os.path.exists(fp):
            counts[col] = 0
            continue
        raw = _load_json_safe(fp, None)
        if isinstance(raw, list):
            counts[col] = len(raw)
        elif isinstance(raw, dict):
            counts[col] = 1 if raw else 0
        else:
            counts[col] = 0
    return counts


def get_sync_status() -> dict:
    """Resumo instantâneo para UI (Configurações / Sessão) sem acessar a rede."""
    from database import get_firebase_status
    from data.sistema_config_db import load_sistema_config

    fb = get_firebase_status()
    queue = get_pending_queue()
    state = _load_json_safe(_state_path(), {})
    cfg = load_sistema_config()
    counts = _count_local_records()
    return {
        "connected": fb["connected"],
        "has_credentials": fb["has_credentials"],
        "cred_path": fb["cred_path"],
        "last_error": fb["last_error"],
        "pending_count": len(queue),
        "pending_collections": sorted(queue.keys()),
        "last_sync": str(cfg.get("ultima_sincronizacao") or ""),
        "synced_collections_count": len(state) if isinstance(state, dict) else 0,
        "local_counts": counts,
        "total_local_records": sum(counts.values()),
    }


def _update_last_sync_timestamp(ts_iso: str):
    try:
        from data.sistema_config_db import load_sistema_config, save_sistema_config
        cfg = load_sistema_config()
        cfg["ultima_sincronizacao"] = ts_iso
        # Grava diretamente para não recolocar sistema_config em loop infinito na fila
        cfg_file = os.path.join(get_data_dir(), "sistema_config.json")
        _write_json_safe(cfg_file, cfg)
    except Exception:
        pass


def sync_now(force_all: bool = False, check_network: bool = True) -> dict:
    """
    Executa sincronização offline-first: envia alterações pendentes da fila local para o Firebase Firestore.
    Nunca falha nem apaga dados locais se estiver sem internet ou sem credenciais.
    """
    if not _SYNC_IN_FLIGHT.acquire(blocking=False):
        return {
            "ok": False,
            "status": "em_andamento",
            "offline": False,
            "synced": 0,
            "pendentes": len(get_pending_queue()),
            "message": "Sincronização já está em andamento.",
        }
    try:
        from database import find_credentials_path, get_db

        queue = get_pending_queue()
        if not find_credentials_path():
            return {
                "ok": False,
                "status": "sem_credenciais",
                "offline": True,
                "synced": 0,
                "pendentes": len(queue),
                "message": "Modo offline local ativo. Configure firebase_credentials.json para ativar a nuvem.",
            }

        if check_network and not has_internet(timeout=1.5):
            return {
                "ok": False,
                "status": "offline",
                "offline": True,
                "synced": 0,
                "pendentes": len(queue),
                "message": "Sem conexão com a internet. Alterações salvas na fila offline local.",
            }

        db = get_db(force_retry=True)
        if db is None:
            return {
                "ok": False,
                "status": "erro_firebase",
                "offline": True,
                "synced": 0,
                "pendentes": len(queue),
                "message": "Não foi possível conectar ao Firebase agora. Dados preservados localmente.",
            }

        targets = list(SYNC_COLLECTIONS.keys()) if force_all else [c for c in queue.keys() if c in SYNC_COLLECTIONS]
        if not targets:
            ts = datetime.datetime.now().isoformat(timespec="seconds")
            _update_last_sync_timestamp(ts)
            return {
                "ok": True,
                "status": "sincronizado",
                "offline": False,
                "synced": 0,
                "pendentes": 0,
                "last_sync": ts,
                "message": "Tudo sincronizado com o Firebase Firestore.",
            }

        data_dir = get_data_dir()
        state = _load_json_safe(_state_path(), {})
        if not isinstance(state, dict):
            state = {}

        synced = 0
        failed: list[str] = []
        ts_now = datetime.datetime.now().isoformat(timespec="seconds")

        for col in targets:
            fname = SYNC_COLLECTIONS[col]
            fp = os.path.join(data_dir, fname)
            payload = _load_json_safe(
                fp,
                {}
                if fname in ("sistema_config.json", "fiscal_config.json", "fiscal_cert_sync.json", "abertura_caixa.json", "atalhos.json", "vendedor_ativo.json")
                else [],
            )
            doc_body = {
                "collection": col,
                "updated_at": ts_now,
                "count": len(payload) if isinstance(payload, list) else (1 if payload else 0),
                "payload_json": json.dumps(payload, ensure_ascii=False),
            }
            try:
                db.collection("pdv_sync").document(col).set(doc_body)
                prev_st = state.get(col) if isinstance(state.get(col), dict) else {}
                state[col] = {
                    **prev_st,
                    "last_pushed_at": ts_now,
                    "count": doc_body["count"],
                }
                synced += 1
                with _LOCK:
                    cur_q = _load_json_safe(_queue_path(), {})
                    if isinstance(cur_q, dict) and col in cur_q:
                        cur_q.pop(col, None)
                        _write_json_safe(_queue_path(), cur_q)
            except Exception:
                failed.append(col)

        _write_json_safe(_state_path(), state)
        _update_last_sync_timestamp(ts_now)
        try:
            from data.dispositivos_db import register_or_heartbeat
            register_or_heartbeat(push_cloud=True, fetch_cloud=True)
        except Exception:
            pass
        rem_q = len(get_pending_queue())

        if failed:
            return {
                "ok": False,
                "status": "parcial",
                "offline": False,
                "synced": synced,
                "pendentes": rem_q,
                "last_sync": ts_now,
                "message": f"Sincronizadas {synced} coleções; {len(failed)} mantidas na fila offline.",
            }
        return {
            "ok": True,
            "status": "sincronizado",
            "offline": False,
            "synced": synced,
            "pendentes": rem_q,
            "last_sync": ts_now,
            "message": f"Sincronização concluída ({synced} coleções atualizadas na nuvem).",
        }
    finally:
        _SYNC_IN_FLIGHT.release()


def pull_from_cloud(check_network: bool = True, only_if_newer: bool = False) -> dict:
    """
    Baixa da nuvem apenas coleções que NÃO tenham alterações pendentes na fila offline local.
    Quando `only_if_newer=True` (modo automático), só atualiza coleções com timestamp remoto
    mais recente que o último sincronizado e protege dados locais não-vazios contra sobrescrita vazia.
    """
    if not _SYNC_IN_FLIGHT.acquire(blocking=False):
        return {"ok": False, "restored": 0, "message": "Sincronização já está em andamento."}
    try:
        from database import find_credentials_path, get_db

        if not find_credentials_path():
            return {"ok": False, "restored": 0, "message": "Configure firebase_credentials.json antes de baixar dados."}
        if check_network and not has_internet(timeout=1.5):
            return {"ok": False, "restored": 0, "message": "Sem conexão com a internet."}

        db = get_db(force_retry=True)
        if db is None:
            return {"ok": False, "restored": 0, "message": "Firebase indisponível no momento."}

        dirty = set(get_pending_queue().keys())
        state = _load_json_safe(_state_path(), {})
        if not isinstance(state, dict):
            state = {}
        data_dir = get_data_dir()
        restored = 0
        skipped_dirty = 0
        ts_now = datetime.datetime.now().isoformat(timespec="seconds")

        for doc in db.collection("pdv_sync").stream():
            col = doc.id
            if col not in SYNC_COLLECTIONS:
                continue
            if col in dirty:
                skipped_dirty += 1
                continue
            raw_d = doc.to_dict() or {}
            p_json = raw_d.get("payload_json")
            if not isinstance(p_json, str):
                continue
            remote_ts = str(raw_d.get("updated_at") or "")
            col_st = state.get(col) if isinstance(state.get(col), dict) else {}
            known_ts = max(
                str(col_st.get("last_pushed_at") or ""),
                str(col_st.get("last_pulled_at") or ""),
            )
            if only_if_newer and known_ts and remote_ts and remote_ts <= known_ts:
                continue
            try:
                parsed = json.loads(p_json)
            except Exception:
                continue

            fp = os.path.join(data_dir, SYNC_COLLECTIONS[col])
            if only_if_newer and not known_ts and os.path.exists(fp):
                remote_empty = (len(parsed) == 0) if isinstance(parsed, (list, dict)) else True
                if remote_empty:
                    local_cur = _load_json_safe(fp, None)
                    local_nonempty = bool(local_cur) if isinstance(local_cur, (list, dict)) else False
                    if local_nonempty:
                        continue

            _write_json_safe(fp, parsed)
            state[col] = {
                **col_st,
                "last_pulled_at": remote_ts or ts_now,
                "count": len(parsed) if isinstance(parsed, list) else (1 if parsed else 0),
            }
            restored += 1

        if restored > 0 or not only_if_newer:
            _write_json_safe(_state_path(), state)
            _update_last_sync_timestamp(ts_now)
        if restored > 0:
            reload_memory_caches()
        msg = f"{restored} coleções restauradas da nuvem."
        if skipped_dirty:
            msg += f" ({skipped_dirty} preservadas por terem alterações locais pendentes)"
        return {"ok": True, "restored": restored, "skipped_dirty": skipped_dirty, "message": msg}
    except Exception as exc:
        return {"ok": False, "restored": 0, "message": f"Falha ao consultar nuvem: {exc}"}
    finally:
        _SYNC_IN_FLIGHT.release()


def reload_memory_caches():
    """Recarrega caches em memória dos repositórios após baixar dados da nuvem."""
    loaders = [
        ("data.produtos_db", "get_all_produtos", {"force_reload": True}),
        ("data.produtos_db", "get_categorias", {"force_reload": True}),
        ("data.produtos_db", "get_all_insumos", {"force_reload": True}),
        ("data.clientes_db", "get_all_clientes", {"force_reload": True}),
        ("data.clientes_db", "get_cliente_categorias", {"force_reload": True}),
        ("data.cupons_db", "get_all_cupons", {"force_reload": True}),
        ("data.cupons_db", "get_all_cupom_regras", {"force_reload": True}),
        ("data.compras_db", "get_all_compras", {"force_reload": True}),
        ("data.carteira_db", "get_all_cartoes", {"force_reload": True}),
        ("data.financas_db", "get_financas_lancamentos", {"force_reload": True}),
        ("data.vendedores_db", "get_all_vendedores", {"force_reload": True}),
        ("data.pdvs_db", "get_all_pdvs", {"force_reload": True}),
        ("data.login_history_db", "get_all_login_history", {"force_reload": True}),
        ("data.caixa_sessoes_db", "_load_sessoes", {"force_reload": True}),
        ("data.notas_fiscais_db", "get_all_notas_fiscais", {"force_reload": True}),
        ("data.fiscal_config_db", "materialize_synced_certificate", {}),
        ("data.suporte_db", "get_all_mensagens", {"force_reload": True}),
    ]
    import importlib
    for mod_name, fn_name, kw in loaders:
        try:
            mod = importlib.import_module(mod_name)
            fn = getattr(mod, fn_name, None)
            if callable(fn):
                fn(**kw)
        except Exception:
            pass


def sync_bidirectional(check_network: bool = True) -> dict:
    """Envia alterações locais pendentes e em seguida baixa novidades da nuvem."""
    from database import find_credentials_path
    if not find_credentials_path():
        return {"ok": False, "pushed": 0, "pulled": 0, "message": "Sem credenciais Firebase."}
    if check_network and not has_internet(timeout=1.5):
        return {"ok": False, "pushed": 0, "pulled": 0, "message": "Sem internet."}
    pushed = 0
    if get_pending_queue():
        push_res = sync_now(force_all=False, check_network=False)
        pushed = int(push_res.get("synced") or 0)
    pull_res = pull_from_cloud(check_network=False, only_if_newer=True)
    pulled = int(pull_res.get("restored") or 0)
    try:
        from data.dispositivos_db import register_or_heartbeat
        register_or_heartbeat(push_cloud=True, fetch_cloud=True)
    except Exception:
        pass
    return {"ok": bool(pull_res.get("ok")), "pushed": pushed, "pulled": pulled}


def _bg_worker(interval_sec: int):
    while not _SYNC_STOP.wait(max(10, int(interval_sec))):
        try:
            sync_bidirectional(check_network=True)
        except Exception:
            pass


def start_background_sync(interval_sec: int = 45):
    """Inicia worker em daemon thread para descarregar a fila offline quando houver internet."""
    global _SYNC_THREAD
    if _SYNC_THREAD is not None and _SYNC_THREAD.is_alive():
        return
    _SYNC_STOP.clear()
    _SYNC_THREAD = threading.Thread(target=_bg_worker, args=(interval_sec,), daemon=True, name="pdv-cloud-sync")
    _SYNC_THREAD.start()
