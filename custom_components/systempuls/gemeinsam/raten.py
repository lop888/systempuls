"""Zuwachs je Sekunde aus zwei Zählerständen, für Laufwerke und Netzwerk."""

from __future__ import annotations

from typing import NamedTuple

MINDESTABSTAND = 0.5  # Sekunden; darunter gilt die letzte Rate weiter


class Stand(NamedTuple):
    """Zählerstände einer Messung, Grundlage der nächsten Rate."""

    zeit: float
    zaehler: tuple[int, ...]
    raten: list[float] | None  # daraus berechnet
    geraet: tuple[str | None, ...]  # nur gegen dasselbe Gerät darf man rechnen


class Raten:
    """Merkt sich den letzten Stand eines Geräts.

    Jede Abfrage holt ihn mit abholen() heraus und gibt ihn mit rechnen() zurück. Bricht
    sie dazwischen ab, ist er weg, und die nächste Rate fehlt: Über eine Lücke hinweg wäre
    sie falsch.
    """

    def __init__(self) -> None:
        self._stand: Stand | None = None

    def abholen(self) -> Stand | None:
        stand, self._stand = self._stand, None
        return stand

    def rechnen(
        self,
        alt: Stand | None,
        geraet: tuple[str | None, ...],
        zeit: float,
        zaehler: tuple[int, ...],
    ) -> list[float] | None:
        """Zuwachs je Sekunde seit der Messung davor.

        None beim ersten Mal, nach einer Lücke, nach einem Zählerreset und wenn
        inzwischen ein anderes Gerät dort steckt.
        """
        raten = None
        if alt and alt.geraet == geraet:
            zuwachs = [n - a for n, a in zip(zaehler, alt.zaehler, strict=True)]
            # Zuerst der Reset: Danach gilt die Rate von davor nicht mehr, auch nicht
            # für eine Doppelabfrage
            if min(zuwachs) >= 0:
                dauer = zeit - alt.zeit
                if dauer < MINDESTABSTAND:
                    self._stand = alt  # Doppelabfrage: zu kurz zum Messen
                    return alt.raten
                raten = [z / dauer for z in zuwachs]
        self._stand = Stand(zeit, zaehler, raten, geraet)
        return raten
