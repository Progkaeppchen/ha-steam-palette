# Steam Palette

> **Disclaimer – 100 % mit ChatGPT erstellt, vollständig gevibecodet:** Der gesamte Integrationscode wurde mit ChatGPT erstellt. Der Projektverantwortliche hat die Idee, Anforderungen und Praxistests beigesteuert, aber keinen Code selbst geschrieben. Es werden keine persönlichen Credits für die Programmierung beansprucht. Die Software wird ohne Gewähr bereitgestellt; bitte vor der Nutzung prüfen und testen.

[English](README.md) · [Änderungsprotokoll](CHANGELOG.md)

<img src="custom_components/steam_palette/brand/icon@2x.png" alt="Steam-Palette-Icon" width="128">

Steam Palette erzeugt aus dem offiziellen Steam-Artwork des gerade gespielten Spiels eine Farbpalette für deine RGB-Lampen. Dabei kombiniert die Integration lokale Bildfarben und die räumliche Position der Lampen mit dominanten und kontrastierenden globalen Farben.

## Funktionen

- Automatische Erkennung des Spieltitels über einen Home-Assistant-Sensor und Auflösung der Steam-App-ID.
- Offizielle Steam-Artworks mit bevorzugtem Library Hero und alternativen Quellen.
- Beliebig viele Lampen mit individuellen X/Y-Koordinaten in Prozent.
- Einstellbare Gewichtung von Positionsfarben und globaler Farbvielfalt, inklusive farbiger Vorschau.
- Helligkeitsprofile pro Spiel und Lampe, Standard 100 %, keine automatische Korrektur.
- Lokaler Cache für App-ID, Artwork, Vorschau und Farbpalette; gemeinsames Löschen aller Daten eines Spiels.
- Dynamische Sensorattribute für Automationen, optional mit Layers, um eine vorhandene Grundbeleuchtung zu erhalten.

## Installation unter Home Assistant OS

Vorgesehene Mindestversion: Home Assistant 2026.3 (lokale Integrationsicons); diese Mindestversion ist noch nicht praktisch geprüft. Kein separater Docker-Dienst erforderlich. Du benötigst einen Sensor mit dem laufenden Spieltitel, Internetzugriff für unbekannte Spiele und RGB-fähige Lampen.

### Manuell installieren oder aktualisieren

1. ZIP entpacken und den vollständigen Ordner `custom_components/steam_palette` nach `/config/custom_components/steam_palette` kopieren. Beim Update den bisherigen Integrationsordner ersetzen.
2. Home Assistant neu starten.
3. Bei Neuinstallation: **Einstellungen → Geräte & Dienste → Integration hinzufügen** und nach **Steam Palette** suchen.
4. Bei einem Update den vorhandenen Integrationseintrag und `.storage` nicht löschen. Einstellungen, Entity-IDs, Helligkeitsprofile und Cache bleiben erhalten.

### Über HACS (nach Veröffentlichung)

Füge `https://github.com/Progkaeppchen/ha-steam-palette` in HACS unter **Benutzerdefinierte Repositories** mit der Kategorie **Integration** hinzu. Anschließend herunterladen, neu starten und die Integration hinzufügen. Ist Steam Palette bereits direkt in HACS gelistet, kannst du es über die Suche finden. Die Aufnahme in den offiziellen HACS-Katalog erfordert eine gesonderte Prüfung.

## Einstellungen

Unter **Einstellungen → Geräte & Dienste → Steam Palette → Konfigurieren**:
- Steam-Spielesensor auswählen (Standard: `sensor.steamos_device_current_app`).
- Lampen hinzufügen, bearbeiten oder entfernen. X=0 links, X=100 rechts; Y=0 oben, Y=100 unten.
- Farbgewichtung einstellen:

| Positionsgewichtung | Bedeutung |
| --- | --- |
| 100 % | Ausschließlich lokale Farben |
| 80 % | Überwiegend lokale Farben |
| 60 % | Ausgewogen, Akzentfarben reserviert (Standard) |
| 40 % | Starke Berücksichtigung unterschiedlicher Farbfamilien |
| 20 % | Globale Farbvielfalt hat Vorrang |
| 0 % | Maximale globale Farbvielfalt |

Bis einschließlich 60 % werden geeignete Farbfamilien reserviert, wenn ausreichend Lampen vorhanden sind. Oberhalb von 60 % wird die Reservierung reduziert. Die globale Palette ist auf sechs Farben begrenzt. Die Farberkennung und die Positionierung erfolgen heuristisch. Artworks können unterschiedliche Seitenverhältnisse besitzen; die Prozentkoordinaten beziehen sich jeweils auf das ausgewählte Bild.

Beispiel für fünf Lampen:

| Position | X | Y |
| --- | ---: | ---: |
| Links oben | 20 | 20 |
| Rechts oben | 80 | 20 |
| Links unten | 10 | 90 |
| Rechts mittig | 80 | 50 |
| Zentral mittig | 50 | 50 |

