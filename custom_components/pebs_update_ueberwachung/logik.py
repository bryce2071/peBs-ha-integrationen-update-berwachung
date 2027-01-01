"""Reine Logik ohne Home Assistant: Pakete erkennen, Release-Feed lesen, offene Prüfungen, Vorschläge prüfen, Ansicht."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from html.parser import HTMLParser
from typing import Any
from xml.etree import ElementTree

from . import hinweise

ARTEN = ("muss", "lohnt", "info")
ART_NAME = {"muss": "Muss geändert werden", "lohnt": "Lohnt sich für dich", "info": "Unwichtig"}
ERSTE_TAGE = 30  # beim ersten Mal: Versionen der letzten 30 Tage
NOTIZEN_JE_PAKET = 8
NOTIZ_ZEICHEN = 6000
PAKETE_JE_ABRUF = 12
ZEICHEN_JE_ABRUF = 40000
MAX_EINTRAEGE = 400
MAX_LAEUFE = 30
FEED_VOLL = 10  # so viele Einträge zeigt der GitHub-Feed höchstens
LESER = 2  # erhöhen, wenn gespeicherte Release-Notes neu geholt werden müssen

_VORAB = re.compile(r"\d[.\-_+]?(?:a|b|c|rc|alpha|beta|dev|pre|preview|nightly)[.\-_]?\d*(?![a-z0-9])", re.I)

_REPO = re.compile(r"^https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/|$)")
_ATOM = "{http://www.w3.org/2005/Atom}"
VERALTET = re.compile(
    r"deprecat|will be removed|will stop working|stops? working in|breaks in|no longer supported|veraltet", re.I)
_GEHEIM = re.compile(
    r"""((?:token|passwor[dt]|api[_-]?key|secret|bearer|authorization)[\w-]*["']?\s*[:=]\s*)(\S.*)""", re.I)
_LANG = re.compile(r"[A-Za-z0-9+/_=-]{32,}")


def leer() -> dict[str, Any]:
    return {"eintraege": {}, "antworten": {}, "gelesen": {}, "nummer": 0, "geprueft": {},
            "notizen": {}, "laeufe": [], "lauf_offen": None, "abruf": None,
            "lernen": {"wissen": [], "eigene": {}}}


def ergaenzen(daten: Any) -> dict[str, Any]:
    d = leer()
    if isinstance(daten, dict):
        d.update({k: v for k, v in daten.items() if k in d and (v is not None or d[k] is None)})
    return d


# ---------------------------------------------------------------- Pakete

def repo_aus_url(url: Any) -> str:
    t = _REPO.match(str(url or ""))
    return f"{t[1]}/{t[2]}" if t else ""


def eigenes(repo: str) -> bool:
    """Eigene Integrationen und Karten (Repo-Name beginnt mit „peBs“) werden nicht überwacht, sondern durchsucht."""
    return repo.partition("/")[2].lower().startswith("pebs")


def paket(entity_id: str, plattform: str, attribute: dict[str, Any], zustand: str) -> dict[str, Any] | None:
    """Ein überwachtes Paket aus einer Update-Entität – None, wenn es nicht hierher gehört."""
    url = str(attribute.get("release_url") or "")
    repo = repo_aus_url(url)
    name = str(attribute.get("title") or attribute.get("friendly_name") or entity_id)
    if plattform in ("marketplace", "hacs"):
        if not repo or eigenes(repo):
            return None
        art, key = "integration", repo.lower()
    elif plattform == "hassio":
        kern = {"Home Assistant Core": "core", "Home Assistant Operating System": "os",
                "Home Assistant Supervisor": "supervisor"}.get(name)
        art, key = ("system", f"ha/{kern}") if kern else ("app", f"app/{entity_id.removeprefix('update.')}")
    else:
        return None
    if zustand in ("unavailable", "unknown"):
        return None
    return {"key": key, "name": re.sub(r"\s+Update$", "", name, flags=re.I), "art": art,
            "repo": repo if art == "integration" else "", "entity": entity_id,
            "installiert": str(attribute.get("installed_version") or ""),
            "neueste": str(attribute.get("latest_version") or ""), "update": zustand == "on", "url": url}


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.teile: list[str] = []

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag == "li":
            self.teile.append("\n- ")
        elif tag in ("h1", "h2", "h3", "h4"):
            self.teile.append("\n## ")
        elif tag in ("p", "br", "pre", "tr", "div"):
            self.teile.append("\n")

    def handle_data(self, data: str) -> None:
        self.teile.append(data)


def html_text(html: str) -> str:
    p = _Text()
    p.feed(html or "")
    p.close()
    zeilen = [re.sub(r"[ \t]+", " ", z).strip() for z in "".join(p.teile).splitlines()]
    return "\n".join(z for z in zeilen if z and z != "-")[:NOTIZ_ZEICHEN]


def feed_lesen(xml: str) -> list[dict[str, str]]:
    """GitHub-Feed ``releases.atom`` → [{version, titel, datum, url, text}], neueste zuerst."""
    if "<!DOCTYPE" in xml[:2000] or "<!ENTITY" in xml:
        raise ValueError("kein Release-Feed")
    aus = []
    for e in ElementTree.fromstring(xml).findall(f"{_ATOM}entry"):  # noqa: S314 – ohne DTD, siehe oben
        link = e.find(f"{_ATOM}link")
        url = (link.get("href") if link is not None else "") or ""
        aus.append({"version": url.rpartition("/releases/tag/")[2] or (e.findtext(f"{_ATOM}title") or ""),
                    "titel": (e.findtext(f"{_ATOM}title") or "").strip(),
                    "datum": (e.findtext(f"{_ATOM}updated") or "")[:10], "url": url,
                    "text": html_text(e.findtext(f"{_ATOM}content") or "")})
    return aus


def releases_lesen(roh: Any) -> list[dict[str, Any]]:
    """GitHub-API ``/releases`` → wie ``feed_lesen``, dazu ``vorab``. Entwürfe fallen weg."""
    if not isinstance(roh, list):
        raise ValueError("keine Release-Liste")
    return [{"version": str(r.get("tag_name") or ""), "titel": str(r.get("name") or r.get("tag_name") or "").strip(),
             "datum": str(r.get("published_at") or "")[:10], "url": str(r.get("html_url") or ""),
             "text": html_text(str(r.get("body") or "").replace("\n", "<br>")), "vorab": bool(r.get("prerelease"))}
            for r in roh if isinstance(r, dict) and not r.get("draft")]


def _gleich(a: str, b: str) -> bool:
    return a.strip().lower().lstrip("v") == b.strip().lower().lstrip("v")


def enthaelt(liste: list[dict[str, Any]], version: str) -> bool:
    return any(_gleich(n["version"], version) for n in liste)


def zu_kurz(feed: list[dict[str, Any]], neueste: str, geprueft: str | None) -> bool:
    """Der Feed zeigt nur zehn Einträge: Viele Betas verdrängen die fertige Version oder die zuletzt geprüfte."""
    return len(feed) >= FEED_VOLL and not (enthaelt(feed, neueste) and (not geprueft or enthaelt(feed, geprueft)))


def auswahl(liste: list[dict[str, Any]], neueste: str, geprueft: str | None) -> list[dict[str, str]]:
    """Was gespeichert wird: ab der angebotenen Version, ohne Vorabversionen (außer der Nutzer hat selbst eine)."""
    for i, n in enumerate(liste):
        if _gleich(n["version"], neueste):
            liste = liste[i:]
            break
    fertig = [n for n in liste if _gleich(n["version"], neueste) or (geprueft and _gleich(n["version"], geprueft))
              or not (n.get("vorab") or _VORAB.search(n["version"]))]
    return [{k: v for k, v in n.items() if k != "vorab"} for n in fertig[:NOTIZEN_JE_PAKET]]


def uebersehen(stand: dict[str, Any], p: dict[str, Any]) -> bool:
    """Bis 1.0.1 geholt, und die angebotene Version fehlt darin: noch einmal holen."""
    return bool(stand.get("leser") != LESER and stand.get("liste") and not enthaelt(stand["liste"], p["neueste"]))


def neue_versionen(p: dict[str, Any], notizen: list[dict[str, str]], geprueft: str | None, heute: str
                   ) -> list[dict[str, str]]:
    """Versionen, die noch niemand durchgesehen hat: nach der zuletzt geprüften bis zur angebotenen."""
    liste = notizen
    for i, n in enumerate(notizen):
        if _gleich(n["version"], p["neueste"]):  # davor stehen nur Vorabversionen
            liste = notizen[i:]
            break
    if geprueft:
        for i, n in enumerate(liste):
            if _gleich(n["version"], geprueft):
                return liste[:i]
        return liste
    grenze = (datetime.fromisoformat(heute) - timedelta(days=ERSTE_TAGE)).date().isoformat()
    frisch = [n for n in liste if n["datum"] >= grenze]
    return frisch or (liste[:1] if p["update"] else [])


def zu_pruefen(p: dict[str, Any], daten: dict[str, Any], heute: str) -> dict[str, Any] | None:
    """Was Claude zu einem Paket ansehen soll – None, wenn nichts Neues da ist."""
    g = daten["geprueft"].get(p["key"])
    if g and _gleich(g, p["neueste"]):
        return None
    notizen = (daten["notizen"].get(p["key"]) or {}).get("liste") or []
    neu = neue_versionen(p, notizen, g, heute)
    if not neu and not p["update"] and p["art"] != "system" and not g:
        return None
    basis = {k: p[k] for k in ("key", "name", "art", "repo", "installiert", "neueste", "update", "url")}
    return {**basis, "zuletzt_geprueft": g or "", "versionen": neu}


def stapel(pakete: list[dict[str, Any]], daten: dict[str, Any], heute: str) -> dict[str, Any]:
    """Ein handlicher Stapel offener Prüfungen (Claude holt den nächsten, wenn er gespeichert ist)."""
    offen = [x for p in pakete if (x := zu_pruefen(p, daten, heute))]
    offen.sort(key=lambda x: ({"system": 0, "integration": 1, "app": 2}[x["art"]], x["key"]))
    aus: list[dict[str, Any]] = []
    zeichen = 0
    for x in offen:
        n = sum(len(v["text"]) for v in x["versionen"]) + 300
        if aus and (len(aus) >= PAKETE_JE_ABRUF or zeichen + n > ZEICHEN_JE_ABRUF):
            break
        aus.append(x)
        zeichen += n
    return {"pakete": aus, "weitere": len(offen) - len(aus)}


# ---------------------------------------------------------------- Suche im eigenen Code

def verdecken(zeile: str) -> str:
    return _LANG.sub("…", _GEHEIM.sub(r"\1…", zeile.strip()))[:220]


def warnung_text(text: str) -> str:
    return _LANG.sub("…", _GEHEIM.sub(r"\1…", text))[:900]


def suchen(text: str, muster: list[str]) -> list[tuple[int, str, str]]:
    aus = []
    for nr, zeile in enumerate(text.splitlines(), 1):
        klein = zeile.lower()
        for m in muster:
            if m.lower() in klein:
                aus.append((nr, m, verdecken(zeile)))
                break
    return aus


# ---------------------------------------------------------------- Vorschläge

def _text(wert: Any, laenge: int) -> str:
    return re.sub(r"[ \t]+", " ", str(wert or "")).strip()[:laenge]


def _slug(wert: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(wert or "").lower()).strip("-")[:60]


def eintrag_pruefen(roh: Any) -> dict[str, Any]:
    if not isinstance(roh, dict):
        raise ValueError("Ein Eintrag ist kein Objekt.")
    art = str(roh.get("art") or "")
    if art not in ARTEN:
        raise ValueError(f"art „{art}“ – erlaubt: {', '.join(ARTEN)}.")
    titel, text = _text(roh.get("titel"), 140), _text(roh.get("text"), 1500)
    schluessel, paket_key = _slug(roh.get("schluessel")), _text(roh.get("paket"), 120).lower()
    if not (titel and text and schluessel and paket_key):
        raise ValueError("Es fehlt titel, text, schluessel oder paket.")
    tun = roh.get("tun") or []
    if isinstance(tun, str):  # ein einzelner Schritt als Text statt als Liste (ab 1.2.5 angenommen)
        tun = [tun]
    if not isinstance(tun, list):
        raise ValueError(f"„{titel}“: tun muss eine Liste sein.")
    url = str(roh.get("url") or "")
    return {"id": f"{_slug(paket_key)}:{schluessel}", "art": art, "paket": paket_key,
            "name": _text(roh.get("name"), 80) or paket_key, "version": _text(roh.get("version"), 60), "titel": titel,
            "text": text, "tun": [_text(t, 400) for t in tun[:8] if _text(t, 400)],
            "betrifft": _text(roh.get("betrifft"), 400), "frist": _text(roh.get("frist"), 60),
            "url": url[:300] if url.startswith("https://") else ""}


def speichern(daten: dict[str, Any], roh: dict[str, Any], pakete: list[dict[str, Any]], zeit: str) -> dict[str, Any]:
    """Ergebnis von Claude übernehmen. Ein schon bekannter Vorschlag wird aufgefrischt; Nummer, Antwort und „gelesen“
    bleiben. Fehlerhafte Einträge werden gemeldet, der Rest gespeichert – ihr Paket gilt dann nicht als geprüft."""
    probleme, neu, aktualisiert, kaputt = [], 0, 0, set()
    for r in roh.get("eintraege") or []:
        try:
            e = eintrag_pruefen(r)
        except ValueError as err:
            probleme.append(str(err))
            if isinstance(r, dict):
                kaputt.add(str(r.get("paket") or "").lower())
            continue
        alt = daten["eintraege"].get(e["id"])
        if alt:
            aktualisiert += 1
            e.update(nummer=alt["nummer"], erstellt=alt["erstellt"], geaendert=zeit)
        else:
            neu += 1
            daten["nummer"] += 1
            e.update(nummer=daten["nummer"], erstellt=zeit)
            if e["art"] == "info":
                daten["gelesen"][e["id"]] = zeit  # Unwichtiges zählt nie als ungelesen
        daten["eintraege"][e["id"]] = e
    bekannt = {p["key"]: p for p in pakete}
    geprueft = 0
    for g in roh.get("geprueft") or []:
        key = str((g or {}).get("paket") if isinstance(g, dict) else g or "").lower()
        if key in kaputt:
            continue
        if key not in bekannt:
            probleme.append(f"Paket „{key}“ ist nicht bekannt.")
            continue
        # Nur, was Claude wirklich gesehen hat – sonst ginge eine Version verloren, die währenddessen erschien
        version = str(g.get("version") or "") if isinstance(g, dict) else ""
        daten["geprueft"][key] = version or bekannt[key]["neueste"]
        geprueft += 1
    stand = daten["lauf_offen"] = daten.get("lauf_offen") or {"beginn": zeit, "neu": 0, "geprueft": 0, "aktualisiert": 0}
    for k, n in (("neu", neu), ("geprueft", geprueft), ("aktualisiert", aktualisiert)):
        stand[k] = stand.get(k, 0) + n
    lauf = roh.get("lauf")
    if isinstance(lauf, dict):
        daten["laeufe"].insert(0, {**stand, "zeit": zeit, "text": _text(lauf.get("text"), 1200),
                                   "fehler": _text(lauf.get("fehler"), 600)})
        del daten["laeufe"][MAX_LAEUFE:]
        daten["lauf_offen"] = None
    _begrenzen(daten)
    return {"ok": not probleme, "neu": neu, "aktualisiert": aktualisiert, "geprueft": geprueft, "probleme": probleme}


def _begrenzen(daten: dict[str, Any]) -> None:
    """Älteste Einträge vergessen, wenn es zu viele werden – zuerst Unwichtiges und Abgeschlossenes, nie Offenes."""
    zu_viel = len(daten["eintraege"]) - MAX_EINTRAEGE
    if zu_viel <= 0:
        return
    weg = [e for e in daten["eintraege"].values()
           if e["art"] == "info" or (daten["antworten"].get(e["id"]) or {}).get("status") in hinweise.ABSCHLUSS]
    for e in sorted(weg, key=lambda x: x["erstellt"])[:zu_viel]:
        for teil in ("eintraege", "antworten", "gelesen"):
            daten[teil].pop(e["id"], None)


def eintraege(daten: dict[str, Any], heute: str) -> list[dict[str, Any]]:
    """Alle Vorschläge mit Antwort und „ungelesen“. Zurückgestellte zählen nicht; am Tag selbst wieder."""
    aus = []
    for e in daten["eintraege"].values():
        a = hinweise.stand(daten["antworten"].get(e["id"]), heute)
        gelesen = e["id"] in daten["gelesen"] and not a.get("wieder")
        aus.append({**e, "antwort": a, "ungelesen": bool(a["offen"] and e["art"] != "info" and not gelesen)})
    aus.sort(key=lambda e: -e["nummer"])
    aus.sort(key=lambda e: not e["ungelesen"])
    return aus


def zaehlen(liste: list[dict[str, Any]]) -> dict[str, int]:
    z = {"ungelesen": sum(1 for e in liste if e["ungelesen"])}
    for art in ("muss", "lohnt"):
        z[f"ungelesen_{art}"] = sum(1 for e in liste if e["ungelesen"] and e["art"] == art)
        z[f"offen_{art}"] = sum(1 for e in liste if e["art"] == art and e["antwort"]["offen"])
    z["offen"] = z["offen_muss"] + z["offen_lohnt"]
    return z
