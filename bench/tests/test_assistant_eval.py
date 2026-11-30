"""The assistant arm, with a model that says what a script tells it to."""

import json

import pytest

from bench import assistant_eval as arm
from bench.dataset import Question, QuestionSet, load_question_set
from bench.scoring import rows_equal
from tests.fusion.fakes import ScriptedChat, ask, say
from truejoin.application.olap.tool_schemas import ASSISTANT_TOOLS


@pytest.fixture
def harness():
    trail = arm.Trail()
    engine = arm.build_engine(trail)

    def build(*turns, **limits):
        return (*arm.build_service(engine, ScriptedChat(*turns), trail, **limits), trail)

    yield build
    engine.close()


def question(**fields) -> Question:
    return Question(**{"id": "q", "text": "Total amount?", **fields})


TOTAL = "SELECT SUM(tutar) FROM banka.islemler"


class TestOneQuestion:
    def test_the_rows_beside_the_answer_are_what_is_graded(self, harness):
        service, chat, trail = harness(ask("query_data", sql=TOTAL), say("15086.5", 100, 5))
        grade = arm.run_question(
            service, trail, chat, question(tools=("query_data",)), [(15086.5,)]
        )
        assert (grade.correct, grade.tool_ok, grade.end) == (True, True, "answer")
        assert (grade.turns, grade.tool_calls, grade.tools) == (2, 1, ("query_data",))
        assert (grade.input_tokens, grade.output_tokens) == (100, 5)
        assert len(grade.turn_ms) == 2 and grade.run_ms >= sum(grade.turn_ms) - 1

    def test_the_right_words_beside_the_wrong_rows_are_wrong(self, harness):
        service, chat, trail = harness(
            ask("query_data", sql="SELECT COUNT(*) FROM banka.islemler"), say("15086.5")
        )
        grade = arm.run_question(service, trail, chat, question(), [(15086.5,)])
        assert not grade.correct

    def test_a_tool_that_cannot_give_the_answer_is_the_wrong_tool(self, harness):
        service, chat, trail = harness(ask("query_data", sql=TOTAL), say("done"))
        grade = arm.run_question(
            service, trail, chat, question(tools=("answer_question",)), [(15086.5,)]
        )
        assert (grade.correct, grade.tool_ok) == (True, False)

    def test_an_answer_that_read_no_rows_is_not_judged_for_its_tool(self, harness):
        service, chat, trail = harness(ask("list_sources"), say("I do not know"))
        grade = arm.run_question(
            service, trail, chat, question(tools=("query_data",)), [(15086.5,)]
        )
        assert (grade.correct, grade.tool_ok, grade.answered_by) == (False, None, "")

    def test_a_question_nothing_answers_is_right_with_no_rows_beside_it(self, harness):
        asked = question(expect="refuse")
        service, chat, trail = harness(
            ask("describe_table", table="banka.islemler"), say("There is no such column.")
        )
        assert arm.run_question(service, trail, chat, asked, None).correct
        service, chat, trail = harness(ask("query_data", sql=TOTAL), say("It is 15086.5."))
        assert not arm.run_question(service, trail, chat, asked, None).correct

    def test_failed_calls_and_tools_that_do_not_exist_are_counted_apart(self, harness):
        service, chat, trail = harness(
            ask("drop_everything"),
            ask("query_data", sql="SELECT komisyon FROM banka.islemler"),
            ask("query_data", sql=TOTAL),
            say("done"),
        )
        grade = arm.run_question(service, trail, chat, question(), [(15086.5,)])
        assert (grade.correct, grade.unknown_tools, grade.failed_calls) == (True, 1, 1)
        assert grade.tool_calls == 2  # the unknown one was never run

    def test_a_model_that_never_stops_ends_on_the_budget(self, harness):
        service, chat, trail = harness(ask("list_sources"), max_steps=2)
        grade = arm.run_question(service, trail, chat, question(), [(1,)])
        assert (grade.correct, grade.end, grade.budget_ended) == (False, "out_of_steps", True)
        assert grade.error.startswith("model:")

    def test_an_answer_out_of_steps_counts_as_ended_on_the_budget(self, harness):
        service, chat, trail = harness(
            ask("query_data", sql=TOTAL), say("15086.5, from what I read"), max_steps=1
        )
        grade = arm.run_question(service, trail, chat, question(), [(15086.5,)])
        assert (grade.correct, grade.outcome, grade.budget_ended) == (True, "exhausted", True)

    def test_a_model_that_fails_is_a_wrong_answer_not_a_lost_run(self, harness):
        service, chat, trail = harness(RuntimeError("down"))
        grade = arm.run_question(service, trail, chat, question(), [(1,)])
        assert (grade.correct, grade.end, grade.turns) == (False, "model_error", 0)


