"""A pattern: what a dashboard over one kind of table is made of, before any table is known."""

import copy

import pytest

from truejoin.domain.dashboards.pattern import Pattern, PatternError, usable

RAW = {
    "format": "truejoin-pattern/0",
    "name": "sample",
    "version": "0.1.0",
    "title": {"en": "Sample", "tr": "Örnek"},
    "roles": {
        "row_id": {"kind": "id", "required": True},
        "document_id": {"kind": "id"},
        "date": {"kind": "date", "required": True},
        "measure_1": {"kind": "measure", "required": True},
        "measure_2": {"kind": "measure"},
        "dimension_1": {"kind": "dimension"},
    },
    "metrics": {
        "rows": {"agg": "count", "of": "row_id", "format": "integer"},
        "documents": {"agg": "count_distinct", "of": "document_id", "format": "integer"},
        "total_1": {"agg": "sum", "of": "measure_1"},
        "total_2": {"agg": "sum", "of": "measure_2"},
        "per_document": {"ratio": ["total_1", "documents"]},
    },
    "charts": {
        "kpi_1": {"type": "big_number", "metrics": ["total_1"], "title": {"en": "{measure_1}"}},
        "kpi_2": {"type": "big_number", "metrics": ["total_2"], "title": {"en": "{measure_2}"}},
        "kpi_docs": {"type": "big_number", "metrics": ["documents"]},
        "kpi_avg": {"type": "big_number", "metrics": ["per_document"]},
        "trend": {"type": "line", "metrics": ["total_1"], "x": "date", "grain": "week"},
        "by_1": {
            "type": "bar",
            "metrics": ["total_1"],
            "by": "dimension_1",
            "title": {"en": "{measure_1} by {dimension_1}", "tr": "{dimension_1}: {measure_1}"},
        },
    },
    "filters": ["date", "dimension_1"],
    "layout": [["kpi_1", "kpi_2", "kpi_docs", "kpi_avg"], ["trend"], ["by_1"]],
}


def _pattern(**changes) -> Pattern:
    raw = copy.deepcopy(RAW)
    for path, value in changes.items():
        *parents, last = path.split("__")
        target = raw
        for key in parents:
            target = target[key]
        if value is None:
            del target[last]
        else:
            target[last] = value
    return Pattern.model_validate(raw)


class TestAPatternThatHoldsTogether:
    def test_it_loads(self):
        pattern = _pattern()
        assert pattern.ref == "sample@0.1.0"
        assert pattern.required_roles == ("row_id", "date", "measure_1")

    def test_a_metric_reads_the_roles_of_what_it_is_made_of(self):
        pattern = _pattern()
        assert pattern.roles_of_metric("per_document") == {"measure_1", "document_id"}
        assert pattern.roles_of_chart("by_1") == {"measure_1", "dimension_1"}
        assert pattern.roles_of_chart("trend") == {"measure_1", "date"}


class TestAPatternThatDoesNot:
    """Refused when it is loaded, with the place and the name, not when a dashboard is drawn."""

    @pytest.mark.parametrize(
        ("change", "said"),
        [
            ({"format": "truejoin-pattern/9"}, "truejoin-pattern/0"),
            ({"metrics__total_1__of": "measure_9"}, "metrics.total_1.of: 'measure_9' is no role"),
            ({"metrics__total_1__of": "dimension_1"}, "sum needs a measure"),
            ({"metrics__per_document__ratio": ["total_1", "nope"]}, "'nope' is no metric"),
            ({"metrics__per_document__ratio": ["total_1"]}, "two metrics"),
            (
                {"metrics__total_1": {"agg": "sum", "of": "measure_1", "ratio": ["rows", "rows"]}},
                "either",
            ),
            ({"metrics__total_1": {}}, "either"),
            (
                {"charts__trend__metrics": ["total_9"]},
                "charts.trend.metrics: 'total_9' is no metric",
            ),
            ({"charts__trend__x": "dimension_1"}, "charts.trend.x: 'dimension_1' is not a date"),
            ({"charts__trend__x": None}, "a line chart needs x"),
            ({"charts__by_1__by": "date"}, "charts.by_1.by: 'date' is not a dimension"),
            ({"charts__by_1__by": None}, "a bar chart needs by"),
            ({"charts__by_1__title": {"en": "{measure_7}"}}, "'measure_7' is no role"),
            ({"charts__kpi_1__metrics": ["total_1", "total_2"]}, "one metric"),
            ({"filters": ["measure_1"]}, "filters: 'measure_1' is neither a date nor a dimension"),
            ({"layout": [["kpi_1", "ghost"]]}, "layout: 'ghost' is no chart"),
            ({"layout": [["kpi_1", "kpi_1"]]}, "more than once"),
            ({"layout": [["kpi_1", "kpi_2", "kpi_docs", "kpi_avg", "trend"]]}, "at most 4"),
            ({"layout": [[]]}, "empty row"),
            ({"name": "Not A Slug"}, "name"),
        ],
    )
    def test_it_says_where(self, change, said):
        with pytest.raises((PatternError, ValueError), match=said):
            _pattern(**change)

    def test_a_ratio_of_itself_is_a_cycle(self):
        with pytest.raises((PatternError, ValueError), match="cycle"):
            _pattern(
                metrics__per_document={"ratio": ["loop", "rows"]},
                metrics__loop={"ratio": ["per_document", "rows"]},
            )

    def test_a_near_miss_is_named(self):
        with pytest.raises((PatternError, ValueError), match="did you mean 'dimension_1'"):
            _pattern(charts__by_1__by="dimensin_1")


class TestWhatABoundSetOfRolesCanDraw:
    def test_everything_bound_draws_everything(self):
        drawn = usable(_pattern(), set(RAW["roles"]))
        assert drawn.layout == (("kpi_1", "kpi_2", "kpi_docs", "kpi_avg"), ("trend",), ("by_1",))
        assert drawn.dropped == {} and drawn.filters == ("date", "dimension_1")

    def test_an_unbound_optional_role_drops_what_reads_it_and_says_why(self):
        drawn = usable(_pattern(), {"row_id", "date", "measure_1"})
        assert drawn.layout == (("kpi_1",), ("trend",))
        assert drawn.metrics == ("rows", "total_1")
        assert drawn.filters == ("date",)
        assert drawn.dropped == {
            "kpi_2": ("measure_2",),
            "kpi_docs": ("document_id",),
            "kpi_avg": ("document_id",),
            "by_1": ("dimension_1",),
        }

    def test_a_missing_required_role_is_refused(self):
        with pytest.raises(PatternError, match="required role 'date'"):
            usable(_pattern(), {"row_id", "measure_1"})

    def test_a_role_the_pattern_does_not_have_is_refused(self):
        with pytest.raises(PatternError, match="'colour' is no role of sample"):
            usable(_pattern(), {"row_id", "date", "measure_1", "colour"})

    def test_a_title_is_written_with_the_bound_names(self):
        pattern = _pattern()
        names = {"measure_1": "Net amount", "dimension_1": "Region"}
        assert pattern.charts["by_1"].title_for("en", names) == "Net amount by Region"
        assert pattern.charts["by_1"].title_for("tr", names) == "Region: Net amount"
        # No title of its own: the metric's name stands for it.
        assert pattern.charts["trend"].title_for("en", names) == ""
