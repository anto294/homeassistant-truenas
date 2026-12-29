"""Tests for how polling handles what real systems return."""

from __future__ import annotations

from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest

from custom_components.truenas_link import async_remove_config_entry_device
from custom_components.truenas_link.const import DOMAIN
from custom_components.truenas_link.coordinator import OUTDATED_AFTER_POLLS

from .conftest import async_add_entry
from .sample_data import answers

SYSTEM_UPDATE = "update.truenas_system"
PLEX_UPDATE = "update.truenas_apps_plex"


async def _refresh(hass, coordinator):
    """Poll once."""
    await coordinator.async_refresh()
    await hass.async_block_till_done()


async def _setup(hass, server, version="25.10", **overrides):
    """Add an entry on sample answers."""
    server.results = answers(version)
    entry = await async_add_entry(hass, **overrides)
    return entry, entry.runtime_data


def _job(method, state="RUNNING", percent=0, **fields):
    """Return a job as core.get_jobs does."""
    return {
        "id": 42,
        "method": method,
        "state": state,
        "progress": {"percent": percent, "description": "", "extra": None},
        "error": None,
        **fields,
    }


async def _install(hass, entity_id):
    """Install an update from its entity."""
    await hass.services.async_call(
        "update", "install", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()


def _progress(hass, entity_id):
    """Return whether an update is in progress, and how far it is."""
    attributes = hass.states.get(entity_id).attributes
    return attributes["in_progress"], attributes["update_percentage"]


@pytest.mark.parametrize(
    ("version", "method"), [("25.04", "update.update"), ("27.0", "update.run")]
)
def test_system_update_is_followed_until_its_job_ends(run_in_hass, version, method):
    """The method returns a job, whose progress shows on the entity."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server, version)
        coordinator.ds["system_info"]["update_version"] = "99.0"
        coordinator.ds["system_info"]["update_available"] = True
        server.results[method] = 42
        # Another job holds the lock of updates, such as an automatic download
        server.results["core.get_jobs"] = [_job(method, "WAITING")]

        await _install(hass, SYSTEM_UPDATE)

        # Home Assistant takes 0 for "no progress", so the entity starts from 1
        assert _progress(hass, SYSTEM_UPDATE) == (True, 1)

        server.results["core.get_jobs"] = [_job(method, percent=30)]
        await _refresh(hass, coordinator)

        assert _progress(hass, SYSTEM_UPDATE) == (True, 30)

        server.results["core.get_jobs"] = [_job(method, "SUCCESS", 100)]
        await _refresh(hass, coordinator)

        assert _progress(hass, SYSTEM_UPDATE) == (False, None)

    run_in_hass(scenario)


@pytest.mark.parametrize(
    "jobs",
    [[], [_job("pool.scrub.scrub", percent=3)]],
    ids=["no job", "another job with its id"],
)
def test_system_update_ends_with_the_reboot(run_in_hass, jobs, caplog):
    """The job is gone then, as TrueNAS numbers its jobs from 1 again."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server, "27.0")
        server.results["update.run"] = 42
        server.results["core.get_jobs"] = [_job("update.run", percent=95)]
        await _install(hass, SYSTEM_UPDATE)
        assert _progress(hass, SYSTEM_UPDATE) == (True, 95)

        server.results["system.info"]["version"] = "99.0"
        server.results["core.get_jobs"] = jobs
        await _refresh(hass, coordinator)

        assert hass.states.get(SYSTEM_UPDATE).state == "off"
        assert _progress(hass, SYSTEM_UPDATE) == (False, None)
        assert "did not complete" not in caplog.text

    run_in_hass(scenario)


def test_failed_system_update_says_why_once(run_in_hass, caplog):
    """The action has returned by then, so the log is the only place."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server, "27.0")
        server.results["update.run"] = 42
        server.results["core.get_jobs"] = [_job("update.run")]
        await _install(hass, SYSTEM_UPDATE)

        server.results["core.get_jobs"] = [
            _job("update.run", "FAILED", 40, error="[ENOSPC] no space left")
        ]
        for _ in range(3):
            await _refresh(hass, coordinator)

        assert _progress(hass, SYSTEM_UPDATE) == (False, None)
        assert hass.states.get(SYSTEM_UPDATE).state == "on"
        assert caplog.text.count("[ENOSPC] no space left") == 1

    run_in_hass(scenario)


def test_lost_connection_while_following_a_job_fails_the_poll(run_in_hass):
    """The job stays followed for the next poll."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server)
        coordinator.ds["system_info"]["update_jobid"] = 42
        server.unanswered = {"core.get_jobs"}

        await _refresh(hass, coordinator)

        assert not coordinator.last_update_success
        assert coordinator.ds["system_info"]["update_jobid"] == 42

    run_in_hass(scenario)


def test_app_can_be_upgraded_again(run_in_hass):
    """The first upgrade is over when its job is, and does not block the next."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server, "27.0")
        plex = server.results["app.query"][0]
        server.results["app.upgrade"] = 42
        server.results["core.get_jobs"] = [_job("app.upgrade", percent=20)]

        await _install(hass, PLEX_UPDATE)

        assert _progress(hass, PLEX_UPDATE) == (True, 20)
        # Only the app that is being upgraded
        assert _progress(hass, "update.truenas_apps_custom_app") == (False, None)
        # Home Assistant refuses a second one meanwhile
        with pytest.raises(HomeAssistantError, match="already in progress"):
            await _install(hass, PLEX_UPDATE)

        plex.update(version="1.0.1", latest_version=None, upgrade_available=False)
        server.results["core.get_jobs"] = [_job("app.upgrade", "SUCCESS", 100)]
        await _refresh(hass, coordinator)

        assert hass.states.get(PLEX_UPDATE).state == "off"
        assert _progress(hass, PLEX_UPDATE) == (False, None)

        plex.update(latest_version="1.0.2", upgrade_available=True)
        await _refresh(hass, coordinator)
        server.results["app.upgrade"] = 43
        server.results["core.get_jobs"] = [_job("app.upgrade", percent=5, id=43)]
        await _install(hass, PLEX_UPDATE)

        assert _progress(hass, PLEX_UPDATE) == (True, 5)

    run_in_hass(scenario)


def test_app_that_truenas_stopped_to_upgrade_it(run_in_hass):
    """TrueNAS stops an app before it pulls the new image. It is not up to date yet."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server, "27.0")
        plex = server.results["app.query"][0]
        server.results["app.upgrade"] = 42
        server.results["core.get_jobs"] = [_job("app.upgrade", percent=50)]
        await _install(hass, PLEX_UPDATE)

        plex["state"] = "STOPPED"
        await _refresh(hass, coordinator)

        assert hass.states.get(PLEX_UPDATE).state == "on"
        assert _progress(hass, PLEX_UPDATE) == (True, 50)

        # It failed, and the app is still stopped, so there is nothing to install
        server.results["core.get_jobs"] = [_job("app.upgrade", "FAILED", 50)]
        await _refresh(hass, coordinator)

        assert hass.states.get(PLEX_UPDATE).state == "off"
        assert _progress(hass, PLEX_UPDATE) == (False, None)

    run_in_hass(scenario)


def test_jobs_are_only_read_during_an_update(run_in_hass):
    """Polls stay as light as they were."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server, "27.0")

        await _refresh(hass, coordinator)

        methods = [request["method"] for request in server.sockets[-1].requests]
        assert "app.query" in methods
        assert "core.get_jobs" not in methods

    run_in_hass(scenario)


def test_lost_connection_keeps_following_an_app_upgrade(run_in_hass):
    """A poll that fails says nothing about the job."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server, "27.0")
        server.results["app.upgrade"] = 42
        server.results["core.get_jobs"] = [_job("app.upgrade", percent=20)]
        await _install(hass, PLEX_UPDATE)

        server.unanswered = {"core.get_jobs"}
        await _refresh(hass, coordinator)

        assert not coordinator.last_update_success
        assert coordinator.ds["app"]["plex"]["update_jobid"] == 42

        server.unanswered = set()
        await _refresh(hass, coordinator)

        assert _progress(hass, PLEX_UPDATE) == (True, 20)

    run_in_hass(scenario)


@pytest.mark.parametrize(
    ("status", "available"),
    [
        ({"code": "NORMAL", "error": None, "status": {"new_version": None}}, False),
        ({"code": "ERROR", "error": {"errname": "ENET"}, "status": None}, False),
        (
            {
                "code": "NORMAL",
                "error": None,
                "status": {"new_version": {"version": "99.0"}},
            },
            True,
        ),
    ],
    ids=["up to date", "error", "available"],
)
def test_update_status_on_25_10(run_in_hass, status, available):
    """update.status says it in three ways."""

    async def scenario(hass, server):
        server.results = answers("25.10")
        server.results["update.status"] = status

        entry = await async_add_entry(hass)

        assert entry.runtime_data.ds["system_info"]["update_available"] is available

    run_in_hass(scenario)


@pytest.mark.parametrize(
    ("before", "after"),
    [("25.04", "25.10"), ("25.04", "27.0"), ("25.10", "27.0"), ("27.0", "25.10")],
)
def test_upgrade_in_place_ends_like_a_new_entry(run_in_hass, before, after):
    """Without a reload. What only the old release listed must not disturb the new one."""

    def states(hass):
        return {
            s.entity_id: s.state
            for s in hass.states.async_all()
            if s.state != "unavailable" and "uptime" not in s.entity_id
        }

    async def scenario(hass, server):
        server.results = answers(after)
        entry = await async_add_entry(hass)
        fresh = states(hass)
        await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()

        server.results = answers(before)
        entry = await async_add_entry(hass)
        server.results = answers(after)
        coordinator = entry.runtime_data
        coordinator.last_updatecheck_update = datetime(1970, 1, 1)
        for _ in range(OUTDATED_AFTER_POLLS + 1):
            await coordinator.async_refresh()
            await hass.async_block_till_done()

        assert states(hass) == fresh
        if before == "25.04":
            # A container there, which vm.query does not know
            alpine = hass.states.get("binary_sensor.truenas_vms_alpine")
            assert alpine.state == "unavailable"

    run_in_hass(scenario)


@pytest.mark.parametrize("version", ["25.04", "25.10"])
def test_vm_that_is_gone_keeps_its_last_values(run_in_hass, version):
    """Its memory was converted again at every poll, down to 0 in the diagnostics."""

    async def scenario(hass, server):
        server.results = answers(version)
        coordinator = (await async_add_entry(hass)).runtime_data
        method = "virt.instance.query" if version == "25.04" else "vm.query"
        assert coordinator.ds["vm"]["win11"]["memory"] == 8

        server.results[method] = [
            vm for vm in server.results[method] if vm["name"] != "win11"
        ]
        await coordinator.async_refresh()
        await coordinator.async_refresh()

        assert coordinator.ds["vm"]["win11"]["memory"] == 8

    run_in_hass(scenario)


@pytest.mark.parametrize(
    ("errname", "state"),
    [
        # The update server cannot be reached, which is no news about updates
        ("ENETUNREACH", "on"),
        ("ETIMEDOUT", "on"),
        ("EFAULT", "on"),
        # There is none, or it is installed and waits for a reboot
        ("ENOPKG", "off"),
        ("EREBOOTREQUIRED", "off"),
    ],
)
def test_update_check_that_failed_on_truenas(run_in_hass, errname, state):
    """TrueNAS answers, but says that it could not find out."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        coordinator = (await async_add_entry(hass)).runtime_data
        assert hass.states.get("update.truenas_system").state == "on"

        server.results["update.status"] = {
            "code": "ERROR",
            "error": {"errname": errname, "reason": "reason"},
            "status": None,
        }
        coordinator.last_updatecheck_update = datetime(1970, 1, 1)
        await coordinator.async_refresh()
        await coordinator.async_refresh()

        assert hass.states.get("update.truenas_system").state == state

    run_in_hass(scenario)


@pytest.mark.parametrize("version", ["25.04", "25.10", "27.0"])
@pytest.mark.parametrize("available", [False, True])
def test_failed_update_check_changes_nothing(run_in_hass, version, available):
    """It is no news of an update, and does not take back the one there is."""

    async def scenario(hass, server):
        server.results = answers(version)
        method = "update.check_available" if version == "25.04" else "update.status"
        if not available:
            server.errors[method] = "[EFAULT] broken"
        elif version == "25.04":
            server.results[method] = {"status": "AVAILABLE", "version": "99.0"}
        coordinator = (await async_add_entry(hass)).runtime_data
        assert coordinator.ds["system_info"]["update_available"] is available

        server.errors[method] = "[EFAULT] broken"
        coordinator.last_updatecheck_update = datetime(1970, 1, 1)
        await coordinator.async_refresh()

        assert coordinator.ds["system_info"]["update_available"] is available
        state = hass.states.get("update.truenas_system").state
        assert state == ("on" if available else "off")

    run_in_hass(scenario)


def test_update_check_on_25_04(run_in_hass):
    """update.check_available reports a status and a version."""

    async def scenario(hass, server):
        server.results = answers("25.04")
        server.results["update.check_available"] = {
            "status": "AVAILABLE",
            "version": "25.04.3",
        }

        entry = await async_add_entry(hass)

        info = entry.runtime_data.ds["system_info"]
        assert info["update_available"] is True
        assert info["update_version"] == "25.04.3"

    run_in_hass(scenario)


def test_instance_without_a_memory_limit_on_25_04(run_in_hass):
    """Its memory is null, which is unknown and not an error."""

    async def scenario(hass, server):
        entry, coordinator = await _setup(hass, server, "25.04")

        assert entry.state is ConfigEntryState.LOADED
        assert coordinator.ds["vm"]["alpine"]["memory"] is None
        assert coordinator.ds["vm"]["win11"]["memory"] == 8
        state = hass.states.get("binary_sensor.truenas_vms_alpine")
        assert state.state == "off"
        assert state.attributes["Memory"] is None

    run_in_hass(scenario)


@pytest.mark.parametrize(
    "checksum",
    [
        {"parsed": True, "rawvalue": "on", "value": "ON"},
        # 27.0 parses it as a yes or no, which leaves nothing for an algorithm
        {"parsed": None, "rawvalue": "sha256", "value": "SHA256"},
    ],
    ids=["on", "sha256"],
)
def test_dataset_checksum_is_readable(run_in_hass, checksum):
    """The attribute is what ZFS says."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        server.results["pool.dataset.query"][0]["checksum"] = checksum
        await async_add_entry(hass)

        attributes = hass.states.get("sensor.truenas_datasets_tank").attributes
        assert attributes["Checksum"] == checksum["rawvalue"]

    run_in_hass(scenario)


@pytest.mark.parametrize(("version", "shown"), [("25.04", True), ("27.0", False)])
def test_smart_setting_of_a_disk_only_shows_where_it_exists(
    run_in_hass, version, shown
):
    """25.10 removed it, and "off" would be an answer that TrueNAS did not give."""

    async def scenario(hass, server):
        await _setup(hass, server, version)

        attributes = hass.states.get("sensor.truenas_disks_sda").attributes
        assert attributes.get("Togglesmart") is (True if shown else None)
        assert ("Togglesmart" in attributes) is shown

    run_in_hass(scenario)


@pytest.mark.parametrize(
    ("version", "image"), [("25.04", "Windows 11"), ("27.0", None)]
)
def test_image_of_a_vm_only_shows_where_it_exists(run_in_hass, version, image):
    """Since 25.10 a VM has none, and it always said "unknown"."""

    async def scenario(hass, server):
        await _setup(hass, server, version)

        attributes = hass.states.get("binary_sensor.truenas_vms_win11").attributes
        assert attributes.get("Image") == image
        assert ("Image" in attributes) is (image is not None)

    run_in_hass(scenario)


def test_datasets_come_without_those_below_them(run_in_hass):
    """TrueNAS lists every dataset, and again inside each one above it."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server, "27.0")

        polled = [
            request["params"]
            for request in server.sockets[-1].requests
            if request["method"] == "pool.dataset.query"
        ]
        assert "children" not in polled[0][1]["select"]
        assert len(coordinator.ds["dataset"]) == 3

    run_in_hass(scenario)


def test_version_that_cannot_be_read_counts_as_the_latest(run_in_hass, caplog):
    """The API of current releases is the most likely to be right."""

    async def scenario(hass, server):
        server.results = answers("25.10")
        server.results["system.info"]["version"] = "something new"

        with caplog.at_level(logging.WARNING):
            entry = await async_add_entry(hass)

        assert "unable to parse version" in caplog.text
        assert entry.runtime_data.version_at_least(99, 0)

    run_in_hass(scenario)


@pytest.mark.parametrize(
    ("method", "section", "version"),
    [
        ("vm.query", "vm", "25.10"),
        ("virt.instance.query", "vm", "25.04"),
        ("container.query", "container", "27.0"),
    ],
)
def test_failed_query_keeps_converted_values(run_in_hass, method, section, version):
    """Memory is converted once, and not again from its last value."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server, version)
        before = {uid: dict(item) for uid, item in coordinator.ds[section].items()}
        server.errors[method] = "[EBUSY] busy"

        await _refresh(hass, coordinator)

        assert coordinator.last_update_success
        assert coordinator.ds[section] == before

    run_in_hass(scenario)


def test_failed_alert_and_reboot_queries_keep_their_values(run_in_hass):
    """Single queries failing only keep what they had."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server)
        server.errors["alert.list"] = "[EBUSY] busy"
        server.errors["system.reboot.info"] = "[EBUSY] busy"

        await _refresh(hass, coordinator)

        info = coordinator.ds["system_info"]
        assert info["alerts_active"] == 1
        assert info["reboot_required"] is True

    run_in_hass(scenario)


def test_virtual_machine_does_not_ask_for_cpu_temperature(run_in_hass):
    """A virtual TrueNAS has no such graph, which would fail the whole call."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server)
        server.results["system.info"]["system_manufacturer"] = "QEMU"
        await _refresh(hass, coordinator)
        await _refresh(hass, coordinator)

        last = [
            request["params"]
            for request in server.sockets[-1].requests
            if request["method"] == "reporting.netdata_get_data"
        ][-1]
        assert "cputemp" not in [graph["name"] for graph in last[0]]

    run_in_hass(scenario)


def test_lost_connection_while_querying_graphs_one_by_one(run_in_hass):
    """No graph counts as failed because the connection dropped."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server)
        calls = []
        real_query = coordinator.api.query

        async def query(method, params={}):
            if method != "reporting.netdata_get_data":
                return await real_query(method, params)

            calls.append(params)
            if len(calls) == 1:
                coordinator.api._failed_methods[method] = "x"
                return None

            await coordinator.api.disconnect()
            return None

        coordinator.api.query = query
        await coordinator.get_systemstats()

        assert coordinator._systemstats_errored == []

    run_in_hass(scenario)


def test_stats_with_nothing_left_to_ask_for(run_in_hass):
    """Every graph failed before: no call is made."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server)
        coordinator._systemstats_errored = [
            ("load", None),
            ("cputemp", None),
            ("cpu", None),
            ("arcsize", None),
            ("memory", None),
            ("interface", "eno1"),
        ]
        before = len(server.sockets[-1].requests)

        await coordinator.get_systemstats()

        assert len(server.sockets[-1].requests) == before

    run_in_hass(scenario)


def test_graphs_without_samples_or_a_name(run_in_hass):
    """27.0 may return null aggregations for a window without samples."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server)
        info = coordinator.ds["system_info"]
        free = info["memory-free_value"]
        empty = {"aggregations": None, "legend": []}
        server.results["reporting.netdata_get_data"] = [
            {"legend": []},
            {**empty, "name": "cputemp", "identifier": None},
            {**empty, "name": "memory", "identifier": None},
            {**empty, "name": "interface", "identifier": "eno1"},
            {**empty, "name": "interface", "identifier": "gone"},
            {
                "name": "cputemp",
                "identifier": None,
                "legend": ["cpu0"],
                "aggregations": {"mean": {"cpu0": None}},
            },
        ]

        await _refresh(hass, coordinator)

        assert info["cpu_temperature"] is None
        # Kept, because 0 free would mean 100% used
        assert info["memory-free_value"] == free
        assert coordinator.ds["interface"]["eno1"]["rx"] is None
        assert coordinator.ds["interface"]["eno1"]["tx"] is None

    run_in_hass(scenario)


def test_graph_values(run_in_hass):
    """The sample answer ends up in the sensors, in the units they declare."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server)
        await _refresh(hass, coordinator)

        info = coordinator.ds["system_info"]
        assert info["load_shortterm"] == 2.5
        assert info["cpu_usage"] == 2.5
        assert info["cpu_temperature"] == 2.5
        assert info["cache_size-arc_value"] == 2.5
        assert coordinator.ds["interface"]["eno1"]["rx"] == round(2.5 * 0.12207, 2)

    run_in_hass(scenario)


def test_going_read_only_removes_switches_and_their_device(run_in_hass):
    """Nothing is left of the cron jobs, not even a disabled entity."""

    async def scenario(hass, server):
        entry, _ = await _setup(hass, server)
        registry = er.async_get(hass)
        switch = registry.async_get("switch.truenas_cron_jobs_nightly_check")
        device_id = switch.device_id
        assert device_id

        flow = await hass.config_entries.options.async_init(entry.entry_id)
        await hass.config_entries.options.async_configure(
            flow["flow_id"], {"access_level": "read_only"}
        )
        await hass.async_block_till_done()

        assert registry.async_get("switch.truenas_cron_jobs_nightly_check") is None
        assert dr.async_get(hass).async_get(device_id) is None

    run_in_hass(scenario)


def test_enabled_cron_switch_shows_and_changes_the_job(run_in_hass):
    """Once the user enables the entity, it works."""

    async def scenario(hass, server):
        entry, _ = await _setup(hass, server)
        entity_id = "switch.truenas_cron_jobs_nightly_check"
        er.async_get(hass).async_update_entity(entity_id, disabled_by=None)
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()

        assert hass.states.get(entity_id).state == "on"

        await hass.services.async_call(
            "switch", "turn_off", {"entity_id": entity_id}, blocking=True
        )

        sent = [
            request["params"]
            for socket in server.sockets
            for request in socket.requests
            if request["method"] == "cronjob.update"
        ]
        assert sent == [[1, {"enabled": False}]]

    run_in_hass(scenario)


def test_device_with_an_entity_that_is_not_an_item_is_kept(run_in_hass):
    """An entity from before, of unknown form, is not ours to remove."""

    async def scenario(hass, server):
        entry, coordinator = await _setup(hass, server)
        registry = er.async_get(hass)
        vm = registry.async_get("binary_sensor.truenas_vms_win11")
        device = dr.async_get(hass).async_get(vm.device_id)
        # With the VM there, that alone would keep the device
        server.results["vm.query"] = []
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert await async_remove_config_entry_device(hass, entry, device)

        registry.async_get_or_create(
            "sensor",
            DOMAIN,
            "not-a-known-form",
            config_entry=entry,
            device_id=vm.device_id,
        )

        assert not await async_remove_config_entry_device(hass, entry, device)

    run_in_hass(scenario)


def test_action_error_keeps_the_entity_working(run_in_hass):
    """A refusal is reported, and leaves the connection for the next poll."""

    async def scenario(hass, server):
        _, coordinator = await _setup(hass, server)
        server.errors["system.reboot"] = "[EPERM] not allowed"

        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                DOMAIN,
                "system_reboot",
                {"entity_id": "sensor.truenas_system_uptime"},
                blocking=True,
            )

        assert coordinator.connected()

    run_in_hass(scenario)
