# -*- coding: utf-8 -*-
"""Tira um print da tela da placa (framebuffer RGB565 480x272) e salva PNG no PC.

    python captura_tela.py 192.168.0.215 tela.png

Precisa do ssh do Windows (ja vem no Windows 10/11) e do Pillow (pip install pillow).
A placa precisa aceitar ssh root sem senha (padrao da imagem do SangalliOS).
"""
import subprocess
import sys

from PIL import Image

W, H = 480, 272
ip = sys.argv[1] if len(sys.argv) > 1 else "192.168.0.215"
saida = sys.argv[2] if len(sys.argv) > 2 else "tela.png"
dados = subprocess.run(["ssh", "root@" + ip, "head -c %d /dev/fb0" % (W * H * 2)],
                       capture_output=True, check=True).stdout
img = Image.frombytes("RGB", (W, H), dados[:W * H * 2], "raw", "BGR;16")
img.save(saida)
print("salvo", saida)
