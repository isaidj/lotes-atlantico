"""Pipeline de datos y recolectores multi-fuente para Lotes Atlántico.

Módulos principales:
- ``portal_urls``: Generador de URLs de búsqueda para los 5 principales portales
  inmobiliarios de Colombia filtradas por municipio del Atlántico, precio y área.
- ``normalize``: Normalización de esquemas, detección de alertas rojas jurídicas,
  validación geográfica del Atlántico, puntaje de oportunidad (0-100),
  deduplicación e importación/exportación CSV <-> JSON.
- ``collect_listings``: Interfaz de línea de comandos (CLI) para generar enlaces,
  recolectar metadatos públicos de forma respetuosa, importar CSV y generar reportes.
"""

from scraper.normalize import (
    ATLANTICO_BBOX,
    compute_opportunity_score,
    compute_precio_m2,
    deduplicate_listings,
    detect_legal_red_flags,
    export_listings_to_csv,
    import_listings_from_csv,
    is_within_atlantico,
    normalize_listing,
)
from scraper.portal_urls import (
    PORTALS,
    PortalSearchURL,
    build_all_portal_urls,
    build_portal_url,
    list_municipios,
    list_portals,
    resolve_municipio,
)

__version__ = "1.0.0"

__all__ = [
    "ATLANTICO_BBOX",
    "PORTALS",
    "PortalSearchURL",
    "build_all_portal_urls",
    "build_portal_url",
    "compute_opportunity_score",
    "compute_precio_m2",
    "deduplicate_listings",
    "detect_legal_red_flags",
    "export_listings_to_csv",
    "import_listings_from_csv",
    "is_within_atlantico",
    "list_municipios",
    "list_portals",
    "normalize_listing",
    "resolve_municipio",
]
