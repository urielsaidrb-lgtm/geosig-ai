import sys; sys.path.insert(0, ".")
from fastapi.testclient import TestClient
from backend.api.main import app
c = TestClient(app)
GJ = {"type":"FeatureCollection","features":[{"type":"Feature","properties":{"nombre":"Predio"},
 "geometry":{"type":"Polygon","coordinates":[[[-107.08,26.82],[-107.07,26.82],[-107.07,26.83],[-107.08,26.83],[-107.08,26.82]]]}}]}
def test_health(): assert c.get("/health").json()["status"] == "ok"
def test_analyze():
    r = c.post("/api/analyze", json={"geojson": GJ, "instruction": "mapa de microlocalización con UTM, escala, norte y leyenda"}).json()
    assert r["area_ha"] > 90 and r["valid"] and r["plan"]["utm"] and r["centroid"]["utm_crs"]

def test_buffer():
    r = c.post("/api/spatial", json={"operation": "buffer", "geojson": GJ, "distance_m": 100}).json()
    assert r["area_ha"] > 110 and r["geojson"]["features"]

def test_forest():
    trees = [{"especie": "Pinus", "dn_cm": 30, "altura_m": 20}] * 10 + \
            [{"especie": "Quercus", "dn_cm": 20, "altura_m": 12}] * 10
    r = c.post("/api/forest", json={"trees": trees, "area_ha": 1}).json()
    assert r["arboles"] == 20 and r["area_basal_m2_ha"] > 0 and r["riqueza_especies"] == 2
    assert 0 < r["shannon"] < 1 and 0 < r["simpson"] < 1

def test_qgis_status():
    r = c.get("/api/qgis/status").json()
    assert "available" in r

def test_upload_shapefile_zip():
    import io, zipfile, shapefile
    shp, shx, dbf = io.BytesIO(), io.BytesIO(), io.BytesIO()
    w = shapefile.Writer(shp=shp, shx=shx, dbf=dbf)
    w.field("nombre", "C"); w.poly([[[-107.08,26.82],[-107.07,26.82],[-107.07,26.83],[-107.08,26.82]]])
    w.record("Predio"); w.close()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("predio.shp", shp.getvalue()); z.writestr("predio.shx", shx.getvalue())
        z.writestr("predio.dbf", dbf.getvalue())
    r = c.post("/api/upload", files={"file": ("predio.zip", buf.getvalue(), "application/zip")}).json()
    assert r["geojson"]["features"][0]["properties"]["nombre"] == "Predio"
