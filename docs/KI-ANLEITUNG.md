# 3D-Relief einer Schweizer Adresse mit KI erstellen

Stand: 27.11.2026

## Worum es geht

Aus einer Adresse in der Schweiz entsteht ein druckbares 3D-Relief: Gelände, Gebäude, Strassen und Bäume auf einer Platte von zum Beispiel 220 × 220 mm. Dazu kommt ein separater Marker für das eigene Haus, der sich in einer anderen Farbe drucken lässt.

Du bekommst drei Dateien:

| Datei | Inhalt |
|---|---|
| `..._relief.stl` | Die Platte mit Gelände, Gebäuden, Strassen und Bäumen. Sie ist ein geschlossener, druckbarer Körper. |
| `..._marker.stl` | Nur das markierte Haus. Es passt genau in die Lücke im Relief. |
| `..._preview.png` | Eine Draufsicht zur Kontrolle vor dem Druck. |

Für den Mehrfarbendruck gibt es statt der einen Platte je eine Datei für Gelände, Gebäude, Bäume, Strassen und Gewässer. So werden zum Beispiel Wälder grün, Gebäude grau und Seen blau.

Alle Daten sind offene Geodaten von swisstopo und kostenlos. Deshalb funktioniert es nur für Orte in der Schweiz. Das fertige Werkzeug liegt in diesem Repo, ein Beispielbild steht im [README](../README.md).

## Welche KI kann was

Entscheidend ist, ob die KI selbst Code ausführen und dabei Daten aus dem Internet laden darf. Pro Ort braucht es rund 100 bis 400 MB Daten von swisstopo.

| Art der KI | Was die KI macht | Was du machst |
|---|---|---|
| KI mit eigener Code-Umgebung und Internetzugang, z.B. Claude mit Code-Ausführung | Lädt die Daten, rechnet und liefert die STL-Dateien | Dateien herunterladen und drucken |
| KI im Code-Editor auf deinem PC, z.B. GitHub Copilot im Agent-Modus in VS Code, Claude Code, Cursor | Führt die Befehle auf deinem Rechner aus, jeweils nach deiner Bestätigung | Python installieren, Befehle bestätigen |
| Chat-KI, deren Code-Umgebung nicht ins Internet darf, z.B. oft die Datenanalyse in ChatGPT | Schreibt und erklärt das Skript | Skript auf dem eigenen PC ausführen |
| Reiner Chat ohne Code-Ausführung, z.B. Copilot in Windows oder im Browser | Erklärt die Schritte und die Befehle | Alles selbst auf dem PC ausführen |

Was eine KI darf, hängt vom Abo und von den Einstellungen ab. Am einfachsten fragst du sie zuerst: "Kannst du in deiner Code-Umgebung Dateien von data.geo.admin.ch herunterladen?" Sagt sie nein, nimmst du einen Weg, bei dem du das Skript selbst ausführst.

