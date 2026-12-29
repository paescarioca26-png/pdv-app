"""
PDV - Ponto de Venda
Módulo de Agregação para Gestão (Relatórios e Finanças)
Consolida vendas, orçamentos, produtos/custos, compras de insumos,
movimentações da gaveta (sangria/reforço) e recebimentos de fiado.
"""

import datetime
import re
from data.vendas_db import is_orcamento_record, load_orcamentos, load_vendas
from data.produtos_db import get_all_insumos, get_all_produtos
from data.compras_db import get_all_compras
from data.gaveta_db import get_movimentacoes
from data.financas_db import (
    get_fatura_em_aberto,
    get_financas_lancamentos,
    get_financas_lancamentos_for_view,
    get_resumo_a_pagar,
)
from data.clientes_credito_db import get_resumo_clientes, load_lancamentos
from data.clientes_db import get_all_clientes


def parse_any_dt(raw: str | None) -> datetime.datetime | None:
    """Converte strings de data/hora do PDV em datetime."""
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


def _in_range(dt: datetime.datetime | None, dt_ini: datetime.date | None, dt_fim: datetime.date | None) -> bool:
    if dt_ini is None and dt_fim is None:
        return True
    if dt is None:
        return False
    d = dt.date()
    if dt_ini is not None and d < dt_ini:
        return False
    if dt_fim is not None and d > dt_fim:
        return False
    return True


def _is_cancelada(rec: dict) -> bool:
    st = str(rec.get("status") or "").strip().lower()
    return "cancelad" in st


def _norm_forma(forma: str) -> str:
    f = str(forma or "").strip()
    fl = f.lower()
    if "pix" in fl:
        return "PIX"
    if "dinheiro" in fl:
        return "Dinheiro"
    if "déb" in fl or "deb" in fl:
        return "Cartão de Débito"
    if "créd" in fl or "cred" in fl or "cart" in fl:
        return "Cartão de Crédito"
    if "prazo" in fl or "fiado" in fl or "cred" in fl:
        return "Venda a Prazo"
    if "voucher" in fl or "vale" in fl:
        return "Voucher"
    return f or "Outros"


def _is_venda_a_prazo_forma(forma: str) -> bool:
    fl = str(forma or "").strip().lower()
    return "prazo" in fl or "fiado" in fl


def _norm_expense_cat(raw: str | None) -> str:
    s = str(raw or "").strip().lower()
    if "limp" in s:
        return "Limpeza"
    if "outro" in s or "embal" in s or "desp" in s:
        return "Outros"
    return "Insumo"


def _map_financas_expense_cat(raw: str | None, hint: str = "") -> str:
    """Classifica saídas financeiras nas categorias Investimento, Obras, Capital de giro ou Custo operacional."""
    txt = f"{raw or ''} {hint or ''}".strip().lower()
    if ("capital" in txt and "giro" in txt) or "capital de giro" in txt:
        return "Capital de giro"
    if any(k in txt for k in ("obra", "reforma", "constru", "manuten", "pintura", "pedreir", "instalac")):
        return "Obras"
    if any(k in txt for k in ("invest", "equip", "maquin", "forno", "batedeira", "freezer", "geladeira", "balcao", "mobili")):
        return "Investimento"
    return "Custo operacional"


def _map_financas_tipo_lancamento(raw_tipo: str | None, hint: str = "") -> str:
    """Classifica saídas em Despesas fixas, Despesas temporárias ou Despesas operacionais."""
    txt = f"{raw_tipo or ''} {hint or ''}".strip().lower()
    if any(k in txt for k in ("fix", "mensal", "aluguel", "energia", "agua", "internet", "telefone", "contador")):
        return "Despesas fixas"
    if any(k in txt for k in ("tempor", "obra", "reforma", "equip", "invest", "batedeira", "maquin", "freezer")):
        return "Despesas temporárias"
    return "Despesas operacionais"


def _parse_pack_size(emb_ref: str | None) -> float | None:
    s = str(emb_ref or "").strip().replace(",", ".")
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)", s)
    if not m:
        return None
    try:
        val = float(m.group(1))
        return val if val > 0 else None
    except Exception:
        return None


