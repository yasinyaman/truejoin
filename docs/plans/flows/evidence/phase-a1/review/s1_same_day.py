"""Same-day stages on date-only columns: what the figures say."""
import sys
sys.path.insert(0, "/tmp/review-a1")
from datetime import datetime
from h import *
FLOW = """
format: truejoin-flow/0
name: orders
dialect: DIALECT
follows: order
objects:
  order: {table: orders, key: id}
stages:
  - {id: placed, object: order, kind: milestones, at: ordered_on}
  - {id: shipped, object: order, kind: milestones, at: shipped_on}
"""
SETUP = [
 "create table orders(id int, ordered_on date, shipped_on date)",
 # 1: shipped the day it was placed. 2: shipped five days later. 3: not shipped yet.
 "insert into orders values (1,'2026-06-01','2026-06-01'),(2,'2026-06-02','2026-06-07'),(3,'2026-06-03',null),"
 "(4,'2026-06-04','2026-06-04'),(5,'2026-06-05','2026-06-05')",
]
out = figures(FLOW, SETUP, datetime(2026,7,1), datetime(2026,6,1), datetime(2026,7,1))
show(out)
print(checks(FLOW, SETUP, datetime(2026,7,1), dialects=("postgres",), only=("order_holds","has_objects"))["postgres"])
