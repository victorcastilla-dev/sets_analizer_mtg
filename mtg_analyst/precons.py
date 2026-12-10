"""Analizador de mazos preconstruidos de Commander (precons).

Para cada precon de un set: sus cartas ordenadas por precio, la función de cada una y el
bracket de Commander estimado del mazo con sus motivos.

Fuentes (sin scraping):
- Listas de los mazos: MTGJSON (descarga pública), cada una enlazada a la lista oficial de Wizards.
- Cartas: Scryfall (por scryfall_id), con `game_changer` y `cardmarket_id`.
- Precios: guía oficial de Cardmarket (trend), por impresión y acabado del mazo.
- Funciones: Scryfall Tagger (tags.py).
- Combos de dos cartas: Commander Spellbook (API pública find-my-combos).

Bracket estimado según las reglas de Wizards (revisión de febrero de 2026):
- 2 (Core): sin Game Changers, sin destrucción masiva de tierras, sin combos infinitos de dos
  cartas y pocos turnos extra.
- 3 (Upgraded): hasta 3 Game Changers; combos de dos cartas solo si no son tempranos.
- 4 (Optimized): más de 3 Game Changers, destrucción masiva de tierras o muchos turnos extra.
Los brackets 1 (Exhibition) y 5 (cEDH) dependen de la intención del mazo y no se estiman.
"""
import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

from . import __version__
from .cardmarket import METRICS, CardmarketError, download_guide, guide_quotes, load_guide
from .normalize import explode_finishes, normalize
from .scryfall import ScryfallError, get_all_sets, get_cards_by_ids, get_set, search_cards
from .tags import annotate_functions, fetch_functions

MTGJSON = "https://mtgjson.com/api/v5"
SPELLBOOK = "https://backend.commanderspellbook.com/find-my-combos"
HEADERS = {"User-Agent": f"MTG-Set-Analyst/{__version__}", "Accept": "application/json"}
PRICE_FALLBACKS = ("avg30", "avg7", "low")  # los foils de precon rara vez tienen trend
EXTRA_TURNS_MANY = 3  # a partir de aquí se considera que el mazo puede encadenar turnos extra
BRACKET_NAMES = {2: "Core", 3: "Upgraded", 4: "Optimized"}
RULES_URL = "https://magic.wizards.com/en/news/announcements/commander-brackets-beta-update-february-9-2026"

DECK_FIELDS = [
    "set_principal", "mazo", "set", "fecha", "comandantes", "cartas", "valor_total_eur", "cartas_sin_precio",
    "bracket_estimado", "bracket_nombre", "motivos", "game_changers", "combos_dos_cartas", "lista_oficial",
]
CARD_FIELDS = [
    "set_principal", "mazo", "posicion", "carta", "comandante", "cantidad", "acabado", "set", "numero", "rareza",
    "tipo", "precio_eur", "fuente_precio", "valor_eur", "game_changer", "funciones", "bracket_indicadores", "scryfall_id",
]


class PreconError(RuntimeError):
    pass


def _get_json(url, cache=None, payload=None, timeout=60):
    if cache and Path(cache).exists():
        return json.loads(Path(cache).read_text(encoding="utf-8"))
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = dict(HEADERS, **({"Content-Type": "application/json"} if payload is not None else {}))
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            break
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == 3:
                raise PreconError(f"No se pudo leer {url}: {exc}") from exc
            time.sleep(2 ** attempt)
    if cache:
        Path(cache).parent.mkdir(parents=True, exist_ok=True)
        Path(cache).write_text(json.dumps(body), encoding="utf-8")
    return body


def commander_set_codes(set_code, all_sets):
    """El propio código si es un set de Commander, o los sets de Commander hijos del set."""
    code = set_code.lower()
    own = next((s for s in all_sets if s["code"] == code), None)
    if own and own.get("set_type") == "commander":
        return [code]
    return [s["code"] for s in all_sets if s.get("parent_set_code") == code and s.get("set_type") == "commander"]


