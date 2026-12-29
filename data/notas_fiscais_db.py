"""
PDV - Ponto de Venda
Repositório de Notas Fiscais Eletrônicas (NFC-e Modelo 65) e controles fiscais (Aba Contador).

Persistência offline-first em `data/notas_fiscais.json`, sincronizada em nuvem via
`data/cloud_sync.py` na coleção `notas_fiscais`.
"""

from __future__ import annotations

import csv
import datetime
import json
import os
import zipfile

from config import get_data_dir

DATA_DIR = get_data_dir()
NOTAS_FISCAIS_FILE = os.path.join(DATA_DIR, "notas_fiscais.json")
XML_STORAGE_DIR = os.path.join(DATA_DIR, "xml_nfce")

MEI_LIMITE_ANUAL = 81000.00

_memory_notas: list[dict] | None = None
_sig_notas = None


def _file_sig(path: str):
    try:
        st = os.stat(path)
        return (int(st.st_mtime_ns), int(st.st_size))
    except Exception:
        return None


def _parse_dt(raw: str | None) -> datetime.datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    for fmt in (
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%d/%m/%Y, %H:%M:%S",
        "%d/%m/%Y, %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
    ):
        try:
            return datetime.datetime.strptime(s[:19], fmt)
        except Exception:
            pass
    try:
        return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


def _normalize_nota(raw: dict) -> dict:
    src = raw if isinstance(raw, dict) else {}
    amb_raw = str(src.get("ambiente") or "homologacao").strip().lower()
    amb = "producao" if amb_raw in ("producao", "produção", "1", "prod") else "homologacao"

    st_raw = str(src.get("status") or "autorizada").strip().lower()
    if st_raw not in ("autorizada", "cancelada", "rejeitada", "pendente", "contingencia"):
        st_raw = "autorizada"

    try:
        numero = int(src.get("numero") or 0)
    except Exception:
        numero = 0
    try:
        serie = int(src.get("serie") or 1)
    except Exception:
        serie = 1
    try:
        valor = round(float(src.get("valor_total") or 0.0), 2)
    except Exception:
        valor = 0.0

    dt_str = str(src.get("data_emissao") or "").strip()
    if not dt_str:
        dt_str = datetime.datetime.now().isoformat(timespec="seconds")

    chave = "".join(ch for ch in str(src.get("chave_acesso") or "") if ch.isdigit())[:44]
    nid = str(src.get("id") or "").strip() or (f"{serie}_{numero}_{amb}_{chave[:8]}" if numero else f"nf_{dt_str}")

    return {
        "id": nid,
        "numero": numero,
        "serie": serie,
        "modelo": "65",
        "ambiente": amb,
        "status": st_raw,
        "chave_acesso": chave,
        "protocolo": str(src.get("protocolo") or "").strip(),
        "cstat": str(src.get("cstat") or "").strip(),
        "motivo_sefaz": str(src.get("motivo_sefaz") or "").strip(),
        "data_emissao": dt_str,
        "data_autorizacao": str(src.get("data_autorizacao") or "").strip(),
        "qrcode_url": str(src.get("qrcode_url") or "").strip(),
        "valor_total": valor,
        "venda_codigo": str(src.get("venda_codigo") or "").strip(),
        "venda_numero": src.get("venda_numero") or "",
        "cliente_nome": str(src.get("cliente_nome") or "Consumidor Final").strip() or "Consumidor Final",
        "cpf_cnpj": "".join(ch for ch in str(src.get("cpf_cnpj") or "") if ch.isdigit()),
        "forma_pagamento": str(src.get("forma_pagamento") or "").strip(),
        "operador": str(src.get("operador") or "").strip(),
        "itens_resumo": src.get("itens_resumo") if isinstance(src.get("itens_resumo"), list) else [],
        "xml_path": str(src.get("xml_path") or "").strip(),
        "xml_conteudo": str(src.get("xml_conteudo") or ""),
        "cancelada_em": str(src.get("cancelada_em") or "").strip(),
        "cancelamento_protocolo": str(src.get("cancelamento_protocolo") or "").strip(),
        "cancelamento_justificativa": str(src.get("cancelamento_justificativa") or "").strip(),
    }


