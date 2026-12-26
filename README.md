# SBG Player for OpenDeck

[Deutsch](#sbg-player-für-opendeck-deutsch)

SBG Player plays locally imported sounds from Stream Deck keys, including offline. Each key has its own volume and playback mode.

## Installation on Fedora

The plugin can run on other Linux distributions with the native Linux version of OpenDeck and the required dependencies. The installation steps below use Fedora as the example. Tested on Fedora 45 with OpenDeck 2.14.3. [OpenDeck for Linux](https://github.com/nekename/OpenDeck/blob/v2.14.3/README.md#linux)

1. Install the dependencies.

   ```bash
   sudo dnf install python3 python3-websockets python3-pillow ffmpeg-free pulseaudio-utils
   ```

2. In OpenDeck, select **Settings → Plugins → Install from file** and open [SBG-Player-1.0.1.streamDeckPlugin](dist/SBG-Player-1.0.1.streamDeckPlugin).

## Assigning sounds

1. Drag **SBG Player → Play sound** onto a key and open its settings.
2. Download a sound from [SoundboardGuys](https://soundboardguys.com/de/about) in your browser or use a local audio file. Select the file and optionally add artwork. Click **Import and assign**. Previously imported sounds are available in the **Local library**.
3. Set the volume and choose a playback mode. The options are **Overlap**, **Restart**, **Toggle**, and **Once**.

Supported audio formats are MP3, WAV, FLAC, and Ogg (Vorbis or Opus), up to 8 MiB and 90 seconds. Artwork can be imported as PNG, JPEG, or WebP up to 3 MiB.

If playback fails, check your audio connection with `pactl info`. If a sound is missing or its data is corrupted, import the original audio file again.

## Testing and packaging

```bash
PYTHONPATH=src/com.sbgplayer.local.sdPlugin python3 -B -m unittest discover -s tests -v
python3 scripts/package_plugin.py
```
Developed with support from OpenAI Codex.

## License

The SBG Player software is licensed under the GNU General Public License, version 3 only (`GPL-3.0-only`). See [LICENSE](LICENSE). The source code and packaging script are available in this repository. Imported sounds and artwork are subject to their own terms.

---

## SBG Player für OpenDeck (Deutsch)

[English](#sbg-player-for-opendeck)

SBG Player spielt lokal importierte Sounds per Stream-Deck-Taste ab, auch offline. Pro Taste lassen sich Lautstärke und Wiedergabemodus einstellen.

### Installation unter Fedora

Das Plugin kann auch unter anderen Linux-Distributionen mit der nativen Linux-Ausgabe von OpenDeck und den nötigen Abhängigkeiten verwendet werden. Die folgenden Installationsschritte zeigen Fedora als Beispiel. Getestet mit Fedora 45 und OpenDeck 2.14.3. [OpenDeck für Linux](https://github.com/nekename/OpenDeck/blob/v2.14.3/README.md#linux)

1. Installiere die Abhängigkeiten.

   ```bash
   sudo dnf install python3 python3-websockets python3-pillow ffmpeg-free pulseaudio-utils
   ```

2. Wähle in OpenDeck **Einstellungen → Plugins → Aus Datei installieren** und öffne [SBG-Player-1.0.1.streamDeckPlugin](dist/SBG-Player-1.0.1.streamDeckPlugin).

### Sounds zuweisen

1. Ziehe **SBG Player → Sound abspielen** auf eine Taste und öffne deren Einstellungen.
2. Lade den gewünschten Sound von [SoundboardGuys](https://soundboardguys.com/de/about) im Browser herunter oder verwende eine lokale Audiodatei. Wähle die Datei und bei Bedarf ein Vorschaubild. Klicke auf **Importieren und zuweisen**. Bereits importierte Sounds findest du in der **Lokalen Bibliothek**.
3. Stelle Lautstärke und Wiedergabemodus ein. Zur Auswahl stehen **Überlappend**, **Neustart**, **Umschalten** und **Einmalig**.

Audioformate sind MP3, WAV, FLAC und Ogg (Vorbis oder Opus) bis 8 MiB und 90 Sekunden. Vorschaubilder können als PNG, JPEG oder WebP bis 3 MiB importiert werden.

Bei Wiedergabeproblemen prüfe die Audioverbindung mit `pactl info`. Fehlt ein Sound oder sind seine Daten beschädigt, importiere die ursprüngliche Audiodatei erneut.

### Testen und paketieren

```bash
PYTHONPATH=src/com.sbgplayer.local.sdPlugin python3 -B -m unittest discover -s tests -v
python3 scripts/package_plugin.py
```

Entwickelt mit Unterstützung von OpenAI Codex.

### Lizenz

Die Software SBG Player steht unter der GNU General Public License, ausschließlich Version 3 (`GPL-3.0-only`). Siehe [LICENSE](LICENSE). Der Quellcode und das Paketskript sind in diesem Repository verfügbar. Für importierte Sounds und Vorschaubilder gelten die jeweiligen Lizenzbedingungen.
