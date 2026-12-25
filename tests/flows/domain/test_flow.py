"""A flow: where the objects of one database stand, and who said so."""

import copy
import json
from datetime import UTC, datetime

import pytest

from truejoin.domain.flows.flow import Flow, FlowError

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)

#: One of everything the format has but the stages of today, which stand alone (``TODAY``).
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
            "share": "weight",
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
                "share": "amount",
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
    ],
    "measures": {
        "amount": {"object": "order", "expr": "total", "unit": "currency"},
        "freight": {
            "object": "shipment",
            "expr": "cost",
            "at": [
                {"object": "shipment", "column": "sent_on"},
                {"object": "order", "column": "placed_on"},
            ],
        },
    },
    "late": [
        {
            "stage": "shipped",
            "after": [
                {"object": "order", "column": "due"},
                {"object": "order", "column": "placed_on"},
            ],
        }
    ],
    "layout": {"positions": {"placed": [0, 0], "shipped": [240, 0]}},
    "drill": {"shipped": {"profile": "postgres-shipments-1a2b3c4d5e6f"}},
}
WAITING = {"id": "waiting", "object": "order", "kind": "snapshots", "where": "state = 'ready'"}
#: A flow over a table that keeps only today's state.
TODAY = {
    "format": "truejoin-flow/0",
    "name": "orders-today",
    "dialect": "postgres",
    "follows": "order",
    "objects": {"order": {"table": "orders", "key": "id"}},
    "stages": [
        WAITING,
        {"id": "packed", "object": "order", "kind": "snapshots", "where": "state = 'packed'"},
    ],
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


def a_flow_of_today(changes: dict | None = None) -> Flow:
    return Flow.model_validate(changed(TODAY, changes or {}))


def certified() -> Flow:
    return a_flow().certify(by="ayse", at=NOW)


class TestAFlow:
    def test_it_loads_as_a_draft(self):
        flow = a_flow()
        assert flow.status == "draft" and flow.follows == "order"
        assert [stage.id for stage in flow.stages] == ["placed", "shipped", "cancelled"]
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
                "objects.invoice: of no use: no stage, no route .* reads it",
            ),
            # stages
            ({"stages.1.id": "placed"}, "stages: 'placed' is used twice"),
            # a name ends where it ends
            ({"objects.parcel\n": RAW["objects"]["shipment"]}, "objects: .* must be lower-case"),
            ({"links.a_link\n": RAW["links"]["shipment_of_order"]}, "links: .* must be lower-case"),
            ({"logs.diary\n": RAW["logs"]["order_log"]}, "logs: .* must be lower-case"),
            ({"stages.1.id": "shipped\n"}, "stages: .* must be lower-case"),
            ({"stages.1.place": "road\n"}, "stages.shipped.place: .* must be lower-case"),
            ({"measures.weight\n": RAW["measures"]["amount"]}, "measures: .* must be lower-case"),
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
            (
                {"stages.2": {**WAITING, "object": "shipment"}},
                "stages.waiting: snapshots .* 'order'",
            ),
            (
                {"stages.2": WAITING},
                "stages.waiting: snapshots stand in a flow of their own, not beside 'placed'",
            ),
            (
                {"stages": [WAITING, RAW["stages"][0]]},
                "stages.waiting: snapshots stand in a flow of their own, not beside 'placed'",
            ),
            # what names a stage or an object
            ({"late.0.stage": "lost"}, "late: no stage 'lost'"),
            ({"late.0.after.0.object": "parcel"}, "late.shipped: no object 'parcel'"),
            ({"late.0.after.1.object": "parcel"}, "late.shipped: no object 'parcel'"),
            ({"late.0.after": []}, "late.0.after"),
            ({"late.0.after": {"object": "order", "column": "due"}}, "valid list"),
            ({"late": RAW["late"] * 2}, "late.shipped: written twice, and a stage has one share"),
            ({"measures.amount.object": "parcel"}, "measures.amount: no object 'parcel'"),
            # the moment a measure's document counts from
            (
                {"measures.freight.at": None},
                "measures.freight: 'shipment' is not the followed object: at must say",
            ),
            ({"measures.freight.at": []}, "measures.freight: .* at must say"),
            (
                {"measures.amount.at": [{"object": "order", "column": "placed_on"}]},
                "measures.amount: takes no at: 'order' is what is followed, and is there from",
            ),
            ({"measures.freight.at.1.object": "parcel"}, "measures.freight.at: no object 'parcel'"),
            (
                # On one of the two routes only: a document of the other has none of it.
                {"measures.freight.at.1.object": "invoice"},
                "measures.freight.at: 'invoice' is not on every route of 'shipment'",
            ),
            # the column that is a line's share
            ({"links.shipment_of_order.share": ""}, "links.shipment_of_order.share"),
            ({"links.invoice_of_order.through.share": ""}, "links.invoice_of_order.through.share"),
            (
                {"links.invoice_of_order.share": "amount"},
                "links.invoice_of_order: the share of a line stands in through",
            ),
            ({"logs.order_log.of": "parcel"}, "logs.order_log: no object 'parcel'"),
            # expressions with nothing in them
            ({"objects.order.counts.0.expr": " "}, "objects.order.counts: an empty expression"),
            ({"logs.order_log.counts.0.expr": " "}, "logs.order_log.counts: an empty expr"),
            ({"measures.amount.expr": " "}, "measures.amount: an empty expression"),
            ({"measures.amount.unit": " "}, "measures.amount: an empty expression"),
        ],
    )
    def test_it_says_where(self, changes, said):
        with pytest.raises((FlowError, ValueError), match=said):
            a_flow(changes)

    @pytest.mark.parametrize(
        ("changes", "said"),
        [
            ({"stages.0.where": None}, "stages.waiting: snapshots needs where"),
            ({"stages.0.where": " "}, "stages.waiting: an empty expression"),
            ({"stages.0.at": "placed_on"}, "stages.waiting: snapshots takes no at"),
            (
                {"late": [{"stage": "waiting", "after": [{"object": "order", "column": "due"}]}]},
                "late.waiting: snapshots have no moment to be late at",
            ),
        ],
    )
    def test_a_flow_of_today_says_where_too(self, changes, said):
        with pytest.raises((FlowError, ValueError), match=said):
            a_flow_of_today(changes)

    @pytest.mark.parametrize(
        "read_by",
        [
            {
                "measures.owed": {
                    "object": "invoice",
                    "expr": "owed",
                    "at": [{"object": "invoice", "column": "posted"}],
                }
            },
            {"late.0.after": [{"object": "invoice", "column": "due"}]},
        ],
    )
    def test_an_object_only_a_measure_or_a_date_reads_is_of_use(self, read_by):
        # The same flow without the reader is refused: "objects.invoice: of no use ...".
        unpassed = {"objects.shipment.via": [["shipment_of_order"]]}
        assert "invoice" in a_flow({**unpassed, **read_by}).objects
        with pytest.raises(ValueError, match="objects.invoice: no route to 'order'"):
            a_flow({**unpassed, **read_by, "objects.invoice.via": None})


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
             "stages": [CHAIN, {**CHAIN, "id": "placed", "object": "order"}], "late": None,
             "measures": None},
            {"dialect": "mysql"},
            {"objects.order.table": "old_orders"},
            {"objects.order.key": "number"},
            {"objects.order.counts.0.expr": "state <> 'draft'"},
            {"objects.order.counts.1": None},
            {"objects.shipment.via.0": None},
            {"links.shipment_of_order.match": {"parent_id": "id"}},
            {"links.shipment_of_order.from": "order", "links.shipment_of_order.to": "shipment"},
            {"links.shipment_of_order.share": None},
            {"links.shipment_of_order.share": "pieces"},
            {"links.invoice_of_order.through.share": None},
            {"links.invoice_of_order.through.share": "pieces"},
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
            {"stages.2": None},
            {"stages.2.becomes": "Void"},
            {"stages.2.becomes": "Cancelled "},
            {"stages": [RAW["stages"][i] for i in (1, 0, 2)]},
            {"measures.amount.expr": "total_net"},
            {"measures.amount.unit": None},
            {"measures.freight.object": "invoice",
             "measures.freight.at": [{"object": "order", "column": "placed_on"}]},
            {"measures.freight.at.0.column": "packed_on"},
            {"measures.freight.at.1": None},
            {"measures.freight.at": RAW["measures"]["freight"]["at"][::-1]},
            {"late": None},
            {"late.0.stage": "placed"},
            {"late.0.after.0.column": "promised"},
            {"late.0.after.1": None},
            {"late.0.after": RAW["late"][0]["after"][::-1]},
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

    @pytest.mark.parametrize(
        ("where", "status"),
        [
            ("state  = 'ready' ", "certified"),
            ("state = 'ready '", "draft"),  # a space inside a quoted value is a change
            ("state = 'open'", "draft"),
        ],
    )
    def test_the_condition_of_a_stage_of_today_is_in_the_definition(self, where, status):
        raw = changed(TODAY, {"stages.0.where": where})
        said = a_flow_of_today().certify(by="ayse", at=NOW).certification
        assert Flow.model_validate({**raw, "certification": said.model_dump()}).status == status

    def test_a_draft_copy_forgets_the_certification(self):
        assert certified().as_draft().certification is None

    def test_the_short_digest_is_the_start_of_the_long_one(self):
        flow = a_flow()
        assert len(flow.digest) == 12 and flow.definition.startswith(f"sha256:{flow.digest}")


