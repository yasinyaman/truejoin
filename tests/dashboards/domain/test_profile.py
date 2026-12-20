"""A profile: how one database's tables play a pattern's roles, and who said so."""

import copy
from datetime import UTC, datetime

import pytest

from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.domain.dashboards.profile import Profile, ProfileError

TRANSACTIONS = builtin_patterns()["transactions"]
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)

RAW = {
    "format": "truejoin-profile/0",
    "pattern": "transactions@0.1.0",
    "dialect": "postgres",
    "fact": {"alias": "l", "table": "sale_order_line"},
    "joins": [
        {
            "alias": "s",
            "table": "sale_order",
            "match": {"id": "l.order_id"},
            "type": "inner",
            "evidence": {"source": "schema"},
        },
        {"alias": "p", "table": "product_product", "match": {"id": "l.product_id"}},
    ],
    "filters": [
        {
            "expr": "s.state = 'sale'",
            "reason": {"en": "Quotations and drafts are not revenue"},
            "evidence": {"source": "human"},
            "excluded_share": 0.21,
        }
    ],
    "roles": {
        "row_id": {"expr": "l.id"},
        "document_id": {"expr": "s.id", "title": {"en": "Orders", "tr": "Sipariş"}},
        "date": {"expr": "CAST(s.date_order AS DATE)", "title": {"en": "Order date"}},
        "measure_1": {
            "expr": "l.price_subtotal / COALESCE(NULLIF(s.currency_rate, 0), 1)",
            "title": {"en": "Revenue", "tr": "Ciro"},
            "evidence": {"source": "reconciliation", "confidence": 0.98},
        },
        "dimension_1": {"expr": "p.default_code", "title": {"en": "Product"}},
    },
}


def _profile(**changes) -> Profile:
    raw = copy.deepcopy(RAW)
    for path, value in changes.items():
        *parents, last = path.split("__")
        target = raw
        for key in parents:
            target = target[int(key)] if isinstance(target, list) else target[key]
        if value is None:
            del target[last]
        else:
            target[last] = value
    return Profile.model_validate(raw)


class TestAProfile:
    def test_it_loads_as_a_draft(self):
        profile = _profile()
        assert profile.status == "draft"
        assert profile.tables == ("sale_order_line", "sale_order", "product_product")
        assert profile.aliases == ("l", "s", "p")

    def test_a_join_is_left_unless_it_says_otherwise(self):
        assert [j.type for j in _profile().joins] == ["inner", "left"]

    def test_what_nobody_vouched_for_says_so(self):
        # Evidence left out is not evidence of anything.
        assert _profile().roles["row_id"].evidence.source == "unstated"

    def test_names_fall_back_to_the_role(self):
        names = _profile().names("tr")
        assert names["measure_1"] == "Ciro" and names["dimension_1"] == "Product"
        assert names["row_id"] == "row_id"

    def test_it_draws_what_its_roles_allow(self):
        drawn = _profile().drawn(TRANSACTIONS)
        assert drawn.layout[0] == ("kpi_total_1", "kpi_documents", "kpi_per_document", "kpi_rows")
        assert "kpi_total_2" in drawn.dropped


