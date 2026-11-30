"""Selbsttest der Seitenprüfung (HKA-81): Beispielseiten mit genau einem Verstoß oder ohne Verstoß.

Jede Seite in beispiele/ nennt in <meta name="hka-erwartet"> die erwarteten Befunde als „Regel:Stufe“.
Rot muss die Prüfung bei einem Verstoß gegen eine muss-Regel werden, eine Warnung gibt es bei einer soll-Regel.
Die Beispielseiten prüfen alle Prüfungen, auch die noch nicht aktiven: Wer eine Prüfung einschaltet, weiß,
dass sie funktioniert. Welche aktiv sind, steht in tools/seiten/hka-regeln.js (BASIS) und pruefungen.json.
"""

import hashlib
import json
from pathlib import Path

import pytest
from common import JS_ROOT, pruefung
from pruefer import (
    AXE_SHA256,
    BEISPIELE,
    PRUEFUNGEN,
    ROOT,
    SKRIPTE,
    Ergebnis,
    abgleich,
    ausnahme_fehler,
    befunde,
    passt,
    pruefe_zustaende,
    zeile,
)

SEITEN = sorted(BEISPIELE.glob("*.html"))


@pruefung("Prüfregeln", "axe-core unverändert (SHA-256 wie in tools/seiten/README.md)")
def test_axe_unveraendert():
    assert hashlib.sha256((SKRIPTE / "axe.min.js").read_bytes()).hexdigest() == AXE_SHA256
    assert AXE_SHA256 in (SKRIPTE / "README.md").read_text(encoding="utf-8")


@pruefung("Prüfregeln", "Beispielseiten: genau die erwarteten Befunde")
@pytest.mark.parametrize("seite", SEITEN, ids=lambda p: p.stem)
def test_beispielseite(browser, seite):
    page = browser.new_page()
    try:
        page.set_content(seite.read_text(encoding="utf-8"))
        erwartet = {e for e in (page.get_attribute('meta[name="hka-erwartet"]', "content") or "").split(",") if e}
        gefunden = befunde(page, alle=True)  # auch die noch nicht aktiven Prüfungen
    finally:
        page.close()
    ist = {f"{b['regel']}:{b['stufe']}" for b in gefunden}
    details = "; ".join(zeile(b) for b in gefunden)
    assert ist == erwartet, f"erwartet {sorted(erwartet) or 'keine'}, gefunden {sorted(ist) or 'keine'}: {details}"


@pruefung("Prüfregeln", "Ein Befund nennt Element und Meldung")
def test_befund_nennt_element(browser):
    page = browser.new_page()
    try:
        page.set_content((BEISPIELE / "knopf-ok.html").read_text(encoding="utf-8"))
        [befund] = befunde(page)
    finally:
        page.close()
    assert befund["element"] == "main > form > div.actions > button.btn.btn--primary"
    assert befund["text"] == "OK" and befund["quelle"] == "hka"


@pruefung("Prüfregeln", "Aktive Prüfungen: BASIS in hka-regeln.js passt zu pruefungen.json")
def test_basis_wie_pruefungen(browser):
    page = browser.new_page()
    try:
        page.add_script_tag(path=SKRIPTE / "hka-regeln.js")
        basis, axe_regel = page.evaluate("[hkaSeitenpruefung.basis, hkaSeitenpruefung.axeRegel]")
    finally:
        page.close()
    regeln_basis = {axe_regel.get(p[4:]) if p.startswith("axe:") else p[4:] for p in basis}
    regeln_aktiv = {r for e in PRUEFUNGEN if e["aktiv"] for r in e["regeln"]}
    assert None not in regeln_basis, f"axe-Regel in BASIS ohne Regel der HKA: {basis}"
    assert regeln_basis == regeln_aktiv, f"BASIS {sorted(regeln_basis)}, pruefungen.json {sorted(regeln_aktiv)}"


# Eigener Zustand wie in tests/seiten.json: erst ausfüllen, dann klicken, dann warten
WEITER = {
    "name": "Weiter mit Name",
    "schritte": [{"fuelle": "#name", "wert": "Erika"}, {"klick": "#weiter"}, {"warte": "#ohne-label"}],
}


@pruefung("Prüfregeln", "Zustände: Dialoge und Schritte aus tests/seiten.json werden geprüft")
def test_zustaende(browser):
    html = (BEISPIELE / "zustaende.html").read_text(encoding="utf-8")
    page = browser.new_page()
    ergebnis = Ergebnis()
    try:
        page.set_content(html)
        pruefe_zustaende(page, lambda: page.set_content(html), [WEITER], ergebnis)
    finally:
        page.close()
    assert ergebnis.zustaende == ["Seite", "Dialog frage", "Weiter mit Name"], ergebnis.zustaende
    ist = {(z, b["regel"], b["stufe"]) for z, b in ergebnis.funde}
    assert ist == {("Dialog frage", "R-A11Y-3", "rot"), ("Weiter mit Name", "R-A11Y-3", "rot")}, sorted(ist)


