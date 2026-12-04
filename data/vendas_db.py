"""
PDV - Ponto de Venda
Repositório e Gerenciador de Vendas com persistência em JSON.
"""

import os
import json
import time
import datetime
from config import get_data_dir

DATA_DIR = get_data_dir()
DB_FILE = os.path.join(DATA_DIR, "vendas.json")

DEFAULT_VENDAS = [
    {
        "codigo": "1795272200022",
        "data_hora": "21/11/26 11:43",
        "cliente": "Consumidor Final - Padrão",
        "numero": 1,
        "valor": 22.90,
        "nota_fiscal": "Pendente",
        "vendedor": "Admin",
        "cpf_nota": "",
        "itens": [
            {
                "nome": "11 - Bolo Morango",
                "quantidade": 1.0,
                "preco": 22.90,
                "total": 22.90
            }
        ],
        "pagamentos": [
            {
                "forma": "Dinheiro",
                "valor": 22.90
            }
        ]
    }
]


def load_vendas() -> list[dict]:
    """Carrega a lista de vendas do arquivo JSON."""
    if not os.path.exists(DB_FILE):
        save_vendas(DEFAULT_VENDAS)
        return list(DEFAULT_VENDAS)
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            vendas = json.load(f)
            if isinstance(vendas, list):
                return vendas
            return list(DEFAULT_VENDAS)
    except Exception as e:
        print(f"[vendas_db] Erro ao carregar {DB_FILE}: {e}")
        return list(DEFAULT_VENDAS)


def save_vendas(vendas: list[dict]):
    """Salva a lista de vendas no arquivo JSON."""
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(vendas, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[vendas_db] Erro ao salvar {DB_FILE}: {e}")


def get_ultimas_vendas() -> list[dict]:
    """Retorna todas as vendas registradas."""
    return load_vendas()


def add_venda(sale_dict: dict) -> dict:
    """
    Registra uma nova venda finalizada.
    Gera código sequencial de 13 dígitos e número incremental.
    """
    vendas = load_vendas()

    # Gera número sequencial da venda
    maior_num = 0
    for v in vendas:
        try:
            num = int(v.get("numero", 0))
            if num > maior_num:
                maior_num = num
        except (ValueError, TypeError):
            pass
    next_num = maior_num + 1

    # Gera código da venda (13 dígitos estilo timestamp)
    codigo = sale_dict.get("codigo")
    if not codigo:
        codigo = str(int(time.time() * 1000))

    # Formata data/hora
    data_hora = sale_dict.get("data_hora")
    if not data_hora:
        now = datetime.datetime.now()
        data_hora = now.strftime("%d/%m/%y %H:%M")

    # Formata valor líquido
    valor = sale_dict.get("total_liquido", sale_dict.get("valor", 0.0))
    try:
        valor = float(valor)
    except (ValueError, TypeError):
        valor = 0.0

    cliente = sale_dict.get("cliente")
    if not cliente or str(cliente).strip() == "":
        cliente = "Consumidor Final - Padrão"

    nova_venda = {
        "codigo": str(codigo),
        "data_hora": str(data_hora),
        "cliente": str(cliente),
        "numero": next_num,
        "valor": round(valor, 2),
        "nota_fiscal": sale_dict.get("nota_fiscal", "Pendente"),
        "vendedor": sale_dict.get("vendedor", "Admin"),
        "cpf_nota": sale_dict.get("cpf_nota", ""),
        "itens": list(sale_dict.get("itens", [])),
        "pagamentos": list(sale_dict.get("pagamentos", [])),
    }

    # Insere no início (mais recente primeiro)
    vendas.insert(0, nova_venda)
    save_vendas(vendas)
    return nova_venda


def zerar_numeracao():
    """Zera a lista de vendas para reiniciar a contagem a partir de 1."""
    save_vendas([])


def cancelar_venda(codigo: str) -> bool:
    """Marca uma venda como cancelada pelo código, mantendo-a na lista."""
    vendas = load_vendas()
    updated = False
    for v in vendas:
        if str(v.get("codigo")) == str(codigo):
            v["status"] = "Cancelada"
            v["cancelada"] = True
            updated = True
            break
    if updated:
        save_vendas(vendas)
    return updated


def emitir_nota_fiscal(codigo: str) -> bool:
    """Atualiza o status da nota fiscal de uma venda para 'Emitida'."""
    vendas = load_vendas()
    updated = False
    for v in vendas:
        if str(v.get("codigo")) == str(codigo):
            v["nota_fiscal"] = "Emitida"
            updated = True
            break
    if updated:
        save_vendas(vendas)
    return updated

