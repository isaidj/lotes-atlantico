"""CLI multi-fuente de Lotes Atlántico.

Uso:
    python3 -m scraper.collect_listings --help
    python3 -m scraper.collect_listings search-urls --municipio Tubará --max-precio 100000000
    python3 -m scraper.collect_listings fetch --source fincaraiz --municipio Tubará
    python3 -m scraper.collect_listings import-csv mis_lotes.csv
    python3 -m scraper.collect_listings report

Solo utiliza librería estándar de Python 3.12+. El subcomando ``fetch`` realiza
solicitudes HTTP respetuosas leyendo únicamente datos estructurados públicos
(JSON-LD, OpenGraph, __NEXT_DATA__) y, si un portal responde con protección
anti-bot o CAPTCHA, NO intenta evadirla: informa claramente el bloqueo y entrega
el enlace directo para consulta manual.
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import statistics
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from scraper.normalize import (
    compute_opportunity_score,
    compute_precio_m2,
    deduplicate_listings,
    detect_legal_red_flags,
    export_listings_to_csv,
    import_listings_from_csv,
    load_catalog_json,
    load_zone_benchmarks,
    merge_into_catalog,
    normalize_listing,
    parse_area_m2,
    parse_cop_amount,
    save_catalog_json,
)
from scraper.portal_urls import (
    PORTALS,
    PortalSearchURL,
    build_all_portal_urls,
    build_portal_url,
    list_municipios,
    load_verified_urls_from_data,
    resolve_municipio,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_CATALOG_PATH = DEFAULT_DATA_DIR / "lotes.json"
DEFAULT_ZONAS_PATH = DEFAULT_DATA_DIR / "zonas.json"

DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": (
        "LotesAtlanticoBot/1.0 (+https://github.com/lotes-atlantico; "
        "investigacion inmobiliaria respetuosa)"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-CO,es;q=0.9,en;q=0.5",
    "Cache-Control": "no-cache",
}

# Marcadores de protección anti-bot / CAPTCHA que se reportan sin intentar evadirlos.
ANTIBOT_MARKERS: tuple[str, ...] = (
    "cf-challenge",
    "cf-turnstile",
    "cloudflare",
    "attention required",
    "just a moment",
    "verify you are human",
    "checking your browser",
    "g-recaptcha",
    "h-captcha",
    "hcaptcha",
    "datadome",
    "perimeterx",
    "px-captcha",
    "incapsula",
    "imperva",
    "bot protection",
    "access denied",
    "unusual traffic",
)

_JSONLD_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)
_META_TAG_RE = re.compile(r"<meta\s+([^>]+)>", re.IGNORECASE | re.DOTALL)
_ATTR_RE = re.compile(r'([a-zA-Z0-9_:-]+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\')')
_NEXT_DATA_RE = re.compile(
    r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)


def format_cop(amount: int | float | None) -> str:
    """Formatea un valor en COP con separador de miles estilo colombiano."""
    if amount is None:
        return "N/D"
    return f"${int(round(amount)):,}".replace(",", ".")


def detect_antibot_response(status_code: int, html_text: str) -> str | None:
    """Detecta respuestas HTTP de bloqueo anti-bot o CAPTCHA.

    Retorna una descripción del motivo si se detecta bloqueo, o ``None`` si la
    respuesta parece accesible.
    """
    if status_code in (401, 403, 429):
        return f"HTTP {status_code} (acceso restringido o límite de solicitudes del portal)"

    sample = (html_text or "")[:20_000].lower()
    matched = [marker for marker in ANTIBOT_MARKERS if marker in sample]
    if matched:
        if status_code == 503 or any(
            k in matched
            for k in (
                "cf-challenge",
                "cf-turnstile",
                "verify you are human",
                "checking your browser",
                "g-recaptcha",
                "h-captcha",
                "hcaptcha",
                "datadome",
                "px-captcha",
                "just a moment",
                "attention required",
            )
        ):
            return f"Verificación anti-bot / CAPTCHA detectada ({', '.join(matched[:3])})"
        if len(matched) >= 2:
            return f"Protección anti-bot detectada ({', '.join(matched[:3])})"

    if status_code >= 500:
        return f"Error del servidor remoto (HTTP {status_code})"
    return None


def _flatten_jsonld_objects(data: Any) -> list[dict[str, Any]]:
    """Extrae todos los objetos diccionario de una estructura JSON-LD (incluye @graph e ItemList)."""
    objects: list[dict[str, Any]] = []
    if isinstance(data, list):
        for item in data:
            objects.extend(_flatten_jsonld_objects(item))
    elif isinstance(data, dict):
        if "@graph" in data and isinstance(data["@graph"], list):
            objects.extend(_flatten_jsonld_objects(data["@graph"]))
        if "itemListElement" in data and isinstance(data["itemListElement"], list):
            for el in data["itemListElement"]:
                if isinstance(el, dict) and isinstance(el.get("item"), dict):
                    objects.append(el["item"])
                elif isinstance(el, dict):
                    objects.append(el)
        objects.append(data)
    return objects


def _extract_listing_from_ld(
    obj: dict[str, Any],
    base_url: str,
    portal_name: str,
    default_municipio: str,
) -> dict[str, Any] | None:
    """Convierte un objeto JSON-LD (RealEstateListing/Product/Offer/Residence) en dict crudo."""
    raw_type = obj.get("@type", "")
    types = raw_type if isinstance(raw_type, list) else [raw_type]
    type_names = {str(t).lower() for t in types}
    allowed_types = {
        "realestatelisting",
        "product",
        "offer",
        "singlefamilyresidence",
        "residence",
        "place",
        "accommodation",
        "listitem",
    }
    if not (type_names & allowed_types):
        return None

    title = str(obj.get("name") or obj.get("headline") or "").strip()
    if not title:
        return None

    offers = obj.get("offers") if isinstance(obj.get("offers"), dict) else {}
    if isinstance(obj.get("offers"), list) and obj["offers"]:
        offers = obj["offers"][0] if isinstance(obj["offers"][0], dict) else {}

    price = (
        parse_cop_amount(obj.get("price"))
        or parse_cop_amount(offers.get("price"))
        or parse_cop_amount(offers.get("lowPrice"))
    )
    area_obj = obj.get("floorSize") or obj.get("area") or {}
    area_val = area_obj.get("value") if isinstance(area_obj, dict) else area_obj
    area = parse_area_m2(area_val)

    # Intentar extraer precio o área del título/descripción si faltan en campos estructurados
    description = str(obj.get("description") or "").strip()
    if not area:
        area_match = re.search(r"(\d[\d.,]*)\s*(?:m2|m²|metros\s+cuadrados|ha|hectareas?)", f"{title} {description}", re.IGNORECASE)
        if area_match:
            area = parse_area_m2(area_match.group(0))

    geo = obj.get("geo") if isinstance(obj.get("geo"), dict) else {}
    address = obj.get("address") if isinstance(obj.get("address"), dict) else {}
    muni = str(address.get("addressLocality") or default_municipio)
    sector = str(address.get("streetAddress") or address.get("addressRegion") or "")

    raw_url = str(obj.get("url") or offers.get("url") or base_url)
    full_url = urljoin(base_url, raw_url)

    # Evitar capturar breadcrumbs o elementos vacíos sin precio ni área ni texto de lote
    if not price and not area and not re.search(r"\b(lote|terreno|parcela|finca)\b", title, re.IGNORECASE):
        return None

    return {
        "titulo": html_lib.unescape(title),
        "descripcion": html_lib.unescape(description),
        "municipio": muni,
        "sector": sector,
        "lat": geo.get("latitude"),
        "lng": geo.get("longitude"),
        "precio_cop": price,
        "area_m2": area,
        "fuente": portal_name,
        "url": full_url,
        "tipo_dato": "listado_real",
    }


def extract_structured_listings_from_html(
    html_text: str,
    base_url: str,
    portal_name: str,
    default_municipio: str = "Atlántico",
    zone_benchmarks: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Extrae anuncios estructurados desde HTML público (JSON-LD, OpenGraph, __NEXT_DATA__)."""
    raw_candidates: list[dict[str, Any]] = []

    # 1. JSON-LD
    for block in _JSONLD_RE.findall(html_text or ""):
        cleaned = block.strip()
        if not cleaned:
            continue
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError:
            continue
        for obj in _flatten_jsonld_objects(payload):
            candidate = _extract_listing_from_ld(obj, base_url, portal_name, default_municipio)
            if candidate:
                raw_candidates.append(candidate)

    # 2. __NEXT_DATA__ (si no hubo JSON-LD)
    if not raw_candidates:
        next_match = _NEXT_DATA_RE.search(html_text or "")
        if next_match:
            try:
                next_payload = json.loads(next_match.group(1))
                _collect_from_nested_dicts(
                    next_payload,
                    raw_candidates,
                    base_url=base_url,
                    portal_name=portal_name,
                    default_municipio=default_municipio,
                    max_items=30,
                )
            except json.JSONDecodeError:
                pass

    # 3. OpenGraph / meta tags (útil cuando la URL es de un proyecto o ficha individual)
    if not raw_candidates:
        og: dict[str, str] = {}
        for attrs_str in _META_TAG_RE.findall(html_text or ""):
            attrs: dict[str, str] = {}
            for name, v1, v2 in _ATTR_RE.findall(attrs_str):
                attrs[name.lower()] = html_lib.unescape(v1 or v2)
            key = (attrs.get("property") or attrs.get("name") or "").lower()
            if key and attrs.get("content"):
                og[key] = attrs["content"].strip()

        og_title = og.get("og:title") or og.get("twitter:title")
        og_price = parse_cop_amount(
            og.get("product:price:amount") or og.get("og:price:amount")
        )
        if og_title and og_price:
            og_desc = og.get("og:description") or og.get("description") or ""
            area_match = re.search(
                r"(\d[\d.,]*)\s*(?:m2|m²|metros\s+cuadrados|ha|hectareas?)",
                f"{og_title} {og_desc}",
                re.IGNORECASE,
            )
            raw_candidates.append(
                {
                    "titulo": og_title,
                    "descripcion": og_desc,
                    "municipio": default_municipio,
                    "precio_cop": og_price,
                    "area_m2": parse_area_m2(area_match.group(0)) if area_match else None,
                    "fuente": portal_name,
                    "url": urljoin(base_url, og.get("og:url") or base_url),
                    "tipo_dato": "listado_real",
                }
            )

    normalized = [
        normalize_listing(item, zone_benchmarks=zone_benchmarks, include_score=True)
        for item in raw_candidates
    ]
    unique, _ = deduplicate_listings(normalized)
    return unique


