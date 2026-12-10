"""Funciones de cada carta (etiquetas de Scryfall Tagger) e indicadores de bracket de Commander.

- `game_changer` viene en el propio objeto de carta de Scryfall (lista oficial de Wizards).
- Las funciones salen de las etiquetas de oráculo de Scryfall Tagger (`otag:`), que mantiene
  la comunidad de Scryfall. Son por carta (oracle_id), no por impresión.
- "stax (aprox.)" no es una etiqueta: Scryfall no tiene `stax`. Se aproxima con hatebear y
  destrucción masiva de tierras, y se marca como aproximación.
- Indicadores de bracket: los criterios de Wizards para los brackets de Commander que se
  pueden detectar por carta: Game Changer, turno extra y destrucción masiva de tierras.
  Los tutores dejaron de ser criterio en octubre de 2025 (siguen como función). Los combos de
  dos cartas se evalúan por mazo (precons.py), no carta a carta.
"""

# (etiqueta de Scryfall Tagger, función mostrada). Varias etiquetas pueden dar la misma función.
TAGS = [
    ("ramp", "ramp"),
    ("mana-rock", "ramp"),
    ("mana-dork", "ramp"),
    ("removal", "removal"),
    ("board-wipe", "board wipe"),
    ("tutor", "tutor"),
    ("draw", "robo"),
    ("card-advantage", "ventaja de cartas"),
    ("counterspell", "counterspell"),
    ("extra-turn", "turno extra"),
    ("mass-land-denial", "destrucción masiva de tierras"),
    ("hatebear", "hatebear"),
    ("graveyard-hate", "odio al cementerio"),
    ("protection", "protección"),
    ("recursion", "recursión"),
    ("alternate-win-condition", "victoria alternativa"),
]
FUNCTION_ORDER = list(dict.fromkeys(label for _, label in TAGS)) + ["stax (aprox.)"]
STAX_FROM = {"hatebear", "destrucción masiva de tierras"}
BRACKET_FROM_FUNCTION = {
    "turno extra": "Turno extra",
    "destrucción masiva de tierras": "Destrucción masiva de tierras",
}
SOURCE = "Scryfall Tagger (otag) + campo game_changer de Scryfall"


def _oracle_id(card):
    return card.get("oracle_id") or ((card.get("card_faces") or [{}])[0].get("oracle_id"))


def scope_query(rows):
    """Cláusula de búsqueda que cubre exactamente los sets (y fechas) de las filas analizadas.

    Para listas compartidas entre sets (Special Guests, The List) se añade la fecha de salida,
    así la consulta no recorre miles de cartas de otros sets.
    """
    pairs = sorted({((r.get("set_code") or "").lower(), r.get("released_at") or "") for r in rows})
    clauses = [f"(e:{code} date={date})" if date else f"e:{code}" for code, date in pairs if code]
    return "(" + " or ".join(clauses) + ")" if clauses else ""


def fetch_functions(rows, search):
    """Devuelve ({oracle_id: set(funciones)}, [incidencias]). `search` = scryfall.search_cards."""
    scope = scope_query(rows)
    functions, issues = {}, []
    if not scope:
        return functions, issues
    for tag, label in TAGS:
        try:
            cards = search(f"otag:{tag} {scope}")
        except Exception as exc:  # una etiqueta fallida no debe tumbar el análisis
            issues.append(f"etiquetas: no se pudo consultar otag:{tag} ({exc})")
            continue
        for card in cards:
            oid = _oracle_id(card)
            if oid:
                functions.setdefault(oid, set()).add(label)
    return functions, issues


def annotate_functions(rows, functions):
    """Añade a cada fila `funciones` y `bracket_indicadores` (texto separado por comas)."""
    for row in rows:
        found = set(functions.get(row.get("oracle_id"), set()))
        if found & STAX_FROM:
            found.add("stax (aprox.)")
        row["funciones"] = ", ".join(f for f in FUNCTION_ORDER if f in found)
        bracket = ["Game Changer"] if row.get("game_changer") else []
        bracket += [BRACKET_FROM_FUNCTION[f] for f in BRACKET_FROM_FUNCTION if f in found]
        row["bracket_indicadores"] = ", ".join(bracket)
    return rows
