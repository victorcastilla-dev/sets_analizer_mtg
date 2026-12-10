"""Genera la web visual (carpeta estática) con el análisis de los sets recientes.

    python -m mtg_analyst.web                  # últimos 12 sets + los nuevos que salgan
    python -m mtg_analyst.web --sets trk,mkm   # sets concretos
    python -m mtg_analyst.web --skip-analysis  # solo rehacer la web con los análisis ya hechos
    python -m mtg_analyst.web --open           # abrirla en el navegador al terminar

El resultado (`site/`) es HTML + JS sin servidor: se abre con doble clic en `site/index.html`
o se sube tal cual a cualquier alojamiento estático (GitHub Pages, Netlify…).
"""
import argparse
import json
import shutil
import sys
import webbrowser
from datetime import date, datetime, timezone
from pathlib import Path

from . import __version__, cli, precons
from .cardmarket import CardmarketError, download_guide
from .scryfall import ScryfallError, get_all_sets

STATIC = Path(__file__).parent / "webapp"
MAIN_TYPES = {"expansion", "core"}
DEFAULT_COUNT = 12
GROUP_FILES = {  # fichero del análisis -> clave de grupo en la web
    "main_set": "incl", "main_set_below_threshold": "bajo", "main_set_unpriced": "sin", "lands": "tierra",
    "additional": "incl", "additional_below_threshold": "bajo", "additional_unpriced": "sin",
    "additional_lands": "tierra",
}


def _split(text):
    return [x.strip() for x in (text or "").split(",") if x.strip()]


def recent_sets(all_sets, count=DEFAULT_COUNT, today=None):
    """Las `count` expansiones principales en papel más recientes ya publicadas."""
    today = (today or date.today()).isoformat()
    main = [s for s in all_sets
            if s.get("set_type") in MAIN_TYPES and not s.get("digital") and not s.get("parent_set_code")
            and (s.get("released_at") or "9999") <= today and s.get("card_count")]
    main.sort(key=lambda s: s["released_at"], reverse=True)
    return main[:count]


def analyze(code, work, guide_path, manifest_dir=Path("manifests")):
    """Ejecuta el análisis del set y de sus precons. Devuelve (ok_set, ok_precons)."""
    args = ["--set", code, "--cm-guide", guide_path, "--auto-extras", "--out", str(work / code)]
    manifest = manifest_dir / f"{code}.json"
    if manifest.exists():
        args += ["--manifest", str(manifest)]
    ok_set = cli.main(args) == 0
    ok_precons = precons.main(["--set", code, "--cm-guide", guide_path, "--out", str(work / f"{code}-precons")]) == 0
    return ok_set, ok_precons


def _card(row, key):
    return {
        "n": row["name"], "s": row["set_code"], "c": row["collector_number"], "f": row["finish"],
        "t": row.get("treatment") or "normal", "r": row.get("rarity"), "ty": row.get("type_line"),
        "l": 1 if row.get("is_land") else 0, "g": 1 if row.get("game_changer") else 0,
        "fn": _split(row.get("funciones")), "b": _split(row.get("bracket_indicadores")),
        "p": row.get("cardmarket_price_eur"),
        "ps": ((row.get("cardmarket_source") or "").split("(")[-1].rstrip(")") or None)
        if row.get("cardmarket_source") else None,
        "o": row.get("additional_group") or "", "k": key,
        "img": row.get("image_url"), "cm": row.get("cardmarket_url"), "sf": row.get("scryfall_uri"),
    }


def set_payload(set_dir, precon_dir, set_info, threshold):
    report = json.loads((set_dir / "report.json").read_text(encoding="utf-8"))
    cards, groups = [], {}
    for name, key in GROUP_FILES.items():
        path = set_dir / f"{name}.json"
        if not path.exists():
            continue
        for row in json.loads(path.read_text(encoding="utf-8")):
            cards.append(_card(row, key))
            group = row.get("additional_group")
            if group and group not in groups:
                groups[group] = {
                    "nombre": group, "categoria": row.get("additional_category"),
                    "estado": row.get("additional_status"), "fuentes": row.get("verification_urls") or [],
                    "productos": row.get("appears_in_products") or [],
                    "probabilidades": row.get("published_odds"), "detectado": row.get("discovered_by"),
                }
    for name, counts in report.get("additional_by_group", {}).items():
        if name in groups:
            groups[name]["cartas"] = sum(v for k, v in counts.items() if k != "status")
    payload = {
        "code": set_info["code"], "nombre": set_info.get("name"), "fecha": set_info.get("released_at"),
        "icono": set_info.get("icon_svg_uri"), "umbral": threshold,
        "guia": (report.get("price_coverage", {}).get("cardmarket_guide") or {}).get("created_at"),
        "generado": report.get("generated_at"), "cartas": cards, "listas": list(groups.values()),
        "incidencias": len(report.get("issues", [])), "precons": None,
    }
    if (precon_dir / "precons.json").exists() and (precon_dir / "precon_cards.json").exists():
        info = json.loads((precon_dir / "precons.json").read_text(encoding="utf-8"))
        rows = json.loads((precon_dir / "precon_cards.json").read_text(encoding="utf-8"))
        decks = []
        for d in info["precons"]:
            b = d["bracket"]
            decks.append({
                "mazo": d["mazo"], "set": d["set"], "fecha": d["fecha"], "comandantes": d["comandantes"],
                "cartas": d["cartas"], "valor": d["valor_total_eur"], "sin_precio": d["cartas_sin_precio"],
                "bracket": b["bracket_estimado"], "bracket_nombre": b["nombre"], "motivos": b["motivos"],
                "game_changers": b["game_changers"], "combos": d["combos_dos_cartas"],
                "lista_oficial": d["lista_oficial"],
                "lista": [{
                    "n": r["carta"], "cmd": 1 if r["comandante"] else 0, "q": r["cantidad"], "f": r["acabado"],
                    "s": r["set"], "c": r["numero"], "r": r["rareza"], "ty": r["tipo"], "p": r["precio_eur"],
                    "ps": r["fuente_precio"], "v": r["valor_eur"], "g": 1 if r["game_changer"] else 0,
                    "fn": _split(r["funciones"]), "b": _split(r["bracket_indicadores"]),
                    "img": r.get("imagen"), "cm": r.get("cardmarket_url"), "sf": r.get("scryfall_url"),
                } for r in rows if r["mazo"] == d["mazo"]],
            })
        payload["precons"] = {"sets": info.get("commander_sets"), "mazos": decks, "reglas": info["fuentes"]["reglas_bracket"]}
    return payload


