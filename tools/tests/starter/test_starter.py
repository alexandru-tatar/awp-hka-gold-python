"""Selbsttests des Golden Master (Python-Starter).

Prüft, dass der Starter die Vorgaben der Plattform erfüllt: Aufbau, Manifest, Abhängigkeiten,
Ruff-Verbote, Container, Image-Tag und Deploy, Gerüst der App, Anmeldung auf jeder Route,
unveränderte Portal-Bibliothek und Gleichlauf mit dem JavaScript-Golden-Master. Die Tests bleiben grün,
wenn eine Person ihre App im Starter baut, solange sie sich an die Regeln hält.

Aufruf: make check-starter            (ohne Container)
        CHECK_DOCKER=1 make check-starter   (baut und startet zusätzlich den Container)
"""

from __future__ import annotations

import ast
import json
import os
import re
import secrets
import shutil
import string
import subprocess
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from common import JS_ROOT, ROOT, banned_modules, make_targets, manifest_errors, pruefung, pyproject
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from starlette.routing import Mount

SRC = ROOT / "src" / "app"
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")
PY_FILES = sorted(SRC.rglob("*.py"))
TEMPLATES = sorted((SRC / "templates").rglob("*.html"))
CSS_FILES = sorted((SRC / "static").rglob("*.css"))


def python_minor() -> str:
    return re.search(r">=\s*(3\.\d+)", pyproject()["project"]["requires-python"]).group(1)


# ── Aufbau ───────────────────────────────────────────────────────────────────

MANAGED = [
    "Makefile",
    "Dockerfile",
    ".dockerignore",
    ".gitignore",
    "pyproject.toml",
    "uv.lock",
    "manifest.json",
    "README.md",
    ".agents/skills/README.md",
    "AGENTS.md",
    "CLAUDE.md",
    ".pre-commit-config.yaml",
    "tools/commit-schutz.sh",
    "platform_sdk/VERSION",
    "platform_sdk/SHA256",
    "platform_sdk/__init__.py",
    "src/app/__init__.py",
    "src/app/main.py",
    "src/app/views.py",
    "src/app/db.py",
    "src/app/static/app.css",
    "src/app/templates/page.html",
    "tests/conftest.py",
    "tests/test_app.py",
    "tests/test_db.py",
]


@pruefung("Aufbau", "Pflichtdateien vorhanden")
@pytest.mark.parametrize("path", MANAGED)
def test_datei_vorhanden(path):
    assert (ROOT / path).is_file()


# Verweisdateien für einzelne KI-Werkzeuge (docs/ki-werkzeuge.md): enthalten nur den Verweis auf AGENTS.md
POINTERS = ["CLAUDE.md"]


@pruefung("Aufbau", "AGENTS.md führt zu den Skills und zu make check")
def test_agents_md_nennt_skills_und_pruefung():
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    needles = (".agents/skills/README.md", ".agents/skills/*/SKILL.md", "AGENTS.local.md", "DATA_DIR", "make check")
    for needle in needles:
        assert needle in text, f"AGENTS.md nennt {needle} nicht"


@pruefung("Aufbau", "Verweisdateien für KI-Werkzeuge enthalten nur den Verweis auf AGENTS.md")
@pytest.mark.parametrize("path", POINTERS)
def test_verweisdatei_ohne_eigene_regeln(path):
    text = re.sub(r"<!--.*?-->", "", (ROOT / path).read_text(encoding="utf-8"), flags=re.S)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    nur_verweis = len(lines) == 1 and "AGENTS.md" in lines[0] and len(lines[0]) <= 200
    assert nur_verweis, f"{path}: mehr als der Verweis auf AGENTS.md"


WORKFLOW = ROOT / ".github" / "workflows" / "pruefung.yml"


@pruefung("Aufbau", "Pipeline: Prüfnachweis als ein Kommentar im Pull Request, nur nötige Rechte (P4)")
def test_pipeline_kommentar_mit_wenig_rechten():
    text = WORKFLOW.read_text(encoding="utf-8")
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert "pull_request_target" not in code, "pull_request_target ist nicht erlaubt"
    rechte = re.findall(r"^( *)permissions:\n((?:\1  \S.*\n)+)", text, re.M)
    blocks = [(len(indent), sorted(line.strip() for line in body.splitlines())) for indent, body in rechte]
    assert blocks == [(0, ["contents: read"]), (4, ["contents: read", "pull-requests: write"])], blocks
    assert re.search(r"^  kommentar:\n(?:    .*\n)*?    needs: check\n", text, re.M), "Job kommentar nach check fehlt"
    assert "<!-- pruefnachweis -->" in text and "-X PATCH" in text, "Kommentar wird nicht ersetzt"


@pruefung("Aufbau", "Befehle dev, start, test, lint, docker, lock, sdk-update")
def test_make_befehle():
    assert {"dev", "start", "test", "lint", "docker", "lock", "sdk-update"} <= make_targets()


@pruefung("Aufbau", "Seitenprüfung: make browser, make check-seiten, Teil von make check")
def test_make_seitenpruefung():
    assert {"browser", "check-seiten"} <= make_targets()
    check = re.search(r"^check:.*?(?=^\S)", (ROOT / "Makefile").read_text(encoding="utf-8"), re.M | re.S)
    assert check and "check-seiten" in check.group(0), "make check ruft check-seiten nicht auf"


@pruefung("Aufbau", "Keine .env-Datei im Repository", "R-SEC-1")
def test_keine_env_datei_im_repository():
    assert not list(ROOT.glob(".env*"))


# ── Manifest ─────────────────────────────────────────────────────────────────


@pruefung("Manifest", "manifest.json entspricht dem Schema", "R-PORT-4")
def test_manifest_gueltig():
    assert manifest_errors(json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))) == []


@pruefung("Manifest", "Schnittstellen-Rechte passen genau zum Code", "R-SCHN-5")
def test_manifest_adapter_rechte_passen_zum_code():
    """R-SCHN-5: genau die Rechte, die der Code über portal.adapters.<system> nutzt."""
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    declared = {a.split(":")[0] for a in manifest.get("adapters", [])}
    used = set()
    for file in PY_FILES:
        used |= set(re.findall(r"portal\.adapters\.([a-z]+)\.", file.read_text(encoding="utf-8")))
    assert declared == used


# ── Abhängigkeiten und Ruff ──────────────────────────────────────────────────


@pruefung("Abhängigkeiten und Lint", "Python 3.14 in pyproject.toml und Ruff")
def test_python_version():
    assert python_minor() == "3.14"
    assert pyproject()["tool"]["ruff"]["target-version"] == "py314"


@pruefung("Abhängigkeiten und Lint", "Keine verbotenen Abhängigkeiten", "R-SCHN-1", "R-PORT-1", "R-DES-2")
def test_keine_verbotenen_abhaengigkeiten():
    forbidden = {"requests", "aiohttp", "passlib", "bcrypt", "authlib", "python-jose", "itsdangerous", "fastapi-login"}
    names = {re.split(r"[\[<>=~ ]", d)[0].lower() for d in pyproject()["project"]["dependencies"]}
    assert not names & forbidden
    assert not names & {"bootstrap", "tailwindcss"}


@pruefung("Abhängigkeiten und Lint", "Testwerkzeuge nur in der dev-Gruppe")
def test_testwerkzeuge_nur_in_dev():
    names = {re.split(r"[\[<>=~ ]", d)[0].lower() for d in pyproject()["project"]["dependencies"]}
    assert not names & {"pytest", "ruff", "httpx2", "playwright"}


@pruefung(
    "Abhängigkeiten und Lint", "Ruff-Verbote vollständig, keine Ausnahmen für src/", "R-SCHN-1", "R-PORT-1", "R-PORT-6"
)
def test_ruff_verbote():
    required = {
        "requests", "httpx", "aiohttp", "urllib3", "urllib.request", "http.client", "socket",
        "jwt", "jose", "authlib", "passlib", "bcrypt", "itsdangerous",
        "fastapi_login", "fastapi_users", "starlette.middleware.sessions", "markupsafe.Markup",
    }  # fmt: skip
    assert required <= banned_modules()
    ruff = pyproject()["tool"]["ruff"]
    assert {"S", "TID", "B"} <= set(ruff["lint"]["select"])
    assert "platform_sdk" in ruff.get("extend-exclude", [])
    ignores = ruff["lint"].get("per-file-ignores", {})
    assert not any(k.startswith("src") for k in ignores), "Ausnahmen für src/ sind nicht erlaubt"


