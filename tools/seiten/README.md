# Seitenprüfung im Browser (HKA-81)

Verwaltete Dateien: nicht verändern (sonst PF-108). In JavaScript- und Python-Golden-Master byte-gleich.

| Datei | Inhalt |
| --- | --- |
| `hka-regeln.js` | Ruft axe-core auf und prüft die Regeln der HKA, die axe nicht kennt. Liefert die Befunde mit Regel-ID. |
| `axe.min.js` | axe-core 4.14.0 von Deque Systems, unverändert aus dem npm-Paket `axe-core@4.14.0` |
| `axe-LICENSE.txt` | Lizenz von axe-core (Mozilla Public License 2.0) |

Herkunft von `axe.min.js`: npm-Paket `axe-core@4.14.0`, Integrität
`sha512-9WTZxEjsZ7b13TH8JPmbV2z8CHbl80/2hm3XPEG4JgNdQLK81IBRXmSxHfMAOkSqQeRxT/0dwNDz2GOm3zzpcQ==`,
SHA-256 der Datei `20c09fe157a8a34a30e241aaa1fcdade657734f08ab379ecfbeb7d45cc46e878`.
Die Selbsttests prüfen den SHA-256 (`make check-seiten`).

Neue Version: Datei aus dem npm-Paket übernehmen, Integrität und SHA-256 hier und in den Selbsttests ändern,
in beiden Golden Mastern gleich.
