"""Puente GeoSIG AI -> QGIS (PyQGIS/Processing).

QGIS se usa como motor externo bajo GPL-2.0 o posterior; este módulo no
contiene código de QGIS, solo invoca sus APIs públicas cuando están
instaladas en el servidor.
"""
def qgis_status():
    try:
        from qgis.core import Qgis, QgsApplication
    except Exception:
        return {"available": False,
                "message": "PyQGIS no está instalado en este servidor. "
                           "Despliega con infrastructure/docker-compose.yml para activar el motor QGIS."}
    app = QgsApplication([], False)
    app.initQgis()
    try:
        from processing.core.Processing import Processing
        Processing.initialize()
        from qgis.core import QgsApplication as QA
        algorithms = [a.id() for a in QA.processingRegistry().algorithms()]
    except Exception:
        algorithms = []
    return {"available": True, "version": Qgis.QGIS_VERSION,
            "algorithms": len(algorithms), "sample": algorithms[:20]}
