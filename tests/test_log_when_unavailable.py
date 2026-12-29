"""Tests that a lost connection is logged once, and again when it is back."""

from __future__ import annotations

import asyncio
import logging
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.helpers.event import async_track_state_change_event
import pytest

from custom_components.truenas_link import coordinator as coordinator_module
from custom_components.truenas_link.const import (
    DOMAIN,
    LOGIN_INTERVAL,
    UPDATE_INTERVAL,
)

from .conftest import async_add_entry
from .sample_data import answers

LOGGERS = "custom_components.truenas_link"


def _messages(caplog):
    """Return what the integration logged, by level, without the debug messages."""
    return [
        (record.levelno, record.getMessage())
        for record in caplog.records
        if record.name.startswith(LOGGERS) and record.levelno >= logging.INFO
    ]


async def _polls(hass, coordinator, count):
    """Update the data a number of times."""
    for _ in range(count):
        await coordinator.async_refresh()
        await hass.async_block_till_done()


COORDINATOR_DOWN = (
    logging.ERROR,
    "Error fetching TrueNAS data: "
    "Could not get data from TrueNAS nas: the connection failed",
)
COORDINATOR_BACK = (logging.INFO, "Fetching TrueNAS data recovered")


def test_unreachable_truenas_is_logged_once_and_when_it_is_back(run_in_hass, caplog):
    """One message when it goes away, and one when it is back, whatever is between."""

    async def scenario(hass, _server):
        entry = await async_add_entry(hass)
        coordinator = entry.runtime_data

        async def refused(*_args, **_kwargs):
            raise ConnectionRefusedError("Connection refused")

        with caplog.at_level(logging.INFO, logger=LOGGERS):
            caplog.clear()
            await coordinator.api.disconnect()
            with patch("aiohttp.ClientSession.ws_connect", refused):
                await _polls(hass, coordinator, 4)

            assert _messages(caplog) == [COORDINATOR_DOWN]
            caplog.clear()

            await _polls(hass, coordinator, 2)

        assert _messages(caplog) == [COORDINATOR_BACK]

    run_in_hass(scenario)


def test_query_without_an_answer_is_logged_once_and_when_it_works(run_in_hass, caplog):
    """The connection opens on every poll, and the same query hangs every time."""

    async def scenario(hass, server):
        entry = await async_add_entry(hass)
        coordinator = entry.runtime_data

        with caplog.at_level(logging.INFO, logger=LOGGERS):
            caplog.clear()
            server.unanswered = {"pool.query"}
            await _polls(hass, coordinator, 3)

            assert _messages(caplog) == [COORDINATOR_DOWN]
            assert not coordinator.last_update_success
            caplog.clear()

            server.unanswered = set()
            await _polls(hass, coordinator, 2)

        assert _messages(caplog) == [COORDINATOR_BACK]

    run_in_hass(scenario)


