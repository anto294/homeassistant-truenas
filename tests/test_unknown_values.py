"""Tests that a value TrueNAS does not report is unknown, and not a false 0."""

from __future__ import annotations

from datetime import UTC, datetime

from homeassistant.const import STATE_UNKNOWN

from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.truenas_link.coordinator import OUTDATED_AFTER_POLLS

from .conftest import async_add_entry
from .sample_data import answers

CPU_TEMPERATURE = "sensor.truenas_system_temperature"
CPU_USAGE = "sensor.truenas_system_cpu_usage"
LOAD = "sensor.truenas_system_cpu_load_shortterm"
ARC = "sensor.truenas_system_arc_size"
MEMORY = "sensor.truenas_system_memory_usage"
RX = "sensor.truenas_system_eno1_rx"
UPTIME = "sensor.truenas_system_uptime"
DISK = "sensor.truenas_disks_sda"
OTHER_DISK = "sensor.truenas_disks_nvme0n1"
POOL_FREE = "sensor.truenas_system_tank_free"
GRAPHS = "reporting.netdata_get_data"
FROM_GRAPHS = (CPU_TEMPERATURE, CPU_USAGE, LOAD, ARC, MEMORY, RX)


def _without_samples(server):
    """Make every graph answer without samples, as 27.0 can."""
    server.results[GRAPHS] = [
        {**graph, "aggregations": None} for graph in server.results[GRAPHS]
    ]


def _with_mean(server, value):
    """Make every graph report the same value."""
    server.results[GRAPHS] = [
        {
            **graph,
            "data": [[second, *[value] * len(rest)] for second, *rest in graph["data"]],
            "aggregations": {
                "mean": {entry: value for entry in graph["legend"] if entry != "time"},
            },
        }
        for graph in server.results[GRAPHS]
    ]


def _state(hass, entity_id):
    """Return the state of an entity, which must exist."""
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state.state


