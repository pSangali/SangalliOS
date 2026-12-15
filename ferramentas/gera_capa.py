# -*- coding: utf-8 -*-
"""Gera docs/imagens/capa.png (imagem do topo do README) a partir das capturas da tela."""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
IMG = os.path.join(RAIZ, "docs", "imagens")
FONTES = os.path.join(RAIZ, "placa", "usr", "local", "share", "lsa", "fontes")
W, H = 1600, 760


def fonte(nome, tam):
    return ImageFont.truetype(os.path.join(FONTES, nome), tam)


def degrade(w, h, c1, c2):
    g = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(g)
    for y in range(h):
        t = y / (h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(c1, c2)))
    return g


def tela(nome, esc, raio=18, borda=22):
    """Captura com moldura escura arredondada, como a placa."""
    s = Image.open(os.path.join(IMG, nome)).convert("RGB")
    s = s.resize((s.width * esc // 2, s.height * esc // 2), Image.LANCZOS)
    w, h = s.width + 2 * borda, s.height + 2 * borda
    m = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(m)
    d.rounded_rectangle((0, 0, w - 1, h - 1), raio + borda // 2, fill=(14, 16, 20, 255), outline=(60, 66, 80, 255), width=2)
    mask = Image.new("L", s.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, s.width - 1, s.height - 1), raio // 2, fill=255)
    m.paste(s, (borda, borda), mask)
    return m


def cola(base, img, xy, sombra=30):
    sh = Image.new("RGBA", (img.width + 2 * sombra, img.height + 2 * sombra), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((sombra, sombra + 12, sombra + img.width, sombra + img.height + 12), 30,
                                         fill=(0, 0, 0, 150))
    sh = sh.filter(ImageFilter.GaussianBlur(sombra // 2))
    base.alpha_composite(sh, (xy[0] - sombra, xy[1] - sombra))
    base.alpha_composite(img, xy)


def main():
    base = degrade(W, H, (24, 22, 44), (12, 14, 20)).convert("RGBA")
    # brilho roxo atras da tela principal
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((700, 60, 1560, 720), fill=(150, 110, 255, 70))
    base.alpha_composite(glow.filter(ImageFilter.GaussianBlur(120)))

    principal = tela("inicio-1.png", 3)               # 720 x 408 + moldura
    cola(base, principal, (W - principal.width - 70, 90))
    menor1 = tela("app-spotify.png", 2, borda=14)
    menor2 = tela("inicio-3.png", 2, borda=14)
    cola(base, menor1, (70, H - menor1.height - 60))
    cola(base, menor2, (70 + menor1.width + 30, H - menor2.height - 60))

    logo = Image.open(os.path.join(RAIZ, "pc", "icones", "sangallios-icone-1024.png")).convert("RGBA").resize((96, 96), Image.LANCZOS)
    base.alpha_composite(logo, (76, 70))
    d = ImageDraw.Draw(base)
    f_tit = fonte("Inter-Bold.ttf", 76)
    d.text((190, 66), "Sangalli", font=f_tit, fill=(245, 246, 250))
    d.text((190 + d.textlength("Sangalli", font=f_tit), 66), "OS", font=f_tit, fill=(170, 120, 255))
    f_sub = fonte("Inter-Medium.ttf", 30)
    d.text((80, 200), "Um painel de mesa para a", font=f_sub, fill=(200, 206, 220))
    d.text((80, 240), "FriendlyARM Mini6410", font=fonte("Inter-Bold.ttf", 30), fill=(170, 120, 255))
    f_p = fonte("Inter-Regular.ttf", 22)
    d.text((80, 296), "Debian no cartão SD  ·  tela 480x272 de toque", font=f_p, fill=(150, 158, 175))
    base.convert("RGB").save(os.path.join(IMG, "capa.png"), optimize=True)
    print("ok")


if __name__ == "__main__":
    main()