@pruefung("Abhängigkeiten und Lint", "uv.lock passt zu pyproject.toml")
@pytest.mark.skipif(shutil.which("uv") is None, reason="uv fehlt")
def test_lock_aktuell():
    result = subprocess.run(["uv", "lock", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pruefung("Abhängigkeiten und Lint", "Ruff meldet eingespielten verbotenen Import", "R-SCHN-1")
@pytest.mark.skipif(shutil.which("uv") is None, reason="uv fehlt")
def test_ruff_meldet_verbotenen_import(tmp_path):
    """Kanarienvogel (07 ST6): ein verbotener Import in src/ muss gemeldet werden."""
    canary = SRC / "_canary_check.py"
    canary.write_text("import requests\n\nrequests.get\n", encoding="utf-8")
    try:
        result = subprocess.run(
            ["uv", "run", "ruff", "check", "--no-cache", str(canary)], cwd=ROOT, capture_output=True, text=True
        )
    finally:
        canary.unlink()
    assert result.returncode != 0 and "TID251" in result.stdout


# ── Container ────────────────────────────────────────────────────────────────


@pruefung("Container", "Python-Version im Dockerfile wie in pyproject.toml")
def test_dockerfile_python_version_wie_pyproject():
    assert f"ARG PYTHON_MAIN_VERSION={python_minor()}" in DOCKERFILE


@pruefung("Container", "Betriebsregeln: UID 10001, HEALTHCHECK, /data (PF-113)", "R-PORT-5")
def test_dockerfile_betriebsregeln():
    """PF-113: kein root, Gesundheitstest, Schreibrechte nur in /tmp und /data."""
    assert re.search(r"^USER 10001:10001$", DOCKERFILE, re.M)
    assert "HEALTHCHECK" in DOCKERFILE and "platform_sdk.healthcheck" in DOCKERFILE
    assert "DATA_DIR=/data" in DOCKERFILE and "chown 10001:10001 /data" in DOCKERFILE
    assert "EXPOSE 8080" in DOCKERFILE
    assert "app.main:app" in DOCKERFILE


@pruefung("Container", "Container enthält nur .venv, SDK, src, Manifest")
def test_dockerfile_kopiert_nur_das_noetige():
    copies = re.findall(r"^COPY (?:--from=\S+ )?(\S+)", DOCKERFILE, re.M)
    assert set(copies) == {"/app/.venv", "platform_sdk", "src", "manifest.json"}


# Zeitzone (HKA-66): ENV TZ in der letzten Stufe gilt für jeden Start des Images. Ohne Zeitzonendaten (tzdata) fiele
# der Container trotz TZ still auf UTC zurück, darum prüft das Dockerfile beim Bauen, ob sie da sind.
ZEITZONE = "Europe/Berlin"
ZEITZONE_DATEN = f"RUN test -f /usr/share/zoneinfo/{ZEITZONE}"


def zeitzone_fehler(dockerfile: str) -> list[str]:
    """Was an der Zeitzone im Dockerfile fehlt, als Meldungen (leer = in Ordnung)."""
    text = re.sub(r"\\\n", " ", dockerfile)  # Fortsetzungszeilen zusammenfügen
    letzte_stufe = text[[m.start() for m in re.finditer(r"^FROM\s", text, re.M)][-1] :]
    tz = None
    for anweisung in re.findall(r"^ENV\s+(.*)$", letzte_stufe, re.M):
        for name, wert in re.findall(r"""(\w+)=("[^"]*"|'[^']*'|\S+)""", anweisung):
            if name == "TZ":
                tz = wert.strip("\"'")
    fehler = []
    if tz is None:
        fehler.append(f"Dockerfile: ENV TZ={ZEITZONE} fehlt in der letzten Stufe. Der Container liefe in UTC.")
    elif tz != ZEITZONE:
        fehler.append(f"Dockerfile: TZ={tz} statt TZ={ZEITZONE} in der letzten Stufe.")
    if not re.search(rf"^{re.escape(ZEITZONE_DATEN)}\s", letzte_stufe, re.M):
        fehler.append(f"Dockerfile: Prüfung der Zeitzonendaten ({ZEITZONE_DATEN}) fehlt in der letzten Stufe.")
    return fehler


@pruefung("Container", "Zeitzone Europe/Berlin: ENV TZ und Zeitzonendaten im Image (HKA-66, AK1)")
def test_dockerfile_zeitzone():
    fehler = zeitzone_fehler(DOCKERFILE)
    assert not fehler, "\n".join(fehler)


OHNE_ZEITZONE = {
    "ohne-tz": (lambda d: d.replace("ENV TZ=Europe/Berlin\n", ""), "fehlt in der letzten Stufe"),
    "tz-utc": (lambda d: d.replace("ENV TZ=Europe/Berlin\n", "ENV TZ=UTC\n"), "TZ=UTC statt"),
    "tz-nur-im-builder": (
        lambda d: d.replace("ENV TZ=Europe/Berlin\n", "").replace(
            " AS builder\n", " AS builder\nENV TZ=Europe/Berlin\n"
        ),
        "fehlt in der letzten Stufe",
    ),
    "tz-spaeter-ueberschrieben": (lambda d: d + "ENV TZ=Etc/UTC\n", "TZ=Etc/UTC statt"),
    "ohne-zeitzonendaten": (lambda d: d.replace(ZEITZONE_DATEN, "RUN true"), "Prüfung der Zeitzonendaten"),
}


@pruefung("Container", "Negativfall: Start ohne Zeitzone Europe/Berlin wird mit Meldung abgelehnt (HKA-66, AK3)")
@pytest.mark.parametrize("fall", OHNE_ZEITZONE)
def test_dockerfile_ohne_zeitzone_wird_abgelehnt(fall):
    aendern, meldung = OHNE_ZEITZONE[fall]
    geaendert = aendern(DOCKERFILE)
    assert geaendert != DOCKERFILE, "Der Negativfall ändert das Dockerfile nicht"
    fehler = zeitzone_fehler(geaendert)
    assert any(meldung in f for f in fehler), fehler


@pruefung("Container", "Kein Entwicklungsmodus im Betrieb (PF-107)")
def test_kein_entwicklungsmodus_im_betrieb():
    """PF-107: PORTAL_DEV nur im Makefile (make dev), nie in Dateien, die in den Betrieb gehen."""
    for path in [ROOT / "Dockerfile", ROOT / "manifest.json", *PY_FILES, *TEMPLATES]:
        assert "PORTAL_DEV" not in path.read_text(encoding="utf-8"), path


@pruefung("Container", ".dockerignore schließt .env, .git, Tests, lokale Daten aus", "R-SEC-1")
def test_dockerignore():
    ignored = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
    assert {".env", ".git", ".venv", "tests", ".agents", "data"} <= set(ignored)


@pruefung("Container", ".gitignore schließt .env und lokale Daten aus", "R-SEC-1")
def test_gitignore():
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").split()
    assert {".env", ".venv/", "data/"} <= set(ignored)


# ── Gerüst der App ───────────────────────────────────────────────────────────


def main_calls() -> list[str]:
    tree = ast.parse((SRC / "main.py").read_text(encoding="utf-8"))
    return [ast.unparse(node.value) for node in tree.body if isinstance(node, ast.Expr | ast.Assign)]


@pruefung("Gerüst der App", "FastAPI ohne /docs, /redoc, /openapi.json", "R-PORT-2")
def test_main_ohne_api_doku():
    assert any(c == "FastAPI(docs_url=None, redoc_url=None, openapi_url=None)" for c in main_calls())


@pruefung("Gerüst der App", "portal.install(app) vor allen Routen", "R-PORT-1", "R-PORT-2")
def test_install_vor_allen_routen():
    calls = main_calls()
    install = next(i for i, c in enumerate(calls) if c == "portal.install(app)")
    routes = [
        i for i, c in enumerate(calls) if c.startswith(("app.include_router", "app.mount", "app.get", "app.post"))
    ]
    assert routes and install < min(routes)


@pruefung("Gerüst der App", "Routen nur am Router aus portal.router()", "R-PORT-3")
def test_keine_routen_direkt_an_app():
    for file in PY_FILES:
        assert not re.search(r"@app\.(get|post|put|patch|delete|api_route)\(", file.read_text(encoding="utf-8")), file


@pruefung("Gerüst der App", "Keine Cookies im Code", "R-PORT-6")
def test_keine_cookies_im_code():
    """R-PORT-6."""
    for file in PY_FILES:
        text = file.read_text(encoding="utf-8")
        assert "set_cookie" not in text and ".cookies" not in text and "SessionMiddleware" not in text, file


@pruefung("Gerüst der App", "Kein HTML in Python-Code", "R-DES-4")
def test_kein_html_im_python_code():
    for file in PY_FILES:
        text = file.read_text(encoding="utf-8")
        assert not re.search(r"""f["']\s*<[a-zA-Z]""", text), f"{file}: HTML nur in Vorlagen"


@pruefung("Gerüst der App", "Datenbank: MIGRATIONS als Tupel, user_version, WAL, Wartezeit, Fremdschlüssel", "R-PORT-8")
def test_datenbank_mit_migrationen():
    text = (SRC / "db.py").read_text(encoding="utf-8")
    tree = ast.parse(text)
    values = [
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign | ast.AnnAssign)
        and any(
            isinstance(t, ast.Name) and t.id == "MIGRATIONS"
            for t in (node.targets if isinstance(node, ast.Assign) else [node.target])
        )
    ]
    assert len(values) == 1 and isinstance(values[0], ast.Tuple), "R-PORT-8: MIGRATIONS ist kein Tupel in db.py"
    functions = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
    assert {"connect", "migrate"} <= functions, "R-PORT-8: connect() oder migrate() fehlt in db.py"
    for pragma in ("user_version", "journal_mode = WAL", "busy_timeout = 5000", "foreign_keys = ON"):
        assert f"PRAGMA {pragma}" in text, f"R-PORT-8: PRAGMA {pragma} fehlt in db.py"


@pruefung("Gerüst der App", "Geheimnisse nur aus APP_SECRET_…, ohne Ersatzwert", "R-SEC-1", "R-SEC-2")
def test_geheimnisse_nur_aus_der_umgebung():
    """R-SEC-2: os.environ["APP_SECRET_…"] ohne Ersatzwert."""
    for file in PY_FILES:
        text = file.read_text(encoding="utf-8")
        assert not re.search(r"(getenv|environ\.get)\(\s*[\"']APP_SECRET_[A-Z0-9_]+[\"']\s*,", text), file


# ── Vorlagen und CSS ─────────────────────────────────────────────────────────


@pruefung(
    "Vorlagen und CSS",
    "Vorlagen: kein Rahmen, kein Menü, keine „/“-Links, alt",
    "R-DES-3",
    "R-DES-4",
    "R-UI-1",
    "R-PORT-3",
    "R-A11Y-2",
    "R-A11Y-7",
)
@pytest.mark.parametrize("path", TEMPLATES, ids=lambda p: p.name)
def test_vorlage(path):
    html = path.read_text(encoding="utf-8")
    assert not re.search(r"<(html|head|body)\b", html, re.I), (
        "R-DES-4: eigener Seitenrahmen (<html>, <head>, <body>) in der Vorlage"
    )
    assert not re.search(r"<nav\b", html, re.I), "R-UI-1: eigenes Menü (<nav>) in der Vorlage"
    assert not re.search(r'(href|src|action)="/', html), "R-PORT-3: Adresse beginnt mit „/“ statt portal.url()"
    assert not re.search(r'(href|src)="(https?:)?//', html), "R-DES-3: externe Adresse in der Vorlage"
    assert "|safe" not in html.replace(" ", ""), "R-DES-4: |safe schaltet den Schutz der Vorlage ab"
    assert "outline: none" not in html and "onclick" not in html, "R-A11Y-2: outline: none oder onclick in der Vorlage"
    assert not re.search(r"<img(?![^>]*\balt=)", html), "R-A11Y-7: Bild ohne Alternativtext (alt)"


@pruefung("Vorlagen und CSS", "Jinja2 mit autoescape, kein autoescape-Aus in Vorlagen", "R-DES-4")
def test_jinja2_autoescape():
    from app.views import templates

    # Starlette nutzt select_autoescape(): an für .html, .htm, .xml. Darum je Vorlage prüfen.
    autoescape = templates.env.autoescape
    for file in [f for f in (SRC / "templates").rglob("*") if f.is_file()]:
        name = file.relative_to(SRC / "templates").as_posix()
        on = autoescape(name) if callable(autoescape) else autoescape
        assert on is True, f"R-DES-4: autoescape ist für {name} nicht eingeschaltet"
        text = file.read_text(encoding="utf-8")
        assert not re.search(r"\{%-?\s*autoescape\s+false", text), f"R-DES-4: autoescape aus in {file}"


@pruefung(
    "Vorlagen und CSS",
    "CSS nur mit Variablen, ohne externe Quellen",
    "R-DES-1",
    "R-DES-3",
    "R-A11Y-2",
)
@pytest.mark.parametrize("path", CSS_FILES, ids=lambda p: p.name)
def test_css_nur_variablen(path):
    css = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|\b(rgb|rgba|hsl|hsla)\(", css), (
        "R-DES-1: Farbwert (#…, rgb(…), hsl(…)) im eigenen CSS"
    )
    assert not re.search(r"@import|url\(\s*[\"']?(https?:)?//", css), "R-DES-3: externe Quelle oder @import im CSS"
    assert not re.search(r"outline\s*:\s*(none|0)", css), "R-A11Y-2: Fokus-Rahmen im CSS abgeschaltet"


# ── Laufende App ─────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def app():
    from app.main import app

    return app


def all_routes(routes) -> list:
    """Routen flach, auch aus eingebundenen Routern (FastAPI: _IncludedRouter)."""
    flat = []
    for route in routes:
        inner = getattr(route, "original_router", None)
        flat += all_routes(inner.routes) if inner is not None else [route]
    return flat


def get_paths(app) -> list[str]:
    paths = []
    for route in all_routes(app.routes):
        if isinstance(route, APIRoute) and route.path != "/healthz" and "{" not in route.path:
            paths.append(route.path)
        elif isinstance(route, Mount) and not route.path.startswith("/__dev"):
            paths.append(route.path + "/app.css")
    return paths


@pruefung("Laufende App", "/healthz antwortet ohne Anmeldung", "R-PORT-5")
def test_healthz_ohne_anmeldung(app):
    assert TestClient(app).get("/healthz").status_code == 200


@pruefung("Laufende App", "Jede Route antwortet ohne Anmeldung mit 401", "R-PORT-2", "R-PORT-6")
def test_jede_route_verlangt_anmeldung(app):
    """R-PORT-2, wie die Konformitätsprüfung (PF-110): ohne Assertion immer 401."""
    client = TestClient(app)
    paths = get_paths(app)
    assert "/" in paths and "/static/app.css" in paths
    for path in paths:
        for method in ("GET", "POST"):
            response = client.request(method, path)
            assert response.status_code == 401, f"{method} {path}"
            assert "set-cookie" not in response.headers


@pruefung("Laufende App", "Keine API-Dokumentation erreichbar", "R-PORT-2")
def test_keine_api_doku_erreichbar(app):
    paths = {getattr(r, "path", None) for r in all_routes(app.routes)}
    assert not paths & {"/docs", "/redoc", "/openapi.json"}


@pruefung("Laufende App", "Test-Anmeldung ist im Betrieb nicht erreichbar", "R-PORT-2")
def test_test_anmeldung_nicht_erreichbar(app):
    assert TestClient(app).get("/__dev/login").status_code == 401


# ── Portal-Bibliothek ────────────────────────────────────────────────────────


@pruefung("Portal-Bibliothek", "platform_sdk/ unverändert (PF-103)", "R-PORT-5")
def test_portal_bibliothek_unveraendert():
    """PF-103."""
    result = subprocess.run(
        ["python", "-m", "platform_sdk.verify_tree"], cwd=ROOT, capture_output=True, text=True, env=os.environ
    )
    assert result.returncode == 0, result.stderr


@pruefung("Portal-Bibliothek", "platform_sdk/ wie in sdk-releases.json freigegeben", "R-PORT-5")
def test_portal_bibliothek_wie_freigegeben():
    releases = ROOT.parent / "portal" / "sdk" / "sdk-releases.json"
    if not releases.is_file():
        pytest.skip("Portal-Repository liegt nicht neben diesem Repository")
    version = (ROOT / "platform_sdk" / "VERSION").read_text(encoding="utf-8").strip()
    expected = json.loads(releases.read_text(encoding="utf-8"))[version]["python"]
    assert (ROOT / "platform_sdk" / "SHA256").read_text(encoding="utf-8").strip() == expected


# ── Container (nur mit CHECK_DOCKER=1) ───────────────────────────────────────

docker = pytest.mark.skipif(
    os.environ.get("CHECK_DOCKER") != "1" or shutil.which("docker") is None, reason="CHECK_DOCKER=1 setzen"
)


@pruefung(
    "Container im Betrieb",
    "Container: schreibgeschützt, UID 10001, gesund, 401, date +%Z ist CET oder CEST (HKA-66, AK1)",
    "R-PORT-2",
    "R-PORT-5",
)
@docker
def test_container():
    """ST4: läuft als 10001, schreibgeschützt, ohne Rechte, in Europe/Berlin, und wird gesund."""
    image, name = "hka/portal-app:selftest", f"gold-py-selftest-{os.getpid()}"
    subprocess.run(["docker", "build", "--quiet", "--tag", image, "."], cwd=ROOT, check=True, capture_output=True)
    subprocess.run(
        ["docker", "run", "--detach", "--rm", "--name", name, "--read-only", "--cap-drop=ALL",
         "--tmpfs", "/tmp", "--publish", "127.0.0.1::8080", image],
        check=True, capture_output=True,
    )  # fmt: skip
    try:
        port = subprocess.run(["docker", "port", name, "8080"], check=True, capture_output=True, text=True)
        url = "http://" + port.stdout.split()[0]
        status = ""
        for _ in range(30):
            status = subprocess.run(
                ["docker", "inspect", "--format", "{{.State.Health.Status}}", name], capture_output=True, text=True
            ).stdout.strip()
            if status in ("healthy", "unhealthy"):
                break
            time.sleep(1)
        assert status == "healthy"
        user = subprocess.run(["docker", "exec", name, "id", "-u"], capture_output=True, text=True).stdout.strip()
        assert user == "10001"
        zone = subprocess.run(["docker", "exec", name, "date", "+%Z"], capture_output=True, text=True).stdout.strip()
        assert zone in ("CET", "CEST"), f"date +%Z im Container: {zone or 'keine Ausgabe'} statt CET oder CEST (HKA-66)"
        with urllib.request.urlopen(url + "/healthz", timeout=2) as response:
            assert response.status == 200
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(url + "/", timeout=2)
        assert exc.value.code == 401
    finally:
        subprocess.run(["docker", "stop", name], capture_output=True)


# ── Image und Deploy (HKA-65) ────────────────────────────────────────────────
# tools/build-image.sh und tools/deploy.sh laufen gegen Platzhalter für docker, ssh und scp. Die Platzhalter merken
# sich vergebene Tags und schreiben jeden Aufruf mit; es wird nichts gebaut und nichts übertragen.
# Mit CHECK_DOCKER=1 kommt ein echter Build dazu.

bash_und_make = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("make") is None, reason="bash und make fehlen"
)
SLUG = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))["slug"]
DIGEST = "sha256:" + "0" * 64

