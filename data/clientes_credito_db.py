"""
PDV - Ponto de Venda
Gerenciador de Crédito, Saldo Devedor e Recebimentos de Clientes.
Integra clientes (limite_credito/ativo), vendas a prazo (vendas_db) e recebimentos (clientes_credito.json).
"""

import os
import json
import datetime

from config import get_data_dir
from data.clientes_db import get_all_clientes
from data.vendas_db import load_vendas

DATA_DIR = get_data_dir()
DB_FILE = os.path.join(DATA_DIR, "clientes_credito.json")


def load_lancamentos() -> list[dict]:
    """Carrega lançamentos manuais e pagamentos de clientes do JSON."""
    if not os.path.exists(DB_FILE):
        return []
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_lancamentos(items: list[dict]):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def registrar_pagamento_cliente(
    cliente_id,
    valor: float,
    forma: str = "Dinheiro",
    obs: str = "",
    cliente_nome: str = "",
) -> dict:
    """Registra um pagamento abatendo o saldo devedor de um cliente."""
    items = load_lancamentos()
    next_id = max([int(it.get("id", 0)) for it in items if str(it.get("id", "")).isdigit()], default=0) + 1
    now_str = datetime.datetime.now().strftime("%d/%m/%y %H:%M")
    rec = {
        "id": next_id,
        "tipo": "pagamento",
        "cliente_id": cliente_id,
        "cliente_nome": str(cliente_nome or "").strip(),
        "valor": round(max(0.0, float(valor)), 2),
        "forma": str(forma or "Dinheiro").strip(),
        "obs": str(obs or "").strip(),
        "data_hora": now_str,
    }
    items.insert(0, rec)
    _save_lancamentos(items)
    return rec


