"""The console's settings over the file's: what may change, and how a change is checked."""

from contextlib import nullcontext

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from truejoin.adapters.outbound.settings_store.encrypted_json import EncryptedJsonSettingsStore
from truejoin.application.settings import FlowsConfig, Settings
from truejoin.application.settings_service import (
    SettingsError,
    SettingsMisfitError,
    SettingsService,
    model_paths,
)
from truejoin.domain.settings_catalog import (
    BOOTSTRAP,
    DANGEROUS,
    HELP,
    HIDDEN,
    is_bootstrap,
    is_dangerous,
    is_secret,
    section_of,
    split_label,
)
from truejoin.ports.settings_store import StoredSetting, StoredSettings


class MemoryStore:
    def __init__(self):
        self.kept = StoredSettings()

    def version(self):
        return id(self.kept)

    def load(self):
        return self.kept

    def save(self, settings):
        self.kept = settings

    def locked(self):
        return nullcontext()


def service(file_paths=frozenset()):
    file = Settings(settings={"pagination": {"default_limit": 20}}).with_file_paths(file_paths)
    return SettingsService(MemoryStore(), file)


class TestCatalog:
    def test_every_rule_names_a_real_setting(self):
        paths = set(model_paths(Settings))
        for rule in (*BOOTSTRAP, *HIDDEN, *DANGEROUS):
            assert any(p == rule or (rule.endswith(".") and p.startswith(rule)) for p in paths), (
                rule
            )

    def test_what_locks_people_out_is_bootstrap(self):
        for path in ("settings.auth.enabled", "settings.auth.api_keys", "settings.audit.enabled"):
            assert is_bootstrap(path)
        assert not is_bootstrap("settings.audit.question_text")
        assert is_dangerous("mcp.tools") and not is_dangerous("settings.pagination.max_limit")
        assert is_secret("settings.llm.default.api_key") and not is_dangerous(
            "settings.llm.default.api_key"
        )

    def test_no_secret_of_the_file_is_shown(self):
        file = Settings(
            settings={
                "auth": {
                    "enabled": True,
                    "api_keys": [
                        {"key": "a-secret-key-1234", "name": "ops", "permissions": ["all"]}
                    ],
                    "ldap": {
                        "preset": "lldap",
                        "url": "ldaps://x",
                        "user_base": "ou=people,dc=x",
                        "bind_dn": "cn=r",
                        "bind_password": "bind-pass-5678",
                    },
                },
                "masking": {"hash_secret": "h" * 40},
            }
        )
        rows = SettingsService(MemoryStore(), file).effective(file)
        assert "a-secret-key-1234" not in repr(rows)
        assert "bind-pass-5678" not in repr(rows) and "h" * 40 not in repr(rows)
        by = {r["path"]: r for r in rows}
        assert by["settings.auth.api_keys"]["value"][0]["name"] == "ops"  # who, not the key
        assert by["settings.auth.ldap.bind_password"]["has_value"] is True
        assert by["settings.masking.hash_secret"]["secret"] is True

    def test_the_languages_an_analysis_writes_in_are_set_from_the_console(self):
        # They were hidden as unread; the analysis reads both.
        rows = {r["path"]: r for r in service().effective(Settings())}
        languages = rows["settings.i18n.languages"]
        assert (languages["kind"], languages["section"], languages["locked"]) == (
            "list",
            "Language",
            "",
        )
        assert "analyze a catalog again" in languages["help"]
        assert rows["settings.i18n.translation_strategy"]["options"] == ["single", "multi"]
        assert "settings.i18n.auto_translate" not in rows

    def test_sections_and_labels(self):
        assert section_of("olap.remote.url") == "Remote sources"
        assert section_of("olap.cache_ttl") == "Analytics engine"
        assert section_of("settings.excluded_tables") == "API"
        assert section_of("settings.auth.enabled") == "Startup (file only)"
        # Where what a person approved is kept is the file's to say, for each kind alike.
        for kind in ("dashboards", "flows"):
            assert section_of(f"settings.{kind}.storage_path") == "Startup (file only)"
            assert split_label(f"settings.{kind}.storage_path") == ("", "Storage path")
        assert split_label("settings.llm.reasoning.model") == ("Reasoning", "Model")
        assert split_label("settings.pagination.max_limit") == ("", "Max limit")

    def test_the_least_group_of_a_flow_is_shown_and_lowered_only_by_its_name(self):
        rows = {r["path"]: r for r in service().effective(Settings())}
        least = rows["settings.flows.min_group"]
        assert (least["value"], least["dangerous"], least["locked"]) == (5, True, "")
        with pytest.raises(SettingsError, match="confirm it by its name"):
            service().prepare(
                {"settings.flows.min_group": 1}, (), by="admin", app_env="development"
            )
        with pytest.raises(ValidationError):
            FlowsConfig(min_group=0)

    def test_the_shares_a_check_is_graded_by_are_raised_only_by_their_names(self):
        rows = {r["path"]: r for r in service().effective(Settings())}
        pair = {
            f"settings.flows.checks.{name}_share": v for name, v in (("warn", 0.6), ("stop", 0.9))
        }
        for path in pair:
            assert (rows[path]["dangerous"], rows[path]["locked"], rows[path]["group"]) == (
                True,
                "",
                "Checks",
            )
            # What is said of it is true of it: it is no data that it exposes.
            with pytest.raises(SettingsError, match="weaken a check"):
                service().prepare({path: 0.3}, (), by="admin", app_env="development")
        both, _ = service().prepare(pair, pair, by="admin", app_env="development")
        assert both.settings.flows.checks.stop_share == 0.9
        # Each alone would be a pair with the other's default.
        with pytest.raises(SettingsError, match="warn_share <= stop_share"):
            path = "settings.flows.checks.warn_share"
            service().prepare({path: 0.6}, (path,), by="admin", app_env="development")
        assert rows["settings.flows.presets_path"]["locked"] == "bootstrap"

    def test_every_setting_the_console_changes_says_what_it_does(self):
        rows = service().effective(Settings())
        silent = [r["path"] for r in rows if not r["locked"] and not r["help"]]
        assert silent == []
        assert set(HELP) <= {r["path"] for r in rows}


