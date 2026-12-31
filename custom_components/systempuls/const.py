"""Konstanten für Systempuls."""

DOMAIN = "systempuls"

CONF_INTERVALL = "intervall"
CONF_MODULE = "module"
CONF_WERTE = "werte"
CONF_DEAKTIVIERT = "deaktiviert"  # vom Nutzer abgeschaltete Module
CONF_FREIGABEN = "freigaben"  # Erweiterung -> Prüfsumme der freigegebenen Dateien

INTERVALL_STANDARD = 30
INTERVALL_MIN = 10
INTERVALL_MAX = 3600