def get_all_notas_fiscais(force_reload: bool = False) -> list[dict]:
    """Carrega todas as NFC-e emitidas/registradas localmente."""
    global _memory_notas, _sig_notas
    cur_sig = _file_sig(NOTAS_FISCAIS_FILE) if os.path.exists(NOTAS_FISCAIS_FILE) else None
    if _memory_notas is None or (force_reload and cur_sig != _sig_notas):
        loaded: list[dict] = []
        if os.path.exists(NOTAS_FISCAIS_FILE):
            try:
                with open(NOTAS_FISCAIS_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, list):
                    loaded = [_normalize_nota(r) for r in raw if isinstance(r, dict)]
            except Exception:
                loaded = []
        loaded.sort(key=lambda r: str(r.get("data_emissao") or ""), reverse=True)
        _memory_notas = loaded
        _sig_notas = cur_sig
    return [dict(r) for r in _memory_notas]


def save_notas_fiscais(notas: list[dict]):
    """Persiste lista de NFC-e e sinaliza fila offline de sincronização."""
    global _memory_notas, _sig_notas
    os.makedirs(DATA_DIR, exist_ok=True)
    norm = [_normalize_nota(r) for r in (notas or []) if isinstance(r, dict)]
    norm.sort(key=lambda r: str(r.get("data_emissao") or ""), reverse=True)
    with open(NOTAS_FISCAIS_FILE, "w", encoding="utf-8") as f:
        json.dump(norm, f, ensure_ascii=False, indent=2)
    _memory_notas = norm
    _sig_notas = _file_sig(NOTAS_FISCAIS_FILE)
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("notas_fiscais")
    except Exception:
        pass


def add_or_update_nota_fiscal(nota_data: dict) -> dict:
    """Registra ou atualiza um documento NFC-e mantendo eventual XML salvo em disco."""
    item = _normalize_nota(nota_data)
    if item.get("xml_conteudo") and item.get("chave_acesso") and not item.get("xml_path"):
        try:
            os.makedirs(XML_STORAGE_DIR, exist_ok=True)
            dt_d = _parse_dt(item.get("data_emissao")) or datetime.datetime.now()
            sub_dir = os.path.join(XML_STORAGE_DIR, dt_d.strftime("%Y-%m"), item["ambiente"])
            os.makedirs(sub_dir, exist_ok=True)
            xp = os.path.join(sub_dir, f"NFCe_{item['chave_acesso']}.xml")
            with open(xp, "w", encoding="utf-8") as xf:
                xf.write(item["xml_conteudo"])
            item["xml_path"] = xp
        except Exception:
            pass

    notas = get_all_notas_fiscais(force_reload=True)
    updated = False
    for idx, cur in enumerate(notas):
        same_id = cur.get("id") == item.get("id")
        same_chave = bool(item.get("chave_acesso")) and cur.get("chave_acesso") == item.get("chave_acesso")
        if same_id or same_chave:
            notas[idx] = {**cur, **item}
            item = dict(notas[idx])
            updated = True
            break
    if not updated:
        notas.insert(0, item)
    save_notas_fiscais(notas)
    return dict(item)


