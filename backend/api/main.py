import json, re, csv, io
from fastapi import FastAPI, UploadFile, File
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
    raw = (await file.read()).decode("utf-8", errors="ignore")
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
    return {"error": "Formato no soportado en Fase 1. Usa GeoJSON, KML o CSV con lon/lat. SHP/GPKG/GeoTIFF: Fase 2."}

app.mount("/", StaticFiles(directory="apps/web", html=True), name="web")
