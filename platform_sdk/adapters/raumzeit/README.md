# Raumzeit (`portal.adapters.raumzeit`)

## Wozu

Stundenpläne aus Raumzeit, dem Stundenplansystem der HKA, **nur lesend**. Die Aufrufe folgen der Seite
„Stundenpläne“ von Raumzeit: Fakultät → Studiengang → Fachsemester → Wochenplan (Montag bis Freitag), dazu der
Wochenplan eines Raums. Die Daten gehören keiner Person: Jede angemeldete Person sieht dieselben Pläne.

Personen kommen nie an die App: keine Lehrenden, Kontakte oder Konten. Sprechstunden heißen nur „Sprechstunde“,
Buchungen von Studierenden „Reserviert“. Pläne von Lehrenden gibt es deshalb nicht, Buchen auch nicht.

## Voraussetzungen

- Recht in `manifest.json` → `adapters`: `raumzeit:read`.
- Im Entwicklungsmodus (`make dev`, ohne Adapter) kommen feste Testdaten aus `fixtures/testdaten.json` (für alle
  Personen gleich, jede Woche dieselben Termine). Im Gateway-Testbetrieb liest der Adapter die Raumzeit-Simulation
  (Adapter-Repository, `sim/raumzeit`) oder Raumzeit selbst; die App merkt davon nichts.

## Aufrufe

Python `await portal.adapters.raumzeit.<aufruf>(…)`, JavaScript `await portal.adapters.raumzeit.<aufruf>(req, …)`.

| Python | JavaScript | Recht | Rückgabe |
|---|---|---|---|
| `courses()` | `courses(req)` | read | `CourseList`: Fakultäten mit Namen und alle Studiengänge |
| `course_semesters(studiengang)` | `courseSemesters(req, studiengang)` | read | `SemesterList`: Fachsemester des Studiengangs |
| `semester_plan(fachsemester, datum=None)` | `semesterPlan(req, fachsemester, datum)` | read | `WeekPlan` des Fachsemesters |
| `room_plan(raum, datum=None)` | `roomPlan(req, raum, datum)` | read | `WeekPlan` des Raums |

Formate der Eingaben:

- `studiengang`: Kürzel wie in Raumzeit, z. B. `"WIIB"`, `"INFB"`.
- `fachsemester`: `<Studiengang>.<Semester>.<optionaler Zusatz>`, z. B. `"WIIB.1.A"`, `"INFM.1"`.
- `raum`: Gebäude, Bindestrich, Raum, z. B. `"E-103"`, `"LI-U16"`.
- `datum`: ein Tag der gewünschten Woche; Python `datetime.date`, JavaScript `"JJJJ-MM-TT"`. Ohne `datum` gilt
  diese Woche.

Falsch geformte Eingaben lehnt der Client vor dem Senden ab (Python `ValueError`, JavaScript `TypeError`).

## Daten

`CourseList`: `fakultaeten` (Liste `Faculty`, nur Fakultäten mit Studiengängen, nach Kürzel), `studiengaenge` (Liste
`Course`, nach Fakultät und Kürzel sortiert).

`Faculty`: `kuerzel` (str, z. B. `"IWI"`), `name` (str, z. B. `"Informatik und Wirtschaftsinformatik"`).

`Course`: `kuerzel` (str, z. B. `"WIIB"`), `name` (str, z. B. `"Wirtschaftsinformatik (B)"`), `fakultaet` (str, z. B.
`"IWI"`).

`SemesterList`: `studiengang` (str), `fachsemester` (Liste str, z. B. `["WIIB.1.A", "WIIB.1.B"]`, sortiert).

`WeekPlan`: `art` (`"fachsemester"` oder `"raum"`), `name` (z. B. `"WIIB.1.A"` oder `"E-103"`), `montag` (str
`"JJJJ-MM-TT"`), `tage` (genau 5 `Day`, Montag bis Freitag).

`Day`: `datum` (str `"JJJJ-MM-TT"`), `termine` (Liste `Entry`, nach Beginn sortiert). Abgesagte Termine fehlen,
Verlegungen sind eingerechnet.

`Entry`: `beginn`, `ende` (str `"HH:MM"`), `veranstaltung` (str, 1–200 Zeichen, nie ein Personenname), `kuerzel`
(str oder `None`/`null` bei Sprechstunde und Reservierung), `raeume` (Liste str, z. B. `["E-103"]`).

## Fehler

