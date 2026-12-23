---
description: "Which Truejoin settings live in the YAML file and which are changed from the console, with the environment variables and the settings that need confirmation."
---

# Configuration: the file and the console

A server reads a small YAML file (`config/database.yaml`) for what it needs
before anything else. Everything else is set from the console's **Settings**
tab by an admin, kept in `settings.settings_store.path`, and served at once:
the server rebuilds itself with the new settings before the change is
answered. `config/reference.yaml` lists every setting with comments.

## What the file holds

These are read from the file only; the console shows them read-only under
**Startup (file only)**:

| Settings | Why they stay in the file |
|---|---|
| `settings.api_prefix`, `mcp.http_path`, `mcp.stdio_api_key_name` | Every client's URLs depend on them |
| `settings.auth.*` (enabled, keys, public paths, OpenID Connect, the directory `auth.ldap`, local users `auth.users`) | From the console, one mistake or one intruder could lock everyone out |
| `settings.audit.enabled`, `settings.audit.file` | An intruder must not be able to switch off the trail of what they did |
| `settings.masking.hash_secret` | The pseudonym key: changing it breaks every join on a pseudonym |
| `settings.catalog.storage_path`, `settings.auth.key_store`, `settings.database_store.*`, `settings.settings_store.*` | Where the server keeps what the console changes |
| `settings.dashboards.storage_path`, `settings.flows.storage_path` | Where certified profiles and flows are kept |
| `settings.flows.presets_path` | The folder of the firm's own [presets](flows.md#a-firms-own-presets) (`./data/flow-presets`): which files of the server are read is not said from a browser |
| `olap.enabled`, `olap.database`, `olap.memory_limit`, `olap.threads`, `olap.external_access`, `olap.temp_directory`, `olap.max_temp_directory_size` | The DuckDB engine itself |
| `databases` | The databases every start needs; more can be added from the console (Administration, Databases) |

Environment variables stay as they are: `APP_ENV`, `CONFIG_PATH`, `CORS_ORIGINS`
(empty means `*`, which production refuses), `API_HOST`, `API_PORT`, `API_WORKERS`,
`LOG_LEVEL`, `LOG_FORMAT`; a model's key from `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` or
`GOOGLE_API_KEY` when its `api_key` is empty; the deprecated `FUSION_*` and `WARP_*`
variables, which still set their `olap` settings and lock them as the file would; and
`TRUEJOIN_SECRET_KEY`, the Fernet key that encrypts what the console keeps (database
passwords, model API keys) and signs password sign-ins. It is required whenever a store,
`auth.ldap` or `auth.users` is set: a store without it refuses to start (and
`truejoin config validate` says so), and sessions read it by that name even when a
store's `key_env` names another:

