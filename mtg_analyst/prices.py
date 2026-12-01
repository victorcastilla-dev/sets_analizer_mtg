"""Importación de cotizaciones Cardmarket proporcionadas por el usuario. Sin scraping."""
import csv
import math
import uuid
from datetime import date
from pathlib import Path

# La columna `variant` del CSV identifica el ACABADO (finish) de Scryfall.
# Tratamientos como showcase/borderless son impresiones distintas con su propio
# scryfall_id, así que no se aceptan aquí como variante.
FINISH_ALIASES = {
    "normal": "nonfoil", "nonfoil": "nonfoil", "non-foil": "nonfoil", "non foil": "nonfoil",
    "foil": "foil",
    "etched": "etched", "etched foil": "etched", "etched-foil": "etched",
}


def parse_price(raw):
    text = (raw or "").strip().replace("€", "").replace(" ", "")
    if "," in text and "." in text:  # 1.234,56 -> 1234.56
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", ".")
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise ValueError("precio no finito o negativo")
    return round(value, 2)


def load_cardmarket_prices(path):
    """Devuelve ({(scryfall_id, finish): [cotizaciones]}, [incidencias])."""
    if not path:
        return {}, []
    result, issues = {}, []
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        for line_no, row in enumerate(csv.DictReader(handle), start=2):
            sid = (row.get("scryfall_id") or "").strip().lower()
            raw_variant = (row.get("variant") or "").strip().lower()
            if not sid:
                issues.append(f"línea {line_no}: falta scryfall_id")
                continue
            try:
                uuid.UUID(sid)
            except ValueError:
                issues.append(f"línea {line_no}: scryfall_id '{sid}' no es un UUID válido")
                continue
            finish = FINISH_ALIASES.get(raw_variant)
            if not finish:
                issues.append(
                    f"línea {line_no}: variante '{raw_variant}' no es un acabado válido "
                    f"(usa nonfoil/foil/etched; los tratamientos tienen su propio scryfall_id)"
                )
                continue
            try:
                price = parse_price(row.get("price_eur"))
            except ValueError:
                issues.append(f"línea {line_no}: precio inválido '{row.get('price_eur')}'")
                continue
            observed = (row.get("observed_at") or "").strip()
            try:
                date.fromisoformat(observed[:10])
            except ValueError:
                issues.append(f"línea {line_no}: observed_at '{observed}' no es fecha ISO (AAAA-MM-DD)")
                continue
            result.setdefault((sid, finish), []).append({
                "cardmarket_product_id": (row.get("cardmarket_product_id") or "").strip() or None,
                "condition": (row.get("condition") or "").strip() or None,
                "price_eur": price,
                "source": (row.get("source") or "").strip() or "Cardmarket (CSV importado)",
                "observed_at": observed,
                "source_url": (row.get("source_url") or "").strip() or None,
                "csv_line": line_no,
            })
    return result, issues


def attach_prices(rows, price_map):
    """Asigna a cada fila (impresión, acabado) su cotización más reciente.

    Nunca se copia un precio entre acabados ni entre impresiones.
    Devuelve el conjunto de claves del CSV que se han usado.
    """
    used = set()
    for row in rows:
        key = (row["scryfall_id"], row["finish"])
        quotes = sorted(price_map.get(key, []), key=lambda q: q["observed_at"])
        if quotes:
            used.add(key)
            latest = quotes[-1]
            row.update({
                "cardmarket_price_eur": latest["price_eur"],
                "cardmarket_observed_at": latest["observed_at"],
                "cardmarket_condition": latest["condition"],
                "cardmarket_product_id": latest["cardmarket_product_id"],
                "cardmarket_source": latest["source"],
                "cardmarket_source_url": latest["source_url"],
                "cardmarket_quote_count": len(quotes),
            })
        else:
            row.update({
                "cardmarket_price_eur": None, "cardmarket_observed_at": None,
                "cardmarket_condition": None, "cardmarket_product_id": None,
                "cardmarket_source": None, "cardmarket_source_url": None,
                "cardmarket_quote_count": 0,
            })
    return used


def classify(rows, threshold):
    """Reparte filas en: included / below_threshold / unpriced / lands.

    - Tierras: siempre incluidas, sin umbral.
    - No tierras: incluidas solo con cotización Cardmarket >= umbral.
    - Las que quedan por debajo se conservan aparte para auditoría.
    """
    groups = {"included": [], "below_threshold": [], "unpriced": [], "lands": []}
    for row in rows:
        price = row.get("cardmarket_price_eur")
        if row["is_land"]:
            groups["lands"].append(row)
        elif price is None:
            groups["unpriced"].append(row)
        elif price >= threshold:
            groups["included"].append(row)
        else:
            groups["below_threshold"].append(row)
    return groups
