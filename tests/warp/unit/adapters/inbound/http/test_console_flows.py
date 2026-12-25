"""The console's Flows screen: what can be held of it without a browser.

The console has no way to run a script in a test. What the screen shows, how it moves, the
keyboard and the content policy are measured in Chrome by the scripts under
``docs/plans/flows/spike/screen/``. Here: the files are served and in order, nothing of the
server's reaches the page as markup. The pictograms are in ``test_console_pictograms.py``.
"""

import inspect
import re
import sys
from typing import get_args

from fastapi.testclient import TestClient

from tests.warp.unit.adapters.inbound.http.test_console_guide import CONSOLE, WORDS
from truejoin.adapters.inbound.http.app import create_app
from truejoin.application.flows.service import (
    MOST_DAYS_APART,
    MOST_MONTHS_APART,
    Flows,
    is_address,
)
from truejoin.application.settings import RuntimeEnv
from truejoin.domain.flows.layout import LANE, LAYER
from truejoin.domain.flows.windows import Unit

SCRIPTS = ("svg.js", "flowmap.js", "flows.js")


def _client() -> TestClient:
    return TestClient(create_app(env=RuntimeEnv()))


def test_the_screen_is_served_with_what_it_uses_before_it():
    client = _client()
    page = client.get("/ui").text
    order = ["i18n.js", "svg.js", "console.js", "ontology.js", "vendor/icons/pictograms.js"]
    order += ["flowmap.js", "flows.js", "docs.js"]
    places = [page.index(f'src="/ui/{name}"') for name in order]
    assert places == sorted(places)
    for name in (*SCRIPTS, "vendor/icons/pictograms.js"):
        answer = client.get(f"/ui/{name}")
        assert answer.status_code == 200, name
        assert answer.headers["content-type"].startswith("text/javascript")
    # The files the shapes were read from are kept, not served: nothing loads an image here.
    assert client.get("/ui/vendor/icons/box.svg").status_code == 404
    assert 'id="side-flows" href="#flows"' in page


def test_nothing_of_the_servers_becomes_markup_a_style_or_a_translation():
    for name in SCRIPTS:
        script = (CONSOLE / name).read_text(encoding="utf-8")
        for never in ("innerHTML", "outerHTML", "insertAdjacentHTML", "DOMParser", "rich("):
            assert never not in script, (name, never)
        # The content policy takes no style from a script's attribute, and says so in the log.
        assert not re.search(r"\bstyle\s*:(?! \"percent\")|\.style\b|\"style\"", script), name
        # Colours are the stylesheet's.
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b", script), name
    # tr() is given texts of this file: never a name on its own.
    screen = (CONSOLE / "flows.js").read_text(encoding="utf-8")
    assert re.findall(r"(?<![\w$.])tr\((?!\")", screen) == []


def test_the_flow_colours_are_the_consoles_own_names():
    style = (CONSOLE / "console.css").read_text(encoding="utf-8")
    rules = [line for line in style.splitlines() if ".flow-" in line and "{" in line]
    assert len(rules) > 40
    for line in rules:
        without = re.sub(r"var\([^()]*\)", "", line.split("{", 1)[1])
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|\brgb|\bhsl", without), line


def test_the_drawing_reads_the_servers_cells_and_a_flows_address_is_unambiguous():
    drawing = (CONSOLE / "flowmap.js").read_text(encoding="utf-8")
    assert f"const LAYER = {LAYER:.0f}, LANE = {LANE:.0f};" in drawing
    # Where two databases have a flow of one name, the address is database:name.
    assert not is_address("crm:orders")


def test_the_screen_knows_a_flow_of_another_database_by_how_the_server_says_it():
    # A reworded refusal would list every other database beside the reason that matters.
    screen = (CONSOLE / "flows.js").read_text(encoding="utf-8")
    (said,) = re.findall(r'^const FLOW_ELSEWHERE = "([^"]+)";$', screen, flags=re.MULTILINE)
    service = inspect.getsource(sys.modules[Flows.__module__])
    assert service.count(said) == 1


def test_the_dots_ask_whether_to_move():
    drawing = (CONSOLE / "flowmap.js").read_text(encoding="utf-8")
    assert '"(prefers-reduced-motion: reduce)"' in drawing
    assert drawing.count("requestAnimationFrame(") == 2  # the start, which asks, and the next
    assert "!flowMotion.still.matches" in drawing
    screen = (CONSOLE / "flows.js").read_text(encoding="utf-8")
    style = (CONSOLE / "console.css").read_text(encoding="utf-8").split("/* Flows:", 1)[1]
    assert "requestAnimationFrame" not in screen
    assert "transition" not in style and "animation" not in style


def test_the_goals_two_tiles_are_read_from_the_stages_and_have_their_turkish():
    screen = (CONSOLE / "flows.js").read_text(encoding="utf-8")
    # A place may hold the goal and what comes before it: its own figures are not the goal's.
    assert 'flowRead("stage", flowWindow())?.goal' in screen
    for title in ("Reached {0}", "Before {0}: {1}"):
        assert sorted(re.findall(r"{\d}", WORDS[title])) == re.findall(r"{\d}", title)
    # And a flow with none has the tiles it had.
    for title in ("Reached", "Before", "New in", "In the whole flow:"):
        assert screen.count(f"tr`{title} ${{") == 1, title
    assert "`goal`" in (CONSOLE / "guide.js").read_text(encoding="utf-8")


