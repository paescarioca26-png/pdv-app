"""
PDV - Ponto de Venda
Repositório da Carteira de Cartões de Crédito (`data/carteira_cartoes.json`).

Responsabilidades:
  1. Cadastro e persistência de cartões de crédito com dia de fechamento,
     dia de vencimento, limite, bandeira, últimos 4 dígitos e cartão principal.
  2. Cálculo automático do ciclo de fatura e data de vencimento de compras/despesas:
     - Compra antes do dia de fechamento -> Fatura Atual (ciclo corrente).
     - Compra no dia do fechamento ou depois -> Próxima Fatura (ciclo seguinte).
     - Parcelas 2..N -> adicionam (parcela - 1) meses ao vencimento inicial.
  3. Consolidação por cartão: Fatura Atual, Próxima Fatura, em aberto e limite usado.
"""

from __future__ import annotations

import calendar
import datetime
import json
import os
from config import get_data_dir

DATA_DIR = get_data_dir()
CARTEIRA_FILE = os.path.join(DATA_DIR, "carteira_cartoes.json")

CARD_BANDEIRAS = ("Mastercard", "Visa", "Elo", "Hipercard", "Amex", "Outros")

CARD_CORES = [
    ("#820AD1", "Roxo (Nubank)"),
    ("#0B1B33", "Azul Marinho"),
    ("#14532D", "Verde Escuro"),
    ("#1D4ED8", "Azul Banco"),
    ("#C2410C", "Laranja (Itaú/Inter)"),
    ("#B91C1C", "Vermelho (Santander/Brad.)"),
]

_memory_cartoes: list[dict] | None = None
_sig_cartoes = None


def _file_sig(path: str):
    try:
        st = os.stat(path)
        return (int(st.st_mtime_ns), int(st.st_size))
    except Exception:
        return None


def _clamp_day(year: int, month: int, day: int) -> datetime.date:
    last_day = calendar.monthrange(year, month)[1]
    return datetime.date(year, month, max(1, min(int(day), last_day)))


def _add_months_ym(year: int, month: int, delta: int) -> tuple[int, int]:
    idx = (year * 12 + (month - 1)) + int(delta)
    ny, nm0 = divmod(idx, 12)
    return ny, nm0 + 1


def _add_months_date(base_dt: datetime.date, delta: int, target_day: int | None = None) -> datetime.date:
    ny, nm = _add_months_ym(base_dt.year, base_dt.month, delta)
    return _clamp_day(ny, nm, target_day if target_day is not None else base_dt.day)


def _parse_any_date(raw: str | datetime.date | datetime.datetime | None) -> datetime.date | None:
    if isinstance(raw, datetime.datetime):
        return raw.date()
    if isinstance(raw, datetime.date):
        return raw
    s = str(raw or "").strip()
    if not s:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return datetime.datetime.strptime(s[:10], fmt).date()
        except Exception:
            pass
    try:
        return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except Exception:
        return None


def _normalize_cartao(raw: dict) -> dict:
    src = raw if isinstance(raw, dict) else {}
    try:
        cid = int(src.get("id") or 0)
    except Exception:
        cid = 0

    nome = " ".join(str(src.get("nome") or "").split())[:48] or "Cartão de Crédito"
    bandeira = " ".join(str(src.get("bandeira") or "Mastercard").split()) or "Mastercard"
    ult4 = "".join(ch for ch in str(src.get("ultimos_4") or "") if ch.isdigit())[:4]

    try:
        fech = max(1, min(31, int(src.get("dia_fechamento") or 1)))
    except Exception:
        fech = 1
    try:
        venc = max(1, min(31, int(src.get("dia_vencimento") or 10)))
    except Exception:
        venc = 10
    try:
        lim = round(max(0.0, float(src.get("limite") or 0.0)), 2)
    except Exception:
        lim = 0.0

    cor = str(src.get("cor") or "#0B1B33").strip()
    if not cor.startswith("#") or len(cor) not in (4, 7):
        cor = "#0B1B33"

    return {
        "id": cid,
        "nome": nome,
        "bandeira": bandeira,
        "ultimos_4": ult4,
        "dia_fechamento": fech,
        "dia_vencimento": venc,
        "limite": lim,
        "cor": cor,
        "principal": bool(src.get("principal", False)),
        "ativo": bool(src.get("ativo", True)),
        "criado_em": str(src.get("criado_em") or "").strip(),
    }


