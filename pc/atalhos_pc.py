# -*- coding: utf-8 -*-
"""Atalhos do PC e Discord para a tela do SangalliOS (usado pela spotify_ponte.pyw).

  estado()      -> dict com microfone, saida de audio, volume do PC e Discord
  acao(nome)    -> executa um atalho; devolve dict {"ok": bool, ...}

Acoes:
  mic             liga/desliga o microfone (o padrao do Windows: vale para Discord, jogos etc.)
  saida           troca a saida de audio padrao entre o headset e o monitor (TROCA_ENTRE)
  abrir_powershell  abre uma janela do PowerShell
  vol_mais/menos  volume geral do PC, de 5 em 5%       pc_mudo   muta/desmuta o PC
  print           Win+PrtSc (print salvo em Imagens\\Capturas de tela)
  area            Win+D (mostra a area de trabalho)      tarefas   Gerenciador de Tarefas
  bloquear        bloqueia o Windows
  abrir_<app>     abre discord | steam | chrome | epic | explorer
  dc_mudo         mudo do Discord (com discord_rpc.json configurado) ou microfone do Windows
  dc_surdo        ensurdecer do Discord (com discord_rpc.json) ou cala o Discord no mixer do Windows
  dc_conectar     deixa o Discord pedir a autorizacao de novo (janela no PC)
  dc_mais/menos   volume do Discord no mixer, de 10 em 10%

Sem conta de desenvolvedor do Discord: o que o Discord toca (vozes da call) e o nivel do
microfone vem dos medidores de audio do Windows (pycaw).
"""
import ctypes
import logging
import os
import re
import subprocess
import time

import comtypes
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume, IAudioMeterInformation
from pycaw.constants import CLSID_MMDeviceEnumerator, DEVICE_STATE, EDataFlow, ERole
from pycaw.api.mmdeviceapi import IMMDeviceEnumerator

from discord_rpc import DiscordRPC

RPC = DiscordRPC()                     # nomes da call e mudo/surdo do proprio Discord (se configurado)
user32 = ctypes.windll.user32
KEYEVENTF_KEYUP = 0x0002
VK = {"win": 0x5B, "ctrl": 0x11, "shift": 0x10, "esc": 0x1B, "prtsc": 0x2C, "d": 0x44}

MENU = [os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
        r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs"]
APPS = {"discord": "Discord", "steam": "Steam", "chrome": "Google Chrome", "epic": "Epic Games Launcher"}
# nomes curtos para a tela (o resto sai do nome do Windows)
# config.json (opcional, mesma pasta): "apelidos": [["G733", "Headset G733"], ...] e
# "troca_entre": ["G733", "PHL"] (pedaco do nome de cada saida, como aparece no Windows)
try:
    import json as _json
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json"), encoding="utf-8-sig") as _f:
        _CFG = _json.load(_f)
except (OSError, ValueError):
    _CFG = {}
APELIDOS = [tuple(a) for a in _CFG.get("apelidos", [("Realtek Digital", "Saída digital"), ("Realtek", "Caixas")])]
IGNORAR_SAIDA = ("Steam Streaming",)
# o botao "Saida de som" alterna so entre estas (ex.: headset e monitor); sem elas, usa todas
TROCA_ENTRE = tuple(_CFG.get("troca_entre", ()))
GENERICOS = ("alto-falantes", "speakers", "fones de ouvido", "headphones", "headset", "microfone", "microphone")


def _teclas(*nomes):
    """Aperta as teclas na ordem e solta ao contrario (atalho de teclado)."""
    for n in nomes:
        user32.keybd_event(VK[n], 0, 0, 0)
    time.sleep(0.05)
    for n in reversed(nomes):
        user32.keybd_event(VK[n], 0, KEYEVENTF_KEYUP, 0)


def _atalho_menu(nome):
    for pasta in MENU:
        for raiz, _dirs, arqs in os.walk(pasta):
            for a in arqs:
                if a.lower() == nome.lower() + ".lnk":
                    return os.path.join(raiz, a)
    return None


def nome_curto(nome):
    for chave, apelido in APELIDOS:
        if chave.lower() in nome.lower():
            return apelido
    m = re.match(r"^(.*?)\s*\((.*)\)\s*$", nome)
    if not m:
        return nome
    fora, dentro = m.group(1), m.group(2)
    if fora.lower() in GENERICOS:
        return re.sub(r"^\d+-\s*", "", dentro)
    return fora


# ---- aparelhos de audio -----------------------------------------------------------------------
def _enumerador():
    return comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, comtypes.CLSCTX_INPROC_SERVER)


def _padrao(fluxo, papel=ERole.eConsole.value):
    try:
        return _enumerador().GetDefaultAudioEndpoint(fluxo, papel)
    except comtypes.COMError:
        return None                        # nenhum aparelho desse tipo


def _volume(dev):
    return dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)


def _medidor(dev):
    return dev.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None).QueryInterface(IAudioMeterInformation)


def _nome(dev):
    return AudioUtilities.CreateDevice(dev).FriendlyName or "?"


