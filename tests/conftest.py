"""Shared fixtures for TrueNAS integration tests."""

from __future__ import annotations

from types import MappingProxyType, SimpleNamespace

import asyncio
import inspect
import json
import logging
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import ThreadedResolver, WSMsgType
from homeassistant import config_entries, loader
from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    area_registry,
    category_registry,
    device_registry,
    entity_registry,
    floor_registry,
    frame,
    issue_registry,
    label_registry,
    translation,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest

import custom_components
from custom_components.truenas_link.api import TrueNASAPI
from custom_components.truenas_link.const import DOMAIN
from custom_components.truenas_link.coordinator import TrueNASCoordinator

# A responder returns this for a request that TrueNAS never answers
NO_ANSWER = object()


class _Resolver(ThreadedResolver):
    """A resolver that Home Assistant can close when it stops, as it does its own."""

    async def real_close(self) -> None:
        """Close the resolver."""
        await self.close()


@pytest.fixture(autouse=True)
def _resolver_without_zeroconf() -> Iterator[None]:
    """Resolve names without Home Assistant's resolver, which starts mDNS sockets."""
    with patch(
        "homeassistant.helpers.aiohttp_client._async_make_resolver",
        lambda _hass: _Resolver(),
    ):
        yield


# ---------------------------
#   FakeWebSocket
# ---------------------------
class FakeWebSocket:
    """Stand-in for aiohttp's ClientWebSocketResponse that replays canned replies.

    `responder` gets each decoded request and returns the JSON-RPC response
    object to send back, so tests can answer per method. With NO_ANSWER, recv()
    raises the TimeoutError of the response timeout right away.
    """

    def __init__(self, responder: Callable[[dict[str, Any]], dict[str, Any]]):
        """Initialize the fake connection."""
        self._responder = responder
        self._pending: list[str] = []
        self.requests: list[dict[str, Any]] = []
        self.closed = False

    async def send_str(self, message: str) -> None:
        """Record a request and queue the response for recv()."""
        if self.closed:
            raise ConnectionError("send on a closed connection")

        request = json.loads(message)
        self.requests.append(request)
        response = self._responder(request)
        if response is not NO_ANSWER:
            self._pending.append(
                response if isinstance(response, str) else json.dumps(response)
            )

    def get_extra_info(self, name: str) -> object | None:
        """Return the socket, or None once the connection is over, as aiohttp does."""
        assert name == "socket"
        return None if self.closed else self

    async def recv(self) -> str:
        """Return the response queued by the last send()."""
        if not self._pending:
            raise TimeoutError

        return self._pending.pop(0)

    async def receive(self) -> SimpleNamespace:
        """Return the next response the way aiohttp gives it."""
        data = await self.recv()
        kind = WSMsgType.TEXT if isinstance(data, str) else WSMsgType.BINARY
        return SimpleNamespace(type=kind, data=data)

    async def close(self) -> None:
        """Mark the connection as closed."""
        self.closed = True


class SyncAPI:
    """Run the methods of a TrueNASAPI to the end, for tests of a single call.

    `real` is the API itself, for code that awaits it.
    """

    def __init__(self, api: TrueNASAPI) -> None:
        """Wrap an API."""
        self.real = api

    def __getattr__(self, name: str) -> Any:
        """Return an attribute, or a method that runs to the end."""
        attribute = getattr(self.real, name)
        if not inspect.iscoroutinefunction(attribute):
            return attribute

        return lambda *args, **kwargs: asyncio.run(attribute(*args, **kwargs))


# ---------------------------
#   connected_api
# ---------------------------
@pytest.fixture
def connected_api() -> Callable[..., tuple[TrueNASAPI, FakeWebSocket]]:
    """Return a factory for a logged-in TrueNASAPI backed by a FakeWebSocket."""

    def _factory(responder):
        api = TrueNASAPI(MagicMock(), "truenas.lan", "api-key")
        ws = FakeWebSocket(responder)
        api._ws = ws
        api._connected = True
        return SyncAPI(api), ws

    return _factory


# ---------------------------
#   FakeTrueNAS
# ---------------------------
def _matches(item: dict[str, Any], filters: list[Any]) -> bool:
    """Return whether an item passes query filters, with the operators in use here."""
    operators = {"=": lambda a, b: a == b, "in": lambda a, b: a in b}
    return all(operators[op](item[field], value) for field, op, value in filters)


