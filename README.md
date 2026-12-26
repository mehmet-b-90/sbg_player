# SBG Player für OpenDeck

SBG Player legt ausgewählte Sounds auf die Tasten eines Stream Decks. Das eigenständige Plugin importiert Audiodateien sowie optionale Vorschaubilder, verwaltet sie in einer lokalen Bibliothek und spielt sie auch offline ab. Jede Taste hat eine eigene Lautstärke und einen eigenen Wiedergabemodus. Der Einstellungsbereich folgt der Sprache von OpenDeck und unterstützt Deutsch und Englisch.

**SoundboardGuys-Zugriff.** Die Katalogsuche, die Online-Hörprobe und der Download erfolgen auf SoundboardGuys im Browser. Anschließend lassen sich die Dateien im Plugin vorhören und zuweisen. Eine SoundboardGuys-URL kann als Quelle gespeichert werden und findet einen zuvor importierten Sound auch offline wieder. Für bisher unbekannte URLs kann das Plugin öffentlich erreichbare Seitendaten abrufen. Eine direkte Katalogsuche oder ein automatischer Audio-Download in OpenDeck sind derzeit nicht verfügbar. [SoundboardGuys – So funktioniert die Plattform](https://soundboardguys.com/de/about)

## Installation unter Fedora

Für die native Linux-Ausgabe von OpenDeck. Getestete Umgebung ist Fedora 45 mit OpenDeck 2.14.3. Das Plugin benötigt Python 3.11 oder neuer, `websockets` ab 15, Pillow, FFmpeg für den Import und `pacat` für die Wiedergabe. Die Fedora-Abhängigkeiten sind über DNF verfügbar. [OpenDeck-Releases](https://github.com/nekename/OpenDeck/releases/tag/v2.14.3) · [Fedora-Paket für websockets](https://packages.fedoraproject.org/pkgs/python-websockets/python3-websockets/) · [FFmpeg Free](https://packages.fedoraproject.org/pkgs/ffmpeg/ffmpeg-free/) · [PulseAudio-Werkzeuge](https://packages.fedoraproject.org/pkgs/pulseaudio/pulseaudio-utils/)

1. Installiere OpenDeck bei Bedarf über das Fedora-RPM aus dem verlinkten Release. Wähle die zu deinem System passende Architektur. Hinweise zur Geräteerkennung und zu den udev-Regeln stehen in der [Linux-Installationsanleitung von OpenDeck](https://github.com/nekename/OpenDeck/blob/v2.14.3/README.md#linux).
2. Installiere die Abhängigkeiten im Terminal. Falls bereits ein vollständiges `ffmpeg` installiert ist, kannst du `ffmpeg-free` aus dem Befehl weglassen.

   ```bash
   sudo dnf install python3 python3-websockets python3-pillow ffmpeg-free pulseaudio-utils
   ```

3. Öffne in OpenDeck **Einstellungen → Plugins → Aus Datei installieren** und wähle [SBG-Player-1.0.0.streamDeckPlugin](dist/SBG-Player-1.0.0.streamDeckPlugin).
4. Ziehe die Aktion **SBG Player → Sound abspielen** auf eine Taste und klicke auf die Taste, um ihren Einstellungsbereich zu öffnen.

Die Wiedergabe benötigt eine erreichbare PulseAudio-Sitzung. Auf Fedora Workstation stellt `pipewire-pulseaudio` normalerweise den passenden Server bereit. `pactl info` zeigt den aktiven Server. [PipeWire-PulseAudio-Paket für Fedora](https://packages.fedoraproject.org/pkgs/pipewire/pipewire-pulseaudio/)

## Sounds zuweisen

1. Öffne **Von SoundboardGuys importieren → SoundboardGuys öffnen**. Suche und höre den gewünschten Sound auf der Website vor. Lade die gewünschte Audiodatei über die sichtbare Download-Funktion herunter. Ein Bild kannst du optional separat speichern, sofern es zur Verwendung freigegeben ist.
2. Füge bei Bedarf die HTTPS-Adresse der Soundseite ein. **SoundboardGuys öffnen** öffnet dann diese Seite. **Seitendaten laden** prüft zuerst den lokalen Cache. Wenn der Sound noch fehlt und die Seite die Abfrage zulässt, übernimmt das Plugin den öffentlich angegebenen Soundnamen und ein vorhandenes Vorschaubild. Du kannst einen eigenen Namen und ein eigenes Bild wählen.
3. Wähle **Audiodatei** und gegebenenfalls **Vorschaubild**. Mit **Hörprobe** prüfst du die Lautstärke. **Importieren und zuweisen** speichert den Sound und setzt das Tastenbild. Die Formate sind MP3, WAV, FLAC und Ogg (Vorbis oder Opus) bis 8 MiB und 90 Sekunden sowie PNG, JPEG oder WebP bis 3 MiB. Bei Bildern gelten zusätzlich 16 Megapixel und 8.192 Pixel pro Kante.
4. Zum Wiederverwenden öffne die **Lokale Bibliothek**. Suche nach Name oder gespeicherter Quelle und wähle **Hörprobe** oder **Zuweisen**. Du kannst eine gespeicherte Sound-URL auch über **Seitendaten laden → Aus Cache zuweisen** verwenden.
5. Lege Lautstärke und Wiedergabemodus für diese Taste fest. **Entfernen** löst die Zuweisung. Ein anderer Import oder Bibliothekseintrag ersetzt sie.

| Modus | Verhalten bei erneutem Drücken |
| --- | --- |
| Überlappend | Startet eine zusätzliche Instanz. |
| Neustart | Stoppt die laufende Instanz und startet den Sound von vorne. |
| Umschalten | Stoppt den laufenden Sound. Der nächste Druck startet ihn wieder. |
| Einmalig | Ignoriert weitere Tastendrücke während der Wiedergabe. |

Die Lautstärke reicht von 0 bis 100 Prozent. Hörproben verwenden denselben Ausgabepfad und dieselbe Lautstärke. Beim Wechsel der Taste im Einstellungsbereich stoppt die Hörprobe. Beim Verlassen des aktiven Profils stoppt die Wiedergabe der ausgeblendeten Tasten.

## Cache und Profile

OpenDeck speichert die Tastenreferenz, Lautstärke und den Modus in seinem Profil. Der Mediencache liegt unter `${XDG_DATA_HOME:-$HOME/.local/share}/opendeck/plugin-data/com.sbgplayer.local/cache`. Das Verzeichnis liegt außerhalb des installierten Plugin-Ordners, weil OpenDeck diesen bei einem Update ersetzt. Die Dateien bleiben bei einem Neustart, Plugin-Update oder einer Deinstallation erhalten. Beim Entfernen des Plugins kann OpenDeck die Tasten aus den Profilen entfernen. [OpenDeck-Installer-Implementierung](https://github.com/nekename/OpenDeck/blob/v2.14.3/src-tauri/src/events/frontend/plugins.rs)

```text
cache/
├── audio/       # PCM, 48 kHz, Stereo, S16LE
├── images/      # PNG, 144 × 144, mit transparenten Rändern
└── metadata/   # JSON mit Name, Quelle und Prüfsummen
```

Identische Eingabedateien teilen sich über ihren SHA-256-Dateihash einen Eintrag. Der Import verwendet vorhandene intakte Audiodaten. Unterschiedliche Encodierungen desselben Sounds erhalten eigene Einträge. Zu einem Eintrag gehören ein gemeinsamer Name und ein gemeinsames Bild. Ein erneuter Import derselben Audio-Datei mit neuem Bild ersetzt das gemeinsame Bild. OpenDeck skaliert das 144-Pixel-PNG für die jeweilige Taste. Falls das Bild fehlt, erscheint das Standardmotiv.

Beim Abspielen prüft das Plugin die gespeicherte Audiodatei. Bei einem beschädigten oder fehlenden Eintrag importiere dieselbe ursprüngliche Datei erneut. Füge das Bild beim Reparaturimport bei Bedarf wieder hinzu. Der gleiche Dateiinhalt stellt die Referenz auch für andere Tasten wieder her. Eine anders kodierte Ersatzdatei muss den betroffenen Tasten neu zugewiesen werden.

**Cache-Eintrag löschen** entfernt den gewählten Sound aus der lokalen Bibliothek. Lege vor dem Löschen die Zuweisungen ab, die ihn verwenden. Das Plugin schützt die ihm in der laufenden Sitzung bekannten Zuweisungen. Prüfe vor dem Bestätigen auch andere Profile, deren Zuweisungen OpenDeck dem Plugin nicht vollständig meldet.

## Technische Analyse und Umsetzung

- **OpenDeck.** OpenAction verwendet einen lokalen WebSocket und ein Manifest in einem `.sdPlugin`-Verzeichnis. Das mitgelieferte Starter-Pack zeigt plattformspezifische Einstiegspunkte und eine eigene Einstellungsoberfläche. SBG Player nutzt einen Linux-Launcher und einen Python-Prozess für `registerPlugin`, `keyDown`, `willAppear`, Aktionsspeicherung und `setImage`. Das HTML-Panel tauscht Daten über die dokumentierten Property-Inspector-Ereignisse mit dem Backend aus. [OpenAction-Dokumentation](https://openaction.amankhanna.me/overview.html) · [Starter-Pack-Manifest](https://github.com/nekename/OpenDeck/blob/v2.14.3/plugins/com.amansprojects.starterpack.sdPlugin/assets/manifest.json) · [Registrierung](https://openaction.amankhanna.me/api/registration.html) · [Bildevents](https://openaction.amankhanna.me/api/serverbound/states.html)
- **SoundboardGuys.** Öffentlich sichtbare Seiten zeigen die Katalogsuche, lokalisierte Soundseiten, Bilder, Hörproben und die Download-Funktion. SoundboardGuys bietet außerdem ein eigenes Windows-Plugin für Elgatos App an. Am 25. Dezember 2026 war keine dokumentierte öffentliche Schnittstelle für Suche oder Audiodateien auffindbar. Direkte Abrufe von Soundseiten und Sitemap lieferten HTTP 403 mit Cloudflare-Challenge. Die Nutzungsbedingungen untersagen unautorisierten Zugriff und Eingriffe in den Plattformbetrieb. Das Plugin beschränkt direkte Zugriffe auf freigegebene HTTPS-Seitendaten und Bildformate und bricht bei Sperren oder Ratenlimits ab. Die HTML-Metadaten sind optional und können sich ändern. [Soundseite](https://soundboardguys.com/de/sound/iphonenotification) · [Offizielles SoundboardGuys-Plugin](https://soundboardguys.com/stream-deck) · [Nutzungsbedingungen](https://soundboardguys.com/terms) · [robots.txt](https://soundboardguys.com/robots.txt)
- **Linux-Audio.** FFmpeg dekodiert beim Import in ein festes PCM-Format. Bei Tastendruck übergibt das Plugin die geprüften Cache-Daten an einen kurzlebigen `pacat`-Prozess. Der Pfad bleibt ohne Netzwerk nutzbar und benötigt zur Wiedergabe keinen FFmpeg-Aufruf. Import, optionale HTTPS-Anfragen und Dateiarbeit laufen außerhalb der WebSocket-Ereignisschleife. [FFmpeg-Dokumentation](https://ffmpeg.org/ffmpeg.html) · [Fedora PulseAudio-Werkzeuge](https://packages.fedoraproject.org/pkgs/pulseaudio/pulseaudio-utils/)
- **Validierung.** Der Import prüft Dateigrößen, Audio-Signaturen und Bilddaten. FFmpeg erhält nur einen Eingabestream mit festem Demuxer. Das Plugin überprüft HTTPS-Hosts und Weiterleitungen. Der Cache verwendet interne Dateinamen und atomare Schreibvorgänge. Symbolische Links innerhalb des Cache-Pfads werden beim Öffnen abgewiesen.

Der Quellcode liegt unter `src/com.sbgplayer.local.sdPlugin/`. `catalog.py` verarbeitet optionale öffentliche Metadaten, `cache.py` verwaltet lokale Daten, `media.py` konvertiert Dateien, `playback.py` steuert die Ausgabe und `opendeck.py` implementiert die Aktion. Der Property Inspector liegt in `inspector/`.

## Bauen, testen und paketieren

Das Backend wird als Python-Quellcode ausgeliefert. Für das Paket ist kein Compiler erforderlich.

```bash
PYTHONPATH=src/com.sbgplayer.local.sdPlugin python3 -B -m unittest discover -s tests -v
python3 scripts/package_plugin.py
unzip -t dist/SBG-Player-1.0.0.streamDeckPlugin
```

Das Skript schreibt ein ZIP-Archiv mit einem einzelnen `.sdPlugin`-Wurzelordner und ausführbarem Linux-Launcher. Die 22 automatisierten Tests verwenden synthetische Dateien und prüfen URL-Validierung, Sperren, Bildskalierung, Cache-Wiederherstellung, parallele Importe, Wiedergabemodi und den OpenAction-Nachrichtenfluss über einen lokalen Testserver.

Ein zusätzlicher Test mit OpenDeck 2.14.3 bestätigte Import und Zuweisung an zwei virtuelle Tasten, die Zustellung der Tastenbilder, die Ausgabe über PipeWire und die Wiederherstellung nach einem OpenDeck-Neustart. Ein WebKit-Test prüfte den deutschsprachigen Einstellungsbereich mit Dateiimport, Tastenbild, Lautstärkeregler und lokaler Suche. Die physische Stream-Deck-Hardware war in der Testumgebung nicht verfügbar.

## Fehlerbehebung und bekannte Grenzen

| Symptom | Vorgehen |
| --- | --- |
| SoundboardGuys meldet HTTP 403 oder Seitendaten fehlen | Öffne die Seite im Browser und verwende die dort angebotene Download-Funktion. Die lokale Bibliothek bleibt verfügbar. |
| URL ungültig oder Soundseite entfernt | Verwende die HTTPS-Adresse einer einzelnen Soundseite unter `/sound/…` oder beispielsweise `/de/sound/…`. Einen bereits importierten Sound findest du weiterhin in der lokalen Bibliothek. |
| Leere Vorschau oder ungültiges Format | Prüfe Datei, Codec und Größenlimit. `ffmpeg -version` bestätigt, dass der Decoder im Suchpfad verfügbar ist. |
| Taste zeigt das Standardbild | Wähle beim Import ein Bild. Wenn OpenDeck für die Taste ein manuelles Bild überschreibt, setze die Bildanpassung im Tasten-Editor auf das Plugin-Bild zurück. |
| Taste meldet fehlende oder beschädigte Daten | Importiere die ursprünglichen Dateien erneut. Prüfe Schreibrechte und freien Speicher im Cache. |
| Wiedergabefehler | Prüfe `pactl info`, das aktive Ausgabegerät und die Tastenlautstärke. `command -v pacat` sollte den Player finden. |
| Einstellungen melden keine Verbindung | Prüfe die installierten Python-Pakete und lade das Plugin über die Plugin-Verwaltung neu. |

Das Plugin-Protokoll heißt `com.sbgplayer.local.sdPlugin.log`. Du findest es im Unterordner `plugins` des über OpenDeck geöffneten Protokollordners. Das Plugin begrenzt die gleichzeitige Wiedergabe auf acht Instanzen pro Taste und 24 insgesamt. Unterstützt wird die native Linux-Ausgabe. Für OpenDeck als Flatpak sowie für Windows und macOS ist dieses Paket nicht eingerichtet.
