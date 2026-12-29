"""Tests that values TrueNAS stopped giving do not pass for current ones for ever."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.truenas_link.const import UPDATE_INTERVAL
from custom_components.truenas_link.coordinator import OUTDATED_AFTER_POLLS

from .conftest import async_add_entry
from .sample_data import answers

SWITCH = "switch.truenas_cron_jobs_nightly_check"
PARTS_OF_POOL = ("scan", "last_scrub", "errors")

# What each query is the source of
ENTITIES_OF = {
    "system.info": {"sensor.truenas_system_uptime", "update.truenas_system"},
    "reporting.netdata_get_data": {
        "sensor.truenas_system_temperature",
        "sensor.truenas_system_cpu_usage",
        "sensor.truenas_system_cpu_load_shortterm",
        "sensor.truenas_system_memory_usage",
        "sensor.truenas_system_eno1_rx",
        "sensor.truenas_system_eno1_tx",
    },
    "alert.list": {
        "sensor.truenas_system_alerts",
        "binary_sensor.truenas_system_critical_alerts",
    },
    "system.reboot.info": {"binary_sensor.truenas_system_reboot_required"},
    "interface.query": {
        "sensor.truenas_system_eno1_rx",
        "sensor.truenas_system_eno1_tx",
    },
    "service.query": {
        "binary_sensor.truenas_services_cifs",
        "binary_sensor.truenas_services_ssh",
    },
    "disk.query": {"sensor.truenas_disks_sda", "sensor.truenas_disks_nvme0n1"},
    "disk.temperatures": {"sensor.truenas_disks_sda", "sensor.truenas_disks_nvme0n1"},
    "pool.dataset.query": {
        "sensor.truenas_datasets_tank",
        "sensor.truenas_datasets_tank_media_files",
        "sensor.truenas_datasets_tank_ix_apps",
        "sensor.truenas_system_tank_free",
    },
    "pool.query": {
        "binary_sensor.truenas_system_tank_healthy",
        "sensor.truenas_system_tank_free",
        *(f"sensor.truenas_system_tank_{part}" for part in PARTS_OF_POOL),
    },
    "boot.get_state": {
        "binary_sensor.truenas_system_boot_pool_healthy",
        "sensor.truenas_system_boot_pool_free",
        *(f"sensor.truenas_system_boot_pool_{part}" for part in PARTS_OF_POOL),
    },
    "vm.query": {
        "binary_sensor.truenas_vms_win11",
        "binary_sensor.truenas_vms_debian",
    },
    "container.query": {
        "binary_sensor.truenas_containers_web",
        "binary_sensor.truenas_containers_db",
    },
    "cloudsync.query": {
        "sensor.truenas_cloudsync_offsite_backup",
        "sensor.truenas_cloudsync_never_run",
    },
    "replication.query": {"sensor.truenas_replication_tank_to_backup"},
    "pool.snapshottask.query": {"sensor.truenas_snapshot_tasks_tank_media_files"},
    "app.query": {
        "binary_sensor.truenas_apps_plex",
        "binary_sensor.truenas_apps_custom_app",
        "update.truenas_apps_plex",
        "update.truenas_apps_custom_app",
    },
    "cronjob.query": {SWITCH},
}
# These are not part of every poll
OTHER_METHODS = {"auth.login_with_api_key", "system.global.id", "update.status"}


async def _setup(hass, server):
    """Add an Administrator entry with a cron job switch, and return it."""
    server.results = answers("27.0")
    entry = await async_add_entry(hass)
    er.async_get(hass).async_update_entity(SWITCH, disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _poll(hass, entry, times=1):
    """Poll a number of times, always over a connection that works."""
    for _ in range(times):
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert entry.runtime_data.last_update_success


def _unavailable(hass):
    """Return the entities that are unavailable."""
    return {s.entity_id for s in hass.states.async_all() if s.state == "unavailable"}


@pytest.mark.parametrize("method", ENTITIES_OF)
def test_query_that_goes_on_failing(run_in_hass, method):
    """Its entities, and no others, become unavailable after a while."""

    async def scenario(hass, server):
        entry = await _setup(hass, server)
        before = {s.entity_id: s.state for s in hass.states.async_all()}
        assert not _unavailable(hass)

        server.errors[method] = "[EFAULT] broken"
        await _poll(hass, entry, OUTDATED_AFTER_POLLS - 1)
        # One failure, or a few, only mean that TrueNAS is busy
        assert {s.entity_id: s.state for s in hass.states.async_all()} == before

        await _poll(hass, entry)
        assert _unavailable(hass) == ENTITIES_OF[method]

        # A single answer is enough to be back, and to start over
        server.errors.clear()
        await _poll(hass, entry)
        assert not _unavailable(hass)

        server.errors[method] = "[EFAULT] broken"
        await _poll(hass, entry, OUTDATED_AFTER_POLLS - 1)
        assert not _unavailable(hass)

    run_in_hass(scenario)


def test_every_query_of_a_poll_is_looked_at_here(run_in_hass):
    """A new query must not bring values that can get old unnoticed."""

    async def scenario(hass, server):
        await _setup(hass, server)

        sent = {r["method"] for socket in server.sockets for r in socket.requests}

        assert sent == {*ENTITIES_OF, *OTHER_METHODS}
        # And every entity depends on one of them
        assert {s.entity_id for s in hass.states.async_all()} == set().union(
            *ENTITIES_OF.values()
        )

    run_in_hass(scenario)


def test_key_that_loses_its_role(run_in_hass):
    """TrueNAS then refuses everything, over a connection that still works."""

    async def scenario(hass, server):
        entry = await _setup(hass, server)
        for method in ENTITIES_OF:
            server.errors[method] = "Not authorized"

        await _poll(hass, entry, OUTDATED_AFTER_POLLS)

        assert _unavailable(hass) == {s.entity_id for s in hass.states.async_all()}

    run_in_hass(scenario)


def test_time_until_then_is_about_five_minutes():
    """As the README says."""
    assert OUTDATED_AFTER_POLLS * UPDATE_INTERVAL == 300


def test_answer_that_cannot_be_used_counts_as_none(run_in_hass):
    """As when a release of TrueNAS answers in a way that no other did."""

    async def scenario(hass, server):
        entry = await _setup(hass, server)
        # The list of VMs itself is fine, and noted, before one of them is not
        server.results["vm.query"][1]["memory"] = None

        with patch(
            "custom_components.truenas_link.coordinator.topology_errors",
            side_effect=TypeError("unexpected"),
        ):
            await _poll(hass, entry, OUTDATED_AFTER_POLLS)

        assert _unavailable(hass) == set().union(
            ENTITIES_OF["pool.query"],
            ENTITIES_OF["boot.get_state"],
            ENTITIES_OF["vm.query"],
        )

    run_in_hass(scenario, may_fail=True)


def test_polls_without_a_connection_do_not_count(run_in_hass):
    """Everything is unavailable then, and is back at the first poll that works."""

    async def scenario(hass, server):
        entry = await _setup(hass, server)
        coordinator = entry.runtime_data
        server.unanswered.add("alert.list")
        for _ in range(OUTDATED_AFTER_POLLS + 1):
            await coordinator.async_refresh()
        assert not coordinator.last_update_success

        server.unanswered.clear()
        await _poll(hass, entry)

        assert not _unavailable(hass)

    run_in_hass(scenario)
