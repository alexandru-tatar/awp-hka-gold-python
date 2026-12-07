#!/usr/bin/env bash
# Rechner prüfen, bevor es losgeht (HKA-169, Paket P2 aus HKA-147). Verwaltete Datei: in beiden Golden Mastern gleich.
#
# Aufruf:  make doctor
#          bash tools/doctor.sh          # ohne make, z. B. wenn make noch fehlt
#
# Prüft den eigenen Rechner (den Host), nicht den DevContainer:
#   bash      Version wird nur angezeigt (keine Mindestversion; das Skript läuft auch mit bash 3.2 unter macOS)
#   make      vorhanden                                                     Pflicht
#   Docker    Programm vorhanden und Dienst erreichbar                      Pflicht
#   VS Code   Erweiterung "Dev Containers" (ms-vscode-remote.remote-containers)   fehlt: Warnung, nicht prüfbar: Hinweis
#             (unter WSL über die Windows-Seite mit cmd.exe; antwortet code nicht rechtzeitig: nicht prüfbar)
#   Speicher  frei im Projektordner: unter 5 GB Fehler, unter 10 GB Warnung; Arbeitsspeicher für Docker unter 4 GB Warnung
#   Hinweise  Projekt unter /mnt/<Laufwerk> in WSL (langsam), Windows ohne WSL (Git Bash, nicht offiziell unterstützt)
# GB heißt hier 10^9 Byte. Das Skript installiert und ändert nichts.
#
# Ergebnis je Prüfung: OK, WARNUNG (geht, aber besser beheben), FEHLT (muss behoben werden), HINWEIS (zur Info)
# Exit-Code: 0 = alle Pflichtprüfungen OK (Warnungen und Hinweise erlaubt)
#            1 = mindestens eine Pflichtprüfung fehlt
#            2 = falscher Aufruf
#
# Umgebungsvariablen:
#   PORTAL_LANG          Sprache der Meldungen: de oder en   (Standard: nach LC_ALL, LC_MESSAGES, LANG, sonst de; HKA-101)
#   DOCTOR_ZEITGRENZE    Sekunden, die docker, code und cmd.exe höchstens brauchen dürfen (Standard: 15)
#   DOCTOR_PROC_VERSION  nur für die Selbsttests: Datei statt /proc/version (Erkennung von WSL)
#   DOCTOR_PFAD          nur für die Selbsttests: Projektordner statt des Ordners über tools/

if [ -z "${BASH_VERSION:-}" ]; then
  echo "Bitte mit bash starten: bash tools/doctor.sh / Please run with bash: bash tools/doctor.sh" >&2
  exit 2
fi

set -uo pipefail # ohne -e: nach einem Fehler weiterprüfen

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

case "${1:-}" in
  "") ;;
  -h|--help)
    t "Aufruf: make doctor  oder  bash tools/doctor.sh" "Usage: make doctor  or  bash tools/doctor.sh"; echo
    t "Prüft bash, make, Docker, die VS-Code-Erweiterung Dev Containers und den Speicher." \
      "Checks bash, make, Docker, the VS Code extension Dev Containers and storage."; echo
    exit 0 ;;
  *)
    echo "$(t "Unbekannte Option" "Unknown option"): $1 ($(t "Hilfe" "help"): bash tools/doctor.sh --help)" >&2
    exit 2 ;;
esac

ZEITGRENZE=${DOCTOR_ZEITGRENZE:-15}
case "$ZEITGRENZE" in ''|*[!0-9]*) ZEITGRENZE=15 ;; esac
PROC_VERSION=${DOCTOR_PROC_VERSION:-/proc/version}
PFAD=${DOCTOR_PFAD:-$(cd "$(dirname "$0")/.." && pwd -P)}
GB=1000000000

ANZAHL_FEHLT=0
ANZAHL_WARNUNG=0
ANZAHL_HINWEIS=0

