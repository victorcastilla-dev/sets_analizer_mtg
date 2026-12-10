"""Tests sin red: clasificación, precios y desglose por acabado."""
import pytest

from mtg_analyst.normalize import exclusion_reason, explode_finishes, is_land, normalize, treatment
from mtg_analyst.prices import attach_prices, classify, load_cardmarket_prices, parse_price


def card(type_line, finishes=("nonfoil", "foil"), **extra):
    base = {
        "id": extra.pop("id", "11111111-1111-4111-8111-111111111111"), "name": "X", "set": "tst", "collector_number": "1",
        "type_line": type_line, "finishes": list(finishes), "lang": "en",
        "prices": {"eur": "0.10", "eur_foil": "0.50"}, "games": ["paper"], "layout": "normal",
    }
    base.update(extra)
    return base


@pytest.mark.parametrize("type_line,expected", [
    ("Land", True),
    ("Basic Land — Forest", True),
    ("Artifact Land", True),
    ("Land Creature — Forest Dryad", True),
    ("Token Artifact — Lander", False),      # subtipo que contiene "Land"
    ("Instant // Land", False),               # MDFC: cara frontal no es tierra
    ("Land // Land", True),
    ("Creature — Elf", False),
])
def test_is_land(type_line, expected):
    assert is_land({"type_line": type_line}) is expected


def test_exclusions():
    assert exclusion_reason(card("Token Creature", layout="token")) == "layout:token"
    assert exclusion_reason(card("Creature", digital=True)) == "digital_only"
    assert exclusion_reason(card("Creature")) is None


def test_explode_finishes_keeps_scryfall_reference_per_finish():
    rows = explode_finishes(normalize(card("Creature")))
    assert [(r["finish"], r["scryfall_eur_reference"]) for r in rows] == [
        ("nonfoil", "0.10"), ("foil", "0.50")]


def test_treatment_tags():
    assert treatment(normalize(card("Creature"))) == "normal"
    headliner = normalize(card("Legendary Creature", border_color="borderless",
                               promo_types=["headliner", "boosterfun"]))
    assert treatment(headliner) == "borderless, headliner"


@pytest.mark.parametrize("raw,value", [("1,25", 1.25), ("1.234,56", 1234.56), ("0.3 €", 0.3)])
def test_parse_price(raw, value):
    assert parse_price(raw) == value


@pytest.mark.parametrize("raw", ["nan", "-1", "abc", ""])
def test_parse_price_rejects(raw):
    with pytest.raises(ValueError):
        parse_price(raw)