class TestChanges:
    def test_a_change_validates_and_is_kept_on_commit(self):
        settings_service = service()
        merged, stored = settings_service.prepare(
            {"settings.pagination.max_limit": 5}, (), by="admin", app_env="development"
        )
        assert merged.settings.pagination.max_limit == 5
        assert settings_service.merged().settings.pagination.max_limit == 1000  # not yet kept
        settings_service.commit(stored)
        assert settings_service.merged().settings.pagination.max_limit == 5

    @pytest.mark.parametrize(
        ("changes", "confirm", "message"),
        [
            ({"settings.auth.enabled": False}, (), "configuration file only"),
            ({"settings.pagination.default_limit": 9}, (), "locks it"),
            ({"settings.nope": 1}, (), "not a setting"),
            ({"mcp.tools": ["list_sources"]}, (), "confirm"),
            ({"olap.rate_limit": "lots"}, (), "rate_limit"),
            ({"mcp.tools": ["no_such_tool"]}, ("mcp.tools",), "unknown tools"),
        ],
    )
    def test_what_is_refused(self, changes, confirm, message):
        with pytest.raises(SettingsError, match=message):
            service({"settings.pagination.default_limit"}).prepare(
                changes, confirm, by=None, app_env="development"
            )

    def test_production_rules_hold(self):
        with pytest.raises(SettingsError, match="enable_raw_query"):
            service().prepare(
                {"settings.enable_raw_query": True},
                ("settings.enable_raw_query",),
                by=None,
                app_env="production",
            )

    def test_reset_and_a_blank_secret(self):
        settings_service = service()
        path = "settings.llm.default.api_key"
        _, stored = settings_service.prepare({path: "sk-1"}, (), by=None, app_env="development")
        settings_service.commit(stored)
        _, stored = settings_service.prepare({path: ""}, (), by=None, app_env="development")
        assert stored.values[path].value == "sk-1"
        _, stored = settings_service.prepare({}, (), by=None, app_env="development", reset=[path])
        assert path not in stored.values

    def test_the_file_wins_over_a_stored_value(self):
        settings_service = service({"settings.pagination.default_limit"})
        settings_service.commit(
            StoredSettings({"settings.pagination.default_limit": StoredSetting(99)})
        )
        assert settings_service.merged().settings.pagination.default_limit == 20

    def test_effective_shows_sources_and_hides_secrets(self):
        settings_service = service({"settings.pagination.default_limit"})
        rows = {r["path"]: r for r in settings_service.effective(settings_service.merged())}
        assert rows["settings.pagination.default_limit"]["source"] == "file"
        assert rows["settings.pagination.max_limit"]["source"] == "default"
        assert rows["settings.auth.enabled"]["locked"] == "bootstrap"
        assert rows["settings.llm.default.api_key"]["value"] is None
        assert (
            rows["olap.grounding"]["kind"] == "choice"
            and "repair" in rows["olap.grounding"]["options"]
        )
        assert "settings.docs_url" not in rows


