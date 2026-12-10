import csv
import json
from pathlib import Path

# Columnas prioritarias, en este orden; el resto se añade detrás alfabéticamente.
PREFERRED = [
    "set_code", "collector_number", "name", "finish", "treatment", "rarity", "type_line",
    "is_land", "game_changer", "funciones", "bracket_indicadores", "cardmarket_price_eur", "cardmarket_observed_at", "cardmarket_condition",
    "cardmarket_quote_count", "cardmarket_source", "scryfall_eur_reference", "additional_group",
    "additional_category", "additional_status", "language", "scryfall_id",
]


def _columns(rows):
    present = {key for row in rows for key in row}
    head = [c for c in PREFERRED if c in present]
    return head + sorted(present - set(head))


def write_group(rows, prefix):
    prefix = Path(prefix)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    json_path = prefix.with_suffix(".json")
    csv_path = prefix.with_suffix(".csv")
    json_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = _columns(rows) or PREFERRED
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
                for key, value in row.items()
            })
    return str(csv_path), str(json_path)


# CSV plano para el panel visual: una fila por impresión y acabado, del set y de las
# listas aparte, con su origen y su grupo. Varios sets se pueden concatenar (combine.py).
DASHBOARD_FIELDS = [
    "set", "set_nombre", "set_fecha", "origen", "grupo", "verificacion", "fuente", "probabilidades",
    "numero", "nombre", "acabado", "tratamiento", "rareza", "precio_eur", "scryfall_eur",
    "game_changer", "funciones", "bracket_indicadores", "clave",
]
MAIN_ORIGIN = "Set principal"
GROUP_LABELS = {"included": "Incluida", "below_threshold": "Bajo umbral",
                "unpriced": "Sin precio", "lands": "Tierra"}


def _odds_text(odds):
    if isinstance(odds, dict):
        return "; ".join(f"{k}: {v}" for k, v in odds.items())
    return "" if odds is None else str(odds)


def dashboard_rows(set_info, main_groups, extra_groups):
    code = (set_info.get("code") or "").upper()
    out = []
    for origin_groups, is_main in ((main_groups, True), (extra_groups, False)):
        for key, rows in origin_groups.items():
            for r in rows:
                origin = MAIN_ORIGIN if is_main else r.get("additional_group") or "Adicional"
                out.append({
                    "set": code,
                    "set_nombre": set_info.get("name"),
                    "set_fecha": set_info.get("released_at"),
                    "origen": origin,
                    "grupo": GROUP_LABELS[key],
                    "verificacion": "" if is_main else r.get("additional_status") or "",
                    "fuente": "" if is_main else (r.get("verification_urls") or [""])[0],
                    "probabilidades": "" if is_main else _odds_text(r.get("published_odds")),
                    "numero": r["collector_number"],
                    "nombre": r["name"],
                    "acabado": r["finish"],
                    "tratamiento": r["treatment"],
                    "rareza": r["rarity"],
                    "precio_eur": r.get("cardmarket_price_eur"),
                    "scryfall_eur": r.get("scryfall_eur_reference"),
                    "game_changer": "sí" if r.get("game_changer") else "no",
                    "funciones": r.get("funciones", ""),
                    "bracket_indicadores": r.get("bracket_indicadores", ""),
                    "clave": f'{code}|{origin}|{r["set_code"]}|{r["collector_number"]}|{r["finish"]}',
                })
    return out


def write_dashboard_csv(path, set_info, main_groups, extra_groups):
    rows = dashboard_rows(set_info, main_groups, extra_groups)
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=DASHBOARD_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)
