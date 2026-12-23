"""Generador programático de URLs de búsqueda multi-fuente para lotes en el Atlántico.

Soporta los 5 principales portales inmobiliarios de Colombia:
- FincaRaíz
- Metrocuadrado
- Mercado Libre Inmuebles
- Properati
- Ciencuadras

Permite filtrar por cualquiera de los 23 municipios del departamento del Atlántico
(o el departamento completo), rango de precio en COP y rango de área en m².
También puede sincronizarse automáticamente con URLs verificadas en
``data/zonas.json`` y ``data/legal_financial.json`` cuando estén disponibles.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


@dataclass(frozen=True)
class MunicipioInfo:
    """Metadatos geográficos y slugs de un municipio del Atlántico."""

    slug: str
    nombre: str
    lat: float
    lng: float
    corredor: str
    aliases: tuple[str, ...] = ()
    portal_slugs: dict[str, str] = field(default_factory=dict)


# Catálogo completo de los 23 municipios del Atlántico + nivel departamental.
MUNICIPIOS_ATLANTICO: dict[str, MunicipioInfo] = {
    "atlantico": MunicipioInfo(
        slug="atlantico",
        nombre="Atlántico",
        lat=10.7964,
        lng=-74.9167,
        corredor="Todo el departamento",
        aliases=("todo", "todos", "todo el atlantico", "departamento", "dpto atlantico"),
    ),
    "barranquilla": MunicipioInfo(
        slug="barranquilla",
        nombre="Barranquilla",
        lat=10.9685,
        lng=-74.7813,
        corredor="Área Metropolitana",
        aliases=("baq", "bquilla", "distrito de barranquilla", "juan mina"),
    ),
    "soledad": MunicipioInfo(
        slug="soledad",
        nombre="Soledad",
        lat=10.9184,
        lng=-74.7646,
        corredor="Área Metropolitana Sur",
    ),
    "malambo": MunicipioInfo(
        slug="malambo",
        nombre="Malambo",
        lat=10.8595,
        lng=-74.7739,
        corredor="Corredor Oriental / Industrial",
    ),
    "puerto-colombia": MunicipioInfo(
        slug="puerto-colombia",
        nombre="Puerto Colombia",
        lat=10.9878,
        lng=-74.9547,
        corredor="Vía al Mar / Corredor Universitario",
        aliases=("puerto", "pto colombia", "salgar", "sabanilla", "pradomar", "corredor universitario"),
    ),
    "galapa": MunicipioInfo(
        slug="galapa",
        nombre="Galapa",
        lat=10.8975,
        lng=-74.8856,
        corredor="Cordialidad / Industrial",
    ),
    "tubara": MunicipioInfo(
        slug="tubara",
        nombre="Tubará",
        lat=10.8756,
        lng=-74.9789,
        corredor="Vía al Mar / Costero",
        aliases=("playa mendoza", "bajo ostion", "guaimaral", "cuatro bocas"),
    ),
    "juan-de-acosta": MunicipioInfo(
        slug="juan-de-acosta",
        nombre="Juan de Acosta",
        lat=10.8289,
        lng=-75.0353,
        corredor="Vía al Mar / Costero",
        aliases=("santa veronica", "salinas del rey", "bocatocino"),
    ),
    "sabanagrande": MunicipioInfo(
        slug="sabanagrande",
        nombre="Sabanagrande",
        lat=10.7911,
        lng=-74.7564,
        corredor="Corredor Oriental",
    ),
    "santo-tomas": MunicipioInfo(
        slug="santo-tomas",
        nombre="Santo Tomás",
        lat=10.7578,
        lng=-74.7544,
        corredor="Corredor Oriental",
    ),
    "palmar-de-varela": MunicipioInfo(
        slug="palmar-de-varela",
        nombre="Palmar de Varela",
        lat=10.7406,
        lng=-74.7544,
        corredor="Corredor Oriental",
    ),
    "baranoa": MunicipioInfo(
        slug="baranoa",
        nombre="Baranoa",
        lat=10.7942,
        lng=-74.9164,
        corredor="Cordialidad / Centro",
    ),
    "polonuevo": MunicipioInfo(
        slug="polonuevo",
        nombre="Polonuevo",
        lat=10.7764,
        lng=-74.8536,
        corredor="Centro del Atlántico",
    ),
    "usiacuri": MunicipioInfo(
        slug="usiacuri",
        nombre="Usiacurí",
        lat=10.7436,
        lng=-74.9767,
        corredor="Centro-Occidente / Turístico",
    ),
    "sabanalarga": MunicipioInfo(
        slug="sabanalarga",
        nombre="Sabanalarga",
        lat=10.6297,
        lng=-74.9206,
        corredor="Cordialidad / Centro-Sur",
    ),
    "piojo": MunicipioInfo(
        slug="piojo",
        nombre="Piojó",
        lat=10.7486,
        lng=-75.1078,
        corredor="Vía al Mar / Occidente",
    ),
    "luruaco": MunicipioInfo(
        slug="luruaco",
        nombre="Luruaco",
        lat=10.6103,
        lng=-75.1419,
        corredor="Cordialidad / Sur-Occidente",
    ),
    "ponedera": MunicipioInfo(
        slug="ponedera",
        nombre="Ponedera",
        lat=10.6428,
        lng=-74.7533,
        corredor="Corredor Oriental",
    ),
    "candelaria": MunicipioInfo(
        slug="candelaria",
        nombre="Candelaria",
        lat=10.4594,
        lng=-74.8806,
        corredor="Sur del Atlántico",
    ),
    "campo-de-la-cruz": MunicipioInfo(
        slug="campo-de-la-cruz",
        nombre="Campo de la Cruz",
        lat=10.3772,
        lng=-74.8825,
        corredor="Sur del Atlántico",
    ),
    "manati": MunicipioInfo(
        slug="manati",
        nombre="Manatí",
        lat=10.4458,
        lng=-74.9589,
        corredor="Sur del Atlántico",
    ),
    "repelon": MunicipioInfo(
        slug="repelon",
        nombre="Repelón",
        lat=10.4956,
        lng=-75.1256,
        corredor="Sur-Occidente / Embalse El Guájaro",
    ),
    "santa-lucia": MunicipioInfo(
        slug="santa-lucia",
        nombre="Santa Lucía",
        lat=10.3242,
        lng=-74.9600,
        corredor="Sur del Atlántico",
    ),
    "suan": MunicipioInfo(
        slug="suan",
        nombre="Suan",
        lat=10.3333,
        lng=-74.8797,
        corredor="Sur del Atlántico",
    ),
}

PORTALS: dict[str, dict[str, str]] = {
    "fincaraiz": {
        "id": "fincaraiz",
        "nombre": "FincaRaíz",
        "base_domain": "https://www.fincaraiz.com.co",
        "fortaleza": "Mayor inventario en Colombia de lotes urbanos, campestres y proyectos de loteo.",
    },
    "metrocuadrado": {
        "id": "metrocuadrado",
        "nombre": "Metrocuadrado",
        "base_domain": "https://www.metrocuadrado.com",
        "fortaleza": "Fuerte en Barranquilla, Puerto Colombia, Soledad y lotes de constructoras/inmobiliarias.",
    },
    "mercadolibre": {
        "id": "mercadolibre",
        "nombre": "Mercado Libre Inmuebles",
        "base_domain": "https://listado.mercadolibre.com.co",
        "fortaleza": "Alta oferta de trato directo con propietarios en municipios costeros y del corredor oriental.",
    },
    "properati": {
        "id": "properati",
        "nombre": "Properati",
        "base_domain": "https://www.properati.com.co",
        "fortaleza": "Comparación ágil por precio/m² y agregación de inmobiliarias locales.",
    },
    "ciencuadras": {
        "id": "ciencuadras",
        "nombre": "Ciencuadras",
        "base_domain": "https://www.ciencuadras.com",
        "fortaleza": "Inmuebles respaldados por inmobiliarias aliadas (ecosistema Bolívar/Davivienda).",
    },
}


@dataclass(frozen=True)
class PortalSearchURL:
    """Enlace generado de búsqueda para un portal inmobiliario."""

    portal_id: str
    portal_name: str
    municipio: str
    url: str
    filters_applied: dict[str, int]
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def slugify(text: str) -> str:
    """Convierte texto con tildes/mayúsculas a un slug ASCII limpio con guiones."""
    normalized = unicodedata.normalize("NFKD", text.strip().lower())
    ascii_only = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_only).strip("-")
    return slug


def resolve_municipio(municipio: str | None) -> MunicipioInfo:
    """Resuelve un nombre, alias o slug de municipio del Atlántico.

    Si ``municipio`` está vacío o es ``None``, retorna el nivel departamental
    (``Atlántico``). Si no coincide con ningún municipio conocido, crea un
    ``MunicipioInfo`` dinámico para permitir búsquedas por sector personalizado.
    """
    if not municipio or not municipio.strip():
        return MUNICIPIOS_ATLANTICO["atlantico"]

    key = slugify(municipio)
    if key in MUNICIPIOS_ATLANTICO:
        return MUNICIPIOS_ATLANTICO[key]

    # Buscar en aliases exactos
    for info in MUNICIPIOS_ATLANTICO.values():
        alias_slugs = {slugify(a) for a in info.aliases}
        if key in alias_slugs or key == slugify(info.nombre):
            return info

    # Búsqueda parcial controlada (ej. "Barranquilla Norte" -> "barranquilla")
    for slug, info in MUNICIPIOS_ATLANTICO.items():
        if slug != "atlantico" and (slug in key or key in slug):
            return info

    return MunicipioInfo(
        slug=key,
        nombre=municipio.strip(),
        lat=10.7964,
        lng=-74.9167,
        corredor="Atlántico",
    )


def list_municipios(include_department: bool = False) -> list[str]:
    """Retorna la lista ordenada de nombres canónicos de municipios del Atlántico."""
    names = [
        info.nombre
        for slug, info in MUNICIPIOS_ATLANTICO.items()
        if include_department or slug != "atlantico"
    ]
    return sorted(names)


def list_portals() -> dict[str, dict[str, str]]:
    """Retorna una copia del registro de portales soportados."""
    return {k: dict(v) for k, v in PORTALS.items()}


def _append_query_params(url: str, params: dict[str, Any]) -> str:
    """Agrega parámetros query preservando cualquier parámetro existente en la URL."""
    filtered = {k: str(v) for k, v in params.items() if v is not None and v != ""}
    if not filtered:
        return url
    parsed = urlparse(url)
    existing = dict(parse_qsl(parsed.query, keep_blank_values=False))
    existing.update(filtered)
    return urlunparse(parsed._replace(query=urlencode(existing)))


def _validate_bounds(
    min_precio: int | None,
    max_precio: int | None,
    min_area: int | None,
    max_area: int | None,
) -> dict[str, int]:
    """Valida y normaliza límites numéricos de precio (COP) y área (m²)."""
    bounds: dict[str, int] = {}
    for name, val in (
        ("min_precio", min_precio),
        ("max_precio", max_precio),
        ("min_area", min_area),
        ("max_area", max_area),
    ):
        if val is not None:
            iv = int(round(val))
            if iv < 0:
                raise ValueError(f"{name} no puede ser negativo: {val}")
            bounds[name] = iv

    if "min_precio" in bounds and "max_precio" in bounds:
        if bounds["min_precio"] > bounds["max_precio"]:
            raise ValueError(
                f"min_precio ({bounds['min_precio']}) no puede ser mayor que max_precio ({bounds['max_precio']})"
            )
    if "min_area" in bounds and "max_area" in bounds:
        if bounds["min_area"] > bounds["max_area"]:
            raise ValueError(
                f"min_area ({bounds['min_area']}) no puede ser mayor que max_area ({bounds['max_area']})"
            )
    return bounds


def load_verified_urls_from_data(data_dir: str | Path) -> dict[str, dict[str, str]]:
    """Carga URLs verificadas por municipio desde ``zonas.json`` y ``legal_financial.json``.

    Retorna un diccionario ``{municipio_slug: {portal_id: url}}``. Si los archivos
    no existen todavía, retorna ``{}`` sin lanzar error.
    """
    base = Path(data_dir)
    verified: dict[str, dict[str, str]] = {}

    legal_path = base / "legal_financial.json"
    if legal_path.is_file():
        try:
            legal_data = json.loads(legal_path.read_text(encoding="utf-8"))
            for item in legal_data.get("portales_base", []):
                pid = slugify(str(item.get("id", ""))).replace("-", "")
                if pid not in PORTALS:
                    continue
                if item.get("url_atlantico"):
                    verified.setdefault("atlantico", {})[pid] = str(item["url_atlantico"])
                if item.get("url_barranquilla"):
                    verified.setdefault("barranquilla", {})[pid] = str(item["url_barranquilla"])
        except (OSError, json.JSONDecodeError):
            pass

    zonas_path = base / "zonas.json"
    if zonas_path.is_file():
        try:
            zonas_data = json.loads(zonas_path.read_text(encoding="utf-8"))
            for zona in zonas_data.get("zonas", []):
                muni_name = zona.get("municipio") or zona.get("nombre") or ""
                muni_slug = resolve_municipio(muni_name).slug
                portales = zona.get("portales_busqueda")
                if isinstance(portales, dict):
                    bucket = verified.setdefault(muni_slug, {})
                    for raw_pid, url in portales.items():
                        pid = slugify(str(raw_pid)).replace("-", "")
                        if pid in PORTALS and isinstance(url, str) and url.startswith("https://"):
                            # Priorizar la primera coincidencia limpia del municipio
                            bucket.setdefault(pid, url)
        except (OSError, json.JSONDecodeError):
            pass

    return verified


def _build_fincaraiz_url(
    muni: MunicipioInfo,
    bounds: dict[str, int],
    verified_base: str | None = None,
) -> tuple[str, str]:
    if verified_base:
        base_url = verified_base
    elif muni.slug == "atlantico":
        base_url = "https://www.fincaraiz.com.co/venta/lotes/atlantico"
    else:
        slug = muni.portal_slugs.get("fincaraiz", muni.slug)
        base_url = f"https://www.fincaraiz.com.co/venta/lotes/{slug}/atlantico"

    params: dict[str, Any] = {}
    if "min_precio" in bounds:
        params["precioDesde"] = bounds["min_precio"]
    if "max_precio" in bounds:
        params["precioHasta"] = bounds["max_precio"]
    if "min_area" in bounds:
        params["areaDesde"] = bounds["min_area"]
    if "max_area" in bounds:
        params["areaHasta"] = bounds["max_area"]

    url = _append_query_params(base_url, params)
    note = "Filtros aplicados por query string en FincaRaíz." if params else "Búsqueda directa de lotes en venta."
    return url, note


def _build_metrocuadrado_url(
    muni: MunicipioInfo,
    bounds: dict[str, int],
    verified_base: str | None = None,
) -> tuple[str, str]:
    if verified_base:
        base_url = verified_base
    elif muni.slug == "atlantico":
        base_url = "https://www.metrocuadrado.com/lote/venta/dep-atlantico/"
    else:
        slug = muni.portal_slugs.get("metrocuadrado", muni.slug)
        base_url = f"https://www.metrocuadrado.com/lotes/venta/{slug}/"

    params: dict[str, Any] = {}
    if "min_precio" in bounds:
        params["minPrice"] = bounds["min_precio"]
    if "max_precio" in bounds:
        params["maxPrice"] = bounds["max_precio"]
    if "min_area" in bounds:
        params["minArea"] = bounds["min_area"]
    if "max_area" in bounds:
        params["maxArea"] = bounds["max_area"]

    url = _append_query_params(base_url, params)
    note = "Incluye filtros de precio/área compatibles con Metrocuadrado." if params else "Listado de lotes en venta."
    return url, note


def _build_mercadolibre_url(
    muni: MunicipioInfo,
    bounds: dict[str, int],
    verified_base: str | None = None,
) -> tuple[str, str]:
    if verified_base:
        base_url = verified_base.rstrip("/")
    elif muni.slug == "atlantico":
        base_url = "https://listado.mercadolibre.com.co/inmuebles/terrenos-y-lotes/venta/atlantico"
    else:
        slug = muni.portal_slugs.get("mercadolibre", muni.slug)
        base_url = f"https://listado.mercadolibre.com.co/inmuebles/terrenos-y-lotes/venta/atlantico/{slug}"

    # Mercado Libre soporta filtros codificados en la ruta (_PriceRange_XCOP-YCOP y _TOTAL*AREA_Xm2-Ym2)
    segments: list[str] = []
    if "min_precio" in bounds or "max_precio" in bounds:
        low = bounds.get("min_precio", 0)
        high = bounds.get("max_precio", 0)
        segments.append(f"_PriceRange_{low}COP-{high}COP")
    if "min_area" in bounds or "max_area" in bounds:
        low_a = bounds.get("min_area", 0)
        high_a = bounds.get("max_area", 0)
        segments.append(f"_TOTAL*AREA_{low_a}m2-{high_a}m2")

    if segments:
        url = f"{base_url}/{''.join(segments)}_NoIndex_True"
        note = "Filtros nativos de Mercado Libre aplicados en la ruta."
    else:
        url = f"{base_url}/"
        note = "Búsqueda de terrenos y lotes en venta en Mercado Libre Colombia."
    return url, note


def _build_properati_url(
    muni: MunicipioInfo,
    bounds: dict[str, int],
    verified_base: str | None = None,
) -> tuple[str, str]:
    if verified_base:
        base_url = verified_base
    elif muni.slug == "atlantico":
        base_url = "https://www.properati.com.co/s/atlantico-colombia/campo/venta"
    else:
        slug = muni.portal_slugs.get("properati", muni.slug)
        base_url = f"https://www.properati.com.co/s/{slug}-atlantico/campo/venta"

    params: dict[str, Any] = {}
    if "min_precio" in bounds:
        params["price_min"] = bounds["min_precio"]
    if "max_precio" in bounds:
        params["price_max"] = bounds["max_precio"]
    if "min_area" in bounds:
        params["area_min"] = bounds["min_area"]
    if "max_area" in bounds:
        params["area_max"] = bounds["max_area"]

    url = _append_query_params(base_url, params)
    note = "Filtros de precio/área adjuntos para Properati." if params else "Búsqueda de lotes en venta en Properati."
    return url, note


def _build_ciencuadras_url(
    muni: MunicipioInfo,
    bounds: dict[str, int],
    verified_base: str | None = None,
) -> tuple[str, str]:
    if verified_base:
        base_url = verified_base
    elif muni.slug == "atlantico":
        base_url = "https://www.ciencuadras.com/venta/atlantico/lote"
    else:
        slug = muni.portal_slugs.get("ciencuadras", muni.slug)
        base_url = f"https://www.ciencuadras.com/venta/{slug}/lote"

    params: dict[str, Any] = {}
    if "min_precio" in bounds:
        params["precioMin"] = bounds["min_precio"]
    if "max_precio" in bounds:
        params["precioMax"] = bounds["max_precio"]
    if "min_area" in bounds:
        params["areaMin"] = bounds["min_area"]
    if "max_area" in bounds:
        params["areaMax"] = bounds["max_area"]

    url = _append_query_params(base_url, params)
    note = "Filtros de precio/área adjuntos para Ciencuadras." if params else "Búsqueda de lotes en Ciencuadras."
    return url, note


_BUILDERS = {
    "fincaraiz": _build_fincaraiz_url,
    "metrocuadrado": _build_metrocuadrado_url,
    "mercadolibre": _build_mercadolibre_url,
    "properati": _build_properati_url,
    "ciencuadras": _build_ciencuadras_url,
}


def build_portal_url(
    portal_id: str,
    municipio: str = "Atlántico",
    min_precio: int | None = None,
    max_precio: int | None = None,
    min_area: int | None = None,
    max_area: int | None = None,
    verified_urls: dict[str, dict[str, str]] | None = None,
) -> PortalSearchURL:
    """Construye la URL de búsqueda para un portal específico.

    Args:
        portal_id: Identificador del portal (``fincaraiz``, ``metrocuadrado``,
            ``mercadolibre``, ``properati``, ``ciencuadras``).
        municipio: Nombre o slug del municipio del Atlántico (por defecto ``Atlántico``).
        min_precio: Precio mínimo en COP.
        max_precio: Precio máximo en COP.
        min_area: Área mínima en m².
        max_area: Área máxima en m².
        verified_urls: Mapa opcional ``{muni_slug: {portal_id: url}}`` cargado desde
            ``data/zonas.json`` y ``data/legal_financial.json``.
    """
    pid = slugify(portal_id).replace("-", "")
    if pid not in _BUILDERS:
        valid = ", ".join(sorted(_BUILDERS))
        raise ValueError(f"Portal desconocido '{portal_id}'. Portales válidos: {valid}")

    muni = resolve_municipio(municipio)
    bounds = _validate_bounds(min_precio, max_precio, min_area, max_area)

    verified_base = None
    if verified_urls:
        verified_base = verified_urls.get(muni.slug, {}).get(pid)

    url, note = _BUILDERS[pid](muni, bounds, verified_base=verified_base)
    return PortalSearchURL(
        portal_id=pid,
        portal_name=PORTALS[pid]["nombre"],
        municipio=muni.nombre,
        url=url,
        filters_applied=bounds,
        notes=note,
    )


def build_all_portal_urls(
    municipio: str = "Atlántico",
    min_precio: int | None = None,
    max_precio: int | None = None,
    min_area: int | None = None,
    max_area: int | None = None,
    portals: list[str] | tuple[str, ...] | None = None,
    data_dir: str | Path | None = None,
) -> list[PortalSearchURL]:
    """Genera URLs de búsqueda para los 5 portales (o un subconjunto indicado)."""
    target_portals = list(portals) if portals else list(PORTALS.keys())
    verified_urls = load_verified_urls_from_data(data_dir) if data_dir else None

    return [
        build_portal_url(
            portal_id=pid,
            municipio=municipio,
            min_precio=min_precio,
            max_precio=max_precio,
            min_area=min_area,
            max_area=max_area,
            verified_urls=verified_urls,
        )
        for pid in target_portals
    ]
