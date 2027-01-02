"""Importación y análisis ráster/vectorial real de GeoSIG AI.

GeoPackage se lee con GeoPandas/pyogrio (GDAL) y GeoTIFF con Rasterio
(GDAL). NDVI y pendiente/aspecto se calculan con NumPy sobre los píxeles
del archivo cargado; no se inventan datos ni se descargan escenas.
"""
import io
import json
import math
import os
import tempfile

import numpy as np

MAX_BYTES = 50 * 1024 * 1024


def _num(value):
    value = float(value)
    return round(value, 6) if math.isfinite(value) else None


def _stats(values):
    """Estadísticas de un arreglo 1D ya filtrado a píxeles válidos."""
    if values.size == 0:
        return {"pixeles_validos": 0}
    return {
        "pixeles_validos": int(values.size),
        "min": _num(np.min(values)),
        "max": _num(np.max(values)),
        "media": _num(np.mean(values)),
        "mediana": _num(np.median(values)),
        "desviacion_estandar": _num(np.std(values)),
    }


def _check_size(content):
    if len(content) > MAX_BYTES:
        return {"error": "Archivo mayor a 50 MB. Recorta el ráster/vectorial "
                          "al área de estudio antes de cargarlo al backend."}
    return None


def read_geopackage(content):
    """Lee la primera capa vectorial de un GeoPackage y lista todas.

    Devuelve GeoJSON en EPSG:4326 (reproyectado con GeoPandas si la capa
    trae CRS). Si la capa no declara CRS no se inventa: se entregan las
    coordenadas tal cual y se advierte.
    """
    err = _check_size(content)
    if err:
        return err
    import geopandas as gpd
    import pyogrio

    tmp = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".gpkg", delete=False) as f:
            f.write(content)
            tmp = f.name
        layers = pyogrio.list_layers(tmp)
        if len(layers) == 0:
            return {"error": "El GeoPackage no contiene capas."}
        capas = []
        first = None
        for name, geom_type in layers:
            info = pyogrio.read_info(tmp, layer=name)
            capas.append({
                "nombre": str(name),
                "geometria": str(geom_type) if geom_type else None,
                "entidades": int(info.get("features") or 0),
                "crs": str(info["crs"]) if info.get("crs") else None,
            })
            if first is None:
                first = str(name)
        gdf = gpd.read_file(tmp, layer=first)
    except Exception as exc:  # GDAL/pyogrio: archivo corrupto o no GPKG
        return {"error": f"No se pudo leer el GeoPackage: {exc}"}
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)

    crs_origen = str(gdf.crs) if gdf.crs is not None else None
    nota = None
    if gdf.crs is not None:
        gdf = gdf.to_crs("EPSG:4326")
    else:
        nota = ("La capa no declara CRS: las coordenadas se entregan tal cual, "
                "sin asumir EPSG:4326. Verifica el sistema de referencia "
                "antes de cualquier uso oficial.")
    if len(capas) > 1:
        extra = (f"El GeoPackage trae {len(capas)} capas; se cargó la primera "
                 f"('{first}'). Las demás quedan listadas en 'capas'.")
        nota = f"{nota} {extra}" if nota else extra
    geojson = json.loads(gdf.to_json())
    return {
        "formato": "GeoPackage",
        "capas": capas,
        "capa_usada": first,
        "crs_origen": crs_origen,
        "geojson": geojson,
        "nota": nota or "GeoPackage leído con GeoPandas/GDAL y reproyectado a EPSG:4326.",
    }


def _open_raster(content):
    import rasterio
    from rasterio.io import MemoryFile
    mem = MemoryFile(content)
    return mem, mem.open()


def _band_stats(ds):
    stats = []
    for i in range(1, ds.count + 1):
        arr = ds.read(i, masked=True)
        valid = np.ma.compressed(arr).astype("float64")
        valid = valid[np.isfinite(valid)]
        entry = {"banda": i, "tipo_dato": ds.dtypes[i - 1],
                 "nodata": _num(ds.nodata) if ds.nodata is not None else None}
        entry.update(_stats(valid))
        entry["cobertura_valida_pct"] = _num(
            100.0 * valid.size / (ds.width * ds.height)) if ds.width and ds.height else None
        stats.append(entry)
    return stats


