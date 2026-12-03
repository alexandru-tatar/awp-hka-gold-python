# Dokumentation: Übersicht

*Status: Entwurf · Stand 01.11.2026 · Ticket HKA-22 · Verantwortlich: David Coric*

Golden Master für Portal-Apps: Python (FastAPI). Diese Seite zeigt, was wo liegt. Das Schwester-Repository `awp-hka-gold-js` hat dieselbe Struktur.

**Hinweis:** Der Starter liegt noch auf dem Branch `feat/golden-master-python`. Die Verweise auf das README und die Skills greifen erst nach dessen Merge.

## Was wo liegt

| Ort | Inhalt |
|---|---|
| [`README.md`](../README.md) | Befehle, Aufbau, Wartung, Selbsttests des Starters |
| [`.agents/skills/README.md`](../.agents/skills/README.md) | Regeln für die KI |
| [`AGENTS.md`](../AGENTS.md) | Einstieg für KI-Assistenten: nennt die Skills und die Grundregeln (verwaltet) |
| `AGENTS.local.md` | Eigene Hinweise des App-Teams für die KI (optional, im Golden Master nicht vorhanden) |
| [`CLAUDE.md`](../CLAUDE.md) | Verweisdatei für Claude Code auf `AGENTS.md` (verwaltet) |
| [`.claude/settings.json`](../.claude/settings.json) | Sperre für Claude Code: `testdaten-sensibel/` nicht lesen und nicht schreiben (verwaltet) |
| [`testdaten-sensibel/`](../testdaten-sensibel/LIESMICH.md) | Pseudonymisierte Testdaten, nur auf dem eigenen Rechner; im Repository nur `LIESMICH.md` |
| [`ki-werkzeuge.md`](ki-werkzeuge.md) | Welches KI-Werkzeug welche Datei liest, und wie man ein weiteres ergänzt |
| [`pipeline.md`](pipeline.md) | Prüfung bei Pull Requests (GitHub Actions): Auslöser, Prüfschritte, Ergebnis, Vorgehen bei Rot |
| [`image-tag.md`](image-tag.md) | Image-Tag und Labels: Aufbau, Befehle, Testanleitung (HKA-65) |
| [`testdaten-sensibel.md`](testdaten-sensibel.md) | Ordner für sensible Testdaten: Schutz, Grenzen, Testanleitung (HKA-67) |
| [`betrieb/betriebsanleitung.md`](betrieb/betriebsanleitung.md) | Betriebsanleitung: Start, Stopp, Neustart, Fehlerfall, Aktualisieren, Zurücksetzen, Beenden, Sichern |
| [`adr/index.md`](adr/index.md) | Index der Architekturentscheidungen, Verweis auf Confluence |
| [`adr/0000-vorlage.md`](adr/0000-vorlage.md) | Vorlage für eine neue Entscheidung |

## Architektur

Der Starter hat keine eigenen Diagramme. Das C4-Diagramm liegt im Portal-Repository: [`docs/08-c4-container.md`](https://github.com/alexandru-tatar/awp-hka-intranet-portal/blob/main/docs/08-c4-container.md).

## Reservierte Pfade

Diese Pfade erzeugt später die Plattform. Legen Sie dort nichts von Hand an:

- `docs/fehlercodes.md`