async def _refresh(hass, entry):
    """Poll once."""
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def _add_entry(hass, **overrides):
    """Add an entry, with ARC size enabled as these tests look at it."""
    entry = await async_add_entry(hass, **overrides)
    er.async_get(hass).async_update_entity(ARC, disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def test_graphs_without_samples_at_first_still_create_the_sensors(run_in_hass):
    """The sensors exist from the start, with the same ids, and are unknown."""

    async def scenario(hass, server):
        server.results = answers("25.10")
        _without_samples(server)

        await _add_entry(hass)

        for entity_id in FROM_GRAPHS:
            assert _state(hass, entity_id) == STATE_UNKNOWN, entity_id

    run_in_hass(scenario)


def test_graphs_that_lose_their_samples_become_unknown(run_in_hass):
    """Except memory, because a moment without samples says nothing about it."""

    async def scenario(hass, server):
        server.results = answers("25.10")
        entry = await _add_entry(hass)
        assert _state(hass, CPU_USAGE) == "2.5"
        memory = _state(hass, MEMORY)

        _without_samples(server)
        await _refresh(hass, entry)

        for entity_id in (CPU_TEMPERATURE, CPU_USAGE, LOAD, ARC, RX):
            assert _state(hass, entity_id) == STATE_UNKNOWN, entity_id
        assert _state(hass, MEMORY) == memory

    run_in_hass(scenario)


def test_a_mean_of_null_is_unknown_and_a_real_zero_stays_zero(run_in_hass):
    """The two look the same to a check for a true value."""

    async def scenario(hass, server):
        server.results = answers("25.10")
        entry = await _add_entry(hass)
        memory = _state(hass, MEMORY)

        _with_mean(server, None)
        await _refresh(hass, entry)
        for entity_id in (CPU_TEMPERATURE, CPU_USAGE, LOAD, ARC, RX):
            assert _state(hass, entity_id) == STATE_UNKNOWN, entity_id

        _with_mean(server, 0.0)
        await _refresh(hass, entry)
        for entity_id in (CPU_TEMPERATURE, CPU_USAGE, LOAD, RX):
            assert float(_state(hass, entity_id)) == 0.0, entity_id
        # These two are never 0, so it means that there was no sample
        assert _state(hass, ARC) == STATE_UNKNOWN
        assert _state(hass, MEMORY) == memory

    run_in_hass(scenario)


def test_failed_graphs_keep_the_last_values(run_in_hass):
    """A query that fails says nothing about the values."""

    async def scenario(hass, server):
        server.results = answers("25.10")
        entry = await _add_entry(hass)

        server.errors[GRAPHS] = "[EBUSY] busy"
        await _refresh(hass, entry)

        for entity_id in FROM_GRAPHS:
            assert _state(hass, entity_id) != STATE_UNKNOWN, entity_id

    run_in_hass(scenario)


def _refuse_graph(server, name):
    """Refuse every request with this graph in it, as TrueNAS does."""
    respond = server._respond

    def refusing(request):
        if request["method"] == GRAPHS:
            asked = [graph["name"] for graph in request["params"][0]]
            if name in asked:
                return {"id": request["id"], "error": {"message": f"no {name}"}}

            answer = respond(request)
            answer["result"] = [
                graph for graph in answer["result"] if graph["name"] in asked
            ]
            return answer

        return respond(request)

    server._respond = refusing
    return respond


def test_refused_graph_is_unknown_until_the_next_connection(run_in_hass):
    """It is not asked for again, and its last value would pass for a reading."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        entry = await _add_entry(hass)
        everything = _refuse_graph(server, "cputemp")
        # The connection has the other way to answer
        await entry.runtime_data.api.disconnect()
        await _refresh(hass, entry)

        assert _state(hass, CPU_TEMPERATURE) == STATE_UNKNOWN
        assert _state(hass, CPU_USAGE) == "2.5"

        server._respond = everything
        await entry.runtime_data.api.disconnect()
        await _refresh(hass, entry)

        assert _state(hass, CPU_TEMPERATURE) == "2.5"

    run_in_hass(scenario)


def test_all_graphs_refused_get_another_try_at_the_next_poll(run_in_hass):
    """Then it is not about one of them. TrueNAS may be busy, or still booting."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        entry = await _add_entry(hass)
        server.errors[GRAPHS] = "not ready"
        await _refresh(hass, entry)
        assert _state(hass, CPU_USAGE) == "2.5"

        del server.errors[GRAPHS]
        _with_mean(server, 7)
        await _refresh(hass, entry)

        # On the same connection, which can last for weeks
        assert _state(hass, CPU_USAGE) == "7"

    run_in_hass(scenario)


def test_graphs_left_out_of_the_answer_are_unknown(run_in_hass):
    """TrueNAS answers an empty list, not an error, while netdata is not running."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        entry = await _add_entry(hass)
        memory = _state(hass, MEMORY)
        for _ in range(OUTDATED_AFTER_POLLS):
            await _refresh(hass, entry)

        server.results[GRAPHS] = []
        await _refresh(hass, entry)

        for entity_id in (CPU_TEMPERATURE, CPU_USAGE, LOAD, ARC, RX):
            assert _state(hass, entity_id) == STATE_UNKNOWN, entity_id
        # Memory keeps its value for a while, and not for ever
        assert _state(hass, MEMORY) == memory

        for _ in range(OUTDATED_AFTER_POLLS):
            await _refresh(hass, entry)
        assert _state(hass, MEMORY) == STATE_UNKNOWN

    run_in_hass(scenario)


def test_virtual_truenas_keeps_its_cpu_temperature_sensor_unknown(run_in_hass):
    """It is never asked for, so it would otherwise not exist after this change."""

    async def scenario(hass, server):
        server.results = answers("25.10")
        server.results["system.info"]["system_manufacturer"] = "QEMU"
        # TrueNAS answers with the graphs it is asked for, and this one is not
        server.results[GRAPHS] = [
            graph for graph in server.results[GRAPHS] if graph["name"] != "cputemp"
        ]
        entry = await _add_entry(hass)
        await _refresh(hass, entry)

        assert _state(hass, CPU_TEMPERATURE) == STATE_UNKNOWN

    run_in_hass(scenario)


def test_entity_of_a_value_never_read_is_still_not_created(run_in_hass):
    """Unknown is for a value without a reading, not for one that could not be read."""

    async def scenario(hass, server):
        server.results = answers("25.10")
        server.errors["alert.list"] = "[EPERM] not allowed"

        await _add_entry(hass)

        assert hass.states.get("sensor.truenas_system_alerts") is None

    run_in_hass(scenario)


def test_disk_temperatures(run_in_hass):
    """A reported 0 stays, a disk left out is unknown, and a failure keeps the rest."""

    async def scenario(hass, server):
        server.results = answers("25.10")
        entry = await _add_entry(hass)
        assert _state(hass, DISK) == "33"

        server.results["disk.temperatures"] = {"sda": 0, "nvme0n1": None}
        await _refresh(hass, entry)
        assert _state(hass, DISK) == "0"
        assert _state(hass, OTHER_DISK) == STATE_UNKNOWN

        server.results["disk.temperatures"] = {"sda": 35}
        await _refresh(hass, entry)
        assert _state(hass, DISK) == "35"
        assert _state(hass, OTHER_DISK) == STATE_UNKNOWN

        server.errors["disk.temperatures"] = "[EBUSY] busy"
        await _refresh(hass, entry)
        assert _state(hass, DISK) == "35"

    run_in_hass(scenario)


@pytest.mark.parametrize(
    ("version", "params"),
    [("25.04", [[], {"powermode": "STANDBY"}]), ("25.10", []), ("27.0", [])],
)
def test_disk_that_sleeps_is_not_woken_up(run_in_hass, version, params):
    """25.04 would, every few minutes, and later releases do not have the option."""

    async def scenario(hass, server):
        server.results = answers(version)
        await _add_entry(hass)

        sent = [
            request["params"]
            for socket in server.sockets
            for request in socket.requests
            if request["method"] == "disk.temperatures"
        ]
        assert sent and all(request == params for request in sent)

    run_in_hass(scenario)


def test_disk_without_temperature_from_the_start_is_unknown(run_in_hass):
    """The entity exists, as every disk has one."""

    async def scenario(hass, server):
        server.results = answers("25.10")
        server.results["disk.temperatures"] = {}

        await _add_entry(hass)

        assert _state(hass, DISK) == STATE_UNKNOWN

    run_in_hass(scenario)


def test_uptime_without_a_reading_is_unknown(run_in_hass):
    """A timestamp sensor cannot show 0 at all."""

    async def scenario(hass, server):
        server.results = answers("25.10")
        server.results["system.info"] = {
            key: value
            for key, value in server.results["system.info"].items()
            if key != "uptime_seconds"
        }

        await _add_entry(hass)

        assert _state(hass, UPTIME) == STATE_UNKNOWN

    run_in_hass(scenario)


def _offline(pool):
    """Return a pool as TrueNAS reports it when it is not imported."""
    return {
        **pool,
        "status": "OFFLINE",
        "healthy": False,
        "scan": None,
        "topology": None,
        "size": None,
        "allocated": None,
        "free": None,
    }


@pytest.mark.parametrize("from_the_start", [True, False])
def test_offline_pool_has_unknown_values(run_in_hass, from_the_start):
    """It is neither full nor free of errors, and its values come back with it."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        online = dict(server.results)
        offline = {
            **online,
            "pool.query": [_offline(online["pool.query"][0])],
            "pool.dataset.query": [],
        }
        if from_the_start:
            server.results = offline

        entry = await _add_entry(hass)
        server.results = offline
        await _refresh(hass, entry)

        assert _state(hass, POOL_FREE) == STATE_UNKNOWN
        healthy = hass.states.get("binary_sensor.truenas_system_tank_healthy")
        assert healthy.state == "off"
        assert healthy.attributes["Available"] is None
        assert healthy.attributes["Total"] is None
        errors = hass.states.get("sensor.truenas_system_tank_errors")
        assert errors.state == STATE_UNKNOWN
        assert errors.attributes["Read errors"] is None

        server.results = online
        await _refresh(hass, entry)

        assert _state(hass, POOL_FREE) == "1000.0"
        assert _state(hass, "sensor.truenas_system_tank_errors") == "0"
        assert entry.runtime_data.ds["pool"]["1234567890"]["usage"] == 0

    run_in_hass(scenario)


def test_dates_that_truenas_does_not_have_are_empty(run_in_hass):
    """A pool without a scrub and a task that never ran have none, and 0 is 1970."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        server.results["pool.query"][0]["scan"] = None
        server.results["replication.query"][0].update(NEVER_RUN)
        server.results["pool.snapshottask.query"][0]["state"] = {"state": "PENDING"}
        await _add_entry(hass)

        for entity_id, names in (
            (
                "binary_sensor.truenas_system_tank_healthy",
                ("Scrub start", "Scrub end"),
            ),
            (
                "sensor.truenas_cloudsync_never_run",
                ("Time started", "Time finished"),
            ),
            (
                "sensor.truenas_replication_tank_to_backup",
                ("Time started", "Time finished"),
            ),
            ("sensor.truenas_snapshot_tasks_tank_media_files", ("Datetime",)),
        ):
            attributes = hass.states.get(entity_id).attributes
            for name in names:
                assert name in attributes, entity_id
                assert attributes[name] is None, entity_id

    run_in_hass(scenario)


# What TrueNAS 25.10.10 and 27.0.1 answered about replication tasks after they had started
# again: the job is gone, but how the last run ended is still there
FINISHED = {
    "state": {
        "state": "FINISHED",
        "datetime": {"$date": 1798576214000},
        "warnings": [],
        "last_snapshot": "tank/docs@auto-2026-12-29_11-56",
    },
    "job": None,
}
FAILED = {
    "state": {
        "state": "ERROR",
        "datetime": {"$date": 1798576214000},
        "error": "No incremental base on dataset 'tank/docs' and replication from "
        "scratch is not allowed.",
        "last_snapshot": None,
    },
    "job": None,
}
NEVER_RUN = {"state": {"state": "PENDING"}, "job": None}
# This one is from the source of TrueNAS, for a task whose pool is not there
ON_HOLD = {
    "state": {
        "state": "HOLD",
        "datetime": {"$date": 1798576214000},
        "reason": "Pool tank is offline.",
    },
    "job": None,
}
WHEN = datetime(2026, 12, 29, 20, 30, 14, tzinfo=UTC)


@pytest.mark.parametrize(
    ("task", "state", "finished"),
    [
        (FINISHED, "SUCCESS", WHEN),
        (FAILED, "FAILED", WHEN),
        (NEVER_RUN, STATE_UNKNOWN, None),
        (ON_HOLD, STATE_UNKNOWN, None),
    ],
)
def test_replication_keeps_its_outcome_over_a_restart(
    run_in_hass, task, state, finished
):
    """TrueNAS forgets the job when it restarts, but not that the task failed."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        server.results["replication.query"][0].update(task)
        await _add_entry(hass)

        replication = hass.states.get("sensor.truenas_replication_tank_to_backup")
        assert replication.state == state
        assert replication.attributes["State"] == state
        assert replication.attributes["Time started"] is None
        assert replication.attributes["Time finished"] == finished

    run_in_hass(scenario)


def test_replication_job_says_more_than_the_last_outcome(run_in_hass):
    """The state still holds how the task ended before, while a job waits to run."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        task = server.results["replication.query"][0]
        task.update(state=FAILED["state"], job={**task["job"], "state": "WAITING"})
        entry = await _add_entry(hass)

        entity_id = "sensor.truenas_replication_tank_to_backup"
        assert _state(hass, entity_id) == "WAITING"

        task["job"]["state"] = "SUCCESS"
        await _refresh(hass, entry)
        assert _state(hass, entity_id) == "SUCCESS"

    run_in_hass(scenario)


def test_boot_pool_without_sizes_is_unknown(run_in_hass):
    """TrueNAS may have no sizes for it, which must not fail the poll."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        server.results["boot.get_state"].update(allocated=None, free=None)

        entry = await _add_entry(hass)

        assert entry.runtime_data.last_update_success
        assert _state(hass, "sensor.truenas_system_boot_pool_free") == STATE_UNKNOWN
        assert _state(hass, POOL_FREE) == "1000.0"

    run_in_hass(scenario)