def _collect_from_nested_dicts(
    node: Any,
    out: list[dict[str, Any]],
    base_url: str,
    portal_name: str,
    default_municipio: str,
    max_items: int = 30,
    depth: int = 0,
) -> None:
    """Recorre estructuras JSON públicas buscando objetos con título + precio."""
    if depth > 8 or len(out) >= max_items:
        return
    if isinstance(node, list):
        for item in node:
            _collect_from_nested_dicts(
                item, out, base_url, portal_name, default_municipio, max_items, depth + 1
            )
    elif isinstance(node, dict):
        title = node.get("title") or node.get("titulo") or node.get("name")
        price_raw = node.get("price") or node.get("precio") or node.get("salePrice")
        area_raw = node.get("area") or node.get("m2") or node.get("totalArea") or node.get("surface")
        if isinstance(title, str) and title.strip() and price_raw is not None:
            price = parse_cop_amount(price_raw)
            if price and price >= 5_000_000:
                link = node.get("url") or node.get("link") or node.get("permalink") or base_url
                out.append(
                    {
                        "titulo": title.strip(),
                        "descripcion": str(node.get("description") or node.get("descripcion") or ""),
                        "municipio": str(node.get("city") or node.get("municipio") or default_municipio),
                        "sector": str(node.get("neighborhood") or node.get("sector") or ""),
                        "lat": node.get("lat") or node.get("latitude"),
                        "lng": node.get("lng") or node.get("lon") or node.get("longitude"),
                        "precio_cop": price,
                        "area_m2": parse_area_m2(area_raw),
                        "fuente": portal_name,
                        "url": urljoin(base_url, str(link)),
                        "tipo_dato": "listado_real",
                    }
                )
                return
        for value in node.values():
            if isinstance(value, (dict, list)):
                _collect_from_nested_dicts(
                    value, out, base_url, portal_name, default_municipio, max_items, depth + 1
                )


