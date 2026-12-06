# LAN Hub

Ein lokales Web-Dashboard für dein Heimnetz – Geräte finden, Smartphones per ADB steuern, Dateien teilen und SSH im Browser.

Gebaut mit **FastAPI** und einer schlanken HTML/CSS/JS-Oberfläche. Läuft auf deinem Rechner und ist im LAN unter `http://<deine-ip>:8765` erreichbar.

## Funktionen

- **Netzwerk-Scanner**: findet Geräte per ARP, Ping-Sweep, Port-Checks und mDNS; erkennt Hersteller anhand der MAC-Adresse
- **Wake-on-LAN**: weckt Rechner per Magic Packet
- **Android-Fernsteuerung über ADB (WLAN)**: Pairing, Screenshots oder `scrcpy`, Tippen, Wischen, Texteingabe, Entsperren, UI-Baum und Makros
- **Dateiaustausch**: Dateien hochladen, herunterladen und löschen, geteilte Zwischenablage und QR-Code für den Schnellzugriff
- **SSH-Terminal im Browser**: WebSocket-basierte Shell zu einem Host im Netz

## Sicherheit – vor dem Start lesen

**LAN Hub ist ein Werkzeug für vertrauenswürdige lokale Netze, kein öffentlich erreichbarer Server.** Der aktuelle Server besitzt keine integrierte Anmeldung für seine REST- und WebSocket-Endpunkte. Wer die Oberfläche erreicht, kann unter Umständen auf freigegebene Dateien, die Zwischenablage und verbundene ADB-Geräte zugreifen oder SSH-Verbindungen anstoßen.

- Nicht ins Internet weiterleiten, nicht in einem Gast- oder öffentlichen WLAN betreiben.
- Zugriff per Firewall auf vertrauenswürdige Geräte begrenzen.
- Nur eigene oder ausdrücklich autorisierte Geräte scannen, koppeln und steuern.
- Für ausschließliche Nutzung am eigenen Rechner den unten beschriebenen Loopback-Start verwenden.

## Starten

```bash
git clone https://github.com/domi7602/lan-hub.git
cd lan-hub
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./start.sh
```

Danach im Browser öffnen: <http://localhost:8765>

Der Server lauscht auf `0.0.0.0`, damit auch andere Geräte im LAN zugreifen können.

Für ausschließlich lokalen Zugriff:

```bash
.venv/bin/uvicorn server:app --host 127.0.0.1 --port 8765
```

## Erste Schritte

1. Öffne das Dashboard und starte einen Scan im eigenen Netz.
2. Für Android aktiviere bei Bedarf Wireless Debugging und verwende den auf dem Gerät angezeigten Pairing-Port und Code; der Verbindungsport kann davon abweichen.
3. Prüfe die Verbindung, bevor du Steueraktionen ausführst.
4. Teile nur Dateien, die alle berechtigten Teilnehmer des Netzes sehen dürfen. Beende den Server und trenne ADB-Verbindungen nach Gebrauch.

## Voraussetzungen

- Linux mit Python 3.11 oder neuer
- Für die Android-Fernsteuerung: `adb` (`sudo pacman -S android-tools`)
- Optional für den Live-Bildschirm: `scrcpy` (`sudo pacman -S scrcpy`)
- Optional für mDNS-Erkennung: `avahi` (`sudo pacman -S avahi`, danach `sudo systemctl enable --now avahi-daemon`)
- Optional für USB-ADB: `android-udev` (`sudo pacman -S android-udev`)

## Projektstruktur

| Datei | Aufgabe |
| --- | --- |
| `server.py` | FastAPI-App, REST-Endpunkte und WebSockets |
| `network_scanner.py` | LAN-Scan, Herstellererkennung, Wake-on-LAN |
| `adb_controller.py` | ADB- und scrcpy-Steuerung |
| `share_and_ssh.py` | Dateiaustausch, Zwischenablage, SSH-Bridge |
| `static/` | Weboberfläche (HTML, CSS, JavaScript) |

Weitere Details: [Sicherer Betrieb](docs/security.md).

## Schnittstellen und Fehlerbehebung

Die FastAPI-Schnittstellen sind bei laufendem Server unter [localhost:8765/docs](http://localhost:8765/docs) einsehbar. WebSocket-Verbindungen für SSH, Bildschirm und Dateiaustausch sind in [server.py](server.py) definiert.

Wenn der Server nicht startet, prüfe die virtuelle Umgebung und ob Port 8765 bereits belegt ist. Bei ADB-Problemen Pairing- und Verbindungsport, WLAN-Verbindung sowie Gerätefreigaben prüfen. Bei Netzwerk-Scans können Firewall, Client-Isolation und fehlende Rechte die Ergebnisse einschränken.

## Lizenz

MIT – siehe [LICENSE](LICENSE).
