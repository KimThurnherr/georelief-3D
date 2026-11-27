# 3D-Relief mit der KI deiner Wahl erstellen

Mit diesem Text kannst du dir das Relief von einer KI wie Claude, ChatGPT oder Copilot erstellen lassen. Kopiere einen der beiden Prompts unten und ersetze die Angaben in eckigen Klammern.

## Welche KI kann was

Entscheidend ist, ob die KI selbst Code ausführen und dabei Daten aus dem Internet laden darf. Pro Ort braucht es rund 100 bis 400 MB Daten von swisstopo.

| Art der KI | Was die KI macht | Was du machst |
|---|---|---|
| KI mit eigener Code-Umgebung und Internetzugang, z.B. Claude mit Code-Ausführung | Lädt die Daten, rechnet und liefert die STL-Dateien | Dateien herunterladen und drucken |
| KI im Code-Editor auf deinem PC, z.B. GitHub Copilot im Agent-Modus in VS Code, Claude Code, Cursor | Führt die Befehle auf deinem Rechner aus, jeweils nach deiner Bestätigung | Python installieren, Befehle bestätigen |
| Chat-KI, deren Code-Umgebung nicht ins Internet darf, z.B. oft die Datenanalyse in ChatGPT | Schreibt und erklärt das Skript | Skript auf dem eigenen PC ausführen |
| Reiner Chat ohne Code-Ausführung, z.B. Copilot in Windows oder im Browser | Erklärt die Schritte und die Befehle | Alles selbst auf dem PC ausführen |

Was eine KI darf, hängt vom Abo und von den Einstellungen ab. Am einfachsten fragst du sie zuerst: "Kannst du in deiner Code-Umgebung Dateien von data.geo.admin.ch herunterladen?"

## Weg A: fertiges Tool mit KI als Helfer (empfohlen)

```text
Ich möchte ein druckbares 3D-Relief (STL) meiner Umgebung für meinen 3D-Drucker.
Benutze dafür das Open-Source-Tool https://github.com/KimThurnherr/georelief-3D
(Anleitung im README.md des Repos).

Meine Angaben:
- Adresse: [Strasse Nr, PLZ Ort]
- Ausschnitt: [1] km x [1] km
- Modellgrösse: [220] mm
- Geländeüberhöhung: [1.0] (in den Bergen eher 0.5)
- Marker: das Gebäude an meiner Adresse, als eigene STL für den Mehrfarbendruck
- Mein Betriebssystem: [Windows / macOS / Linux]

Vorgehen:
1. Wenn du selbst Code mit Internetzugang ausführen kannst: Repo klonen,
   Pakete aus requirements.txt installieren, georelief.py mit meinen Angaben
   ausführen und mir die STL-Dateien und das Vorschaubild zum Download geben.
2. Sonst: führe mich Schritt für Schritt durch Installation und Ausführung
   auf meinem PC, mit den genauen Befehlen für mein Betriebssystem.

Meldet das Tool mehrere Treffer für die Adresse, zeig mir die Liste und frag mich.
Zeig mir am Schluss das Vorschaubild, damit ich den Marker prüfen kann.
```

## Weg B: KI baut alles selbst

Dieser Weg ist für KIs, die das Repo nicht nutzen können. Rechne mit ein, zwei Korrekturrunden.

```text
Schreibe ein Python-Skript, das ein druckbares 3D-Relief (STL) eines Ortes in der
Schweiz erzeugt, und führe es aus, wenn du Code mit Internetzugang ausführen kannst.
Sonst gib mir das fertige Skript und die Befehle für [Windows / macOS / Linux].

Angaben: Adresse [Strasse Nr, PLZ Ort], Ausschnitt [1] x [1] km um die Adresse,
Modell [220] x [220] mm, Geländeüberhöhung [1.0], Plattendicke mindestens 3 mm.

Datenquellen (alle offen, swisstopo bzw. BFS):
1. Adresse -> LV95: https://api3.geo.admin.ch/rest/services/api/SearchServer
   ?searchText=...&type=locations&origins=address&sr=2056
   ACHTUNG: In attrs ist y = Ost und x = Nord. Bei mehreren Treffern mich fragen.
2. Kacheln per STAC: https://data.geo.admin.ch/api/stac/v0.9/collections/<id>/items?bbox=<WGS84>
   - ch.swisstopo.swissalti3d: Gelände, GeoTIFF 0.5 m, 1-km-Kacheln
   - ch.swisstopo.swisssurface3d-raster: Oberfläche inkl. Vegetation, 0.5 m
   - ch.swisstopo.swissbuildings3d_3_0: Gebäude als CityGML-ZIP pro Kartenblatt
   Pro Kachel bzw. Blatt nur die neueste Ausgabe nehmen (bei Gebäuden die neueste
   mit citygml.zip). CityGML direkt aus dem ZIP streamen, nicht entpacken (sonst GB).
3. Strassen: Vektorkacheln https://vectortiles0.geo.admin.ch/tiles/ch.swisstopo.base.vt/v1.0.0/{z}/{x}/{y}.pbf,
   Zoom 14, Layer "transportation". Tunnels (brunnel=tunnel) und Seilbahnen/Lifte weglassen.
4. Marker: EGID am Adresspunkt über https://api3.geo.admin.ch/rest/services/api/MapServer/identify
   mit Layer ch.bfs.gebaeude_wohnungs_register. Dasselbe Gebäude hat in CityGML
   das Attribut EGID.

Ablauf:
- Höhenraster 2000 x 2000 Punkte (0.5 m) aus swissALTI3D.
- Dachflächen (RoofSurface) aller Gebäude triangulieren und ins Raster schreiben.
  Gebäudehöhe über Boden x 1.6, mindestens 2.5 m.
- Bäume: swissSURFACE3D minus swissALTI3D > 2.5 m, ausserhalb der Gebäude.
  Lokale Maxima als Kronen, jede Krone als runde Kuppe (Radius 2.4 bis 4.2 m).
- Strassen 0.35 mm erhaben.
- Im Relief an der Stelle des Marker-Gebäudes nur Gelände. Das Marker-Gebäude
  als eigener, geschlossener Körper, der genau in diese Lücke passt.
- Oberfläche auf ca. 1.6 Mio. Dreiecke vereinfachen (z.B. pyfqmr), dann
  Seitenwände und Boden anfügen. Beide STL müssen wasserdicht sein: prüfen.
- Ausgabe: relief.stl, marker.stl und ein schattiertes Vorschaubild mit
  grün eingefärbtem Marker. Zeig mir das Vorschaubild.

Quellenangabe im Ergebnis: © swisstopo.
```

## Anpassen mit einem Folge-Prompt

| Wunsch | Satz an die KI | Option im Tool |
|---|---|---|
| Modell ist zu hoch (Berge) | "Mach das Gelände nur halb so hoch." | `--terrain-scale 0.5` |
| Grösserer Ausschnitt | "Nimm 2 x 2 km statt 1 km." | `--size-km 2` |
| Grösseres Modell | "Mach die Platte 250 mm gross." | `--model-mm 250` |
| Anderes Haus markieren | "Markiere das Gebäude mit der EGID 123456." | `--marker-egid 123456` |
| Ohne Bäume | "Lass die Bäume weg." | `--no-trees` |
| Flache Strassen | "Strassen bitte nicht erhaben." | `--road-mm 0` |
| Kleinere Datei | "Mach die STL kleiner." | `--triangles 800000` |
| Ort per Koordinaten | "Nimm diese Koordinaten: 46.9466, 7.4440." | `--wgs84 46.9466 7.4440` |

Drucken und Probleme: siehe [README](../README.md).
