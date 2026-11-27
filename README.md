# georelief-3D

Druckbare 3D-Reliefs von Orten in der Schweiz, mit Gelände, Gebäuden, Strassen und Bäumen. Dazu kommt ein separater Marker für ein bestimmtes Haus, der sich in einer anderen Farbe drucken lässt. Alle Daten stammen aus den offenen Geodaten von swisstopo und sind kostenlos.

![Beispiel: Ausschnitt 1 × 1 km rund um das Bundeshaus in Bern, Marker grün](docs/beispiel-bern.jpg)

*Vorschau eines Ausschnitts von 1 × 1 km um den Bundesplatz in Bern. Das grün markierte Gebäude wird als eigene STL-Datei ausgegeben.*

## Was herauskommt

| Datei | Inhalt |
|---|---|
| `<name>_relief.stl` | Quadratische Platte, standardmässig 220 × 220 mm, mit Gelände, Gebäuden, Strassen und Bäumen. Das ist ein geschlossener, druckbarer Körper. |
| `<name>_marker.stl` | Nur das markierte Gebäude. Es passt genau in die Lücke im Relief. |
| `<name>_preview.png` | Schattierte Draufsicht zur Kontrolle vor dem Druck. Der Marker ist grün eingefärbt. |

## Mit einer KI erstellen lassen

Wer lieber Claude, ChatGPT oder Copilot fragt: In [docs/KI-ANLEITUNG.md](docs/KI-ANLEITUNG.md) stehen fertige Prompts zum Kopieren und welche KI was selbst erledigen kann.

## Installation