def list_notas_fiscais(
    date_start: datetime.date | None = None,
    date_end: datetime.date | None = None,
    ambiente: str = "todos",
    status: str = "todos",
    search: str = "",
) -> list[dict]:
    """Filtra documentos NFC-e por período, ambiente, status e termo livre."""
    notas = get_all_notas_fiscais(force_reload=True)
    amb_f = str(ambiente or "todos").strip().lower()
    st_f = str(status or "todos").strip().lower()
    q = str(search or "").strip().lower()

    out: list[dict] = []
    for n in notas:
        if amb_f not in ("", "todos") and n.get("ambiente") != amb_f:
            continue
        if st_f not in ("", "todos") and n.get("status") != st_f:
            continue
        dt_obj = _parse_dt(n.get("data_emissao"))
        if dt_obj is not None:
            d_only = dt_obj.date()
            if date_start is not None and d_only < date_start:
                continue
            if date_end is not None and d_only > date_end:
                continue
        if q:
            hay = " ".join([
                str(n.get("numero") or ""),
                str(n.get("serie") or ""),
                str(n.get("chave_acesso") or ""),
                str(n.get("protocolo") or ""),
                str(n.get("cliente_nome") or ""),
                str(n.get("cpf_cnpj") or ""),
                str(n.get("venda_codigo") or ""),
                str(n.get("venda_numero") or ""),
                str(n.get("motivo_sefaz") or ""),
            ]).lower()
            if q not in hay:
                continue
        out.append(n)
    return out


def find_nota_by_venda(venda_codigo: str, statuses: tuple[str, ...] = ("autorizada",)) -> dict | None:
    """Retorna a última NFC-e associada a `venda_codigo` dentro dos status informados."""
    cod = str(venda_codigo or "").strip()
    if not cod:
        return None
    allowed = {str(s).lower() for s in statuses}
    for n in get_all_notas_fiscais(force_reload=True):
        if str(n.get("venda_codigo") or "").strip() == cod:
            if not allowed or str(n.get("status") or "").lower() in allowed:
                return dict(n)
    return None


