# -*- coding: utf-8 -*-
"""SangalliOS: painel de casa para a Mini6410 (feito a partir da tela do LSA/PUCRS).

Tela 480x272 com toque. Roda em Python 2.7 + pygame 1.9.1 (placa) e Python 3 +
pygame 2 (PC, para testes). Nao abre os programas: escreve a acao escolhida no
arquivo passado como argumento e sai; o script /usr/local/bin/lsa executa a
acao e abre a tela de novo (assim o jogo tem toda a RAM e o framebuffer).
Antes de sair, grava a tela "Abrindo..." em /tmp/lsa-tela.raw (RGB565) para o
script mostrar enquanto o jogo carrega.

Acoes: doom, gb:<arquivo>, c2, terminal, desligar, reiniciar.
Controles: toque; teclado (setas, Enter, Esc, Home, 1-9); botoes da placa
(gpio-keys lidos direto de /dev/input/event0): K1-K4 setas, K5 ok, K6 voltar,
K7/K8 inicio. Dentro dos jogos, K7/K8 fecham o jogo (servico lsa-botoes).

Desempenho (ARM11 a 533 MHz): cada tela e montada uma vez e guardada; a cada
quadro so o radar e a faixa animada do topo sao atualizados.
"""
from __future__ import division, print_function, unicode_literals

import _strptime  # evita ImportError do strptime em threads (Python 2)
import errno
import glob
import json
import math
import os
import random
import struct
import subprocess
import sys
import time

import pygame

W, H = 480, 272
FPS = 12
ROMS = os.environ.get("LSA_ROMS", "/root/roms")
RELOGIO_OK = 1500000000
FONTES = "/usr/share/fonts/truetype/freefont"
PASTA = os.environ.get("LSA_PASTA", "/usr/local/share/lsa")
LOGO = os.path.join(PASTA, "lsa-logo.png")            # logo do LSA, com transparencia
PUCRS = os.path.join(PASTA, "pucrs-logo.png")         # logo oficial da PUCRS sobre branco
PUCRS_PEQ = os.path.join(PASTA, "pucrs-logo-peq.png")
ABERTURA = os.path.join(PASTA, "lsa-abertura.png")    # logo completo 480x272
ABERTURA_SEG = 3.0
TELA_RAW = os.environ.get("LSA_TELA_RAW", "/tmp/lsa-tela.raw")
BOTOES_DEV = os.environ.get("LSA_BOTOES", "/dev/input/event0")
BOTOES_LOG = os.environ.get("LSA_BOTOES_LOG", "/var/log/lsa-botoes.log")
C2_ESTADO = os.environ.get("LSA_C2", "/root/.c2/estado.json")
# vitrine/protecao de tela: 0 = nunca (pedido do usuario: menu sempre na tela);
# para religar, exportar LSA_DESCANSO=150 no script /usr/local/bin/lsa
DESCANSO_SEG = int(os.environ.get("LSA_DESCANSO", "0"))

# paleta SangalliOS: Verde Sangalli #2FD48B, Grafite #0B0F14, Superficie #1F2731, Nevoa #F2F5F7
# (2026-12-09) tons escuros clareados: a tela N43 (TN) apaga os escuros vista de lado
FUNDO = (20, 26, 34)
GRADE = (32, 40, 50)
CIANO = (47, 212, 139)            # destaque (o nome ficou do LSA; aqui e o Verde Sangalli)
CIANO_ESC = (24, 110, 72)
ACENTO_SUAVE = (126, 226, 180)
LARANJA = (255, 150, 50)
VERDE = (90, 220, 120)
VERMELHO = (240, 80, 80)
AMARELO = (250, 205, 70)
ROXO = (170, 140, 255)
BRANCO = (242, 245, 247)
CINZA = (168, 178, 190)
BOTAO = (42, 52, 64)
BORDA = (72, 86, 102)
GRAD_CIMA = (52, 63, 76)
GRAD_BAIXO = (38, 46, 57)
GRAD_CIMA_ON = (36, 84, 66)
GRAD_BAIXO_ON = (24, 58, 46)
# topo escuro com o nome SangalliOS ("Sangalli" branco + "OS" na cor de destaque)
CAB = (20, 26, 34)
CAB_TXT = (242, 245, 247)
CAB_CINZA = (168, 178, 190)
MARCA = "Sangalli"
MARCA_OS = "OS"
MARCA_COR = (47, 212, 139)
LOGO_SOS = os.path.join(PASTA, "sangallios-logo.png")          # 40 px de altura (topo da tela inicial)
LOGO_SOS_PEQ = os.path.join(PASTA, "sangallios-logo-peq.png")  # 18 px (topo das outras telas)
LOGO_SOS_REL = os.path.join(PASTA, "sangallios-logo-rel.png")  # 24 px (relogio de mesa)
AZUL_PUC = (20, 96, 66)              # faixa sob o topo (era o azul da PUCRS)
AZUL_PUC_CLARO = (47, 212, 139)
CAB_ALT = 76
CORPO_Y = CAB_ALT + 2
SEM_TOPO = ("sistema", "atalhos", "discord")   # telas sem o topo (titulo + relogio): o conteudo usa a tela toda
# app Atalhos do PC (ponte do PC: GET /atalhos, POST /atalho/<acao>): (acao, rotulo, icone, cor)
# v2 (2026-12-11): botoes redondos (sem cartao quadrado), cada atalho com a sua cor; cor None = cor do tema
AT_BLOCOS = [("mic", "Microfone", "mic_cheio", None), ("saida", "Saída de som", "caixa_som", (90, 160, 255)),
             ("print", "Print", "captura", (250, 190, 70)), ("bloquear", "Bloquear", "cadeado", (255, 130, 95)),
             ("area", "Área de trabalho", "minimizar", (60, 200, 200)), ("tarefas", "Tarefas", "tarefas", (180, 140, 255)),
             ("abrir_steam", "Steam", "controle", (120, 170, 230)),
             ("abrir_powershell", "PowerShell", "terminal", (80, 150, 255))]
AT_SUB = {"print": "tela inteira", "bloquear": "o Windows", "area": "minimiza tudo", "tarefas": "gerenciador",
          "abrir_steam": "abrir", "abrir_powershell": "abrir terminal"}
AT_MSG = {"print": "Print salvo em Imagens", "bloquear": "PC bloqueado", "area": "Área de trabalho",
          "tarefas": "Abrindo o Gerenciador", "abrir_steam": "Abrindo a Steam",
          "abrir_powershell": "Abrindo o PowerShell", "abrir_discord": "Abrindo o Discord"}
AT_CIRC = 52                                  # diametro dos botoes redondos dos Atalhos
DISCORD_COR = (88, 101, 242)                  # roxo-azulado do Discord
DC_CALL = pygame.Rect(10, 38, 460, 180)      # tela do Discord: a call ocupa tudo em cima
DC_MIC = pygame.Rect(104, 226, 150, 40)      # microfone (no lugar do volume)
DC_SURDO = pygame.Rect(260, 226, 122, 40)    # ensurdecer
DC_ABRIR = pygame.Rect(388, 226, 84, 40)     # abrir o Discord no PC (ou conectar)
# (2026-12-11) pilulas: mic 150 + surdo 122 para "Ensurdecer" caber
DC_VERDE = (60, 205, 120)
DC_AV_LADO = 84                              # fotos de perfil vem neste tamanho (as menores sao reduzidas)
APPS_AQUECER = ("relogio", "futebol", "f1", "cotacao", "noticias", "spotify", "sistema", "pc")
AO_VIVO = (255, 80, 70)
# (nome, rotulo, destaque, destaque suave, faixa do topo escura, botao apertado cima, baixo)
TEMAS = (("verde", "Verde", (47, 212, 139), (126, 226, 180), (20, 96, 66), (36, 84, 66), (24, 58, 46)),
         ("azul", "Azul", (70, 160, 255), (150, 200, 255), (22, 60, 120), (34, 58, 92), (22, 40, 66)),
         ("roxo", "Roxo", (170, 120, 255), (205, 180, 255), (62, 38, 112), (58, 44, 92), (40, 30, 66)),
         ("laranja", "Laranja", (255, 150, 55), (255, 200, 150), (112, 58, 16), (88, 58, 32), (62, 40, 22)))
# tema "hacker" tirado do Sistema em 2026-12-10 (o codigo do filtro verde ficou, sem uso). Para voltar:
# ("hacker", "Hacker", (50, 245, 100), (140, 255, 170), (10, 70, 30), (20, 80, 40), (10, 50, 24))
TEMA_ARQ = "/etc/lsa-tema"


# (2026-12-10) o tema tambem tinge fundo, topo, cartoes e botoes (antes so trocava o destaque e quase
# nao se notava). Cores neutras de base e quanto cada uma puxa para a cor do tema:
TEMA_BASE = (("FUNDO", (20, 26, 34), 0.13), ("CAB", (20, 26, 34), 0.13), ("GRADE", (32, 40, 50), 0.15),
             ("CARTAO", (27, 34, 44), 0.17), ("CARTAO_ON", (40, 50, 63), 0.22), ("BOTAO", (42, 52, 64), 0.17),
             ("BORDA", (72, 86, 102), 0.20), ("GRAD_CIMA", (52, 63, 76), 0.17), ("GRAD_BAIXO", (38, 46, 57), 0.17))


def aplica_tema(nome):
    """Troca as cores do sistema todo (as funcoes leem estas globais na hora de desenhar)."""
    global CIANO, ACENTO_SUAVE, AZUL_PUC, AZUL_PUC_CLARO, GRAD_CIMA_ON, GRAD_BAIXO_ON
    t = [x for x in TEMAS if x[0] == nome] or [TEMAS[0]]
    t = t[0]
    CIANO, ACENTO_SUAVE, AZUL_PUC, GRAD_CIMA_ON, GRAD_BAIXO_ON = t[2], t[3], t[4], t[5], t[6]
    AZUL_PUC_CLARO = t[2]
    g = globals()
    for var, base, k in TEMA_BASE:
        g[var] = tuple(int(round(b + (c - b) * k)) for b, c in zip(base, t[2]))
    HACKER[0] = t[0] == "hacker"
    return t[0]


# ---- modo hacker: a tela inteira vira verde de fosforo (monitor de terminal antigo).
# Cada pixel RGB565 passa por uma tabela de 65536 cores (numpy): brilho = canal mais forte -> tom de verde.
# A tabela e "estavel": o que ja e verde fica igual, entao converter duas vezes nao escurece nada.
HACKER = [False]
HK_PULA = [0]             # > 0: o quadro ja foi montado com imagens convertidas (nao converte de novo)
HK_LUT_ARQ = "/var/cache/lsa/hacker-lut2.npy"
_HK = {}


def hk_lut():
    lut = _HK.get("lut")
    if lut is not None:
        return lut
    import numpy
    try:
        lut = numpy.load(HK_LUT_ARQ)
        if lut.shape != (65536,) or lut.dtype != numpy.uint16:
            raise ValueError("tabela errada")
    except Exception:
        v = numpy.arange(65536, dtype=numpy.int32)
        r = ((v >> 11) & 31) * 255 // 31
        g = ((v >> 5) & 63) * 255 // 63
        b = (v & 31) * 255 // 31
        # brilho: metade o canal mais forte, metade a luminancia (vermelho fica mais escuro que branco)
        lum = numpy.maximum(numpy.maximum(r, g), b) * 50 + r * 15 + g * 29 + b * 6
        G = numpy.minimum(255, lum * 92 // 10000 + 12)
        R, B = G * 2 // 10, G * 4 // 10
        out = (((R >> 3) << 11) | ((G >> 2) << 5) | (B >> 3)).astype(numpy.uint16)
        lut = out.copy()
        lut[out] = out
        try:
            with open(HK_LUT_ARQ + ".tmp", "wb") as f:
                numpy.save(f, lut)
            os.rename(HK_LUT_ARQ + ".tmp", HK_LUT_ARQ)
        except (IOError, OSError) as ex:
            print("hacker: %s" % ex, file=sys.stderr)
    _HK["lut"] = lut
    return lut


def hk_filtra(sup, rets=None):
    """Converte para verde de fosforo (so a area dos retangulos; sem rets, a superficie toda)."""
    if sup is None or sup.get_bitsize() != 16:
        return
    px = v = None
    try:
        import pygame.surfarray
        lut = hk_lut()
        tela = sup.get_rect()
        px = pygame.surfarray.pixels2d(sup)
        for r in (rets or [tela]):
            r = pygame.Rect(r).clip(tela)
            if r.w > 0 and r.h > 0:
                v = px[r.x:r.right, r.y:r.bottom]
                v[...] = lut.take(v)
                v = None
    except Exception as ex:                      # sem numpy ou erro: desliga o filtro, a tela continua
        print("hacker desligado: %s" % ex, file=sys.stderr)
        HACKER[0] = False
    finally:
        del px, v                                # solta a trava da superficie


_UPDATE, _FLIP = pygame.display.update, pygame.display.flip


def _hk_update(*a):
    if HACKER[0] and not HK_PULA[0]:
        x = a[0] if len(a) == 1 else (a or None)
        if x is None:
            rets = None
        elif isinstance(x, list):
            rets = [r for r in x if r]
        else:
            rets = [x]
        if rets is None or rets:
            hk_filtra(pygame.display.get_surface(), rets)
    return _UPDATE(*a)


def _hk_flip():
    if HACKER[0] and not HK_PULA[0]:
        hk_filtra(pygame.display.get_surface())
    return _FLIP()


pygame.display.update, pygame.display.flip = _hk_update, _hk_flip


def le_tema():
    try:
        return open(TEMA_ARQ).read().strip()
    except (IOError, OSError):
        return "verde"


def le_conf(chave, padrao=""):
    """Le um valor de /etc/sangallios.conf (linhas CHAVE=valor; # comeca comentario)."""
    try:
        with open(os.environ.get("LSA_CONF", "/etc/sangallios.conf")) as f:
            for linha in f:
                if isinstance(linha, bytes):           # Python 2: o arquivo vem em bytes (UTF-8)
                    linha = linha.decode("utf-8", "replace")
                linha = linha.strip()
                if linha and not linha.startswith("#") and "=" in linha:
                    k, v = linha.split("=", 1)
                    if k.strip() == chave:
                        return v.strip().strip('"').strip("'")
    except (IOError, OSError):
        pass
    return padrao


PC_MAC = le_conf("PC_MAC")             # placa de rede do PC: Wake-on-LAN (vazio = botao nao faz nada)
LOCAL_NOME = le_conf("LOCAL_NOME", "Porto Alegre")    # nome do lugar no relogio de mesa (app Clima)
PET_ARQ = "/var/cache/lsa/pet.json"
AQUARIO_ARQ = "/var/cache/lsa/aquario.json"      # quando os peixes comeram pela ultima vez
AQ_FPS = 12                                      # quadros/s do aquario (cada quadro custa ~25 ms de Python)
# especies: (cor do corpo, cor de detalhe, comprimento, altura, listras, velocidade px/s)
AQ_PEIXES = (((255, 130, 40), (255, 255, 255), 30, 17, 3, 34),    # palhaco
             ((60, 120, 255), (255, 220, 60), 34, 20, 0, 30),     # azul de rabo amarelo
             ((47, 212, 139), (20, 110, 80), 28, 15, 1, 38),      # verde Sangalli
             ((255, 215, 60), (230, 120, 30), 24, 19, 0, 24),     # amarelo redondinho
             ((90, 170, 255), (255, 70, 90), 14, 7, 1, 46),       # neon (cardume)
             ((90, 170, 255), (255, 70, 90), 14, 7, 1, 46),
             ((90, 170, 255), (255, 70, 90), 14, 7, 1, 46))
AQ_CARDUME = (4, 5, 6)                           # indices que seguem o primeiro neon
PET_CORPO = (".......a........",
             ".......o........",
             "....oooooooo....",
             "...obbbbbbbbo...",
             "..obllbbbbbbbo..",
             "..oblbbbbbbbbo..",
             ".obbbbbbbbbbbbo.",
             ".obbbbbbbbbbbbo.",
             ".obbbbbbbbbbbbo.",
             ".obbbbbbbbbbbbo.",
             "..obbbbbbbbbbo..",
             "...oobbbbbboo...",
             "....oo....oo....")
PET_OLHOS = {"abertos": ((5, 6), (5, 7), (10, 6), (10, 7)),
             "fechados": ((4, 7), (5, 7), (10, 7), (11, 7)),
             "felizes": ((4, 7), (5, 6), (6, 7), (9, 7), (10, 6), (11, 7)),
             "lado": ((6, 6), (6, 7), (11, 6), (11, 7))}
PET_BOCA = {"sorriso": ((6, 9), (7, 10), (8, 10), (9, 9)),
            "aberta": ((7, 9), (8, 9), (7, 10), (8, 10)),
            "triste": ((6, 10), (7, 9), (8, 9), (9, 10)),
            "o": ((7, 10), (8, 10))}
PIX_CORACAO = (".x.x.", "xxxxx", "xxxxx", ".xxx.", "..x..")
PIX_NOTA = ("..xx", "..x.", "..x.", "xxx.", "xx..")
PIX_Z = ("xxxx", "..x.", ".x..", "xxxx")


def acorda_pc(mac=PC_MAC):
    """Manda o 'pacote magico' do Wake-on-LAN (6 x FF + o MAC 16 vezes) em broadcast."""
    import socket
    import binascii
    if not mac:
        raise ValueError("PC_MAC vazio em /etc/sangallios.conf")
    m = binascii.unhexlify(mac.replace(":", "").replace("-", "").encode("ascii"))
    pacote = b"\xff" * 6 + m * 16
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        destinos = [str("255.255.255.255")]
        pc_ip = le_conf("PC_IP")
        if pc_ip.count(".") == 3:                  # broadcast da rede do PC (ex.: 192.168.0.255)
            destinos.append(str(pc_ip.rsplit(".", 1)[0] + ".255"))
        for destino in destinos:
            for porta in (9, 7):
                s.sendto(pacote, (destino, porta))
    finally:
        s.close()


def _le_estilo():
    try:
        with open("/etc/lsa-estilo") as f:
            return f.read().strip() or "minimal"
    except (IOError, OSError):
        return "minimal"


# estilo "minimal" (padrao desde 2026-12-11): tela inicial sem logo, cartoes lisos sem borda nem
# degrade, sem enfeites animados (brilho, nuvens, estrelas, ondas, cursor, faixa do topo).
# "classico" volta o visual antigo: echo classico > /etc/lsa-estilo
MINIMAL = _le_estilo() != "classico"
CARTAO = (27, 34, 44)                # cartao liso do estilo minimal
CARTAO_ON = (40, 50, 63)             # cartao apertado
CAB_INI = 54                     # topo mais fino, so na tela inicial
INI_Y, INI_ALT = 64, 190         # corpo da tela inicial (blocos); bolinhas das paginas em y = 264
APP_COR = {"relogio": (150, 130, 255), "futebol": (60, 205, 120), "f1": (245, 80, 80),
           "cotacao": (245, 195, 70), "noticias": (90, 160, 255), "sistema": (60, 205, 225)}
# fundo do bloco de destaque: (cima, baixo) do degrade e a cor do icone/borda
DESTAQUE_TEMA = {"noite": ((30, 40, 84), (12, 16, 34), (150, 165, 255)),
                 "sol": ((96, 68, 22), (30, 24, 16), (255, 200, 90)),
                 "nublado": ((46, 56, 72), (20, 25, 33), (175, 190, 210)),
                 "chuva": ((30, 48, 74), (14, 20, 30), (110, 170, 255)),
                 "tempestade": ((54, 36, 84), (18, 14, 30), (190, 150, 255)),
                 "futebol": ((24, 74, 46), (12, 26, 20), (60, 205, 120)),
                 "aovivo": ((94, 28, 30), (28, 12, 14), (255, 110, 100)),
                 "f1": ((88, 24, 28), (26, 12, 14), (245, 80, 80))}

DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]

# codigos do gpio-keys da Mini6410 (linux/input.h) -> botoes K da placa
EV_KEY = 1
K_UP, K_DOWN, K_LEFT, K_RIGHT = 103, 108, 105, 106     # K1, K2, K3, K4
K_MENU, K_BACK, K_K7, K_HOME = 139, 158, 232, 102      # K5, K6, K7, K8

SOBRE_TXT = ["Núcleo multidisciplinar de robótica, inteligência artificial",
             "e sistemas embarcados, com projetos em parceria com a indústria."]
SOBRE_AREAS = [("drone", "Drones", "UAV"), ("barco", "Barcos", "USV"),
               ("rover", "Terrestres", "UGV"), ("humanoide", "Humanoides", "")]
# galeria "Robos do LSA": fotos do site do laboratorio recortadas em 480x194 (gera-galeria.py)
GALERIA_DIR = os.path.join(PASTA, "galeria")
GALERIA = [("1-drones.png", "Drones · UAV", "Veículos aéreos não tripulados"),
           ("2-barcos.png", "Barcos autônomos · USV", "Veículos de superfície não tripulados"),
           ("3-terrestres.png", "Veículos terrestres · UGV", "Robôs terrestres não tripulados"),
           ("4-humanoides.png", "Humanoides", "Robôs com forma humana"),
           ("5-laboratorio.png", "Laboratório", "Espaço e equipamentos do LSA")]
GALERIA_SEG = 6
VITRINE_FRASES = ["Oi! Eu sou o C-2!", "Sou o mascote do LSA!", "Toque na tela para começar",
                  "Laboratório de Sistemas Autônomos", "Bip-bup!", "Drones, barcos, humanoides...",
                  "Vem conhecer o LSA!"]

CLIMA_ARQ = os.environ.get("LSA_CLIMA", "/var/cache/lsa/clima.json")
DIAS_LONGOS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira",
               "sábado", "domingo"]
MESES_LONGOS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
                "setembro", "outubro", "novembro", "dezembro"]
SPOTIFY_ARQ = os.environ.get("LSA_SPOTIFY", "/var/cache/lsa/spotify.json")   # lsa-spotify
SPOTIFY_CAPA = os.path.join(os.path.dirname(SPOTIFY_ARQ), "spotify-capa.rgb")
SPOTIFY_PC = os.environ.get("LSA_SPOTIFY_PC") or "http://%s:%s" % (
    le_conf("PC_IP", "192.168.0.100"), le_conf("PC_PORTA", "8765"))           # spotify_ponte.pyw no PC
SPOTIFY_ACORDA = "/tmp/lsa-spotify-acorda"
SPOTIFY_VERDE = (30, 215, 96)
SPOTIFY_LETRA = os.path.join(os.path.dirname(SPOTIFY_ARQ), "spotify-letra.json")   # lsa-spotify (LRCLIB)
SP_CAPA_TOQUE = (0, 28, W, 192)              # tocar aqui (capa / letra) troca a vista
SP_LETRA_AREA = (14, 96, 452, 100)           # vista "letra": linhas da letra
SP_LETRA_BOTAO = (62, 229, 84, 36)
SP_FPS = int(os.environ.get("LSA_SP_FPS", "12"))   # quadros/s das barrinhas do som
SP_PILULA = (31, 39, 49)
SP_VOL_MENOS = (350, 229, 40, 36)          # pilula do volume: [ - | 95% | + ]
SP_VOL_MAIS = (432, 229, 40, 36)
AFUNDA = ("bloco", "compacto", "vivo", "mini", "destaque", "vazio", "barra", "simples")   # estilos que afundam ao tocar
TELA_CHEIA = ("galeria", "relogio", "aquario", "f1", "f1tab", "f1pil", "spotify", "pc")
PC_COR = {"fps": (250, 205, 70), "cpu": (72, 170, 255), "gpu": (118, 200, 60), "ram": (176, 140, 255)}
PC_CARTAO = ((30, 38, 48), (21, 27, 35))     # sem o topo padrao
PC_PAGINA = (8, 64, 464, 190)                # pagina 3 da tela inicial: o monitor inteiro
WIFI_POR_PAG = 4                  # redes por pagina na tela Wi-Fi
FUTEBOL_ARQ = os.environ.get("LSA_FUTEBOL", "/var/cache/lsa/futebol.json")
ESCUDOS = os.path.join(os.path.dirname(FUTEBOL_ARQ), "escudos")
VELOCIDADE_ARQ = os.environ.get("LSA_VELOCIDADE", "/var/cache/lsa/velocidade.json")
COTACAO_ARQ = os.environ.get("LSA_COTACAO", "/var/cache/lsa/cotacao.json")
NOTICIAS_ARQ = os.environ.get("LSA_NOTICIAS", "/var/cache/lsa/noticias.json")
AVIOES_ARQ = os.environ.get("LSA_AVIOES", "/var/cache/lsa/avioes.json")
MAPA = os.path.join(PASTA, "mapa-mundo.png")           # 480x187, lat 82N..58S (gera_mapa.py)
MAPA_Y, MAPA_LAT_N, MAPA_LAT_S = 82, 82.0, -58.0
POA = (-51.23, -30.03)                                  # Porto Alegre (LSA)
F1_ARQ = os.environ.get("LSA_F1", "/var/cache/lsa/f1.json")
F1_PILOTOS_ARQ = os.environ.get("LSA_F1_PILOTOS", "/var/cache/lsa/f1-pilotos.json")   # lsa-f1-pilotos
F1_VERMELHO = (225, 6, 0)
F1_CORES = {"mercedes": (0, 210, 190), "ferrari": (232, 0, 45), "red_bull": (54, 113, 198), "mclaren": (255, 128, 0),
            "rb": (102, 146, 255), "alpine": (0, 147, 204), "haas": (215, 215, 222), "audi": (150, 156, 170),
            "williams": (100, 196, 255), "aston_martin": (34, 153, 113), "cadillac": (220, 190, 110)}
ONIBUS_ARQ = os.environ.get("LSA_ONIBUS", "/var/cache/lsa/onibus.json")
ONIBUS_FAVORITOS = ("T1", "T13")        # as linhas que o usuario mais pega: sempre em destaque
FERIADOS = {(1, 1), (2, 2), (21, 4), (1, 5), (7, 9), (20, 9), (12, 10), (2, 11), (15, 11), (20, 11), (25, 12)}
AVISO_ARQ = os.environ.get("LSA_AVISO", "/tmp/lsa-aviso.json")   # gravado por aviso.py (gol etc.)
AVISO_SEG = 5.5
AVIOES_PERTO_ARQ = os.environ.get("LSA_AVIOES_PERTO", "/var/cache/lsa/avioes-perto.json")
PERTO_ATIVO = "/tmp/lsa-avioes-perto-ativo"             # avisa o servico para consultar a cada 15 s
MAPA_RS = os.path.join(PASTA, "mapa-rs.png")           # 250x190 (gera_mapa_rs.py: mesmos limites)
RS_LON_O, RS_LON_L, RS_LAT_N, RS_LAT_S = -56.0, -46.0, -26.296, -32.904
CIDADES = [("Caxias do Sul", -51.18, -29.17), ("Pelotas", -52.34, -31.77), ("Santa Maria", -53.81, -29.69),
           ("Florianópolis", -48.55, -27.59)]
GREMIO_AZUL, INTER_VERMELHO = (0, 150, 220), (225, 50, 50)


def clima_txt(codigo, dia=True):
    """Codigo WMO da Open-Meteo -> (texto, icone)."""
    c = int(codigo)
    if c == 0:
        return "Céu limpo", "sol" if dia else "lua"
    if c in (1, 2):
        return ("Poucas nuvens" if c == 1 else "Parcialmente nublado"), "sol_nuvem" if dia else "lua_nuvem"
    if c == 3:
        return "Nublado", "nuvem"
    if c in (45, 48):
        return "Neblina", "neblina"
    if 51 <= c <= 57:
        return "Garoa", "garoa"
    if 61 <= c <= 67 or 80 <= c <= 82:
        return ("Chuva" if c < 80 else "Pancadas de chuva"), "chuva"
    if 71 <= c <= 77 or c in (85, 86):
        return "Neve", "neve"
    if c >= 95:
        return "Tempestade", "tempestade"
    return "—", "nuvem"


def le_clima():
    try:
        with open(CLIMA_ARQ) as f:
            return json.load(f)
    except (IOError, OSError, ValueError):
        return None


SOBRE_CONTATO = ["Escola Politécnica · Av. Ipiranga, 6681 · Sala 32/725 · Porto Alegre",
                 "(51) 3353-8700 · github.com/lsa-pucrs · mais de 15 anos de pesquisa"]


FONTES_INTER = os.path.join(PASTA, "fontes")             # Inter (OFL), em /usr/local/share/lsa/fontes
INTER_ESCALA = 0.94                                       # a 94% ocupa o mesmo espaco da FreeSans


def fonte(tam, negrito=False):
    peso = ("Bold" if tam <= 13 else "SemiBold") if negrito else "Regular"
    arq = os.path.join(FONTES_INTER, "Inter-%s.ttf" % peso)
    if os.path.exists(arq):
        return pygame.font.Font(arq, max(8, int(round(tam * INTER_ESCALA))))
    arq = os.path.join(FONTES, "FreeSansBold.ttf" if negrito else "FreeSans.ttf")
    if os.path.exists(arq):
        return pygame.font.Font(arq, tam)
    return pygame.font.Font(None, int(tam * 1.35))


def imagem(arq, alfa=False):
    try:
        img = pygame.image.load(arq)
        return img.convert_alpha() if alfa else img.convert()
    except (pygame.error, IOError, OSError):
        return None


def mistura(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def suave(t):
    """Ease-out cubico para as transicoes."""
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def cmd(args):
    try:
        out = subprocess.Popen(args, stdout=subprocess.PIPE,
                               stderr=open(os.devnull, "w")).communicate()[0]
        return out.decode("utf-8", "replace").strip()
    except OSError:
        return ""


def ler(arq):
    try:
        with open(arq) as f:
            return f.read()
    except (IOError, OSError):
        return ""


def ip_atual():
    for linha in cmd(["ip", "-4", "-o", "addr", "show", "scope", "global"]).splitlines():
        p = linha.split()
        if "inet" in p:
            return p[p.index("inet") + 1].split("/")[0]
    return ""


def tempo_ligado():
    try:
        s = int(float(ler("/proc/uptime").split()[0]))
    except (ValueError, IndexError):
        return "?"
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m = s // 60
    return ("%dd %dh %02dmin" % (d, h, m)) if d else ("%dh %02dmin" % (h, m))


def memoria():
    v = {}
    for linha in ler("/proc/meminfo").splitlines():
        p = linha.split()
        if len(p) >= 2:
            v[p[0].rstrip(":")] = int(p[1])
    total = v.get("MemTotal", 0)
    livre = v.get("MemFree", 0) + v.get("Buffers", 0) + v.get("Cached", 0)
    if not total:
        return "?", 0
    usada = total - livre
    return "%d de %d MB" % (usada // 1024, total // 1024), usada / total


def disco():
    try:
        st = os.statvfs("/")
    except OSError:
        return "?", 0
    total = st.f_blocks * st.f_frsize
    usado = total - st.f_bfree * st.f_frsize
    if not total:
        return "?", 0
    return "%.2f de %.1f GB" % (usado / 1e9, total / 1e9), usado / total


def cpu_amostra():
    p = ler("/proc/stat").splitlines()[:1]
    if not p:
        return None
    n = [int(x) for x in p[0].split()[1:]]
    return sum(n), n[3] + (n[4] if len(n) > 4 else 0)


def roms():
    lista = []
    for ext in ("gb", "gbc", "GB", "GBC"):
        lista += glob.glob(os.path.join(ROMS, "*." + ext))
    return sorted(lista)


def nome_rom(arq):
    n = os.path.splitext(os.path.basename(arq))[0]
    return n.replace("-", " ").replace("_", " ").title()


PAG_ARQ = os.environ.get("LSA_PAGINA", "/tmp/lsa-inicio-pag")      # pagina da tela inicial (volta nela depois do jogo/C-2)
REL_ENTRADA = 1.1                    # segundos da animacao de entrada do app Clima (relogio)
PAGINAS_INICIO = 5                  # 1: apps  2: Spotify  3: Monitor do PC  4: Ligar o PC  5: Atalhos e Discord
                                    # (5: Aquario foi tirado em 2026-12-10; o codigo ficou, sem uso)
NOT_POR_PAG = 3
ARRASTO_MIN = 45                     # pixels na horizontal para contar como deslizar


def brl(v):
    """5.5582 -> 'R$ 5,56'; 334515 -> 'R$ 334.515'."""
    if v is None:
        return "–"
    if v >= 1000:
        return "R$ " + "{:,.0f}".format(v).replace(",", ".")
    return "R$ " + ("%.2f" % v).replace(".", ",")


def saudacao():
    h = time.localtime().tm_hour
    if time.time() < RELOGIO_OK:
        return "Olá!"
    return "Bom dia!" if 5 <= h < 12 else ("Boa tarde!" if 12 <= h < 18 else "Boa noite!")


def ler_pagina_inicio():
    try:
        with open(PAG_ARQ) as f:
            return max(0, min(PAGINAS_INICIO - 1, int(f.read().strip())))
    except (IOError, OSError, ValueError):
        return 0


def c2_resumo():
    """Linha curta com o estado salvo do C-2 para o botao do menu."""
    try:
        with open(C2_ESTADO) as f:
            e = json.load(f)
    except (IOError, OSError, ValueError):
        return "robô virtual"
    if e.get("desligado"):
        return "sem bateria!"
    if e.get("dormindo"):
        return "dormindo"
    menor = min(("bateria", "alegria", "oleo"), key=lambda k: e.get(k, 100))
    if e.get(menor, 100) < 35:
        return {"bateria": "pouca bateria", "alegria": "entediado", "oleo": "precisa de óleo"}[menor]
    return "bateria %d%%" % int(e.get("bateria", 0))


class BotoesPlaca(object):
    """Le os botoes da placa (gpio-keys) direto do evdev, sem bloquear.

    Pega o dispositivo so para si (EVIOCGRAB) enquanto a tela esta aberta, para
    as teclas nao chegarem duplicadas pelo console nem ao servico lsa-botoes.
    """
    FMT = str("llHHi")
    TAM = struct.calcsize(FMT)

    def __init__(self, dev):
        self.fd = None
        self.log = None
        try:
            self.fd = os.open(dev, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            return
        try:
            import fcntl
            fcntl.ioctl(self.fd, 0x40044590, 1)     # EVIOCGRAB
        except (ImportError, IOError, OSError):
            pass
        try:
            self.log = open(BOTOES_LOG, "a")
        except (IOError, OSError):
            pass

    def le(self):
        out = []
        if self.fd is None:
            return out
        while True:
            try:
                dados = os.read(self.fd, self.TAM * 16)
            except OSError as e:
                if e.errno not in (errno.EAGAIN, errno.EWOULDBLOCK):
                    self.fd = None
                break
            if not dados:
                break
            for i in range(0, len(dados) - self.TAM + 1, self.TAM):
                _, _, tipo, cod, val = struct.unpack(self.FMT, dados[i:i + self.TAM])
                if tipo == EV_KEY and val == 1:
                    out.append(cod)
                    if self.log:
                        self.log.write("%s tecla %d\n" % (time.strftime("%H:%M:%S"), cod))
                        self.log.flush()
        return out


# --------------------------------------------------------------- desenho ----
def ret_arredondado(sup, cor, r, raio=8, borda=0):
    """pygame 1.9.1 nao tem border_radius: monta com retangulos e circulos."""
    r = pygame.Rect(r)
    raio = min(raio, r.w // 2, r.h // 2)
    if borda:
        # pygame 1.9.1: arco com espessura maior que o raio da ValueError (derrubava a tela)
        raio = min(max(raio, borda), r.w // 2, r.h // 2) if raio else 0
        borda_arco = min(borda, raio)
        pygame.draw.line(sup, cor, (r.x + raio, r.y), (r.right - raio - 1, r.y), borda)
        pygame.draw.line(sup, cor, (r.x + raio, r.bottom - 1), (r.right - raio - 1, r.bottom - 1), borda)
        pygame.draw.line(sup, cor, (r.x, r.y + raio), (r.x, r.bottom - raio - 1), borda)
        pygame.draw.line(sup, cor, (r.right - 1, r.y + raio), (r.right - 1, r.bottom - raio - 1), borda)
        for cx, cy, a0 in ((r.x + raio, r.y + raio, 90), (r.right - raio - 1, r.y + raio, 0),
                           (r.x + raio, r.bottom - raio - 1, 180), (r.right - raio - 1, r.bottom - raio - 1, 270)):
            ret = pygame.Rect(cx - raio, cy - raio, raio * 2 + 1, raio * 2 + 1)
            if borda_arco:
                pygame.draw.arc(sup, cor, ret, math.radians(a0), math.radians(a0 + 90), borda_arco)
        return
    sup.fill(cor, r.inflate(-raio * 2, 0))
    sup.fill(cor, r.inflate(0, -raio * 2))
    for cx, cy in ((r.x + raio, r.y + raio), (r.right - raio - 1, r.y + raio),
                   (r.x + raio, r.bottom - raio - 1), (r.right - raio - 1, r.bottom - raio - 1)):
        pygame.draw.circle(sup, cor, (cx, cy), raio)


_GRAD_CACHE = {}
_GRAD_CHAVE = (255, 0, 255)


def ret_gradiente(sup, r, cima, baixo, raio=10):
    """Retangulo arredondado com gradiente vertical. Desenhado linha a linha so na 1a vez
    (era o que mais pesava nas telas de F1/futebol); depois vem pronto do cache."""
    r = pygame.Rect(r)
    if r.w <= 0 or r.h <= 0:
        return
    k = (r.w, r.h, tuple(cima), tuple(baixo), raio, sup.get_bitsize())
    g = _GRAD_CACHE.get(k)
    if g is None:
        if len(_GRAD_CACHE) > 80:
            _GRAD_CACHE.clear()
        g = pygame.Surface((r.w, r.h), 0, sup)
        g.fill(_GRAD_CHAVE)
        _ret_gradiente_linhas(g, pygame.Rect(0, 0, r.w, r.h), cima, baixo, raio)
        g.set_colorkey(_GRAD_CHAVE)
        _GRAD_CACHE[k] = g
    sup.blit(g, r.topleft)


def _ret_gradiente_linhas(sup, r, cima, baixo, raio):
    raio = min(raio, r.w // 2, r.h // 2)
    for i in range(r.h):
        if i < raio:
            dy = raio - i - 0.5
        elif i >= r.h - raio:
            dy = i - (r.h - raio) + 0.5
        else:
            dy = 0
        dx = raio - int(math.sqrt(max(0, raio * raio - dy * dy))) if dy else 0
        cor = mistura(cima, baixo, i / max(1, r.h - 1))
        pygame.draw.line(sup, cor, (r.x + dx, r.y + i), (r.right - 1 - dx, r.y + i))


class Pincel(object):
    """Desenha em coordenadas de icone (unidade ~ 1px a escala 1, centro 0,0)."""

    def __init__(self, sup, cx, cy, e, cor):
        self.s, self.cx, self.cy, self.e, self.cor = sup, cx, cy, e, cor

    def p(self, x, y):
        return (int(round(self.cx + x * self.e)), int(round(self.cy + y * self.e)))

    def w(self, w):
        return max(1, int(round(w * self.e)))

    def linha(self, x1, y1, x2, y2, w=2, cor=None):
        pygame.draw.line(self.s, cor or self.cor, self.p(x1, y1), self.p(x2, y2), self.w(w))
        if w >= 2:   # pontas arredondadas
            for x, y in ((x1, y1), (x2, y2)):
                pygame.draw.circle(self.s, cor or self.cor, self.p(x, y), max(1, self.w(w) // 2))

    def circ(self, x, y, r, w=0, cor=None):
        rr = max(1, int(round(r * self.e)))
        pygame.draw.circle(self.s, cor or self.cor, self.p(x, y), rr, self.w(w) if w else 0)

    def ret(self, x, y, w, h, raio=0, borda=0, cor=None):
        x0, y0 = self.p(x, y)
        ret_arredondado(self.s, cor or self.cor, (x0, y0, int(w * self.e), int(h * self.e)),
                        int(raio * self.e), self.w(borda) if borda else 0)

    def poli(self, pts, w=0, cor=None):
        pygame.draw.polygon(self.s, cor or self.cor, [self.p(x, y) for x, y in pts], self.w(w) if w else 0)

    def arco(self, x, y, rw, rh, a0, a1, w=2, cor=None):
        x0, y0 = self.p(x - rw, y - rh)
        r = pygame.Rect(x0, y0, int(rw * 2 * self.e), int(rh * 2 * self.e))
        pygame.draw.arc(self.s, cor or self.cor, r, a0, a1, self.w(w))

    def elipse(self, x, y, rw, rh, w=0, cor=None):
        x0, y0 = self.p(x - rw, y - rh)
        pygame.draw.ellipse(self.s, cor or self.cor, (x0, y0, int(rw * 2 * self.e), int(rh * 2 * self.e)),
                            self.w(w) if w else 0)

    # ---- traco fino com juntas e pontas redondas (icones novos)
    def anel(self, x, y, r, w=2.6, cor=None):
        """Circulo vazado sem falhas (cheio e depois furado: desenhar o miolo depois)."""
        c = self.p(x, y)
        pygame.draw.circle(self.s, cor or self.cor, c, max(1, int(round(r * self.e))))
        ri = int(round((r - w) * self.e))
        if ri > 0:
            pygame.draw.circle(self.s, (0, 0, 0, 0), c, ri)

    def traco(self, pts, w=2.6, cor=None, fechado=False):
        pts = list(pts) + ([pts[0]] if fechado else [])
        for a, b in zip(pts, pts[1:]):
            pygame.draw.line(self.s, cor or self.cor, self.p(*a), self.p(*b), self.w(w))
        for q in pts:
            pygame.draw.circle(self.s, cor or self.cor, self.p(*q), max(1, self.w(w) // 2))

    def arco_suave(self, x, y, r, a0, a1, w=2.6, cor=None):
        n = max(6, int(abs(a1 - a0) * r / 3))
        self.traco([(x + r * math.cos(a0 + (a1 - a0) * i / n), y + r * math.sin(a0 + (a1 - a0) * i / n))
                    for i in range(n + 1)], w, cor)

    def seta(self, x, y, ang, tam=6, w=2.6, cor=None):
        """Ponta de seta (chevron) em x,y apontando para o angulo ang."""
        for d in (2.5, -2.5):
            a = ang + math.pi + d * 0.33
            self.linha(x, y, x + tam * math.cos(a), y + tam * math.sin(a), w, cor)


ICONES_LINHA = ("relogio", "futebol", "f1", "cotacao", "noticias", "sistema", "monitor", "internet", "sobre",
                "desligar", "reiniciar", "termometro", "nota",
                # apps Atalhos do PC e Discord (2026-12-10)
                "mic", "mic_off", "fone", "fone_off", "alto_falante", "camera", "cadeado", "janelas", "tarefas",
                "chat", "controle", "raio",
                # v2 (2026-12-11): icones caprichados dos Atalhos e do Discord
                "discord", "pc", "caixa_som", "tela", "terminal", "captura", "minimizar",
                "mic_cheio", "mic_cheio_off", "fone_cheio", "fone_cheio_off", "seta_voltar")


def desenha_icone_linha(p, tipo):
    """Conjunto de icones num estilo so: traco de 2,6, pontas redondas, sem preenchimentos grandes."""
    if tipo == "relogio":
        p.anel(0, 0, 18)
        p.traco([(0, -10), (0, 0), (7, 5)])
    elif tipo == "futebol":
        p.anel(0, 0, 18)
        pts = [(math.cos(math.radians(-90 + i * 72)) * 6.5, math.sin(math.radians(-90 + i * 72)) * 6.5)
               for i in range(5)]
        p.traco(pts, 2.2, fechado=True)
        for x, y in pts:
            p.linha(x, y, x * 2.35, y * 2.35, 2.2)
    elif tipo == "f1":
        p.linha(-14, -18, -14, 19, 2.6)
        for i in range(3):
            for j in range(2):
                if (i + j) % 2 == 0:
                    p.ret(-14 + i * 10, -17 + j * 10, 10, 10)
        p.traco([(-14, -17), (16, -17), (16, 3), (-14, 3)], 2.4)
    elif tipo == "cotacao":
        p.traco([(-18, -16), (-18, 16), (18, 16)])
        p.traco([(-12, 8), (-4, 0), (3, 5), (14, -8)])
        p.seta(14, -8, math.atan2(-13, 11), 7)
    elif tipo == "noticias":
        p.ret(-16, -15, 32, 30, 4, 2.6)
        p.linha(-10, -8, 10, -8, 3.4)
        p.linha(-10, -1, 10, -1, 2.2)
        p.linha(-10, 5, 0, 5, 2.2)
        p.linha(-10, 10, 0, 10, 2.2)
        p.ret(4, 3, 7, 8, 1.5, 2.2)
    elif tipo == "sistema":                       # engrenagem
        for i in range(8):
            a = i * math.pi / 4
            p.linha(math.cos(a) * 12, math.sin(a) * 12, math.cos(a) * 17, math.sin(a) * 17, 4)
        p.anel(0, 0, 13, 3)
        p.anel(0, 0, 5, 2.4)
    elif tipo == "monitor":
        p.ret(-19, -15, 38, 25, 3, 2.6)
        p.linha(0, 10, 0, 16, 2.6)
        p.linha(-8, 17, 8, 17, 2.6)
        p.traco([(-12, -2), (-6, -2), (-3, -8), (2, 4), (5, -2), (12, -2)], 2.2)
    elif tipo == "internet":                      # globo
        p.anel(0, 0, 18, 2.4)
        p.traco([(8 * math.cos(i * math.pi / 12), 17 * math.sin(i * math.pi / 12)) for i in range(24)], 2.2,
                fechado=True)
        p.linha(-17, 0, 17, 0, 2.2)
        p.linha(-14, -9, 14, -9, 2)
        p.linha(-14, 9, 14, 9, 2)
    elif tipo == "sobre":
        p.anel(0, 0, 18)
        p.circ(0, -8, 2.8)
        p.linha(0, -1, 0, 9, 3.2)
    elif tipo == "desligar":
        p.arco_suave(0, 1, 16, math.radians(-50), math.radians(230))
        p.linha(0, -19, 0, -4, 2.8)
    elif tipo == "reiniciar":
        a0, a1 = math.radians(-60), math.radians(250)
        p.arco_suave(0, 0, 15, a0, a1)
        p.seta(15 * math.cos(a1), 15 * math.sin(a1), a1 + math.pi / 2, 7)
    elif tipo == "termometro":
        p.circ(0, 11, 7)
        p.ret(-4.5, -19, 9, 28, 4.5, 2.4)
        p.linha(0, -6, 0, 10, 3.4)
    elif tipo == "nota":
        p.circ(-9, 11, 5)
        p.circ(9, 8, 5)
        p.linha(-5, 11, -5, -13, 2.6)
        p.linha(13, 8, 13, -16, 2.6)
        p.poli([(-5, -14), (13, -17), (13, -11), (-5, -8)])
    elif tipo in ("mic", "mic_off"):
        p.ret(-6.5, -19, 13, 23, 6.5, 2.6)
        p.arco_suave(0, -3, 12, 0, math.pi)
        p.linha(0, 9, 0, 16)
        p.linha(-7, 17, 7, 17)
        if tipo == "mic_off":
            p.linha(-16, -17, 16, 17, 3)
    elif tipo in ("fone", "fone_off"):
        p.arco_suave(0, 3, 15, math.pi, 2 * math.pi)
        p.ret(-19, 2, 8, 14, 3)
        p.ret(11, 2, 8, 14, 3)
        if tipo == "fone_off":
            p.linha(-16, -17, 16, 17, 3)
    elif tipo == "alto_falante":
        p.ret(-16, -5, 7, 10, 1)
        p.poli([(-10, -5), (0, -13), (0, 13), (-10, 5)])
        p.arco_suave(1, 0, 8, -0.8, 0.8, 2.4)
        p.arco_suave(1, 0, 15, -0.8, 0.8, 2.4)
    elif tipo == "camera":
        p.ret(-18, -10, 36, 25, 4, 2.6)
        p.anel(0, 2.5, 7.5, 2.6)
        p.traco([(-7, -10), (-4, -15), (4, -15), (7, -10)], 2.4)
    elif tipo == "cadeado":
        p.arco_suave(0, -6, 8, math.pi, 2 * math.pi)
        p.linha(-8, -6, -8, -1)
        p.linha(8, -6, 8, -1)
        p.ret(-13, -1, 26, 19, 3, 2.6)
        p.circ(0, 7, 2.6)
    elif tipo == "janelas":                       # area de trabalho: quatro janelinhas
        for x, y in ((-16, -16), (2, -16), (-16, 2), (2, 2)):
            p.ret(x, y, 14, 14, 2.5, 2.4)
    elif tipo == "tarefas":
        p.ret(-18, -15, 36, 30, 4, 2.6)
        p.traco([(-12, 3), (-6, 3), (-3, -7), (2, 9), (5, 0), (12, 0)], 2.2)
    elif tipo == "chat":                          # balao com dois olhos (app de conversa / Discord)
        p.ret(-18, -14, 36, 24, 8, 2.6)
        p.traco([(-9, 10), (-12, 17), (0, 10)], 2.4)
        p.circ(-6, -2, 3)
        p.circ(6, -2, 3)
    elif tipo == "controle":                      # controle de videogame
        p.ret(-19, -9, 38, 20, 9, 2.6)
        p.linha(-12, 1, -5, 1, 2.4)
        p.linha(-8.5, -2.5, -8.5, 4.5, 2.4)
        p.circ(6, -1, 2.3)
        p.circ(11, 3, 2.3)
    elif tipo == "raio":
        p.traco([(3, -19), (-11, 3), (-1, 3), (-4, 19), (11, -4), (1, -4)], 2.6, fechado=True)
    elif tipo == "discord":                       # logo do Discord (rosto de controle com dois olhos)
        meio = [(0, -9.5), (5.5, -10.8), (12, -13.5), (15.5, -11), (18.4, -3), (20, 6.5), (19.6, 9.6),
                (15, 13.4), (11.2, 15), (8.6, 11.2), (4.5, 12.6), (0, 13)]
        p.poli(meio + [(-x, y) for x, y in reversed(meio[1:-1])])
        p.elipse(-6.8, 1.6, 3.4, 3.8, cor=(0, 0, 0, 0))
        p.elipse(6.8, 1.6, 3.4, 3.8, cor=(0, 0, 0, 0))
    elif tipo == "pc":                            # monitor + gabinete
        p.ret(-21, -14, 29, 21, 3, 2.6)
        p.linha(-6.5, 7, -6.5, 12, 2.6)
        p.linha(-12, 13.5, -1, 13.5, 2.6)
        p.ret(12, -16, 10, 31, 2.5, 2.6)
        p.linha(14.8, -10.5, 19.2, -10.5, 2.2)
        p.linha(14.8, -6, 19.2, -6, 2.2)
        p.circ(17, 8.5, 1.8)
    elif tipo == "caixa_som":                     # caixa de som: tweeter em cima, woofer embaixo
        p.ret(-13, -19, 26, 38, 5, 2.6)
        p.anel(0, 6.5, 7.8, 2.6)
        p.circ(0, 6.5, 2.4)
        p.anel(0, -9.5, 3.8, 2.2)
    elif tipo == "tela":                          # monitor simples
        p.ret(-19, -15, 38, 25, 3, 2.6)
        p.linha(0, 10, 0, 15, 2.6)
        p.linha(-8, 16, 8, 16, 2.6)
    elif tipo == "terminal":                      # PowerShell: janela com ">_"
        p.ret(-19, -16, 38, 32, 5, 2.6)
        p.linha(-19, -8, 19, -8, 2.2)
        p.traco([(-11, -1), (-4, 4), (-11, 9)], 2.8)
        p.linha(0, 10, 10, 10, 2.8)
    elif tipo == "captura":                       # print: cantos de recorte com o obturador no meio
        for sx in (-1, 1):
            for sy in (-1, 1):
                p.traco([(sx * 18, sy * 8), (sx * 18, sy * 16), (sx * 10, sy * 16)], 2.6)
        p.anel(0, 0, 7, 2.6)
        p.circ(0, 0, 2.2)
    elif tipo == "minimizar":                     # area de trabalho: monitor com seta para baixo
        p.ret(-19, -15, 38, 25, 3, 2.6)
        p.linha(0, 10, 0, 15, 2.6)
        p.linha(-8, 16, 8, 16, 2.6)
        p.linha(0, -9, 0, 1, 2.6)
        p.seta(0, 2, math.pi / 2, 6, 2.6)
    elif tipo in ("mic_cheio", "mic_cheio_off"):  # estilo cheio (aba Discord)
        p.ret(-7, -20, 14, 25, 7)
        p.arco_suave(0, -4, 12.5, 0, math.pi, 3)
        p.linha(0, 9, 0, 16, 3)
        p.linha(-7.5, 17, 7.5, 17, 3)
        if tipo.endswith("_off"):
            p.linha(-17, -18, 17, 18, 7, cor=(0, 0, 0, 0))   # vao em volta do risco
            p.linha(-17, -18, 17, 18, 3.2)
    elif tipo == "seta_voltar":                   # "<" das pilulas Voltar
        p.traco([(5, -12), (-6, 0), (5, 12)], 3.6)
    elif tipo in ("fone_cheio", "fone_cheio_off"):
        p.arco_suave(0, 3, 15.5, math.pi, 2 * math.pi, 3.2)
        p.ret(-20, 0, 10, 17, 4)
        p.ret(10, 0, 10, 17, 4)
        if tipo.endswith("_off"):
            p.linha(-17, -18, 17, 18, 7, cor=(0, 0, 0, 0))
            p.linha(-17, -18, 17, 18, 3.2)


def desenha_icone(sup, tipo, cx, cy, cor, e=1.0):
    p = Pincel(sup, cx, cy, e, cor)
    if tipo in ICONES_LINHA:
        return desenha_icone_linha(p, tipo)
    if tipo == "doom":
        p.circ(0, 0, 16, 2)
        p.circ(0, 0, 4)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p.linha(dx * 9, dy * 9, dx * 22, dy * 22, 2)
    elif tipo == "gb":
        p.ret(-14, -20, 28, 40, 4, 2)
        p.ret(-9, -15, 18, 13, 1)
        p.linha(-9, 9, -3, 9, 2)
        p.linha(-6, 6, -6, 12, 2)
        p.circ(6, 7, 2.2)
        p.circ(10, 12, 2.2)
    elif tipo == "c2":
        p.ret(-16, -11, 32, 24, 5, 2)          # cabeca (sem antena: camera em cima, como o C-2 v2)
        p.ret(-7, -19, 14, 8, 2, 2)
        p.circ(0, -15, 2, cor=LARANJA)
        p.ret(-10, -4, 6, 6, 1)                # olhos de LED quadrados
        p.ret(4, -4, 6, 6, 1)
        for i in (-6, -2, 2, 6):               # boca de LEDs
            p.ret(i - 1, 6, 3, 3)
        p.linha(-21, -3, -21, 5, 2)
        p.linha(20, -3, 20, 5, 2)
    elif tipo == "onibus":
        p.ret(-15, -19, 30, 34, 6, 2)                    # carroceria
        p.ret(-11, -14, 22, 13, 2)                       # para-brisa
        p.linha(-9, -17, 9, -17, 2)                      # letreiro
        p.circ(-8, 7, 3)                                 # farois
        p.circ(8, 7, 3)
        p.ret(-13, 15, 6, 5)                             # rodas
        p.ret(7, 15, 6, 5)
    elif tipo == "f1":
        p.linha(-14, -18, -14, 19, 2)                    # mastro
        for i in range(4):
            for j in range(3):
                x, y = -12 + i * 7, -17 + j * 7
                if (i + j) % 2 == 0:
                    p.ret(x, y, 7, 7)
        p.ret(-12, -17, 28, 21, 0, 1)
    elif tipo == "monitor":
        p.ret(-19, -16, 38, 26, 3, 2)
        p.linha(0, 10, 0, 16, 2)
        p.linha(-9, 17, 9, 17, 2)
        p.linha(-12, 3, -5, -4, 2)
        p.linha(-5, -4, 1, 1, 2)
        p.linha(1, 1, 11, -9, 2)
    elif tipo == "spotify":
        p.circ(0, 0, 19)
        for y, larg, w in ((-6, 12, 3.6), (1, 10, 3.0), (7.5, 8, 2.6)):
            p.arco(0, y + 12, larg + 2, 12, math.radians(52), math.radians(128), w, cor=(11, 15, 20))
    elif tipo in ("sp_ant", "sp_prox"):
        s = -1 if tipo == "sp_ant" else 1
        p.poli([(-9 * s, -11), (-9 * s, 11), (7 * s, 0)])
        p.ret(8 if s > 0 else -12, -11, 4, 22)
    elif tipo in ("sp_vol_menos", "sp_vol_mais", "sp_vol"):
        dx = -6 if tipo != "sp_vol" else 0
        p.ret(dx - 12, -5, 7, 10)
        p.poli([(dx - 6, -5), (dx + 3, -13), (dx + 3, 13), (dx - 6, 5)])
        if tipo == "sp_vol":
            p.arco(dx + 2, 0, 8, 9, math.radians(-50), math.radians(50), 2.4)
        else:
            p.linha(dx + 9, 0, dx + 19, 0, 3)
            if tipo == "sp_vol_mais":
                p.linha(dx + 14, -5, dx + 14, 5, 3)
    elif tipo in ("sp_menos", "sp_mais"):
        p.linha(-8, 0, 8, 0, 3)
        if tipo == "sp_mais":
            p.linha(0, -8, 0, 8, 3)
    elif tipo == "sp_tocar":
        p.poli([(-8, -13), (-8, 13), (13, 0)])
    elif tipo == "sp_pausa":
        p.ret(-10, -12, 7, 24, 1)
        p.ret(3, -12, 7, 24, 1)
    elif tipo == "noticias":
        p.ret(-16, -15, 32, 30, 3, 2)
        p.ret(-11, -10, 22, 5)                           # manchete
        p.linha(-11, -1, 11, -1, 2)
        p.linha(-11, 5, -1, 5, 2)
        p.linha(-11, 10, -1, 10, 2)
        p.ret(3, 3, 8, 8, 0, 2)                          # foto
    elif tipo == "aviao":
        forma = [(0, -19), (3, -13), (3, -4), (18, 5), (18, 9), (3, 5), (3, 12), (8, 16), (8, 19),
                 (0, 17), (-8, 19), (-8, 16), (-3, 12), (-3, 5), (-18, 9), (-18, 5), (-3, -4), (-3, -13)]
        a = math.radians(45)
        p.poli([(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in forma])
    elif tipo == "cotacao":
        p.linha(-18, 16, 18, 16, 2)                      # eixo
        p.linha(-18, 16, -18, -16, 2)
        p.linha(-13, 8, -5, 0, 2)
        p.linha(-5, 0, 2, 5, 2)
        p.linha(2, 5, 13, -8, 2)
        p.poli([(9, -11), (17, -13), (15, -5)])          # ponta da seta
        p.circ(10, 9, 5, 2, cor=AMARELO)                 # moeda
    elif tipo == "sistema":
        p.ret(-13, -13, 26, 26, 3, 2)
        p.ret(-6, -6, 12, 12, 1)
        for i in (-6, 0, 6):
            p.linha(i, -13, i, -19, 2)
            p.linha(i, 13, i, 18, 2)
            p.linha(-13, i, -19, i, 2)
            p.linha(13, i, 18, i, 2)
    elif tipo == "sobre":
        p.circ(0, 0, 18, 2)
        p.circ(0, -8, 3)
        p.ret(-2.5, -2, 5, 13, 1)
    elif tipo == "terminal":
        p.ret(-20, -15, 40, 30, 4, 2)
        p.linha(-12, -6, -5, 0, 2)
        p.linha(-5, 0, -12, 6, 2)
        p.linha(-1, 7, 11, 7, 2)
    elif tipo == "desligar":
        p.arco(0, 1, 16, 16, math.radians(125), math.radians(415), 2.5)
        p.linha(0, -19, 0, -3, 3)
    elif tipo == "reiniciar":
        p.arco(0, 0, 15, 15, math.radians(40), math.radians(330), 2.5)
        p.poli([(13, -14), (14, -3), (4, -6)])
    elif tipo == "voltar":
        p.linha(-14, 0, 14, 0, 3)
        p.linha(-14, 0, -4, -10, 3)
        p.linha(-14, 0, -4, 10, 3)
    elif tipo == "drone":
        for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            p.linha(0, 0, dx * 11, dy * 8, 2)
            p.elipse(dx * 13, dy * 9, 7, 3, 1)
        p.ret(-4, -3, 9, 7)
    elif tipo == "barco":
        p.poli([(-18, 4), (18, 4), (12, 12), (-12, 12)])
        p.linha(-2, 4, -2, -14, 2)
        p.poli([(0, -13), (12, 1), (0, 1)], 2)
        for x in range(-20, 20, 8):
            p.arco(x + 4, 16, 4, 3, math.pi, 2 * math.pi, 1)
    elif tipo == "rover":
        p.ret(-17, -6, 34, 12, 3, 2)
        p.linha(8, -6, 8, -14, 2)
        p.circ(8, -15, 3)
        for x in (-11, 0, 11):
            p.circ(x, 11, 5, 2)
    elif tipo == "controle":
        p.ret(-21, -11, 42, 24, 10)
        p.linha(-13, 1, -5, 1, 3, cor=(0, 0, 0, 0))
        p.linha(-9, -3, -9, 5, 3, cor=(0, 0, 0, 0))
        p.circ(7, -1, 3, cor=(0, 0, 0, 0))
        p.circ(13, 4, 3, cor=(0, 0, 0, 0))
    elif tipo == "foto":
        p.ret(-8, -17, 14, 7, 2)
        p.ret(-20, -11, 40, 28, 5)
        p.circ(0, 3, 10, cor=(0, 0, 0, 0))
        p.circ(0, 3, 6)
        p.circ(13, -5, 2, cor=(0, 0, 0, 0))
    elif tipo == "futebol":
        p.circ(0, 0, 18, 2.5)
        pts = [(math.cos(math.radians(-90 + i * 72)) * 7, math.sin(math.radians(-90 + i * 72)) * 7) for i in range(5)]
        p.poli(pts)
        for x, y in pts:
            p.linha(x, y, x * 2.0, y * 2.0, 2)
            p.circ(x * 2.35, y * 2.35, 4)          # gomos na borda
    elif tipo == "internet":
        p.arco(0, 6, 20, 20, math.radians(40), math.radians(140), 2.5)
        p.arco(0, 6, 13, 13, math.radians(40), math.radians(140), 2.5)
        p.arco(0, 6, 6, 6, math.radians(40), math.radians(140), 2.5)
        p.circ(0, 8, 3)
    elif tipo == "morse":
        p.circ(-14, -6, 4)
        p.ret(-6, -9, 20, 6, 3)
        p.circ(-14, 8, 4)
        p.circ(-3, 8, 4)
        p.ret(5, 5, 14, 6, 3)
    elif tipo == "relogio":
        p.circ(0, 0, 18, 2.5)
        p.linha(0, 0, 0, -11, 3)
        p.linha(0, 0, 8, 4, 3)
        p.circ(0, 0, 2.5)
    elif tipo in ("sol", "lua", "nuvem", "sol_nuvem", "lua_nuvem", "chuva", "garoa", "tempestade",
                  "neblina", "neve"):
        amarelo, branco, cinza = (255, 205, 70), (232, 238, 248), (170, 182, 204)
        if tipo in ("sol", "sol_nuvem"):
            cx0, cy0, r0 = (0, 0, 9) if tipo == "sol" else (-7, -7, 7)
            p.circ(cx0, cy0, r0, cor=amarelo)
            for i in range(8):
                a = i * math.pi / 4
                p.linha(cx0 + math.cos(a) * (r0 + 4), cy0 + math.sin(a) * (r0 + 4),
                        cx0 + math.cos(a) * (r0 + 8), cy0 + math.sin(a) * (r0 + 8), 2.2, cor=amarelo)
        if tipo in ("lua", "lua_nuvem"):
            cx0, cy0 = (0, 0) if tipo == "lua" else (-7, -8)
            p.circ(cx0, cy0, 11, cor=(240, 236, 200))
            p.circ(cx0 + 6, cy0 - 4, 9, cor=(0, 0, 0, 0))
        if tipo not in ("sol", "lua"):
            cor_n = cinza if tipo in ("chuva", "tempestade", "neblina") else branco
            dy = -4 if tipo in ("chuva", "garoa", "tempestade", "neve") else 2
            p.circ(-8, dy + 3, 8, cor=cor_n)
            p.circ(2, dy - 2, 10, cor=cor_n)
            p.circ(11, dy + 4, 7, cor=cor_n)
            p.ret(-16, dy + 3, 34, 9, 4, cor=cor_n)
            if tipo in ("chuva", "garoa"):
                for x in (-9, -1, 7, 15) if tipo == "chuva" else (-6, 4, 12):
                    p.linha(x, dy + 15, x - 3, dy + 22, 2, cor=(90, 190, 255))
            elif tipo == "tempestade":
                p.poli([(2, dy + 12), (-5, dy + 22), (0, dy + 22), (-3, dy + 30), (7, dy + 18), (2, dy + 18)],
                       cor=amarelo)
            elif tipo == "neve":
                for x in (-8, 1, 10):
                    p.circ(x, dy + 18, 2, cor=branco)
            elif tipo == "neblina":
                for i, y in enumerate((dy + 14, dy + 19)):
                    p.linha(-16 + i * 4, y, 16 + i * 2, y, 2, cor=cinza)
    elif tipo == "humanoide":
        p.circ(0, -13, 5, 2)
        p.ret(-7, -6, 14, 15, 3, 2)
        p.linha(-7, -4, -14, 6, 2)
        p.linha(7, -4, 14, 6, 2)
        p.linha(-4, 9, -5, 19, 2)
        p.linha(4, 9, 5, 19, 2)


PACOTE_ICONES = "/usr/local/share/lsa/icones.pak"   # icones prontos (Material Icons Round + logos), ver gera_pacote.py


def carrega_pacote():
    """nome -> (largura, altura, canais, bytes). Sem o arquivo, volta {} e ficam os icones desenhados."""
    import zlib
    d = {}
    try:
        with open(PACOTE_ICONES, "rb") as f:
            b = zlib.decompress(f.read())
        i = 0
        while i < len(b):
            nome, w, h, c = struct.unpack(">16sHHB", b[i:i + 21])
            i += 21
            d[nome.rstrip(b"\0").decode("ascii")] = (w, h, c, b[i:i + w * h * c])
            i += w * h * c
    except (IOError, OSError, ValueError, struct.error) as e:
        print("icones prontos indisponiveis:", e)
    return d


ICONES_PRONTOS = carrega_pacote()


def icone_pronto(tipo, cor, e=1.0):
    """Icone do pacote no mesmo quadrado de icone_suave (56*e): mascara pintada na cor, ou a imagem colorida."""
    import numpy
    w, h, c, dados = ICONES_PRONTOS[tipo]
    lado = max(8, int(56 * e))
    if c == 4:                                    # imagem colorida (icone do app Discord): ocupa o quadrado todo
        img, em = pygame.image.fromstring(dados, (w, h), "RGBA"), lado
    else:
        img = pygame.Surface((w, h), pygame.SRCALPHA, 32)
        img.fill(tuple(cor[:3]) + (255,))
        a = pygame.surfarray.pixels_alpha(img)
        a[:] = numpy.frombuffer(dados, numpy.uint8).reshape(h, w).T
        del a
        em = max(8, int(lado * 0.86))             # do tamanho dos desenhados (que usam +-20 de 28)
    try:
        img = pygame.transform.smoothscale(img, (em, em))
    except (pygame.error, ValueError):
        img = pygame.transform.scale(img, (em, em))
    out = pygame.Surface((lado, lado), pygame.SRCALPHA, 32)
    out.fill((0, 0, 0, 0))
    out.blit(img, ((lado - em) // 2, (lado - em) // 2))
    return out


def icone_suave(tipo, cor, e=1.0):
    if tipo in ICONES_PRONTOS:
        try:
            return icone_pronto(tipo, cor, e)
        except Exception as erro:                 # qualquer problema: cai no desenhado
            print("icone pronto", tipo, erro)
    """Icone desenhado em 2x e reduzido (antialias barato), com transparencia."""
    lado = int(56 * e)
    tela = pygame.Surface((lado * 2, lado * 2), pygame.SRCALPHA, 32)
    tela.fill((0, 0, 0, 0))
    desenha_icone(tela, tipo, lado, lado, cor, e * 2)
    try:
        return pygame.transform.smoothscale(tela, (lado, lado))
    except (pygame.error, ValueError):
        return pygame.transform.scale(tela, (lado, lado))


class Botao(object):
    def __init__(self, ret, chave, rotulo, icone=None, cor=None, sub="", estilo="bloco"):
        self.ret = pygame.Rect(ret)
        self.chave = chave
        self.rotulo = rotulo
        self.icone = icone
        self.cor = CIANO if cor is None else cor     # padrao: a cor do tema atual
        self.sub = sub
        self.estilo = estilo     # bloco (menu), barra (lista), simples (rodape)


class Tela(object):
    def __init__(self, saida):
        self.saida = saida
        self.tema = aplica_tema(le_tema())
        pygame.init()
        fbcon = os.environ.get("SDL_VIDEODRIVER") == "fbcon"
        self.sup = pygame.display.set_mode((W, H), pygame.FULLSCREEN if fbcon else 0, 16)
        pygame.display.set_caption("SangalliOS")
        try:
            pygame.mouse.set_visible(False)
        except pygame.error:
            pass
        self.f_lsa = fonte(40, True)
        self.f_rel = fonte(30, True)
        self.f_gra = fonte(24, True)
        self.f_med = fonte(16, True)
        self.f_txt = fonte(15)
        self.f_peq = fonte(12)
        self.f_peq_n = fonte(12, True)
        self.cache = {}
        self.icones = {}
        self.telas = {}
        self.modo = "inicio"
        self.confirma = None
        self.pagina = 0
        self.inicio_pag = ler_pagina_inicio()   # 0: Relogio/Sistema/Sobre  1: Jogos/C-2/Futebol
        self.moeda_sel = "USD"
        self.not_sel = 0
        self.not_assunto = 0
        self.av_vista = "mundo"
        self.f1_tab = "pilotos"
        self.f1_pil = 0                       # piloto mostrado na aba Pilotos
        self.f1_pil_cache = (None, [])
        self.f1_cache = (None, {})
        self.onibus_cache = (None, {})
        self.not_cache = (None, [])
        self.avioes_cache = (None, None, 0, 0)
        self.avioes_visto = 0
        self.aviso = None                     # (faixa, inicio) enquanto um aviso esta na tela
        try:
            self.aviso_mt = os.path.getmtime(AVISO_ARQ)   # aviso de antes de abrir nao aparece
        except OSError:
            self.aviso_mt = None
        self.arrasto = None                     # (x, y) onde o dedo encostou na tela inicial
        self.lista_roms = []
        self.foco = None
        self.info = {}
        self.info_em = 0
        self.cpu_ant = cpu_amostra()
        self.cpu = 0.0
        self.ip = ip_atual()
        self.ip_em = time.time()
        self.t0 = time.time()
        self.ultimo_uso = time.time()
        self.descanso = False
        self.c2_txt = c2_resumo()
        self.roms_cache = roms()
        self.fundo = self.monta_fundo()
        self.logo = imagem(LOGO, True)
        self.logo_peq = None
        if self.logo:
            lw, lh = self.logo.get_size()
            self.logo_peq = pygame.transform.smoothscale(self.logo, (lw * 18 // lh, 18))
            self.logo = pygame.transform.smoothscale(self.logo, (lw * 40 // lh, 40))
        self._sos_orig = (imagem(LOGO_SOS, True), imagem(LOGO_SOS_PEQ, True), imagem(LOGO_SOS_REL, True))
        self.pinta_logos()
        self.pucrs = imagem(PUCRS)
        self.pucrs_peq = imagem(PUCRS_PEQ)
        self.placa = BotoesPlaca(BOTOES_DEV)
        self.hw = None                    # buzzer e LEDs (placa.py, mesma pasta)
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import placa
            self.placa_mod = placa
            self.hw = placa.Placa()
        except Exception as ex:
            print("sem buzzer/LEDs:", ex, file=sys.stderr)
        if self.hw is not None and getattr(self.hw, "leds", None) is not None:
            import threading
            t = threading.Thread(target=self._leds_laco)
            t.daemon = True
            t.start()
        self.morse_txt = "LSA"
        self.morse_pos = -1
        self.morse_tocando = False
        self.morse_parar = False
        self.base = pygame.Surface((W, H))
        self.chave_base = None
        self.chave_tela = None
        self.gal_em = 0
        self.mascote = None
        self.faixa = self.brilho = None
        self.blocos = {}
        self.kernel = cmd(["uname", "-r"])
        # Wi-Fi (Sistema > Internet > Wi-Fi); a rede fica em lsa_wifi.py, rodando em threads
        self.wifi_redes = []
        self.wifi_salvas = {}
        self.wifi_st = {}
        self.wifi_msg = ""
        self.wifi_msg_cor = CINZA
        self.wifi_ver = 0                 # muda quando uma thread traz dado novo (redesenha)
        self.wifi_buscando = False
        self.wifi_conectando = False
        self.wifi_busca_em = 0
        self.wifi_st_em = 0
        self.wifi_falhou = set()          # redes salvas que nao conectaram: pedem a senha de novo
        self.wifi_alvo = None
        self.wifi_senha = ""
        self.wifi_maiusc = False
        self.wifi_simb = False
        self.wifi_mostra = False
        self.wifi_aviso_senha = ""

    # ---- util
    def texto(self, txt, f, cor):
        k = (txt, id(f), cor)
        s = self.cache.get(k)
        if s is None:
            if len(self.cache) > 300:
                self.cache.clear()
            s = self.cache[k] = f.render(txt, True, cor)
        return s

    def escreve(self, txt, f, cor, pos, alinha="esq", sup=None):
        s = self.texto(txt, f, cor)
        x, y = pos
        if alinha == "centro":
            x -= s.get_width() // 2
        elif alinha == "dir":
            x -= s.get_width()
        (sup or self.sup).blit(s, (x, y))
        return s.get_width()

    def icone(self, tipo, cor, e=1.0):
        k = (tipo, cor, e)
        if k not in self.icones:
            self.icones[k] = icone_suave(tipo, cor, e)
        return self.icones[k]

    def poe_icone(self, sup, tipo, cx, cy, cor, e=1.0):
        s = self.icone(tipo, cor, e)
        sup.blit(s, (cx - s.get_width() // 2, cy - s.get_height() // 2))

    def monta_fundo(self):
        f = pygame.Surface((W, H))
        # gradiente escuro + grade fina (fica parado, montado uma vez)
        for y in range(H):
            f.fill(mistura(FUNDO, tuple(c * 55 // 100 for c in FUNDO), y / float(H)), (0, y, W, 1))
        return f

    def salva_tela(self):
        """Grava a tela atual em RGB565 (formato do /dev/fb0) para o script mostrar."""
        try:
            s16 = pygame.Surface((W, H), 0, 16, (0xF800, 0x07E0, 0x001F, 0))
            s16.blit(self.sup, (0, 0))
            dados = s16.get_buffer().raw
            pitch = s16.get_pitch()
            if pitch != W * 2:
                dados = b"".join(dados[y * pitch:y * pitch + W * 2] for y in range(H))
            with open(TELA_RAW, "wb") as f:
                f.write(dados)
        except (pygame.error, IOError, OSError, AttributeError, ValueError):
            pass

    def sai(self, acao):
        aviso = {"doom": ("doom", "Abrindo Doom...", "K7 ou K8 voltam para o menu do LSA."),
                 "c2": ("c2", "Acordando o C-2...", "K7 ou K8 voltam para o menu do LSA."),
                 "desligar": ("desligar", "Desligando...", "Espere uns 20 segundos antes de tirar da tomada."),
                 "reiniciar": ("reiniciar", "Reiniciando...", "O SangalliOS volta sozinho.")}.get(acao)
        if acao.startswith("gb:"):
            aviso = ("gb", "Abrindo %s..." % nome_rom(acao[3:]), "K7 ou K8 voltam para o menu do LSA.")
        if aviso:
            self.carregando(*aviso)
            self.salva_tela()
        if self.hw is not None:
            self.morse_tocando = True             # para o laco dos LEDs antes de apagar
            self.hw.todos_leds(False)
        try:
            with open(PAG_ARQ, "w") as f:
                f.write("%d\n" % self.inicio_pag)
        except (IOError, OSError):
            pass
        with open(self.saida, "w") as f:
            f.write(acao + "\n")
        raise SystemExit

    def _leds_laco(self):
        """LEDs como luz ambiente: respiram (do meio para fora) com musica tocando, o par do meio
        fica aceso com ela pausada e tudo apaga sem musica. O Morse tem prioridade."""
        RESPIRA = [(), (1, 2), (0, 1, 2, 3), (1, 2)]
        passo, atual = 0, None
        while True:
            time.sleep(0.4)
            try:
                if getattr(self, "morse_tocando", False):
                    atual = None
                    continue
                e = self.sp_estado()
                if e.get("ok") and e.get("aberto") and e.get("titulo"):
                    if e.get("tocando"):
                        acesos = RESPIRA[passo % len(RESPIRA)]
                        passo += 1
                    else:
                        acesos = (1, 2)
                else:
                    acesos = ()
                if acesos != atual:
                    for n in range(4):
                        if atual is None or (n in acesos) != (n in atual):
                            self.hw.led(n, n in acesos)
                    atual = acesos
            except Exception as ex:
                print("leds:", ex, file=sys.stderr)
                time.sleep(5)

    # ---- cabecalho
    def cab_y(self):
        """Altura do topo: fino na tela inicial, normal (com titulo) no resto."""
        return CAB_INI if self.modo == "inicio" else CAB_ALT

    def cabecalho(self, sup, titulo=None):
        sup.fill(CAB, (0, 0, W, self.cab_y()))
        x0 = 16
        if titulo and MINIMAL:
            # minimal: logo so na tela inicial; nos apps fica so o titulo, centrado no topo
            ty = max(4, (self.cab_y() - self.f_gra.get_height()) // 2)
            self.escreve(titulo, self.f_gra, CAB_TXT, (x0, ty), sup=sup)
        elif titulo:
            self.marca(sup, x0, 12, self.f_med, self.sos_peq)
            self.escreve(titulo, self.f_gra, CAB_TXT, (x0, 37), sup=sup)
        elif not MINIMAL or self.modo == "inicio":
            self.marca(sup, x0, 8, self.f_lsa, self.sos_logo)
        if not (MINIMAL and self.modo == "inicio"):
            self.linha_topo(sup, 0)

    def marca(self, sup, x, y, f, logo=None):
        """Logo do SangalliOS (imagem); se faltar o arquivo, escreve o nome."""
        if logo is not None:
            sup.blit(logo, (x, y))
            return logo.get_width()
        larg = self.escreve(MARCA, f, CAB_TXT, (x, y), sup=sup)
        return larg + self.escreve(MARCA_OS, f, MARCA_COR, (x + larg + 1, y), sup=sup) + 1

    def relogio_inicio(self, sup):
        """Topo da tela inicial: hora a direita; saudacao + data e a pilula de status no meio."""
        if MINIMAL:
            return self.relogio_inicio_minimal(sup)
        agora = time.time()
        sup.fill(CAB, (205, 0, W - 205, CAB_INI))
        if agora > RELOGIO_OK:
            lt = time.localtime(agora)
            hora = time.strftime("%H:%M", lt)
            data = "%s, %d %s" % (DIAS[lt.tm_wday], lt.tm_mday, MESES[lt.tm_mon - 1])
        else:
            hora, data = "--:--", "acertando hora"
        xr = W - 14 - self.escreve(hora, self.f_rel, CAB_TXT, (W - 14, 9), "dir", sup) - 14
        w2 = self.escreve(data, self.f_peq, CAB_CINZA, (xr, 8), "dir", sup)
        self.escreve(saudacao().rstrip("!") + "  ·  ", self.f_peq_n, CAB_TXT, (xr - w2, 8), "dir", sup)
        cy = 37
        x0 = self.status_pilula(sup, xr - 10, cy, False)
        pil = pygame.Rect(x0 - 6, cy - 12, xr - x0 + 6, 24)
        ret_arredondado(sup, (24, 31, 40), pil, 12)
        ret_arredondado(sup, (42, 52, 64), pil, 12, 1)
        self.status_pilula(sup, xr - 10, cy, True)

    def relogio_inicio_minimal(self, sup):
        """Topo minimal: logo SangalliOS a esquerda (desenhada pelo cabecalho); hora grande a
        direita com saudacao e data ao lado; status solto entre a logo e a hora."""
        agora = time.time()
        sup.fill(CAB, (205, 0, W - 205, CAB_INI))
        if agora > RELOGIO_OK:
            lt = time.localtime(agora)
            hora = time.strftime("%H:%M", lt)
            data = "%s, %d %s" % (DIAS[lt.tm_wday], lt.tm_mday, MESES[lt.tm_mon - 1])
        else:
            hora, data = "--:--", "acertando hora"
        xr = W - 16 - self.escreve(hora, self.f_rel, CAB_TXT, (W - 16, 10), "dir", sup) - 12
        w1 = self.escreve(saudacao().rstrip("!"), self.f_peq_n, CAB_TXT, (xr, 13), "dir", sup)
        w2 = self.escreve(data, self.f_peq, CAB_CINZA, (xr, 29), "dir", sup)
        xs = xr - max(w1, w2) - 12
        if self.status_pilula(sup, xs, 27, False) >= 210:
            self.status_pilula(sup, xs, 27, True)

    def status_pilula(self, sup, xd, cy, desenha):
        """Itens de status da direita para a esquerda; devolve onde terminaram (desenha=False so mede)."""
        v = self.vivos()
        x = xd
        c = v["clima"]
        if c.get("temp") is not None:
            t = "%d°" % round(c["temp"])
            if desenha:
                self.escreve(t, self.f_peq_n, CAB_TXT, (x, cy - 8), "dir", sup)
            x -= self.f_peq_n.size(t)[0] + 9
        if v["wifi"] is not None:
            t = "%d%%" % v["wifi"]
            if desenha:
                self.escreve(t, self.f_peq, CAB_CINZA, (x, cy - 7), "dir", sup)
            x -= self.f_peq.size(t)[0] + 19
            if desenha:
                self.barras_wifi(sup, x, cy + 6, v["wifi"], CIANO)
            x -= 8
        elif not self.ip:
            if desenha:
                self.escreve("sem rede", self.f_peq, VERMELHO, (x, cy - 7), "dir", sup)
            x -= self.f_peq.size("sem rede")[0] + 9
        if desenha:
            ok = self.ip and v["em_dia"]
            pygame.draw.circle(sup, CIANO if ok else LARANJA, (x - 2, cy), 3)
        x -= 10
        pc_ok, tocando, quente = self.status_topo()
        for mostra, tipo, cor in ((True, "monitor", CIANO if pc_ok else (64, 74, 86)),
                                  (tocando, "nota", SPOTIFY_VERDE), (quente, "termometro", VERMELHO)):
            if mostra:
                if desenha:
                    self.poe_icone(sup, tipo, x - 9, cy, cor, 0.38)
                x -= 22
        return x + 4

    def relogio(self, sup):
        agora = time.time()
        if self.modo == "inicio":
            return self.relogio_inicio(sup)
        sup.fill(CAB, (W - 110, 0, 110, CAB_ALT))
        if agora > RELOGIO_OK:
            lt = time.localtime(agora)
            self.escreve(time.strftime("%H:%M", lt), self.f_rel, CAB_TXT, (W - 16, 4), "dir", sup)
            data = "%s, %d %s" % (DIAS[lt.tm_wday], lt.tm_mday, MESES[lt.tm_mon - 1])
            self.escreve(data, self.f_peq, CAB_CINZA, (W - 16, 38), "dir", sup)
        else:
            self.escreve("--:--", self.f_rel, CAB_CINZA, (W - 16, 4), "dir", sup)
            self.escreve("acertando hora", self.f_peq, CAB_CINZA, (W - 16, 38), "dir", sup)
        # barra de status: dados em dia (ponto), Wi-Fi e temperatura de fora
        v = self.vivos()
        x = W - 16
        c = v["clima"]
        if c.get("temp") is not None:
            x -= self.escreve("%d°" % round(c["temp"]), self.f_peq_n, CAB_TXT, (x, 54), "dir", sup) + 10
        if v["wifi"] is not None:
            x -= self.escreve("%d%%" % v["wifi"], self.f_peq, CAB_CINZA, (x, 54), "dir", sup) + 19
            self.barras_wifi(sup, x, 67, v["wifi"], CIANO)
            x -= 8
        elif not self.ip:
            x -= self.escreve("sem rede", self.f_peq, VERMELHO, (x, 54), "dir", sup) + 10
        ok = self.ip and v["em_dia"]
        pygame.draw.circle(sup, CIANO if ok else LARANJA, (x - 2, 61), 3)
        # PC conectado, musica tocando e temperatura alta (da direita para a esquerda)
        pc_ok, tocando, quente = self.status_topo()
        x -= 14
        for mostra, tipo, cor in ((True, "monitor", CIANO if pc_ok else (64, 74, 86)),
                                  (tocando, "nota", SPOTIFY_VERDE), (quente, "termometro", VERMELHO)):
            if mostra:
                self.poe_icone(sup, tipo, x - 9, 61, cor, 0.38)
                x -= 23

    def status_topo(self):
        """(PC conectado, musica tocando, CPU ou GPU a 80 graus ou mais) para os icones do topo."""
        e = self.sp_estado()
        pc_ok = bool(e.get("ok"))
        d = self.pc_dados()
        quente = False
        if d.get("ok") and time.time() - getattr(self, "_pc_em", 0) < 30:
            t = [(d.get(k) or {}).get("temp") for k in ("cpu", "gpu")]
            quente = max([v for v in t if v is not None] or [0]) >= 80
        return pc_ok, bool(pc_ok and e.get("tocando")), quente

    def linha_topo(self, sup, agora):
        """Faixa azul sob o topo com um brilho que corre (duas imagens prontas, 480x2).
        Minimal: some na tela inicial e fica parada (sem brilho) nos apps."""
        if MINIMAL:
            if self.modo == "inicio":
                return
            agora = 0
        if self.faixa is None:
            self.faixa = pygame.Surface((W, 2))
            for x in range(0, W, 4):
                self.faixa.fill(mistura(AZUL_PUC, AZUL_PUC_CLARO, x / W), (x, 0, 4, 2))
            self.brilho = pygame.Surface((80, 2))
            for x in range(0, 80, 2):
                self.brilho.fill(mistura(AZUL_PUC_CLARO, (255, 255, 255), 1 - abs(x - 40) / 40.0), (x, 0, 2, 2))
        y = self.cab_y()
        sup.blit(self.faixa, (0, y))
        if agora:
            pos = int(((agora - self.t0) % 4.0) / 4.0 * (W + 160)) - 80
            sup.blit(self.brilho, (pos, y))

    def radar(self, cx, cy, agora):
        """Simbolo animado: radar varrendo com um alvo (sistema autonomo 'vendo')."""
        sup = self.sup
        r = 26
        pygame.draw.circle(sup, (230, 236, 244), (cx, cy), 30)
        pygame.draw.circle(sup, (14, 30, 48), (cx, cy), r)
        pygame.draw.circle(sup, CIANO_ESC, (cx, cy), r, 1)
        pygame.draw.circle(sup, CIANO_ESC, (cx, cy), r * 2 // 3, 1)
        pygame.draw.circle(sup, CIANO_ESC, (cx, cy), r // 3, 1)
        ang = (agora - self.t0) * 2.2
        for i in range(5):
            a = ang - i * 0.12
            c = tuple(int(v * (1 - i / 5.0)) for v in CIANO)
            pygame.draw.line(sup, c, (cx, cy), (cx + int(math.cos(a) * r), cy + int(math.sin(a) * r)), 2)
        alvo_a = 0.9
        dif = (ang - alvo_a) % (2 * math.pi)
        brilho = max(0.25, 1 - dif / 2.5)
        cor = tuple(int(v * brilho) for v in LARANJA)
        pygame.draw.circle(sup, cor, (cx + int(math.cos(alvo_a) * r * 0.6), cy + int(math.sin(alvo_a) * r * 0.6)), 3)

    # ---- botoes
    def desenha_botao(self, sup, b, apertado=False):
        """Botao pronto em cache (com o fundo de tras dos cantos); montar um leva ~50 ms na placa."""
        afunda = apertado and b.estilo in AFUNDA and self.modo != "galeria"
        k = (b.ret.topleft, b.ret.size, b.chave, b.rotulo, b.icone, b.sub, b.estilo, b.cor, apertado,
             self.confirma is not None, afunda)
        s = self.blocos.get(k)
        if s is None:
            s = pygame.Surface(b.ret.size)
            # apertado e menor que o normal: o fundo atras tem que ser o limpo, nao o botao de antes
            s.blit(self.fundo if afunda else sup, (0, 0), b.ret)
            b2 = Botao((0, 0) + b.ret.size, b.chave, b.rotulo, b.icone, b.cor, b.sub, b.estilo)
            self.desenha_botao_agora(s, b2, apertado)
            if len(self.blocos) > 80:
                self.blocos.clear()
            self.blocos[k] = s
        sup.blit(s, b.ret.topleft)

    def circulo_suave(self, cor, diam):
        """Circulo cheio com borda suavizada (desenhado em 2x e reduzido), em cache."""
        k = ("circulo", tuple(cor), diam)
        c = self.icones.get(k)
        if c is None:
            g = pygame.Surface((diam * 2, diam * 2), pygame.SRCALPHA, 32)
            g.fill((0, 0, 0, 0))
            pygame.draw.circle(g, cor, (diam, diam), diam)
            c = self.icones[k] = pygame.transform.smoothscale(g, (diam, diam))
        return c

    def desenha_botao_sp(self, sup, b, apertado):
        """Botoes da aba Spotify."""
        r = b.ret
        if b.estilo == "sp_play":
            cor = mistura(SPOTIFY_VERDE, (0, 0, 0), 0.25) if apertado else SPOTIFY_VERDE
            d = min(r.w, r.h)
            sup.blit(self.circulo_suave(cor, d), (r.centerx - d // 2, r.centery - d // 2))
            # o triangulo do play fica opticamente centralizado um pouco para a direita
            self.poe_icone(sup, b.icone, r.centerx + (2 if b.icone == "sp_tocar" else 0), r.centery, FUNDO, 0.7)
        elif b.estilo.startswith("sp_letra"):          # pilula "Letra": verde cheia quando a letra esta na tela
            ativo = b.estilo == "sp_letra_on"          # (estilo no nome: o cache dos botoes separa os dois)
            fundo = SPOTIFY_VERDE if ativo else SP_PILULA
            if apertado:
                fundo = mistura(fundo, (0, 0, 0), 0.3) if ativo else (44, 54, 66)
            ret_arredondado(sup, fundo, r, r.h // 2)
            if not ativo:
                ret_arredondado(sup, BORDA, r, r.h // 2, 1)
            self.escreve(b.rotulo, self.f_peq_n, FUNDO if ativo else BRANCO, (r.centerx, r.centery - 8), "centro",
                         sup)
        elif b.estilo == "sp_icone":
            if apertado:
                d = min(r.w, r.h)
                sup.blit(self.circulo_suave((44, 54, 66), d), (r.centerx - d // 2, r.centery - d // 2))
            self.poe_icone(sup, b.icone, r.centerx, r.centery, b.cor, 0.66)
        else:                                          # metade esquerda / direita da pilula do volume
            esq = b.estilo == "sp_pil_esq"
            ext = pygame.Rect(r.x if esq else r.x - r.h, r.y, r.w + r.h, r.h)
            clip = sup.get_clip()
            sup.set_clip(r)
            ret_arredondado(sup, (44, 54, 66) if apertado else SP_PILULA, ext, r.h // 2)
            ret_arredondado(sup, BORDA, ext, r.h // 2, 1)
            sup.set_clip(clip)
            self.poe_icone(sup, b.icone, r.centerx + (2 if esq else -2), r.centery, b.cor, 0.5)

    def desenha_botao_agora(self, sup, b, apertado=False):
        r = b.ret
        if b.estilo.startswith("sp_"):
            return self.desenha_botao_sp(sup, b, apertado)
        if MINIMAL and b.estilo in ("vivo", "mini", "destaque"):
            # cartao liso: sem borda, degrade, brilho nem icone; um pontinho na cor do app e o nome
            ret_arredondado(sup, CARTAO_ON if apertado else CARTAO, r, 12)
            pygame.draw.circle(sup, b.cor, (r.x + 14, r.y + 16), 3)
            self.escreve(b.rotulo.upper(), self.f_peq_n, (138, 148, 160), (r.x + 24, r.y + 9), sup=sup)
            return
        if apertado and b.estilo in AFUNDA and not getattr(b, "afundado", False) and r.w > 12 and r.h > 12:
            # toque: o botao afunda 2 px e acende a borda, com um brilho fraco em volta
            b2 = Botao(r.inflate(-4, -4), b.chave, b.rotulo, b.icone, b.cor, b.sub, b.estilo)
            b2.afundado = True
            self.desenha_botao_agora(sup, b2, True)
            raio = 14 if b.estilo in ("vivo", "mini", "destaque") else (12 if b.estilo in ("bloco", "compacto") else 10)
            ret_arredondado(sup, mistura(FUNDO, b.cor, 0.35), r.inflate(-1, -1), raio + 1, 1)
            ret_arredondado(sup, mistura(b.cor, BRANCO, 0.2), b2.ret, raio, 2)
            return
        if b.estilo == "bloco":
            ret_gradiente(sup, r, GRAD_CIMA_ON if apertado else GRAD_CIMA,
                          GRAD_BAIXO_ON if apertado else GRAD_BAIXO, 12)
            ret_arredondado(sup, mistura(BORDA, b.cor, 0.6) if apertado else (44, 54, 66), r, 12, 1)
            alto = r.h > 100
            self.poe_icone(sup, b.icone, r.centerx, r.y + (50 if alto else 34), b.cor, 1.45 if alto else 1.1)
            if b.sub:
                self.escreve(b.rotulo, self.f_med, BRANCO, (r.centerx, r.bottom - 42), "centro", sup)
                self.escreve(b.sub, self.f_peq, CINZA, (r.centerx, r.bottom - 22), "centro", sup)
            else:
                self.escreve(b.rotulo, self.f_med, BRANCO, (r.centerx, r.bottom - 28), "centro", sup)
        elif b.estilo == "compacto":
            ret_gradiente(sup, r, GRAD_CIMA_ON if apertado else GRAD_CIMA,
                          GRAD_BAIXO_ON if apertado else GRAD_BAIXO, 12)
            ret_arredondado(sup, mistura(BORDA, b.cor, 0.6) if apertado else (44, 54, 66), r, 12, 1)
            self.poe_icone(sup, b.icone, r.x + 32, r.centery, b.cor, 0.85)
            x = r.x + 60
            if b.sub:
                self.escreve(b.rotulo, self.f_med, BRANCO, (x, r.centery - 19), sup=sup)
                sub = b.sub
                if self.f_peq.size(sub)[0] > r.right - x - 6:
                    while self.f_peq.size(sub + "...")[0] > r.right - x - 6 and len(sub) > 1:
                        sub = sub[:-1]
                    sub = sub.rstrip() + "..."
                self.escreve(sub, self.f_peq, CINZA, (x, r.centery + 3), sup=sup)
            else:
                self.escreve(b.rotulo, self.f_med, BRANCO, (x, r.centery - 10), sup=sup)
        elif b.estilo == "nada":                       # area tocavel sem desenho (conteudo ao vivo por cima)
            return
        elif b.estilo == "tema":                       # pilula de cor na tela Sistema
            sel = b.sub == "sel"
            ret_arredondado(sup, mistura((24, 31, 40), b.cor, 0.3 if (sel or apertado) else 0.0), r, r.h // 2)
            ret_arredondado(sup, b.cor if sel else (52, 64, 78), r, r.h // 2, 2 if sel else 1)
            sup.blit(self.circulo_suave(b.cor, 12), (r.x + 7, r.centery - 6))
            self.escreve(b.rotulo, self.f_peq_n if sel else self.f_peq, BRANCO if sel else CINZA,
                         (r.x + 24, r.centery - 8), sup=sup)
        elif b.estilo in ("vivo", "mini", "destaque"):  # bloco da tela inicial: rotulo pequeno; o resto e ao vivo
            # fundo levemente tingido com a cor do app (o destaque tem um tema proprio)
            if b.estilo == "destaque" and b.sub in DESTAQUE_TEMA:
                cima, baixo = DESTAQUE_TEMA[b.sub][:2]
            else:
                cima, baixo = mistura(GRAD_CIMA, b.cor, 0.13), mistura(GRAD_BAIXO, b.cor, 0.05)
            if apertado:
                cima, baixo = mistura(cima, b.cor, 0.25), mistura(baixo, b.cor, 0.18)
            ret_gradiente(sup, r, cima, baixo, 14)
            ret_arredondado(sup, mistura((44, 54, 66), b.cor, 0.6 if apertado else 0.3), r, 14, 1)
            sup.blit(self.circulo_suave(mistura(cima, b.cor, 0.3), 26), (r.x + 6, r.y + 3))
            self.poe_icone(sup, b.icone, r.x + 19, r.y + 16, b.cor, 0.42)
            self.escreve(b.rotulo.upper(), self.f_peq_n, mistura((170, 180, 192), b.cor, 0.25), (r.x + 37, r.y + 9),
                         sup=sup)
        elif b.estilo == "vazio":
            ret_gradiente(sup, r, GRAD_CIMA_ON if apertado else GRAD_CIMA,
                          GRAD_BAIXO_ON if apertado else GRAD_BAIXO, 10)
            ret_arredondado(sup, (44, 54, 66), r, 10, 1)
        elif b.estilo == "barra":
            ret_gradiente(sup, r, GRAD_CIMA_ON if apertado else GRAD_CIMA,
                          GRAD_BAIXO_ON if apertado else GRAD_BAIXO, 10)
            ret_arredondado(sup, BORDA, r, 10, 1)
            if b.icone:
                self.poe_icone(sup, b.icone, r.x + 24, r.centery, b.cor, 0.6)
            s = self.texto(b.rotulo, self.f_med, BRANCO)
            sup.blit(s, (r.x + 48, r.centery - s.get_height() // 2))
            self.escreve("›", self.f_gra, CINZA, (r.right - 14, r.centery - 15), "dir", sup)
        else:
            ret_gradiente(sup, r, GRAD_CIMA_ON if apertado else GRAD_CIMA,
                          GRAD_BAIXO_ON if apertado else GRAD_BAIXO, 10)
            ret_arredondado(sup, mistura(BORDA, b.cor, 0.35), r, 10, 1)
            s = self.texto(b.rotulo, self.f_med, b.cor)
            larg = s.get_width()
            x = r.centerx - larg // 2
            if b.icone:
                ic = self.icone(b.icone, b.cor, 0.5)
                x += ic.get_width() // 2 - 2
                sup.blit(ic, (x - ic.get_width() - 2, r.centery - ic.get_height() // 2))
            sup.blit(s, (x, r.centery - s.get_height() // 2))

    # ---- telas
    def botoes(self):
        if self.confirma:
            return [Botao((92, 196, 140, 44), "nao", "Cancelar", "voltar", BRANCO, estilo="simples"),
                    Botao((248, 196, 140, 44), "sim", self.confirma[1], self.confirma[3], VERMELHO,
                          estilo="simples")]
        if self.modo == "inicio":
            n = len(self.roms_cache)
            gb_sub = nome_rom(self.roms_cache[0]) if n == 1 else ("%d jogos" % n if n else "sem jogos")
            ic = APP_COR               # cada app com a sua cor
            paginas = [[("relogio", "Relógio", "relogio", ic["relogio"], "e clima"),
                        ("futebol", "Futebol", "futebol", ic["futebol"], "Grêmio e Inter"),
                        ("f1", "F1", "f1", ic["f1"], "corridas"),
                        ("cotacao", "Cotação", "cotacao", ic["cotacao"], "dólar e euro"),
                        ("noticias", "Notícias", "noticias", ic["noticias"], "manchetes g1"),
                        ("sistema", "Sistema", "sistema", ic["sistema"], "Wi-Fi e desligar")],
                       [("spotify", "Spotify", "spotify", SPOTIFY_VERDE, "no PC")],
                       [("pc", "Monitor do PC", "monitor", ACENTO_SUAVE, "")]]
            pag = paginas[min(self.inicio_pag, len(paginas) - 1)]
            if self.inicio_pag == 0:      # destaque grande a esquerda; os outros apps compactos a direita
                dest = self.destaque_atual()
                info = dict((k, (rot, ic_, cor)) for k, rot, ic_, cor, _sub in pag)
                rot_d = {"relogio": "Clima agora", "futebol": "Futebol", "f1": "Fórmula 1"}[dest]
                tema = self.tema_destaque(dest)
                out = [Botao((10, INI_Y, 222, INI_ALT), dest, rot_d, info[dest][1], DESTAQUE_TEMA[tema][2], tema,
                             estilo="destaque")]
                minis = ["relogio" if k == dest else k for k in ("futebol", "f1", "cotacao", "sistema")]
                for i, k in enumerate(minis + ["noticias"]):
                    rot, ic_, cor = info[k]
                    r = (240 + (i % 2) * 119, INI_Y + (i // 2) * 66, 111, 58) if i < 4 else \
                        (240, INI_Y + 132, 230, 58)
                    out.append(Botao(r, k, rot, ic_, cor, estilo="mini"))
                return out
            if self.inicio_pag == 1:      # pagina do Spotify: um bloco so, com capa grande
                return [Botao((10, INI_Y, 460, INI_ALT), "spotify", "Spotify", "spotify", SPOTIFY_VERDE, estilo="vivo")]
            if self.inicio_pag == 2:      # pagina so do monitor: o painel todo abre a tela cheia
                return [Botao(PC_PAGINA, "pc", "Monitor do PC", "monitor", ACENTO_SUAVE, estilo="nada")]
            if self.inicio_pag == 3:      # botao grande de ligar o PC
                return [Botao((10, INI_Y, 460, INI_ALT), "ligarpc", "Ligar o PC", "desligar", estilo="nada")]
            if self.inicio_pag == 4:      # dois cartoes: Atalhos do PC e Discord (o aquario saiu daqui)
                return [Botao((10, INI_Y, 226, INI_ALT), "atalhos", "Atalhos do PC", "pc", estilo="nada"),
                        Botao((244, INI_Y, 226, INI_ALT), "discord", "Discord", "discord", DISCORD_COR, estilo="nada")]
            if len(pag) > 4:              # grade 3 x 2 com icone ao lado do nome
                out = []
                for i, (k, rot, ic, cor, sub) in enumerate(pag):
                    na_linha = min(3, len(pag) - (i // 3) * 3)          # ultima linha incompleta: centralizada
                    x0 = 10 + (3 - na_linha) * 78
                    out.append(Botao((x0 + (i % 3) * 156, 84 + (i // 3) * 94, 148, 88), k, rot, ic, cor, sub,
                                     estilo="vivo"))
                return out
            gap = 8
            bw = (W - 20 - gap * (len(pag) - 1)) // len(pag)   # 3 por pagina: 148 px; 4: 109 px
            return [Botao((10 + i * (bw + gap), 86, bw, 136), k, rot, ic, cor, sub)
                    for i, (k, rot, ic, cor, sub) in enumerate(pag)]
        if self.modo == "jogos":
            n = len(self.roms_cache)
            gb_sub = nome_rom(self.roms_cache[0]) if n == 1 else ("%d jogos" % n if n else "sem jogos")
            ic = ACENTO_SUAVE
            return [Botao((10, 86, 148, 132), "doom", "Doom", "doom", ic, "shareware"),
                    Botao((166, 86, 148, 132), "gb", "Game Boy", "gb", ic, gb_sub),
                    Botao((322, 86, 148, 132), "morse", "Morse", "morse", ic, "buzzer e LEDs"),
                    Botao((10, 226, 148, 40), "voltar", "Voltar", "voltar", BRANCO, estilo="simples")]
        if self.modo == "morse":
            out = []
            linhas = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"]
            for j, linha in enumerate(linhas):
                for i, c in enumerate(linha):
                    out.append(Botao((5 + i * 47, 128 + j * 34, 44, 30), "tecla:" + c, c, cor=BRANCO,
                                     estilo="simples"))
            out.append(Botao((5 + 9 * 47, 162, 44, 30), "apaga", "←", cor=LARANJA, estilo="simples"))
            out.append(Botao((5 + 7 * 47, 196, 91, 30), "espaco", "espaço", cor=CINZA, estilo="simples"))
            out.append(Botao((5 + 9 * 47, 196, 44, 30), "limpa", "C", cor=LARANJA, estilo="simples"))
            out.append(Botao((5, 232, 110, 36), "voltar", "Voltar", "voltar", BRANCO, estilo="simples"))
            out.append(Botao((123, 232, 70, 36), "frase:SOS", "SOS", cor=CIANO, estilo="simples"))
            out.append(Botao((201, 232, 70, 36), "frase:LSA", "LSA", cor=CIANO, estilo="simples"))
            out.append(Botao((279, 232, 70, 36), "frase:OLA", "OLÁ", cor=CIANO, estilo="simples"))
            out.append(Botao((357, 232, 118, 36), "tocar", "Parar" if self.morse_tocando else "Tocar",
                             "desligar" if self.morse_tocando else "morse", VERDE, estilo="simples"))
            return out
        if self.modo == "sistema":
            bw = 88
            return [Botao((8 + i * (bw + 6), 226, bw, 40), k, rot, None, cor, estilo="simples")
                    for i, (k, rot, cor) in enumerate(
                        [("voltar", "Voltar", BRANCO), ("internet", "Internet", CIANO),
                         ("terminal", "Terminal", CIANO), ("reiniciar", "Reiniciar", LARANJA),
                         ("desligar", "Desligar", VERMELHO)])] + \
                [Botao((54 + i * 104, 199, 98, 24), "tema:" + t[0], t[1], None, t[2],
                       "sel" if t[0] == self.tema else "", estilo="tema") for i, t in enumerate(TEMAS)]
        if self.modo == "noticias":
            assuntos = self.assuntos()
            aw = (460 - 6 * (len(assuntos) - 1)) // max(1, len(assuntos))
            out = [Botao((10 + i * (aw + 6), 82, aw, 28), "assunto:%d" % i, a.get("nome", "?"), None,
                         CIANO if i == self.not_assunto else CINZA, estilo="simples")
                   for i, a in enumerate(assuntos)] if len(assuntos) > 1 else []
            n = len(self.lista_noticias())
            ini = self.pagina * NOT_POR_PAG
            out += [Botao((10, 114 + i * 40, 460, 38), "not:%d" % (ini + i), "", None, CIANO, estilo="vazio")
                    for i in range(min(NOT_POR_PAG, max(0, n - ini)))]
            out.append(Botao((10, 236, 148, 32), "voltar", "Voltar", "voltar", BRANCO, estilo="simples"))
            if n > NOT_POR_PAG:
                out.append(Botao((322, 236, 70, 32), "ant", "‹", cor=CIANO, estilo="simples"))
                out.append(Botao((400, 236, 70, 32), "prox", "›", cor=CIANO, estilo="simples"))
            return out
        if self.modo == "noticia":
            return [Botao((10, 230, 148, 38), "voltar", "Voltar", "voltar", BRANCO, estilo="simples"),
                    Botao((244, 230, 110, 38), "nant", "‹ Anterior", cor=CIANO, estilo="simples"),
                    Botao((360, 230, 110, 38), "nprox", "Próxima ›", cor=CIANO, estilo="simples")]
        if self.modo == "onibus":
            return [Botao((10, 230, 148, 38), "voltar", "Voltar", "voltar", BRANCO, estilo="simples")]
        if self.modo == "f1":
            return [Botao((8, 238, 104, 30), "voltar", "Voltar", "voltar", BRANCO, estilo="simples"),
                    Botao((200, 238, 128, 30), "f1pil", "Pilotos ›", cor=CIANO, estilo="simples"),
                    Botao((336, 238, 136, 30), "f1tab", "Classificação ›", cor=CIANO, estilo="simples")]
        if self.modo == "f1pil":
            return [Botao((8, 238, 104, 30), "voltar", "Voltar", "voltar", BRANCO, estilo="simples"),
                    Botao((300, 238, 80, 30), "pil:-1", "‹", cor=CIANO, estilo="simples"),
                    Botao((392, 238, 80, 30), "pil:1", "›", cor=CIANO, estilo="simples")]
        if self.modo == "f1tab":
            return [Botao((8, 238, 104, 30), "voltar", "Voltar", "voltar", BRANCO, estilo="simples"),
                    Botao((200, 238, 128, 30), "f1:pilotos", "Pilotos",
                          cor=CIANO if self.f1_tab == "pilotos" else CINZA, estilo="simples"),
                    Botao((336, 238, 136, 30), "f1:equipes", "Equipes",
                          cor=CIANO if self.f1_tab == "equipes" else CINZA, estilo="simples")]
        if self.modo == "avioes":
            if self.av_vista == "perto":
                return [Botao((258, 234, 104, 34), "av:mundo", "Mundo", cor=CIANO, estilo="simples"),
                        Botao((368, 234, 104, 34), "voltar", "Voltar", "voltar", BRANCO, estilo="simples")]
            return [Botao((262, 234, 124, 34), "av:perto", "Perto do LSA", cor=CIANO, estilo="simples"),
                    Botao((392, 234, 80, 34), "voltar", "Voltar", None, BRANCO, estilo="simples")]
        if self.modo == "cotacao":
            return [Botao((10, 84 + i * 46, 196, 42), "moeda:" + c, "", None, CIANO, estilo="vazio")
                    for i, c in enumerate(("USD", "EUR", "BTC"))] + \
                   [Botao((10, 226, 196, 40), "voltar", "Voltar", "voltar", BRANCO, estilo="simples")]
        if self.modo == "internet":
            return [Botao((10, 226, 148, 40), "voltar", "Voltar", "voltar", BRANCO, estilo="simples"),
                    Botao((322, 226, 148, 40), "wifi", "Wi-Fi ›", cor=CIANO, estilo="simples")]
        if self.modo == "wifi":
            pag = self.wifi_redes[self.pagina * WIFI_POR_PAG:(self.pagina + 1) * WIFI_POR_PAG]
            out = [Botao((10, 102 + i * 31, 460, 29), "rede:%d" % i, "", None, CIANO, estilo="vazio")
                   for i in range(len(pag))]
            out.append(Botao((10, 234, 110, 34), "voltar", "Voltar", "voltar", BRANCO, estilo="simples"))
            out.append(Botao((186, 234, 108, 34), "wbusca", "Procurar", cor=CIANO, estilo="simples"))
            if len(self.wifi_redes) > WIFI_POR_PAG:
                out.append(Botao((334, 234, 64, 34), "wpag:-1", "‹", cor=CIANO, estilo="simples"))
                out.append(Botao((406, 234, 64, 34), "wpag:1", "›", cor=CIANO, estilo="simples"))
            return out
        if self.modo == "wifisenha":
            if self.wifi_simb:
                linhas = [list("1234567890"), list("@#$%&*-_+") + ["⌫"], list("!?.,:;/()=")]
            else:
                l1, l2, l3 = "qwertyuiop", "asdfghjkl", "zxcvbnm"
                if self.wifi_maiusc:
                    l1, l2, l3 = l1.upper(), l2.upper(), l3.upper()
                linhas = [list(l1), list(l2) + ["⌫"], ["⇧"] + list(l3) + [".", "-"]]
            out = []
            for j, linha in enumerate(linhas):
                for i, c in enumerate(linha):
                    if c == "⌫":
                        out.append(Botao((5 + i * 47, 134 + j * 31, 44, 28), "wapaga", "←", cor=LARANJA,
                                         estilo="simples"))
                    elif c == "⇧":
                        out.append(Botao((5 + i * 47, 134 + j * 31, 44, 28), "wmaiusc", "↑",
                                         cor=CIANO if self.wifi_maiusc else CINZA, estilo="simples"))
                    else:
                        out.append(Botao((5 + i * 47, 134 + j * 31, 44, 28), "wk:" + c, c, cor=BRANCO,
                                         estilo="simples"))
            out.append(Botao((5, 228, 90, 40), "voltar", "Voltar", "voltar", BRANCO, estilo="simples"))
            out.append(Botao((99, 228, 62, 40), "wsimb", "abc" if self.wifi_simb else "123", cor=CIANO,
                             estilo="simples"))
            out.append(Botao((165, 228, 120, 40), "wk: ", "espaço", cor=CINZA, estilo="simples"))
            out.append(Botao((289, 228, 72, 40), "wmostra", "Ocultar" if self.wifi_mostra else "Ver",
                             cor=CINZA, estilo="simples"))
            out.append(Botao((365, 228, 110, 40), "wconectar", "Conectar", cor=VERDE, estilo="simples"))
            return out
        if self.modo == "futebol":
            return [Botao((10, 226, 148, 40), "voltar", "Voltar", "voltar", BRANCO, estilo="simples")]
        if self.modo == "aquario":
            return [Botao((6, 4, 46, 42), "voltar", "", "voltar", (230, 240, 250), estilo="sp_icone")]
        if self.modo == "atalhos":
            # tudo desenhado ao vivo em desenha_atalhos (botoes redondos e pilulas); aqui so as areas de toque
            return [Botao(self.at_ret(i), "at:" + k, rot, None, estilo="nada") for i, (k, rot, _ic, _c) in enumerate(AT_BLOCOS)] + \
                [Botao((8, 228, 88, 36), "voltar", "Voltar", None, estilo="nada"),
                 Botao((104, 228, 52, 36), "at:vol_menos", "–", None, estilo="nada"),
                 Botao((232, 228, 52, 36), "at:vol_mais", "+", None, estilo="nada"),
                 Botao((292, 228, 84, 36), "at:pc_mudo", "Mudo", None, estilo="nada"),
                 Botao((384, 228, 88, 36), "discord", "Discord", None, estilo="nada")]
        if self.modo == "discord":
            # a call ocupa a tela; embaixo: Voltar, microfone, ensurdecer e abrir/conectar
            conectar = self.dc_rpc() == "autorizar"       # Discord pediu autorizacao e ninguem aceitou ainda
            return [Botao((8, 226, 88, 40), "voltar", "Voltar", None, estilo="nada"),
                    Botao(DC_MIC, "at:dc_mudo", "Microfone", None, estilo="nada"),
                    Botao(DC_SURDO, "at:dc_surdo", "Ensurdecer", None, estilo="nada"),
                    Botao(DC_ABRIR, "at:dc_conectar" if conectar else "at:abrir_discord",
                          "Conectar" if conectar else "Abrir", None, estilo="nada")]
        if self.modo == "pc":
            return [Botao((6, 226, 46, 42), "voltar", "", "voltar", (200, 210, 222), estilo="sp_icone"),
                    Botao((340, 229, 132, 36), "pc:zerar", "Zerar FPS", None, CINZA, estilo="simples")]
        if self.modo == "spotify":
            tocando = self.sp_estado().get("tocando")
            extra = [Botao(SP_LETRA_BOTAO, "sp:vista", "Letra", None, SPOTIFY_VERDE,
                           estilo="sp_letra_on" if self.sp_vista() == "letra" else "sp_letra")] \
                if self.sp_letra(self.sp_estado()) else []
            return extra + [Botao((6, 226, 46, 42), "voltar", "", "voltar", (200, 210, 222), estilo="sp_icone"),
                    Botao((158, 226, 46, 42), "sp:anterior", "", "sp_ant", BRANCO, estilo="sp_icone"),
                    Botao((216, 223, 48, 48), "sp:tocar", "", "sp_pausa" if tocando else "sp_tocar",
                          SPOTIFY_VERDE, estilo="sp_play"),
                    Botao((276, 226, 46, 42), "sp:proximo", "", "sp_prox", BRANCO, estilo="sp_icone"),
                    Botao(SP_VOL_MENOS, "sp:vol_menos", "", "sp_menos", (200, 210, 222), estilo="sp_pil_esq"),
                    Botao(SP_VOL_MAIS, "sp:vol_mais", "", "sp_mais", (200, 210, 222), estilo="sp_pil_dir")]
        if self.modo == "sobre":
            return [Botao((10, 226, 148, 40), "voltar", "Voltar", "voltar", BRANCO, estilo="simples"),
                    Botao((322, 226, 148, 40), "galeria", "Ver fotos", "drone", CIANO, estilo="simples")]
        if self.modo == "galeria":
            return [Botao((372, 228, 100, 36), "voltar", "Voltar", "voltar", BRANCO, estilo="simples")]
        if self.modo == "roms":
            out = []
            pag = self.lista_roms[self.pagina * 3:self.pagina * 3 + 3]
            for i, arq in enumerate(pag):
                out.append(Botao((10, 86 + i * 46, 460, 40), "rom:" + arq, nome_rom(arq), "gb", VERDE,
                                 estilo="barra"))
            out.append(Botao((10, 226, 148, 40), "voltar", "Voltar", "voltar", BRANCO, estilo="simples"))
            if len(self.lista_roms) > 3:
                out.append(Botao((166, 226, 148, 40), "ant", "‹ Anterior", cor=CIANO, estilo="simples"))
                out.append(Botao((322, 226, 148, 40), "prox", "Próxima ›", cor=CIANO, estilo="simples"))
            return out
        return []

    def vivos(self):
        """Resumo dos dados para os blocos e a barra de status (relido no maximo a cada 20 s)."""
        agora = time.time()
        if getattr(self, "_vivo_em", 0) > agora - 20 and getattr(self, "_vivo", None) is not None:
            return self._vivo
        v = {}
        v["clima"] = le_clima() or {}
        v["futebol"] = self.le_json(FUTEBOL_ARQ) or {}
        v["cotacao"] = self.le_json(COTACAO_ARQ) or {}
        v["f1"] = self.f1_dados()
        # Wi-Fi: nivel do sinal (/proc/net/wireless) e nome da rede
        nivel = None
        for linha in ler("/proc/net/wireless").splitlines()[2:]:
            p = linha.split()
            if p and p[0].startswith("wlan"):
                try:
                    nivel = int(float(p[3].rstrip(".")))
                except (IndexError, ValueError):
                    pass
        v["wifi"] = nivel
        if nivel is not None and (agora - getattr(self, "_ssid_em", 0) > 60):
            self._ssid, self._ssid_em = cmd(["iwgetid", "-r"]), agora
        v["ssid"] = getattr(self, "_ssid", "") if nivel is not None else ""

        def idade(arq):
            try:
                return agora - os.path.getmtime(arq)
            except OSError:
                return 1e9
        v["em_dia"] = idade(CLIMA_ARQ) < 7200 and idade(COTACAO_ARQ) < 6 * 3600   # dados em dia?
        self._vivo, self._vivo_em = v, agora
        return v

    def barras_wifi(self, s, x, base, nivel, cor):
        acesas = 0 if nivel is None else 1 + min(3, nivel // 26)
        for i in range(4):
            h = 3 + i * 3
            s.fill(cor if i < acesas else (60, 70, 82), (x + i * 4, base - h, 3, h))

    def desenha_vivos(self, s):
        """Conteudo ao vivo dos blocos da tela inicial."""
        v = self.vivos()
        agora = time.time()
        minis = [b.ret for b in self.botoes() if b.estilo == "mini"]
        if minis and not MINIMAL:
            self._ef.append(("brilho", minis))   # primeiro: as outras animacoes desenham por cima
        for b in self.botoes():
            r = b.ret
            if b.estilo == "destaque":
                self.desenha_destaque(s, b, v, agora)
                continue
            if b.estilo == "mini":
                self.desenha_mini(s, b, v, agora)
                continue
            grande = detalhe1 = detalhe2 = ""
            cor1 = (200, 210, 222)
            if b.chave == "relogio":
                c = v["clima"]
                if c.get("temp") is not None:
                    grande = "%d°" % round(c["temp"])
                    detalhe1 = clima_txt(c.get("codigo", 3), c.get("dia", 1))[0]
                    d0 = (c.get("dias") or [{}])[0]
                    if d0.get("max") is not None:
                        detalhe2 = "máx %d° · mín %d°" % (round(d0["max"]), round(d0["min"]))
                else:
                    detalhe1 = "clima em breve"
            elif b.chave == "futebol":
                jogos = []
                for t in v["futebol"].get("times") or []:
                    for k in ("proximo", "ultimo"):
                        j = t.get(k)
                        if j and (j.get("estado") == "in" or (j.get("estado") == "pre" and j.get("inicio", 0) > agora - 7200)):
                            jogos.append(j)
                jogos.sort(key=lambda j: (j.get("estado") != "in", j.get("inicio", 0)))
                if jogos:
                    j = jogos[0]
                    casa, fora = j.get("casa", {}), j.get("fora", {})
                    if j.get("estado") == "in":
                        grande = "%s x %s" % (casa.get("gols") or 0, fora.get("gols") or 0)
                        detalhe2, cor1 = "AO VIVO · %s" % j.get("relogio", ""), (255, 110, 100)
                    else:
                        grande = self.dia_jogo(j["inicio"], agora).split(" ")[0]
                        detalhe2 = time.strftime("%H:%M", time.localtime(j["inicio"])) + " · " + (j.get("liga") or "")
                    detalhe1 = "%s x %s" % (casa.get("nome", ""), fora.get("nome", ""))
                else:
                    detalhe1 = "sem jogo marcado"
            elif b.chave == "f1":
                p = (v["f1"] or {}).get("proxima") or {}
                if p.get("inicio"):
                    falta = p["inicio"] - agora
                    if falta <= 0:
                        grande, cor1 = "AO VIVO", (255, 110, 100)
                    else:
                        dd, resto = divmod(int(falta), 86400)
                        hh, mm = resto // 3600, (resto % 3600) // 60
                        grande = ("%dd %02dh" % (dd, hh)) if dd else ("%dh %02dm" % (hh, mm))
                    detalhe1 = p.get("nome", "")
                    detalhe2 = "rodada %s de %s" % (p.get("rodada", ""), (v["f1"] or {}).get("total", ""))
                else:
                    detalhe1 = "temporada encerrada"
            elif b.chave == "cotacao":
                ms = dict((m.get("codigo"), m) for m in (v["cotacao"].get("moedas") or []))
                usd, eur = ms.get("USD"), ms.get("EUR")
                if usd:
                    grande = ("R$ %.2f" % usd["valor"]).replace(".", ",")
                    var = usd.get("variacao") or 0
                    cor_v = VERDE if var >= 0 else VERMELHO
                    # "dolar", triangulo desenhado (a fonte da placa nao tem o caractere) e a variacao
                    x1 = r.x + 11 + self.escreve("dólar", self.f_peq_n, (200, 210, 222), (r.x + 11, r.y + 56), sup=s) + 5
                    cy = r.y + 63
                    tri = [(x1, cy + 3), (x1 + 8, cy + 3), (x1 + 4, cy - 4)] if var >= 0 else \
                          [(x1, cy - 3), (x1 + 8, cy - 3), (x1 + 4, cy + 4)]
                    pygame.draw.polygon(s, cor_v, tri)
                    self.escreve(("%.2f%%" % abs(var)).replace(".", ","), self.f_peq_n, cor_v, (x1 + 12, r.y + 56), sup=s)
                if eur:
                    detalhe2 = ("euro R$ %.2f" % eur["valor"]).replace(".", ",")
            elif b.chave == "noticias":
                ns = self.lista_noticias()
                if ns:
                    linhas = self.quebra(ns[0].get("titulo", ""), self.f_peq_n, r.w - 22, 3)
                    for k, l in enumerate(linhas):
                        self.escreve(l, self.f_peq_n, BRANCO, (r.x + 11, r.y + 27 + k * 15), sup=s)
                    rod = self.assunto_atual().get("fonte", "g1") + " · " + self.hora_noticia(ns[0].get("quando"))
                    self.escreve(self.cabe(rod, (self.f_peq,), r.w - 22)[0], self.f_peq, CINZA,
                                 (r.x + 11, r.y + 72), sup=s)
                continue
            elif b.chave == "ligarpc":
                self.desenha_ligar_pc(s, r, agora)
                continue
            elif b.chave == "aquario":
                self.desenha_aquario(s, r, False)
                continue
            elif b.chave in ("atalhos", "discord"):
                self.desenha_at_bloco(s, b)
                continue
            elif b.chave == "spotify":
                self.desenha_sp_bloco(s, r, agora)
                continue
            elif b.chave == "pc":
                if b.estilo == "nada":
                    self.desenha_pc_pagina(s, r)
                else:
                    self.desenha_pc_bloco(s, r)
                continue
            elif b.chave == "sistema":
                if v["wifi"] is not None:
                    self.barras_wifi(s, r.x + 12, r.y + 50, v["wifi"], CIANO)
                    self.escreve("%d%%" % v["wifi"], self.f_gra, BRANCO, (r.x + 32, r.y + 27), sup=s)
                    detalhe1 = v["ssid"] or "Wi-Fi"
                else:
                    grande = "cabo" if self.ip else "sem rede"
                detalhe2 = self.ip or ""
            if grande:
                g, f = self.cabe(grande, (self.f_gra, self.f_med), r.w - 22)
                self.escreve(g, f, BRANCO, (r.x + 11, r.y + 27), sup=s)
            if detalhe1:
                self.escreve(self.cabe(detalhe1, (self.f_peq_n,), r.w - 22)[0], self.f_peq_n, cor1,
                             (r.x + 11, r.y + 56), sup=s)
            if detalhe2:
                self.escreve(self.cabe(detalhe2, (self.f_peq,), r.w - 22)[0], self.f_peq, CINZA,
                             (r.x + 11, r.y + 71), sup=s)

    # ---- tela inicial: destaque e apps compactos
    def proximo_jogo(self, v, agora, janela=None):
        """Jogo do Gremio/Inter ao vivo ou o proximo (janela: so se comecar dentro de tantos segundos)."""
        jogos = []
        for t in v["futebol"].get("times") or []:
            for k in ("proximo", "ultimo"):
                j = t.get(k)
                if not j:
                    continue
                if j.get("estado") == "in":
                    jogos.append(j)
                elif j.get("estado") == "pre" and j.get("inicio", 0) > agora - 7200:
                    if janela is None or j["inicio"] - agora < janela:
                        jogos.append(j)
        jogos.sort(key=lambda j: (j.get("estado") != "in", j.get("inicio", 0)))
        return jogos[0] if jogos else None

    def destaque_atual(self):
        """O que vai no bloco grande: jogo ao vivo / perto, corrida perto, ou o clima."""
        v = self.vivos()
        agora = time.time()
        if self.proximo_jogo(v, agora, 3 * 3600):
            return "futebol"
        p = (v["f1"] or {}).get("proxima") or {}
        if p.get("inicio") and -2 * 3600 < p["inicio"] - agora < 3 * 3600:
            return "f1"
        return "relogio"

    def tema_destaque(self, dest):
        """Fundo do bloco grande: o assunto (jogo, F1) ou o tempo agora (sol, noite, nuvens, chuva)."""
        if dest == "futebol":
            j = self.proximo_jogo(self.vivos(), time.time(), 3 * 3600)
            return "aovivo" if j and j.get("estado") == "in" else "futebol"
        if dest == "f1":
            return "f1"
        c = self.vivos()["clima"]
        cod = int(c.get("codigo", 3) or 0)
        if cod >= 95:
            return "tempestade"
        if 51 <= cod <= 67 or 80 <= cod <= 82:
            return "chuva"
        if not c.get("dia", 1):
            return "noite"
        return "sol" if cod <= 1 else "nublado"

    def desenha_destaque(self, s, b, v, agora):
        r = b.ret
        if b.chave == "futebol":
            j = self.proximo_jogo(v, agora, 3 * 3600)
            if j:
                return self.destaque_jogo(s, r, j, agora)
        if b.chave == "f1":
            return self.destaque_f1(s, r, v, agora)
        self.destaque_clima(s, r, v)

    def destaque_clima(self, s, r, v):
        c = v["clima"]
        x = r.x + 14
        if c.get("temp") is None:
            self.escreve("Clima em breve", self.f_med, CINZA, (x, r.y + 40), sup=s)
            return
        txt, ic = clima_txt(c.get("codigo", 3), c.get("dia", 1))
        self.escreve("%d°" % round(c["temp"]), self.f_lsa, BRANCO, (x, r.y + 28), sup=s)
        self.poe_icone(s, ic, r.right - 46, r.y + 54, BRANCO, 1.0)
        zona, centro = pygame.Rect(r.x + 100, r.y + 6, r.w - 106, 72), (r.right - 46, r.y + 54)
        sorte = random.Random(7)
        estrelas = []
        while len(estrelas) < 11:
            p = (sorte.randint(zona.x + 2, zona.right - 3), sorte.randint(zona.y + 2, zona.bottom - 3))
            if math.hypot(p[0] - centro[0], p[1] - centro[1]) > 27 and not (p[1] < zona.y + 18 and p[0] < zona.x + 34):
                estrelas.append(p + (sorte.random() * 6.3, sorte.random() < 0.3))
        gotas = [(sorte.randint(zona.x, zona.right), sorte.uniform(55, 85), sorte.random() * 100) for _ in range(13)]
        self._ef.append(("clima", zona, centro, self.tema_destaque("relogio"), estrelas, gotas,
                         c.get("codigo", 3) in (2, 3, 45, 48)))
        self.escreve(self.cabe(txt, (self.f_med,), r.w - 28)[0], self.f_med, (215, 222, 232), (x, r.y + 78), sup=s)
        d0 = (c.get("dias") or [{}])[0]
        if d0.get("max") is not None:
            self.escreve("máx %d° · mín %d°" % (round(d0["max"]), round(d0["min"])), self.f_peq, CINZA,
                         (x, r.y + 99), sup=s)
        s.fill((44, 54, 66), (r.x + 12, r.y + 121, r.w - 24, 1))
        dias = (c.get("dias") or [])[1:4]
        cw = (r.w - 24) // 3
        for i, d in enumerate(dias):
            cx = r.x + 12 + i * cw + cw // 2
            try:
                nome = DIAS[time.strptime(d["data"], "%Y-%m-%d").tm_wday]
            except (KeyError, ValueError):
                nome = "?"
            self.escreve(nome, self.f_peq_n, (200, 210, 222), (cx, r.y + 126), "centro", s)
            self.poe_icone(s, clima_txt(d.get("codigo", 3))[1], cx, r.y + 151, BRANCO, 0.42)
            if d.get("max") is not None:
                self.escreve("%d° %d°" % (round(d["max"]), round(d["min"])), self.f_peq, CINZA,
                             (cx, r.y + 163), "centro", s)

    def destaque_jogo(self, s, r, j, agora):
        casa, fora = j.get("casa") or {}, j.get("fora") or {}
        y = r.y + 34
        for i, t in enumerate((casa, fora)):
            cx = r.x + 52 + i * (r.w - 104)
            esc = self.escudo(t["id"], 48) if t.get("id") else None
            if esc:
                s.blit(esc, (cx - esc.get_width() // 2, y))
            else:
                s.blit(self.circulo_suave((44, 54, 66), 48), (cx - 24, y))
                self.escreve((t.get("nome") or "?")[:3].upper(), self.f_peq_n, BRANCO, (cx, y + 17), "centro", s)
            self.escreve(self.cabe(t.get("nome", ""), (self.f_peq_n,), 96)[0], self.f_peq_n, (215, 222, 232),
                         (cx, y + 54), "centro", s)
        meio = r.centerx
        if j.get("estado") == "in":
            self.escreve("%s x %s" % (casa.get("gols") or 0, fora.get("gols") or 0), self.f_gra, BRANCO,
                         (meio, y + 10), "centro", s)
            txt = "AO VIVO · %s" % j.get("relogio", "")
            self.escreve(txt, self.f_peq_n, (255, 110, 100), (meio + 8, r.y + 118), "centro", s)
            self._ef.append(("ponto", meio + 8 - self.f_peq_n.size(txt)[0] // 2 - 10, r.y + 126))
        else:
            self.escreve("x", self.f_med, CINZA, (meio, y + 14), "centro", s)
            falta = int(j.get("inicio", 0) - agora)
            self.escreve(time.strftime("%H:%M", time.localtime(j["inicio"])), self.f_gra, BRANCO,
                         (meio, r.y + 106), "centro", s)
            txt = "começa em %dh%02d" % (falta // 3600, (falta % 3600) // 60) if falta > 0 else "começando"
            self.escreve(txt, self.f_peq_n, ACENTO_SUAVE, (meio, r.y + 136), "centro", s)
        self.escreve(self.cabe(j.get("liga", ""), (self.f_peq,), r.w - 24)[0], self.f_peq, CINZA,
                     (meio, r.y + 158), "centro", s)

    def destaque_f1(self, s, r, v, agora):
        p = (v["f1"] or {}).get("proxima") or {}
        x = r.x + 14
        self.escreve(self.cabe((p.get("nome") or "").upper(), (self.f_med,), r.w - 28)[0], self.f_med, BRANCO,
                     (x, r.y + 32), sup=s)
        falta = int(p.get("inicio", 0) - agora)
        if falta <= 0:
            lw = self.escreve("AO VIVO", self.f_lsa, (255, 110, 100), (x, r.y + 70), sup=s)
            self._ef.append(("ponto", x + lw + 16, r.y + 70 + self.f_lsa.get_height() // 2))
        else:
            self.escreve("LARGADA EM", self.f_peq_n, CINZA, (x, r.y + 60), sup=s)
            self.escreve("%dh %02dm" % (falta // 3600, (falta % 3600) // 60), self.f_lsa, BRANCO,
                         (x, r.y + 74), sup=s)
        self.escreve("hoje às " + time.strftime("%H:%M", time.localtime(p.get("inicio", agora))), self.f_txt,
                     (215, 222, 232), (x, r.y + 128), sup=s)
        self.escreve("rodada %s de %s" % (p.get("rodada", ""), (v["f1"] or {}).get("total", "")), self.f_peq,
                     CINZA, (x, r.y + 148), sup=s)
        for i in range((r.w - 28) // 6):                     # faixa quadriculada no pe
            for k in range(2):
                if (i + k) % 2 == 0:
                    s.fill((230, 234, 240), (x + i * 6, r.bottom - 18 + k * 6, 6, 6))

    def desenha_mini(self, s, b, v, agora):
        """Bloco compacto: rotulo em cima (ja desenhado) e uma linha com o valor e um detalhe."""
        r, k = b.ret, b.chave
        x, y = r.x + 11, r.y + 28
        larg = r.right - 10 - x
        if k == "noticias":
            ns = self.lista_noticias()
            if ns:
                self.escreve(self.hora_noticia(ns[0].get("quando")), self.f_peq, CINZA, (r.right - 10, r.y + 9),
                             "dir", s)
                for i, l in enumerate(self.quebra(ns[0].get("titulo", ""), self.f_peq_n, larg, 2)):
                    self.escreve(l, self.f_peq_n, BRANCO, (x, r.y + 25 + i * 14), sup=s)
            return
        valor, cor, det = "", BRANCO, ""
        if k == "relogio":
            c = v["clima"]
            if c.get("temp") is not None:
                valor = "%d°" % round(c["temp"])
                det = clima_txt(c.get("codigo", 3), c.get("dia", 1))[0]
        elif k == "futebol":
            j = self.proximo_jogo(v, agora)
            if not j:
                det = "sem jogo marcado"
            elif j.get("estado") == "in":
                valor = "%s x %s" % ((j.get("casa") or {}).get("gols") or 0, (j.get("fora") or {}).get("gols") or 0)
                cor, det = (255, 110, 100), "ao vivo"
                self._ef.append(("ponto", r.right - 14, r.y + 16))
            else:
                valor = self.dia_jogo(j["inicio"], agora).split(" ")[0]
                det = time.strftime("%H:%M", time.localtime(j["inicio"]))
        elif k == "f1":
            p = (v["f1"] or {}).get("proxima") or {}
            if p.get("inicio"):
                falta = p["inicio"] - agora
                if falta <= 0:
                    valor, cor = "AO VIVO", (255, 110, 100)
                    self._ef.append(("ponto", r.right - 14, r.y + 16))
                else:
                    dd, resto = divmod(int(falta), 86400)
                    valor = ("%dd %02dh" % (dd, resto // 3600)) if dd else ("%dh %02dm" % (resto // 3600, (resto % 3600) // 60))
                det = (p.get("nome") or "").replace("GP de ", "").replace("GP da ", "").replace("GP do ", "")
            else:
                det = "temporada encerrada"
        elif k == "cotacao":
            ms = dict((m.get("codigo"), m) for m in (v["cotacao"].get("moedas") or []))
            usd = ms.get("USD")
            if usd:
                w = self.escreve(("R$ %.2f" % usd["valor"]).replace(".", ","), self.f_med, BRANCO, (x, y), sup=s)
                var = usd.get("variacao") or 0
                cor_v = VERDE if var >= 0 else VERMELHO
                x1, cy = x + w + 7, y + 10
                tri = [(x1, cy + 3), (x1 + 8, cy + 3), (x1 + 4, cy - 4)] if var >= 0 else \
                      [(x1, cy - 3), (x1 + 8, cy - 3), (x1 + 4, cy + 4)]
                pygame.draw.polygon(s, cor_v, tri)
                pct = ("%.2f%%" % abs(var)).replace(".", ",")
                if self.f_peq_n.size(pct)[0] <= r.right - 10 - x1 - 11:     # sem espaco: fica so a seta
                    self.escreve(pct, self.f_peq_n, cor_v, (x1 + 11, y + 3), sup=s)
            return
        elif k == "sistema":
            if v["wifi"] is not None:
                self.barras_wifi(s, x, y + 15, v["wifi"], CIANO)
                w = 22 + self.escreve("%d%%" % v["wifi"], self.f_med, BRANCO, (x + 22, y), sup=s)
                if v["ssid"]:
                    self.escreve(self.cabe(v["ssid"], (self.f_peq,), larg - w - 6)[0], self.f_peq, CINZA,
                                 (x + w + 6, y + 4), sup=s)
            else:
                self.escreve("cabo" if self.ip else "sem rede", self.f_med, BRANCO, (x, y), sup=s)
            return
        w = self.escreve(valor, self.f_med, cor, (x, y), sup=s) if valor else -6
        if det:
            self.escreve(self.cabe(det, (self.f_peq,), larg - w - 6)[0], self.f_peq, CINZA, (x + w + 6, y + 4), sup=s)

    def anima_inicio(self, agora):
        """Efeitos leves por cima da 1a pagina (redesenha so esses pedacos): clima vivo e 'ao vivo' pulsando."""
        if self.aviso or self.confirma:
            return
        if self.modo == "inicio":
            self.efeito_doispontos(agora)
        if not self.anima_ativa():
            return
        if HACKER[0]:                                 # hacker: 6 quadros/s (a conversao para verde custa CPU)
            q = int(agora * 6)
            if q == getattr(self, "_hk_q", None):
                return
            self._hk_q = q
        for ef in self.efeitos:
            try:
                if ef[0] == "brilho":
                    HK_PULA[0] += 1                # o reflexo sai da tela ja convertida
                    try:
                        self.efeito_brilho(agora, ef[1])
                    finally:
                        HK_PULA[0] -= 1
                elif ef[0] == "eq":
                    self.efeito_eq(agora, ef[1], ef[2])
                elif ef[0] == "sp_barra":
                    self.efeito_sp_barra(agora, *ef[1:])
                elif ef[0] == "pulso":
                    self.efeito_pulso(agora, *ef[1:])
                elif ef[0] == "aquario":
                    self.efeito_aquario(agora, ef[1], ef[2])
                elif ef[0] == "ponto":
                    self.efeito_ponto(agora, ef[1], ef[2])
                elif ef[0] == "clima":
                    self.efeito_clima(agora, *ef[1:])
            except Exception as ex:
                print("efeito %s: %s" % (ef[0], ex), file=sys.stderr)
                self.efeitos = []
                return

    def anima_ativa(self):
        return bool(getattr(self, "efeitos", None)) and getattr(self, "efeitos_de", None) == (self.modo,
                                                                                               self.inicio_pag)

    def efeito_doispontos(self, agora):
        """Os dois pontos do relogio do topo piscam a cada segundo."""
        if agora < RELOGIO_OK or MINIMAL:
            return
        aceso = (agora % 1.0) < 0.5
        if aceso == getattr(self, "_dp_aceso", None):
            return
        self._dp_aceso = aceso
        hora = time.strftime("%H:%M", time.localtime(agora))
        f = self.f_rel
        x = W - 14 - f.size(hora)[0] + f.size(hora[:2])[0]
        r = pygame.Rect(x, 9, f.size(":")[0], f.get_height())
        if aceso:
            self.sup.blit(self.base, r.topleft, r)
        else:
            self.sup.fill(CAB, r)
        pygame.display.update(r)

    def efeito_brilho(self, agora, rets):
        """Um reflexo diagonal passa por um bloco pequeno de cada vez (a cada 2,6 s)."""
        per, dur = 2.6, 0.9
        t = (agora % per) / dur
        r = rets[int(agora // per) % len(rets)]
        suja = getattr(self, "_brilho_sujo", None)
        if suja is not None and (t > 1 or suja != r):
            self.sup.blit(self.base, suja.topleft, suja)
            pygame.display.update(suja)
            self._brilho_sujo = None
        if t > 1:
            return
        w, h = r.size
        claro = self.bloco_claro(r)
        p = -40 + (w + 50) * t
        inc = h * 0.45
        self.sup.blit(self.base, r.topleft, r)
        for y in range(0, h, 2):                      # faixa diagonal: copia em tiras da versao clara
            x0 = int(p + inc * (1 - y / float(h)))
            for dx, larg, img in ((0, 30, claro[0]), (9, 12, claro[1])):
                a, b = max(0, x0 + dx), min(w, x0 + dx + larg)
                if b > a:
                    self.sup.blit(img, (r.x + a, r.y + y), (a, y, b - a, 2))
        pygame.display.update(r)
        self._brilho_sujo = r

    def bloco_claro(self, r):
        """Duas versoes mais claras do bloco (fraca e forte), com os cantos de fora intactos; em cache."""
        k = ("claro", r.topleft, r.size, self.chave_base)
        c = getattr(self, "_claro", {})
        if k not in c:
            c = self._claro = {}
            orig = pygame.Surface(r.size, 0, 32)
            orig.blit(self.base, (0, 0), r)
            cantos = orig.copy()                         # so o lado de fora dos cantos arredondados
            ret_arredondado(cantos, (255, 0, 255), (0, 0) + r.size, 14)
            cantos.set_colorkey((255, 0, 255))
            par = []
            for soma in (14, 32):
                img = orig.copy()
                img.fill((soma, soma, soma), None, pygame.BLEND_RGB_ADD)
                img.blit(cantos, (0, 0))
                par.append(img)
            c[k] = par
        return c[k]

    # ---- pagina 4: ligar o PC (Wake-on-LAN)
    def wol_estado(self, agora):
        """('ligado' | 'ligando' | 'falhou' | 'desligado', segundos desde o toque)."""
        if (getattr(self, "_pc", None) or {}).get("ok"):
            return ("ligado", 0)
        t = getattr(self, "_wol_em", 0)
        if agora - t < 150:
            return ("ligando", int(agora - t))
        if t and agora - t < 900:
            return ("falhou", 0)
        return ("desligado", 0)

    def liga_pc(self):
        import threading

        def manda():
            for _ in range(3):                 # 3 rajadas, 1 s entre elas (algum pacote se perde)
                try:
                    acorda_pc()
                except Exception as ex:
                    print("wol: %s" % ex, file=sys.stderr)
                time.sleep(1)
        self._wol_em = time.time()
        t = threading.Thread(target=manda)
        t.daemon = True
        t.start()

    def desenha_ligar_pc(self, s, r, agora):
        if MINIMAL:
            return self.desenha_ligar_pc_minimal(s, r, agora)
        ret_gradiente(s, r, PC_CARTAO[0], PC_CARTAO[1], 14)
        ret_arredondado(s, (44, 54, 66), r, 14, 1)
        est, seg = self.wol_estado(agora)
        cor = {"ligado": (60, 205, 120), "ligando": (250, 190, 70), "falhou": (255, 110, 100)}.get(est, CIANO)
        cx, cy = r.centerx, r.y + 76
        s.blit(self.circulo_suave(mistura(PC_CARTAO[0], cor, 0.13), 150), (cx - 75, cy - 75))
        s.blit(self.circulo_suave(cor, 116), (cx - 58, cy - 58))
        s.blit(self.circulo_suave((20, 26, 34), 106), (cx - 53, cy - 53))
        self.poe_icone(s, "desligar", cx, cy, cor, 1.6)
        txt = {"ligado": "PC ligado", "ligando": "Ligando...", "falhou": "Não ligou · toque de novo"}.get(est, "Ligar o PC")
        self.escreve(txt, self.f_gra, BRANCO, (cx, r.bottom - 32), "centro", s)
        self._ef.append(("pulso", cx, cy, cor, est))

    def desenha_ligar_pc_minimal(self, s, r, agora):
        """Cartao liso: um anel fino com o simbolo de ligar e o texto embaixo (sem ondas)."""
        ret_arredondado(s, CARTAO, r, 12)
        est, seg = self.wol_estado(agora)
        cor = {"ligado": (60, 205, 120), "ligando": (250, 190, 70), "falhou": (255, 110, 100)}.get(est, CIANO)
        cx, cy = r.centerx, r.y + 78
        s.blit(self.circulo_suave(cor, 104), (cx - 52, cy - 52))
        s.blit(self.circulo_suave(CARTAO, 98), (cx - 49, cy - 49))
        self.poe_icone(s, "desligar", cx, cy, cor, 1.3)
        txt = {"ligado": "PC ligado", "ligando": "Ligando...", "falhou": "Não ligou · toque de novo"}.get(est, "Ligar o PC")
        self.escreve(txt, self.f_med, BRANCO, (cx, r.bottom - 42), "centro", s)

    def efeito_pulso(self, agora, cx, cy, cor, est):
        """Ondas saindo do botao (mais rapidas enquanto liga)."""
        r = pygame.Rect(cx - 78, cy - 78, 156, 156)
        self.sup.blit(self.base, r.topleft, r)
        fundo = tuple(self.base.get_at((r.x + 2, r.y + 2))[:3])
        per = {"ligando": 1.0, "ligado": 3.0}.get(est, 2.0)
        for k in (0.0, 0.5):
            f = (agora / per + k) % 1.0
            pygame.draw.circle(self.sup, mistura(fundo, cor, 0.75 * (1 - f)), (cx, cy), 59 + int(14 * f), 2)
        pygame.display.update(r)

    # ---- Atalhos do PC e Discord (2026-12-10; ponte do PC: GET /atalhos, POST /atalho/<acao>)
    def at_dados(self):
        """Ultimo estado do PC (microfone, saida de som, volume, Discord). Uma thread busca:
        4x/s na tela do Discord (barrinhas de voz), 1x/s nos Atalhos, a cada 2 s na pagina 5."""
        if not getattr(self, "_at_thr", None):
            import threading
            self._at, self._at_ver, self._at_agora, self._at_msg = {}, 0, False, None
            self._at_thr = threading.Thread(target=self._at_laco)
            self._at_thr.daemon = True
            self._at_thr.start()
        return self._at

    def _at_laco(self):
        import urllib2
        ultimo = 0
        while True:
            try:
                if self.modo == "discord":
                    intervalo = 0.25
                elif self.modo == "atalhos":
                    intervalo = 1.0
                elif self.modo == "inicio" and self.inicio_pag == 4:
                    intervalo = 2.0
                else:
                    intervalo = None
                if self._at_agora or (intervalo and time.time() - ultimo >= intervalo):
                    self._at_agora = False
                    ultimo = time.time()
                    try:
                        d = json.loads(urllib2.urlopen(SPOTIFY_PC + "/atalhos", timeout=2).read())
                    except Exception:
                        d = {"ok": False}
                    self._at = d
                    self._at_ver += 1
                time.sleep(0.05)
            except Exception:              # so acontece com o python fechando
                return

    def at_comando(self, acao):
        """Manda o atalho para o PC. Mostra o resultado na hora (mic/surdo/volume) sem esperar a ponte."""
        d = self.at_dados()
        if not d.get("ok"):
            self._at_msg = ("PC fora do ar", time.time())
            return
        dc = d.get("discord") or {}
        rpc = dc.get("rpc") == "ok"
        if (acao == "mic" or (acao == "dc_mudo" and not rpc)) and d.get("mic"):
            d["mic"]["mudo"] = not d["mic"].get("mudo")
        elif acao == "dc_mudo" and rpc:
            dc["mudo"] = not dc.get("mudo")
        elif acao == "dc_surdo" and (dc.get("som") or rpc):
            dc["surdo"] = not dc.get("surdo")
            if rpc and dc["surdo"]:
                dc["mudo"] = True                  # no Discord, ensurdecer tambem muta
        elif acao == "dc_conectar":
            dc["rpc"] = "aguardando"
            self._at_msg = ("Aceite a janela no Discord do PC", time.time())
        elif acao in ("vol_mais", "vol_menos") and d.get("vol") is not None:
            d["vol"] = max(0, min(100, int(round(d["vol"] / 5.0)) * 5 + (5 if acao == "vol_mais" else -5)))
        elif acao in ("dc_mais", "dc_menos") and dc.get("vol") is not None:
            dc["vol"] = max(0, min(100, int(round(dc["vol"] / 10.0)) * 10 + (10 if acao == "dc_mais" else -10)))
        elif acao == "pc_mudo":
            d["pc_mudo"] = not d.get("pc_mudo")
        if acao in AT_MSG:
            self._at_msg = (AT_MSG[acao], time.time())
        self._at_ver += 1

        def manda():
            try:
                r = json.loads(urllib2.urlopen(urllib2.Request(SPOTIFY_PC + "/atalho/" + acao, data=b""),
                                               timeout=4).read())
                if acao == "saida" and r.get("saida"):
                    self._at_msg = ("Som no " + r["saida"], time.time())
                elif not r.get("ok"):
                    self._at_msg = (r.get("erro") or "Não deu certo", time.time())
            except Exception as ex:
                print("atalho %s falhou: %s" % (acao, ex), file=sys.stderr)
                self._at_msg = ("PC não respondeu", time.time())
            self._at_agora = True                  # le o estado novo na hora
        import threading
        import urllib2
        t = threading.Thread(target=manda)
        t.daemon = True
        t.start()

    def at_chave(self, agora):
        """Muda so quando algo visivel muda (o nivel das vozes em 8 degraus)."""
        d = self.at_dados()
        mic, dc = d.get("mic") or {}, d.get("discord") or {}
        tela_dc = self.modo == "discord"
        msg = self._at_msg if self._at_msg and agora - self._at_msg[1] < 2.0 else None
        return (d.get("ok"), bool(d), mic.get("mudo"), (d.get("saida") or {}).get("nome"), d.get("vol"),
                d.get("pc_mudo"), dc.get("aberto"), dc.get("som"), dc.get("surdo"), dc.get("vol"),
                int(min(1.0, mic.get("nivel", 0) * 4) * 8) if tela_dc else 0,
                int(min(1.0, dc.get("nivel", 0) * 3) * 8) if tela_dc else 0,
                int(agora * 6) if tela_dc and dc.get("nivel", 0) > 0.02 and dc.get("rpc") != "ok" else 0,
                msg[0] if msg else None,
                dc.get("rpc"), dc.get("mudo"), dc.get("canal"),
                tuple((p.get("nome"), p.get("falando"), p.get("mudo"), p.get("surdo")) for p in dc.get("pessoas") or ()),
                sum(1 for v in (getattr(self, "_dc_av", None) or {}).values() if v))   # foto nova chegou

    def dc_rpc(self):
        """Estado da conexao com o Discord: sem_config | desconectado | autorizar | aguardando | ok."""
        return ((self.at_dados().get("discord") or {}).get("rpc")) or "sem_config"

    def at_centro(self, i):
        """Centro do botao redondo i da tela Atalhos (grade 4 x 2)."""
        return 60 + (i % 4) * 120, 64 + (i // 4) * 90

    def at_ret(self, i):
        """Area de toque do botao i: o circulo, o nome e a linha de baixo."""
        cx, cy = self.at_centro(i)
        return pygame.Rect(cx - 58, cy - 30, 116, 88)

    def pilula(self, s, r, icone, texto, cor_ic, fundo=None, cor_txt=BRANCO, e=0.4):
        """Botao em pilula (cantos todo redondos): icone a esquerda e texto; sem texto, so o icone no meio."""
        ret_arredondado(s, fundo or CARTAO, r, r.h // 2)
        if not texto:
            self.poe_icone(s, icone, r.centerx, r.centery, cor_ic, e)
            return
        wt = self.f_peq_n.size(texto)[0]
        if icone == "discord" and "discord_app" in ICONES_PRONTOS:
            icone, e = "discord_app", e * 0.75        # o icone do app (redondo, colorido)
        wi = int(56 * e * (1.0 if icone == "discord_app" else 0.75)) if icone else 0
        x = r.centerx - (wi + 6 + wt) // 2 if icone else r.centerx - wt // 2
        if icone:
            self.poe_icone(s, icone, x + wi // 2, r.centery, cor_ic, e)
            x += wi + 6
        self.escreve(texto, self.f_peq_n, cor_txt, (x, r.centery - 8), sup=s)

    def at_aperta(self, b):
        """Toque nas telas Atalhos/Discord: acende um anel no botao redondo ou a borda da pilula."""
        if self.modo == "atalhos" and b.chave[3:] in [k for k, _r, _i, _c in AT_BLOCOS]:
            i = [k for k, _r, _i, _c in AT_BLOCOS].index(b.chave[3:])
            pygame.draw.circle(self.sup, ACENTO_SUAVE, self.at_centro(i), AT_CIRC // 2 + 4, 2)
        else:
            ret_arredondado(self.sup, ACENTO_SUAVE, b.ret, b.ret.h // 2, 2)

    def at_topo(self, s, icone, titulo, cor=None):
        """Faixa de cima das telas Atalhos/Discord: icone + nome; a direita, aviso ou estado do PC."""
        d = self.at_dados()
        self.poe_icone(s, icone, 22, 18, cor or CIANO, 0.42)
        self.escreve(titulo, self.f_med, BRANCO, (42, 8), sup=s)
        msg = self._at_msg
        if msg and time.time() - msg[1] < 2.0:
            self.escreve(msg[0], self.f_peq_n, CIANO, (W - 14, 12), "dir", s)
        elif not d:
            self.escreve("conectando ao PC...", self.f_peq, CINZA, (W - 14, 12), "dir", s)
        elif not d.get("ok"):
            self.escreve("PC fora do ar", self.f_peq_n, VERMELHO, (W - 14, 12), "dir", s)
        return d

    def desenha_atalhos(self, s):
        """Atalhos v2: botoes redondos coloridos (sem cartao quadrado) e pilulas embaixo."""
        d = self.at_topo(s, "pc", "Atalhos do PC")
        ok = d.get("ok")
        mic, saida = d.get("mic") or {}, d.get("saida") or {}
        cinza = (96, 106, 118)
        for i, (k, rot, ic, cor) in enumerate(AT_BLOCOS):
            cx, cy = self.at_centro(i)
            cor = cor or CIANO
            sub, cor_sub = AT_SUB.get(k, ""), CINZA
            if k == "mic":
                mudo = mic.get("mudo")
                ic, cor = ("mic_cheio_off", VERMELHO) if mudo else ("mic_cheio", cor)
                sub = "MUDO" if mudo else ("ligado" if mic else ("sem microfone" if ok else "–"))
                cor_sub = VERMELHO if mudo else CINZA
            elif k == "saida":
                sub = self.cabe(saida.get("nome") or "–", (self.f_peq,), 112)[0]
            if not ok:
                cor = cinza
            d_ = AT_CIRC
            s.blit(self.circulo_suave(mistura(CARTAO, cor, 0.24), d_), (cx - d_ // 2, cy - d_ // 2))
            self.poe_icone(s, ic, cx, cy, cor, 0.74)
            if k == "saida" and ok:                     # selinho: para onde o som esta indo agora
                fone = "headset" in (saida.get("nome") or "").lower()
                bx, by = cx + 19, cy + 18
                s.blit(self.circulo_suave(FUNDO, 28), (bx - 14, by - 14))
                s.blit(self.circulo_suave(cor, 23), (bx - 11, by - 11))
                self.poe_icone(s, "fone_cheio" if fone else "tela", bx, by, FUNDO, 0.27)
            self.escreve(rot, self.f_peq_n, BRANCO if ok else CINZA, (cx, cy + d_ // 2 + 3), "centro", s)
            self.escreve(sub, self.f_peq, cor_sub, (cx, cy + d_ // 2 + 17), "centro", s)
        # embaixo: Voltar, volume do PC [- 96% +], Mudo e Discord, todos em pilula
        self.pilula(s, pygame.Rect(8, 228, 88, 36), "seta_voltar", "Voltar", BRANCO)
        cap = pygame.Rect(104, 228, 180, 36)
        ret_arredondado(s, CARTAO, cap, 18)
        self.poe_icone(s, "vol_menos" if "vol_menos" in ICONES_PRONTOS else "sp_menos", cap.x + 24, cap.centery, BRANCO, 0.42)
        self.poe_icone(s, "vol_mais" if "vol_mais" in ICONES_PRONTOS else "sp_mais", cap.right - 24, cap.centery, BRANCO, 0.42)
        vol, pc_mudo = d.get("vol"), d.get("pc_mudo")
        txt = "sem som" if pc_mudo else ("%d%%" % vol if vol is not None else "–")
        w = self.f_med.size(txt)[0]
        self.poe_icone(s, "alto_falante", cap.centerx - w // 2 - 10, cap.centery, LARANJA if pc_mudo else CINZA, 0.3)
        self.escreve(txt, self.f_med, LARANJA if pc_mudo else BRANCO, (cap.centerx + 8, cap.y + 8), "centro", s)
        self.pilula(s, pygame.Rect(292, 228, 84, 36), None, "Sem som" if pc_mudo else "Mudo", LARANJA,
                    mistura(CARTAO, LARANJA, 0.3) if pc_mudo else None, LARANJA if pc_mudo else BRANCO)
        self.pilula(s, pygame.Rect(384, 228, 88, 36), "discord", "Discord", DISCORD_COR, e=0.36)

    def dc_avatar(self, p, lado):
        """Foto de perfil redonda de quem esta na call (a ponte do PC baixa do Discord). None enquanto carrega."""
        if not getattr(self, "_dc_av", None):
            self._dc_av = {}
        k = (p.get("id"), p.get("avatar"))
        img = self._dc_av.get(k)
        if img is None and k[0]:
            self._dc_av[k] = False                     # carregando
            import threading

            def busca():
                import urllib2
                try:
                    url = "%s/dc_avatar?id=%s&av=%s&lado=%d" % (SPOTIFY_PC, k[0], k[1] or "", DC_AV_LADO)
                    dados = urllib2.urlopen(url, timeout=8).read()
                    if len(dados) != DC_AV_LADO * DC_AV_LADO * 4:
                        raise ValueError("tamanho errado")
                    s = pygame.image.fromstring(dados, (DC_AV_LADO, DC_AV_LADO), "RGBA").convert_alpha()
                    self._dc_av[k] = {DC_AV_LADO: s}
                except Exception as ex:
                    print("avatar %s: %s" % (k[0], ex), file=sys.stderr)
                    self._dc_av[k] = "erro"
                self._at_ver += 1
            t = threading.Thread(target=busca)
            t.daemon = True
            t.start()
            return None
        if not isinstance(img, dict):
            return None
        if lado not in img:
            img[lado] = pygame.transform.smoothscale(img[DC_AV_LADO], (lado, lado))
        return img[lado]

    def dc_rosto(self, s, p, cx, cy, lado, fundo):
        """Foto (ou a inicial, enquanto carrega) com anel verde se a pessoa esta falando e selo de mudo/surdo."""
        if p.get("falando"):
            s.blit(self.circulo_suave(DC_VERDE, lado + 10), (cx - (lado + 10) // 2, cy - (lado + 10) // 2))
            s.blit(self.circulo_suave(fundo, lado + 4), (cx - (lado + 4) // 2, cy - (lado + 4) // 2))
        img = self.dc_avatar(p, lado)
        if img is not None:
            s.blit(img, (cx - lado // 2, cy - lado // 2))
        else:
            s.blit(self.circulo_suave(BOTAO, lado), (cx - lado // 2, cy - lado // 2))
            inicial = (p.get("nome") or "?")[:1].upper()
            f = self.f_gra if lado >= 56 else self.f_med
            self.escreve(inicial, f, CINZA, (cx, cy - f.get_height() // 2), "centro", s)
        if p.get("mudo") or p.get("surdo"):
            d = max(18, lado // 3)
            bx, by = cx + lado // 2 - d // 2, cy + lado // 2 - d // 2
            s.blit(self.circulo_suave(fundo, d + 4), (bx - (d + 4) // 2, by - (d + 4) // 2))
            s.blit(self.circulo_suave(VERMELHO, d), (bx - d // 2, by - d // 2))
            self.poe_icone(s, "fone_cheio_off" if p.get("surdo") else "mic_cheio_off", bx, by, BRANCO, d / 76.0)

    def dc_grade(self, s, area, pessoas):
        """Todo mundo da call em grade: foto grande e nome embaixo; quem fala fica com anel e nome verdes."""
        n = len(pessoas)
        if n <= 3:
            lado, cols = 84, n
        elif n <= 5:
            lado, cols = 72, n
        else:
            lado, cols = 50, 5
        linhas = min(2, (n + cols - 1) // cols)
        mostra = pessoas[:cols * linhas]
        if n > len(mostra):
            mostra = pessoas[:cols * linhas - 1]       # ultimo lugar vira "+N"
        cel_w, cel_h = min(92, (area.w - 16) // cols), lado + 34
        x0 = area.centerx - cel_w * cols // 2
        y0 = area.y + 14 + (area.h - 14 - cel_h * linhas) // 2
        for i, p in enumerate(mostra):
            cx = x0 + (i % cols) * cel_w + cel_w // 2
            cy = y0 + (i // cols) * cel_h + lado // 2 + 4
            self.dc_rosto(s, p, cx, cy, lado, CARTAO)
            nome = self.cabe(p["nome"], (self.f_peq_n,), cel_w - 6)[0]
            self.escreve(nome, self.f_peq_n, DC_VERDE if p.get("falando") else (210, 216, 224),
                         (cx, cy + lado // 2 + 7), "centro", s)
        if n > len(mostra):
            i = len(mostra)
            cx = x0 + (i % cols) * cel_w + cel_w // 2
            cy = y0 + (i // cols) * cel_h + lado // 2 + 4
            s.blit(self.circulo_suave(BOTAO, lado), (cx - lado // 2, cy - lado // 2))
            self.escreve("+%d" % (n - len(mostra)), self.f_med, BRANCO, (cx, cy - 10), "centro", s)

    def desenha_discord(self, s):
        d = self.at_topo(s, "discord_app" if "discord_app" in ICONES_PRONTOS else "discord", "Discord", DISCORD_COR)
        ok = d.get("ok")
        mic, dc = d.get("mic") or {}, d.get("discord") or {}
        agora = time.time()
        rpc = dc.get("rpc") == "ok"                    # conectado ao Discord (nomes, fotos e mudo do Discord)
        canal = dc.get("canal") if rpc else None
        outros = [p for p in dc.get("pessoas") or [] if not p.get("eu")] if canal else []
        if ok and not (self._at_msg and agora - self._at_msg[1] < 2.0):
            if canal:
                txt = self.cabe(canal, (self.f_peq_n,), 200)[0]
                x = W - 14 - self.escreve(txt, self.f_peq_n, BRANCO, (W - 14, 12), "dir", s) - 8
                self.escreve("na call ·", self.f_peq, DC_VERDE, (x, 12), "dir", s)
            elif dc.get("som"):
                self.escreve("na call", self.f_peq_n, DC_VERDE, (W - 14, 12), "dir", s)
            else:
                self.escreve("aberto · fora da call" if dc.get("aberto") else "fechado no PC", self.f_peq, CINZA,
                             (W - 14, 12), "dir", s)
        # ---- a call (ocupa tudo em cima)
        area = DC_CALL
        surdo = dc.get("surdo")
        ret_arredondado(s, CARTAO, area, 14)
        if surdo:
            ret_arredondado(s, VERMELHO, area, 14, 2)
        # quem fala: so o anel verde na foto (o quadro todo nao acende, a pedido)
        if not ok:
            self.dc_aviso(s, area, "fone_cheio_off", "PC fora do ar", "ligue o PC na página 4 da tela inicial")
        elif canal and outros:
            if surdo:
                self.escreve("VOCÊ ESTÁ SURDO", self.f_peq_n, VERMELHO, (area.centerx, area.y + 6), "centro", s)
            self.dc_grade(s, area, outros)
        elif canal:
            self.dc_aviso(s, area, "fone_cheio", "Só você na call", canal)
        elif rpc:
            self.dc_aviso(s, area, "discord", "Fora da call", "entre num canal de voz no Discord")
        else:
            self.dc_sem_rpc(s, area, dc, agora)
        # ---- embaixo (pilulas): Voltar, microfone (no lugar do volume), ensurdecer e abrir
        self.pilula(s, pygame.Rect(8, 226, 88, 40), "seta_voltar", "Voltar", BRANCO)
        mudo = dc.get("mudo") if rpc else mic.get("mudo")
        r = DC_MIC
        ret_arredondado(s, mistura(CARTAO, VERMELHO, 0.3) if mudo else CARTAO, r, r.h // 2)
        s.blit(self.circulo_suave(VERMELHO if mudo else mistura(CARTAO, CIANO, 0.3), 30), (r.x + 6, r.y + 5))
        self.poe_icone(s, "mic_cheio_off" if mudo else "mic_cheio", r.x + 21, r.centery, BRANCO if mudo else CIANO,
                       0.36)
        nivel = 0.0 if mudo else min(1.0, mic.get("nivel", 0) * 4)
        self.escreve("Mudo" if mudo else ("Falando" if nivel > 0.25 else "Microfone"), self.f_peq_n,
                     VERMELHO if mudo else BRANCO, (r.x + 44, r.y + 6), sup=s)
        barra = pygame.Rect(r.x + 44, r.y + 25, r.w - 60, 6)
        ret_arredondado(s, BOTAO, barra, 3)
        if nivel > 0.02:
            ret_arredondado(s, CIANO, (barra.x, barra.y, max(6, int(barra.w * nivel)), barra.h), 3)
        r = DC_SURDO
        ret_arredondado(s, mistura(CARTAO, VERMELHO, 0.3) if surdo else CARTAO, r, r.h // 2)
        s.blit(self.circulo_suave(VERMELHO if surdo else mistura(CARTAO, DC_VERDE, 0.3), 30), (r.x + 6, r.y + 5))
        self.poe_icone(s, "fone_cheio_off" if surdo else "fone_cheio", r.x + 21, r.centery,
                       BRANCO if surdo else DC_VERDE, 0.36)
        self.escreve("Surdo" if surdo else "Ensurdecer", self.f_peq_n, VERMELHO if surdo else BRANCO,
                     (r.x + 42, r.centery - 8), sup=s)
        if self.dc_rpc() == "autorizar":
            self.pilula(s, DC_ABRIR, None, "Conectar", LARANJA, mistura(CARTAO, LARANJA, 0.3), LARANJA)
        else:
            self.pilula(s, DC_ABRIR, "discord", "Abrir", DISCORD_COR, e=0.36)

    def dc_aviso(self, s, area, icone, l1, l2):
        self.poe_icone(s, icone, area.centerx, area.y + 62, (110, 120, 132), 1.0)
        self.escreve(l1, self.f_gra, BRANCO, (area.centerx, area.y + 100), "centro", s)
        self.escreve(self.cabe(l2, (self.f_txt,), area.w - 30)[0], self.f_txt, CINZA,
                     (area.centerx, area.y + 134), "centro", s)

    def dc_sem_rpc(self, s, area, dc, agora):
        """Sem conexao com o Discord: so o som da call (medidor do Windows) e como conectar."""
        st = dc.get("rpc") or "sem_config"
        surdo, som = dc.get("surdo"), dc.get("som")
        nivel = 0.0 if surdo else min(1.0, dc.get("nivel", 0) * 3)
        estado = "Surdo" if surdo else (("Alguém fala" if nivel > 0.1 else "Ouvindo") if som else "Sem call")
        self.poe_icone(s, "fone_cheio_off" if surdo else "fone_cheio", area.centerx, area.y + 48, DC_VERDE, 0.9)
        self.escreve(estado, self.f_gra, VERMELHO if surdo else BRANCO, (area.centerx, area.y + 78), "centro", s)
        n, x0, larg = 24, area.x + 40, area.w - 80
        for i in range(n):
            mexe = 0.55 + 0.45 * math.sin(agora * 9 + i * 1.7) if nivel > 0.02 else 1.0
            h = 3 + int(26 * nivel * mexe)
            ret_arredondado(s, DC_VERDE if nivel > 0.02 else (52, 62, 74),
                            (x0 + i * larg // n, area.y + 142 - h, max(3, larg // n - 5), h), 2)
        dica = {"aguardando": "Aceite a janela \"Autorizar\" no Discord do PC para ver os nomes.",
                "autorizar": "Toque em Conectar e aceite a janela no PC para ver os nomes.",
                "desconectado": "Discord fechado no PC: abra para ver os nomes e as fotos."}.get(st, "")
        if dica:
            self.escreve(dica, self.f_peq, CINZA, (area.centerx, area.y + 156), "centro", s)

    def desenha_at_bloco(self, s, b):
        """Cartoes da pagina 5 da tela inicial: Atalhos do PC e Discord."""
        d = self.at_dados()
        r, ok = b.ret, d.get("ok")
        ret_arredondado(s, CARTAO, r, 12)
        pygame.draw.circle(s, b.cor, (r.x + 14, r.y + 16), 3)
        self.escreve(b.rotulo.upper(), self.f_peq_n, (138, 148, 160), (r.x + 24, r.y + 9), sup=s)
        cx = r.centerx
        mic, dc = d.get("mic") or {}, d.get("discord") or {}
        fala = [p for p in dc.get("pessoas") or [] if p.get("falando") and not p.get("eu")] \
            if b.chave == "discord" and dc.get("rpc") == "ok" and ok else []
        if fala:                                      # foto de quem esta falando no lugar do icone
            self.dc_rosto(s, fala[0], cx, r.y + 76, 84, CARTAO)
        elif b.chave == "discord":                    # o icone do proprio app Discord
            if "discord_app" in ICONES_PRONTOS:
                self.poe_icone(s, "discord_app", cx, r.y + 76, BRANCO, 92 / 56.0)
            else:
                s.blit(self.circulo_suave(DISCORD_COR, 92), (cx - 46, r.y + 30))
                self.poe_icone(s, "discord", cx, r.y + 76, BRANCO, 1.0)
        else:
            s.blit(self.circulo_suave(mistura(CARTAO, CIANO, 0.18), 92), (cx - 46, r.y + 30))
            self.poe_icone(s, b.icone, cx, r.y + 76, CIANO, 0.95)
        if not d:
            l1, l2, c1 = "conectando...", "", CINZA
        elif not ok:
            l1, l2, c1 = "PC fora do ar", "ligue o PC na página 4", CINZA
        elif b.chave == "atalhos":
            l1 = "Microfone mudo" if mic.get("mudo") else "Microfone ligado"
            c1 = VERMELHO if mic.get("mudo") else BRANCO
            vol = "mudo" if d.get("pc_mudo") else "%s%%" % d.get("vol", "–")
            l2 = "%s · %s" % ((d.get("saida") or {}).get("nome", "?"), vol)
        else:
            rpc = dc.get("rpc") == "ok"
            outros = [p for p in dc.get("pessoas") or [] if not p.get("eu")]
            falando = [p["nome"] for p in outros if p.get("falando")]
            if dc.get("som"):
                l1, c1 = "Na call", (60, 205, 120)
                if rpc and falando:
                    l1, c1 = ", ".join(falando), (60, 205, 120)       # quem fala aparece no lugar
            else:
                l1, c1 = ("Fora da call" if dc.get("aberto") else "Fechado no PC"), BRANCO
            mudo = dc.get("mudo") if rpc else mic.get("mudo")
            l2 = ("mic mudo" if mudo else "mic ligado") + (" · surdo" if dc.get("surdo") else "")
            if rpc and dc.get("canal"):
                l2 = "%s · %d %s" % (dc["canal"], len(outros), "pessoa" if len(outros) == 1 else "pessoas")
            l1 = self.cabe(l1, (self.f_med,), r.w - 20)[0]
        self.escreve(l1, self.f_med, c1, (cx, r.bottom - 58), "centro", s)
        self.escreve(self.cabe(l2, (self.f_peq,), r.w - 20)[0], self.f_peq, CINZA, (cx, r.bottom - 34), "centro", s)

    # ---- pagina 5: o bichinho Bit
    def pet_dados(self):
        if getattr(self, "_pet", None) is None:
            self._pet = self.le_json(PET_ARQ) or {}
            if "f" not in self._pet:
                self._pet = {"f": 80.0, "t": time.time()}
        return self._pet

    def pet_felicidade(self, agora):
        d = self.pet_dados()
        return max(0.0, min(100.0, d["f"] - max(0.0, agora - d["t"]) / 3600.0 * 4))   # cai 4% por hora

    def pet_estado(self, agora):
        """(estado, felicidade, jogo): feliz (carinho), danca (musica), jogo, dorme, triste ou normal."""
        f = int(self.pet_felicidade(agora))
        pc = getattr(self, "_pc", None) or {}
        jogo = (pc.get("fps") or {}).get("jogo") if pc.get("ok") else None
        if agora - getattr(self, "_pet_toque", 0) < 6:
            est = "feliz"
        elif self.sp_estado().get("ok") and self.sp_estado().get("tocando"):
            est = "danca"
        elif jogo:
            est = "jogo"
        elif time.localtime(agora).tm_hour < 7 and agora - self.ultimo_uso > 60:
            est = "dorme"
        elif f < 30:
            est = "triste"
        else:
            est = "normal"
        return (est, f, jogo)

    def pet_carinho(self):
        agora = time.time()
        d = self.pet_dados()
        d["f"], d["t"] = min(100.0, self.pet_felicidade(agora) + 8), agora
        self._pet_toque = agora
        try:
            with open(PET_ARQ + ".tmp", "w") as f:
                json.dump(d, f)
            os.rename(PET_ARQ + ".tmp", PET_ARQ)
        except (IOError, OSError) as ex:
            print("pet: %s" % ex, file=sys.stderr)

    def pet_sprite(self, olhos, boca, rosado):
        k = ("pet", olhos, boca, rosado, CIANO)
        img = self.icones.get(k)
        if img is None:
            E = 7
            img = pygame.Surface((16 * E, len(PET_CORPO) * E), pygame.SRCALPHA, 32)
            img.fill((0, 0, 0, 0))
            cores = {"o": mistura(CIANO, (0, 0, 0), 0.55), "b": CIANO, "l": mistura(CIANO, (255, 255, 255), 0.55),
                     "a": (250, 205, 70)}
            for y, linha in enumerate(PET_CORPO):
                for x, ch in enumerate(linha):
                    if ch in cores:
                        img.fill(tuple(cores[ch]) + (255,), (x * E, y * E, E, E))
            for x, y in PET_OLHOS[olhos] + PET_BOCA[boca]:
                img.fill((18, 22, 28, 255), (x * E, y * E, E, E))
            if olhos == "abertos":                    # brilho no olho
                for x, y in ((5, 6), (10, 6)):
                    img.fill((255, 255, 255, 255), (x * E, y * E, 3, 3))
            if rosado:
                for x, y in ((3, 9), (12, 9)):
                    img.fill((255, 130, 150, 255), (x * E, y * E, E, E))
            self.icones[k] = img
        return img

    def pixels(self, s, desenho, x, y, e, cor):
        for j, linha in enumerate(desenho):
            for i, ch in enumerate(linha):
                if ch == "x":
                    s.fill(cor, (int(x) + i * e, int(y) + j * e, e, e))

    # ---- aquario: pagina 5 da tela inicial (bloco vivo) e tela cheia (toque = comida)
    def aq_noite(self):
        agora = time.time()
        if agora - getattr(self, "_aq_noite_em", 0) > 5:
            h = time.localtime(agora).tm_hour
            self._aq_noite, self._aq_noite_em = h >= 19 or h < 6, agora
        return self._aq_noite

    def aq_fundo(self, tam, arredondado):
        """Agua em degrade, raios de luz, areia, pedras (fica em cache: uma por tamanho/dia-noite)."""
        noite = self.aq_noite()
        k = ("aq_fundo", tam, arredondado, noite, FUNDO)
        if k in self.icones:
            return self.icones[k]
        w, h = tam
        f = pygame.Surface((w, h))
        cima, baixo = ((14, 40, 78), (4, 14, 32)) if noite else ((40, 140, 200), (10, 52, 102))
        for y in range(h):
            f.fill(mistura(cima, baixo, y / float(h)), (0, y, w, 1))
        luz = pygame.Surface((w, h), pygame.SRCALPHA, 32)           # raios de luz vindos da superficie
        for i, x0 in enumerate((0.12, 0.34, 0.58, 0.8)):
            x0 = int(w * x0)
            larg = 18 + 10 * (i % 2)
            pygame.draw.polygon(luz, (255, 255, 255, 16 if noite else 26),
                                [(x0, 0), (x0 + larg, 0), (x0 + larg + 70, h), (x0 + 40, h)])
        f.blit(luz, (0, 0))
        areia_y = h - self.aq_areia(h)
        cor_a, cor_b = ((70, 64, 52), (44, 40, 34)) if noite else ((214, 186, 128), (160, 132, 86))
        pontos = [(0, h)]
        for x in range(0, w + 8, 8):
            pontos.append((x, areia_y + int(3 * math.sin(x * 0.045) + 2 * math.sin(x * 0.11))))
        pontos.append((w, h))
        pygame.draw.polygon(f, cor_a, pontos)
        sorte = random.Random(5)
        for _ in range(w // 3):
            x, y = sorte.randint(0, w - 1), sorte.randint(areia_y + 4, h - 1)
            f.set_at((x, y), mistura(cor_a, cor_b, sorte.random()))
        for x, rw, rh, c in ((0.08, 34, 18, (110, 110, 120)), (0.15, 20, 12, (90, 92, 104)),
                             (0.86, 40, 22, (100, 104, 116))):
            c = mistura(c, (0, 0, 0), 0.5) if noite else c
            rr = pygame.Rect(int(w * x) - rw // 2, areia_y - rh // 2 + 4, rw, rh)
            pygame.draw.ellipse(f, c, rr)
            pygame.draw.ellipse(f, mistura(c, (255, 255, 255), 0.25), rr.inflate(-rw // 2, -rh // 2).move(-3, -3))
        pygame.draw.ellipse(f, (60, 64, 74), (int(w * 0.79) - 7, areia_y - 3, 14, 7))     # pedra do aerador
        # bauzinho de tesouro na areia
        bx, by = int(w * 0.66), areia_y - 6
        bau = (120, 74, 34) if not noite else (70, 44, 22)
        f.fill(bau, (bx, by, 26, 14))
        pygame.draw.ellipse(f, mistura(bau, (255, 255, 255), 0.15), (bx, by - 6, 26, 12))
        f.fill((230, 190, 60) if not noite else (130, 110, 40), (bx + 11, by + 2, 4, 5))
        if arredondado:
            canto = pygame.Surface((w, h))
            canto.fill(FUNDO)
            ret_arredondado(canto, (255, 0, 255), (0, 0, w, h), 12)
            canto.set_colorkey((255, 0, 255))
            f.blit(canto, (0, 0))
            ret_arredondado(f, (70, 130, 170) if not noite else (40, 64, 96), (0, 0, w, h), 12, 1)
        f = f.convert()
        self.icones[k] = f
        return f

    def aq_areia(self, h):
        return max(18, int(h * 0.12))

    def aq_peixe_spr(self, esp, quadro, esquerda):
        """Peixe desenhado em 2x e reduzido (bordas suaves); 4 quadros de rabo balancando."""
        k = ("aq_peixe", esp, quadro, esquerda)
        if k in self.icones:
            return self.icones[k]
        cor, det, L, A, listras, _vel = AQ_PEIXES[esp]
        if esquerda:
            spr = pygame.transform.flip(self.aq_peixe_spr(esp, quadro, False), True, False)
            self.icones[k] = spr
            return spr
        e = 2
        cw, ch = int(L * 1.45) * e, int(A * 1.7) * e
        s = pygame.Surface((cw, ch), pygame.SRCALPHA, 32)
        cy = ch // 2
        corpo = pygame.Rect(int(L * 0.4 * e), cy - A * e // 2, L * e, A * e)
        escuro = mistura(cor, (0, 0, 0), 0.35)
        cauda = det if esp in (1,) else mistura(cor, det, 0.3)
        balanco = math.sin(quadro * math.pi / 2) * A * 0.22 * e
        ta = A * 0.5 * e
        tx = int(L * 0.5 * e)
        pygame.draw.polygon(s, cauda, [(tx, cy), (2, cy - ta + balanco), (int(L * 0.12 * e), cy + balanco * 0.3),
                                       (2, cy + ta + balanco)])
        # barbatana de cima
        pygame.draw.polygon(s, escuro, [(corpo.x + corpo.w * 0.3, corpo.y + 4), (corpo.x + corpo.w * 0.45, corpo.y - A * 0.35 * e),
                                        (corpo.x + corpo.w * 0.7, corpo.y + 4)])
        pygame.draw.ellipse(s, cor, corpo)
        barriga = pygame.Rect(corpo.x + corpo.w // 6, corpo.centery, corpo.w * 2 // 3, corpo.h // 2 - 2)
        pygame.draw.ellipse(s, mistura(cor, (255, 255, 255), 0.28), barriga)
        for i in range(listras):
            fx = (i + 1) / float(listras + 1) * 0.8 + 0.05
            x = corpo.x + int(corpo.w * fx)
            meia = int(corpo.h / 2.0 * math.sqrt(max(0.0, 1 - (2 * fx - 1) ** 2))) - 2
            if meia > 2:
                pygame.draw.ellipse(s, det, (x - 2 * e, corpo.centery - meia, 4 * e if A > 10 else 3 * e, meia * 2))
        pygame.draw.ellipse(s, escuro, corpo, e)
        # barbatana do lado (balanca junto)
        pygame.draw.polygon(s, escuro, [(corpo.x + corpo.w * 0.45, corpo.centery + 2),
                                        (corpo.x + corpo.w * 0.33, corpo.centery + A * 0.3 * e - balanco * 0.4),
                                        (corpo.x + corpo.w * 0.55, corpo.centery + 3)])
        # olho
        ox, oy, orr = corpo.x + int(corpo.w * 0.8), corpo.centery - A * e // 7, max(3, A * e // 6)
        pygame.draw.circle(s, (255, 255, 255), (ox, oy), orr)
        pygame.draw.circle(s, (10, 14, 20), (ox + 1, oy), max(2, orr * 3 // 5))
        spr = pygame.transform.smoothscale(s, (cw // e, ch // e)).convert_alpha()
        self.icones[k] = spr
        return spr

    def aq_bolha_spr(self, d):
        k = ("aq_bolha", d)
        if k not in self.icones:
            s = pygame.Surface((d * 2 + 2, d * 2 + 2), pygame.SRCALPHA, 32)
            pygame.draw.circle(s, (200, 235, 255, 70), (d + 1, d + 1), d)
            pygame.draw.circle(s, (220, 245, 255, 200), (d + 1, d + 1), d, 1)
            s.fill((255, 255, 255, 230), (d - d // 3, d - d // 3, max(1, d // 2), max(1, d // 2)))
            self.icones[k] = s.convert_alpha()
        return self.icones[k]

    def aq_estado(self, area):
        """Simulacao em coordenadas da area atual; trocar de area (bloco <-> tela cheia) reescala."""
        aq = getattr(self, "_aq", None)
        if aq is None:
            sorte = random.Random()
            peixes = []
            for i, esp in enumerate(AQ_PEIXES):
                p = {"esp": i, "x": sorte.uniform(0.15, 0.85) * area.w, "y": sorte.uniform(0.2, 0.7) * area.h,
                     "vx": sorte.choice((-1, 1)) * esp[5] * 0.5, "vy": 0.0, "alvo": None, "troca": 0,
                     "esq": False, "fase": sorte.random() * 6.3, "foge": 0}
                peixes.append(p)
            dados = self.le_json(AQUARIO_ARQ) or {}
            aq = self._aq = {"area": pygame.Rect(area), "peixes": peixes, "comida": [], "bolhas": [], "coluna": [],
                             "sujo": [], "t": time.time(), "bolha_em": 0, "comeu": dados.get("comeu", 0),
                             "rnd": sorte, "quadro": 0}
        velha = aq["area"]
        if velha.size != area.size:
            fx, fy = area.w / float(velha.w), area.h / float(velha.h)
            for p in aq["peixes"]:
                p["x"], p["y"], p["alvo"] = p["x"] * fx, p["y"] * fy, None
            aq["comida"] = [[c[0] * fx, c[1] * fy, c[2]] for c in aq["comida"]]
            aq["bolhas"], aq["coluna"] = [], []
        if velha != area:
            aq["sujo"] = []
        aq["area"] = pygame.Rect(area)
        return aq

    def desenha_aquario(self, s, area, cheia):
        """Parte parada (agua, areia, pedras) na base; os peixes vem no efeito 'aquario'."""
        s.blit(self.aq_fundo(area.size, not cheia), area.topleft)
        if cheia:
            for b in self.botoes():
                self.desenha_botao(s, b)
            agora = time.time()
            if agora > RELOGIO_OK:
                self.escreve(time.strftime("%H:%M", time.localtime(agora)), self.f_gra, BRANCO, (W - 14, 8),
                             "dir", s)
            comeu = self.aq_estado(area)["comeu"]
            if not comeu or agora - comeu > 8 * 3600:
                txt, cor = "os peixes estão com fome · toque na água", (255, 220, 120)
            else:
                horas = int((agora - comeu) // 3600)
                txt = "alimentados há %s" % ("%d h" % horas if horas else "pouco")
                cor = (200, 225, 245)
            self.escreve(txt, self.f_peq, cor, (60, 18), sup=s)
        else:
            self.escreve("Aquário", self.f_med, BRANCO, (area.x + 14, area.y + 10), sup=s)
            self.escreve("toque para dar comida", self.f_peq, (200, 225, 245), (area.x + 14, area.y + 32), sup=s)
        self._ef.append(("aquario", pygame.Rect(area), cheia))

    def aq_comida(self, pos):
        aq = getattr(self, "_aq", None)
        if aq is None:
            return
        a = aq["area"]
        x, y = pos[0] - a.x, pos[1] - a.y
        r = aq["rnd"]
        for i in range(3):
            aq["comida"].append([min(a.w - 6, max(6, x + r.uniform(-10, 10))), max(4, min(y, 30) - i * 5), time.time()])
        for p in aq["peixes"]:                      # tocar em cima de um peixe: ele foge rapido
            if math.hypot(p["x"] - x, p["y"] - y) < 28:
                p["foge"] = time.time() + 0.8
                p["vx"] = (1 if p["x"] >= x else -1) * 160
        self.aq_som([(1500, 0.012), (1250, 0.012), (1050, 0.012), (880, 0.014), (720, 0.02)])

    def aq_som(self, notas):
        """Som no buzzer em outra thread (a animacao nao trava); um som por vez."""
        if not self.hw or getattr(self, "_aq_tocando", False) or getattr(self, "morse_tocando", False):
            return
        import threading
        self._aq_tocando = True

        def roda():
            try:
                for f, d in notas:
                    self.hw.som(f)
                    time.sleep(d)
                self.hw.som(0)
            finally:
                self._aq_tocando = False
        t = threading.Thread(target=roda)
        t.daemon = True
        t.start()

    def aq_passo(self, aq, agora, dt):
        a, r = aq["area"], aq["rnd"]
        areia = a.h - self.aq_areia(a.h)
        noite = self.aq_noite()
        lento = 0.6 if noite else 1.0
        # comida afunda balancando; some 25 s depois de chegar na areia
        viva = []
        for c in aq["comida"]:
            if c[1] < areia - 3:
                c[1] += 22 * dt
                c[0] += math.sin(agora * 3 + c[2]) * 6 * dt
            if agora - c[2] < 40:
                viva.append(c)
        aq["comida"] = viva
        lider = aq["peixes"][AQ_CARDUME[0]]
        for p in aq["peixes"]:
            cor, det, L, A, listras, vel = AQ_PEIXES[p["esp"]]
            vel *= lento
            alvo = None
            if aq["comida"]:
                c = min(aq["comida"], key=lambda c: (c[0] - p["x"]) ** 2 + (c[1] - p["y"]) ** 2)
                alvo, vel = (c[0], c[1]), vel * 2.4
            elif p["esp"] in AQ_CARDUME[1:]:
                k = AQ_CARDUME.index(p["esp"])
                alvo = (lider["x"] - (14 + 8 * k) * (1 if lider["vx"] > 0 else -1), lider["y"] + (k - 1.5) * 9)
                vel *= 1.3
            else:
                if p["alvo"] is None or agora > p["troca"] or math.hypot(p["alvo"][0] - p["x"], p["alvo"][1] - p["y"]) < 10:
                    p["alvo"] = (r.uniform(20, a.w - 20), r.uniform(a.h * 0.15, areia - A - 4))
                    p["troca"] = agora + r.uniform(4, 9)
                alvo = p["alvo"]
            if agora < p["foge"]:
                vel *= 4
            else:
                dx, dy = alvo[0] - p["x"], alvo[1] - p["y"]
                d = math.hypot(dx, dy) or 1.0
                ax, ay = dx / d * vel, dy / d * vel * 0.6
                k = min(1.0, dt * 2.2)
                p["vx"] += (ax - p["vx"]) * k
                p["vy"] += (ay - p["vy"]) * k
            p["x"] += p["vx"] * dt
            p["y"] += (p["vy"] + math.sin(agora * 1.7 + p["fase"]) * 4) * dt
            p["x"] = min(a.w - L * 0.5, max(L * 0.5, p["x"]))
            p["y"] = min(areia - A * 0.6, max(A * 0.8, p["y"]))
            if abs(p["vx"]) > 4:
                p["esq"] = p["vx"] < 0
            # comeu?
            for c in aq["comida"]:
                if math.hypot(c[0] - (p["x"] + (-L if p["esq"] else L) * 0.45), c[1] - p["y"]) < 9:
                    aq["comida"].remove(c)
                    aq["comeu"] = agora
                    aq["bolhas"].append([p["x"], p["y"] - 4, 2, agora])
                    self.aq_som([(2300, 0.02), (0, 0.03), (2800, 0.025)])
                    if agora - getattr(self, "_aq_salvo", 0) > 30:
                        self._aq_salvo = agora
                        try:
                            with open(AQUARIO_ARQ, "w") as f:
                                json.dump({"comeu": agora}, f)
                        except (IOError, OSError):
                            pass
                    break
            if r.random() < dt * 0.04:                      # bolhinha de vez em quando
                aq["bolhas"].append([p["x"] + (-L if p["esq"] else L) * 0.5, p["y"], 2, agora])
        # bolhas do aerador (canto direito, perto da pedra): ficam numa coluna so
        if agora - aq["bolha_em"] > 0.6:
            aq["bolha_em"] = agora
            aq["coluna"].append([a.w * 0.79 + r.uniform(-3, 3), areia - 2, r.choice((2, 3, 3, 4, 5)), agora])
        for lista, limite in ((aq["bolhas"], 8), (aq["coluna"], 14)):
            for b in lista:
                b[1] -= (26 + b[2] * 5) * dt
            lista[:] = [b for b in lista if b[1] > 6][-limite:]

    def efeito_aquario(self, agora, area, cheia):
        aq = self.aq_estado(area)
        if agora - aq["t"] < 1.0 / AQ_FPS:
            return
        dt = min(0.2, agora - aq["t"])
        aq["t"] = agora
        self.aq_passo(aq, agora, dt)
        s = self.sup
        dentro = area.inflate(-4, -4)
        areia_y = area.bottom - self.aq_areia(area.h)
        noite = self.aq_noite()
        # partes fixas do quadro (algas e coluna de bolhas): calculadas 1x por area / dia-noite
        fixo = aq.get("fixo")
        if fixo is None or fixo[0] != (tuple(area), noite):
            algas = []
            for i, (fx, alt, cor) in enumerate(((0.05, 0.42, (40, 160, 80)), (0.22, 0.3, (60, 190, 90)),
                                                (0.5, 0.36, (30, 140, 90)), (0.95, 0.46, (50, 170, 70)))):
                x0, h = area.x + int(area.w * fx), int(area.h * alt)
                ys = [areia_y + 2 - int(h * k / 6.0) for k in range(7)]
                algas.append((x0, ys, i * 1.7, mistura(cor, (0, 0, 0), 0.45) if noite else cor))
            colx = area.x + int(area.w * 0.79)
            coluna = pygame.Rect(colx - 10, area.y + 4, 20, areia_y - area.y - 2).clip(dentro)
            caixas = [pygame.Rect(x0 - 12, ys[-1] - 6, 24, ys[0] - ys[-1] + 8).clip(dentro)
                      for x0, ys, _f, _c in algas]
            fixo = aq["fixo"] = ((tuple(area), noite), algas, coluna, caixas)
        _k, algas, coluna, caixas = fixo
        desenhos = []
        spr = []
        for c in aq["comida"]:
            x, y = area.x + int(c[0]) - 2, area.y + int(c[1]) - 2
            spr.append((None, (x, y)))
            desenhos.append(pygame.Rect(x, y, 5, 5))
        for p in aq["peixes"]:
            quadro = int(agora * (4 + abs(p["vx"]) * 0.12) + p["fase"]) % 4
            img = self.aq_peixe_spr(p["esp"], quadro, p["esq"])
            w, h = img.get_size()
            pos = (area.x + int(p["x"]) - w // 2, area.y + int(p["y"]) - h // 2)
            spr.append((img, pos))
            desenhos.append(pygame.Rect(pos[0], pos[1], w, h))
        for lista in (aq["bolhas"], aq["coluna"]):
            for b in lista:
                img = self.aq_bolha_spr(b[2])
                spr.append((img, (area.x + int(b[0] + math.sin(agora * 4 + b[3] * 7) * 2) - b[2],
                                  area.y + int(b[1]))))
        for b in aq["bolhas"]:
            desenhos.append(pygame.Rect(area.x + int(b[0]) - b[2] - 4, area.y + int(b[1]) - 2, b[2] * 2 + 10,
                                        b[2] * 2 + 8))
        sujos = [r.clip(dentro) for r in aq["sujo"] + desenhos]
        sujos = [r for r in sujos if r.w > 0] + caixas + [coluna]
        s.set_clip(dentro)
        base = self.base
        for r in sujos:
            s.blit(base, r, r)
        linhas, linha = pygame.draw.lines, pygame.draw.line
        sen = math.sin
        for x0, ys, fase, cor in algas:
            pts = [(x0 + int(sen(agora * 1.3 + fase + k * 0.3667) * 1.1667 * k), ys[k]) for k in range(7)]
            linhas(s, cor, False, pts, 5)
            linha(s, cor, pts[1], (pts[1][0] + 7, pts[1][1] - 6), 3)
            linha(s, cor, pts[3], (pts[3][0] - 7, pts[3][1] - 6), 3)
            linha(s, cor, pts[5], (pts[5][0] + 7, pts[5][1] - 6), 3)
        blit, fill = s.blit, s.fill
        for img, pos in spr:
            if img is None:
                fill((150, 90, 50), (pos[0], pos[1], 4, 4))
                fill((200, 140, 80), (pos[0], pos[1], 2, 2))
            else:
                blit(img, pos)
        s.set_clip(None)
        aq["sujo"] = desenhos
        pygame.display.update(sujos)

    def desenha_pet(self, s, r, agora):
        ret_gradiente(s, r, PC_CARTAO[0], PC_CARTAO[1], 14)
        ret_arredondado(s, (44, 54, 66), r, 14, 1)
        est, f, jogo = self.pet_estado(agora)
        x = r.x + 250
        self.escreve("Bit", self.f_lsa, BRANCO, (x, r.y + 16), sup=s)
        e = self.sp_estado()
        frase = {"feliz": "Adorou o carinho!",
                 "danca": "Dançando %s" % (e.get("titulo") or "a música"),
                 "jogo": "Torcendo por você no %s" % (jogo or "jogo"),
                 "dorme": "Dormindo... não acorda ele",
                 "triste": "Com saudade. Faz um carinho?",
                 "normal": saudacao().rstrip("!") + "! Tudo tranquilo por aqui"}[est]
        for i, l in enumerate(self.quebra(frase, self.f_med, r.right - 16 - x, 2)):
            self.escreve(l, self.f_med, (215, 222, 232), (x, r.y + 70 + i * 22), sup=s)
        self.escreve("Felicidade", self.f_peq_n, CINZA, (x, r.y + 122), sup=s)
        self.escreve("%d%%" % f, self.f_peq_n, BRANCO, (r.right - 16, r.y + 122), "dir", s)
        barra = pygame.Rect(x, r.y + 140, r.right - 16 - x, 8)
        ret_arredondado(s, (44, 54, 66), barra, 4)
        cor = (255, 110, 150) if f >= 30 else (255, 150, 60)
        if f:
            ret_arredondado(s, cor, (barra.x, barra.y, max(8, barra.w * f // 100), 8), 4)
        self.escreve("toque nele para fazer carinho", self.f_peq, CINZA, (x, r.bottom - 30), sup=s)
        area = pygame.Rect(r.x + 8, r.y + 8, 226, r.h - 16)
        self._ef.append(("pet", area, r.x + 121, r.bottom - 34, est))

    def efeito_pet(self, agora, area, cx, chao, est):
        s = self.sup
        s.set_clip(area)
        s.blit(self.base, area.topleft, area)
        fundo = tuple(self.base.get_at((area.x + 4, area.y + 4))[:3])
        dx, olhos, boca, rosado = 0, "abertos", "sorriso", False
        if est == "feliz":
            dy = -int(abs(math.sin(agora * 7)) * 16)
            olhos, boca, rosado = "felizes", "aberta", True
        elif est == "danca":
            dx = int(math.sin(agora * 4) * 12)
            dy = -int(abs(math.sin(agora * 8)) * 7)
            olhos, boca = "felizes", ("aberta" if int(agora * 4) % 2 else "sorriso")
        elif est == "dorme":
            dy = int(round(math.sin(agora * 1.2) * 2))
            olhos, boca = "fechados", "o"
        elif est == "triste":
            dy, boca = int(round(math.sin(agora) * 1)), "triste"
        elif est == "jogo":
            dy, olhos = int(round(math.sin(agora * 2) * 2)), "lado"
        else:
            dy = int(round(math.sin(agora * 2) * 3))
            if agora % 4.0 < 0.15:
                olhos = "fechados"
        spr = self.pet_sprite(olhos, boca, rosado)
        w, h = spr.get_size()
        sw = max(30, 84 + dy * 2)
        pygame.draw.ellipse(s, mistura(fundo, (0, 0, 0), 0.4), (cx - sw // 2 + dx, chao - 5, sw, 11))
        s.blit(spr, (cx - w // 2 + dx, chao - h + 4 + dy))
        topo = chao - h
        for i in range(3):
            fr = (agora * 0.7 + i / 3.0) % 1.0
            if est == "feliz":
                self.pixels(s, PIX_CORACAO, cx - 52 + i * 40 + 5 * math.sin(agora * 3 + i), topo - fr * 46, 3,
                            mistura(fundo, (255, 110, 150), 1 - fr))
            elif est == "danca":
                self.pixels(s, PIX_NOTA, cx - 70 + i * 60, topo + 10 - fr * 50, 3,
                            mistura(fundo, SPOTIFY_VERDE, 1 - fr))
            elif est == "dorme":
                fr = (agora * 0.35 + i / 3.0) % 1.0
                self.pixels(s, PIX_Z, cx + 40 + fr * 26, topo + 14 - fr * 50, 2 + i % 2,
                            mistura(fundo, (190, 200, 255), 1 - fr))
        s.set_clip(None)
        pygame.display.update(area)

    def efeito_eq(self, agora, x, yb):
        """Equalizador de 4 barras ao lado de 'TOCANDO NO PC': segue o som do Spotify (nivel que a
        ponte do PC manda 25x/s). Sem a ponte nova, volta a animacao de enfeite."""
        r = pygame.Rect(x, yb - 13, 19, 14)
        self.sup.blit(self.base, r.topleft, r)
        v = self.sp_nivel()
        st = getattr(self, "_eq_v", None) or [0.0] * 4
        for i, (f, ph) in enumerate(((3.6, 0.0), (4.7, 1.3), (3.1, 2.1), (4.2, 0.7))):
            if v is None:
                h = 3 + int(10 * abs(math.sin(agora * f + ph)))
            else:
                # cada barra reage um pouco diferente; sobe na hora e desce devagar
                alvo = v ** 1.6 * (0.55 + 0.45 * abs(math.sin(agora * f * 1.7 + ph)))
                st[i] = alvo if alvo > st[i] else st[i] * 0.55 + alvo * 0.45
                h = 2 + int(11 * st[i])
            self.sup.fill(SPOTIFY_VERDE, (x + i * 5, yb - h, 3, h))
        self._eq_v = st
        pygame.display.update(r)

    def efeito_sp_barra(self, agora, x, y, larg):
        e = self.sp_mostrar() if self.modo == "spotify" else self.sp_estado()
        seg = int(self.sp_pos(e, agora))
        k = (x, y, seg)
        if k == getattr(self, "_barra_seg", None):
            return
        self._barra_seg = k
        r = pygame.Rect(x, y, larg, 24).clip(self.sup.get_rect())
        fundo = getattr(self, "_barra_fundo", {}).get(tuple(r))
        if fundo is None:
            return
        self.sup.blit(fundo, r.topleft)
        self.sp_barra(self.sup, e, agora, x, y, larg, efeito=False)
        pygame.display.update(r)

    def sp_nivel(self):
        """Nivel do som do Spotify (0 a 1), ou None se nao chegou nada agora ha pouco.
        Uma thread fica ligada na ponte (/nivel) so enquanto as barrinhas estao na tela."""
        agora = time.time()
        self._niv_quer = agora
        if not getattr(self, "_niv_thr", None):
            import threading
            self._niv = (0, 0.0)
            self._niv_thr = threading.Thread(target=self._niv_laco)
            self._niv_thr.daemon = True
            self._niv_thr.start()
        em, v = self._niv
        return v if agora - em < 0.6 else None

    def _niv_laco(self):
        import socket
        import urlparse
        u = urlparse.urlparse(SPOTIFY_PC)
        destino = (u.hostname, u.port or 80)
        while True:
            if time.time() - self._niv_quer > 1.0:
                time.sleep(0.3)
                continue
            s = None
            try:
                s = socket.create_connection(destino, 3)
                s.settimeout(3)
                s.sendall(b"GET /nivel HTTP/1.0\r\n\r\n")
                buf, cab = b"", True
                while time.time() - self._niv_quer < 1.0:
                    d = s.recv(256)
                    if not d:
                        break
                    buf += d
                    if cab:
                        if b"\r\n\r\n" not in buf:
                            continue
                        topo, buf = buf.split(b"\r\n\r\n", 1)
                        if b" 200" not in topo.split(b"\r\n", 1)[0]:
                            raise IOError("ponte sem /nivel")
                        cab = False
                    partes = buf.split(b"\n")
                    buf = partes[-1]
                    if len(partes) > 1:
                        self._niv = (time.time(), float(partes[-2]))
            except Exception as ex:
                print("nivel do som: %s" % ex, file=sys.stderr)
                # ponte antiga (sem /nivel): espera mais; rede piscou: tenta logo
                time.sleep(10 if isinstance(ex, IOError) and "sem /nivel" in str(ex) else 3)
            finally:
                if s is not None:
                    try:
                        s.close()
                    except Exception:
                        pass

    def efeito_ponto(self, agora, cx, cy):
        """Bolinha vermelha com um halo que pulsa."""
        r = pygame.Rect(cx - 10, cy - 10, 20, 20)
        self.sup.blit(self.base, r.topleft, r)
        p = round((0.5 + 0.5 * math.sin(agora * 5)) * 5) / 5.0
        fundo = tuple(self.base.get_at((r.x, cy))[:3])
        d = 8 + int(12 * p)
        self.sup.blit(self.circulo_suave(mistura(fundo, AO_VIVO, 0.55 - 0.35 * p), d), (cx - d // 2, cy - d // 2))
        self.sup.blit(self.circulo_suave(AO_VIVO, 8), (cx - 4, cy - 4))
        pygame.display.update(r)

    def efeito_clima(self, agora, zona, centro, tema, estrelas, gotas, nuvens=False, esc=1.0):
        """Icone do tempo flutuando + estrelas piscando a noite, raios girando com sol, chuva caindo."""
        s = self.sup
        s.set_clip(zona)
        s.blit(self.base, zona.topleft, zona)
        cx, cy = centro
        dy = int(round(2 * esc * math.sin(agora * 1.4)))
        if dy:
            ic = pygame.Rect(cx - int(28 * esc), cy - int(27 * esc), int(56 * esc), int(54 * esc))
            s.blit(self.base, (ic.x, ic.y + dy), ic)
        cy += dy
        fundo = tuple(self.base.get_at((zona.x + 3, zona.y + 3))[:3])
        if nuvens and tema in ("noite", "nublado", "sol"):
            livre = pygame.Rect(zona.x, zona.y, max(10, cx - int(30 * esc) - zona.x), zona.h)
            s.set_clip(livre)
            cor = mistura(fundo, (205, 215, 230), 0.33)
            for i, (yy, vel, e) in enumerate(((zona.y + 34, 4.0, 0.9), (zona.y + 56, 2.6, 0.7))):
                xx = livre.x - 34 + (agora * vel + i * 41) % (livre.w + 40)
                for ox, oy, d in ((0, 0, 14), (9, -5, 18), (20, 0, 13)):
                    d = int(d * e)
                    s.blit(self.circulo_suave(cor, d), (int(xx + ox * e), int(yy + oy * e - d // 2)))
                s.fill(cor, (int(xx + 4 * e), int(yy + 3 * e), int(24 * e), int(4 * e)))
            s.set_clip(zona)
        if tema == "noite":
            fase = agora % 8.0                        # estrela cadente a cada 8 s
            if fase < 0.8:
                t = fase / 0.8
                hx, hy = zona.right - 8 - 80 * t, zona.y + 4 + 26 * t
                for k, a in ((0, 1.0), (1, 0.65), (2, 0.35), (3, 0.15)):
                    pygame.draw.line(s, mistura(fundo, (255, 255, 255), a * (1 - 0.5 * t)),
                                     (hx + k * 7, hy - k * 2.3), (hx + (k + 1) * 7, hy - (k + 1) * 2.3), 1)
            for x, y, fase, grande in estrelas:
                b = 0.5 + 0.5 * math.sin(agora * 1.8 + fase)
                cor = mistura(tuple(self.base.get_at((x, y))[:3]), (235, 240, 255), 0.15 + 0.85 * b)
                if grande and b > 0.55:
                    s.fill(cor, (x - 1, y, 3, 1))
                    s.fill(cor, (x, y - 1, 1, 3))
                else:
                    s.fill(cor, (x, y, 1 + grande, 1 + grande))
        elif tema == "sol":
            for i in range(8):
                a = agora * 0.5 + i * math.pi / 4
                r1, r2 = 27 * esc, (31 + 2 * math.sin(agora * 2.2 + i)) * esc
                pygame.draw.line(s, (255, 205, 90), (cx + r1 * math.cos(a), cy + r1 * math.sin(a)),
                                 (cx + r2 * math.cos(a), cy + r2 * math.sin(a)), 2)
        elif tema in ("chuva", "tempestade"):
            cor = (150, 195, 255)
            for x, vel, fase in gotas:
                y = zona.y - 8 + (agora * vel + fase) % (zona.h + 8)
                pygame.draw.line(s, cor, (x, y), (x - 2, y + 6), 1)
            if tema == "tempestade" and agora % 6.0 < 0.15:
                s.fill((50, 50, 70), zona, special_flags=pygame.BLEND_RGB_ADD)
        s.set_clip(None)
        pygame.display.update(zona)

    def cursor_logo(self, agora, forcar=False):
        """Faz o "_" do simbolo S_ piscar como cursor (redesenha so esses pixels)."""
        if self.modo != "inicio" or self.aviso or not self.sos_logo or MINIMAL:
            return
        aceso = int(agora * 1.6) % 2 == 0
        if not forcar and aceso == getattr(self, "_cursor_aceso", None):
            return
        self._cursor_aceso = aceso
        area = pygame.Rect(25, 28, 7, 5)                 # traco do S_ dentro da logo (40 px)
        tela = area.move(16, 8)                          # a logo e desenhada em (16, 8)
        if aceso:
            self.sup.blit(self.sos_logo, tela.topleft, area)
        else:
            self.sup.fill(MARCA_COR, tela)
        pygame.display.update(tela)

    def desenha_paginas(self, s):
        """Bolinhas da pagina e setas indicando que da para deslizar."""
        if PAGINAS_INICIO < 2:
            return
        cy = 264
        for i in range(PAGINAS_INICIO):
            x = W // 2 + (i * 2 - (PAGINAS_INICIO - 1)) * 7
            if i == self.inicio_pag:
                pygame.draw.circle(s, BRANCO if MINIMAL else CIANO, (x, cy), 3)
            else:
                pygame.draw.circle(s, (62, 72, 86) if MINIMAL else (70, 86, 116), (x, cy), 2)

    def muda_pagina(self, nova, foco=None):
        nova %= PAGINAS_INICIO
        if nova == self.inicio_pag or self.modo != "inicio":
            return
        direcao = 1 if nova > self.inicio_pag else -1
        self.inicio_pag = nova
        if nova == 2 and not MINIMAL:
            self._anim = {}                    # monitor: os aneis enchem de novo
        self.foco = foco
        self.transicao(direcao)

    def pinta_logos(self):
        """Logo SangalliOS na cor do tema: o verde da imagem (circulo e "OS") vira a cor de destaque."""
        # (2026-12-10) era pixel a pixel: 2,2 s na placa a cada troca de cor. Agora numpy (~ms) e cache por cor.
        cache = self.__dict__.setdefault("_sos_cache", {})
        if CIANO in cache:
            self.sos_logo, self.sos_peq, self.sos_rel = cache[CIANO]
            return

        def pinta(img):
            if img is None or CIANO == (47, 212, 139):
                return img
            import numpy
            s = img.copy()
            rgb = pygame.surfarray.pixels3d(s)                   # vista direta dos pixels (w, h, 3)
            alfa = pygame.surfarray.pixels_alpha(s)
            r, g, b = [rgb[:, :, i].astype(numpy.int16) for i in range(3)]
            verde = (alfa > 0) & (g > r + 30) & (g > b + 15)     # pixel verde (inclui as bordas suaves)
            k = numpy.minimum(1.0, g[verde] / 212.0)
            for i in range(3):
                canal = rgb[:, :, i]
                canal[verde] = (CIANO[i] * k).astype(numpy.uint8)
            del rgb, alfa, canal                                  # solta a trava da superficie
            return s
        cache[CIANO] = [pinta(i) for i in self._sos_orig]
        self.sos_logo, self.sos_peq, self.sos_rel = cache[CIANO]

    def muda_tema(self, nome):
        """Troca a cor do sistema, grava a escolha e joga fora as telas prontas (montam de novo)."""
        antes = self.tema
        self.tema = aplica_tema(nome)
        if self.tema == "hacker" and antes != "hacker":
            try:
                self.hk_matrix()
            except Exception as ex:
                print("matrix: %s" % ex, file=sys.stderr)
        try:
            with open(TEMA_ARQ + ".tmp", "w") as f:
                f.write(self.tema)
                f.flush()
                os.fsync(f.fileno())
            os.rename(TEMA_ARQ + ".tmp", TEMA_ARQ)
        except (IOError, OSError) as ex:
            print("tema: %s" % ex, file=sys.stderr)
        self.telas.clear()
        self.blocos.clear()
        self.fundo = self.monta_fundo()          # o fundo tambem tem a cor do tema
        self.pinta_logos()
        self._fundo_rel = None
        self.faixa = None
        self.chave_base = None
        self._aquecido_em = 0

    def hk_quadro_matrix(self, s, t, mx):
        """Um quadro da entrada do modo hacker (t = segundos desde o inicio)."""
        s.blit(mx["apaga"], (0, 0))                       # rastro: escurece um pouco o quadro anterior
        cw, ch = mx["cw"], mx["ch"]
        for i, col in enumerate(mx["cols"]):
            y = col[0]
            if y >= 0:
                s.blit(random.choice(mx["verde"]), (i * cw, y - ch))   # o de tras vira verde
                s.blit(random.choice(mx["cabeca"]), (i * cw, y))     # a ponta e quase branca
            col[0] += ch * col[1]
            if col[0] > H + random.randint(0, 200):
                col[0] = -random.randint(0, 8) * ch
        # caixa central com o texto sendo digitado
        pt = t - 0.8
        if pt <= 0:
            return
        caixa = mx["caixa"]
        s.fill((0, 0, 0), caixa)
        pygame.draw.rect(s, (60, 255, 110), caixa, 1)
        pygame.draw.rect(s, (20, 90, 40), caixa.inflate(-6, -6), 1)
        y = caixa.y + 14
        resto = pt * 34                                    # letras por segundo
        for linha, fonte_l, cor in mx["linhas"]:
            n = min(len(linha), int(resto))
            resto -= len(linha) + 6
            if n <= 0:
                break
            img = fonte_l.render(linha[:n], True, cor)
            s.blit(img, (caixa.x + 16, y))
            if n < len(linha) or (linha is mx["linhas"][-1][0] and int(t * 3) % 2 == 0):
                s.fill(cor, (caixa.x + 16 + img.get_width() + 2, y + fonte_l.get_ascent() - 3, 9, 3))
            y += fonte_l.get_linesize() + 4

    def hk_matrix(self, dur=3.4):
        """Entrada do modo hacker: chuva de caracteres verdes e 'ACESSO CONCEDIDO'. Toque ou tecla pula."""
        mono = os.path.join(FONTES, "FreeMonoBold.ttf")
        fm = (lambda tam: pygame.font.Font(mono, tam)) if os.path.exists(mono) else (lambda tam: fonte(tam, True))
        f = fm(14)
        letras = "0123456789ABCDEF$#%&*+=<>/\\{}[]?!:"
        mx = {"cw": 12, "ch": 15,
              "verde": [f.render(c, True, (40, 230, 90)) for c in letras],
              "cabeca": [f.render(c, True, (210, 255, 220)) for c in letras],
              "cols": [[-random.randint(0, 30) * 15, random.choice((1, 1, 2))] for _ in range(W // 12)],
              "caixa": pygame.Rect(W // 2 - 170, H // 2 - 52, 340, 104)}
        apaga = pygame.Surface((W, H))
        apaga.fill((0, 0, 0))
        apaga.set_alpha(60)
        mx["apaga"] = apaga
        ip = self.ip or "192.168.0.2"
        mx["linhas"] = [("> ssh root@%s" % ip, fm(15), (60, 230, 100)),
                        ("> quebrando senha .... ok", fm(15), (60, 230, 100)),
                        ("ACESSO CONCEDIDO", fm(26), (150, 255, 170))]
        relogio = pygame.time.Clock()
        self.sup.fill((0, 0, 0))
        pygame.event.clear()
        self.placa.le()
        HK_PULA[0] += 1                                    # ja desenha em verde: nao precisa converter
        try:
            t0 = time.time()
            while True:
                t = time.time() - t0
                if t >= dur:
                    break
                pulou = any(ev.type in (pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN) for ev in pygame.event.get())
                if pulou or self.placa.le():
                    break
                self.hk_quadro_matrix(self.sup, t, mx)
                pygame.display.flip()
                relogio.tick(20)
        finally:
            HK_PULA[0] -= 1
        pygame.event.clear()

    def titulo_modo(self):
        if self.modo == "sistema":
            return "Sistema"
        if self.modo == "jogos":
            return "Jogos"
        if self.modo == "morse":
            return "Código Morse"
        if self.modo == "futebol":
            return "Futebol"
        if self.modo == "spotify":
            return "Spotify"
        if self.modo == "pc":
            return "Monitor do PC"
        if self.modo == "internet":
            return "Internet"
        if self.modo == "wifi":
            return "Wi-Fi"
        if self.modo == "wifisenha":
            return "Senha do Wi-Fi"
        if self.modo == "cotacao":
            return "Cotação"
        if self.modo in ("noticias", "noticia"):
            return "Notícias"
        if self.modo == "avioes":
            return "Aviões no ar"
        if self.modo == "f1":
            return "Fórmula 1"
        if self.modo == "onibus":
            return "Ônibus na PUC"
        if self.modo == "f1tab":
            return "F1 · Classificação"
        if self.modo == "sobre":
            return "Sobre o LSA"
        if self.modo == "galeria":
            return "Robôs do LSA"
        if self.modo == "roms":
            n = (len(self.lista_roms) + 2) // 3
            return "Game Boy" + (" (%d/%d)" % (self.pagina + 1, n) if n > 1 else "")
        return None

    def monta_tela(self):
        """Parte fixa da tela atual (sem relogio, radar, foco e dados ao vivo); fica em cache."""
        k = (self.modo, self.pagina, self.c2_txt, self.morse_tocando if self.modo == "morse" else 0,
             (self.inicio_pag, saudacao(),
              (self.destaque_atual(), self.tema_destaque(self.destaque_atual())) if self.inicio_pag == 0 else 0)
             if self.modo == "inicio" else 0,
             self.not_assunto if self.modo in ("noticias", "noticia") else 0,
             self.av_vista if self.modo == "avioes" else 0,
             self.f1_tab if self.modo == "f1tab" else 0,
             self.dc_rpc() if self.modo == "discord" else 0,
             (bool(self.sp_estado().get("tocando")), self.sp_vista(), bool(self.sp_letra(self.sp_estado())))
             if self.modo == "spotify" else 0,
             (self.wifi_maiusc, self.wifi_simb, self.wifi_mostra,
              min(WIFI_POR_PAG, max(0, len(self.wifi_redes) - self.pagina * WIFI_POR_PAG)),
              len(self.wifi_redes) > WIFI_POR_PAG) if self.modo in ("wifi", "wifisenha") else 0)
        s = self.telas.get(k)
        if s is not None:
            return s
        s = pygame.Surface((W, H))
        s.blit(self.fundo, (0, 0))
        if self.modo not in TELA_CHEIA and self.modo not in SEM_TOPO:
            self.cabecalho(s, self.titulo_modo())
        if self.modo == "sobre":
            self.desenha_sobre(s)
        elif self.modo == "galeria":
            self.desenha_galeria(s)
        elif self.modo == "roms" and not self.lista_roms:
            self.escreve("Nenhum jogo em " + ROMS, self.f_med, CINZA, (W // 2, 120), "centro", s)
        elif self.modo == "inicio":
            self.desenha_paginas(s)
        elif self.modo == "sistema":
            self.escreve("Cor", self.f_txt, CINZA, (16, 202), sup=s)
        for b in self.botoes():
            self.desenha_botao(s, b)
        self.telas[k] = s
        return s

    def compoe(self, sup):
        """Monta o quadro completo (menos radar) em sup."""
        self._ef = []
        self._compoe(sup)
        if MINIMAL and self.modo == "inicio":
            # tela inicial calma: tira os enfeites; o "ao vivo" vira uma bolinha parada.
            # Ficam so a barra do tempo da musica e os aneis do monitor (sao dados, nao enfeite).
            fica = []
            for ef in self._ef:
                if ef[0] == "ponto":
                    sup.blit(self.circulo_suave(AO_VIVO, 8), (ef[1] - 4, ef[2] - 4))
                elif ef[0] in ("sp_barra",):
                    fica.append(ef)
            self._ef = fica
        if HACKER[0] and sup is self.base:
            hk_filtra(sup)                       # a tela pronta ja fica verde: o quadro so copia
        if sup is self.base:
            self.efeitos, self.efeitos_de = self._ef, (self.modo, self.inicio_pag)

    def _compoe(self, sup):
        if self.modo == "relogio":
            self.desenha_relogio(sup)
        elif self.modo == "aquario":
            self.desenha_aquario(sup, pygame.Rect(0, 0, W, H), True)
        else:
            sup.blit(self.monta_tela(), (0, 0))
        if self.modo == "galeria":
            self.relogio_foto(sup)
        elif self.modo not in TELA_CHEIA and self.modo not in SEM_TOPO:
            self.relogio(sup)
        if self.modo == "inicio" and not self.confirma:
            self.desenha_vivos(sup)
        if self.modo == "sistema":
            self.desenha_info(sup)
        elif self.modo == "morse":
            self.desenha_morse(sup)
        elif self.modo == "futebol":
            self.desenha_futebol(sup)
        elif self.modo == "internet":
            self.desenha_internet(sup)
        elif self.modo == "wifi":
            self.desenha_wifi(sup)
        elif self.modo == "wifisenha":
            self.desenha_wifisenha(sup)
        elif self.modo == "cotacao":
            self.desenha_cotacao(sup)
        elif self.modo == "noticias":
            self.desenha_noticias(sup)
        elif self.modo == "noticia":
            self.desenha_noticia(sup)
        elif self.modo == "avioes":
            self.desenha_avioes(sup)
        elif self.modo == "f1":
            self.desenha_f1(sup)
        elif self.modo == "spotify":
            self.desenha_spotify(sup)
        elif self.modo == "pc":
            self.desenha_pc(sup)
        elif self.modo == "atalhos":
            self.desenha_atalhos(sup)
        elif self.modo == "discord":
            self.desenha_discord(sup)
        elif self.modo == "onibus":
            self.desenha_onibus(sup)
        elif self.modo == "f1tab":
            self.desenha_f1tab(sup)
        elif self.modo == "f1pil":
            self.desenha_f1pil(sup)
        bs = self.botoes()
        if self.confirma:
            self.desenha_confirma(sup)
            bs = self.botoes()
        if self.foco is not None and self.foco < len(bs):
            r = bs[self.foco].ret.inflate(4, 4)
            ret_arredondado(sup, CIANO, r, 13, 2)

    def desenha_confirma(self, sup):
        veu = pygame.Surface((W, H - CORPO_Y))
        veu.fill((0, 0, 0))
        veu.set_alpha(150)
        sup.blit(veu, (0, CORPO_Y))
        caixa = pygame.Rect(70, 92, 340, 162)
        ret_arredondado(sup, (8, 12, 24), caixa.move(0, 4), 14)
        ret_gradiente(sup, caixa, (40, 58, 94), (24, 36, 62), 14)
        ret_arredondado(sup, mistura(BORDA, VERMELHO, 0.4), caixa, 14, 1)
        self.poe_icone(sup, self.confirma[3], caixa.centerx, caixa.y + 30, VERMELHO, 0.75)
        self.escreve(self.confirma[2], self.f_gra, BRANCO, (caixa.centerx, caixa.y + 54), "centro", sup)
        self.escreve("Espere uns segundos antes de tirar da tomada.", self.f_peq, CINZA,
                     (caixa.centerx, caixa.y + 84), "centro", sup)
        for b in self.botoes():
            self.desenha_botao(sup, b)

    def carregando(self, ic, titulo, dica):
        """Tela mostrada enquanto o jogo carrega (fica no framebuffer ate ele abrir)."""
        s = self.sup
        s.blit(self.fundo, (0, 0))
        self.cabecalho(s)
        self.relogio(s)
        cx, cy = W // 2, 136
        cor = VERMELHO if ic in ("desligar", "doom") else (LARANJA if ic in ("c2", "reiniciar") else VERDE)
        pygame.draw.circle(s, mistura(FUNDO, cor, 0.12), (cx, cy), 40)
        pygame.draw.circle(s, mistura(BORDA, cor, 0.5), (cx, cy), 40, 1)
        self.poe_icone(s, ic, cx, cy, cor, 1.3)
        self.escreve(titulo, self.f_gra, BRANCO, (cx, 186), "centro")
        self.escreve(dica, self.f_txt, CINZA, (cx, 222), "centro")
        pygame.display.flip()

    def desenha_relogio(self, s):
        """Relogio de mesa: hora grande, data e clima de Porto Alegre (le o arquivo do lsa-clima)."""
        agora = time.time()
        if getattr(self, "_fundo_rel", None) is None:
            f = pygame.Surface((W, H))
            for y in range(H):
                f.fill(mistura(GRAD_BAIXO, tuple(c * 75 // 100 for c in FUNDO), y / float(H)), (0, y, W, 1))
            self._fundo_rel = f
            self.f_hora = fonte(78, True)
            self.f_temp = fonte(40, True)
        s.blit(self._fundo_rel, (0, 0))
        self.sombra_topo()
        if not MINIMAL:
            self.marca(s, 16, 10, self.f_med, self.sos_rel)
        self.escreve(LOCAL_NOME, self.f_txt, (170, 186, 214), (W - 16, 16), "dir", s)
        # entrada animada: hora vem da esquerda, clima da direita, cartoes sobem um de cada vez
        dt = agora - getattr(self, "_rel_desde", 0)

        def entra(atraso, dur=0.45):
            return suave(max(0.0, min(1.0, (dt - atraso) / dur)))
        e_hora, e_clima = entra(0.0), entra(0.1)
        hx, cx_ = int(-60 * (1 - e_hora)), int(90 * (1 - e_clima))
        # hora e data
        if agora > RELOGIO_OK:
            lt = time.localtime(agora)
            larg = self.escreve(time.strftime("%H:%M", lt), self.f_hora, BRANCO, (14 + hx, 44), sup=s)
            self.escreve(time.strftime(":%S", lt), self.f_gra, ACENTO_SUAVE, (18 + larg + hx, 88), sup=s)
            data = "%s, %d de %s" % (DIAS_LONGOS[lt.tm_wday], lt.tm_mday, MESES_LONGOS[lt.tm_mon - 1])
            self.escreve(data, self.f_med, (190, 204, 228), (18 + hx, 132), sup=s)
        else:
            self.escreve("--:--", self.f_hora, CINZA, (14 + hx, 44), sup=s)
            self.escreve("acertando a hora...", self.f_med, CINZA, (18 + hx, 132), sup=s)
        lx = 16 + int((W - 32) * (1 - entra(0.05, 0.6)) / 2)
        pygame.draw.line(s, (40, 56, 90), (lx, 164), (W - lx, 164))
        c = le_clima()
        if not c or agora - c.get("atualizado", 0) > 6 * 3600:
            self.escreve("Clima indisponível (sem internet?)", self.f_txt, CINZA, (W // 2, 200), "centro", s)
        else:
            txt, ic = clima_txt(c["codigo"], c.get("dia", 1))
            centro = (330 + cx_, 84)
            self.poe_icone(s, ic, centro[0], centro[1], BRANCO, 1.3)
            if e_clima >= 1:            # sol girando / chuva / estrelas em volta do icone grande
                zona = pygame.Rect(268, 30, 124, 110)
                sorte = random.Random(11)
                estrelas = []
                while len(estrelas) < 12:
                    p = (sorte.randint(zona.x + 2, zona.right - 3), sorte.randint(zona.y + 2, zona.bottom - 3))
                    if math.hypot(p[0] - centro[0], p[1] - centro[1]) > 40:
                        estrelas.append(p + (sorte.random() * 6.3, sorte.random() < 0.3))
                gotas = [(sorte.randint(zona.x, zona.right), sorte.uniform(55, 85), sorte.random() * 100)
                         for _ in range(16)]
                self._ef.append(("clima", zona, centro, self.tema_destaque("relogio"), estrelas, gotas,
                                 False, 1.3))
            temp = c["temp"] * entra(0.1, 0.8)            # temperatura "conta" ate o valor
            self.escreve("%d°" % round(temp), self.f_temp, BRANCO, (W - 16 + cx_, 50), "dir", s)
            self.escreve(txt, self.f_txt, (210, 220, 238), (W - 16 + cx_, 100), "dir", s)
            hoje = c["dias"][0] if c.get("dias") else None
            extra = "umidade %d%% · vento %d km/h" % (c.get("umidade", 0), round(c.get("vento", 0)))
            if hoje:
                self.escreve("mín %d° · máx %d°" % (round(hoje["min"]), round(hoje["max"])), self.f_peq,
                             (170, 186, 214), (W - 16 + cx_, 120), "dir", s)
            self.escreve(extra, self.f_peq, (130, 146, 176), (W - 16 + cx_, 136), "dir", s)
            # proximos dias
            for i, d in enumerate(c.get("dias", [])[1:4]):
                x = 16 + i * 156
                r = pygame.Rect(x, 174 + int(110 * (1 - entra(0.25 + i * 0.12, 0.5))), 148, 62)
                ret_arredondado(s, (20, 32, 56), r, 10)
                try:
                    tm = time.strptime(d["data"], "%Y-%m-%d")
                    nome = DIAS[tm.tm_wday] + " " + str(tm.tm_mday)
                except ValueError:
                    nome = d["data"]
                t2, ic2 = clima_txt(d["codigo"])
                self.poe_icone(s, ic2, r.x + 28, r.centery, BRANCO, 0.75)
                self.escreve(nome, self.f_peq_n, BRANCO, (r.x + 56, r.y + 9), sup=s)
                self.escreve("%d° / %d°" % (round(d["min"]), round(d["max"])), self.f_med, (220, 228, 242),
                             (r.x + 56, r.y + 27), sup=s)
        self.escreve("toque para voltar", self.f_peq, (90, 106, 136), (W // 2, H - 22), "centro", s)

    def le_json(self, arq):
        try:
            with open(arq) as f:
                return json.load(f)
        except (IOError, OSError, ValueError):
            return None

    def escudo(self, tid, alt=34):
        k = ("escudo", tid, alt)
        if k not in self.icones:
            img = imagem(os.path.join(ESCUDOS, tid + ".png"), True)
            if img:
                w, h = img.get_size()
                img = pygame.transform.smoothscale(img, (max(1, w * alt // h), alt))
            self.icones[k] = img
        return self.icones[k]

    def desenha_futebol(self, s):
        d = self.le_json(FUTEBOL_ARQ)
        if not d or not d.get("times"):
            self.escreve("Sem dados do futebol ainda (sem internet?)", self.f_txt, CINZA, (W // 2, 140), "centro", s)
            return
        agora = time.time()
        for i, t in enumerate(d["times"][:2]):
            r = pygame.Rect(10 + i * 236, 84, 224, 136)
            cor_time = GREMIO_AZUL if t["id"] == "6273" else INTER_VERMELHO
            ret_gradiente(s, r, (28, 42, 70), (16, 24, 42), 12)
            ret_arredondado(s, mistura((40, 60, 96), cor_time, 0.5), r, 12, 1)
            s.fill(cor_time, (r.x + 12, r.y, r.w - 24, 3))
            esc = self.escudo(t["id"])
            x = r.x + 12
            if esc:
                s.blit(esc, (x, r.y + 9))
                x += esc.get_width() + 8
            self.escreve(t["nome"], self.f_med, BRANCO, (x, r.y + 16), sup=s)
            j = t.get("proximo")
            y = r.y + 50
            if j:
                if j["estado"] == "in":
                    selo, cor_selo = "AO VIVO  %s" % j.get("relogio", ""), VERMELHO
                elif j["estado"] == "post":
                    selo, cor_selo = "ENCERRADO", CINZA
                else:
                    selo, cor_selo = self.dia_jogo(j["inicio"], agora), ACENTO_SUAVE
                sl = self.texto(selo, self.f_peq_n, (255, 255, 255) if j["estado"] == "in" else cor_selo)
                caixa = pygame.Rect(r.x + 12, y, sl.get_width() + 14, 18)
                if j["estado"] == "in":
                    ret_arredondado(s, cor_selo, caixa, 9)
                s.blit(sl, (caixa.x + (7 if j["estado"] == "in" else 0), caixa.y + 2))
                self.escreve(j.get("liga", ""), self.f_peq, CINZA, (r.right - 12, y + 2), "dir", s)
                for k, lado in enumerate(("casa", "fora")):
                    tm = j.get(lado, {})
                    yy = y + 24 + k * 22
                    destaque = tm.get("id") == t["id"]
                    self.escreve(tm.get("nome", "?"), self.f_med if destaque else self.f_txt,
                                 BRANCO if destaque else (200, 210, 228), (r.x + 12, yy), sup=s)
                    if tm.get("gols") is not None and j["estado"] != "pre":
                        self.escreve(str(tm["gols"]), self.f_gra, BRANCO, (r.right - 14, yy - 4), "dir", s)
            u = t.get("ultimo")
            if u and u.get("casa"):
                txt = "último: %s %s x %s %s" % (u["casa"].get("nome", ""), u["casa"].get("gols", ""),
                                                 u["fora"].get("gols", ""), u["fora"].get("nome", ""))
                while self.f_peq.size(txt)[0] > r.w - 20:
                    txt = txt[:-2]
                self.escreve(txt, self.f_peq, (150, 164, 192), (r.x + 12, r.bottom - 20), sup=s)
        linhas = []
        for t in d["times"][:2]:
            for prox in (t.get("seguintes") or [])[:1]:
                adv = prox["fora"] if prox["casa"].get("id") == t["id"] else prox["casa"]
                linhas.append((t, "%s  x %s" % (self.dia_jogo(prox["inicio"], agora), adv.get("nome", "?"))))
        if not linhas:
            self.escreve("gol de um dos dois = festa no buzzer", self.f_peq, (120, 134, 160), (W - 14, 238), "dir", s)
            return
        self.escreve("depois", self.f_peq, (120, 134, 160), (172, 228 + (9 if len(linhas) == 1 else 0)), sup=s)
        for k, (t, txt) in enumerate(linhas):
            y = 228 + k * 19 + (9 if len(linhas) == 1 else 0)
            cor_time = GREMIO_AZUL if t["id"] == "6273" else INTER_VERMELHO
            s.fill(cor_time, (222, y + 3, 4, 12))
            nome = "Grêmio" if t["id"] == "6273" else "Inter" if t["id"] == "1936" else t["nome"]
            self.escreve(nome, self.f_peq_n, BRANCO, (232, y), sup=s)
            txt, f = self.cabe(txt, [self.f_peq], W - 14 - 290)
            self.escreve(txt, f, (200, 210, 228), (290, y), sup=s)

    def dia_jogo(self, inicio, agora):
        """'hoje 21:30', 'amanhã 16:00' ou 'sáb 6/12 16:00'."""
        lt = time.localtime(inicio)
        dia = "hoje" if time.localtime(agora)[:3] == lt[:3] else (
            "amanhã" if time.localtime(agora + 86400)[:3] == lt[:3] else
            "%s %d/%d" % (DIAS[lt.tm_wday], lt.tm_mday, lt.tm_mon))
        return "%s %s" % (dia, time.strftime("%H:%M", lt))

    def assuntos(self):
        """Assuntos do arquivo (relido so quando muda). Aceita o formato antigo, so com 'noticias'."""
        try:
            mt = os.path.getmtime(NOTICIAS_ARQ)
        except OSError:
            return []
        if self.not_cache[0] != mt:
            d = self.le_json(NOTICIAS_ARQ) or {}
            ass = d.get("assuntos") or [{"id": "geral", "nome": "Geral", "fonte": d.get("fonte", "g1"),
                                         "noticias": d.get("noticias", [])}]
            self.not_cache = (mt, ass)
        return self.not_cache[1]

    def assunto_atual(self):
        ass = self.assuntos()
        if not ass:
            return {}
        return ass[min(self.not_assunto, len(ass) - 1)]

    def lista_noticias(self):
        return self.assunto_atual().get("noticias", [])

    def quebra(self, txt, f, larg, max_linhas):
        """Quebra o texto em linhas que cabem em larg; corta com reticencias."""
        linhas, atual = [], ""
        for p in txt.split():
            teste = (atual + " " + p).strip()
            if f.size(teste)[0] <= larg:
                atual = teste
            else:
                if atual:
                    linhas.append(atual)
                atual = p
        if atual:
            linhas.append(atual)
        if len(linhas) > max_linhas:
            linhas = linhas[:max_linhas]
            ult = linhas[-1]
            while f.size(ult + "...")[0] > larg and len(ult) > 1:
                ult = ult[:-1]
            linhas[-1] = ult.rstrip() + "..."
        return linhas

    def hora_noticia(self, q):
        if not q:
            return ""
        lt = time.localtime(q)
        if lt[:3] == time.localtime()[:3]:
            return time.strftime("%H:%M", lt)
        return "%d/%d" % (lt.tm_mday, lt.tm_mon)

    def desenha_noticias(self, s):
        ns = self.lista_noticias()
        if not ns:
            self.escreve("Sem notícias ainda (sem internet?)", self.f_txt, CINZA, (W // 2, 160), "centro", s)
            return
        for b in self.botoes():
            if not b.chave.startswith("not:"):
                continue
            n = ns[int(b.chave[4:])]
            r = b.ret
            for k, linha in enumerate(self.quebra(n["titulo"], self.f_txt, r.w - 70, 2)):
                self.escreve(linha, self.f_txt, BRANCO, (r.x + 10, r.y + 2 + k * 17), sup=s)
            self.escreve(self.hora_noticia(n.get("quando")), self.f_peq, CINZA, (r.right - 10, r.y + 3), "dir", s)
        paginas = (len(ns) + NOT_POR_PAG - 1) // NOT_POR_PAG
        self.escreve("%d/%d · %s" % (self.pagina + 1, paginas, self.assunto_atual().get("fonte", "g1")),
                     self.f_peq, CINZA, (240, 245), "centro", s)

    def desenha_noticia(self, s):
        ns = self.lista_noticias()
        if not ns:
            return
        n = ns[self.not_sel % len(ns)]
        y = 84
        for linha in self.quebra(n["titulo"], self.f_med, 456, 3):
            self.escreve(linha, self.f_med, BRANCO, (12, y), sup=s)
            y += 20
        self.escreve(self.assunto_atual().get("fonte", "g1") + " · " + self.hora_noticia(n.get("quando")), self.f_peq_n, ACENTO_SUAVE, (12, y + 2), sup=s)
        y += 22
        cabe = max(1, (224 - y) // 17)
        for linha in self.quebra(n.get("resumo") or "", self.f_txt, 456, cabe):
            self.escreve(linha, self.f_txt, (200, 210, 228), (12, y), sup=s)
            y += 17

    def avioes_velho(self):
        try:
            mt = os.path.getmtime(AVIOES_ARQ)
        except OSError:
            mt = None
        return mt, self.avioes_cache[0] != mt or self.avioes_cache[1] is None

    def prepara_avioes(self):
        """Mapa com os avioes (~3 s na placa): feito quando a tela esta parada, para abrir na hora."""
        mt, velho = self.avioes_velho()
        if velho:
            base = imagem(MAPA)
            total = 0
            if base is not None:
                base = base.copy()
                d = self.le_json(AVIOES_ARQ) if mt else None
                if d:
                    total = d.get("total", 0)
                    mw, mh = base.get_size()
                    cor = (250, 205, 70)
                    esc_y = mh / (MAPA_LAT_N - MAPA_LAT_S)
                    for lon, lat in d.get("pts", []):
                        x = int((lon / 10.0 + 180) * mw / 360.0)
                        y = int((MAPA_LAT_N - lat / 10.0) * esc_y)
                        if 0 <= x < mw and 0 <= y < mh:
                            base.fill(cor, (x, y, 1, 1))
                    self.avioes_cache = (mt, base, total, d.get("medido") or mt)
                else:
                    self.avioes_cache = (mt, base, 0, 0)
            else:
                self.avioes_cache = (mt, None, 0, 0)

    def desenha_avioes(self, s):
        if self.av_vista == "perto":
            self.desenha_perto(s)
            return
        self.prepara_avioes()
        base, total, medido = self.avioes_cache[1], self.avioes_cache[2], self.avioes_cache[3]
        if base is None:
            self.escreve("Mapa não encontrado", self.f_txt, CINZA, (W // 2, 140), "centro", s)
            return
        s.blit(base, (0, MAPA_Y))
        for b in self.botoes():                  # o mapa cobre a tela toda: botoes por cima
            self.desenha_botao(s, b)
        mw, mh = base.get_size()
        px = int((POA[0] + 180) * mw / 360.0)
        py = MAPA_Y + int((MAPA_LAT_N - POA[1]) * mh / (MAPA_LAT_N - MAPA_LAT_S))
        pygame.draw.circle(s, CIANO, (px, py), 3)
        pygame.draw.circle(s, CIANO, (px, py), 6, 1)
        self.escreve("LSA", self.f_peq_n, CIANO, (px + 9, py - 8), sup=s)
        if total:                 # no Pacifico sul, longe dos continentes
            n = "{:,}".format(total).replace(",", ".")
            self.escreve(n, self.f_gra, BRANCO, (12, 206), sup=s)
            self.escreve("aviões voando", self.f_peq_n, (200, 210, 228), (12, 234), sup=s)
            self.escreve("OpenSky " + time.strftime("%H:%M", time.localtime(medido)), self.f_peq, CINZA,
                         (12, 250), sup=s)
        else:
            self.escreve("Esperando a primeira leitura (até 15 min)...", self.f_txt, CINZA, (12, 236), sup=s)

    def desenha_perto(self, s):
        """Voos num raio de ~460 km de Porto Alegre (adsb.lol), com mapa do RS e lista dos mais perto."""
        try:
            with open(PERTO_ATIVO, "w"):
                pass                                  # pede consulta a cada 15 s enquanto a tela esta aberta
        except (IOError, OSError):
            pass
        if "mapa_rs" not in self.icones:
            self.icones["mapa_rs"] = imagem(MAPA_RS)
        mapa = self.icones["mapa_rs"]
        my = CORPO_Y + 2
        if mapa:
            s.blit(mapa, (0, my))
        mw, mh = (mapa.get_size() if mapa else (250, 190))

        def xy(lon, lat):
            return (int((lon - RS_LON_O) * mw / (RS_LON_L - RS_LON_O)),
                    my + int((RS_LAT_N - lat) * mh / (RS_LAT_N - RS_LAT_S)))
        ocupado = []                              # areas com texto: rotulo de aviao nao encavala

        def rotulo(txt, f, cor, x, y, forcar=False):
            r = pygame.Rect((x, y), f.size(txt)).inflate(4, 0)
            if r.right > mw:                      # nao cabe a direita: poe o texto antes do ponto
                x -= r.w + 10
                r.x -= r.w + 10
            if not forcar and r.collidelist(ocupado) >= 0:
                return False
            ocupado.append(r)
            self.escreve(txt, f, cor, (x, y), sup=s)
            return True
        for nome, lon, lat in CIDADES:
            x, y = xy(lon, lat)
            pygame.draw.circle(s, (120, 134, 160), (x, y), 2)
            rotulo(nome, self.f_peq, (120, 134, 160), x + 5, y - 7, True)
        px, py = xy(*POA)
        pygame.draw.circle(s, CIANO, (px, py), 3)
        pygame.draw.circle(s, CIANO, (px, py), 6, 1)
        rotulo("LSA", self.f_peq_n, CIANO, px - 30, py - 7, True)
        ocupado.append(pygame.Rect(px - 8, py - 8, 16, 16))
        d = self.le_json(AVIOES_PERTO_ARQ) or {}
        voos = d.get("voos", [])
        rotulos = 0
        for v in voos:
            x, y = xy(v["lon"], v["lat"])
            if not (0 <= x < mw and my <= y < my + mh):
                continue
            cor = (130, 140, 160) if v.get("chao") else AMARELO
            a = math.radians(v.get("rumo") or 0)
            ca, sa = math.cos(a), math.sin(a)
            pts = [(x + int(round(dx * ca - dy * sa)), y + int(round(dx * sa + dy * ca)))
                   for dx, dy in ((0, -6), (4, 5), (0, 2), (-4, 5))]
            pygame.draw.polygon(s, cor, pts)
            if not v.get("chao") and rotulos < 4 and v.get("voo"):
                if rotulo(v["voo"], self.f_peq, (230, 210, 140), x + 7, y - 2):
                    rotulos += 1
        # lista dos mais perto
        x0 = 258
        no_ar = [v for v in voos if not v.get("chao")]
        self.escreve("%d voos perto" % len(no_ar), self.f_med, BRANCO, (x0, 82), sup=s)
        idade = time.time() - d.get("atualizado", 0)
        if d and idade < 60:
            pygame.draw.circle(s, VERDE, (W - 16, 92), 4)
            self.escreve("ao vivo", self.f_peq, VERDE, (W - 24, 85), "dir", s)
        elif d:
            self.escreve(time.strftime("%H:%M", time.localtime(d["atualizado"])), self.f_peq, CINZA,
                         (W - 10, 85), "dir", s)
        if not voos:
            self.escreve("sem dados ainda" if not d else "nenhum voo agora", self.f_txt, CINZA, (x0, 120), sup=s)
        for i, v in enumerate(no_ar[:4]):
            y = 108 + i * 31
            self.escreve(v.get("voo") or "?", self.f_peq_n, BRANCO, (x0, y), sup=s)
            if v.get("tipo"):
                self.escreve(v["tipo"], self.f_peq, CINZA, (x0 + 70, y), sup=s)
            alt = v.get("alt_m")
            if alt is not None:
                txt = ("%.1f km" % (alt / 1000.0)).replace(".", ",") if alt >= 1000 else "%d m" % alt
                self.escreve(txt, self.f_peq_n, AMARELO, (W - 10, y), "dir", s)
            info = []
            if v.get("kmh"):
                info.append("%d km/h" % v["kmh"])
            if v.get("dist_km") is not None:
                info.append("a %d km" % v["dist_km"])
            self.escreve(" · ".join(info), self.f_peq, (150, 164, 192), (x0, y + 14), sup=s)

    # ---- Spotify (tocando no PC)
    def sp_estado(self):
        """Estado do Spotify gravado pelo lsa-spotify (relido so quando o arquivo muda)."""
        c = getattr(self, "_sp", (None, {}))
        agora = time.time()
        if agora - getattr(self, "_sp_visto", 0) < 0.3:     # confere o arquivo no maximo 3x/s
            return c[1]
        self._sp_visto = agora
        try:
            st = os.stat(SPOTIFY_ARQ)
            mt = (st.st_mtime, st.st_ino)
        except OSError:
            mt = None
        if c[0] != mt:
            c = self._sp = (mt, self.le_json(SPOTIFY_ARQ) or {})
        return c[1]

    def sp_pos(self, e, agora):
        pos = e.get("pos") or 0
        if e.get("tocando"):
            pos += max(0, agora - e.get("lido_em", agora))
        dur = e.get("dur") or 0
        return min(pos, dur) if dur else pos

    def sp_chave(self, agora):
        e = self.sp_estado()
        letra = self.sp_letra(e)
        # o tempo da musica corre sozinho (efeito sp_barra): so remonta tudo a cada segundo no modo
        # hacker, ou enquanto segura a musica anterior esperando capa/letra da nova
        segura = self.modo == "spotify" and self.sp_mostrar() is not e
        return (getattr(self, "_sp", (None,))[0],
                int(agora * 2) if e.get("tocando") and (HACKER[0] or segura) else 0,
                self.sp_vista(), getattr(self, "_sp_ltr", (None,))[0],
                self.sp_linha(e, letra, agora) if letra else None)

    # ---- letra (LRCLIB, via ponte do PC)
    def sp_letra(self, e):
        """Linhas [[seg, texto], ...] da musica e (None se nao tem ou ainda nao chegou)."""
        c = getattr(self, "_sp_ltr", (False, {}))
        agora = time.time()
        if agora - getattr(self, "_ltr_visto", 0) >= 0.3:  # confere o arquivo no maximo 3x/s
            self._ltr_visto = agora
            try:
                st = os.stat(SPOTIFY_LETRA)
                mt = (st.st_mtime, st.st_ino)
            except OSError:
                mt = None
            if c[0] != mt:
                c = self._sp_ltr = (mt, self.le_json(SPOTIFY_LETRA) or {})
        d = c[1]
        if not e.get("ok") or not e.get("id") or d.get("id") != e.get("id"):
            return None
        return d.get("linhas") or None

    def sp_linha(self, e, letra, agora):
        """Indice da linha que esta tocando (-1 antes da primeira)."""
        pos = self.sp_pos(e, agora)
        if letra[0][0] is None:                 # letra sem tempo: anda proporcional a musica
            dur = e.get("dur") or 0
            return min(len(letra) - 1, int(pos / dur * len(letra))) if dur else 0
        pos += 0.25                             # a tela leva um tempinho: adianta um pouco
        lo, hi = 0, len(letra)
        while lo < hi:
            m = (lo + hi) // 2
            if letra[m][0] <= pos:
                lo = m + 1
            else:
                hi = m
        return lo - 1

    def sp_vista(self):
        """'letra' (padrao, quando a musica tem letra) ou 'capa'."""
        v = getattr(self, "_sp_vista", "letra")
        if v == "letra" and not self.sp_letra(self.sp_estado()):
            return "capa"
        return v

    def sp_troca_vista(self):
        self._sp_vista = "capa" if self.sp_vista() == "letra" else "letra"
        if not self.sp_letra(self.sp_estado()):
            self._sp_vista = "capa"
            return
        # passagem suave (a parte de cima se dissolve na nova)
        antigo = self.sup.copy()
        self.compoe(self.base)
        self.chave_base = None
        if HACKER[0]:
            return
        area = pygame.Rect(0, 0, W, 222)
        relogio = pygame.time.Clock()
        for i in range(1, 6):
            self.sup.blit(antigo, (0, 0))
            self.base.set_alpha(int(255 * suave(i / 5.0)))
            self.sup.blit(self.base, area.topleft, area)
            self.base.set_alpha(None)
            pygame.display.update(area)
            relogio.tick(40)

    def sp_capa(self, e):
        """Capa do album (RGB cru gravado pelo lsa-spotify), em cache por musica."""
        cid = e.get("capa") if e.get("capa_ok") else None
        c = getattr(self, "_sp_capa", (None, None))
        if cid is None and e.get("capa") and e.get("ok"):
            return c[1]                    # capa da musica nova ainda chegando: fica a anterior
        if c[0] != cid:
            img = None
            if cid:
                lado = e.get("lado", 136)
                try:
                    with open(SPOTIFY_CAPA, "rb") as f:
                        dados = f.read()
                    if len(dados) == lado * lado * 3:
                        img = pygame.image.fromstring(dados, (lado, lado), "RGB").convert()
                except (IOError, OSError, ValueError, pygame.error):
                    img = None
            c = self._sp_capa = (cid, img)
        return c[1]

    def sp_comando(self, acao):
        """Manda o comando para o PC sem travar a tela; atualiza o botao na hora."""
        e = self.sp_estado()
        if acao == "tocar" and e.get("ok"):
            e["tocando"] = not e.get("tocando")
            e["pos"], e["lido_em"] = self.sp_pos(e, time.time()), time.time()
            self.chave_base = None
            self.telas.clear()
        elif acao in ("anterior", "proximo") and e.get("ok") and e.get("titulo"):
            self._sp_dir = -1 if acao == "anterior" else 1      # lado da animacao da troca
            e["pos"], e["lido_em"] = 0, time.time()
            self.chave_base = None
        elif acao in ("vol_mais", "vol_menos") and e.get("ok") and e.get("vol") is not None:
            e["vol"] = max(0, min(100, int(round(e["vol"] / 5.0)) * 5 + (5 if acao == "vol_mais" else -5)))
            e["mudo"] = False if e["vol"] else e.get("mudo")
            self.chave_base = None

        def manda():
            try:
                urllib2.urlopen(urllib2.Request(SPOTIFY_PC + "/comando/" + acao, data=b""), timeout=4).read()
            except Exception as ex:
                print("spotify: comando %s falhou: %s" % (acao, ex), file=sys.stderr)
            try:
                open(SPOTIFY_ACORDA, "w").close()
            except (IOError, OSError):
                pass
        import threading
        import urllib2
        t = threading.Thread(target=manda)
        t.daemon = True
        t.start()

    def sp_tempo(self, seg):
        seg = int(seg or 0)
        return "%d:%02d" % (seg // 60, seg % 60)

    def sp_capa_ou_vazio(self, s, e, x, y, lado):
        img = self.sp_capa(e)
        if img is not None:
            if img.get_width() != lado:
                k = (id(img), lado)
                red = getattr(self, "_sp_red", (None, None))
                if red[0] != k:
                    # smoothscale do pygame 1.9.1 so aceita 24/32 bits (a tela e 16)
                    tmp = pygame.Surface(img.get_size(), 0, 24)
                    tmp.blit(img, (0, 0))
                    red = self._sp_red = (k, pygame.transform.smoothscale(tmp, (lado, lado)).convert())
                img = red[1]
            s.blit(img, (x, y))
        else:
            ret_arredondado(s, (31, 39, 49), (x, y, lado, lado), 8)
            self.poe_icone(s, "spotify", x + lado // 2, y + lado // 2, (60, 72, 86), 1.3)

    def sp_barra(self, s, e, agora, x, y, larg, efeito=True):
        """Barra de progresso com os tempos. Tocando: vira efeito que se redesenha sozinho a cada
        segundo (so esse pedaco), sem remontar a tela inteira."""
        if efeito:
            r = pygame.Rect(x, y, larg, 24).clip(s.get_rect())
            if not hasattr(self, "_barra_fundo"):
                self._barra_fundo = {}
            self._barra_fundo[tuple(r)] = s.subsurface(r).copy()
            if e.get("tocando") and not HACKER[0]:
                self._ef.append(("sp_barra", x, y, larg))
                self._barra_seg = None
        dur = e.get("dur") or 0
        pos = self.sp_pos(e, agora)
        ret_arredondado(s, (52, 64, 78), (x, y, larg, 4), 2)
        if dur:
            ret_arredondado(s, SPOTIFY_VERDE if e.get("tocando") else CINZA,
                            (x, y, max(4, int(larg * pos / dur)), 4), 2)
            self.escreve(self.sp_tempo(pos), self.f_peq, CINZA, (x, y + 8), sup=s)
            self.escreve(self.sp_tempo(dur), self.f_peq, CINZA, (x + larg, y + 8), "dir", s)

    def sp_sem_musica(self, e):
        if not e.get("ok"):
            return "PC fora do ar", "Ligue o PC e abra a ponte do Spotify"
        if not e.get("aberto"):
            return "Spotify fechado", "Abra o Spotify no PC"
        if not e.get("titulo"):
            return "Nada tocando", "Escolha uma música no Spotify"
        return None

    def desenha_sp_bloco(self, s, r, agora):
        """Bloco do Spotify na tela inicial: capa, musica, artista e progresso (cabe em r.h)."""
        e = self.sp_estado()
        lado = r.h - 36
        x0, y0 = r.x + 12, r.y + 28
        self.sp_capa_ou_vazio(s, e, x0, y0, lado)
        x = x0 + lado + 14
        larg = r.right - 14 - x
        vazio = self.sp_sem_musica(e)
        if vazio:
            yv = y0 + max(12, lado // 2 - 26)          # bloco alto: texto no meio da altura da capa
            self.escreve(vazio[0], self.f_gra, BRANCO, (x, yv), sup=s)
            self.escreve(vazio[1], self.f_peq, CINZA, (x, yv + 32), sup=s)
            return
        lw = self.escreve("TOCANDO NO PC" if e.get("tocando") else "PAUSADO", self.f_peq_n,
                          SPOTIFY_VERDE if e.get("tocando") else CINZA, (r.right - 12, r.y + 9), "dir", s)
        if e.get("tocando"):
            self._ef.append(("eq", r.right - 12 - lw - 28, r.y + 22))
        if lado >= 120:
            y = y0 + 4
            for l in self.quebra(e.get("titulo", ""), self.f_gra, larg, 2):
                self.escreve(l, self.f_gra, BRANCO, (x, y), sup=s)
                y += 27
            self.escreve(self.cabe(e.get("artista", ""), (self.f_med,), larg)[0], self.f_med, (200, 210, 222),
                         (x, y + 3), sup=s)
            letra = self.sp_letra(e)
            idx = self.sp_linha(e, letra, agora) if letra else -1
            if letra and 0 <= idx < len(letra) and letra[idx][1]:
                # linha da letra que esta tocando, no lugar do album
                self.escreve(self.cabe(letra[idx][1], (self.f_txt,), larg)[0], self.f_txt, SPOTIFY_VERDE,
                             (x, y + 24), sup=s)
            elif e.get("album"):
                self.escreve(self.cabe(e["album"], (self.f_peq,), larg)[0], self.f_peq, CINZA,
                             (x, y + 24), sup=s)
        else:
            t, f = self.cabe(e.get("titulo", ""), (self.f_gra, self.f_med), larg)
            self.escreve(t, f, BRANCO, (x, y0), sup=s)
            self.escreve(self.cabe(e.get("artista", ""), (self.f_med,), larg)[0], self.f_med, (200, 210, 222),
                         (x, y0 + 28), sup=s)
        self.sp_barra(s, e, agora, x, y0 + lado - 22, larg)

    def sp_volume(self, s, e, xd, y):
        """'<alto-falante> 65%' alinhado a direita em xd, com barrinha."""
        if e.get("vol") is None:
            return
        txt = "mudo" if e.get("mudo") else "%d%%" % e["vol"]
        xt = xd - self.escreve(txt, self.f_peq_n, BRANCO, (xd, y), "dir", s)
        barra = pygame.Rect(xt - 52, y + 6, 44, 3)
        ret_arredondado(s, (52, 64, 78), barra, 1)
        if e["vol"] and not e.get("mudo"):
            ret_arredondado(s, CINZA, (barra.x, barra.y, max(2, barra.w * e["vol"] // 100), 3), 1)
        self.poe_icone(s, "sp_vol", barra.x - 10, y + 7, CINZA, 0.42)

    def sp_cor(self, e):
        """Cor de fundo tirada da capa (media, clareada se for muito escura)."""
        img = self.sp_capa(e)
        k = id(img) if img is not None else None
        c = getattr(self, "_sp_cor", (False, None))
        if c[0] != k:
            cor = (40, 52, 64)
            if img is not None:
                try:
                    m = pygame.transform.average_color(img)[:3]
                    luz = max(m) or 1
                    cor = tuple(min(255, int(v * max(1.0, 150.0 / luz))) for v in m)
                except (pygame.error, ValueError):
                    pass
            c = self._sp_cor = (k, cor)
        return c[1]

    def sp_mostrar(self):
        """Estado para desenhar. Musica nova cuja capa ainda nao chegou: segura a anterior (ate 2,5 s),
        para a troca animada mostrar capa e nome novos juntos."""
        e = self.sp_estado()
        agora = time.time()
        m = getattr(self, "_sp_most", None)
        self.sp_letra(e)                        # atualiza o cache do arquivo da letra
        letra_falta = getattr(self, "_sp_vista", "letra") == "letra" and e.get("id") \
            and self._sp_ltr[1].get("id") != e.get("id")
        if m is not None and m is not e and m.get("titulo") and e.get("ok") and e.get("titulo") \
                and e.get("titulo") != m.get("titulo") and ((e.get("capa") and not e.get("capa_ok")) or letra_falta):
            esp = getattr(self, "_sp_esp", None)
            if not esp or esp[0] != e.get("titulo"):
                esp = self._sp_esp = (e.get("titulo"), agora)
            if agora - esp[1] < 2.5:
                return m
        self._sp_most = e
        return e

    def sp_fundo(self, s, e):
        ret_gradiente(s, (0, 0, W, 222), mistura(FUNDO, self.sp_cor(e), 0.5), FUNDO, 0)

    def sp_desenha_letra(self, s, e, letra, idx, desl=0):
        """Linhas da letra: a anterior apagada, a atual grande e branca, as proximas em cinza."""
        area = pygame.Rect(SP_LETRA_AREA)
        k = (id(letra), idx)
        c = getattr(self, "_ltr_lay", (None, None))
        if c[0] != k:
            # diagramacao (cortes e quebras de linha) so muda quando a linha muda: fica pronta
            larg = area.w
            cor_ant, cor_prox = (128, 138, 150), (178, 188, 200)
            lay = []
            for i in (idx - 2, idx - 1):           # a de idx-2 so aparece durante a rolagem
                if 0 <= i < len(letra):
                    t = self.cabe(letra[i][1] or u"♪", (self.f_med,), larg)[0]
                    lay.append((self.f_med.render(t, True, cor_ant), -22 if i == idx - 2 else 0))
            y = 24
            atual = (letra[idx][1] if 0 <= idx < len(letra) else "") or u"♪"
            for l in self.quebra(atual, self.f_gra, larg, 2):
                lay.append((self.f_gra.render(l, True, BRANCO), y))
                y += 27
            y += 4
            i = idx + 1
            while y < area.h and i < len(letra):
                t = self.cabe(letra[i][1] or u"♪", (self.f_med,), larg)[0]
                lay.append((self.f_med.render(t, True, cor_prox), y))
                y += 22
                i += 1
            c = self._ltr_lay = (k, lay)
        clip = s.get_clip()
        s.set_clip(area)
        for img, y in c[1]:
            s.blit(img, (area.x, area.y + y + desl))
        s.set_clip(clip)

    def sp_rola_letra(self, e, letra, idx):
        """A letra sobe suave ate a linha nova (so a area da letra e redesenhada)."""
        area = pygame.Rect(SP_LETRA_AREA)
        relogio = pygame.time.Clock()
        for i in range(1, 6):
            self.sup.set_clip(area)
            self.sp_fundo(self.sup, e)
            self.sup.set_clip(None)
            self.sp_desenha_letra(self.sup, e, letra, idx, int(24 * (1 - suave(i / 5.0))))
            pygame.display.update(area)
            relogio.tick(40)

    def sp_troca_musica(self, direcao):
        """Musica nova: a parte de cima (capa, nome e cor do fundo) desliza para o lado."""
        antigo = self.sup.copy()
        self.compoe(self.base)
        corpo = pygame.Rect(0, 0, W, 222)
        relogio = pygame.time.Clock()
        passos = 7
        for i in range(1, passos + 1):
            dx = int(W * suave(i / float(passos)))
            self.sup.set_clip(corpo)
            if direcao > 0:
                self.sup.blit(antigo, (-dx, 0), corpo)
                self.sup.blit(self.base, (W - dx, 0), corpo)
            else:
                self.sup.blit(antigo, (dx, 0), corpo)
                self.sup.blit(self.base, (dx - W, 0), corpo)
            self.sup.set_clip(None)
            pygame.display.update(corpo)
            relogio.tick(40)
        self.sup.blit(self.base, (0, 0))
        pygame.display.flip()

    def sp_anima(self, forcar):
        """Ve se a musica ou a linha da letra mudou desde o ultimo quadro e anima a troca.
        Devolve True se ja deixou a tela pronta (troca de musica)."""
        if self.modo != "spotify" or self.confirma or self.aviso:
            self._sp_vis = None
            return False
        e = self.sp_mostrar()
        sid = (e.get("titulo"), e.get("artista")) if e.get("ok") and e.get("titulo") else None
        letra = self.sp_letra(e) if sid and self.sp_vista() == "letra" else None
        idx = self.sp_linha(e, letra, time.time()) if letra else None
        ant, self._sp_vis = getattr(self, "_sp_vis", None), (sid, idx)
        if forcar or ant is None or HACKER[0]:
            return False
        if sid and ant[0] and sid != ant[0]:
            self.sp_troca_musica(getattr(self, "_sp_dir", 1))
            self._sp_dir = 1
            return True
        if letra and sid == ant[0] and ant[1] is not None and idx == ant[1] + 1:
            self.sp_rola_letra(e, letra, idx)
        return False

    def desenha_spotify(self, s):
        """Aba Spotify em tela cheia: fundo na cor da capa, capa grande, musica e progresso.
        Os botoes (y >= 228) ficam no fundo normal; o degrade termina nele, sem emenda."""
        e = self.sp_mostrar()
        agora = time.time()
        self.sp_fundo(s, e)
        # barra fina do topo: logo, volume e hora
        self.poe_icone(s, "spotify", 19, 14, SPOTIFY_VERDE, 0.34)
        self.escreve("Spotify", self.f_peq_n, BRANCO, (33, 6), sup=s)
        xd = W - 12
        if agora > RELOGIO_OK:
            xd -= 16 + self.escreve(time.strftime("%H:%M", time.localtime(agora)), self.f_med, BRANCO,
                                    (W - 12, 4), "dir", s)
        # meio da pilula do volume (entre os botoes - e +): porcentagem
        meio = pygame.Rect(SP_VOL_MENOS[0] + SP_VOL_MENOS[2], SP_VOL_MENOS[1],
                           SP_VOL_MAIS[0] - SP_VOL_MENOS[0] - SP_VOL_MENOS[2], SP_VOL_MENOS[3])
        s.fill(SP_PILULA, meio)
        s.fill(BORDA, (meio.x, meio.y, meio.w, 1))
        s.fill(BORDA, (meio.x, meio.bottom - 1, meio.w, 1))
        vol = e.get("vol") if e.get("ok") else None
        txt = "–" if vol is None else ("mudo" if e.get("mudo") else "%d%%" % vol)
        self.escreve(txt, self.f_peq_n, BRANCO if vol is not None else CINZA,
                     (meio.centerx, meio.centery - 8), "centro", s)
        letra = self.sp_letra(e) if self.sp_vista() == "letra" and not self.sp_sem_musica(e) else None
        if letra:
            # vista "letra": capa pequena com nome e artista em cima, letra rolando no meio
            lado, x0, y0 = 60, 14, 30
            self.sp_capa_ou_vazio(s, e, x0, y0, lado)
            x = x0 + lado + 12
            larg = W - 14 - x - 34
            t, f = self.cabe(e.get("titulo", ""), (self.f_gra, self.f_med), larg)
            self.escreve(t, f, BRANCO, (x, y0 + (2 if f is self.f_gra else 6)), sup=s)
            self.escreve(self.cabe(e.get("artista", ""), (self.f_txt,), larg)[0], self.f_txt, (200, 210, 222),
                         (x, y0 + 34), sup=s)
            if e.get("tocando"):
                self._ef.append(("eq", W - 14 - 19, y0 + 24))
            else:
                self.poe_icone(s, "sp_pausa", W - 24, y0 + 17, CINZA, 0.5)
            self.sp_desenha_letra(s, e, letra, self.sp_linha(e, letra, agora))
            self.sp_barra(s, e, agora, 14, 200, W - 28)
            return
        lado = 168
        x0, y0 = 14, 34
        self.sp_capa_ou_vazio(s, e, x0, y0, lado)
        x = x0 + lado + 18
        larg = W - 14 - x
        vazio = self.sp_sem_musica(e)
        if vazio:
            self.escreve(vazio[0], self.f_gra, BRANCO, (x, y0 + 50), sup=s)
            for i, l in enumerate(self.quebra(vazio[1], self.f_txt, larg, 2)):
                self.escreve(l, self.f_txt, CINZA, (x, y0 + 84 + i * 19), sup=s)
            return
        lw = self.escreve("TOCANDO NO PC" if e.get("tocando") else "PAUSADO", self.f_peq_n,
                          SPOTIFY_VERDE if e.get("tocando") else CINZA, (x, y0 + 4), sup=s)
        if e.get("tocando"):
            self._ef.append(("eq", x + lw + 10, y0 + 17))
        y = y0 + 22
        for l in self.quebra(e.get("titulo", ""), self.f_gra, larg, 3):
            self.escreve(l, self.f_gra, BRANCO, (x, y), sup=s)
            y += 27
        self.escreve(self.cabe(e.get("artista", ""), (self.f_med,), larg)[0], self.f_med, (215, 222, 230),
                     (x, y + 3), sup=s)
        if e.get("album"):
            self.escreve(self.cabe(e["album"], (self.f_peq,), larg)[0], self.f_peq, (170, 180, 192),
                         (x, y + 24), sup=s)
        self.sp_barra(s, e, agora, x, y0 + lado - 18, larg)

    # ---- Monitor do PC (ponte do PC, /pc)
    def pc_dados(self):
        """Ultimo retrato do PC. Uma thread busca: 1x/s na tela do monitor, a cada 3 s na
        pagina 2 da tela inicial, e nada no resto (nao gasta a placa nem a rede)."""
        if not getattr(self, "_pc_thr", None):
            import threading
            self._pc, self._pc_ver = {}, 0
            self._pc_thr = threading.Thread(target=self._pc_laco)
            self._pc_thr.daemon = True
            self._pc_thr.start()
        return self._pc

    def _pc_laco(self):
        import urllib2
        ultimo = 0
        while True:
            try:
                if self.modo == "pc" or (self.modo == "inicio" and self.inicio_pag == 2):
                    intervalo = 1.0
                elif self.modo == "inicio" and self.inicio_pag == 3:
                    intervalo = 2.0
                else:
                    intervalo = 10.0
                if time.time() - ultimo >= intervalo:
                    ultimo = time.time()
                    try:
                        d = json.loads(urllib2.urlopen(SPOTIFY_PC + "/pc", timeout=3).read())
                    except Exception:
                        d = {"ok": False}
                    if d.get("ok"):
                        self._pc_em = time.time()
                    self._pc = d
                    self._pc_ver += 1
                time.sleep(0.1)
            except Exception:              # so acontece com o python fechando (modulos ja zerados)
                return

    def pc_comando(self, acao):
        def manda():
            try:
                urllib2.urlopen(urllib2.Request(SPOTIFY_PC + "/comando/" + acao, data=b""), timeout=4).read()
            except Exception as ex:
                print("pc: comando %s falhou: %s" % (acao, ex), file=sys.stderr)
        import threading
        import urllib2
        t = threading.Thread(target=manda)
        t.daemon = True
        t.start()

    def pc_cor_uso(self, pct, cor):
        return VERMELHO if pct >= 90 else (LARANJA if pct >= 75 else cor)

    def pc_barra(self, s, x, y, w, h, frac, cor):
        ret_arredondado(s, (44, 54, 66), (x, y, w, h), h // 2)
        if frac > 0:
            ret_arredondado(s, cor, (x, y, max(h, int(w * min(1.0, frac))), h), h // 2)

    def fundo_cartao(self, s, r, raio):
        """Fundo de cartao: liso no estilo minimal; degrade com borda no classico."""
        if MINIMAL:
            ret_arredondado(s, CARTAO, r, raio)
        else:
            ret_gradiente(s, r, PC_CARTAO[0], PC_CARTAO[1], raio)
            ret_arredondado(s, (44, 54, 66), r, raio, 1)

    def pc_cartao(self, s, r, rotulo, cor, sub="", pct=None):
        self.fundo_cartao(s, r, 10)
        x = r.x + 10 + self.escreve(rotulo, self.f_peq_n, cor, (r.x + 10, r.y + 7), sup=s)
        if sub:
            self.escreve(self.cabe(sub, (self.f_peq,), r.right - 70 - x)[0], self.f_peq, CINZA, (x + 6, r.y + 7), sup=s)
        if pct is not None:
            self.escreve("%d%%" % pct, self.f_gra, BRANCO, (r.right - 10, r.y + 2), "dir", s)

    def num(self, v, casas=1):
        return ("%%.%df" % casas % v).replace(".", ",") if v is not None else "–"

    def desenha_pc_bloco(self, s, r):
        """Faixa da tela inicial: FPS do jogo (se tiver) e CPU / GPU / RAM."""
        d = self.pc_dados()
        y = r.y + 27
        if not d:
            self.escreve("conectando ao PC...", self.f_txt, CINZA, (r.x + 12, y), sup=s)
            return
        if not d.get("ok"):
            self.escreve("PC fora do ar", self.f_med, CINZA, (r.x + 12, y), sup=s)
            return
        x = r.x + 12
        fps = d.get("fps") or {}
        if fps.get("jogo"):
            x += self.escreve("%d" % fps.get("fps", 0), self.f_med, PC_COR["fps"], (x, y), sup=s) + 4
            x += self.escreve("fps", self.f_peq, CINZA, (x, y + 3), sup=s) + 14
        itens = [("CPU", (d.get("cpu") or {}).get("uso"), PC_COR["cpu"]),
                 ("GPU", (d.get("gpu") or {}).get("uso"), PC_COR["gpu"]),
                 ("RAM", (d.get("ram") or {}).get("uso"), PC_COR["ram"])]
        for rot, v, cor in itens:
            if v is None:
                continue
            x += self.escreve(rot, self.f_peq_n, cor, (x, y + 3), sup=s) + 5
            x += self.escreve("%d%%" % v, self.f_med, BRANCO, (x, y), sup=s) + 16
        g = d.get("gpu") or {}
        if g.get("temp") is not None:
            self.escreve("GPU %d°C" % g["temp"], self.f_peq, CINZA, (r.right - 12, y + 3), "dir", s)

    def desenha_pc(self, s):
        """Monitor do PC em tela cheia: FPS a esquerda; CPU, GPU e RAM a direita."""
        d = self.pc_dados()
        agora = time.time()
        self.poe_icone(s, "monitor", 19, 14, ACENTO_SUAVE, 0.36)
        self.escreve("Monitor do PC", self.f_peq_n, BRANCO, (34, 6), sup=s)
        if agora > RELOGIO_OK:
            self.escreve(time.strftime("%H:%M", time.localtime(agora)), self.f_med, BRANCO, (W - 12, 4), "dir", s)
        if not d.get("ok"):
            msg = "Conectando ao PC..." if not d else "PC fora do ar"
            self.escreve(msg, self.f_gra, BRANCO, (W // 2, 96), "centro", s)
            self.escreve("Ligue o PC (a ponte abre junto com o Windows)", self.f_txt, CINZA, (W // 2, 132), "centro", s)
            return
        self.pc_painel(s, d, 30, 192)

    def desenha_pc_pagina(self, s, r):
        """Pagina 3 da tela inicial: o mesmo painel da tela cheia, abaixo do topo."""
        d = self.pc_dados()
        if not d.get("ok"):
            self.fundo_cartao(s, r, 10)
            self.poe_icone(s, "monitor", r.centerx, r.y + 52, ACENTO_SUAVE, 0.9)
            msg = "Conectando ao PC..." if not d else "PC fora do ar"
            self.escreve(msg, self.f_gra, BRANCO, (r.centerx, r.y + 88), "centro", s)
            self.escreve("Ligue o PC (a ponte abre junto com o Windows)", self.f_txt, CINZA,
                         (r.centerx, r.y + 122), "centro", s)
            return
        self.pc_painel(s, d, r.y, r.h)

    def pc_painel(self, s, d, y0, alt):
        """Tres cartoes (CPU, GPU, RAM) com anel de uso e temperatura; faixa do FPS embaixo."""
        fh = 62 if alt >= 190 else 58
        h1 = alt - fh - 6
        self._pc_animando = False
        c, g, m = dict(d.get("cpu") or {}), dict(d.get("gpu") or {}), dict(d.get("ram") or {})
        for dic, nome in ((c, "cpu"), (g, "gpu")):
            for k in ("uso", "temp"):
                if dic.get(k) is not None:
                    dic[k] = int(round(self.pc_anim(nome + k, dic[k])))
        if m.get("uso") is not None:
            m["uso"] = int(round(self.pc_anim("ramuso", m["uso"])))
        if m.get("usada") is not None:
            m["usada"] = self.pc_anim("ramusada", m["usada"])
        rs, x = [], 8
        for w in (150, 150, 152):
            rs.append(pygame.Rect(x, y0, w, h1))
            x += w + 6
        # processador
        ghz = "%s GHz" % self.num(c["mhz"] / 1000.0) if c.get("mhz") else ""
        sub = c.get("nome") or ghz or ("%d threads" % len(c["nucleos"]) if c.get("nucleos") else "")
        self.pc_card(s, rs[0], "CPU", PC_COR["cpu"], sub)
        if c.get("temp") is not None:
            linhas = [("%d°" % c["temp"], self.f_gra, self.pc_cor_temp(c["temp"])),
                      ("núcleo %d°" % c["temp_max"] if c.get("temp_max") is not None else "", self.f_peq, CINZA),
                      ("%d W" % c["watts"] if c.get("watts") is not None else "", self.f_peq, CINZA),
                      (ghz if c.get("nome") else "", self.f_peq, CINZA)]
        else:
            linhas = [("–°", self.f_gra, (90, 100, 112)), ("abra o MSI", self.f_peq, CINZA),
                      ("Afterburner", self.f_peq, CINZA)]
        self.pc_medidor(s, rs[0], c.get("uso"), PC_COR["cpu"], linhas)
        # placa de video
        self.pc_card(s, rs[1], "GPU", PC_COR["gpu"], g.get("nome", ""))
        if g:
            vram = ""
            if g.get("vram_total") and g.get("vram") is not None:
                vram = "VRAM %d%%" % round(100.0 * g["vram"] / g["vram_total"])
            linhas = [("%d°" % g["temp"] if g.get("temp") is not None else "–°", self.f_gra,
                       self.pc_cor_temp(g.get("temp"))),
                      ("%d W" % g["watts"] if g.get("watts") is not None else "", self.f_peq, CINZA),
                      (vram, self.f_peq, CINZA),
                      ("%s GHz" % self.num(g["mhz"] / 1000.0) if g.get("mhz") else "", self.f_peq, CINZA)]
        else:
            linhas = [("–", self.f_gra, (90, 100, 112)), ("sem leitura", self.f_peq, CINZA), ("", self.f_peq, CINZA)]
        self.pc_medidor(s, rs[1], g.get("uso"), PC_COR["gpu"], linhas)
        # memoria
        self.pc_card(s, rs[2], "RAM", PC_COR["ram"], "%s GB" % self.num(m["total"], 0) if m.get("total") else "")
        self.pc_medidor(s, rs[2], m.get("uso"), PC_COR["ram"],
                        [(self.num(m.get("usada")), self.f_gra, BRANCO), ("GB em uso", self.f_peq, CINZA),
                         ("", self.f_peq, CINZA)])
        self.pc_fps_faixa(s, pygame.Rect(8, y0 + h1 + 6, 464, fh), d.get("fps") or {})

    def pc_anim(self, k, alvo, dur=0.6):
        """Valor exibido indo suave ate o alvo (comeca do zero ao abrir a tela: os aneis enchem)."""
        if alvo is None:
            return None
        agora = time.time()
        if not hasattr(self, "_anim"):
            self._anim = {}
        a = self._anim.get(k)
        if a is None:
            a = self._anim[k] = [0.0, float(alvo), agora]
        elif a[1] != alvo:
            a[0], a[1], a[2] = a[0] + (a[1] - a[0]) * suave((agora - a[2]) / dur), float(alvo), agora
        if agora - a[2] < dur:
            self._pc_animando = True
        return a[0] + (a[1] - a[0]) * suave((agora - a[2]) / dur)

    def pc_cor_temp(self, t):
        """Verde ate 60°, amarelo ate 75°, laranja ate 85°, depois vermelho."""
        if t is None:
            return (90, 100, 112)
        if t < 60:
            return (110, 225, 160)
        if t < 75:
            return (250, 205, 70)
        if t < 85:
            return (255, 145, 60)
        return VERMELHO

    def pc_card(self, s, r, rotulo, cor, sub=""):
        self.fundo_cartao(s, r, 12)
        s.blit(self.circulo_suave(cor, 8), (r.x + 10, r.y + 11))
        x = r.x + 24 + self.escreve(rotulo, self.f_peq_n, (225, 230, 238), (r.x + 24, r.y + 8), sup=s)
        if sub:
            self.escreve(self.cabe(sub, (self.f_peq,), r.right - 10 - x - 8)[0], self.f_peq, CINZA,
                         (r.right - 10, r.y + 8), "dir", s)

    def pc_anel(self, pct, cor, diam, esp):
        """Anel de uso (0-100%) com borda suave: desenhado em 2x e reduzido; fica em cache."""
        pct = max(0, min(100, int(round(pct or 0))))
        k = ("anel", pct, tuple(cor), diam, esp)
        a = self.icones.get(k)
        if a is not None:
            return a
        aneis = [kk for kk in self.icones if isinstance(kk, tuple) and kk and kk[0] == "anel"]
        if len(aneis) > 400:
            for kk in aneis:
                del self.icones[kk]
        D, E = diam * 2, esp * 2
        g = pygame.Surface((D, D), pygame.SRCALPHA, 32)
        g.fill((0, 0, 0, 0))
        c = D / 2.0
        ro, ri = c - 1, c - 1 - E
        centro = (int(c), int(c))
        pygame.draw.circle(g, (46, 56, 70, 255), centro, int(ro))
        if pct >= 100:
            pygame.draw.circle(g, tuple(cor) + (255,), centro, int(ro))
        elif pct:
            fim = pct / 100.0 * 2 * math.pi
            n = max(3, pct)
            ext, inn = [], []
            for i in range(n + 1):
                ang = -math.pi / 2 + fim * i / n
                ext.append((c + ro * math.cos(ang), c + ro * math.sin(ang)))
                inn.append((c + ri * math.cos(ang), c + ri * math.sin(ang)))
            pygame.draw.polygon(g, tuple(cor) + (255,), ext + inn[::-1])
            rm = (ro + ri) / 2.0
            for ang in (-math.pi / 2, -math.pi / 2 + fim):        # pontas arredondadas
                pygame.draw.circle(g, tuple(cor) + (255,),
                                   (int(round(c + rm * math.cos(ang))), int(round(c + rm * math.sin(ang)))), E // 2)
        pygame.draw.circle(g, (0, 0, 0, 0), centro, int(ri))
        a = self.icones[k] = pygame.transform.smoothscale(g, (diam, diam))
        return a

    def pc_medidor(self, s, r, pct, cor, linhas):
        """Anel com a % no meio (esquerda) e 3 linhas de texto (direita) dentro do cartao r."""
        diam = min(62, r.h - 36)
        ax = r.x + 10
        ay = r.y + 28 + (r.h - 28 - diam) // 2 - 3
        cor_anel = VERMELHO if (pct or 0) >= 90 else cor
        s.blit(self.pc_anel(pct, cor_anel, diam, 6), (ax, ay))
        self.escreve("%d%%" % pct if pct is not None else "–", self.f_med, BRANCO,
                     (ax + diam // 2, ay + diam // 2 - 10), "centro", s)
        x = ax + diam + 8
        larg = r.right - 4 - x
        cy = ay + diam // 2
        ys = (cy - 31, cy + 1, cy + 16) if len(linhas) < 4 or not linhas[3][0] else (cy - 36, cy - 5, cy + 9, cy + 23)
        for (txt, f, c), y in zip(linhas, ys):
            if txt:
                self.escreve(self.cabe(txt, (f,), larg)[0], f, c, (x, y), sup=s)

    def pc_fps_faixa(self, s, r, f):
        """Faixa do FPS: numero grande, jogo, minimo / media / maximo e o grafico do ultimo minuto."""
        cor = PC_COR["fps"]
        self.fundo_cartao(s, r, 12)
        cy = r.centery
        if not f.get("rtss") or not f.get("jogo"):
            s.blit(self.circulo_suave(cor, 8), (r.x + 10, cy - 4))
            self.escreve("FPS", self.f_peq_n, cor, (r.x + 24, cy - 8), sup=s)
            x = r.x + 66
            if not f.get("rtss"):
                t1, t2 = "RivaTuner fechado", "abra o RTSS no PC para medir o FPS dos jogos"
            else:
                t1, t2 = "Nenhum jogo aberto", "o FPS aparece aqui quando um jogo estiver rodando"
            self.escreve(t1, self.f_med, BRANCO, (x, cy - 19), sup=s)
            self.escreve(self.cabe(t2, (self.f_peq,), r.right - 12 - x)[0], self.f_peq, CINZA, (x, cy + 2), sup=s)
            return
        x = r.x + 12
        fps = self.pc_anim("fps", f.get("fps", 0), 0.4)
        xf = x + self.escreve("%d" % round(fps), self.f_lsa, BRANCO, (x, cy - 25), sup=s)
        self.escreve("FPS", self.f_peq_n, cor, (xf + 5, cy - 15), sup=s)
        if f.get("frametime"):
            self.escreve("%s ms" % self.num(f["frametime"]), self.f_peq, CINZA, (xf + 5, cy + 1), sup=s)
        x = max(xf + 60, r.x + 140)
        g = pygame.Rect(r.right - 128, r.y + 10, 116, r.h - 20)
        self.escreve(self.cabe(f["jogo"], (self.f_peq_n,), g.x - 14 - x)[0], self.f_peq_n, (225, 230, 238),
                     (x, cy - 19), sup=s)
        for rot, k in (("mín", "min"), ("méd", "media"), ("máx", "max")):
            x += self.escreve(rot, self.f_peq, CINZA, (x, cy + 2), sup=s) + 3
            x += self.escreve("%d" % f[k] if f.get(k) is not None else "–", self.f_peq_n, BRANCO,
                              (x, cy + 2), sup=s) + 10
        hist = f.get("hist") or []
        if len(hist) >= 2:
            topo = max(max(hist), 1) * 1.1
            passo = g.w / 59.0
            x0 = g.right - passo * (len(hist) - 1)
            pts = [(int(x0 + i * passo), int(g.bottom - g.h * v / topo)) for i, v in enumerate(hist)]
            escuro = mistura(PC_CARTAO[1], cor, 0.25)
            pygame.draw.polygon(s, escuro, pts + [(pts[-1][0], g.bottom), (pts[0][0], g.bottom)])
            pygame.draw.lines(s, cor, False, pts, 2)

    def f1_dados(self):
        """Dados da F1 (relidos so quando o arquivo muda)."""
        try:
            mt = os.path.getmtime(F1_ARQ)
        except OSError:
            return {}
        if self.f1_cache[0] != mt:
            self.f1_cache = (mt, self.le_json(F1_ARQ) or {})
        return self.f1_cache[1]

    def f1_contagem_segundos(self):
        """Ultima hora antes da largada: a contagem mostra segundos (redesenha todo segundo)."""
        p = self.f1_dados().get("proxima") or {}
        return 0 < (p.get("inicio") or 0) - time.time() < 3600

    def quando_txt(self, t):
        if not t:
            return "—"
        lt = time.localtime(t)
        return "%s %d/%d · %s" % (DIAS[lt.tm_wday], lt.tm_mday, lt.tm_mon, time.strftime("%H:%M", lt))

    def cartao(self, s, r, cor):
        ret_gradiente(s, r, (34, 42, 53), (22, 28, 36), 12)
        ret_arredondado(s, mistura((52, 64, 78), cor, 0.5), r, 12, 1)
        s.fill(cor, (r.x + 12, r.y, r.w - 24, 3))

    def cabe(self, txt, fontes, larg):
        """Primeira fonte em que o texto cabe; se nenhuma, corta com reticencias na ultima."""
        for f in fontes:
            if f.size(txt)[0] <= larg:
                return txt, f
        f = fontes[-1]
        while f.size(txt + "...")[0] > larg and len(txt) > 1:
            txt = txt[:-1]
        return txt.rstrip() + "...", f

    def desenho_pista(self, pista, w, h, cor):
        """Tracado da pista (lista de pontos ja projetados) numa Surface w x h; fica em cache."""
        k = ("pista", pista.get("nome"), w, h, cor)
        if k in self.icones:
            return self.icones[k]
        pts = pista.get("pts") or []
        sup = pygame.Surface((w, h))
        sup.set_colorkey((0, 0, 0))
        if len(pts) > 2:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            x0, y0 = min(xs), min(ys)
            larg, alt = max(1e-9, max(xs) - x0), max(1e-9, max(ys) - y0)
            esc = min((w - 10) / larg, (h - 10) / alt)
            dx, dy = (w - larg * esc) / 2, (h - alt * esc) / 2
            tela = [(int(dx + (x - x0) * esc), int(dy + (y - y0) * esc)) for x, y in pts]
            fechada = abs(tela[0][0] - tela[-1][0]) + abs(tela[0][1] - tela[-1][1]) < 12
            pygame.draw.lines(sup, mistura((16, 24, 42), cor, 0.45), fechada, tela, 6)     # brilho
            for p in tela:
                pygame.draw.circle(sup, mistura((16, 24, 42), cor, 0.45), p, 3)
            pygame.draw.lines(sup, (235, 240, 248), fechada, tela, 2)
            lx, ly = tela[0]                                                         # largada
            for i in range(2):
                for j in range(2):
                    sup.fill((255, 255, 255) if (i + j) % 2 == 0 else (30, 30, 30), (lx - 3 + i * 3, ly - 3 + j * 3, 3, 3))
        self.icones[k] = sup
        return sup

    def f_italico(self, tam):
        """Fonte em negrito italico (estilo das transmissoes de F1)."""
        k = "_fi%d" % tam
        if not hasattr(self, k):
            arq = os.path.join(FONTES, "FreeSansBoldOblique.ttf")
            setattr(self, k, pygame.font.Font(arq, tam) if os.path.exists(arq) else fonte(tam, True))
        return getattr(self, k)

    def pista_f1(self, pista, w, h):
        """Tracado em estilo F1: asfalto com sombra, 3 setores coloridos, largada quadriculada e
        seta do sentido. Desenhado em 2x e reduzido (bordas suaves); fica em cache."""
        k = ("pista_f1", pista.get("nome"), w, h)
        if k in self.icones:
            return self.icones[k]
        pts = pista.get("pts") or []
        e = 2
        W2, H2 = w * e, h * e
        sup = pygame.Surface((W2, H2), pygame.SRCALPHA, 32)
        sup.fill((0, 0, 0, 0))
        if len(pts) > 2:
            m = 14 * e
            # gira a pista para o angulo em que ela fica maior no espaco disponivel
            melhor = None
            for graus in range(0, 180, 10):
                ang = math.radians(graus)
                c, sn = math.cos(ang), math.sin(ang)
                rot = [(x * c - y * sn, x * sn + y * c) for x, y in pts]
                xs, ys = [q[0] for q in rot], [q[1] for q in rot]
                larg, alt = max(1e-9, max(xs) - min(xs)), max(1e-9, max(ys) - min(ys))
                esc = min((W2 - 2 * m) / larg, (H2 - 2 * m) / alt)
                if melhor is None or esc > melhor[0] * 1.03:      # so gira se ganhar mais de 3%
                    melhor = (esc, rot)
            pts = melhor[1]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            x0, y0 = min(xs), min(ys)
            larg, alt = max(1e-9, max(xs) - x0), max(1e-9, max(ys) - y0)
            esc = min((W2 - 2 * m) / larg, (H2 - 2 * m) / alt)
            dx, dy = (W2 - larg * esc) / 2, (H2 - alt * esc) / 2
            tela = [(int(dx + (x - x0) * esc), int(dy + (y - y0) * esc)) for x, y in pts]
            if abs(tela[0][0] - tela[-1][0]) + abs(tela[0][1] - tela[-1][1]) < 30:
                tela = tela + [tela[0]]

            def traco(lista, cor, larg_):
                if len(lista) > 1:
                    pygame.draw.lines(sup, cor, False, lista, larg_)
                for q in lista:
                    pygame.draw.circle(sup, cor, q, larg_ // 2)
            traco([(x + 3 * e, y + 4 * e) for x, y in tela], (0, 0, 0, 120), 16 * e // 2 * 2)   # sombra
            traco(tela, (70, 78, 90, 255), 13 * e // 2 * 2)                                    # asfalto
            traco(tela, (22, 26, 32, 255), 9 * e // 2 * 2)
            # setores (mesmo comprimento cada): vermelho, azul, amarelo
            dist = [0.0]
            for a, b in zip(tela, tela[1:]):
                dist.append(dist[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
            total = dist[-1] or 1.0
            cores = [(232, 20, 30, 255), (30, 150, 255, 255), (255, 205, 0, 255)]
            for sct in range(3):
                parte = [q for q, dd in zip(tela, dist) if sct * total / 3 - 1 <= dd <= (sct + 1) * total / 3 + 1]
                traco(parte, cores[sct], 5 * e // 2 * 2)
            # largada: faixa quadriculada atravessando a pista
            (ax, ay), (bx, by) = tela[0], tela[min(2, len(tela) - 1)]
            vx, vy = bx - ax, by - ay
            n = math.hypot(vx, vy) or 1.0
            vx, vy = vx / n, vy / n                  # sentido da pista
            px_, py_ = -vy, vx                       # perpendicular
            q = 3 * e
            for i_ in range(-2, 2):
                for j_ in range(2):
                    cx = ax + px_ * q * i_ + vx * q * (j_ - 1)
                    cy = ay + py_ * q * i_ + vy * q * (j_ - 1)
                    cant = [(cx, cy), (cx + px_ * q, cy + py_ * q), (cx + px_ * q + vx * q, cy + py_ * q + vy * q),
                            (cx + vx * q, cy + vy * q)]
                    pygame.draw.polygon(sup, (255, 255, 255, 255) if (i_ + j_) % 2 == 0 else (10, 10, 10, 255), cant)
            # seta do sentido, um pouco depois da largada
            alvo = total * 0.08
            idx = next((ii for ii, dd in enumerate(dist) if dd >= alvo), 1)
            (sx, sy), (tx, ty) = tela[max(0, idx - 1)], tela[idx]
            ux, uy = tx - sx, ty - sy
            n = math.hypot(ux, uy) or 1.0
            ux, uy = ux / n, uy / n
            ox, oy = -uy * 14 * e, ux * 14 * e       # seta ao lado da pista
            cx, cy = tx + ox, ty + oy
            ponta = 7 * e
            pygame.draw.polygon(sup, (242, 245, 247, 255), [(cx + ux * ponta, cy + uy * ponta),
                                                           (cx - ux * ponta * 0.6 - uy * ponta * 0.7, cy - uy * ponta * 0.6 + ux * ponta * 0.7),
                                                           (cx - ux * ponta * 0.6 + uy * ponta * 0.7, cy - uy * ponta * 0.6 - ux * ponta * 0.7)])
        out = pygame.transform.smoothscale(sup, (w, h))
        self.icones[k] = out
        return out

    def faixa_f1(self, s, sub):
        """Faixa do topo das telas da F1: FORMULA 1 em italico, subtitulo, bandeira
        quadriculada inclinada e a hora numa placa inclinada com filete vermelho."""
        fundo = (8, 11, 15)
        s.fill(fundo, (0, 0, W, 26))
        x = 10 + self.escreve("FÓRMULA 1", self.f_italico(17), BRANCO, (10, 3), sup=s)
        x += 6 + self.escreve(sub, self.f_peq, CINZA, (x + 6, 8), sup=s)
        agora = time.time()
        hora = time.strftime("%H:%M", time.localtime(agora)) if agora > RELOGIO_OK else ""
        inc = 9                                   # inclinacao (px) em 26 px de altura
        placa = W - self.f_med.size(hora)[0] - 22 if hora else W + inc
        self.bandeira_f1(s, x + 12, placa, inc, fundo)
        if hora:
            pygame.draw.polygon(s, F1_VERMELHO, [(placa - 5, 26), (placa - 5 + inc, 0),
                                                 (placa + inc, 0), (placa, 26)])
            pygame.draw.polygon(s, fundo, [(placa, 26), (placa + inc, 0), (W, 0), (W, 26)])
            self.escreve(hora, self.f_med, BRANCO, (W - 8, 4), "dir", s)
        s.fill(F1_VERMELHO, (0, 26, W, 2))

    def bandeira_f1(self, s, x0, x1, inc, fundo):
        """Quadriculado de chegada entre x0 e x1 (montado 1x e guardado no cache)."""
        larg = min(170, x1 - 5 - x0)
        if larg < 36:
            return
        xa = x1 - 5 - larg
        k = ("bandeira_f1", larg, inc, tuple(fundo))
        b = self.icones.get(k)
        if b is None:
            b = pygame.Surface((larg + inc + 1, 26), 0, s)
            b.fill(fundo)
            self._bandeira_f1(b, 0, larg + 5, inc, fundo)
            self.icones[k] = b
        s.blit(b, (xa, 0))

    def _bandeira_f1(self, s, x0, x1, inc, fundo):
        """Quadriculado de chegada entre x0 e x1, inclinado como o italico do logo
        e surgindo aos poucos da esquerda para a direita."""
        q, linhas, topo = 6, 4, 2
        larg = min(170, x1 - 5 - x0)
        if larg < 36:
            return
        xa = x1 - 5 - larg
        funde = larg * 0.6
        clip = s.get_clip()
        for j in range(linhas):
            y = topo + j * q
            meio = y + q / 2
            desl = int(inc * (26 - meio) / 26)            # cisalha cada linha (italico)
            borda = x1 - 5 + desl                          # encosta no filete vermelho
            s.set_clip(pygame.Rect(xa + desl, y, borda - xa - desl, q))
            i = 0
            cx = borda - q
            while cx + q > xa + desl:
                if (i + j) % 2 == 0:
                    t = min(1.0, max(0.0, (cx - xa - desl) / funde))
                    s.fill(mistura(fundo, BRANCO, t * t), (cx, y, q, q))
                cx -= q
                i += 1
        s.set_clip(clip)

    def desenha_f1(self, s):
        """F1 em tela cheia: proxima corrida com a pista em destaque, campeonato e ultimo podio."""
        d = self.f1_dados()
        agora = time.time()
        p = d.get("proxima") or {}
        sub = "· %s" % d.get("temporada", "")
        if p.get("rodada"):
            sub += "  ·  rodada %d de %d" % (p["rodada"], d.get("total", 0))
        self.faixa_f1(s, sub)
        if not d:
            self.escreve("Sem dados da F1 ainda (sem internet?)", self.f_txt, CINZA, (W // 2, 120), "centro", s)
            return
        # --- proxima corrida, com a pista em destaque
        r = pygame.Rect(8, 34, 300, 198)
        self.cartao(s, r, F1_VERMELHO)
        if not p:
            self.escreve("Temporada %s encerrada" % d.get("temporada", ""), self.f_italico(20), BRANCO, (r.x + 12, r.y + 14), sup=s)
            self.escreve("até a próxima!", self.f_txt, CINZA, (r.x + 12, r.y + 44), sup=s)
        else:
            self.escreve("PRÓXIMA CORRIDA", self.f_peq_n, (255, 110, 100), (r.x + 12, r.y + 8), sup=s)
            nome, f = self.cabe(p["nome"].upper(), (self.f_italico(22), self.f_italico(18), self.f_italico(15)), r.w - 24)
            self.escreve(nome, f, BRANCO, (r.x + 12, r.y + 21), sup=s)
            local = p.get("cidade", "")
            if p.get("pais") and p["pais"] != local and p["pais"] not in p["nome"]:
                local += ", " + p["pais"]
            if p.get("circuito"):
                local += "  ·  " + p["circuito"]
            self.escreve(self.cabe(local, (self.f_peq,), r.w - 24)[0], self.f_peq, CINZA, (r.x + 12, r.y + 47), sup=s)
            pista = p.get("pista")
            if pista:
                s.blit(self.pista_f1(pista, 178, 118), (r.right - 184, r.y + 60))
            # contagem (coluna da esquerda)
            falta = (p.get("inicio") or 0) - agora
            self.escreve("LARGADA EM", self.f_peq_n, CINZA, (r.x + 12, r.y + 66), sup=s)
            if falta <= 0:
                sl = self.texto("AO VIVO", self.f_italico(18), (255, 255, 255))
                caixa = pygame.Rect(r.x + 12, r.y + 84, sl.get_width() + 18, 28)
                ret_arredondado(s, F1_VERMELHO, caixa, 14)
                s.blit(sl, (caixa.x + 9, caixa.y + 4))
            else:
                dd, resto = divmod(int(falta), 86400)
                hh, resto = divmod(resto, 3600)
                mm, ss = divmod(resto, 60)
                if dd:
                    grande, uni, resto_txt = str(dd), "dia" if dd == 1 else "dias", "%02dh %02dmin" % (hh, mm)
                elif hh:
                    grande, uni, resto_txt = str(hh), "h", "%02dmin %02ds" % (mm, ss)
                else:
                    grande, uni, resto_txt = "%02d:%02d" % (mm, ss), "", "min  s"
                lg = self.escreve(grande, self.f_italico(40), BRANCO, (r.x + 10, r.y + 76), sup=s)
                self.escreve(uni, self.f_med, (255, 110, 100), (r.x + 14 + lg, r.y + 98), sup=s)
                self.escreve(resto_txt, self.f_med, (220, 228, 238), (r.x + 12, r.y + 122), sup=s)
            if pista and pista.get("metros"):
                km = pista["metros"] / 1000.0
                self.escreve(("%.3f km" % km).replace(".", ","), self.f_peq_n, BRANCO, (r.x + 12, r.y + 146), sup=s)
                voltas = 78 if "Monaco" in (pista.get("nome") or "") else int(math.ceil(305.0 / km))
                self.escreve("%d voltas" % voltas, self.f_peq, CINZA, (r.x + 12, r.y + 160), sup=s)
            # horarios (rodape do cartao)
            partes = []
            if p.get("sprint"):
                partes.append("Sprint " + self.quando_txt(p["sprint"]).split(" · ")[0])
            partes.append("Classif. " + self.quando_txt(p.get("quali")))
            partes.append("Corrida " + self.quando_txt(p.get("inicio")))
            s.fill((52, 64, 78), (r.x + 10, r.bottom - 22, r.w - 20, 1))
            txt = self.cabe("   ".join(partes), (self.f_peq,), r.w - 24)[0]
            self.escreve(txt, self.f_peq, (200, 210, 222), (r.x + 12, r.bottom - 18), sup=s)
        # --- campeonato
        r2 = pygame.Rect(316, 34, 156, 112)
        self.cartao(s, r2, CIANO)
        self.escreve("CAMPEONATO", self.f_peq_n, CIANO, (r2.x + 10, r2.y + 8), sup=s)
        self.escreve("pts", self.f_peq, CINZA, (r2.right - 10, r2.y + 8), "dir", s)
        for i, pl in enumerate((d.get("pilotos") or [])[:5]):
            y = r2.y + 26 + i * 17
            cor = F1_CORES.get(pl.get("equipe"), CINZA)
            self.escreve(str(pl.get("pos", i + 1)), self.f_peq_n, CINZA, (r2.x + 18, y), "dir", s)
            s.fill(cor, (r2.x + 24, y + 2, 3, 12))
            nome = self.cabe(pl.get("sobrenome") or pl.get("code", ""), (self.f_peq_n,), 82)[0]
            self.escreve(nome, self.f_peq_n, BRANCO, (r2.x + 32, y), sup=s)
            self.escreve(str(pl.get("pontos", "")), self.f_peq_n, BRANCO, (r2.right - 10, y), "dir", s)
        # --- ultimo podio
        r3 = pygame.Rect(316, 152, 156, 80)
        self.cartao(s, r3, (138, 148, 160))
        u = d.get("ultima")
        if not u:
            return
        self.escreve(self.cabe("ÚLTIMA · " + u["nome"], (self.f_peq_n,), r3.w - 20)[0], self.f_peq_n,
                     (200, 210, 222), (r3.x + 10, r3.y + 8), sup=s)
        for i, xr in enumerate((u.get("resultado") or [])[:3]):
            y = r3.y + 26 + i * 17
            cor = F1_CORES.get(xr.get("equipe"), CINZA)
            medalha = [(230, 190, 60), (190, 196, 206), (200, 130, 70)][i]
            pygame.draw.circle(s, medalha, (r3.x + 16, y + 8), 7)
            self.escreve(str(xr.get("pos", i + 1)), self.f_peq_n, (11, 15, 20), (r3.x + 16, y + 1), "centro", s)
            s.fill(cor, (r3.x + 27, y + 2, 3, 12))
            nome = self.cabe(xr.get("sobrenome") or xr.get("code", ""), (self.f_peq_n,), 62)[0]
            self.escreve(nome, self.f_peq_n, BRANCO, (r3.x + 34, y), sup=s)
            tempo = xr.get("tempo", "") or ""
            if i == 0 and len(tempo) > 9:
                tempo = tempo[:-4]
            self.escreve(tempo, self.f_peq, CINZA, (r3.right - 8, y), "dir", s)

    def desenha_f1tab(self, s):
        """Classificacao em tela cheia: pilotos (22, em 2 colunas) ou equipes (com os pilotos de cada uma)."""
        d = self.f1_dados()
        pilotos = d.get("pilotos") or []
        self.faixa_f1(s, "· classificação %s  ·  %s" % (d.get("temporada", ""),
                                                        "pilotos" if self.f1_tab == "pilotos" else "equipes"))
        lista = pilotos if self.f1_tab == "pilotos" else (d.get("equipes") or [])
        if not lista:
            self.escreve("Sem classificação ainda", self.f_txt, CINZA, (W // 2, 120), "centro", s)
            return

        def num(v):
            try:
                return float(v)
            except (TypeError, ValueError):
                return 0.0
        lider = num(lista[0].get("pontos"))
        if self.f1_tab == "pilotos":
            for i, x in enumerate(lista[:22]):
                col, lin = i // 11, i % 11
                x0, y = 8 + col * 236, 33 + lin * 18
                if lin % 2 == 0:
                    s.fill((22, 28, 36), (x0, y, 228, 18))
                cor = F1_CORES.get(x.get("equipe"), CINZA)
                self.escreve(str(x.get("pos", i + 1)), self.f_peq_n, CINZA, (x0 + 18, y + 2), "dir", s)
                s.fill(cor, (x0 + 22, y + 3, 3, 12))
                nome = self.cabe(x.get("sobrenome") or x.get("code", ""), (self.f_peq_n,), 96)[0]
                self.escreve(nome, self.f_peq_n, BRANCO, (x0 + 30, y + 2), sup=s)
                v = int(num(x.get("vitorias")))
                if v:
                    self.escreve("%dV" % v, self.f_peq, (230, 190, 60), (x0 + 150, y + 2), "dir", s)
                self.escreve("%g" % num(x.get("pontos")), self.f_peq_n,
                             (255, 205, 120) if i == 0 else BRANCO, (x0 + 188, y + 2), "dir", s)
                dif = num(x.get("pontos")) - lider
                self.escreve("—" if i == 0 else "%g" % dif, self.f_peq, CINZA, (x0 + 226, y + 2), "dir", s)
        else:
            for i, x in enumerate(lista[:11]):
                y = 33 + i * 18
                if i % 2 == 0:
                    s.fill((22, 28, 36), (8, y, 464, 18))
                cor = F1_CORES.get(x.get("id"), CINZA)
                self.escreve(str(x.get("pos", i + 1)), self.f_peq_n, CINZA, (26, y + 2), "dir", s)
                s.fill(cor, (30, y + 3, 3, 12))
                self.escreve(self.cabe(x.get("nome", ""), (self.f_peq_n,), 120)[0], self.f_peq_n, BRANCO, (38, y + 2), sup=s)
                dupla = [p.get("sobrenome", "") for p in pilotos if p.get("equipe") == x.get("id")][:3]
                self.escreve(self.cabe(" · ".join(dupla), (self.f_peq,), 170)[0], self.f_peq, CINZA, (164, y + 2), sup=s)
                v = sum(int(num(p.get("vitorias"))) for p in pilotos if p.get("equipe") == x.get("id"))
                if v:
                    self.escreve("%dV" % v, self.f_peq, (230, 190, 60), (370, y + 2), "dir", s)
                self.escreve("%g" % num(x.get("pontos")), self.f_peq_n,
                             (255, 205, 120) if i == 0 else BRANCO, (420, y + 2), "dir", s)
                dif = num(x.get("pontos")) - lider
                self.escreve("—" if i == 0 else "%g" % dif, self.f_peq, CINZA, (466, y + 2), "dir", s)

    def f1_pilotos(self):
        try:
            mt = os.path.getmtime(F1_PILOTOS_ARQ)
        except OSError:
            return []
        if self.f1_pil_cache[0] != mt:
            self.f1_pil_cache = (mt, (self.le_json(F1_PILOTOS_ARQ) or {}).get("pilotos") or [])
        return self.f1_pil_cache[1]

    def foto_piloto(self, arq, tam):
        """Foto do piloto em tam x tam; fotos que nao sao quadradas (Wikipedia) sao recortadas do topo."""
        k = ("foto", arq, tam)
        if k not in self.icones:
            img = imagem(arq, True) if arq else None
            if img:
                w, h = img.get_size()
                lado = min(w, h)
                if w != h:
                    quad = pygame.Surface((lado, lado), 0, img)
                    quad.blit(img, (0, 0), pygame.Rect((w - lado) // 2, 0, lado, lado))
                    img = quad
                img = pygame.transform.smoothscale(img, (tam, tam))
            self.icones[k] = img
        return self.icones[k]

    def desenha_f1pil(self, s):
        """Ficha de um piloto: foto sobre a cor da equipe, numero, temporada e carreira."""
        lista = self.f1_pilotos()
        if not lista:
            self.faixa_f1(s, "· pilotos")
            self.escreve("Fichas dos pilotos ainda não baixadas", self.f_txt, CINZA, (W // 2, 110), "centro", s)
            self.escreve("(o serviço busca uma vez por dia; precisa de internet)", self.f_peq, CINZA, (W // 2, 132), "centro", s)
            return
        self.f1_pil %= len(lista)
        p = lista[self.f1_pil]
        self.faixa_f1(s, "· pilotos  ·  %d de %d" % (self.f1_pil + 1, len(lista)))
        try:
            cor = tuple(int((p.get("cor") or "888888")[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            cor = CINZA
        # painel da foto na cor da equipe
        r = pygame.Rect(8, 34, 176, 198)
        ret_gradiente(s, r, mistura(cor, (0, 0, 0), 0.25), mistura(cor, (0, 0, 0), 0.7), 12)
        num_txt = str(p.get("numero") or "")
        if num_txt:
            self.escreve(num_txt, self.f_italico(64), mistura(cor, (255, 255, 255), 0.35), (r.x + 10, r.y + 2), sup=s)
        if p.get("foto_oficial", True):
            foto = self.foto_piloto(p.get("foto"), 168)
            if foto:
                s.blit(foto, (r.x + 4, r.bottom - 168 - 22))
        else:                                          # foto comum (Wikipedia): quadro com moldura
            foto = self.foto_piloto(p.get("foto"), 132)
            if foto:
                fx, fy = r.x + (r.w - 132) // 2, r.bottom - 22 - 132 - 14
                s.fill((242, 245, 247), (fx - 3, fy - 3, 138, 138))
                s.blit(foto, (fx, fy))
        s.fill((11, 15, 20), (r.x, r.bottom - 22, r.w, 22))
        self.escreve(self.cabe(p.get("equipe", ""), (self.f_peq_n,), r.w - 16)[0], self.f_peq_n, BRANCO,
                     (r.centerx, r.bottom - 18), "centro", s)
        s.fill(cor, (r.x, r.bottom - 23, r.w, 2))
        # nome e dados pessoais
        x0, larg = 196, W - 196 - 8
        self.escreve(p.get("nome", ""), self.f_txt, (200, 210, 222), (x0, 34), sup=s)
        sob, f = self.cabe((p.get("sobrenome") or "").upper(), (self.f_italico(28), self.f_italico(22), self.f_italico(17)), larg)
        self.escreve(sob, f, BRANCO, (x0, 50), sup=s)
        s.fill(cor, (x0, 84, 46, 3))
        info = []
        if p.get("nacionalidade"):
            info.append(p["nacionalidade"].capitalize())
        try:
            a, m, dia = [int(v) for v in (p.get("nascimento") or "").split("-")]
            lt = time.localtime()
            idade = lt.tm_year - a - ((lt.tm_mon, lt.tm_mday) < (m, dia))
            info.append("%d anos" % idade)
        except ValueError:
            pass
        if p.get("altura"):
            info.append(("%.2f m" % (p["altura"] / 100.0)).replace(".", ","))
        self.escreve("  ·  ".join(info), self.f_peq, (200, 210, 222), (x0, 92), sup=s)

        def caixas(y, titulo, itens):
            self.escreve(titulo, self.f_peq_n, CINZA, (x0, y), sup=s)
            n = len(itens)
            w = (larg - 4 * (n - 1)) // n
            for i, (val, rot, destaque) in enumerate(itens):
                cx = pygame.Rect(x0 + i * (w + 4), y + 15, w, 42)
                ret_arredondado(s, (24, 30, 39), cx, 8)
                self.escreve(val, self.f_italico(20) if destaque else self.f_med,
                             (255, 205, 120) if destaque else BRANCO, (cx.centerx, cx.y + 3), "centro", s)
                self.escreve(rot, self.f_peq, CINZA, (cx.centerx, cx.y + 26), "centro", s)

        def n(v):
            try:
                return "%g" % float(v)
            except (TypeError, ValueError):
                return "—"
        caixas(112, "TEMPORADA %s" % (self.f1_dados().get("temporada") or ""),
               [(("%sº" % p["pos"]) if p.get("pos") else "—", "posição", p.get("pos") == 1),
                (n(p.get("pontos")), "pontos", False), (n(p.get("vitorias")), "vitórias", False)])
        c = p.get("carreira") or {}
        caixas(174, "CARREIRA",
               [(n(c.get("titulos")), "títulos", bool(c.get("titulos"))), (n(c.get("vitorias")), "vitórias", False),
                (n(c.get("podios")), "pódios", False), (n(c.get("poles")), "poles", False), (n(c.get("gps")), "GPs", False)])

    def onibus_dados(self):
        try:
            mt = os.path.getmtime(ONIBUS_ARQ)
        except OSError:
            return {}
        if self.onibus_cache[0] != mt:
            self.onibus_cache = (mt, self.le_json(ONIBUS_ARQ) or {})
        return self.onibus_cache[1]

    def tipo_dia(self, t):
        lt = time.localtime(t)
        if (lt.tm_mday, lt.tm_mon) in FERIADOS:
            return "FERIADO"
        return "SABADO" if lt.tm_wday == 5 else ("DOMINGO" if lt.tm_wday == 6 else "DIAUTIL")

    def proximos_onibus(self, parada, agora, n=None, janela=240):
        """Proximas passagens (minutos a partir de agora): hoje, madrugada da tabela de ontem e amanha."""
        lt = time.localtime(agora)
        ag = lt.tm_hour * 60 + lt.tm_min + lt.tm_sec / 60.0
        dias = parada.get("dias", {})
        cand = []
        for desloc, t in ((-1440, agora - 86400), (0, agora), (1440, agora + 86400)):
            for m, linha, nome in dias.get(self.tipo_dia(t), []):
                falta = m + desloc - ag
                if -0.5 <= falta < janela:
                    cand.append((falta, linha, nome))
        cand.sort()
        return cand[:n] if n else cand

    def selo_linha(self, s, linha, x, y, f, alt):
        """Selo colorido com o numero da linha (laranja = transversal). Devolve a largura."""
        cor = LARANJA if linha.startswith("T") else ACENTO_SUAVE
        sl = self.texto(linha, f, (12, 18, 34))
        caixa = pygame.Rect(x, y, max(alt * 2, sl.get_width() + 12), alt)
        ret_arredondado(s, cor, caixa, 6)
        s.blit(sl, (caixa.centerx - sl.get_width() // 2, caixa.centery - sl.get_height() // 2))
        return caixa.w

    def falta_txt(self, falta, agora):
        if falta < 1:
            return "agora"
        if falta < 60:
            return "%d min" % int(falta)
        quando = agora + falta * 60
        hora = time.strftime("%H:%M", time.localtime(quando))
        if time.localtime(quando)[:3] != time.localtime(agora)[:3]:
            return "amanhã " + hora
        return hora

    def desenha_onibus(self, s):
        d = self.onibus_dados()
        if not d:
            self.escreve("Baixando a tabela da EPTC (uns 5 min)...", self.f_txt, CINZA, (W // 2, 140), "centro", s)
            return
        agora = time.time()
        ouro = (255, 205, 90)
        for i, lado in enumerate(("centro", "bairro")):
            p = d.get("paradas", {}).get(lado)
            r = pygame.Rect(10 + i * 234, 84, 226, 140)
            cor_lado = CIANO if lado == "centro" else VERDE
            self.cartao(s, r, cor_lado)
            if not p:
                continue
            self.escreve(("→ " + p.get("sentido", "")).upper(), self.f_peq_n, cor_lado, (r.x + 12, r.y + 8), sup=s)
            todos = self.proximos_onibus(p, agora)
            favs = self.proximos_onibus(p, agora, janela=1440)     # favoritos: mesmo que so amanha cedo
            # favoritos (T1 e T13): sempre em cima, com os dois proximos horarios
            y = r.y + 26
            for fav in ONIBUS_FAVORITOS:
                faltas = [f for f, l, n in favs if l == fav][:2]
                faixa = pygame.Rect(r.x + 6, y, r.w - 12, 28)
                ret_arredondado(s, (44, 40, 30), faixa, 7)
                ret_arredondado(s, (110, 92, 40), faixa, 7, 1)
                self.selo_linha(s, fav, faixa.x + 6, faixa.y + 3, self.f_med, 22)
                if not faltas:
                    self.escreve("sem horário hoje", self.f_peq, CINZA, (faixa.right - 8, faixa.y + 7), "dir", s)
                else:
                    t1 = self.falta_txt(faltas[0], agora)
                    self.escreve(t1, self.f_med, VERDE if faltas[0] < 1 else ouro, (faixa.x + 58, faixa.y + 5), sup=s)
                    livre = faixa.right - 8 - (faixa.x + 58 + self.f_med.size(t1)[0] + 10)
                    if len(faltas) > 1:                       # o seguinte, se couber
                        t2 = self.falta_txt(faltas[1], agora).replace("amanhã ", "")
                        for txt in ("depois " + t2, t2):
                            if self.f_peq.size(txt)[0] <= livre:
                                self.escreve(txt, self.f_peq, (190, 176, 140), (faixa.right - 8, faixa.y + 8), "dir", s)
                                break
                y += 31
            s.fill((40, 58, 92), (r.x + 12, r.y + 90, r.w - 24, 1))
            # outras linhas: as 2 proximas, agrupadas
            grupos = []
            for f, l, n in todos:
                if l in ONIBUS_FAVORITOS:
                    continue
                g = next((x for x in grupos if x[0] == l), None)
                if g is None:
                    if len(grupos) == 2:
                        continue
                    g = [l, []]
                    grupos.append(g)
                if len(g[1]) < 3:
                    g[1].append(f)
            for k, (l, faltas) in enumerate(grupos):
                y = r.y + 97 + k * 19
                self.selo_linha(s, l, r.x + 12, y, self.f_peq_n, 16)
                x = r.x + 60
                for f in faltas:
                    self.escreve(self.falta_txt(f, agora), self.f_peq_n, (190, 200, 220), (x, y + 1), sup=s)
                    x += 52
        self.escreve("Paradão da PUC · Av. Ipiranga", self.f_peq_n, (150, 164, 192), (W - 12, 234), "dir", s)
        tipo = {"DIAUTIL": "dia útil", "SABADO": "sábado", "DOMINGO": "domingo", "FERIADO": "feriado"}[self.tipo_dia(agora)]
        self.escreve("previsto pela tabela da EPTC (%s)" % tipo, self.f_peq, (110, 124, 150), (W - 12, 251), "dir", s)

    def desenha_cotacao(self, s):
        d = self.le_json(COTACAO_ARQ)
        moedas = dict((m["codigo"], m) for m in (d or {}).get("moedas", []))
        if not moedas:
            self.escreve("Sem cotação ainda (sem internet?)", self.f_txt, CINZA, (W // 2, 140), "centro", s)
            return
        hoje = time.localtime()[:3]
        for b in self.botoes()[:3]:
            c = b.chave[6:]
            m = moedas.get(c)
            r = b.ret
            if c == self.moeda_sel:
                ret_arredondado(s, CIANO, r, 10, 1)
            if not m:
                continue
            self.escreve(m["nome"], self.f_med, BRANCO, (r.x + 10, r.y + 4), sup=s)
            self.escreve(brl(m.get("valor")), self.f_med, BRANCO, (r.right - 10, r.y + 4), "dir", s)
            v = m.get("variacao")
            if v is not None:
                cor = VERDE if v >= 0 else VERMELHO
                x, y = r.x + 14, r.y + 30
                if v >= 0:
                    pygame.draw.polygon(s, cor, [(x - 4, y + 3), (x + 4, y + 3), (x, y - 3)])
                else:
                    pygame.draw.polygon(s, cor, [(x - 4, y - 3), (x + 4, y - 3), (x, y + 3)])
                txt = ("%+.2f%%" % v).replace(".", ",")
                self.escreve(txt, self.f_peq_n, cor, (x + 8, r.y + 23), sup=s)
                q = m.get("quando")
                quando = "hoje" if q and time.localtime(q)[:3] == hoje else (
                    "em " + DIAS[time.localtime(q).tm_wday] if q else "")
                self.escreve(quando, self.f_peq, CINZA, (r.right - 10, r.y + 23), "dir", s)
        # grafico 30 dias da moeda escolhida
        m = moedas.get(self.moeda_sel) or {}
        g = pygame.Rect(214, 84, 256, 182)
        ret_arredondado(s, (12, 18, 34), g, 10)
        self.escreve(m.get("nome", ""), self.f_peq_n, (170, 186, 214), (g.x + 10, g.y + 6), sup=s)
        serie = [p for p in m.get("serie", []) if p[1]]
        if len(serie) < 2:
            self.escreve("sem histórico ainda", self.f_peq, CINZA, g.center, "centro", s)
            return
        vals = [p[1] for p in serie]
        lo, hi = min(vals), max(vals)
        if hi - lo < 1e-9:
            hi = lo + 1
        area = pygame.Rect(g.x + 10, g.y + 28, g.w - 20, g.h - 70)
        t0, t1 = serie[0][0], serie[-1][0]
        pts = [(area.x + int(area.w * (t - t0) / float(max(1, t1 - t0))),
                area.bottom - int(area.h * (v - lo) / (hi - lo))) for t, v in serie]
        cor = VERDE if vals[-1] >= vals[0] else VERMELHO
        for frac in (0.0, 0.5, 1.0):                       # grade fraca
            y = area.bottom - int(area.h * frac)
            pygame.draw.line(s, (26, 36, 58), (area.x, y), (area.right, y))
        pygame.draw.polygon(s, mistura((12, 18, 34), cor, 0.18),
                            pts + [(pts[-1][0], area.bottom), (pts[0][0], area.bottom)])
        pygame.draw.lines(s, cor, False, pts, 2)
        pygame.draw.circle(s, BRANCO, pts[-1], 3)
        self.escreve("máx " + brl(hi), self.f_peq, CINZA, (g.right - 10, g.y + 6), "dir", s)
        self.escreve("mín " + brl(lo), self.f_peq, CINZA, (g.right - 10, area.bottom + 6), "dir", s)
        var30 = (vals[-1] / vals[0] - 1) * 100
        self.escreve(("%+.1f%% em 30 dias" % var30).replace(".", ","), self.f_peq_n, cor,
                     (g.x + 10, area.bottom + 6), sup=s)
        a, b = time.localtime(t0), time.localtime(t1)
        self.escreve("%d/%d" % (a.tm_mday, a.tm_mon), self.f_peq, (110, 124, 150), (g.x + 10, g.bottom - 18), sup=s)
        self.escreve("%d/%d" % (b.tm_mday, b.tm_mon), self.f_peq, (110, 124, 150), (g.right - 10, g.bottom - 18),
                     "dir", s)

    def desenha_internet(self, s):
        d = self.le_json(VELOCIDADE_ARQ)
        med = (d or {}).get("medidas", [])
        if not med:
            self.escreve("Primeira medição em alguns minutos...", self.f_txt, CINZA, (W // 2, 140), "centro", s)
            return
        ult = med[-1]
        if ult.get("mbps"):
            self.escreve("%.1f" % ult["mbps"], self.f_temp_peq(), BRANCO, (16, 80), sup=s)
            self.escreve("Mbit/s", self.f_med, (170, 186, 214), (16, 124), sup=s)
        else:
            self.escreve("sem internet", self.f_gra, VERMELHO, (16, 90), sup=s)
        if ult.get("ping"):
            self.escreve("ping %d ms" % round(ult["ping"]), self.f_med, (170, 186, 214), (16, 148), sup=s)
        self.escreve("medido às " + time.strftime("%H:%M", time.localtime(ult["t"])), self.f_peq, CINZA,
                     (16, 172), sup=s)
        self.escreve("máx. da placa ~13", self.f_peq, (110, 124, 150), (16, 190), sup=s)
        # grafico das ultimas 24 medicoes
        g = pygame.Rect(150, 86, 318, 120)
        ret_arredondado(s, (12, 18, 34), g, 8)
        ult24 = med[-24:]
        maximo = max([m["mbps"] or 0 for m in ult24] + [1]) * 1.15
        bw = (g.w - 16) // 24
        for i, m in enumerate(ult24):
            x = g.x + 8 + i * bw
            if m.get("mbps"):
                h = max(2, int((g.h - 26) * m["mbps"] / maximo))
                s.fill((90, 200, 255), (x, g.bottom - 16 - h, bw - 3, h))
            else:
                s.fill(VERMELHO, (x, g.bottom - 22, bw - 3, 6))
        primeiro = time.localtime(ult24[0]["t"])
        self.escreve(time.strftime("%H:%M", primeiro), self.f_peq, CINZA, (g.x + 8, g.bottom - 15), sup=s)
        self.escreve("agora", self.f_peq, CINZA, (g.right - 8, g.bottom - 15), "dir", s)
        self.escreve("%.0f" % (maximo / 1.15), self.f_peq, CINZA, (g.x + 6, g.y + 3), sup=s)

    # ---- Wi-Fi
    def wifi_mod(self):
        if not hasattr(self, "_wifi"):
            try:
                import lsa_wifi
                self._wifi = lsa_wifi
            except Exception as ex:
                print("sem lsa_wifi:", ex, file=sys.stderr)
                self._wifi = None
        return self._wifi

    def wifi_thread(self, f):
        import threading
        t = threading.Thread(target=f)
        t.daemon = True
        t.start()

    def wifi_buscar(self):
        w = self.wifi_mod()
        if not w:
            self.wifi_msg, self.wifi_msg_cor = "Wi-Fi indisponível", VERMELHO
            return
        if self.wifi_buscando:
            return
        self.wifi_buscando = True
        self.wifi_ver += 1

        def roda():
            try:
                redes = w.busca()
                if redes is None:
                    redes = []
                    self.wifi_msg, self.wifi_msg_cor = "Adaptador Wi-Fi não encontrado (USB)", LARANJA
                elif self.wifi_msg.startswith("Adaptador"):
                    self.wifi_msg = ""
                self.wifi_salvas, self.wifi_st = w.salvas(), w.status()
                self.wifi_redes = redes
                n = max(1, (len(redes) + WIFI_POR_PAG - 1) // WIFI_POR_PAG)
                if self.pagina >= n:
                    self.pagina = 0
            except Exception as ex:
                self.wifi_msg, self.wifi_msg_cor = "Erro na busca: %s" % ex, VERMELHO
            self.wifi_busca_em = self.wifi_st_em = time.time()
            self.wifi_buscando = False
            self.wifi_ver += 1
        self.wifi_thread(roda)

    def wifi_atualiza(self, agora):
        """Com a tela Wi-Fi aberta: busca de novo a cada 30 s e confere o status a cada 5 s."""
        if self.wifi_buscando or self.wifi_conectando:
            return
        if agora - self.wifi_busca_em > 30:
            self.wifi_buscar()
        elif agora - self.wifi_st_em > 5:
            self.wifi_st_em = agora
            w = self.wifi_mod()

            def roda():
                st = w.status()
                if st != self.wifi_st:
                    self.wifi_st = st
                    self.wifi_ver += 1
            if w:
                self.wifi_thread(roda)

    def wifi_conectar(self, rede, senha=None):
        w = self.wifi_mod()
        if not w or self.wifi_conectando:
            return
        self.wifi_conectando = True
        self.wifi_msg, self.wifi_msg_cor = "Conectando em %s..." % rede["nome"], AMARELO
        self.wifi_ver += 1

        def avisa(m):
            self.wifi_msg = m
            self.wifi_ver += 1

        def roda():
            try:
                ok, msg = w.conecta(rede["nome"], senha, rede["tipo"], avisa)
            except Exception as ex:
                ok, msg = False, "Erro: %s" % ex
            if not ok and senha is None and rede["tipo"] in ("wpa", "wep"):
                self.wifi_falhou.add(rede["nome"])          # proximo toque pede a senha
                msg += " Toque de novo para digitar a senha."
            try:
                self.wifi_salvas, self.wifi_st = w.salvas(), w.status()
            except Exception:
                pass
            self.wifi_msg, self.wifi_msg_cor = msg, (VERDE if ok else VERMELHO)
            self.wifi_conectando = False
            self.wifi_st_em = time.time()
            self.wifi_ver += 1
            self.ip_em = 0                                   # Sistema mostra o IP novo na hora
            if ok and self.hw:
                try:
                    self.hw.toca([(1568, 0.07), (2093, 0.1)])
                except Exception:
                    pass
        self.wifi_thread(roda)

    def wifi_escolhe(self, i):
        if i >= len(self.wifi_redes):
            return
        rede = self.wifi_redes[i]
        nome = rede["nome"]
        if self.wifi_conectando:
            return
        if rede["tipo"] == "empresa":
            self.wifi_msg, self.wifi_msg_cor = "%s pede usuário e senha (não suportado)" % nome, LARANJA
        elif self.wifi_st.get("estado") == "COMPLETED" and self.wifi_st.get("rede") == nome:
            self.wifi_msg, self.wifi_msg_cor = "Já está conectado em %s" % nome, VERDE
        elif rede["tipo"] == "aberta" or (nome in self.wifi_salvas and nome not in self.wifi_falhou):
            self.wifi_conectar(rede)
        else:
            self.wifi_alvo = rede
            self.wifi_senha = self.wifi_aviso_senha = ""
            self.wifi_maiusc = self.wifi_simb = self.wifi_mostra = False
            self.modo = "wifisenha"

    def sinal_wifi(self, s, x, base, sinal):
        acesas = 1 + min(3, sinal // 26)
        for i in range(4):
            h = 4 + i * 3
            s.fill(CIANO if i < acesas else (50, 64, 90), (x + i * 6, base - h, 4, h))

    def cadeado(self, s, x, y, cor):
        s.fill(cor, (x, y + 6, 11, 8))
        pygame.draw.lines(s, cor, False, [(x + 2, y + 6), (x + 2, y + 2), (x + 4, y), (x + 7, y),
                                          (x + 9, y + 2), (x + 9, y + 6)], 2)

    def desenha_wifi(self, s):
        st = self.wifi_st
        if self.wifi_msg:
            txt, cor = self.wifi_msg, self.wifi_msg_cor
        elif st.get("estado") == "COMPLETED":
            txt = "Conectado em %s" % st.get("rede", "")
            if st.get("ip"):
                txt += " · " + st["ip"]
            cor = VERDE
        elif st:
            txt, cor = "Desconectado", LARANJA
        else:
            txt, cor = "", CINZA
        while txt and self.f_txt.size(txt)[0] > 380:
            txt = txt[:-2] + "…" if not txt.endswith("…") else txt[:-3] + "…"
        self.escreve(txt, self.f_txt, cor, (12, 82), sup=s)
        if self.wifi_buscando:
            self.escreve("procurando…", self.f_peq, CINZA, (468, 84), "dir", s)
        n = len(self.wifi_redes)
        if n > WIFI_POR_PAG:
            npag = (n + WIFI_POR_PAG - 1) // WIFI_POR_PAG
            self.escreve("%d/%d" % (self.pagina + 1, npag), self.f_peq, CINZA, (316, 244), "dir", s)
        if not n:
            if self.wifi_buscando:
                vazio = "Procurando redes..."
            elif self.wifi_msg.startswith("Adaptador"):
                vazio = "Ligue o adaptador Wi-Fi no USB e toque em Procurar"
            else:
                vazio = "Nenhuma rede encontrada"
            self.escreve(vazio, self.f_med, CINZA, (W // 2, 150), "centro", s)
            return
        pag = self.wifi_redes[self.pagina * WIFI_POR_PAG:(self.pagina + 1) * WIFI_POR_PAG]
        for i, r in enumerate(pag):
            y = 102 + i * 31
            self.sinal_wifi(s, 22, y + 22, r["sinal"])
            nome = r["nome"]
            while self.f_med.size(nome)[0] > 270:
                nome = nome[:-2] + "…" if not nome.endswith("…") else nome[:-3] + "…"
            conectada = st.get("estado") == "COMPLETED" and st.get("rede") == r["nome"]
            self.escreve(nome, self.f_med, VERDE if conectada else BRANCO, (52, y + 5), sup=s)
            if conectada:
                rot, cor = "conectada", VERDE
            elif r["tipo"] == "empresa":
                rot, cor = "usuário e senha", (110, 124, 150)
            elif r["nome"] in self.wifi_salvas:
                rot, cor = "salva", CIANO
            elif r["tipo"] == "aberta":
                rot, cor = "aberta", CINZA
            else:
                rot, cor = "", CINZA
            self.escreve(rot, self.f_peq, cor, (436, y + 8), "dir", s)
            if r["tipo"] != "aberta":
                self.cadeado(s, 446, y + 7, (150, 165, 190))

    def desenha_wifisenha(self, s):
        alvo = self.wifi_alvo or {"nome": "?"}
        self.escreve("Rede: ", self.f_peq, CINZA, (8, 82), sup=s)
        self.escreve(alvo["nome"], self.f_peq_n, BRANCO, (8 + self.f_peq.size("Rede: ")[0], 82), sup=s)
        if self.wifi_aviso_senha:
            self.escreve(self.wifi_aviso_senha, self.f_peq, LARANJA, (472, 82), "dir", s)
        caixa = pygame.Rect(5, 98, 470, 32)
        ret_arredondado(s, (8, 14, 28), caixa, 8)
        ret_arredondado(s, (40, 60, 96), caixa, 8, 1)
        txt = self.wifi_senha if self.wifi_mostra else "•" * len(self.wifi_senha)
        while txt and self.f_med.size(txt)[0] > 448:
            txt = txt[1:]
        x = caixa.x + 10
        if txt:
            x += self.escreve(txt, self.f_med, BRANCO, (x, caixa.y + 7), sup=s)
        else:
            self.escreve("digite a senha", self.f_med, (90, 104, 130), (x + 4, caixa.y + 7), sup=s)
        if int(time.time() * 2) % 2 == 0:
            s.fill(CIANO, (x + 1, caixa.y + 7, 2, 18))

    def f_temp_peq(self):
        if not hasattr(self, "_f_vel"):
            self._f_vel = fonte(44, True)
        return self._f_vel

    def desenha_morse(self, s):
        caixa = pygame.Rect(5, 82, 470, 42)
        ret_arredondado(s, (8, 14, 28), caixa, 8)
        ret_arredondado(s, (8, 14, 28), caixa, 8)
        ret_arredondado(s, (40, 60, 96), caixa, 8, 1)
        txt = self.morse_txt or ""
        x = caixa.x + 10
        for i, c in enumerate(txt):
            cor = LARANJA if i == self.morse_pos else BRANCO
            x += self.escreve(c if c != " " else " ", self.f_med, cor, (x, caixa.y + 3), sup=s)
        if not self.morse_tocando and int(time.time() * 2) % 2 == 0:
            s.fill(CIANO, (x + 1, caixa.y + 5, 2, 17))
        codigo = self.placa_mod.em_morse(txt) if self.hw else ""
        # pontos e tracos maiores e espacados (legiveis na tela pequena)
        codigo = codigo.replace(" / ", "   /   ")
        codigo = "".join(("•" if c == "." else "–") + "\u2009" if c in ".-" else c + "  " if c == " " else c
                         for c in codigo)
        while codigo and self.f_med.size(codigo)[0] > 450:      # corta pela largura real
            codigo = codigo[:-3] + "…" if not codigo.endswith("…") else codigo[:-4] + "…"
        self.escreve(codigo or "digite uma palavra", self.f_med, ACENTO_SUAVE if codigo else CINZA,
                     (caixa.x + 10, caixa.y + 21), sup=s)

    def toca_morse(self):
        """Toca em outra thread (o buzzer so precisa de ioctl + sleep); a tela acompanha morse_pos."""
        if self.morse_tocando:
            self.morse_parar = True
            return
        if not self.hw or not self.morse_txt.strip():
            return
        import threading

        def aviso(i, simbolo):
            self.morse_pos = i

        def roda():
            self.hw.morse(self.morse_txt, aviso=aviso, parar=lambda: self.morse_parar)
            self.morse_tocando = False
            self.morse_pos = -1

        self.morse_parar = False
        self.morse_tocando = True
        t = threading.Thread(target=roda)
        t.daemon = True
        t.start()

    def bip(self):
        if self.hw:
            self.hw.tick()

    def relogio_foto(self, sup):
        """Hora em branco por cima da foto (galeria em tela cheia)."""
        agora = time.time()
        if agora > RELOGIO_OK:
            lt = time.localtime(agora)
            self.escreve(time.strftime("%H:%M", lt), self.f_gra, BRANCO, (W - 14, 8), "dir", sup)
            data = "%s, %d %s" % (DIAS[lt.tm_wday], lt.tm_mday, MESES[lt.tm_mon - 1])
            self.escreve(data, self.f_peq, (215, 225, 240), (W - 14, 38), "dir", sup)

    def sombra_topo(self):
        """Degrade escuro no alto da foto para o texto branco aparecer."""
        if getattr(self, "_sombra", None) is None:
            alt = 70
            self._sombra = pygame.Surface((W, alt), pygame.SRCALPHA, 32)
            for y in range(alt):
                self._sombra.fill((0, 0, 0, int(170 * (1 - y / float(alt)) ** 1.5)), (0, y, W, 1))
            self.logo_branco = None
            logo = imagem(LOGO, True)
            if logo:
                lw, lh = logo.get_size()
                self.logo_branco = pygame.transform.smoothscale(logo, (lw * 24 // lh, 24))
                self.logo_branco.fill((255, 255, 255), None, pygame.BLEND_RGB_MAX)
        return self._sombra

    def desenha_galeria(self, s):
        arq, titulo, sub = GALERIA[self.pagina % len(GALERIA)]
        foto = imagem(os.path.join(GALERIA_DIR, arq))
        if foto:
            s.blit(foto, (0, 0))
        else:
            s.fill((20, 30, 50))
            self.escreve("(foto não encontrada)", self.f_txt, CINZA, (W // 2, 140), "centro", s)
        s.blit(self.sombra_topo(), (0, 0))
        x = 14
        if self.logo_branco:
            s.blit(self.logo_branco, (x, 10))
            x += self.logo_branco.get_width() + 10
        self.escreve("Robôs do LSA", self.f_med, BRANCO, (x, 13), sup=s)
        # faixa escura com a legenda
        faixa = pygame.Surface((W, 52))
        faixa.fill((4, 8, 18))
        faixa.set_alpha(185)
        s.blit(faixa, (0, H - 52))
        self.escreve(titulo, self.f_med, BRANCO, (16, H - 46), sup=s)
        self.escreve(sub, self.f_peq, (200, 212, 232), (16, H - 24), sup=s)
        n = len(GALERIA)
        for i in range(n):
            x = 352 - (n - 1 - i) * 12
            pygame.draw.circle(s, BRANCO if i == self.pagina % n else (90, 104, 130), (x, H - 26), 3)

    def desenha_sobre(self, s):
        y = 84
        for linha in SOBRE_TXT:
            self.escreve(linha, self.f_txt, BRANCO, (W // 2, y), "centro", s)
            y += 18
        cores = [CIANO, AZUL_PUC_CLARO, VERDE, ROXO]
        for i, (ic, nome, sigla) in enumerate(SOBRE_AREAS):
            r = pygame.Rect(10 + i * 117, 126, 109, 60)
            ret_gradiente(s, r, GRAD_CIMA, GRAD_BAIXO, 10)
            ret_arredondado(s, BORDA, r, 10, 1)
            self.poe_icone(s, ic, r.centerx, r.y + 22, cores[i], 0.8)
            rot = nome + (" · " + sigla if sigla else "")
            self.escreve(rot, self.f_peq_n, BRANCO, (r.centerx, r.bottom - 18), "centro", s)
        y = 192
        for linha in SOBRE_CONTATO:
            self.escreve(linha, self.f_peq, CINZA, (W // 2, y), "centro", s)
            y += 15

    def desenha_info(self, s):
        agora = time.time()
        if agora - self.info_em > 1.5 or not self.info:
            amostra = cpu_amostra()
            if amostra and self.cpu_ant and amostra[0] > self.cpu_ant[0]:
                dt = amostra[0] - self.cpu_ant[0]
                self.cpu = 1 - (amostra[1] - self.cpu_ant[1]) / dt
            self.cpu_ant = amostra
            mem_txt, mem = memoria()
            dsk_txt, dsk = disco()
            self.info = {
                "linhas": [("Rede", self.ip or "sem rede"),
                           ("Ligada há", tempo_ligado()),
                           ("Sistema", "Debian 8 · Linux " + self.kernel)],
                "barras": [("CPU", "%d%%" % round(self.cpu * 100), self.cpu),
                           ("Memória", mem_txt, mem),
                           ("Cartão SD", dsk_txt, dsk)],
            }
            self.info_em = agora
        # sem topo: as linhas ocupam a tela de cima ate a fileira "Cor" (y=199)
        y = 12
        for rot, val in self.info["linhas"]:
            self.escreve(rot, self.f_txt, CINZA, (16, y), sup=s)
            self.escreve(val, self.f_txt, BRANCO, (120, y), sup=s)
            y += 29
        y += 4
        for rot, val, frac in self.info["barras"]:
            self.escreve(rot, self.f_txt, CINZA, (16, y), sup=s)
            barra = pygame.Rect(120, y + 3, 220, 12)
            ret_arredondado(s, BOTAO, barra, 6)
            # normal: cor do tema; alto: laranja (amarelo no tema laranja, para nao confundir); muito alto: vermelho
            aviso = AMARELO if self.tema == "laranja" else LARANJA
            cor = CIANO if frac < 0.7 else (aviso if frac < 0.9 else VERMELHO)
            larg = max(12, int(barra.w * min(1.0, frac)))
            ret_arredondado(s, cor, (barra.x, barra.y, larg, barra.h), 6)
            self.escreve(val, self.f_txt, BRANCO, (W - 16, y), "dir", s)
            y += 29

    # ---- quadro
    def checa_aviso(self):
        """Aviso novo gravado pelo aviso.py (gol, fim de jogo...)? Monta a faixa."""
        try:
            mt = os.path.getmtime(AVISO_ARQ)
        except OSError:
            return
        if mt == self.aviso_mt:
            return
        self.aviso_mt = mt
        d = self.le_json(AVISO_ARQ)
        if not d or time.time() - d.get("t", 0) > 15:
            return
        try:
            import aviso
            f = aviso.faixa(d.get("titulo", ""), d.get("texto", ""), tuple(d.get("cor") or CIANO), d.get("escudo"))
            f = f.convert()
            if HACKER[0]:
                hk_filtra(f)
            self.aviso = (f, time.time())
        except Exception as e:
            print("aviso:", e, file=sys.stderr)

    def desenha_aviso(self, agora):
        """Faixa do aviso deslizando no topo, por cima de qualquer tela. Devolve True se desenhou."""
        faixa, t0 = self.aviso
        idade = agora - t0
        if idade > AVISO_SEG:
            self.aviso = None
            self.chave_base = None            # redesenha a tela por baixo, sem a faixa
            return False
        h = faixa.get_height()
        entra = min(1.0, idade / 0.3)
        sai = min(1.0, (AVISO_SEG - idade) / 0.3)
        y = -h + int(h * suave(min(entra, sai)))
        self.sup.blit(self.base, (0, 0))
        self.sup.blit(faixa, (0, y))
        HK_PULA[0] += 1                          # base e faixa ja convertidas
        try:
            pygame.display.flip()
        finally:
            HK_PULA[0] -= 1
        return True

    def desenha(self, forcar=False):
        agora = time.time()
        if self.modo == "wifi":
            self.wifi_atualiza(agora)
        if agora - self.ip_em > 10:
            self.ip = ip_atual()
            self.ip_em = agora
        chave = (self.modo, self.confirma, self.pagina, self.inicio_pag, self.foco, int(agora // 60), self.ip,
                 self.status_topo() if self.modo not in TELA_CHEIA else 0,
                 int(agora // 2) if self.modo == "sistema" else
                 ((int(agora * 40) if agora - getattr(self, "_rel_desde", 0) < REL_ENTRADA else int(agora))
                  if self.modo == "relogio" else 0),
                 (self.morse_txt, self.morse_pos, self.morse_tocando, int(agora * 2))
                 if self.modo == "morse" else (int(agora // 30) if self.modo in ("futebol", "internet", "cotacao", "noticias",
                                                                    "noticia", "avioes", "onibus") else 0),
                 self.moeda_sel, self.not_sel, self.not_assunto, self.av_vista,
                 int(agora // 5) if self.modo == "avioes" and self.av_vista == "perto" else 0,
                 int(agora) if self.modo == "f1" and self.f1_contagem_segundos() else 0, self.f1_tab,
                 (self.f1_pil, self.f1_pil_cache[0]) if self.modo == "f1pil" else 0,
                 (self.sp_chave(agora), getattr(self, "_pc_ver", 0),
                  # anel do monitor animando: so conta na tela do PC (o aviso fica ligado depois de sair)
                  int(agora * FPS) if getattr(self, "_pc_animando", False)
                  and (self.modo == "pc" or (self.modo == "inicio" and self.inicio_pag == 2)) else 0)
                 if self.modo in ("spotify", "pc") or (self.modo == "inicio" and self.inicio_pag in (1, 2)) else 0,
                 (self.wifi_ver, self.wifi_buscando, self.wifi_conectando, self.wifi_msg, self.wifi_aviso_senha,
                  len(self.wifi_senha), self.wifi_senha if self.wifi_mostra else "",
                  int(agora * 2) if self.modo == "wifisenha" else 0)
                 if self.modo in ("wifi", "wifisenha") else 0,
                 self.wol_estado(agora)[0]
                 if self.modo == "inicio" and self.inicio_pag == 3 else 0,
                 self.at_chave(agora)
                 if self.modo in ("atalhos", "discord") or (self.modo == "inicio" and self.inicio_pag == 4) else 0)
        if self.sp_anima(forcar):
            self.chave_base = chave                  # troca de musica animada: a tela ja esta pronta
            self.anima_inicio(agora)
            return
        if self.aviso:
            if forcar or chave != self.chave_base:
                self.compoe(self.base)
                self.chave_base = chave
            if self.desenha_aviso(agora):
                return
            forcar = True
        if forcar or chave != self.chave_base:
            self.compoe(self.base)
            self.chave_base = chave
            self.sup.blit(self.base, (0, 0))
            if self.modo not in TELA_CHEIA and self.modo not in SEM_TOPO:
                self.linha_topo(self.sup, agora)
            self._cursor_aceso = self._dp_aceso = self._brilho_sujo = None
            self.cursor_logo(agora, True)
            HK_PULA[0] += 1                      # base ja convertida; o topo usa as cores do tema
            try:
                pygame.display.flip()
            finally:
                HK_PULA[0] -= 1
            self.anima_inicio(agora)
        elif self.modo not in TELA_CHEIA and self.modo not in SEM_TOPO:
            self.linha_topo(self.sup, agora)
            pygame.display.update(pygame.Rect(0, self.cab_y(), W, 2))
            self.cursor_logo(agora)
            self.anima_inicio(agora)
        else:
            self.anima_inicio(agora)

    def transicao(self, *a, **k):
        HK_PULA[0] += 1                          # tela antiga e nova ja estao convertidas
        try:
            return self._transicao(*a, **k)
        finally:
            HK_PULA[0] -= 1

    def transicao_zoom(self, *a, **k):
        HK_PULA[0] += 1
        try:
            return self._transicao_zoom(*a, **k)
        finally:
            HK_PULA[0] -= 1

    def _transicao(self, direcao, tela_cheia=False):
        """Desliza o corpo da tela (o topo fica parado, menos na galeria). direcao: 1 = entra pela direita."""
        antigo = self.sup.copy()
        self.compoe(self.base)
        self.chave_base = None
        topo = 0 if tela_cheia else (CAB_INI + 2 if self.modo == "inicio" else CORPO_Y)
        corpo = pygame.Rect(0, topo, W, H - topo)
        passos = 6
        relogio = pygame.time.Clock()
        for i in range(1, passos + 1):
            t = suave(i / passos)
            dx = int(W * t)
            if topo:
                self.sup.blit(self.base, (0, 0), pygame.Rect(0, 0, W, topo))
            if direcao > 0:
                self.sup.blit(antigo, (-dx, topo), corpo)
                self.sup.blit(self.base, (W - dx, topo), corpo)
            else:
                self.sup.blit(antigo, (dx, topo), corpo)
                self.sup.blit(self.base, (dx - W, topo), corpo)
            pygame.display.flip()
            relogio.tick(40)

    def _transicao_zoom(self, ret, abrir):
        """Abrir: a tela nova cresce a partir do bloco tocado. Fechar: encolhe de volta para ele."""
        antigo = self.sup.copy()
        self.compoe(self.base)
        self.chave_base = None
        ret, cheia = pygame.Rect(ret), pygame.Rect(0, 0, W, H)
        fundo, frente = (antigo, self.base) if abrir else (self.base, antigo)
        a, b = (ret, cheia) if abrir else (cheia, ret)
        relogio = pygame.time.Clock()
        passos = 5
        for i in range(1, passos + 1):
            t = suave(i / float(passos))
            r = pygame.Rect(int(a.x + (b.x - a.x) * t), int(a.y + (b.y - a.y) * t),
                            int(a.w + (b.w - a.w) * t), int(a.h + (b.h - a.h) * t))
            self.sup.blit(fundo, (0, 0))
            if abrir or i < passos:
                self.sup.blit(frente, r.topleft, r)
            if i < passos:
                ret_arredondado(self.sup, ACENTO_SUAVE, r, 10, 2)
            pygame.display.flip()
            relogio.tick(50)

    def aperta(self, chave):
        """Mostra o botao apertado na hora (so a area dele)."""
        for b in self.botoes():
            if b.chave == chave:
                if b.estilo == "nada" and self.modo in ("atalhos", "discord"):
                    self.at_aperta(b)               # anel no botao redondo / borda da pilula
                elif b.estilo == "nada":            # pagina do monitor: so acende a borda
                    ret_arredondado(self.sup, ACENTO_SUAVE, b.ret, 12, 2)
                else:
                    self.desenha_botao(self.sup, b, True)
                pygame.display.update(b.ret.inflate(6, 6))
                return

    # ---- protecao de tela: vitrine com o C-2
    def carrega_mascote(self):
        if self.mascote is None:
            try:
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                import c2
                self.mascote = (c2, c2.Mascote())
            except Exception as ex:                  # sem C-2: usa a protecao simples
                print("vitrine sem C-2:", ex, file=sys.stderr)
                self.mascote = False
        return self.mascote

    def fundo_vitrine(self):
        f = pygame.Surface((W, H))
        for y in range(H):
            f.fill(mistura((30, 44, 76), (12, 18, 34), y / H), (0, y, W, 1))
        chao = 214
        for y in range(chao, H):
            f.fill(mistura((52, 62, 92), (26, 32, 50), (y - chao) / (H - chao)), (0, y, W, 1))
        pygame.draw.line(f, (84, 98, 132), (0, chao), (W, chao), 2)
        return f

    def cartaz_vitrine(self, agora):
        """Cartaz branco do topo: logo do LSA e relogio."""
        c = pygame.Surface((300, 66))
        c.fill((0, 0, 0))
        c.set_colorkey((0, 0, 0))
        ret_arredondado(c, CAB, (0, 0, 300, 66), 14)
        if self.logo:
            c.blit(self.logo, (16, 13))
        lt = time.localtime(agora)
        hora = time.strftime("%H:%M", lt) if agora > RELOGIO_OK else "--:--"
        self.escreve(hora, self.f_rel, CAB_TXT, (284, 6), "dir", c)
        if agora > RELOGIO_OK:
            data = "%s, %d %s" % (DIAS[lt.tm_wday], lt.tm_mday, MESES[lt.tm_mon - 1])
            self.escreve(data, self.f_peq, CAB_CINZA, (284, 42), "dir", c)
        return c

    def roda_descanso(self):
        m = self.carrega_mascote()
        if not m:
            return self.roda_descanso_simples()
        c2, robo = m
        fundo = self.fundo_vitrine()
        relogio = pygame.time.Clock()
        chao_y = 236
        x, alvo, para_ate = 240.0, 240.0, 0
        fala, fala_ate, prox_fala = "", 0, time.time() + 2
        minuto = -1
        sujo = []
        t0 = time.time()
        while True:
            agora = time.time()
            t = agora - t0
            if int(agora // 60) != minuto:          # cartaz com relogio: redesenha tudo
                minuto = int(agora // 60)
                fundo = self.fundo_vitrine()
                fundo.blit(self.cartaz_vitrine(agora), (90, 20))
                self.sup.blit(fundo, (0, 0))
                pygame.display.flip()
                sujo = []
            # anda, para, acena e fala
            dt = 1.0 / 8
            if agora > para_ate and abs(alvo - x) < 2:
                if random.random() < 0.5:
                    alvo = random.uniform(70, W - 70)
                else:
                    para_ate = agora + 3
                    robo.anim = ("feliz", agora + 2)
            x += max(-36 * dt, min(36 * dt, alvo - x))
            robo.rx, robo.alvo_x = x, alvo
            robo.olhar = [max(-1.0, min(1.0, (alvo - x) / 40.0)), 0.0]
            if agora > prox_fala:
                fala, fala_ate = random.choice(VITRINE_FRASES), agora + 4
                robo.fala_ate = agora + 1.6          # boca de LEDs "fala" junto
                prox_fala = agora + random.uniform(7, 12)
                robo.anim = ("feliz", agora + 1.5)
            # apaga o quadro anterior so onde precisa
            for r in sujo:
                self.sup.blit(fundo, r, r)
            novo = []
            cr = robo.desenha_robo(self.sup, x, chao_y, t)
            area_robo = pygame.Rect(int(x) - 70, cr.y - 30, 140, chao_y - cr.y + 40)
            novo.append(area_robo)
            if agora < fala_ate:
                linhas = c2.quebra(fala, self.f_peq_n, 150)[:2]
                larg = max(self.f_peq_n.size(l)[0] for l in linhas) + 18
                alt = 15 * len(linhas) + 12
                bx = cr.right + 8 if x < W / 2 else cr.x - larg - 8
                bx = max(4, min(W - larg - 4, bx))
                caixa = pygame.Rect(bx, max(92, cr.y - 6), larg, alt)
                ret_arredondado(self.sup, (6, 10, 20), caixa.move(0, 2), 10)
                ret_arredondado(self.sup, (255, 255, 255), caixa, 10)
                for i, l in enumerate(linhas):
                    self.escreve(l, self.f_peq_n, CAB_TXT, (caixa.centerx, caixa.y + 6 + i * 15), "centro")
                novo.append(caixa.inflate(4, 6))
            pygame.display.update(sujo + novo)
            sujo = novo
            for ev in pygame.event.get():
                if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN):
                    return
                if ev.type == pygame.QUIT:
                    self.sai("nada")
            if self.placa.le():
                return
            relogio.tick(8)

    def roda_descanso_simples(self):
        """Tela escura com logos e relogio que mudam de lugar; qualquer toque/tecla acorda."""
        relogio = pygame.time.Clock()
        cartao = pygame.Surface((262, 112))
        pos_em = 0
        pos = (0, 0)
        while True:
            agora = time.time()
            if agora - pos_em > 12:
                pos_em = agora
                pos = (random.randint(8, W - 270), random.randint(8, H - 120))
                cartao.fill((4, 6, 12))
                ret_arredondado(cartao, CAB, (0, 0, 262, 112), 14)
                x = 16
                if self.logo:
                    cartao.blit(self.logo, (x, 12))
                    x += self.logo.get_width() + 10
                if self.pucrs:
                    cartao.blit(self.pucrs, (x, 22))
                lt = time.localtime(agora)
                hora = time.strftime("%H:%M", lt) if agora > RELOGIO_OK else "--:--"
                self.escreve(hora, self.f_lsa, CAB_TXT, (16, 56), sup=cartao)
                if agora > RELOGIO_OK:
                    data = "%s, %d %s" % (DIAS[lt.tm_wday], lt.tm_mday, MESES[lt.tm_mon - 1])
                    self.escreve(data, self.f_txt, CAB_CINZA, (246, 82), "dir", cartao)
                self.sup.fill((4, 6, 12))
                self.sup.blit(cartao, pos)
                pygame.display.flip()
            for ev in pygame.event.get():
                if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN):
                    return
                if ev.type == pygame.QUIT:
                    self.sai("nada")
            if self.placa.le():
                return
            relogio.tick(5)

    # ---- acoes
    def aciona(self, chave):
        teclado = self.foco is not None
        antes = (self.modo, self.pagina)
        origem = None
        if self.modo == "inicio" and not self.confirma:
            for b in self.botoes():
                if b.chave == chave:
                    origem = b.ret
        if self.confirma:
            if chave == "sim":
                self.sai(self.confirma[0])
            self.confirma = None
            self.foco = 0 if teclado else None
            return
        if chave == "aq:comida":
            self.aq_comida((random.randint(60, W - 60), 30))
            return
        if chave == "ligarpc":
            if self.wol_estado(time.time())[0] != "ligado":
                self.liga_pc()
            return
        if chave.startswith("pagina:"):
            self.muda_pagina(int(chave[7:]), 0 if teclado else None)
            return
        if chave in ("doom", "c2", "terminal"):
            self.sai(chave)
        elif chave == "gb":
            self.roms_cache = self.lista_roms = roms()
            if len(self.lista_roms) == 1:
                self.sai("gb:" + self.lista_roms[0])
            self.modo, self.pagina = "roms", 0
        elif chave.startswith("rom:"):
            self.sai("gb:" + chave[4:])
        elif chave.startswith("tema:"):
            self.muda_tema(chave[5:])
        elif chave == "sistema":
            self.modo, self.info_em = "sistema", 0
        elif chave == "sobre":
            self.modo = "sobre"
        elif chave == "galeria":
            self.gal_volta = self.modo
            self.modo, self.pagina, self.gal_em = "galeria", 0, time.time()
        elif chave == "jogos":
            self.roms_cache = roms()
            self.modo = "jogos"
        elif chave == "relogio":
            self.modo = "relogio"
            self._rel_desde = time.time()        # entrada animada do clima
        elif chave == "aquario":
            self.modo = "aquario"
        elif chave == "morse":
            self.modo = "morse"
        elif chave == "futebol":
            self.modo = "futebol"
        elif chave == "spotify":
            self.modo = "spotify"
        elif chave == "pc":
            self.modo = "pc"
            self._anim = {}
        elif chave == "pc:zerar":
            self.pc_comando("fps_zerar")
        elif chave in ("atalhos", "discord"):
            self.modo = chave
        elif chave.startswith("at:"):
            self.at_comando(chave[3:])
        elif chave == "sp:vista":
            self.sp_troca_vista()
        elif chave.startswith("sp:"):
            self.sp_comando(chave[3:])
        elif chave == "internet":
            self.modo = "internet"
        elif chave == "wifi":
            self.modo, self.pagina = "wifi", 0
            self.wifi_msg = ""
            self.wifi_buscar()
        elif chave == "wbusca":
            self.wifi_msg = ""
            self.wifi_buscar()
        elif chave.startswith("wpag:"):
            n = max(1, (len(self.wifi_redes) + WIFI_POR_PAG - 1) // WIFI_POR_PAG)
            self.pagina = (self.pagina + int(chave[5:])) % n
        elif chave.startswith("rede:"):
            self.wifi_escolhe(self.pagina * WIFI_POR_PAG + int(chave[5:]))
        elif chave.startswith("wk:"):
            if len(self.wifi_senha) < 63:
                self.wifi_senha += chave[3:]
                self.wifi_aviso_senha = ""
        elif chave == "wapaga":
            self.wifi_senha = self.wifi_senha[:-1]
        elif chave == "wmaiusc":
            self.wifi_maiusc = not self.wifi_maiusc
        elif chave == "wsimb":
            self.wifi_simb = not self.wifi_simb
        elif chave == "wmostra":
            self.wifi_mostra = not self.wifi_mostra
        elif chave == "wconectar":
            alvo = self.wifi_alvo
            if alvo and alvo["tipo"] == "wpa" and not 8 <= len(self.wifi_senha) <= 63:
                self.wifi_aviso_senha = "A senha tem que ter de 8 a 63 caracteres"
            elif alvo and alvo["tipo"] == "wep" and len(self.wifi_senha) not in (5, 13):
                self.wifi_aviso_senha = "Senha WEP: 5 ou 13 caracteres"
            elif alvo:
                senha, self.wifi_senha = self.wifi_senha, ""
                self.wifi_falhou.discard(alvo["nome"])
                self.modo = "wifi"
                self.wifi_conectar(alvo, senha)
        elif chave == "cotacao":
            self.modo = "cotacao"
        elif chave == "noticias":
            self.modo, self.pagina = "noticias", 0
        elif chave.startswith("assunto:"):
            self.not_assunto, self.pagina = int(chave[8:]), 0
        elif chave.startswith("av:"):
            self.av_vista = chave[3:]
        elif chave == "f1":
            self.modo = "f1"
        elif chave == "onibus":
            self.modo = "onibus"
        elif chave == "f1tab":
            self.modo = "f1tab"
        elif chave == "f1pil":
            self.modo = "f1pil"
        elif chave.startswith("pil:"):
            n = len(self.f1_pilotos()) or 1
            self.f1_pil = (self.f1_pil + int(chave[4:])) % n
        elif chave.startswith("f1:"):
            self.f1_tab = chave[3:]
        elif chave.startswith("not:"):
            self.modo, self.not_sel = "noticia", int(chave[4:])
        elif chave in ("nant", "nprox"):
            n = len(self.lista_noticias())
            if n:
                self.not_sel = (self.not_sel + (1 if chave == "nprox" else -1)) % n
                self.pagina = self.not_sel // NOT_POR_PAG
        elif chave == "avioes":
            self.modo, self.av_vista = "avioes", "mundo"
        elif chave.startswith("moeda:"):
            self.moeda_sel = chave[6:]
        elif chave.startswith("tecla:"):
            if len(self.morse_txt) < 26 and not self.morse_tocando:
                self.morse_txt += chave[6:]
        elif chave == "espaco":
            if self.morse_txt and not self.morse_txt.endswith(" ") and len(self.morse_txt) < 26:
                self.morse_txt += " "
        elif chave == "apaga":
            self.morse_txt = self.morse_txt[:-1]
        elif chave == "limpa":
            self.morse_txt = ""
        elif chave.startswith("frase:"):
            if not self.morse_tocando:
                self.morse_txt = chave[6:]
                self.toca_morse()
        elif chave == "tocar":
            self.toca_morse()
        elif chave in ("desligar", "reiniciar"):
            self.confirma = {"desligar": ("desligar", "Desligar", "Desligar a placa agora?", "desligar"),
                             "reiniciar": ("reiniciar", "Reiniciar", "Reiniciar a placa agora?", "reiniciar")}[chave]
            self.foco = 0 if teclado else None
            return
        elif chave == "voltar":
            self.morse_parar = True
            if self.modo == "galeria":
                self.modo, self.pagina = getattr(self, "gal_volta", "inicio"), 0
            elif self.modo in ("roms", "morse"):
                self.modo, self.pagina = "inicio", 0         # jogos ficam na pagina 3 da tela inicial
            elif self.modo == "internet":
                self.modo = "sistema"
            elif self.modo == "wifi":
                self.modo, self.pagina = "internet", 0
            elif self.modo == "wifisenha":
                self.modo, self.wifi_senha = "wifi", ""
            elif self.modo == "noticia":
                self.modo = "noticias"
            elif self.modo in ("f1tab", "f1pil"):
                self.modo = "f1"
            else:
                self.modo = "inicio"
        elif chave in ("ant", "prox"):
            if self.modo == "noticias":
                n = max(1, (len(self.lista_noticias()) + NOT_POR_PAG - 1) // NOT_POR_PAG)
            else:
                n = len(GALERIA) if self.modo == "galeria" else (len(self.lista_roms) + 2) // 3
            self.pagina = (self.pagina + (1 if chave == "prox" else -1)) % n
            self.gal_em = time.time()
        if (self.modo, self.pagina) != antes:
            if not (chave in ("ant", "prox") and teclado):
                self.foco = 0 if teclado else None
            volta = self.modo == "inicio" or chave in ("ant", "voltar", "wconectar")
            zoom = getattr(self, "_zoom", None)
            if origem is not None and antes[0] == "inicio" and self.modo != "inicio":
                self._zoom = (self.modo, origem)
                self.transicao_zoom(origem, True)
            elif self.modo == "inicio" and zoom and zoom[0] == antes[0]:
                self._zoom = None
                self.transicao_zoom(zoom[1], False)
            else:
                self.transicao(-1 if volta else 1, antes[0] in TELA_CHEIA or self.modo in TELA_CHEIA)

    def volta(self):
        if self.confirma:
            return "nao"
        if self.modo == "inicio":
            return "pagina:0" if self.inicio_pag else None
        return "voltar"

    def move_foco(self, dx, dy):
        n = len(self.botoes())
        if not n:
            return
        if self.foco is None:
            self.foco = 0
            return
        if self.modo == "inicio" and not self.confirma and dx and not 0 <= self.foco + dx < n:
            nova = (self.inicio_pag + dx) % PAGINAS_INICIO
            atual, self.inicio_pag = self.inicio_pag, nova
            n_nova = len(self.botoes())                 # as paginas nao tem o mesmo numero de apps
            self.inicio_pag = atual
            self.muda_pagina(nova, 0 if dx > 0 else n_nova - 1)
            return
        colunas = {"inicio": n if n <= 4 else 3, "jogos": 3, "morse": 10, "wifisenha": 10}.get(self.modo, 1) if not self.confirma else 1
        passo = dx + dy * colunas
        self.foco = (self.foco + passo) % n

    def tecla_navegacao(self, t):
        """t: 'cima', 'baixo', 'esq', 'dir', 'ok', 'voltar', 'inicio'. Devolve a chave a acionar."""
        if self.modo == "relogio":
            return "voltar"
        if self.modo == "aquario" and not self.confirma:
            return "aq:comida" if t in ("ok", "cima", "baixo", "esq", "dir") else "voltar"
        if self.modo == "galeria" and not self.confirma and t in ("esq", "dir", "ok"):
            return "ant" if t == "esq" else "prox"
        if self.modo == "spotify" and not self.confirma and t in ("esq", "dir", "ok", "cima", "baixo"):
            return {"esq": "sp:anterior", "dir": "sp:proximo", "ok": "sp:tocar",
                    "cima": "sp:vol_mais", "baixo": "sp:vol_menos"}[t]
        if t in ("cima", "baixo", "esq", "dir"):
            dx, dy = {"cima": (0, -1), "baixo": (0, 1), "esq": (-1, 0), "dir": (1, 0)}[t]
            self.move_foco(dx, dy)
        elif t == "ok":
            bs = self.botoes()
            if self.foco is None:
                self.foco = 0
            elif self.foco < len(bs):
                return bs[self.foco].chave
        elif t == "voltar":
            return self.volta()
        elif t == "inicio":
            if self.confirma:
                return "nao"
            if self.modo != "inicio":
                return "voltar"
            if self.inicio_pag:
                return "pagina:0"
        return None

    def logo_redondo(self, img):
        """Circulo do logo (104 px) recortado da abertura, com borda transparente suave.
        Montar pixel a pixel leva ~4 s na placa: fica guardado em /var/cache/lsa."""
        cache = "/var/cache/lsa/logo-redondo.rgba"
        try:
            dados = open(cache, "rb").read()
            if len(dados) == 108 * 108 * 4:
                return pygame.image.fromstring(dados, (108, 108), "RGBA").convert_alpha()
        except (IOError, OSError, ValueError, pygame.error):
            pass
        s = self._logo_redondo(img)
        try:
            with open(cache + ".tmp", "wb") as f:
                f.write(pygame.image.tostring(s, "RGBA"))
            os.rename(cache + ".tmp", cache)
        except (IOError, OSError, pygame.error):
            pass
        return s

    def _logo_redondo(self, img):
        q = img.subsurface(pygame.Rect(186, 82, 108, 108))
        s = pygame.Surface((108, 108), pygame.SRCALPHA, 32)
        for y in range(108):
            for x in range(108):
                d = math.hypot(x + 0.5 - 54, y + 0.5 - 54)
                a = max(0.0, min(1.0, 52.6 - d))
                if a > 0:
                    r, g, b = q.get_at((x, y))[:3]
                    s.set_at((x, y), (r, g, b, int(255 * a)))
        return s

    def prepara_abertura(self, img):
        f = fonte(52, True)
        w1, w2 = f.size(MARCA)[0], f.size(MARCA_OS)[0]
        x0 = (W - (104 + 20 + w1 + w2 + 26)) // 2
        return {"logo": self.logo_redondo(img), "f": f, "cx_fim": x0 + 52, "tx": x0 + 104 + 20,
                "ty": H // 2 - f.get_height() // 2 - 8, "barra": pygame.Rect(W // 2 - 90, 238, 180, 3), "dur": 3.4}

    def quadro_abertura(self, s, t, ab):
        """Um quadro da abertura no instante t (segundos)."""
        f, tx, ty, letras = ab["f"], ab["tx"], ab["ty"], MARCA + MARCA_OS
        s.fill(FUNDO)
        mv = suave((t - 0.8) / 0.7)                           # logo indo para a esquerda
        cx, cy = int(240 + (ab["cx_fim"] - 240) * mv), 136
        halo = min(1.0, t / 0.5)
        for rr, k in ((76, 0.05), (67, 0.09), (59, 0.14)):
            pygame.draw.circle(s, mistura(FUNDO, CIANO, k * halo), (cx, cy), rr)
        for i in range(3):                                    # ondas saindo do logo
            p = (t - i * 0.25) / 0.95
            if 0 < p < 1:
                pygame.draw.circle(s, mistura(CIANO, FUNDO, suave(p)), (cx, cy), int(56 + 90 * suave(p)), 2)
        s.blit(ab["logo"], (cx - 54, cy - 54))
        pt = (t - 1.3) / 0.9                                  # nome digitado
        if pt > 0:
            n = min(len(letras), int(len(letras) * pt) + 1)
            x = tx + self.escreve(letras[:min(n, len(MARCA))], f, BRANCO, (tx, ty), sup=s)
            if n > len(MARCA):
                x += self.escreve(letras[len(MARCA):n], f, CIANO, (x, ty), sup=s)
            if n < len(letras) or int(t * 3) % 2 == 0:
                s.fill(CIANO, (x + 5, ty + f.get_ascent() - 5, 20, 5))
        pf = (t - 2.25) / 0.6                                 # frase
        if pf > 0:
            self.escreve("painel da casa", self.f_txt, mistura(FUNDO, CINZA, min(1.0, pf)),
                         (tx + 3, ty + f.get_height() + 2), sup=s)
        barra = ab["barra"]
        s.fill((28, 36, 46), barra)
        s.fill(CIANO, (barra.x, barra.y, max(1, int(barra.w * suave(t / ab["dur"]))), barra.h))

    def abertura(self):
        """Abertura animada: o logo pulsa com ondas, desliza para a esquerda e o nome e digitado
        com o cursor "_" (o mesmo do S_). Toque ou tecla pula."""
        img = imagem(ABERTURA)
        if img is None:
            return
        self.sup.blit(img, (0, 0))
        pygame.display.flip()
        # com o logo parado (igual a imagem do boot), prepara tudo antes de animar
        self.monta_tela()
        ab = self.prepara_abertura(img)
        DUR = ab["dur"]
        relogio = pygame.time.Clock()
        pygame.event.clear()
        self.placa.le()
        t0 = time.time()
        while True:
            for ev in pygame.event.get():
                if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN):
                    return
            if self.placa.le():
                return
            t = time.time() - t0
            if t >= DUR:
                break
            self.quadro_abertura(self.sup, t, ab)
            pygame.display.flip()
            relogio.tick(30)
        # passagem suave para a tela inicial
        final = self.sup.copy()
        self.compoe(self.base)
        self.chave_base = None
        for i in range(1, 7):
            self.sup.blit(final, (0, 0))
            self.base.set_alpha(int(255 * i / 6.0))
            self.sup.blit(self.base, (0, 0))
            pygame.display.flip()
            relogio.tick(30)
        self.base.set_alpha(None)

    def roda(self):
        if os.environ.get("LSA_ABERTURA") == "1":
            self.abertura()
            pygame.event.clear()
        relogio = pygame.time.Clock()
        teclas_nav = {pygame.K_UP: "cima", pygame.K_DOWN: "baixo", pygame.K_LEFT: "esq",
                      pygame.K_RIGHT: "dir", pygame.K_RETURN: "ok", pygame.K_KP_ENTER: "ok",
                      pygame.K_SPACE: "ok", pygame.K_ESCAPE: "voltar", pygame.K_BACKSPACE: "voltar",
                      pygame.K_HOME: "inicio"}
        placa_nav = {K_UP: "cima", K_DOWN: "baixo", K_LEFT: "esq", K_RIGHT: "dir", K_MENU: "ok",
                     K_BACK: "voltar", K_K7: "inicio", K_HOME: "inicio"}
        # telas e botoes apertados montados aos poucos quando a placa esta parada
        aquecer = [("inicio", True, 0), ("inicio", False, 1), ("inicio", True, 1), ("inicio", False, 2)] + \
                  [(m, "tudo", 0) for m in APPS_AQUECER] + \
                  [("sobre", False, 0), ("sistema", True, 0), ("sobre", True, 0)]
        while True:
            chave = None
            mexeu = False
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.sai("nada")
                if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.arrasto:
                    (x0, y0), self.arrasto = self.arrasto, None
                    dx, dy = ev.pos[0] - x0, ev.pos[1] - y0
                    if self.modo == "inicio" and not self.confirma:
                        if abs(dx) >= ARRASTO_MIN and abs(dx) > abs(dy):
                            alvo = self.inicio_pag + (1 if dx < 0 else -1)
                            if 0 <= alvo < PAGINAS_INICIO:
                                chave = "pagina:%d" % alvo
                        else:
                            for b in self.botoes():
                                if b.ret.collidepoint((x0, y0)):
                                    chave = b.chave
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.modo == "inicio" \
                        and not self.confirma:
                    mexeu = True
                    self.bip()
                    self.foco = None
                    self.arrasto = ev.pos
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    mexeu = True
                    self.bip()
                    self.foco = None
                    for b in self.botoes():
                        if b.ret.collidepoint(ev.pos):
                            chave = b.chave
                    if self.modo == "relogio":
                        chave = "voltar"
                    if not chave and self.modo == "spotify" and pygame.Rect(SP_CAPA_TOQUE).collidepoint(ev.pos) \
                            and self.sp_letra(self.sp_estado()):
                        chave = "sp:vista"                # toque na capa / letra: troca a vista
                    if not chave and self.modo == "aquario":
                        self.aq_comida(ev.pos)            # toque na agua: cai comida
                    if not chave and self.modo == "galeria" and ev.pos[1] > CORPO_Y:
                        chave = "ant" if ev.pos[0] < W // 3 else "prox"
                elif ev.type == pygame.KEYDOWN:
                    mexeu = True
                    self.bip()
                    if ev.key in teclas_nav:
                        chave = self.tecla_navegacao(teclas_nav[ev.key])
                    elif pygame.K_1 <= ev.key <= pygame.K_9:
                        bs = self.botoes()
                        i = ev.key - pygame.K_1
                        if i < len(bs):
                            chave = bs[i].chave
                if chave:
                    break
            if not chave:
                for cod in self.placa.le():
                    mexeu = True
                    self.bip()
                    if cod in placa_nav:
                        chave = self.tecla_navegacao(placa_nav[cod])
                        if chave:
                            break
            agora = time.time()
            if mexeu:
                self.ultimo_uso = agora
            if chave:
                self.aperta(chave)
                pygame.time.wait(45)
                self.aciona(chave)
                pygame.event.clear()
                self.placa.le()
                self.ultimo_uso = time.time()
            elif self.modo == "galeria" and agora - self.gal_em > GALERIA_SEG:
                self.aciona("prox")
            elif DESCANSO_SEG > 0 and agora - self.ultimo_uso > DESCANSO_SEG and not self.confirma \
                    and self.modo != "relogio":
                self.roda_descanso()
                pygame.event.clear()
                self.placa.le()
                self.modo, self.foco, self.ultimo_uso = "inicio", None, time.time()
                self.c2_txt = c2_resumo()
                self.chave_base = None
            elif agora - self.ultimo_uso > 8 and agora - self.avioes_visto > 30 and not self.confirma:
                self.avioes_visto = agora             # confere 1x a cada 30 s se chegou leitura nova
                if self.avioes_velho()[1]:
                    self.prepara_avioes()
            elif aquecer and agora - self.ultimo_uso > 1.5 and not self.confirma:
                # monta de antemao (um item por quadro) telas e botoes apertados
                item = aquecer.pop(0)
                modo, self.modo = self.modo, item[0]
                pag, self.inicio_pag = self.inicio_pag, item[2] if item[0] == "inicio" else self.inicio_pag
                if item[1] == "tudo":
                    # tela completa do app (pista da F1, escudos, icones...): abrir depois fica instantaneo
                    if getattr(self, "_rascunho", None) is None:
                        self._rascunho = pygame.Surface((W, H))
                    pagina, foco, self.pagina, self.foco = self.pagina, self.foco, 0, None
                    try:
                        self.compoe(self._rascunho)
                    except Exception as ex:
                        print("aquecer %s: %s" % (item[0], ex), file=sys.stderr)
                    self.pagina, self.foco = pagina, foco
                else:
                    rascunho = self.monta_tela().copy()
                    if item[1]:
                        for b in self.botoes():
                            self.desenha_botao(rascunho, b, True)
                self.modo, self.inicio_pag = modo, pag
            elif not aquecer and self.modo == "inicio" and not self.confirma and agora - self.ultimo_uso > 60 \
                    and agora - getattr(self, "_aquecido_em", 0) > 600:
                # a cada 10 min parada: remonta os apps com os dados novos (F1, futebol, noticias...)
                self._aquecido_em = agora
                aquecer = [(m, "tudo", 0) for m in APPS_AQUECER]
            self.checa_aviso()
            self.desenha()
            # parada ha mais de 20 s: anima mais devagar para poupar a CPU (menos com aviso na tela)
            aq_vis = self.modo == "aquario"          # (a pagina 5 agora e Atalhos/Discord, nao o aquario)
            sp_vis = self.modo == "spotify" or (self.modo == "inicio" and self.inicio_pag == 1)
            relogio.tick(AQ_FPS if aq_vis and self.anima_ativa() else
                         SP_FPS if sp_vis and self.anima_ativa() and self.sp_estado().get("tocando") else
                         FPS if agora - self.ultimo_uso < 20 or self.aviso or getattr(self, "_pc_animando", False)
                         or self.anima_ativa()
                         else 5)


def main():
    saida = sys.argv[1] if len(sys.argv) > 1 else "/tmp/lsa-acao"
    try:
        Tela(saida).roda()
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
