# -*- coding: utf-8 -*-
"""Gera icones.pak para a placa: icones prontos (Material Icons Round, do Google, e Simple Icons para logos)
rasterizados em mascara de 128 px, mais o icone original do app Discord (colorido).

Uso:  python gera_pacote.py   ->  icones.pak (+ icones-folha.png para conferir)
Na placa: /usr/local/share/lsa/icones.pak (lido pelo lsa.py; nome do icone -> mascara, pintada na cor pedida).

Formato (zlib): repetido { nome 16 bytes, largura H, altura H, canais B, dados }  (canais 1 = alfa, 4 = RGBA)
"""
import os, struct, zlib
from PIL import Image, ImageDraw, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
FONTES = os.path.join(AQUI, "fontes")
LADO = 128

def cps_material():
    d = {}
    for l in open(os.path.join(FONTES, "MaterialIconsRound-Regular.codepoints")):
        n, c = l.split()
        d[n] = int(c, 16)
    return d

MAT = cps_material()
# nome no lsa.py -> ("m", nome material) ou ("s", codigo simple icons, escala)
ICONES = {
    "mic_cheio": ("m", "mic"), "mic_cheio_off": ("m", "mic_off"),
    "mic": ("m", "mic_none"), "mic_off": ("m", "mic_off"),
    "fone_cheio": ("m", "headphones"), "fone_cheio_off": ("m", "headset_off"),
    "fone": ("m", "headphones"), "fone_off": ("m", "headset_off"),
    "caixa_som": ("m", "speaker"), "alto_falante": ("m", "volume_up"),
    "pc": ("m", "desktop_windows"), "tela": ("m", "tv"),
    "captura": ("m", "screenshot_monitor"), "cadeado": ("m", "lock"),
    "minimizar": ("m", "close_fullscreen"), "tarefas": ("m", "monitor_heart"),
    "terminal": ("m", "terminal"), "seta_voltar": ("m", "arrow_back_ios_new"),
    "vol_menos": ("m", "remove"), "vol_mais": ("m", "add"),
    "controle": ("s", 0xF533, 0.80),     # logo da Steam
    "discord": ("s", 0xED0F, 0.84),      # logo do Discord (Clyde)
}

f_mat = ImageFont.truetype(os.path.join(FONTES, "MaterialIconsRound-Regular.otf"), LADO)
f_si = {}

def mascara(spec):
    im = Image.new("L", (LADO * 2, LADO * 2), 0)
    dr = ImageDraw.Draw(im)
    if spec[0] == "m":
        dr.text((LADO, LADO), chr(MAT[spec[1]]), font=ImageFont.truetype(
            os.path.join(FONTES, "MaterialIconsRound-Regular.otf"), LADO * 2 * 1), fill=255, anchor="mm")
        # a fonte Material ja tem a margem do desenho (grade 24 com folga): usa a caixa inteira do em
        im = im.resize((LADO, LADO), Image.LANCZOS)
    else:
        esc = spec[2]
        tam = int(LADO * 2 * esc)
        f = ImageFont.truetype(os.path.join(FONTES, "SimpleIcons.ttf"), tam)
        g = Image.new("L", (LADO * 4, LADO * 4), 0)
        ImageDraw.Draw(g).text((0, 0), chr(spec[1]), font=f, fill=255)
        g = g.crop(g.getbbox())                       # logo centralizado no quadrado
        im.paste(g, ((LADO * 2 - g.width) // 2, (LADO * 2 - g.height) // 2))
        im = im.resize((LADO, LADO), Image.LANCZOS)
    return im

def main():
    partes, folha = [], Image.new("RGBA", (LADO * 6, LADO * 4), (27, 34, 44, 255))
    for i, nome in enumerate(sorted(ICONES)):
        m = mascara(ICONES[nome])
        partes.append(struct.pack(">16sHHB", nome.encode(), LADO, LADO, 1) + m.tobytes())
        x, y = (i % 6) * LADO, (i // 6) * LADO
        folha.paste((240, 244, 248, 255), (x, y, x + LADO, y + LADO), m)
    # icone original do app Discord (do Discord instalado), colorido
    import glob
    candidatos = (glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Discord\app.ico")) +
                  glob.glob(r"C:\ProgramData\*\Discord\app.ico"))
    if not candidatos:
        raise SystemExit("Discord nao encontrado (app.ico): instale o Discord no PC")
    ico = Image.open(candidatos[0])
    ico.size = max(ico.info["sizes"])
    app = ico.convert("RGBA").resize((LADO, LADO), Image.LANCZOS)
    partes.append(struct.pack(">16sHHB", b"discord_app", LADO, LADO, 4) + app.tobytes())
    folha.alpha_composite(app, (LADO * 4, LADO * 3))
    open(os.path.join(AQUI, "icones.pak"), "wb").write(zlib.compress(b"".join(partes), 9))
    folha.save(os.path.join(AQUI, "icones-folha.png"))
    print(len(partes), "icones")

if __name__ == "__main__":
    main()
