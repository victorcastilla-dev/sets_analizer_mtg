"""Carga y validación del manifiesto de cartas adicionales y productos sellados."""
import json
import uuid
from pathlib import Path

VALID_STATUS = {"verified", "pending_verification", "not_applicable"}


def load_manifest(path):
    """Devuelve (manifiesto, [(grupo, entrada_de_carta)], [incidencias])."""
    if not path:
        return {}, [], []
    return parse_manifest(json.loads(Path(path).read_text(encoding="utf-8")))


def parse_manifest(manifest):
    """Valida un manifiesto ya cargado. Misma salida que load_manifest."""
    entries, issues = [], []
    for index, group in enumerate(manifest.get("additional_groups", [])):
        name = group.get("group_name") or f"grupo #{index + 1}"
        status = group.get("status")
        if status not in VALID_STATUS:
            issues.append(f"{name}: status '{status}' no válido ({', '.join(sorted(VALID_STATUS))})")
        if status == "verified" and not group.get("verification_urls"):
            issues.append(f"{name}: marcado como verified sin verification_urls")
        for card in group.get("cards", []):
            entry = {"scryfall_id": card} if isinstance(card, str) else dict(card)
            sid = (entry.get("scryfall_id") or "").strip().lower()
            if not sid:
                issues.append(f"{name}: carta sin scryfall_id ({entry})")
                continue
            try:
                uuid.UUID(sid)
            except ValueError:
                issues.append(f"{name}: scryfall_id '{sid}' no es un UUID válido")
                continue
            entry["scryfall_id"] = sid
            entries.append((group, entry))
    return manifest, entries, issues


def annotate(row, group, entry):
    """Añade a una fila los metadatos de procedencia del manifiesto."""
    row.update({
        "additional_group": group.get("group_name"),
        "additional_category": group.get("category"),
        "additional_status": group.get("status"),
        "appears_in_products": entry.get("products") or group.get("products") or [],
        "published_odds": entry.get("published_odds"),
        "verification_urls": group.get("verification_urls") or [],
        "discovered_by": group.get("discovered_by"),
    })
    return row
