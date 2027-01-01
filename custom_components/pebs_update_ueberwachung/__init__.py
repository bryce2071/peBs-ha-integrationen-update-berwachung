"""peBs Update-Überwachung – Neuerungen der installierten Integrationen, Karten und Apps, von Claude durchgesehen.

Home Assistant sammelt: installierte Pakete, neue Versionen mit Release-Notes (GitHub), Reparaturhinweise und
„veraltet“-Warnungen aus dem Protokoll. Eine geplante Claude-Aufgabe liest das, prüft es gegen die eigenen peBs-
Integrationen und speichert Vorschläge: was geändert werden muss und was sich lohnt. Installiert und geändert wird hier
nichts. Karte ``custom:pebs-update-ueberwachung-karte`` (wird auf allen Dashboards geladen), nur für Administratoren.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components import frontend, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import (
    DIENST_AKTUALISIEREN,
    DIENST_ANWEISUNG,
    DIENST_CODE_SUCHEN,
    DIENST_DATEN,
    DIENST_ASSISTENT_ENTSCHEIDEN,
    DIENST_ASSISTENT_OFFEN,
    DIENST_EINTRAG_ERLEDIGT,
    DIENST_GELESEN,
    DIENST_HINWEIS_ANTWORT,
    DIENST_OFFENE_PRUEFUNG,
    DIENST_PRUEFUNG_SPEICHERN,
    DOMAIN,
    KARTE_URL,
    NAME,
    SIGNAL_NEU,
    SPEICHER_VERSION,
    STATIC_URL,
    WS_ABO,
    WS_DATEN,
)
from .hinweise import ALIAS, STATUS
from .kern import Kern

PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

_KURZ = vol.All(cv.string, vol.Length(min=1, max=200))
SCHEMATA = {
    DIENST_ANWEISUNG: vol.Schema({}),
    DIENST_OFFENE_PRUEFUNG: vol.Schema({}),
    DIENST_AKTUALISIEREN: vol.Schema({}),
    DIENST_CODE_SUCHEN: vol.Schema({
        vol.Required("muster"): vol.All(cv.ensure_list, vol.Length(min=1, max=10),
                                        [vol.All(cv.string, vol.Length(min=4, max=100))])}),
    # Den Inhalt prüft logik.speichern und meldet Fehler je Eintrag
    DIENST_PRUEFUNG_SPEICHERN: vol.Schema({
        vol.Optional("eintraege", default=list): vol.All(cv.ensure_list, vol.Length(max=60)),
        vol.Optional("geprueft", default=list): vol.All(cv.ensure_list, vol.Length(max=200)),
        vol.Optional("lauf"): dict}),
    DIENST_DATEN: vol.Schema({vol.Optional("nummer"): vol.Coerce(int)}),
    DIENST_HINWEIS_ANTWORT: vol.Schema({
        vol.Required("id"): _KURZ, vol.Required("status"): vol.Any(vol.In([*STATUS, "spaeter", *ALIAS]), vol.Match(r"^eigen:\S.{0,79}$")),
        vol.Optional("spaeter"): vol.Any(None, "", lambda w: cv.date(w).isoformat())}),
    DIENST_GELESEN: vol.Schema({
        vol.Optional("ids", default=list): vol.All(cv.ensure_list, vol.Length(max=400), [_KURZ]),
        vol.Optional("alle", default=""): vol.In(["", "alle", "muss", "lohnt"]),
        vol.Optional("ungelesen", default=False): cv.boolean}),
    DIENST_EINTRAG_ERLEDIGT: vol.Schema({
        vol.Required("ziel"): _KURZ, vol.Optional("auftrag", default=""): cv.string,
        vol.Optional("grund", default=""): cv.string, vol.Optional("antwort", default=""): cv.string,
        vol.Optional("rueckgaengig", default=False): cv.boolean,
        vol.Optional("ziele", default=list): vol.All(cv.ensure_list, vol.Length(max=20), [_KURZ]),
    }, extra=vol.REMOVE_EXTRA),
    DIENST_ASSISTENT_OFFEN: vol.Schema({vol.Optional("mit_verworfen", default=False): cv.boolean}),
    DIENST_ASSISTENT_ENTSCHEIDEN: vol.Schema({
        vol.Required("gruppe"): vol.All(cv.string, vol.Length(max=40)),
        vol.Required("id"): vol.All(cv.string, vol.Length(max=160)),
        vol.Required("aktion"): vol.All(cv.string, vol.Length(max=40)),
        vol.Optional("werte"): vol.Any(None, dict), vol.Optional("trotzdem"): cv.boolean}),
}
NUR_ANTWORT = (DIENST_ASSISTENT_OFFEN, DIENST_ANWEISUNG, DIENST_OFFENE_PRUEFUNG, DIENST_CODE_SUCHEN, DIENST_DATEN)


def _geladen(hass: HomeAssistant) -> Kern | None:
    for eintrag in hass.config_entries.async_entries(DOMAIN):
        if eintrag.state is ConfigEntryState.LOADED:
            return eintrag.runtime_data
    return None


async def _ausfuehren(k: Kern, name: str, d: dict[str, Any]) -> ServiceResponse:
    if name == DIENST_ANWEISUNG:
        return await k.async_anweisung()
    if name == DIENST_OFFENE_PRUEFUNG:
        return await k.async_offene_pruefung()
    if name == DIENST_AKTUALISIEREN:
        return await k.async_abrufen_kurz()
    if name == DIENST_CODE_SUCHEN:
        return await k.async_code_suchen(d["muster"])
    if name == DIENST_PRUEFUNG_SPEICHERN:
        return await k.async_pruefung_speichern(d)
    if name == DIENST_HINWEIS_ANTWORT:
        return await k.async_hinweis_antwort(d["id"], d["status"], d.get("spaeter") or None)
    if name == DIENST_GELESEN:
        return await k.async_gelesen(d["ids"], d["alle"], d["ungelesen"])
    if name == DIENST_EINTRAG_ERLEDIGT:
        return await k.async_eintrag_erledigt(d["ziel"], d["auftrag"], d["grund"], d["rueckgaengig"], d["ziele"])
    if name == DIENST_ASSISTENT_OFFEN:
        return k.assistent_offen()
    if name == DIENST_ASSISTENT_ENTSCHEIDEN:
        return await k.async_assistent_entscheiden(d["gruppe"], d["id"], d["aktion"])
    ansicht = k.ansicht()
    if "nummer" in d:
        return {"eintraege": [e for e in ansicht["eintraege"] if e["nummer"] == d["nummer"]]}
    return ansicht


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Dienste und Websocket-Befehle einmalig anmelden (sie greifen auf den geladenen Eintrag zu)."""

    async def _dienst(call: ServiceCall) -> ServiceResponse:
        k = _geladen(hass)
        if k is None:
            raise ServiceValidationError(f"{NAME} ist nicht eingerichtet oder noch nicht geladen.")
        if call.context.user_id:
            benutzer = await hass.auth.async_get_user(call.context.user_id)
            if benutzer is None or not benutzer.is_admin:
                if call.service == DIENST_ASSISTENT_OFFEN:  # „Zu entscheiden“ sieht die ganze Familie – hier nichts dabei
                    return k.assistent_offen(False)
                raise Unauthorized(context=call.context)
        return await _ausfuehren(k, call.service, dict(call.data))

    for name, schema in SCHEMATA.items():
        hass.services.async_register(DOMAIN, name, _dienst, schema=schema, supports_response=(
            SupportsResponse.ONLY if name in NUR_ANTWORT else SupportsResponse.OPTIONAL))
    websocket_api.async_register_command(hass, ws_daten)
    websocket_api.async_register_command(hass, ws_abonnieren)
    return True