def _persist_cartoes(cartoes: list[dict]):
    global _memory_cartoes, _sig_cartoes
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(CARTEIRA_FILE, "w", encoding="utf-8") as f:
        json.dump(cartoes, f, ensure_ascii=False, indent=2)
    _memory_cartoes = [dict(c) for c in cartoes]
    _sig_cartoes = _file_sig(CARTEIRA_FILE)
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("carteira_cartoes")
    except Exception:
        pass


def get_all_cartoes(force_reload: bool = False, include_inactive: bool = True) -> list[dict]:
    """Retorna os cartões cadastrados na Carteira."""
    global _memory_cartoes, _sig_cartoes
    cur_sig = _file_sig(CARTEIRA_FILE) if os.path.exists(CARTEIRA_FILE) else None
    if _memory_cartoes is None or (force_reload and cur_sig != _sig_cartoes):
        loaded: list[dict] = []
        if os.path.exists(CARTEIRA_FILE):
            try:
                with open(CARTEIRA_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, list):
                    loaded = [_normalize_cartao(x) for x in raw if isinstance(x, dict)]
            except Exception:
                loaded = []
        loaded.sort(key=lambda c: (0 if c.get("principal") else 1, str(c.get("nome") or "").casefold()))
        _memory_cartoes = loaded
        _sig_cartoes = cur_sig
    out = [dict(c) for c in _memory_cartoes]
    if not include_inactive:
        out = [c for c in out if c.get("ativo", True)]
    return out


def get_cartao_by_id(cartao_id) -> dict | None:
    if cartao_id in (None, ""):
        return None
    target = str(cartao_id).strip()
    for c in get_all_cartoes(force_reload=True):
        if str(c.get("id") or "") == target:
            return c
    return None


def get_principal_cartao() -> dict | None:
    ativos = get_all_cartoes(force_reload=True, include_inactive=False)
    for c in ativos:
        if c.get("principal"):
            return c
    return ativos[0] if ativos else None


def save_cartao(data: dict) -> dict:
    """Cria ou atualiza um cartão de crédito na Carteira."""
    cartoes = get_all_cartoes(force_reload=True)
    norm = _normalize_cartao(data)
    now_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")

    if norm["id"] <= 0:
        max_id = max([int(c.get("id") or 0) for c in cartoes] or [0])
        norm["id"] = max_id + 1
        norm["criado_em"] = norm["criado_em"] or now_str
        if not cartoes:
            norm["principal"] = True

    if norm["principal"]:
        for c in cartoes:
            if c.get("id") != norm["id"]:
                c["principal"] = False

    replaced = False
    for idx, cur in enumerate(cartoes):
        if cur.get("id") == norm["id"]:
            if not norm["criado_em"]:
                norm["criado_em"] = cur.get("criado_em") or now_str
            cartoes[idx] = norm
            replaced = True
            break
    if not replaced:
        cartoes.append(norm)

    # Garante sempre 1 cartão ativo como principal quando existir ao menos um ativo
    ativos = [c for c in cartoes if c.get("ativo", True)]
    if ativos and not any(c.get("principal") for c in ativos):
        ativos[0]["principal"] = True

    cartoes.sort(key=lambda c: (0 if c.get("principal") else 1, str(c.get("nome") or "").casefold()))
    _persist_cartoes(cartoes)
    return dict(norm)


