# LAN Hub

Ein lokales Web-Dashboard für dein Heimnetz – Geräte finden, Smartphones per ADB steuern, Dateien teilen und SSH im Browser.

Gebaut mit **FastAPI** und einer schlanken HTML/CSS/JS-Oberfläche. Läuft auf deinem Rechner und ist im LAN unter `http://<deine-ip>:8765` erreichbar.

## Funktionen

- **Netzwerk-Scanner**: findet Geräte per ARP, Ping-Sweep, Port-Checks und mDNS; erkennt Hersteller anhand der MAC-Adresse
- **Wake-on-LAN**: weckt Rechner per Magic Packet
- **Android-Fernsteuerung über ADB (WLAN)**: Pairing, Screenshots oder `scrcpy`, Tippen, Wischen, Texteingabe, Entsperren, UI-Baum und Makros
- **Dateiaustausch**: Dateien hochladen, herunterladen und löschen, geteilte Zwischenablage und QR-Code für den Schnellzugriff
- **SSH-Terminal im Browser**: WebSocket-basierte Shell zu einem Host im Netz

## Starten

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./start.sh
```

Danach im Browser öffnen: <http://localhost:8765>

Der Server lauscht auf `0.0.0.0`, damit auch andere Geräte im LAN zugreifen können.

## Voraussetzungen

- Linux mit Python 3.11 oder neuer
- Für die Android-Fernsteuerung: `adb` (`sudo apt install android-tools-adb`)
- Optional für den Live-Bildschirm: `scrcpy` (`sudo apt install scrcpy`)

## Projektstruktur

| Datei | Aufgabe |
| --- | --- |
| `server.py` | FastAPI-App, REST-Endpunkte und WebSockets |
| `network_scanner.py` | LAN-Scan, Herstellererkennung, Wake-on-LAN |
| `adb_controller.py` | ADB- und scrcpy-Steuerung |
| `share_and_ssh.py` | Dateiaustausch, Zwischenablage, SSH-Bridge |
| `static/` | Weboberfläche (HTML, CSS, JavaScript) |

## Lizenz

MIT – siehe [LICENSE](LICENSE).
