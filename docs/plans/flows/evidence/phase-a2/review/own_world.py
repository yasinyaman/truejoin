"""A world of the reviewer's own (not the repository's fixtures), and its figures by hand.

Eight orders in June 2026. The figures under HAND were worked out on paper from the guide's
rules (docs/docs/flows.md) BEFORE anything was run; see code-review.md for the working.
"""

STATEMENTS = [
    "CREATE TABLE ord (id INTEGER PRIMARY KEY, state VARCHAR(20), created_at TIMESTAMP, approved_at TIMESTAMP, amount NUMERIC(12,2))",
    "CREATE TABLE rcpt (id INTEGER PRIMARY KEY, ord_id INTEGER, received_at TIMESTAMP)",
    "CREATE TABLE mv (id INTEGER PRIMARY KEY, ord_id INTEGER, stored_at TIMESTAMP)",
    "CREATE TABLE dlv (id INTEGER PRIMARY KEY, ord_id INTEGER, sent_at TIMESTAMP, due TIMESTAMP)",
    "CREATE TABLE ordlog (id INTEGER PRIMARY KEY, ord_id INTEGER, at TIMESTAMP, old_state VARCHAR(20), new_state VARCHAR(20))",
    "CREATE TABLE pay (id INTEGER PRIMARY KEY, ord_id INTEGER, amount NUMERIC(12,2), paid_at TIMESTAMP)",
    # id, state, created, approved, amount
    "INSERT INTO ord VALUES (1,'open','2026-06-01 09:00','2026-06-03 10:00',100)",
    "INSERT INTO ord VALUES (2,'open','2026-06-02','2026-06-02',200)",          # two days, no time
    "INSERT INTO ord VALUES (3,'open','2026-06-04 09:00',NULL,400)",             # skips approved
    "INSERT INTO ord VALUES (4,'open','2026-06-10 09:00','2026-06-11 09:00',800)",
    "INSERT INTO ord VALUES (5,'open','2026-05-20 09:00','2026-06-25 09:00',1600)",
    "INSERT INTO ord VALUES (6,'cancelled','2026-06-03 09:00',NULL,3200)",       # does not count
    "INSERT INTO ord VALUES (7,'open','2026-06-28 09:00',NULL,6400)",
    "INSERT INTO ord VALUES (8,'open','2026-07-02 09:00',NULL,12800)",           # after the window
    "INSERT INTO rcpt VALUES (1,1,'2026-06-09 08:00'),(2,2,'2026-06-05 14:00'),(3,3,'2026-06-06 09:00'),(4,4,'2026-06-14 10:00')",
    "INSERT INTO mv VALUES (1,1,'2026-06-10 08:00'),(2,3,'2026-06-06 15:00'),(3,4,'2026-06-12 10:00')",
    "INSERT INTO dlv VALUES (1,1,'2026-06-20 12:00','2026-06-19'),(2,3,'2026-06-08 10:00','2026-06-09'),(3,7,'2026-06-29 09:00',NULL)",
    "INSERT INTO ordlog VALUES (1,3,'2026-06-12 11:00','delivered','returned'),(2,3,'2026-06-15 09:00','returned','sent_back'),"
    "(3,7,'2026-06-30 10:00','delivered','returned'),(4,7,'2026-06-30 12:00','returned','returned')",
    "INSERT INTO pay VALUES (1,1,60,'2026-06-21 00:00'),(2,3,40,'2026-06-09 00:00'),(3,3,10,'2026-07-05 00:00'),(4,5,500,NULL),(5,6,999,'2026-06-10 00:00')",
]

