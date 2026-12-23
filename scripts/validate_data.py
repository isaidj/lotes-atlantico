#!/usr/bin/env python3
"""Validador estricto de integridad para los datos de Lotes Atlántico.

Verifica esquema, tipos, enumeraciones permitidas, coordenadas dentro del
bounding box del Atlántico (lat 10.20..11.12, lng -75.30..-74.70), consistencia
aritmética ``precio_m2 ≈ precio_cop / area_m2``, unicidad de IDs y URLs bien
formadas con esquema ``https://`` para:
- ``data/lotes.json``
- ``data/zonas.json``
- ``data/legal_financial.json``

Uso:
    python3 scripts/validate_data.py
    python3 scripts/validate_data.py --data-dir /ruta/a/data --strict
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scraper.normalize import (
    ALLOWED_ESTADO_JURIDICO,
    ALLOWED_RIESGO_JURIDICO,
    ALLOWED_SERVICIO_ESTADO,
    ALLOWED_TIPO_DATO,
    ALLOWED_TIPO_SUELO,
    ALLOWED_VIAS_ESTADO,
    ATLANTICO_BBOX,
    is_within_atlantico,
)

ALLOWED_PRIORIDADES = ("critica", "alta", "media", "baja")
EXPECTED_PORTAL_KEYS = (
    "fincaraiz",
    "metrocuadrado",
    "mercadolibre",
    "properati",
    "ciencuadras",
)


@dataclass
class ValidationResult:
    """Resultado estructurado de la validación de un archivo o conjunto de archivos."""

    target: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    items_checked: int = 0

    @property
    def is_valid(self) -> bool:
        return len(self.errors) == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "is_valid": self.is_valid,
            "items_checked": self.items_checked,
            "errors": self.errors,
            "warnings": self.warnings,
        }


def _is_number(val: Any) -> bool:
    if isinstance(val, bool):
        return False
    return isinstance(val, (int, float)) and not math.isnan(val) and not math.isinf(val)


def _is_non_empty_str(val: Any) -> bool:
    return isinstance(val, str) and bool(val.strip())


def is_valid_https_url(url: Any) -> bool:
    """Verifica que la cadena sea una URL bien formada con esquema ``https://``."""
    if not isinstance(url, str):
        return False
    stripped = url.strip()
    if not stripped or any(ch.isspace() for ch in stripped):
        return False
    parsed = urlparse(stripped)
    return (
        parsed.scheme == "https"
        and bool(parsed.netloc)
        and "." in parsed.netloc
        and not parsed.netloc.startswith(".")
        and not parsed.netloc.endswith(".")
    )


def _check_str_list(val: Any, ctx: str, errors: list[str], allow_empty: bool = True) -> None:
    if not isinstance(val, list):
        errors.append(f"{ctx}: debe ser una lista de cadenas.")
        return
    if not allow_empty and len(val) == 0:
        errors.append(f"{ctx}: la lista no puede estar vacía.")
    for idx, item in enumerate(val):
        if not _is_non_empty_str(item):
            errors.append(f"{ctx}[{idx}]: debe ser una cadena no vacía.")


