"""
PDV - Ponto de Venda
Módulo de Notificações e Lembretes do Dia:
- Despesas atrasadas (boletos / cartão / contas a prazo vencidas e em aberto)
- Clientes com atraso no fiado/crédito
- Clientes ativos que ainda não realizaram pedido no dia atual
"""

from __future__ import annotations

import datetime
import json
import os
import unicodedata

from config import get_data_dir

DATA_DIR = get_data_dir()
NOTIF_CFG_FILE = os.path.join(DATA_DIR, "notificacoes_config.json")


def _norm_txt(raw: str | None) -> str:
    return " ".join(
        "".join(
            c for c in unicodedata.normalize("NFD", str(raw or ""))
            if unicodedata.category(c) != "Mn"
        ).lower().split()
    )


def _parse_dt_any(raw: str | None) -> datetime.datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    for fmt in (
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%y %H:%M:%S",
        "%d/%m/%y %H:%M",
        "%d/%m/%Y",
        "%d/%m/%y",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            return datetime.datetime.strptime(s, fmt)
        except Exception:
            pass
    return None


def _client_key(cid, nome: str) -> str:
    if cid is not None and str(cid).strip() != "":
        return f"id:{str(cid).strip()}"
    nm = _norm_txt(nome)
    return f"nm:{nm}" if nm else ""


def load_notificacoes_config() -> dict:
    """Lê preferências de lembretes (dispensados no dia e clientes silenciados)."""
    base = {
        "somente_padeiro": False,
        "dismissed_dates": {},
        "muted_clients": [],
    }
    if not os.path.exists(NOTIF_CFG_FILE):
        return base
    try:
        with open(NOTIF_CFG_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            base["somente_padeiro"] = bool(raw.get("somente_padeiro", False))
            dd = raw.get("dismissed_dates")
            if isinstance(dd, dict):
                today_iso = datetime.date.today().isoformat()
                # Mantém somente o dia atual (limpa histórico antigo automaticamente)
                if isinstance(dd.get(today_iso), list):
                    base["dismissed_dates"] = {today_iso: [str(x) for x in dd[today_iso]]}
            mc = raw.get("muted_clients")
            if isinstance(mc, list):
                base["muted_clients"] = [str(x) for x in mc if str(x or "").strip()]
    except Exception:
        pass
    return base


def _save_notificacoes_config(cfg: dict):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(NOTIF_CFG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def set_somente_padeiro(enabled: bool):
    cfg = load_notificacoes_config()
    cfg["somente_padeiro"] = bool(enabled)
    _save_notificacoes_config(cfg)


def dismiss_cliente_hoje(cliente_id, cliente_nome: str):
    """Dispensa o lembrete de pedido de um cliente somente para o dia de hoje."""
    key = _client_key(cliente_id, cliente_nome)
    if not key:
        return
    cfg = load_notificacoes_config()
    today_iso = datetime.date.today().isoformat()
    cur = list(cfg.get("dismissed_dates", {}).get(today_iso, []))
    if key not in cur:
        cur.append(key)
    cfg["dismissed_dates"] = {today_iso: cur}
    _save_notificacoes_config(cfg)


def restore_dismissed_hoje():
    """Reexibe todos os lembretes dispensados no dia de hoje."""
    cfg = load_notificacoes_config()
    cfg["dismissed_dates"] = {}
    _save_notificacoes_config(cfg)


def toggle_mute_cliente(cliente_id, cliente_nome: str, mute: bool = True):
    """Silencia ou reativa o lembrete diário de um cliente específico."""
    key = _client_key(cliente_id, cliente_nome)
    if not key:
        return
    cfg = load_notificacoes_config()
    cur = list(cfg.get("muted_clients") or [])
    if mute:
        if key not in cur:
            cur.append(key)
    else:
        cur = [x for x in cur if x != key]
    cfg["muted_clients"] = cur
    _save_notificacoes_config(cfg)


def restore_all_muted():
    """Reativa todos os clientes silenciados."""
    cfg = load_notificacoes_config()
    cfg["muted_clients"] = []
    _save_notificacoes_config(cfg)


def get_notificacoes_snapshot() -> dict:
    """
    Consolida alertas em tempo real:
    1) despesa_atrasada
    2) cliente_atraso
    3) cliente_sem_pedido_hoje
    """
    from data.financas_db import get_despesas_para_abater
    from data.clientes_credito_db import get_resumo_clientes
    from data.clientes_db import get_all_clientes
    from data.vendas_db import load_vendas, is_orcamento_record

    today = datetime.date.today()
    today_iso = today.isoformat()
    cfg = load_notificacoes_config()
    dismissed_today = set(cfg.get("dismissed_dates", {}).get(today_iso, []))
    muted_set = set(cfg.get("muted_clients") or [])
    only_padeiro = bool(cfg.get("somente_padeiro", False))

    items: list[dict] = []

    # ── 1. Despesas atrasadas ────────────────────────────────────────────────
    desp_atraso_total = 0.0
    desp_atraso_count = 0
    try:
        abertas = get_despesas_para_abater()
    except Exception:
        abertas = []

    for d in abertas:
        if d.get("permite_avulso") or not d.get("atrasada"):
            continue
        saldo = round(float(d.get("saldo_aberto") or 0.0), 2)
        if saldo <= 0.009:
            continue
        v_str = str(d.get("vencimento") or d.get("data") or "").strip()
        v_dt_obj = _parse_dt_any(v_str)
        dias_atr = max(1, (today - v_dt_obj.date()).days) if v_dt_obj else 1
        desp_atraso_count += 1
        desp_atraso_total = round(desp_atraso_total + saldo, 2)
        items.append({
            "uid": f"desp:{d.get('key')}",
            "kind": "despesa_atrasada",
            "priority": 1,
            "badge": "DESPESA ATRASADA",
            "titulo": str(d.get("titulo") or "Despesa em aberto"),
            "subtitulo": f"{d.get('meio_origem') or 'Conta'} • Venceu em {v_str} (há {dias_atr} {'dia' if dias_atr == 1 else 'dias'})",
            "detalhe": str(d.get("categoria_fin") or "Financeiro"),
            "valor": saldo,
            "dias_atraso": dias_atr,
            "vencimento": v_str,
            "target_key": d.get("key"),
        })

    # ── 2. Clientes com atraso (fiado > 30 dias / em atraso) ─────────────────
    cli_atraso_total = 0.0
    cli_atraso_count = 0
    try:
        rows_cli, _ = get_resumo_clientes()
    except Exception:
        rows_cli = []

    for r in rows_cli:
        if r.get("status") != "Em Atraso":
            continue
        saldo = round(float(r.get("saldo_devedor") or 0.0), 2)
        if saldo <= 0.009:
            continue
        cli_atraso_count += 1
        cli_atraso_total = round(cli_atraso_total + saldo, 2)
        tel = str(r.get("telefone") or "—")
        cat = str(r.get("categoria") or "Padrão")
        qtd_atr = int(r.get("atraso_qtd") or 1)
        p_d = int(r.get("prazo_atraso_dias") or 7)
        p_tp = "dias úteis" if str(r.get("prazo_atraso_tipo") or "").startswith("ute") else "dias"
        items.append({
            "uid": f"cli_atr:{_client_key(r.get('id'), r.get('nome') or '')}",
            "kind": "cliente_atraso",
            "priority": 2,
            "badge": "CLIENTE EM ATRASO",
            "titulo": str(r.get("nome") or "Cliente"),
            "subtitulo": f"{cat} • Tel: {tel} • {qtd_atr} {'nota vencida' if qtd_atr == 1 else 'notas vencidas'}",
            "detalhe": f"Prazo vencido ({p_d} {p_tp})",
            "valor": saldo,
            "cliente_id": r.get("id"),
            "cliente_nome": r.get("nome"),
            "cliente_obj": r.get("cliente"),
        })

    # ── 3. Clientes que ainda não pediram no dia atual ───────────────────────
    ordered_today_ids: set[str] = set()
    ordered_today_names: set[str] = set()
    last_order_by_id: dict[str, datetime.date] = {}
    last_order_by_name: dict[str, datetime.date] = {}

    try:
        vendas = load_vendas() or []
    except Exception:
        vendas = []

    for v in vendas:
        if not isinstance(v, dict) or is_orcamento_record(v):
            continue
        st_l = str(v.get("status") or "").strip().lower()
        if v.get("cancelada") or st_l.startswith("cancel"):
            continue
        vdt = _parse_dt_any(v.get("data_hora"))
        if vdt is None:
            continue
        vd = vdt.date()
        cid = v.get("cliente_id")
        cname = _norm_txt(v.get("cliente") or "")
        if vd == today:
            if cid is not None and str(cid).strip() != "":
                ordered_today_ids.add(str(cid).strip())
            if cname:
                ordered_today_names.add(cname)
        if cid is not None and str(cid).strip() != "":
            cid_s = str(cid).strip()
            if cid_s not in last_order_by_id or vd > last_order_by_id[cid_s]:
                last_order_by_id[cid_s] = vd
        if cname:
            if cname not in last_order_by_name or vd > last_order_by_name[cname]:
                last_order_by_name[cname] = vd

    sem_pedido_count = 0
    ordered_today_count = 0
    muted_list: list[dict] = []

    try:
        clientes = get_all_clientes(force_reload=True) or []
    except Exception:
        clientes = []

    for cli in clientes:
        if not isinstance(cli, dict):
            continue
        if not bool(cli.get("ativo", True)):
            continue
        cid = cli.get("id")
        nome = str(cli.get("nome") or "").strip()
        if not nome:
            continue
        if cid == 4 or nome.upper() == "CONSUMIDOR FINAL - PADRÃO":
            continue
        cat = str(cli.get("categoria") or "Padrão").strip()
        if only_padeiro and "padeir" not in cat.lower():
            continue

        ckey = _client_key(cid, nome)
        if ckey in muted_set:
            muted_list.append({"id": cid, "nome": nome, "key": ckey})
            continue

        cid_s = str(cid).strip() if cid is not None and str(cid).strip() != "" else ""
        nm_k = _norm_txt(nome)
        ja_pediu = (cid_s and cid_s in ordered_today_ids) or (nm_k and nm_k in ordered_today_names)
        if ja_pediu:
            ordered_today_count += 1
            continue

        if ckey in dismissed_today:
            continue

        last_dt = last_order_by_id.get(cid_s) if cid_s else None
        if last_dt is None and nm_k:
            last_dt = last_order_by_name.get(nm_k)

        if last_dt is None:
            last_txt = "Nenhum pedido registrado ainda"
        else:
            diff_d = (today - last_dt).days
            if diff_d == 1:
                last_txt = "Último pedido: ontem"
            elif diff_d > 1:
                last_txt = f"Último pedido: {last_dt.strftime('%d/%m/%Y')} (há {diff_d} dias)"
            else:
                last_txt = f"Último pedido: {last_dt.strftime('%d/%m/%Y')}"

        tel = str(cli.get("telefone_celular") or cli.get("telefone_comercial") or "").strip() or "Sem telefone"
        obs = str(cli.get("observacoes") or "").strip()
        sub_parts = [cat, tel, last_txt]
        sem_pedido_count += 1
        items.append({
            "uid": f"sem_ped:{ckey}",
            "kind": "cliente_sem_pedido_hoje",
            "priority": 3,
            "badge": "NÃO PEDIU HOJE",
            "titulo": nome,
            "subtitulo": " • ".join(sub_parts),
            "detalhe": obs if obs else "Lembrete diário de pedido",
            "valor": 0.0,
            "cliente_id": cid,
            "cliente_nome": nome,
            "cliente_obj": dict(cli),
        })

    items.sort(key=lambda x: (x.get("priority", 9), -float(x.get("dias_atraso") or 0), -float(x.get("valor") or 0), str(x.get("titulo") or "").lower()))

    return {
        "items": items,
        "counts": {
            "total": len(items),
            "despesa_atrasada": desp_atraso_count,
            "cliente_atraso": cli_atraso_count,
            "cliente_sem_pedido_hoje": sem_pedido_count,
            "ordered_today": ordered_today_count,
            "dismissed_today": len(dismissed_today),
            "muted": len(muted_list),
        },
        "totals": {
            "despesa_atrasada_val": desp_atraso_total,
            "cliente_atraso_val": cli_atraso_total,
        },
        "muted_clients": muted_list,
        "config": {
            "somente_padeiro": only_padeiro,
        },
    }


def get_notificacoes_badge_count() -> int:
    """Retorna total de notificações ativas para o badge da barra lateral."""
    try:
        return int(get_notificacoes_snapshot()["counts"]["total"])
    except Exception:
        return 0
