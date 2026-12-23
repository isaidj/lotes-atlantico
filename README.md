# Lotes Atlántico — Explorador de Terrenos, Pipeline de Datos y Simulador Financiero

Aplicación web interactiva y pipeline de datos en Python para buscar, evaluar y comparar **terrenos y lotes en venta en Barranquilla y el departamento del Atlántico (Colombia)**.

Diseñada especialmente para responder a una realidad del mercado colombiano: en lugar de ahorrar durante 5 años solo para reunir la cuota inicial de un apartamento (VIS o No VIS), **adquirir un terreno jurídicamente seguro hoy** permite poner el tiempo y la valorización del suelo a favor del comprador, habilitando la construcción progresiva por etapas.

---

## Arquitectura del proyecto

```text
lotes-atlantico/
├── data/
│   ├── lotes.json                # Catálogo validado de 36 lotes y proyectos en 16 municipios
│   ├── zonas.json                # 16 corredores y municipios del Atlántico (precios/m², operadores, riesgos, URLs)
│   └── legal_financial.json      # Benchmarks Colombia 2026 (SMMLV, VIS, tasas, construcción) y checklist legal (12 puntos)
├── web/
│   ├── index.html                # Aplicación web interactiva (Mapa, Zonas, Simulador, Guía Legal, Mis Lotes)
│   ├── styles.css                # Diseño editorial-cartográfico responsivo
│   └── js/
│       ├── app.js                # Estado global, filtros dinámicos, favoritos, comparador e importación/exportación
│       ├── map.js                # Mapa interactivo Leaflet + capa de zonas de valorización
│       ├── simulator.js          # Simulador financiero: Terreno + construcción progresiva vs. Apartamento
│       └── checklist.js          # Checklist interactivo de debida diligencia legal y detector de alertas rojas
├── dist/
│   └── lotes-atlantico.html      # Versión autocontenida (single-file) lista para abrir en cualquier navegador
├── scraper/
│   ├── __init__.py               # API pública del paquete scraper
│   ├── portal_urls.py            # Generador de URLs multi-fuente (5 portales × 23 municipios del Atlántico)
│   ├── normalize.py              # Normalizador, alertas rojas legales, puntaje 0-100, deduplicador y CSV <-> JSON
│   ├── collect_listings.py       # CLI ejecutable (search-urls, fetch, import-csv, report)
│   └── tests/
│       └── test_scraper.py       # Suite de pruebas unitarias (22 tests)
├── scripts/
│   ├── validate_data.py          # Validador estricto de integridad para los 3 archivos JSON en data/
│   └── build_bundle.py           # Empaquetador que genera dist/lotes-atlantico.html
├── research/
│   ├── market_report.md          # Reporte de investigación de mercado por corredor y presupuesto
│   └── legal_financial_guide.md  # Guía legal, tributaria y financiera para comprar lote en el Atlántico
├── requirements.txt              # Sin dependencias obligatorias (100% librería estándar Python 3.12+)
└── README.md
```

---

## Cómo usar la aplicación web interactiva

### Opción 1: Abrir el archivo autocontenido (sin servidor)
Abre directamente [`dist/lotes-atlantico.html`](dist/lotes-atlantico.html) en tu navegador. Incluye todos los datos embebidos (`lotes.json`, `zonas.json` y `legal_financial.json`).

### Opción 2: Servir la versión modular en desarrollo
```bash
cd /home/antigravity/lotes-atlantico
python3 -m http.server 8000
```
Luego abre `http://localhost:8000/web/` en tu navegador.

Si actualizas archivos en `data/` o `web/`, regenera el bundle autocontenido con:
```bash
python3 scripts/build_bundle.py
```

### Secciones principales de la app
1. **Mapa y Lotes**: mapa interactivo con pines por tipo de suelo/oportunidad, capa opcional de zonas de valorización, filtros por presupuesto, área, precio/m², municipio, riesgo jurídico bajo y financiación directa, ficha completa, comparador lado a lado (hasta 3 lotes) y buscador multi-fuente en vivo.
2. **Zonas del Atlántico**: comparación de 16 corredores estratégicos (Barranquilla Norte, Juan Mina/Circunvalar, Puerto Colombia, Tubará, Juan de Acosta, Galapa, Soledad, Malambo, Sabanagrande, Santo Tomás, Palmar de Varela, Baranoa, Polonuevo, Usiacurí, Sabanalarga y Piojó).
3. **Simulador: Lote vs. Apartamento**: compara patrimonio neto, flujo mensual y horizonte a 10 años entre ahorrar para la cuota inicial de un apartamento frente a comprar terreno hoy y construir progresivamente.
4. **Guía Legal y Debida Diligencia**: checklist interactivo de 12 pasos guardado por lote en `localStorage`, enlaces oficiales (SNR, AMB, IGAC, Curaduría, C.R.A., Triple A) y alertas rojas clave.
5. **Mis Lotes / Agregar Terreno**: guarda favoritos, anota observaciones de visitas, registra terrenos nuevos desde el mapa o formulario, y exporta/importa tu portafolio en JSON o CSV.

