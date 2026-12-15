# -*- coding: utf-8 -*-
"""Ponte Spotify -> SangalliOS (a placa; IP dela em config.json).

Roda no PC, escondido (pythonw), e atende na porta 8765, so para a placa:
  GET  /estado            JSON com a musica atual do Spotify
  GET  /capa?lado=N       capa em RGB cru (N x N pixels, 3 bytes por pixel)
  POST /comando/<acao>    acao = tocar | proximo | anterior | vol_mais | vol_menos
                          (volume = so o Spotify, no mixer do Windows, de 5 em 5%)
                          | fps_zerar (zera minimo / media / maximo do FPS)
  GET  /pc                monitor do PC: processador, memoria, placa de video e FPS (monitor_pc.py)
  GET  /letra             letra da musica atual (LRCLIB, sincronizada quando tem), em cache
  GET  /nivel             fluxo de texto, 25 linhas/s: nivel do som do Spotify "0.53\n" (0 a 1,
                          ja com ganho automatico), para as barrinhas da tela. Dura ate a placa fechar.
  GET  /atalhos           microfone, saida de audio, volume do PC e Discord (atalhos_pc.py)
  POST /atalho/<acao>     atalhos do PC e Discord (lista em atalhos_pc.py)

Le o Spotify pelos controles de midia do Windows (nao precisa de Premium nem de conta
de desenvolvedor). Log em spotify_ponte.log, na mesma pasta.
"""
import asyncio
import datetime
import hashlib
import io
import json
import logging
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

# COM em modo MTA: o padrao do comtypes (STA, usado pelo pycaw) trava as chamadas
# assincronas do winsdk na mesma thread. Tem que vir antes de importar o pycaw/comtypes.
sys.coinit_flags = 0
import comtypes
from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
from PIL import Image
from winsdk.windows.media.control import \
    GlobalSystemMediaTransportControlsSessionManager as Gerenciador
from winsdk.windows.storage.streams import Buffer, DataReader, InputStreamOptions

PASTA = os.path.dirname(os.path.abspath(__file__))
# config.json (opcional, na mesma pasta; modelo em config.exemplo.json):
#   {"placa_ip": "192.168.0.215", "porta": 8765, ...}
try:
    with open(os.path.join(PASTA, "config.json"), encoding="utf-8-sig") as _f:
        CONFIG = json.load(_f)
except (OSError, ValueError):
    CONFIG = {}
PORTA = int(CONFIG.get("porta", 8765))
_placa = CONFIG.get("placa_ip", "")
PERMITIDOS = set([_placa] if isinstance(_placa, str) else _placa) | {"127.0.0.1"}   # so a placa (e o PC, para teste)
PERMITIDOS.discard("")
if not _placa:                                  # sem config: aceita qualquer IP da rede de casa
    PERMITIDOS = None
logging.basicConfig(filename=os.path.join(PASTA, "spotify_ponte.log"), level=logging.INFO,
                    format="%(asctime)s %(message)s")

sys.path.insert(0, PASTA)
from monitor_pc import MonitorPC
MONITOR = MonitorPC()
import atalhos_pc                               # GET /atalhos e POST /atalho/<acao> (apps Atalhos e Discord)

_capa = {"id": None, "png": None}               # ultima capa lida (bytes da imagem original)
PASSO_VOL = 0.05


def volumes_spotify():
    """Volume do Spotify no mixer do Windows (so o Spotify, nao o PC inteiro).
    O Spotify pode ter mais de uma sessao de audio: devolve todas."""
    out = []
    for s in AudioUtilities.GetAllSessions():
        try:
            if s.Process and s.Process.name().lower() == "spotify.exe":
                out.append(s.SimpleAudioVolume)
        except Exception:
            pass
    return out


def le_volume():
    try:
        vs = volumes_spotify()
        if not vs:
            return None, False              # Spotify ainda sem audio aberto (fechado ou nunca tocou)
        v = vs[0]
        return int(round(v.GetMasterVolume() * 100)), bool(v.GetMute())
    except Exception as ex:
        logging.info("volume falhou: %r", ex)
        return None, False


def muda_volume(delta):
    vs = volumes_spotify()
    if not vs:
        return None
    novo = min(1.0, max(0.0, round(vs[0].GetMasterVolume() / PASSO_VOL) * PASSO_VOL + delta))
    for v in vs:
        v.SetMasterVolume(novo, None)
        if novo > 0 and v.GetMute():
            v.SetMute(0, None)
    return int(round(novo * 100))


