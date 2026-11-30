# awp-hka-gold-python

Golden Master für Portal-Apps in Python (FastAPI). Der Starter enthält eine leere Seite; Ihre App bauen Sie darauf auf.

## Entwickeln im DevContainer

Für die Entwicklung empfehlen wir den vorbereiteten DevContainer. Python, uv und Make müssen dafür nicht auf dem eigenen Rechner installiert werden. Die Einrichtung und Nutzung beschreibt die [DevContainer-Anleitung](.devcontainer/README.md).

## Projekt konfigurieren

Zuerst in `manifest.json` Name und Menütext auf Deutsch und Englisch (`name`, `name_en`, `menu.label`, `menu.label_en`), Kurzname (`slug`), Kategorie, Menü-Symbol und Rollen eintragen.

## Befehle

| Befehl | Was passiert |
|---|---|
| `make dev` | App mit Test-Anmeldung starten: <http://localhost:8080> |
| `make start` | App wie im Betrieb starten (ohne Test-Anmeldung) |
| `make test` | automatische Tests |
| `make lint` | Regeln prüfen (Ruff, Formatierung, Portal-Bibliothek) |
| `make docker` | Produktionscontainer bauen, Tag `<slug>:test-JJJJMMTT-HHMM`, mit `STUFE=prod` als `prod-…` ([Image-Tag](docs/image-tag.md)); benötigt Docker auf dem Host und wird auf dem Host ausgeführt, nicht im DevContainer. |
| `make deploy VM=<host>` | App auf die Test-VM bringen und im Portal registrieren (siehe unten) |

