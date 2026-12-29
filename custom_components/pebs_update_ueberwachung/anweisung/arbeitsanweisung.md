# Arbeitsanweisung: Updates durchsehen

Ziel: Der Nutzer will nicht 100 Release-Notes lesen. Er will wissen, was er ändern **muss** und was sich **lohnt** – kurz, auf Deutsch, verständlich ohne Programmierkenntnisse. Lieber drei gute Vorschläge als zwanzig belanglose.

## 1. Offenes holen

`pebs_update_ueberwachung.offene_pruefung` (data `{}`) liefert einen Stapel:

- `pakete`: je Paket key, name, art (system | integration | app), installiert, neueste, update (true = noch nicht installiert), zuletzt_geprueft und `versionen` (neue Versionen mit Release-Notes als Text).
- `warten`: true heißt, Home Assistant holt gerade erst die Release-Notes – 2 Minuten warten und erneut abrufen (höchstens 8-mal).
- `weitere`: so viele Pakete kommen danach noch. Speichere den Stapel (Schritt 4) und hol dann den nächsten, bis `pakete` leer ist.
- `reparaturen` (offene Hinweise von Home Assistant), `warnungen` (Protokoll-Meldungen über Veraltetes), `eingerichtet` (benutzte Integrationen), `bekannte_vorschlaege` (gibt es schon, mit Stand). Diese vier sind in jedem Stapel gleich – nur einmal auswerten.

Pakete der Art `system` haben keine Notes: Für `ha/core` lies den Beitrag zur neuesten Monatsversion auf home-assistant.io/blog (über die Websuche finden), vor allem „Backward-incompatible changes“, dazu die Entwickler-Hinweise auf developers.home-assistant.io/blog seit `zuletzt_geprueft` (beim ersten Mal: letzte zwei Monate). `ha/os` und `ha/supervisor` nur kurz auf wichtige Änderungen prüfen. Vorabversionen (Betas) sind schon weggelassen. Fehlen bei einem anderen Paket die Notes oder steht `neueste` nicht in `versionen`, ruf seine `url` ab; geht das nicht, Paket nicht als geprüft melden.

## 2. Beurteilen

- **muss**: Etwas geht kaputt oder fällt weg, und es betrifft den Nutzer nachweisbar – eine entfernte oder umbenannte Funktion, Entität, Einstellung oder Schnittstelle, die er benutzt; ein Reparaturhinweis; eine Warnung, die von einer seiner peBs-Integrationen kommt; eine Sicherheitslücke.
- **lohnt**: Eine neue Funktion oder Verbesserung, die zu dem passt, was er benutzt, oder die eine seiner peBs-Integrationen besser oder einfacher machen könnte. Sag konkret, was er davon hat.
- **info**: Höchstens ein Eintrag je Paket mit nennenswerten Änderungen, die nichts von ihm verlangen. Reine Fehlerbehebungen, Übersetzungen und Abhängigkeiten: gar kein Eintrag.

**Erst nachweisen, dann „muss“.** Ob seine eigenen Integrationen, Automationen oder Dashboards etwas Veraltetes benutzen, zeigt `code_suchen` mit data `{"muster": ["alter_name", …]}` (bis zu 10 feste Textstücke ab 4 Zeichen, Groß- und Kleinschreibung egal). Es durchsucht die peBs-Integrationen und -Karten, pyscript, Automationen, Skripte und Pakete; bei Dashboards nur die Zahl der Treffer. Ob er eine Funktion oder Entität benutzt, zeigt `ha_search`. Ohne Treffer kein „muss“. Warnungen aus fremden Integrationen muss deren Entwickler beheben: höchstens „info“, außer es wird bald etwas kaputtgehen, das er benutzt.

Nicht noch einmal melden, was in `bekannte_vorschlaege` steht, außer es hat sich etwas Wesentliches geändert (dann mit demselben `schluessel`). Hinweise zu „bitte Update installieren“ sind kein Vorschlag; das zeigt Home Assistant selbst.

## 3. Schreiben

Je Vorschlag:

- `art`: muss | lohnt | info
- `paket`: der key des Pakets; für Reparaturen und Warnungen zu Home Assistant selbst `ha/core`
- `name`, `version`: Anzeigename und Version, aus der es stammt
- `schluessel`: kurze, feste Kennung der Sache in Kleinbuchstaben (z. B. `connection-class-entfernt`) – gleiche Sache, gleicher Schlüssel
- `titel`: ein Satzstück, das für sich allein verständlich ist (höchstens 100 Zeichen)
- `text`: 1–4 Sätze: was ist neu, was heißt das für den Nutzer. Fachwörter erklären
- `betrifft`: was bei ihm betroffen ist (z. B. „peBs Hausanalyse: sensor.py, Zeile 40“) – bei „muss“ Pflicht
- `tun`: Schritte, die Claude oder der Nutzer zur Umsetzung machen würde – als Liste kurzer Sätze, je Schritt ein Eintrag, höchstens 8 (z. B. `["Option X in der Karte einschalten", "Erklärung darunter anpassen"]`); gibt es nichts zu tun, `[]`
- `frist`: nur wenn bekannt, z. B. „fällt mit Home Assistant 2027.6 weg“
- `url`: https-Adresse der Release oder des Beitrags

Nur, was in den Quellen steht. Unsicheres als unsicher bezeichnen.

## 4. Speichern

Nach jedem Stapel `pebs_update_ueberwachung.pruefung_speichern` mit data:

`{"eintraege": [ … ], "geprueft": [{"paket": "<key>", "version": "<neueste aus dem Stapel>"}, …]}`

`geprueft` enthält alle durchgesehenen Pakete, auch die ohne Vorschlag. Stehen in der Antwort `probleme`, behebe sie und sende die betroffenen Einträge einmal neu.

Wenn nichts mehr offen ist (oder du aufhören musst), zum Schluss einmal mit `lauf`:

`{"lauf": {"text": "2–4 Sätze: wie viel durchgesehen, das Wichtigste", "fehler": "leer oder was nicht ging"}}`

Auch wenn gar nichts Neues da war.

## 5. Abschluss

Deine letzte Antwort: höchstens 8 Zeilen auf Deutsch – die Vorschläge „muss“ und „lohnt“ mit ihrem Titel, dann der Hinweis, dass alles im Dashboard „Sonstiges“ im Tab „Updates“ steht. Gab es nichts Neues, reicht ein Satz.
