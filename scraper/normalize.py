"""Normalización, enriquecimiento, alertas legales, deduplicación y CSV <-> JSON.

Procesa terrenos provenientes de múltiples fuentes (portales inmobiliarios,
archivos JSON o CSV diligenciados por el usuario) hacia el esquema canónico de
``data/lotes.json`` para Lotes Atlántico.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from scraper.portal_urls import MUNICIPIOS_ATLANTICO, resolve_municipio, slugify

# Bounding box geográfico oficial aproximado del departamento del Atlántico.
ATLANTICO_BBOX: dict[str, float] = {
    "lat_min": 10.20,
    "lat_max": 11.12,
    "lng_min": -75.30,
    "lng_max": -74.70,
}

ALLOWED_TIPO_SUELO: tuple[str, ...] = (
    "urbano",
    "expansion",
    "campestre",
    "rural",
    "comercial",
)
ALLOWED_SERVICIO_ESTADO: tuple[str, ...] = (
    "disponible",
    "en_gestion",
    "pozo_o_tanque",
    "no_confirmado",
)
ALLOWED_VIAS_ESTADO: tuple[str, ...] = (
    "pavimentada",
    "placa_huella",
    "destapada",
    "no_confirmado",
)
ALLOWED_ESTADO_JURIDICO: tuple[str, ...] = (
    "escritura_publica",
    "matricula_independiente",
    "desenglobe_en_tramite",
    "derecho_posesion",
    "verificar",
)
ALLOWED_RIESGO_JURIDICO: tuple[str, ...] = ("bajo", "medio", "alto")
ALLOWED_TIPO_DATO: tuple[str, ...] = (
    "listado_real",
    "proyecto_loteo",
    "referencia_mercado",
)

# Referencia base de precio promedio por m² (COP) por municipio del Atlántico.
# Si existe data/zonas.json, load_zone_benchmarks() sobrescribe estos valores
# con los promedios investigados.
DEFAULT_ZONE_AVG_M2_COP: dict[str, int] = {
    "barranquilla": 1_100_000,
    "puerto-colombia": 850_000,
    "soledad": 420_000,
    "malambo": 260_000,
    "galapa": 230_000,
    "tubara": 185_000,
    "juan-de-acosta": 175_000,
    "sabanagrande": 165_000,
    "santo-tomas": 145_000,
    "palmar-de-varela": 130_000,
    "baranoa": 135_000,
    "polonuevo": 110_000,
    "usiacuri": 120_000,
    "sabanalarga": 115_000,
    "piojo": 95_000,
    "luruaco": 80_000,
    "ponedera": 90_000,
    "candelaria": 70_000,
    "campo-de-la-cruz": 65_000,
    "manati": 65_000,
    "repelon": 65_000,
    "santa-lucia": 60_000,
    "suan": 60_000,
    "atlantico": 200_000,
}

# Tiempos aproximados de viaje en carro desde Barranquilla (minutos) para fallback.
DEFAULT_TRAVEL_MIN_BAQ: dict[str, int] = {
    "barranquilla": 15,
    "soledad": 20,
    "puerto-colombia": 22,
    "galapa": 25,
    "malambo": 28,
    "sabanagrande": 35,
    "tubara": 38,
    "santo-tomas": 40,
    "palmar-de-varela": 45,
    "baranoa": 42,
    "polonuevo": 45,
    "juan-de-acosta": 48,
    "usiacuri": 55,
    "ponedera": 55,
    "sabanalarga": 60,
    "piojo": 65,
    "luruaco": 75,
    "candelaria": 80,
    "manati": 85,
    "campo-de-la-cruz": 90,
    "repelon": 90,
    "suan": 95,
    "santa-lucia": 100,
    "atlantico": 45,
}

# Patrones de alertas rojas jurídicas (se evalúan sobre texto normalizado sin tildes).
LEGAL_RED_FLAG_RULES: tuple[dict[str, str], ...] = (
    {
        "code": "sana_posesion",
        "severity": "alto",
        "pattern": r"\bsana\s+posesion\b|\bderechos?\s+de\s+posesion\b|\bsolo\s+posesion\b|\bposesion\s+material\b|\bposesion\b",
        "message": "Alerta roja jurídica: menciona posesión / sana posesión (no equivale a propiedad plena registrada).",
    },
    {
        "code": "carta_venta",
        "severity": "alto",
        "pattern": r"\bcarta[\s-]*venta\b|\bdocumento\s+privado\s+de\s+venta\b|\bcompraventa\s+privada\b",
        "message": "Alerta roja jurídica: menciona carta-venta o documento privado sin escritura pública registrada.",
    },
    {
        "code": "sin_escritura",
        "severity": "alto",
        "pattern": r"\bsin\s+escrituras?\b|\bno\s+tiene\s+escrituras?\b|\bno\s+cuenta\s+con\s+escritura\b",
        "message": "Alerta roja jurídica: indica explícitamente que no cuenta con escritura pública.",
    },
    {
        "code": "falsa_tradicion",
        "severity": "alto",
        "pattern": r"\bfalsa\s+tradicion\b|\bventa\s+de\s+cosa\s+ajena\b|\bsolo\s+mejoras\b|\bcompra\s+de\s+mejoras\b",
        "message": "Alerta roja jurídica: posible falsa tradición o venta exclusiva de mejoras sin dominio pleno.",
    },
    {
        "code": "proindiviso",
        "severity": "alto",
        "pattern": r"\bpro[\s-]*indiviso\b|\bcuota[\s-]*parte\b|\bcomun\s+y\s+proindiviso\b|\bporcentaje\s+del\s+globo\b",
        "message": "Alerta roja jurídica: predio en proindiviso / cuota parte sin matrícula inmobiliaria independiente.",
    },
    {
        "code": "sucesion",
        "severity": "alto",
        "pattern": r"\bsucesion(?:\s+iliquida|\s+en\s+tramite|\s+pendiente)?\b|\bherencia\s+sin\s+liquidar\b|\bderechos\s+herenciales\b",
        "message": "Alerta roja jurídica: sucesión pendiente o derechos herenciales; exigir sentencia/escritura de partición.",
    },
    {
        "code": "gravamen_judicial",
        "severity": "alto",
        "pattern": r"\bembargad[oa]\b|\bembargo\b|\bremate\s+judicial\b|\bdemanda\s+vigente\b|\binvasion\b|\bbaldio\b",
        "message": "Alerta roja jurídica: posible embargo, proceso judicial, invasión o baldío.",
    },
    {
        "code": "desenglobe_pendiente",
        "severity": "medio",
        "pattern": r"\bdesenglobe\s+en\s+tramite\b|\bmatricula\s+en\s+tramite\b|\bescritura\s+en\s+tramite\b",
        "message": "Precaución jurídica: desenglobe o matrícula independiente aún en trámite; verificar licencia de parcelación.",
    },
    {
        "code": "riesgo_hidrico",
        "severity": "medio",
        "pattern": r"\bronda\s+hidrica\b|\bzona\s+inundable\b|\bpaso\s+de\s+arroyo\b|\balto\s+riesgo\s+no\s+mitigable\b",
        "message": "Precaución técnica: posible afectación por ronda hídrica, arroyo o zona inundable (validar POT y CRA).",
    },
)

CSV_COLUMNS: tuple[str, ...] = (
    "id",
    "titulo",
    "municipio",
    "sector",
    "lat",
    "lng",
    "precio_cop",
    "area_m2",
    "precio_m2",
    "tipo_suelo",
    "agua",
    "energia",
    "gas",
    "vias",
    "estado_juridico",
    "riesgo_juridico",
    "financiacion_directa",
    "cuota_inicial_pct",
    "tiempo_barranquilla_min",
    "fuente",
    "url",
    "tipo_dato",
    "destacados",
    "alertas",
    "descripcion",
    "opportunity_score",
)

_TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "ref",
    "source",
}


def _strip_accents_lower(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def is_within_atlantico(lat: Any, lng: Any) -> bool:
    """Valida si unas coordenadas caen dentro del bounding box del Atlántico."""
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError):
        return False

    if math.isnan(lat_f) or math.isnan(lng_f) or math.isinf(lat_f) or math.isinf(lng_f):
        return False

    return (
        ATLANTICO_BBOX["lat_min"] <= lat_f <= ATLANTICO_BBOX["lat_max"]
        and ATLANTICO_BBOX["lng_min"] <= lng_f <= ATLANTICO_BBOX["lng_max"]
    )


def get_municipio_centroid(municipio: str | None) -> tuple[float, float]:
    """Retorna el centroide geográfico de referencia para un municipio del Atlántico."""
    info = resolve_municipio(municipio)
    return (info.lat, info.lng)


def parse_cop_amount(value: Any) -> int | None:
    """Parsea montos en COP desde números o textos colombianos.

    Ejemplos soportados:
    - ``85000000`` -> ``85000000``
    - ``"$85.000.000"`` -> ``85000000``
    - ``"$ 85,5 millones"`` / ``"85.5M"`` -> ``85500000``
    - ``"COP 120.000.000"`` -> ``120000000``
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if math.isnan(value) or math.isinf(value) or value <= 0:
            return None
        return int(round(value))

    raw = str(value).strip()
    if not raw:
        return None

    clean = _strip_accents_lower(raw)
    clean = clean.replace("cop", "").replace("$", "").strip()

    # Detectar abreviaturas en millones (ej. "85M", "85.5 millones", "85,5 mill")
    mill_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:millones|millon|mill|m)\b", clean)
    if mill_match:
        num_str = mill_match.group(1).replace(",", ".")
        return int(round(float(num_str) * 1_000_000))

    # Detectar miles (ej. "450 mil", "450k")
    mil_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:mil|k)\b", clean)
    if mil_match:
        num_str = mil_match.group(1).replace(",", ".")
        return int(round(float(num_str) * 1_000))

    # Extraer secuencia numérica principal
    num_match = re.search(r"\d[\d.,\s]*\d|\d+", clean)
    if not num_match:
        return None
    token = num_match.group(0).replace(" ", "")

    # En Colombia es común usar puntos para miles ("85.000.000") y coma decimal (",00")
    if "." in token and "," in token:
        if token.rfind(",") > token.rfind("."):
            token = token.replace(".", "").replace(",", ".")
        else:
            token = token.replace(",", "")
    elif "." in token:
        parts = token.split(".")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3):
            token = "".join(parts)
    elif "," in token:
        parts = token.split(",")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3):
            token = "".join(parts)
        else:
            token = token.replace(",", ".")

    try:
        amount = float(token)
    except ValueError:
        return None
    return int(round(amount)) if amount > 0 else None


