import pytest
from pebs_update_ueberwachung import hinweise, logik

HEUTE = "2026-12-27"
ZEIT = "2026-12-27T10:00:00+01:00"


def attr(**k):
    return {"friendly_name": "Beispiel Update", "installed_version": "v1.0.0", "latest_version": "v1.2.0",
            "release_url": "https://github.com/muster/beispiel-ha/releases/tag/v1.2.0", **k}


def pkt(**k):
    return {**logik.paket("update.beispiel", "marketplace", attr(), "on"), **k}


def notiz(v, tag="2026-12-20"):
    return {"version": v, "titel": v, "datum": tag, "url": "", "text": "x"}


def test_paket():
    p = pkt()
    assert (p["key"], p["name"], p["art"], p["update"]) == ("muster/beispiel-ha", "Beispiel", "integration", True)
    eigen = attr(release_url="https://github.com/wer/peBs-Dings/releases/tag/1.0.0")
    assert logik.paket("update.x", "marketplace", eigen, "off") is None
    assert logik.paket("update.x", "zha", attr(), "off") is None
    assert logik.paket("update.x", "marketplace", attr(), "unavailable") is None
    assert logik.paket("update.c", "hassio", attr(title="Home Assistant Core"), "off")["key"] == "ha/core"
    assert logik.paket("update.evcc_update", "hassio", attr(title="evcc"), "off")["key"] == "app/evcc_update"
    # Karten ohne Releases: Adresse des Repos
    assert logik.paket("update.k", "marketplace", attr(release_url="https://github.com/a/b"), "off")["key"] == "a/b"


FEED = """<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Release notes</title>
<entry><id>tag:github.com,2008:Repository/1/v1.2.0</id><updated>2026-12-20T12:00:00Z</updated>
<link rel="alternate" type="text/html" href="https://github.com/muster/beispiel-ha/releases/tag/v1.2.0"/>
<title>Neu</title><content type="html">&lt;h2&gt;Changes&lt;/h2&gt;&lt;ul&gt;&lt;li&gt;Eins &amp;amp; zwei&lt;/li&gt;&lt;/ul&gt;</content></entry></feed>"""


def test_feed():
    f = logik.feed_lesen(FEED)
    assert f[0]["version"] == "v1.2.0" and f[0]["datum"] == "2026-12-20"
    assert f[0]["text"] == "## Changes\n- Eins & zwei"
    with pytest.raises(ValueError):
        logik.feed_lesen("<!DOCTYPE html><html></html>")


def test_neue_versionen():
    n = [notiz("v1.3.0b1"), notiz("v1.2.0"), notiz("v1.1.0", "2026-12-01"), notiz("v1.0.0", "2026-08-01")]
    v = lambda *a: [x["version"] for x in logik.neue_versionen(*a, HEUTE)]  # noqa: E731
    assert v(pkt(), n, "1.0.0") == ["v1.2.0", "v1.1.0"]  # ohne Vorabversion, „v“ egal
    assert v(pkt(), n, None) == ["v1.2.0", "v1.1.0"]  # beim ersten Mal nur die letzten 30 Tage
    assert v(pkt(), n, "v1.2.0") == []


def test_stapel_und_geprueft():
    d = logik.leer()
    d["notizen"]["muster/beispiel-ha"] = {"liste": [notiz("v1.2.0")]}
    alt = pkt(key="a/alt", update=False)
    s = logik.stapel([pkt(), alt], d, HEUTE)
    assert [p["key"] for p in s["pakete"]] == ["muster/beispiel-ha"] and s["weitere"] == 0
    r = logik.speichern(d, {"geprueft": [{"paket": "muster/beispiel-ha", "version": "v1.2.0"}]}, [pkt()], ZEIT)
    assert r["ok"] and logik.stapel([pkt()], d, HEUTE)["pakete"] == []
    assert logik.stapel([pkt(neueste="v1.3.0")], d, HEUTE)["pakete"]
    viele = [pkt(key=f"a/{i}") for i in range(30)]
    s = logik.stapel(viele, logik.leer(), HEUTE)
    assert len(s["pakete"]) == logik.PAKETE_JE_ABRUF and s["weitere"] == 30 - logik.PAKETE_JE_ABRUF


def vorschlag(**k):
    return {"art": "muss", "paket": "muster/beispiel-ha", "schluessel": "altes-weg", "titel": "Altes fällt weg",
            "text": "Text", "tun": ["a"], "url": "https://example.com", **k}


def test_speichern_und_zaehlen():
    d = logik.leer()
    r = logik.speichern(d, {"eintraege": [vorschlag(), vorschlag(art="lohnt", schluessel="neu"),
                                          vorschlag(art="info", schluessel="egal"), vorschlag(art="quatsch")],
                            "geprueft": [{"paket": "muster/beispiel-ha", "version": "v1.2.0"}]}, [pkt()], ZEIT)
    assert (r["neu"], r["ok"], len(r["probleme"])) == (3, False, 1)
    assert d["geprueft"] == {}  # wegen des fehlerhaften Eintrags noch nicht geprüft
    z = logik.zaehlen(logik.eintraege(d, HEUTE))
    assert (z["ungelesen"], z["ungelesen_muss"], z["ungelesen_lohnt"]) == (2, 1, 1)  # Unwichtiges zählt nicht
    hid = "muster-beispiel-ha:altes-weg"
    d["gelesen"][hid] = ZEIT
    assert logik.speichern(d, {"eintraege": [vorschlag(text="Neuer Text")]}, [], ZEIT)["aktualisiert"] == 1
    e = d["eintraege"][hid]
    assert e["nummer"] == 1 and e["text"] == "Neuer Text"
    assert logik.zaehlen(logik.eintraege(d, HEUTE))["ungelesen"] == 1  # bleibt gelesen