def read_geotiff_metadata(content):
    err = _check_size(content)
    if err:
        return err
    try:
        mem, ds = _open_raster(content)
        with mem, ds:
            return {
                "formato": "GeoTIFF",
                "bandas": ds.count,
                "ancho_px": ds.width,
                "alto_px": ds.height,
                "crs": str(ds.crs) if ds.crs else None,
                "bounds": [_num(v) for v in ds.bounds],
                "resolucion": [_num(abs(ds.transform.a)), _num(abs(ds.transform.e))],
                "estadisticas_por_banda": _band_stats(ds),
                "nota": ("Metadatos y estadísticas reales del archivo (Rasterio/GDAL). "
                         "Para NDVI usa POST /api/raster/ndvi indicando banda roja e "
                         "infrarroja cercana; para pendiente/aspecto, "
                         "POST /api/raster/terrain con un DEM de una banda."),
            }
    except Exception as exc:
        return {"error": f"No se pudo leer el GeoTIFF: {exc}"}


def _pixel_area_ha(ds):
    """Área de píxel en ha solo si el CRS es proyectado (unidades métricas)."""
    if ds.crs is None or not ds.crs.is_projected:
        return None
    # Determinante del transform: válido también con rotación.
    det = abs(ds.transform.a * ds.transform.e - ds.transform.b * ds.transform.d)
    return det / 10000.0


def compute_ndvi(content, red_band=1, nir_band=2):
    err = _check_size(content)
    if err:
        return err
    try:
        mem, ds = _open_raster(content)
        with mem, ds:
            if not (1 <= red_band <= ds.count and 1 <= nir_band <= ds.count):
                return {"error": f"El GeoTIFF tiene {ds.count} banda(s); "
                                  f"roja={red_band} e infrarroja={nir_band} deben estar entre 1 y {ds.count}."}
            if red_band == nir_band:
                return {"error": "La banda roja y la infrarroja cercana no pueden ser la misma."}
            red = ds.read(red_band, masked=True).astype("float64")
            nir = ds.read(nir_band, masked=True).astype("float64")
            denom = nir + red
            valid_mask = (~np.ma.getmaskarray(red)) & (~np.ma.getmaskarray(nir)) \
                & (denom.data != 0) & np.isfinite(red.data) & np.isfinite(nir.data)
            ndvi = np.full(red.shape, np.nan)
            ndvi[valid_mask] = ((nir.data - red.data) / denom.data)[valid_mask]
            values = ndvi[np.isfinite(ndvi)]
            if values.size == 0:
                return {"error": "Sin píxeles válidos: revisa nodata y que roja+infrarroja no sea cero."}
            area_px_ha = _pixel_area_ha(ds)
            clases_def = [("sin vegetacion o agua (<0)", values < 0),
                          ("suelo / vegetacion escasa (0 a 0.2)", (values >= 0) & (values < 0.2)),
                          ("vegetacion moderada (0.2 a 0.5)", (values >= 0.2) & (values < 0.5)),
                          ("vegetacion densa (>=0.5)", values >= 0.5)]
            clases = []
            for nombre, mask in clases_def:
                n = int(mask.sum())
                entry = {"clase": nombre, "pixeles": n,
                         "porcentaje": _num(100.0 * n / values.size)}
                if area_px_ha is not None:
                    entry["superficie_ha"] = _num(n * area_px_ha)
                clases.append(entry)
            result = {
                "indice": "NDVI = (NIR - Rojo) / (NIR + Rojo)",
                "banda_roja": red_band, "banda_infrarroja_cercana": nir_band,
                "crs": str(ds.crs) if ds.crs else None,
                "resolucion": [_num(abs(ds.transform.a)), _num(abs(ds.transform.e))],
                "estadisticas": _stats(values),
                "cobertura_valida_pct": _num(100.0 * values.size / (ds.width * ds.height)),
                "clases": clases,
                "limites": [
                    "NDVI calculado sobre los valores tal cual vienen en el GeoTIFF: "
                    "sin corrección atmosférica ni calibración a reflectancia, los "
                    "valores no son comparables entre fechas/sensores.",
                    "Las clases son rangos orientativos, no una clasificación de "
                    "cobertura validada en campo.",
                ],
            }
            if area_px_ha is None:
                result["limites"].append(
                    "Sin CRS proyectado no se reportan hectáreas por clase (solo "
                    "porcentajes); reproyecta el ráster a UTM para superficies.")
            return result
    except Exception as exc:
        return {"error": f"No se pudo calcular NDVI: {exc}"}


