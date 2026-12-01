# LAN Hub

Ein lokales Web-Dashboard für dein Heimnetz – Geräte finden, Smartphones per ADB steuern, Dateien teilen und SSH im Browser.

Gebaut mit **FastAPI** und einer schlanken HTML/CSS/JS-Oberfläche. Läuft auf deinem Rechner und ist im LAN unter `http://<deine-ip>:8765` erreichbar.

## Funktionen

- **Netzwerk-Scanner**: findet Geräte im lokalen Netz (ARP, Ping-Sweep, Port-Checks, mDNS) und erkennt Hersteller anhand der MAC-Adresse
- **Wake-on-LAN**: weckt Rechner und Geräte per Magic Packet
- **Geräteverwaltung**: eigene Namen und Typen für gefundene Geräte speichern
- **Android-Fernsteuerung über ADB (WLAN)**:
  - Pairing und Verbindung ohne Kabel
  - Live-Bildschirm über Screenshots oder `scrcpy`
  - Tippen, Wischen, Tasten, Texteingabe und Entsperren
  - UI-Baum lesen, Elemente per Text antippen, Makros ausführen
  - installierte Pakete auflisten und Apps starten
- **Dateiaustausch**: Dateien hochladen, herunterladen und löschen, geteilte Zwischenablage, QR-Code für den Schnellzugriff vom Handy
- **SSH-Terminal im Browser**: WebSocket-basierte Shell zu einem Host im Netz

## Voraussetzungen

- Linux mit Python 3.11 oder neuer
- Für die Android-Fernsteuerung: `adb` (Android Platform Tools)
- Optional für den Live-Bildschirm: `scrcpy`

```bash
sudo apt install android-tools-adb scrcpy
```

## Starten

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./start.sh
```

Danach im Browser öffnen: <http://localhost:8765>

Der Server lauscht auf `0.0.0.0`, damit auch andere Geräte im LAN zugreifen können. Der Port lässt sich in `start.sh` ändern.

## Projektstruktur

| Datei | Aufgabe |
| --- | --- |
| `server.py` | FastAPI-App, REST-Endpunkte und WebSockets |
| `network_scanner.py` | LAN-Scan, Herstellererkennung, Wake-on-LAN |
| `adb_controller.py` | ADB- und scrcpy-Steuerung |
| `share_and_ssh.py` | Dateiaustausch, Zwischenablage, SSH-Bridge |
| `static/` | Weboberfläche (HTML, CSS, JavaScript) |

## Hinweise

- Der erste Netzwerk-Scan kann einige Sekunden dauern, weil alle Adressen im Subnetz angepingt werden.
- ADB-Pairing erfordert die Entwickleroptionen und „Drahtloses Debugging“ auf dem Android-Gerät.
- Geteilte Dateien und Gerätenamen bleiben lokal und werden nicht nach außen gesendet.

## Lizenz

MIT – siehe [LICENSE](LICENSE).
