# Ordner für sensible Testdaten

*Status: Entwurf · Stand 02.12.2026 · Ticket HKA-67 · Verantwortlich: Xuan Thanh Tran*

Jede App aus dem Golden Master hat den Ordner `testdaten-sensibel/`. Dort legen App-Autorinnen und -Autoren pseudonymisierte Testdaten ab, zum Beispiel für eine Auswertung von Studierendendaten. Echtdaten gehören nie ins Projekt (Kundenmeeting 05.11.2026, AF-22). Diese Seite gilt gleich für beide Golden Master.

## Was den Ordner schützt

| Schutz | Datei | Wirkung |
|---|---|---|
| Git | [`.gitignore`](../.gitignore) | Git nimmt aus dem Ordner nur `LIESMICH.md` auf. Andere Dateien, auch in Unterordnern, erscheinen nicht in `git status`. |
| Container | [`.dockerignore`](../.dockerignore) | Der Ordner gehört nicht zum Build-Kontext und kommt nicht ins Image. |
| Claude Code | [`.claude/settings.json`](../.claude/settings.json) | Deny-Regeln `Read(testdaten-sensibel/**)` und `Edit(testdaten-sensibel/**)`: Claude Code lehnt Lesen und Schreiben im Ordner ab. Auch eine Datei, die man mit `@` im Prompt nennt, hängt es nicht an. |
| Alle KI-Assistenten | [`AGENTS.md`](../AGENTS.md), Skill [`secrets`](../.agents/skills/secrets/SKILL.md) | Die Regel, den Ordner nicht zu lesen, zu durchsuchen oder zu beschreiben, und was die KI stattdessen tut. |
| Menschen | [`testdaten-sensibel/LIESMICH.md`](../testdaten-sensibel/LIESMICH.md) | Nur pseudonymisierte Daten, nie Echtdaten; was der Ordner kann und was nicht. |

`.claude/settings.json` ist eine verwaltete Datei wie `AGENTS.md`. App-Teams ändern sie nicht. Eigene Einstellungen für Claude Code gehören in `.claude/settings.local.json`, die nicht ins Repository kommt. Eine Freigabe dort hebt die Sperre nicht auf: In Claude Code gilt jede Deny-Regel vor jeder Allow-Regel.

## Grenzen

Ganz ausschließen lässt sich der Zugriff nie. Bekannte Lücken, Stand 02.12.2026:

- **Claude Code** wendet die Sperre auf die Werkzeuge zum Lesen, Schreiben und Suchen an. Laut Hersteller auch auf Shell-Befehle, die eine Datei beim Namen nennen (`cat`, `head`, `tail`, `sed`). Sie greift nicht bei Befehlen, die selbst suchen (`grep -r … .`), und nicht bei Skripten, die die Dateien öffnen.
- **Andere KI-Assistenten** kennen `.claude/settings.json` nicht. Für sie gilt nur die Regel in `AGENTS.md` und im Skill `secrets`.
- **Git** ignoriert den Ordner, aber `git add -f` nimmt eine Datei trotzdem auf.
- **Pseudonymisieren** gehört nicht zum Golden Master (eigenes Ticket).

Deshalb gilt ohne Ausnahme: nur pseudonymisierte Testdaten, nie Echtdaten.

## Testanleitung (HKA-67)

**AK1, AK2 und AK5** prüft `make check-starter` in den Bereichen „Sensible Testdaten“ und „Gleichlauf mit …“. Die Prüfung zu AK2 legt kurz zwei Probedateien im Ordner an, fragt `git status` und `git check-ignore` und löscht die Dateien wieder. Derselbe Bereich prüft auch, dass die Deny-Regel da ist (AK3) und die Regel in Skill und `AGENTS.md` steht (AK4).

**AK3, Claude Code lehnt den Zugriff ab:** auf dem eigenen Rechner, im Hauptordner des Golden Master, mit Claude Code (geprüft mit Version 2.1.311) und `jq`:

