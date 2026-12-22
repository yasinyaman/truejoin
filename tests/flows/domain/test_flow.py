"""A flow: where the objects of one database stand, and who said so."""

import copy
import json
from datetime import UTC, datetime

import pytest

from truejoin.domain.flows.flow import Flow, FlowError

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)

#: One of everything the format has.
RAW = {
    "format": "truejoin-flow/0",
    "name": "orders",
    "dialect": "postgres",
    "title": {"en": "Orders", "tr": "Sipariş"},
    "follows": "order",
    "objects": {
        "order": {
            "table": "orders",
            "key": "id",
            "title": {"en": "Order"},
            "counts": [
                {"expr": "state <> 'void'", "reason": {"en": "Never placed"}, "evidence": "human"},
                {"expr": "total > 0"},
            ],
        },
        "shipment": {
            "table": "shipments",
            "key": "id",
            "via": [["shipment_of_order"], ["shipment_of_invoice", "invoice_of_order"]],
        },
        "invoice": {"table": "invoices", "key": "id", "via": [["invoice_of_order"]]},
    },
    "links": {
        "shipment_of_order": {
            "from": "shipment",
            "to": "order",
            "match": {"order_id": "id"},
            "evidence": {"source": "data", "confidence": 0.9},
        },
        "shipment_of_invoice": {
            "from": "shipment",
            "to": "invoice",
            "match": {"invoice_id": "id"},
        },
        "invoice_of_order": {
            "from": "invoice",
            "to": "order",
            "through": {
                "table": "invoice_lines",
                "from": {"invoice_id": "id"},
                "to": {"order_id": "id"},
            },
        },
    },
    "logs": {
        "order_log": {
            "table": "changes",
            "of": "order",
            "match": {"row_id": "id"},
            "at": "changed",
            "old": "was",
            "new": "became",
            "counts": [{"expr": "kind = 'order'"}],
        }
    },
    "stages": [
        {"id": "placed", "object": "order", "kind": "milestones", "at": "placed_on"},
        {"id": "shipped", "object": "shipment", "kind": "chain", "at": "sent_on"},
        {
            "id": "cancelled",
            "object": "order",
            "kind": "history",
            "log": "order_log",
            "becomes": "Cancelled",
            "title": {"en": "Cancelled"},
        },
        {"id": "waiting", "object": "order", "kind": "snapshots", "where": "state = 'ready'"},
    ],
    "measures": {"amount": {"object": "order", "expr": "total", "unit": "currency"}},
    "late": [{"stage": "shipped", "after": {"object": "order", "column": "due"}}],
    "layout": {"positions": {"placed": [0, 0], "shipped": [240, 0]}},
    "drill": {"shipped": {"profile": "postgres-shipments-1a2b3c4d5e6f"}},
}
CHAIN = {"id": "shipped", "object": "shipment", "kind": "chain", "at": "sent_on"}


def changed(raw: dict, changes: dict) -> dict:
    """``raw`` with the values at some dotted paths replaced, or left out for ``None``."""
    raw = copy.deepcopy(raw)
    for path, value in changes.items():
        *parents, last = path.split(".")
        target = raw
        for key in parents:
            target = target[int(key)] if isinstance(target, list) else target[key]
        if isinstance(target, list):
            last = int(last)
        if value is None:
            del target[last]
        else:
            target[last] = value
    return raw


def a_flow(changes: dict | None = None) -> Flow:
    return Flow.model_validate(changed(RAW, changes or {}))


def certified() -> Flow:
    return a_flow().certify(by="ayse", at=NOW)


class TestAFlow:
    def test_it_loads_as_a_draft(self):
        flow = a_flow()
        assert flow.status == "draft" and flow.follows == "order"
        assert [stage.id for stage in flow.stages] == ["placed", "shipped", "cancelled", "waiting"]
        assert flow.tables == ("orders", "shipments", "invoices", "invoice_lines", "changes")

    def test_the_least_there_can_be(self):
        flow = Flow.model_validate(
            {
                "format": "truejoin-flow/0",
                "name": "least",
                "dialect": "mysql",
                "follows": "order",
                "objects": {"order": {"table": "orders", "key": "id"}},
                "stages": [RAW["stages"][0]],
            }
        )
        assert flow.status == "draft" and flow.tables == ("orders",)

    def test_evidence_is_a_word_or_more_and_silence_says_so(self):
        flow = a_flow()
        first, second = flow.objects["order"].counts
        assert (first.evidence.source, second.evidence.source) == ("human", "unstated")
        assert flow.links["shipment_of_order"].evidence.confidence == 0.9

    def test_a_link_is_walked_from_either_end(self):
        # The trial's production reaches its order through a move that points at both.
        flow = a_flow(
            {
                "links.shipment_of_invoice": {
                    "from": "invoice",
                    "to": "shipment",
                    "match": {"shipment_id": "id"},
                }
            }
        )
        assert flow.objects["shipment"].via[1] == ["shipment_of_invoice", "invoice_of_order"]