def definition(dialect="postgres", name="own", goal="delivered", places=True, **more):
    place = (lambda p: {"place": p}) if places else (lambda p: {})
    flow = {
        "format": "truejoin-flow/0", "name": name, "dialect": dialect, "follows": "ord",
        "objects": {
            "ord": {"table": "ord", "key": "id", "counts": [{"expr": "state <> 'cancelled'", "evidence": "human"}]},
            "rcpt": {"table": "rcpt", "key": "id", "via": [["rcpt_of"]]},
            "mv": {"table": "mv", "key": "id", "via": [["mv_of"]]},
            "dlv": {"table": "dlv", "key": "id", "via": [["dlv_of"]]},
            "pay": {"table": "pay", "key": "id", "via": [["pay_of"]]},
        },
        "links": {
            "rcpt_of": {"from": "rcpt", "to": "ord", "match": {"ord_id": "id"}, "evidence": "schema"},
            "mv_of": {"from": "mv", "to": "ord", "match": {"ord_id": "id"}, "evidence": "schema"},
            "dlv_of": {"from": "dlv", "to": "ord", "match": {"ord_id": "id"}, "evidence": "schema"},
            "pay_of": {"from": "pay", "to": "ord", "match": {"ord_id": "id"}, "evidence": "schema"},
        },
        "logs": {"states": {"table": "ordlog", "of": "ord", "match": {"ord_id": "id"}, "at": "at", "old": "old_state", "new": "new_state"}},
        "stages": [
            {"id": "requested", "object": "ord", "kind": "milestones", "at": "created_at", **place("vendor"), "evidence": "human"},
            {"id": "approved", "object": "ord", "kind": "milestones", "at": "approved_at", **place("vendor"), "evidence": "human"},
            {"id": "received", "object": "rcpt", "kind": "chain", "at": "received_at", **place("warehouse"), "evidence": "human"},
            {"id": "stored", "object": "mv", "kind": "chain", "at": "stored_at", **place("warehouse"), "evidence": "human"},
            {"id": "delivered", "object": "dlv", "kind": "chain", "at": "sent_at", "evidence": "human"},
            {"id": "returned", "object": "ord", "kind": "history", "log": "states", "becomes": "returned", **place("warehouse"), "evidence": "human"},
            {"id": "sent_back", "object": "ord", "kind": "history", "log": "states", "becomes": "sent_back", **place("vendor"), "evidence": "human"},
        ],
        "measures": {
            "amount": {"object": "ord", "expr": "amount"},
            "paid": {"object": "pay", "expr": "amount", "at": [{"object": "pay", "column": "paid_at"}]},
        },
        "late": [{"stage": "delivered", "after": [{"object": "dlv", "column": "due"}], "evidence": "human"}],
    }
    if goal:
        flow["goal"] = goal
    flow.update(more)
    return flow

WINDOW = ("2026-06-01T00:00:00", "2026-07-01T00:00:00")

#: By hand, for WINDOW. Days to four places.
HAND = {
    "stage": {
        "counted": 6,
        "stock": {"requested": 0, "approved": 1, "received": 1, "stored": 1, "delivered": 1, "returned": 1, "sent_back": 1},
        "inflow": {"requested": 5, "approved": 4, "received": 3, "stored": 3, "delivered": 3, "returned": 2, "sent_back": 1},
        "outflow": {"requested": 6, "approved": 3, "received": 2, "stored": 2, "delivered": 2, "returned": 1, "sent_back": 0},
        "transitions": {
            ("requested", "approved"): (4, 1.5208), ("requested", "received"): (1, 2.0), ("requested", "delivered"): (1, 1.0),
            ("approved", "received"): (2, 4.75), ("approved", "stored"): (1, 1.0417), ("received", "stored"): (2, 0.625),
            ("stored", "delivered"): (2, 5.9792), ("delivered", "returned"): (2, 2.5417), ("returned", "sent_back"): (1, 2.9167),
        },
        "amount": {"requested": 0, "approved": 1600, "received": 200, "stored": 800, "delivered": 100, "returned": 6400, "sent_back": 400},
        "paid": {"requested": 0, "approved": 0, "received": 0, "stored": 0, "delivered": 60, "returned": 0, "sent_back": 40},
        "paid_undated": 1,
        "late": {"delivered": (0.5, 2, 1)},
        "goal": {"stage": "delivered", "reached": 3, "waiting": {"amount": 2600, "paid": 0}},
    },
    "place": {
        "counted": 6,
        "stock": {"vendor": 2, "warehouse": 3, "delivered": 1},
        "inflow": {"vendor": 6, "warehouse": 6, "delivered": 3},
        "outflow": {"vendor": 5, "warehouse": 3, "delivered": 2},
        "transitions": {
            ("vendor", "warehouse"): (4, 2.8125), ("vendor", "delivered"): (1, 1.0), ("warehouse", "vendor"): (1, 2.9167),
            ("warehouse", "delivered"): (2, 6.6042), ("delivered", "warehouse"): (2, 2.5417),
        },
        "amount": {"vendor": 2000, "warehouse": 7400, "delivered": 100},
        "paid": {"vendor": 40, "warehouse": 0, "delivered": 60},
        "paid_undated": 1,
        "late": {"delivered": (0.5, 2, 1)},
    },
}
#: By hand: the moment 2026-06-10T00:00 of a weekly history up to 1 July (window from 3 June).
HAND_PAST = {
    "stage": {"counted": 4, "stock": {"requested": 1, "approved": 0, "received": 2, "stored": 0, "delivered": 1, "returned": 0, "sent_back": 0},
              "inflow": {"requested": 1, "approved": 1, "received": 3, "stored": 1, "delivered": 1, "returned": 0, "sent_back": 0}},
    "place": {"counted": 4, "stock": {"vendor": 1, "warehouse": 2, "delivered": 1}, "inflow": {"vendor": 1, "warehouse": 3, "delivered": 1}},
}
