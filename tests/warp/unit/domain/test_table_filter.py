"""Which of a database's tables are served: the allow list, then the deny list."""

from truejoin.domain.gateway.table_filter import select_tables, unmatched_patterns

TABLES = ["sale_order", "sale_order_line", "res_partner", "ir_cron", "tabSales Order", "ORDERS"]


def test_no_allow_list_keeps_everything_but_the_excluded():
    assert select_tables(TABLES, (), ["ir_cron"]) == [t for t in TABLES if t != "ir_cron"]


def test_an_allow_list_keeps_only_what_it_names_in_the_database_order():
    assert select_tables(TABLES, ["res_partner", "sale_order"], ()) == ["sale_order", "res_partner"]


def test_a_pattern_matches_by_shell_rules():
    assert select_tables(TABLES, ["sale_*"], ()) == ["sale_order", "sale_order_line"]
    assert select_tables(TABLES, ["tab*"], ()) == ["tabSales Order"]
    assert select_tables(TABLES, ["sale_order?line"], ()) == ["sale_order_line"]


def test_names_meet_whatever_their_case():
    # Oracle reports ORDERS for a table a person writes as orders.
    assert select_tables(TABLES, ["orders", "SALE_ORDER"], ()) == ["sale_order", "ORDERS"]


def test_the_deny_list_wins_over_the_allow_list():
    assert select_tables(TABLES, ["sale_*"], ["sale_order_line"]) == ["sale_order"]


def test_the_deny_list_stays_exact():
    # It always was; a pattern there would start hiding tables on an upgrade.
    assert select_tables(["a_b", "axb"], (), ["a?b"]) == ["a_b", "axb"]


def test_a_pattern_that_names_nothing_is_reported():
    assert unmatched_patterns(TABLES, ["sale_*", "stock_*", "nope"]) == ["stock_*", "nope"]
    assert unmatched_patterns(TABLES, ()) == []
