# Zeitzone: Container laufen in Europe/Berlin

*Status: Entwurf · Stand 01.12.2026 · Ticket HKA-66 · Verantwortlich: Xuan Thanh Tran*

Jeder Container einer Portal-App läuft in der Zeitzone Europe/Berlin: im Winter MEZ (`CET`), im Sommer MESZ (`CEST`). Ohne Angabe liefe er in UTC. Dann meint ein Zeitstempel ohne Zeitzone in jedem Dienst etwas anderes (Kundenmeeting 12.11.2026).

## Wo die Zeitzone gesetzt wird

| Ort | Was | Wirkung |
|---|---|---|
| `Dockerfile`, letzte Stufe | `ENV TZ=Europe/Berlin` | gilt für jeden Start des Images: `docker run`, `make deploy`, Image aus GHCR |
| `Dockerfile`, letzte Stufe | `RUN test -f /usr/share/zoneinfo/Europe/Berlin` | Der Build bricht ab, wenn die Zeitzonendaten (Paket `tzdata`) fehlen. Ohne sie liefe der Container trotz `TZ` still in UTC. |
| `tools/deploy.sh` | `-e TZ=Europe/Berlin` beim Start; mit `compose.yml` in `compose.deploy.yml` für den Service `app` | gilt auch für ein fertiges Image (`IMAGE=…`) aus einem älteren Stand. Eine eigene Angabe für `app` in `compose.yml` wird überschrieben. |

Die Basis-Images `python:3.14-slim-trixie` und `node:24-trixie-slim` enthalten `tzdata` (geprüft am 01.12.2026). Das Dockerfile installiert deshalb nichts nach, es prüft nur.

`make dev` und `make start` starten die App ohne Container. Sie laufen in der Zeitzone des eigenen Rechners.

## Testanleitung (HKA-66)

**AK1 und AK3** prüft `make check-starter`:

- Bereich „Container“: `ENV TZ=Europe/Berlin` und die Prüfung der Zeitzonendaten stehen in der letzten Stufe des `Dockerfile`.
- Negativfall (AK3): ohne `TZ`, mit `TZ=UTC`, mit `TZ` nur in der Build-Stufe, mit einem späteren `ENV TZ=Etc/UTC` und ohne die Prüfung der Zeitzonendaten. In jedem Fall meldet die Prüfung den Fehler mit Text, zum Beispiel `Dockerfile: ENV TZ=Europe/Berlin fehlt in der letzten Stufe. Der Container liefe in UTC.`
- Bereich „Container im Betrieb“ (nur mit `CHECK_DOCKER=1`, in der Pipeline immer): baut das Image, startet es und erwartet bei `date +%Z` die Ausgabe `CET` oder `CEST`.
- Bereich „Image und Deploy“: `make deploy` startet mit `-e TZ=Europe/Berlin`, auch mit `IMAGE=…`, und schreibt `TZ: Europe/Berlin` für `app` in `compose.deploy.yml`.

**AK1 von Hand:**

```bash
make docker
docker run --rm --entrypoint date meine-app:test-20261201-1430 +%Z
```

Statt `meine-app:test-20261201-1430` das Image aus der letzten Zeile von `make docker` nehmen. Erwartet: `CET` (Winter) oder `CEST` (Sommer).

**AK2 auf der Test-VM:** auf dem eigenen Rechner, mit VPN im Hochschulnetz, in einer App mit eigenem `slug` (im Beispiel `noten`):

1. Einspielen wie in der [Testanleitung zum Image-Tag](image-tag.md#testanleitung-hka-65):

   ```bash
   make deploy VM=iwi-hean-05.hs-karlsruhe.de
   ```

2. Zeitzone im laufenden Container abfragen:

   ```bash
   ssh -t sadmin@iwi-hean-05.hs-karlsruhe.de "sudo docker exec app-noten date +%Z; sudo docker exec app-noten printenv TZ"
   ```

   Erwartet: `CET` oder `CEST`, danach `Europe/Berlin`.

Als Nachweis die Ausgabe aus Schritt 2 in den Prüfnachweis im Jira-Ticket kopieren.

**AK4** prüft eine zweite Person im Review. `make check-starter` vergleicht zusätzlich im Bereich „Gleichlauf“ die Zeilen zur Zeitzone in beiden `Dockerfile`. `tools/deploy.sh` ist in beiden Golden Mastern Byte für Byte gleich.

## Offene Punkte

<!-- TODO: Im Team klären (HKA-66):
- AK1 nennt "make start". make start startet die App ohne Container. Gemeint ist wohl der Start des Images aus make docker (docker run). Sollen make dev und make start auch TZ=Europe/Berlin setzen?
- Weitere Services aus compose.yml (z. B. eine Datenbank) setzt tools/deploy.sh nicht auf Europe/Berlin. Bei einer Datenbank kann TZ die Standard-Zeitzone ändern. Das Umstellen bestehender Daten ist nicht Teil von HKA-66.
- Portal, Gateway und Adapter sind keine App-Container und nicht Teil von HKA-66. Ob sie auch in Europe/Berlin laufen sollen, braucht ein eigenes Ticket.
- Fehlt tzdata in einem späteren Basis-Image, bricht der Build ab. Dann tzdata im Dockerfile per apt-get installieren.
-->
