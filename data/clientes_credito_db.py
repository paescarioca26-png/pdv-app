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
from data.sistema_config_db import get_complemento_config
from data.vendas_db import load_vendas, load_orcamentos, is_orcamento_record


def resolve_cliente_prazo_atraso(cli: dict | None, comp_cfg: dict | None = None) -> tuple[int, str]:
    """Retorna (prazo_dias, prazo_tipo ['corridos'|'uteis']) para vencimento das notas do cliente."""
    cfg = comp_cfg if comp_cfg is not None else get_complemento_config()
    c = cli if isinstance(cli, dict) else {}
    raw_d = c.get("prazo_atraso_dias")
    dias = None
    if raw_d not in (None, ""):
        try:
            d_i = int(raw_d)
            if d_i >= 1:
                dias = d_i
        except Exception:
            dias = None
    if dias is None:
        try:
            dias = max(1, int(cfg.get("atraso_padrao_dias") or 7))
        except Exception:
            dias = 7

    raw_tp = str(c.get("prazo_atraso_tipo") or "").strip().lower()
    if raw_tp:
        tipo = "uteis" if ("ute" in raw_tp or "úte" in raw_tp) else "corridos"
    else:
        cfg_tp = str(cfg.get("atraso_padrao_tipo") or "corridos").strip().lower()
        tipo = "uteis" if ("ute" in cfg_tp or "úte" in cfg_tp) else "corridos"
    return dias, tipo


def calc_data_vencimento_nota(
    emissao_dt: datetime.datetime | datetime.date | None,
    prazo_dias: int,
    prazo_tipo: str = "corridos",
) -> datetime.date | None:
    """Calcula a data limite para pagamento (dias úteis Seg–Sex ou dias corridos após a emissão)."""
    if emissao_dt is None or emissao_dt == datetime.datetime.min:
        return None
    d_ini = emissao_dt.date() if isinstance(emissao_dt, datetime.datetime) else emissao_dt
    n = max(1, int(prazo_dias or 1))
    if str(prazo_tipo or "").strip().lower().startswith("ute"):
        cur = d_ini
        added = 0
        while added < n:
            cur += datetime.timedelta(days=1)
            if cur.weekday() < 5:  # Seg..Sex
                added += 1
        return cur
    return d_ini + datetime.timedelta(days=n)


def is_nota_em_atraso(
    emissao_dt: datetime.datetime | datetime.date | None,
    prazo_dias: int,
    prazo_tipo: str = "corridos",
    ref_date: datetime.date | None = None,
) -> bool:
    """Retorna True se já passou da data de vencimento calculada após a emissão."""
    venc = calc_data_vencimento_nota(emissao_dt, prazo_dias, prazo_tipo)
    if venc is None:
        return False
    hoje = ref_date or datetime.date.today()
    return hoje > venc


def _norm_cli_name(nome: str) -> str:
    return " ".join(str(nome or "").strip().lower().split())


def _match_cliente(rec_cid, rec_nome: str, cliente_id, nome_norm: str) -> bool:
    if cliente_id is not None and rec_cid is not None and str(rec_cid) == str(cliente_id):
        return True
    return bool(nome_norm and _norm_cli_name(rec_nome) == nome_norm)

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
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("clientes_credito")
    except Exception:
        pass


