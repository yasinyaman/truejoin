"""A model is given the lists of links and nothing read from a row; what it says is read with care."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from bench.discovery import model_run
from tests.dashboards.support import FIXTURES
from truejoin.application.dashboards.choosing import (
    ANSWER_TOKENS,
    ShortlistChooser,
    answers,
    kept_apart,
    prompt_for,
    read_answer,
)
from truejoin.domain.dashboards.questions import Choice, Question
from truejoin.domain.dashboards.table_profile import ColumnProfile, TableProfile

LINKS = Question(
    about="links",
    ask="order declares no foreign key. Which are right?",
    choices=(
        Choice(label="customer_id of order is a customer", effect="reaches 100% of its rows",
               link=("customer_id", "customer", "id"), of="order"),
        Choice(label="customer_id of order is a product", effect="reaches 40% of its rows",
               link=("customer_id", "product", "id"), of="order"),
        Choice(label="shop_id of order is a shop", effect="reaches 100% of its rows",
               link=("shop_id", "shop", "id"), of="order"),
    ),
    assumed=(0,),
    several=True,
)  # fmt: skip
WHOSE = Question(
    about="document",
    ask="Are the rows of line lines of a document?",
    choices=(
        Choice(label="of order, through order_id", link=("order_id", "order", "id")),
        Choice(label="no: each row stands by itself"),
    ),
    table="line",
)


class Canned:
    """A model that says what it is told to, and keeps what it was asked."""

    def __init__(self, *said: str, refuse_json: bool = False) -> None:
        self.said = list(said)
        self.asked: list[dict[str, object]] = []
        self.refuse_json = refuse_json

    async def generate(self, prompt, system_prompt=None, temperature=None, max_tokens=None,
                       response_format=None) -> str:  # fmt: skip
        self.asked.append(
            {"prompt": prompt, "system": system_prompt, "temperature": temperature,
             "format": response_format, "max_tokens": max_tokens}
        )  # fmt: skip
        if self.refuse_json and response_format == "json":
            raise RuntimeError("this server has no JSON mode")
        return self.said.pop(0) if self.said else ""

    async def generate_json(self, prompt, system_prompt=None) -> str:
        return await self.generate(prompt, system_prompt, response_format="json")

    async def close(self) -> None:
        return None


def table(name: str, rows: int, *columns: str) -> TableProfile:
    return TableProfile(
        table=name,
        rows_estimate=rows,
        rows_read=rows,
        sampled=False,
        primary_key=("id",),
        columns=tuple(ColumnProfile(name=c, kind="integer", db_type="integer") for c in columns),
    )


PROFILES = {
    "order": table("order", 10, "id", "customer_id", "shop_id"),
    "customer": table("customer", 4, "id"),
    "product": table("product", 10, "id"),
    "shop": table("shop", 2, "id"),
}


def test_only_questions_about_links_go_to_a_model() -> None:
    assert answers(LINKS) and answers(WHOSE)
    values = Question(about="rows", ask="Which values of state count?",
                      choices=(Choice(label="sale", value="sale"),), values_of="d.state")  # fmt: skip
    assert not answers(values)  # it carries what rows hold


def test_the_prompt_shows_the_tables_and_the_lines_and_not_the_ticks() -> None:
    prompt = prompt_for(LINKS, PROFILES)
    assert prompt.splitlines()[:5] == [
        "Tables:",
        "- order: 10 rows; key id; columns id (integer), customer_id (integer), shop_id (integer)",
        "- customer: 4 rows; key id; columns id (integer)",
        "- product: 10 rows; key id; columns id (integer)",
        "- shop: 2 rows; key id; columns id (integer)",
    ]
    assert "1. customer_id of order is a customer (reaches 100% of its rows)" in prompt
    assert "Pick every line that is right, and none if none is." in prompt
    assert "*" not in prompt  # what the name rule ticked is not shown


@pytest.mark.parametrize(
    ("said", "read"),
    [
        ('{"picked": [1, 3], "why": "named after their tables"}', (0, 2)),
        ('Sure!\n```json\n{"picked": ["3", 1]}\n```', (2, 0)),
        ('{"picked": [1, 9, 0, 1, true]}', (0,)),  # off the list, twice, not a number
        ('{"picked": []}', ()),  # none is right: an answer
        ("[2]", (1,)),
        ("I think the first one.", None),
        ('{"choice": 1}', None),
    ],
)
def test_what_the_model_says_is_read_as_line_numbers(
    said: str, read: tuple[int, ...] | None
) -> None:
    assert read_answer(LINKS, said) == read


def test_a_question_that_takes_one_answer_takes_the_first() -> None:
    assert read_answer(WHOSE, '{"picked": [2, 1]}') == (1,)
    assert read_answer(WHOSE, '{"picked": []}') is None


async def test_an_answer_that_cannot_be_read_leaves_the_list_as_ticked() -> None:
    model = Canned("no idea")
    made = await ShortlistChooser(model).choose(LINKS, PROFILES)
    assert (made.picked, made.read, made.said) == ((0,), False, "no idea")
    assert model.asked[0]["temperature"] == 0.0 and model.asked[0]["format"] == "json"


async def test_a_server_without_a_json_mode_is_asked_again_without() -> None:
    model = Canned('{"picked": [3]}', refuse_json=True)
    made = await ShortlistChooser(model).choose(LINKS, PROFILES)
    assert made.picked == (2,) and made.read
    assert [a["format"] for a in model.asked] == ["json", None]


async def test_a_reasoning_model_has_room_to_think_before_it_answers() -> None:
    # LM Studio refuses the JSON mode; the second call once got 400 tokens, all thought.
    model = Canned('{"picked": [3]}', refuse_json=True)
    await ShortlistChooser(model).choose(LINKS, PROFILES)
    assert [a["max_tokens"] for a in model.asked] == [ANSWER_TOKENS] * 2
    assert ANSWER_TOKENS >= 8000


def test_one_table_per_column() -> None:
    assert kept_apart((1, 0, 2), LINKS) == (0, 2)  # customer_id: the first listed stays


def test_what_the_model_is_held_to_was_written_before_it_ran() -> None:
    assert model_run.CRITERIA == {
        "precision_min": 0.90,
        "recall_over_ticks_min": 0.10,
        "unreadable_max": 0,
    }


async def test_the_measurement_runs_end_to_end_with_a_model_that_picks_what_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    class Named(Canned):
        """Picks the lines named after a key: what the ticks pick, so it adds nothing."""

        async def generate(self, prompt, system_prompt=None, temperature=None, max_tokens=None,
                           response_format=None) -> str:  # fmt: skip
            await super().generate(prompt, system_prompt, temperature, max_tokens, response_format)
            named = [
                int(found.group(1))
                for line in prompt.splitlines()
                if (found := re.match(r"(\d+)\. ", line)) and "named after its key" in line
            ]
            if "Pick the one line" in prompt:
                named = named[:1] or [1]
            return json.dumps({"picked": named})

    model = Named()
    out = tmp_path / "result.json"
    code = await model_run.main(
        ["--worlds", str(FIXTURES / "odoo"), "--only", "--out", str(out),
         "--base-url", "http://10.1.2.3:1234/v1"], model=model
    )  # fmt: skip
    printed = capsys.readouterr().out
    written = json.loads(out.read_text(encoding="utf-8"))

    # Picking as the ticks do finds no more than they do: the criterion is not met.
    assert code == 1
    assert any(
        "recall" in line and "against the ticks'" in line for line in written["runs"][0]["not_met"]
    )
    assert "answerer  world" in printed and "model: precision" in printed
    summary = written["runs"][0]["summary"]
    assert summary["model"]["recall"] == summary["ticks"]["recall"]
    assert summary["model"]["unreadable"] == 0
    # The person who knows answers by themselves; the others are logged question by question.
    asked = written["runs"][0]["asked"]
    assert {a["answerer"] for a in asked} == {"ticks", "model"}
    assert all(a["right_listed"] for a in asked if a["answerer"] == "model")
    # Nothing read from a row reaches the model: the world's order names and states.
    prompts = "\n".join(str(a["prompt"]) for a in model.asked)
    for value in ("S001", "S005", "draft", "cancel", "Satış", "Website"):
        assert value not in prompts
    assert written["model"] is None and written["criteria"] == model_run.CRITERIA
    # Published as it is: no numeric address, no path of the machine that ran it.
    assert written["base_url"] == "a server by address" and written["worlds"] == ["odoo"]


async def test_answers_written_down_beforehand_are_replayed_and_the_rest_left_pending(
    tmp_path: Path,
) -> None:
    answers = tmp_path / "answers.json"
    key = model_run.Replayed.key("system", "known")
    answers.write_text(json.dumps({key: '{"picked": [1]}'}), encoding="utf-8")
    model = model_run.Replayed(answers)

    assert await model.generate("known", system_prompt="system") == '{"picked": [1]}'
    assert await model.generate("new", system_prompt="system") == ""  # unreadable: not a result
    await model.close()
    pending = json.loads(model.pending_path.read_text(encoding="utf-8"))
    assert list(pending.values()) == [{"system": "system", "prompt": "new"}]