def get_relatorios_data(
    dt_ini: datetime.date | None = None,
    dt_fim: datetime.date | None = None,
) -> dict:
    """Retorna métricas consolidadas de vendas, produtos, categorias e vendedores."""
    prods = get_all_produtos(force_reload=True) or []
    prod_by_id = {}
    prod_by_name = {}
    for p in prods:
        if not isinstance(p, dict):
            continue
        pid = str(p.get("id") or p.get("codigo") or "").strip()
        if pid:
            prod_by_id[pid] = p
        for nm_k in (p.get("nome_curto"), p.get("nome")):
            ns = str(nm_k or "").strip().lower()
            if ns:
                prod_by_name[ns] = p

    vendas_all = load_vendas() or []
    orcs_all = load_orcamentos() or []

    qtd_canceladas = 0
    qtd_orcamentos = 0
    for oc in orcs_all:
        if not isinstance(oc, dict):
            continue
        if _in_range(parse_any_dt(oc.get("data_hora")), dt_ini, dt_fim) and not _is_cancelada(oc):
            qtd_orcamentos += 1

    vendas_ok = []
    fat_liq = 0.0
    fat_bruto = 0.0
    desc_tot = 0.0
    custo_tot = 0.0
    qtd_itens = 0.0
    notas_emitidas = 0

    cat_map: dict[str, dict] = {}
    forma_map: dict[str, dict] = {}
    prod_map: dict[str, dict] = {}
    vend_map: dict[str, dict] = {}
    daily_map: dict[datetime.date, dict] = {}

    for v in vendas_all:
        if not isinstance(v, dict):
            continue
        dt = parse_any_dt(v.get("data_hora"))
        if not _in_range(dt, dt_ini, dt_fim):
            continue
        if _is_cancelada(v):
            qtd_canceladas += 1
            continue
        if is_orcamento_record(v):
            qtd_orcamentos += 1
            continue

        val_liq = float(v.get("valor") or 0.0)
        desc_v = float(v.get("desconto_total") or v.get("desconto") or 0.0)
        itens = v.get("itens") or []
        if desc_v <= 0.0:
            desc_v = sum(float(it.get("desconto") or 0.0) for it in itens if isinstance(it, dict))
        val_bruto = float(v.get("valor_bruto") or (val_liq + desc_v))

        fat_liq += val_liq
        fat_bruto += max(val_liq, val_bruto)
        desc_tot += max(0.0, desc_v)

        nf = str(v.get("nota_fiscal") or "").strip().lower()
        if nf in ("emitida", "autorizada", "gerada", "sim"):
            notas_emitidas += 1

        # Vendedor
        vend_name = str(v.get("vendedor") or "Admin").strip() or "Admin"
        v_rec = vend_map.setdefault(vend_name, {"vendedor": vend_name, "qtd_vendas": 0, "faturamento": 0.0})
        v_rec["qtd_vendas"] += 1
        v_rec["faturamento"] += val_liq

        # Pagamentos
        pags = v.get("pagamentos") or []
        if not pags:
            pags = [{"forma": "Dinheiro", "valor": val_liq}]
        sum_pags = sum(float(pg.get("valor") or 0.0) for pg in pags if isinstance(pg, dict))
        scale = (val_liq / sum_pags) if sum_pags > val_liq + 0.01 and sum_pags > 0 else 1.0
        formas_txt_list = []
        for pg in pags:
            if not isinstance(pg, dict):
                continue
            fn = _norm_forma(pg.get("forma"))
            fv = float(pg.get("valor") or 0.0) * scale
            if fn not in formas_txt_list:
                formas_txt_list.append(fn)
            f_rec = forma_map.setdefault(fn, {"forma": fn, "valor": 0.0, "qtd": 0})
            f_rec["valor"] += fv
            f_rec["qtd"] += 1

        # Itens / Produtos / Categorias
        sale_qty = 0.0
        sum_item_desc = sum(float(it.get("desconto") or 0.0) for it in itens if isinstance(it, dict))
        sum_item_tot = sum(
            float(it.get("total") if it.get("total") is not None else float(it.get("preco") or 0.0) * float(it.get("quantidade") or 1.0))
            for it in itens if isinstance(it, dict)
        )
        extra_order_desc = max(0.0, desc_v - sum_item_desc)
        for it in itens:
            if not isinstance(it, dict):
                continue
            q = float(it.get("quantidade") or 1.0)
            sale_qty += q
            tot_i = float(it.get("total") if it.get("total") is not None else float(it.get("preco") or 0.0) * q)
            desc_i = max(0.0, float(it.get("desconto") or 0.0))
            if extra_order_desc > 0.0 and sum_item_tot > 0.0:
                desc_i += extra_order_desc * (tot_i / sum_item_tot)
            qtd_itens += q

            pid_k = str(it.get("id") or it.get("codigo") or "").strip()
            raw_nm = str(it.get("nome_curto") or it.get("nome") or "Produto").strip()
            p_ref = prod_by_id.get(pid_k) or prod_by_name.get(raw_nm.lower())
            if p_ref is None and " - " in raw_nm:
                p_ref = prod_by_name.get(raw_nm.split(" - ", 1)[1].strip().lower())

            nome_clean = (p_ref.get("nome_curto") if p_ref else None) or (
                raw_nm.split(" - ", 1)[1].strip() if " - " in raw_nm else raw_nm
            )
            cat_name = str((p_ref.get("categoria") if p_ref else None) or it.get("categoria") or "GERAL").strip().title()
            unid = str((p_ref.get("unidade") if p_ref else None) or it.get("unidade") or "Un").strip()
            cu = float((p_ref.get("custo_unitario") if p_ref else 0.0) or 0.0)
            custo_i = cu * q
            custo_tot += custo_i

            c_rec = cat_map.setdefault(cat_name, {"categoria": cat_name, "receita": 0.0, "qtd": 0.0})
            c_rec["receita"] += tot_i
            c_rec["qtd"] += q

            pkey = str(p_ref.get("id") if p_ref else nome_clean.lower())
            pr_rec = prod_map.setdefault(
                pkey,
                {
                    "nome": nome_clean,
                    "categoria": cat_name,
                    "unidade": unid,
                    "qtd": 0.0,
                    "desconto": 0.0,
                    "receita": 0.0,
                    "custo_est": 0.0,
                },
            )
            pr_rec["qtd"] += q
            pr_rec["desconto"] += desc_i
            pr_rec["receita"] += tot_i
            pr_rec["custo_est"] += custo_i

        if dt is not None:
            d_key = dt.date()
            d_rec = daily_map.setdefault(d_key, {"valor": 0.0, "qtd": 0.0})
            d_rec["valor"] += val_liq
            d_rec["qtd"] += sale_qty

        vendas_ok.append(
            {
                "codigo": str(v.get("codigo") or ""),
                "numero": v.get("numero") or "—",
                "data_hora": dt.strftime("%d/%m/%Y %H:%M") if dt else str(v.get("data_hora") or "—"),
                "_dt": dt or datetime.datetime.min,
                "cliente": str(v.get("cliente") or "Consumidor Final - Padrão").strip(),
                "vendedor": vend_name,
                "pagamento": ", ".join(formas_txt_list) if formas_txt_list else "Dinheiro",
                "nota_fiscal": str(v.get("nota_fiscal") or "Pendente").strip(),
                "valor": round(val_liq, 2),
                "raw": v,
            }
        )

    vendas_ok.sort(key=lambda r: (r["_dt"], int(r["numero"]) if str(r["numero"]).isdigit() else 0), reverse=True)
    qtd_vendas = len(vendas_ok)
    ticket_medio = (fat_liq / qtd_vendas) if qtd_vendas > 0 else 0.0
    lucro_bruto = fat_liq - custo_tot
    margem_pct = (lucro_bruto / fat_liq * 100.0) if fat_liq > 0 else 0.0

    cat_tot = sum(c["receita"] for c in cat_map.values()) or 1.0
    por_categoria = sorted(
        [
            {
                "categoria": c["categoria"],
                "receita": round(c["receita"], 2),
                "qtd": round(c["qtd"], 3),
                "pct": round(c["receita"] / cat_tot * 100.0, 1),
            }
            for c in cat_map.values()
        ],
        key=lambda x: x["receita"],
        reverse=True,
    )

    forma_tot = sum(f["valor"] for f in forma_map.values()) or 1.0
    por_forma = sorted(
        [
            {
                "forma": f["forma"],
                "valor": round(f["valor"], 2),
                "qtd": f["qtd"],
                "pct": round(f["valor"] / forma_tot * 100.0, 1),
            }
            for f in forma_map.values()
        ],
        key=lambda x: x["valor"],
        reverse=True,
    )

    por_produto = []
    for pr in prod_map.values():
        luc = pr["receita"] - pr["custo_est"]
        mg = (luc / pr["receita"] * 100.0) if pr["receita"] > 0 else 0.0
        preco_u = (pr["receita"] / pr["qtd"]) if pr["qtd"] > 0 else 0.0
        por_produto.append(
            {
                "nome": pr["nome"],
                "categoria": pr["categoria"],
                "unidade": pr["unidade"],
                "qtd": round(pr["qtd"], 3),
                "preco_unit": round(preco_u, 2),
                "desconto": round(pr.get("desconto", 0.0), 2),
                "receita": round(pr["receita"], 2),
                "custo_est": round(pr["custo_est"], 2),
                "lucro_est": round(luc, 2),
                "margem_pct": round(mg, 1),
            }
        )
    por_produto.sort(key=lambda x: (x["receita"], x["qtd"]), reverse=True)

    evolucao_diaria = [
        {
            "data_fmt": d.strftime("%d/%m/%Y"),
            "label": d.strftime("%d/%m"),
            "valor": round(rec["valor"], 2),
            "qtd": round(rec["qtd"], 3),
        }
        for d, rec in sorted(daily_map.items(), key=lambda kv: kv[0])
    ]
    categorias_disponiveis = sorted({p["categoria"] for p in por_produto if p.get("categoria")})

    vend_tot = fat_liq or 1.0
    por_vendedor = sorted(
        [
            {
                "vendedor": vr["vendedor"],
                "qtd_vendas": vr["qtd_vendas"],
                "faturamento": round(vr["faturamento"], 2),
                "ticket_medio": round(vr["faturamento"] / vr["qtd_vendas"], 2) if vr["qtd_vendas"] > 0 else 0.0,
                "pct": round(vr["faturamento"] / vend_tot * 100.0, 1),
            }
            for vr in vend_map.values()
        ],
        key=lambda x: x["faturamento"],
        reverse=True,
    )

    return {
        "faturamento_liquido": round(fat_liq, 2),
        "faturamento_bruto": round(fat_bruto, 2),
        "descontos_totais": round(desc_tot, 2),
        "qtd_vendas": qtd_vendas,
        "qtd_canceladas": qtd_canceladas,
        "qtd_orcamentos": qtd_orcamentos,
        "notas_emitidas": notas_emitidas,
        "ticket_medio": round(ticket_medio, 2),
        "qtd_itens": round(qtd_itens, 3),
        "custo_total_est": round(custo_tot, 2),
        "lucro_bruto_est": round(lucro_bruto, 2),
        "margem_media_pct": round(margem_pct, 1),
        "por_categoria": por_categoria,
        "por_forma": por_forma,
        "por_produto": por_produto,
        "por_vendedor": por_vendedor,
        "vendas_lista": vendas_ok,
        "evolucao_diaria": evolucao_diaria,
        "categorias_disponiveis": categorias_disponiveis,
        **_compute_compras_relatorio(dt_ini, dt_fim),
        **_compute_clientes_relatorio(vendas_all, vendas_ok),
    }