class TestAProfileThatDoesNotHoldTogether:
    @pytest.mark.parametrize(
        ("change", "said"),
        [
            ({"format": "truejoin-profile/9"}, "truejoin-profile/0"),
            ({"pattern": "transactions"}, "name@version"),
            ({"dialect": "sqlite"}, "dialect"),
            ({"fact__alias": "L 1"}, "alias"),
            ({"joins__0__alias": "l"}, "alias 'l' is used twice"),
            (
                {"joins__0__match": {"id": "order_id"}},
                "joins.s.match: 'order_id' must be alias.column",
            ),
            ({"joins__0__match": {"id": "p.id"}}, "joins.s.match: 'p' is not a table before it"),
            ({"joins__0__match": {"id": "x.id"}}, "joins.s.match: 'x' is not a table before it"),
            ({"joins__0__match": {}}, "at least"),
            ({"roles__measure_1__expr": "  "}, "roles.measure_1: an empty expression"),
            ({"filters__0__expr": ""}, "filters: an empty expression"),
            ({"filters__0__excluded_share": 1.5}, "excluded_share"),
            ({"roles__measure_1__evidence": {"source": "guess"}}, "source"),
            ({"roles": {}}, "no roles"),
        ],
    )
    def test_it_says_where(self, change, said):
        with pytest.raises((ProfileError, ValueError), match=said):
            _profile(**change)

    def test_a_pattern_it_was_not_made_for_is_refused(self):
        other = TRANSACTIONS.model_copy(update={"name": "ledger"})
        with pytest.raises(ProfileError, match="made for transactions@0.1.0, not ledger@0.1.0"):
            _profile().drawn(other)

    def test_a_missing_required_role_is_refused_when_it_is_drawn(self):
        with pytest.raises(ValueError, match="required role 'date'"):
            _profile(roles__date=None).drawn(TRANSACTIONS)


class TestCertifying:
    def test_a_certified_profile_says_who_when_and_after_how_many_questions(self):
        certified = _profile().certify(by="ayse", at=NOW, questions_asked=1)
        assert certified.status == "certified"
        assert (certified.certification.by, certified.certification.questions_asked) == ("ayse", 1)
        assert _profile().status == "draft"  # certify returns a new profile

    def test_changing_what_it_reads_makes_it_a_draft_again(self):
        certified = _profile().certify(by="ayse", at=NOW)
        raw = certified.model_dump(mode="json")
        for change in (
            lambda r: r["filters"].clear(),
            lambda r: r["roles"]["measure_1"].update(expr="l.price_total"),
            lambda r: r["joins"][0].update(type="left"),
            lambda r: r["fact"].update(table="purchase_order_line"),
            lambda r: r.update(dialect="mysql"),
            lambda r: r["roles"].pop("dimension_1"),
        ):
            changed = copy.deepcopy(raw)
            change(changed)
            assert Profile.model_validate(changed).status == "draft"

    def test_changing_only_how_it_is_described_does_not(self):
        certified = _profile().certify(by="ayse", at=NOW)
        raw = certified.model_dump(mode="json")
        raw["roles"]["measure_1"]["title"] = {"texts": {"en": "Net revenue"}}
        raw["filters"][0]["reason"] = {"texts": {"en": "Reworded"}}
        raw["roles"]["measure_1"]["evidence"] = {"source": "human"}
        assert Profile.model_validate(raw).status == "certified"

    def test_whitespace_in_an_expression_is_not_a_change(self):
        certified = _profile().certify(by="ayse", at=NOW)
        raw = certified.model_dump(mode="json")
        raw["filters"][0]["expr"] = "s.state  =  'sale' "
        assert Profile.model_validate(raw).status == "certified"

    def test_a_draft_copy_forgets_the_certification(self):
        assert _profile().certify(by="ayse", at=NOW).as_draft().certification is None

    def test_the_definition_is_the_same_whatever_order_a_file_lists_roles_in(self):
        raw = copy.deepcopy(RAW)
        raw["roles"] = dict(reversed(list(raw["roles"].items())))
        assert Profile.model_validate(raw).definition == _profile().definition

    def test_a_space_inside_a_quoted_value_is_a_change(self):
        certified = _profile().certify(by="ayse", at=NOW)
        raw = certified.model_dump(mode="json")
        raw["filters"][0]["expr"] = "s.state = 'sale '"
        assert Profile.model_validate(raw).status == "draft"


def test_a_join_does_not_call_its_columns_on():
    # YAML reads a bare `on:` as the boolean true, so a file written by hand
    # would lose the key. The field is `match`, which YAML leaves alone.
    import yaml

    assert yaml.safe_load("on: 1") == {True: 1}
    assert "on" not in Profile.model_fields["joins"].annotation.__args__[0].model_fields
