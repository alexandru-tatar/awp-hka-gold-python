#!/usr/bin/env bash
# Eine App mit einem Container starten, mit Rückfall auf die vorherige Version (HKA-170, P1 aus HKA-147).
# Verwaltete Datei: in beiden Golden Mastern gleich. tools/deploy.sh ruft das Skript lokal direkt auf und auf der VM
# nach scp aus ~/deploy/app-<slug>/ (mit sudo).
#
# Aufruf:  bash tools/start-app.sh app-<slug> <Optionen für docker run …> <image>
#          Die Optionen und das Image gehen unverändert an "docker run -d --name app-<slug>".
#
# Ablauf (nacheinander, nie zwei Versionen zugleich: die neue Version migriert die SQLite-Datenbank, danach startet die
# alte nicht mehr):
#   1. Läuft schon ein Container app-<slug>: altes Image merken, Container stoppen und in app-<slug>-alt umbenennen.
#   2. Volume app-<slug>-data nach app-<slug>-data-vorher kopieren (die App ist gestoppt, die Kopie also vollständig).
#   3. Neue Version als app-<slug> starten und auf "healthy" warten.
#   4. Healthy: app-<slug>-alt löschen. Die Kopie bleibt bis zum nächsten Update (Rückfall von Hand: Betriebsanleitung).
#   5. Nicht healthy: neue Version löschen, Daten aus der Kopie zurück, app-<slug>-alt wieder als app-<slug> starten.
#      Exit-Code 1, die Ausgabe nennt den Rückfall. Beim ersten Start (kein alter Container) gibt es keinen Rückfall.
#
# Exit-Codes: 0 neue Version läuft, 1 neue Version läuft nicht (mit oder ohne Rückfall), 2 falscher Aufruf.
# Alle Meldungen gehen auf stderr, damit der Aufrufer stdout verwerfen kann.
#
# Umgebungsvariablen:
#   PORTAL_LANG          Sprache der Meldungen: de oder en (Standard: nach LC_ALL, LC_MESSAGES, LANG, sonst de)
#   START_VERSUCHE       Wie oft der Zustand abgefragt wird, bis "healthy" (Standard: 30)
#   START_PAUSE          Sekunden zwischen zwei Abfragen (Standard: 2, zusammen also bis zu 60 s)
#
# Läuft mit bash 3.2 (macOS, make deploy-local). Das Skript liest und schreibt keine Zugangsdaten.

if [ -z "${BASH_VERSION:-}" ]; then
  echo "start-app.sh: bitte mit bash starten: bash tools/start-app.sh …" >&2
  exit 2
fi
set -uo pipefail

# Sprache der Meldungen (HKA-101), wie in tools/deploy.sh
sprache() {
  local wert=${PORTAL_LANG:-}
  case "$wert" in en|EN) echo en; return ;; de|DE) echo de; return ;; esac
  for wert in "${LC_ALL:-}" "${LC_MESSAGES:-}" "${LANG:-}"; do
    if [ -n "$wert" ]; then
      case "$wert" in en|en_*|en.*) echo en ;; *) echo de ;; esac
      return
    fi
  done
  echo de
}
SPRACHE=$(sprache)
t() { if [ "$SPRACHE" = en ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }

meldung() { echo "==> $*" >&2; }
fehler() { echo "$(t FEHLER ERROR): $*" >&2; }

VERSUCHE=${START_VERSUCHE:-30}
PAUSE=${START_PAUSE:-2}

if [ "$#" -lt 2 ]; then
  echo "$(t "Aufruf" "Usage"): bash tools/start-app.sh app-<slug> <docker-run-Optionen …> <image>" >&2
  exit 2
fi
NAME=$1
shift
if ! [[ "$NAME" =~ ^app-[a-z][a-z0-9-]{2,30}$ ]]; then
  fehler "$(t "ungültiger Containername: $NAME (erwartet app-<slug>)" "invalid container name: $NAME (expected app-<slug>)")"
  exit 2
fi
for NEU_IMAGE in "$@"; do :; done   # das letzte Argument ist das Image
ALT="$NAME-alt"
DATEN="$NAME-data"
KOPIE="$NAME-data-vorher"

gibt_es() { docker container inspect "$1" >/dev/null 2>&1; }

# Zustand eines Containers: "healthy", "unhealthy", "starting", "beendet" oder "fehlt"
zustand() {
  local wert
  wert=$(docker inspect -f '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' "$1" 2>/dev/null) || {
    echo fehlt
    return
  }
  case "$wert" in
    "running healthy") echo healthy ;;
    "running unhealthy") echo unhealthy ;;
    running*) echo starting ;;
    *) echo beendet ;;
  esac
}

# Wartet, bis der Container healthy ist; gibt den letzten Zustand aus, Exit-Code 0 nur bei healthy
warten() {
  local status=fehlt i=0
  while [ "$i" -lt "$VERSUCHE" ]; do
    status=$(zustand "$1")
    case "$status" in healthy | unhealthy | beendet | fehlt) break ;; esac
    i=$((i + 1))
    if [ "$i" -lt "$VERSUCHE" ]; then sleep "$PAUSE"; fi
  done
  echo "$status"
  [ "$status" = healthy ]
}