# zeile <stufe> <text> [<was tun>]: eine Zeile je Prüfung, darunter der nächste Schritt
zeile() {
  local stufe=$1 text=$2 rat=${3:-} wort
  case "$stufe" in
    ok) wort=OK ;;
    warnung) wort=$(t WARNUNG WARNING); ANZAHL_WARNUNG=$((ANZAHL_WARNUNG + 1)) ;;
    fehlt) wort=$(t FEHLT MISSING); ANZAHL_FEHLT=$((ANZAHL_FEHLT + 1)) ;;
    hinweis) wort=$(t HINWEIS NOTE); ANZAHL_HINWEIS=$((ANZAHL_HINWEIS + 1)) ;;
  esac
  printf '  %-8s %s\n' "$wort" "$text"
  if [ -n "$rat" ]; then printf '  %-8s -> %s\n' "" "$rat"; fi
}

# mit_zeitgrenze <befehl…>: gibt die Ausgabe des Befehls aus; Exit-Code des Befehls, 124 nach Ablauf der Zeitgrenze.
# Eigene Umsetzung, weil macOS kein timeout mitbringt.
mit_zeitgrenze() {
  local datei pid zehntel=0 rc
  datei=$(mktemp "${TMPDIR:-/tmp}/doctor.XXXXXX") || return 1
  "$@" >"$datei" 2>/dev/null &
  pid=$!
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$zehntel" -ge $((ZEITGRENZE * 10)) ]; then
      kill "$pid" 2>/dev/null
      wait "$pid" 2>/dev/null
      rm -f "$datei"
      return 124
    fi
    sleep 0.1
    zehntel=$((zehntel + 1))
  done
  wait "$pid"
  rc=$?
  cat "$datei"
  rm -f "$datei"
  return "$rc"
}

gb() { echo $(($1 / GB)); }

SYSTEM=$(uname -s 2>/dev/null || echo unbekannt)
WSL=nein
if [ -r "$PROC_VERSION" ] && grep -qi microsoft "$PROC_VERSION" 2>/dev/null; then WSL=ja; fi

# Was unter diesem System make installiert
make_rat() {
  case "$SYSTEM" in
    Darwin) t "make installieren: xcode-select --install" "Install make: xcode-select --install" ;;
    MINGW*|MSYS*|CYGWIN*) t "Ein WSL2-Terminal nutzen, dort: sudo apt install make (README.md, \"Wo die Befehle laufen\")" \
      "Use a WSL2 terminal, then: sudo apt install make (README.md, \"Wo die Befehle laufen\")" ;;
    *) t "make installieren, z. B.: sudo apt install make" "Install make, e.g.: sudo apt install make" ;;
  esac
}

echo "$(t "Rechner prüfen" "Checking this computer") (make doctor)"

# ── bash ─────────────────────────────────────────────────────────────────────
zeile ok "bash $BASH_VERSION"

# ── make ─────────────────────────────────────────────────────────────────────
if command -v make >/dev/null 2>&1; then
  zeile ok "$(make --version 2>/dev/null | head -n 1)"
else
  zeile fehlt "$(t "make fehlt" "make is missing")" "$(make_rat)"
fi

# ── Docker ───────────────────────────────────────────────────────────────────
DOCKER_RAM=""
if ! command -v docker >/dev/null 2>&1; then
  zeile fehlt "$(t "Docker fehlt" "Docker is missing")" \
    "$(t "Docker Desktop installieren (Windows: mit WSL2, siehe .devcontainer/README.md), unter Linux Docker Engine" \
         "Install Docker Desktop (Windows: with WSL2, see .devcontainer/README.md), on Linux Docker Engine")"
