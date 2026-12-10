"""Normalización de impresiones y desglose por acabado."""

# Layouts que no son cartas coleccionables del set y se descartan del análisis.
NON_CARD_LAYOUTS = {"token", "double_faced_token", "emblem", "art_series"}

# Precio de referencia de Scryfall por acabado (solo informativo, NO es Cardmarket).
SCRYFALL_PRICE_KEY = {"nonfoil": "eur", "foil": "eur_foil", "etched": "eur_etched"}


def _card_types(type_line):
    """Tipos (sin subtipos) de una cara: 'Legendary Land — Desert' -> {'Legendary', 'Land'}."""
    return set((type_line or "").split("—")[0].split())


def is_land(card):
    """Tierra si la cara frontal tiene el tipo Land.

    Evita falsos positivos de un simple `"Land" in type_line`: subtipos como
    'Lander' o MDFC cuya cara trasera es tierra ('Instant // Land').
    """
    front = (card.get("type_line") or "").split("//")[0]
    return "Land" in _card_types(front)


def has_land_back_face(card):
    faces = (card.get("type_line") or "").split("//")
    return len(faces) > 1 and any("Land" in _card_types(face) for face in faces[1:])


def exclusion_reason(card):
    """Motivo para descartar una impresión del análisis, o None si se conserva."""
    if card.get("layout") in NON_CARD_LAYOUTS:
        return f"layout:{card.get('layout')}"
    if card.get("digital"):
        return "digital_only"
    if "paper" not in (card.get("games") or ["paper"]):
        return "not_in_paper"
    return None


def normalize(card):
    faces = card.get("card_faces") or []
    image = (card.get("image_uris") or {}).get("normal")
    if not image and faces:
        image = (faces[0].get("image_uris") or {}).get("normal")
    return {
        "name": card.get("name"),
        "set_code": (card.get("set") or "").upper(),
        "collector_number": card.get("collector_number"),
        "scryfall_id": card.get("id"),
        "oracle_id": card.get("oracle_id") or (faces[0].get("oracle_id") if faces else None),
        "type_line": card.get("type_line"),
        "is_land": is_land(card),
        "game_changer": bool(card.get("game_changer")),
        "mdfc_land_back": has_land_back_face(card),
        "rarity": card.get("rarity"),
        "language": card.get("lang"),
        "finishes": card.get("finishes") or [],
        "frame_effects": card.get("frame_effects") or [],
        "border_color": card.get("border_color"),
        "full_art": bool(card.get("full_art")),
        "promo_types": card.get("promo_types") or [],
        "booster": card.get("booster"),
        "released_at": card.get("released_at"),
        "scryfall_prices": card.get("prices") or {},
        "scryfall_uri": card.get("scryfall_uri"),
        "cardmarket_id": card.get("cardmarket_id"),
        "cardmarket_url": (card.get("purchase_uris") or {}).get("cardmarket"),
        "image_url": image,
    }


def treatment(print_row):
    """Etiqueta legible del tratamiento visual de la impresión."""
    tags = []
    if print_row["border_color"] == "borderless":
        tags.append("borderless")
    for effect in print_row["frame_effects"]:
        if effect in ("showcase", "extendedart", "inverted", "etched", "fullart"):
            tags.append("extended art" if effect == "extendedart" else effect)
    if print_row["full_art"] and "fullart" not in tags:
        tags.append("full art")
    for promo in print_row["promo_types"]:
        if promo in ("serialized", "surgefoil", "galaxyfoil", "textured",
                     "halofoil", "confettifoil", "doublerainbow", "stepandcompleat",
                     "headliner"):
            tags.append(promo)
    return ", ".join(dict.fromkeys(tags)) or "normal"


def explode_finishes(print_row):
    """Una fila por (impresión, acabado): el umbral se evalúa por acabado."""
    rows = []
    finishes = print_row["finishes"] or ["nonfoil"]
    for finish in finishes:
        row = {k: v for k, v in print_row.items() if k not in ("finishes", "scryfall_prices")}
        row["finish"] = finish
        row["print_finishes"] = list(finishes)
        row["treatment"] = treatment(print_row)
        row["scryfall_eur_reference"] = print_row["scryfall_prices"].get(SCRYFALL_PRICE_KEY.get(finish, ""))
        rows.append(row)
    return rows
