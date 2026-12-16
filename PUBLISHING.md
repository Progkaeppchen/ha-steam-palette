# Veröffentlichung auf GitHub und HACS

Version 1.0.0 ist die stabile, in Home Assistant getestete Fassung. Der folgende Ablauf veröffentlicht sie; das ZIP allein ist noch kein GitHub-Release.

## 1. Repository erstellen und befüllen

- [Neues Repository](https://github.com/new): Owner `Progkaeppchen`, Name `ha-steam-palette`, Public; kein automatisch generiertes README, keine zusätzliche Lizenz und keine .gitignore.
- Beschreibung: `Artwork-based RGB ambient lighting for Home Assistant using Steam game artwork.`
- In GitHub den **Inhalt des entpackten Archivs** hochladen, inklusive der Ordner `.github` und `custom_components` und aller übrigen Dateien. ZIP nicht als einzelne Datei hochladen, keinen zusätzlichen umschließenden Ordner erzeugen.
- Auf der Repository-Seite unter About (Zahnradsymbol) Topics setzen: `home-assistant`, `hacs`, `steam`, `ambient-lighting`. Issues aktiviert lassen.
- Wurde der erste Workflow gestartet, bevor alle Topics gesetzt waren, die Prüfung über Actions erneut starten.

Alternativ auf einem Rechner mit installiertem Git und GitHub CLI im entpackten Ordner ausführen:

```bash
gh auth login --web --git-protocol https
git init -b main
git add .
git commit -m "Initial release of Steam Palette 1.0.0"
gh repo create Progkaeppchen/ha-steam-palette --public --source=. --remote=origin --push --description "Artwork-based RGB ambient lighting for Home Assistant using Steam game artwork."
gh repo edit Progkaeppchen/ha-steam-palette --add-topic home-assistant,hacs,steam,ambient-lighting
```

Dieser CLI-Ablauf ist ausschließlich für ein noch nicht existierendes Repository vorgesehen. Falls Git noch keine Identität kennt, Git-Namen und E-Mail gemäß eigener GitHub-Einstellungen konfigurieren. Zugangsdaten nicht in Dateien oder Chats speichern.

## 2. Prüfungen

In [Actions](https://github.com/Progkaeppchen/ha-steam-palette/actions) müssen die Jobs `hacs`, `hassfest` und `regression` erfolgreich sein. Keine vorgeschriebenen Prüfungen ignorieren. Gegebenenfalls nach Korrekturen erneut prüfen.

## 3. Release veröffentlichen

Erst nach den bestandenen Prüfungen: [Create a new release](https://github.com/Progkaeppchen/ha-steam-palette/releases/new). Tag `1.0.0` für den geprüften Commit, Titel `Steam Palette 1.0.0`, Inhalt aus `RELEASE_NOTES.md`. Pre-release nicht aktivieren. Den vollständigen Release veröffentlichen; GitHub erstellt automatisch Quellcode-Archive. Ein zusätzlicher ZIP-Upload ist nicht erforderlich.

## 4. Benutzerdefinierte HACS-Installation

In Home Assistant HACS öffnen → Drei-Punkte-Menü → Benutzerdefinierte Repositories. URL `https://github.com/Progkaeppchen/ha-steam-palette`, Kategorie Integration. Hinzufügen und Steam Palette 1.0.0 herunterladen. Vor dem Update ein Backup anlegen, den bestehenden Integrationseintrag und .storage nicht löschen. HA neu starten und prüfen.

## 5. Aufnahme in den offiziellen HACS-Katalog

Wenn das öffentliche Repository als benutzerdefiniertes Repository funktioniert, die offiziellen Actions bestanden sind und ein vollständiger Release veröffentlicht ist:
- [hacs/default](https://github.com/hacs/default) mit dem persönlichen GitHub-Konto forken.
- Im Fork einen neuen Branch **ausgehend von master** erstellen (z. B. `add-steam-palette`).
- In der Datei `integration` die Zeile `"Progkaeppchen/ha-steam-palette"` als korrekt kommaseparierten JSON-Eintrag alphabetisch einsortieren.
- Pull Request aus diesem Branch gegen `hacs/default:master` öffnen. Die aktuelle PR-Vorlage vollständig und wahrheitsgemäß ausfüllen und Änderungen durch Maintainer erlauben.
- Review abwarten; die Aufnahme ist nicht garantiert und kann Monate dauern.

Offizielle Referenzen:
- [HACS integration requirements](https://www.hacs.xyz/docs/publish/integration/)
- [HACS default repositories](https://www.hacs.xyz/docs/publish/include/)
- [HACS validation action](https://www.hacs.xyz/docs/publish/action/)
