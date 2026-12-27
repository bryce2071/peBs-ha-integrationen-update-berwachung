# peBs Update-Überwachung

Home-Assistant-Integration mit Karte: Was ändert sich bei den installierten Integrationen, Karten, Themes, Apps und bei Home Assistant selbst – und was davon geht dich an?

- **Home Assistant sammelt** zweimal am Tag die Release-Notes neuer Versionen (GitHub, ohne Schlüssel), offene Reparaturhinweise und Warnungen über Veraltetes („deprecated“) aus dem Protokoll.
- **Claude liest es** einmal pro Woche mit einer geplanten Aufgabe, sucht in den eigenen peBs-Integrationen, Automationen und Skripten nach Betroffenem und speichert Vorschläge.
- **Die Karte zeigt** sie in Gruppen: „Muss geändert werden“, „Lohnt sich für dich“ und zugeklappt „Unwichtig“. Ungelesene zählen in Orange, jeder Vorschlag hat eine feste Nummer.
- **Nichts passiert von allein:** Es wird nichts installiert, geändert oder neu gestartet.

> **Start von Home Assistant (ab 1.2.1):** Neu geholt wird erst, wenn Home Assistant fertig gestartet ist – so hält das
> Einlesen den Start nicht auf. Ein paar Minuten danach ist alles aktuell.

## Einrichten

1. Im Marketplace dieses Repo als eigenes Repository (Integration) hinzufügen, installieren, Home Assistant neu starten.
2. Einstellungen → Geräte & Dienste → Integration hinzufügen → „peBs Update-Überwachung“.
3. Karte `custom:pebs-update-ueberwachung-karte` in ein Dashboard einfügen (keine Ressource nötig).
4. In Claude eine geplante Aufgabe mit dem Text aus [`anweisung/aufgabe.md`](custom_components/pebs_update_ueberwachung/anweisung/aufgabe.md) anlegen, z. B. sonntags.

## Sensoren

- `sensor.pebs_update_ueberwachung_ungelesen` – ungelesene Vorschläge; Attribute `ungelesen_muss`, `ungelesen_lohnt`, `offen_muss`, `offen_lohnt`, `offen`
- `sensor.pebs_update_ueberwachung_letzte_pruefung` – wann Claude zuletzt durchgesehen hat

## Dienste

Für Claude: `anweisung`, `offene_pruefung`, `code_suchen`, `pruefung_speichern`. Sonst: `daten`, `aktualisieren`, `gelesen`, `hinweis_antwort`, `eintrag_erledigt`. Alle nur für Administratoren. `code_suchen` liest weder `secrets.yaml` noch gespeicherte Zugangsdaten und verdeckt, was wie ein Schlüssel oder Passwort aussieht.

## Lizenz

MIT – siehe [LICENSE](LICENSE).

## Haftungsausschluss

Privates Hobbyprojekt – kostenlos und ohne Gewähr. Die Nutzung erfolgt auf eigene Gefahr; prüfe Ergebnisse und
Einstellungen selbst, bevor du dich darauf verlässt.

*Private hobby project, provided free of charge and without any warranty – use at your own risk.*
