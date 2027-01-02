import io
import sys

sys.path.insert(0, ".")
import geopandas as gpd
import numpy as np
import rasterio
from fastapi.testclient import TestClient
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from shapely.geometry import Polygon

from backend.api.main import app

c = TestClient(app)


def make_gpkg(tmp_path):
    poly = Polygon([(500000, 2900000), (501000, 2900000),
                    (501000, 2901000), (500000, 2901000)])
    gdf = gpd.GeoDataFrame({"nombre": ["Predio"]}, geometry=[poly], crs="EPSG:32613")
    path = str(tmp_path / "predio.gpkg")
    gdf.to_file(path, layer="predio", driver="GPKG")
    gdf.to_file(path, layer="copia", driver="GPKG")
    return open(path, "rb").read()


def make_tiff(bands, crs="EPSG:32613", res=10, nodata=None, origin=(500000, 2901000)):
    arr = np.array(bands, dtype="float32")
    if arr.ndim == 2:
        arr = arr[None]
    profile = {"driver": "GTiff", "height": arr.shape[1], "width": arr.shape[2],
               "count": arr.shape[0], "dtype": "float32", "crs": crs,
               "transform": from_origin(origin[0], origin[1], res, res), "nodata": nodata}
    with MemoryFile() as mem:
        with mem.open(**profile) as ds:
            ds.write(arr)
        return mem.read()


def test_upload_geopackage(tmp_path):
    r = c.post("/api/upload", files={
        "file": ("predio.gpkg", make_gpkg(tmp_path), "application/octet-stream")}).json()
    assert r["formato"] == "GeoPackage" and r["capa_usada"] == "predio"
    assert {capa["nombre"] for capa in r["capas"]} == {"predio", "copia"}
    assert "32613" in r["crs_origen"]
    coords = r["geojson"]["features"][0]["geometry"]["coordinates"][0]
    # Reproyectado a EPSG:4326: lon/lat de Chihuahua, no metros UTM.
    assert -106 < coords[0][0] < -104 and 25 < coords[0][1] < 28


def test_upload_geotiff_metadata():
    data = make_tiff([[[1, 2], [3, 4]], [[10, 20], [30, 40]]])
    r = c.post("/api/upload", files={
        "file": ("escena.tif", data, "image/tiff")}).json()
    assert r["formato"] == "GeoTIFF" and r["bandas"] == 2
    assert r["ancho_px"] == 2 and "32613" in r["crs"]
    assert r["estadisticas_por_banda"][0]["media"] == 2.5


def test_ndvi_statistics_and_classes():
    red = [[0.1, 0.2], [-9999, 0.5]]
    nir = [[0.5, 0.6], [0.5, 0.5]]
    data = make_tiff([red, nir], nodata=-9999)
    r = c.post("/api/raster/ndvi", files={"file": ("s.tif", data, "image/tiff")},
               data={"red_band": 1, "nir_band": 2}).json()
    # NDVI válido: 0.6667, 0.5, 0.0 (el píxel nodata queda fuera).
    assert r["estadisticas"]["pixeles_validos"] == 3
    assert abs(r["estadisticas"]["media"] - 0.388889) < 1e-5
    assert r["cobertura_valida_pct"] == 75.0
    densa = r["clases"][-1]
    assert densa["pixeles"] == 2
    # Píxel de 10x10 m en UTM = 0.01 ha.
    assert abs(densa["superficie_ha"] - 0.02) < 1e-9
    assert r["limites"]


def test_ndvi_rejects_same_band_and_out_of_range():
    data = make_tiff([[[1, 2], [3, 4]]])
    r = c.post("/api/raster/ndvi", files={"file": ("s.tif", data, "image/tiff")},
               data={"red_band": 1, "nir_band": 1}).json()
    assert "error" in r
    r = c.post("/api/raster/ndvi", files={"file": ("s.tif", data, "image/tiff")},
               data={"red_band": 1, "nir_band": 2}).json()
    assert "error" in r


def test_terrain_plane_slope_and_aspect():
    # Plano que sube 10 m por columna con píxel de 10 m: pendiente 45°,
    # ladera orientada al oeste.
    dem = np.tile(np.arange(4, dtype="float32") * 10, (4, 1))
    r = c.post("/api/raster/terrain", files={
        "file": ("dem.tif", make_tiff(dem), "image/tiff")}).json()
    assert abs(r["pendiente_grados"]["media"] - 45.0) < 0.01
    assert r["orientacion_dominante"] == "O"
    assert abs(r["elevacion"]["max"] - 30.0) < 1e-6
    assert r["clases_pendiente"][-1]["porcentaje"] == 100.0


def test_terrain_geographic_crs_is_approximate_and_declared():
    dem = np.tile(np.arange(4, dtype="float32") * 10, (4, 1))
    # Píxel de 0.0001° ~ 9-11 m: pendiente cercana a 45°, declarada aproximada.
    data = make_tiff(dem, crs="EPSG:4326", res=0.0001, origin=(-107.0, 27.0))
    r = c.post("/api/raster/terrain", files={
        "file": ("dem.tif", data, "image/tiff")}).json()
    assert 40 < r["pendiente_grados"]["media"] < 50
    assert any("aproximad" in limite for limite in r["limites"])


def test_terrain_rejects_missing_crs():
    dem = np.ones((3, 3), dtype="float32")
    data = make_tiff(dem, crs=None)
    r = c.post("/api/raster/terrain", files={
        "file": ("dem.tif", data, "image/tiff")}).json()
    assert "error" in r and "CRS" in r["error"]


def test_upload_rejects_corrupt_geopackage():
    r = c.post("/api/upload", files={
        "file": ("malo.gpkg", b"esto no es un gpkg", "application/octet-stream")}).json()
    assert "error" in r