@websocket_api.websocket_command({vol.Required("type"): WS_DATEN})
@websocket_api.require_admin
@callback
def ws_daten(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    k = _geladen(hass)
    if k is None:
        connection.send_error(msg["id"], "nicht_geladen", f"{NAME} ist nicht eingerichtet oder noch nicht geladen.")
        return
    connection.send_result(msg["id"], k.ansicht())


@websocket_api.websocket_command({vol.Required("type"): WS_ABO})
@callback
def ws_abonnieren(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Meldet der Karte jede Änderung (die Karte holt dann die Daten neu)."""

    @callback
    def neu() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], {"neu": True}))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_NEU, neu)
    connection.send_result(msg["id"])


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    k = Kern(hass, entry)
    await k.async_start()
    entry.runtime_data = k
    entry.async_on_unload(k.stop)
    await _karte_anmelden(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        _karte_abmelden(hass)
    return ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await Store(hass, SPEICHER_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()


async def _karte_anmelden(hass: HomeAssistant) -> None:
    """Karte ausliefern und auf allen Dashboards laden (keine Dashboard-Ressource nötig)."""
    merker = hass.data.setdefault(DOMAIN, {})
    if not merker.get("statisch"):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), True)])
        merker["statisch"] = True
    frontend.add_extra_js_url(hass, KARTE_URL)
    merker["karte"] = True


def _karte_abmelden(hass: HomeAssistant) -> None:
    merker = hass.data.setdefault(DOMAIN, {})
    if merker.pop("karte", False):
        frontend.remove_extra_js_url(hass, KARTE_URL)
