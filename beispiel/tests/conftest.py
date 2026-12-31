"""Macht das Modul unter seinem echten Namen ladbar und holt die Hilfen von Systempuls."""

from pathlib import Path

import custom_components
from tests.conftest import (  # noqa: F401
    _eigene_integrationen,
    _main_ohne_fehler,
    rechner,
    werkbank,
)

HIER = Path(__file__).parents[1] / "custom_components"
custom_components.__path__ = [*custom_components.__path__, str(HIER)]