def validate_lotes_data(data: Any, target: str = "data/lotes.json") -> ValidationResult:
    """Valida la estructura y consistencia de ``data/lotes.json``."""
    res = ValidationResult(target=target)
    if not isinstance(data, dict):
        res.errors.append("La raíz debe ser un objeto JSON.")
        return res

    metadata = data.get("metadata")
    if not isinstance(metadata, dict):
        res.errors.append("Falta el objeto 'metadata' en la raíz.")
    else:
        for req in ("updated_at", "region", "currency"):
            if not _is_non_empty_str(metadata.get(req)):
                res.errors.append(f"metadata.{req}: requerido y debe ser cadena no vacía.")
        if metadata.get("currency") and metadata.get("currency") != "COP":
            res.warnings.append(f"metadata.currency es '{metadata.get('currency')}' (se esperaba 'COP').")

    lotes = data.get("lotes")
    if not isinstance(lotes, list) or len(lotes) == 0:
        res.errors.append("'lotes' debe ser una lista no vacía.")
        return res

    seen_ids: set[str] = set()
    res.items_checked = len(lotes)

    for idx, lote in enumerate(lotes):
        prefix = f"lotes[{idx}]"
        if not isinstance(lote, dict):
            res.errors.append(f"{prefix}: cada lote debe ser un objeto JSON.")
            continue

        lote_id = lote.get("id")
        if not _is_non_empty_str(lote_id):
            res.errors.append(f"{prefix}.id: requerido y debe ser cadena no vacía.")
        else:
            prefix = f"lotes[{idx}]({lote_id})"
            if lote_id in seen_ids:
                res.errors.append(f"{prefix}: ID duplicado '{lote_id}'.")
            seen_ids.add(lote_id)

        for str_field in ("titulo", "municipio", "sector", "fuente", "descripcion"):
            if not _is_non_empty_str(lote.get(str_field)):
                res.errors.append(f"{prefix}.{str_field}: requerido y debe ser cadena no vacía.")

        # Coordenadas dentro del Atlántico
        lat, lng = lote.get("lat"), lote.get("lng")
        if not _is_number(lat) or not _is_number(lng):
            res.errors.append(f"{prefix}: 'lat' y 'lng' deben ser números válidos.")
        elif not is_within_atlantico(lat, lng):
            res.errors.append(
                f"{prefix}: coordenadas ({lat}, {lng}) fuera del Atlántico "
                f"(lat {ATLANTICO_BBOX['lat_min']}..{ATLANTICO_BBOX['lat_max']}, "
                f"lng {ATLANTICO_BBOX['lng_min']}..{ATLANTICO_BBOX['lng_max']})."
            )

        # Precios, área y consistencia precio_m2 ≈ precio_cop / area_m2
        precio = lote.get("precio_cop")
        area = lote.get("area_m2")
        pm2 = lote.get("precio_m2")

        if not _is_number(precio) or precio <= 0:
            res.errors.append(f"{prefix}.precio_cop: debe ser número positivo.")
        if not _is_number(area) or area <= 0:
            res.errors.append(f"{prefix}.area_m2: debe ser número positivo.")
        if not _is_number(pm2) or pm2 <= 0:
            res.errors.append(f"{prefix}.precio_m2: debe ser número positivo.")

        if _is_number(precio) and precio > 0 and _is_number(area) and area > 0 and _is_number(pm2) and pm2 > 0:
            expected_pm2 = precio / area
            rel_diff = abs(pm2 - expected_pm2) / expected_pm2
            abs_diff = abs(pm2 - expected_pm2)
            if rel_diff > 0.03 and abs_diff > 1000:
                res.errors.append(
                    f"{prefix}.precio_m2 ({pm2}) inconsistente con precio_cop/area_m2 "
                    f"({expected_pm2:.1f}, diferencia {rel_diff * 100:.1f}%)."
                )

        # Enums
        if lote.get("tipo_suelo") not in ALLOWED_TIPO_SUELO:
            res.errors.append(
                f"{prefix}.tipo_suelo='{lote.get('tipo_suelo')}' inválido. "
                f"Permitidos: {ALLOWED_TIPO_SUELO}."
            )
        if lote.get("estado_juridico") not in ALLOWED_ESTADO_JURIDICO:
            res.errors.append(
                f"{prefix}.estado_juridico='{lote.get('estado_juridico')}' inválido. "
                f"Permitidos: {ALLOWED_ESTADO_JURIDICO}."
            )
        if lote.get("riesgo_juridico") not in ALLOWED_RIESGO_JURIDICO:
            res.errors.append(
                f"{prefix}.riesgo_juridico='{lote.get('riesgo_juridico')}' inválido. "
                f"Permitidos: {ALLOWED_RIESGO_JURIDICO}."
            )
        if lote.get("tipo_dato") not in ALLOWED_TIPO_DATO:
            res.errors.append(
                f"{prefix}.tipo_dato='{lote.get('tipo_dato')}' inválido. "
                f"Permitidos: {ALLOWED_TIPO_DATO}."
            )

        # Consistencia legal básica
        if lote.get("estado_juridico") == "derecho_posesion" and lote.get("riesgo_juridico") == "bajo":
            res.errors.append(
                f"{prefix}: un lote con estado_juridico='derecho_posesion' no puede tener riesgo_juridico='bajo'."
            )

        # Servicios
        servicios = lote.get("servicios")
        if not isinstance(servicios, dict):
            res.errors.append(f"{prefix}.servicios: debe ser un objeto con agua, energia, gas y vias.")
        else:
            for srv in ("agua", "energia", "gas"):
                if servicios.get(srv) not in ALLOWED_SERVICIO_ESTADO:
                    res.errors.append(
                        f"{prefix}.servicios.{srv}='{servicios.get(srv)}' inválido. "
                        f"Permitidos: {ALLOWED_SERVICIO_ESTADO}."
                    )
            if servicios.get("vias") not in ALLOWED_VIAS_ESTADO:
                res.errors.append(
                    f"{prefix}.servicios.vias='{servicios.get('vias')}' inválido. "
                    f"Permitidos: {ALLOWED_VIAS_ESTADO}."
                )

        # Financiación y tiempo
        if not isinstance(lote.get("financiacion_directa"), bool):
            res.errors.append(f"{prefix}.financiacion_directa: debe ser booleano (true/false).")

        cuota = lote.get("cuota_inicial_pct")
        if cuota is not None:
            if not _is_number(cuota) or not (0 <= cuota <= 100):
                res.errors.append(f"{prefix}.cuota_inicial_pct: debe ser null o número entre 0 y 100.")

        tiempo = lote.get("tiempo_barranquilla_min")
        if not _is_number(tiempo) or tiempo < 0 or tiempo > 240:
            res.errors.append(
                f"{prefix}.tiempo_barranquilla_min: debe ser número entre 0 y 240 minutos."
            )

        # URL HTTPS
        if not is_valid_https_url(lote.get("url")):
            res.errors.append(f"{prefix}.url='{lote.get('url')}' debe ser una URL https:// válida.")

        # Listas de strings
        _check_str_list(lote.get("destacados"), f"{prefix}.destacados", res.errors, allow_empty=True)
        _check_str_list(lote.get("alertas"), f"{prefix}.alertas", res.errors, allow_empty=True)

    return res


