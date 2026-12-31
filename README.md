# GeoSIG AI

Plataforma inteligente de sistemas de información geográfica para automatizar mapas y análisis espacial, con especialización forestal.

## Estado real (Fase 1, funcional)
- Interfaz web responsive (MapLibre GL + OpenStreetMap).
- Importación real de GeoJSON, KML y CSV con columnas lon/lat.
- Asistente de instrucciones: interpreta tipo de mapa (macro/micro), UTM, escala, norte, leyenda y papel.
- Cálculos geoespaciales reales con Shapely + PROJ: superficie (ha), perímetro, centroide, conversión a UTM, validación geométrica.
- Vista previa cartográfica con norte, leyenda, escala de referencia, fuentes y CRS.
- Exportación PNG, PDF (impresión) y GeoJSON.
- Análisis espacial real: buffer, intersección, unión, diferencia, recorte y disolución (`POST /api/spatial`).
- Inventario forestal real: densidad, área basal, volumen con factor de forma configurable, riqueza, Shannon y Simpson (`POST /api/forest`).
- Lista maestra y estado por fases en `docs/FUNCIONES.md`.

## Aún no implementado (no simulado)
- Fase 2: SHP, GeoPackage, GeoTIFF, topografía, hidrología, NDVI/NDMI/EVI, INEGI/Copernicus/USGS.
- Fase 3: inventarios, rodales, área basal, volumen, biomasa y carbono.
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
