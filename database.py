"""
PDV - Ponto de Venda
Conexão com Firebase Firestore (com suporte completo a modo offline-first).
"""

import os
import shutil

from config import get_data_dir

_db = None
_initialized = False
_last_error = ""
_active_cred_path = ""


def find_credentials_path() -> str:
    """Procura firebase_credentials.json na pasta data/, ao lado do executável e na raiz do app."""
    import sys
    data_dir = get_data_dir()
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(data_dir, "firebase_credentials.json"),
    ]
    if getattr(sys, "frozen", False):
        candidates.append(os.path.join(os.path.dirname(sys.executable), "firebase_credentials.json"))
    candidates.append(os.path.join(base_dir, "firebase_credentials.json"))
    for p in candidates:
        if os.path.exists(p) and os.path.isfile(p):
            return p
    return ""


def reset_firebase_connection():
    """Permite reinicializar a conexão (ex.: após importar novo arquivo de credenciais)."""
    global _db, _initialized, _last_error, _active_cred_path
    _db = None
    _initialized = False
    _last_error = ""
    _active_cred_path = ""


def install_credentials_file(src_path: str) -> str:
    """Valida e copia firebase_credentials.json para data/ e reinicia conexão."""
    import json
    with open(src_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not data.get("project_id") or not data.get("private_key"):
        raise ValueError("Arquivo JSON inválido para conta de serviço do Firebase.")
    os.makedirs(get_data_dir(), exist_ok=True)
    dest = os.path.join(get_data_dir(), "firebase_credentials.json")
    if os.path.abspath(src_path) != os.path.abspath(dest):
        shutil.copy2(src_path, dest)
    reset_firebase_connection()
    return dest


def initialize_firebase(force: bool = False):
    """Inicializa a conexão com o Firebase sem bloquear operação offline."""
    global _db, _initialized, _last_error, _active_cred_path

    if _initialized and not force:
        return _db

    cred_path = find_credentials_path()
    _active_cred_path = cred_path

    if not cred_path:
        if not _initialized:
            print("[Firebase] Arquivo de credenciais não encontrado. Rodando em modo offline.")
        _db = None
        _last_error = "Arquivo firebase_credentials.json não configurado."
        _initialized = True
        return None

    try:
        import firebase_admin
        from firebase_admin import credentials, firestore

        if firebase_admin._apps:
            if force:
                for app_inst in list(firebase_admin._apps.values()):
                    try:
                        firebase_admin.delete_app(app_inst)
                    except Exception:
                        pass
            else:
                _db = firestore.client()
                _last_error = ""
                _initialized = True
                return _db

        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred)
        _db = firestore.client()
        _last_error = ""
        _initialized = True
        print("[Firebase] Conectado com sucesso!")
        return _db

    except ImportError:
        _db = None
        _last_error = "Pacote firebase-admin não instalado (rodando 100% offline)."
        _initialized = True
        return None
    except Exception as e:
        _db = None
        _last_error = str(e)
        _initialized = True
        print(f"[Firebase] Erro ao conectar (modo offline mantido): {e}")
        return None


def get_db(force_retry: bool = False):
    """Retorna a instância do Firestore quando conectado, ou None em modo offline."""
    global _db, _initialized
    if force_retry or not _initialized:
        return initialize_firebase(force=force_retry and (_db is None))
    return _db


def is_connected() -> bool:
    """Verifica se está conectado ao Firebase."""
    return _db is not None


def get_firebase_status() -> dict:
    """Retorna resumo do estado atual da conexão com o Firebase."""
    cred_path = _active_cred_path or find_credentials_path()
    return {
        "connected": _db is not None,
        "has_credentials": bool(cred_path),
        "cred_path": cred_path,
        "last_error": _last_error,
    }