def validate_zonas_data(data: Any, target: str = "data/zonas.json") -> ValidationResult:
    """Valida la estructura y consistencia de ``data/zonas.json``."""
    res = ValidationResult(target=target)
    if not isinstance(data, dict):
        res.errors.append("La raíz debe ser un objeto JSON.")
        return res

    metadata = data.get("metadata")
    if not isinstance(metadata, dict):
        res.errors.append("Falta el objeto 'metadata' en la raíz.")
    else:
        for req in ("updated_at", "region"):
            if not _is_non_empty_str(metadata.get(req)):
                res.errors.append(f"metadata.{req}: requerido y debe ser cadena no vacía.")

    zonas = data.get("zonas")
    if not isinstance(zonas, list) or len(zonas) == 0:
        res.errors.append("'zonas' debe ser una lista no vacía.")
        return res

    seen_ids: set[str] = set()
    res.items_checked = len(zonas)

    for idx, zona in enumerate(zonas):
        prefix = f"zonas[{idx}]"
        if not isinstance(zona, dict):
            res.errors.append(f"{prefix}: cada zona debe ser un objeto JSON.")
            continue

        zid = zona.get("id")
        if not _is_non_empty_str(zid):
            res.errors.append(f"{prefix}.id: requerido y debe ser cadena no vacía.")
        else:
            prefix = f"zonas[{idx}]({zid})"
            if zid in seen_ids:
                res.errors.append(f"{prefix}: ID duplicado '{zid}'.")
            seen_ids.add(zid)

        for str_field in ("nombre", "municipio", "corredor", "perfil", "ideal_para"):
            if not _is_non_empty_str(zona.get(str_field)):
                res.errors.append(f"{prefix}.{str_field}: requerido y debe ser cadena no vacía.")

        lat, lng = zona.get("lat"), zona.get("lng")
        if not _is_number(lat) or not _is_number(lng):
            res.errors.append(f"{prefix}: 'lat' y 'lng' deben ser números válidos.")
        elif not is_within_atlantico(lat, lng):
            res.errors.append(f"{prefix}: coordenadas ({lat}, {lng}) fuera del Atlántico.")

        radio = zona.get("radio_m")
        if not _is_number(radio) or radio <= 0:
            res.errors.append(f"{prefix}.radio_m: debe ser número positivo.")

        pmin = zona.get("precio_m2_min")
        pavg = zona.get("precio_m2_promedio")
        pmax = zona.get("precio_m2_max")
        for fname, val in (
            ("precio_m2_min", pmin),
            ("precio_m2_promedio", pavg),
            ("precio_m2_max", pmax),
        ):
            if not _is_number(val) or val <= 0:
                res.errors.append(f"{prefix}.{fname}: debe ser número positivo.")

        if _is_number(pmin) and _is_number(pavg) and _is_number(pmax):
            if not (pmin <= pavg <= pmax):
                res.errors.append(
                    f"{prefix}: se requiere precio_m2_min ({pmin}) <= precio_m2_promedio ({pavg}) <= precio_m2_max ({pmax})."
                )

        val_pct = zona.get("valorizacion_anual_pct")
        if not _is_number(val_pct) or not (0 <= val_pct <= 50):
            res.errors.append(f"{prefix}.valorizacion_anual_pct: debe ser número entre 0 y 50.")

        t_baq = zona.get("tiempo_baq_min")
        if not _is_number(t_baq) or not (0 <= t_baq <= 240):
            res.errors.append(f"{prefix}.tiempo_baq_min: debe ser número entre 0 y 240.")

        ops = zona.get("servicios_operadores")
        if not isinstance(ops, dict):
            res.errors.append(f"{prefix}.servicios_operadores: debe ser un objeto con agua, energia y gas.")
        else:
            for k in ("agua", "energia", "gas"):
                if not _is_non_empty_str(ops.get(k)):
                    res.errors.append(f"{prefix}.servicios_operadores.{k}: requerido y no vacío.")

        _check_str_list(zona.get("ventajas"), f"{prefix}.ventajas", res.errors, allow_empty=False)
        _check_str_list(zona.get("riesgos"), f"{prefix}.riesgos", res.errors, allow_empty=False)

        portales = zona.get("portales_busqueda")
        if not isinstance(portales, dict) or len(portales) == 0:
            res.errors.append(f"{prefix}.portales_busqueda: debe ser un objeto no vacío de URLs https://.")
        else:
            for pk, url in portales.items():
                if not is_valid_https_url(url):
                    res.errors.append(f"{prefix}.portales_busqueda.{pk}='{url}' no es una URL https:// válida.")
            missing = [k for k in EXPECTED_PORTAL_KEYS if k not in portales]
            if missing:
                res.warnings.append(f"{prefix}.portales_busqueda: faltan portales {missing}.")

    return res


