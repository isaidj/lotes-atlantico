"""Suite de pruebas unitarias para el pipeline y validador de Lotes Atlántico.

Ejecutar con:
    python3 -m unittest discover -s scraper/tests -v
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError

from scraper.collect_listings import (
    detect_antibot_response,
    extract_structured_listings_from_html,
    fetch_portal_listings,
    generate_catalog_report,
    main as cli_main,
)
from scraper.normalize import (
    compute_opportunity_score,
    compute_precio_m2,
    deduplicate_listings,
    detect_legal_red_flags,
    explain_opportunity_score,
    export_listings_to_csv,
    import_listings_from_csv,
    is_within_atlantico,
    merge_into_catalog,
    normalize_listing,
    parse_area_m2,
    parse_cop_amount,
)
from scraper.portal_urls import (
    PORTALS,
    build_all_portal_urls,
    build_portal_url,
    list_municipios,
    resolve_municipio,
)
from scripts.validate_data import (
    is_valid_https_url,
    validate_all_data,
    validate_legal_financial_data,
    validate_lotes_data,
    validate_zonas_data,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"


class _MockHTTPResponse:
    """Respuesta HTTP mínima para pruebas sin acceso a red externa."""

    def __init__(self, body: str, status: int = 200) -> None:
        self._body = body.encode("utf-8")
        self.status = status
        self.headers = None

    def read(self, _limit: int = -1) -> bytes:
        return self._body

    def getcode(self) -> int:
        return self.status

    def __enter__(self) -> "_MockHTTPResponse":
        return self

    def __exit__(self, *args: object) -> bool:
        return False


class TestPortalURLs(unittest.TestCase):
    def test_all_23_municipios_registered(self) -> None:
        munis = list_municipios(include_department=False)
        self.assertEqual(len(munis), 23)
        self.assertIn("Barranquilla", munis)
        self.assertIn("Tubará", munis)
        self.assertIn("Puerto Colombia", munis)
        self.assertIn("Juan de Acosta", munis)

    def test_accent_and_alias_resolution(self) -> None:
        self.assertEqual(resolve_municipio("Tubará").slug, "tubara")
        self.assertEqual(resolve_municipio("TUBARA").slug, "tubara")
        self.assertEqual(resolve_municipio("Puerto Colombia").slug, "puerto-colombia")
        self.assertEqual(resolve_municipio("Salgar").slug, "puerto-colombia")
        self.assertEqual(resolve_municipio("Santa Verónica").slug, "juan-de-acosta")
        self.assertEqual(resolve_municipio("").slug, "atlantico")

    def test_build_all_five_portals_with_filters(self) -> None:
        urls = build_all_portal_urls(
            municipio="Tubará",
            min_precio=30_000_000,
            max_precio=100_000_000,
            min_area=300,
            max_area=1000,
        )
        self.assertEqual(len(urls), 5)
        ids = {u.portal_id for u in urls}
        self.assertEqual(ids, set(PORTALS.keys()))
        for item in urls:
            self.assertTrue(is_valid_https_url(item.url), f"URL inválida: {item.url}")
            self.assertEqual(item.municipio, "Tubará")
            self.assertIn("tubara", item.url.lower())

        by_id = {u.portal_id: u.url for u in urls}
        self.assertIn("precioHasta=100000000", by_id["fincaraiz"])
        self.assertIn("maxPrice=100000000", by_id["metrocuadrado"])
        self.assertIn("_PriceRange_30000000COP-100000000COP", by_id["mercadolibre"])
        self.assertIn("price_max=100000000", by_id["properati"])
        self.assertIn("precioMax=100000000", by_id["ciencuadras"])

    def test_department_wide_urls(self) -> None:
        urls = build_all_portal_urls(municipio="Atlántico")
        self.assertEqual(len(urls), 5)
        for item in urls:
            self.assertTrue(is_valid_https_url(item.url))
            self.assertIn("atlantico", item.url.lower())

    def test_invalid_portal_or_bounds_raises(self) -> None:
        with self.assertRaises(ValueError):
            build_portal_url("portal-inexistente", "Tubará")
        with self.assertRaises(ValueError):
            build_portal_url("fincaraiz", "Tubará", min_precio=200_000_000, max_precio=100_000_000)
        with self.assertRaises(ValueError):
            build_portal_url("fincaraiz", "Tubará", min_area=-10)


class TestNormalizationAndLegalDetection(unittest.TestCase):
    def test_parse_cop_amount_variants(self) -> None:
        self.assertEqual(parse_cop_amount(85_000_000), 85_000_000)
        self.assertEqual(parse_cop_amount("$85.000.000"), 85_000_000)
        self.assertEqual(parse_cop_amount("COP 120.500.000"), 120_500_000)
        self.assertEqual(parse_cop_amount("85M"), 85_000_000)
        self.assertEqual(parse_cop_amount("$ 85,5 millones"), 85_500_000)
        self.assertEqual(parse_cop_amount("450 mil"), 450_000)
        self.assertIsNone(parse_cop_amount("a convenir"))
        self.assertIsNone(parse_cop_amount(-5000))

    def test_parse_area_m2_variants(self) -> None:
        self.assertEqual(parse_area_m2(500), 500.0)
        self.assertEqual(parse_area_m2("500 m²"), 500.0)
        self.assertEqual(parse_area_m2("1.200 m2"), 1200.0)
        self.assertEqual(parse_area_m2("1,5 ha"), 15000.0)
        self.assertEqual(parse_area_m2("2 hectáreas"), 20000.0)
        self.assertIsNone(parse_area_m2("sin dato"))

    def test_compute_precio_m2(self) -> None:
        self.assertEqual(compute_precio_m2(85_000_000, 500), 170_000)
        self.assertIsNone(compute_precio_m2(85_000_000, 0))
        self.assertIsNone(compute_precio_m2(None, 500))

    def test_atlantico_bounding_box_validation(self) -> None:
        # Dentro del Atlántico
        self.assertTrue(is_within_atlantico(10.9685, -74.7813))  # Barranquilla
        self.assertTrue(is_within_atlantico(10.8756, -74.9789))  # Tubará
        self.assertTrue(is_within_atlantico(10.3333, -74.8797))  # Suan
        # Fuera del Atlántico
        self.assertFalse(is_within_atlantico(4.7110, -74.0721))  # Bogotá
        self.assertFalse(is_within_atlantico(6.2442, -75.5812))  # Medellín
        self.assertFalse(is_within_atlantico(11.30, -74.80))     # Mar Caribe / Magdalena norte
        self.assertFalse(is_within_atlantico(None, -74.80))
        self.assertFalse(is_within_atlantico(math.nan, -74.80))

    def test_detect_all_required_legal_red_flags(self) -> None:
        cases = {
            "Se vende lote con sana posesión en Tubará": "sana_posesion",
            "Terreno económico con derechos de posesión": "sana_posesion",
            "Entrega con carta venta autenticada en notaría": "carta_venta",
            "Lote amplio sin escritura pero con recibo de luz": "sin_escritura",
            "Remate de predio con falsa tradición": "falsa_tradicion",
            "Venta en común y proindiviso del 10% del globo": "proindiviso",
            "Lote en sucesión pendiente entre herederos": "sucesion",
        }
        for text, expected_code in cases.items():
            flags = detect_legal_red_flags(text)
            codes = {f["code"] for f in flags}
            self.assertIn(expected_code, codes, f"No detectó '{expected_code}' en: {text}")
            self.assertTrue(any(f["severity"] == "alto" for f in flags))

        clean_flags = detect_legal_red_flags(
            "Lote urbano en Galapa con escritura pública al día y matrícula independiente."
        )
        self.assertEqual(clean_flags, [])

    def test_normalize_listing_enriches_and_flags_risky_lot(self) -> None:
        raw = {
            "titulo": "Lote económico en Tubará solo sana posesión",
            "municipio": "tubara",
            "sector": "Bajo Ostión",
            "lat": 4.71,  # Fuera del Atlántico a propósito
            "lng": -74.07,
            "precio": "$42.000.000",
            "area": "600 m²",
            "agua": "pozo",
            "energia": "si",
            "vias": "destapada",
            "descripcion": "Se entrega por carta venta, sin escritura todavía.",
            "url": "https://www.fincaraiz.com.co/inmueble/999888777",
        }
        norm = normalize_listing(raw)
        self.assertEqual(norm["municipio"], "Tubará")
        self.assertEqual(norm["precio_cop"], 42_000_000)
        self.assertEqual(norm["area_m2"], 600)
        self.assertEqual(norm["precio_m2"], 70_000)
        self.assertTrue(is_within_atlantico(norm["lat"], norm["lng"]))
        self.assertEqual(norm["estado_juridico"], "derecho_posesion")
        self.assertEqual(norm["riesgo_juridico"], "alto")
        self.assertEqual(norm["servicios"]["agua"], "pozo_o_tanque")
        self.assertEqual(norm["servicios"]["energia"], "disponible")
        self.assertGreaterEqual(len(norm["alertas"]), 3)
        self.assertTrue(0 <= norm["opportunity_score"] <= 100)

    def test_opportunity_score_ranks_strong_opportunity_above_risky_lot(self) -> None:
        strong_lot = normalize_listing(
            {
                "titulo": "Lote campestre en Tubará con escritura pública y financiación directa",
                "municipio": "Tubará",
                "sector": "Vía al Mar Km 28",
                "lat": 10.8812,
                "lng": -74.9815,
                "precio_cop": 60_000_000,
                "area_m2": 500,  # $120.000/m² (muy por debajo del promedio)
                "tipo_suelo": "campestre",
                "servicios": {
                    "agua": "disponible",
                    "energia": "disponible",
                    "gas": "disponible",
                    "vias": "pavimentada",
                },
                "estado_juridico": "matricula_independiente",
                "riesgo_juridico": "bajo",
                "financiacion_directa": True,
                "cuota_inicial_pct": 15,
                "tiempo_barranquilla_min": 30,
                "url": "https://www.fincaraiz.com.co/inmueble/12345678",
            }
        )
        risky_lot = normalize_listing(
            {
                "titulo": "Lote en Tubará con carta venta y proindiviso",
                "municipio": "Tubará",
                "sector": "Zona rural alta",
                "lat": 10.87,
                "lng": -74.98,
                "precio_cop": 220_000_000,
                "area_m2": 500,  # $440.000/m² (caro para la zona)
                "tipo_suelo": "rural",
                "servicios": {
                    "agua": "no_confirmado",
                    "energia": "no_confirmado",
                    "gas": "no_confirmado",
                    "vias": "destapada",
                },
                "financiacion_directa": False,
                "tiempo_barranquilla_min": 60,
                "url": "https://www.fincaraiz.com.co/inmueble/87654321",
            }
        )
        strong_score = compute_opportunity_score(strong_lot)
        risky_score = compute_opportunity_score(risky_lot)
        self.assertGreaterEqual(strong_score, 80)
        self.assertLessEqual(risky_score, 25)
        self.assertGreater(strong_score - risky_score, 55)

        explanation = explain_opportunity_score(strong_lot)
        self.assertEqual(explanation["score"], strong_score)
        self.assertIn("precio_relativo", explanation["components"])


class TestDeduplicationAndCSV(unittest.TestCase):
    def test_deduplicate_by_url_and_near_duplicate(self) -> None:
        lote_a = normalize_listing(
            {
                "id": "a-1",
                "titulo": "Lote Campestre El Mirador Vía al Mar",
                "municipio": "Tubará",
                "sector": "Km 28",
                "lat": 10.8800,
                "lng": -74.9800,
                "precio_cop": 85_000_000,
                "area_m2": 500,
                "estado_juridico": "escritura_publica",
                "url": "https://www.fincaraiz.com.co/inmueble/555666777/?utm_source=google",
                "destacados": ["Vista al mar"],
            }
        )
        # Mismo anuncio con distinta query tracking y más detalles
        lote_a_dup = normalize_listing(
            {
                "id": "a-2",
                "titulo": "Lote Campestre El Mirador Vía al Mar",
                "municipio": "Tubará",
                "sector": "Km 28",
                "lat": 10.8800,
                "lng": -74.9800,
                "precio_cop": 85_000_000,
                "area_m2": 500,
                "estado_juridico": "escritura_publica",
                "servicios": {"agua": "disponible", "energia": "disponible", "vias": "pavimentada"},
                "url": "https://fincaraiz.com.co/inmueble/555666777",
                "destacados": ["Cerca a playa"],
                "descripcion": "Excelente lote plano con acceso pavimentado y servicios listos.",
            }
        )
        # Casi duplicado en otro portal (precio +2%, mismas coordenadas y título similar)
        lote_a_other_portal = normalize_listing(
            {
                "id": "a-3",
                "titulo": "Venta Lote El Mirador Vía al Mar Tubará",
                "municipio": "Tubará",
                "sector": "Km 28",
                "lat": 10.8804,
                "lng": -74.9803,
                "precio_cop": 86_500_000,
                "area_m2": 500,
                "url": "https://www.metrocuadrado.com/inmueble/999888",
            }
        )
        # Lote totalmente distinto en Galapa
        lote_b = normalize_listing(
            {
                "id": "b-1",
                "titulo": "Lote Urbano Esquinero Villa Olímpica",
                "municipio": "Galapa",
                "sector": "Centro",
                "lat": 10.8975,
                "lng": -74.8856,
                "precio_cop": 52_000_000,
                "area_m2": 200,
                "url": "https://www.fincaraiz.com.co/venta/lotes/galapa/atlantico",
            }
        )
        # Otro lote distinto en Galapa que comparte URL genérica de búsqueda (NO debe deduplicarse)
        lote_c = normalize_listing(
            {
                "id": "c-1",
                "titulo": "Parcela Industrial Corredor ZOFIA",
                "municipio": "Galapa",
                "sector": "La Cordialidad",
                "lat": 10.9050,
                "lng": -74.8750,
                "precio_cop": 195_000_000,
                "area_m2": 1000,
                "url": "https://www.fincaraiz.com.co/venta/lotes/galapa/atlantico",
            }
        )

        unique, dups = deduplicate_listings([lote_a, lote_a_dup, lote_a_other_portal, lote_b, lote_c])
        self.assertEqual(len(unique), 3)
        self.assertEqual(len(dups), 2)
        tubara_lote = [x for x in unique if x["municipio"] == "Tubará"][0]
        # Debe conservar destacados combinados de los duplicados
        self.assertIn("Vista al mar", tubara_lote["destacados"])
        self.assertIn("Cerca a playa", tubara_lote["destacados"])

    def test_csv_roundtrip_and_semicolon_import(self) -> None:
        sample = [
            normalize_listing(
                {
                    "id": "csv-001",
                    "titulo": "Lote Campestre Santo Tomás",
                    "municipio": "Santo Tomás",
                    "sector": "Vía Oriental",
                    "lat": 10.758,
                    "lng": -74.755,
                    "precio_cop": 65_000_000,
                    "area_m2": 500,
                    "estado_juridico": "escritura_publica",
                    "financiacion_directa": True,
                    "cuota_inicial_pct": 20,
                    "url": "https://www.fincaraiz.com.co/inmueble/101010",
                }
            )
        ]
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "export.csv"
            export_listings_to_csv(sample, csv_path)
            reloaded = import_listings_from_csv(csv_path)
            self.assertEqual(len(reloaded), 1)
            self.assertEqual(reloaded[0]["id"], "csv-001")
            self.assertEqual(reloaded[0]["municipio"], "Santo Tomás")
            self.assertEqual(reloaded[0]["precio_m2"], 130_000)
            self.assertTrue(reloaded[0]["financiacion_directa"])

            # Probar CSV con separador ";" (formato Excel Colombia)
            semi_path = Path(tmp) / "excel_co.csv"
            semi_path.write_text(
                "titulo;municipio;precio;area;descripcion;url\n"
                "Lote en Baranoa;Baranoa;$48.000.000;400 m2;Con escritura pública y servicios;https://www.properati.com.co/inmueble/777\n",
                encoding="utf-8-sig",
            )
            imported = import_listings_from_csv(semi_path)
            self.assertEqual(len(imported), 1)
            self.assertEqual(imported[0]["municipio"], "Baranoa")
            self.assertEqual(imported[0]["precio_cop"], 48_000_000)
            self.assertEqual(imported[0]["area_m2"], 400)
            self.assertEqual(imported[0]["precio_m2"], 120_000)

            merged, stats = merge_into_catalog(sample, imported)
            self.assertEqual(stats["final_count"], 2)
            self.assertEqual(stats["net_added"], 1)
            self.assertEqual(len(merged), 2)


class TestCollectorAndCLI(unittest.TestCase):
    def test_extract_jsonld_and_opengraph(self) -> None:
        html_jsonld = """
        <html><head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "ItemList",
          "itemListElement": [
            {
              "@type": "ListItem",
              "position": 1,
              "item": {
                "@type": "RealEstateListing",
                "name": "Lote 450 m2 en Tubará con escritura pública",
                "url": "https://www.fincaraiz.com.co/inmueble/445566",
                "description": "Terreno plano con vista al mar y financiación directa",
                "offers": {"@type": "Offer", "price": "72000000", "priceCurrency": "COP"},
                "floorSize": {"@type": "QuantitativeValue", "value": "450"},
                "geo": {"@type": "GeoCoordinates", "latitude": 10.88, "longitude": -74.98},
                "address": {"@type": "PostalAddress", "addressLocality": "Tubará"}
              }
            }
          ]
        }
        </script>
        </head><body></body></html>
        """
        listings = extract_structured_listings_from_html(
            html_jsonld,
            base_url="https://www.fincaraiz.com.co/venta/lotes/tubara/atlantico",
            portal_name="FincaRaíz",
            default_municipio="Tubará",
        )
        self.assertEqual(len(listings), 1)
        self.assertEqual(listings[0]["precio_cop"], 72_000_000)
        self.assertEqual(listings[0]["area_m2"], 450)
        self.assertEqual(listings[0]["precio_m2"], 160_000)
        self.assertTrue(listings[0]["financiacion_directa"])

        html_og = """
        <html><head>
        <meta property="og:title" content="Lote 300 m2 en Sabanagrande" />
        <meta property="og:description" content="Terreno con escritura pública cerca a la Vía Oriental" />
        <meta property="product:price:amount" content="45000000" />
        <meta property="og:url" content="https://www.properati.com.co/inmueble/112233" />
        </head></html>
        """
        og_listings = extract_structured_listings_from_html(
            html_og,
            base_url="https://www.properati.com.co/s/sabanagrande-atlantico/campo/venta",
            portal_name="Properati",
            default_municipio="Sabanagrande",
        )
        self.assertEqual(len(og_listings), 1)
        self.assertEqual(og_listings[0]["precio_m2"], 150_000)

    def test_antibot_detection_and_clean_fetch_handling(self) -> None:
        self.assertIsNotNone(detect_antibot_response(403, "Access Denied"))
        self.assertIsNotNone(detect_antibot_response(429, "Too many requests"))
        self.assertIsNotNone(
            detect_antibot_response(200, "<html><title>Just a moment...</title><div class='cf-turnstile'></div></html>")
        )
        self.assertIsNone(detect_antibot_response(200, "<html><body><h1>Lotes en Tubará</h1></body></html>"))

        def fake_403_opener(req, timeout=15):
            raise HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b"Cloudflare Access Denied"))

        res_blocked = fetch_portal_listings(
            portal_id="fincaraiz",
            municipio="Tubará",
            max_precio=100_000_000,
            http_opener=fake_403_opener,
        )
        self.assertEqual(res_blocked["status"], "blocked_antibot")
        self.assertEqual(res_blocked["listings"], [])
        self.assertTrue(is_valid_https_url(res_blocked["direct_url"]))

        def fake_ok_opener(_req, timeout=15):
            html = (
                '<html><head><script type="application/ld+json">'
                '{"@type":"RealEstateListing","name":"Lote 500 m2 Galapa","offers":{"price":60000000},'
                '"url":"https://www.properati.com.co/inmueble/987654"}'
                "</script></head></html>"
            )
            return _MockHTTPResponse(html, status=200)

        res_ok = fetch_portal_listings(
            portal_id="properati",
            municipio="Galapa",
            http_opener=fake_ok_opener,
        )
        self.assertEqual(res_ok["status"], "ok")
        self.assertEqual(len(res_ok["listings"]), 1)

    def test_cli_subcommands_search_urls_import_and_report(self) -> None:
        # 1. search-urls --format json
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main(["search-urls", "--municipio", "Tubará", "--max-precio", "100M", "--format", "json"])
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertEqual(len(parsed), 5)

        # 2. import-csv y report en directorio temporal
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            csv_file = tmp_path / "mis_lotes.csv"
            csv_file.write_text(
                "titulo,municipio,precio,area,estado_juridico,url\n"
                "Lote Campestre Polonuevo,Polonuevo,$40.000.000,400 m2,escritura_publica,https://www.fincaraiz.com.co/inmueble/333444\n",
                encoding="utf-8",
            )
            out_json = tmp_path / "catalogo.json"
            buf_imp = io.StringIO()
            with contextlib.redirect_stdout(buf_imp):
                rc_imp = cli_main(
                    [
                        "import-csv",
                        str(csv_file),
                        "--catalog",
                        str(tmp_path / "no_existe.json"),
                        "--output",
                        str(out_json),
                    ]
                )
            self.assertEqual(rc_imp, 0)
            self.assertTrue(out_json.is_file())

            report = generate_catalog_report(out_json)
            self.assertEqual(report["total_lotes"], 1)
            self.assertEqual(report["por_municipio"][0]["municipio"], "Polonuevo")

            buf_rep = io.StringIO()
            with contextlib.redirect_stdout(buf_rep):
                rc_rep = cli_main(["report", "--catalog", str(out_json), "--format", "json"])
            self.assertEqual(rc_rep, 0)
            rep_json = json.loads(buf_rep.getvalue())
            self.assertEqual(rep_json["total_lotes"], 1)


class TestDataValidator(unittest.TestCase):
    def _sample_valid_lotes(self) -> dict:
        return {
            "metadata": {
                "updated_at": "2026-12-23",
                "region": "Atlántico y Barranquilla, Colombia",
                "currency": "COP",
            },
            "lotes": [
                {
                    "id": "lote-001",
                    "titulo": "Lote Campestre Vía al Mar",
                    "municipio": "Tubará",
                    "sector": "Km 28",
                    "lat": 10.8812,
                    "lng": -74.9815,
                    "precio_cop": 85_000_000,
                    "area_m2": 500,
                    "precio_m2": 170_000,
                    "tipo_suelo": "campestre",
                    "servicios": {
                        "agua": "disponible",
                        "energia": "disponible",
                        "gas": "no_confirmado",
                        "vias": "pavimentada",
                    },
                    "estado_juridico": "escritura_publica",
                    "riesgo_juridico": "bajo",
                    "financiacion_directa": True,
                    "cuota_inicial_pct": 20,
                    "tiempo_barranquilla_min": 35,
                    "fuente": "FincaRaíz",
                    "url": "https://www.fincaraiz.com.co/venta/lotes/tubara/atlantico",
                    "tipo_dato": "proyecto_loteo",
                    "destacados": ["Escritura individual"],
                    "alertas": ["Confirmar agua"],
                    "descripcion": "Lote plano cerca a la Vía al Mar.",
                }
            ],
        }

    def test_valid_lotes_passes(self) -> None:
        res = validate_lotes_data(self._sample_valid_lotes())
        self.assertTrue(res.is_valid, res.errors)

    def test_invalid_lotes_catches_all_integrity_errors(self) -> None:
        bad = self._sample_valid_lotes()
        lote = bad["lotes"][0]
        lote["lat"] = 4.65  # fuera del Atlántico
        lote["precio_m2"] = 999_999  # inconsistente con 85M / 500
        lote["tipo_suelo"] = "lunar"  # enum inválido
        lote["estado_juridico"] = "derecho_posesion"
        lote["riesgo_juridico"] = "bajo"  # contradicción legal
        lote["url"] = "http://inseguro.example.com"  # no https
        bad["lotes"].append(dict(lote))  # ID duplicado

        res = validate_lotes_data(bad)
        self.assertFalse(res.is_valid)
        joined = "\n".join(res.errors)
        self.assertIn("fuera del Atlántico", joined)
        self.assertIn("inconsistente", joined)
        self.assertIn("tipo_suelo", joined)
        self.assertIn("derecho_posesion", joined)
        self.assertIn("https://", joined)
        self.assertIn("ID duplicado", joined)

    def test_zonas_validator_catches_reversed_prices(self) -> None:
        bad_zonas = {
            "metadata": {"updated_at": "2026-12-23", "region": "Atlántico, Colombia"},
            "zonas": [
                {
                    "id": "tubara",
                    "nombre": "Tubará",
                    "municipio": "Tubará",
                    "corredor": "Vía al Mar",
                    "lat": 10.8756,
                    "lng": -74.9789,
                    "radio_m": 4000,
                    "precio_m2_min": 500_000,
                    "precio_m2_promedio": 300_000,  # menor que min
                    "precio_m2_max": 200_000,       # menor que promedio
                    "valorizacion_anual_pct": 11.0,
                    "tiempo_baq_min": 30,
                    "perfil": "Campestre",
                    "servicios_operadores": {"agua": "Triple A", "energia": "Air-e", "gas": "Gases del Caribe"},
                    "ventajas": ["Vía al Mar"],
                    "riesgos": ["Agua rural"],
                    "ideal_para": "Casa campestre",
                    "portales_busqueda": {
                        "fincaraiz": "https://www.fincaraiz.com.co/venta/lotes/tubara/atlantico",
                    },
                }
            ],
        }
        res = validate_zonas_data(bad_zonas)
        self.assertFalse(res.is_valid)
        self.assertTrue(any("precio_m2_min" in e for e in res.errors))

    def test_legal_financial_validator_catches_bad_benchmarks_and_priority(self) -> None:
        bad_lf = {
            "benchmarks_colombia": {
                "anio": 2026,
                "smmlv_cop": 1_750_905,
                "tope_vis_smmlv": 150,
                "precio_apto_vis_baq_cop": 500_000_000,  # mayor que No VIS
                "precio_apto_novis_baq_cop": 300_000_000,
                "cuota_inicial_apto_pct": 30,
                "tasa_hipotecaria_ea_pct": 14.0,
                "tasa_financiacion_lote_ea_pct": 17.0,
                "inflacion_anual_pct": 6.0,
                "administracion_apto_mensual_cop": 400_000,
                "arriendo_equivalente_mensual_cop": 2_000_000,
                "costo_construccion_m2_gris_cop": 2_000_000,
                "costo_construccion_m2_terminada_cop": 3_400_000,
                "gastos_escrituracion_pct": 3.4,
            },
            "checklist_legal": [
                {
                    "id": "ctl",
                    "categoria": "Jurídico",
                    "prioridad": "urgente_invalida",
                    "titulo": "CTL",
                    "por_que": "Clave",
                    "como_verificar": "SNR",
                    "url_oficial": "http://no-https.gov.co",
                    "alerta_roja": "Embargo",
                }
            ],
            "portales_base": [],
        }
        res = validate_legal_financial_data(bad_lf)
        self.assertFalse(res.is_valid)
        joined = "\n".join(res.errors)
        self.assertIn("precio_apto_vis_baq_cop", joined)
        self.assertIn("prioridad", joined)
        self.assertIn("url_oficial", joined)
        self.assertIn("portales_base", joined)

    def test_project_data_files_are_valid(self) -> None:
        if (DATA_DIR / "lotes.json").is_file() and (DATA_DIR / "zonas.json").is_file():
            results = validate_all_data(DATA_DIR)
            for r in results:
                self.assertTrue(r.is_valid, f"Errores en {r.target}: {r.errors}")


if __name__ == "__main__":
    unittest.main()