class TestAFlowThatDoesNotHoldTogether:
    @pytest.mark.parametrize(
        ("changes", "said"),
        [
            ({"format": "truejoin-flow/9"}, "format: this reads truejoin-flow/0, not"),
            ({"dialect": "sqlite"}, "dialect"),
            ({"follows": "parcel"}, "follows: no object 'parcel'"),
            ({"stages": []}, "no stages"),
            ({"objects.Order 1": {"table": "t", "key": "id"}}, "objects: 'Order 1' must be"),
            ({"objects.order.key": ""}, "key"),
            ({"objects.order.colour": "red"}, "colour"),
            # links
            ({"links.shipment_of_order.to": "parcel"}, "links.shipment_of_order: no object 'par"),
            ({"links.shipment_of_order.from": "parcel"}, "links.shipment_of_order: no object 'p"),
            ({"links.shipment_of_order.to": "shipment"}, "links.shipment_of_order: .* to itself"),
            ({"links.shipment_of_order.match": None}, "links.shipment_of_order: .* or through"),
            (
                {"links.invoice_of_order.match": {"order_id": "id"}},
                "links.invoice_of_order: .* or through",
            ),
            # routes
            ({"objects.shipment.via": [["lost"]]}, "objects.shipment.via: no link 'lost'"),
            (
                {"objects.shipment.via": [["invoice_of_order"]]},
                "objects.shipment.via: 'invoice_of_order' does not touch 'shipment'",
            ),
            (
                {"objects.shipment.via": [["shipment_of_invoice", "shipment_of_order"]]},
                "objects.shipment.via: 'shipment_of_order' does not touch 'invoice'",
            ),
            (
                {"objects.shipment.via": [["shipment_of_invoice"]]},
                "objects.shipment.via: a route ends at 'invoice', not at 'order'",
            ),
            (
                {"objects.shipment.via": [["shipment_of_order"] * 3]},
                "objects.shipment.via: a route comes back to 'shipment'",
            ),
            (
                {"objects.order.via": [["shipment_of_order"] * 2]},
                "objects.order.via: a route comes back to 'order'",
            ),
            ({"objects.shipment.via": None}, "objects.shipment: no route to 'order'"),
            (
                {"objects.shipment.via": [["shipment_of_order"]]},
                "objects.invoice: holds no stage and no route passes through it",
            ),
            # stages
            ({"stages.1.id": "placed"}, "stages: 'placed' is used twice"),
            ({"stages.1.kind": "guess"}, "kind"),
            ({"stages.1.object": "parcel"}, "stages.shipped: no object 'parcel'"),
            ({"stages.1.kind": "milestones"}, "stages.shipped: milestones .* 'order'"),
            ({"stages.0.kind": "chain"}, "stages.placed: chain .* another object"),
            ({"stages.0.at": None}, "stages.placed: milestones needs at"),
            ({"stages.1.at": None}, "stages.shipped: chain needs at"),
            ({"stages.1.where": "state = 'x'"}, "stages.shipped: chain takes no where"),
            ({"stages.2.log": None}, "stages.cancelled: history needs log"),
            ({"stages.2.becomes": None}, "stages.cancelled: history needs becomes"),
            ({"stages.2.at": "changed"}, "stages.cancelled: history takes no at"),
            ({"stages.2.log": "diary"}, "stages.cancelled: no log 'diary'"),
            (
                {"stages.2.object": "shipment"},
                "stages.cancelled: log 'order_log' is about 'order', not 'shipment'",
            ),
            ({"stages.3.where": None}, "stages.waiting: snapshots needs where"),
            ({"stages.3.at": "placed_on"}, "stages.waiting: snapshots takes no at"),
            ({"stages.3.object": "shipment"}, "stages.waiting: snapshots .* 'order'"),
            # what names a stage or an object
            ({"late.0.stage": "lost"}, "late: no stage 'lost'"),
            ({"late.0.after.object": "parcel"}, "late.shipped: no object 'parcel'"),
            ({"measures.amount.object": "parcel"}, "measures.amount: no object 'parcel'"),
            ({"logs.order_log.of": "parcel"}, "logs.order_log: no object 'parcel'"),
            # expressions with nothing in them
            ({"objects.order.counts.0.expr": " "}, "objects.order.counts: an empty expression"),
            ({"logs.order_log.counts.0.expr": " "}, "logs.order_log.counts: an empty expr"),
            ({"stages.3.where": " "}, "stages.waiting: an empty expression"),
            ({"measures.amount.expr": " "}, "measures.amount: an empty expression"),
            ({"measures.amount.unit": " "}, "measures.amount: an empty expression"),
        ],
    )
    def test_it_says_where(self, changes, said):
        with pytest.raises((FlowError, ValueError), match=said):
            a_flow(changes)


