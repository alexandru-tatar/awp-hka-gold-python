"""Seitenprüfung im Browser (HKA-81): Chromium über Playwright, axe-core und die Regeln der HKA.

Die Prüfung selbst steht in tools/seiten/hka-regeln.js und ist in beiden Golden Mastern byte-gleich.
Dieses Modul startet die App im Entwicklungsmodus (wie make dev: Test-Anmeldung, Fake-Schnittstellen,
Kit-CSS des Portals), meldet eine Testperson an, öffnet jede Seite auf Deutsch und Englisch und sammelt
die Befunde: für die Seite selbst und für jeden Dialog, den ein Knopf mit data-dialog-open öffnet.
Gleicher Aufbau wie tools/tests/seiten/pruefer.js im JavaScript-Golden-Master.
"""

from __future__ import annotations

import contextlib
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import Browser, Error, Page, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
SKRIPTE = ROOT / "tools" / "seiten"
BEISPIELE = Path(__file__).resolve().parent / "beispiele"
LOG = ROOT / "build" / "pruefberichte" / "seiten-app.log"
AXE_SHA256 = "20c09fe157a8a34a30e241aaa1fcdade657734f08ab379ecfbeb7d45cc46e878"
OHNE_BROWSER = "Chromium für Playwright fehlt. Einmal ausführen: make browser"
SPRACHEN = {"de": "de-DE", "en": "en-GB"}
PRUEFUNGEN = json.loads((SKRIPTE / "pruefungen.json").read_text(encoding="utf-8"))
# Adressen, die keine Seiten der App sind
KEINE_SEITE = ("/healthz", "/__dev", "/_sdk/")


@dataclass
class Fall:
    """Eine Seite in einer Sprache, angemeldet als eine Testperson."""

    pfad: str
    sprache: str
    person: str

    @property
    def id(self) -> str:
        return f"{self.sprache} {self.pfad}"


@dataclass
class Ergebnis:
    fehler: str = ""  # Seite nicht geladen
    zustaende: list[str] = field(default_factory=list)  # geprüft: "Seite", "Dialog <id>" …
    funde: list[tuple[str, dict]] = field(default_factory=list)  # (Zustand, Befund)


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


# ── App ──────────────────────────────────────────────────────────────────────


def routen() -> list[str]:
    """GET-Adressen der App ohne Parameter, wie die Konformitätsprüfung sie findet (ohne /healthz, /__dev, /_sdk)."""
    from fastapi.routing import APIRoute

    os.environ.pop("PORTAL_DEV", None)
    os.environ.setdefault("PORTAL_ENV", "test")
    from app.main import app

    def flach(liste) -> list:
        aus = []
        for r in liste:
            innen = getattr(r, "original_router", None)
            aus += flach(innen.routes) if innen is not None else [r]
        return aus

    pfade = [
        r.path
        for r in flach(app.routes)
        if isinstance(r, APIRoute) and "GET" in r.methods and "{" not in r.path and not r.path.startswith(KEINE_SEITE)
    ]
    return sorted(set(pfade))


def personen() -> list[str]:
    from platform_sdk.devshim import TEST_PERSONS

    return [p["sub"] for p in TEST_PERSONS]


def faelle() -> list[Fall]:
    person = personen()[0]
    return [Fall(pfad, sprache, person) for pfad in routen() for sprache in SPRACHEN]