def summary(payload):
    included = [c for c in payload["cartas"] if c["k"] == "incl"]
    priced = [c for c in payload["cartas"] if c["p"] is not None]
    top = max(priced, key=lambda c: c["p"], default=None)
    return {
        "code": payload["code"], "nombre": payload["nombre"], "fecha": payload["fecha"], "icono": payload["icono"],
        "filas": len(payload["cartas"]), "con_valor": len(included),
        "listas": [g["nombre"] for g in payload["listas"]],
        "mazos": len(payload["precons"]["mazos"]) if payload["precons"] else 0,
        "top": {"n": top["n"], "p": top["p"], "img": top["img"], "f": top["f"]} if top else None,
    }


def _js(var_assign, data):
    return f"{var_assign} = {json.dumps(data, ensure_ascii=False, separators=(',', ':'))};\n"


def build_site(codes, sets_by_code, work, out, threshold=0.30):
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(STATIC, out)
    (out / "data" / "sets").mkdir(parents=True, exist_ok=True)
    index = []
    for code in codes:
        set_dir = work / code
        if not (set_dir / "report.json").exists():
            print(f"  {code.upper()}: sin análisis, se omite", file=sys.stderr)
            continue
        payload = set_payload(set_dir, work / f"{code}-precons", sets_by_code[code], threshold)
        (out / "data" / "sets" / f"{code}.js").write_text(
            "window.MTG_DATA = window.MTG_DATA || {};\n" + _js(f"window.MTG_DATA[{json.dumps(code)}]", payload),
            encoding="utf-8")
        index.append(summary(payload))
    index.sort(key=lambda s: s["fecha"] or "", reverse=True)
    meta = {
        "generado": datetime.now(timezone.utc).isoformat(timespec="minutes"), "version": __version__,
        "guia": next((json.loads((work / c / "report.json").read_text(encoding="utf-8"))
                      ["price_coverage"]["cardmarket_guide"] or {}).get("created_at")
                     for c in codes if (work / c / "report.json").exists()) if index else None,
        "umbral": threshold, "sets": index,
    }
    (out / "data" / "index.js").write_text(_js("window.MTG_INDEX", meta), encoding="utf-8")
    return index


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Genera la web visual de MTG Set Analyst")
    parser.add_argument("--sets", help="Códigos separados por comas (por defecto, los últimos sets publicados)")
    parser.add_argument("--count", type=int, default=DEFAULT_COUNT, help="Cuántos sets recientes (por defecto 12)")
    parser.add_argument("--out", default="site", help="Carpeta de la web (por defecto site/)")
    parser.add_argument("--work", default=".cache/web", help="Carpeta de los análisis intermedios")
    parser.add_argument("--skip-analysis", action="store_true", help="No analizar; rehacer la web con lo ya analizado")
    parser.add_argument("--open", action="store_true", help="Abrir la web en el navegador al terminar")
    args = parser.parse_args(argv)

    try:
        all_sets = get_all_sets()
    except ScryfallError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    by_code = {s["code"]: s for s in all_sets}
    if args.sets:
        codes = [c.strip().lower() for c in args.sets.split(",") if c.strip()]
        unknown = [c for c in codes if c not in by_code]
        if unknown:
            print(f"Error: sets desconocidos en Scryfall: {', '.join(unknown)}", file=sys.stderr)
            return 2
    else:
        codes = [s["code"] for s in recent_sets(all_sets, args.count)]
    print(f"Sets: {', '.join(c.upper() for c in codes)}", file=sys.stderr)

    work = Path(args.work)
    if not args.skip_analysis:
        try:
            guide = download_guide()
        except CardmarketError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        for i, code in enumerate(codes, 1):
            print(f"[{i}/{len(codes)}] Analizando {code.upper()}…", file=sys.stderr)
            try:
                ok_set, ok_precons = analyze(code, work, guide["path"])
            except Exception as exc:  # un set roto no debe impedir publicar el resto
                print(f"  {code.upper()}: error inesperado: {exc}", file=sys.stderr)
                continue
            if not ok_set:
                print(f"  {code.upper()}: el análisis falló", file=sys.stderr)
            if not ok_precons:
                print(f"  {code.upper()}: sin precons (o no se pudieron analizar)", file=sys.stderr)

    index = build_site(codes, by_code, work, args.out)
    page = Path(args.out).resolve() / "index.html"
    print(f"Web generada con {len(index)} sets: {page}")
    if args.open:
        webbrowser.open(page.as_uri())
    return 0 if index else 1


if __name__ == "__main__":
    sys.exit(main())