def parse_area_m2(value: Any) -> float | None:
    """Parsea un área en m² (también convierte hectáreas ``ha`` a m²)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if math.isnan(value) or math.isinf(value) or value <= 0:
            return None
        return round(float(value), 2)

    raw = str(value).strip()
    if not raw:
        return None
    clean = _strip_accents_lower(raw)

    multiplier = 1.0
    if re.search(r"\b(?:hectareas?|has?|ha)\b", clean):
        multiplier = 10_000.0

    num_match = re.search(r"\d[\d.,]*", clean)
    if not num_match:
        return None
    token = num_match.group(0)

    if "." in token and "," in token:
        if token.rfind(",") > token.rfind("."):
            token = token.replace(".", "").replace(",", ".")
        else:
            token = token.replace(",", "")
    elif "." in token:
        parts = token.split(".")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3 and int(parts[0]) >= 1):
            token = "".join(parts)
    elif "," in token:
        parts = token.split(",")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3):
            token = "".join(parts)
        else:
            token = token.replace(",", ".")

    try:
        area = float(token) * multiplier
    except ValueError:
        return None
    return round(area, 2) if area > 0 else None


def compute_precio_m2(precio_cop: int | float | None, area_m2: int | float | None) -> int | None:
    """Calcula ``precio_m2`` redondeado en COP/m²."""
    if not precio_cop or not area_m2 or precio_cop <= 0 or area_m2 <= 0:
        return None
    return int(round(float(precio_cop) / float(area_m2)))


def _parse_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    text = _strip_accents_lower(str(value).strip())
    if text in {"true", "1", "si", "yes", "y", "s", "disponible"}:
        return True
    if text in {"false", "0", "no", "n", "ninguna", ""}:
        return False
    return default


def _parse_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    if not text:
        return []
    # Soportar listas separadas por "|" o ";" en CSV
    sep = "|" if "|" in text else ";"
    return [part.strip() for part in text.split(sep) if part.strip()]


def _normalize_enum(value: Any, allowed: tuple[str, ...], aliases: dict[str, str], default: str) -> str:
    if value is None:
        return default
    key = slugify(str(value)).replace("-", "_")
    if key in allowed:
        return key
    if key in aliases:
        return aliases[key]
    return default


def detect_legal_red_flags(
    text: str,
    estado_juridico: str | None = None,
) -> list[dict[str, str]]:
    """Detecta alertas rojas jurídicas en título, descripción o notas de un terreno.

    Retorna una lista de diccionarios con ``code``, ``severity`` (``alto``/``medio``),
    ``matched_term`` y ``message``.
    """
    flags: list[dict[str, str]] = []
    seen_codes: set[str] = set()
    normalized_text = _strip_accents_lower(text or "")

    for rule in LEGAL_RED_FLAG_RULES:
        match = re.search(rule["pattern"], normalized_text)
        if match:
            code = rule["code"]
            if code not in seen_codes:
                seen_codes.add(code)
                flags.append(
                    {
                        "code": code,
                        "severity": rule["severity"],
                        "matched_term": match.group(0),
                        "message": rule["message"],
                    }
                )

    if estado_juridico == "derecho_posesion" and "sana_posesion" not in seen_codes:
        seen_codes.add("sana_posesion")
        flags.append(
            {
                "code": "sana_posesion",
                "severity": "alto",
                "matched_term": "derecho_posesion",
                "message": "Alerta roja jurídica: el predio figura como derecho de posesión y no como escritura pública.",
            }
        )
    elif estado_juridico == "desenglobe_en_tramite" and "desenglobe_pendiente" not in seen_codes:
        seen_codes.add("desenglobe_pendiente")
        flags.append(
            {
                "code": "desenglobe_pendiente",
                "severity": "medio",
                "matched_term": "desenglobe_en_tramite",
                "message": "Precaución jurídica: el predio se encuentra en trámite de desenglobe.",
            }
        )

    return flags


def load_zone_benchmarks(zonas_path: str | Path | None = None) -> dict[str, int]:
    """Carga precios promedio por m² por municipio desde ``data/zonas.json``.

    Combina con ``DEFAULT_ZONE_AVG_M2_COP`` para asegurar cobertura en los 23 municipios.
    """
    benchmarks = dict(DEFAULT_ZONE_AVG_M2_COP)
    if not zonas_path:
        return benchmarks

    path = Path(zonas_path)
    if not path.is_file():
        return benchmarks

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return benchmarks

    by_muni: dict[str, list[int]] = {}
    for zona in data.get("zonas", []):
        avg = zona.get("precio_m2_promedio")
        if not isinstance(avg, (int, float)) or avg <= 0:
            continue
        muni = resolve_municipio(zona.get("municipio") or zona.get("nombre"))
        by_muni.setdefault(muni.slug, []).append(int(round(avg)))

    for slug, values in by_muni.items():
        benchmarks[slug] = int(round(sum(values) / len(values)))

    return benchmarks


def explain_opportunity_score(
    lote: dict[str, Any],
    zone_avg_m2: int | float | None = None,
    zone_benchmarks: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Calcula y desglosa el puntaje de oportunidad (0-100) de un lote.

    Componentes:
    - Precio/m² relativo a la zona: 0–35 puntos
    - Seguridad jurídica y ausencia de alertas rojas: 0–30 puntos
    - Servicios públicos y vías de acceso: 0–20 puntos
    - Financiación directa y cercanía a Barranquilla: 0–15 puntos
    """
    muni_slug = resolve_municipio(lote.get("municipio")).slug
    benchmarks = zone_benchmarks or DEFAULT_ZONE_AVG_M2_COP
    ref_m2 = zone_avg_m2 or benchmarks.get(muni_slug) or benchmarks.get("atlantico", 200_000)

    precio_m2 = lote.get("precio_m2") or compute_precio_m2(
        lote.get("precio_cop"), lote.get("area_m2")
    )

    # 1. Precio relativo (0-35)
    if precio_m2 and ref_m2 and ref_m2 > 0:
        ratio = float(precio_m2) / float(ref_m2)
        if ratio <= 0.65:
            price_pts = 35.0
        elif ratio <= 1.0:
            # Interpolación lineal de 35 (ratio 0.65) a 22 (ratio 1.0)
            price_pts = 35.0 - ((ratio - 0.65) / 0.35) * 13.0
        elif ratio <= 1.6:
            # Interpolación lineal de 22 (ratio 1.0) a 4 (ratio 1.6)
            price_pts = 22.0 - ((ratio - 1.0) / 0.6) * 18.0
        else:
            price_pts = max(0.0, 4.0 - (ratio - 1.6) * 4.0)
    else:
        ratio = 1.0
        price_pts = 15.0

    # 2. Seguridad jurídica (0-30)
    estado = str(lote.get("estado_juridico", "verificar"))
    riesgo = str(lote.get("riesgo_juridico", "medio"))
    estado_base = {
        "matricula_independiente": 30.0,
        "escritura_publica": 28.0,
        "desenglobe_en_tramite": 16.0,
        "verificar": 12.0,
        "derecho_posesion": 3.0,
    }.get(estado, 12.0)

    riesgo_cap = {"bajo": 30.0, "medio": 18.0, "alto": 6.0}.get(riesgo, 18.0)
    legal_pts = min(estado_base, riesgo_cap)

    combined_text = " ".join(
        [
            str(lote.get("titulo", "")),
            str(lote.get("descripcion", "")),
        ]
    )
    red_flags = detect_legal_red_flags(combined_text, estado_juridico=estado)
    high_flags = sum(1 for f in red_flags if f["severity"] == "alto")
    if high_flags > 0:
        legal_pts = max(0.0, min(legal_pts, 6.0) - (high_flags - 1) * 2.0)

    # 3. Servicios públicos y vías (0-20)
    servicios = lote.get("servicios") if isinstance(lote.get("servicios"), dict) else {}
    agua_pts = {
        "disponible": 7.0,
        "en_gestion": 3.5,
        "pozo_o_tanque": 3.0,
        "no_confirmado": 1.0,
    }.get(str(servicios.get("agua", "no_confirmado")), 1.0)
    energia_pts = {
        "disponible": 6.0,
        "en_gestion": 3.0,
        "pozo_o_tanque": 1.5,
        "no_confirmado": 1.0,
    }.get(str(servicios.get("energia", "no_confirmado")), 1.0)
    vias_pts = {
        "pavimentada": 4.0,
        "placa_huella": 2.5,
        "destapada": 1.0,
        "no_confirmado": 1.0,
    }.get(str(servicios.get("vias", "no_confirmado")), 1.0)
    gas_pts = {
        "disponible": 3.0,
        "en_gestion": 1.5,
        "pozo_o_tanque": 1.0,
        "no_confirmado": 0.5,
    }.get(str(servicios.get("gas", "no_confirmado")), 0.5)
    services_pts = agua_pts + energia_pts + vias_pts + gas_pts

    # 4. Accesibilidad financiera y ubicación (0-15)
    fin_pts = 0.0
    if bool(lote.get("financiacion_directa")):
        fin_pts += 8.0
        cuota = lote.get("cuota_inicial_pct")
        if isinstance(cuota, (int, float)) and 0 < cuota <= 20:
            fin_pts += 2.0
        elif isinstance(cuota, (int, float)) and cuota <= 30:
            fin_pts += 1.0

    tiempo = lote.get("tiempo_barranquilla_min")
    if isinstance(tiempo, (int, float)):
        if tiempo <= 25:
            loc_pts = 5.0
        elif tiempo <= 40:
            loc_pts = 4.0
        elif tiempo <= 55:
            loc_pts = 3.0
        elif tiempo <= 75:
            loc_pts = 2.0
        else:
            loc_pts = 1.0
    else:
        loc_pts = 2.0

    access_pts = min(15.0, fin_pts + loc_pts)
    total = int(round(max(0.0, min(100.0, price_pts + legal_pts + services_pts + access_pts))))

    return {
        "score": total,
        "price_vs_zone_ratio": round(ratio, 3),
        "zone_avg_m2_cop": int(ref_m2),
        "components": {
            "precio_relativo": round(price_pts, 1),
            "seguridad_juridica": round(legal_pts, 1),
            "servicios_y_vias": round(services_pts, 1),
            "financiacion_y_ubicacion": round(access_pts, 1),
        },
        "red_flags_count": len(red_flags),
    }


