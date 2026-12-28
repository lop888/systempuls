"""Board: Anmeldung bei Home Assistant und die mitgelieferten Dateien."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.setup import async_setup_component
from test_integration import auswaehlen, einrichten

import custom_components.systempuls as integration
from custom_components.systempuls.const import BOARD_DESIGNS

WWW = Path(integration.__file__).parent / "www"
DATEI = "/systempuls_static/systempuls-board.js"


@pytest.fixture
async def oberflaeche(hass) -> None:
    """So viel von der Oberfläche, wie das Board zum Anmelden braucht."""
    assert await async_setup_component(hass, "http", {})
    # Macht Home Assistant beim Start genauso, sonst käme danach kein Pfad mehr dazu
    hass.http.app._router.freeze = lambda: None
    hass.data[frontend.DATA_EXTRA_MODULE_URL] = frontend.UrlManager(
        lambda art, url: None, []
    )
    hass.config.components.add("frontend")


async def board(hass, entry, wert):
    """Wie „Konfigurieren“ in der Oberfläche."""
    flows = hass.config_entries.options
    f = await flows.async_init(entry.entry_id)
    f = await flows.async_configure(f["flow_id"], {"intervall": 30, "board": wert})
    assert f["type"] == "create_entry"
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


def seite(hass):
    panel = hass.data.get(frontend.DATA_PANELS, {}).get("systempuls")
    return panel and panel.config["design"]


def karten(hass):
    return [
        u for u in hass.data[frontend.DATA_EXTRA_MODULE_URL].urls if "systempuls" in u
    ]


async def test_board_waehlen(hass, rechner, oberflaeche, hass_client_no_auth) -> None:
    entry = await einrichten(hass)
    client = await hass_client_no_auth()
    assert entry.options["board"] == "aus"
    assert seite(hass) is None
    assert karten(hass) == []
    assert (await client.get(DATEI)).status == 404  # ohne Board kein Zugriff

    await board(hass, entry, "vital")
    assert seite(hass) == "vital"
    (url,) = karten(hass)
    assert re.fullmatch(re.escape(DATEI) + r"\?v=\d+\.\d+\.\d+", url)
    panel = hass.data[frontend.DATA_PANELS]["systempuls"]
    assert panel.config["_panel_custom"]["module_url"] == url
    assert (await client.get(url)).status == 200
    assert (await client.get(DATEI.replace("-board.js", ".py"))).status == 404

    await board(hass, entry, "zeitung")
    assert seite(hass) == "zeitung"
    assert karten(hass) == [url]

    await board(hass, entry, "karte")
    assert seite(hass) is None
    assert karten(hass) == [url]

    await board(hass, entry, "aus")
    assert karten(hass) == []
    await board(hass, entry, "klar")  # geht auch ein zweites Mal
    assert (seite(hass), karten(hass)) == ("klar", [url])


async def test_board_gleich_bei_der_einrichtung(hass, rechner, oberflaeche) -> None:
    flows = hass.config_entries.flow
    f = await flows.async_init("systempuls", context={"source": "user"})
    await flows.async_configure(
        f["flow_id"],
        {"name": "Kiste", "intervall": 60, "module": ["ram"], "board": "terminal"},
    )
    await hass.async_block_till_done()
    assert seite(hass) == "terminal"
    entry = hass.config_entries.async_entries("systempuls")[0]
    assert entry.options == {"intervall": 60, "board": "terminal"}


async def test_neuladen_laesst_das_board_stehen(hass, rechner, oberflaeche) -> None:
    """Sonst springt die offene Seite weg, sobald jemand ein Modul ändert."""
    entry = await einrichten(hass)
    await board(hass, entry, "klar")
    gemeldet = []
    hass.bus.async_listen(frontend.EVENT_PANELS_UPDATED, gemeldet.append)
    await auswaehlen(hass, entry, "ram", werte=["frei"])
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert seite(hass) == "klar"
    assert gemeldet == []


async def test_deaktivieren_und_entfernen(hass, rechner, oberflaeche) -> None:
    entry = await einrichten(hass)
    await board(hass, entry, "klar")
    schalten = hass.config_entries.async_set_disabled_by
    await schalten(entry.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert (seite(hass), karten(hass)) == (None, [])
    await schalten(entry.entry_id, None)
    await hass.async_block_till_done()
    assert seite(hass) == "klar"

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert (seite(hass), karten(hass)) == (None, [])


async def test_ohne_oberflaeche(hass, rechner) -> None:
    """Home Assistant ohne „frontend“: die Werte laufen, das Board fehlt eben."""
    entry = await einrichten(hass)
    await board(hass, entry, "klar")
    assert seite(hass) is None


async def test_alter_eintrag_ohne_board(hass, rechner, oberflaeche) -> None:
    """Aus Version 0.2 übernommen: kein Board, bis man eins wählt."""
    entry = await einrichten(hass)
    hass.config_entries.async_update_entry(entry, options={"intervall": 45})
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert seite(hass) is None
    f = await hass.config_entries.options.async_init(entry.entry_id)
    assert f["data_schema"]({}) == {"intervall": 45, "board": "aus"}


def test_dateien_vollstaendig() -> None:
    kern = (WWW / "systempuls-board.js").read_text("utf-8")
    liste = re.search(r"const DESIGNS = \{(.*?)\n\};", kern, re.DOTALL)
    assert re.findall(r"^  (\w+):", liste[1], re.MULTILINE) == BOARD_DESIGNS
    assert {p.stem for p in (WWW / "designs").iterdir()} == set(BOARD_DESIGNS)

    gebraucht = set()
    for name in BOARD_DESIGNS:
        text = (WWW / "designs" / f"{name}.js").read_text("utf-8")
        assert "export const stil" in text
        assert "export function bauen" in text
        for datei, rest in re.findall(r'"([\w-]+)\.woff2"(.*)', text):
            gebraucht.add(f"{datei}.woff2")
            if mehr := re.search(r'\}, "([a-z ]+)"\]', rest):
                gebraucht |= {f"{datei}-{teil}.woff2" for teil in mehr[1].split()}
    vorhanden = {p.name for p in (WWW / "schriften").glob("*.woff2")}
    assert gebraucht == vorhanden
    assert (WWW / "schriften" / "LIZENZ.txt").is_file()


def test_nichts_von_aussen() -> None:
    """Das Board lädt nichts aus dem Internet."""
    erlaubt = {
        "http://www.w3.org/2000/svg",  # Namensraum, wird nicht abgerufen
        "https://github.com/lop888/systempuls#board",  # Link im Karteneditor
    }
    for datei in WWW.rglob("*.js"):
        text = datei.read_text("utf-8")
        assert set(re.findall(r"https?://[^\s\"'`)]+", text)) <= erlaubt, datei.name
        assert "innerHTML" not in text or datei.name == "systempuls-board.js"