def _parse_dt(dt_str: str) -> datetime.datetime | None:
    s = str(dt_str or "").strip()
    for fmt in ("%d/%m/%y %H:%M", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.datetime.strptime(s, fmt)
        except Exception:
            pass
    return None


def _is_venda_a_prazo(venda: dict) -> float:
    """Retorna o valor total pago na modalidade 'Venda a Prazo' nesta venda."""
    if venda.get("cancelada") or str(venda.get("status", "")).strip().lower() == "cancelada":
        return 0.0
    total = 0.0
    for pg in venda.get("pagamentos") or []:
        forma = str(pg.get("forma") or "").strip().lower()
        if "prazo" in forma or "fiado" in forma or "credi" in forma:
            try:
                total += float(pg.get("valor") or 0.0)
            except Exception:
                pass
    return round(total, 2)


def get_historico_cliente(cliente_id, cliente_nome: str = "") -> list[dict]:
    """Retorna histórico unificado (compras a prazo e pagamentos) ordenado do mais recente ao mais antigo."""
    nome_norm = str(cliente_nome or "").strip().lower()
    hist = []

    for v in load_vendas():
        v_prazo = _is_venda_a_prazo(v)
        if v_prazo <= 0:
            continue
        v_cid = v.get("cliente_id")
        v_nome = str(v.get("cliente") or "").strip().lower()
        if (cliente_id is not None and v_cid == cliente_id) or (nome_norm and v_nome == nome_norm):
            hist.append({
                "tipo": "compra_prazo",
                "data_hora": str(v.get("data_hora") or ""),
                "descricao": f"Venda #{v.get('numero', v.get('codigo', ''))} (A Prazo)",
                "forma": "Venda a Prazo",
                "valor": v_prazo,
            })

    for it in load_lancamentos():
        it_cid = it.get("cliente_id")
        it_nome = str(it.get("cliente_nome") or "").strip().lower()
        if (cliente_id is not None and it_cid == cliente_id) or (nome_norm and it_nome == nome_norm):
            tipo = it.get("tipo", "pagamento")
            hist.append({
                "tipo": tipo,
                "data_hora": str(it.get("data_hora") or ""),
                "descricao": it.get("obs") or ("Recebimento de cliente" if tipo == "pagamento" else "Lançamento a prazo"),
                "forma": str(it.get("forma") or "Dinheiro"),
                "valor": round(float(it.get("valor") or 0.0), 2),
            })

    hist.sort(key=lambda r: _parse_dt(r.get("data_hora", "")) or datetime.datetime.min, reverse=True)
    return hist


def get_resumo_clientes() -> tuple[list[dict], dict]:
    """
    Calcula o resumo financeiro por cliente e os KPIs consolidados.
    Retorna (linhas_resumo, kpis_dict).
    """
    clientes = list(get_all_clientes())
    vendas = load_vendas()
    lancs = load_lancamentos()
    now = datetime.datetime.now()

    prazo_by_id = {}
    prazo_by_nome = {}
    oldest_prazo_id = {}
    oldest_prazo_nome = {}

    for v in vendas:
        v_prazo = _is_venda_a_prazo(v)
        if v_prazo <= 0:
            continue
        v_cid = v.get("cliente_id")
        v_nome = str(v.get("cliente") or "").strip().lower()
        dt = _parse_dt(v.get("data_hora", ""))
        if v_cid is not None:
            prazo_by_id[v_cid] = prazo_by_id.get(v_cid, 0.0) + v_prazo
            if dt and (v_cid not in oldest_prazo_id or dt < oldest_prazo_id[v_cid]):
                oldest_prazo_id[v_cid] = dt
        elif v_nome:
            prazo_by_nome[v_nome] = prazo_by_nome.get(v_nome, 0.0) + v_prazo
            if dt and (v_nome not in oldest_prazo_nome or dt < oldest_prazo_nome[v_nome]):
                oldest_prazo_nome[v_nome] = dt

    pago_by_id = {}
    pago_by_nome = {}
    extra_debito_id = {}
    extra_debito_nome = {}

    for it in lancs:
        val = float(it.get("valor") or 0.0)
        cid = it.get("cliente_id")
        cname = str(it.get("cliente_nome") or "").strip().lower()
        if it.get("tipo", "pagamento") == "pagamento":
            if cid is not None:
                pago_by_id[cid] = pago_by_id.get(cid, 0.0) + val
            elif cname:
                pago_by_nome[cname] = pago_by_nome.get(cname, 0.0) + val
        else:
            if cid is not None:
                extra_debito_id[cid] = extra_debito_id.get(cid, 0.0) + val
            elif cname:
                extra_debito_nome[cname] = extra_debito_nome.get(cname, 0.0) + val

    rows = []
    total_devedor = 0.0
    clientes_ativos = 0
    clientes_com_debito = 0
    maior_saldo = 0.0
    maior_cliente = ""

    for cli in clientes:
        cid = cli.get("id")
        nome = str(cli.get("nome") or "Cliente sem nome").strip()
        nome_k = nome.lower()
        ativo = bool(cli.get("ativo", True))
        if ativo:
            clientes_ativos += 1

        try:
            limite = max(0.0, float(cli.get("limite_credito", cli.get("limite_prazo", 0.0)) or 0.0))
        except Exception:
            limite = 0.0

        deb = (prazo_by_id.get(cid, 0.0) if cid is not None else 0.0) + prazo_by_nome.get(nome_k, 0.0)
        deb += (extra_debito_id.get(cid, 0.0) if cid is not None else 0.0) + extra_debito_nome.get(nome_k, 0.0)
        pag = (pago_by_id.get(cid, 0.0) if cid is not None else 0.0) + pago_by_nome.get(nome_k, 0.0)
        saldo = max(0.0, round(deb - pag, 2))

        if saldo > 0:
            clientes_com_debito += 1
            total_devedor += saldo
            if saldo > maior_saldo:
                maior_saldo = saldo
                maior_cliente = nome

        old_dt = oldest_prazo_id.get(cid) if cid is not None else oldest_prazo_nome.get(nome_k)
        if old_dt is None and nome_k in oldest_prazo_nome:
            old_dt = oldest_prazo_nome[nome_k]

        em_atraso = bool(saldo > 0 and ((old_dt is not None and (now - old_dt).days > 30) or cli.get("atraso")))
        if saldo <= 0:
            status = "Em Dia"
        elif em_atraso:
            status = "Em Atraso"
        else:
            status = "Em Aberto"

        phone = str(cli.get("telefone_celular") or cli.get("telefone_comercial") or "").strip() or "—"
        rows.append({
            "id": cid,
            "nome": nome,
            "telefone": phone,
            "cpf": str(cli.get("cpf") or cli.get("identificador") or "").strip(),
            "ativo": ativo,
            "limite_prazo": limite,
            "saldo_devedor": saldo,
            "limite_disponivel": max(0.0, round(limite - saldo, 2)),
            "status": status,
            "cliente": cli,
        })

    rows.sort(key=lambda r: (-r["saldo_devedor"], -r["limite_prazo"], r["nome"].lower()))

    kpis = {
        "total_devedor": round(total_devedor, 2),
        "clientes_ativos": clientes_ativos,
        "clientes_inativos": max(0, len(clientes) - clientes_ativos),
        "clientes_com_debito": clientes_com_debito,
        "maior_saldo": round(maior_saldo, 2),
        "maior_saldo_cliente": maior_cliente or "Nenhum débito em aberto",
    }
    return rows, kpis
