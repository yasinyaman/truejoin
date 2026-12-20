"""The patterns shipped with the package load, and say what a table's roles can draw."""

import pytest

from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns, read_pattern
from truejoin.domain.dashboards.pattern import PatternError, usable


def test_the_shipped_patterns_load_under_their_own_names():
    patterns = builtin_patterns()
    assert list(patterns) == ["transactions"]
    assert patterns["transactions"].ref == "transactions@0.1.0"


def test_every_shipped_text_has_english_and_turkish_or_only_names_roles():
    # The console and the CLI speak both; a title that only repeats a role's
    # name ("{measure_1}") needs no translation, but must exist in both.
    for pattern in builtin_patterns().values():
        for chart in pattern.charts.values():
            if chart.title.texts:
                assert {"en", "tr"} <= set(chart.title.texts), chart
        for metric in pattern.metrics.values():
            if metric.title.texts:
                assert {"en", "tr"} <= set(metric.title.texts), metric


class TestTransactions:
    pattern = builtin_patterns()["transactions"]

    def test_the_least_a_table_can_have_still_draws_a_dashboard(self):
        drawn = usable(self.pattern, {"row_id", "date", "measure_1"})
        assert drawn.layout == (("kpi_total_1", "kpi_rows"), ("trend",))
        assert drawn.filters == ("date",)

    def test_order_lines_draw_documents_and_breakdowns(self):
        bound = {"row_id", "document_id", "date", "measure_1", "measure_2"}
        drawn = usable(self.pattern, bound | {"dimension_1", "dimension_2", "dimension_3"})
        assert drawn.layout == (
            ("kpi_total_1", "kpi_documents", "kpi_per_document", "kpi_rows"),
            ("kpi_total_2",),
            ("trend",),
            ("by_dimension_1", "by_dimension_2"),
            ("top_dimension_3",),
        )
        assert drawn.dropped == {
            "kpi_total_3": ("measure_3",),
            "top_dimension_4": ("dimension_4",),
        }

    def test_everything_bound_leaves_nothing_out(self):
        assert usable(self.pattern, set(self.pattern.roles)).dropped == {}


class TestReadingAPattern:
    def test_text_that_is_not_yaml_names_the_file(self):
        with pytest.raises(PatternError, match="mine.yaml: not YAML"):
            read_pattern("roles: [unclosed", "mine.yaml")

    def test_a_list_is_not_a_pattern(self):
        with pytest.raises(PatternError, match="a pattern is a mapping"):
            read_pattern("- a\n- b")

    def test_a_missing_part_names_its_place(self):
        with pytest.raises(PatternError, match="mine.yaml: layout"):
            read_pattern(
                "format: truejoin-pattern/0\nname: a\nversion: '1'\nroles: {}\nmetrics: {}\ncharts: {}",
                "mine.yaml",
            )

    def test_a_pattern_that_does_not_hold_together_says_why(self):
        text = (
            "format: truejoin-pattern/0\nname: a\nversion: '1'\n"
            "roles: {d: {kind: date}}\nmetrics: {m: {agg: sum, of: d}}\ncharts: {}\nlayout: []\n"
        )
        with pytest.raises(PatternError, match="sum needs a measure"):
            read_pattern(text)
