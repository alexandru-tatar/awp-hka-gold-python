"""Raumzeit: alle Aufrufe des Raumzeit-Adapters (Beschreibung: README.md in diesem Ordner)."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from pydantic import BaseModel, ValidationError

from ...errors import AdapterError
from ..transport import CONTRACT_VIOLATION, Transport
from .models import CourseList, SemesterList, WeekPlan

_COURSE = re.compile(r"[A-Za-z]{2,8}")
_SEMESTER = re.compile(r"[A-Za-z]{2,8}\.[0-9]{1,2}(\.[A-Za-z0-9]{1,8})?")
_ROOM = re.compile(r"[A-Za-z]{1,4}-[A-Za-z0-9.]{1,10}")


class RaumzeitClient:
    """Stundenpläne aus Raumzeit (über den Raumzeit-Adapter), nur lesend, Recht ``raumzeit:read``.

    Wie die Seite „Stundenpläne“ von Raumzeit: Studiengänge (mit Fakultät) → Fachsemester → Wochenplan, dazu der
    Wochenplan eines Raums. Falsch geformte Namen sind ein :class:`ValueError`, bevor etwas gesendet wird. Fehler des
    Adapters kommen als :class:`AdapterError`, z. B. ``raumzeit-not-found`` oder ``raumzeit-not-released``.
    """

    def __init__(self, transport: Transport) -> None:
        self._t = transport

    @staticmethod
    def _check(pattern: re.Pattern[str], value: object, what: str) -> str:
        if not isinstance(value, str) or not pattern.fullmatch(value):
            raise ValueError(f"{what} hat nicht das erwartete Format.")
        return value

    @staticmethod
    def _week(datum: date | None) -> dict[str, str] | None:
        if datum is None:
            return None
        if not isinstance(datum, date):
            raise ValueError("Datum als datetime.date erwartet.")
        return {"datum": datum.isoformat()}

    async def _read(self, model: type[BaseModel], path: str, params: dict[str, str] | None = None) -> Any:
        data = await self._t.get(path, params)
        try:
            return model.model_validate(data)
        except ValidationError:
            raise AdapterError(502, CONTRACT_VIOLATION, "") from None

    async def courses(self) -> CourseList:
        """Alle Studiengänge mit Fakultät (für die Auswahl Fakultät → Studiengang)."""
        return await self._read(CourseList, "/raumzeit/studiengaenge")

    async def course_semesters(self, studiengang: str) -> SemesterList:
        """Fachsemester eines Studiengangs, z. B. ``"WIIB"`` → ``WIIB.1.A`` … Unbekannt: 404 ``raumzeit-not-found``."""
        course = self._check(_COURSE, studiengang, "Studiengang")
        return await self._read(SemesterList, f"/raumzeit/studiengaenge/{course}/fachsemester")

    async def semester_plan(self, fachsemester: str, datum: date | None = None) -> WeekPlan:
        """Wochenplan eines Fachsemesters (Woche von ``datum``, sonst diese Woche). Nicht freigegeben: 423."""
        semester = self._check(_SEMESTER, fachsemester, "Fachsemester")
        return await self._read(WeekPlan, f"/raumzeit/plaene/fachsemester/{semester}", self._week(datum))

    async def room_plan(self, raum: str, datum: date | None = None) -> WeekPlan:
        """Wochenplan eines Raums (Woche von ``datum``, sonst diese Woche). Unbekannt: 404, nicht freigegeben: 423."""
        room = self._check(_ROOM, raum, "Raum")
        return await self._read(WeekPlan, f"/raumzeit/plaene/raum/{room}", self._week(datum))
