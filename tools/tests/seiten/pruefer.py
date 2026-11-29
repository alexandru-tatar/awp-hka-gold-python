"""Seitenprüfung im Browser (HKA-81): Chromium über Playwright, axe-core und die Regeln der HKA.

Die Prüfung selbst steht in tools/seiten/hka-regeln.js und ist in beiden Golden Mastern byte-gleich.
Dieses Modul startet die App im Entwicklungsmodus (wie make dev: Test-Anmeldung, Fake-Schnittstellen,
Kit-CSS des Portals), meldet je Seite aus tests/seiten.json die Testpersonen an, öffnet die Seite auf Deutsch
und Englisch und sammelt die Befunde: für die Seite selbst, für jeden Dialog, den ein Knopf mit
data-dialog-open öffnet, und für jeden Zustand, den die App in tests/seiten.json beschreibt.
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
SEITENLISTE = ROOT / "tests" / "seiten.json"
AXE_SHA256 = "20c09fe157a8a34a30e241aaa1fcdade657734f08ab379ecfbeb7d45cc46e878"
OHNE_BROWSER = "Chromium für Playwright fehlt. Einmal ausführen: make browser"
OHNE_SEITEN = "keine Seiten: tests/seiten.json fehlt oder ist fehlerhaft (siehe Seitenliste)"
SPRACHEN = {"de": "de-DE", "en": "en-GB"}
PRUEFUNGEN = json.loads((SKRIPTE / "pruefungen.json").read_text(encoding="utf-8"))
AKTIV = [p for p in PRUEFUNGEN if p["aktiv"]]  # erste Version: nur diese Prüfungen (HKA-81)
NEGATIVFALL = (SKRIPTE / "negativfall.html").read_text(encoding="utf-8")
# Adressen, die keine Seiten der App sind
KEINE_SEITE = ("/healthz", "/__dev", "/_sdk/")


@dataclass
class Fall:
    """Eine Seite in einer Sprache, angemeldet als eine Testperson, mit den eigenen Zuständen aus tests/seiten.json."""

    pfad: str
    sprache: str
    person: str
    zustaende: list[dict] = field(default_factory=list)
    mit_person: bool = False  # mehrere Personen für diese Seite: Person im Namen des Falls
    ausnahmen: list[dict] = field(default_factory=list)  # [{nr, regel, element}] für diese Seite

    @property
    def id(self) -> str:
        return f"{self.sprache} {self.pfad}" + (f" ({self.person})" if self.mit_person else "")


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


def befunde(page: Page, alle: bool = False, ausnahmen: list[dict] = (), markieren: bool = False) -> list[dict]:
    """axe-core und hka-regeln.js in die geladene Seite bringen und prüfen (alle: auch nicht aktive Prüfungen)."""
    page.add_script_tag(path=SKRIPTE / "axe.min.js")
    page.add_script_tag(path=SKRIPTE / "hka-regeln.js")
    optionen = {"alle": alle, "ausnahmen": list(ausnahmen), "markieren": markieren}
    return page.evaluate("optionen => hkaSeitenpruefung(optionen)", optionen)


def zeile(b: dict) -> str:
    """Ein Befund in einer Zeile: Regel, Element, Text, Meldung."""
    regel = b["regel"] or b["quelle"]
    text = f" „{b['text']}“" if b["text"] else ""
    return f"{regel}: {b['meldung']} · {b['element']}{text}"


# ── App ──────────────────────────────────────────────────────────────────────


def routen() -> list[str]:
    """GET-Adressen der App (ohne /healthz, /__dev, /_sdk); Parameter in der Form {name}."""
    from starlette.routing import Route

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
        if isinstance(r, Route) and "GET" in (r.methods or ()) and not r.path.startswith(KEINE_SEITE)
    ]
    return sorted(set(pfade))


def personen() -> list[str]:
    from platform_sdk.devshim import TEST_PERSONS

    return [p["sub"] for p in TEST_PERSONS]


def passt(route: str, pfad: str) -> bool:
    """Passt die Adresse aus tests/seiten.json zur Route? Parameter ({id} oder :id) stehen für einen Abschnitt."""
    teile, soll = route.strip("/").split("/"), pfad.split("?")[0].strip("/").split("/")
    return len(teile) == len(soll) and all(t[:1] in ("{", ":") or t == s for t, s in zip(teile, soll, strict=True))


SCHRITTE = {"klick": set(), "fuelle": {"wert"}, "warte": set()}


def _schritt_fehler(schritt) -> str:
    if not isinstance(schritt, dict):
        return "ist kein Objekt"
    art = [k for k in SCHRITTE if k in schritt]
    if len(art) != 1:
        return f"braucht genau eins von {', '.join(SCHRITTE)}"
    fremd = set(schritt) - {art[0]} - SCHRITTE[art[0]]
    if fremd:
        return f"hat unbekannte Felder {', '.join(sorted(fremd))}"
    if not isinstance(schritt[art[0]], str) or not schritt[art[0]]:
        return f"„{art[0]}“ braucht einen CSS-Selektor"
    return ""


def seitenliste() -> tuple[dict, list[str]]:
    """tests/seiten.json lesen und prüfen; liefert die Liste und die Probleme (leer, wenn alles passt)."""
    rel = SEITENLISTE.relative_to(ROOT)
    if not SEITENLISTE.is_file():
        return {}, [f"{rel} fehlt: jede Seite der App dort eintragen (siehe README)"]
    try:
        daten = json.loads(SEITENLISTE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {}, [f"{rel} ist kein gültiges JSON (Zeile {exc.lineno}: {exc.msg})"]
    probleme = []
    if not isinstance(daten, dict) or not isinstance(daten.get("seiten"), list):
        return {}, [f"{rel} braucht eine Liste „seiten“"]
    fremd = set(daten) - {"seiten", "keine_seiten", "ausnahmen"}
    if fremd:
        probleme.append(f"{rel}: unbekannte Felder {', '.join(sorted(fremd))}")
    bekannt = personen()
    for nr, seite in enumerate(daten["seiten"], start=1):
        name = f"Seite {nr}"
        if not isinstance(seite, dict) or not str(seite.get("pfad", "")).startswith("/"):
            probleme.append(f"{name}: „pfad“ fehlt oder beginnt nicht mit /")
            continue
        name = f"Seite {seite['pfad']}"
        fremd = set(seite) - {"pfad", "personen", "zustaende"}
        if fremd:
            probleme.append(f"{name}: unbekannte Felder {', '.join(sorted(fremd))}")
        if not isinstance(seite.get("personen", []), list) or not isinstance(seite.get("zustaende", []), list):
            probleme.append(f"{name}: „personen“ und „zustaende“ sind Listen")
            continue
        for person in seite.get("personen", []):
            if person not in bekannt:
                probleme.append(f"{name}: Testperson {person} gibt es nicht (bekannt: {', '.join(bekannt)})")
        for zustand in seite.get("zustaende", []):
            if not isinstance(zustand, dict) or not zustand.get("name") or not zustand.get("schritte"):
                probleme.append(f"{name}: Zustand braucht „name“ und „schritte“")
                continue
            for schritt in zustand["schritte"]:
                fehler = _schritt_fehler(schritt)
                if fehler:
                    probleme.append(f"{name}, Zustand „{zustand['name']}“: Schritt {fehler}")
    keine = daten.get("keine_seiten", {})
    if not isinstance(keine, dict):
        probleme.append(f'{rel}: „keine_seiten“ ist ein Objekt {{"/pfad": "Grund"}}')
    else:
        probleme += [f"keine_seiten {p}: Grund fehlt" for p, grund in keine.items() if not str(grund).strip()]
    ausnahmen = daten.get("ausnahmen", [])
    if not isinstance(ausnahmen, list):
        probleme.append(f"{rel}: „ausnahmen“ ist eine Liste")
    else:
        seiten = [s.get("pfad") for s in daten["seiten"] if isinstance(s, dict)]
        probleme += [f for nr, a in enumerate(ausnahmen, start=1) for f in ausnahme_fehler(nr, a, seiten)]
    return daten, probleme


AUSNAHME_FELDER = ("regel", "seite", "element", "begruendung")
GANZE_SEITE = {"*", "html", "body", ":root"}  # kein globaler Schalter: eine Ausnahme gilt für ein Element
MIN_BEGRUENDUNG = 10


def ausnahme_fehler(nr: int, a, seiten: list[str]) -> list[str]:
    """Probleme einer Ausnahme aus tests/seiten.json (leer, wenn sie gültig ist)."""
    if not isinstance(a, dict):
        return [f"Ausnahme {nr}: ist kein Objekt mit {', '.join(AUSNAHME_FELDER)}"]
    name = f"Ausnahme {nr} ({a.get('regel', '?')} auf {a.get('seite', '?')})"
    probleme = []
    fremd = set(a) - set(AUSNAHME_FELDER)
    if fremd:
        probleme.append(f"{name}: unbekannte Felder {', '.join(sorted(fremd))}")
    fehlt = [f for f in AUSNAHME_FELDER[:3] if not isinstance(a.get(f), str) or not a[f].strip()]
    if fehlt:
        probleme.append(f"{name}: {', '.join(fehlt)} fehlt")
    begruendung = a.get("begruendung")
    if not isinstance(begruendung, str) or len(begruendung.strip()) < MIN_BEGRUENDUNG:
        probleme.append(f"{name}: Begründung fehlt oder ist zu kurz (Pflicht, mindestens {MIN_BEGRUENDUNG} Zeichen)")
    aktiv = sorted({r for e in AKTIV for r in e["regeln"]})
    if isinstance(a.get("regel"), str) and a["regel"] and a["regel"] not in aktiv:
        probleme.append(f"{name}: Regel wird nicht geprüft (geprüft: {', '.join(aktiv)})")
    if isinstance(a.get("seite"), str) and a["seite"] and a["seite"] not in seiten:
        probleme.append(f"{name}: Seite steht nicht unter „seiten“")
    if isinstance(a.get("element"), str) and a["element"].strip() in GANZE_SEITE:
        probleme.append(f"{name}: Element „{a['element']}“ ist die ganze Seite; eine Ausnahme gilt für ein Element")
    return probleme


def ausnahmen() -> list[dict]:
    """Die Ausnahmen aus tests/seiten.json, je mit nr (ab 1); leer, wenn die Liste fehlerhaft ist."""
    daten, probleme = seitenliste()
    return [] if probleme else [{"nr": nr, **a} for nr, a in enumerate(daten.get("ausnahmen", []), start=1)]


def abgleich(daten: dict, routen_: list[str]) -> list[str]:
    """Jede GET-Route steht in tests/seiten.json (als Seite oder unter keine_seiten), jeder Eintrag hat eine Route."""
    rel = SEITENLISTE.relative_to(ROOT)
    seiten = [s["pfad"] for s in daten.get("seiten", []) if isinstance(s, dict) and "pfad" in s]
    keine = list(daten.get("keine_seiten", {}) or {})
    probleme = []
    for route in routen_:
        if route in keine or any(passt(route, p) for p in seiten):
            continue
        wie = "mit einer Beispieladresse " if any(t[:1] in ("{", ":") for t in route.split("/")) else ""
        wohin = f"{wie}unter „seiten“ eintragen oder unter „keine_seiten“ mit Grund"
        probleme.append(f"Seite {route} fehlt in {rel} ({wohin})")
    for pfad in seiten + keine:
        if not any(passt(r, pfad) for r in routen_):
            probleme.append(f"Eintrag {pfad} in {rel} passt zu keiner GET-Route der App")
    return probleme


def faelle() -> list[Fall]:
    """Je Seite aus tests/seiten.json, Sprache und Person ein Fall (ohne gültige Liste: keine Fälle)."""
    daten, probleme = seitenliste()
    if probleme:
        return []
    standard = personen()[:1]
    alle_ausnahmen = ausnahmen()
    aus = []
    for seite in daten["seiten"]:
        leute = seite.get("personen") or standard
        hier = [{k: a[k] for k in ("nr", "regel", "element")} for a in alle_ausnahmen if a["seite"] == seite["pfad"]]
        for person in leute:
            for sprache in SPRACHEN:
                zustaende = seite.get("zustaende", [])
                aus.append(Fall(seite["pfad"], sprache, person, zustaende, len(leute) > 1, hier))
    return aus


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


def _dialoge(page: Page) -> Iterator[str]:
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


def _schritt(page: Page, schritt: dict) -> None:
    if "klick" in schritt:
        page.click(schritt["klick"], timeout=3000)
    elif "fuelle" in schritt:
        page.fill(schritt["fuelle"], str(schritt.get("wert", "")), timeout=3000)
    else:
        page.wait_for_selector(schritt["warte"], timeout=3000)


def pruefe_zustaende(page: Page, laden, eigene: list[dict], ergebnis: Ergebnis, ausnahmen: list[dict] = ()) -> None:
    """Geladene Seite und ihre Dialoge prüfen, dann jeden eigenen Zustand: neu laden, Schritte, prüfen."""
    for zustand in _dialoge(page):
        ergebnis.zustaende.append(zustand)
        ergebnis.funde += [(zustand, befund) for befund in befunde(page, ausnahmen=ausnahmen)]
    for eigener in eigene:
        laden()
        for schritt in eigener["schritte"]:
            try:
                _schritt(page, schritt)
            except Error as exc:
                was = json.dumps(schritt, ensure_ascii=False)
                raise RuntimeError(f"Zustand „{eigener['name']}“: Schritt {was} gescheitert: {exc}") from None
        ergebnis.zustaende.append(eigener["name"])
        ergebnis.funde += [(eigener["name"], befund) for befund in befunde(page, ausnahmen=ausnahmen)]


def _einbauen(context, url: str, html: str) -> None:
    """Die Antwort der App für diese Adresse holen und html vor </main> einbauen (Negativfall)."""

    def umleiten(route) -> None:
        antwort = route.fetch()
        route.fulfill(response=antwort, body=antwort.text().replace("</main>", html + "</main>", 1))

    context.route(url, umleiten)


def pruefe(b: Browser, basis: str, fall: Fall, einbauen: str = "") -> Ergebnis:
    ergebnis = Ergebnis()
    sprache = SPRACHEN[fall.sprache]
    context = b.new_context(locale=sprache, extra_http_headers={"Accept-Language": f"{sprache},{fall.sprache};q=0.9"})
    try:
        _anmelden(context, basis, fall.person)
        if einbauen:
            _einbauen(context, basis + fall.pfad, einbauen)
        page = context.new_page()
        antwort = page.goto(basis + fall.pfad, wait_until="load")
        typ = antwort.headers.get("content-type", "") if antwort else ""
        if antwort is None or antwort.status != 200 or not typ.startswith("text/html"):
            status = antwort.status if antwort else "keine Antwort"
            ergebnis.fehler = f"Status {status}, {typ or 'ohne Content-Type'}"
            return ergebnis
        laden = lambda: page.goto(basis + fall.pfad, wait_until="load")  # noqa: E731
        pruefe_zustaende(page, laden, fall.zustaende, ergebnis, fall.ausnahmen)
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
            stufe = f"Ausnahme {b['ausnahme']}" if b.get("ausnahme") is not None else b["stufe"]
            spalten = [fall_id, zustand, stufe, regel, element, b["meldung"]]
            zeilen.append("| " + " | ".join(s.replace("|", "\\|") for s in spalten) + " |")
    if len(zeilen) == kopf:
        zeilen.append("| – | – | – | – | – | keine Befunde |")
    datei = ROOT / "build" / "pruefberichte" / "seiten-befunde-aktuell.md"
    datei.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    return datei
