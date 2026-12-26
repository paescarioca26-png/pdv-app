"""
PDV - Ponto de Venda
Módulo: Banco de Dados e Gerenciador de Atalhos de Teclado
- Gerencia todos os atalhos do sistema com persistência em data/atalhos.json
- Notifica listeners (HomePage, Main/PDVApp, AtalhosPage) quando qualquer atalho for alterado
- Permite mapeamento dinâmico de teclas e atualização em tempo real de cards e atalhos globais
"""

import os
import sys
import json
import copy
from config import get_data_dir

DATA_DIR = get_data_dir()
ATALHOS_FILE = os.path.join(DATA_DIR, "atalhos.json")

# ─────────────────────────────────────────────────────────────────────────────
# Base de Dados Oficial Padrão de Atalhos (Fiel ao ConnectPlug)
# ─────────────────────────────────────────────────────────────────────────────

DEFAULT_ATALHOS_DATA = [
    {
        "categoria": "Atalhos gerais",
        "descricao": "Estes atalhos estão disponíveis para serem usados em todo o PDV.",
        "itens": [
            {"acao": "Voltar para o início", "teclas": ["Home"], "id": "home"},
            {"acao": "Abrir suporte", "teclas": ["F1"], "id": "suporte"},
            {"acao": "Ir para o fechamento de caixa", "teclas": ["Ctrl", "+", "F12"], "id": "fechar_caixa"},
            {"acao": "Voltar para a tela anterior", "teclas": ["Shift", "+", "Esc"], "id": "voltar"},
            {"acao": "Fechar popup / cancelar ação atual", "teclas": ["Esc"], "id": "sair"},
            {"acao": "Abrir / Fechar a barra lateral", "teclas": ["End"], "id": "toggle_sidebar"},
        ]
    },
    {
        "categoria": "Início",
        "descricao": "Atalhos da tela inicial do PDV quando o caixa está aberto.",
        "itens": [
            {"acao": "Abrir tela do balcão", "teclas": ["B"], "id": "balcao"},
            {"acao": "Abrir janela do cliente", "teclas": ["F8"], "id": "clientes"},
            {"acao": "Abrir janela do vendedor", "teclas": ["F9"], "id": "vendedor"},
            {"acao": "Abrir tela de últimas vendas", "teclas": ["U"], "id": "ultimas_vendas"},
            {"acao": "Realizar sangria / reforço (Gaveta)", "teclas": ["S"], "id": "sangria_reforco"},
            {"acao": "Abrir Configurações", "teclas": ["Ç"], "id": "config"},
            {"acao": "Abrir as configurações de atalhos", "teclas": ["F10"], "id": "atalhos"},
            {"acao": "Abrir área administrativa", "teclas": ["F11"], "id": "area_admin"},
            {"acao": "Abrir Delivery (Em breve)", "teclas": ["D"], "id": "delivery"},
            {"acao": "Abrir Pedidos delivery (Em breve)", "teclas": ["W"], "id": "pedidos_delivery"},
        ]
    },
    {
        "categoria": "Balcão",
        "descricao": "Atalhos da tela de vendas e carrinho no Balcão.",
        "itens": [
            {"acao": "Ir para a tela de pagamento", "teclas": ["F2"], "id": "balcao_pagamento"},
            {"acao": "Abrir observação da venda", "teclas": ["F4"], "id": "balcao_obs"},
            {"acao": "Informar CPF / CNPJ na nota", "teclas": ["F6"], "id": "balcao_cpf"},
            {"acao": "Alternar CPF / CNPJ", "teclas": ["F7"], "id": "balcao_doc_toggle"},
            {"acao": "Inserir quantidade padrão do próximo produto", "teclas": ["F10"], "id": "balcao_qtd"},
            {"acao": "Abandonar venda (limpar carrinho)", "teclas": ["Ctrl", "+", "Del"], "id": "balcao_abandonar"},
            {"acao": "Abrir configurações do caixa", "teclas": ["Ctrl", "+", "Shift", "+", "Q"], "id": "balcao_config"},
        ]
    },
    {
        "categoria": "Pagamento",
        "descricao": "Atalhos da tela de recebimento e finalização da venda.",
        "itens": [
            {"acao": "Finalizar venda / Gerar orçamento", "teclas": ["F2"], "id": "pagto_finalizar"},
            {"acao": "Receber valor digitado / Confirmar", "teclas": ["Enter"], "id": "pagto_receber"},
            {"acao": "Receber valor total restante", "teclas": ["Insert"], "id": "pagto_receber_total"},
            {"acao": "Limpar valor digitado", "teclas": ["C"], "id": "pagto_limpar"},
            {"acao": "Abrir observação da venda", "teclas": ["F4"], "id": "pagto_obs"},
            {"acao": "Informar CPF / CNPJ na nota", "teclas": ["F6"], "id": "pagto_cpf"},
            {"acao": "Alternar CPF / CNPJ", "teclas": ["F7"], "id": "pagto_doc_toggle"},
            {"acao": "Forma de pagamento anterior", "teclas": ["▲"], "id": "pagto_forma_ant"},
            {"acao": "Próxima forma de pagamento", "teclas": ["▼"], "id": "pagto_forma_prox"},
        ]
    },
    {
        "categoria": "Final da venda",
        "descricao": "Atalhos da tela de venda finalizada com sucesso.",
        "itens": [
            {"acao": "Voltar para o início", "teclas": ["Home"], "id": "final_home"},
            {"acao": "Ir para o balcão", "teclas": ["B"], "id": "final_balcao"},
            {"acao": "Gerar nota", "teclas": ["F6"], "id": "final_gerar_nota"},
        ]
    },
    {
        "categoria": "Últimas vendas",
        "descricao": "Atalhos da listagem de vendas e orçamentos realizados.",
        "itens": [
            {"acao": "Focar campo de busca", "teclas": ["Ctrl", "+", "F"], "id": "uv_buscar"},
            {"acao": "Abrir / Fechar filtros por período", "teclas": ["F5"], "id": "uv_filtros"},
            {"acao": "Zerar numeração de vendas", "teclas": ["F9"], "id": "uv_zerar"},
            {"acao": "Página anterior", "teclas": ["◀"], "id": "uv_pag_ant"},
            {"acao": "Próxima página", "teclas": ["▶"], "id": "uv_pag_prox"},
        ]
    },
    {
        "categoria": "Gaveta (Sangria / Reforço)",
        "descricao": "Atalhos das abas de sangria, reforço e histórico da gaveta.",
        "itens": [
            {"acao": "Confirmar sangria / reforço", "teclas": ["F2"], "id": "gaveta_confirmar"},
            {"acao": "Selecionar aba Sangria", "teclas": ["F3"], "id": "gaveta_sangria"},
            {"acao": "Selecionar aba Reforço", "teclas": ["F4"], "id": "gaveta_reforco"},
        ]
    },
    {
        "categoria": "Fechamento de caixa",
        "descricao": "Atalhos do fechamento e do resumo do caixa.",
        "itens": [
            {"acao": "Confirmar fechamento de caixa", "teclas": ["F2"], "id": "fechar_confirmar"},
            {"acao": "Reimprimir resumo do fechamento", "teclas": ["F6"], "id": "resumo_reimprimir"},
            {"acao": "Finalizar resumo do fechamento", "teclas": ["Enter"], "id": "resumo_finalizar"},
        ]
    },
    {
        "categoria": "Configurações e Atalhos",
        "descricao": "Atalhos das telas de Configurações e Guia de Atalhos.",
        "itens": [
            {"acao": "Aba anterior em Configurações", "teclas": ["F3"], "id": "cfg_aba_ant"},
            {"acao": "Próxima aba em Configurações", "teclas": ["F4"], "id": "cfg_aba_prox"},
            {"acao": "Buscar na tela de Atalhos", "teclas": ["Ctrl", "+", "F"], "id": "atalhos_buscar"},
            {"acao": "Restaurar atalhos padrão", "teclas": ["F2"], "id": "atalhos_restaurar"},
        ]
    },
    {
        "categoria": "Área administrativa",
        "descricao": "Atalhos de cadastros de produtos, cupons, compras, clientes, relatórios e finanças.",
        "itens": [
            {"acao": "Novo cadastro / lançamento na tela ativa", "teclas": ["F2"], "id": "admin_novo"},
            {"acao": "Focar campo de busca na lista ativa", "teclas": ["Ctrl", "+", "F"], "id": "admin_buscar"},
        ]
    },
    {
        "categoria": "Clientes e Cadastro de Cliente",
        "descricao": "Atalhos do modal de seleção e da tela de cadastro/edição de cliente.",
        "itens": [
            {"acao": "Inserir um novo cliente (no modal de clientes)", "teclas": ["Insert"], "id": "janela_cli_novo"},
            {"acao": "Salvar o cliente", "teclas": ["F2"], "id": "salvar_cliente"},
            {"acao": "Salvar e selecionar o cliente", "teclas": ["F3"], "id": "salvar_sel_cliente"},
        ]
    },
]


