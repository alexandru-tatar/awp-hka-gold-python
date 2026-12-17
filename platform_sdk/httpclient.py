"""Ein langlebiger HTTP-Client je Prozess (HKA-162).

Jeder ``httpx.AsyncClient`` baut beim Anlegen einen eigenen SSL-Kontext mit dem ganzen Zertifikatspaket auf (rund
0,7 MiB in OpenSSL, nicht im Python-Heap). Wer je Aufruf einen Client anlegt, belegt diesen Speicher je Seitenaufruf neu,
und Pythons Speicherbereinigung sieht ihn nicht: In der Messung wuchs eine App bei jedem Seitenaufruf um 0,66 bis
0,69 MiB und wurde nach rund 600 Aufrufen vom Speicherlimit (512 MiB) beendet. Darum teilen sich Menü, JWKS und Adapter
einen Client. Zeitgrenzen gibt jeder Aufruf selbst mit (``timeout=``).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

import httpx


def _new_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(follow_redirects=False)


class SharedHttp:
    """Hält einen ``httpx.AsyncClient``: beim ersten Aufruf angelegt, bis :meth:`aclose` wiederverwendet.

    Der Client entsteht erst bei der ersten Anfrage, weil ``Portal`` beim Import der App angelegt wird, wenn noch keine
    Ereignisschleife läuft. Er gehört zu der Schleife, in der er angelegt wurde; läuft ein Aufruf in einer anderen
    (zum Beispiel ``asyncio.run`` in einem Test), entsteht ein neuer. Im Betrieb gibt es genau eine Schleife.
    """

    def __init__(self, factory: Callable[[], httpx.AsyncClient] | None = None) -> None:
        self._factory = factory or _new_client
        self._client: httpx.AsyncClient | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def client(self) -> httpx.AsyncClient:
        """Den gemeinsamen Client liefern (oder anlegen). Nur innerhalb einer laufenden Ereignisschleife aufrufen."""
        loop = asyncio.get_running_loop()
        if self._client is None or self._client.is_closed or self._loop is not loop:
            self._client, self._loop = self._factory(), loop
        return self._client

    async def aclose(self) -> None:
        """Den Client schließen (beim Herunterfahren). Mehrfaches Schließen schadet nicht; danach legt ``client()`` neu an."""
        client, self._client, self._loop = self._client, None, None
        if client is not None and not client.is_closed:
            await client.aclose()