def get_contador_summary(
    date_start: datetime.date | None = None,
    date_end: datetime.date | None = None,
    ambiente: str = "todos",
) -> dict:
    """Calcula KPIs de controle fiscal, faturamento do período, limite MEI e vendas sem NFC-e."""
    all_notas = get_all_notas_fiscais(force_reload=True)
    filtered = list_notas_fiscais(date_start=date_start, date_end=date_end, ambiente=ambiente, status="todos")

    auth_list = [n for n in filtered if n.get("status") == "autorizada"]
    canc_list = [n for n in filtered if n.get("status") == "cancelada"]
    rej_list = [n for n in filtered if n.get("status") == "rejeitada"]

    prod_auth = [n for n in auth_list if n.get("ambiente") == "producao"]
    hom_auth = [n for n in auth_list if n.get("ambiente") != "producao"]

    faturamento_fiscal = round(sum(float(n.get("valor_total") or 0.0) for n in auth_list), 2)
    producao_val = round(sum(float(n.get("valor_total") or 0.0) for n in prod_auth), 2)
    homologacao_val = round(sum(float(n.get("valor_total") or 0.0) for n in hom_auth), 2)
    canceladas_val = round(sum(float(n.get("valor_total") or 0.0) for n in canc_list), 2)
    rejeitadas_val = round(sum(float(n.get("valor_total") or 0.0) for n in rej_list), 2)

    # Quebra por forma de pagamento nas NFC-e autorizadas do período
    pag_dinheiro = 0.0
    pag_pix = 0.0
    pag_cartao = 0.0
    pag_outros = 0.0
    for n in auth_list:
        val_n = float(n.get("valor_total") or 0.0)
        fp_low = str(n.get("forma_pagamento") or "").strip().lower()
        if "pix" in fp_low:
            pag_pix += val_n
        elif "dinheiro" in fp_low or "espécie" in fp_low or "especie" in fp_low:
            pag_dinheiro += val_n
        elif "cart" in fp_low or "crédito" in fp_low or "credito" in fp_low or "débito" in fp_low or "debito" in fp_low:
            pag_cartao += val_n
        else:
            pag_outros += val_n

    xml_salvos_qtd = sum(1 for n in filtered if n.get("xml_conteudo") or (n.get("xml_path") and os.path.exists(str(n.get("xml_path")))))
    com_cpf_qtd = sum(1 for n in auth_list if len(str(n.get("cpf_cnpj") or "")) >= 11)

    # Faturamento anual acumulado (produção autorizada no ano atual ou todas vendas se em implantação)
    cur_year = (date_end or datetime.date.today()).year
    faturamento_fiscal_ano = 0.0
    for n in all_notas:
        if n.get("status") != "autorizada" or n.get("ambiente") != "producao":
            continue
        dt_n = _parse_dt(n.get("data_emissao"))
        if dt_n and dt_n.year == cur_year:
            faturamento_fiscal_ano += float(n.get("valor_total") or 0.0)

    # Cruzamento com vendas do PDV para cobertura NFC-e (sem misturar despesas de Finanças)
    vendas_periodo_qtd = 0
    vendas_periodo_val = 0.0
    vendas_ano_val = 0.0
    vendas_com_nfce_codigos = {str(n.get("venda_codigo") or "").strip() for n in all_notas if n.get("status") == "autorizada" and n.get("venda_codigo")}
    vendas_pendentes_nfce = 0
    vendas_pendentes_val = 0.0
    vendas_cobertas_val = 0.0
    try:
        from data.vendas_db import load_vendas
        vendas = load_vendas()
        for v in vendas:
            if not isinstance(v, dict):
                continue
            if str(v.get("status") or "").strip().lower() == "cancelada":
                continue
            dt_v = _parse_dt(v.get("data_hora") or v.get("created_at"))
            val_v = float(v.get("total_liquido") or v.get("valor") or 0.0)
            if dt_v and dt_v.year == cur_year:
                vendas_ano_val += val_v
            in_period = True
            if dt_v is not None:
                d_v = dt_v.date()
                if date_start is not None and d_v < date_start:
                    in_period = False
                if date_end is not None and d_v > date_end:
                    in_period = False
            if in_period:
                vendas_periodo_qtd += 1
                vendas_periodo_val += val_v
                vcod = str(v.get("codigo") or "").strip()
                if v.get("nota_fiscal_emitida") or (vcod and vcod in vendas_com_nfce_codigos):
                    vendas_cobertas_val += val_v
                else:
                    vendas_pendentes_nfce += 1
                    vendas_pendentes_val += val_v
    except Exception:
        pass

    mei_base_ano = round(faturamento_fiscal_ano if faturamento_fiscal_ano > 0 else vendas_ano_val, 2)
    mei_restante = round(max(0.0, MEI_LIMITE_ANUAL - faturamento_fiscal_ano), 2)
    mei_pct = round(min(999.9, (mei_base_ano / MEI_LIMITE_ANUAL) * 100.0), 1) if MEI_LIMITE_ANUAL > 0 else 0.0

    return {
        "autorizadas_qtd": len(auth_list),
        "canceladas_qtd": len(canc_list),
        "rejeitadas_qtd": len(rej_list),
        "producao_qtd": len(prod_auth),
        "homologacao_qtd": len(hom_auth),
        "xml_salvos_qtd": xml_salvos_qtd,
        "com_cpf_qtd": com_cpf_qtd,
        "total_docs": len(filtered),
        "faturamento_fiscal": faturamento_fiscal,
        "producao_val": producao_val,
        "homologacao_val": homologacao_val,
        "canceladas_val": canceladas_val,
        "rejeitadas_val": rejeitadas_val,
        "pag_dinheiro": round(pag_dinheiro, 2),
        "pag_pix": round(pag_pix, 2),
        "pag_cartao": round(pag_cartao, 2),
        "pag_outros": round(pag_outros, 2),
        "faturamento_fiscal_ano": round(faturamento_fiscal_ano, 2),
        "vendas_ano_total": round(vendas_ano_val, 2),
        "mei_base_ano": mei_base_ano,
        "mei_limite_anual": MEI_LIMITE_ANUAL,
        "mei_restante": mei_restante,
        "mei_pct": mei_pct,
        "mei_fonte": "NFC-e Produção" if faturamento_fiscal_ano > 0 else "Vendas PDV (pré-NFC-e)",
        "vendas_periodo_qtd": vendas_periodo_qtd,
        "vendas_periodo_val": round(vendas_periodo_val, 2),
        "vendas_cobertas_val": round(vendas_cobertas_val, 2),
        "vendas_pendentes_nfce": vendas_pendentes_nfce,
        "vendas_pendentes_val": round(vendas_pendentes_val, 2),
    }


