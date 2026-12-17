"""Weg zum Adapter-Dienst: HTTP im Betrieb, feste Testdaten im Entwicklungsmodus (06 §7, §8)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

import httpx

from ..context import current_assertion, current_request_id, current_user
from ..errors import AdapterError
from ..httpclient import SharedHttp

ADAPTERS = Path(__file__).parent  # Testdaten: adapters/<system>/fixtures/<sub>.json
# Allgemeine Fehlertypen (für alle Systeme). Bedeutung und typische Reaktion: sdk/README.md und die README je System.
BACKEND_UNAVAILABLE = "backend-unavailable"  # Adapter nicht erreichbar oder Antwort ohne eigenen type
BACKEND_TIMEOUT = "backend-timeout"  # Adapter antwortet nicht rechtzeitig
CONTRACT_VIOLATION = "contract-violation"  # Antwort passt nicht zur Beschreibung
NOT_IMPLEMENTED = "not-implemented"  # im Entwicklungsmodus (Testdaten) nicht verfügbar
NO_USER_CONTEXT = "no-user-context"  # Aufruf außerhalb einer Anfrage einer angemeldeten Person (Programmierfehler)
DOWNLOAD_TOO_LARGE = "download-too-large"  # Download größer als max_bytes (Grenze der App)
SCOPE_NOT_GRANTED = "scope-not-granted"  # der App fehlt das Recht im Manifest (Plattform-Prüfung im Adapter)

# Arten (sdk/README.md, „Fehler: Standard“). Jeder andere type ist fachlich, auch ein unbekannter.
TECHNICAL_TYPES = frozenset({BACKEND_UNAVAILABLE, BACKEND_TIMEOUT, CONTRACT_VIOLATION})
CALL_TYPES = frozenset({NO_USER_CONTEXT, NOT_IMPLEMENTED, DOWNLOAD_TOO_LARGE, SCOPE_NOT_GRANTED})

# Wartezeiten auf den Adapter (HKA-172): länger als im Adapter (lesen 6 s, Dateien 25 s), damit dessen Fehler mit
# Vorgangsnummer ankommt, und kürzer als im Gateway (30 s), damit die App ihre eigene Seite zeigen kann.
# Jeder Aufruf gibt seine Zeitgrenze selbst mit (`timeout=`); der HTTP-Client ist geteilt (HKA-162).
READ_TIMEOUT_SECONDS = 8.0  # get
FILE_TIMEOUT_SECONDS = 28.0  # send, put_bytes, get_bytes, open_stream (z. B. ZIP)
CONNECT_TIMEOUT_SECONDS = 5.0  # open_stream: Verbindungsaufbau


def category(err: AdapterError) -> str:
    """Art eines Fehlers: ``"technical"``, ``"call"`` oder ``"domain"`` (fachlich)."""
    if err.type in TECHNICAL_TYPES:
        return "technical"
    if err.type in CALL_TYPES:
        return "call"
    return "domain"

# detail nur für Logs (Regel 4 in sdk/README.md); ohne Antwort vom Adapter bleibt detail leer.
_NO_USER = "Aufruf außerhalb einer Anfrage einer angemeldeten Person."
_DEV_ONLY = "Im Entwicklungsmodus ohne Adapter nicht verfügbar (Gateway-Testbetrieb nötig)."


class Transport(Protocol):
    async def get(self, path: str, params: dict[str, str] | None) -> Any: ...
    async def send(self, method: str, path: str, body: Any | None = None) -> None: ...
    async def put_bytes(self, path: str, data: bytes) -> None: ...
    async def get_bytes(self, path: str, *, max_bytes: int) -> bytes: ...
    async def open_stream(self, path: str) -> AdapterStream: ...
    async def aclose(self) -> None: ...


class AdapterStream:
    """Antwortinhalt des Adapters zum Durchreichen (z. B. ``StreamingResponse(stream, …)``), ohne ihn ganz zu laden.

    Fehler des Adapters kommen schon beim Öffnen als :class:`AdapterError`, also bevor die App antwortet.
    Der Strom schließt sich am Ende selbst; bricht die App vorher ab, ``await stream.aclose()`` aufrufen
    (z. B. ``background=BackgroundTask(stream.aclose)``). Mehrfaches Schließen schadet nicht. Geschlossen wird nur die
    Antwort (und damit die Verbindung): den HTTP-Client teilt sich das ganze SDK (HKA-162).
    """

    def __init__(self, response: httpx.Response) -> None:
        self._response = response
        self._closed = False

    async def __aiter__(self):
        try:
            async for chunk in self._response.aiter_bytes():
                yield chunk
        finally:
            await self.aclose()

    async def aclose(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self._response.aclose()


class HttpTransport:
    def __init__(self, base_url: str, http: SharedHttp | None = None) -> None:
        self._base = base_url.rstrip("/")
        # Ein Client für alle Aufrufe zum Adapter (HKA-162), nicht einer je Aufruf; `Adapters.aclose()` schließt ihn.
        self._http = http or SharedHttp(lambda: httpx.AsyncClient(follow_redirects=False))

    async def aclose(self) -> None:
        await self._http.aclose()

    async def put_bytes(self, path: str, data: bytes) -> None:
        await self._file_request("PUT", path, data=data)

    async def get_bytes(self, path: str, *, max_bytes: int) -> bytes:
        if max_bytes < 0:
            raise ValueError("max_bytes muss nichtnegativ sein.")
        return await self._file_request("GET", path, max_bytes=max_bytes)

    async def _file_request(self, method: str, path: str, *, data: bytes | None = None,
                            max_bytes: int = 0) -> bytes:
        token = current_assertion.get()
        if token is None:
            raise AdapterError(500, NO_USER_CONTEXT, _NO_USER)
        request_id = current_request_id.get()
        headers = {"Authorization": f"Bearer {token}"}
        if request_id:
            headers["X-Request-Id"] = request_id
        if method == "PUT":
            headers["Content-Type"] = "application/octet-stream"
        try:
            client = self._http.client()
            async with client.stream(method, self._base + path, headers=headers, content=data,
                                     timeout=FILE_TIMEOUT_SECONDS) as response:
                if not response.is_success:
                    await response.aread()
                    raise _problem(response)
                if response.status_code != (204 if method == "PUT" else 200):
                    raise AdapterError(502, CONTRACT_VIOLATION, "", request_id)
                if method == "PUT":
                    return b""  # 204 has no JSON body.
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(body) + len(chunk) > max_bytes:
                        raise AdapterError(413, DOWNLOAD_TOO_LARGE, f"mehr als max_bytes={max_bytes}", request_id)
                    body.extend(chunk)
                return bytes(body)
        except httpx.TimeoutException:
            raise AdapterError(504, BACKEND_TIMEOUT, "", request_id) from None
        except httpx.HTTPError:
            raise AdapterError(503, BACKEND_UNAVAILABLE, "", request_id) from None

    async def open_stream(self, path: str) -> AdapterStream:
        """GET mit gestreamter Antwort (200), z. B. ZIP eines Ordners. Ohne Obergrenze; Verbindung 5 s, sonst 28 s."""
        token = current_assertion.get()
        if token is None:
            raise AdapterError(500, NO_USER_CONTEXT, _NO_USER)
        request_id = current_request_id.get()
        headers = {"Authorization": f"Bearer {token}"}
        if request_id:
            headers["X-Request-Id"] = request_id
        client = self._http.client()
        try:
            response = await client.send(
                client.build_request("GET", self._base + path, headers=headers,
                                     timeout=httpx.Timeout(FILE_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS)),
                stream=True)
        except httpx.TimeoutException:
            raise AdapterError(504, BACKEND_TIMEOUT, "", request_id) from None
        except httpx.HTTPError:
            raise AdapterError(503, BACKEND_UNAVAILABLE, "", request_id) from None
        if response.status_code != 200:
            await response.aread()
            await response.aclose()
            if not response.is_success:
                raise _problem(response)
            raise AdapterError(502, CONTRACT_VIOLATION, "", request_id)
        return AdapterStream(response)

    async def get(self, path: str, params: dict[str, str] | None) -> Any:
        token = current_assertion.get()
        if token is None:
            raise AdapterError(500, NO_USER_CONTEXT, _NO_USER)
        headers = {"Authorization": f"Bearer {token}"}
        if request_id := current_request_id.get():
            headers["X-Request-Id"] = request_id
        try:
            # keine automatische Wiederholung
            response = await self._http.client().get(self._base + path, params=params, headers=headers,
                                                    timeout=READ_TIMEOUT_SECONDS)
        except httpx.TimeoutException:
            raise AdapterError(504, BACKEND_TIMEOUT, "", request_id) from None
        except httpx.HTTPError:
            raise AdapterError(503, BACKEND_UNAVAILABLE, "", request_id) from None
        if response.is_success:
            return response.json()
        raise _problem(response)


    async def send(self, method: str, path: str, body: Any | None = None) -> None:
        """POST/DELETE ohne Antwortinhalt (201 oder 204), z. B. Ordner anlegen, verschieben, löschen."""
        token = current_assertion.get()
        if token is None:
            raise AdapterError(500, NO_USER_CONTEXT, _NO_USER)
        headers = {"Authorization": f"Bearer {token}"}
        request_id = current_request_id.get()
        if request_id:
            headers["X-Request-Id"] = request_id
        try:
            # keine Wiederholung
            response = await self._http.client().request(method, self._base + path, headers=headers, json=body,
                                                        timeout=FILE_TIMEOUT_SECONDS)
        except httpx.TimeoutException:
            raise AdapterError(504, BACKEND_TIMEOUT, "", request_id) from None
        except httpx.HTTPError:
            raise AdapterError(503, BACKEND_UNAVAILABLE, "", request_id) from None
        if not response.is_success:
            raise _problem(response)
        if response.status_code not in (201, 204):
            raise AdapterError(502, CONTRACT_VIOLATION, "", request_id)


class FixtureTransport:
    """Feste Testdaten aus `adapters/<system>/fixtures/<sub>.json`; unbekannte Person: leere Liste.

    Raumzeit hat keine Daten je Person: dort gelten für alle `raumzeit/fixtures/testdaten.json` (wie `FakeRaumzeit`).
    """

    async def aclose(self) -> None:
        return None  # kein Client

    async def put_bytes(self, path: str, data: bytes) -> None:
        raise AdapterError(501, NOT_IMPLEMENTED, _DEV_ONLY)

    async def get_bytes(self, path: str, *, max_bytes: int) -> bytes:
        raise AdapterError(501, NOT_IMPLEMENTED, _DEV_ONLY)

    async def open_stream(self, path: str) -> AdapterStream:
        raise AdapterError(501, NOT_IMPLEMENTED, _DEV_ONLY)

    async def send(self, method: str, path: str, body: Any | None = None) -> None:
        raise AdapterError(501, NOT_IMPLEMENTED, _DEV_ONLY)

    async def get(self, path: str, params: dict[str, str] | None) -> Any:
        if path.startswith("/bwsync/"):
            raise AdapterError(501, NOT_IMPLEMENTED, _DEV_ONLY)
        user = current_user.get()
        if user is None:
            raise AdapterError(500, NO_USER_CONTEXT, _NO_USER)
        if path == "/v1/noten/me/grades":
            file = ADAPTERS / "noten" / "fixtures" / f"{user.sub}.json"
            data = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {"items": []}
            if params and params.get("semester"):
                data = {"items": [g for g in data["items"] if g["semester"] == params["semester"]]}
            return data
        if path.startswith("/raumzeit/"):
            from .raumzeit.testing import FakeRaumzeit  # erst hier: testing braucht diesen Transport

            return await FakeRaumzeit().get(path, params)  # Testdaten aus raumzeit/fixtures/testdaten.json
        raise AdapterError(501, NOT_IMPLEMENTED, _DEV_ONLY)


def _problem(response: httpx.Response) -> AdapterError:
    try:
        body = response.json()
    except ValueError:
        body = {}
    if not isinstance(body, dict):
        body = {}
    # Ohne type: technisch. 504 heißt Zeitüberschreitung (auch zwischen Adapter und Fachsystem).
    fallback = BACKEND_TIMEOUT if response.status_code == 504 else BACKEND_UNAVAILABLE
    kind = str(body.get("type", "")).removeprefix("urn:hka:problem:") or fallback
    detail = str(body.get("detail") or "")
    return AdapterError(response.status_code, kind, detail, body.get("request_id"))
