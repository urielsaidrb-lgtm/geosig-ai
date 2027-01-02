import json, re, csv, io
from fastapi import FastAPI, UploadFile, File, Form
from backend.api.gis_files import (read_geopackage, read_geotiff_metadata,
                                   compute_ndvi, compute_terrain)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from shapely.geometry import shape, mapping
from shapely.ops import transform as shp_transform
from shapely.validation import explain_validity
from pyproj import Transformer, CRS
from pyproj.aoi import AreaOfInterest
from pyproj.database import query_utm_crs_info

app = FastAPI(title="GeoSIG AI API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class AnalyzeIn(BaseModel):
    geojson: dict
    instruction: str = ""

def features(gj):
    if gj.get("type") == "FeatureCollection": return gj.get("features", [])
    if gj.get("type") == "Feature": return [gj]
    return [{"type": "Feature", "properties": {}, "geometry": gj}]

def parse_instruction(text):
    t = text.lower()
    return {
        "map_type": "macrolocalización" if "macro" in t else "microlocalización" if "micro" in t else "localización",
        "utm": "utm" in t, "scale_bar": "escala" in t, "north": "norte" in t,
        "legend": "leyenda" in t, "contours": "curva" in t, "roads": "camino" in t,
        "localities": "localidad" in t, "paper": "carta horizontal" if "carta" in t else "carta",
        "title": (re.search(r"t[íi]tulo[:\s]+([^\n.]+)", text, re.I).group(1).strip()
                  if re.search(r"t[íi]tulo[:\s]+([^\n.]+)", text, re.I) else None),
    }

@app.get("/health")
def health(): return {"status": "ok", "service": "GeoSIG AI", "version": "0.1.0"}

@app.post("/api/analyze")
def analyze(data: AnalyzeIn):
    feats = features(data.geojson)
    geoms, types, props = [], {}, set()
    for f in feats:
        if not f.get("geometry"): continue
        g = shape(f["geometry"]); geoms.append(g)
        types[g.geom_type] = types.get(g.geom_type, 0) + 1
        props.update((f.get("properties") or {}).keys())
    if not geoms: return {"error": "No se encontraron geometrías válidas."}
    from shapely.ops import unary_union
    union = unary_union(geoms)
    minx, miny, maxx, maxy = union.bounds
    cx, cy = union.centroid.x, union.centroid.y
    utm_list = query_utm_crs_info(datum_name="WGS 84", area_of_interest=AreaOfInterest(cx, cy, cx, cy))
    utm = CRS.from_epsg(utm_list[0].code) if utm_list else CRS.from_epsg(32613)
    tr = Transformer.from_crs("EPSG:4326", utm, always_xy=True)
    projected = shp_transform(tr.transform, union)
    ucx, ucy = tr.transform(cx, cy)
    return {
        "plan": parse_instruction(data.instruction),
        "features": len(feats), "geometry_types": types, "property_fields": sorted(props),
        "bbox": [minx, miny, maxx, maxy],
        "centroid": {"lon": cx, "lat": cy, "utm_x": round(ucx, 2), "utm_y": round(ucy, 2),
                     "utm_crs": str(utm.to_epsg()), "utm_name": utm.name},
        "area_ha": round(projected.area / 10000, 4),
        "perimeter_m": round(projected.length, 2),
        "valid": bool(union.is_valid), "validity": explain_validity(union),
        "source": "Datos cargados por el usuario (EPSG:4326 asumido; verificar CRS de origen)",
    }

@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    content = await file.read()
    if file.filename.lower().endswith(".gpkg"):
        return read_geopackage(content)
    if file.filename.lower().endswith((".tif", ".tiff")):
        return read_geotiff_metadata(content)
    if file.filename.lower().endswith(".zip"):
        import zipfile, shapefile
        zf = zipfile.ZipFile(io.BytesIO(content))
        names = {n.lower().rsplit(".",1)[-1]: n for n in zf.namelist()}
        if "shp" not in names:
            return {"error": "El ZIP no contiene un .shp. Comprime juntos .shp, .shx, .dbf y .prj."}
        reader = shapefile.Reader(shp=io.BytesIO(zf.read(names["shp"])),
                                  dbf=io.BytesIO(zf.read(names["dbf"])) if "dbf" in names else None,
                                  shx=io.BytesIO(zf.read(names["shx"])) if "shx" in names else None)
        return {"geojson": reader.__geo_interface__,
                "nota": "Shapefile leído. Verifica el CRS en el .prj antes de uso oficial."}
    raw = content.decode("utf-8", errors="ignore")
    name = file.filename.lower()
    if name.endswith((".geojson", ".json")):
        return {"geojson": json.loads(raw)}
    if name.endswith(".csv"):
        rows = list(csv.DictReader(io.StringIO(raw)))
        feats = []
        for r in rows:
            lon = next((float(r[k]) for k in r if k.lower() in ("lon", "lng", "longitud", "x")), None)
            lat = next((float(r[k]) for k in r if k.lower() in ("lat", "latitud", "y")), None)
            if lon is not None and lat is not None:
                feats.append({"type": "Feature", "properties": r,
                              "geometry": {"type": "Point", "coordinates": [lon, lat]}})
        return {"geojson": {"type": "FeatureCollection", "features": feats}}
    if name.endswith(".kml"):
        coords = re.findall(r"<coordinates>([^<]+)</coordinates>", raw)
        feats = []
        for c in coords:
            pts = [[float(p.split(",")[0]), float(p.split(",")[1])] for p in c.strip().split() if "," in p]
            geom = {"type": "Point", "coordinates": pts[0]} if len(pts) == 1 else \
                   {"type": "Polygon", "coordinates": [pts]} if pts[0] == pts[-1] else \
                   {"type": "LineString", "coordinates": pts}
            feats.append({"type": "Feature", "properties": {}, "geometry": geom})
        return {"geojson": {"type": "FeatureCollection", "features": feats}}
    return {"error": "Formato no soportado. Usa GeoPackage (.gpkg), GeoTIFF (.tif), GeoJSON, KML, CSV con lon/lat o ZIP con Shapefile (.shp/.shx/.dbf/.prj)."}

@app.post("/api/raster/ndvi")
async def raster_ndvi(file: UploadFile = File(...),
                      red_band: int = Form(1), nir_band: int = Form(2)):
    """NDVI real desde las bandas roja e infrarroja cercana de un GeoTIFF."""
    return compute_ndvi(await file.read(), red_band, nir_band)

@app.post("/api/raster/terrain")
async def raster_terrain(file: UploadFile = File(...),
                         band: int = Form(1), z_factor: float = Form(1.0)):
    """Pendiente y aspecto reales desde un DEM GeoTIFF de una banda."""
    return compute_terrain(await file.read(), band, z_factor)


# --- Fase 2: análisis espacial real ---
class SpatialIn(BaseModel):
    operation: str
    geojson: dict
    other: dict | None = None
    distance_m: float = 100

@app.post("/api/spatial")
def spatial(data: SpatialIn):
    from shapely.ops import unary_union
    def union_of(gj):
        gs = [shape(f["geometry"]) for f in features(gj) if f.get("geometry")]
        return unary_union(gs) if gs else None
    a = union_of(data.geojson)
    if a is None: return {"error": "Sin geometrías."}
    cx, cy = a.centroid.x, a.centroid.y
    utm_list = query_utm_crs_info(datum_name="WGS 84", area_of_interest=AreaOfInterest(cx, cy, cx, cy))
    utm = CRS.from_epsg(utm_list[0].code) if utm_list else CRS.from_epsg(32613)
    to_utm = Transformer.from_crs("EPSG:4326", utm, always_xy=True)
    to_geo = Transformer.from_crs(utm, "EPSG:4326", always_xy=True)
    ap = shp_transform(to_utm.transform, a)
    op = data.operation.lower()
    if op == "buffer":
        result_p = ap.buffer(data.distance_m)
    elif op in ("interseccion", "union", "diferencia", "recorte"):
        if not data.other: return {"error": "Esta operación necesita una segunda capa (other)."}
        bp = shp_transform(to_utm.transform, union_of(data.other))
        result_p = {"interseccion": ap.intersection(bp), "union": ap.union(bp),
                    "diferencia": ap.difference(bp), "recorte": ap.intersection(bp)}[op]
    elif op == "disolucion":
        result_p = ap
    else:
        return {"error": f"Operación no soportada: {op}. Usa buffer, interseccion, union, diferencia, recorte o disolucion."}
    result = shp_transform(to_geo.transform, result_p)
    return {"operation": op, "area_ha": round(result_p.area / 10000, 4),
            "perimeter_m": round(result_p.length, 2), "valid": bool(result.is_valid),
            "geojson": {"type": "FeatureCollection", "features": [
                {"type": "Feature", "properties": {"operacion": op}, "geometry": mapping(result)}]}}

# --- Fase 3: inventario forestal real ---
class Tree(BaseModel):
    especie: str = "Sin identificar"
    dn_cm: float
    altura_m: float | None = None

class ForestIn(BaseModel):
    trees: list[Tree]
    area_ha: float
    factor_forma: float = 0.5

@app.post("/api/forest")
def forest(data: ForestIn):
    import math
    from collections import Counter
    if not data.trees or data.area_ha <= 0:
        return {"error": "Se necesitan árboles y una superficie mayor a cero."}
    basal = sum(math.pi * (t.dn_cm / 200) ** 2 for t in data.trees)
    volumen = sum(math.pi * (t.dn_cm / 200) ** 2 * (t.altura_m or 0) * data.factor_forma
                  for t in data.trees if t.altura_m)
    counts = Counter(t.especie for t in data.trees)
    total = len(data.trees)
    ps = [c / total for c in counts.values()]
    shannon = -sum(p * math.log(p) for p in ps)
    simpson = 1 - sum(p * p for p in ps)
    return {
        "arboles": total, "densidad_arboles_ha": round(total / data.area_ha, 2),
        "area_basal_m2": round(basal, 4), "area_basal_m2_ha": round(basal / data.area_ha, 4),
        "volumen_m3": round(volumen, 4), "volumen_m3_ha": round(volumen / data.area_ha, 4),
        "factor_forma_usado": data.factor_forma,
        "especies": dict(counts), "riqueza_especies": len(counts),
        "shannon": round(shannon, 4), "simpson": round(simpson, 4),
        "nota": "Volumen estimado con factor de forma configurable; no es volumen oficial sin ecuación alométrica validada para la especie y sitio.",
    }

INEGI_USV = ("https://lcidsig.inegi.org.mx/server/rest/services/Hosted/"
             "cdv_usuev250sVII_cnal/FeatureServer/0/query")

@app.post("/api/inegi/usv")
def inegi_usv(payload: dict):
    """Uso de suelo y vegetación serie VII (INEGI) recortado al predio, en vector."""
    import urllib.parse, urllib.request, json as _json
    geom = features(payload["geojson"])[0]["geometry"]
    poly = shape(geom)
    minx, miny, maxx, maxy = poly.bounds
    q = urllib.parse.urlencode({
        "where": "1=1", "geometry": f"{minx},{miny},{maxx},{maxy}",
        "geometryType": "esriGeometryEnvelope", "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "clave,descripcio", "f": "geojson"})
    with urllib.request.urlopen(f"{INEGI_USV}?{q}", timeout=60) as r:
        data = _json.load(r)
    zone = int((poly.centroid.x + 180) // 6) + 1
    epsg = (32600 if poly.centroid.y >= 0 else 32700) + zone
    to_utm = Transformer.from_crs(4326, epsg, always_xy=True).transform
    predio_utm = shp_transform(to_utm, poly)
    clases, recorte = {}, []
    for f in data.get("features", []):
        inter = shape(f["geometry"]).intersection(poly)
        if inter.is_empty:
            continue
        ha = shp_transform(to_utm, inter).area / 10000
        if ha <= 0:
            continue
        nombre = f["properties"].get("descripcio", "Sin descripción")
        clases[nombre] = round(clases.get(nombre, 0) + ha, 4)
        recorte.append({"type": "Feature", "geometry": mapping(inter),
                        "properties": {"clave": f["properties"].get("clave"),
                                       "descripcio": nombre, "area_ha": round(ha, 4)}})
    return {"fuente": "INEGI, Uso del suelo y vegetación serie VII, escala 1:250 000 (vector)",
            "area_predio_ha": round(predio_utm.area / 10000, 4),
            "superficies_ha": dict(sorted(clases.items(), key=lambda kv: -kv[1])),
            "geojson": {"type": "FeatureCollection", "features": recorte},
            "nota": "Escala 1:250 000: válido para microlocalización y caracterización, no para linderos."}

@app.post("/api/legal/cuadro")
def legal_cuadro(payload: dict):
    """Cuadro de construcción desde vértices levantados (GPS/estación total).

    La superficie legal sale del polígono levantado en campo, nunca de
    cartografía 1:250 000. Este cálculo no sustituye el levantamiento ni
    la firma de un profesional responsable.
    """
    import math
    geom = features(payload["geojson"])[0]["geometry"]
    ring = list(shape(geom).exterior.coords)
    if ring[0] == ring[-1]:
        ring = ring[:-1]
    zone = int((ring[0][0] + 180) // 6) + 1
    epsg = (32600 if ring[0][1] >= 0 else 32700) + zone
    tr = Transformer.from_crs(4326, epsg, always_xy=True)
    pts = [tr.transform(x, y) for x, y in ring]
    lados, area2 = [], 0.0
    for i, (x1, y1) in enumerate(pts):
        x2, y2 = pts[(i + 1) % len(pts)]
        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy)
        az = (math.degrees(math.atan2(dx, dy)) + 360) % 360
        if az <= 90: rumbo = f"N {az:.2f}° E"
        elif az <= 180: rumbo = f"S {180-az:.2f}° E"
        elif az <= 270: rumbo = f"S {az-180:.2f}° W"
        else: rumbo = f"N {360-az:.2f}° W"
        lados.append({"lado": f"{i+1}-{(i+1)%len(pts)+1}", "rumbo": rumbo,
                      "azimut": round(az, 4), "distancia_m": round(dist, 3),
                      "x_utm": round(x1, 3), "y_utm": round(y1, 3)})
        area2 += x1 * y2 - x2 * y1
    return {"crs": f"EPSG:{epsg}", "vertices": len(pts),
            "superficie_m2": round(abs(area2) / 2, 2),
            "superficie_ha": round(abs(area2) / 20000, 4),
            "perimetro_m": round(sum(l["distancia_m"] for l in lados), 3),
            "cuadro_construccion": lados,
            "advertencia": "Superficie calculada del polígono levantado. Para validez legal se requiere levantamiento en campo (GPS de precisión/estación total), verificación de colindancias y firma de profesional responsable. Nunca uses cartografía 1:250 000 para linderos."}

@app.post("/api/ficha")
def ficha(payload: dict):
    """Ficha de caracterización automática del predio."""
    usv = inegi_usv(payload)
    cuadro = legal_cuadro(payload)
    total = usv["area_predio_ha"] or 1
    tabla = [{"clase": k, "superficie_ha": v,
              "porcentaje": round(v / total * 100, 2)}
             for k, v in usv["superficies_ha"].items()]
    return {
        "superficie_total_ha": usv["area_predio_ha"],
        "perimetro_m": cuadro["perimetro_m"], "crs": cuadro["crs"],
        "superficie_por_clase": tabla,
        "clase_dominante": tabla[0] if tabla else None,
        "distribucion_espacial": f"{len(usv['geojson']['features'])} polígonos de clase dentro del predio",
        "mapa_tematico_geojson": usv["geojson"],
        "capas_utilizadas": [
            {"capa": "Uso del suelo y vegetación serie VII (vector)",
             "fuente": "INEGI FeatureServer lcidsig.inegi.org.mx",
             "accion": "buscada y descargada automáticamente, recortada al predio",
             "escala": "1:250 000"},
            {"capa": "Base cartográfica", "fuente": "OpenStreetMap",
             "accion": "descargada automáticamente como teselas", "escala": "variable"},
            {"capa": "Polígono del predio", "fuente": "archivo del usuario",
             "accion": "cargado por el usuario", "escala": "levantamiento"}],
        "observaciones": [
            "La caracterización usa cartografía INEGI 1:250 000: válida para microlocalización y descripción general.",
            "No determina linderos ni superficies legales; la superficie total sale del polígono del usuario.",
            "Clases menores a la unidad mínima cartografiable pueden no aparecer.",
            usv["nota"]],
        "tabla_csv": "clase,superficie_ha,porcentaje\n" + "\n".join(
            f'"{t["clase"]}",{t["superficie_ha"]},{t["porcentaje"]}' for t in tabla)}

@app.get("/api/qgis/status")
def qgis_status_endpoint():
    from backend.qgis.engine import qgis_status
    return qgis_status()

app.mount("/", StaticFiles(directory="apps/web", html=True), name="web")
