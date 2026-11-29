"""Seitenprüfung der App (HKA-81): jede Seite im Entwicklungsmodus mit Fake-Daten, auf Deutsch und Englisch.

Die App startet wie mit make dev. Für jede Seite prüft der Browser die Seite selbst und jeden Dialog,
den ein Knopf mit data-dialog-open öffnet (pruefer.py). Je Regel gibt es eine Prüfung mit einem Fall je
Seite und Sprache. Rot: muss-Regeln und axe-Funde serious/critical. Warnung: soll-Regeln (R-UI-4, R-DES-5)
und axe-Funde moderate/minor; sie stehen im Bericht mit „!“, der Lauf bleibt grün.
Alle Befunde stehen zusätzlich in build/pruefberichte/seiten-befunde-aktuell.md.
"""

import pruefer
import pytest
from common import pruefung
from report import warnung

FAELLE = pruefer.faelle()
IDS = [f.id for f in FAELLE]


@pytest.fixture(scope="session")
def lauf(browser) -> dict[str, pruefer.Ergebnis]:
    with pruefer.app() as basis:
        ergebnisse = {f.id: pruefer.pruefe(browser, basis, f) for f in FAELLE}
    pruefer.schreibe_befunde(ergebnisse)
    return ergebnisse


def meldung(funde: list[tuple[str, dict]]) -> str:
    zustand, befund = funde[0]
    weitere = f" (+{len(funde) - 1} weitere)" if len(funde) > 1 else ""
    return f"{zustand}: {pruefer.zeile(befund)}{weitere}"


@pruefung("Seiten", "Jede Seite lädt im Entwicklungsmodus (Status 200, HTML)")
@pytest.mark.parametrize("fall", FAELLE, ids=IDS)
def test_seite_laedt(lauf, fall):
    assert not lauf[fall.id].fehler, lauf[fall.id].fehler


def _pruefung(eintrag: dict):
    regeln = eintrag["regeln"]

    @pruefung(eintrag["bereich"], eintrag["titel"], *regeln)
    @pytest.mark.parametrize("fall", FAELLE, ids=IDS)
    def test(lauf, fall, request):
        ergebnis = lauf[fall.id]
        if ergebnis.fehler:
            pytest.skip("Seite nicht geladen")
        funde = [(z, b) for z, b in ergebnis.funde if (b["regel"] in regeln if regeln else b["regel"] is None)]
        rot = [x for x in funde if x[1]["stufe"] == "rot"]
        if rot:
            pytest.fail(meldung(rot), pytrace=False)
        if funde:
            warnung(request.node.nodeid, meldung(funde))

    return test


# Eine Prüfung je Eintrag in tools/seiten/pruefungen.json (in beiden Golden Mastern gleich)
for _nummer, _eintrag in enumerate(pruefer.PRUEFUNGEN, start=1):
    globals()[f"test_regel_{_nummer:02d}"] = _pruefung(_eintrag)