def _freier_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def app() -> Iterator[str]:
    """App wie mit make dev starten (eigener Prozess, freier Port); liefert die Basisadresse."""
    port = _freier_port()
    env = {**os.environ, "PORTAL_DEV": "1", "PORTAL_ENV": "development"}
    env.pop("PORTAL_BASE_PATH", None)
    befehl = [sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", "src", "--host", "127.0.0.1"]
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen([*befehl, "--port", str(port)], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    basis = f"http://127.0.0.1:{port}"
    try:
        _warte_auf(basis, proc)
        yield basis
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def _warte_auf(basis: str, proc: subprocess.Popen, sekunden: float = 30) -> None:
    ende = time.monotonic() + sekunden
    while time.monotonic() < ende:
        if proc.poll() is not None:
            break
        try:
            with urllib.request.urlopen(f"{basis}/healthz", timeout=2) as antwort:
                if antwort.status == 200:
                    return
        except OSError:
            time.sleep(0.2)
    rest = LOG.read_text(encoding="utf-8").strip().splitlines()[-1:] if LOG.exists() else []
    raise RuntimeError(f"App startet nicht im Entwicklungsmodus ({' '.join(rest) or 'keine Ausgabe'}); Log: {LOG}")


# ── Durchlauf ────────────────────────────────────────────────────────────────


def _anmelden(context, basis: str, person: str) -> None:
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    daten = urlencode({"sub": person, "roles": manifest.get("roles", [])}, doseq=True)
    antwort = context.request.post(
        f"{basis}/__dev/login", data=daten, headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    if not antwort.ok:
        raise RuntimeError(f"Test-Anmeldung als {person} gescheitert: Status {antwort.status}")


def _zustaende(page: Page) -> Iterator[str]:
    """Die Seite selbst, dann jeder Dialog, den ein sichtbarer Knopf mit data-dialog-open öffnet."""
    yield "Seite"
    for ziel in page.eval_on_selector_all("[data-dialog-open]", "els => els.map(e => e.dataset.dialogOpen)"):
        knopf = page.locator(f'[data-dialog-open="{ziel}"]').first
        if not knopf.is_visible():
            continue
        knopf.click()
        page.wait_for_selector(f"dialog#{ziel}[open]", timeout=3000)
        yield f"Dialog {ziel}"
        page.keyboard.press("Escape")
        page.wait_for_selector(f"dialog#{ziel}:not([open])", state="attached", timeout=3000)


def pruefe(b: Browser, basis: str, fall: Fall) -> Ergebnis:
    ergebnis = Ergebnis()
    sprache = SPRACHEN[fall.sprache]
    context = b.new_context(locale=sprache, extra_http_headers={"Accept-Language": f"{sprache},{fall.sprache};q=0.9"})
    try:
        _anmelden(context, basis, fall.person)
        page = context.new_page()
        antwort = page.goto(basis + fall.pfad, wait_until="load")
        typ = antwort.headers.get("content-type", "") if antwort else ""
        if antwort is None or antwort.status != 200 or not typ.startswith("text/html"):
            status = antwort.status if antwort else "keine Antwort"
            ergebnis.fehler = f"Status {status}, {typ or 'ohne Content-Type'}"
            return ergebnis
        for zustand in _zustaende(page):
            ergebnis.zustaende.append(zustand)
            ergebnis.funde += [(zustand, befund) for befund in befunde(page)]
    except (Error, RuntimeError) as exc:
        ergebnis.fehler = str(exc).splitlines()[0]
    finally:
        context.close()
    return ergebnis


def schreibe_befunde(ergebnisse: dict[str, Ergebnis]) -> Path:
    """Alle Befunde in einer Liste (der Prüfbericht nennt je Fall nur den ersten)."""
    zeilen = ["# Befunde der Seitenprüfung", "", "## Geprüft", ""]
    zeilen += [f"- {fall_id}: {', '.join(e.zustaende) or 'nicht geladen'}" for fall_id, e in ergebnisse.items()]
    zeilen += ["", "## Befunde", ""]
    kopf = len(zeilen) + 2
    zeilen += ["| Sprache und Seite | Zustand | Stufe | Regel | Element | Meldung |", "| --- " * 6 + "|"]
    for fall_id, e in ergebnisse.items():
        if e.fehler:
            zeilen.append(f"| {fall_id} | – | rot | – | – | Seite nicht geprüft: {e.fehler} |")
        for zustand, b in e.funde:
            element = f"`{b['element']}`" + (f" „{b['text']}“" if b["text"] else "")
            regel = b["regel"] or b["quelle"]
            spalten = [fall_id, zustand, b["stufe"], regel, element, b["meldung"]]
            zeilen.append("| " + " | ".join(s.replace("|", "\\|") for s in spalten) + " |")
    if len(zeilen) == kopf:
        zeilen.append("| – | – | – | – | – | keine Befunde |")
    datei = ROOT / "build" / "pruefberichte" / "seiten-befunde-aktuell.md"
    datei.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    return datei