def test_the_store_encrypts_secrets(tmp_path):
    path = tmp_path / "settings.json"
    key = Fernet.generate_key()
    store = EncryptedJsonSettingsStore(path, key)
    store.save(
        StoredSettings(
            {
                "settings.llm.default.api_key": StoredSetting("sk-secret", "admin"),
                "olap.cache_ttl": StoredSetting(60),
            }
        )
    )
    text = path.read_text()
    assert "sk-secret" not in text and '"value": 60' in text
    loaded = EncryptedJsonSettingsStore(path, key).load().values
    assert loaded["settings.llm.default.api_key"].value == "sk-secret"
    assert loaded["olap.cache_ttl"].changed_by is None


class TestMisfit:
    """What the store holds does not validate over the file: which settings are named."""

    def _misfit(self, held, **file):
        kept = StoredSettings({path: StoredSetting(value=value) for path, value in held.items()})
        store = MemoryStore()
        store.save(kept)
        paths = frozenset(file.pop("file_paths", ()))
        with pytest.raises(SettingsMisfitError) as misfit:
            SettingsService(store, Settings(**file).with_file_paths(paths)).merged()
        return misfit.value

    def test_only_what_is_under_the_place_it_failed_at(self):
        checks = "settings.flows.checks"
        misfit = self._misfit(
            {f"{checks}.warn_share": 0.6, "settings.flows.min_group": 9, "olap.cache_ttl": 5}
        )
        assert misfit.paths == (f"{checks}.warn_share",)
        assert "0.6 and 0.5" in misfit.refusal

    def test_a_setting_the_failure_is_inside_of(self):
        # The place is `settings.excluded_tables.0`: below the setting, not above it.
        misfit = self._misfit({"settings.excluded_tables": [1], "settings.masking.enabled": True})
        assert misfit.paths == ("settings.excluded_tables",)

    def test_a_name_that_only_begins_alike_is_not_under_it(self):
        misfit = self._misfit({"olap.cache_ttl": "soon", "olap.cache_size": 5})
        assert misfit.paths == ("olap.cache_ttl",)

    def test_all_of_them_when_it_failed_at_the_root(self):
        held = {"mcp.tools": ["search_terms"], "settings.masking.enabled": True}
        misfit = self._misfit(held, olap={"terms": "off"})
        assert misfit.paths == ("mcp.tools", "settings.masking.enabled")

    def test_what_the_file_locks_is_not_named(self):
        held = {"mcp.tools": ["search_terms"], "settings.pagination.max_limit": 5}
        locked = {"settings.pagination.max_limit"}
        misfit = self._misfit(held, olap={"terms": "off"}, file_paths=locked)
        assert misfit.paths == ("mcp.tools",)

    def test_a_secret_of_the_wrong_shape_is_named_and_never_shown(self):
        misfit = self._misfit({"settings.llm.default.api_key": ["made-up-key-1"]})
        assert misfit.paths == ("settings.llm.default.api_key",)
        assert "made-up-key-1" not in str(misfit) + misfit.refusal + repr(misfit.__dict__)
        assert misfit.__context__ is None and misfit.__cause__ is None