def compute_opportunity_score(
    lote: dict[str, Any],
    zone_avg_m2: int | float | None = None,
    zone_benchmarks: dict[str, int] | None = None,
) -> int:
    """Calcula el puntaje de oportunidad (0-100) para un terreno."""
    return int(
        explain_opportunity_score(
            lote, zone_avg_m2=zone_avg_m2, zone_benchmarks=zone_benchmarks
        )["score"]
    )


def _infer_tipo_suelo(raw_value: Any, text: str) -> str:
    aliases = {
        "urbana": "urbano",
        "residencial": "urbano",
        "urbanizable": "expansion",
        "expansion_urbana": "expansion",
        "parcelacion": "campestre",
        "condominio": "campestre",
        "finca": "rural",
        "agropecuario": "rural",
        "industrial": "comercial",
        "logistico": "comercial",
        "bodega": "comercial",
    }
    if raw_value:
        normalized = _normalize_enum(raw_value, ALLOWED_TIPO_SUELO, aliases, "")
        if normalized:
            return normalized

    low = _strip_accents_lower(text)
    if any(k in low for k in ("campestre", "parcelacion", "condominio", "playa", "ecologico")):
        return "campestre"
    if any(k in low for k in ("comercial", "industrial", "logistico", "bodega", "zona franca")):
        return "comercial"
    if any(k in low for k in ("expansion", "proyecto urbano", "urbanizacion")):
        return "expansion"
    if any(k in low for k in ("rural", "finca", "hectarea", "agro")):
        return "rural"
    return "urbano"


