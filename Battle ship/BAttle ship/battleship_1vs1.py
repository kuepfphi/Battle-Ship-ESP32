"""Battleship V6 Buzzer-Sounddesign | ESP32 + VMA412 + Joystick + passiver Piezo.

Spiel: 2 Personen teilen sich einen Bildschirm; 8x8, 3/4 Schiffe,
5 Sekunden verdeckter Wechsel, Treffer = Extra-Schuss.

Hardware:
  LCD-Pins: (RD, WR, RS, CS, RST, D0...D7) genau wie beim VMA412-Test.
  Joystick: VRx=GPIO34, VRy=GPIO35, SW=GPIO13, +5V-Aufdruck -> ESP32 3V3,
             GND -> ESP32 GND.
  Passiver Piezo-Buzzer: vom ESP32 ueber einen geeigneten NPN-Transistor
  schalten (GPIO4 -> Basiswiderstand -> Basis, Emitter -> GND,
  Kollektor -> Buzzer Minus, Buzzer Plus -> 3V3).
  Nur wenn ein anderer Aufbau bereits sicher funktioniert: nicht aendern.
  Bildschirm-RESET: per Joystick rechts neben das Spielfeld navigieren;
                     RESET waehlen und mit dem Stickknopf bestaetigen.
  Display-Versorgung bleibt so, wie bereits sicher getestet.

Quellen:
  - Robin und Philipp: Spielanforderungen, 21.11.2026.
  - ChatGPT (OpenAI): Codeentwurf, Layout und Soundeffekte,
    21.11.2026 und 05.12.2026.
  - ILI9341-Treiber: github.com/HughMaingauche/ILI9341-parallel-TFT-driver-for-micropython
  - MicroPython-Dokumentation: docs.micropython.org/en/latest/esp32/quickref.html
"""

import time
import gc
import random
import ILI9341
from machine import Pin, ADC, PWM
from spiel_logik import Spiel, GROESSE, FEHL, TREFFER

# Urspruengliche, bereits funktionierende Display-Pins beibehalten.
LCD_PINS = (14, 26, 32, 33, 27, 16, 17, 18, 19, 21, 22, 23, 25)
JOY_X = 34
JOY_Y = 35
JOY_KNOPF = 13
BUZZER_PIN = 4
# 0.0 = stumm, 1.0 = normale Lautstaerke. Fuer den Unterricht 0.5 empfohlen.
# Bei passivem Buzzer ist dies nur eine annaehende Lautstaerke-Regelung.
TON_STAERKE = 0.45

X_UMKEHREN = False
Y_UMKEHREN = False
JOYSTICK_UNTEN = 1300
JOYSTICK_OBEN = 2800
BEWEGUNG_MS = 175
LANG_MS = 700

# Anzeige mit 320x240 im Querformat, 8x8 und 22x22 Pixel je Feld.
BX, BY, K = 24, 46, 22
INF_X = 211  # Rechts etwas mehr Platz fuer kurze Beschriftungen
SCHWARZ = 0x0000
HINTERGRUND = 0x0842
WASSER = 0x018A
GITTER = 0x33F5
WEISS = 0xFFFF
GRAU = 0x8410
BLAU = 0x04DF
ROT = 0xF800
GRUEN = 0x07E0
GELB = 0xFFE0
ORANGE = 0xFD20
DUNKELROT = 0x7800


class ZurueckZumMenue(Exception):
    """Bestaetigter Bildschirm-Reset bricht die aktuelle Runde ab."""
    pass


