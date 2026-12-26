"""
PDV - Ponto de Venda
Componente compartilhado: Popup 'Detalhes do Pedido'
Usado por Histórico do Cliente e Últimas Vendas, garantindo visual idêntico,
ClearType nativo (sem LWA_COLORKEY), cards financeiros, forma de pagamento e itens.
"""

import ctypes
import datetime
import sys
import tkinter as tk

from data.clientes_credito_db import _is_venda_a_prazo, _parse_dt, get_pedidos_cliente
from pages.area_admin import (
    _C,
    _CrispText,
    _PillButton,
    _ThinScrollbar,
    _bring_window_front,
    _get_font,
    _hex_to_rgba,
    _make_box_img,
    _make_close_icon,
    _set_win32_owner,
)


def _fmt_brl(val: float) -> str:
    try:
        v = float(val or 0.0)
    except Exception:
        v = 0.0
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def build_pedido_from_venda(venda: dict) -> tuple[dict, str]:
    """Converte um registro de venda (Últimas Vendas) no formato padrão de 'Detalhes do Pedido'."""
    cliente_nome = str(venda.get("cliente") or "Consumidor Final - Padrão").strip() or "Consumidor Final - Padrão"
    raw_st = str(venda.get("status") or "").strip().lower()
    is_cancelada = bool(venda.get("cancelada") or raw_st in ("cancelada", "cancelado"))
    is_orcamento = bool(
        venda.get("orcamento")
        or raw_st in ("orçamento", "orcamento")
        or any(
            str(pg.get("forma") or "").strip().lower() in ("orçamento", "orcamento")
            for pg in (venda.get("pagamentos") or [])
        )
    )
    num = venda.get("numero")
    cod = str(venda.get("codigo") or "")

    if not is_cancelada and not is_orcamento and _is_venda_a_prazo(venda) > 0.005:
        try:
            pedidos, _ = get_pedidos_cliente(venda.get("cliente_id"), cliente_nome)
            for p in pedidos:
                if (cod and p.get("codigo") == cod) or (num not in (None, "") and str(p.get("numero")) == str(num)):
                    return p, cliente_nome
        except Exception:
            pass

    val_total = round(max(0.0, float(venda.get("valor") or 0.0)), 2)
    v_prazo = min(val_total, _is_venda_a_prazo(venda)) if val_total > 0 else 0.0
    pago_avista = max(0.0, round(val_total - v_prazo, 2))
    dt = _parse_dt(venda.get("data_hora", ""))

    if num not in (None, ""):
        try:
            num_str = f"#{int(num):05d}"
        except Exception:
            num_str = f"#{num}"
    elif cod:
        num_str = f"#{cod[-5:]}"
    else:
        num_str = "#00000"

    if is_cancelada:
        status_str = "Cancelada"
        valor_pago = 0.0
        saldo_rest = 0.0
    elif is_orcamento:
        status_str = "Orçamento"
        valor_pago = 0.0
        saldo_rest = 0.0
    else:
        valor_pago = pago_avista
        saldo_rest = v_prazo
        status_str = "Pago" if saldo_rest <= 0.005 else "Em Aberto"

    pedido = {
        "numero": num,
        "numero_fmt": num_str,
        "codigo": cod,
        "data_hora": str(venda.get("data_hora") or ""),
        "data_fmt": dt.strftime("%d/%m/%Y") if dt else str(venda.get("data_hora") or "—")[:10],
        "_dt": dt or datetime.datetime.min,
        "valor_pedido": val_total,
        "valor_pago": valor_pago,
        "saldo_restante": saldo_rest,
        "status": status_str,
        "pagamentos_venda": list(venda.get("pagamentos") or []),
        "pagamentos_vinculados": [],
        "itens": list(venda.get("itens") or []),
        "vendedor": str(venda.get("vendedor") or "—"),
    }
    return pedido, cliente_nome


