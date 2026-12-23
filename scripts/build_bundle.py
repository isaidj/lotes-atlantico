#!/usr/bin/env python3
"""
Empaquetador single-file para Lotes Atlántico.

Lee:
  - web/index.html
  - web/styles.css
  - web/js/map.js, web/js/simulator.js, web/js/checklist.js, web/js/app.js
  - data/lotes.json, data/zonas.json, data/legal_financial.json

Genera un único HTML autocontenido (funciona sin servidor local ni fetch) en:
  1. /home/antigravity/lotes-atlantico/dist/lotes-atlantico.html
  2. /home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/0814e851-0139-4e70-8c65-3c7238964945/lotes_atlantico.html
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path("/home/antigravity/lotes-atlantico")
WEB_DIR = ROOT / "web"
DATA_DIR = ROOT / "data"

OUTPUT_TARGETS = [
    ROOT / "dist" / "lotes-atlantico.html",
    Path(
        "/home/antigravity/.gemini/jetski/brain/v1/default/"
        "jetski_remote_agents_3p_devbox/0814e851-0139-4e70-8c65-3c7238964945/"
        "lotes_atlantico.html"
    ),
]


def safe_inline_json(obj: object) -> str:
    """Serialize JSON safely for embedding inside a <script> tag."""
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def load_optional_json(path: Path) -> tuple[object | None, str]:
    if not path.exists():
        return None, f"ausente ({path.name})"
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return data, f"OK ({path.stat().st_size:,} bytes)"


def build_bundle() -> int:
    html_path = WEB_DIR / "index.html"
    css_path = WEB_DIR / "styles.css"

    if not html_path.exists() or not css_path.exists():
        print("ERROR: Faltan web/index.html o web/styles.css", file=sys.stderr)
        return 1

    html = html_path.read_text(encoding="utf-8")
    css = css_path.read_text(encoding="utf-8")

    # 1. Inlinear styles.css
    css_link_pattern = r'<link\s+rel="stylesheet"\s+href="\./styles\.css"\s*/?>'
    if not re.search(css_link_pattern, html):
        print("ERROR: No se encontró el enlace a ./styles.css en web/index.html", file=sys.stderr)
        return 1
    html = re.sub(
        css_link_pattern,
        lambda _: f"<style>\n{css}\n</style>",
        html,
        count=1,
    )

    # 2. Cargar e inyectar los JSON como globals window.__*_DATA__
    data_specs = [
        ("__LOTES_DATA__", DATA_DIR / "lotes.json"),
        ("__ZONAS_DATA__", DATA_DIR / "zonas.json"),
        ("__LEGAL_DATA__", DATA_DIR / "legal_financial.json"),
    ]
    injected_lines = []
    stats = {}
    for var_name, json_path in data_specs:
        payload, status = load_optional_json(json_path)
        stats[json_path.name] = status
        if payload is not None:
            injected_lines.append(f"window.{var_name}={safe_inline_json(payload)};")
            if var_name == "__LOTES_DATA__" and isinstance(payload, dict):
                stats["lotes_count"] = len(payload.get("lotes", []))
            if var_name == "__ZONAS_DATA__" and isinstance(payload, dict):
                stats["zonas_count"] = len(payload.get("zonas", []))
            if var_name == "__LEGAL_DATA__" and isinstance(payload, dict):
                stats["checklist_count"] = len(payload.get("checklist_legal", []))

    data_script = ""
    if injected_lines:
        data_script = "<script>\n" + "\n".join(injected_lines) + "\n</script>\n"

    # 3. Inlinear los scripts locales web/js/*.js en orden
    js_files = ["map.js", "simulator.js", "checklist.js", "app.js"]
    first_replaced = False
    for js_name in js_files:
        js_path = WEB_DIR / "js" / js_name
        if not js_path.exists():
            print(f"ERROR: Falta {js_path}", file=sys.stderr)
            return 1
        js_code = js_path.read_text(encoding="utf-8").replace("</script>", "<\\/script>")
        script_pattern = rf'<script\s+src="\./js/{re.escape(js_name)}"\s*></script>'
        if not re.search(script_pattern, html):
            print(f"ERROR: No se encontró <script src=\"./js/{js_name}\"> en web/index.html", file=sys.stderr)
            return 1

        prefix = data_script if not first_replaced else ""
        first_replaced = True
        html = re.sub(
            script_pattern,
            lambda _, p=prefix, code=js_code, name=js_name: f"{p}<script data-module=\"{name}\">\n{code}\n</script>",
            html,
            count=1,
        )

    # 4. Escribir en los destinos finales
    for target in OUTPUT_TARGETS:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")
        print(f"Generado: {target} ({target.stat().st_size:,} bytes)")

    print("Datos integrados:", json.dumps(stats, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(build_bundle())
