# peBs Update-Überwachung – Hinweise für die Arbeit am Repo

| Thema | Datei (in `custom_components/pebs_update_ueberwachung/`) |
|---|---|
| Pakete erkennen, Feed lesen, offene Prüfungen, Vorschläge prüfen, Zählung | `logik.py` (ohne Home Assistant) |
| Zustände beim Abhaken, Schlüssel für den Verbund | `hinweise.py` (wie in den anderen peBs-Integrationen) |
| Abruf, Reparaturen, Protokoll, Code-Suche, Speicher | `kern.py` |
| Dienste, Websocket, Karte anmelden | `__init__.py`, `services.yaml`, `translations/` |
| Sensoren | `sensor.py` |
| Karte | `frontend/pebs-update-ueberwachung-karte.js` |
| Text der geplanten Claude-Aufgabe / ausführlicher Ablauf | `anweisung/aufgabe.md` / `anweisung/arbeitsanweisung.md` |

- **Version** steht dreimal gleich: `manifest.json`, `const.py`, Karte. Push auf `main` mit neuer Nummer erzeugt Tag und Release von selbst. Commit-Betreff `x.y.z: Was ist neu`, darunter auf Deutsch, was sich ändert. Nie von Hand taggen. Danach im Marketplace `update_information` und `download`, Home Assistant neu starten.
- **Prüfen:** `python -m pytest -q tests`, `node --check` für die Karte.
- **Öffentliches Repo:** keine Namen, Zugangsdaten oder echten Daten des Nutzers.
- **Nur vorschlagen:** Die Integration installiert, ändert und startet nichts.
- **Pakete:** Update-Entitäten der Plattformen `marketplace` (früher `hacs`) und `hassio`; Schlüssel `besitzer/repo`, `ha/core|os|supervisor`, `app/<entität>`. Repos, deren Name mit „peBs“ beginnt, sind eigene: nicht überwacht, aber von `code_suchen` durchsucht.
- **Geprüft:** `daten["geprueft"][key]` = letzte von Claude durchgesehene Version. Fehlt sie, gelten Versionen der letzten `ERSTE_TAGE`. Apps bekommen beim ersten Sehen den aktuellen Stand als Ausgangspunkt.
- **Vorschläge:** Kennung = Paket + `schluessel` von Claude; dieselbe Kennung frischt auf und behält Nummer, Antwort und „gelesen“. `nummer` ist fest und wird nie neu vergeben. `info` zählt nie als ungelesen.
- **Zahlen:** orange = ungelesen und offen (`muss` + `lohnt`), auf jeder Stufe dieselbe Summe: Menü und Tab (peBs Menü-Zahlen, liest den Sensor), Reiter, Gruppe, „NEU“ am Eintrag. In der Karte heißt die Klasse `.g-zahl`; `.zahl` ist nur eine Anzahl.
- **Claude-Aufgabe:** Änderungen am Ablauf nur in `arbeitsanweisung.md` (kommt mit der Integration). Braucht Claude einen neuen Dienst, muss er auch in `aufgabe.md` – dann den Text der geplanten Aufgabe neu setzen.
- **Karte:** Die Blöcke „gleich in allen peBs-Karten“ (PebsPosition … PebsVerbund) unverändert aus den anderen Karten übernehmen. Neue Funktionen zugeklappt mit `_hilfe` auf dem betroffenen Reiter erklären.
- **Geplante Aufgabe:** Der gespeicherte Text ist `aufgabe.md` plus zwei Hinweise für Claude: die Shell zum Auswerten großer Antworten und Warten, und der BestPracticeKey von ha-mcp (`ha_get_skill_guide`). Bei der nächsten Version in `aufgabe.md` übernehmen.
- **Menü-Zahl:** Eintrag `pebs-update-ueberwachung-karte` in `www/peBs-menue-zahlen/peBs-menue-zahlen.js` (Liste `KARTEN`), Tab `updates` im Dashboard „Sonstiges“.