def validate_legal_financial_data(
    data: Any, target: str = "data/legal_financial.json"
) -> ValidationResult:
    """Valida la estructura y consistencia de ``data/legal_financial.json``."""
    res = ValidationResult(target=target)
    if not isinstance(data, dict):
        res.errors.append("La raíz debe ser un objeto JSON.")
        return res

    # 1. benchmarks_colombia
    bm = data.get("benchmarks_colombia")
    if not isinstance(bm, dict):
        res.errors.append("Falta el objeto 'benchmarks_colombia'.")
    else:
        required_pos_nums = (
            "anio",
            "smmlv_cop",
            "tope_vis_smmlv",
            "precio_apto_vis_baq_cop",
            "precio_apto_novis_baq_cop",
            "cuota_inicial_apto_pct",
            "tasa_hipotecaria_ea_pct",
            "tasa_financiacion_lote_ea_pct",
            "inflacion_anual_pct",
            "administracion_apto_mensual_cop",
            "arriendo_equivalente_mensual_cop",
            "costo_construccion_m2_gris_cop",
            "costo_construccion_m2_terminada_cop",
            "gastos_escrituracion_pct",
        )
        for field_name in required_pos_nums:
            val = bm.get(field_name)
            if not _is_number(val) or val <= 0:
                res.errors.append(f"benchmarks_colombia.{field_name}: debe ser número positivo.")

        if (
            _is_number(bm.get("precio_apto_vis_baq_cop"))
            and _is_number(bm.get("precio_apto_novis_baq_cop"))
            and bm["precio_apto_vis_baq_cop"] > bm["precio_apto_novis_baq_cop"]
        ):
            res.errors.append(
                "benchmarks_colombia: precio_apto_vis_baq_cop no puede ser mayor que precio_apto_novis_baq_cop."
            )

        if (
            _is_number(bm.get("costo_construccion_m2_gris_cop"))
            and _is_number(bm.get("costo_construccion_m2_terminada_cop"))
            and bm["costo_construccion_m2_gris_cop"] > bm["costo_construccion_m2_terminada_cop"]
        ):
            res.errors.append(
                "benchmarks_colombia: costo_construccion_m2_gris_cop no puede superar costo_construccion_m2_terminada_cop."
            )

        if _is_number(bm.get("cuota_inicial_apto_pct")) and not (5 <= bm["cuota_inicial_apto_pct"] <= 80):
            res.errors.append("benchmarks_colombia.cuota_inicial_apto_pct fuera de rango razonable (5-80%).")

        if "fuentes_economicas" in bm:
            _check_str_list(
                bm.get("fuentes_economicas"),
                "benchmarks_colombia.fuentes_economicas",
                res.errors,
                allow_empty=False,
            )

    # 2. checklist_legal
    checklist = data.get("checklist_legal")
    if not isinstance(checklist, list) or len(checklist) == 0:
        res.errors.append("'checklist_legal' debe ser una lista no vacía.")
    else:
        seen_ids: set[str] = set()
        for idx, item in enumerate(checklist):
            prefix = f"checklist_legal[{idx}]"
            if not isinstance(item, dict):
                res.errors.append(f"{prefix}: debe ser un objeto JSON.")
                continue
            cid = item.get("id")
            if not _is_non_empty_str(cid):
                res.errors.append(f"{prefix}.id: requerido y no vacío.")
            else:
                prefix = f"checklist_legal[{idx}]({cid})"
                if cid in seen_ids:
                    res.errors.append(f"{prefix}: ID duplicado '{cid}'.")
                seen_ids.add(cid)

            if item.get("prioridad") not in ALLOWED_PRIORIDADES:
                res.errors.append(
                    f"{prefix}.prioridad='{item.get('prioridad')}' inválida. Permitidas: {ALLOWED_PRIORIDADES}."
                )
            for sfield in ("categoria", "titulo", "por_que", "como_verificar", "alerta_roja"):
                if not _is_non_empty_str(item.get(sfield)):
                    res.errors.append(f"{prefix}.{sfield}: requerido y debe ser cadena no vacía.")
            if not is_valid_https_url(item.get("url_oficial")):
                res.errors.append(f"{prefix}.url_oficial='{item.get('url_oficial')}' debe ser URL https:// válida.")

    # 3. portales_base
    portales = data.get("portales_base")
    if not isinstance(portales, list) or len(portales) == 0:
        res.errors.append("'portales_base' debe ser una lista no vacía.")
    else:
        seen_pids: set[str] = set()
        for idx, portal in enumerate(portales):
            prefix = f"portales_base[{idx}]"
            if not isinstance(portal, dict):
                res.errors.append(f"{prefix}: debe ser un objeto JSON.")
                continue
            pid = portal.get("id")
            if not _is_non_empty_str(pid):
                res.errors.append(f"{prefix}.id: requerido y no vacío.")
            else:
                prefix = f"portales_base[{idx}]({pid})"
                if pid in seen_pids:
                    res.errors.append(f"{prefix}: ID duplicado '{pid}'.")
                seen_pids.add(pid)
            for sfield in ("nombre", "fortaleza"):
                if not _is_non_empty_str(portal.get(sfield)):
                    res.errors.append(f"{prefix}.{sfield}: requerido y no vacío.")
            for ufield in ("url_atlantico", "url_barranquilla"):
                if not is_valid_https_url(portal.get(ufield)):
                    res.errors.append(f"{prefix}.{ufield}='{portal.get(ufield)}' debe ser URL https:// válida.")

    res.items_checked = (
        (len(checklist) if isinstance(checklist, list) else 0)
        + (len(portales) if isinstance(portales, list) else 0)
        + (1 if isinstance(bm, dict) else 0)
    )
    return res


