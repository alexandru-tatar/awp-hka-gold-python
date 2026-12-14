"""Seitenprüfung der App (HKA-81): jede Seite im Entwicklungsmodus mit Fake-Daten, auf Deutsch und Englisch.

Die Seiten stehen in tests/seiten.json; jede GET-Route der App muss dort stehen. Die App startet wie mit
make dev. Für jede Seite prüft der Browser die Seite selbst, jeden Dialog, den ein Knopf mit data-dialog-open
öffnet, und die eigenen Zustände aus tests/seiten.json (pruefer.py). Je Regel gibt es eine Prüfung mit einem
Fall je Seite, Sprache und Testperson. Rot: muss-Regeln und axe-Funde serious/critical.
Warnung: soll-Regeln (R-UI-4, R-DES-5) und axe-Funde moderate/minor; sie stehen im Bericht mit „!“,
der Lauf bleibt grün.
Alle Befunde stehen zusätzlich in build/pruefberichte/seiten-befunde-aktuell.md.
"""

import re

import pruefer
import pytest
from common import pruefung
from report import ausnahme, warnung

FAELLE = pruefer.faelle()
SEITEN = bool(FAELLE)
NEGATIV = "Negativfall"
IDS = [f.id for f in FAELLE]
if not FAELLE:  # Seitenliste fehlt oder ist fehlerhaft: jede Prüfung einmal übersprungen, Grund im Bericht
    FAELLE = [pytest.param(None, marks=pytest.mark.skip(reason=pruefer.OHNE_SEITEN))]
    IDS = ["keine Seiten"]


@pytest.fixture(scope="session")
def lauf(browser) -> dict[str, pruefer.Ergebnis]:
    with pruefer.app() as basis:
        ergebnisse = {f.id: pruefer.pruefe(browser, basis, f) for f in FAELLE}
        # Negativfall (Abnahmekriterium 1): erste Seite mit eingebauten Verstößen, nicht in der Befundliste
        ergebnisse[NEGATIV] = pruefer.pruefe(browser, basis, FAELLE[0], einbauen=pruefer.NEGATIVFALL)
    pruefer.schreibe_befunde({k: v for k, v in ergebnisse.items() if k != NEGATIV})
    return ergebnisse


def funde_zu(ergebnis: pruefer.Ergebnis, regeln: list[str]) -> list[tuple[str, dict]]:
    """Befunde zu diesen Regeln (leer: axe-Funde ohne eigene Regel), ohne die durch eine Ausnahme gedeckten."""
    treffer = (lambda b: b["regel"] in regeln) if regeln else (lambda b: b["regel"] is None)
    return [(z, b) for z, b in ergebnis.funde if treffer(b) and b.get("ausnahme") is None]


def rote_regeln(ergebnis: pruefer.Ergebnis, eintrag: dict) -> list[tuple[str, dict]]:
    """Die roten Befunde, an denen die Prüfung zu diesem Eintrag aus pruefungen.json scheitert."""
    return [x for x in funde_zu(ergebnis, eintrag["regeln"]) if x[1]["stufe"] == "rot"]


def meldung(funde: list[tuple[str, dict]]) -> str:
    zustand, befund = funde[0]
    weitere = f" (+{len(funde) - 1} weitere)" if len(funde) > 1 else ""
    return f"{zustand}: {pruefer.zeile(befund)}{weitere}"


@pruefung("Seiten", "Seitenliste tests/seiten.json passt zu den Routen der App")
def test_seitenliste():
    daten, probleme = pruefer.seitenliste()
    probleme = pruefer.abgleich(daten, pruefer.routen()) + probleme  # fehlende Seiten zuerst
    weitere = f" (+{len(probleme) - 1} weitere)" if len(probleme) > 1 else ""
    assert not probleme, "\n".join([probleme[0] + weitere, *probleme[1:]])


@pruefung("Seiten", "Jede Seite und jeder Zustand lädt im Entwicklungsmodus (Status 200, HTML)")
@pytest.mark.parametrize("fall", FAELLE, ids=IDS)
def test_seite_laedt(lauf, fall):
    assert not lauf[fall.id].fehler, lauf[fall.id].fehler


@pruefung("Seiten", "Negativfall: fehlendes Label, „OK“ und Kontrast werden rot")
@pytest.mark.skipif(not SEITEN, reason=pruefer.OHNE_SEITEN)
def test_negativfall(lauf):
    ergebnis = lauf[NEGATIV]
    assert not ergebnis.fehler, ergebnis.fehler
    erwartet = re.search(r'data-hka-erwartet="([^"]*)"', pruefer.NEGATIVFALL).group(1).split(",")
    rot = {f"{r}:rot" for e in pruefer.AKTIV for _, b in rote_regeln(ergebnis, e) for r in [b["regel"]]}
    assert rot == set(erwartet), f"rot: {sorted(rot) or 'nichts'}, erwartet {erwartet}"


@pruefung("Seiten", "Ausnahmen aus tests/seiten.json greifen (Abschnitt „Ausnahmen“)")
def test_ausnahmen(request):
    alle = pruefer.ausnahmen()
    if not alle:
        return
    lauf = request.getfixturevalue("lauf")
    for a in alle:
        faelle = sorted(
            {fid for fid, e in lauf.items() if fid != NEGATIV for _, b in e.funde if b.get("ausnahme") == a["nr"]}
        )
        anzahl = sum(b.get("ausnahme") == a["nr"] for fid, e in lauf.items() if fid != NEGATIV for _, b in e.funde)
        wo = f"greift bei {anzahl} Befunden ({', '.join(faelle)})" if anzahl else "greift nicht"
        ausnahme(f"{a['nr']}. {a['regel']} · {a['seite']} · {a['element']} · {wo}\nBegründung: {a['begruendung']}")
        if not anzahl:
            warnung(request.node.nodeid, f"Ausnahme {a['nr']} ({a['regel']} {a['element']}) greift nicht: entfernen")


def _pruefung(eintrag: dict):
    regeln = eintrag["regeln"]

    @pruefung(eintrag["bereich"], eintrag["titel"], *regeln)
    @pytest.mark.parametrize("fall", FAELLE, ids=IDS)
    def test(lauf, fall, request):
        ergebnis = lauf[fall.id]
        if ergebnis.fehler:
            pytest.skip("Seite nicht geladen")
        funde = funde_zu(ergebnis, regeln)
        rot = rote_regeln(ergebnis, eintrag)
        if rot:
            pytest.fail(meldung(rot), pytrace=False)
        if funde:
            warnung(request.node.nodeid, meldung(funde))

    return test


# Eine Prüfung je aktivem Eintrag in tools/seiten/pruefungen.json (in beiden Golden Mastern gleich)
for _nummer, _eintrag in enumerate(pruefer.AKTIV, start=1):
    globals()[f"test_regel_{_nummer:02d}"] = _pruefung(_eintrag)