async def sessao_spotify():
    ger = await Gerenciador.request_async()
    for s in ger.get_sessions():
        if "spotify" in (s.source_app_user_model_id or "").lower():
            return s
    return None


async def le_miniatura(ref):
    fluxo = await ref.open_read_async()
    tam = fluxo.size
    buf = Buffer(tam)
    await fluxo.read_async(buf, tam, InputStreamOptions.READ_AHEAD)
    leitor = DataReader.from_buffer(buf)
    dados = bytearray(buf.length)
    leitor.read_bytes(dados)
    return bytes(dados)


def segundos(td):
    return td.total_seconds() if td else 0.0


async def estado():
    vol, mudo = le_volume()
    s = await sessao_spotify()
    if s is None:
        return {"aberto": False, "vol": vol, "mudo": mudo}
    props = await s.try_get_media_properties_async()
    info = s.get_playback_info()
    tl = s.get_timeline_properties()
    tocando = int(info.playback_status) == 4      # 4 = Playing, 5 = Paused
    pos, dur = segundos(tl.position), segundos(tl.end_time)
    if tocando and tl.last_updated_time:
        # o Spotify so atualiza a posicao de vez em quando: soma o tempo desde a ultima leitura
        agora = datetime.datetime.now(datetime.timezone.utc)
        pos += max(0.0, (agora - tl.last_updated_time).total_seconds())
    if dur:
        pos = min(pos, dur)
    titulo, artista, album = props.title or "", props.artist or "", props.album_title or ""
    cid = hashlib.md5(("%s|%s|%s" % (titulo, artista, album)).encode("utf-8")).hexdigest()[:12]
    _atual.update(id=cid, titulo=titulo, artista=artista, album=album, dur=dur)
    if _capa["id"] != cid:
        _capa["id"], _capa["png"] = cid, None
        if props.thumbnail:
            try:
                _capa["png"] = await le_miniatura(props.thumbnail)
            except Exception as ex:
                logging.info("capa falhou: %r", ex)
    return {"aberto": True, "id": cid, "titulo": titulo, "artista": artista, "album": album,
            "tocando": tocando, "pos": round(pos, 1), "dur": round(dur, 1),
            "capa": cid if _capa["png"] else None, "vol": vol, "mudo": mudo,
            "pode_ant": bool(info.controls.is_previous_enabled),
            "pode_prox": bool(info.controls.is_next_enabled)}


async def comando(acao):
    s = await sessao_spotify()
    if s is None:
        return False
    if acao == "tocar":
        return await s.try_toggle_play_pause_async()
    if acao == "proximo":
        return await s.try_skip_next_async()
    if acao == "anterior":
        return await s.try_skip_previous_async()
    return False


def capa_quadrada(lado):
    if not _capa["png"]:
        return None
    img = Image.open(io.BytesIO(_capa["png"])).convert("RGB")
    # miniatura do Windows as vezes vem com faixas: corta para o quadrado central
    w, h = img.size
    m = min(w, h)
    img = img.crop(((w - m) // 2, (h - m) // 2, (w + m) // 2, (h + m) // 2))
    return img.resize((lado, lado), Image.LANCZOS) if lado and m != lado else img


def capa_rgb(lado):
    img = capa_quadrada(lado)
    return img.tobytes() if img else None


# ---- letra (LRCLIB: gratis, sem conta) ----------------------------------------------------
_atual = {}                                      # musica atual (preenchido por estado())
LETRAS_ARQ = os.path.join(PASTA, "letras_cache.json")
_letras_trava = threading.Lock()
_buscando = set()
try:
    with open(LETRAS_ARQ, encoding="utf-8") as _f:
        _letras = json.load(_f)
except Exception:
    _letras = {}


def _lrclib(caminho, params):
    url = "https://lrclib.net/api/" + caminho + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "SangalliOS-ponte/1.0"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=10))
    except urllib.error.HTTPError as ex:
        if ex.code == 404:
            return None
        raise


def _limpa_titulo(t):
    """'Musica - Remastered 2011' / 'Musica (feat. X)' -> 'Musica'."""
    t = re.sub(r"\s+-\s+.*$", "", t)
    t = re.sub(r"\s*[\(\[](feat|ft|with|remaster|ao vivo|live)[^\)\]]*[\)\]]", "", t, flags=re.I)
    return t.strip()


def _le_lrc(txt):
    """Texto LRC -> [[segundos, linha], ...] em ordem."""
    out = []
    for linha in txt.splitlines():
        tempos = re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]", linha)
        texto = re.sub(r"\[[^\]]*\]", "", linha).strip()
        for m, s in tempos:
            out.append([round(int(m) * 60 + float(s), 2), texto])
    out.sort(key=lambda x: x[0])
    return out