def test_spaeter_kommt_ungelesen_wieder():
    d = logik.leer()
    logik.speichern(d, {"eintraege": [vorschlag()]}, [], ZEIT)
    hid = next(iter(d["eintraege"]))
    d["gelesen"][hid] = ZEIT
    d["antworten"][hid] = hinweise.antwort_neu("spaeter", "2026-12-30", HEUTE, ZEIT)
    assert logik.zaehlen(logik.eintraege(d, HEUTE))["offen"] == 0
    assert logik.zaehlen(logik.eintraege(d, "2026-12-30"))["ungelesen"] == 1


def test_lauf_summiert_die_stapel():
    d = logik.leer()
    for i in range(2):
        logik.speichern(d, {"eintraege": [vorschlag(schluessel=f"s{i}")]}, [], ZEIT)
    logik.speichern(d, {"lauf": {"text": "Fertig"}}, [], ZEIT)
    assert d["laeufe"][0]["neu"] == 2 and d["lauf_offen"] is None


def test_url_und_geheimes():
    assert logik.eintrag_pruefen(vorschlag(url="javascript:alert(1)"))["url"] == ""
    assert "geheim123" not in logik.verdecken('api_key: "geheim123"')
    assert "abcdef" * 8 not in logik.verdecken("x = " + "abcdef" * 8)
    assert logik.suchen("a\nHass.Data alt\n", ["hass.data"]) == [(2, "hass.data", "Hass.Data alt")]
    assert logik.VERALTET.search("This will stop working in Home Assistant 2027.6")


def test_begrenzen_behaelt_offenes(monkeypatch):
    monkeypatch.setattr(logik, "MAX_EINTRAEGE", 2)
    d = logik.leer()
    logik.speichern(d, {"eintraege": [vorschlag(schluessel="i", art="info"), vorschlag(schluessel="a"),
                                      vorschlag(schluessel="b")]}, [], ZEIT)
    assert {e["art"] for e in d["eintraege"].values()} == {"muss"}


def test_betas_verdraengen_fertige_version_nicht():
    feed = [notiz(f"2.1.0-beta.{i}") for i in range(10, 0, -1)]
    assert logik.zu_kurz(feed, "2.0.0", None) and not logik.zu_kurz(feed[:3], "2.0.0", None)
    assert not logik.zu_kurz([*feed[:9], notiz("v2.0.0")], "2.0.0", None)
    assert logik.zu_kurz([*feed[:9], notiz("2.0.0")], "2.0.0", "1.9.0")
    api = logik.releases_lesen([
        {"tag_name": "2.1.0-beta.1", "prerelease": True}, {"tag_name": "x", "draft": True},
        {"tag_name": "2.0.0", "name": "Zwei", "published_at": "2026-12-20T10:00:00Z", "body": "## Neu\n- Eins"},
        {"tag_name": "2.0.0-rc1"}, {"tag_name": "1.9.9", "prerelease": True}, {"tag_name": "1.9.0"}])
    a = logik.auswahl(api, "v2.0.0", None)
    assert [n["version"] for n in a] == ["2.0.0", "1.9.0"]
    assert a[0]["text"] == "## Neu\n- Eins" and a[0]["datum"] == "2026-12-20" and "vorab" not in a[0]
    # Wer selbst eine Beta benutzt, behält sie
    assert [n["version"] for n in logik.auswahl(api, "2.1.0-beta.1", "2.0.0-rc1")] == [
        "2.1.0-beta.1", "2.0.0", "2.0.0-rc1", "1.9.0"]
    for v in ("v1.3.0b1", "1.0-rc.2", "2026.1.0-dev", "1.0.0-alpha"):
        assert logik._VORAB.search(v), v
    for v in ("v1.2.0", "2026.12.3", "1.0.0-ha", "1.2.0-card", "1.0.0.1"):
        assert not logik._VORAB.search(v), v


def test_uebersehen():
    p = pkt()
    assert logik.uebersehen({"liste": [notiz("v1.3.0b1")]}, p)
    assert not logik.uebersehen({"liste": [notiz("1.2.0")]}, p)
    assert not logik.uebersehen({"liste": [notiz("v1.3.0b1")], "leser": logik.LESER}, p)
    assert not logik.uebersehen({}, p)


def test_tun_als_text_wird_ein_schritt():
    """Ab 1.2.5: Ein einzelner Text bei „tun“ wird als ein Schritt angenommen, anderes weiter abgelehnt."""
    assert logik.eintrag_pruefen(vorschlag(tun="Option einschalten"))["tun"] == ["Option einschalten"]
    assert logik.eintrag_pruefen(vorschlag(tun=["a", "b"]))["tun"] == ["a", "b"]
    assert logik.eintrag_pruefen(vorschlag(tun=None))["tun"] == []
    d = logik.leer()
    r = logik.speichern(d, {"eintraege": [vorschlag(tun="Nur ein Satz")],
                            "geprueft": [{"paket": "muster/beispiel-ha", "version": "v1.2.0"}]}, [pkt()], ZEIT)
    assert r["ok"] and r["probleme"] == [] and d["geprueft"] == {"muster/beispiel-ha": "v1.2.0"}
    try:
        logik.eintrag_pruefen(vorschlag(tun={"a": 1}))
    except ValueError as fehler:
        assert "Liste" in str(fehler)
    else:
        raise AssertionError("tun als Objekt muss abgelehnt werden")