def list_precons(codes, cache_dir):
    today = date.today().isoformat()
    deck_list = _get_json(f"{MTGJSON}/DeckList.json", Path(cache_dir) / f"DeckList_{today}.json")["data"]
    wanted = {c.upper() for c in codes}
    return [d for d in deck_list if d.get("type") == "Commander Deck" and d.get("code", "").upper() in wanted]


def load_deck(file_name, cache_dir):
    return _get_json(f"{MTGJSON}/decks/{file_name}.json", Path(cache_dir) / "decks" / f"{file_name}.json")["data"]


def deck_entries(deck):
    """[(entrada, es_comandante)] de comandantes y mazo principal."""
    return [(e, True) for e in deck.get("commander", [])] + [(e, False) for e in deck.get("mainBoard", [])]


def _finish(entry):
    if entry.get("isEtched"):
        return "etched"
    return "foil" if entry.get("isFoil") else "nonfoil"


def two_card_combos(deck, entries):
    """Combos infinitos o de victoria de dos cartas que el mazo ya contiene (Commander Spellbook)."""
    payload = {
        "commanders": [{"card": e["name"], "quantity": 1} for e, is_cmd in entries if is_cmd],
        "main": [{"card": e["name"], "quantity": e.get("count", 1)} for e, is_cmd in entries if not is_cmd],
    }
    body = _get_json(SPELLBOOK, payload=payload, timeout=90)
    combos = []
    for combo in (body.get("results") or {}).get("included", []):
        cards = [u["card"]["name"] for u in combo.get("uses", [])]
        produces = [p["feature"]["name"] for p in combo.get("produces", [])]
        decisive = any("infinite" in p.lower() or p.lower() == "win the game" for p in produces)
        if len(cards) == 2 and decisive:
            combos.append({"cartas": cards, "produce": produces, "mana_necesario": combo.get("manaNeeded"),
                           "mana_value_necesario": combo.get("manaValueNeeded"),
                           "url": f"https://commanderspellbook.com/combo/{combo.get('id')}/"})
    return combos


def estimate_bracket(rows, combos):
    """Bracket mínimo estimado y motivos, a partir de las filas anotadas y los combos."""
    def names(indicator):
        return sorted({r["carta"] for r in rows if indicator in (r["bracket_indicadores"] or "")})
    game_changers = names("Game Changer")
    land_denial = names("Destrucción masiva de tierras")
    extra_turns = names("Turno extra")
    bracket, reasons = 2, []
    if game_changers:
        bracket = max(bracket, 3 if len(game_changers) <= 3 else 4)
        reasons.append(f"{len(game_changers)} Game Changer(s): {', '.join(game_changers)}")
    if combos is None:
        reasons.append("combos de dos cartas no comprobados (Commander Spellbook no respondió)")
    elif combos:
        bracket = max(bracket, 3)
        reasons.append(f"{len(combos)} combo(s) de dos cartas: "
                       + "; ".join(" + ".join(c["cartas"]) for c in combos)
                       + ". Si alguno es temprano (antes del turno 6 aprox.) el mazo sería bracket 4")
    if land_denial:
        bracket = 4
        reasons.append(f"destrucción masiva de tierras: {', '.join(land_denial)}")
    if len(extra_turns) >= EXTRA_TURNS_MANY:
        bracket = 4
        reasons.append(f"{len(extra_turns)} cartas de turno extra (puede encadenarlos): {', '.join(extra_turns)}")
    elif extra_turns:
        reasons.append(f"turnos extra en número bajo ({', '.join(extra_turns)}): admitido en brackets 2 y 3")
    if bracket == 2 and not reasons:
        reasons.append("sin Game Changers, sin destrucción masiva de tierras, sin combos de dos cartas")
    return {"bracket_estimado": bracket, "nombre": BRACKET_NAMES[bracket], "motivos": reasons,
            "game_changers": game_changers, "destruccion_masiva_tierras": land_denial, "turnos_extra": extra_turns}