def _infer_estado_juridico(raw_value: Any, text: str, red_flags: list[dict[str, str]]) -> str:
    aliases = {
        "escritura": "escritura_publica",
        "escritura_al_dia": "escritura_publica",
        "escritura_individual": "matricula_independiente",
        "matricula": "matricula_independiente",
        "folio_independiente": "matricula_independiente",
        "desenglobe": "desenglobe_en_tramite",
        "en_tramite": "desenglobe_en_tramite",
        "posesion": "derecho_posesion",
        "sana_posesion": "derecho_posesion",
        "carta_venta": "derecho_posesion",
        "sin_escritura": "derecho_posesion",
        "por_verificar": "verificar",
        "desconocido": "verificar",
    }
    if raw_value:
        normalized = _normalize_enum(raw_value, ALLOWED_ESTADO_JURIDICO, aliases, "")
        if normalized:
            return normalized

    flag_codes = {f["code"] for f in red_flags}
    if flag_codes & {"sana_posesion", "carta_venta", "sin_escritura", "falsa_tradicion"}:
        return "derecho_posesion"
    if "desenglobe_pendiente" in flag_codes:
        return "desenglobe_en_tramite"

    low = _strip_accents_lower(text)
    if "matricula independiente" in low or "escritura individual" in low:
        return "matricula_independiente"
    if "escritura publica" in low or "escrituras al dia" in low or "con escritura" in low:
        return "escritura_publica"
    return "verificar"