def _busca_letra(info):
    artista = (info.get("artista") or "").split(",")[0].strip()
    titulo, dur = info.get("titulo") or "", info.get("dur") or 0
    achado = None
    for t in dict.fromkeys([titulo, _limpa_titulo(titulo)]):
        if not t:
            continue
        p = {"artist_name": artista, "track_name": t}
        if info.get("album"):
            p["album_name"] = info["album"]
        if dur:
            p["duration"] = int(round(dur))
        achado = _lrclib("get", p)
        if achado and (achado.get("syncedLyrics") or achado.get("plainLyrics")):
            break
        lista = _lrclib("search", {"artist_name": artista, "track_name": t}) or []
        # prefere sincronizada e com duracao parecida
        lista.sort(key=lambda d: (not d.get("syncedLyrics"),
                                  abs((d.get("duration") or 0) - dur) > 4 if dur else 0))
        achado = lista[0] if lista else None
        if achado and (achado.get("syncedLyrics") or achado.get("plainLyrics")):
            break
    if not achado:
        return {"sinc": False, "linhas": []}
    if achado.get("instrumental"):
        return {"sinc": False, "linhas": [], "instrumental": True}
    if achado.get("syncedLyrics"):
        return {"sinc": True, "linhas": _le_lrc(achado["syncedLyrics"])}
    return {"sinc": False, "linhas": [[None, l.strip()] for l in achado.get("plainLyrics", "").splitlines()]}


def _busca_em_fundo(info):
    cid = info["id"]
    try:
        r = _busca_letra(info)
        logging.info("letra %s - %s: %d linhas%s", info.get("artista"), info.get("titulo"),
                     len(r["linhas"]), " (sincronizada)" if r["sinc"] else "")
        with _letras_trava:
            _letras[cid] = r
            if len(_letras) > 400:
                for k in list(_letras)[:100]:
                    del _letras[k]
            with open(LETRAS_ARQ + ".tmp", "w", encoding="utf-8") as f:
                json.dump(_letras, f, ensure_ascii=False)
            os.replace(LETRAS_ARQ + ".tmp", LETRAS_ARQ)
    except Exception as ex:
        logging.info("letra falhou (%s): %r", info.get("titulo"), ex)
        with _letras_trava:
            _letras.setdefault(cid, {"sinc": False, "linhas": [], "erro": True, "_em": time.time()})
    finally:
        _buscando.discard(cid)


def letra_atual():
    info = dict(_atual)
    cid = info.get("id")
    if not cid or not info.get("titulo"):
        return {"id": cid, "estado": "sem", "linhas": []}
    with _letras_trava:
        r = _letras.get(cid)
        if r and r.get("erro") and time.time() - r.get("_em", 0) > 60:
            del _letras[cid]                     # falhou (internet?): tenta de novo depois de 1 min
            r = None
    if r is not None:
        return dict(r, id=cid, estado="ok" if r["linhas"] else "sem")
    if cid not in _buscando:
        _buscando.add(cid)
        threading.Thread(target=_busca_em_fundo, args=(info,), daemon=True).start()
    return {"id": cid, "estado": "buscando", "linhas": []}


# ---- nivel do som (barrinhas) ---------------------------------------------------------------
def medidores_spotify():
    out = []
    for s in AudioUtilities.GetAllSessions():
        try:
            if s.Process and s.Process.name().lower() == "spotify.exe":
                out.append(s._ctl.QueryInterface(IAudioMeterInformation))
        except Exception:
            pass
    return out


