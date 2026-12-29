# CLAUDE.md

Home Assistant custom integration (Marketplace, formerly HACS) for TrueNAS, named "TrueNAS Link". Domain: `truenas_link` (renamed from `truenas` in 2.0.0 so it can sit next to upstream). All code lives in `custom_components/truenas_link/`. Repository: `anto294/homeassistant-truenas`, which started as a fork of `tomaae/homeassistant-truenas` (domain `truenas`) and is distributed separately through HACS. Repository links (manifest, README, release scripts) must point to the fork, not upstream.

## TrueNAS API reference

- Index of all versions: https://api.truenas.com/
- 25.10: https://api.truenas.com/v25.10/
- 27.0: https://api.truenas.com/v27.0/

Check a method's name, parameters and return shape in these docs before adding or changing any `api.query(...)` call. Methods get renamed or removed between releases. For example, 25.04 has VMs and containers in `virt.instance.*`, and since 25.04.2 also VMs in `vm.*`. 25.10 has VMs in `vm.*` and containers in `virt.instance.*`, and 27.0 has `container.*` instead of that. The integration reads neither `vm.*` on 25.04 nor `virt.instance.*` on 25.10 yet. When behavior differs between versions, write code that handles both, and branch with `coordinator.version_at_least(major, minor)`. The README has a table of which methods each release uses ("Supported TrueNAS versions").

