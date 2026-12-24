"""The console's Flows screen: what can be held of it without a browser.

The console has no way to run a script in a test. What the screen shows, how it moves, the
keyboard and the content policy are measured in Chrome by the scripts under
``docs/plans/flows/spike/screen/``. Here: the files are served and in order, nothing of the
server's reaches the page as markup. The pictograms are in ``test_console_pictograms.py``.
"""

import inspect
import re
import sys

from fastapi.testclient import TestClient

from tests.warp.unit.adapters.inbound.http.test_console_guide import CONSOLE, WORDS
from truejoin.adapters.inbound.http.app import create_app
from truejoin.application.flows.service import Flows, is_address
from truejoin.application.settings import RuntimeEnv
from truejoin.domain.flows.layout import LANE, LAYER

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
    assert 'flowRead("stage", flowWindow()).goal' in screen
    for title in ("Reached {0}", "Before {0}: {1}"):
        assert title.count("{") == WORDS[title].count("{"), title
        assert f"tr`{re.sub(r'{[01]}', '${', title, count=1).split('{')[0]}" in screen, title
    # And a flow with none has the tiles it had.
    assert "tr`New in ${" in screen and "tr`In the whole flow: ${" in screen
    assert "`goal`" in (CONSOLE / "guide.js").read_text(encoding="utf-8")
