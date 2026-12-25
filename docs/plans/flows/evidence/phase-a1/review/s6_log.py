"""A log that writes the same value twice, and a key that differs in case from what names it."""
import sys
sys.path.insert(0, "/tmp/review-a1")
from datetime import datetime
from h import *
FLOW = """
format: truejoin-flow/0
name: tickets
dialect: DIALECT
follows: ticket
objects:
  ticket: {table: ticket, key: id}
logs:
  ticket_log: {table: ticket_log, of: ticket, match: {ticket_id: id}, at: changed_at, old: old_state, new: new_state}
stages:
  - {id: opened, object: ticket, kind: milestones, at: opened_at}
  - {id: waiting, object: ticket, kind: history, log: ticket_log, becomes: waiting}
  - {id: closed, object: ticket, kind: history, log: ticket_log, becomes: closed}
"""
SETUP = [
 "create table ticket(id int, opened_at timestamp)",
 "create table ticket_log(ticket_id int, changed_at timestamp, old_state text, new_state text)",
 "insert into ticket values (1,'2026-06-01 09:00'),(2,'2026-06-01 10:00')",
 # ticket 1: a log that writes a row for every save, the state unchanged in two of them
 "insert into ticket_log values (1,'2026-06-02','open','waiting'),(1,'2026-06-03','waiting','waiting'),(1,'2026-06-04','waiting','waiting'),(1,'2026-06-05','waiting','closed')",
 "insert into ticket_log values (2,'2026-06-02','open','waiting')",
]
out = figures(FLOW, SETUP, datetime(2026,7,1), datetime(2026,6,1), datetime(2026,7,1), dialects=("postgres",))
show(out)
