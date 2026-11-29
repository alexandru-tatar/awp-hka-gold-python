"""Selbsttest der Seitenprüfung (HKA-81): Beispielseiten mit genau einem Verstoß oder ohne Verstoß.

Jede Seite in beispiele/ nennt in <meta name="hka-erwartet"> die erwarteten Befunde als „Regel:Stufe“.
Rot muss die Prüfung bei einem Verstoß gegen eine muss-Regel werden, eine Warnung gibt es bei einer soll-Regel.
"""

import hashlib

import pytest
from common import JS_ROOT, pruefung
from pruefer import AXE_SHA256, BEISPIELE, ROOT, SKRIPTE, befunde, zeile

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
        gefunden = befunde(page)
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
