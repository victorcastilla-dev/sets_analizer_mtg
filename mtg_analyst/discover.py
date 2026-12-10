"""Detección automática de cartas de listas aparte que pueden salir en los sobres del set.

Scryfall no dice qué cartas van en cada producto, así que esto solo propone
candidatos a partir de tres pistas, todas con `status: pending_verification`:

1. Sets hijos (`parent_set_code` = set) de tipo masterpiece, expansion o eternal:
   bonus sheets como Stardates (SDS), Breaking News (OTP), Big Score (BIG),
   Enchanting Tales (WOT), Multiverse Legends (MUL) o Retro Artifacts (BRR).
   Se descartan tokens, promos, Commander, Alchemy, memorabilia y productos aparte
   como Clue Edition (draft_innovation).
2. Special Guests (SPG) con la misma fecha de salida que el set.
3. The List (PLST) con la misma fecha de salida, salvo que el número de cartas sea
   anormal (Scryfall a veces fecha en bloque reasignaciones de The List).

Antes de darlos por buenos hay que contrastarlos con la guía oficial "Collecting <set>"
de Wizards y pasar el grupo a `verified` con sus `verification_urls`.
"""
from datetime import date

BOOSTER_CHILD_TYPES = {"masterpiece", "expansion", "eternal"}
DATED_EXTRAS = (
    ("spg", "Special Guests", "special_guests"),
    ("plst", "The List", "the_list"),
)
LIST_MAX_CARDS = 400  # por encima, casi seguro no es la tanda de un único set


def _group(name, category, source_code, cards, how):
    return {
        "group_name": name,
        "category": category,
        "source_set_code": source_code,
        "status": "pending_verification",
        "verification_urls": [],
        "products": [],
        "discovered_by": how,
        "cards": [
            {"scryfall_id": c["id"], "name": c.get("name"), "collector_number": c.get("collector_number")}
            for c in cards
        ],
    }


def discover_extras(set_info, all_sets, search):
    """Devuelve (grupos_candidatos, notas).

    `search(query)` debe devolver la lista de impresiones (scryfall.search_cards).
    """
    code = (set_info.get("code") or "").lower()
    released = set_info.get("released_at")
    groups, notes = [], []

    for child in sorted(all_sets, key=lambda s: s.get("code", "")):
        if child.get("parent_set_code") != code or child.get("set_type") not in BOOSTER_CHILD_TYPES:
            continue
        cards = search(f"e:{child['code']}")
        if cards:
            groups.append(_group(child["name"], "bonus_sheet", child["code"], cards,
                                 f"set hijo de tipo {child['set_type']}"))

    if not released:
        notes.append("el set no tiene fecha de salida en Scryfall: no se buscan Special Guests ni The List")
        return groups, notes
    for extra_code, name, category in DATED_EXTRAS:
        cards = search(f"e:{extra_code} date={released}")
        if not cards:
            continue
        if len(cards) > LIST_MAX_CARDS:
            notes.append(
                f"{name}: {len(cards)} cartas con fecha {released}; parece una reasignación masiva "
                f"de Scryfall y no se incluye. Si el set tiene {name}, decláralo en el manifiesto."
            )
            continue
        groups.append(_group(name, category, extra_code, cards, f"misma fecha de salida ({released})"))
    return groups, notes


def merge_discovered(manifest, discovered, set_info):
    """Añade al manifiesto los grupos detectados cuyo source_set_code no esté ya declarado.

    Los grupos escritos a mano (normalmente ya verificados) tienen prioridad.
    Devuelve (manifiesto_nuevo, nombres_de_grupos_añadidos).
    """
    merged = dict(manifest or {})
    merged.setdefault("set_code", set_info.get("code"))
    merged.setdefault("set_name", set_info.get("name"))
    merged.setdefault("verified_on", None)
    merged.setdefault("verification_sources", [])
    merged.setdefault("sealed_products", [])
    groups = list(merged.get("additional_groups", []))
    declared = {(g.get("source_set_code") or "").lower() for g in groups}
    added = []
    for group in discovered:
        if group["source_set_code"].lower() in declared:
            continue
        groups.append(group)
        added.append(group["group_name"])
    merged["additional_groups"] = groups
    merged["discovered_on"] = date.today().isoformat()
    return merged, added
