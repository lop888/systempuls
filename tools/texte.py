"""Baut translations/ aus den Texten des Main und der Module zusammen.

Home Assistant will alle Texte einer Integration in einer Datei je Sprache haben. Damit
trotzdem jedes Modul seine Texte bei sich hat, liegen sie dort in texte.json, und dieses
Werkzeug setzt sie zusammen. In translations/ wird nichts von Hand geändert.

    python3 -I tools/texte.py              neu zusammensetzen
    python3 -I tools/texte.py --pruefen    nur nachsehen, ob alles auf dem Stand ist
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

INTEGRATION = Path(__file__).resolve().parent.parent / "custom_components/systempuls"
ZIEL = INTEGRATION / "translations"


def lesen(datei: Path) -> dict:
    return json.loads(datei.read_text("utf-8"))


def module() -> list[tuple[dict, Path]]:
    """Alle mitgelieferten Module in ihrer Reihenfolge: (Manifest, Ordner)."""
    alle = [(lesen(m), m.parent) for m in (INTEGRATION / "module").glob("*/modul.json")]
    return sorted(alle, key=lambda x: (x[0]["reihe"], x[0]["id"]))


def _dialog(manifest: dict, eigen: dict, vorlage: dict) -> dict:
    """Die Texte der Dialoge eines Moduls: Gemeinsames vom Main, der Rest vom Modul."""
    hinweis = f" {eigen['hinweis']}" if "hinweis" in eigen else ""
    ziel = manifest.get("ziel")
    felder = {"werte": vorlage["werte"]}
    if ziel and not ziel["eigener_schritt"]:
        felder = {ziel["feld"]: eigen["ziel"], **felder}
    neu = {
        "title": eigen["modul"],
        "description": vorlage["neu"] + hinweis,
        "data": felder,
    }
    aendern = {
        "title": eigen["modul"],
        "description": vorlage["aendern"] + hinweis,
        "data": felder,
    }
    schritte = {"user": neu, "reconfigure": aendern}
    if ziel and ziel["eigener_schritt"]:
        mit_ziel = f"{eigen['modul']} {{ziel}}"
        schritte = {
            "user": {"title": eigen["modul"], "data": {ziel["feld"]: eigen["ziel"]}},
            "werte": {**neu, "title": mit_ziel},
            "reconfigure": {**aendern, "title": mit_ziel},
        }
    return {
        "entry_type": eigen["modul"],
        "initiate_flow": {
            "user": eigen["hinzufuegen"],
            "reconfigure": vorlage["auswaehlen"],
        },
        "step": schritte,
        "error": {**vorlage["error"], **eigen.get("fehler", {})},
        "abort": vorlage["abort"],
    }


def _entitaeten(manifest: dict, eigen: dict) -> dict[str, dict]:
    erg: dict[str, dict] = {"sensor": {}, "binary_sensor": {}}
    for wert in manifest.get("werte", ()):
        key = wert["key"]
        text = {"name": eigen.get("namen", {}).get(key, eigen["werte"][key])}
        if attribute := eigen.get("attribute", {}).get(key):
            text["state_attributes"] = {k: {"name": v} for k, v in attribute.items()}
        art = "binary_sensor" if wert.get("binaer") else "sensor"
        erg[art][f"{manifest['id']}_{key}"] = text
    return erg


def zusammensetzen(sprache: str) -> dict:
    main = lesen(INTEGRATION / "main/texte.json")[sprache]
    erg = {k: main[k] for k in ("config", "options")}
    erg["config_subentries"] = {}
    erg["selector"] = {"module": {"options": {}}}
    erg["entity"] = {"sensor": {}, "binary_sensor": {}}
    for manifest, ordner in module():
        eigen, nr = lesen(ordner / "texte.json")[sprache], manifest["id"]
        if manifest.get("werte"):
            erg["config_subentries"][nr] = _dialog(manifest, eigen, main["modul"])
            erg["selector"]["module"]["options"][nr] = eigen["name"]
            erg["selector"][f"werte_{nr}"] = {"options": eigen["werte"]}
            for art, texte in _entitaeten(manifest, eigen).items():
                erg["entity"][art] |= texte
        if manifest["einbindung"] == "einstellung":
            for feld in manifest["einstellungen"]:
                text = eigen["einstellungen"][feld["key"]]
                for schritt in (
                    erg["config"]["step"]["user"],
                    erg["options"]["step"]["init"],
                ):
                    schritt["data"][feld["key"]] = text["name"]
                    if "hilfe" in text:
                        hilfen = schritt.setdefault("data_description", {})
                        hilfen[feld["key"]] = text["hilfe"]
                if "optionen" in text:
                    erg["selector"][feld["key"]] = {"options": text["optionen"]}
    for bereich in ("issues", "exceptions"):
        if bereich in main:
            erg[bereich] = main[bereich]
    return erg


def main() -> int:
    pruefen, alt = "--pruefen" in sys.argv, []
    sprachen = sorted(lesen(INTEGRATION / "main/texte.json"))
    for sprache in sprachen:
        text = json.dumps(zusammensetzen(sprache), ensure_ascii=False, indent=2) + "\n"
        datei = ZIEL / f"{sprache}.json"
        if datei.exists() and datei.read_text("utf-8") == text:
            continue
        alt.append(sprache)
        if not pruefen:
            datei.write_text(text, "utf-8")
    print(f"{len(sprachen)} Sprachen, {'veraltet' if pruefen else 'erneuert'}: {alt}")
    return bool(pruefen and alt)


if __name__ == "__main__":
    sys.exit(main())
