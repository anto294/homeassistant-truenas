"""Tests for the scrub actions on the pool scan sensor."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import pytest

from custom_components.truenas_link import entity
from custom_components.truenas_link.sensor import TrueNASPoolScanSensor


def _job(state="SUCCESS", progress="", error=None):
    """Return a scrub's job. Its result is always null."""
    return {
        "state": state,
        "result": None,
        "error": error,
        "progress": {"percent": 0, "description": progress, "extra": None},
    }


# What a job that starts a scrub reports on 27.0. Before that it says "Scrubbing".
STARTED = _job("RUNNING", "Scrub in progress")


def _sensor(status="idle", name="tank", version=(25, 10), jobs=()):
    """Return a scan sensor with just what the actions read.

    jobs is what TrueNAS says about the job each time it is asked, the last one again
    and again.
    """
    answers = list(jobs or [STARTED if status != "scrubbing" else _job()])

    async def call(method, _params):
        if method != "core.get_jobs":
            return 42

        return [answers.pop(0) if len(answers) > 1 else answers[0]]

    sensor = TrueNASPoolScanSensor.__new__(TrueNASPoolScanSensor)
    sensor._data = {"name": name, "scan_status": status}
    sensor.coordinator = SimpleNamespace(
        api=SimpleNamespace(call=AsyncMock(side_effect=call)),
        version_at_least=lambda major, minor=0: version >= (major, minor),
        async_refresh=AsyncMock(),
    )

    return sensor


@pytest.mark.parametrize(
    ("status", "method", "legacy", "current"),
    [
        ("idle", "start", "START", "START"),
        ("paused", "start", "START", "START"),
        ("scrubbing", "pause", "PAUSE", "PAUSE"),
        ("scrubbing", "stop", "STOP", "CANCEL"),
        ("paused", "stop", "STOP", "CANCEL"),
    ],
)
@pytest.mark.parametrize("version", [(25, 4), (25, 10), (27, 0)])
def test_action_uses_the_method_of_the_running_version(
    status, method, legacy, current, version
):
    """pool.scrub.scrub until 25.10, zpool.scrub.run from 27.0."""
    jobs = [STARTED if method == "start" else _job()]
    sensor = _sensor(status, version=version, jobs=jobs)

    asyncio.run(getattr(sensor, method)())

    if version >= (27, 0):
        expected = (
            "zpool.scrub.run",
            [{"pool_name": "tank", "action": current, "threshold": 0}],
        )
    else:
        expected = ("pool.scrub.scrub", ["tank", legacy])
    assert sensor.coordinator.api.call.await_args_list[0].args == expected
    sensor.coordinator.async_refresh.assert_awaited_once()


@pytest.mark.parametrize(
    ("status", "method", "jobs"),
    [
        ("scrubbing", "pause", [_job("WAITING"), _job("RUNNING"), _job()]),
        ("scrubbing", "stop", [_job("RUNNING"), _job("RUNNING"), _job()]),
        # Its job goes on until the scrub ends, which can take days
        ("idle", "start", [_job("WAITING"), _job("RUNNING"), STARTED]),
        # A scrub of a small pool is over before the first look
        ("idle", "start", [_job(progress="Scrub finished")]),
    ],
)
def test_state_is_read_once_truenas_did_it(monkeypatch, status, method, jobs):
    """TrueNAS answers before it acts, so the state read then would be the old one."""
    monkeypatch.setattr(entity, "JOB_LOOK_INTERVAL", 0)
    sensor = _sensor(status, jobs=jobs)
    looks = []
    sensor.coordinator.async_refresh.side_effect = lambda: looks.append(
        sensor.coordinator.api.call.await_count - 1
    )

    asyncio.run(getattr(sensor, method)())

    assert looks == [len(jobs)]


@pytest.mark.parametrize(
    ("status", "method", "job", "key"),
    [
        # Paused on TrueNAS itself since the last poll
        ("scrubbing", "pause", _job("FAILED", error="scrub is paused"), "rejected"),
        ("scrubbing", "stop", _job("ABORTED"), "failed"),
        ("idle", "start", _job("FAILED", error="Too many scrubs"), "rejected"),
        # 27.0 only makes an alert of what kept a scrub from starting
        ("idle", "start", _job(), "failed"),
    ],
)
def test_action_that_truenas_could_not_do(status, method, job, key):
    """It fails here too, with the reason if there is one."""
    sensor = _sensor(status, jobs=[job])

    with pytest.raises(HomeAssistantError) as err:
        asyncio.run(getattr(sensor, method)())

    assert err.value.translation_key == f"action_{key}"
    if job["error"]:
        assert err.value.translation_placeholders["reason"] == job["error"]


@pytest.mark.parametrize(
    ("status", "method"),
    [
        ("scrubbing", "start"),
        ("idle", "pause"),
        ("paused", "pause"),
        ("idle", "stop"),
        # A resilver must stay out of reach of every action
        ("resilvering", "start"),
        ("resilvering", "pause"),
        ("resilvering", "stop"),
    ],
)
def test_action_is_refused_in_the_wrong_state(status, method):
    """Nothing is sent to TrueNAS if the action does not apply."""
    sensor = _sensor(status)

    with pytest.raises(ServiceValidationError) as err:
        asyncio.run(getattr(sensor, method)())

    assert err.value.translation_key == "invalid_state"
    sensor.coordinator.api.call.assert_not_called()


@pytest.mark.parametrize("name", ["boot-pool", "freenas-boot"])
def test_boot_pool_is_refused(name):
    """The boot pool has no scrub actions."""
    sensor = _sensor(name=name)

    with pytest.raises(ServiceValidationError) as err:
        asyncio.run(sensor.start())

    assert err.value.translation_key == "scrub_boot_pool"
    sensor.coordinator.api.call.assert_not_called()
