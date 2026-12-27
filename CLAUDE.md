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
- **Geplante Aufgabe:** Der gespeicherte Text ist genau `aufgabe.md` (seit 1.0.2 mit den Hinweisen zu Shell und BestPracticeKey). Die Aufgabe in einem Chat **ohne** angehängtes GitHub-Repo anlegen – sonst hängt sie am Repo und schlägt fehl, sobald es weg ist.
- **Betas (ab 1.0.2):** Der GitHub-Feed zeigt nur zehn Einträge. Fehlt darin die angebotene oder die zuletzt geprüfte Version (`logik.zu_kurz`), holt `kern._api` 60 Releases über die GitHub-API (ohne Schlüssel, 60 Abrufe je Stunde). `logik.auswahl` lässt Vorabversionen weg. `logik.LESER` erhöhen, wenn gespeicherte Notes neu geholt werden müssen (`uebersehen`).
- **Menü-Zahl:** Eintrag `pebs-update-ueberwachung-karte` in `www/peBs-menue-zahlen/peBs-menue-zahlen.js` (Liste `KARTEN`), Tab `updates` im Dashboard „Sonstiges“.

## Dubletten (Regel für alle peBs-Integrationen, festgelegt am 27.12.2026)

- Wunsch des Nutzers: Vor jedem automatischen Anlegen oder Übernehmen prüfen, ob es das schon gibt.
  - Sicher doppelt: das neue Exemplar von selbst weg, das ältere bleibt mit allem, was daran hängt. Nur eine Meldung
    „… war eine Dublette“ – keine Aufgabe, zählt nirgends mit –, mit „Zurückholen“, wo es geht.
  - Unsicher: eine Frage „Ist das doppelt?“ mit Ja und Nein und beiden Dokumenten bzw. Einträgen direkt darunter
    (nebeneinander, am Handy untereinander). Nur dann eine Aufgabe.
  - Anderes Datum, anderer Betrag, andere Nummer oder eine andere Person im Haushalt: kein Doppel, keine Frage.
- Dokumente (Paperless, Synology Drive) prüft und löscht nur peBs Assistent; hier geht es um die eigenen Einträge.
  Vorbild: Repo peBs-Assistent, `dubletten_logik.py`, `dubletten.py`, in der Karte `_dublettenHtml` und
  `_dubletteFrageHtml` (dort in der CLAUDE.md: „Dubletten ab“).
- Diese Regel ist hier nur festgehalten. Was es in dieser Integration schon gegen Doppeltes gibt, steht oben; bei der
  nächsten passenden Änderung angleichen. Verlangt eine Regel oben ausdrücklich ein OK vor dem Löschen, vorher fragen.

## Aktualisieren-Knopf und „Zuletzt aktualisiert“ (feste Regel für alle peBs-Karten, 27.12.2026)

- Jeder Knopf, der Daten neu holt, nutzt den gemeinsamen Baustein `PebsAktualisieren` (Attribut `data-pebs-ak`, unverändert
  aus den anderen Karten): Solange es läuft, dreht sich das ⟳; danach kurz ✓ (grün) oder rot mit dem Grund. Holt die
  Integration von selbst Daten, setzt die Karte `data-pebs-ak="laeuft"`.
- Beim Knopf steht immer `pebsStand(zeit)`: „Zuletzt aktualisiert: TT.MM.JJJJ, HH:MM Uhr“ – mit Datum, nicht „Stand“,
  „heute“ oder „vor 5 Min.“. `zeit` ist der letzte gelungene Abruf der Integration; lädt der Knopf nur die Ansicht neu,
  der Zeitpunkt dieses Ladens. Nach dem Aktualisieren muss dort die neue Zeit stehen.
- `pebsStand` steht direkt hinter `PebsAktualisieren` und ist in allen peBs-Karten gleich.

## „Antworten“ im Baustein „Weitergeben“ (gemeinsamer Baustein, von Anfang an; Erklärung in der Karte ab 1.1.1)

- Wunsch des Nutzers (20.12.2026): direkt unter Claudes Antwort antworten können, ohne woandershin zu springen.
- Unter der letzten beantworteten Rückfrage aus „Claude fragen“ steht „Antworten“ – das Feld öffnet sich genau dort
  (`fragenFormular(karte, k, auf)`), gesendet über `pebs_assistent.frage` mit `antwort_auf`; Claude sieht dabei Frage
  und Antwort davor. Erklärung zugeklappt in der Hilfe („Claude antworten“). Abhaken durch Claude: diese
  Karte gibt bei offenen Einträgen `erledigen` (domain, ziel, was) mit, der peBs Assistent ruft danach
  `eintrag_erledigt` auf (ab Assistent 1.68.0). Den Baustein in allen peBs-Karten gleich halten (Vorlage: eine
  aktuelle Karte, z. B. peBs Kontoauszüge).

