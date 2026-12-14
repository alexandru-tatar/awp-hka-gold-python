# awp-hka-gold-python

Golden Master für Portal-Apps in Python (FastAPI). Der Starter enthält eine leere Seite; Ihre App bauen Sie darauf auf.

## Entwickeln im DevContainer

Für die Entwicklung empfehlen wir den vorbereiteten DevContainer. Python, uv und Make müssen dafür nicht auf dem eigenen Rechner installiert werden; nur `make docker`, `make deploy` und `make deploy-local` laufen auf dem eigenen Rechner (siehe [Wo die Befehle laufen](#wo-die-befehle-laufen)). Die Einrichtung und Nutzung beschreibt die [DevContainer-Anleitung](.devcontainer/README.md).

## Projekt konfigurieren

Zuerst in `manifest.json` Name und Menütext auf Deutsch und Englisch (`name`, `name_en`, `menu.label`, `menu.label_en`), Kurzname (`slug`), Kategorie, Menü-Symbol und Rollen eintragen.

## Befehle

| Befehl | Was passiert |
|---|---|
| `make doctor` | Eigenen Rechner prüfen, bevor es losgeht: bash, make, Docker, Erweiterung Dev Containers, Speicher. Nennt bei jedem Problem den nächsten Schritt. Ohne make: `bash tools/doctor.sh` |
| `make dev` | App mit Test-Anmeldung starten: <http://localhost:8080> |
| `make start` | App wie im Betrieb starten (ohne Test-Anmeldung) |
| `make test` | automatische Tests |
| `make lint` | Regeln prüfen (Ruff, Formatierung, Portal-Bibliothek) |
| `make docker` | Produktionscontainer bauen, Tag `<slug>:test-JJJJMMTT-HHMM`, mit `STUFE=prod` als `prod-…` ([Image-Tag](docs/image-tag.md)); benötigt Docker auf dem Host und wird auf dem Host ausgeführt, nicht im DevContainer. |
| `make deploy VM=<host>` | App auf die Test-VM bringen und im Portal registrieren (siehe unten) |

Bei Entwicklung ohne DevContainer benötigen Sie [`uv`](https://docs.astral.sh/uv/). Python 3.14 holt `uv` dann selbst.

### Wo die Befehle laufen

- `make dev`, `make start`, `make test`, `make lint` und `make check` laufen im DevContainer. Dort ist alles installiert.
- `make doctor`, `make docker`, `make deploy` und `make deploy-local` laufen auf dem eigenen Rechner (dem Host), nicht im DevContainer. Dort brauchen Sie bash, make und Docker mit Buildx, für `make deploy` zusätzlich ssh und scp. Ob alles da ist, zeigt `make doctor` (ohne make: `bash tools/doctor.sh`). make kommt unter Linux über die Paketverwaltung (z. B. `sudo apt install make`), unter macOS mit den Command Line Tools (`xcode-select --install`).
- **Windows:** Führen Sie diese Befehle in einem **WSL2-Terminal** aus (z. B. Ubuntu aus `wsl --install`), mit eingeschalteter WSL-Integration in Docker Desktop. make installieren Sie dort mit `sudo apt install make`. Nicht in PowerShell oder cmd: Dort fehlt make, und `bash` kann die bash aus WSL starten statt der erwarteten. In Git Bash geht es ohne make mit `bash tools/build-image.sh`, `VM=<host> bash tools/deploy.sh` und `ZIEL=lokal bash tools/deploy.sh`; dieser Weg ist unter Windows nicht getestet.
- `make sdk-update` (Wartung durch das Plattform-Team) braucht zusätzlich rsync, also Linux, macOS oder WSL2.

## Auf die Test-VM bringen

Erst nach Merge auf `main`. Auf dem eigenen Rechner (nicht im DevContainer, unter Windows im WSL2-Terminal, siehe [Wo die Befehle laufen](#wo-die-befehle-laufen)), mit VPN im Hochschulnetz:

```bash
make deploy VM=iwi-hean-05.hs-karlsruhe.de
```

Das Skript `tools/deploy.sh` baut das Image wie `make docker` (`linux/amd64`) und kopiert genau dieses Tag (nie `latest`) mit `manifest.json` per `scp` auf die VM. Dort startet es den Container `app-<slug>` und registriert die App mit `portal-deploy`. Nach etwa 10 s steht sie im Menü unter `https://<host>/apps/<slug>/`. Bei einem Fehler bricht es ab und nennt den Schritt. Die Meldungen kommen auf Deutsch oder Englisch: `PORTAL_LANG=en make deploy …` (sonst nach `LANG`, Standard Deutsch).

- Voraussetzung: Zugang als `sadmin` (ssh, sudo). `slug` in `manifest.json` ist nicht mehr `meine-app`.
- Fertiges Image statt lokal bauen: `make deploy VM=… IMAGE=ghcr.io/<owner>/<repo>@sha256:…`. Erlaubt sind ein festes Tag oder ein Digest, `latest` lehnt das Skript ab.
- Welches Image eingespielt wurde, nennt die letzte Zeile der Ausgabe. Aufbau des Tags und Labels: [Image-Tag](docs/image-tag.md).
- Der Container läuft in der Zeitzone Europe/Berlin, auch mit `IMAGE=…` und `compose.yml` ([Zeitzone](docs/zeitzone.md)).
- Weitere Einstellungen stehen oben in `tools/deploy.sh`.

### Update und Rückfall

Läuft die App schon, ersetzt `make deploy` sie nur, wenn die neue Version gesund wird (`tools/start-app.sh`, HKA-170):

1. Die alte Version wird gestoppt, aber nicht gelöscht. Ihre Daten werden in das Volume `app-<slug>-data-vorher` kopiert.
2. Die neue Version startet und hat bis zu 60 s Zeit, `healthy` zu werden.
3. Wird sie es, ist das Update fertig. Wird sie es nicht, kommt die alte Version mit den Daten von vorher zurück. Das Skript meldet „Rückfall auf <image>“, endet mit Fehler und registriert nichts.

Während des Wechsels ist die App etwa 10–30 s nicht erreichbar. Alte und neue Version laufen nie gleichzeitig, weil die neue beim Start die Datenbank migrieren kann. Den Rückfall gibt es nur mit einem Container, nicht mit `compose.yml`. Zurück zur vorherigen Version nach einem erfolgreichen Update: [Betriebsanleitung, Kapitel 6](docs/betrieb/betriebsanleitung.md#6-zurücksetzen).

### Mehrere Container (optional)

Standard ist ein Container. Braucht die App mehr, zum Beispiel eine kleine Datenbank, legen Sie `compose.yml` ins Repository. `make deploy` startet dann alle Services daraus. Pflicht ist ein Service `app`. Nur `app` ist für das Portal erreichbar, die anderen Services nur innerhalb der App.

```yaml
services:
  app:
    build: .
    depends_on: [db]
  db:
    image: postgres:17-alpine
    environment: { POSTGRES_PASSWORD: nur-test }   # nur Testdaten
    volumes: ["db-daten:/var/lib/postgresql/data"]
volumes:
  db-daten:
```

Mit `compose.yml` gibt es keinen automatischen Rückfall auf die vorherige Version. Härtung und Portal-Einstellungen für `app` setzt das Skript selbst. Es bricht ab bei: `ports`, `privileged`, `network_mode`, `cap_add`, Bind-Mounts (`./ordner:…`), eigenen Netzen und `build` bei anderen Services als `app`.

## Daten und Migrationen

Die App speichert ihre Daten in SQLite: `$DATA_DIR/app.db`, im Container `/data/app.db` im Volume `app-<slug>-data`. Lokal ohne `DATA_DIR` liegt die Datei in `data/` (steht in `.gitignore`).

- **Zugriff:** nur über `db.connect()` aus `src/app/db.py`. Ein `with db.connect() as conn:`-Block ist eine kurze Transaktion: am Ende `commit`, bei einem Fehler `rollback`. Blöcke nicht ineinander schachteln.
- **Einstellungen:** `db.py` setzt `journal_mode=WAL`, `busy_timeout=5000` und `foreign_keys=ON` selbst.
- **Schema ändern:** neuen Eintrag am Ende von `MIGRATIONS` anhängen. Die Nummer ist die Position, `PRAGMA user_version` merkt sich den Stand. Beim ersten Öffnen nach dem Start wendet `db.connect()` fehlende Migrationen an, alle in einer Transaktion. Scheitert eine, bleibt der alte Stand. Ist die Datenbank neuer als die App, startet der Zugriff nicht.
- **Nie** einen vorhandenen Eintrag ändern oder löschen. Bevorzugt `ADD COLUMN` und neue Tabellen; eine Tabelle neu aufbauen nur im Ausnahmefall.
- **Test:** zu jeder Migration ein Test, der eine alte Datenbank migriert und prüft, dass die Daten erhalten bleiben (Vorlage: `tests/test_db.py`).
- **Doppelte Einträge** verhindert eine `UNIQUE`-Regel, z. B. `UNIQUE (raum, datum, zeitfenster)` gegen Doppelbuchungen, nicht eine Abfrage vorher.
- **async-Routen:** Datenbankarbeit in eine normale Funktion (`def`) legen und mit `await run_in_threadpool(...)` aufrufen.
- **Sicherung:** Die Test-VM sichert `/data` jede Nacht und prüft dabei jede Datenbank; den Stand zeigt das Portal unter `/_portal/status`. Sichern und Wiederherstellen von Hand: [Betriebsanleitung, Kapitel 8](docs/betrieb/betriebsanleitung.md#8-sichern).

Regeln für die KI: Skill `portal`, Regel R-PORT-8.

## Grenzen

- SQLite passt für **eine App in einem Container** mit vielen kurzen Schreibvorgängen.
- Nicht für **mehrere Container**, die dieselbe Datenbank nutzen.
- Nicht für **große Dateien**. Dateien gehören nach bwSync&Share (`portal.adapters.bwsync`), nicht in die Datenbank.
- **Personenbezogene Daten so wenig wie möglich:** meist reicht `user.sub`; Name und E-Mail kommen beim Anzeigen aus `portal.user`.

## Stilllegen

Wird die App nicht mehr gebraucht: aus dem Portal entfernen, Container stoppen und löschen, Volume sichern, Volume löschen, Archiv nach Ablauf der Frist löschen. Die Schritte stehen in der [Betriebsanleitung, Kapitel 7](docs/betrieb/betriebsanleitung.md#7-beenden). Wer entscheidet und welche Frist gilt, ist noch offen.

## Aufbau

```text
manifest.json          Name, Menü, Rollen, Schnittstellen-Rechte der App
src/app/main.py        App-Gerüst (nicht ändern)
src/app/views.py       Seiten der App
src/app/db.py          Datenbank (SQLite) und MIGRATIONS; nur MIGRATIONS ergänzen
src/app/templates/     Jinja2-Vorlagen (nur Seiteninhalt)
src/app/static/app.css eigenes CSS (nur Variablen des Portals)
tests/                 Tests (pytest), tests/test_db.py: Migration mit alter Datenbank
tests/seiten.json      Seiten, Testpersonen, Zustände und Ausnahmen für make check-seiten
data/                  lokale Daten ohne DATA_DIR (nicht im Repository)
platform_sdk/          Portal-Bibliothek (verwaltet, nicht ändern; vorläufige Fassung 1.2.1-dev)
.agents/skills/        Regeln für die KI
```

## Wartung

`make lock` schreibt die Abhängigkeiten in `uv.lock` neu.

`make browser` lädt Chromium für die Seitenprüfung (einmal je Rechner, etwa 280 MB, nach `~/.cache/ms-playwright`; beide Golden Master nutzen denselben Browser).

`make sdk-update` ersetzt `platform_sdk/` durch die freigegebene Kopie aus dem Portal-Repository (`../portal/sdk/dist/python/platform_sdk`, dort mit `make sdk-release` gebaut). Andere Quelle: `make sdk-update SDK_DIST=…`.

## Seitenprüfung im Browser

`make check-seiten` (Teil von `make check` und der Pipeline) startet die App wie `make dev` mit Testdaten, öffnet jede Seite in Chromium auf Deutsch und auf Englisch und prüft sie mit axe-core und den Regeln der HKA. Geprüft werden die Seite selbst, jeder Dialog, den ein Knopf mit `data-dialog-open` öffnet, und die eigenen Zustände aus `tests/seiten.json`.

In der ersten Version (HKA-81) machen nur diese Befunde die Prüfung rot:

- Kontrast unter 4,5 : 1 (R-A11Y-1)
- Formularfeld ohne sichtbare Beschriftung (R-A11Y-3)
- Bild ohne Alternativtext (R-A11Y-7)
- Dialog nicht mit genau zwei Knöpfen oder „Abbrechen“ nicht links (R-UI-2)
- Knopf „OK“, „Ja“, „Nein“, „Yes“ oder „No“ (R-UI-3)

Chromium laden Sie einmal je Rechner mit `make browser` (im Dev Container geschieht das automatisch).

`tests/seiten.json` gehört der App. Jede GET-Adresse der App steht dort, sonst wird die Prüfung rot. Beispiel:

```json
{
  "seiten": [
    { "pfad": "/", "personen": ["student-test", "student-empty"] },
    {
      "pfad": "/noten/7",
      "zustaende": [
        {
          "name": "Fehler im Formular",
          "schritte": [{ "fuelle": "#note", "wert": "x" }, { "klick": "button[type=submit]" }, { "warte": ".field__error" }]
        }
      ]
    }
  ],
  "keine_seiten": { "/export.csv": "liefert CSV, keine Seite" },
  "ausnahmen": [
    { "regel": "R-A11Y-1", "seite": "/", "element": ".amtlicher-hinweis", "begruendung": "Farbe vom Amt vorgegeben, Klärung in HKA-999" }
  ]
}
```

| Feld | Bedeutung |
|---|---|
| `seiten[].pfad` | Adresse der Seite; bei einer Route mit Parametern eine Beispieladresse |
| `seiten[].personen` | Testpersonen (Standard: die erste); je Person ein Durchlauf |
| `seiten[].zustaende` | eigene Zustände: Seite neu laden, Schritte `klick`, `fuelle` (mit `wert`) und `warte` mit je einem CSS-Selektor, dann prüfen |
| `keine_seiten` | GET-Adressen, die kein HTML liefern, mit Grund |
| `ausnahmen` | je Ausnahme `regel`, `seite`, `element` (CSS-Selektor) und `begruendung`, alle Pflicht |

**Ausnahmen nur mit Begründung.** Ohne Begründung wird die Prüfung rot. Eine Ausnahme gilt für ein Element auf einer Seite; einen Schalter für eine ganze Regel oder Seite gibt es nicht. Der Prüfbericht listet jede Ausnahme im Abschnitt „Ausnahmen“, im Review wird jede Begründung geprüft.

Der Prüfbericht nennt je Fall Sprache, Seite, Zustand, Regel-ID und Element. Alle Befunde stehen in `build/pruefberichte/seiten-befunde-aktuell.md`, die Ausgabe der App in `build/pruefberichte/seiten-app.log`. Eine Regel später dazunehmen: `tools/seiten/README.md`.

## Selbsttests des Golden Master (Plattform-Team)

Getrennt von den Tests der App in `tests/`. Sie laufen nicht mit `make test`.

| Befehl | Was geprüft wird |
|---|---|
| `make check-skills` | `.agents/skills/`: Kopf, Regeln und Prüfungen (40 / 33 / 7), Zählung im README, Python- und JSON-Beispiele, Verweise auf Befehle und Dateien, Ruff-Verbote, Beispielantworten, Satzlänge, Gleichlauf mit `awp-hka-gold-js` |
| `make check-starter` | Aufbau, Manifest, Abhängigkeiten, Ruff-Verbote, `Dockerfile`, Gerüst der App, Vorlagen und CSS, 401 auf jeder Route, Portal-Bibliothek, Image-Tag und Deploy (mit Platzhaltern für `docker`, `ssh`, `scp`), Zeitzone Europe/Berlin mit Negativfall, `make doctor` (mit Platzhaltern für `docker`, `code`, `df`, `uname`), Gleichlauf mit `awp-hka-gold-js`. Mit `CHECK_DOCKER=1` zusätzlich Container bauen und starten (auch `date +%Z`), dazu zwei Images in derselben Minute |
| `make check-seiten` | jede Seite aus `tests/seiten.json` im Browser (siehe oben), Prüfregeln an Beispielseiten (auch die noch nicht aktiven), Negativfall: eingebautes fehlendes Label, „OK“ und zu wenig Kontrast müssen rot werden, Gleichlauf mit `awp-hka-gold-js` |
| `make check` | alle drei Selbsttests, dazu `make lint` und `make test`; schreibt den gemeinsamen Prüfnachweis. Läuft nach einem Fehler weiter, damit der Nachweis immer entsteht |

Jeder Befehl gibt einen deutschen Prüfbericht aus (Prüfbereiche, jede Prüfung mit Ergebnis und betroffenen Einzelregeln, alle 41 Einzelregeln mit Stand, Gesamtergebnis) und speichert ihn im Aufbau der Confluence-Vorlage [„Vorlage: User Story, Akzeptanzkriterien und Prüfnachweis“](https://hka-awp.atlassian.net/wiki/spaces/HKA/pages/19922945):

1. **Prüfnachweis (Vorlage B)**: Block im Format der Vorlage (Version 0.4). Unter „Stand“ sind Pull Request (nur in der Pipeline) und Commit eingetragen. Den Prüfnachweis legt der Reviewer als Kommentar im Jira-Ticket an, ohne Jira-Ticket als Kommentar im Pull Request, und füllt die übrigen Zeilen aus. Maßgeblich ist der Nachweis der Pipeline zum Pull Request; ein lokaler Lauf ist nur ein Selbsttest (Commit vor dem eigenen Commit, ohne Link).
2. **Checkliste Code-Review**: `[x]`, wenn der Lauf den Punkt vollständig belegt (Tests, Lint, Secrets, Login, Ticket-ID in den Commits), sonst `[ ]` mit Hinweis.
3. Ergebnis der Läufe, danach die Prüfberichte im Detail.

Dateien in `build/pruefberichte/`:

- `pruefnachweis-aktuell.md` (letzter `make check`, an das Ticket hängen), `pruefnachweis-<Datum_Uhrzeit>.md` (jeder Lauf)
- `pruefbericht-<skills|starter|seiten>-aktuell.md` und `-<Datum_Uhrzeit>.md` (einzelne Selbsttests), `-aktuell.json` (Zusammenfassung für `make check`)
- `<skills|starter|seiten>.xml` (JUnit, für die Pipeline)
- `seiten-befunde-aktuell.md` (alle Befunde der Seitenprüfung), `seiten-app.log` (Ausgabe der App)

In der Pipeline (GitHub Actions) setzt der Nachweis den Link zum Lauf und zum Pull Request selbst ein.

Ob die KI die Skills befolgt, prüfen diese Tests nicht. Das macht das Prüfskript mit der Testaufgabe (HKA-30).