class Hardware:
    """Erzeugt spielartige Kanonen-/Wassereffekte auf passivem Buzzer.

    Kein MP3: Wir imitieren Klangmerkmale mit PWM, Tonhoehen-Sweeps,
    rauem Frequenzrauschen, Pausen und abnehmender Lautstaerke.
    MikroPython: PWM.duty() auf ESP32 verwendet Werte 0..1023.
    """

    def __init__(self):
        self.buzzer = PWM(Pin(BUZZER_PIN), freq=1000, duty=0)

    def warten(self, ms):
        time.sleep_ms(ms)

    def _aus(self, ms=0):
        self.buzzer.duty(0)
        if ms > 0:
            self.warten(ms)

    def _impuls(self, hz, ms, staerke):
        """Eine kurze Frequenz mit begrenzter PWM-Staerke ausgeben."""
        if TON_STAERKE <= 0 or hz <= 0 or staerke <= 0:
            self._aus(ms)
            return
        # Alle Frequenzen in einem nutzbaren Bereich des kleinen Piezo.
        self.buzzer.freq(max(100, min(3500, int(hz))))
        # PWM-duty ist keine echte Lautstaerkeregelung: nur ein Effekt.
        self.buzzer.duty(max(1, min(350, int(staerke * TON_STAERKE))))
        self.warten(ms)

    def _rutschen(self, start_hz, ende_hz, dauer_ms, staerke, schritt_ms=5):
        """Abfallender Ton mit nachlassender Staerke (Boom / Blubbern)."""
        schritte = max(1, dauer_ms // schritt_ms)
        for i in range(schritte):
            anteil = i / max(1, schritte - 1)
            hz = start_hz + (ende_hz - start_hz) * anteil
            laut = staerke * (1.0 - 0.70 * anteil)
            self._impuls(hz, schritt_ms, laut)

    def _rauschen(self, dauer_ms, tief, hoch, staerke, schritt_ms=5):
        """Raues, unregelmaessiges Knistern durch schnelle Frequenzwechsel.

        Es ist kein echtes Rauschen, aber bei ausreichend kurzen Schnipseln
        klingt es anders als die alten geordneten Piepton-Folgen.
        """
        schritte = max(1, dauer_ms // schritt_ms)
        for i in range(schritte):
            # Zufallsfrequenz + unregelmaessige Minipausen.
            if random.randrange(7) == 0:
                self._aus(schritt_ms)
            else:
                abklingen = 1.0 - 0.60 * i / schritte
                self._impuls(random.randint(tief, hoch),
                             schritt_ms, staerke * abklingen)

    def explosion(self):
        """Piratenschiff-Treffer: hartes KRAK, BUMM, Holzsplitter.

        ~0.7 s plus Python-/PWM-Overhead. Absichtlich ein anderer Rhythmus
        als beim Wasserplatscher: rauh, abrupt, tiefer Schluss.
        """
        try:
            # 1: Schlag/Kanone: kurzer, harter Impuls.
            self._impuls(2200, 14, 380)
            self._aus(5)
            # 2: unruhiger Druckschlag / krachender Einschlag.
            self._rauschen(75, 500, 1900, 310, 5)
            # 3: nach unten rutschendes Rumpeln.
            self._rutschen(440, 125, 190, 350, 7)
            self._aus(18)
            # 4: Holzsplitter: 5 kurze, voneinander getrennte Risse.
            for i in range(5):
                self._impuls(random.randint(1400, 2900),
                             8 + (i % 3) * 3, 260 - i * 31)
                self._aus(16 + (i % 2) * 12)
            # Nachhall, damit die Explosion nicht abrupt wie ein Piepton endet.
            self._rutschen(300, 160, 72, 160, 8)
        finally:
            self._aus()

    def platsch(self):
        """Sanfter Einschlag im Wasser: pschhh - blubb, blubb.

        ~0.4 s plus Python-/PWM-Overhead. Hoher Anfang, weiche Tonrutschen,
        tiefe Lautstaerke und grosse Pausen statt Holzknackser.
        """
        try:
            # Wasserspritzer: viele leise, schnell wechselnde Frequenzen.
            self._rauschen(52, 1000, 2400, 125, 4)
            # Erstes Plopp / Wassersaeule faellt zurueck.
            self._rutschen(1250, 360, 105, 190, 5)
            self._aus(45)
            # Zwei kleine Blubberblasen, jeweils leiser.
            self._rutschen(720, 310, 65, 125, 5)
            self._aus(32)
            self._rutschen(565, 270, 55, 75, 5)
            self._aus(28)
        finally:
            self._aus()


class Joystick:
    def __init__(self):
        self.x = ADC(Pin(JOY_X))
        self.y = ADC(Pin(JOY_Y))
        self.x.atten(ADC.ATTN_11DB)
        self.y.atten(ADC.ATTN_11DB)
        self.knopf = Pin(JOY_KNOPF, Pin.IN, Pin.PULL_UP)
        self.druck_seit = None
        self.letzte_bewegung = time.ticks_ms()

    def reset(self):
        # Gedrueckter Knopf beim Phasenwechsel erzeugt kein Extra-Ereignis.
        self.druck_seit = time.ticks_ms() if self.knopf.value() == 0 else None
        self.letzte_bewegung = time.ticks_ms()

    def lesen(self):
        """Rueckgabe: ('move', dx, dy), ('kurz',0,0), ('lang',0,0)."""
        jetzt = time.ticks_ms()
        ist_unten = self.knopf.value() == 0
        if ist_unten and self.druck_seit is None:
            self.druck_seit = jetzt
        elif not ist_unten and self.druck_seit is not None:
            dauer = time.ticks_diff(jetzt, self.druck_seit)
            self.druck_seit = None
            if dauer >= LANG_MS:
                return ('lang', 0, 0)
            if dauer >= 35:
                return ('kurz', 0, 0)

        if time.ticks_diff(jetzt, self.letzte_bewegung) < BEWEGUNG_MS:
            return None
        x = self.x.read()
        y = self.y.read()
        dx = -1 if x < JOYSTICK_UNTEN else (1 if x > JOYSTICK_OBEN else 0)
        dy = -1 if y < JOYSTICK_UNTEN else (1 if y > JOYSTICK_OBEN else 0)
        if X_UMKEHREN:
            dx = -dx
        if Y_UMKEHREN:
            dy = -dy
        if dx:
            dy = 0  # Keine Diagonalspruenge.
        if dx or dy:
            self.letzte_bewegung = jetzt
            return ('move', dx, dy)
        return None


class Anzeige:
    def __init__(self):
        self.tft = ILI9341.screen(*LCD_PINS)
        self.tft.begin()
        self.tft.setrotation(1)
        self.spiel = None
        self.spieler = 0
        self.phase = 'setzen'
        self.cx, self.cy = 0, 0
        self.waagrecht = True
        self.reset_fokus = False
        self.tft.fillscreen(HINTERGRUND)

    def text(self, x, y, inhalt, farbe=WEISS, font=3):
        self.tft.SetFont(font)
        self.tft.setTextColor(farbe)
        self.tft.setTextCursor(int(x), int(y))
        self.tft.printh(str(inhalt))

    def rahmen(self, x, y, b, h, farbe):
        self.tft.drawFastHLine(x, y, b, farbe)
        self.tft.drawFastHLine(x, y + h - 1, b, farbe)
        self.tft.drawFastVLine(x, y, h, farbe)
        self.tft.drawFastVLine(x + b - 1, y, h, farbe)

    def zeilenzahl(self, nummer, zeile):
        """Kleine 7-Segment-Ziffer links am Brett (keine Text-Ueberlappung).

        Die 14 Pixel hohen Ziffern passen sauber in die 22-Pixel-Zellen.
        """
        segmente = {
            1: 'bc',
            2: 'abged',
            3: 'abgcd',
            4: 'fgbc',
            5: 'afgcd',
            6: 'afgecd',
            7: 'abc',
            8: 'abcdefg',
        }
        # linker Rand 0..23; Zahlen von x=8 bis x=19
        x = 8
        y = BY + zeile * K + 3
        for seg in segmente[nummer]:
            if seg == 'a':
                self.tft.fillRect(x + 2, y, 8, 2, WEISS)
            elif seg == 'g':
                self.tft.fillRect(x + 2, y + 7, 8, 2, WEISS)
            elif seg == 'd':
                self.tft.fillRect(x + 2, y + 14, 8, 2, WEISS)
            elif seg == 'f':
                self.tft.fillRect(x, y + 2, 2, 5, WEISS)
            elif seg == 'e':
                self.tft.fillRect(x, y + 9, 2, 5, WEISS)
            elif seg == 'b':
                self.tft.fillRect(x + 10, y + 2, 2, 5, WEISS)
            elif seg == 'c':
                self.tft.fillRect(x + 10, y + 9, 2, 5, WEISS)

    def menue(self, auswahl):
        t = self.tft
        t.fillscreen(HINTERGRUND)
        t.fillRect(0, 0, 320, 34, DUNKELROT)
        self.text(52, 27, 'BATTLESHIP', WEISS, 2)
        self.text(56, 60, 'ANZAHL SCHIFFE', GELB, 3)
        self.menu_option(90, '3 SCHIFFE', auswahl == 3)
        self.menu_option(139, '4 SCHIFFE', auswahl == 4)
        self.text(30, 207, 'STICK: AUSWAHL', GITTER, 3)
        self.text(30, 225, 'KURZ: STARTEN', WEISS, 3)

    def menu_option(self, y, beschriftung, aktiv):
        t = self.tft
        farbe = ORANGE if aktiv else WASSER
        t.fillRect(48, y, 224, 39, farbe)
        self.rahmen(48, y, 224, 39, GELB if aktiv else GITTER)
        self.text(78, y + 27, beschriftung, SCHWARZ if aktiv else WEISS, 2)

    def reset_auswahl(self, auswahl):
        """Bestaetigung auf dem Display statt separatem Hardwaretaster."""
        self.tft.fillscreen(HINTERGRUND)
        self.tft.fillRect(0, 0, 320, 34, DUNKELROT)
        self.text(57, 27, 'SPIEL ABBRECHEN?', WEISS, 3)
        self.text(49, 69, 'ZUM HAUPTMENUE?', GELB, 3)
        self.menu_option(95, 'WEITER SPIELEN', auswahl == 0)
        self.menu_option(151, 'HAUPTMENUE', auswahl == 1)
        self.text(29, 224, 'STICK + KURZ DRUECKEN', GITTER, 3)

    def reset_button(self):
        """Virtueller Reset-Button in der rechten Spalte."""
        x, y, w, h = 216, 209, 99, 30
        farbe = ORANGE if self.reset_fokus else DUNKELROT
        self.tft.fillRect(x, y, w, h, farbe)
        self.rahmen(x, y, w, h, GELB if self.reset_fokus else GITTER)
        self.text(x + 21, y + 22, 'RESET', SCHWARZ if self.reset_fokus else WEISS, 3)

    def ende(self, gewinner, auswahl):
        self.tft.fillscreen(HINTERGRUND)
        self.text(49, 45, 'GEWONNEN!', GRUEN, 2)
        self.text(54, 81, 'SPIELER {}'.format(gewinner + 1), GELB, 2)
        self.menu_option(108, 'NOCHMAL', auswahl == 0)
        self.menu_option(158, 'HAUPTMENUE', auswahl == 1)
        self.text(34, 225, 'STICK + KURZ', GITTER, 3)

    def countdown(self, name, grund, hardware):
        """5 Sekunden und Spielfeld verdeckt (in dieser Zeit keine Eingabe)."""
        self.tft.fillscreen(HINTERGRUND)
        self.text(47, 45, 'SPIELERWECHSEL', GELB, 2)
        self.text(42, 93, 'DISPLAY AN:', WEISS, 3)
        self.text(42, 128, name, WEISS, 2)
        self.text(43, 158, grund, GITTER, 3)
        for rest in (5, 4, 3, 2, 1):
            self.tft.fillRect(130, 169, 73, 69, HINTERGRUND)
            self.text(144, 220, str(rest), GELB, 2)
            hardware.warten(1000)
        self.tft.fillscreen(HINTERGRUND)

    def kopf(self):
        self.tft.fillRect(0, 0, 320, 28, DUNKELROT)
        aktion = 'SETZEN' if self.phase == 'setzen' else 'ANGRIFF'
        self.text(8, 20, 'SPIELER {}: {}'.format(self.spieler + 1, aktion), WEISS, 3)

    def vorschau(self):
        if self.phase != 'setzen':
            return []
        laenge = self.spiel.aktuelle_laenge(self.spieler)
        if laenge is None:
            return []
        return self.spiel.schiff_felder(self.cx, self.cy, laenge, self.waagrecht)

    def zelle(self, x, y):
        if not (0 <= x < GROESSE and 0 <= y < GROESSE):
            return
        px, py = BX + x * K, BY + y * K
        farbe = WASSER
        if self.phase == 'setzen':
            if self.spiel.schiffe[self.spieler][y][x]:
                farbe = GRAU
            if (x, y) in self.vorschau():
                ok = self.spiel.platzierbar(
                    self.spieler, self.cx, self.cy, self.waagrecht)
                farbe = ORANGE if ok else DUNKELROT
        else:
            ergebnis = self.spiel.schuesse[self.spieler][y][x]
            if ergebnis == FEHL:
                farbe = BLAU
            elif ergebnis == TREFFER:
                farbe = ROT
        self.tft.fillRect(px + 1, py + 1, K - 2, K - 2, farbe)
        self.rahmen(px, py, K, K, GITTER)
        if not self.reset_fokus and x == self.cx and y == self.cy:
            self.rahmen(px + 2, py + 2, K - 4, K - 4, GELB)

    def info(self, meldung=''):
        # Schmale rechte Spalte: bewusst kurze Texte statt Abschneiden.
        x = INF_X
        self.tft.fillRect(x, 30, 320 - x, 179, HINTERGRUND)
        self.text(x, 49, 'SP. {}'.format(self.spieler + 1), GELB, 3)
        self.text(x, 71, '{} SCH.'.format(self.spiel.anzahl_schiffe), WEISS, 3)

        if self.phase == 'setzen':
            laenge = self.spiel.aktuelle_laenge(self.spieler)
            if laenge is not None:
                self.text(x, 101, 'SCH {}/{}'.format(
                    self.spiel.gesetzt[self.spieler] + 1,
                    self.spiel.anzahl_schiffe), WEISS, 3)
                self.text(x, 121, 'LEN: {}'.format(laenge), ORANGE, 3)
            self.text(x, 148, 'WAAGR.' if self.waagrecht else 'SENKR.', WEISS, 3)
            self.text(x, 174, 'KURZ=OK', GITTER, 3)
            self.text(x, 191, 'LANG=ROT', GITTER, 3)
        else:
            self.text(x, 103, 'TREFFER', WEISS, 3)
            self.text(x, 124, '{}/{}'.format(
                self.spiel.treffer[self.spieler], self.spiel.ziel_treffer), ROT, 2)
            self.text(x, 170, 'KURZ=GO', GITTER, 3)
            self.text(x, 192, 'BLAU=FEHL', BLAU, 3)

        if meldung:
            # Meldungen unter den Infos; nicht in den RESET-Knopf zeichnen.
            self.tft.fillRect(x, 190, 320 - x, 19, HINTERGRUND)
            self.text(x, 207, meldung[:8], GELB, 3)
        self.reset_button()

    def brett(self):
        self.tft.fillscreen(HINTERGRUND)
        self.kopf()
        for x in range(GROESSE):
            self.text(BX + 6 + x * K, 39, chr(65 + x), WEISS)
        for y in range(GROESSE):
            self.zeilenzahl(y + 1, y)
        for y in range(GROESSE):
            for x in range(GROESSE):
                self.zelle(x, y)
        self.info()
        gc.collect()

    def bewege_cursor(self, alt_x, alt_y, alte_vorschau):
        # Nur geaenderte Zellen neu zeichnen statt das ganze Display.
        zellen = set(alte_vorschau)
        zellen.update(self.vorschau())
        zellen.add((alt_x, alt_y))
        zellen.add((self.cx, self.cy))
        for x, y in zellen:
            self.zelle(x, y)

    def rueckmeldung(self, text, hardware, ms=650):
        self.info(text)
        hardware.warten(ms)
        self.info()


def reset_menue(ui, joy):
    """Zeigt eine Sicherheitsabfrage. True bedeutet: Spiel abbrechen."""
    auswahl = 0  # Standard: Weiterspielen
    ui.reset_auswahl(auswahl)
    joy.reset()
    while True:
        event = joy.lesen()
        if event:
            art, dx, dy = event
            if art == 'move' and (dx or dy):
                neu = 1 if (dx > 0 or dy > 0) else 0
                if neu != auswahl:
                    auswahl = neu
                    ui.reset_auswahl(auswahl)
            elif art == 'kurz':
                return auswahl == 1
        time.sleep_ms(20)


def feld_bewegung(ui, dx, dy, joy):
    """Bewegt den Cursor und erlaubt Auswahl der RESET-Flaeche rechts."""
    if ui.reset_fokus:
        if dx < 0:
            ui.reset_fokus = False
            ui.cx = GROESSE - 1
            ui.zelle(ui.cx, ui.cy)
            ui.reset_button()
        return

    if dx > 0 and ui.cx == GROESSE - 1:
        alt_vorschau = ui.vorschau()
        ui.reset_fokus = True
        # Aktuellen Cursor entfernen, gegebenenfalls Vorschau aufraeumen.
        # Die letzte Zelle muss ohne Cursor, aber mit Schiffsvorschau gezeichnet werden.
        for x, y in set(alt_vorschau + [(ui.cx, ui.cy)]):
            ui.zelle(x, y)
        ui.reset_button()
        return

    alt_x, alt_y = ui.cx, ui.cy
    vorher = ui.vorschau()
    ui.cx = max(0, min(GROESSE - 1, ui.cx + dx))
    ui.cy = max(0, min(GROESSE - 1, ui.cy + dy))
    ui.bewege_cursor(alt_x, alt_y, vorher)


def reset_pruefen_am_bildschirm(ui, joy):
    """Wenn RESET ausgewaehlt, Abfrage anzeigen oder zum Spielfeld zurueck."""
    if reset_menue(ui, joy):
        raise ZurueckZumMenue()
    # Zurueck zum unveraenderten Spielstand.
    ui.reset_fokus = False
    ui.brett()
    joy.reset()


def hauptmenue(ui, joy, hw):
    auswahl = 3
    ui.menue(auswahl)
    joy.reset()
    while True:
        event = joy.lesen()
        if event:
            art, dx, dy = event
            if art == 'move' and (dx or dy):
                neu = 4 if (dx > 0 or dy > 0) else 3
                if neu != auswahl:
                    auswahl = neu
                    ui.menue(auswahl)
            elif art == 'kurz':
                return auswahl
        time.sleep_ms(20)


def setzen(spiel, ui, joy, hw, spieler):
    ui.spiel = spiel
    ui.spieler = spieler
    ui.phase = 'setzen'
    ui.cx = ui.cy = 0
    ui.waagrecht = True
    ui.reset_fokus = False
    ui.brett()
    joy.reset()
    while not spiel.fertig_gesetzt(spieler):
        event = joy.lesen()
        if event is None:
            time.sleep_ms(20)
            continue
        art, dx, dy = event
        if art == 'move':
            feld_bewegung(ui, dx, dy, joy)
        elif art == 'lang' and not ui.reset_fokus:
            vorher = ui.vorschau()
            ui.waagrecht = not ui.waagrecht
            ui.bewege_cursor(ui.cx, ui.cy, vorher)
            ui.info()
        elif art == 'kurz':
            if ui.reset_fokus:
                reset_pruefen_am_bildschirm(ui, joy)
                continue
            vorher = ui.vorschau()
            if spiel.platzieren(spieler, ui.cx, ui.cy, ui.waagrecht):
                # Alle gesetzten/vorgewaehlten Felder neu zeichnen.
                ui.bewege_cursor(ui.cx, ui.cy, vorher)
                if not spiel.fertig_gesetzt(spieler):
                    ui.rueckmeldung('GESETZT', hw, 320)
            else:
                ui.rueckmeldung('BELEGT/RAND', hw, 650)
    # Nach dem letzten Schiff sofort alles Private verdecken.
    ui.tft.fillscreen(HINTERGRUND)


def kampf(spiel, ui, joy, hw):
    spieler = 0
    ui.countdown(spiel.namen[spieler], 'ANGRIFF START', hw)
    ui.phase = 'kampf'
    ui.spieler = spieler
    ui.cx = ui.cy = 0
    ui.reset_fokus = False
    ui.brett()
    joy.reset()
    while spiel.gewinner is None:
        event = joy.lesen()
        if event is None:
            time.sleep_ms(20)
            continue
        art, dx, dy = event
        if art == 'move':
            feld_bewegung(ui, dx, dy, joy)
            continue
        if art != 'kurz':
            continue
        if ui.reset_fokus:
            reset_pruefen_am_bildschirm(ui, joy)
            continue
        ergebnis = spiel.schiessen(spieler, ui.cx, ui.cy)
        if ergebnis == 'schon':
            ui.rueckmeldung('SCHON!', hw, 600)
        elif ergebnis == 'fehl':
            ui.zelle(ui.cx, ui.cy)
            hw.platsch()
            ui.rueckmeldung('DANEBEN!', hw, 600)
            spieler = 1 - spieler
            ui.countdown(spiel.namen[spieler], 'DEIN ZUG', hw)
            ui.spieler = spieler
            ui.cx = ui.cy = 0
            ui.reset_fokus = False
            ui.brett()
            joy.reset()
        elif ergebnis in ('treffer', 'gewonnen'):
            ui.zelle(ui.cx, ui.cy)
            hw.explosion()
            if ergebnis == 'treffer':
                ui.rueckmeldung('TREFFER!', hw, 500)
            else:
                ui.rueckmeldung('SIEG!', hw, 650)
    return spiel.gewinner


def endmenue(ui, joy, hw, gewinner):
    auswahl = 0
    ui.ende(gewinner, auswahl)
    joy.reset()
    while True:
        event = joy.lesen()
        if event:
            art, dx, dy = event
            if art == 'move' and (dx or dy):
                neu = 1 if (dx > 0 or dy > 0) else 0
                if neu != auswahl:
                    auswahl = neu
                    ui.ende(gewinner, auswahl)
            elif art == 'kurz':
                return auswahl == 0
        time.sleep_ms(20)


def main():
    hw = Hardware()
    joy = Joystick()
    ui = Anzeige()
    # 'nochmal' beginnt direkt mit neuen Schiffspositionen im gleichen Modus.
    modus = None
    while True:
        try:
            if modus is None:
                modus = hauptmenue(ui, joy, hw)
            spiel = Spiel(modus)
            setzen(spiel, ui, joy, hw, 0)
            ui.countdown('SPIELER 2', 'SCHIFFE SETZEN', hw)
            setzen(spiel, ui, joy, hw, 1)
            gewinner = kampf(spiel, ui, joy, hw)
            nochmal = endmenue(ui, joy, hw, gewinner)
            if not nochmal:
                modus = None
        except ZurueckZumMenue:
            # Per Joystick ausgewaehlter Reset verwirft die Runde.
            hw.buzzer.duty(0)
            ui.tft.fillscreen(HINTERGRUND)
            modus = None
            joy.reset()
        gc.collect()


if __name__ == '__main__':
    main()
