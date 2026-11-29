"""Seitenprüfung im Browser (HKA-81): Chromium über Playwright, axe-core und die Regeln der HKA.

Die Prüfung selbst steht in tools/seiten/hka-regeln.js und ist in beiden Golden Mastern byte-gleich.
Dieses Modul startet nur den Browser, lädt die Skripte in die Seite und gibt die Befunde zurück.
Gleicher Aufbau wie tools/tests/seiten/pruefer.js im JavaScript-Golden-Master.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from pathlib import Path

from playwright.sync_api import Browser, Error, Page, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
SKRIPTE = ROOT / "tools" / "seiten"
BEISPIELE = Path(__file__).resolve().parent / "beispiele"
AXE_SHA256 = "20c09fe157a8a34a30e241aaa1fcdade657734f08ab379ecfbeb7d45cc46e878"
OHNE_BROWSER = "Chromium für Playwright fehlt. Einmal ausführen: make browser"


@contextlib.contextmanager
def browser() -> Iterator[Browser]:
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Error as exc:
            raise RuntimeError(f"{OHNE_BROWSER} ({str(exc).splitlines()[0]})") from None
        try:
            yield b
        finally:
            b.close()


def befunde(page: Page) -> list[dict]:
    """axe-core und hka-regeln.js in die geladene Seite bringen und prüfen."""
    page.add_script_tag(path=SKRIPTE / "axe.min.js")
    page.add_script_tag(path=SKRIPTE / "hka-regeln.js")
    return page.evaluate("hkaSeitenpruefung()")


def zeile(b: dict) -> str:
    """Ein Befund in einer Zeile: Regel, Element, Text, Meldung."""
    regel = b["regel"] or b["quelle"]
    text = f" „{b['text']}“" if b["text"] else ""
    return f"{regel}: {b['meldung']} · {b['element']}{text}"
