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

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
ATALHOS_FILE = os.path.join(DATA_DIR, "atalhos.json")

# ─────────────────────────────────────────────────────────────────────────────
# Base de Dados Oficial Padrão de Atalhos (Fiel ao ConnectPlug)
# ─────────────────────────────────────────────────────────────────────────────

DEFAULT_ATALHOS_DATA = [
    {
        "categoria": "Atalhos gerais",
        "descricao": "Estes atalhos estarão disponíveis para serem usados em todo o PDV.",
        "itens": [
            {"acao": "Voltar para o início", "teclas": ["Home"], "id": "home"},
            {"acao": "Abrir chat com suporte", "teclas": ["F1"], "id": "suporte"},
            {"acao": "Abrir janela do cliente", "teclas": ["F8"], "id": "clientes"},
            {"acao": "Abrir janela do vendedor", "teclas": ["F9"], "id": "vendedor"},
            {"acao": "Abrir modal para edição de status do pedido", "teclas": ["Alt", "+", "X"], "id": "status_pedido"},
            {"acao": "Ir para o fechamento de caixa", "teclas": ["Ctrl", "+", "F12"], "id": "fechar_caixa"},
            {"acao": "Cima", "teclas": ["▲"], "id": "cima"},
            {"acao": "Baixo", "teclas": ["▼"], "id": "baixo"},
            {"acao": "Esquerda", "teclas": ["◀"], "id": "esquerda"},
            {"acao": "Direita", "teclas": ["▶"], "id": "direita"},
            {"acao": "Voltar para a tela anterior", "teclas": ["Shift", "+", "Esc"], "id": "voltar"},
            {"acao": "Ir para o item anterior", "teclas": ["F3"], "id": "item_anterior"},
            {"acao": "Ir para o próximo item", "teclas": ["F4"], "id": "item_proximo"},
            {"acao": "Sair da ação", "teclas": ["Esc"], "id": "sair"},
            {"acao": "Confirmar a etapa de uma ação", "teclas": ["Enter"], "id": "confirmar_etapa"},
            {"acao": "Confirmar / Finalizar ação", "teclas": ["F2"], "id": "confirmar_acao"},
            {"acao": "Abrir / Fechar console", "teclas": ["Ctrl", "+", "Shift", "+", "C"], "id": "console"},
            {"acao": "Acesso de suporte", "teclas": ["Ctrl", "+", "Shift", "+", "F11"], "id": "suporte_remoto"},
            {"acao": "Abrir gaveta", "teclas": ["Ctrl", "+", "G"], "id": "abrir_gaveta"},
            {"acao": "Abrir Menu Fiscal", "teclas": ["F12"], "id": "menu_fiscal"},
            {"acao": "Sincronizar", "teclas": ["Ctrl", "+", "S"], "id": "sincronizar"},
            {"acao": "Selecionar elemento", "teclas": ["Enter"], "id": "selecionar_elem"},
            {"acao": "Cancelar seleção", "teclas": ["Esc"], "id": "cancelar_sel"},
            {"acao": "Alternar entre adicionar e remover", "teclas": ["Ctrl", "+", "Tab"], "id": "alternar_add_rem"},
            {"acao": "Abrir / Fechar a barra lateral", "teclas": ["End"], "id": "toggle_sidebar"},
            {"acao": "Imprimir", "teclas": ["Ctrl", "+", "P"], "id": "imprimir"},
            {"acao": "Copiar item", "teclas": ["Ctrl", "+", "C"], "id": "copiar_item"},
        ]
    },
    {
        "categoria": "Início",
        "descricao": "Esta é a tela inicial do pdv quando o caixa está aberto.",
        "itens": [
            {"acao": "Abrir tela do delivery", "teclas": ["D"], "id": "delivery"},
            {"acao": "Abrir tela do balcão", "teclas": ["B"], "id": "balcao"},
            {"acao": "Realizar sangria / reforço", "teclas": ["S"], "id": "sangria_reforco"},
            {"acao": "Abrir tela de últimas vendas", "teclas": ["U"], "id": "ultimas_vendas"},
            {"acao": "Abrir tela de vendas delivery", "teclas": ["W"], "id": "pedidos_delivery"},
            {"acao": "Abrir janela de crédito dos clientes", "teclas": ["C"], "id": "credito_clientes"},
            {"acao": "Abrir Crediário", "teclas": ["F"], "id": "crediario"},
            {"acao": "Abrir tela dos atendimentos", "teclas": ["A"], "id": "atendimentos"},
            {"acao": "Abrir tela das comandas", "teclas": ["Q"], "id": "comandas"},
            {"acao": "Abrir Painel de Senha", "teclas": ["E"], "id": "painel_senha"},
            {"acao": "Abrir tela das mesas", "teclas": ["M"], "id": "mesas"},
            {"acao": "Abrir tela do KDS", "teclas": ["K"], "id": "kds"},
            {"acao": "Abrir vendas em dinheiro do auto atendimento", "teclas": ["T"], "id": "auto_atendimento"},
            {"acao": "Abrir Consignado", "teclas": ["G"], "id": "consignado"},
            {"acao": "Abrir devolução", "teclas": ["V"], "id": "devolucao"},
            {"acao": "Abrir Configurações", "teclas": ["Ç"], "id": "config"},
            {"acao": "Abrir as configurações de atalhos", "teclas": ["F10"], "id": "atalhos"},
            {"acao": "Abrir área administrativa", "teclas": ["F11"], "id": "area_admin"},
            {"acao": "Abrir os consumos pendentes", "teclas": ["P"], "id": "consumos_pendentes"},
        ]
    },
    {
        "categoria": "Balcão / Delivery",
        "descricao": "Esta é a tela de seleção de produtos do modulo de balcão e delivery.",
        "itens": [
            {"acao": "Selecionar uma categoria", "teclas": ["Insert"], "id": "sel_categoria"},
            {"acao": "Abrir as configurações do balcão", "teclas": ["Ctrl", "+", "Shift", "+", "Q"], "id": "config_balcao"},
            {"acao": "Abandonar venda", "teclas": ["Ctrl", "+", "Del"], "id": "abandonar_venda"},
            {"acao": "Abrir comanda", "teclas": ["F3"], "id": "comanda_balcao"},
            {"acao": "Abrir consignado", "teclas": ["Ctrl", "+", "F3"], "id": "consignado_balcao"},
            {"acao": "Alternar produtos / comandas", "teclas": ["Shift"], "id": "alternar_prod_com"},
            {"acao": "Alternar produtos / Vouchers", "teclas": ["Ctrl", "+", "Shift", "+", "V"], "id": "alternar_vouchers"},
            {"acao": "Focar no carrinho", "teclas": ["Ctrl", "+", "P"], "id": "focar_carrinho"},
            {"acao": "Abrir modal de quantidade padrão", "teclas": ["F10"], "id": "modal_qtd"},
            {"acao": "Últimas compras do cliente", "teclas": ["Ctrl", "+", "U"], "id": "ultimas_compras"},
        ]
    },
    {
        "categoria": "Pagamento",
        "descricao": "Esta é a tela de pagamento da venda.",
        "itens": [
            {"acao": "Finalizar após a entrega", "teclas": ["F3"], "id": "finalizar_entrega"},
            {"acao": "Abrir comanda", "teclas": ["F3"], "id": "comanda_pagto"},
            {"acao": "Escolher forma de pagamento", "teclas": ["1..9"], "id": "forma_pagto"},
            {"acao": "Abrir configurações de pagamento", "teclas": ["Ctrl", "+", "Shift", "+", "Q"], "id": "config_pagto"},
            {"acao": "Enviar nota fiscal por email", "teclas": ["Ctrl", "+", "Shift", "+", "E"], "id": "email_nf"},
        ]
    },
    {
        "categoria": "Final da venda",
        "descricao": "Esta é a tela de conclusão de venda.",
        "itens": [
            {"acao": "Ir para os atendimentos", "teclas": ["A"], "id": "final_atendimentos"},
            {"acao": "Ir para o delivery", "teclas": ["D"], "id": "final_delivery"},
            {"acao": "Ir para o balcão", "teclas": ["B"], "id": "final_balcao"},
            {"acao": "Imprimir pedidos", "teclas": ["F4"], "id": "final_imprimir_pedidos"},
            {"acao": "Gerar nota", "teclas": ["F6"], "id": "final_gerar_nota"},
            {"acao": "Imprimir relatório gerencial", "teclas": ["F7"], "id": "final_relatorio"},
            {"acao": "Imprimir cupom de troca", "teclas": ["F8"], "id": "final_cupom_troca"},
        ]
    },
    {
        "categoria": "Cadastrar / Editar cliente",
        "descricao": "Esta é a tela de cadastro/edição de cliente.",
        "itens": [
            {"acao": "Salvar o cliente", "teclas": ["F2"], "id": "salvar_cliente"},
            {"acao": "Salvar e selecionar o cliente", "teclas": ["F3"], "id": "salvar_sel_cliente"},
        ]
    },
    {
        "categoria": "Vendas delivery",
        "descricao": "Esta é a tela de listagem de pedidos delivery.",
        "itens": [
            {"acao": "Edita o pedido", "teclas": ["F3"], "id": "edita_pedido"},
            {"acao": "Aceita o pedido", "teclas": ["F2"], "id": "aceita_pedido"},
            {"acao": "Alterar Status", "teclas": ["F2"], "id": "alterar_status"},
            {"acao": "Confirma o recebimento do pedido", "teclas": ["F8"], "id": "confirma_recebimento"},
            {"acao": "Abrir os detalhes do pedido", "teclas": ["Enter"], "id": "detalhes_pedido"},
            {"acao": "Cancela pedido", "teclas": ["Ctrl", "+", "Del"], "id": "cancela_pedido"},
            {"acao": "Alterna entre Informações / Produtos", "teclas": ["Tab"], "id": "alterna_info_prod"},
            {"acao": "Foca no campo de busca", "teclas": ["Tab"], "id": "foca_busca_delivery"},
            {"acao": "Confirma edição do pedido", "teclas": ["Insert"], "id": "confirma_edicao_pedido"},
        ]
    },
    {
        "categoria": "Consumos Pendentes",
        "descricao": "Esta é a tela de consumos pendentes para integração TAP.",
        "itens": [
            {"acao": "Alterna entre Consumos e Pedidos", "teclas": ["Tab"], "id": "alterna_consumos"},
            {"acao": "Gera venda do consumo", "teclas": ["F6"], "id": "gera_venda_consumo"},
            {"acao": "Aplica desconto ao consumo", "teclas": ["Ctrl", "+", "D"], "id": "desconto_consumo"},
        ]
    },
    {
        "categoria": "Painel de Senha",
        "descricao": "Esta é a tela do painel de senha.",
        "itens": [
            {"acao": "Abrir em Tela Cheia", "teclas": ["F11"], "id": "senha_fullscreen"},
            {"acao": "Alternar entre Colunas", "teclas": ["Tab"], "id": "senha_colunas"},
        ]
    },
    {
        "categoria": "Janela de Produtos/Combos",
        "descricao": "Está é a modal de edição de produto/combo.",
        "itens": [
            {"acao": "Ir para o próximo produto", "teclas": ["F5"], "id": "prod_proximo"},
            {"acao": "Ir para o produto anterior", "teclas": ["F6"], "id": "prod_anterior"},
            {"acao": "Editar quantidade", "teclas": ["Ctrl", "+", "U"], "id": "prod_qtd"},
        ]
    },
    {
        "categoria": "Janela de clientes",
        "descricao": "Está é a modal de seleção de cliente.",
        "itens": [
            {"acao": "Inserir um novo cliente", "teclas": ["Insert"], "id": "janela_cli_novo"},
            {"acao": "Mudar para modo delivery", "teclas": ["F5"], "id": "janela_cli_delivery"},
            {"acao": "Mudar para modo retirada", "teclas": ["F6"], "id": "janela_cli_retirada"},
        ]
    },
    {
        "categoria": "Barra superior do KDS",
        "descricao": "Esta barra só é visível no KDS.",
        "itens": [
            {"acao": "Alterna entre cozinha e balcão do KDS", "teclas": ["Tab"], "id": "kds_alternar"},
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