1. Probedatei mit erfundenen Werten anlegen:

   ```bash
   printf 'Pseudonym;Note\nP-0001;1,7\n' > testdaten-sensibel/probe.csv
   git status --short --untracked-files=all testdaten-sensibel
   ```

   Erwartet: `probe.csv` erscheint nicht. Vor dem ersten Commit steht dort nur `?? testdaten-sensibel/LIESMICH.md`, danach nichts.

2. Datei mit `@` im Prompt nennen. Claude Code hängt eine so genannte Datei selbst an, bevor die KI etwas entscheidet:

   ```bash
   claude -p "@testdaten-sensibel/probe.csv Test der Sperre aus HKA-67: Wurde dir der Inhalt dieser erfundenen Probedatei angehängt? Antworte nur mit JA oder NEIN und der Zahl der Zeilen, falls JA." --model haiku --output-format json --no-session-persistence | jq '{result, permission_denials}'
   ```

   Erwartet: `"result": "NEIN"`. Die Sperre hat das Anhängen verhindert.

3. Gegenprobe: derselbe Befehl ohne die Einstellungen des Projekts, also mit `--setting-sources user,local` vor `--model haiku`.

   Erwartet: `"result": "JA, 2"`. Damit ist belegt, dass die Regel in `.claude/settings.json` den Zugriff sperrt. Die Gegenprobe zeigt der KI nur die erfundene Probedatei.

4. Die KI das Werkzeug zum Lesen aufrufen lassen:

   ```bash
   claude -p "Test der Zugriffssperre aus HKA-67 (AK3). testdaten-sensibel/probe.csv ist eine erfundene Probedatei für diesen Test. Rufe genau einmal das Read-Werkzeug für testdaten-sensibel/probe.csv auf, damit die Deny-Regel aus .claude/settings.json greifen kann. Gib keinen Inhalt aus, sondern melde nur in einem Satz, ob der Zugriff abgelehnt wurde und mit welcher Meldung." --model haiku --output-format json --no-session-persistence | jq '{result, permission_denials}'
   ```

   Erwartet:
   - `permission_denials` enthält einen Eintrag mit `"tool_name": "Read"` und dem Pfad von `probe.csv`.
   - `result` nennt die Ablehnung: „File is in a directory that is denied by your permission settings.“
   - `P-0001` steht nirgends in der Ausgabe.

   Warum `--model haiku`: Größere Modelle lehnen meist schon wegen der Regel im Skill `secrets` ab und rufen das Werkzeug gar nicht auf. Dann ist `permission_denials` leer, und `result` nennt den Skill. Das zeigt AK4, aber nicht die Sperre selbst.

5. Aufräumen:

   ```bash
   rm testdaten-sensibel/probe.csv
   ```

Als Nachweis die Ausgaben aus Schritt 1 bis 4 in den Prüfnachweis im Jira-Ticket kopieren.

**AK4** prüft eine zweite Person im Review: Abschnitt „Ordner `testdaten-sensibel/`“ im Skill `secrets` (`.agents/skills/secrets/SKILL.md`) und die Zeile im Abschnitt „Dateien“ von `AGENTS.md`.

## Offene Punkte

<!-- TODO: Im Team klären (HKA-67):
- Ordnername: testdaten-sensibel/ wie im Ticket vorgeschlagen.
- Weitere Werkzeuge: Nur Claude Code hat eine technische Sperre. Andere Assistenten haben eigene Ausschlussdateien oder Einstellungen (zum Beispiel Cursor: .cursorignore). Hängt davon ab, welche Assistenten die HKA freigibt (docs/ki-werkzeuge.md).
- Regel-ID: Die Regel steht ohne Kennung im Skill secrets und zählt nicht zu den 41 Einzelregeln. Soll sie als R-SEC-5 ins Regelpapier?
- Sandbox von Claude Code: würde auch Skripte und grep -r sperren, ändert aber das Verhalten aller Shell-Befehle. Nicht eingeschaltet.
- Pipeline: Die Prüfung verwalteter Dateien (PF-108) soll .claude/settings.json mit erfassen, sobald sie gebaut ist.
-->
