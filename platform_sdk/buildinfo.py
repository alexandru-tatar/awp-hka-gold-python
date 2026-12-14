"""Stand der laufenden App für die Statusseite ``<base>/status`` (HKA-71).

Die Werte kommen aus dem Image: ``make docker`` (tools/build-image.sh, HKA-65) setzt sie als Umgebungsvariablen.

* ``PORTAL_IMAGE_TAG``: Image-Tag, z. B. ``test-20261125-1430`` (bei zweitem Build in derselben Minute ``-2``)
* ``PORTAL_IMAGE_CREATED``: Bauzeit, ISO 8601 mit Abstand zu UTC in Europe/Berlin, z. B. ``2026-11-25T14:30:00+01:00``
* ``PORTAL_IMAGE_REVISION``: Git-Commit, z. B. ``a1b2c3d``, mit ``-dirty`` bei nicht committeten Änderungen

Fehlt ein Wert oder passt er nicht genau zu seinem Format, steht dort ``unbekannt`` (z. B. bei ``make dev``). So landet
nie ein anderer Inhalt aus der Umgebung in der Antwort. Die Felder sind in Python und JavaScript gleich.
"""

from __future__ import annotations

import os
import re

UNKNOWN = "unbekannt"

FORMATS = {
    "tag": ("PORTAL_IMAGE_TAG", re.compile(r"(test|prod)-[0-9]{8}-[0-9]{4}(-[0-9]{1,3})?")),
    "gebaut": ("PORTAL_IMAGE_CREATED", re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-9]{2}")),
    "commit": ("PORTAL_IMAGE_REVISION", re.compile(r"[0-9a-f]{7,40}(-dirty)?")),
}


def build_info(slug: str) -> dict[str, str]:
    """Antwort der Statusseite: ``app``, ``tag``, ``gebaut``, ``commit``.

    :param slug: Slug der App aus der Konfiguration
    :return: alle vier Felder, jeweils Wert oder ``unbekannt``
    """
    info = {"app": slug}
    for field, (variable, pattern) in FORMATS.items():
        value = os.environ.get(variable, "")
        info[field] = value if pattern.fullmatch(value) else UNKNOWN
    return info