def validate_file(path: Path, validator_fn: Any) -> ValidationResult:
    """Lee un archivo JSON y ejecuta la función de validación correspondiente."""
    if not path.is_file():
        return ValidationResult(
            target=str(path),
            errors=[f"Archivo no encontrado: {path}"],
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return ValidationResult(
            target=str(path),
            errors=[f"JSON inválido o ilegible: {exc}"],
        )
    return validator_fn(data, target=str(path))


def validate_all_data(data_dir: str | Path) -> list[ValidationResult]:
    """Valida los 3 archivos principales en ``data_dir``."""
    base = Path(data_dir)
    return [
        validate_file(base / "lotes.json", validate_lotes_data),
        validate_file(base / "zonas.json", validate_zonas_data),
        validate_file(base / "legal_financial.json", validate_legal_financial_data),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validador estricto de integridad para data/lotes.json, data/zonas.json y data/legal_financial.json."
    )
    parser.add_argument(
        "--data-dir",
        default=str(PROJECT_ROOT / "data"),
        help="Directorio que contiene los archivos JSON de datos.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Trata advertencias (warnings) también como errores de salida.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emite el resultado en formato JSON estructurado.",
    )
    args = parser.parse_args(argv)

    results = validate_all_data(args.data_dir)
    has_errors = any(not r.is_valid for r in results)
    has_warnings = any(len(r.warnings) > 0 for r in results)
    exit_code = 1 if (has_errors or (args.strict and has_warnings)) else 0

    if args.as_json:
        print(
            json.dumps(
                {
                    "valid": exit_code == 0,
                    "results": [r.to_dict() for r in results],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return exit_code

    for r in results:
        status = "OK" if r.is_valid else "ERROR"
        print(
            f"[{status}] {r.target} (elementos verificados: {r.items_checked}, "
            f"errores: {len(r.errors)}, advertencias: {len(r.warnings)})"
        )
        for err in r.errors:
            print(f"  - ERROR: {err}")
        for warn in r.warnings:
            print(f"  - WARN : {warn}")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