def _derive_riesgo_juridico(
    raw_value: Any,
    estado_juridico: str,
    red_flags: list[dict[str, str]],
) -> str:
    aliases = {
        "low": "bajo",
        "seguro": "bajo",
        "medium": "medio",
        "moderado": "medio",
        "high": "alto",
        "critico": "alto",
    }
    explicit = _normalize_enum(raw_value, ALLOWED_RIESGO_JURIDICO, aliases, "") if raw_value else ""

    # Las alertas rojas de severidad alta o derecho de posesión siempre elevan el riesgo a "alto".
    if estado_juridico == "derecho_posesion" or any(f["severity"] == "alto" for f in red_flags):
        return "alto"

    if estado_juridico in {"desenglobe_en_tramite", "verificar"} or any(
        f["severity"] == "medio" for f in red_flags
    ):
        return "alto" if explicit == "alto" else "medio"

    return explicit or "bajo"


def _normalize_servicio(value: Any, is_vias: bool = False) -> str:
    if is_vias:
        aliases = {
            "asfalto": "pavimentada",
            "pavimento": "pavimentada",
            "via_pavimentada": "pavimentada",
            "concreto": "pavimentada",
            "si": "pavimentada",
            "placahuella": "placa_huella",
            "afirmado": "destapada",
            "trocha": "destapada",
            "sin_pavimentar": "destapada",
            "no": "destapada",
        }
        return _normalize_enum(value, ALLOWED_VIAS_ESTADO, aliases, "no_confirmado")

    aliases = {
        "si": "disponible",
        "true": "disponible",
        "1": "disponible",
        "conectado": "disponible",
        "acueducto": "disponible",
        "red": "disponible",
        "tramite": "en_gestion",
        "factibilidad": "en_gestion",
        "proyecto": "en_gestion",
        "pozo": "pozo_o_tanque",
        "tanque": "pozo_o_tanque",
        "carrotanque": "pozo_o_tanque",
        "alberca": "pozo_o_tanque",
        "no": "no_confirmado",
        "false": "no_confirmado",
        "0": "no_confirmado",
    }
    return _normalize_enum(value, ALLOWED_SERVICIO_ESTADO, aliases, "no_confirmado")


def _generate_stable_id(titulo: str, municipio_slug: str, url: str, precio_cop: int) -> str:
    seed = f"{municipio_slug}|{slugify(titulo)}|{url.strip().lower()}|{precio_cop}"
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:8]
    return f"lote-{municipio_slug[:6]}-{digest}"


def _clean_https_url(url: Any, fallback_muni: str = "Atlántico") -> str:
    raw = str(url or "").strip()
    if raw.startswith("http://"):
        raw = "https://" + raw[len("http://") :]
    parsed = urlparse(raw)
    if parsed.scheme == "https" and parsed.netloc and "." in parsed.netloc:
        return raw
    # Fallback limpio a búsqueda de FincaRaíz si la fila de usuario no trajo URL
    muni = resolve_municipio(fallback_muni)
    if muni.slug == "atlantico":
        return "https://www.fincaraiz.com.co/venta/lotes/atlantico"
    return f"https://www.fincaraiz.com.co/venta/lotes/{muni.slug}/atlantico"