def compute_terrain(content, band=1, z_factor=1.0):
    err = _check_size(content)
    if err:
        return err
    if z_factor <= 0:
        return {"error": "z_factor debe ser mayor a cero."}
    try:
        mem, ds = _open_raster(content)
        with mem, ds:
            if not (1 <= band <= ds.count):
                return {"error": f"El GeoTIFF tiene {ds.count} banda(s); banda={band} fuera de rango."}
            if ds.crs is None:
                return {"error": "El DEM no declara CRS: sin sistema de referencia no se "
                                  "puede saber el tamaño real del píxel. Asigna el CRS "
                                  "(p. ej. en QGIS) y vuelve a cargar."}
            dem = ds.read(band, masked=True).astype("float64")
            if dem.shape[0] < 2 or dem.shape[1] < 2:
                return {"error": "El DEM es demasiado pequeño (mínimo 2x2 píxeles)."}
            limites = []
            if ds.crs.is_projected:
                dx, dy = abs(ds.transform.a), abs(ds.transform.e)
                area_px_ha = _pixel_area_ha(ds)
            else:
                # CRS geográfico: convertir grados a metros en la latitud central.
                lat_c = math.radians((ds.bounds.top + ds.bounds.bottom) / 2)
                dx = abs(ds.transform.a) * 111320.0 * math.cos(lat_c)
                dy = abs(ds.transform.e) * 110540.0
                area_px_ha = dx * dy / 10000.0
                limites.append(
                    "DEM en CRS geográfico: el tamaño de píxel se convirtió a metros "
                    "en la latitud central, así que pendiente y superficies son "
                    "aproximadas. Para trabajo técnico reproyecta el DEM a UTM.")
            if dx == 0 or dy == 0:
                return {"error": "Resolución del DEM en cero: transform inválido."}
            z = np.ma.filled(dem, np.nan) * z_factor
            # Gradiente de Horn vía np.gradient (diferencias centrales).
            dz_dy, dz_dx = np.gradient(z, dy, dx)
            # y crece hacia el sur en el ráster; dz/dnorte = -dz_dy.
            slope = np.degrees(np.arctan(np.hypot(dz_dx, dz_dy)))
            # Azimut de la ladera (hacia donde baja): atan2(este, norte)
            # con este=-dz/dx y norte=+dz/dy_filas.
            aspect = (np.degrees(np.arctan2(-dz_dx, dz_dy)) + 360) % 360
            valid = np.isfinite(slope) & np.isfinite(z)
            if not valid.any():
                return {"error": "Sin píxeles válidos en el DEM (revisa nodata)."}
            slope_v, aspect_v, z_v = slope[valid], aspect[valid], z[valid]
            clases_def = [("0 a 5 grados (plano a suave)", slope_v < 5),
                          ("5 a 15 grados", (slope_v >= 5) & (slope_v < 15)),
                          ("15 a 30 grados", (slope_v >= 15) & (slope_v < 30)),
                          ("30 a 45 grados", (slope_v >= 30) & (slope_v < 45)),
                          ("45 grados o mas", slope_v >= 45)]
            clases = []
            for nombre, mask in clases_def:
                n = int(mask.sum())
                clases.append({"clase": nombre, "pixeles": n,
                               "porcentaje": _num(100.0 * n / slope_v.size),
                               "superficie_ha": _num(n * area_px_ha)})
            cardinales = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"]
            plano = slope_v < 0.5
            orientacion = {"plano (<0.5 grados)": _num(100.0 * plano.sum() / slope_v.size)}
            for i, nombre in enumerate(cardinales):
                lo, hi = i * 45 - 22.5, i * 45 + 22.5
                mask = (~plano) & (((aspect_v - lo) % 360) < 45)
                orientacion[nombre] = _num(100.0 * mask.sum() / slope_v.size)
            dominante = max((k for k in orientacion if not k.startswith("plano")),
                            key=lambda k: orientacion[k] or 0)
            limites += [
                "Pendiente/aspecto por gradiente sobre el DEM cargado: la precisión "
                "depende de la resolución y calidad del DEM (un DEM de 30 m suaviza "
                "laderas y barrancas).",
                "z_factor convierte unidades verticales a metros (1 si el DEM ya "
                "está en metros); un z_factor equivocado escala todas las pendientes.",
                "Esto no genera curvas de nivel, sombreado ni hidrología: solo "
                "estadísticas de pendiente, aspecto y elevación.",
            ]
            return {
                "crs": str(ds.crs), "banda": band, "z_factor": z_factor,
                "resolucion_m": [_num(dx), _num(dy)],
                "elevacion": _stats(z_v),
                "pendiente_grados": _stats(slope_v),
                "clases_pendiente": clases,
                "orientacion_pct": orientacion,
                "orientacion_dominante": dominante,
                "cobertura_valida_pct": _num(100.0 * slope_v.size / slope.size),
                "limites": limites,
            }
    except Exception as exc:
        return {"error": f"No se pudo calcular pendiente/aspecto: {exc}"}