else
  info=$(mit_zeitgrenze docker info --format '{{.ServerVersion}} {{.MemTotal}}')
  rc=$?
  version=${info%% *}
  if [ "$rc" -eq 124 ]; then
    zeile fehlt "$(t "Docker antwortet nicht innerhalb von $ZEITGRENZE s" "Docker does not answer within $ZEITGRENZE s")" \
      "$(t "Docker Desktop neu starten und make doctor wiederholen" "Restart Docker Desktop and run make doctor again")"
  elif [ "$rc" -ne 0 ] || [ -z "$version" ]; then
    zeile fehlt "$(t "Docker ist installiert, der Dienst läuft aber nicht" "Docker is installed, but the service is not running")" \
      "$(t "Docker Desktop starten (Linux: sudo systemctl start docker; Zugriff ohne sudo: .devcontainer/README.md, Abschnitt Linux)" \
           "Start Docker Desktop (Linux: sudo systemctl start docker; access without sudo: .devcontainer/README.md, section Linux)")"
  else
    zeile ok "Docker $version, $(t "Dienst läuft" "service is running")"
    DOCKER_RAM=${info#* }
  fi
fi

# ── VS Code: Dev Containers ──────────────────────────────────────────────────
# Dev Containers ist eine Erweiterung der Oberfläche. Unter WSL ist sie auf der Windows-Seite installiert, code in WSL
# zeigt nur die Erweiterungen der WSL-Seite. Deshalb fragt das Skript dort Windows über cmd.exe. Gibt es keine sichere
# Antwort (cmd.exe fehlt, keine Liste, Zeitgrenze, Fehler), heißt es "nicht prüfbar" als Hinweis, nicht "fehlt".
ERWEITERUNG=ms-vscode-remote.remote-containers
nicht_pruefbar() {
  zeile hinweis "$(t "Erweiterung Dev Containers nicht prüfbar: $1" "Cannot check the extension Dev Containers: $2")" \
    "$(t "In VS Code unter Erweiterungen nachsehen: $ERWEITERUNG" "Check in VS Code under Extensions: $ERWEITERUNG")"
}
erweiterung_bewerten() {
  if printf '%s\n' "$1" | tr -d '\r' | grep -ix "$ERWEITERUNG" >/dev/null; then
    zeile ok "$(t "VS Code mit Erweiterung Dev Containers" "VS Code with the extension Dev Containers")"
  else
    zeile warnung "$(t "Erweiterung Dev Containers fehlt in VS Code" "VS Code is missing the extension Dev Containers")" \
      "$(t "In VS Code unter Erweiterungen installieren: $ERWEITERUNG" "Install it in VS Code under Extensions: $ERWEITERUNG")"
  fi
}
if [ "$WSL" = ja ]; then
  if ! command -v cmd.exe >/dev/null 2>&1; then
    nicht_pruefbar "cmd.exe fehlt, kein Zugriff auf Windows" "cmd.exe is missing, no access to Windows"
  else
    # aus /mnt/c starten: cmd.exe kann einen Ordner im WSL-Dateisystem nicht als aktuellen Ordner nehmen
    erweiterungen=$(cd /mnt/c 2>/dev/null; mit_zeitgrenze cmd.exe /d /c code --list-extensions)
    rc=$?
    if [ "$rc" -eq 124 ]; then
      nicht_pruefbar "Windows antwortet nicht innerhalb von $ZEITGRENZE s" "Windows does not answer within $ZEITGRENZE s"
    elif [ "$rc" -ne 0 ] || [ -z "$(printf '%s' "$erweiterungen" | tr -d '\r\n ')" ]; then
      nicht_pruefbar "VS Code unter Windows liefert keine Liste" "VS Code on Windows returns no list"
    else
      erweiterung_bewerten "$erweiterungen"
    fi
  fi
elif ! command -v code >/dev/null 2>&1; then
  zeile warnung "$(t "VS Code (Befehl code) nicht gefunden, Erweiterung Dev Containers nicht prüfbar" \
                     "VS Code (command code) not found, cannot check the extension Dev Containers")" \
    "$(t "VS Code installieren; unter macOS in VS Code: \"Shell Command: Install 'code' command in PATH\"" \
         "Install VS Code; on macOS in VS Code: \"Shell Command: Install 'code' command in PATH\"")"
else
  erweiterungen=$(mit_zeitgrenze code --list-extensions)
  rc=$?
  if [ "$rc" -eq 124 ]; then
    nicht_pruefbar "code antwortet nicht innerhalb von $ZEITGRENZE s" "code does not answer within $ZEITGRENZE s"
  elif [ "$rc" -ne 0 ]; then
    nicht_pruefbar "code meldet einen Fehler" "code reports an error"
  else
    erweiterung_bewerten "$erweiterungen"
  fi