class FakeTrueNAS:
    """A TrueNAS that hands out a FakeWebSocket per connection.

    Tests change `valid_keys` to revoke a key, `refusals` to refuse a good key that
    many times, `results` to answer a method with something else than an empty list,
    `errors` to refuse a method, and `unanswered` to leave a method without an answer.
    """

    def __init__(self) -> None:
        """Initialize a system that accepts the key "good"."""
        self.valid_keys = {"good"}
        self.refusals = 0
        self.results: dict[str, Any] = {
            "system.global.id": "fake-system-id",
            "system.info": {
                "version": "25.10.1",
                "hostname": "nas",
                "uptime_seconds": 5,
                "system_serial": "serial",
                "system_product": "product",
                "system_manufacturer": "manufacturer",
                "physmem": 1,
            },
        }
        # What it offers at /api/versions
        self.api_versions: Any = ["v25.04.0", "v25.10.0", "v27.0.0"]
        self.urls: list[str] = []
        self.unanswered: set[str] = set()
        # Methods TrueNAS answers with an error, and its reason
        self.errors: dict[str, str] = {}
        self.sockets: list[FakeWebSocket] = []

    def _respond(self, request: dict[str, Any]) -> Any:
        """Answer one JSON-RPC request."""
        if request["method"] in self.unanswered:
            return NO_ANSWER

        if request["method"] in self.errors:
            return {
                "jsonrpc": "2.0",
                "id": request["id"],
                "error": {"data": {"reason": self.errors[request["method"]]}},
            }

        if request["method"] == "auth.login_with_api_key":
            result = request["params"][0] in self.valid_keys
            if result and self.refusals:
                self.refusals -= 1
                result = False
        else:
            result = self.results.get(request["method"], [])
            params = request["params"]
            if request["method"] == "core.get_jobs":
                result = [job for job in result if _matches(job, params[0])]

            options = params[1] if len(params) > 1 else None
            # The query options' select, for top-level fields only
            if isinstance(options, dict) and "select" in options:
                result = [
                    {k: v for k, v in item.items() if k in options["select"]}
                    for item in result
                ]

        return {"jsonrpc": "2.0", "id": request["id"], "result": result}

    async def connect(self, url: str = "", **_kwargs: Any) -> FakeWebSocket:
        """Stand in for aiohttp's ClientSession.ws_connect()."""
        self.urls.append(url)
        self.sockets.append(FakeWebSocket(self._respond))
        return self.sockets[-1]

    @asynccontextmanager
    async def get(self, url: str, **_kwargs: Any) -> AsyncIterator[SimpleNamespace]:
        """Stand in for aiohttp's ClientSession.get(), for the one page in use."""
        assert url.endswith("/api/versions")
        yield SimpleNamespace(
            status=200, json=AsyncMock(return_value=self.api_versions)
        )

    @property
    def open_sockets(self) -> int:
        """Return how many connections were not closed."""
        return sum(not socket.closed for socket in self.sockets)


@asynccontextmanager
async def _running_hass() -> AsyncIterator[HomeAssistant]:
    """Give a real Home Assistant core that can load this integration, then stop it."""
    with tempfile.TemporaryDirectory() as config_dir:
        hass = HomeAssistant(config_dir)
        hass.config.skip_pip = True
        frame.async_setup(hass)
        loader.async_setup(hass)
        translation.async_setup(hass)
        hass.config_entries = config_entries.ConfigEntries(hass, {})
        await hass.config_entries.async_initialize()
        device_registry.async_setup(hass)
        for registry in (
            area_registry,
            floor_registry,
            label_registry,
            category_registry,
            device_registry,
            entity_registry,
            issue_registry,
        ):
            await registry.async_load(hass)

        hass.data[loader.DATA_CUSTOM_COMPONENTS] = {
            DOMAIN: loader.Integration.resolve_from_root(
                hass, custom_components, DOMAIN
            )
        }
        try:
            yield hass
        finally:
            await hass.async_stop(force=True)


# ---------------------------
#   real_connection_test
# ---------------------------
def real_connection_test(host: str, verify_ssl: bool = False) -> tuple[bool, str]:
    """Return a connection test over the real session of Home Assistant."""

    async def main() -> tuple[bool, str]:
        async with _running_hass() as hass:
            session = async_get_clientsession(hass, verify_ssl)
            return await TrueNASAPI(session, host, "api-key").connection_test()

    return asyncio.run(main())


# ---------------------------
#   run_in_hass
# ---------------------------
class _UnexpectedErrors(logging.Handler):
    """Collect the errors that the coordinator logs, and survives in real life."""

    def __init__(self) -> None:
        """Start without any."""
        super().__init__(logging.ERROR)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Keep the message and the error, if there was one."""
        if record.exc_info:
            self.messages.append(f"{record.getMessage()}: {record.exc_info[1]!r}")


@pytest.fixture
def run_in_hass() -> Callable[..., None]:
    """Return a runner for a scenario on a real core and a fake TrueNAS.

    An unexpected error in a poll also fails the test, unless it is about one.
    """

    def _run(
        scenario: Callable[..., Awaitable[None]], *, may_fail: bool = False
    ) -> None:
        failed = _UnexpectedErrors()
        logger = logging.getLogger(TrueNASCoordinator.__module__)

        async def main() -> None:
            server = FakeTrueNAS()
            async with _running_hass() as hass:
                with (
                    patch("aiohttp.ClientSession.ws_connect", server.connect),
                    patch("aiohttp.ClientSession.get", server.get),
                ):
                    await scenario(hass, server)

        logger.addHandler(failed)
        try:
            asyncio.run(main())
        finally:
            logger.removeHandler(failed)

        assert may_fail or not failed.messages, failed.messages

    return _run


async def async_add_entry(hass: HomeAssistant, **overrides: Any):
    """Add an Administrator entry through the setup form and return it.

    With a name, add it as an entry from before the form stopped asking for one.
    """
    if (name := overrides.pop("name", None)) is not None:
        fields = {
            "host": "nas",
            "api_key": "good",
            "access_level": "admin",
            "verify_ssl": False,
            **overrides,
        }
        level = fields.pop("access_level")
        entry = config_entries.ConfigEntry(
            version=2,
            minor_version=1,
            domain=DOMAIN,
            title=name,
            data=fields,
            options={"name": name, "access_level": level},
            source=config_entries.SOURCE_USER,
            unique_id=None,
            discovery_keys=MappingProxyType({}),
            subentries_data=None,
        )
        await hass.config_entries.async_add(entry)
        await hass.async_block_till_done()
        return entry

    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    await hass.config_entries.flow.async_configure(
        flow["flow_id"],
        {
            "host": "nas",
            "api_key": "good",
            "access_level": "admin",
            "verify_ssl": False,
            **overrides,
        },
    )
    await hass.async_block_till_done()
    # The entry this call added, if another one is already there
    return hass.config_entries.async_entries(DOMAIN)[-1]
