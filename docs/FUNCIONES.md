# GeoSIG AI — Lista maestra y estado

Principio: la IA interpreta, planifica, coordina y explica. Los cálculos se ejecutan con algoritmos verificables. Nunca inventar coordenadas, superficies, especies, resultados ni fuentes.

## Ya funcional
- Instrucciones en lenguaje natural (tipo de mapa, UTM, escala, norte, leyenda, papel).
- Importación Shapefile (ZIP con .shp/.shx/.dbf/.prj), GeoJSON, KML, CSV lon/lat; visor MapLibre + OpenStreetMap.
- Capas oficiales INEGI por WMS (gaia.inegi.org.mx): uso de suelo y vegetación serie VII, suelos, curvas de nivel, límites municipales, red nacional de caminos y localidades rurales. Además, el vector oficial de uso de suelo y vegetación serie VII se consulta por FeatureServer del INEGI, se recorta al predio y se calculan superficies por clase en hectáreas (backend `/api/inegi/usv` y botón en la web).
- Superficie, perímetro, centroide, UTM, validación geométrica (Shapely + PROJ).
- Análisis espacial: buffer, intersección, unión, diferencia, recorte, disolución.
- Inventario forestal: densidad, área basal, volumen con factor de forma configurable, riqueza, Shannon y Simpson.
- Vista previa cartográfica y exportación PNG, PDF y GeoJSON.
- Backend GeoPandas/Rasterio (GDAL): importación GeoPackage (capas listadas, primera reproyectada a EPSG:4326) y GeoTIFF (metadatos y estadísticas por banda); NDVI desde bandas roja/NIR con estadísticas y clases (ha solo con CRS proyectado, sin corrección atmosférica); pendiente/aspecto desde DEM con clases y orientación dominante (CRS geográfico = aproximado declarado; sin CRS se rechaza). Solo backend: no corre en GitHub Pages hasta desplegar servidor.

## Fase 2 — Análisis y teledetección
KMZ, Excel; curvas de nivel, sombreado; hidrología (cuencas, flujo, drenaje); descarga Sentinel/Landsat, NDMI, EVI, SAVI, clasificación y detección de cambios; (GeoPackage, GeoTIFF, NDVI y pendiente/aspecto ya funcionan en backend, ver arriba); fuentes INEGI, CONABIO, CONAFOR, CONANP, CONAGUA, Copernicus, USGS, NASA, Planetary Computer, GBIF, WMS/WFS, registrando procedencia, fecha, resolución y licencia.

## Fase 3 — Forestal, biodiversidad y restauración
Rodales, sitios, parcelas, árboles individuales, DN, alturas, existencias, estructura, regeneración, sanidad; flora/fauna, hábitat, corredores, fragmentación; diagnóstico de degradación, reforestación, supervivencia y monitoreo; informes técnicos Word/PDF/Excel.

## Fase 4 — Campo, colaboración y plataformas
GeoSIG Field offline con GPS, fotos georreferenciadas y sincronización; usuarios, roles y permisos; gemelo digital del territorio; simulación de escenarios; escritorio Tauri, Android Capacitor, Docker, PostGIS, Redis/Celery.

## Futuro
Drones y fotogrametría, detección de árboles, digitalización de planos, sensores, alertas, API pública y extensiones.

La lista completa de 22 secciones enviada por Uriel el 2026-12-31 es la visión del producto; este documento registra su estado real por fases para no presentar como funcional lo que aún no existe.