Du brauchst Python 3.10 oder neuer ([python.org](https://www.python.org/downloads/)). Unter Windows bei der Installation "Add Python to PATH" anhaken.

```bash
git clone https://github.com/KimThurnherr/georelief-3d.git
cd georelief-3d
python -m venv .venv
```

Umgebung aktivieren:

- macOS/Linux: `source .venv/bin/activate`
- Windows: `.venv\Scripts\activate`

Dann die Pakete installieren:

```bash
pip install -r requirements.txt
```

Ohne Git kannst du auf GitHub auch unter "Code" → "Download ZIP" das Repo herunterladen und entpacken.

## Benutzung

```bash
python georelief.py --address "Bundesplatz 3, 3011 Bern" --name bern
```

Das dauert je nach Rechner 2 bis 5 Minuten. Pro Ort werden etwa 100 bis 400 MB Daten heruntergeladen und im Ordner `cache/` zwischengespeichert. Ein zweiter Lauf am gleichen Ort geht deshalb schneller. Die fertigen Dateien landen im Ordner `output/`.

**Gibt es eine Adresse mehrfach**, listet das Programm die Treffer auf. Dann entweder PLZ und Ort ergänzen oder mit `--pick` die Nummer aus der Liste wählen:

```bash
python georelief.py --address "Bahnhofstrasse 1" --pick 3
```

**Statt einer Adresse** gehen auch Koordinaten, zum Beispiel aus Google Maps (Rechtsklick auf die Karte, dann auf die Koordinaten klicken):

```bash
python georelief.py --wgs84 46.9466 7.4440
python georelief.py --lv95 2600423 1199521
```

### Häufige Anpassungen

```bash
# Bergregion: Gelände auf halbe Höhe stauchen, damit das Modell nicht zu hoch wird
python georelief.py --address "..." --terrain-scale 0.5

# Grösserer Ausschnitt (2 x 2 km) auf 250 mm
python georelief.py --address "..." --size-km 2 --model-mm 250

# Ohne Bäume und ohne Marker
python georelief.py --address "..." --no-trees --no-marker
```

### Alle Optionen

| Option | Standard | Bedeutung |
|---|---|---|
| `--address` | – | Adresse in der Schweiz |
| `--wgs84 LAT LON` | – | Mittelpunkt als Breite und Länge, alternativ zur Adresse |
| `--lv95 E N` | – | Mittelpunkt in Schweizer Koordinaten LV95, alternativ zur Adresse |
| `--pick` | – | Treffernummer, wenn die Adresse mehrfach vorkommt |
| `--size-km` | 1 | Kantenlänge des Ausschnitts in km (0.1 bis 5) |
| `--model-mm` | 220 | Kantenlänge des Modells in mm |
| `--base-mm` | 3 | Dicke der Platte an der tiefsten Stelle in mm |
| `--terrain-scale` | 1.0 | Überhöhung des Geländes. Mit 1.0 ist es massstäblich, 0.5 macht es halb so hoch. |
| `--building-scale` | 1.6 | Überhöhung der Gebäude. Mit 1.0 wären Einfamilienhäuser bei 1 km auf 220 mm nur etwa 2 mm hoch. |
| `--road-mm` | 0.35 | So weit stehen Strassen in mm hervor. Mit 0 bleiben sie flach. |
| `--no-trees` | – | Keine Bäume |
| `--no-roads` | – | Keine Strassen |
| `--no-marker` | – | Kein separater Marker |
| `--marker-egid` | – | Anderes Gebäude als Marker, angegeben mit seiner eidgenössischen Gebäudenummer (EGID) |
| `--triangles` | 1600000 | Anzahl Dreiecke der Oberfläche. Weniger ergibt eine kleinere Datei mit weniger Details. |
| `--name` | georelief | Präfix der Dateinamen |
| `--out` | output | Ausgabeordner |
| `--cache` | cache | Ordner für die heruntergeladenen Daten |

Die EGID eines Gebäudes findest du auf [map.geo.admin.ch](https://map.geo.admin.ch). Dort die Ebene "Gebäude- und Wohnungsregister" einblenden und auf das Gebäude klicken.

## Drucken (Beispiel Bambu Studio)

1. Beide STL-Dateien **gleichzeitig** importieren. Auf die Frage, ob sie als ein Objekt mit mehreren Teilen geladen werden sollen, mit **Ja** antworten. So bleibt der Marker an der richtigen Stelle.
2. Dem Marker in der Objektliste ein anderes Filament zuweisen.
3. Empfehlung: Schichthöhe 0.12 bis 0.16 mm, für das Relief ein weisses oder hellgraues Filament.

Die Platte passt mit 220 mm auf übliche Druckbetten ab 220 × 220 mm. Andere Slicer wie PrusaSlicer und OrcaSlicer funktionieren gleich. Dort heisst die Funktion "als Teile laden" oder "Load as single object".

## So funktioniert es

1. **Ort:** Die Adresse wird über die Suche von geo.admin.ch in Schweizer Koordinaten (LV95) umgerechnet.
2. **Gelände:** Das Programm lädt für den Ausschnitt die Kacheln von swissALTI3D, dem Geländemodell mit 0.5 m Auflösung.
3. **Gebäude:** Aus swissBUILDINGS3D 3.0 (CityGML) werden die Dachflächen aller Gebäude im Ausschnitt in ein Höhenraster übertragen.
4. **Bäume:** swissSURFACE3D (Oberfläche mit Vegetation) minus Geländemodell ergibt die Vegetationshöhe. Daraus werden Kronenspitzen erkannt und als runde Kuppen dargestellt.
5. **Strassen:** Strassen und Wege kommen aus den swisstopo-Vektordaten und werden leicht erhaben eingeprägt. Tunnels und Seilbahnen werden weggelassen.
6. **Marker:** Über das Gebäude- und Wohnungsregister (GWR) wird die EGID am Adresspunkt ermittelt. Das zugehörige 3D-Gebäude wird aus dem Relief ausgespart und als eigener Körper erzeugt.
7. **STL:** Aus dem Höhenraster entsteht eine vereinfachte Dreiecksoberfläche mit Seitenwänden und Boden. Sie ist ein geschlossener, druckbarer Körper.

## Grenzen

- Es funktioniert nur für Orte in der Schweiz, weil alle Daten von swisstopo stammen.
- Bäume werden aus Messdaten abgeleitet und stilisiert dargestellt. Hecken, Böschungen oder Baustellen können vereinzelt als Bäume erscheinen.
- Die Datenstände der drei Quellen können sich unterscheiden. Neubauten fehlen eventuell noch, und abgerissene Gebäude können noch drin sein.
- In steilem Gelände wird das Modell schnell hoch. Dann `--terrain-scale` verkleinern.

## Datenquellen und Lizenz

Alle Daten sind Open Government Data und frei nutzbar, auch kommerziell, wenn die Quelle angegeben wird:

- Bundesamt für Landestopografie swisstopo: swissALTI3D, swissSURFACE3D, swissBUILDINGS3D 3.0, Vektordaten "Basiskarte"
- Bundesamt für Statistik BFS: Eidgenössisches Gebäude- und Wohnungsregister (GWR), für die Gebäudenummer

Wer gedruckte Modelle weitergibt oder verkauft, gibt als Quelle "© swisstopo" an.

Der Code steht unter der [MIT-Lizenz](LICENSE).