def write_csv(tmp_path, lines):
    path = tmp_path / "prices.csv"
    path.write_text(
        "scryfall_id,cardmarket_product_id,variant,condition,price_eur,source,observed_at,source_url\n"
        + "\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_threshold_is_per_finish_and_latest_quote_wins(tmp_path):
    path = write_csv(tmp_path, [
        "11111111-1111-4111-8111-111111111111,1,normal,NM,0.10,Cardmarket,2026-11-01,",
        "11111111-1111-4111-8111-111111111111,1,foil,NM,0.20,Cardmarket,2026-10-01,",
        "11111111-1111-4111-8111-111111111111,1,foil,NM,0.45,Cardmarket,2026-11-20,",   # más reciente
        "11111111-1111-4111-8111-111111111111,1,showcase,NM,9.99,Cardmarket,2026-11-20,",  # no es un acabado
        "11111111-1111-4111-8111-111111111111,1,foil,NM,nan,Cardmarket,2026-11-20,",
        "99999999-9999-4999-8999-999999999999,1,foil,NM,1.00,Cardmarket,2026-11-20,",   # huérfana
    ])
    price_map, issues = load_cardmarket_prices(path)
    assert len(issues) == 2
    rows = explode_finishes(normalize(card("Creature")))
    used = attach_prices(rows, price_map)
    assert set(price_map) - used == {("99999999-9999-4999-8999-999999999999", "foil")}

    groups = classify(rows, 0.30)
    assert [r["finish"] for r in groups["included"]] == ["foil"]
    assert groups["included"][0]["cardmarket_price_eur"] == 0.45
    assert [r["finish"] for r in groups["below_threshold"]] == ["nonfoil"]


def test_lands_always_included_and_unpriced_kept():
    rows = explode_finishes(normalize(card("Basic Land — Forest"))) + \
        explode_finishes(normalize(card("Creature", id="22222222-2222-4222-8222-222222222222")))
    attach_prices(rows, {})
    groups = classify(rows, 0.30)
    assert len(groups["lands"]) == 2
    assert len(groups["unpriced"]) == 2
    assert not groups["included"]


def test_invalid_uuid_reported(tmp_path):
    path = write_csv(tmp_path, ["not-a-uuid,1,foil,NM,1.00,Cardmarket,2026-11-20,"])
    price_map, issues = load_cardmarket_prices(path)
    assert not price_map and "UUID" in issues[0]


def test_cardmarket_guide_quotes_per_finish():
    from mtg_analyst.cardmarket import guide_quotes
    guide = {"created_at": "2026-12-01T02:41:08+0100", "products": {
        42: {"idProduct": 42, "trend": 0.25, "trend-foil": 1.5, "avg30": 0.4, "avg30-foil": None},
    }}
    rows = explode_finishes(normalize(card("Creature", cardmarket_id=42)))
    rows += explode_finishes(normalize(card("Creature", id="22222222-2222-4222-8222-222222222222")))
    quotes, issues = guide_quotes(rows, guide)
    sid = "11111111-1111-4111-8111-111111111111"
    assert quotes[(sid, "nonfoil")][0]["price_eur"] == 0.25
    assert quotes[(sid, "foil")][0]["price_eur"] == 1.5
    assert len(issues) == 2 and all("cardmarket_id" in msg for msg in issues)
    avg30, _ = guide_quotes(rows, guide, "avg30")
    assert (sid, "foil") not in avg30  # sin dato de mercado: no se inventa precio
    etched = explode_finishes(normalize(card("Creature", finishes=("etched",), cardmarket_id=42)))
    assert guide_quotes(etched, guide)[0][(sid, "etched")][0]["price_eur"] == 1.5


def _fake_search(results):
    calls = []

    def search(query):
        calls.append(query)
        return results.get(query, [])
    return search, calls


def test_discover_extras_children_special_guests_and_list_limit():
    from mtg_analyst.discover import LIST_MAX_CARDS, discover_extras
    set_info = {"code": "abc", "name": "Test Set", "released_at": "2027-01-01"}
    all_sets = [
        {"code": "abs", "name": "Bonus Sheet", "parent_set_code": "abc", "set_type": "masterpiece"},
        {"code": "tabc", "name": "Tokens", "parent_set_code": "abc", "set_type": "token"},
        {"code": "clx", "name": "Clue-like", "parent_set_code": "abc", "set_type": "draft_innovation"},
        {"code": "zzz", "name": "Otro", "parent_set_code": "xyz", "set_type": "masterpiece"},
    ]
    one = {"id": "11111111-1111-4111-8111-111111111111", "name": "A", "collector_number": "1"}
    huge = [dict(one, collector_number=str(i)) for i in range(LIST_MAX_CARDS + 1)]
    search, calls = _fake_search({
        "e:abs": [one], "e:spg date=2027-01-01": [one], "e:plst date=2027-01-01": huge})
    groups, notes = discover_extras(set_info, all_sets, search)
    assert [(g["group_name"], g["source_set_code"], g["status"]) for g in groups] == [
        ("Bonus Sheet", "abs", "pending_verification"),
        ("Special Guests", "spg", "pending_verification")]
    assert "e:tabc" not in calls and "e:clx" not in calls
    assert len(notes) == 1 and "The List" in notes[0]


def test_merge_discovered_keeps_manual_groups():
    from mtg_analyst.discover import merge_discovered
    manual = {"additional_groups": [{"group_name": "Bonus (verificado)", "source_set_code": "ABS", "status": "verified"}]}
    discovered = [{"group_name": "Bonus Sheet", "source_set_code": "abs", "cards": []},
                  {"group_name": "Special Guests", "source_set_code": "spg", "cards": []}]
    merged, added = merge_discovered(manual, discovered, {"code": "abc", "name": "Test"})
    assert added == ["Special Guests"]
    assert [g["group_name"] for g in merged["additional_groups"]] == ["Bonus (verificado)", "Special Guests"]
    assert manual["additional_groups"][0]["status"] == "verified"


def test_dashboard_rows_label_origin_and_group():
    from mtg_analyst.export import MAIN_ORIGIN, dashboard_rows
    from mtg_analyst.manifest import annotate
    main = explode_finishes(normalize(card("Creature")))
    extra = [annotate(r, {"group_name": "Special Guests", "status": "pending_verification",
                          "verification_urls": []}, {"published_odds": {"play": "1/64"}})
             for r in explode_finishes(normalize(card("Creature", id="22222222-2222-4222-8222-222222222222")))]
    rows = dashboard_rows({"code": "tst", "name": "Test"},
                          {"included": main, "below_threshold": [], "unpriced": [], "lands": []},
                          {"included": [], "below_threshold": extra, "unpriced": [], "lands": []})
    assert {(r["origen"], r["grupo"]) for r in rows} == {(MAIN_ORIGIN, "Incluida"), ("Special Guests", "Bajo umbral")}
    assert rows[-1]["probabilidades"] == "play: 1/64" and rows[-1]["verificacion"] == "pending_verification"
    assert len({r["clave"] for r in rows}) == len(rows)


def test_scope_query_uses_date_for_shared_lists():
    from mtg_analyst.tags import scope_query
    rows = [{"set_code": "MKM", "released_at": "2024-02-09"}, {"set_code": "PLST", "released_at": "2024-02-09"},
            {"set_code": "MKM", "released_at": "2024-02-09"}]
    assert scope_query(rows) == "((e:mkm date=2024-02-09) or (e:plst date=2024-02-09))"


def test_functions_and_bracket_indicators():
    from mtg_analyst.tags import annotate_functions, fetch_functions
    oid_a, oid_b = "aaaaaaaa-0000-4000-8000-000000000000", "bbbbbbbb-0000-4000-8000-000000000000"
    rows = [normalize(card("Creature", oracle_id=oid_a, game_changer=True, released_at="2027-01-01")),
            normalize(card("Sorcery", id="22222222-2222-4222-8222-222222222222", oracle_id=oid_b, released_at="2027-01-01"))]
    found = {"otag:tutor": [{"oracle_id": oid_a}], "otag:ramp": [{"oracle_id": oid_a}],
             "otag:mass-land-denial": [{"oracle_id": oid_b}]}
    functions, issues = fetch_functions(rows, lambda q: found.get(q.split(" ")[0], []))
    annotate_functions(rows, functions)
    assert issues == []
    assert rows[0]["funciones"] == "ramp, tutor"
    assert rows[0]["bracket_indicadores"] == "Game Changer"  # tutor ya no es criterio de bracket
    assert rows[1]["funciones"] == "destrucción masiva de tierras, stax (aprox.)"
    assert rows[1]["bracket_indicadores"] == "Destrucción masiva de tierras"


def test_failed_tag_query_is_reported_not_fatal():
    from mtg_analyst.tags import TAGS, fetch_functions

    def boom(query):
        raise RuntimeError("sin red")
    functions, issues = fetch_functions([{"set_code": "TST", "released_at": "2027-01-01"}], boom)
    assert functions == {} and len(issues) == len(TAGS)


def test_guide_zero_is_missing_and_fallbacks_are_labelled():
    from mtg_analyst.cardmarket import guide_quotes
    guide = {"created_at": "2026-12-10", "products": {
        7: {"idProduct": 7, "trend": 7.56, "trend-foil": 0, "avg30-foil": None, "avg7-foil": None, "low-foil": 11.8}}}
    rows = explode_finishes(normalize(card("Land", cardmarket_id=7)))
    sid = "11111111-1111-4111-8111-111111111111"
    plain, _ = guide_quotes(rows, guide)
    assert (sid, "foil") not in plain  # trend-foil = 0 no es "vale 0 €"
    fallback, _ = guide_quotes(rows, guide, "trend", ("avg30", "avg7", "low"))
    assert fallback[(sid, "foil")][0]["price_eur"] == 11.8
    assert fallback[(sid, "foil")][0]["source"].endswith("(low-foil)")
    assert fallback[(sid, "nonfoil")][0]["source"].endswith("(trend)")


def _deck_row(name, indicators):
    return {"carta": name, "bracket_indicadores": indicators}


@pytest.mark.parametrize("rows,combos,expected", [
    ([_deck_row("A", "")], [], 2),
    ([_deck_row("A", "Game Changer")], [], 3),
    ([_deck_row(n, "Game Changer") for n in "ABCD"], [], 4),
    ([_deck_row("A", "")], [{"cartas": ["X", "Y"]}], 3),
    ([_deck_row("A", "Destrucción masiva de tierras")], [], 4),
    ([_deck_row("A", "Turno extra")], [], 2),
    ([_deck_row(n, "Turno extra") for n in "ABC"], [], 4),
])
def test_estimate_bracket(rows, combos, expected):
    from mtg_analyst.precons import estimate_bracket
    assert estimate_bracket(rows, combos)["bracket_estimado"] == expected


def test_estimate_bracket_flags_unchecked_combos():
    from mtg_analyst.precons import estimate_bracket
    result = estimate_bracket([_deck_row("A", "")], None)
    assert result["bracket_estimado"] == 2 and any("no comprobados" in m for m in result["motivos"])


def test_commander_set_codes():
    from mtg_analyst.precons import commander_set_codes
    sets = [{"code": "trk", "set_type": "expansion"}, {"code": "trc", "set_type": "commander", "parent_set_code": "trk"},
            {"code": "sds", "set_type": "masterpiece", "parent_set_code": "trk"}]
    assert commander_set_codes("trk", sets) == ["trc"]
    assert commander_set_codes("trc", sets) == ["trc"]


# --- Web visual ---------------------------------------------------------------
import json
from datetime import date as _date

from mtg_analyst import web


def test_recent_sets_only_released_main_paper_sets():
    sets = [
        {"code": "new", "set_type": "expansion", "released_at": "2026-12-01", "card_count": 300},
        {"code": "fut", "set_type": "expansion", "released_at": "2027-02-01", "card_count": 300},
        {"code": "cmd", "set_type": "commander", "released_at": "2026-11-01", "card_count": 100},
        {"code": "dig", "set_type": "expansion", "released_at": "2026-11-01", "card_count": 100, "digital": True},
        {"code": "kid", "set_type": "expansion", "released_at": "2026-11-01", "card_count": 30, "parent_set_code": "new"},
        {"code": "old", "set_type": "core", "released_at": "2026-01-01", "card_count": 280},
        {"code": "emp", "set_type": "expansion", "released_at": "2026-10-01", "card_count": 0},
    ]
    got = [s["code"] for s in web.recent_sets(sets, count=5, today=_date(2026, 12, 10))]
    assert got == ["new", "old"]


def test_set_payload_and_site(tmp_path):
    work = tmp_path / "work"
    (work / "abc").mkdir(parents=True)
    row = {"name": "Card", "set_code": "ABC", "collector_number": "1", "finish": "foil", "treatment": "borderless",
           "rarity": "rare", "type_line": "Creature", "is_land": False, "game_changer": True,
           "funciones": "ramp, robo", "bracket_indicadores": "Game Changer", "cardmarket_price_eur": 3.5,
           "cardmarket_source": "Cardmarket price guide oficial (trend-foil)", "image_url": "https://x/img.jpg",
           "cardmarket_url": "https://cm", "scryfall_uri": "https://sf"}
    extra = dict(row, name="Guest", set_code="SPG", additional_group="Special Guests",
                 additional_category="special_guests", additional_status="pending_verification",
                 appears_in_products=["Play Booster"], cardmarket_price_eur=None, cardmarket_source=None)
    (work / "abc" / "main_set.json").write_text(json.dumps([row]), encoding="utf-8")
    (work / "abc" / "additional_unpriced.json").write_text(json.dumps([extra]), encoding="utf-8")
    (work / "abc" / "report.json").write_text(json.dumps({
        "issues": ["x"], "additional_by_group": {"Special Guests": {"status": "pending_verification", "included": 0,
                                                                    "below_threshold": 0, "unpriced": 1, "lands": 0}},
        "price_coverage": {"cardmarket_guide": {"created_at": "2026-12-09"}}}), encoding="utf-8")
    info = {"code": "abc", "name": "Alpha", "released_at": "2026-12-01", "icon_svg_uri": "https://i.svg"}
    payload = web.set_payload(work / "abc", work / "abc-precons", info, 0.30)
    main, guest = payload["cartas"]
    assert main["p"] == 3.5 and main["ps"] == "trend-foil" and main["k"] == "incl" and main["fn"] == ["ramp", "robo"]
    assert guest["o"] == "Special Guests" and guest["k"] == "sin" and guest["ps"] is None
    assert payload["listas"][0]["cartas"] == 1 and payload["precons"] is None

    out = tmp_path / "site"
    index = web.build_site(["abc", "zzz"], {"abc": info}, work, out)
    assert [s["code"] for s in index] == ["abc"] and index[0]["top"]["n"] == "Card"
    assert (out / "index.html").exists() and (out / "app.js").exists()
    text = (out / "data" / "sets" / "abc.js").read_text(encoding="utf-8")
    assert text.startswith("window.MTG_DATA") and '"Alpha"' in text
    assert "window.MTG_INDEX" in (out / "data" / "index.js").read_text(encoding="utf-8")
