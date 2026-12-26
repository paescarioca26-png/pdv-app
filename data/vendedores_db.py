"""
PDV - Ponto de Venda
Gerenciador e Repositório de Usuários / Vendedores com persistência em JSON.
"""

import datetime
import json
import os
import re
from config import get_data_dir

DATA_DIR = get_data_dir()
DB_FILE = os.path.join(DATA_DIR, "vendedores.json")
ACTIVE_FILE = os.path.join(DATA_DIR, "vendedor_ativo.json")

PERFIS_ACESSO = ("Administrador", "Gerente", "Operador de Caixa", "Vendedor")

PERMISSOES_CATALOG = [
    ("balcao",            "Realizar vendas no Balcão",               "Acessar frente de caixa e lançar pedidos"),
    ("descontos",         "Aplicar descontos",                       "Conceder descontos manuais ou por cupom no Balcão"),
    ("cancelar_venda",    "Cancelar / abandonar venda",              "Limpar carrinho ou cancelar vendas realizadas"),
    ("gaveta",            "Movimentar Gaveta (Sangria / Reforço)",   "Realizar sangria, reforço e consultar histórico"),
    ("fechar_caixa",      "Fechar caixa",                            "Realizar e confirmar o fechamento de caixa"),
    ("ultimas_vendas",    "Consultar Últimas Vendas",                "Visualizar e gerenciar vendas anteriores"),
    ("clientes_admin",    "Gerenciar Clientes e Crediário",          "Acessar Cadastro Cliente, Resumo e Extrato"),
    ("produtos_admin",    "Gerenciar Produtos, Cupons e Compras",    "Acessar Cadastro de Produto, Cupons e Compras"),
    ("gestao_relatorios", "Acessar Gestão (Relatórios e Finanças)",  "Visualizar relatórios, gráficos e finanças"),
    ("administracao",     "Acessar Administração (Usuários / PDV)",  "Gerenciar usuários, permissões, PDVs e logins"),
    ("configuracoes",     "Alterar Configurações e Atalhos",         "Modificar configurações do sistema e atalhos"),
]

_ALL_PERM_KEYS = tuple(k for k, _, _ in PERMISSOES_CATALOG)


def is_admin_profile(perfil: str) -> bool:
    """Retorna True se o perfil for Administrador (acesso total irrestrito)."""
    return str(perfil or "").strip().lower() == "administrador"


def get_default_permissions_for_perfil(perfil: str) -> dict[str, bool]:
    """Retorna o mapa padrão de permissões de acordo com o perfil."""
    if is_admin_profile(perfil):
        return {k: True for k in _ALL_PERM_KEYS}
    p = str(perfil or "").strip().lower()
    if "gerente" in p:
        return {k: (k != "administracao") for k in _ALL_PERM_KEYS}
    if "operador" in p or "caixa" in p:
        allowed = {"balcao", "descontos", "gaveta", "fechar_caixa", "ultimas_vendas"}
        return {k: (k in allowed) for k in _ALL_PERM_KEYS}
    # Vendedor / colaborador padrão
    allowed = {"balcao", "ultimas_vendas"}
    return {k: (k in allowed) for k in _ALL_PERM_KEYS}


def count_granted_permissions(user: dict) -> tuple[int, int]:
    """Retorna (concedidas, total) de permissões para um usuário."""
    total = len(_ALL_PERM_KEYS)
    if not isinstance(user, dict) or is_admin_profile(user.get("perfil", "")):
        return total, total
    perms = user.get("permissoes") or {}
    cnt = sum(1 for k in _ALL_PERM_KEYS if perms.get(k, False))
    return cnt, total

DEFAULT_VENDEDORES = [
    {
        "id": 1,
        "nome": "administrador",
        "usuario": "admin",
        "perfil": "Administrador",
        "email": "",
        "telefone": "",
        "senha": "230134",
        "ativo": True,
        "criado_em": "20/12/2026 18:41",
        "ultimo_login": "",
        "permissoes": {
            "balcao": True,
            "descontos": True,
            "cancelar_venda": True,
            "gaveta": True,
            "fechar_caixa": True,
            "ultimas_vendas": True,
            "clientes_admin": True,
            "produtos_admin": True,
            "gestao_relatorios": True,
            "administracao": True,
            "configuracoes": True,
        },
    },
    {
        "id": 2,
        "nome": "Colaborador",
        "usuario": "colaborador",
        "perfil": "Operador de Caixa",
        "email": "",
        "telefone": "",
        "senha": "1234",
        "ativo": True,
        "criado_em": "20/12/2026 19:56",
        "ultimo_login": "",
        "permissoes": {
            "balcao": True,
            "descontos": True,
            "cancelar_venda": False,
            "gaveta": True,
            "fechar_caixa": True,
            "ultimas_vendas": True,
            "clientes_admin": False,
            "produtos_admin": False,
            "gestao_relatorios": False,
            "administracao": False,
            "configuracoes": False,
        },
    },
]