def _compute_clientes_relatorio(vendas_all: list[dict], vendas_ok: list[dict]) -> dict:
    """Agrega clientes do período entre Recorrentes, Novos e Avulsos."""
    cls = get_all_clientes(force_reload=True) if "force_reload" in get_all_clientes.__code__.co_varnames else get_all_clientes()
    cli_by_id: dict[str, dict] = {}
    cli_by_name: dict[str, dict] = {}
    for c in (cls or []):
        if not isinstance(c, dict):
            continue
        cid = str(c.get("id") or "").strip()
        nm = str(c.get("nome") or "").strip()
        if cid:
            cli_by_id[cid] = c
        if nm:
            cli_by_name[nm.lower()] = c

    def _is_avulso(cid_s: str, name_s: str) -> bool:
        nl = name_s.strip().lower()
        if not nl or "consumidor final" in nl or "avulso" in nl:
            return True
        return False

    hist_counts: dict[str, int] = {}
    for v in (vendas_all or []):
        if not isinstance(v, dict) or _is_cancelada(v) or is_orcamento_record(v):
            continue
        cid_s = str(v.get("cliente_id") or "").strip()
        nm_s = str(v.get("cliente") or "").strip()
        if _is_avulso(cid_s, nm_s):
            continue
        key = f"id:{cid_s}" if cid_s else f"nm:{nm_s.lower()}"
        hist_counts[key] = hist_counts.get(key, 0) + 1

    per_cli: dict[str, dict] = {}
    total_all = 0.0

    for v in (vendas_ok or []):
        raw = v.get("raw") or {}
        cid_s = str(raw.get("cliente_id") or "").strip()
        nm_s = str(v.get("cliente") or raw.get("cliente") or "Consumidor Final - Padrão").strip() or "Consumidor Final - Padrão"
        val = float(v.get("valor") or 0.0)
        total_all += val

        if _is_avulso(cid_s, nm_s):
            ckey = f"av:{nm_s.lower()}"
            cat = "Avulsos"
            disp_name = nm_s.title() if nm_s.isupper() else nm_s
        else:
            meta = cli_by_id.get(cid_s) or cli_by_name.get(nm_s.lower())
            ckey = f"id:{cid_s}" if cid_s else f"nm:{nm_s.lower()}"
            raw_cat = str((meta.get("categoria") if meta else "") or "").strip().lower()
            if any(k in raw_cat for k in ("recorr", "frequen", "vip")):
                cat = "Recorrentes"
            elif "novo" in raw_cat:
                cat = "Novos"
            elif hist_counts.get(ckey, 0) >= 2:
                cat = "Recorrentes"
            else:
                cat = "Novos"
            disp_name = str((meta.get("nome") if meta else None) or nm_s).strip()
            if disp_name.isupper():
                disp_name = disp_name.title()

        rec = per_cli.setdefault(
            ckey,
            {
                "nome": disp_name,
                "categoria": cat,
                "compras": 0,
                "total": 0.0,
            },
        )
        rec["compras"] += 1
        rec["total"] += val

    cat_summary_map: dict[str, dict] = {
        "Recorrentes": {"compras": 0, "perfis": 0, "total": 0.0},
        "Novos": {"compras": 0, "perfis": 0, "total": 0.0},
        "Avulsos": {"compras": 0, "perfis": 0, "total": 0.0},
    }
    clientes_lista: list[dict] = []
    tot_compras_all = 0
    for rec in per_cli.values():
        cmp_n = rec["compras"]
        tot_c = rec["total"]
        cat = rec["categoria"]
        tot_compras_all += cmp_n

        cs = cat_summary_map[cat]
        cs["compras"] += cmp_n
        cs["perfis"] += 1
        cs["total"] += tot_c

        clientes_lista.append(
            {
                "nome": rec["nome"],
                "categoria": cat,
                "compras": cmp_n,
                "ticket": round(tot_c / cmp_n, 2) if cmp_n > 0 else 0.0,
                "pct": round((tot_c / total_all * 100.0) if total_all > 0 else 0.0, 1),
                "total": round(tot_c, 2),
            }
        )

    clientes_lista.sort(key=lambda x: (x["total"], x["compras"]), reverse=True)

    resumo_cats = []
    for cat_k in ("Recorrentes", "Novos", "Avulsos"):
        cs = cat_summary_map[cat_k]
        pct_c = int(round((cs["compras"] / tot_compras_all * 100.0))) if tot_compras_all > 0 else 0
        resumo_cats.append(
            {
                "categoria": cat_k,
                "compras": cs["compras"],
                "pct": pct_c,
                "perfis": cs["perfis"],
                "total": round(cs["total"], 2),
            }
        )

    return {
        "clientes_categorias_resumo": resumo_cats,
        "clientes_lista_relatorio": clientes_lista,
        "clientes_total_gasto": round(total_all, 2),
    }


def _compute_compras_relatorio(
    dt_ini: datetime.date | None = None,
    dt_fim: datetime.date | None = None,
) -> dict:
    """Agrega despesas por categoria (Insumo/Limpeza/Outros) e produtos comprados no período."""
    insumos_all = get_all_insumos(force_reload=True) or []
    ins_by_id: dict[str, dict] = {}
    ins_by_name: dict[str, dict] = {}
    for ins in insumos_all:
        if not isinstance(ins, dict):
            continue
        iid = str(ins.get("id") or "").strip()
        nm = str(ins.get("nome") or "").strip().lower()
        if iid:
            ins_by_id[iid] = ins
        if nm:
            ins_by_name[nm] = ins

    desp_cat_map: dict[str, float] = {"Insumo": 0.0, "Limpeza": 0.0, "Outros": 0.0}
    comp_prod_map: dict[str, dict] = {}
    total_gasto = 0.0

    for cp in (get_all_compras(force_reload=True) or []):
        if not isinstance(cp, dict):
            continue
        dt = parse_any_dt(cp.get("data"))
        if not _in_range(dt, dt_ini, dt_fim):
            continue
        itens = cp.get("itens") or []
        if not itens:
            tot_cp = float(cp.get("total") or 0.0)
            if tot_cp > 0:
                cat_cp = _norm_expense_cat(cp.get("categoria"))
                desp_cat_map[cat_cp] = desp_cat_map.get(cat_cp, 0.0) + tot_cp
                total_gasto += tot_cp
            continue

        for it in itens:
            if not isinstance(it, dict):
                continue
            iid = str(it.get("insumo_id") or "").strip()
            raw_nm = str(it.get("nome") or "Item").strip() or "Item"
            meta = ins_by_id.get(iid) or ins_by_name.get(raw_nm.lower())
            cat = _norm_expense_cat(it.get("categoria") or (meta.get("categoria") if meta else None))

            sub = float(it.get("subtotal") or 0.0)
            q_raw = float(it.get("quantidade") or 0.0)
            cu = float(it.get("custo_unitario") or 0.0)
            if sub <= 0.0 and q_raw > 0.0 and cu > 0.0:
                sub = q_raw * cu
            if sub <= 0.0 and q_raw <= 0.0:
                continue

            un_raw = str(it.get("unidade") or (meta.get("unidade") if meta else "un") or "un").strip().lower()
            emb_ref = str((meta.get("embalagem_referencia") if meta else "") or "").strip()
            pack_sz = _parse_pack_size(emb_ref)
            if un_raw in ("g", "ml", "cm") and pack_sz is not None and pack_sz > 1.0 and q_raw >= pack_sz * 0.1:
                qty_disp = q_raw / pack_sz
                unit_lbl = "un."
                nome_disp = f"{raw_nm} ({emb_ref})" if emb_ref and emb_ref.lower() not in raw_nm.lower() else raw_nm
            else:
                qty_disp = q_raw if q_raw > 0 else 1.0
                unit_lbl = "un." if un_raw in ("un", "und", "unidade", "unidades", "") else un_raw
                nome_disp = raw_nm

            desp_cat_map[cat] = desp_cat_map.get(cat, 0.0) + sub
            total_gasto += sub

            pkey = iid or raw_nm.lower()
            rec = comp_prod_map.setdefault(
                pkey,
                {
                    "nome": nome_disp,
                    "categoria": cat,
                    "unidade": unit_lbl,
                    "qtd": 0.0,
                    "total": 0.0,
                },
            )
            rec["qtd"] += qty_disp
            rec["total"] += sub

    despesas_por_categoria = [
        {"categoria": cat_k, "valor": round(desp_cat_map.get(cat_k, 0.0), 2)}
        for cat_k in ("Insumo", "Limpeza", "Outros")
    ]
    compras_produtos = []
    for pr in comp_prod_map.values():
        q_tot = pr["qtd"]
        t_val = pr["total"]
        pu = (t_val / q_tot) if q_tot > 0 else 0.0
        compras_produtos.append(
            {
                "nome": pr["nome"],
                "categoria": pr["categoria"],
                "unidade": pr["unidade"],
                "qtd": round(q_tot, 3),
                "preco_unit": round(pu, 2),
                "total": round(t_val, 2),
            }
        )
    compras_produtos.sort(key=lambda x: (x["total"], x["qtd"]), reverse=True)
    compras_cats = [c for c in ("Insumo", "Limpeza", "Outros") if desp_cat_map.get(c, 0.0) > 0 or any(p["categoria"] == c for p in compras_produtos)]
    if not compras_cats:
        compras_cats = ["Insumo", "Limpeza", "Outros"]

    return {
        "despesas_por_categoria": despesas_por_categoria,
        "compras_produtos": compras_produtos,
        "compras_total_gasto": round(total_gasto, 2),
        "compras_categorias_disponiveis": compras_cats,
    }


def _is_deferred_payment(meio: str | None) -> bool:
    """Retorna True para meios a prazo (crédito, boleto, a prazo) que só saem do caixa no pagamento."""
    ml = str(meio or "").strip().lower()
    return any(k in ml for k in ("créd", "cred", "boleto", "prazo"))


