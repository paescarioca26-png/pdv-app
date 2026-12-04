"""
PDV - Ponto de Venda
Persistência de Configurações do Sistema (Touch Screen e Favoritos Tela Inicial).
"""

import os
import json
import copy

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
SISTEMA_CFG_FILE = os.path.join(DATA_DIR, "sistema_config.json")

DEFAULT_FAVORITOS_COL1 = ["Balcão", "", ""]
DEFAULT_FAVORITOS_COL2 = ["", "Cliente", "Vendedor"]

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
    }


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


def save_sistema_config(cfg: dict):
    """Persiste preferências do sistema em JSON."""
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        with open(SISTEMA_CFG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
