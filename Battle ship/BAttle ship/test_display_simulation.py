"""Nur CPython-Simulation der Anzeigebefehle, KEIN echter Hardwaretest."""
import sys
import types
import time

start = [0]

def ticks_ms():
    return start[0]

def sleep_ms(n):
    start[0] += n

def ticks_add(a, b):
    return a + b

def ticks_diff(a, b):
    return a - b

time.ticks_ms = ticks_ms
time.ticks_add = ticks_add
time.ticks_diff = ticks_diff
time.sleep_ms = sleep_ms

m = types.ModuleType('machine')
class Pin:
    IN = 0
    OUT = 1
    PULL_UP = 2
    def __init__(self, n, *args):
        self.n = n
        self._value = 1
    def value(self):
        return self._value

class ADC:
    ATTN_11DB = 2
    def __init__(self, pin):
        self.pin = pin
    def atten(self, _):
        pass
    def read(self):
        return 2048

class PWM:
    def __init__(self, *args, **kwargs):
        self._duty = 0
    def duty(self, n):
        self._duty = n
    def freq(self, n):
        if n < 1:
            raise ValueError('frequency too low')

m.Pin, m.ADC, m.PWM = Pin, ADC, PWM
sys.modules['machine'] = m

d = types.ModuleType('ILI9341')
class Display:
    def __init__(self, *args):
        self.call_count = 0
    def begin(self):
        pass
    def setrotation(self, n):
        assert n == 1
    def SetFont(self, n):
        assert n in (2, 3)
    def setTextColor(self, c):
        pass
    def setTextCursor(self, x, y):
        assert 0 <= x < 320 and 0 <= y < 240, (x, y)
    def printh(self, s):
        assert isinstance(s, str)
        self.call_count += 1
    def fillscreen(self, c):
        self.call_count += 1
    def fillRect(self, x, y, w, h, color):
        assert 0 <= x <= 320 and 0 <= y <= 240
        assert w >= 0 and h >= 0 and x+w <= 320 and y+h <= 240, (x,y,w,h)
        self.call_count += 1
    def drawFastHLine(self, x, y, w, c):
        assert 0 <= x < 320 and 0 <= y < 240 and x+w <= 320
        self.call_count += 1
    def drawFastVLine(self, x, y, h, c):
        assert 0 <= x < 320 and 0 <= y < 240 and y+h <= 240
        self.call_count += 1

d.screen = Display
sys.modules['ILI9341'] = d

from spiel_logik import Spiel
from battleship_1vs1 import (Anzeige, Hardware, setzen, feld_bewegung,
                           reset_menue, ZurueckZumMenue)

hw = Hardware()
ui = Anzeige()
ui.menue(3)
ui.menue(4)
for anzahl in (3, 4):
    s = Spiel(anzahl)
    ui.spiel = s
    ui.spieler = 0
    ui.phase = 'setzen'
    ui.cx, ui.cy = 0, 0
    ui.brett()
    for i in range(anzahl):
        assert s.platzieren(0, 0, i, True)
    ui.brett()
    ui.phase = 'kampf'
    ui.brett()
    ui.info('TREFFER!')
    ui.ende(0, 0)
    ui.ende(1, 1)

ui.countdown('SPIELER 2', 'DEIN ZUG', hw)
assert start[0] >= 5000
hw.explosion()
hw.platsch()
assert hw.buzzer._duty == 0

# Platzierung mit per Joy-Ereignis simuliertem Ablauf.
class EventJoystick:
    def __init__(self, events):
        self.events = list(events)
    def reset(self):
        pass
    def lesen(self):
        if not self.events:
            raise RuntimeError('Es fehlen Ereignisse zum Platzieren')
        return self.events.pop(0)

s = Spiel(3)
j = EventJoystick([
    ('kurz', 0, 0),
    ('move', 0, 1), ('kurz', 0, 0),
    ('move', 0, 1), ('kurz', 0, 0)
])
setzen(s, ui, j, hw, 0)
assert s.fertig_gesetzt(0)
assert ui.tft.call_count > 500
# Per Joystick auf RESET rechts neben das Spielfeld navigieren.
ui.spiel = Spiel(3)
ui.phase = 'setzen'
ui.spieler = 0
ui.cx = 7
ui.cy = 0
ui.reset_fokus = False
ui.brett()
feld_bewegung(ui, 1, 0, j)
assert ui.reset_fokus
feld_bewegung(ui, -1, 0, j)
assert not ui.reset_fokus and ui.cx == 7
feld_bewegung(ui, 1, 0, j)
assert ui.reset_fokus

assert not reset_menue(ui, EventJoystick([('kurz',0,0)]))
assert reset_menue(ui, EventJoystick([('move',0,1),('kurz',0,0)]))
ui.phase = 'kampf'
ui.brett()
assert ui.tft.call_count > 500
# Es muss KEIN zusaetzlicher GPIO5-Taster initialisiert werden.
print('Display, Setzen, Sound und Bildschirm-RESET: SIMULATION BESTANDEN')
