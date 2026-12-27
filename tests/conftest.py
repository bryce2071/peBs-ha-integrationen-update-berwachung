"""Tests ohne Home Assistant: Das Paket wird ohne seine ``__init__.py`` geladen."""

import sys
import types
from pathlib import Path

PAKET = Path(__file__).resolve().parent.parent / "custom_components" / "pebs_update_ueberwachung"
paket = types.ModuleType("pebs_update_ueberwachung")
paket.__path__ = [str(PAKET)]
sys.modules.setdefault("pebs_update_ueberwachung", paket)