def export_contador_csv(
    dest_path: str,
    date_start: datetime.date | None = None,
    date_end: datetime.date | None = None,
    ambiente: str = "todos",
    status: str = "todos",
    search: str = "",
) -> int:
    """Exporta planilha CSV UTF-8 (separador ';') com os documentos fiscais filtrados."""
    rows = list_notas_fiscais(
        date_start=date_start,
        date_end=date_end,
        ambiente=ambiente,
        status=status,
        search=search,
    )
    os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
    with open(dest_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow([
            "Data/Hora Emissao",
            "Numero",
            "Serie",
            "Modelo",
            "Ambiente",
            "Status",
            "Valor Total (R$)",
            "Chave de Acesso",
            "Protocolo SEFAZ",
            "Cliente",
            "CPF/CNPJ",
            "Forma Pagamento",
            "Venda PDV",
            "Retorno SEFAZ",
        ])
        for n in rows:
            dt_o = _parse_dt(n.get("data_emissao"))
            dt_fmt = dt_o.strftime("%d/%m/%Y %H:%M:%S") if dt_o else str(n.get("data_emissao") or "")
            w.writerow([
                dt_fmt,
                n.get("numero") or "",
                n.get("serie") or "",
                n.get("modelo") or "65",
                "Produção" if n.get("ambiente") == "producao" else "Homologação",
                str(n.get("status") or "").upper(),
                f"{float(n.get('valor_total') or 0.0):.2f}".replace(".", ","),
                n.get("chave_acesso") or "",
                n.get("protocolo") or "",
                n.get("cliente_nome") or "",
                n.get("cpf_cnpj") or "",
                n.get("forma_pagamento") or "",
                str(n.get("venda_numero") or n.get("venda_codigo") or ""),
                n.get("motivo_sefaz") or "",
            ])
    return len(rows)


def export_contador_pacote_zip(
    zip_path: str,
    date_start: datetime.date | None = None,
    date_end: datetime.date | None = None,
    ambiente: str = "todos",
) -> dict:
    """Gera pacote .zip contendo o CSV resumo + XMLs das NFC-e do período."""
    rows = list_notas_fiscais(date_start=date_start, date_end=date_end, ambiente=ambiente, status="todos")
    tmp_csv = os.path.join(os.path.dirname(os.path.abspath(zip_path)), "_resumo_nfce_temp.csv")
    csv_cnt = export_contador_csv(tmp_csv, date_start=date_start, date_end=date_end, ambiente=ambiente)
    xml_cnt = 0
    try:
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(tmp_csv, arcname="relatorio_nfce.csv")
            for n in rows:
                chave = n.get("chave_acesso") or f"{n.get('serie', 1)}_{n.get('numero', 0)}"
                amb = n.get("ambiente") or "homologacao"
                st = n.get("status") or "autorizada"
                xml_txt = str(n.get("xml_conteudo") or "")
                xp = str(n.get("xml_path") or "")
                if xml_txt:
                    zf.writestr(f"xml/{amb}/{st}/NFCe_{chave}.xml", xml_txt.encode("utf-8"))
                    xml_cnt += 1
                elif xp and os.path.exists(xp):
                    zf.write(xp, arcname=f"xml/{amb}/{st}/{os.path.basename(xp)}")
                    xml_cnt += 1
    finally:
        try:
            if os.path.exists(tmp_csv):
                os.remove(tmp_csv)
        except Exception:
            pass
    return {"ok": True, "csv_rows": csv_cnt, "xml_files": xml_cnt, "zip_path": zip_path}