def analyze_deck(deck, guide, metric="trend", check_combos=True):
    entries = deck_entries(deck)
    ids = [e["identifiers"]["scryfallId"] for e, _ in entries if e.get("identifiers", {}).get("scryfallId")]
    cards, missing = get_cards_by_ids(ids)
    by_id = {c["id"]: c for c in cards}
    issues = [f"scryfall_id no encontrado: {sid}" for sid in missing]

    rows, price_rows = [], []
    for entry, is_cmd in entries:
        card = by_id.get(entry.get("identifiers", {}).get("scryfallId"))
        if not card:
            issues.append(f"{entry.get('name')}: sin carta de Scryfall")
            continue
        finish = _finish(entry)
        options = explode_finishes(normalize(card))
        printed = next((o for o in options if o["finish"] == finish), options[0])
        price_rows.append(printed)
        rows.append({"_print": printed, "mazo": deck["name"], "carta": card["name"], "comandante": is_cmd,
                     "cantidad": entry.get("count", 1), "acabado": printed["finish"],
                     "set": printed["set_code"], "numero": printed["collector_number"],
                     "rareza": printed["rarity"], "tipo": printed["type_line"],
                     "scryfall_id": printed["scryfall_id"], "imagen": printed["image_url"],
                     "cardmarket_url": printed["cardmarket_url"], "scryfall_url": printed["scryfall_uri"]})

    quotes, price_issues = guide_quotes(price_rows, guide, metric, PRICE_FALLBACKS) if guide else ({}, [])
    issues += price_issues
    functions, tag_issues = fetch_functions(price_rows, search_cards)
    issues += tag_issues
    annotate_functions(price_rows, functions)
    for row in rows:
        printed = row.pop("_print")
        quote = quotes.get((printed["scryfall_id"], printed["finish"]))
        price = quote[0]["price_eur"] if quote else None
        row.update({"precio_eur": price,
                    "fuente_precio": quote[0]["source"].split("(")[-1].rstrip(")") if quote else None, "valor_eur": round(price * row["cantidad"], 2) if price is not None else None,
                    "game_changer": printed["game_changer"], "funciones": printed["funciones"],
                    "bracket_indicadores": printed["bracket_indicadores"]})
    rows.sort(key=lambda r: (-(r["precio_eur"] if r["precio_eur"] is not None else -1), r["carta"]))
    for pos, row in enumerate(rows, start=1):
        row["posicion"] = pos

    combos = None
    if check_combos:
        try:
            combos = two_card_combos(deck, entries)
        except PreconError as exc:
            issues.append(str(exc))
    priced = [r for r in rows if r["valor_eur"] is not None]
    summary = {
        "mazo": deck["name"], "set": deck.get("code"), "fecha": deck.get("releaseDate"),
        "lista_oficial": deck.get("source"),
        "comandantes": [r["carta"] for r in rows if r["comandante"]],
        "cartas": sum(r["cantidad"] for r in rows),
        "valor_total_eur": round(sum(r["valor_eur"] for r in priced), 2),
        "cartas_sin_precio": [r["carta"] for r in rows if r["precio_eur"] is None],
        "top5": [f"{r['carta']} ({r['precio_eur']:.2f} €)" for r in rows[:5] if r["precio_eur"] is not None],
        "bracket": estimate_bracket(rows, combos),
        "combos_dos_cartas": combos,
        "incidencias": issues,
    }
    return summary, rows


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Analizador de precons de Commander: cartas por precio, funciones y bracket")
    parser.add_argument("--set", required=True, help="Set de Commander (trc) o el set principal (trk)")
    parser.add_argument("--out", help="Carpeta de salida (por defecto output/<set>-precons)")
    parser.add_argument("--no-collector", action="store_true", help="Excluir las Collector's Edition")
    parser.add_argument("--cm-guide", help="Guía de Cardmarket ya descargada (si no, se descarga la de hoy)")
    parser.add_argument("--cm-metric", choices=METRICS, default="trend", help="Métrica de la guía (por defecto trend)")
    parser.add_argument("--no-combos", action="store_true", help="No consultar Commander Spellbook")
    parser.add_argument("--cache", default=".cache/mtgjson", help="Caché de MTGJSON")
    args = parser.parse_args(argv)

    code = args.set.strip().lower()
    output = Path(args.out or f"output/{code}-precons")
    try:
        info = get_set(code)
        all_sets = get_all_sets()
        codes = commander_set_codes(code, all_sets)
        # Set al que pertenecen los precons (para unirlos con el análisis del set principal)
        main_code = (info.get("parent_set_code") if info.get("set_type") == "commander" else code) or code
        if not codes:
            print(f"Error: '{code}' no es un set de Commander ni tiene sets de Commander asociados", file=sys.stderr)
            return 2
        decks = list_precons(codes, args.cache)
        guide = load_guide(args.cm_guide) if args.cm_guide else download_guide()
    except (ScryfallError, PreconError, CardmarketError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.no_collector:
        decks = [d for d in decks if "collector" not in d["name"].lower()]
    if not decks:
        print(f"MTGJSON no tiene precons para {', '.join(codes).upper()} todavía", file=sys.stderr)
        return 1

    summaries, all_rows = [], []
    for meta in decks:
        print(f"Analizando {meta['name']}…", file=sys.stderr)
        try:
            deck = load_deck(meta["fileName"], args.cache)
            summary, rows = analyze_deck(deck, guide, args.cm_metric, not args.no_combos)
        except (ScryfallError, PreconError) as exc:
            print(f"  error: {exc}", file=sys.stderr)
            continue
        summaries.append(summary)
        all_rows += rows

    output.mkdir(parents=True, exist_ok=True)
    with (output / "precon_cards.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CARD_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in all_rows:
            writer.writerow({**row, "set_principal": main_code.upper(), "comandante": "sí" if row["comandante"] else "no",
                             "game_changer": "sí" if row["game_changer"] else "no"})
    with (output / "precon_decks.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=DECK_FIELDS)
        writer.writeheader()
        for s in summaries:
            b = s["bracket"]
            writer.writerow({
                "set_principal": main_code.upper(), "mazo": s["mazo"], "set": s["set"], "fecha": s["fecha"],
                "comandantes": " / ".join(s["comandantes"]), "cartas": s["cartas"],
                "valor_total_eur": s["valor_total_eur"], "cartas_sin_precio": len(s["cartas_sin_precio"]),
                "bracket_estimado": b["bracket_estimado"], "bracket_nombre": b["nombre"],
                "motivos": " | ".join(b["motivos"]), "game_changers": ", ".join(b["game_changers"]),
                "combos_dos_cartas": "" if s["combos_dos_cartas"] is None else
                    "; ".join(" + ".join(c["cartas"]) for c in s["combos_dos_cartas"]),
                "lista_oficial": s["lista_oficial"],
            })
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool_version": __version__,
        "commander_sets": [c.upper() for c in codes],
        "fuentes": {"listas": "MTGJSON (listas oficiales de Wizards)", "precios": f"Cardmarket price guide ({args.cm_metric}; si falta: {', '.join(PRICE_FALLBACKS)}; 'low' es el precio mínimo a la venta, no una venta)",
                    "funciones": "Scryfall Tagger", "combos": None if args.no_combos else "Commander Spellbook",
                    "reglas_bracket": RULES_URL},
        "nota_bracket": "Estimación según los criterios comprobables de Wizards; los brackets 1 y 5 dependen de la "
                        "intención del mazo. Turnos extra: se considera 'encadenar' a partir de "
                        f"{EXTRA_TURNS_MANY} cartas.",
        "precons": summaries,
    }
    (output / "precon_cards.json").write_text(
        json.dumps([{**r, "set_principal": main_code.upper()} for r in all_rows], ensure_ascii=False, indent=1),
        encoding="utf-8")
    (output / "precons.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for s in summaries:
        b = s["bracket"]
        print(f"{s['mazo']}: {s['cartas']} cartas, {s['valor_total_eur']:.2f} €, bracket {b['bracket_estimado']} "
              f"({b['nombre']}) — {'; '.join(b['motivos'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
