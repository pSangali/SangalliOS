# -*- coding: utf-8 -*-
"""Conversa com o Discord do PC pelo canal local (RPC, pipe \\\\.\\pipe\\discord-ipc-N).

Precisa de um aplicativo seu no portal de desenvolvedores do Discord (gratis):
  discord_rpc.json  {"client_id": "...", "client_secret": "..."}   (criado a mao, fica so no PC)
  discord_token.json                                               (criado aqui depois de autorizar)

Na primeira vez o Discord abre uma janela pedindo para autorizar; depois o token e renovado sozinho.
Da para a tela: canal de voz atual, quem esta na call, quem esta falando, e o mudo/ensurdecer do
proprio Discord (SET_VOICE_SETTINGS).

Tudo roda numa thread so: o pipe do Windows aberto sem "overlapped" trava se uma thread le enquanto
outra escreve, entao a leitura e feita com PeekNamedPipe (so le o que ja chegou).
"""
import ctypes
import json
import logging
import msvcrt
import os
import queue
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from ctypes import wintypes

PASTA = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(PASTA, "discord_rpc.json")
TOKEN = os.path.join(PASTA, "discord_token.json")
ESCOPOS = ["rpc", "rpc.voice.read", "rpc.voice.write"]
REDIRECT = "http://localhost"
API = "https://discord.com/api/v10/oauth2/token"
UA = "SangalliOS-ponte (local, 1.0)"

k32 = ctypes.windll.kernel32
k32.PeekNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                              ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
k32.PeekNamedPipe.restype = wintypes.BOOL


class Caiu(Exception):
    pass