PLATZHALTER = {
    "docker": r"""#!/usr/bin/env bash
echo "docker $*" >> "$FAKE_LOG"
case "$1" in
  build)
    while [ $# -gt 0 ]; do
      if [ "$1" = --iidfile ]; then echo "sha256:platzhalter$(wc -l < "$FAKE_LOG" | tr -d ' ')" > "$2"; fi
      shift
    done ;;
  image) grep -qxF "$3" "$FAKE_TAGS"; exit $? ;;
  tag) echo "$3" >> "$FAKE_TAGS" ;;
  save) echo "TAR" ;;
  compose) case " $* " in *" config "*) echo '{"services": {"app": {}}}' ;; esac ;;
esac
""",
    # Das Skript, das deploy.sh mit "ssh -t … bash -c <skript>" auf der VM ausführt, landet in $FAKE_REMOTE.
    "ssh": r"""#!/usr/bin/env bash
echo "ssh $*" >> "$FAKE_LOG"
for last; do :; done
case "$last" in
  "bash -c "*) eval "set -- $last"; printf '%s\n' "$3" > "$FAKE_REMOTE" ;;
esac
""",
    "scp": """#!/usr/bin/env bash
echo "scp $*" >> "$FAKE_LOG"
""",
}  # fmt: skip


class Platzhalter:
    """Umgebung mit Platzhaltern für docker, ssh und scp. Aufrufe in .log, vergebene Tags in .tags."""

    FREMD = {"STUFE", "BAUZEIT", "IMAGE", "ZIEL", "VM", "VM_USER", "OWNER_REPO", "MAKEFLAGS", "MAKELEVEL", "MFLAGS"}

    def __init__(self, tmp_path: Path):
        bindir = tmp_path / "bin"
        bindir.mkdir()
        for name, text in PLATZHALTER.items():
            (bindir / name).write_text(text, encoding="utf-8")
            (bindir / name).chmod(0o755)
        self.log, self.tags, self.remote = tmp_path / "aufrufe.log", tmp_path / "tags", tmp_path / "remote.sh"
        for path in (self.log, self.tags, self.remote):
            path.write_text("", encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if k not in self.FREMD} | {
            "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
            "FAKE_LOG": str(self.log),
            "FAKE_TAGS": str(self.tags),
            "FAKE_REMOTE": str(self.remote),
        }

    def run(self, *args: str, cwd: Path = ROOT, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run(list(args), cwd=cwd, env=self.env | env, capture_output=True, text=True, timeout=60)

    def aufrufe(self, befehl: str) -> list[str]:
        return [z for z in self.log.read_text(encoding="utf-8").splitlines() if z.startswith(f"{befehl} ")]


@pytest.fixture
def platzhalter(tmp_path):
    return Platzhalter(tmp_path)


def label(aufruf: str, name: str) -> str:
    """Wert von --label org.opencontainers.image.<name>=… aus einem docker-build-Aufruf."""
    return re.search(rf"--label org\.opencontainers\.image\.{name}=(\S+)", aufruf).group(1)


def git_revision() -> str:
    """Was tools/build-image.sh als revision einträgt: Commit, mit -dirty bei nicht committeten Änderungen."""
    if shutil.which("git") is None:
        return "unbekannt"
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    if head.returncode != 0:
        return "unbekannt"
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return head.stdout.strip() + ("-dirty" if dirty else "")


def deploy_kopie(tmp_path: Path) -> Path:
    """Kopie von Makefile, Werkzeugen und Manifest mit eigenem slug (deploy.sh lehnt meine-app ab)."""
    kopie = tmp_path / "app"
    (kopie / "tools").mkdir(parents=True)
    for path in ("Makefile", "tools/deploy.sh", "tools/build-image.sh"):
        shutil.copy2(ROOT / path, kopie / path)
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8")) | {"slug": "selbsttest-app"}
    (kopie / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return kopie


@pruefung("Image und Deploy", "make docker: Tag test-JJJJMMTT-HHMM mit der Bauzeit in Europe/Berlin (HKA-65, AK1)")
@bash_und_make
def test_make_docker_tag_mit_bauzeit(platzhalter):
    berlin = ZoneInfo("Europe/Berlin")
    vorher = datetime.now(berlin).replace(second=0, microsecond=0)
    result = platzhalter.run("make", "-s", "docker")
    nachher = datetime.now(berlin)
    assert result.returncode == 0, result.stderr
    tag = re.fullmatch(rf"{re.escape(SLUG)}:test-(\d{{8}}-\d{{4}})", result.stdout.strip())
    assert tag, result.stdout
    gebaut = datetime.strptime(tag.group(1), "%Y%m%d-%H%M").replace(tzinfo=berlin)
    assert vorher <= gebaut <= nachher
    created = datetime.fromisoformat(label(platzhalter.aufrufe("docker build")[0], "created"))
    assert created.utcoffset() == gebaut.utcoffset()
    assert f"{created:%Y%m%d-%H%M}" == tag.group(1)


@pruefung("Image und Deploy", "Tag aus der Bauzeit; Produktiv-Build mit make docker STUFE=prod (AK1, AK2)")
@bash_und_make
@pytest.mark.parametrize(
    ("make_args", "bauzeit", "tag"),
    [
        pytest.param((), "2026-11-25T14:30:00+01:00", "test-20261125-1430", id="test-winterzeit"),
        pytest.param(("STUFE=prod",), "2026-07-01T09:05:59+02:00", "prod-20260701-0905", id="prod-sommerzeit"),
        pytest.param(("STUFE=test",), "2026-01-01T00:00:00+01:00", "test-20260101-0000", id="test-mitternacht"),
    ],
)
def test_make_docker_tag_und_stufe(platzhalter, make_args, bauzeit, tag):
    result = platzhalter.run("make", "-s", "docker", *make_args, BAUZEIT=bauzeit)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"{SLUG}:{tag}"
    assert label(platzhalter.aufrufe("docker build")[0], "created") == bauzeit


@pruefung("Image und Deploy", "Abgelehnt: falsche Stufe, ungültiger Name, eigenes Tag, Zeit nicht in Europe/Berlin")
@bash_und_make
@pytest.mark.parametrize(
    ("args", "env"),
    [
        pytest.param((), {"STUFE": "staging"}, id="stufe-staging"),
        pytest.param(("Meine-App",), {}, id="name-grossbuchstaben"),
        pytest.param(("meine-app:latest",), {}, id="name-mit-tag"),
        pytest.param(("meine-app", "--tag", "meine-app:latest"), {}, id="option-tag"),
        pytest.param(("-t=meine-app:latest",), {}, id="option-t"),
        pytest.param((), {"BAUZEIT": "2026-11-25T14:30:00+00:00"}, id="zeit-utc"),
        pytest.param((), {"BAUZEIT": "2026-11-25T14:30"}, id="zeit-unvollstaendig"),
    ],
)
def test_build_image_lehnt_ab(platzhalter, args, env):
    result = platzhalter.run("bash", "tools/build-image.sh", *args, **env)
    assert result.returncode != 0
    assert "FEHLER" in result.stderr
    assert platzhalter.aufrufe("docker build") == []


@pruefung("Image und Deploy", "Labels: Bauzeit (created) und Git-Commit (revision) (AK3)")
@bash_und_make
def test_build_image_labels(platzhalter):
    result = platzhalter.run("bash", "tools/build-image.sh", BAUZEIT="2026-11-25T14:30:00+01:00")
    assert result.returncode == 0, result.stderr
    (aufruf,) = platzhalter.aufrufe("docker build")
    assert label(aufruf, "created") == "2026-11-25T14:30:00+01:00"
    assert label(aufruf, "revision") == git_revision()


@pruefung("Image und Deploy", "Zweiter Build in derselben Minute: Zähler -2, vorhandenes Tag bleibt (AK4)")
@bash_und_make
def test_build_image_zaehler(platzhalter):
    refs = []
    for sekunde in ("00", "20", "40"):
        result = platzhalter.run("bash", "tools/build-image.sh", BAUZEIT=f"2026-11-25T14:30:{sekunde}+01:00")
        assert result.returncode == 0, result.stderr
        refs.append(result.stdout.strip())
    basis = f"{SLUG}:test-20261125-1430"
    assert refs == [basis, f"{basis}-2", f"{basis}-3"]
    # Jedes docker tag vergibt ein neues Tag; keins wird ein zweites Mal vergeben (das hieße: überschrieben).
    assert [aufruf.split()[-1] for aufruf in platzhalter.aufrufe("docker tag")] == refs


@pruefung("Image und Deploy", "make deploy überträgt genau das gebaute Tag, nie latest (AK5)")
@bash_und_make
def test_make_deploy_uebertraegt_genau_dieses_tag(platzhalter, tmp_path):
    kopie = deploy_kopie(tmp_path)
    result = platzhalter.run(
        "make", "-s", "deploy", "VM=vm.example.invalid",
        cwd=kopie, OWNER_REPO="hka/selbsttest-app", BAUZEIT="2026-11-25T14:30:00+01:00",
    )  # fmt: skip
    assert result.returncode == 0, result.stdout + result.stderr
    ref = "selbsttest-app:test-20261125-1430"
    assert platzhalter.aufrufe("docker save") == [f"docker save {ref}"]
    remote = platzhalter.remote.read_text(encoding="utf-8")
    assert "sudo docker images selbsttest-app\n" in remote
    assert f"  {ref} >/dev/null" in remote  # docker run startet genau dieses Image
    assert "latest" not in platzhalter.log.read_text(encoding="utf-8") + remote


@pruefung("Image und Deploy", "make deploy setzt den Stand für die Statusseite (HKA-71)")
@bash_und_make
def test_make_deploy_setzt_stand_fuer_statusseite(platzhalter, tmp_path):
    kopie = deploy_kopie(tmp_path)
    result = platzhalter.run(
        "make", "-s", "deploy", "VM=vm.example.invalid",
        cwd=kopie, OWNER_REPO="hka/selbsttest-app", BAUZEIT="2026-11-25T14:30:00+01:00",
    )  # fmt: skip
    assert result.returncode == 0, result.stdout + result.stderr
    remote = platzhalter.remote.read_text(encoding="utf-8")
    # Tag aus der Image-Referenz; Bauzeit und Commit aus den Labels (Platzhalter liefern keine, dann leer)
    assert "-e PORTAL_IMAGE_TAG=test-20261125-1430 " in remote
    assert "-e PORTAL_IMAGE_CREATED=" in remote
    assert "-e PORTAL_IMAGE_REVISION=" in remote


@pruefung("Image und Deploy", "make deploy startet mit TZ=Europe/Berlin, auch mit IMAGE und compose.yml (HKA-66, AK2)")
@bash_und_make
@pytest.mark.parametrize("modus", ["gebaut", "fertiges-image", "compose"])
def test_make_deploy_setzt_zeitzone(platzhalter, tmp_path, modus):
    kopie = deploy_kopie(tmp_path)
    args = ["make", "-s", "deploy", "VM=vm.example.invalid"]
    if modus == "fertiges-image":
        args.append(f"IMAGE=ghcr.io/hka/app@{DIGEST}")
    if modus == "compose":
        (kopie / "compose.yml").write_text("services:\n  app:\n    build: .\n", encoding="utf-8")
    result = platzhalter.run(*args, cwd=kopie, OWNER_REPO="hka/selbsttest-app", BAUZEIT="2026-11-25T14:30:00+01:00")
    assert result.returncode == 0, result.stdout + result.stderr
    if modus == "compose":
        # compose.deploy.yml kommt nach compose.yml und überschreibt damit eine eigene Angabe für "app"
        ergaenzung = (kopie / "build" / "deploy" / "compose.deploy.yml").read_text(encoding="utf-8")
        app = re.search(r"^  app:\n(.*?)^(?!    )", ergaenzung, re.M | re.S).group(1)
        assert "\n      TZ: Europe/Berlin\n" in app, "compose.deploy.yml: TZ: Europe/Berlin fehlt für app"
    else:
        remote = platzhalter.remote.read_text(encoding="utf-8")
        assert "-e TZ=Europe/Berlin " in remote, "docker run auf der VM ohne -e TZ=Europe/Berlin"


@pruefung("Image und Deploy", "make deploy mit IMAGE: festes Tag oder Digest, nie latest (AK5)")
@bash_und_make
@pytest.mark.parametrize(
    ("image", "erlaubt"),
    [
        pytest.param("ghcr.io/hka/app:latest", False, id="latest"),
        pytest.param("ghcr.io/hka/app", False, id="ohne-tag"),
        pytest.param(f"ghcr.io/hka/app:latest@{DIGEST}", False, id="latest-mit-digest"),
        pytest.param(f"ghcr.io/hka/app@{DIGEST}", True, id="digest"),
        pytest.param("ghcr.io/hka/app:sha-1a2b3c4", True, id="festes-tag"),
    ],
)
def test_make_deploy_image_ohne_latest(platzhalter, tmp_path, image, erlaubt):
    kopie = deploy_kopie(tmp_path)
    result = platzhalter.run(
        "make", "-s", "deploy", "VM=vm.example.invalid", f"IMAGE={image}", cwd=kopie, OWNER_REPO="hka/selbsttest-app"
    )
    if erlaubt:
        assert result.returncode == 0, result.stdout + result.stderr
        assert platzhalter.aufrufe("docker save") == [f"docker save {image}"]
        assert "sudo docker images ghcr.io/hka/app\n" in platzhalter.remote.read_text(encoding="utf-8")
    else:
        assert result.returncode != 0
        assert "latest" in result.stderr
        assert platzhalter.aufrufe("docker pull") == platzhalter.aufrufe("docker save") == []


@pruefung("Image und Deploy", "Echter Build: Labels per docker inspect, Zähler -2, erstes Image bleibt (AK3, AK4)")
@docker
def test_image_echter_build():
    name, refs, ids = f"gold-py-selftest-{os.getpid()}", [], []
    env = {k: v for k, v in os.environ.items() if k not in Platzhalter.FREMD}

    def inspect(ref: str) -> dict:
        out = subprocess.run(["docker", "image", "inspect", ref], check=True, capture_output=True, text=True).stdout
        return json.loads(out)[0]

    try:
        for bauzeit in ("2026-11-25T14:30:00+01:00", "2026-11-25T14:30:30+01:00"):
            result = subprocess.run(
                ["bash", "tools/build-image.sh", name], cwd=ROOT, env=env | {"BAUZEIT": bauzeit},
                capture_output=True, text=True, timeout=900,
            )  # fmt: skip
            assert result.returncode == 0, result.stderr[-3000:]
            refs.append(result.stdout.strip())
            ids.append(inspect(refs[-1])["Id"])
        assert refs == [f"{name}:test-20261125-1430", f"{name}:test-20261125-1430-2"]
        assert ids[0] != ids[1]
        assert inspect(refs[0])["Id"] == ids[0]  # das erste Image ist nicht überschrieben
        labels = [inspect(ref)["Config"]["Labels"] for ref in refs]
        assert labels[0]["org.opencontainers.image.created"] == "2026-11-25T14:30:00+01:00"
        assert labels[1]["org.opencontainers.image.created"] == "2026-11-25T14:30:30+01:00"
        assert labels[0]["org.opencontainers.image.revision"] == git_revision()
    finally:
        if refs:
            subprocess.run(["docker", "rmi", *refs], capture_output=True)


# ── Commit-Schutz (HKA-63) ───────────────────────────────────────────────────
# Sicherung 1 von 3 gegen Secrets: Gitleaks läuft vor jedem Commit. tools/commit-schutz.sh richtet es im DevContainer
# ein. Die Version muss überall dieselbe sein wie im Secret-Scan der Pipeline.

COMMIT_SCHUTZ = (ROOT / "tools" / "commit-schutz.sh").read_text(encoding="utf-8")
PRE_COMMIT_CONFIG = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")


def wert(text: str, name: str) -> str:
    return re.search(rf'^\s*{name}:?=?\s*"?([^"\s]+)"?', text, re.M).group(1)


@pruefung("Commit-Schutz", "Gitleaks-Version und Prüfsumme wie in der Pipeline", "R-SEC-1")
def test_gitleaks_version_wie_pipeline():
    pipeline = (ROOT / ".github" / "workflows" / "pruefung.yml").read_text(encoding="utf-8")
    version = wert(pipeline, "GITLEAKS_VERSION")
    assert wert(COMMIT_SCHUTZ, "GITLEAKS_VERSION") == version
    assert wert(COMMIT_SCHUTZ, "GITLEAKS_SHA256_X64") == wert(pipeline, "GITLEAKS_SHA256")
    assert "entry: gitleaks git --pre-commit --redact --staged" in PRE_COMMIT_CONFIG, "Hook gitleaks fehlt"
    assert "pass_filenames: false" in PRE_COMMIT_CONFIG


@pruefung("Commit-Schutz", "DevContainer richtet den Commit-Schutz beim Erstellen ein", "R-SEC-1")
def test_devcontainer_richtet_commit_schutz_ein():
    devcontainer = json.loads((ROOT / ".devcontainer" / "devcontainer.json").read_text(encoding="utf-8"))
    assert "bash tools/commit-schutz.sh" in devcontainer["postCreateCommand"]


@pruefung("DevContainer", "make dev startet beim Öffnen auf festem Port 8080 (Live-Vorschau unter „Meine Apps“)")
def test_devcontainer_startet_make_dev_fuer_die_live_vorschau():
    devcontainer = json.loads((ROOT / ".devcontainer" / "devcontainer.json").read_text(encoding="utf-8"))
    port = devcontainer["portsAttributes"]["8080"]
    assert devcontainer["forwardPorts"] == [8080] and port["requireLocalPort"] is True
    assert devcontainer["waitFor"] == "postCreateCommand"   # Aufgabe erst nach uv sync / npm ci
    text = (ROOT / ".vscode" / "tasks.json").read_text(encoding="utf-8")
    tasks = json.loads("\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//")))["tasks"]
    task = next(t for t in tasks if t["command"] == "make dev")
    assert task["runOptions"]["runOn"] == "folderOpen" and task["isBackground"] is True
    # Nicht als postAttachCommand: devcontainers/ci würde auf das laufende make dev warten.
    assert "make dev" not in devcontainer.get("postAttachCommand", "") + devcontainer.get("postStartCommand", "")


