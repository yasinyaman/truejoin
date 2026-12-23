"""A ``through.to`` that names a column two records share: what is given, and what is said.

The reviewer's suspicion, not reproduced by the trial. What is right and what was expected of
the code (``RIGHT``, ``EXPECTED``) were written by hand and committed before the first run.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/equal-match/not_unique.py

Orders 1 (opened) and 2 (sent) both have number 7, order 3 (opened) has number 8. A payment of
900 has lines that name an order by its number, which is not the key of ``ord`` (``id`` is).
"""

import asyncio

from tests.flows.adapters.test_equal_on_match import checked, given_by, paying, rows_of, through
from tests.flows.adapters.test_flow_rules import reading, ruled
from tests.flows.adapters.test_sqlglot_flow import DIALECTS

ORDERS = [
    {"id": 1, "no": 7, "stage": "opened"},
    {"id": 2, "no": 7, "stage": "sent"},
    {"id": 3, "no": 8, "stage": "opened"},
]
LINES = {
    "one line, number 7": [{"pay": 1, "no": 7}],
    "two lines, numbers 7 and 8": [{"pay": 1, "no": 7}, {"pay": 1, "no": 8}],
}
#: (opened, sent, the most records link_fans should count). `equal`: each different record the
#: payment leads to has the same part. `by_line`: a line is one part; what two records of one
#: line should be given is not said in the guide, so what is held is the total: 900 or less.
RIGHT = {
    ("one line, number 7", "equal"): "opened 450, sent 450; fans 2",
    ("two lines, numbers 7 and 8", "equal"): "opened 600, sent 300; fans 3",
    ("one line, number 7", "by_line"): "at most 900 in all, or a WARN; fans 2",
    ("two lines, numbers 7 and 8", "by_line"): "at most 900 in all, or a WARN; fans 3",
}
#: Read from the code: the parts are of the different numbers (or lines), and each record of a
#: number is joined to the number's whole part.
EXPECTED = {
    ("one line, number 7", "equal"): "opened 900, sent 900; fans 1",
    ("two lines, numbers 7 and 8", "equal"): "opened 900, sent 450; fans 2",
    ("one line, number 7", "by_line"): "opened 900, sent 900; fans 1",
    ("two lines, numbers 7 and 8", "by_line"): "opened 900, sent 450; fans 2",
}


async def main() -> None:
    flow = paying({"by_no": through({"pay": "id"}, {"no": "no"})}, [["by_no"]])
    for (name, shared), right in RIGHT.items():
        case = {"orders": ORDERS, "payments": [{"id": 1, "amount": 900}], "lines": LINES[name]}
        given = [
            await given_by(reading(rows_of(case), d), ruled(flow, d, shared=shared))
            for d in DIALECTS
        ]
        assert all(one == given[0] for one in given)
        report = await checked(case, flow, shared=shared)
        fans, left = report.of("link_fans", "by_no"), report.of("nobodys", "paid")
        stages = given[0].stages
        print(f"{name}, {shared} (four dialects agree)")
        print(f"   right:    {right}")
        print(f"   expected: {EXPECTED[name, shared]}")
        print(f"   got:      opened {stages['opened']}, sent {stages['sent']}, "
              f"{sum(stages.values())} of 900; link_fans {fans.outcome}, most "
              f"{fans.detail['most']}; nobodys {left.outcome}")  # fmt: skip


if __name__ == "__main__":
    asyncio.run(main())
