"""Raumzeit: Fehlertypen (``AdapterError.type``).

Nur Konstanten. Bedeutung und typische Reaktion stehen in ``README.md`` (Abschnitt „Fehler“); allgemeine Typen
(``backend-unavailable`` usw.) in ``platform_sdk.adapters.transport``.
"""

from __future__ import annotations

NOT_FOUND = "raumzeit-not-found"  # 404: Studiengang, Fachsemester oder Raum unbekannt
NOT_RELEASED = "raumzeit-not-released"  # 423: Stundenplan in Raumzeit noch nicht freigegeben