def saidas():
    out = []
    for d in AudioUtilities.GetAllDevices(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value):
        nome = d.FriendlyName or ""
        if any(i.lower() in nome.lower() for i in IGNORAR_SAIDA):
            continue
        out.append((d.id, nome))
    return out


def _microfones():
    """Microfone padrao (console) e o de comunicacao, se for outro: o Discord pode usar qualquer um."""
    devs, vistos = [], set()
    for papel in (ERole.eConsole.value, ERole.eCommunications.value):
        d = _padrao(EDataFlow.eCapture.value, papel)
        if d is not None:
            i = d.GetId()
            if i not in vistos:
                vistos.add(i)
                devs.append(d)
    return devs


# ---- Discord no mixer do Windows --------------------------------------------------------------
def _sessoes_discord():
    out = []
    for s in AudioUtilities.GetAllSessions():
        try:
            if s.Process and s.Process.name().lower() == "discord.exe":
                out.append(s)
        except Exception:
            pass
    return out


def _discord_aberto():
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Discord.exe", "/NH"], capture_output=True,
                           text=True, timeout=3, creationflags=0x08000000)       # sem janela preta
        return "discord.exe" in r.stdout.lower()
    except Exception:
        return False


_dc_cache = {"t": 0, "aberto": False}


def estado_discord():
    agora = time.time()
    if agora - _dc_cache["t"] > 5:                   # tasklist custa ~100 ms: no maximo a cada 5 s
        _dc_cache.update(t=agora, aberto=_discord_aberto())
    sess = _sessoes_discord()
    d = {"aberto": _dc_cache["aberto"] or bool(sess), "som": bool(sess)}
    if sess:
        vols = [s.SimpleAudioVolume for s in sess]
        d["vol"] = int(round(vols[0].GetMasterVolume() * 100))
        d["surdo"] = all(bool(v.GetMute()) for v in vols)
        pico = 0.0
        for s in sess:
            try:
                pico = max(pico, s._ctl.QueryInterface(IAudioMeterInformation).GetPeakValue())
            except Exception:
                pass
        d["nivel"] = round(pico, 3)          # vozes da call (e sons do Discord)
    r = RPC.resumo()
    d["rpc"] = r["rpc"]
    if r["rpc"] == "ok":
        # conectado ao Discord: canal, pessoas e o mudo/surdo de verdade do Discord
        d.update(canal=r["canal"], pessoas=r["pessoas"], mudo=r["mudo"], surdo=r["surdo"])
        d["som"] = bool(r["canal"]) or d["som"]
    elif r.get("erro"):
        d["rpc_erro"] = r["erro"]
    return d


# ---- fotos de perfil do Discord (para a tela da placa) -----------------------------------------
_avatares = {}                     # (id, avatar, lado) -> bytes RGBA


def avatar_rgba(uid, av, lado):
    """Foto de perfil redonda (borda suave), lado x lado, RGBA cru. Sem foto: o avatar padrao do Discord."""
    import io
    import urllib.request
    from PIL import Image, ImageDraw
    if not re.fullmatch(r"\d{5,25}", uid or "") or (av and not re.fullmatch(r"(a_)?[0-9a-f]{32}", av)):
        raise ValueError("id ou avatar invalido")
    lado = max(16, min(128, int(lado)))
    k = (uid, av, lado)
    if k in _avatares:
        return _avatares[k]
    if av:
        url = "https://cdn.discordapp.com/avatars/%s/%s.png?size=128" % (uid, av)
    else:
        url = "https://cdn.discordapp.com/embed/avatars/%d.png" % ((int(uid) >> 22) % 6)
    req = urllib.request.Request(url, headers={"User-Agent": "SangalliOS-ponte (local, 1.0)"})
    img = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=8).read())).convert("RGBA")
    img = img.resize((lado, lado), Image.LANCZOS)
    mascara = Image.new("L", (lado * 4, lado * 4), 0)
    ImageDraw.Draw(mascara).ellipse((0, 0, lado * 4 - 1, lado * 4 - 1), fill=255)
    mascara = mascara.resize((lado, lado), Image.LANCZOS)
    alfa = Image.new("L", (lado, lado), 0)
    alfa.paste(img.getchannel("A"), (0, 0), mascara)
    img.putalpha(alfa)
    dados = img.tobytes()
    if len(_avatares) > 200:
        _avatares.clear()
    _avatares[k] = dados
    return dados


# ---- estado e acoes ---------------------------------------------------------------------------
def estado():
    out = {"ok": True}
    mics = _microfones()
    if mics:
        m = mics[0]
        try:
            nivel = _medidor(m).GetPeakValue()
        except Exception:
            nivel = 0.0
        out["mic"] = {"nome": nome_curto(_nome(m)), "mudo": bool(_volume(m).GetMute()), "nivel": round(nivel, 3)}
    else:
        out["mic"] = None
    spk = _padrao(EDataFlow.eRender.value)
    lista = saidas()
    if spk is not None:
        sid = spk.GetId()
        ev = _volume(spk)
        ids = [i for i, _n in lista]
        out["saida"] = {"nome": nome_curto(_nome(spk)), "idx": ids.index(sid) if sid in ids else -1,
                        "total": len(lista), "nomes": [nome_curto(n) for _i, n in lista]}
        out["vol"] = int(round(ev.GetMasterVolumeLevelScalar() * 100))
        out["pc_mudo"] = bool(ev.GetMute())
    out["discord"] = estado_discord()
    return out