class TestCertifying:
    def test_it_says_who_when_and_after_how_many_questions(self):
        flow = a_flow().certify(by="ayse", at=NOW, questions_asked=4, accepted=("b", "a", "b"))
        assert flow.status == "certified"
        said = flow.certification
        assert (said.by, said.at, said.questions_asked) == ("ayse", NOW, 4)
        assert said.accepted == ("a", "b")
        assert a_flow().status == "draft"  # certify returns a new flow

    @pytest.mark.parametrize(
        "changes",
        [
            {"follows": "invoice", "objects.invoice.via": None,
             "objects.order.via": [["invoice_of_order"]],
             "objects.shipment.via": [["shipment_of_invoice"]],
             "stages": [CHAIN, {**CHAIN, "id": "placed", "object": "order"}], "late": None},
            {"dialect": "mysql"},
            {"objects.order.table": "old_orders"},
            {"objects.order.key": "number"},
            {"objects.order.counts.0.expr": "state <> 'draft'"},
            {"objects.order.counts.1": None},
            {"objects.shipment.via.0": None},
            {"links.shipment_of_order.match": {"parent_id": "id"}},
            {"links.shipment_of_order.from": "order", "links.shipment_of_order.to": "shipment"},
            {"links.invoice_of_order.through.table": "other_lines"},
            {"links.invoice_of_order.through.from": {"parent": "id"}},
            {"links.invoice_of_order.through.to": {"parent": "id"}},
            {"logs.order_log.table": "journal"},
            {"logs.order_log.match": {"doc_id": "id"}},
            {"logs.order_log.at": "seen"},
            {"logs.order_log.old": "before"},
            {"logs.order_log.new": "after"},
            {"logs.order_log.counts": None},
            {"stages.0.id": "asked"},
            {"stages.0.at": "asked_on"},
            {"stages.3": None},
            {"stages.2.becomes": "Void"},
            {"stages.2.becomes": "Cancelled "},
            {"stages.3.where": "state = 'open'"},
            {"stages": [RAW["stages"][i] for i in (1, 0, 2, 3)]},
            {"measures.amount.expr": "total_net"},
            {"measures.amount.unit": None},
            {"measures.amount.object": "invoice"},
            {"late": None},
            {"late.0.stage": "placed"},
            {"late.0.after.column": "promised"},
        ],
    )  # fmt: skip
    def test_changing_what_it_reads_makes_it_a_draft_again(self, changes):
        raw = changed(RAW, changes)
        raw["certification"] = certified().certification.model_dump()
        assert Flow.model_validate(raw).status == "draft"

    @pytest.mark.parametrize(
        "changes",
        [
            {"name": "sales"},
            {"title": {"en": "Reworded"}},
            {"objects.order.title": None},
            {"stages.2.title": {"en": "Called off"}},
            {"measures.amount.title": {"en": "Amount"}},
            {"objects.order.counts.0.reason": {"en": "Reworded"}},
            {"objects.order.counts.0.evidence": "model"},
            {"links.shipment_of_order.evidence": "schema"},
            {"stages.0.evidence": "human"},
            {"late.0.evidence": "human"},
            {"layout.positions.placed": [10, 20]},
            {"layout": None},
            {"drill": None},
            # Spacing outside a quoted value, and the order of what has none.
            {"objects.order.counts.0.expr": " state  <>\n'void'"},
            {"stages.3.where": "state  = 'ready' "},
            {"objects.order.counts": RAW["objects"]["order"]["counts"][::-1]},
            {"objects.shipment.via": RAW["objects"]["shipment"]["via"][::-1]},
            {"objects": dict(reversed(RAW["objects"].items()))},
            {"links": dict(reversed(RAW["links"].items()))},
        ],
    )
    def test_changing_only_how_it_is_described_does_not(self, changes):
        raw = changed(RAW, changes)
        assert json.dumps(raw) != json.dumps(RAW)
        raw["certification"] = certified().certification.model_dump()
        assert Flow.model_validate(raw).status == "certified"

    def test_a_space_inside_a_quoted_value_is_a_change(self):
        assert a_flow({"stages.3.where": "state = 'ready '"}).definition != a_flow().definition

    def test_a_draft_copy_forgets_the_certification(self):
        assert certified().as_draft().certification is None

    def test_the_short_digest_is_the_start_of_the_long_one(self):
        flow = a_flow()
        assert len(flow.digest) == 12 and flow.definition.startswith(f"sha256:{flow.digest}")