def test_connection_closed_between_two_polls_goes_unnoticed(run_in_hass, caplog):
    """TrueNAS answers on a new one, so nothing was unavailable, and nothing is logged."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        entry = await async_add_entry(hass)
        coordinator = entry.runtime_data
        states = []
        entity_id = "binary_sensor.truenas_system_tank_healthy"
        async_track_state_change_event(
            hass, entity_id, lambda event: states.append(event.data["new_state"].state)
        )

        with caplog.at_level(logging.INFO, logger=LOGGERS):
            caplog.clear()
            connections = len(server.sockets)
            server.sockets[-1].closed = True
            await _polls(hass, coordinator, 2)

        assert coordinator.last_update_success
        assert len(server.sockets) == connections + 1
        assert states == []
        assert _messages(caplog) == []

    run_in_hass(scenario)


def test_failed_login_is_logged_once_and_when_it_is_back(run_in_hass, caplog):
    """A login that gets no answer is not a wrong key, and fails like the rest."""

    async def scenario(hass, server):
        entry = await async_add_entry(hass)
        coordinator = entry.runtime_data

        with caplog.at_level(logging.INFO, logger=LOGGERS):
            caplog.clear()
            await coordinator.api.disconnect()
            server.unanswered = {"auth.login_with_api_key"}
            await _polls(hass, coordinator, 3)

            assert _messages(caplog) == [COORDINATOR_DOWN]
            caplog.clear()

            server.unanswered = set()
            await _polls(hass, coordinator, 2)

        assert _messages(caplog) == [COORDINATOR_BACK]

    run_in_hass(scenario)


def test_the_cause_stays_in_the_debug_log(run_in_hass, caplog):
    """Nothing about why it failed is lost, for those who turn on debug logging."""

    async def scenario(hass, server):
        entry = await async_add_entry(hass)
        coordinator = entry.runtime_data

        async def refused(*_args, **_kwargs):
            raise ConnectionRefusedError("the refused cause")

        with caplog.at_level(logging.DEBUG, logger=LOGGERS):
            caplog.clear()
            await coordinator.api.disconnect()
            with patch("aiohttp.ClientSession.ws_connect", refused):
                await _polls(hass, coordinator, 1)

            assert "failed to connect (the refused cause)" in caplog.text
            caplog.clear()

            server.unanswered = {"pool.query"}
            await _polls(hass, coordinator, 1)

        assert 'unable to fetch data "pool.query"' in caplog.text

    run_in_hass(scenario)


def test_form_with_a_connection_error_logs_nothing_above_debug(run_in_hass, caplog):
    """The form already shows the error, and the user may be typing a host."""

    async def scenario(hass, _server):
        flow = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )

        with caplog.at_level(logging.INFO, logger=LOGGERS):
            caplog.clear()
            result = await hass.config_entries.flow.async_configure(
                flow["flow_id"],
                {
                    "host": "nas",
                    "api_key": "wrong",
                    "access_level": "admin",
                    "verify_ssl": False,
                },
            )

        assert result["errors"] == {"api_key": "invalid_key"}
        assert _messages(caplog) == []

    run_in_hass(scenario)


def test_disk_that_reloads_the_entry_during_a_poll_logs_no_failure(run_in_hass, caplog):
    """The reload closes the connection that the rest of the poll was using."""

    async def scenario(hass, server):
        server.results = answers("25.10")
        entry = await async_add_entry(hass)
        coordinator = entry.runtime_data
        server.results["disk.query"][0]["identifier"] = "{uuid}new"

        with caplog.at_level(logging.INFO, logger=LOGGERS):
            await _polls(hass, coordinator, 1)

        assert entry.runtime_data is not coordinator
        assert _messages(caplog) == []

    run_in_hass(scenario)


@pytest.mark.parametrize("was_up", [True, False], ids=["up", "down"])
def test_reload_during_a_poll_logs_nothing(run_in_hass, caplog, was_up):
    """Neither a failure, nor that TrueNAS is back if it was away."""

    async def scenario(hass, _server):
        entry = await async_add_entry(hass)
        coordinator = entry.runtime_data
        coordinator.last_update_success = was_up
        reached, go_on = asyncio.Event(), asyncio.Event()

        async def slow_part():
            reached.set()
            await go_on.wait()

        with (
            patch.object(coordinator, "get_alerts", slow_part),
            caplog.at_level(logging.INFO, logger=LOGGERS),
        ):
            poll = hass.async_create_task(coordinator.async_refresh())
            await reached.wait()
            await hass.config_entries.async_reload(entry.entry_id)
            go_on.set()
            await poll
            await hass.async_block_till_done()

        assert _messages(caplog) == []
        assert coordinator.data is coordinator.ds
        assert entry.runtime_data.last_update_success

    run_in_hass(scenario)


def test_method_that_truenas_refuses_is_still_logged_once(run_in_hass, caplog):
    """This is not about the connection, and nothing else reports it."""

    async def scenario(hass, server):
        entry = await async_add_entry(hass)
        coordinator = entry.runtime_data

        with caplog.at_level(logging.INFO, logger=LOGGERS):
            caplog.clear()
            server.errors["alert.list"] = "[EPERM] not allowed"
            await _polls(hass, coordinator, 3)

        assert [
            level for level, message in _messages(caplog) if "alert.list" in message
        ] == [logging.ERROR]

    run_in_hass(scenario)


def test_revoked_key_is_noticed_at_the_next_login(run_in_hass):
    """TrueNAS keeps an open connection going, so polls alone do not tell."""

    async def scenario(hass, server):
        entry = await async_add_entry(hass)
        coordinator = entry.runtime_data
        server.valid_keys = set()

        await coordinator.async_refresh()
        assert coordinator.last_update_success

        coordinator.last_login -= LOGIN_INTERVAL
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        assert not coordinator.last_update_success
        flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        assert [flow["context"]["source"] for flow in flows] == ["reauth"]
        assert server.open_sockets == 0

    run_in_hass(scenario)


def test_new_login_leaves_a_single_connection(run_in_hass):
    """A login replaces the connection, and only once per interval."""

    async def scenario(hass, server):
        entry = await async_add_entry(hass)
        coordinator = entry.runtime_data
        sockets = len(server.sockets)

        await coordinator.async_refresh()
        assert len(server.sockets) == sockets

        coordinator.last_login -= LOGIN_INTERVAL
        await coordinator.async_refresh()
        await coordinator.async_refresh()

        assert coordinator.last_update_success
        assert len(server.sockets) == sockets + 1
        assert server.open_sockets == 1

    run_in_hass(scenario)


@pytest.mark.parametrize("late", [-0.5, 0, 0.5], ids=["early", "on time", "late"])
def test_new_login_never_waits_past_the_interval(run_in_hass, late):
    """Polls rarely land exactly on the interval, so waiting for it could add a minute."""

    async def scenario(hass, server):
        entry = await async_add_entry(hass)
        coordinator = entry.runtime_data
        coordinator.last_login = 1000.0
        sockets = len(server.sockets)
        elapsed = 0.0

        while len(server.sockets) == sockets:
            elapsed += UPDATE_INTERVAL
            with patch.object(
                coordinator_module, "monotonic", return_value=1000.0 + elapsed + late
            ):
                await coordinator.async_refresh()

        assert LOGIN_INTERVAL - 2 * UPDATE_INTERVAL < elapsed + late <= LOGIN_INTERVAL

    run_in_hass(scenario)