commit_werkzeuge = pytest.mark.skipif(
    not (shutil.which("gitleaks") and shutil.which("pre-commit")),
    reason="Gitleaks oder pre-commit fehlt (tools/commit-schutz.sh einrichten, im DevContainer automatisch)",
)


@pruefung("Commit-Schutz", "Commit ohne Secret geht durch, Commit mit Secret bricht ab", "R-SEC-1")
@commit_werkzeuge
def test_commit_mit_secret_bricht_ab(tmp_path):
    env = os.environ | {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    git = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]

    def run(*args):
        return subprocess.run(args, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=300)

    run("git", "init", "-q")
    shutil.copy(ROOT / ".pre-commit-config.yaml", tmp_path / ".pre-commit-config.yaml")
    assert run("pre-commit", "install").returncode == 0

    (tmp_path / "hallo.txt").write_text("Hallo\n", encoding="utf-8")
    run("git", "add", ".")
    ohne = run(*git, "commit", "-q", "-m", "ohne Secret")
    assert ohne.returncode == 0, ohne.stdout + ohne.stderr

    # Erfundenes Token im Format eines GitHub-Tokens, erst zur Laufzeit gebaut: so findet der Secret-Scan der
    # Pipeline es nicht in dieser Datei.
    token = "ghp" + "_" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(36))
    (tmp_path / "config.py").write_text(f'TOKEN = "{token}"\n', encoding="utf-8")
    run("git", "add", "config.py")
    mit = run(*git, "commit", "-q", "-m", "mit Secret")
    assert mit.returncode != 0, "Commit mit Secret ist durchgegangen"
    assert "gitleaks" in (mit.stdout + mit.stderr).lower()
    assert run("git", "log", "--oneline").stdout.count("\n") == 1, "Der Commit mit Secret steht im Verlauf"