def registrar_pagamento_cliente(
    cliente_id,
    valor: float,
    forma: str = "Dinheiro",
    obs: str = "",
    cliente_nome: str = "",
    data_pagamento: str | None = None,
    pedido_numero: int | str | None = None,
) -> dict:
    """Registra um pagamento abatendo o saldo devedor de um cliente."""
    items = load_lancamentos()
    next_id = max([int(it.get("id", 0)) for it in items if str(it.get("id", "")).isdigit()], default=0) + 1
    now = datetime.datetime.now()
    now_str = now.strftime("%d/%m/%y %H:%M")
    if data_pagamento:
        dt_p = _parse_dt(data_pagamento)
        if dt_p is not None:
            now_str = f"{dt_p.strftime('%d/%m/%y')} {now.strftime('%H:%M')}"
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
    if pedido_numero not in (None, ""):
        rec["pedido_numero"] = pedido_numero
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
    raw_st = str(venda.get("status", "")).strip().lower()
    if venda.get("cancelada") or venda.get("orcamento") or raw_st in ("cancelada", "cancelado", "orçamento", "orcamento"):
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
    hoje = now.date()
    comp_cfg = get_complemento_config()

    prazo_orders_by_key: dict[str, list[dict]] = {}
    pago_list_by_key: dict[str, list[dict]] = {}
    extra_deb_by_key: dict[str, float] = {}

    cid_to_canon: dict[str, str] = {}
    nome_to_canon: dict[str, str] = {}
    for c_ref in clientes:
        c_id = c_ref.get("id")
        c_nm = _norm_cli_name(c_ref.get("nome") or "")
        canon = f"id:{c_id}" if c_id is not None else (f"nm:{c_nm}" if c_nm else "")
        if not canon:
            continue
        if c_id is not None:
            cid_to_canon[str(c_id)] = canon
        if c_nm:
            nome_to_canon[c_nm] = canon

    def _canon_key(cid_val, nm_val: str) -> str:
        if cid_val is not None and str(cid_val) in cid_to_canon:
            return cid_to_canon[str(cid_val)]
        nm_k = _norm_cli_name(nm_val)
        if nm_k and nm_k in nome_to_canon:
            return nome_to_canon[nm_k]
        if cid_val is not None:
            return f"id:{cid_val}"
        return f"nm:{nm_k}" if nm_k else ""

    for v in vendas:
        v_prazo = _is_venda_a_prazo(v)
        if v_prazo <= 0:
            continue
        ck = _canon_key(v.get("cliente_id"), str(v.get("cliente") or ""))
        if not ck:
            continue
        dt = _parse_dt(v.get("data_hora", ""))
        prazo_orders_by_key.setdefault(ck, []).append({
            "numero": v.get("numero"),
            "_dt": dt or datetime.datetime.min,
            "prazo_inicial": round(v_prazo, 2),
            "abatido": 0.0,
        })

    for it in lancs:
        val = float(it.get("valor") or 0.0)
        if val <= 0:
            continue
        ck = _canon_key(it.get("cliente_id"), str(it.get("cliente_nome") or ""))
        if not ck:
            continue
        if it.get("tipo", "pagamento") == "pagamento":
            dt_it = _parse_dt(it.get("data_hora", ""))
            pago_list_by_key.setdefault(ck, []).append({
                "id": it.get("id") or 0,
                "_dt": dt_it or datetime.datetime.min,
                "valor": round(val, 2),
                "pedido_numero": it.get("pedido_numero"),
            })
        else:
            extra_deb_by_key[ck] = extra_deb_by_key.get(ck, 0.0) + val

    rows = []
    total_devedor = 0.0
    clientes_ativos = 0
    clientes_com_debito = 0
    maior_saldo = 0.0
    maior_cliente = ""

    for cli in clientes:
        cid = cli.get("id")
        nome = str(cli.get("nome") or "Cliente sem nome").strip()
        ck = _canon_key(cid, nome)
        ativo = bool(cli.get("ativo", True))
        if ativo:
            clientes_ativos += 1

        try:
            limite = max(0.0, float(cli.get("limite_credito", cli.get("limite_prazo", 0.0)) or 0.0))
        except Exception:
            limite = 0.0

        orders = [dict(o) for o in prazo_orders_by_key.get(ck, [])]
        orders.sort(key=lambda o: (o["_dt"], int(o["numero"] or 0) if str(o["numero"] or "").isdigit() else 0))
        pags_c = sorted(
            pago_list_by_key.get(ck, []),
            key=lambda p: (p["_dt"], int(p["id"] or 0) if str(p["id"] or "").isdigit() else 0),
        )
        for pg in pags_c:
            rem = float(pg["valor"] or 0.0)
            p_num = pg.get("pedido_numero")
            if p_num not in (None, ""):
                for o in orders:
                    if str(o.get("numero")) == str(p_num):
                        falta = max(0.0, round(o["prazo_inicial"] - o["abatido"], 2))
                        usado = min(rem, falta)
                        if usado > 0:
                            o["abatido"] = round(o["abatido"] + usado, 2)
                            rem = round(rem - usado, 2)
                        break
            if rem > 0.005:
                for o in orders:
                    if rem <= 0.005:
                        break
                    falta = max(0.0, round(o["prazo_inicial"] - o["abatido"], 2))
                    if falta > 0:
                        usado = min(rem, falta)
                        o["abatido"] = round(o["abatido"] + usado, 2)
                        rem = round(rem - usado, 2)

        deb_orders = sum(float(o["prazo_inicial"]) for o in orders)
        extra_deb = float(extra_deb_by_key.get(ck, 0.0))
        pag_tot = sum(float(p["valor"]) for p in pags_c)
        saldo = max(0.0, round(deb_orders + extra_deb - pag_tot, 2))

        if saldo > 0:
            clientes_com_debito += 1
            total_devedor += saldo
            if saldo > maior_saldo:
                maior_saldo = saldo
                maior_cliente = nome

        p_dias, p_tipo = resolve_cliente_prazo_atraso(cli, comp_cfg)
        atraso_qtd = 0
        oldest_open_dt = None
        for o in orders:
            falta_o = max(0.0, round(o["prazo_inicial"] - o["abatido"], 2))
            if falta_o > 0.005:
                if oldest_open_dt is None or (o["_dt"] != datetime.datetime.min and o["_dt"] < oldest_open_dt):
                    oldest_open_dt = o["_dt"]
                if is_nota_em_atraso(o["_dt"], p_dias, p_tipo, ref_date=hoje):
                    atraso_qtd += 1

        em_atraso = bool(saldo > 0.005 and (atraso_qtd > 0 or cli.get("atraso")))
        if saldo <= 0.005:
            status = "Em Dia"
        elif em_atraso:
            status = "Em Atraso"
        else:
            status = "Em Aberto"

        phone = str(cli.get("telefone_celular") or cli.get("telefone_comercial") or "").strip() or "—"
        cat = str(cli.get("categoria") or "Padrão").strip() or "Padrão"
        rows.append({
            "id": cid,
            "nome": nome,
            "telefone": phone,
            "cpf": str(cli.get("cpf") or cli.get("identificador") or "").strip(),
            "categoria": cat,
            "ativo": ativo,
            "limite_prazo": limite,
            "prazo_atraso_dias": p_dias,
            "prazo_atraso_tipo": p_tipo,
            "atraso_qtd": atraso_qtd,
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


def get_clientes_em_atraso_keys() -> tuple[set[str], set[str]]:
    """Retorna (ids_str_set, nomes_norm_set) dos clientes que possuem pelo menos uma nota em atraso."""
    ids_set: set[str] = set()
    names_set: set[str] = set()
    try:
        rows, _ = get_resumo_clientes()
        for r in rows:
            if r.get("status") == "Em Atraso":
                cid = r.get("id")
                nm = _norm_cli_name(r.get("nome") or "")
                if cid is not None and str(cid).strip() != "":
                    ids_set.add(str(cid).strip())
                if nm:
                    names_set.add(nm)
    except Exception:
        pass
    return ids_set, names_set


def get_clientes_frequencia_map(ref_date: datetime.date | None = None) -> tuple[dict[str, int], dict[str, int], dict]:
    """
    Calcula quantos dias úteis distintos cada cliente comprou na semana atual e nos últimos 7 dias.
    Retorna (dias_por_id, dias_por_nome_norm, cfg_complemento).
    """
    cfg = get_complemento_config()
    valid_weekdays = set(int(x) for x in (cfg.get("dias_uteis_semana") or [0, 1, 2, 3, 4, 5]))
    today = ref_date or datetime.date.today()
    week_start = today - datetime.timedelta(days=today.weekday())
    win7_start = today - datetime.timedelta(days=6)

    week_days_id: dict[str, set[datetime.date]] = {}
    win7_days_id: dict[str, set[datetime.date]] = {}
    week_days_nm: dict[str, set[datetime.date]] = {}
    win7_days_nm: dict[str, set[datetime.date]] = {}

    for v in (load_vendas() or []):
        if not isinstance(v, dict) or is_orcamento_record(v):
            continue
        raw_st = str(v.get("status", "")).strip().lower()
        if v.get("cancelada") or raw_st in ("cancelada", "cancelado"):
            continue
        dt = _parse_dt(str(v.get("data_hora") or ""))
        if dt is None:
            continue
        d = dt.date()
        if d > today or d < min(week_start, win7_start):
            continue
        if d.weekday() not in valid_weekdays:
            continue
        cid = v.get("cliente_id")
        cid_s = str(cid).strip() if cid is not None and str(cid).strip() != "" else ""
        nm_k = _norm_cli_name(v.get("cliente") or "")
        if d >= week_start:
            if cid_s:
                week_days_id.setdefault(cid_s, set()).add(d)
            if nm_k:
                week_days_nm.setdefault(nm_k, set()).add(d)
        if d >= win7_start:
            if cid_s:
                win7_days_id.setdefault(cid_s, set()).add(d)
            if nm_k:
                win7_days_nm.setdefault(nm_k, set()).add(d)

    cnt_id: dict[str, int] = {}
    for k in (set(week_days_id) | set(win7_days_id)):
        cnt_id[k] = max(len(week_days_id.get(k, ())), len(win7_days_id.get(k, ())))

    cnt_nm: dict[str, int] = {}
    for k in (set(week_days_nm) | set(win7_days_nm)):
        cnt_nm[k] = max(len(week_days_nm.get(k, ())), len(win7_days_nm.get(k, ())))

    return cnt_id, cnt_nm, cfg


def get_pedidos_cliente(cliente_id, cliente_nome: str = "") -> tuple[list[dict], dict]:
    """
    Retorna a lista completa de pedidos do cliente com abatimentos aplicados (diretos + FIFO)
    e o resumo financeiro consolidado + extrato de pagamentos para a página Histórico do Cliente.
    """
    nome_norm = _norm_cli_name(cliente_nome)
    now = datetime.datetime.now()

    clientes = list(get_all_clientes())
    cli_obj = None
    for c in clientes:
        if _match_cliente(c.get("id"), c.get("nome", ""), cliente_id, nome_norm):
            cli_obj = c
            break
    if cli_obj is None:
        cli_obj = {"id": cliente_id, "nome": cliente_nome or "Cliente", "limite_credito": 0.0, "ativo": True}

    if not nome_norm:
        nome_norm = _norm_cli_name(cli_obj.get("nome", ""))

    # Orçamentos primeiro (migra automaticamente eventuais registros legados em vendas.json)
    orcs_cli = []
    for o in load_orcamentos():
        raw_st = str(o.get("status", "")).strip().lower()
        if o.get("cancelada") or raw_st in ("cancelada", "cancelado"):
            continue
        if _match_cliente(o.get("cliente_id"), o.get("cliente", ""), cliente_id, nome_norm):
            orcs_cli.append(o)

    vendas_cli = []
    for v in load_vendas():
        raw_st = str(v.get("status", "")).strip().lower()
        if v.get("cancelada") or raw_st in ("cancelada", "cancelado") or is_orcamento_record(v):
            continue
        if _match_cliente(v.get("cliente_id"), v.get("cliente", ""), cliente_id, nome_norm):
            vendas_cli.append(v)

    lancs_cli = []
    lanc_pags = []
    for it in load_lancamentos():
        it_cid = it.get("cliente_id")
        it_nome = str(it.get("cliente_nome") or "").strip().lower()
        if (cliente_id is not None and it_cid == cliente_id) or (nome_norm and it_nome == nome_norm):
            lancs_cli.append(it)
            if it.get("tipo", "pagamento") == "pagamento":
                dt_it = _parse_dt(it.get("data_hora", ""))
                lanc_pags.append({
                    "id": it.get("id"),
                    "_sort_seq": 0,
                    "origem": "lancamento",
                    "data_hora": str(it.get("data_hora") or ""),
                    "data_fmt": dt_it.strftime("%d/%m/%Y") if dt_it else str(it.get("data_hora") or "—")[:10],
                    "forma": str(it.get("forma") or "Dinheiro"),
                    "obs": str(it.get("obs") or "Recebimento registrado"),
                    "valor": round(float(it.get("valor") or 0.0), 2),
                    "pedido_numero": it.get("pedido_numero"),
                    "pedido_fmt": "",
                    "saldo_pedido_apos": None,
                    "tipo_baixa": "Recebimento",
                    "_dt": dt_it or datetime.datetime.min,
                })

    # Monta registros base dos pedidos, orçamentos e pagamentos efetuados no ato da compra (à vista / entrada)
    pedidos = []
    avista_pags = []
    for v in (vendas_cli + orcs_cli):
        is_orc = is_orcamento_record(v)
        val_total = round(max(0.0, float(v.get("valor") or 0.0)), 2)
        if is_orc:
            v_prazo = 0.0
            pago_avista = 0.0
        else:
            v_prazo = _is_venda_a_prazo(v)
            if v_prazo > val_total and val_total > 0:
                v_prazo = val_total
            pago_avista = max(0.0, round(val_total - v_prazo, 2))
        dt = _parse_dt(v.get("data_hora", ""))
        num = v.get("numero")
        cod = str(v.get("codigo") or "")
        if num not in (None, ""):
            try:
                num_str = f"#{int(num):05d}"
            except Exception:
                num_str = f"#{num}"
        elif cod:
            num_str = f"#{cod[-5:]}"
        else:
            num_str = "#00000"

        if pago_avista > 0.005:
            avista_parts = []
            rem_av = pago_avista
            for pg_v in v.get("pagamentos") or []:
                f_str = str(pg_v.get("forma") or "Dinheiro").strip() or "Dinheiro"
                fl = f_str.lower()
                if "prazo" in fl or "fiado" in fl or "credi" in fl:
                    continue
                try:
                    pv = round(float(pg_v.get("valor") or 0.0), 2)
                except Exception:
                    pv = 0.0
                if pv <= 0.005 or rem_av <= 0.005:
                    continue
                efetivo = min(pv, rem_av)
                rem_av = round(rem_av - efetivo, 2)
                avista_parts.append((f_str, efetivo))
            if not avista_parts:
                f_fb = str(v.get("forma_pagamento") or "Dinheiro").strip() or "Dinheiro"
                avista_parts.append((f_fb, pago_avista))
            elif rem_av > 0.005:
                avista_parts[-1] = (avista_parts[-1][0], round(avista_parts[-1][1] + rem_av, 2))

            saldo_corrente = val_total
            for seq_i, (f_part, val_part) in enumerate(avista_parts):
                saldo_corrente = max(0.0, round(saldo_corrente - val_part, 2))
                avista_pags.append({
                    "id": None,
                    "_sort_seq": seq_i,
                    "origem": "venda",
                    "data_hora": str(v.get("data_hora") or ""),
                    "data_fmt": dt.strftime("%d/%m/%Y") if dt else str(v.get("data_hora") or "—")[:10],
                    "forma": f_part,
                    "obs": "Pagamento na compra",
                    "valor": round(val_part, 2),
                    "pedido_numero": num,
                    "pedido_fmt": f"Pedido {num_str}",
                    "saldo_pedido_apos": saldo_corrente,
                    "tipo_baixa": "Quitação" if saldo_corrente <= 0.005 else "Pagamento Parcial",
                    "_dt": dt or datetime.datetime.min,
                })

        pedidos.append({
            "numero": num,
            "numero_fmt": num_str,
            "codigo": cod,
            "data_hora": str(v.get("data_hora") or ""),
            "data_fmt": dt.strftime("%d/%m/%Y") if dt else str(v.get("data_hora") or "—")[:10],
            "_dt": dt or datetime.datetime.min,
            "valor_pedido": val_total,
            "prazo_inicial": v_prazo,
            "pago_avista": pago_avista,
            "abatido_credito": 0.0,
            "pagamentos_vinculados": [],
            "itens": list(v.get("itens") or []),
            "pagamentos_venda": list(v.get("pagamentos") or []),
            "vendedor": str(v.get("vendedor") or "—"),
            "cliente": str(v.get("cliente") or cli_obj.get("nome") or ""),
            "cliente_id": v.get("cliente_id") if v.get("cliente_id") is not None else cli_obj.get("id"),
            "cpf_nota": str(v.get("cpf_nota") or ""),
            "orcamento": is_orc,
        })

    # Ordena do mais antigo ao mais novo para alocação FIFO dos pagamentos recebidos
    pedidos.sort(key=lambda p: (p["_dt"], int(p["numero"] or 0) if str(p["numero"] or "").isdigit() else 0))

    # 1) Alocar pagamentos direcionados a um pedido específico
    sobra_queue = []
    pags_fifo = sorted(lanc_pags, key=lambda r: (r["_dt"], int(r["id"] or 0)))
    for pg in pags_fifo:
        rem = float(pg["valor"] or 0.0)
        p_num = pg.get("pedido_numero")
        if p_num not in (None, ""):
            for p in pedidos:
                if str(p.get("numero")) == str(p_num) or str(p.get("numero_fmt")) == str(p_num):
                    falta = max(0.0, round(p["prazo_inicial"] - p["abatido_credito"], 2))
                    usado = min(rem, falta)
                    if usado > 0:
                        p["abatido_credito"] = round(p["abatido_credito"] + usado, 2)
                        p["pagamentos_vinculados"].append(pg)
                        rem = round(rem - usado, 2)
                        saldo_apos = max(0.0, round(p["prazo_inicial"] - p["abatido_credito"], 2))
                        pg["pedido_fmt"] = f"Pedido {p['numero_fmt']}"
                        pg["saldo_pedido_apos"] = saldo_apos
                        pg["tipo_baixa"] = "Quitação" if saldo_apos <= 0.005 else "Pagamento Parcial"
                    elif not pg["pedido_fmt"]:
                        pg["pedido_fmt"] = f"Pedido {p['numero_fmt']}"
                    break
        if rem > 0:
            sobra_queue.append([pg, rem])

    # 2) Alocar saldo restante dos pagamentos em ordem FIFO nos pedidos com débito em aberto
    for pg, rem in sobra_queue:
        touched = []
        for p in pedidos:
            if rem <= 0:
                break
            falta = max(0.0, round(p["prazo_inicial"] - p["abatido_credito"], 2))
            if falta > 0:
                usado = min(rem, falta)
                p["abatido_credito"] = round(p["abatido_credito"] + usado, 2)
                if pg not in p["pagamentos_vinculados"]:
                    p["pagamentos_vinculados"].append(pg)
                rem = round(rem - usado, 2)
                saldo_apos = max(0.0, round(p["prazo_inicial"] - p["abatido_credito"], 2))
                touched.append((p["numero_fmt"], saldo_apos))
        if not pg["pedido_fmt"]:
            if len(touched) == 1:
                num_fmt, s_apos = touched[0]
                pg["pedido_fmt"] = f"Pedido {num_fmt}"
                pg["saldo_pedido_apos"] = s_apos
                pg["tipo_baixa"] = "Quitação" if s_apos <= 0.005 else "Pagamento Parcial"
            elif len(touched) > 1:
                last_num, last_saldo = touched[-1]
                pg["pedido_fmt"] = f"Pedidos {', '.join(t[0] for t in touched[:2])}" + (f" (+{len(touched) - 2})" if len(touched) > 2 else "")
                pg["saldo_pedido_apos"] = last_saldo
                pg["tipo_baixa"] = "Quitação" if last_saldo <= 0.005 else "Pagamento Parcial"
            else:
                p_num = pg.get("pedido_numero")
                if str(p_num or "").isdigit():
                    pg["pedido_fmt"] = f"Pedido #{int(p_num):05d}"
                else:
                    pg["pedido_fmt"] = "Recebimento Avulso"
                pg["tipo_baixa"] = pg.get("obs") or "Pagamento"

    # Finaliza métricas e status de cada pedido / orçamento
    total_prazo_ped = 0.0
    p_dias_cli, p_tipo_cli = resolve_cliente_prazo_atraso(cli_obj)
    hoje_d = now.date()
    for p in pedidos:
        if p.get("orcamento"):
            p["valor_pago"] = 0.0
            p["saldo_restante"] = 0.0
            p["status"] = "Orçamento"
            continue
        total_prazo_ped = round(total_prazo_ped + p["prazo_inicial"], 2)
        p["valor_pago"] = min(p["valor_pedido"], round(p["pago_avista"] + p["abatido_credito"], 2))
        p["saldo_restante"] = max(0.0, round(p["prazo_inicial"] - p["abatido_credito"], 2))
        venc_d = calc_data_vencimento_nota(p["_dt"], p_dias_cli, p_tipo_cli)
        p["vencimento"] = venc_d.strftime("%d/%m/%Y") if venc_d else ""
        if p["saldo_restante"] <= 0.005:
            p["saldo_restante"] = 0.0
            p["status"] = "Pago"
        else:
            if is_nota_em_atraso(p["_dt"], p_dias_cli, p_tipo_cli, ref_date=hoje_d) or cli_obj.get("atraso"):
                p["status"] = "Em Atraso"
            elif p["valor_pago"] > 0.005:
                p["status"] = "Parcial"
            else:
                p["status"] = "Em Aberto"

    # Ordena do mais recente para o mais antigo para exibição
    pedidos.sort(key=lambda p: (p["_dt"], int(p["numero"] or 0) if str(p["numero"] or "").isdigit() else 0), reverse=True)
    extrato_pags = sorted(
        lanc_pags + avista_pags,
        key=lambda r: (r["_dt"], int(r.get("id") or 0), int(r.get("_sort_seq") or 0)),
        reverse=True,
    )

    # KPIs oficiais do cliente (alinhados com get_resumo_clientes)
    extra_deb = sum(float(it.get("valor") or 0.0) for it in lancs_cli if it.get("tipo", "pagamento") != "pagamento")
    total_pag = sum(float(it.get("valor") or 0.0) for it in lancs_cli if it.get("tipo", "pagamento") == "pagamento")
    saldo_devedor = max(0.0, round(total_prazo_ped + extra_deb - total_pag, 2))

    try:
        limite = max(0.0, float(cli_obj.get("limite_credito", cli_obj.get("limite_prazo", 0.0)) or 0.0))
    except Exception:
        limite = 0.0

    phone = str(cli_obj.get("telefone_celular") or cli_obj.get("telefone_comercial") or "").strip() or "—"
    cliente_row = {
        "id": cli_obj.get("id"),
        "nome": str(cli_obj.get("nome") or cliente_nome or "Cliente").strip(),
        "telefone": phone,
        "cpf": str(cli_obj.get("cpf") or cli_obj.get("identificador") or "").strip(),
        "categoria": str(cli_obj.get("categoria") or "Padrão").strip() or "Padrão",
        "ativo": bool(cli_obj.get("ativo", True)),
        "limite_prazo": limite,
        "saldo_devedor": saldo_devedor,
        "limite_disponivel": max(0.0, round(limite - saldo_devedor, 2)),
        "cliente": cli_obj,
    }

    summary = {
        "saldo_devedor": saldo_devedor,
        "limite_prazo": limite,
        "limite_disponivel": max(0.0, round(limite - saldo_devedor, 2)),
        "total_pedidos": sum(1 for p in pedidos if not p.get("orcamento")),
        "total_orcamentos": sum(1 for p in pedidos if p.get("orcamento")),
        "cliente_row": cliente_row,
        "extrato_pagamentos": extrato_pags,
    }
    return pedidos, summary


def _fmt_brl_local(val: float) -> str:
    return "R$ " + f"{float(val or 0.0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _norm_forma_display(forma: str) -> str:
    s = str(forma or "Dinheiro").strip() or "Dinheiro"
    fl = s.lower()
    if "pix" in fl:
        return "PIX"
    if "dinheiro" in fl:
        return "Dinheiro"
    if "cart" in fl or "débito" in fl or "debito" in fl or "crédito" in fl or "credito" in fl:
        return "Cartão"
    if "boleto" in fl:
        return "Boleto"
    return s


def _forma_bucket(forma_disp: str) -> str:
    fl = forma_disp.lower()
    if "pix" in fl:
        return "pix"
    if "dinheiro" in fl:
        return "dinheiro"
    if "cart" in fl:
        return "cartao"
    return "outros"


def _add_part(parts: list[tuple[str, float]], forma_disp: str, valor: float):
    for idx, (fn, fv) in enumerate(parts):
        if fn == forma_disp:
            parts[idx] = (fn, round(fv + valor, 2))
            return
    parts.append((forma_disp, round(valor, 2)))


def _format_ref_num(num, cod: str = "") -> str:
    if num not in (None, ""):
        try:
            return f"Pedido #{int(num):03d}"
        except Exception:
            return f"Pedido #{num}"
    if cod:
        return f"Pedido #{cod[-4:]}"
    return "Recebimento Avulso"


def get_extrato_geral_pagamentos() -> tuple[list[dict], dict]:
    """
    Consolida todos os pagamentos recebidos no sistema (à vista, entradas e recebimentos de crediário),
    agrupando pagamentos combinados e calculando os totais por modalidade para os 4 cards KPI.
    """
    vendas = load_vendas()
    lancs = load_lancamentos()
    cli_by_id = {c.get("id"): c for c in get_all_clientes() if c.get("id") is not None}

    # Mapa auxiliar por id de lançamento para herdar tipo_baixa e referência exata calculada pelo FIFO
    fifo_info_by_lanc_id = {}
    seen_clients = set()
    for c in cli_by_id.values():
        ck = (c.get("id"), _norm_cli_name(c.get("nome", "")))
        seen_clients.add(ck)
    for it in lancs:
        if it.get("tipo", "pagamento") == "pagamento":
            seen_clients.add((it.get("cliente_id"), _norm_cli_name(it.get("cliente_nome", ""))))
    for cid_k, cnome_k in seen_clients:
        if cid_k is None and not cnome_k:
            continue
        _, sm_k = get_pedidos_cliente(cid_k, cnome_k)
        for ep in sm_k.get("extrato_pagamentos") or []:
            if ep.get("origem") == "lancamento" and ep.get("id") is not None:
                fifo_info_by_lanc_id[ep["id"]] = ep

    raw_rows = []

    # 1. Pagamentos efetuados diretamente nas vendas (à vista ou entrada junto com venda a prazo)
    for v in vendas:
        raw_st = str(v.get("status", "")).strip().lower()
        if v.get("cancelada") or raw_st in ("cancelada", "cancelado") or is_orcamento_record(v):
            continue
        val_total = round(max(0.0, float(v.get("valor") or 0.0)), 2)
        v_prazo = min(val_total, _is_venda_a_prazo(v)) if val_total > 0 else 0.0
        pago_avista = max(0.0, round(val_total - v_prazo, 2))
        if pago_avista <= 0.005:
            continue

        parts: list[tuple[str, float]] = []
        rem = pago_avista
        for pg in v.get("pagamentos") or []:
            fl = str(pg.get("forma") or "").strip().lower()
            if "prazo" in fl or "fiado" in fl or "credi" in fl:
                continue
            try:
                pv = round(float(pg.get("valor") or 0.0), 2)
            except Exception:
                pv = 0.0
            if pv <= 0.005 or rem <= 0.005:
                continue
            ef = min(pv, rem)
            rem = round(rem - ef, 2)
            _add_part(parts, _norm_forma_display(pg.get("forma") or "Dinheiro"), ef)

        if not parts:
            _add_part(parts, _norm_forma_display(v.get("forma_pagamento") or "Dinheiro"), pago_avista)
        elif rem > 0.005:
            parts[-1] = (parts[-1][0], round(parts[-1][1] + rem, 2))

        dt = _parse_dt(v.get("data_hora", ""))
        cid = v.get("cliente_id")
        cnome = str(v.get("cliente") or (cli_by_id.get(cid, {}) or {}).get("nome") or "Consumidor Final - Padrão").strip()
        cod = str(v.get("codigo") or "")
        num = v.get("numero")
        raw_rows.append({
            "_dt": dt or datetime.datetime.min,
            "_seq_key": (1, int(cod) if cod.isdigit() else 0),
            "data_hora": dt.strftime("%d/%m/%Y %H:%M") if dt else str(v.get("data_hora") or "—"),
            "cliente_nome": cnome,
            "referencia": _format_ref_num(num, cod),
            "parts": parts,
            "tipo": "Entrada (À Vista)" if v_prazo > 0.005 else "Pagamento à Vista",
        })

    # 2. Recebimentos registrados em clientes_credito.json (agrupando lançamentos combinados/misto)
    comb_groups: dict[tuple, dict] = {}
    for it in lancs:
        if it.get("tipo", "pagamento") != "pagamento":
            continue
        val = round(float(it.get("valor") or 0.0), 2)
        if val <= 0.005:
            continue
        it_id = it.get("id")
        ep_info = fifo_info_by_lanc_id.get(it_id, {})
        cid = it.get("cliente_id")
        cnome = str(it.get("cliente_nome") or (cli_by_id.get(cid, {}) or {}).get("nome") or "Cliente").strip()
        dt_str = str(it.get("data_hora") or "")
        dt = _parse_dt(dt_str)
        obs = str(it.get("obs") or "Recebimento registrado").strip()
        p_num = it.get("pedido_numero")
        ref_txt = ep_info.get("pedido_fmt") or (_format_ref_num(p_num) if p_num not in (None, "") else "Recebimento Avulso")
        tipo_txt = ep_info.get("tipo_baixa") or "Pagamento A Prazo"
        if tipo_txt == "Recebimento":
            tipo_txt = "Pagamento A Prazo"
        f_disp = _norm_forma_display(it.get("forma") or "Dinheiro")

        is_comb_obs = obs.lower().startswith("recebimento combinado")
        if is_comb_obs:
            gk = (cid, _norm_cli_name(cnome), dt_str, p_num, obs)
            if gk not in comb_groups:
                comb_groups[gk] = {
                    "_dt": dt or datetime.datetime.min,
                    "_seq_key": (2, int(it_id or 0)),
                    "data_hora": dt.strftime("%d/%m/%Y %H:%M") if dt else (dt_str or "—"),
                    "cliente_nome": cnome,
                    "referencia": ref_txt,
                    "parts": [],
                    "tipo": tipo_txt,
                }
            _add_part(comb_groups[gk]["parts"], f_disp, val)
            if tipo_txt == "Quitação":
                comb_groups[gk]["tipo"] = "Quitação"
        else:
            raw_rows.append({
                "_dt": dt or datetime.datetime.min,
                "_seq_key": (2, int(it_id or 0)),
                "data_hora": dt.strftime("%d/%m/%Y %H:%M") if dt else (dt_str or "—"),
                "cliente_nome": cnome,
                "referencia": ref_txt,
                "parts": [(f_disp, val)],
                "tipo": tipo_txt,
            })

    raw_rows.extend(comb_groups.values())

    # Ordena do mais antigo ao mais novo para atribuir códigos PG-1001..N consistentes, depois inverte
    raw_rows.sort(key=lambda r: (r["_dt"], r["_seq_key"]))
    rows = []
    tot_geral = 0.0
    tot_pix = 0.0
    tot_din = 0.0
    tot_car = 0.0

    for idx_pg, r in enumerate(raw_rows, start=1):
        parts = r["parts"]
        val_total = round(sum(pv for _, pv in parts), 2)
        is_comb = len(parts) > 1
        forma_lbl = " + ".join(fn for fn, _ in parts)
        det_txt = " • ".join(f"{fn}: {_fmt_brl_local(fv)}" for fn, fv in parts) if is_comb else ""

        vp = sum(fv for fn, fv in parts if _forma_bucket(fn) == "pix")
        vd = sum(fv for fn, fv in parts if _forma_bucket(fn) == "dinheiro")
        vc = sum(fv for fn, fv in parts if _forma_bucket(fn) == "cartao")
        buckets = {_forma_bucket(fn) for fn, _ in parts}

        tot_geral = round(tot_geral + val_total, 2)
        tot_pix = round(tot_pix + vp, 2)
        tot_din = round(tot_din + vd, 2)
        tot_car = round(tot_car + vc, 2)

        rows.append({
            "id_codigo": f"PG-{1000 + idx_pg}",
            "_dt": r["_dt"],
            "data_hora": r["data_hora"],
            "cliente_nome": r["cliente_nome"],
            "referencia": r["referencia"],
            "forma_label": forma_lbl,
            "partes": parts,
            "detalhes_txt": det_txt,
            "is_combinado": is_comb,
            "buckets": buckets,
            "tipo": r["tipo"],
            "valor": val_total,
            "valor_pix": round(vp, 2),
            "valor_dinheiro": round(vd, 2),
            "valor_cartao": round(vc, 2),
        })

    rows.reverse()
    kpis = {
        "total_geral": tot_geral,
        "total_pix": tot_pix,
        "total_dinheiro": tot_din,
        "total_cartao": tot_car,
        "count": len(rows),
    }
    return rows, kpis


def get_clientes_em_atraso_keys() -> tuple[set[str], set[str]]:
    """Retorna (ids_str_set, nomes_norm_set) dos clientes que possuem pelo menos uma nota em atraso."""
    ids_set: set[str] = set()
    names_set: set[str] = set()
    try:
        rows, _ = get_resumo_clientes()
        for r in rows:
            if r.get("status") == "Em Atraso":
                cid = r.get("id")
                nm = _norm_cli_name(r.get("nome") or "")
                if cid is not None and str(cid).strip() != "":
                    ids_set.add(str(cid).strip())
                if nm:
                    names_set.add(nm)
    except Exception:
        pass
    return ids_set, names_set


def get_clientes_frequencia_map(ref_date: datetime.date | None = None) -> tuple[dict[str, int], dict[str, int], dict]:
    """
    Calcula quantos dias úteis distintos cada cliente comprou na semana atual e nos últimos 7 dias.
    Retorna (dias_por_id, dias_por_nome_norm, cfg_complemento).
    """
    cfg = get_complemento_config()
    valid_weekdays = set(int(x) for x in (cfg.get("dias_uteis_semana") or [0, 1, 2, 3, 4, 5]))
    today = ref_date or datetime.date.today()
    week_start = today - datetime.timedelta(days=today.weekday())
    win7_start = today - datetime.timedelta(days=6)

    week_days_id: dict[str, set[datetime.date]] = {}
    win7_days_id: dict[str, set[datetime.date]] = {}
    week_days_nm: dict[str, set[datetime.date]] = {}
    win7_days_nm: dict[str, set[datetime.date]] = {}

    for v in (load_vendas() or []):
        if not isinstance(v, dict) or is_orcamento_record(v):
            continue
        raw_st = str(v.get("status", "")).strip().lower()
        if v.get("cancelada") or raw_st in ("cancelada", "cancelado"):
            continue
        dt = _parse_dt(str(v.get("data_hora") or ""))
        if dt is None:
            continue
        d = dt.date()
        if d > today or d < min(week_start, win7_start):
            continue
        if d.weekday() not in valid_weekdays:
            continue
        cid = v.get("cliente_id")
        cid_s = str(cid).strip() if cid is not None and str(cid).strip() != "" else ""
        nm_k = _norm_cli_name(v.get("cliente") or "")
        if d >= week_start:
            if cid_s:
                week_days_id.setdefault(cid_s, set()).add(d)
            if nm_k:
                week_days_nm.setdefault(nm_k, set()).add(d)
        if d >= win7_start:
            if cid_s:
                win7_days_id.setdefault(cid_s, set()).add(d)
            if nm_k:
                win7_days_nm.setdefault(nm_k, set()).add(d)

    cnt_id: dict[str, int] = {}
    for k in (set(week_days_id) | set(win7_days_id)):
        cnt_id[k] = max(len(week_days_id.get(k, ())), len(win7_days_id.get(k, ())))

    cnt_nm: dict[str, int] = {}
    for k in (set(week_days_nm) | set(win7_days_nm)):
        cnt_nm[k] = max(len(week_days_nm.get(k, ())), len(win7_days_nm.get(k, ())))

    return cnt_id, cnt_nm, cfg
