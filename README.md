# Aus eigener Kraft – Flask App

Eine einfache Flask-Anwendung, die in einem Docker-Container läuft.

## Funktionen

- Flask-Webanwendung auf Port 5019
- Docker-Container Setup
- API-Endpunkte für Status und Gesundheitsprüfung
- Responsive Web-Interface

## Installation und Start

### Mit Docker Compose (empfohlen)

```bash
# Container bauen und starten
sudo docker-compose up --build

# Im Hintergrund starten
sudo docker-compose up -d --build
```

### Mit Docker

```bash
# Image bauen
sudo docker build -t bessermacher .

# Container starten
sudo docker run -p 5019:5019 bessermacher
```

### Lokal (ohne Docker)

```bash
# Abhängigkeiten installieren
pip install -r requirements.txt

# Anwendung starten
python app.py
```

## Zugriff

### Entwicklung (lokal)
- Hauptseite: http://localhost:5019
- Status API: http://localhost:5019/api/status
- Health Check: http://localhost:5019/health

### Produktion (öffentlich)
- **Hauptseite**: https://bessermacher-sachsen.de
- **Status API**: https://bessermacher-sachsen.de/api/status
- **Health Check**: https://bessermacher-sachsen.de/health

## Container verwalten

```bash
# Logs anzeigen
sudo docker-compose logs -f

# Container stoppen
sudo docker-compose down

# Container neustarten
sudo docker-compose restart
```