def normalize_listing(
    raw: dict[str, Any],
    zone_benchmarks: dict[str, int] | None = None,
    default_id: str | None = None,
    include_score: bool = True,
) -> dict[str, Any]:
    """Normaliza un registro heterogéneo al esquema canónico de ``data/lotes.json``.

    Calcula automáticamente ``precio_m2``, detecta alertas rojas jurídicas,
    valida las coordenadas en el bounding box del Atlántico y calcula
    ``opportunity_score`` (0-100).
    """
    titulo = str(
        raw.get("titulo")
        or raw.get("title")
        or raw.get("nombre")
        or "Lote en venta en Atlántico"
    ).strip()
    descripcion = str(raw.get("descripcion") or raw.get("description") or "").strip()
    muni_info = resolve_municipio(
        raw.get("municipio") or raw.get("city") or raw.get("ciudad") or raw.get("zona")
    )
    sector = str(raw.get("sector") or raw.get("barrio") or raw.get("vereda") or muni_info.corredor).strip()

    precio_cop = parse_cop_amount(raw.get("precio_cop") or raw.get("precio") or raw.get("price")) or 0
    area_m2 = parse_area_m2(raw.get("area_m2") or raw.get("area") or raw.get("superficie")) or 0.0
    if area_m2 and area_m2.is_integer():
        area_m2_out: int | float = int(area_m2)
    else:
        area_m2_out = area_m2

    precio_m2 = compute_precio_m2(precio_cop, area_m2) or parse_cop_amount(raw.get("precio_m2")) or 0

    # Coordenadas y validación geográfica en Atlántico
    raw_lat = raw.get("lat") if raw.get("lat") is not None else raw.get("latitude")
    raw_lng = raw.get("lng") if raw.get("lng") is not None else raw.get("lon", raw.get("longitude"))
    alertas = _parse_str_list(raw.get("alertas"))

    if is_within_atlantico(raw_lat, raw_lng):
        lat = round(float(raw_lat), 6)
        lng = round(float(raw_lng), 6)
    else:
        lat, lng = muni_info.lat, muni_info.lng
        if raw_lat not in (None, "") or raw_lng not in (None, ""):
            geo_msg = (
                f"Coordenadas originales ({raw_lat}, {raw_lng}) fuera del Atlántico; "
                f"se ajustó al centroide de {muni_info.nombre}."
            )
        else:
            geo_msg = f"Coordenadas aproximadas al centro de {muni_info.nombre}; verificar ubicación exacta."
        if geo_msg not in alertas:
            alertas.append(geo_msg)

    # Servicios públicos (acepta dict anidado o columnas planas de CSV)
    raw_servicios = raw.get("servicios") if isinstance(raw.get("servicios"), dict) else {}
    servicios = {
        "agua": _normalize_servicio(raw_servicios.get("agua", raw.get("agua"))),
        "energia": _normalize_servicio(
            raw_servicios.get("energia", raw.get("energia", raw.get("luz")))
        ),
        "gas": _normalize_servicio(raw_servicios.get("gas", raw.get("gas"))),
        "vias": _normalize_servicio(
            raw_servicios.get("vias", raw.get("vias")), is_vias=True
        ),
    }

    combined_text = " ".join(
        [
            titulo,
            descripcion,
            str(raw.get("estado_juridico", "")),
        ]
    )
    red_flags = detect_legal_red_flags(combined_text)
    estado_juridico = _infer_estado_juridico(raw.get("estado_juridico"), combined_text, red_flags)
    # Re-evaluar por si estado_juridico explícito dispara una alerta adicional
    red_flags = detect_legal_red_flags(combined_text, estado_juridico=estado_juridico)
    riesgo_juridico = _derive_riesgo_juridico(raw.get("riesgo_juridico"), estado_juridico, red_flags)

    for flag in red_flags:
        if flag["message"] not in alertas:
            alertas.append(flag["message"])

    tipo_suelo = _infer_tipo_suelo(raw.get("tipo_suelo"), f"{titulo} {descripcion} {sector}")
    financiacion_directa = _parse_bool(raw.get("financiacion_directa"), default=False)
    if not financiacion_directa and re.search(
        r"financiacion\s+directa|cuotas\s+sin\s+interes|credito\s+directo",
        _strip_accents_lower(f"{titulo} {descripcion}"),
    ):
        financiacion_directa = True

    raw_cuota = raw.get("cuota_inicial_pct")
    cuota_inicial_pct: int | None
    try:
        cuota_val = int(round(float(raw_cuota))) if raw_cuota not in (None, "") else None
        cuota_inicial_pct = cuota_val if cuota_val is not None and 0 <= cuota_val <= 100 else None
    except (TypeError, ValueError):
        cuota_inicial_pct = None
    if cuota_inicial_pct is None and financiacion_directa:
        cuota_inicial_pct = 20

    raw_tiempo = raw.get("tiempo_barranquilla_min")
    try:
        tiempo_baq = int(round(float(raw_tiempo))) if raw_tiempo not in (None, "") else None
    except (TypeError, ValueError):
        tiempo_baq = None
    if tiempo_baq is None or tiempo_baq < 0:
        tiempo_baq = DEFAULT_TRAVEL_MIN_BAQ.get(muni_info.slug, 45)

    fuente = str(raw.get("fuente") or raw.get("source") or "Usuario / CSV").strip()
    url = _clean_https_url(raw.get("url") or raw.get("link"), fallback_muni=muni_info.nombre)
    tipo_dato = _normalize_enum(
        raw.get("tipo_dato"),
        ALLOWED_TIPO_DATO,
        {"anuncio": "listado_real", "portal": "listado_real", "proyecto": "proyecto_loteo"},
        "listado_real",
    )
    destacados = _parse_str_list(raw.get("destacados"))

    lote_id = str(raw.get("id") or default_id or _generate_stable_id(titulo, muni_info.slug, url, precio_cop)).strip()

    normalized: dict[str, Any] = {
        "id": lote_id,
        "titulo": titulo,
        "municipio": muni_info.nombre,
        "sector": sector,
        "lat": lat,
        "lng": lng,
        "precio_cop": precio_cop,
        "area_m2": area_m2_out,
        "precio_m2": precio_m2,
        "tipo_suelo": tipo_suelo,
        "servicios": servicios,
        "estado_juridico": estado_juridico,
        "riesgo_juridico": riesgo_juridico,
        "financiacion_directa": financiacion_directa,
        "cuota_inicial_pct": cuota_inicial_pct,
        "tiempo_barranquilla_min": tiempo_baq,
        "fuente": fuente,
        "url": url,
        "tipo_dato": tipo_dato,
        "destacados": destacados,
        "alertas": alertas,
        "descripcion": descripcion or f"Terreno ubicado en {sector}, {muni_info.nombre} ({muni_info.corredor}).",
    }

    if include_score:
        normalized["opportunity_score"] = compute_opportunity_score(
            normalized, zone_benchmarks=zone_benchmarks
        )

    return normalized


def _canonicalize_url(url: str) -> str:
    """Normaliza una URL removiendo parámetros de tracking y barras finales."""
    if not url:
        return ""
    parsed = urlparse(url.strip())
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parsed.path.rstrip("/")
    query_items = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_QUERY_PARAMS
    ]
    query_items.sort()
    return urlunparse(("https", netloc, path, "", urlencode(query_items), ""))