fi

# ── Speicher ─────────────────────────────────────────────────────────────────
frei_kb=$(df -Pk "$PFAD" 2>/dev/null | awk 'NR == 2 { print $4 }')
case "$frei_kb" in
  ''|*[!0-9]*)
    zeile warnung "$(t "Freier Platz im Projektordner nicht prüfbar" "Cannot check free space in the project folder")" ;;
  *)
    frei=$((frei_kb * 1024))
    text="$(t "Speicher: $(gb "$frei") GB frei im Projektordner" "Storage: $(gb "$frei") GB free in the project folder")"
    rat="$(t "Platz schaffen, z. B. alte Images löschen: docker image prune" "Free up space, e.g. remove old images: docker image prune")"
    if [ "$frei" -lt $((5 * GB)) ]; then
      zeile fehlt "$text, $(t "mindestens 5 GB nötig" "at least 5 GB needed")" "$rat"
    elif [ "$frei" -lt $((10 * GB)) ]; then
      zeile warnung "$text, $(t "empfohlen sind 10 GB" "10 GB recommended")" "$rat"
    else
      zeile ok "$text"
    fi ;;
esac
case "$DOCKER_RAM" in
  ''|*[!0-9]*) ;; # Docker läuft nicht: oben schon gemeldet
  *)
    text="$(t "Arbeitsspeicher für Docker: $(gb "$DOCKER_RAM") GB" "Memory for Docker: $(gb "$DOCKER_RAM") GB")"
    if [ "$DOCKER_RAM" -lt $((4 * GB)) ]; then
      zeile warnung "$text, $(t "empfohlen sind 4 GB" "4 GB recommended")" \
        "$(t "In Docker Desktop unter Settings > Resources mehr Speicher geben" "Give Docker more memory in Docker Desktop under Settings > Resources")"
    else
      zeile ok "$text"
    fi ;;
esac

# ── Hinweise zum System ──────────────────────────────────────────────────────
case "$SYSTEM" in
  MINGW*|MSYS*|CYGWIN*)
    zeile hinweis "$(t "Windows ohne WSL (Git Bash) wird nicht offiziell unterstützt" "Windows without WSL (Git Bash) is not officially supported")" \
      "$(t "Ein WSL2-Terminal nutzen (README.md, \"Wo die Befehle laufen\")" "Use a WSL2 terminal (README.md, \"Wo die Befehle laufen\")")" ;;
esac
if [ "$WSL" = ja ]; then
  case "$PFAD" in
    /mnt/[a-zA-Z]/*)
      zeile hinweis "$(t "Projekt liegt im Windows-Dateisystem ($PFAD), Dateizugriffe sind langsam" \
                         "The project is on the Windows file system ($PFAD), file access is slow")" \
        "$(t "Besser im WSL-Dateisystem klonen, z. B. ~/Projects (.devcontainer/README.md, Abschnitt Windows)" \
             "Better clone it in the WSL file system, e.g. ~/Projects (.devcontainer/README.md, section Windows)")" ;;
  esac
fi

# ── Ergebnis ─────────────────────────────────────────────────────────────────
zusatz=""
if [ "$ANZAHL_WARNUNG" -gt 0 ] || [ "$ANZAHL_HINWEIS" -gt 0 ]; then
  zusatz=" ($ANZAHL_WARNUNG $(t "Warnung(en)" "warning(s)"), $ANZAHL_HINWEIS $(t "Hinweis(e)" "note(s)"))"
fi
if [ "$ANZAHL_FEHLT" -gt 0 ]; then
  echo "$(t "Ergebnis: nicht bereit" "Result: not ready"), $ANZAHL_FEHLT $(t "Pflichtprüfung(en) fehlen" "required check(s) missing")$zusatz"
  exit 1
fi
echo "$(t "Ergebnis: bereit" "Result: ready")$zusatz"
exit 0
