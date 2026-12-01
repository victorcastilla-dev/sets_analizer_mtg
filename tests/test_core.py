"""Tests sin red: clasificación, precios y desglose por acabado."""
import pytest

from mtg_analyst.normalize import exclusion_reason, explode_finishes, is_land, normalize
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