_memory_vendedores = None


def _slugify_login(nome: str, fallback: str = "usuario") -> str:
    txt = str(nome or "").strip().lower()
    txt = re.sub(r"[^a-z0-9]+", ".", txt).strip(".")
    return txt or fallback


def _normalize_vendedor(v: dict) -> dict:
    row = dict(v or {})
    vid = row.get("id")
    nome = str(row.get("nome") or "").strip()
    if not row.get("usuario"):
        if vid == 1:
            row["usuario"] = "admin"
        else:
            row["usuario"] = _slugify_login(nome, fallback=f"user{vid or ''}")
    if not row.get("perfil"):
        row["perfil"] = "Administrador" if vid == 1 else "Vendedor"
    row["email"] = str(row.get("email") or "").strip()
    row["telefone"] = str(row.get("telefone") or "").strip()
    row["senha"] = str(row.get("senha") or "").strip()
    row["ativo"] = bool(row.get("ativo", True))
    row["criado_em"] = str(row.get("criado_em") or "").strip()
    row["ultimo_login"] = str(row.get("ultimo_login") or "").strip()
    if is_admin_profile(row["perfil"]):
        row["permissoes"] = {k: True for k in _ALL_PERM_KEYS}
    else:
        defaults = get_default_permissions_for_perfil(row["perfil"])
        raw_p = row.get("permissoes") if isinstance(row.get("permissoes"), dict) else {}
        row["permissoes"] = {
            k: bool(raw_p[k]) if k in raw_p else bool(defaults.get(k, False))
            for k in _ALL_PERM_KEYS
        }
    return row


def get_all_vendedores(force_reload: bool = False):
    """Retorna a lista completa de usuários/vendedores cadastrados."""
    global _memory_vendedores
    if _memory_vendedores is not None and not force_reload:
        return _memory_vendedores

    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
                if isinstance(raw, list):
                    _memory_vendedores = [_normalize_vendedor(x) for x in raw if isinstance(x, dict)]
                    return _memory_vendedores
        except Exception:
            pass

    _memory_vendedores = [_normalize_vendedor(x) for x in DEFAULT_VENDEDORES]
    _persist(_memory_vendedores)
    return _memory_vendedores


def get_active_users(force_reload: bool = False):
    """Retorna apenas usuários ativos para login e seleção no PDV."""
    return [v for v in get_all_vendedores(force_reload=force_reload) if isinstance(v, dict) and v.get("ativo", True) is not False]


def get_vendedor_by_id(vid):
    """Busca um usuário/vendedor pelo seu ID."""
    for v in get_all_vendedores():
        if v.get("id") == vid:
            return v
    return None


def get_vendedor_by_nome(nome: str, force_reload: bool = False):
    """Busca usuário por nome exato ou login (case-insensitive)."""
    target = str(nome or "").strip().lower()
    if not target:
        return None
    for v in get_all_vendedores(force_reload=force_reload):
        if str(v.get("nome") or "").strip().lower() == target:
            return v
        if str(v.get("usuario") or "").strip().lower() == target:
            return v
    return None


def user_has_permission(user_or_name, perm_key: str) -> bool:
    """Verifica se um usuário (dict ou nome/login) possui determinada permissão."""
    if not perm_key:
        return True
    if user_or_name is None or user_or_name == "":
        return True
    if isinstance(user_or_name, dict):
        user = _normalize_vendedor(user_or_name)
    else:
        user = get_vendedor_by_nome(str(user_or_name))
        if user is None:
            # Conta genérica (ex.: 'Admin' em fluxos legados/testes) mantém acesso completo
            return True
    if is_admin_profile(user.get("perfil", "")):
        return True
    perms = user.get("permissoes") or {}
    return bool(perms.get(perm_key, False))


