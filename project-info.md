# Projekt-Informationen: Aus eigener Kraft

## Entwickler-Präferenzen
- **Programmiersprache**: Python (Flask)
- **Sprache**: Deutsch
- **Code-Style**: PEP 8
- **Bevorzugte Libraries**: Flask, Docker

## Projekt-Details
- **Projektname**: Aus eigener Kraft
- **Projektstatus**: Coming Soon (Einfache Landing Page)
- **Lokaler Port**: 5019 (Docker Container)
- **Öffentliche Domain**: https://bessermacher-sachsen.de
- **Environment**: Docker Container + Nginx Reverse Proxy
- **Container-Name**: bessermacher-app
- **Design**: Minimalistisch, klar, Sachsen-Landesfarben 
- **Primärfarbe**: #1e8d2c (Sachsen-Grün)
- **Framework**: Vanilla CSS + Inter Font
- **Logo-Design**: BMS-Logo (PNG) mit professionellem SVG-Logo (siehe LOGO-DESIGN.md)
- **Database**: (noch nicht konfiguriert)
- **Authentication**: (noch nicht konfiguriert)

## Server-Konfiguration
- **Nginx**: Läuft nativ auf dem Server (nicht in Docker)
- **SSL**: Let's Encrypt Zertifikate bereits konfiguriert
- **Domain**: bessermacher-sachsen.de (DNS bereits konfiguriert)
- **Reverse Proxy**: Nginx → Docker Container (Port 5019)

## Docker-Konfiguration
- **Wichtig**: Alle Docker-Befehle müssen mit `sudo` ausgeführ werden
- **Container-Name**: bessermacher-app
- **Interner Port**: 5019
- **Image**: python:3.11-slim
- **Externe Erreichbarkeit**: Über Nginx Reverse Proxy
- **Development Mode**: Flask Auto-Reload aktiviert (Volume-Mounting für Live-Updates)
- **Debug Mode**: Aktiviert für Entwicklung

## Häufig verwendete Befehle

### Docker Container Management
```bash
# Docker Container bauen und starten (Development Mode mit Auto-Reload)
sudo docker-compose up --build

# Container im Hintergrund starten
sudo docker-compose up -d --build

# Container stoppen
sudo docker-compose down

# Logs anzeigen (wichtig für Auto-Reload Feedback)
sudo docker-compose logs -f

# Container Status prüfen
sudo docker ps

# Container neu starten (nach größeren Änderungen)
sudo docker-compose restart

# Nur App-Container neu starten (bei Code-Änderungen meist nicht nötig wegen Auto-Reload)
sudo docker-compose restart bessermacher
```

### Nginx Management  
```bash
# Nginx-Konfiguration testen
sudo nginx -t

# Nginx neu laden (nach Konfigurationsänderungen)
sudo systemctl reload nginx

# Nginx-Status prüfen
sudo systemctl status nginx

# Nginx Logs anzeigen
sudo tail -f /var/log/nginx/bessermacher-sachsen.de.access.log
sudo tail -f /var/log/nginx/bessermacher-sachsen.de.error.log
```

### SSL-Zertifikat Management
```bash
# SSL-Zertifikat erneuern
sudo certbot renew

# SSL-Zertifikat Status prüfen
sudo certbot certificates
```

## Entwicklungsumgebung
- **Auto-Reload**: ✅ Aktiviert (Flask relädt automatisch bei Code-Änderungen)
- **Debug Mode**: ✅ Aktiviert für detaillierte Fehlermeldungen
- **Volume-Mounting**: ✅ Lokaler Code wird in Container gemountet
- **Live-Updates**: Code-Änderungen werden sofort ohne Container-Neustart übernommen
- **Hot-Reload**: Funktioniert für Python-Code, Templates und statische Dateien

## Architektur-Entscheidungen
- Flask als Web-Framework
- Docker für Containerisierung der Anwendung
- Nginx als Reverse Proxy (läuft nativ auf Server)
- Let's Encrypt für SSL-Zertifikate
- Port 5019 für lokale Entwicklung
- Domain: bessermacher-sachsen.de für Produktions-Zugriff
- Einfache, klare Coming Soon Seite (nicht überladen)
- Sachsen-Landesfarben: Grün (#006633), Weiß, Grau
- Vanilla CSS für schlanke Performance
- Inter Font für professionelle Typografie
- Fokus auf "Es geht besser. Auch in Sachsen."
- Minimalistisches Design mit klarer Botschaft
- Responsive Design für alle Geräte
- SVG-Logo für skalierbare Darstellung

## URLs und Zugriff
- **Lokal**: http://localhost:5019 (nur bei lokaler Entwicklung)
- **Produktion**: https://bessermacher-sachsen.de (Einfache Coming Soon Seite)
- **Logo SVG**: https://bessermacher-sachsen.de/logo
- **API Status**: https://bessermacher-sachsen.de/api/status
- **Health Check**: https://bessermacher-sachsen.de/health

## Coming Soon Seite Inhalt
- **Titel**: "Aus eigener Kraft"
- **Slogan**: "Es geht besser. Auch in Sachsen."
- **Beschreibung**: Plattform für Bürgernähe, weniger Bürokratie, starke Mitte
- **Fokus**: Politische Optimierung und Bürgerbeteiligung
- **Region**: Freistaat Sachsen
- **Status-Links**: API Status und Health Check

## Nginx-Konfiguration
- **Konfigurationsdatei**: `/etc/nginx/sites-available/bessermacher-sachsen.de`
- **Backup der alten Konfiguration**: `/etc/nginx/sites-available/bessermacher-sachsen.de.backup`
- **SSL-Zertifikate**: `/etc/letsencrypt/live/bessermacher-sachsen.de/`
- **Logs**: `/var/log/nginx/bessermacher-sachsen.de.*.log`

## TODO / Roadmap
- [ ] 
- [ ] 
- [ ] 

## Notizen
Hier können Sie wichtige Notizen hinterlegen, die in jeder Session relevant sind.