def fetch_portal_listings(
    portal_id: str,
    municipio: str = "Atlántico",
    min_precio: int | None = None,
    max_precio: int | None = None,
    min_area: int | None = None,
    max_area: int | None = None,
    timeout: int = 15,
    data_dir: Path | None = DEFAULT_DATA_DIR,
    http_opener: Any = None,
) -> dict[str, Any]:
    """Consulta respetuosamente un portal y extrae metadatos públicos si es accesible.

    Si el portal bloquea solicitudes automatizadas (HTTP 403/429, CAPTCHA o WAF),
    no intenta evadir el bloqueo: devuelve ``status="blocked_antibot"`` junto con
    el enlace directo ``direct_url``.
    """
    verified_urls = load_verified_urls_from_data(data_dir) if data_dir else None
    search: PortalSearchURL = build_portal_url(
        portal_id=portal_id,
        municipio=municipio,
        min_precio=min_precio,
        max_precio=max_precio,
        min_area=min_area,
        max_area=max_area,
        verified_urls=verified_urls,
    )
    zone_benchmarks = load_zone_benchmarks(
        (data_dir / "zonas.json") if data_dir else None
    )

    opener = http_opener or urlopen
    req = Request(search.url, headers=dict(DEFAULT_HEADERS), method="GET")

    try:
        with opener(req, timeout=timeout) as resp:
            status_code = getattr(resp, "status", None) or resp.getcode() or 200
            raw_bytes = resp.read(2_500_000)
            charset = "utf-8"
            headers = getattr(resp, "headers", None)
            if headers and hasattr(headers, "get_content_charset"):
                charset = headers.get_content_charset() or "utf-8"
            html_text = raw_bytes.decode(charset, errors="replace")
    except HTTPError as exc:
        body = ""
        try:
            body = exc.read(50_000).decode("utf-8", errors="replace")
        except Exception:
            pass
        reason = detect_antibot_response(exc.code, body) or f"HTTP {exc.code}: {exc.reason}"
        return {
            "portal_id": search.portal_id,
            "portal_name": search.portal_name,
            "municipio": search.municipio,
            "direct_url": search.url,
            "status": "blocked_antibot" if exc.code in (401, 403, 429, 503) else "http_error",
            "http_status": exc.code,
            "message": (
                f"{search.portal_name} restringió la consulta automatizada ({reason}). "
                "No se intenta evadir la protección; abre el enlace directo en tu navegador."
            ),
            "listings": [],
        }
    except (URLError, TimeoutError, OSError) as exc:
        return {
            "portal_id": search.portal_id,
            "portal_name": search.portal_name,
            "municipio": search.municipio,
            "direct_url": search.url,
            "status": "network_error",
            "http_status": None,
            "message": (
                f"No fue posible conectar con {search.portal_name} ({exc}). "
                "Usa el enlace directo para abrir la búsqueda manualmente."
            ),
            "listings": [],
        }

    antibot_reason = detect_antibot_response(status_code, html_text)
    if antibot_reason:
        return {
            "portal_id": search.portal_id,
            "portal_name": search.portal_name,
            "municipio": search.municipio,
            "direct_url": search.url,
            "status": "blocked_antibot",
            "http_status": status_code,
            "message": (
                f"{search.portal_name} presentó protección anti-bot ({antibot_reason}). "
                "Usa el enlace directo en tu navegador."
            ),
            "listings": [],
        }

    listings = extract_structured_listings_from_html(
        html_text=html_text,
        base_url=search.url,
        portal_name=search.portal_name,
        default_municipio=search.municipio,
        zone_benchmarks=zone_benchmarks,
    )

    if listings:
        msg = f"Se extrajeron {len(listings)} registros públicos estructurados desde {search.portal_name}."
        status = "ok"
    else:
        msg = (
            f"{search.portal_name} respondió HTTP {status_code}, pero el contenido requiere "
            "renderizado en navegador o no expone JSON-LD/OpenGraph público. Usa el enlace directo."
        )
        status = "no_structured_data"

    return {
        "portal_id": search.portal_id,
        "portal_name": search.portal_name,
        "municipio": search.municipio,
        "direct_url": search.url,
        "status": status,
        "http_status": status_code,
        "message": msg,
        "listings": listings,
    }


