import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .export import write_group
from .manifest import annotate, load_manifest
from .normalize import exclusion_reason, explode_finishes, normalize
from .prices import attach_prices, classify, load_cardmarket_prices
from .scryfall import ScryfallError, get_cards_by_ids, get_set, get_set_cards


def _prepare(raw_cards):
    """Filtra no-cartas y desglosa por acabado. Devuelve (filas, Counter de exclusiones)."""
    rows, excluded = [], Counter()
    for card in raw_cards:
        reason = exclusion_reason(card)
        if reason:
            excluded[reason] += 1
            continue
        rows.extend(explode_finishes(normalize(card)))
    return rows, excluded


def _write_groups(groups, output, prefix):
    names = {
        "included": prefix,
        "below_threshold": f"{prefix}_below_threshold",
        "unpriced": f"{prefix}_unpriced",
        "lands": f"{prefix}_lands" if prefix != "main_set" else "lands",
    }
    for key, rows in groups.items():
        rows.sort(key=lambda r: (r["set_code"], _cn_key(r["collector_number"]), r["finish"]))
        write_group(rows, output / names[key])
    return {names[k]: len(v) for k, v in groups.items()}


def _cn_key(number):
    digits = "".join(ch for ch in number or "" if ch.isdigit())
    return (int(digits) if digits else 0, number or "")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # consola de Windows (cp1252)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description="MTG Set Analyst: catálogo Scryfall, cotizaciones Cardmarket y exportación"
    )
    parser.add_argument("--set", required=True, help="Código de set, por ejemplo trk")
    parser.add_argument("--out", help="Carpeta de salida (por defecto output/<set>)")
    parser.add_argument("--prices", help="CSV con cotizaciones Cardmarket verificadas")
    parser.add_argument("--manifest", help="JSON con cartas adicionales y productos")
    parser.add_argument("--threshold", type=float, default=0.30,
                        help="Umbral mínimo en EUR para no tierras (por defecto 0.30)")
    args = parser.parse_args(argv)

    set_code = args.set.strip().lower()
    output = Path(args.out or f"output/{set_code}")
    issues = []

    try:
        set_info = get_set(set_code)
        raw_main = get_set_cards(set_code)
    except ScryfallError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    price_map, price_issues = load_cardmarket_prices(args.prices)
    issues += [f"precios: {msg}" for msg in price_issues]
    manifest, manifest_entries, manifest_issues = load_manifest(args.manifest)
    issues += [f"manifiesto: {msg}" for msg in manifest_issues]

    # --- Set principal ---
    main_rows, excluded = _prepare(raw_main)
    used_keys = attach_prices(main_rows, price_map)
    main_groups = classify(main_rows, args.threshold)
    main_ids = {row["scryfall_id"] for row in main_rows}

    # --- Cartas adicionales declaradas en el manifiesto ---
    additional_counts = {}
    if manifest_entries:
        wanted = [entry["scryfall_id"] for _, entry in manifest_entries]
        try:
            raw_extra, missing = get_cards_by_ids(wanted)
        except ScryfallError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        issues += [f"manifiesto: scryfall_id no encontrado en Scryfall: {sid}" for sid in missing]
        by_id = {card["id"]: card for card in raw_extra}
        extra_rows, seen = [], set()
        for group, entry in manifest_entries:
            sid = entry["scryfall_id"]
            if sid in main_ids:
                issues.append(f"manifiesto: {sid} ({group.get('group_name')}) pertenece al set principal; no se duplica")
                continue
            if (group.get("group_name"), sid) in seen or sid not in by_id:
                continue
            seen.add((group.get("group_name"), sid))
            card = by_id[sid]
            if exclusion_reason(card):
                issues.append(f"manifiesto: {sid} descartado ({exclusion_reason(card)})")
                continue
            for row in explode_finishes(normalize(card)):
                if entry.get("finishes") and row["finish"] not in entry["finishes"]:
                    continue  # el manifiesto restringe los acabados que aparecen en sobre
                extra_rows.append(annotate(row, group, entry))
        used_keys |= attach_prices(extra_rows, price_map)
        additional_counts = _write_groups(classify(extra_rows, args.threshold), output, "additional")

    orphan_keys = sorted(set(price_map) - used_keys)
    issues += [
        f"precios: cotización sin impresión/acabado correspondiente: {sid} [{finish}]"
        for sid, finish in orphan_keys
    ]

    output.mkdir(parents=True, exist_ok=True)
    main_counts = _write_groups(main_groups, output, "main_set")

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool_version": __version__,
        "set": {
            "code": set_code.upper(),
            "name": set_info.get("name"),
            "released_at": set_info.get("released_at"),
            "set_type": set_info.get("set_type"),
            "scryfall_card_count": set_info.get("card_count"),
            "scryfall_uri": set_info.get("scryfall_uri"),
        },
        "catalogue_source": "Scryfall API (include_extras, include_variations, unique=prints)",
        "threshold_eur": args.threshold,
        "unit_of_analysis": "impresión + acabado (scryfall_id + finish)",
        "catalogue": {
            "prints_retrieved": len(raw_main),
            "prints_excluded": dict(excluded),
            "print_finish_rows": len(main_rows),
        },
        "files": {**main_counts, **additional_counts},
        "price_coverage": {
            "csv_rows_loaded": sum(len(v) for v in price_map.values()),
            "main_rows_with_cardmarket_quote": sum(1 for r in main_rows if r["cardmarket_price_eur"] is not None),
            "main_rows_total": len(main_rows),
        },
        "additional_groups_from_manifest": manifest.get("additional_groups", []),
        "sealed_products_from_manifest": manifest.get("sealed_products", []),
        "issues": issues,
        "important_note": (
            "Las cotizaciones corresponden a la impresión y acabado exactos indicados en el CSV. "
            "scryfall_eur_reference es solo orientativo y NO se usa para el umbral. "
            "Las cartas adicionales y productos sellados requieren verificación oficial; "
            "el manifiesto no demuestra por sí mismo su distribución."
        ),
    }
    (output / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    summary = {k: report[k] for k in ("set", "threshold_eur", "catalogue", "files", "price_coverage")}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if issues:
        print(f"\n{len(issues)} incidencia(s) — ver {output / 'report.json'}:", file=sys.stderr)
        for msg in issues[:20]:
            print(f"  - {msg}", file=sys.stderr)
        if len(issues) > 20:
            print(f"  … y {len(issues) - 20} más", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