Bei Entwicklung ohne DevContainer benötigen Sie [`uv`](https://docs.astral.sh/uv/). Python 3.14 holt `uv` dann selbst.

## Auf die Test-VM bringen

Erst nach Merge auf `main`. Auf dem eigenen Rechner (nicht im DevContainer), mit VPN im Hochschulnetz:

```bash
make deploy VM=iwi-hean-05.hs-karlsruhe.de
```

Das Skript `tools/deploy.sh` baut das Image wie `make docker` (`linux/amd64`) und kopiert genau dieses Tag (nie `latest`) mit `manifest.json` per `scp` auf die VM. Dort startet es den Container `app-<slug>` und registriert die App mit `portal-deploy`. Nach etwa 10 s steht sie im Menü unter `https://<host>/apps/<slug>/`. Bei einem Fehler bricht es ab und nennt den Schritt. Die Meldungen kommen auf Deutsch oder Englisch: `PORTAL_LANG=en make deploy …` (sonst nach `LANG`, Standard Deutsch).

- Voraussetzung: Zugang als `sadmin` (ssh, sudo). `slug` in `manifest.json` ist nicht mehr `meine-app`.
- Fertiges Image statt lokal bauen: `make deploy VM=… IMAGE=ghcr.io/<owner>/<repo>@sha256:…`. Erlaubt sind ein festes Tag oder ein Digest, `latest` lehnt das Skript ab.
- Welches Image eingespielt wurde, nennt die letzte Zeile der Ausgabe. Aufbau des Tags und Labels: [Image-Tag](docs/image-tag.md).
- Weitere Einstellungen stehen oben in `tools/deploy.sh`.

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

Härtung und Portal-Einstellungen für `app` setzt das Skript selbst. Es bricht ab bei: `ports`, `privileged`, `network_mode`, `cap_add`, Bind-Mounts (`./ordner:…`), eigenen Netzen und `build` bei anderen Services als `app`.

## Daten und Migrationen

Die App speichert ihre Daten in SQLite: `$DATA_DIR/app.db`, im Container `/data/app.db` im Volume `app-<slug>-data`. Lokal ohne `DATA_DIR` liegt die Datei in `data/` (steht in `.gitignore`).

- **Zugriff:** nur über `db.connect()` aus `src/app/db.py`. Ein `with db.connect() as conn:`-Block ist eine kurze Transaktion: am Ende `commit`, bei einem Fehler `rollback`. Blöcke nicht ineinander schachteln.
- **Einstellungen:** `db.py` setzt `journal_mode=WAL`, `busy_timeout=5000` und `foreign_keys=ON` selbst.
- **Schema ändern:** neuen Eintrag am Ende von `MIGRATIONS` anhängen. Die Nummer ist die Position, `PRAGMA user_version` merkt sich den Stand. Beim ersten Öffnen nach dem Start wendet `db.connect()` fehlende Migrationen an, alle in einer Transaktion. Scheitert eine, bleibt der alte Stand. Ist die Datenbank neuer als die App, startet der Zugriff nicht.
- **Nie** einen vorhandenen Eintrag ändern oder löschen. Bevorzugt `ADD COLUMN` und neue Tabellen; eine Tabelle neu aufbauen nur im Ausnahmefall.
- **Test:** zu jeder Migration ein Test, der eine alte Datenbank migriert und prüft, dass die Daten erhalten bleiben (Vorlage: `tests/test_db.py`).
- **Doppelte Einträge** verhindert eine `UNIQUE`-Regel, z. B. `UNIQUE (raum, datum, zeitfenster)` gegen Doppelbuchungen, nicht eine Abfrage vorher.
- **async-Routen:** Datenbankarbeit in eine normale Funktion (`def`) legen und mit `await run_in_threadpool(...)` aufrufen.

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
data/                  lokale Daten ohne DATA_DIR (nicht im Repository)
platform_sdk/          Portal-Bibliothek (verwaltet, nicht ändern; vorläufige Fassung 1.2.1-dev)
.agents/skills/        Regeln für die KI
```

## Wartung

`make lock` schreibt die Abhängigkeiten in `uv.lock` neu.

`make sdk-update` ersetzt `platform_sdk/` durch die freigegebene Kopie aus dem Portal-Repository (`../portal/sdk/dist/python/platform_sdk`, dort mit `make sdk-release` gebaut). Andere Quelle: `make sdk-update SDK_DIST=…`.

## Selbsttests des Golden Master (Plattform-Team)

Getrennt von den Tests der App in `tests/`. Sie laufen nicht mit `make test`.

| Befehl | Was geprüft wird |
|---|---|
| `make check-skills` | `.agents/skills/`: Kopf, Regeln und Prüfungen (40 / 33 / 7), Zählung im README, Python- und JSON-Beispiele, Verweise auf Befehle und Dateien, Ruff-Verbote, Beispielantworten, Satzlänge, Gleichlauf mit `awp-hka-gold-js` |
| `make check-starter` | Aufbau, Manifest, Abhängigkeiten, Ruff-Verbote, `Dockerfile`, Gerüst der App, Vorlagen und CSS, 401 auf jeder Route, Portal-Bibliothek, Image-Tag und Deploy (mit Platzhaltern für `docker`, `ssh`, `scp`), Gleichlauf mit `awp-hka-gold-js`. Mit `CHECK_DOCKER=1` zusätzlich Container bauen und starten, dazu zwei Images in derselben Minute |
| `make check` | beide Selbsttests, dazu `make lint` und `make test`; schreibt den gemeinsamen Prüfnachweis. Läuft nach einem Fehler weiter, damit der Nachweis immer entsteht |

Jeder Befehl gibt einen deutschen Prüfbericht aus (Prüfbereiche, jede Prüfung mit Ergebnis und betroffenen Einzelregeln, alle 41 Einzelregeln mit Stand, Gesamtergebnis) und speichert ihn im Aufbau der Confluence-Vorlage [„Vorlage: User Story, Akzeptanzkriterien und Prüfnachweis“](https://hka-awp.atlassian.net/wiki/spaces/HKA/pages/19922945):

1. **Prüfnachweis (Vorlage B)**: Block im Format der Vorlage. Pull Request (nur in der Pipeline) und Commit sind eingetragen. Den Prüfnachweis legt der Reviewer als Kommentar im Jira-Ticket an, ohne Jira-Ticket als Kommentar im Pull Request, und füllt die übrigen Zeilen aus. Maßgeblich ist der Nachweis der Pipeline zum Pull Request; ein lokaler Lauf ist nur ein Selbsttest (Commit vor dem eigenen Commit, ohne Link).
2. **Checkliste Code-Review**: `[x]`, wenn der Lauf den Punkt vollständig belegt (Tests, Lint, Secrets, Login, Ticket-ID in den Commits), sonst `[ ]` mit Hinweis.
3. Ergebnis der Läufe, danach die Prüfberichte im Detail.

Dateien in `build/pruefberichte/`:

- `pruefnachweis-aktuell.md` (letzter `make check`, an das Ticket hängen), `pruefnachweis-<Datum_Uhrzeit>.md` (jeder Lauf)
- `pruefbericht-<skills|starter>-aktuell.md` und `-<Datum_Uhrzeit>.md` (einzelne Selbsttests), `-aktuell.json` (Zusammenfassung für `make check`)
- `<skills|starter>.xml` (JUnit, für die Pipeline)

In der Pipeline (GitHub Actions) setzt der Nachweis den Link zum Lauf und zum Pull Request selbst ein.

Ob die KI die Skills befolgt, prüfen diese Tests nicht. Das macht das Prüfskript mit der Testaufgabe (HKA-30).
