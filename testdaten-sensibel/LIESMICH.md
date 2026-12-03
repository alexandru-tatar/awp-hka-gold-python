# Ordner für sensible Testdaten

**Nur pseudonymisierte Testdaten, nie Echtdaten.**

Hier legen Sie Testdaten ab, die echten Daten ähneln, zum Beispiel eine Liste von Studierenden für eine Auswertung. Die Daten bleiben auf Ihrem Rechner. Dieser Ordner ist in jeder App aus dem Golden Master gleich (Ticket HKA-67).

## Was hier hinein darf

- **Pseudonymisierte Daten:** Namen, Matrikelnummern, E-Mail-Adressen und andere Merkmale sind durch erfundene Werte ersetzt. Aus den Daten allein lässt sich keine Person erkennen.
- **Nie Echtdaten:** keine Daten echter Personen, auch nicht „nur kurz zum Testen“ und auch nicht einzelne Zeilen.
- **Keine Zuordnungstabelle:** Die Liste, die ein Pseudonym einer echten Person zuordnet, gehört nie in dieses Projekt.

## Was der Ordner für Sie tut

- **Git:** Git nimmt aus diesem Ordner nur diese Datei auf. Alles andere taucht in `git status` nicht auf und kommt nicht ins Repository. Erzwingen Sie das nicht mit `git add -f`.
- **Container:** Der Ordner kommt nicht in das Image der App (`.dockerignore`).
- **KI-Assistenten:** Claude Code darf hier nichts lesen und nichts schreiben (Regel in `.claude/settings.json`). Die Regeln für alle KI-Assistenten (`AGENTS.md`, Skill `secrets`) verlangen, den Ordner nicht zu lesen.

## Was der Ordner nicht kann

Ganz ausschließen lässt sich der Zugriff nie. Ein KI-Assistent kann die Dateien zum Beispiel über ein Skript oder eine Suche im ganzen Projekt doch lesen. Andere Werkzeuge kennen die Regel für Claude Code nicht. Deshalb gilt die erste Zeile dieser Datei ohne Ausnahme.

## Wenn doch Echtdaten hier liegen

Löschen Sie die Dateien sofort. Hat ein KI-Assistent sie gelesen oder waren sie in Git, melden Sie es dem Plattform-Team.

Mehr dazu: `docs/testdaten-sensibel.md`.