def generate_catalog_report(
    catalog_path: str | Path = DEFAULT_CATALOG_PATH,
    zonas_path: str | Path | None = DEFAULT_ZONAS_PATH,
) -> dict[str, Any]:
    """Calcula un resumen estadístico completo por municipio y precio/m² desde ``data/lotes.json``."""
    catalog = load_catalog_json(catalog_path)
    lotes = catalog.get("lotes", [])
    benchmarks = load_zone_benchmarks(zonas_path)

    enriched: list[dict[str, Any]] = []
    by_muni: dict[str, list[dict[str, Any]]] = {}
    by_suelo: dict[str, int] = {}
    by_riesgo: dict[str, int] = {}
    red_flag_count = 0
    financiacion_count = 0

    for lote in lotes:
        item = dict(lote)
        if not item.get("precio_m2"):
            item["precio_m2"] = compute_precio_m2(item.get("precio_cop"), item.get("area_m2")) or 0
        score = compute_opportunity_score(item, zone_benchmarks=benchmarks)
        item["opportunity_score"] = score
        enriched.append(item)

        muni = str(item.get("municipio", "Sin municipio"))
        by_muni.setdefault(muni, []).append(item)

        suelo = str(item.get("tipo_suelo", "desconocido"))
        by_suelo[suelo] = by_suelo.get(suelo, 0) + 1

        riesgo = str(item.get("riesgo_juridico", "medio"))
        by_riesgo[riesgo] = by_riesgo.get(riesgo, 0) + 1

        if item.get("financiacion_directa"):
            financiacion_count += 1

        text = f"{item.get('titulo', '')} {item.get('descripcion', '')}"
        if detect_legal_red_flags(text, estado_juridico=item.get("estado_juridico")):
            red_flag_count += 1

    muni_summary: list[dict[str, Any]] = []
    for muni, items in sorted(by_muni.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        precios = [int(x["precio_cop"]) for x in items if x.get("precio_cop")]
        pm2 = [int(x["precio_m2"]) for x in items if x.get("precio_m2")]
        areas = [float(x["area_m2"]) for x in items if x.get("area_m2")]
        scores = [int(x["opportunity_score"]) for x in items]
        muni_summary.append(
            {
                "municipio": muni,
                "count": len(items),
                "precio_min_cop": min(precios) if precios else 0,
                "precio_mediana_cop": int(round(statistics.median(precios))) if precios else 0,
                "precio_max_cop": max(precios) if precios else 0,
                "precio_m2_min": min(pm2) if pm2 else 0,
                "precio_m2_promedio": int(round(statistics.mean(pm2))) if pm2 else 0,
                "precio_m2_mediana": int(round(statistics.median(pm2))) if pm2 else 0,
                "precio_m2_max": max(pm2) if pm2 else 0,
                "area_promedio_m2": round(statistics.mean(areas), 1) if areas else 0.0,
                "score_promedio": round(statistics.mean(scores), 1) if scores else 0.0,
            }
        )

    all_precios = [int(x["precio_cop"]) for x in enriched if x.get("precio_cop")]
    all_pm2 = [int(x["precio_m2"]) for x in enriched if x.get("precio_m2")]
    top_opportunities = sorted(
        enriched,
        key=lambda x: (-x["opportunity_score"], x.get("precio_m2") or 10**12),
    )[:5]

    return {
        "catalog_path": str(catalog_path),
        "updated_at": catalog.get("metadata", {}).get("updated_at", "N/D"),
        "total_lotes": len(enriched),
        "total_municipios": len(by_muni),
        "financiacion_directa_count": financiacion_count,
        "financiacion_directa_pct": round((financiacion_count / len(enriched)) * 100, 1) if enriched else 0.0,
        "legal_red_flags_detected": red_flag_count,
        "precio_cop_resumen": {
            "min": min(all_precios) if all_precios else 0,
            "mediana": int(round(statistics.median(all_precios))) if all_precios else 0,
            "promedio": int(round(statistics.mean(all_precios))) if all_precios else 0,
            "max": max(all_precios) if all_precios else 0,
        },
        "precio_m2_resumen": {
            "min": min(all_pm2) if all_pm2 else 0,
            "mediana": int(round(statistics.median(all_pm2))) if all_pm2 else 0,
            "promedio": int(round(statistics.mean(all_pm2))) if all_pm2 else 0,
            "max": max(all_pm2) if all_pm2 else 0,
        },
        "por_tipo_suelo": by_suelo,
        "por_riesgo_juridico": by_riesgo,
        "por_municipio": muni_summary,
        "top_oportunidades": [
            {
                "id": x["id"],
                "titulo": x["titulo"],
                "municipio": x["municipio"],
                "precio_cop": x["precio_cop"],
                "area_m2": x["area_m2"],
                "precio_m2": x["precio_m2"],
                "riesgo_juridico": x["riesgo_juridico"],
                "opportunity_score": x["opportunity_score"],
            }
            for x in top_opportunities
        ],
    }


def _parse_cli_price(val: str | None) -> int | None:
    if val is None:
        return None
    parsed = parse_cop_amount(val)
    if parsed is None:
        raise argparse.ArgumentTypeError(f"Precio inválido: '{val}'. Ejemplo: 100000000 o 100M")
    return parsed


def _parse_cli_area(val: str | None) -> int | None:
    if val is None:
        return None
    parsed = parse_area_m2(val)
    if parsed is None:
        raise argparse.ArgumentTypeError(f"Área inválida: '{val}'. Ejemplo: 300 o 500m2")
    return int(round(parsed))


def _cmd_search_urls(args: argparse.Namespace) -> int:
    portals = None
    if args.portal:
        portals = [p.strip() for chunk in args.portal for p in chunk.split(",") if p.strip()]

    data_dir = Path(args.data_dir) if args.data_dir else None
    results = build_all_portal_urls(
        municipio=args.municipio,
        min_precio=args.min_precio,
        max_precio=args.max_precio,
        min_area=args.min_area,
        max_area=args.max_area,
        portals=portals,
        data_dir=data_dir,
    )

    if args.format == "json":
        print(json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=2))
        return 0

    if args.format == "markdown":
        muni_label = results[0].municipio if results else args.municipio
        print(f"### Enlaces de búsqueda — {muni_label}\n")
        for r in results:
            print(f"- **{r.portal_name}**: {r.url}")
        return 0

    # Formato tabla legible en consola
    muni_label = results[0].municipio if results else args.municipio
    filtros = []
    if args.min_precio:
        filtros.append(f"desde {format_cop(args.min_precio)}")
    if args.max_precio:
        filtros.append(f"hasta {format_cop(args.max_precio)}")
    if args.min_area:
        filtros.append(f"mín. {args.min_area} m²")
    if args.max_area:
        filtros.append(f"máx. {args.max_area} m²")
    filtro_str = f" ({', '.join(filtros)})" if filtros else ""

    print(f"Búsqueda multi-fuente en {muni_label}{filtro_str}")
    print("-" * 78)
    for r in results:
        print(f"[{r.portal_name:23s}] {r.url}")
    print("-" * 78)
    return 0