def _le_json(arq):
    try:
        with open(arq, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _grava_json(arq, d):
    with open(arq + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(arq + ".tmp", arq)


def limpa(txt):
    """Deixa so o que a fonte da placa (Inter) desenha: letras 'estilizadas' (𝐀𝐁𝐂, ｆｕｌｌ) viram
    letras normais (NFKC); emojis, simbolos e caracteres de juncao saem."""
    import unicodedata
    out = []
    for c in unicodedata.normalize("NFKC", txt or ""):
        o = ord(c)
        if o > 0xFFFF or 0x2190 <= o <= 0x2BFF or o in (0x200D, 0xFE0F, 0xFE0E, 0x20E3):
            continue
        if unicodedata.category(c) in ("So", "Cs", "Co", "Cn", "Cf"):
            continue
        out.append(c)
    return " ".join("".join(out).split())


def _nome(vs):
    u = vs.get("user") or {}
    for n in (vs.get("nick"), u.get("global_name"), u.get("username")):
        n = limpa(n)
        if n:
            return n
    return "?"


class DiscordRPC(object):
    def __init__(self):
        self.f = None
        self.h = None
        self.fila = queue.Queue()          # pedidos da tela (mudo, surdo, conectar)
        self.pend = []                     # trabalho pedido pelos eventos (recarregar canal)
        self.st = "sem_config"             # sem_config | desconectado | autorizar | aguardando | ok
        self.erro = None
        self.pode_pedir = True             # pode abrir a janela de autorizacao do Discord
        self.meu_id = None
        self.canal = None                  # {"id", "nome"}
        self.pessoas = {}                  # user_id -> {"nome", "falando", "mudo", "surdo", "ordem"}
        self.eu = {"mudo": False, "surdo": False}
        self.trava = threading.Lock()
        threading.Thread(target=self._laco, daemon=True, name="discord-rpc").start()

    # ---- para a ponte ---------------------------------------------------------------------------
    def resumo(self):
        with self.trava:
            pessoas = sorted(self.pessoas.items(), key=lambda kv: kv[1]["ordem"])
            return {"rpc": self.st, "erro": self.erro,
                    "canal": self.canal["nome"] if self.canal else None,
                    "pessoas": [dict(id=uid, avatar=p.get("avatar"), nome=p["nome"], falando=p["falando"],
                                     mudo=p["mudo"], surdo=p["surdo"], eu=uid == self.meu_id)
                                for uid, p in pessoas],
                    "mudo": self.eu["mudo"], "surdo": self.eu["surdo"]}

    def pede(self, oque):
        """oque: 'mudo' | 'surdo' (inverte) | 'conectar' (deixa abrir a autorizacao de novo)."""
        if oque == "conectar":
            self.pode_pedir = True
            self.erro = None
            return True
        if self.st != "ok":
            return False
        with self.trava:                   # mostra na hora; o evento do Discord confirma depois
            self.eu[oque] = not self.eu[oque]
            valor = self.eu[oque]
            if oque == "surdo" and valor:
                self.eu["mudo"] = True     # ensurdecer tambem muta (igual ao Discord)
        self.fila.put({"mute": valor} if oque == "mudo" else {"deaf": valor})
        return True

    # ---- pipe -----------------------------------------------------------------------------------
    def _abre(self):
        for i in range(10):
            try:
                self.f = open(r"\\.\pipe\discord-ipc-%d" % i, "r+b", buffering=0)
                self.h = msvcrt.get_osfhandle(self.f.fileno())
                return True
            except OSError:
                continue
        return False

    def _fecha(self):
        try:
            if self.f:
                self.f.close()
        except Exception:
            pass
        self.f = self.h = None
        with self.trava:
            self.canal, self.pessoas = None, {}

    def _manda(self, op, d):
        corpo = json.dumps(d).encode("utf-8")
        try:
            self.f.write(struct.pack("<II", op, len(corpo)) + corpo)
        except OSError as ex:
            raise Caiu(repr(ex))

    def _disponivel(self):
        n = wintypes.DWORD(0)
        if not k32.PeekNamedPipe(self.h, None, 0, None, ctypes.byref(n), None):
            raise Caiu("pipe fechou")
        return n.value

    def _le_exato(self, n):
        buf = b""
        while len(buf) < n:
            parte = self.f.read(n - len(buf))
            if not parte:
                raise Caiu("pipe fechou")
            buf += parte
        return buf

    def _le_quadro(self, espera):
        """Le um quadro se chegar em ate 'espera' segundos; None se nao chegou nada."""
        fim = time.time() + espera
        while self._disponivel() < 8:
            if time.time() >= fim:
                return None
            time.sleep(0.01)
        op, n = struct.unpack("<II", self._le_exato(8))
        d = json.loads(self._le_exato(n).decode("utf-8")) if n else {}
        if op == 2:                        # CLOSE
            raise Caiu("Discord fechou a conexao: %s" % d.get("message"))
        if op == 3:                        # PING
            self._manda(4, d)
            return {}
        return d

    def _cmd(self, cmd, args=None, evt=None, espera=10):
        nonce = str(uuid.uuid4())
        d = {"cmd": cmd, "args": args or {}, "nonce": nonce}
        if evt:
            d["evt"] = evt
        self._manda(1, d)
        fim = time.time() + espera
        while time.time() < fim:
            r = self._le_quadro(min(0.5, max(0.01, fim - time.time())))
            if not r:
                continue
            if r.get("nonce") == nonce:
                if r.get("evt") == "ERROR":
                    raise RuntimeError("%s: %s" % (cmd, (r.get("data") or {}).get("message")))
                return r.get("data") or {}
            self._evento(r)
        raise RuntimeError("%s: sem resposta" % cmd)

    # ---- token ----------------------------------------------------------------------------------
    def _token_http(self, cfg, extra):
        dados = dict(client_id=cfg["client_id"], client_secret=cfg["client_secret"], **extra)
        req = urllib.request.Request(API, data=urllib.parse.urlencode(dados).encode(),
                                     headers={"User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded"})
        try:
            r = json.load(urllib.request.urlopen(req, timeout=15))
        except urllib.error.HTTPError as ex:
            raise RuntimeError("token: HTTP %d %s" % (ex.code, ex.read()[:200]))
        r["expira"] = time.time() + int(r.get("expires_in", 604800)) - 3600
        _grava_json(TOKEN, r)
        return r

    def _autoriza(self, cfg):
        """Abre a janela 'Autorizar' no Discord e troca o codigo por um token."""
        self.st = "aguardando"
        logging.info("discord: pedindo autorizacao (janela no Discord)")
        try:
            d = self._cmd("AUTHORIZE", {"client_id": cfg["client_id"], "scopes": ESCOPOS}, espera=120)
        except RuntimeError:
            self.pode_pedir = False        # recusou ou nao respondeu: so pede de novo pelo botao
            raise
        code = d["code"]
        try:
            return self._token_http(cfg, {"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT})
        except RuntimeError as ex:
            if "redirect" not in str(ex).lower():
                raise
            return self._token_http(cfg, {"grant_type": "authorization_code", "code": code})

    def _autentica(self, cfg):
        tok = _le_json(TOKEN)
        if tok and tok.get("expira", 0) < time.time() and tok.get("refresh_token"):
            try:
                tok = self._token_http(cfg, {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
            except Exception as ex:
                logging.info("discord: renovar token falhou: %r", ex)
                tok = None
        if not tok:
            if not self.pode_pedir:
                self.st = "autorizar"
                return False
            tok = self._autoriza(cfg)
        try:
            self._cmd("AUTHENTICATE", {"access_token": tok["access_token"]})
        except RuntimeError as ex:
            logging.info("discord: token recusado (%s), apagando", ex)
            try:
                os.remove(TOKEN)
            except OSError:
                pass
            raise
        return True

    # ---- canal de voz ---------------------------------------------------------------------------
    def _assina_canal(self, cid, liga):
        for evt in ("SPEAKING_START", "SPEAKING_STOP", "VOICE_STATE_CREATE", "VOICE_STATE_UPDATE",
                    "VOICE_STATE_DELETE"):
            try:
                self._cmd("SUBSCRIBE" if liga else "UNSUBSCRIBE", {"channel_id": cid}, evt=evt)
            except RuntimeError as ex:
                logging.info("discord: %s %s: %s", "assinar" if liga else "desassinar", evt, ex)

    def _poe_pessoa(self, vs, ordem=None):
        u = vs.get("user") or {}
        uid = u.get("id")
        if not uid:
            return
        v = vs.get("voice_state") or {}
        antigo = self.pessoas.get(uid) or {}
        self.pessoas[uid] = {"nome": _nome(vs), "falando": antigo.get("falando", False), "avatar": u.get("avatar"),
                             "mudo": bool(v.get("mute") or v.get("self_mute")),
                             "surdo": bool(v.get("deaf") or v.get("self_deaf")),
                             "ordem": antigo.get("ordem", ordem if ordem is not None else time.time())}

    def _carrega_canal(self, cid=None):
        if cid is None:
            d = self._cmd("GET_SELECTED_VOICE_CHANNEL")
        else:
            d = self._cmd("GET_CHANNEL", {"channel_id": cid})
        antigo = self.canal["id"] if self.canal else None
        novo = d.get("id") if d else None
        if antigo and antigo != novo:
            self._assina_canal(antigo, False)
        with self.trava:
            self.pessoas = {}
            if not novo:
                self.canal = None
            else:
                self.canal = {"id": novo, "nome": limpa(d.get("name")) or "canal de voz"}
                for i, vs in enumerate(d.get("voice_states") or []):
                    self._poe_pessoa(vs, i)
        if novo and novo != antigo:
            self._assina_canal(novo, True)
        logging.info("discord: canal %s, %d pessoas", self.canal and self.canal["nome"], len(self.pessoas))

    def _evento(self, r):
        evt, d = r.get("evt"), r.get("data") or {}
        if r.get("cmd") != "DISPATCH" or not evt:
            return
        with self.trava:
            if evt == "READY":
                self.meu_id = ((d.get("user") or {}).get("id"))
            elif evt in ("SPEAKING_START", "SPEAKING_STOP"):
                p = self.pessoas.get(str(d.get("user_id")))
                if p:
                    p["falando"] = evt == "SPEAKING_START"
            elif evt in ("VOICE_STATE_CREATE", "VOICE_STATE_UPDATE"):
                self._poe_pessoa(d)
            elif evt == "VOICE_STATE_DELETE":
                self.pessoas.pop((d.get("user") or {}).get("id"), None)
            elif evt == "VOICE_SETTINGS_UPDATE":
                self.eu = {"mudo": bool(d.get("mute")), "surdo": bool(d.get("deaf"))}
        if evt == "VOICE_CHANNEL_SELECT":
            self.pend.append(("canal", d.get("channel_id")))

    # ---- laco -----------------------------------------------------------------------------------
    def _sessao(self, cfg):
        if not self._abre():
            self.st = "desconectado"
            return
        try:
            self._manda(0, {"v": 1, "client_id": cfg["client_id"]})
            r = None
            fim = time.time() + 10
            while time.time() < fim and not (r and r.get("evt") == "READY"):
                r = self._le_quadro(1)
                if r:
                    self._evento(r)
            if not self.meu_id:
                raise Caiu("Discord nao respondeu ao aperto de mao")
            if not self._autentica(cfg):
                return                                   # espera o botao "Conectar" da tela
            self._cmd("SUBSCRIBE", evt="VOICE_CHANNEL_SELECT")
            self._cmd("SUBSCRIBE", evt="VOICE_SETTINGS_UPDATE")
            v = self._cmd("GET_VOICE_SETTINGS")
            with self.trava:
                self.eu = {"mudo": bool(v.get("mute")), "surdo": bool(v.get("deaf"))}
            self._carrega_canal()
            self.st, self.erro = "ok", None
            logging.info("discord: conectado")
            while True:
                while self.pend:
                    oque, arg = self.pend.pop(0)
                    if oque == "canal":
                        self._carrega_canal(arg) if arg else self._carrega_canal()
                try:
                    pedido = self.fila.get_nowait()
                    self._cmd("SET_VOICE_SETTINGS", pedido)
                except queue.Empty:
                    pass
                r = self._le_quadro(0.1)
                if r:
                    self._evento(r)
        finally:
            self._fecha()

    def _laco(self):
        while True:
            cfg = _le_json(CONFIG)
            if not cfg or not cfg.get("client_id") or not cfg.get("client_secret"):
                self.st = "sem_config"
                time.sleep(5)
                continue
            try:
                self._sessao(cfg)
            except Exception as ex:
                self.erro = str(ex)[:120]
                logging.info("discord: %s", ex)
            if self.st == "ok" or self.st == "aguardando":
                self.st = "desconectado"
            time.sleep(5 if self.st != "autorizar" else 2)