def delete_cartao(cartao_id) -> bool:
    """Remove um cartão da Carteira pelo ID."""
    cartoes = get_all_cartoes(force_reload=True)
    kept = [c for c in cartoes if str(c.get("id") or "") != str(cartao_id)]
    if len(kept) == len(cartoes):
        return False
    ativos = [c for c in kept if c.get("ativo", True)]
    if ativos and not any(c.get("principal") for c in ativos):
        ativos[0]["principal"] = True
    _persist_cartoes(kept)
    return True


_MES_ABBR_PT = (
    "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
    "Jul", "Ago", "Set", "Out", "Nov", "Dez",
)


def format_fatura_mes_curto(dt: datetime.date | None) -> str:
    """Formata mês/ano curto da fatura (ex.: 'Jan/27')."""
    if dt is None:
        return ""
    return f"{_MES_ABBR_PT[dt.month - 1]}/{dt.year % 100:02d}"


def format_cartao_label(card: dict) -> str:
    """Formata o nome curto do cartão (ex.: 'Nubank •••• 1906')."""
    if not isinstance(card, dict):
        return "Cartão de Crédito"
    nome = str(card.get("nome") or "Cartão").strip()
    u4 = str(card.get("ultimos_4") or "").strip()
    return f"{nome} •••• {u4}" if u4 else nome


def compute_card_invoice_dates(
    card: dict,
    purchase_date: datetime.date | str | None = None,
    parcela_idx: int = 1,
    ref_today: datetime.date | None = None,
) -> dict:
    """
    Calcula o fechamento e vencimento da fatura para uma compra/despesa:
      - Compra antes do `dia_fechamento` do mês -> fecha no próprio mês.
      - Compra no `dia_fechamento` ou depois -> fecha no mês seguinte ("Próxima Fatura").
      - Se `dia_vencimento > dia_fechamento`, vence no mesmo mês do fechamento;
        se `dia_vencimento <= dia_fechamento`, vence no mês seguinte ao fechamento.
    """
    p_dt = _parse_any_date(purchase_date) or datetime.date.today()
    today = ref_today or datetime.date.today()
    c_day = max(1, min(31, int((card or {}).get("dia_fechamento") or 1)))
    v_day = max(1, min(31, int((card or {}).get("dia_vencimento") or 10)))
    parc = max(1, int(parcela_idx or 1))

    close_in_p_month = _clamp_day(p_dt.year, p_dt.month, c_day)
    if p_dt < close_in_p_month:
        close_y, close_m = p_dt.year, p_dt.month
        before_close = True
    else:
        close_y, close_m = _add_months_ym(p_dt.year, p_dt.month, 1)
        before_close = False

    if parc > 1:
        close_y, close_m = _add_months_ym(close_y, close_m, parc - 1)
    close_dt = _clamp_day(close_y, close_m, c_day)
    limite_compra_dt = close_dt - datetime.timedelta(days=1)

    if v_day > c_day:
        due_y, due_m = close_y, close_m
    else:
        due_y, due_m = _add_months_ym(close_y, close_m, 1)
    due_dt = _clamp_day(due_y, due_m, v_day)

    fatura_ym = due_dt.strftime("%Y-%m")
    fatura_mes_curto = format_fatura_mes_curto(due_dt)

    # Compara com o ciclo corrente em relação a `today`
    ov = get_card_cycle_window(card, ref_today=today)
    if fatura_ym == ov["fatura_atual_ym"]:
        ciclo_tipo = "atual"
        ciclo_lbl = f"Fatura {fatura_mes_curto}"
    elif fatura_ym == ov["prox_fatura_ym"]:
        ciclo_tipo = "proxima"
        ciclo_lbl = f"Fatura {fatura_mes_curto}"
    elif due_dt < ov["fatura_atual_venc"]:
        ciclo_tipo = "anterior"
        ciclo_lbl = f"Fatura Anterior ({fatura_mes_curto})"
    else:
        ciclo_tipo = "futura"
        ciclo_lbl = f"Fatura {fatura_mes_curto}"

    return {
        "data_compra": p_dt,
        "data_fechamento": close_dt,
        "data_limite_compra": limite_compra_dt,
        "data_limite_compra_str": limite_compra_dt.strftime("%d/%m"),
        "data_vencimento": due_dt,
        "data_vencimento_str": due_dt.strftime("%d/%m/%Y"),
        "fatura_ym": fatura_ym,
        "fatura_mes_curto": fatura_mes_curto,
        "antes_fechamento": before_close,
        "ciclo_tipo": ciclo_tipo,
        "ciclo_label": ciclo_lbl,
    }