def _cmd_fetch(args: argparse.Namespace) -> int:
    source = args.source.strip().lower()
    target_portals = list(PORTALS.keys()) if source == "all" else [source]
    data_dir = Path(args.data_dir) if args.data_dir else None

    all_reports: list[dict[str, Any]] = []
    all_listings: list[dict[str, Any]] = []

    for idx, pid in enumerate(target_portals):
        if idx > 0 and args.delay > 0:
            time.sleep(args.delay)
        res = fetch_portal_listings(
            portal_id=pid,
            municipio=args.municipio,
            min_precio=args.min_precio,
            max_precio=args.max_precio,
            min_area=args.min_area,
            max_area=args.max_area,
            timeout=args.timeout,
            data_dir=data_dir,
        )
        all_reports.append(res)
        all_listings.extend(res["listings"])

    unique_listings, _ = deduplicate_listings(all_listings)

    if args.output:
        out_path = Path(args.output)
        if out_path.suffix.lower() == ".csv":
            export_listings_to_csv(unique_listings, out_path)
        else:
            payload = {
                "metadata": {
                    "updated_at": str(date.today()),
                    "region": "Atlántico y Barranquilla, Colombia",
                    "municipio": resolve_municipio(args.municipio).nombre,
                    "currency": "COP",
                },
                "fetch_summary": [
                    {k: v for k, v in rep.items() if k != "listings"}
                    for rep in all_reports
                ],
                "lotes": unique_listings,
            }
            save_catalog_json(payload, out_path)

    if args.format == "json":
        print(
            json.dumps(
                {
                    "results": all_reports,
                    "total_unique_listings": len(unique_listings),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    for rep in all_reports:
        print(f"== {rep['portal_name']} ({rep['municipio']}) ==")
        print(f"  Estado       : {rep['status']} (HTTP {rep['http_status']})")
        print(f"  Detalle      : {rep['message']}")
        print(f"  Enlace directo: {rep['direct_url']}")
        print(f"  Lotes hallados: {len(rep['listings'])}")
    if args.output:
        print(f"\nResultado guardado en: {args.output} ({len(unique_listings)} lotes únicos)")
    return 0


def _cmd_import_csv(args: argparse.Namespace) -> int:
    csv_path = Path(args.csv_file)
    if not csv_path.is_file():
        print(f"Error: no se encontró el archivo CSV '{csv_path}'.", file=sys.stderr)
        return 1

    benchmarks = load_zone_benchmarks(args.zonas)
    incoming = import_listings_from_csv(csv_path, zone_benchmarks=benchmarks)

    catalog_path = Path(args.catalog)
    if catalog_path.is_file():
        catalog = load_catalog_json(catalog_path)
        existing_lotes = catalog.get("lotes", [])
    else:
        catalog = {
            "metadata": {
                "updated_at": str(date.today()),
                "region": "Atlántico y Barranquilla, Colombia",
                "sources_consulted": ["Importación CSV de usuario"],
                "currency": "COP",
                "notes": "Catálogo generado/fusionado mediante scraper.collect_listings import-csv",
            },
            "lotes": [],
        }
        existing_lotes = []

    merged_lotes, stats = merge_into_catalog(
        existing_lotes, incoming, zone_benchmarks=benchmarks
    )

    red_flags_in_incoming = sum(
        1 for item in incoming if item.get("riesgo_juridico") == "alto"
    )

    print(f"Archivo importado      : {csv_path}")
    print(f"Filas normalizadas     : {stats['incoming_count']}")
    print(f"Lotes con riesgo alto  : {red_flags_in_incoming}")
    print(f"Existentes en catálogo : {stats['existing_count']}")
    print(f"Duplicados fusionados  : {stats['duplicates_removed']}")
    print(f"Total final en catálogo: {stats['final_count']} (+{stats['net_added']} netos)")

    if args.dry_run:
        print("\n[dry-run] No se modificó ningún archivo.")
        return 0

    output_path: Path | None = None
    if args.output:
        output_path = Path(args.output)
    elif args.in_place:
        output_path = catalog_path
    else:
        output_path = csv_path.with_suffix(".merged.json")

    catalog["lotes"] = merged_lotes
    catalog.setdefault("metadata", {})["updated_at"] = str(date.today())
    save_catalog_json(catalog, output_path)
    print(f"Catálogo fusionado guardado en: {output_path}")

    if args.export_csv:
        csv_out = export_listings_to_csv(merged_lotes, args.export_csv)
        print(f"Exportación CSV guardada en   : {csv_out}")

    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    catalog_path = Path(args.catalog)
    if not catalog_path.is_file():
        print(
            f"Error: no existe el catálogo '{catalog_path}'. Verifica la ruta con --catalog.",
            file=sys.stderr,
        )
        return 1

    report = generate_catalog_report(catalog_path=catalog_path, zonas_path=args.zonas)

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    if args.format == "markdown":
        print(f"# Resumen Lotes Atlántico ({report['updated_at']})\n")
        print(f"- **Total lotes**: {report['total_lotes']} en {report['total_municipios']} municipios")
        print(
            f"- **Precio/m²**: mín. {format_cop(report['precio_m2_resumen']['min'])} | "
            f"mediana {format_cop(report['precio_m2_resumen']['mediana'])} | "
            f"máx. {format_cop(report['precio_m2_resumen']['max'])}"
        )
        print(
            f"- **Financiación directa**: {report['financiacion_directa_count']} "
            f"({report['financiacion_directa_pct']}%)"
        )
        print(f"- **Lotes con alertas jurídicas detectadas**: {report['legal_red_flags_detected']}\n")
        print("| Municipio | Lotes | Precio/m² Prom | Precio/m² Mediana | Precio Mediana | Score Prom |")
        print("|---|---:|---:|---:|---:|---:|")
        for row in report["por_municipio"]:
            print(
                f"| {row['municipio']} | {row['count']} | {format_cop(row['precio_m2_promedio'])} | "
                f"{format_cop(row['precio_m2_mediana'])} | {format_cop(row['precio_mediana_cop'])} | "
                f"{row['score_promedio']} |"
            )
        return 0

    print(f"=== Reporte Estadístico Lotes Atlántico (actualizado: {report['updated_at']}) ===")
    print(
        f"Total lotes: {report['total_lotes']} | Municipios: {report['total_municipios']} | "
        f"Financiación directa: {report['financiacion_directa_count']} ({report['financiacion_directa_pct']}%)"
    )
    print(
        f"Precio total : min {format_cop(report['precio_cop_resumen']['min'])} | "
        f"mediana {format_cop(report['precio_cop_resumen']['mediana'])} | "
        f"max {format_cop(report['precio_cop_resumen']['max'])}"
    )
    print(
        f"Precio / m²  : min {format_cop(report['precio_m2_resumen']['min'])} | "
        f"mediana {format_cop(report['precio_m2_resumen']['mediana'])} | "
        f"max {format_cop(report['precio_m2_resumen']['max'])}"
    )
    print(f"Distribución por riesgo jurídico: {report['por_riesgo_juridico']}")
    print(f"Distribución por tipo de suelo  : {report['por_tipo_suelo']}")
    print("\nResumen por municipio:")
    header = (
        f"{'Municipio':20s} {'N':>3s} {'$/m² Prom':>13s} {'$/m² Med':>13s} "
        f"{'Precio Med':>15s} {'Score':>6s}"
    )
    print(header)
    print("-" * len(header))
    for row in report["por_municipio"]:
        print(
            f"{row['municipio'][:20]:20s} {row['count']:3d} "
            f"{format_cop(row['precio_m2_promedio']):>13s} "
            f"{format_cop(row['precio_m2_mediana']):>13s} "
            f"{format_cop(row['precio_mediana_cop']):>15s} "
            f"{row['score_promedio']:6.1f}"
        )

    if report["top_oportunidades"]:
        print("\nTop 5 oportunidades por puntaje (0-100):")
        for idx, opp in enumerate(report["top_oportunidades"], start=1):
            print(
                f"  {idx}. [{opp['opportunity_score']:3d}/100] {opp['titulo']} "
                f"({opp['municipio']}) — {format_cop(opp['precio_cop'])} "
                f"({opp['area_m2']} m², {format_cop(opp['precio_m2'])}/m², riesgo {opp['riesgo_juridico']})"
            )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m scraper.collect_listings",
        description=(
            "CLI multi-fuente para buscar, recolectar respetuosamente, normalizar, "
            "importar y analizar lotes en Barranquilla y el departamento del Atlántico."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # Subcomando: search-urls
    p_urls = sub.add_parser(
        "search-urls",
        help="Genera enlaces listos para abrir en los 5 portales inmobiliarios de Colombia.",
    )
    p_urls.add_argument(
        "--municipio",
        default="Atlántico",
        help=f"Municipio del Atlántico (ej. Tubará, Puerto Colombia). Disponibles: {', '.join(list_municipios()[:6])}...",
    )
    p_urls.add_argument("--min-precio", type=_parse_cli_price, default=None, help="Precio mínimo en COP (ej. 30M).")
    p_urls.add_argument("--max-precio", type=_parse_cli_price, default=None, help="Precio máximo en COP (ej. 100000000 o 100M).")
    p_urls.add_argument("--min-area", type=_parse_cli_area, default=None, help="Área mínima en m².")
    p_urls.add_argument("--max-area", type=_parse_cli_area, default=None, help="Área máxima en m².")
    p_urls.add_argument(
        "--portal",
        action="append",
        help="Filtrar portales específicos (fincaraiz, metrocuadrado, mercadolibre, properati, ciencuadras).",
    )
    p_urls.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR), help="Directorio con zonas.json para usar URLs verificadas.")
    p_urls.add_argument("--format", choices=("table", "json", "markdown"), default="table")
    p_urls.set_defaults(func=_cmd_search_urls)

    # Subcomando: fetch
    p_fetch = sub.add_parser(
        "fetch",
        help="Consulta respetuosamente un portal y extrae metadatos públicos (JSON-LD/OpenGraph) sin evadir CAPTCHAs.",
    )
    p_fetch.add_argument(
        "--source",
        required=True,
        choices=(*PORTALS.keys(), "all"),
        help="Portal objetivo o 'all' para consultar todos secuencialmente.",
    )
    p_fetch.add_argument("--municipio", default="Atlántico", help="Municipio del Atlántico.")
    p_fetch.add_argument("--min-precio", type=_parse_cli_price, default=None)
    p_fetch.add_argument("--max-precio", type=_parse_cli_price, default=None)
    p_fetch.add_argument("--min-area", type=_parse_cli_area, default=None)
    p_fetch.add_argument("--max-area", type=_parse_cli_area, default=None)
    p_fetch.add_argument("--timeout", type=int, default=15, help="Timeout HTTP en segundos.")
    p_fetch.add_argument("--delay", type=float, default=1.5, help="Espera entre portales en segundos si --source all.")
    p_fetch.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    p_fetch.add_argument("--output", default=None, help="Archivo .json o .csv opcional para guardar lotes extraídos.")
    p_fetch.add_argument("--format", choices=("text", "json"), default="text")
    p_fetch.set_defaults(func=_cmd_fetch)

    # Subcomando: import-csv
    p_imp = sub.add_parser(
        "import-csv",
        help="Normaliza, enriquece, detecta alertas legales y fusiona un CSV de usuario con el catálogo.",
    )
    p_imp.add_argument("csv_file", help="Ruta al archivo CSV con lotes encontrados por el usuario.")
    p_imp.add_argument("--catalog", default=str(DEFAULT_CATALOG_PATH), help="Ruta al catálogo JSON base.")
    p_imp.add_argument("--zonas", default=str(DEFAULT_ZONAS_PATH), help="Ruta a zonas.json para referencias de precio/m².")
    p_imp.add_argument("--output", default=None, help="Archivo JSON de salida (por defecto <csv>.merged.json).")
    p_imp.add_argument("--in-place", action="store_true", help="Sobrescribe directamente el archivo indicado en --catalog.")
    p_imp.add_argument("--export-csv", default=None, help="Exporta también el catálogo fusionado a CSV.")
    p_imp.add_argument("--dry-run", action="store_true", help="Muestra resumen sin escribir archivos.")
    p_imp.set_defaults(func=_cmd_import_csv)

    # Subcomando: report
    p_rep = sub.add_parser(
        "report",
        help="Genera resumen estadístico por municipio y precio/m² desde data/lotes.json.",
    )
    p_rep.add_argument("--catalog", default=str(DEFAULT_CATALOG_PATH), help="Ruta a data/lotes.json.")
    p_rep.add_argument("--zonas", default=str(DEFAULT_ZONAS_PATH), help="Ruta a data/zonas.json.")
    p_rep.add_argument("--format", choices=("table", "json", "markdown"), default="table")
    p_rep.set_defaults(func=_cmd_report)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
