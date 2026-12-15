# -*- coding: utf-8 -*-
"""Roda no PC: recebe a imagem crua da placa (envia_imagem.py) e ja grava comprimida.

    python recebe_imagem.py IP_DA_PLACA sangallios-sd.img.gz [porta]
"""
import gzip
import hashlib
import socket
import sys
import time

ip, saida = sys.argv[1], sys.argv[2]
porta = int(sys.argv[3]) if len(sys.argv) > 3 else 9000
c = socket.create_connection((ip, porta), timeout=60)
cab = b""
while len(cab) < 32:
    cab += c.recv(32 - len(cab))
tam = int(cab.strip())
recebido, t0, ultimo = 0, time.time(), 0
with gzip.open(saida, "wb", compresslevel=9) as g:
    while recebido < tam:
        b = c.recv(1 << 20)
        if not b:
            break
        g.write(b)
        recebido += len(b)
        if time.time() - ultimo > 5:
            ultimo = time.time()
            print("%4d / %d MB  (%.1f MB/s)" % (recebido >> 20, tam >> 20, recebido / 1048576.0 / (ultimo - t0)),
                  flush=True)
c.close()
if recebido != tam:
    sys.exit("faltou dado: %d de %d bytes" % (recebido, tam))
print("ok: %d MB em %.0f s" % (tam >> 20, time.time() - t0))
md5 = hashlib.md5(open(saida, "rb").read()).hexdigest()
print("md5 do .gz:", md5)