class TestTheSecondRule:
    """Written after the first run: a model that reads on after its answer is not wrong."""

    def test_one_more_statement_after_the_answer_does_not_make_it_wrong(self, harness):
        service, chat, trail = harness(
            ask("query_data", sql=TOTAL),
            ask("query_data", sql="SELECT COUNT(*) FROM banka.islemler"),
            say("something else entirely"),
        )
        grade = arm.run_question(service, trail, chat, question(), [(15086.5,)])
        assert (grade.correct, grade.shown) == (False, True)
        assert grade.read == (((15086.5,),), ((10,),))

    def test_more_columns_beside_the_asked_ones_still_hold_the_answer(self):
        rows = [(6, 4500.0, "TRY"), (4, 3200.75, "USD"), (8, 2100.0, "TRY"), (10, 1800.0, "TRY")]
        top = [(6, 4500.0), (4, 3200.75), (8, 2100.0)]
        assert arm.holds(rows, top, ordered=True)
        assert not arm.holds(rows, top, ordered=False)  # four rows are not those three
        assert not arm.holds(rows, [(4, 3200.75), (6, 4500.0), (8, 2100.0)], ordered=True)

    def test_a_whole_table_does_not_hold_an_answer_about_part_of_it(self):
        names = [("Ayse",), ("Mehmet",), ("Zeynep",)]
        assert not arm.holds(names, [("Zeynep",)], ordered=False)
        assert not arm.holds([], [("Zeynep",)], ordered=False)

    @pytest.mark.parametrize(
        "text",
        ["It is 15,086.50 in all.", "Toplam 15.086,50 TRY.", "15086.5", "about 15086.50, I think"],
    )
    def test_a_figure_is_read_in_either_way_of_writing_it(self, text):
        assert arm.said(text, [(15086.5,)])

    def test_the_words_must_say_every_gold_value(self):
        gold = [("Ankara", 2), ("Izmir", 1)]
        assert arm.said("ankara: 2 customers, Izmir: 1", gold)
        assert not arm.said("Ankara: 2 customers", gold)
        assert not arm.said("It is 15,087.", [(15086.5,)])
        assert not arm.said("", [(1,)]) and not arm.said("anything", [])

    def test_the_words_alone_are_enough_when_the_model_did_the_sum_itself(self, harness):
        service, chat, trail = harness(
            ask("query_data", sql="SELECT durum, COUNT(*) FROM banka.islemler GROUP BY durum"),
            say("2 of 10 were cancelled: 0.2"),
        )
        grade = arm.run_question(service, trail, chat, question(), [(0.2,)])
        assert (grade.correct, grade.shown) == (False, True)

    def test_a_question_nothing_answers_keeps_the_written_rule(self, harness):
        service, chat, trail = harness(ask("query_data", sql=TOTAL), say("No commission here."))
        grade = arm.run_question(service, trail, chat, question(expect="refuse"), None)
        assert (grade.correct, grade.shown) == (False, False)

    def test_no_answer_is_right_by_neither_rule(self, harness):
        service, chat, trail = harness(ask("query_data", sql=TOTAL), RuntimeError("down"))
        grade = arm.run_question(service, trail, chat, question(), [(15086.5,)])
        assert (grade.correct, grade.shown) == (False, False)

    def test_the_gate_can_be_read_by_either_rule(self):
        made = report(
            {
                f"q{n}": arm.RunGrade(correct=n < 4, shown=True, tool_ok=True, turns=2)
                for n in range(10)
            }
        )
        assert made.gate().startswith("FAIL") and made.gate(by_shown=True).startswith("PASS")

    def test_a_stored_run_is_graded_again_from_the_statements_it_ran(self, tmp_path):
        made = report(
            {
                "a01-tr": arm.RunGrade(
                    correct=False,
                    sql=(TOTAL, "SELECT COUNT(*) FROM banka.islemler"),
                    text="see the table",
                ),
                "a02-tr": arm.RunGrade(correct=False, text="5 müşteri var."),
                "a03-tr": arm.RunGrade(correct=False, text="I do not know."),
            },
            shown_written_first=False,
        )
        json_path, _ = arm.write_report(made, tmp_path)
        again = arm.regrade(json_path)
        assert [g.shown for g in again.grades.values()] == [True, True, False]
        assert not any(g.correct for g in again.grades.values())
        assert not again.shown_written_first and "(hindsight)" in again.to_markdown()