def _is_capital_giro(target_key: str = "", categoria: str = "", descricao: str = "") -> bool:
    """Retorna True se o lançamento se refere a Capital de giro."""
    if str(target_key or "").strip() == "capital_giro":
        return True
    txt = f"{categoria or ''} {descricao or ''}".lower()
    return ("capital" in txt and "giro" in txt) or "capital de giro" in txt


def get_financas_data(
    dt_ini: datetime.date | None = None,
    dt_fim: datetime.date | None = None,
) -> dict:
    """Retorna entradas, despesas pagas, despesas em aberto, faturamento líquido, Caixa Geral e A Receber."""
    entradas_vista = 0.0
    vendas_prazo = 0.0
    entradas_fiado = 0.0
    entradas_reforco = 0.0
    saidas_compras_vista = 0.0
    saidas_pag_cartao = 0.0
    saidas_pag_boletos = 0.0
    saidas_sangria = 0.0
    desp_aberta_cartao = 0.0
    desp_aberta_boletos = 0.0
    total_despesas_sem_cg = 0.0
    saidas_fatura = 0.0
    descontos_concedidos = 0.0
    faturamento_bruto = 0.0

    # Totais acumulados de todo o histórico para o Caixa / Saldo Geral real (+ saldo anterior a dt_ini)
    hist_entradas = 0.0
    hist_saidas_efetivas = 0.0
    caixa_ant_ent = 0.0
    caixa_ant_sai = 0.0

    def _is_before_ini(d_dt: datetime.datetime | None) -> bool:
        if dt_ini is None:
            return False
        if d_dt is None:
            return True
        return d_dt.date() < dt_ini

    # Mapa global de valores já abatidos por target_key + origem (Cartão vs Boleto)
    paid_by_target_all: dict[str, float] = {}
    origin_meio_by_key: dict[str, str] = {}
    for cp_ref in (get_all_compras(force_reload=True) or []):
        if isinstance(cp_ref, dict) and cp_ref.get("id") is not None:
            origin_meio_by_key[f"compra:{cp_ref.get('id')}"] = str(cp_ref.get("pagamento") or "")
    fin_lancs_view = get_financas_lancamentos_for_view(dt_ini=dt_ini, dt_fim=dt_fim, force_reload=True) or []
    for fn_ref in fin_lancs_view:
        if not isinstance(fn_ref, dict):
            continue
        treg_ref = str(fn_ref.get("tipo_reg") or "despesa").strip().lower()
        if treg_ref == "despesa_recorrente":
            continue
        val_ref = float(fn_ref.get("valor") or 0.0)
        if treg_ref in ("pagamento_fatura", "pagamento_despesa"):
            if val_ref > 0:
                tk_ref = str(fn_ref.get("target_key") or "fatura_geral").strip()
                paid_by_target_all[tk_ref] = paid_by_target_all.get(tk_ref, 0.0) + val_ref
        elif fn_ref.get("id") is not None or fn_ref.get("record_key"):
            rk_ref = str(fn_ref.get("record_key") or f"fin:{fn_ref.get('id')}")
            origin_meio_by_key[rk_ref] = str(fn_ref.get("meio") or "")

    meios_entrada: dict[str, float] = {
        "Dinheiro": 0.0,
        "PIX": 0.0,
        "Cartão": 0.0,
        "Outros / Reforço": 0.0,
    }
    daily_map: dict[datetime.date, dict] = {}
    movs: list[dict] = []
    today_date = datetime.date.today()

    def _split_dt_parts(dt_obj: datetime.datetime | None, raw_str: str | None = None) -> tuple[str, str]:
        if dt_obj is not None:
            raw_s = str(raw_str or "")
            has_time = (":" in raw_s) or (dt_obj.hour != 0 or dt_obj.minute != 0 or dt_obj.second != 0)
            return dt_obj.strftime("%d/%m/%y"), (dt_obj.strftime("%H:%M") if has_time else "")
        return "—", ""

    def _add_daily(d_date: datetime.date | None, ent: float = 0.0, sai: float = 0.0):
        if d_date is None:
            return
        row = daily_map.setdefault(d_date, {"data": d_date, "entradas": 0.0, "saidas": 0.0})
        row["entradas"] += ent
        row["saidas"] += sai

    def _bucket_meio(forma: str) -> str:
        fl = str(forma or "").lower()
        if "pix" in fl:
            return "PIX"
        if "dinheiro" in fl:
            return "Dinheiro"
        if "cart" in fl or "créd" in fl or "cred" in fl or "déb" in fl or "deb" in fl:
            return "Cartão"
        return "Outros / Reforço"

    # Coleta prévia de vendas a prazo e recebimentos de fiado para alocação FIFO (direto + antigo -> novo),
    # evitando dupla contagem quando venda a prazo e pagamento ocorrem no mesmo período e permitindo
    # reconhecer recebimentos de clientes atrasados de períodos anteriores em Entradas Recebidas.
    prazo_orders_by_cli: dict[str, list[dict]] = {}
    fiado_pags_by_cli: dict[str, list[dict]] = {}

    cid_to_canonical: dict[str, str] = {}
    name_to_canonical: dict[str, str] = {}
    for c_ref in (get_all_clientes() or []):
        if not isinstance(c_ref, dict):
            continue
        cid_s = str(c_ref.get("id")).strip() if c_ref.get("id") is not None else ""
        nm_s = " ".join(str(c_ref.get("nome") or "").strip().lower().split())
        canon = f"id:{cid_s}" if cid_s else (f"nm:{nm_s}" if nm_s else "")
        if not canon:
            continue
        if cid_s:
            cid_to_canonical[cid_s] = canon
        if nm_s:
            name_to_canonical[nm_s] = canon

    def _cli_fifo_key(cid, nome: str) -> str:
        cid_s = str(cid).strip() if cid is not None and str(cid).strip() != "" else ""
        if cid_s and cid_s in cid_to_canonical:
            return cid_to_canonical[cid_s]
        nm_k = " ".join(str(nome or "").strip().lower().split())
        if nm_k and nm_k in name_to_canonical:
            return name_to_canonical[nm_k]
        if cid_s:
            return f"id:{cid_s}"
        return f"nm:{nm_k}" if nm_k else "_anon_"

    for v_fifo in (load_vendas() or []):
        if not isinstance(v_fifo, dict) or _is_cancelada(v_fifo) or is_orcamento_record(v_fifo):
            continue
        dt_vf = parse_any_dt(v_fifo.get("data_hora"))
        val_liq_f = float(v_fifo.get("valor") or 0.0)
        pags_f = v_fifo.get("pagamentos") or [{"forma": "Dinheiro", "valor": val_liq_f}]
        sum_pf = sum(float(pg.get("valor") or 0.0) for pg in pags_f if isinstance(pg, dict))
        sc_f = (val_liq_f / sum_pf) if sum_pf > val_liq_f + 0.01 and sum_pf > 0 else 1.0
        prz_v = 0.0
        for pg in pags_f:
            if isinstance(pg, dict) and _is_venda_a_prazo_forma(str(pg.get("forma") or "")):
                prz_v += max(0.0, float(pg.get("valor") or 0.0)) * sc_f
        if prz_v <= 0.005:
            continue
        ck = _cli_fifo_key(v_fifo.get("cliente_id"), str(v_fifo.get("cliente") or ""))
        prazo_orders_by_cli.setdefault(ck, []).append(
            {
                "numero": v_fifo.get("numero"),
                "_dt": dt_vf or datetime.datetime.min,
                "in_period": _in_range(dt_vf, dt_ini, dt_fim),
                "prazo_inicial": round(prz_v, 2),
                "abatido": 0.0,
            }
        )

    for lc_f in (load_lancamentos() or []):
        if not isinstance(lc_f, dict):
            continue
        if str(lc_f.get("tipo") or "pagamento").strip().lower() != "pagamento":
            continue
        val_pf = float(lc_f.get("valor") or 0.0)
        if val_pf <= 0.005:
            continue
        dt_pf = parse_any_dt(lc_f.get("data_hora"))
        ck = _cli_fifo_key(lc_f.get("cliente_id"), str(lc_f.get("cliente_nome") or ""))
        fiado_pags_by_cli.setdefault(ck, []).append(
            {
                "id": lc_f.get("id") or 0,
                "_dt": dt_pf or datetime.datetime.min,
                "in_period": _in_range(dt_pf, dt_ini, dt_fim),
                "valor": round(val_pf, 2),
                "pedido_numero": lc_f.get("pedido_numero"),
            }
        )

    vendas_prazo_abertas = 0.0
    entradas_fiado_atual = 0.0
    entradas_fiado_anterior = 0.0
    for ck, orders in prazo_orders_by_cli.items():
        orders.sort(key=lambda o: (o["_dt"], int(o["numero"] or 0) if str(o["numero"] or "").isdigit() else 0))
        pags_c = sorted(fiado_pags_by_cli.get(ck, []), key=lambda p: (p["_dt"], int(p["id"] or 0) if str(p["id"] or "").isdigit() else 0))
        for pg in pags_c:
            rem = pg["valor"]
            pg_in = pg["in_period"]
            pnum = pg.get("pedido_numero")
            if pnum not in (None, ""):
                for ord_i in orders:
                    if str(ord_i.get("numero")) == str(pnum):
                        falta = max(0.0, round(ord_i["prazo_inicial"] - ord_i["abatido"], 2))
                        usado = min(rem, falta)
                        if usado > 0:
                            ord_i["abatido"] = round(ord_i["abatido"] + usado, 2)
                            rem = round(rem - usado, 2)
                            if pg_in:
                                if ord_i["in_period"] or dt_ini is None:
                                    entradas_fiado_atual += usado
                                else:
                                    entradas_fiado_anterior += usado
                        break
            if rem > 0.005:
                for ord_i in orders:
                    if rem <= 0.005:
                        break
                    falta = max(0.0, round(ord_i["prazo_inicial"] - ord_i["abatido"], 2))
                    if falta > 0:
                        usado = min(rem, falta)
                        ord_i["abatido"] = round(ord_i["abatido"] + usado, 2)
                        rem = round(rem - usado, 2)
                        if pg_in:
                            if ord_i["in_period"] or dt_ini is None:
                                entradas_fiado_atual += usado
                            else:
                                entradas_fiado_anterior += usado
            if rem > 0.005 and pg_in:
                if dt_ini is None:
                    entradas_fiado_atual += rem
                else:
                    entradas_fiado_anterior += rem
        for ord_i in orders:
            if ord_i["in_period"]:
                vendas_prazo_abertas += max(0.0, round(ord_i["prazo_inicial"] - ord_i["abatido"], 2))
    vendas_prazo_abertas = round(vendas_prazo_abertas, 2)
    entradas_fiado_atual = round(entradas_fiado_atual, 2)
    entradas_fiado_anterior = round(entradas_fiado_anterior, 2)

    # Pagamentos de clientes sem venda a prazo correspondente (ex.: débito extra antigo)
    for ck, pags_c in fiado_pags_by_cli.items():
        if ck in prazo_orders_by_cli:
            continue
        for pg in pags_c:
            if pg["in_period"]:
                if dt_ini is None:
                    entradas_fiado_atual = round(entradas_fiado_atual + pg["valor"], 2)
                else:
                    entradas_fiado_anterior = round(entradas_fiado_anterior + pg["valor"], 2)

    # 1. Vendas do período (à vista + a prazo) e entradas reais de caixa
    for v in (load_vendas() or []):
        if not isinstance(v, dict) or _is_cancelada(v) or is_orcamento_record(v):
            continue
        dt = parse_any_dt(v.get("data_hora"))
        val_liq = float(v.get("valor") or 0.0)
        pags = v.get("pagamentos") or [{"forma": "Dinheiro", "valor": val_liq}]
        sum_pags = sum(float(pg.get("valor") or 0.0) for pg in pags if isinstance(pg, dict))
        scale = (val_liq / sum_pags) if sum_pags > val_liq + 0.01 and sum_pags > 0 else 1.0

        vista_val = 0.0
        prazo_val = 0.0
        formas_vista = []
        in_period = _in_range(dt, dt_ini, dt_fim)
        for pg in pags:
            if not isinstance(pg, dict):
                continue
            raw_f = str(pg.get("forma") or "Dinheiro")
            fv = float(pg.get("valor") or 0.0) * scale
            if fv <= 0:
                continue
            if _is_venda_a_prazo_forma(raw_f):
                prazo_val += fv
                continue
            vista_val += fv
            if in_period:
                fn = _norm_forma(raw_f)
                if fn not in formas_vista:
                    formas_vista.append(fn)
                meios_entrada[_bucket_meio(fn)] += fv

        hist_entradas += vista_val
        if vista_val > 0.0 and _is_before_ini(dt):
            caixa_ant_ent += vista_val
        if not in_period:
            continue

        desc_v = float(v.get("desconto_total") or v.get("desconto") or 0.0)
        if desc_v <= 0.0:
            desc_v = sum(float(it.get("desconto") or 0.0) for it in (v.get("itens") or []) if isinstance(it, dict))
        val_bruto = max(val_liq, float(v.get("valor_bruto") or (val_liq + desc_v)))
        faturamento_bruto += val_bruto
        descontos_concedidos += max(0.0, desc_v)
        vendas_prazo += prazo_val

        if vista_val > 0.0:
            entradas_vista += vista_val
            _add_daily(dt.date() if dt else None, ent=vista_val)
            num = v.get("numero") or "—"
            cli = str(v.get("cliente") or "Consumidor Final").strip()
            lanc_d, lanc_h = _split_dt_parts(dt, v.get("data_hora"))
            movs.append(
                {
                    "data_fmt": dt.strftime("%d/%m/%Y %H:%M") if dt else str(v.get("data_hora") or "—"),
                    "data_curta": dt.strftime("%d/%m/%y") if dt else "—",
                    "data_lancamento": lanc_d,
                    "hora_lancamento": lanc_h,
                    "data_vencimento": "—",
                    "status_pgto": "Recebido",
                    "atrasada": False,
                    "_dt": dt or datetime.datetime.min,
                    "origem": "Venda PDV",
                    "cat_filtro": "Vendas / Fiado",
                    "descricao": f"Pedido #{num} • {cli}",
                    "forma": ", ".join(formas_vista) or "Dinheiro",
                    "tipo": "Entrada",
                    "tipo_lancamento": "Entrada",
                    "categoria_fin": "Vendas",
                    "valor": round(vista_val, 2),
                }
            )

    # 2. Recebimentos de crédito/fiado de clientes (somente tipo == "pagamento")
    for lc in (load_lancamentos() or []):
        if not isinstance(lc, dict):
            continue
        if str(lc.get("tipo") or "pagamento").strip().lower() != "pagamento":
            continue
        dt = parse_any_dt(lc.get("data_hora"))
        val = float(lc.get("valor") or 0.0)
        if val <= 0:
            continue
        hist_entradas += val
        if _is_before_ini(dt):
            caixa_ant_ent += val
        if not _in_range(dt, dt_ini, dt_fim):
            continue
        forma_raw = str(lc.get("forma") or "Dinheiro")
        entradas_fiado += val
        _add_daily(dt.date() if dt else None, ent=val)
        meios_entrada[_bucket_meio(forma_raw)] += val
        cli_n = str(lc.get("cliente_nome") or "Cliente").strip()
        p_num = lc.get("pedido_numero")
        desc = f"Quitação Pedido #{p_num} • {cli_n}" if p_num else f"Recebimento Fiado • {cli_n}"
        lanc_d, lanc_h = _split_dt_parts(dt, lc.get("data_hora"))
        movs.append(
            {
                "data_fmt": dt.strftime("%d/%m/%Y %H:%M") if dt else str(lc.get("data_hora") or "—"),
                "data_curta": dt.strftime("%d/%m/%y") if dt else "—",
                "data_lancamento": lanc_d,
                "hora_lancamento": lanc_h,
                "data_vencimento": "—",
                "status_pgto": "Recebido",
                "atrasada": False,
                "_dt": dt or datetime.datetime.min,
                "origem": "Receb. Fiado",
                "cat_filtro": "Vendas / Fiado",
                "descricao": desc,
                "forma": _norm_forma(forma_raw),
                "tipo": "Entrada",
                "tipo_lancamento": "Entrada",
                "categoria_fin": "Vendas",
                "valor": round(val, 2),
            }
        )

    # 3. Compras da Produção (à vista -> Compras à Vista pagas; crédito/boleto -> Despesas em Aberto pelo saldo)
    ins_by_id: dict[str, dict] = {}
    ins_by_name: dict[str, dict] = {}
    for ins in (get_all_insumos(force_reload=True) or []):
        if not isinstance(ins, dict):
            continue
        iid = str(ins.get("id") or "").strip()
        nm = str(ins.get("nome") or "").strip().lower()
        if iid:
            ins_by_id[iid] = ins
        if nm:
            ins_by_name[nm] = ins
    fin_cat_map: dict[str, float] = {
        "Investimento": 0.0,
        "Obras": 0.0,
        "Custo operacional": 0.0,
        "Capital de giro": 0.0,
    }

    cg_credit_pool_rem = float(paid_by_target_all.get("capital_giro", 0.0))

    for cp in (get_all_compras(force_reload=True) or []):
        if not isinstance(cp, dict):
            continue
        tot = float(cp.get("total") or 0.0)
        if tot <= 0:
            continue
        pag_str = str(cp.get("pagamento") or "Dinheiro").strip()
        is_deferred_cp = _is_deferred_payment(pag_str)
        dt = parse_any_dt(cp.get("data"))
        if not is_deferred_cp:
            hist_saidas_efetivas += tot
            if _is_before_ini(dt):
                caixa_ant_sai += tot
        if not _in_range(dt, dt_ini, dt_fim):
            continue
        cp_key = f"compra:{cp.get('id')}"
        forn_cp = str(cp.get("fornecedor") or "").strip()
        obs_cp = str(cp.get("observacoes") or "").strip()
        hint_cp = f"{forn_cp} {obs_cp}".strip()
        raw_cp_cat = str(cp.get("categoria") or "").strip()
        cp_item_names = [
            str(it.get("nome") or "").strip()
            for it in (cp.get("itens") or [])
            if isinstance(it, dict) and str(it.get("nome") or "").strip()
        ]
        # Compras lançadas na página Compras de Produtos entram como Capital de giro (dinheiro ou crédito),
        # salvo quando houver categoria explícita informando Obra/Investimento/Custo operacional.
        if raw_cp_cat:
            dom_cat = _map_financas_expense_cat(raw_cp_cat, hint_cp)
        elif _is_capital_giro("", "", hint_cp):
            dom_cat = "Capital de giro"
        else:
            dom_cat = "Capital de giro"
        is_cg_cp = (dom_cat == "Capital de giro")
        cp_cat_weights: dict[str, float] = {dom_cat: tot}

        if is_cg_cp:
            fin_cat_map["Capital de giro"] = fin_cat_map.get("Capital de giro", 0.0) + tot

        saldo_cp_mov = 0.0
        if not is_deferred_cp:
            saidas_compras_vista += tot
            if not is_cg_cp:
                for ck_c, cw_c in cp_cat_weights.items():
                    fin_cat_map[ck_c] = fin_cat_map.get(ck_c, 0.0) + cw_c
                total_despesas_sem_cg += tot
            _add_daily(dt.date() if dt else None, sai=tot)
        else:
            saldo_cp = round(max(0.0, tot - paid_by_target_all.get(cp_key, 0.0)), 2)
            pag_l = pag_str.lower()
            is_card_cp = ("créd" in pag_l or "cred" in pag_l)
            if is_cg_cp and is_card_cp and saldo_cp > 0.009 and cg_credit_pool_rem > 0.009:
                ab_pool = min(saldo_cp, cg_credit_pool_rem)
                saldo_cp = round(max(0.0, saldo_cp - ab_pool), 2)
                cg_credit_pool_rem = round(max(0.0, cg_credit_pool_rem - ab_pool), 2)
            saldo_cp_mov = saldo_cp
            if saldo_cp > 0.009:
                if "boleto" in pag_l or "prazo" in pag_l:
                    desp_aberta_boletos += saldo_cp
                else:
                    desp_aberta_cartao += saldo_cp
                if not is_cg_cp:
                    ratio_cp = (saldo_cp / tot) if tot > 0 else 1.0
                    for ck_c, cw_c in cp_cat_weights.items():
                        fin_cat_map[ck_c] = fin_cat_map.get(ck_c, 0.0) + cw_c * ratio_cp
                    total_despesas_sem_cg += saldo_cp

        forn = str(cp.get("fornecedor") or "Fornecedor").strip()
        cod = str(cp.get("codigo") or f"CMP-{cp.get('id', '')}").strip()
        dom_cat = max(cp_cat_weights.items(), key=lambda kv: kv[1])[0] if cp_cat_weights else "Custo operacional"
        tipo_lanc_cp = _map_financas_tipo_lancamento(cp.get("tipo_despesa") or cp.get("tipo"), f"{hint_cp} {' '.join(cp_item_names)}")
        raw_lanc_cp = cp.get("data_lancamento") or cp.get("data_hora") or cp.get("data")
        dt_lanc_cp = parse_any_dt(raw_lanc_cp)
        lanc_d_cp, lanc_h_cp = _split_dt_parts(dt_lanc_cp, raw_lanc_cp)
        raw_venc_cp = cp.get("data_vencimento") or cp.get("data")
        dt_venc_cp = parse_any_dt(raw_venc_cp) or dt
        venc_d_cp = dt_venc_cp.strftime("%d/%m/%y") if dt_venc_cp else "—"
        if is_deferred_cp:
            if saldo_cp_mov <= 0.009:
                st_cp, atr_cp = "Paga", False
            elif dt_venc_cp is not None and dt_venc_cp.date() < today_date:
                st_cp, atr_cp = "Despesa atrasada", True
            else:
                st_cp, atr_cp = "Em aberto", False
        else:
            st_cp, atr_cp = "À vista", False
        forma_cp = _norm_forma(pag_str)
        if cp.get("cartao_nome") and is_deferred_cp and "créd" in pag_str.lower():
            forma_cp = f"Crédito · {str(cp.get('cartao_nome')).strip()}"
        movs.append(
            {
                "data_fmt": dt.strftime("%d/%m/%Y") if dt else str(cp.get("data") or "—"),
                "data_curta": dt.strftime("%d/%m/%y") if dt else "—",
                "data_lancamento": lanc_d_cp,
                "hora_lancamento": lanc_h_cp,
                "data_vencimento": venc_d_cp,
                "status_pgto": st_cp,
                "atrasada": atr_cp,
                "_dt": dt or datetime.datetime.min,
                "origem": "Compras",
                "cat_filtro": "Compras",
                "record_key": cp_key,
                "descricao": f"{cod} • {forn}",
                "forma": forma_cp,
                "tipo": "Saída",
                "tipo_lancamento": tipo_lanc_cp,
                "categoria_fin": dom_cat,
                "valor": round(tot, 2),
            }
        )

    # 4. Movimentações da Gaveta (Sangria = Saída, Reforço = Entrada)
    for mv in (get_movimentacoes() or []):
        if not isinstance(mv, dict):
            continue
        val = float(mv.get("valor") or 0.0)
        if val <= 0:
            continue
        tipo_raw = str(mv.get("tipo") or "").strip().lower()
        is_reforco = "refor" in tipo_raw
        dt = parse_any_dt(mv.get("data_hora"))
        if is_reforco:
            hist_entradas += val
            if _is_before_ini(dt):
                caixa_ant_ent += val
        else:
            hist_saidas_efetivas += val
            if _is_before_ini(dt):
                caixa_ant_sai += val
        if not _in_range(dt, dt_ini, dt_fim):
            continue
        conta = str(mv.get("conta") or "Gaveta Principal").strip()
        obs = str(mv.get("observacao") or "").strip()
        desc = f"{'Reforço' if is_reforco else 'Sangria'} • {conta}" + (f" ({obs})" if obs else "")
        if is_reforco:
            entradas_reforco += val
            _add_daily(dt.date() if dt else None, ent=val)
            meios_entrada["Outros / Reforço"] += val
            mov_t = "Entrada"
            tipo_lanc_mv = "Entrada"
            cat_fin_mv = "Vendas"
        else:
            saidas_sangria += val
            is_cg_mv = _is_capital_giro("", str(mv.get("categoria") or ""), f"{conta} {obs}")
            if not is_cg_mv:
                total_despesas_sem_cg += val
            cat_mv = "Capital de giro" if is_cg_mv else _map_financas_expense_cat(mv.get("categoria"), f"{conta} {obs}")
            fin_cat_map[cat_mv] = fin_cat_map.get(cat_mv, 0.0) + val
            _add_daily(dt.date() if dt else None, sai=val)
            mov_t = "Saída"
            tipo_lanc_mv = _map_financas_tipo_lancamento(mv.get("tipo_despesa") or mv.get("tipo"), f"{conta} {obs}")
            cat_fin_mv = cat_mv
        lanc_d_mv, lanc_h_mv = _split_dt_parts(dt, mv.get("data_hora"))
        movs.append(
            {
                "data_fmt": dt.strftime("%d/%m/%Y %H:%M") if dt else str(mv.get("data_hora") or "—"),
                "data_curta": dt.strftime("%d/%m/%y") if dt else "—",
                "data_lancamento": lanc_d_mv,
                "hora_lancamento": lanc_h_mv,
                "data_vencimento": "—",
                "status_pgto": "Recebido" if is_reforco else "Pago",
                "atrasada": False,
                "_dt": dt or datetime.datetime.min,
                "origem": "Gaveta",
                "cat_filtro": "Gaveta",
                "descricao": desc,
                "forma": conta,
                "tipo": mov_t,
                "tipo_lancamento": tipo_lanc_mv,
                "categoria_fin": cat_fin_mv,
                "valor": round(val, 2),
            }
        )

    # 5. Lançamentos manuais de Finanças (reais + projeções futuras de recorrências mensais)
    for fn in fin_lancs_view:
        if not isinstance(fn, dict):
            continue
        val = float(fn.get("valor") or 0.0)
        if val <= 0:
            continue
        treg = str(fn.get("tipo_reg") or "despesa").strip().lower()
        if treg == "despesa_recorrente":
            continue
        meio_raw = str(fn.get("meio") or "Pix").strip()
        is_pag = treg in ("pagamento_fatura", "pagamento_despesa")
        is_deferred_fn = (not is_pag) and _is_deferred_payment(meio_raw)
        dt = parse_any_dt(fn.get("data_hora") or fn.get("data"))
        if not is_deferred_fn and not fn.get("is_projected"):
            hist_saidas_efetivas += val
            if _is_before_ini(dt):
                caixa_ant_sai += val

        if not _in_range(dt, dt_ini, dt_fim):
            continue
        desc_fn = str(fn.get("descricao") or "Lançamento financeiro").strip()
        fn_id = fn.get("id")

        if is_pag:
            tkey_p = str(fn.get("target_key") or "fatura_geral").strip()
            cat_raw_p = str(fn.get("categoria_fin") or "Fatura do cartão").strip()
            is_cg_p = _is_capital_giro(tkey_p, cat_raw_p, desc_fn)
            orig_meio = origin_meio_by_key.get(tkey_p, "").lower()
            tgt_lbl = f"{orig_meio} {fn.get('target_titulo') or ''} {cat_raw_p} {desc_fn}".lower()
            saidas_fatura += val
            if "boleto" in orig_meio or ("boleto" in tgt_lbl and "cart" not in orig_meio):
                saidas_pag_boletos += val
            else:
                saidas_pag_cartao += val
            if not is_cg_p:
                total_despesas_sem_cg += val
                cat_pie = cat_raw_p if cat_raw_p in ("Investimento", "Obras", "Custo operacional") else _map_financas_expense_cat(cat_raw_p, desc_fn)
                fin_cat_map[cat_pie] = fin_cat_map.get(cat_pie, 0.0) + val
            _add_daily(dt.date() if dt else None, sai=val)
            tipo_p_lbl = str(fn.get("tipo_lancamento") or ("Pagamento de despesa" if treg == "pagamento_despesa" else "Pagamento de fatura")).strip()
            lanc_d_p, lanc_h_p = _split_dt_parts(dt, fn.get("data_hora") or fn.get("data"))
            movs.append(
                {
                    "data_fmt": dt.strftime("%d/%m/%Y %H:%M") if dt else str(fn.get("data") or "—"),
                    "data_curta": dt.strftime("%d/%m/%y") if dt else "—",
                    "data_lancamento": lanc_d_p,
                    "hora_lancamento": lanc_h_p,
                    "data_vencimento": dt.strftime("%d/%m/%y") if dt else "—",
                    "status_pgto": "Pago",
                    "atrasada": False,
                    "_dt": dt or datetime.datetime.min,
                    "origem": "Finanças",
                    "cat_filtro": "Finanças",
                    "fin_id": fn_id,
                    "can_delete": fn_id is not None,
                    "tipo_reg": treg,
                    "is_pagamento_despesa": True,
                    "target_key": tkey_p,
                    "descricao": desc_fn,
                    "forma": (f"Crédito · {str(fn.get('cartao_nome')).strip()}" if (fn.get("cartao_nome") and ("créd" in meio_raw.lower() or "cred" in meio_raw.lower())) else meio_raw),
                    "tipo": "Saída",
                    "tipo_lancamento": tipo_p_lbl,
                    "categoria_fin": cat_raw_p,
                    "valor": round(val, 2),
                }
            )
        else:
            fn_key = str(fn.get("record_key") or f"fin:{fn_id}")
            cat_raw_fn = str(fn.get("categoria_fin") or "").strip()
            is_cg_fn = _is_capital_giro("", cat_raw_fn, desc_fn)
            cat_fn = (
                "Capital de giro"
                if is_cg_fn
                else (cat_raw_fn if cat_raw_fn in ("Investimento", "Obras", "Custo operacional") else _map_financas_expense_cat(cat_raw_fn, desc_fn))
            )
            if is_cg_fn:
                fin_cat_map["Capital de giro"] = fin_cat_map.get("Capital de giro", 0.0) + val
            saldo_fn_mov = 0.0
            if not is_deferred_fn:
                saidas_compras_vista += val
                if not is_cg_fn:
                    fin_cat_map[cat_fn] = fin_cat_map.get(cat_fn, 0.0) + val
                    total_despesas_sem_cg += val
                _add_daily(dt.date() if dt else None, sai=val)
            else:
                saldo_fn = round(max(0.0, val - paid_by_target_all.get(fn_key, 0.0)), 2)
                ml = meio_raw.lower()
                is_card_fn = ("créd" in ml or "cred" in ml)
                if is_cg_fn and is_card_fn and saldo_fn > 0.009 and cg_credit_pool_rem > 0.009:
                    ab_pool_fn = min(saldo_fn, cg_credit_pool_rem)
                    saldo_fn = round(max(0.0, saldo_fn - ab_pool_fn), 2)
                    cg_credit_pool_rem = round(max(0.0, cg_credit_pool_rem - ab_pool_fn), 2)
                saldo_fn_mov = saldo_fn
                if saldo_fn > 0.009:
                    if "boleto" in ml or "prazo" in ml:
                        desp_aberta_boletos += saldo_fn
                    else:
                        desp_aberta_cartao += saldo_fn
                    if not is_cg_fn:
                        fin_cat_map[cat_fn] = fin_cat_map.get(cat_fn, 0.0) + saldo_fn
                        total_despesas_sem_cg += saldo_fn
            tipo_l = str(fn.get("tipo_lancamento") or "Despesas operacionais").strip()
            raw_venc_fn = fn.get("data_vencimento") or fn.get("data")
            dt_venc_fn = parse_any_dt(raw_venc_fn) or dt
            venc_d_fn = dt_venc_fn.strftime("%d/%m/%y") if dt_venc_fn else "—"
            raw_lanc_fn = fn.get("data_lancamento")
            if raw_lanc_fn:
                dt_lanc_fn = parse_any_dt(raw_lanc_fn)
                lanc_d_fn, lanc_h_fn = _split_dt_parts(dt_lanc_fn, raw_lanc_fn)
            elif not is_deferred_fn:
                lanc_d_fn, lanc_h_fn = _split_dt_parts(dt, fn.get("data_hora") or fn.get("data"))
            else:
                _ld_tmp, lanc_h_fn = _split_dt_parts(dt, fn.get("data_hora"))
                lanc_d_fn = "—"

            if is_deferred_fn:
                if saldo_fn_mov <= 0.009:
                    st_fn, atr_fn = "Paga", False
                elif dt_venc_fn is not None and dt_venc_fn.date() < today_date:
                    st_fn, atr_fn = "Despesa atrasada", True
                else:
                    st_fn, atr_fn = "Em aberto", False
            else:
                st_fn, atr_fn = "À vista", False

            movs.append(
                {
                    "data_fmt": dt.strftime("%d/%m/%Y %H:%M") if dt else str(fn.get("data") or "—"),
                    "data_curta": dt.strftime("%d/%m/%y") if dt else "—",
                    "data_lancamento": lanc_d_fn,
                    "hora_lancamento": lanc_h_fn,
                    "data_vencimento": venc_d_fn,
                    "status_pgto": st_fn,
                    "atrasada": atr_fn,
                    "_dt": dt or datetime.datetime.min,
                    "origem": "Finanças",
                    "cat_filtro": "Finanças",
                    "fin_id": fn_id,
                    "record_key": fn_key,
                    "can_delete": (fn_id is not None or fn.get("recorrente_id") is not None),
                    "tipo_reg": "despesa",
                    "recorrente": bool(fn.get("recorrente")),
                    "recorrente_id": fn.get("recorrente_id"),
                    "recorrente_ym": fn.get("recorrente_ym"),
                    "is_projected": bool(fn.get("is_projected")),
                    "descricao": desc_fn,
                    "forma": (f"Crédito · {str(fn.get('cartao_nome')).strip()}" if (fn.get("cartao_nome") and ("créd" in meio_raw.lower() or "cred" in meio_raw.lower())) else meio_raw),
                    "tipo": "Saída",
                    "tipo_lancamento": tipo_l,
                    "categoria_fin": cat_fn,
                    "valor": round(val, 2),
                }
            )

    movs.sort(key=lambda x: x["_dt"], reverse=True)
    despesas_atrasadas_qtd = sum(1 for m in movs if m.get("atrasada"))

    # Contas a receber em aberto (saldo atual dos clientes)
    try:
        rows_cli, resumo_cli_kpi = get_resumo_clientes()
        a_receber_total = float(resumo_cli_kpi.get("total_devedor") or 0.0)
        clientes_com_debito = int(resumo_cli_kpi.get("clientes_com_debito") or 0)
        clientes_atraso = sum(1 for r in rows_cli if r.get("status") == "Em Atraso")
    except Exception:
        a_receber_total = 0.0
        clientes_com_debito = 0
        clientes_atraso = 0

    # Contas a pagar em aberto (global)
    try:
        a_pagar_total, a_pagar_qtd = get_resumo_a_pagar()
    except Exception:
        a_pagar_total, a_pagar_qtd = 0.0, 0

    entradas_recebidas_tot = entradas_vista + entradas_fiado + entradas_reforco
    entradas_abertas_tot = vendas_prazo_abertas
    entradas_dre_tot = entradas_recebidas_tot
    despesas_pagas_tot = saidas_pag_cartao + saidas_compras_vista + saidas_pag_boletos + saidas_sangria
    despesas_abertas_tot = desp_aberta_cartao + desp_aberta_boletos
    despesas_dre_total = despesas_pagas_tot + despesas_abertas_tot
    resultado_caixa_puro = round(entradas_recebidas_tot - despesas_pagas_tot, 2)
    resultado_sem_receber = round(resultado_caixa_puro - despesas_abertas_tot, 2)
    resultado_com_receber = round(resultado_sem_receber + a_receber_total, 2)
    resultado = resultado_caixa_puro

    entradas_tot = entradas_recebidas_tot
    saidas_tot = despesas_pagas_tot
    margem_liq_pct = (resultado_com_receber / (entradas_recebidas_tot + a_receber_total) * 100.0) if (entradas_recebidas_tot + a_receber_total) > 0 else 0.0
    caixa_geral_total = round(hist_entradas - hist_saidas_efetivas, 2)
    caixa_anterior = round(caixa_ant_ent - caixa_ant_sai, 2) if dt_ini is not None else 0.0
    caixa_periodo = round(resultado_caixa_puro, 2)
    a_receber_atual = round(vendas_prazo_abertas, 2)
    a_receber_anterior = round(max(0.0, a_receber_total - a_receber_atual), 2) if dt_ini is not None else 0.0
    saldo_liquido = faturamento_bruto - (total_despesas_sem_cg + fin_cat_map.get("Capital de giro", 0.0))
    fatura_em_aberto = get_fatura_em_aberto()

    days_sorted = sorted(daily_map.values(), key=lambda x: x["data"])
    if dt_ini is None and dt_fim is None and len(days_sorted) > 30:
        days_sorted = days_sorted[-30:]
    fluxo_diario = [
        {
            "data_fmt": d["data"].strftime("%d/%m/%Y"),
            "label": d["data"].strftime("%d/%m"),
            "entradas": round(d["entradas"], 2),
            "saidas": round(d["saidas"], 2),
        }
        for d in days_sorted
    ]

    bruto_base = faturamento_bruto if faturamento_bruto > 0 else 0.0
    fat_cats = [
        {
            "nome": "Saldo / Margem",
            "valor": round(saldo_liquido, 2),
            "peso_pizza": round(max(0.0, saldo_liquido), 2),
            "pct_bruto": round((saldo_liquido / bruto_base * 100.0) if bruto_base > 0 else 0.0, 1),
            "cor": "#234738",
            "is_saldo": True,
        },
        {
            "nome": "Investimento",
            "valor": round(fin_cat_map.get("Investimento", 0.0), 2),
            "peso_pizza": round(max(0.0, fin_cat_map.get("Investimento", 0.0)), 2),
            "pct_bruto": round((fin_cat_map.get("Investimento", 0.0) / bruto_base * 100.0) if bruto_base > 0 else 0.0, 1),
            "cor": "#0E1E32",
            "is_saldo": False,
        },
        {
            "nome": "Obras",
            "valor": round(fin_cat_map.get("Obras", 0.0), 2),
            "peso_pizza": round(max(0.0, fin_cat_map.get("Obras", 0.0)), 2),
            "pct_bruto": round((fin_cat_map.get("Obras", 0.0) / bruto_base * 100.0) if bruto_base > 0 else 0.0, 1),
            "cor": "#8D540B",
            "is_saldo": False,
        },
        {
            "nome": "Custo operacional",
            "valor": round(fin_cat_map.get("Custo operacional", 0.0), 2),
            "peso_pizza": round(max(0.0, fin_cat_map.get("Custo operacional", 0.0)), 2),
            "pct_bruto": round((fin_cat_map.get("Custo operacional", 0.0) / bruto_base * 100.0) if bruto_base > 0 else 0.0, 1),
            "cor": "#A32219",
            "is_saldo": False,
        },
        {
            "nome": "Capital de giro",
            "valor": round(fin_cat_map.get("Capital de giro", 0.0), 2),
            "peso_pizza": round(max(0.0, fin_cat_map.get("Capital de giro", 0.0)), 2),
            "pct_bruto": round((fin_cat_map.get("Capital de giro", 0.0) / bruto_base * 100.0) if bruto_base > 0 else 0.0, 1),
            "cor": "#1D4ED8",
            "is_saldo": False,
        },
    ]

    return {
        "entradas_totais": round(entradas_recebidas_tot, 2),
        "entradas_recebidas_tot": round(entradas_recebidas_tot, 2),
        "entradas_abertas_tot": round(entradas_abertas_tot, 2),
        "entradas_vista": round(entradas_vista, 2),
        "vendas_prazo": round(vendas_prazo, 2),
        "vendas_prazo_abertas": round(vendas_prazo_abertas, 2),
        "entradas_fiado": round(entradas_fiado, 2),
        "entradas_fiado_atual": round(entradas_fiado_atual, 2),
        "entradas_fiado_anterior": round(entradas_fiado_anterior, 2),
        "entradas_reforco": round(entradas_reforco, 2),
        "saidas_totais": round(saidas_tot, 2),
        "saidas_compras": round(saidas_compras_vista, 2),
        "saidas_compras_insumos": round(saidas_compras_vista, 2),
        "saidas_pag_cartao": round(saidas_pag_cartao, 2),
        "saidas_pag_boletos": round(saidas_pag_boletos, 2),
        "saidas_sangria": round(saidas_sangria, 2),
        "desp_aberta_cartao": round(desp_aberta_cartao, 2),
        "desp_aberta_boletos": round(desp_aberta_boletos, 2),
        "despesas_pagas_tot": round(despesas_pagas_tot, 2),
        "despesas_abertas_tot": round(despesas_abertas_tot, 2),
        "saidas_fatura": round(saidas_fatura, 2),
        "despesas_dre_total": round(despesas_dre_total, 2),
        "fatura_em_aberto": round(fatura_em_aberto, 2),
        "a_pagar_total": round(a_pagar_total, 2),
        "a_pagar_qtd": a_pagar_qtd,
        "resultado_caixa_puro": round(resultado_caixa_puro, 2),
        "resultado_sem_receber": round(resultado_sem_receber, 2),
        "resultado_com_receber": round(resultado_com_receber, 2),
        "resultado_liquido": round(resultado_caixa_puro, 2),
        "faturamento_bruto": round(faturamento_bruto, 2),
        "caixa_geral_total": round(caixa_geral_total, 2),
        "caixa_anterior": round(caixa_anterior, 2),
        "caixa_periodo": round(caixa_periodo, 2),
        "dinheiro_em_caixa": round(caixa_geral_total, 2),
        "despesas_totais": round(total_despesas_sem_cg, 2),
        "saldo_liquido": round(saldo_liquido, 2),
        "faturamento_categorias": fat_cats,
        "margem_liquida_pct": round(margem_liq_pct, 1),
        "descontos_concedidos": round(descontos_concedidos, 2),
        "a_receber_total": round(a_receber_total, 2),
        "a_receber_atual": round(a_receber_atual, 2),
        "a_receber_anterior": round(a_receber_anterior, 2),
        "clientes_com_debito": clientes_com_debito,
        "clientes_atraso": clientes_atraso,
        "meios_entrada": {k: round(v, 2) for k, v in meios_entrada.items()},
        "fluxo_diario": fluxo_diario,
        "despesas_atrasadas_qtd": despesas_atrasadas_qtd,
        "movimentacoes": movs,
    }