def get_card_cycle_window(card: dict, ref_today: datetime.date | None = None) -> dict:
    """
    Determina as janelas da Fatura Atual e Próxima Fatura na data de referência:
      - Se já fechou no mês atual e o vencimento dessa fatura fechada ainda é >= hoje,
        ela permanece como 'Fatura Atual (Fechada)' enquanto compras de hoje já vão para
        a 'Próxima Fatura (Aberta)'.
      - Caso contrário, compras de hoje entram direto na 'Fatura Atual (Aberta)'.
    """
    today = ref_today or datetime.date.today()
    c_day = max(1, min(31, int((card or {}).get("dia_fechamento") or 1)))
    v_day = max(1, min(31, int((card or {}).get("dia_vencimento") or 10)))

    close_m = _clamp_day(today.year, today.month, c_day)
    if today < close_m:
        open_close_dt = close_m
    else:
        ny, nm = _add_months_ym(today.year, today.month, 1)
        open_close_dt = _clamp_day(ny, nm, c_day)

    if v_day > c_day:
        open_due_dt = _clamp_day(open_close_dt.year, open_close_dt.month, v_day)
    else:
        dy, dm = _add_months_ym(open_close_dt.year, open_close_dt.month, 1)
        open_due_dt = _clamp_day(dy, dm, v_day)

    prev_close_dt = _add_months_date(open_close_dt, -1, target_day=c_day)
    prev_due_dt = _add_months_date(open_due_dt, -1, target_day=v_day)

    if today >= close_m and prev_due_dt >= today:
        fatura_atual_fechamento = prev_close_dt
        fatura_atual_venc = prev_due_dt
        fatura_atual_fechada = True
        prox_fatura_fechamento = open_close_dt
        prox_fatura_venc = open_due_dt
    else:
        fatura_atual_fechamento = open_close_dt
        fatura_atual_venc = open_due_dt
        fatura_atual_fechada = False
        nxt_close = _add_months_date(open_close_dt, 1, target_day=c_day)
        nxt_due = _add_months_date(open_due_dt, 1, target_day=v_day)
        prox_fatura_fechamento = nxt_close
        prox_fatura_venc = nxt_due

    fatura_atual_ate = fatura_atual_fechamento - datetime.timedelta(days=1)
    prox_fatura_ate = prox_fatura_fechamento - datetime.timedelta(days=1)
    return {
        "fatura_atual_fechamento": fatura_atual_fechamento,
        "fatura_atual_ate": fatura_atual_ate,
        "fatura_atual_venc": fatura_atual_venc,
        "fatura_atual_ym": fatura_atual_venc.strftime("%Y-%m"),
        "fatura_atual_mes_curto": format_fatura_mes_curto(fatura_atual_venc),
        "fatura_atual_fechada": fatura_atual_fechada,
        "prox_fatura_fechamento": prox_fatura_fechamento,
        "prox_fatura_inicio": fatura_atual_fechamento,
        "prox_fatura_ate": prox_fatura_ate,
        "prox_fatura_venc": prox_fatura_venc,
        "prox_fatura_ym": prox_fatura_venc.strftime("%Y-%m"),
        "prox_fatura_mes_curto": format_fatura_mes_curto(prox_fatura_venc),
    }


def _match_item_card(item: dict, cards_by_id: dict[str, dict], principal_card: dict | None) -> dict | None:
    cid = str(item.get("cartao_id") or "").strip()
    if cid and cid in cards_by_id:
        return cards_by_id[cid]
    return None