def _is_generic_search_url(canonical_url: str) -> bool:
    """Detecta si una URL corresponde a una página genérica de resultados de búsqueda."""
    if not canonical_url:
        return True
    parsed = urlparse(canonical_url)
    path = parsed.path.lower()
    # Si la URL tiene un ID numérico largo o slug específico de anuncio, es específica
    if re.search(r"/\d{5,}|mco-\d+|inmueble/|proyecto/", path):
        return False
    # Patrones de páginas de listado general por municipio
    generic_patterns = (
        r"^/venta/lotes/[a-z0-9-]+(?:/[a-z0-9-]+)?$",
        r"^/lotes?/venta/[a-z0-9-]+(?:/[a-z0-9-]+)?$",
        r"^/(?:inmuebles/)?terrenos-(?:y-)?lotes/venta/atlantico(?:/[a-z0-9-]+)?$",
        r"^/s/[a-z0-9-]+/(?:campo|lote)/venta$",
        r"^/venta/[a-z0-9-]+(?:/[a-z0-9-]+)*/lote$",
        r"^/venta/lote/[a-z0-9-]+$",
    )
    return any(re.match(pat, path) for pat in generic_patterns)


def _title_tokens(title: str) -> set[str]:
    stopwords = {"en", "de", "la", "el", "los", "las", "del", "con", "por", "para", "lote", "terreno", "venta"}
    tokens = set(re.findall(r"[a-z0-9]{2,}", _strip_accents_lower(title)))
    return tokens - stopwords or tokens


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _richness_score(lote: dict[str, Any]) -> int:
    """Puntaje interno de completitud de datos para elegir el mejor registro al deduplicar."""
    score = 0
    if lote.get("tipo_dato") == "listado_real":
        score += 4
    elif lote.get("tipo_dato") == "proyecto_loteo":
        score += 3
    if lote.get("descripcion"):
        score += min(5, len(str(lote["descripcion"])) // 40)
    score += len(lote.get("destacados") or [])
    score += len(lote.get("alertas") or [])
    servicios = lote.get("servicios") if isinstance(lote.get("servicios"), dict) else {}
    score += sum(1 for v in servicios.values() if v and v != "no_confirmado")
    if lote.get("estado_juridico") not in (None, "verificar"):
        score += 2
    if not _is_generic_search_url(_canonicalize_url(str(lote.get("url", "")))):
        score += 3
    return score


def _merge_pair(primary: dict[str, Any], secondary: dict[str, Any]) -> dict[str, Any]:
    """Fusiona metadatos complementarios de un duplicado descartado dentro del primario."""
    merged = dict(primary)
    for list_field in ("destacados", "alertas"):
        combined: list[str] = list(merged.get(list_field) or [])
        for item in secondary.get(list_field) or []:
            if item not in combined:
                combined.append(item)
        merged[list_field] = combined

    if isinstance(merged.get("servicios"), dict) and isinstance(secondary.get("servicios"), dict):
        merged_srv = dict(merged["servicios"])
        for k, v in secondary["servicios"].items():
            if merged_srv.get(k) in (None, "", "no_confirmado") and v not in (None, "", "no_confirmado"):
                merged_srv[k] = v
        merged["servicios"] = merged_srv

    # Preservar el mayor riesgo jurídico detectado entre ambas fuentes
    risk_order = {"bajo": 0, "medio": 1, "alto": 2}
    r1 = risk_order.get(str(merged.get("riesgo_juridico", "medio")), 1)
    r2 = risk_order.get(str(secondary.get("riesgo_juridico", "medio")), 1)
    if r2 > r1:
        merged["riesgo_juridico"] = secondary["riesgo_juridico"]

    return merged


def _are_near_duplicates(
    a: dict[str, Any],
    b: dict[str, Any],
    coord_tolerance_deg: float,
    price_tolerance_pct: float,
    area_tolerance_pct: float,
) -> bool:
    if resolve_municipio(a.get("municipio")).slug != resolve_municipio(b.get("municipio")).slug:
        return False

    p_a, p_b = float(a.get("precio_cop") or 0), float(b.get("precio_cop") or 0)
    ar_a, ar_b = float(a.get("area_m2") or 0), float(b.get("area_m2") or 0)
    if p_a <= 0 or p_b <= 0 or ar_a <= 0 or ar_b <= 0:
        return False

    price_diff = abs(p_a - p_b) / max(p_a, p_b)
    area_diff = abs(ar_a - ar_b) / max(ar_a, ar_b)
    if price_diff > price_tolerance_pct or area_diff > area_tolerance_pct:
        return False

    # Coincidencia por título similar o cercanía geográfica + sector
    sim = _jaccard(_title_tokens(str(a.get("titulo", ""))), _title_tokens(str(b.get("titulo", ""))))
    if sim >= 0.65:
        return True

    lat_a, lng_a = a.get("lat"), a.get("lng")
    lat_b, lng_b = b.get("lat"), b.get("lng")
    if is_within_atlantico(lat_a, lng_a) and is_within_atlantico(lat_b, lng_b):
        if abs(float(lat_a) - float(lat_b)) <= coord_tolerance_deg and abs(
            float(lng_a) - float(lng_b)
        ) <= coord_tolerance_deg:
            if sim >= 0.35 or slugify(str(a.get("sector", ""))) == slugify(str(b.get("sector", ""))):
                return True

    return False


def deduplicate_listings(
    listings: list[dict[str, Any]],
    coord_tolerance_deg: float = 0.0015,
    price_tolerance_pct: float = 0.05,
    area_tolerance_pct: float = 0.05,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Elimina lotes duplicados de múltiples fuentes conservando el registro más completo.

    Retorna ``(unicos, duplicados_removidos)``.
    """
    unique: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []

    for item in listings:
        item_url = _canonicalize_url(str(item.get("url", "")))
        item_url_specific = bool(item_url) and not _is_generic_search_url(item_url)
        item_fp = (
            resolve_municipio(item.get("municipio")).slug,
            slugify(str(item.get("titulo", ""))),
            int(item.get("precio_cop") or 0),
            round(float(item.get("area_m2") or 0), 1),
        )

        match_idx: int | None = None
        for idx, existing in enumerate(unique):
            if item.get("id") and existing.get("id") and item["id"] == existing["id"]:
                match_idx = idx
                break

            existing_url = _canonicalize_url(str(existing.get("url", "")))
            if item_url_specific and existing_url == item_url:
                match_idx = idx
                break

            existing_fp = (
                resolve_municipio(existing.get("municipio")).slug,
                slugify(str(existing.get("titulo", ""))),
                int(existing.get("precio_cop") or 0),
                round(float(existing.get("area_m2") or 0), 1),
            )
            if item_fp == existing_fp:
                match_idx = idx
                break

            if _are_near_duplicates(
                existing,
                item,
                coord_tolerance_deg=coord_tolerance_deg,
                price_tolerance_pct=price_tolerance_pct,
                area_tolerance_pct=area_tolerance_pct,
            ):
                match_idx = idx
                break

        if match_idx is None:
            unique.append(dict(item))
        else:
            existing = unique[match_idx]
            if _richness_score(item) > _richness_score(existing):
                unique[match_idx] = _merge_pair(item, existing)
                duplicates.append(existing)
            else:
                unique[match_idx] = _merge_pair(existing, item)
                duplicates.append(item)

    return unique, duplicates


def export_listings_to_csv(listings: list[dict[str, Any]], output_path: str | Path) -> Path:
    """Exporta una lista de terrenos a CSV UTF-8 listo para Excel/Sheets."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CSV_COLUMNS))
        writer.writeheader()
        for lote in listings:
            servicios = lote.get("servicios") if isinstance(lote.get("servicios"), dict) else {}
            row = {
                "id": lote.get("id", ""),
                "titulo": lote.get("titulo", ""),
                "municipio": lote.get("municipio", ""),
                "sector": lote.get("sector", ""),
                "lat": lote.get("lat", ""),
                "lng": lote.get("lng", ""),
                "precio_cop": lote.get("precio_cop", ""),
                "area_m2": lote.get("area_m2", ""),
                "precio_m2": lote.get("precio_m2", ""),
                "tipo_suelo": lote.get("tipo_suelo", ""),
                "agua": servicios.get("agua", "no_confirmado"),
                "energia": servicios.get("energia", "no_confirmado"),
                "gas": servicios.get("gas", "no_confirmado"),
                "vias": servicios.get("vias", "no_confirmado"),
                "estado_juridico": lote.get("estado_juridico", "verificar"),
                "riesgo_juridico": lote.get("riesgo_juridico", "medio"),
                "financiacion_directa": "si" if lote.get("financiacion_directa") else "no",
                "cuota_inicial_pct": "" if lote.get("cuota_inicial_pct") is None else lote["cuota_inicial_pct"],
                "tiempo_barranquilla_min": lote.get("tiempo_barranquilla_min", ""),
                "fuente": lote.get("fuente", ""),
                "url": lote.get("url", ""),
                "tipo_dato": lote.get("tipo_dato", "listado_real"),
                "destacados": " | ".join(lote.get("destacados") or []),
                "alertas": " | ".join(lote.get("alertas") or []),
                "descripcion": lote.get("descripcion", ""),
                "opportunity_score": lote.get("opportunity_score", ""),
            }
            writer.writerow(row)
    return out


def import_listings_from_csv(
    csv_path: str | Path,
    zone_benchmarks: dict[str, int] | None = None,
    include_score: bool = True,
) -> list[dict[str, Any]]:
    """Importa y normaliza terrenos desde un CSV (soporta coma o punto y coma)."""
    path = Path(csv_path)
    content = path.read_text(encoding="utf-8-sig")
    if not content.strip():
        return []

    first_line = content.splitlines()[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","

    reader = csv.DictReader(content.splitlines(), delimiter=delimiter)
    results: list[dict[str, Any]] = []
    for row in reader:
        if not row or not any(str(v or "").strip() for v in row.values()):
            continue
        cleaned_row = {
            slugify(str(k)).replace("-", "_"): (v.strip() if isinstance(v, str) else v)
            for k, v in row.items()
            if k is not None
        }
        results.append(
            normalize_listing(
                cleaned_row,
                zone_benchmarks=zone_benchmarks,
                include_score=include_score,
            )
        )
    return results


def load_catalog_json(json_path: str | Path) -> dict[str, Any]:
    """Carga un archivo JSON de catálogo ``data/lotes.json``."""
    path = Path(json_path)
    return json.loads(path.read_text(encoding="utf-8"))


def save_catalog_json(catalog: dict[str, Any], json_path: str | Path) -> Path:
    """Guarda un catálogo de lotes en JSON formateado UTF-8."""
    path = Path(json_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def merge_into_catalog(
    existing_lotes: list[dict[str, Any]],
    incoming_lotes: list[dict[str, Any]],
    zone_benchmarks: dict[str, int] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Fusiona lotes nuevos con el catálogo existente aplicando normalización y deduplicación."""
    normalized_incoming = [
        normalize_listing(item, zone_benchmarks=zone_benchmarks, include_score=True)
        for item in incoming_lotes
    ]
    combined = list(existing_lotes) + normalized_incoming
    unique, duplicates = deduplicate_listings(combined)

    # Recalcular puntaje sobre el conjunto resultante
    for lote in unique:
        lote["opportunity_score"] = compute_opportunity_score(
            lote, zone_benchmarks=zone_benchmarks
        )

    stats = {
        "existing_count": len(existing_lotes),
        "incoming_count": len(incoming_lotes),
        "duplicates_removed": len(duplicates),
        "final_count": len(unique),
        "net_added": len(unique) - len(existing_lotes),
    }
    return unique, stats
