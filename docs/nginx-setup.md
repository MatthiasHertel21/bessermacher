# Nginx Konfiguration – Aus eigener Kraft

## Übersicht
Diese Dokumentation beschreibt die Nginx-Konfiguration für die Flask-Anwendung "Aus eigener Kraft".

## Konfigurationsdateien
- Alt: `/etc/nginx/sites-available/bessermacher-sachsen.de` (wird ersetzt)
- Neu (lokal): `/home/ga/bessermacher/nginx-config/aek.conf`
- Neu (Server): `/etc/nginx/sites-available/aek.conf` (Symlink nach `sites-enabled`)

## SSL-Konfiguration
- aek-sachsen.de: `/etc/letsencrypt/live/aek-sachsen.de/{fullchain.pem,privkey.pem}`
- aek-ost.de: `/etc/letsencrypt/live/aek-ost.de/{fullchain.pem,privkey.pem}`
- aek-deutschland.de: `/etc/letsencrypt/live/aek-deutschland.de/{fullchain.pem,privkey.pem}`
- **Auto-Renewal**: Durch certbot konfiguriert

## Reverse Proxy Setup
```
Internet → Nginx (Port 443/SSL) → Docker Container (Port 5019) → Flask App
```

## Security Features
- **HTTP → HTTPS Redirect**: Alle HTTP-Requests werden zu HTTPS umgeleitet
- **Security Headers**: HSTS, X-Frame-Options, X-Content-Type-Options, X-XSS-Protection
- **SSL Hardening**: TLS 1.2/1.3, sichere Cipher Suites
- **Gzip Compression**: Für bessere Performance

## Wichtige Nginx-Befehle
```bash
# Konfiguration testen
sudo nginx -t

# Nginx neu laden
sudo systemctl reload nginx

# Status prüfen
sudo systemctl status nginx

# Logs ansehen
sudo tail -f /var/log/nginx/aek-sachsen.de.access.log
sudo tail -f /var/log/nginx/aek-sachsen.de.error.log
sudo tail -f /var/log/nginx/aek-ost.de.access.log
sudo tail -f /var/log/nginx/aek-ost.de.error.log
sudo tail -f /var/log/nginx/aek-deutschland.de.access.log
sudo tail -f /var/log/nginx/aek-deutschland.de.error.log
```

## Konfiguration ändern
1. Datei anlegen/aktualisieren: `sudo nano /etc/nginx/sites-available/aek.conf`
2. Syntax testen: `sudo nginx -t`
3. Neu laden: `sudo systemctl reload nginx`

## Troubleshooting
- **502 Bad Gateway**: Docker Container läuft nicht oder Port 5019 nicht erreichbar
- **SSL Fehler**: Zertifikat abgelaufen oder Pfade falsch
- **404 Fehler**: Flask-App Route nicht gefunden

## Container Connection Test
```bash
# Test ob Container erreichbar ist
curl http://localhost:5019/health

# Test über Domains
curl -k https://aek-sachsen.de/health
curl -k https://aek-ost.de/health
curl -k https://aek-deutschland.de/health

## Deployment Schritte (Server)
```bash
sudo cp /home/ga/bessermacher/nginx-config/aek.conf /etc/nginx/sites-available/aek.conf
sudo ln -sf /etc/nginx/sites-available/aek.conf /etc/nginx/sites-enabled/aek.conf
sudo nginx -t && sudo systemctl reload nginx
# Zertifikate holen (einmalig je Domain):
sudo certbot --nginx -d aek-sachsen.de -d www.aek-sachsen.de
sudo certbot --nginx -d aek-ost.de -d www.aek-ost.de
sudo certbot --nginx -d aek-deutschland.de -d www.aek-deutschland.de
```
```
