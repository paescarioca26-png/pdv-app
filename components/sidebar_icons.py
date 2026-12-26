"""
PDV - Ponto de Venda
Gerador e garantidor de ícones PNG em alta definição para o menu lateral estilo ConnectPlug (Pães Carioca)
v6 - Ícones submenu aperfeiçoados: Sangria ($-slash elegante), Reforço ($ nítido com haste contínua), Histórico (relógio 360° perfeito)
"""

import os
import math
from PIL import Image, ImageDraw, ImageFont


def ensure_sidebar_icons(icons_dir: str, force: bool = False):
    """Garante que todos os ícones PNG e logos existam em alta definição."""
    os.makedirs(icons_dir, exist_ok=True)
    assets_dir = os.path.dirname(icons_dir)

    marker = os.path.join(icons_dir, ".v8_cplug_menu")
    if not force and os.path.exists(marker):
        return
    # Remove marcador antigo para forçar regeneração
    old_markers = [".v3_cplug_menu", ".v4_cplug_menu", ".v5_cplug_menu", ".v6_cplug_menu", ".v7_cplug_menu"]
    for om in old_markers:
        op = os.path.join(icons_dir, om)
        if os.path.exists(op):
            try:
                os.remove(op)
            except Exception:
                pass

    palette = {
        "default": (100, 116, 139, 255),  # #64748B Slate Gray
        "hover":   (11, 27, 51, 255),      # #0B1B33 Azul Marinho Oficial Pães Carioca
        "active":  (255, 255, 255, 255),  # #FFFFFF Pure White
    }

    for cname, color in palette.items():
        # 1. Início: 4 quadrados / Grid 2x2
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        s = 34
        gap = 14
        x0, y0 = 23, 23
        for r in range(2):
            for c in range(2):
                bx = x0 + c * (s + gap)
                by = y0 + r * (s + gap)
                d.rounded_rectangle([bx, by, bx + s, by + s], radius=5, fill=color)
        im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"home_{cname}.png"))

        # 2. Balcão: Carrinho de compras
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.line([(20, 28), (36, 28), (50, 76), (102, 76)], fill=color, width=9, joint="curve")
        d.line([(38, 42), (110, 42), (102, 76)], fill=color, width=9, joint="curve")
        d.ellipse([46, 88, 64, 106], fill=color)
        d.ellipse([88, 88, 106, 106], fill=color)
        im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"balcao_{cname}.png"))

        # 3. Delivery: Moto / Scooter
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse([20, 74, 48, 102], outline=color, width=8)
        d.ellipse([80, 74, 108, 102], outline=color, width=8)
        d.line([(34, 88), (64, 88), (76, 56), (94, 56)], fill=color, width=8, joint="curve")
        d.line([(64, 88), (64, 56), (42, 56)], fill=color, width=8)
        d.line([(94, 88), (94, 50)], fill=color, width=8)
        im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"delivery_{cname}.png"))

        # 4. Últimas vendas: Lista com marcadores
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for y in [34, 64, 94]:
            d.rectangle([22, y - 4, 34, y + 4], fill=color)
            d.line([(44, y), (106, y)], fill=color, width=8)
        im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"ultimas_vendas_{cname}.png"))

        # 5. Pedidos delivery: Moto com baú de entrega
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse([20, 74, 48, 102], outline=color, width=8)
        d.ellipse([80, 74, 108, 102], outline=color, width=8)
        d.rounded_rectangle([22, 38, 54, 70], radius=4, outline=color, width=7)
        d.line([(34, 88), (94, 88), (86, 52)], fill=color, width=8, joint="curve")
        d.line([(86, 52), (96, 52)], fill=color, width=8)
        im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"pedidos_delivery_{cname}.png"))

        # 6. Gaveta: Carteira / Wallet usando a cor do estado (igual aos outros ícones)
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        # Corpo da carteira
        d.rounded_rectangle([14, 26, 114, 102], radius=14, outline=color, width=8)
        # Linha divisória interna (abertura da carteira)
        d.line([(14, 48), (114, 48)], fill=color, width=7)
        # Bolso lateral direito
        d.rounded_rectangle([72, 48, 114, 86], radius=8, outline=color, width=7)
        # Ponto/moeda no bolso
        d.ellipse([87, 61, 99, 73], fill=color)
        im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"gaveta_{cname}.png"))

        # 7. Fechar caixa: Sair com seta para fora
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.line([(58, 26), (28, 26), (28, 102), (58, 102)], fill=color, width=8, joint="curve")
        d.line([(44, 64), (102, 64)], fill=color, width=8)
        d.line([(84, 46), (102, 64), (84, 82)], fill=color, width=8, joint="curve")
        im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"fechar_caixa_{cname}.png"))

        # 8. Configurações: Engrenagem
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        cx, cy, r_out, r_in = 64, 64, 38, 20
        for angle in range(0, 360, 45):
            rad = math.radians(angle)
            x1 = cx + (r_out - 6) * math.cos(rad)
            y1 = cy + (r_out - 6) * math.sin(rad)
            x2 = cx + (r_out + 10) * math.cos(rad)
            y2 = cy + (r_out + 10) * math.sin(rad)
            d.line([(x1, y1), (x2, y2)], fill=color, width=12)
        d.ellipse([cx - r_out, cy - r_out, cx + r_out, cy + r_out], outline=color, width=8)
        d.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], outline=color, width=8)
        im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"config_{cname}.png"))

        # 9. Sincronizar: Setas circulares
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.arc([26, 26, 102, 102], 40, 190, fill=color, width=8)
        d.arc([26, 26, 102, 102], 220, 10, fill=color, width=8)
        d.polygon([(92, 54), (108, 64), (104, 44)], fill=color)
        d.polygon([(36, 74), (20, 64), (24, 84)], fill=color)
        im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"sincronizar_{cname}.png"))

        # 10. Suporte: Headset
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.arc([28, 22, 100, 94], 180, 0, fill=color, width=8)
        d.rounded_rectangle([22, 54, 38, 86], radius=6, fill=color)
        d.rounded_rectangle([90, 54, 106, 86], radius=6, fill=color)
        d.arc([40, 50, 96, 106], 270, 0, fill=color, width=7)
        d.ellipse([40, 100, 50, 110], fill=color)
        im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"suporte_{cname}.png"))

        # 11. Atalhos: Teclado
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([20, 36, 108, 92], radius=8, outline=color, width=8)
        for x in [32, 50, 68, 86]:
            d.line([(x, 50), (x + 8, 50)], fill=color, width=5)
            d.line([(x, 62), (x + 8, 62)], fill=color, width=5)
        d.line([(44, 76), (82, 76)], fill=color, width=6)
        im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"atalhos_{cname}.png"))

        # 12. Área administrativa: Cadeado
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.arc([42, 22, 86, 68], 180, 0, fill=color, width=9)
        d.line([(42, 45), (42, 60)], fill=color, width=9)
        d.line([(86, 45), (86, 60)], fill=color, width=9)
        d.rounded_rectangle([28, 56, 100, 104], radius=8, fill=color)
        d.ellipse([58, 70, 70, 82], fill=(11, 27, 51, 255) if cname == "active" else (255, 255, 255, 255))
        d.polygon([(60, 78), (68, 78), (66, 92), (62, 92)], fill=(11, 27, 51, 255) if cname == "active" else (255, 255, 255, 255))
        im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"area_admin_{cname}.png"))

        # 13. Notificações: Sino vetorial suave (estilo Lucide/Material em supersampling 256px)
        im_b = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        db = ImageDraw.Draw(im_b)
        lw_b = 17
        cap_r = lw_b // 2

        def _stroke_smooth(pts):
            db.line(pts, fill=color, width=lw_b, joint="curve")
            for px, py in (pts[0], pts[-1]):
                db.ellipse([px - cap_r, py - cap_r, px + cap_r, py + cap_r], fill=color)

        # Pino / topo do sino
        _stroke_smooth([(128.0, 26.0), (128.0, 42.0)])

        # Cúpula + saia curvada contínua
        bell_pts = []
        # Lado esquerdo curvado para baixo (de y=174, x=48 até y=92, x=76)
        for i in range(18):
            t = i / 17.0
            # Bezier cúbica suave da base esquerda até o início da cúpula
            p0, p1, p2, p3 = (48.0, 174.0), (68.0, 152.0), (76.0, 126.0), (76.0, 94.0)
            mt = 1.0 - t
            bx = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
            by = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
            bell_pts.append((bx, by))
        # Arco superior da cúpula (180° -> 0°)
        for i in range(1, 29):
            ang = math.radians(180.0 - (180.0 * i / 28.0))
            bx = 128.0 + 52.0 * math.cos(ang)
            by = 94.0 - 52.0 * math.sin(ang)
            bell_pts.append((bx, by))
        # Lado direito curvado para baixo (espelhado)
        for i in range(1, 18):
            t = i / 17.0
            p0, p1, p2, p3 = (180.0, 94.0), (180.0, 126.0), (188.0, 152.0), (208.0, 174.0)
            mt = 1.0 - t
            bx = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
            by = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
            bell_pts.append((bx, by))
        _stroke_smooth(bell_pts)

        # Barra da base horizontal limpa
        _stroke_smooth([(44.0, 176.0), (212.0, 176.0)])

        # Badalo inferior suave
        clap_pts = []
        for i in range(21):
            ang = math.radians(160.0 - (140.0 * i / 20.0))
            cx_c = 128.0 + 24.0 * math.cos(ang)
            cy_c = 186.0 + 24.0 * math.sin(ang)
            clap_pts.append((cx_c, cy_c))
        _stroke_smooth(clap_pts)

        im_b.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, f"notificacoes_{cname}.png"))

    # ─── Ícones do Submenu Gaveta ────────────────────────────────────────────────
    # Cor slate-gray para os ícones do submenu (#64748B)
    sub_col = (100, 116, 139, 255)

    # Tenta carregar fonte com traço contínuo no $ (Arial Bold / Arial)
    _font_paths = [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    _dollar_font = None
    for _fp in _font_paths:
        if os.path.exists(_fp):
            try:
                _dollar_font = ImageFont.truetype(_fp, 98)
                break
            except Exception:
                pass

    def _draw_dollar_centered(draw_obj, size=128, color=(100, 116, 139, 255)):
        """Renderiza o símbolo $ perfeitamente centralizado e nítido com haste contínua."""
        if _dollar_font:
            bbox = draw_obj.textbbox((0, 0), "$", font=_dollar_font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            tx = (size - tw) // 2 - bbox[0]
            ty = (size - th) // 2 - bbox[1] - int(size * 0.02)
            draw_obj.text((tx, ty), "$", fill=color, font=_dollar_font)
        else:
            # Fallback vetorial limpo do $
            cx, cy = size // 2, size // 2
            lw = max(4, int(size * 0.08))
            draw_obj.line([(cx, int(size * 0.10)), (cx, int(size * 0.90))], fill=color, width=lw)
            draw_obj.arc([int(size * 0.24), int(size * 0.15), int(size * 0.76), int(size * 0.54)], 90, 270, fill=color, width=lw)
            draw_obj.arc([int(size * 0.24), int(size * 0.46), int(size * 0.76), int(size * 0.85)], 270, 90, fill=color, width=lw)

    # SUB 1: Sangria — Cifrão $ com barra diagonal atravessando (saída de caixa)
    im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    _draw_dollar_centered(d, size=128, color=sub_col)
    # Barra diagonal elegante e nítida cruzando do canto sup-dir ao inf-esq
    slash_w = max(4, int(128 * 0.075))
    d.line([(int(128 * 0.74), int(128 * 0.14)), (int(128 * 0.26), int(128 * 0.86))], fill=sub_col, width=slash_w)
    im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, "sub_sangria.png"))

    # SUB 2: Reforço — Cifrão $ puro (entrada de caixa)
    im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    _draw_dollar_centered(d, size=128, color=sub_col)
    im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, "sub_reforco.png"))

    # SUB 3: Histórico — Relógio perfeito (círculo 360° completo e ponteiros 12h e 3h)
    im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = int(128 * 0.08)
    line_w = max(4, int(128 * 0.08))
    # Círculo perfeito do relógio sem cortes
    d.ellipse([pad, pad, 128 - pad, 128 - pad], outline=sub_col, width=line_w)
    cx, cy = 128 // 2, 128 // 2
    # Ponteiro de minutos (12 horas - reto para cima)
    d.line([(cx, cy), (cx, int(128 * 0.22))], fill=sub_col, width=line_w)
    # Ponteiro de horas (3 horas - reto para a direita)
    d.line([(cx, cy), (int(128 * 0.74), cy)], fill=sub_col, width=line_w)
    # Ponto central de junção dos ponteiros
    dot_r = int(line_w * 0.7)
    d.ellipse([cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r], fill=sub_col)
    im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, "sub_historico.png"))

    # SUB GAVETA BLUE: Carteira azul ConnectPlug (Wallet)
    im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    wallet_col = (25, 118, 210, 255)  # #1976D2 azul ConnectPlug
    # Corpo principal da carteira
    d.rounded_rectangle([14, 28, 114, 100], radius=12, fill=wallet_col)
    # Aba superior (tampa da carteira)
    d.rounded_rectangle([14, 28, 80, 52], radius=8, fill=wallet_col)
    d.line([(14, 50), (114, 50)], fill=(255, 255, 255, 50), width=2)
    # Bolso lateral direito
    d.rounded_rectangle([78, 44, 116, 86], radius=8, fill=(18, 95, 175, 255))
    # Moeda/botão do bolso
    d.ellipse([90, 58, 106, 74], fill=(25, 118, 210, 255))
    d.ellipse([93, 61, 103, 71], fill=(255, 255, 255, 180))
    im.resize((48, 48), Image.Resampling.LANCZOS).save(os.path.join(icons_dir, "sub_gaveta_blue.png"))

    # ─── Logo 'P' vetorial limpo e ultra nítido em 36x36 ────────────────────────
    cyan = (0, 163, 224, 255)  # #00A3E0
    font_path_bold = os.path.join(assets_dir, "fonts", "Montserrat-Variable.ttf")

    im_p = Image.new("RGBA", (144, 144), (0, 0, 0, 0))
    dp = ImageDraw.Draw(im_p)
    dp.rounded_rectangle([8, 8, 136, 136], radius=32, fill=cyan)

    try:
        font_p = ImageFont.truetype(font_path_bold, 82)
    except Exception:
        font_p = ImageFont.load_default()

    bbox = dp.textbbox((0, 0), "P", font=font_p)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (144 - tw) // 2 - bbox[0]
    ty = (144 - th) // 2 - bbox[1]
    dp.text((tx, ty), "P", fill=(255, 255, 255, 255), font=font_p)

    res_p = im_p.resize((36, 36), Image.Resampling.LANCZOS)
    res_p.save(os.path.join(assets_dir, "logo_p_clean.png"))

    # Escreve arquivo marcador atualizado
    with open(marker, "w", encoding="utf-8") as f:
        f.write("v5_hd_submenu_icons_ok\n")