class Atende(BaseHTTPRequestHandler):
    timeout = 10                     # conexao parada nao segura a ponte para sempre

    def handle(self):
        # cada pedido roda numa thread propria (celular + placa ao mesmo tempo): COM em modo MTA nela
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        try:
            super().handle()
        finally:
            comtypes.CoUninitialize()

    def log_message(self, *a):
        pass

    def responde(self, codigo, corpo, tipo="application/json"):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def permitido(self):
        ip = self.client_address[0]
        if PERMITIDOS is None:                  # sem placa_ip no config.json: so rede local
            import ipaddress
            if ipaddress.ip_address(ip).is_private:
                return True
        elif ip in PERMITIDOS:
            return True
        self.responde(403, b'{"erro": "proibido"}')
        return False

    def do_GET(self):
        if not self.permitido():
            return
        u = urlparse(self.path)
        try:
            if u.path == "/nivel":
                return self.manda_nivel()
            if u.path == "/letra":
                self.responde(200, json.dumps(letra_atual(), ensure_ascii=False).encode("utf-8"))
            elif u.path == "/dc_avatar":         # foto de perfil do Discord, redonda, RGBA cru
                q = parse_qs(u.query)
                self.responde(200, atalhos_pc.avatar_rgba(q.get("id", [""])[0], q.get("av", [""])[0] or None,
                                                          q.get("lado", ["64"])[0]), "application/octet-stream")
            elif u.path == "/atalhos":
                self.responde(200, json.dumps(atalhos_pc.estado(), ensure_ascii=False).encode("utf-8"))
            elif u.path == "/pc":
                self.responde(200, json.dumps(MONITOR.estado()).encode("utf-8"))
            elif u.path == "/estado":
                self.responde(200, json.dumps(asyncio.run(estado())).encode("utf-8"))
            elif u.path == "/capa":
                lado = max(16, min(256, int(parse_qs(u.query).get("lado", ["120"])[0])))
                dados = capa_rgb(lado)
                if dados:
                    self.responde(200, dados, "application/octet-stream")
                else:
                    self.responde(404, b'{"erro": "sem capa"}')
            else:
                self.responde(404, b'{"erro": "?"}')
        except Exception as ex:
            logging.exception("GET %s", self.path)
            self.responde(500, json.dumps({"erro": repr(ex)}).encode("utf-8"))

    def manda_nivel(self):
        """Nivel do som do Spotify, 25x/s, ate a placa desligar (ou 10 min)."""
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        medidores, achou_em = [], 0
        media, desvio = None, 0.02
        inicio = time.time()
        fim = inicio + 600
        pico, prox = 0.0, time.time() + 0.04
        while time.time() < fim:
            agora = time.time()
            if agora - achou_em > 2:                 # o Spotify pode abrir outra sessao de audio
                medidores, achou_em = medidores_spotify(), agora
            p = 0.0
            for m in medidores:
                try:
                    p = max(p, m.GetPeakValue())
                except Exception:
                    achou_em = 0
            pico = max(pico, p)
            # ganho automatico: a media do momento fica em ~0,45 e a variacao abre para 0..1
            # (silencio = 0). O medidor do Windows ja vem suavizado, por isso o ganho alto.
            k = 0.04 if agora - inicio < 1.5 else 0.01
            media = p if media is None else media + (p - media) * k
            desvio += (abs(p - media) - desvio) * k
            if agora >= prox:
                n = 0.45 + (pico - media) / (2.5 * desvio + 0.005)
                n = max(0.0, min(1.0, n * min(1.0, media / 0.03)))
                try:
                    self.wfile.write(b"%.2f\n" % n)
                    self.wfile.flush()
                except OSError:
                    return
                pico, prox = 0.0, agora + 0.04
            time.sleep(0.01)

    def do_POST(self):
        if not self.permitido():
            return
        partes = urlparse(self.path).path.strip("/").split("/")
        if len(partes) == 2 and partes[0] == "atalho":
            try:
                r = atalhos_pc.acao(partes[1])
                return self.responde(200, json.dumps(r, ensure_ascii=False).encode("utf-8"))
            except Exception as ex:
                logging.exception("POST %s", self.path)
                return self.responde(500, json.dumps({"erro": repr(ex)}).encode("utf-8"))
        if len(partes) != 2 or partes[0] != "comando":
            return self.responde(404, b'{"erro": "?"}')
        try:
            if partes[1] == "fps_zerar":
                MONITOR.zerar_fps()
                return self.responde(200, b'{"ok": true}')
            if partes[1] in ("vol_mais", "vol_menos"):
                vol = muda_volume(PASSO_VOL if partes[1] == "vol_mais" else -PASSO_VOL)
                return self.responde(200, json.dumps({"ok": vol is not None, "vol": vol}).encode("utf-8"))
            ok = asyncio.run(comando(partes[1]))
            logging.info("comando %s -> %s", partes[1], ok)
            self.responde(200, json.dumps({"ok": bool(ok)}).encode("utf-8"))
        except Exception as ex:
            logging.exception("POST %s", self.path)
            self.responde(500, json.dumps({"erro": repr(ex)}).encode("utf-8"))


if __name__ == "__main__":
    logging.info("ponte do Spotify ouvindo na porta %d", PORTA)
    try:
        servidor = ThreadingHTTPServer(("0.0.0.0", PORTA), Atende)
        servidor.daemon_threads = True
        servidor.serve_forever()
    except Exception:
        logging.exception("ponte caiu")
        sys.exit(1)
