# Sicherer Betrieb von LAN Hub

LAN Hub stellt Netzwerk-Scan, ADB-Steuerung, Dateiaustausch und ein SSH-Terminal in einer lokalen Webanwendung bereit. Diese Anleitung beschreibt den aktuellen Betriebsrahmen, keine zusätzliche implementierte Schutzfunktion.

## Vertrauensgrenze

Der Start über `start.sh` bindet den FastAPI-Server an `0.0.0.0:8765`. Die REST- und WebSocket-Routen in [server.py](../server.py) enthalten derzeit keine integrierte Benutzeranmeldung. Ein erreichbarer Server sollte daher als Zugriff auf seine Funktionen betrachtet werden. WLAN-Passwörter, ein privater IP-Adressbereich und die SSH-Anmeldung sind kein Ersatz für eine Zugriffskontrolle auf LAN Hub selbst.

## Empfohlener Betrieb

- Nur am eigenen Rechner: nach Einrichtung der virtuellen Umgebung mit `.venv/bin/uvicorn server:app --host 127.0.0.1 --port 8765` starten.
- Für Zugriff aus dem LAN: Firewall-Freigaben auf benötigte vertrauenswürdige Geräte begrenzen. Keine Router-Portweiterleitung einrichten.
- Keine vertraulichen Dateien, Zugangsdaten oder persönliche Zwischenablageinhalte über einen für andere Geräte erreichbaren Server bereitstellen.
- ADB nur für eigene oder autorisierte Android-Geräte verwenden; nicht benötigte Debugging-Verbindungen trennen.
- SSH-Zugangsdaten nicht in Bugreports oder Screenshots veröffentlichen.

## Prüfung vor der Nutzung

1. Auf dem Host prüfen, an welcher Adresse Port 8765 lauscht.
2. Von einem erlaubten Client die Erreichbarkeit testen; bei einer eingeschränkten Freigabe auch von einem nicht erlaubten Client testen, dass kein Zugriff besteht.
3. Für ADB und Dateiaustausch nur Testgeräte bzw. entbehrliche Dateien verwenden.
4. Nach der Nutzung den Server beenden und nicht benötigte Freigaben entfernen.

## Grenzen und Weiterentwicklung

Vor einem Einsatz in nicht vollständig vertrauenswürdigen Netzen wären insbesondere Authentifizierung und Autorisierung für REST **und** WebSockets, verschlüsselte Übertragung, eine Prüfung der Datei- und Pfadverarbeitung sowie Schutz vor unerwünschten Browser-Anfragen erforderlich. Diese Punkte sind Empfehlungen und werden durch dieses Dokument nicht implementiert.

Bei einer Sicherheitsmeldung keine realen Zugangsdaten, personenbezogenen Informationen oder vertraulichen Dateien in öffentlichen Issues veröffentlichen.