def summarize_carteira_cards(ref_today: datetime.date | None = None) -> dict:
    """
    Consolida compras da produção e despesas em Finanças no Cartão de Crédito por cartão:
      - Fatura Atual (total, pago, em aberto, itens)
      - Próxima Fatura (total, itens)
      - Faturas Anteriores / Futuras
      - Itens em crédito ainda sem cartão vinculado (ex.: compra lançada antes de cadastrar cartão)
    """
    from data.compras_db import get_all_compras
    from data.financas_db import get_financas_lancamentos_for_view

    today = ref_today or datetime.date.today()
    cards = get_all_cartoes(force_reload=True, include_inactive=False)
    cards_by_id = {str(c["id"]): c for c in cards}
    principal = get_principal_cartao()

    all_fin = get_financas_lancamentos_for_view(force_reload=True)
    paid_by_target: dict[str, float] = {}
    card_pool_paid: dict[str, float] = {}  # pagamentos diretos de fatura por cartão/fatura
    unassigned_pool_paid = 0.0

    for it in all_fin:
        treg = str(it.get("tipo_reg") or "").strip().lower()
        if treg not in ("pagamento_fatura", "pagamento_despesa"):
            continue
        val = float(it.get("valor") or 0.0)
        if val <= 0:
            continue
        tkey = str(it.get("target_key") or "fatura_geral").strip()
        paid_by_target[tkey] = paid_by_target.get(tkey, 0.0) + val
        if tkey.startswith("cartao:"):
            parts = tkey.split(":")
            c_id_k = parts[1] if len(parts) > 1 else ""
            ym_k = parts[2] if len(parts) > 2 else ""
            pool_k = f"{c_id_k}:{ym_k}"
            card_pool_paid[pool_k] = card_pool_paid.get(pool_k, 0.0) + val
        elif tkey in ("capital_giro", "fatura_geral"):
            unassigned_pool_paid += val

    raw_credit_entries: list[dict] = []

    # 1. Compras da Produção em Crédito
    for cp in (get_all_compras(force_reload=True) or []):
        if not isinstance(cp, dict):
            continue
        pag = str(cp.get("pagamento") or "").strip().lower()
        if "créd" not in pag and "cred" not in pag:
            continue
        tot = round(float(cp.get("total") or 0.0), 2)
        if tot <= 0:
            continue
        key = f"compra:{cp.get('id')}"
        pago = round(paid_by_target.get(key, 0.0), 2)
        cod = str(cp.get("codigo") or f"CMP-{cp.get('id', '')}").strip()
        forn = str(cp.get("fornecedor") or "Fornecedor").strip()
        dt_compra = _parse_any_date(cp.get("data")) or today
        dt_venc = _parse_any_date(cp.get("data_vencimento"))
        raw_credit_entries.append({
            "source": "compra",
            "source_id": cp.get("id"),
            "key": key,
            "titulo": f"{cod} • {forn}",
            "categoria": str(cp.get("categoria") or "Capital de giro").strip(),
            "data_compra": dt_compra,
            "data_compra_str": dt_compra.strftime("%d/%m/%Y"),
            "data_vencimento_saved": dt_venc,
            "fatura_ym_saved": str(cp.get("fatura_ym") or "").strip(),
            "cartao_id": str(cp.get("cartao_id") or "").strip(),
            "cartao_nome": str(cp.get("cartao_nome") or "").strip(),
            "valor": tot,
            "pago": pago,
            "saldo": round(max(0.0, tot - pago), 2),
        })

    # 2. Despesas em Finanças no Cartão de Crédito
    for fn in all_fin:
        if str(fn.get("tipo_reg") or "despesa").strip().lower() != "despesa":
            continue
        meio = str(fn.get("meio") or "").strip().lower()
        if "créd" not in meio and "cred" not in meio:
            continue
        tot = round(float(fn.get("valor") or 0.0), 2)
        if tot <= 0:
            continue
        key = str(fn.get("record_key") or f"fin:{fn.get('id')}")
        pago = round(paid_by_target.get(key, 0.0), 2)
        dt_lanc = _parse_any_date(fn.get("data_lancamento") or fn.get("data")) or today
        dt_venc = _parse_any_date(fn.get("data_vencimento") or fn.get("data"))
        raw_credit_entries.append({
            "source": "financas",
            "source_id": fn.get("id"),
            "key": key,
            "titulo": str(fn.get("descricao") or "Despesa no Crédito").strip(),
            "categoria": str(fn.get("categoria_fin") or "Custo operacional").strip(),
            "data_compra": dt_lanc,
            "data_compra_str": dt_lanc.strftime("%d/%m/%Y"),
            "data_vencimento_saved": dt_venc,
            "fatura_ym_saved": str(fn.get("fatura_ym") or "").strip(),
            "cartao_id": str(fn.get("cartao_id") or "").strip(),
            "cartao_nome": str(fn.get("cartao_nome") or "").strip(),
            "valor": tot,
            "pago": pago,
            "saldo": round(max(0.0, tot - pago), 2),
        })

    summaries: list[dict] = []
    unlinked_entries: list[dict] = []

    for c in cards:
        win = get_card_cycle_window(c, ref_today=today)
        summaries.append({
            "card": c,
            "window": win,
            "fatura_atual_bruto": 0.0,
            "fatura_atual_aberta": 0.0,
            "fatura_atual_itens": [],
            "prox_fatura_bruto": 0.0,
            "prox_fatura_aberta": 0.0,
            "prox_fatura_itens": [],
            "anteriores_aberta": 0.0,
            "anteriores_itens": [],
            "futuras_aberta": 0.0,
            "total_em_aberto": 0.0,
            "limite_disponivel": round(max(0.0, float(c.get("limite") or 0.0)), 2),
        })

    sum_by_cid = {str(s["card"]["id"]): s for s in summaries}

    for ent in raw_credit_entries:
        card = _match_item_card(ent, cards_by_id, principal)
        if card is None:
            if ent["saldo"] > 0.009:
                unlinked_entries.append(ent)
            continue

        s_obj = sum_by_cid[str(card["id"])]
        win = s_obj["window"]

        calc = compute_card_invoice_dates(card, ent["data_compra"], ref_today=today)
        venc_dt = ent["data_vencimento_saved"] or calc["data_vencimento"]
        f_ym = ent["fatura_ym_saved"] or venc_dt.strftime("%Y-%m")

        row_e = {
            **ent,
            "data_vencimento": venc_dt.strftime("%d/%m/%Y"),
            "fatura_ym": f_ym,
        }

        if f_ym == win["fatura_atual_ym"]:
            s_obj["fatura_atual_bruto"] = round(s_obj["fatura_atual_bruto"] + ent["valor"], 2)
            s_obj["fatura_atual_aberta"] = round(s_obj["fatura_atual_aberta"] + ent["saldo"], 2)
            s_obj["fatura_atual_itens"].append(row_e)
        elif f_ym == win["prox_fatura_ym"]:
            s_obj["prox_fatura_bruto"] = round(s_obj["prox_fatura_bruto"] + ent["valor"], 2)
            s_obj["prox_fatura_aberta"] = round(s_obj["prox_fatura_aberta"] + ent["saldo"], 2)
            s_obj["prox_fatura_itens"].append(row_e)
        elif f_ym < win["fatura_atual_ym"]:
            s_obj["anteriores_aberta"] = round(s_obj["anteriores_aberta"] + ent["saldo"], 2)
            s_obj["anteriores_itens"].append(row_e)
        else:
            s_obj["futuras_aberta"] = round(s_obj["futuras_aberta"] + ent["saldo"], 2)

    tot_atual_all = 0.0
    tot_prox_all = 0.0
    tot_lim_disp = 0.0
    for s_obj in summaries:
        cid_s = str(s_obj["card"]["id"])
        win = s_obj["window"]
        # Abate eventuais pagamentos feitos diretamente para a fatura deste cartão
        pool_atual = card_pool_paid.get(f"{cid_s}:{win['fatura_atual_ym']}", 0.0) + card_pool_paid.get(f"{cid_s}:", 0.0)
        pool_prox = card_pool_paid.get(f"{cid_s}:{win['prox_fatura_ym']}", 0.0)
        s_obj["fatura_atual_aberta"] = round(max(0.0, s_obj["fatura_atual_aberta"] - pool_atual), 2)
        s_obj["prox_fatura_aberta"] = round(max(0.0, s_obj["prox_fatura_aberta"] - pool_prox), 2)
        s_obj["total_em_aberto"] = round(
            s_obj["fatura_atual_aberta"] + s_obj["prox_fatura_aberta"] + s_obj["anteriores_aberta"] + s_obj["futuras_aberta"],
            2,
        )
        lim = float(s_obj["card"].get("limite") or 0.0)
        s_obj["limite_disponivel"] = round(max(0.0, lim - s_obj["total_em_aberto"]), 2) if lim > 0 else 0.0
        tot_atual_all += s_obj["fatura_atual_aberta"]
        tot_prox_all += s_obj["prox_fatura_aberta"]
        tot_lim_disp += s_obj["limite_disponivel"]

    return {
        "cards": summaries,
        "unlinked_entries": unlinked_entries,
        "unlinked_total": round(sum(e["saldo"] for e in unlinked_entries), 2),
        "total_fatura_atual": round(tot_atual_all, 2),
        "total_prox_fatura": round(tot_prox_all, 2),
        "total_limite_disponivel": round(tot_lim_disp, 2),
        "unassigned_pool_paid": round(unassigned_pool_paid, 2),
    }


