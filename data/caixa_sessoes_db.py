"""
PDV - Ponto de Venda
Gerenciador de Sessões de Caixa (Abertura, Fechamento, Vendas e Cancelamentos por turno/login).
"""

import datetime
import json
import os
from config import get_data_dir

DATA_DIR = get_data_dir()
SESSOES_FILE = os.path.join(DATA_DIR, "caixa_sessoes.json")
ABERTURA_FILE = os.path.join(DATA_DIR, "abertura_caixa.json")
FECHAMENTO_FILE = os.path.join(DATA_DIR, "fechamento_caixa.json")

_memory_sessoes: list[dict] | None = None


def _parse_dt_flex(raw: str) -> datetime.datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    for fmt in (
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%y %H:%M:%S",
        "%d/%m/%y %H:%M",
    ):
        try:
            return datetime.datetime.strptime(s, fmt)
        except Exception:
            pass
    try:
        return datetime.datetime.fromisoformat(s)
    except Exception:
        return None


def _load_sessoes(force_reload: bool = False) -> list[dict]:
    global _memory_sessoes
    if _memory_sessoes is not None and not force_reload:
        return list(_memory_sessoes)
    loaded = []
    if os.path.exists(SESSOES_FILE):
        try:
            with open(SESSOES_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
                if isinstance(raw, list):
                    loaded = [dict(x) for x in raw if isinstance(x, dict)]
        except Exception:
            loaded = []
    _memory_sessoes = loaded
    return list(_memory_sessoes)


def _persist_sessoes(rows: list[dict]):
    global _memory_sessoes
    _memory_sessoes = list(rows)
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(SESSOES_FILE, "w", encoding="utf-8") as f:
            json.dump(_memory_sessoes, f, ensure_ascii=False, indent=2)
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("caixa_sessoes")
    except Exception:
        pass


def open_caixa_session(pdv: str, usuario: str, dt: datetime.datetime | None = None, valor_abertura: float = 0.0) -> dict:
    """Registra uma nova sessão aberta de caixa em data/caixa_sessoes.json."""
    rows = _load_sessoes(force_reload=True)
    now = dt or datetime.datetime.now()
    next_id = max((int(r.get("id") or 0) for r in rows), default=0) + 1
    entry = {
        "id": next_id,
        "pdv": str(pdv or "PDV - Teste 1").strip(),
        "usuario": str(usuario or "Conta Teste").strip(),
        "data_abertura": now.strftime("%d/%m/%Y"),
        "hora_abertura": now.strftime("%H:%M:%S"),
        "abertura_iso": now.strftime("%Y-%m-%dT%H:%M:%S"),
        "valor_abertura": round(max(0.0, float(valor_abertura or 0.0)), 2),
        "data_fechamento": "",
        "hora_fechamento": "",
        "fechamento_iso": "",
        "status": "Aberto",
        "valores_fechamento": {},
    }
    rows.append(entry)
    _persist_sessoes(rows)
    return entry


def close_caixa_session(
    pdv: str,
    usuario: str = "",
    valores: dict | None = None,
    dt: datetime.datetime | None = None,
) -> dict | None:
    """Fecha a sessão aberta correspondente ao PDV/usuário (ou cria registro fechado se não existir)."""
    rows = _load_sessoes(force_reload=True)
    now = dt or datetime.datetime.now()
    pdv_low = str(pdv or "").strip().lower()
    usr_low = str(usuario or "").strip().lower()

    target_idx = None
    for idx in range(len(rows) - 1, -1, -1):
        r = rows[idx]
        if r.get("status") != "Aberto":
            continue
        r_pdv = str(r.get("pdv") or "").strip().lower()
        r_usr = str(r.get("usuario") or "").strip().lower()
        if (not pdv_low or r_pdv == pdv_low) and (not usr_low or r_usr == usr_low):
            target_idx = idx
            break
    if target_idx is None:
        for idx in range(len(rows) - 1, -1, -1):
            if rows[idx].get("status") == "Aberto":
                target_idx = idx
                break

    if target_idx is not None:
        rows[target_idx]["data_fechamento"] = now.strftime("%d/%m/%Y")
        rows[target_idx]["hora_fechamento"] = now.strftime("%H:%M:%S")
        rows[target_idx]["fechamento_iso"] = now.strftime("%Y-%m-%dT%H:%M:%S")
        rows[target_idx]["status"] = "Fechado"
        rows[target_idx]["valores_fechamento"] = dict(valores or {})
        _persist_sessoes(rows)
        return rows[target_idx]

    # Fallback: verifica se há abertura_caixa.json aberta do mesmo dia
    ab_dt_str, ab_hr_str, ab_iso = "", "", ""
    if os.path.exists(ABERTURA_FILE):
        try:
            with open(ABERTURA_FILE, "r", encoding="utf-8") as f:
                ab = json.load(f)
                if isinstance(ab, list) and ab:
                    ab = ab[-1]
                if isinstance(ab, dict) and ab.get("data"):
                    ab_dt_str = str(ab.get("data") or "")
                    ab_hr_str = str(ab.get("hora") or "00:00:00")
                    parsed = _parse_dt_flex(f"{ab_dt_str} {ab_hr_str}")
                    if parsed:
                        ab_iso = parsed.strftime("%Y-%m-%dT%H:%M:%S")
                    if not usuario and ab.get("usuario"):
                        usuario = str(ab.get("usuario"))
        except Exception:
            pass

    next_id = max((int(r.get("id") or 0) for r in rows), default=0) + 1
    entry = {
        "id": next_id,
        "pdv": str(pdv or "PDV - Teste 1").strip(),
        "usuario": str(usuario or "Conta Teste").strip(),
        "data_abertura": ab_dt_str,
        "hora_abertura": ab_hr_str,
        "abertura_iso": ab_iso,
        "data_fechamento": now.strftime("%d/%m/%Y"),
        "hora_fechamento": now.strftime("%H:%M:%S"),
        "fechamento_iso": now.strftime("%Y-%m-%dT%H:%M:%S"),
        "status": "Fechado",
        "valores_fechamento": dict(valores or {}),
    }
    rows.append(entry)
    _persist_sessoes(rows)
    return entry


def delete_caixa_session(sessao_id: int) -> bool:
    """Remove uma sessão pelo ID (para limpeza em testes)."""
    rows = _load_sessoes(force_reload=True)
    new_rows = [r for r in rows if r.get("id") != sessao_id]
    if len(new_rows) == len(rows):
        return False
    _persist_sessoes(new_rows)
    return True


def _load_fechamentos() -> list[dict]:
    if not os.path.exists(FECHAMENTO_FILE):
        return []
    try:
        with open(FECHAMENTO_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
            return [dict(x) for x in raw if isinstance(x, dict)] if isinstance(raw, list) else []
    except Exception:
        return []


def _load_abertura_single() -> dict:
    if not os.path.exists(ABERTURA_FILE):
        return {}
    try:
        with open(ABERTURA_FILE, "r", encoding="utf-8") as f:
            ab = json.load(f)
            if isinstance(ab, list) and ab:
                return dict(ab[-1])
            if isinstance(ab, dict):
                return dict(ab)
    except Exception:
        pass
    return {}


def get_caixa_verificacao_data(login_event: dict | None = None) -> dict:
    """
    Consolida para a tela 'Verificação de Caixa':
    - Quanto o caixa vendeu (total válido e quantidade de vendas)
    - Quanto foi de cancelamento (total cancelado e quantidade)
    - Hora que abriu o caixa e hora que fechou o caixa
    - Formas de pagamento e listagem das vendas/cancelamentos do período
    """
    from data.vendas_db import is_orcamento_record, load_vendas

    ev = dict(login_event or {})
    usuario_alvo = str(ev.get("usuario_nome") or "").strip()
    ev_dt = _parse_dt_flex(ev.get("data_hora", ""))
    target_date = ev_dt.date() if ev_dt else None
    if target_date is None and ev.get("iso_date"):
        try:
            target_date = datetime.date.fromisoformat(str(ev["iso_date"])[:10])
        except Exception:
            target_date = None
    if target_date is None:
        target_date = datetime.date.today()

    # 1. Tenta localizar sessão em caixa_sessoes.json
    sessoes = _load_sessoes(force_reload=True)
    matched_sessao = None
    usr_low = usuario_alvo.lower()

    def _sess_candidates(require_user: bool):
        cands = []
        for s in reversed(sessoes):
            if require_user and usr_low and str(s.get("usuario") or "").strip().lower() != usr_low:
                continue
            ab_dt = _parse_dt_flex(s.get("abertura_iso") or f"{s.get('data_abertura', '')} {s.get('hora_abertura', '')}")
            fe_dt = _parse_dt_flex(s.get("fechamento_iso") or f"{s.get('data_fechamento', '')} {s.get('hora_fechamento', '')}")
            ref_d = ab_dt.date() if ab_dt else (fe_dt.date() if fe_dt else None)
            if ref_d != target_date:
                continue
            cands.append((ab_dt, fe_dt, s))
        return cands

    cands = _sess_candidates(require_user=True) or _sess_candidates(require_user=False)
    if cands:
        if ev_dt is not None:
            # Preferência para sessão que engloba ev_dt ou mais próxima de ev_dt
            for ab_dt, fe_dt, s in cands:
                low_bound = (ab_dt - datetime.timedelta(minutes=5)) if ab_dt else datetime.datetime.combine(target_date, datetime.time.min)
                high_bound = (fe_dt + datetime.timedelta(minutes=5)) if fe_dt else datetime.datetime.combine(target_date, datetime.time.max)
                if low_bound <= ev_dt <= high_bound:
                    matched_sessao = s
                    break
        if matched_sessao is None:
            matched_sessao = cands[0][2]

    # 2. Resolve PDV, hora de abertura e hora de fechamento
    ab_single = _load_abertura_single()
    fechamentos = _load_fechamentos()

    pdv_nome = ""
    abertura_dt = None
    fechamento_dt = None
    abertura_txt = "Não registrada"
    fechamento_txt = "Não fechado"
    caixa_status = "Sem abertura registrada"

    if matched_sessao is not None:
        pdv_nome = str(matched_sessao.get("pdv") or "PDV - Teste 1")
        abertura_dt = _parse_dt_flex(matched_sessao.get("abertura_iso") or f"{matched_sessao.get('data_abertura', '')} {matched_sessao.get('hora_abertura', '')}")
        fechamento_dt = _parse_dt_flex(matched_sessao.get("fechamento_iso") or f"{matched_sessao.get('data_fechamento', '')} {matched_sessao.get('hora_fechamento', '')}")
        if abertura_dt:
            abertura_txt = abertura_dt.strftime("%d/%m/%Y às %H:%M:%S")
        if fechamento_dt:
            fechamento_txt = fechamento_dt.strftime("%d/%m/%Y às %H:%M:%S")
            caixa_status = "Fechado"
        elif matched_sessao.get("status") == "Aberto":
            fechamento_txt = "Caixa ainda aberto"
            caixa_status = "Aberto"
    else:
        # Reconstrói a partir de abertura_caixa.json e fechamento_caixa.json do mesmo dia
        ab_dt_single = _parse_dt_flex(f"{ab_single.get('data', '')} {ab_single.get('hora', '')}")
        if ab_dt_single and ab_dt_single.date() == target_date:
            abertura_dt = ab_dt_single
            abertura_txt = abertura_dt.strftime("%d/%m/%Y às %H:%M:%S")
            pdv_nome = str(ab_single.get("caixa") or "PDV - Teste 1")
            caixa_status = "Aberto" if ab_single.get("status") == "aberto" else "Registrado"

        day_fechs = []
        for f_rec in fechamentos:
            fdt = _parse_dt_flex(f"{f_rec.get('data', '')} {f_rec.get('hora', '')}")
            if fdt and fdt.date() == target_date:
                day_fechs.append((fdt, f_rec))
        if day_fechs:
            day_fechs.sort(key=lambda item: item[0])
            # Se houver abertura, pega o fechamento após a abertura; senão o último do dia
            chosen = None
            if abertura_dt is not None:
                for fdt, frec in day_fechs:
                    if fdt >= abertura_dt:
                        chosen = (fdt, frec)
                        break
            if chosen is None:
                chosen = day_fechs[-1]
            fechamento_dt, f_rec = chosen
            fechamento_txt = fechamento_dt.strftime("%d/%m/%Y às %H:%M:%S")
            if not pdv_nome:
                pdv_nome = str(f_rec.get("caixa") or "PDV - Teste 1")
            caixa_status = "Fechado"
        elif caixa_status == "Aberto":
            fechamento_txt = "Caixa ainda aberto"

    if not pdv_nome:
        pdv_nome = str(ab_single.get("caixa") or "PDV - Teste 1")

    # 3. Calcula vendas e cancelamentos no turno (janela abertura..fechamento ou no dia da sessão)
    win_start = datetime.datetime.combine(target_date, datetime.time.min)
    win_end = datetime.datetime.combine(target_date, datetime.time.max)
    if abertura_dt and fechamento_dt and fechamento_dt >= abertura_dt:
        # Vendas são gravadas com precisão de minuto (HH:MM), então ajusta janela para o minuto cheio
        win_start = abertura_dt.replace(second=0, microsecond=0)
        win_end = fechamento_dt.replace(second=59, microsecond=999999)
    elif abertura_dt:
        win_start = abertura_dt.replace(second=0, microsecond=0)

    all_vendas = load_vendas() or []
    vendas_turno = []
    for v in all_vendas:
        if not isinstance(v, dict) or is_orcamento_record(v):
            continue
        vdt = _parse_dt_flex(v.get("data_hora", ""))
        if vdt is None:
            continue
        if win_start <= vdt <= win_end:
            vendas_turno.append((vdt, v))

    # Se usou abertura_dt estrita e ainda não houve vendas após abertura, mas houve vendas na data,
    # mantém exatidão do turno se existir fechamento fechado no dia; caso contrário apenas as da janela.
    vendas_turno.sort(key=lambda item: item[0], reverse=True)

    total_vendido = 0.0
    qtd_vendidas = 0
    total_cancelado = 0.0
    qtd_canceladas = 0
    por_forma: dict[str, float] = {}
    rows_out = []

    for vdt, v in vendas_turno:
        val = float(v.get("valor") or 0.0)
        is_canc = bool(v.get("cancelada")) or ("cancelad" in str(v.get("status") or "").lower())
        pags = [p for p in (v.get("pagamentos") or []) if isinstance(p, dict)]
        forma_lbl = " + ".join(str(p.get("forma") or "Outros") for p in pags) if pags else "—"

        if is_canc:
            total_cancelado += val
            qtd_canceladas += 1
        else:
            total_vendido += val
            qtd_vendidas += 1
            if pags:
                for p in pags:
                    fn = str(p.get("forma") or "Outros").strip()
                    por_forma[fn] = round(por_forma.get(fn, 0.0) + float(p.get("valor") or 0.0), 2)
            else:
                por_forma["Outros"] = round(por_forma.get("Outros", 0.0) + val, 2)

        rows_out.append({
            "numero": v.get("numero", ""),
            "codigo": v.get("codigo", ""),
            "hora": vdt.strftime("%H:%M"),
            "data_hora": v.get("data_hora", ""),
            "cliente": str(v.get("cliente") or "Consumidor Final - Padrão"),
            "vendedor": str(v.get("vendedor") or "—"),
            "forma": forma_lbl,
            "valor": round(val, 2),
            "status": "Cancelada" if is_canc else "Concluída",
            "cancelada": is_canc,
        })

    return {
        "usuario": usuario_alvo or str((matched_sessao or {}).get("usuario") or ab_single.get("usuario") or "—"),
        "perfil": str(ev.get("perfil") or "Operador"),
        "pdv": pdv_nome,
        "data_ref": target_date.strftime("%d/%m/%Y"),
        "status_caixa": caixa_status,
        "hora_abertura_txt": abertura_txt,
        "hora_fechamento_txt": fechamento_txt,
        "hora_abertura_curta": abertura_dt.strftime("%H:%M:%S") if abertura_dt else "—",
        "hora_fechamento_curta": (
            fechamento_dt.strftime("%H:%M:%S")
            if fechamento_dt
            else ("Em aberto" if caixa_status == "Aberto" else "—")
        ),
        "total_vendido": round(total_vendido, 2),
        "qtd_vendidas": qtd_vendidas,
        "total_cancelado": round(total_cancelado, 2),
        "qtd_canceladas": qtd_canceladas,
        "por_forma": por_forma,
        "vendas": rows_out,
    }
