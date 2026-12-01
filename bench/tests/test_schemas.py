"""The second schema, its held-out questions, and the report over both."""

import json

import duckdb

from bench import heldout_report
from bench.arms import ScriptedModel
from bench.dataset import load_question_set
from bench.fixture import load_duckdb
from bench.heldout import HELD_OUT, TUNED
from bench.schemas import BANKA, PERAKENDE
from bench.terms import catalog_for, fixture_catalog, load_certified


class TestTheSchemas:
    def test_the_bank_schema_is_the_fixture_it_was(self):
        new, old = BANKA.load_duckdb(duckdb.connect()), load_duckdb(duckdb.connect())
        for table in BANKA.tables:
            rows = f"SELECT * FROM {table} ORDER BY ALL"
            assert new.execute(rows).fetchall() == old.execute(rows).fetchall()
        dated = {"generated_at", "updated_at"}
        assert catalog_for(BANKA).model_dump(exclude=dated) == fixture_catalog().model_dump(
            exclude=dated
        )
        assert set(BANKA.identifiers) == set(load_question_set(TUNED).identifiers)

    def test_the_retail_rows_are_the_same_every_time(self):
        connection = PERAKENDE.load_duckdb(duckdb.connect())
        counts = {
            table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in PERAKENDE.tables
        }
        assert counts == {
            "magazalar": 6,
            "kategoriler": 6,
            "urunler": 24,
            "musteriler": 40,
            "siparisler": 160,
            "siparis_kalemleri": 316,
        }
        total = connection.execute("SELECT SUM(tutar) FROM siparis_kalemleri").fetchone()[0]
        assert total == 9820519.0

    def test_a_city_is_on_the_store_and_on_the_customer(self):
        assert "sehir" in PERAKENDE.tables["magazalar"].column_names
        assert "sehir" in PERAKENDE.tables["musteriler"].column_names

    def test_the_prompt_of_the_catalog_arm_says_keys_meanings_and_values(self):
        context = PERAKENDE.context()
        assert "siparis_kalemleri — order lines" in context
        assert "-> siparisler.siparis_id (many-to-one)" in context
        assert "sales channel; values: " in context
        assert "Ayse" not in context  # a personal column's values are not listed

    def test_the_source_serves_the_schema_it_is_given(self):
        from bench.fusion_source import fixture_factory
        from truejoin import Settings, build_app

        engine = build_app(
            Settings(), source_factory=fixture_factory(PERAKENDE.records(), PERAKENDE)
        )
        try:
            engine.sources.connect("perakende", {"type": "fixture"})
            rows = engine.tools.execute(
                "query_data", {"sql": "SELECT COUNT(*) FROM perakende.siparisler"}
            )
            assert list(rows["rows"][0].values()) == [160]
            keys = engine.tools.execute("describe_table", {"table": "perakende.siparisler"})
            assert "magazalar" in json.dumps(keys)
        finally:
            engine.close()


class TestTheRetailHeldOutSet:
    def test_sixty_four_questions_half_in_each_language(self):
        questions = load_question_set(PERAKENDE.heldout_path)
        assert len(questions) == 64
        assert len(questions.by_language("tr")) == len(questions.by_language("en")) == 32
        assert set(questions.identifiers) == set(PERAKENDE.identifiers)
        assert len(questions.by_tag("join")) == 28

    def test_every_gold_query_runs_and_answers_something(self):
        connection = PERAKENDE.load_duckdb(duckdb.connect())
        for question in load_question_set(PERAKENDE.heldout_path):
            assert connection.execute(question.gold_for("duckdb")).fetchall(), question.id

    def test_it_shares_no_question_with_the_bank_sets(self):
        retail = {q.text.lower() for q in load_question_set(PERAKENDE.heldout_path)}
        for path in (TUNED, HELD_OUT):
            assert not retail & {q.text.lower() for q in load_question_set(path)}

    def test_its_catalog_has_a_term_for_every_table(self):
        catalog = load_certified(PERAKENDE.catalog_path)
        assert {t for term in catalog.certified_terms for t in term.tables} >= set(PERAKENDE.tables)


class TestTheReportOverBothSchemas:
    def test_the_arm_with_no_model_on_both_and_pooled(self):
        report = heldout_report.build()
        terms = report["arms"]["terms"]
        assert report["questions"] == {"banka": 16, "perakende": 64}
        assert terms["pooled"]["of"] == 80
        assert terms["pooled"]["right"] == terms["banka"]["right"] + terms["perakende"]["right"]
        # Floors at what the first run said (2026-11-30), not targets: do not
        # change the planner to pass one of these questions.
        assert terms["banka"]["right"] >= 12
        assert terms["perakende"]["right"] >= 32
        # Pooling is what the second schema is for: the interval is narrower.
        width = lambda entry: entry["interval"]["high"] - entry["interval"]["low"]  # noqa: E731
        assert width(terms["pooled"]) < width(terms["banka"])
        text = heldout_report.to_markdown(report)
        assert "| terms | 12/16" in text and "pooled (80)" in text and "No model." in text

    def test_a_model_adds_the_sql_arms_and_the_pairs(self):
        model = ScriptedModel(["SELECT 1"])
        report = heldout_report.build(model, "scripted")
        assert list(report["arms"]) == ["raw", "catalog", "terms"]
        raw = report["arms"]["raw"]["pooled"]
        # One scripted reply: the first statement runs and is wrong, the rest never come.
        assert (raw["right"], raw["of"], raw["failed"]) == (0, 80, 79)
        pairs = {(p["first"], p["second"]): p for p in report["pairs"]}
        assert pairs[("raw", "terms")]["only_second"] == report["arms"]["terms"]["pooled"]["right"]
        assert "Paired over the 80" in heldout_report.to_markdown(report)
        # Each schema's catalog arm was told about its own tables.
        assert any("siparis_kalemleri — order lines" in prompt for prompt in model.prompts)
        assert any("islemler — transactions" in prompt for prompt in model.prompts)
