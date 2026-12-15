# -*- coding: utf-8 -*-
"""Monitor do PC para a placa SangalliOS (usado pela spotify_ponte.pyw).

Uma thread le a cada 1 s: uso do processador (total e por nucleo), memoria, placa de video
NVIDIA (uso, VRAM, temperatura, consumo, clock, ventoinha) e o FPS do jogo aberto, lido do
RivaTuner Statistics Server (RTSS). Guarda minimo / media / maximo do FPS por jogo e o
historico do ultimo minuto. A ponte so devolve o ultimo retrato (estado()).
"""
import collections
import ctypes
import ctypes.wintypes as wt
import logging
import os
import struct
import threading
import time

import psutil

try:
    import pynvml
except ImportError:                      # sem NVIDIA: o resto continua funcionando
    pynvml = None

HIST = 60                                # pontos do grafico de FPS (1 por segundo)

# ---- RTSS (memoria compartilhada "RTSSSharedMemoryV2", so leitura)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.OpenFileMappingW.restype = wt.HANDLE
_k32.OpenFileMappingW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
_k32.MapViewOfFile.restype = ctypes.c_void_p
_k32.MapViewOfFile.argtypes = [wt.HANDLE, wt.DWORD, wt.DWORD, wt.DWORD, ctypes.c_size_t]
_k32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
_k32.CloseHandle.argtypes = [wt.HANDLE]
_k32.GetTickCount.restype = wt.DWORD
FILE_MAP_READ = 0x0004
RTSS_ASSINATURA = 0x52545353             # 'RTSS'


def le_rtss():
    """Lista [(pid, nome, fps, frametime_ms, t1)] dos programas que o RTSS esta medindo.
    Devolve None se o RTSS nao estiver aberto. Abre a memoria existente (OpenFileMapping):
    nunca a cria, para nao atrapalhar o RTSS se ele abrir depois."""
    h = _k32.OpenFileMappingW(FILE_MAP_READ, False, "RTSSSharedMemoryV2")
    if not h:
        return None
    try:
        p = _k32.MapViewOfFile(h, FILE_MAP_READ, 0, 0, 0)
        if not p:
            return None
        try:
            cab = ctypes.string_at(p, 36)
            assin, versao, tam_ent, ini_arr, n_arr = struct.unpack_from("<5I", cab)
            if assin != RTSS_ASSINATURA or not tam_ent or n_arr > 512:
                return []
            out = []
            for i in range(n_arr):
                base = p + ini_arr + i * tam_ent
                pid = struct.unpack("<I", ctypes.string_at(base, 4))[0]
                if not pid:
                    continue
                dados = ctypes.string_at(base, 4 + 260 + 4 * 5)
                nome = dados[4:264].split(b"\0", 1)[0].decode("mbcs", "replace")
                _flags, t0, t1, quadros, ft = struct.unpack_from("<5I", dados, 264)
                if t1 > t0 and quadros:
                    out.append((pid, nome, 1000.0 * quadros / (t1 - t0), ft / 1000.0, t1))
            return out
        finally:
            _k32.UnmapViewOfFile(p)
    finally:
        _k32.CloseHandle(h)


MAHM_ASSINATURAS = (0x4D41484D, 0x4D48414D)   # 'MAHM' (MSI Afterburner)
MAHM_ENTRADA_MIN = 1324                        # 5 textos de 260 + 3 floats + 3 DWORDs


def le_afterburner():
    """{nome do sensor: valor} do MSI Afterburner (memoria "MAHMSharedMemory", so leitura).
    None se ele estiver fechado. E dele que vem a temperatura do processador: o Windows nao
    deixa um programa comum ler os sensores da CPU, e o Afterburner tem driver para isso."""
    h = _k32.OpenFileMappingW(FILE_MAP_READ, False, "MAHMSharedMemory")
    if not h:
        return None
    try:
        p = _k32.MapViewOfFile(h, FILE_MAP_READ, 0, 0, 0)
        if not p:
            return None
        try:
            assin, _versao, tam_cab, n, tam_ent = struct.unpack("<5I", ctypes.string_at(p, 20))
            if assin not in MAHM_ASSINATURAS or n > 1024 or tam_ent < MAHM_ENTRADA_MIN:
                return {}
            out = {}
            for i in range(n):
                b = ctypes.string_at(p + tam_cab + i * tam_ent, MAHM_ENTRADA_MIN)
                nome = b[:260].split(b"\0", 1)[0].decode("mbcs", "replace")
                val = struct.unpack_from("<f", b, 1300)[0]
                if nome and nome not in out and val == val and abs(val) < 1e6:   # sem NaN / FLT_MAX
                    out[nome] = val
            return out
        finally:
            _k32.UnmapViewOfFile(p)
    finally:
        _k32.CloseHandle(h)


def sensores_cpu(ab):
    """Temperatura (pacote e nucleo mais quente), clock e consumo da CPU a partir do Afterburner."""
    if not ab:
        return {}
    import re
    out = {}
    nuc_t = [v for k, v in ab.items() if re.match(r"CPU\d+ temperature$", k)]
    t = ab.get("CPU temperature")
    if t is None and nuc_t:
        t = max(nuc_t)
    if t is not None:
        out["temp"] = int(round(t))
    if nuc_t:
        out["temp_max"] = int(round(max(nuc_t)))
    clk = ab.get("CPU clock")
    if clk is None:
        nuc_c = [v for k, v in ab.items() if re.match(r"CPU\d+ clock$", k)]
        clk = max(nuc_c) if nuc_c else None
    if clk:
        out["mhz"] = int(round(clk))
    if ab.get("CPU power") is not None:
        out["watts"] = int(round(ab["CPU power"]))
    return out


