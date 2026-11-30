"""Raumzeit: Datenmodelle der Adapter-Antworten. Streng: unbekannte Felder sind ein Fehler.

Die Feldnamen sind die des Adapters (``kuerzel``, ``fachsemester`` …). Zeiten sind ``"HH:MM"``, Daten
``"JJJJ-MM-TT"``.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

COURSE = r"^[A-Za-z]{2,8}$"
SEMESTER = r"^[A-Za-z]{2,8}\.[0-9]{1,2}(\.[A-Za-z0-9]{1,8})?$"
ROOM = r"^[A-Za-z]{1,4}-[A-Za-z0-9.]{1,10}$"
TIME = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"
DATE = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Faculty(_Strict):
    """Eine Fakultät: Kürzel wie ``"IWI"``, Name wie ``"Informatik und Wirtschaftsinformatik"``."""
    kuerzel: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=200)


class Course(_Strict):
    """Ein Studiengang: Kürzel wie ``"WIIB"``, Name wie ``"Wirtschaftsinformatik (B)"``, Fakultät wie ``"IWI"``."""
    kuerzel: str = Field(pattern=COURSE)
    name: str = Field(min_length=1, max_length=200)
    fakultaet: str = Field(min_length=1, max_length=20)


class CourseList(_Strict):
    """Fakultäten (nur die mit Studiengängen, nach Kürzel) und alle Studiengänge (nach Fakultät und Kürzel)."""
    fakultaeten: list[Faculty] = Field(max_length=100)
    studiengaenge: list[Course] = Field(max_length=500)


class SemesterList(_Strict):
    """Fachsemester eines Studiengangs, z. B. ``["WIIB.1.A", "WIIB.1.B"]``, sortiert."""
    studiengang: str = Field(pattern=COURSE)
    fachsemester: list[str] = Field(max_length=200)


class Entry(_Strict):
    """Ein Termin: Beginn, Ende, Veranstaltung, Kürzel (``None`` bei Sprechstunde und Reservierung) und Räume."""
    beginn: str = Field(pattern=TIME)
    ende: str = Field(pattern=TIME)
    veranstaltung: str = Field(min_length=1, max_length=200)
    kuerzel: str | None = Field(max_length=200)
    raeume: list[str] = Field(max_length=20)


class Day(_Strict):
    """Ein Tag des Wochenplans mit seinen Terminen, nach Beginn sortiert."""
    datum: str = Field(pattern=DATE)
    termine: list[Entry] = Field(max_length=200)


class WeekPlan(_Strict):
    """Wochenplan Montag bis Freitag eines Fachsemesters (``art="fachsemester"``) oder Raums (``art="raum"``)."""
    art: Literal["fachsemester", "raum"]
    name: str = Field(min_length=1, max_length=40)
    montag: str = Field(pattern=DATE)
    tage: list[Day] = Field(min_length=5, max_length=5)
