"""Fingerprints, the file store, and a database being recognised the second time."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from click.testing import CliRunner

from tests.dashboards.support import ENGINE_OF, WorldGateway, load_world
from tests.dashboards.test_commands import AutoStage
from truejoin.adapters.inbound.cli import dashboards as cli
from truejoin.adapters.outbound.dashboards.profile_files import read_profile
from truejoin.adapters.outbound.dashboards.profile_store import FileProfileStore, name_of
from truejoin.adapters.outbound.db.profiler import SqlTableProfiler
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.application.dashboards.reuse import fingerprint_here, reusable_here
from truejoin.application.dashboards.service import Dashboards
from truejoin.domain.dashboards.fingerprint import Fingerprint, fingerprint_of
from truejoin.ports.profile_store import ProfileStoreError

WHEN = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


# -- the fingerprint -----------------------------------------------------------------


def test_a_fingerprint_is_of_the_tables_read_and_nothing_else() -> None:
    touched = {"orders": frozenset({"id", "Total"}), "lines": frozenset({"order_id"})}
    kinds = {
        "orders": {"id": "integer", "total": "number", "note": "text"},
        "lines": {"order_id": "integer", "amount": "number"},
        "unrelated": {"x": "text"},
    }
    here = fingerprint_of(touched, kinds)
    assert here is not None and here.needed.startswith("sha256:") and here.needed != here.whole

    # Another table in the database changes nothing; column order and case do not either.
    again = fingerprint_of(
        touched,
        {"lines": {"amount": "number", "order_id": "integer"},
         "orders": {"NOTE": "text", "Total": "number", "ID": "integer"}},
    )  # fmt: skip
    assert again == here and here.against(again) == "exact"

    # A column added to a table it reads: everything it needs is there, the table is not the same.
    added = fingerprint_of(touched, {**kinds, "orders": {**kinds["orders"], "custom": "text"}})
    assert here.against(added) == "compatible"
    # A column it reads is now text, or is gone, or its table is: not the same database.
    retyped = fingerprint_of(touched, {**kinds, "orders": {**kinds["orders"], "total": "text"}})
    assert here.against(retyped) == "none"
    assert fingerprint_of(touched, {**kinds, "orders": {"id": "integer"}}) is None
    assert fingerprint_of(touched, {"orders": kinds["orders"]}) is None
    assert here.against(None) == "none"


async def test_the_fingerprint_of_a_connected_database_reads_no_row() -> None:
    world = load_world("odoo")
    gateway = WorldGateway(world)
    profiler = SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote)
    here = await fingerprint_here(SqlglotDatasetCompiler(), profiler, world.profile)

    assert here is not None and gateway.speaking.asked == []
    other = WorldGateway(load_world("odoo"))
    again = await fingerprint_here(
        SqlglotDatasetCompiler(),
        SqlTableProfiler(other, ENGINE_OF[world.dialect], quote=other.quote),
        world.profile,
    )
    assert here.against(again) == "exact"
    # A profile for another product's tables does not fit this database at all.
    assert (
        await fingerprint_here(SqlglotDatasetCompiler(), profiler, load_world("erpnext").profile)
        is None
    )


# -- the store -----------------------------------------------------------------------


def certified():
    return load_world("odoo").profile.certify(by="ayse", at=WHEN, questions_asked=2)


def test_a_certified_profile_is_kept_and_read_back(tmp_path: Path) -> None:
    store = FileProfileStore(tmp_path / "profiles")
    assert store.all() == []
    mark = Fingerprint("sha256:a", "sha256:b")
    kept = store.save(certified(), mark, WHEN)

    assert kept.name == name_of(certified()) and kept.name.startswith("postgres-sale-order-line-")
    (again,) = store.all()
    assert again.profile.definition == certified().definition
    assert again.profile.status == "certified" and again.fingerprint == mark
    assert again.saved_at == WHEN and store.get(kept.name).name == kept.name
    # The same profile certified again is the same file; nothing half-written is left.
    store.save(certified(), mark, WHEN)
    assert [p.name for p in (tmp_path / "profiles").iterdir()] == [f"{kept.name}.yaml"]
    assert store.remove(kept.name) and not store.remove(kept.name) and store.all() == []


def test_a_draft_is_not_kept_and_no_name_leaves_the_folder(tmp_path: Path) -> None:
    store = FileProfileStore(tmp_path)
    with pytest.raises(ProfileStoreError, match="only a certified profile"):
        store.save(load_world("odoo").profile, Fingerprint("a", "b"), WHEN)
    (tmp_path.parent / "secret.yaml").write_text("x")
    for name in ("../secret", "/etc/passwd", "a/b", "", ".hidden", "UPPER", "x" * 200):
        with pytest.raises(ProfileStoreError, match="not the name"):
            store.get(name)
        with pytest.raises(ProfileStoreError, match="not the name"):
            store.remove(name)
    with pytest.raises(ProfileStoreError, match="no stored profile"):
        store.get("nothing-here")


def test_a_file_that_is_broken_or_no_longer_certified_is_not_offered(tmp_path: Path) -> None:
    store = FileProfileStore(tmp_path)
    kept = store.save(certified(), Fingerprint("a", "b"), WHEN)
    (tmp_path / "junk.yaml").write_text("{not: [a profile")
    (tmp_path / "other.yaml").write_text("format: something-else/1\n")
    assert [s.name for s in store.all()] == [kept.name]

    # Edited by hand: what it reads changed, so nobody certified what it says now.
    path = tmp_path / f"{kept.name}.yaml"
    path.write_text(path.read_text().replace("s.state = 'sale'", "s.state = 'draft'"))
    assert store.all() == []


def test_a_file_with_a_time_that_cannot_be_ordered_is_skipped_and_the_others_are_not(
    tmp_path: Path,
) -> None:
    store = FileProfileStore(tmp_path)
    kept = store.save(certified(), Fingerprint("a", "b"), WHEN)
    text = (tmp_path / f"{kept.name}.yaml").read_text()
    other = tmp_path / "another.yaml"
    for saved_at in ("2026-12-22 10:00:00", "2026-12-22", "yesterday"):  # no offset; no time
        other.write_text(re.sub("saved_at: .*", f"saved_at: {saved_at}", text))
        assert store.all() == [kept]


def test_a_folder_that_cannot_be_written_is_an_error_without_a_traceback(tmp_path: Path) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("not a folder")
    with pytest.raises(ProfileStoreError, match="could not be written"):
        FileProfileStore(blocked / "profiles").save(certified(), Fingerprint("a", "b"), WHEN)


# -- the second installation ------------------------------------------------------------


class Installation(AutoStage):
    """An installation of the same product, sharing one store of profiles with the others."""

    def __init__(self, tmp_path: Path, store: Path, name: str) -> None:
        folder = tmp_path / name
        folder.mkdir()
        super().__init__(folder)
        self.container.dashboards = Dashboards(
            **{**self.container.dashboards.__dict__, "store": FileProfileStore(store)}
        )


@pytest.fixture
def first(tmp_path: Path) -> Installation:
    one = Installation(tmp_path, tmp_path / "kept", "first")
    result = one.auto("--by", "ayse", input="1\n2\n\n\ny\n")
    assert result.exit_code == 0 and "Kept as postgres-sale-order-line-" in result.output
    return one


def second(tmp_path: Path) -> Installation:
    return Installation(tmp_path, tmp_path / "kept", "second")


def test_the_second_installation_is_asked_nothing_and_approves_once(
    first: Installation, tmp_path: Path
) -> None:
    other = second(tmp_path)
    result = other.auto("--by", "bora", input="y\n")

    assert result.exit_code == 0, result.output
    said = result.output
    assert "is on file (postgres-sale-order-line-" in said
    assert (
        "certified by ayse on " in said
        and "after 2 question(s): the tables it reads are the same here." in said
    )
    assert "Which values of" not in said and "What a dashboard could be made from" not in said
    assert "ok    header_matches_lines" in said  # checked on this installation's own data
    assert "no questions asked, 1 answer(s) from you." in said

    profile = read_profile(other.out.read_text())
    assert profile.status == "certified"
    assert (profile.certification.by, profile.certification.questions_asked) == ("bora", 0)
    assert profile.definition == read_profile(first.out.read_text()).definition
    assert other.events[-1].change.startswith(f"profile certified {profile.digest} from postgres-")
    # And it publishes the figures worked out by hand.
    published = other.run(cli.dashboard, "publish", file=other.out)
    assert published.exit_code == 0 and "total_1=6,000" in published.output


def test_yes_beforehand_works_for_the_same_tables_only(first: Installation, tmp_path: Path) -> None:
    same = second(tmp_path)
    result = same.auto("--yes")
    assert result.exit_code == 0 and "no questions asked, 0 answer(s) from you." in result.output
    assert read_profile(same.out.read_text()).status == "certified"

    # An installation with a column of its own on a table the profile reads: asked.
    customised = Installation(tmp_path, tmp_path / "kept", "customised")
    customised.gateway.speaking._run("ALTER TABLE sale_order ADD COLUMN x_region VARCHAR(20)")
    asked = customised.auto("--yes", input="y\n")
    assert "these tables have other columns that differ" in asked.output
    assert "Certify it for this database? [y/N]" in asked.output
    assert "1 answer(s) from you." in asked.output

    # With no kept profile that fits, --yes certifies nothing.
    alone = Installation(tmp_path, tmp_path / "empty", "alone")
    nothing = alone.auto("--yes", "--no-input")
    assert (
        "--yes applies to a kept profile whose tables are the same here; none is." in nothing.output
    )
    assert read_profile(alone.out.read_text()).status == "draft"


def test_a_kept_profile_that_fails_its_checks_here_gives_way_to_discovery(
    first: Installation, tmp_path: Path
) -> None:
    changed = second(tmp_path)
    # This installation adds a fee to every order's total: the lines no longer add up to it.
    changed.gateway.speaking._run("UPDATE sale_order SET amount_untaxed = amount_untaxed + 5")
    result = changed.auto(input="1\n1\n\nn\n")

    assert "STOP  header_matches_lines" in result.output
    assert "It does not hold on this database" in result.output
    assert "What a dashboard could be made from" in result.output  # discovery took over
    assert "Which values of state count?" in result.output


def test_a_database_without_a_column_the_profile_reads_is_not_recognised(
    first: Installation, tmp_path: Path
) -> None:
    other = second(tmp_path)
    other.gateway.speaking._run("ALTER TABLE sale_order_line RENAME COLUMN product_uom_qty TO qty")
    result = other.auto("--no-input")
    assert (
        "is on file" not in result.output and "What a dashboard could be made from" in result.output
    )

    # --fresh ignores what is kept even when it fits.
    fresh = Installation(tmp_path, tmp_path / "kept", "fresh").auto("--fresh", "--no-input")
    assert "is on file" not in fresh.output


def test_declining_a_kept_profile_writes_a_draft_and_says_how_to_start_over(
    first: Installation, tmp_path: Path
) -> None:
    other = second(tmp_path)
    result = other.auto(input="n\n")
    assert "Draft: " in result.output and "truejoin dashboard auto --fresh" in result.output
    assert read_profile(other.out.read_text()).status == "draft"


async def test_matches_are_found_by_dialect_and_pattern(first: Installation) -> None:
    store = first.container.dashboards.store
    profiler = first.container.dashboards.profiler_for(first.gateway, None)
    compiler = SqlglotDatasetCompiler()
    (found,) = await reusable_here(store, compiler, profiler, "postgres", "transactions@0.1.0")
    assert found.match == "exact"
    assert await reusable_here(store, compiler, profiler, "mysql", "transactions@0.1.0") == []
    assert await reusable_here(store, compiler, profiler, "postgres", "transactions@9.0.0") == []


# -- a certification is this installation's own ---------------------------------------------


def test_a_profile_certified_elsewhere_is_a_draft_here(first: Installation, tmp_path: Path) -> None:
    elsewhere = Installation(tmp_path, tmp_path / "another-store", "elsewhere")
    refused = elsewhere.run(cli.dashboard, "publish", file=first.out)
    assert refused.exit_code == 1
    assert "was certified somewhere else, not on this installation" in refused.output
    assert elsewhere.server.imports == 0

    as_draft = elsewhere.run(cli.dashboard, "publish", "--draft", file=first.out)
    assert as_draft.exit_code == 0 and "published from a draft" in as_draft.output

    # Certified here, it is this installation's.
    assert elsewhere.run(cli.profile, "certify", "--by", "cem", file=first.out).exit_code == 0
    assert elsewhere.run(cli.dashboard, "publish", "--force", file=first.out).exit_code == 0


# -- list, show, forget ---------------------------------------------------------------------


def test_list_show_and_forget(first: Installation) -> None:
    def invoke(*args: str):
        return CliRunner().invoke(
            cli.profile, list(args), obj={"container_factory": lambda path: first.container}
        )

    listed = invoke("list").output
    name = listed.split()[0]
    assert "sale_order_line (postgres), certified by ayse on " in listed
    assert "after 2 question(s)" in listed
    shown = invoke("show", name)
    assert read_profile(shown.output).definition == read_profile(first.out.read_text()).definition
    assert invoke("show", "../../etc/passwd").exit_code == 1
    assert "Forgotten." in invoke("forget", name).output
    assert "No profile is kept yet." in invoke("list").output
    assert "No such profile is kept." in invoke("forget", name).output

    first.container.dashboards = Dashboards(
        **{**first.container.dashboards.__dict__, "store": None}
    )
    assert "keeps no profiles" in invoke("list").output


def test_certify_keeps_the_profile_too(tmp_path: Path) -> None:
    one = Installation(tmp_path, tmp_path / "kept", "one")
    result = one.run(cli.profile, "certify", "--by", "ayse")
    assert result.exit_code == 0 and "Kept as postgres-sale-order-line-" in result.output
    assert len(one.container.dashboards.store.all()) == 1


def test_a_column_that_changed_its_kind_stops_the_next_publication(first: Installation) -> None:
    assert first.run(cli.dashboard, "publish", file=first.out).exit_code == 0
    # The quantity becomes a whole number: every query still runs, and it is not
    # the column that was certified.
    first.gateway.speaking._run("ALTER TABLE sale_order_line ALTER product_uom_qty TYPE INTEGER")
    imports = first.server.imports

    stopped = first.run(cli.dashboard, "publish", file=first.out)
    assert stopped.exit_code == 1
    assert "has changed since it was certified" in stopped.output
    assert first.server.imports == imports

    # Certified again as it is now, it publishes; a column added elsewhere never stopped it.
    assert first.run(cli.profile, "certify", "--by", "ayse", file=first.out).exit_code == 0
    first.gateway.speaking._run("ALTER TABLE sale_order_line ADD COLUMN x_note VARCHAR(20)")
    assert first.run(cli.dashboard, "publish", file=first.out).exit_code == 0
