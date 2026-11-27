#!/usr/bin/env python3
"""georelief-3D: druckbares 3D-Relief (STL) eines Kartenausschnitts in der Schweiz.

Gelände, Gebäude, Strassen und Bäume aus den offenen Daten von swisstopo,
dazu optional ein separater Marker für ein einzelnes Gebäude (Mehrfarbendruck).

Beispiel:
    python georelief.py --address "Bundesplatz 3, 3011 Bern"
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

STAC = "https://data.geo.admin.ch/api/stac/v0.9/collections"
SEARCH = "https://api3.geo.admin.ch/rest/services/api/SearchServer"
IDENTIFY = "https://api3.geo.admin.ch/rest/services/api/MapServer/identify"
VECTOR_TILES = "https://vectortiles0.geo.admin.ch/tiles/ch.swisstopo.base.vt/v1.0.0/{z}/{x}/{y}.pbf"
USER_AGENT = "georelief-3D (+https://github.com/KimThurnherr/georelief-3d)"

# Strassenbreiten in Metern je Klasse der swisstopo-Vektordaten
ROAD_WIDTH = {"motorway": 9, "trunk": 8, "primary": 7, "secondary": 6.5, "tertiary": 6,
              "minor": 4.5, "track": 3, "footway": 2.8, "path": 2.8, "transit": 3, "rail": 3}
# Linien, die nicht auf dem Boden liegen oder als Strasse falsch aussehen
ROAD_SKIP = {"gondola", "cable_car", "chair_lift", "drag_lift", "aerialway_goods",
             "mask_terrain", "via_ferrata", "trail"}


def log(msg: str) -> None:
    print(msg, flush=True)


# --------------------------------------------------------------------------- HTTP

def http_get(url: str, params: dict | None = None) -> bytes:
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
        if r.headers.get("Content-Encoding") == "gzip" or data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        return data


def http_json(url: str, params: dict | None = None) -> dict:
    return json.loads(http_get(url, params))


def download(url: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=600) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    tmp.replace(dest)
    return dest


# --------------------------------------------------------------------------- Ort

def geocode(address: str, pick: int | None):
    """Adresse ueber die swisstopo-Suche in LV95-Koordinaten (E, N) auflösen."""
    res = http_json(SEARCH, {"searchText": address, "type": "locations", "origins": "address",
                             "sr": "2056", "limit": 10})["results"]
    if not res:
        sys.exit(f"Adresse nicht gefunden: {address}")
    hits = [(r["attrs"]["label"].replace("<b>", "").replace("</b>", ""),
             r["attrs"]["y"], r["attrs"]["x"]) for r in res]          # y = Ost, x = Nord
    if len(hits) > 1 and pick is None:
        log("Mehrere Treffer. Bitte mit --pick NUMMER auswählen oder PLZ/Ort ergänzen:")
        for i, (label, e, n) in enumerate(hits, 1):
            log(f"  {i}: {label}")
        sys.exit(2)
    label, e, n = hits[(pick or 1) - 1]
    log(f"Adresse: {label}  (LV95 {e:.1f} / {n:.1f})")
    return float(e), float(n)


def egid_at(e: float, n: float) -> str | None:
    """Gebäudenummer (EGID) aus dem eidg. Gebäude- und Wohnungsregister am Punkt."""
    try:
        res = http_json(IDENTIFY, {
            "geometry": f"{e},{n}", "geometryType": "esriGeometryPoint",
            "layers": "all:ch.bfs.gebaeude_wohnungs_register", "mapExtent": f"{e-500},{n-500},{e+500},{n+500}",
            "imageDisplay": "1000,1000,96", "tolerance": 3, "sr": "2056", "returnGeometry": "false"})["results"]
    except Exception:
        return None
    return str(res[0]["attributes"]["egid"]) if res else None


# --------------------------------------------------------------------------- Daten

def bbox_wgs84(x0, y0, x1, y1, pad=0.0):
    from pyproj import Transformer
    t = Transformer.from_crs(2056, 4326, always_xy=True)
    a = t.transform(x0 - pad, y0 - pad)
    b = t.transform(x1 + pad, y1 + pad)
    return a[0], a[1], b[0], b[1]


def stac_items(collection: str, bb) -> list:
    out, url = [], f"{STAC}/{collection}/items"
    params = {"bbox": ",".join(f"{v:.6f}" for v in bb), "limit": 100}
    while url:
        d = http_json(url, params)
        out += d["features"]
        url = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
        params = None
    return out


def latest_tiles(items: list, suffix: str, key_fn) -> list[str]:
    """Pro Kachel die neueste Ausgabe wählen und die passende Datei-URL liefern."""
    best: dict = {}
    for it in items:
        key, year = key_fn(it["id"])
        if key is None:
            continue
        href = next((a["href"] for k, a in it["assets"].items() if k.endswith(suffix)), None)
        if href and (key not in best or year > best[key][0]):
            best[key] = (year, href)
    return [h for _, h in best.values()]


def raster_key(item_id: str):
    # swissalti3d_2025_2611-1259 -> ("2611-1259", "2025")
    p = item_id.split("_")
    return p[-1], p[-2]


def buildings_key(item_id: str):
    # swissbuildings3d_3_0_2024_1067-14 -> ("1067-14", "2024"); Gesamt-CH-Pakete ohne Blatt ignorieren
    p = item_id.split("_")
    if len(p) < 5 or "-" not in p[-1]:
        return None, None
    return p[-1], p[-2]


def mosaic(files: list[Path], x0, y0, size_m, res):
    import rasterio
    from rasterio.merge import merge
    srcs = [rasterio.open(f) for f in files]
    arr, _ = merge(srcs, bounds=(x0, y0, x0 + size_m, y0 + size_m), res=res)
    for s in srcs:
        s.close()
    return arr[0].astype(np.float64)


def iter_gml(zip_files: list[Path]):
    """CityGML-Dateien direkt aus den ZIP-Archiven öffnen, ohne sie zu entpacken."""
    for zpath in zip_files:
        with zipfile.ZipFile(zpath) as zf:
            for member in zf.namelist():
                if member.lower().endswith(".gml"):
                    with zf.open(member) as fh:
                        yield fh


def parse_buildings(zip_files: list[Path], x0, y0, x1, y1):
    """Gebäude aus CityGML lesen, deren Geometrie den Ausschnitt berührt."""
    from lxml import etree
    G = "{http://www.opengis.net/gml}"
    GEN = "{http://www.opengis.net/citygml/generics/2.0}"
    out = []
    for fh in iter_gml(zip_files):
        for _, el in etree.iterparse(fh, tag="{http://www.opengis.net/citygml/building/2.0}Building",
                                     huge_tree=True):
            polys, egid, inside = [], None, False
            for a in el.iter(GEN + "stringAttribute", GEN + "intAttribute"):
                if a.get("name") == "EGID":
                    v = a.find(GEN + "value")
                    egid = v.text if v is not None else None
            for surf in el.iter():
                tag = etree.QName(surf).localname
                if tag not in ("RoofSurface", "WallSurface", "GroundSurface"):
                    continue
                for pl in surf.iter(G + "posList"):
                    v = list(map(float, pl.text.split()))
                    pts = [(v[i], v[i + 1], v[i + 2]) for i in range(0, len(v), 3)]
                    polys.append((tag, pts))
                    if not inside:
                        inside = any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for p in pts)
            if inside:
                out.append({"egid": egid, "polys": polys})
            el.clear()
            while el.getprevious() is not None:
                del el.getparent()[0]
    return out


def fetch_vector(x0, y0, x1, y1):
    """Strassen, Gewässer und Bachläufe aus den swisstopo-Vektorkacheln (Zoom 14) in LV95.

    Liefert {"roads": [(klasse, linie)], "water": [polygon-ringe], "streams": [linie]}.
    """
    import mapbox_vector_tile as mvt
    from pyproj import Transformer
    to_lv95 = Transformer.from_crs(4326, 2056, always_xy=True)
    lo0, la0, lo1, la1 = bbox_wgs84(x0, y0, x1, y1, pad=60)
    z = 14
    n = 2 ** z

    def tile(lon, lat):
        return (int((lon + 180) / 360 * n),
                int((1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n))

    tx0, ty1 = tile(lo0, la0)
    tx1, ty0 = tile(lo1, la1)
    out = {"roads": [], "water": [], "streams": []}
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            try:
                d = mvt.decode(http_get(VECTOR_TILES.format(z=z, x=tx, y=ty)))
            except Exception as ex:          # fehlende Kachel ist kein Abbruchgrund
                log(f"  Vektorkachel {tx}/{ty} übersprungen: {ex}")
                continue

            def conv(c, tx=tx, ty=ty, ext=4096):
                lon = (tx + c[0] / ext) / n * 360 - 180
                yy = ty + 1 - c[1] / ext
                lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * yy / n))))
                return to_lv95.transform(lon, lat)

            for lname, layer in d.items():
                ext = layer.get("extent", 4096)
                cv = (lambda c, f=conv, e=ext: f(c, ext=e))
                for f in layer["features"]:
                    p, g = f["properties"], f["geometry"]
                    if p.get("brunnel") == "tunnel":
                        continue
                    t, co = g["type"], g["coordinates"]
                    if lname == "transportation" and p.get("class") not in ROAD_SKIP:
                        lines = [co] if t == "LineString" else co if t == "MultiLineString" else []
                        out["roads"] += [(p.get("class"), [cv(c) for c in ln]) for ln in lines if len(ln) >= 2]
                    elif lname == "water" and t in ("Polygon", "MultiPolygon"):
                        polys = [co] if t == "Polygon" else co
                        out["water"] += [[[cv(c) for c in ring] for ring in poly] for poly in polys]
                    elif lname == "waterway" and p.get("class") in ("stream", "river", "canal"):
                        lines = [co] if t == "LineString" else co if t == "MultiLineString" else []
                        out["streams"] += [[cv(c) for c in ln] for ln in lines if len(ln) >= 2]
    return out


# --------------------------------------------------------------------------- Geometrie

def tri_poly(pts3):
    """Ebenes 3D-Polygon triangulieren -> Liste von Dreiecken (3x3)."""
    import mapbox_earcut as earcut
    P = np.array(pts3[:-1] if tuple(pts3[0]) == tuple(pts3[-1]) else pts3, dtype=np.float64)
    if len(P) < 3:
        return []
    nrm = np.zeros(3)
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        nrm += [(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])]
    ax = int(np.argmax(np.abs(nrm)))
    k = [i for i in range(3) if i != ax]
    idx = earcut.triangulate_float64(P[:, k], np.array([len(P)], dtype=np.uint32))
    return [P[idx[i:i + 3]] for i in range(0, len(idx), 3)]


class Grid:
    def __init__(self, x0, y1, n, res):
        self.x0, self.y1, self.n, self.res = x0, y1, n, res

    def to_px(self, x, y):
        return (x - (self.x0 + self.res / 2)) / self.res, ((self.y1 - self.res / 2) - y) / self.res

    def raster_tri(self, tri, grid, mask=None):
        """Dreieck mit z-Werten in ein Raster schreiben (Maximum)."""
        n = self.n
        c, r = self.to_px(tri[:, 0], tri[:, 1])
        z = tri[:, 2]
        c0, c1 = int(max(math.floor(c.min()), 0)), int(min(math.ceil(c.max()), n - 1))
        r0, r1 = int(max(math.floor(r.min()), 0)), int(min(math.ceil(r.max()), n - 1))
        if c0 > c1 or r0 > r1:
            return
        cc, rr = np.meshgrid(np.arange(c0, c1 + 1), np.arange(r0, r1 + 1))
        d = (r[1] - r[2]) * (c[0] - c[2]) + (c[2] - c[1]) * (r[0] - r[2])
        if abs(d) < 1e-9:
            return
        l1 = ((r[1] - r[2]) * (cc - c[2]) + (c[2] - c[1]) * (rr - r[2])) / d
        l2 = ((r[2] - r[0]) * (cc - c[2]) + (c[0] - c[2]) * (rr - r[2])) / d
        l3 = 1 - l1 - l2
        ins = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
        if not ins.any():
            return
        zz = l1 * z[0] + l2 * z[1] + l3 * z[2]
        sub = grid[r0:r1 + 1, c0:c1 + 1]
        np.maximum(sub, np.where(ins, zz, -np.inf), out=sub)
        if mask is not None:
            mask[r0:r1 + 1, c0:c1 + 1] |= ins


def heightfield_solid(H, size_mm, target_tris):
    """Höhenfeld in einen geschlossenen Körper (Oberfläche, Seitenwände, Boden) umwandeln."""
    import mapbox_earcut as earcut
    import pyfqmr
    import trimesh
    from trimesh.grouping import group_rows

    n = H.shape[0]
    xs = np.linspace(0, size_mm, n)
    X, Y = np.meshgrid(xs, xs[::-1])          # Zeile 0 = Norden = oben
    top = np.column_stack([X.ravel(), Y.ravel(), H.ravel()])
    idx = np.arange(n * n).reshape(n, n)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    F = np.vstack([np.column_stack([a, c, b]), np.column_stack([b, c, d])])

    s = pyfqmr.Simplify()
    s.setMesh(top, F)
    s.simplify_mesh(target_count=target_tris, aggressiveness=5, preserve_border=True, verbose=0)
    V, F, _ = s.getMesh()
    t = trimesh.Trimesh(V, F, process=True)
    # beim Vereinfachen entstandene, umgeklappte Doppel-Dreiecke entfernen
    fs = np.sort(t.faces, axis=1)
    _, inv, cnt = np.unique(fs, axis=0, return_inverse=True, return_counts=True)
    t.update_faces(cnt[inv.ravel()] == 1)
    t.remove_unreferenced_vertices()

    be = t.edges[group_rows(t.edges_sorted, require_count=1)]
    nxt = {int(u): int(v) for u, v in be}
    start = int(be[0][0])
    loop, cur = [start], nxt[start]
    while cur != start:
        loop.append(cur)
        cur = nxt[cur]
    loop = np.array(loop)
    V = t.vertices.copy()
    nv = len(V)
    bot = V[loop].copy()
    bot[:, 2] = 0
    V = np.vstack([V, bot])
    m = len(loop)
    pb = nv + np.arange(m)
    nx = np.roll(np.arange(m), -1)
    walls = np.vstack([np.column_stack([loop[nx], loop, pb]), np.column_stack([loop[nx], pb, pb[nx]])])
    bf = earcut.triangulate_float64(bot[:, :2].astype(np.float64), np.array([m], dtype=np.uint32)).reshape(-1, 3)
    solid = trimesh.Trimesh(V, np.vstack([t.faces, walls, pb[bf]]), process=True)
    trimesh.repair.fix_normals(solid)
    return solid


def _fill_pinches(q):
    """Maskenstellen, die sich nur über eine Ecke berühren, auffüllen (sonst nicht-mannigfaltig)."""
    for _ in range(50):
        a, b, c, d = q[:-1, :-1], q[:-1, 1:], q[1:, :-1], q[1:, 1:]
        p1 = a & d & ~b & ~c
        p2 = b & c & ~a & ~d
        if not (p1.any() or p2.any()):
            break
        q[:-1, 1:] |= p1
        q[1:, :-1] |= p1
        q[:-1, :-1] |= p2
        q[1:, 1:] |= p2
    return q


def masked_part(Ztop, Zbot, mask, size_mm, target_tris):
    """Teil-Körper über einer Maske: Oberseite Ztop, Unterseite Zbot (beides Raster in mm).

    Für den Mehrfarbendruck: jedes Teil liegt auf dem Gelände und ist für sich geschlossen.
    Nur die Oberseite wird vereinfacht (Rand bleibt erhalten); die Unterseite übernimmt deren
    Dreiecke, die Seitenwände verbinden die Ränder. So ist das Teil immer wasserdicht.
    """
    import pyfqmr
    import trimesh
    from scipy import ndimage as ndi
    from trimesh.grouping import group_rows

    n = mask.shape[0]
    quad = _fill_pinches((mask[:-1, :-1] & mask[:-1, 1:] & mask[1:, :-1] & mask[1:, 1:]).copy())
    if not quad.any():
        return None
    rr, cc = np.nonzero(quad)
    i = rr * n + cc
    F = np.vstack([np.column_stack([i, i + n, i + 1]), np.column_stack([i + 1, i + n, i + n + 1])])
    used, F = np.unique(F, return_inverse=True)
    F = F.reshape(-1, 3)
    r, c = np.divmod(used, n)
    step = size_mm / (n - 1)
    V = np.column_stack([c * step, size_mm - r * step, Ztop[r, c]])

    if len(F) > target_tris:
        s = pyfqmr.Simplify()
        s.setMesh(V, F)
        s.simplify_mesh(target_count=target_tris, aggressiveness=5, preserve_border=True, verbose=0)
        V, F, _ = s.getMesh()
    t = trimesh.Trimesh(V, F, process=True)
    for _ in range(30):                       # beim Vereinfachen umgeklappte Stellen entfernen
        u, inv, cnt = np.unique(t.edges_sorted, axis=0, return_inverse=True, return_counts=True)
        bad = (cnt > 2)[inv].reshape(-1, 3).any(axis=1)
        fs = np.sort(t.faces, axis=1)
        _, finv, fcnt = np.unique(fs, axis=0, return_inverse=True, return_counts=True)
        bad |= fcnt[finv.ravel()] > 1
        # Randpunkte, durch die zwei Randschleifen laufen (sonst doppelte Seitenwand-Kante)
        bnd = u[cnt == 1].ravel()
        pinch = np.nonzero(np.bincount(bnd, minlength=len(t.vertices)) > 2)[0]
        if len(pinch):
            bad |= np.isin(t.faces, pinch).any(axis=1)
        if not bad.any():
            break
        t.update_faces(~bad)
        t.remove_unreferenced_vertices()

    V = t.vertices
    m = len(V)
    zb = ndi.map_coordinates(Zbot, [(size_mm - V[:, 1]) / step, V[:, 0] / step], order=1, mode="nearest")
    B = V.copy()
    B[:, 2] = np.minimum(zb, V[:, 2] - 0.2)     # mindestens 0.2 mm dick
    be = t.edges[group_rows(t.edges_sorted, require_count=1)]
    walls = np.vstack([np.column_stack([be[:, 1], be[:, 0], be[:, 0] + m]),
                       np.column_stack([be[:, 1], be[:, 0] + m, be[:, 1] + m])])
    out = trimesh.Trimesh(np.vstack([V, B]), np.vstack([t.faces, t.faces[:, ::-1] + m, walls]), process=False)
    trimesh.repair.fix_normals(out)
    return out


def marker_solid(polys, mxy, z_of, base_z):
    """Marker-Gebäude als geschlossener Körper: Grundriss-Extrusion geschnitten mit dem Dach."""
    import manifold3d as mf
    import trimesh
    from shapely.geometry import Polygon
    from shapely.geometry.polygon import orient
    from shapely.ops import unary_union

    roofs = [Polygon([mxy(x, y) for x, y, _ in pts]).buffer(0)
             for typ, pts in polys if typ == "RoofSurface" and len(pts) >= 4]
    if not roofs:
        return None
    fp = unary_union(roofs).buffer(0.002).buffer(-0.002).simplify(0.001)
    if fp.geom_type == "MultiPolygon":
        fp = max(fp.geoms, key=lambda g: g.area)
    fp = orient(fp, 1.0)
    ext = mf.Manifold.extrude(mf.CrossSection([np.array(fp.exterior.coords[:-1])]), 200.0).translate((0, 0, base_z))

    minx, miny, maxx, maxy = fp.bounds
    g = max(0.02, max(maxx - minx, maxy - miny) / 250)   # feines Raster, bei grossen Gebäuden gröber
    xs = np.arange(minx - 0.1, maxx + 0.1 + g, g)
    ys = np.arange(miny - 0.1, maxy + 0.1 + g, g)
    GX, GY = np.meshgrid(xs, ys)
    Z = np.full(GX.shape, -np.inf)
    for typ, pts in polys:
        if typ != "RoofSurface":
            continue
        for tri in tri_poly(pts):
            P = np.array([(*mxy(x, y), z_of(z)) for x, y, z in tri])
            a, b, c = P
            d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(d) < 1e-12:
                continue
            l1 = ((b[1] - c[1]) * (GX - c[0]) + (c[0] - b[0]) * (GY - c[1])) / d
            l2 = ((c[1] - a[1]) * (GX - c[0]) + (a[0] - c[0]) * (GY - c[1])) / d
            l3 = 1 - l1 - l2
            ins = (l1 >= -1e-3) & (l2 >= -1e-3) & (l3 >= -1e-3)
            Z = np.where(ins, np.maximum(Z, l1 * a[2] + l2 * b[2] + l3 * c[2]), Z)
    if not np.isfinite(Z).any():
        return None
    Z = np.where(np.isfinite(Z), Z, Z[np.isfinite(Z)].max())
    Z = np.maximum(Z, base_z + 0.3)

    ny, nx = Z.shape
    top = np.column_stack([GX.ravel(), GY.ravel(), Z.ravel()])
    bot = top.copy()
    bot[:, 2] = base_z - 1
    idx = np.arange(nx * ny).reshape(ny, nx)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    o = nx * ny
    per = np.concatenate([idx[0, :], idx[1:, -1], idx[-1, ::-1][1:], idx[::-1, 0][1:-1]])
    nxp = np.roll(per, -1)
    F = np.vstack([np.column_stack([a, b, c]), np.column_stack([b, d, c]),
                   np.column_stack([a + o, c + o, b + o]), np.column_stack([b + o, c + o, d + o]),
                   np.column_stack([per, per + o, nxp]), np.column_stack([nxp, per + o, nxp + o])])
    hm = trimesh.Trimesh(np.vstack([top, bot]), F, process=False)
    if hm.volume < 0:
        hm.invert()
    roof = mf.Manifold(mf.Mesh(vert_properties=np.asarray(hm.vertices, np.float32),
                               tri_verts=np.asarray(hm.faces, np.uint32)))
    mm = (ext ^ roof).to_mesh()
    out = trimesh.Trimesh(mm.vert_properties[:, :3].astype(np.float64), mm.tri_verts, process=False)
    out.merge_vertices(digits_vertex=4)
    out.update_faces(out.nondegenerate_faces())
    out.remove_unreferenced_vertices()
    trimesh.repair.fix_normals(out)
    return out


# --------------------------------------------------------------------------- Ablauf

def build(args):
    from scipy import ndimage as ndi

    out_dir = Path(args.out)
    cache = Path(args.cache)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.lv95:
        ce, cn = args.lv95
    elif args.wgs84:
        from pyproj import Transformer
        ce, cn = Transformer.from_crs(4326, 2056, always_xy=True).transform(args.wgs84[1], args.wgs84[0])
    else:
        ce, cn = geocode(args.address, args.pick)

    size_m = args.size_km * 1000.0
    res = max(0.5, size_m / 2000.0)                 # Rasteraufloesung, höchstens 2000x2000 Punkte
    n = int(round(size_m / res))
    x0, y0 = ce - size_m / 2, cn - size_m / 2
    x1, y1 = x0 + size_m, y0 + size_m
    S = args.model_mm / ((n - 1) * res)               # mm pro Meter (horizontal)
    name = args.name or "georelief"
    log(f"Ausschnitt {args.size_km:g} x {args.size_km:g} km, Modell {args.model_mm:g} mm, Raster {res:g} m")

    # ---- Daten holen
    bb = bbox_wgs84(x0, y0, x1, y1)
    log("Hole Höhendaten (swissALTI3D, swissSURFACE3D) ...")
    dtm_urls = latest_tiles(stac_items("ch.swisstopo.swissalti3d", bb), "_0.5_2056_5728.tif", raster_key)
    dsm_urls = latest_tiles(stac_items("ch.swisstopo.swisssurface3d-raster", bb), "_0.5_2056_5728.tif", raster_key)
    if not dtm_urls:
        sys.exit("Keine Höhendaten gefunden - liegt der Ort in der Schweiz?")
    dtm_files = [download(u, cache / "alti" / u.rsplit("/", 1)[1]) for u in dtm_urls]
    dsm_files = [download(u, cache / "surface" / u.rsplit("/", 1)[1]) for u in dsm_urls]
    dtm = mosaic(dtm_files, x0, y0, size_m, res)
    dsm = mosaic(dsm_files, x0, y0, size_m, res) if dsm_files else dtm.copy()

    log("Hole Gebäude (swissBUILDINGS3D 3.0) ...")
    gml_files = [download(u, cache / "buildings" / u.rsplit("/", 1)[1])
                 for u in latest_tiles(stac_items("ch.swisstopo.swissbuildings3d_3_0", bb), "citygml.zip", buildings_key)]
    blds = parse_buildings(gml_files, x0 - 30, y0 - 30, x1 + 30, y1 + 30)
    log(f"  {len(blds)} Gebäude im Ausschnitt")

    # ---- Gelände
    zmin = dtm.min()
    T = args.base_mm + (dtm - zmin) * S * args.terrain_scale
    grid = Grid(x0, y1, n, res)

    # ---- Marker bestimmen
    marker_egid = None
    if not args.no_marker:
        marker_egid = args.marker_egid or egid_at(ce, cn)
        if marker_egid and not any(b["egid"] == marker_egid for b in blds):
            log(f"  EGID {marker_egid} nicht in den 3D-Gebäudedaten, nehme das Gebäude am Punkt")
            marker_egid = None
        if not marker_egid:
            from shapely.geometry import Point, Polygon
            from shapely.ops import unary_union
            p = Point(ce, cn)
            best = None
            for b in blds:
                fp = unary_union([Polygon([q[:2] for q in pts]).buffer(0)
                                  for t, pts in b["polys"] if t == "RoofSurface" and len(pts) >= 3])
                dist = fp.distance(p)
                if dist < 5 and (best is None or dist < best[0]):
                    best = (dist, b)
            if best:
                best[1]["egid"] = best[1]["egid"] or "__marker__"
                marker_egid = best[1]["egid"]
        log(f"  Marker: {'EGID ' + marker_egid if marker_egid and marker_egid != '__marker__' else marker_egid or 'kein Gebäude gefunden'}")

    # ---- Gebäude rastern
    roof = np.full((n, n), -np.inf)
    marker_mask = np.zeros((n, n), bool)
    marker_polys = None
    for b in blds:
        is_m = marker_egid is not None and b["egid"] == marker_egid
        for typ, pts in b["polys"]:
            if typ == "RoofSurface" and len(pts) >= 3:
                for t in tri_poly(pts):
                    grid.raster_tri(t, roof, marker_mask if is_m else None)
        if is_m:
            marker_polys = b["polys"]
    bmask = np.isfinite(roof)
    hb = np.where(bmask, np.maximum(np.clip(roof - dtm, 0, None), 2.5), 0)
    Bz = T + hb * S * args.building_scale

    # ---- Strassen und Gewässer (swisstopo-Vektordaten)
    road = np.zeros((n, n), bool)
    water = np.zeros((n, n), bool)
    want_water = args.split and not args.no_water
    if not args.no_roads or want_water:
        log("Hole Strassen und Gewässer (swisstopo-Vektordaten) ...")
        from affine import Affine
        from rasterio.features import rasterize
        from shapely.geometry import LineString, Polygon
        vec = fetch_vector(x0, y0, x1, y1)
        aff = Affine(res, 0, x0, 0, -res, y1)
        if not args.no_roads:
            shapes = [(LineString(ln).buffer(ROAD_WIDTH.get(cls, 3) / 2), 1) for cls, ln in vec["roads"]]
            if shapes:
                road = rasterize(shapes, out_shape=(n, n), transform=aff, fill=0).astype(bool)
        if want_water:
            shapes = []
            for rings in vec["water"]:
                poly = Polygon(rings[0], rings[1:]).buffer(0)
                if not poly.is_empty:
                    shapes.append((poly, 1))
            shapes += [(LineString(ln).buffer(1.5), 1) for ln in vec["streams"]]
            if shapes:
                water = rasterize(shapes, out_shape=(n, n), transform=aff, fill=0).astype(bool)

    # ---- Bäume aus Oberflächenmodell minus Geländemodell
    Tz = np.zeros((n, n))
    if not args.no_trees:
        log("Berechne Bäume ...")
        ndsm = dsm - dtm
        veg = (ndsm > 2.5) & ~ndi.binary_dilation(bmask, iterations=max(1, round(1.5 / res)))
        veg = ndi.binary_opening(veg, iterations=1)
        sm = ndi.gaussian_filter(np.where(veg, ndsm, 0), 0.75 / res)
        mx = ndi.maximum_filter(sm, size=max(3, int(round(4.5 / res)) | 1))
        tops = np.argwhere((sm == mx) & veg & (sm > 3.0))
        for r, c in tops:
            h = ndsm[r, c]
            rad_m = float(np.clip(1.6 + 0.12 * h, 2.4, 4.2)) * max(1.0, res / 0.5) ** 0.5
            R = rad_m * S
            rp = int(math.ceil(rad_m / res))
            r0, r1, c0, c1 = max(r - rp, 0), min(r + rp, n - 1), max(c - rp, 0), min(c + rp, n - 1)
            rr, cc = np.mgrid[r0:r1 + 1, c0:c1 + 1]
            d2 = ((rr - r) ** 2 + (cc - c) ** 2) * (res * S) ** 2
            dome = np.where(d2 < R * R, np.sqrt(np.clip(R * R - d2, 0, None)), -1)
            apex = T[r, c] + min(0.35 + h * S * 0.35, 2.4)
            zz = np.where(dome >= 0, np.maximum(apex - R + dome, T[rr, cc] + 0.15), 0)
            np.maximum(Tz[r0:r1 + 1, c0:c1 + 1], zz, out=Tz[r0:r1 + 1, c0:c1 + 1])
        log(f"  {len(tops)} Baumkronen")

    parts_preview = None
    if not args.split:
        # ---- ein einziger Körper
        H = np.where(road & ~bmask, T + args.road_mm, T)
        H = np.maximum(H, np.where(bmask & ~marker_mask, Bz, 0))
        H = np.maximum(H, np.where(~bmask, Tz, 0))
        H = np.where(marker_mask, T, H)             # Lücke für den separaten Marker
        log("Erzeuge STL ...")
        main = heightfield_solid(H, args.model_mm, args.triangles)
        relief_path = out_dir / f"{name}_relief.stl"
        main.export(relief_path)
        log(f"  {relief_path}  ({len(main.faces):,} Dreiecke, Höhe {main.bounds[1][2]:.1f} mm, "
            f"geschlossen: {'ja' if main.is_watertight else 'NEIN'})")
    else:
        # ---- getrennte Teile für den Mehrfarbendruck (Vorrang: Marker > Gebäude > Bäume > Strassen > Wasser)
        WATER_DEPTH = 0.4
        m_bld = bmask & ~marker_mask
        m_tree = (Tz > T + 0.15) & ~bmask
        m_road = road & ~bmask & ~m_tree
        m_water = water & ~bmask & ~m_tree & ~m_road
        Hterr = T - WATER_DEPTH * m_water                 # Mulde für das Wasser
        H = np.where(m_bld, Bz, np.where(m_tree, Tz, np.where(m_road, T + max(args.road_mm, 0.3), T)))
        parts_preview = (m_bld, m_tree, m_road, m_water)
        log("Erzeuge STL (getrennte Teile) ...")
        terr = heightfield_solid(Hterr, args.model_mm, args.triangles)
        tp = out_dir / f"{name}_terrain.stl"
        terr.export(tp)
        log(f"  {tp}  ({len(terr.faces):,} Dreiecke, geschlossen: {'ja' if terr.is_watertight else 'NEIN'})")
        budget = max(50_000, args.triangles // 10)   # Oberseite je Teil
        specs = [("buildings", m_bld, Bz, T - 0.05),
                 ("trees", m_tree, Tz, T - 0.05),
                 ("roads", m_road, T + max(args.road_mm, 0.3), T - 0.05),
                 ("water", m_water, T, T - WATER_DEPTH - 0.05)]
        for label, msk, ztop, zbot in specs:
            if not msk.any():
                continue
            part = masked_part(ztop, zbot, msk, args.model_mm, budget)
            if part is None:
                continue
            pp = out_dir / f"{name}_{label}.stl"
            part.export(pp)
            log(f"  {pp}  ({len(part.faces):,} Dreiecke, geschlossen: {'ja' if part.is_watertight else 'NEIN'})")

    if marker_polys is not None:
        zg = min(p[2] for _, pts in marker_polys for p in pts)
        Tg = float(T[marker_mask].min()) if marker_mask.any() else args.base_mm

        def mxy(x, y):
            return (x - (x0 + res / 2)) * S, args.model_mm - (y1 - res / 2 - y) * S

        mk = marker_solid(marker_polys, mxy, lambda z: Tg + (z - zg) * S * args.building_scale, Tg)
        if mk is not None:
            mp = out_dir / f"{name}_marker.stl"
            mk.export(mp)
            log(f"  {mp}  (geschlossen: {'ja' if mk.is_watertight else 'NEIN'})")

    if not args.no_preview:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.colors import LightSource
        px = args.model_mm / (n - 1)
        sh = LightSource(azdeg=315, altdeg=35).hillshade(H, vert_exag=1, dx=px, dy=px)
        rgb = np.dstack([sh] * 3) * np.array([0.96, 0.95, 0.92])
        if parts_preview is not None:              # Farben wie im Mehrfarbendruck
            for msk, col in zip(parts_preview, ([0.62, 0.62, 0.64], [0.30, 0.58, 0.28],
                                                [0.35, 0.35, 0.37], [0.30, 0.55, 0.85])):
                rgb[msk] = sh[msk, None] * np.array(col) * 1.15
            rgb[marker_mask] = [0.85, 0.2, 0.2]
        else:
            rgb[marker_mask] = [0.2, 0.7, 0.3]
        step = max(1, n // 1000)
        pv = out_dir / f"{name}_preview.png"
        plt.imsave(pv, np.clip(rgb[::step, ::step], 0, 1))
        log(f"  {pv}")
    log("Fertig. Daten: (c) swisstopo")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Druckbares 3D-Relief (STL) aus swisstopo-Daten erzeugen.")
    loc = ap.add_mutually_exclusive_group(required=True)
    loc.add_argument("--address", help='Adresse in der Schweiz, z.B. "Bundesplatz 3, 3011 Bern"')
    loc.add_argument("--lv95", nargs=2, type=float, metavar=("E", "N"), help="Mittelpunkt in LV95, z.B. 2600000 1200000")
    loc.add_argument("--wgs84", nargs=2, type=float, metavar=("LAT", "LON"), help="Mittelpunkt in WGS84, z.B. 46.9466 7.4440")
    ap.add_argument("--pick", type=int, help="Treffernummer, wenn die Adresse mehrfach vorkommt")
    ap.add_argument("--size-km", type=float, default=1.0, help="Kantenlänge des Ausschnitts in km (Standard 1)")
    ap.add_argument("--model-mm", type=float, default=220.0, help="Kantenlänge des Modells in mm (Standard 220)")
    ap.add_argument("--base-mm", type=float, default=3.0, help="Mindestdicke der Platte in mm (Standard 3)")
    ap.add_argument("--terrain-scale", type=float, default=1.0, help="Überhöhung Gelände (Standard 1.0, flacher z.B. 0.5)")
    ap.add_argument("--building-scale", type=float, default=1.6, help="Überhöhung Gebäude (Standard 1.6)")
    ap.add_argument("--road-mm", type=float, default=0.35, help="Strassen erhaben in mm (Standard 0.35, 0 = flach)")
    ap.add_argument("--no-trees", action="store_true", help="keine Bäume")
    ap.add_argument("--no-roads", action="store_true", help="keine Strassen")
    ap.add_argument("--no-marker", action="store_true", help="kein separater Marker")
    ap.add_argument("--marker-egid", help="Gebäude für den Marker per EGID wählen")
    ap.add_argument("--split", action="store_true",
                    help="Mehrfarbendruck: Gelände, Gebäude, Bäume, Strassen und Gewässer als eigene STL")
    ap.add_argument("--no-water", action="store_true", help="bei --split keine Gewässer")
    ap.add_argument("--triangles", type=int, default=1_600_000, help="Dreiecke der Reliefoberfläche (Standard 1.6 Mio.)")
    ap.add_argument("--name", help="Dateiname-Präfix (Standard georelief)")
    ap.add_argument("--out", default="output", help="Ausgabeordner (Standard output)")
    ap.add_argument("--cache", default="cache", help="Ordner für heruntergeladene Daten (Standard cache)")
    ap.add_argument("--no-preview", action="store_true", help="kein Vorschaubild")
    args = ap.parse_args(argv)
    if not 0.1 <= args.size_km <= 5:
        ap.error("--size-km muss zwischen 0.1 und 5 liegen")
    build(args)


if __name__ == "__main__":
    main()
