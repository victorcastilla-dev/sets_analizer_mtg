"""Guía de precios oficial de Cardmarket (descarga pública en JSON). Sin scraping.

Cardmarket publica a diario un fichero con los precios agregados de cada producto
(`idProduct`). Scryfall expone ese mismo identificador como `cardmarket_id` en cada
impresión, de modo que el cruce es exacto por impresión; el acabado se resuelve
con los campos normales o `-foil` de la guía.
"""
import json
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from . import __version__

GUIDE_URL = "https://downloads.s3.cardmarket.com/productCatalog/priceGuide/price_guide_1.json"
SOURCE = "Cardmarket price guide oficial"
METRICS = ("trend", "avg", "low", "avg1", "avg7", "avg30")
MAX_RETRIES = 3


class CardmarketError(RuntimeError):
    pass


def download_guide(cache_dir=".cache/cardmarket"):
    """Descarga la guía (MTG, idGame 1), reutilizando la copia del día si existe."""
    cache = Path(cache_dir) / f"price_guide_1_{date.today().isoformat()}.json"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(GUIDE_URL, headers={"User-Agent": f"MTG-Set-Analyst/{__version__}"})
        for attempt in range(MAX_RETRIES + 1):
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    body = resp.read()
                break
            except (urllib.error.URLError, TimeoutError) as exc:
                if attempt == MAX_RETRIES:
                    raise CardmarketError(f"No se pudo descargar la guía de Cardmarket: {exc}") from exc
                time.sleep(2 ** attempt)
        tmp = cache.with_suffix(".part")
        tmp.write_bytes(body)
        tmp.replace(cache)
    return load_guide(cache)


def load_guide(path):
    """Lee un JSON de guía de precios y devuelve {idProduct: entrada, '_created_at': fecha}."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        entries = {int(p["idProduct"]): p for p in data["priceGuides"]}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CardmarketError(f"Guía de precios de Cardmarket ilegible ({path}): {exc}") from exc
    return {"created_at": data.get("createdAt"), "products": entries, "path": str(path)}


def guide_quotes(rows, guide, metric="trend", fallbacks=()):
    """Cotizaciones de la guía por (scryfall_id, finish), con el formato del CSV importado.

    Devuelve ({clave: [cotización]}, [incidencias]).
    - Un valor 0 o ausente en la guía significa "sin datos" (no "vale 0 €").
    - `fallbacks`: métricas que se prueban, en orden, si `metric` no tiene dato; la fuente
      de cada cotización dice qué campo se usó.
    - nonfoil -> `<metric>`; foil -> `<metric>-foil`.
    - etched -> `<metric>-foil` solo si la impresión no tiene también foil
      (Cardmarket no separa ambos acabados dentro de un mismo producto).
    """
    for name in (metric, *fallbacks):
        if name not in METRICS:
            raise ValueError(f"métrica '{name}' no válida; usa una de {', '.join(METRICS)}")
    products = guide["products"]
    observed = guide.get("created_at") or ""
    quotes, issues = {}, []
    for row in rows:
        product_id = row.get("cardmarket_id")
        label = f"{row['set_code']} #{row['collector_number']} {row['name']} [{row['finish']}]"
        if not product_id:
            issues.append(f"{label}: Scryfall no indica cardmarket_id")
            continue
        entry = products.get(int(product_id))
        if entry is None:
            issues.append(f"{label}: idProduct {product_id} no está en la guía")
            continue
        if row["finish"] == "nonfoil":
            suffix = ""
        elif row["finish"] == "foil" or "foil" not in row.get("print_finishes", []):
            suffix = "-foil"
        else:
            issues.append(f"{label}: etched y foil comparten producto en Cardmarket; sin precio")
            continue
        field, price = None, None
        for name in (metric, *fallbacks):
            value = entry.get(name + suffix)
            if value is not None and float(value) > 0:
                field, price = name + suffix, value
                break
        if price is None:
            continue  # sin datos de mercado para ese acabado
        quotes[(row["scryfall_id"], row["finish"])] = [{
            "cardmarket_product_id": str(product_id),
            "condition": None,
            "price_eur": round(float(price), 2),
            "source": f"{SOURCE} ({field})",
            "observed_at": observed,
            "source_url": GUIDE_URL,
        }]
    return quotes, issues
