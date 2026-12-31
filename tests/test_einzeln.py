"""Jedes mitgelieferte Modul für sich im echten Main, und alle zusammen.

Die Tests lesen aus modul.json, was zu prüfen ist. Ein neues Modul ist von selbst dabei.
"""

from __future__ import annotations

import asyncio
from collections import Counter

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from werkbank import Main, MockConfigEntry

from custom_components.systempuls.const import DOMAIN
from custom_components.systempuls.main.dialoge import MODULE
from custom_components.systempuls.main.einrichtung import Frage
from custom_components.systempuls.main.verwaltung import verzeichnis

ANDOCKBAR = [m for m, a in MODULE.items() if a.manifest.werte]


async def andocken(hass, namen) -> Main:
    """Module mit ihrem Vorschlag und allen Werten, die es hier gibt."""
    alle, unter = await verzeichnis(hass), []
    for name in namen:
        frage = Frage(hass, alle, alle.arten[name])
        sub = await frage.vorschlag()
        ziel = MODULE[name].manifest.ziel
        kann = await frage.kann(sub["data"][ziel.feld] if ziel else None)
        werte = [w.key for w in MODULE[name].manifest.werte if w.key in kann]
        unter.append({**sub, "data": {**sub["data"], "werte": werte}})
    entry = MockConfigEntry(
        domain=DOMAIN, title="Rechner", unique_id="lokal", subentries_data=unter
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return Main(hass, entry, None)


async def _zwei_messungen(m, rechner, freezer) -> None:
    """Auslastung und Raten gibt es erst ab der zweiten. Die Zähler laufen dabei weiter."""
    for sekunden in (6, 31):
        rechner.zeit = getattr(rechner, "zeit", 0) + sekunden
        rechner.cpu(belegt=1000 + 30 * rechner.zeit, leer=9000 + 70 * rechner.zeit)
        await m.weiter(freezer, sekunden)


def _fehlt(m) -> set[str]:
    eintraege = er.async_entries_for_config_entry(
        er.async_get(m.hass), m.entry.entry_id
    )
    zustaende = {e.entity_id: m.hass.states.get(e.entity_id) for e in eintraege}
    assert zustaende
    return {n for n, z in zustaende.items() if not z or z.state == "unavailable"}


@pytest.mark.pflicht(1)
@pytest.mark.parametrize("name", ANDOCKBAR)
async def test_modul_allein(hass, rechner, freezer, name) -> None:
    """Läuft ohne die anderen, liefert jeden angehakten Wert und besteht seinen Selbsttest."""
    m = await andocken(hass, [name])
    await _zwei_messungen(m, rechner, freezer)
    assert m.zustand(name) == "bereit"
    assert _fehlt(m) == set()
    geladen = {a.id for a in m.main.verzeichnis.arten.values() if a.klasse}
    assert geladen == {name}
    platz = m.platz(name)
    assert all(p.gut for p in await m.main.pruefen(platz))
    assert isinstance(await m.main.diagnose(platz), dict)
    assert isinstance(platz.block.ansicht(), list)


@pytest.mark.pflicht(17)
@pytest.mark.parametrize("name", ANDOCKBAR)
async def test_modul_an_und_aus(hass, rechner, freezer, name) -> None:
    """Zehnmal aus und wieder an. Danach dieselben Werte und nichts doppelt."""
    m = await andocken(hass, [name])
    platz = m.platz(name)
    for _ in range(10):
        await m.main.schalten(platz, an=False)
        assert platz.block is None and not any(m.main.takte._hoerer.values())
        await m.main.schalten(platz, an=True)
    await _zwei_messungen(m, rechner, freezer)
    assert m.zustand(name) == "bereit" and _fehlt(m) == set()
    assert not platz.reste


@pytest.mark.pflicht(20)
async def test_alle_zusammen(hass, rechner, freezer) -> None:
    """Alle laufen, eins wird neu gestartet und eins entfernt, der Rest merkt nichts."""
    m = await andocken(hass, ANDOCKBAR)
    await _zwei_messungen(m, rechner, freezer)
    assert {m.zustand(n) for n in ANDOCKBAR} == {"bereit"} and _fehlt(m) == set()
    bloecke = {n: m.platz(n).block for n in ANDOCKBAR}
    erstes, zweites, *rest = ANDOCKBAR
    await m.main.neustarten(m.platz(erstes))
    hass.config_entries.async_remove_subentry(m.entry, m.platz(zweites).key)
    await m.warten()
    assert all(m.platz(n).block is bloecke[n] for n in rest)
    await _zwei_messungen(m, rechner, freezer)
    assert _fehlt(m) == set()


@pytest.mark.pflicht(10)
@pytest.mark.parametrize("name", ANDOCKBAR)
async def test_programmfehler_in_einem_modul(
    hass, rechner, freezer, monkeypatch, name
) -> None:
    """In 0.3.9 fielen dabei alle Werte aus. Jetzt nur die dieses Moduls."""
    m = await andocken(hass, ANDOCKBAR)
    await _zwei_messungen(m, rechner, freezer)

    def kaputt(self):
        raise TypeError("Programmfehler")

    monkeypatch.setattr(type(m.platz(name).block), "lesen", kaputt)
    rechner.zeit += 1000
    rechner.cpu(belegt=100_000, leer=200_000)
    await m.weiter(freezer, 31)
    assert m.zustand(name) == "gestoert programmfehler"
    andere = Counter(m.zustand(n) for n in ANDOCKBAR if n != name)
    assert andere == {"bereit": len(ANDOCKBAR) - 1}
    betroffen = m.platz(name).key
    registry = er.async_get(hass)
    assert {registry.async_get(n).config_subentry_id for n in _fehlt(m)} <= {betroffen}


async def test_keine_faeden_uebrig(hass, rechner) -> None:
    import threading

    vorher = threading.active_count()
    m = await andocken(hass, ANDOCKBAR)
    for _ in range(20):
        await m.runde()
    assert await hass.config_entries.async_unload(m.entry.entry_id)
    await asyncio.sleep(0.05)
    assert sum(f.name == DOMAIN for f in threading.enumerate()) == 0
    assert threading.active_count() <= vorher + 8  # die von Home Assistant selbst