class TestPlaces:
    def test_a_stage_with_no_place_is_one_of_its_own(self):
        flow = a_flow()
        assert flow.places == {s: (s,) for s in ("placed", "shipped", "cancelled")}
        assert not flow.says_places
        assert flow.stands_in("place") == flow.stands_in("stage") == tuple(flow.places)

    def test_places_are_in_the_order_of_their_first_stages(self):
        # The second stage alone, and the first and the last together.
        flow = a_flow({"stages.0.place": "zone", "stages.2.place": "zone"})
        assert list(flow.places.items()) == [
            ("zone", ("placed", "cancelled")),
            ("shipped", ("shipped",)),
        ]
        assert flow.says_places and flow.stands_in("place") == ("zone", "shipped")
        assert flow.stands_in("stage") == ("placed", "shipped", "cancelled")

    @pytest.mark.parametrize(
        "name", ["Zone", "1st", "the zone", "zone-a", "", "x' OR '1'='1", "şube", "_zone"]
    )
    def test_a_place_is_named_as_a_stage_is(self, name):
        with pytest.raises(ValueError, match=r"stages\.shipped\.place: .* lower-case letters"):
            a_flow({"stages.1.place": name})
        with pytest.raises(ValueError, match="stages: .* lower-case letters"):
            a_flow({"stages.1.id": name, "late": []})

    @pytest.mark.parametrize("name", ["placed", "shipped"])
    def test_a_place_is_not_called_as_a_stage_is_its_own_too(self, name):
        with pytest.raises(ValueError, match=rf"stages\.shipped\.place: '{name}' is the id"):
            a_flow({"stages.1.place": name})

    def test_a_flow_of_today_has_places_too(self):
        flow = a_flow_of_today({"stages.0.place": "store", "stages.1.place": "store"})
        assert flow.places == {"store": ("waiting", "packed")}

    def test_a_place_is_in_the_definition(self):
        flow = certified()
        said = {**flow.model_dump(by_alias=True)}
        assert Flow.model_validate(said).status == "certified"
        said["stages"][0]["place"] = "zone"
        placed = Flow.model_validate(said)
        assert placed.status == "draft"
        again = placed.certify(by="ayse", at=NOW)
        assert again.status == "certified"
        digests = {
            a_flow(changes).definition
            for changes in (
                {},
                {"stages.0.place": "zone"},
                {"stages.0.place": "area"},
                {"stages.1.place": "zone"},
                {"stages.0.place": "zone", "stages.1.place": "zone"},
            )
        }
        assert len(digests) == 5

    def test_a_definition_that_says_no_place_has_the_digest_it_had(self):
        # Of these two on 676ce17, before a stage could name one.
        assert (
            a_flow().definition
            == "sha256:cb51bacc7b7d1ff60c7eb7edc6d2c40350f961f1aa81609cd15e6182a86aaebe"
        )
        assert (
            a_flow_of_today().definition
            == "sha256:fe877a57eacf4b2c50173734e5a774d3d48a633dea07de3fdd7c469a71be42d0"
        )


