"""
PDV - Ponto de Venda
Repositório de Lançamentos Financeiros (Despesas manuais e Pagamentos de Fatura)
Persistência em data/financas_lancamentos.json.
"""

import calendar
import datetime
import json
import os
from config import get_data_dir
from data.compras_db import get_all_compras

DATA_DIR = get_data_dir()
FINANCAS_FILE = os.path.join(DATA_DIR, "financas_lancamentos.json")

_memory_financas = None
_sig_financas = None
_recorr_sync_date = None


def _file_sig(path: str):
    try:
        st = os.stat(path)
        return (int(st.st_mtime_ns), int(st.st_size))
    except Exception:
        return None


def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def _persist_financas(items: list[dict]):
    global _memory_financas, _sig_financas, _recorr_sync_date
    _ensure_data_dir()
    with open(FINANCAS_FILE, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    _memory_financas = items
    _sig_financas = _file_sig(FINANCAS_FILE)
    _recorr_sync_date = datetime.date.today()
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("financas_lancamentos")
    except Exception:
        pass


def _build_recorrencia_occ(tpl: dict, m_idx: int, occ_dt: datetime.date, meses_total: int, occ_id: int | None, now_hms: str) -> dict:
    tpl_id = tpl.get("id")
    ym = occ_dt.strftime("%Y-%m")
    dt_txt = occ_dt.strftime("%d/%m/%Y")
    desc_clean = " ".join(str(tpl.get("descricao") or "").split()) or "Despesa recorrente"
    desc_occ = (
        f"{desc_clean} ({m_idx + 1}/{meses_total} • Mensal)"
        if meses_total > 0
        else f"{desc_clean} (Mensal {occ_dt.strftime('%m/%Y')})"
    )
    return {
        "id": occ_id,
        "tipo_reg": "despesa",
        "data": dt_txt,
        "data_hora": f"{dt_txt} {now_hms}",
        "data_lancamento": str(tpl.get("data_lancamento") or f"{datetime.date.today().strftime('%d/%m/%Y')} {now_hms}").strip(),
        "data_vencimento": dt_txt,
        "descricao": desc_occ,
        "valor": round(max(0.0, float(tpl.get("valor") or 0.0)), 2),
        "tipo_lancamento": str(tpl.get("tipo_lancamento") or "Despesas fixas").strip(),
        "categoria_fin": str(tpl.get("categoria_fin") or "Custo operacional").strip(),
        "meio": str(tpl.get("meio") or "Pix").strip(),
        "parcelado": False,
        "parcela_idx": m_idx + 1,
        "parcelas_total": meses_total,
        "recorrente": True,
        "recorrente_id": tpl_id,
        "recorrente_occ_key": f"{tpl_id}:{ym}",
        "recorrente_ym": ym,
        "record_key": f"rec:{tpl_id}:{ym}" if occ_id is None else f"fin:{occ_id}",
        "is_projected": occ_id is None,
        "usuario": str(tpl.get("usuario") or "Admin").strip() or "Admin",
    }


def _sync_recorrencias_on_items(items: list[dict], up_to_date: datetime.date | None = None) -> int:
    """Materializa ocorrências mensais devidas até `up_to_date` sem duplicar nem recriar meses excluídos."""
    limit_dt = up_to_date or datetime.date.today()
    existing_keys = {
        str(x.get("recorrente_occ_key") or "").strip()
        for x in items
        if isinstance(x, dict)
        and str(x.get("tipo_reg") or "despesa").strip().lower() == "despesa"
        and x.get("recorrente_occ_key")
    }
    next_id = max([int(x.get("id") or 0) for x in items if str(x.get("id") or "").isdigit()] or [0]) + 1
    now_hms = datetime.datetime.now().strftime("%H:%M:%S")
    created = 0

    for tpl in list(items):
        if not isinstance(tpl, dict):
            continue
        if str(tpl.get("tipo_reg") or "").strip().lower() != "despesa_recorrente":
            continue
        if tpl.get("ativa", True) is False:
            continue
        tpl_id = tpl.get("id")
        if tpl_id is None:
            continue
        start_dt = _parse_date_br(tpl.get("data")) or limit_dt
        if start_dt > limit_dt:
            continue
        try:
            meses_total = max(0, int(tpl.get("meses_total") or 0))
        except Exception:
            meses_total = 0
        cancelled = {str(k).strip() for k in (tpl.get("cancelled_keys") or []) if str(k or "").strip()}
        if round(max(0.0, float(tpl.get("valor") or 0.0)), 2) <= 0:
            continue

        for m_idx in range(1200):
            if meses_total > 0 and m_idx >= meses_total:
                break
            occ_dt = _add_months(start_dt, m_idx)
            if occ_dt > limit_dt:
                break
            ym = occ_dt.strftime("%Y-%m")
            occ_key = f"{tpl_id}:{ym}"
            if occ_key in existing_keys or ym in cancelled:
                continue
            occ = _build_recorrencia_occ(tpl, m_idx, occ_dt, meses_total, next_id, now_hms)
            next_id += 1
            created += 1
            existing_keys.add(occ_key)
            items.append(occ)
    return created


def get_financas_lancamentos_for_view(
    dt_ini: datetime.date | None = None,
    dt_fim: datetime.date | None = None,
    force_reload: bool = True,
) -> list[dict]:
    """Retorna lançamentos reais + projeções de despesas recorrentes para o intervalo consultado (inclui futuro)."""
    items = get_financas_lancamentos(force_reload=force_reload)
    today = datetime.date.today()
    max_proj_dt = _add_months(today, 36)
    existing_keys = {
        str(x.get("recorrente_occ_key") or "").strip()
        for x in items
        if isinstance(x, dict)
        and str(x.get("tipo_reg") or "despesa").strip().lower() == "despesa"
        and x.get("recorrente_occ_key")
    }
    out = [dict(x) for x in items]
    now_hms = datetime.datetime.now().strftime("%H:%M:%S")

    for tpl in items:
        if not isinstance(tpl, dict):
            continue
        if str(tpl.get("tipo_reg") or "").strip().lower() != "despesa_recorrente":
            continue
        if tpl.get("ativa", True) is False:
            continue
        tpl_id = tpl.get("id")
        if tpl_id is None:
            continue
        start_dt = _parse_date_br(tpl.get("data")) or today
        if dt_fim is not None:
            if dt_fim <= today:
                continue
            limit_dt = min(dt_fim, max_proj_dt)
        else:
            # No filtro 'Todo o período', exibe ao menos o próximo agendamento futuro quando start_dt > today
            if start_dt <= today:
                continue
            limit_dt = min(start_dt, max_proj_dt)

        try:
            meses_total = max(0, int(tpl.get("meses_total") or 0))
        except Exception:
            meses_total = 0
        cancelled = {str(k).strip() for k in (tpl.get("cancelled_keys") or []) if str(k or "").strip()}
        if round(max(0.0, float(tpl.get("valor") or 0.0)), 2) <= 0:
            continue

        for m_idx in range(1200):
            if meses_total > 0 and m_idx >= meses_total:
                break
            occ_dt = _add_months(start_dt, m_idx)
            if occ_dt > limit_dt:
                break
            ym = occ_dt.strftime("%Y-%m")
            occ_key = f"{tpl_id}:{ym}"
            if occ_key in existing_keys or ym in cancelled:
                continue
            existing_keys.add(occ_key)
            out.append(_build_recorrencia_occ(tpl, m_idx, occ_dt, meses_total, None, now_hms))
    return out


def get_financas_lancamentos(force_reload: bool = False) -> list[dict]:
    """Retorna todos os lançamentos financeiros manuais persistidos (e gera recorrências vencidas até hoje)."""
    global _memory_financas, _sig_financas, _recorr_sync_date
    cur_sig = _file_sig(FINANCAS_FILE) if os.path.exists(FINANCAS_FILE) else None
    today = datetime.date.today()
    reloaded = False
    if _memory_financas is None or (force_reload and cur_sig != _sig_financas):
        loaded: list[dict] = []
        if os.path.exists(FINANCAS_FILE):
            try:
                with open(FINANCAS_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, list):
                    loaded = [dict(x) for x in raw if isinstance(x, dict)]
            except Exception:
                loaded = []
        _memory_financas = loaded
        _sig_financas = _file_sig(FINANCAS_FILE) if os.path.exists(FINANCAS_FILE) else None
        reloaded = True

    if (reloaded or _recorr_sync_date != today) and any(
        str(x.get("tipo_reg") or "").strip().lower() == "despesa_recorrente" and x.get("ativa", True) is not False
        for x in _memory_financas
    ):
        work = [dict(x) for x in _memory_financas]
        created = _sync_recorrencias_on_items(work, up_to_date=today)
        _recorr_sync_date = today
        if created > 0:
            _persist_financas(work)
    else:
        _recorr_sync_date = today

    return [dict(x) for x in _memory_financas]


def _parse_date_br(s: str) -> datetime.date | None:
    txt = (s or "").strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(txt, fmt).date()
        except Exception:
            pass
    return None


def _add_months(dt: datetime.date, months: int) -> datetime.date:
    y = dt.year + (dt.month - 1 + months) // 12
    m = (dt.month - 1 + months) % 12 + 1
    d = min(dt.day, calendar.monthrange(y, m)[1])
    return datetime.date(y, m, d)


def add_financas_despesa(
    descricao: str,
    valor: float,
    tipo_despesa: str = "Despesas operacionais",
    categoria: str = "Custo operacional",
    meio: str = "Pix",
    data_str: str = "",
    usuario: str = "Admin",
    parcelado: bool = False,
    parcelas: int = 1,
    data_primeiro_pgto: str = "",
    recorrente: bool = False,
    recorrente_meses: int = 0,
    cartao_id=None,
    cartao_nome: str = "",
) -> dict:
    """Registra uma despesa manual (à vista, parcelada em boleto/crédito ou recorrente mensal)."""
    items = get_financas_lancamentos(force_reload=True)
    next_id = max([int(x.get("id") or 0) for x in items if str(x.get("id") or "").isdigit()] or [0]) + 1
    desc_clean = " ".join(str(descricao or "").split()) or "Despesa lançada"
    total_val = round(max(0.0, float(valor or 0.0)), 2)
    tipo_clean = str(tipo_despesa or "Despesas operacionais").strip()
    cat_clean = str(categoria or "Custo operacional").strip()
    meio_clean = str(meio or "Pix").strip()
    user_clean = str(usuario or "Admin").strip() or "Admin"
    now_dt = datetime.datetime.now()
    now_hms = now_dt.strftime("%H:%M:%S")
    lanc_dt = _parse_date_br(data_str) or now_dt.date()
    lanc_dt_hora = f"{lanc_dt.strftime('%d/%m/%Y')} {now_hms}"

    card_obj = None
    card_id_clean = None
    card_name_clean = str(cartao_nome or "").strip()
    meio_low = meio_clean.lower()
    if "créd" in meio_low or "cred" in meio_low:
        try:
            from data.carteira_db import (
                compute_card_invoice_dates,
                format_cartao_label,
                get_cartao_by_id,
                get_principal_cartao,
            )
            card_obj = get_cartao_by_id(cartao_id) if cartao_id not in (None, "") else get_principal_cartao()
            if card_obj is not None:
                card_id_clean = card_obj["id"]
                card_name_clean = card_name_clean or format_cartao_label(card_obj)
        except Exception:
            card_obj = None

    base_dt = _parse_date_br(data_primeiro_pgto) or _parse_date_br(data_str) or now_dt.date()
    if not data_primeiro_pgto and card_obj is not None:
        try:
            from data.carteira_db import compute_card_invoice_dates
            base_dt = compute_card_invoice_dates(card_obj, lanc_dt, parcela_idx=1)["data_vencimento"]
        except Exception:
            pass

    if recorrente:
        meses_lim = max(0, int(recorrente_meses or 0))
        dt_txt = base_dt.strftime("%d/%m/%Y")
        tpl = {
            "id": next_id,
            "tipo_reg": "despesa_recorrente",
            "data": dt_txt,
            "data_hora": f"{dt_txt} {now_hms}",
            "data_lancamento": lanc_dt_hora,
            "data_vencimento": dt_txt,
            "descricao": desc_clean,
            "valor": total_val,
            "tipo_lancamento": tipo_clean,
            "categoria_fin": cat_clean,
            "meio": meio_clean,
            "recorrente": True,
            "frequencia": "mensal",
            "meses_total": meses_lim,
            "ativa": True,
            "cancelled_keys": [],
            "usuario": user_clean,
        }
        items.append(tpl)
        created = _sync_recorrencias_on_items(items, up_to_date=datetime.date.today())
        _persist_financas(items)
        out = dict(tpl)
        out["created_count"] = created
        return out

    n_parc = max(1, int(parcelas or 1)) if parcelado else 1

    if n_parc <= 1:
        dt_txt = base_dt.strftime("%d/%m/%Y")
        rec = {
            "id": next_id,
            "tipo_reg": "despesa",
            "data": dt_txt,
            "data_hora": f"{dt_txt} {now_hms}",
            "data_lancamento": lanc_dt_hora,
            "data_vencimento": dt_txt,
            "descricao": desc_clean,
            "valor": total_val,
            "tipo_lancamento": tipo_clean,
            "categoria_fin": cat_clean,
            "meio": meio_clean,
            "parcelado": False,
            "parcela_idx": 1,
            "parcelas_total": 1,
            "usuario": user_clean,
        }
        if card_id_clean is not None:
            rec["cartao_id"] = card_id_clean
            rec["cartao_nome"] = card_name_clean
            rec["fatura_ym"] = base_dt.strftime("%Y-%m")
        items.append(rec)
        _persist_financas(items)
        return rec

    cents_total = int(round(total_val * 100))
    base_cents, rem_cents = divmod(cents_total, n_parc)
    first_rec = None
    for idx in range(n_parc):
        p_dt = _add_months(base_dt, idx)
        dt_txt = p_dt.strftime("%d/%m/%Y")
        p_val = round((base_cents + (1 if idx < rem_cents else 0)) / 100.0, 2)
        rec = {
            "id": next_id + idx,
            "tipo_reg": "despesa",
            "data": dt_txt,
            "data_hora": f"{dt_txt} {now_hms}",
            "data_lancamento": lanc_dt_hora,
            "data_vencimento": dt_txt,
            "descricao": f"{desc_clean} ({idx + 1}/{n_parc})",
            "valor": p_val,
            "tipo_lancamento": tipo_clean,
            "categoria_fin": cat_clean,
            "meio": meio_clean,
            "parcelado": True,
            "parcela_idx": idx + 1,
            "parcelas_total": n_parc,
            "usuario": user_clean,
        }
        if card_id_clean is not None:
            rec["cartao_id"] = card_id_clean
            rec["cartao_nome"] = card_name_clean
            rec["fatura_ym"] = p_dt.strftime("%Y-%m")
        if first_rec is None:
            first_rec = rec
        items.append(rec)

    _persist_financas(items)
    return first_rec


def _norm_fin_cat(raw: str | None) -> str:
    s = str(raw or "").strip().lower()
    if "capital" in s or "giro" in s:
        return "Capital de giro"
    if "obra" in s or "reforma" in s or "manuten" in s:
        return "Obras"
    if "invest" in s or "equip" in s or "maquin" in s:
        return "Investimento"
    if "fatura" in s:
        return "Fatura do cartão"
    return "Custo operacional"


def _current_month_bounds(ref_date: datetime.date | None = None) -> tuple[datetime.date, datetime.date]:
    ref = ref_date or datetime.date.today()
    last_day = calendar.monthrange(ref.year, ref.month)[1]
    return ref.replace(day=1), datetime.date(ref.year, ref.month, last_day)


def _date_in_range(dt: datetime.date | None, dt_ini: datetime.date | None, dt_fim: datetime.date | None) -> bool:
    if dt_ini is None and dt_fim is None:
        return True
    if dt is None:
        return False
    if dt_ini is not None and dt < dt_ini:
        return False
    if dt_fim is not None and dt > dt_fim:
        return False
    return True


def _parse_item_date(raw: str | None) -> datetime.date | None:
    s = str(raw or "").strip()
    if not s:
        return None
    return _parse_date_br(s[:10]) or _parse_date_br(s)


def get_despesas_para_abater(
    dt_ini: datetime.date | None = None,
    dt_fim: datetime.date | None = None,
    filter_period: bool = False,
) -> list[dict]:
    """Lista despesas em aberto para abatimento filtradas pelo período (ou mês atual quando filter_period=True)."""
    if filter_period and dt_ini is None and dt_fim is None:
        dt_ini, dt_fim = _current_month_bounds()

    has_period = (dt_ini is not None or dt_fim is not None)
    all_fin = get_financas_lancamentos(force_reload=True)
    items_fin = (
        get_financas_lancamentos_for_view(dt_ini=dt_ini, dt_fim=dt_fim, force_reload=True)
        if has_period
        else get_financas_lancamentos_for_view(force_reload=True)
    )

    paid_by_target: dict[str, float] = {}
    cg_pool_pago_period = 0.0
    for it in all_fin:
        treg = str(it.get("tipo_reg") or "").strip().lower()
        if treg not in ("pagamento_fatura", "pagamento_despesa"):
            continue
        val = float(it.get("valor") or 0.0)
        if val <= 0:
            continue
        tkey = str(it.get("target_key") or "fatura_geral").strip()
        paid_by_target[tkey] = paid_by_target.get(tkey, 0.0) + val
        if tkey == "capital_giro":
            p_dt = _parse_item_date(it.get("data") or it.get("data_hora"))
            if _date_in_range(p_dt, dt_ini, dt_fim):
                cg_pool_pago_period += val

    out: list[dict] = []
    today_dt = datetime.date.today()
    cg_cred_bruto = 0.0
    cg_cred_item_paid = 0.0
    cg_cred_count = 0

    # 1. Compras da produção em Cartão de Crédito ou Boleto
    for cp in (get_all_compras(force_reload=True) or []):
        if not isinstance(cp, dict):
            continue
        pag = str(cp.get("pagamento") or "").strip()
        pag_l = pag.lower()
        if not any(k in pag_l for k in ("créd", "cred", "boleto", "prazo")):
            continue
        tot = float(cp.get("total") or 0.0)
        if tot <= 0:
            continue
        venc_cp_dt = _parse_item_date(cp.get("data_vencimento") or cp.get("data") or cp.get("data_hora"))
        if has_period and not _date_in_range(venc_cp_dt, dt_ini, dt_fim):
            continue
        key = f"compra:{cp.get('id')}"
        pago = paid_by_target.get(key, 0.0)
        cat_fin = _norm_fin_cat(cp.get("categoria") or "Capital de giro")
        is_card = ("créd" in pag_l or "cred" in pag_l)
        if is_card and cat_fin == "Capital de giro":
            cg_cred_bruto += tot
            cg_cred_item_paid += pago
            cg_cred_count += 1
            continue
        saldo = round(max(0.0, tot - pago), 2)
        if saldo <= 0.009:
            continue
        cod = str(cp.get("codigo") or f"CMP-{cp.get('id', '')}").strip()
        forn = str(cp.get("fornecedor") or "Fornecedor").strip()
        c_nm_cp = str(cp.get("cartao_nome") or "").strip()
        origem_lbl = (f"Cartão {c_nm_cp} · {cat_fin}" if (is_card and c_nm_cp) else (f"Fatura do cartão · {cat_fin}" if is_card else f"{pag} · {cat_fin}"))
        venc_cp_str = venc_cp_dt.strftime("%d/%m/%Y") if venc_cp_dt else str(cp.get("data") or "")
        out.append(
            {
                "key": key,
                "titulo": f"{cod} • {forn}",
                "subtitulo": f"{origem_lbl} ({venc_cp_str or '—'})",
                "tipo_despesa": "Fatura do cartão" if is_card else "Despesas operacionais",
                "categoria_fin": cat_fin,
                "meio_origem": pag,
                "total_original": round(tot, 2),
                "total_pago": round(pago, 2),
                "saldo_aberto": saldo,
                "permite_avulso": False,
                "data": str(cp.get("data") or ""),
                "vencimento": venc_cp_str,
                "atrasada": bool(venc_cp_dt is not None and venc_cp_dt < today_dt and saldo > 0.009),
            }
        )

    # 2. Despesas lançadas em Finanças (Crédito, Boleto ou Despesas fixas em aberto)
    for fn in items_fin:
        treg = str(fn.get("tipo_reg") or "despesa").strip().lower()
        if treg != "despesa":
            continue
        tot = float(fn.get("valor") or 0.0)
        if tot <= 0:
            continue
        meio = str(fn.get("meio") or "").strip()
        meio_l = meio.lower()
        tipo_l = str(fn.get("tipo_lancamento") or "Despesas operacionais").strip()
        is_deferred = any(k in meio_l for k in ("créd", "cred", "boleto", "prazo"))
        if not is_deferred:
            continue
        fn_dt = _parse_item_date(fn.get("data") or fn.get("data_hora"))
        if has_period and not _date_in_range(fn_dt, dt_ini, dt_fim):
            continue
        key = str(fn.get("record_key") or f"fin:{fn.get('id')}")
        pago = paid_by_target.get(key, 0.0)
        cat_fin = _norm_fin_cat(fn.get("categoria_fin"))
        is_card = ("créd" in meio_l or "cred" in meio_l)
        if is_card and cat_fin == "Capital de giro":
            cg_cred_bruto += tot
            cg_cred_item_paid += pago
            cg_cred_count += 1
            continue
        saldo = round(max(0.0, tot - pago), 2)
        if saldo <= 0.009:
            continue
        pref = f"Fatura do cartão · {cat_fin}" if is_card else f"{tipo_l} · {cat_fin}"
        venc_fn_dt = _parse_item_date(fn.get("data_vencimento") or fn.get("data") or fn.get("data_hora"))
        venc_fn_str = venc_fn_dt.strftime("%d/%m/%Y") if venc_fn_dt else str(fn.get("data") or "")
        out.append(
            {
                "key": key,
                "titulo": str(fn.get("descricao") or "Despesa lançada").strip(),
                "subtitulo": f"{pref} · {meio} ({venc_fn_str or '—'})",
                "tipo_despesa": tipo_l,
                "categoria_fin": cat_fin,
                "meio_origem": meio,
                "total_original": round(tot, 2),
                "total_pago": round(pago, 2),
                "saldo_aberto": saldo,
                "permite_avulso": False,
                "data": str(fn.get("data") or ""),
                "vencimento": venc_fn_str,
                "atrasada": bool(venc_fn_dt is not None and venc_fn_dt < today_dt and saldo > 0.009),
            }
        )

    # 3. Opção consolidada para Cartão de crédito — Capital de giro (soma compras/despesas de CG em crédito no período)
    cg_pool_pago = round(cg_pool_pago_period if has_period else paid_by_target.get("capital_giro", 0.0), 2)
    cg_total_pago = round(cg_pool_pago + cg_cred_item_paid, 2)
    cg_saldo_aberto = round(max(0.0, cg_cred_bruto - cg_total_pago), 2)
    cg_pago_fmt = f"{cg_total_pago:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if cg_cred_count > 0 and cg_total_pago > 0:
        cg_sub = f"Capital de giro em crédito ({cg_cred_count}) • Já abatido: R$ {cg_pago_fmt}"
    elif cg_cred_count > 0:
        cg_sub = f"Soma de {cg_cred_count} {'lançamento' if cg_cred_count == 1 else 'lançamentos'} em crédito · Capital de giro"
    elif cg_pool_pago > 0:
        cg_sub = f"Despesas e capital de giro em crédito • Já abatido: R$ {cg_pago_fmt}"
    else:
        cg_sub = "Despesas de cartão de crédito · Capital de giro"

    cg_item = {
        "key": "capital_giro",
        "titulo": "Cartão de crédito — Capital de giro",
        "subtitulo": cg_sub,
        "tipo_despesa": "Cartão de crédito",
        "categoria_fin": "Capital de giro",
        "meio_origem": "Cartão de Crédito",
        "total_original": round(cg_cred_bruto, 2),
        "total_pago": cg_total_pago,
        "saldo_aberto": cg_saldo_aberto,
        "permite_avulso": (cg_saldo_aberto <= 0.009),
    }
    if cg_saldo_aberto > 0.009:
        out.insert(0, cg_item)
    else:
        out.append(cg_item)

    return out


def get_resumo_a_pagar() -> tuple[float, int]:
    """Retorna (total_a_pagar, qtd_em_aberto) para despesas em aberto (crédito, boleto, a prazo)."""
    abertas = [d for d in get_despesas_para_abater() if not d.get("permite_avulso") and float(d.get("saldo_aberto") or 0.0) > 0.009]
    total = round(sum(float(d.get("saldo_aberto") or 0.0) for d in abertas), 2)
    return total, len(abertas)


def delete_financas_lancamento(lanc_id: int, cancelar_recorrencia: bool = False) -> bool:
    """Remove um lançamento financeiro manual pelo ID; opcionalmente cancela recorrências futuras."""
    try:
        target_id = int(lanc_id)
    except Exception:
        return False
    items = get_financas_lancamentos(force_reload=True)
    target = next((x for x in items if str(x.get("id") or "") == str(target_id)), None)
    if target is None:
        return False

    rec_id = target.get("recorrente_id")
    rec_ym = str(target.get("recorrente_ym") or "").strip()
    kept = []
    for x in items:
        if str(x.get("id") or "") == str(target_id):
            continue
        cur = dict(x)
        if rec_id is not None and str(cur.get("id") or "") == str(rec_id) and str(cur.get("tipo_reg") or "").lower() == "despesa_recorrente":
            if rec_ym:
                ck = list(cur.get("cancelled_keys") or [])
                if rec_ym not in ck:
                    ck.append(rec_ym)
                cur["cancelled_keys"] = ck
            if cancelar_recorrencia:
                cur["ativa"] = False
        kept.append(cur)

    _persist_financas(kept)
    return True


def delete_recorrente_ocorrencia(recorrente_id, recorrente_ym: str = "", cancelar_recorrencia: bool = False) -> bool:
    """Cancela um mês específico (ou toda a recorrência) para ocorrências projetadas futuras."""
    items = get_financas_lancamentos(force_reload=True)
    changed = False
    out = []
    for x in items:
        cur = dict(x)
        if str(cur.get("id") or "") == str(recorrente_id) and str(cur.get("tipo_reg") or "").lower() == "despesa_recorrente":
            if recorrente_ym:
                ck = list(cur.get("cancelled_keys") or [])
                if recorrente_ym not in ck:
                    ck.append(recorrente_ym)
                    changed = True
                cur["cancelled_keys"] = ck
            if cancelar_recorrencia and cur.get("ativa", True) is not False:
                cur["ativa"] = False
                changed = True
        out.append(cur)
    if changed:
        _persist_financas(out)
    return changed


def add_pagamento_despesa(
    valor: float,
    target_key: str = "fatura_geral",
    target_titulo: str = "Despesa em crédito",
    categoria_fin: str = "Fatura do cartão",
    meio: str = "Pix",
    descricao: str = "",
    data_str: str = "",
    pagamento_modo: str = "Total",
    usuario: str = "Admin",
) -> dict:
    """Registra abatimento total ou parcial de uma despesa / fatura / capital de giro."""
    items = get_financas_lancamentos(force_reload=True)
    next_id = max([int(x.get("id") or 0) for x in items if str(x.get("id") or "").isdigit()] or [0]) + 1
    dt_txt = (data_str or "").strip() or datetime.date.today().strftime("%d/%m/%Y")
    modo_clean = "Parcial" if str(pagamento_modo or "").strip().lower().startswith("parc") else "Total"
    desc_auto = f"Pagamento {modo_clean.lower()} • {target_titulo}".strip()
    desc_final = " ".join(str(descricao or "").split()) or desc_auto
    rec = {
        "id": next_id,
        "tipo_reg": "pagamento_despesa",
        "data": dt_txt,
        "data_hora": f"{dt_txt} {datetime.datetime.now().strftime('%H:%M:%S')}",
        "descricao": desc_final,
        "valor": round(max(0.0, float(valor or 0.0)), 2),
        "tipo_lancamento": "Pagamento de despesa",
        "categoria_fin": str(categoria_fin or "Fatura do cartão").strip(),
        "meio": str(meio or "Pix").strip(),
        "target_key": str(target_key or "fatura_geral").strip(),
        "target_titulo": str(target_titulo or "Despesa em crédito").strip(),
        "pagamento_modo": modo_clean,
        "usuario": str(usuario or "Admin").strip() or "Admin",
    }
    items.append(rec)
    _persist_financas(items)
    return rec


def add_pagamento_fatura(
    valor: float,
    meio: str = "Pix",
    descricao: str = "Pagamento de fatura do cartão",
    data_str: str = "",
    usuario: str = "Admin",
) -> dict:
    """Wrapper compatível para quitação direta de fatura."""
    return add_pagamento_despesa(
        valor=valor,
        target_key="fatura_geral",
        target_titulo="Fatura do cartão",
        categoria_fin="Fatura do cartão",
        meio=meio,
        descricao=descricao,
        data_str=data_str,
        pagamento_modo="Total",
        usuario=usuario,
    )


def get_fatura_em_aberto() -> float:
    """Calcula o saldo em aberto na fatura de cartão (compras + despesas no crédito - pagamentos)."""
    total_credito = 0.0
    for cp in (get_all_compras(force_reload=True) or []):
        if not isinstance(cp, dict):
            continue
        pag = str(cp.get("pagamento") or "").strip().lower()
        if "créd" in pag or "cred" in pag:
            total_credito += float(cp.get("total") or 0.0)

    total_pago = 0.0
    for it in get_financas_lancamentos(force_reload=True):
        treg = str(it.get("tipo_reg") or "").strip().lower()
        val = float(it.get("valor") or 0.0)
        if val <= 0:
            continue
        if treg in ("pagamento_fatura", "pagamento_despesa"):
            total_pago += val
        elif treg == "despesa":
            meio = str(it.get("meio") or "").strip().lower()
            if "créd" in meio or "cred" in meio:
                total_credito += val

    return round(max(0.0, total_credito - total_pago), 2)
