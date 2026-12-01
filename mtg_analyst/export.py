import csv
import json
from pathlib import Path

# Columnas prioritarias, en este orden; el resto se añade detrás alfabéticamente.
PREFERRED = [
    "set_code", "collector_number", "name", "finish", "treatment", "rarity", "type_line",
    "is_land", "cardmarket_price_eur", "cardmarket_observed_at", "cardmarket_condition",
    "cardmarket_quote_count", "scryfall_eur_reference", "additional_group",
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