#: The controls of arranging, as the screen and the guide name them.
ARRANGING = {
    "Arrange": "Düzenle",
    "Save positions": "Konumları kaydet",
    "As certified": "Onaylandığı gibi",
}


def test_the_controls_for_arranging_are_named_in_both_languages_and_made_once():
    screen = (CONSOLE / "flows.js").read_text(encoding="utf-8")
    for english, turkish in ARRANGING.items():
        assert WORDS.get(english) == turkish
        assert screen.count(f'tr("{english}")') == 1, english
    # A reader's page has none of it, rather than one that is hidden: the one way in is made
    # only where the caller is an administrator, and the others only once it was pressed.
    assert re.search(r'ACCESS\.admin \? \w+\([^\n]*tr\("Arrange"\), flowArrange\) : null', screen)
    assert screen.count("ACCESS.admin") == 1
    assert screen.count("flowArrange)") == 1


def test_the_screen_writes_where_a_flow_is_drawn_and_nothing_else():
    screen = (CONSOLE / "flows.js").read_text(encoding="utf-8")
    asked = re.findall(r"(?<![\w$.])api\(([^,]+),", screen)
    assert set(asked) == {'"GET"', "method"}
    (sent,) = re.findall(r"api\(method, ([^\n]+)\);", screen)
    assert sent == 'flowPath(board.look.name, "layout"), body'
    assert sorted(re.findall(r'flowSend\("(\w+)"', screen)) == ["DELETE", "PUT"]
    # Taking back what was saved asks first, in the console's own dialog.
    assert re.search(
        r"if \(!\(await ask\([^\n]+\)\)\) return[^\n]*;\n[^\n]*flowSend\(\"DELETE\"", screen
    )
    assert not re.search(r"(?<![\w$])confirm\(", screen)


def test_a_box_is_moved_by_pointer_and_by_keys_without_a_style():
    screen = (CONSOLE / "flows.js").read_text(encoding="utf-8")
    for used in ("setPointerCapture", "pointercancel", "ArrowLeft", "ArrowRight", "ArrowUp"):
        assert used in screen, used
    style = (CONSOLE / "console.css").read_text(encoding="utf-8").split("/* Flows:", 1)[1]
    # A finger on a box moves the box; beside the boxes it still moves the page. Chrome takes no
    # touch-action from an element inside an svg (arrange.mjs drags one with a finger).
    assert re.search(r'g\.addEventListener\("touchmove", [^\n]+{ passive: false }\)', screen)
    assert "touch-action" not in style
    # What is sent is in the server's own measure, which flowmap.js has.
    assert re.search(r"\* LAYER\b", screen) and re.search(r"\* LANE\b", screen)


def test_the_guide_says_how_to_arrange_to_those_who_may():
    guide = (CONSOLE / "guide.js").read_text(encoding="utf-8")
    chapter = guide.split('id: "guide-flows"', 1)[1].split('id: "guide-admin"', 1)[0]
    section = re.search(r'id: "arrange",\n(.+?)\n      },', chapter, flags=re.S)
    assert section, "no section on arranging"
    assert 'needs: "admin"' in section[1]
    for label in (*ARRANGING, "Cancel"):
        assert f"**{label}**" in section[1], label


#: The units of the buckets, as the screen and the guide name them.
UNITS = {"Days": "Günler", "Weeks": "Haftalar", "Months": "Aylar"}


def test_the_units_are_what_the_history_takes_and_named_in_both_languages():
    screen = (CONSOLE / "flows.js").read_text(encoding="utf-8")
    for english, turkish in UNITS.items():
        assert WORDS.get(english) == turkish
        assert screen.count(f'label: tr("{english}")') == 1, english
    asked = dict.fromkeys(re.findall(r'asked: "unit=(\w+)&every=(\d+)"', screen))
    assert list(asked) == [("days", "1"), ("days", "7"), ("months", "1")]
    for unit, every in asked:
        assert unit in get_args(Unit)
        assert int(every) <= {"days": MOST_DAYS_APART, "months": MOST_MONTHS_APART}[unit]


def test_the_window_is_of_whole_days_and_asked_by_no_clock_of_the_browser():
    screen = (CONSOLE / "flows.js").read_text(encoding="utf-8")
    assert "const FLOW_DAYS = 30;" in screen
    # Which day it is is the one thing read of the browser's clock.
    assert screen.count("new Date()") == 1 and "Date.now" not in screen
    assert "getHours" not in screen and "getMinutes" not in screen
    assert screen.count('type: "date"') == 1


def test_the_guide_says_how_to_set_the_window_and_the_unit():
    guide = (CONSOLE / "guide.js").read_text(encoding="utf-8")
    chapter = guide.split('id: "guide-flows"', 1)[1].split('id: "guide-admin"', 1)[0]
    section = re.search(r'id: "weeks",\n(.+?)\n      },', chapter, flags=re.S)
    assert section, "no section on time"
    for label in (*UNITS, "Last 30 days", "Play the weeks", "Stop"):
        assert f"**{label}**" in section[1], label
    assert "by the database's clock" in section[1]
