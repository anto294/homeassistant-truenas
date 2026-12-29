"""Tests that one part of TrueNAS answering oddly leaves the others working."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
import pytest

from .conftest import async_add_entry
from .sample_data import answers

VM = "binary_sensor.truenas_vms_win11"
OTHER_VM = "binary_sensor.truenas_vms_debian"
APP = "binary_sensor.truenas_apps_plex"
MESSAGE = "sent something unexpected for vm"
# Where an item that is a text would only be skipped
ODD_ANSWERS = {
    "system.reboot.info": {"reboot_required_reasons": ["odd"]},
    "reporting.netdata_get_data": [
        {"name": "cpu", "aggregations": {"mean": {"cpu": "odd"}}}
    ],
}


async def _poll(hass, coordinator, times=1):
    """Run some polls."""
    for _ in range(times):
        await coordinator.async_refresh()
        await hass.async_block_till_done()


def _odd_vm(server):
    """Give the first VM a memory that no release has, and stop the app."""
    server.results["vm.query"][0]["memory"] = None
    server.results["vm.query"][1]["status"]["state"] = "RUNNING"
    server.results["app.query"][0]["state"] = "STOPPED"


def test_other_sections_go_on(run_in_hass, caplog):
    """The VMs keep what they had, all of them, and it is logged once."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        coordinator = (await async_add_entry(hass)).runtime_data
        coordinator.stale_after_polls = 2
        good = answers("27.0")["vm.query"]

        _odd_vm(server)
        await _poll(hass, coordinator, 4)

        assert coordinator.last_update_success
        assert hass.states.get(APP).state == "off"
        assert hass.states.get(VM).state == "on"
        # It runs by now, but half of an answer is not used
        assert hass.states.get(OTHER_VM).state == "off"
        assert coordinator.ds["vm"]["win11"]["memory"] == 8.0
        assert caplog.text.count(MESSAGE) == 1
        assert "TypeError" in caplog.text

        server.results["vm.query"] = good
        with caplog.at_level(logging.INFO):
            await _poll(hass, coordinator)

        assert "vm works again" in caplog.text

        # A later surprise is news again
        _odd_vm(server)
        await _poll(hass, coordinator)

        assert caplog.text.count(MESSAGE) == 2

    run_in_hass(scenario, may_fail=True)


def test_setup_works_without_the_odd_section(run_in_hass):
    """Its entities come with the first answer that can be used."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        good = answers("27.0")["vm.query"]
        _odd_vm(server)

        entry = await async_add_entry(hass)

        assert entry.state is ConfigEntryState.LOADED
        assert hass.states.get(APP).state == "off"
        assert hass.states.get(VM) is None

        server.results["vm.query"] = good
        await _poll(hass, entry.runtime_data)

        assert hass.states.get(VM).state == "on"

    run_in_hass(scenario, may_fail=True)


def test_odd_section_never_removes_its_entities(run_in_hass):
    """After a restart they are only in the registry, which looks like deleted VMs."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        entry = await async_add_entry(hass)
        _odd_vm(server)

        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        entry.runtime_data.stale_after_polls = 2
        await _poll(hass, entry.runtime_data, 4)

        assert er.async_get(hass).async_get(VM) is not None

    run_in_hass(scenario, may_fail=True)


@pytest.mark.parametrize(
    ("method", "entity_id"),
    [
        ("interface.query", "sensor.truenas_system_eno1_rx"),
        ("reporting.netdata_get_data", "sensor.truenas_system_cpu_usage"),
        ("alert.list", "sensor.truenas_system_alerts"),
        ("system.reboot.info", "binary_sensor.truenas_system_reboot_required"),
        ("service.query", "binary_sensor.truenas_services_cifs"),
        ("disk.query", "sensor.truenas_disks_sda"),
        ("pool.query", "binary_sensor.truenas_system_tank_healthy"),
        ("pool.snapshottask.query", "sensor.truenas_snapshot_tasks_tank_media_files"),
    ],
)
def test_every_part_fails_alone(run_in_hass, method, entity_id):
    """Something odd breaks each of them, and nothing else."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        coordinator = (await async_add_entry(hass)).runtime_data
        before = hass.states.get(entity_id).state
        server.results[method] = ODD_ANSWERS.get(method, ["odd"])
        server.results["app.query"][0]["state"] = "STOPPED"

        await _poll(hass, coordinator)

        assert len(coordinator._failed_parts) == 1
        assert coordinator.last_update_success
        assert hass.states.get(entity_id).state == before
        assert hass.states.get(APP).state == "off"

    run_in_hass(scenario, may_fail=True)


def test_system_information_is_not_optional(run_in_hass):
    """It has the version, which decides how to ask for the rest."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        coordinator = (await async_add_entry(hass)).runtime_data
        server.results["system.info"]["uptime_seconds"] = "long"

        await _poll(hass, coordinator)

        assert not coordinator.last_update_success
        assert hass.states.get(APP).state == "unavailable"

    run_in_hass(scenario, may_fail=True)


def test_other_tests_notice_an_odd_section(run_in_hass):
    """Otherwise a mistake in a part of the poll would go unseen here."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        _odd_vm(server)
        await async_add_entry(hass)

    with pytest.raises(AssertionError, match="unexpected for vm.*TypeError"):
        run_in_hass(scenario)
