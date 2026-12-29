"""Tests for which version of the API a connection uses."""

from __future__ import annotations

from http import HTTPStatus
import json

from homeassistant.config_entries import ConfigEntryState
import pytest

from custom_components.truenas_link.api import KNOWN_API_VERSION, api_version_for

from .conftest import async_add_entry, real_connection_test
from .sample_data import answers
from .test_connection_errors import _running
from .test_timeout import _tls_server

# As the releases of the time and the development branch of TrueNAS list them
ON_25_04 = ["v25.04.0", "v25.04.1", "v25.04.2"]
ON_27_0 = [*ON_25_04, "v25.10.0", "v25.10.5", "v27.0.0"]
ON_28_0 = ["v25.10.0", "v25.10.5", "v27.0.0", "v27.1.0", "v28.0.0"]


@pytest.mark.parametrize(
    ("offered", "version"),
    [
        # Nothing newer than this integration: what TrueNAS calls current
        (ON_25_04, "current"),
        (ON_27_0, "current"),
        # Newer: the newest that both know, also by number and not by text
        (ON_28_0, "v27.0.0"),
        (["v9.10.0", "v25.10.10", "v25.10.9", "v30.0.0"], "v25.10.10"),
        # So new that it offers nothing known: there is no better choice
        (["v31.0.0", "v32.0.0"], "current"),
        # Not an answer of TrueNAS
        ([], "current"),
        (None, "current"),
        ({"error": "not found"}, "current"),
        (["v27.0.0", None, 5, "v28", "latest", "v28.0.0"], "v27.0.0"),
    ],
)
def test_version_for_a_list(offered, version):
    """Only a TrueNAS that is newer is asked for an older version."""
    assert KNOWN_API_VERSION == (27, 0, 0)
    assert api_version_for(offered) == version


@pytest.mark.parametrize(
    ("offered", "path"),
    [(ON_27_0, "/api/current"), (ON_28_0, "/api/v27.0.0"), (None, "/api/current")],
    ids=["known", "newer", "no list"],
)
def test_entry_uses_the_version_for_all_its_connections(run_in_hass, offered, path):
    """The form's test, the first poll, and a poll after TrueNAS was away."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        server.api_versions = offered

        entry = await async_add_entry(hass)
        assert entry.state is ConfigEntryState.LOADED
        await entry.runtime_data.api.disconnect()
        await entry.runtime_data.async_refresh()

        assert server.urls == [f"wss://nas{path}"] * 3

    run_in_hass(scenario)


def test_upgrade_of_truenas_changes_the_version(run_in_hass):
    """It ends the connection, and the next one asks again."""

    async def scenario(hass, server):
        server.results = answers("27.0")
        server.api_versions = ON_27_0
        entry = await async_add_entry(hass)
        assert server.urls[-1] == "wss://nas/api/current"

        server.api_versions = ON_28_0
        server.results["system.info"]["version"] = "28.0.0"
        await entry.runtime_data.api.disconnect()
        await entry.runtime_data.async_refresh()

        assert entry.runtime_data.last_update_success
        assert server.urls[-1] == "wss://nas/api/v27.0.0"

    run_in_hass(scenario)


def _answering(status, body, seen, headers=()):
    """Return a process_request that answers the list, and lets websockets through."""

    def process_request(connection, request):
        seen.append((request.path, dict(request.headers.raw_items())))
        if request.path != "/api/versions":
            return None

        response = connection.respond(status, body)
        for name, value in headers:
            response.headers[name] = value

        return response

    return process_request


@pytest.mark.parametrize(
    ("status", "body", "headers", "path"),
    [
        (HTTPStatus.OK, json.dumps(ON_28_0), (), "/api/v27.0.0"),
        (HTTPStatus.OK, json.dumps(ON_27_0), (), "/api/current"),
        (HTTPStatus.OK, "<html>Log in</html>", (), "/api/current"),
        (HTTPStatus.NOT_FOUND, json.dumps(ON_28_0), (), "/api/current"),
        # A reverse proxy that wants a login: do not follow it somewhere else
        (HTTPStatus.FOUND, "", [("Location", "/login")], "/api/current"),
    ],
    ids=["newer", "known", "no json", "missing", "redirect"],
)
def test_real_server(tmp_path, status, body, headers, path):
    """Over TLS and the session of Home Assistant, whatever answers the list."""
    seen = []
    server = _tls_server(
        tmp_path, process_request=_answering(status, body, seen, headers)
    )
    with _running(server) as port:
        assert real_connection_test(f"127.0.0.1:{port}") == (True, "")

    assert [request[0] for request in seen] == ["/api/versions", path]
    # The key only goes through the websocket
    assert "api-key" not in str(seen)
