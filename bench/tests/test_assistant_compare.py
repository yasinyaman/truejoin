"""The table of models, and the one live exchange an adapter is checked by."""

import json

from bench import assistant_compare, live_adapters
from bench import assistant_eval as arm
from tests.fusion.fakes import ScriptedChat, ask, say


def stored(tmp_path, model: str, right: list[bool], *, first: bool = True) -> None:
    grades = {
        f"q{n}": arm.RunGrade(
            correct=False, shown=ok, tool_ok=True, turns=2, input_tokens=10, output_tokens=1
        )
        for n, ok in enumerate(right)
    }
    report = arm.AssistantReport(
        "set", "anthropic", model, grades, at="2026-11-30", shown_written_first=first
    )
    arm.write_report(report, tmp_path)


class TestTheTableOfModels:
    def test_one_row_a_model_and_the_gate_by_the_rule_written_before_it_ran(self, tmp_path):
        stored(tmp_path, "early", [True] * 10, first=False)
        stored(tmp_path, "later", [True] * 9 + [False])
        text = assistant_compare.to_markdown(assistant_compare.load_reports(tmp_path, "set"), "set")
        early, later = (line for line in text.splitlines() if line.startswith("| anthropic"))
        assert "10/10 (hindsight)" in early and early.endswith("| FAIL (written rule) |")
        assert "| 0/10 | 9/10 |" in later and later.endswith("| PASS |")

    def test_models_are_paired_on_the_questions_both_answered(self, tmp_path):
        stored(tmp_path, "a", [True, True, False, False])
        stored(tmp_path, "b", [True, False, False, True])
        text = assistant_compare.to_markdown(assistant_compare.load_reports(tmp_path, "set"), "set")
        assert "| `a` | `b` | 1 | 1 | 1.00 |" in text

    def test_it_writes_the_table_beside_the_reports(self, tmp_path):
        stored(tmp_path, "a", [True])
        assert assistant_compare.main(str(tmp_path), "set") == 0
        assert (tmp_path / "compare-set.md").read_text("utf-8").startswith("# The assistant arm")
        assert assistant_compare.main(str(tmp_path), "another") == 1


class TestOneLiveExchange:
    def test_a_tool_asked_for_then_words(self):
        chat = ScriptedChat(ask("list_sources"), say("One table.", 30, 3))
        result = live_adapters.check(chat)
        assert result == {
            "asked_for_the_tool": True,
            "answered_in_words": True,
            "error": "",
            "tokens_counted": True,
        }
        assert [call["allow_tools"] for call in chat.calls] == [True, False]
        assert chat.calls[1]["messages"][-1].role == "tool"

    def test_a_model_that_answers_without_the_tool_has_not_shown_tool_calling(self):
        result = live_adapters.check(ScriptedChat(say("There are tables.")))
        assert (result["asked_for_the_tool"], result["answered_in_words"]) == (False, False)

    def test_a_failure_is_kept_as_a_line_not_raised(self):
        result = live_adapters.check(ScriptedChat(RuntimeError("no such model")))
        assert result["error"] == "RuntimeError: no such model"

    def test_the_log_names_a_host_and_never_writes_an_address(self):
        label = live_adapters.server_label
        assert label("") == "the provider's own"
        assert label("http://user:token@studio.example:1234/v1") == "studio.example"
        assert label("http://100.64.0.7:1234/v1") == "a server by address"
        assert label("http://[fd7a::1]:1234/v1") == "a server by address"

    def test_the_log_keeps_one_line_for_an_adapter_and_model(self, tmp_path):
        path = tmp_path / "log.json"
        live_adapters.record(
            {"provider": "ollama", "model": "m", "server": "localhost", "n": 1}, path
        )
        live_adapters.record(
            {"provider": "ollama", "model": "m", "server": "localhost", "n": 2}, path
        )
        live_adapters.record(
            {"provider": "openai", "model": "m", "server": "localhost", "n": 3}, path
        )
        assert [entry["n"] for entry in json.loads(path.read_text())] == [2, 3]