# ── Gleichlauf mit dem JavaScript-Golden-Master (HKA-44, Kriterium 9) ────────

js = pytest.mark.skipif(not JS_ROOT.is_dir(), reason="awp-hka-gold-js liegt nicht neben diesem Repository")


def js_text(path: str) -> str:
    return (JS_ROOT / path).read_text(encoding="utf-8")


def areas(text: str, pattern: str) -> set[str]:
    found = {re.sub(r"JavaScript|Python", "<Sprache>", m) for m in re.findall(pattern, text, re.M)}
    return found - {"Gleichlauf mit <Sprache>"}


@pruefung("Gleichlauf mit JavaScript", "Gleiche make-Befehle")
@js
def test_gleiche_make_befehle():
    assert make_targets() == set(re.findall(r"^([a-z][a-z-]*):", js_text("Makefile"), re.M))


@pruefung("Gleichlauf mit JavaScript", "Gleiche Pflichtdateien, gleiches Manifest, gleiche SDK-Version")
@js
def test_gleiche_pflichtdateien_manifest_sdk():
    common = [
        "Makefile", "Dockerfile", ".dockerignore", ".gitignore", "manifest.json", "README.md",
        ".agents/skills/README.md", "AGENTS.md", "CLAUDE.md", "platform_sdk/VERSION", "platform_sdk/SHA256",
        "tools/tests/skills", "tools/tests/starter",
    ]  # fmt: skip
    for path in common:
        assert (ROOT / path).exists() and (JS_ROOT / path).exists(), f"{path} fehlt in einem der Repositories"
    for path in ("AGENTS.md", *POINTERS):  # eine Quelle für die Regeln: in beiden Golden Mastern gleich
        gleich = (ROOT / path).read_text(encoding="utf-8") == js_text(path)
        assert gleich, f"{path} unterscheidet sich zwischen den Golden Mastern"
    assert json.loads((ROOT / "manifest.json").read_text(encoding="utf-8")) == json.loads(js_text("manifest.json"))
    assert (ROOT / "platform_sdk" / "VERSION").read_text(encoding="utf-8") == js_text("platform_sdk/VERSION")


@pruefung("Gleichlauf mit JavaScript", "Werkzeuge und Commit-Schutz gleich (HKA-65, HKA-63)")
@js
@pytest.mark.parametrize(
    "path", ["tools/deploy.sh", "tools/build-image.sh", "tools/commit-schutz.sh", ".pre-commit-config.yaml"]
)
def test_gleiche_werkzeuge(path):
    assert (JS_ROOT / path).is_file(), f"{path} fehlt in awp-hka-gold-js"
    assert (ROOT / path).read_bytes() == (JS_ROOT / path).read_bytes(), f"{path} weicht ab"


@pruefung("Gleichlauf mit JavaScript", "Zeitzone im Dockerfile gleich gesetzt (HKA-66, AK4)")
@js
def test_gleiche_zeitzone():
    def zeilen(text: str) -> list[str]:
        return [z for z in text.splitlines() if re.search(r"\bTZ\b|zoneinfo|Zeitzone", z)]

    js_dockerfile = js_text("Dockerfile")
    assert zeilen(js_dockerfile), "Dockerfile in awp-hka-gold-js setzt keine Zeitzone"
    assert zeilen(DOCKERFILE) == zeilen(js_dockerfile), "Zeilen zur Zeitzone weichen zwischen den Dockerfiles ab"
    assert zeitzone_fehler(js_dockerfile) == []


@pruefung("Gleichlauf mit JavaScript", "Gleiche Prüfbereiche im Prüfbericht")
@js
def test_gleiche_pruefbereiche():
    pairs = [("starter/test_starter.py", "starter/starter.test.js"), ("skills/test_skills.py", "skills/skills.test.js")]
    for py, js_file in pairs:
        ours = areas((ROOT / "tools" / "tests" / py).read_text(encoding="utf-8"), r'@pruefung\(\s*"([^"]+)"')
        theirs = areas(js_text(f"tools/tests/{js_file}"), r'^pruefung\(\s*"([^"]+)"')
        assert ours == theirs, py


# ── Einrichtung prüfen: make doctor (HKA-169) ────────────────────────────────
# tools/doctor.sh läuft mit eigenem PATH: echte Grundbefehle als Verweise, Platzhalter für docker, code, df und uname.
# So legt der Test fest, ob docker, make oder code "fehlen", unabhängig vom Rechner, auf dem er läuft.