## Fragen an Claude als orange Zahl (ab 1.2.0, Regel für alle peBs-Karten mit „Claude fragen“)

- Wunsch des Nutzers (27.12.2026): Alles, was er in Home Assistant in ein Claude-Feld eingibt, bekommt eine orange Zahl
  und zählt in jedem Bereich mit, wo das geht – vom Absenden, bis die Antwort gesehen ist.
- Der Baustein „Weitergeben“ (gleich in allen peBs-Karten, Stand peBs Assistent 1.97.0) schickt beim Fragen den Reiter
  mit (`pebsReiter()` der Karte) und hat die Helfer `claudeAnzahl` (je Eintrag, Schlüssel wie bei
  `PebsWeitergeben.knoepfe`), `claudeJeReiter` (Fragen ohne oder mit unbekanntem Reiter zählen beim angegebenen Reiter,
  so ergeben die Reiter zusammen alle Fragen der Karte), `claudeZahl` (orange mit Sprechblase, `.pebs-claude-zahl`) und
  `claudeNeu` (in `set hass`: neu zeichnen, wenn sich die Zahlen ändern). Daten: `sensor.pebs_assistent_in_arbeit`,
  Attribute `claude_schluessel` und `claude_reiter`. peBs Menü-Zahlen färbt die Zahl grau, wenn „Fragen an Claude“ der
  Karte nicht mitzählt.
- Hier: Zahl an den Reitern (`claudeJeReiter`, ältere Fragen ohne Reiter beim ersten Reiter), `pebsReiter()` = `this._tab`, `set hass` zeichnet bei `claudeNeu` neu. Die Hinweise tragen die Zahl am Knopf „Claude fragen“ (peBs Menü-Zahlen). Hilfe: Punkt in „Wichtig zu wissen“.
- Neue Einträge mit „Claude fragen“ bekommen die Zahl ebenso, neue Bereiche die Summe ihrer Einträge.

## Zeitgeber erst nach dem Start (ab 1.2.1, gemeinsamer Baustein)

- `nach_start.py` ist in allen Integrationen mit diesem Baustein gleich (Änderungen überall mitziehen): `async_call_later`
  und `async_track_time_interval` von dort statt aus `homeassistant.helpers.event` nehmen – `tests/test_nach_start.py`
  prüft das. Die Zeit läuft erst ab dem fertigen Start. Grund: Home Assistant wartet am Ende des Starts auf alle
  angemeldeten Aufgaben, höchstens 5 Minuten; das Einlesen hielt den Start so lange auf. Auch der erste Lauf beim Start
  gehört dahin – kein `hass.async_create_task` in `async_start`.
  Eingebaut in (Stand 27.12.2026): Assistent, Kostenaufstellung, Versicherungen, Strom & Wasser, Gehaltsabrechnungen,
  Kontoauszüge, Krankenkassenleistungen, Diabetes-Live, Hausanalyse, Garantieablaufliste, Google Play, Laborwerte,
  Einkäufe, Update-Überwachung, Grundlast, YouTube-Serien, FRITZ!Box-Infos, BVB-Infos, Geräteverwaltung. Bewusst nicht:
  YourLoops und Medikamente (Alarme und Erinnerungen sollen nach einem Neustart nicht später kommen), Warmwasser und
  Aquarium (Steuerung), Logs-Auswertung (misst den Start selbst); Fahrtenbuch und Dawarich warten schon selbst mit
  `async_at_started`; die übrigen haben beim Start keine solche Aufgabe.

## Veröffentlichung: Lizenz, Haftungsausschluss, keine echten Daten

Das Repo ist öffentlich. Seit 6.12.2026 gilt (so für alle peBs-Repos festgelegt):

- Lizenz MIT (Datei `LICENSE`). Die README endet mit dem Abschnitt „Haftungsausschluss“ (privates Hobbyprojekt,
  kostenlos und ohne Gewähr, Nutzung auf eigene Gefahr, darunter eine englische Zeile) – beim Überarbeiten der
  README stehen lassen.
- Tests, Beispiele und Kommentare nur mit erfundenen Namen und Orten (z. B. „Musterstadt“): keine echten Namen,
  Adressen, Koordinaten, Kennzeichen, Vertrags- oder Versichertennummern, Zugangsdaten oder Messwerte.
