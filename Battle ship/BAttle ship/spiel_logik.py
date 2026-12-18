"""Battleship-Spielregeln fuer ESP32/MicroPython und normales Python.

2 Spieler, 8x8 Felder, wahlweise 3 oder 4 Schiffe mit Laengen 1..3/4.
Quelle: Projektregeln Robin/Philipp; Codeentwurf mit ChatGPT (OpenAI),
21.11.2026. Bitte die KI-Unterstuetzung fuer die Schulabgabe dokumentieren.
"""

GROESSE = 8
UNBEKANNT = 0
FEHL = 1
TREFFER = 2


def leeres_feld():
    return [[0] * GROESSE for _ in range(GROESSE)]


class Spiel:
    def __init__(self, anzahl_schiffe=3):
        if anzahl_schiffe not in (3, 4):
            raise ValueError('Erlaubt sind genau 3 oder 4 Schiffe')
        self.namen = ('SPIELER 1', 'SPIELER 2')
        self.anzahl_schiffe = anzahl_schiffe
        self.schiff_laengen = tuple(range(1, anzahl_schiffe + 1))
        self.ziel_treffer = sum(self.schiff_laengen)
        # Die privaten Schiffsfelder bleiben von den Angriffsfeldern getrennt.
        self.schiffe = [leeres_feld(), leeres_feld()]
        self.schuesse = [leeres_feld(), leeres_feld()]
        self.gesetzt = [0, 0]
        self.treffer = [0, 0]
        self.gewinner = None

    def aktuelle_laenge(self, spieler):
        nr = self.gesetzt[spieler]
        if nr >= len(self.schiff_laengen):
            return None
        return self.schiff_laengen[nr]

    @staticmethod
    def schiff_felder(x, y, laenge, waagrecht):
        return [(x + n if waagrecht else x,
                 y if waagrecht else y + n) for n in range(laenge)]

    def platzierbar(self, spieler, x, y, waagrecht):
        laenge = self.aktuelle_laenge(spieler)
        if laenge is None or spieler not in (0, 1):
            return False
        for fx, fy in self.schiff_felder(x, y, laenge, waagrecht):
            if fx < 0 or fy < 0 or fx >= GROESSE or fy >= GROESSE:
                return False
            if self.schiffe[spieler][fy][fx] != 0:
                return False
        return True

    def platzieren(self, spieler, x, y, waagrecht):
        if not self.platzierbar(spieler, x, y, waagrecht):
            return False
        laenge = self.aktuelle_laenge(spieler)
        for fx, fy in self.schiff_felder(x, y, laenge, waagrecht):
            self.schiffe[spieler][fy][fx] = laenge
        self.gesetzt[spieler] += 1
        return True

    def fertig_gesetzt(self, spieler):
        return self.gesetzt[spieler] == self.anzahl_schiffe

    def schiessen(self, spieler, x, y):
        """'schon', 'fehl', 'treffer', 'gewonnen' oder 'ungueltig'."""
        if spieler not in (0, 1) or self.gewinner is not None:
            return 'ungueltig'
        if not (self.fertig_gesetzt(0) and self.fertig_gesetzt(1)):
            return 'ungueltig'
        if x < 0 or y < 0 or x >= GROESSE or y >= GROESSE:
            return 'ungueltig'
        if self.schuesse[spieler][y][x] != UNBEKANNT:
            return 'schon'

        gegner = 1 - spieler
        if self.schiffe[gegner][y][x]:
            self.schuesse[spieler][y][x] = TREFFER
            self.treffer[spieler] += 1
            if self.treffer[spieler] == self.ziel_treffer:
                self.gewinner = spieler
                return 'gewonnen'
            return 'treffer'
        self.schuesse[spieler][y][x] = FEHL
        return 'fehl'
