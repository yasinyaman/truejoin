from __future__ import annotations

from truejoin.domain.dashboards.formulas import Formula


def test_a_formula_is_written_by_whoever_quotes_its_columns() -> None:
    quoted = lambda name: f'"{name}"'  # noqa: E731
    assert Formula("price", "qty").sql(quoted) == '"price" * "qty"'
    weighed = Formula("kg_price", "gross", less="tare", rate="disc", percent=True)
    assert weighed.sql(quoted) == (
        '"kg_price" * ("gross" - COALESCE("tare", 0)) * (1 - COALESCE("disc", 0) / 100)'
    )
    assert weighed.label == "kg_price × (gross − tare), less disc %"
    per = Formula("price", "qty", per="unit", rate="off")
    assert per.sql(quoted) == '"price" * "qty" / NULLIF("unit", 0) * (1 - COALESCE("off", 0))'
    assert per.label == "price × qty ÷ unit, less off"
    assert per.columns == ("price", "qty", "unit", "off")
