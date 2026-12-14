# Verwaltete Datei: nicht verändern (sonst PF-108). Eigene Ergänzungen in AGENTS.local.md beschreiben.
# Befehle für den Alltag: make doctor | dev | start | test | lint | docker | deploy | deploy-local
# Wartung: make lock | sdk-update | browser
# Selbsttests des Golden Master (Plattform-Team): make check | check-skills | check-starter | check-seiten

# Trennzeichen wie das Betriebssystem: Python unter Windows erwartet ";" (OS=Windows_NT, z. B. in Git Bash; HKA-149),
# sonst ":". Im DevContainer und in WSL ist OS nicht gesetzt.
export PYTHONPATH := .$(if $(filter Windows_NT,$(OS)),;,:)src
# Gebaute SDK-Kopie aus dem Portal-Repository (dort: make sdk-release)
SDK_DIST ?= ../portal/sdk/dist/python/platform_sdk

.PHONY: doctor dev start test lint docker deploy deploy-local lock sdk-update browser check check-skills check-starter check-seiten

dev:     ## App mit Test-Anmeldung starten (http://localhost:8080)
	PORTAL_DEV=1 uv run uvicorn app.main:app --reload --app-dir src --host 0.0.0.0 --port 8080

start:   ## App wie im Betrieb starten
	uv run uvicorn app.main:app --app-dir src --host 0.0.0.0 --port 8080

test:    ## automatische Tests
	uv run pytest -q

lint:    ## Regeln prüfen (Ruff, Formatierung, Portal-Bibliothek)
	uv run ruff check src tests
	uv run ruff format --check src tests
	uv run python -m platform_sdk.verify_tree

docker:  ## Container bauen: <slug>:test-JJJJMMTT-HHMM, Produktiv-Build: make docker STUFE=prod (tools/build-image.sh)
	bash tools/build-image.sh

deploy:  ## App auf die Test-VM bringen: make deploy VM=<host> (tools/deploy.sh)
	bash tools/deploy.sh

deploy-local: ## App in den lokalen Stack bringen (Gateway-Repository: make server-up), dann http://localhost:18080/apps/<slug>/
	ZIEL=lokal bash tools/deploy.sh

doctor:  ## Eigenen Rechner prüfen: bash, make, Docker, Erweiterung Dev Containers, Speicher (tools/doctor.sh, auch ohne make)
	@bash tools/doctor.sh

lock:    ## Abhängigkeiten neu festschreiben (uv.lock)
	uv lock --upgrade

sdk-update: ## Portal-Bibliothek (platform_sdk/) durch die freigegebene Kopie ersetzen
	@test -f $(SDK_DIST)/SHA256 || { echo "Keine SDK-Kopie in $(SDK_DIST). Im Portal-Repository: make sdk-release"; exit 1; }
	rsync -a --delete --exclude __pycache__ $(SDK_DIST)/ platform_sdk/
	uv run python -m platform_sdk.verify_tree
	@echo "platform_sdk/ ist jetzt Version $$(cat platform_sdk/VERSION)."

# BROWSER_FLAGS=--with-deps installiert zusätzlich die Systembibliotheken (Pipeline, Dev Container; braucht sudo)
BROWSER_FLAGS ?=
browser: ## Chromium für die Seitenprüfung laden (einmal je Rechner, etwa 280 MB)
	uv run playwright install $(BROWSER_FLAGS) --only-shell chromium

# Läuft auch nach einem Fehler weiter, damit der Prüfnachweis (Vorlage B, Checkliste Code-Review) immer entsteht.
check: ## alle Selbsttests, make lint und make test; schreibt build/pruefberichte/pruefnachweis-aktuell.md
	@status=0; \
	$(MAKE) --no-print-directory check-skills || status=1; \
	$(MAKE) --no-print-directory check-starter || status=1; \
	$(MAKE) --no-print-directory check-seiten || status=1; \
	uv run python tools/tests/pruefnachweis.py || status=1; \
	exit $$status

check-skills: ## Skills in .agents/skills prüfen (Form, Regeln, Beispiele, Verweise)
	uv run pytest -q -p no:cacheprovider --junitxml=build/pruefberichte/skills.xml tools/tests/skills

check-starter: ## Starter prüfen (Aufbau, Manifest, Container-Regeln, Anmeldung); mit Container: CHECK_DOCKER=1
	uv run pytest -q -p no:cacheprovider --junitxml=build/pruefberichte/starter.xml tools/tests/starter
	uv run ruff check tools

check-seiten: ## Seiten im Browser prüfen: axe-core und Regeln der HKA (HKA-81); vorher einmal make browser
	uv run pytest -q -p no:cacheprovider --junitxml=build/pruefberichte/seiten.xml tools/tests/seiten
