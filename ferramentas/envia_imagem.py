# -*- coding: utf-8 -*-
"""Roda NA placa: serve a imagem crua para o PC pela rede, sem criptografia (bem mais
rapido que scp no ARM11). Use pelo cabo de rede, so dentro de casa.

    python envia_imagem.py /root/imagem/sangallios-sd.img [porta]

No PC:  python recebe_imagem.py IP_DA_PLACA sangallios-sd.img.gz [porta]
"""
from __future__ import print_function

import os
import socket
import sys
import time

arq = sys.argv[1]
porta = int(sys.argv[2]) if len(sys.argv) > 2 else 9000
tam = os.path.getsize(arq)
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", porta))
s.listen(1)
print("esperando o PC na porta %d (%d MB)..." % (porta, tam >> 20))
sys.stdout.flush()
c, quem = s.accept()
print("enviando para", quem[0])
c.sendall(str(tam).encode("ascii").ljust(32))
t0 = time.time()
with open(arq, "rb") as f:
    while True:
        b = f.read(1 << 20)
        if not b:
            break
        c.sendall(b)
c.close()
print("pronto: %.1f MB/s" % (tam / 1048576.0 / (time.time() - t0)))
