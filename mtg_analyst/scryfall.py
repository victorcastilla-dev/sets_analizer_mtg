"""Cliente mínimo de la API pública de Scryfall (solo biblioteca estándar).

Respeta las pautas de Scryfall: User-Agent y Accept explícitos, pausa entre
peticiones y reintento con espera ante 429/5xx.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from . import __version__

BASE = "https://api.scryfall.com"
HEADERS = {
    "User-Agent": f"MTG-Set-Analyst/{__version__}",
    "Accept": "application/json",
}
PAUSE = 0.1          # Scryfall pide 50-100 ms entre peticiones
MAX_RETRIES = 4
COLLECTION_BATCH = 75  # límite de /cards/collection


class ScryfallError(RuntimeError):
    pass


def _request(url, payload=None):
    data = None
    headers = dict(HEADERS)
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    for attempt in range(MAX_RETRIES + 1):
        req = urllib.request.Request(url, data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            time.sleep(PAUSE)
            return body
        except urllib.error.HTTPError as exc:
            text = exc.read().decode("utf-8", "replace")
            if exc.code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES:
                retry_after = exc.headers.get("Retry-After")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else 2 ** attempt
                time.sleep(wait)
                continue
            if exc.code == 404:
                return {"object": "error", "code": "not_found", "details": text}
            raise ScryfallError(f"Scryfall respondió {exc.code}: {text[:400]}") from exc
        except urllib.error.URLError as exc:
            if attempt < MAX_RETRIES:
                time.sleep(2 ** attempt)
                continue
            raise ScryfallError(f"No se pudo conectar con Scryfall: {exc.reason}") from exc
    raise ScryfallError("Reintentos agotados")


def get_set(set_code):
    """Metadatos del set (nombre, fecha, número de cartas). Lanza error si no existe."""
    body = _request(f"{BASE}/sets/{urllib.parse.quote(set_code)}")
    if body.get("object") == "error":
        raise ScryfallError(f"El set '{set_code}' no existe en Scryfall")
    return body


def get_all_sets():
    """Lista de todos los sets de Scryfall (para localizar sets hijos de una expansión)."""
    body = _request(f"{BASE}/sets")
    if body.get("object") == "error":
        raise ScryfallError(body.get("details", "No se pudo obtener la lista de sets"))
    return body.get("data", [])


def search_cards(query):
    """Todas las impresiones que cumplen una búsqueda, incluidas variaciones y extras.

    Por defecto /cards/search omite variaciones y extras; aquí se piden
    expresamente para no perder impresiones. Devuelve [] si no hay resultados.
    """
    params = {
        "q": query,
        "order": "set",
        "unique": "prints",
        "include_extras": "true",
        "include_variations": "true",
    }
    url = f"{BASE}/cards/search?{urllib.parse.urlencode(params)}"
    cards = []
    while url:
        body = _request(url)
        if body.get("object") == "error":
            if body.get("code") == "not_found" and not cards:
                return []
            raise ScryfallError(body.get("details", "Error desconocido de Scryfall"))
        cards.extend(body.get("data", []))
        url = body.get("next_page") if body.get("has_more") else None
    return cards


def get_set_cards(set_code):
    """Todas las impresiones del set. El filtrado (tokens, digitales…) se hace después."""
    return search_cards(f"e:{set_code}")


def get_cards_by_ids(scryfall_ids):
    """Descarga impresiones concretas por ID. Devuelve (encontradas, ids_no_encontrados)."""
    ids = list(dict.fromkeys(scryfall_ids))  # sin duplicados, orden estable
    found, missing = [], []
    for start in range(0, len(ids), COLLECTION_BATCH):
        batch = ids[start:start + COLLECTION_BATCH]
        try:
            body = _request(
                f"{BASE}/cards/collection",
                {"identifiers": [{"id": sid} for sid in batch]},
            )
        except ScryfallError:
            body = None  # un ID rechazado invalida el lote: se reintenta uno a uno
        if body is None or body.get("object") == "error":
            for sid in batch:
                try:
                    card = _request(f"{BASE}/cards/{urllib.parse.quote(sid)}")
                except ScryfallError:
                    card = {"object": "error"}
                (missing.append(sid) if card.get("object") == "error" else found.append(card))
            continue
        found.extend(body.get("data", []))
        missing.extend(item.get("id") for item in body.get("not_found", []))
    return found, missing