The docs keep the page of a method that a release removed, with a "DEPRECATED: this method is scheduled to be removed in vNN" line, and the server still answers it for now, so neither shows that it is gone. Read the page for that line, and look for `removed_in` in the source of the [middleware](https://github.com/truenas/middleware). Look for method names that the code puts together too, such as `f"service.{action}"`. Known so far:

- `service.start`, `stop`, `restart` and `reload` were removed in v27. The integration uses `service.control` since 25.10, and them only on 25.04.
- `auth.login_with_api_key` is scheduled to be removed in v28, for `auth.login_ex` with the mechanism `API_KEY_PLAIN`. A TrueNAS 28 still has it in its v27.0.0 API, which the integration uses there. That way the login, the polls and most actions were tried on the nightly of 2026-12-28 and worked; a reboot, the start of an app and the cloud sync actions were not tried there. Only `cloudsync.query` failed, with any `select`, through the versions 25.10.5 and 27.0.0 but not through 27.1.0 and 28.0.0 ("Object of type Secret is not JSON serializable"), which is an error of TrueNAS: look at it again before 28 comes out. `auth.login_ex` also needs the user name of the key, which entries do not have, so it only has to replace the old login when `KNOWN_API_VERSION` reaches 28, or before TrueNAS stops serving v27.0.0 (its releases drop versions after a while). `auth.me` gives the user name as long as the old login works.

To support a new release, compare its models in `api/v*/` of the middleware with those of `KNOWN_API_VERSION` in `api.py` for every method and field in use, add what it needs, and only then raise that constant. Mind the aliases there: the name of a field in the answer is the alias, if it has one.

## Architecture

- **`api.py`**: `TrueNASAPI` is an **asynchronous** JSON-RPC 2.0 client over websocket, using the aiohttp session it is given (`async_get_clientsession`, one per Verify SSL choice, never closed here). It connects to `wss://<host>/api/current` and logs in with `auth.login_with_api_key`. If `https://<host>/api/versions`, which needs no login, says that TrueNAS is newer than `KNOWN_API_VERSION`, it connects to that version instead: TrueNAS serves older versions next to its own and converts for them. `query(method, params)` returns `result`, or `None` on an exception, and disconnects when that happens. It does not reconnect during a poll: a poll connects at its start, if the connection is down or the next poll would be more than `LOGIN_INTERVAL` after the last login, so a connection that is lost during a poll always ends it in `UpdateFailed`. `connected()` looks at the socket too, because aiohttp marks a connection as closed only when something reads from it, so not between two polls. Every answer is awaited for at most `RESPONSE_TIMEOUT` seconds, and a timeout or a cancellation always closes the connection, because all requests use `id` 0 and a late answer would be read as the next request's. A new call that TrueNAS can keep waiting for longer must stay below that value. `call(method, params)` raises instead, and says with `request_sent` whether the request went out. If it did not, because the connection was gone already, it tries once more over a new one. An `asyncio.Lock` serializes calls. `disconnect()` ends one connection, and the next poll or action connects again; `close()` is for an entry that goes away, as an action can still be running then and must not connect again. Connection errors map to string codes in `self._error`, and those codes match the keys in `strings.json` / `translations/*.json`. A rejected login returns `result: false`, which gives `invalid_key` and starts reauthentication, which stops the polls. So `connect()` sends the key a second time first: TrueNAS 27.0 (`login_ex_impl.py`) can refuse a good key once, as it answers no while it restores its own copy of the keys; 25.04 and 25.10 try again by themselves. aiohttp answers a server's pings only during `receive()`, so not between polls: TrueNAS' middleware does not turn on its heartbeat today (`WebSocketResponse()` without `heartbeat`), but if it did, a server sending pings would close idle connections and polls would fail.
- **`coordinator.py`**: `TrueNASCoordinator(DataUpdateCoordinator)` polls every 60s. `_async_update_data` awaits each `get_*` method. `get_systeminfo` has to work; `_async_run_part` isolates the others, so an exception in one leaves its section as it was, as a failed query does, and is logged once. The tests fail on such an exception (`run_in_hass`), unless they say `may_fail`. A failed query keeps the last values, but not for ever: `fresh` holds what TrueNAS answered in the current poll, and after `OUTDATED_AFTER_POLLS` polls without an answer `is_outdated` makes the entities that depend on the query unavailable. A value that does not come from the query of its section needs its entry in `QUERY_OF_VALUE`, and `tests/test_outdated_values.py` fails on a query it does not know. The update check runs every 12h. All state is stored in `self.ds[<section>]` (`system_info`, `interface`, `disk`, `pool`, `dataset`, `service`, `vm`, `cloudsync`, `replication`, `snapshottask`, `app`, `container`, `cronjob`).
- **`apiparser.py`**: `parse_api(data, source, key, vals, ensure_vals)` normalizes API responses into `self.ds`. `source` paths use `/` to select nested fields (for example, `"progress/percent"`). `type: "bool"` uses `from_entry_bool`. Prefer `parse_api` over hand-written dict access.
- **Entities**: these are declarative. `sensor_types.py`, `binary_sensor_types.py`, `update_types.py` and `switch_types.py` define `*EntityDescription` dataclasses with these fields:
  - `data_path`: key in `ds`
  - `data_attribute`: value
  - `data_reference`: uid field for per-item entities
  - `data_name`
  - `data_attributes_list`: extra attributes
  - `ha_group`: device
  - `func`: class name in the platform's dispatcher
- **`entity.py`**: `async_add_entities` creates entities from the descriptions. `SENSOR_SERVICES` lists actions as `[service, schema, method_name]`. `TrueNASEntity` builds `unique_id` as `<name>-<key>[-<uid>]`. Don't change this format, because existing users' entities would break.
- **Items that come and go**: `entity.py` adds an entity for each new item from a coordinator listener. Every `get_*` wraps its query in `_seen`, so a failed query (None) leaves `present` as it was. `stale.py` removes entities after `STALE_AFTER_POLLS` successful polls without the item. A failed query, an empty list, and a dataset whose pool is gone or not imported never count. That is only about the removal (`is_removable`): whatever TrueNAS does not list is unavailable at once (`is_missing`), so that it does not show its last state. `app.query` answers an empty list while Docker is not running, on every release. TrueNAS lists a pool that is not imported (its disks are off, or the import failed) in `pool.query`, with the status `OFFLINE` and null sizes, but not its datasets. `async_remove_config_entry_device` is the manual way out. A new section must use `_seen` too.
- **Actions** (start/stop/snapshot/reboot…) are async methods on the entity subclasses in `sensor.py` / `binary_sensor.py` / `update.py` / `switch.py`, and they call `await self._async_call("<method>", [params])` from `TrueNASEntity`, which raises a translated `HomeAssistantError` if the call fails. An action that does not apply to the current state raises `invalid_state_error` (a `ServiceValidationError`). `api.query` returns None on failure and is only for polling; a successful call can return None too, so actions never use it. An action that starts a job returns when the job starts, unless it uses `_async_call_job`, which waits for the job, as the service and scrub actions do: its outcome is only in the job, and a refresh before its end shows the old state. `until_started` is for a job that lasts as long as its work, such as the start of a scrub. TrueNAS keeps jobs in memory and numbers them from 1 at each boot, so to follow one, `_active_jobs` in `coordinator.py` matches its id and its method, and a job that is not there is over. After a restart, `cloudsync.query` still has a task's last job, because TrueNAS stores it, but `replication.query` has none and only keeps how the task ended in `state`, so `get_replication` falls back to that (seen on 25.10.10 and 27.0.1; by its source 25.04 does the same, but stores it only once an hour).
- **Entry data and options**: `entry.data` holds only what is needed to connect (`host`, `api_key`, `verify_ssl`). `entry.options` holds `name` and `access_level`. The name never changes, because entity ids are built from it, and the entry's title is free to differ. Entry version 2 made this move: `async_migrate_entry` does it, and an older release refuses to load a version 2 entry, instead of treating a read-only entry as Administrator.
- **Access level**: `access_level` in the entry options (`admin` or `read_only`; new entries default to `read_only`, entries migrated without one get `admin`, and a missing key means `read_only`) is exposed as `coordinator.read_only`. It changes with the entry's Configure button (`TrueNASOptionsFlow`), which reloads the entry. Actions are registered once in `async_setup` in `__init__.py`, from the `SENSOR_SERVICES` lists of `sensor_types.py` and `binary_sensor_types.py`, so they exist even without entries. They stay registered on read-only entries, and `entity_service_handler` in `entity.py` refuses them with `read_only_action`: that is the integration's only protection there, so never bypass it. It also refuses an action on any entity class but the one in its `SENSOR_SERVICES` entry, because methods share names (`stop` on the uptime sensor shuts TrueNAS down). Entities must keep working on `READONLY_ADMIN`, so a read in `coordinator.py` must not need more than a `*_READ` role (the API docs list each method's roles). A new write action just needs a `SENSOR_SERVICES` entry, with its entity class, and `services.yaml`; a new install-like entity feature must be off when `coordinator.read_only` is set. An entity that cannot work read-only must not exist on a read-only entry, and must be removed from the registry when an entry becomes read-only, as `switch.py` does (`async_remove_switches`).
- **Safety rules** (the README's "Security" section promises them): power and workload controls are actions, not switches. Actions take no free-form input (commands, users, API methods). Do not request fields that can hold secrets, such as a cron job's `command` or the password of a VM's display: `_only` in `coordinator.py` builds the selection of a query. A new switch that controls TrueNAS is disabled by default and has `EntityCategory.CONFIG`.
- **Names and icons**: a description's `name` stays in English and builds the entity id (`_english_name`, never the translated name), and it must not change. `translation_key` gives the name shown, from `entity` in `strings.json` and `translations/*.json`, where a per-item entity uses `{name}` for the item. Icons are in `icons.json`, by `translation_key`.
- **Services**: constants and schemas go in `const.py`, the definitions go in `services.yaml`, and the names and descriptions go in `strings.json` and every file in `translations/`.

- **Quality scale**: `quality_scale.yaml` holds the state of each rule, up to Platinum. Tiers are assigned to integrations in core, so never claim an official one. The README's "Quality scale" section counts the rules and explains the choices, so keep it in step. An announcement proves nothing about a system: discovery only fills in the setup form, and never changes the address of an entry, which would send its key there.

## Change rules

Many people run this integration, and a release reaches all of them through the Marketplace. These rules apply to every change, however small (a README line, a badge, a test), and to everyone: contributors, the maintainer and Claude. `CONTRIBUTING.md` states them for contributors, so keep the two in step.

- **No direct pushes to `master`.** Every change goes through a pull request from a branch. The "Protect master" ruleset on GitHub enforces this for administrators too (see "CI and repository settings").
- **Every change is reviewed before it is merged.** The review is a step of its own, after the change is written:
  1. Read the whole diff again, not only the lines that were meant to change.
  2. Check each statement the change makes: an API method against the API docs, a sentence in the README or the changelog against what was really done.
  3. Run black, flake8, mypy and the tests on the oldest supported and the latest Home Assistant.
  4. Write the outcome on the pull request, with what was checked and what was not.

  The ruleset asks for no approving review, because GitHub does not count an author's approval of their own pull request and the project has one maintainer. The review is due all the same.
- **Never merge on a red check**, even one the change did not cause. Fix it first, in its own pull request.
- **One change per commit**, with a detailed message in English. Pull requests are merged with a merge commit or a rebase, never squashed, so each commit stays in `master`.
- **Delete a branch when it is no longer needed.** GitHub deletes the branch of a pull request when it is merged; delete the local one too. Before deleting any other branch, check that `master` contains it (`git merge-base --is-ancestor <branch> origin/master`). If it does not, ask.
- **Only state what was checked.** "Tried on a real system" needs someone who ran that version on that system. A check against the API docs is called that.
- **A merge to `master` and a release need the maintainer's go-ahead**, each time. Release only from a `master` whose checks are green.

## Adding a feature (typical flow)

1. Check the method in the API docs (see above).
2. Add a `get_<x>` method in `coordinator.py`, add the `ds["<x>"]` section in `__init__`, and add the method with its section to the list in `_async_update_data`.
3. Add descriptions in the right `*_types.py` file, plus an entity class if it needs actions.
4. Update `strings.json` and every file in `translations/`: `tests/test_translations.py` fails if a language lacks a key or a placeholder.
5. If there is new sensitive data, including a free-text field, add its name to `TO_REDACT` in `const.py`, which `diagnostics.py` and the debug logs of `api.py` and `apiparser.py` use, all through `redact_secrets`. Redaction goes by field name and cannot see secrets inside a text, or in the keys of `ds`: a disk's identifier holds its serial, so `redact_secrets` cuts it and `diagnostics.py` lists the disks without their keys.

## Conventions

- Format with **black** (CI runs `black . --check`). Run `black .` before committing.
- Types: CI runs `mypy -p custom_components.truenas_link`, strict, configured in `setup.cfg`. A `type: ignore` needs a comment that says why.
- Lint: CI runs `flake8` with `max-line-length=127`. `setup.cfg` sets 220 for local use.
- Every function and class gets a docstring, and section comments use this banner style:
  ```python
  # ---------------------------
  #   function_name
  # ---------------------------
  ```
- Never block the event loop. The client is asynchronous, so nothing needs an executor. Close connections on every path, because each one keeps tasks running.
- Keep `DEFAULT_DEVICE_NAME = "TrueNAS"` in `const.py`. Entity IDs are built from the entry name (`build_entity_id` in `entity.py`). The setup form does not ask for it: `new_entry_name` in `config_flow.py` gives the first entry the default, so adding it again gets the same entity IDs back, and later entries their hostname. Entries made earlier keep any name they have.
- `manifest.json` has no requirements, and should stay that way: the client uses Home Assistant's aiohttp, which needs no pin. `websockets` is only for the real server in the tests (`Pipfile`, `ci.yml`).
- `manifest.json` keeps `"version": "0.0.0"`. The release workflow (`.github/update_version.py`) sets the real version.
- The Marketplace, which is HACS built into Home Assistant 2026.11 and which reads the same `hacs/default` catalog and `hacs.json`, installs from the `truenas_link.zip` asset that `release.yml` attaches to each published GitHub release (`zip_release` in `hacs.json`). Publish a full GitHub release, not just a tag; mark betas as pre-releases. Tags are `vX.Y.Z` or `vX.Y.ZbN` (the release workflow rejects anything else). Every user-facing change gets an entry under `## [Unreleased]` in `CHANGELOG.md` (Keep a Changelog format); the release notes are that version's section, passed with `gh release create --notes-file`. README.md is the page the Marketplace shows (no `info.md`).
- Keep `hacs.json` `homeassistant` at the oldest core that has every HA API the code uses.
- Minimum HA version: 2026.11.0, Python 3.14. See `hacs.json` (`homeassistant`) and `Pipfile` (dev dependency). Do not lower it, and do not add code for older cores.

## CI and repository settings

- **Workflows** (`.github/workflows/`):
  - `ci.yml`: also every Monday. black, flake8 and the JSON files; Bandit; hassfest; then the imports, the tests and mypy on the oldest supported and the latest Home Assistant.
  - `codeql.yml`: CodeQL for Python and for the workflows.
  - `hacs.yml`: the HACS validation, also once a day.
  - `conflicts.yml`: labels the pull requests that conflict with `master`.
  - `release.yml`: builds `truenas_link.zip` when a release is published.
  - `stale.yml` and `lock.yml`: close and lock inactive issues and pull requests.
  - Dependabot updates the actions once a week (`dependabot.yml`).
- **CI tools are not pinned.** `ci.yml` installs the latest black, flake8, mypy and Bandit, and the latest Home Assistant in one of the two test jobs. A new release of any of them can turn CI red with no change here, as mypy 2.5.0 did. The weekly run shows that within days. Fix the code then; do not pin the tool or silence the check.
- **`conflicts.yml` runs on pushes to `master` only.** GitHub blocks `pull_request_target` by default on public repositories, and a workflow that uses it ends in a startup failure. Do not turn that policy off for a label: the action checks every open pull request on each run.
- **The "Protect master" ruleset** (`gh api repos/anto294/homeassistant-truenas/rulesets`) has an empty bypass list, so it binds administrators. On `master` it:
  - requires a pull request, with its review threads resolved, merged with a merge commit or a rebase;
  - requires the branch to be up to date with `master`;
  - requires these checks: `Lint (black, flake8, JSON)`, `Security (bandit)`, `Hassfest`, `Import and test (HA 2026.11.0)`, `Import and test (HA latest)`, `HACS validation`, `Analyze (python)`, `Analyze (actions)`;
  - refuses force pushes and deleting the branch.

  The checks are matched by job name. When a job is renamed, or the oldest supported Home Assistant changes, the pull request that does it cannot be merged until the ruleset has the new name: it would wait for a check that never runs.
- **Merged branches are deleted automatically** (`delete_branch_on_merge` in the repository settings), so the repository only holds `master` and the branches of open pull requests.
- **`.github/FUNDING.yml`** gives the repository its Sponsor button (Buy Me a Coffee).

## Development commands

```bash
pipenv install --dev            # or: python .github/generate_requirements.py && pip install -r requirements_tests.txt
black .
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics
```

Tests live in `tests/` (pytest, `[tool:pytest]` in `setup.cfg`) and run against an installed Home Assistant: `python -m pytest`. `tests/conftest.py` provides a `FakeWebSocket`, a `connected_api` fixture that runs each call to the end, and `run_in_hass` for a real core, so `TrueNASAPI.query()` and the coordinator run unmodified against canned JSON-RPC responses; build payloads from the real API shapes. A sample must not be kinder than TrueNAS: a field that can be null has to be null somewhere in `sample_data.py`, a field that a release does not have must not be there, and a value has the type that TrueNAS sends. Check them against the models in `api/v*/` of the middleware. Coverage does not show this: it was at 99% while a null memory, a checksum of `true` and three fields that do not exist went unnoticed. CI runs them in the "Import and test" job on the oldest supported and the latest Home Assistant. CI also runs hassfest (`home-assistant/actions/hassfest`) and Bandit. To check changes by hand, copy `custom_components/truenas_link` into the `config/custom_components/` directory of a Home Assistant dev instance that is connected to a real TrueNAS system. Turn on debug logging for `custom_components.truenas_link` to see every query and response.