def verify_user_credentials(nome_ou_login: str, senha: str) -> tuple[bool, dict | None, str]:
    """
    Valida login de usuário:
    - Rejeita usuário desativado
    - Se usuário tem senha personalizada cadastrada, exige correspondência exata
    - Caso contrário (sem senha personalizada), aceita exclusivamente a senha padrão '0808'
    """
    user = get_vendedor_by_nome(nome_ou_login, force_reload=True)
    pwd = str(senha or "").strip()
    if user is None:
        return False, None, "Usuário não encontrado."
    if user.get("ativo", True) is False:
        return False, user, "Usuário desativado. Contate o administrador."
    custom_pwd = str(user.get("senha") or "").strip()
    if custom_pwd:
        if pwd == custom_pwd:
            return True, user, ""
        return False, user, "Senha incorreta para este usuário."
    if pwd == "0808":
        return True, user, ""
    return False, user, "Senha incorreta para este usuário."


def get_active_vendedor():
    """Retorna o vendedor atualmente ativo/selecionado."""
    if os.path.exists(ACTIVE_FILE):
        try:
            with open(ACTIVE_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict) and loaded.get("nome"):
                    return loaded
        except Exception:
            pass

    vendedores = get_active_users() or get_all_vendedores()
    default_vendedor = vendedores[0] if vendedores else {"id": 1, "nome": "administrador"}
    set_active_vendedor(default_vendedor)
    return default_vendedor


def set_active_vendedor(vendedor):
    """Define e persiste o vendedor atualmente ativo."""
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(ACTIVE_FILE, "w", encoding="utf-8") as f:
            json.dump(vendedor, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def update_user_last_login(nome_ou_login: str, dt_str: str | None = None):
    """Atualiza o campo ultimo_login do usuário no repositório."""
    global _memory_vendedores
    vendedores = get_all_vendedores()
    target = str(nome_ou_login or "").strip().lower()
    if not target:
        return None
    ts = dt_str or datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    for idx, v in enumerate(vendedores):
        n_low = str(v.get("nome") or "").strip().lower()
        u_low = str(v.get("usuario") or "").strip().lower()
        if target in (n_low, u_low):
            vendedores[idx] = {**v, "ultimo_login": ts}
            _persist(vendedores)
            return vendedores[idx]
    return None


def save_vendedor(vendedor_data):
    """Insere ou atualiza um usuário/vendedor."""
    global _memory_vendedores
    vendedores = get_all_vendedores()
    now_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")

    vid = vendedor_data.get("id")
    if vid:
        for idx, v in enumerate(vendedores):
            if v.get("id") == vid:
                merged = _normalize_vendedor({**v, **vendedor_data})
                if not merged.get("criado_em"):
                    merged["criado_em"] = now_str
                vendedores[idx] = merged
                _persist(vendedores)
                return vendedores[idx]

    valid_ids = [int(v["id"]) for v in vendedores if v.get("id") is not None and str(v.get("id")).isdigit()]
    new_id = max(valid_ids, default=0) + 1
    new_vendedor = _normalize_vendedor({
        "criado_em": now_str,
        **vendedor_data,
        "id": new_id,
    })
    vendedores.append(new_vendedor)
    _persist(vendedores)
    return new_vendedor


def is_protected_user(user: dict) -> bool:
    """Protege apenas o usuário principal padrão (id == 1) ou quando só restar 1 usuário."""
    if not isinstance(user, dict):
        return True
    if user.get("id") == 1:
        return True
    all_u = get_all_vendedores()
    return len(all_u) <= 1


def delete_vendedor(vendedor_id) -> bool:
    """Remove um usuário/vendedor pelo ID (protegendo a conta padrão id=1 e o último usuário)."""
    global _memory_vendedores
    vendedores = get_all_vendedores()
    target = next((v for v in vendedores if v.get("id") == vendedor_id), None)
    if target is None or is_protected_user(target):
        return False
    _memory_vendedores = [v for v in vendedores if v.get("id") != vendedor_id]
    _persist(_memory_vendedores)
    return True


def _persist(vendedores):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(vendedores, f, ensure_ascii=False, indent=2)
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("vendedores")
    except Exception:
        pass
