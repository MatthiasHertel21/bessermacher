# Logo Design – Aus eigener Kraft

## Konzept
Das Logo kombiniert die Konzepte Aufbruch, Eigenverantwortung und Machen in einem professionellen, modernen Design.

## Design-Elemente

### Farbschema
- **Primärblau**: #2c5aa0 - Vertrauen, Professionalität, Stabilität
- **Sekundärblau**: #1a4480 - Tiefe, Seriosität
- **Akzentgold**: #ffd700 - Innovation, Wertigkeit, Erfolg
- **Goldakzent**: #e6c200 - Wärme, Optimismus
- **Weiß**: #ffffff - Klarheit, Sauberkeit

### Symbolik

#### Zahnrad (Macher)
- Repräsentiert Handwerk, Präzision und Mechanik
- 8 Zähne symbolisieren Vollständigkeit und Balance
- Goldfarbe unterstreicht Wertigkeit und Qualität

#### Pfeil nach oben (Besser)
- Zeigt Verbesserung, Fortschritt und Wachstum
- Zentrale Positionierung als Kern der Marke
- Blau für Vertrauen und Zuverlässigkeit

#### Kreis (Einheit)
- Umschließt alle Elemente als Ganzes
- Symbolisiert Vollständigkeit und Perfektion
- Professioneller Rahmen

### Typografie
- **Schriftart**: Arial (sans-serif) für moderne Klarheit
- **Gewicht**: Bold für starke Präsenz
- **Größe**: Ausgewogen zur Symbolik

## Dateiformate

### Verfügbare Versionen
1. **Vollständiges Logo**: `bessermacher-logo.svg`
   - Mit Text "Bessermacher"
   - Für Hauptverwendung

2. **Icon/Symbol**: `bessermacher-icon.svg`
   - Nur Symbol ohne Text
   - Für Favicons, kleine Darstellungen

3. **API-Endpoint**: `/logo`
   - Dynamische SVG-Ausgabe
   - Für programmatische Nutzung

### Verwendungszwecke
- **Web**: SVG für skalierbare Darstellung
- **Favicon**: Icon-Version für Browser-Tabs
- **API**: Programmatische Integration
- **Print**: SVG kann zu hochauflösenden Formaten konvertiert werden

## Technische Spezifikationen
- **Format**: SVG (Scalable Vector Graphics)
- **Viewbox**: 200x200 units
- **Skalierbarkeit**: Verlustfrei von 16px bis zu beliebiger Größe
- **Browser-Kompatibilität**: Alle modernen Browser

## Responsive Design
Das Logo passt sich automatisch an verschiedene Bildschirmgrößen an:
- Desktop: 150px x 150px
- Tablet: 120px x 120px  
- Mobile: 100px x 100px

## Anwendungsbeispiele

### Web Header
```html
<img src="/static/bessermacher-logo.svg" alt="Bessermacher Logo" width="150" height="150">
```

### Favicon
```html
<link rel="icon" type="image/svg+xml" href="/static/bessermacher-icon.svg">
```

### API Integration
```javascript
fetch('/logo')
  .then(response => response.text())
  .then(svg => document.getElementById('logo').innerHTML = svg);
```

## Brand Guidelines

### Do's
✅ Verwenden Sie das Logo in der ursprünglichen Farbgebung
✅ Halten Sie ausreichend Weißraum um das Logo
✅ Skalieren Sie proportional
✅ Verwenden Sie auf kontrastreichem Hintergrund

### Don'ts
❌ Verzerren oder strecken Sie das Logo nicht
❌ Ändern Sie nicht die Farben ohne Genehmigung
❌ Verwenden Sie es nicht auf unruhigem Hintergrund
❌ Machen Sie es nicht kleiner als 32px

## Zukünftige Erweiterungen
- Entwicklung einer Monochrom-Version
- Varianten für dunkle Hintergründe
- Animierte Version für Web-Anwendungen
- Responsive Logo-Varianten