# ─────────────────────────────────────────────────────────────────────────────
# Gerenciamento de Persistência e Notificações
# ─────────────────────────────────────────────────────────────────────────────

_listeners = []
_custom_shortcuts_cache = None


def register_listener(callback):
    """Registra uma função callback que será invocada sempre que um atalho for alterado."""
    if callback not in _listeners:
        _listeners.append(callback)


def _notify_listeners():
    for cb in list(_listeners):
        try:
            cb()
        except Exception:
            pass


def _load_custom_shortcuts() -> dict:
    global _custom_shortcuts_cache
    if _custom_shortcuts_cache is not None:
        return _custom_shortcuts_cache

    if os.path.exists(ATALHOS_FILE):
        try:
            with open(ATALHOS_FILE, "r", encoding="utf-8") as f:
                _custom_shortcuts_cache = json.load(f)
                return _custom_shortcuts_cache
        except Exception:
            pass
    _custom_shortcuts_cache = {}
    return _custom_shortcuts_cache


def _save_custom_shortcuts(data: dict):
    global _custom_shortcuts_cache
    _custom_shortcuts_cache = data
    try:
        with open(ATALHOS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("atalhos")
    except Exception:
        pass
    _notify_listeners()


def get_all_atalhos() -> list[dict]:
    """Retorna toda a base de dados de atalhos mesclando os padrões com customizações salvas."""
    custom = _load_custom_shortcuts()
    res = copy.deepcopy(DEFAULT_ATALHOS_DATA)
    for cat in res:
        for item in cat.get("itens", []):
            item_id = item.get("id")
            if item_id and item_id in custom:
                item["teclas"] = list(custom[item_id])
    return res


def get_shortcut_keys(action_id: str) -> list[str]:
    """Retorna as teclas configuradas para uma ação específica (ex: ['8'] ou ['Ctrl', '+', 'F12'])."""
    custom = _load_custom_shortcuts()
    if action_id in custom:
        return list(custom[action_id])
    for cat in DEFAULT_ATALHOS_DATA:
        for it in cat.get("itens", []):
            if it.get("id") == action_id:
                return list(it.get("teclas", []))
    return []


def get_shortcut_display(action_id: str) -> str:
    """Retorna o texto formatado para badges ou cards na interface (ex: '(8)', '(F8)', '(B)')."""
    keys = get_shortcut_keys(action_id)
    if not keys:
        return ""
    joined = " ".join(keys)
    return f"({joined})"


def save_shortcut(action_id: str, new_keys: list[str]):
    """Atualiza e persiste o novo atalho de uma ação."""
    custom = dict(_load_custom_shortcuts())
    custom[action_id] = list(new_keys)
    _save_custom_shortcuts(custom)


def reset_to_defaults():
    """Restaura todos os atalhos para os valores originais do sistema."""
    _save_custom_shortcuts({})


# ─────────────────────────────────────────────────────────────────────────────
# Normalização e Comparação de Eventos de Teclado
# ─────────────────────────────────────────────────────────────────────────────

def normalize_key_combo(keys: list[str]) -> str:
    """Converte lista de teclas (ex: ['Ctrl', '+', 'F12'] ou ['8']) para string canônica comparável."""
    if not keys:
        return ""
    tokens = [k.upper().strip() for k in keys if k.strip() and k.strip() != "+"]
    # Garante ordem canônica: CTRL, ALT, SHIFT e depois a tecla principal
    modifiers = []
    main_keys = []
    for t in tokens:
        if t in ("CONTROL", "CTRL"):
            modifiers.append("CTRL")
        elif t in ("ALT",):
            modifiers.append("ALT")
        elif t in ("SHIFT",):
            modifiers.append("SHIFT")
        else:
            # Mapeamentos comuns
            if t.startswith("KP_") and len(t) == 4 and t[3].isdigit():
                main_keys.append(t[3])
            elif t in ("KP_ENTER", "RETURN", "ENTER"):
                main_keys.append("ENTER")
            elif t in ("KP_DELETE", "DELETE", "DEL"):
                main_keys.append("DEL")
            elif t in ("ESCAPE", "ESC"):
                main_keys.append("ESC")
            elif t in ("CEDILLA", "CCEDILLA"):
                main_keys.append("Ç")
            else:
                main_keys.append(t)
    return "+".join(sorted(set(modifiers)) + main_keys)


def normalize_event(event) -> str:
    """Converte um evento de teclado do Tkinter para string canônica comparável."""
    keysym = getattr(event, "keysym", "") or ""
    state = getattr(event, "state", 0) or 0

    ctrl = bool(state & 0x0004)
    shift = bool(state & 0x0001)
    if sys.platform == "win32":
        alt = bool(state & 0x20000)
    else:
        alt = bool(state & 0x20000) or bool(state & 0x0008)

    # Teclas modificadoras sozinhas não formam atalho
    if keysym in ("Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R"):
        return ""

    modifiers = []
    if ctrl:
        modifiers.append("CTRL")
    if alt:
        modifiers.append("ALT")
    if shift and keysym not in ("Shift_L", "Shift_R"):
        modifiers.append("SHIFT")

    k = keysym.upper()
    if k.startswith("KP_") and len(k) == 4 and k[3].isdigit():
        k = k[3]
    elif k in ("ESCAPE", "ESC"):
        k = "ESC"
    elif k in ("RETURN", "ENTER", "KP_ENTER"):
        k = "ENTER"
    elif k in ("CEDILLA", "CCEDILLA"):
        k = "Ç"
    elif k in ("DELETE", "DEL", "KP_DELETE"):
        k = "DEL"

    parts = sorted(set(modifiers))
    if k not in parts:
        parts.append(k)

    return "+".join(parts)


def get_active_shortcut_map() -> dict[str, str]:
    """
    Retorna um dicionário mapeando cada string canônica de atalho
    para o seu respectivo ID de ação.
    Exemplo: {'F8': 'clientes', '8': 'clientes', 'B': 'balcao'}
    """
    all_data = get_all_atalhos()
    res = {}
    for cat in all_data:
        for it in cat.get("itens", []):
            item_id = it.get("id")
            teclas = it.get("teclas", [])
            combo = normalize_key_combo(teclas)
            if combo and item_id:
                res[combo] = item_id
                # Se for letra com acento/ç
                if combo == "Ç":
                    res["CEDILLA"] = item_id
    return res