class TestAGoal:
    def test_it_is_a_stage_and_what_is_before_it_is_written_before_it(self):
        assert a_flow().goal is None and a_flow().before_goal == ()
        assert a_flow({"goal": "placed"}).before_goal == ()
        assert a_flow({"goal": "shipped"}).before_goal == ("placed",)
        # The order written and nothing else: what comes after it does not wait for it.
        assert a_flow({"goal": "cancelled"}).before_goal == ("placed", "shipped")
        turned = [RAW["stages"][number] for number in (2, 1, 0)]
        assert a_flow({"goal": "shipped", "stages": turned}).before_goal == ("cancelled",)

    @pytest.mark.parametrize("name", ["delivered", "", "Shipped", "zone", "orders"])
    def test_one_that_is_no_stage_is_refused(self, name):
        with pytest.raises(ValueError, match=f"goal: no stage '{name}'"):
            a_flow({"goal": name, "stages.0.place": "zone"})

    def test_a_flow_of_today_has_none(self):
        with pytest.raises(ValueError, match="goal: snapshots .* nothing reaches 'packed'"):
            a_flow_of_today({"goal": "packed"})
        with pytest.raises(ValueError, match="goal: no stage 'gone'"):
            a_flow_of_today({"goal": "gone"})

    def test_it_is_in_the_definition_when_it_is_said(self):
        said = certified().model_dump(by_alias=True)
        assert Flow.model_validate({**said, "goal": None}).status == "certified"
        aimed = Flow.model_validate({**said, "goal": "shipped"})
        assert aimed.status == "draft"
        assert aimed.certify(by="ayse", at=NOW).status == "certified"
        goals = [{}, {"goal": "placed"}, {"goal": "shipped"}, {"goal": "cancelled"}]
        assert len({a_flow(goal).definition for goal in goals}) == 4
