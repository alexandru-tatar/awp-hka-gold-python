#!/usr/bin/env bash
# Secrets schon beim Commit blockieren (HKA-63). Verwaltete Datei: in beiden Golden Mastern gleich.
#
# Aufruf:  bash tools/commit-schutz.sh     (macht der DevContainer beim Erstellen über postCreateCommand)
#
# Ergebnis: Gitleaks und pre-commit liegen in ~/.local/bin, der Git-Hook pre-commit ist eingerichtet.
#           Danach prüft jeder Commit die vorgemerkten Änderungen mit Gitleaks (.pre-commit-config.yaml).
#           Findet Gitleaks ein Secret, bricht der Commit ab und nichts landet im Repository.
#
# Versionen: Gitleaks wie in .github/workflows/pruefung.yml (GITLEAKS_VERSION). Beide Downloads werden über
#            SHA256 geprüft; stimmt eine Prüfsumme nicht, bricht das Skript ab und installiert nichts.
#            Neue Version: Version und Prüfsummen hier und in der Pipeline ändern.
#
# Umgebungsvariablen:
#   PORTAL_LANG   Sprache der Meldungen: de oder en   (Standard: nach LC_ALL, LC_MESSAGES, LANG, sonst de; HKA-101)
#   ZIEL          Ordner für die Programme             (Standard: ~/.local/bin)
#
# Voraussetzung: Linux (x86_64 oder aarch64), curl, tar, sha256sum, python3 und ein Git-Repository.

set -euo pipefail

GITLEAKS_VERSION="8.30.1"
GITLEAKS_SHA256_X64="551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"
GITLEAKS_SHA256_ARM64="e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080"
PRE_COMMIT_VERSION="4.7.0"
PRE_COMMIT_SHA256="393488513aed286d7a5a978a1fe79b2f5a8802927242a2d241ff10c1a8e8c885"
ZIEL=${ZIEL:-"$HOME/.local/bin"}

# Sprache der Meldungen (HKA-101): PORTAL_LANG=de|en, sonst die erste gesetzte Variable aus LC_ALL, LC_MESSAGES, LANG
# ("en…" = Englisch), sonst Deutsch. t "deutscher Text" "English text" gibt den Text der Sprache aus.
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

fehler() { echo "commit-schutz: $1" >&2; exit 1; }

# Lädt $1 nach $2 und prüft die SHA256-Prüfsumme $3.
laden() {
  curl --fail --silent --show-error --location --output "$2" "$1"
  echo "$3  $2" | sha256sum --check --status \
    || fehler "$(t "Prüfsumme stimmt nicht: $1" "Checksum mismatch: $1")"
}

case "$(uname -m)" in
  x86_64|amd64) arch=x64; summe=$GITLEAKS_SHA256_X64 ;;
  aarch64|arm64) arch=arm64; summe=$GITLEAKS_SHA256_ARM64 ;;
  *) fehler "$(t "Nicht unterstützte Plattform: $(uname -m)" "Unsupported platform: $(uname -m)")" ;;
esac
command -v python3 >/dev/null || fehler "$(t "python3 fehlt, pre-commit braucht es." "python3 is missing; pre-commit needs it.")"
git rev-parse --git-dir >/dev/null 2>&1 \
  || fehler "$(t "Kein Git-Repository: Bitte im Projektordner ausführen." "Not a Git repository: run this in the project folder.")"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$ZIEL"

archiv="gitleaks_${GITLEAKS_VERSION}_linux_${arch}.tar.gz"
laden "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/${archiv}" "$tmp/$archiv" "$summe"
tar -xzf "$tmp/$archiv" -C "$tmp" gitleaks
install -m 0755 "$tmp/gitleaks" "$ZIEL/gitleaks"

pyz="pre-commit-${PRE_COMMIT_VERSION}.pyz"
laden "https://github.com/pre-commit/pre-commit/releases/download/v${PRE_COMMIT_VERSION}/${pyz}" "$tmp/$pyz" \
  "$PRE_COMMIT_SHA256"
install -m 0755 "$tmp/$pyz" "$ZIEL/pre-commit"

"$ZIEL/pre-commit" install --hook-type pre-commit >/dev/null
echo "$(t "Commit-Schutz eingerichtet: Gitleaks $GITLEAKS_VERSION prüft jeden Commit." \
  "Commit protection set up: Gitleaks $GITLEAKS_VERSION checks every commit.")"