def nome_cpu():
    """Nome curto do processador (ex.: "i7-14700KF"), lido do registro do Windows."""
    import re
    import winreg
    try:
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
        n = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
    except OSError:
        return ""
    m = re.search(r"\b(i[3579]-\w+|Core Ultra \d+ \w+|Ryzen \d+ \w+)", n)
    return m.group(1) if m else re.sub(r"\((R|TM)\)|CPU|Processor|@.*", "", n).strip()


class MonitorPC(object):
    def __init__(self):
        self.trava = threading.Lock()
        self.cpu_nome = nome_cpu()
        self.retrato = {"ok": False}
        self.gpu = None
        self.gpu_nome = ""
        self.fps_jogo = None                 # (pid, nome) do jogo medido agora
        self.zerar_fps()
        psutil.cpu_percent(percpu=True)      # primeira leitura so prepara a medida
        if pynvml:
            try:
                pynvml.nvmlInit()
                self.gpu = pynvml.nvmlDeviceGetHandleByIndex(0)
                n = pynvml.nvmlDeviceGetName(self.gpu)
                self.gpu_nome = (n.decode() if isinstance(n, bytes) else n).replace("NVIDIA GeForce ", "")
            except Exception as ex:
                logging.info("NVML indisponivel: %r", ex)
                self.gpu = None
        t = threading.Thread(target=self._laco, daemon=True)
        t.start()

    def zerar_fps(self):
        with getattr(self, "trava", threading.Lock()):
            self.fps_min = self.fps_max = None
            self.fps_soma = 0.0
            self.fps_n = 0
            self.fps_hist = collections.deque(maxlen=HIST)

    def estado(self):
        with self.trava:
            return dict(self.retrato)

    # ---- leitura
    def _gpu(self):
        if not self.gpu:
            return None
        g = {"nome": self.gpu_nome}
        n = pynvml
        for chave, f in (("uso", lambda: n.nvmlDeviceGetUtilizationRates(self.gpu).gpu),
                         ("temp", lambda: n.nvmlDeviceGetTemperature(self.gpu, n.NVML_TEMPERATURE_GPU)),
                         ("watts", lambda: round(n.nvmlDeviceGetPowerUsage(self.gpu) / 1000.0)),
                         ("mhz", lambda: n.nvmlDeviceGetClockInfo(self.gpu, n.NVML_CLOCK_GRAPHICS)),
                         ("fan", lambda: n.nvmlDeviceGetFanSpeed(self.gpu))):
            try:
                g[chave] = f()
            except Exception:
                g[chave] = None
        try:
            m = n.nvmlDeviceGetMemoryInfo(self.gpu)
            g["vram"], g["vram_total"] = round(m.used / 2 ** 30, 1), round(m.total / 2 ** 30, 1)
        except Exception:
            g["vram"] = g["vram_total"] = None
        return g

    def _fps(self):
        try:
            apps = le_rtss()
        except Exception as ex:
            logging.info("RTSS falhou: %r", ex)
            apps = None
        if apps is None:
            return {"rtss": False}
        agora = _k32.GetTickCount()
        vivos = [a for a in apps if (agora - a[4]) & 0xFFFFFFFF < 3000 and a[0] != os.getpid()]
        if not vivos:
            return {"rtss": True, "jogo": None}
        pid, nome, fps, ft, _t1 = max(vivos, key=lambda a: a[4])
        jogo = (pid, nome)
        if jogo != self.fps_jogo:              # outro jogo: comeca as contas do zero
            self.fps_jogo = jogo
            self.zerar_fps()
        with self.trava:
            self.fps_hist.append(round(fps, 1))
            self.fps_min = fps if self.fps_min is None else min(self.fps_min, fps)
            self.fps_max = fps if self.fps_max is None else max(self.fps_max, fps)
            self.fps_soma += fps
            self.fps_n += 1
            nome_curto = os.path.splitext(os.path.basename(nome))[0]
            return {"rtss": True, "jogo": nome_curto, "fps": round(fps), "frametime": round(ft, 1),
                    "min": round(self.fps_min), "max": round(self.fps_max),
                    "media": round(self.fps_soma / self.fps_n), "hist": list(self.fps_hist)}

    def _laco(self):
        while True:
            t = time.time()
            try:
                nucleos = psutil.cpu_percent(percpu=True)
                vm = psutil.virtual_memory()
                try:
                    ab = le_afterburner()
                except Exception as ex:
                    logging.info("Afterburner falhou: %r", ex)
                    ab = None
                r = {"ok": True, "afterburner": ab is not None,
                     "cpu": {"nome": self.cpu_nome, "uso": round(sum(nucleos) / len(nucleos)),
                             "nucleos": [int(round(x)) for x in nucleos]},
                     "ram": {"uso": round(vm.percent), "usada": round(vm.used / 2 ** 30, 1),
                             "total": round(vm.total / 2 ** 30, 1)},
                     "gpu": self._gpu(),
                     "fps": self._fps(),
                     "lido_em": t}
                r["cpu"].update(sensores_cpu(ab))
                with self.trava:
                    self.retrato = r
            except Exception:
                logging.exception("monitor do PC")
            time.sleep(max(0.2, 1.0 - (time.time() - t)))
