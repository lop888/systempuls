"""Von 0.3.9 auf diese Fassung und wieder zurück, in einem echten Home Assistant.

    python tests_extern/umstieg.py <Ordner von 0.3.9>/custom_components/systempuls

Geprüft wird, was ein Nutzer dabei verlieren könnte: Module, Einstellungen, Entitäten mit
eigenen Namen, der 7-Tage-Verlauf und „Unsauber beendet“.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER), str(HIER.parent), str(HIER.parent / "tests")]
from echtes_ha import DOMAIN, HA, warte_bis

NEU = HIER.parent / "custom_components/systempuls"
ERGEBNIS: list[tuple[str, bool]] = []
FEST = (
    "entity_id",
    "unique_id",
    "name",
    "icon",
    "disabled_by",
    "config_subentry_id",
    "device_id",
    "translation_key",
)


def pruefe(was: str, gut: bool, dazu: object = "") -> None:
    ERGEBNIS.append((was, bool(gut)))
    print(
        f"{'ok    ' if gut else 'FEHLER'} {was}{'' if gut else f': {dazu}'}", flush=True
    )


def fest(entitaeten: dict) -> dict:
    return {k: {f: e.get(f) for f in FEST} for k, e in entitaeten.items()}


def eintrag(ha: HA) -> dict:
    alle = ha.gespeichert("core.config_entries")["entries"]
    return next(e for e in alle if e["domain"] == DOMAIN)


async def werte_von(ha: HA) -> dict[str, str]:
    """Zustände aller Entitäten, die der Nutzer nicht abgeschaltet hat."""
    aus = {n for n, e in (await ha.entitaeten()).items() if e["disabled_by"]}
    return {n: s for n, s in (await ha.zustaende()).items() if n not in aus}


async def cpu_laeuft(rechner) -> None:
    """Sonst stünden die Zähler still, und es gäbe keine Auslastung."""
    datei, nr = rechner.wurzel / "proc/stat", 0
    while True:
        nr += 1
        echt, rechner.wurzel = rechner.wurzel, rechner.wurzel / "neu"
        rechner.cpu(belegt=1000 + 30 * nr, leer=9000 + 70 * nr)
        rechner.wurzel = echt
        (echt / "neu/proc/stat").replace(datei)
        await asyncio.sleep(1)


async def alles_da(ha: HA, ausser: tuple[str, ...] = ()) -> dict[str, str]:
    """Warten, bis jede Entität einen Messwert hat."""

    async def da():
        z = await werte_von(ha)
        offen = [n for n, s in z.items() if s in ("unavailable", "unknown", "<weg>")]
        return (
            z if not [n for n in offen if not n.startswith(ausser or ("-",))] else None
        )

    try:
        return await warte_bis(da, 40)
    except TimeoutError:
        z = await werte_von(ha)
        return {
            n: s for n, s in z.items() if s in ("unavailable", "unknown", "<weg>")
        } | {"FEHLT": "ja"}


async def einrichten(ha: HA) -> None:
    """So, wie es ein Nutzer von 0.3.9 hat: alle Module, alle Werte, eigene Namen."""
    fluss = "/api/config/config_entries/flow"
    module = ["ram", "cpu", "temperatur", "datentraeger", "netzwerk", "laufzeit"]
    angaben = {"name": "HA-Server", "intervall": 10, "module": module, "board": "vital"}
    f = await ha.dialog(fluss, DOMAIN, angaben)
    assert f["type"] == "create_entry", f
    nr = (await ha.eintrag())["entry_id"]
    unter = "/api/config/config_entries/subentries/flow"
    nvme = {
        "fuehler": "hwmon:nvme:Composite",
        "werte": ["aktuell", "max_7_tage", "min_7_tage"],
    }
    f = await ha.dialog(unter, [nr, "temperatur"], nvme)
    assert f["type"] == "create_entry", f
    for sub in await ha.ruf("config_entries/subentries/list", entry_id=nr):
        if sub["subentry_type"] == "temperatur":
            continue

        def alle_haken(f):
            feld = next(x for x in f["data_schema"] if x["name"] == "werte")
            optionen = feld["selector"]["select"]["options"]
            return {
                "werte": [o if isinstance(o, str) else o["value"] for o in optionen]
            }

        f = await ha.dialog(
            unter,
            [nr, sub["subentry_type"]],
            alle_haken,
            subentry_id=sub["subentry_id"],
        )
        assert f["reason"] == "reconfigure_successful", f
    await alles_da(ha)
    namen = await ha.entitaeten()
    erste, zweite, dritte = sorted(namen)[:3]
    aendern = "config/entity_registry/update"
    await ha.ruf(aendern, entity_id=erste, name="Mein Name", icon="mdi:star")
    await ha.ruf(aendern, entity_id=zweite, new_entity_id="sensor.eigene_nummer")
    await ha.ruf(aendern, entity_id=dritte, disabled_by="user")


def verlauf_faelschen(ha: HA) -> dict:
    """Ein paar Tage Verlauf, als liefe das schon länger."""
    import time

    datei = ha.ordner / ".storage" / f"{DOMAIN}.{eintrag(ha)['entry_id']}"
    alles = json.loads(datei.read_text("utf-8"))
    jetzt = int(time.time() // 3600)
    for stunden in alles["data"]["verlauf"].values():
        for vor in range(1, 100):
            t = (jetzt - vor) * 3600 + 60.5
            stunden[str(jetzt - vor)] = [20.0 + vor / 10, t, 60.0 + vor / 10, t + 5]
    datei.write_text(json.dumps(alles), "utf-8")
    return alles["data"]["verlauf"]


async def lauf(alt: Path, ordner: Path) -> None:
    from conftest import Rechner

    rechner = Rechner(ordner / "rechner")
    for nr in range(2):
        rechner.datei(
            f"sys/devices/system/cpu/cpu{nr}/cpufreq/scaling_cur_freq", "1200000\n"
        )
    ha = HA(ordner / "config", wurzel=rechner.wurzel)
    laeuft = asyncio.create_task(cpu_laeuft(rechner))  # noqa: F841 - nur festhalten

    print("== 0.3.9 einrichten")
    ha.einspielen(alt)
    async with ha:
        await einrichten(ha)
        await ha.stoppen()
    verlauf = verlauf_faelschen(ha)
    async with ha:
        vorher, werte = await ha.entitaeten(), await alles_da(ha)
        await ha.stoppen()
    e_vorher = eintrag(ha)
    print(f"   {len(vorher)} Entitäten, {len(e_vorher['subentries'])} Module")
    maximum = {n: w for n, w in werte.items() if "max_7" in n}

    print("== Update auf die neue Fassung")
    ha.log.unlink()
    ha.einspielen(NEU)
    async with ha:
        werte = await alles_da(ha)
        pruefe("alle Entitäten haben Messwerte", "FEHLT" not in werte, werte)
        jetzt = await ha.entitaeten()
        pruefe("Entitäten unverändert, auch eigene Namen", fest(jetzt) == fest(vorher))
        pruefe(
            "7-Tage-Maximum bleibt",
            maximum == {n: werte.get(n) for n in maximum},
            (maximum, werte),
        )
        z = [n for n in werte if "unsauber" in n]
        pruefe(
            "kein Fehlalarm „Unsauber beendet“", all(werte[n] == "off" for n in z), z
        )
        # Einmal benutzen, was neu ist
        sprache = {"sprache": "de"}
        nr = (await ha.eintrag())["entry_id"]
        unter = await ha.ruf("config_entries/subentries/list", entry_id=nr)
        cpu = next(s for s in unter if s["subentry_type"] == "cpu")["subentry_id"]
        await ha.ruf("systempuls/tun", was="deaktivieren", platz=cpu, **sprache)
        await asyncio.sleep(1)
        cpu_ist = {s for n, s in (await werte_von(ha)).items() if "_cpu_" in n}
        pruefe(
            "deaktiviertes Modul ist nicht verfügbar",
            cpu_ist == {"unavailable"},
            cpu_ist,
        )
        await ha.stoppen()
    pruefe("keine Fehler im Log", not ha.fehler_im_log(), ha.fehler_im_log())
    e = eintrag(ha)
    pruefe(
        "Module und Einstellungen unverändert",
        e["subentries"] == e_vorher["subentries"],
    )
    rest = {k: v for k, v in e["options"].items() if k != "deaktiviert"}
    pruefe(
        "Optionen: nur „deaktiviert“ kommt dazu",
        rest == e_vorher["options"],
        e["options"],
    )
    pruefe("Version des Eintrags gleich", e["version"] == e_vorher["version"])
    neu = ha.gespeichert(f"{DOMAIN}.{e['entry_id']}")
    gut = all(
        neu["verlauf"][f][s] == w
        for f in verlauf
        for s, w in list(verlauf[f].items())[:-1]
    )
    pruefe("Verlauf vollständig in der Speicherdatei", gut)

    print("== Zurück auf 0.3.9")
    ha.log.unlink()
    ha.einspielen(alt)
    async with ha:
        werte = await alles_da(ha)
        pruefe(
            "0.3.9 läuft wieder, alle Entitäten haben Messwerte",
            "FEHLT" not in werte,
            werte,
        )
        pruefe("Entitäten unverändert", fest(await ha.entitaeten()) == fest(vorher))
        pruefe("7-Tage-Maximum bleibt", maximum == {n: werte.get(n) for n in maximum})
        await ha.stoppen(hart=True)  # Stromausfall
    pruefe("keine Fehler im Log", not ha.fehler_im_log(), ha.fehler_im_log())

    print(
        "== Stromausfall unter 0.3.9, Start mit der neuen Fassung, mit einer Erweiterung"
    )
    ha.log.unlink()
    ha.einspielen(NEU)
    beispiel = HIER.parent / "beispiel/custom_components"
    shutil.copytree(beispiel, ha.ordner / "custom_components", dirs_exist_ok=True)
    async with ha:
        werte = await alles_da(
            ha, ausser=("sensor.ha_server_cpu", "sensor.eigene_nummer")
        )
        pruefe(
            "„Unsauber beendet“ schlägt an",
            [w for n, w in werte.items() if "unsauber" in n] == ["on"],
            werte,
        )
        # Die Ampel andocken, wie über die Verwaltungsseite
        sprache = {"sprache": "de"}
        stand = await ha.meldung("systempuls/uebersicht", **sprache)
        ampel = next(m for m in stand["verfuegbar"] if m["modul"] == "ampel")
        await ha.ruf(
            "systempuls/tun",
            was="freigeben",
            name="ampel",
            pruefsumme=ampel["pruefsumme"],
            **sprache,
        )
        formular = await ha.ruf("systempuls/formular", modul="ampel", **sprache)
        await ha.ruf(
            "systempuls/speichern",
            modul="ampel",
            werte=["belastung", "stufe"],
            einstellungen={e["key"]: e["wert"] for e in formular["einstellungen"]},
            **sprache,
        )

        async def liefert():
            z = await werte_von(ha)
            return [w for n, w in z.items() if "belastung" in n and w[0].isdigit()]

        pruefe("die Erweiterung liefert Werte", await warte_bis(liefert, 30))
        await ha.stoppen()
    pruefe("keine Fehler im Log", not ha.fehler_im_log(), ha.fehler_im_log())

    print("== Zurück auf 0.3.9, die Erweiterung ist noch angedockt")
    ha.log.unlink()
    ha.einspielen(alt)
    async with ha:
        e = await ha.eintrag()
        pruefe("0.3.9 startet nicht", e["state"] != "loaded", e["state"])
        nr = e["entry_id"]
        unter = await ha.ruf("config_entries/subentries/list", entry_id=nr)
        fremd = [s for s in unter if s["title"].startswith("Belastungsampel")]
        pruefe("genau ein fremder Untereintrag", len(fremd) == 1, unter)
        await ha.ruf(
            "config_entries/subentries/delete",
            entry_id=nr,
            subentry_id=fremd[0]["subentry_id"],
        )
        await ha.rest(f"/api/config/config_entries/entry/{nr}/reload", {})
        werte = await alles_da(ha)
        pruefe("nach dem Löschen läuft es wieder", "FEHLT" not in werte, werte)
        jetzt = {n: w for n, w in fest(await ha.entitaeten()).items() if n in vorher}
        pruefe("Entitäten unverändert", jetzt == fest(vorher))
        await ha.stoppen()


def main() -> int:
    ordner = Path(tempfile.mkdtemp(prefix="umstieg_"))
    try:
        asyncio.run(lauf(Path(sys.argv[1]).resolve(), ordner))
    finally:
        if "--behalten" in sys.argv:
            print(ordner)
        else:
            shutil.rmtree(ordner, ignore_errors=True)
    schlecht = [w for w, gut in ERGEBNIS if not gut]
    print(f"{len(ERGEBNIS)} Prüfungen, {len(schlecht)} gescheitert")
    return bool(schlecht)


if __name__ == "__main__":
    sys.exit(main())
