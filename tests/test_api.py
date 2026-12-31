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
