# -*- coding: utf-8 -*-
"""Avisos por cima de qualquer tela da Mini6410 (gol, fim de jogo, alertas...).

aviso.avisa(titulo, texto, cor, som, escudo) decide sozinho como mostrar:
  - tela do LSA aberta: grava /tmp/lsa-aviso.json e a tela desliza uma faixa no topo;
  - Doom / Game Boy / C-2 abertos: pausa o jogo (SIGSTOP), desenha a faixa direto no
    framebuffer, toca o som, devolve o pedaco da tela e continua o jogo (SIGCONT);
  - nada aberto: so o som.
Pela linha de comando: aviso.py "TITULO" "texto" [som]   (teste)
"""
from __future__ import division, print_function, unicode_literals

import fcntl
import json
import os
import signal
import sys
import time

FB = os.environ.get("AVISO_FB", "/dev/fb0")
ARQ = os.environ.get("LSA_AVISO", "/tmp/lsa-aviso.json")
TRAVA = "/tmp/lsa-aviso.lock"
W, H_FAIXA, STRIDE = 480, 58, 960
FONTES = "/usr/share/fonts/truetype/freefont"
JOGOS = ("prboom-plus", "mednafen")
SCRIPTS = ("c2.py",)
TEMPO_JOGO = 4.0                       # segundos que o jogo fica pausado mostrando o aviso

SONS = {
    "gol": [(784, 0.1), (988, 0.1), (1175, 0.1), (1568, 0.3), (0, 0.12),
            (784, 0.1), (988, 0.1), (1175, 0.1), (1568, 0.3)],
    "gol_contra": [(392, 0.25), (330, 0.25), (262, 0.5)],
    "inicio": [(880, 0.08), (0, 0.06), (880, 0.08), (0, 0.06), (1320, 0.22)],
    "vitoria": [(523, 0.1), (659, 0.1), (784, 0.1), (1047, 0.3), (784, 0.1), (1047, 0.45)],
    "empate": [(660, 0.15), (0, 0.05), (660, 0.3)],
    "derrota": [(440, 0.2), (415, 0.2), (392, 0.2), (370, 0.5)],
    "alerta": [(1000, 0.15), (0, 0.1), (1000, 0.15), (0, 0.1), (1000, 0.15)],
}


def log(msg):
    linha = "%s aviso: %s" % (time.strftime("%d/%m %H:%M:%S"), msg)
    if sys.version_info[0] < 3:
        linha = linha.encode("utf-8")     # log redirecionado para arquivo: python 2 nao sabe a codificacao
    print(linha)
    sys.stdout.flush()


def jogos_abertos():
    out = []
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            with open("/proc/%s/cmdline" % p, "rb") as f:
                args = f.read().split(b"\0")
        except (IOError, OSError):
            continue
        if not args or not args[0]:
            continue
        nome = os.path.basename(args[0].decode("utf-8", "replace"))
        scripts = [os.path.basename(a.decode("utf-8", "replace")) for a in args[1:2]]
        if nome in JOGOS or any(s in SCRIPTS for s in scripts):
            out.append(int(p))
    return out


def tela_lsa_aberta():
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                with open("/proc/%s/cmdline" % p, "rb") as f:
                    if b"/usr/local/bin/lsa.py" in f.read():
                        return True
            except (IOError, OSError):
                pass
    return False


def _fonte(pygame, tam, negrito):
    arq = os.path.join(FONTES, "FreeSansBold.ttf" if negrito else "FreeSans.ttf")
    if os.path.exists(arq):
        return pygame.font.Font(arq, tam)
    return pygame.font.Font(None, int(tam * 1.35))