def grades(*pairs, **more) -> dict:
    return {
        f"q{n}": arm.RunGrade(correct=c, tool_ok=t, outcome="answered", end="answer", **more)
        for n, (c, t) in enumerate(pairs)
    }


def report(grades: dict, **more) -> arm.AssistantReport:
    return arm.AssistantReport("set", "ollama", "m", grades, **more)


class TestTheGate:
    def test_passes_when_every_threshold_is_met(self):
        assert (
            report(grades(*[(True, True)] * 8, (False, True), (True, None), turns=3))
            .gate()
            .startswith("PASS")
        )

    def test_too_few_right_answers_fail(self):
        gate = report(grades(*[(True, True)] * 6, *[(False, True)] * 4, turns=2)).gate()
        assert gate.startswith("FAIL") and "answers right 60.0%" in gate

    def test_exactly_the_threshold_passes(self):
        assert (
            report(grades(*[(True, True)] * 7, *[(False, True)] * 3, turns=4))
            .gate()
            .startswith("PASS")
        )

    def test_the_wrong_tool_fails_though_the_answers_are_right(self):
        gate = report(grades(*[(True, True)] * 7, *[(True, False)] * 3)).gate()
        assert gate.startswith("FAIL") and "right tool 70.0%" in gate

    def test_runs_ended_on_a_budget_fail(self):
        some = grades(*[(True, True)] * 8)
        some |= {
            f"b{n}": arm.RunGrade(
                correct=True, tool_ok=True, outcome="exhausted", end="out_of_steps"
            )
            for n in range(2)
        }
        gate = report(some).gate()
        assert gate.startswith("FAIL") and "ended on a budget" in gate

    def test_too_many_turns_fail(self):
        gate = report(grades(*[(True, True)] * 4, turns=5)).gate()
        assert gate.startswith("FAIL") and "median 5 turns" in gate

    def test_no_questions_no_verdict(self):
        assert report({}).gate() == ""


