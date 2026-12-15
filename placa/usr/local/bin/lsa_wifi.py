# -*- coding: utf-8 -*-
"""Wi-Fi da Mini6410 para a tela do LSA: procurar redes, ver o status e conectar.

Python 2.7 (placa) e 3 (PC). Usa iwlist (busca completa em ~1,5 s mesmo
conectado) e wpa_cli (o wpa_supplicant e iniciado pelo /usr/local/sbin/wifi-sobe
com update_config=1, entao save_config grava as redes novas no .conf).
A senha nunca e gravada em texto: vai como PSK em hex (pbkdf2, igual ao
wpa_passphrase). Enquanto conecta, /tmp/wifi-conectando faz o netwatch esperar.
"""
from __future__ import division, print_function, unicode_literals

import binascii
import hashlib
import os
import re
import subprocess
import time

IFACE = "wlan0"
TRAVA = "/tmp/wifi-conectando"
DHCP_PID = "/run/dhclient.wlan0.pid"
DHCP_LEASES = "/var/lib/dhcp/dhclient.wlan0.leases"


def _roda(args, espera=True):
    try:
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = p.communicate()[0] if espera else b""
        return out.decode("utf-8", "replace").strip()
    except OSError:
        return ""


def wpa(*args):
    return _roda(["wpa_cli", "-i", IFACE] + list(args))


def _desescapa(s):
    """iwlist/wpa_cli mostram bytes fora do ASCII como \\xNN."""
    if "\\x" not in s:
        return s
    try:
        b = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)
        return b.encode("latin-1").decode("utf-8", "replace")
    except (UnicodeError, ValueError):
        return s


def _hex(txt):
    return binascii.hexlify(txt.encode("utf-8")).decode("ascii")


def le_busca(txt):
    """Lista de redes a partir da saida do iwlist: uma por nome (a de sinal mais forte)."""
    redes = {}
    for cel in re.split(r"\n\s*Cell \d+ - ", txt)[1:]:
        m = re.search(r'ESSID:"(.*)"', cel)
        nome = _desescapa(m.group(1)) if m else ""
        if not nome or nome == "<hidden>" or "\\x00" in nome:
            continue
        m = re.search(r"Signal level[=:](\d+)/100", cel)
        sinal = int(m.group(1)) if m else 0
        if not m:
            m = re.search(r"Quality[=:](\d+)/(\d+)", cel)
            if m:
                sinal = int(m.group(1)) * 100 // max(1, int(m.group(2)))
        m = re.search(r"Channel (\d+)", cel)
        canal = int(m.group(1)) if m else 0
        if "Encryption key:off" in cel:
            tipo = "aberta"
        elif "802.1x" in cel:
            tipo = "empresa"           # eduroam etc.: login + senha (nao suportado aqui)
        elif "IE: " in cel and ("WPA" in cel or "802.11i" in cel):
            tipo = "wpa"
        else:
            tipo = "wep"
        r = {"nome": nome, "sinal": sinal, "canal": canal, "tipo": tipo}
        if nome not in redes or sinal > redes[nome]["sinal"]:
            redes[nome] = r
    return sorted(redes.values(), key=lambda r: -r["sinal"])


def adaptador():
    return os.path.isdir("/sys/class/net/" + IFACE)


def prepara():
    """Carrega o driver e o wpa_supplicant se faltar (adaptador ligado depois do boot,
    ou nenhuma rede salva ainda). Devolve False se nao ha adaptador."""
    if not adaptador() or not _roda(["pgrep", "-x", "wpa_supplicant"]):
        _roda(["/usr/local/sbin/wifi-sobe", "preparar"])
    return adaptador()


def busca():
    """Redes ao alcance, ou None se nao ha adaptador Wi-Fi."""
    if not prepara():
        return None
    return le_busca(_roda(["iwlist", IFACE, "scan"]))


