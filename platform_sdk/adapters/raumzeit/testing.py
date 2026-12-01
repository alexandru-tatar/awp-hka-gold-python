"""Raumzeit für Tests der App: Studiengänge, Fachsemester und wöchentliche Termine im Speicher, ohne Adapter.

Verhält sich wie der Raumzeit-Adapter (gleiche Antworten, gleiche Fehlertypen). Ohne Angaben gelten die Testdaten
aus ``fixtures/testdaten.json``; dieselben nutzt ``make dev`` ohne Adapter.

Beispiel (pytest)::

    from platform_sdk.adapters.raumzeit import errors
    from platform_sdk.adapters.raumzeit.testing import FakeRaumzeit

    fake = FakeRaumzeit().install(portal)            # Testdaten aus fixtures/testdaten.json
    fake.fail = (423, errors.NOT_RELEASED)           # nächster Aufruf scheitert so
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from ...context import current_user
from ...errors import AdapterError
from ..transport import BACKEND_UNAVAILABLE, NO_USER_CONTEXT
from .client import RaumzeitClient
from .errors import NOT_FOUND, NOT_RELEASED

TESTDATEN = Path(__file__).parent / "fixtures" / "testdaten.json"
_SEMESTERS = re.compile(r"/raumzeit/studiengaenge/([^/]+)/fachsemester")
_PLAN = re.compile(r"/raumzeit/plaene/(fachsemester|raum)/([^/]+)")


class FakeRaumzeit:
    """``daten`` wie ``fixtures/testdaten.json``: ``fakultaeten``, ``studiengaenge``, ``fachsemester`` (Studiengang → Namen),
    ``raeume``, ``nicht_freigegeben`` (Fachsemester und Räume, deren Plan mit 423 scheitert) und ``termine`` (mit
    ``wochentag``, 0 = Montag; sie gelten jede Woche). ``heute`` gilt, wenn kein Datum übergeben wird.
    ``fail = (status, type)`` wie bei FakeBwSync: dann scheitert jeder Aufruf so.
    """

    def __init__(self, daten: dict[str, Any] | None = None, *, heute: date | None = None) -> None:
        self.daten = daten if daten is not None else json.loads(TESTDATEN.read_text(encoding="utf-8"))
        self.heute = heute
        self.calls: list[tuple[str, str, Any]] = []
        self.fail: tuple[int, str | None] | None = None
        self._installed: tuple[Any, Any] | None = None

    def client(self) -> RaumzeitClient:
        return RaumzeitClient(self)

    def install(self, portal: Any) -> FakeRaumzeit:
        self._installed = (portal, portal.adapters.raumzeit)
        portal.adapters.raumzeit = self.client()
        return self

    def uninstall(self) -> None:
        if self._installed:
            portal, original = self._installed
            portal.adapters.raumzeit = original
            self._installed = None

    async def get(self, path: str, params: dict[str, str] | None) -> Any:
        if current_user.get() is None:
            raise AdapterError(500, NO_USER_CONTEXT, "Aufruf außerhalb einer Anfrage einer angemeldeten Person.")
        self.calls.append(("GET", path, params))
        if self.fail:
            status, kind = self.fail
            raise AdapterError(status, kind or BACKEND_UNAVAILABLE, "Fake")
        if path == "/raumzeit/studiengaenge":
            courses = sorted(self.daten["studiengaenge"], key=lambda c: (c["fakultaet"], c["kuerzel"]))
            used = {c["fakultaet"] for c in courses}
            faculties = sorted((f for f in self.daten["fakultaeten"] if f["kuerzel"] in used), key=lambda f: f["kuerzel"])
            return {"fakultaeten": faculties, "studiengaenge": courses}
        if match := _SEMESTERS.fullmatch(path):
            names = self.daten["fachsemester"].get(match.group(1))
            if not names:
                raise AdapterError(404, NOT_FOUND, "Fake")
            return {"studiengang": match.group(1), "fachsemester": sorted(names)}
        if match := _PLAN.fullmatch(path):
            return self._plan(match.group(1), match.group(2), (params or {}).get("datum"))
        raise AssertionError(f"unerwarteter Aufruf GET {path}")

    def _plan(self, kind: str, name: str, day: str | None) -> dict[str, Any]:
        known = (name in self.daten["raeume"] if kind == "raum"
                 else any(name in names for names in self.daten["fachsemester"].values()))
        if not known:
            raise AdapterError(404, NOT_FOUND, "Fake")
        if name in self.daten.get("nicht_freigegeben", []):
            raise AdapterError(423, NOT_RELEASED, "Fake")
        start = date.fromisoformat(day) if day else (self.heute or date.today())
        monday = start - timedelta(days=start.weekday())
        field = "raeume" if kind == "raum" else "fachsemester"
        days = []
        for i in range(5):
            entries = sorted((t for t in self.daten["termine"] if t["wochentag"] == i and name in t[field]),
                             key=lambda t: (t["beginn"], t["ende"], t["veranstaltung"]))
            days.append({"datum": (monday + timedelta(days=i)).isoformat(), "termine": [
                {k: t[k] for k in ("beginn", "ende", "veranstaltung", "kuerzel", "raeume")} for t in entries]})
        return {"art": kind, "name": name, "montag": monday.isoformat(), "tage": days}
