"""Testumgebung der Seitenprüfung (HKA-81): Bericht „Prüfbericht Seiten“ und ein Browser für alle Prüfungen."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # tools/tests/common.py, report.py

import pruefer  # noqa: E402


def pytest_configure(config):
    from report import register

    register(config, "Prüfbericht Seiten", "seiten")


@pytest.fixture(scope="session")
def browser():
    with pruefer.browser() as b:
        yield b