def status():
    """{'estado': 'COMPLETED'|..., 'rede': nome, 'ip': ...} (vazio se nao ha wpa_supplicant)."""
    d = {}
    for linha in wpa("status").splitlines():
        if "=" in linha:
            k, v = linha.split("=", 1)
            d[k] = v
    return {"estado": d.get("wpa_state", ""), "rede": _desescapa(d.get("ssid", "")),
            "ip": d.get("ip_address", "")}


def salvas():
    """{nome: id} das redes gravadas no wpa_supplicant."""
    out = {}
    for linha in wpa("list_networks").splitlines()[1:]:
        p = linha.split("\t")
        if len(p) >= 2 and p[0].isdigit():
            out[_desescapa(p[1])] = p[0]
    return out


def _psk(nome, senha):
    return binascii.hexlify(hashlib.pbkdf2_hmac("sha1", senha.encode("utf-8"), nome.encode("utf-8"),
                                                4096, 32)).decode("ascii")


def _espera_conectar(nome, seg):
    fim = time.time() + seg
    while time.time() < fim:
        s = status()
        if s["estado"] == "COMPLETED" and s["rede"] == nome:
            return True
        time.sleep(1)
    return False


def _refaz_dhcp():
    """Novo IP na rede nova (o dhclient do ifup continua com a concessao da antiga)."""
    try:
        with open(DHCP_PID) as f:
            os.kill(int(f.read().strip()), 15)
    except (IOError, OSError, ValueError):
        pass
    _roda(["pkill", "-f", "dhclient.*" + IFACE])
    time.sleep(1)
    _roda(["timeout", "40", "dhclient", "-1", "-pf", DHCP_PID, "-lf", DHCP_LEASES, IFACE])
    for _ in range(10):
        ip = status()["ip"]
        if ip:
            return ip
        time.sleep(1)
    return ""


def conecta(nome, senha=None, tipo="wpa", avisa=None):
    """Conecta na rede. senha None = usar a rede ja salva (ou aberta).
    Devolve (ok, mensagem). Se nao conectar, volta para as redes de antes."""
    avisa = avisa or (lambda m: None)
    if not prepara():
        return False, "Adaptador Wi-Fi não encontrado"
    open(TRAVA, "w").close()
    try:
        antes = salvas()
        novo = None
        if senha is None and nome in antes:
            rid = antes[nome]
        else:
            rid = novo = wpa("add_network").splitlines()[-1].strip()
            if not rid.isdigit():
                return False, "Erro no wpa_supplicant"
            wpa("set_network", rid, "ssid", _hex(nome))
            if tipo == "aberta":
                wpa("set_network", rid, "key_mgmt", "NONE")
            elif tipo == "wep":
                wpa("set_network", rid, "key_mgmt", "NONE")
                wpa("set_network", rid, "wep_key0", '"%s"' % senha)
                wpa("set_network", rid, "wep_tx_keyidx", "0")
            else:
                wpa("set_network", rid, "psk", _psk(nome, senha))
        avisa("Conectando em %s..." % nome)
        wpa("select_network", rid)
        if not _espera_conectar(nome, 30):
            if novo is not None:
                wpa("remove_network", novo)
            wpa("enable_network", "all")
            wpa("reassociate")
            if tipo in ("wpa", "wep") and senha is not None:
                return False, "Não conectou em %s. Senha errada?" % nome
            return False, "Não conectou em %s." % nome
        if novo is not None and nome in antes and antes[nome] != novo:
            wpa("remove_network", antes[nome])  # senha nova para rede ja salva: fica so a nova
        wpa("enable_network", "all")          # as outras salvas continuam valendo (casa, lab...)
        wpa("save_config")
        avisa("Conectado. Pedindo IP...")
        ip = _refaz_dhcp()
        if not ip:
            return False, "Conectou em %s, mas não recebeu IP" % nome
        return True, "Conectado em %s · %s" % (nome, ip)
    finally:
        try:
            os.remove(TRAVA)
        except OSError:
            pass


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "busca":
        for r in busca():
            print("%3d%%  ch%-2d  %-7s  %s" % (r["sinal"], r["canal"], r["tipo"], r["nome"]))
    else:
        print(status())
        print(salvas())
