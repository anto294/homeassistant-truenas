"""Tests that a write to a pool does not make Home Assistant store all its datasets."""

from __future__ import annotations

from homeassistant.const import EVENT_STATE_CHANGED
import pytest

from custom_components.truenas_link.helper import round_size

from .conftest import async_add_entry
from .sample_data import answers

POOL_FREE = "sensor.truenas_system_tank_free"
HEALTHY = "binary_sensor.truenas_system_tank_healthy"
DATASETS = (
    "sensor.truenas_datasets_tank",
    "sensor.truenas_datasets_tank_media_files",
    "sensor.truenas_datasets_tank_ix_apps",
)


@pytest.mark.parametrize(
    ("size", "rounded"),
    [
        (31038388915008, 31040000000000),
        (121908572160, 121900000000),
        # A small quota keeps a useful value
        (3221225472, 3221000000),
        (99999, 100000),
        (4096, 4096),
        (0, 0),
    ],
)
def test_sizes_keep_four_digits(size, rounded):
    """That is off by 0.05% at most."""
    assert round_size(size) == rounded


def test_a_small_write_only_changes_the_free_space_of_the_pool(run_in_hass):
    """Every dataset of a pool reports the same free space, so all of them changed."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        for dataset in server.results["pool.dataset.query"]:
            dataset["available"]["parsed"] = 31038388915008
        coordinator = (await async_add_entry(hass)).runtime_data
        for entity_id in (*DATASETS, HEALTHY):
            assert hass.states.get(entity_id).attributes["Available"] == 31040000000000

        changed = []
        hass.bus.async_listen(
            EVENT_STATE_CHANGED, lambda event: changed.append(event.data["entity_id"])
        )
        # 60 MB more, as in a minute of light use
        for dataset in server.results["pool.dataset.query"]:
            dataset["available"]["parsed"] -= 60000000
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        # The sensor that is about it has every byte
        assert float(hass.states.get(POOL_FREE).state) == 31038.328915008
        assert POOL_FREE in changed
        assert not {*DATASETS, HEALTHY} & set(changed)

        # What matters still shows
        for dataset in server.results["pool.dataset.query"]:
            dataset["available"]["parsed"] = 5000000000000
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        for entity_id in (*DATASETS, HEALTHY):
            assert hass.states.get(entity_id).attributes["Available"] == 5000000000000

    run_in_hass(scenario)