def show_pedido_detalhes_modal(
    overlay_host,
    pedido: dict,
    cliente_nome: str = "Cliente",
    app=None,
    on_close_fn=None,
):
    """Exibe popup arredondado nítido de 'Detalhes do Pedido' com resumo, pagamento e itens."""
    top = overlay_host.winfo_toplevel()
    top.update_idletasks()
    rx, ry, rw, rh = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

    itens = list(pedido.get("itens") or [])
    n_itens = len(itens)
    # Múltiplo exato de 58px por linha quando há itens para não cortar linha pela metade
    list_h = 84 if n_itens == 0 else min(232, max(64, min(n_itens, 4) * 58))
    mw = min(560, max(500, rw - 80))
    mh = min(560, 336 + list_h)

    scrim = tk.Toplevel(top)
    scrim.overrideredirect(True)
    scrim.configure(bg="#000000")
    try:
        scrim.attributes("-alpha", 0.38)
    except Exception:
        pass
    scrim.geometry(f"{rw}x{rh}+{rx}+{ry}")
    _set_win32_owner(scrim, top)

    dlg = tk.Toplevel(top)
    dlg.overrideredirect(True)
    dlg.configure(bg="#FFFFFF")
    mx = rx + (rw - mw) // 2
    my = ry + (rh - mh) // 2
    dlg.geometry(f"{mw}x{mh}+{mx}+{my}")
    _set_win32_owner(dlg, top)
    try:
        if sys.platform == "win32":
            dlg.update_idletasks()
            u32 = ctypes.windll.user32
            dwm = ctypes.windll.dwmapi
            hwnd = u32.GetParent(dlg.winfo_id()) or dlg.winfo_id()
            dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)
    except Exception:
        pass
    scrim.lift(top)
    dlg.lift(scrim)
    dlg.focus_force()

    overlay_host._active_scrim = scrim
    overlay_host._active_modal = dlg

    def _close(_=None):
        if callable(on_close_fn):
            on_close_fn()
        else:
            for attr in ("_active_modal", "_active_scrim"):
                w = getattr(overlay_host, attr, None)
                setattr(overlay_host, attr, None)
                if w is not None:
                    try:
                        w.destroy()
                    except Exception:
                        pass
        _bring_window_front(top)

    def _on_dlg_click(_=None):
        try:
            had_focus = top.focus_displayof() is not None
            if not had_focus:
                top.lift()
                if scrim.winfo_exists():
                    scrim.lift(top)
                    dlg.lift(scrim)
                else:
                    dlg.lift(top)
                _bring_window_front(dlg)
        except Exception:
            pass

    scrim.bind("<Button-1>", _close)
    dlg.bind("<Escape>", _close)
    dlg.bind("<Button-1>", _on_dlg_click, add="+")

    border = tk.Frame(dlg, bg="#CBD5E1")
    border.pack(fill="both", expand=True)
    wrap = tk.Frame(border, bg="#FFFFFF", bd=0)
    wrap.pack(fill="both", expand=True, padx=1, pady=1)

    inner_w = mw - 46

    # ── Cabeçalho ──
    hdr = tk.Frame(wrap, bg="#FFFFFF")
    hdr.pack(fill="x", padx=22, pady=(18, 12))
    hdr_l = tk.Frame(hdr, bg="#FFFFFF")
    hdr_l.pack(side="left", fill="x", expand=True)
    titulo_doc = "Orçamento" if pedido.get("status") == "Orçamento" else "Pedido"
    _CrispText(
        hdr_l,
        text=f"Detalhes do {titulo_doc} {pedido['numero_fmt']}",
        font=_get_font(14, "semibold"),
        fg=_C["primary"],
        bg="#FFFFFF",
    ).pack(anchor="w")
    _CrispText(
        hdr_l,
        text=f"{cliente_nome or 'Cliente'} • Data: {pedido['data_fmt']} • Status: {pedido['status']}",
        font=_get_font(9.5),
        fg="#475569",
        bg="#FFFFFF",
    ).pack(anchor="w", pady=(3, 0))

    btn_x = tk.Canvas(hdr, width=32, height=32, bg="#FFFFFF", bd=0, highlightthickness=0, cursor="hand2")
    btn_x.pack(side="right", anchor="n")
    bx_n = _make_box_img(32, 32, 8, (255, 255, 255, 255), (203, 213, 225, 255), border_px=1.1, master=btn_x)
    bx_h = _make_box_img(32, 32, 8, _hex_to_rgba("#F1F5F9"), _hex_to_rgba(_C["primary"]), border_px=1.1, master=btn_x)
    ix_n = _make_close_icon((10, 10), color=(100, 116, 139, 255), master=btn_x)
    ix_h = _make_close_icon((10, 10), color=_hex_to_rgba(_C["primary"]), master=btn_x)
    btn_x._refs = (bx_n, bx_h, ix_n, ix_h)

    def _draw_x(hov: bool):
        btn_x.delete("all")
        btn_x.create_image(0, 0, image=bx_h if hov else bx_n, anchor="nw")
        btn_x.create_image(16, 16, image=ix_h if hov else ix_n, anchor="center")

    _draw_x(False)
    btn_x.bind("<Enter>", lambda _e: _draw_x(True))
    btn_x.bind("<Leave>", lambda _e: _draw_x(False))
    btn_x.bind("<Button-1>", _close)

    tk.Frame(wrap, bg="#E2E8F0", height=1).pack(fill="x", padx=22)

    # ── 3 Cards de Resumo (Valor do Pedido | Valor Pago | Saldo Restante) ──
    cards_row = tk.Frame(wrap, bg="#FFFFFF")
    cards_row.pack(fill="x", padx=22, pady=(14, 12))
    cards_row.columnconfigure((0, 1, 2), weight=1, uniform="det_kpi")
    card_specs = [
        ("Valor do Pedido", _fmt_brl(pedido["valor_pedido"])),
        ("Valor Pago", _fmt_brl(pedido["valor_pago"])),
        ("Saldo Restante", _fmt_brl(pedido["saldo_restante"])),
    ]
    for idx_c, (lbl_c, val_c) in enumerate(card_specs):
        ccv = tk.Canvas(cards_row, height=68, bg="#FFFFFF", bd=0, highlightthickness=0)
        ccv.grid(row=0, column=idx_c, sticky="ew", padx=(0 if idx_c == 0 else 5, 0 if idx_c == 2 else 5))

        def _draw_kpi_card(ev=None, c=ccv, lc=lbl_c, vc=val_c):
            cw_k = int((ev.width if ev else c.winfo_width()) or 162)
            if cw_k < 80:
                cw_k = 162
            c.delete("all")
            c_img = _make_box_img(cw_k, 68, 10, (248, 250, 252, 255), (203, 213, 225, 255), border_px=1.1, master=c)
            c._bg_ref = c_img
            c.create_image(0, 0, image=c_img, anchor="nw")
            c.create_text(14, 22, text=lc, font=_get_font(9.5), fill="#475569", anchor="w")
            c.create_text(14, 46, text=vc, font=_get_font(13, "bold"), fill=_C["primary"], anchor="w")

        _draw_kpi_card()
        ccv.bind("<Configure>", _draw_kpi_card)

    # ── Card Forma de Pagamento ──
    formas_list = []
    for pv in pedido.get("pagamentos_venda") or []:
        fs = str(pv.get("forma") or "").strip()
        fl = fs.lower()
        if fs and "prazo" not in fl and "fiado" not in fl and "credi" not in fl:
            formas_list.append(fs)
    for lp in pedido.get("pagamentos_vinculados") or []:
        fs = str(lp.get("forma") or "").strip()
        if fs:
            formas_list.append(fs)
    formas_uniq = list(dict.fromkeys(formas_list))
    if formas_uniq:
        forma_txt = ", ".join(formas_uniq)
    elif float(pedido.get("valor_pago") or 0.0) > 0.005:
        forma_txt = "Crédito / Abatido"
    elif pedido.get("status") == "Cancelada":
        forma_txt = "Venda cancelada"
    else:
        forma_txt = "Sem pagamento registrado"

    pay_cv = tk.Canvas(wrap, height=44, bg="#FFFFFF", bd=0, highlightthickness=0)
    pay_cv.pack(fill="x", padx=22, pady=(0, 14))

    def _draw_pay_card(ev=None):
        pw_c = int((ev.width if ev else pay_cv.winfo_width()) or inner_w)
        if pw_c < 180:
            pw_c = inner_w
        pay_cv.delete("all")
        p_img = _make_box_img(pw_c, 44, 10, (248, 250, 252, 255), (203, 213, 225, 255), border_px=1.1, master=pay_cv)
        pay_cv._bg_ref = p_img
        pay_cv.create_image(0, 0, image=p_img, anchor="nw")
        pay_cv.create_text(14, 22, text="Forma de Pagamento", font=_get_font(9.5), fill="#475569", anchor="w")
        pay_cv.create_text(pw_c - 14, 22, text=forma_txt, font=_get_font(9.5, "semibold"), fill=_C["primary"], anchor="e")

    _draw_pay_card()
    pay_cv.bind("<Configure>", _draw_pay_card)

    # ── Itens do Pedido ──
    _CrispText(wrap, text="Itens do Pedido", font=_get_font(9.5, "semibold"), fg="#475569", bg="#FFFFFF").pack(
        anchor="w", padx=22, pady=(0, 6),
    )
    tk.Frame(wrap, bg="#E2E8F0", height=1).pack(fill="x", padx=22)

    itens_wrap = tk.Frame(wrap, bg="#FFFFFF", height=list_h)
    itens_wrap.pack(fill="both", expand=True, padx=22)
    itens_wrap.pack_propagate(False)

    if not itens:
        _CrispText(
            itens_wrap,
            text="Sem lista detalhada de itens registrada nesta venda.",
            font=_get_font(9.5), fg="#475569", bg="#FFFFFF",
        ).pack(expand=True, pady=20)
    else:
        cv = tk.Canvas(itens_wrap, bg="#FFFFFF", bd=0, highlightthickness=0)
        sb = _ThinScrollbar(itens_wrap, command=cv.yview, bg="#FFFFFF", width=8)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(cv, bg="#FFFFFF")
        win_id = cv.create_window((0, 0), window=inner, anchor="nw")

        def _sync_it_scroll(_=None):
            cv.update_idletasks()
            cv.configure(scrollregion=cv.bbox("all"))
            bbox = cv.bbox("all")
            need = bool(bbox and bbox[3] > max(60, cv.winfo_height()))
            if need and not sb.winfo_ismapped():
                sb.pack(side="right", fill="y", padx=(4, 0))
            elif not need and sb.winfo_ismapped():
                sb.pack_forget()

        cv.bind("<Configure>", lambda e: (cv.itemconfig(win_id, width=e.width), _sync_it_scroll()))
        inner.bind("<Configure>", _sync_it_scroll)

        def _on_it_mw(e):
            if cv.yview() != (0.0, 1.0):
                cv.yview_scroll(-1 * int(e.delta / 120), "units")

        cv.bind("<MouseWheel>", _on_it_mw)

        for it in itens:
            rc = tk.Canvas(inner, height=58, bg="#FFFFFF", bd=0, highlightthickness=0)
            rc.pack(fill="x")
            item_d = it

            def _draw_it(ev=None, canvas=rc, d_it=item_d):
                rw_i = int((ev.width if ev else canvas.winfo_width()) or inner_w)
                if rw_i < 160:
                    rw_i = inner_w
                canvas.delete("all")
                qtd = float(d_it.get("quantidade") or 1.0)
                qtd_s = f"{int(qtd)}" if qtd.is_integer() else f"{qtd:.2f}".replace(".", ",")
                tot_it = float(d_it.get("total", d_it.get("preco", 0.0)) or 0.0)
                unit_p = float(d_it.get("preco") or (tot_it / qtd if qtd > 0 else 0.0))
                nome_p = str(d_it.get("nome") or "Item")
                canvas.create_text(0, 20, text=nome_p, font=_get_font(10.5, "semibold"), fill=_C["primary"], anchor="w")
                canvas.create_text(0, 41, text=f"{qtd_s}x {_fmt_brl(unit_p)}", font=_get_font(9.5), fill="#475569", anchor="w")
                canvas.create_text(rw_i - 2, 30, text=_fmt_brl(tot_it), font=_get_font(10.5, "bold"), fill=_C["primary"], anchor="e")
                canvas.create_line(0, 57, rw_i, 57, fill="#E2E8F0")

            _draw_it()
            rc.bind("<Configure>", _draw_it)
            rc.bind("<MouseWheel>", _on_it_mw)
        inner.after_idle(_sync_it_scroll)

    # ── Ações inferiores à direita: Fechar + Imprimir Nota ──
    acts = tk.Frame(wrap, bg="#FFFFFF")
    acts.pack(fill="x", padx=22, pady=(12, 16))

    def _imprimir_nota():
        from components.notas_cupom import build_nota_from_venda, show_nota_preview_modal
        payload_nota = {**dict(pedido or {}), "cliente": cliente_nome}
        tipo_nota, dados_nota = build_nota_from_venda(payload_nota)
        _close()
        show_nota_preview_modal(overlay_host, tipo_nota, dados_nota, app=app)

    btn_imp = _PillButton(
        acts,
        text="Imprimir Nota",
        font=_get_font(9.5, "semibold"),
        fg="#FFFFFF",
        bg_hex=_C["primary"],
        hover_hex=_C["primary_hover"],
        parent_bg="#FFFFFF",
        radius=9,
        height=36,
        padx=18,
        command=_imprimir_nota,
    )
    btn_imp.pack(side="right")

    btn_fec = _PillButton(
        acts,
        text="Fechar",
        font=_get_font(9.5, "semibold"),
        fg="#1E293B",
        bg_hex="#FFFFFF",
        hover_hex=_C["hover"],
        parent_bg="#FFFFFF",
        border_hex="#CBD5E1",
        radius=9,
        height=36,
        padx=16,
        command=_close,
    )
    btn_fec.pack(side="right", padx=(0, 10))

    dlg._btn_fechar = btn_fec
    dlg._btn_imprimir = btn_imp
    dlg._forma_txt = forma_txt
    dlg._close_fn = _close
    return dlg
