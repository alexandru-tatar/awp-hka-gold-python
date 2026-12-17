"""Clients für die Schnittstellen (06 §8).

Vorläufig von Hand geschrieben. Später erzeugt `tools/gen_clients.py` diesen Ordner
aus den OpenAPI-Dateien der Plattform. Ein Ordner je System: bwsync/, noten/, raumzeit/.
"""

from __future__ import annotations

from ..config import Config
from .bwsync import BwSyncClient
from .noten import NotenClient
from .raumzeit import RaumzeitClient
from .transport import FixtureTransport, HttpTransport


class Adapters:
    def __init__(self, config: Config) -> None:
        self._transport = HttpTransport(config.adapters_url) if config.adapters_url else FixtureTransport()
        self.noten = NotenClient(self._transport)
        self.bwsync = BwSyncClient(self._transport)
        self.raumzeit = RaumzeitClient(self._transport)

    async def aclose(self) -> None:
        """Den gemeinsamen HTTP-Client zu den Adaptern schließen (HKA-162); ``Portal.aclose()`` ruft das beim Beenden."""
        await self._transport.aclose()


__all__ = ["Adapters"]