# Inhalt eines Volumes in ein anderes kopieren, mit Besitzer und Rechten. Ein Hilfscontainer aus dem Image der alten
# Version (hat sh und cp), ohne Netz, mit nur den Rechten zum Lesen und Setzen von Besitz und Rechten.
kopieren() {  # $1 = von, $2 = nach, $3 = Image
  docker run --rm --network none --read-only --user 0:0 \
    --cap-drop ALL --cap-add CHOWN --cap-add DAC_OVERRIDE --cap-add FOWNER --security-opt no-new-privileges \
    -v "$1:/von:ro" -v "$2:/nach" --entrypoint sh "$3" \
    -c 'find /nach -mindepth 1 -delete && cp -a /von/. /nach/' >/dev/null
}

log_zeilen() {
  echo "$(t "Letzte Zeilen aus dem Log:" "Last log lines:")" >&2
  docker logs --tail 30 "$1" >&2 2>&1 || true
}

# ── Reste eines abgebrochenen Laufs ──────────────────────────────────────────

if gibt_es "$ALT"; then
  if gibt_es "$NAME"; then
    meldung "$(t "Rest eines früheren Updates entfernen: $ALT" "Remove leftover from an earlier update: $ALT")"
    docker rm -f "$ALT" >/dev/null 2>&1 || true
  else
    meldung "$(t "Rest eines früheren Updates: $ALT wird wieder $NAME" "Leftover from an earlier update: $ALT becomes $NAME again")"
    docker rename "$ALT" "$NAME" || { fehler "$(t "Umbenennen nicht möglich" "rename failed")"; exit 1; }
  fi
fi

# ── 1. und 2.: alte Version stoppen und Daten kopieren ───────────────────────

ALT_IMAGE=""
if gibt_es "$NAME"; then
  ALT_IMAGE=$(docker inspect -f '{{.Config.Image}}' "$NAME") || { fehler "$(t "docker inspect $NAME fehlgeschlagen" "docker inspect $NAME failed")"; exit 1; }
  meldung "$(t "Alte Version stoppen" "Stop old version"): $ALT_IMAGE"
  docker stop "$NAME" >/dev/null || { fehler "$(t "$NAME lässt sich nicht stoppen, nichts geändert" "$NAME cannot be stopped, nothing changed")"; exit 1; }
  if ! docker rename "$NAME" "$ALT"; then
    docker start "$NAME" >/dev/null 2>&1 || true
    fehler "$(t "Umbenennen nicht möglich, alte Version läuft weiter" "rename failed, old version keeps running")"
    exit 1
  fi
  meldung "$(t "Daten kopieren" "Copy data"): $DATEN -> $KOPIE"
  if ! { docker volume create "$KOPIE" >/dev/null && kopieren "$DATEN" "$KOPIE" "$ALT_IMAGE"; }; then
    docker rename "$ALT" "$NAME" && docker start "$NAME" >/dev/null
    fehler "$(t "Kopie der Daten gescheitert, alte Version läuft weiter: $ALT_IMAGE" "copying the data failed, old version keeps running: $ALT_IMAGE")"
    exit 1
  fi
else
  meldung "$(t "Erster Start von $NAME, ohne Rückfall" "First start of $NAME, without fallback")"
fi

# ── 3.: neue Version starten und warten ──────────────────────────────────────

meldung "$(t "Neue Version starten" "Start new version"): $NEU_IMAGE"
STATUS=fehlt
if docker run -d --name "$NAME" "$@" >/dev/null; then
  meldung "$(t "warten auf healthy" "wait for healthy")"
  STATUS=$(warten "$NAME")
fi

# ── 4.: healthy ──────────────────────────────────────────────────────────────

if [ "$STATUS" = healthy ]; then
  if [ -n "$ALT_IMAGE" ]; then
    docker rm "$ALT" >/dev/null 2>&1 || true
    meldung "$(t "Update fertig" "Update done"): $ALT_IMAGE -> $NEU_IMAGE. $(t "Daten von vorher im Volume $KOPIE" "Previous data in volume $KOPIE")"
  else
    meldung "$(t "Gestartet" "Started"): $NEU_IMAGE"
  fi
  exit 0
fi

# ── 5.: nicht healthy, Rückfall ──────────────────────────────────────────────

fehler "$NAME $(t "ist nicht healthy" "is not healthy") ($STATUS)."
if gibt_es "$NAME"; then log_zeilen "$NAME"; fi
if [ -z "$ALT_IMAGE" ]; then
  exit 1
fi

meldung "$(t "Rückfall auf" "Fall back to") $ALT_IMAGE"
docker rm -f "$NAME" >/dev/null 2>&1 || true
if ! kopieren "$KOPIE" "$DATEN" "$ALT_IMAGE"; then
  fehler "$(t "Daten aus $KOPIE nicht zurückgespielt. $ALT bleibt gestoppt, nichts weiter geändert. Von Hand weiter: Betriebsanleitung, Rückfall" "Data from $KOPIE not restored. $ALT stays stopped, nothing else changed. Continue by hand: operations guide, fallback")"
  exit 1
fi
if ! { docker rename "$ALT" "$NAME" && docker start "$NAME" >/dev/null; }; then
  fehler "$(t "Alte Version lässt sich nicht starten" "Old version cannot be started"): $ALT_IMAGE"
  exit 1
fi
STATUS=$(warten "$NAME")
if [ "$STATUS" = healthy ]; then
  meldung "$(t "Rückfall auf $ALT_IMAGE: alte Version läuft wieder, Daten von vorher zurück" "Fell back to $ALT_IMAGE: old version runs again, previous data restored")"
else
  fehler "$(t "Rückfall auf $ALT_IMAGE: alte Version ist auch nicht healthy" "Fall back to $ALT_IMAGE: old version is not healthy either") ($STATUS)"
  log_zeilen "$NAME"
fi
exit 1