Für den eigenen PC brauchst du Python 3.10 oder neuer von [python.org](https://www.python.org/downloads/). Unter Windows bei der Installation "Add Python to PATH" anhaken.

## Weg A: fertiges Tool mit KI als Helfer (empfohlen)

Die KI benutzt das getestete Werkzeug aus GitHub, statt alles neu zu programmieren. Das ist schneller und zuverlässiger. Kopiere diesen Text in die KI deiner Wahl und ersetze die Angaben in eckigen Klammern:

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
- Mehrfarbig: [ja/nein] (ja = Option --split: Gelände, Gebäude, Bäume, Strassen und
  Gewässer je als eigene STL)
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

Ohne KI geht es auch direkt. Nach der Installation laut README genügt dieser Befehl:

```bash
python georelief.py --address "Bundesplatz 3, 3011 Bern" --name bern
```

## Weg B: KI baut alles selbst

Dieser Weg ist für KIs, die das GitHub-Repo nicht nutzen können oder sollen. Der Text beschreibt Datenquellen, Ablauf und die bekannten Stolperfallen so genau, dass eine fähige KI das Skript selbst schreibt. Rechne mit ein, zwei Korrekturrunden.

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
- Falls ich Mehrfarbendruck will: statt einem relief.stl je eine STL für Gelände,
  Gebäude, Bäume, Strassen und Gewässer (Gewässer aus dem Vektor-Layer "water"
  plus Bäche aus "waterway"). Jedes Teil liegt auf dem Gelände auf und ist für sich
  wasserdicht; im Gelände unter dem Wasser eine 0.4 mm tiefe Mulde. Vorrang bei
  Überschneidungen: Marker vor Gebäuden vor Bäumen vor Strassen vor Wasser.

Quellenangabe im Ergebnis: © swisstopo.
```

## Anpassen mit einem Folge-Prompt

Nach dem ersten Ergebnis reicht ein kurzer Satz an die KI. In der rechten Spalte steht die passende Option des Tools.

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
| Mehrfarbig: Wald grün, Gebäude grau, Wasser blau | "Gib mir Gelände, Gebäude, Bäume, Strassen und Gewässer als getrennte STL für den Mehrfarbendruck." | `--split` |

Die EGID eines Gebäudes findest du auf [map.geo.admin.ch](https://map.geo.admin.ch): Ebene "Gebäude- und Wohnungsregister" einblenden und auf das Gebäude klicken. Koordinaten bekommst du in Google Maps mit einem Rechtsklick auf die Karte.

## Drucken

Alle Dateien werden als ein Objekt mit mehreren Teilen geladen. So sitzt jedes Teil an der richtigen Stelle und bekommt seine eigene Farbe.

1. Alle STL-Dateien **gleichzeitig** in den Slicer ziehen, zum Beispiel Bambu Studio, OrcaSlicer oder PrusaSlicer.
2. Auf die Frage, ob sie als ein Objekt mit mehreren Teilen geladen werden sollen, mit **Ja** antworten.
3. Jedem Teil in der Objektliste ein Filament zuweisen: dem Marker eine Akzentfarbe, beim Mehrfarbendruck zum Beispiel Gelände weiss, Gebäude grau, Bäume grün, Strassen dunkelgrau, Wasser blau.
4. Empfehlung: Schichthöhe 0.12 bis 0.16 mm, für das Relief ein weisses oder hellgraues Filament.

Mit 220 mm passt die Platte auf Druckbetten ab 220 × 220 mm. Im Flachland wird sie etwa 15 bis 35 mm hoch, in den Bergen ohne Stauchung auch 75 mm.

## Probleme und Lösungen

| Problem | Lösung |
|---|---|
| KI sagt, sie kann nichts herunterladen | Ihre Code-Umgebung darf nicht ins Internet. Lass dir die Befehle geben und führe das Skript auf deinem PC aus (Weg A, Punkt 2). |
| Adresse wird nicht gefunden | Schreibweise wie im amtlichen Verzeichnis verwenden, mit PLZ und Ort. Inoffizielle Namen aus Google Maps kennt swisstopo nicht. Dann Koordinaten verwenden. |
| Adresse kommt mehrfach vor | PLZ und Ort ergänzen oder in der Trefferliste die richtige Nummer wählen (`--pick`). |
| Falsches Haus markiert | Vorschaubild prüfen und das richtige Gebäude per EGID wählen. |
| `pip install` scheitert | Python 3.10 oder neuer verwenden und die virtuelle Umgebung aktivieren, siehe README. |
| Modell zu hoch oder zu schwer | Gelände stauchen (`--terrain-scale 0.5`) oder den Ausschnitt verkleinern. |
| Neubau fehlt | Die Gebäudedaten von swisstopo werden alle paar Jahre nachgeführt. Sehr neue Gebäude sind evtl. noch nicht drin. |
| Hecken oder Böschungen als Bäume | Die Bäume sind aus Messdaten abgeleitet. Ohne Bäume drucken (`--no-trees`), wenn es stört. |

## Datenquellen und Lizenz

Alle Daten sind Open Government Data und frei nutzbar, auch kommerziell, mit Quellenangabe "© swisstopo".

- Bundesamt für Landestopografie swisstopo: [swissALTI3D](https://www.swisstopo.admin.ch/de/hoehenmodell-swissalti3d), swissSURFACE3D, [swissBUILDINGS3D 3.0](https://www.swisstopo.admin.ch/de/landschaftmodell-swissbuildings3d-3-0-beta), Vektordaten Basiskarte
- Bundesamt für Statistik BFS: Eidgenössisches Gebäude- und Wohnungsregister (GWR), für die Gebäudenummer EGID
- Werkzeug: [KimThurnherr/georelief-3D](https://github.com/KimThurnherr/georelief-3D), MIT-Lizenz
