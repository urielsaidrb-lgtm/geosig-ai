# GeoSIG AI

Plataforma inteligente de sistemas de información geográfica para automatizar mapas y análisis espacial, con especialización forestal.

## Estado real (Fase 1, funcional)
- Interfaz web responsive (MapLibre GL + OpenStreetMap).
- Versión pública en GitHub Pages: https://urielsaidrb-lgtm.github.io/geosig-ai/ (cálculos en el navegador con Turf.js).
- Búsqueda de lugar por nombre con área de estudio de 1 km y ficha de caracterización automática con el vector oficial INEGI de uso de suelo y vegetación serie VII recortado, composición cartográfica tipo QGIS y paquete descargable (GeoJSON + CSV + PNG + fuentes).
- Localidades rurales verificadas cuando el geocodificador no conoce el nombre oficial (ej. Las Yerbitas, Guadalupe y Calvo: 26.07834, -106.77998, a 18.6 km al este de la cabecera); la fuente se declara en pantalla.
- Importación real de Shapefile en ZIP, GeoJSON, KML y CSV con columnas lon/lat.
- Backend con GeoPandas 1.2.1 + Rasterio 1.5.2 (GDAL): importación real de GeoPackage (lista capas, carga la primera y la reproyecta a EPSG:4326; sin CRS declarado lo advierte, no lo inventa) y de GeoTIFF (bandas, CRS, bounds, resolución y estadísticas por banda) vía `POST /api/upload`, hasta 50 MB.
- NDVI real desde bandas roja e infrarroja cercana de un GeoTIFF (`POST /api/raster/ndvi`): estadísticas, cobertura válida y clases con hectáreas solo si el CRS es proyectado. Sin corrección atmosférica ni calibración a reflectancia: no comparable entre fechas/sensores.
- Pendiente y aspecto reales desde un DEM GeoTIFF (`POST /api/raster/terrain`): estadísticas de elevación/pendiente, clases de pendiente en ha y orientación dominante. DEM en CRS geográfico se calcula aproximado y se declara; DEM sin CRS se rechaza.
- Asistente de instrucciones: interpreta tipo de mapa (macro/micro), UTM, escala, norte, leyenda y papel.
- Cálculos geoespaciales reales con Shapely + PROJ: superficie (ha), perímetro, centroide, conversión a UTM, validación geométrica.
- Vista previa cartográfica con norte, leyenda, escala de referencia, fuentes y CRS.
- Exportación PNG, PDF (impresión) y GeoJSON.
- Análisis espacial real: buffer, intersección, unión, diferencia, recorte y disolución (`POST /api/spatial`).
- Inventario forestal real: densidad, área basal, volumen con factor de forma configurable, riqueza, Shannon y Simpson (`POST /api/forest`).
- Lista maestra y estado por fases en `docs/FUNCIONES.md`.

## Aún no implementado (no simulado)
- Fase 2 restante: curvas de nivel, sombreado, hidrología, NDMI/EVI/SAVI, clasificación, detección de cambios, descarga automática Sentinel/Landsat (Copernicus/USGS). GeoPackage, GeoTIFF, NDVI y pendiente/aspecto ya funcionan en el backend, pero aún no están en la versión pública de GitHub Pages (el navegador no corre GeoPandas/Rasterio; falta desplegar el backend en un servidor).
- Fase 3: rodales, biomasa y carbono. (Inventario rápido, área basal y volumen estimado ya funcionan.)
- Fase 4: escritorio Tauri, Android, offline y sincronización.
- PostgreSQL/PostGIS, Redis/Celery y Docker: estructura preparada, sin desplegar.

## Ejecutar
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn backend.api.main:app --reload --port 8000
```
Abre http://localhost:8000

## Pruebas
```bash
.venv/bin/python -m pytest tests -q
```

## Precisión
No se inventan coordenadas ni mediciones. La superficie se calcula proyectando a la zona UTM del centroide. Los datos cargados se asumen en EPSG:4326; verifica el CRS de origen antes de uso oficial.
