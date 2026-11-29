# Seitenprüfung im Browser (HKA-81)

Verwaltete Dateien: nicht verändern (sonst PF-108). In JavaScript- und Python-Golden-Master byte-gleich.

| Datei | Inhalt |
| --- | --- |
| `hka-regeln.js` | Ruft axe-core auf und prüft die Regeln der HKA, die axe nicht kennt. Liefert die Befunde mit Regel-ID. |
| `axe.min.js` | axe-core 4.14.0 von Deque Systems, unverändert aus dem npm-Paket `axe-core@4.14.0` |
| `axe-LICENSE.txt` | Lizenz von axe-core (Mozilla Public License 2.0) |
| `pruefungen.json` | Prüfungen im Prüfbericht: Bereich, Titel, Regeln und ob sie in dieser Version aktiv sind |
| `negativfall.html` | Feld ohne Label, Knopf „OK“, grauer Text: wird in die erste Seite eingebaut und muss rot werden |

Herkunft von `axe.min.js`: npm-Paket `axe-core@4.14.0`, Integrität
`sha512-9WTZxEjsZ7b13TH8JPmbV2z8CHbl80/2hm3XPEG4JgNdQLK81IBRXmSxHfMAOkSqQeRxT/0dwNDz2GOm3zzpcQ==`,
SHA-256 der Datei `20c09fe157a8a34a30e241aaa1fcdade657734f08ab379ecfbeb7d45cc46e878`.
Die Selbsttests prüfen den SHA-256 (`make check-seiten`).

Neue Version: Datei aus dem npm-Paket übernehmen, Integrität und SHA-256 hier und in den Selbsttests ändern,
in beiden Golden Mastern gleich.

## Erste Version und weitere Regeln

In der ersten Version (HKA-81) laufen nur die Prüfungen in der Liste `BASIS` in `hka-regeln.js`:
axe `color-contrast` (R-A11Y-1), axe `image-alt` (R-A11Y-7) und die eigenen Prüfungen für R-A11Y-3, R-UI-2
und R-UI-3. Der Code für R-UI-4, R-DES-5, Tabellen, Überschriften und weitere axe-Regeln bleibt erhalten und
läuft im Selbsttest mit `hkaSeitenpruefung({ alle: true })` an den Beispielseiten mit.

Eine Prüfung dazunehmen, in beiden Golden Mastern gleich:

1. In `hka-regeln.js` eine Zeile in `BASIS` ergänzen, zum Beispiel `"hka:R-UI-4"` oder `"axe:heading-order"`.
2. In `pruefungen.json` die passende Prüfung auf `"aktiv": true` setzen.
3. `make check-seiten`: Der Selbsttest „Aktive Prüfungen“ hält beide Listen gleich.

Gehört eine axe-Regel noch zu keiner Regel der HKA, zuerst in `AXE_REGEL` eintragen.
