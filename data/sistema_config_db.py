"""
PDV - Ponto de Venda
Persistência de Configurações do Sistema (Touch Screen e Favoritos Tela Inicial).
"""

import os
import json
import copy
from config import get_data_dir

DATA_DIR = get_data_dir()
SISTEMA_CFG_FILE = os.path.join(DATA_DIR, "sistema_config.json")

DEFAULT_FAVORITOS_COL1 = ["Balcão", "", ""]
DEFAULT_FAVORITOS_COL2 = ["", "Cliente", "Vendedor"]
DEFAULT_EMPRESA = {
    "nome_fantasia": "Pães Carioca",
    "cnpj": "00.000.000/0001-00",
    "whatsapp": "(21) 99999-9999",
    "instagram": "@paescarioca",
    "indique_texto": "Indique um amigo e ganhe desconto em produtos. Fale com Gabriel.",
    "cep": "",
    "logradouro": "",
    "numero": "",
    "complemento_end": "",
    "bairro": "",
    "cidade": "Rio de Janeiro",
    "uf": "RJ",
}
_EMPRESA_OPTIONAL_KEYS = {"cep", "logradouro", "numero", "complemento_end", "bairro", "cidade", "uf"}
DEFAULT_COMPLEMENTO = {
    "frequente_dias_min_semana": 3,
    "dias_uteis_semana": [0, 1, 2, 3, 4, 5],  # 0=Seg .. 5=Sáb, 6=Dom
    "atraso_padrao_dias": 7,
    "atraso_padrao_tipo": "corridos",  # "corridos" | "uteis"
}

# Catálogo de módulos disponíveis para personalização dos cards favoritos na Tela Inicial
FAVORITOS_OPTIONS = [
    "",
    "Balcão",
    "Cliente",
    "Vendedor",
    "Delivery",
    "Últimas Vendas",
    "Pedidos Delivery",
    "Sangria / Reforço",
    "Configurações",
    "Atalhos",
    "Fechar Caixa",
]

# Metadados visuais e de navegação de cada módulo na Home
HOME_CARD_SPECS = {
    "Balcão": {
        "bg_color": "#53aff6",
        "icon_file": "icon_cart_solid.png",
        "icon_size": (72, 72),
        "title": "BALCÃO",
        "shortcut": "(B)",
        "action_id": "balcao",
        "nav_id": "balcao",
        "em_breve": False,
    },
    "Cliente": {
        "bg_color": "#8bc34a",
        "icon_file": "icon_people_solid.png",
        "icon_size": (56, 40),
        "title": "CLIENTE",
        "shortcut": "(F8)",
        "action_id": "clientes",
        "nav_id": "clientes",
        "em_breve": False,
        "is_cliente": True,
    },
    "Vendedor": {
        "bg_color": "#689f38",
        "icon_file": "icon_person_solid.png",
        "icon_size": (52, 52),
        "title": "VENDEDOR",
        "shortcut": "(F9)",
        "action_id": "vendedor",
        "nav_id": "vendedor",
        "em_breve": False,
        "is_vendedor": True,
    },
    "Delivery": {
        "bg_color": "#3570ca",
        "icon_file": "icon_delivery_solid.png",
        "icon_size": (52, 52),
        "title": "DELIVERY",
        "shortcut": "(D)",
        "action_id": "delivery",
        "nav_id": "delivery",
        "em_breve": True,
    },
    "Últimas Vendas": {
        "bg_color": "#757575",
        "icon_file": "icon_cart_solid.png",
        "icon_size": (52, 52),
        "title": "ÚLTIMAS VENDAS",
        "shortcut": "(U)",
        "action_id": "ultimas_vendas",
        "nav_id": "ultimas_vendas",
        "em_breve": False,
    },
    "Pedidos Delivery": {
        "bg_color": "#616161",
        "icon_file": "icon_delivery_solid.png",
        "icon_size": (52, 52),
        "title": "PEDIDOS DELIVERY",
        "shortcut": "(W)",
        "action_id": "pedidos_delivery",
        "nav_id": "pedidos_delivery",
        "em_breve": True,
    },
    "Sangria / Reforço": {
        "bg_color": "#9e9e9e",
        "icon_file": "icon_sangria_solid.png",
        "icon_size": (52, 52),
        "title": "SANGRIA / REFORÇO",
        "shortcut": "(S)",
        "action_id": "sangria_reforco",
        "nav_id": "gaveta",
        "em_breve": False,
    },
    "Configurações": {
        "bg_color": "#607d8b",
        "icon_file": "icon_config_solid.png",
        "icon_size": (52, 52),
        "title": "CONFIGURAÇÕES",
        "shortcut": "(Ç)",
        "action_id": "config",
        "nav_id": "config",
        "em_breve": False,
    },
    "Atalhos": {
        "bg_color": "#455a64",
        "icon_file": "icon_config_solid.png",
        "icon_size": (52, 52),
        "title": "ATALHOS",
        "shortcut": "(F1)",
        "action_id": "atalhos",
        "nav_id": "atalhos",
        "em_breve": False,
    },
    "Fechar Caixa": {
        "bg_color": "#546e7a",
        "icon_file": "icon_sangria_solid.png",
        "icon_size": (52, 52),
        "title": "FECHAR CAIXA",
        "shortcut": "",
        "action_id": "fechar_caixa",
        "nav_id": "fechar_caixa",
        "em_breve": False,
    },
}


