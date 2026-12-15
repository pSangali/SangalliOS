"""Gera o icone do SangalliOS em 1024x1024 (circulo verde com "S" escuro e o cursor "_").
Proporcoes medidas na logo da placa (40 px): circulo cheio, "S" de x 10,5 a 25 e y 7,5 a 31,
cursor de x 26 a 31 e y 28,5 a 32."""
import sys
from PIL import Image, ImageDraw, ImageFont

PASTA = sys.argv[1]           # onde estao as fontes
SAIDA = sys.argv[2]           # pasta de saida
VERDE = (47, 212, 139, 255)   # Verde Sangalli #2FD48B
GRAFITE = (11, 15, 20, 255)   # Grafite #0B0F14
K = 4                         # desenha em 4x e reduz (bordas lisas)


import math

# "S" de traco uniforme com pontas redondas: dois arcos empilhados (medidas na logo de 40 px)
S_X, S_CIMA, S_BAIXO = 18.5, 14.0, 25.3     # centros dos dois arcos
S_RX, S_RY = 5.5, 5.65                      # raios (o S e um pouco mais alto que largo)
S_TRACO = 4.3                               # espessura do traco
S_PONTA = 23.0                              # angulo das pontas (graus)
CURSOR = (26.4, 29.9, 31.3, 32.2)           # "_" (x0, y0, x1, y1)


def pontos_s(u):
    pts = []
    n = 80
    a0, a1 = math.radians(-S_PONTA), math.radians(-270)          # arco de cima: ponta -> meio
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        pts.append(((S_X + S_RX * math.cos(a)) * u, (S_CIMA + S_RY * math.sin(a)) * u))
    a0, a1 = math.radians(-90), math.radians(180 - S_PONTA)      # arco de baixo: meio -> ponta
    for i in range(1, n + 1):
        a = a0 + (a1 - a0) * i / n
        pts.append(((S_X + S_RX * math.cos(a)) * u, (S_BAIXO + S_RY * math.sin(a)) * u))
    return pts


def marca(lado):
    """Simbolo (circulo + S + cursor) num quadrado transparente de 'lado' px."""
    L = lado * K
    u = L / 40.0                                       # 1 px da logo original
    im = Image.new("RGBA", (L, L), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((0, 0, L - 1, L - 1), fill=VERDE)
    # traco: circulos carimbados bem juntos ao longo do caminho (borda lisa, pontas redondas)
    r = S_TRACO * u / 2
    pts = pontos_s(u)
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        passos = max(1, int(math.hypot(xb - xa, yb - ya) / (u * 0.05)))
        for i in range(passos + 1):
            x, y = xa + (xb - xa) * i / passos, ya + (yb - ya) * i / passos
            d.ellipse((x - r, y - r, x + r, y + r), fill=GRAFITE)
    x0, y0, x1, y1 = [int(round(c * u)) for c in CURSOR]
    d.rounded_rectangle((x0, y0, x1, y1), radius=int(0.9 * u), fill=GRAFITE)
    return im.resize((lado, lado), Image.LANCZOS)


# 1) so o simbolo, fundo transparente (circulo ocupa o quadrado todo)
marca(1024).save(SAIDA + "/sangallios-icone-1024.png")

# 2) simbolo sobre fundo grafite (para lojas/sistemas que nao aceitam transparencia)
fundo = Image.new("RGBA", (1024, 1024), GRAFITE)
m = marca(820)
fundo.alpha_composite(m, (102, 102))
fundo.save(SAIDA + "/sangallios-icone-1024-fundo-escuro.png")
print("ok")