DOCTOR_GRUND = ("bash", "dirname", "grep", "awk", "mktemp", "cat", "rm", "sleep", "head", "tr")
DOCTOR_PLATZHALTER = {
    "docker": r"""#!/usr/bin/env bash
case "$1" in
  info)
    case "${FAKE_DOCKER:-ok}" in
      ok) echo "29.1.3 ${FAKE_DOCKER_RAM:-16000000000}" ;;
      aus) echo "Cannot connect to the Docker daemon" >&2; exit 1 ;;
      haengt) exec sleep 30 ;;
    esac ;;
esac
""",
    "code": r"""#!/usr/bin/env bash
case "${FAKE_CODE:-ok}" in
  haengt) exec sleep 30 ;;
  fehler) echo "Fehler" >&2; exit 1 ;;
esac
[ "$1" = --list-extensions ] && printf '%s\n' ${FAKE_CODE_EXT-ms-python.python MS-vscode-remote.remote-containers}
""",
    # Windows-Seite unter WSL: Liste mit Windows-Zeilenenden
    "cmd.exe": r"""#!/usr/bin/env bash
case "${FAKE_WIN:-ok}" in
  haengt) exec sleep 30 ;;
  fehler) echo "'code' is not recognized as an internal or external command" >&2; exit 1 ;;
esac
liste=${FAKE_WIN_EXT-ms-python.python ms-vscode-remote.remote-containers}
[ "$*" = "/d /c code --list-extensions" ] && printf '%s\r\n' $liste
""",
    "df": r"""#!/usr/bin/env bash
echo "Filesystem 1024-blocks Used Available Capacity Mounted on"
echo "/dev/platzhalter 900000000 1 ${FAKE_FREI_KB:-50000000} 1% /"
""",
    "uname": r"""#!/usr/bin/env bash
echo "${FAKE_UNAME:-Linux}"
""",
}  # fmt: skip

doctor_moeglich = pytest.mark.skipif(
    any(shutil.which(c) is None for c in (*DOCTOR_GRUND, "make")), reason="Grundbefehle für tools/doctor.sh fehlen"
)


def doctor(tmp_path: Path, *args: str, ohne: tuple[str, ...] = (), ueber_make: bool = False, **env: str):
    """Startet tools/doctor.sh (oder make doctor) mit Platzhaltern. ohne: Befehle, die im PATH fehlen sollen."""
    bindir = tmp_path / "doctor-bin"
    bindir.mkdir()
    for name in (*DOCTOR_GRUND, "make"):
        if name not in ohne:
            (bindir / name).symlink_to(shutil.which(name))
    for name, text in DOCTOR_PLATZHALTER.items():
        if name not in ohne:
            (bindir / name).write_text(text, encoding="utf-8")
            (bindir / name).chmod(0o755)
    proc_version = tmp_path / "proc_version"
    proc_version.write_text(env.pop("PROC_VERSION", "Linux version 6.8.0 (platzhalter)"), encoding="utf-8")
    umgebung = {
        "PATH": str(bindir),
        "HOME": str(tmp_path),
        "PORTAL_LANG": "de",
        "DOCTOR_PROC_VERSION": str(proc_version),
    }
    befehl = (
        [shutil.which("make"), "--no-print-directory", "doctor"]
        if ueber_make
        else [shutil.which("bash"), "tools/doctor.sh"]
    )
    return subprocess.run([*befehl, *args], cwd=ROOT, env=umgebung | env, capture_output=True, text=True, timeout=60)


def stufen(ausgabe: str) -> list[tuple[str, str]]:
    """Zeilen der Prüfungen als (Stufe, Text); die Zeilen mit dem nächsten Schritt ("-> …") zählen nicht."""
    return re.findall(r"^  (\S+) +(.+)$", ausgabe, re.M)


@pruefung("Einrichtung (make doctor)", "Alles vorhanden: jede Prüfung OK, Exit-Code 0 (HKA-169, AK1)")
@doctor_moeglich
def test_doctor_alles_ok(tmp_path):
    result = doctor(tmp_path, ueber_make=True)
    assert result.returncode == 0, result.stdout + result.stderr
    gefunden = stufen(result.stdout)
    assert len(gefunden) == 6, result.stdout  # bash, make, Docker, VS Code, Speicher, Arbeitsspeicher
    assert all(stufe == "OK" for stufe, _ in gefunden), result.stdout
    assert result.stdout.rstrip().endswith("Ergebnis: bereit")


@pruefung("Einrichtung (make doctor)", "Ohne make: bash tools/doctor.sh nennt make und prüft den Rest (HKA-169, AK2)")
@doctor_moeglich
@pytest.mark.parametrize(("system", "rat"), [("Linux", "sudo apt install make"), ("Darwin", "xcode-select --install")])
def test_doctor_ohne_make(tmp_path, system, rat):
    result = doctor(tmp_path, ohne=("make",), FAKE_UNAME=system)
    assert result.returncode == 1, result.stdout
    assert ("FEHLT", "make fehlt") in stufen(result.stdout)
    assert rat in result.stdout
    assert ("OK", "Docker 29.1.3, Dienst läuft") in stufen(result.stdout)


@pruefung("Einrichtung (make doctor)", "Docker fehlt, läuft nicht oder hängt: Fehler, Rest läuft weiter (HKA-169, AK3)")
@doctor_moeglich
@pytest.mark.parametrize(
    ("fall", "erwartet"),
    [("fehlt", "Docker fehlt"), ("aus", "Dienst läuft aber nicht"), ("haengt", "antwortet nicht innerhalb von 1 s")],
)
def test_doctor_docker_fehlt(tmp_path, fall, erwartet):
    ohne = ("docker",) if fall == "fehlt" else ()
    start = time.monotonic()
    result = doctor(tmp_path, ohne=ohne, FAKE_DOCKER=fall, DOCTOR_ZEITGRENZE="1")
    assert time.monotonic() - start < 20
    assert result.returncode == 1, result.stdout
    fehlt = [text for stufe, text in stufen(result.stdout) if stufe == "FEHLT"]
    assert len(fehlt) == 1 and erwartet in fehlt[0], result.stdout
    assert any(text.startswith("VS Code") for _, text in stufen(result.stdout)), result.stdout
    assert any(text.startswith("Speicher:") for _, text in stufen(result.stdout)), result.stdout
    assert "Ergebnis: nicht bereit, 1 Pflichtprüfung(en) fehlen" in result.stdout


@pruefung("Einrichtung (make doctor)", "Dev Containers fehlt oder code fehlt: nur Warnung, Exit-Code 0 (HKA-169)")
@doctor_moeglich
@pytest.mark.parametrize("fall", ["erweiterung", "code"])
def test_doctor_dev_containers_nur_warnung(tmp_path, fall):
    if fall == "code":
        result = doctor(tmp_path, ohne=("code",))
    else:
        result = doctor(tmp_path, FAKE_CODE_EXT="ms-python.python")
    assert result.returncode == 0, result.stdout
    warnungen = [text for stufe, text in stufen(result.stdout) if stufe == "WARNUNG"]
    assert len(warnungen) == 1 and "Dev Containers" in warnungen[0], result.stdout
    assert "ms-vscode-remote.remote-containers" in result.stdout or "code" in warnungen[0]


@pruefung("Einrichtung (make doctor)", "Speicher: unter 5 GB Fehler, unter 10 GB Warnung, Docker unter 4 GB Warnung")
@doctor_moeglich
@pytest.mark.parametrize(
    ("frei_kb", "ram", "rc", "stufe_platz", "stufe_ram"),
    [
        ("4500000", "16000000000", 1, "FEHLT", "OK"),  # 4,6 GB frei
        ("9000000", "16000000000", 0, "WARNUNG", "OK"),  # 9,2 GB frei
        ("50000000", "3000000000", 0, "OK", "WARNUNG"),  # 3 GB für Docker
        ("50000000", "4100000000", 0, "OK", "OK"),  # Docker Desktop mit 4 GB meldet etwas über 4·10^9 Byte
    ],
)
def test_doctor_speicher(tmp_path, frei_kb, ram, rc, stufe_platz, stufe_ram):
    result = doctor(tmp_path, FAKE_FREI_KB=frei_kb, FAKE_DOCKER_RAM=ram)
    assert result.returncode == rc, result.stdout
    gefunden = dict((text.split(":")[0], stufe) for stufe, text in stufen(result.stdout))
    assert gefunden["Speicher"] == stufe_platz, result.stdout
    assert gefunden["Arbeitsspeicher für Docker"] == stufe_ram, result.stdout


@pruefung("Einrichtung (make doctor)", "WSL: Projekt unter /mnt/c gibt nur einen Hinweis (HKA-169, AK4)")
@doctor_moeglich
@pytest.mark.parametrize(("pfad", "hinweis"), [("/mnt/c/Users/test/app", True), ("/home/test/app", False)])
def test_doctor_hinweis_mnt_c(tmp_path, pfad, hinweis):
    result = doctor(tmp_path, PROC_VERSION="Linux version 6.6.87-microsoft-standard-WSL2", DOCTOR_PFAD=pfad)
    assert result.returncode == 0, result.stdout
    hinweise = [text for stufe, text in stufen(result.stdout) if stufe == "HINWEIS"]
    assert bool(hinweise) == hinweis, result.stdout
    if hinweis:
        assert pfad in hinweise[0] and ".devcontainer/README.md" in result.stdout


@pruefung("Einrichtung (make doctor)", "Windows ohne WSL (Git Bash): Hinweis auf WSL2, Exit-Code 0")
@doctor_moeglich
def test_doctor_git_bash(tmp_path):
    result = doctor(tmp_path, FAKE_UNAME="MINGW64_NT-10.0-26100")
    assert result.returncode == 0, result.stdout
    assert ("HINWEIS", "Windows ohne WSL (Git Bash) wird nicht offiziell unterstützt") in stufen(result.stdout)


@pruefung("Einrichtung (make doctor)", "Meldungen auf Englisch mit PORTAL_LANG=en")
@doctor_moeglich
def test_doctor_englisch(tmp_path):
    result = doctor(tmp_path, PORTAL_LANG="en", FAKE_DOCKER="aus")
    assert result.returncode == 1, result.stdout
    assert result.stdout.startswith("Checking this computer (make doctor)")
    assert ("MISSING", "Docker is installed, but the service is not running") in stufen(result.stdout)
    assert "Result: not ready" in result.stdout


@pruefung("Einrichtung (make doctor)", "Falscher Aufruf: Exit-Code 2")
@doctor_moeglich
def test_doctor_falscher_aufruf(tmp_path):
    result = doctor(tmp_path, "--gibt-es-nicht")
    assert result.returncode == 2
    assert "Unbekannte Option: --gibt-es-nicht" in result.stderr