### Spielprofile und gespeicherte Daten

Sobald du ein Spiel startest, wird dessen Helligkeitsprofil angelegt. Unter **Spielprofile verwalten → Spiel auswählen → Helligkeiten bearbeiten** kannst du für jede Lampe 0–100 % einstellen oder alle zurücksetzen. Neue Spiele und Lampen erhalten 100 %. Beim aktuell laufenden Spiel werden Änderungen sofort in den Sensor übernommen.

Zum Löschen zunächst das betreffende Spiel beenden. Unter **Spielprofile verwalten → Spiel auswählen → Spielprofil vollständig löschen** bestätigen. Dadurch werden Artwork, Vorschau, Farbpalette und Helligkeitsprofil gemeinsam entfernt. Beim nächsten Spielstart werden sie neu erstellt. Eine automatische Alterslöschung findet nicht statt.

## Sensoren

| Standard-Entity-ID | Inhalt |
| --- | --- |
| `sensor.steam_palette_game` | Spieltitel und App-ID |
| `sensor.steam_palette_status` | Status der Titelsuche |
| `sensor.steam_palette_artwork` | Bild, Quelle, Abmessungen und Cache |
| `sensor.steam_palette_colors` | Farbstatus: `ready` signalisiert fertige Farben |

`lamp_colors` ist ein Dictionary mit den Entity-IDs als Schlüsseln. Jede Lampe besitzt unter anderem `rgb_color`, `hex`, `x`, `y`, `brightness_pct`. Der Sensor enthält außerdem `global_palette`, `preview_url`, `lamp_count`, `position_weight` und `palette_cached`. Technische Zustände für Automationen bleiben sprachunabhängig.

## Automation mit Layers

[Layers](https://github.com/lukab-dev/ha-layers) separat installieren. Anschließend den Inhalt der Datei [automation.yaml](automation.yaml) in den YAML-Editor einer Automation übernehmen. Passe bei Bedarf die Sensor-ID an, wenn Home Assistant eine andere vergeben hat.

Die Automation durchläuft dynamisch alle konfigurierten Lampen, setzt den Layer `steam_palette` mit Priorität 50 bei fertiger Berechnung und entfernt ihn bei `idle` oder `error` mit einem dreisekündigen Übergang. 0 % Helligkeit ergibt einen ausgeschalteten Layer. Achte darauf, dass der Spiel-Layer über deinem Basis-Layer liegt. Beende das Spiel, bevor du eine Lampe aus der Konfiguration entfernst, oder lösche ihren alten Layer ausdrücklich.

Steam Palette schaltet die Lampen nicht selbst und benötigt Layers nicht zur Farbextraktion. Andere Automationen können die Sensorwerte direkt verwenden.

## Dashboard

Den Inhalt von [dashboard.yaml](dashboard.yaml) als manuelle Karte hinzufügen. Die Karte zeigt die Vorschau des Artworks und die Farb- und Helligkeitstabelle aller Lampen. Falls die Vorschau nichts anzeigt, prüfe die URL in `preview_url` direkt im Browser sowie den Sensorstatus.

## Speicher, Datenschutz und Grenzen

- Profile werden intern über Home Assistant Storage gespeichert.
- Artwork, Metadaten, Farbpaletten und Vorschauen liegen in `/config/www/steam_palette/`. Über `/local/` bereitgestellte Dateien können ohne Anmeldung erreichbar sein. Speichere dort keine geheimen Daten.
- Bekannte Spiele und unveränderte Konfigurationen nutzen den Cache. Änderungen an Positionen, Gewichtung oder Bild führen zur Neuberechnung.
- Unbekannte Spiele benötigen Zugriff auf Steam. Nicht jedes Spiel hat ein verfügbares offizielles Artwork. Bei Fehlern entfernt die Beispielautomation den Spiel-Layer.
- Die Beleuchtung folgt dem Artwork, nicht dem Live-Bild des Spiels.
- Steam-Spielbilder werden erst zur Laufzeit heruntergeladen und sind nicht Bestandteil dieses Projekts. Das unabhängige Projekt steht in keiner offiziellen Verbindung zu Valve, Steam, Home Assistant oder Layers.

## Lizenz und Entwicklung

MIT-Lizenz ([LICENSE](LICENSE)), soweit am Projektmaterial Rechte bestehen; fremde Marken und heruntergeladene Artworks sind davon ausgenommen. Der GitHub-Codeowner bezeichnet den Projektverantwortlichen, nicht den menschlichen Programmierer.

Lokale Prüfungen: `python -m pip install Pillow aiohttp PyYAML`, danach `python -m unittest discover -s tests -v`. Sie ersetzen keinen Test in Home Assistant. Die Anleitung zur Veröffentlichung steht in [PUBLISHING.md](PUBLISHING.md).