@pruefung("Prüfregeln", "Seitenliste: Adressen passen zu Routen mit Parametern")
@pytest.mark.parametrize(
    ("route", "pfad", "erwartet"),
    [
        ("/", "/", True),
        ("/noten", "/noten?semester=2", True),
        ("/noten/{id}", "/noten/7", True),
        ("/noten/:id", "/noten/7", True),
        ("/noten/{id}", "/noten", False),
        ("/noten", "/kurse", False),
    ],
    ids=lambda x: str(x),
)
def test_passt(route, pfad, erwartet):
    assert passt(route, pfad) is erwartet


@pruefung("Prüfregeln", "Seitenliste: fehlende Seite und Eintrag ohne Route werden gemeldet")
def test_abgleich():
    daten = {"seiten": [{"pfad": "/"}, {"pfad": "/alt"}], "keine_seiten": {"/export.csv": "liefert CSV"}}
    probleme = abgleich(daten, ["/", "/export.csv", "/noten", "/noten/{id}"])
    assert [p.split(" (")[0] for p in probleme] == [
        "Seite /noten fehlt in tests/seiten.json",
        "Seite /noten/{id} fehlt in tests/seiten.json",
        "Eintrag /alt in tests/seiten.json passt zu keiner GET-Route der App",
    ], probleme
    assert "mit einer Beispieladresse" in probleme[1]


@pruefung("Prüfregeln", "Ausnahme deckt den Befund an ihrem Element, nicht andere")
def test_ausnahme_im_browser(browser):
    page = browser.new_page()
    try:
        page.set_content((BEISPIELE / "knopf-ok.html").read_text(encoding="utf-8"))
        passend = befunde(page, ausnahmen=[{"nr": 1, "regel": "R-UI-3", "element": ".actions"}])
        andere_regel = befunde(page, ausnahmen=[{"nr": 2, "regel": "R-A11Y-1", "element": ".actions"}])
        falscher_selektor = befunde(page, ausnahmen=[{"nr": 3, "regel": "R-UI-3", "element": "[[kaputt"}])
    finally:
        page.close()
    assert [b["ausnahme"] for b in passend] == [1]
    assert [b["ausnahme"] for b in andere_regel] == [None]
    assert [b["ausnahme"] for b in falscher_selektor] == [None]


AUSNAHME = {"regel": "R-A11Y-1", "seite": "/", "element": ".hinweis", "begruendung": "Farbe vom Amt vorgegeben"}


@pruefung("Prüfregeln", "Ausnahme nur mit Begründung, Regel, Seite und einzelnem Element")
@pytest.mark.parametrize(
    ("aenderung", "erwartet"),
    [
        ({}, ""),
        ({"begruendung": ""}, "Begründung fehlt"),
        ({"begruendung": "weil"}, "Begründung fehlt oder ist zu kurz"),
        ({"regel": "R-UI-4"}, "Regel wird nicht geprüft"),
        ({"seite": "/fehlt"}, "Seite steht nicht unter"),
        ({"element": "body"}, "ist die ganze Seite"),
        ({"element": ""}, "element fehlt"),
        ({"global": True}, "unbekannte Felder global"),
    ],
    ids=[
        "gültig",
        "ohne Begründung",
        "Begründung zu kurz",
        "Regel nicht aktiv",
        "Seite fehlt",
        "ganze Seite",
        "ohne Element",
        "globaler Schalter",
    ],
)
def test_ausnahme_fehler(aenderung, erwartet):
    probleme = ausnahme_fehler(1, {**AUSNAHME, **aenderung}, ["/"])
    if erwartet:
        assert any(erwartet in p for p in probleme), probleme
    else:
        assert probleme == []


# ── Gleichlauf mit dem JavaScript-Golden-Master ──────────────────────────────

js = pytest.mark.skipif(not JS_ROOT.is_dir(), reason="awp-hka-gold-js liegt nicht neben diesem Repository")


@pruefung("Gleichlauf mit JavaScript", "Regeln, axe-core und Beispielseiten byte-gleich")
@js
def test_byte_gleich():
    dateien = sorted(SKRIPTE.iterdir()) + SEITEN
    for datei in dateien:
        rel = datei.relative_to(ROOT)
        andere = JS_ROOT / rel
        assert andere.is_file(), f"{rel} fehlt im JavaScript-Golden-Master"
        assert datei.read_bytes() == andere.read_bytes(), f"{rel} ist im JavaScript-Golden-Master anders"


@pruefung("Gleichlauf mit JavaScript", "Playwright nutzt dieselbe Chromium-Revision")
@js
def test_chromium_revision():
    import playwright

    def chromium(datei: Path) -> str:
        browsers = json.loads(datei.read_text(encoding="utf-8"))["browsers"]
        return next(b["revision"] for b in browsers if b["name"] == "chromium")

    andere = JS_ROOT / "node_modules" / "playwright-core" / "browsers.json"
    if not andere.is_file():
        pytest.skip("node_modules fehlt im JavaScript-Golden-Master (npm ci)")
    eigene = chromium(Path(playwright.__file__).parent / "driver" / "package" / "browsers.json")
    assert eigene == chromium(andere), f"Python Chromium {eigene}, JavaScript {chromium(andere)}: Versionen abstimmen"