def faixa(titulo, texto, cor, escudo=None, superficie=None):
    """Desenha a faixa (480x58) e devolve a Surface. Usada pela tela do LSA e pelo modo jogo."""
    import pygame
    if not pygame.font.get_init():
        pygame.font.init()
    s = superficie or pygame.Surface((W, H_FAIXA), 0, 16)
    escuro = tuple(int(c * 0.35) for c in cor)
    for y in range(H_FAIXA):                       # degrade vertical da cor do time
        t = y / float(H_FAIXA - 1)
        s.fill(tuple(int(escuro[i] * (1 - t) + escuro[i] * 0.55 * t) for i in range(3)), (0, y, W, 1))
    s.fill(cor, (0, H_FAIXA - 3, W, 3))
    x = 12
    if escudo and os.path.exists(escudo):
        try:
            img = pygame.image.load(escudo)
            iw, ih = img.get_size()
            img = pygame.transform.smoothscale(img, (max(1, iw * 40 // ih), 40))
            s.blit(img, (x, 8))
            x += img.get_width() + 10
        except Exception:
            pass
    s.blit(_fonte(pygame, 22, True).render(titulo, True, (255, 255, 255)), (x, 5))
    if texto:
        s.blit(_fonte(pygame, 15, False).render(texto, True, (225, 232, 244)), (x, 32))
    return s


def _rgb565(s):
    """Bytes RGB565 da Surface (linha a linha, 960 bytes por linha)."""
    import pygame
    if s.get_bitsize() != 16 or s.get_masks()[:3] != (0xF800, 0x07E0, 0x001F):
        s2 = pygame.Surface(s.get_size(), 0, 16, (0xF800, 0x07E0, 0x001F, 0))
        s2.blit(s, (0, 0))
        s = s2
    raw = s.get_buffer().raw
    pitch = s.get_pitch()
    return b"".join(raw[y * pitch:y * pitch + W * 2] for y in range(s.get_height()))


def toca(som):
    notas = SONS.get(som)
    if not notas:
        return
    try:
        sys.path.insert(0, "/usr/local/bin")
        import placa
        hw = placa.Placa()
        hw.todos_leds(True)
        hw.toca(notas)
        hw.todos_leds(False)
    except Exception as e:
        log("som: %s" % e)


def no_jogo(pids, titulo, texto, cor, som, escudo):
    """Pausa o jogo, desenha por cima, toca o som e devolve tudo como estava."""
    dados = _rgb565(faixa(titulo, texto, cor, escudo))   # monta antes de pausar (pygame demora a carregar)
    t0 = time.time()
    antes = None
    try:
        for pid in pids:
            try:
                os.kill(pid, signal.SIGSTOP)
            except OSError:
                pass
        time.sleep(0.12)                            # deixa o quadro que estava sendo desenhado terminar
        with open(FB, "r+b", 0) as fb:
            antes = fb.read(len(dados))
            fb.seek(0)
            fb.write(dados)
        toca(som)
        resto = TEMPO_JOGO - (time.time() - t0)
        if resto > 0:
            time.sleep(resto)
    finally:
        if antes:
            try:
                with open(FB, "r+b", 0) as fb:
                    fb.write(antes)
            except (IOError, OSError):
                pass
        for pid in pids:
            try:
                os.kill(pid, signal.SIGCONT)
            except OSError:
                pass


def avisa(titulo, texto="", cor=(70, 220, 255), som=None, escudo=None):
    with open(TRAVA, "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)            # um aviso de cada vez
        pids = jogos_abertos()
        if pids:
            log("%s (por cima do jogo)" % titulo)
            no_jogo(pids, titulo, texto, cor, som, escudo)
        elif tela_lsa_aberta():
            log("%s (tela do LSA)" % titulo)
            tmp = ARQ + ".tmp"
            with open(tmp, "w") as f:
                json.dump({"t": time.time(), "titulo": titulo, "texto": texto, "cor": list(cor),
                           "escudo": escudo}, f)
            os.rename(tmp, ARQ)
            toca(som)
        else:
            log("%s (so som)" % titulo)
            toca(som)


if __name__ == "__main__":
    args = [a.decode("utf-8") if isinstance(a, bytes) else a for a in sys.argv[1:]]
    avisa(args[0] if args else "Teste de aviso", args[1] if len(args) > 1 else "", som=args[2] if len(args) > 2 else None)
