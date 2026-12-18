"""Tests ohne ESP32: python tests_spiel_logik.py"""
from spiel_logik import Spiel, GROESSE, UNBEKANNT, FEHL, TREFFER


def run():
    assert GROESSE == 8
    for n, ziel in ((3, 6), (4, 10)):
        s = Spiel(n)
        assert s.ziel_treffer == ziel
        assert s.schiff_laengen == tuple(range(1, n + 1))
        assert len(s.schiffe[0]) == 8 and len(s.schiffe[0][0]) == 8
        assert s.schiessen(0, 0, 0) == 'ungueltig'
        # 1x1, 1x2, 1x3, (1x4) an beiden Seiten
        for p in (0, 1):
            for i, laenge in enumerate(s.schiff_laengen):
                assert s.aktuelle_laenge(p) == laenge
                assert not s.platzierbar(p, 8, i, True)
                assert not s.platzierbar(p, 7, i, True) if laenge > 1 else True
                assert s.platzieren(p, 0, i, True)
                assert not s.platzieren(p, 0, i, True) if i + 1 < n else True
            assert s.fertig_gesetzt(p)
            assert s.aktuelle_laenge(p) is None
        # Wasser: blau, nachher doppelte Schuesse abgelehnt.
        assert s.schiessen(0, 7, 7) == 'fehl'
        assert s.schuesse[0][7][7] == FEHL
        assert s.schiessen(0, 7, 7) == 'schon'
        assert s.treffer[0] == 0
        assert s.schiessen(0, -1, 0) == 'ungueltig'
        assert s.schiessen(0, 8, 0) == 'ungueltig'
        # Spieler 1 versenkt alle Schiffe von Spieler 2.
        for i, laenge in enumerate(s.schiff_laengen):
            for x in range(laenge):
                erwartet = 'gewonnen' if (i == n - 1 and x == laenge - 1) else 'treffer'
                assert s.schiessen(0, x, i) == erwartet
                assert s.schuesse[0][i][x] == TREFFER
        assert s.gewinner == 0
        assert s.treffer[0] == ziel
        assert s.schiessen(1, 0, 0) == 'ungueltig'
        assert s.schuesse[1][0][0] == UNBEKANNT
        # Der Spieler 2 hat nie die Schuesse von Spieler 1 gesehen.
        assert s.schuesse[1][7][7] == UNBEKANNT
        print('Modus', n, 'Schiffe: okay')
    # Ueberlappung und raeumliche Grenzen bei langem Schiff
    s = Spiel(4)
    assert s.platzieren(0, 0, 0, True)
    assert not s.platzierbar(0, 0, 0, True)
    assert not s.platzierbar(0, 7, 7, True)  # 1x2 waere ausserhalb
    assert s.platzieren(0, 7, 6, False)
    assert not s.platzierbar(0, 7, 5, False)
    print('Ueberlappung und Grenzen: okay')
    try:
        Spiel(5)
        raise AssertionError('Modus 5 wurde erlaubt')
    except ValueError:
        pass
    print('ALLE LOGIKTESTS BESTANDEN')


if __name__ == '__main__':
    run()