def assign_card_to_unlinked_credit_entries(card_id: int) -> dict:
    """
    Vincula compras da produção e despesas em Finanças em Crédito ainda sem cartão
    ao cartão informado, recalculando o vencimento pelo dia de fechamento e vencimento do cartão.
    """
    from data.compras_db import get_all_compras, save_compra
    from data.financas_db import _persist_financas, get_financas_lancamentos

    card = get_cartao_by_id(card_id)
    if card is None:
        return {"ok": False, "updated_compras": 0, "updated_financas": 0}

    c_name = format_cartao_label(card)
    upd_cp = 0
    for cp in get_all_compras(force_reload=True):
        pag = str(cp.get("pagamento") or "").strip().lower()
        if ("créd" not in pag and "cred" not in pag) or cp.get("cartao_id"):
            continue
        calc = compute_card_invoice_dates(card, cp.get("data"))
        save_compra({
            **cp,
            "cartao_id": card["id"],
            "cartao_nome": c_name,
            "data_vencimento": calc["data_vencimento_str"],
            "fatura_ym": calc["fatura_ym"],
        })
        upd_cp += 1

    upd_fn = 0
    fin_items = get_financas_lancamentos(force_reload=True)
    for idx, fn in enumerate(fin_items):
        if str(fn.get("tipo_reg") or "despesa").strip().lower() != "despesa":
            continue
        meio = str(fn.get("meio") or "").strip().lower()
        if ("créd" not in meio and "cred" not in meio) or fn.get("cartao_id"):
            continue
        p_idx = int(fn.get("parcela_idx") or 1)
        base_dt = fn.get("data_lancamento") or fn.get("data")
        calc = compute_card_invoice_dates(card, base_dt, parcela_idx=p_idx)
        fin_items[idx] = {
            **fn,
            "cartao_id": card["id"],
            "cartao_nome": c_name,
            "data_vencimento": calc["data_vencimento_str"],
            "data": calc["data_vencimento_str"],
            "fatura_ym": calc["fatura_ym"],
        }
        upd_fn += 1

    if upd_fn > 0:
        _persist_financas(fin_items)

    return {"ok": True, "updated_compras": upd_cp, "updated_financas": upd_fn}