def _muda_mic():
    mics = _microfones()
    if not mics:
        return {"ok": False, "erro": "sem microfone"}
    novo = 0 if _volume(mics[0]).GetMute() else 1
    for m in mics:
        _volume(m).SetMute(novo, None)
    return {"ok": True, "mudo": bool(novo)}


def _troca_saida():
    lista = saidas()
    preferidas = [(i, n) for i, n in lista if any(t.lower() in n.lower() for t in TROCA_ENTRE)]
    if len(preferidas) >= 2:
        lista = preferidas                 # headset <-> monitor
    if len(lista) < 2:
        return {"ok": False, "erro": "so uma saida"}
    spk = _padrao(EDataFlow.eRender.value)
    ids = [i for i, _n in lista]
    atual = ids.index(spk.GetId()) if spk is not None and spk.GetId() in ids else -1
    i, nome = lista[(atual + 1) % len(lista)]
    AudioUtilities.SetDefaultDevice(i, [ERole.eConsole, ERole.eMultimedia, ERole.eCommunications])
    return {"ok": True, "saida": nome_curto(nome)}


def _vol_pc(delta):
    spk = _padrao(EDataFlow.eRender.value)
    if spk is None:
        return {"ok": False}
    ev = _volume(spk)
    novo = min(1.0, max(0.0, round(ev.GetMasterVolumeLevelScalar() / 0.05) * 0.05 + delta))
    ev.SetMasterVolumeLevelScalar(novo, None)
    if novo > 0 and ev.GetMute():
        ev.SetMute(0, None)
    return {"ok": True, "vol": int(round(novo * 100))}


def _vol_discord(delta):
    sess = _sessoes_discord()
    if not sess:
        return {"ok": False, "erro": "Discord sem som aberto"}
    vols = [s.SimpleAudioVolume for s in sess]
    novo = min(1.0, max(0.0, round(vols[0].GetMasterVolume() / 0.1) * 0.1 + delta))
    for v in vols:
        v.SetMasterVolume(novo, None)
    return {"ok": True, "vol": int(round(novo * 100))}


def _surdo_discord():
    sess = _sessoes_discord()
    if not sess:
        return {"ok": False, "erro": "Discord sem som aberto"}
    vols = [s.SimpleAudioVolume for s in sess]
    novo = 0 if all(v.GetMute() for v in vols) else 1
    for v in vols:
        v.SetMute(novo, None)
    return {"ok": True, "surdo": bool(novo)}


def acao(nome):
    if nome == "mic":
        r = _muda_mic()
    elif nome == "saida":
        r = _troca_saida()
    elif nome in ("vol_mais", "vol_menos"):
        r = _vol_pc(0.05 if nome == "vol_mais" else -0.05)
    elif nome == "pc_mudo":
        spk = _padrao(EDataFlow.eRender.value)
        ev = _volume(spk)
        novo = 0 if ev.GetMute() else 1
        ev.SetMute(novo, None)
        r = {"ok": True, "pc_mudo": bool(novo)}
    elif nome == "print":
        _teclas("win", "prtsc")
        r = {"ok": True}
    elif nome == "area":
        _teclas("win", "d")
        r = {"ok": True}
    elif nome == "tarefas":
        _teclas("ctrl", "shift", "esc")
        r = {"ok": True}
    elif nome == "bloquear":
        r = {"ok": bool(user32.LockWorkStation())}
    elif nome == "abrir_explorer":
        subprocess.Popen(["explorer.exe"], creationflags=0x08000000)
        r = {"ok": True}
    elif nome == "abrir_powershell":        # janela nova do PowerShell, ja na pasta do usuario
        subprocess.Popen(["powershell.exe", "-NoExit"], cwd=os.path.expanduser("~"),
                         creationflags=0x00000010)                       # CREATE_NEW_CONSOLE
        r = {"ok": True}
    elif nome.startswith("abrir_") and nome[6:] in APPS:
        lnk = _atalho_menu(APPS[nome[6:]])
        if lnk:
            os.startfile(lnk)
        r = {"ok": bool(lnk)}
    elif nome == "dc_mudo":                 # mudo do Discord; sem conexao com o Discord: microfone do Windows
        r = {"ok": True, "via": "discord"} if RPC.pede("mudo") else _muda_mic()
    elif nome == "dc_surdo":                # ensurdecer do Discord; sem conexao: cala o Discord no mixer
        r = {"ok": True, "via": "discord"} if RPC.pede("surdo") else _surdo_discord()
    elif nome == "dc_conectar":
        r = {"ok": RPC.pede("conectar")}
    elif nome in ("dc_mais", "dc_menos"):
        r = _vol_discord(0.1 if nome == "dc_mais" else -0.1)
    else:
        r = {"ok": False, "erro": "acao desconhecida"}
    logging.info("atalho %s -> %s", nome, r)
    return r