@pruefung("Einrichtung (make doctor)", "Läuft mit bash 3.2 (macOS): keine Sprachmittel ab bash 4")
def test_doctor_bash_32():
    text = (ROOT / "tools" / "doctor.sh").read_text(encoding="utf-8")
    verboten = {
        "declare -A": r"declare\s+-A", "local -n": r"local\s+-n", "${x,,} / ${x^^}": r"\$\{\w+(,,|\^\^)",
        "mapfile": r"\bmapfile\b", "readarray": r"\breadarray\b", "&>>": r"&>>", "|&": r"\|&", "coproc": r"\bcoproc\b",
    }  # fmt: skip
    gefunden = [name for name, muster in verboten.items() if re.search(muster, text)]
    assert not gefunden, gefunden


@pruefung("Gleichlauf mit JavaScript", "tools/doctor.sh gleich (HKA-169)")
@js
def test_gleiches_doctor():
    assert (JS_ROOT / "tools/doctor.sh").exists(), "tools/doctor.sh fehlt in awp-hka-gold-js"
    assert (ROOT / "tools/doctor.sh").read_bytes() == (JS_ROOT / "tools/doctor.sh").read_bytes(), (
        "tools/doctor.sh weicht ab"
    )


WSL = "Linux version 6.6.87-microsoft-standard-WSL2"


@pruefung("Einrichtung (make doctor)", "WSL: Dev Containers über die Windows-Seite (cmd.exe), sonst nicht prüfbar")
@doctor_moeglich
@pytest.mark.parametrize(
    ("fall", "stufe", "text"),
    [
        ("ok", "OK", "VS Code mit Erweiterung Dev Containers"),
        ("fehlt", "WARNUNG", "Erweiterung Dev Containers fehlt in VS Code"),
        ("ohne-cmd", "HINWEIS", "Erweiterung Dev Containers nicht prüfbar: cmd.exe fehlt, kein Zugriff auf Windows"),
        ("haengt", "HINWEIS", "Erweiterung Dev Containers nicht prüfbar: Windows antwortet nicht innerhalb von 1 s"),
        ("fehler", "HINWEIS", "Erweiterung Dev Containers nicht prüfbar: VS Code unter Windows liefert keine Liste"),
    ],
)
def test_doctor_wsl_dev_containers(tmp_path, fall, stufe, text):
    env = {"PROC_VERSION": WSL, "DOCTOR_ZEITGRENZE": "1", "FAKE_CODE_EXT": "ms-python.python"}  # code in WSL: ohne
    if fall == "fehlt":
        env["FAKE_WIN_EXT"] = "ms-python.python"
    elif fall in ("haengt", "fehler"):
        env["FAKE_WIN"] = fall
    result = doctor(tmp_path, ohne=("cmd.exe",) if fall == "ohne-cmd" else (), **env)
    assert result.returncode == 0, result.stdout
    vs_code = [(s, t) for s, t in stufen(result.stdout) if "Dev Containers" in t]
    assert vs_code == [(stufe, text)], result.stdout


@pruefung("Einrichtung (make doctor)", "code antwortet nicht rechtzeitig oder meldet Fehler: nicht prüfbar als Hinweis")
@doctor_moeglich
@pytest.mark.parametrize(
    ("fall", "text"),
    [
        ("haengt", "Erweiterung Dev Containers nicht prüfbar: code antwortet nicht innerhalb von 1 s"),
        ("fehler", "Erweiterung Dev Containers nicht prüfbar: code meldet einen Fehler"),
    ],
)
def test_doctor_code_nicht_pruefbar(tmp_path, fall, text):
    start = time.monotonic()
    result = doctor(tmp_path, FAKE_CODE=fall, DOCTOR_ZEITGRENZE="1")
    assert time.monotonic() - start < 20
    assert result.returncode == 0, result.stdout
    assert [(s, t) for s, t in stufen(result.stdout) if s != "OK"] == [("HINWEIS", text)], result.stdout


# ── Update mit Rückfall: tools/start-app.sh (HKA-170) ────────────────────────
# tools/start-app.sh läuft gegen einen Platzhalter für docker, der Container als Dateien in $FAKE_ZUSTAND führt
# (Inhalt: Image; <name>.laeuft: gestartet). Healthy wird ein Container, dessen Image in $FAKE_GESUND steht,
# sonst hat er den Zustand $FAKE_KRANK. $FAKE_FEHLER nennt Schritte, die scheitern: stop, kopieren, run.
# Pfade für rm und mv nur mit ${…:?}: Eine leere Variable bricht ab, statt einen falschen Pfad zu löschen.
# Mit CHECK_DOCKER=1 kommt ein Lauf mit echtem Docker dazu (Rückfall mit Daten).

START_PLATZHALTER = r"""#!/usr/bin/env bash
echo "docker $*" >> "${FAKE_LOG:?}"
z=${FAKE_ZUSTAND:?}
scheitert() { case " ${FAKE_FEHLER:-} " in *" $1 "*) return 0 ;; esac; return 1; }
for letztes; do :; done
case "$1" in
  container) [ -f "${z:?}/${letztes:?}" ] ;;
  inspect)
    [ -f "${z:?}/${letztes:?}" ] || exit 1
    case "$3" in
      *Config.Image*) cat "${z:?}/${letztes:?}" ;;
      *)
        if [ ! -f "${z:?}/${letztes:?}.laeuft" ]; then echo "exited "
        else
          case " ${FAKE_GESUND:-} " in
            *" $(cat "${z:?}/${letztes:?}") "*) echo "running healthy" ;;
            *) echo "running ${FAKE_KRANK:-unhealthy}" ;;
          esac
        fi ;;
    esac ;;
  stop) scheitert stop && exit 1; rm -f "${z:?}/${2:?}.laeuft" ;;
  rename)
    mv "${z:?}/${2:?}" "${z:?}/${3:?}"
    if [ -f "${z:?}/${2:?}.laeuft" ]; then mv "${z:?}/${2:?}.laeuft" "${z:?}/${3:?}.laeuft"; fi ;;
  start) touch "${z:?}/${2:?}.laeuft" ;;
  rm) rm -f "${z:?}/${letztes:?}" "${z:?}/${letztes:?}.laeuft" ;;
  volume) ;;
  logs) echo "Logzeile der App" ;;
  run)
    if [ "$2" = --rm ]; then scheitert kopieren && exit 1; exit 0; fi
    scheitert run && exit 1
    echo "${letztes:?}" > "${z:?}/${4:?}"; touch "${z:?}/${4:?}.laeuft"; echo "container-id" ;;
esac
"""  # fmt: skip

START_NAME = "app-selbsttest-app"
START_OPTIONEN = ("--network", "hka-portal-apps", "-v", f"{START_NAME}-data:/data")