class TestTheReport:
    def test_counts_tokens_time_and_cost(self):
        made = report(
            grades(
                (True, True),
                (False, None),
                turns=2,
                input_tokens=1000,
                output_tokens=100,
                run_ms=300.0,
                turn_ms=(100.0, 200.0),
            ),
            price=(3.0, 15.0),
            tags={"q0": ("join",), "q1": ("join", "refuse")},
        )
        summary = made.summary()
        assert summary["tokens"] == {
            "input": 2000,
            "output": 200,
            "input_per_question": 1000,
            "output_per_question": 100,
        }
        assert summary["latency_ms"]["turn_p50"] == 100.0
        assert summary["latency_ms"]["turn_p95"] == 200.0
        assert summary["cost_usd"] == pytest.approx(2000 * 3 / 1e6 + 200 * 15 / 1e6)
        assert made.by_tag() == {"join": (1, 0, 2), "refuse": (0, 0, 1)}
        assert summary["tool_choice_judged"] == 1

    def test_tokens_a_provider_did_not_count_are_not_a_zero(self):
        made = report(grades((True, True)))
        assert made.summary()["tokens"]["input"] is None and made.cost() is None
        assert "not reported" in made.to_markdown()

    def test_is_written_as_json_and_markdown(self, tmp_path):
        made = report(grades((True, True), (False, True), turns=1))
        json_path, md_path = arm.write_report(made, tmp_path)
        stored = json.loads(json_path.read_text("utf-8"))
        assert stored["arm"] == "assistant" and stored["thresholds"]["accuracy"] == 70.0
        assert stored["gate"] == made.gate() and set(stored["grades"]) == {"q0", "q1"}
        text = md_path.read_text("utf-8")
        assert "## Gate" in text and "## Not right" in text and "| q1 |" in text

    def test_percentiles_are_by_nearest_rank(self):
        assert arm.percentile([], 95) == 0.0
        assert arm.percentile([5, 1, 3], 50) == 3.0
        assert arm.percentile(list(range(1, 101)), 95) == 95.0


class TestTheQuestionSet:
    @pytest.fixture
    def questions(self) -> QuestionSet:
        return load_question_set(arm.QUESTIONS_PATH)

    def test_forty_questions_half_in_each_language(self, questions):
        assert len(questions) == 40
        assert len(questions.by_language("tr")) == len(questions.by_language("en")) == 20

    def test_every_gold_query_runs_and_a_pair_shares_its_gold(self, questions):
        gold = arm.gold_rows(questions)
        for q in questions:
            if q.expect == "refuse":
                assert q.id not in gold and not q.tools
            else:
                assert gold[q.id], q.id
        for q in questions.by_language("tr"):
            if q.id in gold:
                assert rows_equal(gold[q.id], gold[q.id.replace("-tr", "-en")]), q.id

    def test_only_tools_the_assistant_has_that_read_rows_are_named(self, questions):
        for q in questions:
            assert set(q.tools) <= arm.DATA_TOOLS <= set(ASSISTANT_TOOLS), q.id

    def test_it_shares_no_question_with_the_other_sets(self, questions):
        texts = {q.text for q in questions}
        for other in ("banka-tr-en", "banka-heldout", "banka-followup", "banka-unreadable"):
            seen = {q.text for q in load_question_set(f"bench/questions/{other}.json")}
            assert not texts & seen, other


class TestTheWholeRun:
    def test_a_scripted_model_over_a_few_questions(self, harness):
        questions = load_question_set(arm.QUESTIONS_PATH)
        few = QuestionSet(
            questions.name, questions.questions[:2], identifiers=questions.identifiers
        )
        service, chat, trail = harness(
            lambda sent: say("done") if sent[-1].role == "tool" else ask("query_data", sql=TOTAL)
        )
        lines: list[str] = []
        made = arm.run_set(service, trail, chat, few, arm.gold_rows(few), say=lines.append)
        assert set(made.grades) == {"a01-tr", "a01-en"}
        assert all(grade.correct for grade in made.grades.values())
        assert len(lines) == 2 and len(trail.runs) == 2

    def test_a_price_is_read_from_the_list_when_the_model_is_there(self, tmp_path):
        path = tmp_path / "prices.json"
        path.write_text(json.dumps({"models": {"m": {"input": 3, "output": 15}}}))
        assert arm.load_price("m", path) == (3.0, 15.0)
        assert arm.load_price("other", path) is None
        assert arm.load_price("m", tmp_path / "none.json") is None