---

## Uso del CLI multi-fuente (`scraper.collect_listings`)

Requiere **Python 3.12+** (sin paquetes externos obligatorios). Consulta la ayuda general con:

```bash
python3 -m scraper.collect_listings --help
```

### 1. Generar enlaces filtrados en los 5 portales (`search-urls`)
Genera URLs listas para abrir en **FincaRaíz, Metrocuadrado, Mercado Libre Inmuebles, Properati y Ciencuadras**, alineadas con las URLs verificadas en `data/zonas.json`:

```bash
python3 -m scraper.collect_listings search-urls --municipio Tubará --max-precio 100000000
python3 -m scraper.collect_listings search-urls --municipio "Puerto Colombia" --min-precio 80M --max-precio 250M --min-area 300 --format markdown
```

### 2. Recolectar metadatos públicos de forma respetuosa (`fetch`)
Realiza solicitudes HTTP respetuosas leyendo únicamente datos estructurados públicos (`JSON-LD`, `OpenGraph`, `__NEXT_DATA__`). Si un portal aplica protección anti-bot o CAPTCHA, **no intenta evadirla**: reporta limpiamente el bloqueo y entrega el enlace directo para abrirlo en el navegador.

```bash
python3 -m scraper.collect_listings fetch --source fincaraiz --municipio Tubará --max-precio 100M
python3 -m scraper.collect_listings fetch --source all --municipio Galapa --output galapa_fetch.json
```

### 3. Importar, enriquecer y fusionar un CSV de usuario (`import-csv`)
Normaliza columnas (coma o punto y coma de Excel Colombia), calcula `precio_m2`, asigna `opportunity_score` (0–100), valida coordenadas dentro del Atlántico (`lat` 10.20–11.12, `lng` -75.30 a -74.70), detecta alertas rojas jurídicas automáticamente y deduplica contra el catálogo existente:

```bash
# Vista previa sin modificar archivos
python3 -m scraper.collect_listings import-csv mis_lotes.csv --dry-run

# Guardar catálogo fusionado en un archivo nuevo
python3 -m scraper.collect_listings import-csv mis_lotes.csv --output data/lotes_fusionado.json

# Actualizar data/lotes.json directamente y exportar copia CSV normalizada
python3 -m scraper.collect_listings import-csv mis_lotes.csv --in-place --export-csv export_lotes.csv
```

### 4. Reporte estadístico por municipio y precio/m² (`report`)
```bash
python3 -m scraper.collect_listings report
python3 -m scraper.collect_listings report --format markdown
python3 -m scraper.collect_listings report --format json
```

---

## Cómo agregar nuevos terrenos

### Método A: Desde un archivo CSV (recomendado para lotes múltiples)
Crea un archivo CSV UTF-8 (separado por `,` o `;`) con columnas como:

```csv
titulo,municipio,sector,lat,lng,precio,area,agua,energia,gas,vias,estado_juridico,financiacion_directa,descripcion,url
Lote Campestre El Palmar,Santo Tomás,Vía Oriental Km 4,10.758,-74.755,$62.000.000,500 m2,disponible,disponible,en_gestion,pavimentada,escritura_publica,si,Lote plano con escritura individual,https://www.fincaraiz.com.co/inmueble/123456
```

Al ejecutar `import-csv`:
- Formatos colombianos como `$62.000.000`, `62M`, `500 m2` o `1,5 ha` se convierten automáticamente.
- Términos de riesgo jurídico en título o descripción (`posesión`, `sana posesión`, `carta venta`, `sin escritura`, `falsa tradición`, `proindiviso`, `sucesión`, `embargo`) elevan automáticamente `riesgo_juridico` a `"alto"` y añaden alertas explícitas.
- Si faltan coordenadas o caen fuera del Atlántico, se asigna el centroide del municipio con una advertencia para verificación en campo.

### Método B: Directamente desde la aplicación web
En la pestaña **Mis Lotes / Agregar Terreno**, registra nuevos lotes haciendo clic en el mapa o llenando el formulario; luego expórtalos en JSON o CSV si deseas integrarlos al catálogo con `import-csv`.

---

## Validación de integridad de datos y pruebas

### Validar los archivos JSON del catálogo
Verifica esquema, tipos, enumeraciones permitidas, coordenadas dentro del Atlántico, consistencia `precio_m2 ≈ precio_cop / area_m2`, IDs únicos y URLs `https://`:

```bash
python3 scripts/validate_data.py
python3 scripts/validate_data.py --strict
python3 scripts/validate_data.py --json
```

### Ejecutar la suite de pruebas unitarias
```bash
python3 -m unittest discover -s scraper/tests -v
```
Si tienes `pytest` instalado, también puedes ejecutar `pytest scraper/tests/test_scraper.py -v`.