Alle Fehler sind `AdapterError`. Entscheiden nach `type` (Konstante aus `errors` bzw. `transport`), Text schreibt die
App. Einteilung und Standardbehandlung nicht abgefangener Fehler: `sdk/README.md`, Abschnitt „Fehler: Standard“.

Fachlich (Raumzeit):

| `type` (Konstante) | `status` | Bedeutung | empfohlene Reaktion |
|---|---|---|---|
| `raumzeit-not-found` (`NOT_FOUND`) | 404 | Studiengang, Fachsemester oder Raum unbekannt | sagen, dass es das nicht gibt; anderes wählen lassen |
| `raumzeit-not-released` (`NOT_RELEASED`) | 423 | Stundenplan in Raumzeit noch nicht freigegeben | sagen, dass der Plan noch nicht freigegeben ist; später erneut |

Allgemein (Konstanten in `transport`):

| `type` (Konstante) | `status` | Bedeutung | empfohlene Reaktion |
|---|---|---|---|
| `backend-unavailable` (`transport.BACKEND_UNAVAILABLE`) | 503 u. a. | Adapter nicht erreichbar, abgestürzt, Zugang des Adapters zu Raumzeit fehlt (502) oder Antwort ohne eigenen `type` | später erneut |
| `backend-timeout` (`transport.BACKEND_TIMEOUT`) | 504 | Adapter oder Raumzeit zu langsam | später erneut |
| `contract-violation` (`transport.CONTRACT_VIOLATION`) | 502 | Antwort passt nicht zur Beschreibung | später erneut, Log prüfen |
| `no-user-context` (`transport.NO_USER_CONTEXT`) | 500 | Aufruf außerhalb einer Anfrage einer angemeldeten Person | Programmierfehler beheben |
| `scope-not-granted` (`transport.SCOPE_NOT_GRANTED`) | 403 | der App fehlt das Recht `raumzeit:read` im Manifest | Programmierfehler: Recht im Manifest ergänzen |

## Tests

`testing.FakeRaumzeit(daten=None, heute=None)` (JavaScript: `new FakeRaumzeit(daten, { heute })`). Ohne `daten`
gelten die Testdaten aus `fixtures/testdaten.json`; eigene `daten` haben denselben Aufbau (`fakultaeten`, `studiengaenge`,
`fachsemester`, `raeume`, `nicht_freigegeben`, `termine` mit `wochentag`, 0 = Montag). `heute` gilt, wenn kein Datum
übergeben wird. Dazu `install(portal)`, `uninstall()`, `calls`, `fail = (status, type)` wie bei `FakeBwSync`. Der Fake
meldet dieselben Typen wie der Adapter.

```python
from platform_sdk.adapters.raumzeit import errors
from platform_sdk.adapters.raumzeit.testing import FakeRaumzeit

fake = FakeRaumzeit().install(portal)
fake.fail = (423, errors.NOT_RELEASED)
```

```js
const { errors } = require("../platform_sdk/adapters/raumzeit");
const { FakeRaumzeit } = require("../platform_sdk/adapters/raumzeit/testing");
const fake = new FakeRaumzeit().install(portal);
fake.fail = [423, errors.NOT_RELEASED];
```

## Beispiele

Wochenplan eines Fachsemesters in der Woche vom 30.11.2026:

```python
from datetime import date

from platform_sdk import AdapterError
from platform_sdk.adapters.raumzeit import errors

try:
    plan = await portal.adapters.raumzeit.semester_plan("WIIB.1.A", date(2026, 11, 30))
except AdapterError as err:
    if err.type != errors.NOT_RELEASED:
        raise
    plan = None  # Vorlage: „Der Stundenplan ist noch nicht freigegeben.“
```

```js
const { AdapterError } = require("../platform_sdk");
const { errors } = require("../platform_sdk/adapters/raumzeit");

try {
  const plan = await portal.adapters.raumzeit.semesterPlan(req, "WIIB.1.A", "2026-11-30");
  res.render("plan.html", { plan });
} catch (err) {
  if (!(err instanceof AdapterError) || err.type !== errors.NOT_RELEASED) throw err;
  res.status(423).render("plan.html", { fehler: "Der Stundenplan ist noch nicht freigegeben." });
}
```

Auswahl Fakultät → Studiengang → Fachsemester:

```python
studiengaenge = (await portal.adapters.raumzeit.courses()).studiengaenge
fakultaeten = (await portal.adapters.raumzeit.courses()).fakultaeten  # Kürzel und Name
semester = (await portal.adapters.raumzeit.course_semesters("WIIB")).fachsemester
```
