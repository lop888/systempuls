"""Konstanten für Systempuls."""

DOMAIN = "systempuls"

CONF_INTERVALL = "intervall"
CONF_MODULE = "module"
CONF_WERTE = "werte"
CONF_FUEHLER = "fuehler"
CONF_ZIEL = "ziel"  # Laufwerk oder Netzwerkanschluss
CONF_BOARD = "board"

INTERVALL_STANDARD = 30
INTERVALL_MIN = 10
INTERVALL_MAX = 3600

FENSTER_STUNDEN = 168  # 7 Tage

# °C; was ein Fühler außerhalb davon meldet, zählt nicht. Im Verlauf können die Grenzen
# selbst stehen, denn 199,96 wird auf 200,0 gerundet
GRAD_MIN = -60
GRAD_MAX = 200

BOARD_AUS = "aus"
BOARD_KARTE = "karte"  # nur als Karte, ohne Seite in der Seitenleiste
# Reihenfolge wie in www/systempuls-board.js
BOARD_DESIGNS = [
    "klar",
    "vital",
    "armaturen",
    "tafel",
    "plan",
    "zeitung",
    "terminal",
    "aquarium",
]