def get_default_sistema_config() -> dict:
    return {
        "aumentar_barra_rolagem": False,
        "usar_nova_tela_inicial": True,
        "favoritos_col1": list(DEFAULT_FAVORITOS_COL1),
        "favoritos_col2": list(DEFAULT_FAVORITOS_COL2),
        "ultima_sincronizacao": "",
        "empresa": dict(DEFAULT_EMPRESA),
        "complemento": copy.deepcopy(DEFAULT_COMPLEMENTO),
    }


def _normalize_complemento(raw: dict | None) -> dict:
    src = raw if isinstance(raw, dict) else {}
    out = copy.deepcopy(DEFAULT_COMPLEMENTO)
    try:
        d_min = int(src.get("frequente_dias_min_semana", out["frequente_dias_min_semana"]))
    except Exception:
        d_min = out["frequente_dias_min_semana"]
    out["frequente_dias_min_semana"] = max(1, min(7, d_min))

    raw_du = src.get("dias_uteis_semana")
    if isinstance(raw_du, list):
        clean_du = sorted({int(x) for x in raw_du if str(x).isdigit() and 0 <= int(x) <= 6})
        if clean_du:
            out["dias_uteis_semana"] = clean_du

    try:
        atr_d = int(src.get("atraso_padrao_dias", out["atraso_padrao_dias"]))
    except Exception:
        atr_d = out["atraso_padrao_dias"]
    out["atraso_padrao_dias"] = max(1, min(365, atr_d))

    tp = str(src.get("atraso_padrao_tipo") or out["atraso_padrao_tipo"]).strip().lower()
    out["atraso_padrao_tipo"] = "uteis" if "ute" in tp or "úte" in tp else "corridos"
    return out


def _normalize_empresa(raw: dict | None) -> dict:
    src = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULT_EMPRESA)
    for k, default_v in DEFAULT_EMPRESA.items():
        if k in _EMPRESA_OPTIONAL_KEYS:
            if k in src:
                val = " ".join(str(src.get(k) or "").split())
                out[k] = val.upper() if k == "uf" else val
            else:
                out[k] = default_v
        else:
            val = " ".join(str(src.get(k) or "").split())
            out[k] = val if val else default_v
    return out


def load_sistema_config() -> dict:
    """Carrega preferências do sistema com fallback seguro para valores padrão."""
    cfg = get_default_sistema_config()
    if os.path.exists(SISTEMA_CFG_FILE):
        try:
            with open(SISTEMA_CFG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    cfg["aumentar_barra_rolagem"] = bool(loaded.get("aumentar_barra_rolagem", False))
                    cfg["usar_nova_tela_inicial"] = bool(loaded.get("usar_nova_tela_inicial", True))
                    cfg["ultima_sincronizacao"] = str(loaded.get("ultima_sincronizacao", "") or "")
                    cfg["empresa"] = _normalize_empresa(loaded.get("empresa"))
                    cfg["complemento"] = _normalize_complemento(loaded.get("complemento"))
                    for col_key, default_col in (
                        ("favoritos_col1", DEFAULT_FAVORITOS_COL1),
                        ("favoritos_col2", DEFAULT_FAVORITOS_COL2),
                    ):
                        raw = loaded.get(col_key)
                        if isinstance(raw, list):
                            norm = [(str(x) if x in FAVORITOS_OPTIONS else "") for x in raw[:3]]
                            while len(norm) < 3:
                                norm.append("")
                            cfg[col_key] = norm
                        else:
                            cfg[col_key] = list(default_col)
        except Exception:
            pass
    return copy.deepcopy(cfg)


def get_empresa_config() -> dict:
    """Retorna os dados da empresa configurados para emissão das notas."""
    return dict(load_sistema_config().get("empresa") or DEFAULT_EMPRESA)


def save_empresa_config(empresa: dict) -> dict:
    """Atualiza e persiste os dados da empresa em sistema_config.json."""
    cfg = load_sistema_config()
    norm = _normalize_empresa(empresa)
    cfg["empresa"] = norm
    save_sistema_config(cfg)
    return norm


def get_complemento_config() -> dict:
    """Retorna as configurações da aba Complemento (status frequente/novo e prazo padrão)."""
    return copy.deepcopy(load_sistema_config().get("complemento") or DEFAULT_COMPLEMENTO)


def save_complemento_config(comp: dict, indique_texto: str | None = None) -> dict:
    """Salva configurações de Complemento (e opcionalmente o texto 'Indique e Ganhe')."""
    cfg = load_sistema_config()
    norm_c = _normalize_complemento(comp)
    cfg["complemento"] = norm_c
    if indique_texto is not None:
        emp = _normalize_empresa({**(cfg.get("empresa") or {}), "indique_texto": indique_texto})
        cfg["empresa"] = emp
    save_sistema_config(cfg)
    return norm_c


def save_sistema_config(cfg: dict):
    """Persiste preferências do sistema em JSON e marca na fila offline de sincronização."""
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        with open(SISTEMA_CFG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("sistema_config")
    except Exception:
        pass