```bash
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

## What the console changes

Every other setting: the API's limits and exports, raw SQL, masking rules,
what the audit trail keeps of a question, the catalog and analysis options,
the models (`settings.llm.*`), the languages catalogs are written in, the analytics engine's budgets,
cache, how often loaded data is reloaded (`olap.refresh_interval`), rate limit and grounding, remote sources, the MCP profile and tools,
and for [flows](flows.md#from-which-share-a-check-says-more) the least group shown and the shares a check warns and stops from.

- **At once.** A change is checked as a whole (every validator, and the
  production rules under `APP_ENV=production`), kept, and served by a new
  generation of the server built beside the running one: table routes,
  `/olap`, MCP and the catalog. Requests already running finish on the old
  one, which is closed 30 seconds later. If the new one does not build,
  nothing changes and the change is not kept. A file-backed `olap.database`
  cannot be open twice: then `/olap` pauses while it rebuilds. A rebuild
  reconnects the databases and starts the OLAP cache empty; tables load again
  as they are queried.
- **Locked by the file.** A setting the file writes is shown with a `file`
  badge and cannot be changed from the console. Delete it from the file to
  manage it there. A value that reads the environment (`${VAR}`) stays in the file.
- **Sensitive settings** (raw SQL, masking, where samples and questions are
  sent, sample values in the OpenAPI spec, keeping question text, the models,
  remote sources, the backup path, the debug routes, the MCP profile and tools, a flow's
  least group and the shares its checks are graded by)
  are applied only after their names are typed back.
- **Two that are one pair.** `settings.flows.checks.warn_share` (0.2) and `stop_share` (0.5)
  have to hold `0 < warn_share <= stop_share <= 1` together. In the console, a change of one that
  would break it is refused and the old pair stands: change both in one save. In the file,
  writing one of them can break the pair with the one the console holds, and then the server
  [does not start](#when-the-consoles-settings-do-not-fit-the-file).
- **Secrets** (`*.api_key`) are encrypted in the store and never shown; a
  blank value keeps the one kept.
- **Who.** Only a caller with the `admin` permission (an API key, or a signed-in
  user whose roles or permissions grant it). With authentication off, changes are
  refused outside `APP_ENV=development`.
- **Trail.** Each change is an `access_change` event naming the paths changed
  (`settings olap.cache_ttl,...`), never their values.
- **Reset** returns a setting to the file's or the default value.
- **Not offered:** `settings.docs_url`, `settings.redoc_url`,
  `settings.llm.language_prompts`, `settings.i18n.fallback_language` and
  `settings.i18n.auto_translate` are not read by anything, so the console leaves them
  out (`/docs` and `/redoc` are served outside production only).
- **Several workers** sharing the store pick a change up within 30 seconds.

The same is available over the API: `GET`, `PUT /settings`
(`{"changes": {path: value}, "reset": [path], "confirm": [path]}`) under the
API prefix.

## Commands

A command runs on the settings the server would run on: the file's with the console's over
them. That holds for `truejoin serve --transport stdio` and `truejoin pilot` (masking, the
tools offered, the term layer), and for `catalog`, `flow`, `profile` and `dashboard`. They
need `TRUEJOIN_SECRET_KEY` when the file names a store. `truejoin users` reads only what the
file alone can say, and needs no key for the settings.

- **`truejoin config show`** prints those settings, secrets masked. When there is a store,
  comments above them name the settings that are the console's and those that are the file's
  (or an environment variable's); the rest are defaults. Without a usable key it prints
  the file's alone, and its first line says so. Databases added from the console are not listed.
- **`truejoin config validate --production`** applies the production rules to those settings,
  so a setting the console holds is refused here as it would be at the start.
- **A stdio session keeps the settings it started with.** One already open does not see a
  change made in the console: end it and start it again after turning masking on.

## When the console's settings do not fit the file

The console's settings were checked against the file as it was when they were changed.
A later change of the file can leave the two at odds: it writes a `stop_share` below the
`warn_share` the console holds, it no longer has the `masking.hash_secret` a `hash` rule of
the console's needs, or it turns `olap.terms` off while the console's `mcp.tools` names a term
tool. Then **the server does not start**: starting on the file alone would drop everything
the console holds, masking included. It says which of the console's settings are at
fault, what is wrong, and exits with 1:

```text
Error: the settings kept from the console do not fit the configuration file:
settings.flows.checks.warn_share (Value error, 0 < warn_share <= stop_share <= 1 has to hold,
and they are 0.6 and 0.5). ...
```

(one line; broken here). Where the fault cannot be put down to one block, every setting
the console holds over the file is named, and the reason says which matter.

- **To get back**, write the setting to change in the file. What the file writes is locked,
  so the file's value decides and the console's is passed over; the console's other
  settings stay as they are. Or undo the change of the file. The store needs no touching.
- **Before a restart**, `truejoin config validate` makes the same check, when
  `TRUEJOIN_SECRET_KEY` is in its environment, and exits with 1 the same way.
- **Every command** that loads the configuration says it too, in one line, and does nothing.
  `truejoin users` and `truejoin config show`, which need no key, make the check only when
  the key is there.
- **A server already running** goes on with the settings it has. A change of the settings
  that meets the misfit is refused with the reason and not kept, and one made elsewhere is
  not picked up: the reason is in the log.

!!! warning "A store that is lost is an empty store"
    The refusal above needs the store to be there. A store file that is gone (a volume that
    was not mounted, a file deleted) reads as one that holds nothing: the server starts on
    the file's settings and says nothing, and so does a kept setting this version no longer
    knows. What has to hold whatever happens to the store, masking first of all, belongs in
    the configuration file, where it is also locked against a change from the console.

## Moving an existing file to the console

```bash
truejoin config import -c full.yaml --minimal-out database.yaml
```

copies every setting the console may hold from `full.yaml` into the store
(the file must name `settings.settings_store.path`, and `TRUEJOIN_SECRET_KEY`
must be set), and writes `database.yaml` with only what must stay: the
startup settings, the databases, and any value read from the environment.
Serve with the new file. Without `--minimal-out` it lists what to delete from
the file; until then the file keeps those settings locked.
