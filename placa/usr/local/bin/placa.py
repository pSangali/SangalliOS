# -*- coding: utf-8 -*-
"""Buzzer e LEDs da Mini6410 (drivers da FriendlyARM em /dev/pwm e /dev/leds).

Uso pela linha de comando:
    placa.py ligar | desligar | bip       melodias curtas
    placa.py morse "TEXTO"                toca em codigo Morse (buzzer + LEDs)
No codigo: import placa; hw = placa.Placa(); hw.tick(); hw.melodia("ligar")
"""
from __future__ import division, print_function, unicode_literals

import os
import sys
import time

try:
    import fcntl
except ImportError:            # PC Windows/teste
    fcntl = None

PWM = os.environ.get("PLACA_PWM", "/dev/pwm")
LEDS = os.environ.get("PLACA_LEDS", "/dev/leds")
PWM_LIGA, PWM_PARA = 1, 0          # ioctl do driver mini6410-pwm
LED_ACENDE, LED_APAGA = 1, 0       # ioctl(fd, estado, numero do LED 0..3)

C5, D5, E5, F5, G5, A5, B5, C6 = 523, 587, 659, 698, 784, 880, 988, 1047
MELODIAS = {
    "ligar": [(C5, 0.09), (E5, 0.09), (G5, 0.09), (C6, 0.22)],
    "desligar": [(C6, 0.09), (G5, 0.09), (E5, 0.09), (C5, 0.28)],
    "bip": [(1500, 0.06)],
}

MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.", "H": "....",
    "I": "..", "J": ".---", "K": "-.-", "L": ".-..", "M": "--", "N": "-.", "O": "---", "P": ".--.",
    "Q": "--.-", "R": ".-.", "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
    "Y": "-.--", "Z": "--..", "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-",
    "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.", ".": ".-.-.-", ",": "--..--",
    "?": "..--..", "!": "-.-.--", "-": "-....-", "/": "-..-.", "@": ".--.-.",
}
ACENTOS = {"Á": "A", "À": "A", "Â": "A", "Ã": "A", "É": "E", "Ê": "E", "Í": "I", "Ó": "O", "Ô": "O",
           "Õ": "O", "Ú": "U", "Ç": "C"}


def em_morse(texto):
    """'SOS' -> '... --- ...' (palavras separadas por ' / ')."""
    palavras = []
    for p in texto.upper().split():
        letras = [MORSE.get(ACENTOS.get(c, c), "") for c in p]
        palavras.append(" ".join(l for l in letras if l))
    return " / ".join(palavras)


class Placa(object):
    def __init__(self):
        self.pwm = self.leds = None
        if fcntl:
            try:
                self.pwm = os.open(PWM, os.O_RDWR)
            except OSError:
                pass
            try:
                self.leds = os.open(LEDS, os.O_RDWR)
            except OSError:
                pass

    # ---- som
    def som(self, freq):
        if self.pwm is None:
            return
        try:
            if freq > 0:
                fcntl.ioctl(self.pwm, PWM_LIGA, int(freq))
            else:
                fcntl.ioctl(self.pwm, PWM_PARA, 0)
        except IOError:
            pass

    def toca(self, notas, leds=False):
        for i, (freq, dur) in enumerate(notas):
            if leds:
                self.led_unico(i % 4)
            self.som(freq)
            time.sleep(dur)
            self.som(0)
            time.sleep(0.012)
        if leds:
            self.todos_leds(False)

    def tick(self):
        """Clique curtinho: confirma que o toque/botao foi reconhecido."""
        self.som(2400)
        time.sleep(0.008)
        self.som(0)

    def melodia(self, nome):
        self.toca(MELODIAS.get(nome, []), leds=True)

    # ---- LEDs
    def led(self, n, aceso):
        if self.leds is None:
            return
        try:
            fcntl.ioctl(self.leds, LED_ACENDE if aceso else LED_APAGA, n)
        except IOError:
            pass

    def todos_leds(self, aceso):
        for n in range(4):
            self.led(n, aceso)

    def led_unico(self, n):
        for i in range(4):
            self.led(i, i == n)

    # ---- Morse
    def morse(self, texto, unidade=0.08, freq=800, aviso=None, parar=None):
        """Toca o texto em Morse. aviso(i_letra, simbolo) a cada simbolo; parar() -> True interrompe."""
        texto = texto.upper()
        for i, c in enumerate(texto):
            if parar and parar():
                break
            if c == " ":
                if aviso:
                    aviso(i, " ")
                time.sleep(unidade * 4)          # 7 unidades entre palavras (3 ja vieram da letra)
                continue
            codigo = MORSE.get(ACENTOS.get(c, c))
            if not codigo:
                continue
            for s in codigo:
                if parar and parar():
                    break
                if aviso:
                    aviso(i, s)
                self.todos_leds(True)
                self.som(freq)
                time.sleep(unidade * (1 if s == "." else 3))
                self.som(0)
                self.todos_leds(False)
                time.sleep(unidade)
            time.sleep(unidade * 2)              # 3 unidades entre letras
        self.som(0)
        self.todos_leds(False)
        if aviso:
            aviso(-1, "")


def main():
    hw = Placa()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "bip"
    if cmd == "morse":
        texto = " ".join(sys.argv[2:]) or "SOS"
        if not isinstance(texto, type(u"")):
            texto = texto.decode("utf-8", "replace")
        print(em_morse(texto))
        hw.morse(texto)
    else:
        hw.melodia(cmd)


if __name__ == "__main__":
    main()
