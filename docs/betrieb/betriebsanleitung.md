# Betriebsanleitung

*Status: Entwurf, Gliederung noch nicht im Team abgestimmt · Stand 01.11.2026 · Ticket HKA-22 · Verantwortlich: David Coric*

Für Personen, die die Plattform betreiben, aber nicht täglich damit arbeiten. Hier stehen nur Befehle, die es im Repository gibt. Alles andere ist als TODO markiert. Eine Übersicht aller Befehle steht im [README](../../README.md#befehle).

**Stopp oder Beenden?** Stopp hält die App vorübergehend an, sie kommt wieder. Beenden legt die App dauerhaft still.

**Zurücksetzen** heißt: zurück auf die vorherige Version. Es heißt nicht, dass Daten gelöscht werden.

<!-- TODO: Begriffe Stopp, Beenden und Zurücksetzen im Team abstimmen. -->

## 1. Start

**Zweck:** Die App starten.

**Voraussetzungen:** Das Werkzeug `uv` ist installiert. Python 3.14 holt `uv` selbst. Für den Container zusätzlich Docker.

**Schritte:**

1. App direkt starten: `make start`. Die App lauscht auf Port 8080.
2. Oder im Container starten. Zuerst bauen: `make docker`. Die letzte Zeile nennt das Image, zum Beispiel `meine-app:test-20261127-1430` (Aufbau: [Image-Tag](../image-tag.md)). Dann mit diesem Namen starten:

   ```bash
   docker run --rm --read-only --cap-drop=ALL --tmpfs /tmp --publish 8080:8080 meine-app:test-20261127-1430
   ```

3. Prüfen: <http://localhost:8080/healthz> antwortet mit `{"status":"ok"}`.

Ohne das Portal davor antworten die Seiten der App mit 401. Das ist richtig, denn die Anmeldung läuft über das Portal.

`make dev` startet die App mit Test-Anmeldung. Verwenden Sie es nur zum Entwickeln, nie im Betrieb.

<!-- TODO: Start auf der HKA-VM ergänzen. Im Repository gibt es dafür keinen Befehl. Geplant: platform.sh up (Portal-Repository, claude-proposal/10-platform-ops.md §5), deploy.sh deploy (claude-proposal/09-pipeline-and-deploy.md §5.2). -->

## 2. Stopp

**Zweck:** Die App vorübergehend anhalten, ohne etwas zu löschen.

**Voraussetzungen:** Die App läuft.

**Schritte:**

<!-- TODO: Schritte ergänzen. Das Repository enthält keinen Stopp-Befehl. Geplant: platform.sh down (claude-proposal/10-platform-ops.md §5). Dieser Befehl stoppt laut Spezifikation nur das Portal, nicht die Apps. Für eine einzelne App ist kein Stopp-Befehl festgelegt: klären. -->

## 3. Neustart

**Zweck:** Die laufende App neu starten, zum Beispiel nach einer Störung.

**Voraussetzungen:** Die App läuft oder ist abgestürzt.

**Schritte:**

<!-- TODO: Schritte ergänzen. Das Repository enthält keinen Neustart-Befehl. Geplant: platform.sh restart (claude-proposal/10-platform-ops.md §5). Für eine einzelne App ist kein Neustart-Befehl festgelegt: klären. -->

## 4. Fehlerfall

**Zweck:** Herausfinden, was nicht stimmt, und die App wieder in Betrieb bringen.

**Voraussetzungen:** Zugang zu dem Rechner, auf dem die App läuft. Für die Tests zusätzlich der Quellcode.

**Schritte:**

1. Prüfen, ob die App antwortet: <http://localhost:8080/healthz> muss `{"status":"ok"}` liefern.
   Welcher Stand läuft, zeigt die Statusseite `<base>/status`, über das Portal z. B. `/apps/<slug>/status` (mit Anmeldung): Slug, Image-Tag, Bauzeit und Commit als JSON. Ohne Build-Daten (`make dev`) steht dort `unbekannt`. Am Container zeigt `docker inspect` dieselben Werte als Labels.
2. Im Container prüft der `HEALTHCHECK` des Images dasselbe alle 10 Sekunden, nach 3 Fehlversuchen gilt der Container als ungesund. Der Prüfbefehl lautet `python -m platform_sdk.healthcheck`.
3. Welcher Stand läuft: Das Tag des Images nennt die Bauzeit. Den Git-Commit zeigt `docker inspect --format '{{json .Config.Labels}}' <image>` im Label `org.opencontainers.image.revision`. Auf der VM: `sudo docker ps --filter name=app-<slug> --format '{{.Image}}'` nennt das Image.
4. Automatische Tests ausführen: `make test`.
5. Regeln und Portal-Bibliothek prüfen: `make lint`.
6. Den Starter als Ganzes prüfen (Plattform-Team): `make check`. Der Prüfnachweis nach der Confluence-Vorlage liegt danach in `build/pruefberichte/pruefnachweis-aktuell.md`; im Jira-Ticket legt ihn der Reviewer an, ohne Jira-Ticket im Pull Request. Mit `CHECK_DOCKER=1 make check-starter` wird zusätzlich der Container gebaut und gestartet.

<!-- TODO: Logs ansehen und typische Störungen ergänzen. Im Repository gibt es dafür keinen Befehl. Geplant: platform.sh status, platform.sh logs, platform.sh check (claude-proposal/10-platform-ops.md §5, Fehlermatrix §12). -->

## 5. Aktualisieren

**Zweck:** Abhängigkeiten, Portal-Bibliothek oder App auf einen neuen Stand bringen.

**Voraussetzungen:** Das Werkzeug `uv` ist installiert. Python 3.14 holt `uv` selbst. Für die Portal-Bibliothek zusätzlich eine freigegebene Kopie aus dem Portal-Repository (dort: `make sdk-release`).

**Schritte:**

Die Befehle und ihre Wirkung stehen im [README, Abschnitt „Wartung“](../../README.md#wartung):

1. Abhängigkeiten: `make lock`.
2. Portal-Bibliothek: `make sdk-update`.
3. Danach prüfen: `make test` und `make lint`.
4. Container neu bauen: `make docker`. Das neue Image bekommt ein neues Tag, das vorherige bleibt erhalten.

**Achtung:** `make sdk-update` sucht die Kopie unter `../portal/sdk/dist/python/platform_sdk`. Heißt der Ordner des Portal-Repositorys anders, zum Beispiel `awp-hka-intranet-portal`, geben Sie den Pfad mit `SDK_DIST=…` an.

<!-- TODO: Neue App-Version auf der HKA-VM einspielen. Im Repository gibt es dafür keinen Befehl. Geplant: deploy.sh deploy, für die Plattform platform.sh upgrade (claude-proposal/10-platform-ops.md §7). -->

## 6. Zurücksetzen

**Zweck:** Die App auf die vorherige Version zurückbringen, wenn die neue Version Probleme macht.

**Voraussetzungen:** Es gibt eine vorherige Version. Jedes Image hat ein eigenes Tag, die vorherigen bleiben auf der VM liegen. `sudo docker images <slug>` zeigt sie.

**Automatisch:** Wird eine neue Version beim Einspielen nicht healthy, holt `make deploy` die vorherige Version mit ihren Daten selbst zurück („Rückfall auf <image>“, [README](../../README.md#update-und-rückfall)). Das gilt nur für Apps mit einem Container, nicht mit `compose.yml`.

**Schritte von Hand** (die neue Version ist healthy, macht aber Probleme), auf der VM als `sadmin`:

1. Vorherige Version finden: `sudo docker images <repo>` zeigt die Tags. Das Image der vorherigen Version muss als festes Tag oder Digest in GHCR liegen.
2. Nur wenn die neue Version die Datenbank geändert hat (Migration): Daten von vor dem letzten Update zurückspielen. Sie liegen im Volume `app-<slug>-data-vorher`. Was seit dem Update geschrieben wurde, geht dabei verloren.

   ```bash
   sudo docker stop app-<slug>
   sudo docker run --rm --network none --user 0:0 --cap-drop ALL --cap-add CHOWN --cap-add DAC_OVERRIDE --cap-add FOWNER \
     -v app-<slug>-data-vorher:/von:ro -v app-<slug>-data:/nach --entrypoint sh <vorheriges-image> \
     -c 'find /nach -mindepth 1 -delete && cp -a /von/. /nach/'
   ```

3. Vorherige Version einspielen, auf dem eigenen Rechner: `make deploy VM=<host> IMAGE=<vorheriges-image>`.

**Achtung:** `app-<slug>-data-vorher` gilt nur bis zum nächsten `make deploy`, dann wird es überschrieben. Schritt 2 deshalb vor Schritt 3. Ältere Stände: nächtliche Sicherung ([Kapitel 8](#8-sichern)).

## 7. Beenden

**Zweck:** Die App dauerhaft stilllegen.

**Voraussetzungen:** Es ist entschieden, dass die App nicht mehr gebraucht wird. Zugang zur VM als `sadmin` (ssh, sudo). Bekannt sind der Kurzname `<slug>` aus `manifest.json` und der Besitzer `<owner/repo>`.

**Offen, klären mit Auftraggeber:** Wer entscheidet über das Stilllegen und über die Daten? Welche Frist gilt für das Archiv (Datenschutz)? Bis dahin entscheidet niemand allein, und kein Archiv wird gelöscht.

**Schritte:** Die Reihenfolge ist fest. Erst wenn ein Schritt geklappt hat, folgt der nächste.

1. **Aus dem Portal entfernen.** Die App verschwindet nach etwa 5 s aus dem Menü:

   ```bash
   sudo portal-deploy remove <slug> --owner <owner/repo>
   ```

   Personen mit der Rolle `platform-admin` können das auch auf der Verwaltungsseite des Portals (`/_portal/admin`, „Entfernen …“).
2. **Container stoppen und löschen.** Ein Container (Standard):

   ```bash
   sudo docker stop app-<slug>
   sudo docker rm app-<slug>
   ```

   Mit `compose.yml` (mehrere Container) alle Services der App, ohne die Volumes:

   ```bash
   sudo docker compose -p app-<slug> -f ~/deploy/app-<slug>/compose.yml -f ~/deploy/app-<slug>/compose.deploy.yml down
   ```

3. **Volume sichern.** Die Daten liegen im Volume `app-<slug>-data`, bei `compose.yml` eventuell in weiteren Volumes. Alle anzeigen: `sudo docker volume ls --filter name=app-<slug>`. Sichern: `sudo hka-app-backup now <slug>` (Kapitel 8). Die App ist gestoppt, die Sicherung ist also vollständig. Die letzte Sicherung bleibt nach der Aufbewahrungsfrist erhalten. **Offen:** Ablageort außerhalb der VM.
4. **Volume löschen.** Erst wenn die Sicherung geprüft ist:

   ```bash
   sudo docker volume rm app-<slug>-data
   ```

5. **Archiv nach Ablauf der Frist löschen.** Die Frist ist offen (siehe oben). Das Löschen mit Datum festhalten.

**Achtung, Kurzname nach 90 Tagen:** Nach `remove` bleibt der Kurzname an den Besitzer gebunden. Ein anderes Repository bekommt ihn erst nach 90 Tagen (PF-202). Danach kann ihn jemand anderes registrieren. `tools/deploy.sh` hängt dann ein Volume `app-<slug>-data` ein, das noch da ist, mit allen alten Daten. Deshalb muss Schritt 4 vor Ablauf der 90 Tage erledigt sein.

Den Kurznamen wieder freigeben oder Apps endgültig löschen (`purge`) kann die Registry noch nicht.

## 8. Sichern

**Zweck:** Daten der App sichern und wiederherstellen.

**Voraussetzungen:** Die App speichert Daten. Im Container ist `/data` neben `/tmp` der einzige beschreibbare Ordner (`DATA_DIR=/data`, siehe `Dockerfile`). Auf der Test-VM ist `hka-app-backup` eingerichtet (Portal-Repository, `extras/compose/vm/backup/README.md`, HKA-85).

**Automatisch:** Jede Nacht um 02:30 Uhr sichert die VM alle Volumes `app-<slug>-data` und `app-<slug>_<name>`. Datenbanken werden mit der Backup-API von SQLite kopiert und mit `PRAGMA integrity_check` geprüft; die App muss dafür nicht gestoppt werden. Ältere Sicherungen werden nach der Aufbewahrungsfrist gelöscht, die neueste bleibt immer. Den Stand je App zeigt das Portal unter `/_portal/status` (Spalte „Sicherung“, nur für platform-admin). Secrets und Daten des Adapters werden nicht gesichert.

**Schritte (von Hand):**

1. **Sofort sichern:** im Portal unter `/_portal/status` bei der App „Jetzt sichern“, oder auf der VM:
   ```bash
   sudo hka-app-backup now <slug>
   ```
2. **Prüfen:** `sudo hka-app-backup verify` zeigt je Archiv `Prüfsumme ok` und für jede Datenbank `ok`.
3. **Wiederherstellen** (nur auf der VM, überschreibt die jetzigen Daten):
   ```bash
   sudo hka-app-backup list                          # Lauf aussuchen
   sudo hka-app-backup restore <slug> [--run <lauf>] # stoppt die App, spielt zurück, prüft, startet die App
   ```
   Danach unter `/_portal/status` prüfen, ob die App wieder „in Betrieb“ ist.

**Für die App heißt das:** Alles, was erhalten bleiben soll, gehört nach `DATA_DIR`. Dateien außerhalb von `/data` gehen beim nächsten Deployment verloren und werden nicht gesichert. Nach dem Wiederherstellen startet die App mit der gesicherten Datenbank; neue Migrationen laufen dann wie bei einem Update (README, Abschnitt „Daten und Migrationen“).

**Offen:** Ablage der Archive außerhalb der VM und die Aufbewahrungsfrist passend zu den Löschfristen (HKA-84). Bis dahin liegen die Archive auf der VM unter `/srv/backup/apps`.
