# Pipeline: Prüfung bei Pull Requests

*Status: Entwurf · Stand 03.11.2026 · Ticket HKA-47 · Verantwortlich: Yaraslau Krautsou*

Beschreibt [`.github/workflows/pruefung.yml`](../.github/workflows/pruefung.yml). Die Datei ist in beiden Golden Mastern gleich und kommt in jede daraus angelegte App. Verwaltete Datei: nicht verändern.

## Wann sie läuft

| Auslöser | Zweig |
|---|---|
| Pull Request | nach `main` oder `develop` |
| Push | auf `develop` |
| von Hand | GitHub, Reiter „Actions“, „Prüfung“, „Run workflow“ |

Die Pipeline prüft nur. Sie spielt nichts auf einen Server ein.

## Was sie prüft

Ein Job mit dem Namen `check` (Pflicht-Check). Er ist nur grün, wenn alles besteht:

1. **Secret-Scan** mit Gitleaks über den ganzen Verlauf des Zweigs.
2. **Browser für die Seitenprüfung:** Chromium aus dem Cache oder neu geladen (`make browser BROWSER_FLAGS=--with-deps`, mit den Systembibliotheken). Der Cache gilt, solange sich die Lock-Datei nicht ändert.
3. **`make check`** mit `CHECK_DOCKER=1`: Selbsttests der Skills und des Starters (mit Container), Seitenprüfung im Browser (`make check-seiten`), `make lint` und `make test`.

Schon vor dem Push prüft Gitleaks im DevContainer jeden Commit (`tools/commit-schutz.sh`, HKA-63). Der Secret-Scan der Pipeline fängt ab, was ohne DevContainer committet wurde.

Secret-Scan und `make check` laufen immer zu Ende, auch wenn einer rot ist. So entsteht der Prüfnachweis auch bei einem Fehler.

## Wo das Ergebnis steht

- **Seite des Laufs:** Prüfnachweis und Checkliste Code-Review in der Zusammenfassung.
- **Kommentar im Pull Request** (P4, HKA-172): derselbe Prüfnachweis als **ein** Kommentar, mit Commit, Ergebnis
  des Jobs `check` und Link zum Lauf. Ein neuer Lauf ersetzt ihn, es bleibt immer nur einer. Das macht ein eigener
  Job `kommentar` nach `check`. Nur er darf in den Pull Request schreiben (`contents: read`, `pull-requests: write`);
  `check` mit dem Code des Pull Requests darf nur lesen (`contents: read`). Es gibt kein `pull_request_target`. Bei
  einem Pull Request aus einem Fork entfällt der Kommentar, weil GitHub dort keine Schreibrechte gibt. Den Aufbau
  prüft ein Selbsttest des Starters.
- **Artefakt `pruefberichte`** (30 Tage): `build/pruefberichte/` mit `pruefnachweis-aktuell.md` und den Prüfberichten. Den Prüfnachweis (Vorlage B) legt der Reviewer als Kommentar im Jira-Ticket an, ohne Jira-Ticket als Kommentar im Pull Request. Pull Request und Commit stehen schon darin.
- **Maßgeblich ist dieser Nachweis der Pipeline**, nicht der aus einem lokalen `make check`: Lokal fehlt der Link zum Pull Request, und der Commit ist der Stand vor dem eigenen Commit. Die Datei unter `build/` kommt nie in den Pull Request (`.gitignore`); nicht von Hand kopieren.
- Was der Reviewer zusätzlich selbst ausführt, zum Beispiel `make check`, nennt er im Prüfnachweis hinter „geprüft mit“ als Beleg.

## Branchschutz

Der Branchschutz auf `main` verlangt den Pflicht-Check **`check`** und die Freigabe durch eine zweite Person. Einrichten kann ihn nur, wer den Account des Repositories besitzt. Das Skript für neue Apps soll ihn setzen (HKA-54).

## Nur in den Golden Mastern

Die Selbsttests vergleichen den Golden Master mit dem anderen Golden Master und mit dem freigegebenen Portal-SDK. Die Pipeline legt dafür `awp-hka-gold-python` bzw. `awp-hka-gold-js` und `portal` neben das Repository. Gibt es dort einen Zweig mit demselben Namen wie Ihr Zweig, wird er genommen. So besteht eine Regel, die Sie in beiden Golden Mastern gleich ändern, den Gleichlauf schon vor dem Merge. In einer App fehlen beide Repositories, die Prüfungen stehen dann als „übersprungen“ im Bericht.

## Wenn die Pipeline rot ist

1. Öffnen Sie den Lauf und den roten Schritt.
2. Führen Sie lokal `make check` aus. Mit `CHECK_DOCKER=1 make check` läuft auch der Container-Test. Das Ergebnis ist dasselbe wie in der Pipeline.
3. Ist die Seitenprüfung rot: Der Prüfbericht nennt Seite, Sprache, Regel-ID und Element; alle Befunde stehen im Artefakt in `seiten-befunde-aktuell.md`. Lokal: `make check-seiten` (einmal vorher `make browser`). Beheben Sie den Befund. Nur wenn das nicht geht: Ausnahme mit Begründung in `tests/seiten.json` (README, „Seitenprüfung im Browser“).
4. Meldet Gitleaks ein Geheimnis: Löschen Sie es nicht nur aus der Datei. Widerrufen Sie es und tauschen Sie es aus (Skill `secrets`, Regel R-SEC-4).
5. Schalten Sie die Prüfung nicht ab und ändern Sie `.github/workflows/` nicht.
