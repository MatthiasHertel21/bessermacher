# Flask Auto-Reload – Entwicklungshinweise

## Auto-Reload ist jetzt aktiviert! 🎉

### Was bedeutet das?
- Code-Änderungen werden automatisch erkannt
- Flask startet automatisch neu bei Änderungen
- Kein manueller Container-Neustart nötig
- Sofortiges Feedback bei Entwicklung

### Wie funktioniert es?
1. **Volume-Mounting**: Der lokale Code-Ordner wird in den Container gemountet
2. **Flask Reloader**: `use_reloader=True` überwacht Datei-Änderungen  
3. **Debug Mode**: `debug=True` aktiviert detaillierte Fehlermeldungen
4. **Development Environment**: `FLASK_ENV=development` optimiert für Entwicklung

### Was wird überwacht?
- ✅ Python-Dateien (`.py`)
- ✅ HTML-Templates (`.html`)
- ✅ CSS-Dateien (`.css`)
- ✅ JavaScript-Dateien (`.js`)
- ✅ Statische Dateien

### Testen Sie es aus:
1. Ändern Sie etwas in `app.py`
2. Speichern Sie die Datei
3. Schauen Sie in die Logs: `sudo docker-compose logs -f`
4. Sie sollten "Restarting with stat" sehen
5. Die Änderung ist sofort auf https://bessermacher-sachsen.de verfügbar

### Logs überwachen:
```bash
# Live-Logs anzeigen
sudo docker-compose logs -f

# Nur App-Logs
sudo docker-compose logs -f bessermacher
```

### Bei Problemen:
- Container-Neustart: `sudo docker-compose restart`
- Kompletter Rebuild: `sudo docker-compose up --build`
- Container stoppen: `sudo docker-compose down`
