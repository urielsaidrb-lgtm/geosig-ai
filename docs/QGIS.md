# GeoSIG AI sobre el ecosistema QGIS

GeoSIG AI no reconstruye lo que QGIS ya resolvió. QGIS es el motor geoespacial; GeoSIG AI aporta la inteligencia artificial, la automatización en lenguaje natural, la interfaz y los módulos forestales especializados.

## Cómo se aprovecha QGIS
1. **Motor cartográfico**: composiciones profesionales (marco, cuadrícula, escala, norte, leyenda, atlas) y exportación PDF/PNG/SVG con el motor de QGIS.
2. **PyQGIS**: automatización de procesos SIG desde Python; el backend de GeoSIG AI invoca algoritmos registrados y validados, nunca código libre generado sin control.
3. **Processing**: caja de herramientas vectorial y raster (buffer, intersección, recorte, pendientes, curvas de nivel, hidrología) mediante `processing.run(...)`.
4. **QGIS Server**: publicación de proyectos como servicios WMS/WFS para el visor web y terceros.
5. **Complementos**: herramientas propias de GeoSIG (forestal, biodiversidad, restauración) como plugin de QGIS cuando convenga trabajar en escritorio.
6. **Atlas y reportes**: generación automatizada de series de mapas e informes por predio, rodal o cuenca.

## Arquitectura
```
Usuario (lenguaje natural)
  → GeoSIG AI: interpreta, planifica, valida parámetros, explica
  → Orquestador: elige algoritmos registrados
  → QGIS / PyQGIS / Processing / QGIS Server: ejecuta el cálculo real
  → GeoSIG AI: controla calidad, documenta fuentes y entrega mapa e informe
```

## Licencia (obligatorio)
QGIS se distribuye bajo GPL-2.0 o posterior. GeoSIG AI lo utiliza como motor externo (procesos y servicios separados, APIs públicas de PyQGIS/Processing) y no copia su código fuente en este repositorio. Si en el futuro se incorpora o modifica código de QGIS, o se distribuye un derivado, se cumplirán las obligaciones de la GPL: conservar avisos de copyright y licencia, ofrecer el código fuente correspondiente y licenciar el derivado bajo GPL. Antes de cualquier distribución comercial se revisará la compatibilidad de licencias de cada componente.

## Estado real
- `GET /api/qgis/status` detecta si PyQGIS está disponible en el servidor y lista algoritmos de Processing cuando lo está.
- `infrastructure/docker-compose.yml` levanta QGIS Server junto al backend.
- En GitHub Pages no corre QGIS: la versión pública usa cálculo en el navegador; el motor QGIS vive en el despliegue con servidor.
