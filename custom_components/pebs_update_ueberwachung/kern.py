"""Home-Assistant-Teil: Pakete aus den Update-Entitäten, Release-Notes von GitHub, Reparaturhinweise und Warnungen aus
dem Protokoll, Suche im eigenen Code, Speicher und Dienste. Installiert, ändert und startet nichts."""

from __future__ import annotations

import asyncio
import copy
import json
import logging
from datetime import timedelta
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import hinweise, logik
from . import lernen as ln
from .const import (
    ABRUF_PAUSE_S,
    ABRUF_STUNDEN,
    ABRUF_ZEIT_S,
    DOMAIN,
    NAME,
    SIGNAL_NEU,
    SPEICHER_VERSION,
    START_WARTEN_S,
    VERBUND_ZENTRALE,
    VERSION,
)
from .nach_start import async_call_later, async_track_time_interval

_LOGGER = logging.getLogger(__name__)
ANWEISUNG = Path(__file__).parent / "anweisung" / "arbeitsanweisung.md"
MAX_TREFFER = 60
MAX_DATEI = 3_000_000


class Kern:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.store = Store(hass, SPEICHER_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self.daten = logik.leer()
        # Vorschläge stuft das Gelernte nie herunter: „Info“ hätte hier keinen Kreis zum Abhaken
        self.lernen = ln.Lernen(hass, DOMAIN, NAME, lambda: self.daten, self.async_hinweis_antwort, self._sichern)
        self.aenderung = 0
        self.holt = False
        self._abmelden: list[Any] = []

    # ------------------------------------------------------------ Ablauf

    async def async_start(self) -> None:
        self.daten = logik.ergaenzen(await self.store.async_load())
        self._gelernt = self.lernen.start()
        self._abmelden += [
            async_call_later(self.hass, START_WARTEN_S, self._takt),
            async_track_time_interval(self.hass, self._takt, timedelta(hours=ABRUF_STUNDEN)),
            # „später“ läuft um Mitternacht ab: Sensoren und Karte auffrischen
            async_track_time_change(self.hass, self._mitternacht, hour=0, minute=0, second=20),
        ]

    @callback
    def stop(self) -> None:
        self._gelernt()
        for ab in self._abmelden:
            ab()
        self._abmelden.clear()

    async def _takt(self, _zeit: Any = None) -> None:
        await self.async_abrufen()

    @callback
    def _mitternacht(self, _zeit: Any = None) -> None:
        self._melden()

    @callback
    def _melden(self) -> None:
        self.aenderung += 1
        async_dispatcher_send(self.hass, SIGNAL_NEU)

    async def _sichern(self) -> None:
        await self.store.async_save(self.daten)
        self._melden()

    @staticmethod
    def heute() -> str:
        return dt_util.now().date().isoformat()

    @staticmethod
    def zeit() -> str:
        return dt_util.now().isoformat(timespec="seconds")

    def geraet_info(self) -> DeviceInfo:
        return DeviceInfo(identifiers={(DOMAIN, self.entry.entry_id)}, name=NAME, manufacturer="peBs",
                          model="Update-Überwachung", entry_type=DeviceEntryType.SERVICE, sw_version=VERSION)

    # ------------------------------------------------------------ Pakete und Release-Notes

    def pakete(self) -> list[dict[str, Any]]:
        reg = er.async_get(self.hass)
        aus: dict[str, dict[str, Any]] = {}
        for s in self.hass.states.async_all("update"):
            e = reg.async_get(s.entity_id)
            if e and (p := logik.paket(s.entity_id, e.platform, dict(s.attributes), s.state)):
                aus[p["key"]] = p
        return sorted(aus.values(), key=lambda p: p["name"].lower())

    async def async_abrufen_kurz(self) -> dict[str, Any]:
        """Dienst ``aktualisieren``: Dauert der Abruf länger, läuft er im Hintergrund weiter."""
        aufgabe = self.entry.async_create_background_task(self.hass, self.async_abrufen(), f"{DOMAIN} Abruf")
        fertig, _ = await asyncio.wait({aufgabe}, timeout=20)
        if fertig:
            return aufgabe.result()
        return {"ok": True, "text": "Viele neue Versionen – der Abruf läuft im Hintergrund weiter."}

    async def async_abrufen(self) -> dict[str, Any]:
        """Release-Notes holen – nur für Pakete, deren Version sich seit dem letzten Abruf geändert hat."""
        if self.holt:
            return {"ok": True, "text": "Der Abruf läuft schon."}
        self.holt = True
        self._melden()
        geholt, fehler = 0, []
        try:
            for p in self.pakete():
                alt = self.daten["notizen"].get(p["key"]) or {}
                nachholen = p["art"] == "integration" and logik.uebersehen(alt, p)
                if p["art"] == "system" or (alt.get("version") == p["neueste"] and not nachholen):
                    continue
                if p["art"] == "app" and not p["update"] and p["key"] not in self.daten["geprueft"]:
                    self.daten["geprueft"][p["key"]] = p["neueste"]  # Ausgangspunkt: ab jetzt zählt jede neue Version
                    continue
                try:
                    liste = await (self._app_notizen(p) if p["art"] == "app" else self._releases(p))
                except Exception as err:  # noqa: BLE001 – ein Paket darf die anderen nicht aufhalten
                    _LOGGER.debug("Release-Notes für %s nicht geholt: %s", p["name"], err)
                    fehler.append(p["name"])
                else:
                    self.daten["notizen"][p["key"]] = {"version": p["neueste"], "liste": liste, "zeit": self.zeit(),
                                                        "leser": logik.LESER}
                    if nachholen and logik.enthaelt(liste, p["neueste"]) and logik.enthaelt(
                            [{"version": self.daten["geprueft"].get(p["key"]) or ""}], p["neueste"]):
                        del self.daten["geprueft"][p["key"]]  # galt als durchgesehen, die Notes fehlten aber
                    geholt += 1
                await asyncio.sleep(ABRUF_PAUSE_S)
            self.daten["abruf"] = {"zeit": self.zeit(), "geholt": geholt, "fehler": fehler}
        finally:
            self.holt = False
            await self._sichern()
        text = f"{geholt} neue Release-Notes geholt." if geholt else "Keine neuen Versionen seit dem letzten Abruf."
        if fehler:
            text += f" Nicht lesbar: {', '.join(fehler[:5])}{' …' if len(fehler) > 5 else ''}."
        return {"ok": True, "text": text, "geholt": geholt, "fehler": fehler}

    async def _releases(self, p: dict[str, Any]) -> list[dict[str, str]]:
        geprueft = self.daten["geprueft"].get(p["key"])
        liste = await self._feed(p["repo"])
        if logik.zu_kurz(liste, p["neueste"], geprueft):
            try:
                liste = await self._api(p["repo"]) or liste
            except Exception as err:  # noqa: BLE001 – dann bleibt es beim Feed
                _LOGGER.debug("Release-Liste für %s nicht geholt: %s", p["name"], err)
        return logik.auswahl(liste, p["neueste"], geprueft)

    async def _api(self, repo: str) -> list[dict[str, Any]]:
        """Lange Liste über die GitHub-API – ohne Schlüssel nur 60 Abrufe je Stunde, deshalb nur, wenn nötig."""
        async with asyncio.timeout(ABRUF_ZEIT_S):
            async with async_get_clientsession(self.hass).get(
                    f"https://api.github.com/repos/{repo}/releases?per_page=60") as r:
                r.raise_for_status()
                roh = await r.json()
        return await self.hass.async_add_executor_job(logik.releases_lesen, roh)

    async def _feed(self, repo: str) -> list[dict[str, str]]:
        async with asyncio.timeout(ABRUF_ZEIT_S):
            async with async_get_clientsession(self.hass).get(f"https://github.com/{repo}/releases.atom") as r:
                r.raise_for_status()
                roh = await r.text()
        return await self.hass.async_add_executor_job(logik.feed_lesen, roh)

    async def _app_notizen(self, p: dict[str, Any]) -> list[dict[str, str]]:
        komponente = self.hass.data.get("update")
        entitaet = komponente.get_entity(p["entity"]) if komponente and hasattr(komponente, "get_entity") else None
        text = await entitaet.async_release_notes() if entitaet else None
        return [{"version": p["neueste"], "titel": p["name"], "datum": self.heute(), "url": p["url"],
                 "text": logik.html_text((text or "").replace("\n", "<br>"))}]

    # ------------------------------------------------------------ Hinweise von Home Assistant selbst

    def reparaturen(self) -> list[dict[str, Any]]:
        return [{"domain": i.domain, "integration": i.issue_domain, "kennung": i.issue_id,
                 "text_schluessel": i.translation_key, "angaben": i.translation_placeholders,
                 "faellt_weg_mit": i.breaks_in_ha_version, "behebbar": bool(i.is_fixable), "mehr": i.learn_more_url}
                for i in ir.async_get(self.hass).issues.values() if i.active and not i.dismissed_version][:60]

    def warnungen(self) -> list[dict[str, Any]]:
        """Meldungen im Protokoll, die nach „veraltet“ oder „fällt weg“ aussehen."""
        log = self.hass.data.get("system_log")
        try:
            eintraege = log.records.to_list() if log is not None else []
        except Exception:  # noqa: BLE001 – interner Aufbau, kann sich ändern
            return []
        aus = []
        for e in eintraege:
            m = e.get("message") or ""
            text = " ".join(m) if isinstance(m, (list, tuple)) else str(m)
            if logik.VERALTET.search(text):
                aus.append({"quelle": e.get("name"), "anzahl": e.get("count"), "text": logik.warnung_text(text)})
        return aus[:40]

    # ------------------------------------------------------------ Suche im eigenen Code

    def _dateien(self) -> list[Path]:
        basis = Path(self.hass.config.config_dir)
        aus: list[Path] = []
        for m in sorted((basis / "custom_components").glob("*/manifest.json")):
            try:
                doku = str(json.loads(m.read_text(encoding="utf-8")).get("documentation") or "")
            except (OSError, ValueError):
                continue
            if logik.eigenes(logik.repo_aus_url(doku)) and m.parent.name != DOMAIN:
                aus += [*m.parent.rglob("*.py"), *m.parent.rglob("*.js")]
        for ordner in sorted((basis / "www").glob("*")):
            if ordner.is_dir() and ordner.name.lower().startswith("pebs"):
                aus += ordner.rglob("*.js")
        aus += [*(basis / "www" / "community").glob("[pP][eE][bB][sS]*/*.js"), *(basis / "pyscript").rglob("*.py"),
                *(basis / "packages").rglob("*.yaml")]
        aus += [basis / n for n in ("configuration.yaml", "automations.yaml", "scripts.yaml", "scenes.yaml")]
        return [p for p in aus if p.is_file() and p.name != "secrets.yaml" and p.stat().st_size < MAX_DATEI]

    def _suchen(self, muster: list[str]) -> dict[str, Any]:
        basis = Path(self.hass.config.config_dir)
        treffer: list[dict[str, Any]] = []
        gesamt = 0
        dateien = self._dateien()
        for p in dateien:
            try:
                funde = logik.suchen(p.read_text(encoding="utf-8", errors="replace"), muster)
            except OSError:
                continue
            gesamt += len(funde)
            for nr, m, zeile in funde[:8]:
                if len(treffer) < MAX_TREFFER:
                    treffer.append({"datei": str(p.relative_to(basis)), "zeile": nr, "muster": m, "text": zeile})
        # Dashboards: nur, wie oft – kein Inhalt
        dashboards = {}
        for p in sorted((basis / ".storage").glob("lovelace*")):
            try:
                roh = p.read_text(encoding="utf-8", errors="replace").lower()
            except OSError:
                continue
            if n := sum(roh.count(m.lower()) for m in muster):
                dashboards[p.name] = n
        return {"durchsucht": len(dateien), "gesamt": gesamt, "treffer": treffer, "dashboards": dashboards}

    # ------------------------------------------------------------ Dienste für Claude

    async def async_anweisung(self) -> dict[str, Any]:
        return {"version": VERSION, "text": await self.hass.async_add_executor_job(
            lambda: ANWEISUNG.read_text(encoding="utf-8"))}

    async def async_offene_pruefung(self) -> dict[str, Any]:
        heute = self.heute()
        # Der erste Abruf dauert Minuten: im Hintergrund, Claude fragt danach noch einmal
        if not self.daten["abruf"] and not self.holt:
            self.entry.async_create_background_task(self.hass, self.async_abrufen(), f"{DOMAIN} Abruf")
            await asyncio.sleep(0)
        if self.holt:
            return {"warten": True, "text": "Home Assistant holt gerade die Release-Notes. Bitte in 2 Minuten erneut "
                                            "abrufen.", "pakete": [], "weitere": 0}
        if not self.daten["lauf_offen"]:
            self.daten["lauf_offen"] = {"beginn": self.zeit(), "neu": 0, "geprueft": 0, "aktualisiert": 0}
            await self._sichern()
        aus = logik.stapel(self.pakete(), self.daten, heute)
        bekannt = [{"id": e["id"], "nummer": e["nummer"], "paket": e["paket"], "titel": e["titel"], "art": e["art"],
                    "stand": e["antwort"]["status"]}
                   for e in logik.eintraege(self.daten, heute) if e["art"] != "info"][:150]
        eintraege = self.hass.config_entries.async_entries()
        return {**aus, "heute": heute, "home_assistant": HA_VERSION, "reparaturen": self.reparaturen(),
                "warnungen": self.warnungen(), "bekannte_vorschlaege": bekannt,
                "frueher_geantwortet": self.lernen.fuer_claude(),
                "eingerichtet": sorted({e.domain for e in eintraege if not e.disabled_by})}

    async def async_code_suchen(self, muster: list[str]) -> dict[str, Any]:
        return await self.hass.async_add_executor_job(self._suchen, muster)

    async def async_pruefung_speichern(self, roh: dict[str, Any]) -> dict[str, Any]:
        r = logik.speichern(self.daten, roh, self.pakete(), self.zeit())
        await self._sichern()
        return r

    # ------------------------------------------------------------ Karte und Sensoren

    def zahlen(self) -> dict[str, int]:
        return logik.zaehlen(logik.eintraege(self.daten, self.heute()))

    def ansicht(self) -> dict[str, Any]:
        heute = self.heute()
        liste = self.liste()
        pakete = []
        for p in self.pakete():
            pakete.append({k: p[k] for k in ("key", "name", "art", "installiert", "neueste", "update", "url")}
                          | {"geprueft": self.daten["geprueft"].get(p["key"], ""),
                             "wartet": logik.zu_pruefen(p, self.daten, heute) is not None})
        return {"version": VERSION, "eintraege": liste, "zahlen": logik.zaehlen(liste), "pakete": pakete,
                "laeufe": self.daten["laeufe"], "laeuft": bool(self.daten["lauf_offen"]), "abruf": self.daten["abruf"],
                "holt": self.holt, "aenderung": self.aenderung}

    def liste(self) -> list[dict[str, Any]]:
        """Alle Vorschläge mit Antwort und dem, was du früher zur selben Sache geantwortet hast."""
        liste = logik.eintraege(self.daten, self.heute())
        self.lernen.anwenden(liste)
        return liste

    def assistent_offen(self, darf: bool = True) -> dict[str, Any]:
        """Für „Zu entscheiden“ im peBs Assistenten (ab 1.6.0): nur die Frage, was eine unklare eigene Antwort bedeutet –
        die Vorschläge selbst bleiben in der Karte (Entscheidung des Nutzers)."""
        return {"ok": True, "name": NAME, "gruppen": self.lernen.gruppen([]) if darf else []}

    async def async_assistent_entscheiden(self, gruppe: str, eid: str, aktion: str) -> dict[str, Any]:
        if gruppe != ln.GRUPPE:
            return {"ok": False, "fehler": f"Unbekannter Bereich „{gruppe}“."}
        return await self.lernen.entscheiden(eid, aktion)

    def _finden(self, kennung: Any) -> dict[str, Any] | None:
        """Vorschlag nach id oder nach seiner Nummer."""
        k = str(kennung or "").strip()
        return self.daten["eintraege"].get(k) or next(
            (e for e in self.daten["eintraege"].values() if str(e["nummer"]) == k), None)

    async def async_gelesen(self, ids: list[str], alle: str, ungelesen: bool) -> dict[str, Any]:
        liste = logik.eintraege(self.daten, self.heute())
        if alle:
            ids = [e["id"] for e in liste if e["ungelesen"] and alle in ("alle", e["art"])]
        geaendert = []
        for i in ids:
            e = self._finden(i)
            if not e:
                continue
            if ungelesen:
                self.daten["gelesen"].pop(e["id"], None)
            else:
                self.daten["gelesen"][e["id"]] = self.zeit()
                a = self.daten["antworten"].get(e["id"])
                if a and a.get("spaeter") and a["spaeter"] <= self.heute():
                    self.daten["antworten"].pop(e["id"])  # zurückgekommen und jetzt gelesen: normal offen
            geaendert.append(e["id"])
        await self._sichern()
        return {"ok": True, "ids": geaendert}

    @ln.lernend
    async def async_hinweis_antwort(self, kennung: str, status: str, spaeter: str | None = None) -> dict[str, Any]:
        e = self._finden(kennung)
        if e is None:
            return {"ok": False, "fehler": "Diesen Vorschlag gibt es nicht mehr – die Karte lädt neu."}
        hid, heute = e["id"], self.heute()
        alt = copy.deepcopy(self.daten["antworten"].get(hid))
        try:
            neu = hinweise.antwort_neu(status, spaeter, heute, self.zeit())
        except ValueError as err:
            return {"ok": False, "fehler": str(err)}
        self._setzen(hid, neu)
        self.liste()  # merkt sich die Antwort (lernen.py)
        await self._sichern()
        self._verbund_melden_spaeter(e, alt)
        st, vor = hinweise.stand(neu, heute), hinweise.stand(alt, heute)
        text = (f"Zurückgestellt – kommt am {st['spaeter'][8:10]}.{st['spaeter'][5:7]}.{st['spaeter'][:4]} wieder."
                if st["status"] == "spaeter" else
                f"Abgeschlossen: „{hinweise.STATUS_TEXT[st['status']]}“." if st["zu"] else
                f"Zustand: „{hinweise.STATUS_TEXT[st['status']]}“.")
        return {"ok": True, "id": hid, "status": st["status"], "spaeter": st.get("spaeter", ""), "text": text,
                "vorher": {"status": vor["status"], "spaeter": vor.get("spaeter", "")}}

    def _setzen(self, hid: str, antwort: dict[str, Any] | None) -> None:
        if antwort is None:
            self.daten["antworten"].pop(hid, None)
        else:
            self.daten["antworten"][hid] = antwort
        self.daten["gelesen"].setdefault(hid, self.zeit())  # beantwortet heißt gelesen

    async def async_eintrag_erledigt(self, ziel: str, auftrag: str, grund: str, rueckgaengig: bool, ziele: list[str]
                                     ) -> dict[str, Any]:
        """Für den peBs Assistenten: Claude hakt ab, was du in einer Rückfrage als erledigt bezeichnet hast."""
        antworten = self.daten["antworten"]
        if rueckgaengig:
            ids = [z.removeprefix("hinweis:") for z in ziele or [ziel]]
            ids = [i for i in ids if (antworten.get(i) or {}).get("von") == "claude"
                   and (not auftrag or antworten[i].get("auftrag") == auftrag)]
            if not ids:
                return {"ok": False, "ziele": [], "text": "Inzwischen von Hand geändert – nichts zurückgenommen."}
            for i in ids:
                alt = antworten.pop(i)
                self._verbund_melden_spaeter(self.daten["eintraege"].get(i) or {"id": i, "titel": NAME}, alt)
            await self._sichern()
            return {"ok": True, "ziele": [f"hinweis:{i}" for i in ids], "text": "Steht wieder offen."}
        e = self._finden(ziel.removeprefix("hinweis:"))
        if e is None:
            return {"ok": False, "ziele": [], "text": "Diesen Vorschlag gibt es nicht mehr."}
        alt = copy.deepcopy(antworten.get(e["id"]))
        if hinweise.stand(alt, self.heute())["zu"]:
            return {"ok": True, "ziele": [], "text": f"„{e['titel']}“ war schon abgeschlossen."}
        notiz = (f"Von Claude abgehakt – deine Antwort: {grund}" if grund else "Von Claude abgehakt")[:300]
        self._setzen(e["id"], {"status": "erledigt", "zeit": self.zeit(), "von": "claude", "auftrag": auftrag[:40],
                               "notiz": notiz})
        await self._sichern()
        self._verbund_melden_spaeter(e, alt)
        return {"ok": True, "ziele": [f"hinweis:{e['id']}"], "text": f"„{e['titel']}“ als erledigt markiert."}

    # ------------------------------------------------------------ peBs-Verbund

    def _verbund_melden_spaeter(self, e: dict[str, Any], alt: dict[str, Any] | None) -> None:
        heute = self.heute()
        jetzt = hinweise.verbund_status(self.daten["antworten"].get(e["id"]), heute)
        if jetzt != hinweise.verbund_status(alt, heute) and self.hass.services.has_service(*VERBUND_ZENTRALE):
            self.hass.async_create_task(self._verbund_melden(e, jetzt))

    async def _verbund_melden(self, e: dict[str, Any], stand: str) -> None:
        try:
            await self.hass.services.async_call(*VERBUND_ZENTRALE, {
                "herkunft": DOMAIN, "id": hinweise.zentrale_id(e["id"]), "status": stand, "titel": e["titel"][:120],
                "schluessel": hinweise.wg_schluessel(NAME, f"hinweis:{e['id']}"), "bezuege": []}, blocking=True)
        except Exception as err:  # noqa: BLE001 – die Zentrale darf hier nichts kaputt machen
            _LOGGER.debug("peBs-Verbund: Melden an die Zentrale fehlgeschlagen: %s", err)