class StartApp:
    """Umgebung für tools/start-app.sh mit Platzhalter für docker. Aufrufe in .log, Container in .zustand."""

    def __init__(self, tmp_path: Path):
        bindir = tmp_path / "start-bin"
        bindir.mkdir()
        (bindir / "docker").write_text(START_PLATZHALTER, encoding="utf-8")
        (bindir / "docker").chmod(0o755)
        self.log, self.zustand = tmp_path / "start-aufrufe.log", tmp_path / "zustand"
        self.log.write_text("", encoding="utf-8")
        self.zustand.mkdir()
        self.env = {
            "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
            "FAKE_LOG": str(self.log),
            "FAKE_ZUSTAND": str(self.zustand),
            "PORTAL_LANG": "de",
            "START_VERSUCHE": "3",
            "START_PAUSE": "0",
        }

    def container(self, name: str, image: str, *, laeuft: bool = True) -> None:
        (self.zustand / name).write_text(image + "\n", encoding="utf-8")
        if laeuft:
            (self.zustand / f"{name}.laeuft").touch()

    def image(self, name: str) -> str | None:
        datei = self.zustand / name
        return datei.read_text(encoding="utf-8").strip() if datei.exists() else None

    def laeuft(self, name: str) -> bool:
        return (self.zustand / f"{name}.laeuft").exists()

    def start(self, image: str, *args: str, **env: str) -> subprocess.CompletedProcess:
        befehl = ["bash", "tools/start-app.sh", *(args or (START_NAME, *START_OPTIONEN, image))]
        return subprocess.run(befehl, cwd=ROOT, env=self.env | env, capture_output=True, text=True, timeout=60)

    def aufrufe(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines()


def kopie_aufruf(von: str, nach: str, image: str) -> str:
    """Erwarteter Teil des Aufrufs für den Hilfscontainer, der ein Volume kopiert."""
    return f"-v {von}:/von:ro -v {nach}:/nach --entrypoint sh {image} -c"


@pytest.fixture
def start_app(tmp_path):
    return StartApp(tmp_path)


bash_da = pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")


@pruefung(
    "Update mit Rückfall",
    "Update: alte Version stoppen, Daten kopieren, neue healthy, alte gelöscht (HKA-170, AK1)",
)
@bash_da
def test_start_app_update(start_app):
    start_app.container(START_NAME, "app:alt")
    result = start_app.start("app:neu", FAKE_GESUND="app:alt app:neu")
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""  # Meldungen nur auf stderr: deploy.sh verwirft stdout
    assert start_app.image(START_NAME) == "app:neu" and start_app.laeuft(START_NAME)
    assert start_app.image(f"{START_NAME}-alt") is None
    aufrufe = start_app.aufrufe()
    reihenfolge = [
        f"docker stop {START_NAME}",
        f"docker rename {START_NAME} {START_NAME}-alt",
        f"docker volume create {START_NAME}-data-vorher",
        kopie_aufruf(f"{START_NAME}-data", f"{START_NAME}-data-vorher", "app:alt"),
        f"docker run -d --name {START_NAME} --network hka-portal-apps -v {START_NAME}-data:/data app:neu",
        f"docker rm {START_NAME}-alt",
    ]
    stellen = [next(i for i, z in enumerate(aufrufe) if teil in z) for teil in reihenfolge]
    assert stellen == sorted(stellen), aufrufe
    kopie = next(z for z in aufrufe if "/nach" in z)
    assert "--network none" in kopie and "--cap-drop ALL" in kopie and "--read-only" in kopie
    assert "app:alt -> app:neu" in result.stderr
    assert f"{START_NAME}-data-vorher" in result.stderr


@pruefung(
    "Update mit Rückfall",
    "Neue Version nicht healthy: alte läuft wieder mit den Daten von vorher (HKA-170, AK2, AK3)",
)
@bash_da
@pytest.mark.parametrize(
    "env",
    [
        pytest.param({"FAKE_KRANK": "unhealthy"}, id="unhealthy"),
        pytest.param({"FAKE_KRANK": "starting"}, id="zeitgrenze"),
        pytest.param({"FAKE_FEHLER": "run"}, id="startet-nicht"),
    ],
)
def test_start_app_rueckfall(start_app, env):
    start_app.container(START_NAME, "app:alt")
    result = start_app.start("app:neu", FAKE_GESUND="app:alt", **env)
    assert result.returncode == 1, result.stderr
    assert start_app.image(START_NAME) == "app:alt" and start_app.laeuft(START_NAME)
    assert start_app.image(f"{START_NAME}-alt") is None
    aufrufe = start_app.aufrufe()
    zurueck = kopie_aufruf(f"{START_NAME}-data-vorher", f"{START_NAME}-data", "app:alt")
    stelle_zurueck = next(i for i, z in enumerate(aufrufe) if zurueck in z)
    stelle_start = next(i for i, z in enumerate(aufrufe) if z == f"docker start {START_NAME}")
    assert stelle_zurueck < stelle_start, aufrufe  # erst die Daten zurück, dann die alte Version starten
    assert "Rückfall auf app:alt" in result.stderr
    assert "alte Version läuft wieder" in result.stderr
    if "FAKE_KRANK" in env:
        assert "Logzeile der App" in result.stderr


@pruefung("Update mit Rückfall", "Erster Start nicht healthy: Fehler mit Logzeilen, ohne Rückfall (HKA-170, AK4)")
@bash_da
def test_start_app_erster_start(start_app):
    result = start_app.start("app:neu", FAKE_GESUND="app:neu")
    assert result.returncode == 0, result.stderr
    assert "Erster Start" in result.stderr
    assert not any(z.startswith(("docker stop", "docker run --rm")) for z in start_app.aufrufe())
    (start_app.zustand / START_NAME).unlink()
    result = start_app.start("app:neu", FAKE_GESUND="")
    assert result.returncode == 1
    assert "ist nicht healthy (unhealthy)" in result.stderr
    assert "Logzeile der App" in result.stderr
    assert "Rückfall auf" not in result.stderr


@pruefung("Update mit Rückfall", "Alte Version lässt sich nicht sichern: sie läuft weiter, nichts Neues startet")
@bash_da
@pytest.mark.parametrize("schritt", ["stop", "kopieren"])
def test_start_app_sichern_scheitert(start_app, schritt):
    start_app.container(START_NAME, "app:alt")
    result = start_app.start("app:neu", FAKE_GESUND="app:alt app:neu", FAKE_FEHLER=schritt)
    assert result.returncode == 1
    assert start_app.image(START_NAME) == "app:alt" and start_app.laeuft(START_NAME)
    assert not any(z.startswith("docker run -d") for z in start_app.aufrufe())


@pruefung("Update mit Rückfall", "Rest eines abgebrochenen Updates wird aufgeräumt")
@bash_da
@pytest.mark.parametrize("mit_name", [False, True], ids=["nur-alt", "alt-und-name"])
def test_start_app_reste(start_app, mit_name):
    start_app.container(f"{START_NAME}-alt", "app:alt", laeuft=False)
    if mit_name:
        start_app.container(START_NAME, "app:mitte")
    result = start_app.start("app:neu", FAKE_GESUND="app:alt app:mitte app:neu")
    assert result.returncode == 0, result.stderr
    assert start_app.image(START_NAME) == "app:neu"
    assert start_app.image(f"{START_NAME}-alt") is None
    assert ("app:mitte -> app:neu" if mit_name else "app:alt -> app:neu") in result.stderr


@pruefung("Update mit Rückfall", "Falscher Aufruf: Exit-Code 2, nichts geändert; Meldungen auf Englisch")
@bash_da
def test_start_app_aufruf_und_sprache(start_app):
    for args in (("app-selbsttest-app",), ("meine-app", "app:neu"), ("app-A", "app:neu")):
        result = start_app.start("", *args)
        assert result.returncode == 2, args
    assert start_app.aufrufe() == []
    start_app.container(START_NAME, "app:alt")
    result = start_app.start("app:neu", FAKE_GESUND="app:alt", PORTAL_LANG="en")
    assert result.returncode == 1
    assert "Fall back to app:alt" in result.stderr
    assert "Rückfall" not in result.stderr


@pruefung("Update mit Rückfall", "start-app.sh läuft mit bash 3.2 (macOS): keine Sprachmittel ab bash 4")
def test_start_app_bash_32():
    text = (ROOT / "tools" / "start-app.sh").read_text(encoding="utf-8")
    verboten = {
        "declare -A": r"declare\s+-A", "local -n": r"local\s+-n", "${x,,} / ${x^^}": r"\$\{\w+(,,|\^\^)",
        "mapfile": r"\bmapfile\b", "readarray": r"\breadarray\b", "&>>": r"&>>", "|&": r"\|&", "coproc": r"\bcoproc\b",
    }  # fmt: skip
    gefunden = [name for name, muster in verboten.items() if re.search(muster, text)]
    assert not gefunden, gefunden


@pruefung("Update mit Rückfall", "make deploy schickt start-app.sh mit und startet die App damit (HKA-170)")
@bash_und_make
def test_make_deploy_mit_start_app(platzhalter, tmp_path):
    kopie = deploy_kopie(tmp_path)
    result = platzhalter.run(
        "make", "-s", "deploy", "VM=vm.example.invalid",
        cwd=kopie, OWNER_REPO="hka/selbsttest-app", BAUZEIT="2026-11-25T14:30:00+01:00", PORTAL_LANG="de",
    )  # fmt: skip
    assert result.returncode == 0, result.stdout + result.stderr
    ziel = f"~/deploy/{START_NAME}/start-app.sh"
    assert any(z.startswith("scp tools/start-app.sh ") and z.endswith(f":{ziel}") for z in platzhalter.aufrufe("scp"))
    remote = platzhalter.remote.read_text(encoding="utf-8")
    assert f"sudo env PORTAL_LANG=de bash {ziel} {START_NAME} --network hka-portal-apps " in remote
    assert f"docker rm -f {START_NAME}" not in remote  # die alte Version entfernt nur start-app.sh, nach dem Update


@pruefung("Update mit Rückfall", "make deploy mit compose.yml: wie bisher, mit Hinweis ohne Rückfall (HKA-170, AK5)")
@bash_und_make
def test_make_deploy_compose_ohne_rueckfall(platzhalter, tmp_path):
    kopie = deploy_kopie(tmp_path)
    (kopie / "compose.yml").write_text("services:\n  app: {}\n", encoding="utf-8")
    # docker compose config liefert hier eine gültige Konfiguration, alles andere geht an den Platzhalter
    huelle = tmp_path / "compose-bin"
    huelle.mkdir()
    (huelle / "docker").write_text(
        "#!/usr/bin/env bash\n"
        'case " $* " in *" compose "*" config "*) echo \'{"services": {"app": {}}}\'; exit 0 ;; esac\n'
        f'exec "{tmp_path / "bin" / "docker"}" "$@"\n',
        encoding="utf-8",
    )
    (huelle / "docker").chmod(0o755)
    result = platzhalter.run(
        "make", "-s", "deploy", "VM=vm.example.invalid", cwd=kopie, OWNER_REPO="hka/selbsttest-app",
        BAUZEIT="2026-11-25T14:30:00+01:00", PORTAL_LANG="de", PATH=f"{huelle}{os.pathsep}{platzhalter.env['PATH']}",
    )  # fmt: skip
    assert result.returncode == 0, result.stdout + result.stderr
    assert not any("start-app.sh" in z for z in platzhalter.aufrufe("scp"))
    remote = platzhalter.remote.read_text(encoding="utf-8")
    assert "keinen Rückfall" in remote
    assert "start-app.sh" not in remote
    assert f"sudo docker rm -f {START_NAME}" in remote


@pruefung("Update mit Rückfall", "Echter Docker: Rückfall mit den Daten von vorher (HKA-170, AK2, AK3)")
@docker
def test_start_app_echter_rueckfall():
    if subprocess.run(["docker", "image", "inspect", "alpine:3"], capture_output=True).returncode != 0:
        pytest.skip("Image alpine:3 fehlt (docker pull alpine:3)")
    name = f"app-selbsttest-py{os.getpid()}"
    images = [f"selbsttest-rueckfall-py{os.getpid()}:{stand}" for stand in ("alt", "neu")]
    befehle = {
        # alt schreibt seinen Stand nur beim ersten Start; healthy nur, wenn die Daten den alten Stand haben
        "alt": 'CMD ["sh", "-c", "[ -f /data/stand ] || echo alt > /data/stand; exec sleep 600"]',
        # neu ändert die Daten (wie eine Migration) und wird nie healthy
        "neu": 'CMD ["sh", "-c", "echo neu > /data/stand; exec sleep 600"]',
    }
    gesund = {"alt": 'test "$(cat /data/stand)" = alt', "neu": "false"}

    def docker_(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=120)

    def start(stand: str, image: str) -> subprocess.CompletedProcess:
        optionen = ["--health-cmd", gesund[stand], "--health-interval", "1s", "--health-retries", "1"]
        env = os.environ | {"PORTAL_LANG": "de", "START_PAUSE": "1"}
        befehl = ["bash", "tools/start-app.sh", name, *optionen, "-v", f"{name}-data:/data", image]
        return subprocess.run(befehl, cwd=ROOT, env=env, capture_output=True, text=True, timeout=180)

    try:
        for stand, image in zip(("alt", "neu"), images, strict=True):
            cid = docker_("create", "alpine:3").stdout.strip()
            assert docker_("commit", "--change", befehle[stand], cid, image).returncode == 0
            docker_("rm", cid)
        erster = start("alt", images[0])
        assert erster.returncode == 0, erster.stderr
        result = start("neu", images[1])
        assert result.returncode == 1, result.stderr
        assert f"Rückfall auf {images[0]}" in result.stderr
        assert "alte Version läuft wieder" in result.stderr, result.stderr
        assert docker_("inspect", "-f", "{{.Config.Image}}", name).stdout.strip() == images[0]
        stand = docker_("run", "--rm", "-v", f"{name}-data:/d", "alpine:3", "cat", "/d/stand").stdout.strip()
        assert stand == "alt"
        assert docker_("container", "inspect", f"{name}-alt").returncode != 0
    finally:
        docker_("rm", "-f", name, f"{name}-alt")
        docker_("volume", "rm", f"{name}-data", f"{name}-data-vorher")
        docker_("rmi", *images)


@pruefung("Gleichlauf mit JavaScript", "tools/start-app.sh gleich (HKA-170)")
@js
def test_gleiches_start_app():
    assert (JS_ROOT / "tools/start-app.sh").exists(), "tools/start-app.sh fehlt in awp-hka-gold-js"
    assert (ROOT / "tools/start-app.sh").read_bytes() == (JS_ROOT / "tools/start-app.sh").read_bytes(), (
        "tools/start-app.sh weicht ab"
    )
